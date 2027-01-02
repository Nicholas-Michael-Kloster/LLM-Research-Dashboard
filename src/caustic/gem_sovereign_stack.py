"""Sovereign GEM Stack Advisory Verifier & Boot-to-Glass Attestation Module (OMR Entry 066 / Vault #19).

Provides deterministic, 0-cloud-token verification and cryptographic attestation primitives
spanning the 5-layer Sovereign GEM Stack:
  Layer 0: GEM Core-47 AI SystemVerilog RTL + GEM-G1 GPU + Atari BLiTTER
  Layer 1: Unbounded Formal Hardware Proofs (Z3 SMT + Yosys-SMTBMC k-induction)
  Layer 2: Cross-ISA Zero-Heap Freestanding Bare-Metal Kernels (RV64GC, x86, ARM64, WASM32)
  Layer 3: Zero-Heap C99 Runtime (ASan/UBSan clean, BAR0 unified ring, latency jitter audit)
  Layer 4: Boot-to-Glass 5-Stage Measured SHA-384 Merkle Chain & Detached Ed25519 Manifest

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import accessible_volume_a_tau, quartic_sharpness_phi4

SOVEREIGN_STACK_CONTRACT = "gem-sovereign-stack-attestation/v1.0"
DEFAULT_ENTRY066_MANIFEST = (
    Path(__file__).resolve().parents[2]
    / "examples"
    / "entry066_sovereign_stack"
    / "entry066_sovereign_stack_results.json"
)


def _sha384_hex(raw: bytes) -> str:
    return hashlib.sha384(raw).hexdigest()


def compute_boot_merkle_chain(stages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute a prefix-free chained SHA-384 PCR measurement log across ordered boot stages.

    PCR_0 = SHA384("PCR0|" || name_0 || "|" || sha384(payload_0))
    PCR_j = SHA384("PCR" || j || "|" || PCR_{j-1} || "|" || name_j || "|" || sha384(payload_j))
    """
    if not stages:
        raise ValueError("stages must contain at least one boot measurement stage")

    records: list[dict[str, Any]] = []
    prev_pcr = "0" * 96
    for idx, stage in enumerate(stages):
        name = str(stage.get("stage", f"stage_{idx}")).strip()
        if not name:
            raise ValueError(f"stage at index {idx} has empty name")
        if "payload_sha384" in stage and stage["payload_sha384"]:
            payload_digest = str(stage["payload_sha384"]).strip().lower()
        else:
            raw_obj = stage.get("payload", "")
            raw_bytes = (
                raw_obj
                if isinstance(raw_obj, (bytes, bytearray))
                else json.dumps(raw_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
            )
            payload_digest = _sha384_hex(bytes(raw_bytes))

        chain_input = f"PCR{idx}|{prev_pcr}|{name}|{payload_digest}".encode("utf-8")
        pcr_digest = _sha384_hex(chain_input)
        records.append(
            {
                "stage_index": idx,
                "stage": name,
                "payload_sha384": payload_digest,
                "prev_pcr_sha384": prev_pcr,
                "pcr_sha384": pcr_digest,
            }
        )
        prev_pcr = pcr_digest

    return {
        "contract": SOVEREIGN_STACK_CONTRACT,
        "stage_count": len(records),
        "pcr_chain": records,
        "root_pcr_sha384": prev_pcr,
        "constitutional": constitutional_metadata(),
    }


def verify_boot_merkle_chain(
    stages: Sequence[Mapping[str, Any]],
    expected_pcr_chain: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Verify a measured boot chain and return exact first-divergent stage if tampered."""
    recomputed = compute_boot_merkle_chain(stages)
    got_chain = recomputed["pcr_chain"]
    if len(got_chain) != len(expected_pcr_chain):
        return {
            "ok": False,
            "reason": "stage_count_mismatch",
            "expected_count": len(expected_pcr_chain),
            "got_count": len(got_chain),
            "first_divergent_stage": 0,
            "constitutional": constitutional_metadata(),
        }

    first_div: int | None = None
    mutated_indices: list[int] = []
    for idx, (got, exp) in enumerate(zip(got_chain, expected_pcr_chain)):
        if got["pcr_sha384"] != exp.get("pcr_sha384"):
            if first_div is None:
                first_div = idx
            mutated_indices.append(idx)

    return {
        "ok": first_div is None,
        "stage_count": len(got_chain),
        "first_divergent_stage": first_div,
        "first_divergent_name": got_chain[first_div]["stage"] if first_div is not None else None,
        "mutated_stage_indices": mutated_indices,
        "preserved_prefix_count": len(got_chain) if first_div is None else first_div,
        "root_matches": (
            got_chain[-1]["pcr_sha384"] == expected_pcr_chain[-1].get("pcr_sha384")
        ),
        "constitutional": constitutional_metadata(),
    }


def run_single_bit_tamper_localization(stages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Flip 1 bit in each stage digest independently and verify P66.2 fail-closed localization."""
    baseline = compute_boot_merkle_chain(stages)
    exp_chain = baseline["pcr_chain"]
    n = len(exp_chain)
    trials: list[dict[str, Any]] = []
    all_detected = True
    all_localized = True
    total_mutated_pcrs = 0

    for idx in range(n):
        tampered: list[dict[str, Any]] = []
        for j, rec in enumerate(exp_chain):
            d = rec["payload_sha384"]
            if j == idx:
                # Flip LSB of final hex nibble (exact 1-bit flip)
                flipped_nibble = f"{(int(d[-1], 16) ^ 1):x}"
                d = d[:-1] + flipped_nibble
            tampered.append({"stage": rec["stage"], "payload_sha384": d})

        ver = verify_boot_merkle_chain(tampered, exp_chain)
        detected = (not ver["ok"]) and (not ver["root_matches"])
        localized = (
            ver["first_divergent_stage"] == idx
            and ver["preserved_prefix_count"] == idx
            and len(ver["mutated_stage_indices"]) == (n - idx)
        )
        all_detected = all_detected and detected
        all_localized = all_localized and localized
        total_mutated_pcrs += len(ver["mutated_stage_indices"])
        trials.append(
            {
                "tampered_stage_index": idx,
                "tampered_stage": exp_chain[idx]["stage"],
                "detected_fail_closed": detected,
                "exact_localization": localized,
                "preserved_prefix_count": ver["preserved_prefix_count"],
                "mutated_pcr_count": len(ver["mutated_stage_indices"]),
            }
        )

    expected_mutated_sum = n * (n + 1) // 2
    return {
        "ok": all_detected and all_localized and (total_mutated_pcrs == expected_mutated_sum),
        "stage_count": n,
        "detected_count": sum(1 for t in trials if t["detected_fail_closed"]),
        "exact_localized_count": sum(1 for t in trials if t["exact_localization"]),
        "total_mutated_pcrs": total_mutated_pcrs,
        "expected_mutated_pcrs": expected_mutated_sum,
        "trials": trials,
        "constitutional": constitutional_metadata(),
    }


def q015_epistemic_error_envelope(
    probs: Sequence[float],
    *,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Compare real float64 vs freestanding Core-47 Q0.15 fixed-point A_tau and Phi_4 (P66.1)."""
    arr = [float(x) for x in probs]
    if not arr or any(x < 0.0 for x in arr):
        raise ValueError("probs must be a non-empty sequence of non-negative numbers")
    s = sum(arr)
    if s <= 0.0:
        raise ValueError("probs must have positive sum")
    p_real = [x / s for x in arr]
    k = len(p_real)

    scale = 32768
    q_int = [min(scale, max(0, int(round(x * scale)))) for x in p_real]
    tau_q15 = int(round(float(tau) * scale))
    p_q15 = [q / float(scale) for q in q_int]

    a_real = accessible_volume_a_tau(p_real, tau=tau)
    a_q15 = sum(1 for q in q_int if q > tau_q15)
    phi4_real = quartic_sharpness_phi4(p_real)
    phi4_q15 = quartic_sharpness_phi4(p_q15)
    phi4_err = abs(phi4_q15 - phi4_real)
    delta = 1.0 / float(scale)
    theoretical_bound = (k ** 0.25) * delta
    min_boundary_gap = min(abs(x - tau) for x in p_real)
    margin_safe = min_boundary_gap > delta

    return {
        "ok": (phi4_err <= theoretical_bound + 1e-12) and ((not margin_safe) or (a_real == a_q15)),
        "k": k,
        "tau": float(tau),
        "tau_q15": tau_q15,
        "a_tau_real": int(a_real),
        "a_tau_q15": int(a_q15),
        "a_tau_exact_match": bool(a_real == a_q15),
        "min_boundary_gap": round(min_boundary_gap, 8),
        "margin_clears_delta": bool(margin_safe),
        "phi4_real": round(phi4_real, 8),
        "phi4_q15": round(phi4_q15, 8),
        "phi4_abs_error": round(phi4_err, 10),
        "p66_1_theoretical_bound": round(theoretical_bound, 10),
        "bound_satisfied": bool(phi4_err <= theoretical_bound + 1e-12),
        "constitutional": constitutional_metadata(),
    }


def evaluate_capability_attenuation_trace(
    initial_mask: int,
    keep_masks: Sequence[int],
    *,
    width_bits: int = 6,
) -> dict[str, Any]:
    """Verify Halbwachs pre-delayed monotone capability attenuation (P66.3)."""
    full_mask = (1 << int(width_bits)) - 1
    cap = int(initial_mask) & full_mask
    trace = [cap]
    monotone_ok = True
    fail_closed_absorbed = True
    hit_zero = (cap == 0)

    for km in keep_masks:
        nxt = cap & (int(km) & full_mask)
        if (nxt & (~cap)) != 0:
            monotone_ok = False
        if hit_zero and nxt != 0:
            fail_closed_absorbed = False
        cap = nxt
        if cap == 0:
            hit_zero = True
        trace.append(cap)

    return {
        "ok": monotone_ok and fail_closed_absorbed,
        "width_bits": int(width_bits),
        "initial_mask_hex": f"0x{trace[0]:02X}",
        "final_mask_hex": f"0x{trace[-1]:02X}",
        "trace_hex": [f"0x{m:02X}" for m in trace],
        "monotone_non_escalating": monotone_ok,
        "fail_closed_zero_absorbing": fail_closed_absorbed,
        "constitutional": constitutional_metadata(),
    }


def audit_sovereign_stack_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Zero-token advisory audit of a sealed OMR Entry 066 Sovereign GEM Stack manifest."""
    checks: dict[str, bool] = {}

    proofs = manifest.get("proofs", {})
    checks["sympy_4of4_proved"] = bool(proofs.get("all_verified") and proofs.get("proof_count") == 4)

    l1 = manifest.get("layer1_silicon_rtl_and_formal", {})
    checks["rtl_verilator_lint_clean"] = bool(l1.get("verilator_lint", {}).get("ok"))
    checks["rtl_10k_lockstep_zero_mismatch"] = bool(
        l1.get("lockstep_sim", {}).get("ok")
        and l1.get("lockstep_sim", {}).get("vectors", 0) >= 10000
        and l1.get("lockstep_sim", {}).get("mismatches", -1) == 0
    )
    checks["z3_20of20_unbounded_proofs"] = bool(
        l1.get("formal_total_passed", 0) >= 20 and l1.get("formal_all_ok")
    )

    l2 = manifest.get("layer2_freestanding_kernels", {})
    targets = l2.get("targets", {})
    checks["four_isa_kernels_compiled"] = all(
        bool(targets.get(isa, {}).get("ok")) for isa in ("riscv64", "x86_32", "arm64", "wasm32")
    )
    checks["zero_undefined_libc_symbols"] = all(
        int(targets.get(isa, {}).get("undefined_symbols", -1)) == 0
        for isa in ("riscv64", "x86_32", "arm64")
    )
    checks["live_qemu_boots_rv64_and_x86"] = bool(
        l2.get("qemu_rv64_boot", {}).get("bist_13_of_13")
        and l2.get("qemu_x86_boot", {}).get("bist_13_of_13")
    )

    l3 = manifest.get("layer3_c99_runtime_and_jitter", {})
    checks["c99_asan_ubsan_clean"] = bool(l3.get("asan_ubsan", {}).get("ok"))
    checks["f66b_jitter_documented"] = bool(l3.get("microbench", {}).get("p99_over_p50", 0.0) >= 1.0)

    l4 = manifest.get("layer4_merkle_attestation", {})
    checks["merkle_5of5_tamper_localized"] = bool(l4.get("tamper_probe", {}).get("ok"))

    l5 = manifest.get("layer5_ed25519_and_tcb", {})
    checks["ed25519_dual_backend_verified"] = bool(l5.get("ed25519_verified_dual_backend"))
    checks["f66a_tcb_boundary_logged"] = bool(l5.get("f66a_honest_tcb_boundary_logged"))

    all_ok = all(checks.values())
    return {
        "ok": all_ok,
        "contract": SOVEREIGN_STACK_CONTRACT,
        "checks_passed": sum(1 for v in checks.values() if v),
        "checks_total": len(checks),
        "checks": checks,
        "metrics_sha384": manifest.get("metrics_sha384", ""),
        "constitutional": constitutional_metadata(),
    }


def sovereign_stack_mcp_dispatch(action: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Unified advisory dispatcher for GEM MCP tool #44 (`gem_sovereign_stack`)."""
    args = dict(payload or {})
    act = str(action or "summary").strip().lower()

    if act == "q015_envelope":
        probs = args.get("probs") or [0.55, 0.25, 0.15, 0.05]
        tau = float(args.get("tau", 0.12))
        return q015_epistemic_error_envelope(probs, tau=tau)

    if act == "cap_attenuation":
        init_mask = int(args.get("initial_mask", 0x3F))
        keep_masks = [int(x) for x in (args.get("keep_masks") or [0x1F, 0x07, 0x01, 0x00, 0x3F])]
        return evaluate_capability_attenuation_trace(init_mask, keep_masks)

    if act == "merkle_chain":
        stages = args.get("stages")
        if not stages:
            stages = [
                {"stage": "rtl_core47", "payload": {"verilator": "ok", "vectors": 10000}},
                {"stage": "formal_z3", "payload": {"proved": 20}},
                {"stage": "kernels_4isa", "payload": {"rv64": 36192, "wasm": 42707}},
                {"stage": "c99_runtime", "payload": {"asan": "clean"}},
                {"stage": "release_manifest", "payload": {"ed25519": "verified"}},
            ]
        return compute_boot_merkle_chain(stages)

    if act == "tamper_probe":
        stages = args.get("stages")
        if not stages:
            stages = [
                {"stage": "rtl_core47", "payload": {"verilator": "ok", "vectors": 10000}},
                {"stage": "formal_z3", "payload": {"proved": 20}},
                {"stage": "kernels_4isa", "payload": {"rv64": 36192, "wasm": 42707}},
                {"stage": "c99_runtime", "payload": {"asan": "clean"}},
                {"stage": "release_manifest", "payload": {"ed25519": "verified"}},
            ]
        return run_single_bit_tamper_localization(stages)

    if act in ("audit_manifest", "summary"):
        m_path = Path(args["manifest_path"]) if args.get("manifest_path") else DEFAULT_ENTRY066_MANIFEST
        if not m_path.is_file():
            return {
                "ok": False,
                "error": f"Manifest not found at {m_path}",
                "constitutional": constitutional_metadata(),
            }
        manifest = json.loads(m_path.read_text(encoding="utf-8"))
        audit = audit_sovereign_stack_manifest(manifest)
        if act == "audit_manifest":
            return audit
        return {
            "ok": audit["ok"],
            "entry": manifest.get("entry", "Entry 066"),
            "vault_id": manifest.get("vault_id", 19),
            "checks_passed": audit["checks_passed"],
            "checks_total": audit["checks_total"],
            "root_pcr_sha384": manifest.get("layer4_merkle_attestation", {}).get("baseline_chain", {}).get("root_pcr_sha384", ""),
            "metrics_sha384": manifest.get("metrics_sha384", ""),
            "ed25519_verified": manifest.get("layer5_ed25519_and_tcb", {}).get("ed25519_verified_dual_backend", False),
            "constitutional": constitutional_metadata(),
        }

    raise ValueError(
        f"Unknown gem_sovereign_stack action '{act}'. Expected one of: "
        "summary, audit_manifest, merkle_chain, tamper_probe, q015_envelope, cap_attenuation"
    )
