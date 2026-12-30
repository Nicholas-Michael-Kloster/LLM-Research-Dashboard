"""Native Embedded GEM / Rome OS Compartment & 4-OS Control Deck for GEM.

Integrates GEM / Rome OS (127.0.0.1:8774) natively inside GEM's Enterprise Spatial
Shell (`CausticWindow.bp_stack` page `"rome_os"`) with zero browser-chrome clutter:

  - Lazy O(0)-boot WebKit2GTK mounting: creates zero WebViews at GEM startup;
    initializes only when the user or AI agent opens Rome OS.
  - Strict Loopback Firewall (Sister Mono Gate): permits only loopback origins
    (`127.0.0.1`, `localhost`, `[::1]`) inside the embedded OS viewport and routes
    any external URL cleanly to GEM's isolated `Browser` window.
  - Instant Zero-Reload Workspace Switching: 6 Miller-bounded workspaces
    (`desktop`, `gemz`, `sunburst`, `frontier`, `zoeverse`, `pixel7`) synced live
    with GEM's active `$GEM_SESSION`.
  - Native Pure-GTK3 4-OS Telemetry & Self-Heal Deck: probes `/api/rome/gemz-os/status`
    off the GTK main thread, serves as a zero-crash fallback when WebKit2GTK is
    unavailable, and provides a 1-click loopback daemon launcher if `:8774` is down.
  - Theme-Neutral GEM CSS: zero `background-color`, zero hardcoded dark hexes.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Mapping
from urllib.parse import quote, urlparse
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .spatial_layout import ROME_OS_WORKSPACES, ROME_WORKSPACE_BY_ID

ROME_OS_CONTRACT: str = "gem-rome-os-compartment/v1.0"
DEFAULT_ROME_BASE_URL: str = "http://127.0.0.1:8774"
DEFAULT_ROME_SCRIPT: Path = Path.home() / "zoe_gem_desktop.py"
ROME_STANDALONE_LAUNCHER: Path = Path.home() / "bin" / "gem-rome-os"
GEM_V_KVM_LAUNCHER: Path = Path.home() / "bin" / "gem-os-pc"
ROME_EXTENDED_APPS: frozenset[str] = frozenset({
    "cern",
    "pt2",
    "unified",
    "spine",
    "symbiote",
    "silicon",
    "foundry",
    "vault",
})

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

# Strict theme-neutral CSS (zero `background-color`, zero forbidden hardcoded hexes)
ROME_OS_CSS: str = """
.gem-rome-root {
    padding: 0;
}
.gem-rome-bar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-rome-ws-btn {
    padding: 5px 11px;
    min-height: 32px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-rome-ws-btn:hover {
    background: alpha(@theme_fg_color, 0.09);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-rome-ws-btn-active {
    background: alpha(@theme_selected_bg_color, 0.18);
    border-color: alpha(@theme_selected_bg_color, 0.62);
    font-weight: 700;
}
.gem-rome-action-btn {
    padding: 4px 10px;
    min-height: 30px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-rome-action-btn:hover {
    background: alpha(@theme_fg_color, 0.12);
    border-color: alpha(@theme_fg_color, 0.34);
}
.gem-rome-status-pill {
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.06);
    font-size: 11px;
    font-weight: 600;
}
.gem-rome-deck {
    padding: 16px 20px;
}
.gem-rome-card {
    padding: 12px 14px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-rome-card-title {
    font-size: 13px;
    font-weight: 700;
}
.gem-rome-card-sub {
    font-size: 11.5px;
    opacity: 0.78;
}
.gem-rome-card-meta {
    font-family: monospace;
    font-size: 11px;
    opacity: 0.82;
}
.gem-rome-banner {
    padding: 12px 16px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
}
"""


def get_rome_base_url(base_url: str | None = None) -> str:
    """Resolve and validate the loopback base URL for GEM / Rome OS."""
    raw = str(base_url or os.environ.get("ZOE_ROME_URL") or DEFAULT_ROME_BASE_URL).strip().rstrip("/")
    if not is_loopback_rome_url(raw):
        return DEFAULT_ROME_BASE_URL
    return raw


def is_loopback_rome_url(url: str) -> bool:
    """Return True strictly for loopback HTTP(S) URLs permitted inside the Rome OS compartment."""
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower()
    return host in _LOOPBACK_HOSTS


def normalize_rome_workspace(workspace: str | None) -> str:
    """Normalize any workspace alias to one of the 6 canonical Rome OS workspaces."""
    raw = str(workspace or "desktop").strip().lower()
    aliases = {
        "home": "desktop",
        "os": "gemz",
        "control": "gemz",
        "gemz_os": "gemz",
        "4os": "gemz",
        "4-os": "gemz",
        "baobab": "sunburst",
        "ring": "sunburst",
        "sisters": "zoeverse",
        "9sisters": "zoeverse",
        "voice": "zoeverse",
        "pixel": "pixel7",
        "phone": "pixel7",
        "arm64": "pixel7",
        "baremetal": "pixel7",
    }
    key = aliases.get(raw, raw)
    return key if key in ROME_WORKSPACE_BY_ID else "desktop"


def build_rome_workspace_url(
    workspace: str = "desktop",
    *,
    session_id: str = "",
    base_url: str | None = None,
    embed: bool = True,
    theme: str = "obsidian",
) -> str:
    """Build a strict loopback deep-link URL for a Rome OS workspace."""
    base = get_rome_base_url(base_url)
    ws = normalize_rome_workspace(workspace)
    clean_theme = "bone" if str(theme or "").strip().lower() == "bone" else "obsidian"
    params: list[str] = []
    if embed:
        params.append("embed=1")
    params.append(f"theme={clean_theme}")
    if ws in ("gemz", "sunburst", "frontier"):
        params.append(f"app={ws}")
    sid = str(session_id or "").strip()
    if ws == "sunburst" and sid:
        params.append(f"session={quote(sid, safe='._-')}")
    query = "&".join(params)
    return f"{base}/?{query}" if query else f"{base}/"


def build_rome_workspace_js(
    workspace: str,
    *,
    session_id: str = "",
    theme: str | None = None,
) -> str:
    """Build safe, JSON-encoded JavaScript to switch Rome OS workspaces with 0 reload."""
    ws = normalize_rome_workspace(workspace)
    sid_json = json.dumps(str(session_id or "").strip())
    theme_stmt = ""
    if theme in ("obsidian", "bone"):
        theme_stmt = f"if (typeof applyNuclideFrameTheme === 'function') applyNuclideFrameTheme({json.dumps(theme)});"

    if ws == "gemz":
        action = "if (typeof openGemzControl === 'function') openGemzControl(true);"
    elif ws == "sunburst":
        action = f"if (typeof openSunburstApp === 'function') openSunburstApp({sid_json}, true);"
    elif ws == "frontier":
        action = "if (typeof openFrontierApp === 'function') openFrontierApp(true);"
    elif ws == "zoeverse":
        action = (
            "if (typeof openWin === 'function') { openWin('win-zoeverse'); "
            "var _w = document.getElementById('win-zoeverse'); if (_w) _w.classList.add('maximized'); } "
            "if (typeof loadZoeverse === 'function') loadZoeverse('stem');"
        )
    elif ws == "pixel7":
        action = (
            "if (typeof openWin === 'function') { openWin('win-pixel7'); "
            "var _w = document.getElementById('win-pixel7'); if (_w) _w.classList.add('maximized'); } "
            "if (typeof loadPixelStatus === 'function') loadPixelStatus();"
        )
    else:
        # Cleanly restore the full GEM / Rome OS desktop by closing maximized overlays
        action = (
            "['win-gemz-os','win-sunburst','win-frontier','win-zoeverse','win-pixel7','win-cern','win-unified'].forEach(function(id){"
            "var el = document.getElementById(id); if (el) el.classList.remove('maximized');"
            "if (typeof closeWin === 'function' && el && !el.classList.contains('hidden')) closeWin(id);"
            "});"
        )
    return (
        "(function(){"
        "try{"
        "document.documentElement.setAttribute('data-embed','1');"
        f"{theme_stmt}"
        f"{action}"
        "}catch(_e){}"
        "})();"
    )


def build_rome_app_url(
    app_id: str,
    *,
    base_url: str | None = None,
    embed: bool = True,
    theme: str = "obsidian",
) -> str:
    """Build a strict loopback deep-link URL for extended Rome OS v2 apps (cern/pt2/unified/silicon/symbiote/vault)."""
    key = str(app_id or "unified").strip().lower()
    if key not in ROME_EXTENDED_APPS:
        return build_rome_workspace_url(key, base_url=base_url, embed=embed, theme=theme)
    base = get_rome_base_url(base_url)
    clean_theme = "bone" if str(theme or "").strip().lower() == "bone" else "obsidian"
    params: list[str] = []
    if embed:
        params.append("embed=1")
    params.append(f"theme={clean_theme}")
    params.append(f"app={key}")
    return f"{base}/?{'&'.join(params)}"


def build_rome_app_js(app_id: str, *, theme: str | None = None) -> str:
    """Build safe JS to open extended Rome OS v2 apps (U:\\UNIFIED_OS or K:\\CERN_PT2) with 0 reload."""
    key = str(app_id or "unified").strip().lower()
    if key not in ROME_EXTENDED_APPS:
        return build_rome_workspace_js(key, theme=theme)
    theme_stmt = ""
    if theme in ("obsidian", "bone"):
        theme_stmt = f"if (typeof applyNuclideFrameTheme === 'function') applyNuclideFrameTheme({json.dumps(theme)});"
    if key == "cern":
        action = "if (typeof openCernDesk === 'function') openCernDesk('overview', true);"
    elif key == "pt2":
        action = "if (typeof openCernDesk === 'function') openCernDesk('pt2', true);"
    elif key in ("unified", "spine"):
        action = "if (typeof openUnifiedDesk === 'function') openUnifiedDesk('spine', true);"
    elif key == "symbiote":
        action = "if (typeof openUnifiedDesk === 'function') openUnifiedDesk('symbiote', true);"
    elif key in ("silicon", "foundry"):
        action = "if (typeof openUnifiedDesk === 'function') openUnifiedDesk('silicon', true);"
    else:
        action = "if (typeof openUnifiedDesk === 'function') openUnifiedDesk('vault', true);"
    return (
        "(function(){"
        "try{"
        "document.documentElement.setAttribute('data-embed','1');"
        f"{theme_stmt}"
        f"{action}"
        "}catch(_e){}"
        "})();"
    )


def probe_rome_os_status(
    *,
    base_url: str | None = None,
    timeout: float = 0.65,
) -> dict[str, Any]:
    """Probe Rome OS health and unified 4-OS status strictly over loopback."""
    base = get_rome_base_url(base_url)
    health_url = f"{base}/api/health"
    status_url = f"{base}/api/rome/gemz-os/status"
    result: dict[str, Any] = {
        "ok": False,
        "contract": ROME_OS_CONTRACT,
        "rome_online": False,
        "base_url": base,
        "summary": {
            "os_builds_ready": 0,
            "os_builds_total": 4,
            "live_daemons_online": 0,
            "live_daemons_total": 4,
            "gem_sessions_count": 0,
        },
        "os_builds": [],
        "gem_sessions": [],
        "error": "",
        "loopback_only": True,
        "constitutional": constitutional_metadata(),
    }
    try:
        req = urllib.request.Request(status_url, headers={"Accept": "application/json"}, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
        if isinstance(data, Mapping) and data.get("ok"):
            result["ok"] = True
            result["rome_online"] = True
            result["summary"] = dict(data.get("summary") or result["summary"])
            result["os_builds"] = list(data.get("os_builds") or [])
            result["gem_sessions"] = list(data.get("gem_sessions") or [])
            result["receipt_sha384"] = canonical_sha384(result)
            return result
        if isinstance(data, Mapping) and not data.get("ok"):
            result["error"] = str(data.get("error") or "rome unifier unavailable")
    except Exception as exc:
        result["error"] = str(exc)

    # Fallback: check lightweight /api/health + Unified 4-OS Fleet Control Bridge
    try:
        req = urllib.request.Request(health_url, headers={"Accept": "application/json"}, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
        if isinstance(data, Mapping) and data.get("ok"):
            result["ok"] = True
            result["rome_online"] = True
            result["error"] = ""
            try:
                from .gem_fleet_control import probe_four_os_fleet

                fleet = probe_four_os_fleet(probe_network=True)
                result["summary"]["os_builds_ready"] = int(fleet.get("targets_ready", 1))
                result["summary"]["os_builds_total"] = int(fleet.get("targets_total", 4))
                result["summary"]["live_daemons_online"] = sum(
                    1 for v in fleet["targets"][0].get("loopback_services", {}).values() if v
                )
                result["os_builds"] = [
                    {
                        "id": t["id"],
                        "name": t["label"],
                        "online": bool(t["ready"]),
                        "status": t["status"],
                        "url": f"{base}/" if t["id"] == "host_linux_gem" else "",
                        "role": f"Unified 4-OS Fleet Target ({t['status']})",
                    }
                    for t in fleet.get("targets", [])
                ]
                result["fleet_sha384"] = fleet.get("sha384", "")
            except Exception:
                result["summary"]["os_builds_ready"] = 1
                result["summary"]["live_daemons_online"] = 1
                result["os_builds"] = [
                    {
                        "id": "gem_rome_os",
                        "name": "GEM / Rome OS",
                        "online": True,
                        "port": int(urlparse(base).port or 8774),
                        "url": f"{base}/",
                        "role": "Interactive Digital Research GEM / Atari TOS / Rome Desktop",
                    }
                ]
    except Exception as exc:
        if not result["error"]:
            result["error"] = str(exc)
    result["receipt_sha384"] = canonical_sha384(result)
    return result


def start_rome_os_daemon(
    *,
    script_path: Path | None = None,
    port: int = 8774,
) -> dict[str, Any]:
    """Start local loopback GEM / Rome OS (`zoe_gem_desktop.py`) cleanly without touching hardware."""
    script = Path(script_path) if script_path is not None else DEFAULT_ROME_SCRIPT
    if not script.is_file():
        return {
            "ok": False,
            "error": f"Rome OS script not found at {script}",
            "loopback_only": True,
            "auto_flash_allowed": False,
        }
    py_candidates = (
        Path.home() / "security-tools" / "bin" / "python3",
        Path(sys.executable),
    )
    py_bin = next((str(p) for p in py_candidates if p.is_file()), sys.executable)
    try:
        proc = subprocess.Popen(
            [py_bin, str(script), "--port", str(int(port))],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return {
            "ok": True,
            "pid": int(proc.pid),
            "port": int(port),
            "script": str(script),
            "loopback_only": True,
            "auto_flash_allowed": False,
        }
    except OSError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "loopback_only": True,
            "auto_flash_allowed": False,
        }


def _webkit2_module() -> Any | None:
    """Import WebKit2 lazily without crashing headless or minimal GTK environments."""
    try:
        import gi

        for ver in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", ver)
                from gi.repository import WebKit2  # type: ignore[import-not-found]

                return WebKit2
            except (ImportError, ValueError):
                continue
    except Exception:
        return None
    return None


@dataclass
class RomeOsSnapshot:
    """Compact machine-readable state snapshot exported into GEM's AI Spatial Scene Graph."""

    active_workspace: str = "desktop"
    view_mode: str = "live"
    mounted: bool = False
    webkit_available: bool = False
    rome_online: bool = False
    os_builds_ready: int = 0
    os_builds_total: int = 4
    base_url: str = DEFAULT_ROME_BASE_URL
    synced_session_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": ROME_OS_CONTRACT,
            "active_workspace": self.active_workspace,
            "view_mode": self.view_mode,
            "mounted": self.mounted,
            "webkit_available": self.webkit_available,
            "rome_online": self.rome_online,
            "os_builds_ready": self.os_builds_ready,
            "os_builds_total": self.os_builds_total,
            "base_url": self.base_url,
            "synced_session_id": self.synced_session_id,
            "workspaces": [
                {
                    "id": ws.id,
                    "label": ws.label,
                    "role_cue": ws.role_cue,
                    "atk_name": f"gem-rome:{ws.id}",
                    "active": ws.id == self.active_workspace,
                }
                for ws in ROME_OS_WORKSPACES
            ],
            "loopback_only": True,
        }


class GemRomeOsView:
    """Native full-panel GEM / Rome OS compartment embedded cleanly inside GEM."""

    def __init__(
        self,
        *,
        get_session_id: Callable[[], str],
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], Any] | None = None,
        on_popout_url: Callable[[str], Any] | None = None,
        on_state_changed: Callable[[], None] | None = None,
        base_url: str | None = None,
        enable_webkit: bool = True,
        probe_fn: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk  # noqa: E402

        self._Gtk = Gtk
        self._GLib = GLib
        self._get_session_id = get_session_id
        self._on_log_event = on_log_event
        self._on_status = on_status
        self._on_open_external_url = on_open_external_url
        self._on_popout_url = on_popout_url
        self._on_state_changed = on_state_changed
        self._base_url = get_rome_base_url(base_url)
        self._enable_webkit = bool(enable_webkit)
        self._probe_fn = probe_fn or probe_rome_os_status

        self._active_workspace = "desktop"
        self._view_mode = "live"
        self._webview: Any | None = None
        self._webview_loaded = False
        self._pending_js: str | None = None
        self._last_probe: dict[str, Any] = {}
        self._probe_in_flight = False
        self._last_probe_ts = 0.0
        self._destroyed = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.get_style_context().add_class("gem-rome-root")
        self.widget.connect("destroy", self._on_destroy)

        # ---- Compact Single-Row Workspace & Control Bar (Miller Bandpass = 6 Workspaces) ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-rome-bar")
        self.bar = bar

        self._ws_buttons: dict[str, Any] = {}
        for ws in ROME_OS_WORKSPACES:
            btn = Gtk.Button(label=ws.label)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-rome-ws-btn")
            btn.set_tooltip_text(f"Rome OS: {ws.label} ({ws.role_cue}) - {ws.description}")
            self._set_a11y(btn, f"gem-rome:{ws.id}", f"Switch Rome OS workspace to {ws.label}: {ws.role_cue}")
            btn.connect("clicked", lambda _b, w=ws.id: self.open_workspace(w))
            bar.pack_start(btn, False, False, 0)
            self._ws_buttons[ws.id] = btn

        self.status_pill = Gtk.Label(label="4-OS Probing...")
        self.status_pill.get_style_context().add_class("gem-rome-status-pill")
        self._set_a11y(self.status_pill, "gem-rome:status", "Live GEM / Rome 4-OS readiness status")

        self.mode_btn = Gtk.Button(label="4-OS Deck")
        self.mode_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mode_btn.set_can_focus(False)
        self.mode_btn.get_style_context().add_class("gem-rome-action-btn")
        self.mode_btn.set_tooltip_text("Toggle between Live Embedded Rome OS and Native GTK 4-OS Telemetry Deck")
        self._set_a11y(self.mode_btn, "gem-rome:toggle-mode", "Toggle Live Rome OS viewport vs Native 4-OS Deck")
        self.mode_btn.connect("clicked", lambda *_: self.toggle_view_mode())

        self.sync_btn = Gtk.Button(label="Sync Session")
        self.sync_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.sync_btn.set_can_focus(False)
        self.sync_btn.get_style_context().add_class("gem-rome-action-btn")
        self.sync_btn.set_tooltip_text("Push active $GEM_SESSION into Rome OS SUNBURST.APP")
        self._set_a11y(self.sync_btn, "gem-rome:sync-session", "Sync active GEM session to Rome OS Sunburst")
        self.sync_btn.connect("clicked", lambda *_: self.sync_active_session())

        self.popout_btn = Gtk.Button(label="Pop Out")
        self.popout_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.popout_btn.set_can_focus(False)
        self.popout_btn.get_style_context().add_class("gem-rome-action-btn")
        self.popout_btn.set_tooltip_text("Open current Rome OS workspace in a standalone isolated window")
        self._set_a11y(self.popout_btn, "gem-rome:popout", "Open current Rome OS workspace in a separate window")
        self.popout_btn.connect("clicked", lambda *_: self.popout_current_workspace())

        self.kvm_btn = Gtk.Button(label="GEM-V KVM")
        self.kvm_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.kvm_btn.set_can_focus(False)
        self.kvm_btn.get_style_context().add_class("gem-rome-action-btn")
        self.kvm_btn.set_tooltip_text("Launch GEM OS v2.10.0 bare-metal desktop in QEMU KVM")
        self._set_a11y(self.kvm_btn, "gem-rome:gem-v-kvm", "Launch GEM OS v2.10.0 bare-metal desktop in KVM")
        self.kvm_btn.connect("clicked", lambda *_: self.launch_gem_v_kvm())

        bar.pack_end(self.kvm_btn, False, False, 0)
        bar.pack_end(self.popout_btn, False, False, 0)
        bar.pack_end(self.sync_btn, False, False, 0)
        bar.pack_end(self.mode_btn, False, False, 0)
        bar.pack_end(self.status_pill, False, False, 4)
        self.widget.pack_start(bar, False, False, 0)

        # ---- Main Viewport Stack: Live Chromeless Rome OS vs Native 4-OS Telemetry Deck ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(110)

        self._live_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._live_placeholder = Gtk.Label(
            label="GEM / Rome OS mounts lazily on first view (0 ms startup overhead)."
        )
        self._live_placeholder.set_halign(Gtk.Align.CENTER)
        self._live_placeholder.set_valign(Gtk.Align.CENTER)
        self._live_host.pack_start(self._live_placeholder, True, True, 0)

        self._deck_scroll = Gtk.ScrolledWindow()
        self._deck_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._deck_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._deck_box.get_style_context().add_class("gem-rome-deck")
        self._deck_scroll.add(self._deck_box)

        self._deck_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._deck_banner.get_style_context().add_class("gem-rome-banner")
        self._deck_banner_lbl = Gtk.Label(
            label="GEM / Rome OS Native 4-Build Control Deck (Loopback 127.0.0.1:8774)",
            xalign=0,
        )
        self._deck_banner_lbl.set_line_wrap(True)
        self._start_daemon_btn = Gtk.Button(label="Start Rome OS (:8774)")
        self._start_daemon_btn.get_style_context().add_class("gem-rome-action-btn")
        self._start_daemon_btn.set_no_show_all(True)
        self._start_daemon_btn.set_visible(False)
        self._set_a11y(self._start_daemon_btn, "gem-rome:start-daemon", "Start local loopback Rome OS daemon")
        self._start_daemon_btn.connect("clicked", lambda *_: self._on_start_daemon_clicked())

        self._refresh_deck_btn = Gtk.Button(label="Refresh 4-OS")
        self._refresh_deck_btn.get_style_context().add_class("gem-rome-action-btn")
        self._set_a11y(self._refresh_deck_btn, "gem-rome:refresh", "Probe all 4 local OS builds")
        self._refresh_deck_btn.connect("clicked", lambda *_: self.probe_async(force=True))

        self._enroll_fleet_btn = Gtk.Button(label="Enroll 4-OS (Ed25519)")
        self._enroll_fleet_btn.get_style_context().add_class("gem-rome-action-btn")
        self._set_a11y(
            self._enroll_fleet_btn,
            "gem-rome:enroll-fleet",
            "Enroll all 4 OS targets onto the Phase 1 C99 spine with Ed25519 and SHA-384 attestation",
        )
        self._enroll_fleet_btn.connect("clicked", lambda *_: self.enroll_fleet_async())

        self._open_unified_btn = Gtk.Button(label="Unified OS v2")
        self._open_unified_btn.get_style_context().add_class("gem-rome-action-btn")
        self._set_a11y(self._open_unified_btn, "gem-rome:unified-os", "Open Rome OS Unified Phase 1-5A Cockpit")
        self._open_unified_btn.connect("clicked", lambda *_: self.open_extended_app("unified"))

        self._open_cern_btn = Gtk.Button(label="CERN + PT 2.0")
        self._open_cern_btn.get_style_context().add_class("gem-rome-action-btn")
        self._set_a11y(self._open_cern_btn, "gem-rome:cern-pt2", "Open Rome OS CERN Boutique and Presentation Team 2.0 Desk")
        self._open_cern_btn.connect("clicked", lambda *_: self.open_extended_app("cern"))

        self._project_pt2_btn = Gtk.Button(label="Project -> PT 2.0")
        self._project_pt2_btn.get_style_context().add_class("gem-rome-action-btn")
        self._set_a11y(self._project_pt2_btn, "gem-rome:project-pt2", "Project live Rome OS snapshot to 1990 Presentation Team 2.0")
        self._project_pt2_btn.connect("clicked", lambda *_: self.project_to_pt2_async())

        self._deck_banner.pack_start(self._deck_banner_lbl, True, True, 0)
        self._deck_banner.pack_end(self._refresh_deck_btn, False, False, 0)
        self._deck_banner.pack_end(self._project_pt2_btn, False, False, 0)
        self._deck_banner.pack_end(self._open_cern_btn, False, False, 0)
        self._deck_banner.pack_end(self._open_unified_btn, False, False, 0)
        self._deck_banner.pack_end(self._enroll_fleet_btn, False, False, 0)
        self._deck_banner.pack_end(self._start_daemon_btn, False, False, 0)
        self._deck_box.pack_start(self._deck_banner, False, False, 0)

        self._cards_grid = Gtk.Grid()
        self._cards_grid.set_row_spacing(10)
        self._cards_grid.set_column_spacing(10)
        self._cards_grid.set_column_homogeneous(True)
        self._deck_box.pack_start(self._cards_grid, False, False, 0)

        self._sessions_lbl = Gtk.Label(label="", xalign=0)
        self._sessions_lbl.set_line_wrap(True)
        self._sessions_lbl.get_style_context().add_class("gem-rome-card-meta")
        self._deck_box.pack_start(self._sessions_lbl, False, False, 0)

        self.stack.add_named(self._live_host, "live")
        self.stack.add_named(self._deck_scroll, "deck")
        self.stack.set_visible_child_name("deck")
        self.widget.pack_start(self.stack, True, True, 0)

        self._sync_workspace_buttons()
        self._render_deck_cards({})

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    @staticmethod
    def _set_a11y(widget: Any, name: str, description: str) -> None:
        try:
            acc = widget.get_accessible()
            if acc is not None:
                acc.set_name(name)
                acc.set_description(description)
        except Exception:
            pass

    def _emit_event(self, phase: str, details: Mapping[str, Any]) -> None:
        if self._on_log_event is None:
            return
        try:
            payload = {
                "phase": phase,
                "model": "gem-rome-os",
                "action": "OK",
                "rome_workspace": self._active_workspace,
                "base_url": self._base_url,
                **dict(details),
            }
            payload["receipt_sha384"] = canonical_sha384(payload)
            self._on_log_event(payload)
        except Exception:
            pass

    def _notify_state(self) -> None:
        if self._on_state_changed is not None:
            try:
                self._on_state_changed()
            except Exception:
                pass

    def _sync_workspace_buttons(self) -> None:
        for wid, btn in self._ws_buttons.items():
            sc = btn.get_style_context()
            if wid == self._active_workspace:
                sc.add_class("gem-rome-ws-btn-active")
            else:
                sc.remove_class("gem-rome-ws-btn-active")

    def _ensure_webview(self) -> bool:
        """Lazily construct the chromeless, loopback-locked WebKit2.WebView."""
        if self._webview is not None:
            return True
        if not self._enable_webkit:
            return False
        WK = _webkit2_module()
        if WK is None:
            return False
        try:
            ctx = WK.WebContext.new_ephemeral()
            wv = WK.WebView.new_with_context(ctx)
            settings = wv.get_settings()
            if hasattr(settings, "set_enable_javascript"):
                settings.set_enable_javascript(True)
            if hasattr(settings, "set_enable_developer_extras"):
                settings.set_enable_developer_extras(False)
            if hasattr(settings, "set_allow_file_access_from_file_urls"):
                settings.set_allow_file_access_from_file_urls(False)
            if hasattr(settings, "set_allow_universal_access_from_file_urls"):
                settings.set_allow_universal_access_from_file_urls(False)
            if hasattr(settings, "set_hardware_acceleration_policy") and hasattr(WK, "HardwareAccelerationPolicy"):
                settings.set_hardware_acceleration_policy(WK.HardwareAccelerationPolicy.NEVER)
            wv.connect("decide-policy", self._on_decide_policy, WK)
            wv.connect("load-changed", self._on_load_changed, WK)
            self._set_a11y(wv, "gem-rome:viewport", "Chromeless loopback-locked GEM / Rome OS viewport")
            for child in list(self._live_host.get_children()):
                self._live_host.remove(child)
            self._live_host.pack_start(wv, True, True, 0)
            self._live_host.show_all()
            self._webview = wv
            self._emit_event("ROME_OS_MOUNTED", {"webkit": True, "workspace": self._active_workspace})
            return True
        except Exception:
            self._webview = None
            return False

    def _on_decide_policy(self, _wv: Any, decision: Any, decision_type: Any, WK: Any) -> bool:
        """Sister Mono Loopback Firewall: block any non-loopback navigation inside Rome OS."""
        if decision_type not in (WK.PolicyDecisionType.NAVIGATION_ACTION, WK.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        try:
            nav = decision.get_navigation_action()
            req = nav.get_request() if nav is not None else None
            uri = str(req.get_uri() or "") if req is not None else ""
        except Exception:
            uri = ""
        if not uri or uri.startswith("about:") or is_loopback_rome_url(uri):
            if decision_type == WK.PolicyDecisionType.NEW_WINDOW_ACTION and is_loopback_rome_url(uri):
                decision.ignore()
                if self._on_popout_url is not None:
                    self._on_popout_url(uri)
                return True
            return False
        # Route external URLs out of the Rome OS compartment into GEM's isolated Browser
        decision.ignore()
        if self._on_open_external_url is not None:
            self._on_open_external_url(uri)
        if self._on_status is not None:
            self._on_status(f"Loopback firewall routed external URL to isolated Browser: {uri}")
        return True

    def _on_load_changed(self, wv: Any, load_event: Any, WK: Any) -> None:
        if load_event == WK.LoadEvent.FINISHED:
            self._webview_loaded = True
            if self._pending_js:
                js = self._pending_js
                self._pending_js = None
                try:
                    wv.run_javascript(js, None, None, None)
                except Exception:
                    pass

    def open_workspace(self, workspace: str = "desktop", *, session_id: str | None = None, show_live: bool = True) -> dict[str, Any]:
        """Activate a specific Rome OS workspace natively inside GEM."""
        ws = normalize_rome_workspace(workspace)
        sid = str(session_id if session_id is not None else (self._get_session_id() or "")).strip()
        self._active_workspace = ws
        self._sync_workspace_buttons()

        url = build_rome_workspace_url(ws, session_id=sid, base_url=self._base_url, embed=True)
        js = build_rome_workspace_js(ws, session_id=sid)

        mounted_live = False
        if show_live and self._ensure_webview():
            mounted_live = True
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            self.mode_btn.set_label("4-OS Deck")
            current_uri = ""
            try:
                current_uri = str(self._webview.get_uri() or "")
            except Exception:
                current_uri = ""
            same_origin = current_uri.startswith(self._base_url)
            if self._webview_loaded and same_origin:
                try:
                    self._webview.run_javascript(js, None, None, None)
                except Exception:
                    self._webview_loaded = False
                    self._pending_js = js if ws in ("zoeverse", "pixel7") else None
                    self._webview.load_uri(url)
            else:
                self._webview_loaded = False
                self._pending_js = js if ws in ("zoeverse", "pixel7") else None
                self._webview.load_uri(url)
        else:
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.mode_btn.set_label("Live OS")

        self.probe_async(force=False)
        self._emit_event("ROME_OS_WORKSPACE", {"workspace": ws, "session_id": sid, "url": url, "mounted_live": mounted_live})
        if self._on_status is not None:
            ws_spec = ROME_WORKSPACE_BY_ID[ws]
            self._on_status(f"Rome OS -> {ws_spec.label} ({ws_spec.role_cue})")
        self._notify_state()
        return self.snapshot().to_dict()

    def open_extended_app(self, app_id: str, *, show_live: bool = True) -> dict[str, Any]:
        """Open an extended Rome OS v2 app (`unified`, `silicon`, `symbiote`, `vault`, `cern`, `pt2`)."""
        key = str(app_id or "unified").strip().lower()
        if key not in ROME_EXTENDED_APPS:
            return self.open_workspace(key, show_live=show_live)
        url = build_rome_app_url(key, base_url=self._base_url, embed=True)
        js = build_rome_app_js(key)
        mounted_live = False
        if show_live and self._ensure_webview():
            mounted_live = True
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            self.mode_btn.set_label("4-OS Deck")
            current_uri = ""
            try:
                current_uri = str(self._webview.get_uri() or "")
            except Exception:
                current_uri = ""
            if self._webview_loaded and current_uri.startswith(self._base_url):
                try:
                    self._webview.run_javascript(js, None, None, None)
                except Exception:
                    self._webview_loaded = False
                    self._pending_js = js
                    self._webview.load_uri(url)
            else:
                self._webview_loaded = False
                self._pending_js = js
                self._webview.load_uri(url)
        else:
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.mode_btn.set_label("Live OS")
        self._emit_event("ROME_OS_EXTENDED_APP", {"app_id": key, "url": url, "mounted_live": mounted_live})
        if self._on_status is not None:
            self._on_status(f"Rome OS v2 -> {key.upper()}")
        self._notify_state()
        return self.snapshot().to_dict()

    def project_to_pt2_async(self) -> None:
        """Project live Rome OS telemetry into 1990 Presentation Team 2.0 (`ROMEOS.PTS`) off the GTK thread."""
        self.status_pill.set_text("Projecting PT 2.0...")
        sid = str(self._get_session_id() or "rome-os-v2").strip() or "rome-os-v2"
        ws = self._active_workspace

        def _worker() -> None:
            try:
                from .gem_pt2_live_bridge import project_rome_os_slide_to_pt2

                res = project_rome_os_slide_to_pt2(active_workspace=ws, session_id=sid)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            self._GLib.idle_add(self._apply_pt2_projection_result, res)

        threading.Thread(target=_worker, daemon=True, name="gem-rome-pt2-proj").start()

    def _apply_pt2_projection_result(self, res: Mapping[str, Any]) -> bool:
        if self._destroyed:
            return False
        if not res.get("ok", True) or res.get("error"):
            self.status_pill.set_text("PT 2.0 Error")
            if self._on_status is not None:
                self._on_status(f"Rome OS -> PT 2.0 projection error: {res.get('error')}")
            return False
        fp = str(res.get("sha384") or "")[:12]
        nbytes = int(res.get("bytes") or 0)
        self.status_pill.set_text(f"PT 2.0 OK ({nbytes}B)")
        self._emit_event("ROME_PT2_PROJECTED", {"bytes": nbytes, "sha384": fp, "workspace": self._active_workspace})
        if self._on_status is not None:
            self._on_status(f"Projected Rome OS to 1990 PT 2.0 ROMEOS.PTS ({nbytes} B, SHA-384 {fp}).")
        return False

    def sync_active_session(self) -> dict[str, Any]:
        """Sync GEM's active `$GEM_SESSION` directly into Rome OS `SUNBURST.APP`."""
        return self.open_workspace("sunburst", session_id=self._get_session_id(), show_live=(self._view_mode == "live"))

    def toggle_view_mode(self, mode: str | None = None) -> str:
        """Switch cleanly between Live Embedded Rome OS and the Native GTK 4-OS Deck."""
        want = str(mode or ("deck" if self._view_mode == "live" else "live")).strip().lower()
        if want == "live" and self._ensure_webview():
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            self.mode_btn.set_label("4-OS Deck")
            if not self._webview_loaded:
                self.open_workspace(self._active_workspace, show_live=True)
        else:
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.mode_btn.set_label("Live OS")
            self.probe_async(force=True)
        self._notify_state()
        return self._view_mode

    def popout_current_workspace(self) -> str:
        """Open the active Rome OS workspace in a standalone isolated OS window."""
        sid = str(self._get_session_id() or "").strip()
        url = build_rome_workspace_url(self._active_workspace, session_id=sid, base_url=self._base_url, embed=False)
        if ROME_STANDALONE_LAUNCHER.is_file():
            try:
                subprocess.Popen(
                    [str(ROME_STANDALONE_LAUNCHER), "--workspace", self._active_workspace, "--session", sid, "--url", url],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                if self._on_status is not None:
                    self._on_status(f"Launched standalone Rome OS window ({self._active_workspace}).")
                return url
            except OSError:
                pass
        if self._on_popout_url is not None:
            self._on_popout_url(url)
        return url

    def launch_gem_v_kvm(self) -> bool:
        """Launch standalone GEM-V (GEM OS v2.10.0) in its own QEMU KVM window."""
        if not GEM_V_KVM_LAUNCHER.is_file():
            if self._on_status is not None:
                self._on_status(f"GEM-V KVM launcher not found at {GEM_V_KVM_LAUNCHER}.")
            return False
        try:
            subprocess.Popen(
                [str(GEM_V_KVM_LAUNCHER)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            if self._on_status is not None:
                self._on_status("Launched GEM-V (GEM OS v2.10.0) in standalone QEMU KVM window.")
            return True
        except OSError as exc:
            if self._on_status is not None:
                self._on_status(f"Failed to launch GEM-V KVM: {exc}")
            return False

    def _on_start_daemon_clicked(self) -> None:
        res = start_rome_os_daemon(port=int(urlparse(self._base_url).port or 8774))
        if res.get("ok"):
            self.status_pill.set_text("Starting :8774...")
            if self._on_status is not None:
                self._on_status(f"Launched local loopback Rome OS daemon (PID {res.get('pid')})")
            self._GLib.timeout_add(1200, lambda: (self.probe_async(force=True), False)[1])
        else:
            self.status_pill.set_text("Start Failed")
            if self._on_status is not None:
                self._on_status(f"Rome OS start failed: {res.get('error')}")

    def probe_async(self, *, force: bool = False) -> None:
        """Probe all 4 local OS builds off the GTK main thread (non-blocking)."""
        now = time.monotonic()
        if self._probe_in_flight:
            return
        if not force and self._last_probe and (now - self._last_probe_ts) < 6.0:
            return
        self._probe_in_flight = True

        def _worker() -> None:
            data = self._probe_fn(base_url=self._base_url)
            self._GLib.idle_add(self._apply_probe_result, data)

        threading.Thread(target=_worker, daemon=True, name="gem-rome-probe").start()

    def enroll_fleet_async(self, *, run_rtl_lint: bool = True) -> None:
        """Enroll all 4 OS targets with Ed25519 + SHA-384 attestation off the GTK thread."""
        self.status_pill.set_text("Enrolling 4-OS...")
        if self._on_status is not None:
            self._on_status("Enrolling 4-OS Fleet onto Phase 1 C99 spine (Ed25519 + Sister Mono Firewall)...")

        def _worker() -> None:
            try:
                from .gem_fleet_control import enroll_four_os_fleet

                rec = enroll_four_os_fleet(run_rtl_lint=run_rtl_lint, run_ed25519_proof=True, probe_adb=True, emit_to_session=True)
            except Exception as exc:
                rec = {"all_enrolled": False, "enrolled_count": 0, "targets_total": 4, "error": str(exc)}
            self._GLib.idle_add(self._apply_enrollment_result, rec)

        threading.Thread(target=_worker, daemon=True, name="gem-rome-enroll").start()

    def _apply_enrollment_result(self, rec: Mapping[str, Any]) -> bool:
        if self._destroyed:
            return False
        cnt = int(rec.get("enrolled_count") or 0)
        tot = int(rec.get("targets_total") or 4)
        fp = str(rec.get("enrollment_sha384") or "")[:16]
        if rec.get("error"):
            self.status_pill.set_text("Enroll Error")
            if self._on_status is not None:
                self._on_status(f"4-OS Fleet enrollment error: {rec.get('error')}")
            return False
        self.status_pill.set_text(f"{cnt}/{tot} Enrolled")
        self._deck_banner_lbl.set_text(
            f"4-OS Fleet Enrolled ({cnt}/{tot})  |  Ed25519+SHA-384 {fp}  |  Sister Mono Loopback Firewall OK"
        )
        self._emit_event(
            "ROME_FLEET_ENROLLED",
            {
                "enrolled_count": cnt,
                "targets_total": tot,
                "enrollment_sha384": fp,
                "all_enrolled": bool(rec.get("all_enrolled")),
            },
        )
        if self._on_status is not None:
            self._on_status(f"Enrolled {cnt}/{tot} Rome OS fleet targets (Ed25519 + SHA-384 {fp}).")
        self.probe_async(force=True)
        return False

    def _apply_probe_result(self, data: Mapping[str, Any]) -> bool:
        self._probe_in_flight = False
        if self._destroyed:
            return False
        self._last_probe = dict(data)
        self._last_probe_ts = time.monotonic()
        summary = dict(data.get("summary") or {})
        online = bool(data.get("rome_online"))
        ready = int(summary.get("os_builds_ready") or 0)
        total = int(summary.get("os_builds_total") or 4)
        if online:
            self.status_pill.set_text(f"{ready}/{total} OS Live")
            self._start_daemon_btn.set_visible(False)
            self._deck_banner_lbl.set_text(
                f"GEM / Rome OS Online ({self._base_url})  |  {ready}/{total} OS Builds Ready  |  Loopback Only"
            )
        else:
            self.status_pill.set_text("Rome Offline")
            self._start_daemon_btn.set_visible(True)
            self._deck_banner_lbl.set_text(
                f"Rome OS ({self._base_url}) is offline. Click 'Start Rome OS (:8774)' to launch locally."
            )
            if self._view_mode == "live" and not self._webview_loaded:
                self._view_mode = "deck"
                self.stack.set_visible_child_name("deck")
                self.mode_btn.set_label("Live OS")
        self._render_deck_cards(data)
        self._notify_state()
        return False

    def _render_deck_cards(self, data: Mapping[str, Any]) -> None:
        Gtk = self._Gtk
        for child in list(self._cards_grid.get_children()):
            self._cards_grid.remove(child)

        builds = list(data.get("os_builds") or [])
        if not builds:
            builds = [
                {"id": "gem_rome_os", "name": "GEM / Rome OS", "online": False, "port": 8774, "role": "Atari TOS / ViewMAX / SUNBURST.APP Host"},
                {"id": "zoe_frontier_os", "name": "Zoe Frontier OS", "online": False, "port": 8780, "role": "12-Tab Creative Studio & PETSc"},
                {"id": "zoe_bare_metal_os", "name": "Zoe Bare-Metal OS", "online": False, "mode": "offline_image_ready", "role": "UEFI ISO + Pixel 7 ARM64 (auto_flash=False)"},
                {"id": "gem_os_view", "name": "Zoe Unified Desktop", "online": False, "port": 8770, "role": "Service Control Plane & Zoe-1 Core"},
            ]

        ws_for_build = {
            "gem_rome_os": "desktop",
            "zoe_frontier_os": "frontier",
            "zoe_bare_metal_os": "pixel7",
            "gem_os_view": "gemz",
        }
        for idx, b in enumerate(builds[:4]):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("gem-rome-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            title = Gtk.Label(label=str(b.get("name") or b.get("id") or "OS Build"), xalign=0)
            title.get_style_context().add_class("gem-rome-card-title")
            state_lbl = Gtk.Label(label="ONLINE" if b.get("online") else "OFFLINE")
            state_lbl.get_style_context().add_class("gem-rome-status-pill")
            top.pack_start(title, True, True, 0)
            top.pack_end(state_lbl, False, False, 0)
            card.pack_start(top, False, False, 0)

            role_lbl = Gtk.Label(label=str(b.get("role") or b.get("mode") or ""), xalign=0)
            role_lbl.set_line_wrap(True)
            role_lbl.get_style_context().add_class("gem-rome-card-sub")
            card.pack_start(role_lbl, False, False, 0)

            meta_bits: list[str] = []
            if b.get("port"):
                meta_bits.append(f"127.0.0.1:{b['port']}")
            if b.get("contract"):
                meta_bits.append(str(b["contract"]))
            if b.get("suite_summary"):
                ss = b["suite_summary"]
                meta_bits.append(f"{ss.get('suites', 6)} suites / {ss.get('unified_os_units', 0)} units")
            meta_lbl = Gtk.Label(label="  |  ".join(meta_bits) or "Loopback compartment", xalign=0)
            meta_lbl.get_style_context().add_class("gem-rome-card-meta")
            card.pack_start(meta_lbl, False, False, 0)

            target_ws = ws_for_build.get(str(b.get("id") or ""), "gemz")
            open_btn = Gtk.Button(label=f"Open {ROME_WORKSPACE_BY_ID[target_ws].label}")
            open_btn.get_style_context().add_class("gem-rome-action-btn")
            open_btn.set_halign(Gtk.Align.START)
            open_btn.connect("clicked", lambda _b, w=target_ws: self.open_workspace(w, show_live=True))
            card.pack_end(open_btn, False, False, 0)

            self._cards_grid.attach(card, idx % 2, idx // 2, 1, 1)

        sessions = list(data.get("gem_sessions") or [])
        active_sid = str(self._get_session_id() or "")
        if sessions:
            top_ids = ", ".join(f"{s.get('session_id')} ({s.get('events_count', 0)})" for s in sessions[:5])
            self._sessions_lbl.set_text(
                f"Active $GEM_SESSION: {active_sid or '(none)'}  |  Rome-visible sessions ({len(sessions)}): {top_ids}"
            )
        else:
            self._sessions_lbl.set_text(f"Active $GEM_SESSION: {active_sid or '(none)'}  |  Loopback read-only sync ready.")
        self._cards_grid.show_all()

    def snapshot(self) -> RomeOsSnapshot:
        """Return structured live state for GEM's AI Spatial Scene Graph."""
        summary = dict(self._last_probe.get("summary") or {})
        return RomeOsSnapshot(
            active_workspace=self._active_workspace,
            view_mode=self._view_mode,
            mounted=self._webview is not None,
            webkit_available=self._enable_webkit and (_webkit2_module() is not None),
            rome_online=bool(self._last_probe.get("rome_online")),
            os_builds_ready=int(summary.get("os_builds_ready") or 0),
            os_builds_total=int(summary.get("os_builds_total") or 4),
            base_url=self._base_url,
            synced_session_id=str(self._get_session_id() or ""),
        )


__all__ = [
    "DEFAULT_ROME_BASE_URL",
    "DEFAULT_ROME_SCRIPT",
    "GemRomeOsView",
    "ROME_EXTENDED_APPS",
    "ROME_OS_CONTRACT",
    "ROME_OS_CSS",
    "RomeOsSnapshot",
    "build_rome_app_js",
    "build_rome_app_url",
    "build_rome_workspace_js",
    "build_rome_workspace_url",
    "get_rome_base_url",
    "is_loopback_rome_url",
    "normalize_rome_workspace",
    "probe_rome_os_status",
    "start_rome_os_daemon",
]
