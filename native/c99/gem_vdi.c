/*
 * Nuclide Research ||| - Unified Freestanding C99 Digital Research GEM VDI Engine
 *
 * Strictly freestanding C99: zero libc (nm -u == 0), zero libm, zero malloc/free,
 * zero global mutable state. Compiles cleanly under:
 *   gcc -std=c99 -O2 -ffreestanding -nostdlib -fno-tree-loop-distribute-patterns \
 *       -Wall -Wextra -Werror -Wpedantic
 */

#include "gem_vdi.h"
#include "gem_vdi_tables.h"

#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC push_options
#pragma GCC optimize("Os")
#endif

#if defined(__GNUC__) || defined(__clang__)
#define VDI_NOINLINE __attribute__((noinline))
#define VDI_COLD     __attribute__((noinline, cold))
#else
#define VDI_NOINLINE
#define VDI_COLD
#endif

/* =========================================================================
 * Freestanding Zero-Libc Memory, String & Integer Helpers
 * ========================================================================= */

static void vdi_memzero(void *dst, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    while (n > 0u && (((uintptr_t)p) & 7u) != 0u) {
        *p++ = 0u;
        n--;
    }
    uint64_t *w = (uint64_t *)p;
    while (n >= 8u) {
        *w++ = 0u;
        n -= 8u;
    }
    p = (uint8_t *)w;
    while (n > 0u) {
        *p++ = 0u;
        n--;
    }
}

static void vdi_memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if ((((uintptr_t)d | (uintptr_t)s) & 7u) == 0u) {
        uint64_t *dw = (uint64_t *)d;
        const uint64_t *sw = (const uint64_t *)s;
        while (n >= 8u) {
            *dw++ = *sw++;
            n -= 8u;
        }
        d = (uint8_t *)dw;
        s = (const uint8_t *)sw;
    }
    while (n > 0u) {
        *d++ = *s++;
        n--;
    }
}

static size_t vdi_strlen(const char *s) {
    size_t n = 0u;
    if (!s) {
        return 0u;
    }
    while (s[n] != '\0') {
        n++;
    }
    return n;
}

static uint16_t vdi_get_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint16_t vdi_get_be16(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | (uint16_t)p[1]);
}

static uint32_t vdi_get_le32(const uint8_t *p) {
    return (uint32_t)p[0] |
           ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) |
           ((uint32_t)p[3] << 24);
}

static uint32_t vdi_get_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) |
           ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) |
           (uint32_t)p[3];
}

static int16_t vdi_clamp_i16(int32_t v) {
    if (v < -32768) return -32768;
    if (v > 32767) return 32767;
    return (int16_t)v;
}

static int32_t vdi_abs32(int32_t v) {
    int64_t x = (int64_t)v;
    return (int32_t)(x < 0 ? -x : x);
}

static uint32_t vdi_isqrt64(uint64_t n) {
    uint64_t res = 0u;
    uint64_t bit = (uint64_t)1u << 62;
    while (bit > n) {
        bit >>= 2;
    }
    while (bit != 0u) {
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

/* Quarter-wave Q1.15 integer sine/cosine for tenths of a degree (0..3600) */
static int32_t vdi_norm_angle(int32_t a) {
    int32_t m = a % 3600;
    return (m < 0) ? (m + 3600) : m;
}

static int32_t vdi_sin_q15(int32_t tenth_deg) {
    int32_t a = vdi_norm_angle(tenth_deg);
    if (a <= 900)  return (int32_t)k_gem_vdi_sin_q15[a];
    if (a <= 1800) return (int32_t)k_gem_vdi_sin_q15[1800 - a];
    if (a <= 2700) return -(int32_t)k_gem_vdi_sin_q15[a - 1800];
    return -(int32_t)k_gem_vdi_sin_q15[3600 - a];
}

static int32_t vdi_cos_q15(int32_t tenth_deg) {
    return vdi_sin_q15(tenth_deg + 900);
}

static int32_t vdi_scale_q15(int32_t rad, int32_t q15) {
    int64_t prod = (int64_t)rad * (int64_t)q15;
    if (prod >= 0) {
        return (int32_t)((prod + 16383) / 32767);
    }
    return (int32_t)((prod - 16383) / 32767);
}

/* Exact 0..1000 RGB <-> 8-bit ARGB32 conversion (zero floating-point drift) */
static uint32_t vdi_rgb1000_to_argb(uint16_t r1000, uint16_t g1000, uint16_t b1000) {
    uint32_t r = ((uint32_t)(r1000 > 1000u ? 1000u : r1000) * 255u + 500u) / 1000u;
    uint32_t g = ((uint32_t)(g1000 > 1000u ? 1000u : g1000) * 255u + 500u) / 1000u;
    uint32_t b = ((uint32_t)(b1000 > 1000u ? 1000u : b1000) * 255u + 500u) / 1000u;
    return 0xFF000000u | (r << 16) | (g << 8) | b;
}

static uint16_t vdi_clamp_color(const gem_vdi_wk_t *wk, int16_t col) {
    (void)wk;
    if (col < 0) return 0u;
    if ((uint16_t)col >= GEM_VDI_MAX_COLORS) return (uint16_t)(GEM_VDI_MAX_COLORS - 1u);
    return (uint16_t)col;
}

/* =========================================================================
 * Stream Output Sink Helpers (Metafile / SVG)
 * ========================================================================= */

static VDI_COLD void vdi_stream_write(gem_vdi_wk_t *wk, const uint8_t *data, size_t len) {
    if (!wk || !data || len == 0u || wk->stream_overflow) {
        return;
    }
    if (wk->write_fn != NULL) {
        if (wk->write_fn(wk->write_user, data, len) != 0) {
            wk->stream_overflow = 1u;
            return;
        }
    }
    if (wk->stream_buf != NULL) {
        if (wk->stream_len + len > wk->stream_cap) {
            wk->stream_overflow = 1u;
            return;
        }
        vdi_memcpy(wk->stream_buf + wk->stream_len, data, len);
    }
    wk->stream_len += len;
}

static VDI_COLD void vdi_stream_puts(gem_vdi_wk_t *wk, const char *s) {
    vdi_stream_write(wk, (const uint8_t *)s, vdi_strlen(s));
}

static VDI_COLD void vdi_stream_put_i32(gem_vdi_wk_t *wk, int32_t v) {
    char tmp[16];
    char out[16];
    size_t n = 0u;
    size_t pos = 0u;
    uint64_t u;
    if (v < 0) {
        out[pos++] = '-';
        u = (uint64_t)(-(int64_t)v);
    } else {
        u = (uint64_t)v;
    }
    if (u == 0u) {
        tmp[n++] = '0';
    } else {
        while (u > 0u && n < sizeof(tmp)) {
            tmp[n++] = (char)('0' + (u % 10u));
            u /= 10u;
        }
    }
    while (n > 0u) {
        out[pos++] = tmp[--n];
    }
    vdi_stream_write(wk, (const uint8_t *)out, pos);
}

static VDI_COLD void vdi_stream_put_hex_rgb(gem_vdi_wk_t *wk, uint32_t argb) {
    static const char k_hex[17] = "0123456789abcdef";
    char s[7];
    s[0] = '#';
    s[1] = k_hex[(argb >> 20) & 0xFu];
    s[2] = k_hex[(argb >> 16) & 0xFu];
    s[3] = k_hex[(argb >> 12) & 0xFu];
    s[4] = k_hex[(argb >> 8) & 0xFu];
    s[5] = k_hex[(argb >> 4) & 0xFu];
    s[6] = k_hex[argb & 0xFu];
    vdi_stream_write(wk, (const uint8_t *)s, 7u);
}

static VDI_COLD void vdi_stream_put_xml_cp(gem_vdi_wk_t *wk, uint16_t cp) {
    static const char k_hex[17] = "0123456789abcdef";
    char s[9];
    uint8_t pos = 0u;
    s[pos++] = '&';
    s[pos++] = '#';
    s[pos++] = 'x';
    if (cp >= 0x1000u) s[pos++] = k_hex[(cp >> 12) & 0xFu];
    if (cp >= 0x0100u) s[pos++] = k_hex[(cp >> 8) & 0xFu];
    s[pos++] = k_hex[(cp >> 4) & 0xFu];
    s[pos++] = k_hex[cp & 0xFu];
    s[pos++] = ';';
    vdi_stream_write(wk, (const uint8_t *)s, (size_t)pos);
}

VDI_COLD uint8_t gem_vdi_charset_for_font_id(int16_t font_id) {
    if (font_id == (int16_t)GEM_VDI_FONT_ID_SYMBOL) return GEM_VDI_CHARSET_SYMBOL;
    if (font_id == (int16_t)GEM_VDI_FONT_ID_WOMBATS ||
        font_id == (int16_t)GEM_VDI_FONT_ID_WOMBATS_ALIAS) {
        return GEM_VDI_CHARSET_WOMBATS;
    }
    return GEM_VDI_CHARSET_INTERNATIONAL;
}

VDI_COLD uint16_t gem_vdi_code_to_unicode(uint8_t charset, uint8_t code, uint8_t dialect) {
    if (charset == GEM_VDI_CHARSET_INTERNATIONAL) {
        if (code >= 32u && code <= 126u) return (uint16_t)code;
        if (dialect == GEM_VDI_DIALECT_VENTURA_PT2) {
            if (code == 200u) return 0x00C2u;
            if (code == 225u) return 0x00DFu;
        }
        if (code >= 128u && code <= 218u) return k_gem_vdi_intl_hi[code - 128u];
        return 0u;
    }
    if (charset == GEM_VDI_CHARSET_SYMBOL) {
        if (code >= 33u && code <= 126u) return k_gem_vdi_sym_lo[code - 33u];
        if (code >= 161u && code <= 254u) return k_gem_vdi_sym_hi[code - 161u];
        return 0u;
    }
    if (charset == GEM_VDI_CHARSET_WOMBATS) {
        if (code >= 33u && code <= 126u) {
            static const uint8_t  k_ec[10] = { 37u, 42u, 43u, 72u, 108u, 110u, 115u, 116u, 117u, 119u };
            static const uint16_t k_eu[10] = { 0x260Eu, 0x261Bu, 0x261Eu, 0x2605u, 0x25CFu, 0x25A0u, 0x25B2u, 0x25BCu, 0x25C6u, 0x25D7u };
            uint8_t k;
            for (k = 0u; k < 10u; ++k) if (k_ec[k] == code) return k_eu[k];
            return (uint16_t)(0x2701u + (uint16_t)(code - 33u));
        }
        if (code >= 129u && code <= 142u) return (uint16_t)(0x2768u + (uint16_t)(code - 129u));
        if (code >= 161u && code <= 167u) return (uint16_t)(0x2761u + (uint16_t)(code - 161u));
        if (code >= 168u && code <= 171u) {
            static const uint16_t k_su[4] = { 0x2663u, 0x2666u, 0x2665u, 0x2660u };
            return k_su[code - 168u];
        }
        if (code >= 172u && code <= 181u) return (uint16_t)(0x2460u + (uint16_t)(code - 172u));
        if (code >= 182u && code <= 212u) return (uint16_t)(0x2776u + (uint16_t)(code - 182u));
        if (code >= 213u && code <= 215u) {
            static const uint16_t k_ar[3] = { 0x2192u, 0x2194u, 0x2195u };
            return k_ar[code - 213u];
        }
        if (code >= 216u && code <= 239u) return (uint16_t)(0x2798u + (uint16_t)(code - 216u));
        if (code >= 241u && code <= 254u) return (uint16_t)(0x27B1u + (uint16_t)(code - 241u));
    }
    return 0u;
}

VDI_COLD int16_t gem_vdi_unicode_to_code(uint8_t charset, uint16_t codepoint, uint8_t dialect) {
    uint16_t c;
    if (charset > GEM_VDI_CHARSET_WOMBATS || codepoint == 0u) return -1;
    if (charset == GEM_VDI_CHARSET_INTERNATIONAL) {
        if (codepoint == 0x00C2u) return 200;
        if (codepoint == 0x00C5u) return 143;
        if (codepoint == 0x00DFu) return 217;
    } else if (charset == GEM_VDI_CHARSET_SYMBOL) {
        if (codepoint == 0x27E8u) return 225;
        if (codepoint == 0x27E9u) return 241;
        if (codepoint == 0x00B7u) return 215;
        if (codepoint == 0x2206u) return 68;
        if (codepoint == 0x2126u) return 87;
    }
    for (c = 32u; c <= 255u; ++c) {
        if (gem_vdi_code_to_unicode(charset, (uint8_t)c, dialect) == codepoint) {
            return (int16_t)c;
        }
    }
    return -1;
}

static void vdi_stream_put_le16(gem_vdi_wk_t *wk, int16_t v) {
    uint16_t u = (uint16_t)v;
    uint8_t b[2];
    b[0] = (uint8_t)(u & 0xFFu);
    b[1] = (uint8_t)((u >> 8) & 0xFFu);
    vdi_stream_write(wk, b, 2u);
}

/* =========================================================================
 * Workstation Lookup, Clipping & Coordinate Normalization
 * ========================================================================= */

static gem_vdi_wk_t *vdi_get_wk(gem_vdi_ctx_t *ctx, int16_t handle) {
    if (!ctx || ctx->magic != GEM_VDI_ABI_MAGIC) {
        return NULL;
    }
    if (handle < 1 || (uint32_t)handle > GEM_VDI_MAX_WORKSTATIONS) {
        return NULL;
    }
    if (!ctx->wks[handle - 1].active) {
        return NULL;
    }
    return &ctx->wks[handle - 1];
}

static const gem_vdi_wk_t *vdi_get_wk_const(const gem_vdi_ctx_t *ctx, int16_t handle) {
    if (!ctx || ctx->magic != GEM_VDI_ABI_MAGIC) {
        return NULL;
    }
    if (handle < 1 || (uint32_t)handle > GEM_VDI_MAX_WORKSTATIONS) {
        return NULL;
    }
    if (!ctx->wks[handle - 1].active) {
        return NULL;
    }
    return &ctx->wks[handle - 1];
}

static void vdi_recompute_clip_eff(gem_vdi_wk_t *wk) {
    int32_t max_x = (wk->width > 0u) ? (int32_t)wk->width - 1 : 0;
    int32_t max_y = (wk->height > 0u) ? (int32_t)wk->height - 1 : 0;
    if (!wk->clip_on) {
        wk->clip_eff.x0 = 0;
        wk->clip_eff.y0 = 0;
        wk->clip_eff.x1 = max_x;
        wk->clip_eff.y1 = max_y;
        return;
    }
    {
        int32_t x0 = wk->clip_user.x0 < wk->clip_user.x1 ? wk->clip_user.x0 : wk->clip_user.x1;
        int32_t x1 = wk->clip_user.x0 < wk->clip_user.x1 ? wk->clip_user.x1 : wk->clip_user.x0;
        int32_t y0 = wk->clip_user.y0 < wk->clip_user.y1 ? wk->clip_user.y0 : wk->clip_user.y1;
        int32_t y1 = wk->clip_user.y0 < wk->clip_user.y1 ? wk->clip_user.y1 : wk->clip_user.y0;
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 > max_x) x1 = max_x;
        if (y1 > max_y) y1 = max_y;
        wk->clip_eff.x0 = x0;
        wk->clip_eff.y0 = y0;
        wk->clip_eff.x1 = x1;
        wk->clip_eff.y1 = y1;
    }
}

static VDI_NOINLINE void vdi_coord_to_rc(const gem_vdi_wk_t *wk, int16_t ix, int16_t iy,
                                         int32_t *ox, int32_t *oy) {
    if (wk->coord_mode == VDI_COORD_NDC) {
        int32_t w1 = (wk->width > 1u) ? (int32_t)(wk->width - 1u) : 1;
        int32_t h1 = (wk->height > 1u) ? (int32_t)(wk->height - 1u) : 1;
        int64_t nx = (int64_t)ix * (int64_t)w1;
        int64_t ny = (int64_t)iy * (int64_t)h1;
        *ox = (int32_t)((nx >= 0 ? (nx + 16383) : (nx - 16383)) / 32767);
        *oy = h1 - (int32_t)((ny >= 0 ? (ny + 16383) : (ny - 16383)) / 32767);
    } else {
        *ox = (int32_t)ix;
        *oy = (int32_t)iy;
    }
}

static int32_t vdi_radius_x_to_rc(const gem_vdi_wk_t *wk, int16_t r) {
    if (wk->coord_mode == VDI_COORD_NDC) {
        int32_t w1 = (wk->width > 1u) ? (int32_t)(wk->width - 1u) : 1;
        return (int32_t)(((int64_t)vdi_abs32(r) * (int64_t)w1 + 16383) / 32767);
    }
    return vdi_abs32(r);
}

static int32_t vdi_radius_y_to_rc(const gem_vdi_wk_t *wk, int16_t r) {
    if (wk->coord_mode == VDI_COORD_NDC) {
        int32_t h1 = (wk->height > 1u) ? (int32_t)(wk->height - 1u) : 1;
        return (int32_t)(((int64_t)vdi_abs32(r) * (int64_t)h1 + 16383) / 32767);
    }
    return vdi_abs32(r);
}

static uint16_t vdi_pattern_row_raw(const gem_vdi_wk_t *wk, uint32_t row) {
    if (wk->gray_override >= 0) {
        /* 4x4 Bayer ordered dither thresholded by gray_override (0..1000) */
        static const uint8_t k_bayer4[4][4] = {
            {  0u,  8u,  2u, 10u },
            { 12u,  4u, 14u,  6u },
            {  3u, 11u,  1u,  9u },
            { 15u,  7u, 13u,  5u }
        };
        uint32_t thresh = ((uint32_t)(wk->gray_override > 1000 ? 1000 : wk->gray_override) * 16u + 500u) / 1000u;
        uint16_t bits = 0u;
        uint32_t x;
        for (x = 0u; x < 16u; ++x) {
            if ((uint32_t)k_bayer4[row & 3u][x & 3u] < thresh) {
                bits |= (uint16_t)(1u << (15u - x));
            }
        }
        return bits;
    }
    if (wk->fill_interior == VDI_FIS_SOLID) {
        return 0xFFFFu;
    }
    if (wk->fill_interior == VDI_FIS_PATTERN) {
        int32_t idx = wk->fill_style - 1;
        if (idx < 0) idx = 0;
        if (idx > 23) idx = 23;
        return k_gem_vdi_patterns[idx][row];
    }
    if (wk->fill_interior == VDI_FIS_HATCH) {
        int32_t idx = wk->fill_style - 1;
        if (idx < 0) idx = 0;
        if (idx > 11) idx = 11;
        return k_gem_vdi_hatches[idx][row];
    }
    if (wk->fill_interior == VDI_FIS_USER) {
        return wk->fill_udpat[row];
    }
    return 0x0000u;
}

static VDI_NOINLINE uint16_t vdi_pattern_row(const gem_vdi_wk_t *wk, int32_t y) {
    uint32_t row = (uint32_t)y & 15u; /* Euclidean modulo 16 */
    if (wk->pat_rotate == 0) {
        return vdi_pattern_row_raw(wk, row);
    }
    {
        uint16_t out = 0u;
        uint32_t x;
        for (x = 0u; x < 16u; ++x) {
            uint32_t sx = x, sy = row;
            uint16_t src_row;
            if (wk->pat_rotate == 90)       { sx = row;         sy = 15u - x; }
            else if (wk->pat_rotate == 180) { sx = 15u - x;     sy = 15u - row; }
            else if (wk->pat_rotate == 270) { sx = 15u - row;   sy = x; }
            src_row = vdi_pattern_row_raw(wk, sy & 15u);
            if ((src_row >> (15u - (sx & 15u))) & 1u) {
                out |= (uint16_t)(1u << (15u - x));
            }
        }
        return out;
    }
}

static uint16_t vdi_line_mask(const gem_vdi_wk_t *wk) {
    if (wk->line_type == 7) {
        return wk->line_udsty;
    }
    if (wk->line_type >= 1 && wk->line_type <= 6) {
        return k_gem_vdi_line_styles[wk->line_type - 1];
    }
    return 0xFFFFu;
}

/* =========================================================================
 * Built-In Driver 1: ARGB32 Screen Framebuffer (Device 1..9)
 * ========================================================================= */

#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC pop_options
#endif

static void fb_argb32_put_px_raw(gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                 uint32_t fg, uint32_t bg, int bit_set) {
    uint32_t *fb = (uint32_t *)wk->surface.fd_addr;
    size_t idx = (size_t)y * (size_t)wk->surface.fd_w + (size_t)x;
    uint32_t xor_mask = ((fg & 0x00FFFFFFu) == 0u) ? 0x00FFFFFFu : (fg & 0x00FFFFFFu);
    switch (wk->wr_mode) {
        case VDI_MD_REPLACE:
            fb[idx] = bit_set ? fg : bg;
            break;
        case VDI_MD_TRANS:
            if (bit_set) fb[idx] = fg;
            break;
        case VDI_MD_XOR:
            if (bit_set) fb[idx] = 0xFF000000u | ((fb[idx] ^ xor_mask) & 0x00FFFFFFu);
            break;
        case VDI_MD_ERASE:
            if (!bit_set) fb[idx] = fg;
            break;
        default:
            if (bit_set) fb[idx] = fg;
            break;
    }
}

static void fb_argb32_clear(gem_vdi_wk_t *wk) {
    uint32_t *fb = (uint32_t *)wk->surface.fd_addr;
    uint32_t bg = wk->palette_argb[0];
    size_t total;
    size_t i;
    if (!fb || wk->surface.fd_nplanes != 32u) {
        return;
    }
    total = (size_t)wk->surface.fd_w * (size_t)wk->surface.fd_h;
    for (i = 0u; i < total; ++i) {
        fb[i] = bg;
    }
}

static void fb_argb32_hline(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                            uint16_t color_idx, uint16_t pattern_row) {
    uint32_t *fb = (uint32_t *)wk->surface.fd_addr;
    uint32_t fg;
    uint32_t bg;
    int32_t x;
    if (!fb || wk->surface.fd_nplanes != 32u) {
        return;
    }
    if (x0 > x1) {
        int32_t t = x0; x0 = x1; x1 = t;
    }
    if (y < wk->clip_eff.y0 || y > wk->clip_eff.y1 ||
        x1 < wk->clip_eff.x0 || x0 > wk->clip_eff.x1) {
        wk->clipped_rejects++;
        return;
    }
    if (x0 < wk->clip_eff.x0) { wk->clipped_rejects += (uint64_t)(wk->clip_eff.x0 - x0); x0 = wk->clip_eff.x0; }
    if (x1 > wk->clip_eff.x1) { wk->clipped_rejects += (uint64_t)(x1 - wk->clip_eff.x1); x1 = wk->clip_eff.x1; }

    fg = wk->palette_argb[color_idx & 0xFFu];
    bg = wk->palette_argb[0];
    wk->spans_drawn++;
    wk->pixels_drawn += (uint64_t)(x1 - x0 + 1);

    /* Fast path: solid REPLACE / TRANS */
    if (pattern_row == 0xFFFFu && (wk->wr_mode == VDI_MD_REPLACE || wk->wr_mode == VDI_MD_TRANS)) {
        uint32_t *row = fb + (size_t)y * (size_t)wk->surface.fd_w;
        for (x = x0; x <= x1; ++x) {
            row[x] = fg;
        }
        return;
    }
    if (pattern_row == 0xFFFFu && wk->wr_mode == VDI_MD_XOR) {
        uint32_t *row = fb + (size_t)y * (size_t)wk->surface.fd_w;
        uint32_t xm = ((fg & 0x00FFFFFFu) == 0u) ? 0x00FFFFFFu : (fg & 0x00FFFFFFu);
        for (x = x0; x <= x1; ++x) {
            row[x] = 0xFF000000u | ((row[x] ^ xm) & 0x00FFFFFFu);
        }
        return;
    }
    for (x = x0; x <= x1; ++x) {
        uint32_t bit = (uint32_t)((pattern_row >> (15u - ((uint32_t)x & 15u))) & 1u);
        fb_argb32_put_px_raw(wk, x, y, fg, bg, (int)bit);
    }
}

static void fb_argb32_put_pixel(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx) {
    uint32_t fg;
    uint32_t bg;
    if (!wk->surface.fd_addr || wk->surface.fd_nplanes != 32u) {
        return;
    }
    if (x < wk->clip_eff.x0 || x > wk->clip_eff.x1 ||
        y < wk->clip_eff.y0 || y > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }
    fg = wk->palette_argb[color_idx & 0xFFu];
    bg = wk->palette_argb[0];
    fb_argb32_put_px_raw(wk, x, y, fg, bg, 1);
    wk->pixels_drawn++;
}

static int32_t fb_argb32_get_pixel(const gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                   uint32_t *out_pel, uint16_t *out_idx) {
    const uint32_t *fb = (const uint32_t *)wk->surface.fd_addr;
    uint32_t px;
    uint16_t i;
    if (!fb || wk->surface.fd_nplanes != 32u ||
        x < 0 || y < 0 || x >= (int32_t)wk->surface.fd_w || y >= (int32_t)wk->surface.fd_h) {
        return GEM_VDI_ERR_BOUNDS;
    }
    px = fb[(size_t)y * (size_t)wk->surface.fd_w + (size_t)x];
    if (out_pel) *out_pel = px;
    if (out_idx) {
        uint16_t best = 0u;
        uint32_t best_dist = 0xFFFFFFFFu;
        int32_t pr = (int32_t)((px >> 16) & 0xFFu);
        int32_t pg = (int32_t)((px >> 8) & 0xFFu);
        int32_t pb = (int32_t)(px & 0xFFu);
        for (i = 0u; i < 16u; ++i) {
            uint32_t c = wk->palette_argb[i];
            int32_t dr = pr - (int32_t)((c >> 16) & 0xFFu);
            int32_t dg = pg - (int32_t)((c >> 8) & 0xFFu);
            int32_t db = pb - (int32_t)(c & 0xFFu);
            uint32_t d = (uint32_t)(dr * dr + dg * dg + db * db);
            if (d < best_dist) {
                best_dist = d;
                best = i;
                if (d == 0u) break;
            }
        }
        *out_idx = best;
    }
    return GEM_VDI_OK;
}

static const gem_vdi_driver_ops_t k_drv_fb_argb32 = {
    "GEM_FB_ARGB32",
    1, 9, 2,
    NULL, NULL, fb_argb32_clear, NULL,
    NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    fb_argb32_hline, fb_argb32_put_pixel, fb_argb32_get_pixel
};

#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC push_options
#pragma GCC optimize("Os")
#endif

/* =========================================================================
 * Built-In Driver 2: 1-Bit Monochrome / Printer Raster (Device 21..29)
 * ========================================================================= */

static void mono1_put_px_raw(gem_vdi_wk_t *wk, int32_t x, int32_t y,
                             uint16_t color_idx, int bit_set) {
    uint16_t *fb = (uint16_t *)wk->surface.fd_addr;
    uint32_t wd = wk->surface.fd_wdwidth ? (uint32_t)wk->surface.fd_wdwidth
                                         : (((uint32_t)wk->surface.fd_w + 15u) >> 4);
    size_t idx = (size_t)y * (size_t)wd + (size_t)((uint32_t)x >> 4);
    uint16_t mask = (uint16_t)(1u << (15u - ((uint32_t)x & 15u)));
    int ink = (color_idx != 0u) ? 1 : 0;
    switch (wk->wr_mode) {
        case VDI_MD_REPLACE:
            if (bit_set && ink) fb[idx] |= mask;
            else fb[idx] &= (uint16_t)(~mask);
            break;
        case VDI_MD_TRANS:
            if (bit_set) {
                if (ink) fb[idx] |= mask;
                else fb[idx] &= (uint16_t)(~mask);
            }
            break;
        case VDI_MD_XOR:
            if (bit_set) fb[idx] ^= mask;
            break;
        case VDI_MD_ERASE:
            if (!bit_set) {
                if (ink) fb[idx] |= mask;
                else fb[idx] &= (uint16_t)(~mask);
            }
            break;
        default:
            if (bit_set && ink) fb[idx] |= mask;
            break;
    }
}

static void mono1_clear(gem_vdi_wk_t *wk) {
    uint32_t wd;
    if (!wk->surface.fd_addr) return;
    wd = wk->surface.fd_wdwidth ? (uint32_t)wk->surface.fd_wdwidth
                                : (((uint32_t)wk->surface.fd_w + 15u) >> 4);
    vdi_memzero(wk->surface.fd_addr, (size_t)wd * (size_t)wk->surface.fd_h * 2u);
}

static void mono1_hline(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                        uint16_t color_idx, uint16_t pattern_row) {
    int32_t x;
    if (!wk->surface.fd_addr) return;
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y < wk->clip_eff.y0 || y > wk->clip_eff.y1 ||
        x1 < wk->clip_eff.x0 || x0 > wk->clip_eff.x1) {
        wk->clipped_rejects++;
        return;
    }
    if (x0 < wk->clip_eff.x0) x0 = wk->clip_eff.x0;
    if (x1 > wk->clip_eff.x1) x1 = wk->clip_eff.x1;
    wk->spans_drawn++;
    wk->pixels_drawn += (uint64_t)(x1 - x0 + 1);
    for (x = x0; x <= x1; ++x) {
        uint32_t bit = (uint32_t)((pattern_row >> (15u - ((uint32_t)x & 15u))) & 1u);
        mono1_put_px_raw(wk, x, y, color_idx, (int)bit);
    }
}

static void mono1_put_pixel(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx) {
    if (!wk->surface.fd_addr) return;
    if (x < wk->clip_eff.x0 || x > wk->clip_eff.x1 ||
        y < wk->clip_eff.y0 || y > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }
    mono1_put_px_raw(wk, x, y, color_idx, 1);
    wk->pixels_drawn++;
}

static int32_t mono1_get_pixel(const gem_vdi_wk_t *wk, int32_t x, int32_t y,
                               uint32_t *out_pel, uint16_t *out_idx) {
    const uint16_t *fb = (const uint16_t *)wk->surface.fd_addr;
    uint32_t wd;
    uint16_t b;
    if (!fb || x < 0 || y < 0 || x >= (int32_t)wk->surface.fd_w || y >= (int32_t)wk->surface.fd_h) {
        return GEM_VDI_ERR_BOUNDS;
    }
    wd = wk->surface.fd_wdwidth ? (uint32_t)wk->surface.fd_wdwidth
                                : (((uint32_t)wk->surface.fd_w + 15u) >> 4);
    b = (uint16_t)((fb[(size_t)y * (size_t)wd + (size_t)((uint32_t)x >> 4)] >>
                    (15u - ((uint32_t)x & 15u))) & 1u);
    if (out_pel) *out_pel = (uint32_t)b;
    if (out_idx) *out_idx = b;
    return GEM_VDI_OK;
}

static const gem_vdi_driver_ops_t k_drv_printer_mono1 = {
    "GEM_PRINTER_MONO1",
    21, 29, 0,
    NULL, NULL, mono1_clear, NULL,
    NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    mono1_hline, mono1_put_pixel, mono1_get_pixel
};

/* =========================================================================
 * Software Rasterizer Core (Bresenham, Clipping, AET Fill, Ellipse, Bezier,
 * Contour Fill, GDOS Bitmap Text & Effects)
 * ========================================================================= */

static void vdi_hline_emit(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                           uint16_t color_idx, uint16_t pat_row) {
    if (wk->ops && wk->ops->hline) {
        wk->ops->hline(wk, y, x0, x1, color_idx, pat_row);
    }
}

static void vdi_pixel_emit(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx) {
    if (wk->ops && wk->ops->put_pixel) {
        wk->ops->put_pixel(wk, x, y, color_idx);
    }
}

/* Cohen-Sutherland outcode + int64 Liang-Barsky exact integer line clip */
static uint8_t vdi_outcode(const gem_vdi_rect_t *r, int32_t x, int32_t y) {
    uint8_t c = 0u;
    if (x < r->x0) c |= 1u;
    else if (x > r->x1) c |= 2u;
    if (y < r->y0) c |= 4u;
    else if (y > r->y1) c |= 8u;
    return c;
}

static int vdi_clip_segment(gem_vdi_wk_t *wk, int32_t *x0, int32_t *y0, int32_t *x1, int32_t *y1) {
    const gem_vdi_rect_t *r = &wk->clip_eff;
    int32_t ax = *x0, ay = *y0, bx = *x1, by = *y1;
    uint8_t c0 = vdi_outcode(r, ax, ay);
    uint8_t c1 = vdi_outcode(r, bx, by);
    int iter;
    for (iter = 0; iter < 8; ++iter) {
        if ((c0 | c1) == 0u) {
            *x0 = ax; *y0 = ay; *x1 = bx; *y1 = by;
            return 1;
        }
        if ((c0 & c1) != 0u) {
            wk->clipped_rejects++;
            return 0;
        }
        {
            uint8_t co = c0 ? c0 : c1;
            int64_t dx = (int64_t)bx - (int64_t)ax;
            int64_t dy = (int64_t)by - (int64_t)ay;
            int32_t nx = ax, ny = ay;
            if (co & 8u) {
                nx = (dy != 0) ? (int32_t)(ax + (dx * ((int64_t)r->y1 - ay)) / dy) : ax;
                ny = r->y1;
            } else if (co & 4u) {
                nx = (dy != 0) ? (int32_t)(ax + (dx * ((int64_t)r->y0 - ay)) / dy) : ax;
                ny = r->y0;
            } else if (co & 2u) {
                ny = (dx != 0) ? (int32_t)(ay + (dy * ((int64_t)r->x1 - ax)) / dx) : ay;
                nx = r->x1;
            } else {
                ny = (dx != 0) ? (int32_t)(ay + (dy * ((int64_t)r->x0 - ax)) / dx) : ay;
                nx = r->x0;
            }
            if (co == c0) { ax = nx; ay = ny; c0 = vdi_outcode(r, ax, ay); }
            else          { bx = nx; by = ny; c1 = vdi_outcode(r, bx, by); }
        }
    }
    return 0;
}

static void vdi_raster_disc(gem_vdi_wk_t *wk, int32_t cx, int32_t cy, int32_t rad, uint16_t col) {
    int32_t dy;
    if (rad <= 0) {
        vdi_pixel_emit(wk, cx, cy, col);
        return;
    }
    for (dy = -rad; dy <= rad; ++dy) {
        int64_t rem = (int64_t)rad * (int64_t)rad - (int64_t)dy * (int64_t)dy;
        int32_t dx = (rem > 0) ? (int32_t)vdi_isqrt64((uint64_t)rem) : 0;
        vdi_hline_emit(wk, cy + dy, cx - dx, cx + dx, col, 0xFFFFu);
    }
}

static VDI_NOINLINE void vdi_raster_line_seg(gem_vdi_wk_t *wk, int32_t x0, int32_t y0,
                                             int32_t x1, int32_t y1, uint16_t col,
                                             uint16_t mask, int32_t width) {
    int32_t cx0 = x0, cy0 = y0, cx1 = x1, cy1 = y1;
    int32_t dx, dy, sx, sy, err;
    uint32_t step = 0u;
    int32_t half_w = (width > 1) ? (width / 2) : 0;
    if (!vdi_clip_segment(wk, &cx0, &cy0, &cx1, &cy1)) {
        return;
    }
    /* Fast horizontal solid line */
    if (cy0 == cy1 && mask == 0xFFFFu && half_w == 0) {
        vdi_hline_emit(wk, cy0, cx0, cx1, col, 0xFFFFu);
        return;
    }
    dx = vdi_abs32(cx1 - cx0);
    dy = vdi_abs32(cy1 - cy0);
    sx = (cx0 < cx1) ? 1 : -1;
    sy = (cy0 < cy1) ? 1 : -1;
    err = dx - dy;
    for (;;) {
        uint32_t bit = (uint32_t)((mask >> (15u - (step & 15u))) & 1u);
        if (bit) {
            if (half_w <= 0) {
                vdi_pixel_emit(wk, cx0, cy0, col);
            } else {
                vdi_raster_disc(wk, cx0, cy0, half_w, col);
            }
        }
        if (cx0 == cx1 && cy0 == cy1) break;
        {
            int32_t e2 = err * 2;
            if (e2 > -dy) { err -= dy; cx0 += sx; }
            if (e2 < dx)  { err += dx; cy0 += sy; }
        }
        step++;
        if (step > 65535u) break;
    }
}

static void vdi_raster_fillarea(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count);

static void vdi_raster_arrow_end(gem_vdi_wk_t *wk, int32_t x_from, int32_t y_from,
                                 int32_t x_tip, int32_t y_tip, uint16_t col) {
    int64_t dx = (int64_t)x_tip - (int64_t)x_from;
    int64_t dy = (int64_t)y_tip - (int64_t)y_from;
    uint32_t len = vdi_isqrt64((uint64_t)(dx * dx + dy * dy));
    int32_t alen = 6 + wk->line_width * 2;
    int32_t awid = 3 + wk->line_width;
    int32_t bx, by, px, py;
    int32_t tri[6];
    int16_t saved_interior = wk->fill_interior;
    int16_t saved_color = wk->fill_color;
    int16_t saved_perim = wk->fill_perimeter;
    if (len == 0u) return;
    bx = x_tip - (int32_t)((dx * (int64_t)alen) / (int64_t)len);
    by = y_tip - (int32_t)((dy * (int64_t)alen) / (int64_t)len);
    px = (int32_t)((-dy * (int64_t)awid) / (int64_t)len);
    py = (int32_t)((dx * (int64_t)awid) / (int64_t)len);
    tri[0] = x_tip; tri[1] = y_tip;
    tri[2] = bx + px; tri[3] = by + py;
    tri[4] = bx - px; tri[5] = by - py;
    wk->fill_interior = VDI_FIS_SOLID;
    wk->fill_color = (int16_t)col;
    wk->fill_perimeter = 0;
    vdi_raster_fillarea(wk, tri, 3u);
    wk->fill_interior = saved_interior;
    wk->fill_color = saved_color;
    wk->fill_perimeter = saved_perim;
}

static void vdi_raster_polyline(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count,
                                int apply_ends) {
    uint16_t col = vdi_clamp_color(wk, wk->line_color);
    uint16_t mask = vdi_line_mask(wk);
    int32_t w = (wk->line_width > 0) ? wk->line_width : 1;
    uint16_t i;
    if (count < 2u || !xy) return;
    for (i = 0u; i + 1u < count; ++i) {
        vdi_raster_line_seg(wk, xy[i * 2u], xy[i * 2u + 1u],
                            xy[(i + 1u) * 2u], xy[(i + 1u) * 2u + 1u],
                            col, mask, w);
    }
    if (apply_ends) {
        if (wk->line_beg_end == VDI_LE_ARROWED) {
            vdi_raster_arrow_end(wk, xy[2], xy[3], xy[0], xy[1], col);
        } else if (wk->line_beg_end == VDI_LE_ROUNDED && w > 1) {
            vdi_raster_disc(wk, xy[0], xy[1], w / 2, col);
        }
        if (wk->line_end_end == VDI_LE_ARROWED) {
            uint16_t last = (uint16_t)(count - 1u);
            vdi_raster_arrow_end(wk, xy[(last - 1u) * 2u], xy[(last - 1u) * 2u + 1u],
                                 xy[last * 2u], xy[last * 2u + 1u], col);
        } else if (wk->line_end_end == VDI_LE_ROUNDED && w > 1) {
            uint16_t last = (uint16_t)(count - 1u);
            vdi_raster_disc(wk, xy[last * 2u], xy[last * 2u + 1u], w / 2, col);
        }
    }
}

static VDI_COLD void vdi_raster_pmarker(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    uint16_t col = vdi_clamp_color(wk, wk->marker_color);
    int32_t r = (wk->marker_height > 2) ? (wk->marker_height / 2) : 2;
    uint16_t i;
    for (i = 0u; i < count; ++i) {
        int32_t cx = xy[i * 2u];
        int32_t cy = xy[i * 2u + 1u];
        switch (wk->marker_type) {
            case 1: /* Dot */
                vdi_pixel_emit(wk, cx, cy, col);
                break;
            case 2: /* Plus */
                vdi_raster_line_seg(wk, cx - r, cy, cx + r, cy, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx, cy - r, cx, cy + r, col, 0xFFFFu, 1);
                break;
            case 3: /* Asterisk */
                vdi_raster_line_seg(wk, cx - r, cy, cx + r, cy, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx, cy - r, cx, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx - r, cy - r, cx + r, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx - r, cy + r, cx + r, cy - r, col, 0xFFFFu, 1);
                break;
            case 4: /* Square */
                vdi_raster_line_seg(wk, cx - r, cy - r, cx + r, cy - r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx + r, cy - r, cx + r, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx + r, cy + r, cx - r, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx - r, cy + r, cx - r, cy - r, col, 0xFFFFu, 1);
                break;
            case 5: /* Diagonal cross */
                vdi_raster_line_seg(wk, cx - r, cy - r, cx + r, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx - r, cy + r, cx + r, cy - r, col, 0xFFFFu, 1);
                break;
            case 6: /* Diamond */
            default:
                vdi_raster_line_seg(wk, cx, cy - r, cx + r, cy, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx + r, cy, cx, cy + r, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx, cy + r, cx - r, cy, col, 0xFFFFu, 1);
                vdi_raster_line_seg(wk, cx - r, cy, cx, cy - r, col, 0xFFFFu, 1);
                break;
        }
    }
}

/* Sutherland-Hodgman single-edge polygon clip (int64 intersection) */
static uint16_t vdi_sh_clip_edge(const int32_t *in_xy, uint16_t in_n,
                                 int32_t *out_xy, uint16_t max_out,
                                 int edge, const gem_vdi_rect_t *r) {
    uint16_t out_n = 0u;
    uint16_t i;
    if (in_n == 0u) return 0u;
    for (i = 0u; i < in_n; ++i) {
        uint16_t prev = (i == 0u) ? (uint16_t)(in_n - 1u) : (uint16_t)(i - 1u);
        int32_t sx = in_xy[prev * 2u], sy = in_xy[prev * 2u + 1u];
        int32_t ex = in_xy[i * 2u], ey = in_xy[i * 2u + 1u];
        int s_in = 0, e_in = 0;
        switch (edge) {
            case 0: s_in = (sx >= r->x0); e_in = (ex >= r->x0); break;
            case 1: s_in = (sx <= r->x1); e_in = (ex <= r->x1); break;
            case 2: s_in = (sy >= r->y0); e_in = (ey >= r->y0); break;
            default: s_in = (sy <= r->y1); e_in = (ey <= r->y1); break;
        }
        if (s_in != e_in) {
            int64_t dx = (int64_t)ex - (int64_t)sx;
            int64_t dy = (int64_t)ey - (int64_t)sy;
            int32_t ix = sx, iy = sy;
            if (edge == 0 && dx != 0) {
                ix = r->x0;
                iy = (int32_t)(sy + (dy * ((int64_t)r->x0 - sx)) / dx);
            } else if (edge == 1 && dx != 0) {
                ix = r->x1;
                iy = (int32_t)(sy + (dy * ((int64_t)r->x1 - sx)) / dx);
            } else if (edge == 2 && dy != 0) {
                iy = r->y0;
                ix = (int32_t)(sx + (dx * ((int64_t)r->y0 - sy)) / dy);
            } else if (edge == 3 && dy != 0) {
                iy = r->y1;
                ix = (int32_t)(sx + (dx * ((int64_t)r->y1 - sy)) / dy);
            }
            if (out_n < max_out) {
                out_xy[out_n * 2u] = ix;
                out_xy[out_n * 2u + 1u] = iy;
                out_n++;
            }
        }
        if (e_in && out_n < max_out) {
            out_xy[out_n * 2u] = ex;
            out_xy[out_n * 2u + 1u] = ey;
            out_n++;
        }
    }
    return out_n;
}

/* Arena-backed half-open [y_min, y_max) scanline polygon fill (zero MD_XOR double-toggle) */
static VDI_NOINLINE void vdi_raster_fillarea(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    gem_vdi_ctx_t *ctx = wk->ctx;
    uint16_t col = vdi_clamp_color(wk, wk->fill_color);
    uint16_t n = count;
    int32_t min_y, max_y, min_x, max_x, y;
    uint16_t i;
    if (!xy || count < 3u || !ctx) return;
    if (n > GEM_VDI_MAX_POLY_VERTS) n = GEM_VDI_MAX_POLY_VERTS;

    /* Stage 1: bbox trivial reject */
    min_x = max_x = xy[0];
    min_y = max_y = xy[1];
    for (i = 1u; i < n; ++i) {
        if (xy[i * 2u] < min_x) min_x = xy[i * 2u];
        if (xy[i * 2u] > max_x) max_x = xy[i * 2u];
        if (xy[i * 2u + 1u] < min_y) min_y = xy[i * 2u + 1u];
        if (xy[i * 2u + 1u] > max_y) max_y = xy[i * 2u + 1u];
    }
    if (max_x < wk->clip_eff.x0 || min_x > wk->clip_eff.x1 ||
        max_y < wk->clip_eff.y0 || min_y > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }

    /* Hollow interior: outline only */
    if (wk->fill_interior != VDI_FIS_HOLLOW) {
        const int32_t *pts = xy;
        uint16_t pn = n;
        if (min_x < wk->clip_eff.x0 || max_x > wk->clip_eff.x1 ||
            min_y < wk->clip_eff.y0 || max_y > wk->clip_eff.y1) {
            uint16_t cn = vdi_sh_clip_edge(xy, n, ctx->poly_clip_b, GEM_VDI_MAX_POLY_VERTS, 0, &wk->clip_eff);
            cn = vdi_sh_clip_edge(ctx->poly_clip_b, cn, ctx->poly_clip_a, GEM_VDI_MAX_POLY_VERTS, 1, &wk->clip_eff);
            cn = vdi_sh_clip_edge(ctx->poly_clip_a, cn, ctx->poly_clip_b, GEM_VDI_MAX_POLY_VERTS, 2, &wk->clip_eff);
            cn = vdi_sh_clip_edge(ctx->poly_clip_b, cn, ctx->poly_clip_a, GEM_VDI_MAX_POLY_VERTS, 3, &wk->clip_eff);
            pts = ctx->poly_clip_a;
            pn = cn;
        }
        if (pn >= 3u) {
            int32_t sy0 = pts[1], sy1 = pts[1];
            for (i = 1u; i < pn; ++i) {
                if (pts[i * 2u + 1u] < sy0) sy0 = pts[i * 2u + 1u];
                if (pts[i * 2u + 1u] > sy1) sy1 = pts[i * 2u + 1u];
            }
            if (sy0 < wk->clip_eff.y0) sy0 = wk->clip_eff.y0;
            if (sy1 > wk->clip_eff.y1) sy1 = wk->clip_eff.y1;
            for (y = sy0; y <= sy1; ++y) {
                uint16_t nx = 0u;
                uint16_t pat = vdi_pattern_row(wk, y);
                for (i = 0u; i < pn; ++i) {
                    uint16_t j = (uint16_t)((i + 1u) % pn);
                    int32_t x0 = pts[i * 2u], y0 = pts[i * 2u + 1u];
                    int32_t x1 = pts[j * 2u], y1 = pts[j * 2u + 1u];
                    /* Half-open [y_min, y_max) rule prevents shared-vertex double-counting */
                    if ((y0 <= y && y < y1) || (y1 <= y && y < y0)) {
                        int64_t dy = (int64_t)y1 - (int64_t)y0;
                        int64_t dx = (int64_t)x1 - (int64_t)x0;
                        int32_t xi = (int32_t)(x0 + (dx * ((int64_t)y - y0)) / dy);
                        if (nx < GEM_VDI_MAX_POLY_VERTS) {
                            ctx->scan_xs[nx++] = xi;
                        }
                    }
                }
                /* Insertion sort active crossings */
                for (i = 1u; i < nx; ++i) {
                    int32_t key = ctx->scan_xs[i];
                    int32_t k = (int32_t)i - 1;
                    while (k >= 0 && ctx->scan_xs[k] > key) {
                        ctx->scan_xs[k + 1] = ctx->scan_xs[k];
                        k--;
                    }
                    ctx->scan_xs[k + 1] = key;
                }
                for (i = 0u; i + 1u < nx; i = (uint16_t)(i + 2u)) {
                    vdi_hline_emit(wk, y, ctx->scan_xs[i], ctx->scan_xs[i + 1u], col, pat);
                }
            }
        }
    }

    if (!wk->meta_no_line && (wk->fill_interior == VDI_FIS_HOLLOW || wk->fill_perimeter != 0)) {
        uint16_t pcol = (wk->fill_perimeter == 2) ? vdi_clamp_color(wk, wk->line_color) : col;
        uint16_t pmask = (wk->fill_perimeter == 2) ? vdi_line_mask(wk) : 0xFFFFu;
        int32_t pw = (wk->fill_perimeter == 2 && wk->line_width > 0) ? wk->line_width : 1;
        for (i = 0u; i < n; ++i) {
            uint16_t j = (uint16_t)((i + 1u) % n);
            vdi_raster_line_seg(wk, xy[i * 2u], xy[i * 2u + 1u],
                                xy[j * 2u], xy[j * 2u + 1u], pcol, pmask, pw);
        }
    }
}

static VDI_NOINLINE void vdi_raster_rect(gem_vdi_wk_t *wk, int32_t x0, int32_t y0,
                                         int32_t x1, int32_t y1, int draw_perim) {
    uint16_t col = vdi_clamp_color(wk, wk->fill_color);
    int32_t y;
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y0 > y1) { int32_t t = y0; y0 = y1; y1 = t; }
    if (x1 < wk->clip_eff.x0 || x0 > wk->clip_eff.x1 ||
        y1 < wk->clip_eff.y0 || y0 > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }
    if (wk->fill_interior != VDI_FIS_HOLLOW) {
        int32_t ry0 = y0 < wk->clip_eff.y0 ? wk->clip_eff.y0 : y0;
        int32_t ry1 = y1 > wk->clip_eff.y1 ? wk->clip_eff.y1 : y1;
        for (y = ry0; y <= ry1; ++y) {
            vdi_hline_emit(wk, y, x0, x1, col, vdi_pattern_row(wk, y));
        }
    }
    if (draw_perim && !wk->meta_no_line && (wk->fill_interior == VDI_FIS_HOLLOW || wk->fill_perimeter != 0)) {
        uint16_t pcol = (wk->fill_perimeter == 2) ? vdi_clamp_color(wk, wk->line_color) : col;
        uint16_t pmask = (wk->fill_perimeter == 2) ? vdi_line_mask(wk) : 0xFFFFu;
        int32_t pw = (wk->fill_perimeter == 2 && wk->line_width > 0) ? wk->line_width : 1;
        vdi_raster_line_seg(wk, x0, y0, x1, y0, pcol, pmask, pw);
        vdi_raster_line_seg(wk, x1, y0, x1, y1, pcol, pmask, pw);
        vdi_raster_line_seg(wk, x1, y1, x0, y1, pcol, pmask, pw);
        vdi_raster_line_seg(wk, x0, y1, x0, y0, pcol, pmask, pw);
    }
}

/* 64-bit integer two-region zero-overdraw midpoint ellipse rasterizer */
static VDI_NOINLINE void vdi_raster_ellipse(gem_vdi_wk_t *wk, int32_t cx, int32_t cy,
                                            int32_t rx, int32_t ry) {
    uint16_t col = vdi_clamp_color(wk, wk->fill_color);
    int64_t rx2, ry2, two_rx2, two_ry2;
    int64_t x, y, px, py, p;
    int32_t last_y = -1;
    if (rx < 0) rx = -rx;
    if (ry < 0) ry = -ry;
    if (cx + rx < wk->clip_eff.x0 || cx - rx > wk->clip_eff.x1 ||
        cy + ry < wk->clip_eff.y0 || cy - ry > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }
    if (rx == 0 && ry == 0) {
        vdi_pixel_emit(wk, cx, cy, col);
        return;
    }
    if (ry == 0) {
        vdi_hline_emit(wk, cy, cx - rx, cx + rx, col, vdi_pattern_row(wk, cy));
        return;
    }
    if (rx == 0) {
        vdi_raster_line_seg(wk, cx, cy - ry, cx, cy + ry, col, 0xFFFFu, 1);
        return;
    }
    rx2 = (int64_t)rx * (int64_t)rx;
    ry2 = (int64_t)ry * (int64_t)ry;
    two_rx2 = 2 * rx2;
    two_ry2 = 2 * ry2;

    if (wk->fill_interior != VDI_FIS_HOLLOW) {
        x = 0;
        y = ry;
        px = 0;
        py = two_rx2 * y;
        p = ry2 - rx2 * ry + (rx2 / 4);
        /* Region 1: step x, emit row only when y decrements (keeps outermost x per row) */
        while (px < py) {
            int64_t cur_x = x;
            int64_t cur_y = y;
            x++;
            px += two_ry2;
            if (p < 0) {
                p += ry2 + px;
            } else {
                /* Leaving row cur_y: emit span once with outermost cur_x */
                vdi_hline_emit(wk, cy - (int32_t)cur_y, cx - (int32_t)cur_x, cx + (int32_t)cur_x,
                               col, vdi_pattern_row(wk, cy - (int32_t)cur_y));
                if (cur_y > 0) {
                    vdi_hline_emit(wk, cy + (int32_t)cur_y, cx - (int32_t)cur_x, cx + (int32_t)cur_x,
                                   col, vdi_pattern_row(wk, cy + (int32_t)cur_y));
                }
                last_y = (int32_t)cur_y;
                y--;
                py -= two_rx2;
                p += ry2 + px - py;
            }
        }
        /* Region 2: step y down to 0, emitting each row exactly once */
        p = ry2 * (x * x + x) + (ry2 / 4) + rx2 * ((y - 1) * (y - 1)) - rx2 * ry2;
        while (y >= 0) {
            if ((int32_t)y != last_y) {
                vdi_hline_emit(wk, cy - (int32_t)y, cx - (int32_t)x, cx + (int32_t)x,
                               col, vdi_pattern_row(wk, cy - (int32_t)y));
                if (y > 0) {
                    vdi_hline_emit(wk, cy + (int32_t)y, cx - (int32_t)x, cx + (int32_t)x,
                                   col, vdi_pattern_row(wk, cy + (int32_t)y));
                }
                last_y = (int32_t)y;
            }
            y--;
            py -= two_rx2;
            if (p > 0) {
                p += rx2 - py;
            } else {
                x++;
                px += two_ry2;
                p += rx2 - py + px;
            }
        }
    }

    if (!wk->meta_no_line && (wk->fill_interior == VDI_FIS_HOLLOW || wk->fill_perimeter != 0)) {
        /* 64-step Q1.15 perimeter polyline for crisp outline */
        uint16_t pcol = (wk->fill_perimeter == 2) ? vdi_clamp_color(wk, wk->line_color) : col;
        uint16_t pmask = (wk->fill_perimeter == 2) ? vdi_line_mask(wk) : 0xFFFFu;
        int32_t pw = (wk->fill_perimeter == 2 && wk->line_width > 0) ? wk->line_width : 1;
        int32_t pts[130];
        int s;
        for (s = 0; s <= 64; ++s) {
            int32_t a = (s * 3600) / 64;
            pts[s * 2]     = cx + vdi_scale_q15(rx, vdi_cos_q15(a));
            pts[s * 2 + 1] = cy - vdi_scale_q15(ry, vdi_sin_q15(a));
        }
        for (s = 0; s < 64; ++s) {
            vdi_raster_line_seg(wk, pts[s * 2], pts[s * 2 + 1],
                                pts[(s + 1) * 2], pts[(s + 1) * 2 + 1], pcol, pmask, pw);
        }
    }
}

static uint16_t vdi_sample_ellarc_pts(int32_t cx, int32_t cy, int32_t rx, int32_t ry,
                                      int32_t sang, int32_t eang, int32_t *out_xy, uint16_t max_pts) {
    int32_t a0 = vdi_norm_angle(sang);
    int32_t a1 = vdi_norm_angle(eang);
    int32_t sweep = a1 - a0;
    uint16_t steps;
    uint16_t i;
    if (sweep <= 0) sweep += 3600;
    steps = (uint16_t)((sweep + 49) / 50);
    if (steps < 8u) steps = 8u;
    if (steps + 1u > max_pts) steps = (uint16_t)(max_pts - 1u);
    for (i = 0u; i <= steps; ++i) {
        int32_t a = a0 + (int32_t)(((int64_t)sweep * (int64_t)i) / (int64_t)steps);
        out_xy[i * 2u]     = cx + vdi_scale_q15(rx, vdi_cos_q15(a));
        out_xy[i * 2u + 1u] = cy - vdi_scale_q15(ry, vdi_sin_q15(a));
    }
    return (uint16_t)(steps + 1u);
}

static VDI_NOINLINE void vdi_raster_arc_or_pie(gem_vdi_wk_t *wk, int32_t cx, int32_t cy,
                                               int32_t rx, int32_t ry, int32_t sang, int32_t eang,
                                               int is_pie) {
    int32_t pts[160];
    uint16_t n;
    if (is_pie) {
        pts[0] = cx;
        pts[1] = cy;
        n = vdi_sample_ellarc_pts(cx, cy, rx, ry, sang, eang, pts + 2, 78u);
        vdi_raster_fillarea(wk, pts, (uint16_t)(n + 1u));
    } else {
        n = vdi_sample_ellarc_pts(cx, cy, rx, ry, sang, eang, pts, 79u);
        vdi_raster_polyline(wk, pts, n, 1);
    }
}

static VDI_COLD void vdi_raster_rbox(gem_vdi_wk_t *wk, int32_t x0, int32_t y0,
                                     int32_t x1, int32_t y1, int filled) {
    int32_t pts[80];
    uint16_t n = 0u;
    int32_t w, h, rx, ry;
    int c, s;
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y0 > y1) { int32_t t = y0; y0 = y1; y1 = t; }
    w = x1 - x0;
    h = y1 - y0;
    rx = w / 6; if (rx > 20) rx = 20; if (rx > w / 2) rx = w / 2;
    ry = h / 6; if (ry > 20) ry = 20; if (ry > h / 2) ry = h / 2;
    if (rx < 2 || ry < 2) {
        if (filled) {
            vdi_raster_rect(wk, x0, y0, x1, y1, 1);
        } else {
            int32_t box[10];
            box[0]=x0; box[1]=y0; box[2]=x1; box[3]=y0;
            box[4]=x1; box[5]=y1; box[6]=x0; box[7]=y1;
            box[8]=x0; box[9]=y0;
            vdi_raster_polyline(wk, box, 5u, 0);
        }
        return;
    }
    /* 4 quarter-ellipse corners (TR, TL, BL, BR in VDI CCW angle order) */
    {
        int32_t ccx[4] = { x1 - rx, x0 + rx, x0 + rx, x1 - rx };
        int32_t ccy[4] = { y0 + ry, y0 + ry, y1 - ry, y1 - ry };
        int32_t a0[4]  = { 0, 900, 1800, 2700 };
        for (c = 0; c < 4; ++c) {
            for (s = 0; s <= 6; ++s) {
                int32_t a = a0[c] + (s * 900) / 6;
                if (n < 38u) {
                    pts[n * 2u]     = ccx[c] + vdi_scale_q15(rx, vdi_cos_q15(a));
                    pts[n * 2u + 1u] = ccy[c] - vdi_scale_q15(ry, vdi_sin_q15(a));
                    n++;
                }
            }
        }
    }
    if (filled) {
        vdi_raster_fillarea(wk, pts, n);
    } else {
        pts[n * 2u] = pts[0];
        pts[n * 2u + 1u] = pts[1];
        vdi_raster_polyline(wk, pts, (uint16_t)(n + 1u), 0);
    }
}

/* Bounded iterative scanline span-stack contour fill (zero recursion) */
static VDI_NOINLINE void vdi_raster_contourfill(gem_vdi_wk_t *wk, int32_t sx, int32_t sy, int16_t stop_idx) {
    gem_vdi_ctx_t *ctx = wk->ctx;
    uint32_t seed_pel = 0u, stop_pel = 0u;
    uint16_t seed_idx = 0u;
    uint16_t fill_col = vdi_clamp_color(wk, wk->fill_color);
    uint32_t fill_pel = (wk->surface.fd_nplanes == 32u) ? wk->palette_argb[fill_col] : (uint32_t)(fill_col != 0u);
    int32_t sp = 0;
    uint32_t iters = 0u;
    if (!ctx || !wk->ops || !wk->ops->get_pixel) return;
    if (sx < wk->clip_eff.x0 || sx > wk->clip_eff.x1 ||
        sy < wk->clip_eff.y0 || sy > wk->clip_eff.y1) {
        wk->clipped_rejects++;
        return;
    }
    if (wk->ops->get_pixel(wk, sx, sy, &seed_pel, &seed_idx) != GEM_VDI_OK) return;
    if (stop_idx >= 0) {
        uint16_t si = vdi_clamp_color(wk, stop_idx);
        stop_pel = (wk->surface.fd_nplanes == 32u) ? wk->palette_argb[si] : (uint32_t)(si != 0u);
        if (seed_pel == stop_pel) return;
    } else {
        if (seed_pel == fill_pel && wk->fill_interior == VDI_FIS_SOLID && wk->wr_mode == VDI_MD_REPLACE) {
            return;
        }
    }

    ctx->contour_x0[sp] = sx; ctx->contour_x1[sp] = sx;
    ctx->contour_y[sp] = sy;  ctx->contour_dir[sp] = 1;
    sp++;
    if (sy > wk->clip_eff.y0 && sp < (int32_t)GEM_VDI_CONTOUR_STACK_CAP) {
        ctx->contour_x0[sp] = sx; ctx->contour_x1[sp] = sx;
        ctx->contour_y[sp] = sy - 1; ctx->contour_dir[sp] = -1;
        sp++;
    }

    while (sp > 0 && iters < 65536u) {
        int32_t x1, x2, y, dy, lx, rx;
        uint16_t pat;
        sp--;
        x1 = ctx->contour_x0[sp];
        x2 = ctx->contour_x1[sp];
        y  = ctx->contour_y[sp];
        dy = (int32_t)ctx->contour_dir[sp];
        iters++;
        if (y < wk->clip_eff.y0 || y > wk->clip_eff.y1) continue;
        pat = vdi_pattern_row(wk, y);

        /* Scan left from x1 */
        lx = x1;
        while (lx >= wk->clip_eff.x0) {
            uint32_t p = 0u;
            wk->ops->get_pixel(wk, lx, y, &p, NULL);
            if ((stop_idx >= 0 && (p == stop_pel || p == fill_pel)) ||
                (stop_idx < 0 && p != seed_pel)) {
                break;
            }
            lx--;
        }
        lx++;

        rx = lx;
        while (rx <= x2) {
            int32_t span_start;
            while (rx <= x2) {
                uint32_t p = 0u;
                wk->ops->get_pixel(wk, rx, y, &p, NULL);
                if (!((stop_idx >= 0 && (p == stop_pel || p == fill_pel)) ||
                      (stop_idx < 0 && p != seed_pel))) {
                    break;
                }
                rx++;
            }
            if (rx > x2 && rx > lx) break;
            span_start = rx;
            while (rx <= wk->clip_eff.x1) {
                uint32_t p = 0u;
                wk->ops->get_pixel(wk, rx, y, &p, NULL);
                if ((stop_idx >= 0 && (p == stop_pel || p == fill_pel)) ||
                    (stop_idx < 0 && p != seed_pel)) {
                    break;
                }
                rx++;
            }
            if (rx > span_start) {
                int32_t span_end = rx - 1;
                vdi_hline_emit(wk, y, span_start, span_end, fill_col, pat);
                if (sp < (int32_t)GEM_VDI_CONTOUR_STACK_CAP &&
                    y + dy >= wk->clip_eff.y0 && y + dy <= wk->clip_eff.y1) {
                    ctx->contour_x0[sp] = span_start;
                    ctx->contour_x1[sp] = span_end;
                    ctx->contour_y[sp] = y + dy;
                    ctx->contour_dir[sp] = (int8_t)dy;
                    sp++;
                }
                if (span_start < x1 - 1 && sp < (int32_t)GEM_VDI_CONTOUR_STACK_CAP &&
                    y - dy >= wk->clip_eff.y0 && y - dy <= wk->clip_eff.y1) {
                    ctx->contour_x0[sp] = span_start;
                    ctx->contour_x1[sp] = x1 - 1;
                    ctx->contour_y[sp] = y - dy;
                    ctx->contour_dir[sp] = (int8_t)(-dy);
                    sp++;
                }
                if (span_end > x2 + 1 && sp < (int32_t)GEM_VDI_CONTOUR_STACK_CAP &&
                    y - dy >= wk->clip_eff.y0 && y - dy <= wk->clip_eff.y1) {
                    ctx->contour_x0[sp] = x2 + 1;
                    ctx->contour_x1[sp] = span_end;
                    ctx->contour_y[sp] = y - dy;
                    ctx->contour_dir[sp] = (int8_t)(-dy);
                    sp++;
                }
            }
            rx++;
        }
    }
}

/* Fixed-point Q24.8 iterative de Casteljau cubic Bezier flattener (max depth 10) */
typedef struct {
    int32_t x0, y0, x1, y1, x2, y2, x3, y3;
    uint8_t depth;
} vdi_bez_seg_t;

static VDI_NOINLINE void vdi_flatten_cubic(int32_t *out_pts, uint16_t out_cap,
                                           int32_t x0, int32_t y0,
                                           int32_t x1, int32_t y1, int32_t x2, int32_t y2,
                                           int32_t x3, int32_t y3, uint16_t qual,
                                           uint16_t *out_n) {
    vdi_bez_seg_t stack[16];
    int sp = 0;
    /* Adaptive smoothness 0..100 (monotonically tighter tolerance & deeper recursion) */
    uint32_t q = (qual > 100u) ? 100u : (uint32_t)qual;
    int32_t tol = (int32_t)(512u - (q * 448u) / 100u);
    uint8_t max_depth = (uint8_t)(3u + (q * 5u) / 100u);
    stack[sp].x0 = x0 << 8; stack[sp].y0 = y0 << 8;
    stack[sp].x1 = x1 << 8; stack[sp].y1 = y1 << 8;
    stack[sp].x2 = x2 << 8; stack[sp].y2 = y2 << 8;
    stack[sp].x3 = x3 << 8; stack[sp].y3 = y3 << 8;
    stack[sp].depth = 0u;
    sp++;
    while (sp > 0) {
        vdi_bez_seg_t c = stack[--sp];
        int32_t d1x = vdi_abs32(c.x0 - 2 * c.x1 + c.x2);
        int32_t d1y = vdi_abs32(c.y0 - 2 * c.y1 + c.y2);
        int32_t d2x = vdi_abs32(c.x1 - 2 * c.x2 + c.x3);
        int32_t d2y = vdi_abs32(c.y1 - 2 * c.y2 + c.y3);
        int32_t flat = d1x;
        if (d1y > flat) flat = d1y;
        if (d2x > flat) flat = d2x;
        if (d2y > flat) flat = d2y;
        if (flat <= tol || c.depth >= max_depth || sp + 2 >= 16) {
            if (*out_n < out_cap) {
                out_pts[(*out_n) * 2u]     = (c.x3 + 128) >> 8;
                out_pts[(*out_n) * 2u + 1u] = (c.y3 + 128) >> 8;
                (*out_n)++;
            }
        } else {
            int32_t x01  = (c.x0 + c.x1) >> 1, y01  = (c.y0 + c.y1) >> 1;
            int32_t x12  = (c.x1 + c.x2) >> 1, y12  = (c.y1 + c.y2) >> 1;
            int32_t x23  = (c.x2 + c.x3) >> 1, y23  = (c.y2 + c.y3) >> 1;
            int32_t x012 = (x01 + x12) >> 1,   y012 = (y01 + y12) >> 1;
            int32_t x123 = (x12 + x23) >> 1,   y123 = (y12 + y23) >> 1;
            int32_t xm   = (x012 + x123) >> 1, ym   = (y012 + y123) >> 1;
            stack[sp].x0 = xm;   stack[sp].y0 = ym;
            stack[sp].x1 = x123; stack[sp].y1 = y123;
            stack[sp].x2 = x23;  stack[sp].y2 = y23;
            stack[sp].x3 = c.x3; stack[sp].y3 = c.y3;
            stack[sp].depth = (uint8_t)(c.depth + 1u);
            sp++;
            stack[sp].x0 = c.x0; stack[sp].y0 = c.y0;
            stack[sp].x1 = x01;  stack[sp].y1 = y01;
            stack[sp].x2 = x012; stack[sp].y2 = y012;
            stack[sp].x3 = xm;   stack[sp].y3 = ym;
            stack[sp].depth = (uint8_t)(c.depth + 1u);
            sp++;
        }
    }
}

static VDI_NOINLINE void vdi_raster_bez(gem_vdi_wk_t *wk, int is_fill, const int32_t *xy,
                                        const uint8_t *bezarr, uint16_t count,
                                        int16_t extent[4], int16_t *totpts, int16_t *totmoves) {
    gem_vdi_ctx_t *ctx = wk->ctx;
    int32_t *out_pts;
    uint16_t out_cap;
    uint16_t i = 0u;
    uint16_t out_n = 0u;
    int16_t moves = 0;
    int32_t min_x = 32767, min_y = 32767, max_x = -32768, max_y = -32768;
    if (!ctx || !xy || count < 2u) return;
    if (wk->app_bez_buf != NULL && wk->app_bez_cap >= 4u) {
        out_pts = wk->app_bez_buf;
        out_cap = wk->app_bez_cap;
    } else {
        out_pts = ctx->bez_pts;
        out_cap = (uint16_t)GEM_VDI_MAX_BEZ_OUT;
    }

    while (i < count) {
        uint8_t flag = bezarr ? bezarr[i] : 0u;
        if (out_n == 0u || (flag & 0x02u)) {
            if (out_n >= 2u) {
                if (is_fill) vdi_raster_fillarea(wk, out_pts, out_n);
                else         vdi_raster_polyline(wk, out_pts, out_n, 1);
            }
            out_n = 0u;
            moves++;
            if (out_n < out_cap) {
                out_pts[0] = xy[i * 2u];
                out_pts[1] = xy[i * 2u + 1u];
                out_n = 1u;
            }
        }
        if ((flag & 0x01u) && (uint32_t)i + 3u < (uint32_t)count) {
            vdi_flatten_cubic(out_pts, out_cap,
                              xy[i * 2u], xy[i * 2u + 1u],
                              xy[(i + 1u) * 2u], xy[(i + 1u) * 2u + 1u],
                              xy[(i + 2u) * 2u], xy[(i + 2u) * 2u + 1u],
                              xy[(i + 3u) * 2u], xy[(i + 3u) * 2u + 1u],
                              wk->bez_qual, &out_n);
            i = (uint16_t)(i + 3u);
        } else {
            if (i + 1u < count && out_n < out_cap) {
                uint8_t next_flag = bezarr ? bezarr[i + 1u] : 0u;
                if (!(next_flag & 0x02u)) {
                    out_pts[out_n * 2u]     = xy[(i + 1u) * 2u];
                    out_pts[out_n * 2u + 1u] = xy[(i + 1u) * 2u + 1u];
                    out_n++;
                }
            }
            i++;
        }
    }
    if (out_n >= 2u) {
        uint16_t k;
        for (k = 0u; k < out_n; ++k) {
            int32_t px = out_pts[k * 2u];
            int32_t py = out_pts[k * 2u + 1u];
            if (px < min_x) min_x = px;
            if (px > max_x) max_x = px;
            if (py < min_y) min_y = py;
            if (py > max_y) max_y = py;
        }
        if (is_fill) vdi_raster_fillarea(wk, out_pts, out_n);
        else         vdi_raster_polyline(wk, out_pts, out_n, 1);
    }
    if (extent) {
        extent[0] = vdi_clamp_i16(min_x);
        extent[1] = vdi_clamp_i16(min_y);
        extent[2] = vdi_clamp_i16(max_x);
        extent[3] = vdi_clamp_i16(max_y);
    }
    if (totpts) *totpts = (int16_t)out_n;
    if (totmoves) *totmoves = moves;
}

/* =========================================================================
 * GDOS Bitmap Font Selection, Metrics & Deterministic Bit-Op Text Engine
 * ========================================================================= */

static const gem_vdi_font_t *vdi_pick_font(const gem_vdi_ctx_t *ctx, int16_t target_id,
                                           int match_cs, uint8_t req_cs, int16_t target_h) {
    const gem_vdi_font_t *best = NULL;
    int32_t best_diff = 0x7FFFFFFF;
    uint16_t i;
    for (i = 0u; i < ctx->font_count; ++i) {
        const gem_vdi_font_t *f = &ctx->fonts[i];
        int32_t diff;
        if (!f->loaded) continue;
        if (match_cs) {
            if (gem_vdi_charset_for_font_id((int16_t)f->font_id) != req_cs) continue;
        } else if ((int16_t)f->font_id != target_id) {
            continue;
        }
        diff = vdi_abs32((int32_t)f->top - (int32_t)target_h);
        if (diff < best_diff || (diff == best_diff && best && f->last_ade > best->last_ade)) {
            best_diff = diff;
            best = f;
        }
    }
    return best;
}

static const gem_vdi_font_t *vdi_active_font(const gem_vdi_wk_t *wk) {
    const gem_vdi_ctx_t *ctx = wk->ctx;
    const gem_vdi_font_t *best;
    if (!ctx || ctx->font_count == 0u) return NULL;
    best = vdi_pick_font(ctx, wk->text_font, 0, 0u, wk->text_height);
    if (!best && wk->text_font == (int16_t)GEM_VDI_FONT_ID_WOMBATS_ALIAS) {
        best = vdi_pick_font(ctx, (int16_t)GEM_VDI_FONT_ID_WOMBATS, 0, 0u, wk->text_height);
    }
    if (!best) {
        best = vdi_pick_font(ctx, 0, 1, gem_vdi_charset_for_font_id(wk->text_font), wk->text_height);
    }
    if (!best) {
        best = vdi_pick_font(ctx, 1, 0, 0u, wk->text_height);
    }
    return best ? best : &ctx->fonts[0];
}

static uint16_t vdi_font_glyph_span(const gem_vdi_font_t *f, uint8_t ch,
                                    uint16_t *out_bit_x0, uint16_t *out_w) {
    uint16_t code = (uint16_t)ch;
    if (code < f->first_ade || code > f->last_ade) {
        code = (f->first_ade <= 63u && 63u <= f->last_ade) ? 63u : f->first_ade; /* '?' fallback */
    }
    if (f->is_builtin) {
        uint16_t idx = (uint16_t)(code - 32u);
        uint16_t w = (f->builtin_kind == 0u) ? 6u : 8u;
        if (out_bit_x0) *out_bit_x0 = idx;
        if (out_w) *out_w = w;
        return w;
    }
    if (f->raw_buf && f->char_off_pos + (uint32_t)((code - f->first_ade + 2u) * 2u) <= f->raw_len) {
        uint32_t pos = f->char_off_pos + (uint32_t)(code - f->first_ade) * 2u;
        uint16_t x0 = f->is_big_endian ? vdi_get_be16(f->raw_buf + pos)
                                       : vdi_get_le16(f->raw_buf + pos);
        uint16_t x1 = f->is_big_endian ? vdi_get_be16(f->raw_buf + pos + 2u)
                                       : vdi_get_le16(f->raw_buf + pos + 2u);
        uint16_t w = (x1 >= x0) ? (uint16_t)(x1 - x0) : 0u;
        if (out_bit_x0) *out_bit_x0 = x0;
        if (out_w) *out_w = w;
        return w;
    }
    if (out_bit_x0) *out_bit_x0 = 0u;
    if (out_w) *out_w = f->max_cell_w;
    return f->max_cell_w;
}

static int vdi_font_glyph_pixel(const gem_vdi_font_t *f, uint16_t bit_x0,
                                uint16_t gx, uint16_t gy) {
    if (gy >= f->form_height) return 0;
    if (f->is_builtin) {
        uint8_t row = 0u;
        if (bit_x0 >= 95u || gx >= 8u) return 0;
        if (f->builtin_kind == 0u)      row = k_gem_vdi_font_6x6[bit_x0][gy];
        else if (f->builtin_kind == 1u) row = k_gem_vdi_font_8x8[bit_x0][gy];
        else if (k_gem_vdi_font_8x8[bit_x0][7] != 0u || bit_x0 == 27u) row = k_gem_vdi_font_8x8[bit_x0][gy >> 1];
        else                            row = (gy == 0u || gy == 15u) ? 0u : k_gem_vdi_font_8x8[bit_x0][(gy - 1u) >> 1];
        return (int)((row >> (7u - gx)) & 1u);
    }
    if (f->raw_buf) {
        uint32_t bx = (uint32_t)bit_x0 + (uint32_t)gx;
        uint32_t off = f->bitmap_pos + (uint32_t)gy * (uint32_t)f->form_width + (bx >> 3);
        if (off < f->raw_len) {
            return (int)((f->raw_buf[off] >> (7u - (bx & 7u))) & 1u);
        }
    }
    return 0;
}

static void vdi_measure_text(const gem_vdi_wk_t *wk, const uint8_t *text, uint16_t len,
                             int32_t *out_w, int32_t *out_h) {
    const gem_vdi_font_t *f = vdi_active_font(wk);
    int32_t total_w = 0;
    int32_t extra = 0;
    uint16_t i;
    if (!f) {
        if (out_w) *out_w = 0;
        if (out_h) *out_h = 0;
        return;
    }
    if (wk->text_effects & VDI_TF_THICKENED) extra += (int32_t)(f->thicken ? f->thicken : 1u);
    if (wk->text_effects & VDI_TF_OUTLINED)  extra += 2;
    for (i = 0u; i < len; ++i) {
        uint16_t gw = vdi_font_glyph_span(f, text[i], NULL, NULL);
        total_w += (int32_t)gw + extra;
    }
    if (wk->text_effects & VDI_TF_SKEWED) {
        total_w += (int32_t)(f->form_height / 4u);
    }
    if (out_w) *out_w = total_w;
    if (out_h) *out_h = (int32_t)f->form_height + ((wk->text_effects & VDI_TF_OUTLINED) ? 2 : 0);
}

static int32_t vdi_text_valign_offset(const gem_vdi_font_t *f, int16_t valign) {
    /* Distance from top of glyph cell (row 0) to the anchor line */
    switch (valign) {
        case VDI_TA_TOP:     return 0;
        case VDI_TA_ASCENT:  return (f->top > f->ascent) ? (int32_t)(f->top - f->ascent) : 0;
        case VDI_TA_HALF:    return (f->top > f->half)   ? (int32_t)(f->top - f->half)   : 0;
        case VDI_TA_BASE:    return (int32_t)f->top;
        case VDI_TA_DESCENT: return (int32_t)(f->top + f->descent);
        case VDI_TA_BOTTOM:  return (int32_t)(f->top + f->bottom);
        default:             return (int32_t)f->top;
    }
}

static VDI_NOINLINE void vdi_raster_gtext_ex(gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                             const uint8_t *text, uint16_t len,
                                             int32_t extra_char_px, int32_t extra_word_px,
                                             int32_t word_rem_px) {
    const gem_vdi_font_t *f = vdi_active_font(wk);
    uint16_t col = vdi_clamp_color(wk, wk->text_color);
    int32_t total_w = 0, total_h = 0;
    int32_t start_x = 0, start_y;
    int32_t pen_x = 0;
    int32_t rot = vdi_norm_angle(wk->text_rotation);
    int32_t thicken = (wk->text_effects & VDI_TF_THICKENED) ? (int32_t)(f && f->thicken ? f->thicken : 1u) : 0;
    int is_light = (wk->text_effects & VDI_TF_LIGHT) != 0u;
    int is_skew  = (wk->text_effects & VDI_TF_SKEWED) != 0u;
    int is_ul    = (wk->text_effects & VDI_TF_UNDERLINED) != 0u;
    int is_outl  = (wk->text_effects & VDI_TF_OUTLINED) != 0u;
    uint16_t i;
    if (!f || !text || len == 0u) return;

    vdi_measure_text(wk, text, len, &total_w, &total_h);
    if (wk->text_halign == VDI_TA_CENTER)      start_x = -(total_w / 2);
    else if (wk->text_halign == VDI_TA_RIGHT)  start_x = -total_w;
    else                                       start_x = 0;
    start_y = -vdi_text_valign_offset(f, wk->text_valign);

    for (i = 0u; i < len; ++i) {
        uint16_t bit_x0 = 0u, gw = 0u;
        uint16_t gx, gy;
        vdi_font_glyph_span(f, text[i], &bit_x0, &gw);

        for (gy = 0u; gy < f->form_height; ++gy) {
            int32_t skew_dx = is_skew ? (int32_t)((f->form_height - 1u - gy) / 4u) : 0;
            for (gx = 0u; gx < gw + (uint16_t)thicken; ++gx) {
                int on = 0;
                if (gx < gw && vdi_font_glyph_pixel(f, bit_x0, gx, gy)) on = 1;
                if (!on && thicken > 0 && gx >= (uint16_t)thicken && (gx - (uint16_t)thicken) < gw) {
                    if (vdi_font_glyph_pixel(f, bit_x0, (uint16_t)(gx - (uint16_t)thicken), gy)) on = 1;
                }
                if (is_outl) {
                    /* 4-neighbor dilated outline minus interior */
                    int n_on = 0;
                    if (!on) {
                        if (gx > 0u && gx - 1u < gw && vdi_font_glyph_pixel(f, bit_x0, (uint16_t)(gx - 1u), gy)) n_on = 1;
                        if (gx + 1u < gw && vdi_font_glyph_pixel(f, bit_x0, (uint16_t)(gx + 1u), gy)) n_on = 1;
                        if (gy > 0u && gx < gw && vdi_font_glyph_pixel(f, bit_x0, gx, (uint16_t)(gy - 1u))) n_on = 1;
                        if (gy + 1u < f->form_height && gx < gw && vdi_font_glyph_pixel(f, bit_x0, gx, (uint16_t)(gy + 1u))) n_on = 1;
                    }
                    on = n_on;
                }
                if (on) {
                    int32_t lx = start_x + pen_x + (int32_t)gx + skew_dx;
                    int32_t ly = start_y + (int32_t)gy;
                    int32_t dx_px, dy_px;
                    if (rot >= 450 && rot < 1350) {        /* 90 deg CCW */
                        dx_px = x + ly;
                        dy_px = y - lx;
                    } else if (rot >= 1350 && rot < 2250) { /* 180 deg */
                        dx_px = x - lx;
                        dy_px = y - ly;
                    } else if (rot >= 2250 && rot < 3150) { /* 270 deg */
                        dx_px = x - ly;
                        dy_px = y + lx;
                    } else {
                        dx_px = x + lx;
                        dy_px = y + ly;
                    }
                    if (!is_light || (((uint32_t)(dx_px + dy_px) & 1u) == 0u)) {
                        vdi_pixel_emit(wk, dx_px, dy_px, col);
                    }
                }
            }
        }
        pen_x += (int32_t)gw + thicken + (is_outl ? 2 : 0) + extra_char_px;
        if (text[i] == (uint8_t)' ') {
            pen_x += extra_word_px;
            if (word_rem_px > 0) {
                pen_x += 1;
                word_rem_px--;
            }
        }
    }

    if (is_ul && pen_x > 0) {
        int32_t ul_y = start_y + (int32_t)f->top + 1;
        if (rot < 450 || rot >= 3150) {
            vdi_hline_emit(wk, y + ul_y, x + start_x, x + start_x + pen_x - 1, col, 0xFFFFu);
        } else {
            vdi_raster_line_seg(wk, x, y, x, y - pen_x, col, 0xFFFFu, 1);
        }
    }
}

static void vdi_raster_gtext(gem_vdi_wk_t *wk, int32_t x, int32_t y,
                             const uint8_t *text, uint16_t len) {
    vdi_raster_gtext_ex(wk, x, y, text, len, 0, 0, 0);
}

static void vdi_raster_justified(gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                 const uint8_t *text, uint16_t len,
                                 int32_t target_len, int16_t word_space, int16_t char_space) {
    int32_t cur_w = 0, cur_h = 0;
    int32_t diff, extra_c = 0, extra_w = 0, rem_w = 0;
    uint16_t spaces = 0u, i;
    vdi_measure_text(wk, text, len, &cur_w, &cur_h);
    diff = target_len - cur_w;
    if (diff > 0 && len > 1u) {
        for (i = 0u; i < len; ++i) {
            if (text[i] == (uint8_t)' ') spaces++;
        }
        if (word_space && spaces > 0u) {
            extra_w = diff / (int32_t)spaces;
            rem_w = diff % (int32_t)spaces;
        } else if (char_space) {
            extra_c = diff / (int32_t)(len - 1u);
        }
    }
    vdi_raster_gtext_ex(wk, x, y, text, len, extra_c, extra_w, rem_w);
}

/* =========================================================================
 * Built-In Driver 3: Binary 0xFFFF v400 .GEM Metafile Driver (Device 31..39)
 * ========================================================================= */

static void meta_write_record(gem_vdi_wk_t *wk, int16_t op, int16_t sub_id,
                              const int32_t *pts, uint16_t n_pts,
                              const int16_t *intin, uint16_t n_intin) {
    uint16_t i;
    vdi_stream_put_le16(wk, op);
    vdi_stream_put_le16(wk, (int16_t)n_pts);
    vdi_stream_put_le16(wk, (int16_t)n_intin);
    vdi_stream_put_le16(wk, sub_id);
    for (i = 0u; i < n_pts; ++i) {
        vdi_stream_put_le16(wk, vdi_clamp_i16(pts[i * 2u]));
        vdi_stream_put_le16(wk, vdi_clamp_i16(pts[i * 2u + 1u]));
    }
    for (i = 0u; i < n_intin; ++i) {
        vdi_stream_put_le16(wk, intin[i]);
    }
}

static void meta_ensure_header(gem_vdi_wk_t *wk) {
    int16_t hdr[14];
    int i;
    if (wk->meta_header_written) return;
    wk->meta_header_written = 1u;
    hdr[0]  = (int16_t)0xFFFF; /* Magic 0xFFFF */
    hdr[1]  = 14;              /* Header length in words */
    hdr[2]  = 400;             /* GEM VDI v400 */
    hdr[3]  = 2;               /* RC coordinates (2 = Raster, 0 = NDC) */
    hdr[4]  = 0;               /* xmin */
    hdr[5]  = 0;               /* ymin */
    hdr[6]  = (int16_t)(wk->width > 0u ? wk->width - 1u : 639u);
    hdr[7]  = (int16_t)(wk->height > 0u ? wk->height - 1u : 479u);
    hdr[8]  = wk->meta_page_w_mm10 > 0 ? wk->meta_page_w_mm10 : 2100;
    hdr[9]  = wk->meta_page_h_mm10 > 0 ? wk->meta_page_h_mm10 : 1480;
    hdr[10] = 0;               /* llx */
    hdr[11] = (int16_t)(wk->height > 0u ? wk->height - 1u : 479u);
    hdr[12] = (int16_t)(wk->width > 0u ? wk->width - 1u : 639u);
    hdr[13] = 0;               /* ury */
    for (i = 0; i < 14; ++i) {
        vdi_stream_put_le16(wk, hdr[i]);
    }
}

static VDI_NOINLINE void meta_sync_i1(gem_vdi_wk_t *wk, int16_t *last, int16_t cur, int16_t op) {
    if (*last != cur) {
        meta_write_record(wk, op, 0, NULL, 0u, &cur, 1u);
        *last = cur;
    } else {
        wk->meta_dedup_skips++;
    }
}

static void meta_sync_wr_mode(gem_vdi_wk_t *wk) {
    meta_sync_i1(wk, &wk->meta_last_wr_mode, wk->wr_mode, VDI_OP_VSWR_MODE);
}

static VDI_NOINLINE void meta_sync_line_attrs(gem_vdi_wk_t *wk) {
    meta_ensure_header(wk);
    meta_sync_wr_mode(wk);
    meta_sync_i1(wk, &wk->meta_last_ltype, wk->line_type, VDI_OP_VSL_TYPE);
    if (wk->meta_last_lwidth != wk->line_width) {
        int32_t pt[2] = { wk->line_width, 0 };
        meta_write_record(wk, VDI_OP_VSL_WIDTH, 0, pt, 1u, NULL, 0u);
        wk->meta_last_lwidth = wk->line_width;
    } else { wk->meta_dedup_skips++; }
    meta_sync_i1(wk, &wk->meta_last_lcolor, wk->line_color, VDI_OP_VSL_COLOR);
    if (wk->meta_last_lbeg != wk->line_beg_end || wk->meta_last_lend != wk->line_end_end) {
        int16_t vals[2] = { wk->line_beg_end, wk->line_end_end };
        meta_write_record(wk, VDI_OP_VSL_ENDS, 0, NULL, 0u, vals, 2u);
        wk->meta_last_lbeg = wk->line_beg_end;
        wk->meta_last_lend = wk->line_end_end;
    } else { wk->meta_dedup_skips++; }
}

static VDI_NOINLINE void meta_sync_fill_attrs(gem_vdi_wk_t *wk) {
    meta_ensure_header(wk);
    meta_sync_wr_mode(wk);
    meta_sync_i1(wk, &wk->meta_last_finterior, wk->fill_interior, VDI_OP_VSF_INTERIOR);
    meta_sync_i1(wk, &wk->meta_last_fstyle, wk->fill_style, VDI_OP_VSF_STYLE);
    meta_sync_i1(wk, &wk->meta_last_fcolor, wk->fill_color, VDI_OP_VSF_COLOR);
    meta_sync_i1(wk, &wk->meta_last_fperim, wk->fill_perimeter, VDI_OP_VSF_PERIMETER);
}

static VDI_NOINLINE void meta_sync_text_attrs(gem_vdi_wk_t *wk) {
    meta_ensure_header(wk);
    meta_sync_wr_mode(wk);
    meta_sync_i1(wk, &wk->meta_last_tfont, wk->text_font, VDI_OP_VST_FONT);
    meta_sync_i1(wk, &wk->meta_last_tcolor, wk->text_color, VDI_OP_VST_COLOR);
    if (wk->meta_last_theight != wk->text_height) {
        int32_t pt[2] = { 0, wk->text_height };
        meta_write_record(wk, VDI_OP_VST_HEIGHT, 0, pt, 1u, NULL, 0u);
        wk->meta_last_theight = wk->text_height;
    } else { wk->meta_dedup_skips++; }
    meta_sync_i1(wk, &wk->meta_last_trot, wk->text_rotation, VDI_OP_VST_ROTATION);
    if (wk->meta_last_thalign != wk->text_halign || wk->meta_last_tvalign != wk->text_valign) {
        int16_t vals[2] = { wk->text_halign, wk->text_valign };
        meta_write_record(wk, VDI_OP_VST_ALIGNMENT, 0, NULL, 0u, vals, 2u);
        wk->meta_last_thalign = wk->text_halign;
        wk->meta_last_tvalign = wk->text_valign;
    } else { wk->meta_dedup_skips++; }
    meta_sync_i1(wk, &wk->meta_last_teffects, (int16_t)wk->text_effects, VDI_OP_VST_EFFECTS);
}

static void meta_drv_close(gem_vdi_wk_t *wk) {
    meta_ensure_header(wk);
    /* Canonical 0xFFFF EOF sentinel record */
    vdi_stream_put_le16(wk, (int16_t)0xFFFF);
}

static void meta_drv_clear(gem_vdi_wk_t *wk) {
    meta_ensure_header(wk);
    meta_write_record(wk, VDI_OP_CLRWK, 0, NULL, 0u, NULL, 0u);
}

static void meta_drv_pline(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    meta_sync_line_attrs(wk);
    meta_write_record(wk, VDI_OP_PLINE, 0, xy, count, NULL, 0u);
}

static void meta_drv_pmarker(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    int16_t mt = wk->marker_type, mc = wk->marker_color;
    int32_t mh[2] = { 0, wk->marker_height };
    meta_ensure_header(wk);
    meta_write_record(wk, VDI_OP_VSM_TYPE, 0, NULL, 0u, &mt, 1u);
    meta_write_record(wk, VDI_OP_VSM_HEIGHT, 0, mh, 1u, NULL, 0u);
    meta_write_record(wk, VDI_OP_VSM_COLOR, 0, NULL, 0u, &mc, 1u);
    meta_write_record(wk, VDI_OP_PMARKER, 0, xy, count, NULL, 0u);
}

static void meta_drv_fillarea(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    meta_sync_fill_attrs(wk);
    meta_write_record(wk, VDI_OP_FILLAREA, 0, xy, count, NULL, 0u);
}

static void meta_drv_gdp(gem_vdi_wk_t *wk, int16_t sub_id, const int32_t *xy, uint16_t n_pts,
                         const int16_t *intin, uint16_t n_intin) {
    if (sub_id == VDI_GDP_ARC || sub_id == VDI_GDP_ELLARC || sub_id == VDI_GDP_RBOX) {
        meta_sync_line_attrs(wk);
    } else if (sub_id == VDI_GDP_JUSTIFIED) {
        meta_sync_text_attrs(wk);
    } else {
        meta_sync_fill_attrs(wk);
    }
    meta_write_record(wk, VDI_OP_GDP, sub_id, xy, n_pts, intin, n_intin);
}

static void meta_drv_gtext(gem_vdi_wk_t *wk, int32_t x, int32_t y, const uint8_t *text, uint16_t len) {
    int32_t pt[2] = { x, y };
    int16_t words[256];
    uint16_t n = len > 256u ? 256u : len;
    uint16_t i;
    meta_sync_text_attrs(wk);
    for (i = 0u; i < n; ++i) words[i] = (int16_t)text[i];
    meta_write_record(wk, VDI_OP_GTEXT, 0, pt, 1u, words, n);
}

static void meta_drv_bez(gem_vdi_wk_t *wk, int is_fill, const int32_t *xy,
                         const uint8_t *bezarr, uint16_t count) {
    int16_t barr[GEM_VDI_MAX_POLY_VERTS];
    uint16_t n = count > GEM_VDI_MAX_POLY_VERTS ? GEM_VDI_MAX_POLY_VERTS : count;
    uint16_t i;
    if (n < 2u) return;
    if (is_fill) meta_sync_fill_attrs(wk);
    else         meta_sync_line_attrs(wk);
    for (i = 0u; i < n; ++i) barr[i] = bezarr ? (int16_t)bezarr[i] : 0;
    meta_write_record(wk, is_fill ? VDI_OP_FILLAREA : VDI_OP_PLINE, 13, xy, n, barr, n);
}

static void meta_drv_set_clip(gem_vdi_wk_t *wk) {
    int32_t pts[4] = { wk->clip_user.x0, wk->clip_user.y0, wk->clip_user.x1, wk->clip_user.y1 };
    int16_t fl = (int16_t)wk->clip_on;
    meta_ensure_header(wk);
    meta_write_record(wk, VDI_OP_VS_CLIP, 0, pts, 2u, &fl, 1u);
}

static void meta_drv_set_color(gem_vdi_wk_t *wk, uint16_t idx, uint16_t r, uint16_t g, uint16_t b) {
    int16_t vals[4] = { (int16_t)idx, (int16_t)r, (int16_t)g, (int16_t)b };
    meta_ensure_header(wk);
    meta_write_record(wk, VDI_OP_VS_COLOR, 0, NULL, 0u, vals, 4u);
}

static const gem_vdi_driver_ops_t k_drv_metafile_gem = {
    "GEM_METAFILE_V400",
    31, 39, 4,
    NULL, meta_drv_close, meta_drv_clear, NULL,
    meta_drv_pline, meta_drv_pmarker, meta_drv_fillarea, meta_drv_gdp,
    meta_drv_gtext, meta_drv_bez, meta_drv_set_clip, meta_drv_set_color,
    NULL, NULL, NULL
};

/* =========================================================================
 * Built-In Driver 4: Lossless SVG 1.1 Vector Stream Driver (Device 41..49)
 * ========================================================================= */

static VDI_COLD void svg_ensure_header(gem_vdi_wk_t *wk) {
    if (wk->svg_header_written) return;
    wk->svg_header_written = 1u;
    vdi_stream_puts(wk, "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"");
    vdi_stream_put_i32(wk, (int32_t)wk->width);
    vdi_stream_puts(wk, "\" height=\"");
    vdi_stream_put_i32(wk, (int32_t)wk->height);
    vdi_stream_puts(wk, "\" viewBox=\"0 0 ");
    vdi_stream_put_i32(wk, (int32_t)wk->width);
    vdi_stream_puts(wk, " ");
    vdi_stream_put_i32(wk, (int32_t)wk->height);
    vdi_stream_puts(wk, "\">\n");
}

static VDI_COLD void svg_emit_clip_attr(gem_vdi_wk_t *wk) {
    if (wk->clip_on && wk->svg_clip_id > 0u) {
        vdi_stream_puts(wk, " clip-path=\"url(#vdi-clip-");
        vdi_stream_put_i32(wk, (int32_t)wk->svg_clip_id);
        vdi_stream_puts(wk, ")\"");
    }
}

static VDI_COLD uint32_t svg_emit_pattern_def(gem_vdi_wk_t *wk, uint16_t col_idx) {
    uint32_t pid = ++wk->svg_pat_id;
    uint32_t col = wk->palette_argb[col_idx & 0xFFu];
    int32_t row, bit;
    vdi_stream_puts(wk, "<defs><pattern id=\"vdi-pat-");
    vdi_stream_put_i32(wk, (int32_t)pid);
    vdi_stream_puts(wk, "\" width=\"16\" height=\"16\" patternUnits=\"userSpaceOnUse\">");
    for (row = 0; row < 16; ++row) {
        uint16_t bits = vdi_pattern_row(wk, row);
        if (bits == 0u) continue;
        for (bit = 0; bit < 16; ++bit) {
            if ((bits >> (15 - bit)) & 1u) {
                vdi_stream_puts(wk, "<rect x=\"");
                vdi_stream_put_i32(wk, bit);
                vdi_stream_puts(wk, "\" y=\"");
                vdi_stream_put_i32(wk, row);
                vdi_stream_puts(wk, "\" width=\"1\" height=\"1\" fill=\"");
                vdi_stream_put_hex_rgb(wk, col);
                vdi_stream_puts(wk, "\"/>");
            }
        }
    }
    vdi_stream_puts(wk, "</pattern></defs>\n");
    return pid;
}

static VDI_COLD void svg_emit_fill_stroke_attrs(gem_vdi_wk_t *wk, uint16_t col_idx, uint32_t pat_id) {
    uint32_t col = wk->palette_argb[col_idx & 0xFFu];
    if (wk->fill_interior == VDI_FIS_HOLLOW) {
        vdi_stream_puts(wk, " fill=\"none\" stroke=\"");
        vdi_stream_put_hex_rgb(wk, col);
        vdi_stream_puts(wk, "\" stroke-width=\"1\"");
    } else {
        if (pat_id > 0u) {
            vdi_stream_puts(wk, " fill=\"url(#vdi-pat-");
            vdi_stream_put_i32(wk, (int32_t)pat_id);
            vdi_stream_puts(wk, ")\"");
        } else {
            vdi_stream_puts(wk, " fill=\"");
            vdi_stream_put_hex_rgb(wk, col);
            vdi_stream_puts(wk, "\"");
        }
        if (wk->fill_perimeter) {
            vdi_stream_puts(wk, " stroke=\"");
            vdi_stream_put_hex_rgb(wk, col);
            vdi_stream_puts(wk, "\" stroke-width=\"1\"");
        } else {
            vdi_stream_puts(wk, " stroke=\"none\"");
        }
    }
}

static VDI_COLD void svg_drv_close(gem_vdi_wk_t *wk) {
    svg_ensure_header(wk);
    vdi_stream_puts(wk, "</svg>\n");
}

static VDI_COLD void svg_drv_clear(gem_vdi_wk_t *wk) {
    svg_ensure_header(wk);
    vdi_stream_puts(wk, "<rect x=\"0\" y=\"0\" width=\"");
    vdi_stream_put_i32(wk, (int32_t)wk->width);
    vdi_stream_puts(wk, "\" height=\"");
    vdi_stream_put_i32(wk, (int32_t)wk->height);
    vdi_stream_puts(wk, "\" fill=\"");
    vdi_stream_put_hex_rgb(wk, wk->palette_argb[0]);
    vdi_stream_puts(wk, "\"/>\n");
}

static VDI_COLD void svg_drv_set_clip(gem_vdi_wk_t *wk) {
    svg_ensure_header(wk);
    if (!wk->clip_on) return;
    wk->svg_clip_id++;
    vdi_stream_puts(wk, "<defs><clipPath id=\"vdi-clip-");
    vdi_stream_put_i32(wk, (int32_t)wk->svg_clip_id);
    vdi_stream_puts(wk, "\"><rect x=\"");
    vdi_stream_put_i32(wk, wk->clip_eff.x0);
    vdi_stream_puts(wk, "\" y=\"");
    vdi_stream_put_i32(wk, wk->clip_eff.y0);
    vdi_stream_puts(wk, "\" width=\"");
    vdi_stream_put_i32(wk, wk->clip_eff.x1 - wk->clip_eff.x0 + 1);
    vdi_stream_puts(wk, "\" height=\"");
    vdi_stream_put_i32(wk, wk->clip_eff.y1 - wk->clip_eff.y0 + 1);
    vdi_stream_puts(wk, "\"/></clipPath></defs>\n");
}

static VDI_COLD void svg_drv_pline(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    uint16_t col = vdi_clamp_color(wk, wk->line_color);
    uint16_t i;
    svg_ensure_header(wk);
    vdi_stream_puts(wk, "<polyline fill=\"none\" stroke=\"");
    vdi_stream_put_hex_rgb(wk, wk->palette_argb[col]);
    vdi_stream_puts(wk, "\" stroke-width=\"");
    vdi_stream_put_i32(wk, wk->line_width > 0 ? wk->line_width : 1);
    vdi_stream_puts(wk, "\"");
    if (wk->line_type == 2)      vdi_stream_puts(wk, " stroke-dasharray=\"12,4\"");
    else if (wk->line_type == 3) vdi_stream_puts(wk, " stroke-dasharray=\"2,2\"");
    else if (wk->line_type == 4) vdi_stream_puts(wk, " stroke-dasharray=\"7,3,2,3\"");
    else if (wk->line_type == 5) vdi_stream_puts(wk, " stroke-dasharray=\"8,8\"");
    else if (wk->line_type == 6) vdi_stream_puts(wk, " stroke-dasharray=\"6,2,2,2,2,2\"");
    svg_emit_clip_attr(wk);
    vdi_stream_puts(wk, " points=\"");
    for (i = 0u; i < count; ++i) {
        if (i > 0u) vdi_stream_puts(wk, " ");
        vdi_stream_put_i32(wk, xy[i * 2u]);
        vdi_stream_puts(wk, ",");
        vdi_stream_put_i32(wk, xy[i * 2u + 1u]);
    }
    vdi_stream_puts(wk, "\"/>\n");
}

static VDI_COLD void svg_drv_pmarker(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    uint16_t col = vdi_clamp_color(wk, wk->marker_color);
    int32_t r = (wk->marker_height > 2) ? (wk->marker_height / 2) : 2;
    uint16_t i;
    svg_ensure_header(wk);
    for (i = 0u; i < count; ++i) {
        int32_t cx = xy[i * 2u], cy = xy[i * 2u + 1u];
        vdi_stream_puts(wk, "<path fill=\"none\" stroke=\"");
        vdi_stream_put_hex_rgb(wk, wk->palette_argb[col]);
        vdi_stream_puts(wk, "\" stroke-width=\"1\"");
        svg_emit_clip_attr(wk);
        vdi_stream_puts(wk, " d=\"M ");
        vdi_stream_put_i32(wk, cx - r); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, cy);
        vdi_stream_puts(wk, " L ");
        vdi_stream_put_i32(wk, cx + r); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, cy);
        vdi_stream_puts(wk, " M ");
        vdi_stream_put_i32(wk, cx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, cy - r);
        vdi_stream_puts(wk, " L ");
        vdi_stream_put_i32(wk, cx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, cy + r);
        vdi_stream_puts(wk, "\"/>\n");
    }
}

static VDI_COLD void svg_drv_fillarea(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count) {
    uint16_t col = vdi_clamp_color(wk, wk->fill_color);
    uint32_t pid = 0u;
    uint16_t i;
    svg_ensure_header(wk);
    if (wk->fill_interior == VDI_FIS_PATTERN || wk->fill_interior == VDI_FIS_HATCH ||
        wk->fill_interior == VDI_FIS_USER) {
        pid = svg_emit_pattern_def(wk, col);
    }
    vdi_stream_puts(wk, "<polygon");
    svg_emit_fill_stroke_attrs(wk, col, pid);
    svg_emit_clip_attr(wk);
    vdi_stream_puts(wk, " points=\"");
    for (i = 0u; i < count; ++i) {
        if (i > 0u) vdi_stream_puts(wk, " ");
        vdi_stream_put_i32(wk, xy[i * 2u]);
        vdi_stream_puts(wk, ",");
        vdi_stream_put_i32(wk, xy[i * 2u + 1u]);
    }
    vdi_stream_puts(wk, "\"/>\n");
}

static VDI_COLD void svg_emit_arc_path(gem_vdi_wk_t *wk, int32_t cx, int32_t cy,
                              int32_t rx, int32_t ry, int32_t sang, int32_t eang,
                              int is_pie) {
    int32_t a0 = vdi_norm_angle(sang);
    int32_t a1 = vdi_norm_angle(eang);
    int32_t sweep = a1 - a0;
    uint16_t col = vdi_clamp_color(wk, is_pie ? wk->fill_color : wk->line_color);
    uint32_t pid = 0u;
    int32_t sx, sy, ex, ey;
    if (sweep <= 0) sweep += 3600;
    svg_ensure_header(wk);
    if (is_pie && (wk->fill_interior == VDI_FIS_PATTERN || wk->fill_interior == VDI_FIS_HATCH ||
                   wk->fill_interior == VDI_FIS_USER)) {
        pid = svg_emit_pattern_def(wk, col);
    }
    sx = cx + vdi_scale_q15(rx, vdi_cos_q15(a0));
    sy = cy - vdi_scale_q15(ry, vdi_sin_q15(a0));
    ex = cx + vdi_scale_q15(rx, vdi_cos_q15(a1));
    ey = cy - vdi_scale_q15(ry, vdi_sin_q15(a1));

    vdi_stream_puts(wk, "<path");
    if (is_pie) {
        svg_emit_fill_stroke_attrs(wk, col, pid);
    } else {
        vdi_stream_puts(wk, " fill=\"none\" stroke=\"");
        vdi_stream_put_hex_rgb(wk, wk->palette_argb[col]);
        vdi_stream_puts(wk, "\" stroke-width=\"");
        vdi_stream_put_i32(wk, wk->line_width > 0 ? wk->line_width : 1);
        vdi_stream_puts(wk, "\"");
    }
    svg_emit_clip_attr(wk);
    vdi_stream_puts(wk, " d=\"");
    if (is_pie) {
        vdi_stream_puts(wk, "M "); vdi_stream_put_i32(wk, cx);
        vdi_stream_puts(wk, " ");  vdi_stream_put_i32(wk, cy);
        vdi_stream_puts(wk, " L ");
    } else {
        vdi_stream_puts(wk, "M ");
    }
    vdi_stream_put_i32(wk, sx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, sy);

    /* SVG Essentials App. F: split >=3600 full ellipses into two 180-deg arcs; CCW on Y-down => sweep=0 */
    if (sweep >= 3600) {
        int32_t mid_a = vdi_norm_angle(a0 + 1800);
        int32_t mx = cx + vdi_scale_q15(rx, vdi_cos_q15(mid_a));
        int32_t my = cy - vdi_scale_q15(ry, vdi_sin_q15(mid_a));
        vdi_stream_puts(wk, " A "); vdi_stream_put_i32(wk, rx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, ry);
        vdi_stream_puts(wk, " 0 0 0 "); vdi_stream_put_i32(wk, mx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, my);
        vdi_stream_puts(wk, " A "); vdi_stream_put_i32(wk, rx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, ry);
        vdi_stream_puts(wk, " 0 0 0 "); vdi_stream_put_i32(wk, sx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, sy);
    } else {
        int large_arc = (sweep > 1800) ? 1 : 0;
        vdi_stream_puts(wk, " A "); vdi_stream_put_i32(wk, rx); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, ry);
        vdi_stream_puts(wk, " 0 "); vdi_stream_put_i32(wk, large_arc);
        vdi_stream_puts(wk, " 0 "); vdi_stream_put_i32(wk, ex); vdi_stream_puts(wk, " "); vdi_stream_put_i32(wk, ey);
    }
    if (is_pie) vdi_stream_puts(wk, " Z");
    vdi_stream_puts(wk, "\"/>\n");
}

static VDI_COLD void svg_drv_gtext(gem_vdi_wk_t *wk, int32_t x, int32_t y, const uint8_t *text, uint16_t len) {
    uint16_t col = vdi_clamp_color(wk, wk->text_color);
    uint8_t cs = gem_vdi_charset_for_font_id(wk->text_font);
    uint16_t i;
    svg_ensure_header(wk);
    vdi_stream_puts(wk, "<text x=\"");
    vdi_stream_put_i32(wk, x);
    vdi_stream_puts(wk, "\" y=\"");
    vdi_stream_put_i32(wk, y);
    vdi_stream_puts(wk, "\" fill=\"");
    vdi_stream_put_hex_rgb(wk, wk->palette_argb[col]);
    if (cs == GEM_VDI_CHARSET_SYMBOL) {
        vdi_stream_puts(wk, "\" font-family=\"Symbol, serif\" font-size=\"");
    } else if (cs == GEM_VDI_CHARSET_WOMBATS) {
        vdi_stream_puts(wk, "\" font-family=\"Zapf Dingbats, sans-serif\" font-size=\"");
    } else {
        vdi_stream_puts(wk, "\" font-family=\"monospace\" font-size=\"");
    }
    vdi_stream_put_i32(wk, wk->text_height > 0 ? wk->text_height : 12);
    vdi_stream_puts(wk, "\"");
    if (wk->text_halign == VDI_TA_CENTER)      vdi_stream_puts(wk, " text-anchor=\"middle\"");
    else if (wk->text_halign == VDI_TA_RIGHT)  vdi_stream_puts(wk, " text-anchor=\"end\"");
    else                                       vdi_stream_puts(wk, " text-anchor=\"start\"");
    if (wk->text_effects & VDI_TF_THICKENED)   vdi_stream_puts(wk, " font-weight=\"bold\"");
    if (wk->text_effects & VDI_TF_SKEWED)      vdi_stream_puts(wk, " font-style=\"italic\"");
    if (wk->text_effects & VDI_TF_UNDERLINED)  vdi_stream_puts(wk, " text-decoration=\"underline\"");
    svg_emit_clip_attr(wk);
    vdi_stream_puts(wk, ">");
    for (i = 0u; i < len; ++i) {
        uint8_t c = text[i];
        uint16_t cp = gem_vdi_code_to_unicode(cs, c, wk->text_dialect);
        if (cp == 0u && c == 32u) cp = 0x0020u;
        if (cp == (uint16_t)'<') vdi_stream_puts(wk, "&lt;");
        else if (cp == (uint16_t)'>') vdi_stream_puts(wk, "&gt;");
        else if (cp == (uint16_t)'&') vdi_stream_puts(wk, "&amp;");
        else if (cp >= 32u && cp < 127u) {
            uint8_t b = (uint8_t)cp;
            vdi_stream_write(wk, &b, 1u);
        } else if (cp >= 128u) {
            vdi_stream_put_xml_cp(wk, cp);
        }
    }
    vdi_stream_puts(wk, "</text>\n");
}

static VDI_COLD void svg_drv_gdp(gem_vdi_wk_t *wk, int16_t sub_id, const int32_t *xy, uint16_t n_pts,
                        const int16_t *intin, uint16_t n_intin) {
    uint16_t col = vdi_clamp_color(wk, wk->fill_color);
    uint32_t pid = 0u;
    svg_ensure_header(wk);
    if (sub_id == VDI_GDP_BAR || sub_id == VDI_GDP_RFBOX || sub_id == VDI_GDP_RBOX) {
        int32_t x0, y0, x1, y1, rx = 0;
        if (n_pts < 2u) return;
        x0 = xy[0] < xy[2] ? xy[0] : xy[2];
        x1 = xy[0] < xy[2] ? xy[2] : xy[0];
        y0 = xy[1] < xy[3] ? xy[1] : xy[3];
        y1 = xy[1] < xy[3] ? xy[3] : xy[1];
        if (sub_id == VDI_GDP_RBOX || sub_id == VDI_GDP_RFBOX) {
            rx = (x1 - x0) / 6;
            if (rx > 20) rx = 20;
        }
        if (sub_id != VDI_GDP_RBOX &&
            (wk->fill_interior == VDI_FIS_PATTERN || wk->fill_interior == VDI_FIS_HATCH ||
             wk->fill_interior == VDI_FIS_USER)) {
            pid = svg_emit_pattern_def(wk, col);
        }
        vdi_stream_puts(wk, "<rect x=\""); vdi_stream_put_i32(wk, x0);
        vdi_stream_puts(wk, "\" y=\"");    vdi_stream_put_i32(wk, y0);
        vdi_stream_puts(wk, "\" width=\""); vdi_stream_put_i32(wk, x1 - x0);
        vdi_stream_puts(wk, "\" height=\""); vdi_stream_put_i32(wk, y1 - y0);
        vdi_stream_puts(wk, "\"");
        if (rx > 0) {
            vdi_stream_puts(wk, " rx=\""); vdi_stream_put_i32(wk, rx);
            vdi_stream_puts(wk, "\" ry=\""); vdi_stream_put_i32(wk, rx);
            vdi_stream_puts(wk, "\"");
        }
        if (sub_id == VDI_GDP_RBOX) {
            uint16_t lc = vdi_clamp_color(wk, wk->line_color);
            vdi_stream_puts(wk, " fill=\"none\" stroke=\"");
            vdi_stream_put_hex_rgb(wk, wk->palette_argb[lc]);
            vdi_stream_puts(wk, "\" stroke-width=\"");
            vdi_stream_put_i32(wk, wk->line_width > 0 ? wk->line_width : 1);
            vdi_stream_puts(wk, "\"");
        } else {
            svg_emit_fill_stroke_attrs(wk, col, pid);
        }
        svg_emit_clip_attr(wk);
        vdi_stream_puts(wk, "/>\n");
    } else if (sub_id == VDI_GDP_CIRCLE && n_pts >= 3u) {
        if (wk->fill_interior == VDI_FIS_PATTERN || wk->fill_interior == VDI_FIS_HATCH ||
            wk->fill_interior == VDI_FIS_USER) {
            pid = svg_emit_pattern_def(wk, col);
        }
        vdi_stream_puts(wk, "<circle cx=\""); vdi_stream_put_i32(wk, xy[0]);
        vdi_stream_puts(wk, "\" cy=\"");     vdi_stream_put_i32(wk, xy[1]);
        vdi_stream_puts(wk, "\" r=\"");      vdi_stream_put_i32(wk, vdi_abs32(xy[4]));
        vdi_stream_puts(wk, "\"");
        svg_emit_fill_stroke_attrs(wk, col, pid);
        svg_emit_clip_attr(wk);
        vdi_stream_puts(wk, "/>\n");
    } else if (sub_id == VDI_GDP_ELLIPSE && n_pts >= 2u) {
        /* Split full ellipse into pure SVG <path> with two 180-deg arcs (zero <ellipse> tags) */
        svg_emit_arc_path(wk, xy[0], xy[1], vdi_abs32(xy[2]), vdi_abs32(xy[3]), 0, 3600, 1);
    } else if ((sub_id == VDI_GDP_ARC || sub_id == VDI_GDP_PIESLICE) && n_pts >= 4u && n_intin >= 2u) {
        svg_emit_arc_path(wk, xy[0], xy[1], vdi_abs32(xy[6]), vdi_abs32(xy[6]),
                          intin[0], intin[1], sub_id == VDI_GDP_PIESLICE);
    } else if ((sub_id == VDI_GDP_ELLARC || sub_id == VDI_GDP_ELLPIE) && n_pts >= 2u && n_intin >= 2u) {
        svg_emit_arc_path(wk, xy[0], xy[1], vdi_abs32(xy[2]), vdi_abs32(xy[3]),
                          intin[0], intin[1], sub_id == VDI_GDP_ELLPIE);
    } else if (sub_id == VDI_GDP_JUSTIFIED && n_pts >= 2u && n_intin >= 2u) {
        uint8_t txt[256];
        uint16_t k, tlen = (uint16_t)(n_intin - 2u);
        if (tlen > 256u) tlen = 256u;
        for (k = 0u; k < tlen; ++k) txt[k] = (uint8_t)(intin[2u + k] & 0xFF);
        svg_drv_gtext(wk, xy[0], xy[1], txt, tlen);
    }
}

static VDI_COLD void svg_drv_bez(gem_vdi_wk_t *wk, int is_fill, const int32_t *xy,
                        const uint8_t *bezarr, uint16_t count) {
    uint16_t col = vdi_clamp_color(wk, is_fill ? wk->fill_color : wk->line_color);
    uint32_t pid = 0u;
    uint16_t i = 0u;
    if (count < 2u) return;
    svg_ensure_header(wk);
    if (is_fill && (wk->fill_interior == VDI_FIS_PATTERN || wk->fill_interior == VDI_FIS_HATCH ||
                    wk->fill_interior == VDI_FIS_USER)) {
        pid = svg_emit_pattern_def(wk, col);
    }
    vdi_stream_puts(wk, "<path");
    if (is_fill) {
        svg_emit_fill_stroke_attrs(wk, col, pid);
    } else {
        vdi_stream_puts(wk, " fill=\"none\" stroke=\"");
        vdi_stream_put_hex_rgb(wk, wk->palette_argb[col]);
        vdi_stream_puts(wk, "\" stroke-width=\"");
        vdi_stream_put_i32(wk, wk->line_width > 0 ? wk->line_width : 1);
        vdi_stream_puts(wk, "\"");
    }
    svg_emit_clip_attr(wk);
    vdi_stream_puts(wk, " d=\"");
    while (i < count) {
        uint8_t fl = bezarr ? bezarr[i] : 0u;
        if (i == 0u || (fl & 0x02u)) {
            vdi_stream_puts(wk, i == 0u ? "M " : " M ");
            vdi_stream_put_i32(wk, xy[i * 2u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[i * 2u + 1u]);
        }
        if ((fl & 0x01u) && (uint32_t)i + 3u < (uint32_t)count) {
            vdi_stream_puts(wk, " C ");
            vdi_stream_put_i32(wk, xy[(i + 1u) * 2u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[(i + 1u) * 2u + 1u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[(i + 2u) * 2u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[(i + 2u) * 2u + 1u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[(i + 3u) * 2u]); vdi_stream_puts(wk, " ");
            vdi_stream_put_i32(wk, xy[(i + 3u) * 2u + 1u]);
            i = (uint16_t)(i + 3u);
        } else {
            if (i + 1u < count) {
                uint8_t nf = bezarr ? bezarr[i + 1u] : 0u;
                if (!(nf & 0x02u)) {
                    vdi_stream_puts(wk, " L ");
                    vdi_stream_put_i32(wk, xy[(i + 1u) * 2u]); vdi_stream_puts(wk, " ");
                    vdi_stream_put_i32(wk, xy[(i + 1u) * 2u + 1u]);
                }
            }
            i++;
        }
    }
    if (is_fill) vdi_stream_puts(wk, " Z");
    vdi_stream_puts(wk, "\"/>\n");
}

static const gem_vdi_driver_ops_t k_drv_svg_vector = {
    "GEM_SVG_VECTOR_1_1",
    41, 49, 0,
    NULL, svg_drv_close, svg_drv_clear, NULL,
    svg_drv_pline, svg_drv_pmarker, svg_drv_fillarea, svg_drv_gdp,
    svg_drv_gtext, svg_drv_bez, svg_drv_set_clip, NULL,
    NULL, NULL, NULL
};

/* =========================================================================
 * Built-In Drivers 5 & 6: MEMORY.SYS (61..69) & IMG.SYS Raster Sink (91..99)
 * ========================================================================= */

static void mem_drv_clear(gem_vdi_wk_t *wk) {
    if (wk->surface.fd_nplanes == 1u) mono1_clear(wk);
    else                              fb_argb32_clear(wk);
}

static void mem_drv_hline(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                          uint16_t color_idx, uint16_t pattern_row) {
    if (wk->surface.fd_nplanes == 1u) mono1_hline(wk, y, x0, x1, color_idx, pattern_row);
    else                              fb_argb32_hline(wk, y, x0, x1, color_idx, pattern_row);
}

static void mem_drv_put_pixel(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx) {
    if (wk->surface.fd_nplanes == 1u) mono1_put_pixel(wk, x, y, color_idx);
    else                              fb_argb32_put_pixel(wk, x, y, color_idx);
}

static int32_t mem_drv_get_pixel(const gem_vdi_wk_t *wk, int32_t x, int32_t y,
                                 uint32_t *out_pel, uint16_t *out_idx) {
    if (wk->surface.fd_nplanes == 1u) return mono1_get_pixel(wk, x, y, out_pel, out_idx);
    return fb_argb32_get_pixel(wk, x, y, out_pel, out_idx);
}

static const gem_vdi_driver_ops_t k_drv_memory_offscreen = {
    "GEM_MEMORY_OFFSCREEN",
    61, 69, 0,
    NULL, NULL, mem_drv_clear, NULL,
    NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    mem_drv_hline, mem_drv_put_pixel, mem_drv_get_pixel
};

static void vdi_stream_put_be16(gem_vdi_wk_t *wk, uint16_t v) {
    uint8_t b[2];
    b[0] = (uint8_t)((v >> 8) & 0xFFu);
    b[1] = (uint8_t)(v & 0xFFu);
    vdi_stream_write(wk, b, 2u);
}

/* Flush IMG.SYS raster sink framebuffer to authentic big-endian GEM .IMG RLE */
static VDI_COLD void img_drv_flush(gem_vdi_wk_t *wk) {
    uint16_t w, h, row_bytes, y, bx;
    if (!wk->surface.fd_addr || (!wk->stream_buf && !wk->write_fn)) return;
    w = wk->surface.fd_w;
    h = wk->surface.fd_h;
    if (w == 0u || h == 0u) return;
    row_bytes = (uint16_t)((w + 7u) >> 3);
    wk->stream_len = 0u;
    wk->stream_overflow = 0u;
    /* Standard 8-word big-endian GEM .IMG header (1-plane monochrome) */
    vdi_stream_put_be16(wk, 1u);   /* version */
    vdi_stream_put_be16(wk, 8u);   /* header_words */
    vdi_stream_put_be16(wk, 1u);   /* planes */
    vdi_stream_put_be16(wk, 2u);   /* pattern_len */
    vdi_stream_put_be16(wk, 85u);  /* pixel_w_um */
    vdi_stream_put_be16(wk, 85u);  /* pixel_h_um */
    vdi_stream_put_be16(wk, w);    /* scan_w */
    vdi_stream_put_be16(wk, h);    /* scan_h */
    for (y = 0u; y < h; ++y) {
        uint16_t pos = 0u;
        while (pos < row_bytes) {
            uint16_t chunk = (uint16_t)(row_bytes - pos);
            uint8_t hdr[2];
            if (chunk > 127u) chunk = 127u;
            hdr[0] = 0x80u; /* literal bit-string */
            hdr[1] = (uint8_t)chunk;
            vdi_stream_write(wk, hdr, 2u);
            for (bx = 0u; bx < chunk; ++bx) {
                uint8_t byte_val = 0u;
                uint16_t bit;
                for (bit = 0u; bit < 8u; ++bit) {
                    uint16_t px = (uint16_t)((pos + bx) * 8u + bit);
                    if (px < w) {
                        uint32_t pel = 0u;
                        uint16_t idx = 0u;
                        if (mem_drv_get_pixel(wk, (int32_t)px, (int32_t)y, &pel, &idx) == GEM_VDI_OK) {
                            if (idx != 0u) byte_val |= (uint8_t)(0x80u >> bit);
                        }
                    }
                }
                vdi_stream_write(wk, &byte_val, 1u);
            }
            pos = (uint16_t)(pos + chunk);
        }
    }
}

static const gem_vdi_driver_ops_t k_drv_img_raster = {
    "GEM_IMG_RASTER_SINK",
    91, 99, 0,
    NULL, img_drv_flush, mem_drv_clear, img_drv_flush,
    NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL,
    mem_drv_hline, mem_drv_put_pixel, mem_drv_get_pixel
};

/* =========================================================================
 * Raster Ops: vro_cpyfm (16 ops), vrt_cpyfm (4 modes), vr_trnfm
 * ========================================================================= */

static uint32_t mfdb_read_px(const gem_vdi_mfdb_t *m, int32_t x, int32_t y) {
    if (!m || !m->fd_addr || x < 0 || y < 0 || x >= (int32_t)m->fd_w || y >= (int32_t)m->fd_h) {
        return 0u;
    }
    if (m->fd_nplanes == 32u) {
        return ((const uint32_t *)m->fd_addr)[(size_t)y * (size_t)m->fd_w + (size_t)x];
    }
    if (m->fd_nplanes == 8u) {
        return (uint32_t)((const uint8_t *)m->fd_addr)[(size_t)y * (size_t)m->fd_w + (size_t)x];
    }
    {
        uint32_t wd = m->fd_wdwidth ? (uint32_t)m->fd_wdwidth : (((uint32_t)m->fd_w + 15u) >> 4);
        uint16_t word = ((const uint16_t *)m->fd_addr)[(size_t)y * (size_t)wd + (size_t)((uint32_t)x >> 4)];
        return (uint32_t)((word >> (15u - ((uint32_t)x & 15u))) & 1u);
    }
}

static void mfdb_write_px(gem_vdi_mfdb_t *m, int32_t x, int32_t y, uint32_t v) {
    if (!m || !m->fd_addr || x < 0 || y < 0 || x >= (int32_t)m->fd_w || y >= (int32_t)m->fd_h) {
        return;
    }
    if (m->fd_nplanes == 32u) {
        ((uint32_t *)m->fd_addr)[(size_t)y * (size_t)m->fd_w + (size_t)x] = v;
        return;
    }
    if (m->fd_nplanes == 8u) {
        ((uint8_t *)m->fd_addr)[(size_t)y * (size_t)m->fd_w + (size_t)x] = (uint8_t)(v & 0xFFu);
        return;
    }
    {
        uint32_t wd = m->fd_wdwidth ? (uint32_t)m->fd_wdwidth : (((uint32_t)m->fd_w + 15u) >> 4);
        uint16_t *p = (uint16_t *)m->fd_addr;
        uint16_t bit = (uint16_t)(1u << (15u - ((uint32_t)x & 15u)));
        size_t idx = (size_t)y * (size_t)wd + (size_t)((uint32_t)x >> 4);
        if (v & 1u) p[idx] |= bit;
        else        p[idx] &= (uint16_t)(~bit);
    }
}

static uint32_t vdi_raster_logic(int32_t op, uint32_t s, uint32_t d, uint32_t mask) {
    return (uint32_t)gem_vdi_nvdi_rop2_u64((uint8_t)op, (uint64_t)s, (uint64_t)d) & mask;
}

/* =========================================================================
 * Driver Lookup & Workstation Init
 * ========================================================================= */

static const gem_vdi_driver_ops_t *vdi_find_driver(const gem_vdi_ctx_t *ctx, int16_t dev_id) {
    uint16_t i;
    for (i = 0u; i < ctx->custom_driver_count; ++i) {
        const gem_vdi_driver_ops_t *d = ctx->custom_drivers[i];
        if (d && dev_id >= d->dev_id_min && dev_id <= d->dev_id_max) {
            return d;
        }
    }
    if (dev_id >= k_drv_fb_argb32.dev_id_min && dev_id <= k_drv_fb_argb32.dev_id_max) {
        return &k_drv_fb_argb32;
    }
    if (dev_id >= k_drv_printer_mono1.dev_id_min && dev_id <= k_drv_printer_mono1.dev_id_max) {
        return &k_drv_printer_mono1;
    }
    if (dev_id >= k_drv_metafile_gem.dev_id_min && dev_id <= k_drv_metafile_gem.dev_id_max) {
        return &k_drv_metafile_gem;
    }
    if (dev_id >= k_drv_svg_vector.dev_id_min && dev_id <= k_drv_svg_vector.dev_id_max) {
        return &k_drv_svg_vector;
    }
    if (dev_id >= k_drv_memory_offscreen.dev_id_min && dev_id <= k_drv_memory_offscreen.dev_id_max) {
        return &k_drv_memory_offscreen;
    }
    if (dev_id >= k_drv_img_raster.dev_id_min && dev_id <= k_drv_img_raster.dev_id_max) {
        return &k_drv_img_raster;
    }
    return &k_drv_fb_argb32;
}

static VDI_COLD void vdi_init_wk_defaults(gem_vdi_wk_t *wk, const int16_t work_in[11]) {
    uint16_t i;
    wk->wr_mode       = VDI_MD_REPLACE;
    wk->line_type     = (work_in && work_in[1] >= 1 && work_in[1] <= 7) ? work_in[1] : 1;
    wk->line_udsty    = 0xFFFFu;
    wk->line_width    = 1;
    wk->line_color    = (work_in && work_in[2] >= 0) ? work_in[2] : 1;
    wk->line_beg_end  = VDI_LE_SQUARED;
    wk->line_end_end  = VDI_LE_SQUARED;
    wk->marker_type   = (work_in && work_in[3] >= 1 && work_in[3] <= 6) ? work_in[3] : 3;
    wk->marker_height = 8;
    wk->marker_color  = (work_in && work_in[4] >= 0) ? work_in[4] : 1;
    wk->text_font     = (work_in && work_in[5] >= 1) ? work_in[5] : 1;
    wk->text_color    = (work_in && work_in[6] >= 0) ? work_in[6] : 1;
    wk->text_height   = 8;
    wk->text_point    = 8;
    wk->text_rotation = 0;
    wk->text_halign   = VDI_TA_LEFT;
    wk->text_dialect  = GEM_VDI_DIALECT_VENTURA_PT2;
    wk->text_valign   = VDI_TA_BASE;
    wk->text_effects  = 0u;
    wk->fill_interior = (work_in && work_in[7] >= 0 && work_in[7] <= 4) ? work_in[7] : VDI_FIS_SOLID;
    wk->fill_style    = (work_in && work_in[8] >= 1) ? work_in[8] : 1;
    wk->fill_color    = (work_in && work_in[9] >= 0) ? work_in[9] : 1;
    wk->fill_perimeter = 1;
    for (i = 0u; i < 16u; ++i) wk->fill_udpat[i] = 0xAA55u;
    wk->coord_mode    = (work_in && work_in[10] == VDI_COORD_NDC) ? VDI_COORD_NDC : VDI_COORD_RC;
    wk->bez_enabled   = 1u;
    wk->bez_qual      = 75u;
    for (i = 0u; i < 4u; ++i) wk->input_modes[i] = 1;
    wk->valuator_val  = 50;
    wk->choice_key    = 1;
    wk->alpha_row     = 1;
    wk->alpha_col     = 1;
    wk->scan_band_h   = 64;
    wk->page_copies   = 1;
    wk->ps_ht_angle   = 450;
    wk->ps_ht_lpi     = 60;
    wk->timer_tick_ms = 50;
    wk->gray_override = -1;
    wk->pat_rotate    = 0;
    wk->meta_shadow_dx = 4;
    wk->meta_shadow_dy = 4;
    wk->meta_last_wr_mode   = -1;
    wk->meta_last_ltype     = -1;
    wk->meta_last_lwidth    = -1;
    wk->meta_last_lcolor    = -1;
    wk->meta_last_lbeg      = -1;
    wk->meta_last_lend      = -1;
    wk->meta_last_finterior = -1;
    wk->meta_last_fstyle    = -1;
    wk->meta_last_fcolor    = -1;
    wk->meta_last_fperim    = -1;
    wk->meta_last_tfont     = -1;
    wk->meta_last_tcolor    = -1;
    wk->meta_last_theight   = -1;
    wk->meta_last_trot      = -1;
    wk->meta_last_thalign   = -1;
    wk->meta_last_tvalign   = -1;
    wk->meta_last_teffects  = -1;
    wk->meta_page_w_mm10    = 2100;
    wk->meta_page_h_mm10    = 1480;

    for (i = 0u; i < GEM_VDI_MAX_COLORS; ++i) {
        uint16_t k = (uint16_t)(i & 15u);
        wk->rgb1000[i][0] = k_gem_vdi_default_rgb1000[k][0];
        wk->rgb1000[i][1] = k_gem_vdi_default_rgb1000[k][1];
        wk->rgb1000[i][2] = k_gem_vdi_default_rgb1000[k][2];
        wk->palette_argb[i] = vdi_rgb1000_to_argb(wk->rgb1000[i][0], wk->rgb1000[i][1], wk->rgb1000[i][2]);
    }
}

static VDI_COLD void vdi_fill_work_out(const gem_vdi_wk_t *wk, int16_t owflag, int16_t out[57]) {
    int i;
    for (i = 0; i < 57; ++i) out[i] = 0;
    if (owflag == 0) {
        out[0]  = (int16_t)(wk->width > 0u ? wk->width - 1u : 639u);
        out[1]  = (int16_t)(wk->height > 0u ? wk->height - 1u : 479u);
        out[2]  = 0; /* precise scaling */
        out[3]  = (int16_t)wk->pixel_w_um;
        out[4]  = (int16_t)wk->pixel_h_um;
        out[5]  = 3; /* character heights (6, 8, 16) */
        out[6]  = 6; /* line styles */
        out[7]  = 0; /* continuous line widths */
        out[8]  = 6; /* marker styles */
        out[9]  = 0; /* continuous marker sizes */
        out[10] = (int16_t)(wk->ctx ? wk->ctx->font_count : 3u);
        out[11] = 24; /* patterns */
        out[12] = 12; /* hatches */
        out[13] = (wk->nplanes == 1u) ? 2 : 256;
        out[14] = 10; /* 10 standard GDPs */
        for (i = 0; i < 10; ++i) out[15 + i] = (int16_t)(i + 1);
        out[25] = 3; out[26] = 0; out[27] = 3; out[28] = 3; out[29] = 3;
        out[30] = 0; out[31] = 3; out[32] = 0; out[33] = 3; out[34] = 2;
        out[35] = (wk->nplanes == 1u) ? 0 : 1; /* color capability */
        out[36] = 1; /* text rotation */
        out[37] = 1; /* fill areas */
        out[38] = 1; /* cell array */
        out[39] = (wk->nplanes == 1u) ? 2 : 0; /* 0 => >32767 RGB colors */
        out[40] = 1; out[41] = 1; out[42] = 1; out[43] = 1;
        out[44] = wk->ops ? wk->ops->ws_type : 2;
        /* PTSOUT (indices 45..56) */
        out[45] = 6;  out[46] = 6;
        out[47] = 8;  out[48] = 16;
        out[49] = 1;  out[50] = 0;
        out[51] = 31; out[52] = 0;
        out[53] = 4;  out[54] = 4;
        out[55] = 64; out[56] = 64;
    } else {
        /* Extended vq_extnd(owflag=1) */
        out[0]  = 4; /* single screen buffer */
        out[1]  = 1;
        out[2]  = 0x001F; /* Bold, Light, Skew, Underline, Outline */
        out[3]  = 1; /* raster scaling */
        out[4]  = (int16_t)wk->nplanes;
        out[5]  = 1; /* palette table active */
        out[6]  = 5000; /* 16x16 raster ops/sec */
        out[7]  = 1; /* v_contourfill supported */
        out[8]  = 1; /* 90-deg text rotation */
        out[9]  = 4; /* 4 writing modes */
        out[10] = 2; /* Request & Sample input */
        out[11] = 1; /* text alignment */
        out[12] = 1; /* inking */
        out[13] = 2; /* rubberbanding lines & rects */
        out[14] = (int16_t)GEM_VDI_MAX_POLY_VERTS;
        out[15] = 256;
        out[16] = 3; /* 3-button mouse */
        out[17] = 1; /* styles on wide lines */
        out[18] = 1; /* writing modes on wide lines */
        out[19] = (int16_t)wk->clip_on;
        out[28] = 1; /* Bezier capability bit (GEM/3+ VDI 5) */
        out[45] = vdi_clamp_i16(wk->clip_eff.x0);
        out[46] = vdi_clamp_i16(wk->clip_eff.y0);
        out[47] = vdi_clamp_i16(wk->clip_eff.x1);
        out[48] = vdi_clamp_i16(wk->clip_eff.y1);
    }
}

/* =========================================================================
 * Public Context Lifecycle, Attachment & GDOS Font Registration
 * ========================================================================= */

size_t gem_vdi_ctx_size(void) {
    return sizeof(gem_vdi_ctx_t);
}

uint32_t gem_vdi_constitutional_mask(void) {
    return GEM_VDI_CONSTITUTIONAL_MASK;
}

static VDI_COLD void vdi_register_builtin_font(gem_vdi_ctx_t *ctx, uint16_t pt, const char *name,
                                      uint8_t kind, uint16_t cw, uint16_t ch,
                                      uint16_t top, uint16_t asc, uint16_t half,
                                      uint16_t desc, uint16_t bot) {
    gem_vdi_font_t *f;
    size_t i, nlen;
    if (ctx->font_count >= GEM_VDI_MAX_FONTS) return;
    f = &ctx->fonts[ctx->font_count++];
    vdi_memzero(f, sizeof(*f));
    f->loaded       = 1u;
    f->is_builtin   = 1u;
    f->is_monospace = 1u;
    f->font_id      = 1u;
    f->point_size   = pt;
    nlen = vdi_strlen(name);
    if (nlen > 32u) nlen = 32u;
    for (i = 0u; i < nlen; ++i) f->face_name[i] = name[i];
    f->face_name[nlen] = '\0';
    f->first_ade    = 32u;
    f->last_ade     = 126u;
    f->top          = top;
    f->ascent       = asc;
    f->half         = half;
    f->descent      = desc;
    f->bottom       = bot;
    f->max_char_w   = cw;
    f->max_cell_w   = cw;
    f->thicken      = 1u;
    f->ul_size      = 1u;
    f->lighten      = 0x5555u;
    f->skew         = 0x5555u;
    f->flags        = 0x09u; /* SYSTEM_FONT | MONOSPACE */
    f->form_width   = 1u;
    f->form_height  = ch;
    f->builtin_kind = kind;
}

int32_t gem_vdi_ctx_init(gem_vdi_ctx_t *ctx) {
    if (!ctx) return GEM_VDI_ERR_INVAL;
    vdi_memzero(ctx, sizeof(*ctx));
    ctx->magic               = GEM_VDI_ABI_MAGIC;
    ctx->abi_version         = GEM_VDI_ABI_VERSION;
    ctx->constitutional_mask = GEM_VDI_CONSTITUTIONAL_MASK;
    /* Register the 3 canonical built-in GEM System strikes */
    vdi_register_builtin_font(ctx, 6u,  "GEM System 6x6",  0u, 6u, 6u,  5u, 4u, 3u, 1u, 1u);
    vdi_register_builtin_font(ctx, 8u,  "GEM System 8x8",  1u, 8u, 8u,  6u, 5u, 4u, 1u, 1u);
    vdi_register_builtin_font(ctx, 16u, "GEM System 8x16", 2u, 8u, 16u, 13u, 11u, 8u, 2u, 2u);
    return GEM_VDI_OK;
}

VDI_COLD int32_t gem_vdi_set_text_dialect(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t dialect) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    if (!wk || dialect > GEM_VDI_DIALECT_VENTURA_PT2) return GEM_VDI_ERR_INVAL;
    wk->text_dialect = dialect;
    return GEM_VDI_OK;
}

int32_t gem_vdi_register_driver(gem_vdi_ctx_t *ctx, const gem_vdi_driver_ops_t *ops) {
    if (!ctx || ctx->magic != GEM_VDI_ABI_MAGIC || !ops) return GEM_VDI_ERR_INVAL;
    if (ctx->custom_driver_count >= GEM_VDI_MAX_DRIVERS) return GEM_VDI_ERR_FULL;
    ctx->custom_drivers[ctx->custom_driver_count++] = ops;
    return GEM_VDI_OK;
}

int32_t gem_vdi_attach_framebuffer(gem_vdi_ctx_t *ctx, int16_t handle,
                                   void *pixels, uint16_t width, uint16_t height,
                                   uint16_t nplanes) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    if (!wk || !pixels || width == 0u || height == 0u) return GEM_VDI_ERR_INVAL;
    if (nplanes != 32u && nplanes != 8u && nplanes != 1u) return GEM_VDI_ERR_INVAL;
    wk->width              = width;
    wk->height             = height;
    wk->nplanes            = nplanes;
    wk->surface.fd_addr    = pixels;
    wk->surface.fd_w       = width;
    wk->surface.fd_h       = height;
    wk->surface.fd_wdwidth = (uint16_t)((width + 15u) >> 4);
    wk->surface.fd_stand   = 0u;
    wk->surface.fd_nplanes = nplanes;
    vdi_recompute_clip_eff(wk);
    return GEM_VDI_OK;
}

int32_t gem_vdi_attach_stream(gem_vdi_ctx_t *ctx, int16_t handle,
                              uint8_t *buf, size_t cap,
                              gem_vdi_write_fn write_fn, void *write_user,
                              uint16_t width, uint16_t height) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    if (!wk || (!buf && !write_fn) || width == 0u || height == 0u) return GEM_VDI_ERR_INVAL;
    wk->width               = width;
    wk->height              = height;
    wk->stream_buf          = buf;
    wk->stream_cap          = cap;
    wk->stream_len          = 0u;
    wk->stream_overflow     = 0u;
    wk->write_fn            = write_fn;
    wk->write_user          = write_user;
    wk->svg_header_written  = 0u;
    wk->meta_header_written = 0u;
    vdi_recompute_clip_eff(wk);
    return GEM_VDI_OK;
}

int32_t gem_vdi_load_gdos_font(gem_vdi_ctx_t *ctx, const uint8_t *data, size_t len,
                               uint16_t *out_font_id) {
    uint16_t le_f0, le_f1, be_f0, be_f1;
    int is_be = 0;
    uint16_t fid, pt, f0, f1, flags, fw, fh;
    uint32_t coff, foff, gcount;
    gem_vdi_font_t *f;
    size_t i;
    if (!ctx || ctx->magic != GEM_VDI_ABI_MAGIC || !data || len < 88u) return GEM_VDI_ERR_INVAL;
    if (ctx->font_count >= GEM_VDI_MAX_FONTS) return GEM_VDI_ERR_FULL;

    le_f0 = vdi_get_le16(data + 36u);
    le_f1 = vdi_get_le16(data + 38u);
    be_f0 = vdi_get_be16(data + 36u);
    be_f1 = vdi_get_be16(data + 38u);
    if (le_f0 <= le_f1 && le_f1 <= 512u) {
        is_be = 0;
    } else if (be_f0 <= be_f1 && be_f1 <= 512u) {
        is_be = 1;
    } else {
        return GEM_VDI_ERR_INVAL;
    }

    fid   = is_be ? vdi_get_be16(data + 0u)  : vdi_get_le16(data + 0u);
    pt    = is_be ? vdi_get_be16(data + 2u)  : vdi_get_le16(data + 2u);
    f0    = is_be ? be_f0 : le_f0;
    f1    = is_be ? be_f1 : le_f1;
    flags = is_be ? vdi_get_be16(data + 66u) : vdi_get_le16(data + 66u);
    coff  = is_be ? vdi_get_be32(data + 72u) : vdi_get_le32(data + 72u);
    foff  = is_be ? vdi_get_be32(data + 76u) : vdi_get_le32(data + 76u);
    fw    = is_be ? vdi_get_be16(data + 80u) : vdi_get_le16(data + 80u);
    fh    = is_be ? vdi_get_be16(data + 82u) : vdi_get_le16(data + 82u);

    if (flags & 0x20u) return GEM_VDI_ERR_UNSUPPORTED; /* GEM/3 compressed bitmap */
    gcount = (uint32_t)(f1 - f0 + 1u);
    if ((uint64_t)coff + (uint64_t)(gcount + 1u) * 2u > (uint64_t)len) return GEM_VDI_ERR_BOUNDS;
    if ((uint64_t)foff + (uint64_t)fw * (uint64_t)fh > (uint64_t)len)  return GEM_VDI_ERR_BOUNDS;

    f = &ctx->fonts[ctx->font_count++];
    vdi_memzero(f, sizeof(*f));
    f->loaded        = 1u;
    f->is_builtin    = 0u;
    f->is_big_endian = (uint8_t)is_be;
    f->is_monospace  = (uint8_t)((flags & 0x08u) ? 1u : 0u);
    f->font_id       = fid ? fid : 2u;
    f->point_size    = pt;
    for (i = 0u; i < 32u && data[4u + i] != 0u; ++i) {
        f->face_name[i] = (char)data[4u + i];
    }
    f->face_name[i] = '\0';
    f->first_ade    = f0;
    f->last_ade     = f1;
    f->top          = is_be ? vdi_get_be16(data + 40u) : vdi_get_le16(data + 40u);
    f->ascent       = is_be ? vdi_get_be16(data + 42u) : vdi_get_le16(data + 42u);
    f->half         = is_be ? vdi_get_be16(data + 44u) : vdi_get_le16(data + 44u);
    f->descent      = is_be ? vdi_get_be16(data + 46u) : vdi_get_le16(data + 46u);
    f->bottom       = is_be ? vdi_get_be16(data + 48u) : vdi_get_le16(data + 48u);
    f->max_char_w   = is_be ? vdi_get_be16(data + 50u) : vdi_get_le16(data + 50u);
    f->max_cell_w   = is_be ? vdi_get_be16(data + 52u) : vdi_get_le16(data + 52u);
    f->left_off     = is_be ? vdi_get_be16(data + 54u) : vdi_get_le16(data + 54u);
    f->right_off    = is_be ? vdi_get_be16(data + 56u) : vdi_get_le16(data + 56u);
    f->thicken      = is_be ? vdi_get_be16(data + 58u) : vdi_get_le16(data + 58u);
    f->ul_size      = is_be ? vdi_get_be16(data + 60u) : vdi_get_le16(data + 60u);
    f->lighten      = is_be ? vdi_get_be16(data + 62u) : vdi_get_le16(data + 62u);
    f->skew         = is_be ? vdi_get_be16(data + 64u) : vdi_get_le16(data + 64u);
    f->flags        = flags;
    f->form_width   = fw;
    f->form_height  = fh;
    f->char_off_pos = coff;
    f->bitmap_pos   = foff;
    f->raw_buf      = data;
    f->raw_len      = len;
    if (out_font_id) *out_font_id = f->font_id;
    return GEM_VDI_OK;
}

int32_t gem_vdi_get_stream_len(const gem_vdi_ctx_t *ctx, int16_t handle, size_t *out_len) {
    const gem_vdi_wk_t *wk = vdi_get_wk_const(ctx, handle);
    if (!wk || !out_len) return GEM_VDI_ERR_HANDLE;
    *out_len = wk->stream_len;
    return wk->stream_overflow ? GEM_VDI_ERR_OVERFLOW : GEM_VDI_OK;
}

int32_t gem_vdi_get_stats(const gem_vdi_ctx_t *ctx, int16_t handle,
                          uint64_t *out_opcodes, uint64_t *out_spans,
                          uint64_t *out_pixels, uint64_t *out_clipped) {
    const gem_vdi_wk_t *wk = vdi_get_wk_const(ctx, handle);
    if (!wk) return GEM_VDI_ERR_HANDLE;
    if (out_opcodes) *out_opcodes = wk->opcodes_executed;
    if (out_spans)   *out_spans   = wk->spans_drawn;
    if (out_pixels)  *out_pixels  = wk->pixels_drawn;
    if (out_clipped) *out_clipped = wk->clipped_rejects;
    return GEM_VDI_OK;
}

int32_t gem_vdi_set_input_state(gem_vdi_ctx_t *ctx, int16_t handle,
                                int16_t mx, int16_t my, int16_t buttons, int16_t key_shift) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    gem_vdi_wk_t *phys;
    int16_t prev_x, prev_y, prev_b;
    if (!wk) return GEM_VDI_ERR_HANDLE;
    prev_x = wk->mouse_x;
    prev_y = wk->mouse_y;
    prev_b = wk->mouse_buttons;
    wk->mouse_x = mx;
    wk->mouse_y = my;
    wk->mouse_buttons = buttons;
    wk->key_shift = key_shift;
    if (mx != prev_x || my != prev_y) wk->locator_moved = 1u;
    phys = vdi_get_wk(ctx, wk->parent_handle);
    if (!phys) phys = wk;
    if (buttons != prev_b && phys->hook_butv.fn) {
        phys->hook_butv.fn(phys->hook_butv.user, buttons, prev_b);
    }
    if (mx != prev_x || my != prev_y) {
        if (phys->hook_motv.fn) phys->hook_motv.fn(phys->hook_motv.user, mx, my);
        if (phys->hook_curv.fn) phys->hook_curv.fn(phys->hook_curv.user, mx, my);
    }
    return GEM_VDI_OK;
}

int32_t gem_vdi_set_gks_input(gem_vdi_ctx_t *ctx, int16_t handle,
                              int16_t valuator_val, int16_t valuator_status,
                              int16_t choice_key, int16_t choice_status,
                              const char *str, int16_t str_status) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    if (!wk) return GEM_VDI_ERR_HANDLE;
    if (valuator_val < 1) valuator_val = 1;
    if (valuator_val > 100) valuator_val = 100;
    wk->valuator_val = valuator_val;
    wk->valuator_status = valuator_status;
    wk->choice_key = choice_key;
    wk->choice_status = choice_status;
    wk->string_status = str_status;
    wk->input_string_len = 0u;
    if (str) {
        size_t n = vdi_strlen(str), i;
        if (n > 63u) n = 63u;
        for (i = 0u; i < n; ++i) wk->input_string[i] = (uint8_t)str[i];
        wk->input_string_len = (uint16_t)n;
    }
    return GEM_VDI_OK;
}

int32_t gem_vdi_fire_timer_tick(gem_vdi_ctx_t *ctx, int16_t handle, int16_t tick_count) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    gem_vdi_wk_t *phys;
    if (!wk) return GEM_VDI_ERR_HANDLE;
    phys = vdi_get_wk(ctx, wk->parent_handle);
    if (!phys) phys = wk;
    if (phys->hook_timv.fn) {
        phys->hook_timv.fn(phys->hook_timv.user, tick_count, phys->timer_tick_ms);
    }
    return GEM_VDI_OK;
}

/* =========================================================================
 * VDI 3.1 / GSX / Escape / Vector Hooks / FSM-GDOS / NVDI Internal Handlers
 * ========================================================================= */

static void vdi_record_fsm_error(gem_vdi_wk_t *wk, int16_t err_code) {
    wk->fsm_last_error = err_code;
    if (wk->fsm_error_mode == 2 && wk->fsm_error_ptr != NULL) {
        *wk->fsm_error_ptr = err_code;
    }
}

static VDI_COLD int32_t vdi_handle_cellarray(gem_vdi_wk_t *wk, gem_vdi_pb_t *pb,
                                                 int16_t n_ptsin, int16_t n_intin) {
    int32_t x0, y0, x1, y1, bw, bh, py, px;
    int16_t row_len, el_used, num_rows, wrt_mode, saved_wr;
    if (!pb->ptsin || n_ptsin < 2 || !pb->intin || n_intin <= 0) return GEM_VDI_OK;
    vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x0, &y0);
    vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &x1, &y1);
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y0 > y1) { int32_t t = y0; y0 = y1; y1 = t; }
    row_len  = pb->contrl[7];
    el_used  = pb->contrl[8];
    num_rows = pb->contrl[9];
    wrt_mode = pb->contrl[10];
    if (row_len <= 0) row_len = n_intin;
    if (el_used <= 0 || el_used > row_len) el_used = row_len;
    if (num_rows <= 0) num_rows = (int16_t)(n_intin / row_len);
    if (num_rows <= 0) num_rows = 1;
    if ((int32_t)row_len * (int32_t)num_rows > (int32_t)n_intin) {
        num_rows = (int16_t)(n_intin / row_len);
        if (num_rows <= 0) return GEM_VDI_ERR_BOUNDS;
    }
    if (wk->ops == &k_drv_metafile_gem) {
        int32_t pts[4] = { x0, y0, x1, y1 };
        int16_t sub = (int16_t)(((el_used & 0xFF) << 8) | (num_rows & 0xFF));
        meta_ensure_header(wk);
        meta_sync_wr_mode(wk);
        meta_write_record(wk, VDI_OP_CELLARRAY, sub, pts, 2u, pb->intin, (uint16_t)n_intin);
        return GEM_VDI_OK;
    }
    bw = x1 - x0 + 1;
    bh = y1 - y0 + 1;
    if (wk->ops == &k_drv_svg_vector) {
        int16_t r, c;
        svg_ensure_header(wk);
        for (r = 0; r < num_rows; ++r) {
            int32_t cy0 = y0 + (int32_t)(((int64_t)r * (int64_t)bh) / num_rows);
            int32_t cy1 = y0 + (int32_t)(((int64_t)(r + 1) * (int64_t)bh) / num_rows);
            int32_t ch = cy1 - cy0;
            if (ch < 1) ch = 1;
            for (c = 0; c < el_used; ++c) {
                int32_t cx0 = x0 + (int32_t)(((int64_t)c * (int64_t)bw) / el_used);
                int32_t cx1 = x0 + (int32_t)(((int64_t)(c + 1) * (int64_t)bw) / el_used);
                int32_t cw = cx1 - cx0;
                uint16_t ci = vdi_clamp_color(wk, pb->intin[(int32_t)r * row_len + c]);
                if (cw < 1) cw = 1;
                vdi_stream_puts(wk, "<rect x=\""); vdi_stream_put_i32(wk, cx0);
                vdi_stream_puts(wk, "\" y=\""); vdi_stream_put_i32(wk, cy0);
                vdi_stream_puts(wk, "\" width=\""); vdi_stream_put_i32(wk, cw);
                vdi_stream_puts(wk, "\" height=\""); vdi_stream_put_i32(wk, ch);
                vdi_stream_puts(wk, "\" fill=\""); vdi_stream_put_hex_rgb(wk, wk->palette_argb[ci]);
                vdi_stream_puts(wk, "\""); svg_emit_clip_attr(wk); vdi_stream_puts(wk, "/>\n");
            }
        }
        return GEM_VDI_OK;
    }
    saved_wr = wk->wr_mode;
    if (wrt_mode >= 1 && wrt_mode <= 4) wk->wr_mode = wrt_mode;
    {
        int32_t ry0 = y0 < wk->clip_eff.y0 ? wk->clip_eff.y0 : y0;
        int32_t ry1 = y1 > wk->clip_eff.y1 ? wk->clip_eff.y1 : y1;
        int32_t rx0 = x0 < wk->clip_eff.x0 ? wk->clip_eff.x0 : x0;
        int32_t rx1 = x1 > wk->clip_eff.x1 ? wk->clip_eff.x1 : x1;
        for (py = ry0; py <= ry1; ++py) {
            int32_t r = (int32_t)(((int64_t)(py - y0) * (int64_t)num_rows) / bh);
            if (r >= num_rows) r = num_rows - 1;
            for (px = rx0; px <= rx1; ++px) {
                int32_t c = (int32_t)(((int64_t)(px - x0) * (int64_t)el_used) / bw);
                uint16_t ci;
                if (c >= el_used) c = el_used - 1;
                ci = vdi_clamp_color(wk, pb->intin[r * row_len + c]);
                vdi_pixel_emit(wk, px, py, ci);
            }
        }
    }
    wk->wr_mode = saved_wr;
    return GEM_VDI_OK;
}

static VDI_COLD int32_t vdi_handle_vq_cellarray(gem_vdi_wk_t *wk, gem_vdi_pb_t *pb, int16_t n_ptsin) {
    int32_t x0, y0, x1, y1, bw, bh;
    int16_t row_len, num_rows, r, c, status = 0;
    if (!pb->ptsin || n_ptsin < 2 || !pb->intout) return GEM_VDI_ERR_INVAL;
    row_len  = pb->contrl[7] > 0 ? pb->contrl[7] : 1;
    num_rows = pb->contrl[8] > 0 ? pb->contrl[8] : 1;
    if (!wk->ops || !wk->ops->get_pixel) {
        pb->contrl[9] = 0; pb->contrl[10] = 0; pb->contrl[11] = 1;
        return GEM_VDI_OK;
    }
    vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x0, &y0);
    vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &x1, &y1);
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y0 > y1) { int32_t t = y0; y0 = y1; y1 = t; }
    bw = x1 - x0 + 1;
    bh = y1 - y0 + 1;
    for (r = 0; r < num_rows; ++r) {
        int32_t sy = y0 + (int32_t)(((int64_t)(2 * r + 1) * (int64_t)bh) / (2 * (int64_t)num_rows));
        if (sy > y1) sy = y1;
        for (c = 0; c < row_len; ++c) {
            int32_t sx = x0 + (int32_t)(((int64_t)(2 * c + 1) * (int64_t)bw) / (2 * (int64_t)row_len));
            uint32_t pel = 0u;
            uint16_t idx = 0u;
            if (sx > x1) sx = x1;
            if (wk->ops->get_pixel(wk, sx, sy, &pel, &idx) != GEM_VDI_OK) {
                status = 1;
                idx = 0u;
            }
            pb->intout[(int32_t)r * row_len + c] = (int16_t)idx;
        }
    }
    pb->contrl[9]  = row_len;
    pb->contrl[10] = num_rows;
    pb->contrl[11] = status;
    pb->contrl[4]  = (int16_t)(row_len * num_rows);
    return GEM_VDI_OK;
}

static VDI_COLD int32_t vdi_handle_input_op(gem_vdi_wk_t *wk, int16_t op,
                                                gem_vdi_pb_t *pb, int16_t n_intin) {
    if (op == VDI_OP_LOCATOR) {
        int16_t mode = wk->input_modes[0];
        if (mode == 2) { /* Sample mode */
            if (wk->locator_moved || wk->mouse_buttons) {
                if (pb->ptsout) { pb->ptsout[0] = wk->mouse_x; pb->ptsout[1] = wk->mouse_y; pb->contrl[2] = 1; }
                wk->locator_moved = 0u;
            }
            if (wk->mouse_buttons && pb->intout) {
                pb->intout[0] = (int16_t)(0x20 + wk->mouse_buttons);
                pb->contrl[4] = 1;
            }
        } else { /* Request mode */
            if (pb->ptsout) { pb->ptsout[0] = wk->mouse_x; pb->ptsout[1] = wk->mouse_y; pb->contrl[2] = 1; }
            if (pb->intout) {
                pb->intout[0] = (int16_t)(wk->mouse_buttons ? (0x20 + wk->mouse_buttons) : 0x20);
                pb->contrl[4] = 1;
            }
        }
        return GEM_VDI_OK;
    }
    if (op == VDI_OP_VALUATOR) {
        int16_t mode = wk->input_modes[1];
        if (pb->intin && n_intin >= 1 && wk->valuator_status == 0) {
            int16_t iv = pb->intin[0];
            if (iv < 1) iv = 1;
            if (iv > 100) iv = 100;
            wk->valuator_val = iv;
        }
        if (pb->intout) {
            if (mode == 2) { /* Sample: contrl[4] == status (0=none, 1=val, 2=val+term) */
                if (wk->valuator_status <= 0) {
                    pb->contrl[4] = 0;
                } else {
                    pb->intout[0] = wk->valuator_val;
                    pb->intout[1] = (wk->valuator_status >= 2) ? 0x0D : 0;
                    pb->contrl[4] = (wk->valuator_status >= 2) ? 2 : 1;
                }
            } else { /* Request */
                pb->intout[0] = wk->valuator_val;
                pb->intout[1] = 0x0D;
                pb->contrl[4] = 2;
            }
        }
        return GEM_VDI_OK;
    }
    if (op == VDI_OP_CHOICE) {
        int16_t mode = wk->input_modes[2];
        if (pb->intin && n_intin >= 1 && wk->choice_status == 0 && pb->intin[0] > 0) {
            wk->choice_key = pb->intin[0];
        }
        if (pb->intout) {
            if (mode == 2) { /* Sample */
                if (wk->choice_status > 0) {
                    pb->intout[0] = wk->choice_key;
                    pb->contrl[4] = 1;
                } else {
                    pb->contrl[4] = 0;
                }
            } else { /* Request */
                pb->intout[0] = wk->choice_key;
                pb->contrl[4] = 1;
            }
        }
        return GEM_VDI_OK;
    }
    /* VDI_OP_STRING (31) */
    {
        int16_t mode = wk->input_modes[3];
        int16_t max_len = (pb->intin && n_intin >= 1) ? (int16_t)vdi_abs32(pb->intin[0]) : 63;
        uint16_t i, n;
        if (max_len > 63) max_len = 63;
        if (mode == 2 && wk->string_status == 0) {
            pb->contrl[4] = 0;
            return GEM_VDI_OK;
        }
        n = wk->input_string_len;
        if ((int16_t)n > max_len) n = (uint16_t)max_len;
        if (pb->intout) {
            for (i = 0u; i < n; ++i) pb->intout[i] = (int16_t)wk->input_string[i];
            pb->contrl[4] = (int16_t)n;
        }
    }
    return GEM_VDI_OK;
}

static VDI_COLD int32_t vdi_handle_vqt_justified(gem_vdi_wk_t *wk, gem_vdi_pb_t *pb,
                                                     int16_t n_ptsin, int16_t n_intin) {
    const gem_vdi_font_t *f = vdi_active_font(wk);
    uint8_t tbuf[256];
    uint16_t i, tlen, spaces = 0u;
    int32_t target_len = 0, cur_w = 0, cur_h = 0, diff, extra_c = 0, extra_w = 0, rem_w = 0;
    int32_t thicken, is_outl, rot;
    int16_t word_sp, char_sp;
    if (!f || !pb->intin || n_intin < 3 || !pb->ptsout) return GEM_VDI_OK;
    word_sp = pb->intin[0];
    char_sp = pb->intin[1];
    tlen = (uint16_t)(n_intin - 2);
    if (tlen > 256u) tlen = 256u;
    for (i = 0u; i < tlen; ++i) {
        tbuf[i] = (uint8_t)(pb->intin[2u + i] & 0xFF);
        if (tbuf[i] == (uint8_t)' ') spaces++;
    }
    if (pb->ptsin && n_ptsin >= 2) target_len = vdi_radius_x_to_rc(wk, pb->ptsin[2]);
    vdi_measure_text(wk, tbuf, tlen, &cur_w, &cur_h);
    diff = target_len - cur_w;
    if (diff > 0 && tlen > 1u) {
        if (word_sp && spaces > 0u) {
            extra_w = diff / (int32_t)spaces;
            rem_w   = diff % (int32_t)spaces;
        } else if (char_sp) {
            extra_c = diff / (int32_t)(tlen - 1u);
        }
    }
    thicken = (wk->text_effects & VDI_TF_THICKENED) ? (int32_t)(f->thicken ? f->thicken : 1u) : 0;
    is_outl = (wk->text_effects & VDI_TF_OUTLINED) ? 2 : 0;
    rot = vdi_norm_angle(wk->text_rotation);
    for (i = 0u; i < tlen; ++i) {
        int32_t adv = (int32_t)vdi_font_glyph_span(f, tbuf[i], NULL, NULL) + thicken + is_outl + extra_c;
        if (tbuf[i] == (uint8_t)' ') {
            adv += extra_w;
            if (rem_w > 0) { adv++; rem_w--; }
        }
        if (rot >= 450 && rot < 1350)       { pb->ptsout[i * 2u] = 0; pb->ptsout[i * 2u + 1u] = vdi_clamp_i16(-adv); }
        else if (rot >= 1350 && rot < 2250) { pb->ptsout[i * 2u] = vdi_clamp_i16(-adv); pb->ptsout[i * 2u + 1u] = 0; }
        else if (rot >= 2250 && rot < 3150) { pb->ptsout[i * 2u] = 0; pb->ptsout[i * 2u + 1u] = vdi_clamp_i16(adv); }
        else                                { pb->ptsout[i * 2u] = vdi_clamp_i16(adv); pb->ptsout[i * 2u + 1u] = 0; }
    }
    pb->contrl[2] = (int16_t)tlen;
    return GEM_VDI_OK;
}

static VDI_COLD int32_t vdi_handle_escape(gem_vdi_wk_t *wk, gem_vdi_pb_t *pb,
                                              int16_t n_ptsin, int16_t n_intin, int16_t sub_id) {
    int16_t max_rows = (int16_t)(wk->height >= 16u ? wk->height / 16u : 1u);
    int16_t max_cols = (int16_t)(wk->width >= 8u ? wk->width / 8u : 1u);
    switch (sub_id) {
        case VDI_ESC_CHCELLS:
            if (pb->intout) { pb->intout[0] = max_rows; pb->intout[1] = max_cols; pb->contrl[4] = 2; }
            return GEM_VDI_OK;
        case VDI_ESC_EXIT_CUR:
            wk->alpha_mode = 0u;
            return GEM_VDI_OK;
        case VDI_ESC_ENTER_CUR:
            wk->alpha_mode = 1u;
            wk->alpha_row = 1;
            wk->alpha_col = 1;
            return GEM_VDI_OK;
        case VDI_ESC_CURUP:
            if (wk->alpha_row > 1) wk->alpha_row--;
            return GEM_VDI_OK;
        case VDI_ESC_CURDOWN:
            if (wk->alpha_row < max_rows) wk->alpha_row++;
            return GEM_VDI_OK;
        case VDI_ESC_CURRIGHT:
            if (wk->alpha_col < max_cols) wk->alpha_col++;
            return GEM_VDI_OK;
        case VDI_ESC_CURLEFT:
            if (wk->alpha_col > 1) wk->alpha_col--;
            return GEM_VDI_OK;
        case VDI_ESC_CURHOME:
            wk->alpha_row = 1; wk->alpha_col = 1;
            return GEM_VDI_OK;
        case VDI_ESC_EEOS:
        case VDI_ESC_EEOL: {
            int32_t y0 = (int32_t)(wk->alpha_row - 1) * 16;
            int32_t x0 = (int32_t)(wk->alpha_col - 1) * 8;
            int32_t y1 = (sub_id == VDI_ESC_EEOS) ? ((int32_t)wk->height - 1) : (y0 + 15);
            int32_t y;
            for (y = y0; y <= y1; ++y) {
                vdi_hline_emit(wk, y, (y == y0) ? x0 : 0, (int32_t)wk->width - 1, (uint16_t)wk->bg_color, 0xFFFFu);
            }
            return GEM_VDI_OK;
        }
        case VDI_ESC_CURADDRESS:
            if (pb->intin && n_intin >= 2) {
                int16_t r = pb->intin[0], c = pb->intin[1];
                if (r < 1) r = 1;
                if (r > max_rows) r = max_rows;
                if (c < 1) c = 1;
                if (c > max_cols) c = max_cols;
                wk->alpha_row = r;
                wk->alpha_col = c;
            }
            return GEM_VDI_OK;
        case VDI_ESC_CURTEXT:
            if (pb->intin && n_intin > 0) {
                uint8_t buf[128];
                uint16_t i, n = (uint16_t)(n_intin > 128 ? 128 : n_intin);
                int32_t gx = (int32_t)(wk->alpha_col - 1) * 8;
                int32_t gy = (int32_t)(wk->alpha_row - 1) * 16 + 13;
                for (i = 0u; i < n; ++i) buf[i] = (uint8_t)(pb->intin[i] & 0xFF);
                if (wk->ops && wk->ops->gtext) wk->ops->gtext(wk, gx, gy, buf, n);
                else                           vdi_raster_gtext(wk, gx, gy, buf, n);
                wk->alpha_chars_written += n;
                wk->alpha_col = (int16_t)(wk->alpha_col + (int16_t)n);
                while (wk->alpha_col > max_cols) {
                    wk->alpha_col = (int16_t)(wk->alpha_col - max_cols);
                    if (wk->alpha_row < max_rows) wk->alpha_row++;
                }
            }
            return GEM_VDI_OK;
        case VDI_ESC_RVON:
            wk->alpha_rev_video = 1u;
            return GEM_VDI_OK;
        case VDI_ESC_RVOFF:
            wk->alpha_rev_video = 0u;
            return GEM_VDI_OK;
        case VDI_ESC_Q_CURADDRESS:
            if (pb->intout) { pb->intout[0] = wk->alpha_row; pb->intout[1] = wk->alpha_col; pb->contrl[4] = 2; }
            return GEM_VDI_OK;
        case VDI_ESC_Q_TABSTATUS:
            if (pb->intout) { pb->intout[0] = (int16_t)wk->tablet_present; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        case VDI_ESC_HARDCOPY:
            wk->hardcopy_count++;
            if (wk->ops && wk->ops->update) wk->ops->update(wk);
            return GEM_VDI_OK;
        case VDI_ESC_DSPCUR:
            if (pb->ptsin && n_ptsin >= 1) {
                wk->mouse_x = pb->ptsin[0];
                wk->mouse_y = pb->ptsin[1];
            }
            wk->cursor_hide_depth = 0u;
            return GEM_VDI_OK;
        case VDI_ESC_RMCUR:
            wk->cursor_hide_depth = 1u;
            return GEM_VDI_OK;
        case VDI_ESC_OUTPUT_WINDOW:
            if (pb->ptsin && n_ptsin >= 2) {
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &wk->output_win.x0, &wk->output_win.y0);
                vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &wk->output_win.x1, &wk->output_win.y1);
            }
            if (wk->ops && wk->ops->update) wk->ops->update(wk);
            return GEM_VDI_OK;
        case VDI_ESC_CLEAR_DISP_LIST:
            wk->disp_list_clears++;
            return GEM_VDI_OK;
        case VDI_ESC_BIT_IMAGE:
            if (pb->intin && n_intin > 5) {
                int16_t k, len = (int16_t)(n_intin - 5);
                if (len > 63) len = 63;
                for (k = 0; k < len; ++k) wk->bit_image_path[k] = (char)(pb->intin[5 + k] & 0xFF);
                wk->bit_image_path[len] = '\0';
            }
            if (wk->ops == &k_drv_metafile_gem && pb->ptsin && n_ptsin >= 2) {
                int32_t pts[4];
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &pts[0], &pts[1]);
                vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &pts[2], &pts[3]);
                meta_ensure_header(wk);
                meta_write_record(wk, VDI_OP_ESCAPE, VDI_ESC_BIT_IMAGE, pts, 2u, pb->intin, (uint16_t)n_intin);
            }
            return GEM_VDI_OK;
        case VDI_ESC_VQ_SCAN: {
            int16_t g_slice = wk->scan_band_h > 0 ? wk->scan_band_h : 64;
            int16_t g_page = (int16_t)(((int32_t)wk->height + g_slice - 1) / g_slice);
            int16_t a_slice = (int16_t)(g_slice >= 16 ? (g_slice / 16) : 1);
            int16_t a_page = (int16_t)((max_rows + a_slice - 1) / a_slice);
            if (pb->intout) {
                pb->intout[0] = g_slice;
                pb->intout[1] = g_page;
                pb->intout[2] = a_slice;
                pb->intout[3] = a_page;
                pb->intout[4] = 1;
                pb->contrl[4] = 5;
            }
            return GEM_VDI_OK;
        }
        case VDI_ESC_ORIENT:
            if (pb->intin && n_intin >= 1 && pb->intin[0] >= 0) {
                wk->page_orient = (pb->intin[0] != 0) ? 1 : 0;
            }
            if (pb->intout) { pb->intout[0] = wk->page_orient; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        case VDI_ESC_COPIES:
            if (pb->intin && n_intin >= 1 && pb->intin[0] >= 1) {
                wk->page_copies = pb->intin[0];
            }
            if (pb->intout) { pb->intout[0] = wk->page_copies; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        case VDI_ESC_TRAY:
            if (pb->intin && n_intin >= 2) {
                if (pb->intin[0] >= 0) wk->tray_in  = pb->intin[0];
                if (pb->intin[1] >= 0) wk->tray_out = pb->intin[1];
            }
            if (pb->intout) { pb->intout[0] = wk->tray_in; pb->intout[1] = wk->tray_out; pb->contrl[4] = 2; }
            return GEM_VDI_OK;
        case VDI_ESC_PS_HALFTONE:
            if (pb->intin && n_intin >= 3) {
                int16_t ht = pb->intin[0];
                wk->ps_ht_type  = (ht >= 0 && ht <= 2) ? ht : 0;
                wk->ps_ht_angle = pb->intin[1];
                wk->ps_ht_lpi   = pb->intin[2] > 0 ? pb->intin[2] : 60;
            }
            if (pb->intout) {
                pb->intout[0] = wk->ps_ht_type;
                pb->intout[1] = wk->ps_ht_angle;
                pb->intout[2] = wk->ps_ht_lpi;
                pb->contrl[4] = 3;
            }
            return GEM_VDI_OK;
        case VDI_ESC_META_EXTENTS:
            if (pb->ptsin && n_ptsin >= 2) {
                int32_t pts[4];
                wk->meta_extents[0] = pb->ptsin[0]; wk->meta_extents[1] = pb->ptsin[1];
                wk->meta_extents[2] = pb->ptsin[2]; wk->meta_extents[3] = pb->ptsin[3];
                if (wk->ops == &k_drv_metafile_gem) {
                    pts[0] = pb->ptsin[0]; pts[1] = pb->ptsin[1];
                    pts[2] = pb->ptsin[2]; pts[3] = pb->ptsin[3];
                    meta_ensure_header(wk);
                    meta_write_record(wk, VDI_OP_ESCAPE, VDI_ESC_META_EXTENTS, pts, 2u, NULL, 0u);
                }
            }
            return GEM_VDI_OK;
        case VDI_ESC_WRITE_META:
            if (pb->intin && n_intin >= 1) {
                int16_t wm_op = pb->intin[0];
                if (wm_op == VDI_WM_PAGESIZE && n_intin >= 3) {
                    wk->meta_page_w_mm10 = pb->intin[1];
                    wk->meta_page_h_mm10 = pb->intin[2];
                } else if (wm_op == VDI_WM_COORDS && n_intin >= 5) {
                    wk->meta_coords[0] = pb->intin[1]; wk->meta_coords[1] = pb->intin[2];
                    wk->meta_coords[2] = pb->intin[3]; wk->meta_coords[3] = pb->intin[4];
                } else if (wm_op == VDI_WM_GROUP) {
                    int16_t flag = (n_intin >= 2) ? pb->intin[1] : 1;
                    if (flag > 0) wk->meta_group_depth++;
                    else if (wk->meta_group_depth > 0) wk->meta_group_depth--;
                } else if (wm_op == VDI_WM_BEZ_QUAL) {
                    int16_t q = (n_intin >= 2) ? pb->intin[1] : 75;
                    if (q < 0) q = 0;
                    if (q > 100) q = 100;
                    wk->bez_qual = (uint16_t)q;
                    if (pb->intout) { pb->intout[0] = (int16_t)wk->bez_qual; pb->contrl[4] = 1; }
                } else if (wm_op == VDI_WM_NO_LINE) {
                    wk->meta_no_line = (uint8_t)((n_intin >= 2) ? (pb->intin[1] != 0) : 1);
                } else if (wm_op == VDI_WM_SHADOW_ON) {
                    wk->meta_shadow_on = 1u;
                    if (n_intin >= 3) { wk->meta_shadow_dx = pb->intin[1]; wk->meta_shadow_dy = pb->intin[2]; }
                } else if (wm_op == VDI_WM_SHADOW_OFF) {
                    wk->meta_shadow_on = 0u;
                } else if (wm_op == VDI_WM_COMPOUND_START) {
                    wk->meta_compound_depth++;
                } else if (wm_op == VDI_WM_COMPOUND_END) {
                    if (wk->meta_compound_depth > 0) wk->meta_compound_depth--;
                }
                if (wk->ops == &k_drv_metafile_gem) {
                    meta_ensure_header(wk);
                    meta_write_record(wk, VDI_OP_ESCAPE, VDI_ESC_WRITE_META, NULL, 0u, pb->intin, (uint16_t)n_intin);
                }
            }
            return GEM_VDI_OK;
        case VDI_ESC_VM_FILENAME_100:
        case VDI_ESC_VM_FILENAME:
            if (pb->intin && n_intin > 0) {
                int16_t k, len = n_intin > 63 ? 63 : n_intin;
                for (k = 0; k < len; ++k) wk->meta_filename[k] = (char)(pb->intin[k] & 0xFF);
                wk->meta_filename[len] = '\0';
                if (wk->ops == &k_drv_metafile_gem) {
                    meta_ensure_header(wk);
                    meta_write_record(wk, VDI_OP_ESCAPE, sub_id, NULL, 0u, pb->intin, (uint16_t)n_intin);
                }
            }
            return GEM_VDI_OK;
        case VDI_ESC_VS_BKCOLOR: {
            int16_t prev = wk->bg_color;
            if (pb->intin && n_intin >= 1) wk->bg_color = (int16_t)vdi_clamp_color(wk, pb->intin[0]);
            if (pb->intout) { pb->intout[0] = prev; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        }
        case VDI_ESC_SETRGBI:
            if (pb->intin && n_intin >= 3) {
                uint16_t r = (uint16_t)(pb->intin[0] < 0 ? 0 : (pb->intin[0] > 1000 ? 1000 : pb->intin[0]));
                uint16_t g = (uint16_t)(pb->intin[1] < 0 ? 0 : (pb->intin[1] > 1000 ? 1000 : pb->intin[1]));
                uint16_t b = (uint16_t)(pb->intin[2] < 0 ? 0 : (pb->intin[2] > 1000 ? 1000 : pb->intin[2]));
                uint16_t ci = (n_intin >= 4) ? vdi_clamp_color(wk, pb->intin[3]) : vdi_clamp_color(wk, wk->fill_color);
                wk->direct_rgb1000[0] = r; wk->direct_rgb1000[1] = g; wk->direct_rgb1000[2] = b;
                wk->rgb1000[ci][0] = r; wk->rgb1000[ci][1] = g; wk->rgb1000[ci][2] = b;
                wk->palette_argb[ci] = vdi_rgb1000_to_argb(r, g, b);
                if (wk->ops && wk->ops->set_color) wk->ops->set_color(wk, ci, r, g, b);
            }
            return GEM_VDI_OK;
        case VDI_ESC_TOPBOT:
            if (pb->intin && n_intin >= 2) {
                wk->band_top = pb->intin[0];
                wk->band_bot = pb->intin[1];
            }
            if (pb->intout) { pb->intout[0] = wk->band_top; pb->intout[1] = wk->band_bot; pb->contrl[4] = 2; }
            return GEM_VDI_OK;
        default:
            return GEM_VDI_OK;
    }
}

static VDI_COLD int32_t vdi_handle_vex_op(gem_vdi_ctx_t *ctx, gem_vdi_wk_t *wk,
                                              int16_t op, gem_vdi_pb_t *pb) {
    gem_vdi_wk_t *phys = vdi_get_wk(ctx, wk->parent_handle);
    gem_vdi_vec_hook_t *slot = NULL;
    const gem_vdi_vec_hook_t *in_h = (const gem_vdi_vec_hook_t *)pb->ptr1;
    gem_vdi_vec_hook_t *out_h = (gem_vdi_vec_hook_t *)pb->ptr2;
    if (!phys) phys = wk;
    if (op == VDI_OP_VEX_TIMV)      slot = &phys->hook_timv;
    else if (op == VDI_OP_VEX_BUTV) slot = &phys->hook_butv;
    else if (op == VDI_OP_VEX_MOTV) slot = &phys->hook_motv;
    else if (op == VDI_OP_VEX_CURV) slot = &phys->hook_curv;
    if (!slot) return GEM_VDI_ERR_UNSUPPORTED;
    if (out_h) *out_h = *slot;
    if (in_h)  *slot  = *in_h;
    if (op == VDI_OP_VEX_TIMV && pb->intout) {
        pb->intout[0] = phys->timer_tick_ms;
        pb->contrl[4] = 1;
    }
    return GEM_VDI_OK;
}

static VDI_COLD void vdi_fsm_glyph_advance(gem_vdi_ctx_t *ctx, const gem_vdi_wk_t *wk,
                                               uint8_t ch, int32_t *out_int, int32_t *out_rem) {
    const gem_vdi_font_t *f = vdi_active_font(wk);
    uint16_t gw = f ? vdi_font_glyph_span(f, ch, NULL, NULL) : 8u;
    int32_t base_pt = (f && f->point_size > 0u) ? (int32_t)f->point_size : 8;
    int32_t scale_pt = (wk->arb_setsize > 0) ? (int32_t)wk->arb_setsize
                     : ((wk->arb_pt > 0) ? (int32_t)wk->arb_pt : base_pt);
    int64_t q14 = ((int64_t)gw * (int64_t)scale_pt * GEM_VDI_FSM_Q14_SCALE) / (int64_t)base_pt;
    int64_t adv_i64 = gem_vdi_fsm_floor_div_i64(q14, GEM_VDI_FSM_Q14_SCALE);
    int32_t adv_i = (int32_t)adv_i64;
    int32_t adv_r = (int32_t)(q14 - (adv_i64 * GEM_VDI_FSM_Q14_SCALE));
    /* Record into bounded persistent glyph cache */
    if (ctx && f) {
        uint16_t k;
        int found = 0;
        for (k = 0u; k < ctx->glyph_cache_count; ++k) {
            gem_vdi_glyph_cache_entry_t *e = &ctx->glyph_cache[k];
            if (e->font_id == f->font_id && e->point_size == (uint16_t)scale_pt && e->glyph_ch == (uint16_t)ch) {
                e->hits++;
                found = 1;
                break;
            }
        }
        if (!found) {
            uint16_t idx = (ctx->glyph_cache_count < GEM_VDI_GLYPH_CACHE_CAP)
                           ? ctx->glyph_cache_count++
                           : (uint16_t)(ch % GEM_VDI_GLYPH_CACHE_CAP);
            ctx->glyph_cache[idx].font_id    = f->font_id;
            ctx->glyph_cache[idx].point_size = (uint16_t)scale_pt;
            ctx->glyph_cache[idx].glyph_ch   = (uint16_t)ch;
            ctx->glyph_cache[idx].adv_x      = (int16_t)adv_i;
            ctx->glyph_cache[idx].adv_rem    = (uint16_t)adv_r;
            ctx->glyph_cache[idx].hits       = 1u;
        }
    }
    if (out_int) *out_int = adv_i;
    if (out_rem) *out_rem = adv_r;
}

static VDI_COLD int32_t vdi_handle_fsm_op(gem_vdi_ctx_t *ctx, gem_vdi_wk_t *wk,
                                              int16_t op, int16_t sub_id, gem_vdi_pb_t *pb,
                                              int16_t n_ptsin, int16_t n_intin) {
    (void)sub_id;
    switch (op) {
        case VDI_OP_VQT_F_EXTENT: {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            int32_t acc_i = 0, acc_r = 0, th;
            int16_t i;
            for (i = 0; i < n_intin && pb->intin; ++i) {
                int32_t ai = 0, ar = 0;
                vdi_fsm_glyph_advance(ctx, wk, (uint8_t)(pb->intin[i] & 0xFF), &ai, &ar);
                acc_i += ai;
                acc_r += ar;
                if (acc_r >= 16384) { acc_i += (acc_r >> 14); acc_r &= 16383; }
            }
            if (acc_r >= 8192) acc_i++;
            th = (wk->arb_pt > 0) ? (int32_t)wk->arb_pt : (f ? (int32_t)f->form_height : 8);
            if (wk->text_skew_10 != 0) {
                int32_t sk = vdi_abs32(vdi_scale_q15(th, vdi_sin_q15(vdi_abs32(wk->text_skew_10))));
                acc_i += sk;
            }
            if (pb->ptsout) {
                pb->ptsout[0] = 0;                    pb->ptsout[1] = 0;
                pb->ptsout[2] = vdi_clamp_i16(acc_i); pb->ptsout[3] = 0;
                pb->ptsout[4] = vdi_clamp_i16(acc_i); pb->ptsout[5] = vdi_clamp_i16(th);
                pb->ptsout[6] = 0;                    pb->ptsout[7] = vdi_clamp_i16(th);
                pb->contrl[2] = 4;
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_V_FTEXT: {
            int32_t bx = 0, by = 0, pen_i = 0, pen_r = 0;
            int16_t i;
            if (!pb->ptsin || n_ptsin < 1 || !pb->intin || n_intin <= 0) return GEM_VDI_OK;
            vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &bx, &by);
            for (i = 0; i < n_intin; ++i) {
                uint8_t ch = (uint8_t)(pb->intin[i] & 0xFF);
                int32_t ai = 0, ar = 0;
                int32_t gx = bx + (wk->text_mirror_x ? -pen_i : pen_i);
                int32_t gy = by;
                if (sub_id == 1 && (i + 1) < n_ptsin) {
                    gx += pb->ptsin[(i + 1) * 2];
                    gy += pb->ptsin[(i + 1) * 2 + 1];
                }
                if (wk->ops && wk->ops->gtext) wk->ops->gtext(wk, gx, gy, &ch, 1u);
                else                           vdi_raster_gtext(wk, gx, gy, &ch, 1u);
                vdi_fsm_glyph_advance(ctx, wk, ch, &ai, &ar);
                pen_i += ai;
                pen_r += ar;
                if (pen_r >= 16384) { pen_i += (pen_r >> 14); pen_r &= 16383; }
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_V_KILLOUTLINE:
            wk->outline_active = 0u;
            return GEM_VDI_OK;
        case VDI_OP_V_GETOUTLINE: {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            int16_t *xy_out = (int16_t *)pb->ptr1;
            uint8_t *bez_out = (uint8_t *)pb->ptr2;
            uint8_t ch = (pb->intin && n_intin >= 1) ? (uint8_t)(pb->intin[0] & 0xFF) : 65u;
            int16_t max_pts = (pb->intin && n_intin >= 2) ? pb->intin[1] : 32;
            uint16_t bit_x0 = 0u, gw = 8u, gx, gy;
            int32_t min_x = 32767, max_x = -1, min_y = 32767, max_y = -1;
            int16_t n_out = 0;
            if (!f || !xy_out || !bez_out || max_pts < 7) {
                vdi_record_fsm_error(wk, -1);
                if (pb->intout) { pb->intout[0] = 0; pb->contrl[4] = 1; }
                return GEM_VDI_OK;
            }
            vdi_font_glyph_span(f, ch, &bit_x0, &gw);
            for (gy = 0u; gy < f->form_height; ++gy) {
                for (gx = 0u; gx < gw; ++gx) {
                    if (vdi_font_glyph_pixel(f, bit_x0, gx, gy)) {
                        if ((int32_t)gx < min_x) min_x = (int32_t)gx;
                        if ((int32_t)gx > max_x) max_x = (int32_t)gx;
                        if ((int32_t)gy < min_y) min_y = (int32_t)gy;
                        if ((int32_t)gy > max_y) max_y = (int32_t)gy;
                    }
                }
            }
            if (max_x < min_x) { min_x = 0; max_x = (int32_t)gw; min_y = 0; max_y = (int32_t)f->form_height; }
            {
                /* Emit closed cubic-spline Bezier glyph hull (7 pts = 2 cubic arcs) in scaled outline units */
                int32_t s_num = wk->arb_pt > 0 ? wk->arb_pt : (int32_t)f->form_height;
                int32_t s_den = f->form_height > 0u ? (int32_t)f->form_height : 8;
                int32_t lx0 = (min_x * s_num) / s_den, lx1 = ((max_x + 1) * s_num) / s_den;
                int32_t ly0 = (min_y * s_num) / s_den, ly1 = ((max_y + 1) * s_num) / s_den;
                int32_t mx = (lx0 + lx1) / 2;
                int16_t pts[14];
                uint8_t flg[7] = { 0x03u, 0x00u, 0x00u, 0x01u, 0x00u, 0x00u, 0x00u };
                pts[0]  = (int16_t)mx;  pts[1]  = (int16_t)ly0;
                pts[2]  = (int16_t)lx1; pts[3]  = (int16_t)ly0;
                pts[4]  = (int16_t)lx1; pts[5]  = (int16_t)ly1;
                pts[6]  = (int16_t)mx;  pts[7]  = (int16_t)ly1;
                pts[8]  = (int16_t)lx0; pts[9]  = (int16_t)ly1;
                pts[10] = (int16_t)lx0; pts[11] = (int16_t)ly0;
                pts[12] = (int16_t)mx;  pts[13] = (int16_t)ly0;
                vdi_memcpy(xy_out, pts, sizeof(pts));
                vdi_memcpy(bez_out, flg, sizeof(flg));
                n_out = 7;
            }
            wk->outline_active = 1u;
            if (pb->intout) { pb->intout[0] = n_out; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        }
        case VDI_OP_VST_ERROR: {
            int16_t prev = wk->fsm_last_error;
            if (pb->intin && n_intin >= 1) wk->fsm_error_mode = pb->intin[0];
            if (wk->fsm_error_mode == 2)   wk->fsm_error_ptr  = (int16_t *)pb->ptr1;
            else                           wk->fsm_error_ptr  = NULL;
            if (pb->intout) { pb->intout[0] = prev; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        }
        case VDI_OP_VST_ARBPT:
        case VDI_OP_VST_SETSIZE: {
            int16_t req = (pb->intin && n_intin >= 1) ? pb->intin[0] : 10;
            int16_t mag = (int16_t)vdi_abs32(req);
            if (mag < 1) mag = 1;
            if (mag > 512) mag = 512;
            wk->text_mirror_x = (req < 0) ? 1u : 0u;
            if (op == VDI_OP_VST_ARBPT) {
                wk->arb_pt = mag;
                wk->text_point = mag;
                wk->text_height = mag;
            } else {
                wk->arb_setsize = mag;
            }
            if (pb->intout) { pb->intout[0] = mag; pb->contrl[4] = 1; }
            if (pb->ptsout) {
                int16_t cw = wk->arb_setsize > 0 ? wk->arb_setsize : (int16_t)((mag * 3) / 4 + 1);
                int16_t ch = wk->arb_pt > 0 ? wk->arb_pt : mag;
                pb->ptsout[0] = cw; pb->ptsout[1] = ch;
                pb->ptsout[2] = (int16_t)(cw + 1); pb->ptsout[3] = (int16_t)(ch + 2);
                pb->contrl[2] = 2;
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_VQT_ADVANCE: {
            uint8_t ch = (pb->intin && n_intin >= 1) ? (uint8_t)(pb->intin[0] & 0xFF) : 32u;
            int32_t ai = 0, ar = 0;
            int32_t rot = vdi_norm_angle(wk->text_rotation);
            vdi_fsm_glyph_advance(ctx, wk, ch, &ai, &ar);
            if (wk->text_mirror_x) ai = -ai;
            if (pb->ptsout) {
                if (rot >= 450 && rot < 1350) {
                    pb->ptsout[0] = 0; pb->ptsout[1] = vdi_clamp_i16(-ai);
                    pb->ptsout[2] = 0; pb->ptsout[3] = vdi_clamp_i16(ar);
                } else {
                    pb->ptsout[0] = vdi_clamp_i16(ai); pb->ptsout[1] = 0;
                    pb->ptsout[2] = vdi_clamp_i16(ar); pb->ptsout[3] = 0;
                }
                pb->contrl[2] = 2;
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_VQT_DEVINFO: {
            int16_t devnum = (pb->intin && n_intin >= 1) ? pb->intin[0] : 1;
            const char *dname = NULL;
            uint32_t s;
            int16_t is_open = 0;
            size_t len, i;
            if (devnum >= 1 && devnum <= 9)        dname = "SCREEN.SYS";
            else if (devnum >= 21 && devnum <= 29) dname = "PRINTER.SYS";
            else if (devnum >= 31 && devnum <= 39) dname = "META.SYS";
            else if (devnum >= 41 && devnum <= 49) dname = "SVG.SYS";
            else if (devnum >= 61 && devnum <= 69) dname = "MEMORY.SYS";
            else if (devnum >= 91 && devnum <= 99) dname = "IMG.SYS";
            else {
                for (s = 0u; s < ctx->custom_driver_count; ++s) {
                    const gem_vdi_driver_ops_t *cd = ctx->custom_drivers[s];
                    if (cd && devnum >= cd->dev_id_min && devnum <= cd->dev_id_max) {
                        dname = cd->name;
                        break;
                    }
                }
            }
            for (s = 0u; s < GEM_VDI_MAX_WORKSTATIONS; ++s) {
                if (ctx->wks[s].active && ctx->wks[s].device_id == devnum) { is_open = 1; break; }
            }
            if (pb->ptsout) { pb->ptsout[0] = is_open; pb->ptsout[1] = 0; pb->contrl[2] = 1; }
            if (pb->intout) {
                if (!dname) {
                    pb->contrl[4] = 0;
                } else {
                    len = vdi_strlen(dname);
                    if (len > 63u) len = 63u;
                    for (i = 0u; i < len; ++i) pb->intout[i] = (int16_t)(uint8_t)dname[i];
                    pb->contrl[4] = (int16_t)len;
                }
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_V_SAVECACHE: {
            uint8_t *buf = (uint8_t *)pb->ptr1;
            int16_t cap = (pb->intin && n_intin >= 1) ? pb->intin[0] : 0;
            uint16_t cnt = ctx->glyph_cache_count;
            uint32_t needed = 8u + (uint32_t)cnt * 12u;
            uint16_t k;
            int16_t rc = -1;
            if (buf && (uint32_t)cap >= needed) {
                buf[0] = 'G'; buf[1] = 'C'; buf[2] = 'C'; buf[3] = 'H';
                buf[4] = (uint8_t)(cnt & 0xFFu); buf[5] = (uint8_t)(cnt >> 8);
                buf[6] = 0u; buf[7] = 0u;
                for (k = 0u; k < cnt; ++k) {
                    const gem_vdi_glyph_cache_entry_t *e = &ctx->glyph_cache[k];
                    uint8_t *p = buf + 8u + (size_t)k * 12u;
                    uint16_t vals[6];
                    int v;
                    vals[0] = e->font_id; vals[1] = e->point_size; vals[2] = e->glyph_ch;
                    vals[3] = (uint16_t)e->adv_x; vals[4] = e->adv_rem; vals[5] = e->hits;
                    for (v = 0; v < 6; ++v) {
                        p[v * 2]     = (uint8_t)(vals[v] & 0xFFu);
                        p[v * 2 + 1] = (uint8_t)((vals[v] >> 8) & 0xFFu);
                    }
                }
                rc = 0;
            }
            if (pb->intout) {
                pb->intout[0] = rc;
                pb->intout[1] = (int16_t)cnt;
                pb->intout[2] = (int16_t)needed;
                pb->contrl[4] = 3;
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_V_LOADCACHE: {
            const uint8_t *buf = (const uint8_t *)pb->ptr1;
            int16_t len = (pb->intin && n_intin >= 1) ? pb->intin[0] : 0;
            int16_t append = (pb->intin && n_intin >= 2) ? pb->intin[1] : 0;
            int16_t rc = -1;
            if (buf && len >= 8 && buf[0] == 'G' && buf[1] == 'C' && buf[2] == 'C' && buf[3] == 'H') {
                uint16_t cnt = vdi_get_le16(buf + 4u);
                if (8u + (uint32_t)cnt * 12u <= (uint32_t)len) {
                    uint16_t k;
                    if (!append) ctx->glyph_cache_count = 0u;
                    for (k = 0u; k < cnt && ctx->glyph_cache_count < GEM_VDI_GLYPH_CACHE_CAP; ++k) {
                        const uint8_t *p = buf + 8u + (size_t)k * 12u;
                        gem_vdi_glyph_cache_entry_t *e = &ctx->glyph_cache[ctx->glyph_cache_count++];
                        e->font_id    = vdi_get_le16(p + 0u);
                        e->point_size = vdi_get_le16(p + 2u);
                        e->glyph_ch   = vdi_get_le16(p + 4u);
                        e->adv_x      = (int16_t)vdi_get_le16(p + 6u);
                        e->adv_rem    = vdi_get_le16(p + 8u);
                        e->hits       = vdi_get_le16(p + 10u);
                    }
                    rc = 0;
                }
            }
            if (rc != 0) vdi_record_fsm_error(wk, -2);
            if (pb->intout) {
                pb->intout[0] = rc;
                pb->intout[1] = (int16_t)ctx->glyph_cache_count;
                pb->contrl[4] = 2;
            }
            return GEM_VDI_OK;
        }
        case VDI_OP_V_FLUSHCACHE:
            ctx->glyph_cache_count = 0u;
            if (pb->intout) { pb->intout[0] = 0; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        case VDI_OP_VST_SKEW: {
            int16_t sk = (pb->intin && n_intin >= 1) ? pb->intin[0] : 0;
            if (sk < -900) sk = -900;
            if (sk > 900)  sk = 900;
            wk->text_skew_10 = sk;
            if (pb->intout) { pb->intout[0] = wk->text_skew_10; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        }
        case VDI_OP_VQT_CACHESIZE: {
            int16_t which = (pb->intin && n_intin >= 1) ? pb->intin[0] : 0;
            uint32_t total = (which == 0) ? 32768u : (uint32_t)(GEM_VDI_GLYPH_CACHE_CAP * sizeof(gem_vdi_glyph_cache_entry_t));
            uint32_t used = (uint32_t)ctx->glyph_cache_count * (uint32_t)sizeof(gem_vdi_glyph_cache_entry_t);
            uint32_t free_b = (total > used) ? (total - used) : 0u;
            if (pb->intout) {
                pb->intout[0] = (int16_t)((free_b >> 16) & 0xFFFFu);
                pb->intout[1] = (int16_t)(free_b & 0xFFFFu);
                pb->contrl[4] = 2;
            }
            return GEM_VDI_OK;
        }
        default:
            return GEM_VDI_ERR_UNSUPPORTED;
    }
}

static VDI_COLD void vdi_handle_etext(gem_vdi_wk_t *wk, gem_vdi_pb_t *pb,
                                          int16_t n_ptsin, int16_t n_intin) {
    int32_t cx, cy;
    int16_t i;
    if (!pb->ptsin || n_ptsin < 1 || !pb->intin || n_intin <= 0) return;
    vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &cx, &cy);
    for (i = 0; i < n_intin; ++i) {
        uint8_t ch = (uint8_t)(pb->intin[i] & 0xFF);
        if (wk->ops && wk->ops->gtext) wk->ops->gtext(wk, cx, cy, &ch, 1u);
        else                           vdi_raster_gtext(wk, cx, cy, &ch, 1u);
        if (i + 1 < n_ptsin) {
            cx += (int32_t)pb->ptsin[(i + 1) * 2];
            cy += (int32_t)pb->ptsin[(i + 1) * 2 + 1];
        } else {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            cx += f ? (int32_t)vdi_font_glyph_span(f, ch, NULL, NULL) : 8;
        }
    }
}

/* =========================================================================
 * Canonical VDIPB Parameter-Block Dispatcher (ALL Standard VDI Opcodes)
 * ========================================================================= */

int32_t gem_vdi_dispatch(gem_vdi_ctx_t *ctx, gem_vdi_pb_t *pb) {
    int16_t op, n_ptsin, n_intin, sub_id, handle;
    gem_vdi_wk_t *wk;
    if (!ctx || ctx->magic != GEM_VDI_ABI_MAGIC || !pb || !pb->contrl) {
        return GEM_VDI_ERR_INVAL;
    }
    op      = pb->contrl[0];
    n_ptsin = pb->contrl[1];
    n_intin = pb->contrl[3];
    sub_id  = pb->contrl[5];
    handle  = pb->contrl[6];
    pb->contrl[2] = 0; /* #ptsout */
    pb->contrl[4] = 0; /* #intout */

    /* Opcode 1: v_opnwk (Physical Workstation) */
    if (op == VDI_OP_OPNWK) {
        uint32_t slot;
        int16_t dev_id = (pb->intin && n_intin >= 1) ? pb->intin[0] : VDI_DEV_SCREEN_ARGB32;
        int16_t work_out[57];
        for (slot = 0u; slot < GEM_VDI_MAX_WORKSTATIONS; ++slot) {
            if (!ctx->wks[slot].active) break;
        }
        if (slot >= GEM_VDI_MAX_WORKSTATIONS) {
            pb->contrl[6] = 0;
            return GEM_VDI_ERR_FULL;
        }
        wk = &ctx->wks[slot];
        vdi_memzero(wk, sizeof(*wk));
        wk->active        = 1u;
        wk->is_virtual    = 0u;
        wk->handle        = (int16_t)(slot + 1u);
        wk->parent_handle = wk->handle;
        wk->device_id     = dev_id;
        wk->width         = 640u;
        wk->height        = 480u;
        wk->nplanes       = (dev_id >= 21 && dev_id <= 29) ? 1u : 32u;
        wk->pixel_w_um    = 264u;
        wk->pixel_h_um    = 264u;
        wk->ctx           = ctx;
        wk->ops           = vdi_find_driver(ctx, dev_id);
        vdi_init_wk_defaults(wk, (n_intin >= 11 && pb->intin) ? pb->intin : NULL);
        vdi_recompute_clip_eff(wk);
        if (wk->ops && wk->ops->open) {
            int32_t rc = wk->ops->open(wk);
            if (rc != GEM_VDI_OK) {
                wk->active = 0u;
                pb->contrl[6] = 0;
                return rc;
            }
        }
        wk->opcodes_executed++;
        pb->contrl[6] = wk->handle;
        vdi_fill_work_out(wk, 0, work_out);
        if (pb->intout) {
            int i;
            for (i = 0; i < 45; ++i) pb->intout[i] = work_out[i];
            pb->contrl[4] = 45;
        }
        if (pb->ptsout) {
            int i;
            for (i = 0; i < 12; ++i) pb->ptsout[i] = work_out[45 + i];
            pb->contrl[2] = 6;
        }
        return GEM_VDI_OK;
    }

    /* Opcode 100: v_opnvwk (Virtual Workstation sharing parent surface/driver) */
    if (op == VDI_OP_OPNVWK) {
        gem_vdi_wk_t *parent = vdi_get_wk(ctx, handle);
        uint32_t slot;
        int16_t work_out[57];
        if (!parent) {
            pb->contrl[6] = 0;
            return GEM_VDI_ERR_HANDLE;
        }
        for (slot = 0u; slot < GEM_VDI_MAX_WORKSTATIONS; ++slot) {
            if (!ctx->wks[slot].active) break;
        }
        if (slot >= GEM_VDI_MAX_WORKSTATIONS) {
            pb->contrl[6] = 0;
            return GEM_VDI_ERR_FULL;
        }
        wk = &ctx->wks[slot];
        vdi_memzero(wk, sizeof(*wk));
        wk->active        = 1u;
        wk->is_virtual    = 1u;
        wk->handle        = (int16_t)(slot + 1u);
        wk->parent_handle = parent->handle;
        wk->device_id     = parent->device_id;
        wk->width         = parent->width;
        wk->height        = parent->height;
        wk->nplanes       = parent->nplanes;
        wk->pixel_w_um    = parent->pixel_w_um;
        wk->pixel_h_um    = parent->pixel_h_um;
        wk->surface       = parent->surface;
        wk->stream_buf    = parent->stream_buf;
        wk->stream_cap    = parent->stream_cap;
        wk->write_fn      = parent->write_fn;
        wk->write_user    = parent->write_user;
        wk->ops           = parent->ops;
        wk->drv_priv      = parent->drv_priv;
        wk->ctx           = ctx;
        vdi_init_wk_defaults(wk, (n_intin >= 11 && pb->intin) ? pb->intin : NULL);
        vdi_recompute_clip_eff(wk);
        wk->opcodes_executed++;
        pb->contrl[6] = wk->handle;
        vdi_fill_work_out(wk, 0, work_out);
        if (pb->intout) {
            int i;
            for (i = 0; i < 45; ++i) pb->intout[i] = work_out[i];
            pb->contrl[4] = 45;
        }
        if (pb->ptsout) {
            int i;
            for (i = 0; i < 12; ++i) pb->ptsout[i] = work_out[45 + i];
            pb->contrl[2] = 6;
        }
        return GEM_VDI_OK;
    }

    /* Opcode -1: GDOS Escape (includes v_set_app_buff sub_id=6) */
    if (op == VDI_OP_GDOS_ESCAPE) {
        if (sub_id == VDI_GDOS_SET_APP_BUFF) {
            wk = vdi_get_wk(ctx, handle);
            if (!wk) return GEM_VDI_ERR_HANDLE;
            wk->app_bez_buf = (int32_t *)pb->ptr1;
            wk->app_bez_cap = (pb->intin && n_intin >= 1 && pb->intin[0] > 0) ? (uint16_t)pb->intin[0] : 0u;
            if (pb->intout) {
                pb->intout[0] = (int16_t)wk->app_bez_cap;
                pb->contrl[4] = 1;
            }
            return GEM_VDI_OK;
        }
        if (pb->intout) {
            pb->intout[0] = (int16_t)ctx->font_count;
            pb->contrl[4] = 1;
        }
        return GEM_VDI_OK;
    }

    wk = vdi_get_wk(ctx, handle);
    if (!wk) return GEM_VDI_ERR_HANDLE;
    wk->opcodes_executed++;

    switch (op) {
        case VDI_OP_CLSWK:
        case VDI_OP_CLSVWK:
            if (op == VDI_OP_CLSWK && wk->ops && wk->ops->close) {
                wk->ops->close(wk);
            }
            /* Keep stream_len queryable after v_clswk by leaving metadata intact */
            wk->active = 0u;
            return GEM_VDI_OK;

        case VDI_OP_CLRWK:
            if (wk->ops && wk->ops->clear) wk->ops->clear(wk);
            return GEM_VDI_OK;

        case VDI_OP_UPDWK:
            if (wk->ops && wk->ops->update) wk->ops->update(wk);
            return GEM_VDI_OK;

        case VDI_OP_ESCAPE:
            return vdi_handle_escape(wk, pb, n_ptsin, n_intin, sub_id);

        case VDI_OP_PLINE: {
            int32_t pts[GEM_VDI_MAX_POLY_VERTS * 2];
            uint16_t n = (n_ptsin > 0) ? (uint16_t)n_ptsin : 0u;
            uint16_t i;
            if (!pb->ptsin || n < 2u) return GEM_VDI_OK;
            if (n > GEM_VDI_MAX_POLY_VERTS) n = GEM_VDI_MAX_POLY_VERTS;
            for (i = 0u; i < n; ++i) {
                vdi_coord_to_rc(wk, pb->ptsin[i * 2u], pb->ptsin[i * 2u + 1u],
                                &pts[i * 2u], &pts[i * 2u + 1u]);
            }
            if (sub_id == 13 && wk->bez_enabled && pb->intin) {
                uint8_t barr[GEM_VDI_MAX_POLY_VERTS];
                for (i = 0u; i < n; ++i) {
                    barr[i] = (i < (uint16_t)n_intin) ? (uint8_t)(pb->intin[i] & 0xFF) : 0u;
                }
                if (wk->ops && wk->ops->bez) {
                    wk->ops->bez(wk, 0, pts, barr, n);
                } else {
                    int16_t ext[4] = {0, 0, 0, 0};
                    int16_t tp = 0, tm = 0;
                    vdi_raster_bez(wk, 0, pts, barr, n, ext, &tp, &tm);
                    if (pb->ptsout) {
                        pb->ptsout[0] = ext[0]; pb->ptsout[1] = ext[1];
                        pb->ptsout[2] = ext[2]; pb->ptsout[3] = ext[3];
                        pb->contrl[2] = 2;
                    }
                    if (pb->intout) {
                        pb->intout[0] = tp; pb->intout[1] = tm;
                        pb->contrl[4] = 2;
                    }
                }
            } else if (sub_id == 0 && n_intin > 0 && pb->intin) {
                /* GEM/3.1 jump-point list: disconnected sub-polylines */
                uint16_t start = 0u;
                int16_t j;
                for (j = 0; j <= n_intin; ++j) {
                    uint16_t end = (j < n_intin && pb->intin[j] >= 0 && (uint16_t)pb->intin[j] <= n)
                                   ? (uint16_t)pb->intin[j] : n;
                    if (end > start && (uint16_t)(end - start) >= 2u) {
                        if (wk->ops && wk->ops->pline) wk->ops->pline(wk, pts + start * 2u, (uint16_t)(end - start));
                        else vdi_raster_polyline(wk, pts + start * 2u, (uint16_t)(end - start), 1);
                    }
                    if (end > start) start = end;
                }
            } else {
                if (wk->ops && wk->ops->pline) wk->ops->pline(wk, pts, n);
                else vdi_raster_polyline(wk, pts, n, 1);
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_PMARKER: {
            int32_t pts[GEM_VDI_MAX_POLY_VERTS * 2];
            uint16_t n = (n_ptsin > 0) ? (uint16_t)n_ptsin : 0u;
            uint16_t i;
            if (!pb->ptsin || n == 0u) return GEM_VDI_OK;
            if (n > GEM_VDI_MAX_POLY_VERTS) n = GEM_VDI_MAX_POLY_VERTS;
            for (i = 0u; i < n; ++i) {
                vdi_coord_to_rc(wk, pb->ptsin[i * 2u], pb->ptsin[i * 2u + 1u],
                                &pts[i * 2u], &pts[i * 2u + 1u]);
            }
            if (wk->ops && wk->ops->pmarker) wk->ops->pmarker(wk, pts, n);
            else vdi_raster_pmarker(wk, pts, n);
            return GEM_VDI_OK;
        }

        case VDI_OP_GTEXT: {
            int32_t x, y;
            uint8_t buf[256];
            uint16_t n = (n_intin > 0) ? (uint16_t)n_intin : 0u;
            uint16_t i;
            if (!pb->ptsin || !pb->intin || n == 0u) return GEM_VDI_OK;
            if (n > 256u) n = 256u;
            vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x, &y);
            for (i = 0u; i < n; ++i) buf[i] = (uint8_t)(pb->intin[i] & 0xFF);
            if (wk->ops && wk->ops->gtext) wk->ops->gtext(wk, x, y, buf, n);
            else vdi_raster_gtext(wk, x, y, buf, n);
            return GEM_VDI_OK;
        }

        case VDI_OP_FILLAREA: {
            int32_t pts[GEM_VDI_MAX_POLY_VERTS * 2];
            uint16_t n = (n_ptsin > 0) ? (uint16_t)n_ptsin : 0u;
            uint16_t i;
            if (!pb->ptsin || n < 3u) return GEM_VDI_OK;
            if (n > GEM_VDI_MAX_POLY_VERTS) n = GEM_VDI_MAX_POLY_VERTS;
            for (i = 0u; i < n; ++i) {
                vdi_coord_to_rc(wk, pb->ptsin[i * 2u], pb->ptsin[i * 2u + 1u],
                                &pts[i * 2u], &pts[i * 2u + 1u]);
            }
            if (sub_id == 13 && wk->bez_enabled && pb->intin) {
                uint8_t barr[GEM_VDI_MAX_POLY_VERTS];
                for (i = 0u; i < n; ++i) {
                    barr[i] = (i < (uint16_t)n_intin) ? (uint8_t)(pb->intin[i] & 0xFF) : 0u;
                }
                if (wk->ops && wk->ops->bez) {
                    wk->ops->bez(wk, 1, pts, barr, n);
                } else {
                    int16_t ext[4] = {0, 0, 0, 0};
                    int16_t tp = 0, tm = 0;
                    vdi_raster_bez(wk, 1, pts, barr, n, ext, &tp, &tm);
                    if (pb->ptsout) {
                        pb->ptsout[0] = ext[0]; pb->ptsout[1] = ext[1];
                        pb->ptsout[2] = ext[2]; pb->ptsout[3] = ext[3];
                        pb->contrl[2] = 2;
                    }
                    if (pb->intout) {
                        pb->intout[0] = tp; pb->intout[1] = tm;
                        pb->contrl[4] = 2;
                    }
                }
            } else if (sub_id == 0 && n_intin > 0 && pb->intin) {
                /* GEM/3.1 jump-point list: disconnected multi-polygons */
                uint16_t start = 0u;
                int16_t j;
                for (j = 0; j <= n_intin; ++j) {
                    uint16_t end = (j < n_intin && pb->intin[j] >= 0 && (uint16_t)pb->intin[j] <= n)
                                   ? (uint16_t)pb->intin[j] : n;
                    if (end > start && (uint16_t)(end - start) >= 3u) {
                        if (wk->ops && wk->ops->fillarea) wk->ops->fillarea(wk, pts + start * 2u, (uint16_t)(end - start));
                        else vdi_raster_fillarea(wk, pts + start * 2u, (uint16_t)(end - start));
                    }
                    if (end > start) start = end;
                }
            } else {
                if (wk->ops && wk->ops->fillarea) wk->ops->fillarea(wk, pts, n);
                else vdi_raster_fillarea(wk, pts, n);
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_CELLARRAY:
            return vdi_handle_cellarray(wk, pb, n_ptsin, n_intin);

        case VDI_OP_VQ_CELLARRAY:
            return vdi_handle_vq_cellarray(wk, pb, n_ptsin);

        case VDI_OP_GDP: {
            int32_t pts[16];
            uint16_t np = (n_ptsin > 0) ? (uint16_t)n_ptsin : 0u;
            uint16_t ni = (n_intin > 0) ? (uint16_t)n_intin : 0u;
            if (sub_id == VDI_GDP_ETEXT) {
                vdi_handle_etext(wk, pb, n_ptsin, n_intin);
                return GEM_VDI_OK;
            }
            if (sub_id == VDI_GDP_BEZ_CTRL) {
                wk->bez_enabled = (np > 0u) ? 1u : 0u;
                if (pb->intout) {
                    pb->intout[0] = wk->bez_enabled ? 5 : 0;
                    pb->contrl[4] = 1;
                }
                return GEM_VDI_OK;
            }
            if (np > 8u) np = 8u;
            if (!pb->ptsin || np < 2u) return GEM_VDI_OK;
            if (sub_id == VDI_GDP_CIRCLE && np >= 3u) {
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &pts[0], &pts[1]);
                pts[2] = 0; pts[3] = 0;
                pts[4] = vdi_radius_x_to_rc(wk, pb->ptsin[4]);
                pts[5] = 0;
            } else if ((sub_id == VDI_GDP_ARC || sub_id == VDI_GDP_PIESLICE) && np >= 4u) {
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &pts[0], &pts[1]);
                pts[2] = 0; pts[3] = 0; pts[4] = 0; pts[5] = 0;
                pts[6] = vdi_radius_x_to_rc(wk, pb->ptsin[6]);
                pts[7] = 0;
            } else if ((sub_id == VDI_GDP_ELLIPSE || sub_id == VDI_GDP_ELLARC || sub_id == VDI_GDP_ELLPIE) && np >= 2u) {
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &pts[0], &pts[1]);
                pts[2] = vdi_radius_x_to_rc(wk, pb->ptsin[2]);
                pts[3] = vdi_radius_y_to_rc(wk, pb->ptsin[3]);
            } else if (sub_id == VDI_GDP_JUSTIFIED && np >= 2u) {
                vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &pts[0], &pts[1]);
                pts[2] = vdi_radius_x_to_rc(wk, pb->ptsin[2]);
                pts[3] = 0;
            } else {
                uint16_t k;
                for (k = 0u; k < np; ++k) {
                    vdi_coord_to_rc(wk, pb->ptsin[k * 2u], pb->ptsin[k * 2u + 1u],
                                    &pts[k * 2u], &pts[k * 2u + 1u]);
                }
            }
            if (wk->ops && wk->ops->gdp) {
                wk->ops->gdp(wk, sub_id, pts, np, pb->intin, ni);
                return GEM_VDI_OK;
            }
            switch (sub_id) {
                case VDI_GDP_BAR:
                    vdi_raster_rect(wk, pts[0], pts[1], pts[2], pts[3], 1);
                    break;
                case VDI_GDP_ARC:
                    if (np >= 4u && ni >= 2u && pb->intin)
                        vdi_raster_arc_or_pie(wk, pts[0], pts[1], pts[6], pts[6], pb->intin[0], pb->intin[1], 0);
                    break;
                case VDI_GDP_PIESLICE:
                    if (np >= 4u && ni >= 2u && pb->intin)
                        vdi_raster_arc_or_pie(wk, pts[0], pts[1], pts[6], pts[6], pb->intin[0], pb->intin[1], 1);
                    break;
                case VDI_GDP_CIRCLE:
                    if (np >= 3u) vdi_raster_ellipse(wk, pts[0], pts[1], pts[4], pts[4]);
                    break;
                case VDI_GDP_ELLIPSE:
                    vdi_raster_ellipse(wk, pts[0], pts[1], pts[2], pts[3]);
                    break;
                case VDI_GDP_ELLARC:
                    if (ni >= 2u && pb->intin)
                        vdi_raster_arc_or_pie(wk, pts[0], pts[1], pts[2], pts[3], pb->intin[0], pb->intin[1], 0);
                    break;
                case VDI_GDP_ELLPIE:
                    if (ni >= 2u && pb->intin)
                        vdi_raster_arc_or_pie(wk, pts[0], pts[1], pts[2], pts[3], pb->intin[0], pb->intin[1], 1);
                    break;
                case VDI_GDP_RBOX:
                    vdi_raster_rbox(wk, pts[0], pts[1], pts[2], pts[3], 0);
                    break;
                case VDI_GDP_RFBOX:
                    vdi_raster_rbox(wk, pts[0], pts[1], pts[2], pts[3], 1);
                    break;
                case VDI_GDP_JUSTIFIED:
                    if (ni >= 2u && pb->intin) {
                        uint8_t tbuf[256];
                        uint16_t k, tlen = (uint16_t)(ni - 2u);
                        if (tlen > 256u) tlen = 256u;
                        for (k = 0u; k < tlen; ++k) tbuf[k] = (uint8_t)(pb->intin[2u + k] & 0xFF);
                        vdi_raster_justified(wk, pts[0], pts[1], tbuf, tlen, pts[2], pb->intin[0], pb->intin[1]);
                    }
                    break;
                default:
                    break;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VR_RECFL: {
            int32_t x0, y0, x1, y1;
            if (!pb->ptsin || n_ptsin < 2) return GEM_VDI_OK;
            vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x0, &y0);
            vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &x1, &y1);
            if (wk->ops == &k_drv_metafile_gem) {
                int32_t pts[4] = { x0, y0, x1, y1 };
                meta_sync_fill_attrs(wk);
                meta_write_record(wk, VDI_OP_VR_RECFL, 0, pts, 2u, NULL, 0u);
            } else if (wk->ops && wk->ops->gdp) {
                int16_t saved = wk->fill_perimeter;
                int32_t pts[4] = { x0, y0, x1, y1 };
                wk->fill_perimeter = 0;
                wk->ops->gdp(wk, VDI_GDP_BAR, pts, 2u, NULL, 0u);
                wk->fill_perimeter = saved;
            } else {
                vdi_raster_rect(wk, x0, y0, x1, y1, 0);
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_CONTOURFILL: {
            int32_t x, y;
            int16_t idx = (pb->intin && n_intin >= 1) ? pb->intin[0] : -1;
            if (!pb->ptsin || n_ptsin < 1) return GEM_VDI_OK;
            vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x, &y);
            if (wk->ops == &k_drv_metafile_gem) {
                int32_t pt[2] = { x, y };
                meta_sync_fill_attrs(wk);
                meta_write_record(wk, VDI_OP_CONTOURFILL, 0, pt, 1u, &idx, 1u);
            } else {
                vdi_raster_contourfill(wk, x, y, idx);
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VST_HEIGHT: {
            const gem_vdi_font_t *f;
            if (pb->ptsin && n_ptsin >= 1) {
                int32_t h = vdi_abs32(pb->ptsin[1]);
                wk->text_height = (int16_t)(h > 0 ? h : 8);
            }
            f = vdi_active_font(wk);
            if (pb->ptsout && f) {
                pb->ptsout[0] = (int16_t)f->max_char_w;
                pb->ptsout[1] = (int16_t)f->top;
                pb->ptsout[2] = (int16_t)f->max_cell_w;
                pb->ptsout[3] = (int16_t)f->form_height;
                pb->contrl[2] = 2;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VST_POINT: {
            const gem_vdi_font_t *f;
            if (pb->intin && n_intin >= 1) {
                wk->text_point = pb->intin[0] > 0 ? pb->intin[0] : 8;
                wk->text_height = wk->text_point;
            }
            f = vdi_active_font(wk);
            if (pb->intout && f) { pb->intout[0] = (int16_t)f->point_size; pb->contrl[4] = 1; }
            if (pb->ptsout && f) {
                pb->ptsout[0] = (int16_t)f->max_char_w;
                pb->ptsout[1] = (int16_t)f->top;
                pb->ptsout[2] = (int16_t)f->max_cell_w;
                pb->ptsout[3] = (int16_t)f->form_height;
                pb->contrl[2] = 2;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VST_ROTATION:
            if (pb->intin && n_intin >= 1) {
                int32_t a = vdi_norm_angle(pb->intin[0]);
                wk->text_rotation = (int16_t)(((a + 450) / 900) * 900 % 3600);
            }
            if (pb->intout) { pb->intout[0] = wk->text_rotation; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VS_COLOR:
            if (pb->intin && n_intin >= 4) {
                uint16_t ci = vdi_clamp_color(wk, pb->intin[0]);
                uint16_t r = (uint16_t)(pb->intin[1] < 0 ? 0 : (pb->intin[1] > 1000 ? 1000 : pb->intin[1]));
                uint16_t g = (uint16_t)(pb->intin[2] < 0 ? 0 : (pb->intin[2] > 1000 ? 1000 : pb->intin[2]));
                uint16_t b = (uint16_t)(pb->intin[3] < 0 ? 0 : (pb->intin[3] > 1000 ? 1000 : pb->intin[3]));
                wk->rgb1000[ci][0] = r;
                wk->rgb1000[ci][1] = g;
                wk->rgb1000[ci][2] = b;
                wk->palette_argb[ci] = vdi_rgb1000_to_argb(r, g, b);
                if (wk->ops && wk->ops->set_color) wk->ops->set_color(wk, ci, r, g, b);
            }
            return GEM_VDI_OK;

        case VDI_OP_VQ_COLOR:
            if (pb->intin && n_intin >= 2 && pb->intout) {
                int16_t idx = pb->intin[0];
                if (idx < 0 || (uint16_t)idx >= GEM_VDI_MAX_COLORS) {
                    pb->intout[0] = -1;
                    pb->contrl[4] = 1;
                } else {
                    pb->intout[0] = idx;
                    pb->intout[1] = (int16_t)wk->rgb1000[idx][0];
                    pb->intout[2] = (int16_t)wk->rgb1000[idx][1];
                    pb->intout[3] = (int16_t)wk->rgb1000[idx][2];
                    pb->contrl[4] = 4;
                }
            }
            return GEM_VDI_OK;

        case VDI_OP_VSL_TYPE:
            if (pb->intin && n_intin >= 1) {
                int16_t st = pb->intin[0];
                wk->line_type = (st >= 1 && st <= 7) ? st : 1;
            }
            if (pb->intout) { pb->intout[0] = wk->line_type; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSL_UDSTY:
            if (pb->intin && n_intin >= 1) wk->line_udsty = (uint16_t)pb->intin[0];
            return GEM_VDI_OK;

        case VDI_OP_VSL_WIDTH:
            if (pb->ptsin && n_ptsin >= 1) {
                int16_t w = pb->ptsin[0];
                if (w < 1) w = 1;
                if (w > 31) w = 31;
                if ((w & 1) == 0) w--; /* GEM convention: odd line widths */
                wk->line_width = w;
            }
            if (pb->ptsout) { pb->ptsout[0] = wk->line_width; pb->ptsout[1] = 0; pb->contrl[2] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSL_COLOR:
            if (pb->intin && n_intin >= 1) wk->line_color = (int16_t)vdi_clamp_color(wk, pb->intin[0]);
            if (pb->intout) { pb->intout[0] = wk->line_color; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSL_ENDS:
            if (pb->intin && n_intin >= 2) {
                wk->line_beg_end = (pb->intin[0] >= 0 && pb->intin[0] <= 2) ? pb->intin[0] : 0;
                wk->line_end_end = (pb->intin[1] >= 0 && pb->intin[1] <= 2) ? pb->intin[1] : 0;
            }
            if (pb->intout) {
                pb->intout[0] = wk->line_beg_end;
                pb->intout[1] = wk->line_end_end;
                pb->contrl[4] = 2;
            }
            return GEM_VDI_OK;

        case VDI_OP_VSM_TYPE:
            if (pb->intin && n_intin >= 1) {
                int16_t t = pb->intin[0];
                wk->marker_type = (t >= 1 && t <= 6) ? t : 3;
            }
            if (pb->intout) { pb->intout[0] = wk->marker_type; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSM_HEIGHT:
            if (pb->ptsin && n_ptsin >= 1) {
                int16_t h = pb->ptsin[1];
                if (h < 2) h = 2;
                if (h > 64) h = 64;
                wk->marker_height = h;
            }
            if (pb->ptsout) { pb->ptsout[0] = 0; pb->ptsout[1] = wk->marker_height; pb->contrl[2] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSM_COLOR:
            if (pb->intin && n_intin >= 1) wk->marker_color = (int16_t)vdi_clamp_color(wk, pb->intin[0]);
            if (pb->intout) { pb->intout[0] = wk->marker_color; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VST_FONT:
            if (pb->intin && n_intin >= 1) wk->text_font = pb->intin[0] > 0 ? pb->intin[0] : 1;
            if (pb->intout) {
                const gem_vdi_font_t *f = vdi_active_font(wk);
                pb->intout[0] = f ? (int16_t)f->font_id : 1;
                pb->contrl[4] = 1;
            }
            return GEM_VDI_OK;

        case VDI_OP_VST_COLOR:
            if (pb->intin && n_intin >= 1) wk->text_color = (int16_t)vdi_clamp_color(wk, pb->intin[0]);
            if (pb->intout) { pb->intout[0] = wk->text_color; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VST_EFFECTS:
            if (pb->intin && n_intin >= 1) wk->text_effects = (uint16_t)(pb->intin[0] & 0x001F);
            if (pb->intout) { pb->intout[0] = (int16_t)wk->text_effects; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VST_ALIGNMENT:
            if (pb->intin && n_intin >= 2) {
                wk->text_halign = (pb->intin[0] >= 0 && pb->intin[0] <= 2) ? pb->intin[0] : 0;
                wk->text_valign = (pb->intin[1] >= 0 && pb->intin[1] <= 5) ? pb->intin[1] : 0;
            }
            if (pb->intout) {
                pb->intout[0] = wk->text_halign;
                pb->intout[1] = wk->text_valign;
                pb->contrl[4] = 2;
            }
            return GEM_VDI_OK;

        case VDI_OP_VSF_INTERIOR:
            if (pb->intin && n_intin >= 1) {
                int16_t s = pb->intin[0];
                wk->fill_interior = (s >= 0 && s <= 4) ? s : VDI_FIS_HOLLOW;
            }
            if (pb->intout) { pb->intout[0] = wk->fill_interior; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSF_STYLE:
            if (pb->intin && n_intin >= 1) {
                int16_t s = pb->intin[0];
                if (s < 1) s = 1;
                if (wk->fill_interior == VDI_FIS_HATCH && s > 12) s = 12;
                if (s > 24) s = 24;
                wk->fill_style = s;
            }
            if (pb->intout) { pb->intout[0] = wk->fill_style; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSF_COLOR:
            if (pb->intin && n_intin >= 1) wk->fill_color = (int16_t)vdi_clamp_color(wk, pb->intin[0]);
            if (pb->intout) { pb->intout[0] = wk->fill_color; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSF_PERIMETER:
            if (pb->intin && n_intin >= 1) {
                int16_t v = pb->intin[0];
                wk->fill_perimeter = (v == 2) ? 2 : (v ? 1 : 0);
                if (v == 2 && n_intin >= 2 && pb->intin[1] >= 1 && pb->intin[1] <= 7) {
                    wk->line_type = pb->intin[1];
                }
            }
            if (pb->intout) { pb->intout[0] = wk->fill_perimeter; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VSF_UDPAT:
            if (pb->intin && n_intin >= 16) {
                int i;
                for (i = 0; i < 16; ++i) wk->fill_udpat[i] = (uint16_t)pb->intin[i];
            }
            return GEM_VDI_OK;

        case VDI_OP_VSWR_MODE: {
            int16_t prev = wk->wr_mode;
            if (pb->intin && n_intin >= 1 && pb->intin[0] >= 1 && pb->intin[0] <= 4) {
                wk->wr_mode = pb->intin[0];
            }
            if (pb->intout) { pb->intout[0] = prev; pb->contrl[4] = 1; }
            return GEM_VDI_OK;
        }

        case VDI_OP_VSIN_MODE:
            if (pb->intin && n_intin >= 2 && pb->intin[0] >= 1 && pb->intin[0] <= 4) {
                wk->input_modes[pb->intin[0] - 1] = (pb->intin[1] == 2) ? 2 : 1;
                if (pb->intout) { pb->intout[0] = wk->input_modes[pb->intin[0] - 1]; pb->contrl[4] = 1; }
            }
            return GEM_VDI_OK;

        case VDI_OP_VQIN_MODE:
            if (pb->intin && n_intin >= 1 && pb->intin[0] >= 1 && pb->intin[0] <= 4 && pb->intout) {
                pb->intout[0] = wk->input_modes[pb->intin[0] - 1];
                pb->contrl[4] = 1;
            }
            return GEM_VDI_OK;

        case VDI_OP_VS_CLIP:
            if (pb->intin && n_intin >= 1) {
                wk->clip_on = pb->intin[0] ? 1u : 0u;
                if (wk->clip_on && pb->ptsin && n_ptsin >= 2) {
                    vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &wk->clip_user.x0, &wk->clip_user.y0);
                    vdi_coord_to_rc(wk, pb->ptsin[2], pb->ptsin[3], &wk->clip_user.x1, &wk->clip_user.y1);
                }
                vdi_recompute_clip_eff(wk);
                if (wk->ops && wk->ops->set_clip) wk->ops->set_clip(wk);
            }
            return GEM_VDI_OK;

        case VDI_OP_VQ_EXTND: {
            int16_t owflag = (pb->intin && n_intin >= 1) ? pb->intin[0] : 0;
            int16_t work_out[57];
            int i;
            vdi_fill_work_out(wk, owflag, work_out);
            if (pb->intout) {
                for (i = 0; i < 45; ++i) pb->intout[i] = work_out[i];
                pb->contrl[4] = 45;
            }
            if (pb->ptsout) {
                for (i = 0; i < 12; ++i) pb->ptsout[i] = work_out[45 + i];
                pb->contrl[2] = 6;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VQL_ATTRIBUTES:
            if (pb->intout) {
                pb->intout[0] = wk->line_type;
                pb->intout[1] = wk->line_color;
                pb->intout[2] = wk->wr_mode;
                pb->intout[3] = wk->line_beg_end;
                pb->intout[4] = wk->line_end_end;
                pb->contrl[4] = 5;
            }
            if (pb->ptsout) { pb->ptsout[0] = wk->line_width; pb->ptsout[1] = 0; pb->contrl[2] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VQM_ATTRIBUTES:
            if (pb->intout) {
                pb->intout[0] = wk->marker_type;
                pb->intout[1] = wk->marker_color;
                pb->intout[2] = wk->wr_mode;
                pb->contrl[4] = 3;
            }
            if (pb->ptsout) { pb->ptsout[0] = 0; pb->ptsout[1] = wk->marker_height; pb->contrl[2] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VQF_ATTRIBUTES:
            if (pb->intout) {
                pb->intout[0] = wk->fill_interior;
                pb->intout[1] = wk->fill_color;
                pb->intout[2] = wk->fill_style;
                pb->intout[3] = wk->wr_mode;
                pb->intout[4] = wk->fill_perimeter;
                pb->contrl[4] = 5;
            }
            return GEM_VDI_OK;

        case VDI_OP_VQT_ATTRIBUTES: {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            if (pb->intout) {
                pb->intout[0] = f ? (int16_t)f->font_id : 1;
                pb->intout[1] = wk->text_color;
                pb->intout[2] = wk->text_rotation;
                pb->intout[3] = wk->text_halign;
                pb->intout[4] = wk->text_valign;
                pb->intout[5] = wk->wr_mode;
                pb->contrl[4] = 6;
            }
            if (pb->ptsout && f) {
                pb->ptsout[0] = (int16_t)f->max_char_w;
                pb->ptsout[1] = (int16_t)f->top;
                pb->ptsout[2] = (int16_t)f->max_cell_w;
                pb->ptsout[3] = (int16_t)f->form_height;
                pb->contrl[2] = 2;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VQT_EXTENT: {
            uint8_t buf[256];
            uint16_t i, n = (n_intin > 0) ? (uint16_t)n_intin : 0u;
            int32_t tw = 0, th = 0;
            if (n > 256u) n = 256u;
            for (i = 0u; i < n; ++i) buf[i] = pb->intin ? (uint8_t)(pb->intin[i] & 0xFF) : 32u;
            vdi_measure_text(wk, buf, n, &tw, &th);
            if (pb->ptsout) {
                pb->ptsout[0] = 0;                 pb->ptsout[1] = 0;
                pb->ptsout[2] = vdi_clamp_i16(tw); pb->ptsout[3] = 0;
                pb->ptsout[4] = vdi_clamp_i16(tw); pb->ptsout[5] = vdi_clamp_i16(th);
                pb->ptsout[6] = 0;                 pb->ptsout[7] = vdi_clamp_i16(th);
                pb->contrl[2] = 4;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VQT_WIDTH: {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            uint8_t ch = (pb->intin && n_intin >= 1) ? (uint8_t)(pb->intin[0] & 0xFF) : 32u;
            if (!f) return GEM_VDI_ERR_INVAL;
            if (ch < f->first_ade || ch > f->last_ade) {
                if (pb->intout) { pb->intout[0] = -1; pb->contrl[4] = 1; }
            } else {
                uint16_t w = vdi_font_glyph_span(f, ch, NULL, NULL);
                if (pb->intout) { pb->intout[0] = (int16_t)ch; pb->contrl[4] = 1; }
                if (pb->ptsout) {
                    pb->ptsout[0] = (int16_t)w; pb->ptsout[1] = 0;
                    pb->ptsout[2] = 0;          pb->ptsout[3] = 0;
                    pb->ptsout[4] = 0;          pb->ptsout[5] = 0;
                    pb->contrl[2] = 3;
                }
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VQT_NAME: {
            int16_t idx = (pb->intin && n_intin >= 1) ? pb->intin[0] : 1;
            if (idx >= 1 && (uint16_t)idx <= ctx->font_count && pb->intout) {
                const gem_vdi_font_t *f = &ctx->fonts[idx - 1];
                int i;
                pb->intout[0] = (int16_t)f->font_id;
                for (i = 0; i < 32; ++i) pb->intout[1 + i] = (int16_t)(uint8_t)f->face_name[i];
                pb->contrl[4] = 33;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VQT_FONTINFO: {
            const gem_vdi_font_t *f = vdi_active_font(wk);
            if (f && pb->intout && pb->ptsout) {
                pb->intout[0] = (int16_t)f->first_ade;
                pb->intout[1] = (int16_t)f->last_ade;
                pb->contrl[4] = 2;
                pb->ptsout[0] = (int16_t)f->max_cell_w; pb->ptsout[1] = (int16_t)f->bottom;
                pb->ptsout[2] = (int16_t)f->thicken;    pb->ptsout[3] = (int16_t)f->descent;
                pb->ptsout[4] = (int16_t)f->left_off;   pb->ptsout[5] = (int16_t)f->half;
                pb->ptsout[6] = (int16_t)f->right_off;  pb->ptsout[7] = (int16_t)f->ascent;
                pb->ptsout[8] = 0;                      pb->ptsout[9] = (int16_t)f->top;
                pb->contrl[2] = 5;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_V_GET_PIXEL: {
            int32_t x, y;
            uint32_t pel = 0u;
            uint16_t idx = 0u;
            if (!pb->ptsin || n_ptsin < 1 || !wk->ops || !wk->ops->get_pixel) return GEM_VDI_OK;
            vdi_coord_to_rc(wk, pb->ptsin[0], pb->ptsin[1], &x, &y);
            if (wk->ops->get_pixel(wk, x, y, &pel, &idx) == GEM_VDI_OK && pb->intout) {
                pb->intout[0] = (int16_t)(pel & 0x7FFFu);
                pb->intout[1] = (int16_t)idx;
                pb->contrl[4] = 2;
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VRO_CPYFM: {
            const gem_vdi_mfdb_t *src = (const gem_vdi_mfdb_t *)pb->ptr1;
            gem_vdi_mfdb_t *dst = (gem_vdi_mfdb_t *)pb->ptr2;
            int16_t lop = (pb->intin && n_intin >= 1) ? pb->intin[0] : VDI_S_ONLY;
            int32_t sx0, sy0, sx1, sy1, dx0, dy0, dx1, dy1, w, h, rx, ry;
            uint32_t mask;
            int rev_x, rev_y;
            if (!pb->ptsin || n_ptsin < 4) return GEM_VDI_ERR_INVAL;
            if (!src || !src->fd_addr) src = &wk->surface;
            if (!dst || !dst->fd_addr) dst = &wk->surface;
            if (!src->fd_addr || !dst->fd_addr) return GEM_VDI_ERR_INVAL;
            sx0 = pb->ptsin[0]; sy0 = pb->ptsin[1]; sx1 = pb->ptsin[2]; sy1 = pb->ptsin[3];
            dx0 = pb->ptsin[4]; dy0 = pb->ptsin[5]; dx1 = pb->ptsin[6]; dy1 = pb->ptsin[7];
            if (sx0 > sx1) { int32_t t = sx0; sx0 = sx1; sx1 = t; }
            if (sy0 > sy1) { int32_t t = sy0; sy0 = sy1; sy1 = t; }
            if (dx0 > dx1) { int32_t t = dx0; dx0 = dx1; dx1 = t; }
            if (dy0 > dy1) { int32_t t = dy0; dy0 = dy1; dy1 = t; }
            w = (sx1 - sx0 + 1 < dx1 - dx0 + 1) ? (sx1 - sx0 + 1) : (dx1 - dx0 + 1);
            h = (sy1 - sy0 + 1 < dy1 - dy0 + 1) ? (sy1 - sy0 + 1) : (dy1 - dy0 + 1);
            mask = (dst->fd_nplanes == 32u) ? 0xFFFFFFFFu : ((dst->fd_nplanes == 8u) ? 0xFFu : 1u);
            rev_y = (src->fd_addr == dst->fd_addr && dy0 > sy0);
            rev_x = (src->fd_addr == dst->fd_addr && dy0 == sy0 && dx0 > sx0);
            for (ry = 0; ry < h; ++ry) {
                int32_t iy = rev_y ? (h - 1 - ry) : ry;
                int32_t ty = dy0 + iy;
                if (dst == &wk->surface && (ty < wk->clip_eff.y0 || ty > wk->clip_eff.y1)) continue;
                for (rx = 0; rx < w; ++rx) {
                    int32_t ix = rev_x ? (w - 1 - rx) : rx;
                    int32_t tx = dx0 + ix;
                    uint32_t sp, dp, outp;
                    if (dst == &wk->surface && (tx < wk->clip_eff.x0 || tx > wk->clip_eff.x1)) continue;
                    sp = mfdb_read_px(src, sx0 + ix, sy0 + iy);
                    dp = mfdb_read_px(dst, tx, ty);
                    outp = vdi_raster_logic(lop, sp, dp, mask);
                    if (dst->fd_nplanes == 32u) outp |= 0xFF000000u;
                    mfdb_write_px(dst, tx, ty, outp);
                    wk->pixels_drawn++;
                }
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VRT_CPYFM: {
            const gem_vdi_mfdb_t *src = (const gem_vdi_mfdb_t *)pb->ptr1;
            gem_vdi_mfdb_t *dst = (gem_vdi_mfdb_t *)pb->ptr2;
            int16_t mode = (pb->intin && n_intin >= 1) ? pb->intin[0] : VDI_MD_REPLACE;
            uint16_t fg_i = (pb->intin && n_intin >= 2) ? vdi_clamp_color(wk, pb->intin[1]) : 1u;
            uint16_t bg_i = (pb->intin && n_intin >= 3) ? vdi_clamp_color(wk, pb->intin[2]) : 0u;
            int32_t sx0, sy0, sx1, sy1, dx0, dy0, dx1, dy1, w, h, rx, ry;
            int16_t saved_wr = wk->wr_mode;
            if (!pb->ptsin || n_ptsin < 4) return GEM_VDI_ERR_INVAL;
            if (!src || !src->fd_addr) src = &wk->surface;
            if (!dst || !dst->fd_addr) dst = &wk->surface;
            if (!src->fd_addr || !dst->fd_addr) return GEM_VDI_ERR_INVAL;
            sx0 = pb->ptsin[0]; sy0 = pb->ptsin[1]; sx1 = pb->ptsin[2]; sy1 = pb->ptsin[3];
            dx0 = pb->ptsin[4]; dy0 = pb->ptsin[5]; dx1 = pb->ptsin[6]; dy1 = pb->ptsin[7];
            if (sx0 > sx1) { int32_t t = sx0; sx0 = sx1; sx1 = t; }
            if (sy0 > sy1) { int32_t t = sy0; sy0 = sy1; sy1 = t; }
            if (dx0 > dx1) { int32_t t = dx0; dx0 = dx1; dx1 = t; }
            if (dy0 > dy1) { int32_t t = dy0; dy0 = dy1; dy1 = t; }
            w = (sx1 - sx0 + 1 < dx1 - dx0 + 1) ? (sx1 - sx0 + 1) : (dx1 - dx0 + 1);
            h = (sy1 - sy0 + 1 < dy1 - dy0 + 1) ? (sy1 - sy0 + 1) : (dy1 - dy0 + 1);
            wk->wr_mode = (mode >= 1 && mode <= 4) ? mode : VDI_MD_REPLACE;
            for (ry = 0; ry < h; ++ry) {
                int32_t ty = dy0 + ry;
                if (dst == &wk->surface && (ty < wk->clip_eff.y0 || ty > wk->clip_eff.y1)) continue;
                for (rx = 0; rx < w; ++rx) {
                    int32_t tx = dx0 + rx;
                    uint32_t bit = mfdb_read_px(src, sx0 + rx, sy0 + ry) & 1u;
                    if (dst == &wk->surface && (tx < wk->clip_eff.x0 || tx > wk->clip_eff.x1)) continue;
                    if (dst->fd_nplanes == 32u) {
                        uint32_t fg = wk->palette_argb[fg_i];
                        uint32_t bg = wk->palette_argb[bg_i];
                        uint32_t dp = mfdb_read_px(dst, tx, ty);
                        uint32_t xm = ((fg & 0x00FFFFFFu) == 0u) ? 0x00FFFFFFu : (fg & 0x00FFFFFFu);
                        if (wk->wr_mode == VDI_MD_REPLACE) mfdb_write_px(dst, tx, ty, bit ? fg : bg);
                        else if (wk->wr_mode == VDI_MD_TRANS && bit) mfdb_write_px(dst, tx, ty, fg);
                        else if (wk->wr_mode == VDI_MD_XOR && bit) mfdb_write_px(dst, tx, ty, 0xFF000000u | ((dp ^ xm) & 0x00FFFFFFu));
                        else if (wk->wr_mode == VDI_MD_ERASE && !bit) mfdb_write_px(dst, tx, ty, fg);
                    } else {
                        if (wk->wr_mode == VDI_MD_REPLACE) mfdb_write_px(dst, tx, ty, bit ? fg_i : bg_i);
                        else if (wk->wr_mode == VDI_MD_TRANS && bit) mfdb_write_px(dst, tx, ty, fg_i);
                        else if (wk->wr_mode == VDI_MD_XOR && bit) mfdb_write_px(dst, tx, ty, mfdb_read_px(dst, tx, ty) ^ 1u);
                        else if (wk->wr_mode == VDI_MD_ERASE && !bit) mfdb_write_px(dst, tx, ty, fg_i);
                    }
                    wk->pixels_drawn++;
                }
            }
            wk->wr_mode = saved_wr;
            return GEM_VDI_OK;
        }

        case VDI_OP_VR_TRNFM: {
            const gem_vdi_mfdb_t *src = (const gem_vdi_mfdb_t *)pb->ptr1;
            gem_vdi_mfdb_t *dst = (gem_vdi_mfdb_t *)pb->ptr2;
            uint32_t wd, plane_words, y, x, p;
            if (!src || !dst || !src->fd_addr || !dst->fd_addr) return GEM_VDI_ERR_INVAL;
            wd = src->fd_wdwidth ? (uint32_t)src->fd_wdwidth : (((uint32_t)src->fd_w + 15u) >> 4);
            plane_words = wd * (uint32_t)src->fd_h;
            if (src->fd_stand == 1u && dst->fd_stand == 0u && dst->fd_nplanes == 8u) {
                /* Planar standard format -> 8-bit chunky pixels */
                const uint16_t *sp = (const uint16_t *)src->fd_addr;
                uint8_t *dp = (uint8_t *)dst->fd_addr;
                for (y = 0u; y < (uint32_t)src->fd_h; ++y) {
                    for (x = 0u; x < (uint32_t)src->fd_w; ++x) {
                        uint8_t val = 0u;
                        for (p = 0u; p < (uint32_t)src->fd_nplanes && p < 8u; ++p) {
                            uint16_t word = sp[p * plane_words + y * wd + (x >> 4)];
                            if ((word >> (15u - (x & 15u))) & 1u) val |= (uint8_t)(1u << p);
                        }
                        dp[y * (uint32_t)dst->fd_w + x] = val;
                    }
                }
            } else if (src->fd_stand == 0u && dst->fd_stand == 1u && src->fd_nplanes == 8u) {
                /* 8-bit chunky pixels -> Planar standard format */
                const uint8_t *sp = (const uint8_t *)src->fd_addr;
                uint16_t *dp = (uint16_t *)dst->fd_addr;
                uint32_t np = dst->fd_nplanes > 0u ? (uint32_t)dst->fd_nplanes : 4u;
                vdi_memzero(dp, (size_t)plane_words * (size_t)np * 2u);
                for (y = 0u; y < (uint32_t)src->fd_h; ++y) {
                    for (x = 0u; x < (uint32_t)src->fd_w; ++x) {
                        uint8_t val = sp[y * (uint32_t)src->fd_w + x];
                        for (p = 0u; p < np && p < 8u; ++p) {
                            if ((val >> p) & 1u) {
                                dp[p * plane_words + y * wd + (x >> 4)] |= (uint16_t)(1u << (15u - (x & 15u)));
                            }
                        }
                    }
                }
            } else {
                /* 1-plane direct copy */
                vdi_memcpy(dst->fd_addr, src->fd_addr, (size_t)plane_words * 2u);
            }
            return GEM_VDI_OK;
        }

        case VDI_OP_VSC_FORM:
            if (pb->intin && n_intin >= 37) {
                int i;
                for (i = 0; i < 37; ++i) wk->cursor_form[i] = pb->intin[i];
            }
            return GEM_VDI_OK;

        case VDI_OP_V_SHOW_C:
            if (pb->intin && n_intin >= 1 && pb->intin[0] != 0) wk->cursor_hide_depth = 0u;
            else if (wk->cursor_hide_depth > 0u) wk->cursor_hide_depth--;
            return GEM_VDI_OK;

        case VDI_OP_V_HIDE_C:
            wk->cursor_hide_depth++;
            return GEM_VDI_OK;

        case VDI_OP_VQ_MOUSE:
            if (pb->intout) { pb->intout[0] = wk->mouse_buttons; pb->contrl[4] = 1; }
            if (pb->ptsout) { pb->ptsout[0] = wk->mouse_x; pb->ptsout[1] = wk->mouse_y; pb->contrl[2] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VQ_KEY_S:
            if (pb->intout) { pb->intout[0] = wk->key_shift; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_LOCATOR:
        case VDI_OP_VALUATOR:
        case VDI_OP_CHOICE:
        case VDI_OP_STRING:
            return vdi_handle_input_op(wk, op, pb, n_intin);

        case VDI_OP_VQT_JUSTIFIED:
            return vdi_handle_vqt_justified(wk, pb, n_ptsin, n_intin);

        case VDI_OP_VEX_TIMV:
        case VDI_OP_VEX_BUTV:
        case VDI_OP_VEX_MOTV:
        case VDI_OP_VEX_CURV:
            return vdi_handle_vex_op(ctx, wk, op, pb);

        case VDI_OP_VS_GRAYOVERRIDE:
            if (pb->intin && n_intin >= 1) {
                int16_t g = pb->intin[0];
                if (g < 0) wk->gray_override = -1;
                else       wk->gray_override = (g > 1000) ? 1000 : g;
            }
            if (pb->intout) { pb->intout[0] = wk->gray_override; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_V_PAT_ROTATE:
            if (pb->intin && n_intin >= 1) {
                int32_t a = pb->intin[0] % 360;
                if (a < 0) a += 360;
                wk->pat_rotate = (int16_t)(((a + 45) / 90) * 90 % 360);
            }
            if (pb->intout) { pb->intout[0] = wk->pat_rotate; pb->contrl[4] = 1; }
            return GEM_VDI_OK;

        case VDI_OP_VST_LOAD_FONTS:
            if (pb->intout) {
                pb->intout[0] = (int16_t)ctx->font_count;
                if (n_intin >= 3) {
                    /* vst_ex_load_fonts budget inquiry */
                    pb->intout[1] = (int16_t)(GEM_VDI_MAX_FONTS - ctx->font_count);
                    pb->contrl[4] = 2;
                } else {
                    pb->contrl[4] = 1;
                }
            }
            return GEM_VDI_OK;

        case VDI_OP_VST_UNLOAD_FONTS:
            return GEM_VDI_OK;

        case VDI_OP_VQT_F_EXTENT:
        case VDI_OP_V_FTEXT:
        case VDI_OP_V_KILLOUTLINE:
        case VDI_OP_V_GETOUTLINE:
        case VDI_OP_VST_ERROR:
        case VDI_OP_VST_ARBPT:
        case VDI_OP_VQT_ADVANCE:
        case VDI_OP_VQT_DEVINFO:
        case VDI_OP_V_SAVECACHE:
        case VDI_OP_V_LOADCACHE:
        case VDI_OP_V_FLUSHCACHE:
        case VDI_OP_VST_SETSIZE:
        case VDI_OP_VST_SKEW:
        case VDI_OP_VQT_CACHESIZE:
            return vdi_handle_fsm_op(ctx, wk, op, sub_id, pb, n_ptsin, n_intin);

        default:
            return GEM_VDI_ERR_UNSUPPORTED;
    }
}

/* =========================================================================
 * Binary 0xFFFF .GEM Metafile Player (Replays into ANY Open Workstation)
 * ========================================================================= */

int32_t gem_vdi_replay_metafile(gem_vdi_ctx_t *ctx, int16_t handle,
                                const uint8_t *meta_bytes, size_t meta_len,
                                uint32_t *out_records_replayed) {
    gem_vdi_wk_t *wk = vdi_get_wk(ctx, handle);
    uint16_t magic, hdr_words;
    int is_be = 0;
    size_t pos;
    uint32_t recs = 0u;
    int16_t contrl[12];
    int16_t ptsin[GEM_VDI_MAX_POLY_VERTS * 2];
    int16_t intin[256];
    int16_t intout[64];
    int16_t ptsout[32];
    gem_vdi_pb_t pb;
    if (!wk || !meta_bytes || meta_len < 6u) return GEM_VDI_ERR_INVAL;

    magic = vdi_get_le16(meta_bytes);
    if (magic != 0xFFFFu) return GEM_VDI_ERR_INVAL;
    hdr_words = vdi_get_le16(meta_bytes + 2u);
    if (hdr_words < 2u || hdr_words > 256u) {
        hdr_words = vdi_get_be16(meta_bytes + 2u);
        if (hdr_words < 2u || hdr_words > 256u) return GEM_VDI_ERR_INVAL;
        is_be = 1;
    }
    pos = (size_t)hdr_words * 2u;
    if (pos > meta_len) return GEM_VDI_ERR_BOUNDS;

    pb.contrl = contrl;
    pb.intin  = intin;
    pb.ptsin  = ptsin;
    pb.intout = intout;
    pb.ptsout = ptsout;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;

    while (pos + 2u <= meta_len) {
        uint16_t op_u = is_be ? vdi_get_be16(meta_bytes + pos) : vdi_get_le16(meta_bytes + pos);
        int16_t op = (int16_t)op_u;
        uint16_t n_pts, n_int, sub_id, i;
        if (op_u == 0xFFFFu) break; /* EOF sentinel */
        if (pos + 8u > meta_len) return GEM_VDI_ERR_BOUNDS;
        n_pts  = is_be ? vdi_get_be16(meta_bytes + pos + 2u) : vdi_get_le16(meta_bytes + pos + 2u);
        n_int  = is_be ? vdi_get_be16(meta_bytes + pos + 4u) : vdi_get_le16(meta_bytes + pos + 4u);
        sub_id = is_be ? vdi_get_be16(meta_bytes + pos + 6u) : vdi_get_le16(meta_bytes + pos + 6u);
        pos += 8u;
        if (pos + ((size_t)n_pts * 2u + (size_t)n_int) * 2u > meta_len) return GEM_VDI_ERR_BOUNDS;

        for (i = 0u; i < n_pts; ++i) {
            int16_t x = (int16_t)(is_be ? vdi_get_be16(meta_bytes + pos) : vdi_get_le16(meta_bytes + pos));
            int16_t y = (int16_t)(is_be ? vdi_get_be16(meta_bytes + pos + 2u) : vdi_get_le16(meta_bytes + pos + 2u));
            pos += 4u;
            if (i < GEM_VDI_MAX_POLY_VERTS) {
                ptsin[i * 2u]     = x;
                ptsin[i * 2u + 1u] = y;
            }
        }
        for (i = 0u; i < n_int; ++i) {
            int16_t v = (int16_t)(is_be ? vdi_get_be16(meta_bytes + pos) : vdi_get_le16(meta_bytes + pos));
            pos += 2u;
            if (i < 256u) intin[i] = v;
        }
        if (n_pts > GEM_VDI_MAX_POLY_VERTS) n_pts = GEM_VDI_MAX_POLY_VERTS;
        if (n_int > 256u) n_int = 256u;

        vdi_memzero(contrl, sizeof(contrl));
        contrl[0] = op;
        contrl[1] = (int16_t)n_pts;
        contrl[3] = (int16_t)n_int;
        contrl[5] = (int16_t)sub_id;
        contrl[6] = handle;
        if (op == VDI_OP_CELLARRAY && sub_id > 0u) {
            contrl[7] = (int16_t)((sub_id >> 8) & 0xFFu);
            contrl[8] = contrl[7];
            contrl[9] = (int16_t)(sub_id & 0xFFu);
        }
        (void)gem_vdi_dispatch(ctx, &pb);
        recs++;
    }
    if (out_records_replayed) *out_records_replayed = recs;
    return GEM_VDI_OK;
}

/* =========================================================================
 * Direct C Bindings (Thin Wrappers over Canonical gem_vdi_dispatch)
 * ========================================================================= */

static VDI_COLD int16_t vdi_str_to_i16(const char *str, int16_t *dst, uint16_t cap) {
    size_t n = vdi_strlen(str), i;
    if (n > (size_t)cap) n = (size_t)cap;
    for (i = 0u; i < n; ++i) dst[i] = (int16_t)(uint8_t)str[i];
    return (int16_t)n;
}

static VDI_COLD void vdi_call_simple(gem_vdi_ctx_t *ctx, int16_t op, int16_t sub_id, int16_t handle,
                                         const int16_t *ptsin, int16_t n_pts,
                                         const int16_t *intin, int16_t n_int,
                                         int16_t *intout, int16_t *ptsout) {
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = op;
    contrl[1] = n_pts;
    contrl[3] = n_int;
    contrl[5] = sub_id;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = (int16_t *)ptsin;
    pb.intin  = (int16_t *)intin;
    pb.intout = intout;
    pb.ptsout = ptsout;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
}

static VDI_COLD int16_t vdi_call_i1(gem_vdi_ctx_t *ctx, int16_t op, int16_t handle, int16_t val) {
    int16_t io[1] = {0};
    vdi_call_simple(ctx, op, 0, handle, NULL, 0, &val, 1, io, NULL);
    return io[0];
}

int16_t gem_v_opnwk(gem_vdi_ctx_t *ctx, const int16_t work_in[11], int16_t *handle, int16_t work_out[57]) {
    int16_t contrl[12] = {0};
    int16_t io[45] = {0}, po[12] = {0};
    gem_vdi_pb_t pb;
    int i;
    contrl[0] = VDI_OP_OPNWK;
    contrl[3] = 11;
    pb.contrl = contrl;
    pb.intin  = (int16_t *)work_in;
    pb.ptsin  = NULL;
    pb.intout = io;
    pb.ptsout = po;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    if (gem_vdi_dispatch(ctx, &pb) != GEM_VDI_OK) {
        if (handle) *handle = 0;
        return 0;
    }
    if (handle) *handle = contrl[6];
    if (work_out) {
        for (i = 0; i < 45; ++i) work_out[i] = io[i];
        for (i = 0; i < 12; ++i) work_out[45 + i] = po[i];
    }
    return contrl[6];
}

void gem_v_clswk(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_CLSWK, 0, handle, NULL, 0, NULL, 0, NULL, NULL);
}

int16_t gem_v_opnvwk(gem_vdi_ctx_t *ctx, const int16_t work_in[11], int16_t *handle, int16_t work_out[57]) {
    int16_t contrl[12] = {0};
    int16_t io[45] = {0}, po[12] = {0};
    gem_vdi_pb_t pb;
    int i;
    if (!handle) return 0;
    contrl[0] = VDI_OP_OPNVWK;
    contrl[3] = 11;
    contrl[6] = *handle;
    pb.contrl = contrl;
    pb.intin  = (int16_t *)work_in;
    pb.ptsin  = NULL;
    pb.intout = io;
    pb.ptsout = po;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    if (gem_vdi_dispatch(ctx, &pb) != GEM_VDI_OK) {
        *handle = 0;
        return 0;
    }
    *handle = contrl[6];
    if (work_out) {
        for (i = 0; i < 45; ++i) work_out[i] = io[i];
        for (i = 0; i < 12; ++i) work_out[45 + i] = po[i];
    }
    return contrl[6];
}

void gem_v_clsvwk(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_CLSVWK, 0, handle, NULL, 0, NULL, 0, NULL, NULL);
}

void gem_v_clrwk(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_CLRWK, 0, handle, NULL, 0, NULL, 0, NULL, NULL);
}

void gem_v_updwk(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_UPDWK, 0, handle, NULL, 0, NULL, 0, NULL, NULL);
}

void gem_vq_extnd(gem_vdi_ctx_t *ctx, int16_t handle, int16_t owflag, int16_t work_out[57]) {
    int16_t io[45] = {0}, po[12] = {0};
    int i;
    vdi_call_simple(ctx, VDI_OP_VQ_EXTND, 0, handle, NULL, 0, &owflag, 1, io, po);
    if (work_out) {
        for (i = 0; i < 45; ++i) work_out[i] = io[i];
        for (i = 0; i < 12; ++i) work_out[45 + i] = po[i];
    }
}

void gem_v_pline(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy) {
    vdi_call_simple(ctx, VDI_OP_PLINE, 0, handle, xy, count, NULL, 0, NULL, NULL);
}

void gem_v_pmarker(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy) {
    vdi_call_simple(ctx, VDI_OP_PMARKER, 0, handle, xy, count, NULL, 0, NULL, NULL);
}

void gem_v_gtext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str) {
    int16_t pt[2] = { x, y }, ii[256];
    int16_t n = vdi_str_to_i16(str, ii, 256u);
    vdi_call_simple(ctx, VDI_OP_GTEXT, 0, handle, pt, 1, ii, n, NULL, NULL);
}

void gem_v_fillarea(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy) {
    vdi_call_simple(ctx, VDI_OP_FILLAREA, 0, handle, xy, count, NULL, 0, NULL, NULL);
}

void gem_vr_recfl(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]) {
    vdi_call_simple(ctx, VDI_OP_VR_RECFL, 0, handle, xy, 2, NULL, 0, NULL, NULL);
}

void gem_v_bar(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]) {
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_BAR, handle, xy, 2, NULL, 0, NULL, NULL);
}

void gem_v_arc(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r, int16_t sang, int16_t eang) {
    int16_t pts[8] = { xc, yc, 0, 0, 0, 0, r, 0 };
    int16_t ii[2] = { sang, eang };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_ARC, handle, pts, 4, ii, 2, NULL, NULL);
}

void gem_v_pieslice(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r, int16_t sang, int16_t eang) {
    int16_t pts[8] = { xc, yc, 0, 0, 0, 0, r, 0 };
    int16_t ii[2] = { sang, eang };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_PIESLICE, handle, pts, 4, ii, 2, NULL, NULL);
}

void gem_v_circle(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r) {
    int16_t pts[6] = { xc, yc, 0, 0, r, 0 };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_CIRCLE, handle, pts, 3, NULL, 0, NULL, NULL);
}

void gem_v_ellipse(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad) {
    int16_t pts[4] = { xc, yc, xrad, yrad };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_ELLIPSE, handle, pts, 2, NULL, 0, NULL, NULL);
}

void gem_v_ellarc(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad, int16_t sang, int16_t eang) {
    int16_t pts[4] = { xc, yc, xrad, yrad };
    int16_t ii[2] = { sang, eang };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_ELLARC, handle, pts, 2, ii, 2, NULL, NULL);
}

void gem_v_ellpie(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad, int16_t sang, int16_t eang) {
    int16_t pts[4] = { xc, yc, xrad, yrad };
    int16_t ii[2] = { sang, eang };
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_ELLPIE, handle, pts, 2, ii, 2, NULL, NULL);
}

void gem_v_rbox(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]) {
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_RBOX, handle, xy, 2, NULL, 0, NULL, NULL);
}

void gem_v_rfbox(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]) {
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_RFBOX, handle, xy, 2, NULL, 0, NULL, NULL);
}

void gem_v_justified(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str,
                     int16_t length, int16_t word_space, int16_t char_space) {
    int16_t pts[4] = { x, y, length, 0 }, ii[258];
    int16_t n = vdi_str_to_i16(str, ii + 2, 256u);
    ii[0] = word_space;
    ii[1] = char_space;
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_JUSTIFIED, handle, pts, 2, ii, (int16_t)(2 + n), NULL, NULL);
}

void gem_v_contourfill(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, int16_t index) {
    int16_t pt[2] = { x, y };
    vdi_call_simple(ctx, VDI_OP_CONTOURFILL, 0, handle, pt, 1, &index, 1, NULL, NULL);
}

void gem_v_bez(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy,
               const uint8_t *bezarr, int16_t extent[4], int16_t *totpts, int16_t *totmoves) {
    int16_t ii[GEM_VDI_MAX_POLY_VERTS];
    int16_t io[2] = {0}, po[4] = {0};
    int16_t n = count > (int16_t)GEM_VDI_MAX_POLY_VERTS ? (int16_t)GEM_VDI_MAX_POLY_VERTS : count;
    int16_t i;
    for (i = 0; i < n; ++i) ii[i] = bezarr ? (int16_t)bezarr[i] : 0;
    vdi_call_simple(ctx, VDI_OP_PLINE, 13, handle, xy, n, ii, n, io, po);
    if (extent) { extent[0] = po[0]; extent[1] = po[1]; extent[2] = po[2]; extent[3] = po[3]; }
    if (totpts) *totpts = io[0];
    if (totmoves) *totmoves = io[1];
}

void gem_v_bez_fill(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy,
                    const uint8_t *bezarr, int16_t extent[4], int16_t *totpts, int16_t *totmoves) {
    int16_t ii[GEM_VDI_MAX_POLY_VERTS];
    int16_t io[2] = {0}, po[4] = {0};
    int16_t n = count > (int16_t)GEM_VDI_MAX_POLY_VERTS ? (int16_t)GEM_VDI_MAX_POLY_VERTS : count;
    int16_t i;
    for (i = 0; i < n; ++i) ii[i] = bezarr ? (int16_t)bezarr[i] : 0;
    vdi_call_simple(ctx, VDI_OP_FILLAREA, 13, handle, xy, n, ii, n, io, po);
    if (extent) { extent[0] = po[0]; extent[1] = po[1]; extent[2] = po[2]; extent[3] = po[3]; }
    if (totpts) *totpts = io[0];
    if (totmoves) *totmoves = io[1];
}

int16_t gem_v_bez_on(gem_vdi_ctx_t *ctx, int16_t handle) {
    int16_t pt[2] = {0, 0}, io[1] = {0};
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_BEZ_CTRL, handle, pt, 1, NULL, 0, io, NULL);
    return io[0];
}

void gem_v_bez_off(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_BEZ_CTRL, handle, NULL, 0, NULL, 0, NULL, NULL);
}

void gem_vs_clip(gem_vdi_ctx_t *ctx, int16_t handle, int16_t clip_flag, const int16_t xy[4]) {
    vdi_call_simple(ctx, VDI_OP_VS_CLIP, 0, handle, xy, 2, &clip_flag, 1, NULL, NULL);
}

int16_t gem_vswr_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t mode) {
    return vdi_call_i1(ctx, VDI_OP_VSWR_MODE, handle, mode);
}

void gem_vs_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index, const int16_t rgb[3]) {
    int16_t ii[4] = { index, rgb[0], rgb[1], rgb[2] };
    vdi_call_simple(ctx, VDI_OP_VS_COLOR, 0, handle, NULL, 0, ii, 4, NULL, NULL);
}

int16_t gem_vq_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index, int16_t set_flag, int16_t rgb[3]) {
    int16_t ii[2] = { index, set_flag };
    int16_t io[4] = { -1, 0, 0, 0 };
    vdi_call_simple(ctx, VDI_OP_VQ_COLOR, 0, handle, NULL, 0, ii, 2, io, NULL);
    if (rgb && io[0] >= 0) { rgb[0] = io[1]; rgb[1] = io[2]; rgb[2] = io[3]; }
    return io[0];
}

int16_t gem_vsl_type(gem_vdi_ctx_t *ctx, int16_t handle, int16_t style) {
    return vdi_call_i1(ctx, VDI_OP_VSL_TYPE, handle, style);
}

void gem_vsl_udsty(gem_vdi_ctx_t *ctx, int16_t handle, uint16_t pattern) {
    int16_t p = (int16_t)pattern;
    vdi_call_simple(ctx, VDI_OP_VSL_UDSTY, 0, handle, NULL, 0, &p, 1, NULL, NULL);
}

int16_t gem_vsl_width(gem_vdi_ctx_t *ctx, int16_t handle, int16_t width) {
    int16_t pt[2] = { width, 0 }, po[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VSL_WIDTH, 0, handle, pt, 1, NULL, 0, NULL, po);
    return po[0];
}

int16_t gem_vsl_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color) {
    return vdi_call_i1(ctx, VDI_OP_VSL_COLOR, handle, color);
}

void gem_vsl_ends(gem_vdi_ctx_t *ctx, int16_t handle, int16_t beg_style, int16_t end_style) {
    int16_t ii[2] = { beg_style, end_style };
    vdi_call_simple(ctx, VDI_OP_VSL_ENDS, 0, handle, NULL, 0, ii, 2, NULL, NULL);
}

int16_t gem_vsm_type(gem_vdi_ctx_t *ctx, int16_t handle, int16_t type) {
    return vdi_call_i1(ctx, VDI_OP_VSM_TYPE, handle, type);
}

int16_t gem_vsm_height(gem_vdi_ctx_t *ctx, int16_t handle, int16_t height) {
    int16_t pt[2] = { 0, height }, po[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VSM_HEIGHT, 0, handle, pt, 1, NULL, 0, NULL, po);
    return po[1];
}

int16_t gem_vsm_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color) {
    return vdi_call_i1(ctx, VDI_OP_VSM_COLOR, handle, color);
}

int16_t gem_vsf_interior(gem_vdi_ctx_t *ctx, int16_t handle, int16_t style) {
    return vdi_call_i1(ctx, VDI_OP_VSF_INTERIOR, handle, style);
}

int16_t gem_vsf_style(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index) {
    return vdi_call_i1(ctx, VDI_OP_VSF_STYLE, handle, index);
}

int16_t gem_vsf_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color) {
    return vdi_call_i1(ctx, VDI_OP_VSF_COLOR, handle, color);
}

int16_t gem_vsf_perimeter(gem_vdi_ctx_t *ctx, int16_t handle, int16_t per_vis) {
    return vdi_call_i1(ctx, VDI_OP_VSF_PERIMETER, handle, per_vis);
}

void gem_vsf_udpat(gem_vdi_ctx_t *ctx, int16_t handle, const uint16_t pattern[16]) {
    int16_t ii[16];
    int i;
    for (i = 0; i < 16; ++i) ii[i] = (int16_t)pattern[i];
    vdi_call_simple(ctx, VDI_OP_VSF_UDPAT, 0, handle, NULL, 0, ii, 16, NULL, NULL);
}

int16_t gem_vst_font(gem_vdi_ctx_t *ctx, int16_t handle, int16_t font) {
    return vdi_call_i1(ctx, VDI_OP_VST_FONT, handle, font);
}

int16_t gem_vst_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color) {
    return vdi_call_i1(ctx, VDI_OP_VST_COLOR, handle, color);
}

void gem_vst_height(gem_vdi_ctx_t *ctx, int16_t handle, int16_t height,
                    int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h) {
    int16_t pt[2] = { 0, height }, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_HEIGHT, 0, handle, pt, 1, NULL, 0, NULL, po);
    if (char_w) *char_w = po[0];
    if (char_h) *char_h = po[1];
    if (cell_w) *cell_w = po[2];
    if (cell_h) *cell_h = po[3];
}

int16_t gem_vst_point(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                      int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h) {
    int16_t io[1] = {0}, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_POINT, 0, handle, NULL, 0, &point, 1, io, po);
    if (char_w) *char_w = po[0];
    if (char_h) *char_h = po[1];
    if (cell_w) *cell_w = po[2];
    if (cell_h) *cell_h = po[3];
    return io[0];
}

int16_t gem_vst_rotation(gem_vdi_ctx_t *ctx, int16_t handle, int16_t angle) {
    return vdi_call_i1(ctx, VDI_OP_VST_ROTATION, handle, angle);
}

uint16_t gem_vst_effects(gem_vdi_ctx_t *ctx, int16_t handle, uint16_t effect) {
    return (uint16_t)vdi_call_i1(ctx, VDI_OP_VST_EFFECTS, handle, (int16_t)effect);
}

void gem_vst_alignment(gem_vdi_ctx_t *ctx, int16_t handle, int16_t hor_in, int16_t vert_in,
                       int16_t *hor_out, int16_t *vert_out) {
    int16_t ii[2] = { hor_in, vert_in }, io[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_ALIGNMENT, 0, handle, NULL, 0, ii, 2, io, NULL);
    if (hor_out) *hor_out = io[0];
    if (vert_out) *vert_out = io[1];
}

void gem_vro_cpyfm(gem_vdi_ctx_t *ctx, int16_t handle, int16_t wr_mode, const int16_t xy[8],
                   const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb) {
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_VRO_CPYFM;
    contrl[1] = 4;
    contrl[3] = 1;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = (int16_t *)xy;
    pb.intin  = &wr_mode;
    pb.intout = NULL;
    pb.ptsout = NULL;
    pb.ptr1   = (void *)src_mfdb;
    pb.ptr2   = (void *)dst_mfdb;
    (void)gem_vdi_dispatch(ctx, &pb);
}

void gem_vrt_cpyfm(gem_vdi_ctx_t *ctx, int16_t handle, int16_t wr_mode, const int16_t xy[8],
                   const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb,
                   int16_t fg_col, int16_t bg_col) {
    int16_t contrl[12] = {0};
    int16_t ii[3] = { wr_mode, fg_col, bg_col };
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_VRT_CPYFM;
    contrl[1] = 4;
    contrl[3] = 3;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = (int16_t *)xy;
    pb.intin  = ii;
    pb.intout = NULL;
    pb.ptsout = NULL;
    pb.ptr1   = (void *)src_mfdb;
    pb.ptr2   = (void *)dst_mfdb;
    (void)gem_vdi_dispatch(ctx, &pb);
}

void gem_vr_trnfm(gem_vdi_ctx_t *ctx, int16_t handle,
                  const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb) {
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_VR_TRNFM;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = NULL;
    pb.intin  = NULL;
    pb.intout = NULL;
    pb.ptsout = NULL;
    pb.ptr1   = (void *)src_mfdb;
    pb.ptr2   = (void *)dst_mfdb;
    (void)gem_vdi_dispatch(ctx, &pb);
}

void gem_vql_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]) {
    int16_t io[5] = {0}, po[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VQL_ATTRIBUTES, 0, handle, NULL, 0, NULL, 0, io, po);
    if (attr) { attr[0] = io[0]; attr[1] = io[1]; attr[2] = io[2]; attr[3] = po[0]; attr[4] = io[4]; }
}

void gem_vqm_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]) {
    int16_t io[3] = {0}, po[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VQM_ATTRIBUTES, 0, handle, NULL, 0, NULL, 0, io, po);
    if (attr) { attr[0] = io[0]; attr[1] = io[1]; attr[2] = io[2]; attr[3] = po[1]; attr[4] = 0; }
}

void gem_vqf_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]) {
    int16_t io[5] = {0};
    vdi_call_simple(ctx, VDI_OP_VQF_ATTRIBUTES, 0, handle, NULL, 0, NULL, 0, io, NULL);
    if (attr) { int i; for (i = 0; i < 5; ++i) attr[i] = io[i]; }
}

void gem_vqt_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[10]) {
    int16_t io[6] = {0}, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VQT_ATTRIBUTES, 0, handle, NULL, 0, NULL, 0, io, po);
    if (attr) {
        int i;
        for (i = 0; i < 6; ++i) attr[i] = io[i];
        for (i = 0; i < 4; ++i) attr[6 + i] = po[i];
    }
}

void gem_vqt_extent(gem_vdi_ctx_t *ctx, int16_t handle, const char *str, int16_t extent[8]) {
    int16_t ii[256];
    int16_t n = vdi_str_to_i16(str, ii, 256u);
    vdi_call_simple(ctx, VDI_OP_VQT_EXTENT, 0, handle, NULL, 0, ii, n, NULL, extent);
}

int16_t gem_vqt_width(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                      int16_t *cell_w, int16_t *left_delta, int16_t *right_delta) {
    int16_t ii = (int16_t)ch, io[1] = {-1}, po[6] = {0};
    vdi_call_simple(ctx, VDI_OP_VQT_WIDTH, 0, handle, NULL, 0, &ii, 1, io, po);
    if (cell_w) *cell_w = po[0];
    if (left_delta) *left_delta = po[2];
    if (right_delta) *right_delta = po[4];
    return io[0];
}

int16_t gem_vqt_name(gem_vdi_ctx_t *ctx, int16_t handle, int16_t element_num, char name[33]) {
    int16_t io[33] = {0};
    int i;
    vdi_call_simple(ctx, VDI_OP_VQT_NAME, 0, handle, NULL, 0, &element_num, 1, io, NULL);
    if (name) {
        for (i = 0; i < 32; ++i) name[i] = (char)(io[1 + i] & 0xFF);
        name[32] = '\0';
    }
    return io[0];
}

int16_t gem_vqt_fontinfo(gem_vdi_ctx_t *ctx, int16_t handle, int16_t *min_ade, int16_t *max_ade,
                         int16_t distances[5], int16_t *max_width, int16_t effects[3]) {
    int16_t io[2] = {0}, po[10] = {0};
    vdi_call_simple(ctx, VDI_OP_VQT_FONTINFO, 0, handle, NULL, 0, NULL, 0, io, po);
    if (min_ade) *min_ade = io[0];
    if (max_ade) *max_ade = io[1];
    if (max_width) *max_width = po[0];
    if (distances) {
        distances[0] = po[1]; distances[1] = po[3]; distances[2] = po[5];
        distances[3] = po[7]; distances[4] = po[9];
    }
    if (effects) {
        effects[0] = po[2]; effects[1] = po[4]; effects[2] = po[6];
    }
    return (io[1] >= io[0]) ? 1 : 0;
}

int16_t gem_v_get_pixel(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                        int16_t *pel, int16_t *index) {
    int16_t pt[2] = { x, y }, io[2] = {0};
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_V_GET_PIXEL;
    contrl[1] = 1;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = pt;
    pb.intin  = NULL;
    pb.intout = io;
    pb.ptsout = NULL;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    if (contrl[4] == 2) {
        if (pel) *pel = io[0];
        if (index) *index = io[1];
        return 1;
    }
    return 0;
}

/* =========================================================================
 * Extended VDI 3.1 / GSX / Vector Hooks / FSM-GDOS / NVDI Direct C Bindings
 * ========================================================================= */

void gem_v_cellarray(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4],
                     int16_t row_length, int16_t el_used, int16_t num_rows,
                     int16_t wrt_mode, const int16_t *colarray) {
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_CELLARRAY;
    contrl[1] = 2;
    contrl[3] = (int16_t)(row_length * num_rows);
    contrl[6] = handle;
    contrl[7] = row_length;
    contrl[8] = el_used;
    contrl[9] = num_rows;
    contrl[10] = wrt_mode;
    pb.contrl = contrl;
    pb.ptsin  = (int16_t *)xy;
    pb.intin  = (int16_t *)colarray;
    pb.intout = NULL;
    pb.ptsout = NULL;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
}

void gem_vq_cellarray(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4],
                      int16_t row_length, int16_t num_rows,
                      int16_t *el_used, int16_t *rows_used, int16_t *status,
                      int16_t *colarray) {
    int16_t contrl[12] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_VQ_CELLARRAY;
    contrl[1] = 2;
    contrl[6] = handle;
    contrl[7] = row_length;
    contrl[8] = num_rows;
    pb.contrl = contrl;
    pb.ptsin  = (int16_t *)xy;
    pb.intin  = NULL;
    pb.intout = colarray;
    pb.ptsout = NULL;
    pb.ptr1   = NULL;
    pb.ptr2   = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    if (el_used)   *el_used   = contrl[9];
    if (rows_used) *rows_used = contrl[10];
    if (status)    *status    = contrl[11];
}

int16_t gem_vsin_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t dev_type, int16_t mode) {
    int16_t ii[2] = { dev_type, mode }, io[1] = {0};
    vdi_call_simple(ctx, VDI_OP_VSIN_MODE, 0, handle, NULL, 0, ii, 2, io, NULL);
    return io[0];
}

int16_t gem_vqin_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t dev_type) {
    return vdi_call_i1(ctx, VDI_OP_VQIN_MODE, handle, dev_type);
}

int16_t gem_vqt_justified(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                          const char *str, int16_t length, int16_t word_space,
                          int16_t char_space, int16_t *offsets_xy, int16_t max_chars) {
    int16_t pts[4] = { x, y, length, 0 }, ii[258], contrl[12] = {0};
    gem_vdi_pb_t pb;
    uint16_t cap;
    int16_t n;
    if (max_chars <= 0 || !offsets_xy) return 0;
    cap = (max_chars > 256) ? 256u : (uint16_t)max_chars;
    n = vdi_str_to_i16(str, ii + 2, cap);
    ii[0] = word_space;
    ii[1] = char_space;
    contrl[0] = VDI_OP_VQT_JUSTIFIED; contrl[1] = 2; contrl[3] = (int16_t)(2 + n); contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = pts; pb.intin = ii;
    pb.intout = NULL; pb.ptsout = offsets_xy; pb.ptr1 = NULL; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    return contrl[2];
}

static VDI_NOINLINE int16_t vdi_vex_call(gem_vdi_ctx_t *ctx, int16_t op, int16_t handle,
                                         gem_vdi_hook_fn new_fn, void *new_user,
                                         gem_vdi_hook_fn *old_fn, void **old_user) {
    int16_t contrl[12] = {0}, io[1] = {0};
    gem_vdi_vec_hook_t nh, oh;
    gem_vdi_pb_t pb;
    nh.fn = new_fn; nh.user = new_user;
    oh.fn = NULL;   oh.user = NULL;
    contrl[0] = op;
    contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = NULL;
    pb.intout = io; pb.ptsout = NULL;
    pb.ptr1 = &nh; pb.ptr2 = &oh;
    (void)gem_vdi_dispatch(ctx, &pb);
    if (old_fn)   *old_fn   = oh.fn;
    if (old_user) *old_user = oh.user;
    return io[0];
}

int16_t gem_vex_timv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                     gem_vdi_hook_fn *old_fn, void **old_user, int16_t *tick_ms) {
    int16_t ms = vdi_vex_call(ctx, VDI_OP_VEX_TIMV, handle, new_fn, new_user, old_fn, old_user);
    if (tick_ms) *tick_ms = ms;
    return ms;
}

void gem_vex_butv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                  gem_vdi_hook_fn *old_fn, void **old_user) {
    (void)vdi_vex_call(ctx, VDI_OP_VEX_BUTV, handle, new_fn, new_user, old_fn, old_user);
}

void gem_vex_motv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                  gem_vdi_hook_fn *old_fn, void **old_user) {
    (void)vdi_vex_call(ctx, VDI_OP_VEX_MOTV, handle, new_fn, new_user, old_fn, old_user);
}

void gem_vex_curv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                  gem_vdi_hook_fn *old_fn, void **old_user) {
    (void)vdi_vex_call(ctx, VDI_OP_VEX_CURV, handle, new_fn, new_user, old_fn, old_user);
}

int16_t gem_v_bez_qual(gem_vdi_ctx_t *ctx, int16_t handle, int16_t prcnt) {
    int16_t ii[2] = { VDI_WM_BEZ_QUAL, prcnt }, io[1] = {0};
    vdi_call_simple(ctx, VDI_OP_ESCAPE, VDI_ESC_WRITE_META, handle, NULL, 0, ii, 2, io, NULL);
    return io[0];
}

int16_t gem_v_set_app_buff(gem_vdi_ctx_t *ctx, int16_t handle, int32_t *buf, uint16_t cap_pts) {
    int16_t contrl[12] = {0}, ii[1], io[1] = {0};
    gem_vdi_pb_t pb;
    ii[0] = (int16_t)cap_pts;
    contrl[0] = VDI_OP_GDOS_ESCAPE;
    contrl[3] = 1;
    contrl[5] = VDI_GDOS_SET_APP_BUFF;
    contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = ii;
    pb.intout = io; pb.ptsout = NULL;
    pb.ptr1 = buf; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    return io[0];
}

void gem_v_etext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                 const char *str, const int16_t *offsets_xy) {
    int16_t pts[258 * 2];
    int16_t ii[256];
    size_t n = vdi_strlen(str), i;
    if (n > 256u) n = 256u;
    pts[0] = x; pts[1] = y;
    for (i = 0u; i < n; ++i) {
        ii[i] = (int16_t)(uint8_t)str[i];
        pts[(i + 1u) * 2u]     = offsets_xy ? offsets_xy[i * 2u] : 8;
        pts[(i + 1u) * 2u + 1] = offsets_xy ? offsets_xy[i * 2u + 1u] : 0;
    }
    vdi_call_simple(ctx, VDI_OP_GDP, VDI_GDP_ETEXT, handle, pts, (int16_t)(1u + n), ii, (int16_t)n, NULL, NULL);
}

int16_t gem_vs_grayoverride(gem_vdi_ctx_t *ctx, int16_t handle, int16_t gray_1000) {
    return vdi_call_i1(ctx, VDI_OP_VS_GRAYOVERRIDE, handle, gray_1000);
}

int16_t gem_v_pat_rotate(gem_vdi_ctx_t *ctx, int16_t handle, int16_t angle_deg) {
    return vdi_call_i1(ctx, VDI_OP_V_PAT_ROTATE, handle, angle_deg);
}

int16_t gem_vsf_xperimeter(gem_vdi_ctx_t *ctx, int16_t handle, int16_t vis, int16_t style) {
    int16_t ii[2] = { vis, style }, io[1] = {0};
    vdi_call_simple(ctx, VDI_OP_VSF_PERIMETER, 0, handle, NULL, 0, ii, 2, io, NULL);
    return io[0];
}

int16_t gem_vst_ex_load_fonts(gem_vdi_ctx_t *ctx, int16_t handle, int16_t select,
                              int16_t font_max, int16_t font_free, int16_t *out_free) {
    int16_t ii[3] = { select, font_max, font_free }, io[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_LOAD_FONTS, 0, handle, NULL, 0, ii, 3, io, NULL);
    if (out_free) *out_free = io[1];
    return io[0];
}

void gem_vq_scan(gem_vdi_ctx_t *ctx, int16_t handle, int16_t *g_slice, int16_t *g_page,
                 int16_t *a_slice, int16_t *a_page, int16_t *div_fac) {
    int16_t io[5] = {0};
    vdi_call_simple(ctx, VDI_OP_ESCAPE, VDI_ESC_VQ_SCAN, handle, NULL, 0, NULL, 0, io, NULL);
    if (g_slice) *g_slice = io[0];
    if (g_page)  *g_page  = io[1];
    if (a_slice) *a_slice = io[2];
    if (a_page)  *a_page  = io[3];
    if (div_fac) *div_fac = io[4];
}

void gem_vqt_f_extent(gem_vdi_ctx_t *ctx, int16_t handle, const char *str, int16_t extent[8]) {
    int16_t ii[256];
    int16_t n = vdi_str_to_i16(str, ii, 256u);
    vdi_call_simple(ctx, VDI_OP_VQT_F_EXTENT, 0, handle, NULL, 0, ii, n, NULL, extent);
}

void gem_v_ftext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str) {
    int16_t pt[2] = { x, y }, ii[256];
    int16_t n = vdi_str_to_i16(str, ii, 256u);
    vdi_call_simple(ctx, VDI_OP_V_FTEXT, 0, handle, pt, 1, ii, n, NULL, NULL);
}

void gem_v_killoutline(gem_vdi_ctx_t *ctx, int16_t handle) {
    vdi_call_simple(ctx, VDI_OP_V_KILLOUTLINE, 0, handle, NULL, 0, NULL, 0, NULL, NULL);
}

int16_t gem_v_getoutline(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                         int16_t *xy_out, uint8_t *bez_out, int16_t max_pts) {
    int16_t contrl[12] = {0}, ii[2] = { (int16_t)ch, max_pts }, io[1] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_V_GETOUTLINE; contrl[3] = 2; contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = ii;
    pb.intout = io; pb.ptsout = NULL;
    pb.ptr1 = xy_out; pb.ptr2 = bez_out;
    (void)gem_vdi_dispatch(ctx, &pb);
    return io[0];
}

int16_t gem_vst_error(gem_vdi_ctx_t *ctx, int16_t handle, int16_t mode, int16_t *errorvar) {
    int16_t contrl[12] = {0}, io[1] = {0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_VST_ERROR; contrl[3] = 1; contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = &mode;
    pb.intout = io; pb.ptsout = NULL;
    pb.ptr1 = errorvar; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    return io[0];
}

int16_t gem_vst_arbpt(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                      int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h) {
    int16_t io[1] = {0}, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_ARBPT, 0, handle, NULL, 0, &point, 1, io, po);
    if (char_w) *char_w = po[0];
    if (char_h) *char_h = po[1];
    if (cell_w) *cell_w = po[2];
    if (cell_h) *cell_h = po[3];
    return io[0];
}

void gem_vqt_advance(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                     int16_t *x_adv, int16_t *y_adv, int16_t *x_rem, int16_t *y_rem) {
    int16_t ii = (int16_t)ch, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VQT_ADVANCE, 0, handle, NULL, 0, &ii, 1, NULL, po);
    if (x_adv) *x_adv = po[0];
    if (y_adv) *y_adv = po[1];
    if (x_rem) *x_rem = po[2];
    if (y_rem) *y_rem = po[3];
}

int16_t gem_vqt_devinfo(gem_vdi_ctx_t *ctx, int16_t handle, int16_t devnum,
                        int16_t *dev_open, char name_out[64]) {
    int16_t contrl[12] = {0}, io[64] = {0}, po[2] = {0};
    gem_vdi_pb_t pb;
    int16_t i;
    contrl[0] = VDI_OP_VQT_DEVINFO; contrl[3] = 1; contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = &devnum;
    pb.intout = io; pb.ptsout = po; pb.ptr1 = NULL; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    if (dev_open) *dev_open = po[0];
    if (name_out) {
        int16_t len = contrl[4] > 63 ? 63 : contrl[4];
        for (i = 0; i < len; ++i) name_out[i] = (char)(io[i] & 0xFF);
        name_out[len] = '\0';
    }
    return contrl[4];
}

int16_t gem_v_savecache(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t *buf, int16_t cap_bytes,
                        int16_t *entries_saved) {
    int16_t contrl[12] = {0}, io[3] = {-1, 0, 0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_V_SAVECACHE; contrl[3] = 1; contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = &cap_bytes;
    pb.intout = io; pb.ptsout = NULL; pb.ptr1 = buf; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    if (entries_saved) *entries_saved = io[1];
    return io[0];
}

int16_t gem_v_loadcache(gem_vdi_ctx_t *ctx, int16_t handle, const uint8_t *buf, int16_t len_bytes,
                        int16_t append_flag) {
    int16_t contrl[12] = {0}, ii[2] = { len_bytes, append_flag }, io[2] = {-1, 0};
    gem_vdi_pb_t pb;
    contrl[0] = VDI_OP_V_LOADCACHE; contrl[3] = 2; contrl[6] = handle;
    pb.contrl = contrl; pb.ptsin = NULL; pb.intin = ii;
    pb.intout = io; pb.ptsout = NULL; pb.ptr1 = (void *)buf; pb.ptr2 = NULL;
    (void)gem_vdi_dispatch(ctx, &pb);
    return io[0];
}

int16_t gem_v_flushcache(gem_vdi_ctx_t *ctx, int16_t handle) {
    int16_t io[1] = {-1};
    vdi_call_simple(ctx, VDI_OP_V_FLUSHCACHE, 0, handle, NULL, 0, NULL, 0, io, NULL);
    return io[0];
}

int16_t gem_vst_setsize(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                        int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h) {
    int16_t io[1] = {0}, po[4] = {0};
    vdi_call_simple(ctx, VDI_OP_VST_SETSIZE, 0, handle, NULL, 0, &point, 1, io, po);
    if (char_w) *char_w = po[0];
    if (char_h) *char_h = po[1];
    if (cell_w) *cell_w = po[2];
    if (cell_h) *cell_h = po[3];
    return io[0];
}

int16_t gem_vst_skew(gem_vdi_ctx_t *ctx, int16_t handle, int16_t skew_10) {
    return vdi_call_i1(ctx, VDI_OP_VST_SKEW, handle, skew_10);
}

int32_t gem_vqt_cachesize(gem_vdi_ctx_t *ctx, int16_t handle, int16_t which_cache) {
    int16_t io[2] = {0};
    vdi_call_simple(ctx, VDI_OP_VQT_CACHESIZE, 0, handle, NULL, 0, &which_cache, 1, io, NULL);
    return (int32_t)(((uint32_t)(uint16_t)io[0] << 16) | (uint32_t)(uint16_t)io[1]);
}

/* =========================================================================
 * Freestanding Zero-FPU FSMGDOS / NVDI / Operational Metacognition Kernels
 * ========================================================================= */

/* Freestanding IEEE-754 bit access via C99 union (zero <math.h>, zero pointer-aliasing UB) */
static uint64_t vdi_f64_to_u64(double x) {
    union { double d; uint64_t u; } conv;
    conv.d = x;
    return conv.u;
}

static double vdi_u64_to_f64(uint64_t u) {
    union { double d; uint64_t u; } conv;
    conv.u = u;
    return conv.d;
}

/* Freestanding IEEE-754 finite check (zero <math.h>) */
static int vdi_isfinite_f64(double x) {
    return (vdi_f64_to_u64(x) & 0x7FF0000000000000ull) != 0x7FF0000000000000ull;
}

/* Freestanding IEEE-754 + Newton-Raphson double sqrt for finite x > 0.0 (zero libm) */
static double vdi_sqrt_f64(double x) {
    uint64_t bits;
    double scaled = x;
    double post_scale = 1.0;
    double y;
    int iter;
    if (x <= 0.0 || !vdi_isfinite_f64(x)) {
        return 0.0;
    }
    bits = vdi_f64_to_u64(scaled);
    if ((bits & 0x7FF0000000000000ull) == 0ull) {
        /* Subnormal: scale up by 2^54, take sqrt, scale down by 2^-27 */
        scaled *= 18014398509481984.0;
        post_scale = 7.450580596923828125e-9;
        bits = vdi_f64_to_u64(scaled);
    }
    /* Exponent-halving seed: accurate within 6% across all normal IEEE-754 doubles */
    y = vdi_u64_to_f64((bits >> 1u) + 0x1FF8000000000000ull);
    /* 6 Newton-Raphson iterations reach full 53-bit IEEE-754 double precision */
    for (iter = 0; iter < 6; ++iter) {
        y = 0.5 * (y + (scaled / y));
    }
    return y * post_scale;
}

/* Portable Euclidean floor division for den > 0 (zero signed >> assumptions) */
int64_t gem_vdi_fsm_floor_div_i64(int64_t num, int64_t den) {
    int64_t q;
    int64_t r;
    if (den <= 0) {
        return 0;
    }
    q = num / den;
    r = num % den;
    if (r < 0) {
        q -= 1;
    }
    return q;
}

int64_t gem_vdi_fsm_q14_from_parts(gem_vdi_fsm_int_t v) {
    /* Widen to int64_t BEFORE scaling to avoid signed overflow UB */
    return ((int64_t)v.value * GEM_VDI_FSM_Q14_SCALE) + (int64_t)v.remainder;
}

gem_vdi_fsm_int_t gem_vdi_fsm_q14_to_parts(int64_t q14) {
    int64_t whole = gem_vdi_fsm_floor_div_i64(q14, GEM_VDI_FSM_Q14_SCALE);
    int64_t rem = q14 - (whole * GEM_VDI_FSM_Q14_SCALE);
    gem_vdi_fsm_int_t out;
    if (whole > (int64_t)INT16_MAX) {
        whole = (int64_t)INT16_MAX;
    } else if (whole < (int64_t)INT16_MIN) {
        whole = (int64_t)INT16_MIN;
    }
    out.value = (int16_t)whole;
    out.remainder = (int16_t)rem;
    return out;
}

/* Exact FSMGDOS p. 15 rounding: floor(o + 0.5)
 * Examples: -1.5 (-24576) -> -1; -1.6 (-26214) -> -2; +0.5 (+8192) -> +1. */
int64_t gem_vdi_fsm_q14_round_half_up(int64_t q14) {
    if (q14 > (INT64_MAX - GEM_VDI_FSM_Q14_HALF)) {
        return INT64_MAX / GEM_VDI_FSM_Q14_SCALE;
    }
    return gem_vdi_fsm_floor_div_i64(q14 + GEM_VDI_FSM_Q14_HALF, GEM_VDI_FSM_Q14_SCALE);
}

void gem_vdi_fsm_cursor_init(gem_vdi_fsm_cursor_t *cur, int32_t x_px, int32_t y_px) {
    if (!cur) {
        return;
    }
    cur->x_q14 = (int64_t)x_px * GEM_VDI_FSM_Q14_SCALE;
    cur->y_q14 = (int64_t)y_px * GEM_VDI_FSM_Q14_SCALE;
}

void gem_vdi_fsm_cursor_advance(gem_vdi_fsm_cursor_t *cur,
                                int16_t adv_x, int16_t adv_y,
                                int16_t rem_x, int16_t rem_y) {
    if (!cur) {
        return;
    }
    cur->x_q14 += ((int64_t)adv_x * GEM_VDI_FSM_Q14_SCALE) + (int64_t)rem_x;
    cur->y_q14 += ((int64_t)adv_y * GEM_VDI_FSM_Q14_SCALE) + (int64_t)rem_y;
}

static int32_t vdi_fsm_q14_to_i32_px(int64_t q14) {
    int64_t px = gem_vdi_fsm_q14_round_half_up(q14);
    if (px > (int64_t)INT32_MAX) return INT32_MAX;
    if (px < (int64_t)INT32_MIN) return INT32_MIN;
    return (int32_t)px;
}

int32_t gem_vdi_fsm_cursor_x_px(const gem_vdi_fsm_cursor_t *cur) {
    return cur ? vdi_fsm_q14_to_i32_px(cur->x_q14) : 0;
}

int32_t gem_vdi_fsm_cursor_y_px(const gem_vdi_fsm_cursor_t *cur) {
    return cur ? vdi_fsm_q14_to_i32_px(cur->y_q14) : 0;
}

/* FSMGDOS p. 11 conic-to-cubic conversion: s = sqrt(sharp), f = (4/3)*s/(s+1) */
bool gem_vdi_fsm_conic_to_cubic(gem_vdi_vec2d_t p0, gem_vdi_vec2d_t pt,
                                gem_vdi_vec2d_t p2, double sharp_sq,
                                gem_vdi_cubic_bezier_t *out) {
    double s;
    double f;
    if (!out || !(sharp_sq > 0.0) || !vdi_isfinite_f64(sharp_sq)) {
        return false;
    }
    s = vdi_sqrt_f64(sharp_sq);
    f = (4.0 / 3.0) * (s / (s + 1.0));
    out->p0 = p0;
    out->c1.x = p0.x + f * (pt.x - p0.x);
    out->c1.y = p0.y + f * (pt.y - p0.y);
    out->c2.x = p2.x + f * (pt.x - p2.x);
    out->c2.y = p2.y + f * (pt.y - p2.y);
    out->p3 = p2;
    out->sharpness = s;
    out->ratio_f = f;
    return true;
}

uint32_t gem_vdi_fsm_bez_segment_count(uint8_t depth) {
    if (depth > 7u) {
        depth = 7u;
    }
    return 1u << depth;
}

uint32_t gem_vdi_fsm_bez_flag_words(uint32_t n_vertices) {
    return (n_vertices / 2u) + (n_vertices & 1u);
}

uint64_t gem_vdi_fsm_app_buff_bytes(uint32_t nparagraphs) {
    return (uint64_t)nparagraphs * 16ull;
}

int32_t gem_vdi_fsm_vsl_width_snap(int32_t requested_width) {
    if (requested_width <= 1) {
        return 1;
    }
    /* Round even widths down to nearest smaller odd width (NVDI 2.10 p. 52) */
    if ((requested_width % 2) == 0) {
        return requested_width - 1;
    }
    return requested_width;
}

size_t gem_vdi_fsm_bez_flatten_cubic(const gem_vdi_cubic_bezier_t *curve, uint8_t depth,
                                     gem_vdi_vec2d_t *out_pts, size_t max_pts) {
    uint32_t n_seg;
    size_t n_pts;
    uint32_t i;
    if (!curve || !out_pts) {
        return 0u;
    }
    n_seg = gem_vdi_fsm_bez_segment_count(depth);
    n_pts = (size_t)n_seg + 1u;
    if (n_pts > max_pts) {
        return 0u;
    }
    for (i = 0u; i <= n_seg; ++i) {
        double t = (double)i / (double)n_seg;
        double u = 1.0 - t;
        double b0 = u * u * u;
        double b1 = 3.0 * u * u * t;
        double b2 = 3.0 * u * t * t;
        double b3 = t * t * t;
        out_pts[i].x = b0 * curve->p0.x + b1 * curve->c1.x
                     + b2 * curve->c2.x + b3 * curve->p3.x;
        out_pts[i].y = b0 * curve->p0.y + b1 * curve->c1.y
                     + b2 * curve->c2.y + b3 * curve->p3.y;
    }
    return n_pts;
}

bool gem_vdi_fsm_bez_fits_buffer(uint32_t n_curves, uint8_t depth,
                                 uint32_t nparagraphs, uint64_t *bytes_needed) {
    uint64_t segs = (uint64_t)gem_vdi_fsm_bez_segment_count(depth);
    uint64_t pts = ((uint64_t)n_curves * segs) + 1ull;
    uint64_t req = pts * 4ull;
    if (bytes_needed) {
        *bytes_needed = req;
    }
    return req <= gem_vdi_fsm_app_buff_bytes(nparagraphs);
}

uint64_t gem_vdi_fsm_misc_cache_bytes(uint32_t width, uint32_t height) {
    return 84ull * ((uint64_t)width + (uint64_t)height);
}

/* --- 2. NVDI Raster, MFDB, Layout Transforms & Caches --- */

uint32_t gem_vdi_nvdi_mfdb_wdwidth(uint32_t fd_w) {
    if (fd_w == 0u) {
        return 0u;
    }
    return ((fd_w - 1u) / 16u) + 1u;
}

/* Exact 16-op vro_cpyfm ROP2 table (NVDI 2.10 p. 65) operating on 64 bits at once */
uint64_t gem_vdi_nvdi_rop2_u64(uint8_t mode, uint64_t src, uint64_t dst) {
    switch (mode & 0x0Fu) {
        case 0u:  return 0ull;
        case 1u:  return src & dst;
        case 2u:  return src & (~dst);
        case 3u:  return src;
        case 4u:  return (~src) & dst;
        case 5u:  return dst;
        case 6u:  return src ^ dst;
        case 7u:  return src | dst;
        case 8u:  return ~(src | dst);
        case 9u:  return ~(src ^ dst);
        case 10u: return ~dst;
        case 11u: return src | (~dst);
        case 12u: return ~src;
        case 13u: return (~src) | dst;
        case 14u: return ~(src & dst);
        case 15u: return UINT64_MAX;
        default:  return dst;
    }
}

void gem_vdi_nvdi_rop2_buffer(uint8_t mode, const uint64_t *src, uint64_t *dst,
                              size_t n_words) {
    size_t i;
    if (!src || !dst) {
        return;
    }
    for (i = 0u; i < n_words; ++i) {
        dst[i] = gem_vdi_nvdi_rop2_u64(mode, src[i], dst[i]);
    }
}

uint32_t gem_vdi_nvdi_vswr_pixel(uint8_t mode, uint32_t src, uint32_t dst, uint32_t fg) {
    switch (mode) {
        case 1u: return src;                        /* REPLACE */
        case 2u: return (src != 0u) ? src : dst;    /* TRANSPARENT */
        case 3u: return src ^ dst;                  /* XOR / EOR */
        case 4u: return (src == 0u) ? fg : dst;     /* REV. TRANSPARENT */
        default: return src;
    }
}

static bool vdi_nvdi_vr_trnfm_planes(const uint16_t *src, uint16_t *dst,
                                     uint32_t wdwidth, uint32_t height,
                                     uint32_t nplanes, int to_std) {
    uint64_t plane_words;
    uint32_t y, w, p;
    if (!src || !dst || wdwidth == 0u || height == 0u || nplanes == 0u || nplanes > 8u) {
        return false;
    }
    plane_words = (uint64_t)wdwidth * (uint64_t)height;
    for (y = 0u; y < height; ++y) {
        for (w = 0u; w < wdwidth; ++w) {
            uint64_t cell = ((uint64_t)y * (uint64_t)wdwidth) + (uint64_t)w;
            uint64_t inter_base = cell * (uint64_t)nplanes;
            for (p = 0u; p < nplanes; ++p) {
                uint64_t std_idx = ((uint64_t)p * plane_words) + cell;
                if (to_std) {
                    dst[std_idx] = src[inter_base + (uint64_t)p];
                } else {
                    dst[inter_base + (uint64_t)p] = src[std_idx];
                }
            }
        }
    }
    return true;
}

bool gem_vdi_nvdi_vr_trnfm_interleaved_to_standard(const uint16_t *src, uint16_t *dst,
                                                   uint32_t wdwidth, uint32_t height,
                                                   uint32_t nplanes) {
    return vdi_nvdi_vr_trnfm_planes(src, dst, wdwidth, height, nplanes, 1);
}

bool gem_vdi_nvdi_vr_trnfm_standard_to_interleaved(const uint16_t *src, uint16_t *dst,
                                                   uint32_t wdwidth, uint32_t height,
                                                   uint32_t nplanes) {
    return vdi_nvdi_vr_trnfm_planes(src, dst, wdwidth, height, nplanes, 0);
}

bool gem_vdi_nvdi_interleaved_to_packed8(const uint16_t *src, uint8_t *dst,
                                         uint32_t width, uint32_t height,
                                         uint32_t nplanes) {
    uint32_t wdwidth;
    uint32_t y, x, p;
    if (!src || !dst || width == 0u || height == 0u || nplanes == 0u || nplanes > 8u) {
        return false;
    }
    wdwidth = gem_vdi_nvdi_mfdb_wdwidth(width);
    for (y = 0u; y < height; ++y) {
        for (x = 0u; x < width; ++x) {
            uint32_t word_idx = x / 16u;
            uint32_t bit_shift = 15u - (x % 16u);
            uint64_t base = (((uint64_t)y * (uint64_t)wdwidth) + (uint64_t)word_idx)
                          * (uint64_t)nplanes;
            uint32_t pix = 0u;
            for (p = 0u; p < nplanes; ++p) {
                uint32_t bit = ((uint32_t)src[base + (uint64_t)p] >> bit_shift) & 1u;
                pix |= (bit << p);
            }
            dst[((uint64_t)y * (uint64_t)width) + (uint64_t)x] = (uint8_t)pix;
        }
    }
    return true;
}

bool gem_vdi_nvdi_packed8_to_interleaved(const uint8_t *src, uint16_t *dst,
                                         uint32_t width, uint32_t height,
                                         uint32_t nplanes) {
    uint32_t wdwidth;
    uint64_t total_words, i;
    uint32_t y, x, p;
    if (!src || !dst || width == 0u || height == 0u || nplanes == 0u || nplanes > 8u) {
        return false;
    }
    wdwidth = gem_vdi_nvdi_mfdb_wdwidth(width);
    total_words = (uint64_t)wdwidth * (uint64_t)height * (uint64_t)nplanes;
    for (i = 0ull; i < total_words; ++i) {
        dst[i] = 0u;
    }
    for (y = 0u; y < height; ++y) {
        for (x = 0u; x < width; ++x) {
            uint32_t word_idx = x / 16u;
            uint32_t bit_shift = 15u - (x % 16u);
            uint64_t base = (((uint64_t)y * (uint64_t)wdwidth) + (uint64_t)word_idx)
                          * (uint64_t)nplanes;
            uint32_t pix = (uint32_t)src[((uint64_t)y * (uint64_t)width) + (uint64_t)x];
            for (p = 0u; p < nplanes; ++p) {
                if (((pix >> p) & 1u) != 0u) {
                    dst[base + (uint64_t)p] = (uint16_t)(dst[base + (uint64_t)p] | (uint16_t)(1u << bit_shift));
                }
            }
        }
    }
    return true;
}

uint64_t gem_vdi_nvdi_cache_total_bytes(const gem_vdi_nvdi_cache_cfg_t *cfg) {
    if (!cfg) {
        return 0ull;
    }
    return (uint64_t)cfg->attribut_bytes
         + (uint64_t)cfg->bitmap_bytes
         + (uint64_t)cfg->file_bytes
         + (uint64_t)cfg->kerning_bytes
         + (uint64_t)cfg->width_bytes;
}

bool gem_vdi_nvdi_cache_meets_minimums(const gem_vdi_nvdi_cache_cfg_t *cfg) {
    if (!cfg) {
        return false;
    }
    return (cfg->attribut_bytes >= 8192u)
        && (cfg->bitmap_bytes   >= 16384u)
        && (cfg->file_bytes     >= 32768u)
        && (cfg->kerning_bytes  >= 8192u)
        && (cfg->width_bytes    >= 8192u);
}

uint64_t gem_vdi_nvdi_print_data_scale_bytes(uint64_t base_bytes, uint32_t base_dpi,
                                             uint32_t target_dpi) {
    uint64_t num, den, q, r;
    if (base_dpi == 0u) {
        return 0ull;
    }
    num = (uint64_t)target_dpi * (uint64_t)target_dpi;
    den = (uint64_t)base_dpi * (uint64_t)base_dpi;
    q = base_bytes / den;
    r = base_bytes % den;
    return (q * num) + ((r * num) / den);
}

/* --- 3. Zero-FPU Operational Metacognition & Accessible Volume --- */

/* Portable SWAR 64-bit popcount (zero compiler-builtin dependency, strict C99) */
uint32_t gem_vdi_metacog_popcount_u64(uint64_t x) {
    x = x - ((x >> 1u) & 0x5555555555555555ull);
    x = (x & 0x3333333333333333ull) + ((x >> 2u) & 0x3333333333333333ull);
    x = (x + (x >> 4u)) & 0x0F0F0F0F0F0F0F0Full;
    return (uint32_t)((x * 0x0101010101010101ull) >> 56u);
}

/* GPU warp-ballot model: threshold into 64-bit unsigned predicate masks + popcount */
uint32_t gem_vdi_metacog_bitmask_a_tau_u16(const uint16_t *q, size_t n, uint16_t tau_q,
                                           uint64_t *out_masks, size_t max_masks) {
    uint32_t total = 0u;
    size_t n_blocks, b;
    if (!q || n == 0u) {
        return 0u;
    }
    n_blocks = (n + 63u) / 64u;
    for (b = 0u; b < n_blocks; ++b) {
        uint64_t mask = 0ull;
        size_t base = b * 64u;
        size_t lim = (base + 64u <= n) ? 64u : (n - base);
        size_t lane;
        for (lane = 0u; lane < lim; ++lane) {
            if (q[base + lane] > tau_q) {
                mask |= (1ull << (uint32_t)lane);
            }
        }
        total += gem_vdi_metacog_popcount_u64(mask);
        if (out_masks && b < max_masks) {
            out_masks[b] = mask;
        }
    }
    return total;
}

/* Zero-FPU exact sorted-knot Lebesgue / Bandpass / M2 / M4 evaluation.
 * Works identically for Q14 (scale=16384) and Q15 (scale=32768 / TinyZoe). */
bool gem_vdi_metacog_bandpass_eval_q(const uint16_t *q, size_t n, uint32_t scale,
                                     uint16_t tau_lo, uint16_t tau_hi,
                                     gem_vdi_metacog_q_result_t *out) {
    uint32_t a_lo = 0u;
    uint32_t a_hi = 0u;
    uint64_t k_id = 0ull;
    uint64_t k_band = 0ull;
    uint64_t m2_num = 0ull;
    uint64_t m2_per_term = 0ull;
    uint64_t m4_scaled = 0ull;
    size_t i;
    if (!q || !out || n == 0u || scale == 0u || tau_lo > tau_hi) {
        return false;
    }
    for (i = 0u; i < n; ++i) {
        uint32_t v = (uint32_t)q[i]; /* Widen BEFORE multiply (Effective C) */
        uint32_t c_hi = (v < (uint32_t)tau_hi) ? v : (uint32_t)tau_hi;
        uint32_t c_lo = (v < (uint32_t)tau_lo) ? v : (uint32_t)tau_lo;
        uint64_t v2 = (uint64_t)v * (uint64_t)v;
        uint64_t v2_q = v2 / (uint64_t)scale;
        k_id += (uint64_t)v;
        if (v > (uint32_t)tau_lo) {
            a_lo += 1u;
        }
        if (v > (uint32_t)tau_hi) {
            a_hi += 1u;
        }
        k_band += (uint64_t)(c_hi - c_lo);
        m2_num += v2;
        m2_per_term += v2_q;
        m4_scaled += (v2_q * v2_q) / (uint64_t)scale;
    }

    out->scale = scale;
    out->n = (uint32_t)n;
    out->a_lo = a_lo;
    out->a_hi = a_hi;
    out->edge_band_count = a_lo - a_hi;
    out->k_id_sum_q = k_id;
    out->k_band_sum_q = k_band;
    out->m2_exact_num = m2_num;
    out->m2_q = m2_num / (uint64_t)scale;
    out->m2_per_term_q = m2_per_term;
    out->m4_scaled_q = m4_scaled;
    out->markov_strict_ok = (tau_lo == 0u)
        ? true
        : (((uint64_t)tau_lo * (uint64_t)a_lo) < k_id);
    return true;
}

/* Theorem 6 integer audit on Q14 pixel coverage field cov_q14[i] in [0, 16384] */
bool gem_vdi_metacog_stencil_aliasing_audit_q14(const uint16_t *cov_q14, size_t n,
                                                uint16_t eps_q14,
                                                gem_vdi_stencil_aliasing_audit_t *out) {
    uint16_t hi_q14;
    uint32_t a_half, a_eps, a_hi, edge_px;
    uint64_t k_id = 0ull, stencil_q14, abs_err, non_edge_px, rhs;
    size_t i;
    if (!cov_q14 || !out || n == 0u || eps_q14 >= 8192u) {
        return false;
    }
    hi_q14 = (uint16_t)(16384u - (uint32_t)eps_q14);
    a_half = gem_vdi_metacog_bitmask_a_tau_u16(cov_q14, n, 8192u, NULL, 0u);
    a_eps = gem_vdi_metacog_bitmask_a_tau_u16(cov_q14, n, eps_q14, NULL, 0u);
    a_hi = gem_vdi_metacog_bitmask_a_tau_u16(cov_q14, n, hi_q14, NULL, 0u);

    for (i = 0u; i < n; ++i) {
        uint32_t c = (uint32_t)cov_q14[i];
        if (c > 16384u) {
            return false;
        }
        k_id += (uint64_t)c;
    }

    stencil_q14 = (uint64_t)a_half * 16384ull;
    abs_err = (stencil_q14 >= k_id)
        ? (stencil_q14 - k_id)
        : (k_id - stencil_q14);
    edge_px = a_eps - a_hi;
    non_edge_px = (uint64_t)n - (uint64_t)edge_px;
    rhs = (8192ull * (uint64_t)edge_px)
        + ((uint64_t)eps_q14 * non_edge_px);

    out->n_pixels = (uint32_t)n;
    out->a_half = a_half;
    out->a_eps = a_eps;
    out->a_one_minus_eps = a_hi;
    out->edge_band_pixels = edge_px;
    out->k_id_q14 = k_id;
    out->abs_area_err_q14 = abs_err;
    out->bound_rhs_q14 = rhs;
    out->theorem6_holds = (abs_err <= rhs);
    return true;
}

#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC pop_options
#endif
