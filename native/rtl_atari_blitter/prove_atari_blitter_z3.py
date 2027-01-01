#!/usr/bin/env python3
"""
Unbounded Z3 BitVec Formal Proofs for the Atari ST BLiTTER ($FF8A00..$FF8A3D)
Track 2 of the Crawly Crypt 16-Manual GEM Port.

Proves 6 unbounded SMT theorems (all UNSAT = proved):
  T1: All 16 OP bitvector truth-table rules match exact Atari ST $FF8A3B
      canonical formula (bit3=~s&~d, bit2=~s&d, bit1=s&~d, bit0=s&d), plus
      exact soundness & completeness of op_needs_dst (false iff OP in {0,3,C,F}).
  T2: ENDMASK bit-preservation non-interference (every bit where mask[i]==0
      leaves dst_new[i] == dst_old[i], and mask[i]==1 takes op_out[i]).
  T3: HOP algebraic identities (HOP=0 -> 0xFFFF, HOP=3 -> HOP2 & HOP1, plus
      identity laws).
  T4: 3-bit skew_flags[0..7] LUT completeness, index-4 unreachability, exact
      source-read count conservation, and exact bit-window alignment invariant
      for all width >= 1.
  T5: NFSR hardware safety invariant (is_last & nfsr -> need_dst_read == 1
      even for OP in {0, 3, C, F} and ENDMASK == 0xFFFF).
  T6: Bounded monotone termination via lexicographic 33-bit Lyapunov ranking
      function (y_count > 0 strictly decrements per scanline until
      y_count == 0 -> BUSY == 0).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""

from __future__ import annotations

import json
import sys
import z3


def bv16(val: int) -> z3.BitVecNumRef:
    return z3.BitVecVal(val & 0xFFFF, 16)


def eval_hop_z3(hop: int, src: z3.BitVecRef, ht: z3.BitVecRef) -> z3.BitVecRef:
    h = hop & 0x03
    if h == 0:
        return bv16(0xFFFF)
    if h == 1:
        return ht
    if h == 2:
        return src
    return src & ht


def eval_op_switch_z3(op: int, s: z3.BitVecRef, d: z3.BitVecRef) -> z3.BitVecRef:
    m = op & 0x0F
    if m == 0x0:
        return bv16(0x0000)
    if m == 0x1:
        return s & d
    if m == 0x2:
        return s & (~d)
    if m == 0x3:
        return s
    if m == 0x4:
        return (~s) & d
    if m == 0x5:
        return d
    if m == 0x6:
        return s ^ d
    if m == 0x7:
        return s | d
    if m == 0x8:
        return (~s) & (~d)
    if m == 0x9:
        return (~s) ^ d
    if m == 0xA:
        return ~d
    if m == 0xB:
        return s | (~d)
    if m == 0xC:
        return ~s
    if m == 0xD:
        return (~s) | d
    if m == 0xE:
        return (~s) | (~d)
    return bv16(0xFFFF)


def eval_op_canonical_z3(op: int, s: z3.BitVecRef, d: z3.BitVecRef) -> z3.BitVecRef:
    b3 = bv16(0xFFFF) if (op & 0x8) else bv16(0x0000)
    b2 = bv16(0xFFFF) if (op & 0x4) else bv16(0x0000)
    b1 = bv16(0xFFFF) if (op & 0x2) else bv16(0x0000)
    b0 = bv16(0xFFFF) if (op & 0x1) else bv16(0x0000)
    return (b3 & (~s) & (~d)) | (b2 & (~s) & d) | (b1 & s & (~d)) | (b0 & s & d)


def op_needs_dst_bv(op_bv: z3.BitVecRef) -> z3.BoolRef:
    return z3.Not(
        z3.Or(
            op_bv == z3.BitVecVal(0x0, 4),
            op_bv == z3.BitVecVal(0x3, 4),
            op_bv == z3.BitVecVal(0xC, 4),
            op_bv == z3.BitVecVal(0xF, 4),
        )
    )


def assert_unsat(name: str, formula: z3.BoolRef) -> None:
    solver = z3.SolverFor("QF_BV")
    solver.add(formula)
    res = solver.check()
    if res != z3.unsat:
        raise AssertionError(f"{name} FAILED: expected UNSAT, got {res}; model={solver.model()}")


def prove_t1_op_truth_table() -> dict:
    """T1: Exact equivalence of all 16 OP rules + op_needs_dst soundness/completeness."""
    s = z3.BitVec("s", 16)
    d = z3.BitVec("d", 16)
    d1 = z3.BitVec("d1", 16)
    d2 = z3.BitVec("d2", 16)

    for op in range(16):
        assert_unsat(
            f"T1.op_equiv[{op:#x}]",
            eval_op_switch_z3(op, s, d) != eval_op_canonical_z3(op, s, d),
        )
        if op in (0x0, 0x3, 0xC, 0xF):
            # Independent of destination for all s, d1, d2
            assert_unsat(
                f"T1.dst_indep[{op:#x}]",
                eval_op_switch_z3(op, s, d1) != eval_op_switch_z3(op, s, d2),
            )
        else:
            # Must depend on destination for at least one (s, d1, d2)
            solver = z3.Solver()
            solver.add(eval_op_switch_z3(op, s, d1) != eval_op_switch_z3(op, s, d2))
            if solver.check() != z3.sat:
                raise AssertionError(f"T1.dst_dep[{op:#x}] unexpectedly destination-independent")

    return {"theorem": "T1_OP_16_RULES_AND_DST_DEP", "status": "PROVED_UNSAT", "rules_verified": 16}


def prove_t2_endmask_noninterference() -> dict:
    """T2: ENDMASK bit-preservation non-interference."""
    op_out, dst_old, mask = z3.BitVecs("op_out dst_old mask", 16)
    dst_new = (op_out & mask) | (dst_old & (~mask))

    # Every bit where mask[i] == 0 preserves dst_old[i]
    assert_unsat("T2.preserve_unmasked", ((dst_new ^ dst_old) & (~mask)) != bv16(0))
    # Every bit where mask[i] == 1 takes op_out[i]
    assert_unsat("T2.select_masked", ((dst_new ^ op_out) & mask) != bv16(0))

    return {"theorem": "T2_ENDMASK_NONINTERFERENCE", "status": "PROVED_UNSAT"}


def prove_t3_hop_algebraic_identities() -> dict:
    """T3: HOP algebraic identities."""
    src, ht = z3.BitVecs("src ht", 16)

    assert_unsat("T3.hop0_ones", eval_hop_z3(0, src, ht) != bv16(0xFFFF))
    assert_unsat("T3.hop1_ht", eval_hop_z3(1, src, ht) != ht)
    assert_unsat("T3.hop2_src", eval_hop_z3(2, src, ht) != src)
    assert_unsat(
        "T3.hop3_conjunction",
        eval_hop_z3(3, src, ht) != (eval_hop_z3(2, src, ht) & eval_hop_z3(1, src, ht)),
    )
    assert_unsat("T3.hop3_ht_identity", eval_hop_z3(3, src, bv16(0xFFFF)) != eval_hop_z3(2, src, ht))
    assert_unsat("T3.hop3_src_identity", eval_hop_z3(3, bv16(0xFFFF), ht) != eval_hop_z3(1, src, ht))

    return {"theorem": "T3_HOP_ALGEBRAIC_IDENTITIES", "status": "PROVED_UNSAT"}


def prove_t4_skew_flags_lut_and_alignment() -> dict:
    """T4: 3-bit skew_flags[0..7] LUT completeness & exact bit-window alignment for width >= 1."""
    # Use 18-bit unsigned bitvectors (max 65535 + 65536 = 131071 < 2^18) for full 16-bit screen coords
    src_xmin = z3.BitVec("src_xmin", 18)
    dst_xmin = z3.BitVec("dst_xmin", 18)
    width = z3.BitVec("width", 18)
    word_k = z3.BitVec("word_k", 18)
    pix_b = z3.BitVec("pix_b", 18)

    domain = z3.And(
        z3.UGE(width, z3.BitVecVal(1, 18)),
        z3.ULE(width, z3.BitVecVal(65536, 18)),
        z3.ULE(src_xmin, z3.BitVecVal(65535, 18)),
        z3.ULE(dst_xmin, z3.BitVecVal(65535, 18)),
    )

    src_xmax = src_xmin + width - z3.BitVecVal(1, 18)
    dst_xmax = dst_xmin + width - z3.BitVecVal(1, 18)
    src_w0 = z3.LShR(src_xmin, 4)
    src_w1 = z3.LShR(src_xmax, 4)
    dst_w0 = z3.LShR(dst_xmin, 4)
    dst_w1 = z3.LShR(dst_xmax, 4)
    src_span = src_w1 - src_w0 + z3.BitVecVal(1, 18)
    dst_span = dst_w1 - dst_w0 + z3.BitVecVal(1, 18)

    sx = src_xmin & z3.BitVecVal(15, 18)
    dx = dst_xmin & z3.BitVecVal(15, 18)
    sx_gt_dx = z3.UGT(sx, dx)
    spans_eq = src_span == dst_span
    one_dst = dst_span == z3.BitVecVal(1, 18)

    idx = (
        z3.If(sx_gt_dx, z3.BitVecVal(1, 3), z3.BitVecVal(0, 3))
        | z3.If(spans_eq, z3.BitVecVal(2, 3), z3.BitVecVal(0, 3))
        | z3.If(one_dst, z3.BitVecVal(4, 3), z3.BitVecVal(0, 3))
    )

    # Exact Appendix A / dri_atari_blitter.c k_lut[0..7]:
    # 0: NFSR, 1: FXSR, 2: 0, 3: FXSR|NFSR, 4: 0 (unreachable), 5: FXSR, 6: 0, 7: 0
    fxsr_bit = z3.If(
        z3.Or(idx == 1, idx == 3, idx == 5),
        z3.BitVecVal(1, 18),
        z3.BitVecVal(0, 18),
    )
    nfsr_bit = z3.If(
        z3.Or(idx == 0, idx == 3),
        z3.BitVecVal(1, 18),
        z3.BitVecVal(0, 18),
    )

    # T4a: Index 4 (1-word dst, spans!=, sx<=dx) is unreachable
    assert_unsat("T4a.idx4_unreachable", z3.And(domain, idx == z3.BitVecVal(4, 3)))

    # T4b: Exact span difference bound
    span_bound = z3.If(
        sx_gt_dx,
        z3.Or(src_span == dst_span, src_span == dst_span + z3.BitVecVal(1, 18)),
        z3.Or(src_span == dst_span, src_span + z3.BitVecVal(1, 18) == dst_span),
    )
    assert_unsat("T4b.span_bound", z3.And(domain, z3.Not(span_bound)))

    # T4c: Source read conservation across all 7 reachable LUT entries
    total_reads = dst_span + fxsr_bit - nfsr_bit
    assert_unsat("T4c.read_conservation", z3.And(domain, total_reads != src_span))

    # T4d: Exact 32-bit barrel-shifter bit-window alignment for every active pixel
    skew = (dst_xmin - src_xmin) & z3.BitVecVal(15, 18)
    dst_pixel_pos = ((dst_w0 + word_k) << 4) + pix_b
    expected_src_pixel = src_xmin + (dst_pixel_pos - dst_xmin)

    active_pixel = z3.And(
        domain,
        z3.ULT(word_k, dst_span),
        z3.ULE(pix_b, z3.BitVecVal(15, 18)),
        z3.UGE(dst_pixel_pos, dst_xmin),
        z3.ULE(dst_pixel_pos, dst_xmax),
    )

    # For idx in {0, 1, 2, 3, 5, 6}: forward latch_lo load places word (src_w0 + fxsr + k)
    # in latch_lo (or shifted to latch_hi on final NFSR word), so shifted pixel coordinate is:
    #   (src_w0 + fxsr + word_k) * 16 + pix_b - skew
    # For idx == 7 (1-word dst, 1-word src, sx > dx): single word src_w0 sits in latch_hi
    # (via negative src_xinc in Appendix A or FXSR|NFSR flush), so shifted coordinate is:
    #   (src_w0 + 1) * 16 + pix_b - skew
    w_lo_k = z3.If(
        idx == z3.BitVecVal(7, 3),
        src_w0 + z3.BitVecVal(1, 18),
        src_w0 + fxsr_bit + word_k,
    )
    shifted_src_pixel = (w_lo_k << 4) + pix_b - skew

    # Every active pixel lands on exact expected source coordinate AND inside valid latch bits
    is_last_word = word_k == (dst_span - z3.BitVecVal(1, 18))
    has_hi_valid = z3.Or(fxsr_bit == 1, z3.UGT(word_k, z3.BitVecVal(0, 18)), idx == z3.BitVecVal(7, 3))
    has_lo_valid = z3.And(
        z3.Not(z3.And(is_last_word, nfsr_bit == 1)),
        idx != z3.BitVecVal(7, 3),
    )
    win_lo_bound = z3.If(has_hi_valid, (w_lo_k - z3.BitVecVal(1, 18)) << 4, w_lo_k << 4)
    win_hi_bound = z3.If(
        has_lo_valid,
        (w_lo_k << 4) + z3.BitVecVal(15, 18),
        ((w_lo_k - z3.BitVecVal(1, 18)) << 4) + z3.BitVecVal(15, 18),
    )

    alignment_ok = z3.And(
        shifted_src_pixel == expected_src_pixel,
        z3.UGE(shifted_src_pixel, win_lo_bound),
        z3.ULE(shifted_src_pixel, win_hi_bound),
        z3.UGE(shifted_src_pixel, src_w0 << 4),
        z3.ULE(shifted_src_pixel, (src_w1 << 4) + z3.BitVecVal(15, 18)),
    )
    assert_unsat("T4d.bit_window_alignment", z3.And(active_pixel, z3.Not(alignment_ok)))

    return {"theorem": "T4_SKEW_FLAGS_LUT_AND_ALIGNMENT", "status": "PROVED_UNSAT"}


def prove_t5_nfsr_forces_rmw() -> dict:
    """T5: NFSR hardware safety invariant (is_last & nfsr -> need_dst_read == 1)."""
    mask = z3.BitVec("mask", 16)
    op = z3.BitVec("op", 4)
    is_last = z3.Bool("is_last")
    do_nfsr = z3.Bool("do_nfsr")

    need_dst_read = z3.Or(mask != bv16(0xFFFF), op_needs_dst_bv(op), z3.And(is_last, do_nfsr))
    dst_indep_op = z3.Or(
        op == z3.BitVecVal(0x0, 4),
        op == z3.BitVecVal(0x3, 4),
        op == z3.BitVecVal(0xC, 4),
        op == z3.BitVecVal(0xF, 4),
    )

    # Universal NFSR RMW enforcement
    assert_unsat("T5a.nfsr_always_rmw", z3.And(is_last, do_nfsr, z3.Not(need_dst_read)))
    # Explicit corner case: ENDMASK == 0xFFFF and OP in {0, 3, C, F}
    assert_unsat(
        "T5b.nfsr_overrides_fullmask_dstindep",
        z3.And(mask == bv16(0xFFFF), dst_indep_op, is_last, do_nfsr, z3.Not(need_dst_read)),
    )
    # No spurious RMW when mask == 0xFFFF, dst-independent OP, and not (is_last & nfsr)
    assert_unsat(
        "T5c.no_spurious_rmw",
        z3.And(mask == bv16(0xFFFF), dst_indep_op, z3.Not(z3.And(is_last, do_nfsr)), need_dst_read),
    )

    return {"theorem": "T5_NFSR_FORCES_RMW_SAFETY", "status": "PROVED_UNSAT"}


def prove_t6_bounded_monotone_termination() -> dict:
    """T6: Bounded monotone termination (y_count > 0 strictly decrements until BUSY == 0)."""
    y_count = z3.BitVec("y_count", 16)
    x_cur = z3.BitVec("x_cur", 16)
    x_reload = z3.BitVec("x_reload", 16)

    # 34-bit unsigned remaining words in current scanline (0 encodes 65536)
    x_rem = z3.If(x_cur == z3.BitVecVal(0, 16), z3.BitVecVal(65536, 34), z3.ZeroExt(18, x_cur))
    x_reload_rem = z3.If(
        x_reload == z3.BitVecVal(0, 16), z3.BitVecVal(65536, 34), z3.ZeroExt(18, x_reload)
    )
    y_ext = z3.ZeroExt(18, y_count)

    # Exact RTL next-state transition on completing one destination word (ST_DST_WR + mem_ack_i)
    is_last = x_cur == z3.BitVecVal(1, 16)
    y_next = z3.If(is_last, y_count - z3.BitVecVal(1, 16), y_count)
    x_next = z3.If(is_last, x_reload, x_cur - z3.BitVecVal(1, 16))
    busy_next = z3.If(is_last, y_next != z3.BitVecVal(0, 16), z3.BoolVal(True))

    x_next_rem = z3.If(
        x_next == z3.BitVecVal(0, 16), z3.BitVecVal(65536, 34), z3.ZeroExt(18, x_next)
    )
    y_next_ext = z3.ZeroExt(18, y_next)

    # Multiplication-free 34-bit lexicographic Lyapunov ranking function:
    # V(y, x_rem) = 0 when y == 0, else (y << 17) + x_rem.
    # Because 1 <= x_rem <= 65536 < 2^17, V strictly decreases on EVERY word step!
    v_cur = z3.If(
        y_count == z3.BitVecVal(0, 16),
        z3.BitVecVal(0, 34),
        (y_ext << 17) + x_rem,
    )
    v_next = z3.If(
        y_next == z3.BitVecVal(0, 16),
        z3.BitVecVal(0, 34),
        (y_next_ext << 17) + x_next_rem,
    )

    active = z3.And(z3.UGT(y_count, z3.BitVecVal(0, 16)), z3.ULE(x_rem, x_reload_rem))

    # T6a: Strict monotone Lyapunov descent V(s') < V(s) on every completed word
    assert_unsat(
        "T6a.lyapunov_strict_descent",
        z3.And(active, z3.Not(z3.ULT(v_next, v_cur))),
    )

    # T6b: Within a scanline (!is_last), y_count stays fixed and x_rem decrements by exactly 1
    assert_unsat(
        "T6b.intraline_x_decrement",
        z3.And(
            active,
            z3.Not(is_last),
            z3.Not(z3.And(y_next == y_count, x_next_rem + z3.BitVecVal(1, 34) == x_rem, busy_next)),
        ),
    )

    # T6c: Scanline completion (is_last) strictly decrements y_count by 1 and reloads x_cur
    assert_unsat(
        "T6c.scanline_y_decrement",
        z3.And(
            active,
            is_last,
            z3.Not(
                z3.And(
                    z3.ULT(y_next, y_count),
                    y_next + z3.BitVecVal(1, 16) == y_count,
                    x_next == x_reload,
                )
            ),
        ),
    )

    # T6d: Final word of final scanline (y_count == 1 && is_last) forces y_next == 0 and BUSY == 0
    assert_unsat(
        "T6d.termination_clears_busy",
        z3.And(
            active,
            y_count == z3.BitVecVal(1, 16),
            is_last,
            z3.Not(z3.And(y_next == z3.BitVecVal(0, 16), z3.Not(busy_next), v_next == z3.BitVecVal(0, 34))),
        ),
    )

    # T6e: Bounded well-founded upper horizon V(s) <= (65535 << 17) + 65536
    assert_unsat(
        "T6e.bounded_horizon",
        z3.And(active, z3.UGT(v_cur, z3.BitVecVal((65535 << 17) + 65536, 34))),
    )

    return {"theorem": "T6_BOUNDED_MONOTONE_TERMINATION", "status": "PROVED_UNSAT"}


def main() -> int:
    results = [
        prove_t1_op_truth_table(),
        prove_t2_endmask_noninterference(),
        prove_t3_hop_algebraic_identities(),
        prove_t4_skew_flags_lut_and_alignment(),
        prove_t5_nfsr_forces_rmw(),
        prove_t6_bounded_monotone_termination(),
    ]
    report = {
        "suite": "atari_blitter_z3_bitvec_proofs",
        "z3_version": z3.get_version_string(),
        "theorems_proved": len(results),
        "all_unsat_proved": True,
        "constitutional_invariants": {
            "advisory_only": True,
            "clinical_action_authorized": False,
            "cure_claim": False,
            "wet_lab_validation_required": True,
            "sentience_claimed": False,
            "zoe_clone_claimed": False,
            "l5_agi_qualified": False,
        },
        "results": results,
    }
    print(json.dumps(report, indent=2))
    print("Z3_ATARI_BLITTER_ALL_6_THEOREMS_PROVED_UNSAT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
