"""Native GTK3 CAC / PIV Smartcard Verifier, PDF Signature Inspector, & Full-Window GEM Lock Shield.

Obsidian Dark (#0B0B0D) + Optical Blue (#3B82F6) + Optical Pink (#EC4899) UI wiring:
  1. GemCacVerifierView: 3-tab Rule-of-3 workbench (Card & Identity, Profile Lockdown, PDF Verifier).
  2. GemCacLockOverlay: Opaque full-window hardware lock shield layered over GEM's Gtk.Overlay
     preventing unauthorized interaction until verified via PKCS#11 CAC challenge-response,
     permitted profile password, or single-use scrypt emergency recovery code.

Smartcard Safety & Constitutional Guardrails:
  - PIN inputs are always masked, cleared immediately upon submission, and never logged or saved.
  - Background threads execute PC/SC & PDF verification without blocking the GTK main loop.
  - Strictly read-only smartcard access + standard PKCS#11 C_Sign; zero writes to any CAC.
"""
from __future__ import annotations

from pathlib import Path
import threading
from typing import Any, Callable

from .gem_cac_verifier import (
    CacAuditLedger,
    REGULATORY_BOUNDARIES,
    is_any_smartcard_inserted,
    list_cac_certificates,
    mask_sensitive_id,
    probe_cac_environment,
    sign_file_detached_cac,
    sign_pdf_document,
    verify_cac_hardware_possession,
    verify_pdf_signature,
)
from .gem_defense_security import (
    check_certificate_ocsp_live,
    enforce_local_fs_permissions,
    generate_cyclonedx_sbom,
    get_defense_security_config,
    import_crl_file,
    is_airgap_mode_enabled,
    list_installed_crls,
    run_defense_security_audit,
    save_defense_security_config,
    schedule_clipboard_wipe,
    seal_vault_file,
    set_airgap_mode,
    verify_vault_seal,
)
from .gem_profiles_app import GemProfileManager

CAC_VIEW_CSS = """
.gem-cac-card {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
}
.gem-cac-card-accent {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.55);
    border-left: 3px solid #3B82F6;
    background: alpha(#3B82F6, 0.08);
}
.gem-cac-card-pink {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#EC4899, 0.50);
    border-left: 3px solid #EC4899;
    background: alpha(#EC4899, 0.08);
}
.gem-cac-badge-ok {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(#34D399, 0.65);
    background: alpha(#10B981, 0.16);
    color: #34D399;
}
.gem-cac-badge-blue {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(#60A5FA, 0.65);
    background: alpha(#3B82F6, 0.16);
    color: #60A5FA;
}
.gem-cac-badge-warn {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(#FBBF24, 0.65);
    background: alpha(#F59E0B, 0.16);
    color: #FBBF24;
}
.gem-cac-badge-err {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(#F472B6, 0.65);
    background: alpha(#EC4899, 0.18);
    color: #F472B6;
}
.gem-cac-mono {
    font-family: monospace;
    font-size: 11px;
}
.gem-cac-lock-backdrop {
    background-color: #0B0B0D;
}
.gem-cac-lock-card {
    padding: 26px 28px;
    border-radius: 16px;
    border: 1px solid alpha(#3B82F6, 0.55);
    background-color: #121318;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.72);
}
.gem-cac-lock-title {
    font-size: 20px;
    font-weight: 700;
    color: #F8FAFC;
}
.gem-cac-lock-sub {
    font-size: 12px;
    color: #94A3B8;
}
.gem-cac-lock-warn {
    font-size: 11px;
    color: #F472B6;
}
"""


def _clear_box(box: Any) -> None:
    for ch in list(box.get_children()):
        box.remove(ch)


def _badge(Gtk: Any, text: str, style_class: str) -> Any:
    lbl = Gtk.Label(label=text)
    lbl.get_style_context().add_class(style_class)
    return lbl


class GemCacVerifierView:
    """Native GTK3 3-tab CAC Smartcard Verifier, Profile Lockdown, & PDF Signature Inspector."""

    def __init__(
        self,
        *,
        profile_manager: GemProfileManager | None = None,
        audit_ledger: CacAuditLedger | None = None,
        on_lock_workspace: Callable[[], None] | None = None,
        on_cac_changed: Callable[[], None] | None = None,
        on_open_profiles: Callable[[], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        auto_probe: bool = False,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self.profile_manager = profile_manager or GemProfileManager()
        self.audit_ledger = audit_ledger or CacAuditLedger()
        self._on_lock_workspace = on_lock_workspace
        self._on_cac_changed = on_cac_changed
        self._on_open_profiles = on_open_profiles
        self._on_status = on_status

        self._last_env: dict[str, Any] = {}
        self._last_certs: list[dict[str, Any]] = []
        self._mask_ids: bool = True
        self._busy: bool = False
        self._last_recovery_codes: list[str] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)

        # ---- Top Header Bar ----
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tl = Gtk.Label(label="CAC Smartcard Verifier & Profile Lockdown", xalign=0)
        tl.get_style_context().add_class("gem-os-settings-title")
        self.card_badge = _badge(Gtk, "READY TO SCAN", "gem-cac-badge-blue")
        trow.pack_start(tl, False, False, 0)
        trow.pack_start(self.card_badge, False, False, 0)
        self.sub_lbl = Gtk.Label(
            label="Hardware PKCS#11 identity verification, GEM profile lockdown, and offline Ablation PDF signature auditing.",
            xalign=0,
        )
        self.sub_lbl.set_line_wrap(True)
        self.sub_lbl.get_style_context().add_class("gem-os-settings-sub")
        tcol.pack_start(trow, False, False, 0)
        tcol.pack_start(self.sub_lbl, False, False, 0)
        hdr.pack_start(tcol, True, True, 0)

        self.scan_btn = Gtk.Button(label="Scan CAC Reader")
        self.scan_btn.set_can_focus(False)
        self.scan_btn.get_style_context().add_class("gem-os-seg-btn")
        self.scan_btn.connect("clicked", lambda *_: self.scan_reader_async())
        hdr.pack_end(self.scan_btn, False, False, 0)

        self.lock_now_btn = Gtk.Button(label="Lock GEM Now")
        self.lock_now_btn.set_can_focus(False)
        self.lock_now_btn.get_style_context().add_class("gem-os-seg-btn")
        self.lock_now_btn.connect("clicked", lambda *_: self._trigger_lock_now())
        hdr.pack_end(self.lock_now_btn, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        # ---- Status Bar ----
        self.status_lbl = Gtk.Label(
            label=(
                "Read-only PKCS#11 access. Never writes to CAC, never stores/auto-retries PINs. "
                + REGULATORY_BOUNDARIES["notice"]
            ),
            xalign=0,
        )
        self.status_lbl.set_line_wrap(True)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        self.widget.pack_start(self.status_lbl, False, False, 0)

        # ---- 3-Tab Rule-of-3 Navigation ----
        self.notebook = Gtk.Notebook()
        self.notebook.set_show_border(False)

        self._tab_card = self._build_card_tab()
        self._tab_lock = self._build_lockdown_tab()
        self._tab_pdf = self._build_pdf_tab()

        self.notebook.append_page(self._tab_card, Gtk.Label(label="Card & Identity"))
        self.notebook.append_page(self._tab_lock, Gtk.Label(label="Profile Lockdown"))
        self.notebook.append_page(self._tab_pdf, Gtk.Label(label="PDF & Defense Audit"))
        self.widget.pack_start(self.notebook, True, True, 0)

        self.refresh_lockdown_tab()
        if auto_probe:
            self.scan_reader_async()

    def _emit_status(self, msg: str) -> None:
        self.status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _set_badge(self, text: str, style_class: str) -> None:
        ctx = self.card_badge.get_style_context()
        for c in ("gem-cac-badge-ok", "gem-cac-badge-blue", "gem-cac-badge-warn", "gem-cac-badge-err"):
            ctx.remove_class(c)
        ctx.add_class(style_class)
        self.card_badge.set_text(text)

    def _trigger_lock_now(self) -> None:
        self.profile_manager.lock_workspace()
        self.audit_ledger.append(
            "workspace_locked",
            profile_id=str(self.profile_manager.active_profile().get("id") or ""),
            ok=True,
            detail="Manual lock from CAC Verifier",
            cert_sha256=self.profile_manager.get_cac_security().get("cert_sha256", ""),
        )
        self._emit_status("GEM workspace locked.")
        self.refresh_lockdown_tab()
        if self._on_lock_workspace is not None:
            self._on_lock_workspace()

    def refresh(self) -> None:
        self.refresh_lockdown_tab()

    # ------------------------------------------------------------------ Tab 1: Card & Identity
    def _build_card_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_border_width(8)

        # Environment Summary Card
        env_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        env_card.get_style_context().add_class("gem-cac-card-accent")
        erow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        el = Gtk.Label(label="PC/SC Reader, PKCS#11 & DoD CA Trust Store", xalign=0)
        el.get_style_context().add_class("gem-os-app-label")
        mask_cb = Gtk.CheckButton(label="Mask EDIPI in UI")
        mask_cb.set_active(True)
        mask_cb.connect("toggled", self._on_toggle_mask)
        erow.pack_start(el, True, True, 0)
        erow.pack_end(mask_cb, False, False, 0)
        self.env_summary_lbl = Gtk.Label(
            label="Click 'Scan CAC Reader' to inspect attached smartcard readers and public X.509 certificates (zero PIN required).",
            xalign=0,
        )
        self.env_summary_lbl.set_line_wrap(True)
        self.env_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        env_card.pack_start(erow, False, False, 0)
        env_card.pack_start(self.env_summary_lbl, False, False, 0)
        root.pack_start(env_card, False, False, 0)

        # Certificate List Box
        self.certs_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.pack_start(self.certs_box, False, False, 0)

        # Live Hardware Proof-of-Possession Card
        chal_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        chal_card.get_style_context().add_class("gem-cac-card")
        ch_title = Gtk.Label(label="Live Hardware Proof-of-Possession (PKCS#11 Challenge-Response)", xalign=0)
        ch_title.get_style_context().add_class("gem-os-app-label")
        ch_sub = Gtk.Label(
            label=(
                "Proves the non-exportable private key is physically inside your CAC by signing a fresh "
                "32-byte CSPRNG nonce. Warning: CAC smartcards lock after 3 consecutive wrong PIN attempts."
            ),
            xalign=0,
        )
        ch_sub.set_line_wrap(True)
        ch_sub.get_style_context().add_class("gem-os-settings-sub")

        crow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.chal_slot_combo = Gtk.ComboBoxText()
        self.chal_slot_combo.append("01", "Slot 01 · PIV Authentication (9A)")
        self.chal_slot_combo.append("02", "Slot 02 · Digital Signature (9C)")
        self.chal_slot_combo.append("04", "Slot 04 · Card Authentication (9E)")
        self.chal_slot_combo.set_active_id("01")
        self.chal_pin_entry = Gtk.Entry()
        self.chal_pin_entry.set_visibility(False)
        self.chal_pin_entry.set_placeholder_text("Enter CAC PIN (never saved)...")
        self.chal_pin_entry.set_width_chars(24)
        self.chal_pin_entry.connect("activate", lambda *_: self._run_challenge_verify())
        self.chal_btn = Gtk.Button(label="Sign & Verify Challenge")
        self.chal_btn.set_can_focus(False)
        self.chal_btn.get_style_context().add_class("gem-os-seg-btn")
        self.chal_btn.connect("clicked", lambda *_: self._run_challenge_verify())
        crow.pack_start(self.chal_slot_combo, False, False, 0)
        crow.pack_start(self.chal_pin_entry, True, True, 0)
        crow.pack_start(self.chal_btn, False, False, 0)

        self.chal_result_lbl = Gtk.Label(label="", xalign=0)
        self.chal_result_lbl.set_line_wrap(True)
        self.chal_result_lbl.get_style_context().add_class("gem-cac-mono")

        chal_card.pack_start(ch_title, False, False, 0)
        chal_card.pack_start(ch_sub, False, False, 0)
        chal_card.pack_start(crow, False, False, 0)
        chal_card.pack_start(self.chal_result_lbl, False, False, 0)
        root.pack_start(chal_card, False, False, 0)

        # Offline DoD / CERN CRL Manager Card (Pillar 3)
        crl_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        crl_card.get_style_context().add_class("gem-cac-card")
        crl_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        crl_h = Gtk.Label(label="Offline DoD / CERN CRL Manager (RFC 5280 · Air-Gap Safe)", xalign=0)
        crl_h.get_style_context().add_class("gem-os-app-label")
        crl_imp = Gtk.Button(label="Import .crl...")
        crl_imp.set_can_focus(False)
        crl_imp.get_style_context().add_class("gem-os-seg-btn")
        crl_imp.connect("clicked", lambda *_: self._import_crl_dialog())
        crl_top.pack_start(crl_h, True, True, 0)
        crl_top.pack_end(crl_imp, False, False, 0)
        self.crl_list_lbl = Gtk.Label(label="", xalign=0)
        self.crl_list_lbl.set_line_wrap(True)
        self.crl_list_lbl.set_selectable(True)
        self.crl_list_lbl.get_style_context().add_class("gem-cac-mono")
        crl_card.pack_start(crl_top, False, False, 0)
        crl_card.pack_start(self.crl_list_lbl, False, False, 0)
        root.pack_start(crl_card, False, False, 0)
        self._refresh_crl_summary()

        sw.add(root)
        return sw

    def _refresh_crl_summary(self) -> None:
        info = list_installed_crls()
        if info["count"] == 0:
            self.crl_list_lbl.set_text(
                f"No offline CRL files imported yet ({info['crl_dir']}). Import DoD/CERN .crl files for offline revocation checking."
            )
            return
        lines = [
            f"Installed: {info['count']} CRL(s)  |  Fresh: {info['fresh_count']}  |  Expired: {info['expired_count']}"
        ]
        for item in info["crls"][:6]:
            lines.append(
                f"  [{item['freshness']}] {item['issuer']} · revoked={item['revoked_count']} · nextUpdate={item['next_update'][:10]}"
            )
        self.crl_list_lbl.set_text("\n".join(lines))

    def _import_crl_dialog(self) -> None:
        Gtk = self._Gtk
        top = self.widget.get_toplevel()
        parent = top if isinstance(top, Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title="Import Offline DoD / CERN CRL (.crl / .pem / .der)",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        if dlg.run() == Gtk.ResponseType.OK:
            fname = dlg.get_filename() or ""
            if fname:
                try:
                    res = import_crl_file(fname, audit_ledger=self.audit_ledger)
                    c = res["crl"]
                    self._emit_status(f"Imported CRL from {c['issuer']} ({c['freshness']}, {c['revoked_count']} revoked).")
                except Exception as exc:
                    self._emit_status(f"CRL import failed: {exc}")
                self._refresh_crl_summary()
                self.refresh_lockdown_tab()
        dlg.destroy()

    def _run_opt_in_ocsp(self, cert: dict[str, Any]) -> None:
        pem = str(cert.get("pem") or "")
        if not pem:
            return
        self._emit_status(f"Running opt-in RFC 6960 OCSP check for Slot {cert.get('slot_id', '?')}...")

        def _worker() -> None:
            res = check_certificate_ocsp_live(pem, audit_ledger=self.audit_ledger)
            self._GLib.idle_add(
                lambda: (
                    self._emit_status(f"OCSP Slot {cert.get('slot_id', '?')}: {res.get('revocation_status')} -- {res.get('detail', '')}"),
                    self.refresh_lockdown_tab(),
                    False,
                )[2]
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_toggle_mask(self, cb: Any) -> None:
        self._mask_ids = bool(cb.get_active())
        self._render_certs_list()

    def scan_reader_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.scan_btn.set_sensitive(False)
        self._set_badge("SCANNING...", "gem-cac-badge-blue")
        self._emit_status("Scanning PC/SC readers and reading public X.509 certificates (zero PIN)...")

        def _worker() -> None:
            # Skip redundant pkcs11-tool --list-slots so only ONE PKCS#11 PC/SC session opens
            env = probe_cac_environment(include_slots=False)
            cert_res = list_cac_certificates() if env.get("card_present") else {"ok": False, "certificates": [], "error": "No smartcard detected in PC/SC reader."}
            self._GLib.idle_add(self._on_scan_done, env, cert_res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_scan_done(self, env: dict[str, Any], cert_res: dict[str, Any]) -> bool:
        self._busy = False
        self.scan_btn.set_sensitive(True)
        self._last_env = env
        self._last_certs = list(cert_res.get("certificates") or [])

        readers = env.get("readers") or []
        rdr_str = ", ".join(r.get("name", "?") for r in readers) if readers else "None detected"
        dod_cnt = int(env.get("dod_ca_count") or 0)
        dod_dir = env.get("dod_ca_dir") or "Not installed"
        mod = env.get("pkcs11_module") or "Missing"
        self.env_summary_lbl.set_text(
            f"Reader: {rdr_str}\n"
            f"PKCS#11 Module: {mod}\n"
            f"Offline DoD CA Trust Store: {dod_cnt} certificate(s) ({dod_dir})"
        )

        if self._last_certs:
            self._set_badge(f"CAC READY · {len(self._last_certs)} CERTS", "gem-cac-badge-ok")
            self._emit_status(f"Detected {len(self._last_certs)} public certificate(s) on inserted smartcard.")
        elif env.get("card_present"):
            self._set_badge("CARD PRESENT (NO CERTS)", "gem-cac-badge-warn")
            self._emit_status(str(cert_res.get("error") or "Card present, but no X.509 certificates readable."))
        else:
            self._set_badge("NO CAC INSERTED", "gem-cac-badge-warn")
            self._emit_status("No CAC smartcard inserted. Insert your card into a PC/SC reader and click Scan CAC Reader.")

        self._render_certs_list()
        self.refresh_lockdown_tab()
        return False

    def _render_certs_list(self) -> None:
        Gtk = self._Gtk
        _clear_box(self.certs_box)
        if not self._last_certs:
            empty = Gtk.Label(
                label="No public certificates loaded yet. Insert a CAC/PIV smartcard and click Scan CAC Reader.",
                xalign=0,
            )
            empty.get_style_context().add_class("gem-os-settings-sub")
            self.certs_box.pack_start(empty, False, False, 0)
            self.certs_box.show_all()
            return

        enrolled_fp = self.profile_manager.get_cac_security().get("cert_sha256", "")
        for cert in self._last_certs:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            is_enrolled = bool(enrolled_fp and cert.get("sha256_fingerprint") == enrolled_fp)
            card.get_style_context().add_class("gem-cac-card-accent" if is_enrolled else "gem-cac-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            rl = Gtk.Label(label=f"Slot {cert.get('slot_id', '?')} · {cert.get('role', 'Certificate')}", xalign=0)
            rl.get_style_context().add_class("gem-os-app-label")
            top.pack_start(rl, False, False, 0)

            ch = cert.get("chain_verification") or {}
            st = str(ch.get("status") or "UNVERIFIED")
            if st in ("VALID_DOD_CHAIN", "VALID_CUSTOM_CA_CHAIN"):
                top.pack_start(_badge(Gtk, st, "gem-cac-badge-ok"), False, False, 0)
            elif st in ("EXPIRED_DOD_CHAIN", "EXPIRED_CUSTOM_CA_CHAIN"):
                top.pack_start(_badge(Gtk, f"DoD CA VALID · EXPIRED {str(cert.get('not_after',''))[:10]}", "gem-cac-badge-warn"), False, False, 0)
            else:
                top.pack_start(_badge(Gtk, st, "gem-cac-badge-err"), False, False, 0)

            if is_enrolled:
                top.pack_start(_badge(Gtk, "ENROLLED ON PROFILE", "gem-cac-badge-blue"), False, False, 0)

            enroll_btn = Gtk.Button(label="Bind to Profile Lock")
            enroll_btn.set_can_focus(False)
            enroll_btn.get_style_context().add_class("gem-os-seg-btn")
            enroll_btn.connect("clicked", lambda _b, c=cert: self._enroll_cert_from_card(c))
            top.pack_end(enroll_btn, False, False, 0)

            ocsp_btn = Gtk.Button(label="Check OCSP (Opt-In)")
            ocsp_btn.set_can_focus(False)
            ocsp_btn.get_style_context().add_class("gem-os-seg-btn")
            ocsp_btn.connect("clicked", lambda _b, c=cert: self._run_opt_in_ocsp(c))
            top.pack_end(ocsp_btn, False, False, 0)

            cn = cert.get("common_name_masked") if self._mask_ids else cert.get("common_name")
            pols = ", ".join(cert.get("certificate_policies") or []) or "Standard X.509"
            rev_st = str(ch.get("revocation_status") or "NOT_CHECKED_OFFLINE")
            nist_ok = "NIST SP 800-78-5 PASS" if cert.get("nist_800_78_compliant", True) else "ALGORITHM WARNING"
            details = (
                f"Subject: {cn}  |  Issuer: {cert.get('issuer_cn', '')}  |  Domain: {cert.get('pki_domain', '')}\n"
                f"Policies: {pols}\n"
                f"Key: {cert.get('key_algorithm', '')} {cert.get('key_bits', '')}-bit ({cert.get('signature_hash_algorithm', '')})  |  "
                f"{nist_ok}  |  Revocation: {rev_st}\n"
                f"Serial: {cert.get('serial_hex', '')}  |  Valid: {str(cert.get('not_before',''))[:10]} to {str(cert.get('not_after',''))[:10]}\n"
                f"SHA-256: {cert.get('sha256_fingerprint', '')}"
            )
            dl = Gtk.Label(label=details, xalign=0)
            dl.set_selectable(True)
            dl.set_line_wrap(True)
            dl.get_style_context().add_class("gem-cac-mono")

            card.pack_start(top, False, False, 0)
            card.pack_start(dl, False, False, 0)
            self.certs_box.pack_start(card, False, False, 0)

        self.certs_box.show_all()

    def _run_challenge_verify(self) -> None:
        pin = self.chal_pin_entry.get_text()
        self.chal_pin_entry.set_text("")
        slot_id = self.chal_slot_combo.get_active_id() or "01"
        target_cert = next((c for c in self._last_certs if c.get("slot_id") == slot_id), None)
        if target_cert is None:
            # Check enrolled cert if not scanned yet
            cac = self.profile_manager.get_cac_security()
            if cac.get("enrolled") and cac.get("slot_id") == slot_id:
                target_cert = {"pem": cac["cert_pem"], "slot_id": slot_id}
        if target_cert is None:
            self.chal_result_lbl.set_text("Scan your CAC first so GEM can load the public key for this slot.")
            return

        self.chal_btn.set_sensitive(False)
        self.chal_result_lbl.set_text("Signing fresh 32-byte CSPRNG challenge inside CAC secure element...")
        pid = str(self.profile_manager.active_profile().get("id") or "")

        def _worker() -> None:
            res = verify_cac_hardware_possession(
                str(target_cert["pem"]),
                pin=pin,
                cert_id=slot_id,
                profile_id=pid,
                require_unexpired=False,
                audit_ledger=self.audit_ledger,
            )
            self._GLib.idle_add(self._on_challenge_done, res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_challenge_done(self, res: dict[str, Any]) -> bool:
        self.chal_btn.set_sensitive(True)
        if res.get("ok"):
            ch = res.get("chain_verification") or {}
            self.chal_result_lbl.set_text(
                f"HARDWARE POSSESSION VERIFIED ({res.get('signature_detail', '')})\n"
                f"Chain: {ch.get('status', '')} · Challenge SHA-256: {str(res.get('challenge_sha256', ''))[:24]}...\n"
                f"Verified UTC: {res.get('verified_at', '')}"
            )
            self._emit_status("Live CAC cryptographic challenge-response verified.")
        else:
            self.chal_result_lbl.set_text(f"FAILED: {res.get('error', 'Verification failed')}")
            self._emit_status(str(res.get("error") or "CAC challenge failed."))
        self.refresh_lockdown_tab()
        return False

    # ------------------------------------------------------------------ Tab 2: Profile Lockdown
    def _build_lockdown_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.lock_tab_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.lock_tab_box.set_border_width(8)
        sw.add(self.lock_tab_box)
        return sw

    def _enroll_cert_from_card(self, cert: dict[str, Any]) -> None:
        act = self.profile_manager.active_profile()
        pid = str(act.get("id") or "")
        policy = getattr(self, "_policy_combo", None)
        pol_val = policy.get_active_id() if policy is not None else "cac_required"
        auto_rm = bool(getattr(self, "_auto_remove_cb", None).get_active()) if hasattr(self, "_auto_remove_cb") else True
        lock_start = bool(getattr(self, "_lock_startup_cb", None).get_active()) if hasattr(self, "_lock_startup_cb") else False
        req_unexp = bool(getattr(self, "_req_unexp_cb", None).get_active()) if hasattr(self, "_req_unexp_cb") else False

        ok, msg, rec_codes = self.profile_manager.enroll_cac(
            pid,
            cert,
            lock_policy=pol_val or "cac_required",
            auto_lock_on_remove=auto_rm,
            lock_on_startup=lock_start,
            require_unexpired=req_unexp,
            generate_recovery=True,
            audit_ledger=self.audit_ledger,
        )
        if ok:
            self._last_recovery_codes = rec_codes
            self.notebook.set_current_page(1)
            if self._on_cac_changed is not None:
                try:
                    self._on_cac_changed()
                except Exception:
                    pass
        self._emit_status(msg)
        self._render_certs_list()
        self.refresh_lockdown_tab()

    def refresh_lockdown_tab(self) -> None:
        Gtk = self._Gtk
        _clear_box(self.lock_tab_box)
        act = self.profile_manager.active_profile()
        pid = str(act.get("id") or "")
        cac = self.profile_manager.get_cac_security(pid)

        # ---- 1. Current Profile Lock Status ----
        st_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        st_card.get_style_context().add_class("gem-cac-card-pink" if cac["enrolled"] else "gem-cac-card")
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tl = Gtk.Label(label=f"Profile Hardware Lock: {act.get('display_name', pid)} ({str(act.get('role', 'member')).title()})", xalign=0)
        tl.get_style_context().add_class("gem-os-app-label")
        top.pack_start(tl, True, True, 0)
        top.pack_end(
            _badge(Gtk, "CAC LOCK ENROLLED" if cac["enrolled"] else "NOT ENROLLED", "gem-cac-badge-ok" if cac["enrolled"] else "gem-cac-badge-warn"),
            False, False, 0,
        )
        st_card.pack_start(top, False, False, 0)

        if cac["enrolled"]:
            rec_left = len(cac.get("recovery_hashes") or [])
            info_txt = (
                f"Bound Certificate: {mask_sensitive_id(cac['subject_cn'])}\n"
                f"Issuer: {cac['issuer_cn']}  |  Slot: {cac['slot_id']}  |  Chain: {cac.get('chain_status') or 'Pinned'}\n"
                f"SHA-256: {cac['cert_sha256']}\n"
                f"Enrolled: {cac['enrolled_at']}  |  Last Verified: {cac['last_verified_at']}  |  Recovery Codes Left: {rec_left}"
            )
        else:
            info_txt = (
                "Bind your CAC/PIV smartcard to require live hardware verification before unlocking this GEM profile. "
                "Scan your CAC on Tab 1 and click 'Bind to Profile Lock', or click 'Quick-Enroll Slot 01 (9A)' below."
            )
        il = Gtk.Label(label=info_txt, xalign=0)
        il.set_line_wrap(True)
        il.set_selectable(True)
        il.get_style_context().add_class("gem-cac-mono" if cac["enrolled"] else "gem-os-settings-sub")
        st_card.pack_start(il, False, False, 0)

        # ---- Policy Controls ----
        pol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pol_lbl = Gtk.Label(label="Unlock Policy:", xalign=0)
        pol_lbl.get_style_context().add_class("gem-os-settings-sub")
        self._policy_combo = Gtk.ComboBoxText()
        self._policy_combo.append("cac_required", "CAC Hardware Required (Strictest · No Password Bypass)")
        self._policy_combo.append("cac_or_password", "CAC Smartcard OR Profile Password")
        self._policy_combo.set_active_id(cac.get("lock_policy") or "cac_required")
        pol_row.pack_start(pol_lbl, False, False, 0)
        pol_row.pack_start(self._policy_combo, True, True, 0)
        st_card.pack_start(pol_row, False, False, 0)

        toggles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._auto_remove_cb = Gtk.CheckButton(label="Auto-lock entire GEM window immediately when CAC card is removed from reader")
        self._auto_remove_cb.set_active(bool(cac.get("auto_lock_on_remove", True)))
        self._lock_startup_cb = Gtk.CheckButton(label="Start GEM locked behind Hardware CAC Shield on next launch")
        self._lock_startup_cb.set_active(bool(cac.get("lock_on_startup", False)))
        self._req_unexp_cb = Gtk.CheckButton(label="Strict active-duty mode: reject expired certificates even if hardware key matches")
        self._req_unexp_cb.set_active(bool(cac.get("require_unexpired", False)))
        toggles.pack_start(self._auto_remove_cb, False, False, 0)
        toggles.pack_start(self._lock_startup_cb, False, False, 0)
        toggles.pack_start(self._req_unexp_cb, False, False, 0)
        st_card.pack_start(toggles, False, False, 0)

        brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if cac["enrolled"]:
            save_pol_btn = Gtk.Button(label="Save Policy")
            save_pol_btn.set_can_focus(False)
            save_pol_btn.get_style_context().add_class("gem-os-seg-btn")
            save_pol_btn.connect("clicked", lambda *_: self._save_cac_policy(pid))
            brow.pack_start(save_pol_btn, False, False, 0)

            lock_btn = Gtk.Button(label="Test Lock GEM Now")
            lock_btn.set_can_focus(False)
            lock_btn.get_style_context().add_class("gem-os-seg-btn")
            lock_btn.connect("clicked", lambda *_: self._trigger_lock_now())
            brow.pack_start(lock_btn, False, False, 0)

            rem_btn = Gtk.Button(label="Remove CAC Lock")
            rem_btn.set_can_focus(False)
            rem_btn.get_style_context().add_class("gem-os-seg-btn")
            rem_btn.connect("clicked", lambda *_: self._unenroll_cac(pid))
            brow.pack_start(rem_btn, False, False, 0)
        else:
            q_btn = Gtk.Button(label="Quick-Enroll Inserted CAC (Slot 01 / 9A)")
            q_btn.set_can_focus(False)
            q_btn.get_style_context().add_class("gem-os-seg-btn")
            q_btn.connect("clicked", lambda *_: self._quick_enroll_slot01())
            brow.pack_start(q_btn, False, False, 0)
        if self._on_open_profiles is not None:
            p_btn = Gtk.Button(label="Open Team Profiles")
            p_btn.set_can_focus(False)
            p_btn.get_style_context().add_class("gem-os-seg-btn")
            p_btn.connect("clicked", lambda *_: self._on_open_profiles())
            brow.pack_end(p_btn, False, False, 0)
        st_card.pack_start(brow, False, False, 0)
        self.lock_tab_box.pack_start(st_card, False, False, 0)

        # ---- 2. One-Time Recovery Codes Banner (only shown right after enrollment) ----
        if self._last_recovery_codes:
            rc_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            rc_card.get_style_context().add_class("gem-cac-card-accent")
            rh = Gtk.Label(label="Save These Single-Use Emergency Recovery Codes Offline (Shown Once)", xalign=0)
            rh.get_style_context().add_class("gem-os-app-label")
            rtxt = Gtk.Label(label="\n".join(self._last_recovery_codes), xalign=0)
            rtxt.set_selectable(True)
            rtxt.get_style_context().add_class("gem-cac-mono")
            rsub = Gtk.Label(
                label="Only salted scrypt hashes are stored in team_profiles.json (0600). Clipboard copies auto-wipe after 20s.",
                xalign=0,
            )
            rsub.get_style_context().add_class("gem-os-settings-sub")
            r_btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            copy_rc = Gtk.Button(label="Copy Codes (Auto-Wipe 20s)")
            copy_rc.set_can_focus(False)
            copy_rc.get_style_context().add_class("gem-os-seg-btn")
            copy_rc.connect("clicked", lambda *_: self._copy_sensitive_with_autowipe("\n".join(self._last_recovery_codes), "Recovery codes"))
            dism = Gtk.Button(label="I Saved My Recovery Codes (Clear from Screen)")
            dism.set_can_focus(False)
            dism.get_style_context().add_class("gem-os-seg-btn")
            dism.connect("clicked", lambda *_: (setattr(self, "_last_recovery_codes", []), self.refresh_lockdown_tab()))
            r_btn_row.pack_start(copy_rc, False, False, 0)
            r_btn_row.pack_start(dism, False, False, 0)
            rc_card.pack_start(rh, False, False, 0)
            rc_card.pack_start(rtxt, False, False, 0)
            rc_card.pack_start(rsub, False, False, 0)
            rc_card.pack_start(r_btn_row, False, False, 0)
            self.lock_tab_box.pack_start(rc_card, False, False, 0)

        # ---- 2b. Air-Gap / SCIF Lockdown, OS Lock & Encrypted Vault (Pillars 1 & 2) ----
        def_cfg = get_defense_security_config()
        ag_on = is_airgap_mode_enabled()
        ag_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        ag_card.get_style_context().add_class("gem-cac-card-pink" if ag_on else "gem-cac-card-accent")
        ag_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ag_title = Gtk.Label(label="Air-Gap / SCIF Mode, OS Desktop Lock & AES-256-GCM Vault", xalign=0)
        ag_title.get_style_context().add_class("gem-os-app-label")
        ag_top.pack_start(ag_title, True, True, 0)
        ag_top.pack_end(
            _badge(Gtk, "AIR-GAP LOCK ACTIVE" if ag_on else "NORMAL NETWORK", "gem-cac-badge-err" if ag_on else "gem-cac-badge-blue"),
            False, False, 0,
        )
        ag_card.pack_start(ag_top, False, False, 0)

        ag_desc = Gtk.Label(
            label=(
                "Air-Gap Mode hard-blocks all non-loopback sockets/URLs across GEM Browser, Hugging Face, GitHub, and OCSP "
                "(127.0.0.1 / ::1 remain open). Encrypted Vault seals files with .nuclide.seal v1 (AES-256-GCM + PBKDF2-SHA-384 600k + CAC 9D)."
            ),
            xalign=0,
        )
        ag_desc.set_line_wrap(True)
        ag_desc.get_style_context().add_class("gem-os-settings-sub")
        ag_card.pack_start(ag_desc, False, False, 0)

        os_lock_cb = Gtk.CheckButton(label="Also lock host OS desktop session (loginctl lock-session) when CAC card is pulled")
        os_lock_cb.set_active(bool(def_cfg.get("os_lock_on_cac_remove", False)))
        os_lock_cb.connect(
            "toggled",
            lambda cb: (
                save_defense_security_config({"os_lock_on_cac_remove": bool(cb.get_active())}),
                self._emit_status(f"OS desktop lock on CAC removal set to {bool(cb.get_active())}."),
            ),
        )
        ag_card.pack_start(os_lock_cb, False, False, 0)

        ag_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ag_btn = Gtk.Button(label="Disable Air-Gap Mode" if ag_on else "Enable Air-Gap / SCIF Mode")
        ag_btn.set_can_focus(False)
        ag_btn.get_style_context().add_class("gem-os-seg-btn")
        ag_btn.connect(
            "clicked",
            lambda *_: (
                set_airgap_mode(not is_airgap_mode_enabled(), audit_ledger=self.audit_ledger),
                self._emit_status("Air-Gap / SCIF Mode updated."),
                self.refresh_lockdown_tab(),
            ),
        )
        v_seal_btn = Gtk.Button(label="Seal File to AES-256-GCM Vault...")
        v_seal_btn.set_can_focus(False)
        v_seal_btn.get_style_context().add_class("gem-os-seg-btn")
        v_seal_btn.connect("clicked", lambda *_: self._vault_seal_dialog())
        v_ver_btn = Gtk.Button(label="Verify .nuclide.seal...")
        v_ver_btn.set_can_focus(False)
        v_ver_btn.get_style_context().add_class("gem-os-seg-btn")
        v_ver_btn.connect("clicked", lambda *_: self._vault_verify_dialog())
        ag_row.pack_start(ag_btn, False, False, 0)
        ag_row.pack_start(v_seal_btn, False, False, 0)
        ag_row.pack_start(v_ver_btn, False, False, 0)
        ag_card.pack_start(ag_row, False, False, 0)
        self.lock_tab_box.pack_start(ag_card, False, False, 0)

        # ---- 3. Tamper-Evident SHA-384 Audit Ledger ----
        aud_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        aud_card.get_style_context().add_class("gem-cac-card")
        chain_ver = self.audit_ledger.verify_chain()
        atop = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        al = Gtk.Label(label="Security Audit Ledger (SHA-384 Hash-Chained · Zero PINs Logged)", xalign=0)
        al.get_style_context().add_class("gem-os-app-label")
        atop.pack_start(al, True, True, 0)
        atop.pack_end(
            _badge(
                Gtk,
                f"{chain_ver.get('status', 'OK')} · {chain_ver.get('entries', 0)} events",
                "gem-cac-badge-ok" if chain_ver.get("ok") else "gem-cac-badge-err",
            ),
            False, False, 0,
        )
        aud_card.pack_start(atop, False, False, 0)

        recent = self.audit_ledger.read_recent(10)
        if recent:
            lines = [
                f"{e.get('ts_utc', '')} | {'OK' if e.get('ok') else 'FAIL':4s} | {e.get('event', ''):18s} | {e.get('detail', '')}"
                for e in reversed(recent)
            ]
            albl = Gtk.Label(label="\n".join(lines), xalign=0)
        else:
            albl = Gtk.Label(label="No CAC security events recorded yet.", xalign=0)
        albl.set_selectable(True)
        albl.set_line_wrap(True)
        albl.get_style_context().add_class("gem-cac-mono")
        aud_card.pack_start(albl, False, False, 0)
        self.lock_tab_box.pack_start(aud_card, False, False, 0)

        self.lock_tab_box.show_all()

    def _quick_enroll_slot01(self) -> None:
        cert = next((c for c in self._last_certs if c.get("slot_id") == "01"), None) or (self._last_certs[0] if self._last_certs else None)
        if cert is not None:
            self._enroll_cert_from_card(cert)
            return
        self._emit_status("Reading inserted CAC slot 01 (9A)...")

        def _worker() -> None:
            res = list_cac_certificates()
            self._GLib.idle_add(self._on_quick_enroll_loaded, res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_quick_enroll_loaded(self, res: dict[str, Any]) -> bool:
        certs = list(res.get("certificates") or [])
        self._last_certs = certs
        cert = next((c for c in certs if c.get("slot_id") == "01"), None) or (certs[0] if certs else None)
        if cert is None:
            self._emit_status(str(res.get("error") or "Insert your CAC smartcard first, then click Quick-Enroll."))
            return False
        self._enroll_cert_from_card(cert)
        return False

    def _save_cac_policy(self, profile_id: str) -> None:
        ok, msg = self.profile_manager.update_cac_policy(
            profile_id,
            lock_policy=self._policy_combo.get_active_id() or "cac_required",
            auto_lock_on_remove=bool(self._auto_remove_cb.get_active()),
            lock_on_startup=bool(self._lock_startup_cb.get_active()),
            require_unexpired=bool(self._req_unexp_cb.get_active()),
        )
        self._emit_status(msg)
        self.refresh_lockdown_tab()
        if ok and self._on_cac_changed is not None:
            try:
                self._on_cac_changed()
            except Exception:
                pass

    def _unenroll_cac(self, profile_id: str) -> None:
        ok, msg = self.profile_manager.unenroll_cac(profile_id, audit_ledger=self.audit_ledger)
        self._last_recovery_codes = []
        self._emit_status(msg)
        self._render_certs_list()
        self.refresh_lockdown_tab()
        if ok and self._on_cac_changed is not None:
            try:
                self._on_cac_changed()
            except Exception:
                pass

    # ------------------------------------------------------------------ Tab 3: PDF Signature Verifier
    def _build_pdf_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_border_width(8)

        # ---- 1. Verify Signed PDF Card ----
        vcard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vcard.get_style_context().add_class("gem-cac-card-accent")
        vh = Gtk.Label(label="Verify PDF & LaTeX Signatures (Ablation Toolkit + Offline DoD CAC Trust)", xalign=0)
        vh.get_style_context().add_class("gem-os-app-label")
        vs = Gtk.Label(
            label="Checks cryptographic CMS/PKCS#7 integrity, total-document coverage, SHA-256/384 digests, offline DoD CA trust chain, and whether the signer matches your inserted or enrolled CAC.",
            xalign=0,
        )
        vs.set_line_wrap(True)
        vs.get_style_context().add_class("gem-os-settings-sub")
        vcard.pack_start(vh, False, False, 0)
        vcard.pack_start(vs, False, False, 0)

        # PDF file row
        prow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pdf_path_entry = Gtk.Entry()
        self.pdf_path_entry.set_placeholder_text("/path/to/document-signed.pdf")
        self.pdf_path_entry.set_hexpand(True)
        pb_btn = Gtk.Button(label="Browse PDF...")
        pb_btn.set_can_focus(False)
        pb_btn.get_style_context().add_class("gem-os-seg-btn")
        pb_btn.connect("clicked", lambda *_: self._browse_file(self.pdf_path_entry, "Select Signed PDF", "*.pdf"))
        prow.pack_start(self.pdf_path_entry, True, True, 0)
        prow.pack_start(pb_btn, False, False, 0)
        vcard.pack_start(prow, False, False, 0)

        # Optional record & source row
        opt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.rec_path_entry = Gtk.Entry()
        self.rec_path_entry.set_placeholder_text("Optional: .signature.json record")
        self.rec_path_entry.set_hexpand(True)
        self.src_path_entry = Gtk.Entry()
        self.src_path_entry.set_placeholder_text("Optional: .tex LaTeX source")
        self.src_path_entry.set_hexpand(True)
        opt_row.pack_start(self.rec_path_entry, True, True, 0)
        opt_row.pack_start(self.src_path_entry, True, True, 0)
        vcard.pack_start(opt_row, False, False, 0)

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.pdf_nocert_cb = Gtk.CheckButton(label="Allow self-signed (skip CA trust check)")
        self.pdf_verify_btn = Gtk.Button(label="Verify PDF Signature")
        self.pdf_verify_btn.set_can_focus(False)
        self.pdf_verify_btn.get_style_context().add_class("gem-os-seg-btn")
        self.pdf_verify_btn.connect("clicked", lambda *_: self._run_pdf_verify())
        act_row.pack_start(self.pdf_nocert_cb, True, True, 0)
        act_row.pack_end(self.pdf_verify_btn, False, False, 0)
        vcard.pack_start(act_row, False, False, 0)

        self.pdf_result_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vcard.pack_start(self.pdf_result_box, False, False, 0)
        root.pack_start(vcard, False, False, 0)

        # ---- 2. Sign PDF Card (Ablation Toolkit / CAC 9C) ----
        scard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scard.get_style_context().add_class("gem-cac-card")
        sh = Gtk.Label(label="Sign an Unsigned PDF (CAC Digital Signature 9C or Self-Signed RSA-3072)", xalign=0)
        sh.get_style_context().add_class("gem-os-app-label")

        srow1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.sign_in_entry = Gtk.Entry()
        self.sign_in_entry.set_placeholder_text("Input unsigned PDF...")
        self.sign_in_entry.set_hexpand(True)
        sb_btn = Gtk.Button(label="Browse...")
        sb_btn.set_can_focus(False)
        sb_btn.get_style_context().add_class("gem-os-seg-btn")
        sb_btn.connect("clicked", lambda *_: self._browse_file(self.sign_in_entry, "Select Unsigned PDF", "*.pdf"))
        srow1.pack_start(self.sign_in_entry, True, True, 0)
        srow1.pack_start(sb_btn, False, False, 0)

        srow2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.sign_mode_combo = Gtk.ComboBoxText()
        self.sign_mode_combo.append("cac_detached", "CAC Hardware Detached Attestation (.cac.sig.json · Zero-argv PIN)")
        self.sign_mode_combo.append("self_signed", "Ablation Embedded PDF RSA-3072 (.pdf + .p7s + .signature.json)")
        self.sign_mode_combo.set_active_id("cac_detached")
        self.sign_signer_entry = Gtk.Entry()
        self.sign_signer_entry.set_placeholder_text("Signer name (for self-signed mode)")
        self.sign_pin_entry = Gtk.Entry()
        self.sign_pin_entry.set_visibility(False)
        self.sign_pin_entry.set_placeholder_text("CAC PIN (CAC mode only)")
        self.sign_btn = Gtk.Button(label="Sign PDF")
        self.sign_btn.set_can_focus(False)
        self.sign_btn.get_style_context().add_class("gem-os-seg-btn")
        self.sign_btn.connect("clicked", lambda *_: self._run_pdf_sign())
        srow2.pack_start(self.sign_mode_combo, False, False, 0)
        srow2.pack_start(self.sign_signer_entry, True, True, 0)
        srow2.pack_start(self.sign_pin_entry, False, False, 0)
        srow2.pack_start(self.sign_btn, False, False, 0)

        self.sign_status_lbl = Gtk.Label(label="", xalign=0)
        self.sign_status_lbl.set_line_wrap(True)
        self.sign_status_lbl.set_selectable(True)
        self.sign_status_lbl.get_style_context().add_class("gem-cac-mono")

        scard.pack_start(sh, False, False, 0)
        scard.pack_start(srow1, False, False, 0)
        scard.pack_start(srow2, False, False, 0)
        scard.pack_start(self.sign_status_lbl, False, False, 0)
        root.pack_start(scard, False, False, 0)

        # ---- 3. Live 12-Control NIST 800-53 / DISA STIG / CISA SSDF Audit & SBOM (Pillar 4) ----
        acard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        acard.get_style_context().add_class("gem-cac-card-accent")
        atop = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ah = Gtk.Label(label="12-Control NIST SP 800-53 / DISA STIG / CISA SSDF Self-Audit & SBOM", xalign=0)
        ah.get_style_context().add_class("gem-os-app-label")
        atop.pack_start(ah, True, True, 0)
        self.audit_score_badge = _badge(Gtk, "READY", "gem-cac-badge-blue")
        atop.pack_end(self.audit_score_badge, False, False, 0)
        acard.pack_start(atop, False, False, 0)

        arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        run_aud_btn = Gtk.Button(label="Run 12-Control Self-Audit")
        run_aud_btn.set_can_focus(False)
        run_aud_btn.get_style_context().add_class("gem-os-seg-btn")
        run_aud_btn.connect("clicked", lambda *_: self._run_defense_audit_ui())
        harden_btn = Gtk.Button(label="Harden FS (0600/0700)")
        harden_btn.set_can_focus(False)
        harden_btn.get_style_context().add_class("gem-os-seg-btn")
        harden_btn.connect("clicked", lambda *_: self._run_harden_fs_ui())
        sbom_btn = Gtk.Button(label="Export CycloneDX 1.5 SBOM")
        sbom_btn.set_can_focus(False)
        sbom_btn.get_style_context().add_class("gem-os-seg-btn")
        sbom_btn.connect("clicked", lambda *_: self._export_sbom_ui())
        arow.pack_start(run_aud_btn, False, False, 0)
        arow.pack_start(harden_btn, False, False, 0)
        arow.pack_start(sbom_btn, False, False, 0)
        acard.pack_start(arow, False, False, 0)

        self.defense_audit_lbl = Gtk.Label(
            label="Click 'Run 12-Control Self-Audit' to verify NIST SP 800-53, DISA ASD STIG, CISA SSDF, filesystem permissions, and supply-chain status.",
            xalign=0,
        )
        self.defense_audit_lbl.set_line_wrap(True)
        self.defense_audit_lbl.set_selectable(True)
        self.defense_audit_lbl.get_style_context().add_class("gem-cac-mono")
        acard.pack_start(self.defense_audit_lbl, False, False, 0)
        root.pack_start(acard, False, False, 0)

        sw.add(root)
        return sw

    def _copy_sensitive_with_autowipe(self, text: str, label: str) -> None:
        from gi.repository import Gdk

        cb = self._Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(text, -1)
        cb.store()
        sec = int(get_defense_security_config().get("clipboard_wipe_seconds", 20))
        schedule_clipboard_wipe(
            lambda: cb.wait_for_text(),
            lambda: (cb.set_text("", -1), cb.clear()),
            text,
            delay_seconds=sec,
            use_glib=True,
        )
        self._emit_status(f"{label} copied to clipboard (scheduled for hash-checked auto-wipe in {sec}s).")

    def _vault_seal_dialog(self) -> None:
        Gtk = self._Gtk
        top = self.widget.get_toplevel()
        parent = top if isinstance(top, Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title="Select File to Seal (.nuclide.seal v1 AES-256-GCM)",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        src_path = ""
        if dlg.run() == Gtk.ResponseType.OK:
            src_path = dlg.get_filename() or ""
        dlg.destroy()
        if not src_path:
            return

        # Use CAC Slot 9D if scanned on card, else prompt for >=12-char passphrase
        slot9d = next((c for c in self._last_certs if c.get("slot_id") == "03" and "RSA" in str(c.get("key_algorithm", "")).upper()), None)
        out_p = f"{src_path}.nuclide.seal"
        if slot9d is not None:
            try:
                res = seal_vault_file(src_path, out_p, cac_cert_pem=str(slot9d["pem"]), cac_slot_id="03", audit_ledger=self.audit_ledger)
                self._emit_status(f"Vault sealed with CAC Slot 9D (RSA-OAEP + AES-256-GCM): {res['envelope_path']}")
                self.refresh_lockdown_tab()
            except Exception as exc:
                self._emit_status(f"CAC 9D vault seal failed: {exc}")
            return

        pdlg = Gtk.Dialog(title="AES-256-GCM Vault Passphrase", parent=parent, flags=0)
        pdlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OK, Gtk.ResponseType.OK)
        box = pdlg.get_content_area()
        box.set_border_width(10)
        box.pack_start(Gtk.Label(label="Enter passphrase (>=12 chars; PBKDF2-HMAC-SHA-384 600,000 iter):", xalign=0), False, False, 4)
        pe = Gtk.Entry()
        pe.set_visibility(False)
        box.pack_start(pe, False, False, 4)
        pdlg.show_all()
        pw = pe.get_text() if pdlg.run() == Gtk.ResponseType.OK else ""
        pe.set_text("")
        pdlg.destroy()
        if not pw:
            return
        try:
            res = seal_vault_file(src_path, out_p, passphrase=pw, audit_ledger=self.audit_ledger)
            self._emit_status(f"Vault sealed (.nuclide.seal v1): {res['envelope_path']} (SHA-384 receipt saved)")
            self.refresh_lockdown_tab()
        except Exception as exc:
            self._emit_status(f"Vault seal failed: {exc}")

    def _vault_verify_dialog(self) -> None:
        Gtk = self._Gtk
        top = self.widget.get_toplevel()
        parent = top if isinstance(top, Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title="Select .nuclide.seal Envelope to Verify",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        env_path = ""
        if dlg.run() == Gtk.ResponseType.OK:
            env_path = dlg.get_filename() or ""
        dlg.destroy()
        if not env_path:
            return
        rec_cand = Path(env_path + ".receipt.json")
        res = verify_vault_seal(env_path, receipt_path=rec_cand if rec_cand.is_file() else None)
        self._emit_status(f"Vault verify [{res['status']}]: {res.get('filename', env_path)} (SHA-256: {str(res.get('envelope_sha256', ''))[:16]}...)")

    def _run_defense_audit_ui(self) -> None:
        rep = run_defense_security_audit(profile_manager=self.profile_manager, audit_ledger=self.audit_ledger)
        ctx = self.audit_score_badge.get_style_context()
        for c in ("gem-cac-badge-ok", "gem-cac-badge-blue", "gem-cac-badge-warn", "gem-cac-badge-err"):
            ctx.remove_class(c)
        ctx.add_class("gem-cac-badge-ok" if rep["ok"] and rep["warned"] == 0 else ("gem-cac-badge-warn" if rep["ok"] else "gem-cac-badge-err"))
        self.audit_score_badge.set_text(f"{rep['score_pct']}% · {rep['passed']}/{rep['total_controls']} PASS")
        lines = [
            f"Audited UTC: {rep['audited_at']}  |  Score: {rep['score_pct']}% (PASS={rep['passed']}, WARN={rep['warned']}, FAIL={rep['failed']})",
            f"Report SHA-384: {rep['report_sha384'][:48]}...",
        ]
        for c in rep["controls"]:
            lines.append(f"  [{c['status']:4s}] {c['id']:7s} ({c['stig_id']}) {c['title']}: {c['evidence']}")
        self.defense_audit_lbl.set_text("\n".join(lines))
        self._emit_status(f"12-Control Defense Self-Audit complete: {rep['score_pct']}% ({rep['passed']} PASS, {rep['warned']} WARN, {rep['failed']} FAIL).")

    def _run_harden_fs_ui(self) -> None:
        res = enforce_local_fs_permissions(audit_ledger=self.audit_ledger)
        self._emit_status(
            f"FS permissions hardened: fixed={res['fixed_count']}, remaining_violations={res['after']['violation_count']}, symlinks={len(res['skipped_symlinks'])}."
        )
        self._run_defense_audit_ui()
        self.refresh_lockdown_tab()

    def _export_sbom_ui(self) -> None:
        out_p = Path.home() / ".local" / "share" / "caustic" / "gem_security_sbom.cdx.json"
        res = generate_cyclonedx_sbom(out_path=out_p)
        self._emit_status(
            f"Exported CycloneDX {res['specVersion']} SBOM ({res['component_count']} components) to {out_p} (SHA-384: {res['sbom_sha384'][:20]}...)."
        )
        self.defense_audit_lbl.set_text(
            f"CycloneDX {res['specVersion']} SBOM exported (0600):\n  Path: {out_p}\n  Components: {res['component_count']}\n  SHA-384: {res['sbom_sha384']}"
        )

    def _browse_file(self, target_entry: Any, title: str, pattern: str) -> None:
        Gtk = self._Gtk
        top = self.widget.get_toplevel()
        parent = top if isinstance(top, Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title=title,
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name(pattern)
        flt.add_pattern(pattern)
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            fname = dlg.get_filename() or ""
            if fname:
                target_entry.set_text(fname)
        dlg.destroy()

    def _run_pdf_verify(self) -> None:
        pdf_p = self.pdf_path_entry.get_text().strip()
        if not pdf_p:
            self._emit_status("Enter or browse to a PDF file to verify.")
            return
        rec_p = self.rec_path_entry.get_text().strip() or None
        src_p = self.src_path_entry.get_text().strip() or None
        no_cert = bool(self.pdf_nocert_cb.get_active())
        exp_fp = self.profile_manager.get_cac_security().get("cert_sha256") or None

        self.pdf_verify_btn.set_sensitive(False)
        self._emit_status(f"Verifying PDF signature and offline DoD CA chain for {Path(pdf_p).name}...")

        def _worker() -> None:
            res = verify_pdf_signature(
                pdf_p,
                record_path=rec_p,
                source_path=src_p,
                no_cert_validation=no_cert,
                expected_cac_sha256=exp_fp,
                check_inserted_cac=True,
                audit_ledger=self.audit_ledger,
            )
            self._GLib.idle_add(self._on_pdf_verify_done, res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_pdf_verify_done(self, res: dict[str, Any]) -> bool:
        Gtk = self._Gtk
        self.pdf_verify_btn.set_sensitive(True)
        _clear_box(self.pdf_result_box)

        verdict = str(res.get("verdict") or "UNKNOWN")
        ok = bool(res.get("ok"))
        badge_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_cls = (
            "gem-cac-badge-ok"
            if verdict == "VERIFIED_TRUSTED_CAC"
            else ("gem-cac-badge-warn" if ok else "gem-cac-badge-err")
        )
        badge_row.pack_start(_badge(Gtk, verdict, b_cls), False, False, 0)
        if res.get("matches_inserted_cac"):
            badge_row.pack_start(
                _badge(Gtk, f"MATCHES INSERTED CAC (SLOT {res.get('matched_cac_slot', '')})", "gem-cac-badge-ok"),
                False, False, 0,
            )
        if res.get("matches_enrolled_profile_cac"):
            badge_row.pack_start(_badge(Gtk, "MATCHES ENROLLED PROFILE CAC", "gem-cac-badge-blue"), False, False, 0)
        self.pdf_result_box.pack_start(badge_row, False, False, 0)

        sig = res.get("signature") or {}
        ch = res.get("chain_verification") or {}
        scert = res.get("signer_certificate") or {}
        lines: list[str] = []
        if res.get("error"):
            lines.append(f"Error: {res['error']}")
        else:
            cn_show = sig.get("common_name_masked") if self._mask_ids else sig.get("common_name")
            lines.extend([
                f"PDF: {res.get('pdf', '')}  |  Signatures: {res.get('signature_count', 0)}  |  Attachments: {res.get('attachments', 'n/a')}",
                f"Signer: {cn_show or '(unknown)'}  |  Type: {sig.get('signature_type', '')} ({sig.get('hash_algorithm', '')})",
                f"Crypto Validation: {sig.get('signature_validation', '')}  |  Total Document Signed: {sig.get('total_document_signed', False)}",
                f"CA Chain Status: {ch.get('status', 'not_checked')} ({res.get('ca_bundle_certs', 0)} local CA certs)",
                f"PDF SHA-256: {res.get('pdf_sha256', '')}",
            ])
            if scert.get("sha256_fingerprint"):
                lines.append(f"Signer Cert SHA-256: {scert['sha256_fingerprint']}")
            for w in res.get("warnings") or []:
                lines.append(f"Note: {w}")
            for e in res.get("errors") or []:
                lines.append(f"Error: {e}")

        lbl = Gtk.Label(label="\n".join(lines), xalign=0)
        lbl.set_selectable(True)
        lbl.set_line_wrap(True)
        lbl.get_style_context().add_class("gem-cac-mono")
        self.pdf_result_box.pack_start(lbl, False, False, 0)
        self.pdf_result_box.show_all()
        self._emit_status(f"PDF verification finished: {verdict}")
        self.refresh_lockdown_tab()
        return False

    def _run_pdf_sign(self) -> None:
        in_p = self.sign_in_entry.get_text().strip()
        if not in_p:
            self.sign_status_lbl.set_text("Choose an unsigned PDF file first.")
            return
        mode = self.sign_mode_combo.get_active_id() or "cac"
        signer = self.sign_signer_entry.get_text().strip() or str(self.profile_manager.active_profile().get("display_name") or "GEM Signer")
        pin = self.sign_pin_entry.get_text()
        self.sign_pin_entry.set_text("")
        out_p = str(Path(in_p).with_name(Path(in_p).stem + "-signed.pdf"))

        self.sign_btn.set_sensitive(False)
        self.sign_status_lbl.set_text(f"Signing {Path(in_p).name} ({mode})...")

        def _worker() -> None:
            try:
                if mode == "cac_detached":
                    res = sign_file_detached_cac(
                        in_p,
                        pin=pin,
                        cert_id="02",
                        audit_ledger=self.audit_ledger,
                    )
                    res["mode"] = "cac_detached"
                else:
                    res = sign_pdf_document(
                        in_p,
                        out_p,
                        mode=mode,
                        signer=signer,
                        force=True,
                        audit_ledger=self.audit_ledger,
                    )
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            self._GLib.idle_add(self._on_pdf_sign_done, res)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_pdf_sign_done(self, res: dict[str, Any]) -> bool:
        self.sign_btn.set_sensitive(True)
        if res.get("ok"):
            if res.get("mode") == "cac_detached":
                self.sign_status_lbl.set_text(
                    f"CAC HARDWARE ATTESTATION SEALED (Zero-argv PKCS#11):\n"
                    f"  Attestation: {res.get('attestation_path', '')}\n"
                    f"  Chain: {(res.get('chain_verification') or {}).get('status', '')}"
                )
            else:
                self.sign_status_lbl.set_text(
                    f"SIGNED & VERIFIED:\n"
                    f"  PDF: {res.get('signed_pdf', '')}\n"
                    f"  Cert: {res.get('certificate_pem', '')}\n"
                    f"  Detached CMS: {res.get('detached_p7s', '')}\n"
                    f"  Record: {res.get('record_json', '')}"
                )
                self.pdf_path_entry.set_text(str(res.get("signed_pdf") or ""))
            self._emit_status(f"Document signed cleanly ({res.get('mode')}).")
        else:
            self.sign_status_lbl.set_text(f"Sign failed: {res.get('error', 'unknown error')}")
            self._emit_status("PDF signing failed.")
        self.refresh_lockdown_tab()
        return False


class GemCacLockOverlay:
    """Opaque full-window Hardware CAC & Profile Lock Shield layered over GEM's Gtk.Overlay."""

    def __init__(
        self,
        *,
        profile_manager: GemProfileManager,
        audit_ledger: CacAuditLedger | None = None,
        on_unlocked: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self.profile_manager = profile_manager
        self.audit_ledger = audit_ledger or CacAuditLedger()
        self._on_unlocked = on_unlocked
        self._busy = False

        # Opaque EventBox traps all pointer events so nothing behind the shield is clickable
        self.root = Gtk.EventBox()
        self.root.set_visible_window(True)
        self.root.get_style_context().add_class("gem-cac-lock-backdrop")
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        self.root.set_no_show_all(True)
        self.root.set_visible(False)

        center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        center.set_halign(Gtk.Align.CENTER)
        center.set_valign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.set_size_request(460, -1)
        card.get_style_context().add_class("gem-cac-lock-card")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="GEM Hardware Lock Shield", xalign=0)
        title.get_style_context().add_class("gem-cac-lock-title")
        self.lock_badge = _badge(Gtk, "LOCKED", "gem-cac-badge-err")
        top_row.pack_start(title, True, True, 0)
        top_row.pack_end(self.lock_badge, False, False, 0)
        card.pack_start(top_row, False, False, 0)

        self.subtitle_lbl = Gtk.Label(label="Authenticate with your CAC smartcard to resume.", xalign=0)
        self.subtitle_lbl.set_line_wrap(True)
        self.subtitle_lbl.get_style_context().add_class("gem-cac-lock-sub")
        card.pack_start(self.subtitle_lbl, False, False, 0)

        # Profile Selector
        prow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        plbl = Gtk.Label(label="Profile:", xalign=0)
        plbl.get_style_context().add_class("gem-cac-lock-sub")
        self.profile_combo = Gtk.ComboBoxText()
        self.profile_combo.connect("changed", lambda *_: self._sync_profile_fields())
        prow.pack_start(plbl, False, False, 0)
        prow.pack_start(self.profile_combo, True, True, 0)
        card.pack_start(prow, False, False, 0)

        # CAC Hardware Section
        self.cac_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.cac_info_lbl = Gtk.Label(label="", xalign=0)
        self.cac_info_lbl.set_line_wrap(True)
        self.cac_info_lbl.get_style_context().add_class("gem-cac-mono")
        cac_in_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pin_entry = Gtk.Entry()
        self.pin_entry.set_visibility(False)
        self.pin_entry.set_placeholder_text("Enter CAC Smartcard PIN...")
        self.pin_entry.set_hexpand(True)
        self.pin_entry.connect("activate", lambda *_: self._on_unlock_cac())
        self.unlock_cac_btn = Gtk.Button(label="Unlock with CAC")
        self.unlock_cac_btn.set_can_focus(False)
        self.unlock_cac_btn.get_style_context().add_class("gem-os-seg-btn")
        self.unlock_cac_btn.connect("clicked", lambda *_: self._on_unlock_cac())
        cac_in_row.pack_start(self.pin_entry, True, True, 0)
        cac_in_row.pack_start(self.unlock_cac_btn, False, False, 0)

        warn_lbl = Gtk.Label(
            label="Warning: CAC cards lock after 3 wrong PINs. GEM never stores or auto-retries PINs.",
            xalign=0,
        )
        warn_lbl.set_line_wrap(True)
        warn_lbl.get_style_context().add_class("gem-cac-lock-warn")

        self.cac_box.pack_start(self.cac_info_lbl, False, False, 0)
        self.cac_box.pack_start(cac_in_row, False, False, 0)
        self.cac_box.pack_start(warn_lbl, False, False, 0)
        self.cac_box.set_no_show_all(True)
        card.pack_start(self.cac_box, False, False, 0)

        # Password Section (hidden when profile enforces cac_required)
        self.pw_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pw_entry = Gtk.Entry()
        self.pw_entry.set_visibility(False)
        self.pw_entry.set_placeholder_text("Profile password...")
        self.pw_entry.set_hexpand(True)
        self.pw_entry.connect("activate", lambda *_: self._on_unlock_password())
        self.unlock_pw_btn = Gtk.Button(label="Unlock")
        self.unlock_pw_btn.set_can_focus(False)
        self.unlock_pw_btn.get_style_context().add_class("gem-os-seg-btn")
        self.unlock_pw_btn.connect("clicked", lambda *_: self._on_unlock_password())
        self.pw_box.pack_start(self.pw_entry, True, True, 0)
        self.pw_box.pack_start(self.unlock_pw_btn, False, False, 0)
        self.pw_box.set_no_show_all(True)
        card.pack_start(self.pw_box, False, False, 0)

        # Emergency Recovery Expander (for CAC-locked profiles)
        self.rec_expander = Gtk.Expander(label="Emergency Recovery Code (Lost / Expired Card)")
        rec_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        rec_box.set_margin_top(6)
        rec_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.rec_entry = Gtk.Entry()
        self.rec_entry.set_placeholder_text("XXXX-XXXX-XXXX-XXXX")
        self.rec_entry.set_hexpand(True)
        self.rec_entry.connect("activate", lambda *_: self._on_unlock_recovery())
        rec_btn = Gtk.Button(label="Recover")
        rec_btn.set_can_focus(False)
        rec_btn.get_style_context().add_class("gem-os-seg-btn")
        rec_btn.connect("clicked", lambda *_: self._on_unlock_recovery())
        rec_row.pack_start(self.rec_entry, True, True, 0)
        rec_row.pack_start(rec_btn, False, False, 0)
        self.rec_unbind_cb = Gtk.CheckButton(label="Unbind lost/expired CAC lock after recovery")
        rec_box.pack_start(rec_row, False, False, 0)
        rec_box.pack_start(self.rec_unbind_cb, False, False, 0)
        self.rec_expander.add(rec_box)
        self.rec_expander.set_no_show_all(True)
        card.pack_start(self.rec_expander, False, False, 0)

        # Feedback Label
        self.feedback_lbl = Gtk.Label(label="", xalign=0)
        self.feedback_lbl.set_line_wrap(True)
        self.feedback_lbl.get_style_context().add_class("gem-cac-lock-sub")
        card.pack_start(self.feedback_lbl, False, False, 0)

        center.pack_start(card, False, False, 0)
        self.root.add(center)

    def is_locked(self) -> bool:
        return bool(self.root.get_visible())

    def show_lock(self, *, reason: str = "") -> None:
        self.profile_manager.lock_workspace()
        self.profile_combo.remove_all()
        active_id = str(self.profile_manager.active_profile().get("id") or "")
        for p in self.profile_manager.profiles:
            pid = str(p.get("id") or "")
            cac = self.profile_manager.get_cac_security(pid)
            tag = " [CAC]" if cac["enrolled"] else (" [PW]" if p.get("has_password") else "")
            self.profile_combo.append(pid, f"{p.get('display_name', pid)} ({str(p.get('role', 'member')).title()}){tag}")
        self.profile_combo.set_active_id(active_id)
        self.feedback_lbl.set_text(reason or "Workspace locked. Authenticate to resume.")
        self.pin_entry.set_text("")
        self.pw_entry.set_text("")
        self.rec_entry.set_text("")
        self.root.set_no_show_all(False)
        self.root.show_all()
        self._sync_profile_fields()
        self.root.set_visible(True)
        if self.cac_box.get_visible():
            self.pin_entry.grab_focus()
        elif self.pw_entry.get_visible():
            self.pw_entry.grab_focus()

    def hide_lock(self) -> None:
        self.pin_entry.set_text("")
        self.pw_entry.set_text("")
        self.rec_entry.set_text("")
        self.root.set_visible(False)
        self.root.set_no_show_all(True)

    def _selected_profile_id(self) -> str:
        return str(self.profile_combo.get_active_id() or self.profile_manager.active_profile().get("id") or "")

    def _sync_profile_fields(self) -> None:
        pid = self._selected_profile_id()
        prof = self.profile_manager.get_profile(pid) or self.profile_manager.active_profile()
        cac = self.profile_manager.get_cac_security(pid)
        has_pw = bool(prof.get("has_password"))

        if cac["enrolled"]:
            present = is_any_smartcard_inserted()
            p_txt = "Smartcard detected in reader" if present else "Insert your CAC smartcard into reader"
            self.cac_info_lbl.set_text(
                f"CAC Bound: {mask_sensitive_id(cac['subject_cn'])} (Slot {cac['slot_id']})\n"
                f"SHA-256: {cac['cert_sha256'][:20]}... · {p_txt}"
            )
            self.cac_box.set_no_show_all(False)
            self.cac_box.show_all()
            self.cac_box.set_no_show_all(True)
            self.rec_expander.set_no_show_all(False)
            self.rec_expander.show_all()
            self.rec_expander.set_no_show_all(True)
            allow_pw = cac.get("lock_policy") == "cac_or_password" and has_pw
            if allow_pw:
                self.pw_box.set_no_show_all(False)
                self.pw_box.show_all()
                self.pw_box.set_no_show_all(True)
            else:
                self.pw_box.set_visible(False)
            self.subtitle_lbl.set_text(
                "Hardware CAC lock active. Insert your CAC and enter your PIN to unlock GEM."
                if not allow_pw
                else "Unlock with your CAC + PIN or your profile password."
            )
        else:
            self.cac_box.set_visible(False)
            self.rec_expander.set_visible(False)
            self.pw_box.set_no_show_all(False)
            self.pw_box.show_all()
            self.pw_box.set_no_show_all(True)
            self.pw_entry.set_visible(has_pw)
            self.unlock_pw_btn.set_label("Unlock Profile")
            self.subtitle_lbl.set_text(
                f"Enter password for {prof.get('display_name', pid)} to unlock GEM."
                if has_pw
                else f"Click Unlock Profile to resume as {prof.get('display_name', pid)}."
            )

    def _finish_unlock(self) -> None:
        self.hide_lock()
        if self._on_unlocked is not None:
            try:
                self._on_unlocked(self.profile_manager.active_profile())
            except Exception:
                pass

    def _on_unlock_cac(self) -> None:
        if self._busy:
            return
        pid = self._selected_profile_id()
        pin = self.pin_entry.get_text()
        self.pin_entry.set_text("")
        self._busy = True
        self.unlock_cac_btn.set_sensitive(False)
        self.feedback_lbl.set_text("Verifying cryptographic CAC challenge-response...")

        def _worker() -> None:
            ok, msg, _res = self.profile_manager.unlock_with_cac(
                pid,
                pin=pin,
                audit_ledger=self.audit_ledger,
            )
            self._GLib.idle_add(self._on_unlock_cac_done, ok, msg)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_unlock_cac_done(self, ok: bool, msg: str) -> bool:
        self._busy = False
        self.unlock_cac_btn.set_sensitive(True)
        self.feedback_lbl.set_text(msg)
        if ok:
            self._finish_unlock()
        return False

    def _on_unlock_password(self) -> None:
        pid = self._selected_profile_id()
        pw = self.pw_entry.get_text()
        self.pw_entry.set_text("")
        ok, msg = self.profile_manager.switch_profile(pid, pw)
        self.feedback_lbl.set_text(msg)
        if ok:
            self._finish_unlock()

    def _on_unlock_recovery(self) -> None:
        pid = self._selected_profile_id()
        code = self.rec_entry.get_text()
        self.rec_entry.set_text("")
        unbind = bool(self.rec_unbind_cb.get_active())
        ok, msg = self.profile_manager.unlock_with_recovery_code(
            pid,
            code,
            unbind_cac=unbind,
            audit_ledger=self.audit_ledger,
        )
        self.feedback_lbl.set_text(msg)
        if ok:
            self._finish_unlock()
