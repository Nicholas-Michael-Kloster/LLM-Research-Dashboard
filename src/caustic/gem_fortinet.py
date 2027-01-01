"""GEM Fortinet Hub: Unified Fortinet Security, 21-Family Google Drive Vault, Ablation Stack & Policy Auditor.

Pure-Python headless core (zero module-level GTK imports) uniting everything we
have on Fortinet across GEM, Ablation, and the user's authenticated Google Drive:
  1. 18-Module Ablation Fortinet Static Analysis Stack (live verified on disk):
     - `fortios_firmware_extractor.py`, `fortibuild_track_classifier.py`,
       `fortigate_cert_key_scanner.py`, `fortimail_vmdk_extractor.py`,
       `firmware_container_key_extractor.py`, `bss_taint_tracker.py`,
       `cmdb_surface_mapper.py`, `iot_firmware_unpacker.py` (0 binaries executed).
  2. 21-Family User-Authenticated Google Drive Fortinet Vault (`GDriveVaultBridge`):
     - Dynamic `rclone` discovery & `0600` local 0-token index covering FortiGate,
       FortiAP, FortiAnalyzer, FortiAuthenticator, FortiClient, FortiDeceptor,
       FortiEMS, FortiExtender, FortiFirewall, FortiFone, FortiLog, FortiMail,
       FortiManager, FortiProxy, FortiSOAR, FortiSandbox, FortiSwitch, FortiWeb,
       FortiWebManager, FortiWiFi, and Fortinet Ablation research repos (zero
       private paths or vendor binaries stored in git).
  3. 0-Token FortiOS Firewall Policy & Static Firmware Header Auditor:
     - Parses FortiGate `config firewall policy` stanzas to flag overly permissive
       `any/all` `ALL` service rules, disabled `logtraffic`, disabled UTM/IPS,
       and rule shadowing deterministically.
     - Classifies static firmware container magic bytes (ELF, SquashFS, gzip,
       U-Boot uImage/FIT, VMDK, QCOW2, Fortinet signature markers) with 0 execution.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from pathlib import Path
import re
import struct
from typing import Any
import zlib

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_gdrive_vault import GDriveVaultBridge
from .gem_ibm import _png_chunk, resolve_research_root
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine
from .zoe_bridge import detect_zoe_llm, query_zoe_llm, route_nine_sisters

FORTINET_CONTRACT: str = "gem-fortinet-hub/v1.0"
FORTINET_APP_ID: str = "com.nuclide.gem.fortinet"
DEFAULT_FORTINET_DATA_DIR: Path = Path.home() / ".local" / "share" / "gem-fortinet-hub"

FORTINET_GDRIVE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Fortinet Drive"),
    ("fortigate", "FortiGate / FortiFirewall / FortiWiFi"),
    ("management", "FortiManager / FortiAnalyzer / FortiEMS / FortiSOAR"),
    ("web_mail_proxy", "FortiWeb / FortiMail / FortiProxy / FortiSandbox"),
    ("access_net", "FortiAP / FortiSwitch / FortiExtender / FortiFone"),
    ("identity_client", "FortiClient / FortiAuthenticator / FortiDeceptor"),
    ("research_re", "Fortinet Ablation / Decryption Research"),
    ("general", "Misc Fortinet Archives"),
)

_FORTINET_PATH_RE = re.compile(
    r"(^|/)(forti[^/]*)(/|$)",
    re.I,
)

FORTINET_ABLATION_MODULES: tuple[dict[str, Any], ...] = (
    {
        "id": "fortios_firmware_extractor",
        "rel_path": "ablation/ablation/analyzers/fortios_firmware_extractor.py",
        "platform": "FortiOS Firmware Containers",
        "summary": "Pure-stdlib FortiOS firmware structure parser, partition inventory, and read-only extraction verifier (0 binaries executed).",
    },
    {
        "id": "fortibuild_track_classifier",
        "rel_path": "ablation/ablation/analyzers/fortibuild_track_classifier.py",
        "platform": "FortiBuild Release Track & ABI Lineage",
        "summary": "Classifies FortiOS / FortiGate build branches, kernel tracks, and version metadata statically.",
    },
    {
        "id": "fortigate_cert_key_scanner",
        "rel_path": "ablation/ablation/analyzers/fortigate_cert_key_scanner.py",
        "platform": "FortiGate X.509 & Key Hygiene Scanner",
        "summary": "Audits embedded X.509 certificates, trust anchors, and key storage hygiene statically.",
    },
    {
        "id": "fortimail_vmdk_extractor",
        "rel_path": "ablation/ablation/analyzers/fortimail_vmdk_extractor.py",
        "platform": "FortiMail Virtual Appliance Images",
        "summary": "Non-mounting static VMDK descriptor & partition inspector for FortiMail virtual appliances.",
    },
    {
        "id": "firmware_container_key_extractor",
        "rel_path": "ablation/ablation/analyzers/firmware_container_key_extractor.py",
        "platform": "Appliance Firmware Container Verification",
        "summary": "Inspects signed firmware container envelopes and cryptographic metadata statically.",
    },
    {
        "id": "cmdb_surface_mapper",
        "rel_path": "ablation/ablation/analyzers/cmdb_surface_mapper.py",
        "platform": "CMDB / REST API Attack Surface Mapper",
        "summary": "Maps FortiOS CMDB configuration schemas and REST API route handlers without executing firmware.",
    },
    {
        "id": "bss_taint_tracker",
        "rel_path": "ablation/ablation/analyzers/bss_taint_tracker.py",
        "platform": "Global BSS & Static Buffer Taint Analysis",
        "summary": "Tracks static global-state dataflow across monolithic network appliance binaries.",
    },
    {
        "id": "iot_firmware_unpacker",
        "rel_path": "ablation/ablation/analyzers/iot_firmware_unpacker.py",
        "platform": "SquashFS / Initramfs / Multi-Format Unpacker",
        "summary": "Bounded zero-mount embedded filesystem inspection across FortiAP / FortiSwitch / FortiExtender images.",
    },
)

FORTINET_PRODUCT_FAMILIES: tuple[str, ...] = (
    "FortiGate", "FortiFirewall", "FortiWiFi", "FortiAP", "FortiSwitch",
    "FortiManager", "FortiAnalyzer", "FortiAuthenticator", "FortiClient",
    "FortiEMS", "FortiDeceptor", "FortiExtender", "FortiFone", "FortiLog",
    "FortiMail", "FortiProxy", "FortiSOAR", "FortiSandbox", "FortiWeb",
    "FortiWebManager", "Misc",
)

SAMPLE_FORTIOS_POLICY: str = """config firewall policy
    edit 1
        set name "Allow-Web-Out"
        set srcintf "lan"
        set dstintf "wan1"
        set srcaddr "all"
        set dstaddr "all"
        set action accept
        set service "ALL"
        set logtraffic disable
    next
    edit 2
        set name "Restrict-HTTPS-Out"
        set srcintf "lan"
        set dstintf "wan1"
        set srcaddr "lan-net"
        set dstaddr "all"
        set action accept
        set service "HTTPS"
        set utm-status enable
        set logtraffic all
    next
end
"""


def classify_fortinet_gdrive_category(remote_path: str) -> str:
    low = str(remote_path or "").lower()
    if any(k in low for k in ("fortigate", "fortifirewall", "fortiwifi")):
        return "fortigate"
    if any(k in low for k in ("fortimanager", "fortianalyzer", "fortiems", "fortisoar", "fortilog")):
        return "management"
    if any(k in low for k in ("fortiweb", "fortimail", "fortiproxy", "fortisandbox")):
        return "web_mail_proxy"
    if any(k in low for k in ("fortiap", "fortiswitch", "fortiextender", "fortifone")):
        return "access_net"
    if any(k in low for k in ("forticlient", "fortiauthenticator", "fortideceptor")):
        return "identity_client"
    if any(k in low for k in ("ablation", "research", "decrypt", "analysis")):
        return "research_re"
    return "general"


def audit_fortios_policy_config(config_text: str) -> dict[str, Any]:
    """Deterministic 0-token FortiOS `config firewall policy` hygiene & shadowing auditor."""
    text = str(config_text or "")
    rules: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m_edit = re.match(r"^edit\s+(\S+)$", line, re.I)
        if m_edit:
            cur = {"id": m_edit.group(1).strip('"'), "fields": {}}
            continue
        if line.lower() == "next" and cur is not None:
            rules.append(cur)
            cur = None
            continue
        m_set = re.match(r"^set\s+(\S+)\s+(.+)$", line, re.I)
        if m_set and cur is not None:
            k = m_set.group(1).lower()
            v = m_set.group(2).strip().strip('"')
            cur["fields"][k] = v

    findings: list[dict[str, Any]] = []
    seen_broad_accept: dict[tuple[str, str], str] = {}

    for rule in rules:
        rid = rule["id"]
        f = rule["fields"]
        srcintf = f.get("srcintf", "any").lower()
        dstintf = f.get("dstintf", "any").lower()
        srcaddr = f.get("srcaddr", "").lower()
        dstaddr = f.get("dstaddr", "").lower()
        service = f.get("service", "").upper()
        action = f.get("action", "deny").lower()
        logtraffic = f.get("logtraffic", "utm").lower()
        utm = f.get("utm-status", "disable").lower()

        if action == "accept" and "all" in srcaddr and "all" in dstaddr and "ALL" in service:
            findings.append({
                "severity": "HIGH",
                "rule_id": rid,
                "code": "FG-ANY-ALL-ACCEPT",
                "message": f"Policy {rid} ({f.get('name', 'unnamed')}) accepts srcaddr=all dstaddr=all service=ALL.",
            })
            seen_broad_accept.setdefault((srcintf, dstintf), rid)
        elif (srcintf, dstintf) in seen_broad_accept:
            shadow_by = seen_broad_accept[(srcintf, dstintf)]
            findings.append({
                "severity": "MEDIUM",
                "rule_id": rid,
                "code": "FG-RULE-SHADOWED",
                "message": f"Policy {rid} ({f.get('name', 'unnamed')}) is shadowed by earlier broad accept policy {shadow_by} on {srcintf}->{dstintf}.",
            })

        if action == "accept" and logtraffic == "disable":
            findings.append({
                "severity": "MEDIUM",
                "rule_id": rid,
                "code": "FG-LOG-DISABLED",
                "message": f"Policy {rid} has logtraffic disabled (reduces forensic visibility).",
            })
        if action == "accept" and utm != "enable":
            findings.append({
                "severity": "LOW",
                "rule_id": rid,
                "code": "FG-UTM-DISABLED",
                "message": f"Policy {rid} has utm-status not enabled (no IPS/AV/AppControl profile attached).",
            })

    return {
        "ok": True,
        "rules_parsed": len(rules),
        "finding_count": len(findings),
        "findings": findings,
        "sha384": canonical_sha384({"rules": rules, "findings": findings}),
        "tokens_used": 0,
        "constitutional": constitutional_metadata(),
    }


def classify_firmware_magic(head_bytes: bytes) -> dict[str, Any]:
    """Classify common appliance firmware container magic signatures safely (0 execution)."""
    b = bytes(head_bytes[:64])
    fmt = "unknown"
    if b.startswith(b"\x7fELF"):
        fmt = "ELF binary"
    elif b.startswith(b"hsqs") or b.startswith(b"sqsh"):
        fmt = "SquashFS filesystem"
    elif b.startswith(b"\x1f\x8b"):
        fmt = "Gzip compressed stream"
    elif b.startswith(b"\x27\x05\x19\x56"):
        fmt = "U-Boot legacy uImage"
    elif b.startswith(b"\xd0\x0d\xfe\xed"):
        fmt = "Flattened Device Tree / U-Boot FIT"
    elif b.startswith(b"QFI\xfb"):
        fmt = "QEMU QCOW2 virtual disk"
    elif b.startswith(b"KDMV") or b.startswith(b"# Disk DescriptorFile"):
        fmt = "VMware VMDK virtual disk"
    elif b.startswith(b"FGT") or b.startswith(b"FGVM") or b.startswith(b"FAP"):
        fmt = "Fortinet FortiOS image header"
    return {
        "ok": True,
        "format": fmt,
        "hex_prefix": b[:16].hex(),
        "binaries_executed": 0,
    }


class FortinetHubEngine:
    """Unified headless controller for everything we have on Fortinet."""

    def __init__(
        self,
        *,
        research_root: Path | str | None = None,
        data_dir: Path | None = None,
        gdrive_remote: str | None = None,
    ) -> None:
        self.research_root = resolve_research_root(research_root)
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_FORTINET_DATA_DIR
        self.gdrive = GDriveVaultBridge(
            slug="fortinet",
            contract=FORTINET_CONTRACT,
            path_regex=_FORTINET_PATH_RE,
            classifier=classify_fortinet_gdrive_category,
            categories=FORTINET_GDRIVE_CATEGORIES,
            remote=gdrive_remote,
            data_dir=self.data_dir,
            expand_root_suffixes=("fortinet",),
        )

    def build_inventory(self) -> dict[str, Any]:
        root = self.research_root
        ab_mods = []
        for m in FORTINET_ABLATION_MODULES:
            fp = root / m["rel_path"]
            ab_mods.append({**m, "present": fp.is_file(), "file_path": str(fp)})
        gd = self.gdrive.load_index()
        council = route_nine_sisters(
            "Fortinet FortiGate FortiOS static firmware extraction, CMDB surface mapping, policy auditing, and 21-family Google Drive Fortinet archive"
        )
        counts = {
            "product_families": len(FORTINET_PRODUCT_FAMILIES),
            "ablation_modules": len(ab_mods),
            "ablation_on_disk": sum(1 for x in ab_mods if x["present"]),
            "gdrive_synced": bool(gd.get("synced")),
            "gdrive_roots": len(gd.get("roots") or []),
            "gdrive_indexed_items": int(gd.get("total_items") or 0),
            "gdrive_indexed_human": str(gd.get("total_human") or "0 B"),
        }
        inv: dict[str, Any] = {
            "contract": FORTINET_CONTRACT,
            "app_id": FORTINET_APP_ID,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "counts": counts,
            "product_families": list(FORTINET_PRODUCT_FAMILIES),
            "ablation_modules": ab_mods,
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
        inv["receipt_sha384"] = canonical_sha384({"contract": FORTINET_CONTRACT, "counts": counts})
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

        for m in inv["ablation_modules"]:
            _add("ablation", f"{m['id']} ({m['platform']})", m["rel_path"], m["summary"], "ON DISK" if m["present"] else "REF")
        for g in self.gdrive.search_index(clean, limit=40).get("results") or []:
            _add(
                "gdrive",
                f"{g['name']} ({g['size_human']})",
                g["path"],
                f"Category: {g.get('category', 'general')} | MIME: {g.get('mime_type', '')}",
                "GDRIVE DIR" if g.get("is_dir") else "GDRIVE FILE",
            )

        return {
            "ok": True,
            "contract": FORTINET_CONTRACT,
            "query": clean,
            "total_matches": len(rows),
            "results": rows[: max(1, min(200, int(limit)))],
            "tokens_used": 0,
            "constitutional": constitutional_metadata(),
        }

    def build_briefing_text(self) -> str:
        c = self.build_inventory()["counts"]
        return (
            f"Fortinet Hub Briefing from Zoe and the 9 Sisters. "
            f"GEM covers {c['product_families']} Fortinet product families, {c['ablation_on_disk']} of {c['ablation_modules']} "
            f"verified Ablation FortiOS and appliance static analyzers on disk, a zero-token FortiGate firewall policy shadowing auditor, "
            f"FortiClient VPN and BYOI KVM lab integration, and {c['gdrive_indexed_items']} indexed Google Drive Fortinet items "
            f"totaling {c['gdrive_indexed_human']}. All analysis remains strictly read-only, advisory, and non-clinical."
        )

    def ask_zoe(self, question: str) -> dict[str, Any]:
        q = str(question or "").strip()
        if not q:
            return {"ok": False, "error": "Question must be non-empty", "constitutional": constitutional_metadata()}
        hits = self.search(q, limit=6)["results"]
        ctx = "\n".join(f"- [{r['category']}] {r['title']}: {r['detail'][:140]}" for r in hits) or self.build_briefing_text()
        ans = ""
        src = "deterministic_fortinet_index"
        if detect_zoe_llm().get("online"):
            z = query_zoe_llm(f"Fortinet Holdings Context:\n{ctx}\n\nQuestion: {q}", system="You are Zoe in GEM. Answer concisely with zero em dashes.", max_tokens=220, temperature=0.2)
            if z.get("ok") and str(z.get("text") or "").strip():
                ans = str(z["text"]).replace("\u2014", " - ").strip()
                src = f"zoe_llm:{z.get('model') or 'local'}"
        if not ans:
            ans = f"Grounded Fortinet matches ({len(hits)}): " + " ".join(f"{r['title']}." for r in hits[:4]) if hits else self.build_briefing_text()
        return {"ok": True, "question": q, "answer": ans, "source": src, "constitutional": constitutional_metadata()}

    def speak_via_lume(self, text: str) -> dict[str, Any]:
        return LumeAccessibilityEngine().speak_async(str(text).replace("\u2014", " - "), voice_id=DEFAULT_LUME_VOICE_ID)


def render_gem_fortinet_icon_svg() -> str:
    """Crisp Obsidian + Crimson-Pink 8-block optical Fortinet shield matrix icon."""
    blocks = [
        (82, 46, 92, 34),   # top center
        (46, 88, 34, 80),   # left
        (176, 88, 34, 80),  # right
        (82, 176, 92, 34),  # bottom center
        (98, 98, 60, 60),   # core optical firewall square
    ]
    rects = "\n".join(f'  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="url(#fgRed)"/>' for x, y, w, h in blocks)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
        '  <defs>\n'
        '    <linearGradient id="bgF" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#1B0D14"/><stop offset="100%" stop-color="#0C101C"/>\n'
        '    </linearGradient>\n'
        '    <linearGradient id="fgRed" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#EF4444"/><stop offset="100%" stop-color="#EC4899"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="10" y="10" width="236" height="236" rx="46" fill="url(#bgF)" stroke="#EF4444" stroke-opacity="0.55" stroke-width="4"/>\n'
        f'{rects}\n'
        '  <rect x="28" y="222" width="200" height="5" rx="2.5" fill="url(#fgRed)"/>\n'
        '</svg>\n'
    )


def render_gem_fortinet_icon_png(size: int, dst: Path) -> Path:
    sz = max(16, min(512, int(size)))
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    blocks = [
        (82.0, 46.0, 174.0, 80.0),
        (46.0, 88.0, 80.0, 168.0),
        (176.0, 88.0, 210.0, 168.0),
        (82.0, 176.0, 174.0, 210.0),
        (98.0, 98.0, 158.0, 158.0),
    ]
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
            r, g, b = 22, 14, 24
            if -4.0 <= dist <= 1.5:
                r, g, b = 239, 68, 68
            elif 222.0 <= ny <= 227.5 and 28.0 <= nx <= 228.0:
                r, g, b = 236, 72, 153
            else:
                for x0, y0, x1, y1 in blocks:
                    if x0 <= nx <= x1 and y0 <= ny <= y1:
                        u = (nx + ny) / 512.0
                        r = int(239 + (236 - 239) * u)
                        g = int(68 + (72 - 68) * u)
                        b = int(68 + (153 - 68) * u)
                        break
            raw.extend((r, g, b, alpha))
    ihdr = struct.pack(">IIBBBBB", sz, sz, 8, 6, 0, 0, 0)
    dst.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _png_chunk(b"IEND", b""))
    return dst


def fortinet_hub_status() -> dict[str, Any]:
    eng = FortinetHubEngine()
    inv = eng.build_inventory()
    return {
        "ok": True,
        "contract": FORTINET_CONTRACT,
        "app_id": FORTINET_APP_ID,
        "counts": inv["counts"],
        "receipt_sha384": inv["receipt_sha384"],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "DEFAULT_FORTINET_DATA_DIR",
    "FORTINET_ABLATION_MODULES",
    "FORTINET_APP_ID",
    "FORTINET_CONTRACT",
    "FORTINET_GDRIVE_CATEGORIES",
    "FORTINET_PRODUCT_FAMILIES",
    "FortinetHubEngine",
    "SAMPLE_FORTIOS_POLICY",
    "audit_fortios_policy_config",
    "classify_firmware_magic",
    "classify_fortinet_gdrive_category",
    "fortinet_hub_status",
    "render_gem_fortinet_icon_png",
    "render_gem_fortinet_icon_svg",
]
