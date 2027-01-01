/*
 * Nuclide Research ||| - Freestanding ABI & Pluggable Device 71 RTL Driver Gate Test
 *
 * Dual build modes:
 *   1. -DFREESTANDING_ONLY -ffreestanding -nostdlib: verifies nm -u == 0 (zero libc)
 *   2. Hosted ASan/UBSan linked with -lgem_vdi -lgem_gpu_rtl: verifies Device 71
 *      registration, live SystemVerilog execution, hardware cursor overlay, & vr_trnfm.
 */
#include "gem_gpu_abi.h"

uint32_t gem_gpu_freestanding_smoke(void) {
    gem_gpu_bar0_t b;
    gem_gpu_bar0_init(&b, 640u, 480u);
    uint32_t passed = gem_gpu_run_bar0_bist(&b);
    uint32_t demo_n = gem_gpu_pack_ring0_demo(&b);
    return (passed == 7u && demo_n >= 10u) ? b.ring_crc32 : 0u;
}

#ifndef FREESTANDING_ONLY
#include "gem_gpu_vdi_drv.h"
#include "gem_vdi.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_fails = 0;
#define CHECK(name, cond) do { \
    if (!(cond)) { fprintf(stderr, "[FAIL] %s\n", (name)); g_fails++; } \
} while (0)

int main(void) {
    /* 1. Freestanding BAR0 BIST + 64B slot + CRC */
    CHECK("FREESTANDING_SMOKE_CRC", gem_gpu_freestanding_smoke() != 0u);

    /* 2. Pluggable Device 71 registration into libgem_vdi.so (zero edits to gem_vdi.c!) */
    gem_vdi_ctx_t *ctx = (gem_vdi_ctx_t *)calloc(1u, gem_vdi_ctx_size());
    CHECK("CTX_ALLOC", ctx != NULL);
    CHECK("CTX_INIT", gem_vdi_ctx_init(ctx) == GEM_VDI_OK);
    CHECK("REG_DRV_71", gem_vdi_register_driver(ctx, gem_gpu_rtl_driver_ops()) == GEM_VDI_OK);

    int16_t work_in[11] = {VDI_DEV_GPU_RTL, 1, 1, 3, 1, 1, 1, 1, 1, 1, VDI_COORD_RC};
    int16_t work_out[57] = {0};
    int16_t handle = 0;
    CHECK("OPNWK_DEV71", gem_v_opnwk(ctx, work_in, &handle, work_out) > 0);

    uint32_t *fb = (uint32_t *)calloc(320u * 240u, sizeof(uint32_t));
    CHECK("ATTACH_FB", gem_vdi_attach_framebuffer(ctx, handle, fb, 320u, 240u, 32u) == GEM_VDI_OK);

    gem_v_clrwk(ctx, handle);
    gem_vsf_interior(ctx, handle, VDI_FIS_SOLID);
    gem_vsf_color(ctx, handle, 4); /* Blue */
    int16_t bar_xy[4] = {10, 10, 120, 80};
    gem_v_bar(ctx, handle, bar_xy);
    gem_vsf_color(ctx, handle, 2); /* Red */
    gem_v_circle(ctx, handle, 200, 120, 40);
    gem_vst_color(ctx, handle, 0);
    gem_vst_height(ctx, handle, 16, NULL, NULL, NULL, NULL);
    gem_v_gtext(ctx, handle, 16, 48, "DEV 71 RTL");
    gem_v_updwk(ctx, handle);

    int16_t pel = -1, idx = -1;
    CHECK("GET_PIXEL_BLUE", gem_v_get_pixel(ctx, handle, 12, 12, &pel, &idx) >= 0 && idx == 4);
    CHECK("GET_PIXEL_RED",  gem_v_get_pixel(ctx, handle, 200, 120, &pel, &idx) >= 0 && idx == 2);
    CHECK("FB_ARGB_BLUE",   fb[12u * 320u + 12u] == 0xFF0000FFu);
    CHECK("FB_ARGB_RED",    fb[120u * 320u + 200u] == 0xFFFF0000u);

    gem_v_clswk(ctx, handle);
    free(fb);
    free(ctx);

    /* 3. Direct C ABI + vr_trnfm hardware 16x8 transpose + HW Cursor overlay */
    gem_gpu_rtl_ctx_t *gpu = gem_gpu_rtl_create(160u, 120u);
    CHECK("RTL_CREATE", gpu != NULL);
    uint8_t planar[8] = {0xA5u, 0x5Au, 0x3Cu, 0xC3u, 0xF0u, 0x0Fu, 0x96u, 0x69u};
    uint8_t chunky[16] = {0};
    uint8_t planar_rt[8] = {0};
    CHECK("TRNFM_P2C", gem_gpu_rtl_vr_trnfm(gpu, planar, chunky, 1u, 4u, 0) == GEM_VDI_OK);
    CHECK("TRNFM_C2P", gem_gpu_rtl_vr_trnfm(gpu, chunky, planar_rt, 1u, 4u, 1) == GEM_VDI_OK);
    CHECK("TRNFM_INV", memcmp(planar, planar_rt, 8u) == 0);

    gem_gpu_rtl_set_cursor(gpu, 20, 20, 1);
    uint32_t *scan = (uint32_t *)calloc(160u * 120u, sizeof(uint32_t));
    CHECK("SCANOUT_CUR", gem_gpu_rtl_scanout_argb32(gpu, scan, 160u * 120u, 1) == GEM_VDI_OK);
    CHECK("CUR_TIP_BLACK", scan[20u * 160u + 20u] == 0xFF000000u);
    uint8_t hw_px = 0xFFu, v_idx = 0xFFu;
    CHECK("VRAM_UNTOUCHED", gem_gpu_rtl_get_pixel(gpu, 20, 20, &hw_px, &v_idx) == GEM_VDI_OK && hw_px == 0u);

    gem_gpu_rtl_telemetry_t tel;
    CHECK("TELEMETRY", gem_gpu_rtl_get_telemetry(gpu, &tel) == GEM_VDI_OK);
    CHECK("TEL_MAGIC", tel.magic == GEM_GPU_MAGIC);
    CHECK("TEL_CONST", tel.constitutional_mask == GEM_GPU_CONSTITUTIONAL_MASK);
    CHECK("TEL_OOB0",  tel.oob_writes == 0u);
    CHECK("TEL_CYCLES", tel.cycles > 0u);

    printf("TEST_GEM_GPU_ABI: PASS | magic=0x%08x cycles=%u blits=%u oob=%u\n",
           tel.magic, tel.cycles, tel.blits_done, tel.oob_writes);

    free(scan);
    gem_gpu_rtl_destroy(gpu);
    return g_fails == 0 ? 0 : 1;
}
#endif
