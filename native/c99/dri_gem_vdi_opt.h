/* Nuclide Research ||| - Zero-Heap C99 Balma-Fitler (1986) GEM VDI/AES Optimization Kernel
 *
 * Implements the core Digital Research GEM optimization primitives documented in
 * Phillip Balma & William Fitler, "Programmer's Guide to GEM" (SYBEX, 1986):
 *   1. GRECT Rectangle Algebra & AES Window Rectangle List (Ch 2 pp. 56-58, Ch 4 p. 268, Ch 5 pp. 301-306):
 *      - dri_align_x / dri_align_window_x (16-pixel word-boundary snap from DEMO.C p. 451)
 *      - dri_rc_intersect / dri_rc_union (non-mutating exact rectangle intersection & bounding union)
 *      - dri_rectlist_subtract (minimal non-overlapping WF_FIRSTXYWH/WF_NEXTXYWH visible list)
 *      - dri_dirty_clip_list (double rc_intersect against work_area & visible rects + pixel savings)
 *      - dri_yscale (UMUL_DIV aspect-ratio vertical scaling from DEMO.C p. 448)
 *   2. Flat 24-Byte AES OBJECT Tree Engine (Ch 2 pp. 67-85, App D/E):
 *      - dri_objc_find (cache-hot depth-bounded hit test skipping HIDETREE)
 *      - dri_objc_offset (parent-chain screen coordinate accumulation)
 *      - dri_objc_dirty_bbox (redraw_do 3px outline inflation from App D p. 476)
 *   3. MFDB 16-Op Raster BitBlt Engine (Ch 3 pp. 220-237, Table 3.16):
 *      - dri_vro_cpyfm_argb32 (all 16 boolean logic modes 0..15, overlap-safe scan direction, diff count)
 *      - dri_vrt_cpyfm_mono1_to_argb32 (1-bit monochrome -> ARGB32 color expansion in 4 writing modes)
 *      - dri_vr_trnfm_plane_to_packed (device-independent plane-sequential -> device-specific packed)
 *   4. Virtual Workstation Modal Attribute Deduplicator & World->RC Batch Transformer (Ch 3 & Ch 6):
 *      - dri_vdi_attr_init / dri_vdi_attr_should_emit (eliminates redundant VDI state opcodes)
 *      - dri_world_to_rc_batch (single-pass World->RC projection with micron aspect preservation)
 *
 * Strict constraints: zero heap allocation (0 malloc/free), bounded loops,
 * constitutional bitmask 0x09 (advisory_only=1, wet_lab_validation_required=1).
 */
#ifndef DRI_GEM_VDI_OPT_H
#define DRI_GEM_VDI_OPT_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_VDI_OPT_MAGIC                0x47454D36u /* "GEM6" (Balma 1986) */
#define DRI_VDI_OPT_ABI_VERSION          0x00010000u /* v1.0.0 */
#define DRI_VDI_OPT_CONSTITUTIONAL_MASK  0x09u

/* AES Object Flags (Balma Fig. 2.10, p. 73) */
#define DRI_OF_NONE        0x0000u
#define DRI_OF_SELECTABLE  0x0001u
#define DRI_OF_DEFAULT     0x0002u
#define DRI_OF_EXIT        0x0004u
#define DRI_OF_EDITABLE    0x0008u
#define DRI_OF_RBUTTON     0x0010u
#define DRI_OF_LASTOB      0x0020u
#define DRI_OF_TOUCHEXIT   0x0040u
#define DRI_OF_HIDETREE    0x0080u
#define DRI_OF_INDIRECT    0x0100u

/* AES Object States (Balma Fig. 2.10, p. 73) */
#define DRI_OS_NORMAL      0x0000u
#define DRI_OS_SELECTED    0x0001u
#define DRI_OS_CROSSED     0x0002u
#define DRI_OS_CHECKED     0x0004u
#define DRI_OS_DISABLED    0x0008u
#define DRI_OS_OUTLINED    0x0010u
#define DRI_OS_SHADOWED    0x0020u

/* VDI Writing Modes (Balma Table 3.5, p. 152) */
#define DRI_MD_REPLACE     1
#define DRI_MD_TRANS       2
#define DRI_MD_XOR         3
#define DRI_MD_ERASE       4

/* VDI 16 Raster Logic Modes for vro_cpyfm (Balma Table 3.16, p. 231) */
#define DRI_ALL_WHITE      0
#define DRI_S_AND_D        1
#define DRI_S_AND_NOTD     2
#define DRI_S_ONLY         3
#define DRI_NOTS_AND_D     4
#define DRI_D_ONLY         5
#define DRI_S_XOR_D        6
#define DRI_S_OR_D         7
#define DRI_NOT_SORD       8
#define DRI_NOT_SXORD      9
#define DRI_NOT_D          10
#define DRI_S_OR_NOTD      11
#define DRI_NOT_S          12
#define DRI_NOTS_OR_D      13
#define DRI_NOT_SANDD      14
#define DRI_ALL_BLACK      15

/* VDI Attribute Keys for Virtual Workstation Deduplicator */
#define DRI_ATTR_WR_MODE        1
#define DRI_ATTR_LINE_TYPE      2
#define DRI_ATTR_LINE_WIDTH     3
#define DRI_ATTR_LINE_COLOR     4
#define DRI_ATTR_LINE_ENDS      5
#define DRI_ATTR_FILL_INTERIOR  6
#define DRI_ATTR_FILL_STYLE     7
#define DRI_ATTR_FILL_COLOR     8
#define DRI_ATTR_FILL_PERIM     9
#define DRI_ATTR_TEXT_FONT      10
#define DRI_ATTR_TEXT_POINT     11
#define DRI_ATTR_TEXT_COLOR     12
#define DRI_ATTR_TEXT_EFFECTS   13
#define DRI_ATTR_TEXT_ALIGN     14
#define DRI_ATTR_TEXT_ROT       15
#define DRI_ATTR_CLIP_STATE     16
#define DRI_ATTR_RGB_OVERRIDE   17

/* AES GRECT (4 int32 fields for modern high-DPI displays without 16-bit wrap) */
typedef struct dri_grect {
    int32_t x;
    int32_t y;
    int32_t w;
    int32_t h;
} dri_grect_t;

/* Exact 24-byte AES OBJECT structure (Balma Fig. 2.8, p. 71) */
typedef struct dri_object {
    int16_t  ob_next;
    int16_t  ob_head;
    int16_t  ob_tail;
    uint16_t ob_type;
    uint16_t ob_flags;
    uint16_t ob_state;
    uint32_t ob_spec;
    int16_t  ob_x;
    int16_t  ob_y;
    int16_t  ob_w;
    int16_t  ob_h;
} dri_object_t;

/* Virtual Workstation Modal Attribute Cache (tracks last emitted VDI state) */
typedef struct dri_vdi_attr_state {
    uint32_t magic;
    uint32_t valid_mask;
    uint32_t total_queries;
    uint32_t skipped_redundant;
    int32_t  wr_mode;
    int32_t  line_type;
    int32_t  line_width;
    int32_t  line_color;
    int32_t  line_ends_a;
    int32_t  line_ends_b;
    int32_t  fill_interior;
    int32_t  fill_style;
    int32_t  fill_color;
    int32_t  fill_perim;
    int32_t  text_font;
    int32_t  text_point;
    int32_t  text_color;
    int32_t  text_effects;
    int32_t  text_halign;
    int32_t  text_valign;
    int32_t  text_rot;
    int32_t  clip_flag;
    int32_t  clip_x0;
    int32_t  clip_y0;
    int32_t  clip_x1;
    int32_t  clip_y1;
    int32_t  rgb_r;
    int32_t  rgb_g;
    int32_t  rgb_b;
} dri_vdi_attr_state_t;

/* Constitutional & ABI probes */
uint32_t dri_vdi_opt_constitutional_mask(void);
uint32_t dri_vdi_opt_object_size(void);

/* 1. GRECT Algebra & Rectangle List Engine */
int32_t  dri_align_x(int32_t x);
int32_t  dri_align_window_x(int32_t x);
int32_t  dri_yscale(int32_t step, int32_t x_micron, int32_t y_micron);
int32_t  dri_x_mul_div(int32_t m1, int32_t m2, int32_t d1);
int32_t  dri_fix31_round_px(int32_t fix31);
int32_t  dri_conic_to_cubic_q16(
    int32_t p0x, int32_t p0y,
    int32_t tx,  int32_t ty,
    int32_t p2x, int32_t p2y,
    uint32_t sharp_q14,
    int32_t *c1x, int32_t *c1y,
    int32_t *c2x, int32_t *c2y
);
int32_t  dri_rc_intersect(const dri_grect_t *a, const dri_grect_t *b, dri_grect_t *out);
void     dri_rc_union(const dri_grect_t *a, const dri_grect_t *b, dri_grect_t *out);
int32_t  dri_rectlist_subtract(
    const dri_grect_t *work,
    const dri_grect_t *occluders,
    int32_t n_occluders,
    dri_grect_t *out_rects,
    int32_t max_out
);
int32_t  dri_dirty_clip_list(
    const dri_grect_t *dirty_rects,
    int32_t n_dirty,
    const dri_grect_t *visible_rects,
    int32_t n_visible,
    const dri_grect_t *work_area,
    dri_grect_t *out_blits,
    int32_t max_out,
    int64_t *out_clipped_pixels
);

/* 2. Flat 24-Byte AES OBJECT Tree Engine */
int32_t  dri_objc_parent(const dri_object_t *tree, int32_t count, int32_t obj);
int32_t  dri_objc_offset(
    const dri_object_t *tree,
    int32_t count,
    int32_t obj,
    int32_t *out_x,
    int32_t *out_y
);
int32_t  dri_objc_find(
    const dri_object_t *tree,
    int32_t count,
    int32_t start_obj,
    int32_t max_depth,
    int32_t mx,
    int32_t my
);
int32_t  dri_objc_dirty_bbox(
    const dri_object_t *tree,
    int32_t count,
    int32_t obj,
    dri_grect_t *out_rect
);

/* 3. MFDB 16-Op Raster BitBlt Engine */
int64_t  dri_vro_cpyfm_argb32(
    int32_t logic_op,
    const uint32_t *src_pixels,
    int32_t src_stride_px,
    int32_t src_w,
    int32_t src_h,
    int32_t sx,
    int32_t sy,
    uint32_t *dst_pixels,
    int32_t dst_stride_px,
    int32_t dst_w,
    int32_t dst_h,
    int32_t dx,
    int32_t dy,
    int32_t copy_w,
    int32_t copy_h
);
int64_t  dri_vrt_cpyfm_mono1_to_argb32(
    int32_t wr_mode,
    const uint16_t *src_words,
    int32_t src_wdwidth,
    int32_t src_h,
    int32_t sx,
    int32_t sy,
    uint32_t *dst_pixels,
    int32_t dst_stride_px,
    int32_t dst_w,
    int32_t dst_h,
    int32_t dx,
    int32_t dy,
    int32_t copy_w,
    int32_t copy_h,
    uint32_t fg_argb,
    uint32_t bg_argb
);
int32_t  dri_vr_trnfm_plane_to_packed(
    const uint16_t *src_planes,
    int32_t wdwidth,
    int32_t height,
    int32_t nplanes,
    uint8_t *dst_packed
);

/* 4. Virtual Workstation Attribute Cache & World->RC Batch Transform */
void     dri_vdi_attr_init(dri_vdi_attr_state_t *st);
int32_t  dri_vdi_attr_should_emit(
    dri_vdi_attr_state_t *st,
    int32_t attr_key,
    int32_t v0,
    int32_t v1,
    int32_t v2,
    int32_t v3,
    int32_t v4
);
int32_t  dri_world_to_rc_batch(
    const int32_t *in_xy,
    int32_t *out_xy,
    int32_t n_points,
    int32_t wx0,
    int32_t wy0,
    int32_t wx1,
    int32_t wy1,
    int32_t rc_x,
    int32_t rc_y,
    int32_t rc_w,
    int32_t rc_h,
    int32_t y_down,
    int32_t x_micron,
    int32_t y_micron
);

#ifdef __cplusplus
}
#endif

#endif /* DRI_GEM_VDI_OPT_H */
