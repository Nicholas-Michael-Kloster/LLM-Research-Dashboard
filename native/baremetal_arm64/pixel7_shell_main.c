/*
 * Native ARM64 / Google Pixel 7 (Tensor G2 ARMv8.2-A) Zero-Heap GEM-FlexOS Runner.
 *
 * Links ALL 12 zero-heap Digital Research C99 kernels statically for AArch64
 * (`gem_flexos_pixel7_arm64`) so it runs natively on Google Pixel 7 Tensor G2
 * via Termux, `adb shell`, or Pixel 7 AVF NextOS VM with ZERO root and ZERO
 * bootloader unlock required (preserving Android Verified Boot & Band 14 modem).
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

#include <stdio.h>
#include <string.h>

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
static uint32_t                 g_asr_hits = 0u;

static void pixel_asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    (void)user_data;
    g_asr_hits++;
    if (entry->fn_id == 101u) {
        (void)dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u);
    }
}

static uint32_t run_pixel7_12_bist(uint32_t *out_mask) {
    uint32_t mask = 0u, passed = 0u;
    uint32_t srv_c = 0u, cli_c = 0u;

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
                             0x40080000u, 0x40000u, 1u, &s0) == DRI_OK &&
            dri_seg_register(&g_flexos, 1u, 3u, DRI_SEG_READ | DRI_SEG_WRITE,
                             0x40200000u, 0x10000u, 2u, &s1) == DRI_OK &&
            dri_seg_register(&g_flexos, 0u, 3u, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                             0x40300000u, 0x1000u, 3u, &sb) == DRI_ERR_WX_VIOLATION &&
            dri_doasr_evb(&g_flexos, 10u, 101u, 7u, 0u, 0u) >= 0 &&
            dri_dispatch_drain_asrs(&g_flexos, pixel_asr_cb, NULL) == 2 &&
            g_asr_hits == 2u) {
            mask |= (1u << 2); passed++;
        }
    }
    {
        uint32_t ai_sock = 0u, sm_id = 0u;
        dri_flexos_net_v86_init(&g_flexnet);
        if (dri_net_set_loclname(&g_flexnet, "PIXEL7_G2") == DRI_OK &&
            dri_net_register_socket(&g_flexnet, "AI_COPROC", 1u, &ai_sock) == DRI_OK &&
            dri_net_await_connect(&g_flexnet, 1u, "AI_COPROC", &srv_c) == DRI_OK &&
            dri_net_connect(&g_flexnet, 2u, 0u, "AI_COPROC", &cli_c) == DRI_OK &&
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
        const char *k1[1] = {"FIRSTNET:B14"};
        uint16_t id1 = 0u, found[4];
        uint32_t fcnt = 0u;
        if (dri_am_init(&g_btree, 1u) == DRI_OK &&
            dri_am_insert(&g_btree, k1, 1u, 14u, 700u, &id1) == DRI_OK &&
            dri_am_search(&g_btree, 0u, "FIRSTNET:B14", found, 4u, &fcnt) == DRI_OK &&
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
        if (dri_cb80_bcd_encode_i64(700, 0, &a) == DRI_CB80_OK &&
            dri_cb80_bcd_encode_i64(14, 0, &b) == DRI_CB80_OK &&
            dri_cb80_bcd_add(&a, &b, &sum) == DRI_CB80_OK &&
            dri_cb80_bcd_decode_parts(&sum, &sign, &exp10, digits) == DRI_CB80_OK &&
            sign == 0 && digits[0] == 7u && digits[1] == 1u && digits[2] == 4u &&
            dri_cb80_str_release(&g_cb80_pool, hb) == DRI_CB80_ERR_BORROW_RELEASE) {
            mask |= (1u << 9); passed++;
        }
    }
    {
        uint64_t val = 0u;
        dri_sid_init(&g_sid);
        if (dri_sid_add_symbol(&g_sid, "BAND14", 0x0700u) == DRI_OK &&
            dri_sid_eval_expr(&g_sid, "BAND14 + 0x14", &val) == DRI_OK &&
            val == 0x0714u) {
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
        const uint8_t msg[] = "B14:PIXEL7_TENSOR_G2_OK";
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
            dri_net_dg_send(&g_flexnet, cli_c, wire, wlen) == DRI_OK &&
            dri_net_dg_receive(&g_flexnet, srv_c, rx_wire, sizeof(rx_wire), &rlen, 0u) == DRI_OK &&
            dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame) == DRI_OK &&
            memcmp(frame.payload, msg, frame.payload_len) == 0) {
            mask |= (1u << 11); passed++;
        }
    }
    if (dri_ai_run_bist(&g_ai) == DRI_OK) {
        mask |= (1u << 12);
        passed++;
    }

    *out_mask = mask;
    return passed;
}

static uint32_t run_pixel7_ai_lockstep_crc(void) {
    /* Deterministic 256-vector cross-arch (x86_64 <-> aarch64) lockstep digest
     * exercising Q15 Capped-Tsallis, A_tau, Phi_4, K_band, CAM, RWEDMask, & Taint. */
    uint32_t crc = 0x47C47A1u;
    uint32_t seed = 0x20261229u;
    uint32_t i;
    for (i = 0u; i < 256u; ++i) {
        int16_t q[4];
        dri_ai_intuition_out_t out;
        uint8_t buf[12];
        int k;
        for (k = 0; k < 4; ++k) {
            seed = seed * 1664525u + 1013904223u;
            q[k] = (int16_t)(seed & 0x7FFFu);
        }
        (void)dri_ai_capped_tsallis_q15(q, 4u, 3932u, 16384u, 8192u, 23593u, &out);
        buf[0] = (uint8_t)(out.a_tau & 0xFFu);
        buf[1] = out.route_verdict;
        buf[2] = out.tail_leak_zero;
        buf[3] = out.wide_cluster_veto;
        buf[4] = (uint8_t)(out.phi4_q15 & 0xFFu);
        buf[5] = (uint8_t)(out.phi4_q15 >> 8);
        buf[6] = (uint8_t)(out.k_band_q15 & 0xFFu);
        buf[7] = (uint8_t)(out.k_band_q15 >> 8);
        buf[8] = (uint8_t)(out.probs_q15[0] & 0xFFu);
        buf[9] = (uint8_t)(out.probs_q15[0] >> 8);
        buf[10] = (uint8_t)(out.sister_fork_mask & 0xFFu);
        buf[11] = (uint8_t)(out.sister_fork_mask >> 8);
        crc = dri_crc32c_hw(crc, buf, sizeof(buf));
    }
    return crc;
}

int main(int argc, char **argv) {
    uint32_t mask = 0u;
    uint32_t passed = run_pixel7_12_bist(&mask);
    uint32_t parity_crc = run_pixel7_ai_lockstep_crc();
    uint32_t lcb_valid = 0u, lcb_err = 0u;
    uint32_t lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &lcb_valid, &lcb_err);
    uint32_t lcb_cons_ok = 0u, lcb_q9_ok = 0u, lcb_acoustic_ok = 0u;
    {
        dri_lcb_fsm_t fa, fb;
        dri_lcb_consensus_out_t cout;
        dri_lcb_fsm_init(&fa, 5u, 0u);
        dri_lcb_fsm_init(&fb, 5u, 0u);
        dri_lcb_consensus_step(&fa, 0x1Eu, 0xA5u, &fb, 0x6Au, 0x65u, &cout);
        lcb_cons_ok = (cout.consensus_state == DRI_LCB_STATE_FAIL_CLOSED &&
                       cout.consensus_cap_mask == 0x00u &&
                       cout.overconfident_caught == 1u) ? 1u : 0u;
    }
    {
        dri_lcb_fsm_t ql[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[9] = {0x1Eu,0x1Eu,0x1Eu,0x6Au,0x1Eu,0x1Eu,0x1Eu,0x1Eu,0x1Eu};
        const uint8_t qb1[9] = {0xA5u,0xA5u,0xA5u,0x65u,0xA5u,0xA5u,0xA5u,0xA5u,0xA5u};
        dri_lcb_quorum9_out_t qout;
        uint32_t qi;
        for (qi = 0u; qi < DRI_LCB_QUORUM9_LANES; ++qi) {
            dri_lcb_fsm_init(&ql[qi], 5u, 0u);
        }
        dri_lcb_quorum9_step(ql, qb0, qb1, 5u, &qout);
        lcb_q9_ok = (qout.mono_veto == 1u &&
                     qout.quorum_state == DRI_LCB_STATE_FAIL_CLOSED &&
                     qout.quorum_cap_mask == 0x00u) ? 1u : 0u;
    }
    {
        static int16_t pcm[DRI_LCB_ACOUSTIC_FRAME_SAMPLES];
        dri_lcb_fsm_t afsm;
        dri_lcb_acoustic_rx_t arx;
        size_t n = dri_lcb_acoustic_modulate_frame(0x1Eu, 0xA5u, 20000, pcm, DRI_LCB_ACOUSTIC_FRAME_SAMPLES);
        dri_lcb_fsm_init(&afsm, 5u, 0u);
        int32_t rc = dri_lcb_acoustic_demodulate_and_gate(pcm, n, &afsm, &arx);
        lcb_acoustic_ok = (rc == 0 && arx.preamble_ok == 1u &&
                           arx.rx_b0 == 0x1Eu && arx.rx_b1 == 0xA5u &&
                           arx.gate_out.next_state == DRI_LCB_STATE_ACTIVE &&
                           arx.gate_out.star_ack == DRI_LCB_STAR_ACK_COMMIT) ? 1u : 0u;
    }
    int json_only = (argc > 1 && (strcmp(argv[1], "--bist-json") == 0 || strcmp(argv[1], "--ai-star-leaf") == 0));

    if (!json_only) {
        printf("Nuclide Research ||| GEM Core-47 AI Native ARM64 (Google Pixel 7 Tensor G2)\n");
        printf("BIST=%u/13 (mask=0x%04X) | LCB65536=0x%08X | Q9=%u | ACOUSTIC=%u | ABI %s\n",
               passed, mask, lcb_digest, lcb_q9_ok, lcb_acoustic_ok, DRI_ABI_VERSION_STR);
    }
    printf("BOOT_RECEIPT:{\"contract\":\"gem-core47-ai-pixel7-arm64/v2.0\",\"arch\":\"aarch64\",\"abi\":\"%s\","
           "\"bist_passed\":%u,\"bist_total\":13,\"bist_mask\":%u,"
           "\"comms_state\":\"%s\",\"comms_gate\":\"%s\",\"a_tau\":%u,\"phi4_q15\":%u,"
           "\"comms_ctl\":\"0x%08X\",\"flexnet_ctl\":\"0x%08X\","
           "\"ai_intuition_ctl\":\"0x%08X\",\"taint_cap_ctl\":\"0x%08X\","
           "\"cam_r3_status\":\"0x%08X\",\"tsallis_bandpass\":\"0x%08X\","
           "\"star_edge_ctl\":\"0x%08X\",\"ai_lockstep_crc32c\":\"0x%08X\","
           "\"lcb_65536_digest\":\"0x%08X\",\"lcb_valid_pairs\":%u,\"lcb_err_pairs\":%u,"
           "\"lcb_consensus_ok\":%s,\"lcb_quorum9_ok\":%s,\"lcb_acoustic_ok\":%s,"
           "\"zero_carrier_esim_writes\":true,\"heap_bytes\":0,"
           "\"advisory_only\":true,\"clinical_action_authorized\":false,\"cure_claim\":false,"
           "\"wet_lab_validation_required\":true,\"sentience_claimed\":false,"
           "\"zoe_clone_claimed\":false,\"l5_agi_qualified\":false}\n",
           DRI_ABI_VERSION_STR, passed, mask,
           dri_comms_state_name(g_comms.state),
           dri_comms_gate_name(g_comms.last_gate_verdict),
           (unsigned)g_comms.last_a_tau,
           (unsigned)g_comms.last_phi4_q15,
           dri_comms_ctl_reg(&g_comms),
           dri_flexos_net_v86_ctl_reg(&g_flexnet),
           dri_ai_intuition_ctl_reg(&g_ai),
           dri_ai_taint_cap_ctl_reg(&g_ai),
           dri_ai_cam_r3_status_reg(&g_ai),
           dri_ai_tsallis_bandpass_reg(&g_ai),
           dri_ai_star_edge_ctl_reg(&g_ai),
           parity_crc,
           lcb_digest, lcb_valid, lcb_err,
           lcb_cons_ok ? "true" : "false",
           lcb_q9_ok ? "true" : "false",
           lcb_acoustic_ok ? "true" : "false");
    return (passed == 13u && lcb_digest == 0x780111AFu && lcb_cons_ok && lcb_q9_ok && lcb_acoustic_ok) ? 0 : 1;
}
