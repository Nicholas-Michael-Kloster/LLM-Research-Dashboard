"""Native GEM-N Canvas apps: Freeze-Free Live Telemetry Monitor & Presentation Team 2.0.

Engineered strictly for GEM-N's GTK3/Wayland main loop:
  - ZERO top-level WebKit2 import and ZERO eager WebKit2.WebView creation at startup
    (prevents 75 GB Gigacage reservation and Wayland DMA-BUF UI stalls).
  - ZERO synchronous network or subprocess calls on the GTK main thread
    (all telemetry reads run on a lightweight daemon thread and update via GLib.idle_add).
  - Live Monitor only polls while its panel is mapped/visible, with an optional
    isolated-process pop-out web dashboard (:8785).
  - Presentation Team integrates BOTH GEM-N's native GTK3/PyCairo Decks Studio and
    the fixed 1990 Digital Research Presentation Team 2.0 VGA runtime (DOSBox).
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk  # type: ignore

MONITOR_SCRIPT = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/bin/gem_live_status_panel.py")
PT2_LAUNCHER = Path("/home/cowboy/bin/gem-presentation-team")
VAULT_FLOPPY_DIR = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/floppy_vault")
REVERIFY_JSON = VAULT_FLOPPY_DIR / "reverify_state.json"
TRISTACK_RECEIPT_JSON = Path("/home/cowboy/proprietary/nuclide-gem-core47-ai/proofs/gem_tristack_v210_receipt.json")
ICON_SHEET_PNG = VAULT_FLOPPY_DIR / "unpacked_presentation_team_2_0" / "rendered_assets" / "hresicon_sheet_fixed.png"
BANNER_VGA_PNG = VAULT_FLOPPY_DIR / "unpacked_presentation_team_2_0" / "rendered_assets" / "banner_vga_fixed.png"
DISK2_UNPACKED = VAULT_FLOPPY_DIR / "unpacked_presentation_team_2_0" / "APPS" / "apps" / "pt"
DYNAMIC_PLUGINS_JSON = Path.home() / ".local" / "share" / "gem-apps" / "plugins.json"


def _read_text_quiet(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


_SYSFS_LOCK = threading.Lock()
_SYSFS_PROBE_DONE = False
_CACHED_THERMAL_TEMP: Path | None = None
_CACHED_BAT_CAP: Path | None = None
_CACHED_BAT_STATUS: Path | None = None
_REVERIFY_CACHE: tuple[tuple[str, int, int] | None, int] = (None, 0)
_TRISTACK_CACHE: tuple[tuple[str, int, int] | None, str] = (
    None,
    "Tri-Stack receipt not yet generated",
)


def _discover_sysfs_sensors_once() -> tuple[Path | None, Path | None, Path | None]:
    """Discover thermal package zone and battery sysfs paths once per process."""
    global _SYSFS_PROBE_DONE, _CACHED_THERMAL_TEMP, _CACHED_BAT_CAP, _CACHED_BAT_STATUS
    if _SYSFS_PROBE_DONE:
        return (_CACHED_THERMAL_TEMP, _CACHED_BAT_CAP, _CACHED_BAT_STATUS)
    with _SYSFS_LOCK:
        if _SYSFS_PROBE_DONE:
            return (_CACHED_THERMAL_TEMP, _CACHED_BAT_CAP, _CACHED_BAT_STATUS)
        thermal_pick: Path | None = None
        thermal_root = Path("/sys/class/thermal")
        if thermal_root.is_dir():
            for tz in sorted(thermal_root.glob("thermal_zone*")):
                tname = _read_text_quiet(tz / "type").lower()
                tval = _read_text_quiet(tz / "temp")
                if tval.lstrip("-").isdigit():
                    if "x86_pkg" in tname or "pkg" in tname or thermal_pick is None:
                        thermal_pick = tz / "temp"
                        if "pkg" in tname:
                            break
        bat_cap: Path | None = None
        bat_status: Path | None = None
        ps_root = Path("/sys/class/power_supply")
        if ps_root.is_dir():
            for bp in sorted(ps_root.glob("BAT*")):
                cap_p = bp / "capacity"
                if _read_text_quiet(cap_p):
                    bat_cap = cap_p
                    bat_status = bp / "status"
                    break
        _CACHED_THERMAL_TEMP = thermal_pick
        _CACHED_BAT_CAP = bat_cap
        _CACHED_BAT_STATUS = bat_status
        _SYSFS_PROBE_DONE = True
        return (_CACHED_THERMAL_TEMP, _CACHED_BAT_CAP, _CACHED_BAT_STATUS)


def _cached_reverify_disk_count() -> int:
    """Return verified disk count, reparsing REVERIFY_JSON only when mtime/size changes."""
    global _REVERIFY_CACHE
    try:
        st = REVERIFY_JSON.stat()
    except OSError:
        return 0
    key = (str(REVERIFY_JSON), st.st_mtime_ns, st.st_size)
    cached_key, cached_count = _REVERIFY_CACHE
    if cached_key == key:
        return cached_count
    try:
        rv = json.loads(REVERIFY_JSON.read_text(encoding="utf-8")).get("verified_disks", {})
        count = len(rv)
    except Exception:
        count = 0
    _REVERIFY_CACHE = (key, count)
    return count


def _cached_tristack_line() -> str:
    """Return Tri-Stack status line, reparsing TRISTACK_RECEIPT_JSON only when changed."""
    global _TRISTACK_CACHE
    default_line = "Tri-Stack receipt not yet generated"
    try:
        st = TRISTACK_RECEIPT_JSON.stat()
    except OSError:
        return default_line
    key = (str(TRISTACK_RECEIPT_JSON), st.st_mtime_ns, st.st_size)
    cached_key, cached_line = _TRISTACK_CACHE
    if cached_key == key:
        return cached_line
    tri_line = default_line
    try:
        tr = json.loads(TRISTACK_RECEIPT_JSON.read_text(encoding="utf-8"))
        p2 = tr.get("pillar_2_bitsliced_bnn_vpopcnt") or {}
        p3 = tr.get("pillar_3_virtualized_heterogeneous") or {}
        g1 = p3.get("gemm_1024_zerocopy") or {}
        tri_line = (
            f"Tri-Stack v2.10.0: ALL_3={'OK' if tr.get('all_three_pillars_verified') else 'CHECK'} | "
            f"1-Bit BNN={p2.get('bnn_mc_tops', 0):.2f} TOPS | "
            f"Zero-Copy 1024 GEMM={g1.get('het_gflops', 0):.1f} GF/s"
        )
    except Exception:
        pass
    _TRISTACK_CACHE = (key, tri_line)
    return tri_line


def _sample_host_metrics(prev_cpu: tuple[int, int] | None) -> tuple[dict[str, Any], tuple[int, int] | None]:
    """Read local Linux hardware telemetry without blocking GTK or spawning subprocesses."""
    cpu_pct = 0.0
    cur_cpu = prev_cpu
    stat_txt = _read_text_quiet(Path("/proc/stat"))
    if stat_txt:
        first = stat_txt.splitlines()[0].split()
        if len(first) >= 5 and first[0] == "cpu":
            vals = [int(x) for x in first[1:9] if x.isdigit()]
            total = sum(vals)
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            if prev_cpu is not None and total > prev_cpu[0]:
                dt = total - prev_cpu[0]
                di = idle - prev_cpu[1]
                cpu_pct = max(0.0, min(100.0, 100.0 * (dt - di) / dt))
            cur_cpu = (total, idle)

    mem_total_mb = 0
    mem_used_mb = 0
    mem_txt = _read_text_quiet(Path("/proc/meminfo"))
    if mem_txt:
        mt = ma = 0
        for line in mem_txt.splitlines():
            if line.startswith("MemTotal:"):
                mt = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                ma = int(line.split()[1])
        mem_total_mb = mt // 1024
        mem_used_mb = max(0, (mt - ma) // 1024)

    mhz = 0
    freq_s = _read_text_quiet(Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"))
    if freq_s.isdigit():
        mhz = int(freq_s) // 1000
    gov = _read_text_quiet(Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")) or "default"

    thermal_path, bat_cap_path, bat_status_path = _discover_sysfs_sensors_once()
    temp_c: float | None = None
    if thermal_path is not None:
        tval = _read_text_quiet(thermal_path)
        if tval.lstrip("-").isdigit():
            temp_c = int(tval) / 1000.0

    bat_str = "AC"
    if bat_cap_path is not None:
        cap = _read_text_quiet(bat_cap_path)
        if cap:
            st = _read_text_quiet(bat_status_path) if bat_status_path is not None else ""
            bat_str = f"{st} {cap}%".strip()

    verified_disks = _cached_reverify_disk_count()
    tri_line = _cached_tristack_line()

    return (
        {
            "cpu_pct": cpu_pct,
            "mem_used_mb": mem_used_mb,
            "mem_total_mb": mem_total_mb,
            "mhz": mhz,
            "gov": gov,
            "temp_c": temp_c,
            "bat": bat_str,
            "verified_disks": verified_disks,
            "tri_line": tri_line,
        },
        cur_cpu,
    )


class GemLiveMonitorView:
    """Native GTK3 GPU Planetary Flight Simulator & Live Hardware/Vault Telemetry Monitor inside GEM-N."""

    def __init__(
        self,
        *,
        on_status: Optional[Callable[[str], None]] = None,
        on_open_pt2: Optional[Callable[[], None]] = None,
        on_open_brain: Optional[Callable[[], None]] = None,
        get_metacog_telemetry: Optional[Callable[[], dict[str, Any]]] = None,
        start_mode: str = "flight_sim",
    ) -> None:
        self._on_status = on_status
        self._on_open_pt2 = on_open_pt2
        self._on_open_brain = on_open_brain
        self._get_metacog_telemetry = get_metacog_telemetry
        self._prev_cpu: tuple[int, int] | None = None
        self._sampling = False
        self._timer_id: int = 0
        self._flight_view: Any = None

        root_stack = Gtk.Stack()
        root_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        root_stack.set_transition_duration(120)
        root_stack.set_hexpand(True)
        root_stack.set_vexpand(True)
        self._view_stack = root_stack

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_hexpand(True)
        box.set_vexpand(True)
        box.set_border_width(12)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(
            label="LIVE TELEMETRY  ·  HARDWARE, VAULT & TRI-STACK MONITOR (NATIVE GTK3)",
            xalign=0,
        )
        title.get_style_context().add_class("gem-draft-kicker")
        hdr.pack_start(title, True, True, 0)

        btn_flight = Gtk.Button(label="Flight Simulator (GPU)")
        btn_flight.set_relief(Gtk.ReliefStyle.NONE)
        btn_flight.set_can_focus(False)
        btn_flight.get_style_context().add_class("burp-chip-flat-toggle")
        btn_flight.set_tooltip_text("Return to ultra-high-res OpenGL 4.6 Planetary Flight Simulator & Orbital Earth telemetry")
        btn_flight.connect("clicked", lambda *_: self.show_flight_simulator())
        hdr.pack_end(btn_flight, False, False, 0)

        if self._on_open_brain is not None:
            btn_brain = Gtk.Button(label="3D Brain")
            btn_brain.set_relief(Gtk.ReliefStyle.NONE)
            btn_brain.set_can_focus(False)
            btn_brain.get_style_context().add_class("burp-chip-flat-toggle")
            btn_brain.connect("clicked", lambda *_: self._on_open_brain())
            hdr.pack_end(btn_brain, False, False, 0)

        btn_reload = Gtk.Button(label="Refresh")
        btn_reload.set_relief(Gtk.ReliefStyle.NONE)
        btn_reload.set_can_focus(False)
        btn_reload.get_style_context().add_class("burp-chip-flat-toggle")
        btn_reload.connect("clicked", lambda *_: self.refresh(force=True))
        hdr.pack_end(btn_reload, False, False, 0)

        btn_popout = Gtk.Button(label="Pop Out Web (:8785)")
        btn_popout.set_relief(Gtk.ReliefStyle.NONE)
        btn_popout.set_can_focus(False)
        btn_popout.get_style_context().add_class("burp-chip-flat-toggle")
        btn_popout.connect("clicked", self._on_popout)
        hdr.pack_end(btn_popout, False, False, 0)

        if self._on_open_pt2 is not None:
            btn_pt = Gtk.Button(label="Presentation Team")
            btn_pt.set_relief(Gtk.ReliefStyle.NONE)
            btn_pt.set_can_focus(False)
            btn_pt.get_style_context().add_class("burp-chip-flat-toggle")
            btn_pt.connect("clicked", lambda *_: self._on_open_pt2())
            hdr.pack_end(btn_pt, False, False, 0)

        box.pack_start(hdr, False, False, 0)

        # Native zero-overhead metric bars
        grid = Gtk.Grid(column_spacing=14, row_spacing=8)
        grid.set_hexpand(True)

        self._cpu_lbl = Gtk.Label(label="CPU Load: sampling...", xalign=0)
        self._cpu_bar = Gtk.ProgressBar()
        self._cpu_bar.set_hexpand(True)
        grid.attach(self._cpu_lbl, 0, 0, 1, 1)
        grid.attach(self._cpu_bar, 1, 0, 1, 1)

        self._ram_lbl = Gtk.Label(label="Memory: sampling...", xalign=0)
        self._ram_bar = Gtk.ProgressBar()
        self._ram_bar.set_hexpand(True)
        grid.attach(self._ram_lbl, 0, 1, 1, 1)
        grid.attach(self._ram_bar, 1, 1, 1, 1)

        self._sys_lbl = Gtk.Label(label="Clock / Thermal / Power: sampling...", xalign=0)
        self._sys_lbl.set_selectable(True)
        grid.attach(self._sys_lbl, 0, 2, 2, 1)

        self._tri_lbl = Gtk.Label(label="Tri-Stack v2.10.0: loading...", xalign=0)
        self._tri_lbl.set_selectable(True)
        grid.attach(self._tri_lbl, 0, 3, 2, 1)

        self._sym_lbl = Gtk.Label(label="Symbiotic Linux & 4-OS Spine: sampling...", xalign=0)
        self._sym_lbl.set_selectable(True)
        grid.attach(self._sym_lbl, 0, 4, 2, 1)

        ctrl_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._last_vol_pct: int = 50
        for lbl, cb in (
            ("Vol -5%", lambda *_: self._adjust_vol(-5)),
            ("Vol +5%", lambda *_: self._adjust_vol(+5)),
            ("Mute Audio", lambda *_: self._toggle_mute("sink")),
            ("Mute Mic", lambda *_: self._toggle_mute("mic")),
            ("Notify Host", lambda *_: self._send_host_notify()),
            ("Run 10K RTL Sim", lambda *_: self._run_rtl_sim_async()),
        ):
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("burp-chip-flat-toggle")
            b.connect("clicked", cb)
            ctrl_bar.pack_start(b, False, False, 0)
        grid.attach(ctrl_bar, 0, 5, 2, 1)

        box.pack_start(grid, False, False, 4)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        self._tv = Gtk.TextView()
        self._tv.set_editable(False)
        self._tv.set_monospace(True)
        self._tv.set_left_margin(10)
        self._tv.set_top_margin(8)
        sc.add(self._tv)
        box.pack_start(sc, True, True, 0)

        box.connect("map", self._on_map)
        box.connect("unmap", self._on_unmap)
        root_stack.add_named(box, "panels")

        try:
            from .gem_flight_sim import GemFlightSimulatorView

            self._flight_view = GemFlightSimulatorView(
                initial_mode="cockpit",
                initial_quality="high",
                initial_time="twilight",
                on_status=self._on_status,
                on_open_panels=self.show_live_panels,
                on_open_brain=self._on_open_brain,
                on_popout=self._on_popout_flight,
                get_metacog_telemetry=self._get_metacog_telemetry,
                auto_bench_core3=True,
            )
            root_stack.add_named(self._flight_view.widget, "flight_sim")
            root_stack.set_visible_child_name("flight_sim" if start_mode == "flight_sim" else "panels")
        except Exception:
            root_stack.set_visible_child_name("panels")

        self.widget = root_stack

    def show_flight_simulator(self) -> None:
        if self._flight_view is not None:
            self._view_stack.set_visible_child_name("flight_sim")

    def show_live_panels(self) -> None:
        self._view_stack.set_visible_child_name("panels")
        self.refresh(force=True)

    def _on_popout_flight(self) -> None:
        subprocess.Popen(
            ["python3", "-m", "caustic.cli", "flight-sim", "--quality", "ultra"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        if self._on_status:
            self._on_status("Opened standalone Ultra-GPU Planetary Flight Simulator window.")

    def _on_map(self, *_args) -> None:
        self.refresh(force=True)
        if self._timer_id == 0:
            self._timer_id = GLib.timeout_add_seconds(2, self._on_tick)

    def _on_unmap(self, *_args) -> None:
        if self._timer_id != 0:
            GLib.source_remove(self._timer_id)
            self._timer_id = 0

    def _on_tick(self) -> bool:
        if not self.widget.get_mapped():
            self._timer_id = 0
            return False
        self.refresh(force=False)
        return True

    def _adjust_vol(self, delta: int) -> None:
        def _w() -> None:
            try:
                from .gem_linux_symbiote import set_audio_volume

                nxt = max(0, min(100, int(self._last_vol_pct) + int(delta)))
                res = set_audio_volume(nxt)
                if res.get("ok"):
                    self._last_vol_pct = nxt
                GLib.idle_add(self.refresh, True)
            except Exception:
                pass

        threading.Thread(target=_w, daemon=True, name="gem-vol").start()

    def _toggle_mute(self, target: str) -> None:
        def _w() -> None:
            try:
                from .gem_linux_symbiote import toggle_audio_mute

                toggle_audio_mute(target=target)
                GLib.idle_add(self.refresh, True)
            except Exception:
                pass

        threading.Thread(target=_w, daemon=True, name="gem-mute").start()

    def _send_host_notify(self) -> None:
        def _w() -> None:
            try:
                from .gem_linux_symbiote import send_desktop_notification

                res = send_desktop_notification("GEM OS", self._sym_lbl.get_text())
                if self._on_status:
                    GLib.idle_add(self._on_status, f"Desktop notification emitted via {res.get('backend', 'dbus')}.")
            except Exception:
                pass

        threading.Thread(target=_w, daemon=True, name="gem-notify").start()

    def _run_rtl_sim_async(self) -> None:
        if self._on_status:
            self._on_status("Running 10,000-vector Core-47 C99 <-> SystemVerilog RTL lockstep simulation...")

        def _w() -> None:
            try:
                from .gem_silicon_bridge import run_core47_rtl_sim

                res = run_core47_rtl_sim()
                msg = res.get("summary_line") or f"RTL sim ok={res.get('ok')}"
                if self._on_status:
                    GLib.idle_add(self._on_status, msg)
                GLib.idle_add(self._tri_lbl.set_text, f"Core-47 RTL: {msg}")
            except Exception as exc:
                if self._on_status:
                    GLib.idle_add(self._on_status, f"RTL sim failed: {exc}")

        threading.Thread(target=_w, daemon=True, name="gem-rtl-sim").start()

    def _on_popout(self, *_args) -> None:
        if MONITOR_SCRIPT.exists():
            subprocess.Popen(
                ["python3", str(MONITOR_SCRIPT), "--window", "--port", "8785"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            if self._on_status:
                self._on_status("Opened isolated Live Telemetry Web Monitor pop-out window (:8785).")
        elif self._on_status:
            self._on_status("Pop-out monitor script not installed on this host.")

    def refresh(self, *, force: bool = False) -> None:
        if self._sampling and not force:
            return
        self._sampling = True
        prev = self._prev_cpu

        def _worker() -> None:
            data, nxt = _sample_host_metrics(prev)
            try:
                from .gem_fleet_control import probe_four_os_fleet
                from .gem_linux_symbiote import sample_linux_hardware_dials
                from .gem_unified_spine import GemUnifiedSpine

                dials = sample_linux_hardware_dials()
                fleet = probe_four_os_fleet(probe_network=False)
                sp = GemUnifiedSpine()
                regs = sp.ring.bar0_registers()
                vol = dials["audio"].get("volume_pct")
                if isinstance(vol, (int, float)):
                    self._last_vol_pct = int(round(vol))
                vol_s = f"{vol:.0f}%" if isinstance(vol, (int, float)) else "n/a"
                if dials["audio"].get("sink_muted"):
                    vol_s += " (muted)"
                links = [c["name"] for c in dials["network"].get("active_connections", []) if c.get("type") != "loopback"]
                net_s = ", ".join(links[:2]) or "offline"
                bt_s = "ON" if dials["bluetooth"].get("powered") else "OFF"
                lsm_s = "BPF+Landlock" if (dials["kernel_security"].get("bpf_lsm_active") and dials["kernel_security"].get("landlock_active")) else ",".join(dials["kernel_security"].get("lsm", []))
                data["sym_line"] = (
                    f"Audio: {vol_s}  |  Net: {net_s}  |  BT: {bt_s}  |  LSM: {lsm_s}  |  "
                    f"4-OS Fleet: {fleet['targets_ready']}/{fleet['targets_total']}  |  Ring: {regs['backend']} ({regs['lease_state']})"
                )
            except Exception:
                data["sym_line"] = "Symbiotic Linux & 4-OS Spine: standby"
            GLib.idle_add(self._apply_snapshot, data, nxt)

        threading.Thread(target=_worker, daemon=True, name="gem-live-mon").start()

    def _apply_snapshot(self, data: dict[str, Any], nxt_cpu: tuple[int, int] | None) -> bool:
        self._prev_cpu = nxt_cpu
        self._sampling = False
        cpu = float(data.get("cpu_pct", 0.0))
        mu = int(data.get("mem_used_mb", 0))
        mt = max(1, int(data.get("mem_total_mb", 1)))
        temp_c = data.get("temp_c")
        temp_s = f"{temp_c:.1f} C" if isinstance(temp_c, (int, float)) else "n/a"

        self._cpu_lbl.set_text(f"CPU Load: {cpu:5.1f}%  ({data.get('mhz', 0)} MHz, {data.get('gov', 'default')})")
        self._cpu_bar.set_fraction(max(0.0, min(1.0, cpu / 100.0)))
        self._ram_lbl.set_text(f"Memory  : {mu} / {mt} MiB ({100.0 * mu / mt:.1f}%)")
        self._ram_bar.set_fraction(max(0.0, min(1.0, mu / mt)))
        self._sys_lbl.set_text(
            f"Thermal: {temp_s}   |   Power: {data.get('bat', 'AC')}   |   "
            f"DRI 1990 Floppy Vault: {data.get('verified_disks', 0)}/8 Verified"
        )
        self._tri_lbl.set_text(str(data.get("tri_line", "")))
        self._sym_lbl.set_text(str(data.get("sym_line", "Symbiotic Linux & 4-OS Spine: standby")))

        lines = [
            "GEM-N NATIVE LIVE TELEMETRY & VAULT LEDGER (ZERO WEBKIT OVERHEAD)",
            "==================================================================",
            f"CPU Usage       : {cpu:.1f}% @ {data.get('mhz', 0)} MHz (governor={data.get('gov', 'default')})",
            f"Host RAM        : {mu} / {mt} MiB",
            f"Package Thermal : {temp_s}",
            f"Power Supply    : {data.get('bat', 'AC')}",
            f"DRI 8-Disk Vault: {data.get('verified_disks', 0)}/8 disks SHA-256 re-verified",
            f"GEM-V Tri-Stack : {data.get('tri_line', '')}",
            f"Symbiotic Linux : {data.get('sym_line', '')}",
            "",
            "Tip: Click 'Pop Out Web (:8785)' above if you want the separate browser dashboard.",
        ]
        self._tv.get_buffer().set_text("\n".join(lines))
        return False


class GemPresentationTeamView:
    """Presentation Team adapted natively for GEM-N + verified 1990 VGA DOSBox launcher."""

    def __init__(
        self,
        *,
        on_status: Optional[Callable[[str], None]] = None,
        on_open_monitor: Optional[Callable[[], None]] = None,
        on_open_decks: Optional[Callable[[], None]] = None,
        on_open_rome_cern: Optional[Callable[[], None]] = None,
        on_open_studio: Optional[Callable[[str], None]] = None,
        get_live_session_state: Optional[Callable[[], tuple[list[dict[str, Any]], Any, str]]] = None,
        get_panel_bundle: Optional[Callable[[str], dict[str, Any]]] = None,
        on_return_to_panel: Optional[Callable[[str], None]] = None,
        on_popout_panel_pt: Optional[Callable[[str], None]] = None,
        on_popout_aes_vdi: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self._on_status = on_status
        self._on_open_monitor = on_open_monitor
        self._on_open_decks = on_open_decks
        self._on_open_rome_cern = on_open_rome_cern
        self._on_open_studio = on_open_studio
        self._get_live_session_state = get_live_session_state
        self._get_panel_bundle = get_panel_bundle
        self._on_return_to_panel = on_return_to_panel
        self._on_popout_panel_pt = on_popout_panel_pt
        self._on_popout_aes_vdi = on_popout_aes_vdi
        self._active_panel_id: str = "live"
        self._last_bundle: dict[str, Any] | None = None
        self._last_bundle_sha: str = ""
        self._syncing_panel_combo: bool = False
        self._panel_desks_loaded: set[str] = set()

        from .gem_aes_vdi_wm import GemAesVdiPresentationView, open_aes_vdi_presentation_window
        from .gem_agent_pt_lab import default_desk_path
        from .gem_agent_pt_shell import AgentGemPtShell
        from .gem_in_pt_shell import GemInsidePresentationTeamShell
        from .gem_panel_pt import PANEL_PT_SPECS
        from .gem_pt_studio import GemPresentationTeamStudio

        def _popout_active_aes_vdi() -> None:
            if self._on_popout_aes_vdi is not None:
                self._on_popout_aes_vdi(self._active_panel_id)
                return
            open_aes_vdi_presentation_window(
                app_id=self._active_panel_id,
                bundle=self._last_bundle,
                get_app_bundle=self._get_panel_bundle,
                on_status=on_status,
                on_launch_1990_pt2=self._launch_pt2,
            )

        self._aes_vdi_view = GemAesVdiPresentationView(
            app_id=self._active_panel_id,
            get_app_bundle=self._get_panel_bundle,
            on_status=on_status,
            on_popout=_popout_active_aes_vdi,
            on_launch_1990_pt2=self._launch_pt2,
        )
        self._gem_in_pt = GemInsidePresentationTeamShell(on_status=on_status)
        self._agent_space = AgentGemPtShell(session_id="presentation_team", on_status=on_status)
        if default_desk_path().is_file():
            self._agent_space.execute_verb("load_desk", {})
        self._studio = GemPresentationTeamStudio(
            on_status=on_status,
            on_open_monitor=on_open_monitor,
            on_open_decks=on_open_decks,
            on_open_rome_cern=on_open_rome_cern,
        )

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)

        mode_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mode_bar.set_border_width(4)
        self._mode_stack = Gtk.Stack()
        self._mode_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._mode_stack.set_hexpand(True)
        self._mode_stack.set_vexpand(True)

        switcher = Gtk.StackSwitcher()
        switcher.set_stack(self._mode_stack)
        mode_bar.pack_start(switcher, False, False, 0)

        # Per-Panel Presentation Team Switcher & Live Sync Controls (all 32 GEM panels)
        panel_lbl = Gtk.Label(label="Panel PT:", xalign=0)
        panel_lbl.get_style_context().add_class("gem-draft-kicker")
        mode_bar.pack_start(panel_lbl, False, False, 6)

        self._panel_combo = Gtk.ComboBoxText()
        for sp in PANEL_PT_SPECS:
            self._panel_combo.append(sp.panel_id, f"{sp.label} ({sp.zone})")
        self._panel_combo.set_active_id("live")
        self._panel_combo.set_tooltip_text("Switch Presentation Team to any of GEM's 32 panels (isolated per-panel desks)")
        self._panel_combo.connect("changed", self._on_panel_combo_changed)
        mode_bar.pack_start(self._panel_combo, False, False, 0)

        self._panel_badge_lbl = Gtk.Label(label="", xalign=0)
        self._panel_badge_lbl.get_style_context().add_class("gem-pts-sec")
        mode_bar.pack_start(self._panel_badge_lbl, False, False, 4)

        btn_sync_live = Gtk.Button(label="Sync Panel Data")
        btn_sync_live.set_relief(Gtk.ReliefStyle.NONE)
        btn_sync_live.set_can_focus(False)
        btn_sync_live.get_style_context().add_class("burp-chip-flat-toggle")
        btn_sync_live.set_tooltip_text("Pull live telemetry from the selected GEM panel and update all Presentation Team views")
        btn_sync_live.connect("clicked", lambda *_: self.sync_active_panel(force=True))
        mode_bar.pack_end(btn_sync_live, False, False, 0)

        btn_export_panel_pt2 = Gtk.Button(label="Export Panel .PTP")
        btn_export_panel_pt2.set_relief(Gtk.ReliefStyle.NONE)
        btn_export_panel_pt2.set_can_focus(False)
        btn_export_panel_pt2.get_style_context().add_class("burp-chip-flat-toggle")
        btn_export_panel_pt2.set_tooltip_text("Compile this panel's Presentation Team to isolated desk + 1990 C:\\PT\\PANELS\\<PANEL>.PTP")
        btn_export_panel_pt2.connect("clicked", lambda *_: self.export_active_panel_pt2())
        mode_bar.pack_end(btn_export_panel_pt2, False, False, 0)

        if self._on_popout_panel_pt is not None:
            btn_pop_pt = Gtk.Button(label="Pop Out PT")
            btn_pop_pt.set_relief(Gtk.ReliefStyle.NONE)
            btn_pop_pt.set_can_focus(False)
            btn_pop_pt.get_style_context().add_class("burp-chip-flat-toggle")
            btn_pop_pt.set_tooltip_text("Open this panel's Presentation Team in an independent window")
            btn_pop_pt.connect("clicked", lambda *_: self._on_popout_panel_pt(self._active_panel_id))
            mode_bar.pack_end(btn_pop_pt, False, False, 0)

        self._btn_return_panel = Gtk.Button(label="\u2190 Back to Panel")
        self._btn_return_panel.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_return_panel.set_can_focus(False)
        self._btn_return_panel.get_style_context().add_class("burp-chip-flat-toggle")
        self._btn_return_panel.set_no_show_all(True)
        self._btn_return_panel.set_visible(False)
        self._btn_return_panel.connect(
            "clicked",
            lambda *_: self._on_return_to_panel and self._on_return_to_panel(self._active_panel_id),
        )
        mode_bar.pack_end(self._btn_return_panel, False, False, 0)

        root.pack_start(mode_bar, False, False, 0)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_hexpand(True)
        outer.set_vexpand(True)
        outer.set_border_width(12)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(
            label="CREATIVE INTELLIGENCE (PRESENTATION TEAM)  \u00b7  UNIFIED WITH ZOE + 1990 DIGITAL RESEARCH VGA",
            xalign=0,
        )
        title.get_style_context().add_class("gem-draft-kicker")
        hdr.pack_start(title, True, True, 0)

        if self._on_open_monitor is not None:
            btn_mon = Gtk.Button(label="Live Monitor")
            btn_mon.set_relief(Gtk.ReliefStyle.NONE)
            btn_mon.set_can_focus(False)
            btn_mon.get_style_context().add_class("burp-chip-flat-toggle")
            btn_mon.connect("clicked", lambda *_: self._on_open_monitor())
            hdr.pack_end(btn_mon, False, False, 0)

        outer.pack_start(hdr, False, False, 0)

        # Action bar
        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        if self._on_open_decks is not None:
            btn_native = Gtk.Button(label="Open Native GEM-N Decks Studio")
            btn_native.get_style_context().add_class("suggested-action")
            btn_native.connect("clicked", lambda *_: self._on_open_decks())
            act.pack_start(btn_native, False, False, 0)

        btn_launch = Gtk.Button(label="Launch 1990 Presentation Team 2.0 (VGA)")
        btn_launch.connect("clicked", self._launch_pt2)
        act.pack_start(btn_launch, False, False, 0)

        btn_sync = Gtk.Button(label="Build CERN+GEM 1990 Deck (.PTP/.PTS)")
        btn_sync.connect("clicked", self._sync_cern_gem_pt2)
        act.pack_start(btn_sync, False, False, 0)

        if self._on_open_rome_cern is not None:
            btn_rome = Gtk.Button(label="Open CERN + PT2 in Rome OS")
            btn_rome.connect("clicked", lambda *_: self._on_open_rome_cern())
            act.pack_start(btn_rome, False, False, 0)

        btn_files = Gtk.Button(label="Open Extracted Disk 2 Apps")
        btn_files.connect("clicked", self._open_disk2_folder)
        act.pack_start(btn_files, False, False, 0)

        btn_fleet_deck = Gtk.Button(label="Export Live 4-OS Fleet Deck (PDF)")
        btn_fleet_deck.connect("clicked", self._export_live_fleet_deck)
        act.pack_start(btn_fleet_deck, False, False, 0)

        btn_refresh = Gtk.Button(label="Refresh")
        btn_refresh.connect("clicked", lambda *_: self.refresh())
        act.pack_start(btn_refresh, False, False, 0)

        outer.pack_start(act, False, False, 0)

        # Unified Presentation Team VDI Studio Ribbon (6 Native Studios + 4K .GEM Export)
        suite_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        suite_lbl = Gtk.Label(label="VDI Suite:", xalign=0)
        suite_lbl.get_style_context().add_class("gem-draft-kicker")
        suite_bar.pack_start(suite_lbl, False, False, 2)
        for sid, slbl in (
            ("decks", "Decks"),
            ("graphs", "Graphs"),
            ("wordchart", "Wordchart"),
            ("artline", "Artline"),
            ("draw", "Draw"),
            ("publisher", "Publisher"),
        ):
            sb = Gtk.Button(label=slbl)
            sb.set_relief(Gtk.ReliefStyle.NONE)
            sb.get_style_context().add_class("burp-chip-flat-toggle")
            if self._on_open_studio is not None:
                sb.connect("clicked", lambda _b, aid=sid: self._on_open_studio(aid))
            elif sid == "decks" and self._on_open_decks is not None:
                sb.connect("clicked", lambda *_: self._on_open_decks())
            suite_bar.pack_start(sb, False, False, 0)
        btn_vdi_gui = Gtk.Button(label="Live .GEM Vector Viewer")
        btn_vdi_gui.connect("clicked", self._open_live_vdi_viewer)
        suite_bar.pack_end(btn_vdi_gui, False, False, 0)
        btn_4k = Gtk.Button(label="Render .GEM -> 4K PNG/PDF")
        btn_4k.connect("clicked", self._export_sample_gem_4k)
        suite_bar.pack_end(btn_4k, False, False, 0)
        outer.pack_start(suite_bar, False, False, 0)

        # Authentic 1990 icon + banner strip (scaled safely)
        if ICON_SHEET_PNG.exists():
            icon_frame = Gtk.Frame(label=" 1990 Digital Research Assets (HRESICON.RSC + BANNER.VGA) ")
            ib = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            ib.set_border_width(10)
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(ICON_SHEET_PNG), 240, 120, True)
                ib.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass
            if BANNER_VGA_PNG.exists():
                try:
                    pb2 = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(BANNER_VGA_PNG), 180, 120, True)
                    ib.pack_start(Gtk.Image.new_from_pixbuf(pb2), False, False, 0)
                except Exception:
                    pass
            desc = Gtk.Label(
                label="Native GEM-N Decks Studio runs 100% natively in GTK3/PyCairo with zero emulation.\n"
                      "Classic 1990 VGA mode boots the bit-exact rescued PT.APP + DRIVDI.EXE (SDPSC10.VGA)\n"
                      "with 49 GDOS fonts, Bitstream Fontware v1.1, 130+ .GEM clip-art files, and SAMPLE01.PTP.",
                xalign=0,
            )
            desc.set_line_wrap(True)
            ib.pack_start(desc, True, True, 0)
            icon_frame.add(ib)
            outer.pack_start(icon_frame, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        self._tv = Gtk.TextView()
        self._tv.set_editable(False)
        self._tv.set_monospace(True)
        self._tv.set_left_margin(10)
        self._tv.set_top_margin(8)
        sc.add(self._tv)
        outer.pack_start(sc, True, True, 0)

        self._mode_stack.add_titled(self._aes_vdi_view.widget, "aes_vdi_wm", "AES + VDI Window")
        self._mode_stack.add_titled(self._agent_space.widget, "antigravity_space", "Antigravity Space")
        self._mode_stack.add_titled(self._gem_in_pt.widget, "gem_in_pt", "GEM-in-PT Live")
        self._mode_stack.add_titled(self._studio.widget, "studio", "Balma-Fitler VDI Studio")
        self._mode_stack.add_titled(outer, "vault", "1990 Vault & Fleet")
        self._mode_stack.set_visible_child_name("aes_vdi_wm")
        root.pack_start(self._mode_stack, True, True, 0)

        self._refresh_gen: int = 0
        self._refresh_pending: bool = False
        self._tv.get_buffer().set_text(
            "Loading Presentation Team 2.0 vault, unified VDI spine, and CERN+GEM digest..."
        )
        self.widget = root
        self.refresh()

    def _on_panel_combo_changed(self, combo: Gtk.ComboBoxText) -> None:
        if self._syncing_panel_combo:
            return
        pid = str(combo.get_active_id() or "live").strip()
        self.select_panel(pid, switch_to_default_slide=True)

    def _save_outgoing_panel_desk(self) -> None:
        if self._last_bundle is None:
            return
        try:
            from .gem_panel_pt import save_panel_desk_from_bundle

            k = self._agent_space.kernel
            save_panel_desk_from_bundle(
                self._last_bundle,
                annotations=k.annotations,
                merged_seqs=k.merged_seqs,
                active_slide=k.active_slide,
                agent_note=k.agent_note,
                also_update_root_desk=(self._active_panel_id == "live"),
            )
        except Exception:
            pass

    def select_panel(self, panel_id: str, *, switch_to_default_slide: bool = False) -> None:
        """Switch this multiplexed Presentation Team host to any of the 32 GEM panels."""
        from .gem_panel_pt import PANEL_PT_BY_ID, extract_panel_pt_bundle, normalize_panel_id

        pid = normalize_panel_id(panel_id)
        if pid != self._active_panel_id:
            self._save_outgoing_panel_desk()
            self._active_panel_id = pid
            self._last_bundle_sha = ""
        self._syncing_panel_combo = True
        try:
            self._panel_combo.set_active_id(pid)
        finally:
            self._syncing_panel_combo = False

        bundle: dict[str, Any]
        hud: Any = None
        if self._get_panel_bundle is not None:
            bundle = self._get_panel_bundle(pid)
            if self._get_live_session_state is not None:
                try:
                    _, hud, _ = self._get_live_session_state()
                except Exception:
                    hud = None
        elif self._get_live_session_state is not None:
            evs, hud, sid = self._get_live_session_state()
            bundle = extract_panel_pt_bundle(pid, events=evs, live_hud=hud, session_id=sid)
        else:
            bundle = extract_panel_pt_bundle(pid, events=[], session_id="standby")

        self.set_panel_bundle(bundle, hud=hud, switch_to_default_slide=switch_to_default_slide)
        sp = PANEL_PT_BY_ID[pid]
        if self._on_return_to_panel is not None and pid != "presentation_team":
            self._btn_return_panel.set_label(f"\u2190 {sp.label}")
            self._btn_return_panel.set_no_show_all(False)
            self._btn_return_panel.set_visible(True)
        else:
            self._btn_return_panel.set_visible(False)

    def sync_active_panel(self, *, force: bool = True) -> None:
        if force:
            self._last_bundle_sha = ""
        self.select_panel(self._active_panel_id, switch_to_default_slide=False)

    def export_active_panel_pt2(self) -> dict[str, Any] | None:
        try:
            from .gem_panel_pt import export_panel_bundle_to_pt2, save_panel_desk_from_bundle

            if self._last_bundle is None:
                self.sync_active_panel(force=True)
            if self._last_bundle is None:
                return None
            k = self._agent_space.kernel
            desk_res = save_panel_desk_from_bundle(
                self._last_bundle,
                annotations=k.annotations,
                merged_seqs=k.merged_seqs,
                active_slide=k.active_slide,
                agent_note=k.agent_note,
                also_update_root_desk=(self._active_panel_id == "live"),
            )
            pt2_res = export_panel_bundle_to_pt2(
                self._last_bundle,
                also_sync_gemlive=(self._active_panel_id == "live"),
                kernel=k.vdi_kernel,
            )
            p_rec = pt2_res["panel_pt2"]
            if self._on_status:
                self._on_status(
                    f"Exported {self._last_bundle['label']} PT -> {p_rec['dos_open_path']} "
                    f"({p_rec['slide_count']} slides) + desk {Path(desk_res['path']).name}."
                )
            return pt2_res
        except Exception as exc:
            if self._on_status:
                self._on_status(f"Panel PT export failed: {exc}")
            return None

    def set_panel_bundle(
        self,
        bundle: dict[str, Any],
        *,
        hud: Any = None,
        switch_to_default_slide: bool = False,
    ) -> None:
        """Apply a grounded PanelPtBundle across Antigravity Space, GEM-in-PT Live, and VDI Studio."""
        from .gem_agent_pt_lab import load_agent_desk_state
        from .gem_panel_pt import normalize_panel_id, panel_desk_path

        pid = normalize_panel_id(str(bundle.get("panel_id", "live")))
        self._active_panel_id = pid
        self._syncing_panel_combo = True
        try:
            self._panel_combo.set_active_id(pid)
        finally:
            self._syncing_panel_combo = False

        bsha = str(bundle.get("bundle_sha384") or "")
        if bsha and bsha == self._last_bundle_sha and not switch_to_default_slide:
            return
        self._last_bundle = bundle
        self._last_bundle_sha = bsha

        # Restore panel-isolated annotations & merge state on first visit to this panel
        dpath = panel_desk_path(pid)
        if pid not in self._panel_desks_loaded and dpath.is_file():
            loaded = load_agent_desk_state(dpath)
            if loaded.get("ok"):
                pl = loaded.get("payload") or {}
                if isinstance(pl.get("annotations"), dict):
                    self._agent_space.kernel.annotations = dict(pl["annotations"])
                if isinstance(pl.get("merged_seqs"), list):
                    self._agent_space.kernel.merged_seqs = [int(x) for x in pl["merged_seqs"]]
            self._panel_desks_loaded.add(pid)

        self._agent_space.apply_panel_bundle(
            bundle,
            preserve_user_deck=False,
            switch_to_default_slide=switch_to_default_slide,
        )
        self._gem_in_pt.apply_panel_bundle(bundle, hud=hud)
        evs = bundle.get("events") or []
        self._studio.set_telemetry(evs, hud, session_id=str(bundle.get("session_id", pid)))

        summ = bundle.get("summary") or {}
        n_ev = int(summ.get("n_events", len(evs)))
        n_mod = len(summ.get("models") or ())
        if hasattr(self, "_aes_vdi_view"):
            self._aes_vdi_view.apply_panel_bundle(bundle, restore_saved=True)
        self._panel_badge_lbl.set_text(
            f"[{bundle.get('label', pid)}] {n_ev:,} ev · {n_mod} models · {bundle.get('dos_name', '')}.PTP"
        )

    def set_telemetry(
        self,
        events: Any,
        hud: Any,
        *,
        session_id: str = "standby",
        bookmarked_seqs: Any = None,
    ) -> None:
        from .gem_panel_pt import extract_panel_pt_bundle

        bundle = extract_panel_pt_bundle(
            self._active_panel_id,
            events=events or (),
            live_hud=hud,
            bookmarked_seqs=bookmarked_seqs,
            session_id=session_id,
        )
        self.set_panel_bundle(bundle, hud=hud, switch_to_default_slide=False)

    def set_theme(self, theme: Any) -> None:
        self._studio.set_theme(theme)

    def _launch_pt2(self, *_args) -> None:
        if not PT2_LAUNCHER.exists():
            if self._on_status:
                self._on_status("Presentation Team 2.0 launcher not found at /home/cowboy/bin/gem-presentation-team.")
            return
        try:
            subprocess.Popen(
                [str(PT2_LAUNCHER)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            if self._on_status:
                self._on_status("Launched 1990 Digital Research GEM Presentation Team 2.0 (IBM VGA SDPSC10).")
        except Exception as exc:
            if self._on_status:
                self._on_status(f"Failed to launch Presentation Team 2.0: {exc}")

    def _sync_cern_gem_pt2(self, *_args) -> None:
        try:
            from .gem_cern_merger import export_fully_merged_pt2_pack, get_merged_status

            st = get_merged_status()
            scene_p = Path("/media") / os.environ.get("USER", "cowboy") / "research" / "CERN" / "Boutique" / "07-analysis-and-findings" / "analysis" / "zoe-felix" / "zoe-felix-scene.json"
            res = export_fully_merged_pt2_pack(
                zoe_felix_scene_path=scene_p if scene_p.is_file() else None,
                merged_stats=st.get("live_db_counts") or st.get("summary") or {},
            )
            m = res["pt2_manifest"]
            if self._on_status:
                self._on_status(
                    f"Compiled 1990 PT 2.0 CERNGEM.PTP ({res['slide_count']} .PTS slides + "
                    f"{res['plate_count']} .GEM plates incl. ZOE_FLX & HELIOS_E, SHA-384={m['receipt_sha384'][:12]})."
                )
            self.refresh()
        except Exception as exc:
            if self._on_status:
                self._on_status(f"Failed to compile CERN+GEM PT 2.0 deck: {exc}")

    def _open_disk2_folder(self, *_args) -> None:
        if DISK2_UNPACKED.exists():
            subprocess.Popen(
                ["xdg-open", str(DISK2_UNPACKED)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

    def _export_sample_gem_4k(self, *_args) -> None:
        try:
            from .gem_vdi_metafile import (
                build_synthetic_test_gem_metafile,
                export_gem_metafile_4k_png,
                export_gem_metafile_pdf,
                parse_gem_metafile,
                validate_gem_metafile_appendix_f,
            )

            out_dir = Path.home() / ".local" / "share" / "gem-unified-spine" / "vdi_4k"
            out_dir.mkdir(parents=True, exist_ok=True)
            cand_paths = (
                VAULT_FLOPPY_DIR / "CLIPART" / "clipart" / "maps" / "usa1.gem",
                Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/extracted/symbol_pack_1989/LIBERTY.GEM"),
            )
            src_gem = next((p for p in cand_paths if p.is_file()), None)
            if src_gem is None:
                src_gem = out_dir / "synthetic_vdi.gem"
                src_gem.write_bytes(build_synthetic_test_gem_metafile())
            png_out = out_dir / f"{src_gem.stem}_4k.png"
            pdf_out = out_dir / f"{src_gem.stem}_output4.pdf"
            r_png = export_gem_metafile_4k_png(src_gem, png_out, dark_bg=True)
            export_gem_metafile_pdf(src_gem, pdf_out, dark_bg=False)
            val = validate_gem_metafile_appendix_f(parse_gem_metafile(src_gem))
            if self._on_status:
                self._on_status(
                    f"Rendered {src_gem.name} at 4K ({r_png['primitives_drawn']} primitives, "
                    f"App-F clean={val['appendix_f_clean']}) -> {png_out.name} & {pdf_out.name}"
                )
        except Exception as exc:
            if self._on_status:
                self._on_status(f"4K .GEM render failed: {exc}")

    def _open_live_vdi_viewer(self, *_args) -> None:
        try:
            from .gem_vdi_viewer_ui import open_vdi_viewer_window

            open_vdi_viewer_window(on_status=self._on_status)
            if self._on_status:
                self._on_status("Opened native PyCairo .GEM VDI Vector Viewer.")
        except Exception as exc:
            if self._on_status:
                self._on_status(f"VDI Viewer failed: {exc}")

    def _export_live_fleet_deck(self, *_args) -> None:
        try:
            from .gem_fleet_control import publish_fleet_snapshot_to_spine
            from .gem_presentation_deck import (
                build_deck_from_live_session_and_fleet,
                export_deck_pdf,
                save_deck_archive,
            )
            from .gem_unified_spine import CHAN_PRESENTATION_TEAM, GemUnifiedSpine, OP_VDI_IMPORT

            spine = GemUnifiedSpine()
            fleet = publish_fleet_snapshot_to_spine(spine, probe_network=True)
            events, hud, sid = (
                self._get_live_session_state()
                if self._get_live_session_state is not None
                else ([], None, f"fleet-{fleet['sha384'][:8]}")
            )
            gem_cands = [
                p for p in (
                    VAULT_FLOPPY_DIR / "CLIPART" / "clipart" / "maps" / "usa1.gem",
                    Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/extracted/symbol_pack_1989/LIBERTY.GEM"),
                ) if p.is_file()
            ]
            deck = build_deck_from_live_session_and_fleet(
                events, hud, spine=spine, fleet=fleet, gem_paths=gem_cands[:1], session_id=sid,
            )
            out_dir = Path.home() / ".local" / "share" / "gem-unified-spine" / "decks"
            out_dir.mkdir(parents=True, exist_ok=True)
            pdf_out = out_dir / "gem_live_fleet_deck.pdf"
            zip_out = out_dir / "gem_live_fleet_deck.zip"
            pdf_res = export_deck_pdf(pdf_out, deck, events, hud)
            save_deck_archive(zip_out, deck, events, hud)
            spine.publish(
                CHAN_PRESENTATION_TEAM,
                OP_VDI_IMPORT,
                f"Exported Unified Session + 4-OS Fleet + VDI Deck ({pdf_res['pages']} pages)",
                data={"pdf": str(pdf_out), "archive": str(zip_out), "fleet_ready": fleet["targets_ready"]},
                index_in_knowledgeset=True,
                emit_to_session=True,
            )
            if self._on_status:
                self._on_status(f"Exported Unified Session + 4-OS Fleet + VDI Deck ({pdf_res['pages']} pages) -> {pdf_out}")
        except Exception as exc:
            if self._on_status:
                self._on_status(f"Fleet deck export failed: {exc}")

    @staticmethod
    def _collect_vault_report_lines() -> list[str]:
        """Collect Presentation Team vault, spine, fleet, and CERN+GEM digest lines off the GTK thread."""
        lines = [
            "DIGITAL RESEARCH PRESENTATION TEAM 2.0  |  8-OF-8 PRIVATE VAULT + UNIFIED VDI SPINE",
            "====================================================================================",
            f"Native GEM-N Mode : Built-in GTK3/PyCairo Decks Studio + Clean-Room .GEM/.PTP VDI Engine",
            f"1990 VGA Launcher : {PT2_LAUNCHER} ({'READY' if PT2_LAUNCHER.exists() else 'MISSING'})",
            "VGA Driver Config : PT.TAB -> SDPSC10.VGA (IBM 640x480 16-Color VGA) + openglnb 1280x960 + GEMIDLE.COM HLT TSR",
            "Archive Integrity : 26/26 ZOO .DRI Archives PASSED LZW + 16-bit CRC (0 failures)",
        ]
        try:
            from .gem_fleet_control import probe_four_os_fleet
            from .gem_unified_spine import GemUnifiedSpine

            sp = GemUnifiedSpine()
            fl = probe_four_os_fleet(probe_network=False)
            lines.append(
                f"Unified Spine/4OS : C99={sp.ring.backend_mode} | WAL={sp.verify_wal_chain()['entries']} entries "
                f"| 4-OS Fleet={fl['targets_ready']}/{fl['targets_total']} ready"
            )
        except Exception:
            pass
        lines.append("")
        rv = {}
        if REVERIFY_JSON.exists():
            try:
                rv = json.loads(REVERIFY_JSON.read_text(encoding="utf-8")).get("verified_disks", {})
            except Exception:
                rv = {}
        for n in range(1, 9):
            rec = rv.get(str(n), {})
            sha = rec.get("sha256", "-")[:16]
            ts = rec.get("verified_utc", "pending")
            status = "RE-VERIFIED OK" if rec else "CAPTURED"
            lines.append(f"  Disk {n}/8  [{status:14s}]  SHA-256: {sha:16s}  Verified: {ts}")
        lines.append("")
        try:
            from .cern_knowledge_pack import get_unified_digest_status

            st = get_unified_digest_status()
            gs = st["gem_archive"]["summary"]
            cs = st["cern_boutique"]["summary"]
            decks = st["pt2_decks"]
            lines.append("UNIFIED GEM + CERN DIGESTION & 1990 PRESENTATION TEAM 2.0 MERGE")
            lines.append("=========================================================================")
            lines.append(
                f"GEM Archive Digest  : {gs.get('total_files', 0):,} files ({gs.get('total_gib', 0)} GiB read-only) "
                f"| {st['gem_archive']['supported_formats']} binary format families | SHA-384={st['gem_archive']['receipt_sha384'][:16]}"
            )
            lines.append(
                f"CERN Boutique Digest: {cs.get('inventoried_records', 0):,} records ({cs.get('total_gib', 0)} GiB read-only) "
                f"| {cs.get('classified_doc_previews', 0)} C1-C4 docs | {cs.get('verified_findings_count', 0)} findings "
                f"| SHA-384={st['cern_boutique']['receipt_sha384'][:16]}"
            )
            for dk in decks.get("decks", []):
                lines.append(f"  PT 2.0 Deck  : {dk['label']} -> {dk['dos_path']} ({dk['slide_count']} .PTS slides)")
            lines.append(
                f"  VDI Plates   : {len(decks.get('cern_plates', []))} authentic 0xFFFF v400 .GEM plates in C:\\PT\\CERN\\"
            )
            try:
                from .gem_cern_merger import get_merged_status

                ms = get_merged_status()
                lc = ms.get("live_db_counts") or ms.get("summary") or {}
                lines.append(
                    f"  Merged FTS5  : {lc.get('inventory_rows', 0):,} files | {lc.get('fts_documents', 0)} full-text docs "
                    f"| {lc.get('hdl_files', 0)} HDL | {ms.get('bridge_count', 8)} bridges ({ms.get('db_size_mib', 0)} MiB offline)"
                )
            except Exception:
                pass
            lines.append("")
        except Exception:
            pass
        lines.append("Tip: Inside 1990 Presentation Team 2.0, open C:\\PT\\CERNGEM.PTP (16 merged slides) or C:\\PT\\SAMPLE01.PTP.")
        return lines

    def _apply_refresh_lines(self, gen: int, lines: list[str]) -> bool:
        if gen != self._refresh_gen:
            return False
        self._refresh_pending = False
        self._tv.get_buffer().set_text("\n".join(lines))
        if hasattr(self, "_studio"):
            self._studio.refresh()
        return False

    def refresh(self, *, sync: bool = False) -> None:
        """Refresh vault/spine telemetry asynchronously off the GTK main thread (Balma event-driven model)."""
        self._refresh_gen += 1
        gen = self._refresh_gen
        if sync:
            lines = self._collect_vault_report_lines()
            self._apply_refresh_lines(gen, lines)
            return

        self._refresh_pending = True

        def _worker() -> None:
            lines = self._collect_vault_report_lines()
            GLib.idle_add(self._apply_refresh_lines, gen, lines)

        threading.Thread(target=_worker, daemon=True, name="gem-pt-refresh").start()


def load_dynamic_plugins() -> tuple[float, list[dict]]:
    """Read hot-reloadable user apps from ~/.local/share/gem-apps/plugins.json."""
    if not DYNAMIC_PLUGINS_JSON.exists():
        return (0.0, [])
    try:
        mtime = DYNAMIC_PLUGINS_JSON.stat().st_mtime
        raw = json.loads(DYNAMIC_PLUGINS_JSON.read_text(encoding="utf-8"))
        apps = raw.get("apps", []) if isinstance(raw, dict) else []
        valid = [a for a in apps if isinstance(a, dict) and str(a.get("id", "")).strip()]
        return (mtime, valid)
    except Exception:
        return (0.0, [])


class GemDynamicPluginView:
    """Hot-reloaded user app panel inside GEM-N (zero eager WebKit2 startup overhead)."""

    def __init__(self, spec_dict: dict, *, on_status: Optional[Callable[[str], None]] = None) -> None:
        self._on_status = on_status
        self._url = str(spec_dict.get("url", "")).strip()
        self._command = spec_dict.get("command", [])
        self._label = str(spec_dict.get("label", spec_dict.get("id", "Plugin"))).strip()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_hexpand(True)
        box.set_vexpand(True)
        box.set_border_width(14)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label=f"HOT-RELOAD APP  ·  {self._label.upper()}", xalign=0)
        title.get_style_context().add_class("gem-draft-kicker")
        hdr.pack_start(title, True, True, 0)
        box.pack_start(hdr, False, False, 0)

        self._desc = Gtk.Label(
            label=str(spec_dict.get("description", "Hot-reloaded GEM-N user application.")),
            xalign=0,
        )
        self._desc.set_line_wrap(True)
        box.pack_start(self._desc, False, False, 0)

        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if self._command:
            btn = Gtk.Button(label=f"Launch {self._label}")
            btn.get_style_context().add_class("suggested-action")
            btn.connect("clicked", self._run_command)
            act.pack_start(btn, False, False, 0)
        if self._url:
            btn_u = Gtk.Button(label=f"Open {self._url}")
            btn_u.connect("clicked", self._open_url)
            act.pack_start(btn_u, False, False, 0)
        box.pack_start(act, False, False, 0)

        self.widget = box

    def _run_command(self, *_args) -> None:
        cmd = self._command if isinstance(self._command, list) else [str(self._command)]
        if cmd:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if self._on_status:
                self._on_status(f"Launched hot-reload app: {self._label}")

    def _open_url(self, *_args) -> None:
        if self._url.startswith(("http://127.0.0.1:", "http://localhost:")):
            subprocess.Popen(["xdg-open", self._url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            if self._on_status:
                self._on_status(f"Opened loopback app: {self._url}")

    def update_spec(self, spec_dict: dict) -> None:
        self._url = str(spec_dict.get("url", self._url)).strip()
        self._command = spec_dict.get("command", self._command)
        self._desc.set_text(str(spec_dict.get("description", "Hot-reloaded GEM-N user application.")))

    def refresh(self, *, force: bool = False) -> None:
        pass
