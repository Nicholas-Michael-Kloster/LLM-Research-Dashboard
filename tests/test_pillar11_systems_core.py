"""Comprehensive tests for Pillar 11 (Systems Core: Access Manager B-Tree, Display Manager, & SID Debugger)."""
from __future__ import annotations

import os
import pathlib
import re
import pytest

from caustic.ccpm_kernel import PCP_ATTR, PCP_CHAR, PCP_EXT, VirtualConsoleManager
from caustic.dri_access_manager import (
    AccessManagerStore,
    DRI_BTLOCK_EXCLUSIVE_VAL,
    DRI_BTLOCK_NONE_VAL,
    DRI_BTLOCK_SHARED_VAL,
    DRI_BTREE_KEY_LEN,
    DRI_BTREE_MAX_CHILDREN,
    DRI_BTREE_MAX_INDEXES,
    DRI_BTREE_MAX_KEYS,
    DRI_BTREE_MAX_NODES,
    DRI_BTREE_MAX_RECORDS,
    DRI_BTREE_ORDER,
    DRI_ERR_BTREE_DUP_LIMIT,
    DRI_ERR_BTREE_FULL,
    DRI_ERR_BTREE_LOCKED,
    DRI_ERR_BTREE_NOT_FOUND,
    DRI_OK,
    index_gem_traces,
    verify_access_btree_c99_lockstep,
)
from caustic.dri_display_manager import (
    ACCESS_QUERY_FORM,
    BUILTIN_DISPLAY_FORMS,
    CDOS_XIOS_PROFILE_FORM,
    DISPLAY_MANAGER_CSS,
    FieldAttr,
    SID_PASSPOINT_FORM,
    SYSTAT_FILTER_FORM,
    ScreenField,
    ScreenForm,
    build_gtk_form_widget,
)
from caustic.dri_sid_debugger import (
    DRI_ERR_MRANGE_FAULT,
    DRI_ERR_SID_EXPR_INVALID,
    DRI_ERR_SID_PP_FULL,
    DRI_ERR_SID_SYM_NOT_FOUND,
    DRI_RING_PL0,
    DRI_RING_PL3,
    DRI_SID_MAX_PASSPOINTS,
    DRI_SID_MAX_SYMBOLS,
    DRI_SID_PRED_EQ,
    DRI_SID_PRED_GT,
    DRI_SID_PRED_NONE,
    DRI_SID_STOP_BREAKPOINT_VAL,
    DRI_SID_STOP_HALBWACHS_VETO_VAL,
    DRI_SID_STOP_MRANGE_FAULT_VAL,
    DRI_SID_STOP_PASSPOINT_VAL,
    DRI_SID_STOP_STEP_VAL,
    DRI_SID_TRACE_CAP,
    GemSidDebugView,
    SID_DEBUG_CSS,
    SidSymbolicDebugger,
    verify_sid_c99_lockstep,
)


# ---------------------------------------------------------------------------
# Pillar 11A: Access Manager B-Tree Tests
# ---------------------------------------------------------------------------


def test_pillar11a_abi_constants_and_c99_1000_ops_lockstep() -> None:
    assert DRI_BTREE_ORDER == 4
    assert DRI_BTREE_MAX_KEYS == 7
    assert DRI_BTREE_MAX_CHILDREN == 8
    assert DRI_BTREE_MAX_NODES == 128
    assert DRI_BTREE_MAX_RECORDS == 256
    assert DRI_BTREE_MAX_INDEXES == 4
    assert DRI_BTREE_KEY_LEN == 32
    assert DRI_ERR_BTREE_FULL == -27
    assert DRI_ERR_BTREE_NOT_FOUND == -28
    assert DRI_ERR_BTREE_LOCKED == -29
    assert DRI_ERR_BTREE_DUP_LIMIT == -30

    res = verify_access_btree_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["stats"]["total_inserts"] > 0
    assert res["stats"]["total_deletes"] > 0
    assert res["stats"]["reclaimed_records"] > 0
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False
    assert res["constitutional"]["cure_claim"] is False
    assert res["constitutional"]["wet_lab_validation_required"] is True
    assert res["constitutional"]["sentience_claimed"] is False
    assert res["constitutional"]["zoe_clone_claimed"] is False
    assert res["constitutional"]["l5_agi_qualified"] is False


def test_pillar11a_btree_duplicates_range_scan_locks_reclaim_and_gem_traces() -> None:
    store = AccessManagerStore(num_indexes=4)
    rows = [
        {"seq": i, "phase": "HALBWACHS_STEP" if i % 2 == 0 else "PROPRIOCEPTION_FRAME",
         "model": "gemma4:e4b" if i % 3 == 0 else "qwen4:35b",
         "a_tau": 1 + (i % 4), "phi4": 0.65 + (i % 5) * 0.07}
        for i in range(36)
    ]
    idx_res = index_gem_traces(store, rows)
    assert idx_res["indexed"] == 36
    assert idx_res["skipped_full"] == 0
    assert idx_res["invariants_ok"] is True

    # Exact duplicate search on index 0
    rc, hits = store.search(0, "HALBWACHS_STEP")
    assert rc == DRI_OK and len(hits) == 18
    assert hits == sorted(hits)

    # Ascending vs descending range scan on index 3 (sequence order)
    rc_a, asc = store.range_scan(3, "000000000005", "000000000014", descending=False)
    rc_d, desc = store.range_scan(3, "000000000005", "000000000014", descending=True)
    assert rc_a == DRI_OK and rc_d == DRI_OK
    assert len(asc) == 10 and asc == list(reversed(desc))

    # Multi-process locking & delete protection
    rid = hits[0]
    assert store.lock_record(rid, 101, DRI_BTLOCK_SHARED_VAL) == DRI_OK
    assert store.lock_record(rid, 102, DRI_BTLOCK_SHARED_VAL) == DRI_OK
    assert store.lock_record(rid, 101, DRI_BTLOCK_EXCLUSIVE_VAL) == DRI_ERR_BTREE_LOCKED
    assert store.delete(rid, caller_pid=101) == DRI_ERR_BTREE_LOCKED
    assert store.unlock_record(rid, 102) == DRI_OK
    assert store.lock_record(rid, 101, DRI_BTLOCK_EXCLUSIVE_VAL) == DRI_OK
    assert store.delete(rid, caller_pid=202) == DRI_ERR_BTREE_LOCKED
    assert store.delete(rid, caller_pid=101) == DRI_OK
    assert store.verify_invariants() == DRI_OK
    assert store.get_record(rid) is None

    # Duplicate limit check
    assert store.set_dup_limit(0, 17) == DRI_OK
    rc_dup, _ = store.insert(["HALBWACHS_STEP", "m", "a001_p0900", "000000000999"])
    assert rc_dup == DRI_ERR_BTREE_DUP_LIMIT
    assert store.verify_invariants() == DRI_OK

    # Delete all remaining records -> O(1) free-list returns to 100% free capacity
    for r in list(idx_res["rec_ids"]):
        if store.records[r].active:
            assert store.delete(r, caller_pid=1) == DRI_OK
            assert store.verify_invariants() == DRI_OK
    st = store.stats()
    assert st["active_records"] == 0
    assert st["used_nodes"] == 0
    assert st["free_nodes"] == DRI_BTREE_MAX_NODES
    assert st["free_records"] == DRI_BTREE_MAX_RECORDS
    assert st["reclaimed_records"] == 36
    assert st["reclaimed_nodes"] > 0


# ---------------------------------------------------------------------------
# Pillar 11B: Display Manager Declarative Forms Tests
# ---------------------------------------------------------------------------


def test_pillar11b_display_forms_catalog_json_seal_validation_and_ansi(tmp_path: pathlib.Path) -> None:
    assert set(BUILTIN_DISPLAY_FORMS.keys()) == {
        "SYSTAT_FILTER_FORM",
        "ACCESS_QUERY_FORM",
        "CDOS_XIOS_PROFILE_FORM",
        "SID_PASSPOINT_FORM",
    }
    assert FieldAttr.NORMAL == 0
    assert bool(FieldAttr.REQUIRED | FieldAttr.READONLY | FieldAttr.BLINK | FieldAttr.INVERSE | FieldAttr.UNDERLINE | FieldAttr.HALF_INTENSITY)

    # Round-trip .gemform.json with SHA-384 seal + tamper detection
    out_file = tmp_path / "systat_filter.gemform.json"
    seal = SYSTAT_FILTER_FORM.save_json(out_file)
    assert len(seal) == 96
    loaded = ScreenForm.load_json(out_file, verify_seal=True)
    assert loaded.form_id == "SYSTAT_FILTER_FORM"
    assert loaded.sha384_seal() == seal

    tampered = out_file.read_text(encoding="utf-8").replace("HALBWACHS_LOCK", "BYPASS_GATE___")
    bad_file = tmp_path / "tampered.gemform.json"
    bad_file.write_text(tampered, encoding="utf-8")
    with pytest.raises(ValueError, match="GEMFORM_SHA384_MISMATCH"):
        ScreenForm.load_json(bad_file, verify_seal=True)

    # Validation: valid payload, readonly mutation rejected, required missing, bounds violation
    ok_res = SYSTAT_FILTER_FORM.validate({"mode": "P", "min_prio": 10, "max_prio": 200, "console_id": 1, "only_blocked": True})
    assert ok_res["ok"] is True
    assert ok_res["normalized"]["mode"] == "P"
    assert ok_res["constitutional"]["advisory_only"] is True

    bad_res = SYSTAT_FILTER_FORM.validate({"mode": "INVALID", "min_prio": -5, "policy": "TAMPER"})
    assert bad_res["ok"] is False
    codes = {(e["field"], e["code"]) for e in bad_res["errors"]}
    assert ("mode", "INVALID_CHOICE") in codes
    assert ("min_prio", "BELOW_MIN") in codes
    assert ("policy", "READONLY_FIELD") in codes

    # Required missing check on SID_PASSPOINT_FORM
    miss_res = SID_PASSPOINT_FORM.validate({"addr_expr": "", "pass_count": 0, "pred_val": "0x10"})
    assert miss_res["ok"] is False
    miss_codes = {(e["field"], e["code"]) for e in miss_res["errors"]}
    assert ("addr_expr", "REQUIRED_MISSING") in miss_codes
    assert ("pass_count", "BELOW_MIN") in miss_codes

    # 80x25 ANSI screen buffer dimensions and content
    for form in (SYSTAT_FILTER_FORM, ACCESS_QUERY_FORM, CDOS_XIOS_PROFILE_FORM, SID_PASSPOINT_FORM):
        buf = form.render_ansi()
        lines = buf.splitlines()
        assert len(lines) == 25
        assert all(len(line) == 80 for line in lines)
        assert form.form_id in buf


def test_pillar11b_vframe_provenance_and_theme_neutral_gtk() -> None:
    vc = VirtualConsoleManager(num_consoles=4)
    res = ACCESS_QUERY_FORM.render_to_vframe(vc, 1, {"index_id": 2, "min_key": "HALBWACHS", "max_key": "ZOE"})
    assert res["ok"] is True
    assert res["plane_mask"] == (PCP_CHAR | PCP_ATTR | PCP_EXT)
    assert res["cells_written"] > 50

    # Verify PCP_EXT preserves taint_tag and field_name on rendered cells
    ext_cells = vc.consoles[1].vframe_ext
    field_names_seen = {meta.get("field_name") for meta in ext_cells.values()}
    taint_tags_seen = {meta.get("taint_tag") for meta in ext_cells.values()}
    assert "min_key" in field_names_seen and "index_id" in field_names_seen
    assert "BTREE_INDEX" in taint_tags_seen and "BTREE_QUERY" in taint_tags_seen

    # Verify CSS is strictly theme-neutral (zero background-color, zero hex colors)
    assert "background-color" not in DISPLAY_MANAGER_CSS.lower()
    assert not re.search(r"#[0-9a-fA-F]{3,8}", DISPLAY_MANAGER_CSS)

    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        submitted: list[dict] = []
        w = build_gtk_form_widget(ACCESS_QUERY_FORM, {"index_id": 1, "min_key": "A", "max_key": "Z"}, on_submit=submitted.append)
        assert w is not None
        out = w.submit_form()
        assert out["ok"] is True
        assert out["normalized"]["index_id"] == 1
        assert len(submitted) == 1


# ---------------------------------------------------------------------------
# Pillar 11C: SID Symbolic & Pass-Point Debugger Tests
# ---------------------------------------------------------------------------


def test_pillar11c_abi_constants_and_c99_1000_ops_lockstep() -> None:
    assert DRI_SID_MAX_SYMBOLS == 64
    assert DRI_SID_MAX_PASSPOINTS == 16
    assert DRI_SID_TRACE_CAP == 64
    assert DRI_ERR_SID_SYM_NOT_FOUND == -31
    assert DRI_ERR_SID_PP_FULL == -32
    assert DRI_ERR_SID_EXPR_INVALID == -33

    res = verify_sid_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["total_steps"] > 0
    assert res["mrange_faults_blocked"] > 0
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_pillar11c_sid_expr_passpoints_mrange_and_gtk_view() -> None:
    dbg = SidSymbolicDebugger()
    assert dbg.add_symbol("BASE", 0x0400) == DRI_OK
    assert dbg.add_symbol("LOOP", 0x0080) == DRI_OK

    rc, val = dbg.eval_expr("BASE+0x20")
    assert rc == DRI_OK and val == 0x0420
    rc_bad, _ = dbg.eval_expr("BASE / 0")
    assert rc_bad == DRI_ERR_SID_EXPR_INVALID
    rc_miss, _ = dbg.eval_expr("NO_SUCH_LABEL + 4")
    assert rc_miss == DRI_ERR_SID_SYM_NOT_FOUND

    # Pass-point with predicate regs[0] > 5 and pass_count=2
    rc_pp, slot = dbg.set_passpoint(0x0080, pass_count=2, pred_op=DRI_SID_PRED_GT, pred_reg_idx=0, pred_val=5)
    assert rc_pp == DRI_OK
    dbg.regs[0] = 3
    reason, _ = dbg.step(DRI_RING_PL3, 0x0080)
    assert reason == DRI_SID_STOP_STEP_VAL and dbg.passpoints[slot].hits == 0

    dbg.regs[0] = 9
    r1, _ = dbg.step(DRI_RING_PL3, 0x0080)
    r2, hit_slot = dbg.step(DRI_RING_PL3, 0x0080)
    assert r1 == DRI_SID_STOP_STEP_VAL
    assert r2 == DRI_SID_STOP_PASSPOINT_VAL and hit_slot == slot

    # W^X & PL0/PL3 enforcement through Pillar 8 mrange_check()
    assert dbg.mem_fill(DRI_RING_PL3, 0x0010, 8, 0x90) == DRI_ERR_MRANGE_FAULT  # write to CODE
    assert dbg.mem_fill(DRI_RING_PL3, 0x0C00, 8, 0xFF) == DRI_ERR_MRANGE_FAULT  # PL3 write to PL0 SYS
    assert dbg.mem_fill(DRI_RING_PL0, 0x0C00, 16, 0xAB) == DRI_OK               # PL0 write to PL0 SYS
    assert dbg.mem_move(DRI_RING_PL0, 0x0C00, 0x0C10, 16) == DRI_OK
    rc_cmp, diff, eq = dbg.mem_compare(DRI_RING_PL0, 0x0C00, 0x0C10, 16)
    assert rc_cmp == DRI_OK and eq is True and diff == 16

    # Execution fault on DATA and Halbwachs veto
    r_fault, _ = dbg.step(DRI_RING_PL3, 0x0500)
    assert r_fault == DRI_SID_STOP_MRANGE_FAULT_VAL
    r_veto, _ = dbg.step(DRI_RING_PL3, 0x0080, halbwachs_veto=True)
    assert r_veto == DRI_SID_STOP_HALBWACHS_VETO_VAL

    # CSS theme-neutrality & GemSidDebugView interaction
    assert "background-color" not in SID_DEBUG_CSS.lower()
    assert not re.search(r"#[0-9a-fA-F]{3,8}", SID_DEBUG_CSS)

    view = GemSidDebugView(dbg)
    ev = view.eval_expression("BASE + 0x10")
    assert ev["ok"] is True and ev["value"] == 0x0410
    st = view.step_pc(0x0080)
    assert st["stop_reason"] == DRI_SID_STOP_STEP_VAL
    if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
        assert view.gtk_ready is True and view.widget is not None


def test_pillar11_zero_em_dash_hygiene_across_all_10_files() -> None:
    repo = pathlib.Path(__file__).resolve().parents[1]
    owned_files = [
        repo / "native/c99/dri_access_btree.h",
        repo / "native/c99/dri_access_btree.c",
        repo / "native/c99/test_dri_access_btree.c",
        repo / "native/c99/dri_sid_debug.h",
        repo / "native/c99/dri_sid_debug.c",
        repo / "native/c99/test_dri_sid_debug.c",
        repo / "src/caustic/dri_access_manager.py",
        repo / "src/caustic/dri_display_manager.py",
        repo / "src/caustic/dri_sid_debugger.py",
        repo / "tests/test_pillar11_systems_core.py",
    ]
    for p in owned_files:
        assert p.is_file(), f"Missing owned file: {p}"
        txt = p.read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {p}"
        # Zero heap check in C99 implementation files
        if p.suffix in (".c", ".h"):
            assert not re.search(r"\b(malloc|calloc|realloc|free)\s*\(", txt), f"Heap allocation found in {p}"
