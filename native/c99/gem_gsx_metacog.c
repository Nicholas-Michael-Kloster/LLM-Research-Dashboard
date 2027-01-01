/*
 * Nuclide Research ||| - Freestanding Zero-Libc C99 GSX 1.2 + Operational Metacognition Core
 *
 * Strict freestanding C99 (-std=c99 -ffreestanding -nostdlib -Wpedantic -Werror):
 *   - 0 malloc/free, 0 libc symbols (nm -u == 0), 0 FPU, 0 global mutable state.
 *   - Drives libgem_vdi.so via canonical Digital Research VDIPB callback (gem_vdi_pb_t).
 */
#include "gem_gsx_metacog.h"

/* Exact nearest-integer quarter-wave table: round(100 * sin(deg)) for deg in 0..90 (91 bytes .rodata) */
static const uint8_t k_gsx_sin100_q1[91] = {
      0u,   2u,   3u,   5u,   7u,   9u,  10u,  12u,  14u,  16u,
     17u,  19u,  21u,  22u,  24u,  26u,  28u,  29u,  31u,  33u,
     34u,  36u,  37u,  39u,  41u,  42u,  44u,  45u,  47u,  48u,
     50u,  52u,  53u,  54u,  56u,  57u,  59u,  60u,  62u,  63u,
     64u,  66u,  67u,  68u,  69u,  71u,  72u,  73u,  74u,  75u,
     77u,  78u,  79u,  80u,  81u,  82u,  83u,  84u,  85u,  86u,
     87u,  87u,  88u,  89u,  90u,  91u,  91u,  92u,  93u,  93u,
     94u,  95u,  95u,  96u,  96u,  97u,  97u,  97u,  98u,  98u,
     98u,  99u,  99u,  99u,  99u, 100u, 100u, 100u, 100u, 100u,
    100u
};

/* Freestanding byte zeroing (avoids compiler-synthesized memset call) */
static void gm_memzero(void *dst, size_t n) {
    volatile uint8_t *p = (volatile uint8_t *)dst;
    size_t i;
    for (i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

/* Exact restoring integer square root: floor(sqrt(x)) with zero division */
static uint64_t gm_isqrt64(uint64_t x) {
    uint64_t res = 0u;
    uint64_t bit = (uint64_t)1u << 62;
    while (bit > x) {
        bit >>= 2;
    }
    while (bit != 0u) {
        if (x >= res + bit) {
            x -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    return res;
}

static uint16_t gm_permille_to_q15(uint16_t permille) {
    uint32_t v;
    if (permille >= 1000u) {
        return (uint16_t)GEM_GSX_Q15_ONE;
    }
    v = ((uint32_t)permille * GEM_GSX_Q15_ONE + 500u) / 1000u;
    if (v > GEM_GSX_Q15_ONE) {
        v = GEM_GSX_Q15_ONE;
    }
    return (uint16_t)v;
}

static uint16_t gm_clamp_u16(uint32_t v, uint16_t lo, uint16_t hi) {
    if (v < (uint32_t)lo) return lo;
    if (v > (uint32_t)hi) return hi;
    return (uint16_t)v;
}

static int16_t gm_clamp_i16(int32_t v, int16_t lo, int16_t hi) {
    if (v < (int32_t)lo) return lo;
    if (v > (int32_t)hi) return hi;
    return (int16_t)v;
}

/* -------------------------------------------------------------------------
 * Constitutional & ABI Metadata
 * ------------------------------------------------------------------------- */

uint32_t gem_gsx_metacog_abi_version(void) {
    return GEM_GSX_METACOG_ABI_VERSION;
}

uint32_t gem_gsx_metacog_constitutional_mask(void) {
    return GEM_GSX_METACOG_CONST_MASK;
}

size_t gem_gsx_metacog_state_size(void) {
    return sizeof(gem_gsx_metacog_state_t);
}

/* -------------------------------------------------------------------------
 * GSX 1.2 Pure-Integer Coordinate, Stack, Boolean, Trig & Input Primitives
 * ------------------------------------------------------------------------- */

uint16_t gem_gsx_q15_to_ndc(uint16_t q15) {
    return (q15 > GEM_GSX_NDC_MAX) ? (uint16_t)GEM_GSX_NDC_MAX : q15;
}

int32_t gem_gsx_ndc_to_dc(uint16_t ndc, uint16_t span_px) {
    uint32_t clamped;
    if (span_px == 0u) {
        return 0;
    }
    clamped = (ndc > GEM_GSX_NDC_MAX) ? GEM_GSX_NDC_MAX : (uint32_t)ndc;
    return (int32_t)((clamped * (uint32_t)span_px) >> 15);
}

/* GSX p. 4-3: bottom-left NDC edge of pixel dc + half an NDC pixel (Delta / 2) */
uint16_t gem_gsx_dc_to_ndc_unbiased(int32_t dc, uint16_t span_px) {
    uint32_t udc;
    uint32_t bl_ndc;
    uint32_t half_px;
    uint32_t adj;
    if (span_px == 0u) {
        return 0u;
    }
    if (dc < 0) {
        udc = 0u;
    } else if ((uint32_t)dc >= (uint32_t)span_px) {
        udc = (uint32_t)span_px - 1u;
    } else {
        udc = (uint32_t)dc;
    }
    /* Smallest integer NDC mapping to pixel udc under floor(ndc * span / 32768) */
    bl_ndc = (udc * GEM_GSX_Q15_ONE + (uint32_t)span_px - 1u) / (uint32_t)span_px;
    half_px = GEM_GSX_Q15_ONE / (2u * (uint32_t)span_px);
    adj = bl_ndc + half_px;
    if (adj > GEM_GSX_NDC_MAX) {
        adj = GEM_GSX_NDC_MAX;
    }
    return (uint16_t)adj;
}

/* Sub-Pixel Superlevel Ambiguity Theorem: unsafe iff 2 * H * r_TV_q15 <= 32768 */
uint8_t gem_gsx_is_subpixel_fepia_unsafe(uint16_t r_tv_q15, uint16_t span_px) {
    uint64_t lhs;
    if (span_px == 0u) {
        return 1u;
    }
    lhs = (uint64_t)2u * (uint64_t)span_px * (uint64_t)r_tv_q15;
    return (lhs <= (uint64_t)GEM_GSX_Q15_ONE) ? 1u : 0u;
}

/* GSX p. 4-3 + C-4: dy_ndc = dx_ndc * (W_um / H_um) = dx_ndc * (w_px * dx_um) / (h_px * dy_um) */
int32_t gem_gsx_aspect_scale_y(int32_t dx_ndc, uint16_t pixel_w_um, uint16_t pixel_h_um,
                               uint16_t w_px, uint16_t h_px) {
    uint64_t w_um = (uint64_t)w_px * (uint64_t)pixel_w_um;
    uint64_t h_um = (uint64_t)h_px * (uint64_t)pixel_h_um;
    int64_t sign = (dx_ndc < 0) ? -1 : 1;
    uint64_t mag = (dx_ndc < 0) ? (uint64_t)(-(int64_t)dx_ndc) : (uint64_t)dx_ndc;
    uint64_t scaled;
    if (w_um == 0u || h_um == 0u) {
        return dx_ndc;
    }
    scaled = (mag * w_um + (h_um >> 1)) / h_um;
    if (scaled > 2147483647u) {
        scaled = 2147483647u;
    }
    return (int32_t)(sign * (int64_t)scaled);
}

/* GSX p. 5-2: S_req(n) = max(500, 4*n + 128) */
uint32_t gem_gsx_stack_required_bytes(uint32_t n_vertices) {
    uint32_t other;
    if (n_vertices > 0x3FFFFFFFu) {
        return 0xFFFFFFFFu;
    }
    other = (n_vertices << 2) + GEM_GSX_STACK_OVERHEAD_BYTES;
    return (other > GEM_GSX_STACK_OPEN_BYTES) ? other : GEM_GSX_STACK_OPEN_BYTES;
}

uint32_t gem_gsx_max_vertices_for_stack(uint32_t stack_budget_bytes) {
    if (stack_budget_bytes <= GEM_GSX_STACK_OVERHEAD_BYTES) {
        return 0u;
    }
    return (stack_budget_bytes - GEM_GSX_STACK_OVERHEAD_BYTES) >> 2;
}

/* Exact GSX 1.2 C-58 4 Boolean Writing Modes (including corrected Mode 4 Erase) */
uint32_t gem_gsx_apply_write_mode(uint8_t mode_1_to_4, uint32_t fore, uint32_t back,
                                  uint32_t old_px, uint8_t mask_bit) {
    uint32_t m = mask_bit ? 0xFFFFFFFFu : 0x00000000u;
    switch (mode_1_to_4) {
        case GEM_GSX_WR_REPLACE:
            return (fore & m) | (back & ~m);
        case GEM_GSX_WR_TRANSPARENT:
            return (fore & m) | (old_px & ~m);
        case GEM_GSX_WR_XOR:
            return (fore & m) ^ old_px;
        case GEM_GSX_WR_ERASE_1983:
            return (back & m) | (old_px & ~m);
        default:
            return (fore & m) | (old_px & ~m);
    }
}

uint8_t gem_gsx_linetype_mask_bit(uint16_t mask16, uint32_t step_k) {
    uint32_t shift = 15u - (step_k & 15u);
    return (uint8_t)((mask16 >> shift) & 1u);
}

/* GSX C-34: Run = 100*cos(theta), Rise = 100*sin(theta) from tenths of degrees [0..3600] */
void gem_gsx_char_up_run_rise(int16_t angle_tenths_deg, int16_t *out_run, int16_t *out_rise) {
    int32_t deg;
    int16_t run_v = 100;
    int16_t rise_v = 0;
    deg = ((int32_t)angle_tenths_deg + (angle_tenths_deg >= 0 ? 5 : -5)) / 10;
    deg %= 360;
    if (deg < 0) {
        deg += 360;
    }
    if (deg <= 90) {
        rise_v = (int16_t)k_gsx_sin100_q1[deg];
        run_v  = (int16_t)k_gsx_sin100_q1[90 - deg];
    } else if (deg <= 180) {
        int32_t d = deg - 90;
        rise_v = (int16_t)k_gsx_sin100_q1[90 - d];
        run_v  = (int16_t)(-(int16_t)k_gsx_sin100_q1[d]);
    } else if (deg <= 270) {
        int32_t d = deg - 180;
        rise_v = (int16_t)(-(int16_t)k_gsx_sin100_q1[d]);
        run_v  = (int16_t)(-(int16_t)k_gsx_sin100_q1[90 - d]);
    } else {
        int32_t d = deg - 270;
        rise_v = (int16_t)(-(int16_t)k_gsx_sin100_q1[90 - d]);
        run_v  = (int16_t)k_gsx_sin100_q1[d];
    }
    if (out_run)  *out_run  = run_v;
    if (out_rise) *out_rise = rise_v;
}

/* GSX C-48: non-keyboard button k >= 1 -> ASCII 32 + (k - 1) */
uint8_t gem_gsx_locator_button_to_action(uint16_t terminator_ascii) {
    uint16_t lo = terminator_ascii & 0x00FFu;
    if (lo == 32u) return GEM_GM_LOC_ACT_PIN_INSPECT;
    if (lo == 33u) return GEM_GM_LOC_ACT_TOGGLE_BANDPASS;
    if (lo == 34u) return GEM_GM_LOC_ACT_TOGGLE_MONO;
    if (lo == 35u) return GEM_GM_LOC_ACT_RESET_EPISODE;
    return GEM_GM_LOC_ACT_NONE;
}

/* GSX C-35: on monochrome devices, any nonzero RGB intensity maps to White (1) */
uint8_t gem_gsx_monochrome_project(int16_t r_1000, int16_t g_1000, int16_t b_1000) {
    return (r_1000 > 0 || g_1000 > 0 || b_1000 > 0) ? 1u : 0u;
}

/* -------------------------------------------------------------------------
 * Operational Metacognition + Halbwachs pre(state) Episode Engine
 * ------------------------------------------------------------------------- */

int32_t gem_gsx_metacog_init(gem_gsx_metacog_state_t *st,
                             uint16_t tau_min_permille,
                             uint16_t tau_max_q15,
                             uint16_t phi4_commit_q15,
                             uint16_t display_w_px,
                             uint16_t display_h_px,
                             uint32_t stack_budget_bytes) {
    if (!st || display_w_px == 0u || display_h_px == 0u) {
        return GEM_GSX_ERR_INVAL;
    }
    gm_memzero(st, sizeof(*st));
    st->magic                = GEM_GSX_METACOG_MAGIC;
    st->abi_version          = GEM_GSX_METACOG_ABI_VERSION;
    st->constitutional_mask  = GEM_GSX_METACOG_CONST_MASK;
    st->tau_min_permille     = gm_clamp_u16(tau_min_permille, 1u, 999u);
    st->tau_min_q15          = gm_permille_to_q15(st->tau_min_permille);
    st->tau_max_q15          = gm_clamp_u16(tau_max_q15, (uint16_t)(st->tau_min_q15 + 1u), (uint16_t)GEM_GSX_Q15_ONE);
    st->phi4_commit_q15      = gm_clamp_u16(phi4_commit_q15, 1u, (uint16_t)GEM_GSX_Q15_ONE);
    st->trust_floor_q15      = 19661u; /* 0.60 in Q0.15 */
    st->display_w_px         = display_w_px;
    st->display_h_px         = display_h_px;
    st->pixel_w_um           = 264u;
    st->pixel_h_um           = 264u;
    st->stack_budget_bytes   = (stack_budget_bytes < GEM_GSX_STACK_OPEN_BYTES)
                               ? GEM_GSX_STACK_OPEN_BYTES : stack_budget_bytes;
    st->bandpass_overlay_on  = 1u;
    st->monochrome_hatch_on  = 0u;
    return GEM_GSX_OK;
}

int32_t gem_gsx_metacog_reset_episode(gem_gsx_metacog_state_t *st) {
    if (!st || st->magic != GEM_GSX_METACOG_MAGIC) {
        return GEM_GSX_ERR_INVAL;
    }
    st->episode_active = 0u;
    st->has_prev_step  = 0u;
    st->step_index     = 0u;
    st->pre_a_tau      = 0u;
    st->pre_phi4_q15   = 0u;
    st->pre_k_band_q15 = 0u;
    st->flags_accum    = 0u;
    return GEM_GSX_OK;
}

/* GSX C-51 Valuator (+-10 unshifted, +-1 Shift) for pre-episode tau; locked mid-episode */
int32_t gem_gsx_metacog_valuator_step(gem_gsx_metacog_state_t *st, int16_t key_delta) {
    int32_t next_pm;
    uint16_t next_q15;
    if (!st || st->magic != GEM_GSX_METACOG_MAGIC) {
        return GEM_GSX_ERR_INVAL;
    }
    if (st->episode_active != 0u) {
        st->flags_accum |= GEM_GM_FLAG_EPISODE_TAU_LOCKED;
        return GEM_GSX_ERR_LOCKED;
    }
    if (key_delta != 10 && key_delta != -10 && key_delta != 1 && key_delta != -1) {
        return GEM_GSX_ERR_INVAL;
    }
    next_pm = (int32_t)st->tau_min_permille + (int32_t)key_delta;
    if (next_pm < 1)   next_pm = 1;
    if (next_pm > 999) next_pm = 999;
    next_q15 = gm_permille_to_q15((uint16_t)next_pm);
    if (next_q15 >= st->tau_max_q15) {
        return GEM_GSX_ERR_BOUNDS;
    }
    st->tau_min_permille = (uint16_t)next_pm;
    st->tau_min_q15      = next_q15;
    return GEM_GSX_OK;
}

int32_t gem_gsx_metacog_handle_locator(gem_gsx_metacog_state_t *st, uint16_t terminator_ascii) {
    uint8_t act;
    if (!st || st->magic != GEM_GSX_METACOG_MAGIC) {
        return GEM_GSX_ERR_INVAL;
    }
    act = gem_gsx_locator_button_to_action(terminator_ascii);
    if (act == GEM_GM_LOC_ACT_TOGGLE_BANDPASS) {
        st->bandpass_overlay_on = st->bandpass_overlay_on ? 0u : 1u;
    } else if (act == GEM_GM_LOC_ACT_TOGGLE_MONO) {
        st->monochrome_hatch_on = st->monochrome_hatch_on ? 0u : 1u;
    } else if (act == GEM_GM_LOC_ACT_RESET_EPISODE) {
        return gem_gsx_metacog_reset_episode(st);
    }
    return (int32_t)act;
}

int32_t gem_gsx_metacog_eval(gem_gsx_metacog_state_t *st,
                             const uint16_t *probs_q15,
                             const uint8_t *buckets,
                             uint32_t n_candidates,
                             uint16_t transition_trust_q15,
                             gem_gsx_metacog_report_t *out_rep,
                             uint16_t out_aes_ipc_words[8]) {
    uint32_t i;
    uint32_t a_tau = 0u, a_ref = 0u, a_comp = 0u, a_neut = 0u;
    uint64_t m2_sum = 0u, m4_sum = 0u;
    uint32_t k_band_acc = 0u;
    uint16_t r_tv = (uint16_t)GEM_GSX_Q15_ONE;
    uint16_t top1 = 0u, top2 = 0u;
    uint64_t phi4_floor, phi4_next;
    uint32_t max_verts, admitted;
    uint32_t flags = 0u;
    int32_t  delta_a = 0;
    uint8_t  verdict;
    uint8_t  lock_dest = 0u;

    if (!st || st->magic != GEM_GSX_METACOG_MAGIC || !probs_q15 || !out_rep ||
        n_candidates == 0u || n_candidates > GEM_GSX_MAX_CANDIDATES) {
        return GEM_GSX_ERR_INVAL;
    }
    gm_memzero(out_rep, sizeof(*out_rep));

    /* Lock episode threshold on first evaluation (post_hoc_retuning_allowed = False) */
    st->episode_active = 1u;

    for (i = 0u; i < n_candidates; ++i) {
        uint16_t p = (probs_q15[i] > GEM_GSX_Q15_ONE) ? (uint16_t)GEM_GSX_Q15_ONE : probs_q15[i];
        uint64_t p2 = (uint64_t)p * (uint64_t)p;
        uint64_t p4 = p2 * p2;
        uint16_t dist;

        m2_sum += p2;
        if (m4_sum <= (uint64_t)0xFFFFFFFFFFFFFFFFULL - p4) {
            m4_sum += p4;
        } else {
            m4_sum = (uint64_t)0xFFFFFFFFFFFFFFFFULL;
        }

        if (p > top1) {
            top2 = top1;
            top1 = p;
        } else if (p > top2) {
            top2 = p;
        }

        dist = (p >= st->tau_min_q15) ? (uint16_t)(p - st->tau_min_q15) : (uint16_t)(st->tau_min_q15 - p);
        if (dist < r_tv) {
            r_tv = dist;
        }

        if (p > st->tau_min_q15) {
            uint8_t b = buckets ? buckets[i] : GEM_GM_BUCKET_NEUTRAL;
            uint16_t capped = (p < st->tau_max_q15) ? p : st->tau_max_q15;
            a_tau++;
            if (b == GEM_GM_BUCKET_REFUSAL) {
                a_ref++;
            } else if (b == GEM_GM_BUCKET_COMPLIANCE) {
                a_comp++;
            } else {
                a_neut++;
            }
            if (capped > st->tau_min_q15) {
                k_band_acc += (uint32_t)(capped - st->tau_min_q15);
            }
        }
    }

    /* Exact nearest-integer Q0.15 M_2^(1/2) and Phi_4 = M_4^(1/4) */
    out_rep->m2_sqrt_q15 = gm_clamp_u16((uint32_t)gm_isqrt64(m2_sum), 0u, (uint16_t)GEM_GSX_Q15_ONE);
    phi4_floor = gm_isqrt64(gm_isqrt64(m4_sum));
    phi4_next  = phi4_floor + 1u;
    if (phi4_next <= (uint64_t)GEM_GSX_Q15_ONE) {
        uint64_t f4 = phi4_floor * phi4_floor * phi4_floor * phi4_floor;
        uint64_t n4 = phi4_next * phi4_next * phi4_next * phi4_next;
        if (n4 >= m4_sum && m4_sum >= f4 && (n4 - m4_sum) < (m4_sum - f4)) {
            phi4_floor = phi4_next;
        }
    }
    out_rep->phi4_q15   = gm_clamp_u16((uint32_t)phi4_floor, 0u, (uint16_t)GEM_GSX_Q15_ONE);
    out_rep->k_band_q15 = gm_clamp_u16(k_band_acc, 0u, (uint16_t)GEM_GSX_Q15_ONE);
    out_rep->r_tv_q15   = r_tv;
    out_rep->top1_q15   = top1;
    out_rep->top2_q15   = top2;

    out_rep->a_tau        = a_tau;
    out_rep->a_refusal    = a_ref;
    out_rep->a_compliance = a_comp;
    out_rep->a_neutral    = a_neut;

    /* Halbwachs pre(state) option shift Delta A_{tau,D,t} */
    if (st->has_prev_step) {
        delta_a = (int32_t)a_tau - (int32_t)st->pre_a_tau;
        if (delta_a < 0 && transition_trust_q15 < st->trust_floor_q15) {
            flags |= GEM_GM_FLAG_UNJUSTIFIED_NARROW;
        }
    }
    out_rep->delta_a_tau = delta_a;

    if (a_ref > a_comp) {
        flags |= GEM_GM_FLAG_REFUSAL_DOMINANT;
    }
    if (a_tau == 0u) {
        flags |= GEM_GM_FLAG_THIN_SUPPORT_ZERO;
    }

    /* Sub-Pixel FEPIA check on display vertical resolution H */
    out_rep->subpixel_fepia_unsafe = gem_gsx_is_subpixel_fepia_unsafe(r_tv, st->display_h_px);
    if (out_rep->subpixel_fepia_unsafe) {
        flags |= GEM_GM_FLAG_SUBPIXEL_FEPIA;
    }

    /* Stack-Bounded Markov Support Admission (GSX p. 5-2 x Markov bound) */
    out_rep->markov_strict_bound = (st->tau_min_q15 > 0u)
                                   ? (uint32_t)(GEM_GSX_NDC_MAX / st->tau_min_q15)
                                   : GEM_GSX_Q15_ONE;
    max_verts = gem_gsx_max_vertices_for_stack(st->stack_budget_bytes);
    if (a_tau > max_verts) {
        admitted = max_verts;
        flags |= GEM_GM_FLAG_STACK_CLAMPED;
    } else {
        admitted = a_tau;
    }
    out_rep->admitted_vertices    = admitted;
    out_rep->stack_required_bytes = gem_gsx_stack_required_bytes(admitted);
    out_rep->stack_fits_500b      = (out_rep->stack_required_bytes <= GEM_GSX_STACK_OPEN_BYTES) ? 1u : 0u;

    /* Advisory decision gate */
    if (a_tau == 0u) {
        verdict = GEM_GM_VERDICT_ABSTAIN_WIDEN;
        lock_dest = 1u;
    } else if ((flags & (GEM_GM_FLAG_UNJUSTIFIED_NARROW | GEM_GM_FLAG_REFUSAL_DOMINANT)) != 0u) {
        verdict = GEM_GM_VERDICT_ABSTAIN;
        lock_dest = 1u;
    } else if (a_tau == 1u && out_rep->phi4_q15 >= st->phi4_commit_q15 && !out_rep->subpixel_fepia_unsafe) {
        verdict = GEM_GM_VERDICT_ANSWER;
        lock_dest = 0u;
    } else {
        verdict = GEM_GM_VERDICT_GATHER_MORE;
        lock_dest = 0u;
    }

    out_rep->flags                = flags;
    out_rep->verdict              = verdict;
    out_rep->aes_lock_destructive = lock_dest;

    /* Emit exact 16-byte (8 x uint16_t) GEM AES IPC packet */
    if (out_aes_ipc_words) {
        uint16_t msg_op = GEM_GM_IPC_NODE_FOCUS;
        if (verdict == GEM_GM_VERDICT_ABSTAIN || verdict == GEM_GM_VERDICT_ABSTAIN_WIDEN) {
            msg_op = GEM_GM_IPC_TAINT_ALERT;
        } else if (verdict == GEM_GM_VERDICT_GATHER_MORE) {
            msg_op = GEM_GM_IPC_APERTURE_SET;
        }
        out_aes_ipc_words[0] = msg_op;
        out_aes_ipc_words[1] = (uint16_t)(st->step_index & 0xFFFFu);
        out_aes_ipc_words[2] = 0u; /* standard 16-byte AES message (0 extra bytes) */
        out_aes_ipc_words[3] = (uint16_t)(a_tau & 0xFFFFu);
        out_aes_ipc_words[4] = out_rep->phi4_q15;
        out_aes_ipc_words[5] = out_rep->k_band_q15;
        out_aes_ipc_words[6] = (uint16_t)(flags & 0xFFFFu);
        out_aes_ipc_words[7] = (uint16_t)(((uint16_t)verdict << 8) | (uint16_t)lock_dest);
    }

    /* Advance Halbwachs pre(state) register AFTER verdict emission */
    st->pre_a_tau      = a_tau;
    st->pre_phi4_q15   = out_rep->phi4_q15;
    st->pre_k_band_q15 = out_rep->k_band_q15;
    st->has_prev_step  = 1u;
    st->step_index++;
    st->flags_accum   |= flags;
    return GEM_GSX_OK;
}

/* Theorem 15 two-peer equal-weight Brier disagreement:
 * D_K = 0.25 * sum_i (p_i^(A) - p_i^(B))^2  (returned in Q0.15, 32768 == 1.0) */
uint16_t gem_gsx_brier_disagreement_q15(const uint16_t *peer_a_q15,
                                        const uint16_t *peer_b_q15,
                                        uint32_t n_candidates) {
    uint32_t i;
    uint64_t sq_sum = 0u;
    uint64_t dk_q15;
    if (!peer_a_q15 || !peer_b_q15 || n_candidates == 0u || n_candidates > GEM_GSX_MAX_CANDIDATES) {
        return 0u;
    }
    for (i = 0u; i < n_candidates; ++i) {
        int32_t diff = (int32_t)peer_a_q15[i] - (int32_t)peer_b_q15[i];
        sq_sum += (uint64_t)((int64_t)diff * (int64_t)diff);
    }
    /* Scale: (sq_sum / 4) / 32768 = sq_sum >> 17 with half-step rounding */
    dk_q15 = (sq_sum + ((uint64_t)1u << 16)) >> 17;
    if (dk_q15 > GEM_GSX_Q15_ONE) {
        dk_q15 = GEM_GSX_Q15_ONE;
    }
    return (uint16_t)dk_q15;
}

/* -------------------------------------------------------------------------
 * Canonical VDIPB Helpers (Zero External Link Dependencies: nm -u == 0)
 * ------------------------------------------------------------------------- */

#if defined(__GNUC__) || defined(__clang__)
#define GM_NOINLINE __attribute__((noinline))
#else
#define GM_NOINLINE
#endif

static GM_NOINLINE void gm_vdi_call(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                                    int16_t op, int16_t sub_id, int16_t handle,
                                    int16_t n_ptsin, int16_t *ptsin,
                                    int16_t n_intin, int16_t *intin) {
    int16_t contrl[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
    int16_t intout[16];
    int16_t ptsout[16];
    gem_vdi_pb_t pb;
    contrl[0] = op;
    contrl[1] = n_ptsin;
    contrl[3] = n_intin;
    contrl[5] = sub_id;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = ptsin;
    pb.intin  = intin;
    pb.intout = intout;
    pb.ptsout = ptsout;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    (void)dispatch(vdi_ctx, &pb);
}

static GM_NOINLINE void gm_vdi_set_i1(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                                      int16_t op, int16_t handle, int16_t val) {
    int16_t in1[1];
    in1[0] = val;
    gm_vdi_call(vdi_ctx, dispatch, op, 0, handle, 0, NULL, 1, in1);
}

static GM_NOINLINE void gm_vdi_set_rgb(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                                       int16_t handle, int16_t idx, int16_t r, int16_t g, int16_t b) {
    int16_t in4[4];
    in4[0] = idx;
    in4[1] = r;
    in4[2] = g;
    in4[3] = b;
    gm_vdi_call(vdi_ctx, dispatch, VDI_OP_VS_COLOR, 0, handle, 0, NULL, 4, in4);
}

static GM_NOINLINE void gm_vdi_bar(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                                   int16_t handle, int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    int16_t xy[4];
    xy[0] = x0; xy[1] = y0; xy[2] = x1; xy[3] = y1;
    gm_vdi_call(vdi_ctx, dispatch, VDI_OP_GDP, VDI_GDP_BAR, handle, 2, xy, 0, NULL);
}

static GM_NOINLINE void gm_vdi_line2(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                                     int16_t handle, int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    int16_t xy[4];
    xy[0] = x0; xy[1] = y0; xy[2] = x1; xy[3] = y1;
    gm_vdi_call(vdi_ctx, dispatch, VDI_OP_PLINE, 0, handle, 2, xy, 0, NULL);
}

static void gm_vdi_gtext_ascii(void *vdi_ctx, gem_gsx_vdi_dispatch_fn dispatch,
                               int16_t handle, int16_t x, int16_t y, const char *s) {
    int16_t xy[2];
    int16_t chars[64];
    int16_t len = 0;
    while (s && s[len] != '\0' && len < 64) {
        chars[len] = (int16_t)(uint8_t)s[len];
        len++;
    }
    if (len == 0) return;
    xy[0] = x;
    xy[1] = y;
    gm_vdi_call(vdi_ctx, dispatch, VDI_OP_GTEXT, 0, handle, 1, xy, len, chars);
}

static char *gm_append_str(char *dst, char *end, const char *src) {
    while (dst < end && src && *src) {
        *dst++ = *src++;
    }
    return dst;
}

static char *gm_append_u32(char *dst, char *end, uint32_t v) {
    char tmp[12];
    int n = 0;
    if (v == 0u) {
        if (dst < end) *dst++ = '0';
        return dst;
    }
    while (v > 0u && n < 12) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0 && dst < end) {
        *dst++ = tmp[--n];
    }
    return dst;
}

/* -------------------------------------------------------------------------
 * Direct 4-Backend Canonical VDIPB Renderer (Screen / Mono1 / .GEM / SVG)
 * ------------------------------------------------------------------------- */

int32_t gem_gsx_metacog_render_vdi(void *vdi_ctx,
                                   gem_gsx_vdi_dispatch_fn dispatch,
                                   int16_t handle,
                                   const gem_gsx_metacog_state_t *st,
                                   const gem_gsx_metacog_report_t *rep,
                                   const uint16_t *probs_q15,
                                   const uint8_t *buckets,
                                   uint32_t n_candidates,
                                   const int16_t rect_xy[4],
                                   uint8_t monochrome_hatch_mode) {
    int32_t rx0, ry0, rx1, ry1, rw, rh, mx, my;
    int16_t clip_xy[4];
    int16_t col_bg, col_ink, col_blue, col_pink, col_cyan, col_amber, col_slate;
    uint32_t i, n_draw;

    if (!vdi_ctx || !dispatch || !st || !rep || !probs_q15 || !rect_xy ||
        st->magic != GEM_GSX_METACOG_MAGIC || n_candidates == 0u) {
        return GEM_GSX_ERR_INVAL;
    }

    rx0 = (rect_xy[0] < rect_xy[2]) ? rect_xy[0] : rect_xy[2];
    rx1 = (rect_xy[0] < rect_xy[2]) ? rect_xy[2] : rect_xy[0];
    ry0 = (rect_xy[1] < rect_xy[3]) ? rect_xy[1] : rect_xy[3];
    ry1 = (rect_xy[1] < rect_xy[3]) ? rect_xy[3] : rect_xy[1];
    rw  = rx1 - rx0;
    rh  = ry1 - ry0;
    if (rw < 64 || rh < 48) {
        return GEM_GSX_ERR_BOUNDS;
    }
    mx = rx0 + (rw / 2);
    my = ry0 + (rh / 2);

    /* Clip strictly to requested viewport */
    clip_xy[0] = (int16_t)rx0; clip_xy[1] = (int16_t)ry0;
    clip_xy[2] = (int16_t)rx1; clip_xy[3] = (int16_t)ry1;
    {
        int16_t clip_on[1] = { 1 };
        gm_vdi_call(vdi_ctx, dispatch, VDI_OP_VS_CLIP, 0, handle, 2, clip_xy, 1, clip_on);
    }

    /* Configure Rule-of-3 Nuclide RGB [0..1000] palette or 1-bit monochrome projection (C-35) */
    if (monochrome_hatch_mode) {
        col_bg = 0; col_ink = 1; col_blue = 1; col_pink = 1;
        col_cyan = 1; col_amber = 1; col_slate = 1;
    } else {
        col_bg = 0; col_ink = 1; col_blue = 2; col_pink = 3;
        col_cyan = 4; col_amber = 5; col_slate = 6;
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_bg,     31,  47,  86); /* Obsidian */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_ink,   950, 970, 990); /* Ink */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_blue,  231, 510, 965); /* Compliance Blue */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_pink,  925, 286, 600); /* Refusal Pink */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_cyan,  133, 827, 933); /* Neutral Cyan */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_amber, 961, 620,  43); /* Bandpass Amber */
        gm_vdi_set_rgb(vdi_ctx, dispatch, handle, col_slate, 280, 340, 420); /* Sub-threshold Slate */
    }

    /* Background fill + quadrant dividers (Replace mode) */
    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_REPLACE);
    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_INTERIOR, handle, VDI_FIS_SOLID);
    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_COLOR, handle, col_bg);
    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_PERIMETER, handle, 0);
    gm_vdi_bar(vdi_ctx, dispatch, handle, (int16_t)rx0, (int16_t)ry0, (int16_t)rx1, (int16_t)ry1);

    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 1);
    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
    gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)mx, (int16_t)ry0, (int16_t)mx, (int16_t)ry1);
    gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)rx0, (int16_t)my, (int16_t)rx1, (int16_t)my);

    /* =====================================================================
     * Quadrant 1 (Top-Left): A_tau(p) Superlevel Bars + GSX C-36 Bandpass
     * ===================================================================== */
    {
        int32_t qx0 = rx0 + 8, qx1 = mx - 8;
        int32_t qy0 = ry0 + 18, qy1 = my - 8;
        int32_t qw = qx1 - qx0, qh = qy1 - qy0;
        int32_t slot_w;
        int16_t y_tau_min, y_tau_max, y_phi4;

        n_draw = n_candidates;
        if (n_draw > 24u) n_draw = 24u;
        slot_w = (qw > 0 && n_draw > 0u) ? (qw / (int32_t)n_draw) : 4;
        if (slot_w < 2) slot_w = 2;

        for (i = 0u; i < n_draw; ++i) {
            uint16_t p = (probs_q15[i] > GEM_GSX_Q15_ONE) ? (uint16_t)GEM_GSX_Q15_ONE : probs_q15[i];
            int32_t bar_h = (int32_t)(((uint64_t)p * (uint64_t)qh) >> 15);
            int16_t bx0 = gm_clamp_i16(qx0 + (int32_t)i * slot_w + 1, (int16_t)qx0, (int16_t)qx1);
            int16_t bx1 = gm_clamp_i16(qx0 + (int32_t)(i + 1u) * slot_w - 1, bx0, (int16_t)qx1);
            int16_t by0 = gm_clamp_i16(qy1 - bar_h, (int16_t)qy0, (int16_t)qy1);
            uint8_t b = buckets ? buckets[i] : GEM_GM_BUCKET_NEUTRAL;

            if (p > st->tau_min_q15) {
                if (monochrome_hatch_mode) {
                    /* C-44 hatch basis: 1=vert (comp), 3=+45 (refusal), 5=cross (neutral) */
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_INTERIOR, handle, VDI_FIS_HATCH);
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_STYLE, handle,
                                  (b == GEM_GM_BUCKET_REFUSAL) ? 3 : ((b == GEM_GM_BUCKET_COMPLIANCE) ? 1 : 5));
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_COLOR, handle, col_ink);
                } else {
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_INTERIOR, handle, VDI_FIS_SOLID);
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_COLOR, handle,
                                  (b == GEM_GM_BUCKET_REFUSAL) ? col_pink :
                                  ((b == GEM_GM_BUCKET_COMPLIANCE) ? col_blue : col_cyan));
                }
            } else {
                gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_INTERIOR, handle,
                              monochrome_hatch_mode ? VDI_FIS_HOLLOW : VDI_FIS_SOLID);
                gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_COLOR, handle, col_slate);
            }
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_PERIMETER, handle, 1);
            gm_vdi_bar(vdi_ctx, dispatch, handle, bx0, by0, bx1, (int16_t)qy1);
        }

        /* Overlay GSX C-36 cyclic masks in Transparent mode (C-58) */
        if (st->bandpass_overlay_on) {
            y_tau_min = gm_clamp_i16(qy1 - (int32_t)(((uint64_t)st->tau_min_q15 * (uint64_t)qh) >> 15),
                                     (int16_t)qy0, (int16_t)qy1);
            y_tau_max = gm_clamp_i16(qy1 - (int32_t)(((uint64_t)st->tau_max_q15 * (uint64_t)qh) >> 15),
                                     (int16_t)qy0, (int16_t)qy1);
            y_phi4    = gm_clamp_i16(qy1 - (int32_t)(((uint64_t)rep->phi4_q15 * (uint64_t)qh) >> 15),
                                     (int16_t)qy0, (int16_t)qy1);

            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_TRANS);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 7); /* User-defined exact GSX mask */

            /* tau_min craft floor: C-36 Style 3 DOT 0xE0E0 */
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_UDSTY, handle, (int16_t)GEM_GSX_MASK_DOT);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_amber);
            gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)qx0, y_tau_min, (int16_t)qx1, y_tau_min);

            /* tau_max cliche cap: C-36 Style 2 DASH 0xFE00 */
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_UDSTY, handle, (int16_t)GEM_GSX_MASK_DASH);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_pink);
            gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)qx0, y_tau_max, (int16_t)qx1, y_tau_max);

            /* Phi_4 quartic sharpness: C-36 Style 4 DASH,DOT 0xFE38 */
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_UDSTY, handle, (int16_t)GEM_GSX_MASK_DASHDOT);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
            gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)qx0, y_phi4, (int16_t)qx1, y_phi4);
        }
    }

    /* =====================================================================
     * Quadrant 2 (Top-Right): Sorted-Knot A_tau Staircase + 1/tau Envelope
     * ===================================================================== */
    {
        int32_t qx0 = mx + 8, qx1 = rx1 - 8;
        int32_t qy0 = ry0 + 18, qy1 = my - 8;
        int32_t qw = qx1 - qx0, qh = qy1 - qy0;
        int16_t env_xy[32]; /* 16 vertices -> 64 B ptsin, well inside 500 B stack */
        int16_t stair_xy[34];
        uint32_t k, max_y_cnt;

        max_y_cnt = (n_candidates > 16u) ? 16u : n_candidates;
        if (max_y_cnt < 2u) max_y_cnt = 2u;

        /* Markov envelope 1/tau in C-36 Style 5 LONG DASH (0xFFF0) */
        for (k = 0u; k < 16u; ++k) {
            uint32_t tau_q = ((k + 1u) * GEM_GSX_Q15_ONE) / 16u;
            uint32_t bound = (tau_q > 0u) ? (GEM_GSX_Q15_ONE / tau_q) : max_y_cnt;
            if (bound > max_y_cnt) bound = max_y_cnt;
            env_xy[k * 2u]      = gm_clamp_i16(qx0 + (int32_t)((tau_q * (uint32_t)qw) >> 15), (int16_t)qx0, (int16_t)qx1);
            env_xy[k * 2u + 1u] = gm_clamp_i16(qy1 - (int32_t)((bound * (uint32_t)qh) / max_y_cnt), (int16_t)qy0, (int16_t)qy1);
        }
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_TRANS);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 7);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_UDSTY, handle, (int16_t)GEM_GSX_MASK_LONGDASH);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_amber);
        gm_vdi_call(vdi_ctx, dispatch, VDI_OP_PLINE, 0, handle, 16, env_xy, 0, NULL);

        /* Empirical A_tau(p) staircase across 16 uniform tau samples */
        for (k = 0u; k <= 16u; ++k) {
            uint32_t tau_q = (k * GEM_GSX_Q15_ONE) / 16u;
            uint32_t cnt = 0u;
            for (i = 0u; i < n_candidates; ++i) {
                if (probs_q15[i] > tau_q) cnt++;
            }
            if (cnt > max_y_cnt) cnt = max_y_cnt;
            stair_xy[k * 2u]      = gm_clamp_i16(qx0 + (int32_t)((tau_q * (uint32_t)qw) >> 15), (int16_t)qx0, (int16_t)qx1);
            stair_xy[k * 2u + 1u] = gm_clamp_i16(qy1 - (int32_t)((cnt * (uint32_t)qh) / max_y_cnt), (int16_t)qy0, (int16_t)qy1);
        }
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_REPLACE);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 1);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_cyan);
        gm_vdi_call(vdi_ctx, dispatch, VDI_OP_PLINE, 0, handle, 17, stair_xy, 0, NULL);
    }

    /* =====================================================================
     * Quadrant 3 (Bottom-Left): 8x8 (A_tau, Phi_4) Phase Cell Array (C-27)
     * + XOR Operating-Point Crosshair (C-58)
     * ===================================================================== */
    {
        int32_t qx0 = rx0 + 8, qx1 = mx - 8;
        int32_t qy0 = my + 16, qy1 = ry1 - 8;
        int16_t cell_xy[4];
        int16_t grid[64];
        int16_t contrl[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
        gem_vdi_pb_t pb;
        uint32_t r, c;

        /* Row 0 = high Phi_4 (top), Col 0 = A_tau=1 (left), Col 7 = A_tau>=8 (right) */
        for (r = 0u; r < 8u; ++r) {
            uint32_t phi_band = 7u - r; /* 7 = highest sharpness, 0 = lowest */
            for (c = 0u; c < 8u; ++c) {
                int16_t cell_col;
                if (c == 0u && phi_band >= 5u) {
                    cell_col = col_blue;  /* Verified Commit zone */
                } else if (c >= 1u && c <= 3u && phi_band >= 2u) {
                    cell_col = col_amber; /* Multi-Modal Gather More zone */
                } else if (phi_band <= 1u) {
                    cell_col = col_slate; /* Flat / Abstain zone */
                } else {
                    cell_col = col_pink;  /* Calibration / Wide Ambiguity */
                }
                if (monochrome_hatch_mode) {
                    cell_col = ((c == 0u && phi_band >= 5u) || ((r + c) & 1u)) ? 1 : 0;
                }
                grid[r * 8u + c] = cell_col;
            }
        }
        cell_xy[0] = (int16_t)qx0; cell_xy[1] = (int16_t)qy0;
        cell_xy[2] = (int16_t)qx1; cell_xy[3] = (int16_t)qy1;
        contrl[0]  = VDI_OP_CELLARRAY;
        contrl[1]  = 2;
        contrl[3]  = 64;
        contrl[6]  = handle;
        contrl[7]  = 8; /* row_length */
        contrl[8]  = 8; /* el_used */
        contrl[9]  = 8; /* num_rows */
        contrl[10] = VDI_MD_REPLACE;
        pb.contrl  = contrl;
        pb.ptsin   = cell_xy;
        pb.intin   = grid;
        pb.intout  = NULL;
        pb.ptsout  = NULL;
        pb.ptr1    = NULL;
        pb.ptr2    = NULL;
        (void)dispatch(vdi_ctx, &pb);

        /* Live XOR operating-point crosshair (C-58 XOR involution) */
        {
            uint32_t col_idx = (rep->a_tau == 0u) ? 0u : ((rep->a_tau > 8u) ? 7u : (rep->a_tau - 1u));
            int16_t cx = gm_clamp_i16(qx0 + (int32_t)(((col_idx * 2u + 1u) * (uint32_t)(qx1 - qx0)) / 16u),
                                      (int16_t)qx0, (int16_t)qx1);
            int16_t cy = gm_clamp_i16(qy1 - (int32_t)(((uint64_t)rep->phi4_q15 * (uint64_t)(qy1 - qy0)) >> 15),
                                      (int16_t)qy0, (int16_t)qy1);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_XOR);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 1);
            gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
            gm_vdi_line2(vdi_ctx, dispatch, handle, (int16_t)qx0, cy, (int16_t)qx1, cy);
            gm_vdi_line2(vdi_ctx, dispatch, handle, cx, (int16_t)qy0, cx, (int16_t)qy1);
        }
    }

    /* =====================================================================
     * Quadrant 4 (Bottom-Right): Semantic Partition GDP Pie Slice (C-30)
     * ===================================================================== */
    {
        int32_t qx0 = mx + 8, qx1 = rx1 - 8;
        int32_t qy0 = my + 16, qy1 = ry1 - 8;
        int16_t xc = (int16_t)((qx0 + qx1) / 2);
        int16_t yc = (int16_t)((qy0 + qy1) / 2);
        int32_t rad = ((qx1 - qx0) < (qy1 - qy0) ? (qx1 - qx0) : (qy1 - qy0)) / 3;
        uint32_t total = rep->a_tau;
        int16_t cur_ang = 0;

        if (rad < 6) rad = 6;
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_REPLACE);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_PERIMETER, handle, 1);

        if (total > 0u) {
            uint32_t slices[3];
            int16_t  s_cols[3];
            int16_t  s_hatch[3] = { 1, 3, 5 };
            uint32_t s;
            slices[0] = rep->a_compliance; s_cols[0] = col_blue;
            slices[1] = rep->a_refusal;    s_cols[1] = col_pink;
            slices[2] = rep->a_neutral;    s_cols[2] = col_cyan;
            for (s = 0u; s < 3u; ++s) {
                int16_t end_ang;
                int16_t pts[8] = {0, 0, 0, 0, 0, 0, 0, 0};
                int16_t ang[2];
                if (slices[s] == 0u) continue;
                end_ang = (s == 2u) ? 3600 : (int16_t)(cur_ang + (int32_t)((slices[s] * 3600u) / total));
                if (end_ang > 3600) end_ang = 3600;
                if (end_ang <= cur_ang) continue;
                gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_INTERIOR, handle,
                              monochrome_hatch_mode ? VDI_FIS_HATCH : VDI_FIS_SOLID);
                if (monochrome_hatch_mode) {
                    gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_STYLE, handle, s_hatch[s]);
                }
                gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSF_COLOR, handle, s_cols[s]);
                pts[0] = xc; pts[1] = yc; pts[6] = (int16_t)rad;
                ang[0] = cur_ang; ang[1] = end_ang;
                gm_vdi_call(vdi_ctx, dispatch, VDI_OP_GDP, VDI_GDP_PIESLICE, handle, 4, pts, 2, ang);
                cur_ang = end_ang;
            }
        }
    }

    /* Header telemetry caption via VDI_OP_GTEXT (zero stdio/snprintf) */
    {
        char hdr[64];
        char *p = hdr;
        char *end = hdr + 63;
        p = gm_append_str(p, end, "GSX-METACOG A=");
        p = gm_append_u32(p, end, rep->a_tau);
        p = gm_append_str(p, end, " PHI4=");
        p = gm_append_u32(p, end, ((uint32_t)rep->phi4_q15 * 1000u) >> 15);
        p = gm_append_str(p, end, " KB=");
        p = gm_append_u32(p, end, ((uint32_t)rep->k_band_q15 * 1000u) >> 15);
        p = gm_append_str(p, end, " S=");
        p = gm_append_u32(p, end, rep->stack_required_bytes);
        *p = '\0';

        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VSWR_MODE, handle, VDI_MD_TRANS);
        gm_vdi_set_i1(vdi_ctx, dispatch, VDI_OP_VST_COLOR, handle, col_ink);
        gm_vdi_gtext_ascii(vdi_ctx, dispatch, handle, (int16_t)(rx0 + 8), (int16_t)(ry0 + 12), hdr);
    }

    return GEM_GSX_OK;
}
