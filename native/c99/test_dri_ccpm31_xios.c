#include "dri_ccpm31_xios.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_pillar_c1_window_sem_gsx_and_esc_firewall(void) {
    dri_ccpm31_ctx_t ctx;
    dri_ccpm31_init(&ctx, 60u, 4u, 4u);

    /* Constitutional invariants compiled in */
    assert(DRI_ADVISORY_ONLY == 1);
    assert(DRI_CLINICAL_ACTION_AUTHORIZED == 0);
    assert(DRI_CURE_CLAIM == 0);
    assert(DRI_WET_LAB_REQUIRED == 1);
    assert(DRI_SENTIENCE_CLAIMED == 0);
    assert(DRI_CLONE_CLAIMED == 0);
    assert(DRI_L5_AGI_QUALIFIED == 0);

    /* VC0 starts on top */
    assert(dri_xios_top_vc(&ctx) == 0u);

    /* Method-3 vs_mxsemaphore blocks concurrent resize while held */
    assert(dri_xios_wm_lock_sem(&ctx, 0u, 7) == DRI_OK);
    assert(dri_xios_wm_lock_sem(&ctx, 0u, 9) == DRI_ERR_WIN_SEM_BUSY);
    assert(dri_xios_io_new_window(&ctx, 0u, 2u, 4u, 15u, 60u) == DRI_ERR_WIN_SEM_BUSY);
    assert(dri_xios_wm_unlock_sem(&ctx, 0u, 9) == DRI_ERR_UNOWNED_MX);
    assert(dri_xios_wm_unlock_sem(&ctx, 0u, 7) == DRI_OK);

    /* Resize, full toggle, and restore preserve old corners */
    assert(dri_xios_io_new_window(&ctx, 0u, 2u, 4u, 15u, 60u) == DRI_OK);
    assert(ctx.wm.vcs[0].is_full == 0u);
    assert(dri_xios_io_full(&ctx, 0u) == DRI_OK);
    assert(ctx.wm.vcs[0].is_full == 1u);
    assert(dri_xios_io_full(&ctx, 0u) == DRI_OK);
    assert(ctx.wm.vcs[0].top == 2u && ctx.wm.vcs[0].right == 60u);

    /* GSX IO_SCREEN: background request blocks until promoted to foreground */
    assert(dri_xios_io_screen(&ctx, 1u, 1u) == 1);
    assert(ctx.wm.vcs[1].gfx_wait_fg == 1u);
    assert(dri_xios_io_switch(&ctx, 1u) == DRI_OK);
    assert(dri_xios_top_vc(&ctx) == 1u);
    assert(ctx.wm.vcs[1].gfx_mode == 1u);
    assert(ctx.wm.vcs[1].gfx_wait_fg == 0u);

    /* While foreground VC1 is in graphics mode, switch is blocked and statline is suppressed */
    assert(dri_xios_io_switch(&ctx, 0u) == DRI_ERR_GFX_SWITCH_LOCKED);
    {
        const uint8_t msg[8] = {'C', 'C', 'P', 'M', '3', '1', ' ', ' '};
        assert(dri_xios_io_nstatline(&ctx, msg, NULL, 8u) == DRI_OK);
        assert(ctx.wm.statline_suppressed_gfx == 1u);
        assert(ctx.wm.statline_updates == 0u);
    }
    assert(dri_xios_io_screen(&ctx, 1u, 0u) == DRI_OK);
    assert(dri_xios_io_switch(&ctx, 0u) == DRI_OK);

    /* 10-byte ESC ! firewall: allows documented code 24 (io_display), blocks IO_WRITE (11) & INT13 (36) */
    {
        const uint8_t good_disp[10] = {0x1Bu, '!', 24u, 0u, 0u, 0u, 1u, 0u, 0u, 0u};
        const uint8_t bad_disk[10]  = {0x1Bu, '!', 11u, 0u, 0u, 0u, 0u, 0u, 0u, 0u};
        const uint8_t bad_int13[10] = {0x1Bu, '!', 36u, 0u, 0u, 0u, 0u, 0u, 0u, 0u};
        assert(dri_xios_exec_escape(&ctx, good_disp) == DRI_OK);
        assert(ctx.wm.vcs[0].display_mode == 1u);
        assert(dri_xios_exec_escape(&ctx, bad_disk) == DRI_ERR_XIOS_ESC_DENIED);
        assert(dri_xios_exec_escape(&ctx, bad_int13) == DRI_ERR_XIOS_ESC_DENIED);
        assert(ctx.wm.esc_allowed_count == 1u);
        assert(ctx.wm.esc_denied_count == 2u);
    }
}

static void test_pillar_c1_queue_driven_serial(void) {
    dri_ccpm31_ctx_t ctx;
    uint8_t msg17[DRI_SER_MSG_BYTES];
    dri_ser_msg_t rx;
    uint32_t i;

    dri_ccpm31_init(&ctx, 60u, 4u, 4u);
    assert(ctx.serial[0].io_base == 0x03F8u);
    assert(ctx.serial[1].io_base == 0x02F8u);
    assert(ctx.serial[0].rx_proto == 0x00u);
    assert(ctx.serial[0].tx_proto == 0x05u);

    /* MXSer0 required before queue access */
    memset(msg17, 0, sizeof(msg17));
    msg17[0] = 0xFEu;
    msg17[1] = 0x07u; /* DTR/DSR + RTS/CTS + XON/XOFF */
    assert(dri_ser_write_out_msg(&ctx, 0u, 1, msg17) == DRI_ERR_SER_MX_UNOWNED);
    assert(dri_ser_acquire_mx(&ctx, 0u, 1) == DRI_OK);
    assert(dri_ser_acquire_mx(&ctx, 0u, 2) == DRI_ERR_SER_MX_UNOWNED);
    assert(dri_ser_write_out_msg(&ctx, 0u, 1, msg17) == DRI_OK);
    assert(ctx.serial[0].rx_proto == 0x07u);

    /* Invalid protocol > 0x07 rejected */
    msg17[0] = 0xFFu;
    msg17[1] = 0x08u;
    assert(dri_ser_write_out_msg(&ctx, 0u, 1, msg17) == DRI_ERR_SER_PROTO_INVALID);

    /* Fill circular buffer past high watermark (48B) -> DTR=0, RTS=0, XOFF emitted */
    for (i = 0u; i < 48u; ++i) {
        assert(dri_ser_isr_rx_byte(&ctx, 0u, (uint8_t)('A' + (i % 26u))) == DRI_OK);
    }
    assert(ctx.serial[0].dtr_out == 0u);
    assert(ctx.serial[0].rts_out == 0u);
    assert(ctx.serial[0].xoff_sent == 1u);
    assert(ctx.serial[0].xoff_emitted == 1u);

    /* Drain 3 x 16B = 48B via Serial Input RSP -> ring empty reasserts DTR/RTS and emits XON */
    assert(dri_ser_input_rsp_step(&ctx, 0u) == 16);
    assert(dri_ser_input_rsp_step(&ctx, 0u) == 16);
    assert(dri_ser_input_rsp_step(&ctx, 0u) == 16);
    assert(ctx.serial[0].dtr_out == 1u);
    assert(ctx.serial[0].rts_out == 1u);
    assert(ctx.serial[0].xoff_sent == 0u);
    assert(ctx.serial[0].xon_emitted == 1u);
    assert(dri_ser_read_in_msg(&ctx, 0u, 1, &rx) == DRI_OK);
    assert(rx.count == 16u && rx.data[0] == 'A');

    /* TX stalls on peer XOFF with zero data loss, resumes when XON clears */
    memset(msg17, 0, sizeof(msg17));
    msg17[0] = 4u;
    memcpy(&msg17[1], "ZOE!", 4u);
    assert(dri_ser_write_out_msg(&ctx, 0u, 1, msg17) == DRI_OK);
    assert(dri_ser_set_modem_lines(&ctx, 0u, 1u, 1u, 1u) == DRI_OK);
    assert(dri_ser_output_rsp_step(&ctx, 0u) == 0);
    assert(ctx.serial[0].tx_stalls == 1u);
    assert(dri_ser_set_modem_lines(&ctx, 0u, 1u, 1u, 0u) == DRI_OK);
    assert(dri_ser_output_rsp_step(&ctx, 0u) == 4);
    assert(ctx.serial[0].tx_bytes_sent == 4u);
}

static void test_pillar_c2_8087_shared_code_and_tick(void) {
    dri_ccpm31_ctx_t ctx;
    int32_t abort_pid = -1;
    uint32_t slot0 = 0u, slot1 = 0u;
    uint8_t f1 = 0u, f2 = 0u, pc = 0u;
    uint32_t t;

    dri_ccpm31_init(&ctx, 60u, 4u, 4u);
    assert(dri_ndp_assign_owner(&ctx, 12) == DRI_OK);

    /* Step-7 guard: STI before FLDENV rejected */
    assert(dri_ndp_handle_exception(&ctx, 0x0001u, 1u, 0u, &abort_pid) == DRI_ERR_NDP_ORDER_FAULT);
    assert(ctx.ndp.order_faults == 1u);

    /* Contrast 1984 in_8087 bug vs fixed predicate on combined IE(0x01) | PE(0x20) = 0x0021 */
    assert(dri_ndp_handle_exception(&ctx, 0x0021u, 0u, 1u, &abort_pid) == DRI_OK);
    assert(ctx.ndp.legacy_bug_swallows == 1u);
    assert(abort_pid == -1);

    /* Fixed default mode aborts OWNER_8087 (PID 12) despite sticky PE bit */
    assert(dri_ndp_handle_exception(&ctx, 0x0021u, 0u, 0u, &abort_pid) == DRI_ERR_NDP_SEVERE_ABORT);
    assert(abort_pid == 12);
    assert(ctx.ndp.owner_pid == -1);
    assert(ctx.ndp.severe_aborts == 1u);

    /* Shared-Code LRU & 8080 model guard */
    assert(dri_shared_code_load(&ctx, 0x100u, 0u, 64u, DRI_CMD_GTYPE_SHARED_CODE, 0u, 0u, &slot0) ==
           DRI_ERR_SHARE_8080_FORBIDDEN);
    assert(dri_shared_code_load(&ctx, 0x100u, 0u, 64u, DRI_CMD_GTYPE_SHARED_CODE, 1u, 0u, &slot0) ==
           DRI_OK);
    assert(dri_shared_code_load(&ctx, 0x100u, 0u, 64u, DRI_CMD_GTYPE_SHARED_CODE, 1u, 0u, &slot1) ==
           DRI_OK);
    assert(slot0 == slot1 && ctx.shared_hits == 1u);
    assert(dri_shared_code_release(&ctx, slot0) == DRI_OK);
    assert(dri_shared_code_release(&ctx, slot0) == DRI_OK);
    /* Still cached with refcount=0 until drive reset */
    assert(ctx.shared_code[slot0].active == 1u);
    assert(dri_shared_code_purge_drive(&ctx, 0u) == 1u);
    assert(ctx.shared_code[slot0].active == 0u);

    /* 8087 required flag (bit 5) rejected when 8087 absent */
    dri_ndp_set_present(&ctx, 0u);
    assert(dri_shared_code_load(&ctx, 0x200u, 0u, 32u, DRI_CMD_GTYPE_CODE, 1u,
                                DRI_CMD_FLAG_8087_REQ, &slot0) == DRI_ERR_NDP_ABSENT);

    /* DEV_POLL / IO_POLL & 60 Hz TICK / CLOCK.RSP rotation across 4 physical consoles */
    assert(dri_poll_register(&ctx, 5, 3u) == DRI_OK);
    assert(dri_poll_register(&ctx, 6, 7u) == DRI_OK);
    {
        int32_t woken[4] = {-1, -1, -1, -1};
        assert(dri_poll_step(&ctx, (1u << 3u), woken, 4u) == 1u);
        assert(woken[0] == 5);
    }
    for (t = 0u; t < 240u; ++t) {
        dri_tick_step(&ctx, 1u, &f1, &f2, &pc);
        assert(f1 == 1u);
        if ((t + 1u) % 60u == 0u) {
            assert(f2 == 1u);
            assert(pc == (uint8_t)(((t + 1u) / 60u - 1u) % 4u));
        }
    }
    assert(ctx.tick_flag1_sets == 240u && ctx.sec_flag2_sets == 4u);
}

static void test_pillar_c3_bcb_and_door_media(void) {
    dri_ccpm31_ctx_t ctx;
    uint32_t slot = 0u, s2 = 0u;
    uint32_t i;

    dri_ccpm31_init(&ctx, 60u, 1u, 2u); /* mbcbp = 2 */
    dri_drive_set_csv(&ctx, 0u, 0xCAFEBABEu);

    /* DIRBCB forbids deferred dirty writes */
    assert(dri_bcb_access(&ctx, 1u, 0u, 0u, 1, 1u, 0u, 0x1111u, &slot) == DRI_ERR_BCB_DIRTY_DIR);
    assert(dri_bcb_access(&ctx, 1u, 0u, 0u, 1, 0u, 0u, 0x1111u, &slot) == DRI_OK);

    /* DATBCB sequential scan reuses same slot without evicting cache */
    assert(dri_bcb_access(&ctx, 0u, 0u, 10u, 1, 1u, 1u, 0x2222u, &slot) == DRI_OK);
    assert(dri_bcb_access(&ctx, 0u, 0u, 11u, 1, 1u, 1u, 0x2223u, &s2) == DRI_OK);
    assert(s2 == slot && ctx.datbcb_seq_reuses == 1u);

    /* MBCBP quota enforces per-process LRU eviction at >2 buffers */
    for (i = 0u; i < 4u; ++i) {
        assert(dri_bcb_access(&ctx, 0u, 0u, 100u + i * 10u, 2, 0u, 0u, i, &slot) == DRI_OK);
    }
    assert(ctx.datbcb_evictions >= 2u);

    /* XIOS.DOOR + DPH.MF blocks disk access until verified; mismatched CSV trips RO */
    assert(dri_door_open_irq(&ctx, 0u) == DRI_OK);
    assert(dri_bcb_access(&ctx, 0u, 0u, 200u, 1, 0u, 0u, 0u, &slot) == DRI_ERR_MEDIA_CHANGED);
    assert(dri_door_verify_media(&ctx, 0u, 0xDEADBEEFu) == DRI_ERR_MEDIA_CHANGED);
    assert(ctx.drive_ro[0] == 1u && ctx.media_changes_detected == 1u);
    assert(ctx.dir_bcbs[0].drv == 0xFFu); /* DIRBCBs purged on door check */
}

int main(void) {
    test_pillar_c1_window_sem_gsx_and_esc_firewall();
    test_pillar_c1_queue_driven_serial();
    test_pillar_c2_8087_shared_code_and_tick();
    test_pillar_c3_bcb_and_door_media();
    printf("test_dri_ccpm31_xios: ALL TESTS PASSED\n");
    return 0;
}
