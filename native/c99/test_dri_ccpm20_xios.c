#include "dri_ccpm20_xios.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint32_t fail_first_n;
    uint32_t calls;
    uint32_t bounce_seen;
} fake_fdc_t;

static int32_t fake_fdc_io(
    const dri_xios20_dma_chunk_t *chunk,
    uint8_t is_write,
    uint32_t attempt,
    uint32_t recal_idx,
    void *user_data
) {
    (void)is_write;
    (void)attempt;
    (void)recal_idx;
    fake_fdc_t *f = (fake_fdc_t *)user_data;
    f->calls++;
    if (chunk->uses_bounce) {
        f->bounce_seen++;
    }
    if (f->calls <= f->fail_first_n) {
        return DRI_ERR_DISK_RETRY_EXHAUSTED;
    }
    return DRI_OK;
}

static void put_le16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8u) & 0xFFu);
}

static void test_dispatch_and_isr_contract(void) {
    dri_xios20_ctx_t ctx;
    dri_xios20_init(&ctx, 256u, 2u);
    assert(dri_xios20_check_canaries(&ctx) == DRI_OK);

    /* All 14 legal XIOS functions dispatch; function 14+ rejected */
    for (uint8_t f = 0u; f < DRI_XIOS20_FUNC_COUNT; ++f) {
        if (f == DRI_XIOS20_IO_CONIN_VAL) {
            assert(dri_xios20_dispatch(&ctx, f, 0u, 0u) == DRI_ERR_RING_EMPTY);
        } else {
            assert(dri_xios20_dispatch(&ctx, f, 0u, 0u) >= 0);
        }
    }
    assert(dri_xios20_dispatch(&ctx, 14u, 0u, 0u) == DRI_ERR_XIOS_ILL_FUNC);
    assert(dri_xios20_dispatch(&ctx, 255u, 0u, 0u) == DRI_ERR_XIOS_ILL_FUNC);

    /* Nested ISR discipline: outer TICK, nested KEYBOARD -> IRET, outer TICK -> DISPATCHER */
    uint8_t act_inner = 0u;
    uint8_t act_outer = 0u;
    assert(dri_xios20_isr_enter(&ctx, DRI_XIOS20_ISR_TICK_VAL) == DRI_OK);
    assert(ctx.int_cnt == 1u && ctx.t_cnt == 1u);

    /* Illegal non-DEV_SETFLAG OS call inside ISR is blocked */
    assert(dri_xios20_isr_os_call(&ctx, 141u, 0u) == DRI_ERR_ISR_ILLEGAL_OS_CALL);
    assert(ctx.illegal_isr_calls == 1u);
    /* Legal DEV_SETFLAG inside ISR succeeds */
    assert(dri_xios20_isr_os_call(&ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_TICK) == DRI_OK);

    /* Nested keyboard IRQ exits with IRET because int_cnt > 0 */
    ctx.kb_wait = 1u;
    assert(dri_xios20_i_keyboard(&ctx, 0x1Eu, &act_inner) == DRI_OK);
    assert(act_inner == DRI_XIOS20_ISR_EXIT_IRET);
    assert(ctx.kb_wait == 0u);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_KEY] == 1u);

    /* Second keyboard IRQ while kb_wait == 0 does NOT set key_flag again */
    assert(dri_xios20_i_keyboard(&ctx, 0x30u, &act_inner) == DRI_OK);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_KEY] == 1u);
    assert(ctx.kb_cnt == 2u);

    /* Outermost ISR exits via JMPF dispatcher */
    assert(dri_xios20_isr_exit(&ctx, DRI_XIOS20_ISR_TICK_VAL, &act_outer) == DRI_OK);
    assert(act_outer == DRI_XIOS20_ISR_EXIT_DISPATCHER);
    assert(ctx.int_cnt == 0u && ctx.t_cnt == 0u);

    /* Read FIFO scancodes back */
    uint8_t sc = 0u;
    assert(dri_xios20_io_conin(&ctx, &sc) == DRI_OK && sc == 0x1Eu);
    assert(dri_xios20_io_conin(&ctx, &sc) == DRI_OK && sc == 0x30u);

    /* Background bell suppression vs foreground bell cycle */
    assert(dri_xios20_emit_bell(&ctx, 1u, 5u) == DRI_OK);
    assert(ctx.bg_bells_dropped == 1u && ctx.bell_ticks == 0u);
    assert(dri_xios20_emit_bell(&ctx, 0u, 2u) == DRI_OK);
    assert(ctx.bell_ticks == 2u);
    uint8_t tick_act = 0u;
    assert(dri_xios20_i_tick(&ctx, &tick_act) == DRI_OK);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_BELL] == 0u);
    assert(dri_xios20_i_tick(&ctx, &tick_act) == DRI_OK);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_BELL] == 1u);

    /* Gated tick_flag: 58 more ticks complete 60 Hz second without tick_flag */
    uint32_t prev_tick_flags = ctx.flag_sets[DRI_XIOS20_FLAG_TICK];
    for (int i = 0; i < 58; ++i) {
        assert(dri_xios20_i_tick(&ctx, &tick_act) == DRI_OK);
    }
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_SEC] == 1u);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_TICK] == prev_tick_flags);

    /* Enable tick_enabled -> tick_flag fires */
    ctx.tick_enabled = 1u;
    assert(dri_xios20_i_tick(&ctx, &tick_act) == DRI_OK);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_TICK] == prev_tick_flags + 1u);

    /* Unexpected IRQ & Disk IRQ */
    assert(dri_xios20_i_disk(&ctx, &tick_act) == DRI_OK);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_FDC] == 1u);
    assert(dri_xios20_i_unexpected(&ctx, &tick_act) == DRI_OK);
    assert(ctx.unexpected_irqs == 1u);

    /* Canary tamper detection */
    ctx.stack_kbd[0] = 0xDEADu;
    assert(dri_xios20_check_canaries(&ctx) == DRI_ERR_ISR_STACK_CANARY);
    assert(dri_xios20_isr_enter(&ctx, DRI_XIOS20_ISR_KEYBOARD_VAL) == DRI_ERR_ISR_STACK_CANARY);
}

static void test_dma_64k_bounce_and_recovery(void) {
    dri_xios20_dma_plan_t plan;

    /* Case 1: Fully inside 64 KiB page (0x1000:0x0000, 8 sectors = 4096 B) */
    assert(dri_xios20_plan_dma_transfer(0x1000u, 0x0000u, 8u, 512u, &plan) == DRI_OK);
    assert(plan.crossed_64k == 0u && plan.chunk_count == 1u);
    assert(plan.chunks[0].uses_bounce == 0u && plan.chunks[0].sector_count == 8u);

    /* Case 2: Mid-sector straddle across 0x10000: phys=0x0FD00 (768 B left -> 1 direct, 1 bounce, 6 direct) */
    assert(dri_xios20_plan_dma_transfer(0x0FD0u, 0x0000u, 8u, 512u, &plan) == DRI_OK);
    assert(plan.crossed_64k == 1u && plan.chunk_count == 3u);
    assert(plan.chunks[0].phase == DRI_DMA_PHASE_DIRECT_PRE_VAL && plan.chunks[0].sector_count == 1u);
    assert(plan.chunks[1].phase == DRI_DMA_PHASE_BOUNCE_SPAN_VAL && plan.chunks[1].uses_bounce == 1u && plan.chunks[1].sector_count == 1u);
    assert(plan.chunks[2].phase == DRI_DMA_PHASE_DIRECT_POST_VAL && plan.chunks[2].sector_count == 6u);
    assert((plan.chunks[0].phys_addr20 & 0xFFFFu) + plan.chunks[0].byte_len <= 65536u);
    assert((plan.chunks[2].phys_addr20 & 0xFFFFu) + plan.chunks[2].byte_len <= 65536u);

    /* Case 3: Exact page boundary split: phys=0x0FC00 (1024 B left -> 2 direct pre, 0 bounce, 6 direct post) */
    assert(dri_xios20_plan_dma_transfer(0x0FC0u, 0x0000u, 8u, 512u, &plan) == DRI_OK);
    assert(plan.crossed_64k == 1u && plan.chunk_count == 2u);
    assert(plan.chunks[0].sector_count == 2u && plan.chunks[0].uses_bounce == 0u);
    assert(plan.chunks[1].sector_count == 6u && plan.chunks[1].uses_bounce == 0u);

    /* Case 4: Very first sector straddles 0x10000: phys=0x0FF00 (256 B left -> 1 bounce, 3 direct post) */
    assert(dri_xios20_plan_dma_transfer(0x0FF0u, 0x0000u, 4u, 512u, &plan) == DRI_OK);
    assert(plan.crossed_64k == 1u && plan.chunk_count == 2u);
    assert(plan.chunks[0].phase == DRI_DMA_PHASE_BOUNCE_SPAN_VAL && plan.chunks[0].uses_bounce == 1u);
    assert(plan.chunks[1].phase == DRI_DMA_PHASE_DIRECT_POST_VAL && plan.chunks[1].sector_count == 3u);

    /* Case 5: 2-tier retry + recalibrate recovery */
    dri_xios20_ctx_t ctx;
    dri_xios20_init(&ctx, 256u, 0u);
    fake_fdc_t fdc = { 4u, 0u, 0u }; /* fails first 4 calls -> forces 1 recal + retries, succeeds on call 5 */
    dri_xios20_disk_stats_t st;
    assert(dri_xios20_disk_io_recover(&ctx, 0x0FD0u, 0x0000u, 8u, 512u, 0u, 3u, 3u, fake_fdc_io, &fdc, &st) == DRI_OK);
    assert(ctx.disk_busy == 0u);
    assert(st.recals_used == 1u && st.bounce_sectors == 1u && st.direct_sectors == 7u);
    assert(fdc.bounce_seen == 1u);

    /* Exhausted retries return DRI_ERR_DISK_RETRY_EXHAUSTED and clear disk_busy */
    fake_fdc_t dead = { 100u, 0u, 0u };
    assert(dri_xios20_disk_io_recover(&ctx, 0x1000u, 0x0000u, 2u, 512u, 1u, 2u, 2u, fake_fdc_io, &dead, &st)
           == DRI_ERR_DISK_RETRY_EXHAUSTED);
    assert(ctx.disk_busy == 0u);
    assert(st.phys_calls == 4u && st.recals_used == 1u);
}

static void test_mfl_trim_mdisk_statline_and_loader(void) {
    dri_xios20_ctx_t ctx;
    dri_xios20_init(&ctx, 256u, 3u);
    assert(ctx.dph_m_present == 1u && ctx.dpb_m_dsm == 191u && ctx.mdisk_scrub_byte == 0xE5u);

    uint16_t dsm = 0u;
    assert(dri_xios20_io_seldsk(&ctx, 0u, &dsm) == DRI_OK && dsm == 155u);
    assert(dri_xios20_io_seldsk(&ctx, 12u, &dsm) == DRI_OK && dsm == 191u);

    /* Probe 0 banks -> M: cleanly disabled */
    assert(dri_xios20_probe_mdisk(&ctx, 0u) == DRI_OK);
    assert(dri_xios20_io_seldsk(&ctx, 12u, &dsm) == DRI_ERR_MDISK_ABSENT);
    assert(dri_xios20_probe_mdisk(&ctx, 1u) == DRI_OK && ctx.dpb_m_dsm == 63u);

    /* MFL -> MDUL RAM trim conservation */
    assert(dri_xios20_add_md(&ctx, 0x1000u, 0x1000u) == DRI_OK); /* 64K..128K */
    assert(dri_xios20_add_md(&ctx, 0x2000u, 0x1000u) == DRI_OK); /* 128K..192K */
    assert(dri_xios20_add_md(&ctx, 0x3000u, 0x1000u) == DRI_OK); /* 192K..256K */
    assert(dri_xios20_add_md(&ctx, 0x4000u, 0x2000u) == DRI_OK); /* 256K..384K */
    uint32_t trimmed = 0u, recycled = 0u;
    assert(dri_xios20_mfl_trim(&ctx, 192u, &trimmed, &recycled) == DRI_OK);
    assert(trimmed == 2u && recycled == 2u && ctx.mfl_count == 2u);
    assert(ctx.mfl_count + ctx.mdul_count == ctx.md_count);

    /* IO_STATLINE, csm_ctrlP mimic, open_vec, and BCD TOD rollover */
    ctx.open_vec = (uint16_t)((1u << 0u) | (1u << 12u)); /* A and M open */
    ctx.ccbs[0].state |= (uint16_t)(DRI_CCB_CSM_CTRLP | DRI_CCB_CSM_BUFFERED);
    ctx.ccbs[0].mimic_list = 1u;
    ctx.tod.hour_bcd = 0x23u;
    ctx.tod.min_bcd = 0x59u;
    ctx.tod.sec_bcd = 0x59u;
    uint16_t day_before = ctx.tod.day;
    assert(dri_xios20_clock_rsp_step(&ctx) == DRI_OK);
    assert(ctx.tod.day == (uint16_t)(day_before + 1u));
    assert(ctx.tod.hour_bcd == 0x00u && ctx.tod.min_bcd == 0x00u && ctx.tod.sec_bcd == 0x00u);
    assert(ctx.flag_sets[DRI_XIOS20_FLAG_MIN] == 1u);

    char line[81];
    assert(dri_xios20_statline_update(&ctx, 0u, NULL, line) == DRI_OK);
    assert(strstr(line, "Console=0") != NULL);
    assert(strstr(line, "Mimic=L1") != NULL);
    assert(strstr(line, "Open:AM") != NULL);
    assert(strstr(line, "00:00:00") != NULL);

    /* Special status line locks out normal updates until 0xFFFF restore */
    assert(dri_xios20_statline_update(&ctx, 1u, "HALBWACHS SPECIAL STATUS", line) == DRI_OK);
    assert(strstr(line, "HALBWACHS SPECIAL STATUS") != NULL);
    assert(dri_xios20_statline_update(&ctx, 0u, NULL, line) == DRI_ERR_STATLINE_BUSY);
    assert(dri_xios20_statline_update(&ctx, 0xFFFFu, NULL, line) == DRI_OK);
    assert(strstr(line, "Console=0") != NULL);

    /* Register packing */
    uint32_t reg = dri_xios20_pack_ctl_reg(&ctx);
    assert(((reg & DRI_REG_CCPM20_XIOS_CTL_OPEN_DRIVE_VEC_MASK) >> DRI_REG_CCPM20_XIOS_CTL_OPEN_DRIVE_VEC_SHIFT) == ctx.open_vec);
    assert(((reg & DRI_REG_CCPM20_XIOS_CTL_MDISK_BANKS_MASK) >> DRI_REG_CCPM20_XIOS_CTL_MDISK_BANKS_SHIFT) == 1u);

    /* Restored LOAD.A86 128B CCPM.SYS header verifier */
    uint8_t hdr[128];
    memset(hdr, 0, sizeof(hdr));
    hdr[0] = 1u;               /* CODE */
    put_le16(&hdr[1], 0x0800u); /* 32 KiB code */
    put_le16(&hdr[3], 0x1008u); /* osstart=1008 from GENCCPM.IN */
    put_le16(&hdr[5], 0x0800u);
    hdr[9] = 2u;               /* DATA */
    put_le16(&hdr[10], 0x0400u); /* 16 KiB data */
    put_le16(&hdr[12], 0x1808u); /* contiguous cldseg + clen */
    put_le16(&hdr[14], 0x0400u);

    dri_ccpm20_sys_hdr_t info;
    assert(dri_ccpm20_validate_sys_header(hdr, sizeof(hdr), 160u, 0x2600u, 0x0200u, &info) == DRI_OK);
    assert(info.total_para == 0x0C00u);

    /* Reject < 160 KiB RAM */
    assert(dri_ccpm20_validate_sys_header(hdr, sizeof(hdr), 128u, 0x2600u, 0x0200u, &info) == DRI_ERR_CCPM_MEM_LOW);
    /* Reject loader segment overlap */
    assert(dri_ccpm20_validate_sys_header(hdr, sizeof(hdr), 256u, 0x1800u, 0x0200u, &info) == DRI_ERR_CCPM_SEG_OVERLAP);
    /* Reject non-contiguous data segment */
    put_le16(&hdr[12], 0x1900u);
    assert(dri_ccpm20_validate_sys_header(hdr, sizeof(hdr), 256u, 0x2600u, 0x0200u, &info) == DRI_ERR_CCPM_HDR_INVALID);
}

int main(void) {
    test_dispatch_and_isr_contract();
    test_dma_64k_bounce_and_recovery();
    test_mfl_trim_mdisk_statline_and_loader();
    printf("test_dri_ccpm20_xios: ALL C99 INVARIANTS PASSED\n");
    return 0;
}
