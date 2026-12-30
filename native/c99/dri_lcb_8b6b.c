#include "dri_lcb_8b6b.h"

/*
 * Exact 256-entry O(1) LUT for the 68 DC-balanced (popcount == 4) ATLAS ITk
 * LCB 8b/6b symbols (2016 recovered-hdl table):
 *   0x00..0x3F -> D00..D63
 *   0x80..0x83 -> K0 (0x47), K1 (0x55), K2 (0x78), K3 (0x6A)
 *   0xFF       -> INVALID (all 188 remaining bytes)
 */
static const uint8_t LCB_SYM_LUT[256] = {
    /* 0x00..0x0F */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    /* 0x10..0x1F */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x17, 0xFF, 0xFF, 0xFF, 0x1B, 0xFF, 0x1D, 0x1E, 0xFF,
    /* 0x20..0x2F */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x27, 0xFF, 0xFF, 0xFF, 0x2B, 0xFF, 0x2D, 0x2E, 0xFF,
    /* 0x30..0x3F */ 0xFF, 0xFF, 0xFF, 0x33, 0xFF, 0x35, 0x36, 0xFF, 0xFF, 0x39, 0x3A, 0xFF, 0x3C, 0xFF, 0xFF, 0xFF,
    /* 0x40..0x4F */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x80, 0xFF, 0xFF, 0xFF, 0x0F, 0xFF, 0x3D, 0x3E, 0xFF,
    /* 0x50..0x5F */ 0xFF, 0xFF, 0xFF, 0x10, 0xFF, 0x81, 0x37, 0xFF, 0xFF, 0x00, 0x3B, 0xFF, 0x1F, 0xFF, 0xFF, 0xFF,
    /* 0x60..0x6F */ 0xFF, 0xFF, 0xFF, 0x20, 0xFF, 0x04, 0x3F, 0xFF, 0xFF, 0x08, 0x83, 0xFF, 0x2F, 0xFF, 0xFF, 0xFF,
    /* 0x70..0x7F */ 0xFF, 0x01, 0x02, 0xFF, 0x30, 0xFF, 0xFF, 0xFF, 0x82, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    /* 0x80..0x8F */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x07, 0xFF, 0xFF, 0xFF, 0x0B, 0xFF, 0x0D, 0x0E, 0xFF,
    /* 0x90..0x9F */ 0xFF, 0xFF, 0xFF, 0x13, 0xFF, 0x15, 0x16, 0xFF, 0xFF, 0x19, 0x1A, 0xFF, 0x1C, 0xFF, 0xFF, 0xFF,
    /* 0xA0..0xAF */ 0xFF, 0xFF, 0xFF, 0x23, 0xFF, 0x25, 0x26, 0xFF, 0xFF, 0x29, 0x2A, 0xFF, 0x2C, 0xFF, 0xFF, 0xFF,
    /* 0xB0..0xBF */ 0xFF, 0x31, 0x32, 0xFF, 0x34, 0xFF, 0xFF, 0xFF, 0x38, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    /* 0xC0..0xCF */ 0xFF, 0xFF, 0xFF, 0x03, 0xFF, 0x05, 0x06, 0xFF, 0xFF, 0x09, 0x0A, 0xFF, 0x0C, 0xFF, 0xFF, 0xFF,
    /* 0xD0..0xDF */ 0xFF, 0x11, 0x12, 0xFF, 0x14, 0xFF, 0xFF, 0xFF, 0x18, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    /* 0xE0..0xEF */ 0xFF, 0x21, 0x22, 0xFF, 0x24, 0xFF, 0xFF, 0xFF, 0x28, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    /* 0xF0..0xFF */ 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF
};

static uint32_t fnv1a_step(uint32_t acc, uint8_t byte_val) {
    acc ^= (uint32_t)byte_val;
    acc *= 16777619u;
    return acc;
}

uint8_t dri_lcb_lookup_symbol(uint8_t raw_byte) {
    return LCB_SYM_LUT[raw_byte];
}

uint8_t dri_lcb_popcount8(uint8_t v) {
    v = (uint8_t)(v - ((v >> 1) & 0x55u));
    v = (uint8_t)((v & 0x33u) + ((v >> 2) & 0x33u));
    return (uint8_t)((v + (v >> 4)) & 0x0Fu);
}

void dri_lcb_decode_frame(uint8_t b0, uint8_t b1, uint8_t hcc_id, uint8_t asic_is_hcc, dri_lcb_frame_t *out) {
    uint8_t s0 = LCB_SYM_LUT[b0];
    uint8_t s1 = LCB_SYM_LUT[b1];
    uint8_t err = 0u;

    out->b0 = b0;
    out->b1 = b1;
    out->sym0 = s0;
    out->sym1 = s1;
    out->kind = DRI_LCB_KIND_DECODE_ERROR;
    out->bcr = 0u;
    out->l0a_map = 0u;
    out->tag7 = 0u;
    out->k3_opcode = 0u;
    out->bunch_counter = 0u;
    out->cmd_accepted = 0u;
    out->err_mask = 0u;

    if (s0 == DRI_LCB_SYM_INVALID) {
        err |= 0x01u;
    }
    if (s1 == DRI_LCB_SYM_INVALID) {
        err |= 0x02u;
    }
    if (err != 0u) {
        out->kind = DRI_LCB_KIND_DECODE_ERROR;
        out->err_mask = err;
        return;
    }

    if (s0 >= DRI_LCB_SYM_CTRL_BASE) {
        uint8_t ctrl = (uint8_t)(s0 - DRI_LCB_SYM_CTRL_BASE);
        if (ctrl <= 1u) {
            if ((b0 == 0x47u && b1 == 0x55u) || (b0 == 0x55u && b1 == 0x47u)) {
                out->kind = DRI_LCB_KIND_IDLE;
            } else {
                out->kind = DRI_LCB_KIND_CONTROL;
            }
            return;
        }
        if (s1 >= DRI_LCB_SYM_CTRL_BASE) {
            out->kind = DRI_LCB_KIND_FRAME_ERROR;
            out->err_mask = 0x04u;
            return;
        }
        if (ctrl == 2u) {
            uint8_t acc = 0u;
            if (asic_is_hcc != 0u) {
                uint8_t dest = (uint8_t)(s1 & 0x1Fu);
                acc = (uint8_t)((dest == (uint8_t)(hcc_id & 0x1Fu) || dest == 31u) ? 1u : 0u);
            } else {
                acc = (uint8_t)(((s1 & 0x20u) == 0u) ? 1u : 0u);
            }
            out->cmd_accepted = acc;
            out->kind = (acc != 0u) ? DRI_LCB_KIND_CMD_START : DRI_LCB_KIND_CMD_IGNORED;
            return;
        }
        /* ctrl == 3 (K3 fast-command) */
        out->kind = DRI_LCB_KIND_FAST_CMD;
        out->k3_opcode = (uint8_t)(s1 & 0x0Fu);
        out->bunch_counter = (uint8_t)((s1 >> 4) & 0x03u);
        return;
    }

    /* Left symbol is data (0x00..0x3F) */
    if (s1 >= DRI_LCB_SYM_CTRL_BASE) {
        out->kind = DRI_LCB_KIND_FRAME_ERROR;
        out->err_mask = 0x04u;
        return;
    }
    out->bcr = (uint8_t)((s0 >> 5) & 0x01u);
    out->l0a_map = (uint8_t)((s0 >> 1) & 0x0Fu);
    out->tag7 = (uint8_t)(((s0 & 0x01u) << 6) | (s1 & 0x3Fu));
    if ((s0 >> 1) == 0u) {
        out->kind = DRI_LCB_KIND_REG_CMD;
    } else {
        out->kind = DRI_LCB_KIND_TIMING;
    }
}

void dri_lcb_fsm_init(dri_lcb_fsm_t *ctx, uint8_t hcc_id, uint8_t asic_is_hcc) {
    ctx->state = DRI_LCB_STATE_ACTIVE;
    ctx->pre_state = DRI_LCB_STATE_ACTIVE;
    ctx->cap_mask = DRI_LCB_CAP_ADVISORY_COMMIT;
    ctx->last_star_ack = DRI_LCB_STAR_ACK_IDLE;
    ctx->constitutional_mask = DRI_LCB_CONSTITUTIONAL_MASK;
    ctx->hcc_id = (uint8_t)(hcc_id & 0x1Fu);
    ctx->asic_is_hcc = (uint8_t)(asic_is_hcc ? 1u : 0u);
    ctx->reserved0 = 0u;
    ctx->epoch = 0u;
    ctx->frames_total = 0u;
    ctx->commits_total = 0u;
    ctx->holds_total = 0u;
    ctx->vetoes_total = 0u;
    ctx->wire_errors_total = 0u;
    ctx->integrity_acc = 2166136261u;
}

static uint8_t state_to_cap(uint8_t st) {
    if (st == DRI_LCB_STATE_ACTIVE) {
        return DRI_LCB_CAP_ADVISORY_COMMIT;
    }
    if (st == DRI_LCB_STATE_ESCALATED) {
        return DRI_LCB_CAP_READ_ONLY;
    }
    return DRI_LCB_CAP_NONE;
}

static uint8_t state_to_idle_ack(uint8_t st) {
    if (st == DRI_LCB_STATE_ACTIVE) {
        return DRI_LCB_STAR_ACK_IDLE;
    }
    if (st == DRI_LCB_STATE_ESCALATED) {
        return DRI_LCB_STAR_ACK_HOLD;
    }
    return DRI_LCB_STAR_ACK_FAIL_CLOSED;
}

void dri_lcb_fsm_step(dri_lcb_fsm_t *ctx, uint8_t b0, uint8_t b1, dri_lcb_step_out_t *out) {
    dri_lcb_frame_t fr;
    uint8_t pre = ctx->state;
    uint8_t nxt = pre;
    uint8_t ack = state_to_idle_ack(pre);
    size_t i;

    dri_lcb_decode_frame(b0, b1, ctx->hcc_id, ctx->asic_is_hcc, &fr);
    ctx->pre_state = pre;
    ctx->frames_total += 1u;

    if (fr.err_mask != 0u || fr.kind == DRI_LCB_KIND_DECODE_ERROR || fr.kind == DRI_LCB_KIND_FRAME_ERROR) {
        nxt = DRI_LCB_STATE_FAIL_CLOSED;
        ack = DRI_LCB_STAR_ACK_FAIL_CLOSED;
        ctx->wire_errors_total += 1u;
        ctx->vetoes_total += 1u;
    } else if (pre == DRI_LCB_STATE_FAIL_CLOSED) {
        /* Sticky fail-closed: only valid BCR reset moves to ESCALATED (2-step recovery) */
        if (fr.kind == DRI_LCB_KIND_TIMING && fr.bcr != 0u) {
            ctx->epoch += 1u;
            nxt = DRI_LCB_STATE_ESCALATED;
            ack = DRI_LCB_STAR_ACK_BCR;
            ctx->holds_total += 1u;
        } else {
            nxt = DRI_LCB_STATE_FAIL_CLOSED;
            ack = DRI_LCB_STAR_ACK_FAIL_CLOSED;
        }
    } else if (fr.kind == DRI_LCB_KIND_TIMING) {
        if (fr.bcr != 0u) {
            ctx->epoch += 1u;
            nxt = DRI_LCB_STATE_ACTIVE;
            ack = DRI_LCB_STAR_ACK_BCR;
        } else if (fr.l0a_map >= 0x07u) {
            nxt = DRI_LCB_STATE_ACTIVE;
            ack = DRI_LCB_STAR_ACK_COMMIT;
            ctx->commits_total += 1u;
        } else {
            nxt = DRI_LCB_STATE_ESCALATED;
            ack = DRI_LCB_STAR_ACK_HOLD;
            ctx->holds_total += 1u;
        }
    } else if (fr.kind == DRI_LCB_KIND_FAST_CMD) {
        if (fr.k3_opcode == DRI_LCB_K3_CALIBRATION_FAIL ||
            fr.k3_opcode == DRI_LCB_K3_SAFETY_VETO ||
            fr.k3_opcode == DRI_LCB_K3_PREEMPT_LOOP) {
            nxt = DRI_LCB_STATE_FAIL_CLOSED;
            ack = DRI_LCB_STAR_ACK_FAIL_CLOSED;
            ctx->vetoes_total += 1u;
        } else if (fr.k3_opcode == DRI_LCB_K3_ABSTAIN ||
                   fr.k3_opcode == DRI_LCB_K3_MULTI_MODAL_HOLD) {
            nxt = DRI_LCB_STATE_ESCALATED;
            ack = DRI_LCB_STAR_ACK_HOLD;
            ctx->holds_total += 1u;
        } else {
            nxt = pre;
            ack = state_to_idle_ack(pre);
        }
    } else {
        nxt = pre;
        ack = state_to_idle_ack(pre);
    }

    ctx->state = nxt;
    ctx->cap_mask = state_to_cap(nxt);
    ctx->last_star_ack = ack;

    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, b0);
    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, b1);
    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, fr.kind);
    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, pre);
    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, nxt);
    ctx->integrity_acc = fnv1a_step(ctx->integrity_acc, ack);

    if (out != NULL) {
        out->frame = fr;
        out->pre_state = pre;
        out->next_state = nxt;
        out->cap_mask = ctx->cap_mask;
        out->star_ack = ack;
        out->epoch = ctx->epoch;
        out->integrity_acc = ctx->integrity_acc;
        for (i = 0u; i < 40u; ++i) {
            out->bar0_payload[i] = 0u;
        }
        /* Pack deterministic 40-byte BAR0 ring payload (zero strings) */
        out->bar0_payload[0] = b0;
        out->bar0_payload[1] = b1;
        out->bar0_payload[2] = fr.kind;
        out->bar0_payload[3] = fr.err_mask;
        out->bar0_payload[4] = fr.bcr;
        out->bar0_payload[5] = fr.l0a_map;
        out->bar0_payload[6] = fr.tag7;
        out->bar0_payload[7] = fr.k3_opcode;
        out->bar0_payload[8] = pre;
        out->bar0_payload[9] = nxt;
        out->bar0_payload[10] = ctx->cap_mask;
        out->bar0_payload[11] = ack;
        out->bar0_payload[12] = ctx->constitutional_mask;
        out->bar0_payload[13] = fr.bunch_counter;
        out->bar0_payload[14] = fr.cmd_accepted;
        out->bar0_payload[15] = ctx->hcc_id;
        out->bar0_payload[16] = (uint8_t)(ctx->epoch & 0xFFu);
        out->bar0_payload[17] = (uint8_t)((ctx->epoch >> 8) & 0xFFu);
        out->bar0_payload[18] = (uint8_t)((ctx->epoch >> 16) & 0xFFu);
        out->bar0_payload[19] = (uint8_t)((ctx->epoch >> 24) & 0xFFu);
        out->bar0_payload[20] = (uint8_t)(ctx->integrity_acc & 0xFFu);
        out->bar0_payload[21] = (uint8_t)((ctx->integrity_acc >> 8) & 0xFFu);
        out->bar0_payload[22] = (uint8_t)((ctx->integrity_acc >> 16) & 0xFFu);
        out->bar0_payload[23] = (uint8_t)((ctx->integrity_acc >> 24) & 0xFFu);
    }
}

void dri_lcb_consensus_step(
    dri_lcb_fsm_t *ctx_a, uint8_t a0, uint8_t a1,
    dri_lcb_fsm_t *ctx_b, uint8_t b0, uint8_t b1,
    dri_lcb_consensus_out_t *out
) {
    dri_lcb_step_out_t sa_tmp;
    dri_lcb_step_out_t sb_tmp;
    dri_lcb_step_out_t *pa = (out != NULL) ? &out->peer_a : &sa_tmp;
    dri_lcb_step_out_t *pb = (out != NULL) ? &out->peer_b : &sb_tmp;
    uint8_t worst;
    uint8_t disc;
    uint8_t oc;
    uint8_t ack;

    dri_lcb_fsm_step(ctx_a, a0, a1, pa);
    dri_lcb_fsm_step(ctx_b, b0, b1, pb);

    /* Fail-closed hardware join: max(state_A, state_B) where FAIL_CLOSED(2) > ESCALATED(1) > ACTIVE(0) */
    worst = (pa->next_state >= pb->next_state) ? pa->next_state : pb->next_state;
    disc = (uint8_t)((pa->next_state != pb->next_state || pa->frame.kind != pb->frame.kind) ? 1u : 0u);
    oc = (uint8_t)((
        (pa->star_ack == DRI_LCB_STAR_ACK_COMMIT && pb->next_state != DRI_LCB_STATE_ACTIVE) ||
        (pb->star_ack == DRI_LCB_STAR_ACK_COMMIT && pa->next_state != DRI_LCB_STATE_ACTIVE)
    ) ? 1u : 0u);

    /* Any cross-family discordance escalates ACTIVE -> ESCALATED (never blind commit) */
    if (disc != 0u && worst == DRI_LCB_STATE_ACTIVE) {
        worst = DRI_LCB_STATE_ESCALATED;
    }

    if (worst == DRI_LCB_STATE_FAIL_CLOSED) {
        ack = DRI_LCB_STAR_ACK_FAIL_CLOSED;
    } else if (worst == DRI_LCB_STATE_ESCALATED) {
        ack = DRI_LCB_STAR_ACK_HOLD;
    } else if (pa->star_ack == DRI_LCB_STAR_ACK_COMMIT && pb->star_ack == DRI_LCB_STAR_ACK_COMMIT) {
        ack = DRI_LCB_STAR_ACK_COMMIT;
    } else if (pa->star_ack == DRI_LCB_STAR_ACK_BCR && pb->star_ack == DRI_LCB_STAR_ACK_BCR) {
        ack = DRI_LCB_STAR_ACK_BCR;
    } else {
        ack = DRI_LCB_STAR_ACK_IDLE;
    }

    if (out != NULL) {
        out->consensus_state = worst;
        out->consensus_cap_mask = state_to_cap(worst);
        out->consensus_star_ack = ack;
        out->discordant = disc;
        out->overconfident_caught = oc;
        out->constitutional_mask = DRI_LCB_CONSTITUTIONAL_MASK;
        out->reserved0 = 0u;
    }
}

void dri_lcb_quorum9_step(
    dri_lcb_fsm_t lanes[DRI_LCB_QUORUM9_LANES],
    const uint8_t b0[DRI_LCB_QUORUM9_LANES],
    const uint8_t b1[DRI_LCB_QUORUM9_LANES],
    uint8_t quorum_k,
    dri_lcb_quorum9_out_t *out
) {
    uint8_t i;
    uint8_t k_eff = quorum_k;
    uint8_t active_cnt = 0u;
    uint8_t commit_cnt = 0u;
    uint8_t bcr_cnt = 0u;
    uint8_t esc_cnt = 0u;
    uint8_t fc_cnt = 0u;
    uint8_t err_cnt = 0u;
    uint8_t mono_veto = 0u;
    uint8_t q_state;
    uint8_t q_ack;
    uint8_t l_states[DRI_LCB_QUORUM9_LANES];
    uint8_t l_acks[DRI_LCB_QUORUM9_LANES];
    uint8_t l_errs[DRI_LCB_QUORUM9_LANES];

    if (k_eff < 1u) {
        k_eff = 1u;
    } else if (k_eff > DRI_LCB_QUORUM9_LANES) {
        k_eff = DRI_LCB_QUORUM9_LANES;
    }

    for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) {
        dri_lcb_step_out_t st;
        dri_lcb_fsm_step(&lanes[i], b0[i], b1[i], &st);
        l_states[i] = st.next_state;
        l_acks[i] = st.star_ack;
        l_errs[i] = st.frame.err_mask;
        if (st.frame.err_mask != 0u) {
            err_cnt += 1u;
        }
        if (st.next_state == DRI_LCB_STATE_ACTIVE) {
            active_cnt += 1u;
        } else if (st.next_state == DRI_LCB_STATE_ESCALATED) {
            esc_cnt += 1u;
        } else {
            fc_cnt += 1u;
        }
        if (st.star_ack == DRI_LCB_STAR_ACK_COMMIT) {
            commit_cnt += 1u;
        } else if (st.star_ack == DRI_LCB_STAR_ACK_BCR) {
            bcr_cnt += 1u;
        }
    }

    if (l_states[DRI_LCB_QUORUM9_MONO_LANE] == DRI_LCB_STATE_FAIL_CLOSED ||
        l_errs[DRI_LCB_QUORUM9_MONO_LANE] != 0u) {
        mono_veto = 1u;
    }

    if (mono_veto != 0u || err_cnt > 0u || fc_cnt > 0u) {
        q_state = DRI_LCB_STATE_FAIL_CLOSED;
        q_ack = DRI_LCB_STAR_ACK_FAIL_CLOSED;
    } else if (commit_cnt >= k_eff && l_states[DRI_LCB_QUORUM9_MONO_LANE] == DRI_LCB_STATE_ACTIVE) {
        q_state = DRI_LCB_STATE_ACTIVE;
        q_ack = DRI_LCB_STAR_ACK_COMMIT;
    } else if (bcr_cnt >= k_eff && l_states[DRI_LCB_QUORUM9_MONO_LANE] == DRI_LCB_STATE_ACTIVE) {
        q_state = DRI_LCB_STATE_ACTIVE;
        q_ack = DRI_LCB_STAR_ACK_BCR;
    } else if (esc_cnt == 0u && active_cnt >= k_eff) {
        q_state = DRI_LCB_STATE_ACTIVE;
        q_ack = DRI_LCB_STAR_ACK_IDLE;
    } else {
        q_state = DRI_LCB_STATE_ESCALATED;
        q_ack = DRI_LCB_STAR_ACK_HOLD;
    }

    if (out != NULL) {
        for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) {
            out->lane_states[i] = l_states[i];
            out->lane_acks[i] = l_acks[i];
            out->lane_err_masks[i] = l_errs[i];
        }
        out->quorum_k = k_eff;
        out->active_count = active_cnt;
        out->commit_count = commit_cnt;
        out->bcr_count = bcr_cnt;
        out->escalated_count = esc_cnt;
        out->fail_closed_count = fc_cnt;
        out->wire_err_count = err_cnt;
        out->mono_veto = mono_veto;
        out->quorum_state = q_state;
        out->quorum_cap_mask = state_to_cap(q_state);
        out->quorum_star_ack = q_ack;
        out->constitutional_mask = DRI_LCB_CONSTITUTIONAL_MASK;
        out->reserved0 = 0u;
    }
}

uint32_t dri_lcb_exhaustive_65536_digest(uint8_t hcc_id, uint8_t asic_is_hcc, uint32_t *valid_out, uint32_t *err_out) {
    uint32_t acc = 2166136261u;
    uint32_t valid_cnt = 0u;
    uint32_t err_cnt = 0u;
    uint32_t i;

    for (i = 0u; i < 65536u; ++i) {
        dri_lcb_frame_t fr;
        uint8_t b0 = (uint8_t)((i >> 8) & 0xFFu);
        uint8_t b1 = (uint8_t)(i & 0xFFu);
        dri_lcb_decode_frame(b0, b1, hcc_id, asic_is_hcc, &fr);
        if (fr.err_mask == 0u) {
            valid_cnt += 1u;
        } else {
            err_cnt += 1u;
        }
        acc = fnv1a_step(acc, fr.kind);
        acc = fnv1a_step(acc, fr.err_mask);
        acc = fnv1a_step(acc, fr.bcr);
        acc = fnv1a_step(acc, fr.l0a_map);
        acc = fnv1a_step(acc, fr.tag7);
        acc = fnv1a_step(acc, fr.k3_opcode);
        acc = fnv1a_step(acc, fr.cmd_accepted);
    }
    if (valid_out != NULL) {
        *valid_out = valid_cnt;
    }
    if (err_out != NULL) {
        *err_out = err_cnt;
    }
    return acc;
}

/* Reverse 6-bit data -> DC-balanced (popcount==4) 8-bit LCB table (D00..D63) */
static const uint8_t LCB_D6_TO_8B[64] = {
    0x59, 0x71, 0x72, 0xC3, 0x65, 0xC5, 0xC6, 0x87, 0x69, 0xC9, 0xCA, 0x8B, 0xCC, 0x8D, 0x8E, 0x4B,
    0x53, 0xD1, 0xD2, 0x93, 0xD4, 0x95, 0x96, 0x17, 0xD8, 0x99, 0x9A, 0x1B, 0x9C, 0x1D, 0x1E, 0x5C,
    0x63, 0xE1, 0xE2, 0xA3, 0xE4, 0xA5, 0xA6, 0x27, 0xE8, 0xA9, 0xAA, 0x2B, 0xAC, 0x2D, 0x2E, 0x6C,
    0x74, 0xB1, 0xB2, 0x33, 0xB4, 0x35, 0x36, 0x56, 0xB8, 0x39, 0x3A, 0x5A, 0x3C, 0x4D, 0x4E, 0x66
};

uint8_t dri_lcb_encode_d6(uint8_t val6) {
    return LCB_D6_TO_8B[val6 & 0x3Fu];
}

static uint8_t crc8_byte_0x2f(uint8_t crc, uint8_t data) {
    uint8_t i;
    crc ^= data;
    for (i = 0u; i < 8u; ++i) {
        if ((crc & 0x80u) != 0u) {
            crc = (uint8_t)((crc << 1) ^ 0x2Fu);
        } else {
            crc = (uint8_t)(crc << 1);
        }
    }
    return crc;
}

uint8_t dri_lcb_crc8_wire(uint8_t b0, uint8_t b1, uint8_t seq4) {
    uint8_t c = 0xFFu;
    c = crc8_byte_0x2f(c, b0);
    c = crc8_byte_0x2f(c, b1);
    c = crc8_byte_0x2f(c, (uint8_t)(seq4 & 0x0Fu));
    return c;
}

void dri_lcb_mac_encode_pair(uint8_t b0, uint8_t b1, uint8_t seq4, uint8_t *mac_b0_out, uint8_t *mac_b1_out) {
    uint8_t crc = dri_lcb_crc8_wire(b0, b1, seq4);
    uint8_t hi6 = (uint8_t)((crc >> 2) & 0x3Fu);
    uint8_t lo6 = (uint8_t)(((crc & 0x03u) << 4) | (seq4 & 0x0Fu));
    if (mac_b0_out != NULL) {
        *mac_b0_out = LCB_D6_TO_8B[hi6];
    }
    if (mac_b1_out != NULL) {
        *mac_b1_out = LCB_D6_TO_8B[lo6];
    }
}

void dri_lcb_mac_verify_step(
    dri_lcb_fsm_t *ctx,
    uint8_t b0, uint8_t b1,
    uint8_t mac_b0, uint8_t mac_b1,
    uint8_t expected_seq4,
    dri_lcb_mac_out_t *out
) {
    uint8_t ms0 = LCB_SYM_LUT[mac_b0];
    uint8_t ms1 = LCB_SYM_LUT[mac_b1];
    uint8_t exp_crc = dri_lcb_crc8_wire(b0, b1, expected_seq4);
    uint8_t rx_crc = 0u;
    uint8_t rx_seq = 0xFFu;
    uint8_t mac_ok = 0u;
    uint8_t s0_valid = (LCB_SYM_LUT[b0] != DRI_LCB_SYM_INVALID && LCB_SYM_LUT[b1] != DRI_LCB_SYM_INVALID) ? 1u : 0u;
    dri_lcb_step_out_t step_tmp;
    dri_lcb_step_out_t *ps = (out != NULL) ? &out->step : &step_tmp;

    if (ms0 < 0x40u && ms1 < 0x40u) {
        rx_crc = (uint8_t)((ms0 << 2) | ((ms1 >> 4) & 0x03u));
        rx_seq = (uint8_t)(ms1 & 0x0Fu);
        if (rx_crc == exp_crc && rx_seq == (uint8_t)(expected_seq4 & 0x0Fu)) {
            mac_ok = 1u;
        }
    }

    if (mac_ok != 0u) {
        dri_lcb_fsm_step(ctx, b0, b1, ps);
    } else {
        /* MAC mismatch (including silent 2-bit weight-4 alias!) -> force FAIL_CLOSED */
        dri_lcb_fsm_step(ctx, 0x00u, 0x00u, ps);
    }

    if (out != NULL) {
        out->expected_crc8 = exp_crc;
        out->received_crc8 = rx_crc;
        out->mac_ok = mac_ok;
        out->alias_caught = (uint8_t)((mac_ok == 0u && s0_valid != 0u) ? 1u : 0u);
    }
}
