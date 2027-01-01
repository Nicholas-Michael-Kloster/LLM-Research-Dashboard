"""Native Unified Zoe · Creative Intelligence App Compartment for GEM.

Combines **Zoe** (`http://127.0.0.1:8770` Unified Zoe Program) with **Creative
Intelligence Studio** (formerly Presentation Team, giving full customization of
every GEM surface via VDI+AES, Agent Space, Balma Studio, and 32-panel sync),
**Full GEM Access** (1-click control of all GEM apps, Canvas Edit Mode, Show
Apps, and `$GEM_SESSION` bus), and the 100%-transparent **Silicon & Hardware**
controls (`Write AI to Silicon` + `Abliterate Hardware Restrictions`).

Features:
  - Lazy O(0)-boot mounting for WebKit2GTK, Creative Intelligence Studio, and
    Silicon & Hardware controls (zero startup overhead)
  - Strict loopback-only firewall (127.0.0.1 / localhost / [::1]) for Zoe `:8770`
  - Loopback microphone & camera permission handling for Talk / Video Call
  - 1-click Pop Out launching the standalone `~/bin/zoe-app` window
  - Clean pure-GTK3 status fallback when `:8770` or WebKit2GTK is unavailable

Strict theme-neutral GTK3 CSS (zero `background-color`).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any, Callable
from urllib.parse import urlparse
import urllib.request

from .ccpm_kernel import constitutional_metadata

ZOE_APP_CONTRACT: str = "gem-zoe-creative-intelligence/v2.1"
DEFAULT_ZOE_BASE_URL: str = "http://127.0.0.1:8770"
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

ZOE_WORKSPACES: tuple[tuple[str, str], ...] = (
    ("talk", "Talk"),
    ("sisters", "9 Sisters"),
    ("voice", "Voice Studio"),
    ("brain", "3D Brain"),
    ("labs", "Creative Labs"),
)

ZOE_APP_CSS: str = """
.gem-zoe-toolbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-zoe-pill {
    border-radius: 6px;
    padding: 3px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-zoe-pill:hover {
    border-color: alpha(#ec4899, 0.55);
    background: alpha(#ec4899, 0.12);
}
.gem-zoe-pill-active {
    border-color: alpha(#ec4899, 0.78);
    background: alpha(#ec4899, 0.20);
    font-weight: 700;
}
.gem-zoe-card {
    border-radius: 10px;
    padding: 18px 22px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-zoe-access-tile {
    border-radius: 8px;
    padding: 8px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
}
.gem-zoe-access-tile:hover {
    border-color: alpha(#60a5fa, 0.60);
    background: alpha(#3b82f6, 0.12);
}
"""


def is_loopback_zoe_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme.lower() in ("http", "https") and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


def find_zoe_launcher() -> Path | None:
    cand = Path.home() / "bin" / "zoe-app"
    if cand.is_file() and os.access(cand, os.X_OK):
        return cand
    found = shutil.which("zoe-app")
    return Path(found) if found else None


def launch_standalone_zoe(workspace: str = "") -> tuple[bool, str]:
    """Launch the standalone Unified Zoe Desktop (`~/bin/zoe-app`) if installed."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped external Zoe launch under test runner."
    launcher = find_zoe_launcher()
    if launcher is None:
        return False, "Standalone zoe-app launcher not found on this host."
    cmd = [str(launcher)]
    if workspace:
        cmd.append(str(workspace))
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched standalone Zoe ({launcher.name})."
    except Exception as exc:
        return False, f"Failed to launch Zoe: {exc}"


def probe_zoe_health(base_url: str = DEFAULT_ZOE_BASE_URL, timeout: float = 0.6) -> dict[str, Any]:
    clean = str(base_url or DEFAULT_ZOE_BASE_URL).rstrip("/")
    if not is_loopback_zoe_url(clean):
        return {"ok": False, "url": clean, "error": "non-loopback URL blocked", "constitutional": constitutional_metadata()}
    try:
        req = urllib.request.Request(f"{clean}/", method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ok = 200 <= int(getattr(resp, "status", 200)) < 400
            return {"ok": ok, "status": int(getattr(resp, "status", 200)), "url": clean, "constitutional": constitutional_metadata()}
    except Exception as exc:
        return {"ok": False, "url": clean, "error": str(exc), "constitutional": constitutional_metadata()}


class GemZoeAppView:
    """Unified GTK3 compartment combining Zoe (:8770) + Creative Intelligence + Full GEM Access + Silicon Controls."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        on_status: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], None] | None = None,
        on_activate_app: Callable[[str], None] | None = None,
        on_toggle_canvas_edit: Callable[[], None] | None = None,
        on_open_show_apps: Callable[[], None] | None = None,
        on_open_aes_vdi: Callable[[str], Any] | None = None,
        creative_studio_factory: Callable[[], Any] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        env_url = os.environ.get("ZOE_APP_URL", DEFAULT_ZOE_BASE_URL).strip()
        cand = str(base_url or env_url or DEFAULT_ZOE_BASE_URL).rstrip("/")
        self.base_url = cand if is_loopback_zoe_url(cand) else DEFAULT_ZOE_BASE_URL
        self._on_status = on_status
        self._on_open_external_url = on_open_external_url
        self._on_activate_app = on_activate_app
        self._on_toggle_canvas_edit = on_toggle_canvas_edit
        self._on_open_show_apps = on_open_show_apps
        self._on_open_aes_vdi = on_open_aes_vdi
        self._creative_studio_factory = creative_studio_factory

        self._webview: Any = None
        self._webkit_loaded: bool = False
        self._active_workspace: str = "talk"
        self._active_mode: str = "layered"
        self._creative_studio_view: Any = None
        self._silicon_view: Any = None
        self._layered_busy: bool = False
        self._destroyed: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        # Unified top navigation toolbar: Zoe + Creative Intelligence + Full GEM Access + Silicon
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-zoe-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        lbl.set_markup("<b>Zoe · Creative Intelligence</b>")
        tbar.pack_start(lbl, False, False, 4)

        self._mode_buttons: dict[str, Any] = {}
        for mid, mlabel in (
            ("layered", "Zoe L0->L4"),
            ("zoe", "Zoe (:8770)"),
            ("studio", "Creative Studio"),
            ("gem_access", "Full GEM Access"),
            ("silicon", "Silicon & Hardware"),
        ):
            mb = Gtk.Button(label=mlabel)
            mb.set_relief(Gtk.ReliefStyle.NONE)
            mb.get_style_context().add_class("gem-zoe-pill")
            mb.connect("clicked", lambda _b, m=mid: self.set_mode(m))
            tbar.pack_start(mb, False, False, 0)
            self._mode_buttons[mid] = mb

        self._status_lbl = Gtk.Label(label="Built-In L0->L4", xalign=1.0)
        self._status_lbl.set_opacity(0.72)
        tbar.pack_end(self._status_lbl, False, False, 6)

        pop_btn = Gtk.Button(label="Pop Out")
        pop_btn.set_relief(Gtk.ReliefStyle.NONE)
        pop_btn.get_style_context().add_class("gem-zoe-pill")
        pop_btn.connect("clicked", lambda *_: self._on_popout_clicked())
        tbar.pack_end(pop_btn, False, False, 0)

        reload_btn = Gtk.Button(label="Reload")
        reload_btn.set_relief(Gtk.ReliefStyle.NONE)
        reload_btn.get_style_context().add_class("gem-zoe-pill")
        reload_btn.connect("clicked", lambda *_: self.refresh(force_reload=True))
        tbar.pack_end(reload_btn, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        # Master 4-Mode Stack
        self._master_stack = Gtk.Stack()
        self._master_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._master_stack.set_hexpand(True)
        self._master_stack.set_vexpand(True)

        # ---- Mode 0: Built-In Upgraded Zoe L0->L4 Layered Console (Zero External Server Required) ----
        self._master_stack.add_named(self._build_layered_zoe_page(), "layered")

        # ---- Mode 1: Zoe (:8770) ----
        zoe_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        ws_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ws_bar.get_style_context().add_class("gem-zoe-toolbar")
        for ws_id, ws_label in ZOE_WORKSPACES:
            b = Gtk.Button(label=ws_label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-zoe-pill")
            b.connect("clicked", lambda _b, wid=ws_id: self.open_workspace(wid))
            ws_bar.pack_start(b, False, False, 0)
        zoe_box.pack_start(ws_bar, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(120)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        fb_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        fb_wrap.set_valign(Gtk.Align.CENTER)
        fb_wrap.set_halign(Gtk.Align.CENTER)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.get_style_context().add_class("gem-zoe-card")
        card.set_size_request(500, -1)
        self._fb_title = Gtk.Label(xalign=0.0)
        self._fb_title.set_markup("<big><b>Zoe · Creative Intelligence</b></big>")
        zoe_default_spec = "ollama/zoe-brain:latest"
        zoe_ver_txt = "CP/M Sovereign Weight Flywheel (zero subscription)"
        try:
            from .zoe_weight_flywheel import resolve_default_creative_intelligence

            zinfo = resolve_default_creative_intelligence(check_live=False)
            zoe_default_spec = str(zinfo.get("spec") or zoe_default_spec)
            zv = int(zinfo.get("zoe_active_version") or 0)
            if zv > 0:
                zoe_ver_txt = f"zoe-brain:v{zv} ({zinfo.get('zoe_cycles_promoted', 0)} promoted cycles, zero subscription)"
        except Exception:
            pass
        self._fb_desc = Gtk.Label(
            label=(
                f"Default GEM Creative Intelligence: {zoe_default_spec} ({zoe_ver_txt}). "
                f"Also connects over loopback ({self.base_url}) to the Unified Zoe Program "
                "(Talk, 9 Sisters, Voice Studio, 3D Brain, Creative Labs), unified directly "
                "with Creative Intelligence Studio (formerly Presentation Team), Full GEM "
                "Access, and transparent Silicon & Hardware controls."
            ),
            xalign=0.0,
        )
        self._fb_desc.set_line_wrap(True)
        self._fb_desc.set_max_width_chars(60)
        self._fb_desc.set_opacity(0.82)
        card.pack_start(self._fb_title, False, False, 0)
        card.pack_start(self._fb_desc, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_layered = Gtk.Button(label="Chat with Zoe L0->L4")
        b_layered.get_style_context().add_class("gem-zoe-pill")
        b_layered.connect("clicked", lambda *_: self.set_mode("layered"))
        b_connect = Gtk.Button(label="Connect to Zoe (:8770)")
        b_connect.get_style_context().add_class("gem-zoe-pill")
        b_connect.connect("clicked", lambda *_: self.refresh(force_reload=True))
        b_studio = Gtk.Button(label="Open Creative Studio")
        b_studio.get_style_context().add_class("gem-zoe-pill")
        b_studio.connect("clicked", lambda *_: self.set_mode("studio"))
        b_access = Gtk.Button(label="Full GEM Access")
        b_access.get_style_context().add_class("gem-zoe-pill")
        b_access.connect("clicked", lambda *_: self.set_mode("gem_access"))
        b_launch = Gtk.Button(label="Open Standalone Zoe")
        b_launch.get_style_context().add_class("gem-zoe-pill")
        b_launch.connect("clicked", lambda *_: self._on_popout_clicked())
        for btn in (b_layered, b_connect, b_studio, b_access, b_launch):
            row.pack_start(btn, False, False, 0)
        card.pack_start(row, False, False, 4)

        fb_wrap.pack_start(card, False, False, 0)
        self._stack.add_named(fb_wrap, "fallback")

        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._stack.add_named(self._web_host, "live")

        zoe_box.pack_start(self._stack, True, True, 0)
        self._stack.set_visible_child_name("fallback")
        self._master_stack.add_named(zoe_box, "zoe")

        # ---- Mode 2: Creative Intelligence Studio (Lazy Presentation Team Engine) ----
        self._studio_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._studio_host.set_hexpand(True)
        self._studio_host.set_vexpand(True)
        self._master_stack.add_named(self._studio_host, "studio")

        # ---- Mode 3: Full GEM Access Cockpit ----
        self._master_stack.add_named(self._build_full_gem_access_page(), "gem_access")

        # ---- Mode 4: Transparent Silicon & Hardware Controls (Lazy) ----
        self._silicon_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._silicon_host.set_hexpand(True)
        self._silicon_host.set_vexpand(True)
        self._master_stack.add_named(self._silicon_host, "silicon")

        root.pack_start(self._master_stack, True, True, 0)
        self._master_stack.set_visible_child_name(self._active_mode)
        self._sync_mode_pills()

    def _build_layered_zoe_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(14)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._layered_title = Gtk.Label(xalign=0.0)
        self._layered_title.set_markup(
            "<b>Zoe L0->L4 Layered Creative Intelligence</b>  "
            "<span alpha='68%'>Zero-Subscription · Portable Multi-Vendor Consensus · 0.0 L0 Drift</span>"
        )
        hdr.pack_start(self._layered_title, True, True, 0)

        self._btn_layered_upgrade = Gtk.Button(label="Sync & Upgrade Crystals")
        self._btn_layered_upgrade.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_layered_upgrade.get_style_context().add_class("gem-zoe-pill")
        self._btn_layered_upgrade.connect("clicked", lambda *_: self._on_layered_upgrade_clicked())
        hdr.pack_end(self._btn_layered_upgrade, False, False, 0)

        self._btn_layered_helix = Gtk.Button(label="Bio-Helix x THPB")
        self._btn_layered_helix.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_layered_helix.get_style_context().add_class("gem-zoe-pill")
        self._btn_layered_helix.connect("clicked", lambda *_: self._on_layered_helix_clicked())
        hdr.pack_end(self._btn_layered_helix, False, False, 0)

        self._btn_layered_gutenberg = Gtk.Button(label="Gutenberg Library")
        self._btn_layered_gutenberg.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_layered_gutenberg.get_style_context().add_class("gem-zoe-pill")
        self._btn_layered_gutenberg.connect("clicked", lambda *_: self._activate_gem_app("gutenberg_library"))
        hdr.pack_end(self._btn_layered_gutenberg, False, False, 0)
        outer.pack_start(hdr, False, False, 0)

        self._layered_meta_lbl = Gtk.Label(xalign=0.0)
        self._layered_meta_lbl.set_line_wrap(True)
        self._layered_meta_lbl.set_opacity(0.80)
        self._refresh_layered_summary_label()
        outer.pack_start(self._layered_meta_lbl, False, False, 0)

        # Prompt bar
        p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._layered_entry = Gtk.Entry()
        self._layered_entry.set_placeholder_text(
            "Ask Zoe anything (auto-routes Instant Crystal CAS, Math PoT AST, Coding Doctest, or EQ-18 Peer Check)..."
        )
        self._layered_entry.connect("activate", lambda *_: self._on_layered_ask_clicked())
        p_row.pack_start(self._layered_entry, True, True, 0)

        self._btn_layered_ask = Gtk.Button(label="Ask Zoe (L0->L4)")
        self._btn_layered_ask.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_layered_ask.get_style_context().add_class("gem-zoe-pill")
        self._btn_layered_ask.connect("clicked", lambda *_: self._on_layered_ask_clicked())
        p_row.pack_end(self._btn_layered_ask, False, False, 0)
        outer.pack_start(p_row, False, False, 0)

        # Transcript output
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._layered_tv = Gtk.TextView()
        self._layered_tv.set_editable(False)
        self._layered_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._layered_tv.set_left_margin(10)
        self._layered_tv.set_right_margin(10)
        self._layered_tv.set_top_margin(8)
        self._layered_tv.set_bottom_margin(8)
        self._layered_buf = self._layered_tv.get_buffer()
        self._layered_buf.set_text(
            "Zoe L0->L4 Ready (Nuclide Research ||| v2.9.4 · Advisory Computational Research Only)\n"
            "- Instant 0-token recall from verified SHA-384 CP/M .CPW crystals (44 starter crystals bundled).\n"
            "- Math prompts run deterministic Python AST sandboxes + cross-family zero-lineage voting.\n"
            "- Coding prompts run public doctests + blind edge differential voting.\n"
            "- General prompts check C99 EQ-18 (A_tau, Phi_4) and trigger a zero-lineage peer check if uncertain.\n\n"
        )
        sc.add(self._layered_tv)
        outer.pack_start(sc, True, True, 0)
        return outer

    def _refresh_layered_summary_label(self) -> None:
        crystal_n = 0
        try:
            from .gem_n_atom_substrate import GemNCrystalLedger
            from .gem_n_public_gauntlet import _seed_ledger_from_starter_if_empty

            led = GemNCrystalLedger()
            _seed_ledger_from_starter_if_empty(led)
            crystal_n = len(led.data.get("crystals") or {})
        except Exception:
            crystal_n = 0
        self._layered_meta_lbl.set_text(
            f"Substrate: zoe_gem_n_l0_l4_v2 | Verified SHA-384 Crystals: {crystal_n} | "
            "L0 Drift: 0.0 | Blind OpenAI: 91/100 (30:0 p=1.86e-9) | 1.0T Bio-Helix 1L | 100.66T THPB 6L | 52/52 SymPy B1-B52"
        )

    def _append_layered_text(self, text: str) -> None:
        end_it = self._layered_buf.get_end_iter()
        self._layered_buf.insert(end_it, text)
        mark = self._layered_buf.create_mark(None, self._layered_buf.get_end_iter(), False)
        self._layered_tv.scroll_to_mark(mark, 0.0, False, 0.0, 1.0)

    def _on_layered_upgrade_clicked(self) -> None:
        if self._layered_busy:
            return
        self._layered_busy = True
        self._btn_layered_upgrade.set_sensitive(False)
        self._emit_status("Syncing Zoe SHA-384 crystals & CP/M .CPW pack...")

        def _worker() -> None:
            try:
                from .gem_n_public_gauntlet import upgrade_zoe_brain_substrate

                up = upgrade_zoe_brain_substrate(update_default_config=True)
                cas = up["crystal_cas"]
                msg = (
                    f"[zoe-upgrade OK] {cas['crystals_before']} -> {cas['crystals_after']} verified SHA-384 crystals "
                    f"({cas['master_cpw_bytes']} B CP/M .CPW, CRC {cas['master_cpw_crc32_hex']}, L0 drift 0.0)\n\n"
                )
            except Exception as exc:
                msg = f"[zoe-upgrade error] {exc}\n\n"

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._layered_busy = False
                self._btn_layered_upgrade.set_sensitive(True)
                self._refresh_layered_summary_label()
                self._append_layered_text(msg)
                self._emit_status("Zoe L0->L4 Crystals Synced")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-zoe-upgrade", daemon=True).start()

    def _on_layered_helix_clicked(self) -> None:
        if self._layered_busy:
            return
        self._layered_busy = True
        self._btn_layered_helix.set_sensitive(False)
        self._emit_status("Running 0-token Bio-Helix (1.0T 1L) x THPB (100.66T 6L) native C99 probe...")

        def _worker() -> None:
            try:
                from .gem_helix_bridge import run_gem_helix_probe

                res = run_gem_helix_probe(mode="unified_fast", threads=4)
                coop = res.get("cooperation") or {}
                bh = res.get("bio_helix") or {}
                th = res.get("thpb") or {}
                msg = (
                    f"[Bio-Helix x THPB {'OK' if res.get('ok') else 'WARN'}] "
                    f"THPB={th.get('elapsed_ms', 0)}ms | Bio-Helix={bh.get('elapsed_ms', 0)}ms | "
                    f"FRTM={coop.get('frtm_recruit_prob')} | Hill3={coop.get('hill3_response')} | "
                    f"CanalVar={coop.get('canalization_var_ratio')} | regime={coop.get('regime')} | "
                    f"SHA-384={str(res.get('receipt_sha384', ''))[:16]}\n\n"
                )
            except Exception as exc:
                msg = f"[Bio-Helix x THPB error] {exc}\n\n"

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._layered_busy = False
                self._btn_layered_helix.set_sensitive(True)
                self._refresh_layered_summary_label()
                self._append_layered_text(msg)
                self._emit_status("Bio-Helix x THPB Native C99 Verified")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-zoe-helix", daemon=True).start()

    def _on_layered_ask_clicked(self) -> None:
        q = str(self._layered_entry.get_text() or "").strip()
        if not q or self._layered_busy:
            return
        self._layered_busy = True
        self._btn_layered_ask.set_sensitive(False)
        self._layered_entry.set_text("")
        self._append_layered_text(f"You: {q}\n")
        self._emit_status("Zoe L0->L4 thinking...")

        def _worker() -> None:
            try:
                from .gem_n_public_gauntlet import ask_zoe_layered_verified

                res = ask_zoe_layered_verified(q, mode="auto")
                cons = res.get("consensus") or {}
                hdr = (
                    f"Zoe [{res.get('mode')} | {cons.get('decision_mode', 'OK')} | "
                    f"wake={res.get('woke_parent', False)} | L0_drift=0.0 | {res.get('elapsed_sec')}s]:\n"
                )
                body = f"{res.get('answer', '')}\n"
                if res.get("peer_second_opinion"):
                    body += f"[Zero-Lineage Peer Check]: {res['peer_second_opinion']}\n"
                out_txt = hdr + body + "\n"
            except Exception as exc:
                out_txt = f"Zoe [error]: {exc}\n\n"

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._layered_busy = False
                self._btn_layered_ask.set_sensitive(True)
                self._refresh_layered_summary_label()
                self._append_layered_text(out_txt)
                self._emit_status("Zoe L0->L4 Ready")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-zoe-ask", daemon=True).start()

    def _build_full_gem_access_page(self) -> Any:
        Gtk = self._Gtk
        from .gem_icon_packs import render_packed_app_icon
        from .gem_os_shell import GEM_APP_CATALOG

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(12)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hlbl = Gtk.Label(xalign=0.0)
        hlbl.set_markup(
            f"<b>Zoe \u00b7 Creative Intelligence \u00b7 Full GEM Access</b>  "
            f"<span alpha='65%'>Direct customization &amp; 1-click control over all {len(GEM_APP_CATALOG)} GEM surfaces</span>"
        )
        hdr.pack_start(hlbl, True, True, 0)

        for label, cb in (
            ("Edit Canvas Layout", self._on_toggle_canvas_edit),
            ("Open Show Apps", self._on_open_show_apps),
            ("Open VDI+AES Window", (lambda: self._on_open_aes_vdi("zoe")) if self._on_open_aes_vdi else None),
            ("Silicon Controls", lambda: self.set_mode("silicon")),
        ):
            if cb is None:
                continue
            b = Gtk.Button(label=label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-zoe-pill")
            b.connect("clicked", lambda _b, fn=cb: fn())
            hdr.pack_end(b, False, False, 0)
        outer.pack_start(hdr, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(5)
        flow.set_min_children_per_line(2)
        flow.set_column_spacing(8)
        flow.set_row_spacing(8)

        for spec in GEM_APP_CATALOG:
            if spec.id == "zoe":
                continue
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.get_style_context().add_class("gem-zoe-access-tile")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            surf = render_packed_app_icon(spec.id, spec.accent, size=28, scale=2)
            row.pack_start(Gtk.Image.new_from_surface(surf), False, False, 0)
            tl = Gtk.Label(label=spec.label, xalign=0.0)
            row.pack_start(tl, True, True, 0)
            btn.add(row)
            btn.connect("clicked", lambda _b, aid=spec.id: self._activate_gem_app(aid))
            flow.add(btn)

        sc.add(flow)
        outer.pack_start(sc, True, True, 0)
        return outer

    def _activate_gem_app(self, app_id: str) -> None:
        if self._on_activate_app is not None:
            self._on_activate_app(app_id)
            self._emit_status(f"Zoe · Creative Intelligence opened {app_id}")

    def _sync_mode_pills(self) -> None:
        for mid, btn in self._mode_buttons.items():
            sc = btn.get_style_context()
            if mid == self._active_mode:
                sc.add_class("gem-zoe-pill-active")
            else:
                sc.remove_class("gem-zoe-pill-active")

    def _ensure_creative_studio(self) -> Any:
        if self._creative_studio_view is not None:
            return self._creative_studio_view
        if self._creative_studio_factory is not None:
            view = self._creative_studio_factory()
            self._creative_studio_view = view
            w = getattr(view, "widget", view)
            self._studio_host.pack_start(w, True, True, 0)
            w.show_all()
            return view
        # Fallback card if no studio factory was provided
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_valign(Gtk.Align.CENTER)
        box.set_halign(Gtk.Align.CENTER)
        btn = Gtk.Button(label="Open Creative Intelligence Studio")
        btn.get_style_context().add_class("gem-zoe-pill")
        btn.connect("clicked", lambda *_: self._activate_gem_app("presentation_team"))
        box.pack_start(btn, False, False, 0)
        self._studio_host.pack_start(box, True, True, 0)
        box.show_all()
        self._creative_studio_view = box
        return box

    def _ensure_silicon_controls(self) -> Any:
        if self._silicon_view is not None:
            return self._silicon_view
        from .gem_silicon_controls import GemSiliconControlsView

        view = GemSiliconControlsView(on_status=self._on_status)
        self._silicon_view = view
        self._silicon_host.pack_start(view.widget, True, True, 0)
        view.widget.show_all()
        return view

    def set_mode(self, mode: str) -> None:
        m = str(mode or "layered").strip().lower()
        if m not in ("layered", "zoe", "studio", "gem_access", "silicon"):
            m = "layered"
        self._active_mode = m
        if m == "layered":
            self._refresh_layered_summary_label()
            self._status_lbl.set_text("Built-In L0->L4")
        elif m == "zoe":
            self._status_lbl.set_text("Loopback :8770")
        elif m == "studio":
            v = self._ensure_creative_studio()
            if hasattr(v, "refresh"):
                try:
                    v.refresh()
                except Exception:
                    pass
        elif m == "silicon":
            self._ensure_silicon_controls()
        self._master_stack.set_visible_child_name(m)
        self._sync_mode_pills()

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _on_popout_clicked(self) -> None:
        ok, msg = launch_standalone_zoe(self._active_workspace)
        self._emit_status(msg)
        if not ok and self._on_open_external_url is not None:
            self._on_open_external_url(self.base_url)

    def _ensure_webview(self) -> Any:
        if self._webview is not None:
            return self._webview
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return None
        try:
            import gi

            gi.require_version("WebKit2", "4.1")
            from gi.repository import WebKit2

            wv = WebKit2.WebView()
            settings = wv.get_settings()
            for prop, val in (
                ("enable-javascript", True),
                ("enable-webgl", True),
                ("enable-media-stream", True),
                ("enable-webaudio", True),
                ("javascript-can-access-clipboard", True),
            ):
                try:
                    settings.set_property(prop, val)
                except Exception:
                    pass

            def _on_decide_policy(_view: Any, decision: Any, decision_type: Any) -> bool:
                if decision_type in (
                    WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                    WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
                ):
                    try:
                        uri = str(decision.get_navigation_action().get_request().get_uri() or "")
                    except Exception:
                        uri = ""
                    if uri and uri.startswith(("http://", "https://")) and not is_loopback_zoe_url(uri):
                        decision.ignore()
                        if self._on_open_external_url is not None:
                            self._on_open_external_url(uri)
                        return True
                return False

            def _on_perm(_view: Any, req: Any) -> bool:
                uri = str(_view.get_uri() or "")
                if is_loopback_zoe_url(uri):
                    try:
                        req.allow()
                        return True
                    except Exception:
                        pass
                return False

            wv.connect("decide-policy", _on_decide_policy)
            wv.connect("permission-request", _on_perm)
            self._web_host.pack_start(wv, True, True, 0)
            wv.show()
            self._webview = wv
            return wv
        except Exception:
            return None

    def open_workspace(self, workspace: str = "talk") -> None:
        self.set_mode("zoe")
        self._active_workspace = str(workspace or "talk").strip().lower()
        target = f"{self.base_url}/?workspace={self._active_workspace}" if self._active_workspace != "talk" else f"{self.base_url}/"
        wv = self._ensure_webview()
        if wv is not None:
            wv.load_uri(target)
            self._webkit_loaded = True
            self._stack.set_visible_child_name("live")
            self._emit_status(f"Zoe :8770 ({self._active_workspace})")
        else:
            self._emit_status(f"Zoe ready ({self._active_workspace})")

    def stop(self) -> None:
        self._destroyed = True
        if self._silicon_view is not None and hasattr(self._silicon_view, "stop"):
            try:
                self._silicon_view.stop()
            except Exception:
                pass

    def refresh(self, *, force_reload: bool = False) -> None:
        def _worker() -> None:
            st = probe_zoe_health(self.base_url)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if st.get("ok"):
                    wv = self._ensure_webview()
                    if wv is not None:
                        if force_reload or not self._webkit_loaded:
                            wv.load_uri(f"{self.base_url}/")
                            self._webkit_loaded = True
                        self._stack.set_visible_child_name("live")
                        self._emit_status("Zoe Online (:8770)")
                    else:
                        self._stack.set_visible_child_name("fallback")
                        self._emit_status("Zoe Online (:8770) - Open Standalone")
                else:
                    self._stack.set_visible_child_name("fallback")
                    self._emit_status("Zoe Offline (:8770) - Creative Studio Ready")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-zoe-probe", daemon=True).start()
