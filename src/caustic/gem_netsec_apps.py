"""Cisco & Fortinet Enterprise VPNs, Free Security Tools & Private BYOI Appliance Lab for GEM OS.

Provides unified, license-clean enterprise networking and firewall tooling inside GEM:
  1. Free Enterprise VPN Integration:
       - Cisco AnyConnect / ASA SSL-VPN via OpenConnect (LGPL) or host Cisco Secure Client.
       - Fortinet FortiGate SSL-VPN via OpenConnect (`--protocol=fortinet`), OpenFortiVPN (GPL),
         or official free Fortinet FortiClient VPN Linux client.
       - Persistent non-secret gateway profiles (`~/.config/caustic/netsec_vpn_profiles.json`,
         mode 0600, never persisting plaintext passwords) with 1-click GEM Terminal launch
         or NetworkManager profile registration.
  2. Free Firewall Simulators & Public Threat Intelligence:
       - Cisco Packet Tracer (free via Cisco Networking Academy, simulates Cisco ASA firewalls).
       - Cisco Talos Intelligence, Cisco DevNet Always-On Sandboxes, FortiGuard Labs, and
         Fortinet Documentation inside GEM's isolated WebKit2GTK Browser.
  3. Private Bring-Your-Own-Image (BYOI) Appliance Lab:
       - Zero vendor firmware or copyrighted binaries are bundled in GEM.
       - Users point to their own local folder or authenticated `rclone` remote (e.g. Google Drive)
         to inspect SHA-384 digests and binary header signatures of FortiGate-VM / FortiFirewall-VM / Cisco ASAv
         `.qcow2` images and Cisco ASA `.bin` images.
       - Boots user-supplied `.qcow2` virtual firewalls inside an isolated copy-on-write QEMU/KVM
         overlay with strictly loopback-only (`127.0.0.1`) port forwards so base images are never
         mutated and lab appliances are never exposed to the LAN.

Strict theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import tempfile
import threading
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

NETSEC_LAB_CONTRACT: str = "gem-netsec-lab/v1.0"

BYOI_ZERO_REDISTRIBUTION_NOTICE: str = (
    "GEM bundles zero proprietary vendor firmware or copyrighted binaries. "
    "Cisco ASA firmware (.bin / ASAv) requires a Cisco Smart Account, and Fortinet FortiGate-VM "
    "evaluation images require a free FortiCloud account. Supply your own local files or pull "
    "from your own authenticated rclone remote into private local storage; QEMU/KVM runs strictly "
    "against copy-on-write overlays with loopback-only (127.0.0.1) port forwards."
)

DEFAULT_NETSEC_CONFIG_DIR: Path = Path.home() / ".config" / "caustic"
DEFAULT_VPN_PROFILES_PATH: Path = DEFAULT_NETSEC_CONFIG_DIR / "netsec_vpn_profiles.json"
DEFAULT_NETLAB_CONFIG_PATH: Path = DEFAULT_NETSEC_CONFIG_DIR / "netlab_config.json"
DEFAULT_NETLAB_DATA_DIR: Path = Path.home() / ".local" / "share" / "caustic" / "netlab"
DEFAULT_NETLAB_IMAGES_DIR: Path = DEFAULT_NETLAB_DATA_DIR / "images"
DEFAULT_NETLAB_OVERLAYS_DIR: Path = DEFAULT_NETLAB_DATA_DIR / "overlays"

_HOST_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")
_IPV6_RE = re.compile(r"^[0-9A-Fa-f:]{2,45}$")
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.@:+/-]{1,128}$")
_CERT_PIN_RE = re.compile(r"^(?:pin-sha256:)?[A-Za-z0-9+/=:-]{16,128}$")
_PROFILE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

SUPPORTED_IMAGE_SUFFIXES: frozenset[str] = frozenset({
    ".qcow2",
    ".bin",
    ".ova",
    ".vmdk",
    ".img",
    ".iso",
})

# Strictly theme-neutral GTK3 CSS: zero `background-color` and zero hardcoded surface hexes.
NETSEC_LAB_CSS: str = """
.gem-netsec-root {
    padding: 10px 12px;
}
.gem-netsec-hero {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.32);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.13), alpha(#EC4899, 0.10));
}
.gem-netsec-title {
    font-size: 16px;
    font-weight: 700;
}
.gem-netsec-sub {
    font-size: 12px;
    opacity: 0.84;
}
.gem-netsec-tab {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-netsec-tab:hover {
    border-color: alpha(#60A5FA, 0.55);
    background: alpha(#3B82F6, 0.12);
}
.gem-netsec-tab-active {
    border-color: alpha(#EC4899, 0.52);
    background: alpha(#EC4899, 0.16);
}
.gem-netsec-card {
    padding: 11px 13px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-netsec-card:hover {
    border-color: alpha(#60A5FA, 0.42);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-netsec-badge {
    font-family: monospace;
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.20);
}
.gem-netsec-badge-ok {
    border-color: alpha(#3B82F6, 0.55);
    color: #60A5FA;
}
.gem-netsec-badge-warn {
    border-color: alpha(#EC4899, 0.55);
    color: #F472B6;
}
.gem-netsec-btn {
    padding: 5px 11px;
    border-radius: 8px;
    border: 1px solid alpha(#3B82F6, 0.48);
    background: alpha(#3B82F6, 0.16);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-netsec-btn:hover {
    background: alpha(#3B82F6, 0.26);
}
.gem-netsec-btn-pink {
    padding: 5px 11px;
    border-radius: 8px;
    border: 1px solid alpha(#EC4899, 0.50);
    background: alpha(#EC4899, 0.16);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-netsec-btn-pink:hover {
    background: alpha(#EC4899, 0.26);
}
.gem-netsec-btn-ghost {
    padding: 5px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-netsec-btn-ghost:hover {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(@theme_fg_color, 0.06);
}
.gem-netsec-mono {
    font-family: monospace;
    font-size: 11px;
}
"""


@dataclass(frozen=True)
class FreeNetSecToolSpec:
    """Declarative free Cisco or Fortinet tool / web portal entry."""

    tool_id: str
    vendor: str  # "Cisco" | "Fortinet" | "Open Source"
    title: str
    kind: str  # "vpn" | "simulator" | "intel" | "docs"
    license_note: str
    description: str
    url: str
    local_bins: tuple[str, ...] = ()
    install_hint: str = ""


FREE_NETSEC_TOOLS: tuple[FreeNetSecToolSpec, ...] = (
    FreeNetSecToolSpec(
        tool_id="cisco_vpn",
        vendor="Cisco",
        title="Cisco ASA / AnyConnect VPN (OpenConnect)",
        kind="vpn",
        license_note="Free (LGPLv2.1 OpenConnect / Official Cisco Secure Client)",
        description="Connect to Cisco ASA, Firepower (FTD), and AnyConnect / Secure Client SSL-VPN gateways.",
        url="https://www.infradead.org/openconnect/",
        local_bins=(
            "/opt/cisco/secureclient/bin/vpnui",
            "/opt/cisco/anyconnect/bin/vpnui",
            "openconnect",
        ),
        install_hint="sudo apt install openconnect network-manager-openconnect network-manager-openconnect-gnome",
    ),
    FreeNetSecToolSpec(
        tool_id="forticlient_vpn",
        vendor="Fortinet",
        title="FortiClient VPN & OpenFortiVPN",
        kind="vpn",
        license_note="Free (Official FortiClient VPN-Only Linux .deb / GPL OpenFortiVPN / OpenConnect)",
        description="Connect to Fortinet FortiGate SSL-VPN and IPsec tunnels via FortiClient, OpenFortiVPN, or OpenConnect (--protocol=fortinet).",
        url="https://www.fortinet.com/support/product-downloads#vpn",
        local_bins=(
            "forticlient",
            "/opt/forticlient/gui/FortiClient-linux-x64/FortiClient",
            "openfortivpn",
            "openconnect",
        ),
        install_hint="sudo apt install openfortivpn   # or install official free .deb from fortinet.com/support/product-downloads",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_packet_tracer",
        vendor="Cisco",
        title="Cisco Packet Tracer (ASA Firewall Lab)",
        kind="simulator",
        license_note="Free download via Cisco Networking Academy (NetAcad)",
        description="Official Cisco desktop simulator including Cisco ASA 5505/5506-X firewalls, routers, switches, and packet inspection.",
        url="https://www.netacad.com/cisco-packet-tracer",
        local_bins=("packettracer", "/opt/pt/packettracer"),
        install_hint="Download Ubuntu 64-bit .deb from netacad.com, then run: sudo apt install ./CiscoPacketTracer_*_Ubuntu_64bit.deb",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_webex",
        vendor="Cisco",
        title="Cisco Webex (Meetings & Messaging)",
        kind="collab",
        license_note="Free Official Linux .deb & Web App",
        description="Official Cisco Webex video meetings, messaging, and calling client (native Ubuntu .deb or instant isolated GEM Browser web app).",
        url="https://web.webex.com/",
        local_bins=("/opt/Webex/bin/CiscoCollabHost", "webex"),
        install_hint="Download Linux (.DEB) from https://www.webex.com/downloads.html then run: sudo apt install ./Webex.deb",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_cml",
        vendor="Cisco",
        title="Cisco Modeling Labs (CML Free - 5-Node Server)",
        kind="server",
        license_note="Free 5-node tier via Cisco Learning Network (BYOI KVM/OVA)",
        description="Run multi-node Cisco IOSv, NX-OS, and Linux topologies on local VT-x KVM virtualization or connect to your CML server.",
        url="https://www.cisco.com/go/cml",
        local_bins=("qemu-system-x86_64",),
        install_hint="Register free Cisco CCO ID at learningnetwork.cisco.com for CML Free OVA/QCOW2, then boot in GEM Server Rack / BYOI KVM.",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_meraki",
        vendor="Cisco",
        title="Cisco Meraki Dashboard",
        kind="cloud",
        license_note="Free Trial / Live Sandbox Portal",
        description="Cisco Meraki cloud-managed switching, wireless APs, MX security appliances, and SD-WAN telemetry.",
        url="https://dashboard.meraki.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_duo",
        vendor="Cisco",
        title="Cisco Duo Security",
        kind="security",
        license_note="Free Tier (up to 10 users)",
        description="Cisco Duo zero-trust MFA, hardware key enrollment, and device-trust administration console.",
        url="https://admin.duosecurity.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_umbrella",
        vendor="Cisco",
        title="Cisco Umbrella",
        kind="security",
        license_note="Cloud DNS Security & Firewall Portal",
        description="Cisco Umbrella recursive DNS security, cloud firewall policy management, and domain threat blocking.",
        url="https://dashboard.umbrella.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_thousandeyes",
        vendor="Cisco",
        title="Cisco ThousandEyes",
        kind="telemetry",
        license_note="Free Trial / Global Internet Telemetry",
        description="Cisco ThousandEyes BGP path visualization, cloud outage tracking, and synthetic endpoint telemetry.",
        url="https://app.thousandeyes.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_u",
        vendor="Cisco",
        title="Cisco U. Learning",
        kind="docs",
        license_note="Free Starter Tracks & Labs",
        description="Official Cisco engineering platform for CCNA, CCNP, CCIE, cybersecurity, and network automation labs.",
        url="https://u.cisco.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_talos",
        vendor="Cisco",
        title="Cisco Talos Intelligence",
        kind="intel",
        license_note="Free Public Portal",
        description="Cisco Talos IP/domain reputation lookup, vulnerability reports, Snort advisories, and threat research.",
        url="https://talosintelligence.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="cisco_devnet",
        vendor="Cisco",
        title="Cisco DevNet Sandbox",
        kind="simulator",
        license_note="Free Always-On Labs",
        description="Free cloud-hosted Cisco IOS-XE, ASA, NX-OS, and security API sandboxes without local firmware downloads.",
        url="https://devnetsandbox.cisco.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="fortiguard_labs",
        vendor="Fortinet",
        title="FortiGuard Labs & PSIRT",
        kind="intel",
        license_note="Free Public Portal",
        description="Fortinet PSIRT security advisories, CVE tracker, IPS/AV encyclopedia, and URL threat lookup.",
        url="https://www.fortiguard.com/",
    ),
    FreeNetSecToolSpec(
        tool_id="fortinet_docs",
        vendor="Fortinet",
        title="Fortinet Docs Library",
        kind="docs",
        license_note="Free Official Documentation",
        description="Official FortiOS, FortiGate, FortiFirewall, FortiClient, and FortiManager CLI and admin guides.",
        url="https://docs.fortinet.com/",
    ),
)

FREE_NETSEC_TOOL_BY_ID: dict[str, FreeNetSecToolSpec] = {t.tool_id: t for t in FREE_NETSEC_TOOLS}


@dataclass(frozen=True)
class EnterpriseVpnProfile:
    """Non-secret saved Cisco or Fortinet VPN gateway profile (zero passwords stored)."""

    profile_id: str
    name: str
    vendor: str  # "cisco_anyconnect" | "fortinet_ssl"
    gateway: str
    port: int = 443
    username: str = ""
    authgroup: str = ""
    servercert: str = ""
    client_backend: str = "openconnect"  # "openconnect" | "openfortivpn" | "forticlient" | "cisco_secure_client"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ApplianceImageInfo:
    """Read-only inspection receipt for a local BYOI Cisco or Fortinet image."""

    path: str
    filename: str
    size_bytes: int
    vendor: str  # "Cisco" | "Fortinet" | "Unknown"
    product: str  # e.g. "FortiGate-VM (KVM)", "FortiFirewall-VM (KVM)", "Cisco ASA (LINA)", "Cisco ASAv (KVM)"
    image_format: str  # "qcow2" | "elf_bin" | "ova" | "vmdk" | "iso" | "binary"
    bootable_kvm: bool
    qcow2_version: int = 0
    qcow2_virtual_size_bytes: int = 0
    detected_version: str = ""
    sha384: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _is_airgap_active() -> bool:
    try:
        from .gem_defense_security import is_airgap_enabled

        return bool(is_airgap_enabled())
    except Exception:
        return False


def _atomic_write_json_0600(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, ensure_ascii=True).encode("utf-8") + b"\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(str(tmp_path), 0o600)
        os.replace(str(tmp_path), str(path))
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


def validate_vpn_gateway(gateway: str) -> tuple[bool, str]:
    """Validate VPN gateway hostname or IP address strictly (blocks shell metacharacters & flags)."""
    raw = str(gateway or "").strip()
    if not raw:
        return False, "Gateway host is required."
    if raw.startswith("-"):
        return False, "Gateway cannot start with '-'."
    # Strip optional https:// prefix cleanly
    if "://" in raw:
        scheme, rest = raw.split("://", 1)
        if scheme.lower() != "https":
            return False, "Only HTTPS VPN gateways are supported."
        raw = rest.split("/", 1)[0]
    host = raw.strip("[]")
    if ":" in host and not _IPV6_RE.fullmatch(host):
        host = host.rsplit(":", 1)[0]
    if _HOST_RE.fullmatch(host) or _IPV6_RE.fullmatch(host):
        return True, host
    return False, f"Invalid VPN gateway host: {gateway!r}"


def normalize_vpn_port(port: Any, default: int = 443) -> int:
    try:
        p = int(port)
    except (TypeError, ValueError):
        return default
    if 1 <= p <= 65535:
        return p
    return default


def _sanitize_profile_token(value: str, *, allow_empty: bool = True) -> tuple[bool, str]:
    s = str(value or "").strip()
    if not s:
        return (True, "") if allow_empty else (False, "Value cannot be empty.")
    if s.startswith("-"):
        return False, f"Field value cannot start with '-': {s!r}"
    if not _SAFE_TOKEN_RE.fullmatch(s):
        return False, f"Field contains unsupported characters: {s!r}"
    return True, s


def _sanitize_cert_pin(value: str) -> tuple[bool, str]:
    s = str(value or "").strip()
    if not s:
        return True, ""
    if s.startswith("-") or not _CERT_PIN_RE.fullmatch(s):
        return False, "Invalid certificate pin format (use pin-sha256:<hash> or hex fingerprint)."
    return True, s


def slugify_profile_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "_", str(name or "").strip().lower()).strip("_-")
    if not slug or not slug[0].isalnum():
        slug = f"vpn_{slug}" if slug else "vpn_profile"
    return slug[:48]


# ---------------------------------------------------------------------------
# Environment Probing (Cisco / Fortinet / QEMU-KVM / rclone / Firewall)
# ---------------------------------------------------------------------------


def _find_binary(candidates: Sequence[str]) -> str:
    for cand in candidates:
        if not cand:
            continue
        if cand.startswith("/"):
            p = Path(cand)
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
        else:
            found = shutil.which(cand)
            if found:
                return found
    return ""


def probe_netsec_environment() -> dict[str, Any]:
    """Detect installed Cisco, Fortinet, OpenConnect, QEMU/KVM, and rclone tools without launching."""
    openconnect_bin = _find_binary(("openconnect", "/usr/sbin/openconnect"))
    openfortivpn_bin = _find_binary(("openfortivpn",))
    forticlient_bin = _find_binary((
        "forticlient",
        "/usr/bin/forticlient",
        "/opt/forticlient/gui/FortiClient-linux-x64/FortiClient",
    ))
    cisco_sc_bin = _find_binary((
        "/opt/cisco/secureclient/bin/vpnui",
        "/opt/cisco/anyconnect/bin/vpnui",
        "vpnui",
    ))
    cisco_sc_cli = _find_binary((
        "/opt/cisco/secureclient/bin/vpn",
        "/opt/cisco/anyconnect/bin/vpn",
    ))
    packettracer_bin = _find_binary(("packettracer", "/opt/pt/packettracer"))
    qemu_bin = _find_binary(("qemu-system-x86_64",))
    qemu_img_bin = _find_binary(("qemu-img",))
    rclone_bin = _find_binary(("rclone",))
    nmcli_bin = _find_binary(("nmcli",))
    ufw_bin = _find_binary(("ufw", "/usr/sbin/ufw"))

    kvm_device = Path("/dev/kvm")
    kvm_accessible = kvm_device.exists() and os.access(kvm_device, os.R_OK | os.W_OK)

    nm_openconnect_plugin = (
        Path("/usr/lib/NetworkManager/VPN/nm-openconnect-service.name").is_file()
        or Path("/usr/lib/x86_64-linux-gnu/NetworkManager/libnm-vpn-plugin-openconnect.so").is_file()
    )
    nm_fortisslvpn_plugin = (
        Path("/usr/lib/NetworkManager/VPN/nm-fortisslvpn-service.name").is_file()
        or Path("/usr/lib/x86_64-linux-gnu/NetworkManager/libnm-vpn-plugin-fortisslvpn.so").is_file()
    )

    return {
        "contract": NETSEC_LAB_CONTRACT,
        "probed_at": _utc_now_iso(),
        "airgap_active": _is_airgap_active(),
        "cisco": {
            "openconnect": openconnect_bin,
            "secure_client_gui": cisco_sc_bin,
            "secure_client_cli": cisco_sc_cli,
            "packet_tracer": packettracer_bin,
            "nm_openconnect_plugin": nm_openconnect_plugin,
            "ready_for_asa_vpn": bool(openconnect_bin or cisco_sc_bin),
        },
        "fortinet": {
            "forticlient_gui": forticlient_bin,
            "openfortivpn": openfortivpn_bin,
            "openconnect_fortinet": openconnect_bin,
            "nm_fortisslvpn_plugin": nm_fortisslvpn_plugin,
            "ready_for_fortigate_vpn": bool(forticlient_bin or openfortivpn_bin or openconnect_bin),
        },
        "kvm_lab": {
            "qemu_x86_64": qemu_bin,
            "qemu_img": qemu_img_bin,
            "kvm_accel": kvm_accessible,
            "rclone": rclone_bin,
            "ready_for_qcow2": bool(qemu_bin and qemu_img_bin),
        },
        "host": {
            "nmcli": nmcli_bin,
            "ufw": ufw_bin,
        },
        "byoi_notice": BYOI_ZERO_REDISTRIBUTION_NOTICE,
        "constitutional": constitutional_metadata(),
    }


# ---------------------------------------------------------------------------
# Enterprise VPN Profile Store & Safe Command Builders
# ---------------------------------------------------------------------------


def load_enterprise_vpn_profiles(path: Path | None = None) -> list[EnterpriseVpnProfile]:
    p = Path(path or DEFAULT_VPN_PROFILES_PATH)
    if not p.is_file():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    items = raw.get("profiles") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    out: list[EnterpriseVpnProfile] = []
    seen: set[str] = set()
    for rec in items:
        if not isinstance(rec, Mapping):
            continue
        pid = str(rec.get("profile_id") or "").strip().lower()
        name = str(rec.get("name") or "").strip()[:64]
        vendor = str(rec.get("vendor") or "cisco_anyconnect").strip().lower()
        if vendor not in ("cisco_anyconnect", "fortinet_ssl"):
            continue
        ok_gw, gw = validate_vpn_gateway(str(rec.get("gateway") or ""))
        if not ok_gw or not name:
            continue
        if not _PROFILE_ID_RE.fullmatch(pid):
            pid = slugify_profile_id(name)
        if pid in seen:
            continue
        seen.add(pid)
        ok_u, uname = _sanitize_profile_token(str(rec.get("username") or ""))
        ok_g, agroup = _sanitize_profile_token(str(rec.get("authgroup") or ""))
        ok_c, cert = _sanitize_cert_pin(str(rec.get("servercert") or ""))
        backend = str(rec.get("client_backend") or "openconnect").strip().lower()
        if backend not in ("openconnect", "openfortivpn", "forticlient", "cisco_secure_client"):
            backend = "openconnect"
        out.append(
            EnterpriseVpnProfile(
                profile_id=pid,
                name=name,
                vendor=vendor,
                gateway=gw,
                port=normalize_vpn_port(rec.get("port"), 443),
                username=uname if ok_u else "",
                authgroup=agroup if ok_g else "",
                servercert=cert if ok_c else "",
                client_backend=backend,
            )
        )
    out.sort(key=lambda x: (x.vendor, x.name.lower()))
    return out


def save_enterprise_vpn_profile(
    *,
    name: str,
    vendor: str,
    gateway: str,
    port: int = 443,
    username: str = "",
    authgroup: str = "",
    servercert: str = "",
    client_backend: str = "openconnect",
    profiles_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and save a non-secret Cisco or Fortinet VPN gateway profile (mode 0600)."""
    clean_name = str(name or "").strip()[:64]
    if not clean_name:
        return {"ok": False, "error": "Profile name is required."}
    v = str(vendor or "").strip().lower()
    if v not in ("cisco_anyconnect", "fortinet_ssl"):
        return {"ok": False, "error": f"Unsupported VPN vendor: {vendor!r}"}
    ok_gw, gw_or_err = validate_vpn_gateway(gateway)
    if not ok_gw:
        return {"ok": False, "error": gw_or_err}
    ok_u, uname = _sanitize_profile_token(username)
    if not ok_u:
        return {"ok": False, "error": f"Invalid username: {uname}"}
    ok_g, agroup = _sanitize_profile_token(authgroup)
    if not ok_g:
        return {"ok": False, "error": f"Invalid auth group / realm: {agroup}"}
    ok_c, cert = _sanitize_cert_pin(servercert)
    if not ok_c:
        return {"ok": False, "error": cert}

    backend = str(client_backend or "openconnect").strip().lower()
    if backend not in ("openconnect", "openfortivpn", "forticlient", "cisco_secure_client"):
        backend = "openconnect"

    prof = EnterpriseVpnProfile(
        profile_id=slugify_profile_id(clean_name),
        name=clean_name,
        vendor=v,
        gateway=gw_or_err,
        port=normalize_vpn_port(port, 443),
        username=uname,
        authgroup=agroup,
        servercert=cert,
        client_backend=backend,
    )
    target = Path(profiles_path or DEFAULT_VPN_PROFILES_PATH)
    existing = [p for p in load_enterprise_vpn_profiles(target) if p.profile_id != prof.profile_id]
    existing.append(prof)
    existing.sort(key=lambda x: (x.vendor, x.name.lower()))
    _atomic_write_json_0600(
        target,
        {
            "contract": NETSEC_LAB_CONTRACT,
            "updated_at": _utc_now_iso(),
            "passwords_stored": False,
            "profiles": [p.to_dict() for p in existing],
            "constitutional": constitutional_metadata(),
        },
    )
    return {"ok": True, "profile": prof.to_dict(), "path": str(target)}


def delete_enterprise_vpn_profile(profile_id: str, *, profiles_path: Path | None = None) -> dict[str, Any]:
    pid = str(profile_id or "").strip().lower()
    target = Path(profiles_path or DEFAULT_VPN_PROFILES_PATH)
    existing = load_enterprise_vpn_profiles(target)
    kept = [p for p in existing if p.profile_id != pid]
    if len(kept) == len(existing):
        return {"ok": False, "error": f"Profile {pid!r} not found."}
    _atomic_write_json_0600(
        target,
        {
            "contract": NETSEC_LAB_CONTRACT,
            "updated_at": _utc_now_iso(),
            "passwords_stored": False,
            "profiles": [p.to_dict() for p in kept],
            "constitutional": constitutional_metadata(),
        },
    )
    return {"ok": True, "deleted": pid}


def build_vpn_connect_argv(profile: EnterpriseVpnProfile, *, use_sudo: bool = True) -> list[str]:
    """Build a strictly sanitized interactive CLI command for Cisco ASA or Fortinet SSL-VPN."""
    endpoint = f"{profile.gateway}:{profile.port}" if profile.port != 443 else profile.gateway

    if profile.vendor == "fortinet_ssl" and profile.client_backend == "openfortivpn":
        argv = ["sudo", "openfortivpn"] if use_sudo else ["openfortivpn"]
        argv.append(f"{profile.gateway}:{profile.port}")
        if profile.username:
            argv.extend(["--username", profile.username])
        if profile.authgroup:
            argv.extend(["--realm", profile.authgroup])
        if profile.servercert:
            cert_hex = profile.servercert.split(":", 1)[-1]
            argv.extend(["--trusted-cert", cert_hex])
        return argv

    # OpenConnect supports BOTH Cisco AnyConnect/ASA (--protocol=anyconnect) and Fortinet (--protocol=fortinet)
    proto = "fortinet" if profile.vendor == "fortinet_ssl" else "anyconnect"
    argv = ["sudo", "openconnect"] if use_sudo else ["openconnect"]
    argv.append(f"--protocol={proto}")
    if profile.username:
        argv.extend(["--user", profile.username])
    if profile.authgroup:
        argv.extend(["--authgroup", profile.authgroup])
    if profile.servercert:
        argv.extend(["--servercert", profile.servercert])
    argv.append(endpoint)
    return argv


def format_shell_command(argv: Sequence[str]) -> str:
    return " ".join(shlex.quote(str(a)) for a in argv)


# ---------------------------------------------------------------------------
# BYOI Appliance Image Inspection & Isolated Loopback QEMU/KVM Builder
# ---------------------------------------------------------------------------


def _sha384_file(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(131072)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def classify_appliance_filename(filename: str) -> tuple[str, str, str]:
    """Infer (vendor, product, detected_version) cleanly from standard vendor image names."""
    name = Path(str(filename or "")).name
    low = name.lower()

    # Fortinet KVM / VM / Firmware families
    ver_match = re.search(r"v?(\d+\.\d+\.\d+(?:\.[A-Za-z0-9]+)?(?:-build\d+)?)", name, re.IGNORECASE)
    ver = ver_match.group(1) if ver_match else ""

    if low.startswith(("fgt_", "fos_")) or "fortigate" in low:
        arch = "ARM64" if "arm64" in low else "x86_64"
        return "Fortinet", f"FortiGate-VM ({arch} KVM)", ver
    if low.startswith("ffw_") or "fortifirewall" in low:
        return "Fortinet", "FortiFirewall-VM (x86_64 KVM)", ver
    if low.startswith("fmg_") or "fortimanager" in low:
        return "Fortinet", "FortiManager-VM (KVM)", ver
    if low.startswith("faz_") or "fortianalyzer" in low:
        return "Fortinet", "FortiAnalyzer-VM (KVM)", ver
    if low.startswith("fwb_") or "fortiweb" in low:
        return "Fortinet", "FortiWeb-VM", ver
    if "forticlient" in low:
        return "Fortinet", "FortiClient VPN Installer", ver
    if "forti" in low:
        return "Fortinet", "Fortinet Appliance Image", ver

    # Cisco ASA / ASAv / IOS / Nexus / HyperFlex families
    if low.startswith("asav") or "asav" in low:
        asa_ver = re.search(r"asav[-_]?(\d+[-.]\d+[-.]\d+(?:[-.]\d+)?)", low)
        return "Cisco", "Cisco ASAv Virtual Firewall (KVM)", (asa_ver.group(1) if asa_ver else ver)
    if low.startswith("asa") and (low.endswith(".bin") or "smp" in low or "k8" in low):
        asa_ver = re.search(r"asa(\d+[-.]\d+[-.]\d+(?:[-.]\d+)?)", low)
        return "Cisco", "Cisco ASA Firewall Firmware (LINA)", (asa_ver.group(1) if asa_ver else ver)
    if low.startswith(("cat", "c9", "ios", "nxos")) or "catalyst" in low:
        return "Cisco", "Cisco IOS / Switch Firmware", ver
    if "cisco" in low or low.startswith(("hx-", "ucs-", "nd-dk9")):
        return "Cisco", "Cisco Infrastructure Image", ver

    return "Unknown", "Network Appliance Image", ver


def inspect_appliance_image(image_path: str | Path, *, compute_sha384: bool = True) -> ApplianceImageInfo:
    """Read-only header signature inspection for user-supplied Cisco or Fortinet images."""
    p = Path(image_path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Appliance image not found: {p}")
    st = p.stat()
    vendor, product, ver = classify_appliance_filename(p.name)

    header = b""
    with p.open("rb") as fh:
        header = fh.read(64)

    img_fmt = "binary"
    qcow2_ver = 0
    qcow2_vsize = 0
    bootable_kvm = False
    notes = ""

    if len(header) >= 32 and header[:4] == b"QFI\xfb":
        img_fmt = "qcow2"
        qcow2_ver = struct.unpack(">I", header[4:8])[0]
        qcow2_vsize = struct.unpack(">Q", header[24:32])[0]
        bootable_kvm = "arm64" not in p.name.lower()
        notes = (
            f"Valid QEMU QCOW2 v{qcow2_ver} image "
            f"(virtual disk {qcow2_vsize // (1024 * 1024)} MiB). "
            + ("Ready for isolated loopback QEMU/KVM overlay boot." if bootable_kvm else "ARM64 QCOW2 requires qemu-system-aarch64.")
        )
    elif len(header) >= 4 and header[:4] == b"\x7fELF":
        img_fmt = "elf_bin"
        bootable_kvm = False
        notes = (
            "ELF binary firmware image (e.g., Cisco ASA LINA). Read-only static inspection & "
            "ABLATION analysis supported; direct x86_64 KVM boot requires an ASAv .qcow2 virtual appliance."
        )
    elif p.suffix.lower() == ".ova" or (len(header) >= 262 and header[:4] == b"ustar"):
        img_fmt = "ova"
        bootable_kvm = False
        notes = "OVA appliance archive. Extract VMDK and convert via qemu-img convert -O qcow2 before KVM boot."
    elif p.suffix.lower() == ".vmdk" or header[:4] == b"KDMV":
        img_fmt = "vmdk"
        bootable_kvm = False
        notes = "VMDK disk image. Convert to QCOW2 via qemu-img convert -O qcow2 before overlay boot."
    elif p.suffix.lower() == ".iso":
        img_fmt = "iso"
        bootable_kvm = False
        notes = "ISO optical image. Attach read-only via -cdrom in a KVM VM."
    else:
        notes = "Read-only binary image indexed for local research and SHA-384 verification."

    digest = _sha384_file(p) if compute_sha384 else ""
    return ApplianceImageInfo(
        path=str(p),
        filename=p.name,
        size_bytes=int(st.st_size),
        vendor=vendor,
        product=product,
        image_format=img_fmt,
        bootable_kvm=bootable_kvm,
        qcow2_version=qcow2_ver,
        qcow2_virtual_size_bytes=qcow2_vsize,
        detected_version=ver,
        sha384=digest,
        notes=notes,
    )


def scan_local_appliance_images(
    directory: str | Path | None = None,
    *,
    compute_sha384: bool = False,
) -> list[ApplianceImageInfo]:
    """Scan a user-local directory for BYOI .qcow2 / .bin / .ova / .vmdk appliance images."""
    root = Path(directory or DEFAULT_NETLAB_IMAGES_DIR).expanduser()
    if not root.is_dir():
        return []
    found: list[ApplianceImageInfo] = []
    for cand in sorted(root.rglob("*")):
        if not cand.is_file() or cand.is_symlink():
            continue
        if cand.suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
            continue
        try:
            found.append(inspect_appliance_image(cand, compute_sha384=compute_sha384))
        except Exception:
            continue
    return found


def build_isolated_kvm_plan(
    base_qcow2: str | Path,
    *,
    overlays_dir: Path | None = None,
    ram_mb: int = 2048,
    cpus: int = 2,
    ssh_port: int = 10022,
    https_port: int = 10443,
    http_port: int = 10080,
    enable_kvm: bool | None = None,
    attach_log_disk: bool = True,
) -> dict[str, Any]:
    """Build a read-only copy-on-write QEMU/KVM overlay + loopback-only launch plan.

    Base image is NEVER modified. All forwarded ports bind strictly to 127.0.0.1.
    """
    base = Path(base_qcow2).expanduser().resolve()
    info = inspect_appliance_image(base, compute_sha384=False)
    if info.image_format != "qcow2":
        return {
            "ok": False,
            "error": f"{base.name} is format {info.image_format!r}; direct KVM overlay boot requires a QCOW2 image.",
            "image": info.to_dict(),
        }
    if not info.bootable_kvm:
        return {
            "ok": False,
            "error": f"{base.name} is not an x86_64 KVM-bootable QCOW2 image ({info.notes}).",
            "image": info.to_dict(),
        }

    if overlays_dir is not None:
        ov_dir = Path(overlays_dir).expanduser()
        ov_meta = {"path": str(ov_dir), "using_tmpfs_fallback": False}
    else:
        from .gem_cisco_server import select_safe_overlay_dir

        ov_meta = select_safe_overlay_dir(DEFAULT_NETLAB_OVERLAYS_DIR)
        ov_dir = Path(ov_meta["path"])
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", base.stem)[:64] or "appliance"
    overlay_path = ov_dir / f"{safe_stem}.overlay.qcow2"
    log_disk_path = ov_dir / f"{safe_stem}.logdisk.qcow2"

    ram = max(512, min(16384, int(ram_mb)))
    vcpus = max(1, min(8, int(cpus)))
    p_ssh = normalize_vpn_port(ssh_port, 10022)
    p_https = normalize_vpn_port(https_port, 10443)
    p_http = normalize_vpn_port(http_port, 10080)

    if enable_kvm is None:
        kvm_dev = Path("/dev/kvm")
        use_kvm = kvm_dev.exists() and os.access(kvm_dev, os.R_OK | os.W_OK)
    else:
        use_kvm = bool(enable_kvm)

    prep_commands: list[list[str]] = [
        [
            "qemu-img",
            "create",
            "-f",
            "qcow2",
            "-b",
            str(base),
            "-F",
            "qcow2",
            str(overlay_path),
        ]
    ]
    if attach_log_disk:
        prep_commands.append(["qemu-img", "create", "-f", "qcow2", str(log_disk_path), "2G"])

    netdev_arg = (
        f"user,id=mgmt0,"
        f"hostfwd=tcp:127.0.0.1:{p_ssh}-:22,"
        f"hostfwd=tcp:127.0.0.1:{p_https}-:443,"
        f"hostfwd=tcp:127.0.0.1:{p_http}-:80"
    )
    qemu_argv: list[str] = [
        "qemu-system-x86_64",
        "-name",
        f"gem-netlab-{safe_stem}",
        "-m",
        str(ram),
        "-smp",
        str(vcpus),
    ]
    if use_kvm:
        qemu_argv.extend(["-enable-kvm", "-cpu", "host"])
    else:
        qemu_argv.extend(["-cpu", "qemu64"])
    qemu_argv.extend([
        "-drive",
        f"file={overlay_path},if=virtio,format=qcow2",
    ])
    if attach_log_disk:
        qemu_argv.extend(["-drive", f"file={log_disk_path},if=virtio,format=qcow2"])
    qemu_argv.extend([
        "-netdev",
        netdev_arg,
        "-device",
        "virtio-net-pci,netdev=mgmt0",
        "-nographic",
    ])

    return {
        "ok": True,
        "contract": NETSEC_LAB_CONTRACT,
        "vendor": info.vendor,
        "product": info.product,
        "base_image": str(base),
        "overlay_path": str(overlay_path),
        "using_tmpfs_overlay": bool(ov_meta.get("using_tmpfs_fallback", False)),
        "log_disk_path": str(log_disk_path) if attach_log_disk else "",
        "loopback_only": True,
        "endpoints": {
            "ssh": f"127.0.0.1:{p_ssh}",
            "https_gui": f"https://127.0.0.1:{p_https}/",
            "http_gui": f"http://127.0.0.1:{p_http}/",
        },
        "prep_commands": prep_commands,
        "qemu_argv": qemu_argv,
        "shell_preview": " && ".join(
            [*(format_shell_command(cmd) for cmd in prep_commands), format_shell_command(qemu_argv)]
        ),
        "constitutional": constitutional_metadata(),
    }


def prepare_kvm_overlay_files(plan: Mapping[str, Any]) -> tuple[bool, str]:
    """Create the QCOW2 overlay and log disk safely without mutating the base image."""
    if not plan.get("ok"):
        return False, str(plan.get("error") or "Invalid KVM plan.")
    if _in_test_runner():
        return True, "Test guard: skipped qemu-img overlay creation."
    if not shutil.which("qemu-img"):
        return False, "qemu-img not found. Install qemu-utils (sudo apt install qemu-system-x86 qemu-utils)."
    ov_path = Path(str(plan.get("overlay_path") or ""))
    ov_path.parent.mkdir(parents=True, exist_ok=True)
    for cmd in plan.get("prep_commands") or ():
        target_file = Path(str(cmd[-2] if cmd[-1] == "2G" else cmd[-1]))
        if target_file.exists():
            continue
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20.0, check=False)
        if proc.returncode != 0:
            return False, (proc.stderr or proc.stdout or "qemu-img failed").strip()
    return True, f"Prepared copy-on-write overlay at {ov_path}"


# ---------------------------------------------------------------------------
# User-Authenticated rclone Remote Discovery (Strictly BYOI, Air-Gap Aware)
# ---------------------------------------------------------------------------


def load_netlab_config(path: Path | None = None) -> dict[str, Any]:
    p = Path(path or DEFAULT_NETLAB_CONFIG_PATH)
    cfg = {
        "local_images_dir": str(DEFAULT_NETLAB_IMAGES_DIR),
        "rclone_remote": "",
        "rclone_subpath": "",
    }
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in cfg:
                    if isinstance(raw.get(k), str):
                        cfg[k] = raw[k].strip()
        except Exception:
            pass
    return cfg


def save_netlab_config(cfg: Mapping[str, Any], path: Path | None = None) -> dict[str, Any]:
    p = Path(path or DEFAULT_NETLAB_CONFIG_PATH)
    clean = {
        "local_images_dir": str(cfg.get("local_images_dir") or DEFAULT_NETLAB_IMAGES_DIR).strip(),
        "rclone_remote": str(cfg.get("rclone_remote") or "").strip(),
        "rclone_subpath": str(cfg.get("rclone_subpath") or "").strip().lstrip("/"),
        "updated_at": _utc_now_iso(),
    }
    _atomic_write_json_0600(p, clean)
    return clean


def list_rclone_remotes() -> list[str]:
    """List user-configured rclone remotes (e.g. ['gdrive:'])."""
    if _in_test_runner() or not shutil.which("rclone"):
        return []
    try:
        proc = subprocess.run(
            ["rclone", "listremotes"],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
        if proc.returncode != 0:
            return []
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().endswith(":")]
    except Exception:
        return []


def list_rclone_appliance_images(
    remote: str,
    subpath: str = "",
    *,
    max_depth: int = 2,
    timeout_s: float = 20.0,
) -> dict[str, Any]:
    """List .qcow2 / .bin / .ova appliance images in a user-selected rclone folder."""
    if _is_airgap_active():
        return {"ok": False, "error": "Air-Gap kill-switch is active; remote Drive scan is blocked.", "items": []}
    if _in_test_runner():
        return {"ok": True, "items": [], "test_guarded": True}
    if not shutil.which("rclone"):
        return {"ok": False, "error": "rclone is not installed on this host.", "items": []}
    rem = str(remote or "").strip()
    if not rem or not rem.endswith(":") or rem.startswith("-"):
        return {"ok": False, "error": f"Invalid rclone remote: {remote!r}", "items": []}
    sub = str(subpath or "").strip().lstrip("/")
    if sub.startswith("-") or ".." in Path(sub).parts:
        return {"ok": False, "error": "Invalid rclone subpath.", "items": []}
    target = f"{rem}{sub}"
    try:
        proc = subprocess.run(
            ["rclone", "lsjson", target, "--max-depth", str(max(1, min(3, int(max_depth))))],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or "rclone lsjson failed").strip(), "items": []}
        raw = json.loads(proc.stdout or "[]")
        items: list[dict[str, Any]] = []
        for entry in raw:
            if not isinstance(entry, dict) or entry.get("IsDir"):
                continue
            rel = str(entry.get("Path") or entry.get("Name") or "")
            suf = Path(rel).suffix.lower()
            if suf not in SUPPORTED_IMAGE_SUFFIXES:
                continue
            vendor, product, ver = classify_appliance_filename(rel)
            items.append({
                "remote_spec": f"{target.rstrip('/')}/{rel}" if sub else f"{rem}{rel}",
                "name": Path(rel).name,
                "rel_path": rel,
                "size_bytes": int(entry.get("Size") or 0),
                "vendor": vendor,
                "product": product,
                "detected_version": ver,
            })
        items.sort(key=lambda x: (x["vendor"], x["name"].lower()))
        return {"ok": True, "target": target, "items": items}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "rclone listing timed out; narrow the folder subpath.", "items": []}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": []}


def pull_rclone_appliance_image(
    remote_spec: str,
    dest_dir: Path | None = None,
    *,
    timeout_s: float = 180.0,
) -> dict[str, Any]:
    """Copy one user-selected BYOI image from an authenticated rclone remote into private local storage."""
    if _is_airgap_active():
        return {"ok": False, "error": "Air-Gap kill-switch is active; remote Drive download is blocked."}
    spec = str(remote_spec or "").strip()
    if not spec or ":" not in spec or spec.startswith("-"):
        return {"ok": False, "error": f"Invalid rclone source: {remote_spec!r}"}
    fname = Path(spec.split(":", 1)[1]).name
    if not fname or Path(fname).suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
        return {"ok": False, "error": f"Unsupported appliance file type: {fname!r}"}
    out_dir = Path(dest_dir or DEFAULT_NETLAB_IMAGES_DIR).expanduser()
    if _in_test_runner():
        return {"ok": True, "test_guarded": True, "dest_path": str(out_dir / fname)}
    if not shutil.which("rclone"):
        return {"ok": False, "error": "rclone is not installed on this host."}
    out_dir.mkdir(parents=True, exist_ok=True)
    dest_file = out_dir / fname
    try:
        proc = subprocess.run(
            ["rclone", "copyto", spec, str(dest_file)],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or "rclone copyto failed").strip()}
        info = inspect_appliance_image(dest_file, compute_sha384=True)
        return {"ok": True, "dest_path": str(dest_file), "image": info.to_dict()}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Native GTK3 Compartment: GemNetSecLabView (Cisco & Fortinet Workbench)
# ---------------------------------------------------------------------------


class GemNetSecLabView:
    """Native GEM GTK3 compartment for Cisco & Fortinet VPNs, Free Tools, & Private BYOI KVM Lab."""

    MODES: tuple[tuple[str, str], ...] = (
        ("server", "Cisco Server Rack"),
        ("vpn", "Enterprise VPNs"),
        ("tools", "Cisco & Fortinet Apps"),
        ("byoi", "BYOI KVM Lab"),
    )

    def __init__(
        self,
        *,
        on_open_vte_command: Callable[[str, str], None] | None = None,
        on_open_web: Callable[[str], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        profiles_path: Path | None = None,
        config_path: Path | None = None,
        initial_mode: str = "vpn",
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._on_open_vte_command = on_open_vte_command
        self._on_open_web = on_open_web
        self._on_open_app = on_open_app
        self._on_status = on_status
        self._profiles_path = Path(profiles_path or DEFAULT_VPN_PROFILES_PATH)
        self._config_path = Path(config_path or DEFAULT_NETLAB_CONFIG_PATH)
        self._destroyed = False
        self._mode = initial_mode if initial_mode in ("server", "vpn", "tools", "byoi") else "server"
        self._env = probe_netsec_environment()
        self._netlab_cfg = load_netlab_config(self._config_path)
        self._remote_items: list[dict[str, Any]] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.get_style_context().add_class("gem-netsec-root")
        self.widget.connect("destroy", self._on_destroy)

        # Header banner
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hero.get_style_context().add_class("gem-netsec-hero")
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_lbl = Gtk.Label(label="Cisco & Fortinet NetSec Lab", xalign=0)
        title_lbl.get_style_context().add_class("gem-netsec-title")
        top_row.pack_start(title_lbl, True, True, 0)

        self._status_pill = Gtk.Label(label="OpenConnect + BYOI KVM")
        self._status_pill.get_style_context().add_class("gem-netsec-badge")
        self._status_pill.get_style_context().add_class("gem-netsec-badge-ok")
        top_row.pack_end(self._status_pill, False, False, 0)
        hero.pack_start(top_row, False, False, 0)

        sub_lbl = Gtk.Label(
            label=(
                "Free Cisco ASA/AnyConnect and Fortinet SSL-VPN clients, Packet Tracer & threat intel, "
                "plus isolated loopback QEMU/KVM lab for your own local or Google Drive appliance images."
            ),
            xalign=0,
        )
        sub_lbl.set_line_wrap(True)
        sub_lbl.get_style_context().add_class("gem-netsec-sub")
        hero.pack_start(sub_lbl, False, False, 0)
        self.widget.pack_start(hero, False, False, 0)

        # Mode switcher bar
        tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._tab_btns: dict[str, Any] = {}
        for mid, label in self.MODES:
            b = Gtk.Button(label=label)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-netsec-tab")
            b.connect("clicked", lambda _w, m=mid: self.set_mode(m))
            tab_bar.pack_start(b, False, False, 0)
            self._tab_btns[mid] = b

        btn_settings_net = Gtk.Button(label="Settings -> Network VPN")
        btn_settings_net.set_can_focus(False)
        btn_settings_net.get_style_context().add_class("gem-netsec-btn-ghost")
        btn_settings_net.connect("clicked", lambda *_: self._open_app("settings"))
        tab_bar.pack_end(btn_settings_net, False, False, 0)

        btn_refresh = Gtk.Button(label="Refresh")
        btn_refresh.set_can_focus(False)
        btn_refresh.get_style_context().add_class("gem-netsec-btn-ghost")
        btn_refresh.connect("clicked", lambda *_: self.refresh())
        tab_bar.pack_end(btn_refresh, False, False, 0)

        self.widget.pack_start(tab_bar, False, False, 0)

        # Feedback line
        self._feedback_lbl = Gtk.Label(label="", xalign=0)
        self._feedback_lbl.set_line_wrap(True)
        self._feedback_lbl.get_style_context().add_class("gem-netsec-sub")
        self.widget.pack_start(self._feedback_lbl, False, False, 0)

        # Content stack inside scrolled window
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)

        self._server_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._vpn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._tools_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._byoi_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        self._stack.add_named(self._server_box, "server")
        self._stack.add_named(self._vpn_box, "vpn")
        self._stack.add_named(self._tools_box, "tools")
        self._stack.add_named(self._byoi_box, "byoi")
        sw.add(self._stack)
        self.widget.pack_start(sw, True, True, 0)

        self._build_all_tabs()
        self.set_mode(self._mode)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _emit_status(self, text: str) -> None:
        msg = str(text or "").strip()
        self._feedback_lbl.set_text(msg)
        if self._on_status is not None and msg:
            self._on_status(msg)

    def _open_web(self, url: str) -> None:
        if _is_airgap_active():
            self._emit_status("Air-Gap kill-switch is active: blocked outbound browser navigation.")
            return
        if self._on_open_web is not None:
            self._on_open_web(url)
        else:
            self._emit_status(f"Browser URL ready: {url}")

    def _open_vte(self, title: str, cmd: str) -> None:
        if _in_test_runner():
            self._emit_status(f"Test guard: skipped VTE spawn ({title})")
            return
        if self._on_open_vte_command is not None:
            self._on_open_vte_command(title, cmd)
        else:
            self._emit_status(f"Command ready: {cmd}")

    def _open_app(self, app_id: str) -> None:
        if self._on_open_app is not None:
            self._on_open_app(app_id)

    def set_mode(self, mode: str) -> None:
        target = mode if mode in ("server", "vpn", "tools", "byoi") else "server"
        self._mode = target
        self._stack.set_visible_child_name(target)
        for mid, btn in self._tab_btns.items():
            sc = btn.get_style_context()
            if mid == target:
                sc.add_class("gem-netsec-tab-active")
            else:
                sc.remove_class("gem-netsec-tab-active")

    def refresh(self) -> None:
        self._env = probe_netsec_environment()
        self._netlab_cfg = load_netlab_config(self._config_path)
        self._build_all_tabs()
        self.widget.show_all()

    def _clear_box(self, box: Any) -> None:
        for ch in list(box.get_children()):
            box.remove(ch)

    def _build_all_tabs(self) -> None:
        c_ok = self._env["cisco"]["ready_for_asa_vpn"]
        f_ok = self._env["fortinet"]["ready_for_fortigate_vpn"]
        k_ok = self._env["kvm_lab"]["ready_for_qcow2"]
        self._status_pill.set_text(
            f"Cisco VPN: {'READY' if c_ok else 'INSTALL'} | "
            f"Fortinet VPN: {'READY' if f_ok else 'INSTALL'} | "
            f"KVM: {'READY' if k_ok else 'INSTALL'}"
        )
        self._build_server_tab()
        self._build_vpn_tab()
        self._build_tools_tab()
        self._build_byoi_tab()

    # ---- Tab 0: Live Cisco Server Rack & Heavy Multi-Core Workload ----

    def _build_server_tab(self) -> None:
        from .gem_cisco_server import (
            KVM_SERVER_PRESETS,
            get_shared_cisco_server,
            probe_host_compute_power,
        )

        Gtk = self._Gtk
        self._clear_box(self._server_box)

        srv = get_shared_cisco_server()
        st = srv.status()
        dp = st["dataplane"]
        host = st["host"]
        ov = host["overlay_storage"]

        # Host compute power card
        pwr_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        pwr_card.get_style_context().add_class("gem-netsec-card")
        ph = Gtk.Label(xalign=0)
        ph.set_markup(
            f"<b>Live Host Compute &amp; Cisco Virtual Server</b>  "
            f"<small>({host['cpu_model']} | {host['cpu_threads']} threads | "
            f"{host['mem_total_mb'] // 1024} GiB RAM | KVM VT-x: {'ENABLED' if host['kvm_hw_accel'] else 'SOFTWARE'})</small>"
        )
        ph.set_line_wrap(True)
        pwr_card.pack_start(ph, False, False, 0)

        stat_line = Gtk.Label(
            label=(
                f"Server: {'ONLINE (127.0.0.1)' if st['running'] else 'STOPPED'}  |  "
                f"RESTCONF: {st['restconf_url'] or 'inactive'}  |  "
                f"Console: {st['console_endpoint'] or 'inactive'}  |  "
                f"Load Avg: {host['load_avg'][0]} / {host['load_avg'][1]} / {host['load_avg'][2]}"
            ),
            xalign=0,
        )
        stat_line.set_line_wrap(True)
        stat_line.get_style_context().add_class("gem-netsec-mono")
        pwr_card.pack_start(stat_line, False, False, 0)

        dp_line = Gtk.Label(
            label=(
                f"Data-Plane Engine ({dp['crypto_mode']}): "
                f"{'RUNNING on ' + str(dp['workers']) + ' cores' if dp['running'] else 'IDLE'}  |  "
                f"Throughput: {dp['throughput_gbps']} Gbps ({dp['throughput_mbytes_s']} MiB/s)  |  "
                f"ACL Rate: {dp['acl_kpps']} kPPS ({dp['packets_classified']:,} pkts)"
            ),
            xalign=0,
        )
        dp_line.set_line_wrap(True)
        dp_line.get_style_context().add_class("gem-netsec-mono")
        pwr_card.pack_start(dp_line, False, False, 0)

        ov_line = Gtk.Label(
            label=f"KVM COW Overlay Target: {ov['path']} ({ov['free_mb']} MiB free | tmpfs_guard={ov['using_tmpfs_fallback']})",
            xalign=0,
        )
        ov_line.set_line_wrap(True)
        ov_line.get_style_context().add_class("gem-netsec-sub")
        pwr_card.pack_start(ov_line, False, False, 0)

        # Control buttons
        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)

        def _toggle_server(*_a: Any) -> None:
            if srv.is_running:
                srv.stop()
                self._emit_status("Stopped GEM Cisco Virtual Server.")
            else:
                res = srv.start(start_stress=False)
                self._emit_status(f"Cisco Virtual Server online: {res['restconf_url']} (CLI {res['console_endpoint']})")
            self._build_server_tab()
            self._server_box.show_all()

        b_srv = Gtk.Button(label="Stop Cisco Server" if st["running"] else "Start Live Cisco Server")
        b_srv.get_style_context().add_class("gem-netsec-btn-pink" if st["running"] else "gem-netsec-btn")
        b_srv.connect("clicked", _toggle_server)
        ctrl.pack_start(b_srv, False, False, 0)

        def _toggle_stress(*_a: Any) -> None:
            if not srv.is_running:
                srv.start(start_stress=True, workers=host["cpu_threads"])
                self._emit_status(f"Started Cisco Server + {host['cpu_threads']}-thread IPsec/ACL data-plane benchmark.")
            elif srv.workload.is_running:
                snap = srv.workload.stop()
                self._emit_status(f"Stopped workload: {snap['throughput_gbps']} Gbps ({snap['packets_classified']:,} pkts).")
            else:
                snap = srv.workload.start(workers=host["cpu_threads"])
                self._emit_status(f"Running real {snap['workers']}-core {snap['crypto_mode']} + ACL stress benchmark.")
            self._build_server_tab()
            self._server_box.show_all()

        b_str = Gtk.Button(
            label="Stop Multi-Core Load" if dp["running"] else f"Run {host['cpu_threads']}-Core IPsec/ACL Load"
        )
        b_str.get_style_context().add_class("gem-netsec-btn-pink")
        b_str.connect("clicked", _toggle_stress)
        ctrl.pack_start(b_str, False, False, 0)

        if st["running"]:
            b_ui = Gtk.Button(label="Open RESTCONF Dashboard")
            b_ui.get_style_context().add_class("gem-netsec-btn")
            b_ui.connect("clicked", lambda *_: self._open_web(st["restconf_url"]))
            ctrl.pack_start(b_ui, False, False, 0)

            c_host, c_port = st["console_endpoint"].rsplit(":", 1)
            b_cli = Gtk.Button(label="Open Cisco CLI Console")
            b_cli.get_style_context().add_class("gem-netsec-btn-ghost")
            b_cli.connect(
                "clicked",
                lambda *_: self._open_vte("Cisco ASA/IOS-XE Console", f"nc {c_host} {c_port}"),
            )
            ctrl.pack_start(b_cli, False, False, 0)

        pwr_card.pack_start(ctrl, False, False, 4)
        self._server_box.pack_start(pwr_card, False, False, 0)

        # Enterprise KVM Heavy Server Presets
        preset_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        preset_card.get_style_context().add_class("gem-netsec-card")
        prh = Gtk.Label(xalign=0)
        prh.set_markup("<b>Heavyweight Cisco &amp; Fortinet KVM Server Profiles (VT-x / RAM-Disk Protected)</b>")
        preset_card.pack_start(prh, False, False, 0)

        for preset in KVM_SERVER_PRESETS:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            info_lbl = Gtk.Label(
                label=(
                    f"{preset.title}  [{preset.vcpus} vCPU / {preset.ram_mb // 1024} GiB RAM | "
                    f"127.0.0.1:{preset.https_port}] - {preset.license_note}"
                ),
                xalign=0,
            )
            info_lbl.set_line_wrap(True)
            info_lbl.get_style_context().add_class("gem-netsec-sub")
            b_byoi = Gtk.Button(label="Configure in BYOI KVM")
            b_byoi.get_style_context().add_class("gem-netsec-btn-ghost")
            b_byoi.connect("clicked", lambda *_: self.set_mode("byoi"))
            row.pack_start(info_lbl, True, True, 0)
            row.pack_end(b_byoi, False, False, 0)
            preset_card.pack_start(row, False, False, 2)

        self._server_box.pack_start(preset_card, False, False, 0)

    # ---- Tab 1: Enterprise VPNs ----

    def _build_vpn_tab(self) -> None:
        Gtk = self._Gtk
        self._clear_box(self._vpn_box)

        # Client detection card
        det_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        det_card.get_style_context().add_class("gem-netsec-card")
        h_lbl = Gtk.Label(label="Detected Free VPN Engines on This Host", xalign=0)
        h_lbl.set_markup("<b>Detected Free VPN Engines on This Host</b>")
        det_card.pack_start(h_lbl, False, False, 0)

        c = self._env["cisco"]
        f = self._env["fortinet"]
        rows_info = (
            ("Cisco ASA / AnyConnect (OpenConnect)", c["openconnect"] or "Not installed (sudo apt install openconnect)", bool(c["openconnect"])),
            ("Cisco Secure Client GUI", c["secure_client_gui"] or "Optional vendor GUI not installed (OpenConnect ready)", bool(c["secure_client_gui"])),
            ("Fortinet SSL-VPN (OpenConnect --protocol=fortinet)", f["openconnect_fortinet"] or "Not installed", bool(f["openconnect_fortinet"])),
            ("FortiClient VPN GUI / OpenFortiVPN", f["forticlient_gui"] or f["openfortivpn"] or "Free Linux .deb at fortinet.com or sudo apt install openfortivpn", bool(f["forticlient_gui"] or f["openfortivpn"])),
        )
        for label, detail, ready in rows_info:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(label=label, xalign=0)
            dl = Gtk.Label(label=detail, xalign=0)
            dl.set_ellipsize(3)
            dl.get_style_context().add_class("gem-netsec-mono")
            badge = Gtk.Label(label="READY" if ready else "OPTIONAL")
            badge.get_style_context().add_class("gem-netsec-badge")
            badge.get_style_context().add_class("gem-netsec-badge-ok" if ready else "gem-netsec-badge-warn")
            r.pack_start(tl, False, False, 0)
            r.pack_start(dl, True, True, 0)
            r.pack_end(badge, False, False, 0)
            det_card.pack_start(r, False, False, 0)

        dl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_fc_dl = Gtk.Button(label="Get Free FortiClient Linux .deb")
        b_fc_dl.get_style_context().add_class("gem-netsec-btn-pink")
        b_fc_dl.connect("clicked", lambda *_: self._open_web("https://www.fortinet.com/support/product-downloads#vpn"))
        dl_row.pack_start(b_fc_dl, False, False, 0)

        b_oc_doc = Gtk.Button(label="OpenConnect Docs")
        b_oc_doc.get_style_context().add_class("gem-netsec-btn-ghost")
        b_oc_doc.connect("clicked", lambda *_: self._open_web("https://www.infradead.org/openconnect/"))
        dl_row.pack_start(b_oc_doc, False, False, 0)
        det_card.pack_start(dl_row, False, False, 4)
        self._vpn_box.pack_start(det_card, False, False, 0)

        # Quick add profile form (zero passwords stored)
        add_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        add_card.get_style_context().add_class("gem-netsec-card")
        add_h = Gtk.Label(xalign=0)
        add_h.set_markup("<b>Add Cisco ASA or Fortinet SSL-VPN Gateway Profile</b>  <small>(passwords are prompted live, never saved on disk)</small>")
        add_card.pack_start(add_h, False, False, 0)

        grid = Gtk.Grid()
        grid.set_column_spacing(8)
        grid.set_row_spacing(6)

        e_name = Gtk.Entry()
        e_name.set_placeholder_text("Profile Name (e.g. Corp Cisco ASA or Lab FortiGate)")
        e_vendor = Gtk.ComboBoxText()
        e_vendor.append("cisco_anyconnect", "Cisco ASA / AnyConnect (OpenConnect)")
        e_vendor.append("fortinet_ssl", "Fortinet FortiGate SSL-VPN")
        e_vendor.set_active(0)

        e_gw = Gtk.Entry()
        e_gw.set_placeholder_text("Gateway host (e.g. vpn.example.org)")
        e_port = Gtk.SpinButton.new_with_range(1, 65535, 1)
        e_port.set_value(443)
        e_user = Gtk.Entry()
        e_user.set_placeholder_text("Username (optional)")
        e_group = Gtk.Entry()
        e_group.set_placeholder_text("Auth Group / Realm (optional)")
        e_cert = Gtk.Entry()
        e_cert.set_placeholder_text("ServerCert SHA-256 pin (optional)")

        self._vpn_form_entries = {
            "name": e_name,
            "vendor": e_vendor,
            "gateway": e_gw,
            "port": e_port,
            "username": e_user,
            "authgroup": e_group,
            "servercert": e_cert,
        }

        fields = (
            ("Name", e_name, "Vendor", e_vendor),
            ("Gateway", e_gw, "Port", e_port),
            ("Username", e_user, "Group / Realm", e_group),
        )
        for r_idx, (l1, w1, l2, w2) in enumerate(fields):
            lb1 = Gtk.Label(label=l1, xalign=0)
            lb2 = Gtk.Label(label=l2, xalign=0)
            w1.set_hexpand(True)
            w2.set_hexpand(True)
            grid.attach(lb1, 0, r_idx, 1, 1)
            grid.attach(w1, 1, r_idx, 1, 1)
            grid.attach(lb2, 2, r_idx, 1, 1)
            grid.attach(w2, 3, r_idx, 1, 1)
        grid.attach(Gtk.Label(label="Cert Pin", xalign=0), 0, 3, 1, 1)
        e_cert.set_hexpand(True)
        grid.attach(e_cert, 1, 3, 3, 1)
        add_card.pack_start(grid, False, False, 0)

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_save = Gtk.Button(label="Save Profile")
        b_save.get_style_context().add_class("gem-netsec-btn")

        def _on_save_profile(*_a: Any) -> None:
            res = save_enterprise_vpn_profile(
                name=e_name.get_text(),
                vendor=e_vendor.get_active_id() or "cisco_anyconnect",
                gateway=e_gw.get_text(),
                port=int(e_port.get_value()),
                username=e_user.get_text(),
                authgroup=e_group.get_text(),
                servercert=e_cert.get_text(),
                profiles_path=self._profiles_path,
            )
            if res.get("ok"):
                self._emit_status(f"Saved VPN profile: {res['profile']['name']}")
                self._build_vpn_tab()
                self._vpn_box.show_all()
            else:
                self._emit_status(f"Profile error: {res.get('error')}")

        b_save.connect("clicked", _on_save_profile)
        act_row.pack_start(b_save, False, False, 0)

        b_nm = Gtk.Button(label="Register in NetworkManager")
        b_nm.get_style_context().add_class("gem-netsec-btn-pink")

        def _on_add_nm(*_a: Any) -> None:
            from .gem_network_settings import add_enterprise_vpn_profile

            v = e_vendor.get_active_id() or "cisco_anyconnect"
            proto = "fortinet" if v == "fortinet_ssl" else "anyconnect"
            ok, msg = add_enterprise_vpn_profile(
                name=e_name.get_text().strip() or ("Fortinet-VPN" if proto == "fortinet" else "Cisco-ASA-VPN"),
                gateway=e_gw.get_text().strip(),
                protocol=proto,
                port=int(e_port.get_value()),
                username=e_user.get_text().strip(),
                authgroup=e_group.get_text().strip(),
                servercert=e_cert.get_text().strip(),
            )
            self._emit_status(msg if ok else f"NetworkManager: {msg}")

        b_nm.connect("clicked", _on_add_nm)
        act_row.pack_start(b_nm, False, False, 0)
        add_card.pack_start(act_row, False, False, 2)
        self._vpn_box.pack_start(add_card, False, False, 0)

        # Saved profiles list
        saved = load_enterprise_vpn_profiles(self._profiles_path)
        list_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        list_card.get_style_context().add_class("gem-netsec-card")
        lh = Gtk.Label(xalign=0)
        lh.set_markup(f"<b>Saved Enterprise VPN Gateways ({len(saved)})</b>")
        list_card.pack_start(lh, False, False, 0)

        if not saved:
            empty = Gtk.Label(
                label="No saved Cisco or Fortinet gateways yet. Add a gateway above to connect in 1 click.",
                xalign=0,
            )
            empty.get_style_context().add_class("gem-netsec-sub")
            list_card.pack_start(empty, False, False, 2)
        else:
            for prof in saved:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                vtag = "Fortinet SSL" if prof.vendor == "fortinet_ssl" else "Cisco ASA"
                lbl = Gtk.Label(label=f"{prof.name}  ({vtag} -> {prof.gateway}:{prof.port})", xalign=0)
                lbl.set_ellipsize(3)
                cmd_str = format_shell_command(build_vpn_connect_argv(prof))
                b_conn = Gtk.Button(label="Connect in Terminal")
                b_conn.get_style_context().add_class("gem-netsec-btn")
                b_conn.connect("clicked", lambda _w, p=prof, cs=cmd_str: self._open_vte(p.name, cs))
                b_del = Gtk.Button(label="Remove")
                b_del.get_style_context().add_class("gem-netsec-btn-ghost")
                b_del.connect("clicked", lambda _w, pid=prof.profile_id: self._delete_saved_vpn(pid))
                row.pack_start(lbl, True, True, 0)
                row.pack_end(b_del, False, False, 0)
                row.pack_end(b_conn, False, False, 0)
                list_card.pack_start(row, False, False, 2)
        self._vpn_box.pack_start(list_card, False, False, 0)

    def _delete_saved_vpn(self, profile_id: str) -> None:
        res = delete_enterprise_vpn_profile(profile_id, profiles_path=self._profiles_path)
        self._emit_status(f"Removed VPN profile {profile_id}" if res.get("ok") else str(res.get("error")))
        self._build_vpn_tab()
        self._vpn_box.show_all()

    # ---- Tab 2: Free Tools & Threat Intelligence ----

    def _build_tools_tab(self) -> None:
        Gtk = self._Gtk
        self._clear_box(self._tools_box)

        for spec in FREE_NETSEC_TOOLS:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.get_style_context().add_class("gem-netsec-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(xalign=0)
            tl.set_markup(f"<b>{spec.title}</b>")
            v_badge = Gtk.Label(label=f"{spec.vendor} / {spec.kind.upper()}")
            v_badge.get_style_context().add_class("gem-netsec-badge")
            v_badge.get_style_context().add_class("gem-netsec-badge-ok" if spec.vendor == "Cisco" else "gem-netsec-badge-warn")
            top.pack_start(tl, True, True, 0)
            top.pack_end(v_badge, False, False, 0)
            card.pack_start(top, False, False, 0)

            desc = Gtk.Label(label=f"{spec.description}  [{spec.license_note}]", xalign=0)
            desc.set_line_wrap(True)
            desc.get_style_context().add_class("gem-netsec-sub")
            card.pack_start(desc, False, False, 0)

            if spec.install_hint:
                hint = Gtk.Label(label=f"Free install: {spec.install_hint}", xalign=0)
                hint.set_selectable(True)
                hint.set_line_wrap(True)
                hint.get_style_context().add_class("gem-netsec-mono")
                card.pack_start(hint, False, False, 0)

            btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            local_found = _find_binary(spec.local_bins)
            if local_found:
                b_run = Gtk.Button(label=f"Launch Local ({Path(local_found).name})")
                b_run.get_style_context().add_class("gem-netsec-btn")
                b_run.connect("clicked", lambda _w, sp=spec, lb=local_found: self._launch_local_tool(sp, lb))
                btn_row.pack_start(b_run, False, False, 0)

            b_web = Gtk.Button(label="Open Official Portal in GEM Browser")
            b_web.get_style_context().add_class("gem-netsec-btn-pink" if not local_found else "gem-netsec-btn-ghost")
            b_web.connect("clicked", lambda _w, u=spec.url: self._open_web(u))
            btn_row.pack_start(b_web, False, False, 0)
            card.pack_start(btn_row, False, False, 2)

            self._tools_box.pack_start(card, False, False, 0)

    def _launch_local_tool(self, spec: FreeNetSecToolSpec, bin_path: str) -> None:
        if _in_test_runner():
            self._emit_status(f"Test guard: skipped launching {spec.title}")
            return
        bname = Path(bin_path).name.lower()
        if bname in ("openconnect", "openfortivpn"):
            self._open_vte(spec.title, f"{shlex.quote(bin_path)} --help")
            return
        try:
            subprocess.Popen(
                [bin_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            self._emit_status(f"Launched {spec.title} ({bname}).")
        except Exception as exc:
            self._emit_status(f"Launch failed for {spec.title}: {exc}")

    # ---- Tab 3: Private BYOI Appliance Lab ----

    def _build_byoi_tab(self) -> None:
        Gtk = self._Gtk
        self._clear_box(self._byoi_box)

        # Zero-redistribution notice
        notice_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        notice_card.get_style_context().add_class("gem-netsec-card")
        nh = Gtk.Label(xalign=0)
        nh.set_markup("<b>Private BYOI Appliance Lab (Zero Copyrighted Firmware Bundled)</b>")
        nt = Gtk.Label(label=BYOI_ZERO_REDISTRIBUTION_NOTICE, xalign=0)
        nt.set_line_wrap(True)
        nt.get_style_context().add_class("gem-netsec-sub")
        notice_card.pack_start(nh, False, False, 0)
        notice_card.pack_start(nt, False, False, 0)
        self._byoi_box.pack_start(notice_card, False, False, 0)

        # Local folder + rclone remote selector
        src_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        src_card.get_style_context().add_class("gem-netsec-card")
        sh = Gtk.Label(xalign=0)
        sh.set_markup("<b>Local Image Directory & Authenticated rclone Remote (Google Drive)</b>")
        src_card.pack_start(sh, False, False, 0)

        loc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        e_loc = Gtk.Entry()
        e_loc.set_text(self._netlab_cfg.get("local_images_dir") or str(DEFAULT_NETLAB_IMAGES_DIR))
        b_scan_loc = Gtk.Button(label="Scan Local Folder")
        b_scan_loc.get_style_context().add_class("gem-netsec-btn")

        def _on_scan_local(*_a: Any) -> None:
            self._netlab_cfg["local_images_dir"] = e_loc.get_text().strip() or str(DEFAULT_NETLAB_IMAGES_DIR)
            save_netlab_config(self._netlab_cfg, self._config_path)
            self._build_byoi_tab()
            self._byoi_box.show_all()

        b_scan_loc.connect("clicked", _on_scan_local)
        loc_row.pack_start(Gtk.Label(label="Local Dir", xalign=0), False, False, 0)
        loc_row.pack_start(e_loc, True, True, 0)
        loc_row.pack_end(b_scan_loc, False, False, 0)
        src_card.pack_start(loc_row, False, False, 0)

        rem_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        remotes = list_rclone_remotes()
        e_rem = Gtk.Entry()
        e_rem.set_placeholder_text("rclone remote (e.g. gdrive:)")
        e_rem.set_text(self._netlab_cfg.get("rclone_remote") or (remotes[0] if remotes else "gdrive:"))
        e_sub = Gtk.Entry()
        e_sub.set_placeholder_text("Folder subpath on Drive (e.g. path/to/VM-KVM)")
        e_sub.set_text(self._netlab_cfg.get("rclone_subpath") or "")
        b_scan_rem = Gtk.Button(label="List Drive Images")
        b_scan_rem.get_style_context().add_class("gem-netsec-btn-pink")

        def _on_scan_remote(*_a: Any) -> None:
            rem_val = e_rem.get_text().strip()
            sub_val = e_sub.get_text().strip()
            self._netlab_cfg["rclone_remote"] = rem_val
            self._netlab_cfg["rclone_subpath"] = sub_val
            save_netlab_config(self._netlab_cfg, self._config_path)
            self._emit_status(f"Scanning {rem_val}{sub_val} via rclone...")

            def _worker() -> None:
                res = list_rclone_appliance_images(rem_val, sub_val)

                def _done() -> bool:
                    if self._destroyed:
                        return False
                    if res.get("ok"):
                        self._remote_items = list(res.get("items") or [])
                        self._emit_status(f"Found {len(self._remote_items)} appliance image(s) on {rem_val}{sub_val}")
                        self._build_byoi_tab()
                        self._byoi_box.show_all()
                    else:
                        self._emit_status(f"Drive scan: {res.get('error')}")
                    return False

                self._GLib.idle_add(_done)

            if _in_test_runner():
                _worker()
            else:
                threading.Thread(target=_worker, daemon=True, name="gem-netlab-rclone").start()

        b_scan_rem.connect("clicked", _on_scan_remote)
        rem_row.pack_start(Gtk.Label(label="Remote", xalign=0), False, False, 0)
        rem_row.pack_start(e_rem, False, False, 0)
        rem_row.pack_start(e_sub, True, True, 0)
        rem_row.pack_end(b_scan_rem, False, False, 0)
        src_card.pack_start(rem_row, False, False, 0)
        self._byoi_box.pack_start(src_card, False, False, 0)

        # Remote Drive images (if scanned)
        if self._remote_items:
            rcard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            rcard.get_style_context().add_class("gem-netsec-card")
            rh = Gtk.Label(xalign=0)
            rh.set_markup(f"<b>Google Drive / rclone Appliance Images ({len(self._remote_items)})</b>")
            rcard.pack_start(rh, False, False, 0)
            for item in self._remote_items[:25]:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                mb = max(1, int(item.get("size_bytes", 0)) // (1024 * 1024))
                lbl = Gtk.Label(label=f"{item['name']}  [{item['vendor']} / {item['product']} - {mb} MiB]", xalign=0)
                lbl.set_ellipsize(3)
                b_pull = Gtk.Button(label="Pull Locally")
                b_pull.get_style_context().add_class("gem-netsec-btn")
                b_pull.connect("clicked", lambda _w, rs=item["remote_spec"]: self._pull_drive_image(rs))
                row.pack_start(lbl, True, True, 0)
                row.pack_end(b_pull, False, False, 0)
                rcard.pack_start(row, False, False, 2)
            self._byoi_box.pack_start(rcard, False, False, 0)

        # Local BYOI images
        loc_dir = Path(self._netlab_cfg.get("local_images_dir") or DEFAULT_NETLAB_IMAGES_DIR).expanduser()
        local_imgs = scan_local_appliance_images(loc_dir, compute_sha384=False)
        lcard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lcard.get_style_context().add_class("gem-netsec-card")
        lh = Gtk.Label(xalign=0)
        lh.set_markup(f"<b>Local BYOI Appliance Images ({len(local_imgs)})</b>  <small>{loc_dir}</small>")
        lcard.pack_start(lh, False, False, 0)

        if not local_imgs:
            empty = Gtk.Label(
                label=(
                    "No local .qcow2 or .bin images found in this folder yet. "
                    "Drop FortiGate-VM / FortiFirewall-VM / Cisco ASAv .qcow2 or Cisco ASA .bin images here, "
                    "or pull them from your rclone Drive folder above."
                ),
                xalign=0,
            )
            empty.set_line_wrap(True)
            empty.get_style_context().add_class("gem-netsec-sub")
            lcard.pack_start(empty, False, False, 2)
        else:
            for img in local_imgs[:30]:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                mb = max(1, img.size_bytes // (1024 * 1024))
                lbl = Gtk.Label(label=f"{img.filename}  [{img.vendor} - {img.product} - {mb} MiB]", xalign=0)
                lbl.set_ellipsize(3)
                row.pack_start(lbl, True, True, 0)

                b_sha = Gtk.Button(label="SHA-384 Inspect")
                b_sha.get_style_context().add_class("gem-netsec-btn-ghost")
                b_sha.connect("clicked", lambda _w, ip=img.path: self._inspect_local_image(ip))
                row.pack_end(b_sha, False, False, 0)

                if img.bootable_kvm:
                    b_boot = Gtk.Button(label="Boot Isolated KVM")
                    b_boot.get_style_context().add_class("gem-netsec-btn")
                    b_boot.connect("clicked", lambda _w, ip=img.path: self._boot_kvm_image(ip))
                    row.pack_end(b_boot, False, False, 0)
                else:
                    b_abl = Gtk.Button(label="Open in ABLATION")
                    b_abl.get_style_context().add_class("gem-netsec-btn-pink")
                    b_abl.connect("clicked", lambda *_: self._open_app("ablation"))
                    row.pack_end(b_abl, False, False, 0)
                lcard.pack_start(row, False, False, 2)

        self._byoi_box.pack_start(lcard, False, False, 0)

    def _pull_drive_image(self, remote_spec: str) -> None:
        dest = Path(self._netlab_cfg.get("local_images_dir") or DEFAULT_NETLAB_IMAGES_DIR).expanduser()
        self._emit_status(f"Pulling {Path(remote_spec).name} into {dest}...")

        def _worker() -> None:
            res = pull_rclone_appliance_image(remote_spec, dest)

            def _done() -> bool:
                if self._destroyed:
                    return False
                if res.get("ok"):
                    self._emit_status(f"Pulled to {res.get('dest_path')}")
                    self._build_byoi_tab()
                    self._byoi_box.show_all()
                else:
                    self._emit_status(f"Pull failed: {res.get('error')}")
                return False

            self._GLib.idle_add(_done)

        if _in_test_runner():
            _worker()
        else:
            threading.Thread(target=_worker, daemon=True, name="gem-netlab-pull").start()

    def _inspect_local_image(self, image_path: str) -> None:
        try:
            info = inspect_appliance_image(image_path, compute_sha384=True)
            self._emit_status(
                f"{info.filename} | {info.product} | fmt={info.image_format} | "
                f"SHA-384={info.sha384[:24]}... | {info.notes}"
            )
        except Exception as exc:
            self._emit_status(f"Inspect failed: {exc}")

    def _boot_kvm_image(self, image_path: str) -> None:
        plan = build_isolated_kvm_plan(image_path)
        if not plan.get("ok"):
            self._emit_status(f"KVM boot blocked: {plan.get('error')}")
            return
        ok, msg = prepare_kvm_overlay_files(plan)
        if not ok:
            self._emit_status(msg)
            return
        cmd = format_shell_command(plan["qemu_argv"])
        eps = plan["endpoints"]
        self._emit_status(
            f"Booting {plan['product']} (loopback-only GUI {eps['https_gui']}, SSH {eps['ssh']})"
        )
        self._open_vte(f"KVM: {Path(image_path).stem}", cmd)
