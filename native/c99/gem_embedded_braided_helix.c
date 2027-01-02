/*
 * Nuclide Research ||| - 7-Tier Embedded Braided Trillion Helix (Zero-Heap C99)
 *
 * Strictly zero heap allocations (zero malloc/calloc/realloc/free).
 * Compiles cleanly under:
 *   gcc -O2 -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined
 *
 * Constitutional Invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 * Axiom: measurement != evidence != belief update != action
 */
#include "gem_embedded_braided_helix.h"

#include <math.h>
#include <string.h>

static uint64_t splitmix64_next(uint64_t *state) {
    uint64_t z = (*state += 0x9e3779b97f4a7c15ULL);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

static double splitmix64_unit(uint64_t *state) {
    /* Deterministic value in [0.0, 1.0) */
    return (double)(splitmix64_next(state) >> 11) * (1.0 / 9007199254740992.0);
}

uint32_t gem_ebh_crc32c(uint32_t init, const void *data, size_t len) {
    const uint8_t *p = (const uint8_t *)data;
    uint32_t crc = ~init;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint32_t)p[i];
        for (int b = 0; b < 8; ++b) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (0x82F63B78u & mask);
        }
    }
    return ~crc;
}

static uint8_t b2_join(uint8_t a, uint8_t b) {
    return (uint8_t)((a | b) & 0x03u);
}

int gem_ebh_verify_b2_identities(void) {
    const uint8_t A = GEM_EBH_B2_ADAPT;
    const uint8_t V = GEM_EBH_B2_ADVANCE;
    const uint8_t S = GEM_EBH_B2_SURPASS;
    if (b2_join(b2_join(A, V), S) != S) return 0;
    if (b2_join(A, S) != S) return 0;
    if (b2_join(V, S) != S) return 0;
    if (b2_join(V, A) != S) return 0;
    if (A == S || V == S || A == V) return 0;
    for (uint8_t x = 0; x < 4u; ++x) {
        if (b2_join(x, x) != x) return 0;
        if (b2_join(x, S) != S) return 0;
        if (b2_join(x, GEM_EBH_B2_IDLE) != x) return 0;
        for (uint8_t y = 0; y < 4u; ++y) {
            if (b2_join(x, y) != b2_join(y, x)) return 0;
            for (uint8_t z = 0; z < 4u; ++z) {
                if (b2_join(b2_join(x, y), z) != b2_join(x, b2_join(y, z))) return 0;
            }
        }
    }
    return 1;
}

/* Build an exact 8x8 orthogonal matrix: Walsh-Hadamard H_8 / sqrt(8) composed with
 * deterministic Givens rotations and sign flips -> exact O(8) unit-norm preservation. */
static void build_ortho_8x8(float block[64], uint64_t *rng_state) {
    static const float h8_inv_sqrt8 = 0.35355339059327373f; /* 1 / sqrt(8) */
    float m[64];
    for (unsigned r = 0; r < 8u; ++r) {
        for (unsigned c = 0; c < 8u; ++c) {
            unsigned bits = r & c;
            unsigned parity = 0u;
            while (bits) {
                parity ^= (bits & 1u);
                bits >>= 1;
            }
            m[r * 8u + c] = parity ? -h8_inv_sqrt8 : h8_inv_sqrt8;
        }
    }
    /* Apply 4 disjoint-pair Givens rotations on rows to make every exon distinct & orthogonal */
    for (unsigned sweep = 0; sweep < 2u; ++sweep) {
        for (unsigned pair = 0; pair < 4u; ++pair) {
            unsigned r0 = (sweep == 0u) ? (pair * 2u) : ((pair * 2u + 1u) & 7u);
            unsigned r1 = (r0 + 1u) & 7u;
            double theta = splitmix64_unit(rng_state) * 6.283185307179586;
            float cs = (float)cos(theta);
            float sn = (float)sin(theta);
            for (unsigned c = 0; c < 8u; ++c) {
                float a = m[r0 * 8u + c];
                float b = m[r1 * 8u + c];
                m[r0 * 8u + c] = cs * a - sn * b;
                m[r1 * 8u + c] = sn * a + cs * b;
            }
        }
    }
    /* Deterministic row sign flips */
    uint64_t signs = splitmix64_next(rng_state);
    for (unsigned r = 0; r < 8u; ++r) {
        float s = ((signs >> r) & 1u) ? -1.0f : 1.0f;
        for (unsigned c = 0; c < 8u; ++c) {
            block[r * 8u + c] = m[r * 8u + c] * s;
        }
    }
}

/* Cyclic Radix-8 braided permutation across 64 lanes (tier-indexed bijective strand braid). */
static uint32_t braid_perm_index(uint32_t tier, uint32_t lane) {
    /* Bijective transpose + cyclic coprime stride over 8x8 grid */
    uint32_t blk = lane / GEM_EBH_RADIX;
    uint32_t off = lane % GEM_EBH_RADIX;
    uint32_t new_blk = (off + tier) & 7u;
    uint32_t new_off = (blk + 3u * tier) & 7u;
    return new_blk * GEM_EBH_RADIX + new_off;
}

static uint64_t pow_u64(uint32_t base, uint32_t exp) {
    uint64_t acc = 1ULL;
    for (uint32_t i = 0; i < exp; ++i) {
        acc *= (uint64_t)base;
    }
    return acc;
}

int gem_ebh_init(gem_ebh_engine_t *eng, uint32_t e_per_tier, uint64_t seed) {
    if (!eng || e_per_tier == 0u || e_per_tier > GEM_EBH_MAX_EXONS) {
        return -1;
    }
    memset(eng, 0, sizeof(*eng));
    eng->e_per_tier = e_per_tier;
    eng->virtual_braid_configs = pow_u64(e_per_tier, GEM_EBH_TIERS);
    eng->physical_bytes = (uint64_t)GEM_EBH_TIERS * (uint64_t)e_per_tier * (uint64_t)GEM_EBH_EXON_FLOATS * (uint64_t)sizeof(float);
    eng->seed = seed;

    uint64_t rng = seed ? seed : 0x20270101A7A0BEEFULL;
    uint32_t crc = 0u;

    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        for (uint32_t e = 0; e < e_per_tier; ++e) {
            for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
                float *blk_ptr = &eng->exons[t][e][b * 64u];
                build_ortho_8x8(blk_ptr, &rng);
            }
            crc = gem_ebh_crc32c(crc, eng->exons[t][e], GEM_EBH_EXON_FLOATS * sizeof(float));
        }
        /* Initialize nested AES Presentation Team window frames (strictly concentric & bounded) */
        eng->aes_frames[t].win_id = (uint16_t)(100u + t);
        eng->aes_frames[t].parent_win_id = (t == 0u) ? 0u : (uint16_t)(100u + t - 1u);
        eng->aes_frames[t].x = (int16_t)(16 + (int16_t)t * 14);
        eng->aes_frames[t].y = (int16_t)(16 + (int16_t)t * 10);
        eng->aes_frames[t].w = (int16_t)(640 - (int16_t)t * 28);
        eng->aes_frames[t].h = (int16_t)(400 - (int16_t)t * 20);
        eng->aes_frames[t].pre_b2_state = GEM_EBH_B2_IDLE;
        eng->aes_frames[t].cur_b2_state = GEM_EBH_B2_IDLE;
        eng->aes_frames[t].causal_delay_ok = 1u;
        eng->aes_frames[t].integrity_fault = 0u;
        eng->pre_latch_b2[t] = GEM_EBH_B2_IDLE;
    }
    eng->germline_crc32c = crc;
    return 0;
}

static uint32_t compute_germline_crc(const gem_ebh_engine_t *eng) {
    uint32_t crc = 0u;
    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        for (uint32_t e = 0; e < eng->e_per_tier; ++e) {
            crc = gem_ebh_crc32c(crc, eng->exons[t][e], GEM_EBH_EXON_FLOATS * sizeof(float));
        }
    }
    return crc;
}

static double vec_l2_norm(const float v[GEM_EBH_DIM]) {
    double s = 0.0;
    for (uint32_t i = 0; i < GEM_EBH_DIM; ++i) {
        s += (double)v[i] * (double)v[i];
    }
    return sqrt(s);
}

/* Single braided tier forward: 8 orthogonal 8x8 blocks followed by bijective strand braid */
static void tier_forward_step(
    const gem_ebh_engine_t *eng,
    uint32_t tier,
    uint32_t exon_idx,
    const float in_vec[GEM_EBH_DIM],
    float out_vec[GEM_EBH_DIM]
) {
    float tmp[GEM_EBH_DIM];
    const float *exon = eng->exons[tier][exon_idx];
    for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
        const float *W = &exon[b * 64u];
        const float *xb = &in_vec[b * GEM_EBH_RADIX];
        float *yb = &tmp[b * GEM_EBH_RADIX];
        for (uint32_t r = 0; r < GEM_EBH_RADIX; ++r) {
            double acc = 0.0;
            for (uint32_t c = 0; c < GEM_EBH_RADIX; ++c) {
                acc += (double)W[r * GEM_EBH_RADIX + c] * (double)xb[c];
            }
            yb[r] = (float)acc;
        }
    }
    for (uint32_t lane = 0; lane < GEM_EBH_DIM; ++lane) {
        out_vec[braid_perm_index(tier, lane)] = tmp[lane];
    }
}

/* Exact Operational Metacognition & Accessible Volume (A_tau, Phi_4, K_band) on 8-block energy simplex */
static void compute_tier_om_metrics(
    const float vec[GEM_EBH_DIM],
    float tau,
    float tau_min,
    float tau_max,
    uint32_t *out_a_tau,
    uint16_t *out_phi4_q15,
    uint16_t *out_kband_q15,
    uint16_t *out_tail_q15
) {
    double block_e[GEM_EBH_BLOCKS];
    double tot = 0.0;
    for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
        double e = 0.0;
        for (uint32_t k = 0; k < GEM_EBH_RADIX; ++k) {
            double v = (double)vec[b * GEM_EBH_RADIX + k];
            e += v * v;
        }
        block_e[b] = e;
        tot += e;
    }
    double probs[GEM_EBH_BLOCKS];
    if (tot <= 1e-18) {
        for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) probs[b] = 1.0 / (double)GEM_EBH_BLOCKS;
    } else {
        for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) probs[b] = block_e[b] / tot;
    }

    uint32_t a_tau = 0u;
    double m4 = 0.0;
    double k_band = 0.0;
    double tail_leak = 0.0;
    for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
        double p = probs[b];
        if (p > (double)tau) a_tau++;
        m4 += p * p * p * p;
        double clipped = (p < (double)tau_max) ? p : (double)tau_max;
        if (clipped > (double)tau_min) {
            k_band += (clipped - (double)tau_min);
        }
        if (p > 0.0 && p < (double)tau_min) {
            tail_leak += p;
        }
    }
    double phi4 = (m4 > 0.0) ? pow(m4, 0.25) : 0.0;
    if (phi4 > 1.0) phi4 = 1.0;
    if (k_band > 1.0) k_band = 1.0;
    if (tail_leak > 1.0) tail_leak = 1.0;

    *out_a_tau = a_tau;
    *out_phi4_q15 = (uint16_t)llround(phi4 * (double)GEM_EBH_Q15_ONE);
    *out_kband_q15 = (uint16_t)llround(k_band * (double)GEM_EBH_Q15_ONE);
    *out_tail_q15 = (uint16_t)llround(tail_leak * (double)GEM_EBH_Q15_ONE);
}

int gem_ebh_verify_dense_oracle(
    const gem_ebh_engine_t *eng,
    const uint32_t exon_path[GEM_EBH_TIERS],
    const float x_in[GEM_EBH_DIM],
    double *out_max_abs_err
) {
    if (!eng || !exon_path || !x_in || !out_max_abs_err) return -1;
    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        if (exon_path[t] >= eng->e_per_tier) return -2;
    }

    /* Materialize literal 64x64 composed matrix M = M_6 * M_5 * ... * M_0 */
    double M[GEM_EBH_DIM][GEM_EBH_DIM];
    double nextM[GEM_EBH_DIM][GEM_EBH_DIM];
    double stepM[GEM_EBH_DIM][GEM_EBH_DIM];

    for (uint32_t r = 0; r < GEM_EBH_DIM; ++r) {
        for (uint32_t c = 0; c < GEM_EBH_DIM; ++c) {
            M[r][c] = (r == c) ? 1.0 : 0.0;
        }
    }

    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        memset(stepM, 0, sizeof(stepM));
        const float *exon = eng->exons[t][exon_path[t]];
        for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
            const float *W = &exon[b * 64u];
            for (uint32_t r = 0; r < GEM_EBH_RADIX; ++r) {
                uint32_t src_row = b * GEM_EBH_RADIX + r;
                uint32_t dst_row = braid_perm_index(t, src_row);
                for (uint32_t c = 0; c < GEM_EBH_RADIX; ++c) {
                    stepM[dst_row][b * GEM_EBH_RADIX + c] = (double)W[r * GEM_EBH_RADIX + c];
                }
            }
        }
        for (uint32_t r = 0; r < GEM_EBH_DIM; ++r) {
            for (uint32_t c = 0; c < GEM_EBH_DIM; ++c) {
                double acc = 0.0;
                for (uint32_t k = 0; k < GEM_EBH_DIM; ++k) {
                    acc += stepM[r][k] * M[k][c];
                }
                nextM[r][c] = acc;
            }
        }
        memcpy(M, nextM, sizeof(M));
    }

    /* Fast braided forward pass */
    float cur[GEM_EBH_DIM];
    float nxt[GEM_EBH_DIM];
    memcpy(cur, x_in, sizeof(cur));
    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        tier_forward_step(eng, t, exon_path[t], cur, nxt);
        memcpy(cur, nxt, sizeof(cur));
    }

    double max_err = 0.0;
    for (uint32_t r = 0; r < GEM_EBH_DIM; ++r) {
        double y_dense = 0.0;
        for (uint32_t c = 0; c < GEM_EBH_DIM; ++c) {
            y_dense += M[r][c] * (double)x_in[c];
        }
        double err = fabs((double)cur[r] - y_dense);
        if (err > max_err) max_err = err;
    }
    *out_max_abs_err = max_err;
    return (max_err < 1e-4) ? 0 : -3;
}

int gem_ebh_run_braid(
    gem_ebh_engine_t *eng,
    const uint32_t exon_path[GEM_EBH_TIERS],
    const float x_in[GEM_EBH_DIM],
    float y_out[GEM_EBH_DIM],
    float tau,
    float tau_min,
    float tau_max,
    uint8_t inject_fault_tier,
    gem_ebh_run_report_t *out_rep
) {
    if (!eng || !exon_path || !x_in || !y_out || !out_rep) return -1;
    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        if (exon_path[t] >= eng->e_per_tier) return -2;
    }

    memset(out_rep, 0, sizeof(*out_rep));
    out_rep->tiers_executed = GEM_EBH_TIERS;
    out_rep->e_per_tier = eng->e_per_tier;
    out_rep->virtual_braid_configs = eng->virtual_braid_configs;
    out_rep->physical_bytes = eng->physical_bytes;
    out_rep->motto_identities_ok = (uint8_t)gem_ebh_verify_b2_identities();

    uint32_t live_germ_crc = compute_germline_crc(eng);
    out_rep->germline_intact_ok = (live_germ_crc == eng->germline_crc32c) ? 1u : 0u;

    double in_norm = vec_l2_norm(x_in);
    out_rep->input_l2_norm = in_norm;

    float cur[GEM_EBH_DIM];
    float nxt[GEM_EBH_DIM];
    memcpy(cur, x_in, sizeof(cur));

    uint8_t running_b2 = GEM_EBH_B2_IDLE;
    uint32_t chain_crc = live_germ_crc;
    uint32_t vdi_idx = 0u;
    uint8_t causal_ok = 1u;

    for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
        out_rep->exon_path[t] = exon_path[t];
        tier_forward_step(eng, t, exon_path[t], cur, nxt);
        double cur_norm = vec_l2_norm(nxt);
        float norm_ratio = (in_norm > 1e-12) ? (float)(cur_norm / in_norm) : 1.0f;

        uint32_t a_tau = 0u;
        uint16_t phi4_q15 = 0u;
        uint16_t kband_q15 = 0u;
        uint16_t tail_q15 = 0u;
        compute_tier_om_metrics(nxt, tau, tau_min, tau_max, &a_tau, &phi4_q15, &kband_q15, &tail_q15);

        /* Epistemic B_2 classification at tier t:
         *   ADAPT   (01): homeostasis preserved within 1e-3 AND A_tau >= 1 AND germline intact
         *   ADVANCE (10): K_band > 0 (active mesoscopic volume) AND Phi_4 > 0
         */
        uint8_t fault_here = (t == inject_fault_tier) || (!out_rep->germline_intact_ok);
        uint8_t adapt_ok = (!fault_here && fabsf(norm_ratio - 1.0f) < 1e-3f && a_tau >= 1u) ? 1u : 0u;
        uint8_t advance_ok = (!fault_here && kband_q15 > 0u && phi4_q15 > 0u) ? 1u : 0u;
        uint8_t obs_b2 = (uint8_t)((adapt_ok ? GEM_EBH_B2_ADAPT : 0u) | (advance_ok ? GEM_EBH_B2_ADVANCE : 0u));

        /* Halbwachs explicit pre(state) causal barrier between tiers */
        uint8_t pre_b2 = eng->pre_latch_b2[t];
        uint8_t next_b2 = fault_here ? GEM_EBH_B2_IDLE : b2_join(b2_join(pre_b2, running_b2), obs_b2);
        eng->pre_latch_b2[t] = next_b2;
        running_b2 = next_b2;

        /* Update AES frame strictly with parent < child DAG ordering (zero cycles) */
        gem_ebh_aes_frame_t *fr = &eng->aes_frames[t];
        if (t > 0u && fr->parent_win_id >= fr->win_id) {
            causal_ok = 0u;
        }
        fr->pre_b2_state = pre_b2;
        fr->cur_b2_state = next_b2;
        fr->causal_delay_ok = causal_ok;
        fr->integrity_fault = fault_here;
        out_rep->aes_frames[t] = *fr;

        /* Emit 4 deterministic VDI 3.1 Appendix-F ops bound to tier t's AES frame & PT slide */
        int16_t bar_w = (int16_t)((fr->w * (int32_t)kband_q15) / (int32_t)GEM_EBH_Q15_ONE);
        if (bar_w < 8) bar_w = 8;
        gem_ebh_vdi_op_t ops[GEM_EBH_VDI_OPS_TIER] = {
            { (uint8_t)t, GEM_EBH_VDI_VR_RECFL, 0u,      next_b2, fr->x, fr->y, (int16_t)(fr->x + fr->w), (int16_t)(fr->y + fr->h) },
            { (uint8_t)t, GEM_EBH_VDI_V_BAR,    next_b2, next_b2, (int16_t)(fr->x + 8), (int16_t)(fr->y + 24), (int16_t)(fr->x + 8 + bar_w), (int16_t)(fr->y + 40) },
            { (uint8_t)t, GEM_EBH_VDI_V_PLINE,  next_b2, next_b2, fr->x, (int16_t)(fr->y + 18), (int16_t)(fr->x + fr->w), (int16_t)(fr->y + 18) },
            { (uint8_t)t, GEM_EBH_VDI_V_GTEXT,  next_b2, next_b2, (int16_t)(fr->x + 10), (int16_t)(fr->y + 14), (int16_t)(fr->x + 180), (int16_t)(fr->y + 14) },
        };
        for (uint32_t oi = 0; oi < GEM_EBH_VDI_OPS_TIER; ++oi) {
            out_rep->vdi_ops[vdi_idx++] = ops[oi];
        }

        gem_ebh_om_tier_t ot;
        memset(&ot, 0, sizeof(ot));
        ot.tier = (uint8_t)t;
        ot.exon_idx = exon_path[t];
        ot.a_tau = a_tau;
        ot.phi4_q15 = phi4_q15;
        ot.k_band_q15 = kband_q15;
        ot.tail_leak_q15 = tail_q15;
        ot.norm_ratio = norm_ratio;
        ot.adapt_ok = adapt_ok;
        ot.advance_ok = advance_ok;
        ot.obs_b2 = obs_b2;
        ot.latched_b2 = next_b2;
        ot.pt_slide_id = (uint16_t)(1u + t);
        chain_crc = gem_ebh_crc32c(chain_crc, nxt, sizeof(nxt));
        chain_crc = gem_ebh_crc32c(chain_crc, &ot, sizeof(ot) - sizeof(ot.tier_crc32c));
        ot.tier_crc32c = chain_crc;
        out_rep->om_tiers[t] = ot;

        memcpy(cur, nxt, sizeof(cur));
    }

    memcpy(y_out, cur, sizeof(cur));
    out_rep->vdi_op_count = vdi_idx;
    out_rep->final_b2_state = running_b2;
    out_rep->surpass_achieved = (running_b2 == GEM_EBH_B2_SURPASS) ? 1u : 0u;
    out_rep->causal_dag_ok = causal_ok;
    out_rep->output_l2_norm = vec_l2_norm(y_out);
    out_rep->homeostasis_ratio = (in_norm > 1e-12) ? (out_rep->output_l2_norm / in_norm) : 1.0;
    out_rep->chain_crc32c = chain_crc;

    double oracle_err = 0.0;
    int oracle_rc = gem_ebh_verify_dense_oracle(eng, exon_path, x_in, &oracle_err);
    out_rep->dense_oracle_max_abs_err = oracle_err;

    out_rep->passed = (
        out_rep->motto_identities_ok == 1u &&
        out_rep->causal_dag_ok == 1u &&
        oracle_rc == 0 &&
        fabs(out_rep->homeostasis_ratio - 1.0) < 1e-4 &&
        ((inject_fault_tier >= GEM_EBH_TIERS && out_rep->germline_intact_ok) ? (out_rep->surpass_achieved == 1u) : (out_rep->surpass_achieved == 0u))
    ) ? 1 : 0;

    return 0;
}

/* --------------------------------------------------------------------------
 * 10^59 Nested Hyper-Braided Helix Implementation (Zero-Heap C99)
 * -------------------------------------------------------------------------- */

/* 256-bit unsigned little-endian multiply-add: acc = acc * mul + add */
static void u256_mul_add(uint64_t acc[4], uint64_t mul, uint64_t add) {
    uint64_t carry = add;
    for (int i = 0; i < 4; ++i) {
        /* Portable C99 32x32->64 split multiply without relying on __uint128_t */
        uint64_t a_lo = acc[i] & 0xFFFFFFFFULL;
        uint64_t a_hi = acc[i] >> 32;
        uint64_t lo_prod = a_lo * mul + (carry & 0xFFFFFFFFULL);
        uint64_t hi_prod = a_hi * mul + (carry >> 32) + (lo_prod >> 32);
        acc[i] = (lo_prod & 0xFFFFFFFFULL) | ((hi_prod & 0xFFFFFFFFULL) << 32);
        carry = hi_prod >> 32;
    }
}

static void apply_root_seed_rotation(
    const gem_ebh_hyper59_engine_t *heng,
    uint32_t seed_idx,
    const float x_in[GEM_EBH_DIM],
    float x_out[GEM_EBH_DIM]
) {
    for (uint32_t p = 0; p < GEM_EBH_HYPER_PAIRS; ++p) {
        float cs = heng->seed_cos[seed_idx][p];
        float sn = heng->seed_sin[seed_idx][p];
        float a = x_in[2u * p];
        float b = x_in[2u * p + 1u];
        x_out[2u * p] = cs * a - sn * b;
        x_out[2u * p + 1u] = sn * a + cs * b;
    }
}

static uint32_t compute_hyper59_germline_crc(const gem_ebh_hyper59_engine_t *heng) {
    uint32_t crc = 0u;
    crc = gem_ebh_crc32c(crc, heng->seed_cos, sizeof(heng->seed_cos));
    crc = gem_ebh_crc32c(crc, heng->seed_sin, sizeof(heng->seed_sin));
    for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
        uint32_t hcrc = compute_germline_crc(&heng->helices[h]);
        crc = gem_ebh_crc32c(crc, &hcrc, sizeof(hcrc));
    }
    return crc;
}

int gem_ebh_hyper59_init(gem_ebh_hyper59_engine_t *heng, uint64_t seed) {
    if (!heng) return -1;
    memset(heng, 0, sizeof(*heng));
    heng->seed_count = GEM_EBH_HYPER_SEEDS;
    heng->helix_count = GEM_EBH_HYPER_HELICES;
    heng->e_per_tier = GEM_EBH_DEFAULT_EXONS;

    uint64_t rng = seed ? (seed ^ 0x59595959A7A0C0DEULL) : 0x2027010159595959ULL;
    for (uint32_t s = 0; s < GEM_EBH_HYPER_SEEDS; ++s) {
        for (uint32_t p = 0; p < GEM_EBH_HYPER_PAIRS; ++p) {
            double theta = splitmix64_unit(&rng) * 6.283185307179586;
            heng->seed_cos[s][p] = (float)cos(theta);
            heng->seed_sin[s][p] = (float)sin(theta);
        }
    }

    uint64_t total_bytes = (uint64_t)(sizeof(heng->seed_cos) + sizeof(heng->seed_sin));
    for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
        if (gem_ebh_init(&heng->helices[h], GEM_EBH_DEFAULT_EXONS, seed + (uint64_t)(h + 1u) * 0x9E3779B97F4A7C15ULL) != 0) {
            return -2;
        }
        total_bytes += heng->helices[h].physical_bytes;
    }
    heng->physical_bytes = total_bytes;
    heng->germline_crc32c = compute_hyper59_germline_crc(heng);
    return 0;
}

static int verify_hyper59_dense_oracle(
    const gem_ebh_hyper59_engine_t *heng,
    uint32_t seed_idx,
    const uint32_t exon_paths[GEM_EBH_HYPER_HELICES][GEM_EBH_TIERS],
    const float x_in[GEM_EBH_DIM],
    const float y_fast[GEM_EBH_DIM],
    double *out_max_abs_err
) {
    double M[GEM_EBH_DIM][GEM_EBH_DIM];
    double nextM[GEM_EBH_DIM][GEM_EBH_DIM];
    double stepM[GEM_EBH_DIM][GEM_EBH_DIM];

    /* Start with root seed orthogonal rotation S_seed */
    memset(M, 0, sizeof(M));
    for (uint32_t p = 0; p < GEM_EBH_HYPER_PAIRS; ++p) {
        double cs = (double)heng->seed_cos[seed_idx][p];
        double sn = (double)heng->seed_sin[seed_idx][p];
        M[2u * p][2u * p] = cs;
        M[2u * p][2u * p + 1u] = -sn;
        M[2u * p + 1u][2u * p] = sn;
        M[2u * p + 1u][2u * p + 1u] = cs;
    }

    /* Left-multiply all 4 x 7 = 28 orthogonal braided tier matrices */
    for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
        const gem_ebh_engine_t *eng = &heng->helices[h];
        for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
            memset(stepM, 0, sizeof(stepM));
            const float *exon = eng->exons[t][exon_paths[h][t]];
            for (uint32_t b = 0; b < GEM_EBH_BLOCKS; ++b) {
                const float *W = &exon[b * 64u];
                for (uint32_t r = 0; r < GEM_EBH_RADIX; ++r) {
                    uint32_t src_row = b * GEM_EBH_RADIX + r;
                    uint32_t dst_row = braid_perm_index(t, src_row);
                    for (uint32_t c = 0; c < GEM_EBH_RADIX; ++c) {
                        stepM[dst_row][b * GEM_EBH_RADIX + c] = (double)W[r * GEM_EBH_RADIX + c];
                    }
                }
            }
            for (uint32_t r = 0; r < GEM_EBH_DIM; ++r) {
                for (uint32_t c = 0; c < GEM_EBH_DIM; ++c) {
                    double acc = 0.0;
                    for (uint32_t k = 0; k < GEM_EBH_DIM; ++k) {
                        acc += stepM[r][k] * M[k][c];
                    }
                    nextM[r][c] = acc;
                }
            }
            memcpy(M, nextM, sizeof(M));
        }
    }

    double max_err = 0.0;
    for (uint32_t r = 0; r < GEM_EBH_DIM; ++r) {
        double y_dense = 0.0;
        for (uint32_t c = 0; c < GEM_EBH_DIM; ++c) {
            y_dense += M[r][c] * (double)x_in[c];
        }
        double err = fabs((double)y_fast[r] - y_dense);
        if (err > max_err) max_err = err;
    }
    *out_max_abs_err = max_err;
    return (max_err < 1e-4) ? 0 : -3;
}

int gem_ebh_hyper59_run(
    gem_ebh_hyper59_engine_t *heng,
    uint32_t seed_idx,
    const uint32_t exon_paths[GEM_EBH_HYPER_HELICES][GEM_EBH_TIERS],
    const float x_in[GEM_EBH_DIM],
    float y_out[GEM_EBH_DIM],
    float tau,
    float tau_min,
    float tau_max,
    uint8_t inject_fault_helix,
    gem_ebh_hyper59_report_t *out_rep
) {
    if (!heng || !exon_paths || !x_in || !y_out || !out_rep) return -1;
    if (seed_idx >= GEM_EBH_HYPER_SEEDS) return -2;
    for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
        for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
            if (exon_paths[h][t] >= heng->e_per_tier) return -3;
        }
    }

    memset(out_rep, 0, sizeof(*out_rep));
    out_rep->stages_executed = GEM_EBH_HYPER_STAGES;
    out_rep->helices_executed = GEM_EBH_HYPER_HELICES;
    out_rep->seed_idx = seed_idx;
    out_rep->physical_bytes = heng->physical_bytes;
    out_rep->lie_dim_o64 = (GEM_EBH_DIM * (GEM_EBH_DIM - 1u)) / 2u; /* 2016 */
    out_rep->motto_identities_ok = (uint8_t)gem_ebh_verify_b2_identities();

    uint32_t live_crc = compute_hyper59_germline_crc(heng);
    out_rep->germline_intact_ok = (live_crc == heng->germline_crc32c) ? 1u : 0u;

    /* Encode exact lossless 196-bit coordinate in [0, 10^59):
     *   coord = (((...(path[3][6])*100 + ... + path[0][0]) * 1000) + seed_idx)
     */
    uint64_t coord[4] = {0ULL, 0ULL, 0ULL, 0ULL};
    for (int h = (int)GEM_EBH_HYPER_HELICES - 1; h >= 0; --h) {
        for (int t = (int)GEM_EBH_TIERS - 1; t >= 0; --t) {
            out_rep->exon_paths[h][t] = exon_paths[h][t];
            u256_mul_add(coord, (uint64_t)GEM_EBH_DEFAULT_EXONS, (uint64_t)exon_paths[h][t]);
        }
    }
    u256_mul_add(coord, (uint64_t)GEM_EBH_HYPER_SEEDS, (uint64_t)seed_idx);
    memcpy(out_rep->coord256, coord, sizeof(coord));

    double in_norm = vec_l2_norm(x_in);
    float cur[GEM_EBH_DIM];
    float nxt[GEM_EBH_DIM];
    apply_root_seed_rotation(heng, seed_idx, x_in, cur);

    uint8_t running_b2 = GEM_EBH_B2_IDLE;
    uint8_t causal_ok = 1u;
    uint32_t total_vdi = 0u;
    uint32_t chain_crc = gem_ebh_crc32c(live_crc, cur, sizeof(cur));

    for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
        gem_ebh_run_report_t sub;
        uint8_t sub_fault = (h == inject_fault_helix || !out_rep->germline_intact_ok) ? 6u : 99u;
        if (gem_ebh_run_braid(&heng->helices[h], exon_paths[h], cur, nxt, tau, tau_min, tau_max, sub_fault, &sub) != 0) {
            return -4;
        }
        causal_ok = (uint8_t)(causal_ok && sub.causal_dag_ok);
        total_vdi += sub.vdi_op_count;
        if (sub_fault < GEM_EBH_TIERS) {
            running_b2 = GEM_EBH_B2_IDLE;
        } else {
            running_b2 = b2_join(running_b2, sub.final_b2_state);
        }
        chain_crc = gem_ebh_crc32c(chain_crc, &sub.chain_crc32c, sizeof(sub.chain_crc32c));
        memcpy(cur, nxt, sizeof(cur));
    }

    memcpy(y_out, cur, sizeof(cur));
    out_rep->total_vdi_ops = total_vdi;
    out_rep->total_pt_slides = GEM_EBH_HYPER_TIERS;
    out_rep->final_b2_state = running_b2;
    out_rep->surpass_achieved = (running_b2 == GEM_EBH_B2_SURPASS) ? 1u : 0u;
    out_rep->causal_dag_ok = causal_ok;
    out_rep->homeostasis_ratio = (in_norm > 1e-12) ? (vec_l2_norm(y_out) / in_norm) : 1.0;
    out_rep->chain_crc32c = chain_crc;

    double oracle_err = 0.0;
    int orc = verify_hyper59_dense_oracle(heng, seed_idx, exon_paths, x_in, y_out, &oracle_err);
    out_rep->dense_oracle_max_abs_err = oracle_err;

    out_rep->passed = (
        out_rep->motto_identities_ok == 1u &&
        out_rep->causal_dag_ok == 1u &&
        orc == 0 &&
        fabs(out_rep->homeostasis_ratio - 1.0) < 1e-4 &&
        ((inject_fault_helix >= GEM_EBH_HYPER_HELICES && out_rep->germline_intact_ok) ? (out_rep->surpass_achieved == 1u) : (out_rep->surpass_achieved == 0u))
    ) ? 1 : 0;

    return 0;
}

int gem_ebh_fast_sweep(
    const gem_ebh_engine_t *eng,
    uint32_t iterations,
    const float x_in[GEM_EBH_DIM],
    float y_out[GEM_EBH_DIM],
    double *out_min_homeostasis,
    double *out_max_homeostasis,
    uint32_t *out_checksum_crc32c
) {
    if (!eng || !x_in || !y_out || !out_min_homeostasis || !out_max_homeostasis || !out_checksum_crc32c || iterations == 0u) {
        return -1;
    }
    double in_norm = vec_l2_norm(x_in);
    double min_h = 1e9;
    double max_h = 0.0;
    uint32_t crc = eng->germline_crc32c;
    float cur[GEM_EBH_DIM];
    float nxt[GEM_EBH_DIM];

    for (uint32_t it = 0; it < iterations; ++it) {
        memcpy(cur, x_in, sizeof(cur));
        for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
            uint32_t ex = (it * 7u + t * 13u) % eng->e_per_tier;
            tier_forward_step(eng, t, ex, cur, nxt);
            memcpy(cur, nxt, sizeof(cur));
        }
        double r = (in_norm > 1e-12) ? (vec_l2_norm(cur) / in_norm) : 1.0;
        if (r < min_h) min_h = r;
        if (r > max_h) max_h = r;
        crc = gem_ebh_crc32c(crc, cur, 16u);
    }
    memcpy(y_out, cur, sizeof(cur));
    *out_min_homeostasis = min_h;
    *out_max_homeostasis = max_h;
    *out_checksum_crc32c = crc;
    return 0;
}

int gem_ebh_hyper59_fast_sweep(
    const gem_ebh_hyper59_engine_t *heng,
    uint32_t iterations,
    const float x_in[GEM_EBH_DIM],
    float y_out[GEM_EBH_DIM],
    double *out_min_homeostasis,
    double *out_max_homeostasis,
    uint32_t *out_checksum_crc32c
) {
    if (!heng || !x_in || !y_out || !out_min_homeostasis || !out_max_homeostasis || !out_checksum_crc32c || iterations == 0u) {
        return -1;
    }
    double in_norm = vec_l2_norm(x_in);
    double min_h = 1e9;
    double max_h = 0.0;
    uint32_t crc = heng->germline_crc32c;
    float cur[GEM_EBH_DIM];
    float nxt[GEM_EBH_DIM];

    for (uint32_t it = 0; it < iterations; ++it) {
        uint32_t s_idx = (it * 19u) % GEM_EBH_HYPER_SEEDS;
        apply_root_seed_rotation(heng, s_idx, x_in, cur);
        for (uint32_t h = 0; h < GEM_EBH_HYPER_HELICES; ++h) {
            const gem_ebh_engine_t *eng = &heng->helices[h];
            for (uint32_t t = 0; t < GEM_EBH_TIERS; ++t) {
                uint32_t ex = (it * 11u + h * 17u + t * 7u) % eng->e_per_tier;
                tier_forward_step(eng, t, ex, cur, nxt);
                memcpy(cur, nxt, sizeof(cur));
            }
        }
        double r = (in_norm > 1e-12) ? (vec_l2_norm(cur) / in_norm) : 1.0;
        if (r < min_h) min_h = r;
        if (r > max_h) max_h = r;
        crc = gem_ebh_crc32c(crc, cur, 16u);
    }
    memcpy(y_out, cur, sizeof(cur));
    *out_min_homeostasis = min_h;
    *out_max_homeostasis = max_h;
    *out_checksum_crc32c = crc;
    return 0;
}
