"""Native GEM Clock & Calendar Desktop Apps (GTK3 + Cairo + GLib).

Provides:
  1. GemClockAppView:
     - World Clocks (live digital + Cairo analog dial + Local, UTC, New York, London, Geneva, Tokyo)
     - Alarms (local JSON persistence at ~/.local/share/caustic/alarms.json)
     - Stopwatch (centisecond timer + lap recorder)
     - Countdown Timer (presets + custom minutes/seconds + live progress bar)
  2. GemCalendarAppView:
     - Interactive monthly Gtk.Calendar grid with event day markers
     - Persistent local event store (~/.local/share/caustic/calendar_events.json)
     - Quick create / delete / upcoming agenda list
"""
from __future__ import annotations

from datetime import date, datetime
import ctypes
import ctypes.util
import errno
import json
import locale
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
from typing import Any, Callable
from zoneinfo import ZoneInfo

CLOCK_CALENDAR_CSS = """
.gem-clock-hero {
    font-size: 36px;
    font-weight: 700;
    letter-spacing: 0.03em;
}
.gem-clock-date {
    font-size: 13px;
    opacity: 0.78;
}
.gem-clock-card {
    padding: 12px 14px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.035);
}
.gem-cal-day-title {
    font-size: 16px;
    font-weight: 700;
}
.gem-cal-event-row {
    padding: 8px 12px;
    border-radius: 9px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-left: 3px solid #60A5FA;
    background: alpha(@theme_fg_color, 0.035);
}
.gem-topbar-clock-btn {
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.11);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 600;
    min-height: 22px;
}
.gem-topbar-clock-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(#60A5FA, 0.45);
}
"""

ALARMS_STORE_PATH = Path.home() / ".local" / "share" / "caustic" / "alarms.json"
CALENDAR_STORE_PATH = Path.home() / ".local" / "share" / "caustic" / "calendar_events.json"

WORLD_CLOCK_CITIES: tuple[tuple[str, str], ...] = (
    ("UTC (Coordinated)", "UTC"),
    ("New York", "America/New_York"),
    ("Chicago", "America/Chicago"),
    ("London", "Europe/London"),
    ("Geneva (CERN)", "Europe/Zurich"),
    ("Tokyo", "Asia/Tokyo"),
)

_WORLD_ZONES: dict[str, ZoneInfo] = {}
for _city_lbl, _tz_key in WORLD_CLOCK_CITIES:
    try:
        _WORLD_ZONES[_tz_key] = ZoneInfo(_tz_key)
    except Exception:
        pass


_ALARM_HHMM_RE = re.compile(r"^(\d{1,2}):(\d{2})$")

# ---------------------------------------------------------------------------
# Live Host OS Time & Timezone Synchronization Engine
# (Kerrisk TLPI Ch. 10/19/23 & Love LSP Ch. 11: explicit tzset() on /etc/localtime
#  change + CLOCK_REALTIME + optional timerfd TFD_TIMER_CANCEL_ON_SET jump guard)
# ---------------------------------------------------------------------------

_CLOCK_FORMATS: frozenset[str] = frozenset({"auto", "24h", "12h"})
_LAST_TZ_FINGERPRINT: tuple[str, int, str] | None = None
_CACHED_SYS_CLOCK_FMT: tuple[float, str] = (0.0, "24h")


def _localtime_fingerprint() -> tuple[str, int, str]:
    """Return (tz_env, /etc/localtime mtime_ns, readlink target) for cheap change detection."""
    tz_env = str(os.environ.get("TZ") or "")
    target = ""
    mtime_ns = 0
    lt_path = Path("/etc/localtime")
    try:
        st = os.lstat(lt_path)
        mtime_ns = int(getattr(st, "st_mtime_ns", 0))
        if os.path.islink(lt_path):
            target = os.readlink(lt_path)
    except Exception:
        pass
    return (tz_env, mtime_ns, target)


def sync_process_timezone(*, force: bool = False) -> str:
    """Ensure glibc/Python localtime matches the host's live timezone (calls time.tzset() on change)."""
    global _LAST_TZ_FINGERPRINT
    fp = _localtime_fingerprint()
    if force or fp != _LAST_TZ_FINGERPRINT:
        _LAST_TZ_FINGERPRINT = fp
        if hasattr(time, "tzset"):
            try:
                time.tzset()
            except Exception:
                pass
    try:
        return datetime.now().astimezone().tzname() or "LOCAL"
    except Exception:
        return "LOCAL"


def detect_system_clock_format(*, force_refresh: bool = False) -> str:
    """Detect whether the user's host desktop clock uses '12h' or '24h' format."""
    global _CACHED_SYS_CLOCK_FMT
    now_mono = time.monotonic()
    if not force_refresh and (now_mono - _CACHED_SYS_CLOCK_FMT[0]) < 15.0:
        return _CACHED_SYS_CLOCK_FMT[1]

    fmt = ""
    gsettings_exe = shutil.which("gsettings")
    if gsettings_exe and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            cp = subprocess.run(
                [gsettings_exe, "get", "org.gnome.desktop.interface", "clock-format"],
                capture_output=True,
                text=True,
                timeout=0.5,
                check=False,
            )
            val = cp.stdout.strip().strip("'\"").lower()
            if val in ("12h", "24h"):
                fmt = val
        except Exception:
            pass

    if not fmt:
        try:
            t_fmt = locale.nl_langinfo(locale.T_FMT) if hasattr(locale, "nl_langinfo") and hasattr(locale, "T_FMT") else ""
            fmt = "12h" if any(tok in t_fmt for tok in ("%I", "%p", "%r")) else "24h"
        except Exception:
            fmt = "24h"

    _CACHED_SYS_CLOCK_FMT = (now_mono, fmt)
    return fmt


def normalize_clock_format(fmt: Any) -> str:
    s = str(fmt or "auto").strip().lower()
    return s if s in _CLOCK_FORMATS else "auto"


def get_live_local_datetime(*, force_tz_sync: bool = False) -> datetime:
    """Read host CLOCK_REALTIME converted to the host's live local timezone."""
    sync_process_timezone(force=force_tz_sync)
    try:
        ts = time.clock_gettime(time.CLOCK_REALTIME)
    except Exception:
        ts = time.time()
    return datetime.fromtimestamp(ts).astimezone()


def format_topbar_clock(
    now: datetime | None = None,
    *,
    clock_format: str = "auto",
    show_seconds: bool = False,
) -> str:
    """Format live host date & time for the Top Bar pill (e.g. 'Wed Dec 30 · 16:49' or 'Wed Dec 30 · 4:49 PM')."""
    dt = now if now is not None else get_live_local_datetime()
    eff = detect_system_clock_format() if normalize_clock_format(clock_format) == "auto" else normalize_clock_format(clock_format)
    date_part = f"{dt.strftime('%a %b')} {dt.day}"
    if eff == "12h":
        hr12 = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        t_part = f"{hr12}:{dt.minute:02d}:{dt.second:02d} {ampm}" if show_seconds else f"{hr12}:{dt.minute:02d} {ampm}"
    else:
        t_part = f"{dt.hour:02d}:{dt.minute:02d}:{dt.second:02d}" if show_seconds else f"{dt.hour:02d}:{dt.minute:02d}"
    return f"{date_part} \u00b7 {t_part}"


class SystemClockJumpWatcher:
    """Linux timerfd(CLOCK_REALTIME, TFD_TIMER_CANCEL_ON_SET) watcher for instant NTP/clock step sync.

    Fires callback immediately when the host OS clock is stepped (NTP, timedatectl, resume from
    suspend) without leaking file descriptors. Fails gracefully to no-op on non-Linux hosts.
    """

    CLOCK_REALTIME = 0
    TFD_NONBLOCK = 0o4000
    TFD_CLOEXEC = 0o2000000
    TFD_TIMER_ABSTIME = 1
    TFD_TIMER_CANCEL_ON_SET = 2

    def __init__(self, on_step: Callable[[], None]) -> None:
        self._on_step = on_step
        self._fd: int = -1
        self._watch_id: int = 0
        self._libc: Any = None
        self._start()

    def _start(self) -> None:
        if not sys.platform.startswith("linux"):
            return
        try:
            from gi.repository import GLib

            libc_name = ctypes.util.find_library("c") or "libc.so.6"
            libc = ctypes.CDLL(libc_name, use_errno=True)
            libc.timerfd_create.argtypes = [ctypes.c_int, ctypes.c_int]
            libc.timerfd_create.restype = ctypes.c_int
            libc.timerfd_settime.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
            libc.timerfd_settime.restype = ctypes.c_int
            fd = int(libc.timerfd_create(self.CLOCK_REALTIME, self.TFD_NONBLOCK | self.TFD_CLOEXEC))
            if fd < 0:
                return
            self._libc = libc
            self._fd = fd
            self._arm()
            self._watch_id = GLib.io_add_watch(
                fd,
                GLib.PRIORITY_DEFAULT,
                GLib.IO_IN | GLib.IO_ERR | GLib.IO_HUP,
                self._on_ready,
            )
        except Exception:
            self.stop()

    def _arm(self) -> None:
        if self._fd < 0 or self._libc is None:
            return
        # Arm far-future absolute REALTIME expiry with TFD_TIMER_CANCEL_ON_SET so only clock steps wake it.
        far_sec = int(time.time()) + 86400 * 365
        spec = struct.pack("llll", 0, 0, far_sec, 0)
        self._libc.timerfd_settime(
            self._fd,
            self.TFD_TIMER_ABSTIME | self.TFD_TIMER_CANCEL_ON_SET,
            ctypes.c_char_p(spec),
            None,
        )

    def _on_ready(self, fd: int, _cond: Any) -> bool:
        if self._fd < 0:
            return False
        stepped = False
        try:
            os.read(fd, 8)
            stepped = True
        except OSError as exc:
            if exc.errno == errno.ECANCELED:
                stepped = True
            elif exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                return True
            else:
                self.stop()
                return False
        if stepped:
            self._arm()
            try:
                self._on_step()
            except Exception:
                pass
        return True

    def stop(self) -> None:
        wid = self._watch_id
        self._watch_id = 0
        if wid:
            try:
                from gi.repository import GLib

                GLib.source_remove(wid)
            except Exception:
                pass
        fd = self._fd
        self._fd = -1
        if fd >= 0:
            try:
                os.close(fd)
            except Exception:
                pass


def _parse_iso_date(raw: str) -> str | None:
    s = str(raw or "").strip()
    try:
        dt = datetime.strptime(s, "%Y-%m-%d")
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return None


def _parse_hhmm(raw: str) -> str | None:
    m = _ALARM_HHMM_RE.fullmatch(str(raw or "").strip())
    if not m:
        return None
    h, mn = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mn <= 59):
        return None
    return f"{h:02d}:{mn:02d}"


def load_calendar_events(store_path: Path | None = None) -> list[dict[str, str]]:
    p = store_path or CALENDAR_STORE_PATH
    try:
        if p.is_file():
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                out: list[dict[str, str]] = []
                for item in raw:
                    if not isinstance(item, dict):
                        continue
                    d = _parse_iso_date(str(item.get("date") or ""))
                    title = str(item.get("title") or "").strip()
                    if d and title:
                        out.append({
                            "date": d,
                            "time": str(item.get("time") or "All day").strip() or "All day",
                            "title": title,
                        })
                return out
    except Exception:
        pass
    return []


def save_calendar_events(events: list[dict[str, str]], store_path: Path | None = None) -> None:
    p = store_path or CALENDAR_STORE_PATH
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(events, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_alarms(store_path: Path | None = None) -> list[dict[str, Any]]:
    p = store_path or ALARMS_STORE_PATH
    try:
        if p.is_file():
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                out: list[dict[str, Any]] = []
                for a in raw:
                    if not isinstance(a, dict):
                        continue
                    hhmm = _parse_hhmm(str(a.get("time") or ""))
                    if hhmm:
                        out.append({
                            "time": hhmm,
                            "label": str(a.get("label") or "Alarm").strip() or "Alarm",
                            "enabled": bool(a.get("enabled", True)),
                        })
                return out
    except Exception:
        pass
    return []


def save_alarms(alarms: list[dict[str, Any]], store_path: Path | None = None) -> None:
    p = store_path or ALARMS_STORE_PATH
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(alarms, indent=2), encoding="utf-8")
    except Exception:
        pass


def format_duration_hms(seconds: float, *, include_centis: bool = False) -> str:
    try:
        sec = float(seconds)
    except Exception:
        sec = 0.0
    if not math.isfinite(sec) or sec < 0.0:
        sec = 0.0
    total_int = int(sec)
    hrs = total_int // 3600
    mins = (total_int % 3600) // 60
    rem = total_int % 60
    if include_centis:
        cs = int((sec - total_int) * 100.0) % 100
        return f"{hrs:02d}:{mins:02d}:{rem:02d}.{cs:02d}"
    return f"{hrs:02d}:{mins:02d}:{rem:02d}"


class GemClockAppView:
    """Native GTK3 Clock application: World Clocks, Alarms, Stopwatch, and Timer."""

    def __init__(self, *, alarms_store: Path | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._alarms_store = alarms_store or ALARMS_STORE_PATH
        self._alarms: list[dict[str, Any]] = load_alarms(self._alarms_store)
        self._last_alarm_fired = ""
        self._last_sec_key: tuple[int, int, int] | None = None
        self._last_min_key: tuple[int, int, int, int, int] | None = None
        self._destroyed = False
        self._timer_id = 0

        # Stopwatch state
        self._sw_running = False
        self._sw_start_mono = 0.0
        self._sw_accum = 0.0
        self._sw_laps: list[str] = []
        self._sw_lap_count = 0

        # Timer state
        self._tm_running = False
        self._tm_total_sec = 300.0
        self._tm_remaining = 300.0
        self._tm_last_tick = 0.0

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)

        # Mode switcher bar
        mode_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mode_bar.set_halign(Gtk.Align.CENTER)
        self._tab_btns: dict[str, Any] = {}
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)

        for key, lbl in (("world", "World Clock"), ("alarms", "Alarms"), ("stopwatch", "Stopwatch"), ("timer", "Timer")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _w, k=key: self.select_tab(k))
            mode_bar.pack_start(b, False, False, 0)
            self._tab_btns[key] = b
        self.widget.pack_start(mode_bar, False, False, 0)

        self.alarm_banner = Gtk.Label(label="", xalign=0.5)
        self.alarm_banner.get_style_context().add_class("gem-os-app-label")
        self.alarm_banner.set_no_show_all(True)
        self.alarm_banner.set_visible(False)
        self.widget.pack_start(self.alarm_banner, False, False, 0)

        self.stack.add_named(self._build_world_page(), "world")
        self.stack.add_named(self._build_alarms_page(), "alarms")
        self.stack.add_named(self._build_stopwatch_page(), "stopwatch")
        self.stack.add_named(self._build_timer_page(), "timer")
        self.widget.pack_start(self.stack, True, True, 0)

        self.select_tab("world")
        self._tick()
        self._timer_id = GLib.timeout_add(250, self._tick)
        self.widget.connect("destroy", self._on_destroy)

    def stop(self) -> None:
        self._destroyed = True
        tid = getattr(self, "_timer_id", 0)
        if tid:
            try:
                self._GLib.source_remove(tid)
            except Exception:
                pass
            self._timer_id = 0

    def _on_destroy(self, *_args: Any) -> None:
        self.stop()

    def select_tab(self, key: str) -> None:
        self.stack.set_visible_child_name(key)
        for k, b in self._tab_btns.items():
            sc = b.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if k == key else sc.remove_class("gem-os-seg-btn-active")
        if key == "world" and hasattr(self, "dial"):
            self.dial.queue_draw()

    def _build_world_page(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)

        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        hero.set_halign(Gtk.Align.CENTER)
        hero.get_style_context().add_class("gem-clock-card")

        self.dial = Gtk.DrawingArea()
        self.dial.set_size_request(118, 118)
        self.dial.connect("draw", self._draw_analog_dial)
        hero.pack_start(self.dial, False, False, 0)

        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        tcol.set_valign(Gtk.Align.CENTER)
        self.hero_time_lbl = Gtk.Label(label="--:--:--", xalign=0)
        self.hero_time_lbl.get_style_context().add_class("gem-clock-hero")
        self.hero_date_lbl = Gtk.Label(label="", xalign=0)
        self.hero_date_lbl.get_style_context().add_class("gem-clock-date")
        tcol.pack_start(self.hero_time_lbl, False, False, 0)
        tcol.pack_start(self.hero_date_lbl, False, False, 0)
        hero.pack_start(tcol, False, False, 0)
        outer.pack_start(hero, False, False, 0)

        grid = Gtk.Grid()
        grid.set_row_spacing(10)
        grid.set_column_spacing(10)
        grid.set_column_homogeneous(True)
        self._city_labels: dict[str, tuple[Any, Any]] = {}
        for idx, (city, tz_name) in enumerate(WORLD_CLOCK_CITIES):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-clock-card")
            cl = Gtk.Label(label=city, xalign=0)
            cl.get_style_context().add_class("gem-os-app-label")
            tl = Gtk.Label(label="--:--", xalign=0)
            tl.get_style_context().add_class("gem-os-settings-title")
            dl = Gtk.Label(label=tz_name, xalign=0)
            dl.get_style_context().add_class("gem-os-settings-sub")
            card.pack_start(cl, False, False, 0)
            card.pack_start(tl, False, False, 0)
            card.pack_start(dl, False, False, 0)
            grid.attach(card, idx % 3, idx // 3, 1, 1)
            self._city_labels[tz_name] = (tl, dl)
        outer.pack_start(grid, False, False, 0)
        sw.add(outer)
        return sw

    def _draw_analog_dial(self, da: Any, cr: Any) -> bool:
        w = max(40.0, float(da.get_allocated_width()))
        h = max(40.0, float(da.get_allocated_height()))
        cx, cy = w * 0.5, h * 0.5
        rad = min(w, h) * 0.45

        cr.set_source_rgba(0.10, 0.12, 0.16, 0.92)
        cr.arc(cx, cy, rad, 0, math.tau)
        cr.fill_preserve()
        cr.set_source_rgba(0.42, 0.58, 0.92, 0.55)
        cr.set_line_width(1.6)
        cr.stroke()

        for i in range(12):
            ang = (i / 12.0) * math.tau - math.pi / 2.0
            r0 = rad * (0.78 if i % 3 == 0 else 0.86)
            r1 = rad * 0.94
            cr.set_source_rgba(0.86, 0.90, 0.96, 0.80 if i % 3 == 0 else 0.42)
            cr.set_line_width(1.8 if i % 3 == 0 else 1.0)
            cr.move_to(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0)
            cr.line_to(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1)
            cr.stroke()

        now = get_live_local_datetime()
        sec_a = (now.second / 60.0) * math.tau - math.pi / 2.0
        min_a = ((now.minute + now.second / 60.0) / 60.0) * math.tau - math.pi / 2.0
        hr_a = (((now.hour % 12) + now.minute / 60.0) / 12.0) * math.tau - math.pi / 2.0

        # Hour hand
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.95)
        cr.set_line_width(3.0)
        cr.move_to(cx, cy)
        cr.line_to(cx + math.cos(hr_a) * rad * 0.52, cy + math.sin(hr_a) * rad * 0.52)
        cr.stroke()
        # Minute hand
        cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
        cr.set_line_width(2.2)
        cr.move_to(cx, cy)
        cr.line_to(cx + math.cos(min_a) * rad * 0.74, cy + math.sin(min_a) * rad * 0.74)
        cr.stroke()
        # Second hand (GEM Pink)
        cr.set_source_rgba(0.93, 0.28, 0.60, 0.95)
        cr.set_line_width(1.2)
        cr.move_to(cx, cy)
        cr.line_to(cx + math.cos(sec_a) * rad * 0.82, cy + math.sin(sec_a) * rad * 0.82)
        cr.stroke()
        cr.arc(cx, cy, 3.0, 0, math.tau)
        cr.fill()
        return False

    def _build_alarms_page(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        add_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.alarm_time_entry = Gtk.Entry()
        self.alarm_time_entry.set_placeholder_text("HH:MM (24h, e.g. 07:30)")
        self.alarm_time_entry.set_width_chars(16)
        self.alarm_lbl_entry = Gtk.Entry()
        self.alarm_lbl_entry.set_placeholder_text("Alarm label (e.g. Morning Standup)")
        self.alarm_lbl_entry.set_hexpand(True)
        add_btn = Gtk.Button(label="+ Add Alarm")
        add_btn.set_can_focus(False)
        add_btn.get_style_context().add_class("gem-os-seg-btn")
        add_btn.connect("clicked", lambda *_: self.add_alarm(self.alarm_time_entry.get_text(), self.alarm_lbl_entry.get_text()))
        add_row.pack_start(self.alarm_time_entry, False, False, 0)
        add_row.pack_start(self.alarm_lbl_entry, True, True, 0)
        add_row.pack_start(add_btn, False, False, 0)
        box.pack_start(add_row, False, False, 0)

        self.alarms_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.pack_start(self.alarms_list_box, True, True, 0)
        self._render_alarms()
        return box

    def add_alarm(self, hhmm: str, label: str = "") -> bool:
        parsed = _parse_hhmm(hhmm)
        if not parsed:
            return False
        self._alarms.append({"time": parsed, "label": label.strip() or "Alarm", "enabled": True})
        save_alarms(self._alarms, self._alarms_store)
        self.alarm_time_entry.set_text("")
        self.alarm_lbl_entry.set_text("")
        self._render_alarms()
        return True

    def _render_alarms(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.alarms_list_box.get_children()):
            self.alarms_list_box.remove(ch)
        if not self._alarms:
            lbl = Gtk.Label(label="No alarms set. Add a 24-hour time above (e.g. 08:00).", xalign=0)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            self.alarms_list_box.pack_start(lbl, False, False, 4)
        for idx, al in enumerate(self._alarms):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.get_style_context().add_class("gem-clock-card")
            tl = Gtk.Label(label=f"{al.get('time', '00:00')}  ·  {al.get('label', 'Alarm')}", xalign=0)
            tl.get_style_context().add_class("gem-os-app-label")
            sw = Gtk.Switch()
            sw.set_active(bool(al.get("enabled", True)))
            sw.connect("notify::active", lambda s, _p, i=idx: self._set_alarm_enabled(i, bool(s.get_active())))
            rm = Gtk.Button(label="Delete")
            rm.set_can_focus(False)
            rm.get_style_context().add_class("gem-os-seg-btn")
            rm.connect("clicked", lambda _b, i=idx: self._delete_alarm(i))
            row.pack_start(tl, True, True, 0)
            row.pack_end(rm, False, False, 0)
            row.pack_end(sw, False, False, 4)
            self.alarms_list_box.pack_start(row, False, False, 0)
        self.alarms_list_box.show_all()

    def _set_alarm_enabled(self, idx: int, val: bool) -> None:
        if 0 <= idx < len(self._alarms):
            self._alarms[idx]["enabled"] = val
            save_alarms(self._alarms, self._alarms_store)

    def _delete_alarm(self, idx: int) -> None:
        if 0 <= idx < len(self._alarms):
            self._alarms.pop(idx)
            save_alarms(self._alarms, self._alarms_store)
            self._render_alarms()

    def _build_stopwatch_page(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.sw_lbl = Gtk.Label(label="00:00:00.00")
        self.sw_lbl.get_style_context().add_class("gem-clock-hero")
        box.pack_start(self.sw_lbl, False, False, 8)

        brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        brow.set_halign(Gtk.Align.CENTER)
        self.sw_toggle_btn = Gtk.Button(label="Start")
        self.sw_toggle_btn.set_can_focus(False)
        self.sw_toggle_btn.get_style_context().add_class("gem-os-seg-btn")
        self.sw_toggle_btn.connect("clicked", lambda *_: self.toggle_stopwatch())
        lap_btn = Gtk.Button(label="Lap")
        lap_btn.set_can_focus(False)
        lap_btn.get_style_context().add_class("gem-os-seg-btn")
        lap_btn.connect("clicked", lambda *_: self.record_lap())
        rst_btn = Gtk.Button(label="Reset")
        rst_btn.set_can_focus(False)
        rst_btn.get_style_context().add_class("gem-os-seg-btn")
        rst_btn.connect("clicked", lambda *_: self.reset_stopwatch())
        brow.pack_start(self.sw_toggle_btn, False, False, 0)
        brow.pack_start(lap_btn, False, False, 0)
        brow.pack_start(rst_btn, False, False, 0)
        box.pack_start(brow, False, False, 0)

        self.sw_laps_lbl = Gtk.Label(label="", xalign=0.5)
        self.sw_laps_lbl.get_style_context().add_class("gem-os-settings-sub")
        box.pack_start(self.sw_laps_lbl, False, False, 4)
        return box

    def toggle_stopwatch(self) -> bool:
        if self._sw_running:
            self._sw_accum += time.monotonic() - self._sw_start_mono
            self._sw_running = False
            self.sw_toggle_btn.set_label("Resume")
        else:
            self._sw_start_mono = time.monotonic()
            self._sw_running = True
            self.sw_toggle_btn.set_label("Pause")
        return self._sw_running

    def record_lap(self) -> str:
        elapsed = self._sw_accum + ((time.monotonic() - self._sw_start_mono) if self._sw_running else 0.0)
        s = format_duration_hms(elapsed, include_centis=True)
        self._sw_lap_count += 1
        self._sw_laps.insert(0, f"Lap {self._sw_lap_count}: {s}")
        if len(self._sw_laps) > 200:
            self._sw_laps = self._sw_laps[:200]
        self.sw_laps_lbl.set_text("\n".join(self._sw_laps[:8]))
        return s

    def reset_stopwatch(self) -> None:
        self._sw_running = False
        self._sw_accum = 0.0
        self._sw_laps.clear()
        self._sw_lap_count = 0
        self.sw_toggle_btn.set_label("Start")
        self.sw_lbl.set_text("00:00:00.00")
        self.sw_laps_lbl.set_text("")

    def _build_timer_page(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.tm_lbl = Gtk.Label(label=format_duration_hms(self._tm_remaining))
        self.tm_lbl.get_style_context().add_class("gem-clock-hero")
        box.pack_start(self.tm_lbl, False, False, 8)

        self.tm_progress = Gtk.ProgressBar()
        self.tm_progress.set_fraction(1.0)
        box.pack_start(self.tm_progress, False, False, 0)

        presets = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        presets.set_halign(Gtk.Align.CENTER)
        for label, secs in (("1 min", 60), ("5 min", 300), ("15 min", 900), ("25 min", 1500)):
            b = Gtk.Button(label=label)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _w, s=secs: self.set_timer_seconds(s))
            presets.pack_start(b, False, False, 0)
        box.pack_start(presets, False, False, 0)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl.set_halign(Gtk.Align.CENTER)
        self.tm_toggle_btn = Gtk.Button(label="Start Timer")
        self.tm_toggle_btn.set_can_focus(False)
        self.tm_toggle_btn.get_style_context().add_class("gem-os-seg-btn")
        self.tm_toggle_btn.connect("clicked", lambda *_: self.toggle_timer())
        rst = Gtk.Button(label="Reset")
        rst.set_can_focus(False)
        rst.get_style_context().add_class("gem-os-seg-btn")
        rst.connect("clicked", lambda *_: self.set_timer_seconds(int(self._tm_total_sec)))
        ctrl.pack_start(self.tm_toggle_btn, False, False, 0)
        ctrl.pack_start(rst, False, False, 0)
        box.pack_start(ctrl, False, False, 0)
        return box

    def set_timer_seconds(self, seconds: int) -> None:
        self._tm_running = False
        self._tm_total_sec = float(max(1, seconds))
        self._tm_remaining = self._tm_total_sec
        self.tm_toggle_btn.set_label("Start Timer")
        self.tm_lbl.set_text(format_duration_hms(self._tm_remaining))
        self.tm_progress.set_fraction(1.0)

    def toggle_timer(self) -> bool:
        if self._tm_running:
            self._tm_running = False
            self.tm_toggle_btn.set_label("Resume Timer")
        else:
            if self._tm_remaining <= 0:
                self._tm_remaining = self._tm_total_sec
            self._tm_last_tick = time.monotonic()
            self._tm_running = True
            self.tm_toggle_btn.set_label("Pause Timer")
        return self._tm_running

    def _tick(self) -> bool:
        if getattr(self, "_destroyed", False):
            self._timer_id = 0
            return False
        now = get_live_local_datetime()
        sec_key = (now.hour, now.minute, now.second)
        min_key = (now.year, now.month, now.day, now.hour, now.minute)

        if sec_key != self._last_sec_key:
            self._last_sec_key = sec_key
            self.hero_time_lbl.set_text(now.strftime("%H:%M:%S"))
            if self.stack.get_visible_child_name() == "world":
                self.dial.queue_draw()

        if min_key != self._last_min_key:
            self._last_min_key = min_key
            tz_abbr = now.tzname() or ""
            date_txt = now.strftime("%A, %B %d, %Y")
            self.hero_date_lbl.set_text(f"{date_txt}  \u00b7  {tz_abbr}" if tz_abbr else date_txt)
            for tz_name, (tl, dl) in self._city_labels.items():
                try:
                    zi = _WORLD_ZONES.get(tz_name) or ZoneInfo(tz_name)
                    zt = datetime.now(zi)
                    tl.set_text(zt.strftime("%H:%M"))
                    dl.set_text(zt.strftime("%a %b %d · %Z"))
                except Exception:
                    pass

            # Alarm check once per minute
            hm = now.strftime("%H:%M")
            if hm != self._last_alarm_fired:
                for al in self._alarms:
                    if al.get("enabled", True) and al.get("time") == hm:
                        self._last_alarm_fired = hm
                        self.alarm_banner.set_text(f"Alarm triggered: {hm} · {al.get('label', 'Alarm')}")
                        self.alarm_banner.set_visible(True)
                        break

        if self._sw_running:
            elapsed = self._sw_accum + (time.monotonic() - self._sw_start_mono)
            self.sw_lbl.set_text(format_duration_hms(elapsed, include_centis=True))

        if self._tm_running:
            mono = time.monotonic()
            dt = max(0.0, mono - self._tm_last_tick)
            self._tm_last_tick = mono
            self._tm_remaining = max(0.0, self._tm_remaining - dt)
            self.tm_lbl.set_text(format_duration_hms(self._tm_remaining))
            self.tm_progress.set_fraction(self._tm_remaining / max(1.0, self._tm_total_sec))
            if self._tm_remaining <= 0.0:
                self._tm_running = False
                self.tm_toggle_btn.set_label("Start Timer")
                self.alarm_banner.set_text("Countdown Timer completed.")
                self.alarm_banner.set_visible(True)
        return True

    def refresh(self) -> None:
        self._last_sec_key = None
        self._last_min_key = None
        self._tick()


class GemCalendarAppView:
    """Native GTK3 Calendar with interactive month grid and local JSON event store."""

    def __init__(self, *, events_store: Path | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self._events_store = events_store or CALENDAR_STORE_PATH
        self._events: list[dict[str, str]] = load_calendar_events(self._events_store)

        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.widget.set_border_width(16)

        # Left column: Gtk.Calendar + Today button
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        left.set_size_request(290, -1)
        self.cal = Gtk.Calendar()
        self.cal.connect("day-selected", lambda *_: self._refresh_day_agenda())
        self.cal.connect("month-changed", lambda *_: self._mark_calendar_days())
        left.pack_start(self.cal, False, False, 0)

        today_btn = Gtk.Button(label="Jump to Today")
        today_btn.set_can_focus(False)
        today_btn.get_style_context().add_class("gem-os-seg-btn")
        today_btn.connect("clicked", lambda *_: self.jump_to_today())
        left.pack_start(today_btn, False, False, 0)

        self.summary_lbl = Gtk.Label(label="", xalign=0)
        self.summary_lbl.set_line_wrap(True)
        self.summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        left.pack_start(self.summary_lbl, False, False, 4)
        self.widget.pack_start(left, False, False, 0)

        # Right column: Selected Date Agenda + Event Composer
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.day_title_lbl = Gtk.Label(label="", xalign=0)
        self.day_title_lbl.get_style_context().add_class("gem-cal-day-title")
        right.pack_start(self.day_title_lbl, False, False, 0)

        add_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ev_time_entry = Gtk.Entry()
        self.ev_time_entry.set_placeholder_text("09:00")
        self.ev_time_entry.set_width_chars(8)
        self.ev_title_entry = Gtk.Entry()
        self.ev_title_entry.set_placeholder_text("Add event or milestone for this date...")
        self.ev_title_entry.set_hexpand(True)
        self.ev_title_entry.connect("activate", lambda *_: self.add_event_from_inputs())
        add_btn = Gtk.Button(label="+ Add Event")
        add_btn.set_can_focus(False)
        add_btn.get_style_context().add_class("gem-os-seg-btn")
        add_btn.connect("clicked", lambda *_: self.add_event_from_inputs())
        add_row.pack_start(self.ev_time_entry, False, False, 0)
        add_row.pack_start(self.ev_title_entry, True, True, 0)
        add_row.pack_start(add_btn, False, False, 0)
        right.pack_start(add_row, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.agenda_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.agenda_box)
        right.pack_start(sw, True, True, 0)

        self.widget.pack_start(right, True, True, 0)
        self.jump_to_today()

    def selected_iso_date(self) -> str:
        yr, mo, dy = self.cal.get_date()
        return f"{int(yr):04d}-{int(mo) + 1:02d}-{int(dy):02d}"

    def jump_to_today(self) -> None:
        td = date.today()
        self.cal.select_month(td.month - 1, td.year)
        self.cal.select_day(td.day)
        self._mark_calendar_days()
        self._refresh_day_agenda()

    def add_event(self, iso_date: str, title: str, time_str: str = "") -> bool:
        d = _parse_iso_date(iso_date)
        t = str(title or "").strip()
        if not d or not t:
            return False
        self._events.append({"date": d, "time": str(time_str or "").strip() or "All day", "title": t})
        self._events.sort(key=lambda e: (e.get("date", ""), e.get("time", "")))
        save_calendar_events(self._events, self._events_store)
        self._mark_calendar_days()
        self._refresh_day_agenda()
        return True

    def add_event_from_inputs(self) -> bool:
        ok = self.add_event(self.selected_iso_date(), self.ev_title_entry.get_text(), self.ev_time_entry.get_text())
        if ok:
            self.ev_title_entry.set_text("")
            self.ev_time_entry.set_text("")
        return ok

    def delete_event(self, iso_date: str, title: str, time_str: str) -> None:
        for idx, ev in enumerate(self._events):
            if ev.get("date") == iso_date and ev.get("title") == title and ev.get("time") == time_str:
                self._events.pop(idx)
                break
        save_calendar_events(self._events, self._events_store)
        self._mark_calendar_days()
        self._refresh_day_agenda()

    def _mark_calendar_days(self) -> None:
        self.cal.clear_marks()
        yr, mo, _ = self.cal.get_date()
        prefix = f"{int(yr):04d}-{int(mo) + 1:02d}-"
        for ev in self._events:
            d = str(ev.get("date") or "")
            if d.startswith(prefix):
                try:
                    self.cal.mark_day(int(d.split("-")[2]))
                except Exception:
                    pass

    def _refresh_day_agenda(self) -> None:
        Gtk = self._Gtk
        iso = self.selected_iso_date()
        try:
            d_obj = datetime.strptime(iso, "%Y-%m-%d")
            self.day_title_lbl.set_text(d_obj.strftime("%A, %B %d, %Y"))
        except Exception:
            self.day_title_lbl.set_text(iso)

        for ch in list(self.agenda_box.get_children()):
            self.agenda_box.remove(ch)

        day_events = [e for e in self._events if e.get("date") == iso]
        if not day_events:
            elbl = Gtk.Label(label="No events scheduled for this date.", xalign=0)
            elbl.get_style_context().add_class("gem-os-settings-sub")
            self.agenda_box.pack_start(elbl, False, False, 4)
        else:
            for ev in day_events:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.get_style_context().add_class("gem-cal-event-row")
                lbl = Gtk.Label(label=f"{ev.get('time', 'All day')}  ·  {ev.get('title', '')}", xalign=0)
                lbl.set_line_wrap(True)
                lbl.get_style_context().add_class("gem-os-app-label")
                del_btn = Gtk.Button(label="Remove")
                del_btn.set_can_focus(False)
                del_btn.get_style_context().add_class("gem-os-seg-btn")
                del_btn.connect(
                    "clicked",
                    lambda _b, d=ev["date"], t=ev["title"], tm=ev.get("time", ""): self.delete_event(d, t, tm),
                )
                row.pack_start(lbl, True, True, 0)
                row.pack_end(del_btn, False, False, 0)
                self.agenda_box.pack_start(row, False, False, 0)

        self.summary_lbl.set_text(f"{len(self._events)} total local calendar events saved.")
        self.agenda_box.show_all()

    def refresh(self) -> None:
        self._mark_calendar_days()
        self._refresh_day_agenda()
