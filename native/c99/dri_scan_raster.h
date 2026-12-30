/*
 * Nuclide Research ||| - Zero-Heap Freestanding C99 SIMD Raster & 1-Bit VDI Ops
 *
 * Strict freestanding C99 (zero libc, zero heap, nm -u == 0) raster kernels
 * accelerating GEM VDI 1-bit monochrome-to-Cairo blitting, GEM Scan Studio
 * RGBA->BGRA premultiply, ITU-R BT.601 grayscale, threshold/Bayer4/Floyd-Steinberg
 * 1-bit dithering, cache-blocked 90-degree rotation, horizontal flip, and PNG
 * scanline unfiltering.
 *
 * Constitutional Axiom:
 *   measurement != evidence != belief update != action
 */
#ifndef DRI_SCAN_RASTER_H
#define DRI_SCAN_RASTER_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Expand big-endian-bit 16-bit GEM VDI monochrome plane to Cairo ARGB32 (BGRA). */
void dri_vdi_mono1_to_bgra32(
    const uint16_t *mono_words,
    uint32_t *dst_bgra,
    uint32_t width,
    uint32_t height,
    uint32_t fg_bgra,
    uint32_t bg_bgra
);

/* Convert packed RGBA8888 to Cairo premultiplied BGRA8888. */
void dri_scan_rgba_to_bgra32(
    const uint8_t *src_rgba,
    uint8_t *dst_bgra,
    uint32_t n_pixels
);

/* Convert RGBA8888 to ITU-R BT.601 grayscale RGBA8888 preserving alpha. */
void dri_scan_grayscale_rgba(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t n_pixels
);

/* 1-bit threshold dither (thresh_x1000 default 128000 for 128.0). */
void dri_scan_dither_threshold(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t n_pixels,
    uint32_t thresh_x1000
);

/* 1-bit 4x4 ordered Bayer dither for Atari SM124 monochrome output. */
void dri_scan_dither_bayer4(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t width,
    uint32_t height
);

/*
 * Zero-heap 1-bit Floyd-Steinberg error-diffusion dither.
 * Caller supplies err_buf of at least 2 * (width + 2) int32_t entries.
 * Returns 0 on success, -1 if err_buf_len is insufficient.
 */
int dri_scan_dither_floyd_steinberg(
    const uint8_t *src_rgba,
    uint8_t *dst_rgba,
    uint32_t width,
    uint32_t height,
    int32_t *err_buf,
    uint32_t err_buf_len
);

/* Cache-blocked 90-degree clockwise rotation of packed 32-bit pixels. */
void dri_scan_rotate90_cw(
    const uint32_t *src_px,
    uint32_t *dst_px,
    uint32_t width,
    uint32_t height
);

/* Horizontal mirror of packed 32-bit pixels. */
void dri_scan_flip_h(
    const uint32_t *src_px,
    uint32_t *dst_px,
    uint32_t width,
    uint32_t height
);

/*
 * In-place/out-of-place PNG scanline unfilter (filters 0..4: None/Sub/Up/Avg/Paeth).
 * filtered has height * (1 + width * bpp) bytes; recon has height * width * bpp bytes.
 * Returns 0 on success, -1 on unsupported filter byte.
 */
int dri_scan_png_unfilter(
    const uint8_t *filtered,
    uint8_t *recon,
    uint32_t width,
    uint32_t height,
    uint32_t bpp
);

#ifdef __cplusplus
}
#endif

#endif /* DRI_SCAN_RASTER_H */
