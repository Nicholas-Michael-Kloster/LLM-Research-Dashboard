#include "dri_cdos386.h"

#include <assert.h>
#include <stdio.h>

static void test_mwd_mpad_and_emm_interceptor(void) {
    dri_cdos386_ctx_t ctx;
    uint32_t mwd_open = 0u, mwd_lock_v = 0u, mwd_lock_f = 0u;
    uint32_t mem_id = 0u, emm_id = 0u, nobank_id = 0u;
    uint32_t saved = 0u, restored = 0u, freed = 0u;

    dri_cdos386_init(&ctx, 128u);

    /* Reserve OS/ROM/MMIO pages 0..15 with 0xFFFF sentinel */
    assert(dri_cdos_mp_reserve_range(&ctx, 0u, 16u) == DRI_OK);
    assert(ctx.mp_table[0] == DRI_CDOS_PAGE_RESERVED);
    assert(ctx.mp_table[15] == DRI_CDOS_PAGE_RESERVED);

    /* MWD lock sentinels: both 0x0FFF verbatim and 0xFFFF lock must refuse attach */
    assert(dri_cdos_mwd_register(&ctx, 0xD000u, 0x1000u, 0u, 0u, &mwd_open) == DRI_OK);
    assert(dri_cdos_mwd_register(&ctx, 0xE000u, 0x1000u, 0u, DRI_CDOS_MWD_LOCK_VERBATIM, &mwd_lock_v) == DRI_OK);
    assert(dri_cdos_mwd_register(&ctx, 0xC000u, 0x0400u, 0u, DRI_CDOS_MWD_LOCK_FULL, &mwd_lock_f) == DRI_OK);
    assert(dri_cdos_mwd_attach(&ctx, mwd_open) == DRI_OK);
    assert(ctx.mwds[mwd_open].ref_count == 1u);
    assert(dri_cdos_mwd_attach(&ctx, mwd_lock_v) == DRI_CDOS_ERR_MWD_LOCKED);
    assert(dri_cdos_mwd_attach(&ctx, mwd_lock_f) == DRI_CDOS_ERR_MWD_LOCKED);

    /* MEM MPAD requires non-zero START/LENGTH; skips reserved 0..15 -> gets page 16 */
    assert(dri_cdos_io_mpalloc(&ctx, 2u, 0u, 0x400u, 4u, 0u, &mem_id) == DRI_ERR_INVALID);
    assert(dri_cdos_io_mpalloc(&ctx, 2u, 0x4000u, 0x1000u, 8u, 0u, &mem_id) == DRI_OK);
    assert(ctx.mpads[mem_id].first_page == 16u);
    assert(ctx.mpads[mem_id].start_para == 0x4000u);

    /* INT 67h Interceptor MPAD sets START==0 && LENGTH==0 */
    assert(dri_cdos_emm_intercept_alloc(&ctx, 2u, 0x0042u, 12u, &emm_id) == DRI_OK);
    assert(ctx.mpads[emm_id].start_para == 0u && ctx.mpads[emm_id].length_para == 0u);
    assert(ctx.mpads[emm_id].first_page == 24u);

    /* Cross-close discriminator: EMM Close refuses MEM MPAD; IO_MPFREE refuses Interceptor MPAD */
    assert(dri_cdos_emm_intercept_close(&ctx, 2u, mem_id) == DRI_ERR_INVALID);
    assert(dri_cdos_io_mpfree(&ctx, 2u, emm_id) == DRI_ERR_INVALID);

    /* PSF_NOBANK pinned allocation excluded from IO_MPSAVE / IO_MPRESTORE */
    assert(dri_cdos_io_mpalloc(&ctx, 2u, 0x5000u, 0x0800u, 4u, 1u, &nobank_id) == DRI_OK);
    assert(dri_cdos_io_mpsave(&ctx, 2u, &saved) == DRI_OK);
    assert(saved == 2u); /* mem_id + emm_id saved; nobank_id stays resident */
    assert(dri_cdos_io_mprestore(&ctx, 2u, &restored) == DRI_OK);
    assert(restored == 2u);

    /* LIM_MAXSIZE quota cap (default 64 pages: pid 2 holds 24 -> +41 must fail) */
    assert(dri_cdos_emm_intercept_alloc(&ctx, 2u, 0x0043u, 41u, NULL) == DRI_CDOS_ERR_EMM_QUOTA);

    /* Atomic abort reclamation frees all 24 pages while keeping 0..15 sentinel intact */
    freed = dri_cdos_abort_reclaim_pid(&ctx, 2u);
    assert(freed == 24u);
    assert(dri_cdos_pid_page_count(&ctx, 2u) == 0u);
    assert(ctx.mp_table[0] == DRI_CDOS_PAGE_RESERVED);
    assert(ctx.mp_table[16] == 0u);
    assert(ctx.emm_abort_reclaims == 1u);
}

static void test_v386_iopb_and_ro_ranges(void) {
    dri_cdos386_ctx_t ctx;
    uint16_t ports[8];
    uint32_t n;
    uint32_t rid = 0u;

    dri_cdos386_init(&ctx, 64u);

    /* Trap COM1 (0x3F8), COM2 (0x2F8), and VGA CRTC (0x3D4) in 8192-port IOPB */
    assert(dri_cdos_iopb_set_trap(&ctx, 0x03F8u, 1u) == DRI_OK);
    assert(dri_cdos_iopb_set_trap(&ctx, 0x03D4u, 1u) == DRI_OK);
    assert(dri_cdos_iopb_set_trap(&ctx, 0x02F8u, 1u) == DRI_OK);

    assert(dri_cdos_iopb_check_port(&ctx, 0x03F8u) == DRI_CDOS_ERR_IOPB_TRAP);
    assert(dri_cdos_iopb_check_port(&ctx, 0x03F9u) == DRI_OK);
    assert(ctx.iopb_traps == 1u);

    /* BMI2 scan of word containing 0x3D4 (word 15 = 0x3C0..0x3FF) yields exact 2 ports */
    n = dri_cdos_iopb_scan_word(&ctx, 0x03C0u >> 6u, ports, 8u);
    assert(n == 2u);
    assert(ports[0] == 0x03D4u);
    assert(ports[1] == 0x03F8u);

    /* READ_ONLY_MEM_ROOT write-protection */
    assert(dri_cdos_ro_add_range(&ctx, 0x000F0000ull, 0x10000ull, &rid) == DRI_OK);
    assert(dri_cdos_ro_check_write(&ctx, 0x000F1234ull, 16u) == DRI_CDOS_ERR_RO_WRITE_FAULT);
    assert(dri_cdos_ro_check_write(&ctx, 0x000EFFFCull, 8u) == DRI_CDOS_ERR_RO_WRITE_FAULT);
    assert(dri_cdos_ro_check_write(&ctx, 0x000E0000ull, 0x10000ull) == DRI_OK);
    assert(ctx.ro_write_faults == 2u);
}

static void test_pcmode_chset_pifed_guard(void) {
    dri_cdos386_ctx_t ctx;
    dri_cdos386_init(&ctx, 64u);

    /* Sec. 7.6 PCMODE bracketing: open CP/M file without F_MULTISEC(1)+F_ERRMODE(0xFF) rejected */
    assert(dri_cdos_proc_set_cpm_state(&ctx, 1u, 1u, 4u, 0x00u, 1u) == DRI_OK);
    assert(dri_cdos_pcmode_call_int21(&ctx, 1u) == DRI_CDOS_ERR_PCMODE_BRACKET);
    assert(dri_cdos_proc_set_cpm_state(&ctx, 1u, 1u, 1u, 0xFFu, 1u) == DRI_OK);
    assert(dri_cdos_pcmode_call_int21(&ctx, 1u) == DRI_OK);
    assert(ctx.procs[1].pcmode_clobbered == 1u);
    assert(dri_cdos_pcmode_restore_cpm(&ctx, 1u, 4u, 0x00u) == DRI_OK);
    assert(ctx.procs[1].pcmode_clobbered == 0u);

    /* Sec. 7.6 Absolute Console-Detach Ban */
    assert(dri_cdos_proc_detach_console(&ctx, 1u) == DRI_OK);
    assert(dri_cdos_pcmode_call_int21(&ctx, 1u) == DRI_CDOS_ERR_PCMODE_DETACHED);
    assert(ctx.pcmode_detach_faults == 1u);

    /* PIFED COM1 direct port with BANK=ON must be rejected */
    assert(dri_cdos_proc_configure(&ctx, 2u, 0u, DRI_CHSET_BANK, 5u, DRI_PIFED_PORT_COM1, 0u) == DRI_OK);
    assert(dri_cdos_validate_policy(&ctx, 2u, 0u) == DRI_CDOS_ERR_CHSET_PIFED);
    /* Setting BANK=OFF clears the COM1 banking hazard */
    assert(dri_cdos_proc_configure(&ctx, 2u, 0u, 0u, 5u, DRI_PIFED_PORT_COM1, 0u) == DRI_OK);
    assert(dri_cdos_validate_policy(&ctx, 2u, 0u) == DRI_OK);
    /* Background direct video (Screen 5) blocked */
    assert(dri_cdos_proc_set_cpm_state(&ctx, 2u, 0u, 1u, 0xFFu, 0u) == DRI_OK);
    assert(dri_cdos_validate_policy(&ctx, 2u, 1u) == DRI_CDOS_ERR_CHSET_PIFED);
    /* Simple Serial Terminal requires Screen mode 0 */
    assert(dri_cdos_proc_configure(&ctx, 3u, 0u, 0u, 2u, 0u, 1u) == DRI_OK);
    assert(dri_cdos_validate_policy(&ctx, 3u, 0u) == DRI_CDOS_ERR_CHSET_PIFED);
    assert(dri_cdos_proc_configure(&ctx, 3u, 0u, 0u, 0u, 0u, 1u) == DRI_OK);
    assert(dri_cdos_validate_policy(&ctx, 3u, 0u) == DRI_OK);
}

static void test_cspool_priority_and_timeout(void) {
    dri_cdos386_ctx_t ctx;
    uint32_t j1 = 0u, j2 = 0u, j3 = 0u;
    uint32_t p_jobs[5];
    uint32_t k;

    dri_cdos386_init(&ctx, 64u);
    /* Exclude COM1/COM2 (printers 3 & 4) via NOT_PRINTER */
    dri_cdos_spool_configure(&ctx, (uint8_t)((1u << 3u) | (1u << 4u)), 15u, 5u);
    assert(dri_cdos_spool_start(&ctx) == DRI_OK);

    /* ^P direct attach banned on printer 0, allowed on excluded printer 3 */
    assert(dri_cdos_spool_check_direct_attach(&ctx, 0u) == DRI_CDOS_ERR_SPOOL_OWNED);
    assert(dri_cdos_spool_check_direct_attach(&ctx, 3u) == DRI_OK);

    /* Submit 3 jobs on printer 0: j1 (prio 5), j2 (prio 8), j3 (prio 2) */
    assert(dri_cdos_spool_open_job(&ctx, 1u, 0u, 5u, 1024u, &j1) == DRI_OK);
    assert(dri_cdos_spool_open_job(&ctx, 2u, 0u, 8u, 512u, &j2) == DRI_OK);
    assert(dri_cdos_spool_open_job(&ctx, 3u, 0u, 2u, 2048u, &j3) == DRI_OK);

    /* Close j1 explicitly -> becomes ACTIVE on printer 0 */
    assert(dri_cdos_spool_close_job(&ctx, j1) == DRI_OK);
    assert(ctx.jobs[0].state == DRI_SPOOL_ACTIVE);

    /* Promote j2 priority 8 -> 1 (highest); TIME_OUT (15s) auto-closes j2 & j3 */
    assert(dri_cdos_spool_set_priority(&ctx, j2, 1u) == DRI_OK);
    assert(dri_cdos_spool_tick(&ctx, 15u) == 2u);
    assert(ctx.jobs[1].state == DRI_SPOOL_QUEUED);
    assert(ctx.jobs[2].state == DRI_SPOOL_QUEUED);

    /* Complete j1 -> j2 (priority 1) MUST win ahead of j3 (priority 2) */
    assert(dri_cdos_spool_complete_active(&ctx, j1) == DRI_OK);
    assert(ctx.jobs[1].state == DRI_SPOOL_ACTIVE);
    assert(ctx.jobs[2].state == DRI_SPOOL_QUEUED);

    /* Stop j2 -> j3 becomes ACTIVE */
    assert(dri_cdos_spool_stop_job(&ctx, j2) == DRI_OK);
    assert(ctx.jobs[2].state == DRI_SPOOL_ACTIVE);
    assert(dri_cdos_spool_complete_active(&ctx, j3) == DRI_OK);

    /* Max 4 simultaneous active printers across printers 0,1,2,5,6 */
    {
        static const uint8_t prts[5] = {0u, 1u, 2u, 5u, 6u};
        for (k = 0u; k < 5u; ++k) {
            assert(dri_cdos_spool_open_job(&ctx, (uint8_t)(k + 1u), prts[k], 5u, 100u, &p_jobs[k]) == DRI_OK);
            assert(dri_cdos_spool_close_job(&ctx, p_jobs[k]) == DRI_OK);
        }
        /* Exactly 4 printers active, 5th stays queued until one finishes */
        assert(ctx.active_printer_mask == ((1u << 0u) | (1u << 1u) | (1u << 2u) | (1u << 5u)));
        assert(dri_cdos_spool_complete_active(&ctx, p_jobs[0]) == DRI_OK);
        assert((ctx.active_printer_mask & (1u << 6u)) != 0u);
    }

    /* CSPOOL QUIT preserves pending jobs without destroying them */
    assert(dri_cdos_spool_quit(&ctx) == DRI_OK);
    assert(ctx.spool_running == 0u);
    assert(ctx.active_printer_mask == 0u);
}

int main(void) {
    test_mwd_mpad_and_emm_interceptor();
    test_v386_iopb_and_ro_ranges();
    test_pcmode_chset_pifed_guard();
    test_cspool_priority_and_timeout();
    printf("PASS: test_dri_cdos386 (MWD/MPAD/INT67h, 8192-port IOPB/BMI2, RO-root, PCMODE/CHSET/PIFED, CSPOOL)\n");
    return 0;
}
