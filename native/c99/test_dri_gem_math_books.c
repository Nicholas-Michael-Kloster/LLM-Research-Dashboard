/* Nuclide Research ||| - Exhaustive ASan+UBSan Test Suite for dri_gem_math_books */
#include "dri_gem_math_books.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static uint32_t g_rng = 0x12345678u;

static uint32_t xorshift32(void) {
    uint32_t x = g_rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    g_rng = x;
    return x;
}

static uint16_t ref_blt_op(uint8_t op, uint16_t s, uint16_t d) {
    switch (op & 0x0Fu) {
        case 0x0u: return 0u;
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
        case 0xFu: return 1u;
        default:   return s;
    }
}

/* Bit-by-bit ground-truth oracle for 1bpp BLiTTER horizontal span */
static void ref_blitter_span_oracle(
    const uint16_t *src_words,
    uint16_t *dst_words,
    uint16_t sx,
    uint16_t dx,
    uint16_t width_px,
    uint8_t hop,
    uint8_t op,
    uint16_t halftone_word
) {
    uint16_t i;
    for (i = 0u; i < width_px; ++i) {
        uint16_t spx = (uint16_t)(sx + i);
        uint16_t dpx = (uint16_t)(dx + i);
        uint16_t sb  = (uint16_t)((src_words[spx >> 4] >> (15u - (spx & 15u))) & 1u);
        uint16_t hb  = (uint16_t)((halftone_word >> (15u - (dpx & 15u))) & 1u);
        uint16_t db  = (uint16_t)((dst_words[dpx >> 4] >> (15u - (dpx & 15u))) & 1u);
        uint16_t hbit;
        uint16_t obit;
        switch (hop & 3u) {
            case 0u: hbit = 1u; break;
            case 1u: hbit = hb; break;
            case 2u: hbit = sb; break;
            default: hbit = (uint16_t)(sb & hb); break;
        }
        obit = (uint16_t)(ref_blt_op(op, hbit, db) & 1u);
        if (obit) {
            dst_words[dpx >> 4] = (uint16_t)(dst_words[dpx >> 4] | (uint16_t)(1u << (15u - (dpx & 15u))));
        } else {
            dst_words[dpx >> 4] = (uint16_t)(dst_words[dpx >> 4] & (uint16_t)(~(1u << (15u - (dpx & 15u)))));
        }
    }
}

static void test_group_a_coordinates_and_fixed_point(void) {
    assert(dri_math_books_abi_version() == DRI_MATH_BOOKS_ABI_VERSION);
    assert(dri_math_books_constitutional_mask() == 0x09u);

    /* X_MUL_DIV exact signed symmetric half-up */
    assert(dri_math_x_mul_div(1, 1, 2) == 1);
    assert(dri_math_x_mul_div(-1, 1, 2) == -1);
    assert(dri_math_x_mul_div(1, -1, 2) == -1);
    assert(dri_math_x_mul_div(-1, -1, 2) == 1);
    assert(dri_math_x_mul_div(1, 1, -2) == -1);
    assert(dri_math_x_mul_div(-1, 1, -2) == 1);
    assert(dri_math_x_mul_div(3, 1, 2) == 2);
    assert(dri_math_x_mul_div(-3, 1, 2) == -2);
    assert(dri_math_x_mul_div(1, 1, 3) == 0);
    assert(dri_math_x_mul_div(-1, 1, 3) == 0);
    assert(dri_math_x_mul_div(2, 1, 3) == 1);
    assert(dri_math_x_mul_div(-2, 1, 3) == -1);
    assert(dri_math_x_mul_div(100000, 100000, 100000) == 100000);
    assert(dri_math_x_mul_div(1000000, 1000000, 1000000) == 1000000);
    assert(dri_math_x_mul_div(5, 5, 0) == 0);

    /* NDC <-> RC exact round-trip across 0..max_x and 0..max_y for multiple resolutions */
    static const int16_t k_res[][2] = {
        {319, 199}, {639, 199}, {639, 399}, {1023, 767}, {1919, 1079}, {1, 1}, {17, 29}
    };
    size_t ri;
    for (ri = 0u; ri < sizeof(k_res) / sizeof(k_res[0]); ++ri) {
        int16_t mx = k_res[ri][0], my = k_res[ri][1];
        int16_t x, y;
        for (x = 0; x <= mx; ++x) {
            int16_t nx = 0, ny = 0, rx = 0, ry = 0;
            dri_math_rc_to_ndc_debiased(x, 0, mx, my, &nx, &ny);
            assert(ny == 32767);
            dri_math_ndc_to_rc(nx, ny, mx, my, &rx, &ry);
            assert(rx == x && ry == 0);
        }
        for (y = 0; y <= my; ++y) {
            int16_t nx = 0, ny = 0, rx = 0, ry = 0;
            dri_math_rc_to_ndc_debiased(mx, y, mx, my, &nx, &ny);
            assert(nx == 32767);
            dri_math_ndc_to_rc(nx, ny, mx, my, &rx, &ry);
            assert(rx == mx && ry == y);
        }
    }

    /* Aspect ratio & submicron DPI */
    assert(dri_math_aspect_ry(100, 169, 338) == 50);
    assert(dri_math_aspect_ry(100, 372, 372) == 100);
    assert(dri_math_submicron_dpi(254, 0) == 100);
    assert(dri_math_submicron_dpi(372, 0) == 68);
    assert(dri_math_submicron_dpi(847, 1) == 300);
    assert(dri_math_submicron_dpi(4233, 2) == 600);
    assert(dri_math_submicron_dpi(10000, 3) == 2540);
    assert(dri_math_submicron_dpi(0, 0) == 0);
    assert(dri_math_submicron_dpi(100, 4) == 0);

    /* FIX31 & FSM Q14 rounding */
    assert(dri_math_fix31_round_px(0) == 0);
    assert(dri_math_fix31_round_px(32767) == 0);
    assert(dri_math_fix31_round_px(32768) == 1);
    assert(dri_math_fix31_round_px(-32768) == 0);
    assert(dri_math_fix31_round_px(-32769) == -1);
    assert(dri_math_fix31_round_px(-98304) == -1);
    assert(dri_math_fix31_round_px(-98305) == -2);
    assert(dri_math_fix31_round_px(2147483647) == 32768);
    assert(dri_math_fix31_round_px(-2147483647 - 1) == -32768);

    assert(dri_math_fsm_q14_round(10, 0) == 10);
    assert(dri_math_fsm_q14_round(10, 8191) == 10);
    assert(dri_math_fsm_q14_round(10, 8192) == 11);
    assert(dri_math_fsm_q14_round(-2, 8192) == -1);
    assert(dri_math_fsm_q14_round(-2, 6554) == -2);
    assert(dri_math_fsm_q14_round(0, 24576) == 2);
}

static void test_group_b_conic_skew_bez_justified(void) {
    /* Conic-to-cubic: parabola sharp_q14 = 16384 => s = 1 => f = 2/3 exact */
    int32_t c1x = 0, c1y = 0, c2x = 0, c2y = 0;
    assert(dri_math_conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 0u, &c1x, &c1y, &c2x, &c2y) == 0);
    assert(dri_math_conic_to_cubic_q16(0, 0, 300, 600, 600, 0, 16384u, &c1x, &c1y, &c2x, &c2y) == 1);
    assert(c1x == 200 && c1y == 400 && c2x == 400 && c2y == 400);

    /* Quarter-circle sharp_q14 = 8192 => kappa = 4*(sqrt(2)-1)/3 ~= 0.55228475 */
    assert(dri_math_conic_to_cubic_q16(65536, 0, 65536, 65536, 0, 65536, 8192u, &c1x, &c1y, &c2x, &c2y) == 1);
    assert(c1x == 65536 && c2y == 65536);
    assert(c1y >= 36193 && c1y <= 36196);
    assert(c2x >= 36193 && c2x <= 36196);

    /* vst_skew_dx: positive leans left (-dx), negative leans right (+dx), clamped at +/-890 */
    assert(dri_math_vst_skew_dx(100, 0) == 0);
    assert(dri_math_vst_skew_dx(100, 450) == -100);
    assert(dri_math_vst_skew_dx(100, -450) == 100);
    assert(dri_math_vst_skew_dx(100, 900) == dri_math_vst_skew_dx(100, 890));
    assert(dri_math_vst_skew_dx(100, -900) == dri_math_vst_skew_dx(100, -890));
    {
        int16_t a;
        for (a = -890; a <= 890; a = (int16_t)(a + 13)) {
            int32_t got = dri_math_vst_skew_dx(1000, a);
            double exact = -1000.0 * tan((double)a * 3.14159265358979323846 / 1800.0);
            int32_t exp = (int32_t)(exact >= 0.0 ? floor(exact + 0.5) : ceil(exact - 0.5));
            assert(got >= exp - 1 && got <= exp + 1);
        }
    }

    /* v_bez_qual_parse: canonical {32, 1, prcnt} AND legacy {32, prcnt} */
    {
        const int16_t canon_ok[3]   = {32, 1, 75};
        const int16_t canon_hi[3]   = {32, 1, 250};
        const int16_t canon_lo[3]   = {32, 1, -12};
        const int16_t legacy_ok[2]  = {32, 42};
        const int16_t legacy_one[2] = {32, 1};
        const int16_t legacy_hi[2]  = {32, 150};
        const int16_t bad_op[3]     = {31, 1, 50};
        const int16_t bad_mid[3]    = {32, 7, 50};
        assert(dri_math_v_bez_qual_parse(canon_ok, 3) == 75);
        assert(dri_math_v_bez_qual_parse(canon_hi, 3) == 100);
        assert(dri_math_v_bez_qual_parse(canon_lo, 3) == 0);
        assert(dri_math_v_bez_qual_parse(legacy_ok, 2) == 42);
        assert(dri_math_v_bez_qual_parse(legacy_one, 2) == 1);
        assert(dri_math_v_bez_qual_parse(legacy_hi, 2) == 100);
        assert(dri_math_v_bez_qual_parse(bad_op, 3) == -1);
        assert(dri_math_v_bez_qual_parse(bad_mid, 3) == -1);
        assert(dri_math_v_bez_qual_parse(canon_ok, 1) == -1);
    }

    /* v_justified_distribute: positive stretch AND negative compression */
    {
        int32_t d[16];
        int32_t diff, gaps, i;
        for (gaps = 1; gaps <= 12; ++gaps) {
            for (diff = -37; diff <= 37; ++diff) {
                int32_t sum = 0, mn = 1000000, mx = -1000000;
                assert(dri_math_v_justified_distribute(diff, gaps, d, 16) == gaps);
                for (i = 0; i < gaps; ++i) {
                    sum += d[i];
                    if (d[i] < mn) mn = d[i];
                    if (d[i] > mx) mx = d[i];
                }
                assert(sum == diff);
                assert((mx - mn) <= 1);
            }
        }
        assert(dri_math_v_justified_distribute(10, 0, d, 16) == 0);
        assert(dri_math_v_justified_distribute(10, 5, d, 4) == -1);
    }
}

static void test_group_c_palettes_and_video(void) {
    uint8_t i;
    /* ST 3-bit bijection */
    for (i = 0u; i < 8u; ++i) {
        uint16_t vdi = dri_math_st_hw3_to_vdi(i);
        uint16_t vdi_p178 = dri_math_st_hw3_to_vdi_p178(i);
        assert(dri_math_st_vdi_to_hw3(vdi) == i);
        assert(dri_math_st_vdi_to_hw3(vdi_p178) == i);
    }
    assert(dri_math_st_hw3_to_u8(0u) == 0u);
    assert(dri_math_st_hw3_to_u8(7u) == 255u);
    assert(dri_math_st_vdi_to_hw3(1000u) == 7u);
    assert(dri_math_st_vdi_to_hw3(5000u) == 7u);

    /* STE 4-bit scrambled nibble exact 16-entry bijection + 12-bit $0RGB */
    for (i = 0u; i < 16u; ++i) {
        uint8_t enc = dri_math_ste_encode_nibble(i);
        assert(dri_math_ste_decode_nibble(enc) == i);
    }
    assert(dri_math_ste_pack_rgb12(14u, 14u, 14u) == 0x0777u);
    assert(dri_math_ste_pack_rgb12(15u, 15u, 15u) == 0x0FFFu);
    {
        uint8_t r = 0, g = 0, b = 0;
        uint16_t reg = dri_math_ste_pack_rgb12(13u, 5u, 9u);
        dri_math_ste_unpack_rgb12(reg, &r, &g, &b);
        assert(r == 13u && g == 5u && b == 9u);
    }

    /* Falcon RGB565 + VsetMask overlay */
    {
        uint16_t px0 = dri_math_falcon_rgb565_pack(255u, 255u, 255u, 0u);
        uint16_t px1 = dri_math_falcon_rgb565_pack(255u, 255u, 255u, 1u);
        uint8_t r = 0, g = 0, b = 0, ovl = 0;
        assert(px0 == 0xFFDFu && px1 == 0xFFFFu);
        dri_math_falcon_rgb565_unpack(px1, &r, &g, &b, &ovl);
        assert(r == 255u && g == 255u && b == 255u && ovl == 1u);
        assert(dri_math_falcon_vsetmask_apply(px0, 0xFFFFu, 0x0000u, 1u) == 0xFFFFu);
        assert(dri_math_falcon_vsetmask_apply(px1, 0xFFFFu, 0x0000u, 2u) == 0xFFDFu);
    }

    /* VDI <-> HW index bijections for 1/2/4/8 planes */
    for (i = 0u; i < 2u; ++i) {
        assert(dri_math_hw_to_vdi_index(dri_math_vdi_to_hw_index(i, 1u), 1u) == i);
    }
    for (i = 0u; i < 4u; ++i) {
        assert(dri_math_hw_to_vdi_index(dri_math_vdi_to_hw_index(i, 2u), 2u) == i);
    }
    for (i = 0u; i < 16u; ++i) {
        assert(dri_math_hw_to_vdi_index(dri_math_vdi_to_hw_index(i, 4u), 4u) == i);
    }
    assert(dri_math_vdi_to_hw_index(1u, 4u) == 15u);
    assert(dri_math_vdi_to_hw_index(1u, 2u) == 3u);
    {
        uint32_t k;
        for (k = 0u; k < 256u; ++k) {
            uint8_t hw = dri_math_vdi_to_hw_index((uint8_t)k, 8u);
            assert(dri_math_hw_to_vdi_index(hw, 8u) == (uint8_t)k);
        }
    }

    /* EX10.S 2x2 mono downsample into 3 bitplanes (counts 0..4) */
    {
        /* Pixel 0: 4 bits, Pixel 1: 3 bits, Pixel 2: 2 bits, Pixel 3: 1 bit, Pixel 4: 0 bits */
        uint16_t r0[2] = { 0xFC00u, 0x0000u }; /* 11 11 11 00 00 ... */
        uint16_t r1[2] = { 0xE200u, 0x0000u }; /* 11 10 00 10 00 ... -> cnts: 4, 3, 2, 1, 0 */
        uint16_t p0[1] = {0}, p1[1] = {0}, p2[1] = {0};
        assert(dri_math_mono_2x2_downsample_row(r0, r1, 1u, p0, p1, p2) == 16);
        /* px0=4(100), px1=3(011), px2=2(010), px3=1(001), px4..15=0(000) */
        assert(p2[0] == 0x8000u);
        assert(p1[0] == 0x6000u);
        assert(p0[0] == 0x5000u);
    }

    /* STE HSCROLL & LINEWID hardware rule */
    {
        uint8_t hs = 0;
        uint16_t lw = 0;
        int32_t boff = dri_math_ste_hscroll_linewid(40u, 20u, 4u, 0u, &hs, &lw);
        assert(boff == 0 && hs == 0u && lw == 80u);
        boff = dri_math_ste_hscroll_linewid(40u, 20u, 4u, 21u, &hs, &lw);
        assert(boff == 8 && hs == 5u && lw == 76u);
        boff = dri_math_ste_hscroll_linewid(21u, 20u, 4u, 3u, &hs, &lw);
        assert(boff == 0 && hs == 3u && lw == 0u);
    }
}

static void test_group_d_blitter_wing3_and_linea(void) {
    /* Explicit Wing-3 regression cases:
     *   1. sx=1, dx=0, w=8 fwd
     *   2. sx=0, dx=0, w=16 rev
     *   3. sx=0, dx=4, w=8 rev
     */
    static const uint16_t k_reg[][4] = {
        {1u, 0u, 8u, 0u},
        {0u, 0u, 16u, 1u},
        {0u, 4u, 8u, 1u},
        {12u, 0u, 8u, 0u},
        {12u, 0u, 8u, 1u},
        {0u, 12u, 8u, 0u},
        {0u, 12u, 8u, 1u},
        {15u, 0u, 1u, 0u},
        {15u, 0u, 1u, 1u},
        {0u, 15u, 1u, 0u},
        {0u, 15u, 1u, 1u},
        {3u, 3u, 48u, 1u},
        {3u, 3u, 48u, 0u}
    };
    size_t k;
    for (k = 0u; k < sizeof(k_reg) / sizeof(k_reg[0]); ++k) {
        uint16_t src[8], dst[8], ref[8];
        uint32_t j;
        for (j = 0u; j < 8u; ++j) {
            src[j] = (uint16_t)(xorshift32() & 0xFFFFu);
            dst[j] = (uint16_t)(xorshift32() & 0xFFFFu);
            ref[j] = dst[j];
        }
        ref_blitter_span_oracle(src, ref, k_reg[k][0], k_reg[k][1], k_reg[k][2], 2u, 3u, 0xAAAAu);
        assert(dri_math_blitter_span_1bpp(
            src, 8u, dst, 8u, k_reg[k][0], k_reg[k][1], k_reg[k][2], 2u, 3u, 0xAAAAu, (uint8_t)k_reg[k][3]
        ) > 0);
        assert(memcmp(dst, ref, sizeof(dst)) == 0);
    }

    /* 500 forward + 500 reverse random single-word & multi-word fuzz cases across all HOP/OP */
    {
        uint32_t iter;
        for (iter = 0u; iter < 500u; ++iter) {
            uint16_t src[16], dst_f[16], dst_r[16], ref[16];
            uint32_t j;
            uint16_t sx = (uint16_t)(xorshift32() % 128u);
            uint16_t dx = (uint16_t)(xorshift32() % 128u);
            uint16_t w  = (uint16_t)(1u + (xorshift32() % 96u));
            uint8_t hop = (uint8_t)(xorshift32() & 3u);
            uint8_t op  = (uint8_t)(xorshift32() & 15u);
            uint16_t ht = (uint16_t)(xorshift32() & 0xFFFFu);

            for (j = 0u; j < 16u; ++j) {
                src[j]   = (uint16_t)(xorshift32() & 0xFFFFu);
                dst_f[j] = (uint16_t)(xorshift32() & 0xFFFFu);
                dst_r[j] = dst_f[j];
                ref[j]   = dst_f[j];
            }
            ref_blitter_span_oracle(src, ref, sx, dx, w, hop, op, ht);
            assert(dri_math_blitter_span_1bpp(src, 16u, dst_f, 16u, sx, dx, w, hop, op, ht, 0u) > 0);
            assert(dri_math_blitter_span_1bpp(src, 16u, dst_r, 16u, sx, dx, w, hop, op, ht, 1u) > 0);
            assert(memcmp(dst_f, ref, sizeof(ref)) == 0);
            assert(memcmp(dst_r, ref, sizeof(ref)) == 0);
        }
    }

    /* Overlapping in-place blit test (both directions) */
    {
        uint16_t buf[16], orig[16], ref[16];
        uint32_t j;
        for (j = 0u; j < 16u; ++j) {
            orig[j] = (uint16_t)(0xA500u + j * 17u);
        }
        /* Shift right by 5 bits (must use reverse_scan=1) */
        memcpy(buf, orig, sizeof(orig));
        memcpy(ref, orig, sizeof(orig));
        ref_blitter_span_oracle(orig, ref, 12u, 17u, 61u, 2u, 3u, 0u);
        assert(dri_math_blitter_span_1bpp(buf, 16u, buf, 16u, 12u, 17u, 61u, 2u, 3u, 0u, 1u) > 0);
        assert(memcmp(buf, ref, sizeof(ref)) == 0);

        /* Shift left by 5 bits (must use reverse_scan=0) */
        memcpy(buf, orig, sizeof(orig));
        memcpy(ref, orig, sizeof(orig));
        ref_blitter_span_oracle(orig, ref, 17u, 12u, 61u, 2u, 3u, 0u);
        assert(dri_math_blitter_span_1bpp(buf, 16u, buf, 16u, 17u, 12u, 61u, 2u, 3u, 0u, 0u) > 0);
        assert(memcmp(buf, ref, sizeof(ref)) == 0);
    }

    /* Line-A DDAINC & sprite save block bytes */
    {
        uint8_t up = 0u;
        assert(dri_math_linea_ddainc(16u, 8u, &up) == 0x8000u && up == 0u);
        assert(dri_math_linea_ddainc(16u, 24u, &up) == 0x8000u && up == 1u);
        assert(dri_math_linea_ddainc(16u, 32u, &up) == 0xFFFFu && up == 1u);
        assert(dri_math_linea_ddainc(16u, 16u, &up) == 0u && up == 1u);
        assert(dri_math_linea_sprite_save_bytes(1u) == 74u);
        assert(dri_math_linea_sprite_save_bytes(4u) == 266u);
        assert(dri_math_linea_sprite_save_bytes(8u) == 522u);
    }
}

static void test_group_e_clocks_gemdos_m68k(void) {
    /* MFP 68901 */
    assert(dri_math_mfp_timer_hz_x100(64u, 192u) == 20000u); /* 200.00 Hz ST Timer C */
    assert(dri_math_mfp_timer_hz_x100(200u, 0u) == 4800u);   /* D=0 => 256 => 48.00 Hz */
    assert(dri_math_mfp_timer_hz_x100(0u, 10u) == 0u);

    /* YM2149 */
    assert(dri_math_ym2149_tone_hz_x100(284u) == 44014u);    /* A4 = 440.14 Hz */
    assert(dri_math_ym2149_tone_hz_x100(0u) == 0u);
    assert(dri_math_ym2149_env_hz_x100(10u) == 78125u);
    assert(dri_math_ym2149_env_hz_x100(0u) == 0u);

    /* STE DMA & LMC1992 Microwire */
    assert(dri_math_ste_dma_rate_hz(0u) == 6258u);
    assert(dri_math_ste_dma_rate_hz(1u) == 12517u);
    assert(dri_math_ste_dma_rate_hz(2u) == 25033u);
    assert(dri_math_ste_dma_rate_hz(3u) == 50066u);
    assert(dri_math_lmc1992_word(3u, 40u) == 0x04E8u);       /* Master 0 dB */
    assert(dri_math_lmc1992_word(5u, 20u) == 0x0554u);       /* Left 0 dB */

    /* Falcon Devconnect */
    assert(dri_math_falcon_devconnect_hz(2u) == 32780u);     /* CLK_33K */
    assert(dri_math_falcon_devconnect_hz(1u) == 49170u);     /* CLK_50K */
    assert(dri_math_falcon_devconnect_hz(3u) == 24585u);     /* CLK_25K */

    /* FAT12 next cluster */
    {
        const uint8_t fat[6] = { 0xF9u, 0xFFu, 0xFFu, 0x03u, 0x40u, 0x00u };
        assert(dri_math_fat12_next_cluster(fat, 6u, 0u) == 0xFF9);
        assert(dri_math_fat12_next_cluster(fat, 6u, 1u) == 0xFFF);
        assert(dri_math_fat12_next_cluster(fat, 6u, 2u) == 0x003);
        assert(dri_math_fat12_next_cluster(fat, 6u, 3u) == 0x004);
        assert(dri_math_fat12_next_cluster(fat, 6u, 4u) == -1);
    }

    /* Boot sector checksum fix == 0x1234 */
    {
        uint8_t sec[512];
        uint32_t i;
        for (i = 0u; i < 512u; ++i) {
            sec[i] = (uint8_t)((i * 37u + 11u) & 0xFFu);
        }
        (void)dri_math_boot_checksum_fix(sec);
        assert(dri_math_boot_checksum_calc(sec) == 0x1234u);
    }

    /* DOS Date/Time pack/unpack */
    {
        uint16_t dd = 0u, dt = 0u, yr = 0u;
        uint8_t mo = 0u, dy = 0u, hr = 0u, mi = 0u, sc = 0u;
        uint32_t packed = dri_math_dos_datetime_pack(1987u, 6u, 15u, 14u, 32u, 46u, &dd, &dt);
        assert(packed == (((uint32_t)dd << 16) | (uint32_t)dt));
        dri_math_dos_datetime_unpack(dd, dt, &yr, &mo, &dy, &hr, &mi, &sc);
        assert(yr == 1987u && mo == 6u && dy == 15u && hr == 14u && mi == 32u && sc == 46u);
    }

    /* 68000 two-DIVU and three-MULU */
    {
        uint32_t q = 0u;
        uint16_t r = 0u;
        assert(dri_math_m68k_divu_32_16(0xFFFFFFFFu, 0u, &q, &r) == 0);
        assert(dri_math_m68k_divu_32_16(0xFFFFFFFFu, 1u, &q, &r) == 1 && q == 0xFFFFFFFFu && r == 0u);
        assert(dri_math_m68k_divu_32_16(0xDEADBEEFu, 137u, &q, &r) == 1);
        assert(q == (0xDEADBEEFu / 137u) && r == (uint16_t)(0xDEADBEEFu % 137u));
        assert(dri_math_m68k_mulu_32x32_mod32(0x12345678u, 0x9ABCDEF1u) ==
               (uint32_t)(0x12345678u * 0x9ABCDEF1u));
        assert(dri_math_m68k_mulu_32x32_mod32(0xFFFFFFFFu, 0xFFFFFFFFu) == 1u);
    }
}

static void test_group_f_aes_helpers(void) {
    /* Canonical WK & FL3D constants */
    assert(DRI_MATH_WK_SIZER == 0x0020u);
    assert(DRI_MATH_WK_HSLIDE == 0x0800u);
    assert(DRI_MATH_WK_HOTCLOSE == 0x1000u);
    assert(DRI_MATH_WK_SMALLER == 0x4000u);
    assert(DRI_MATH_FL3DIND == 0x0200u);
    assert(DRI_MATH_FL3DBAK == 0x0400u);
    assert(DRI_MATH_FL3DACT == 0x0600u);

    /* wind_calc exact round-trip across chrome flags */
    {
        static const uint16_t k_kinds[] = {
            0x0000u, DRI_MATH_WK_NAME, DRI_MATH_WK_SMALLER, DRI_MATH_WK_HOTCLOSE,
            DRI_MATH_WK_INFO, DRI_MATH_WK_UPARROW, DRI_MATH_WK_LFARROW,
            DRI_MATH_WK_SIZER,
            (uint16_t)(DRI_MATH_WK_NAME | DRI_MATH_WK_INFO | DRI_MATH_WK_VSLIDE | DRI_MATH_WK_HSLIDE | DRI_MATH_WK_SIZER | DRI_MATH_WK_SMALLER)
        };
        size_t i;
        for (i = 0u; i < sizeof(k_kinds) / sizeof(k_kinds[0]); ++i) {
            int16_t bx = 0, by = 0, bw = 0, bh = 0;
            int16_t wx = 0, wy = 0, ww = 0, wh = 0;
            dri_math_wind_calc(k_kinds[i], DRI_MATH_WC_BORDER, 40, 50, 200, 120, &bx, &by, &bw, &bh);
            dri_math_wind_calc(k_kinds[i], DRI_MATH_WC_WORK, bx, by, bw, bh, &wx, &wy, &ww, &wh);
            assert(wx == 40 && wy == 50 && ww == 200 && wh == 120);
        }
    }

    /* Sliders */
    assert(dri_math_slider_size(-1, 500) == -1);
    assert(dri_math_slider_size(250, 1000) == 250);
    assert(dri_math_slider_size(1, 50000) == 1);
    assert(dri_math_slider_size(2000, 1000) == 1000);
    assert(dri_math_slider_pos(0, 200, 1000) == 0);
    assert(dri_math_slider_pos(400, 200, 1000) == 500);
    assert(dri_math_slider_pos(800, 200, 1000) == 1000);
    assert(dri_math_slider_offset(500, 200, 1000) == 400);
    assert(dri_math_slider_offset(1000, 200, 1000) == 800);

    /* rsrc_obfix_coord: signed high-byte + 80-col rule */
    assert(dri_math_rsrc_obfix_coord(0x0050u, 8, 320, 1u) == 320);
    assert(dri_math_rsrc_obfix_coord(0x0050u, 8, 1280, 1u) == 1280);
    assert(dri_math_rsrc_obfix_coord(0x0050u, 8, 320, 0u) == 640);
    assert(dri_math_rsrc_obfix_coord(0xFC05u, 8, 640, 0u) == 36); /* 5*8 - 4 */
    assert(dri_math_rsrc_obfix_coord(0x0305u, 8, 640, 0u) == 43); /* 5*8 + 3 */

    /* form_center_margin */
    {
        int16_t dx = 0, dy = 0, dw = 0, dh = 0;
        dri_math_form_center_margin(DRI_MATH_OS_OUTLINED, &dx, &dy, &dw, &dh);
        assert(dx == -3 && dy == -3 && dw == 6 && dh == 6);
        dri_math_form_center_margin(DRI_MATH_OS_SHADOWED, &dx, &dy, &dw, &dh);
        assert(dx == 0 && dy == 0 && dw == 2 && dh == 2);
        dri_math_form_center_margin((uint16_t)(DRI_MATH_OS_OUTLINED | DRI_MATH_OS_SHADOWED), &dx, &dy, &dw, &dh);
        assert(dx == -3 && dy == -3 && dw == 8 && dh == 8);
    }

    /* button_border_px & form_error */
    assert(dri_math_button_border_px(0u) == 1);
    assert(dri_math_button_border_px(DRI_MATH_OF_EXIT) == 2);
    assert(dri_math_button_border_px(DRI_MATH_OF_DEFAULT) == 2);
    assert(dri_math_button_border_px((uint16_t)(DRI_MATH_OF_EXIT | DRI_MATH_OF_DEFAULT)) == 3);
    assert(dri_math_form_error(-33) == 2);  /* EFILNF -> 2 */
    assert(dri_math_form_error(-39) == 8);  /* ENSMEM -> 8 */
    assert(dri_math_form_error(0) == 0);

    /* iconify_slot: 72x72 non-overlapping grid */
    {
        int16_t xs[40], ys[40];
        int32_t i, j;
        for (i = 0; i < 40; ++i) {
            assert(dri_math_iconify_slot(i, 0, 19, 640, 381, &xs[i], &ys[i]) == 1);
            assert(xs[i] >= 0 && xs[i] + 72 <= 640);
            assert(ys[i] >= 19 && ys[i] + 72 <= 400);
            for (j = 0; j < i; ++j) {
                int32_t ox = (xs[i] < xs[j] + 72) && (xs[j] < xs[i] + 72);
                int32_t oy = (ys[i] < ys[j] + 72) && (ys[j] < ys[i] + 72);
                assert(!(ox && oy));
            }
        }
        assert(dri_math_iconify_slot(40, 0, 19, 640, 381, &xs[0], &ys[0]) == 0);
    }
}

int main(void) {
    test_group_a_coordinates_and_fixed_point();
    test_group_b_conic_skew_bez_justified();
    test_group_c_palettes_and_video();
    test_group_d_blitter_wing3_and_linea();
    test_group_e_clocks_gemdos_m68k();
    test_group_f_aes_helpers();
    printf("dri_gem_math_books C99 ASan+UBSan tests: ALL PASS\n");
    return 0;
}
