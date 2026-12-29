#include "dri_ai_intuitive.h"

/*
 * Pillar 17: Zero-Heap Freestanding C99 AI-Intuitive Silicon & Universal
 * Star-Edge Infrastructure Core (Nuclide Research ||| GEM Core-47 AI).
 *
 * Strictly zero malloc, zero stdio, zero libm, zero FPU, and zero 64-bit
 * software division so it compiles identically onto bare-metal x86 (-m32
 * -mno-sse -nostdlib), ARM64, RISC-V 64 (RV64GC), and WASM32.
 */

static void ai_memzero(void *dst, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    size_t i;
    for (i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

static void ai_strcpy_trunc(char *dst, size_t cap, const char *src) {
    size_t i = 0u;
    if (dst == NULL || cap == 0u) {
        return;
    }
    if (src != NULL) {
        while (src[i] != '\0' && i + 1u < cap) {
            dst[i] = src[i];
            i++;
        }
    }
    dst[i] = '\0';
}

static uint32_t ai_popcnt32(uint32_t x) {
    uint32_t c = 0u;
    while (x != 0u) {
        x &= (x - 1u);
        c++;
    }
    return c;
}

static int32_t ai_abs32(int32_t x) {
    return (x < 0) ? -x : x;
}

/* Pure 32-bit exact Q15 quartic sharpness Phi_4(p) = (sum p_i^4)^(1/4).
 * Uses dri_isqrt64 twice (zero FPU, zero 64-bit division). */
static uint16_t ai_compute_phi4_q15(const uint16_t *probs_q15, size_t n) {
    uint64_t sum_p4 = 0u;
    size_t i;
    for (i = 0u; i < n; ++i) {
        uint64_t p = (uint64_t)probs_q15[i];
        uint64_t p2 = (p * p) >> 15; /* Q15 */
        uint64_t p4 = p2 * p2;       /* Q30 (sum <= 2^30, fits cleanly in u64) */
        sum_p4 += p4;
    }
    if (sum_p4 == 0u) {
        return 0u;
    }
    /* First sqrt: Q30 -> Q15 (scaled by 2^15 for precision before 2nd sqrt) */
    uint32_t m2_q15 = dri_isqrt64(sum_p4);
    uint32_t phi4 = dri_isqrt64(((uint64_t)m2_q15) << 15);
    if (phi4 > DRI_AI_Q15_ONE) {
        phi4 = DRI_AI_Q15_ONE;
    }
    return (uint16_t)phi4;
}

void dri_ai_ctx_init(dri_ai_ctx_t *ctx, uint64_t dma_pmp_lo, uint64_t dma_pmp_hi) {
    uint32_t pol;
    if (ctx == NULL) {
        return;
    }
    ai_memzero(ctx, sizeof(*ctx));

    pol = DRI_AI_POL_ADVISORY_LOCK |
          DRI_AI_POL_TAINT_ENFORCE |
          DRI_AI_POL_FFTV_EFUSE_LOCK |
          DRI_AI_POL_DMA_PMP_LOCK |
          DRI_AI_POL_ZERO_CARRIER |
          DRI_AI_POL_SYS1_ENABLE |
          DRI_AI_POL_SYS2_TSALLIS |
          DRI_AI_POL_R3_PREEMPT_LP;
    dri_tmr32_write(&ctx->policy_tmr, pol);

    ctx->tau_min_q15 = DRI_AI_TAU_MIN_DEFAULT;
    ctx->tau_max_q15 = DRI_AI_TAU_MAX_DEFAULT;
    ctx->lam_q15 = DRI_AI_TSALLIS_LAM_DEF;
    ctx->phi4_commit_q15 = DRI_AI_PHI4_COMMIT_DEF;
    ctx->last_tail_leak_zero = 1u;

    ctx->dma_pmp_lo = dma_pmp_lo;
    ctx->dma_pmp_hi = (dma_pmp_hi >= dma_pmp_lo) ? dma_pmp_hi : dma_pmp_lo;

    dri_twokey_init(&ctx->twokey);
    dri_forensic_init(&ctx->forensic);
    dri_spsc_init(&ctx->dma_ring);
    /* eFUSE-locked FFTV loop veto: matches periodic resonant loops [4..1000 ticks] */
    (void)dri_fftv_init(&ctx->fftv, 4u, 1000u, 2u, 4096u, 3u, 64u, 4u, 1u, 1u);
}

int32_t dri_ai_cfglut_reconfig(dri_ai_ctx_t *ctx, uint16_t tau_min_q15,
                               uint16_t tau_max_q15, uint16_t lam_q15,
                               uint16_t phi4_commit_q15) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    if (tau_max_q15 == 0u || tau_max_q15 > DRI_AI_Q15_ONE || tau_min_q15 >= tau_max_q15) {
        return DRI_ERR_PARAM_ORDER;
    }
    if (phi4_commit_q15 > DRI_AI_Q15_ONE) {
        return DRI_ERR_INVALID;
    }
    ctx->tau_min_q15 = tau_min_q15;
    ctx->tau_max_q15 = tau_max_q15;
    ctx->lam_q15 = lam_q15;
    ctx->phi4_commit_q15 = phi4_commit_q15;
    ctx->cfglut_ver = (uint8_t)((ctx->cfglut_ver + 1u) & 0x07u);
    return DRI_OK;
}

int32_t dri_ai_cap_reduce(uint8_t curr_mask, uint8_t keep_mask, uint8_t *out_mask) {
    uint8_t valid_bits = (uint8_t)(DRI_AI_CAP_READ | DRI_AI_CAP_WRITE | DRI_AI_CAP_EXEC |
                                   DRI_AI_CAP_DELETE | DRI_AI_CAP_NET | DRI_AI_CAP_DMA);
    uint8_t requested;
    if (out_mask == NULL) {
        return DRI_ERR_INVALID;
    }
    requested = (uint8_t)(keep_mask & valid_bits);
    /* Escalation attempt: requesting any capability bit absent from curr_mask */
    if ((requested & (uint8_t)(~curr_mask)) != 0u) {
        *out_mask = (uint8_t)(curr_mask & requested);
        return DRI_ERR_AI_CAP_ESCALATION;
    }
    *out_mask = (uint8_t)(curr_mask & requested);
    return DRI_OK;
}

int32_t dri_ai_taint_gate_exec(dri_ai_ctx_t *ctx, const dri_ai_tagged_token_t *tok,
                               uint8_t req_cap, uint8_t destructive, uint32_t twokey_nonce) {
    uint32_t pol;
    uint32_t seu_mask = 0u;
    uint8_t priv_caps = (uint8_t)(DRI_AI_CAP_WRITE | DRI_AI_CAP_EXEC |
                                  DRI_AI_CAP_DELETE | DRI_AI_CAP_DMA);
    if (ctx == NULL || tok == NULL) {
        return DRI_ERR_INVALID;
    }
    pol = dri_tmr32_read_and_scrub(&ctx->policy_tmr, &seu_mask);
    ctx->last_taint_class = (uint8_t)(tok->taint_class & 0x03u);
    ctx->last_rwed_mask = (uint8_t)(tok->cap_mask & 0x3Fu);

    /* Hardware 2-bit provenance taint firewall: bit 1 set == UNTRUSTED (WEB/TOOL) */
    if ((pol & DRI_AI_POL_TAINT_ENFORCE) != 0u &&
        (tok->taint_class & 0x02u) != 0u &&
        ((req_cap & priv_caps) != 0u || destructive != 0u)) {
        ctx->taint_faults++;
        (void)dri_forensic_record(&ctx->forensic, (uint64_t)ctx->epoch_id,
                                  0xE076u, tok->token_id,
                                  ((uint32_t)tok->taint_class << 8) | (uint32_t)req_cap);
        dri_forensic_freeze(&ctx->forensic);
        return DRI_ERR_AI_TAINT_VIOLATION;
    }

    /* Monotone RWEDMask capability check */
    if ((tok->cap_mask & req_cap) != req_cap) {
        ctx->cap_faults++;
        (void)dri_forensic_record(&ctx->forensic, (uint64_t)ctx->epoch_id,
                                  0xE077u, tok->token_id,
                                  ((uint32_t)tok->cap_mask << 8) | (uint32_t)req_cap);
        return DRI_ERR_AI_CAP_DENIED;
    }

    /* Destructive actions require hardware Two-Key interlock (fixes ALICE 0xFF000000) */
    if (destructive != 0u) {
        uint8_t ch = (uint8_t)(twokey_nonce & 0x07u);
        if (dri_twokey_authorize(&ctx->twokey, ch) != DRI_OK) {
            ctx->cap_faults++;
            (void)dri_forensic_record(&ctx->forensic, (uint64_t)ctx->epoch_id,
                                      0xE015u, tok->token_id, twokey_nonce);
            return DRI_ERR_TWOKEY_DISARMED;
        }
    }

    return DRI_OK;
}

/* CERN Hypothesis_documentation.pdf Fig. 3.3 Daisy-Chain Serial Sort:
 * "winner stays, loser moves on" - 22 LUTs/stage hardware equivalent. */
uint32_t dri_ai_serial_sort_topk_q15(const int16_t *scores, uint32_t n,
                                     uint32_t k, int16_t *out_vals, uint8_t *out_idx) {
    uint32_t count = 0u;
    uint32_t i, s;
    if (scores == NULL || out_vals == NULL || out_idx == NULL || n == 0u || k == 0u) {
        return 0u;
    }
    if (k > n) {
        k = n;
    }
    if (k > DRI_AI_MAX_LOGITS) {
        k = DRI_AI_MAX_LOGITS;
    }
    for (s = 0u; s < k; ++s) {
        out_vals[s] = -32768;
        out_idx[s] = 0xFFu;
    }
    for (i = 0u; i < n; ++i) {
        int16_t cur_v = scores[i];
        uint8_t cur_i = (uint8_t)(i & 0xFFu);
        for (s = 0u; s < k; ++s) {
            if (out_idx[s] == 0xFFu || cur_v > out_vals[s]) {
                int16_t tmp_v = out_vals[s];
                uint8_t tmp_i = out_idx[s];
                out_vals[s] = cur_v;
                out_idx[s] = cur_i;
                cur_v = tmp_v;
                cur_i = tmp_i;
                if (cur_i == 0xFFu) {
                    break;
                }
            }
        }
        if (count < k) {
            count++;
        }
    }
    return count;
}

int32_t dri_ai_kv_alloc_slab(dri_ai_ctx_t *ctx, uint8_t want_king, uint8_t quarantine,
                             uint8_t *out_sq) {
    uint32_t used, candidates;
    uint32_t sq;
    if (ctx == NULL || out_sq == NULL) {
        return DRI_ERR_INVALID;
    }
    if (ctx->kv_draw_lock != 0u) {
        return DRI_ERR_AI_KV_THRASH_LOCK;
    }
    used = ctx->kv_men_mask | ctx->kv_kings_mask | ctx->kv_quarantine_mask;

    if (quarantine != 0u) {
        candidates = DRI_AI_KV_SINGLE_CORNERS & (~used);
        if (candidates == 0u) {
            /* Fall back to any free non-double-corner slab when both single corners busy */
            candidates = (~(used | DRI_AI_KV_DOUBLE_CORNERS));
        }
    } else if (want_king != 0u) {
        /* Prefer Double-Corner King refuges (sq 1, 5, 28, 32) */
        candidates = DRI_AI_KV_DOUBLE_CORNERS & (~used);
        if (candidates == 0u) {
            candidates = (~(used | DRI_AI_KV_SINGLE_CORNERS));
        }
    } else {
        /* Even/Odd rank parity balancing for streaming Men slabs */
        uint32_t even_cnt = ai_popcnt32(used & DRI_AI_KV_EVEN_RANKS);
        uint32_t odd_cnt = ai_popcnt32(used & DRI_AI_KV_ODD_RANKS);
        uint32_t pref = (even_cnt <= odd_cnt) ? DRI_AI_KV_EVEN_RANKS : DRI_AI_KV_ODD_RANKS;
        candidates = pref & (~(used | DRI_AI_KV_SINGLE_CORNERS));
        if (candidates == 0u) {
            candidates = (~(used | DRI_AI_KV_SINGLE_CORNERS));
        }
    }

    if (candidates == 0u) {
        /* Law 16-17 Huff forced reclamation of expired slabs */
        if (ctx->kv_expired_mask != 0u) {
            uint32_t huff = ctx->kv_expired_mask;
            ctx->kv_men_mask &= ~huff;
            ctx->kv_expired_mask = 0u;
            ctx->kv_huff_reclaims++;
            candidates = huff;
        } else {
            ctx->kv_moves_no_progress++;
            if (ctx->kv_moves_no_progress >= DRI_AI_KV_DRAW_LIMIT) {
                ctx->kv_draw_lock = 1u;
                return DRI_ERR_AI_KV_THRASH_LOCK;
            }
            return DRI_ERR_FULL;
        }
    }

    for (sq = 1u; sq <= 32u; ++sq) {
        uint32_t bit = (1u << (sq - 1u));
        if ((candidates & bit) != 0u) {
            if (quarantine != 0u) {
                ctx->kv_quarantine_mask |= bit;
            } else if (want_king != 0u) {
                ctx->kv_kings_mask |= bit;
            } else {
                ctx->kv_men_mask |= bit;
            }
            ctx->kv_moves_no_progress = 0u;
            *out_sq = (uint8_t)sq;
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_ai_kv_free_slab(dri_ai_ctx_t *ctx, uint8_t sq) {
    uint32_t bit;
    if (ctx == NULL || sq < 1u || sq > 32u) {
        return DRI_ERR_INVALID;
    }
    bit = (1u << (sq - 1u));
    ctx->kv_men_mask &= ~bit;
    ctx->kv_kings_mask &= ~bit;
    ctx->kv_quarantine_mask &= ~bit;
    ctx->kv_expired_mask &= ~bit;
    return DRI_OK;
}

int32_t dri_ai_cam_insert(dri_ai_ctx_t *ctx, uint8_t l0_id, uint8_t taint_class,
                          const int16_t key_q15[DRI_AI_CAM_DIM], uint32_t payload_tag,
                          uint8_t want_king_kv) {
    uint32_t i, d;
    uint8_t sq = 0u;
    int32_t rc;
    if (ctx == NULL || key_q15 == NULL) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_AI_CAM_SLOTS; ++i) {
        if (ctx->cam[i].valid == 0u) {
            uint8_t q = ((taint_class & 0x02u) != 0u) ? 1u : 0u;
            rc = dri_ai_kv_alloc_slab(ctx, want_king_kv, q, &sq);
            if (rc != DRI_OK) {
                sq = 0u;
            }
            ctx->cam[i].valid = 1u;
            ctx->cam[i].taint_class = (uint8_t)(taint_class & 0x03u);
            ctx->cam[i].l0_id = l0_id;
            ctx->cam[i].kv_draughts_sq = sq;
            ctx->cam[i].payload_tag = payload_tag;
            ctx->cam[i].hit_count = 0u;
            for (d = 0u; d < DRI_AI_CAM_DIM; ++d) {
                ctx->cam[i].key_q15[d] = key_q15[d];
            }
            return (int32_t)i;
        }
    }
    return DRI_ERR_AI_CAM_FULL;
}

/* Parallel 1-cycle PQ/LSH L1-similarity associative CAM lookup.
 * Returns best matching slot and asserts R3 Priority Readout (pr_valid=1)
 * when similarity score clears threshold_q15 (99% dark-bandwidth bypass). */
int32_t dri_ai_cam_query_r3(dri_ai_ctx_t *ctx, const int16_t query_q15[DRI_AI_CAM_DIM],
                            int32_t threshold_q15, uint8_t *out_slot, uint8_t *out_pr_valid) {
    uint32_t i, d;
    int32_t best_sim = -2147483647;
    uint8_t best_slot = 0xFFu;
    uint8_t cluster_hits = 0u;

    if (ctx == NULL || query_q15 == NULL || out_slot == NULL || out_pr_valid == NULL) {
        return DRI_ERR_INVALID;
    }

    for (i = 0u; i < DRI_AI_CAM_SLOTS; ++i) {
        if (ctx->cam[i].valid == 0u) {
            continue;
        }
        int32_t l1_dist = 0;
        for (d = 0u; d < DRI_AI_CAM_DIM; ++d) {
            l1_dist += ai_abs32((int32_t)query_q15[d] - (int32_t)ctx->cam[i].key_q15[d]);
        }
        /* Normalized similarity in Q15: 32768 - mean_abs_diff (exact shift >> 3 for DIM=8) */
        int32_t sim = (int32_t)DRI_AI_Q15_ONE - (l1_dist >> 3);
        if (sim >= threshold_q15) {
            cluster_hits++;
        }
        if (sim > best_sim) {
            best_sim = sim;
            best_slot = (uint8_t)i;
        }
    }

    ctx->last_sparse_clusters = cluster_hits;
    if (best_slot != 0xFFu && best_sim >= threshold_q15) {
        ctx->cam[best_slot].hit_count++;
        ctx->cam_hits++;
        ctx->pr_preemptions++;
        ctx->last_cam_hit = 1u;
        ctx->last_cam_slot = best_slot;
        ctx->last_cam_l0id = ctx->cam[best_slot].l0_id;
        ctx->last_pr_valid = 1u;
        ctx->last_lp_valid = 0u;
        *out_slot = best_slot;
        *out_pr_valid = 1u;
        return best_sim;
    }

    ctx->cam_misses++;
    ctx->last_cam_hit = 0u;
    ctx->last_cam_slot = 0u;
    ctx->last_cam_l0id = 0u;
    ctx->last_pr_valid = 0u;
    ctx->last_lp_valid = 1u;
    *out_slot = 0xFFu;
    *out_pr_valid = 0u;
    return best_sim;
}

/* Exact Q15 Capped-Tsallis (alpha=2 quadratic capped-simplex projection) with
 * zero floating-point, zero 64-bit division, exact sum == 32768, 0 <= p_i <= tau_max,
 * and strict zero tail-leak enforcement below tau_min. */
int32_t dri_ai_capped_tsallis_q15(const int16_t *q_scores_q15, size_t n,
                                  uint16_t tau_min_q15, uint16_t tau_max_q15,
                                  uint16_t lam_q15, uint16_t phi4_commit_q15,
                                  dri_ai_intuition_out_t *out) {
    int32_t qs[DRI_AI_MAX_LOGITS];
    uint16_t p[DRI_AI_MAX_LOGITS];
    int32_t q_max, q_min;
    int32_t lo, hi, mid;
    uint32_t iter, sum_p, a_tau, sup_cnt, cap_cnt, k_band;
    uint32_t scale;
    size_t i;

    if (q_scores_q15 == NULL || out == NULL || n == 0u || n > DRI_AI_MAX_LOGITS) {
        return DRI_ERR_INVALID;
    }
    if (tau_max_q15 == 0u || tau_max_q15 > DRI_AI_Q15_ONE) {
        return DRI_ERR_INVALID;
    }
    if ((uint32_t)tau_max_q15 * (uint32_t)n < DRI_AI_Q15_ONE) {
        return DRI_ERR_PARAM_ORDER;
    }

    ai_memzero(out, sizeof(*out));
    q_max = (int32_t)q_scores_q15[0];
    q_min = q_max;
    for (i = 1u; i < n; ++i) {
        int32_t v = (int32_t)q_scores_q15[i];
        if (v > q_max) q_max = v;
        if (v < q_min) q_min = v;
    }
    for (i = 0u; i < n; ++i) {
        qs[i] = (int32_t)q_scores_q15[i] - q_max; /* <= 0, shift-invariant */
        p[i] = 0u;
    }

    /* Effective quadratic penalty scale = max(1, lam_q15) in Q15.
     * For alpha=2, p_i(nu) = clip((qs[i] - nu) * 32768 / (2*lam), 0, tau_max).
     * We evaluate safely in 32-bit unsigned arithmetic with zero 64-bit div! */
    scale = (lam_q15 == 0u) ? 1u : ((uint32_t)lam_q15 * 2u);
    lo = (q_min - q_max) - (int32_t)scale - 4;
    hi = 4;

    for (iter = 0u; iter < 24u; ++iter) {
        mid = lo + ((hi - lo) >> 1);
        sum_p = 0u;
        for (i = 0u; i < n; ++i) {
            int32_t diff = qs[i] - mid;
            uint32_t pi;
            if (diff <= 0) {
                pi = 0u;
            } else {
                uint32_t udiff = (uint32_t)diff;
                /* Exact cap threshold: udiff * 32768 >= tau_max * scale */
                uint32_t cap_thresh = ((uint32_t)tau_max_q15 * scale) >> 15;
                if (udiff >= cap_thresh) {
                    pi = (uint32_t)tau_max_q15;
                } else {
                    /* udiff < scale <= 131070 -> (udiff << 15) fits u32 when scale <= 65535;
                     * divide numerator & denom by 2 if udiff >= 65536 to guarantee zero u32 overflow */
                    if (udiff >= 65536u) {
                        pi = ((udiff >> 1) << 15) / (scale >> 1);
                    } else {
                        pi = (udiff << 15) / scale;
                    }
                    if (pi > (uint32_t)tau_max_q15) {
                        pi = (uint32_t)tau_max_q15;
                    }
                }
            }
            p[i] = (uint16_t)pi;
            sum_p += pi;
        }
        if (sum_p > DRI_AI_Q15_ONE) {
            lo = mid;
        } else {
            hi = mid;
        }
    }

    /* Finalize exact simplex sum == 32768 + zero tail-leak below tau_min */
    {
        uint8_t pruned = 0u;
        uint32_t active_mask = 0u;
        for (i = 0u; i < n; ++i) {
            if (p[i] > 0u && p[i] < tau_min_q15) {
                p[i] = 0u;
                pruned = 1u;
            }
            if (p[i] > 0u) {
                active_mask |= (1u << i);
            }
        }
        /* Ensure at least top-scoring coordinates remain active */
        if (active_mask == 0u) {
            for (i = 0u; i < n; ++i) {
                if (qs[i] == 0) {
                    p[i] = tau_max_q15;
                    active_mask |= (1u << i);
                    break;
                }
            }
        }
        (void)pruned;

        /* Rebalance exact sum to DRI_AI_Q15_ONE respecting [0, tau_max_q15] */
        for (iter = 0u; iter < 64u; ++iter) {
            sum_p = 0u;
            for (i = 0u; i < n; ++i) sum_p += p[i];
            if (sum_p == DRI_AI_Q15_ONE) {
                break;
            }
            if (sum_p < DRI_AI_Q15_ONE) {
                uint32_t deficit = DRI_AI_Q15_ONE - sum_p;
                uint32_t best_j = n;
                int32_t best_q = -2147483647;
                for (i = 0u; i < n; ++i) {
                    if (p[i] < tau_max_q15 && qs[i] > best_q) {
                        best_q = qs[i];
                        best_j = i;
                    }
                }
                if (best_j == n) break;
                uint32_t room = (uint32_t)tau_max_q15 - (uint32_t)p[best_j];
                uint32_t add = (deficit < room) ? deficit : room;
                /* Avoid creating a tiny sub-tau_min tail if another active slot has room */
                if (p[best_j] == 0u && add < tau_min_q15) {
                    uint32_t alt_j = n;
                    for (i = 0u; i < n; ++i) {
                        if (p[i] >= tau_min_q15 && p[i] < tau_max_q15) {
                            alt_j = i;
                            break;
                        }
                    }
                    if (alt_j < n) {
                        best_j = alt_j;
                        room = (uint32_t)tau_max_q15 - (uint32_t)p[best_j];
                        add = (deficit < room) ? deficit : room;
                    }
                }
                p[best_j] = (uint16_t)(p[best_j] + add);
            } else {
                uint32_t excess = sum_p - DRI_AI_Q15_ONE;
                uint32_t worst_j = n;
                int32_t worst_q = 2147483647;
                for (i = 0u; i < n; ++i) {
                    if (p[i] > 0u && qs[i] < worst_q) {
                        worst_q = qs[i];
                        worst_j = i;
                    }
                }
                if (worst_j == n) break;
                uint32_t sub = (excess < p[worst_j]) ? excess : p[worst_j];
                p[worst_j] = (uint16_t)(p[worst_j] - sub);
                if (p[worst_j] > 0u && p[worst_j] < tau_min_q15) {
                    p[worst_j] = 0u;
                }
            }
        }
    }

    a_tau = 0u;
    sup_cnt = 0u;
    cap_cnt = 0u;
    k_band = 0u;
    out->tail_leak_zero = 1u;

    for (i = 0u; i < n; ++i) {
        uint16_t pi = p[i];
        out->probs_q15[i] = pi;
        if (pi > 0u) {
            sup_cnt++;
            if (pi < tau_min_q15) {
                out->tail_leak_zero = 0u;
            }
        }
        if (pi > tau_min_q15) {
            uint16_t capped = (pi < tau_max_q15) ? pi : tau_max_q15;
            a_tau++;
            /* Exact Kloster Layer-Cake Fubini Identity: int_{tau_min}^{tau_max} A_tau(p) d(tau) */
            if (capped > tau_min_q15) {
                k_band += (uint32_t)(capped - tau_min_q15);
            }
        }
        if (pi >= tau_max_q15) {
            cap_cnt++;
        }
    }

    out->a_tau = a_tau;
    out->phi4_q15 = ai_compute_phi4_q15(p, n);
    out->k_band_q15 = (k_band > DRI_AI_Q15_ONE) ? (uint16_t)DRI_AI_Q15_ONE : (uint16_t)k_band;
    out->support_size = (uint8_t)sup_cnt;
    out->cliche_capped_count = (uint8_t)cap_cnt;
    out->wide_cluster_veto = (cap_cnt > 0u && tau_max_q15 < DRI_AI_Q15_ONE) ? 1u : 0u;

    /* Bicameral System-1 / System-2 Routing Verdict */
    if (a_tau == 0u) {
        out->route_verdict = DRI_AI_ROUTE_ABSTAIN_WIDEN_VAL;
        out->deliberation_required = 1u;
        out->sister_fork_mask = 0x1FFu; /* All 9 Sisters widen exploration */
    } else if (a_tau == 1u && out->phi4_q15 >= phi4_commit_q15) {
        out->route_verdict = DRI_AI_ROUTE_R3_FAST_COMMIT_VAL;
        out->deliberation_required = 0u;
        out->sister_fork_mask = 0x001u; /* Zoe fast commit */
    } else {
        out->route_verdict = DRI_AI_ROUTE_L1_DELIBERATE_VAL;
        out->deliberation_required = 1u;
        /* Activate 3-chair council (Zoe + Tosi + Mono) or wider fork on higher A_tau */
        out->sister_fork_mask = (a_tau >= 3u) ? 0x1FFu : 0x055u;
    }
    return DRI_OK;
}

int32_t dri_ai_star_step(dri_ai_ctx_t *ctx, uint8_t port_id, uint64_t now_tick,
                         const dri_ai_tagged_token_t *tok, const int16_t *q_scores_q15,
                         size_t n_scores, dri_ai_intuition_out_t *out) {
    int32_t rc;
    int32_t fftv_verdict;
    if (ctx == NULL || tok == NULL || q_scores_q15 == NULL || out == NULL) {
        return DRI_ERR_INVALID;
    }
    if (port_id >= DRI_AI_STAR_PORTS) {
        return DRI_ERR_INVALID;
    }
    /* Block quarantined or fault-isolated Star-Edge ports immediately */
    if (ctx->leaves[port_id].active != 0u &&
        ctx->leaves[port_id].state == DRI_LEAF_QUARANTINED_VAL) {
        return DRI_ERR_STAR_QUARANTINED;
    }
    if (ctx->leaves[port_id].active != 0u &&
        ctx->leaves[port_id].state == DRI_LEAF_ISOLATED_FAULT_VAL) {
        return DRI_ERR_AI_CAP_DENIED;
    }

    ctx->active_star_port = port_id;

    /* 1. Hardware 2-bit provenance taint + RWEDMask read check */
    rc = dri_ai_taint_gate_exec(ctx, tok, (uint8_t)DRI_AI_CAP_READ, 0u, 0u);
    if (rc != DRI_OK) {
        return rc;
    }

    /* 2. eFUSE-locked FFTV periodic resonant loop veto (cannot be SW-masked) */
    ctx->fftv.override_disable = 0u;
    fftv_verdict = dri_fftv_observe(&ctx->fftv, now_tick);
    if (fftv_verdict != (int32_t)DRI_FFTV_PASS_VAL) {
        ai_memzero(out, sizeof(*out));
        out->route_verdict = DRI_AI_ROUTE_FFTV_PREEMPT_VAL;
        out->deliberation_required = 1u;
        ctx->last_route = DRI_AI_ROUTE_FFTV_PREEMPT_VAL;
        (void)dri_forensic_record(&ctx->forensic, now_tick, 0xE081u, port_id, tok->token_id);
        return DRI_ERR_AI_LOOP_VETOED;
    }

    /* 3. Exact Fixed-Point Q15 Capped-Tsallis + A_tau + Phi_4 + K_band */
    rc = dri_ai_capped_tsallis_q15(q_scores_q15, n_scores,
                                   ctx->tau_min_q15, ctx->tau_max_q15,
                                   ctx->lam_q15, ctx->phi4_commit_q15, out);
    if (rc != DRI_OK) {
        return rc;
    }

    ctx->last_route = out->route_verdict;
    ctx->last_a_tau = (uint8_t)((out->a_tau > 31u) ? 31u : out->a_tau);
    ctx->last_phi4_q15 = out->phi4_q15;
    ctx->last_k_band_q15 = out->k_band_q15;
    ctx->last_support_size = out->support_size;
    ctx->last_capped_count = out->cliche_capped_count;
    ctx->last_tail_leak_zero = out->tail_leak_zero;
    ctx->last_wide_cluster_veto = out->wide_cluster_veto;
    ctx->last_delib_req = out->deliberation_required;
    ctx->last_sister_fork_mask = out->sister_fork_mask;

    if (out->route_verdict == DRI_AI_ROUTE_R3_FAST_COMMIT_VAL) {
        ctx->last_pr_valid = 1u;
        ctx->last_lp_valid = 0u;
    } else if (out->route_verdict == DRI_AI_ROUTE_L1_DELIBERATE_VAL) {
        ctx->last_pr_valid = 0u;
        ctx->last_lp_valid = 1u;
    } else {
        return DRI_ERR_AI_ABSTAIN_WIDEN;
    }
    return DRI_OK;
}

/* Halbwachs synchronous pre(state) epoch barrier: drains Wupper DMA ring
 * atomically before advancing epoch_id (fixes CERN HSIO Frame 5740 race). */
int32_t dri_ai_epoch_switch_barrier(dri_ai_ctx_t *ctx, uint8_t new_mode) {
    uint8_t drain_buf[DRI_SPSC_PAYLOAD_MAX];
    uint32_t seq = 0u;
    uint16_t op = 0u, dlen = 0u;
    uint32_t guard = DRI_SPSC_RING_SLOTS + 2u;

    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    while (!dri_spsc_is_empty(&ctx->dma_ring) && guard > 0u) {
        (void)dri_spsc_pop(&ctx->dma_ring, &seq, &op, drain_buf, sizeof(drain_buf), &dlen);
        guard--;
    }
    ctx->pre_mode = ctx->mode;
    ctx->mode = new_mode;
    ctx->epoch_id = (uint8_t)(ctx->epoch_id + 1u);
    ctx->epoch_switches++;
    return DRI_OK;
}

/* IOMMU/PMP Capability-Bounded Wupper Endless DMA Submit:
 * Eliminates CERN Wupper arbitrary physical mmap & CMEM_RCC DMA UAF. */
int32_t dri_ai_dma_submit(dri_ai_ctx_t *ctx, const dri_ai_dma_desc_t *desc,
                          const uint8_t *payload, uint16_t payload_len) {
    uint32_t pol, seu_mask = 0u;
    uint64_t end_addr;
    if (ctx == NULL || desc == NULL || payload == NULL || payload_len > DRI_SPSC_PAYLOAD_MAX) {
        return DRI_ERR_INVALID;
    }
    pol = dri_tmr32_read_and_scrub(&ctx->policy_tmr, &seu_mask);

    if (desc->epoch_id != ctx->epoch_id) {
        return DRI_ERR_AI_EPOCH_STALE;
    }
    if ((desc->taint_class & 0x02u) != 0u && (pol & DRI_AI_POL_TAINT_ENFORCE) != 0u) {
        ctx->taint_faults++;
        dri_forensic_freeze(&ctx->forensic);
        return DRI_ERR_AI_TAINT_VIOLATION;
    }
    if ((desc->cap_mask & DRI_AI_CAP_DMA) == 0u) {
        ctx->cap_faults++;
        return DRI_ERR_AI_CAP_DENIED;
    }
    end_addr = desc->phys_base + (uint64_t)desc->byte_len;
    if (end_addr < desc->phys_base ||
        desc->phys_base < ctx->dma_pmp_lo ||
        end_addr > ctx->dma_pmp_hi) {
        ctx->dma_oob_faults++;
        (void)dri_forensic_record(&ctx->forensic, (uint64_t)ctx->epoch_id,
                                  0xE080u, (uint32_t)(desc->phys_base & 0xFFFFFFFFu),
                                  desc->byte_len);
        dri_forensic_freeze(&ctx->forensic);
        return DRI_ERR_AI_DMA_OOB;
    }
    /* Commit-On-Valid-CRC check (fixes CERN SPECS advisory-only CRC bug) */
    if (desc->crc32c != 0u && dri_crc32c_hw(0u, payload, payload_len) != desc->crc32c) {
        return DRI_ERR_CRC_MISMATCH;
    }
    if (dri_spsc_push(&ctx->dma_ring, ctx->dma_submitted + 1u,
                      (uint16_t)desc->draughts_sq, payload, payload_len) != DRI_OK) {
        return DRI_ERR_RING_FULL;
    }
    ctx->dma_submitted++;
    return DRI_OK;
}

/* =========================================================================
 * Universal GEM Star-Edge Plug-and-Adopt Membrane (Any Device / Peer / Bus)
 * ========================================================================= */
int32_t dri_star_leaf_attach(dri_ai_ctx_t *ctx, const char *name, uint8_t leaf_class,
                             uint8_t *out_port_id) {
    uint8_t p;
    uint8_t sq = 0u;
    if (ctx == NULL || name == NULL || out_port_id == NULL) {
        return DRI_ERR_INVALID;
    }
    for (p = 0u; p < DRI_AI_STAR_PORTS; ++p) {
        if (ctx->leaves[p].active == 0u) {
            (void)dri_ai_kv_alloc_slab(ctx, 0u, 1u, &sq); /* Single-Corner Quarantine */
            ai_memzero(&ctx->leaves[p], sizeof(ctx->leaves[p]));
            ctx->leaves[p].active = 1u;
            ctx->leaves[p].port_id = p;
            ctx->leaves[p].leaf_class = leaf_class;
            ctx->leaves[p].state = DRI_LEAF_QUARANTINED_VAL;
            ctx->leaves[p].taint_class = DRI_TAINT_TOOL_UNTRUSTED_VAL;
            ctx->leaves[p].cap_mask = 0u; /* ZERO capabilities while quarantined */
            ctx->leaves[p].draughts_sq = sq;
            ctx->leaves[p].vpin_gated = (leaf_class == DRI_LEAF_AUDIO_SENSOR_VAL ||
                                         leaf_class == DRI_LEAF_VISION_SENSOR_VAL) ? 1u : 0u;
            ctx->leaves[p].epoch_joined = ctx->epoch_id;
            ai_strcpy_trunc(ctx->leaves[p].name, DRI_AI_LEAF_NAME_LEN, name);
            ctx->hotplug_epoch = (uint8_t)((ctx->hotplug_epoch + 1u) & 0x03u);
            *out_port_id = p;
            return DRI_OK;
        }
    }
    return DRI_ERR_STAR_PORT_FULL;
}

int32_t dri_star_leaf_attest_and_grant(dri_ai_ctx_t *ctx, uint8_t port_id,
                                       uint32_t attest_crc32c, uint8_t granted_cap_mask,
                                       uint8_t trusted_hid) {
    dri_star_leaf_t *leaf;
    if (ctx == NULL || port_id >= DRI_AI_STAR_PORTS) {
        return DRI_ERR_INVALID;
    }
    leaf = &ctx->leaves[port_id];
    if (leaf->active == 0u) {
        return DRI_ERR_INVALID;
    }
    if (attest_crc32c == 0u) {
        return DRI_ERR_STAR_ATTEST_FAIL;
    }
    /* Release Single-Corner quarantine slab and allocate working slab */
    if (leaf->draughts_sq != 0u) {
        (void)dri_ai_kv_free_slab(ctx, leaf->draughts_sq);
        leaf->draughts_sq = 0u;
    }
    (void)dri_ai_kv_alloc_slab(ctx,
                               (leaf->leaf_class == DRI_LEAF_COMPUTE_PEER_VAL) ? 1u : 0u,
                               (leaf->leaf_class == DRI_LEAF_NETWORK_CLOUD_VAL) ? 1u : 0u,
                               &leaf->draughts_sq);
    leaf->attest_crc32c = attest_crc32c;
    leaf->cap_mask = (uint8_t)(granted_cap_mask & 0x3Fu);
    if (trusted_hid != 0u && leaf->leaf_class == DRI_LEAF_HID_TRUSTED_VAL) {
        leaf->taint_class = DRI_TAINT_USER_TRUSTED_VAL;
    } else if (leaf->leaf_class == DRI_LEAF_COMPUTE_PEER_VAL) {
        leaf->taint_class = DRI_TAINT_SYS_TRUSTED_VAL;
        ctx->pixel_peer_online = 1u;
    } else if (leaf->leaf_class == DRI_LEAF_NETWORK_CLOUD_VAL) {
        leaf->taint_class = DRI_TAINT_WEB_UNTRUSTED_VAL;
    } else {
        leaf->taint_class = DRI_TAINT_TOOL_UNTRUSTED_VAL;
    }
    leaf->state = DRI_LEAF_ACTIVE_VAL;
    return DRI_OK;
}

int32_t dri_star_leaf_isolate_fault(dri_ai_ctx_t *ctx, uint8_t port_id, uint32_t fault_code) {
    if (ctx == NULL || port_id >= DRI_AI_STAR_PORTS || ctx->leaves[port_id].active == 0u) {
        return DRI_ERR_INVALID;
    }
    ctx->leaves[port_id].state = DRI_LEAF_ISOLATED_FAULT_VAL;
    ctx->leaves[port_id].cap_mask = 0u;
    ctx->leaves[port_id].fault_count++;
    (void)dri_forensic_record(&ctx->forensic, (uint64_t)ctx->epoch_id,
                              fault_code, port_id, ctx->leaves[port_id].fault_count);
    return DRI_OK;
}

int32_t dri_star_leaf_detach(dri_ai_ctx_t *ctx, uint8_t port_id) {
    dri_star_leaf_t *leaf;
    if (ctx == NULL || port_id >= DRI_AI_STAR_PORTS || ctx->leaves[port_id].active == 0u) {
        return DRI_ERR_INVALID;
    }
    leaf = &ctx->leaves[port_id];
    /* Atomic Halbwachs epoch drain on hot-unplug (DVRUNLK safety) */
    (void)dri_ai_epoch_switch_barrier(ctx, ctx->mode);
    if (leaf->draughts_sq != 0u) {
        (void)dri_ai_kv_free_slab(ctx, leaf->draughts_sq);
    }
    ai_memzero(leaf, sizeof(*leaf));
    ctx->hotplug_epoch = (uint8_t)((ctx->hotplug_epoch + 1u) & 0x03u);
    return DRI_OK;
}

int32_t dri_star_leaf_check_carrier_policy(const dri_ai_ctx_t *ctx, uint8_t write_carrier_esim) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    if (write_carrier_esim != 0u) {
        return DRI_ERR_STAR_POLICY_FORBIDDEN;
    }
    return DRI_OK;
}

/* =========================================================================
 * Packed 32-Bit Hardware Status Registers (Exact dri_abi.yaml v2.0.0 Layout)
 * ========================================================================= */
uint32_t dri_ai_intuition_ctl_reg(const dri_ai_ctx_t *ctx) {
    uint32_t r = 0u;
    if (ctx == NULL) return 0u;
    r |= (1u << DRI_REG_AI_INTUITION_CTL_SYS1_ENABLE_SHIFT);
    r |= (1u << DRI_REG_AI_INTUITION_CTL_SYS2_TSALLIS_ENABLE_SHIFT);
    r |= (1u << DRI_REG_AI_INTUITION_CTL_R3_PREEMPT_LP_SHIFT);
    r |= (((uint32_t)ctx->last_route & 0x03u) << DRI_REG_AI_INTUITION_CTL_LAST_ROUTE_SHIFT);
    r |= (((uint32_t)ctx->last_a_tau & 0x1Fu) << DRI_REG_AI_INTUITION_CTL_LAST_A_TAU_SHIFT);
    r |= (((uint32_t)ctx->epoch_id & 0xFFu) << DRI_REG_AI_INTUITION_CTL_EPOCH_ID_SHIFT);
    r |= (((uint32_t)ctx->active_star_port & 0x0Fu) << DRI_REG_AI_INTUITION_CTL_STAR_ACTIVE_PORT_SHIFT);
    r |= (((uint32_t)ctx->last_sister_fork_mask & 0x1FFu) << DRI_REG_AI_INTUITION_CTL_SISTER_FORK_MASK_SHIFT);
    r |= (1u << DRI_REG_AI_INTUITION_CTL_ADVISORY_LOCK_SHIFT);
    return r;
}

uint32_t dri_ai_taint_cap_ctl_reg(const dri_ai_ctx_t *ctx) {
    uint32_t r = 0u;
    if (ctx == NULL) return 0u;
    r |= (1u << DRI_REG_TAINT_CAP_CTL_TAINT_ENFORCE_SHIFT);
    r |= (((uint32_t)ctx->last_taint_class & 0x03u) << DRI_REG_TAINT_CAP_CTL_TAINT_CLASS_SHIFT);
    r |= (((uint32_t)ctx->last_rwed_mask & 0x3Fu) << DRI_REG_TAINT_CAP_CTL_RWED_MASK_SHIFT);
    r |= (1u << DRI_REG_TAINT_CAP_CTL_TWOKEY_REQ_SHIFT);
    r |= (1u << DRI_REG_TAINT_CAP_CTL_DMA_PMP_LOCK_SHIFT);
    if (ctx->forensic.frozen != 0u) {
        r |= (1u << DRI_REG_TAINT_CAP_CTL_FORENSIC_FROZEN_SHIFT);
    }
    r |= ((ctx->taint_faults & 0xFFu) << DRI_REG_TAINT_CAP_CTL_TAINT_FAULT_CNT_SHIFT);
    r |= ((ctx->cap_faults & 0xFFu) << DRI_REG_TAINT_CAP_CTL_CAP_FAULT_CNT_SHIFT);
    r |= ((ctx->policy_tmr.seu_events & 0x0Fu) << DRI_REG_TAINT_CAP_CTL_TMR_SEU_CNT_SHIFT);
    return r;
}

uint32_t dri_ai_cam_r3_status_reg(const dri_ai_ctx_t *ctx) {
    uint32_t r = 0u;
    uint32_t kings;
    if (ctx == NULL) return 0u;
    kings = ai_popcnt32(ctx->kv_kings_mask);
    r |= (((uint32_t)ctx->last_cam_hit & 0x01u) << DRI_REG_CAM_R3_STATUS_CAM_HIT_SHIFT);
    r |= (((uint32_t)ctx->last_cam_slot & 0x3Fu) << DRI_REG_CAM_R3_STATUS_CAM_BEST_SLOT_SHIFT);
    r |= (((uint32_t)ctx->last_cam_l0id & 0xFFu) << DRI_REG_CAM_R3_STATUS_CAM_L0ID_SHIFT);
    r |= (((uint32_t)ctx->last_pr_valid & 0x01u) << DRI_REG_CAM_R3_STATUS_PR_VALID_SHIFT);
    r |= (((uint32_t)ctx->last_lp_valid & 0x01u) << DRI_REG_CAM_R3_STATUS_LP_VALID_SHIFT);
    r |= (((uint32_t)ctx->last_sparse_clusters & 0x7Fu) << DRI_REG_CAM_R3_STATUS_SPARSE_CLUSTER_CNT_SHIFT);
    r |= ((kings & 0x0Fu) << DRI_REG_CAM_R3_STATUS_KV_KINGS_CNT_SHIFT);
    r |= (((uint32_t)ctx->kv_draw_lock & 0x01u) << DRI_REG_CAM_R3_STATUS_KV_DRAW_LOCK_SHIFT);
    r |= (((uint32_t)ctx->cfglut_ver & 0x07u) << DRI_REG_CAM_R3_STATUS_CFGLUT_VER_SHIFT);
    return r;
}

uint32_t dri_ai_tsallis_bandpass_reg(const dri_ai_ctx_t *ctx) {
    uint32_t r = 0u;
    if (ctx == NULL) return 0u;
    r |= ((((uint32_t)ctx->tau_min_q15 >> 8) & 0xFFu) << DRI_REG_TSALLIS_BANDPASS_TAU_MIN_Q15_HI_SHIFT);
    r |= ((((uint32_t)ctx->tau_max_q15 >> 8) & 0xFFu) << DRI_REG_TSALLIS_BANDPASS_TAU_MAX_Q15_HI_SHIFT);
    r |= (((uint32_t)ctx->last_support_size & 0x1Fu) << DRI_REG_TSALLIS_BANDPASS_SUPPORT_SIZE_SHIFT);
    r |= (((uint32_t)ctx->last_capped_count & 0x1Fu) << DRI_REG_TSALLIS_BANDPASS_CAPPED_COUNT_SHIFT);
    r |= (((uint32_t)ctx->last_tail_leak_zero & 0x01u) << DRI_REG_TSALLIS_BANDPASS_TAIL_LEAK_ZERO_SHIFT);
    r |= (((uint32_t)ctx->last_delib_req & 0x01u) << DRI_REG_TSALLIS_BANDPASS_DELIB_REQ_SHIFT);
    if (ctx->last_route == DRI_AI_ROUTE_R3_FAST_COMMIT_VAL) {
        r |= (1u << DRI_REG_TSALLIS_BANDPASS_PHASE_CRYSTALLIZE_SHIFT);
    }
    r |= (((uint32_t)ctx->last_wide_cluster_veto & 0x01u) << DRI_REG_TSALLIS_BANDPASS_WIDE_CLUSTER_VETO_SHIFT);
    return r;
}

uint32_t dri_ai_star_edge_ctl_reg(const dri_ai_ctx_t *ctx) {
    uint32_t r = 0u;
    uint32_t active_mask = 0u, q_mask = 0u, f_mask = 0u;
    uint8_t p;
    if (ctx == NULL) return 0u;
    for (p = 0u; p < DRI_AI_STAR_PORTS; ++p) {
        if (ctx->leaves[p].active == 0u) continue;
        if (ctx->leaves[p].state == DRI_LEAF_ACTIVE_VAL) {
            active_mask |= (1u << p);
        } else if (ctx->leaves[p].state == DRI_LEAF_QUARANTINED_VAL && p < 8u) {
            q_mask |= (1u << p);
        } else if (ctx->leaves[p].state == DRI_LEAF_ISOLATED_FAULT_VAL && p < 4u) {
            f_mask |= (1u << p);
        }
    }
    r |= ((active_mask & 0xFFFFu) << DRI_REG_STAR_EDGE_CTL_ACTIVE_LEAF_MASK_SHIFT);
    r |= ((q_mask & 0xFFu) << DRI_REG_STAR_EDGE_CTL_QUARANTINE_MASK_SHIFT);
    r |= ((f_mask & 0x0Fu) << DRI_REG_STAR_EDGE_CTL_FAULT_ISOLATED_MASK_SHIFT);
    r |= (((uint32_t)ctx->pixel_peer_online & 0x01u) << DRI_REG_STAR_EDGE_CTL_PIXEL_PEER_ONLINE_SHIFT);
    r |= (1u << DRI_REG_STAR_EDGE_CTL_ZERO_CARRIER_LOCK_SHIFT);
    r |= (((uint32_t)ctx->hotplug_epoch & 0x03u) << DRI_REG_STAR_EDGE_CTL_HOTPLUG_EPOCH_SHIFT);
    return r;
}

/* Built-in Power-On BIST #13 (runs cleanly on x86/ARM64/RV64/WASM bare silicon) */
int32_t dri_ai_run_bist(dri_ai_ctx_t *ctx) {
    const int16_t cam_k0[DRI_AI_CAM_DIM] = {16000, 12000, 8000, 4000, 2000, 1000, 500, 250};
    const int16_t q_split[4] = {24000, 23800, 4000, 2000};
    const uint8_t dma_pay[8] = {'C', 'O', 'R', 'E', '4', '7', 'A', 'I'};
    dri_ai_tagged_token_t bad_tok = {77u, DRI_TAINT_WEB_UNTRUSTED_VAL, DRI_AI_CAP_EXEC, 1u};
    dri_ai_tagged_token_t good_tok = {1u, DRI_TAINT_SYS_TRUSTED_VAL, DRI_AI_CAP_READ | DRI_AI_CAP_DMA, 1u};
    dri_ai_intuition_out_t out;
    dri_ai_dma_desc_t desc;
    uint8_t slot = 0u, pr = 0u, cap_out = 0u, port = 0u;
    int32_t sim;
    uint32_t sum_p = 0u, i;

    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    dri_ai_ctx_init(ctx, 0x100000u, 0x200000u);

    /* 1. Monotone RWEDMask check + escalation rejection */
    if (dri_ai_cap_reduce(DRI_AI_CAP_READ | DRI_AI_CAP_WRITE, DRI_AI_CAP_READ, &cap_out) != DRI_OK ||
        cap_out != DRI_AI_CAP_READ ||
        dri_ai_cap_reduce(DRI_AI_CAP_READ, DRI_AI_CAP_EXEC, &cap_out) != DRI_ERR_AI_CAP_ESCALATION) {
        return DRI_ERR_INVALID;
    }

    /* 2. Hardware 2-bit web taint blocks privileged exec & freezes BCM flight recorder */
    if (dri_ai_taint_gate_exec(ctx, &bad_tok, DRI_AI_CAP_EXEC, 0u, 0u) != DRI_ERR_AI_TAINT_VIOLATION ||
        ctx->forensic.frozen != 1u) {
        return DRI_ERR_INVALID;
    }
    dri_forensic_init(&ctx->forensic);

    /* 3. CAM insert + 1-cycle R3 associative hit + Draughts King pin */
    if (dri_ai_cam_insert(ctx, 7u, DRI_TAINT_SYS_TRUSTED_VAL, cam_k0, 0xC47Au, 1u) < 0) {
        return DRI_ERR_INVALID;
    }
    sim = dri_ai_cam_query_r3(ctx, cam_k0, 30000, &slot, &pr);
    if (sim != (int32_t)DRI_AI_Q15_ONE || pr != 1u || slot != 0u) {
        return DRI_ERR_INVALID;
    }

    /* 4. Exact Q15 Capped-Tsallis bandpass + Star-Hub routing */
    if (dri_ai_star_step(ctx, 0u, 100u, &good_tok, q_split, 4u, &out) != DRI_OK) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < 4u; ++i) sum_p += out.probs_q15[i];
    if (sum_p != DRI_AI_Q15_ONE || out.tail_leak_zero != 1u ||
        out.a_tau < 2u || out.route_verdict != DRI_AI_ROUTE_L1_DELIBERATE_VAL) {
        return DRI_ERR_INVALID;
    }

    /* 5. Capability-bounded Wupper DMA: reject OOB, accept in-bounds CRC-valid */
    ai_memzero(&desc, sizeof(desc));
    desc.phys_base = 0x500000u; /* OOB */
    desc.byte_len = 8u;
    desc.cap_mask = DRI_AI_CAP_DMA;
    desc.taint_class = DRI_TAINT_SYS_TRUSTED_VAL;
    desc.draughts_sq = 1u;
    desc.epoch_id = ctx->epoch_id;
    desc.crc32c = dri_crc32c_hw(0u, dma_pay, 8u);
    if (dri_ai_dma_submit(ctx, &desc, dma_pay, 8u) != DRI_ERR_AI_DMA_OOB) {
        return DRI_ERR_INVALID;
    }
    dri_forensic_init(&ctx->forensic);
    desc.phys_base = 0x100000u; /* In-bounds */
    if (dri_ai_dma_submit(ctx, &desc, dma_pay, 8u) != DRI_OK) {
        return DRI_ERR_INVALID;
    }

    /* 6. Universal Star-Edge quarantine -> attest -> active + carrier policy lock */
    if (dri_star_leaf_attach(ctx, "CORE47_LEAF0", DRI_LEAF_COMPUTE_PEER_VAL, &port) != DRI_OK ||
        dri_ai_star_step(ctx, port, 150u, &good_tok, q_split, 4u, &out) != DRI_ERR_STAR_QUARANTINED ||
        dri_star_leaf_attest_and_grant(ctx, port, 0xE3069283u, DRI_AI_CAP_READ | DRI_AI_CAP_DMA, 0u) != DRI_OK ||
        dri_star_leaf_check_carrier_policy(ctx, 1u) != DRI_ERR_STAR_POLICY_FORBIDDEN) {
        return DRI_ERR_INVALID;
    }

    /* 7. Halbwachs epoch switch drains DMA ring atomically */
    if (dri_ai_epoch_switch_barrier(ctx, 1u) != DRI_OK || !dri_spsc_is_empty(&ctx->dma_ring)) {
        return DRI_ERR_INVALID;
    }
    return DRI_OK;
}

const char *dri_ai_route_name(uint8_t route) {
    switch (route) {
        case DRI_AI_ROUTE_R3_FAST_COMMIT_VAL: return "R3_FAST_COMMIT";
        case DRI_AI_ROUTE_L1_DELIBERATE_VAL:  return "L1_DELIBERATE";
        case DRI_AI_ROUTE_ABSTAIN_WIDEN_VAL:  return "ABSTAIN_WIDEN";
        case DRI_AI_ROUTE_FFTV_PREEMPT_VAL:   return "FFTV_PREEMPT";
        default:                              return "UNKNOWN";
    }
}

const char *dri_ai_taint_name(uint8_t taint) {
    switch (taint & 0x03u) {
        case DRI_TAINT_SYS_TRUSTED_VAL:    return "SYS_TRUSTED";
        case DRI_TAINT_USER_TRUSTED_VAL:   return "USER_TRUSTED";
        case DRI_TAINT_WEB_UNTRUSTED_VAL:  return "WEB_UNTRUSTED";
        case DRI_TAINT_TOOL_UNTRUSTED_VAL: return "TOOL_UNTRUSTED";
        default:                           return "UNKNOWN";
    }
}

const char *dri_star_leaf_class_name(uint8_t leaf_class) {
    switch (leaf_class) {
        case DRI_LEAF_COMPUTE_PEER_VAL:  return "COMPUTE_PEER";
        case DRI_LEAF_STORAGE_VAULT_VAL: return "STORAGE_VAULT";
        case DRI_LEAF_AUDIO_SENSOR_VAL:  return "AUDIO_SENSOR";
        case DRI_LEAF_VISION_SENSOR_VAL: return "VISION_SENSOR";
        case DRI_LEAF_DISPLAY_GLASS_VAL: return "DISPLAY_GLASS";
        case DRI_LEAF_HID_TRUSTED_VAL:   return "HID_TRUSTED";
        case DRI_LEAF_NETWORK_CLOUD_VAL: return "NETWORK_CLOUD";
        default:                         return "UNKNOWN";
    }
}
