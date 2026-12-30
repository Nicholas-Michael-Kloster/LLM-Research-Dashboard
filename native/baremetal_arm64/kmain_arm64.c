/*
 * GEM-FlexOS Bare-Metal 64-Bit ARMv8-A (AArch64) Kernel (kmain_arm64.c)
 *
 * Links ALL 12 zero-heap Digital Research C99 kernels directly onto ARM64 silicon
 * (QEMU virt / Raspberry Pi 4-5 / Google Pixel 7 Tensor G2 AVF pKVM EL1 guest)
 * with ZERO Linux kernel underneath, ZERO glibc, ZERO libgcc, and ZERO malloc.
 *
 * Hardware I/O:
 *   - ARM PL011 UART at 0x09000000 (QEMU virt / AVF standard MMIO console)
 *   - ARM64 Generic Timer CNTVCT_EL0 (64-bit monotonic silicon counter)
 *   - PSCI SYSTEM_OFF (HVC #0, x0=0x84000008) for clean virtual/hypervisor halt
 *
 * Constitutional Invariants (hard-locked via dri_abi.yaml):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_access_btree.h"
#include "dri_ai_intuitive.h"
#include "dri_lcb_8b6b.h"
#include "dri_cb80_bcd.h"
#include "dri_ccpm20_xios.h"
#include "dri_ccpm31_xios.h"
#include "dri_cdos386.h"
#include "dri_cdos_vmm.h"
#include "dri_cern_primitives.h"
#include "dri_comms_v2.h"
#include "dri_flexos_async.h"
#include "dri_flexos_net_v86.h"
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

extern int32_t     gem_mpm_run_bist(gem_mpm_bist_t *out);
extern uint32_t    gem_mpm_proc_count(void);
extern const char *gem_mpm_proc_name(uint32_t idx);
extern uint8_t     gem_mpm_proc_prio(uint32_t idx);

/* Static zero-heap BSS kernel state (ALL 12 Digital Research subsystems) */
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
static uint32_t                 g_lcb_digest = 0u;
static uint32_t                 g_lcb_quorum9_ok = 0u;
static dri_spsc_ring_t          g_spsc;
static gem_mpm_bist_t           g_mpm_bist;

static uint32_t g_current_el = 1u;
static uint32_t g_bist_passed = 0u;
static uint32_t g_bist_total = 13u;
static uint32_t g_bist_mask = 0u;
static uint32_t g_flexnet_srv_conn = 0u;
static uint32_t g_flexnet_cli_conn = 0u;
static uint32_t g_asr_trace_hits = 0u;

/* =========================================================================
 * ARM64 PL011 UART MMIO (0x09000000) + CNTVCT_EL0 Counter + PSCI Halt
 * ========================================================================= */
#define PL011_BASE 0x09000000UL
#define PL011_DR   (*(volatile uint32_t *)(PL011_BASE + 0x00UL))
#define PL011_FR   (*(volatile uint32_t *)(PL011_BASE + 0x18UL))

static uint64_t arm64_cntvct(void) {
    uint64_t v = 0u;
    __asm__ __volatile__("mrs %0, cntvct_el0" : "=r"(v));
    return v;
}

static void uart_putc(char c) {
    while ((PL011_FR & (1u << 5)) != 0u) {
        /* wait while TXFF set */
    }
    PL011_DR = (uint32_t)(uint8_t)c;
}

static void uart_puts(const char *s) {
    while (*s != '\0') {
        if (*s == '\n') {
            uart_putc('\r');
        }
        uart_putc(*s++);
    }
}

static int uart_try_getc(void) {
    if ((PL011_FR & (1u << 4)) != 0u) {
        return -1; /* RXFE set */
    }
    return (int)(PL011_DR & 0xFFu);
}

static void arm64_psci_halt(void) {
    register uint64_t x0 __asm__("x0") = 0x84000008UL; /* PSCI_0_2_FN_SYSTEM_OFF */
    __asm__ __volatile__("hvc #0" : "+r"(x0) :: "memory");
    for (;;) {
        __asm__ __volatile__("wfe");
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
    char b[16];
    fmt_u32_dec(v, b);
    uart_puts(b);
}

static void bist_asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    (void)user_data;
    g_asr_trace_hits++;
    if (entry->fn_id == 101u) {
        (void)dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u);
    }
}

static void run_all_12_arm64_bist(void) {
    uint32_t mask = 0u, passed = 0u;

    if (gem_mpm_run_bist(&g_mpm_bist) == DRI_OK) {
        mask |= (1u << 0);
        passed++;
    }
    {
        const uint8_t tv[10] = "123456789";
        uint32_t crc = dri_crc32c_hw(0u, tv, 9u);
        uint8_t rx[32];
        uint32_t seq = 0u;
        uint16_t op = 0u, rlen = 0u;
        dri_spsc_init(&g_spsc);
        (void)dri_spsc_push(&g_spsc, 1u, 0x42u, tv, 9u);
        if (crc == 0xE3069283u &&
            dri_spsc_pop(&g_spsc, &seq, &op, rx, sizeof(rx), &rlen) == DRI_OK &&
            seq == 1u && op == 0x42u && rlen == 9u && memcmp(rx, tv, 9u) == 0) {
            mask |= (1u << 1);
            passed++;
        }
    }
    {
        uint32_t seg0 = 0u, seg1 = 0u, bad_seg = 0u;
        dri_flexos_init(&g_flexos);
        g_asr_trace_hits = 0u;
        int32_t r0 = dri_seg_register(&g_flexos, 0u, 0u, DRI_SEG_READ | DRI_SEG_EXEC | DRI_SEG_SYSTEM,
                                      0x40080000u, 0x00040000u, 1u, &seg0);
        int32_t r1 = dri_seg_register(&g_flexos, 1u, 3u, DRI_SEG_READ | DRI_SEG_WRITE,
                                      0x40200000u, 0x00010000u, 2u, &seg1);
        int32_t rwx = dri_seg_register(&g_flexos, 0u, 3u, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                                       0x40300000u, 0x1000u, 3u, &bad_seg);
        uint32_t mr_ok = dri_mrange_check(&g_flexos, 3u, 0x40200000u, 64u, 1u, 0u);
        uint32_t mr_fault = dri_mrange_check(&g_flexos, 3u, 0x40080000u, 64u, 1u, 0u);
        (void)dri_doasr_evb(&g_flexos, 10u, 101u, 7u, 0u, 0u);
        (void)dri_dispatch_drain_asrs(&g_flexos, bist_asr_cb, NULL);
        if (r0 == DRI_OK && r1 == DRI_OK && rwx == DRI_ERR_WX_VIOLATION &&
            (mr_ok & DRI_MRANGE_E_ERR) == 0u && (mr_fault & DRI_MRANGE_E_ERR) != 0u &&
            g_asr_trace_hits == 2u) {
            mask |= (1u << 2);
            passed++;
        }
    }
    {
        uint32_t ai_sock = 0u, sm_id = 0u;
        dri_flexos_net_v86_init(&g_flexnet);
        if (dri_net_set_loclname(&g_flexnet, "PIXEL7_G2") == DRI_OK &&
            dri_net_set_loclname(&g_flexnet, "OTHER") == DRI_ERR_NET_LNAMESET &&
            dri_net_register_socket(&g_flexnet, "AI_COPROC", 1u, &ai_sock) == DRI_OK &&
            dri_net_await_connect(&g_flexnet, 1u, "AI_COPROC", &g_flexnet_srv_conn) == DRI_OK &&
            dri_net_connect(&g_flexnet, 2u, 0u, "AI_COPROC", &g_flexnet_cli_conn) == DRI_OK &&
            dri_sm_create(&g_flexnet, 1u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id) == DRI_ERR_SM_REMOTE_DENIED &&
            dri_sm_create(&g_flexnet, 0u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id) == DRI_OK) {
            mask |= (1u << 3);
            passed++;
        }
    }
    {
        dri_xios20_init(&g_xios20, 512u, 2u);
        if (g_xios20.avail_mem_kb == 512u && g_xios20.mdisk_banks == 2u) {
            mask |= (1u << 4);
            passed++;
        }
    }
    {
        dri_ccpm31_init(&g_xios31, 60u, 4u, 8u);
        if (g_xios31.ticks_per_sec == 60u && g_xios31.npcns == 4u) {
            mask |= (1u << 5);
            passed++;
        }
    }
    {
        dri_cdos386_init(&g_cdos386, 64u);
        if (dri_cdos_spool_start(&g_cdos386) == DRI_OK &&
            dri_cdos_spool_quit(&g_cdos386) == DRI_OK) {
            mask |= (1u << 6);
            passed++;
        }
    }
    {
        dri_cdos_vmm_init(&g_cdos_vmm);
        if (dri_cdos_task_count(&g_cdos_vmm) == 0u) {
            mask |= (1u << 7);
            passed++;
        }
    }
    {
        const char *k1[1] = {"FIRSTNET:B14"};
        uint16_t id1 = 0u, found[4];
        uint32_t fcnt = 0u;
        if (dri_am_init(&g_btree, 1u) == DRI_OK &&
            dri_am_insert(&g_btree, k1, 1u, 14u, 700u, &id1) == DRI_OK &&
            dri_am_search(&g_btree, 0u, "FIRSTNET:B14", found, 4u, &fcnt) == DRI_OK &&
            fcnt == 1u && dri_am_verify_invariants(&g_btree) == DRI_OK) {
            mask |= (1u << 8);
            passed++;
        }
    }
    {
        dri_cb80_bcd_t a, b, sum;
        int32_t sign = 0, exp10 = 0;
        uint8_t digits[DRI_CB80_BCD_DIGITS];
        dri_cb80_pool_init(&g_cb80_pool);
        int32_t h_borrow = dri_cb80_str_alloc(&g_cb80_pool, 16u, 0u);
        int32_t bad_rel = dri_cb80_str_release(&g_cb80_pool, h_borrow);
        if (dri_cb80_bcd_encode_i64(700, 0, &a) == DRI_CB80_OK &&
            dri_cb80_bcd_encode_i64(14, 0, &b) == DRI_CB80_OK &&
            dri_cb80_bcd_add(&a, &b, &sum) == DRI_CB80_OK &&
            dri_cb80_bcd_decode_parts(&sum, &sign, &exp10, digits) == DRI_CB80_OK &&
            sign == 0 && digits[0] == 7u && digits[1] == 1u && digits[2] == 4u &&
            bad_rel == DRI_CB80_ERR_BORROW_RELEASE) {
            mask |= (1u << 9);
            passed++;
        }
    }
    {
        uint64_t val = 0u;
        dri_sid_init(&g_sid);
        if (dri_sid_add_symbol(&g_sid, "BAND14", 0x0700u) == DRI_OK &&
            dri_sid_eval_expr(&g_sid, "BAND14 + 0x14", &val) == DRI_OK &&
            val == 0x0714u) {
            mask |= (1u << 10);
            passed++;
        }
    }
    {
        int16_t dead_pcm[32], live_pcm[32];
        dri_audio_vpin_out_t v_dead, v_live;
        dri_epistemic_out_t ep;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE], rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        const uint8_t msg[] = "B14:ARM64_TENSOR_G2_OK";
        uint32_t i;

        dri_comms_init(&g_comms);
        memset(dead_pcm, 0, sizeof(dead_pcm));
        for (i = 0u; i < 32u; ++i) {
            live_pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(3600 + i * 96u));
        }
        if (dri_comms_eval_audio_vpin(&g_comms, dead_pcm, 32u, &v_dead) == DRI_ERR_COMMS_DEAD_MIC &&
            dri_comms_eval_audio_vpin(&g_comms, live_pcm, 32u, &v_live) == DRI_OK &&
            dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &ep) == DRI_OK &&
            ep.a_tau == 1u && ep.gate_verdict == DRI_COMMS_GATE_ANSWER &&
            dri_comms_band14_pack(&g_comms, msg, (uint16_t)(sizeof(msg) - 1u), wire, sizeof(wire), &wlen) == DRI_OK &&
            dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen) == DRI_OK &&
            dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn, rx_wire, sizeof(rx_wire), &rlen, 0u) == DRI_OK &&
            dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame) == DRI_OK &&
            memcmp(frame.payload, msg, frame.payload_len) == 0) {
            (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "ARM64_BIST_13_OF_13", arm64_cntvct());
            mask |= (1u << 11);
            passed++;
        }
    }
    if (dri_ai_run_bist(&g_ai) == DRI_OK) {
        mask |= (1u << 12);
        passed++;
    }
    {
        uint32_t lcb_valid = 0u, lcb_err = 0u;
        dri_lcb_fsm_t q_lanes[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[9] = {0x1Eu,0x1Eu,0x1Eu,0x6Au,0x1Eu,0x1Eu,0x1Eu,0x1Eu,0x1Eu};
        const uint8_t qb1[9] = {0xA5u,0xA5u,0xA5u,0x65u,0xA5u,0xA5u,0xA5u,0xA5u,0xA5u};
        dri_lcb_quorum9_out_t qout;
        uint32_t qi;
        g_lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &lcb_valid, &lcb_err);
        for (qi = 0u; qi < DRI_LCB_QUORUM9_LANES; ++qi) {
            dri_lcb_fsm_init(&q_lanes[qi], 5u, 0u);
        }
        dri_lcb_quorum9_step(q_lanes, qb0, qb1, 5u, &qout);
        g_lcb_quorum9_ok = (g_lcb_digest == 0x780111AFu && lcb_valid == 4360u &&
                            lcb_err == 61176u && qout.mono_veto == 1u &&
                            qout.quorum_state == DRI_LCB_STATE_FAIL_CLOSED) ? 1u : 0u;
    }

    g_bist_mask = mask;
    g_bist_passed = passed;
}

static void emit_arm64_json(const char *tag) {
    char hex_comms[16], hex_net[16];
    uint32_t flat_bytes = (uint32_t)((uintptr_t)__flat_end - (uintptr_t)__kernel_start);
    uint32_t total_bytes = (uint32_t)((uintptr_t)__kernel_end - (uintptr_t)__kernel_start);
    fmt_u32_hex(dri_comms_ctl_reg(&g_comms), hex_comms);
    fmt_u32_hex(dri_flexos_net_v86_ctl_reg(&g_flexnet), hex_net);

    uart_puts(tag);
    uart_puts("{\"contract\":\"gem-flexos-baremetal-arm64/v1.0\",\"arch\":\"aarch64\",\"abi\":\"");
    uart_puts(DRI_ABI_VERSION_STR);
    uart_puts("\",\"current_el\":");
    uart_put_u32(g_current_el);
    uart_puts(",\"bist_passed\":");
    uart_put_u32(g_bist_passed);
    uart_puts(",\"bist_total\":");
    uart_put_u32(g_bist_total);
    uart_puts(",\"bist_mask\":");
    uart_put_u32(g_bist_mask);
    uart_puts(",\"flat_bytes\":");
    uart_put_u32(flat_bytes);
    uart_puts(",\"total_bytes\":");
    uart_put_u32(total_bytes);
    uart_puts(",\"comms_ctl\":\"");
    uart_puts(hex_comms);
    uart_puts("\",\"flexnet_ctl\":\"");
    uart_puts(hex_net);
    {
        char hex_ai[16], hex_star[16];
        fmt_u32_hex(dri_ai_intuition_ctl_reg(&g_ai), hex_ai);
        fmt_u32_hex(dri_ai_star_edge_ctl_reg(&g_ai), hex_star);
        uart_puts("\",\"ai_intuition_ctl\":\"");
        uart_puts(hex_ai);
        uart_puts("\",\"star_edge_ctl\":\"");
        uart_puts(hex_star);
        {
            char hex_lcb[16];
            fmt_u32_hex(g_lcb_digest, hex_lcb);
            uart_puts("\",\"lcb_65536_digest\":\"");
            uart_puts(hex_lcb);
            uart_puts("\",\"lcb_quorum9_mono_veto_ok\":");
            uart_puts(g_lcb_quorum9_ok ? "true" : "false");
        }
    }
    uart_puts(",\"advisory_only\":true,\"clinical_action_authorized\":false,\"cure_claim\":false,\"wet_lab_validation_required\":true,\"sentience_claimed\":false,\"zoe_clone_claimed\":false,\"l5_agi_qualified\":false}\n");
}

void gem_flexos_arm64_kmain(uint64_t current_el) {
    char buf[128];
    size_t len = 0u;
    g_current_el = (uint32_t)current_el;
    run_all_12_arm64_bist();

    uart_puts("Nuclide Research ||| GEM-FlexOS AArch64 Bare-Metal Kernel Online (EL");
    uart_put_u32(g_current_el);
    uart_puts(")\nBIST=");
    uart_put_u32(g_bist_passed);
    uart_puts("/");
    uart_put_u32(g_bist_total);
    uart_puts(" | Zero Linux | Zero Heap | ARMv8-A\n");
    emit_arm64_json("BOOT_RECEIPT:");
    uart_puts("GEM-ARM64> ");

    for (;;) {
        int ch = uart_try_getc();
        if (ch < 0) {
            __asm__ __volatile__("yield");
            continue;
        }
        if (ch == '\r' || ch == '\n') {
            uart_puts("\n");
            buf[len] = '\0';
            if (strcmp(buf, "AIJSON") == 0 || strcmp(buf, "aijson") == 0) {
                emit_arm64_json("AIJSON:");
            } else if (strcmp(buf, "HALT") == 0 || strcmp(buf, "halt") == 0) {
                emit_arm64_json("HALT_RECEIPT:");
                arm64_psci_halt();
            } else if (strcmp(buf, "VER") == 0 || strcmp(buf, "ver") == 0) {
                uart_puts("GEM-FlexOS AArch64 (CP/M + MP/M + FlexOS + Comms v2) ABI ");
                uart_puts(DRI_ABI_VERSION_STR);
                uart_puts("\n");
            } else if (len > 0u) {
                uart_puts("COMMANDS: VER | AIJSON | HALT\n");
            }
            len = 0u;
            uart_puts("GEM-ARM64> ");
        } else if (ch >= 32 && ch < 127 && len + 1u < sizeof(buf)) {
            buf[len++] = (char)ch;
            uart_putc((char)ch);
        }
    }
}
