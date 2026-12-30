/*
 * Nuclide Research ||| - GEM Core-47 (C47) Freestanding WebAssembly Silicon Kernel
 *
 * Compiles ALL 12 zero-heap Digital Research C99 kernels directly into a
 * zero-import, zero-libc, zero-heap freestanding wasm32 binary (< 64 KiB:
 * C47 < C64) for native Apple A16 Bionic JSC/OMG execution on Commodore64
 * (iPhone 15, iPhone15,4, t8120) and any standards-compliant WASM engine.
 *
 * Subsystems linked (12/12 Power-On BIST):
 *   0. March BIST + MP/M II Scheduler & Wupper Ring  (dri_kernel.c / mpm_bridge.c)
 *   1. CERN Castagnoli CRC-32C + SPSC Ring           (dri_cern_primitives.c)
 *   2. FlexOS 386 ISR->ASR + NEXTASR + PL0/PL3 W^X   (dri_flexos_async.c)
 *   3. FlexOS FlexNet NET: + sm: mid==0 Firewall     (dri_flexos_net_v86.c)
 *   4. Concurrent CP/M-86 2.0 XIOS                   (dri_ccpm20_xios.c)
 *   5. Concurrent CP/M-86 3.1 XIOS                   (dri_ccpm31_xios.c)
 *   6. Concurrent DOS 386 Memory / Spooler           (dri_cdos386.c)
 *   7. Concurrent DOS 386 VMM                        (dri_cdos_vmm.c)
 *   8. Access Manager Keyed B+ Tree + MP/M Locks     (dri_access_btree.c)
 *   9. CB-80 / CB-86 14-Digit BCD + Borrow Guard     (dri_cb80_bcd.c)
 *  10. SID Symbolic Pass-Point Debugger              (dri_sid_debug.c)
 *  11. Pillar 16 GEM Comms v2 + Audio VPIN + Band 14 (dri_comms_v2.c)
 *
 * Constitutional Invariants (hard-locked via dri_abi.yaml):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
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
#include "dri_sid_debug.h"

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define WASM_EXPORT(name) __attribute__((export_name(name)))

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
extern uint64_t    gem_rdtsc(void);

/* =========================================================================
 * Static Zero-Heap BSS Kernel State (ALL 12 Digital Research Subsystems)
 * ========================================================================= */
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
static uint32_t g_bist_total = 12u;
static uint32_t g_bist_mask = 0u;
static uint32_t g_flexnet_srv_conn = 0u;
static uint32_t g_flexnet_cli_conn = 0u;
static uint32_t g_asr_trace_hits = 0u;
static uint32_t g_last_bench_crc = 0u;
static uint32_t g_last_pcm_rms = 0u;
static uint32_t g_last_pcm_score = 0u;
static uint32_t g_last_pcm_veto = 0u;
static int32_t  g_last_pcm_rc = 0;
static uint32_t g_lcb_digest = 0u;
static uint32_t g_lcb_valid_pairs = 0u;
static uint32_t g_lcb_err_pairs = 0u;
static uint32_t g_lcb_quorum9_ok = 0u;
static uint32_t g_lcb_mac_2bit_ok = 0u;

/* Static zero-heap I/O planes shared with Apple Silicon host UI */
#define CORE47_IN_CAP   256u
#define CORE47_OUT_CAP  4096u
#define CORE47_JSON_CAP 2048u
#define CORE47_PCM_CAP  1024u

static char    g_in_buf[CORE47_IN_CAP];
static char    g_out_buf[CORE47_OUT_CAP];
static uint32_t g_out_len = 0u;
static char    g_json_buf[CORE47_JSON_CAP];
static uint32_t g_json_len = 0u;
static int16_t g_pcm_buf[CORE47_PCM_CAP];

/* =========================================================================
 * Bounded Static String / Integer Formatting Helpers
 * ========================================================================= */
typedef struct {
    char    *buf;
    uint32_t cap;
    uint32_t len;
} str_sink_t;

static void sink_reset(str_sink_t *s, char *buf, uint32_t cap) {
    s->buf = buf;
    s->cap = cap;
    s->len = 0u;
    if (cap > 0u) {
        buf[0] = '\0';
    }
}

static void sink_putc(str_sink_t *s, char c) {
    if (s->len + 1u < s->cap) {
        s->buf[s->len++] = c;
        s->buf[s->len] = '\0';
    }
}

static void sink_puts(str_sink_t *s, const char *str) {
    if (str == NULL) {
        return;
    }
    while (*str != '\0') {
        sink_putc(s, *str++);
    }
}

static void sink_put_u32(str_sink_t *s, uint32_t v) {
    char tmp[16];
    uint32_t n = 0u;
    uint32_t i;
    if (v == 0u) {
        sink_putc(s, '0');
        return;
    }
    while (v > 0u) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    for (i = 0u; i < n; ++i) {
        sink_putc(s, tmp[n - 1u - i]);
    }
}

static void sink_put_i32(str_sink_t *s, int32_t v) {
    if (v < 0) {
        sink_putc(s, '-');
        sink_put_u32(s, (uint32_t)(-(int64_t)v));
    } else {
        sink_put_u32(s, (uint32_t)v);
    }
}

static void sink_put_hex(str_sink_t *s, uint32_t v) {
    static const char hex[] = "0123456789ABCDEF";
    int i;
    sink_puts(s, "0x");
    for (i = 0; i < 8; ++i) {
        sink_putc(s, hex[(v >> (unsigned)(28 - i * 4)) & 0xFu]);
    }
}

static int starts_with(const char *s, const char *prefix) {
    while (*prefix != '\0') {
        if (*s != *prefix) {
            return 0;
        }
        s++;
        prefix++;
    }
    return 1;
}

static void uppercase_in_place(char *s) {
    while (*s != '\0') {
        if (*s >= 'a' && *s <= 'z') {
            *s = (char)(*s - ('a' - 'A'));
        }
        s++;
    }
}

/* =========================================================================
 * FlexOS ASR Callback & 12-Subsystem Silicon Power-On BIST
 * ========================================================================= */
static void bist_asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    (void)user_data;
    g_asr_trace_hits++;
    if (entry->fn_id == 101u) {
        (void)dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u);
    }
}

static void run_all_12_subsystems_bist(void) {
    uint32_t mask = 0u;
    uint32_t passed = 0u;

    /* [Bit 0] March BIST + MP/M II Kernel + Wupper Ring */
    if (gem_mpm_run_bist(&g_mpm_bist) == DRI_OK) {
        mask |= (1u << 0);
        passed++;
    }

    /* [Bit 1] CERN Primitives: Castagnoli CRC-32C + SPSC Ring */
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

    /* [Bit 2] FlexOS 386 ISR->ASR + NEXTASR + PL0/PL3 W^X mrange() */
    {
        uint32_t seg0 = 0u, seg1 = 0u, bad_seg = 0u;
        uint32_t mr_ok, mr_fault;
        dri_flexos_init(&g_flexos);
        g_asr_trace_hits = 0u;
        int32_t r0 = dri_seg_register(&g_flexos, 0u, 0u, DRI_SEG_READ | DRI_SEG_EXEC | DRI_SEG_SYSTEM,
                                      0x00100000u, 0x00040000u, 1u, &seg0);
        int32_t r1 = dri_seg_register(&g_flexos, 1u, 3u, DRI_SEG_READ | DRI_SEG_WRITE,
                                      0x00200000u, 0x00010000u, 2u, &seg1);
        int32_t rwx = dri_seg_register(&g_flexos, 0u, 3u, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                                       0x00300000u, 0x1000u, 3u, &bad_seg);
        mr_ok = dri_mrange_check(&g_flexos, 3u, 0x00200000u, 64u, 1u, 0u);
        mr_fault = dri_mrange_check(&g_flexos, 3u, 0x00100000u, 64u, 1u, 0u);
        (void)dri_doasr_evb(&g_flexos, 10u, 101u, 7u, 0u, 0u);
        (void)dri_dispatch_drain_asrs(&g_flexos, bist_asr_cb, NULL);
        if (r0 == DRI_OK && r1 == DRI_OK && rwx == DRI_ERR_WX_VIOLATION &&
            (mr_ok & DRI_MRANGE_E_ERR) == 0u && (mr_fault & DRI_MRANGE_E_ERR) != 0u &&
            g_asr_trace_hits == 2u) {
            mask |= (1u << 2);
            passed++;
        }
    }

    /* [Bit 3] FlexOS FlexNet NET: + sm: mid==0 Firewall */
    {
        uint32_t ai_sock = 0u, sm_id = 0u;
        dri_flexos_net_v86_init(&g_flexnet);
        if (dri_net_set_loclname(&g_flexnet, "COMMODORE64") == DRI_OK &&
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

    /* [Bit 4] Concurrent CP/M-86 2.0 XIOS */
    {
        dri_xios20_init(&g_xios20, 512u, 2u);
        if (g_xios20.avail_mem_kb == 512u && g_xios20.mdisk_banks == 2u) {
            mask |= (1u << 4);
            passed++;
        }
    }

    /* [Bit 5] Concurrent CP/M-86 3.1 XIOS */
    {
        dri_ccpm31_init(&g_xios31, 60u, 4u, 8u);
        if (g_xios31.ticks_per_sec == 60u && g_xios31.npcns == 4u) {
            mask |= (1u << 5);
            passed++;
        }
    }

    /* [Bit 6] Concurrent DOS 386 Memory / Spooler */
    {
        dri_cdos386_init(&g_cdos386, 64u);
        if (dri_cdos_spool_start(&g_cdos386) == DRI_OK &&
            dri_cdos_spool_quit(&g_cdos386) == DRI_OK) {
            mask |= (1u << 6);
            passed++;
        }
    }

    /* [Bit 7] Concurrent DOS 386 VMM */
    {
        dri_cdos_vmm_init(&g_cdos_vmm);
        if (dri_cdos_task_count(&g_cdos_vmm) == 0u) {
            mask |= (1u << 7);
            passed++;
        }
    }

    /* [Bit 8] Access Manager Keyed B+ Tree + MP/M II Exclusive Lock */
    {
        const char *k1[1] = {"FIRSTNET:B14"};
        const char *k2[1] = {"ZOE:CONSTITUTION"};
        uint16_t id1 = 0u, id2 = 0u;
        uint16_t found[4];
        uint32_t fcnt = 0u;
        if (dri_am_init(&g_btree, 1u) == DRI_OK &&
            dri_am_insert(&g_btree, k1, 1u, 14u, 700u, &id1) == DRI_OK &&
            dri_am_insert(&g_btree, k2, 1u, 1u, 0u, &id2) == DRI_OK &&
            dri_am_search(&g_btree, 0u, "FIRSTNET:B14", found, 4u, &fcnt) == DRI_OK &&
            fcnt == 1u && found[0] == id1 &&
            dri_am_verify_invariants(&g_btree) == DRI_OK) {
            mask |= (1u << 8);
            passed++;
        }
    }

    /* [Bit 9] CB-80 / CB-86 14-Digit BCD + Borrow-Check String Pool */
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

    /* [Bit 10] SID Symbolic & Pass-Point Debugger */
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

    /* [Bit 11] Pillar 16 GEM Comms v2 + Audio VPIN + Q15 Gate + Band 14 over FlexNet */
    {
        int16_t dead_pcm[32];
        int16_t live_pcm[32];
        dri_audio_vpin_out_t v_dead, v_live;
        dri_epistemic_out_t ep;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint8_t rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        const uint8_t msg[] = "B14:COMMODORE64_A16_OK";
        uint32_t i;

        dri_comms_init(&g_comms);
        memset(dead_pcm, 0, sizeof(dead_pcm));
        for (i = 0u; i < 32u; ++i) {
            live_pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(3600 + i * 96u));
        }

        int32_t rc_dead = dri_comms_eval_audio_vpin(&g_comms, dead_pcm, 32u, &v_dead);
        int32_t rc_live = dri_comms_eval_audio_vpin(&g_comms, live_pcm, 32u, &v_live);
        int32_t rc_ep   = dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &ep);
        int32_t rc_lb1  = dri_comms_check_loopback_host(&g_comms, "127.0.0.1");
        int32_t rc_lb0  = dri_comms_check_loopback_host(&g_comms, "10.0.0.99");
        int32_t rc_pk   = dri_comms_band14_pack(&g_comms, msg, (uint16_t)(sizeof(msg) - 1u),
                                                wire, sizeof(wire), &wlen);
        int32_t rc_tx   = dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen);
        int32_t rc_rx   = dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn,
                                             rx_wire, sizeof(rx_wire), &rlen, 0u);
        int32_t rc_up   = dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame);
        (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "COMMODORE64_BIST_12_OF_12", gem_rdtsc());

        if (rc_dead == DRI_ERR_COMMS_DEAD_MIC && v_dead.dead_mic_veto == 1u &&
            rc_live == DRI_OK && v_live.dead_mic_veto == 0u &&
            rc_ep == DRI_OK && ep.a_tau == 1u && ep.gate_verdict == DRI_COMMS_GATE_ANSWER &&
            rc_lb1 == DRI_OK && rc_lb0 == DRI_ERR_COMMS_NON_LOOPBACK &&
            rc_pk == DRI_OK && rc_tx == DRI_OK && rc_rx == DRI_OK && rc_up == DRI_OK &&
            frame.payload_len == (uint16_t)(sizeof(msg) - 1u) &&
            memcmp(frame.payload, msg, frame.payload_len) == 0) {
            mask |= (1u << 11);
            passed++;
        }
    }

    g_bist_mask = mask;
    g_bist_passed = passed;

    /* Run Layer 2/6/MAC LCB 8b/6b exhaustive + quorum9 + 2-bit MAC self-test */
    {
        uint32_t lcb_valid = 0u, lcb_err = 0u, qi;
        dri_lcb_fsm_t q_lanes[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[DRI_LCB_QUORUM9_LANES] = {0x1Eu, 0x1Eu, 0x1Eu, 0x6Au, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu};
        const uint8_t qb1[DRI_LCB_QUORUM9_LANES] = {0xA5u, 0xA5u, 0xA5u, 0x65u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u};
        dri_lcb_quorum9_out_t qout;
        dri_lcb_fsm_t mac_fsm;
        uint8_t mb0 = 0u, mb1 = 0u;
        dri_lcb_mac_out_t mout;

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

        dri_lcb_fsm_init(&mac_fsm, 5u, 0u);
        dri_lcb_mac_encode_pair(0x47u, 0x55u, 1u, &mb0, &mb1);
        dri_lcb_mac_verify_step(&mac_fsm, 0x6Au, 0x55u, mb0, mb1, 1u, &mout);
        g_lcb_mac_2bit_ok = (mout.mac_ok == 0u && mout.alias_caught == 1u &&
                             mout.step.next_state == DRI_LCB_STATE_FAIL_CLOSED &&
                             mout.step.cap_mask == 0x00u) ? 1u : 0u;
    }
}

static void write_state_json_to(str_sink_t *s) {
    sink_puts(s, "{\"contract\":\"gem-core47-commodore64/v1.0\",\"abi\":\"");
    sink_puts(s, DRI_ABI_VERSION_STR);
    sink_puts(s, "\",\"target\":\"Commodore64-A16-Bionic-WASM\",\"node\":\"COMMODORE64\",\"bist_passed\":");
    sink_put_u32(s, g_bist_passed);
    sink_puts(s, ",\"bist_total\":");
    sink_put_u32(s, g_bist_total);
    sink_puts(s, ",\"bist_mask\":");
    sink_put_u32(s, g_bist_mask);
    sink_puts(s, ",\"procs\":");
    sink_put_u32(s, gem_mpm_proc_count());
    sink_puts(s, ",\"comms_state\":\"");
    sink_puts(s, dri_comms_state_name(g_comms.state));
    sink_puts(s, "\",\"comms_pre_state\":\"");
    sink_puts(s, dri_comms_state_name(g_comms.pre_state));
    sink_puts(s, "\",\"comms_gate\":\"");
    sink_puts(s, dri_comms_gate_name(g_comms.last_gate_verdict));
    sink_puts(s, "\",\"a_tau\":");
    sink_put_u32(s, g_comms.last_a_tau);
    sink_puts(s, ",\"phi4_q15\":");
    sink_put_u32(s, g_comms.last_phi4_q15);
    sink_puts(s, ",\"dead_mic_veto\":");
    sink_puts(s, g_comms.dead_mic_tripped ? "true" : "false");
    sink_puts(s, ",\"preempt_count\":");
    sink_put_u32(s, g_comms.preempt_count);
    sink_puts(s, ",\"band14_tx\":");
    sink_put_u32(s, g_comms.band14_tx_count);
    sink_puts(s, ",\"ledger_count\":");
    sink_put_u32(s, g_comms.ledger_count);
    sink_puts(s, ",\"comms_ctl\":\"");
    sink_put_hex(s, dri_comms_ctl_reg(&g_comms));
    sink_puts(s, "\",\"net_ctl\":\"");
    sink_put_hex(s, dri_flexos_net_v86_ctl_reg(&g_flexnet));
    sink_puts(s, "\",\"ledger_chain_crc32c\":\"");
    sink_put_hex(s, g_comms.ledger_chain_crc32c);
    sink_puts(s, "\",\"bench_crc32c\":\"");
    sink_put_hex(s, g_last_bench_crc);
    sink_puts(s, "\",\"pcm_rms_q15\":");
    sink_put_u32(s, g_last_pcm_rms);
    sink_puts(s, ",\"pcm_score_permille\":");
    sink_put_u32(s, g_last_pcm_score);
    sink_puts(s, ",\"pcm_veto\":");
    sink_puts(s, g_last_pcm_veto ? "true" : "false");
    sink_puts(s, ",\"pcm_rc\":");
    sink_put_i32(s, g_last_pcm_rc);
    sink_puts(s, ",\"lcb_65536_digest\":\"");
    sink_put_hex(s, g_lcb_digest);
    sink_puts(s, "\",\"lcb_valid_pairs\":");
    sink_put_u32(s, g_lcb_valid_pairs);
    sink_puts(s, ",\"lcb_err_pairs\":");
    sink_put_u32(s, g_lcb_err_pairs);
    sink_puts(s, ",\"lcb_quorum9_mono_veto_ok\":");
    sink_puts(s, g_lcb_quorum9_ok ? "true" : "false");
    sink_puts(s, ",\"lcb_mac_2bit_ok\":");
    sink_puts(s, g_lcb_mac_2bit_ok ? "true" : "false");
    sink_puts(s, ",\"heap_bytes\":0,\"advisory_only\":true,\"clinical_action_authorized\":false,\"cure_claim\":false,\"wet_lab_validation_required\":true,\"sentience_claimed\":false,\"zoe_clone_claimed\":false,\"l5_agi_qualified\":false}");
}

static void refresh_json_plane(void) {
    str_sink_t s;
    sink_reset(&s, g_json_buf, CORE47_JSON_CAP);
    write_state_json_to(&s);
    g_json_len = s.len;
}

/* =========================================================================
 * Exported Zero-Heap Silicon ABI
 * ========================================================================= */
WASM_EXPORT("core47_in_buf")
uint32_t core47_in_buf(void) {
    return (uint32_t)(uintptr_t)g_in_buf;
}

WASM_EXPORT("core47_out_buf")
uint32_t core47_out_buf(void) {
    return (uint32_t)(uintptr_t)g_out_buf;
}

WASM_EXPORT("core47_out_len")
uint32_t core47_out_len(void) {
    return g_out_len;
}

WASM_EXPORT("core47_json_buf")
uint32_t core47_json_buf(void) {
    return (uint32_t)(uintptr_t)g_json_buf;
}

WASM_EXPORT("core47_json_len")
uint32_t core47_json_len(void) {
    return g_json_len;
}

WASM_EXPORT("core47_pcm_buf")
uint32_t core47_pcm_buf(void) {
    return (uint32_t)(uintptr_t)g_pcm_buf;
}

WASM_EXPORT("core47_pcm_cap")
uint32_t core47_pcm_cap(void) {
    return CORE47_PCM_CAP;
}

WASM_EXPORT("core47_bist_passed")
uint32_t core47_bist_passed(void) {
    return g_bist_passed;
}

WASM_EXPORT("core47_bist_mask")
uint32_t core47_bist_mask(void) {
    return g_bist_mask;
}

WASM_EXPORT("core47_ai_bist")
int32_t core47_ai_bist(void) {
    return dri_ai_run_bist(&g_ai);
}

WASM_EXPORT("core47_lcb_65536_digest")
uint32_t core47_lcb_65536_digest(void) {
    uint32_t valid = 0u, err = 0u;
    g_lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &valid, &err);
    g_lcb_valid_pairs = valid;
    g_lcb_err_pairs = err;
    return g_lcb_digest;
}

WASM_EXPORT("core47_lcb_valid_pairs")
uint32_t core47_lcb_valid_pairs(void) {
    return g_lcb_valid_pairs;
}

WASM_EXPORT("core47_lcb_quorum9_ok")
uint32_t core47_lcb_quorum9_ok(void) {
    return g_lcb_quorum9_ok;
}

WASM_EXPORT("core47_lcb_mac_2bit_ok")
uint32_t core47_lcb_mac_2bit_ok(void) {
    return g_lcb_mac_2bit_ok;
}

WASM_EXPORT("core47_ai_lockstep_crc")
uint32_t core47_ai_lockstep_crc(void) {
    uint32_t crc = 0x47C47A1u;
    uint32_t seed = 0x20261229u;
    uint32_t i;
    for (i = 0u; i < 256u; ++i) {
        int16_t q[4];
        dri_ai_intuition_out_t aout;
        uint8_t buf[12];
        int k;
        for (k = 0; k < 4; ++k) {
            seed = seed * 1664525u + 1013904223u;
            q[k] = (int16_t)(seed & 0x7FFFu);
        }
        (void)dri_ai_capped_tsallis_q15(q, 4u, 3932u, 16384u, 8192u, 23593u, &aout);
        buf[0] = (uint8_t)(aout.a_tau & 0xFFu);
        buf[1] = aout.route_verdict;
        buf[2] = aout.tail_leak_zero;
        buf[3] = aout.wide_cluster_veto;
        buf[4] = (uint8_t)(aout.phi4_q15 & 0xFFu);
        buf[5] = (uint8_t)(aout.phi4_q15 >> 8);
        buf[6] = (uint8_t)(aout.k_band_q15 & 0xFFu);
        buf[7] = (uint8_t)(aout.k_band_q15 >> 8);
        buf[8] = (uint8_t)(aout.probs_q15[0] & 0xFFu);
        buf[9] = (uint8_t)(aout.probs_q15[0] >> 8);
        buf[10] = (uint8_t)(aout.sister_fork_mask & 0xFFu);
        buf[11] = (uint8_t)(aout.sister_fork_mask >> 8);
        crc = dri_crc32c_hw(crc, buf, sizeof(buf));
    }
    return crc;
}

WASM_EXPORT("core47_bench_100k")
uint32_t core47_bench_100k(void) {
    const uint16_t p_sharp[4] = {29490u, 1638u, 1000u, 639u};
    const uint16_t p_split[4] = {16384u, 16384u, 0u, 0u};
    uint32_t crc = 0x47454D31u;
    uint32_t sharp_n = 0u;
    uint32_t split_n = 0u;
    uint32_t i;

    for (i = 0u; i < 100000u; ++i) {
        const uint16_t *p = (i & 1u) ? p_sharp : p_split;
        uint32_t a_tau = (uint32_t)(p[0] > 3932u) + (uint32_t)(p[1] > 3932u) +
                         (uint32_t)(p[2] > 3932u) + (uint32_t)(p[3] > 3932u);
        crc = dri_crc32c_hw(crc, (const uint8_t *)p, 8u);
        if (a_tau == 1u) {
            sharp_n++;
        } else {
            split_n++;
        }
    }
    /* Mix exact gate counts into final Castagnoli check so dead-code elimination is impossible */
    {
        uint32_t tail[2];
        tail[0] = sharp_n;
        tail[1] = split_n;
        crc = dri_crc32c_hw(crc, (const uint8_t *)tail, sizeof(tail));
    }
    g_last_bench_crc = crc;
    refresh_json_plane();
    return crc;
}

WASM_EXPORT("core47_init")
uint32_t core47_init(void) {
    str_sink_t out;
    run_all_12_subsystems_bist();
    refresh_json_plane();

    sink_reset(&out, g_out_buf, CORE47_OUT_CAP);
    sink_puts(&out, "Nuclide Research ||| GEM Core-47 (C47) Silicon Kernel Online [Commodore64]\n");
    sink_puts(&out, "BIST=");
    sink_put_u32(&out, g_bist_passed);
    sink_puts(&out, "/");
    sink_put_u32(&out, g_bist_total);
    sink_puts(&out, " (mask=");
    sink_put_hex(&out, g_bist_mask);
    sink_puts(&out, ") | Zero Libc | Zero Heap | C47 < C64 | ABI ");
    sink_puts(&out, DRI_ABI_VERSION_STR);
    sink_puts(&out, "\nBOOT_RECEIPT:");
    write_state_json_to(&out);
    sink_puts(&out, "\n");
    g_out_len = out.len;
    return g_bist_passed;
}

WASM_EXPORT("core47_eval_live_pcm")
int32_t core47_eval_live_pcm(uint32_t n_samples) {
    dri_audio_vpin_out_t vout;
    str_sink_t out;
    uint32_t n = n_samples;
    if (n == 0u) {
        n = 32u;
    }
    if (n > CORE47_PCM_CAP) {
        n = CORE47_PCM_CAP;
    }
    int32_t rc = dri_comms_eval_audio_vpin(&g_comms, g_pcm_buf, (size_t)n, &vout);
    g_last_pcm_rms = vout.rms_q15;
    g_last_pcm_score = vout.vpin_dead_score_permille;
    g_last_pcm_veto = vout.dead_mic_veto;
    g_last_pcm_rc = rc;
    refresh_json_plane();

    sink_reset(&out, g_out_buf, CORE47_OUT_CAP);
    sink_puts(&out, "MIC_VPIN: samples=");
    sink_put_u32(&out, n);
    sink_puts(&out, " rms=");
    sink_put_u32(&out, vout.rms_q15);
    sink_puts(&out, " peak=");
    sink_put_u32(&out, vout.peak_abs);
    sink_puts(&out, " score=");
    sink_put_u32(&out, vout.vpin_dead_score_permille);
    sink_puts(&out, " veto=");
    sink_put_u32(&out, vout.dead_mic_veto);
    sink_puts(&out, " rc=");
    sink_put_i32(&out, rc);
    sink_puts(&out, "\n");
    g_out_len = out.len;
    return rc;
}

WASM_EXPORT("core47_exec_cmd")
uint32_t core47_exec_cmd(uint32_t len) {
    char line[CORE47_IN_CAP];
    char cmd[CORE47_IN_CAP];
    str_sink_t out;
    uint32_t n = len;

    if (n >= CORE47_IN_CAP) {
        n = CORE47_IN_CAP - 1u;
    }
    memcpy(line, g_in_buf, (size_t)n);
    line[n] = '\0';
    while (n > 0u && (line[n - 1u] == ' ' || line[n - 1u] == '\t' ||
                      line[n - 1u] == '\r' || line[n - 1u] == '\n')) {
        line[--n] = '\0';
    }

    memcpy(cmd, line, (size_t)n + 1u);
    uppercase_in_place(cmd);
    sink_reset(&out, g_out_buf, CORE47_OUT_CAP);

    if (n == 0u) {
        g_out_len = 0u;
        return 0u;
    }

    if (strcmp(cmd, "HELP") == 0) {
        sink_puts(&out, "COMMANDS: HELP | VER | BIST | PROCS | BENCH | AIJSON | PREEMPT\n");
        sink_puts(&out, "  COMMS MIC|SUBMIT|TRANSCRIPT|REPLY|SPEAK|DONE|ERROR|PREEMPT\n");
        sink_puts(&out, "  VPIN DEAD|LIVE | GATE SHARP|SPLIT|FLAT | BAND14 <payload>\n");
    } else if (strcmp(cmd, "VER") == 0) {
        sink_puts(&out, "Nuclide Research ||| GEM Core-47 (C47) Silicon Kernel [Commodore64 A16/WASM] ABI ");
        sink_puts(&out, DRI_ABI_VERSION_STR);
        sink_puts(&out, " HEAP=0B\n");
    } else if (strcmp(cmd, "BIST") == 0) {
        run_all_12_subsystems_bist();
        sink_puts(&out, "BIST: ");
        sink_put_u32(&out, g_bist_passed);
        sink_puts(&out, "/");
        sink_put_u32(&out, g_bist_total);
        sink_puts(&out, " PASS (mask=");
        sink_put_hex(&out, g_bist_mask);
        sink_puts(&out, ")\n");
    } else if (strcmp(cmd, "BENCH") == 0) {
        uint32_t crc = core47_bench_100k();
        sink_puts(&out, "BENCH: 100000 A_tau+CRC32C ops DONE crc32c=");
        sink_put_hex(&out, crc);
        sink_puts(&out, " sharp=50000 split=50000\n");
    } else if (strcmp(cmd, "PROCS") == 0) {
        uint32_t i;
        sink_puts(&out, "CORE-47 PROCESS TABLE (count=");
        sink_put_u32(&out, gem_mpm_proc_count());
        sink_puts(&out, "):\n");
        for (i = 0u; i < DRI_MAX_PROCS; ++i) {
            const char *name = gem_mpm_proc_name(i);
            if (name != NULL) {
                sink_puts(&out, "  PID=");
                sink_put_u32(&out, i);
                sink_puts(&out, " PRIO=");
                sink_put_u32(&out, gem_mpm_proc_prio(i));
                sink_puts(&out, " NAME=");
                sink_puts(&out, name);
                sink_puts(&out, "\n");
            }
        }
    } else if (strcmp(cmd, "AIJSON") == 0) {
        sink_puts(&out, "AIJSON:");
        write_state_json_to(&out);
        sink_puts(&out, "\n");
    } else if (strcmp(cmd, "PREEMPT") == 0 || strcmp(cmd, "COMMS PREEMPT") == 0) {
        (void)dri_comms_preempt(&g_comms, gem_rdtsc());
        (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "O1_PREEMPT", gem_rdtsc());
        sink_puts(&out, "COMMS: O(1) PREEMPT -> S0_IDLE\n");
    } else if (starts_with(cmd, "COMMS ")) {
        const char *arg = cmd + 6;
        uint8_t sig = 255u;
        if (strcmp(arg, "MIC") == 0) sig = DRI_COMMS_SIG_MIC_RECORD;
        else if (strcmp(arg, "SUBMIT") == 0) sig = DRI_COMMS_SIG_PROMPT_SUBMIT;
        else if (strcmp(arg, "TRANSCRIPT") == 0) sig = DRI_COMMS_SIG_TRANSCRIPT_READY;
        else if (strcmp(arg, "REPLY") == 0) sig = DRI_COMMS_SIG_REPLY_READY;
        else if (strcmp(arg, "SPEAK") == 0) sig = DRI_COMMS_SIG_AUDIO_START;
        else if (strcmp(arg, "DONE") == 0) sig = DRI_COMMS_SIG_AUDIO_DONE;
        else if (strcmp(arg, "ERROR") == 0) sig = DRI_COMMS_SIG_ERROR;

        if (sig == 255u) {
            sink_puts(&out, "COMMS ERR: unknown signal\n");
        } else {
            int32_t rc = dri_comms_step(&g_comms, sig, gem_rdtsc());
            sink_puts(&out, "COMMS: rc=");
            sink_put_i32(&out, rc);
            sink_puts(&out, " state=");
            sink_puts(&out, dri_comms_state_name(g_comms.state));
            sink_puts(&out, " pre=");
            sink_puts(&out, dri_comms_state_name(g_comms.pre_state));
            sink_puts(&out, "\n");
        }
    } else if (starts_with(cmd, "VPIN ")) {
        int16_t pcm[32];
        dri_audio_vpin_out_t vout;
        uint32_t i;
        if (strcmp(cmd + 5, "DEAD") == 0) {
            memset(pcm, 0, sizeof(pcm));
        } else {
            for (i = 0u; i < 32u; ++i) {
                pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(4096 + i * 80u));
            }
        }
        int32_t rc = dri_comms_eval_audio_vpin(&g_comms, pcm, 32u, &vout);
        sink_puts(&out, "VPIN: rms=");
        sink_put_u32(&out, vout.rms_q15);
        sink_puts(&out, " score=");
        sink_put_u32(&out, vout.vpin_dead_score_permille);
        sink_puts(&out, " veto=");
        sink_put_u32(&out, vout.dead_mic_veto);
        sink_puts(&out, " rc=");
        sink_put_i32(&out, rc);
        sink_puts(&out, "\n");
    } else if (starts_with(cmd, "GATE ")) {
        dri_epistemic_out_t ep;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        const uint16_t p_split[4] = {14746u, 14746u, 1638u, 1638u};
        const uint16_t p_flat[10] = {3277u, 3277u, 3277u, 3277u, 3277u,
                                     3277u, 3277u, 3277u, 3277u, 3277u};
        if (strcmp(cmd + 5, "SHARP") == 0) {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &ep);
        } else if (strcmp(cmd + 5, "SPLIT") == 0) {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_split, 4u, 3932u, 23593u, &ep);
        } else {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_flat, 10u, 3932u, 23593u, &ep);
        }
        sink_puts(&out, "GATE: A_tau=");
        sink_put_u32(&out, ep.a_tau);
        sink_puts(&out, " Phi4_Q15=");
        sink_put_u32(&out, ep.phi4_q15);
        sink_puts(&out, " verdict=");
        sink_puts(&out, dri_comms_gate_name(ep.gate_verdict));
        sink_puts(&out, "\n");
    } else if (starts_with(cmd, "BAND14 ")) {
        const char *msg = line + 7;
        size_t mlen = strlen(msg);
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint8_t rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        if (mlen > DRI_COMMS_BAND14_PAYLOAD_MAX) {
            mlen = DRI_COMMS_BAND14_PAYLOAD_MAX;
        }
        if (dri_comms_band14_pack(&g_comms, (const uint8_t *)msg, (uint16_t)mlen,
                                  wire, sizeof(wire), &wlen) == DRI_OK &&
            dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen) == DRI_OK &&
            dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn, rx_wire, sizeof(rx_wire), &rlen, 0u) == DRI_OK &&
            dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame) == DRI_OK) {
            (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_HUMAN, msg, gem_rdtsc());
            sink_puts(&out, "BAND14: TX->FLEXNET->RX OK seq=");
            sink_put_u32(&out, frame.seq);
            sink_puts(&out, " bytes=");
            sink_put_u32(&out, rlen);
            sink_puts(&out, " crc32c=");
            sink_put_hex(&out, frame.crc32c);
            sink_puts(&out, "\n");
        } else {
            sink_puts(&out, "BAND14: ERR\n");
        }
    } else if (starts_with(cmd, "INTUIT ")) {
        dri_ai_intuition_out_t aout;
        const int16_t q_sh[4] = {30000, 1000, 500, 0};
        const int16_t q_sp[4] = {20000, 19800, 19600, 1000};
        uint16_t tmax = (strcmp(cmd + 7, "SHARP") == 0) ? 32768u : 13107u;
        const int16_t *qv = (strcmp(cmd + 7, "SHARP") == 0) ? q_sh : q_sp;
        (void)dri_ai_capped_tsallis_q15(qv, 4u, 3932u, tmax, 6144u, 23593u, &aout);
        sink_puts(&out, "INTUIT: A_tau="); sink_put_u32(&out, aout.a_tau);
        sink_puts(&out, " Phi4="); sink_put_u32(&out, aout.phi4_q15);
        sink_puts(&out, " tail0="); sink_put_u32(&out, aout.tail_leak_zero);
        sink_puts(&out, " route="); sink_puts(&out, dri_ai_route_name(aout.route_verdict));
        sink_puts(&out, "\n");
    } else if (starts_with(cmd, "TAINT ")) {
        dri_ai_tagged_token_t tok;
        tok.token_id = 47u; tok.l0_id = 1u; tok.cap_mask = 0x3Fu;
        tok.taint_class = (strcmp(cmd + 6, "ATTACK") == 0) ? DRI_TAINT_WEB_UNTRUSTED_VAL : DRI_TAINT_SYS_TRUSTED_VAL;
        int32_t rc = dri_ai_taint_gate_exec(&g_ai, &tok, DRI_AI_CAP_EXEC, 0u, 0u);
        sink_puts(&out, "TAINT: rc="); sink_put_i32(&out, rc);
        sink_puts(&out, " bcm_frozen="); sink_put_u32(&out, g_ai.forensic.frozen);
        sink_puts(&out, "\n");
    } else {
        sink_puts(&out, "UNKNOWN CMD (type HELP)\n");
    }

    refresh_json_plane();
    g_out_len = out.len;
    return g_out_len;
}
