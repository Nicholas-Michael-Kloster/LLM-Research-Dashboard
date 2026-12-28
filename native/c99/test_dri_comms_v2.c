#include "dri_comms_v2.h"
#include "dri_flexos_net_v86.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_halbwachs_automaton_and_preempt(void) {
    dri_comms_ctx_t ctx;
    dri_comms_init(&ctx);

    assert(ctx.state == DRI_COMMS_S0_IDLE);
    assert(ctx.pre_state == DRI_COMMS_S0_IDLE);
    assert(dri_comms_allowed_signals_mask(&ctx) ==
           (DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_MIC_RECORD) |
            DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_PROMPT_SUBMIT) |
            DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_AUDIO_START)));

    /* Full cycle: S0 -> S1 -> S2 -> S3 -> S0 */
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_MIC_RECORD, 100u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S1_LISTEN && ctx.pre_state == DRI_COMMS_S0_IDLE);

    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_TRANSCRIPT_READY, 200u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S2_THINK && ctx.pre_state == DRI_COMMS_S1_LISTEN);

    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_AUDIO_START, 300u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S3_SPEAK && ctx.pre_state == DRI_COMMS_S2_THINK);

    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_AUDIO_DONE, 400u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S0_IDLE && ctx.pre_state == DRI_COMMS_S3_SPEAK);
    assert(ctx.preempt_count == 0u);

    /* O(1) PREEMPT from S1, S2, S3 unconditionally resets to S0_IDLE */
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_MIC_RECORD, 500u) == DRI_OK);
    assert(dri_comms_preempt(&ctx, 501u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S0_IDLE && ctx.pre_state == DRI_COMMS_S1_LISTEN);
    assert(ctx.preempt_count == 1u);

    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_PROMPT_SUBMIT, 600u) == DRI_OK);
    assert(dri_comms_preempt(&ctx, 601u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S0_IDLE && ctx.pre_state == DRI_COMMS_S2_THINK);
    assert(ctx.preempt_count == 2u);

    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_AUDIO_START, 700u) == DRI_OK);
    assert(dri_comms_preempt(&ctx, 701u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S0_IDLE && ctx.pre_state == DRI_COMMS_S3_SPEAK);
    assert(ctx.preempt_count == 3u);

    /* PREEMPT while already idle does not inflate preempt_count */
    assert(dri_comms_preempt(&ctx, 702u) == DRI_OK);
    assert(ctx.preempt_count == 3u);

    /* Invalid signal rejected */
    assert(dri_comms_step(&ctx, 99u, 800u) == DRI_ERR_COMMS_BAD_SIGNAL);
}

static void test_entry025_audio_vpin_dead_mic_shield(void) {
    dri_comms_ctx_t ctx;
    dri_audio_vpin_out_t out;
    int16_t silence[64];
    int16_t dc_bias[64];
    int16_t speech[64];
    size_t i;

    dri_comms_init(&ctx);
    memset(silence, 0, sizeof(silence));
    for (i = 0u; i < 64u; ++i) {
        dc_bias[i] = 4096; /* Constant DC offset -> zero temporal variance -> dead mic! */
        speech[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(3200 + (i * 120u)));
    }

    /* 1. Null / all-zero mic rejected with DRI_ERR_COMMS_DEAD_MIC */
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_MIC_RECORD, 10u) == DRI_OK);
    assert(dri_comms_eval_audio_vpin(&ctx, silence, 64u, &out) == DRI_ERR_COMMS_DEAD_MIC);
    assert(out.dead_mic_veto == 1u && out.vpin_dead_score_permille == 1000u);
    assert(ctx.dead_mic_tripped == 1u);

    /* Attempting TRANSCRIPT_READY while dead_mic_tripped aborts back to S0_IDLE */
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_TRANSCRIPT_READY, 11u) == DRI_ERR_COMMS_DEAD_MIC);
    assert(ctx.state == DRI_COMMS_S0_IDLE);

    /* 2. Constant DC offset mic (zero mean_abs_diff) also vetoed */
    assert(dri_comms_eval_audio_vpin(&ctx, dc_bias, 64u, &out) == DRI_ERR_COMMS_DEAD_MIC);
    assert(out.dead_mic_veto == 1u && out.mean_abs_diff == 0u);

    /* 3. Genuine dynamic speech waveform passes shield and transitions cleanly */
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_MIC_RECORD, 20u) == DRI_OK);
    assert(dri_comms_eval_audio_vpin(&ctx, speech, 64u, &out) == DRI_OK);
    assert(out.dead_mic_veto == 0u && out.rms_q15 > 4000u && out.mean_abs_diff > 5000u);
    assert(dri_comms_step(&ctx, DRI_COMMS_SIG_TRANSCRIPT_READY, 21u) == DRI_OK);
    assert(ctx.state == DRI_COMMS_S2_THINK);
}

static void test_q15_kloster_epistemic_gate(void) {
    dri_comms_ctx_t ctx;
    dri_epistemic_out_t out;
    /* tau = 0.12 -> 3932 in Q15; phi4_commit = 0.72 -> 23593 in Q15 */
    const uint16_t tau = 3932u;
    const uint16_t phi_commit = 23593u;

    /* Sharp unimodal distribution [0.90, 0.05, 0.03, 0.02] -> A_tau=1, Phi_4~0.90 -> ANSWER */
    const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
    /* Bimodal split [0.45, 0.45, 0.05, 0.05] -> A_tau=2 -> GATHER_MORE */
    const uint16_t p_split[4] = {14746u, 14746u, 1638u, 1638u};
    /* Flat uniform [0.10, 0.10, ...] -> A_tau=0 -> ABSTAIN */
    const uint16_t p_flat[10] = {3277u, 3277u, 3277u, 3277u, 3277u,
                                 3277u, 3277u, 3277u, 3277u, 3277u};

    dri_comms_init(&ctx);

    assert(dri_comms_eval_epistemic_q15(&ctx, p_sharp, 4u, tau, phi_commit, &out) == DRI_OK);
    assert(out.a_tau == 1u);
    assert(out.phi4_q15 >= 29400u && out.phi4_q15 <= 29600u);
    assert(out.gate_verdict == DRI_COMMS_GATE_ANSWER);
    assert(out.advisory_only == 1u);

    assert(dri_comms_eval_epistemic_q15(&ctx, p_split, 4u, tau, phi_commit, &out) == DRI_OK);
    assert(out.a_tau == 2u);
    assert(out.gate_verdict == DRI_COMMS_GATE_GATHER_MORE);

    assert(dri_comms_eval_epistemic_q15(&ctx, p_flat, 10u, tau, phi_commit, &out) ==
           DRI_ERR_COMMS_ABSTAIN_GATE);
    assert(out.a_tau == 0u);
    assert(out.gate_verdict == DRI_COMMS_GATE_ABSTAIN);
}

static void test_band14_over_flexnet_and_loopback_firewall(void) {
    dri_comms_ctx_t comms;
    dri_flexos_net_v86_ctx_t net;
    uint32_t srv_c = 0u, cli_c = 0u, ai_sock = 0u;
    uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE];
    uint8_t rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
    uint16_t wire_len = 0u, rx_len = 0u;
    dri_band14_frame_t frame;
    const uint8_t msg[] = "FIRSTNET_BAND14_DDIL_OK";
    uint32_t ctl;
    const dri_comms_turn_t *latest;

    dri_comms_init(&comms);
    dri_flexos_net_v86_init(&net);

    /* Sister Mono loopback firewall */
    assert(dri_comms_check_loopback_host(&comms, "127.0.0.1") == DRI_OK);
    assert(dri_comms_check_loopback_host(&comms, "localhost") == DRI_OK);
    assert(dri_comms_check_loopback_host(&comms, "::1") == DRI_OK);
    assert(dri_comms_check_loopback_host(&comms, "192.168.1.50") == DRI_ERR_COMMS_NON_LOOPBACK);
    assert(dri_comms_check_loopback_host(&comms, "example.com") == DRI_ERR_COMMS_NON_LOOPBACK);
    assert(comms.loopback_denials == 2u);

    /* Pack Band 14 CRC-32C frame and transmit over FlexNet NET: datagram socket */
    assert(dri_net_set_loclname(&net, "GEM_NODE0") == DRI_OK);
    assert(dri_net_register_socket(&net, "AI_COPROC", 1u, &ai_sock) == DRI_OK);
    assert(dri_net_await_connect(&net, 1u, "AI_COPROC", &srv_c) == DRI_OK);
    assert(dri_net_connect(&net, 2u, 0u, "AI_COPROC", &cli_c) == DRI_OK);

    assert(dri_comms_band14_pack(&comms, msg, (uint16_t)(sizeof(msg) - 1u),
                                 wire, sizeof(wire), &wire_len) == DRI_OK);
    assert(wire_len <= DRI_NET_MAX_DGRAM);
    assert(dri_net_dg_send(&net, cli_c, wire, wire_len) == DRI_OK);
    assert(dri_net_dg_receive(&net, srv_c, rx_wire, sizeof(rx_wire), &rx_len, 0u) == DRI_OK);
    assert(rx_len == wire_len);
    assert(dri_comms_band14_unpack(&comms, rx_wire, rx_len, &frame) == DRI_OK);
    assert(frame.magic == DRI_COMMS_BAND14_MAGIC);
    assert(frame.payload_len == (uint16_t)(sizeof(msg) - 1u));
    assert(memcmp(frame.payload, msg, frame.payload_len) == 0);

    /* Single-bit tamper caught by Castagnoli CRC-32C */
    rx_wire[DRI_COMMS_BAND14_HDR_BYTES] ^= 0x01u;
    assert(dri_comms_band14_unpack(&comms, rx_wire, rx_len, &frame) == DRI_ERR_CRC_MISMATCH);
    assert(comms.band14_crc_errors == 1u);

    /* Circular turn ledger & packed DRI_REG_COMMS_CTL */
    assert(dri_comms_record_turn(&comms, DRI_COMMS_ROLE_HUMAN, "verify bare-metal silicon", 900u) == DRI_OK);
    assert(dri_comms_record_turn(&comms, DRI_COMMS_ROLE_AI, "flexos ring0 ok", 905u) == DRI_OK);
    latest = dri_comms_latest_turn(&comms);
    assert(latest != NULL && latest->seq == 2u && strcmp(latest->text, "flexos ring0 ok") == 0);

    ctl = dri_comms_ctl_reg(&comms);
    assert(((ctl & DRI_REG_COMMS_CTL_LOOPBACK_ONLY_LOCK_MASK)
            >> DRI_REG_COMMS_CTL_LOOPBACK_ONLY_LOCK_SHIFT) == 1u);
    assert(((ctl & DRI_REG_COMMS_CTL_BAND14_DDIL_MODE_MASK)
            >> DRI_REG_COMMS_CTL_BAND14_DDIL_MODE_SHIFT) == 1u);
    assert(((ctl & DRI_REG_COMMS_CTL_LEDGER_CNT_MASK)
            >> DRI_REG_COMMS_CTL_LEDGER_CNT_SHIFT) == 2u);
}

int main(void) {
    assert(DRI_ADVISORY_ONLY == 1);
    assert(DRI_CLINICAL_ACTION_AUTHORIZED == 0);
    assert(DRI_CURE_CLAIM == 0);
    assert(DRI_WET_LAB_REQUIRED == 1);
    assert(DRI_SENTIENCE_CLAIMED == 0);
    assert(DRI_CLONE_CLAIMED == 0);
    assert(DRI_L5_AGI_QUALIFIED == 0);

    test_halbwachs_automaton_and_preempt();
    test_entry025_audio_vpin_dead_mic_shield();
    test_q15_kloster_epistemic_gate();
    test_band14_over_flexnet_and_loopback_firewall();
    printf("test_dri_comms_v2: ALL PASS (hw_crc32c=%d)\n", dri_crc32c_has_hw_accel());
    return 0;
}
