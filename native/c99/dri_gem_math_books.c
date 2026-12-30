/* Nuclide Research ||| - Freestanding Zero-Libc C99 GEM & Atari Books Math Core
 *
 * Strictly freestanding C99 (-std=c99 -O2 -Wall -Wextra -Werror -ffreestanding
 * -nostdlib -fno-builtin -fno-tree-loop-distribute-patterns):
 *   - nm -u == 0 (zero external libc / libm imports)
 *   - Zero heap allocation, zero FPU instructions
 *   - Exact integer / Q-format / fixed-point arithmetic
 */
#include "dri_gem_math_books.h"

/* =========================================================================
 * Internal Zero-Libc Integer Primitives
 * ========================================================================= */

static int32_t clamp_i64_to_i32(int64_t v) {
    if (v > 2147483647LL) return 2147483647;
    if (v < -2147483647LL - 1LL) return (-2147483647 - 1);
    return (int32_t)v;
}

static int16_t clamp_i32_to_i16(int32_t v) {
    if (v > 32767) return 32767;
    if (v < -32768) return -32768;
    return (int16_t)v;
}

/* Exact mathematical floor(a / b) for b > 0, zero signed-shift UB */
static int64_t floor_div_i64(int64_t a, int64_t b) {
    if (a >= 0LL) {
        return a / b;
    }
    return -(((-a) + b - 1LL) / b);
}

/* Exact signed symmetric half-up (a * b) / d without intermediate 2*prod overflow */
static int64_t sym_mul_div_i64(int64_t a, int64_t b, int64_t d) {
    int64_t prod, q0, r0, adj;
    if (d == 0LL) {
        return 0LL;
    }
    prod = a * b;
    q0 = prod / d;
    r0 = prod % d;
    adj = (2LL * r0) / d;
    return q0 + adj;
}

/* Exact nearest-integer square root of 64-bit unsigned integer */
static uint64_t isqrt64_round(uint64_t n) {
    uint64_t bit = (uint64_t)1u << 62;
    uint64_t res = 0u;
    uint64_t rem = n;
    while (bit > rem) {
        bit >>= 2;
    }
    while (bit != 0u) {
        if (rem >= res + bit) {
            rem -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    /* Round half-up: sqrt(n) >= res + 0.5 iff n - res^2 > res */
    if (rem > res) {
        res += 1u;
    }
    return res;
}

/* Compact Q30 quarter-wave sin(0..90 deg) + tenth-degree addition LUTs (444 B) */
static const int32_t k_sin_deg_q30[91] = {
             0,   18739379,   37473049,   56195305,   74900443,   93582766,  112236583,
     130856211,  149435979,  167970228,  186453311,  204879599,  223243478,  241539355,
     259761657,  277904834,  295963357,  313931728,  331804471,  349576144,  367241333,
     384794656,  402230767,  419544355,  436730145,  453782903,  470697435,  487468587,
     504091252,  520560366,  536870912,  553017922,  568996477,  584801711,  600428808,
     615873009,  631129609,  646193961,  661061475,  675727625,  690187940,  704438018,
     718473518,  732290163,  745883746,  759250125,  772385229,  785285058,  797945680,
     810363241,  822533958,  834454122,  846120104,  857528349,  868675383,  879557810,
     890172315,  900515665,  910584710,  920376381,  929887697,  939115760,  948057759,
     956710970,  965072759,  973140576,  980911966,  988384560,  995556083, 1002424350,
    1008987269, 1015242840, 1021189159, 1026824413, 1032146887, 1037154959, 1041847103,
    1046221891, 1050277989, 1054014162, 1057429273, 1060522280, 1063292242, 1065738315,
    1067859754, 1069655912, 1071126243, 1072270298, 1073087729, 1073578288, 1073741824
};

static const int32_t k_sin_tenth_q30[10] = {
    0, 1874032, 3748058, 5622073, 7496071, 9370046, 11243993, 13117905, 14991777, 16865604
};

static const int32_t k_cos_tenth_q30[10] = {
    1073741824, 1073740189, 1073735282, 1073727105, 1073715658,
    1073700939, 1073682950, 1073661690, 1073637160, 1073609359
};

/* Canonical Atari ST VDI <-> Hardware palette index tables */
static const uint8_t k_vdi_to_dev_2[4]  = { 0u, 3u, 1u, 2u };
static const uint8_t k_dev_to_vdi_2[4]  = { 0u, 2u, 3u, 1u };
static const uint8_t k_vdi_to_dev_4[16] = {
    0u, 15u, 1u, 2u, 4u, 6u, 3u, 5u, 7u, 8u, 9u, 10u, 12u, 14u, 11u, 13u
};
static const uint8_t k_dev_to_vdi_4[16] = {
    0u, 2u, 3u, 6u, 4u, 7u, 5u, 8u, 9u, 10u, 11u, 14u, 12u, 15u, 13u, 1u
};

/* ABI & Constitutional Probes */
uint32_t dri_math_books_abi_version(void) {
    return DRI_MATH_BOOKS_ABI_VERSION;
}

uint32_t dri_math_books_constitutional_mask(void) {
    return DRI_MATH_BOOKS_CONSTITUTIONAL_MASK;
}

/* =========================================================================
 * Group A: GEM/3.1 & GSX Coordinates / Fixed-Point
 * ========================================================================= */

int32_t dri_math_x_mul_div(int32_t m1, int32_t m2, int32_t d1) {
    if (d1 == 0) {
        return 0;
    }
    return clamp_i64_to_i32(sym_mul_div_i64((int64_t)m1, (int64_t)m2, (int64_t)d1));
}

void dri_math_ndc_to_rc(
    int16_t x_ndc, int16_t y_ndc,
    int16_t max_x, int16_t max_y,
    int16_t *ox, int16_t *oy
) {
    int32_t rx = dri_math_x_mul_div((int32_t)x_ndc, (int32_t)max_x, 32767);
    int32_t ry = (int32_t)max_y - dri_math_x_mul_div((int32_t)y_ndc, (int32_t)max_y, 32767);
    if (ox) *ox = clamp_i32_to_i16(rx);
    if (oy) *oy = clamp_i32_to_i16(ry);
}

void dri_math_rc_to_ndc_debiased(
    int16_t x_rc, int16_t y_rc,
    int16_t max_x, int16_t max_y,
    int16_t *ox, int16_t *oy
) {
    int32_t nx = 0;
    int32_t ny = 0;
    if (max_x > 0) {
        int64_t mx = (int64_t)max_x;
        int64_t vx = (int64_t)x_rc * 32767LL;
        nx = (int32_t)((vx >= 0LL ? (vx + mx / 2LL) : (vx - mx / 2LL)) / mx);
    }
    if (max_y > 0) {
        int64_t my = (int64_t)max_y;
        int64_t y_inv = (int64_t)max_y - (int64_t)y_rc;
        int64_t vy = y_inv * 32767LL;
        ny = (int32_t)((vy >= 0LL ? (vy + my / 2LL) : (vy - my / 2LL)) / my);
    }
    if (ox) *ox = clamp_i32_to_i16(nx);
    if (oy) *oy = clamp_i32_to_i16(ny);
}

int32_t dri_math_aspect_ry(int32_t rx, int32_t pixel_w_um, int32_t pixel_h_um) {
    return dri_math_x_mul_div(rx, pixel_w_um, pixel_h_um);
}

int32_t dri_math_submicron_dpi(int32_t um_val, int32_t unit_k) {
    static const int32_t k_pow10[4] = { 1, 10, 100, 1000 };
    if (um_val <= 0 || unit_k < 0 || unit_k > 3) {
        return 0;
    }
    return dri_math_x_mul_div(25400, k_pow10[unit_k], um_val);
}

int32_t dri_math_fix31_round_px(int32_t fix31) {
    int64_t sum = (int64_t)fix31 + 32768LL;
    return (int32_t)floor_div_i64(sum, 65536LL);
}

int32_t dri_math_fsm_q14_round(int32_t v, int32_t rem) {
    int64_t q14 = (int64_t)v * 16384LL + (int64_t)rem;
    return clamp_i64_to_i32(floor_div_i64(q14 + 8192LL, 16384LL));
}

/* =========================================================================
 * Group B: FSM-GDOS Conic-to-Cubic, Bezier & Typography
 * ========================================================================= */

int32_t dri_math_conic_to_cubic_q16(
    int32_t p0x, int32_t p0y,
    int32_t tx,  int32_t ty,
    int32_t p2x, int32_t p2y,
    uint32_t sharp_q14,
    int32_t *c1x, int32_t *c1y,
    int32_t *c2x, int32_t *c2y
) {
    uint64_t s_q14;
    int64_t f_num, f_den;
    int64_t dx0, dy0, dx2, dy2;
    if (sharp_q14 == 0u) {
        return 0;
    }
    /* s in Q14 = round(sqrt(sharp_q14 * 16384)) */
    s_q14 = isqrt64_round(((uint64_t)sharp_q14) << 14);
    f_num = 4LL * (int64_t)s_q14;
    f_den = 3LL * ((int64_t)s_q14 + 16384LL);

    dx0 = (int64_t)tx - (int64_t)p0x;
    dy0 = (int64_t)ty - (int64_t)p0y;
    dx2 = (int64_t)tx - (int64_t)p2x;
    dy2 = (int64_t)ty - (int64_t)p2y;

    if (c1x) *c1x = clamp_i64_to_i32((int64_t)p0x + sym_mul_div_i64(dx0, f_num, f_den));
    if (c1y) *c1y = clamp_i64_to_i32((int64_t)p0y + sym_mul_div_i64(dy0, f_num, f_den));
    if (c2x) *c2x = clamp_i64_to_i32((int64_t)p2x + sym_mul_div_i64(dx2, f_num, f_den));
    if (c2y) *c2y = clamp_i64_to_i32((int64_t)p2y + sym_mul_div_i64(dy2, f_num, f_den));
    return 1;
}

int32_t dri_math_vst_skew_dx(int32_t dy, int16_t skew_10) {
    int32_t s10 = (int32_t)skew_10;
    int32_t abs_s, deg, tenth;
    int64_t sa, ca, sb, cb, sv, cv, signed_dy;
    if (s10 > 890) s10 = 890;
    if (s10 < -890) s10 = -890;
    if (s10 == 0 || dy == 0) {
        return 0;
    }
    abs_s = (s10 < 0) ? -s10 : s10;
    deg   = abs_s / 10;
    tenth = abs_s % 10;

    sa = (int64_t)k_sin_deg_q30[deg];
    ca = (int64_t)k_sin_deg_q30[90 - deg];
    sb = (int64_t)k_sin_tenth_q30[tenth];
    cb = (int64_t)k_cos_tenth_q30[tenth];

    /* Exact angle addition in Q30 */
    sv = (sa * cb + ca * sb + (1LL << 29)) >> 30;
    cv = (ca * cb - sa * sb + (1LL << 29)) >> 30;
    if (cv <= 0LL) {
        return 0;
    }
    /* -dy * tan(skew_10): positive skew_10 leans left (negative dx for dy > 0) */
    signed_dy = (s10 > 0) ? -(int64_t)dy : (int64_t)dy;
    return clamp_i64_to_i32(sym_mul_div_i64(signed_dy, sv, cv));
}

int32_t dri_math_v_bez_qual_parse(const int16_t *intin, int32_t n_intin) {
    int32_t prcnt;
    if (!intin || n_intin < 2 || intin[0] != 32) {
        return -1;
    }
    if (n_intin >= 3 && intin[1] == 1) {
        prcnt = (int32_t)intin[2];
    } else if (n_intin == 2) {
        prcnt = (int32_t)intin[1];
    } else {
        return -1;
    }
    if (prcnt < 0) prcnt = 0;
    if (prcnt > 100) prcnt = 100;
    return prcnt;
}

int32_t dri_math_v_justified_distribute(
    int32_t diff_px, int32_t n_gaps, int32_t *out_deltas, int32_t cap
) {
    int32_t base, rem, abs_rem, step, i;
    if (n_gaps <= 0) {
        return 0;
    }
    if (!out_deltas || cap < n_gaps) {
        return -1;
    }
    base = diff_px / n_gaps;
    rem  = diff_px % n_gaps;
    abs_rem = (rem < 0) ? -rem : rem;
    step    = (rem < 0) ? -1 : 1;
    for (i = 0; i < n_gaps; ++i) {
        out_deltas[i] = base + ((i < abs_rem) ? step : 0);
    }
    return n_gaps;
}

/* =========================================================================
 * Group C: Atari ST / STE / TT / Falcon Palette & VDI<->HW Index Codecs
 * ========================================================================= */

uint8_t dri_math_st_vdi_to_hw3(uint16_t vdi_1000) {
    uint32_t c = ((uint32_t)vdi_1000 + 72u) / 143u;
    return (uint8_t)(c > 7u ? 7u : c);
}

uint16_t dri_math_st_hw3_to_vdi(uint8_t c3) {
    uint32_t c = (c3 > 7u) ? 7u : (uint32_t)c3;
    return (uint16_t)((c * 1000u) / 7u);
}

uint16_t dri_math_st_hw3_to_vdi_p178(uint8_t c3) {
    uint32_t c = (c3 > 7u) ? 7u : (uint32_t)c3;
    return (uint16_t)(125u * c + 62u);
}

uint8_t dri_math_st_hw3_to_u8(uint8_t c3) {
    uint32_t c = (c3 > 7u) ? 7u : (uint32_t)c3;
    return (uint8_t)((c * 255u + 3u) / 7u);
}

uint8_t dri_math_ste_encode_nibble(uint8_t v4) {
    uint8_t x = (uint8_t)(v4 & 0x0Fu);
    return (uint8_t)(((x & 1u) << 3) | ((x >> 1) & 7u));
}

uint8_t dri_math_ste_decode_nibble(uint8_t nib) {
    uint8_t x = (uint8_t)(nib & 0x0Fu);
    return (uint8_t)(((x & 7u) << 1) | ((x >> 3) & 1u));
}

uint16_t dri_math_ste_pack_rgb12(uint8_t r4, uint8_t g4, uint8_t b4) {
    return (uint16_t)(
        ((uint16_t)dri_math_ste_encode_nibble(r4) << 8) |
        ((uint16_t)dri_math_ste_encode_nibble(g4) << 4) |
        (uint16_t)dri_math_ste_encode_nibble(b4)
    );
}

void dri_math_ste_unpack_rgb12(uint16_t reg12, uint8_t *r4, uint8_t *g4, uint8_t *b4) {
    if (r4) *r4 = dri_math_ste_decode_nibble((uint8_t)((reg12 >> 8) & 0x0Fu));
    if (g4) *g4 = dri_math_ste_decode_nibble((uint8_t)((reg12 >> 4) & 0x0Fu));
    if (b4) *b4 = dri_math_ste_decode_nibble((uint8_t)(reg12 & 0x0Fu));
}

uint16_t dri_math_falcon_rgb565_pack(uint8_t r8, uint8_t g8, uint8_t b8, uint8_t ovl) {
    uint16_t r5 = (uint16_t)(((uint16_t)(r8 >> 3) & 0x1Fu) << 11);
    uint16_t g5 = (uint16_t)(((uint16_t)(g8 >> 3) & 0x1Fu) << 6);
    uint16_t o1 = (uint16_t)((ovl ? 1u : 0u) << 5);
    uint16_t b5 = (uint16_t)((b8 >> 3) & 0x1Fu);
    return (uint16_t)(r5 | g5 | o1 | b5);
}

void dri_math_falcon_rgb565_unpack(
    uint16_t px, uint8_t *r8, uint8_t *g8, uint8_t *b8, uint8_t *ovl
) {
    uint8_t r5 = (uint8_t)((px >> 11) & 0x1Fu);
    uint8_t g5 = (uint8_t)((px >> 6) & 0x1Fu);
    uint8_t b5 = (uint8_t)(px & 0x1Fu);
    if (r8)  *r8  = (uint8_t)((r5 << 3) | (r5 >> 2));
    if (g8)  *g8  = (uint8_t)((g5 << 3) | (g5 >> 2));
    if (b8)  *b8  = (uint8_t)((b5 << 3) | (b5 >> 2));
    if (ovl) *ovl = (uint8_t)((px >> 5) & 1u);
}

uint16_t dri_math_falcon_vsetmask_apply(
    uint16_t pixel, uint16_t andmask, uint16_t ormask, uint8_t overlay_force
) {
    uint16_t res = (uint16_t)((pixel & andmask) | ormask);
    if (overlay_force == 1u) {
        res = (uint16_t)(res | 0x0020u);
    } else if (overlay_force == 2u) {
        res = (uint16_t)(res & (uint16_t)(~0x0020u));
    }
    return res;
}

uint8_t dri_math_vdi_to_hw_index(uint8_t vdi_idx, uint8_t planes) {
    if (planes == 1u) {
        return (uint8_t)(vdi_idx & 1u);
    }
    if (planes == 2u) {
        return k_vdi_to_dev_2[vdi_idx & 3u];
    }
    if (planes == 4u) {
        return k_vdi_to_dev_4[vdi_idx & 15u];
    }
    if (planes == 8u) {
        if (vdi_idx == 0u)   return 0u;
        if (vdi_idx == 1u)   return 255u;
        if (vdi_idx == 255u) return 15u;
        if (vdi_idx < 16u)   return k_vdi_to_dev_4[vdi_idx];
        return vdi_idx;
    }
    return vdi_idx;
}

uint8_t dri_math_hw_to_vdi_index(uint8_t hw_idx, uint8_t planes) {
    if (planes == 1u) {
        return (uint8_t)(hw_idx & 1u);
    }
    if (planes == 2u) {
        return k_dev_to_vdi_2[hw_idx & 3u];
    }
    if (planes == 4u) {
        return k_dev_to_vdi_4[hw_idx & 15u];
    }
    if (planes == 8u) {
        if (hw_idx == 0u)   return 0u;
        if (hw_idx == 255u) return 1u;
        if (hw_idx == 15u)  return 255u;
        if (hw_idx < 16u)   return k_dev_to_vdi_4[hw_idx];
        return hw_idx;
    }
    return hw_idx;
}

int32_t dri_math_mono_2x2_downsample_row(
    const uint16_t *row0,
    const uint16_t *row1,
    uint32_t out_words,
    uint16_t *out_plane0,
    uint16_t *out_plane1,
    uint16_t *out_plane2
) {
    uint32_t w;
    if (!row0 || !row1 || !out_plane0 || !out_plane1 || !out_plane2) {
        return -1;
    }
    for (w = 0u; w < out_words; ++w) {
        uint16_t p0 = 0u, p1 = 0u, p2 = 0u;
        uint32_t px;
        for (px = 0u; px < 16u; ++px) {
            uint32_t sw = (w << 1) + (px >> 3);
            uint32_t sh = 14u - ((px & 7u) << 1);
            uint16_t a0 = (uint16_t)((row0[sw] >> sh) & 3u);
            uint16_t a1 = (uint16_t)((row1[sw] >> sh) & 3u);
            uint8_t cnt = (uint8_t)((a0 & 1u) + ((a0 >> 1) & 1u) +
                                    (a1 & 1u) + ((a1 >> 1) & 1u));
            uint16_t bit = (uint16_t)(1u << (15u - px));
            if (cnt & 1u) p0 = (uint16_t)(p0 | bit);
            if (cnt & 2u) p1 = (uint16_t)(p1 | bit);
            if (cnt & 4u) p2 = (uint16_t)(p2 | bit);
        }
        out_plane0[w] = p0;
        out_plane1[w] = p1;
        out_plane2[w] = p2;
    }
    return (int32_t)(out_words * 16u);
}

int32_t dri_math_ste_hscroll_linewid(
    uint16_t virt_w_words,
    uint16_t vis_w_words,
    uint8_t planes,
    uint16_t x_px,
    uint8_t *out_hscroll,
    uint16_t *out_linewid
) {
    uint8_t hscroll = (uint8_t)(x_px & 0x0Fu);
    uint32_t extra_cols = (virt_w_words > vis_w_words)
        ? (uint32_t)(virt_w_words - vis_w_words) : 0u;
    uint32_t lw = extra_cols * (uint32_t)planes;
    if (hscroll != 0u) {
        lw = (lw >= (uint32_t)planes) ? (lw - (uint32_t)planes) : 0u;
    }
    if (out_hscroll) *out_hscroll = hscroll;
    if (out_linewid) *out_linewid = (uint16_t)lw;
    return (int32_t)(((uint32_t)(x_px >> 4)) * (uint32_t)planes * 2u);
}

/* =========================================================================
 * Group D: Atari ST BLiTTER Reference Engine (Wing-3 Fixed) & Line-A
 * ========================================================================= */

static uint16_t blt_eval_op16(uint8_t op, uint16_t s, uint16_t d) {
    switch (op & 0x0Fu) {
        case 0x0u: return 0x0000u;
        case 0x1u: return (uint16_t)(s & d);
        case 0x2u: return (uint16_t)(s & (uint16_t)(~d));
        case 0x3u: return s;
        case 0x4u: return (uint16_t)((uint16_t)(~s) & d);
        case 0x5u: return d;
        case 0x6u: return (uint16_t)(s ^ d);
        case 0x7u: return (uint16_t)(s | d);
        case 0x8u: return (uint16_t)((uint16_t)(~s) & (uint16_t)(~d));
        case 0x9u: return (uint16_t)((uint16_t)(~s) ^ d);
        case 0xAu: return (uint16_t)(~d);
        case 0xBu: return (uint16_t)(s | (uint16_t)(~d));
        case 0xCu: return (uint16_t)(~s);
        case 0xDu: return (uint16_t)((uint16_t)(~s) | d);
        case 0xEu: return (uint16_t)((uint16_t)(~s) | (uint16_t)(~d));
        case 0xFu: return 0xFFFFu;
        default:   return s;
    }
}

uint8_t dri_math_blitter_skew_flags(
    uint8_t src_x_mod16,
    uint8_t dst_x_mod16,
    uint16_t src_span_words,
    uint16_t dst_span_words,
    uint8_t reverse_scan
) {
    uint8_t sb = (uint8_t)(src_x_mod16 & 0x0Fu);
    uint8_t db = (uint8_t)(dst_x_mod16 & 0x0Fu);
    uint8_t fxsr = 0u;
    uint8_t nfsr = 0u;

    if (!reverse_scan) {
        /* Forward: FXSR=(sb>db), NFSR=(src_span < dst_span + FXSR)
         * Fixes Bug 1: 1-word fwd with sb>db & src_span==dst_span==1 sets FXSR|NFSR */
        fxsr = (sb > db) ? 1u : 0u;
        nfsr = ((uint32_t)src_span_words < (uint32_t)dst_span_words + (uint32_t)fxsr) ? 1u : 0u;
    } else {
        /* Reverse: NFSR=(sb<=db), FXSR=(src_span > dst_span - NFSR)
         * Fixes Bugs 2 & 3: 1-word & multi-word rev with sb<=db & src_span==dst_span sets FXSR|NFSR */
        nfsr = (sb <= db) ? 1u : 0u;
        fxsr = ((uint32_t)src_span_words > (uint32_t)dst_span_words - (uint32_t)nfsr) ? 1u : 0u;
    }
    return (uint8_t)((fxsr ? DRI_MATH_BLIT_FXSR : 0u) | (nfsr ? DRI_MATH_BLIT_NFSR : 0u));
}

int32_t dri_math_blitter_span_1bpp(
    const uint16_t *src_words,
    uint32_t src_len_words,
    uint16_t *dst_words,
    uint32_t dst_len_words,
    uint16_t sx,
    uint16_t dx,
    uint16_t width_px,
    uint8_t hop,
    uint8_t op,
    uint16_t halftone_word,
    uint8_t reverse_scan
) {
    uint32_t s0, s1, d0, d1, src_span, dst_span, step;
    uint16_t lf, rt, em1, em2, em3;
    uint8_t need_src, skew_amt, flags, do_fxsr, do_nfsr;
    uint16_t latch_hi = 0u, latch_lo = 0u;
    int32_t s_idx, d_idx, s_step, d_step;

    if (width_px == 0u) {
        return 0;
    }
    if (!dst_words) {
        return -1;
    }
    need_src = ((hop & 3u) >= 2u) ? 1u : 0u;
    if (need_src && !src_words) {
        return -1;
    }

    s0 = (uint32_t)sx >> 4;
    s1 = ((uint32_t)sx + (uint32_t)width_px - 1u) >> 4;
    d0 = (uint32_t)dx >> 4;
    d1 = ((uint32_t)dx + (uint32_t)width_px - 1u) >> 4;
    src_span = s1 - s0 + 1u;
    dst_span = d1 - d0 + 1u;

    if (d1 >= dst_len_words) {
        return -1;
    }
    if (need_src && s1 >= src_len_words) {
        return -1;
    }

    lf = (uint16_t)(0xFFFFu >> (dx & 15u));
    rt = (uint16_t)(~(uint16_t)(0x7FFFu >> (((uint32_t)dx + (uint32_t)width_px - 1u) & 15u)));
    if (dst_span == 1u) {
        em1 = (uint16_t)(lf & rt);
        em2 = 0xFFFFu;
        em3 = 0xFFFFu;
    } else if (!reverse_scan) {
        em1 = lf;
        em2 = 0xFFFFu;
        em3 = rt;
    } else {
        em1 = rt;
        em2 = 0xFFFFu;
        em3 = lf;
    }

    skew_amt = (uint8_t)(((uint32_t)(dx & 15u) - (uint32_t)(sx & 15u)) & 15u);
    flags = dri_math_blitter_skew_flags(
        (uint8_t)(sx & 15u), (uint8_t)(dx & 15u),
        (uint16_t)src_span, (uint16_t)dst_span, reverse_scan
    );
    do_fxsr = (flags & DRI_MATH_BLIT_FXSR) ? 1u : 0u;
    do_nfsr = (flags & DRI_MATH_BLIT_NFSR) ? 1u : 0u;

    s_idx  = reverse_scan ? (int32_t)s1 : (int32_t)s0;
    d_idx  = reverse_scan ? (int32_t)d1 : (int32_t)d0;
    s_step = reverse_scan ? -1 : 1;
    d_step = reverse_scan ? -1 : 1;

    for (step = 0u; step < dst_span; ++step) {
        uint8_t is_first = (step == 0u) ? 1u : 0u;
        uint8_t is_last  = (step + 1u == dst_span) ? 1u : 0u;
        uint32_t combined;
        uint16_t shifted, hop_out, mask, dst_old, op_out;

        if (is_first && need_src && do_fxsr) {
            uint16_t w = src_words[s_idx];
            s_idx += s_step;
            if (!reverse_scan) {
                latch_hi = latch_lo;
                latch_lo = w;
            } else {
                latch_lo = latch_hi;
                latch_hi = w;
            }
        }
        if (need_src) {
            if (is_last && do_nfsr) {
                if (!reverse_scan) {
                    latch_hi = latch_lo;
                } else {
                    latch_lo = latch_hi;
                }
            } else {
                uint16_t w = src_words[s_idx];
                s_idx += s_step;
                if (!reverse_scan) {
                    latch_hi = latch_lo;
                    latch_lo = w;
                } else {
                    latch_lo = latch_hi;
                    latch_hi = w;
                }
            }
        }

        combined = ((uint32_t)latch_hi << 16) | (uint32_t)latch_lo;
        shifted  = (uint16_t)((combined >> skew_amt) & 0xFFFFu);

        switch (hop & 3u) {
            case 0u: hop_out = 0xFFFFu; break;
            case 1u: hop_out = halftone_word; break;
            case 2u: hop_out = shifted; break;
            case 3u: hop_out = (uint16_t)(shifted & halftone_word); break;
            default: hop_out = shifted; break;
        }

        if (dst_span == 1u || is_first) {
            mask = em1;
        } else if (is_last) {
            mask = em3;
        } else {
            mask = em2;
        }

        dst_old = dst_words[d_idx];
        op_out  = blt_eval_op16(op, hop_out, dst_old);
        dst_words[d_idx] = (uint16_t)((op_out & mask) | (dst_old & (uint16_t)(~mask)));
        d_idx += d_step;
    }

    return (int32_t)dst_span;
}

uint16_t dri_math_linea_ddainc(uint16_t src_h, uint16_t dst_h, uint8_t *out_scale_up) {
    if (src_h == 0u) {
        if (out_scale_up) *out_scale_up = 0u;
        return 0u;
    }
    if (dst_h < src_h) {
        if (out_scale_up) *out_scale_up = 0u;
        return (uint16_t)(((uint32_t)dst_h << 16) / (uint32_t)src_h);
    }
    if (out_scale_up) *out_scale_up = 1u;
    if (dst_h == src_h) {
        return 0u;
    }
    if ((uint32_t)dst_h >= 2u * (uint32_t)src_h) {
        return 0xFFFFu;
    }
    return (uint16_t)((((uint32_t)dst_h - (uint32_t)src_h) << 16) / (uint32_t)src_h);
}

uint32_t dri_math_linea_sprite_save_bytes(uint8_t planes) {
    return 10u + 64u * (uint32_t)planes;
}

/* =========================================================================
 * Group E: Atari Hardware Clocks, GEMDOS FAT12/Boot/DOS Date-Time & 68000
 * ========================================================================= */

uint32_t dri_math_mfp_timer_hz_x100(uint16_t prescaler, uint8_t data_reg) {
    uint32_t d_eff;
    uint32_t denom;
    if (prescaler == 0u) {
        return 0u;
    }
    d_eff = (data_reg == 0u) ? 256u : (uint32_t)data_reg;
    denom = (uint32_t)prescaler * d_eff;
    return 245760000u / denom;
}

uint32_t dri_math_ym2149_tone_hz_x100(uint16_t tp) {
    if (tp == 0u) {
        return 0u;
    }
    return 12500000u / (uint32_t)tp;
}

uint32_t dri_math_ym2149_env_hz_x100(uint16_t ep) {
    if (ep == 0u) {
        return 0u;
    }
    return 781250u / (uint32_t)ep;
}

uint32_t dri_math_ste_dma_rate_hz(uint8_t rate_idx) {
    static const uint32_t k_rates[4] = { 6258u, 12517u, 25033u, 50066u };
    return k_rates[rate_idx & 3u];
}

uint16_t dri_math_lmc1992_word(uint8_t cmd3, uint8_t data6) {
    return (uint16_t)(0x0400u | (((uint16_t)(cmd3 & 7u)) << 6) | (uint16_t)(data6 & 0x3Fu));
}

uint32_t dri_math_falcon_devconnect_hz(uint8_t prescale) {
    uint32_t base = 25175000u / 256u; /* 98339 Hz */
    uint32_t div  = (uint32_t)prescale + 1u;
    return (base + (div / 2u)) / div;
}

int32_t dri_math_fat12_next_cluster(const uint8_t *fat, uint32_t fat_bytes, uint16_t cl) {
    uint32_t off = ((uint32_t)cl * 3u) >> 1;
    uint16_t raw;
    if (!fat || (off + 1u) >= fat_bytes) {
        return -1;
    }
    raw = (uint16_t)((uint16_t)fat[off] | ((uint16_t)fat[off + 1u] << 8));
    if ((cl & 1u) == 0u) {
        return (int32_t)(raw & 0x0FFFu);
    }
    return (int32_t)((raw >> 4) & 0x0FFFu);
}

uint16_t dri_math_boot_checksum_calc(const uint8_t sector[512]) {
    uint32_t sum = 0u;
    uint32_t i;
    if (!sector) {
        return 0u;
    }
    for (i = 0u; i < 512u; i += 2u) {
        uint16_t w = (uint16_t)(((uint16_t)sector[i] << 8) | (uint16_t)sector[i + 1u]);
        sum = (sum + (uint32_t)w) & 0xFFFFu;
    }
    return (uint16_t)sum;
}

uint16_t dri_math_boot_checksum_fix(uint8_t sector[512]) {
    uint32_t sum = 0u;
    uint32_t i;
    uint16_t fix;
    if (!sector) {
        return 0u;
    }
    for (i = 0u; i < 510u; i += 2u) {
        uint16_t w = (uint16_t)(((uint16_t)sector[i] << 8) | (uint16_t)sector[i + 1u]);
        sum = (sum + (uint32_t)w) & 0xFFFFu;
    }
    fix = (uint16_t)((0x1234u - sum) & 0xFFFFu);
    sector[510] = (uint8_t)((fix >> 8) & 0xFFu);
    sector[511] = (uint8_t)(fix & 0xFFu);
    return fix;
}

uint32_t dri_math_dos_datetime_pack(
    uint16_t year, uint8_t month, uint8_t day,
    uint8_t hour, uint8_t minute, uint8_t second,
    uint16_t *out_date, uint16_t *out_time
) {
    uint16_t y = (year < 1980u) ? 0u : ((year > 2107u) ? 127u : (uint16_t)(year - 1980u));
    uint16_t m = (month < 1u) ? 1u : ((month > 12u) ? 12u : (uint16_t)month);
    uint16_t d = (day < 1u) ? 1u : ((day > 31u) ? 31u : (uint16_t)day);
    uint16_t h = (hour > 23u) ? 23u : (uint16_t)hour;
    uint16_t mi = (minute > 59u) ? 59u : (uint16_t)minute;
    uint16_t s2 = (second > 59u) ? 29u : (uint16_t)(second >> 1);
    uint16_t dos_date = (uint16_t)((y << 9) | (m << 5) | d);
    uint16_t dos_time = (uint16_t)((h << 11) | (mi << 5) | s2);
    if (out_date) *out_date = dos_date;
    if (out_time) *out_time = dos_time;
    return ((uint32_t)dos_date << 16) | (uint32_t)dos_time;
}

void dri_math_dos_datetime_unpack(
    uint16_t dos_date, uint16_t dos_time,
    uint16_t *year, uint8_t *month, uint8_t *day,
    uint8_t *hour, uint8_t *minute, uint8_t *second
) {
    if (year)   *year   = (uint16_t)(1980u + ((dos_date >> 9) & 0x7Fu));
    if (month)  *month  = (uint8_t)((dos_date >> 5) & 0x0Fu);
    if (day)    *day    = (uint8_t)(dos_date & 0x1Fu);
    if (hour)   *hour   = (uint8_t)((dos_time >> 11) & 0x1Fu);
    if (minute) *minute = (uint8_t)((dos_time >> 5) & 0x3Fu);
    if (second) *second = (uint8_t)((dos_time & 0x1Fu) << 1);
}

int32_t dri_math_m68k_divu_32_16(uint32_t n, uint16_t d, uint32_t *q, uint16_t *r) {
    uint16_t n_hi, n_lo, q_hi, r_hi, q_lo, r_lo;
    uint32_t mid;
    if (d == 0u) {
        return 0;
    }
    n_hi = (uint16_t)(n >> 16);
    n_lo = (uint16_t)(n & 0xFFFFu);
    /* First 16-bit DIVU */
    q_hi = (uint16_t)((uint32_t)n_hi / (uint32_t)d);
    r_hi = (uint16_t)((uint32_t)n_hi % (uint32_t)d);
    /* Second 16-bit DIVU (r_hi < d guarantees quotient fits in uint16_t) */
    mid  = ((uint32_t)r_hi << 16) | (uint32_t)n_lo;
    q_lo = (uint16_t)(mid / (uint32_t)d);
    r_lo = (uint16_t)(mid % (uint32_t)d);
    if (q) *q = ((uint32_t)q_hi << 16) | (uint32_t)q_lo;
    if (r) *r = r_lo;
    return 1;
}

uint32_t dri_math_m68k_mulu_32x32_mod32(uint32_t a, uint32_t b) {
    uint32_t a_lo = a & 0xFFFFu;
    uint32_t a_hi = a >> 16;
    uint32_t b_lo = b & 0xFFFFu;
    uint32_t b_hi = b >> 16;
    uint32_t p0 = a_lo * b_lo;
    uint32_t p1 = a_hi * b_lo;
    uint32_t p2 = a_lo * b_hi;
    return (uint32_t)(p0 + ((p1 + p2) << 16));
}

/* =========================================================================
 * Group F: AES 4.0 / Tim Oren / Balma & Fitler Exact Helpers
 * ========================================================================= */

void dri_math_wind_calc(
    uint16_t kind, uint8_t req_work,
    int16_t x, int16_t y, int16_t w, int16_t h,
    int16_t *ox, int16_t *oy, int16_t *ow, int16_t *oh
) {
    int32_t has_top = (kind & (DRI_MATH_WK_NAME | DRI_MATH_WK_CLOSER |
                               DRI_MATH_WK_FULLER | DRI_MATH_WK_MOVER |
                               DRI_MATH_WK_HOTCLOSE | DRI_MATH_WK_SMALLER)) != 0u;
    int32_t has_info = (kind & DRI_MATH_WK_INFO) != 0u;
    int32_t has_right = (kind & (DRI_MATH_WK_VSLIDE | DRI_MATH_WK_UPARROW |
                                 DRI_MATH_WK_DNARROW | DRI_MATH_WK_SIZER)) != 0u;
    int32_t has_bottom = (kind & (DRI_MATH_WK_HSLIDE | DRI_MATH_WK_LFARROW |
                                  DRI_MATH_WK_RTARROW | DRI_MATH_WK_SIZER)) != 0u;
    int32_t left_w  = 1;
    int32_t top_h   = (has_top ? 19 : 1) + (has_info ? 17 : 0);
    int32_t right_w = has_right ? 19 : 1;
    int32_t bot_h   = has_bottom ? 19 : 1;
    int32_t rx, ry, rw, rh;

    if (req_work != 0u) {
        /* WC_WORK: outer border -> inner work area */
        rx = (int32_t)x + left_w;
        ry = (int32_t)y + top_h;
        rw = (int32_t)w - (left_w + right_w);
        rh = (int32_t)h - (top_h + bot_h);
        if (rw < 0) rw = 0;
        if (rh < 0) rh = 0;
    } else {
        /* WC_BORDER: inner work area -> outer border */
        rx = (int32_t)x - left_w;
        ry = (int32_t)y - top_h;
        rw = (int32_t)w + (left_w + right_w);
        rh = (int32_t)h + (top_h + bot_h);
    }
    if (ox) *ox = clamp_i32_to_i16(rx);
    if (oy) *oy = clamp_i32_to_i16(ry);
    if (ow) *ow = clamp_i32_to_i16(rw);
    if (oh) *oh = clamp_i32_to_i16(rh);
}

int32_t dri_math_slider_size(int32_t visible, int32_t total) {
    int32_t sz;
    if (visible < 0) {
        return -1;
    }
    if (total <= 0 || visible >= total) {
        return 1000;
    }
    if (visible == 0) {
        return 1;
    }
    sz = dri_math_x_mul_div(visible, 1000, total);
    if (sz < 1) sz = 1;
    if (sz > 1000) sz = 1000;
    return sz;
}

int32_t dri_math_slider_pos(int32_t offset, int32_t visible, int32_t total) {
    int32_t max_off, pos;
    if (visible < 0) visible = 0;
    max_off = total - visible;
    if (max_off <= 0 || offset <= 0) {
        return 0;
    }
    if (offset >= max_off) {
        return 1000;
    }
    pos = dri_math_x_mul_div(offset, 1000, max_off);
    if (pos < 0) pos = 0;
    if (pos > 1000) pos = 1000;
    return pos;
}

int32_t dri_math_slider_offset(int32_t pos_1000, int32_t visible, int32_t total) {
    int32_t max_off;
    if (visible < 0) visible = 0;
    max_off = total - visible;
    if (max_off <= 0 || pos_1000 <= 0) {
        return 0;
    }
    if (pos_1000 >= 1000) {
        return max_off;
    }
    return dri_math_x_mul_div(pos_1000, max_off, 1000);
}

int16_t dri_math_rsrc_obfix_coord(uint16_t raw, int16_t cell_px, int16_t screen_w, uint8_t is_width) {
    int32_t cells = (int32_t)(raw & 0x00FFu);
    int32_t fine  = (int32_t)(int8_t)((raw >> 8) & 0x00FFu);
    int32_t px;
    if (is_width != 0u && cells == 80 && screen_w > 0) {
        px = (int32_t)screen_w + fine;
    } else {
        px = cells * (int32_t)cell_px + fine;
    }
    return clamp_i32_to_i16(px);
}

void dri_math_form_center_margin(
    uint16_t ob_state, int16_t *dx, int16_t *dy, int16_t *dw, int16_t *dh
) {
    int16_t mx = 0, my = 0, mw = 0, mh = 0;
    if (ob_state & DRI_MATH_OS_OUTLINED) {
        mx = (int16_t)(mx - 3);
        my = (int16_t)(my - 3);
        mw = (int16_t)(mw + 6);
        mh = (int16_t)(mh + 6);
    }
    if (ob_state & DRI_MATH_OS_SHADOWED) {
        mw = (int16_t)(mw + 2);
        mh = (int16_t)(mh + 2);
    }
    if (dx) *dx = mx;
    if (dy) *dy = my;
    if (dw) *dw = mw;
    if (dh) *dh = mh;
}

int32_t dri_math_button_border_px(uint16_t ob_flags) {
    int32_t px = 1;
    if (ob_flags & DRI_MATH_OF_EXIT)    px += 1;
    if (ob_flags & DRI_MATH_OF_DEFAULT) px += 1;
    return px;
}

int32_t dri_math_form_error(int32_t tos_err) {
    int64_t code = -((int64_t)tos_err + 31LL);
    if (code <= 0LL) {
        return 0;
    }
    return clamp_i64_to_i32(code);
}

int32_t dri_math_iconify_slot(
    int32_t slot, int16_t dx, int16_t dy, int16_t dw, int16_t dh,
    int16_t *ox, int16_t *oy
) {
    int32_t cols, rows, col, row, x, y;
    if (slot < 0 || dw < DRI_MATH_ICON_W || dh < DRI_MATH_ICON_H) {
        return 0;
    }
    cols = (int32_t)dw / DRI_MATH_ICON_W;
    rows = (int32_t)dh / DRI_MATH_ICON_H;
    if (cols <= 0 || rows <= 0 || slot >= cols * rows) {
        return 0;
    }
    col = slot % cols;
    row = slot / cols;
    x = (int32_t)dx + col * DRI_MATH_ICON_W;
    y = ((int32_t)dy + (int32_t)dh) - (row + 1) * DRI_MATH_ICON_H;
    if (ox) *ox = clamp_i32_to_i16(x);
    if (oy) *oy = clamp_i32_to_i16(y);
    return 1;
}


/* =========================================================================
 * Group G: Digital Research Artline 2.0 Math & Appendix A Charset LUTs
 * ========================================================================= */
static const uint32_t k_artline_charset_lut[3][224] = {
    { /* 0: International (32..255; 186 populated) */
        0x0020u, 0x0021u, 0x0022u, 0x0023u, 0x0024u, 0x0025u, 0x0026u, 0x0027u,
        0x0028u, 0x0029u, 0x002Au, 0x002Bu, 0x002Cu, 0x002Du, 0x002Eu, 0x002Fu,
        0x0030u, 0x0031u, 0x0032u, 0x0033u, 0x0034u, 0x0035u, 0x0036u, 0x0037u,
        0x0038u, 0x0039u, 0x003Au, 0x003Bu, 0x003Cu, 0x003Du, 0x003Eu, 0x003Fu,
        0x0040u, 0x0041u, 0x0042u, 0x0043u, 0x0044u, 0x0045u, 0x0046u, 0x0047u,
        0x0048u, 0x0049u, 0x004Au, 0x004Bu, 0x004Cu, 0x004Du, 0x004Eu, 0x004Fu,
        0x0050u, 0x0051u, 0x0052u, 0x0053u, 0x0054u, 0x0055u, 0x0056u, 0x0057u,
        0x0058u, 0x0059u, 0x005Au, 0x005Bu, 0x005Cu, 0x005Du, 0x005Eu, 0x005Fu,
        0x0060u, 0x0061u, 0x0062u, 0x0063u, 0x0064u, 0x0065u, 0x0066u, 0x0067u,
        0x0068u, 0x0069u, 0x006Au, 0x006Bu, 0x006Cu, 0x006Du, 0x006Eu, 0x006Fu,
        0x0070u, 0x0071u, 0x0072u, 0x0073u, 0x0074u, 0x0075u, 0x0076u, 0x0077u,
        0x0078u, 0x0079u, 0x007Au, 0x007Bu, 0x007Cu, 0x007Du, 0x007Eu, 0x0000u,
        0x00C7u, 0x00FCu, 0x00E9u, 0x00E2u, 0x00E4u, 0x00E0u, 0x00E5u, 0x00E7u,
        0x00EAu, 0x00EBu, 0x00E8u, 0x00EFu, 0x00EEu, 0x00ECu, 0x00C4u, 0x00C5u,
        0x00C9u, 0x00E6u, 0x00C6u, 0x00F4u, 0x00F6u, 0x00F2u, 0x00FBu, 0x00F9u,
        0x00FFu, 0x00D6u, 0x00DCu, 0x00F8u, 0x00A3u, 0x00D8u, 0x00A4u, 0x0192u,
        0x00E1u, 0x00EDu, 0x00F3u, 0x00FAu, 0x00F1u, 0x00D1u, 0x00AAu, 0x00BAu,
        0x00BFu, 0x201Cu, 0x201Du, 0x2039u, 0x203Au, 0x00A1u, 0x00ABu, 0x00BBu,
        0x00E3u, 0x00F5u, 0x00A5u, 0x00A2u, 0x0153u, 0x0152u, 0x00C0u, 0x00C3u,
        0x00D5u, 0x00A7u, 0x2021u, 0x2020u, 0x00B6u, 0x00A9u, 0x00AEu, 0x2122u,
        0x201Eu, 0x2026u, 0x2030u, 0x2022u, 0x2013u, 0x2014u, 0x00B0u, 0x00C1u,
        0x00C5u, 0x00C8u, 0x00CAu, 0x00CBu, 0x00CCu, 0x00CDu, 0x00CEu, 0x00CFu,
        0x00D2u, 0x00D3u, 0x00D4u, 0x0160u, 0x0161u, 0x00D9u, 0x00DAu, 0x00DBu,
        0x0178u, 0x00DFu, 0x00DFu, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
    },
    { /* 1: Symbol ID 128 (32..255; 187 populated) */
        0x0000u, 0x0021u, 0x2200u, 0x0023u, 0x2203u, 0x0025u, 0x0026u, 0x220Bu,
        0x0028u, 0x0029u, 0x2217u, 0x002Bu, 0x002Cu, 0x2212u, 0x002Eu, 0x002Fu,
        0x0030u, 0x0031u, 0x0032u, 0x0033u, 0x0034u, 0x0035u, 0x0036u, 0x0037u,
        0x0038u, 0x0039u, 0x003Au, 0x003Bu, 0x003Cu, 0x003Du, 0x003Eu, 0x003Fu,
        0x2245u, 0x0391u, 0x0392u, 0x03A7u, 0x0394u, 0x0395u, 0x03A6u, 0x0393u,
        0x0397u, 0x0399u, 0x03D1u, 0x039Au, 0x039Bu, 0x039Cu, 0x039Du, 0x039Fu,
        0x03A0u, 0x0398u, 0x03A1u, 0x03A3u, 0x03A4u, 0x03A5u, 0x03C2u, 0x03A9u,
        0x039Eu, 0x03A8u, 0x0396u, 0x005Bu, 0x2234u, 0x005Du, 0x22A5u, 0x005Fu,
        0x203Eu, 0x03B1u, 0x03B2u, 0x03C7u, 0x03B4u, 0x03B5u, 0x03C6u, 0x03B3u,
        0x03B7u, 0x03B9u, 0x03D5u, 0x03BAu, 0x03BBu, 0x03BCu, 0x03BDu, 0x03BFu,
        0x03C0u, 0x03B8u, 0x03C1u, 0x03C3u, 0x03C4u, 0x03C5u, 0x03D6u, 0x03C9u,
        0x03BEu, 0x03C8u, 0x03B6u, 0x007Bu, 0x007Cu, 0x007Du, 0x007Eu, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x03D2u, 0x2032u, 0x2264u, 0x2044u, 0x221Eu, 0x0192u, 0x2663u,
        0x2666u, 0x2665u, 0x2660u, 0x2194u, 0x2190u, 0x2191u, 0x2192u, 0x2193u,
        0x00B0u, 0x00B1u, 0x2033u, 0x2265u, 0x00D7u, 0x221Du, 0x2202u, 0x2022u,
        0x00F7u, 0x2260u, 0x2261u, 0x2248u, 0x2026u, 0x23D0u, 0x23AFu, 0x21B5u,
        0x2135u, 0x2111u, 0x211Cu, 0x2118u, 0x2297u, 0x2295u, 0x2205u, 0x2229u,
        0x222Au, 0x2283u, 0x2287u, 0x2284u, 0x2282u, 0x2286u, 0x2208u, 0x2209u,
        0x2220u, 0x2207u, 0x00AEu, 0x00A9u, 0x2122u, 0x220Fu, 0x221Au, 0x22C5u,
        0x00ACu, 0x2227u, 0x2228u, 0x21D4u, 0x21D0u, 0x21D1u, 0x21D2u, 0x21D3u,
        0x25CAu, 0x2329u, 0x00AEu, 0x00A9u, 0x2122u, 0x2211u, 0x239Bu, 0x239Cu,
        0x239Du, 0x23A1u, 0x23A2u, 0x23A3u, 0x23A7u, 0x23A8u, 0x23A9u, 0x23AAu,
        0x0000u, 0x232Au, 0x222Bu, 0x2320u, 0x23AEu, 0x2321u, 0x239Eu, 0x239Fu,
        0x23A0u, 0x23A4u, 0x23A5u, 0x23A6u, 0x23ABu, 0x23ACu, 0x23ADu, 0x0000u,
    },
    { /* 2: Wombats ID 129/131 (32..255; 201 populated) */
        0x0000u, 0x2701u, 0x2702u, 0x2703u, 0x2704u, 0x260Eu, 0x2706u, 0x2707u,
        0x2708u, 0x2709u, 0x261Bu, 0x261Eu, 0x270Cu, 0x270Du, 0x270Eu, 0x270Fu,
        0x2710u, 0x2711u, 0x2712u, 0x2713u, 0x2714u, 0x2715u, 0x2716u, 0x2717u,
        0x2718u, 0x2719u, 0x271Au, 0x271Bu, 0x271Cu, 0x271Du, 0x271Eu, 0x271Fu,
        0x2720u, 0x2721u, 0x2722u, 0x2723u, 0x2724u, 0x2725u, 0x2726u, 0x2727u,
        0x2605u, 0x2729u, 0x272Au, 0x272Bu, 0x272Cu, 0x272Du, 0x272Eu, 0x272Fu,
        0x2730u, 0x2731u, 0x2732u, 0x2733u, 0x2734u, 0x2735u, 0x2736u, 0x2737u,
        0x2738u, 0x2739u, 0x273Au, 0x273Bu, 0x273Cu, 0x273Du, 0x273Eu, 0x273Fu,
        0x2740u, 0x2741u, 0x2742u, 0x2743u, 0x2744u, 0x2745u, 0x2746u, 0x2747u,
        0x2748u, 0x2749u, 0x274Au, 0x274Bu, 0x25CFu, 0x274Du, 0x25A0u, 0x274Fu,
        0x2750u, 0x2751u, 0x2752u, 0x25B2u, 0x25BCu, 0x25C6u, 0x2756u, 0x25D7u,
        0x2758u, 0x2759u, 0x275Au, 0x275Bu, 0x275Cu, 0x275Du, 0x275Eu, 0x0000u,
        0x0000u, 0x2768u, 0x2769u, 0x276Au, 0x276Bu, 0x276Cu, 0x276Du, 0x276Eu,
        0x276Fu, 0x2770u, 0x2771u, 0x2772u, 0x2773u, 0x2774u, 0x2775u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u, 0x0000u,
        0x0000u, 0x2761u, 0x2762u, 0x2763u, 0x2764u, 0x2765u, 0x2766u, 0x2767u,
        0x2663u, 0x2666u, 0x2665u, 0x2660u, 0x2460u, 0x2461u, 0x2462u, 0x2463u,
        0x2464u, 0x2465u, 0x2466u, 0x2467u, 0x2468u, 0x2469u, 0x2776u, 0x2777u,
        0x2778u, 0x2779u, 0x277Au, 0x277Bu, 0x277Cu, 0x277Du, 0x277Eu, 0x277Fu,
        0x2780u, 0x2781u, 0x2782u, 0x2783u, 0x2784u, 0x2785u, 0x2786u, 0x2787u,
        0x2788u, 0x2789u, 0x278Au, 0x278Bu, 0x278Cu, 0x278Du, 0x278Eu, 0x278Fu,
        0x2790u, 0x2791u, 0x2792u, 0x2793u, 0x2794u, 0x2192u, 0x2194u, 0x2195u,
        0x2798u, 0x2799u, 0x279Au, 0x279Bu, 0x279Cu, 0x279Du, 0x279Eu, 0x279Fu,
        0x27A0u, 0x27A1u, 0x27A2u, 0x27A3u, 0x27A4u, 0x27A5u, 0x27A6u, 0x27A7u,
        0x27A8u, 0x27A9u, 0x27AAu, 0x27ABu, 0x27ACu, 0x27ADu, 0x27AEu, 0x27AFu,
        0x0000u, 0x27B1u, 0x27B2u, 0x27B3u, 0x27B4u, 0x27B5u, 0x27B6u, 0x27B7u,
        0x27B8u, 0x27B9u, 0x27BAu, 0x27BBu, 0x27BCu, 0x27BDu, 0x27BEu, 0x0000u,
    },
};

static uint32_t isqrt_u64(uint64_t n) {
    uint64_t bit = 1ULL << 62;
    uint64_t res = 0ULL;
    while (bit > n) {
        bit >>= 2;
    }
    while (bit != 0ULL) {
        if (n >= res + bit) {
            n -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    return (uint32_t)res;
}

uint32_t dri_math_artline_charset_to_unicode(uint8_t charset_id, uint8_t code) {
    if (charset_id > 2u || code < 32u) {
        return 0u;
    }
    return k_artline_charset_lut[charset_id][(uint32_t)code - 32u];
}

int32_t dri_math_artline_unicode_to_code(uint8_t charset_id, uint32_t codepoint) {
    uint32_t i;
    if (charset_id > 2u || codepoint == 0u) {
        return -1;
    }
    for (i = 0u; i < 224u; ++i) {
        if (k_artline_charset_lut[charset_id][i] == codepoint) {
            return (int32_t)(i + 32u);
        }
    }
    if (charset_id == DRI_ARTLINE_CHARSET_INTERNATIONAL && codepoint == 0x00C2u) {
        return 200; /* Ventura International A-circumflex alias */
    }
    return -1;
}

uint16_t dri_math_artline_element_points(
    uint16_t n_t_int, uint16_t n_t_end, uint16_t n_j, uint16_t n_c,
    uint8_t *out_within_cap
) {
    uint32_t total = 3u * (uint32_t)n_t_int
                   + 2u * (uint32_t)n_t_end
                   + 2u * (uint32_t)n_j
                   + (uint32_t)n_c;
    if (out_within_cap) {
        *out_within_cap = (total <= DRI_ARTLINE_MAX_ELEMENT_POINTS) ? 1u : 0u;
    }
    return (total > 65535u) ? 65535u : (uint16_t)total;
}

uint16_t dri_math_artline_metric_width_milli_in(uint32_t d_mm_x100) {
    uint64_t val = ((uint64_t)d_mm_x100 * 100ULL) / 254ULL;
    return (val > 65535ULL) ? 65535u : (uint16_t)val;
}

uint32_t dri_math_artline_halftone_grays(uint32_t dpi, uint32_t lpi) {
    uint64_t num, den;
    if (lpi == 0u) {
        return 0u;
    }
    num = (uint64_t)dpi * (uint64_t)dpi;
    den = (uint64_t)lpi * (uint64_t)lpi;
    return (uint32_t)(num / den);
}

uint32_t dri_math_artline_halftone_lpi(uint32_t dpi, uint32_t grays) {
    uint32_t root;
    if (grays == 0u) {
        return 0u;
    }
    root = isqrt_u64((uint64_t)grays);
    if (root == 0u) {
        return 0u;
    }
    return dpi / root;
}

void dri_math_artline_cmyk_ucr_x10(
    int32_t c_x10, int32_t m_x10, int32_t y_x10,
    int32_t *out_m_x10, int32_t *out_y_x10
) {
    int32_t c = (c_x10 < 0) ? 0 : ((c_x10 > 1000) ? 1000 : c_x10);
    int32_t m = (m_x10 < 0) ? 0 : ((m_x10 > 1000) ? 1000 : m_x10);
    int32_t y = (y_x10 < 0) ? 0 : ((y_x10 > 1000) ? 1000 : y_x10);
    int32_t m_out = m - (c * 3) / 10;
    int32_t y_out = y - (m / 2);
    if (m_out < 0) m_out = 0;
    if (y_out < 0) y_out = 0;
    if (out_m_x10) *out_m_x10 = m_out;
    if (out_y_x10) *out_y_x10 = y_out;
}

void dri_math_artline_cmyk_to_cmy_x10(
    int32_t c_x10, int32_t m_x10, int32_t y_x10, int32_t k_x10,
    int32_t *out_c_x10, int32_t *out_m_x10, int32_t *out_y_x10
) {
    int32_t k = (k_x10 < 0) ? 0 : ((k_x10 > 1000) ? 1000 : k_x10);
    int32_t oc = c_x10 + k;
    int32_t om = m_x10 + k;
    int32_t oy = y_x10 + k;
    if (oc < 0) oc = 0; else if (oc > 1000) oc = 1000;
    if (om < 0) om = 0; else if (om > 1000) om = 1000;
    if (oy < 0) oy = 0; else if (oy > 1000) oy = 1000;
    if (out_c_x10) *out_c_x10 = oc;
    if (out_m_x10) *out_m_x10 = om;
    if (out_y_x10) *out_y_x10 = oy;
}

uint16_t dri_math_artline_auto_leading_pt(uint16_t pt_size) {
    if (pt_size <= 7u) {
        return (uint16_t)(pt_size + 1u);
    }
    if (pt_size <= 11u) {
        return (uint16_t)(pt_size + 2u);
    }
    return (uint16_t)(((uint32_t)pt_size * 12u + 5u) / 10u);
}

uint32_t dri_math_artline_cnf_margin_dev_units(uint32_t milli_in) {
    return (uint32_t)(((uint64_t)milli_in * 300ULL + 500ULL) / 1000ULL);
}

uint8_t dri_math_artline_font_weight_mask(uint8_t bold, uint8_t italic) {
    return (uint8_t)((bold ? 1u : 0u) | (italic ? 4u : 0u));
}

uint8_t dri_math_artline_fallback_font_id(uint8_t k) {
    if (k > 123u) {
        return 0u;
    }
    return (uint8_t)(255u - k);
}

uint32_t dri_math_artline_endcap_len_milli_in(
    uint32_t len_milli_in, uint32_t width_milli_in, uint8_t n_ext
) {
    uint32_t caps = (n_ext > 2u) ? 2u : (uint32_t)n_ext;
    return len_milli_in + (caps * width_milli_in) / 2u;
}
