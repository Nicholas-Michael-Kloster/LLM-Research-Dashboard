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
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any

from .gem_unified_spine import (
    CHAN_LINUX_SYMBIOTE,
    CONSTITUTIONAL_FLAGS,
    GemUnifiedSpine,
    OP_TELEMETRY,
    canonical_sha384_hex,
)

LINUX_SYMBIOTE_CONTRACT = "gem-linux-wayland-symbiote/v1.0"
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

    compositors = {c: bool(shutil.which(c)) for c in ("labwc", "sway", "cage", "weston", "gnome-shell")}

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
        "Type=simple\n"
        "ExecStart=/home/cowboy/security-tools/bin/python3 -m caustic.cli unify-status --heartbeat\n"
        "Restart=always\n"
        "RestartSec=0.2\n\n"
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
    "LINUX_SYMBIOTE_CONTRACT",
    "LinuxDesktopApp",
    "discover_linux_desktop_apps",
    "generate_wayland_session_kit",
    "publish_symbiote_to_spine",
    "sample_linux_hardware_dials",
]
