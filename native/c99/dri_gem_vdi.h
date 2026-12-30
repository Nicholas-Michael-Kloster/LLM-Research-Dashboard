#ifndef ZOE_DRI_GEM_VDI_H
#define ZOE_DRI_GEM_VDI_H

/*
 * Zero-Heap Freestanding C99 Digital Research GEM VDI Graphics Engine
 * Grounded in Balma & Fitler (1986), "Programmer's Guide to GEM" (Ch 3, 5, 6, App B/F).
 *
 * Features (zero malloc, zero stdio, zero libm, zero FPU/SSE required in Ring 0):
 *   - GRECT geometry primitives: rc_intersect, rc_equal, rc_copy, grect_to_array, align_x
 *   - Memory Form Definition Block (MFDB) with fd_addr==NULL targeting live framebuffer
 *   - Virtual Workstations (v_opnvwk / v_clsvwk) isolating per-client VDI attributes
 *   - Mandatory clip-rect firewall (vs_clip) preventing out-of-bounds VRAM writes
 *   - Load-time vr_trnfm (standard planar ff=1 <-> chunky device ff=0)
 *   - All 16 Boolean raster ops (vro_cpyfm 0..15) with overlap-safe directional blit
 *   - 1-bit monochrome-to-N-plane expansion (vrt_cpyfm, writing modes 1..4)
 *   - Cursor save-under hide/show discipline (M_OFF=256 / M_ON=257)
 *   - Word-aligned & pre-clipped v_gtext fast path (Ch 6 p. 365-366) + v_pline / v_bar
 *   - Extended Inquire capability discovery (vq_extnd)
 *   - Zero-heap 0xFFFF v400 GEM VDI Metafile binary writer (vm_pagesize / vm_coords)
 *
 * Constitutional Invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_VDI_OK              0
#define DRI_VDI_ERR_INVAL      -1
#define DRI_VDI_ERR_FULL       -2
#define DRI_VDI_ERR_BOUNDS     -3
#define DRI_VDI_ERR_HANDLE     -4

#define DRI_VDI_MAX_VWKS        8u
#define DRI_VDI_CURSOR_SIZE     16u

/* VDI Writing Modes (vswr_mode) */
#define DRI_MD_REPLACE          1
#define DRI_MD_TRANS            2
#define DRI_MD_XOR              3
#define DRI_MD_ERASE            4

/* All 16 VDI Raster Logic Ops (vro_cpyfm, Balma & Fitler Table 3.8) */
#define DRI_ALL_WHITE           0
#define DRI_S_AND_D             1
#define DRI_S_AND_NOTD          2
#define DRI_S_ONLY              3
#define DRI_NOTS_AND_D          4
#define DRI_D_ONLY              5
#define DRI_S_XOR_D             6
#define DRI_S_OR_D              7
#define DRI_NOT_SORD            8
#define DRI_NOT_SXORD           9
#define DRI_D_INVERT            10
#define DRI_S_OR_NOTD           11
#define DRI_NOT_S               12
#define DRI_NOTS_OR_D           13
#define DRI_NOT_SANDD           14
#define DRI_ALL_BLACK           15

/* Cursor forms (graf_mouse, Balma & Fitler Table 6.1) */
#define DRI_MOUSE_ARROW         0
#define DRI_MOUSE_TEXT_CRSR     1
#define DRI_MOUSE_HOURGLASS     2
#define DRI_MOUSE_POINT_HAND    3
#define DRI_MOUSE_FLAT_HAND     4
#define DRI_MOUSE_THIN_CROSS    5
#define DRI_MOUSE_M_OFF         256
#define DRI_MOUSE_M_ON          257

/* Classic GEM GRECT (x, y, w, h) */
typedef struct {
    int16_t g_x;
    int16_t g_y;
    int16_t g_w;
    int16_t g_h;
} dri_grect_t;

/* Classic GEM MFDB (Memory Form Definition Block) */
typedef struct {
    void    *fd_addr;    /* NULL == active physical screen framebuffer */
    uint16_t fd_w;       /* form width in pixels (ideally multiple of 16) */
    uint16_t fd_h;       /* form height in scanlines */
    uint16_t fd_wdwidth; /* form width in 16-bit words: (fd_w + 15) >> 4 */
    uint16_t fd_stand;   /* 1 = standard planar format, 0 = device chunky format */
    uint16_t fd_nplanes; /* 1 (mono), 8 (indexed), or 32 (ARGB32) */
    uint16_t fd_r1;
    uint16_t fd_r2;
    uint16_t fd_r3;
} dri_mfdb_t;

/* Per-client Virtual Workstation state */
typedef struct {
    uint8_t     active;
    uint8_t     clip_on;
    uint8_t     wr_mode;       /* DRI_MD_REPLACE..DRI_MD_ERASE */
    uint8_t     fill_interior; /* 0=hollow, 1=solid, 2=pattern, 3=hatch */
    uint8_t     fill_style;
    uint8_t     fill_perimeter;
    uint8_t     line_type;
    uint8_t     reserved;
    uint32_t    line_color;
    uint32_t    fill_color;
    uint32_t    text_color;
    dri_grect_t clip_rect;
} dri_vdi_vwk_t;

/* Cursor save-under state (16x16 max sprite) */
typedef struct {
    int16_t  x;
    int16_t  y;
    int16_t  form;
    uint16_t hide_depth;  /* 0 = visible; >0 = hidden via M_OFF */
    uint8_t  saved_valid;
    uint8_t  pad[3];
    uint32_t save_under[DRI_VDI_CURSOR_SIZE * DRI_VDI_CURSOR_SIZE];
} dri_vdi_cursor_t;

/* Zero-Heap VDI Physical Workstation Context */
typedef struct {
    dri_mfdb_t       screen;
    uint16_t         pixel_w_um;   /* micron aspect width (vq_extnd work_out[3]) */
    uint16_t         pixel_h_um;   /* micron aspect height (vq_extnd work_out[4]) */
    uint32_t         palette[16];  /* ARGB32 16-color GEM VDI palette */
    dri_vdi_vwk_t    vwks[DRI_VDI_MAX_VWKS];
    dri_vdi_cursor_t cursor;
    uint32_t         blits_executed;
    uint32_t         clipped_pixels_prevented;
    uint32_t         text_chars_drawn;
    uint32_t         text_chars_preclipped;
    /* Constitutional invariants */
    uint8_t          advisory_only;
    uint8_t          clinical_action_authorized;
    uint8_t          cure_claim;
    uint8_t          wet_lab_validation_required;
    uint8_t          sentience_claimed;
    uint8_t          zoe_clone_claimed;
    uint8_t          l5_agi_qualified;
    uint8_t          reserved_pad;
} dri_vdi_ctx_t;

/* Zero-Heap 0xFFFF v400 GEM VDI Metafile Buffer Writer (with modal attr dedup) */
typedef struct {
    uint8_t *buf;
    size_t   cap;
    size_t   len;
    int16_t  world_w;
    int16_t  world_h;
    int16_t  page_w_mm10;
    int16_t  page_h_mm10;
    int16_t  last_fill_col;
    int16_t  last_line_col;
    int16_t  last_text_col;
    int16_t  last_interior;
    uint8_t  finalized;
    uint8_t  overflow;
    uint8_t  pad[2];
} dri_vdi_meta_writer_t;

/* --- GRECT Geometry Primitives (Balma & Fitler Ch 4/5) --- */
int      dri_rc_intersect(const dri_grect_t *p1, dri_grect_t *p2);
int      dri_rc_equal(const dri_grect_t *p1, const dri_grect_t *p2);
void     dri_rc_copy(const dri_grect_t *src, dri_grect_t *dst);
void     dri_grect_to_array(const dri_grect_t *area, int16_t xy[4]);
int16_t  dri_align_x(int16_t x);

/* --- Workstation & Capability Lifecycle --- */
int32_t  dri_vdi_init(dri_vdi_ctx_t *ctx, void *fb_addr, uint16_t width, uint16_t height, uint16_t nplanes);
int32_t  dri_vdi_opnvwk(dri_vdi_ctx_t *ctx, int32_t *out_handle);
int32_t  dri_vdi_clsvwk(dri_vdi_ctx_t *ctx, int32_t handle);
int32_t  dri_vdi_vq_extnd(const dri_vdi_ctx_t *ctx, int32_t handle, int32_t owflag, int16_t work_out[57]);

/* --- Attributes, Clipping & Cursor Save-Under --- */
int32_t  dri_vdi_vs_clip(dri_vdi_ctx_t *ctx, int32_t handle, int32_t enable, const dri_grect_t *rect);
int32_t  dri_vdi_vswr_mode(dri_vdi_ctx_t *ctx, int32_t handle, int32_t mode);
int32_t  dri_vdi_vsf_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color);
int32_t  dri_vdi_vsl_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color);
int32_t  dri_vdi_vst_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color);
int32_t  dri_vdi_graf_mouse(dri_vdi_ctx_t *ctx, int32_t monumber, int16_t x, int16_t y);

/* --- Raster Ops & Format Transform (Ch 3) --- */
int32_t  dri_vdi_vr_trnfm(const dri_mfdb_t *src, dri_mfdb_t *dst);
int32_t  dri_vdi_vro_cpyfm(dri_vdi_ctx_t *ctx, int32_t handle, int32_t logic_op,
                           const dri_grect_t *src_rect, const dri_mfdb_t *src_mfdb,
                           const dri_grect_t *dst_rect, dri_mfdb_t *dst_mfdb);
int32_t  dri_vdi_vrt_cpyfm(dri_vdi_ctx_t *ctx, int32_t handle, int32_t wr_mode,
                           const dri_grect_t *src_rect, const dri_mfdb_t *src_1bit,
                           const dri_grect_t *dst_rect, dri_mfdb_t *dst_mfdb,
                           uint32_t fg_color, uint32_t bg_color);

/* --- Primitives & Word-Aligned Pre-Clipped Text (Ch 3 & Ch 6 p. 365-366) --- */
int32_t  dri_vdi_vr_recfl(dri_vdi_ctx_t *ctx, int32_t handle, const dri_grect_t *rect);
int32_t  dri_vdi_v_bar(dri_vdi_ctx_t *ctx, int32_t handle, const dri_grect_t *rect);
int32_t  dri_vdi_v_pline(dri_vdi_ctx_t *ctx, int32_t handle, int16_t x0, int16_t y0, int16_t x1, int16_t y1);
int32_t  dri_vdi_v_fillarea(dri_vdi_ctx_t *ctx, int32_t handle, const int16_t *xy, uint16_t n_pts);
int32_t  dri_vdi_v_gtext(dri_vdi_ctx_t *ctx, int32_t handle, int16_t x, int16_t y,
                         const char *text, int32_t align_word_x);

/* --- Zero-Heap Binary 0xFFFF v400 GEM VDI Metafile Emitter (Ch 6 CTRLMETA.C) --- */
int32_t  dri_vdi_meta_begin(dri_vdi_meta_writer_t *w, uint8_t *buf, size_t cap,
                            int16_t width_px, int16_t height_px,
                            int16_t page_w_mm10, int16_t page_h_mm10);
int32_t  dri_vdi_meta_bar(dri_vdi_meta_writer_t *w, int16_t x0, int16_t y0, int16_t x1, int16_t y1, int16_t fill_col);
int32_t  dri_vdi_meta_pline(dri_vdi_meta_writer_t *w, const int16_t *xy, uint16_t n_pts, int16_t line_col);
int32_t  dri_vdi_meta_gtext(dri_vdi_meta_writer_t *w, int16_t x, int16_t y, const char *text, int16_t text_col);
int32_t  dri_vdi_meta_finish(dri_vdi_meta_writer_t *w, size_t *out_len);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_GEM_VDI_H */
