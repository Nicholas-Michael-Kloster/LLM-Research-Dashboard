#include "dri_flexos_async.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    int try_blocking_wait;
    int chain_next;
    uint32_t pid;
    uint32_t wait_mask;
    int32_t last_wait_rc;
} asr_test_state_t;

static void _asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    asr_test_state_t *st = (asr_test_state_t *)user_data;
    if (!st) return;

    if (st->try_blocking_wait && entry->fn_id == 77u) {
        uint32_t ready = 0u;
        st->last_wait_rc = dri_ev_wait_mask(ctx, st->pid, st->wait_mask, &ready);
        assert(st->last_wait_rc == DRI_ERR_ASR_CANNOT_WAIT);
        return;
    }

    if (st->chain_next && entry->fn_id == 100u) {
        /* Stage 1 -> Stage 2 non-blocking continuation via NEXTASR */
        assert(dri_nextasr(ctx, 10u, 101u, entry->arg0 + 1u, 0u, 0u) == DRI_OK);
    } else if (st->chain_next && entry->fn_id == 101u) {
        /* Stage 2 -> Stage 3 terminal continuation */
        assert(dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u) == DRI_OK);
    }
}

static void test_asr_priority_fifo_and_nodisp(void) {
    dri_flexos_ctx_t ctx;
    dri_flexos_init(&ctx);

    /* Enqueue mixed priorities (lower numeric = higher urgency) */
    assert(dri_doasr(&ctx, 200u, 1u, 0u, 0u) == DRI_OK);
    assert(dri_doasr(&ctx, 50u,  2u, 0u, 0u) == DRI_OK);
    assert(dri_doasr(&ctx, 150u, 3u, 0u, 0u) == DRI_OK);
    assert(dri_doasr(&ctx, 50u,  4u, 0u, 0u) == DRI_OK); /* FIFO tie with fn=2 */
    assert(dri_asr_pending_count(&ctx) == 4u);

    /* NODISP defers drain */
    dri_nodisp(&ctx);
    dri_nodisp(&ctx);
    assert(dri_dispatch_drain_asrs(&ctx, NULL, NULL) == 0);
    assert(dri_asr_pending_count(&ctx) == 4u);
    assert(dri_okdisp(&ctx) == DRI_OK);
    assert(dri_dispatch_drain_asrs(&ctx, NULL, NULL) == 0); /* still nested */
    assert(dri_okdisp(&ctx) == DRI_OK);
    assert(dri_okdisp(&ctx) == DRI_ERR_INVALID); /* underflow blocked */

    assert(dri_dispatch_drain_asrs(&ctx, NULL, NULL) == 4);
    assert(dri_asr_pending_count(&ctx) == 0u);
    assert(ctx.exec_log_count == 4u);
    assert(ctx.exec_log_fn[0] == 2u);
    assert(ctx.exec_log_fn[1] == 4u);
    assert(ctx.exec_log_fn[2] == 3u);
    assert(ctx.exec_log_fn[3] == 1u);
}

static void test_nextasr_chain_and_missing_fault(void) {
    dri_flexos_ctx_t ctx;
    asr_test_state_t st;
    memset(&st, 0, sizeof(st));
    st.chain_next = 1;

    dri_flexos_init(&ctx);
    assert(dri_doasr_evb(&ctx, 10u, 100u, 1u, 0u, 0u) == DRI_OK);
    assert(dri_dispatch_drain_asrs(&ctx, _asr_cb, &st) == 3);
    assert(ctx.asrs_chained == 2u);
    assert(ctx.nextasr_faults == 0u);
    assert(ctx.exec_log_fn[0] == 100u);
    assert(ctx.exec_log_fn[1] == 101u);
    assert(ctx.exec_log_fn[2] == 102u);

    /* Missing NEXTASR on non-terminal EVB ASR triggers DRI_ERR_NEXTASR_REQUIRED */
    st.chain_next = 0;
    assert(dri_doasr_evb(&ctx, 10u, 200u, 0u, 0u, 0u) == DRI_OK);
    assert(dri_dispatch_drain_asrs(&ctx, _asr_cb, &st) == DRI_ERR_NEXTASR_REQUIRED);
    assert(ctx.nextasr_faults == 1u);
}

static void test_31bit_events_cancel_swi_and_asr_wait_rejection(void) {
    dri_flexos_ctx_t ctx;
    uint32_t m0 = 0u, m1 = 0u, m2 = 0u, ready = 0u, cancelled = 0u;
    int32_t ret = 0;
    uint8_t vecs[8];
    asr_test_state_t st;

    dri_flexos_init(&ctx);
    assert(dri_ev_alloc(&ctx, 1u, 0u, 11u, 1u, 25u, 501u, 0xA1u, &m0) == DRI_OK);
    assert(dri_ev_alloc(&ctx, 1u, 0u, 12u, 0u, 0u,  0u,   0xA2u, &m1) == DRI_OK);
    assert(dri_ev_alloc(&ctx, 1u, DRI_EV_NOCANCEL, 13u, 0u, 0u, 0u, 0xA3u, &m2) == DRI_OK);
    assert(m0 == (1u << 0));
    assert(m1 == (1u << 1));
    assert(m2 == (1u << 2));

    /* Blocking WAIT from inside ASR must fail with DRI_ERR_ASR_CANNOT_WAIT */
    memset(&st, 0, sizeof(st));
    st.try_blocking_wait = 1;
    st.pid = 1u;
    st.wait_mask = m0 | m1;
    assert(dri_doasr(&ctx, 5u, 77u, 0u, 0u) == DRI_OK);
    assert(dri_dispatch_drain_asrs(&ctx, _asr_cb, &st) == 1);
    assert(ctx.wait_in_asr_blocks == 1u);

    /* Preempt m1 (cancelable), attempt cancel on m2 (EV_NOCANCEL blocked) */
    assert(dri_ev_cancel_mask(&ctx, 1u, m2, &cancelled) == DRI_ERR_EVENT_NOCANCEL);
    assert(cancelled == 0u);
    assert(dri_ev_cancel_mask(&ctx, 1u, m1 | m2, &cancelled) == DRI_OK);
    assert(cancelled == m1);
    assert(dri_ev_status(&ctx, 1u, m1) == m1);

    /* Complete m0 -> fires SWI vec 11 AND auto-queues EVASR fn 501 */
    assert(dri_ev_complete(&ctx, 1u, m0, 42) == DRI_OK);
    assert(dri_asr_pending_count(&ctx) == 1u);
    assert(dri_dispatch_drain_asrs(&ctx, NULL, NULL) == 1);
    assert(ctx.exec_log_fn[ctx.exec_log_count - 1u] == 501u);

    /* Disable SWI temporarily -> drain returns 0; re-enable -> emits vec 11 */
    assert(dri_swi_set_enable(&ctx, 1u, 0u) == DRI_OK);
    assert(dri_swi_drain(&ctx, 1u, vecs, 8u) == 0u);
    assert(dri_swi_set_enable(&ctx, 1u, 1u) == DRI_OK);
    assert(dri_swi_drain(&ctx, 1u, vecs, 8u) == 1u);
    assert(vecs[0] == 11u);

    /* WAIT picks up m0 and cancelled m1; RETURN reaps both slots */
    assert(dri_ev_wait_mask(&ctx, 1u, m0 | m1 | m2, &ready) == DRI_OK);
    assert(ready == (m0 | m1));
    assert(dri_ev_return(&ctx, 1u, 0u, &ret) == DRI_OK && ret == 42);
    assert(dri_ev_return(&ctx, 1u, 1u, &ret) == DRI_OK && ret == DRI_ERR_EVENT_CANCELLED);
    assert(ctx.procs[1].p_evbits == m2);

    /* Fill all 31 slots to verify boundary & 32nd rejection */
    {
        uint32_t k, tmp;
        for (k = 0u; k < 30u; ++k) {
            assert(dri_ev_alloc(&ctx, 1u, 0u, 0u, 0u, 0u, 0u, k, &tmp) == DRI_OK);
        }
        assert(ctx.procs[1].p_evbits == DRI_FLEXOS_EVENT_MASK31);
        assert(dri_ev_alloc(&ctx, 1u, 0u, 0u, 0u, 0u, 0u, 99u, &tmp) == DRI_ERR_FULL);
    }
}

static void test_two_ring_wx_and_mrange(void) {
    dri_flexos_ctx_t ctx;
    uint32_t seg_code = 0u, seg_data = 0u, seg_sys = 0u;

    dri_flexos_init(&ctx);

    /* W^X must reject simultaneous WRITE + EXEC */
    assert(dri_seg_register(&ctx, DRI_SEG_CODE_VAL, DRI_RING_PL3_VAL,
                            DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                            0x10000u, 0x4000u, 1u, &seg_code) == DRI_ERR_WX_VIOLATION);
    /* DATA cannot be executable */
    assert(dri_seg_register(&ctx, DRI_SEG_DATA_VAL, DRI_RING_PL3_VAL,
                            DRI_SEG_READ | DRI_SEG_EXEC,
                            0x20000u, 0x4000u, 2u, &seg_data) == DRI_ERR_WX_VIOLATION);

    /* Register valid PL3 CODE (R-X, MLOCK on Double-Corner square 1), PL3 DATA (RW-), PL0 SYS (RW-) */
    assert(dri_seg_register(&ctx, DRI_SEG_CODE_VAL, DRI_RING_PL3_VAL,
                            DRI_SEG_READ | DRI_SEG_EXEC | DRI_SEG_MLOCK,
                            0x10000u, 0x4000u, 1u, &seg_code) == DRI_OK);
    assert(dri_seg_register(&ctx, DRI_SEG_DATA_VAL, DRI_RING_PL3_VAL,
                            DRI_SEG_READ | DRI_SEG_WRITE,
                            0x20000u, 0x4000u, 6u, &seg_data) == DRI_OK);
    assert(dri_seg_register(&ctx, DRI_SEG_DATA_VAL, DRI_RING_PL0_VAL,
                            DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_MLOCK,
                            0x80000u, 0x8000u, 5u, &seg_sys) == DRI_OK);

    /* PL3 reads/executes CODE -> RD_ONLY; PL3 write to CODE -> E_ERR */
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x10000u, 0x100u, 0u, 1u) == DRI_MRANGE_RD_ONLY);
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x10000u, 0x100u, 1u, 0u) == (uint32_t)DRI_MRANGE_E_ERR);

    /* PL3 reads/writes DATA -> 0; PL3 exec DATA -> E_ERR */
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x20000u, 0x1000u, 1u, 0u) == 0u);
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x20000u, 0x1000u, 0u, 1u) == (uint32_t)DRI_MRANGE_E_ERR);

    /* PL3 touching PL0 SYS segment -> E_ERR; PL0 touching SYS -> SYS_SPC */
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x80000u, 0x100u, 0u, 0u) == (uint32_t)DRI_MRANGE_E_ERR);
    assert(dri_mrange_check(&ctx, DRI_RING_PL0_VAL, 0x80000u, 0x100u, 1u, 0u) == DRI_MRANGE_SYS_SPC);

    /* Out-of-bounds span -> E_ERR */
    assert(dri_mrange_check(&ctx, DRI_RING_PL3_VAL, 0x23FF0u, 0x20u, 0u, 0u) == (uint32_t)DRI_MRANGE_E_ERR);
}

int main(void) {
    test_asr_priority_fifo_and_nodisp();
    test_nextasr_chain_and_missing_fault();
    test_31bit_events_cancel_swi_and_asr_wait_rejection();
    test_two_ring_wx_and_mrange();
    printf("test_dri_flexos_async: ALL PILLAR-8 FLEXOS ZERO-HEAP C99 CHECKS PASSED (hw_crc32c=%d, abi=%s)\n",
           dri_crc32c_has_hw_accel(), DRI_ABI_VERSION_STR);
    return 0;
}
