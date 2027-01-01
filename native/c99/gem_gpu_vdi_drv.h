/*
 * Nuclide Research ||| - GEM-G1 Live Verilated SystemVerilog GPU Pluggable VDI Driver
 *
 * Registers Device ID 71..79 (VDI_DEV_GPU_RTL = 71) directly into libgem_vdi.so via:
 *   gem_vdi_register_driver(&ctx, gem_gpu_rtl_driver_ops());
 * with zero modifications to gem_vdi.c, AND provides a direct C ABI for Python/GTK3.
 */
#ifndef NUCLIDE_GEM_GPU_VDI_DRV_H
#define NUCLIDE_GEM_GPU_VDI_DRV_H

#include "gem_gpu_abi.h"
#include "gem_vdi.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define VDI_DEV_GPU_RTL 71

typedef struct gem_gpu_rtl_ctx gem_gpu_rtl_ctx_t;

typedef struct gem_gpu_rtl_telemetry {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t constitutional_mask;
    uint32_t width;
    uint32_t height;
    uint32_t cycles;
    uint32_t cmds_retired;
    uint32_t pixels_written;
    uint32_t spans_emitted;
    uint32_t clipped_rejects;
    uint32_t blits_done;
    uint32_t oob_writes;
    uint32_t cursor_x;
    uint32_t cursor_y;
    uint32_t cursor_visible;
} gem_gpu_rtl_telemetry_t;

/* Pluggable libgem_vdi.so driver vtable (Device ID 71..79) */
const gem_vdi_driver_ops_t *gem_gpu_rtl_driver_ops(void);

/* Direct C ABI for Python ctypes (src/caustic/gem_gpu_rtl.py) & C99 tests */
gem_gpu_rtl_ctx_t *gem_gpu_rtl_create(uint16_t width, uint16_t height);
void               gem_gpu_rtl_destroy(gem_gpu_rtl_ctx_t *gpu);
void               gem_gpu_rtl_reset(gem_gpu_rtl_ctx_t *gpu);

uint32_t           gem_gpu_rtl_mmio_read(gem_gpu_rtl_ctx_t *gpu, uint16_t addr);
void               gem_gpu_rtl_mmio_write(gem_gpu_rtl_ctx_t *gpu, uint16_t addr, uint32_t val);

int32_t            gem_gpu_rtl_submit_slot(gem_gpu_rtl_ctx_t *gpu, const gem_gpu_cmd_slot_t *slot,
                                           int big_endian);
int32_t            gem_gpu_rtl_exec_slots(gem_gpu_rtl_ctx_t *gpu, const gem_gpu_cmd_slot_t *slots,
                                          size_t count);
int32_t            gem_gpu_rtl_wait_idle(gem_gpu_rtl_ctx_t *gpu, uint32_t max_cycles);

/* Hardware .GEM v400 Metafile Display-List DMA replay directly on Verilated RTL */
int32_t            gem_gpu_rtl_replay_metafile(gem_gpu_rtl_ctx_t *gpu, const uint8_t *meta_bytes,
                                               size_t meta_len, int scale_to_canvas);

/* Hardware 16x16 scanout cursor overlay (leaves VRAM untouched!) */
void               gem_gpu_rtl_set_cursor(gem_gpu_rtl_ctx_t *gpu, int16_t x, int16_t y, int visible);

/* Hardware 16-rect AES window scissor list */
int32_t            gem_gpu_rtl_set_clip_list(gem_gpu_rtl_ctx_t *gpu, const int16_t *rects_xyxy,
                                             uint16_t rect_count);

/* Hardware 16x8 bit-matrix planar <-> chunky transpose DMA (vr_trnfm) */
int32_t            gem_gpu_rtl_vr_trnfm(gem_gpu_rtl_ctx_t *gpu, const uint8_t *src, uint8_t *dst,
                                        uint16_t tiles, uint8_t nplanes, int chunky_to_planar);

/* Scanout through hardware CRTC + 16x16 HW Cursor + 256x24 CLUT RAMDAC to ARGB32 */
int32_t            gem_gpu_rtl_scanout_argb32(gem_gpu_rtl_ctx_t *gpu, uint32_t *out_argb,
                                              size_t pixel_cap, int include_cursor);

/* Readback live VRAM pixel (hw_px & VDI color index) */
int32_t            gem_gpu_rtl_get_pixel(gem_gpu_rtl_ctx_t *gpu, int16_t x, int16_t y,
                                         uint8_t *out_hw_px, uint8_t *out_vdi_idx);

/* Query live silicon telemetry counters & constitutional invariants */
int32_t            gem_gpu_rtl_get_telemetry(gem_gpu_rtl_ctx_t *gpu, gem_gpu_rtl_telemetry_t *out);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_GPU_VDI_DRV_H */
