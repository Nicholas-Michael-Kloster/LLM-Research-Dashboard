#include "dri_comms_v2.h"

#include <string.h>

/* Little-endian wire serialization helpers (strict alignment-safe, portable C99). */
static void put_u16_le(uint8_t *dst, uint16_t v) {
    dst[0] = (uint8_t)(v & 0xFFu);
    dst[1] = (uint8_t)((v >> 8) & 0xFFu);
}

static void put_u32_le(uint8_t *dst, uint32_t v) {
    dst[0] = (uint8_t)(v & 0xFFu);
    dst[1] = (uint8_t)((v >> 8) & 0xFFu);
    dst[2] = (uint8_t)((v >> 16) & 0xFFu);
    dst[3] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint16_t get_u16_le(const uint8_t *src) {
    return (uint16_t)((uint16_t)src[0] | ((uint16_t)src[1] << 8));
}

static uint32_t get_u32_le(const uint8_t *src) {
    return (uint32_t)src[0]
         | ((uint32_t)src[1] << 8)
         | ((uint32_t)src[2] << 16)
         | ((uint32_t)src[3] << 24);
}

/* Exact floor(sqrt(x)) for 64-bit unsigned integer (zero FPU, zero libm). */
uint32_t dri_isqrt64(uint64_t x) {
    uint64_t op = x;
    uint64_t res = 0u;
    uint64_t one = (uint64_t)1u << 62;

    while (one > op) {
        one >>= 2;
    }
    while (one != 0u) {
        if (op >= res + one) {
            op -= res + one;
            res = (res >> 1) + one;
        } else {
            res >>= 1;
        }
        one >>= 2;
    }
    return (uint32_t)res;
}

const char *dri_comms_state_name(uint8_t state) {
    switch (state) {
        case DRI_COMMS_S0_IDLE:   return "S0_IDLE";
        case DRI_COMMS_S1_LISTEN: return "S1_LISTEN";
        case DRI_COMMS_S2_THINK:  return "S2_THINK";
        case DRI_COMMS_S3_SPEAK:  return "S3_SPEAK";
        default:                  return "UNKNOWN";
    }
}

const char *dri_comms_gate_name(uint8_t gate) {
    switch (gate) {
        case DRI_COMMS_GATE_ANSWER:      return "ANSWER";
        case DRI_COMMS_GATE_GATHER_MORE: return "GATHER_MORE";
        case DRI_COMMS_GATE_ABSTAIN:     return "ABSTAIN";
        default:                         return "UNKNOWN";
    }
}

void dri_comms_init(dri_comms_ctx_t *ctx) {
    if (ctx == NULL) {
        return;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->state = (uint8_t)DRI_COMMS_S0_IDLE;
    ctx->pre_state = (uint8_t)DRI_COMMS_S0_IDLE;
    ctx->last_signal = (uint8_t)DRI_COMMS_SIG_INIT;
    ctx->dead_mic_shield_enabled = 1u;
    ctx->dead_mic_tripped = 0u;
    ctx->loopback_only_lock = 1u;
    ctx->band14_ddil_mode = 1u;
    ctx->last_gate_verdict = (uint8_t)DRI_COMMS_GATE_ABSTAIN;
    ctx->ledger_chain_crc32c = 0x47454D32u; /* "GEM2" genesis seed */
}

uint32_t dri_comms_ctl_reg(const dri_comms_ctx_t *ctx) {
    uint32_t reg = 0u;
    uint32_t a_tau_clamped;
    uint32_t preempt_clamped;
    uint32_t ledger_clamped;

    if (ctx == NULL) {
        return 0u;
    }
    a_tau_clamped = (ctx->last_a_tau > 31u) ? 31u : (uint32_t)ctx->last_a_tau;
    preempt_clamped = (ctx->preempt_count > 255u) ? 255u : ctx->preempt_count;
    ledger_clamped = (ctx->ledger_count > 255u) ? 255u : ctx->ledger_count;

    reg |= (((uint32_t)ctx->state << DRI_REG_COMMS_CTL_CUR_STATE_SHIFT)
            & DRI_REG_COMMS_CTL_CUR_STATE_MASK);
    reg |= (((uint32_t)ctx->pre_state << DRI_REG_COMMS_CTL_PRE_STATE_SHIFT)
            & DRI_REG_COMMS_CTL_PRE_STATE_MASK);
    reg |= ((((ctx->state != (uint8_t)DRI_COMMS_S0_IDLE) ? 1u : 0u)
             << DRI_REG_COMMS_CTL_PREEMPTIBLE_SHIFT)
            & DRI_REG_COMMS_CTL_PREEMPTIBLE_MASK);
    reg |= (((ctx->dead_mic_shield_enabled ? 1u : 0u)
             << DRI_REG_COMMS_CTL_DEAD_MIC_SHIELD_ACTIVE_SHIFT)
            & DRI_REG_COMMS_CTL_DEAD_MIC_SHIELD_ACTIVE_MASK);
    reg |= (((ctx->dead_mic_tripped ? 1u : 0u)
             << DRI_REG_COMMS_CTL_DEAD_MIC_TRIPPED_SHIFT)
            & DRI_REG_COMMS_CTL_DEAD_MIC_TRIPPED_MASK);
    reg |= (((ctx->loopback_only_lock ? 1u : 0u)
             << DRI_REG_COMMS_CTL_LOOPBACK_ONLY_LOCK_SHIFT)
            & DRI_REG_COMMS_CTL_LOOPBACK_ONLY_LOCK_MASK);
    reg |= (((ctx->band14_ddil_mode ? 1u : 0u)
             << DRI_REG_COMMS_CTL_BAND14_DDIL_MODE_SHIFT)
            & DRI_REG_COMMS_CTL_BAND14_DDIL_MODE_MASK);
    reg |= (((uint32_t)ctx->last_gate_verdict << DRI_REG_COMMS_CTL_LAST_GATE_VERDICT_SHIFT)
            & DRI_REG_COMMS_CTL_LAST_GATE_VERDICT_MASK);
    reg |= ((a_tau_clamped << DRI_REG_COMMS_CTL_LAST_A_TAU_SHIFT)
            & DRI_REG_COMMS_CTL_LAST_A_TAU_MASK);
    reg |= ((preempt_clamped << DRI_REG_COMMS_CTL_PREEMPT_CNT_SHIFT)
            & DRI_REG_COMMS_CTL_PREEMPT_CNT_MASK);
    reg |= ((ledger_clamped << DRI_REG_COMMS_CTL_LEDGER_CNT_SHIFT)
            & DRI_REG_COMMS_CTL_LEDGER_CNT_MASK);
    return reg;
}

uint32_t dri_comms_allowed_signals_mask(const dri_comms_ctx_t *ctx) {
    if (ctx == NULL) {
        return 0u;
    }
    switch (ctx->state) {
        case DRI_COMMS_S0_IDLE:
            return DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_MIC_RECORD)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_PROMPT_SUBMIT)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_AUDIO_START);
        case DRI_COMMS_S1_LISTEN:
            return DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_TRANSCRIPT_READY)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_PREEMPT)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_ERROR);
        case DRI_COMMS_S2_THINK:
            return DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_REPLY_READY)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_AUDIO_START)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_PREEMPT)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_ERROR);
        case DRI_COMMS_S3_SPEAK:
        default:
            return DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_AUDIO_DONE)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_PREEMPT)
                 | DRI_COMMS_SIG_BIT(DRI_COMMS_SIG_ERROR);
    }
}

int32_t dri_comms_step(dri_comms_ctx_t *ctx, uint8_t signal, uint64_t tsc) {
    uint8_t pre;
    uint8_t nxt;

    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    if (signal > (uint8_t)DRI_COMMS_SIG_ERROR) {
        return DRI_ERR_COMMS_BAD_SIGNAL;
    }

    pre = ctx->state;
    nxt = pre;

    if (signal == (uint8_t)DRI_COMMS_SIG_PREEMPT) {
        nxt = (uint8_t)DRI_COMMS_S0_IDLE;
        if (pre != (uint8_t)DRI_COMMS_S0_IDLE) {
            ctx->preempt_count++;
        }
    } else if (signal == (uint8_t)DRI_COMMS_SIG_ERROR) {
        nxt = (uint8_t)DRI_COMMS_S0_IDLE;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_MIC_RECORD &&
               pre == (uint8_t)DRI_COMMS_S0_IDLE) {
        nxt = (uint8_t)DRI_COMMS_S1_LISTEN;
        ctx->dead_mic_tripped = 0u;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_TRANSCRIPT_READY &&
               pre == (uint8_t)DRI_COMMS_S1_LISTEN) {
        if (ctx->dead_mic_shield_enabled && ctx->dead_mic_tripped) {
            /* Entry 025 Dead-Mic Shield: refuse transition to THINK on null/dead audio */
            ctx->pre_state = pre;
            ctx->state = (uint8_t)DRI_COMMS_S0_IDLE;
            ctx->tick++;
            ctx->last_signal = signal;
            ctx->last_tsc = tsc;
            return DRI_ERR_COMMS_DEAD_MIC;
        }
        nxt = (uint8_t)DRI_COMMS_S2_THINK;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_PROMPT_SUBMIT &&
               (pre == (uint8_t)DRI_COMMS_S0_IDLE || pre == (uint8_t)DRI_COMMS_S1_LISTEN)) {
        nxt = (uint8_t)DRI_COMMS_S2_THINK;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_AUDIO_START &&
               (pre == (uint8_t)DRI_COMMS_S0_IDLE || pre == (uint8_t)DRI_COMMS_S2_THINK)) {
        nxt = (uint8_t)DRI_COMMS_S3_SPEAK;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_REPLY_READY &&
               pre == (uint8_t)DRI_COMMS_S2_THINK) {
        nxt = (uint8_t)DRI_COMMS_S0_IDLE;
    } else if (signal == (uint8_t)DRI_COMMS_SIG_AUDIO_DONE &&
               pre == (uint8_t)DRI_COMMS_S3_SPEAK) {
        nxt = (uint8_t)DRI_COMMS_S0_IDLE;
    }

    ctx->pre_state = pre;
    ctx->state = nxt;
    ctx->tick++;
    ctx->last_signal = signal;
    ctx->last_tsc = tsc;
    return DRI_OK;
}

int32_t dri_comms_preempt(dri_comms_ctx_t *ctx, uint64_t tsc) {
    return dri_comms_step(ctx, (uint8_t)DRI_COMMS_SIG_PREEMPT, tsc);
}

int32_t dri_comms_eval_audio_vpin(dri_comms_ctx_t *ctx, const int16_t *pcm,
                                  size_t n_samples, dri_audio_vpin_out_t *out) {
    uint64_t sum_sq = 0u;
    uint64_t sum_diff = 0u;
    uint32_t peak = 0u;
    uint32_t rms;
    uint32_t mean_diff = 0u;
    uint32_t score = 0u;
    uint8_t veto = 0u;
    size_t i;

    if (ctx == NULL || out == NULL) {
        return DRI_ERR_INVALID;
    }
    memset(out, 0, sizeof(*out));

    if (pcm == NULL || n_samples == 0u) {
        out->vpin_dead_score_permille = 1000u;
        out->dead_mic_veto = 1u;
        ctx->last_rms_q15 = 0u;
        ctx->last_vpin_permille = 1000u;
        if (ctx->dead_mic_shield_enabled) {
            ctx->dead_mic_tripped = 1u;
            ctx->dead_mic_veto_count++;
            return DRI_ERR_COMMS_DEAD_MIC;
        }
        return DRI_OK;
    }

    for (i = 0u; i < n_samples; ++i) {
        int32_t s = (int32_t)pcm[i];
        uint32_t a = (s < 0) ? (uint32_t)(-s) : (uint32_t)s;
        if (a > peak) {
            peak = a;
        }
        sum_sq += (uint64_t)a * (uint64_t)a;
        if (i > 0u) {
            int32_t d = s - (int32_t)pcm[i - 1u];
            uint32_t ad = (d < 0) ? (uint32_t)(-d) : (uint32_t)d;
            sum_diff += (uint64_t)ad;
        }
    }

    rms = dri_isqrt64(sum_sq / (uint64_t)n_samples);
    if (rms > 32768u) {
        rms = 32768u;
    }
    if (n_samples > 1u) {
        uint64_t md = sum_diff / (uint64_t)(n_samples - 1u);
        mean_diff = (md > 32768u) ? 32768u : (uint32_t)md;
    }

    /* Dead-mic score in [0..1000]: combines low-RMS energy and flatline/DC invariance. */
    if (rms == 0u || mean_diff == 0u) {
        score = 1000u;
    } else {
        uint32_t rms_pen = 0u;
        uint32_t var_pen = 0u;
        if (rms < (DRI_COMMS_VPIN_FLOOR_Q15 * 4u)) {
            uint32_t span = DRI_COMMS_VPIN_FLOOR_Q15 * 4u;
            rms_pen = ((span - rms) * 600u) / span;
        }
        if (mean_diff < (DRI_COMMS_VPIN_VAR_FLOOR * 4u)) {
            uint32_t span = DRI_COMMS_VPIN_VAR_FLOOR * 4u;
            var_pen = ((span - mean_diff) * 400u) / span;
        }
        score = rms_pen + var_pen;
        if (score > 1000u) {
            score = 1000u;
        }
    }

    if (rms < DRI_COMMS_VPIN_FLOOR_Q15 ||
        mean_diff < DRI_COMMS_VPIN_VAR_FLOOR ||
        score >= 750u) {
        veto = 1u;
    }

    out->rms_q15 = (uint16_t)rms;
    out->peak_abs = (uint16_t)((peak > 32768u) ? 32768u : peak);
    out->mean_abs_diff = (uint16_t)mean_diff;
    out->vpin_dead_score_permille = (uint16_t)score;
    out->dead_mic_veto = veto;

    ctx->last_rms_q15 = out->rms_q15;
    ctx->last_vpin_permille = out->vpin_dead_score_permille;

    if (veto && ctx->dead_mic_shield_enabled) {
        ctx->dead_mic_tripped = 1u;
        ctx->dead_mic_veto_count++;
        return DRI_ERR_COMMS_DEAD_MIC;
    }
    ctx->dead_mic_tripped = 0u;
    return DRI_OK;
}

int32_t dri_comms_eval_epistemic_q15(dri_comms_ctx_t *ctx, const uint16_t *probs_q15,
                                     size_t n, uint16_t tau_q15,
                                     uint16_t phi4_commit_q15,
                                     dri_epistemic_out_t *out) {
    uint32_t a_tau = 0u;
    uint64_t sum_p4_q56 = 0u;
    uint16_t top1 = 0u;
    uint16_t top2 = 0u;
    uint32_t sqrt_once;
    uint32_t phi4_q14;
    uint32_t phi4_q15;
    uint8_t gate;
    size_t i;

    if (ctx == NULL || probs_q15 == NULL || out == NULL ||
        n == 0u || n > DRI_COMMS_MAX_PROBS) {
        return DRI_ERR_INVALID;
    }
    memset(out, 0, sizeof(*out));

    for (i = 0u; i < n; ++i) {
        uint16_t p = probs_q15[i];
        uint64_t p_q14;
        uint64_t p2;
        uint64_t p4;

        if (p > 32768u) {
            p = 32768u;
        }
        /* Strict superlevel indicator 1[p(x) > tau] */
        if (p > tau_q15) {
            a_tau++;
        }
        if (p >= top1) {
            top2 = top1;
            top1 = p;
        } else if (p > top2) {
            top2 = p;
        }
        /* Scale Q15 -> Q14 so sum(p^4) <= 16 * 2^56 = 2^60 << 2^64 (provably overflow-free). */
        p_q14 = (uint64_t)(p >> 1);
        p2 = p_q14 * p_q14;
        p4 = p2 * p2;
        sum_p4_q56 += p4;
    }

    sqrt_once = dri_isqrt64(sum_p4_q56);
    phi4_q14 = dri_isqrt64((uint64_t)sqrt_once);
    phi4_q15 = phi4_q14 << 1;
    if (phi4_q15 > 32768u) {
        phi4_q15 = 32768u;
    }

    /* Advisory Operational Metacognition decision gate */
    if (a_tau == 0u) {
        gate = (uint8_t)DRI_COMMS_GATE_ABSTAIN;
    } else if (a_tau == 1u && phi4_q15 >= (uint32_t)phi4_commit_q15) {
        gate = (uint8_t)DRI_COMMS_GATE_ANSWER;
    } else {
        gate = (uint8_t)DRI_COMMS_GATE_GATHER_MORE;
    }

    out->a_tau = a_tau;
    out->phi4_q15 = (uint16_t)phi4_q15;
    out->max_p_q15 = top1;
    out->margin_q15 = (uint16_t)(top1 - top2);
    out->gate_verdict = gate;
    out->advisory_only = (uint8_t)DRI_ADVISORY_ONLY;

    ctx->last_a_tau = (uint16_t)a_tau;
    ctx->last_phi4_q15 = (uint16_t)phi4_q15;
    ctx->last_gate_verdict = gate;

    if (gate == (uint8_t)DRI_COMMS_GATE_ABSTAIN) {
        return DRI_ERR_COMMS_ABSTAIN_GATE;
    }
    return DRI_OK;
}

int32_t dri_comms_check_loopback_host(dri_comms_ctx_t *ctx, const char *host) {
    if (ctx == NULL || host == NULL || host[0] == '\0') {
        if (ctx != NULL) {
            ctx->loopback_denials++;
        }
        return DRI_ERR_COMMS_NON_LOOPBACK;
    }
    if (strcmp(host, "127.0.0.1") == 0 ||
        strcmp(host, "localhost") == 0 ||
        strcmp(host, "::1") == 0 ||
        strcmp(host, "[::1]") == 0) {
        return DRI_OK;
    }
    ctx->loopback_denials++;
    return DRI_ERR_COMMS_NON_LOOPBACK;
}

int32_t dri_comms_band14_pack(dri_comms_ctx_t *ctx, const uint8_t *payload,
                              uint16_t payload_len, uint8_t *out_wire,
                              uint16_t wire_cap, uint16_t *out_wire_len) {
    uint16_t total_len;
    uint8_t flags = 0u;
    uint32_t crc;

    if (ctx == NULL || out_wire == NULL || out_wire_len == NULL) {
        return DRI_ERR_INVALID;
    }
    if (payload_len > DRI_COMMS_BAND14_PAYLOAD_MAX) {
        return DRI_ERR_INVALID;
    }
    if (payload_len > 0u && payload == NULL) {
        return DRI_ERR_INVALID;
    }
    total_len = (uint16_t)(DRI_COMMS_BAND14_HDR_BYTES + payload_len + 4u);
    if (wire_cap < total_len) {
        return DRI_ERR_FULL;
    }

    flags |= 0x01u; /* DRI_ADVISORY_ONLY bit */
    if (ctx->band14_ddil_mode) {
        flags |= 0x02u;
    }
    if (ctx->dead_mic_tripped) {
        flags |= 0x04u;
    }

    ctx->band14_tx_count++;
    put_u32_le(out_wire + 0u, DRI_COMMS_BAND14_MAGIC);
    put_u32_le(out_wire + 4u, ctx->band14_tx_count);
    out_wire[8] = ctx->state;
    out_wire[9] = ctx->last_gate_verdict;
    out_wire[10] = flags;
    out_wire[11] = 0u;
    put_u16_le(out_wire + 12u, ctx->last_a_tau);
    put_u16_le(out_wire + 14u, ctx->last_phi4_q15);
    put_u16_le(out_wire + 16u, payload_len);
    put_u16_le(out_wire + 18u, 0u);
    if (payload_len > 0u) {
        memcpy(out_wire + DRI_COMMS_BAND14_HDR_BYTES, payload, payload_len);
    }

    crc = dri_crc32c_hw(0u, out_wire, (size_t)(DRI_COMMS_BAND14_HDR_BYTES + payload_len));
    put_u32_le(out_wire + DRI_COMMS_BAND14_HDR_BYTES + payload_len, crc);
    *out_wire_len = total_len;
    return DRI_OK;
}

int32_t dri_comms_band14_unpack(dri_comms_ctx_t *ctx, const uint8_t *wire,
                                uint16_t wire_len, dri_band14_frame_t *out_frame) {
    uint32_t magic;
    uint16_t plen;
    uint32_t expected_crc;
    uint32_t actual_crc;

    if (ctx == NULL || wire == NULL || out_frame == NULL) {
        return DRI_ERR_INVALID;
    }
    memset(out_frame, 0, sizeof(*out_frame));

    if (wire_len < (DRI_COMMS_BAND14_HDR_BYTES + 4u)) {
        ctx->band14_crc_errors++;
        return DRI_ERR_COMMS_BAD_FRAME;
    }
    magic = get_u32_le(wire + 0u);
    if (magic != DRI_COMMS_BAND14_MAGIC) {
        ctx->band14_crc_errors++;
        return DRI_ERR_COMMS_BAD_FRAME;
    }
    plen = get_u16_le(wire + 16u);
    if (plen > DRI_COMMS_BAND14_PAYLOAD_MAX ||
        (uint16_t)(DRI_COMMS_BAND14_HDR_BYTES + plen + 4u) != wire_len) {
        ctx->band14_crc_errors++;
        return DRI_ERR_COMMS_BAD_FRAME;
    }

    expected_crc = get_u32_le(wire + DRI_COMMS_BAND14_HDR_BYTES + plen);
    actual_crc = dri_crc32c_hw(0u, wire, (size_t)(DRI_COMMS_BAND14_HDR_BYTES + plen));
    if (expected_crc != actual_crc) {
        ctx->band14_crc_errors++;
        return DRI_ERR_CRC_MISMATCH;
    }

    out_frame->magic = magic;
    out_frame->seq = get_u32_le(wire + 4u);
    out_frame->state = wire[8];
    out_frame->gate_verdict = wire[9];
    out_frame->flags = wire[10];
    out_frame->reserved = wire[11];
    out_frame->a_tau = get_u16_le(wire + 12u);
    out_frame->phi4_q15 = get_u16_le(wire + 14u);
    out_frame->payload_len = plen;
    out_frame->hdr_pad = get_u16_le(wire + 18u);
    if (plen > 0u) {
        memcpy(out_frame->payload, wire + DRI_COMMS_BAND14_HDR_BYTES, plen);
    }
    out_frame->crc32c = actual_crc;
    ctx->band14_rx_count++;
    return DRI_OK;
}

int32_t dri_comms_record_turn(dri_comms_ctx_t *ctx, uint8_t role,
                              const char *text, uint64_t tsc) {
    dri_comms_turn_t *slot;
    size_t n = 0u;
    uint32_t slot_idx;
    uint32_t chain;

    if (ctx == NULL || role > (uint8_t)DRI_COMMS_ROLE_AI) {
        return DRI_ERR_INVALID;
    }
    ctx->ledger_seq++;
    slot_idx = ctx->ledger_head % DRI_COMMS_LEDGER_CAP;
    slot = &ctx->ledger[slot_idx];
    memset(slot, 0, sizeof(*slot));

    slot->seq = ctx->ledger_seq;
    slot->tsc = tsc;
    slot->role = role;
    slot->state = ctx->state;
    slot->gate_verdict = ctx->last_gate_verdict;
    slot->dead_mic_veto = ctx->dead_mic_tripped;
    slot->a_tau = ctx->last_a_tau;
    slot->phi4_q15 = ctx->last_phi4_q15;

    if (text != NULL) {
        n = strlen(text);
        if (n >= DRI_COMMS_TEXT_MAX) {
            n = DRI_COMMS_TEXT_MAX - 1u;
        }
        if (n > 0u) {
            memcpy(slot->text, text, n);
        }
        slot->text[n] = '\0';
    }

    /* Chain Castagnoli CRC-32C across prior digest + turn header + text. */
    chain = dri_crc32c_hw(ctx->ledger_chain_crc32c, (const uint8_t *)&slot->seq, sizeof(slot->seq));
    chain = dri_crc32c_hw(chain, (const uint8_t *)&slot->role, 4u);
    chain = dri_crc32c_hw(chain, (const uint8_t *)slot->text, n);
    slot->chain_crc32c = chain;
    ctx->ledger_chain_crc32c = chain;

    ctx->ledger_head = (ctx->ledger_head + 1u) % DRI_COMMS_LEDGER_CAP;
    if (ctx->ledger_count < DRI_COMMS_LEDGER_CAP) {
        ctx->ledger_count++;
    }
    return DRI_OK;
}

const dri_comms_turn_t *dri_comms_latest_turn(const dri_comms_ctx_t *ctx) {
    uint32_t prev_idx;

    if (ctx == NULL || ctx->ledger_count == 0u) {
        return NULL;
    }
    prev_idx = (ctx->ledger_head + DRI_COMMS_LEDGER_CAP - 1u) % DRI_COMMS_LEDGER_CAP;
    return &ctx->ledger[prev_idx];
}
