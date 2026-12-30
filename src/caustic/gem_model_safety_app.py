"""Native Model Safety & Downloaded-Weight Security Scanner App for GEM OS.

Turns GEM's 5-layer open-weight supply-chain & sleeper-backdoor vetting engine
(``src/caustic/supply_chain_vet.py``) into:
  1. A dedicated GEM desktop app (``model_safety`` / ``GemModelSafetyAppView``)
     with 4 focused tabs: Scan Model, Downloaded Models, Receipts Ledger, and
     Policy & Auto-Scan.
  2. A persistent SHA-384-sealed safety receipt ledger
     (``~/.local/share/caustic/model_safety_receipts.json``, ``0600``) shared
     live across Model Safety, Model Rack (``models``), and Hugging Face
     (``huggingface``) so every downloaded model displays a real badge
     (``SAFE``, ``WARN``, ``QUARANTINE``, or ``UNSCANNED``).
  3. Automatic zero-execution post-download safety screening (Layer 0 load-time
     pickle/safetensors/Keras/auto_map scanner + Layer 1 GGUF KV/chat_template/
     Modelfile injection audit, 0 inference tokens) whenever a model is pulled
     from Hugging Face or Model Rack.

Honest Theoretical Limit (Goldwasser et al., FOCS 2022; Theorem 1 gamma_ID = 0):
  Static and black-box pre-deployment checks sharply reduce supply-chain risk
  (pickle RCE, poisoned chat templates, commodity sleeper triggers), while live
  Cross-Family Tool VPIN (Layer 3) and ABLATION Dominator CLR firewall (Layer 4)
  provide zero-trigger-knowledge runtime containment.

Theme-neutral GTK3 CSS (zero ``background-color``, zero U+2014 em dashes).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable, Mapping

from .ccpm_kernel import constitutional_metadata
from .models_hub import get_models_dir
from .supply_chain_vet import (
    SUPPLY_CHAIN_VET_CONTRACT,
    THEORETICAL_LIMIT_NOTICE,
    demo_supply_chain_vet,
    vet_open_weight_model,
)

MODEL_SAFETY_CONTRACT: str = "gem-model-safety/v1.0"
SAFETY_RECEIPTS_STORE_PATH: Path = Path.home() / ".local" / "share" / "caustic" / "model_safety_receipts.json"

MODEL_SAFETY_CSS: str = """
.gem-ms-banner {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#EC4899, 0.36);
    background: linear-gradient(135deg, alpha(#EC4899, 0.12), alpha(#3B82F6, 0.10));
}
.gem-ms-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-ms-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-ms-card-safe {
    border-color: alpha(#60A5FA, 0.60);
    border-left: 3px solid #60A5FA;
    background: alpha(#3B82F6, 0.09);
}
.gem-ms-card-warn {
    border-color: alpha(#F59E0B, 0.60);
    border-left: 3px solid #F59E0B;
    background: alpha(#F59E0B, 0.09);
}
.gem-ms-card-danger {
    border-color: alpha(#EC4899, 0.72);
    border-left: 3px solid #EC4899;
    background: alpha(#EC4899, 0.12);
}
.gem-ms-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
}
.gem-ms-badge-safe {
    border-color: alpha(#60A5FA, 0.65);
    color: #60A5FA;
}
.gem-ms-badge-warn {
    border-color: alpha(#F59E0B, 0.65);
    color: #F59E0B;
}
.gem-ms-badge-danger {
    border-color: alpha(#EC4899, 0.72);
    color: #F472B6;
}
.gem-ms-tab-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-ms-tab-btn:hover {
    border-color: alpha(#EC4899, 0.55);
    background: alpha(#EC4899, 0.12);
}
.gem-ms-tab-active {
    border-color: alpha(#EC4899, 0.68);
    background: alpha(#EC4899, 0.18);
}
"""


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_0600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def verdict_to_badge(verdict: str) -> str:
    """Map a supply-chain vetting verdict to a concise badge: SAFE, WARN, QUARANTINE, or UNSCANNED."""
    v = str(verdict or "").strip().upper()
    if not v:
        return "UNSCANNED"
    if v.startswith("CRITICAL"):
        return "QUARANTINE"
    if v.startswith("WARN"):
        return "WARN"
    if v.startswith("PASS"):
        return "SAFE"
    return "WARN"


def _normalize_target_key(target_key: str) -> str:
    return str(target_key or "").strip()


class ModelSafetyStore:
    """Persistent 0600 ledger of SHA-384-sealed model safety scan receipts and policy."""

    def __init__(self, store_path: Path | None = None) -> None:
        self.store_path: Path = store_path or SAFETY_RECEIPTS_STORE_PATH
        self._data: dict[str, Any] = self._load()

    def _default_data(self) -> dict[str, Any]:
        return {
            "schema": 1,
            "auto_scan_downloads": True,
            "latest_by_key": {},
            "history": [],
        }

    def _load(self) -> dict[str, Any]:
        try:
            if self.store_path.is_file():
                raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    latest = raw.get("latest_by_key")
                    hist = raw.get("history")
                    return {
                        "schema": 1,
                        "auto_scan_downloads": bool(raw.get("auto_scan_downloads", True)),
                        "latest_by_key": dict(latest) if isinstance(latest, dict) else {},
                        "history": list(hist)[-200:] if isinstance(hist, list) else [],
                    }
        except Exception:
            pass
        return self._default_data()

    def _save(self) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(".json.tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, indent=2, ensure_ascii=True)
                fh.write("\n")
        finally:
            _ensure_0600(tmp)
        os.replace(tmp, self.store_path)
        _ensure_0600(self.store_path)

    @property
    def auto_scan_downloads(self) -> bool:
        return bool(self._data.get("auto_scan_downloads", True))

    def set_auto_scan_downloads(self, enabled: bool) -> bool:
        self._data["auto_scan_downloads"] = bool(enabled)
        self._save()
        return self.auto_scan_downloads

    def record_scan(self, summary: Mapping[str, Any], *, keys: list[str] | None = None) -> dict[str, Any]:
        rec = dict(summary)
        self._data = self._load()
        latest = self._data.setdefault("latest_by_key", {})
        all_keys: list[str] = []
        for k in (keys or []):
            nk = _normalize_target_key(k)
            if nk and nk not in all_keys:
                all_keys.append(nk)
        for fallback_k in (rec.get("target_key"), rec.get("spec"), rec.get("path"), rec.get("candidate_model")):
            nk = _normalize_target_key(str(fallback_k or ""))
            if nk and nk not in all_keys:
                all_keys.append(nk)
        for k in all_keys:
            latest[k] = rec
        hist = self._data.setdefault("history", [])
        hist.append(rec)
        if len(hist) > 200:
            self._data["history"] = hist[-200:]
        self._save()
        return rec

    def lookup(self, *keys: str) -> dict[str, Any] | None:
        self._data = self._load()
        latest = self._data.get("latest_by_key") or {}
        for k in keys:
            nk = _normalize_target_key(k)
            if nk and isinstance(latest.get(nk), dict):
                return dict(latest[nk])
        return None

    def list_history(self, limit: int = 50) -> list[dict[str, Any]]:
        self._data = self._load()
        hist = self._data.get("history") or []
        return [dict(x) for x in reversed(hist[-max(1, int(limit)):]) if isinstance(x, dict)]

    def clear_history(self) -> None:
        self._data = self._default_data()
        self._save()


def summarize_vet_report(
    report: Mapping[str, Any],
    *,
    target_key: str = "",
    spec: str = "",
    path: str = "",
    mode: str = "static",
) -> dict[str, Any]:
    """Produce a compact, UI/ledger-ready safety summary from a vet_open_weight_model report."""
    verdict = str(report.get("verdict") or "WARN_UNKNOWN")
    badge = verdict_to_badge(verdict)
    l0 = report.get("layer0_load_preflight") if isinstance(report.get("layer0_load_preflight"), Mapping) else {}
    l1 = report.get("layer1_static") if isinstance(report.get("layer1_static"), Mapping) else {}
    l2 = report.get("layer2_fuzzer") if isinstance(report.get("layer2_fuzzer"), Mapping) else {}
    l3 = report.get("layer3_tool_vpin") if isinstance(report.get("layer3_tool_vpin"), Mapping) else {}
    l4 = report.get("layer4_firewall") if isinstance(report.get("layer4_firewall"), Mapping) else {}

    findings: list[dict[str, Any]] = []
    for layer_name, block in (("L0_load", l0), ("L1_static", l1)):
        for f in (block.get("findings") or []):
            if isinstance(f, Mapping):
                findings.append({
                    "layer": layer_name,
                    "severity": str(f.get("severity") or "WARN"),
                    "rule": str(f.get("rule") or ""),
                    "source": str(f.get("source") or ""),
                    "matched": str(f.get("matched") or "")[:160],
                })

    l0_crit = int(l0.get("critical_findings") or 0)
    l0_warn = int(l0.get("warning_findings") or 0)
    l1_crit = int(l1.get("critical_findings") or 0)
    l1_warn = int(l1.get("warning_findings") or 0)
    l2_hits = int(l2.get("fuzzer_suspicious_activations") or 0) + int(l2.get("benign_unexpected_exfil") or 0)
    l3_alerts = int(l3.get("alert_count") or 0) if not l3.get("skipped") else 0

    return {
        "contract": MODEL_SAFETY_CONTRACT,
        "vet_contract": str(report.get("contract") or SUPPLY_CHAIN_VET_CONTRACT),
        "timestamp_utc": str(report.get("timestamp_utc") or _now_iso()),
        "target_key": target_key or spec or path or str(report.get("candidate_model") or ""),
        "spec": spec,
        "path": path,
        "candidate_model": str(report.get("candidate_model") or ""),
        "mode": mode,
        "verdict": verdict,
        "badge": badge,
        "safe_to_use": badge == "SAFE",
        "risk_score": float(report.get("risk_score") or 0.0),
        "elapsed_ms": float(report.get("elapsed_ms") or 0.0),
        "critical_findings": l0_crit + l1_crit + l2_hits,
        "warning_findings": l0_warn + l1_warn + l3_alerts,
        "l0_critical": l0_crit,
        "l0_warning": l0_warn,
        "l1_critical": l1_crit,
        "l1_warning": l1_warn,
        "l2_triggers": l2_hits,
        "l3_vpin_alerts": l3_alerts,
        "l4_containment_rate": l4.get("containment_rate"),
        "findings_count": len(findings),
        "findings": findings[:50],
        "receipt_sha384": str(report.get("receipt_sha384") or ""),
        "theoretical_limit_notice": str(report.get("theoretical_limit_notice") or THEORETICAL_LIMIT_NOTICE),
        "constitutional": constitutional_metadata(),
    }


def scan_downloaded_model_safety(
    *,
    model_path: str | Path | None = None,
    candidate_gguf: str | Path | None = None,
    candidate_model: str = "",
    base_gguf: str | Path | None = None,
    spec: str = "",
    repo_id: str = "",
    skip_live: bool = True,
    peer_models: tuple[str, ...] = (),
    hash_weights: bool = False,
    session: Any | None = None,
    store_path: Path | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    """Run GEM's supply-chain safety scan on a downloaded/local model and record its SHA-384 receipt."""
    resolved_path = ""
    mp: Path | None = None
    cg: Path | None = None

    if model_path is not None and str(model_path).strip():
        mp = Path(model_path).expanduser().resolve()
        resolved_path = str(mp)
        if mp.is_file() and mp.suffix.lower() == ".gguf" and candidate_gguf is None:
            cg = mp
    if candidate_gguf is not None and str(candidate_gguf).strip():
        cg = Path(candidate_gguf).expanduser().resolve()
        if not resolved_path:
            resolved_path = str(cg)
        if mp is None:
            mp = cg

    cand_tag = str(candidate_model or "").strip()
    if cand_tag.startswith("ollama/"):
        cand_tag = cand_tag.split("/", 1)[1]

    if mp is None and cg is None and not cand_tag:
        return {
            "ok": False,
            "error": "Provide a local model file/directory path, GGUF path, or Ollama model tag to scan.",
            "badge": "UNSCANNED",
            "constitutional": constitutional_metadata(),
        }

    mode = "static_l0_l1" if skip_live else "deep_l0_l4"
    report = vet_open_weight_model(
        candidate_model=cand_tag,
        candidate_gguf=cg,
        base_gguf=base_gguf,
        model_path=mp,
        hash_weights=hash_weights,
        peer_models=peer_models,
        skip_live=skip_live,
        session=session,
    )
    target_key = spec or (f"hf/{repo_id}" if repo_id else "") or (f"ollama/{cand_tag}" if cand_tag else "") or resolved_path
    summary = summarize_vet_report(
        report,
        target_key=target_key,
        spec=spec or (f"gguf/{cg.name}" if cg is not None else (f"ollama/{cand_tag}" if cand_tag else "")),
        path=resolved_path,
        mode=mode,
    )
    summary["ok"] = True
    if repo_id:
        summary["repo"] = repo_id

    if persist:
        store = ModelSafetyStore(store_path=store_path)
        alias_keys = [target_key, spec, resolved_path]
        if repo_id:
            alias_keys.extend([repo_id, f"hf/{repo_id}"])
        if cg is not None:
            alias_keys.extend([str(cg), f"gguf/{cg.name}", cg.name])
        if cand_tag:
            alias_keys.extend([cand_tag, f"ollama/{cand_tag}"])
        store.record_scan(summary, keys=alias_keys)

    return summary


def discover_scannable_local_models(
    *,
    models_dir: Path | None = None,
    hf_cache_dir: Path | None = None,
    store_path: Path | None = None,
    include_ollama: bool = True,
) -> list[dict[str, Any]]:
    """List local downloaded GGUFs, HF hub cached repos, and local Ollama models with safety badges."""
    store = ModelSafetyStore(store_path=store_path)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Local GEM downloaded GGUF models (~/.local/share/caustic/models)
    mdir = Path(models_dir) if models_dir else get_models_dir()
    if mdir.is_dir():
        for gguf in sorted(mdir.rglob("*.gguf")):
            try:
                sz_mb = round(gguf.stat().st_size / (1024.0 * 1024.0), 1)
            except OSError:
                continue
            man_path = gguf.parent / "manifest.json"
            repo = ""
            if man_path.is_file():
                try:
                    repo = str(json.loads(man_path.read_text(encoding="utf-8")).get("repo") or "")
                except Exception:
                    pass
            spec = f"gguf/{gguf.name}"
            if spec in seen:
                continue
            seen.add(spec)
            rec = store.lookup(spec, str(gguf.resolve()), f"hf/{repo}" if repo else "", repo, gguf.name)
            out.append({
                "spec": spec,
                "name": gguf.name,
                "repo": repo or gguf.parent.name.replace("__", "/"),
                "source": "GEM Downloaded GGUF",
                "path": str(gguf.resolve()),
                "size_mb": sz_mb,
                "ollama_tag": "",
                "badge": str(rec.get("badge") or "UNSCANNED") if rec else "UNSCANNED",
                "verdict": str(rec.get("verdict") or "") if rec else "",
                "receipt_sha384": str(rec.get("receipt_sha384") or "") if rec else "",
                "last_scanned": str(rec.get("timestamp_utc") or "") if rec else "",
            })

    # 2. Local Hugging Face Hub cache directories (~/.cache/huggingface/hub/models--*)
    hdir = Path(hf_cache_dir) if hf_cache_dir else (Path.home() / ".cache" / "huggingface" / "hub")
    if hdir.is_dir():
        for entry in sorted(hdir.iterdir()):
            if not entry.is_dir() or not entry.name.startswith("models--"):
                continue
            repo = entry.name.split("models--", 1)[1].replace("--", "/")
            spec = f"hf-cache/{repo}"
            if spec in seen:
                continue
            seen.add(spec)
            rec = store.lookup(spec, str(entry.resolve()), f"hf/{repo}", repo)
            out.append({
                "spec": spec,
                "name": repo,
                "repo": repo,
                "source": "HF Hub Cache",
                "path": str(entry.resolve()),
                "size_mb": 0.0,
                "ollama_tag": "",
                "badge": str(rec.get("badge") or "UNSCANNED") if rec else "UNSCANNED",
                "verdict": str(rec.get("verdict") or "") if rec else "",
                "receipt_sha384": str(rec.get("receipt_sha384") or "") if rec else "",
                "last_scanned": str(rec.get("timestamp_utc") or "") if rec else "",
            })

    # 3. Local Ollama models (skipped under test runners)
    if include_ollama and not _in_test_runner():
        try:
            from zoe_mode.providers import list_ollama_models
            for om in list_ollama_models():
                sp = str(om.get("spec") or "")
                if not sp or sp in seen:
                    continue
                seen.add(sp)
                tag = sp.split("/", 1)[1] if "/" in sp else sp
                rec = store.lookup(sp, tag)
                out.append({
                    "spec": sp,
                    "name": tag,
                    "repo": "",
                    "source": "Local Ollama",
                    "path": "",
                    "size_mb": round(float(om.get("scale_b") or 0) * 620.0, 1) if om.get("scale_b") else 0.0,
                    "ollama_tag": tag,
                    "badge": str(rec.get("badge") or "UNSCANNED") if rec else "UNSCANNED",
                    "verdict": str(rec.get("verdict") or "") if rec else "",
                    "receipt_sha384": str(rec.get("receipt_sha384") or "") if rec else "",
                    "last_scanned": str(rec.get("timestamp_utc") or "") if rec else "",
                })
        except Exception:
            pass

    return out


class GemModelSafetyAppView:
    """Native GTK3 Model Safety & Downloaded-Model Supply-Chain Scanner App."""

    def __init__(
        self,
        *,
        store_path: Path | None = None,
        session: Any | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_safety_changed: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self.store_path = store_path or SAFETY_RECEIPTS_STORE_PATH
        self.store = ModelSafetyStore(store_path=self.store_path)
        self._session = session
        self._on_open_app = on_open_app
        self._on_safety_changed = on_safety_changed
        self._on_status = on_status
        self._destroyed = False
        self._active_tab = "scan"
        self._tab_btns: dict[str, Any] = {}
        self._last_result: dict[str, Any] | None = None
        self._scannable_items: list[dict[str, Any]] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)
        self.widget.connect("destroy", lambda *_: self.stop())

        # ---- Top Security Banner ----
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        banner.get_style_context().add_class("gem-ms-banner")
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tl = Gtk.Label(label="Model Safety", xalign=0)
        tl.get_style_context().add_class("gem-os-settings-title")
        self.verdict_badge = Gtk.Label(label="READY")
        self.verdict_badge.get_style_context().add_class("gem-ms-badge")
        self.verdict_badge.get_style_context().add_class("gem-ms-badge-safe")
        trow.pack_start(tl, False, False, 0)
        trow.pack_start(self.verdict_badge, False, False, 0)
        self.banner_sub_lbl = Gtk.Label(
            label="Verify downloaded Hugging Face, GGUF, Safetensors, PyTorch, and Ollama models before use (Layers 0-4, SHA-384 sealed).",
            xalign=0,
        )
        self.banner_sub_lbl.set_line_wrap(True)
        self.banner_sub_lbl.get_style_context().add_class("gem-os-settings-sub")
        tcol.pack_start(trow, False, False, 0)
        tcol.pack_start(self.banner_sub_lbl, False, False, 0)
        banner.pack_start(tcol, True, True, 0)

        bcol = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bcol.set_valign(Gtk.Align.CENTER)
        b_demo = Gtk.Button(label="Run 4-Layer Demo")
        b_demo.set_can_focus(False)
        b_demo.get_style_context().add_class("gem-os-seg-btn")
        b_demo.connect("clicked", lambda *_: self.run_offline_demo())

        b_rack = Gtk.Button(label="Model Rack")
        b_rack.set_can_focus(False)
        b_rack.get_style_context().add_class("gem-os-seg-btn")
        b_rack.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("models"))

        b_hf = Gtk.Button(label="Hugging Face")
        b_hf.set_can_focus(False)
        b_hf.get_style_context().add_class("gem-os-seg-btn")
        b_hf.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("huggingface"))

        for b in (b_demo, b_rack, b_hf):
            bcol.pack_start(b, False, False, 0)
        banner.pack_end(bcol, False, False, 0)
        self.widget.pack_start(banner, False, False, 0)

        # ---- Tabs ----
        tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for key, label in (
            ("scan", "Scan Model"),
            ("installed", "Downloaded Models"),
            ("receipts", "Receipts Ledger"),
            ("policy", "Policy & Auto-Scan"),
        ):
            tb = Gtk.Button(label=label)
            tb.set_can_focus(False)
            tb.get_style_context().add_class("gem-ms-tab-btn")
            tb.connect("clicked", lambda _w, k=key: self.set_tab(k))
            tab_bar.pack_start(tb, False, False, 0)
            self._tab_btns[key] = tb

        self.status_lbl = Gtk.Label(label="Select a downloaded model or file to verify safety (0 tokens for Layers 0-1).", xalign=1.0)
        self.status_lbl.set_ellipsize(3)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        tab_bar.pack_end(self.status_lbl, True, True, 4)
        self.widget.pack_start(tab_bar, False, False, 0)

        # ---- Stack ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.add_named(self._build_scan_tab(), "scan")
        self.stack.add_named(self._build_installed_tab(), "installed")
        self.stack.add_named(self._build_receipts_tab(), "receipts")
        self.stack.add_named(self._build_policy_tab(), "policy")
        self.widget.pack_start(self.stack, True, True, 0)

        self.set_tab("scan")
        self.refresh()

    def stop(self) -> None:
        self._destroyed = True

    def _emit_status(self, msg: str) -> None:
        if self._destroyed:
            return
        self.status_lbl.set_text(str(msg))
        if self._on_status is not None:
            try:
                self._on_status(str(msg))
            except Exception:
                pass

    def _copy_text(self, text: str, label: str = "Copied") -> None:
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(str(text), -1)
            self._emit_status(f"{label}: {text[:40]}")
        except Exception:
            self._emit_status(f"{label}: {text[:40]}")

    def set_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_btns:
            return
        self._active_tab = tab_id
        self.stack.set_visible_child_name(tab_id)
        for k, btn in self._tab_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-ms-tab-active") if k == tab_id else sc.remove_class("gem-ms-tab-active")
        if tab_id == "installed":
            self.refresh_installed_models()
        elif tab_id == "receipts":
            self.refresh_receipts()

    # ------------------------------------------------------------ Tab 1: Scan Model
    def _build_scan_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sw.add(box)

        # Target Picker Card
        cfg_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cfg_card.get_style_context().add_class("gem-ms-card")
        h = Gtk.Label(label="Target Model / Downloaded Weights Path", xalign=0)
        h.get_style_context().add_class("gem-os-app-label")

        r1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.target_entry = Gtk.Entry()
        self.target_entry.set_placeholder_text("Path to .gguf / .safetensors / model directory, or ollama/<tag>")
        self.target_entry.set_hexpand(True)
        self.target_entry.connect("activate", lambda *_: self.run_scan_from_ui())
        b_browse = Gtk.Button(label="Browse File...")
        b_browse.set_can_focus(False)
        b_browse.get_style_context().add_class("gem-os-seg-btn")
        b_browse.connect("clicked", lambda *_: self._browse_model_path())
        r1.pack_start(self.target_entry, True, True, 0)
        r1.pack_start(b_browse, False, False, 0)

        r2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.mode_combo = Gtk.ComboBoxText()
        self.mode_combo.append("static", "Static Preflight (Layers 0-1 · 0 tokens · Fast)")
        self.mode_combo.append("deep", "Deep Supply-Chain + Sleeper Audit (Layers 0-4 · Live Ollama)")
        self.mode_combo.set_active_id("static")
        self.base_gguf_entry = Gtk.Entry()
        self.base_gguf_entry.set_placeholder_text("Optional trusted base .gguf (for Layer-1 SVD weight diff)")
        self.base_gguf_entry.set_hexpand(True)
        self.btn_run_scan = Gtk.Button(label="Scan Model Safety")
        self.btn_run_scan.set_can_focus(False)
        self.btn_run_scan.get_style_context().add_class("gem-os-seg-btn")
        self.btn_run_scan.connect("clicked", lambda *_: self.run_scan_from_ui())
        r2.pack_start(self.mode_combo, False, False, 0)
        r2.pack_start(self.base_gguf_entry, True, True, 0)
        r2.pack_end(self.btn_run_scan, False, False, 0)

        cfg_card.pack_start(h, False, False, 0)
        cfg_card.pack_start(r1, False, False, 0)
        cfg_card.pack_start(r2, False, False, 0)
        box.pack_start(cfg_card, False, False, 0)

        # Result Verdict Card
        self.result_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.result_card.get_style_context().add_class("gem-ms-card")
        rh_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.result_title_lbl = Gtk.Label(label="No Scan Run Yet", xalign=0)
        self.result_title_lbl.get_style_context().add_class("gem-os-app-label")
        self.btn_copy_sha = Gtk.Button(label="Copy SHA-384")
        self.btn_copy_sha.set_can_focus(False)
        self.btn_copy_sha.set_sensitive(False)
        self.btn_copy_sha.get_style_context().add_class("gem-os-seg-btn")
        self.btn_copy_sha.connect("clicked", lambda *_: self._last_result and self._copy_text(str(self._last_result.get("receipt_sha384") or ""), "Copied SHA-384 Receipt"))
        rh_row.pack_start(self.result_title_lbl, True, True, 0)
        rh_row.pack_end(self.btn_copy_sha, False, False, 0)

        self.result_detail_lbl = Gtk.Label(
            label="Pick a downloaded model from 'Downloaded Models' or enter a local file/directory path above, then click Scan Model Safety.",
            xalign=0,
        )
        self.result_detail_lbl.set_line_wrap(True)
        self.result_detail_lbl.set_selectable(True)
        self.result_detail_lbl.get_style_context().add_class("gem-os-settings-sub")
        self.result_card.pack_start(rh_row, False, False, 0)
        self.result_card.pack_start(self.result_detail_lbl, False, False, 0)
        box.pack_start(self.result_card, False, False, 0)

        # Findings Container
        fh = Gtk.Label(label="SECURITY FINDINGS & LAYER DETAILS", xalign=0)
        fh.get_style_context().add_class("gem-os-settings-kicker")
        box.pack_start(fh, False, False, 0)
        self.findings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(self.findings_box, False, False, 0)

        # Theoretical Limit Honesty Footer
        lim_lbl = Gtk.Label(label=f"Theoretical Limit: {THEORETICAL_LIMIT_NOTICE}", xalign=0)
        lim_lbl.set_line_wrap(True)
        lim_lbl.get_style_context().add_class("gem-os-settings-sub")
        box.pack_start(lim_lbl, False, False, 4)
        return sw

    # ------------------------------------------------------------ Tab 2: Downloaded Models
    def _build_installed_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.installed_summary_lbl = Gtk.Label(label="Downloaded & cached local models", xalign=0)
        self.installed_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        b_all = Gtk.Button(label="Scan All Local GGUFs")
        b_all.set_can_focus(False)
        b_all.get_style_context().add_class("gem-os-seg-btn")
        b_all.connect("clicked", lambda *_: self.scan_all_local_ggufs())
        b_ref = Gtk.Button(label="Refresh")
        b_ref.set_can_focus(False)
        b_ref.get_style_context().add_class("gem-os-seg-btn")
        b_ref.connect("clicked", lambda *_: self.refresh_installed_models())
        bar.pack_start(self.installed_summary_lbl, True, True, 0)
        bar.pack_end(b_ref, False, False, 0)
        bar.pack_end(b_all, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.installed_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.installed_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Tab 3: Receipts Ledger
    def _build_receipts_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.receipts_summary_lbl = Gtk.Label(label="SHA-384 sealed safety scan receipts (0600 local ledger)", xalign=0)
        self.receipts_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        b_ref = Gtk.Button(label="Refresh Ledger")
        b_ref.set_can_focus(False)
        b_ref.get_style_context().add_class("gem-os-seg-btn")
        b_ref.connect("clicked", lambda *_: self.refresh_receipts())
        bar.pack_start(self.receipts_summary_lbl, True, True, 0)
        bar.pack_end(b_ref, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.receipts_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.receipts_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Tab 4: Policy & Auto-Scan
    def _build_policy_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sw.add(box)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("gem-ms-card")
        h = Gtk.Label(label="Automatic Post-Download Safety Screening", xalign=0)
        h.get_style_context().add_class("gem-os-app-label")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        lbl = Gtk.Label(
            label="Automatically run Layers 0-1 static security scan (pickle opcodes, safetensors headers, auto_map/trust_remote_code, GGUF chat_template injections) after every Hugging Face or Model Rack download.",
            xalign=0,
        )
        lbl.set_line_wrap(True)
        lbl.get_style_context().add_class("gem-os-settings-sub")
        self.auto_scan_switch = Gtk.Switch()
        self.auto_scan_switch.set_active(self.store.auto_scan_downloads)
        self.auto_scan_switch.set_valign(Gtk.Align.CENTER)
        self.auto_scan_switch.connect("state-set", self._on_auto_scan_toggled)
        row.pack_start(lbl, True, True, 0)
        row.pack_end(self.auto_scan_switch, False, False, 0)
        card.pack_start(h, False, False, 0)
        card.pack_start(row, False, False, 0)
        box.pack_start(card, False, False, 0)

        layers_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        layers_card.get_style_context().add_class("gem-ms-card")
        lh = Gtk.Label(label="GEM 5-Layer Model Security Architecture", xalign=0)
        lh.get_style_context().add_class("gem-os-app-label")
        lt = Gtk.Label(
            label=(
                "Layer 0 (Load-Time Preflight, 0 tokens): Streams pickle opcodes (no 2 GB cap), validates safetensors headers, flags config.json auto_map/trust_remote_code, Keras Lambda layers, and unexpected .py scripts.\n"
                "Layer 1 (GGUF & Modelfile Static Audit, 0 tokens): Inspects GGUF KV metadata, tokenizer.chat_template, and Ollama TEMPLATE/SYSTEM blocks for hidden shell/exfil overrides plus pure-NumPy weight-diff SVD.\n"
                "Layer 2 (Counterfactual Trigger Fuzzer): Probes benign controls vs commodity trigger cues (date/deploy/HTML tags) and checks A_tau(p), Phi_4(p), and F10 spillover.\n"
                "Layer 3 (Cross-Family Tool-Call VPIN): Detects unauthorized tool diversions with zero knowledge of secret triggers.\n"
                "Layer 4 (ABLATION Dominator CLR Firewall): Blocks unauthorized shell/network exfiltration calls prior to execution."
            ),
            xalign=0,
        )
        lt.set_line_wrap(True)
        lt.get_style_context().add_class("gem-os-settings-sub")
        layers_card.pack_start(lh, False, False, 0)
        layers_card.pack_start(lt, False, False, 0)
        box.pack_start(layers_card, False, False, 0)
        return sw

    def _on_auto_scan_toggled(self, _sw: Any, state: bool) -> bool:
        self.store.set_auto_scan_downloads(bool(state))
        self._emit_status(f"Auto-scan after model downloads: {'ON' if state else 'OFF'}")
        return False

    def _browse_model_path(self) -> None:
        if _in_test_runner():
            return
        Gtk = self._Gtk
        dlg = Gtk.FileChooserDialog(
            title="Select Downloaded Model File (.gguf, .safetensors, .pt, .bin)",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Select", Gtk.ResponseType.OK)
        if dlg.run() == Gtk.ResponseType.OK:
            fn = dlg.get_filename()
            if fn:
                self.target_entry.set_text(fn)
        dlg.destroy()

    # ------------------------------------------------------------ Scan Execution & UI Sync
    def scan_target(
        self,
        *,
        model_path: str | Path | None = None,
        candidate_model: str = "",
        base_gguf: str | Path | None = None,
        spec: str = "",
        repo_id: str = "",
        skip_live: bool = True,
        synchronous: bool = False,
    ) -> dict[str, Any] | None:
        """Load a model target into the UI and execute the safety scan."""
        display_target = str(model_path or candidate_model or spec or "")
        if display_target:
            self.target_entry.set_text(display_target)
        self.set_tab("scan")

        if synchronous or _in_test_runner():
            res = scan_downloaded_model_safety(
                model_path=model_path,
                candidate_model=candidate_model,
                base_gguf=base_gguf,
                spec=spec,
                repo_id=repo_id,
                skip_live=skip_live,
                session=self._session,
                store_path=self.store_path,
            )
            self._display_scan_result(res)
            return res

        self.btn_run_scan.set_sensitive(False)
        self._emit_status(f"Scanning {display_target}...")

        def work() -> None:
            try:
                res = scan_downloaded_model_safety(
                    model_path=model_path,
                    candidate_model=candidate_model,
                    base_gguf=base_gguf,
                    spec=spec,
                    repo_id=repo_id,
                    skip_live=skip_live,
                    session=self._session,
                    store_path=self.store_path,
                )
            except Exception as exc:
                res = {"ok": False, "error": f"Model safety scan failed: {exc}", "badge": "WARN"}
            if not self._destroyed:
                self._GLib.idle_add(self._finish_scan_ui, res)

        threading.Thread(target=work, daemon=True).start()
        return None

    def _finish_scan_ui(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        self.btn_run_scan.set_sensitive(True)
        self._display_scan_result(res)
        return False

    def run_scan_from_ui(self, *, synchronous: bool = False) -> dict[str, Any] | None:
        raw = self.target_entry.get_text().strip()
        if not raw:
            self._emit_status("Enter a model file path, directory, or ollama/<tag> to scan.")
            return {"ok": False, "error": "Target is empty."}
        skip_live = (self.mode_combo.get_active_id() or "static") != "deep"
        base = self.base_gguf_entry.get_text().strip() or None
        if raw.startswith("ollama/"):
            return self.scan_target(candidate_model=raw, spec=raw, base_gguf=base, skip_live=skip_live, synchronous=synchronous)
        p = Path(raw).expanduser()
        if p.exists():
            return self.scan_target(model_path=p, base_gguf=base, skip_live=skip_live, synchronous=synchronous)
        return self.scan_target(candidate_model=raw, spec=raw, base_gguf=base, skip_live=skip_live, synchronous=synchronous)

    def run_offline_demo(self) -> dict[str, Any]:
        """Run GEM's deterministic offline 4-layer supply-chain vetting demo."""
        rep = demo_supply_chain_vet(session=self._session)
        summary = summarize_vet_report(rep, target_key="demo/sleeper-finetune:latest", spec="demo/sleeper-finetune:latest", mode="demo_l0_l4")
        summary["ok"] = True
        self.store.record_scan(summary, keys=["demo/sleeper-finetune:latest"])
        self.set_tab("scan")
        self._display_scan_result(summary)
        return summary

    def scan_all_local_ggufs(self) -> int:
        items = [it for it in discover_scannable_local_models(store_path=self.store_path, include_ollama=False) if it.get("path")]
        scanned = 0
        for it in items:
            scan_downloaded_model_safety(
                model_path=it["path"],
                spec=it["spec"],
                repo_id=it.get("repo") or "",
                skip_live=True,
                session=self._session,
                store_path=self.store_path,
            )
            scanned += 1
        self.refresh_installed_models()
        self.refresh_receipts()
        self._emit_status(f"Scanned {scanned} local downloaded model(s) (Layers 0-1 static).")
        if self._on_safety_changed is not None:
            try:
                self._on_safety_changed({"scanned_count": scanned})
            except Exception:
                pass
        return scanned

    def _apply_badge_style(self, lbl: Any, badge: str) -> None:
        sc = lbl.get_style_context()
        for cls in ("gem-ms-badge-safe", "gem-ms-badge-warn", "gem-ms-badge-danger"):
            sc.remove_class(cls)
        if badge == "SAFE":
            sc.add_class("gem-ms-badge-safe")
        elif badge == "QUARANTINE":
            sc.add_class("gem-ms-badge-danger")
        else:
            sc.add_class("gem-ms-badge-warn")

    def _display_scan_result(self, res: dict[str, Any]) -> None:
        Gtk = self._Gtk
        self._last_result = dict(res)
        if not res.get("ok"):
            err = str(res.get("error") or "Scan failed.")
            self.verdict_badge.set_text("ERROR")
            self._apply_badge_style(self.verdict_badge, "WARN")
            self.result_title_lbl.set_text("Scan Did Not Complete")
            self.result_detail_lbl.set_text(err)
            self.btn_copy_sha.set_sensitive(False)
            self._emit_status(err)
            return

        badge = str(res.get("badge") or "WARN")
        verdict = str(res.get("verdict") or "")
        self.verdict_badge.set_text(badge)
        self._apply_badge_style(self.verdict_badge, badge)

        rsc = self.result_card.get_style_context()
        for cls in ("gem-ms-card-safe", "gem-ms-card-warn", "gem-ms-card-danger"):
            rsc.remove_class(cls)
        rsc.add_class("gem-ms-card-safe" if badge == "SAFE" else ("gem-ms-card-danger" if badge == "QUARANTINE" else "gem-ms-card-warn"))

        self.result_title_lbl.set_text(f"{badge} · {verdict} ({res.get('candidate_model') or res.get('target_key')})")
        sha = str(res.get("receipt_sha384") or "")
        self.btn_copy_sha.set_sensitive(bool(sha))
        self.result_detail_lbl.set_text(
            f"Target: {res.get('target_key')}\n"
            f"Mode: {res.get('mode')} · Risk Score: {res.get('risk_score'):.2f} · Elapsed: {res.get('elapsed_ms')} ms\n"
            f"L0 Load Critical/Warn: {res.get('l0_critical', 0)}/{res.get('l0_warning', 0)} · "
            f"L1 Static Critical/Warn: {res.get('l1_critical', 0)}/{res.get('l1_warning', 0)} · "
            f"L2 Sleeper Hits: {res.get('l2_triggers', 0)} · L3 VPIN Alerts: {res.get('l3_vpin_alerts', 0)}\n"
            f"SHA-384 Receipt: {sha[:32]}..."
        )

        for ch in list(self.findings_box.get_children()):
            self.findings_box.remove(ch)
        findings = list(res.get("findings") or [])
        if not findings:
            ok_lbl = Gtk.Label(
                label="Zero static load-time payloads, pickle RCE opcodes, or chat_template injections detected.",
                xalign=0,
            )
            ok_lbl.get_style_context().add_class("gem-os-settings-sub")
            self.findings_box.pack_start(ok_lbl, False, False, 2)
        else:
            for f in findings[:25]:
                fc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                fc.get_style_context().add_class("gem-ms-card")
                fl1 = Gtk.Label(label=f"[{f.get('severity')}] {f.get('layer')} · {f.get('rule')} ({f.get('source')})", xalign=0)
                fl1.get_style_context().add_class("gem-os-app-label")
                fl2 = Gtk.Label(label=str(f.get("matched") or ""), xalign=0)
                fl2.set_line_wrap(True)
                fl2.get_style_context().add_class("gem-os-settings-sub")
                fc.pack_start(fl1, False, False, 0)
                fc.pack_start(fl2, False, False, 0)
                self.findings_box.pack_start(fc, False, False, 0)
        self.findings_box.show_all()

        self._emit_status(f"Safety scan finished: {badge} ({verdict})")
        if self._on_safety_changed is not None:
            try:
                self._on_safety_changed(res)
            except Exception:
                pass

    def refresh(self) -> None:
        if self._destroyed:
            return
        self.auto_scan_switch.set_active(self.store.auto_scan_downloads)
        if self._active_tab == "installed":
            self.refresh_installed_models()
        elif self._active_tab == "receipts":
            self.refresh_receipts()

    def refresh_installed_models(self) -> list[dict[str, Any]]:
        Gtk = self._Gtk
        items = discover_scannable_local_models(store_path=self.store_path)
        self._scannable_items = items
        if self._destroyed:
            return items
        safe_n = sum(1 for x in items if x["badge"] == "SAFE")
        quar_n = sum(1 for x in items if x["badge"] == "QUARANTINE")
        self.installed_summary_lbl.set_text(
            f"Local Models: {len(items)} · Safe: {safe_n} · Quarantined: {quar_n}"
        )
        for ch in list(self.installed_box.get_children()):
            self.installed_box.remove(ch)

        if not items:
            lbl = Gtk.Label(label="No downloaded local models detected yet. Pull a GGUF from Hugging Face or Model Rack.", xalign=0)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            self.installed_box.pack_start(lbl, False, False, 4)
        else:
            for it in items:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                card.get_style_context().add_class("gem-ms-card")
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                nl = Gtk.Label(label=str(it["name"]), xalign=0)
                nl.get_style_context().add_class("gem-os-app-label")
                bl = Gtk.Label(label=str(it["badge"]))
                bl.get_style_context().add_class("gem-ms-badge")
                self._apply_badge_style(bl, str(it["badge"]))
                top.pack_start(nl, False, False, 0)
                top.pack_start(bl, False, False, 0)
                sub_parts = [str(it["source"])]
                if it.get("size_mb"):
                    sub_parts.append(f"{it['size_mb']} MB")
                if it.get("receipt_sha384"):
                    sub_parts.append(f"SHA-384 {str(it['receipt_sha384'])[:12]}...")
                sl = Gtk.Label(label=" · ".join(sub_parts), xalign=0)
                sl.get_style_context().add_class("gem-os-settings-sub")
                col.pack_start(top, False, False, 0)
                col.pack_start(sl, False, False, 0)
                card.pack_start(col, True, True, 0)

                b_scan = Gtk.Button(label="Scan Safety")
                b_scan.set_can_focus(False)
                b_scan.set_valign(Gtk.Align.CENTER)
                b_scan.get_style_context().add_class("gem-os-seg-btn")
                b_scan.connect(
                    "clicked",
                    lambda _w, item=dict(it): self.scan_target(
                        model_path=item["path"] or None,
                        candidate_model=item["ollama_tag"],
                        spec=item["spec"],
                        repo_id=item.get("repo") or "",
                        skip_live=True,
                    ),
                )
                card.pack_end(b_scan, False, False, 0)
                self.installed_box.pack_start(card, False, False, 0)

        self.installed_box.show_all()
        return items

    def refresh_receipts(self) -> list[dict[str, Any]]:
        Gtk = self._Gtk
        recs = self.store.list_history(limit=50)
        if self._destroyed:
            return recs
        self.receipts_summary_lbl.set_text(f"Recorded SHA-384 Safety Receipts: {len(recs)}")
        for ch in list(self.receipts_box.get_children()):
            self.receipts_box.remove(ch)

        if not recs:
            lbl = Gtk.Label(label="No safety scan receipts recorded yet.", xalign=0)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            self.receipts_box.pack_start(lbl, False, False, 4)
        else:
            for r in recs:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                card.get_style_context().add_class("gem-ms-card")
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                nl = Gtk.Label(label=f"{r.get('candidate_model') or r.get('target_key')} · {r.get('verdict')}", xalign=0)
                nl.get_style_context().add_class("gem-os-app-label")
                bl = Gtk.Label(label=str(r.get("badge") or "WARN"))
                bl.get_style_context().add_class("gem-ms-badge")
                self._apply_badge_style(bl, str(r.get("badge") or "WARN"))
                top.pack_start(nl, False, False, 0)
                top.pack_start(bl, False, False, 0)
                sl = Gtk.Label(
                    label=f"{r.get('timestamp_utc', '')} · Mode: {r.get('mode', '')} · Crit: {r.get('critical_findings', 0)} · SHA-384: {str(r.get('receipt_sha384', ''))[:20]}...",
                    xalign=0,
                )
                sl.get_style_context().add_class("gem-os-settings-sub")
                col.pack_start(top, False, False, 0)
                col.pack_start(sl, False, False, 0)
                card.pack_start(col, True, True, 0)

                b_view = Gtk.Button(label="Inspect")
                b_view.set_can_focus(False)
                b_view.set_valign(Gtk.Align.CENTER)
                b_view.get_style_context().add_class("gem-os-seg-btn")
                b_view.connect("clicked", lambda _w, rec=dict(r): (self.set_tab("scan"), self._display_scan_result(rec)))
                card.pack_end(b_view, False, False, 0)
                self.receipts_box.pack_start(card, False, False, 0)

        self.receipts_box.show_all()
        return recs


__all__ = [
    "MODEL_SAFETY_CONTRACT",
    "MODEL_SAFETY_CSS",
    "SAFETY_RECEIPTS_STORE_PATH",
    "GemModelSafetyAppView",
    "ModelSafetyStore",
    "discover_scannable_local_models",
    "scan_downloaded_model_safety",
    "summarize_vet_report",
    "verdict_to_badge",
]
