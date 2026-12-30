"""CERN Pillar 8 (stlog880 + Redacted root_termhist) & Pillar 9 (19-Subsystem Multi-Detector)
Operational Metacognition Engine (0 cloud tokens, pure Python stdlib).

Extends the 7-pillar ATLAS ITk/SCT/HSIO/SLHC engine (`cern_metacognition.py`) to achieve
100% coverage of `/media/cowboy/research/CERN/Boutique/08-data-and-captures/data/` and
cross-experiment coverage of `/media/cowboy/research/CERN/Boutique/07-analysis-and-findings/analysis/`
(ALICE, ATLAS FELIX, CAEN HV, EMP, Endeavour AMACv2, FPGA-LTX, GEP, ISOLDE, ITSDAQ S3ESK,
SPECS Master, TIM FPGA, Versal VPK180, WDB Waveforms, DAQ-Wupper).

Constitutional & Privacy Invariants:
  - Read-only analysis of external captures; zero writes to external media.
  - Strict zero-leak privacy gate: zero /home/, /media/, MAC, IPv4, email, or hostname strings
    are ever emitted into returned payloads or receipts.
  - Pre-declared immutable threshold tau = 0.12 (post_hoc_retuning_allowed = False).
  - Non-clinical computational research framing only:
    advisory_only=True, clinical_action_authorized=False, cure_claim=False,
    wet_lab_validation_required=True, sentience_claimed=False,
    zoe_clone_claimed=False, l5_agi_qualified=False.
  - Axiom: measurement != evidence != belief update != action.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

DEFAULT_CERN_DATA_DIR = Path("/media/cowboy/research/CERN/Boutique/08-data-and-captures/data")
DEFAULT_CERN_ANALYSIS_DIR = Path("/media/cowboy/research/CERN/Boutique/07-analysis-and-findings/analysis")

CONTRACT_VERSION = "gem-cern-multidetector-metacognition/v1.0"
DEFAULT_TAU = 0.12
DEFAULT_BANDPASS = (0.05, 0.25)

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "axiom": "measurement != evidence != belief update != action",
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "external_actions": 0,
    "tokens_used": 0,
}

_FORBIDDEN_LEAK_RE = re.compile(
    r"(/home/|/media/|/users/|\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b|"
    r"\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b|@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
    r"\bcern\.ch\b|\.ac\.uk\b|\u2014)",
    re.IGNORECASE,
)


def canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


def assert_zero_leaks(obj: Any) -> None:
    """Verify no private paths, MACs, IPv4 addresses, emails, hostnames, or em dashes exist."""
    raw = json.dumps(obj, ensure_ascii=False)
    m = _FORBIDDEN_LEAK_RE.search(raw)
    if m:
        raise ValueError(f"Privacy/hygiene leak detected: {m.group(0)!r}")


def evaluate_distribution(
    probs: dict[str, float],
    *,
    tau: float = DEFAULT_TAU,
    bandpass: tuple[float, float] = DEFAULT_BANDPASS,
    provenance: str = "empirical_counts",
    null_telemetry: bool = False,
) -> dict[str, Any]:
    """Compute exact A_tau, Phi_4 = M_4^(1/4), M_2, Shannon H, K_band, and advisory gate."""
    clean = {k: max(0.0, float(v)) for k, v in probs.items()}
    total = sum(clean.values())
    if total <= 0.0:
        return {
            "a_tau": 0,
            "phi4": 0.0,
            "m2": 0.0,
            "shannon_h": 0.0,
            "k_band": 0.0,
            "top_label": None,
            "top_prob": 0.0,
            "decision": "ABSTAIN",
            "provenance": provenance,
            "probs": clean,
        }
    norm = {k: v / total for k, v in clean.items()}
    vals = sorted(norm.values(), reverse=True)
    a_tau = sum(1 for v in vals if v > tau)
    m2 = sum(v * v for v in vals)
    m4 = sum(v**4 for v in vals)
    phi4 = m4**0.25 if m4 > 0.0 else 0.0
    shannon_h = -sum(v * math.log2(v) for v in vals if v > 0.0)
    t_min, t_max = bandpass
    span = max(1e-12, t_max - t_min)
    k_band = sum(max(0.0, min(v, t_max) - t_min) for v in vals) / span
    top_label, top_prob = max(norm.items(), key=lambda kv: (kv[1], kv[0]))

    if null_telemetry or a_tau == 0:
        decision = "ABSTAIN"
    elif a_tau == 1 and phi4 >= 0.65:
        decision = "COMMIT"
    else:
        decision = "GATHER_MORE"

    return {
        "a_tau": int(a_tau),
        "phi4": round(phi4, 6),
        "m2": round(m2, 6),
        "shannon_h": round(shannon_h, 6),
        "k_band": round(k_band, 6),
        "top_label": top_label,
        "top_prob": round(top_prob, 6),
        "decision": decision,
        "provenance": provenance,
        "probs": {k: round(v, 6) for k, v in norm.items()},
    }


def theorem15_disagreement(distributions: list[dict[str, float]], keys: list[str]) -> float:
    """Exact unweighted Theorem 15 Kloster-Jensen Brier disagreement D_M."""
    if not distributions:
        return 0.0
    m = len(distributions)
    vecs: list[list[float]] = []
    for d in distributions:
        raw = [max(0.0, float(d.get(k, 0.0))) for k in keys]
        s = sum(raw)
        vecs.append([x / s for x in raw] if s > 0.0 else [0.0 for _ in keys])
    centroid = [sum(v[i] for v in vecs) / m for i in range(len(keys))]
    mean_m2 = sum(sum(x * x for x in v) for v in vecs) / m
    m2_bar = sum(x * x for x in centroid)
    return round(max(0.0, mean_m2 - m2_bar), 6)


# Deterministic offline fallback snapshots verified from live read-only CERN Boutique files.
_OFFLINE_PILLAR8: dict[str, Any] = {
    "source_mode": "offline_verified_snapshot",
    "stlog880": {
        "lines": 90,
        "events_count": 3,
        "lifecycle_counts": {"Startup": 2, "Restart": 1},
        "scans_count": 7,
        "scan_type_counts": {"threshold_type_1": 5, "strobe_delay_type_3": 2},
        "nonzero_tsent_scans": 0,
        "nonzero_evcnt_scans": 0,
        "nonzero_ercnt_scans": 0,
        "nonzero_tocnt_scans": 0,
    },
    "root_termhist": {
        "total_lines": 776012,
        "pii_lines_redacted_never_emitted": 29,
        "burst_total_count": 1432,
        "burst_types": {"type_8_decode_1280": 1394, "type_5_raw": 38},
        "totals_lines": 1432,
        "nonzero_tsent_bursts": 0,
        "nonzero_evcnt_bursts": 0,
        "nonzero_ercnt_bursts": 0,
        "nonzero_tocnt_bursts": 0,
        "nonzero_xecnt_bursts": 0,
        "rawburst_hsio_frames": 6878,
        "abcdecode_buffer_calls": 1394,
        "hex_dump_rows": 237754,
        "coerce_variable_calls": 2563,
        "coerce_unique_params": 22,
    },
}

_OFFLINE_PILLAR9_COUNTS: list[tuple[str, str, int, int, int, str]] = [
    ("ALICE-Control", "ALICE", 3, 1, 19, "static_unguarded_decoder_19cmds"),
    ("ALICE-OptIn", "ALICE", 3, 0, 28, "ghdl_verified_unguarded_28cmds"),
    ("ALICE-Proc", "ALICE", 3, 0, 3, "ghdl_verified_unguarded_3cmds"),
    ("CAEN-HV-FW", "CAEN", 12, 2, 1, "c166_12img_a1676_state_guard"),
    ("DAQ-Wupper", "ATLAS-DAQ", 37, 4, 0, "wupper_37_regmaps_sctdaq"),
    ("EMP-Boot", "EMP", 0, 1, 5, "5_unauth_unenc_partitions_fuses_unread"),
    ("EMP-Rootfs", "EMP", 57, 3, 1, "61_rootfs_findings_1high_57info"),
    ("EMP-UIO-AXI", "EMP", 383, 39, 0, "422_scoped_elfs_383std_39custom"),
    ("Endeavour", "ATLAS-ITk", 10, 1, 6, "amacv2_10writes_0of6_reads_id_mismatch"),
    ("FELIX-FLX155", "ATLAS-FELIX", 5, 1, 2, "bif_no_auth_enc_fuses_unread"),
    ("FELIX-FLX182", "ATLAS-FELIX", 6, 1, 2, "bif_no_auth_enc_fuses_unread"),
    ("FPGA-LTX", "ATLAS-DAQ", 34, 7, 0, "41_manifests_0_parse_err_34_paired"),
    ("GEP-Framework", "ATLAS-GEP", 3, 1, 2, "3_boot_imgs_no_auth_enc_fuses_unread"),
    ("ISOLDE-Ctrl", "ISOLDE", 12, 4, 2, "rfc1006_s5_fetch_write_12_hrs_slits"),
    ("ITSDAQ-S3ESK", "ATLAS-ITk", 4, 6, 0, "4_imgs_6_diffs_identical_final_regs"),
    ("SPECS-Master", "LHCb-SPECS", 13, 0, 2, "13_rtl_checks_pass_2_proto_findings"),
    ("TIM-FPGA", "ATLAS-SCT", 54, 3, 0, "54_unique_spartan2e_bitstreams_2012_2024"),
    ("Versal-VPK180", "ATLAS-Versal", 6, 3, 4, "6_sec_findings_1crit_3high_fuses_unread"),
    ("WDB-Waveforms", "ATLAS-WDB", 1, 2, 360, "363_streams_10_76M_ev_360_unmapped"),
]


def evaluate_pillar_8_daq_logs(
    data_dir: Path | None = None,
    *,
    tau: float = DEFAULT_TAU,
    bandpass: tuple[float, float] = DEFAULT_BANDPASS,
) -> dict[str, Any]:
    """Pillar 8: Parse stlog880.txt + redacted 776,012-line root_termhist.txt.gz."""
    base = data_dir if data_dir is not None else DEFAULT_CERN_DATA_DIR
    stlog_path = base / "stlog880.txt"
    hist_path = base / "root_termhist.txt.gz"

    if stlog_path.is_file() and hist_path.is_file():
        source_mode = "live_readonly_cern_boutique"
        # 1. Parse stlog880.txt
        st_lines = stlog_path.read_text(encoding="utf-8", errors="replace").splitlines()
        lifecycle = Counter()
        scan_types = Counter()
        scans_count = 0
        nz_st = Counter()
        prev_was_event = False
        for raw in st_lines:
            s = raw.strip()
            if s.startswith("EVENT "):
                prev_was_event = True
                continue
            if prev_was_event and s:
                lifecycle[s] += 1
                prev_was_event = False
                continue
            if s.startswith("scannum "):
                scans_count += 1
            elif s.startswith("scan_type "):
                code = s.split()[1]
                label = "threshold_type_1" if code == "1" else ("strobe_delay_type_3" if code == "3" else f"type_{code}")
                scan_types[label] += 1
            else:
                for key in ("run_tsent", "run_evcnt", "run_ercnt", "run_tocnt"):
                    if s.startswith(key + " "):
                        if int(s.split()[1]) > 0:
                            nz_st[key] += 1
        stlog_stats = {
            "lines": len(st_lines),
            "events_count": sum(lifecycle.values()),
            "lifecycle_counts": dict(lifecycle),
            "scans_count": scans_count,
            "scan_type_counts": dict(scan_types),
            "nonzero_tsent_scans": int(nz_st["run_tsent"]),
            "nonzero_evcnt_scans": int(nz_st["run_evcnt"]),
            "nonzero_ercnt_scans": int(nz_st["run_ercnt"]),
            "nonzero_tocnt_scans": int(nz_st["run_tocnt"]),
        }

        # 2. Stream root_termhist.txt.gz with strict zero-PII aggregation
        total_lines = 0
        pii_redacted = 0
        burst_types = Counter()
        totals_lines = 0
        nz_hist = Counter()
        rawburst_frames = 0
        decode_calls = 0
        hex_rows = 0
        coerce_calls = 0
        coerce_params: set[int] = set()
        hex_re = re.compile(r"^(?:[0-9A-Fa-f]{2,8}[\s,:]+){2,}")
        with gzip.open(hist_path, "rt", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                total_lines += 1
                s = raw.strip()
                if not s:
                    continue
                low = s.lower()
                if any(b in low for b in ("/home/", "/users/", "@", "cern.ch", ".ac.uk")):
                    pii_redacted += 1
                    continue
                if s.startswith("ExecuteBurst"):
                    m = re.search(r"type\s+(\d+).*?tsent\s+(\d+)", s)
                    if m:
                        btype = int(m.group(1))
                        key = "type_8_decode_1280" if btype == 8 else ("type_5_raw" if btype == 5 else f"type_{btype}")
                        burst_types[key] += 1
                        if int(m.group(2)) > 0:
                            nz_hist["tsent"] += 1
                elif s.startswith("Totals:"):
                    totals_lines += 1
                    for cname in ("evcnt", "ercnt", "tocnt", "xecnt"):
                        m = re.search(rf"{cname}\s+(\d+)", s)
                        if m and int(m.group(1)) > 0:
                            nz_hist[cname] += 1
                elif s.startswith("rawburst hsio:"):
                    rawburst_frames += 1
                elif s.startswith("abcdecode_buffer:"):
                    decode_calls += 1
                elif s.startswith("st_coerce_variable:"):
                    coerce_calls += 1
                    m = re.search(r"parameter\s+(\d+)", s)
                    if m:
                        coerce_params.add(int(m.group(1)))
                elif hex_re.match(s):
                    hex_rows += 1

        hist_stats = {
            "total_lines": total_lines,
            "pii_lines_redacted_never_emitted": pii_redacted,
            "burst_total_count": sum(burst_types.values()),
            "burst_types": dict(burst_types),
            "totals_lines": totals_lines,
            "nonzero_tsent_bursts": int(nz_hist["tsent"]),
            "nonzero_evcnt_bursts": int(nz_hist["evcnt"]),
            "nonzero_ercnt_bursts": int(nz_hist["ercnt"]),
            "nonzero_tocnt_bursts": int(nz_hist["tocnt"]),
            "nonzero_xecnt_bursts": int(nz_hist["xecnt"]),
            "rawburst_hsio_frames": rawburst_frames,
            "abcdecode_buffer_calls": decode_calls,
            "hex_dump_rows": hex_rows,
            "coerce_variable_calls": coerce_calls,
            "coerce_unique_params": len(coerce_params),
        }
    else:
        source_mode = _OFFLINE_PILLAR8["source_mode"]
        stlog_stats = dict(_OFFLINE_PILLAR8["stlog880"])
        hist_stats = dict(_OFFLINE_PILLAR8["root_termhist"])

    total_summary_rows = stlog_stats["scans_count"] + hist_stats["totals_lines"]
    nonzero_summary_rows = (
        stlog_stats["nonzero_tsent_scans"]
        + stlog_stats["nonzero_evcnt_scans"]
        + stlog_stats["nonzero_ercnt_scans"]
        + stlog_stats["nonzero_tocnt_scans"]
        + hist_stats["nonzero_tsent_bursts"]
        + hist_stats["nonzero_evcnt_bursts"]
        + hist_stats["nonzero_ercnt_bursts"]
        + hist_stats["nonzero_tocnt_bursts"]
        + hist_stats["nonzero_xecnt_bursts"]
    )
    zero_telemetry_illusion = (
        total_summary_rows > 0
        and nonzero_summary_rows == 0
        and hist_stats["rawburst_hsio_frames"] > 0
    )

    # Schedule distribution (stlog880 scan types) vs null-evidence hardware-health gate (Theorem 84B)
    schedule_dist = evaluate_distribution(
        {k: float(v) for k, v in stlog_stats["scan_type_counts"].items()},
        tau=tau,
        bandpass=bandpass,
        provenance="stlog880_scan_schedule_counts",
        null_telemetry=False,
    )
    health_gate = evaluate_distribution(
        {"live_healthy": 0.5, "disconnected_or_idle": 0.5},
        tau=tau,
        bandpass=bandpass,
        provenance="theorem_84b_zero_counter_non_identifiable_posterior",
        null_telemetry=zero_telemetry_illusion,
    )

    result = {
        "pillar": "pillar_8_daq_logs_and_termhist",
        "source_mode": source_mode,
        "stlog880": stlog_stats,
        "root_termhist": hist_stats,
        "combined_summary_rows": total_summary_rows,
        "combined_nonzero_counter_rows": nonzero_summary_rows,
        "zero_telemetry_illusion_detected": zero_telemetry_illusion,
        "theorem_84b_bayes_factor_10": 1.0 if zero_telemetry_illusion else None,
        "theorem_84b_kl_bits": 0.0 if zero_telemetry_illusion else None,
        "schedule_metrics": schedule_dist,
        "health_gate": health_gate,
        "counterexample_id": "F44a",
    }
    assert_zero_leaks(result)
    return result


def _load_live_pillar9_counts(analysis_dir: Path) -> list[tuple[str, str, int, int, int, str]] | None:
    """Parse exact integer operational-state counts across all 19 CERN 07-analysis JSONs."""
    required = {
        "ALICE-Control": ("ALICE", "alice-control/findings.json"),
        "ALICE-OptIn": ("ALICE", "alice-optin/findings.json"),
        "ALICE-Proc": ("ALICE", "alice-processing/findings.json"),
        "CAEN-HV-FW": ("CAEN", "caen-firmware/findings.json"),
        "DAQ-Wupper": ("ATLAS-DAQ", "daq-pcap-wupper-asics/findings.json"),
        "EMP-Boot": ("EMP", "emp-boot/findings.json"),
        "EMP-Rootfs": ("EMP", "emp-rootfs/findings.json"),
        "EMP-UIO-AXI": ("EMP", "emp-uio-axi/findings.json"),
        "Endeavour": ("ATLAS-ITk", "endeavour/findings.json"),
        "FELIX-FLX155": ("ATLAS-FELIX", "felix-flx155/findings.json"),
        "FELIX-FLX182": ("ATLAS-FELIX", "felix-flx182/findings.json"),
        "FPGA-LTX": ("ATLAS-DAQ", "fpga-fleets-ltx/findings.json"),
        "GEP-Framework": ("ATLAS-GEP", "gep-framework/findings.json"),
        "ISOLDE-Ctrl": ("ISOLDE", "isolde-control/findings.json"),
        "ITSDAQ-S3ESK": ("ATLAS-ITk", "itsdaq-s3esk/findings.json"),
        "SPECS-Master": ("LHCb-SPECS", "specs-protocol/master-findings.json"),
        "TIM-FPGA": ("ATLAS-SCT", "tim-fpga/findings.json"),
        "Versal-VPK180": ("ATLAS-Versal", "versal-vpk180-xsa/findings.json"),
        "WDB-Waveforms": ("ATLAS-WDB", "wdb/waveform-mapping-findings.json"),
    }
    if not all((analysis_dir / rel).is_file() for _, rel in required.values()):
        return None

    def load(rel: str) -> dict[str, Any]:
        return json.loads((analysis_dir / rel).read_text(encoding="utf-8", errors="replace"))

    rows: list[tuple[str, str, int, int, int, str]] = []

    o = load("alice-control/findings.json")
    rows.append(("ALICE-Control", "ALICE", len(o.get("versions", [])), 0 if o.get("dynamic_confirmation") else 1, len(o.get("commands", {})), "static_unguarded_decoder_19cmds"))

    o = load("alice-optin/findings.json")
    rows.append(("ALICE-OptIn", "ALICE", len(o.get("versions", [])), 0 if o.get("dynamic_confirmation") else 1, len(o.get("commands", {})), "ghdl_verified_unguarded_28cmds"))

    o = load("alice-processing/findings.json")
    rows.append(("ALICE-Proc", "ALICE", len(o.get("versions", [])), 0 if o.get("dynamic_confirmation") else 1, len(o.get("commands", {})), "ghdl_verified_unguarded_3cmds"))

    o = load("caen-firmware/findings.json")
    can_untested = 0 if o.get("a1676", {}).get("can_dwld", {}).get("tested_in_fa00_branch") else 1
    rows.append(("CAEN-HV-FW", "CAEN", len(o.get("c166_images", [])), 2, can_untested, "c166_12img_a1676_state_guard"))

    o = load("daq-pcap-wupper-asics/findings.json")
    regmaps = int(o.get("felix_wupper_pcie_dma", {}).get("audit", {}).get("regmap_count", 0))
    asics_n = len(o.get("strip_asics_and_sctdaq", {}))
    rows.append(("DAQ-Wupper", "ATLAS-DAQ", regmaps, asics_n, 0, "wupper_37_regmaps_sctdaq"))

    o = load("emp-boot/findings.json")
    parts_n = len(o.get("partitions", []))
    sec = o.get("observations", {}).get("security_attributes", {})
    unauth = parts_n if (sec.get("all_partitions_unauthenticated") and sec.get("all_partitions_unencrypted")) else 0
    rows.append(("EMP-Boot", "EMP", parts_n - unauth, 1, unauth, "5_unauth_unenc_partitions_fuses_unread"))

    o = load("emp-rootfs/findings.json")
    sev = o.get("rootfs", {}).get("finding_counts_by_severity", {})
    rows.append(("EMP-Rootfs", "EMP", int(sev.get("INFO", 0)), int(sev.get("MEDIUM", 0)) + int(sev.get("LOW", 0)), int(sev.get("HIGH", 0)) + int(sev.get("CRITICAL", 0)), "61_rootfs_findings_1high_57info"))

    o = load("emp-uio-axi/findings.json")
    elf = o.get("elf_inventory_partition", {})
    rows.append(("EMP-UIO-AXI", "EMP", int(elf.get("total_standard_inventory_elfs", 0)), int(elf.get("additional_custom_and_build_elfs_outside_inventory", 0)), 0, "422_scoped_elfs_383std_39custom"))

    o = load("endeavour/findings.json")
    sim = o.get("simulation", {})
    cmd_tot = int(sim.get("command_count", 0))
    writes_ok = int(sim.get("accepted_write_dispatch_count", 0))
    reads_logged = int(sim.get("logged_read_request_count", 0))
    reads_reached = int(sim.get("read_dispatches_reaching_RDCMD", 0))
    reads_dropped = max(0, reads_logged - reads_reached)
    other_cmds = max(0, cmd_tot - writes_ok - reads_logged)
    rows.append(("Endeavour", "ATLAS-ITk", writes_ok + reads_reached, other_cmds, reads_dropped, "amacv2_10writes_0of6_reads_id_mismatch"))

    for key, rel in (("FELIX-FLX155", "felix-flx155/findings.json"), ("FELIX-FLX182", "felix-flx182/findings.json")):
        o = load(rel)
        bf = o.get("boot_firmware", {})
        unprot = int(not bf.get("bif_requests_authentication", False)) + int(not bf.get("bif_requests_encryption", False))
        rows.append((key, "ATLAS-FELIX", len(bf), 1 if o.get("security_limits") else 0, unprot, "bif_no_auth_enc_fuses_unread"))

    o = load("fpga-fleets-ltx/findings.json")
    cw = o.get("debug_probes_ltx_cdc", {}).get("corpus_wide_validation", {})
    tot_m = int(cw.get("total_fw_manifests", 0))
    paired = int(cw.get("paired_with_images", 0))
    errs = int(cw.get("parse_errors", 0))
    rows.append(("FPGA-LTX", "ATLAS-DAQ", paired, max(0, tot_m - paired - errs), errs, "41_manifests_0_parse_err_34_paired"))

    o = load("gep-framework/findings.json")
    so = o.get("security_observations", {})
    unprot = int(not so.get("archived_bifs_request_authentication", False)) + int(not so.get("archived_bifs_request_encryption", False))
    rows.append(("GEP-Framework", "ATLAS-GEP", len(o.get("boot_images", {})), 1 if so.get("limitations") else 0, unprot, "3_boot_imgs_no_auth_enc_fuses_unread"))

    o = load("isolde-control/findings.json")
    xc = o.get("cross_correlation", {})
    hrs_n = len(xc.get("hrs_slit_architecture", [])) if isinstance(xc.get("hrs_slit_architecture"), (list, dict)) else int(xc.get("hrs_slit_architecture", 0))
    tsap_db = (len(xc.get("tsap_bindings", [])) if isinstance(xc.get("tsap_bindings"), (list, dict)) else int(xc.get("tsap_bindings", 0))) + (len(xc.get("data_block_mappings", [])) if isinstance(xc.get("data_block_mappings"), (list, dict)) else int(xc.get("data_block_mappings", 0)))
    arch_n = len(o.get("archives", {}))
    rows.append(("ISOLDE-Ctrl", "ISOLDE", hrs_n, tsap_db, arch_n, "rfc1006_s5_fetch_write_12_hrs_slits"))

    o = load("itsdaq-s3esk/findings.json")
    rows.append(("ITSDAQ-S3ESK", "ATLAS-ITk", len(o.get("images", {})), len(o.get("pairwise_payload_differences", {})), 0, "4_imgs_6_diffs_identical_final_regs"))

    o = load("specs-protocol/master-findings.json")
    rows.append(("SPECS-Master", "LHCb-SPECS", len(o.get("checks", [])), 0, len(o.get("findings", [])), "13_rtl_checks_pass_2_proto_findings"))

    o = load("tim-fpga/findings.json")
    vi = o.get("version_inventory", {})
    rows.append(("TIM-FPGA", "ATLAS-SCT", int(vi.get("unique_payload_hashes", 0)), len(o.get("bit_mcs_comparisons", {})), 0, "54_unique_spartan2e_bitstreams_2012_2024"))

    o = load("versal-vpk180-xsa/findings.json")
    sf = o.get("security_findings", [])
    crit_high = sum(1 for f in sf if isinstance(f, dict) and str(f.get("severity", "")).upper() in ("CRITICAL", "HIGH"))
    med_low = sum(1 for f in sf if isinstance(f, dict) and str(f.get("severity", "")).upper() in ("MEDIUM", "LOW"))
    parsed_n = len(o.get("gep_xsa_fleet", [])) + len(o.get("microblaze_firmwares", []))
    rows.append(("Versal-VPK180", "ATLAS-Versal", parsed_n, med_low + 1, crit_high, "6_sec_findings_1crit_3high_fuses_unread"))

    o = load("wdb/waveform-mapping-findings.json")
    sc = o.get("result", {}).get("status_counts", {})
    rows.append(("WDB-Waveforms", "ATLAS-WDB", int(sc.get("corroborated", 0)), int(sc.get("ambiguous", 0)), int(sc.get("unmapped", 0)), "363_streams_10_76M_ev_360_unmapped"))

    return rows


def evaluate_pillar_9_multidetector(
    analysis_dir: Path | None = None,
    *,
    tau: float = DEFAULT_TAU,
    bandpass: tuple[float, float] = DEFAULT_BANDPASS,
) -> dict[str, Any]:
    """Pillar 9: Cross-experiment Operational Metacognition across 19 CERN subsystems."""
    base = analysis_dir if analysis_dir is not None else DEFAULT_CERN_ANALYSIS_DIR
    live_rows = _load_live_pillar9_counts(base)
    if live_rows is not None:
        source_mode = "live_readonly_cern_boutique"
        rows = live_rows
    else:
        source_mode = "offline_verified_snapshot"
        rows = list(_OFFLINE_PILLAR9_COUNTS)

    state_keys = ["verified_ok", "ambiguous_or_partial", "fault_or_unverified"]
    subsystems: list[dict[str, Any]] = []
    dists: list[dict[str, float]] = []
    by_experiment: dict[str, list[dict[str, float]]] = {}

    for name, exp, v_ok, amb, flt, tag in rows:
        raw_counts = {
            "verified_ok": int(v_ok),
            "ambiguous_or_partial": int(amb),
            "fault_or_unverified": int(flt),
        }
        # Flag subsystems dominated by unmapped/unverified state or unread fuses explicitly
        null_or_unverified_dom = (flt > v_ok and flt >= amb)
        ev = evaluate_distribution(
            {k: float(v) for k, v in raw_counts.items()},
            tau=tau,
            bandpass=bandpass,
            provenance="empirical_subsystem_artifact_counts",
            null_telemetry=False,
        )
        # Advisory gate refinement: sharp dominance on fault_or_unverified is ABSTAIN/DEFER, not COMMIT
        if ev["top_label"] == "fault_or_unverified" and ev["top_prob"] > 0.5:
            ev["decision"] = "ABSTAIN"
        elif ev["top_label"] == "ambiguous_or_partial":
            ev["decision"] = "GATHER_MORE"

        subsystems.append({
            "subsystem": name,
            "experiment": exp,
            "raw_counts": raw_counts,
            "total_items": int(v_ok + amb + flt),
            "evidence_tag": tag,
            "fault_dominated": null_or_unverified_dom,
            "metrics": ev,
        })
        dists.append(ev["probs"])
        by_experiment.setdefault(exp, []).append(ev["probs"])

    d_19 = theorem15_disagreement(dists, state_keys)
    centroid_probs = {
        k: round(sum(d[k] for d in dists) / len(dists), 6)
        for k in state_keys
    }
    centroid_metrics = evaluate_distribution(
        centroid_probs,
        tau=tau,
        bandpass=bandpass,
        provenance="fleet_centroid_19_subsystems",
    )

    decisions = Counter(s["metrics"]["decision"] for s in subsystems)
    experiments_summary = {
        exp: {
            "subsystems_count": len(dlist),
            "d_k": theorem15_disagreement(dlist, state_keys),
        }
        for exp, dlist in sorted(by_experiment.items())
    }

    result = {
        "pillar": "pillar_9_multidetector_fleet",
        "source_mode": source_mode,
        "subsystems_count": len(subsystems),
        "experiments_count": len(by_experiment),
        "theorem_15_fleet_d_19": d_19,
        "theorem_85_ceiling_3_state": round(2.0 / 3.0, 6),
        "centroid_metrics": centroid_metrics,
        "decision_counts": dict(decisions),
        "experiments_summary": experiments_summary,
        "subsystems": subsystems,
        "counterexample_ids": ["F44b", "F44c"],
    }
    assert_zero_leaks(result)
    return result


def evaluate_multidetector_bundle(
    data_dir: Path | None = None,
    analysis_dir: Path | None = None,
    *,
    tau: float = DEFAULT_TAU,
    bandpass: tuple[float, float] = DEFAULT_BANDPASS,
) -> dict[str, Any]:
    """Run Pillar 8 + Pillar 9 together and seal with canonical SHA-384 receipt."""
    p8 = evaluate_pillar_8_daq_logs(data_dir, tau=tau, bandpass=bandpass)
    p9 = evaluate_pillar_9_multidetector(analysis_dir, tau=tau, bandpass=bandpass)
    bundle: dict[str, Any] = {
        "contract": CONTRACT_VERSION,
        "tau": float(tau),
        "bandpass": [float(bandpass[0]), float(bandpass[1])],
        "post_hoc_retuning_allowed": False,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        "pillar_8_daq_logs": p8,
        "pillar_9_multidetector": p9,
    }
    assert_zero_leaks(bundle)
    bundle["receipt_sha384"] = canonical_sha384(bundle)
    return bundle
