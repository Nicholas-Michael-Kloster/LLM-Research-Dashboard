"""Phase 4: Symbiotic GEM-on-Linux Desktop Session, XDG Discovery & Hardware Dials.

Brings Linux directly into GEM Shell (Apple/SteamOS architecture) safely without
disrupting the existing Ubuntu GNOME fallback session:
  1. XDG `.desktop` App Discovery: parses `/usr/share/applications/*.desktop`
     and `~/.local/share/applications/*.desktop` so every installed Linux app
     is discoverable & launchable from GEM Show Apps and Ctrl+K Spotlight.
  2. Live Linux Hardware Dials: reads real PipeWire audio (`wpctl`),
     NetworkManager (`nmcli`), BlueZ (`bluetoothctl`), battery/AC (`/sys/class/power_supply`),
     and Linux kernel LSM state (`bpf`, `landlock` in `/sys/kernel/security/lsm`).
  3. Non-Destructive Wayland Login Session & Mutual-Watchdog Kit Generator:
     writes `gem.desktop`, `labwc/rc.xml`, `labwc/autostart`,
     `gem-symbiote-watchdog.service`, and an explicit installer script into a
     staging directory (never mutates `/usr/share/wayland-sessions` without
     explicit user action).

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time
from typing import Any

from .gem_unified_spine import (
    CHAN_LINUX_SYMBIOTE,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_HEARTBEAT,
    OP_TELEMETRY,
    canonical_sha384_hex,
)

LINUX_SYMBIOTE_CONTRACT = "gem-linux-wayland-symbiote/v2.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
EBPF_LSM_SRC = REPO_ROOT / "native" / "c99" / "gem_ebpf_lsm_gate.bpf.c"
DEFAULT_EBPF_LEASE_PATH = Path.home() / ".local" / "share" / "gem-unified-spine" / "ebpf_policy_lease.json"
FIELD_CODE_RE = re.compile(r"%[fFuUdDnNickvm]")


@dataclass(frozen=True)
class LinuxDesktopApp:
    desktop_id: str
    name: str
    exec_cmd: str
    icon: str
    categories: tuple[str, ...]
    comment: str
    path: str
    terminal: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "desktop_id": self.desktop_id,
            "name": self.name,
            "exec_cmd": self.exec_cmd,
            "icon": self.icon,
            "categories": list(self.categories),
            "comment": self.comment,
            "path": self.path,
            "terminal": self.terminal,
        }


def _parse_desktop_file(path: Path) -> LinuxDesktopApp | None:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    in_entry = False
    fields: dict[str, str] = {}
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("[") and s.endswith("]"):
            in_entry = (s == "[Desktop Entry]")
            continue
        if not in_entry or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k not in fields:
            fields[k] = v.strip()

    if fields.get("Type") != "Application":
        return None
    if fields.get("NoDisplay", "").lower() == "true" or fields.get("Hidden", "").lower() == "true":
        return None
    name = fields.get("Name", "").strip()
    exec_raw = fields.get("Exec", "").strip()
    if not name or not exec_raw:
        return None
    clean_exec = " ".join(FIELD_CODE_RE.sub("", exec_raw).split())
    cats = tuple(c for c in fields.get("Categories", "").split(";") if c.strip())
    return LinuxDesktopApp(
        desktop_id=path.stem,
        name=name,
        exec_cmd=clean_exec,
        icon=fields.get("Icon", "").strip(),
        categories=cats,
        comment=fields.get("Comment", "").strip().replace("\u2014", " - "),
        path=str(path),
        terminal=fields.get("Terminal", "").lower() == "true",
    )


def discover_linux_desktop_apps(
    *,
    search_dirs: tuple[Path, ...] | None = None,
    query: str = "",
    limit: int = 200,
) -> list[LinuxDesktopApp]:
    """Scan standard XDG application directories (user overrides system by desktop_id)."""
    dirs = search_dirs or (
        Path.home() / ".local" / "share" / "applications",
        Path("/usr/share/applications"),
        Path("/var/lib/snapd/desktop/applications"),
    )
    seen: dict[str, LinuxDesktopApp] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        try:
            entries = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for p in entries:
            if p.stem in seen:
                continue
            app = _parse_desktop_file(p)
            if app is not None:
                seen[app.desktop_id] = app
    q = query.strip().lower()
    apps = list(seen.values())
    if q:
        apps = [
            a for a in apps
            if q in a.name.lower() or q in a.desktop_id.lower() or q in a.comment.lower()
            or any(q in c.lower() for c in a.categories)
        ]
    apps.sort(key=lambda a: a.name.lower())
    return apps[: max(1, int(limit))]


def _run_quick(cmd: list[str], timeout: float = 1.5) -> str:
    if not shutil.which(cmd[0]):
        return ""
    try:
        out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=timeout, text=True)
        return out.strip()
    except Exception:
        return ""


def sample_linux_hardware_dials() -> dict[str, Any]:
    """Read live Linux PipeWire, NetworkManager, BlueZ, Battery, and LSM state."""
    # PipeWire audio
    sink_txt = _run_quick(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
    src_txt = _run_quick(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"])
    vol_pct = None
    muted = False
    if sink_txt:
        m = re.search(r"([0-9]+\.[0-9]+)", sink_txt)
        if m:
            vol_pct = round(float(m.group(1)) * 100.0, 1)
        muted = "MUTED" in sink_txt.upper()
    mic_muted = "MUTED" in src_txt.upper() if src_txt else None

    # NetworkManager
    nm_txt = _run_quick(["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"])
    active_links: list[dict[str, str]] = []
    for ln in nm_txt.splitlines():
        parts = ln.split(":")
        if len(parts) >= 3:
            active_links.append({"name": parts[0], "type": parts[1], "device": parts[2]})

    # Bluetooth
    bt_txt = _run_quick(["bluetoothctl", "show"])
    bt_powered = "Powered: yes" in bt_txt if bt_txt else None

    # Battery / AC directly from /sys/class/power_supply (0 subprocess)
    power_root = Path("/sys/class/power_supply")
    battery_pct = None
    battery_status = "unknown"
    ac_online = None
    if power_root.is_dir():
        for ps in sorted(power_root.iterdir()):
            try:
                ptype = (ps / "type").read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if ptype == "Battery":
                try:
                    battery_pct = int((ps / "capacity").read_text(encoding="utf-8").strip())
                    battery_status = (ps / "status").read_text(encoding="utf-8").strip()
                except (OSError, ValueError):
                    pass
            elif ptype == "Mains":
                try:
                    ac_online = (ps / "online").read_text(encoding="utf-8").strip() == "1"
                except OSError:
                    pass

    # Kernel LSM & Wayland compositor availability
    lsm_raw = ""
    try:
        lsm_p = Path("/sys/kernel/security/lsm")
        if lsm_p.is_file():
            lsm_raw = lsm_p.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        pass
    lsm_list = [x for x in lsm_raw.split(",") if x]

    compositors = {c: bool(shutil.which(c)) for c in ("labwc", "sway", "cage", "weston", "Xephyr", "gnome-shell")}
    dbus_tools = {
        "gdbus": bool(shutil.which("gdbus")),
        "busctl": bool(shutil.which("busctl")),
        "notify_send": bool(shutil.which("notify-send")),
        "upower": bool(shutil.which("upower")),
        "systemd_notify": bool(shutil.which("systemd-notify")),
    }

    snap = {
        "contract": LINUX_SYMBIOTE_CONTRACT,
        "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "current_desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "audio": {
            "pipewire_wpctl": bool(shutil.which("wpctl")),
            "volume_pct": vol_pct,
            "sink_muted": muted,
            "mic_muted": mic_muted,
        },
        "network": {
            "nmcli": bool(shutil.which("nmcli")),
            "active_connections": active_links,
        },
        "bluetooth": {
            "bluetoothctl": bool(shutil.which("bluetoothctl")),
            "powered": bt_powered,
        },
        "power": {
            "battery_pct": battery_pct,
            "battery_status": battery_status,
            "ac_online": ac_online,
        },
        "dbus_tools": dbus_tools,
        "kernel_security": {
            "lsm": lsm_list,
            "bpf_lsm_active": "bpf" in lsm_list,
            "landlock_active": "landlock" in lsm_list,
            "bpftool_present": bool(shutil.which("bpftool") or Path("/usr/sbin/bpftool").is_file()),
        },
        "compositors": compositors,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    snap["sha384"] = canonical_sha384_hex(snap)
    return snap


def generate_wayland_session_kit(out_dir: str | Path) -> dict[str, Any]:
    """Generate a non-destructive Symbiotic GEM-on-Linux Wayland session & watchdog kit."""
    root = Path(out_dir)
    labwc_dir = root / "labwc"
    systemd_dir = root / "systemd-user"
    labwc_dir.mkdir(parents=True, exist_ok=True)
    systemd_dir.mkdir(parents=True, exist_ok=True)

    desktop_entry = (
        "[Desktop Entry]\n"
        "Name=GEM OS (Symbiotic Linux Wayland)\n"
        "Comment=Nuclide Research ||| GEM Desktop Session powered by Linux Wayland (Ubuntu fallback preserved)\n"
        "Exec=/usr/bin/labwc -C %h/.config/gem-wayland/labwc\n"
        "Type=Application\n"
        "DesktopNames=GEM;wlroots\n"
    )
    (root / "gem.desktop").write_text(desktop_entry, encoding="utf-8")

    labwc_rc = (
        '<?xml version="1.0"?>\n'
        '<labwc_config>\n'
        '  <theme>\n'
        '    <name>Obsidian-GEM</name>\n'
        '    <cornerRadius>8</cornerRadius>\n'
        '  </theme>\n'
        '  <keyboard>\n'
        '    <default />\n'
        '    <keybind key="W-Return">\n'
        '      <action name="Execute" command="/home/cowboy/bin/gem-dashboard" />\n'
        '    </keybind>\n'
        '    <keybind key="C-A-k">\n'
        '      <action name="Execute" command="/home/cowboy/bin/gem-dashboard --spotlight" />\n'
        '    </keybind>\n'
        '  </keyboard>\n'
        '</labwc_config>\n'
    )
    (labwc_dir / "rc.xml").write_text(labwc_rc, encoding="utf-8")

    autostart = (
        "#!/usr/bin/env bash\n"
        "# Symbiotic GEM Wayland Session Autostart\n"
        "set -euo pipefail\n"
        "systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP || true\n"
        "systemctl --user start gem-symbiote-watchdog.service || true\n"
        "/home/cowboy/bin/gem-dashboard &\n"
    )
    as_path = labwc_dir / "autostart"
    as_path.write_text(autostart, encoding="utf-8")
    as_path.chmod(0o755)

    watchdog_unit = (
        "[Unit]\n"
        "Description=Nuclide Research ||| GEM-Linux Symbiotic Mutual Liveness Watchdog\n"
        "After=graphical-session.target\n\n"
        "[Service]\n"
        "Type=notify\n"
        "WatchdogSec=15\n"
        "ExecStart=/home/cowboy/security-tools/bin/python3 -m caustic.cli unify watchdog --interval 5\n"
        "Restart=on-failure\n"
        "RestartSec=0.5\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )
    (systemd_dir / "gem-symbiote-watchdog.service").write_text(watchdog_unit, encoding="utf-8")

    installer = (
        "#!/usr/bin/env bash\n"
        "# Safe Symbiotic GEM OS Wayland Session Installer (keeps Ubuntu GNOME fallback intact)\n"
        "set -euo pipefail\n"
        f"KIT_DIR='{root}'\n"
        "if ! command -v labwc >/dev/null 2>&1; then\n"
        "  echo 'Install labwc first: sudo apt update && sudo apt install -y labwc'\n"
        "  exit 1\n"
        "fi\n"
        "mkdir -p \"$HOME/.config/gem-wayland/labwc\" \"$HOME/.config/systemd/user\"\n"
        "cp -f \"$KIT_DIR/labwc/rc.xml\" \"$KIT_DIR/labwc/autostart\" \"$HOME/.config/gem-wayland/labwc/\"\n"
        "chmod +x \"$HOME/.config/gem-wayland/labwc/autostart\"\n"
        "cp -f \"$KIT_DIR/systemd-user/gem-symbiote-watchdog.service\" \"$HOME/.config/systemd/user/\"\n"
        "echo 'Staged user config. To register login session alongside Ubuntu:'\n"
        "echo \"  sudo cp '$KIT_DIR/gem.desktop' /usr/share/wayland-sessions/gem.desktop\"\n"
        "echo 'To test safely nested inside Ubuntu first:'\n"
        "echo '  labwc -C \"$HOME/.config/gem-wayland/labwc\"'\n"
    )
    inst_path = root / "install_gem_wayland_session.sh"
    inst_path.write_text(installer, encoding="utf-8")
    inst_path.chmod(0o755)

    files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
    return {
        "contract": LINUX_SYMBIOTE_CONTRACT,
        "kit_dir": str(root),
        "files": files,
        "ubuntu_fallback_preserved": True,
        "sha384": canonical_sha384_hex({"files": files, "desktop": desktop_entry}),
    }


def set_audio_volume(volume_pct: int) -> dict[str, Any]:
    """Adjust PipeWire default audio sink volume safely (0..120%)."""
    wp = shutil.which("wpctl")
    if not wp:
        return {"ok": False, "error": "wpctl_not_installed"}
    clamped = max(0, min(120, int(volume_pct)))
    res = subprocess.run([wp, "set-volume", "@DEFAULT_AUDIO_SINK@", f"{clamped}%"], capture_output=True, text=True, timeout=2.0, check=False)
    return {"ok": res.returncode == 0, "volume_pct": clamped}


def toggle_audio_mute(*, target: str = "sink") -> dict[str, Any]:
    """Toggle PipeWire mute on @DEFAULT_AUDIO_SINK@ or @DEFAULT_AUDIO_SOURCE@."""
    wp = shutil.which("wpctl")
    if not wp:
        return {"ok": False, "error": "wpctl_not_installed"}
    node = "@DEFAULT_AUDIO_SOURCE@" if target == "mic" else "@DEFAULT_AUDIO_SINK@"
    res = subprocess.run([wp, "set-mute", node, "toggle"], capture_output=True, text=True, timeout=2.0, check=False)
    return {"ok": res.returncode == 0, "target": node}


def send_desktop_notification(title: str, body: str, *, urgency: str = "normal") -> dict[str, Any]:
    """Emit a standard org.freedesktop.Notifications message via notify-send or gdbus."""
    clean_t = str(title or "GEM OS").replace("\u2014", " - ")[:120]
    clean_b = str(body or "").replace("\u2014", " - ")[:400]
    urg = urgency if urgency in ("low", "normal", "critical") else "normal"
    ns = shutil.which("notify-send")
    if ns:
        res = subprocess.run(
            [ns, "-a", "Nuclide Research ||| GEM OS", "-u", urg, clean_t, clean_b],
            capture_output=True, text=True, timeout=3.0, check=False,
        )
        return {"ok": res.returncode == 0, "backend": "notify-send", "title": clean_t}
    gb = shutil.which("gdbus")
    if gb:
        res = subprocess.run(
            [
                gb, "call", "--session",
                "--dest", "org.freedesktop.Notifications",
                "--object-path", "/org/freedesktop/Notifications",
                "--method", "org.freedesktop.Notifications.Notify",
                "GEM OS", "0", "", clean_t, clean_b, "[]", "{}", "4000",
            ],
            capture_output=True, text=True, timeout=3.0, check=False,
        )
        return {"ok": res.returncode == 0, "backend": "gdbus", "title": clean_t}
    return {"ok": False, "backend": "none", "error": "no_notification_client"}


def launch_linux_desktop_app(
    desktop_id: str,
    *,
    dry_run: bool = False,
    spine: GemUnifiedSpine | None = None,
) -> dict[str, Any]:
    """Launch an installed Linux .desktop app cleanly (zero shell=True)."""
    apps = discover_linux_desktop_apps(limit=500)
    match = next((a for a in apps if a.desktop_id == desktop_id or a.name.lower() == desktop_id.lower()), None)
    if match is None:
        return {"ok": False, "error": f"desktop_app_not_found:{desktop_id}"}
    argv = shlex.split(match.exec_cmd)
    if not argv:
        return {"ok": False, "error": "empty_exec_cmd"}
    if dry_run:
        return {"ok": True, "dry_run": True, "desktop_id": match.desktop_id, "name": match.name, "argv": argv}
    try:
        proc = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        if spine is not None:
            spine.publish(
                CHAN_LINUX_SYMBIOTE,
                OP_TELEMETRY,
                f"Launched Linux app {match.name} ({match.desktop_id}, PID {proc.pid})",
                data={"desktop_id": match.desktop_id, "pid": proc.pid},
            )
        return {"ok": True, "desktop_id": match.desktop_id, "name": match.name, "pid": proc.pid, "argv": argv}
    except OSError as exc:
        return {"ok": False, "desktop_id": match.desktop_id, "error": str(exc)}


def list_open_toplevel_windows() -> dict[str, Any]:
    """List open desktop toplevel windows via wlr-foreign-toplevel / wmctrl / xprop (graceful fallback)."""
    windows: list[dict[str, str]] = []
    backend = "none"
    if shutil.which("lswt"):
        out = _run_quick(["lswt"], timeout=1.5)
        backend = "wlr-foreign-toplevel(lswt)"
        for ln in out.splitlines():
            if ln.strip():
                windows.append({"title": ln.strip()[:120]})
    elif shutil.which("wmctrl"):
        out = _run_quick(["wmctrl", "-lx"], timeout=1.5)
        backend = "wmctrl"
        for ln in out.splitlines():
            parts = ln.split(None, 4)
            if len(parts) >= 5:
                windows.append({"id": parts[0], "app": parts[2], "title": parts[4][:120]})
    return {"backend": backend, "count": len(windows), "windows": windows[:40]}


def verify_ebpf_lsm_policy_lease(
    *,
    spine: GemUnifiedSpine | None = None,
    lease_path: str | Path | None = None,
) -> dict[str, Any]:
    """Verify kernel BPF-LSM availability, syntax-check gem_ebpf_lsm_gate.bpf.c, and seal policy lease."""
    dials = sample_linux_hardware_dials()
    ksec = dials["kernel_security"]
    gcc = shutil.which("gcc")
    clang = shutil.which("clang")
    host_syntax_ok = False
    bpf_compile_ok: bool | None = None
    if gcc and EBPF_LSM_SRC.is_file():
        r = subprocess.run(
            [gcc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-fsyntax-only", str(EBPF_LSM_SRC)],
            capture_output=True, text=True, timeout=5.0, check=False,
        )
        host_syntax_ok = r.returncode == 0
    if clang and EBPF_LSM_SRC.is_file():
        r2 = subprocess.run(
            [clang, "-O2", "-target", "bpf", "-fsyntax-only", str(EBPF_LSM_SRC)],
            capture_output=True, text=True, timeout=5.0, check=False,
        )
        bpf_compile_ok = r2.returncode == 0

    active_spine = spine or GemUnifiedSpine()
    st_gem = active_spine.ring.heartbeat(0)
    st_linux = active_spine.ring.heartbeat(1)
    lp = Path(lease_path) if lease_path is not None else DEFAULT_EBPF_LEASE_PATH
    lp.parent.mkdir(parents=True, exist_ok=True)
    lease_doc: dict[str, Any] = {
        "contract": LINUX_SYMBIOTE_CONTRACT,
        "timestamp_utc": int(time.time()),
        "bpf_lsm_kernel_active": bool(ksec["bpf_lsm_active"]),
        "landlock_kernel_active": bool(ksec["landlock_active"]),
        "bpftool_present": bool(ksec["bpftool_present"]),
        "ebpf_source_present": EBPF_LSM_SRC.is_file(),
        "gcc_host_shim_syntax_ok": host_syntax_ok,
        "clang_bpf_compile_ok": bpf_compile_ok,
        "lease_state_gem": st_gem,
        "lease_state_linux": st_linux,
        "fail_closed_invariant": "unmanaged_host_pass=True; enrolled_cgroup_expired_lease=-EPERM",
        "lease_path": str(lp),
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    lease_doc["lease_sha384"] = canonical_sha384_hex(lease_doc)
    tmp = lp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(lease_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, lp)
    return lease_doc


def run_symbiotic_watchdog(
    *,
    spine: GemUnifiedSpine | None = None,
    interval_s: float = 5.0,
    max_ticks: int = 1,
    emit_to_session: bool = False,
) -> dict[str, Any]:
    """Run mutual GEM/Linux liveness heartbeat loop (supports systemd Type=notify WatchdogSec=15)."""
    active_spine = spine or GemUnifiedSpine()
    sd_notify = shutil.which("systemd-notify")
    if sd_notify and os.environ.get("NOTIFY_SOCKET"):
        subprocess.run([sd_notify, "--ready", "--status=GEM Symbiotic Watchdog active"], check=False, timeout=2.0)

    ticks = 0
    last_rec: dict[str, Any] = {}
    while max_ticks <= 0 or ticks < max_ticks:
        st_g = active_spine.ring.heartbeat(0)
        st_l = active_spine.ring.heartbeat(1)
        last_rec = active_spine.publish(
            CHAN_LINUX_SYMBIOTE,
            OP_HEARTBEAT,
            f"Symbiotic watchdog tick {ticks + 1}: GEM={st_g} Linux={st_l}",
            data={"gem_lease": st_g, "linux_lease": st_l, "tick": ticks + 1},
            emit_to_session=emit_to_session and (ticks == 0),
        )
        if sd_notify and os.environ.get("NOTIFY_SOCKET"):
            subprocess.run([sd_notify, "WATCHDOG=1"], check=False, timeout=2.0)
        ticks += 1
        if max_ticks > 0 and ticks >= max_ticks:
            break
        time.sleep(max(0.2, float(interval_s)))

    return {
        "ok": True,
        "ticks": ticks,
        "lease_state_gem": active_spine.ring.heartbeat(0),
        "lease_state_linux": active_spine.ring.heartbeat(1),
        "last_seq": last_rec.get("seq"),
        "last_sha384": str(last_rec.get("entry_sha384", ""))[:24],
    }


def launch_nested_gem_session(
    *,
    kit_dir: str | Path | None = None,
    resolution: str = "1440x900",
    dry_run: bool = False,
    smoke_seconds: float = 0.0,
    launch_gem: bool = True,
    display_num: int = 97,
) -> dict[str, Any]:
    """Launch a zero-risk nested GEM OS window inside Ubuntu (labwc preferred, Xephyr fallback)."""
    kdir = Path(kit_dir) if kit_dir is not None else (Path.home() / ".local" / "share" / "gem-wayland-kit")
    kit = generate_wayland_session_kit(kdir)
    labwc_bin = shutil.which("labwc")
    xephyr_bin = shutil.which("Xephyr")
    disp_str = f":{int(display_num)}"
    x_sock = Path(f"/tmp/.X11-unix/X{int(display_num)}")
    gem_bin = Path("/home/cowboy/bin/gem-dashboard")

    if labwc_bin:
        backend = "labwc"
        cmd = [labwc_bin, "-C", str(kdir / "labwc")]
    elif xephyr_bin:
        backend = "Xephyr"
        cmd = [
            xephyr_bin,
            disp_str,
            "-screen", str(resolution),
            "-title", "Nuclide Research ||| GEM OS Nested Session",
            "-ac",
        ]
    else:
        return {
            "ok": False,
            "backend": "none",
            "kit_dir": str(kdir),
            "error": "Neither labwc nor Xephyr is installed; install labwc via apt to run nested Wayland.",
            "ubuntu_fallback_preserved": True,
        }

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "backend": backend,
            "display": disp_str if backend == "Xephyr" else "wayland-nested",
            "cmd": cmd,
            "launch_gem": bool(launch_gem and gem_bin.is_file()),
            "kit_dir": str(kdir),
            "kit_sha384": kit["sha384"][:24],
            "ubuntu_fallback_preserved": True,
            "labwc_installed": bool(labwc_bin),
            "xephyr_installed": bool(xephyr_bin),
        }

    if smoke_seconds > 0.0:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + min(5.0, max(0.5, float(smoke_seconds)))
        x_sock_ready = False
        while time.monotonic() < deadline:
            if backend == "Xephyr" and x_sock.exists():
                x_sock_ready = True
            if proc.poll() is not None:
                break
            time.sleep(0.1)
        alive = proc.poll() is None
        rc = None if alive else proc.returncode
        if alive:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        return {
            "ok": alive and (x_sock_ready if backend == "Xephyr" else True),
            "smoke_test": True,
            "backend": backend,
            "display": disp_str if backend == "Xephyr" else "wayland-nested",
            "x_socket_ready": x_sock_ready,
            "cmd": cmd,
            "alive_during_smoke": alive,
            "exit_rc": rc,
            "kit_dir": str(kdir),
            "ubuntu_fallback_preserved": True,
        }

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    gem_pid = None
    if backend == "Xephyr" and launch_gem and gem_bin.is_file():
        wait_end = time.monotonic() + 2.5
        while time.monotonic() < wait_end and not x_sock.exists() and proc.poll() is None:
            time.sleep(0.1)
        if x_sock.exists() and proc.poll() is None:
            child_env = dict(os.environ)
            child_env["DISPLAY"] = disp_str
            child_env.pop("WAYLAND_DISPLAY", None)
            child_env["GDK_BACKEND"] = "x11"
            gem_proc = subprocess.Popen(
                [str(gem_bin)],
                env=child_env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            gem_pid = gem_proc.pid
    return {
        "ok": True,
        "backend": backend,
        "display": disp_str if backend == "Xephyr" else "wayland-nested",
        "pid": proc.pid,
        "gem_pid": gem_pid,
        "cmd": cmd,
        "kit_dir": str(kdir),
        "ubuntu_fallback_preserved": True,
    }


def publish_symbiote_to_spine(spine: GemUnifiedSpine | None = None) -> dict[str, Any]:
    dials = sample_linux_hardware_dials()
    apps = discover_linux_desktop_apps(limit=500)
    summary = {
        "dials": dials,
        "linux_desktop_app_count": len(apps),
        "sample_apps": [a.name for a in apps[:8]],
    }
    if spine is not None:
        spine.ring.heartbeat(1)  # Linux host domain heartbeat
        spine.publish(
            CHAN_LINUX_SYMBIOTE,
            OP_TELEMETRY,
            f"Linux Symbiote: {len(apps)} XDG apps, BPF-LSM={dials['kernel_security']['bpf_lsm_active']}",
            data={
                "app_count": len(apps),
                "bpf_lsm": dials["kernel_security"]["bpf_lsm_active"],
                "landlock": dials["kernel_security"]["landlock_active"],
                "battery_pct": dials["power"]["battery_pct"],
            },
            index_in_knowledgeset=True,
        )
    return summary


__all__ = [
    "DEFAULT_EBPF_LEASE_PATH",
    "EBPF_LSM_SRC",
    "LINUX_SYMBIOTE_CONTRACT",
    "LinuxDesktopApp",
    "discover_linux_desktop_apps",
    "generate_wayland_session_kit",
    "launch_linux_desktop_app",
    "launch_nested_gem_session",
    "list_open_toplevel_windows",
    "publish_symbiote_to_spine",
    "run_symbiotic_watchdog",
    "sample_linux_hardware_dials",
    "send_desktop_notification",
    "set_audio_volume",
    "toggle_audio_mute",
    "verify_ebpf_lsm_policy_lease",
]
