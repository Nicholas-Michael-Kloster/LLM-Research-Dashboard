"""Native Ubuntu-style #4 Displays Settings Panel for GEM OS (GTK 3 + Mutter DBus).

Matches modern Ubuntu / libadwaita Displays Settings layout and behavior:
  - Centered `Displays` header with contextual `Apply` / `Revert` bar when
    pending monitor edits exist
  - Interactive Cairo multi-monitor arrangement preview (numbered monitors,
    primary badge, resolution/Hz tag, click-to-select, Join / Mirror toggle,
    Primary Display picker, and Left/Right swap controls)
  - Selected Display boxed-list group: Orientation, Resolution (with aspect
    ratio), Refresh Rate (dynamically filtered per resolution), Scale buttons
    (100% / 125% / 150% / 175% / 200%), and Fractional Scaling switch
  - `Night Light >` sub-page with On/Off switch, Schedule (`Sunset to Sunrise`
    vs `Manual Schedule`), From/To hours, and Color Temperature slider
    (`org.gnome.settings-daemon.plugins.color`)

Uses standard session DBus `org.gnome.Mutter.DisplayConfig` (works natively on
both Wayland and X11 GNOME) with `xrandr` fallback and standard `gsettings`.
All probes/writes run asynchronously and stay strictly test-guarded under
PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH=1. Zero U+2014 em dashes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import os
import re
import shutil
import subprocess
import threading
from typing import Any, Callable

from .gem_network_settings import format_gsettings_strv, parse_gsettings_strv
from .gem_settings_adw import (
    make_action_row,
    make_boxed_group,
    make_clamp_bin,
    make_icon_button,
    make_page_header,
    make_section_header,
    make_switch_row,
    populate_boxed_group,
)


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _run_cmd(argv: list[str], *, timeout: float = 3.0) -> tuple[int, str, str]:
    if _in_test_runner():
        return (0, "", "")
    exe = shutil.which(argv[0]) if argv else None
    if not exe:
        return (127, "", f"{argv[0]} not found")
    try:
        proc = subprocess.run(
            [exe, *argv[1:]],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return (int(proc.returncode), (proc.stdout or "").strip(), (proc.stderr or "").strip())
    except subprocess.TimeoutExpired:
        return (124, "", "Command timed out")
    except Exception as exc:
        return (1, "", str(exc))


# ---------------------------------------------------------------------------
# Pure-Python Display & Night Light models + parsers (100% unit-testable)
# ---------------------------------------------------------------------------

ORIENTATION_LABELS: tuple[tuple[int, str], ...] = (
    (0, "Landscape"),
    (1, "Portrait Right"),
    (3, "Portrait Left"),
    (2, "Landscape (flipped)"),
)
ORIENTATION_BY_CODE: dict[int, str] = dict(ORIENTATION_LABELS)


@dataclass
class DisplayMode:
    mode_id: str
    width: int
    height: int
    refresh_hz: float
    preferred_scale: float = 1.0
    supported_scales: list[float] = field(default_factory=lambda: [1.0, 2.0])
    is_current: bool = False
    is_preferred: bool = False


@dataclass
class DisplayMonitor:
    connector: str
    display_name: str
    is_builtin: bool = False
    is_primary: bool = False
    enabled: bool = True
    x: int = 0
    y: int = 0
    scale: float = 1.0
    transform: int = 0
    current_mode_id: str = ""
    width: int = 1920
    height: int = 1080
    refresh_hz: float = 60.0
    modes: list[DisplayMode] = field(default_factory=list)


@dataclass
class NightLightConfig:
    enabled: bool = False
    schedule_automatic: bool = True
    schedule_from: float = 20.0
    schedule_to: float = 6.0
    temperature: int = 3700  # Kelvin: 1700 (warmest) .. 4700 (least warm)


@dataclass
class DisplaysSnapshot:
    serial: int = 0
    monitors: list[DisplayMonitor] = field(default_factory=list)
    mirrored: bool = False
    fractional_scaling: bool = False
    night_light: NightLightConfig = field(default_factory=NightLightConfig)
    backend: str = "mutter"


def format_aspect_ratio(width: int, height: int) -> str:
    w, h = max(1, int(width)), max(1, int(height))
    g = math.gcd(w, h)
    rw, rh = w // g, h // g
    if (rw, rh) == (8, 5):
        return "16:10"
    if (rw, rh) == (64, 27) or (rw, rh) == (43, 18):
        return "21:9"
    if rw <= 32 and rh <= 18:
        return f"{rw}:{rh}"
    ratio = w / float(h)
    if abs(ratio - 16.0 / 9.0) < 0.04:
        return "16:9"
    if abs(ratio - 16.0 / 10.0) < 0.04:
        return "16:10"
    if abs(ratio - 4.0 / 3.0) < 0.04:
        return "4:3"
    return f"{rw}:{rh}"


def format_resolution_label(width: int, height: int) -> str:
    return f"{int(width)} x {int(height)} ({format_aspect_ratio(width, height)})"


def format_refresh_label(hz: float) -> str:
    return f"{float(hz):.2f} Hz"


def format_scale_label(scale: float) -> str:
    return f"{int(round(float(scale) * 100.0))}%"


def format_hour_float(val: float) -> str:
    v = max(0.0, min(23.99, float(val)))
    hh = int(v)
    mm = int(round((v - hh) * 60.0))
    if mm >= 60:
        hh = (hh + 1) % 24
        mm = 0
    return f"{hh:02d}:{mm:02d}"


def logical_dimensions(mon: DisplayMonitor) -> tuple[int, int]:
    """Return logical (width, height) accounting for rotation and scale."""
    sc = max(0.5, float(mon.scale or 1.0))
    w = int(round(mon.width / sc))
    h = int(round(mon.height / sc))
    if mon.transform in (1, 3, 5, 7):
        return (h, w)
    return (w, h)


def unique_resolutions(modes: list[DisplayMode]) -> list[tuple[int, int]]:
    """Return unique (width, height) pairs sorted largest pixel area first."""
    seen: set[tuple[int, int]] = set()
    res: list[tuple[int, int]] = []
    for m in modes:
        key = (int(m.width), int(m.height))
        if key not in seen and key[0] > 0 and key[1] > 0:
            seen.add(key)
            res.append(key)
    res.sort(key=lambda r: (-(r[0] * r[1]), -r[0]))
    return res


def refresh_modes_for_resolution(modes: list[DisplayMode], width: int, height: int) -> list[DisplayMode]:
    """Return modes matching (width, height) sorted highest refresh rate first."""
    matched = [m for m in modes if int(m.width) == int(width) and int(m.height) == int(height)]
    matched.sort(key=lambda m: -float(m.refresh_hz))
    # Deduplicate near-identical refresh rates (within 0.02 Hz)
    out: list[DisplayMode] = []
    for m in matched:
        if out and abs(out[-1].refresh_hz - m.refresh_hz) < 0.02:
            if m.is_current and not out[-1].is_current:
                out[-1] = m
            continue
        out.append(m)
    return out


def supported_scale_steps(mon: DisplayMonitor, *, fractional: bool = True) -> list[float]:
    """Return clean Ubuntu-style percentage scales (100%, 125%, 150%, 175%, 200%)."""
    cur_mode = next((m for m in mon.modes if m.mode_id == mon.current_mode_id), None)
    raw_scales = list(cur_mode.supported_scales) if (cur_mode and cur_mode.supported_scales) else [1.0, 1.25, 1.5, 2.0]
    if not fractional:
        raw_scales = [s for s in raw_scales if abs(s - round(s)) < 0.01] or [1.0]
    # Snap near-quarter scales (1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0) cleanly
    clean: list[float] = []
    for s in sorted(set(round(float(x), 4) for x in raw_scales if 0.75 <= float(x) <= 3.5)):
        pct = int(round(s * 100.0))
        if fractional:
            # Prefer clean 25% increments like Ubuntu while keeping exact current scale
            if pct % 25 == 0 or abs(s - mon.scale) < 0.02:
                if not any(abs(c - s) < 0.02 for c in clean):
                    clean.append(s)
        else:
            if pct % 100 == 0 or abs(s - mon.scale) < 0.02:
                if not any(abs(c - s) < 0.02 for c in clean):
                    clean.append(s)
    if not clean:
        clean = [1.0]
    return clean[:5]


def parse_mutter_current_state(unpacked: tuple[Any, ...]) -> tuple[int, list[DisplayMonitor], bool]:
    """Parse unpacked `org.gnome.Mutter.DisplayConfig.GetCurrentState` tuple."""
    if not isinstance(unpacked, (tuple, list)) or len(unpacked) < 3:
        return (0, [], False)
    serial = int(unpacked[0])
    raw_monitors = unpacked[1] or []
    raw_logicals = unpacked[2] or []

    logical_by_conn: dict[str, tuple[int, int, float, int, bool]] = {}
    mirrored = False
    for log_entry in raw_logicals:
        if len(log_entry) < 6:
            continue
        lx, ly, lscale, ltrans, lprim, mlist = log_entry[:6]
        if len(mlist) > 1:
            mirrored = True
        for mspec in mlist:
            conn = str(mspec[0])
            logical_by_conn[conn] = (int(lx), int(ly), float(lscale), int(ltrans), bool(lprim))

    monitors: list[DisplayMonitor] = []
    for mon_entry in raw_monitors:
        if len(mon_entry) < 3:
            continue
        spec, raw_modes, mprops = mon_entry[:3]
        conn = str(spec[0])
        prod = str(spec[2] or "")
        props = mprops if isinstance(mprops, dict) else {}
        is_builtin = bool(props.get("is-builtin", False))
        disp_name = str(props.get("display-name") or "").strip()
        if not disp_name:
            disp_name = "Built-in display" if is_builtin else (prod or conn)

        modes: list[DisplayMode] = []
        cur_mode: DisplayMode | None = None
        pref_mode: DisplayMode | None = None
        for m in raw_modes or []:
            if len(m) < 7:
                continue
            mid, mw, mh, mhz, mpref_sc, mscales, mdict = m[:7]
            mp = mdict if isinstance(mdict, dict) else {}
            dm = DisplayMode(
                mode_id=str(mid),
                width=int(mw),
                height=int(mh),
                refresh_hz=float(mhz),
                preferred_scale=float(mpref_sc or 1.0),
                supported_scales=[float(x) for x in (mscales or [1.0])],
                is_current=bool(mp.get("is-current", False)),
                is_preferred=bool(mp.get("is-preferred", False)),
            )
            modes.append(dm)
            if dm.is_current:
                cur_mode = dm
            if dm.is_preferred and pref_mode is None:
                pref_mode = dm

        active_m = cur_mode or pref_mode or (modes[0] if modes else None)
        linfo = logical_by_conn.get(conn)
        monitors.append(
            DisplayMonitor(
                connector=conn,
                display_name=disp_name,
                is_builtin=is_builtin,
                is_primary=bool(linfo[4]) if linfo else (len(monitors) == 0),
                enabled=(linfo is not None),
                x=linfo[0] if linfo else 0,
                y=linfo[1] if linfo else 0,
                scale=linfo[2] if linfo else 1.0,
                transform=linfo[3] if linfo else 0,
                current_mode_id=active_m.mode_id if active_m else "",
                width=active_m.width if active_m else 1920,
                height=active_m.height if active_m else 1080,
                refresh_hz=active_m.refresh_hz if active_m else 60.0,
                modes=modes,
            )
        )

    monitors.sort(key=lambda m: (m.x, m.y, 0 if m.is_primary else 1, m.connector))
    return (serial, monitors, mirrored)


_XRANDR_CONN_RE = re.compile(
    r"^(\S+)\s+connected\s+(primary\s+)?(?:(\d+)x(\d+)\+(-?\d+)\+(-?\d+))?"
)
_XRANDR_MODE_RE = re.compile(r"^\s+(\d+)x(\d+)\s+(.+)$")


def parse_xrandr_query(raw: str) -> list[DisplayMonitor]:
    """Fallback parser for `xrandr --query` on non-Mutter X11 desktops."""
    monitors: list[DisplayMonitor] = []
    cur: DisplayMonitor | None = None
    for line in str(raw or "").splitlines():
        mc = _XRANDR_CONN_RE.match(line)
        if mc:
            conn = mc.group(1)
            is_prim = bool(mc.group(2))
            w = int(mc.group(3)) if mc.group(3) else 1920
            h = int(mc.group(4)) if mc.group(4) else 1080
            x = int(mc.group(5)) if mc.group(5) else 0
            y = int(mc.group(6)) if mc.group(6) else 0
            is_bi = conn.lower().startswith(("edp", "lvds", "dsi"))
            cur = DisplayMonitor(
                connector=conn,
                display_name="Built-in display" if is_bi else conn,
                is_builtin=is_bi,
                is_primary=is_prim,
                enabled=bool(mc.group(3)),
                x=x,
                y=y,
                width=w,
                height=h,
            )
            monitors.append(cur)
            continue
        if cur is not None:
            if line and not line[0].isspace():
                cur = None
                continue
            mm = _XRANDR_MODE_RE.match(line)
            if mm:
                mw, mh = int(mm.group(1)), int(mm.group(2))
                for tok in mm.group(3).split():
                    is_c = "*" in tok
                    is_p = "+" in tok
                    clean = tok.replace("*", "").replace("+", "")
                    try:
                        hz = float(clean)
                    except ValueError:
                        continue
                    mid = f"{mw}x{mh}@{hz:.3f}"
                    dm = DisplayMode(mode_id=mid, width=mw, height=mh, refresh_hz=hz, is_current=is_c, is_preferred=is_p)
                    cur.modes.append(dm)
                    if is_c:
                        cur.current_mode_id = mid
                        cur.width = mw
                        cur.height = mh
                        cur.refresh_hz = hz
    monitors.sort(key=lambda m: (m.x, m.y, 0 if m.is_primary else 1, m.connector))
    return monitors


def relayout_horizontal_contiguous(monitors: list[DisplayMonitor]) -> None:
    """Ensure enabled monitors sit contiguously left-to-right with zero overlap/gaps."""
    x_cursor = 0
    for mon in monitors:
        if not mon.enabled:
            continue
        mon.x = x_cursor
        mon.y = 0
        lw, _ = logical_dimensions(mon)
        x_cursor += max(1, lw)


def build_mutter_logical_monitors(
    monitors: list[DisplayMonitor],
    *,
    mirrored: bool = False,
) -> list[tuple[int, int, float, int, bool, list[tuple[str, str, dict[str, Any]]]]]:
    """Build exact Mutter `ApplyMonitorsConfig` logical_monitors argument."""
    active = [m for m in monitors if m.enabled and m.current_mode_id]
    if not active:
        return []
    if not any(m.is_primary for m in active):
        active[0].is_primary = True

    if mirrored and len(active) > 1:
        prim = next((m for m in active if m.is_primary), active[0])
        specs = [(m.connector, m.current_mode_id, {}) for m in active]
        return [(0, 0, float(prim.scale), int(prim.transform), True, specs)]

    ordered = sorted(active, key=lambda m: (m.x, m.y, m.connector))
    relayout_horizontal_contiguous(ordered)
    out = []
    for m in ordered:
        out.append(
            (
                int(m.x),
                int(m.y),
                float(m.scale),
                int(m.transform),
                bool(m.is_primary),
                [(m.connector, m.current_mode_id, {})],
            )
        )
    return out


# ---------------------------------------------------------------------------
# Live Mutter DBus + gsettings probes & controls (test-guarded)
# ---------------------------------------------------------------------------


def _gsettings_get(schema: str, key: str) -> str:
    rc, out, _ = _run_cmd(["gsettings", "get", schema, key], timeout=1.5)
    return out if rc == 0 else ""


def _gsettings_set(schema: str, key: str, value: str) -> tuple[bool, str]:
    if _in_test_runner():
        return (True, "Updated (test guarded).")
    rc, out, err = _run_cmd(["gsettings", "set", schema, key, value], timeout=2.0)
    return (rc == 0, err or out or "Updated.")


def probe_night_light_config() -> NightLightConfig:
    if _in_test_runner() or not shutil.which("gsettings"):
        return NightLightConfig()
    s = "org.gnome.settings-daemon.plugins.color"
    en = _gsettings_get(s, "night-light-enabled").strip().lower() == "true"
    auto = _gsettings_get(s, "night-light-schedule-automatic").strip().lower() == "true"
    try:
        s_from = float(_gsettings_get(s, "night-light-schedule-from") or 20.0)
    except ValueError:
        s_from = 20.0
    try:
        s_to = float(_gsettings_get(s, "night-light-schedule-to") or 6.0)
    except ValueError:
        s_to = 6.0
    temp_raw = _gsettings_get(s, "night-light-temperature").replace("uint32", "").strip()
    try:
        temp = max(1700, min(6500, int(temp_raw or 3700)))
    except ValueError:
        temp = 3700
    return NightLightConfig(
        enabled=en,
        schedule_automatic=auto,
        schedule_from=s_from,
        schedule_to=s_to,
        temperature=temp,
    )


def apply_night_light_setting(key: str, value: str) -> tuple[bool, str]:
    return _gsettings_set("org.gnome.settings-daemon.plugins.color", key, value)


def probe_fractional_scaling() -> bool:
    if _in_test_runner() or not shutil.which("gsettings"):
        return False
    feats = parse_gsettings_strv(_gsettings_get("org.gnome.mutter", "experimental-features"))
    return "scale-monitor-framebuffer" in feats


def set_fractional_scaling(enabled: bool) -> tuple[bool, str]:
    if _in_test_runner():
        return (True, "Fractional scaling updated (test guarded).")
    feats = parse_gsettings_strv(_gsettings_get("org.gnome.mutter", "experimental-features"))
    if enabled and "scale-monitor-framebuffer" not in feats:
        feats.append("scale-monitor-framebuffer")
    elif not enabled:
        feats = [f for f in feats if f != "scale-monitor-framebuffer"]
    return _gsettings_set("org.gnome.mutter", "experimental-features", format_gsettings_strv(feats))


def probe_displays_snapshot() -> DisplaysSnapshot:
    """Query live display topology via Mutter DBus (Wayland/X11) with xrandr fallback."""
    if _in_test_runner():
        return DisplaysSnapshot(
            serial=1,
            monitors=[
                DisplayMonitor(
                    connector="eDP-1",
                    display_name="Built-in display",
                    is_builtin=True,
                    is_primary=True,
                    width=1920,
                    height=1080,
                    refresh_hz=60.0,
                    current_mode_id="1920x1080@60.000",
                    modes=[DisplayMode("1920x1080@60.000", 1920, 1080, 60.0, 1.0, [1.0, 1.25, 1.5, 2.0], True, True)],
                )
            ],
            night_light=NightLightConfig(),
            fractional_scaling=True,
            backend="mutter",
        )

    nl = probe_night_light_config()
    frac = probe_fractional_scaling()

    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync(
            "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig",
            "GetCurrentState",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            2500,
            None,
        )
        serial, mons, mirrored = parse_mutter_current_state(res.unpack())
        if mons:
            return DisplaysSnapshot(
                serial=serial,
                monitors=mons,
                mirrored=mirrored,
                fractional_scaling=frac,
                night_light=nl,
                backend="mutter",
            )
    except Exception:
        pass

    _, xr_out, _ = _run_cmd(["xrandr", "--query"], timeout=3.0)
    mons = parse_xrandr_query(xr_out)
    return DisplaysSnapshot(
        serial=0,
        monitors=mons,
        mirrored=False,
        fractional_scaling=frac,
        night_light=nl,
        backend="xrandr",
    )


def apply_displays_config(
    serial: int,
    monitors: list[DisplayMonitor],
    *,
    mirrored: bool = False,
) -> tuple[bool, str]:
    """Apply monitor configuration via Mutter DBus `ApplyMonitorsConfig` (persistent with GNOME revert guard)."""
    if _in_test_runner():
        return (True, "Display changes applied (test guarded).")
    logicals = build_mutter_logical_monitors(monitors, mirrored=mirrored)
    if not logicals:
        return (False, "No active monitor configuration to apply.")
    try:
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        # Signature: (u u a(iiduba(ssa{sv})) a{sv}) ; method=2 persistent (prompts GNOME Keep/Revert)
        params = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})", (int(serial), 2, logicals, {}))
        bus.call_sync(
            "org.gnome.Mutter.DisplayConfig",
            "/org/gnome/Mutter/DisplayConfig",
            "org.gnome.Mutter.DisplayConfig",
            "ApplyMonitorsConfig",
            params,
            None,
            Gio.DBusCallFlags.NONE,
            4000,
            None,
        )
        return (True, "Display configuration applied.")
    except Exception as exc:
        return (False, str(exc))


# ---------------------------------------------------------------------------
# Native GTK 3 Ubuntu-Style Displays Panel
# ---------------------------------------------------------------------------


class UbuntuDisplaysSettingsPanel:
    """Full native Ubuntu-style #4 Displays Settings panel with Night Light sub-page."""

    def __init__(self, *, pin_button: Any | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._destroyed = False
        self._suppress = False
        self._busy_probe = False
        self._dirty = False
        self._snapshot = DisplaysSnapshot()
        self._draft_monitors: list[DisplayMonitor] = []
        self._draft_mirrored = False
        self._selected_connector = ""
        self._monitor_hit_rects: list[tuple[str, float, float, float, float]] = []

        self.widget = Gtk.Stack()
        self.widget.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.widget.set_transition_duration(140)
        self.widget.set_hhomogeneous(False)
        self.widget.set_vhomogeneous(False)
        self.widget.connect("destroy", self._on_destroy)

        # ---- Main Page ("main") ----
        main_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._hdr, _, _ = make_page_header("Displays", "", pin_button=pin_button)
        main_outer.pack_start(self._hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.set_margin_top(6)
        content.set_margin_bottom(28)

        # Inline pending Apply / Revert bar (hidden until user edits a monitor)
        self._apply_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._apply_bar.set_margin_bottom(12)
        self._apply_bar.get_style_context().add_class("gem-adw-status-banner")
        ab_lbl = Gtk.Label(label="Pending display changes", xalign=0)
        ab_lbl.get_style_context().add_class("gem-adw-row-title")
        rev_btn = Gtk.Button(label="Revert")
        rev_btn.set_can_focus(False)
        rev_btn.get_style_context().add_class("gem-adw-pill-btn")
        rev_btn.connect("clicked", lambda *_: self._revert_draft())
        app_btn = Gtk.Button(label="Apply")
        app_btn.set_can_focus(False)
        app_btn.get_style_context().add_class("gem-adw-suggested-btn")
        app_btn.connect("clicked", lambda *_: self._apply_draft())
        self._apply_bar.pack_start(ab_lbl, True, True, 0)
        self._apply_bar.pack_end(app_btn, False, False, 0)
        self._apply_bar.pack_end(rev_btn, False, False, 0)
        self._apply_bar.set_no_show_all(True)
        self._apply_bar.hide()
        content.pack_start(self._apply_bar, False, False, 0)

        # Inline status / error banner
        self._banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._banner.set_margin_bottom(10)
        self._banner.get_style_context().add_class("gem-adw-status-banner")
        self._banner_lbl = Gtk.Label(label="", xalign=0)
        self._banner_lbl.set_line_wrap(True)
        self._banner_dismiss = make_icon_button("window-close-symbolic", tooltip="Dismiss", on_click=self._clear_banner, size=13)
        self._banner.pack_start(self._banner_lbl, True, True, 0)
        self._banner.pack_end(self._banner_dismiss, False, False, 0)
        self._banner.set_no_show_all(True)
        self._banner.hide()
        content.pack_start(self._banner, False, False, 0)

        # Section 1: Display Arrangement Preview Canvas + Multi-Display Bar
        self._arr_hdr = make_section_header("Display Arrangement")
        self._arr_hdr.set_margin_top(2)
        content.pack_start(self._arr_hdr, False, False, 0)

        arr_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        arr_card.get_style_context().add_class("gem-adw-group")
        self._arr_da = Gtk.DrawingArea()
        self._arr_da.set_size_request(-1, 152)
        self._arr_da.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self._arr_da.connect("draw", self._on_draw_arrangement)
        self._arr_da.connect("button-press-event", self._on_arrangement_click)
        arr_card.pack_start(self._arr_da, False, False, 0)

        # Multi-monitor controls bar (shown when >= 2 monitors)
        self._multi_bar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._multi_sep = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self._multi_sep.get_style_context().add_class("gem-adw-sep")
        self._multi_bar.pack_start(self._multi_sep, False, False, 0)

        mode_row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mode_row_box.get_style_context().add_class("gem-adw-row")
        self._join_btn = Gtk.Button(label="Join Displays")
        self._join_btn.set_can_focus(False)
        self._join_btn.connect("clicked", lambda *_: self._set_mirrored(False))
        self._mirror_btn = Gtk.Button(label="Mirror")
        self._mirror_btn.set_can_focus(False)
        self._mirror_btn.connect("clicked", lambda *_: self._set_mirrored(True))
        self._swap_btn = Gtk.Button(label="Swap Left / Right")
        self._swap_btn.set_can_focus(False)
        self._swap_btn.get_style_context().add_class("gem-adw-pill-btn")
        self._swap_btn.connect("clicked", lambda *_: self._swap_monitor_order())
        mode_row_box.pack_start(self._join_btn, False, False, 0)
        mode_row_box.pack_start(self._mirror_btn, False, False, 0)
        mode_row_box.pack_end(self._swap_btn, False, False, 0)
        self._multi_bar.pack_start(mode_row_box, False, False, 0)

        prim_sep = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        prim_sep.get_style_context().add_class("gem-adw-sep")
        self._multi_bar.pack_start(prim_sep, False, False, 0)
        self._primary_combo = Gtk.ComboBoxText()
        self._primary_combo.connect("changed", self._on_primary_changed)
        self._multi_bar.pack_start(
            make_action_row("Primary Display", "Top bar and new windows open here", suffix=self._primary_combo),
            False,
            False,
            0,
        )
        self._multi_bar.set_no_show_all(True)
        self._multi_bar.hide()
        arr_card.pack_start(self._multi_bar, False, False, 0)
        content.pack_start(arr_card, False, False, 0)

        # Section 2: Selected Display Settings
        self._sel_hdr_lbl = Gtk.Label(label="Display Settings", xalign=0)
        self._sel_hdr_lbl.get_style_context().add_class("gem-adw-section-title")
        self._sel_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._sel_hdr_row.set_margin_top(16)
        self._sel_hdr_row.set_margin_bottom(6)
        self._sel_hdr_row.set_margin_start(2)
        self._sel_hdr_row.pack_start(self._sel_hdr_lbl, False, False, 0)
        content.pack_start(self._sel_hdr_row, False, False, 0)

        self._orient_combo = Gtk.ComboBoxText()
        for code, lbl in ORIENTATION_LABELS:
            self._orient_combo.append(str(code), lbl)
        self._orient_combo.connect("changed", self._on_orientation_changed)

        self._res_combo = Gtk.ComboBoxText()
        self._res_combo.connect("changed", self._on_resolution_changed)

        self._hz_combo = Gtk.ComboBoxText()
        self._hz_combo.connect("changed", self._on_refresh_changed)

        self._scale_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        self._frac_row, self._frac_switch = make_switch_row(
            "Fractional Scaling",
            "May increase power usage and enable 125%, 150%, and 175% scales",
            active=False,
            on_toggled=self._on_fractional_toggled,
        )

        self._disp_group = make_boxed_group(
            (
                make_action_row("Orientation", suffix=self._orient_combo),
                make_action_row("Resolution", suffix=self._res_combo),
                make_action_row("Refresh Rate", suffix=self._hz_combo),
                make_action_row("Scale", suffix=self._scale_box),
                self._frac_row,
            )
        )
        content.pack_start(self._disp_group, False, False, 0)

        # Section 3: Night Light navigation card
        self._nl_val_lbl = Gtk.Label(label="Off", xalign=1)
        self._nl_val_lbl.get_style_context().add_class("gem-adw-row-val")
        self._nl_row = make_action_row(
            "Night Light",
            "Makes the screen warmer to help prevent eye strain",
            suffix=self._nl_val_lbl,
            show_chevron=True,
            on_click=self._open_night_light_subpage,
        )
        self._nl_group = make_boxed_group((self._nl_row,))
        self._nl_group.set_margin_top(16)
        content.pack_start(self._nl_group, False, False, 0)

        sw.add(make_clamp_bin(content, max_width=600, margin_h=24))
        main_outer.pack_start(sw, True, True, 0)
        self.widget.add_named(main_outer, "main")

        # ---- Night Light Sub-Page ("night_light") ----
        nl_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        nl_back = make_icon_button(
            "go-previous-symbolic",
            tooltip="Back to Displays",
            on_click=self._back_to_main,
            size=16,
            accessible_name="gem-displays:night-light-back",
        )
        nl_hdr, _, _ = make_page_header("Night Light", "", back_button=nl_back)
        nl_outer.pack_start(nl_hdr, False, False, 0)

        nl_sw = Gtk.ScrolledWindow()
        nl_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        nl_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        nl_content.set_margin_top(8)
        nl_content.set_margin_bottom(28)

        nl_note = Gtk.Label(
            label="Night Light makes the colors of your display warmer. This may help prevent eye strain and sleeplessness.",
            xalign=0,
        )
        nl_note.set_line_wrap(True)
        nl_note.get_style_context().add_class("gem-adw-row-sub")
        nl_content.pack_start(nl_note, False, False, 0)

        self._nl_enable_row, self._nl_enable_switch = make_switch_row(
            "Night Light",
            active=False,
            on_toggled=self._on_nl_enabled_toggled,
        )
        nl_content.pack_start(make_boxed_group((self._nl_enable_row,)), False, False, 0)

        self._nl_sched_combo = Gtk.ComboBoxText()
        self._nl_sched_combo.append("auto", "Sunset to Sunrise")
        self._nl_sched_combo.append("manual", "Manual Schedule")
        self._nl_sched_combo.connect("changed", self._on_nl_schedule_changed)

        times_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._nl_from_spin = Gtk.SpinButton.new_with_range(0, 23, 1)
        self._nl_from_spin.set_value(20)
        self._nl_from_spin.connect("value-changed", self._on_nl_times_changed)
        self._nl_to_spin = Gtk.SpinButton.new_with_range(0, 23, 1)
        self._nl_to_spin.set_value(6)
        self._nl_to_spin.connect("value-changed", self._on_nl_times_changed)
        times_box.pack_start(Gtk.Label(label="From"), False, False, 0)
        times_box.pack_start(self._nl_from_spin, False, False, 0)
        times_box.pack_start(Gtk.Label(label=":00  To"), False, False, 0)
        times_box.pack_start(self._nl_to_spin, False, False, 0)
        times_box.pack_start(Gtk.Label(label=":00"), False, False, 0)
        self._nl_times_row = make_action_row("Times", "24-hour local schedule", suffix=times_box)

        temp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._nl_temp_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1700.0, 4700.0, 100.0)
        self._nl_temp_scale.set_inverted(True)  # Left = Less Warm (4700K), Right = More Warm (1700K)
        self._nl_temp_scale.set_draw_value(False)
        self._nl_temp_scale.set_size_request(220, -1)
        self._nl_temp_scale.connect("value-changed", self._on_nl_temp_changed)
        self._nl_temp_lbl = Gtk.Label(label="3700 K", xalign=1)
        self._nl_temp_lbl.get_style_context().add_class("gem-adw-row-sub")
        temp_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        t_left = Gtk.Label(label="Less Warm", xalign=0)
        t_left.get_style_context().add_class("gem-adw-row-sub")
        t_right = Gtk.Label(label="More Warm", xalign=1)
        t_right.get_style_context().add_class("gem-adw-row-sub")
        temp_hdr.pack_start(t_left, True, True, 0)
        temp_hdr.pack_start(self._nl_temp_lbl, False, False, 0)
        temp_hdr.pack_end(t_right, True, True, 0)
        temp_box.pack_start(self._nl_temp_scale, False, False, 0)
        temp_box.pack_start(temp_hdr, False, False, 0)

        nl_content.pack_start(
            make_boxed_group(
                (
                    make_action_row("Schedule", suffix=self._nl_sched_combo),
                    self._nl_times_row,
                    make_action_row("Color Temperature", suffix=temp_box),
                )
            ),
            False,
            False,
            0,
        )

        nl_sw.add(make_clamp_bin(nl_content, max_width=600, margin_h=24))
        nl_outer.pack_start(nl_sw, True, True, 0)
        self.widget.add_named(nl_outer, "night_light")

        self.widget.set_visible_child_name("main")
        self._render_snapshot(self._snapshot)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _set_banner(self, message: str, *, is_error: bool = False) -> None:
        txt = str(message or "").strip()
        if not txt:
            self._banner.hide()
            return
        self._banner_lbl.set_text(txt)
        sc = self._banner.get_style_context()
        sc.add_class("gem-adw-status-err") if is_error else sc.remove_class("gem-adw-status-err")
        self._banner.set_no_show_all(False)
        self._banner.show_all()

    def _clear_banner(self) -> None:
        self._set_banner("", is_error=False)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = bool(dirty)
        if self._dirty:
            self._apply_bar.set_no_show_all(False)
            self._apply_bar.show_all()
        else:
            self._apply_bar.set_no_show_all(True)
            self._apply_bar.hide()

    def _run_async(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        if _in_test_runner():
            res = fn()
            if not self._destroyed:
                on_done(res)
            return

        def _worker() -> None:
            try:
                res = fn()
            except Exception as exc:
                res = exc

            def _finish() -> bool:
                if not self._destroyed:
                    on_done(res)
                return False

            self._GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True, name="gem-displays-worker").start()

    # ---- Public sync / test injection ----

    def refresh(self) -> None:
        if self._busy_probe:
            return
        self._busy_probe = True

        def _done(res: Any) -> None:
            self._busy_probe = False
            if isinstance(res, DisplaysSnapshot):
                self._snapshot = res
                self._reset_draft_from_snapshot()
                self._render_snapshot(res)
            elif isinstance(res, Exception):
                self._set_banner(f"Display probe error: {res}", is_error=True)

        self._run_async(probe_displays_snapshot, _done)

    def apply_snapshot_for_test(self, snapshot: DisplaysSnapshot) -> None:
        self._snapshot = snapshot
        self._reset_draft_from_snapshot()
        self._render_snapshot(snapshot)

    def _clone_monitor(self, m: DisplayMonitor) -> DisplayMonitor:
        return DisplayMonitor(
            connector=m.connector,
            display_name=m.display_name,
            is_builtin=m.is_builtin,
            is_primary=m.is_primary,
            enabled=m.enabled,
            x=m.x,
            y=m.y,
            scale=m.scale,
            transform=m.transform,
            current_mode_id=m.current_mode_id,
            width=m.width,
            height=m.height,
            refresh_hz=m.refresh_hz,
            modes=list(m.modes),
        )

    def _reset_draft_from_snapshot(self) -> None:
        self._draft_monitors = [self._clone_monitor(m) for m in self._snapshot.monitors]
        self._draft_mirrored = bool(self._snapshot.mirrored)
        if self._draft_monitors and not any(m.connector == self._selected_connector for m in self._draft_monitors):
            prim = next((m for m in self._draft_monitors if m.is_primary), self._draft_monitors[0])
            self._selected_connector = prim.connector
        self._set_dirty(False)

    def _selected_monitor(self) -> DisplayMonitor | None:
        for m in self._draft_monitors:
            if m.connector == self._selected_connector:
                return m
        return self._draft_monitors[0] if self._draft_monitors else None

    # ---- Rendering ----

    def _render_snapshot(self, snap: DisplaysSnapshot) -> None:
        self._suppress = True
        try:
            # Multi-monitor controls visibility
            has_multi = len(self._draft_monitors) > 1
            if has_multi:
                self._multi_bar.set_no_show_all(False)
                self._multi_bar.show_all()
                self._sync_multi_buttons()
                self._primary_combo.remove_all()
                for idx, m in enumerate(self._draft_monitors):
                    self._primary_combo.append(m.connector, f"{idx + 1}. {m.display_name}")
                    if m.is_primary:
                        self._primary_combo.set_active_id(m.connector)
            else:
                self._multi_bar.set_no_show_all(True)
                self._multi_bar.hide()

            self._frac_switch.set_active(bool(snap.fractional_scaling))
            self._render_selected_monitor_controls()
            self._render_night_light_controls(snap.night_light)
        finally:
            self._suppress = False
        self._arr_da.queue_draw()

    def _sync_multi_buttons(self) -> None:
        for btn, active in ((self._join_btn, not self._draft_mirrored), (self._mirror_btn, self._draft_mirrored)):
            sc = btn.get_style_context()
            if active:
                sc.add_class("gem-adw-suggested-btn")
                sc.remove_class("gem-adw-pill-btn")
            else:
                sc.remove_class("gem-adw-suggested-btn")
                sc.add_class("gem-adw-pill-btn")
        self._swap_btn.set_sensitive(not self._draft_mirrored)

    def _render_selected_monitor_controls(self) -> None:
        Gtk = self._Gtk
        mon = self._selected_monitor()
        if mon is None:
            self._sel_hdr_lbl.set_text("No Displays Detected")
            self._disp_group.set_sensitive(False)
            return
        self._disp_group.set_sensitive(True)
        idx = next((i + 1 for i, m in enumerate(self._draft_monitors) if m.connector == mon.connector), 1)
        prim_tag = " (Primary)" if mon.is_primary and len(self._draft_monitors) > 1 else ""
        self._sel_hdr_lbl.set_text(f"{idx}. {mon.display_name}{prim_tag}")

        self._orient_combo.set_active_id(str(mon.transform if mon.transform in ORIENTATION_BY_CODE else 0))

        self._res_combo.remove_all()
        res_list = unique_resolutions(mon.modes)
        if not res_list:
            res_list = [(mon.width, mon.height)]
        for rw, rh in res_list:
            self._res_combo.append(f"{rw}x{rh}", format_resolution_label(rw, rh))
        self._res_combo.set_active_id(f"{mon.width}x{mon.height}")

        self._populate_refresh_combo(mon)

        # Scale segmented buttons
        for ch in list(self._scale_box.get_children()):
            self._scale_box.remove(ch)
        steps = supported_scale_steps(mon, fractional=self._snapshot.fractional_scaling)
        for sc_val in steps:
            sb = Gtk.Button(label=format_scale_label(sc_val))
            sb.set_can_focus(False)
            is_cur = abs(sc_val - mon.scale) < 0.03
            sb.get_style_context().add_class("gem-adw-suggested-btn" if is_cur else "gem-adw-pill-btn")
            sb.connect("clicked", lambda _w, v=sc_val: self._on_scale_clicked(v))
            self._scale_box.pack_start(sb, False, False, 0)
        self._scale_box.show_all()

    def _populate_refresh_combo(self, mon: DisplayMonitor) -> None:
        self._hz_combo.remove_all()
        modes = refresh_modes_for_resolution(mon.modes, mon.width, mon.height)
        if not modes:
            self._hz_combo.append(mon.current_mode_id or f"{mon.width}x{mon.height}@{mon.refresh_hz:.3f}", format_refresh_label(mon.refresh_hz))
            self._hz_combo.set_active(0)
            return
        matched_id = ""
        for dm in modes:
            self._hz_combo.append(dm.mode_id, format_refresh_label(dm.refresh_hz))
            if dm.mode_id == mon.current_mode_id or (not matched_id and abs(dm.refresh_hz - mon.refresh_hz) < 0.05):
                matched_id = dm.mode_id
        if matched_id:
            self._hz_combo.set_active_id(matched_id)
        else:
            self._hz_combo.set_active(0)

    def _render_night_light_controls(self, nl: NightLightConfig) -> None:
        self._nl_val_lbl.set_text("On" if nl.enabled else "Off")
        self._nl_enable_switch.set_active(bool(nl.enabled))
        self._nl_sched_combo.set_active_id("auto" if nl.schedule_automatic else "manual")
        self._nl_from_spin.set_value(int(round(nl.schedule_from)))
        self._nl_to_spin.set_value(int(round(nl.schedule_to)))
        self._nl_times_row.set_visible(not nl.schedule_automatic)
        self._nl_temp_scale.set_value(float(max(1700, min(4700, nl.temperature))))
        self._nl_temp_lbl.set_text(f"{int(nl.temperature)} K")

    # ---- Cairo Monitor Arrangement Map ----

    def _on_draw_arrangement(self, da: Any, cr: Any) -> bool:
        import math as _m

        alloc = da.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        self._monitor_hit_rects = []

        # Subtle inset preview well clipped cleanly to card top corners
        r_top = 11.0
        cr.new_sub_path()
        cr.arc(r_top, r_top, r_top, _m.pi, _m.pi * 1.5)
        cr.arc(w - r_top, r_top, r_top, -_m.pi * 0.5, 0.0)
        cr.line_to(w, h)
        cr.line_to(0.0, h)
        cr.close_path()
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.16)
        cr.fill()

        mons = [m for m in self._draft_monitors if m.enabled]
        if not mons:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.55)
            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(12.5)
            ext = cr.text_extents("No connected monitors detected")
            cr.move_to((w - ext.width) * 0.5, (h + ext.height) * 0.5)
            cr.show_text("No connected monitors detected")
            return False

        # Compute bounding box in logical coordinates
        if self._draft_mirrored:
            lw, lh = logical_dimensions(mons[0])
            boxes = [(mons[0], 0.0, 0.0, float(lw), float(lh))]
        else:
            boxes = []
            for m in mons:
                lw, lh = logical_dimensions(m)
                boxes.append((m, float(m.x), float(m.y), float(lw), float(lh)))

        min_x = min(b[1] for b in boxes)
        min_y = min(b[2] for b in boxes)
        max_x = max(b[1] + b[3] for b in boxes)
        max_y = max(b[2] + b[4] for b in boxes)
        span_w = max(1.0, max_x - min_x)
        span_h = max(1.0, max_y - min_y)

        pad_x, pad_y = 26.0, 22.0
        scale = min((w - 2.0 * pad_x) / span_w, (h - 2.0 * pad_y) / span_h)
        draw_w = span_w * scale
        draw_h = span_h * scale
        ox = (w - draw_w) * 0.5
        oy = (h - draw_h) * 0.5

        def _round_rect(x: float, y: float, rw: float, rh: float, r: float) -> None:
            r = min(r, rw * 0.5, rh * 0.5)
            cr.new_sub_path()
            cr.arc(x + rw - r, y + r, r, -_m.pi * 0.5, 0.0)
            cr.arc(x + rw - r, y + rh - r, r, 0.0, _m.pi * 0.5)
            cr.arc(x + r, y + rh - r, r, _m.pi * 0.5, _m.pi)
            cr.arc(x + r, y + r, r, _m.pi, _m.pi * 1.5)
            cr.close_path()

        for idx, (m, bx, by, bw, bh) in enumerate(boxes):
            rx = ox + (bx - min_x) * scale + 3.0
            ry = oy + (by - min_y) * scale + 2.0
            rw = max(60.0, bw * scale - 6.0)
            rh = max(44.0, bh * scale - 4.0)
            self._monitor_hit_rects.append((m.connector, rx, ry, rw, rh))

            is_sel = m.connector == self._selected_connector
            _round_rect(rx, ry, rw, rh, 8.0)
            if is_sel:
                cr.set_source_rgba(0.26, 0.27, 0.30, 0.96)
            else:
                cr.set_source_rgba(0.20, 0.20, 0.22, 0.92)
            cr.fill_preserve()

            if is_sel:
                cr.set_source_rgb(0.882, 0.114, 0.282)  # #E11D48 active Ubuntu/GEM crimson-pink
                cr.set_line_width(2.2)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.24)
                cr.set_line_width(1.1)
            cr.stroke()

            # Primary top-bar strip inside primary monitor (exact Ubuntu cue!)
            if m.is_primary:
                cr.set_source_rgba(0.05, 0.05, 0.07, 0.85)
                cr.rectangle(rx + 2.0, ry + 2.0, rw - 4.0, 10.0)
                cr.fill()

            # Number badge circle
            cx = rx + rw * 0.5
            cy = ry + rh * 0.44
            cr.arc(cx, cy, 13.0, 0.0, 2.0 * _m.pi)
            if is_sel:
                cr.set_source_rgb(0.882, 0.114, 0.282)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
            cr.fill()

            cr.set_source_rgb(1.0, 1.0, 1.0)
            cr.select_font_face("Sans", 0, 1)
            cr.set_font_size(12.0)
            num_txt = "1+2" if self._draft_mirrored else str(idx + 1)
            ext = cr.text_extents(num_txt)
            cr.move_to(cx - ext.width * 0.5 - ext.x_bearing, cy + ext.height * 0.5)
            cr.show_text(num_txt)

            # Monitor name + resolution subtitle
            cr.select_font_face("Sans", 0, 0)
            cr.set_font_size(10.5)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.90 if is_sel else 0.72)
            short_name = "Mirrored Displays" if self._draft_mirrored else m.display_name
            if len(short_name) > 22:
                short_name = short_name[:20] + "..."
            ext2 = cr.text_extents(short_name)
            cr.move_to(cx - ext2.width * 0.5, ry + rh - 20.0)
            cr.show_text(short_name)

            cr.set_font_size(9.5)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.55)
            sub_txt = f"{m.width}x{m.height} · {int(round(m.refresh_hz))} Hz"
            ext3 = cr.text_extents(sub_txt)
            cr.move_to(cx - ext3.width * 0.5, ry + rh - 7.0)
            cr.show_text(sub_txt)
        return False

    def _on_arrangement_click(self, _da: Any, ev: Any) -> bool:
        ex, ey = float(ev.x), float(ev.y)
        for conn, rx, ry, rw, rh in self._monitor_hit_rects:
            if rx <= ex <= (rx + rw) and ry <= ey <= (ry + rh):
                if conn != self._selected_connector:
                    self._selected_connector = conn
                    self._suppress = True
                    try:
                        self._render_selected_monitor_controls()
                    finally:
                        self._suppress = False
                    self._arr_da.queue_draw()
                return True
        return False

    # ---- Draft Edit Handlers ----

    def _set_mirrored(self, mirrored: bool) -> None:
        if self._draft_mirrored == mirrored:
            return
        self._draft_mirrored = bool(mirrored)
        self._sync_multi_buttons()
        self._set_dirty(True)
        self._arr_da.queue_draw()

    def _swap_monitor_order(self) -> None:
        if len(self._draft_monitors) < 2:
            return
        self._draft_monitors.reverse()
        relayout_horizontal_contiguous(self._draft_monitors)
        self._set_dirty(True)
        self._suppress = True
        try:
            self._render_selected_monitor_controls()
        finally:
            self._suppress = False
        self._arr_da.queue_draw()

    def _on_primary_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        cid = combo.get_active_id()
        if not cid:
            return
        for m in self._draft_monitors:
            m.is_primary = (m.connector == cid)
        self._set_dirty(True)
        self._suppress = True
        try:
            self._render_selected_monitor_controls()
        finally:
            self._suppress = False
        self._arr_da.queue_draw()

    def _on_orientation_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        mon = self._selected_monitor()
        cid = combo.get_active_id()
        if mon is None or cid is None:
            return
        mon.transform = int(cid)
        relayout_horizontal_contiguous(self._draft_monitors)
        self._set_dirty(True)
        self._arr_da.queue_draw()

    def _on_resolution_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        mon = self._selected_monitor()
        cid = combo.get_active_id()
        if mon is None or not cid or "x" not in cid:
            return
        rw, rh = (int(p) for p in cid.split("x", 1))
        modes = refresh_modes_for_resolution(mon.modes, rw, rh)
        mon.width = rw
        mon.height = rh
        if modes:
            mon.current_mode_id = modes[0].mode_id
            mon.refresh_hz = modes[0].refresh_hz
        relayout_horizontal_contiguous(self._draft_monitors)
        self._suppress = True
        try:
            self._populate_refresh_combo(mon)
        finally:
            self._suppress = False
        self._set_dirty(True)
        self._arr_da.queue_draw()

    def _on_refresh_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        mon = self._selected_monitor()
        mid = combo.get_active_id()
        if mon is None or not mid:
            return
        mon.current_mode_id = mid
        for dm in mon.modes:
            if dm.mode_id == mid:
                mon.refresh_hz = dm.refresh_hz
                break
        self._set_dirty(True)
        self._arr_da.queue_draw()

    def _on_scale_clicked(self, scale_val: float) -> None:
        mon = self._selected_monitor()
        if mon is None:
            return
        mon.scale = float(scale_val)
        relayout_horizontal_contiguous(self._draft_monitors)
        self._suppress = True
        try:
            self._render_selected_monitor_controls()
        finally:
            self._suppress = False
        self._set_dirty(True)
        self._arr_da.queue_draw()

    def _on_fractional_toggled(self, active: bool) -> None:
        if self._suppress:
            return
        self._snapshot.fractional_scaling = bool(active)
        self._suppress = True
        try:
            self._render_selected_monitor_controls()
        finally:
            self._suppress = False

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if not ok:
                self._set_banner(msg, is_error=True)
            else:
                self._clear_banner()
                self.refresh()

        self._run_async(lambda: set_fractional_scaling(active), _done)

    def _revert_draft(self) -> None:
        self._reset_draft_from_snapshot()
        self._render_snapshot(self._snapshot)
        self._clear_banner()

    def _apply_draft(self) -> None:
        self._set_banner("Applying display configuration...")
        mons_copy = [self._clone_monitor(m) for m in self._draft_monitors]
        mir = bool(self._draft_mirrored)
        ser = int(self._snapshot.serial)

        def _done(res: Any) -> None:
            ok, msg = res if isinstance(res, tuple) else (False, str(res))
            if ok:
                self._set_dirty(False)
                self._clear_banner()
                self.refresh()
            else:
                self._set_banner(f"Could not apply display settings: {msg}", is_error=True)

        self._run_async(lambda: apply_displays_config(ser, mons_copy, mirrored=mir), _done)

    # ---- Night Light Sub-Page Handlers ----

    def _open_night_light_subpage(self) -> None:
        self.widget.set_visible_child_name("night_light")

    def _back_to_main(self) -> None:
        self.widget.set_visible_child_name("main")

    def _on_nl_enabled_toggled(self, active: bool) -> None:
        if self._suppress:
            return
        self._snapshot.night_light.enabled = bool(active)
        self._nl_val_lbl.set_text("On" if active else "Off")
        self._run_async(
            lambda: apply_night_light_setting("night-light-enabled", "true" if active else "false"),
            lambda _r: None,
        )

    def _on_nl_schedule_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        is_auto = combo.get_active_id() == "auto"
        self._snapshot.night_light.schedule_automatic = is_auto
        self._nl_times_row.set_visible(not is_auto)
        self._run_async(
            lambda: apply_night_light_setting("night-light-schedule-automatic", "true" if is_auto else "false"),
            lambda _r: None,
        )

    def _on_nl_times_changed(self, *_args: Any) -> None:
        if self._suppress:
            return
        fh = float(int(self._nl_from_spin.get_value()))
        th = float(int(self._nl_to_spin.get_value()))
        self._snapshot.night_light.schedule_from = fh
        self._snapshot.night_light.schedule_to = th

        def _write() -> None:
            apply_night_light_setting("night-light-schedule-from", f"{fh:.1f}")
            apply_night_light_setting("night-light-schedule-to", f"{th:.1f}")

        self._run_async(_write, lambda _r: None)

    def _on_nl_temp_changed(self, scale: Any) -> None:
        if self._suppress:
            return
        kelvin = int(round(float(scale.get_value())))
        self._snapshot.night_light.temperature = kelvin
        self._nl_temp_lbl.set_text(f"{kelvin} K")
        self._run_async(
            lambda: apply_night_light_setting("night-light-temperature", str(kelvin)),
            lambda _r: None,
        )
