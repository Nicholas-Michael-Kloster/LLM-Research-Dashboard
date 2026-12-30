/*
 * ASan/UBSan C99 verification harness for GEM Appendix A Charset LUTs,
 * Dual-Profile Canon, SVG Numeric Entities, Wombats 131->129 Aliasing,
 * and Clean-Room Built-In GDOS Font Strikes (International, Symbol 128, Wombats 129).
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "gem_vdi.h"
#include "gem_vdi_charset_fonts.h"

static uint32_t count_non_bg_pixels(const uint32_t *fb, size_t n, uint32_t bg) {
    uint32_t hits = 0u;
    size_t i;
    for (i = 0u; i < n; ++i) {
        if (fb[i] != bg) hits++;
    }
    return hits;
}

int main(void) {
    static gem_vdi_ctx_t ctx;
    static uint32_t fb[32 * 32];
    static uint8_t svg_buf[8192];
    int16_t win[11] = { 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 2 };
    int16_t wout[57];
    int16_t h_fb, h_svg;
    size_t svg_len = 0u;
    uint16_t code;
    uint32_t rendered_intl = 0u, rendered_sym = 0u, rendered_wom = 0u;

    assert(gem_vdi_ctx_init(&ctx) == GEM_VDI_OK);
    assert(gem_vdi_register_charset_fonts(&ctx) == GEM_VDI_OK);
    assert(gem_vdi_builtin_gdos_font_count() == 6u);

    /* 1. Verify Dual-Profile Canon edge cases in C99 LUTs */
    assert(gem_vdi_charset_for_font_id(2) == GEM_VDI_CHARSET_INTERNATIONAL);
    assert(gem_vdi_charset_for_font_id(128) == GEM_VDI_CHARSET_SYMBOL);
    assert(gem_vdi_charset_for_font_id(129) == GEM_VDI_CHARSET_WOMBATS);
    assert(gem_vdi_charset_for_font_id(131) == GEM_VDI_CHARSET_WOMBATS);

    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 200u, GEM_VDI_DIALECT_ARTLINE) == 0x00C5u);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 200u, GEM_VDI_DIALECT_VENTURA_PT2) == 0x00C2u);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 217u, GEM_VDI_DIALECT_VENTURA_PT2) == 0x00DFu);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 218u, GEM_VDI_DIALECT_VENTURA_PT2) == 0x00DFu);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 225u, GEM_VDI_DIALECT_VENTURA_PT2) == 0x00DFu);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 225u, GEM_VDI_DIALECT_ARTLINE) == 0x0000u);
    assert(gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, 197u, GEM_VDI_DIALECT_VENTURA_PT2) == 0x2014u);
    assert(gem_vdi_unicode_to_code(GEM_VDI_CHARSET_INTERNATIONAL, 0x00DFu, GEM_VDI_DIALECT_VENTURA_PT2) == 217);
    assert(gem_vdi_unicode_to_code(GEM_VDI_CHARSET_SYMBOL, 0x03C4u, GEM_VDI_DIALECT_VENTURA_PT2) == 116); /* tau */
    assert(gem_vdi_unicode_to_code(GEM_VDI_CHARSET_SYMBOL, 0x27E8u, GEM_VDI_DIALECT_VENTURA_PT2) == 225);
    assert(gem_vdi_unicode_to_code(GEM_VDI_CHARSET_WOMBATS, 0x2713u, GEM_VDI_DIALECT_VENTURA_PT2) == 51); /* check */
    assert(gem_vdi_unicode_to_code(GEM_VDI_CHARSET_WOMBATS, 0x2768u, GEM_VDI_DIALECT_VENTURA_PT2) == 129);

    /* 2. Rasterize every populated glyph across International, Symbol (128), Wombats (129 & 131 alias) */
    h_fb = gem_v_opnwk(&ctx, win, wout, NULL);
    assert(h_fb > 0);
    assert(gem_vdi_attach_framebuffer(&ctx, h_fb, fb, 32u, 32u, 32u) == GEM_VDI_OK);
    gem_vst_color(&ctx, h_fb, 1);
    gem_vst_height(&ctx, h_fb, 8, NULL, NULL, NULL, NULL);

    /* International 33..126, 128..218, 225 */
    assert(gem_vst_font(&ctx, h_fb, 1) == 1);
    for (code = 33u; code <= 225u; ++code) {
        uint16_t cp = gem_vdi_code_to_unicode(GEM_VDI_CHARSET_INTERNATIONAL, (uint8_t)code, GEM_VDI_DIALECT_VENTURA_PT2);
        char s[2];
        if (cp == 0u) continue;
        s[0] = (char)code;
        s[1] = '\0';
        gem_v_clrwk(&ctx, h_fb);
        gem_v_gtext(&ctx, h_fb, 4, 16, s);
        assert(count_non_bg_pixels(fb, 32u * 32u, fb[0]) > 0u);
        rendered_intl++;
    }
    assert(rendered_intl == 186u); /* 94 printable ASCII + 91 high + slot 225 */

    /* Symbol 128 */
    assert(gem_vst_font(&ctx, h_fb, 128) == 128);
    for (code = 33u; code <= 254u; ++code) {
        uint16_t cp = gem_vdi_code_to_unicode(GEM_VDI_CHARSET_SYMBOL, (uint8_t)code, GEM_VDI_DIALECT_VENTURA_PT2);
        char s[2];
        if (cp == 0u) continue;
        s[0] = (char)code;
        s[1] = '\0';
        gem_v_clrwk(&ctx, h_fb);
        gem_v_gtext(&ctx, h_fb, 4, 16, s);
        assert(count_non_bg_pixels(fb, 32u * 32u, fb[0]) > 0u);
        rendered_sym++;
    }
    assert(rendered_sym == 187u);

    /* Wombats via binary ID 129 and manual alias 131 */
    assert(gem_vst_font(&ctx, h_fb, 131) == 129);
    for (code = 33u; code <= 254u; ++code) {
        uint16_t cp = gem_vdi_code_to_unicode(GEM_VDI_CHARSET_WOMBATS, (uint8_t)code, GEM_VDI_DIALECT_VENTURA_PT2);
        char s[2];
        if (cp == 0u) continue;
        s[0] = (char)code;
        s[1] = '\0';
        gem_v_clrwk(&ctx, h_fb);
        gem_v_gtext(&ctx, h_fb, 4, 16, s);
        assert(count_non_bg_pixels(fb, 32u * 32u, fb[0]) > 0u);
        rendered_wom++;
    }
    assert(rendered_wom == 201u);

    /* Verify unloaded International ID (e.g. 2) never falls back to Symbol/Wombats */
    assert(gem_vst_font(&ctx, h_fb, 2) == 1);
    gem_v_clswk(&ctx, h_fb);

    /* 3. Verify SVG 1.1 driver emits XML numeric character references for all 3 charsets */
    win[0] = 41;
    h_svg = gem_v_opnwk(&ctx, win, wout, NULL);
    assert(h_svg > 0);
    assert(gem_vdi_attach_stream(&ctx, h_svg, svg_buf, sizeof(svg_buf) - 1u, NULL, NULL, 320u, 120u) == GEM_VDI_OK);
    {
        char intl_s[4] = { (char)130, (char)200, (char)225, '\0' }; /* e-acute, A-circumflex, sharp-s */
        char sym_s[4]  = { 't', (char)163, (char)229, '\0' };      /* tau, <=, sum */
        char wom_s[4]  = { '3', (char)129, (char)172, '\0' };      /* check, orn-lparen, circled-1 */
        gem_vst_font(&ctx, h_svg, 2);
        gem_v_gtext(&ctx, h_svg, 10, 20, intl_s);
        gem_vst_font(&ctx, h_svg, 128);
        gem_v_gtext(&ctx, h_svg, 10, 50, sym_s);
        gem_vst_font(&ctx, h_svg, 131);
        gem_v_gtext(&ctx, h_svg, 10, 80, wom_s);
    }
    assert(gem_vdi_get_stream_len(&ctx, h_svg, &svg_len) == GEM_VDI_OK);
    assert(svg_len > 0u);
    gem_v_clswk(&ctx, h_svg);
    svg_buf[sizeof(svg_buf) - 1u] = '\0';
    assert(strstr((const char *)svg_buf, "&#xe9;&#xc2;&#xdf;") != NULL);
    assert(strstr((const char *)svg_buf, "font-family=\"Symbol, serif\"") != NULL);
    assert(strstr((const char *)svg_buf, "&#x3c4;&#x2264;&#x2211;") != NULL);
    assert(strstr((const char *)svg_buf, "font-family=\"Zapf Dingbats, sans-serif\"") != NULL);
    assert(strstr((const char *)svg_buf, "&#x2713;&#x2768;&#x2460;") != NULL);
    assert(strstr((const char *)svg_buf, "</svg>") != NULL);

    printf(
        "PASS: gem_vdi_charset_fonts C99 suite (intl=%u sym=%u wom=%u total=%u glyphs, SVG entities verified)\n",
        rendered_intl, rendered_sym, rendered_wom, rendered_intl + rendered_sym + rendered_wom
    );
    return 0;
}
