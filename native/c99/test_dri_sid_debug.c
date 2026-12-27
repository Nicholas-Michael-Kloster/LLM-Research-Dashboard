#include "dri_sid_debug.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_symbols_and_expr_parser(void) {
    dri_sid_ctx_t ctx;
    uint64_t val = 0u;

    dri_sid_init(&ctx);
    assert(dri_sid_add_symbol(&ctx, "BASE", 0x0400u) == DRI_OK);
    assert(dri_sid_add_symbol(&ctx, "ENTRY", 0x0100u) == DRI_OK);
    assert(dri_sid_add_symbol(&ctx, "MASK", 0x00FFu) == DRI_OK);

    assert(dri_sid_resolve_symbol(&ctx, "BASE", &val) == DRI_OK && val == 0x0400u);
    assert(dri_sid_resolve_symbol(&ctx, "MISSING", &val) == DRI_ERR_SID_SYM_NOT_FOUND);

    assert(dri_sid_eval_expr(&ctx, "BASE+0x20", &val) == DRI_OK && val == 0x0420u);
    assert(dri_sid_eval_expr(&ctx, "(ENTRY + 16) * 2 - 4", &val) == DRI_OK && val == 540u);
    assert(dri_sid_eval_expr(&ctx, "0x1234 & MASK | 0x0400 ^ 0x0001", &val) == DRI_OK &&
           val == ((0x1234u & 0x00FFu) | (0x0400u ^ 0x0001u)));
    assert(dri_sid_eval_expr(&ctx, "100 / 4 + 5 * 3", &val) == DRI_OK && val == 40u);

    ctx.regs[2] = 0x50u;
    assert(dri_sid_eval_expr(&ctx, "BASE + $r2", &val) == DRI_OK && val == 0x0450u);

    /* Error handling: div-by-zero, unknown symbol, malformed syntax */
    assert(dri_sid_eval_expr(&ctx, "BASE / 0", &val) == DRI_ERR_SID_EXPR_INVALID);
    assert(dri_sid_eval_expr(&ctx, "UNKNOWN + 1", &val) == DRI_ERR_SID_SYM_NOT_FOUND);
    assert(dri_sid_eval_expr(&ctx, "(BASE + 1", &val) == DRI_ERR_SID_EXPR_INVALID);
    assert(dri_sid_eval_expr(&ctx, "", &val) == DRI_ERR_SID_EXPR_INVALID);
    assert(dri_sid_eval_expr(&ctx, "0x", &val) == DRI_ERR_SID_EXPR_INVALID);
}

static void test_passpoints_predicates_and_trace_ring(void) {
    dri_sid_ctx_t ctx;
    uint32_t slot_bp = 0u, slot_pp = 0u;
    int32_t hit = -1;
    uint32_t i;

    dri_sid_init(&ctx);
    /* Immediate breakpoint at 0x0040 (pass_count=1) */
    assert(dri_sid_set_passpoint(&ctx, 0x0040u, 1u, DRI_SID_PRED_NONE, 0u, 0u, &slot_bp) == DRI_OK);
    /* Conditional pass-point at 0x0080: fires on 3rd pass when regs[1] == 42 */
    assert(dri_sid_set_passpoint(&ctx, 0x0080u, 3u, DRI_SID_PRED_EQ, 1u, 42u, &slot_pp) == DRI_OK);

    /* Hit immediate breakpoint */
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0040u, 0u, &hit) == DRI_SID_STOP_BREAKPOINT_VAL);
    assert(hit == (int32_t)slot_bp);
    assert(ctx.passpoints[slot_bp].hits == 1u);

    /* Predicate false (regs[1] == 7 != 42): does not decrement pass countdown */
    ctx.regs[1] = 7u;
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0080u, 0u, &hit) == DRI_SID_STOP_STEP_VAL);
    assert(ctx.passpoints[slot_pp].pass_count_remaining == 3u);
    assert(ctx.passpoints[slot_pp].hits == 0u);

    /* Predicate true (regs[1] == 42): pass 1 (3->2), pass 2 (2->1), pass 3 -> PASSPOINT! */
    ctx.regs[1] = 42u;
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0080u, 0u, &hit) == DRI_SID_STOP_STEP_VAL);
    assert(ctx.passpoints[slot_pp].pass_count_remaining == 2u);
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0080u, 0u, &hit) == DRI_SID_STOP_STEP_VAL);
    assert(ctx.passpoints[slot_pp].pass_count_remaining == 1u);
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0080u, 0u, &hit) == DRI_SID_STOP_PASSPOINT_VAL);
    assert(hit == (int32_t)slot_pp);
    assert(ctx.passpoints[slot_pp].hits == 3u);
    assert(ctx.passpoints[slot_pp].pass_count_remaining == 3u); /* auto-rearmed */

    /* Stepping into DATA segment triggers W^X mrange fault */
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0500u, 0u, &hit) == DRI_SID_STOP_MRANGE_FAULT_VAL);
    /* Halbwachs veto overrides stepping cleanly */
    assert(dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0040u, 1u, &hit) == DRI_SID_STOP_HALBWACHS_VETO_VAL);

    /* Clear pass-point and fill all 16 slots to confirm DRI_ERR_SID_PP_FULL */
    assert(dri_sid_clear_passpoint(&ctx, slot_bp) == DRI_OK);
    assert(dri_sid_clear_passpoint(&ctx, slot_pp) == DRI_OK);
    for (i = 0u; i < DRI_SID_MAX_PASSPOINTS; ++i) {
        uint32_t sl = 0u;
        assert(dri_sid_set_passpoint(&ctx, 0x0010u + i, 1u, DRI_SID_PRED_NONE, 0u, 0u, &sl) == DRI_OK);
    }
    assert(dri_sid_set_passpoint(&ctx, 0x0200u, 1u, DRI_SID_PRED_NONE, 0u, 0u, &slot_bp) == DRI_ERR_SID_PP_FULL);

    /* Wrap trace ring past 64 entries */
    for (i = 0u; i < 80u; ++i) {
        (void)dri_sid_step(&ctx, DRI_RING_PL3_VAL, 0x0000u + (i % 16u), 0u, NULL);
    }
    assert(ctx.trace_count == DRI_SID_TRACE_CAP);
    assert(ctx.total_steps >= 87u);
}

static void test_mrange_screened_memory_ops(void) {
    dri_sid_ctx_t ctx;
    uint64_t diff = 0u;
    uint8_t eq = 0u;
    uint8_t buf[16];

    dri_sid_init(&ctx);

    /* PL3 fill inside DATA (0x0400..0x0BFF) succeeds */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL3_VAL, 0x0400u, 64u, 0x5Au) == DRI_OK);
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL3_VAL, 0x0440u, 64u, 0x5Au) == DRI_OK);
    assert(dri_sid_mem_compare(&ctx, DRI_RING_PL3_VAL, 0x0400u, 0x0440u, 64u, &diff, &eq) == DRI_OK);
    assert(eq == 1u && diff == 64u);

    /* Mutate 1 byte and check compare finds exact offset */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL3_VAL, 0x0447u, 1u, 0xA5u) == DRI_OK);
    assert(dri_sid_mem_compare(&ctx, DRI_RING_PL3_VAL, 0x0400u, 0x0440u, 64u, &diff, &eq) == DRI_OK);
    assert(eq == 0u && diff == 7u);

    /* Overlapping move inside PL3 DATA preserves exact byte pattern */
    assert(dri_sid_mem_move(&ctx, DRI_RING_PL3_VAL, 0x0440u, 0x0444u, 16u) == DRI_OK);
    assert(dri_sid_mem_read(&ctx, DRI_RING_PL3_VAL, 0x0444u, buf, 16u) == DRI_OK);
    assert(buf[7] == 0xA5u && buf[0] == 0x5Au);

    /* W^X enforcement: PL3 cannot write/fill/move into CODE (0x0000..0x03FF) */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL3_VAL, 0x0010u, 8u, 0x90u) == DRI_ERR_MRANGE_FAULT);
    assert(dri_sid_mem_move(&ctx, DRI_RING_PL3_VAL, 0x0400u, 0x0010u, 8u) == DRI_ERR_MRANGE_FAULT);

    /* PL0/PL3 isolation: PL3 blocked from reading or writing PL0 SYS (0x0C00..0x0FFF) */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL3_VAL, 0x0C00u, 16u, 0xFFu) == DRI_ERR_MRANGE_FAULT);
    assert(dri_sid_mem_compare(&ctx, DRI_RING_PL3_VAL, 0x0400u, 0x0C00u, 16u, &diff, &eq) == DRI_ERR_MRANGE_FAULT);

    /* PL0 authorized to fill and move inside PL0 SYS segment */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL0_VAL, 0x0C00u, 32u, 0xCCu) == DRI_OK);
    assert(dri_sid_mem_move(&ctx, DRI_RING_PL0_VAL, 0x0C00u, 0x0C20u, 32u) == DRI_OK);
    assert(dri_sid_mem_compare(&ctx, DRI_RING_PL0_VAL, 0x0C00u, 0x0C20u, 32u, &diff, &eq) == DRI_OK);
    assert(eq == 1u && diff == 32u);

    /* Out-of-bounds span rejected */
    assert(dri_sid_mem_fill(&ctx, DRI_RING_PL0_VAL, 0x0FF0u, 32u, 0x11u) == DRI_ERR_MRANGE_FAULT);
}

int main(void) {
    test_symbols_and_expr_parser();
    test_passpoints_predicates_and_trace_ring();
    test_mrange_screened_memory_ops();
    printf("test_dri_sid_debug: ALL PILLAR-11C SID DEBUGGER ZERO-HEAP C99 CHECKS PASSED (abi=%s)\n",
           DRI_ABI_VERSION_STR);
    return 0;
}
