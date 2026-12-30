/*
 * Nuclide Research ||| - Zero-Heap Freestanding C99 SIMD Raster & 1-Bit VDI Ops
 */
#include "dri_scan_raster.h"

/* Precomputed 4x4 Bayer thresholds in x1000 scale: ((bayer + 0.5) * 255.0 / 16.0) * 1000 */
static const uint32_t kBayer4ThreshX1000[4][4] = {
    {   7969u, 135469u,  39844u, 167344u },
    { 199219u,  71719u, 231094u, 103594u },
    {  55781u, 183281u,  23906u, 151406u },
    { 247031u, 119531u, 215156u,  87656u }
};

void dri_vdi_mono1_to_bgra32(
    const uint16_t *mono_words,
    uint32_t *dst_bgra,
    uint32_t width,
    uint32_t height,
    uint32_t fg_bgra,
    uint32_t bg_bgra
) {
    uint32_t wd;
    uint32_t full_words;
    uint32_t rem_px;
    uint32_t y;

    if (!mono_words || !dst_bgra || width == 0u || height == 0u) {
        return;
    }
    wd = (width + 15u) >> 4;
    full_words = width >> 4;
    rem_px = width & 15u;

    for (y = 0u; y < height; ++y) {
        const uint16_t *wrow = mono_words + (size_t)y * (size_t)wd;
        uint32_t *drow = dst_bgra + (size_t)y * (size_t)width;
        uint32_t wx;

        for (wx = 0u; wx < full_words; ++wx) {
            uint16_t w = wrow[wx];
            uint32_t *d = drow + ((size_t)wx << 4);
            if (w == 0u) {
                uint32_t k;
                for (k = 0u; k < 16u; ++k) d[k] = bg_bgra;
            } else if (w == 0xFFFFu) {
                uint32_t k;
                for (k = 0u; k < 16u; ++k) d[k] = fg_bgra;
            } else {
                d[ 0] = (w & 0x8000u) ? fg_bgra : bg_bgra;
                d[ 1] = (w & 0x4000u) ? fg_bgra : bg_bgra;
                d[ 2] = (w & 0x2000u) ? fg_bgra : bg_bgra;
                d[ 3] = (w & 0x1000u) ? fg_bgra : bg_bgra;
                d[ 4] = (w & 0x0800u) ? fg_bgra : bg_bgra;
                d[ 5] = (w & 0x0400u) ? fg_bgra : bg_bgra;
                d[ 6] = (w & 0x0200u) ? fg_bgra : bg_bgra;
                d[ 7] = (w & 0x0100u) ? fg_bgra : bg_bgra;
                d[ 8] = (w & 0x0080u) ? fg_bgra : bg_bgra;
                d[ 9] = (w & 0x0040u) ? fg_bgra : bg_bgra;
                d[10] = (w & 0x0020u) ? fg_bgra : bg_bgra;
                d[11] = (w & 0x0010u) ? fg_bgra : bg_bgra;
                d[12] = (w & 0x0008u) ? fg_bgra : bg_bgra;
                d[13] = (w & 0x0004u) ? fg_bgra : bg_bgra;
                d[14] = (w & 0x0002u) ? fg_bgra : bg_bgra;
                d[15] = (w & 0x0001u) ? fg_bgra : bg_bgra;
            }
        }
        if (rem_px > 0u) {
            uint16_t w = wrow[full_words];
            uint32_t *d = drow + ((size_t)full_words << 4);
            uint32_t b;
            for (b = 0u; b < rem_px; ++b) {
                d[b] = (w & (uint16_t)(0x8000u >> b)) ? fg_bgra : bg_bgra;
            }
        }
    }
}

void dri_scan_rgba_to_bgra32(
    const uint8_t *src_rgba,
    uint8_t *dst_bgra,
    uint32_t n_pixels
) {
    uint32_t i;
    if (!src_rgba || !dst_bgra) {
        return;
    }
    for (i = 0u; i < n_pixels; ++i) {
        size_t o = (size_t)i << 2;
        uint32_t r = src_rgba[o + 0u];
        uint32_t g = src_rgba[o + 1u];
        uint32_t b = src_rgba[o + 2u];
        uint32_t a = src_rgba[o + 3u];
        if (a == 255u) {
            dst_bgra[o + 0u] = (uint8_t)b;
            dst_bgra[o + 1u] = (uint8_t)g;
            dst_bgra[o + 2u] = (uint8_t)r;
            dst_bgra[o + 3u] = 255u;
        } else if (a == 0u) {
            dst_bgra[o + 0u] = 0u;
            dst_bgra[o + 1u] = 0u;
            dst_bgra[o + 2u] = 0u;
            dst_bgra[o + 3u] = 0u;
        } else {
            dst_bgra[o + 0u] = (uint8_t)((b * a + 127u) / 255u);
            dst_bgra[o + 1u] = (uint8_t)((g * a + 127u) / 255u);
            dst_bgra[o + 2u] = (uint8_t)((r * a + 127u) / 255u);
            dst_bgra[o + 3u] = (uint8_t)a;
        }
    }
}

void dri_scan_grayscale_rgba(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t n_pixels
) {
    uint32_t i;
    if (!src_rgba || !dst_rgba) {
        return;
    }
    for (i = 0u; i < n_pixels; ++i) {
        size_t o = (size_t)i << 2;
        uint32_t lum = (299u * (uint32_t)src_rgba[o + 0u]
                      + 587u * (uint32_t)src_rgba[o + 1u]
                      + 114u * (uint32_t)src_rgba[o + 2u]
                      + 500u) / 1000u;
        uint8_t g = (uint8_t)(lum > 255u ? 255u : lum);
        dst_rgba[o + 0u] = g;
        dst_rgba[o + 1u] = g;
        dst_rgba[o + 2u] = g;
        dst_rgba[o + 3u] = src_rgba[o + 3u];
    }
}

void dri_scan_dither_threshold(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t n_pixels,
    uint32_t thresh_x1000
) {
    uint32_t i;
    if (!src_rgba || !dst_rgba) {
        return;
    }
    for (i = 0u; i < n_pixels; ++i) {
        size_t o = (size_t)i << 2;
        uint32_t lum = 299u * (uint32_t)src_rgba[o + 0u]
                     + 587u * (uint32_t)src_rgba[o + 1u]
                     + 114u * (uint32_t)src_rgba[o + 2u];
        uint8_t v = (lum >= thresh_x1000) ? 255u : 0u;
        dst_rgba[o + 0u] = v;
        dst_rgba[o + 1u] = v;
        dst_rgba[o + 2u] = v;
        dst_rgba[o + 3u] = 255u;
    }
}

void dri_scan_dither_bayer4(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t width,
    uint32_t height
) {
    uint32_t y;
    if (!src_rgba || !dst_rgba || width == 0u || height == 0u) {
        return;
    }
    for (y = 0u; y < height; ++y) {
        const uint32_t *brow = kBayer4ThreshX1000[y & 3u];
        size_t row_off = (size_t)y * (size_t)width;
        uint32_t x;
        for (x = 0u; x < width; ++x) {
            size_t o = (row_off + (size_t)x) << 2;
            uint32_t lum = 299u * (uint32_t)src_rgba[o + 0u]
                         + 587u * (uint32_t)src_rgba[o + 1u]
                         + 114u * (uint32_t)src_rgba[o + 2u];
            uint8_t v = (lum >= brow[x & 3u]) ? 255u : 0u;
            dst_rgba[o + 0u] = v;
            dst_rgba[o + 1u] = v;
            dst_rgba[o + 2u] = v;
            dst_rgba[o + 3u] = 255u;
        }
    }
}

int dri_scan_dither_floyd_steinberg(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t width,
    uint32_t height,
    int32_t *err_buf,
    uint32_t err_buf_len
) {
    uint32_t stride;
    int32_t *cur_err;
    int32_t *nxt_err;
    uint32_t i;
    uint32_t y;

    if (!src_rgba || !dst_rgba || !err_buf || width == 0u || height == 0u) {
        return -1;
    }
    stride = width + 2u;
    if (err_buf_len < stride * 2u) {
        return -1;
    }
    for (i = 0u; i < stride * 2u; ++i) {
        err_buf[i] = 0;
    }
    cur_err = err_buf;
    nxt_err = err_buf + stride;

    /* Fixed-point Q4 luma (x16): 128.0 -> 2048, 255.0 -> 4080. */
    for (y = 0u; y < height; ++y) {
        size_t row_off = (size_t)y * (size_t)width;
        int32_t right_err = 0;
        uint32_t x;
        int32_t *tmp;

        for (x = 0u; x < width; ++x) {
            size_t o = (row_off + (size_t)x) << 2;
            int32_t lum_q4 = (int32_t)((
                (299u * (uint32_t)src_rgba[o + 0u]
               + 587u * (uint32_t)src_rgba[o + 1u]
               + 114u * (uint32_t)src_rgba[o + 2u]) * 16u + 500u) / 1000u);
            int32_t val = lum_q4 + cur_err[x + 1u] + right_err;
            int32_t err;
            uint8_t v;

            if (val >= 2048) {
                v = 255u;
                err = val - 4080;
            } else {
                v = 0u;
                err = val;
            }
            dst_rgba[o + 0u] = v;
            dst_rgba[o + 1u] = v;
            dst_rgba[o + 2u] = v;
            dst_rgba[o + 3u] = 255u;

            right_err = (err * 7) / 16;
            nxt_err[x + 0u] += (err * 3) / 16;
            nxt_err[x + 1u] += (err * 5) / 16;
            nxt_err[x + 2u] += err / 16;
            cur_err[x + 1u] = 0;
        }
        cur_err[0u] = 0;
        cur_err[width + 1u] = 0;
        tmp = cur_err;
        cur_err = nxt_err;
        nxt_err = tmp;
    }
    return 0;
}

void dri_scan_rotate90_cw(
    const uint32_t *src_px,
    uint32_t *dst_px,
    uint32_t width,
    uint32_t height
) {
    uint32_t by;
    uint32_t bx;
    if (!src_px || !dst_px || width == 0u || height == 0u) {
        return;
    }
    for (by = 0u; by < height; by += 16u) {
        uint32_t y_end = (by + 16u < height) ? (by + 16u) : height;
        for (bx = 0u; bx < width; bx += 16u) {
            uint32_t x_end = (bx + 16u < width) ? (bx + 16u) : width;
            uint32_t y;
            for (y = by; y < y_end; ++y) {
                uint32_t nx = height - 1u - y;
                const uint32_t *srow = src_px + (size_t)y * (size_t)width;
                uint32_t x;
                for (x = bx; x < x_end; ++x) {
                    dst_px[(size_t)x * (size_t)height + (size_t)nx] = srow[x];
                }
            }
        }
    }
}

void dri_scan_flip_h(
    const uint32_t *src_px,
    uint32_t *dst_px,
    uint32_t width,
    uint32_t height
) {
    uint32_t y;
    if (!src_px || !dst_px || width == 0u || height == 0u) {
        return;
    }
    for (y = 0u; y < height; ++y) {
        const uint32_t *srow = src_px + (size_t)y * (size_t)width;
        uint32_t *drow = dst_px + (size_t)y * (size_t)width;
        uint32_t x;
        for (x = 0u; x < width; ++x) {
            drow[width - 1u - x] = srow[x];
        }
    }
}

static uint8_t _paeth_u8(int a, int b, int c) {
    int p = a + b - c;
    int pa = p - a;
    int pb = p - b;
    int pc = p - c;
    if (pa < 0) pa = -pa;
    if (pb < 0) pb = -pb;
    if (pc < 0) pc = -pc;
    if (pa <= pb && pa <= pc) return (uint8_t)a;
    if (pb <= pc) return (uint8_t)b;
    return (uint8_t)c;
}

int dri_scan_png_unfilter(
    const uint8_t *filtered,
    uint8_t *recon,
    uint32_t width,
    uint32_t height,
    uint32_t bpp
) {
    size_t stride;
    uint32_t y;
    if (!filtered || !recon || width == 0u || height == 0u || bpp == 0u || bpp > 8u) {
        return -1;
    }
    stride = (size_t)width * (size_t)bpp;
    for (y = 0u; y < height; ++y) {
        const uint8_t *srow = filtered + (size_t)y * (stride + 1u);
        uint8_t filt = srow[0];
        const uint8_t *src = srow + 1u;
        uint8_t *dst = recon + (size_t)y * stride;
        const uint8_t *prev = (y > 0u) ? (dst - stride) : (const uint8_t *)0;
        size_t i;

        if (filt == 0u) {
            for (i = 0u; i < stride; ++i) dst[i] = src[i];
        } else if (filt == 1u) {
            for (i = 0u; i < bpp; ++i) dst[i] = src[i];
            for (i = bpp; i < stride; ++i) dst[i] = (uint8_t)(src[i] + dst[i - bpp]);
        } else if (filt == 2u) {
            if (!prev) {
                for (i = 0u; i < stride; ++i) dst[i] = src[i];
            } else {
                for (i = 0u; i < stride; ++i) dst[i] = (uint8_t)(src[i] + prev[i]);
            }
        } else if (filt == 3u) {
            for (i = 0u; i < stride; ++i) {
                uint32_t a = (i >= bpp) ? (uint32_t)dst[i - bpp] : 0u;
                uint32_t b = prev ? (uint32_t)prev[i] : 0u;
                dst[i] = (uint8_t)(src[i] + ((a + b) >> 1));
            }
        } else if (filt == 4u) {
            for (i = 0u; i < stride; ++i) {
                int a = (i >= bpp) ? (int)dst[i - bpp] : 0;
                int b = prev ? (int)prev[i] : 0;
                int c = (prev && i >= bpp) ? (int)prev[i - bpp] : 0;
                dst[i] = (uint8_t)(src[i] + _paeth_u8(a, b, c));
            }
        } else {
            return -1;
        }
    }
    return 0;
}
