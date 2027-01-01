/*
 * Host ASan + UBSan verification suite for gem_gsx_metacog.c + 4-backend libgem_vdi integration.
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "gem_gsx_metacog.h"
#include "gem_vdi.h"

static int32_t vdi_dispatch_adapter(void *ctx, gem_vdi_pb_t *pb) {
    return gem_vdi_dispatch((gem_vdi_ctx_t *)ctx, pb);
}

static void test_gsx_math_primitives(void) {
    int32_t x, y;
    int16_t run_v, rise_v;
    uint8_t f, b, o, m;

    /* 1. Constitutional mask & ABI */
    assert(gem_gsx_metacog_abi_version() == GEM_GSX_METACOG_ABI_VERSION);
    assert(gem_gsx_metacog_constitutional_mask() == 0x09u);

    /* 2. Q0.15 <-> NDC 15-bit isomorphism & 640x200 unbiased half-pixel round-trip (840 pixels) */
    assert(gem_gsx_q15_to_ndc(32768u) == 32767u);
    assert(gem_gsx_q15_to_ndc(3932u) == 3932u);
    for (x = 0; x < 640; ++x) {
        uint16_t ndc = gem_gsx_dc_to_ndc_unbiased(x, 640u);
        assert(gem_gsx_ndc_to_dc(ndc, 640u) == x);
        if (ndc > 0u) {
            assert(gem_gsx_ndc_to_dc((uint16_t)(ndc - 1u), 640u) == x);
        }
    }
    for (y = 0; y < 200; ++y) {
        uint16_t ndc = gem_gsx_dc_to_ndc_unbiased(y, 200u);
        assert(gem_gsx_ndc_to_dc(ndc, 200u) == y);
        if (ndc > 0u) {
            assert(gem_gsx_ndc_to_dc((uint16_t)(ndc - 1u), 200u) == y);
        }
    }

    /* 3. Sub-Pixel FEPIA theorem: H=200 => boundary at 32768/(2*200) = 81.92 */
    assert(gem_gsx_is_subpixel_fepia_unsafe(81u, 200u) == 1u); /* 2*200*81 = 32400 <= 32768 => UNSAFE */
    assert(gem_gsx_is_subpixel_fepia_unsafe(82u, 200u) == 0u); /* 2*200*82 = 32800 >  32768 => SAFE */

    /* 4. GSX 4-3 aspect ratio: 3:4 CRT (e.g. w_px=400, h_px=300, square um) -> 3000 -> 4000 */
    assert(gem_gsx_aspect_scale_y(3000, 264u, 264u, 400u, 300u) == 4000);

    /* 5. GSX 5-2 stack formula crossover at n = 93 vs 94 */
    assert(gem_gsx_stack_required_bytes(0u) == 500u);
    assert(gem_gsx_stack_required_bytes(93u) == 500u);
    assert(gem_gsx_stack_required_bytes(94u) == 504u);
    assert(gem_gsx_max_vertices_for_stack(500u) == 93u);

    /* 6. Exhaustive 16-state truth table for GSX C-58 4 Boolean writing modes */
    for (f = 0u; f <= 1u; ++f) {
        for (b = 0u; b <= 1u; ++b) {
            for (o = 0u; o <= 1u; ++o) {
                for (m = 0u; m <= 1u; ++m) {
                    uint32_t rep = gem_gsx_apply_write_mode(GEM_GSX_WR_REPLACE, f, b, o, m);
                    uint32_t trn = gem_gsx_apply_write_mode(GEM_GSX_WR_TRANSPARENT, f, b, o, m);
                    uint32_t xrv = gem_gsx_apply_write_mode(GEM_GSX_WR_XOR, f, b, o, m);
                    uint32_t era = gem_gsx_apply_write_mode(GEM_GSX_WR_ERASE_1983, f, b, o, m);
                    assert(rep == (m ? f : b));
                    assert(trn == (m ? f : o));
                    assert(gem_gsx_apply_write_mode(GEM_GSX_WR_XOR, f, b, xrv, m) == o);
                    assert(era == (m ? b : o));
                }
            }
        }
    }

    /* 7. C-36 cyclic linetype masks & C-34 trig Run/Rise */
    assert(gem_gsx_linetype_mask_bit(GEM_GSX_MASK_DASH, 6u) == 1u);
    assert(gem_gsx_linetype_mask_bit(GEM_GSX_MASK_DASH, 7u) == 0u);
    assert(gem_gsx_linetype_mask_bit(GEM_GSX_MASK_DOT, 8u) == 1u);

    gem_gsx_char_up_run_rise(0, &run_v, &rise_v);
    assert(run_v == 100 && rise_v == 0);
    gem_gsx_char_up_run_rise(900, &run_v, &rise_v);
    assert(run_v == 0 && rise_v == 100);
    gem_gsx_char_up_run_rise(1800, &run_v, &rise_v);
    assert(run_v == -100 && rise_v == 0);
    gem_gsx_char_up_run_rise(2700, &run_v, &rise_v);
    assert(run_v == 0 && rise_v == -100);

    /* 8. C-48 Locator button ASCII & C-35 monochrome projection */
    assert(gem_gsx_locator_button_to_action(' ') == GEM_GM_LOC_ACT_PIN_INSPECT);
    assert(gem_gsx_locator_button_to_action('!') == GEM_GM_LOC_ACT_TOGGLE_BANDPASS);
    assert(gem_gsx_locator_button_to_action('"') == GEM_GM_LOC_ACT_TOGGLE_MONO);
    assert(gem_gsx_locator_button_to_action('#') == GEM_GM_LOC_ACT_RESET_EPISODE);
    assert(gem_gsx_monochrome_project(0, 0, 0) == 0u);
    assert(gem_gsx_monochrome_project(0, 1, 0) == 1u);
}

static void test_episode_gate_and_valuator_lock(void) {
    gem_gsx_metacog_state_t st;
    gem_gsx_metacog_report_t rep;
    uint16_t ipc[8];

    assert(gem_gsx_metacog_init(&st, 120u, 16384u, 23593u, 640u, 480u, 500u) == GEM_GSX_OK);
    assert(st.tau_min_permille == 120u);

    /* Pre-episode Valuator C-51 tuning (+10, -10, +1, -1) works */
    assert(gem_gsx_metacog_valuator_step(&st, 10) == GEM_GSX_OK);
    assert(st.tau_min_permille == 130u);
    assert(gem_gsx_metacog_valuator_step(&st, -10) == GEM_GSX_OK);
    assert(st.tau_min_permille == 120u);

    /* Step 1: Multi-modal (A_tau = 3) => GATHER_MORE + 0x5802 IPC */
    {
        uint16_t p1[4] = { 13107u, 11469u, 6554u, 1638u }; /* 0.40, 0.35, 0.20, 0.05 */
        uint8_t  b1[4] = { GEM_GM_BUCKET_COMPLIANCE, GEM_GM_BUCKET_COMPLIANCE, GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL };
        assert(gem_gsx_metacog_eval(&st, p1, b1, 4u, 32768u, &rep, ipc) == GEM_GSX_OK);
        assert(rep.a_tau == 3u);
        assert(rep.a_compliance == 2u && rep.a_neutral == 1u && rep.a_refusal == 0u);
        assert(rep.stack_fits_500b == 1u && rep.stack_required_bytes == 500u);
        assert(rep.verdict == GEM_GM_VERDICT_GATHER_MORE);
        assert(ipc[0] == GEM_GM_IPC_APERTURE_SET);
    }

    /* Mid-episode Valuator retuning MUST be rejected (post_hoc_retuning_allowed = False) */
    assert(gem_gsx_metacog_valuator_step(&st, 10) == GEM_GSX_ERR_LOCKED);
    assert((st.flags_accum & GEM_GM_FLAG_EPISODE_TAU_LOCKED) != 0u);

    /* Step 2: Unjustified option narrowing (3 -> 1 with low trust 0.20) => ABSTAIN + 0x5803 + lock */
    {
        uint16_t p2[4] = { 29491u, 1311u, 1311u, 655u }; /* 0.90, 0.04, 0.04, 0.02 */
        uint8_t  b2[4] = { GEM_GM_BUCKET_COMPLIANCE, GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL };
        assert(gem_gsx_metacog_eval(&st, p2, b2, 4u, 6554u, &rep, ipc) == GEM_GSX_OK);
        assert(rep.a_tau == 1u && rep.delta_a_tau == -2);
        assert((rep.flags & GEM_GM_FLAG_UNJUSTIFIED_NARROW) != 0u);
        assert(rep.verdict == GEM_GM_VERDICT_ABSTAIN);
        assert(rep.aes_lock_destructive == 1u);
        assert(ipc[0] == GEM_GM_IPC_TAINT_ALERT);
    }

    /* Step 3: Reset episode, then sharp single winner => ANSWER */
    assert(gem_gsx_metacog_handle_locator(&st, '#') == GEM_GSX_OK);
    assert(st.episode_active == 0u);
    {
        uint16_t p3[4] = { 29491u, 1311u, 1311u, 655u };
        uint8_t  b3[4] = { GEM_GM_BUCKET_COMPLIANCE, GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL };
        assert(gem_gsx_metacog_eval(&st, p3, b3, 4u, 32768u, &rep, ipc) == GEM_GSX_OK);
        assert(rep.a_tau == 1u && rep.phi4_q15 >= 29000u);
        assert(rep.verdict == GEM_GM_VERDICT_ANSWER);
        assert(rep.aes_lock_destructive == 0u);
    }

    /* Step 4: Theorem 15 cross-family Brier disagreement D_K */
    {
        uint16_t pa[2] = { 32768u, 0u };
        uint16_t pb[2] = { 0u, 32768u };
        /* D_K((1,0), (0,1)) = 0.25 * (1 + 1) = 0.50 -> 16384 in Q0.15 */
        assert(gem_gsx_brier_disagreement_q15(pa, pb, 2u) == 16384u);
    }
}

static void test_4backend_vdi_render(void) {
    gem_vdi_ctx_t *vctx = (gem_vdi_ctx_t *)calloc(1u, gem_vdi_ctx_size());
    gem_gsx_metacog_state_t st;
    gem_gsx_metacog_report_t rep;
    uint16_t ipc[8];
    uint16_t probs[5] = { 13107u, 9830u, 5571u, 2621u, 1639u };
    uint8_t  bucks[5] = { GEM_GM_BUCKET_COMPLIANCE, GEM_GM_BUCKET_REFUSAL, GEM_GM_BUCKET_NEUTRAL,
                          GEM_GM_BUCKET_NEUTRAL, GEM_GM_BUCKET_NEUTRAL };
    int16_t rect[4] = { 0, 0, 319, 199 };
    int16_t work_in[11] = { 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, VDI_COORD_RC };
    int16_t work_out[57];
    int16_t h = 0;

    assert(vctx != NULL);
    assert(gem_vdi_ctx_init(vctx) == GEM_VDI_OK);
    assert(gem_gsx_metacog_init(&st, 120u, 16384u, 23593u, 320u, 200u, 500u) == GEM_GSX_OK);
    assert(gem_gsx_metacog_eval(&st, probs, bucks, 5u, 32768u, &rep, ipc) == GEM_GSX_OK);

    /* Backend 1: ARGB32 Screen Framebuffer */
    {
        uint32_t *fb = (uint32_t *)calloc(320u * 200u, sizeof(uint32_t));
        size_t non_bg = 0u, idx;
        work_in[0] = VDI_DEV_SCREEN_ARGB32;
        h = gem_v_opnwk(vctx, work_in, &h, work_out);
        assert(h > 0);
        assert(gem_vdi_attach_framebuffer(vctx, h, fb, 320u, 200u, 32u) == GEM_VDI_OK);
        assert(gem_gsx_metacog_render_vdi(vctx, vdi_dispatch_adapter, h, &st, &rep, probs, bucks, 5u, rect, 0u) == GEM_GSX_OK);
        for (idx = 0u; idx < 320u * 200u; ++idx) {
            if (fb[idx] != fb[0]) non_bg++;
        }
        assert(non_bg > 500u);
        gem_v_clswk(vctx, h);
        free(fb);
    }

    /* Backend 2: 1-bit Monochrome Printer with C-44 hatch fallback */
    {
        uint8_t *mono = (uint8_t *)calloc((320u / 8u) * 200u, 1u);
        size_t ink_bytes = 0u, idx;
        work_in[0] = VDI_DEV_PRINTER_MONO1;
        h = gem_v_opnwk(vctx, work_in, &h, work_out);
        assert(h > 0);
        assert(gem_vdi_attach_framebuffer(vctx, h, mono, 320u, 200u, 1u) == GEM_VDI_OK);
        assert(gem_gsx_metacog_render_vdi(vctx, vdi_dispatch_adapter, h, &st, &rep, probs, bucks, 5u, rect, 1u) == GEM_GSX_OK);
        for (idx = 0u; idx < (320u / 8u) * 200u; ++idx) {
            if (mono[idx] != 0u) ink_bytes++;
        }
        assert(ink_bytes > 50u);
        gem_v_clswk(vctx, h);
        free(mono);
    }

    /* Backend 3: Binary 0xFFFF v400 .GEM Metafile */
    {
        uint8_t *mbuf = (uint8_t *)calloc(65536u, 1u);
        size_t mlen = 0u;
        work_in[0] = VDI_DEV_METAFILE_GEM;
        h = gem_v_opnwk(vctx, work_in, &h, work_out);
        assert(h > 0);
        assert(gem_vdi_attach_stream(vctx, h, mbuf, 65536u, NULL, NULL, 320u, 200u) == GEM_VDI_OK);
        assert(gem_gsx_metacog_render_vdi(vctx, vdi_dispatch_adapter, h, &st, &rep, probs, bucks, 5u, rect, 0u) == GEM_GSX_OK);
        assert(gem_vdi_get_stream_len(vctx, h, &mlen) == GEM_VDI_OK);
        gem_v_clswk(vctx, h);
        mlen += 2u; /* 0xFFFF EOF word written on close */
        assert(mlen > 100u && mbuf[0] == 0xFFu && mbuf[1] == 0xFFu);
        assert(mbuf[mlen - 2u] == 0xFFu && mbuf[mlen - 1u] == 0xFFu);
        free(mbuf);
    }

    /* Backend 4: Lossless SVG 1.1 Stream (zero <ellipse>) */
    {
        uint8_t *sbuf = (uint8_t *)calloc(65536u, 1u);
        size_t slen = 0u;
        work_in[0] = VDI_DEV_SVG_VECTOR;
        h = gem_v_opnwk(vctx, work_in, &h, work_out);
        assert(h > 0);
        assert(gem_vdi_attach_stream(vctx, h, sbuf, 65536u, NULL, NULL, 320u, 200u) == GEM_VDI_OK);
        assert(gem_gsx_metacog_render_vdi(vctx, vdi_dispatch_adapter, h, &st, &rep, probs, bucks, 5u, rect, 0u) == GEM_GSX_OK);
        assert(gem_vdi_get_stream_len(vctx, h, &slen) == GEM_VDI_OK);
        gem_v_clswk(vctx, h);
        slen = strlen((const char *)sbuf);
        assert(slen > 200u && slen < 65535u);
        assert(strstr((const char *)sbuf, "<svg") != NULL);
        assert(strstr((const char *)sbuf, "</svg>") != NULL);
        assert(strstr((const char *)sbuf, "<ellipse") == NULL);
        free(sbuf);
    }

    free(vctx);
}

int main(void) {
    test_gsx_math_primitives();
    test_episode_gate_and_valuator_lock();
    test_4backend_vdi_render();
    printf("[PASS] test_gem_gsx_metacog: all C99 freestanding + 4-backend VDI + ASan/UBSan checks OK.\n");
    return 0;
}
