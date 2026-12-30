#ifndef ZOE_DRI_AES_VDI_CORE_H
#define ZOE_DRI_AES_VDI_CORE_H

/*
 * Zero-Heap Freestanding C99 Balma & Fitler (1986) AES + VDI Geometry Kernel.
 *
 * Clean-room C99 specification core supporting Phases 1 & 2 of the Unified GEM OS:
 *   1. AES Dirty-Rectangle Algebra (Ch. 2 pp. 56-58, 268):
 *      - Exact rc_intersect(GRECT, GRECT), grect_to_vdi_pxy(), and non-overlapping
 *        rectangle-list subtraction (WF_FIRSTXYWH / WF_NEXTXYWH walk).
 *      - Balanced wind_update(BEG_UPDATE / END_UPDATE) lock-depth verifier.
 *   2. AES Single-Loop Event Bus (evnt_multi mask + 16-byte msg[8] FIFO pipe)
 *      matching canonical GEMBIND.H opcodes (MN_SELECTED=10, WM_REDRAW=20..
 *      WM_NEWTOP=29, AC_OPEN=40, AC_CLOSE=41).
 *   3. VDI 16-Op Raster Bit-Plane Logic ALU (vro_cpyfm modes 0..15, Table 3.16
 *      with erratum-corrected mode 8 = ~(S|D)) + 4 vswr_mode writing modes.
 *   4. Appendix F Metafile Opcode Validator (40 canonical metafile functions +
 *      Ch. 6 vm_pagesize/vm_coords world-extent > 0.1mm page invariant) +
 *      hardware SSE4.2 Castagnoli CRC-32C seal via dri_intel_ops.h.
 *
 * Constitutional invariants enforced: advisory_only=1, clinical_action_authorized=0,
 * cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 * zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_intel_ops.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* AES evnt_multi flags (Balma & Fitler Ch. 2) */
#define DRI_MU_KEYBD   0x0001u
#define DRI_MU_BUTTON  0x0002u
#define DRI_MU_M1      0x0004u
#define DRI_MU_M2      0x0008u
#define DRI_MU_MESAG   0x0010u
#define DRI_MU_TIMER   0x0020u

/* AES canonical message IDs (GEMBIND.H App. D) */
#define DRI_MN_SELECTED 10
#define DRI_WM_REDRAW   20
#define DRI_WM_TOPPED   21
#define DRI_WM_CLOSED   22
#define DRI_WM_FULLED   23
#define DRI_WM_ARROWED  24
#define DRI_WM_HSLID    25
#define DRI_WM_VSLID    26
#define DRI_WM_SIZED    27
#define DRI_WM_MOVED    28
#define DRI_WM_NEWTOP   29
#define DRI_AC_OPEN     40
#define DRI_AC_CLOSE    41

/* AES wind_update modes */
#define DRI_END_UPDATE  0
#define DRI_BEG_UPDATE  1
#define DRI_END_MCTRL   2
#define DRI_BEG_MCTRL   3

/* VDI writing modes (vswr_mode) */
#define DRI_MD_REPLACE  1
#define DRI_MD_TRANS    2
#define DRI_MD_XOR      3
#define DRI_MD_ERASE    4

#define DRI_AES_MSG_FIFO_CAP 32u
#define DRI_AES_RECT_CAP     64u

typedef struct {
    int16_t g_x;
    int16_t g_y;
    int16_t g_w;
    int16_t g_h;
} dri_grect_t;

typedef struct {
    int16_t msg[8];
} dri_aes_msg_t;

typedef struct {
    uint32_t       tick;
    int32_t        update_depth;
    int32_t        mctrl_depth;
    uint32_t       msg_head;
    uint32_t       msg_tail;
    uint32_t       msg_dropped;
    dri_aes_msg_t  msg_fifo[DRI_AES_MSG_FIFO_CAP];
    uint32_t       rect_count;
    uint32_t       rect_cursor;
    dri_grect_t    rects[DRI_AES_RECT_CAP];
    uint32_t       last_crc32c;
} dri_aes_vdi_ctx_t;

/* Context lifecycle */
size_t   dri_aes_vdi_ctx_size(void);
void     dri_aes_vdi_init(dri_aes_vdi_ctx_t *ctx);

/* Exact Balma & Fitler p. 268 rc_intersect & AES->VDI inclusive pxy conversion */
int32_t  dri_rc_intersect(const dri_grect_t *src, dri_grect_t *dst_inout);
void     dri_grect_to_vdi_pxy(const dri_grect_t *r, int16_t pxy_out[4]);

/* Balanced wind_update(BEG_UPDATE / END_UPDATE / BEG_MCTRL / END_MCTRL) guard */
int32_t  dri_wind_update(dri_aes_vdi_ctx_t *ctx, int32_t mode);

/* Dirty-rectangle list construction via occlusion subtraction (WF_FIRST/NEXTXYWH) */
int32_t  dri_rect_list_reset(dri_aes_vdi_ctx_t *ctx, const dri_grect_t *work_area);
int32_t  dri_rect_list_subtract(dri_aes_vdi_ctx_t *ctx, const dri_grect_t *occluder);
int32_t  dri_wind_get_first_xywh(dri_aes_vdi_ctx_t *ctx, dri_grect_t *out_rect);
int32_t  dri_wind_get_next_xywh(dri_aes_vdi_ctx_t *ctx, dri_grect_t *out_rect);

/* 16-byte AES message FIFO (evnt_multi MU_MESAG) */
int32_t  dri_aes_msg_push(dri_aes_vdi_ctx_t *ctx, const int16_t msg[8]);
int32_t  dri_aes_msg_pop(dri_aes_vdi_ctx_t *ctx, int16_t out_msg[8]);
uint32_t dri_aes_msg_depth(const dri_aes_vdi_ctx_t *ctx);

/* VDI vro_cpyfm 16-op bit-plane logic ALU (Table 3.16, mode 8 corrected to ~(S|D)) */
uint32_t dri_vdi_raster_op_u32(uint8_t mode, uint32_t src, uint32_t dst);
int32_t  dri_vdi_raster_blit_u32(uint8_t mode, const uint32_t *src, uint32_t *dst, size_t n_words);

/* Appendix F metafile opcode validator & Ch. 6 extent > 0.1mm page invariant */
int32_t  dri_vdi_metafile_opcode_valid(uint16_t opcode, uint16_t sub_opcode);
int32_t  dri_vdi_metafile_validate_extents(int16_t xmin, int16_t ymin, int16_t xmax, int16_t ymax,
                                           uint16_t page_w_mm10, uint16_t page_h_mm10);

/* Hardware SSE4.2 CRC-32C state seal */
uint32_t dri_aes_vdi_state_crc32c(const dri_aes_vdi_ctx_t *ctx);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_AES_VDI_CORE_H */
