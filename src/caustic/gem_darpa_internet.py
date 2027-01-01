"""GEM-N Embedded DARPA Internet Core + Optical Vision, Camera & Firmware Static Vault.

Embeds DARPA's foundational Internet architecture directly into GEM-N alongside
a defensive, read-only Optical Vision, Camera & Embedded Firmware vault:
  1. **ARPANET (1969) -> Modern Internet RFC Atlas**:
     - Canonical packet-switching lineage from DARPA/BBN Interface Message
       Processors (UCLA, SRI, UCSB, Utah) through TCP/IP Flag Day (1983), DNS,
       BGP-4, TLS 1.3, QUIC/HTTP/3, plus Nuclide's DARPA Operational
       Metacognition white-paper lineage.
  2. **GEM-N Synchronous Packet-Switching & Protocol State-Machine Engine**:
     - Interactive multi-node ARPANET / Autonomous System topology with live
       link-cut rerouting (Dijkstra), Halbwachs past-time safety invariants
       (`never(route_loop)`, `always(ttl > 0)`), and Kloster `A_tau(route_options)`
       multipath diversity scoring.
     - Deterministic RFC 9293 TCP 3-way handshake + AIMD congestion window (`cwnd`),
       RFC 4271 BGP-4 FSM + RPKI ROA route-hijack detector, and RFC 1035 DNS
       iterative resolution tracer.
  3. **Camera, Optical Vision & Embedded Firmware Vault (Google Drive + Local)**:
     - User-authenticated read-only `rclone` Google Drive vault covering AXIS
       camera firmware/EAP/SBOM/MIB archives, Video/VMS, Enigma2, Huawei/TencentOS
       embedded firmware, Ablation's Camera/VMS static-RE company index, and local
       V4L2 optical diagnostics.
     - Strictly defensive static firmware/SBOM/optics inspection: `0` binaries
       executed, `0` disk images mounted, `0` private Drive paths in git, `0`
       unauthorized surveillance or biometric PII collection.
  4. **GEM-N Loopback Service Matrix & Isolated Browser Bridge**:
     - Live read-only loopback probe of active GEM-N ports (`:8770`, `:8088`,
       `:11434`, `:8774`, `:18443`, `:12323`, `:8766`, `:8767`) with SHA-384
       receipts and Zoe/Lume briefings.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import heapq
import math
from pathlib import Path
import re
import socket
import struct
from typing import Any
import zlib

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_gdrive_vault import GDriveVaultBridge
from .gem_ibm import _png_chunk, resolve_research_root
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine
from .zoe_bridge import detect_zoe_llm, query_zoe_llm, route_nine_sisters

DARPA_INTERNET_CONTRACT: str = "gem-n-darpa-internet/v1.0"
DARPA_INTERNET_APP_ID: str = "com.nuclide.gem.darpa_internet"
DEFAULT_DARPA_DATA_DIR: Path = Path.home() / ".local" / "share" / "gem-darpa-internet"

CAMERA_FW_GDRIVE_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Camera / Vision / FW"),
    ("axis_camera", "AXIS Camera / EAP / SBOM / MIB"),
    ("video_vms", "Video / VMS / ONVIF"),
    ("embedded_fw", "Enigma2 / Huawei / TencentOS FW"),
    ("darpa_docs", "DARPA & Networking Papers"),
    ("general", "Other Vision & FW Archives"),
)

_CAMERA_FW_PATH_RE = re.compile(
    r"(^|/)(axis|video[^/]*|vms[^/]*|enigma2[^/]*|tencentos[^/]*|huawei[^/]*|darpa[^/]*|camera[^/]*|firmware[^/]*)(/|$)",
    re.I,
)

# Canonical DARPA -> IETF Internet RFC Atlas
DARPA_RFC_ATLAS: tuple[dict[str, Any], ...] = (
    {"rfc": "RFC 1", "year": 1969, "layer": "ARPANET", "title": "Host Software (UCLA / Steve Crocker)", "summary": "First Request for Comments defining ARPANET host-to-IMP interface messages."},
    {"rfc": "RFC 768", "year": 1980, "layer": "Transport", "title": "User Datagram Protocol (UDP)", "summary": "Stateless connectionless datagram transport over IP."},
    {"rfc": "RFC 791", "year": 1981, "layer": "Internet", "title": "Internet Protocol (IPv4) - DARPA Internet Program", "summary": "Defines best-effort connectionless datagram addressing, TTL, and fragmentation."},
    {"rfc": "RFC 792", "year": 1981, "layer": "Internet", "title": "Internet Control Message Protocol (ICMP)", "summary": "Network diagnostics, unreachable signaling, and echo request/reply."},
    {"rfc": "RFC 793 / 9293", "year": 1981, "layer": "Transport", "title": "Transmission Control Protocol (TCP)", "summary": "Reliable ordered byte stream with 3-way handshake, sliding window, and AIMD congestion control."},
    {"rfc": "RFC 1034 / 1035", "year": 1987, "layer": "Application", "title": "Domain Name System (DNS)", "summary": "Hierarchical distributed naming tree resolving domain labels to IP records."},
    {"rfc": "RFC 4271", "year": 2006, "layer": "Routing", "title": "Border Gateway Protocol 4 (BGP-4)", "summary": "Inter-Autonomous-System path-vector routing unifying the global Internet."},
    {"rfc": "RFC 6811", "year": 2013, "layer": "Routing Security", "title": "BGP Prefix Origin Validation (RPKI ROA)", "summary": "Cryptographic route-origin attestations defending BGP against prefix hijacks."},
    {"rfc": "RFC 8446", "year": 2018, "layer": "Security", "title": "Transport Layer Security (TLS 1.3)", "summary": "1-RTT forward-secret authenticated encryption for Internet transport."},
    {"rfc": "RFC 9000 / 9114", "year": 2021, "layer": "Transport / App", "title": "QUIC & HTTP/3", "summary": "UDP-based multiplexed encrypted transport eliminating TCP head-of-line blocking."},
)

# Authentic 1969 ARPANET 4-Node IMP Core extended with modern IXP/AS backbone links
DEFAULT_ARPANET_NODES: tuple[dict[str, Any], ...] = (
    {"id": "IMP-1-UCLA", "label": "UCLA (Sigma 7, 1969)", "asn": 64501, "role": "Origin IMP"},
    {"id": "IMP-2-SRI", "label": "SRI (SDS 940, 1969)", "asn": 64502, "role": "NIC / Naming IMP"},
    {"id": "IMP-3-UCSB", "label": "UCSB (IBM 360/75, 1969)", "asn": 64503, "role": "Interactive Math IMP"},
    {"id": "IMP-4-UTAH", "label": "Utah (PDP-10, 1969)", "asn": 64504, "role": "3D Graphics IMP"},
    {"id": "IXP-DARPA-CORE", "label": "GEM-N Packet Backbone", "asn": 64510, "role": "Modern BGP IXP"},
    {"id": "EDGE-GEM-N", "label": "GEM-N Local Loopback", "asn": 64512, "role": "Halbwachs Guarded Edge"},
)

DEFAULT_ARPANET_LINKS: tuple[tuple[str, str, int], ...] = (
    ("IMP-1-UCLA", "IMP-2-SRI", 12),
    ("IMP-1-UCLA", "IMP-3-UCSB", 6),
    ("IMP-2-SRI", "IMP-3-UCSB", 11),
    ("IMP-2-SRI", "IMP-4-UTAH", 22),
    ("IMP-3-UCSB", "IXP-DARPA-CORE", 15),
    ("IMP-4-UTAH", "IXP-DARPA-CORE", 18),
    ("IXP-DARPA-CORE", "EDGE-GEM-N", 4),
    ("IMP-1-UCLA", "EDGE-GEM-N", 31),
)

ABLATION_CAMERA_VMS_ECOSYSTEM: tuple[dict[str, Any], ...] = (
    {"vendor": "AXIS Communications", "focus": "ACAP .eap packages, Camera Station Pro SBOM, Body Worn firmware, SNMP MIBs (AXIS_1201/1205)"},
    {"vendor": "Hikvision / HiSilicon", "focus": "Embedded ARM/MIPS ISP firmware, SquashFS/U-Boot static rootfs analysis"},
    {"vendor": "Genetec / Milestone / Avigilon", "focus": "Enterprise VMS software packaging & protocol surface inventory"},
    {"vendor": "AxxonSoft / Cognex / Hanwha Vision", "focus": "Industrial optical vision & camera control stack metadata"},
    {"vendor": "Herta Security / Digifort / Exacq / Luxriot", "focus": "Optical vision & VMS defensive static security auditing (0 unauthorized biometrics)"},
)

GEM_N_LOOPBACK_SERVICES: tuple[tuple[int, str], ...] = (
    (8770, "Zoe Unified Desktop"),
    (8088, "Zoe Local LLM (Qwen4)"),
    (11434, "Local Ollama Fleet"),
    (8774, "GEM Rome OS"),
    (8766, "Kokoro / Lume Voice"),
    (8767, "Zoe Talk Bridge"),
    (18443, "GEM Cisco RESTCONF"),
    (12323, "GEM Cisco IOS-XE CLI"),
)


def classify_camera_fw_gdrive_category(remote_path: str) -> str:
    low = str(remote_path or "").lower()
    if "axis" in low:
        return "axis_camera"
    if any(k in low for k in ("video", "onvif", "vms", "camera")):
        return "video_vms"
    if any(k in low for k in ("enigma2", "huawei", "tencent", "firmware", "embedded")):
        return "embedded_fw"
    if "darpa" in low or "rfc" in low:
        return "darpa_docs"
    return "general"


class DarpaInternetSimulator:
    """Clean-room deterministic ARPANET/Internet packet-switching & protocol FSM core for GEM-N."""

    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: dict(n) for n in DEFAULT_ARPANET_NODES}
        self.links: list[dict[str, Any]] = [
            {"a": a, "b": b, "latency_ms": lat, "up": True}
            for a, b, lat in DEFAULT_ARPANET_LINKS
        ]
        # RPKI Route Origin Authorizations (prefix -> authorized ASN)
        self.rpki_roas: dict[str, int] = {
            "10.196.9.0/24": 64501,
            "10.198.3.0/24": 64502,
            "192.0.2.0/24": 64510,
            "198.51.100.0/24": 64512,
        }

    def set_link_state(self, node_a: str, node_b: str, up: bool) -> dict[str, Any]:
        for lk in self.links:
            if {lk["a"], lk["b"]} == {node_a, node_b}:
                lk["up"] = bool(up)
                return {"ok": True, "link": dict(lk)}
        return {"ok": False, "error": f"Link {node_a} <-> {node_b} not found"}

    def route_packet(self, src: str, dst: str, *, ttl: int = 16) -> dict[str, Any]:
        """Compute shortest path + Halbwachs loop-free invariant + Kloster A_tau path diversity."""
        if src not in self.nodes or dst not in self.nodes:
            return {"ok": False, "error": f"Unknown IMP/AS node: {src} -> {dst}"}
        adj: dict[str, list[tuple[str, int]]] = {nid: [] for nid in self.nodes}
        for lk in self.links:
            if lk["up"]:
                adj[lk["a"]].append((lk["b"], int(lk["latency_ms"])))
                adj[lk["b"]].append((lk["a"], int(lk["latency_ms"])))

        # Dijkstra shortest path
        pq: list[tuple[int, str, list[str]]] = [(0, src, [src])]
        best_cost: dict[str, int] = {}
        shortest_path: list[str] = []
        shortest_ms = -1
        while pq:
            cost, u, path = heapq.heappop(pq)
            if u in best_cost:
                continue
            best_cost[u] = cost
            if u == dst:
                shortest_path = path
                shortest_ms = cost
                break
            for v, w in adj[u]:
                if v not in best_cost:
                    heapq.heappush(pq, (cost + w, v, path + [v]))

        # Count simple loop-free paths (<= 6 hops) for Kloster A_tau route diversity
        all_paths: list[tuple[int, list[str]]] = []

        def _dfs(u: str, cur_cost: int, visited: list[str]) -> None:
            if u == dst:
                all_paths.append((cur_cost, list(visited)))
                return
            if len(visited) >= 6:
                return
            for v, w in adj[u]:
                if v not in visited:
                    visited.append(v)
                    _dfs(v, cur_cost + w, visited)
                    visited.pop()

        _dfs(src, 0, [src])
        all_paths.sort(key=lambda x: x[0])

        # Softmax weights over inverse latency -> Kloster A_tau(0.12) viable route count
        a_tau_routes = 0
        if all_paths:
            weights = [math.exp(-c / 20.0) for c, _ in all_paths]
            z = sum(weights) or 1.0
            probs = [w / z for w in weights]
            a_tau_routes = sum(1 for p in probs if p > 0.12)

        hops = max(0, len(shortest_path) - 1) if shortest_path else 0
        loop_free = len(shortest_path) == len(set(shortest_path))
        ttl_ok = bool(shortest_path) and (ttl - hops) > 0
        return {
            "ok": bool(shortest_path),
            "src": src,
            "dst": dst,
            "reachable": bool(shortest_path),
            "path": shortest_path,
            "hops": hops,
            "rtt_ms": shortest_ms * 2 if shortest_ms >= 0 else -1,
            "ttl_remaining": (ttl - hops) if shortest_path else 0,
            "viable_paths_total": len(all_paths),
            "kloster_a_tau_routes": a_tau_routes,
            "halbwachs_invariants": {
                "never_route_loop": loop_free,
                "always_ttl_positive": ttl_ok,
            },
            "sha384": canonical_sha384({"src": src, "dst": dst, "path": shortest_path, "rtt_ms": shortest_ms * 2}),
        }

    def simulate_tcp_aimd(self, *, rtts: int = 8, loss_at_rtt: int = 5) -> dict[str, Any]:
        """Deterministic RFC 9293 TCP 3-way handshake + slow-start / AIMD congestion control."""
        handshake = [
            "1. CLIENT -> SERVER : SYN (seq=1000, MSS=1460)",
            "2. SERVER -> CLIENT : SYN-ACK (seq=5000, ack=1001)",
            "3. CLIENT -> SERVER : ACK (seq=1001, ack=5001) [ESTABLISHED]",
        ]
        cwnd = 1.0
        ssthresh = 16.0
        trace: list[dict[str, Any]] = []
        for rtt in range(1, max(2, min(24, int(rtts))) + 1):
            event = "ACK"
            if rtt == loss_at_rtt:
                ssthresh = max(2.0, cwnd / 2.0)
                cwnd = ssthresh
                event = "3-DUP-ACK_FAST_RECOVERY"
            elif cwnd < ssthresh:
                cwnd *= 2.0
                event = "SLOW_START"
            else:
                cwnd += 1.0
                event = "AIMD_CONGESTION_AVOIDANCE"
            trace.append({"rtt": rtt, "cwnd_mss": round(cwnd, 2), "ssthresh": round(ssthresh, 2), "event": event})
        return {"ok": True, "handshake": handshake, "trace": trace}

    def validate_bgp_announcement(self, prefix: str, origin_asn: int, as_path: list[int]) -> dict[str, Any]:
        """RFC 4271 AS-path loop check + RFC 6811 RPKI ROA hijack detector."""
        loop_detected = len(as_path) != len(set(as_path))
        expected_asn = self.rpki_roas.get(prefix.strip())
        if expected_asn is None:
            rpki = "NOT_FOUND"
        elif int(origin_asn) == int(expected_asn):
            rpki = "VALID"
        else:
            rpki = "INVALID_HIJACK_BLOCKED"
        accepted = (not loop_detected) and (rpki != "INVALID_HIJACK_BLOCKED")
        return {
            "ok": True,
            "prefix": prefix,
            "origin_asn": int(origin_asn),
            "as_path": list(as_path),
            "as_path_loop": loop_detected,
            "rpki_status": rpki,
            "expected_asn": expected_asn,
            "route_accepted": accepted,
            "halbwachs_invariant": "PREEMPT_INVALID_ORIGIN" if not accepted else "ACCEPT_VERIFIED",
        }

    def trace_dns_resolution(self, hostname: str) -> dict[str, Any]:
        """Deterministic RFC 1035 iterative DNS delegation trace (zero external network calls)."""
        clean = str(hostname or "www.nuclide-research.com").strip().strip(".").lower()
        labels = [p for p in clean.split(".") if p]
        tld = labels[-1] if labels else "com"
        zone = ".".join(labels[-2:]) if len(labels) >= 2 else clean
        steps = [
            f"1. Stub Resolver -> Recursive Resolver: QNAME={clean} QTYPE=A",
            f"2. Recursive -> Root Hint (a.root-servers.net): Referral -> .{tld} TLD NS",
            f"3. Recursive -> .{tld} TLD NS: Referral -> Authoritative NS for {zone}",
            f"4. Recursive -> Authoritative NS ({zone}): Answer + DNSSEC RRSIG verified",
        ]
        return {"ok": True, "qname": clean, "tld": tld, "zone": zone, "steps": steps}


def probe_loopback_services(timeout: float = 0.25) -> list[dict[str, Any]]:
    """Fast non-invasive TCP connect probe of local GEM-N loopback services (127.0.0.1 only)."""
    out: list[dict[str, Any]] = []
    for port, label in GEM_N_LOOPBACK_SERVICES:
        online = False
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=timeout):
                online = True
        except OSError:
            online = False
        out.append({"host": "127.0.0.1", "port": port, "label": label, "online": online})
    return out


class DarpaInternetEngine:
    """Unified GEM-N DARPA Internet + Optical Vision/Camera/Firmware Hub controller."""

    def __init__(
        self,
        *,
        research_root: Path | str | None = None,
        data_dir: Path | None = None,
        gdrive_remote: str | None = None,
    ) -> None:
        self.research_root = resolve_research_root(research_root)
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DARPA_DATA_DIR
        self.sim = DarpaInternetSimulator()
        self.camera_gdrive = GDriveVaultBridge(
            slug="camera_fw",
            contract=DARPA_INTERNET_CONTRACT,
            path_regex=_CAMERA_FW_PATH_RE,
            classifier=classify_camera_fw_gdrive_category,
            categories=CAMERA_FW_GDRIVE_CATEGORIES,
            remote=gdrive_remote,
            data_dir=self.data_dir,
            expand_root_suffixes=("tencentos & huawei firmware",),
        )

    def build_inventory(self, *, probe_ports: bool = False) -> dict[str, Any]:
        gd = self.camera_gdrive.load_index()
        ports = probe_loopback_services() if probe_ports else [
            {"host": "127.0.0.1", "port": p, "label": lbl, "online": False}
            for p, lbl in GEM_N_LOOPBACK_SERVICES
        ]
        v4l2_devices = sorted(str(p) for p in Path("/dev").glob("video*")) if Path("/dev").is_dir() else []
        council = route_nine_sisters(
            "DARPA Internet ARPANET TCP/IP BGP DNS embedded in GEM-N with optical camera firmware and SBOM static verification"
        )
        counts = {
            "rfcs": len(DARPA_RFC_ATLAS),
            "arpanet_nodes": len(self.sim.nodes),
            "arpanet_links_up": sum(1 for l in self.sim.links if l["up"]),
            "camera_vms_vendors": len(ABLATION_CAMERA_VMS_ECOSYSTEM),
            "local_v4l2_devices": len(v4l2_devices),
            "loopback_services_online": sum(1 for p in ports if p["online"]),
            "gdrive_synced": bool(gd.get("synced")),
            "gdrive_roots": len(gd.get("roots") or []),
            "gdrive_indexed_items": int(gd.get("total_items") or 0),
            "gdrive_indexed_human": str(gd.get("total_human") or "0 B"),
        }
        inv: dict[str, Any] = {
            "contract": DARPA_INTERNET_CONTRACT,
            "app_id": DARPA_INTERNET_APP_ID,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "counts": counts,
            "rfcs": list(DARPA_RFC_ATLAS),
            "camera_vms_ecosystem": list(ABLATION_CAMERA_VMS_ECOSYSTEM),
            "local_v4l2_devices": v4l2_devices,
            "loopback_services": ports,
            "gdrive_summary": {
                "synced": bool(gd.get("synced")),
                "remote": gd.get("remote") or f"{self.camera_gdrive.remote}:",
                "total_items": int(gd.get("total_items") or 0),
                "total_human": str(gd.get("total_human") or "0 B"),
                "roots": gd.get("roots") or [],
                "category_counts": gd.get("category_counts") or {},
                "receipt_sha384": str(gd.get("receipt_sha384") or ""),
            },
            "council": council,
            "constitutional": constitutional_metadata(),
        }
        inv["receipt_sha384"] = canonical_sha384({"contract": DARPA_INTERNET_CONTRACT, "counts": counts})
        return inv

    def build_briefing_text(self) -> str:
        c = self.build_inventory(probe_ports=False)["counts"]
        return (
            f"DARPA Internet and GEM-N Optical Firmware Briefing from Zoe and the 9 Sisters. "
            f"GEM-N embeds DARPA's packet-switching lineage across {c['rfcs']} canonical RFCs, a {c['arpanet_nodes']}-node "
            f"ARPANET IMP and BGP simulator with Halbwachs loop-free invariants and Kloster multipath diversity, "
            f"TCP AIMD congestion control, and RPKI hijack validation. "
            f"The Optical Vision and Camera Firmware Vault indexes {c['gdrive_indexed_items']} Google Drive items "
            f"totaling {c['gdrive_indexed_human']} across AXIS, Video/VMS, Enigma2, and embedded firmware strictly for "
            f"defensive zero-execution static analysis. All outputs remain advisory and non-clinical."
        )

    def ask_zoe(self, question: str) -> dict[str, Any]:
        q = str(question or "").strip()
        if not q:
            return {"ok": False, "error": "Question must be non-empty", "constitutional": constitutional_metadata()}
        ans = ""
        src = "deterministic_darpa_internet"
        if detect_zoe_llm().get("online"):
            z = query_zoe_llm(f"Context:\n{self.build_briefing_text()}\n\nQuestion: {q}", system="You are Zoe in GEM-N. Answer concisely with zero em dashes.", max_tokens=220, temperature=0.2)
            if z.get("ok") and str(z.get("text") or "").strip():
                ans = str(z["text"]).replace("\u2014", " - ").strip()
                src = f"zoe_llm:{z.get('model') or 'local'}"
        if not ans:
            ans = self.build_briefing_text()
        return {"ok": True, "question": q, "answer": ans, "source": src, "constitutional": constitutional_metadata()}

    def speak_via_lume(self, text: str) -> dict[str, Any]:
        return LumeAccessibilityEngine().speak_async(str(text).replace("\u2014", " - "), voice_id=DEFAULT_LUME_VOICE_ID)


def render_gem_darpa_internet_icon_svg() -> str:
    """Crisp Obsidian + ARPANET 4-Node IMP Constellation optical icon."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
        '  <defs>\n'
        '    <linearGradient id="bgD" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#0B1224"/><stop offset="100%" stop-color="#140D22"/>\n'
        '    </linearGradient>\n'
        '    <linearGradient id="netLine" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0%" stop-color="#60A5FA"/><stop offset="100%" stop-color="#EC4899"/>\n'
        '    </linearGradient>\n'
        '  </defs>\n'
        '  <rect x="10" y="10" width="236" height="236" rx="46" fill="url(#bgD)" stroke="#60A5FA" stroke-opacity="0.50" stroke-width="4"/>\n'
        '  <g stroke="url(#netLine)" stroke-width="7" stroke-linecap="round">\n'
        '    <line x1="66" y1="74" x2="190" y2="74"/>\n'
        '    <line x1="66" y1="74" x2="66" y2="178"/>\n'
        '    <line x1="190" y1="74" x2="190" y2="178"/>\n'
        '    <line x1="66" y1="178" x2="190" y2="178"/>\n'
        '    <line x1="66" y1="74" x2="190" y2="178"/>\n'
        '    <line x1="190" y1="74" x2="66" y2="178"/>\n'
        '  </g>\n'
        '  <circle cx="66" cy="74" r="18" fill="#2563EB" stroke="#E2E8F0" stroke-width="4"/>\n'
        '  <circle cx="190" cy="74" r="18" fill="#3B82F6" stroke="#E2E8F0" stroke-width="4"/>\n'
        '  <circle cx="66" cy="178" r="18" fill="#EC4899" stroke="#E2E8F0" stroke-width="4"/>\n'
        '  <circle cx="190" cy="178" r="18" fill="#F472B6" stroke="#E2E8F0" stroke-width="4"/>\n'
        '  <circle cx="128" cy="126" r="14" fill="#F8FAFC"/>\n'
        '  <rect x="28" y="220" width="200" height="5" rx="2.5" fill="url(#netLine)"/>\n'
        '</svg>\n'
    )


def render_gem_darpa_internet_icon_png(size: int, dst: Path) -> Path:
    sz = max(16, min(512, int(size)))
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    nodes = [
        (66.0, 74.0, (37, 99, 235)),
        (190.0, 74.0, (59, 130, 246)),
        (66.0, 178.0, (236, 72, 153)),
        (190.0, 178.0, (244, 114, 182)),
        (128.0, 126.0, (248, 250, 252)),
    ]
    segs = [
        (66.0, 74.0, 190.0, 74.0),
        (66.0, 74.0, 66.0, 178.0),
        (190.0, 74.0, 190.0, 178.0),
        (66.0, 178.0, 190.0, 178.0),
        (66.0, 74.0, 190.0, 178.0),
        (190.0, 74.0, 66.0, 178.0),
    ]

    def _seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2)) if l2 > 0 else 0.0
        return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))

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
            r, g, b = 13, 18, 36
            if -4.0 <= dist <= 1.5:
                r, g, b = 96, 165, 250
            elif 220.0 <= ny <= 225.5 and 28.0 <= nx <= 228.0:
                u = (nx - 28.0) / 200.0
                r = int(96 + (236 - 96) * u)
                g = int(165 + (72 - 165) * u)
                b = int(250 + (153 - 250) * u)
            else:
                for x1, y1, x2, y2 in segs:
                    if _seg_dist(nx, ny, x1, y1, x2, y2) <= 4.0:
                        u = (nx + ny) / 512.0
                        r = int(96 + (236 - 96) * u)
                        g = int(165 + (72 - 165) * u)
                        b = int(250 + (153 - 250) * u)
                        break
                for cx, cy, col in nodes:
                    nd = math.hypot(nx - cx, ny - cy)
                    rad = 14.0 if cx == 128.0 else 18.0
                    if nd <= rad:
                        r, g, b = col
                        break
                    if cx != 128.0 and nd <= rad + 3.8:
                        r, g, b = 226, 232, 240
                        break
            raw.extend((r, g, b, alpha))
    ihdr = struct.pack(">IIBBBBB", sz, sz, 8, 6, 0, 0, 0)
    dst.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _png_chunk(b"IEND", b""))
    return dst


def darpa_internet_status() -> dict[str, Any]:
    eng = DarpaInternetEngine()
    inv = eng.build_inventory(probe_ports=False)
    return {
        "ok": True,
        "contract": DARPA_INTERNET_CONTRACT,
        "app_id": DARPA_INTERNET_APP_ID,
        "counts": inv["counts"],
        "receipt_sha384": inv["receipt_sha384"],
        "constitutional": constitutional_metadata(),
    }


__all__ = [
    "ABLATION_CAMERA_VMS_ECOSYSTEM",
    "CAMERA_FW_GDRIVE_CATEGORIES",
    "DARPA_INTERNET_APP_ID",
    "DARPA_INTERNET_CONTRACT",
    "DARPA_RFC_ATLAS",
    "DEFAULT_ARPANET_LINKS",
    "DEFAULT_ARPANET_NODES",
    "DEFAULT_DARPA_DATA_DIR",
    "DarpaInternetEngine",
    "DarpaInternetSimulator",
    "GEM_N_LOOPBACK_SERVICES",
    "classify_camera_fw_gdrive_category",
    "darpa_internet_status",
    "probe_loopback_services",
    "render_gem_darpa_internet_icon_png",
    "render_gem_darpa_internet_icon_svg",
]
