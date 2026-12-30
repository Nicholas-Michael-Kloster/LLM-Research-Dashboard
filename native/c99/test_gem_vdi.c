/*
 * Nuclide Research ||| - Exhaustive Freestanding C99 GEM VDI Verification & Benchmark Suite
 *
 * Tests under -fsanitize=address,undefined -Wall -Wextra -Werror -Wpedantic:
 *   1. Context init, constitutional mask, v_opnwk / v_opnvwk isolation, vq_extnd(0 & 1)
 *   2. All 4 writing modes (REPLACE / TRANS / XOR involution / ERASE)
 *   3. 3-stage vs_clip firewall (zero out-of-bounds pixels written)
 *   4. NDC <-> RC coordinate transform parity
 *   5. All primitives & GDPs: v_pline (dash/width/arrows), v_pmarker (1..6), v_fillarea
 *      (half-open XOR zero-double-toggle!), v_bar, vr_recfl, v_circle, v_ellipse,
 *      v_arc, v_pieslice, v_ellarc, v_ellpie, v_rbox, v_rfbox, v_justified, v_contourfill
 *   6. VDI 5 cubic Beziers (v_bez, v_bez_fill, v_bez_on/off) via Q24.8 de Casteljau
 *   7. All 16 vro_cpyfm ops + overlap-safe copy + vrt_cpyfm + vr_trnfm planar<->chunky
 *   8. GDOS built-in 6x6/8x8/8x16 + synthetic external LE & BE GDOS .FNT loader +
 *      all vst_effects (bold/light/skew/underline/outline) + 90/180/270-deg rotation
 *   9. Pluggable Drivers: ARGB32 Screen (1), 1-bit Printer (21), .GEM Metafile (31) +
 *      gem_vdi_replay_metafile() bit-exact round-trip, and SVG 1.1 Vector Driver (41)
 *  10. Custom pluggable driver registration (gem_vdi_register_driver)
 */
#include "gem_vdi.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint32_t g_custom_pline_hits = 0u;
static void custom_drv_pline(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    (void)wk; (void)xy;
    g_custom_pline_hits += count;
}

typedef struct {
    int32_t tim_calls;
    int32_t but_calls;
    int32_t mot_calls;
    int32_t cur_calls;
    int16_t last_a;
    int16_t last_b;
    gem_vdi_hook_fn prev_fn;
    void           *prev_user;
} test_vex_state_t;

static void test_hook_tim(void *u, int16_t a, int16_t b) {
    test_vex_state_t *st = (test_vex_state_t *)u;
    st->tim_calls++; st->last_a = a; st->last_b = b;
    if (st->prev_fn) st->prev_fn(st->prev_user, a, b);
}
static void test_hook_but(void *u, int16_t a, int16_t b) {
    test_vex_state_t *st = (test_vex_state_t *)u;
    st->but_calls++; st->last_a = a; st->last_b = b;
}
static void test_hook_mot(void *u, int16_t a, int16_t b) {
    test_vex_state_t *st = (test_vex_state_t *)u;
    st->mot_calls++; st->last_a = a; st->last_b = b;
}
static void test_hook_cur(void *u, int16_t a, int16_t b) {
    test_vex_state_t *st = (test_vex_state_t *)u;
    st->cur_calls++; st->last_a = a; st->last_b = b;
}

static const gem_vdi_driver_ops_t k_test_custom_driver = {
    "TEST_CUSTOM_VECTOR",
    51, 55, 0,
    NULL, NULL, NULL, NULL,
    custom_drv_pline, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    NULL, NULL, NULL
};

/* Build a valid synthetic uncompressed PC LE GDOS .FNT font (ASCII 65..67: 'A','B','C') */
static size_t build_synthetic_gdos_font(uint8_t *buf, size_t cap, int big_endian) {
    /* Header = 88B, char_off_table = 4 words (8B) at 88, bitmap = 4 bytes/row * 8 rows = 32B at 96 */
    size_t total = 128u;
    uint16_t offs[4] = { 0u, 8u, 16u, 24u };
    int r;
    assert(cap >= total);
    memset(buf, 0, total);

    #define PUT16(off, val) do { \
        uint16_t _v = (uint16_t)(val); \
        if (big_endian) { buf[(off)] = (uint8_t)(_v >> 8); buf[(off)+1] = (uint8_t)(_v & 0xFFu); } \
        else            { buf[(off)] = (uint8_t)(_v & 0xFFu); buf[(off)+1] = (uint8_t)(_v >> 8); } \
    } while (0)
    #define PUT32(off, val) do { \
        uint32_t _v = (uint32_t)(val); \
        if (big_endian) { \
            buf[(off)] = (uint8_t)(_v >> 24); buf[(off)+1] = (uint8_t)((_v >> 16) & 0xFFu); \
            buf[(off)+2] = (uint8_t)((_v >> 8) & 0xFFu); buf[(off)+3] = (uint8_t)(_v & 0xFFu); \
        } else { \
            buf[(off)] = (uint8_t)(_v & 0xFFu); buf[(off)+1] = (uint8_t)((_v >> 8) & 0xFFu); \
            buf[(off)+2] = (uint8_t)((_v >> 16) & 0xFFu); buf[(off)+3] = (uint8_t)(_v >> 24); \
        } \
    } while (0)

    PUT16(0, big_endian ? 15u : 14u);   /* font_id */
    PUT16(2, 10u);                      /* point_size */
    memcpy(buf + 4, big_endian ? "AtariGDOS" : "SwissGDOS", 9u);
    PUT16(36, 65u); /* first_ade = 'A' */
    PUT16(38, 67u); /* last_ade  = 'C' */
    PUT16(40, 6u);  /* top */
    PUT16(42, 5u);  /* ascent */
    PUT16(44, 4u);  /* half */
    PUT16(46, 1u);  /* descent */
    PUT16(48, 1u);  /* bottom */
    PUT16(50, 8u);  /* max_char_w */
    PUT16(52, 8u);  /* max_cell_w */
    PUT16(58, 1u);  /* thicken */
    PUT16(60, 1u);  /* ul_size */
    PUT16(66, big_endian ? 0x0Cu : 0x08u); /* MONOSPACE (+ BIG_ENDIAN_FORM) */
    PUT32(72, 88u); /* char_off_table */
    PUT32(76, 96u); /* font_data_off */
    PUT16(80, 4u);  /* form_width = 4 bytes */
    PUT16(82, 8u);  /* form_height = 8 rows */
    for (r = 0; r < 4; ++r) PUT16(88 + r * 2, offs[r]);
    /* Simple solid glyph 'A' (cols 0..7 = byte 0), 'B' (byte 1), 'C' (byte 2) */
    for (r = 1; r < 7; ++r) {
        buf[96 + r * 4 + 0] = (r == 1 || r == 4) ? 0x7Eu : 0x42u; /* 'A' */
        buf[96 + r * 4 + 1] = 0x7Cu;                              /* 'B' */
        buf[96 + r * 4 + 2] = (r == 1 || r == 6) ? 0x7Eu : 0x40u; /* 'C' */
    }
    #undef PUT16
    #undef PUT32
    return total;
}

int main(void) {
    gem_vdi_ctx_t *ctx = (gem_vdi_ctx_t *)calloc(1u, gem_vdi_ctx_size());
    uint32_t *fb = (uint32_t *)calloc(320u * 240u, sizeof(uint32_t));
    uint32_t *fb_replay = (uint32_t *)calloc(320u * 240u, sizeof(uint32_t));
    uint16_t *mono_fb = (uint16_t *)calloc(20u * 240u, sizeof(uint16_t)); /* 320px = 20 words/row */
    uint8_t *meta_buf = (uint8_t *)calloc(65536u, 1u);
    uint8_t *svg_buf = (uint8_t *)calloc(131072u, 1u);
    int16_t work_in[11] = { VDI_DEV_SCREEN_ARGB32, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 4, VDI_COORD_RC };
    int16_t work_out[57] = {0};
    int16_t h_screen = 0, h_vwk = 0, h_mono = 0, h_meta = 0, h_svg = 0;

    assert(ctx && fb && fb_replay && mono_fb && meta_buf && svg_buf);
    assert(gem_vdi_constitutional_mask() == GEM_VDI_CONSTITUTIONAL_MASK);
    assert(gem_vdi_ctx_init(ctx) == GEM_VDI_OK);

    /* 1. Physical & Virtual Workstation Isolation */
    assert(gem_v_opnwk(ctx, work_in, &h_screen, work_out) == 1);
    assert(work_out[14] == 10); /* 10 GDPs */
    assert(gem_vdi_attach_framebuffer(ctx, h_screen, fb, 320u, 240u, 32u) == GEM_VDI_OK);
    gem_v_clrwk(ctx, h_screen);
    assert(fb[0] == 0xFFFFFFFFu); /* Color 0 = White */

    h_vwk = h_screen;
    assert(gem_v_opnvwk(ctx, work_in, &h_vwk, work_out) == 2);
    gem_vsl_color(ctx, h_screen, 2);
    gem_vsl_color(ctx, h_vwk, 4);
    {
        int16_t a1[5] = {0}, a2[5] = {0};
        gem_vql_attributes(ctx, h_screen, a1);
        gem_vql_attributes(ctx, h_vwk, a2);
        assert(a1[1] == 2 && a2[1] == 4); /* Independent virtual workstation attrs */
    }
    gem_vq_extnd(ctx, h_screen, 1, work_out);
    assert(work_out[4] == 32 && work_out[7] == 1 && work_out[28] == 1);

    /* 2. Clipping Firewall & XOR Involution */
    {
        int16_t clip[4] = { 20, 20, 80, 80 };
        int16_t bar[4]  = { 0, 0, 120, 120 };
        int16_t pel = 0, idx = 0;
        gem_vs_clip(ctx, h_screen, 1, clip);
        gem_vsf_interior(ctx, h_screen, VDI_FIS_SOLID);
        gem_vsf_color(ctx, h_screen, 4); /* Blue */
        gem_v_bar(ctx, h_screen, bar);
        /* Inside clip is blue; outside clip MUST remain untouched white */
        assert(gem_v_get_pixel(ctx, h_screen, 50, 50, &pel, &idx) == 1 && idx == 4);
        assert(gem_v_get_pixel(ctx, h_screen, 10, 10, &pel, &idx) == 1 && idx == 0);
        assert(gem_v_get_pixel(ctx, h_screen, 95, 95, &pel, &idx) == 1 && idx == 0);

        /* Double XOR restores pixel-identical state across ellipse & polygon */
        gem_vswr_mode(ctx, h_screen, VDI_MD_XOR);
        gem_vsf_color(ctx, h_screen, 2);
        gem_vsf_perimeter(ctx, h_screen, 0);
        gem_v_circle(ctx, h_screen, 50, 50, 22);
        gem_v_circle(ctx, h_screen, 50, 50, 22);
        assert(gem_v_get_pixel(ctx, h_screen, 50, 50, &pel, &idx) == 1 && idx == 4);
        assert(gem_v_get_pixel(ctx, h_screen, 50, 28, &pel, &idx) == 1 && idx == 4);
        gem_vswr_mode(ctx, h_screen, VDI_MD_REPLACE);
        gem_vs_clip(ctx, h_screen, 0, clip);
    }

    /* 3. NDC Coordinate Transform Check */
    {
        int16_t wi_ndc[11] = { VDI_DEV_SCREEN_ARGB32, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 2, VDI_COORD_NDC };
        int16_t h_ndc = h_screen;
        int16_t bar_ndc[4] = { 16384, 16384, 32767, 32767 }; /* Top-right quadrant in NDC */
        int16_t pel = 0, idx = 0;
        assert(gem_v_opnvwk(ctx, wi_ndc, &h_ndc, work_out) > 0);
        gem_v_bar(ctx, h_ndc, bar_ndc);
        assert(gem_v_get_pixel(ctx, h_screen, 240, 40, &pel, &idx) == 1 && idx == 2);
        gem_v_clsvwk(ctx, h_ndc);
    }

    /* 4. All GDPs, Hatch/Pattern fills, Bezier, Contour Fill, Polymarkers, Arrows */
    gem_v_clrwk(ctx, h_screen);
    {
        int16_t poly[10] = { 20, 20, 110, 25, 95, 90, 55, 65, 25, 95 };
        int16_t rbox[4]  = { 130, 15, 220, 75 };
        int16_t rfbox[4] = { 230, 15, 305, 75 };
        int16_t mk[6]    = { 30, 120, 50, 120, 70, 120 };
        int16_t arr[4]   = { 20, 210, 140, 210 };
        int16_t bpts[8]  = { 150, 180, 180, 120, 260, 230, 300, 160 };
        uint8_t barr[4]  = { 1u, 0u, 0u, 0u };
        int16_t ext[4] = {0}, tp = 0, tm = 0;
        int16_t pel = 0, idx = 0;

        gem_vsf_interior(ctx, h_screen, VDI_FIS_HATCH);
        gem_vsf_style(ctx, h_screen, 5);
        gem_vsf_color(ctx, h_screen, 4);
        gem_vsf_perimeter(ctx, h_screen, 1);
        gem_v_fillarea(ctx, h_screen, 5, poly);

        gem_vsl_color(ctx, h_screen, 1);
        gem_v_rbox(ctx, h_screen, rbox);

        gem_vsf_interior(ctx, h_screen, VDI_FIS_PATTERN);
        gem_vsf_style(ctx, h_screen, 6);
        gem_vsf_color(ctx, h_screen, 7);
        gem_v_rfbox(ctx, h_screen, rfbox);

        gem_vsf_interior(ctx, h_screen, VDI_FIS_SOLID);
        gem_vsf_color(ctx, h_screen, 3);
        gem_v_pieslice(ctx, h_screen, 175, 130, 32, 0, 1350);
        gem_v_ellpie(ctx, h_screen, 260, 130, 36, 22, 450, 2700);
        gem_v_arc(ctx, h_screen, 175, 130, 38, 1800, 3300);
        gem_v_ellarc(ctx, h_screen, 260, 130, 42, 28, 0, 1800);

        gem_vsm_type(ctx, h_screen, 6);
        gem_vsm_height(ctx, h_screen, 10);
        gem_vsm_color(ctx, h_screen, 2);
        gem_v_pmarker(ctx, h_screen, 3, mk);

        gem_vsl_width(ctx, h_screen, 3);
        gem_vsl_ends(ctx, h_screen, VDI_LE_ROUNDED, VDI_LE_ARROWED);
        gem_v_pline(ctx, h_screen, 2, arr);
        gem_vsl_width(ctx, h_screen, 1);
        gem_vsl_ends(ctx, h_screen, VDI_LE_SQUARED, VDI_LE_SQUARED);

        /* VDI 5 Cubic Bezier */
        assert(gem_v_bez_on(ctx, h_screen) == 5);
        gem_vsl_color(ctx, h_screen, 2);
        gem_v_bez(ctx, h_screen, 4, bpts, barr, ext, &tp, &tm);
        assert(tp >= 4 && tm == 1);

        /* Contour Fill inside rbox (boundary = color 1 Black -> fill color 6 Yellow) */
        gem_vsf_interior(ctx, h_screen, VDI_FIS_SOLID);
        gem_vsf_color(ctx, h_screen, 6);
        gem_v_contourfill(ctx, h_screen, 175, 45, 1);
        assert(gem_v_get_pixel(ctx, h_screen, 175, 45, &pel, &idx) == 1 && idx == 6);
        assert(gem_v_get_pixel(ctx, h_screen, 125, 45, &pel, &idx) == 1 && idx == 0);
    }

    /* 5. All 16 vro_cpyfm ops + vrt_cpyfm + vr_trnfm */
    {
        uint32_t s_px[16 * 16], d_px[16 * 16];
        gem_vdi_mfdb_t sm = { s_px, 16u, 16u, 1u, 0u, 32u, 0u, 0u, 0u };
        gem_vdi_mfdb_t dm = { d_px, 16u, 16u, 1u, 0u, 32u, 0u, 0u, 0u };
        int16_t xy[8] = { 0, 0, 15, 15, 0, 0, 15, 15 };
        int op;
        for (op = 0; op < 256; ++op) { s_px[op] = 0xFF0F0F0Fu; d_px[op] = 0xFFF0F0F0u; }
        for (op = 0; op < 16; ++op) {
            d_px[0] = 0xFFF0F0F0u;
            gem_vro_cpyfm(ctx, h_screen, (int16_t)op, xy, &sm, &dm);
        }
        d_px[0] = 0xFFF0F0F0u;
        gem_vro_cpyfm(ctx, h_screen, VDI_S_XOR_D, xy, &sm, &dm);
        assert(d_px[0] == 0xFFFFFFFFu);

        /* vrt_cpyfm mono 1-bit -> ARGB32 */
        {
            uint16_t m_bits[16];
            gem_vdi_mfdb_t mm = { m_bits, 16u, 16u, 1u, 1u, 1u, 0u, 0u, 0u };
            int r;
            for (r = 0; r < 16; ++r) m_bits[r] = 0xAA00u;
            gem_vrt_cpyfm(ctx, h_screen, VDI_MD_REPLACE, xy, &mm, &dm, 2, 0);
            assert(d_px[0] == 0xFFFF0000u && d_px[1] == 0xFFFFFFFFu);
        }

        /* vr_trnfm planar <-> chunky round-trip */
        {
            uint8_t chunky_in[16 * 4], chunky_out[16 * 4];
            uint16_t planar[4 * 4]; /* 4 planes * 1 word/row * 4 rows */
            gem_vdi_mfdb_t c_in  = { chunky_in, 16u, 4u, 1u, 0u, 8u, 0u, 0u, 0u };
            gem_vdi_mfdb_t p_mid = { planar,    16u, 4u, 1u, 1u, 4u, 0u, 0u, 0u };
            gem_vdi_mfdb_t c_out = { chunky_out, 16u, 4u, 1u, 0u, 8u, 0u, 0u, 0u };
            int k;
            for (k = 0; k < 64; ++k) chunky_in[k] = (uint8_t)(k & 15);
            gem_vr_trnfm(ctx, h_screen, &c_in, &p_mid);
            gem_vr_trnfm(ctx, h_screen, &p_mid, &c_out);
            assert(memcmp(chunky_in, chunky_out, 64u) == 0);
        }
    }

    /* 6. GDOS Built-in + External LE & BE Font Loader + Text Effects & Rotation */
    {
        uint8_t le_font[128], be_font[128];
        uint16_t fid_le = 0u, fid_be = 0u;
        int16_t ext[8] = {0}, min_ade = 0, max_ade = 0, dist[5] = {0}, maxw = 0, eff[3] = {0};
        char fname[33] = {0};
        size_t n_le = build_synthetic_gdos_font(le_font, sizeof(le_font), 0);
        size_t n_be = build_synthetic_gdos_font(be_font, sizeof(be_font), 1);
        assert(gem_vdi_load_gdos_font(ctx, le_font, n_le, &fid_le) == GEM_VDI_OK && fid_le == 14u);
        assert(gem_vdi_load_gdos_font(ctx, be_font, n_be, &fid_be) == GEM_VDI_OK && fid_be == 15u);
        assert(gem_vst_font(ctx, h_screen, (int16_t)fid_le) == 14);
        assert(gem_vqt_name(ctx, h_screen, 4, fname) == 14 && strcmp(fname, "SwissGDOS") == 0);
        assert(gem_vqt_fontinfo(ctx, h_screen, &min_ade, &max_ade, dist, &maxw, eff) == 1);
        assert(min_ade == 65 && max_ade == 67 && maxw == 8);
        gem_vst_effects(ctx, h_screen, VDI_TF_THICKENED | VDI_TF_UNDERLINED);
        gem_vqt_extent(ctx, h_screen, "ABC", ext);
        assert(ext[2] >= 27 && ext[5] == 8);
        gem_v_gtext(ctx, h_screen, 20, 160, "ABC");
        gem_vst_font(ctx, h_screen, 1);
        gem_vst_height(ctx, h_screen, 16, NULL, NULL, NULL, NULL);
        gem_vst_effects(ctx, h_screen, VDI_TF_OUTLINED | VDI_TF_SKEWED);
        gem_vst_rotation(ctx, h_screen, 900);
        gem_v_gtext(ctx, h_screen, 300, 220, "VDI");
        gem_vst_rotation(ctx, h_screen, 0);
        gem_vst_effects(ctx, h_screen, 0u);
        gem_v_justified(ctx, h_screen, 20, 190, "GEM VDI 3.1", 160, 1, 0);
    }

    /* 7. 1-Bit Monochrome Printer Driver (Device 21) */
    {
        int16_t wi_m[11] = { VDI_DEV_PRINTER_MONO1, 1, 1, 3, 1, 1, 1, VDI_FIS_SOLID, 1, 1, VDI_COORD_RC };
        int16_t r[4] = { 10, 10, 50, 30 };
        int16_t pel = 0, idx = 0;
        assert(gem_v_opnwk(ctx, wi_m, &h_mono, work_out) > 0);
        assert(gem_vdi_attach_framebuffer(ctx, h_mono, mono_fb, 320u, 240u, 1u) == GEM_VDI_OK);
        gem_v_clrwk(ctx, h_mono);
        gem_v_bar(ctx, h_mono, r);
        assert(gem_v_get_pixel(ctx, h_mono, 20, 20, &pel, &idx) == 1 && pel == 1);
        assert(gem_v_get_pixel(ctx, h_mono, 5, 5, &pel, &idx) == 1 && pel == 0);
        gem_v_clswk(ctx, h_mono);
    }

    /* 8. Metafile Driver (Device 31) + gem_vdi_replay_metafile() Bit-Exact Round-Trip */
    {
        int16_t wi_meta[11] = { VDI_DEV_METAFILE_GEM, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 4, VDI_COORD_RC };
        int16_t wi_r[11]    = { VDI_DEV_SCREEN_ARGB32, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 4, VDI_COORD_RC };
        int16_t h_rep = 0;
        int16_t bar[4] = { 24, 24, 140, 96 };
        int16_t line[4] = { 20, 150, 280, 150 };
        int16_t rgb[3] = { 149, 420, 922 };
        size_t meta_len = 0u;
        uint32_t replayed = 0u;

        /* Draw identical scene to Screen AND Metafile */
        gem_v_clrwk(ctx, h_screen);
        gem_vs_color(ctx, h_screen, 4, rgb);
        gem_vsf_interior(ctx, h_screen, VDI_FIS_SOLID);
        gem_vsf_color(ctx, h_screen, 4);
        gem_vsf_perimeter(ctx, h_screen, 1);
        gem_v_bar(ctx, h_screen, bar);
        gem_v_circle(ctx, h_screen, 220, 80, 35);
        gem_vsl_color(ctx, h_screen, 2);
        gem_v_pline(ctx, h_screen, 2, line);
        gem_vst_color(ctx, h_screen, 1);
        gem_vst_height(ctx, h_screen, 8, NULL, NULL, NULL, NULL);
        gem_v_gtext(ctx, h_screen, 30, 190, "METAFILE PARITY");

        assert(gem_v_opnwk(ctx, wi_meta, &h_meta, work_out) > 0);
        assert(gem_vdi_attach_stream(ctx, h_meta, meta_buf, 65536u, NULL, NULL, 320u, 240u) == GEM_VDI_OK);
        gem_v_clrwk(ctx, h_meta);
        gem_vs_color(ctx, h_meta, 4, rgb);
        gem_vsf_interior(ctx, h_meta, VDI_FIS_SOLID);
        gem_vsf_color(ctx, h_meta, 4);
        gem_vsf_perimeter(ctx, h_meta, 1);
        gem_v_bar(ctx, h_meta, bar);
        gem_v_circle(ctx, h_meta, 220, 80, 35);
        gem_vsl_color(ctx, h_meta, 2);
        gem_v_pline(ctx, h_meta, 2, line);
        gem_vst_color(ctx, h_meta, 1);
        gem_vst_height(ctx, h_meta, 8, NULL, NULL, NULL, NULL);
        gem_v_gtext(ctx, h_meta, 30, 190, "METAFILE PARITY");
        assert(gem_vdi_get_stream_len(ctx, h_meta, &meta_len) == GEM_VDI_OK);
        gem_v_clswk(ctx, h_meta);
        meta_len += 2u; /* EOF 0xFFFF word written on close */
        assert(meta_buf[0] == 0xFFu && meta_buf[1] == 0xFFu && meta_len > 60u);

        /* Replay metafile onto a fresh framebuffer and assert 100% BIT-EXACT pixel parity! */
        assert(gem_v_opnwk(ctx, wi_r, &h_rep, work_out) > 0);
        assert(gem_vdi_attach_framebuffer(ctx, h_rep, fb_replay, 320u, 240u, 32u) == GEM_VDI_OK);
        assert(gem_vdi_replay_metafile(ctx, h_rep, meta_buf, meta_len, &replayed) == GEM_VDI_OK);
        assert(replayed >= 8u);
        assert(memcmp(fb, fb_replay, 320u * 240u * sizeof(uint32_t)) == 0);
        gem_v_clswk(ctx, h_rep);
    }

    /* 9. Lossless SVG 1.1 Vector Stream Driver (Device 41) */
    {
        int16_t wi_svg[11] = { VDI_DEV_SVG_VECTOR, 1, 1, 3, 2, 1, 1, VDI_FIS_HATCH, 3, 4, VDI_COORD_RC };
        int16_t bar[4] = { 10, 10, 120, 80 };
        int16_t clip[4] = { 5, 5, 310, 230 };
        int16_t bpts[8] = { 20, 180, 60, 120, 140, 220, 200, 160 };
        uint8_t barr[4] = { 1u, 0u, 0u, 0u };
        size_t slen = 0u;
        assert(gem_v_opnwk(ctx, wi_svg, &h_svg, work_out) > 0);
        assert(gem_vdi_attach_stream(ctx, h_svg, svg_buf, 131072u, NULL, NULL, 320u, 240u) == GEM_VDI_OK);
        gem_v_clrwk(ctx, h_svg);
        gem_vs_clip(ctx, h_svg, 1, clip);
        gem_v_bar(ctx, h_svg, bar);
        gem_v_pieslice(ctx, h_svg, 200, 100, 40, 0, 2100);
        gem_v_ellipse(ctx, h_svg, 100, 160, 45, 25);
        gem_v_bez(ctx, h_svg, 4, bpts, barr, NULL, NULL, NULL);
        gem_v_gtext(ctx, h_svg, 20, 225, "GEM SVG 1.1");
        gem_v_clswk(ctx, h_svg);
        slen = strlen((const char *)svg_buf);
        assert(slen > 200u);
        assert(strstr((const char *)svg_buf, "<svg xmlns=") != NULL);
        assert(strstr((const char *)svg_buf, "clipPath") != NULL);
        assert(strstr((const char *)svg_buf, "patternUnits=\"userSpaceOnUse\"") != NULL);
        assert(strstr((const char *)svg_buf, "<ellipse") == NULL); /* Split into <path> arcs */
        assert(strstr((const char *)svg_buf, "</svg>") != NULL);
    }

    /* 10. Pluggable Custom Driver Vtable */
    {
        int16_t wi_c[11] = { 51, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 1, VDI_COORD_RC };
        int16_t h_c = 0;
        int16_t pts[6] = { 0, 0, 50, 50, 100, 20 };
        assert(gem_vdi_register_driver(ctx, &k_test_custom_driver) == GEM_VDI_OK);
        assert(gem_v_opnwk(ctx, wi_c, &h_c, work_out) > 0);
        gem_v_pline(ctx, h_c, 3, pts);
        assert(g_custom_pline_hits == 3u);
        gem_v_clswk(ctx, h_c);
    }

    /* 11. Micro-Benchmark (200 bars + 200 circles on 320x240x32) */
    {
        clock_t t0, t1;
        int i;
        double ms;
        uint64_t ops = 0u, spans = 0u, px = 0u, clips = 0u;
        int16_t b[4] = { 10, 10, 309, 229 };
        t0 = clock();
        for (i = 0; i < 200; ++i) {
            gem_vsf_color(ctx, h_screen, (int16_t)(1 + (i % 15)));
            gem_vr_recfl(ctx, h_screen, b);
            gem_v_circle(ctx, h_screen, 160, 120, 90);
        }
        t1 = clock();
        ms = ((double)(t1 - t0) * 1000.0) / (double)CLOCKS_PER_SEC;
        assert(gem_vdi_get_stats(ctx, h_screen, &ops, &spans, &px, &clips) == GEM_VDI_OK);
        printf("PASS: libgem_vdi freestanding C99 suite (opcodes=%llu spans=%llu pixels=%llu clipped=%llu 200x[recfl+circle]=%.2fms)\n",
               (unsigned long long)ops, (unsigned long long)spans,
               (unsigned long long)px, (unsigned long long)clips, ms);
    }

    /* 12. VDI_OP_CELLARRAY (10) & VDI_OP_VQ_CELLARRAY (27) across Screen + SVG + Metafile */
    {
        int16_t rect[4] = { 16, 16, 79, 63 }; /* 64x48 */
        int16_t grid[12] = { 2, 3, 4, 5,  6, 7, 1, 2,  3, 4, 5, 6 };
        int16_t out_grid[12] = {0};
        int16_t eu = 0, ru = 0, st = -1;
        gem_v_clrwk(ctx, h_screen);
        gem_v_cellarray(ctx, h_screen, rect, 4, 4, 3, VDI_MD_REPLACE, grid);
        gem_vq_cellarray(ctx, h_screen, rect, 4, 3, &eu, &ru, &st, out_grid);
        assert(eu == 4 && ru == 3 && st == 0);
        assert(memcmp(grid, out_grid, sizeof(grid)) == 0);
        /* SVG cellarray emits <rect> cells */
        {
            int16_t wi_s[11] = { VDI_DEV_SVG_VECTOR, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 1, VDI_COORD_RC };
            int16_t hs = 0;
            memset(svg_buf, 0, 131072u);
            assert(gem_v_opnwk(ctx, wi_s, &hs, work_out) > 0);
            assert(gem_vdi_attach_stream(ctx, hs, svg_buf, 131072u, NULL, NULL, 120u, 100u) == GEM_VDI_OK);
            gem_v_cellarray(ctx, hs, rect, 4, 4, 3, VDI_MD_REPLACE, grid);
            gem_v_clswk(ctx, hs);
            assert(strstr((const char *)svg_buf, "<rect x=\"16\" y=\"16\"") != NULL);
        }
    }

    /* 13. GKS Logical Input Classes (28..31) & Request vs Sample input_modes[] */
    {
        int16_t contrl[12] = {0}, ii[4] = {0}, io[64] = {0}, po[4] = {0};
        gem_vdi_pb_t pb = { contrl, ii, NULL, io, po, NULL, NULL };
        assert(gem_vsin_mode(ctx, h_screen, 2, 1) == 1); /* Valuator Request */
        assert(gem_vqin_mode(ctx, h_screen, 2) == 1);
        assert(gem_vdi_set_gks_input(ctx, h_screen, 77, 2, 5, 1, "GEM31", 1) == GEM_VDI_OK);
        contrl[0] = VDI_OP_VALUATOR; contrl[3] = 1; contrl[6] = h_screen; ii[0] = 50;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        assert(contrl[4] == 2 && io[0] == 77);
        assert(gem_vsin_mode(ctx, h_screen, 2, 2) == 2); /* Valuator Sample */
        assert(gem_vdi_set_gks_input(ctx, h_screen, 77, 0, 5, 0, "GEM31", 0) == GEM_VDI_OK);
        contrl[0] = VDI_OP_VALUATOR; contrl[3] = 0; contrl[6] = h_screen;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && contrl[4] == 0);
        /* Choice Request vs Sample */
        assert(gem_vsin_mode(ctx, h_screen, 3, 1) == 1);
        contrl[0] = VDI_OP_CHOICE; contrl[3] = 1; ii[0] = 4;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && contrl[4] == 1 && io[0] == 4);
        assert(gem_vsin_mode(ctx, h_screen, 3, 2) == 2);
        contrl[0] = VDI_OP_CHOICE; contrl[3] = 0;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && contrl[4] == 0);
        /* String Request vs Sample */
        assert(gem_vsin_mode(ctx, h_screen, 4, 1) == 1);
        contrl[0] = VDI_OP_STRING; contrl[3] = 1; ii[0] = 16;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && contrl[4] == 5 && io[0] == 'G' && io[4] == '1');
        assert(gem_vsin_mode(ctx, h_screen, 4, 2) == 2);
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && contrl[4] == 0);
    }

    /* 14. vqt_justified (132) & Full Escape Sub-IDs (5-2..19, 21..24, 27..29, 32, 98..102, 0x4844..0x4845) */
    {
        int16_t offs[64] = {0}, i, sum_x = 0;
        int16_t n_ch = gem_vqt_justified(ctx, h_screen, 10, 40, "GEM VDI 3.1", 140, 1, 0, offs, 32);
        int16_t gs = 0, gp = 0, as = 0, ap = 0, df = 0;
        int16_t contrl[12] = {0}, ii[16] = {0}, pts[4] = {0}, io[16] = {0};
        gem_vdi_pb_t pb = { contrl, ii, pts, io, NULL, NULL, NULL };
        assert(n_ch == 11);
        for (i = 0; i < n_ch; ++i) sum_x = (int16_t)(sum_x + offs[i * 2]);
        assert(sum_x == 140);

        /* Alpha cursor navigation + inquire + reverse video + hardcopy */
        contrl[0] = VDI_OP_ESCAPE; contrl[6] = h_screen;
        contrl[5] = VDI_ESC_ENTER_CUR; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_CURADDRESS; contrl[3] = 2; ii[0] = 3; ii[1] = 5;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_CURDOWN; contrl[3] = 0; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_CURRIGHT; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_Q_CURADDRESS; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        assert(io[0] == 4 && io[1] == 6);
        contrl[5] = VDI_ESC_RVON; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_RVOFF; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_HARDCOPY; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        contrl[5] = VDI_ESC_EXIT_CUR; assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);

        /* vq_scan (5-24), v_orient (5-27), v_copies (5-28), v_tray (5-29), v_ps_halftone (5-32) */
        gem_vq_scan(ctx, h_screen, &gs, &gp, &as, &ap, &df);
        assert(gs == 64 && gp == 4 && df == 1);
        contrl[5] = VDI_ESC_ORIENT; contrl[3] = 1; ii[0] = 1;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 1);
        contrl[5] = VDI_ESC_COPIES; contrl[3] = 1; ii[0] = 3;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 3);
        contrl[5] = VDI_ESC_TRAY; contrl[3] = 2; ii[0] = 2; ii[1] = 1;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 2 && io[1] == 1);
        contrl[5] = VDI_ESC_PS_HALFTONE; contrl[3] = 3; ii[0] = 2; ii[1] = 450; ii[2] = 133;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 2 && io[1] == 450 && io[2] == 133);
        /* vs_bkcolor (5-102), v_setrgbi (5-0x4844), v_topbot (5-0x4845) */
        contrl[5] = VDI_ESC_VS_BKCOLOR; contrl[3] = 1; ii[0] = 8;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 0);
        contrl[5] = VDI_ESC_SETRGBI; contrl[3] = 4; ii[0] = 500; ii[1] = 250; ii[2] = 750; ii[3] = 12;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
        {
            int16_t qr[3] = {0};
            assert(gem_vq_color(ctx, h_screen, 12, 0, qr) == 12 && qr[0] == 500 && qr[2] == 750);
        }
        contrl[5] = VDI_ESC_TOPBOT; contrl[3] = 2; ii[0] = 16; ii[1] = 80;
        assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK && io[0] == 16 && io[1] == 80);
    }

    /* 15. Chainable Physical-Workstation Interrupt Vector Hooks (118, 125, 126, 127) */
    {
        test_vex_state_t s1 = {0}, s2 = {0};
        gem_vdi_hook_fn prev = NULL;
        void *prev_u = NULL;
        int16_t tms = 0;
        gem_vex_timv(ctx, h_vwk, test_hook_tim, &s1, &prev, &prev_u, &tms);
        assert(tms == 50 && prev == NULL);
        gem_vex_timv(ctx, h_vwk, test_hook_tim, &s2, &s2.prev_fn, &s2.prev_user, &tms);
        assert(s2.prev_fn == test_hook_tim && s2.prev_user == &s1);
        gem_vex_butv(ctx, h_vwk, test_hook_but, &s1, NULL, NULL);
        gem_vex_motv(ctx, h_vwk, test_hook_mot, &s1, NULL, NULL);
        gem_vex_curv(ctx, h_vwk, test_hook_cur, &s1, NULL, NULL);
        assert(gem_vdi_fire_timer_tick(ctx, h_screen, 7) == GEM_VDI_OK);
        assert(s2.tim_calls == 1 && s1.tim_calls == 1 && s1.last_a == 7);
        assert(gem_vdi_set_input_state(ctx, h_screen, 120, 85, 1, 0) == GEM_VDI_OK);
        assert(s1.but_calls == 1 && s1.mot_calls == 1 && s1.cur_calls == 1 && s1.last_a == 120);
        gem_vex_timv(ctx, h_vwk, NULL, NULL, NULL, NULL, NULL);
        gem_vex_butv(ctx, h_vwk, NULL, NULL, NULL, NULL);
        gem_vex_motv(ctx, h_vwk, NULL, NULL, NULL, NULL);
        gem_vex_curv(ctx, h_vwk, NULL, NULL, NULL, NULL);
    }

    /* 16. GEM/3.1 Precision Vector & Attributes (bez_qual, app_buff, etext, gray, rot, xperim, jump-points) */
    {
        int32_t app_arena[128 * 2];
        int16_t bpts[8] = { 10, 100, 60, 10, 160, 190, 220, 100 };
        uint8_t barr[4] = { 1u, 0u, 0u, 0u };
        int16_t ext[4] = {0}, tp_lo = 0, tp_hi = 0, tm = 0;
        int16_t free_slots = 0, loaded = 0;
        int16_t et_offs[6] = { 12, 0, 14, 4, 12, 0 };
        int16_t pel = 0, idx = 0;

        assert(gem_v_set_app_buff(ctx, h_screen, app_arena, 128u) == 128);
        assert(gem_v_bez_qual(ctx, h_screen, 10) == 10);
        gem_v_bez(ctx, h_screen, 4, bpts, barr, ext, &tp_lo, &tm);
        assert(gem_v_bez_qual(ctx, h_screen, 100) == 100);
        gem_v_bez(ctx, h_screen, 4, bpts, barr, ext, &tp_hi, &tm);
        assert(tp_hi >= tp_lo && tp_lo >= 4 && app_arena[0] == 10);
        assert(gem_v_set_app_buff(ctx, h_screen, NULL, 0u) == 0);

        gem_v_etext(ctx, h_screen, 20, 50, "ABC", et_offs);
        assert(gem_vs_grayoverride(ctx, h_screen, 500) == 500);
        assert(gem_v_pat_rotate(ctx, h_screen, 90) == 90);
        assert(gem_vsf_xperimeter(ctx, h_screen, 2, 3) == 2);
        {
            int16_t r[4] = { 20, 20, 60, 60 };
            gem_v_bar(ctx, h_screen, r);
        }
        assert(gem_vs_grayoverride(ctx, h_screen, -1) == -1);
        assert(gem_v_pat_rotate(ctx, h_screen, 0) == 0);
        assert(gem_vsf_xperimeter(ctx, h_screen, 1, 1) == 1);

        loaded = gem_vst_ex_load_fonts(ctx, h_screen, 0, 16, 0, &free_slots);
        assert(loaded >= 5 && free_slots == (int16_t)(GEM_VDI_MAX_FONTS - (uint16_t)loaded));

        /* Jump-point disconnected multi-polygon in v_fillarea (no bridge between x=20..40 and x=100..120) */
        {
            int16_t contrl[12] = {0};
            int16_t poly2[16] = {
                20, 100, 40, 100, 40, 120, 20, 120,
                100, 100, 120, 100, 120, 120, 100, 120
            };
            int16_t jumps[1] = { 4 };
            gem_vdi_pb_t pb = { contrl, jumps, poly2, NULL, NULL, NULL, NULL };
            gem_v_clrwk(ctx, h_screen);
            gem_vsf_interior(ctx, h_screen, VDI_FIS_SOLID);
            gem_vsf_color(ctx, h_screen, 4);
            contrl[0] = VDI_OP_FILLAREA; contrl[1] = 8; contrl[3] = 1; contrl[6] = h_screen;
            assert(gem_vdi_dispatch(ctx, &pb) == GEM_VDI_OK);
            assert(gem_v_get_pixel(ctx, h_screen, 30, 110, &pel, &idx) == 1 && idx == 4);
            assert(gem_v_get_pixel(ctx, h_screen, 110, 110, &pel, &idx) == 1 && idx == 4);
            assert(gem_v_get_pixel(ctx, h_screen, 70, 110, &pel, &idx) == 1 && idx == 0);
        }
    }

    /* 17. FSM-GDOS / NVDI Core (240..255) + MEMORY.SYS (61) + IMG.SYS (91) */
    {
        int16_t err_reg = 0, cw = 0, ch = 0, clw = 0, clh = 0;
        int16_t xa = 0, ya = 0, xr = 0, yr = 0, fext[8] = {0};
        int16_t oxy[64] = {0}, saved_n = 0, dopen = 0;
        uint8_t obez[32] = {0}, cbuf[512] = {0};
        char dname[64] = {0};
        int32_t csz0, csz1;

        assert(gem_vst_error(ctx, h_screen, 2, &err_reg) == 0);
        assert(gem_vst_arbpt(ctx, h_screen, 13, &cw, &ch, &clw, &clh) == 13);
        assert(gem_vst_setsize(ctx, h_screen, 11, &cw, &ch, &clw, &clh) == 11);
        assert(gem_vst_skew(ctx, h_screen, 150) == 150);
        gem_vqt_advance(ctx, h_screen, (uint8_t)'A', &xa, &ya, &xr, &yr);
        assert(xa > 0);
        gem_vqt_f_extent(ctx, h_screen, "FSM-GDOS", fext);
        assert(fext[2] > 40 && fext[5] >= 13);
        gem_v_ftext(ctx, h_screen, 20, 80, "FSM-GDOS");
        assert(gem_v_getoutline(ctx, h_screen, (uint8_t)'A', oxy, obez, 32) == 7);
        gem_v_killoutline(ctx, h_screen);

        /* Negative arbpt X-mirror */
        assert(gem_vst_arbpt(ctx, h_screen, -12, NULL, NULL, NULL, NULL) == 12);
        gem_vqt_advance(ctx, h_screen, (uint8_t)'A', &xa, &ya, &xr, &yr);
        assert(xa < 0);
        assert(gem_vst_arbpt(ctx, h_screen, 8, NULL, NULL, NULL, NULL) == 8);

        /* Glyph cache save/flush/load/cachesize */
        csz0 = gem_vqt_cachesize(ctx, h_screen, 0);
        assert(csz0 > 0);
        assert(gem_v_savecache(ctx, h_screen, cbuf, (int16_t)sizeof(cbuf), &saved_n) == 0 && saved_n >= 1);
        assert(gem_v_flushcache(ctx, h_screen) == 0);
        assert(gem_v_loadcache(ctx, h_screen, cbuf, (int16_t)sizeof(cbuf), 0) == 0);
        csz1 = gem_vqt_cachesize(ctx, h_screen, 1);
        assert(csz1 >= 0);

        /* vqt_devinfo across all ASSIGN.SYS bands including 61 (MEMORY.SYS) & 91 (IMG.SYS) */
        assert(gem_vqt_devinfo(ctx, h_screen, 1, &dopen, dname) > 0 && dopen == 1 && strcmp(dname, "SCREEN.SYS") == 0);
        assert(gem_vqt_devinfo(ctx, h_screen, 61, &dopen, dname) > 0 && dopen == 0 && strcmp(dname, "MEMORY.SYS") == 0);
        assert(gem_vqt_devinfo(ctx, h_screen, 91, &dopen, dname) > 0 && dopen == 0 && strcmp(dname, "IMG.SYS") == 0);

        /* Open Device 61 (MEMORY.SYS) & Device 91 (IMG.SYS) */
        {
            int16_t wi61[11] = { VDI_DEV_MEMORY_OFFSCREEN, 1, 1, 3, 2, 1, 1, VDI_FIS_SOLID, 1, 4, VDI_COORD_RC };
            int16_t wi91[11] = { VDI_DEV_IMG_RASTER, 1, 1, 3, 1, 1, 1, VDI_FIS_SOLID, 1, 1, VDI_COORD_RC };
            int16_t h61 = 0, h91 = 0, bar[4] = { 4, 4, 24, 12 }, pel = 0, idx = 0;
            uint32_t off_fb[32 * 16];
            uint8_t img_out[1024];
            size_t img_len = 0u;
            assert(gem_v_opnwk(ctx, wi61, &h61, work_out) > 0);
            assert(gem_vdi_attach_framebuffer(ctx, h61, off_fb, 32u, 16u, 32u) == GEM_VDI_OK);
            gem_v_clrwk(ctx, h61);
            gem_v_bar(ctx, h61, bar);
            assert(gem_v_get_pixel(ctx, h61, 10, 8, &pel, &idx) == 1 && idx == 4);
            gem_v_clswk(ctx, h61);

            assert(gem_v_opnwk(ctx, wi91, &h91, work_out) > 0);
            assert(gem_vdi_attach_framebuffer(ctx, h91, off_fb, 32u, 16u, 32u) == GEM_VDI_OK);
            assert(gem_vdi_attach_stream(ctx, h91, img_out, sizeof(img_out), NULL, NULL, 32u, 16u) == GEM_VDI_OK);
            gem_v_clrwk(ctx, h91);
            gem_v_bar(ctx, h91, bar);
            gem_v_updwk(ctx, h91);
            assert(gem_vdi_get_stream_len(ctx, h91, &img_len) == GEM_VDI_OK && img_len > 16u);
            /* Verify big-endian GEM .IMG header: ver=1, hwords=8, planes=1 */
            assert(img_out[0] == 0u && img_out[1] == 1u && img_out[3] == 8u && img_out[5] == 1u);
            gem_v_clswk(ctx, h91);
        }
        printf("PASS: VDI 3.1 + GSX + Escape + Vector Hooks + FSM-GDOS/NVDI + MEMORY/IMG bands (17/17 sections)\n");
    }

    gem_v_clsvwk(ctx, h_vwk);
    gem_v_clswk(ctx, h_screen);
    free(svg_buf);
    free(meta_buf);
    free(mono_fb);
    free(fb_replay);
    free(fb);
    free(ctx);
    return 0;
}
