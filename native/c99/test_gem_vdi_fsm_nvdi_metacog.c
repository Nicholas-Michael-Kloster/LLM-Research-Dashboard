/*
 * Nuclide Research ||| - Freestanding C99 Verification Suite for
 * FSMGDOS / NVDI / Operational Metacognition Kernels Integrated in libgem_vdi.so
 *
 * Compiled and executed under:
 *   gcc -std=c99 -Wall -Wextra -Werror -pedantic -fsanitize=undefined,address \
 *       gem_vdi.c test_gem_vdi_fsm_nvdi_metacog.c -lm -o test_gem_vdi_fsm_nvdi_metacog
 *
 * Constitutional invariants:
 *   advisory_only=True, clinical_action_authorized=False, cure_claim=False,
 *   wet_lab_validation_required=True, sentience_claimed=False,
 *   zoe_clone_claimed=False, l5_agi_qualified=False.
 */

#include "gem_vdi.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void test_fsm_q14_and_cursor(void) {
    gem_vdi_fsm_int_t p;
    gem_vdi_fsm_cursor_t cur;
    int i;

    /* Manual p. 15 negative-half rounding: -1.5 -> -1, -1.6 -> -2 */
    assert(gem_vdi_fsm_q14_round_half_up(-24576) == -1);
    assert(gem_vdi_fsm_q14_round_half_up(-26214) == -2);
    assert(gem_vdi_fsm_q14_round_half_up(-8192)  ==  0);
    assert(gem_vdi_fsm_q14_round_half_up(8192)   ==  1);
    assert(gem_vdi_fsm_q14_round_half_up(24576)  ==  2);
    assert(gem_vdi_fsm_q14_round_half_up(0)      ==  0);
    assert(gem_vdi_fsm_floor_div_i64(-1, 16384)  == -1);
    assert(gem_vdi_fsm_floor_div_i64(16384, 0)   ==  0);

    /* Round-trip parts encoding (remainder mod 16384 in [0, 16383]) */
    p = gem_vdi_fsm_q14_to_parts(-24576);
    assert(p.value == -2 && p.remainder == 8192);
    assert(gem_vdi_fsm_q14_from_parts(p) == -24576);

    /* Sub-pixel cursor drift elimination: 10 glyphs * 1.5 px = exact 15 px */
    gem_vdi_fsm_cursor_init(&cur, 0, 0);
    for (i = 0; i < 10; ++i) {
        gem_vdi_fsm_cursor_advance(&cur, 1, -1, 8192, 8192);
    }
    assert(gem_vdi_fsm_cursor_x_px(&cur) == 15);
    assert(gem_vdi_fsm_cursor_y_px(&cur) == -5);
}

static void test_conic_and_bezier(void) {
    gem_vdi_cubic_bezier_t cb;
    gem_vdi_vec2d_t p0 = {0.0, 0.0}, pt = {1.0, 2.0}, p2 = {2.0, 0.0};
    gem_vdi_vec2d_t q0 = {1.0, 0.0}, qt = {1.0, 1.0}, q2 = {0.0, 1.0};
    gem_vdi_vec2d_t pts[130];
    double expected_kappa;
    double max_r_err = 0.0;
    uint64_t bytes = 0ull;
    size_t n, i;

    /* Invalid sharpness rejected cleanly (zero, negative, Inf, NaN) */
    assert(!gem_vdi_fsm_conic_to_cubic(p0, pt, p2, 0.0, &cb));
    assert(!gem_vdi_fsm_conic_to_cubic(p0, pt, p2, -0.5, &cb));
    assert(!gem_vdi_fsm_conic_to_cubic(p0, pt, p2, 1.0 / 0.0, &cb));
    assert(!gem_vdi_fsm_conic_to_cubic(p0, pt, p2, 0.0 / 0.0, &cb));

    /* Subnormal sharpness check for freestanding sqrt helper */
    assert(gem_vdi_fsm_conic_to_cubic(p0, pt, p2, 1e-312, &cb));
    assert(fabs(cb.sharpness - sqrt(1e-312)) <= 1e-170);

    /* Parabola s=1 => f = 2/3 */
    assert(gem_vdi_fsm_conic_to_cubic(p0, pt, p2, 1.0, &cb));
    assert(fabs(cb.ratio_f - (2.0 / 3.0)) < 1e-14);

    /* Quarter circle s=sqrt(2)/2 => sharp_sq = 0.5, f = (4/3)*(sqrt(2)-1) */
    assert(gem_vdi_fsm_conic_to_cubic(q0, qt, q2, 0.5, &cb));
    expected_kappa = (4.0 / 3.0) * (sqrt(2.0) - 1.0);
    assert(fabs(cb.sharpness - sqrt(0.5)) < 1e-15);
    assert(fabs(cb.ratio_f - expected_kappa) < 1e-14);

    /* Flatten at depth 7 (128 segments -> 129 points) and verify radial accuracy */
    n = gem_vdi_fsm_bez_flatten_cubic(&cb, 7u, pts, 130u);
    assert(n == 129u);
    for (i = 0u; i < n; ++i) {
        double r = sqrt((pts[i].x * pts[i].x) + (pts[i].y * pts[i].y));
        double err = fabs(r - 1.0);
        if (err > max_r_err) {
            max_r_err = err;
        }
    }
    assert(max_r_err < 0.000273);

    /* Segment counts, flag words, 8 KB default app buffer, and odd snapping */
    assert(gem_vdi_fsm_bez_segment_count(0u) == 1u);
    assert(gem_vdi_fsm_bez_segment_count(7u) == 128u);
    assert(gem_vdi_fsm_bez_segment_count(9u) == 128u);
    assert(gem_vdi_fsm_bez_flag_words(1u) == 1u);
    assert(gem_vdi_fsm_bez_flag_words(4u) == 2u);
    assert(gem_vdi_fsm_bez_flag_words(5u) == 3u);
    assert(gem_vdi_fsm_bez_flag_words(UINT32_MAX) == 2147483648u);
    assert(gem_vdi_fsm_app_buff_bytes(GEM_VDI_DEFAULT_BEZ_PARAGRAPHS) == 8192ull);

    assert(gem_vdi_fsm_bez_fits_buffer(15u, 7u, GEM_VDI_DEFAULT_BEZ_PARAGRAPHS, &bytes));
    assert(bytes == 7684ull);
    assert(!gem_vdi_fsm_bez_fits_buffer(17u, 7u, GEM_VDI_DEFAULT_BEZ_PARAGRAPHS, &bytes));
    assert(bytes == 8708ull);

    assert(gem_vdi_fsm_vsl_width_snap(-3) == 1);
    assert(gem_vdi_fsm_vsl_width_snap(1)  == 1);
    assert(gem_vdi_fsm_vsl_width_snap(2)  == 1);
    assert(gem_vdi_fsm_vsl_width_snap(4)  == 3);
    assert(gem_vdi_fsm_vsl_width_snap(5)  == 5);
}

static void test_nvdi_rop2_and_transforms(void) {
    uint8_t seen[16] = {0};
    uint8_t m, s, d;
    uint64_t sbuf[2] = { 0xF0F0F0F00F0F0F0Full, 0xAAAAAAAAAAAAAAAAull };
    uint64_t dbuf[2] = { 0xFF00FF0000FF00FFull, 0x5555555555555555ull };
    enum { W = 20, H = 6, NP = 4, WDW = 2 };
    uint8_t orig[W * H];
    uint8_t roundtrip[W * H];
    uint16_t inter[WDW * H * NP];
    uint16_t std_pl[WDW * H * NP];
    uint16_t inter2[WDW * H * NP];
    gem_vdi_nvdi_cache_cfg_t cfg = {32000u, 64000u, 128000u, 16000u, 32000u};
    gem_vdi_nvdi_cache_cfg_t cfg_bad = {4096u, 64000u, 128000u, 16000u, 32000u};
    uint32_t i;

    /* Exhaustive 16-op ROP2 bijection across all 4 (src, dst) bit pairs */
    for (m = 0u; m < 16u; ++m) {
        uint8_t tt = 0u;
        for (s = 0u; s < 2u; ++s) {
            for (d = 0u; d < 2u; ++d) {
                uint64_t r = gem_vdi_nvdi_rop2_u64(m, (uint64_t)s, (uint64_t)d) & 1ull;
                tt |= (uint8_t)(r << ((s * 2u) + d));
            }
        }
        assert(seen[tt] == 0u);
        seen[tt] = 1u;
    }

    gem_vdi_nvdi_rop2_buffer(6u, sbuf, dbuf, 2u); /* XOR */
    assert(dbuf[0] == (0xF0F0F0F00F0F0F0Full ^ 0xFF00FF0000FF00FFull));
    assert(dbuf[1] == 0xFFFFFFFFFFFFFFFFull);

    /* 4 writing modes */
    assert(gem_vdi_nvdi_vswr_pixel(1u, 0u, 9u, 7u) == 0u);
    assert(gem_vdi_nvdi_vswr_pixel(2u, 0u, 9u, 7u) == 9u);
    assert(gem_vdi_nvdi_vswr_pixel(2u, 3u, 9u, 7u) == 3u);
    assert(gem_vdi_nvdi_vswr_pixel(3u, 5u, 3u, 7u) == 6u);
    assert(gem_vdi_nvdi_vswr_pixel(4u, 0u, 9u, 7u) == 7u);
    assert(gem_vdi_nvdi_vswr_pixel(4u, 2u, 9u, 7u) == 9u);

    /* Lossless Interleaved <-> Standard Planar <-> Packed-Pixel round trip */
    for (i = 0u; i < (uint32_t)(W * H); ++i) {
        orig[i] = (uint8_t)((i * 7u + 3u) & 0x0Fu);
    }
    assert(gem_vdi_nvdi_mfdb_wdwidth(W) == WDW);
    assert(gem_vdi_nvdi_packed8_to_interleaved(orig, inter, W, H, NP));
    assert(gem_vdi_nvdi_vr_trnfm_interleaved_to_standard(inter, std_pl, WDW, H, NP));
    assert(gem_vdi_nvdi_vr_trnfm_standard_to_interleaved(std_pl, inter2, WDW, H, NP));
    assert(memcmp(inter, inter2, sizeof(inter)) == 0);
    assert(gem_vdi_nvdi_interleaved_to_packed8(inter2, roundtrip, W, H, NP));
    assert(memcmp(orig, roundtrip, sizeof(orig)) == 0);

    /* Caches & quadratic print scaling */
    assert(gem_vdi_fsm_misc_cache_bytes(24u, 36u) == 5040ull);
    assert(gem_vdi_nvdi_cache_total_bytes(&cfg) == 272000ull);
    assert(gem_vdi_nvdi_cache_meets_minimums(&cfg));
    assert(!gem_vdi_nvdi_cache_meets_minimums(&cfg_bad));
    assert(gem_vdi_nvdi_print_data_scale_bytes(1000000ull, 300u, 600u) == 4000000ull);
    assert(gem_vdi_nvdi_print_data_scale_bytes(1000000ull, 0u, 600u) == 0ull);
}

static void test_zero_fpu_metacognition(void) {
    /* Q15 ZoeCard INS 0x03 0-LSB parity vector: [0.70, 0.20, 0.08, 0.02] * 32768 */
    uint16_t q15[4] = {22938u, 6554u, 2621u, 655u};
    uint64_t masks[2] = {0ull, 0ull};
    uint16_t wide[70];
    uint32_t a_lo, a_wide;
    gem_vdi_metacog_q_result_t res;
    uint16_t cov[12] = {
        0u, 16384u, 16384u, 0u,
        16384u, 8192u, 0u,
        16384u, 16384u, 4096u, 12288u, 0u
    };
    gem_vdi_stencil_aliasing_audit_t audit;
    size_t i;

    assert(gem_vdi_metacog_popcount_u64(0ull) == 0u);
    assert(gem_vdi_metacog_popcount_u64(UINT64_MAX) == 64u);
    assert(gem_vdi_metacog_popcount_u64(0x0123456789ABCDEFull) == 32u);

    a_lo = gem_vdi_metacog_bitmask_a_tau_u16(q15, 4u, 1638u, masks, 1u);
    assert(a_lo == 3u);
    assert(masks[0] == 0x7ull);

    /* Multi-block (>64 lanes) warp-ballot popcount verification */
    for (i = 0u; i < 70u; ++i) {
        wide[i] = (i % 2u == 0u) ? 5000u : 100u;
    }
    a_wide = gem_vdi_metacog_bitmask_a_tau_u16(wide, 70u, 1000u, masks, 2u);
    assert(a_wide == 35u);
    assert(gem_vdi_metacog_popcount_u64(masks[0]) == 32u);
    assert(gem_vdi_metacog_popcount_u64(masks[1]) == 3u);

    /* Exact 0-LSB ZoeCard INS 0x03 parity */
    assert(gem_vdi_metacog_bandpass_eval_q(q15, 4u, GEM_VDI_METACOG_Q15_SCALE, 1638u, 8192u, &res));
    assert(res.scale == 32768u);
    assert(res.n == 4u);
    assert(res.a_lo == 3u);
    assert(res.a_hi == 1u);
    assert(res.edge_band_count == 2u);
    assert(res.k_id_sum_q == 32768ull);
    assert(res.k_band_sum_q == 12453ull);
    assert(res.m2_per_term_q == 17588ull);
    assert(res.m2_q == 17590ull);
    assert(res.m2_exact_num == 576405426ull);
    assert(res.m4_scaled_q > 0ull);
    assert(res.markov_strict_ok);

    /* Theorem 6 Stencil-vs-AA Conservative-Rasterization Aliasing Envelope audit */
    assert(gem_vdi_metacog_stencil_aliasing_audit_q14(cov, 12u, 164u, &audit));
    assert(audit.n_pixels == 12u);
    assert(audit.theorem6_holds);
    assert(audit.a_half == 6u);
    assert(audit.edge_band_pixels == 3u);
    assert(audit.abs_area_err_q14 <= audit.bound_rhs_q14);
}

int main(void) {
    assert(gem_vdi_constitutional_mask() == GEM_VDI_CONSTITUTIONAL_MASK);
    test_fsm_q14_and_cursor();
    test_conic_and_bezier();
    test_nvdi_rop2_and_transforms();
    test_zero_fpu_metacognition();
    printf("PASS: libgem_vdi FSMGDOS/NVDI + Operational Metacognition C99 suite (UBSan/ASan clean)\n");
    return 0;
}
