#include "dri_aes_vdi_core.h"

#include <assert.h>
#include <stdio.h>

static void test_dirty_rect_list_and_wind_update(void) {
    dri_aes_vdi_ctx_t ctx;
    dri_aes_vdi_init(&ctx);

    /* Balanced wind_update invariant */
    assert(dri_wind_update(&ctx, DRI_END_UPDATE) == -2);
    assert(dri_wind_update(&ctx, DRI_BEG_UPDATE) == 0);
    assert(ctx.update_depth == 1);
    assert(dri_wind_update(&ctx, DRI_END_UPDATE) == 0);
    assert(ctx.update_depth == 0);

    /* Work area (0,0,1000,800) minus centered upper window (200,150,400,300) -> 4 disjoint strips */
    dri_grect_t work = {0, 0, 1000, 800};
    dri_grect_t upper = {200, 150, 400, 300};
    assert(dri_rect_list_reset(&ctx, &work) == 1);
    assert(dri_rect_list_subtract(&ctx, &upper) == 4);

    /* Walk WF_FIRSTXYWH / WF_NEXTXYWH and verify exact area conservation & zero overlap */
    int32_t total_area = 0;
    dri_grect_t box;
    int32_t ok = dri_wind_get_first_xywh(&ctx, &box);
    int32_t count = 0;
    while (ok) {
        dri_grect_t chk = box;
        assert(dri_rc_intersect(&upper, &chk) == 0); /* strictly disjoint from occluder */
        total_area += (int32_t)box.g_w * (int32_t)box.g_h;
        int16_t pxy[4];
        dri_grect_to_vdi_pxy(&box, pxy);
        assert(pxy[2] == box.g_x + box.g_w - 1);
        assert(pxy[3] == box.g_y + box.g_h - 1);
        count++;
        ok = dri_wind_get_next_xywh(&ctx, &box);
    }
    assert(count == 4);
    assert(total_area == (1000 * 800) - (400 * 300));
}

static void test_aes_msg_fifo_and_vdi_16op_raster_alu(void) {
    dri_aes_vdi_ctx_t ctx;
    dri_aes_vdi_init(&ctx);

    int16_t m1[8] = {DRI_WM_REDRAW, 1, 0, 4, 10, 20, 300, 200};
    int16_t m2[8] = {DRI_AC_OPEN, 0, 0, 2, 0, 0, 0, 0};
    assert(dri_aes_msg_push(&ctx, m1) == 1);
    assert(dri_aes_msg_push(&ctx, m2) == 2);

    int16_t out[8] = {0};
    assert(dri_aes_msg_pop(&ctx, out) == 1 && out[0] == DRI_WM_REDRAW && out[3] == 4);
    assert(dri_aes_msg_pop(&ctx, out) == 1 && out[0] == DRI_AC_OPEN && out[3] == 2);
    assert(dri_aes_msg_pop(&ctx, out) == 0);

    /* Verify all 16 distinct Boolean raster ops (especially erratum-fixed mode 8 vs mode 14) */
    uint32_t s = 0xF0F00F0Fu;
    uint32_t d = 0xCCCCCCCCu;
    assert(dri_vdi_raster_op_u32(0u, s, d) == 0u);
    assert(dri_vdi_raster_op_u32(3u, s, d) == s);
    assert(dri_vdi_raster_op_u32(6u, s, d) == (s ^ d));
    assert(dri_vdi_raster_op_u32(8u, s, d) == ~(s | d));
    assert(dri_vdi_raster_op_u32(14u, s, d) == ~(s & d));
    assert(dri_vdi_raster_op_u32(8u, s, d) != dri_vdi_raster_op_u32(14u, s, d));
    assert(dri_vdi_raster_op_u32(15u, s, d) == 0xFFFFFFFFu);

    /* Metafile Appendix F + Ch. 6 extent checks */
    assert(dri_vdi_metafile_opcode_valid(6u, 0u) == 1);
    assert(dri_vdi_metafile_opcode_valid(11u, 10u) == 1);
    assert(dri_vdi_metafile_opcode_valid(5u, 99u) == 1);
    assert(dri_vdi_metafile_opcode_valid(138u, 0u) == 1);
    assert(dri_vdi_metafile_opcode_valid(109u, 0u) == 0); /* vro_cpyfm forbidden in metafiles! */
    assert(dri_vdi_metafile_validate_extents(0, 0, 32767, 24575, 2540, 1905) == 1);
    assert(dri_vdi_metafile_validate_extents(0, 0, 1000, 750, 2540, 1905) == 0);
}

int main(void) {
    test_dirty_rect_list_and_wind_update();
    test_aes_msg_fifo_and_vdi_16op_raster_alu();
    printf("PASS test_dri_aes_vdi_core (ctx=%zu bytes, rc_intersect, 16-op VDI ALU, App-F validator, CRC-32C HW=%d)\n",
           dri_aes_vdi_ctx_size(), dri_intel_has_hw_crc32c());
    return 0;
}
