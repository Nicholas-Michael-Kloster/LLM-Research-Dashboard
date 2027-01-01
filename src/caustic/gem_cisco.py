"""GEM Cisco Hub: Unified Cisco Networking, Live IOS-XE/ASA Server, Ablation Stack & Google Drive Vault.

Pure-Python headless core (zero module-level GTK imports) uniting everything we
have on Cisco across GEM, Ablation, and the user's authenticated Google Drive:
  1. Live Loopback Cisco Multi-Protocol Engine (`caustic.gem_cisco_server`):
     - Direct hook into `CiscoWorkloadEngine` (multi-core SHA-384 / HMAC-SHA-256
       IPsec + 5-tuple CIDR ACL throughput benchmark) and IOS-XE / ASA CLI
       command emulator (`show version`, `show ip bgp summary`, `show access-list`,
       `show crypto ipsec sa`, `show processes cpu`).
  2. GEM Enterprise Cisco App & BYOI Appliance Suite (`caustic.gem_netsec_apps`):
     - Cisco AnyConnect / OpenConnect VPN, Cisco Packet Tracer ASA simulator,
       Cisco Webex, Cisco Modeling Labs (CML Free KVM), Talos/DevNet sandboxes,
       and license-clean BYOI KVM overlay launcher (zero redistributed firmware).
  3. Ablation Multi-ISA Cisco Static Analysis Stack & Sanitized Advisory Ledger:
     - Live on-disk verification of Ablation Cisco/LINA/MIPS64/PPC32/U-Boot/TclPro
       static analyzers and public coordinated disclosure metadata (Cisco UCS,
       Catalyst 9000 IOS-XE, Firepower FMC, HyperFlex HXDP, FTD, VINCE LINA).
  4. User-Authenticated Google Drive Cisco Vault (`GDriveVaultBridge`):
     - Dynamic `rclone` discovery & `0600` local 0-token index across the user's
       Google Drive Cisco collections (zero private paths or credentials in git).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import struct
from typing import Any, Mapping
import zlib

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cisco_server import (
    CISCO_SERVER_CONTRACT,
    CiscoLabServer,
    KVM_SERVER_PRESETS,
    probe_host_compute_power,
)
from .gem_gdrive_vault import GDriveVaultBridge
from .gem_ibm import _png_chunk, resolve_research_root
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine
from .zoe_bridge import detect_zoe_llm, query_zoe_llm, route_nine_sisters

CISCO_CONTRACT: str = "gem-cisco-hub/v1.0"
CISCO_APP_ID: str = "com.nuclide.gem.cisco"
DEFAULT_CISCO_DATA_DIR: Path = Path.home() / ".local" / "share" / "gem-cisco-hub"

CISCO_GDRIVE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Cisco Drive"),
    ("lina_asa", "LINA / ASA / FTD"),
    ("fmc_firepower", "Firepower / FMC"),
    ("hyperflex_ucs", "HyperFlex / UCS / Intersight"),
    ("ios_nxos", "IOS / IOS-XE / Catalyst / NX-OS"),
    ("psirt_vince", "PSIRT / VINCE / NIST Advisories"),
    ("apic_aci", "ACI / APIC / SDN"),
    ("general", "Other Cisco Archives"),
)

_CISCO_PATH_RE = re.compile(
    r"(^|/)(cisco[^/]*|lina[^/]*|fmc[^/]*|hyperflex[^/]*|vince[^/]*|intersight[^/]*|ucs[^/]*)(/|$)",
    re.I,
)

CISCO_GEM_SUBSYSTEMS: tuple[dict[str, Any], ...] = (
    {
        "id": "gem_cisco_server",
        "title": "GEM Live Cisco RESTCONF & IOS-XE/ASA Console Server",
        "module": "caustic.gem_cisco_server",
        "app_id": "cisco_cml",
        "summary": "Loopback RFC 8040 RESTCONF (:18443), interactive IOS-XE/ASA TCP console (:12323), and multi-core SHA-384/AES-GCM IPsec + 5-tuple ACL benchmark engine.",
    },
    {
        "id": "cisco_vpn",
        "title": "Cisco AnyConnect / ASA SSL-VPN (OpenConnect LGPL)",
        "module": "caustic.gem_netsec_apps",
        "app_id": "cisco_vpn",
        "summary": "Non-secret 0600 gateway profiles launching OpenConnect or Cisco Secure Client cleanly inside GEM.",
    },
    {
        "id": "cisco_packet_tracer",
        "title": "Cisco Packet Tracer ASA & Router Simulator",
        "module": "caustic.gem_netsec_apps",
        "app_id": "cisco_packet_tracer",
        "summary": "Integrates official Cisco Networking Academy Packet Tracer with Talos & DevNet Always-On Sandboxes.",
    },
    {
        "id": "cisco_cml",
        "title": "Cisco Modeling Labs (CML) & BYOI KVM Overlay Server",
        "module": "caustic.gem_netsec_apps",
        "app_id": "cisco_cml",
        "summary": "Copy-on-write QEMU/KVM presets for CML Free, ASAv, Catalyst 8000v, and FMC with strictly loopback (127.0.0.1) port forwards.",
    },
    {
        "id": "cisco_webex",
        "title": "Cisco Webex Isolated Workspace",
        "module": "caustic.gem_netsec_apps",
        "app_id": "cisco_webex",
        "summary": "Sandboxed WebKit2GTK Webex client inside GEM Browser.",
    },
)

CISCO_ABLATION_MODULES: tuple[dict[str, Any], ...] = (
    {
        "id": "uboot_fit",
        "rel_path": "ablation/ablation/analyzers/uboot_fit.py",
        "platform": "U-Boot / FIT / ROMMON Firmware Images",
        "summary": "Pure-stdlib static FDT/FIT container parser for router, switch, and embedded bootloader firmware.",
    },
    {
        "id": "taint_tracker_mips64",
        "rel_path": "ablation/ablation/analyzers/taint_tracker_mips64.py",
        "platform": "MIPS64 Network Appliance Binaries",
        "summary": "Static MIPS64 CFG dataflow and taint tracker for network OS daemons (0 binaries executed).",
    },
    {
        "id": "taint_tracker_ppc32",
        "rel_path": "ablation/ablation/analyzers/taint_tracker_ppc32.py",
        "platform": "PowerPC32 Appliance Binaries",
        "summary": "Static PPC32 taint propagation analyzer for legacy enterprise switches and routers.",
    },
    {
        "id": "tclpro_decoder",
        "rel_path": "ablation/ablation/analyzers/tclpro_decoder.py",
        "platform": "Embedded Tcl / Appliance Management Scripts",
        "summary": "Decodes compiled TclPro bytecode inside appliance management consoles statically.",
    },
    {
        "id": "iot_firmware_unpacker",
        "rel_path": "ablation/ablation/analyzers/iot_firmware_unpacker.py",
        "platform": "Embedded RootFS & SquashFS Containers",
        "summary": "Bounded static container unpacker and header classifier with zero host mounting.",
    },
    {
        "id": "appliance_secrets",
        "rel_path": "ablation/docs/reference-modules/appliance-configuration-secret-helpers.md",
        "platform": "Appliance Configuration Secret Hygiene",
        "summary": "Reference verification guide for auditing enterprise appliance credential handling statically.",
    },
)

# Publicly coordinated disclosure catalog (metadata summary only; zero exploit payloads or private dumps)
CISCO_ADVISORY_RECORDS: tuple[dict[str, Any], ...] = (
    {
        "id": "VINCE-VU805088",
        "product": "Cisco ASA / FTD LINA Architecture",
        "scope": "Coordinated VINCE / CERT/CC multi-ISA static reverse-engineering study of LINA control-plane surfaces.",
        "status": "Coordinated Disclosure Track",
    },
    {
        "id": "PSIRT-FMC-10.0.1",
        "product": "Cisco Firepower Management Center (FMC 10.0.1)",
        "scope": "Static configuration, REST/web surface, and binary analysis coordinated with Cisco PSIRT.",
        "status": "Coordinated Disclosure Track",
    },
    {
        "id": "PSIRT-CAT9K-IOSXE",
        "product": "Cisco Catalyst 9000 (IOS-XE 17.18.x)",
        "scope": "Static IOS-XE daemon & appliance interface security review coordinated with Cisco PSIRT.",
        "status": "Coordinated Disclosure Track",
    },
    {
        "id": "PSIRT-UCS-HXDP",
        "product": "Cisco UCS Multi-Product & HyperFlex Data Platform (HXDP 6.0.2b)",
        "scope": "Static appliance storage/management REST and firmware container verification coordinated with Cisco PSIRT.",
        "status": "Coordinated Disclosure Track",
    },
)

CISCO_CLI_COMMANDS: tuple[str, ...] = (
    "show version",
    "show ip interface brief",
    "show ip bgp summary",
    "show access-list",
    "show crypto ipsec sa",
    "show processes cpu",
    "show memory",
    "show running-config",
)


def classify_cisco_gdrive_category(remote_path: str) -> str:
    low = str(remote_path or "").lower()
    if any(k in low for k in ("lina", "asa", "ftd")):
        return "lina_asa"
    if any(k in low for k in ("fmc", "firepower")):
        return "fmc_firepower"
    if any(k in low for k in ("hyperflex", "hxdp", "ucs", "intersight", "storfs")):
        return "hyperflex_ucs"
    if any(k in low for k in ("ios", "catalyst", "nxos", "nx-os", "downloads")):
        return "ios_nxos"
    if any(k in low for k in ("vince", "psirt", "nist", "disclos")):
        return "psirt_vince"
    if any(k in low for k in ("apic", "aci")):
        return "apic_aci"
    return "general"


class CiscoHubEngine:
    """Unified headless controller for everything we have on Cisco."""

    def __init__(
        self,
        *,
        research_root: Path | str | None = None,
        data_dir: Path | None = None,
        gdrive_remote: str | None = None,
    ) -> None:
        self.research_root = resolve_research_root(research_root)
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_CISCO_DATA_DIR
        self.lab_server = CiscoLabServer()
        self.workload = self.lab_server.workload
        self.gdrive = GDriveVaultBridge(
            slug="cisco",
            contract=CISCO_CONTRACT,
            path_regex=_CISCO_PATH_RE,
            classifier=classify_cisco_gdrive_category,
            categories=CISCO_GDRIVE_CATEGORIES,
            remote=gdrive_remote,
            data_dir=self.data_dir,
            expand_root_suffixes=("lina",),
        )

    def run_cli_command(self, cmd: str) -> dict[str, Any]:
        clean = str(cmd or "show version").strip()
        output = self.lab_server.execute_cli_command(clean).replace("\u2014", " - ")
        return {
            "ok": True,
            "command": clean,
            "output": output,
            "constitutional": constitutional_metadata(),
        }

    def run_ipsec_acl_benchmark(self, *, duration_sec: float = 0.6, threads: int = 2) -> dict[str, Any]:
        """Run a short, safe, real multi-core IPsec SHA-384 + 5-tuple ACL burst on host CPU."""
        dur = max(0.15, min(3.0, float(duration_sec)))
        thr = max(1, min(8, int(threads)))
        self.workload.start(workers=thr)
        try:
            import time as _time

            _time.sleep(dur)
            snap = self.workload.status()
        finally:
            self.workload.stop()
        return {
            "ok": True,
            "duration_sec": dur,
            "threads": thr,
            "snapshot": snap,
            "sha384": canonical_sha384(snap),
            "constitutional": constitutional_metadata(),
        }

    def build_inventory(self) -> dict[str, Any]:
        root = self.research_root
        ab_mods = []
        for m in CISCO_ABLATION_MODULES:
            fp = root / m["rel_path"]
            ab_mods.append({**m, "present": fp.is_file(), "file_path": str(fp)})
        gd = self.gdrive.load_index()
        host_cap = probe_host_compute_power()
        cisco_presets = [
            {
                "id": p.preset_id,
                "label": p.title,
                "vcpus": p.vcpus,
                "ram_mib": p.ram_mb,
                "https_port": p.https_port,
                "ssh_port": p.ssh_port,
                "category": p.vendor,
            }
            for p in KVM_SERVER_PRESETS
            if "cisco" in p.preset_id.lower() or "cisco" in p.vendor.lower() or "cisco" in p.title.lower()
        ]
        council = route_nine_sisters(
            "Cisco IOS-XE ASA LINA FMC HyperFlex UCS static analysis, RESTCONF IPsec ACL server, and Google Drive Cisco archive"
        )
        counts = {
            "gem_subsystems": len(CISCO_GEM_SUBSYSTEMS),
            "kvm_presets": len(cisco_presets),
            "ablation_modules": len(ab_mods),
            "ablation_on_disk": sum(1 for x in ab_mods if x["present"]),
            "advisory_tracks": len(CISCO_ADVISORY_RECORDS),
            "gdrive_synced": bool(gd.get("synced")),
            "gdrive_roots": len(gd.get("roots") or []),
            "gdrive_indexed_items": int(gd.get("total_items") or 0),
            "gdrive_indexed_human": str(gd.get("total_human") or "0 B"),
        }
        inv: dict[str, Any] = {
            "contract": CISCO_CONTRACT,
            "app_id": CISCO_APP_ID,
            "cisco_server_contract": CISCO_SERVER_CONTRACT,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "counts": counts,
            "host_capacity": host_cap,
            "gem_subsystems": list(CISCO_GEM_SUBSYSTEMS),
            "kvm_presets": cisco_presets,
            "ablation_modules": ab_mods,
            "advisories": list(CISCO_ADVISORY_RECORDS),
            "gdrive_summary": {
                "synced": bool(gd.get("synced")),
                "remote": gd.get("remote") or f"{self.gdrive.remote}:",
                "total_items": int(gd.get("total_items") or 0),
                "total_human": str(gd.get("total_human") or "0 B"),
                "roots": gd.get("roots") or [],
                "category_counts": gd.get("category_counts") or {},
                "receipt_sha384": str(gd.get("receipt_sha384") or ""),
            },
            "council": council,
            "constitutional": constitutional_metadata(),
        }
        inv["receipt_sha384"] = canonical_sha384({"contract": CISCO_CONTRACT, "counts": counts})
        return inv

    def search(self, query: str, *, limit: int = 60) -> dict[str, Any]:
        clean = str(query or "").strip()
        terms = [t.lower() for t in clean.split() if t.strip()]
        inv = self.build_inventory()
        rows: list[dict[str, Any]] = []

        def _add(cat: str, title: str, subtitle: str, detail: str, badge: str) -> None:
            blob = f"{cat} {title} {subtitle} {detail} {badge}".lower()
            if terms and not all(t in blob for t in terms):
                return
            rows.append({"category": cat, "title": title, "subtitle": subtitle, "detail": detail, "badge": badge})

        for s in inv["gem_subsystems"]:
            _add("gem", s["title"], s["module"], s["summary"], "GEM NATIVE")
        for a in inv["ablation_modules"]:
            _add("ablation", f"{a['id']} ({a['platform']})", a["rel_path"], a["summary"], "ON DISK" if a["present"] else "REF")
        for adv in inv["advisories"]:
            _add("advisory", f"{adv['id']}: {adv['product']}", adv["status"], adv["scope"], "COORDINATED")
        for g in self.gdrive.search_index(clean, limit=30).get("results") or []:
            _add(
                "gdrive",
                f"{g['name']} ({g['size_human']})",
                g["path"],
                f"Category: {g.get('category', 'general')} | MIME: {g.get('mime_type', '')}",
                "GDRIVE DIR" if g.get("is_dir") else "GDRIVE FILE",
            )

        return {
            "ok": True,
            "contract": CISCO_CONTRACT,
            "query": clean,
            "total_matches": len(rows),
            "results": rows[: max(1, min(200, int(limit)))],
            "tokens_used": 0,
            "constitutional": constitutional_metadata(),
        }

    def build_briefing_text(self) -> str:
        c = self.build_inventory()["counts"]
        return (
            f"Cisco Hub Briefing from Zoe and the 9 Sisters. "
            f"GEM integrates {c['gem_subsystems']} native Cisco subsystems including the loopback RESTCONF and IOS-XE console server, "
            f"multi-core IPsec and ACL engine, AnyConnect VPN, Packet Tracer, Webex, and {c['kvm_presets']} enterprise KVM presets. "
            f"Ablation verifies {c['ablation_on_disk']} of {c['ablation_modules']} static Cisco and embedded firmware analyzers on disk, "
            f"alongside {c['advisory_tracks']} coordinated disclosure tracks and {c['gdrive_indexed_items']} indexed Google Drive Cisco items "
            f"totaling {c['gdrive_indexed_human']}. All analysis remains strictly read-only, advisory, and non-clinical."
        )

    def ask_zoe(self, question: str) -> dict[str, Any]:
        q = str(question or "").strip()
        if not q:
            return {"ok": False, "error": "Question must be non-empty", "constitutional": constitutional_metadata()}
        hits = self.search(q, limit=6)["results"]
        ctx = "\n".join(f"- [{r['category']}] {r['title']}: {r['detail'][:140]}" for r in hits) or self.build_briefing_text()
        ans = ""
        src = "deterministic_cisco_index"
        if detect_zoe_llm().get("online"):
            z = query_zoe_llm(f"Cisco Holdings Context:\n{ctx}\n\nQuestion: {q}", system="You are Zoe in GEM. Answer concisely with zero em dashes.", max_tokens=220, temperature=0.2)
            if z.get("ok") and str(z.get("text") or "").strip():
                ans = str(z["text"]).replace("\u2014", " - ").strip()
                src = f"zoe_llm:{z.get('model') or 'local'}"
        if not ans:
            ans = f"Grounded Cisco matches ({len(hits)}): " + " ".join(f"{r['title']}." for r in hits[:4]) if hits else self.build_briefing_text()
        return {"ok": True, "question": q, "answer": ans, "source": src, "constitutional": constitutional_metadata()}

    def speak_via_lume(self, text: str) -> dict[str, Any]:
        return LumeAccessibilityEngine().speak_async(str(text).replace("\u2014", " - "), voice_id=DEFAULT_LUME_VOICE_ID)


def render_gem_cisco_icon_svg() -> str:
    """Crisp Obsidian + Cisco-Blue 9-bar Golden Gate optical bridge icon."""
    heights = [28, 54, 118, 54, 28, 54, 118, 54, 28]
    xs = [36, 58, 80, 102, 124, 146, 168, 190, 212]
    bars = []
    for x, h in zip(xs, heights):
        y = 124 - h // 2
        bars.append(f'  <rect x="{x}" y="{y}" width="11" height="{h}" rx="5.5" fill="url(#ciscoBar)"/>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
        '  <defs>\n'
        '    <linearGradient id="bgC" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#0A192F"/><stop offset="100%" stop-color="#0B1120"/>\n'
        '    </linearGradient>\n'
        '    <linearGradient id="ciscoBar" x1="0" y1="0" x2="0" y2="1">\n'
        '      <stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#0284C7"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="10" y="10" width="236" height="236" rx="46" fill="url(#bgC)" stroke="#38BDF8" stroke-opacity="0.50" stroke-width="4"/>\n'
        + "\n".join(bars)
        + '\n  <rect x="28" y="218" width="200" height="5" rx="2.5" fill="#38BDF8"/>\n'
        '</svg>\n'
    )


def render_gem_cisco_icon_png(size: int, dst: Path) -> Path:
    sz = max(16, min(512, int(size)))
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    heights = [28.0, 54.0, 118.0, 54.0, 28.0, 54.0, 118.0, 54.0, 28.0]
    xs = [36.0, 58.0, 80.0, 102.0, 124.0, 146.0, 168.0, 190.0, 212.0]
    bars = [(x, 124.0 - h / 2.0, x + 11.0, 124.0 + h / 2.0) for x, h in zip(xs, heights)]

    raw = bytearray()
    scale = 256.0 / float(sz)
    for py in range(sz):
        raw.append(0)
        ny = (py + 0.5) * scale
        for px in range(sz):
            nx = (px + 0.5) * scale
            qx = abs(nx - 128.0) - (128.0 - 10.0 - 46.0)
            qy = abs(ny - 128.0) - (128.0 - 10.0 - 46.0)
            dist = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - 46.0
            if dist > 1.5:
                raw.extend((0, 0, 0, 0))
                continue
            alpha = 255 if dist <= -0.5 else int(max(0.0, min(1.0, (1.5 - dist) / 2.0)) * 255)
            r, g, b = 11, 22, 42
            if -4.0 <= dist <= 1.5:
                r, g, b = 56, 189, 248
            elif 218.0 <= ny <= 223.5 and 28.0 <= nx <= 228.0:
                r, g, b = 56, 189, 248
            else:
                for x0, y0, x1, y1 in bars:
                    if x0 <= nx <= x1 and y0 <= ny <= y1:
                        u = (ny - 65.0) / 118.0
                        r = int(56 + (2 - 56) * max(0.0, min(1.0, u)))
                        g = int(189 + (132 - 189) * max(0.0, min(1.0, u)))
                        b = int(248 + (199 - 248) * max(0.0, min(1.0, u)))
                        break
            raw.extend((r, g, b, alpha))
    ihdr = struct.pack(">IIBBBBB", sz, sz, 8, 6, 0, 0, 0)
    dst.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _png_chunk(b"IEND", b""))
    return dst


def cisco_hub_status() -> dict[str, Any]:
    eng = CiscoHubEngine()
    inv = eng.build_inventory()
    return {
        "ok": True,
        "contract": CISCO_CONTRACT,
        "app_id": CISCO_APP_ID,
        "counts": inv["counts"],
        "receipt_sha384": inv["receipt_sha384"],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "CISCO_ABLATION_MODULES",
    "CISCO_ADVISORY_RECORDS",
    "CISCO_APP_ID",
    "CISCO_CLI_COMMANDS",
    "CISCO_CONTRACT",
    "CISCO_GDRIVE_CATEGORIES",
    "CISCO_GEM_SUBSYSTEMS",
    "CiscoHubEngine",
    "DEFAULT_CISCO_DATA_DIR",
    "cisco_hub_status",
    "classify_cisco_gdrive_category",
    "render_gem_cisco_icon_png",
    "render_gem_cisco_icon_svg",
]
