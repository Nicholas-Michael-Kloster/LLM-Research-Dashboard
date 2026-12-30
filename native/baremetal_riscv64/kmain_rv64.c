/*
 * Nuclide Research ||| GEM Core-47 AI - Bare-Metal RISC-V 64 (RV64GC) M-Mode Kernel
 *
 * Links ALL 13 zero-heap C99 silicon subsystems (including Pillar 17 AI-Intuitive
 * Silicon + Universal Star-Edge Membrane) directly onto RV64GC with ZERO Linux,
 * ZERO OpenSBI required (-bios none), ZERO glibc, ZERO libgcc, and ZERO malloc.
 *
 * Hardware I/O (QEMU virt / SiFive standard MMIO):
 *   - NS16550A UART at 0x10000000
 *   - RV64 mcycle CSR monotonic hardware cycle counter
 *   - SiFive Test Finisher at 0x00100000 (0x5555 = clean power-off)
 */

#include "dri_access_btree.h"
#include "dri_ai_intuitive.h"
#include "dri_cb80_bcd.h"
#include "dri_ccpm20_xios.h"
#include "dri_ccpm31_xios.h"
#include "dri_cdos386.h"
#include "dri_cdos_vmm.h"
#include "dri_cern_primitives.h"
#include "dri_comms_v2.h"
#include "dri_flexos_async.h"
#include "dri_flexos_net_v86.h"
#include "dri_lcb_8b6b.h"
#include "dri_lcb_acoustic.h"
#include "dri_sid_debug.h"

#include <stddef.h>
#include <stdint.h>
#include <string.h>

extern uint8_t __kernel_start[];
extern uint8_t __flat_end[];
extern uint8_t __kernel_end[];

typedef struct {
    uint32_t bist_ok;
    uint32_t mpm_ok;
    uint32_t procs_spawned;
    uint32_t lock_violations;
    uint32_t deadlock_cycles;
    uint32_t wupper_ok;
    uint64_t rdtsc_now;
} gem_mpm_bist_t;

extern int32_t gem_mpm_run_bist(gem_mpm_bist_t *out);

static dri_flexos_ctx_t         g_flexos;
static dri_flexos_net_v86_ctx_t g_flexnet;
static dri_xios20_ctx_t         g_xios20;
static dri_ccpm31_ctx_t         g_xios31;
static dri_cdos386_ctx_t        g_cdos386;
static dri_cdos_vmm_t           g_cdos_vmm;
static dri_am_store_t           g_btree;
static dri_cb80_str_pool_t      g_cb80_pool;
static dri_sid_ctx_t            g_sid;
static dri_comms_ctx_t          g_comms;
static dri_ai_ctx_t             g_ai;
static dri_spsc_ring_t          g_spsc;
static gem_mpm_bist_t           g_mpm_bist;

static uint32_t g_bist_passed = 0u;
static uint32_t g_bist_total = 13u;
static uint32_t g_bist_mask = 0u;
static uint32_t g_flexnet_srv_conn = 0u;
static uint32_t g_flexnet_cli_conn = 0u;
static uint32_t g_asr_hits = 0u;
static uint32_t g_lcb_digest = 0u;
static uint32_t g_lcb_valid_pairs = 0u;
static uint32_t g_lcb_err_pairs = 0u;
static uint32_t g_lcb_quorum9_ok = 0u;
static uint32_t g_lcb_mac_2bit_ok = 0u;
static uint32_t g_lcb_acoustic_ok = 0u;
static int16_t  g_lcb_pcm[DRI_LCB_ACOUSTIC_FRAME_SAMPLES];

#define UART0_BASE  0x10000000UL
#define UART0_THR   (*(volatile uint8_t *)(UART0_BASE + 0x00UL))
#define UART0_LSR   (*(volatile uint8_t *)(UART0_BASE + 0x05UL))
#define SIFIVE_TEST (*(volatile uint32_t *)0x00100000UL)

static uint64_t rv64_mcycle(void) {
    uint64_t c = 0u;
    __asm__ __volatile__("csrr %0, mcycle" : "=r"(c));
    return c;
}

static void uart_putc(char c) {
    while ((UART0_LSR & 0x20u) == 0u) {
        /* wait THR empty */
    }
    UART0_THR = (uint8_t)c;
}

static void uart_puts(const char *s) {
    while (*s != '\0') {
        if (*s == '\n') {
            uart_putc('\r');
        }
        uart_putc(*s++);
    }
}

static void fmt_u32_dec(uint32_t v, char *buf) {
    char tmp[16];
    uint32_t n = 0u, i;
    if (v == 0u) {
        buf[0] = '0';
        buf[1] = '\0';
        return;
    }
    while (v > 0u) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    for (i = 0u; i < n; ++i) {
        buf[i] = tmp[n - 1u - i];
    }
    buf[n] = '\0';
}

static void fmt_u32_hex(uint32_t v, char *buf) {
    static const char hex[] = "0123456789ABCDEF";
    int i;
    buf[0] = '0';
    buf[1] = 'x';
    for (i = 0; i < 8; ++i) {
        buf[2 + i] = hex[(v >> (unsigned)(28 - i * 4)) & 0xFu];
    }
    buf[10] = '\0';
}

static void uart_put_u32(uint32_t v) {
    char buf[16];
    fmt_u32_dec(v, buf);
    uart_puts(buf);
}

static void rv64_asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    (void)user_data;
    g_asr_hits++;
    if (entry->fn_id == 101u) {
        (void)dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u);
    }
}

static void run_all_13_rv64_bist(void) {
    uint32_t mask = 0u, passed = 0u;

    if (gem_mpm_run_bist(&g_mpm_bist) == DRI_OK) { mask |= (1u << 0); passed++; }

    {
        const uint8_t tv[10] = "123456789";
        uint8_t rx[32];
        uint32_t seq = 0u;
        uint16_t op = 0u, rlen = 0u;
        dri_spsc_init(&g_spsc);
        (void)dri_spsc_push(&g_spsc, 1u, 0x42u, tv, 9u);
        if (dri_crc32c_hw(0u, tv, 9u) == 0xE3069283u &&
            dri_spsc_pop(&g_spsc, &seq, &op, rx, sizeof(rx), &rlen) == DRI_OK &&
            memcmp(rx, tv, 9u) == 0) {
            mask |= (1u << 1); passed++;
        }
    }
    {
        uint32_t s0 = 0u, s1 = 0u, sb = 0u;
        dri_flexos_init(&g_flexos);
        g_asr_hits = 0u;
        if (dri_seg_register(&g_flexos, 0u, 0u, DRI_SEG_READ | DRI_SEG_EXEC | DRI_SEG_SYSTEM,
                             0x80000000u, 0x40000u, 1u, &s0) == DRI_OK &&
            dri_seg_register(&g_flexos, 1u, 3u, DRI_SEG_READ | DRI_SEG_WRITE,
                             0x80200000u, 0x10000u, 2u, &s1) == DRI_OK &&
            dri_seg_register(&g_flexos, 0u, 3u, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                             0x80300000u, 0x1000u, 3u, &sb) == DRI_ERR_WX_VIOLATION &&
            dri_doasr_evb(&g_flexos, 10u, 101u, 7u, 0u, 0u) >= 0 &&
            dri_dispatch_drain_asrs(&g_flexos, rv64_asr_cb, NULL) == 2 &&
            g_asr_hits == 2u) {
            mask |= (1u << 2); passed++;
        }
    }
    {
        uint32_t ai_sock = 0u, sm_id = 0u;
        dri_flexos_net_v86_init(&g_flexnet);
        if (dri_net_set_loclname(&g_flexnet, "CORE47_RV64") == DRI_OK &&
            dri_net_register_socket(&g_flexnet, "AI_COPROC", 1u, &ai_sock) == DRI_OK &&
            dri_net_await_connect(&g_flexnet, 1u, "AI_COPROC", &g_flexnet_srv_conn) == DRI_OK &&
            dri_net_connect(&g_flexnet, 2u, 0u, "AI_COPROC", &g_flexnet_cli_conn) == DRI_OK &&
            dri_sm_create(&g_flexnet, 1u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id) == DRI_ERR_SM_REMOTE_DENIED &&
            dri_sm_create(&g_flexnet, 0u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id) == DRI_OK) {
            mask |= (1u << 3); passed++;
        }
    }
    dri_xios20_init(&g_xios20, 512u, 2u);
    if (g_xios20.avail_mem_kb == 512u) { mask |= (1u << 4); passed++; }

    dri_ccpm31_init(&g_xios31, 60u, 4u, 8u);
    if (g_xios31.npcns == 4u) { mask |= (1u << 5); passed++; }

    dri_cdos386_init(&g_cdos386, 64u);
    if (dri_cdos_spool_start(&g_cdos386) == DRI_OK &&
        dri_cdos_spool_quit(&g_cdos386) == DRI_OK) { mask |= (1u << 6); passed++; }

    dri_cdos_vmm_init(&g_cdos_vmm);
    if (dri_cdos_task_count(&g_cdos_vmm) == 0u) { mask |= (1u << 7); passed++; }

    {
        const char *k1[1] = {"STAR:RV64GC"};
        uint16_t id1 = 0u, found[4];
        uint32_t fcnt = 0u;
        if (dri_am_init(&g_btree, 1u) == DRI_OK &&
            dri_am_insert(&g_btree, k1, 1u, 47u, 130u, &id1) == DRI_OK &&
            dri_am_search(&g_btree, 0u, "STAR:RV64GC", found, 4u, &fcnt) == DRI_OK &&
            fcnt == 1u && dri_am_verify_invariants(&g_btree) == DRI_OK) {
            mask |= (1u << 8); passed++;
        }
    }
    {
        dri_cb80_bcd_t a, b, sum;
        int32_t sign = 0, exp10 = 0;
        uint8_t digits[DRI_CB80_BCD_DIGITS];
        dri_cb80_pool_init(&g_cb80_pool);
        int32_t hb = dri_cb80_str_alloc(&g_cb80_pool, 16u, 0u);
        if (dri_cb80_bcd_encode_i64(40, 0, &a) == DRI_CB80_OK &&
            dri_cb80_bcd_encode_i64(7, 0, &b) == DRI_CB80_OK &&
            dri_cb80_bcd_add(&a, &b, &sum) == DRI_CB80_OK &&
            dri_cb80_bcd_decode_parts(&sum, &sign, &exp10, digits) == DRI_CB80_OK &&
            sign == 0 && digits[0] == 4u && digits[1] == 7u &&
            dri_cb80_str_release(&g_cb80_pool, hb) == DRI_CB80_ERR_BORROW_RELEASE) {
            mask |= (1u << 9); passed++;
        }
    }
    {
        uint64_t val = 0u;
        dri_sid_init(&g_sid);
        if (dri_sid_add_symbol(&g_sid, "CORE47", 0x0040u) == DRI_OK &&
            dri_sid_eval_expr(&g_sid, "CORE47 + 7", &val) == DRI_OK &&
            val == 0x0047u) {
            mask |= (1u << 10); passed++;
        }
    }
    {
        int16_t dead_pcm[32], live_pcm[32];
        dri_audio_vpin_out_t vd, vl;
        dri_epistemic_out_t ep;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE], rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        const uint8_t msg[] = "B14:RV64GC_CORE47_AI_OK";
        uint32_t i;

        dri_comms_init(&g_comms);
        memset(dead_pcm, 0, sizeof(dead_pcm));
        for (i = 0u; i < 32u; ++i) {
            live_pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(3600 + i * 96u));
        }
        if (dri_comms_eval_audio_vpin(&g_comms, dead_pcm, 32u, &vd) == DRI_ERR_COMMS_DEAD_MIC &&
            dri_comms_eval_audio_vpin(&g_comms, live_pcm, 32u, &vl) == DRI_OK &&
            dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &ep) == DRI_OK &&
            dri_comms_band14_pack(&g_comms, msg, (uint16_t)(sizeof(msg) - 1u), wire, sizeof(wire), &wlen) == DRI_OK &&
            dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen) == DRI_OK &&
            dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn, rx_wire, sizeof(rx_wire), &rlen, 0u) == DRI_OK &&
            dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame) == DRI_OK &&
            memcmp(frame.payload, msg, frame.payload_len) == 0) {
            (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "RV64_BIST_13_OF_13", rv64_mcycle());
            mask |= (1u << 11); passed++;
        }
    }
    /* [Bit 12] Pillar 17 AI-Intuitive Silicon + Universal Star-Edge Membrane + LCB 8b/6b */
    {
        uint32_t lcb_valid = 0u, lcb_err = 0u;
        dri_lcb_fsm_t q_lanes[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[DRI_LCB_QUORUM9_LANES] = {0x1Eu, 0x1Eu, 0x1Eu, 0x6Au, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu};
        const uint8_t qb1[DRI_LCB_QUORUM9_LANES] = {0xA5u, 0xA5u, 0xA5u, 0x65u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u};
        dri_lcb_quorum9_out_t qout;
        dri_lcb_fsm_t mac_fsm, ac_fsm;
        uint8_t mb0 = 0u, mb1 = 0u;
        dri_lcb_mac_out_t mout;
        dri_lcb_acoustic_rx_t aout;
        uint32_t qi;

        g_lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &lcb_valid, &lcb_err);
        g_lcb_valid_pairs = lcb_valid;
        g_lcb_err_pairs = lcb_err;

        for (qi = 0u; qi < DRI_LCB_QUORUM9_LANES; ++qi) {
            dri_lcb_fsm_init(&q_lanes[qi], 5u, 0u);
        }
        dri_lcb_quorum9_step(q_lanes, qb0, qb1, 5u, &qout);
        g_lcb_quorum9_ok = (g_lcb_digest == 0x780111AFu && lcb_valid == 4360u &&
                            lcb_err == 61176u && qout.mono_veto == 1u &&
                            qout.quorum_state == DRI_LCB_STATE_FAIL_CLOSED &&
                            qout.quorum_cap_mask == 0x00u) ? 1u : 0u;

        /* Paired-frame CRC-8 MAC catches K0 <-> K3 silent 2-bit weight-4 alias (XOR 0x12) */
        dri_lcb_fsm_init(&mac_fsm, 5u, 0u);
        dri_lcb_mac_encode_pair(0x47u, 0x55u, 1u, &mb0, &mb1);
        dri_lcb_mac_verify_step(&mac_fsm, 0x6Au, 0x55u, mb0, mb1, 1u, &mout);
        g_lcb_mac_2bit_ok = (mout.mac_ok == 0u && mout.alias_caught == 1u &&
                             mout.step.next_state == DRI_LCB_STATE_FAIL_CLOSED &&
                             mout.step.cap_mask == 0x00u) ? 1u : 0u;

        /* Zero-heap BFSK acoustic round-trip on RV64GC */
        dri_lcb_fsm_init(&ac_fsm, 5u, 0u);
        if (dri_lcb_acoustic_modulate_frame(0x1Eu, 0xA5u, 16384, g_lcb_pcm, DRI_LCB_ACOUSTIC_FRAME_SAMPLES) == DRI_LCB_ACOUSTIC_FRAME_SAMPLES &&
            dri_lcb_acoustic_demodulate_and_gate(g_lcb_pcm, DRI_LCB_ACOUSTIC_FRAME_SAMPLES, &ac_fsm, &aout) == 0 &&
            aout.preamble_ok == 1u && aout.rx_b0 == 0x1Eu && aout.rx_b1 == 0xA5u &&
            aout.gate_out.next_state == DRI_LCB_STATE_ACTIVE) {
            g_lcb_acoustic_ok = 1u;
        }
    }
    if (dri_ai_run_bist(&g_ai) == DRI_OK && g_lcb_quorum9_ok && g_lcb_mac_2bit_ok && g_lcb_acoustic_ok) {
        mask |= (1u << 12);
        passed++;
    }

    g_bist_mask = mask;
    g_bist_passed = passed;
}

void gem_core47_rv64_kmain(uint64_t hart_id) {
    char hex_ai[16], hex_taint[16], hex_cam[16], hex_ts[16], hex_star[16], hex_lcb[16];
    uint32_t flat_bytes = (uint32_t)((uintptr_t)__flat_end - (uintptr_t)__kernel_start);
    uint32_t total_bytes = (uint32_t)((uintptr_t)__kernel_end - (uintptr_t)__kernel_start);
    (void)hart_id;

    run_all_13_rv64_bist();

    fmt_u32_hex(dri_ai_intuition_ctl_reg(&g_ai), hex_ai);
    fmt_u32_hex(dri_ai_taint_cap_ctl_reg(&g_ai), hex_taint);
    fmt_u32_hex(dri_ai_cam_r3_status_reg(&g_ai), hex_cam);
    fmt_u32_hex(dri_ai_tsallis_bandpass_reg(&g_ai), hex_ts);
    fmt_u32_hex(dri_ai_star_edge_ctl_reg(&g_ai), hex_star);
    fmt_u32_hex(g_lcb_digest, hex_lcb);

    uart_puts("Nuclide Research ||| GEM Core-47 AI Bare-Metal RV64GC M-Mode Kernel\n");
    uart_puts("BIST=");
    uart_put_u32(g_bist_passed);
    uart_puts("/");
    uart_put_u32(g_bist_total);
    uart_puts(" | Zero Linux | Zero OpenSBI | Zero Heap | RV64GC\n");
    uart_puts("BOOT_RECEIPT:{\"contract\":\"gem-core47-ai-rv64/v2.0\",\"arch\":\"riscv64\",\"abi\":\"");
    uart_puts(DRI_ABI_VERSION_STR);
    uart_puts("\",\"bist_passed\":");
    uart_put_u32(g_bist_passed);
    uart_puts(",\"bist_total\":");
    uart_put_u32(g_bist_total);
    uart_puts(",\"bist_mask\":");
    uart_put_u32(g_bist_mask);
    uart_puts(",\"flat_bytes\":");
    uart_put_u32(flat_bytes);
    uart_puts(",\"total_bytes\":");
    uart_put_u32(total_bytes);
    uart_puts(",\"ai_intuition_ctl\":\"");
    uart_puts(hex_ai);
    uart_puts("\",\"taint_cap_ctl\":\"");
    uart_puts(hex_taint);
    uart_puts("\",\"cam_r3_status\":\"");
    uart_puts(hex_cam);
    uart_puts("\",\"tsallis_bandpass\":\"");
    uart_puts(hex_ts);
    uart_puts("\",\"star_edge_ctl\":\"");
    uart_puts(hex_star);
    uart_puts("\",\"lcb_65536_digest\":\"");
    uart_puts(hex_lcb);
    uart_puts("\",\"lcb_valid_pairs\":");
    uart_put_u32(g_lcb_valid_pairs);
    uart_puts(",\"lcb_err_pairs\":");
    uart_put_u32(g_lcb_err_pairs);
    uart_puts(",\"lcb_quorum9_mono_veto_ok\":");
    uart_puts(g_lcb_quorum9_ok ? "true" : "false");
    uart_puts(",\"lcb_mac_2bit_ok\":");
    uart_puts(g_lcb_mac_2bit_ok ? "true" : "false");
    uart_puts(",\"lcb_acoustic_ok\":");
    uart_puts(g_lcb_acoustic_ok ? "true" : "false");
    uart_puts(",\"heap_bytes\":0,\"advisory_only\":true,\"clinical_action_authorized\":false,\"cure_claim\":false,\"wet_lab_validation_required\":true,\"sentience_claimed\":false,\"zoe_clone_claimed\":false,\"l5_agi_qualified\":false}\n");

    /* Clean QEMU virt power-off via SiFive Test Finisher */
    SIFIVE_TEST = 0x5555u;
    for (;;) {
        __asm__ __volatile__("wfi");
    }
}
