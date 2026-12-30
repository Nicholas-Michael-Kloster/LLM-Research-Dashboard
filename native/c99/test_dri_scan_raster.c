#include "dri_scan_raster.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    /* 1. 1-bit VDI mono -> BGRA32 (MSB=pixel 0) */
    uint16_t mono[2] = { 0x8001u, 0xAAAAu };
    uint32_t bgra[32];
    const uint32_t fg = 0xFF14181Cu;
    const uint32_t bg = 0xFFFBFBFBu;
    dri_vdi_mono1_to_bgra32(mono, bgra, 16, 2, fg, bg);
    assert(bgra[0] == fg && bgra[1] == bg && bgra[15] == fg);
    assert(bgra[16] == fg && bgra[17] == bg && bgra[30] == fg && bgra[31] == bg);

    /* 2. RGBA -> premultiplied BGRA32 */
    uint8_t rgba[8] = { 200, 100, 50, 255, 200, 100, 50, 128 };
    uint8_t out_bgra[8];
    dri_scan_rgba_to_bgra32(rgba, out_bgra, 2);
    assert(out_bgra[0] == 50 && out_bgra[1] == 100 && out_bgra[2] == 200 && out_bgra[3] == 255);
    assert(out_bgra[4] == 25 && out_bgra[5] == 50 && out_bgra[6] == 100 && out_bgra[7] == 128);

    /* 3. Grayscale + Threshold + Bayer4 + Floyd-Steinberg */
    uint8_t img[16 * 16 * 4];
    uint8_t out[16 * 16 * 4];
    int32_t err[2 * (16 + 2)];
    for (int i = 0; i < 16 * 16; ++i) {
        img[i * 4 + 0] = (uint8_t)i;
        img[i * 4 + 1] = (uint8_t)i;
        img[i * 4 + 2] = (uint8_t)i;
        img[i * 4 + 3] = 255u;
    }
    dri_scan_grayscale_rgba(img, out, 256);
    assert(out[0] == 0 && out[128 * 4] == 128 && out[255 * 4] == 255);
    dri_scan_dither_threshold(img, out, 256, 128000u);
    assert(out[0] == 0 && out[127 * 4] == 0 && out[128 * 4] == 255);
    dri_scan_dither_bayer4(img, out, 16, 16);
    assert(out[0] == 0 && out[255 * 4] == 255);
    assert(dri_scan_dither_floyd_steinberg(img, out, 16, 16, err, 2 * 18) == 0);
    assert(out[0] == 0 && out[255 * 4] == 255);

    /* 4. Rotate90 CW + FlipH */
    uint32_t src2x3[6] = { 1, 2, 3, 4, 5, 6 };
    uint32_t rot3x2[6];
    dri_scan_rotate90_cw(src2x3, rot3x2, 2, 3);
    /* (0,0)->(2,0)=1, (1,0)->(2,1)=2, (0,2)->(0,0)=5 */
    assert(rot3x2[0] == 5 && rot3x2[2] == 1 && rot3x2[3] == 6 && rot3x2[5] == 2);
    uint32_t flp[6];
    dri_scan_flip_h(src2x3, flp, 2, 3);
    assert(flp[0] == 2 && flp[1] == 1 && flp[4] == 6 && flp[5] == 5);

    /* 5. PNG unfilter (Sub + Up) */
    uint8_t filt[2 * (1 + 8)];
    uint8_t recon[16];
    memset(filt, 0, sizeof(filt));
    filt[0] = 1; /* Sub */
    filt[1] = 10; filt[5] = 5; /* px0.r=10, px1.r=15 */
    filt[9] = 2; /* Up */
    filt[10] = 3; filt[14] = 4; /* row1 px0.r=13, px1.r=19 */
    assert(dri_scan_png_unfilter(filt, recon, 2, 2, 4) == 0);
    assert(recon[0] == 10 && recon[4] == 15 && recon[8] == 13 && recon[12] == 19);

    printf("DRI_SCAN_RASTER_C99_PASS\n");
    return 0;
}
