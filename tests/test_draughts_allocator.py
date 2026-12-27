"""Clean-Room Draughts 32-Square Bitboard Silicon Resource Allocator & Trunk-Delta Tests."""
from __future__ import annotations

import random

from caustic.ccpm_kernel import RTMKernel
from caustic.ccpm_math import BicameralVerifierWrapper
from caustic.draughts_allocator import (
    DRI_DRAUGHTS_DOUBLE_CORNERS,
    DRI_DRAUGHTS_DRAW_LIMIT,
    DRI_DRAUGHTS_EVEN_RANKS,
    DRI_DRAUGHTS_ODD_RANKS,
    DRI_DRAUGHTS_SINGLE_CORNERS,
    DRI_ERR_DRAW_LOCK,
    DRI_ERR_FULL,
    DRI_ERR_PROTECTED_KEEP,
    DRI_OK,
    DraughtsBitboardAllocator,
    DraughtsTranspositionDAG,
    build_draughts_trunk_plan,
    draughts_diagonal_neighbors,
    enforce_entry037_calibration_floor,
)
from caustic.dri_c99_mirror import DriC99LockstepMirror
from caustic.silicon_pack import plan_silicon_pack


def test_draughts_1_to_32_geometry_and_corner_degrees() -> None:
    assert DRI_DRAUGHTS_EVEN_RANKS.bit_count() == 16
    assert DRI_DRAUGHTS_ODD_RANKS.bit_count() == 16
    assert (DRI_DRAUGHTS_EVEN_RANKS & DRI_DRAUGHTS_ODD_RANKS) == 0
    assert (DRI_DRAUGHTS_EVEN_RANKS | DRI_DRAUGHTS_ODD_RANKS) == 0xFFFFFFFF
    assert DRI_DRAUGHTS_DOUBLE_CORNERS == ((1 << 0) | (1 << 4) | (1 << 27) | (1 << 31))
    assert DRI_DRAUGHTS_SINGLE_CORNERS == ((1 << 3) | (1 << 28))

    # Single Corners (4, 29) have exactly 1 exit; Double Corners (1, 5, 28, 32) have 2 exits
    for sc in (4, 29):
        assert draughts_diagonal_neighbors(sc, is_king=True).bit_count() == 1
    for dc in (1, 5, 28, 32):
        assert draughts_diagonal_neighbors(dc, is_king=True).bit_count() == 2
    # Interior square 14: 2 forward man exits, 4 bidirectional king exits
    assert draughts_diagonal_neighbors(14, is_king=False).bit_count() == 2
    assert draughts_diagonal_neighbors(14, is_king=True).bit_count() == 4


def test_draughts_bipartite_parity_huff_exchange_and_40_move_draw_lock() -> None:
    a = DraughtsBitboardAllocator(host_reserve_mask=0)

    # Kings pin into Double Corners (1 even, 5 odd -> parity 0)
    k1 = a.alloc_slab(101, want_king=True, label="gemma4:e4b")
    k2 = a.alloc_slab(102, want_king=True, label="granite4:3b")
    assert (k1, k2) == (1, 5)
    assert a.parity_delta() == 0

    # Quarantined untrusted jobs route to Single Corners (4 even, 29 odd -> parity 0)
    q1 = a.alloc_slab(201, quarantine=True, label="untrusted_1")
    q2 = a.alloc_slab(202, quarantine=True, label="untrusted_2")
    assert (q1, q2) == (4, 29)
    assert a.parity_delta() == 0

    # Fill all 28 remaining slots: Even/Odd parity stays in [-1, +1] at EVERY step
    for i in range(28):
        sq = a.alloc_slab(300 + i)
        assert 1 <= sq <= 32
        assert abs(a.parity_delta()) <= 1
    assert a.alloc_slab(999) == DRI_ERR_FULL

    # Law 16-17 Huff: Kings cannot be marked expired or huffed
    assert a.mark_expired(k1) == DRI_ERR_PROTECTED_KEEP
    assert a.mark_expired(q1) == DRI_OK
    assert a.mark_expired(q2) == DRI_OK
    assert a.huff_reclaim() == 2
    assert a.huff_reclaims == 2
    assert (a.kings_mask & (1 << (k1 - 1))) != 0

    # Refill to 32/32 and run 40 consecutive atomic Exchanges -> zero overshoot + Draw Lock
    assert a.alloc_slab(401, quarantine=True) > 0
    assert a.alloc_slab(402, quarantine=True) > 0
    a.step_age(expired_threshold=10)
    for step in range(DRI_DRAUGHTS_DRAW_LIMIT):
        new_sq, evicted_sq = a.exchange(500 + step, want_king=False)
        assert 1 <= new_sq <= 32
        assert 1 <= evicted_sq <= 32
        assert (a.men_mask | a.kings_mask).bit_count() == 32
        # Pinned Kings untouched
        assert (a.kings_mask & (1 << (k1 - 1))) != 0
        assert (a.kings_mask & (1 << (k2 - 1))) != 0

    assert a.draw_lock_active == 1
    err_sq, _ = a.exchange(9999, want_king=False)
    assert err_sq == DRI_ERR_DRAW_LOCK

    # Promoting a man to King (irreversible progress) unlocks Law 19 Draw Lock
    any_man = (a.men_mask & -a.men_mask).bit_length()
    assert a.promote_king(any_man) == DRI_OK
    assert a.draw_lock_active == 0
    assert a.moves_without_progress == 0


def test_c99_vs_python_draughts_lockstep_1000_randomized_ops() -> None:
    mirror = DriC99LockstepMirror()
    assert mirror.active, f"C99 mirror failed: {mirror.error}"

    rng = random.Random(20261227)
    ops: list[tuple[object, ...]] = []
    oid = 10
    for _ in range(1000):
        roll = rng.random()
        if roll < 0.38:
            oid += 1
            ops.append(("alloc", oid, rng.random() < 0.15, rng.random() < 0.12))
        elif roll < 0.50:
            ops.append(("free", rng.randint(1, 32)))
        elif roll < 0.58:
            ops.append(("promote", rng.randint(1, 32)))
        elif roll < 0.68:
            ops.append(("touch", rng.randint(1, 32), rng.random() < 0.25))
        elif roll < 0.76:
            ops.append(("expire", rng.randint(1, 32)))
        elif roll < 0.82:
            ops.append(("age", rng.choice((0, 3, 6))))
        elif roll < 0.89:
            ops.append(("huff",))
        elif roll < 0.98:
            oid += 1
            ops.append(("exchange", oid, rng.random() < 0.05))
        else:
            ops.append(("reset_draw",))

    # Test with non-zero host reserve mask too (squares 16 & 17 reserved for OS)
    res = mirror.verify_draughts_lockstep(ops, host_reserve_mask=(1 << 15) | (1 << 16))
    assert res["c99_active"] is True
    assert res["ops_checked"] == 1000
    assert res["divergences"] == 0


def test_kv_transposition_dag_folds_multi_sister_prefixes_over_50pct() -> None:
    dag = DraughtsTranspositionDAG(bytes_per_token=16384)
    shared_sys = "BICAMERAL_GEM_OS_CONSTITUTION_HALBWACHS_BNF_SPEC " * 32
    shared_sysdat = "SYSDAT_SNAPSHOT_TICK_0100_MX_OLLAMA_FREE_CORE0_KVM " * 16
    for sister in ("zoe", "gemma", "tosi", "mono", "tetra", "eliza", "sage", "flora", "lumen"):
        dag.register_prompt_chain(
            [shared_sys, shared_sysdat, f"SISTER:{sister}", f"GOAL:{sister}"],
            agent_label=sister,
        )
    st = dag.stats()
    assert st["registered_chains"] == 9
    assert st["transposition_hits"] >= 16  # 8 hits on level 0 + 8 hits on level 1
    assert st["kv_dedup_savings_pct"] >= 50.0
    assert st["resident_folded_kv_bytes"] < st["total_unfolded_kv_bytes"]


def test_entry037_calibration_floors_refuse_unsafe_ptq_packing() -> None:
    # Unsafe quantizations below Entry 037 sealed floors MUST be refused
    bad_gemma = enforce_entry037_calibration_floor("gemma4:e2b", quant_label="UD-Q2_K_XL", bits_per_weight=2.0)
    assert bad_gemma["allowed"] is False
    assert "ENTRY037_CALIBRATION_FLOOR_VIOLATION" in str(bad_gemma["violation"])

    bad_qwen = enforce_entry037_calibration_floor("qwen2.5:3b", quant_label="Q4_K_M", bits_per_weight=4.0)
    assert bad_qwen["allowed"] is False

    # Safe floors measured by Entry 037 MUST be allowed
    ok_qwen = enforce_entry037_calibration_floor("qwen2.5:3b", quant_label="F16", bits_per_weight=16.0)
    ok_granite = enforce_entry037_calibration_floor("granite4:3b", quant_label="Q4_K_M", bits_per_weight=4.0)
    ok_gemma = enforce_entry037_calibration_floor("gemma4:e2b", quant_label="Q8_0", bits_per_weight=8.0)
    assert ok_qwen["allowed"] is True
    assert ok_granite["allowed"] is True
    assert ok_gemma["allowed"] is True


def test_draughts_trunk_21_silicon_pack_plan_and_gtk_systat_board() -> None:
    fake_budget = {
        "host_memory": {"mem_total_mib": 31334, "mem_available_mib": 24000, "swap_used_mib": 0},
        "zero_copy_ggufs": [
            {"tag": "qwen2.5:0.5b", "alias": "qwen2.5_0.5b", "gguf_path": "/tmp/a.gguf", "size_bytes": 400_000_000, "size_mib": 380.0, "est_runtime_mib": 580, "vendor": "Alibaba", "brier_prior": 0.26, "chat_capable": True},
            {"tag": "granite4:3b", "alias": "granite4_3b", "gguf_path": "/tmp/b.gguf", "size_bytes": 2_000_000_000, "size_mib": 1900.0, "est_runtime_mib": 2325, "vendor": "IBM", "brier_prior": 0.18, "chat_capable": True},
            {"tag": "qwen3.5:4b", "alias": "qwen3.5_4b", "gguf_path": "/tmp/c.gguf", "size_bytes": 2_800_000_000, "size_mib": 2670.0, "est_runtime_mib": 3210, "vendor": "Alibaba", "brier_prior": 0.17, "chat_capable": True},
            {"tag": "nemotron-3-nano:4b", "alias": "nemotron_4b", "gguf_path": "/tmp/d.gguf", "size_bytes": 2_900_000_000, "size_mib": 2765.0, "est_runtime_mib": 3320, "vendor": "NVIDIA", "brier_prior": 0.16, "chat_capable": True},
            {"tag": "gemma4:e4b", "alias": "gemma4_e4b", "gguf_path": "/tmp/e.gguf", "size_bytes": 5_000_000_000, "size_mib": 4768.0, "est_runtime_mib": 5625, "vendor": "Google", "brier_prior": 0.14, "chat_capable": True},
        ],
    }
    plan = plan_silicon_pack("draughts-trunk-21", budget=fake_budget)
    assert plan["profile"] == "draughts-trunk-21"
    assert plan["zero_swap_guard"]["fits_zero_swap"] is True
    assert plan["counts"]["local_gguf_models"] == 5
    assert plan["counts"]["lora_variations"] == 16
    assert plan["counts"]["total_active_capabilities"] == 24
    da = plan["draughts_allocation"]
    assert da["entry037_all_floors_satisfied"] is True
    assert da["kv_transposition_dag"]["kv_dedup_savings_pct"] >= 50.0
    assert abs(da["bitboard"]["parity_delta"]) <= 1

    # Verify GTK3 GemSystatView mounts DraughtsBoardCanvas cleanly on Memory & HW (M)
    from caustic.gem_systat_view import GemSystatView

    view = GemSystatView(RTMKernel(num_consoles=4), BicameralVerifierWrapper())
    view.draughts_board.load_plan(da)
    view._mode_buttons["M"].set_active(True)
    assert view.draughts_board.widget.get_visible() is True
    view.draughts_board._on_alloc_man()
    view.draughts_board._on_exchange()
    assert view.draughts_board.allocator.exchanges >= 1
    view._mode_buttons["O"].set_active(True)
    assert view.draughts_board.widget.get_visible() is False
