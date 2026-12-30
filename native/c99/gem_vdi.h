/*
 * Nuclide Research ||| - Unified Freestanding C99 Digital Research GEM VDI Engine
 *
 * Complete clean-room Virtual Device Interface (VDI) grounded in:
 *   - Digital Research GEM Programmer's Guide Vol. 1: VDI (1985) & GEM/2-3 VDI Reference
 *   - Balma & Fitler (1986), "Programmer's Guide to GEM" (Ch. 3, 5, 6, App. B, F)
 *   - Digital Research VDI 5 / GDOS Bezier & Bitmap Font Specifications
 *
 * Hard Guarantees (Silicon-Down Distillation Standard):
 *   - Strict Freestanding C99: depends ONLY on <stdint.h>, <stddef.h>, <stdbool.h>, <limits.h>
 *   - Zero heap allocation (0 malloc/free), zero libm, zero stdio, zero libc symbols (nm -u == 0)
 *   - Zero global mutable state: every context & workstation lives in caller-owned memory
 *   - Pluggable device-driver vtable (gem_vdi_driver_ops_t) with 4 built-in drivers:
 *       Device  1..9  : ARGB32 Screen Framebuffer (XRGB8888 / ARGB8888)
 *       Device 21..29 : 1-bit Monochrome / Printer Raster Driver
 *       Device 31..39 : Binary 0xFFFF v400 .GEM Metafile Stream Driver (+ Replay Player)
 *       Device 41..49 : Lossless SVG 1.1 Vector Stream Driver (viewBox, clipPath, pattern, arcs)
 *   - Full canonical vdi(ctx, &vdipb) parameter-block dispatcher + direct C bindings
 *   - Constitutional invariants embedded verbatim (advisory_only=1, wet_lab_validation_required=1)
 */
#ifndef NUCLIDE_GEM_VDI_H
#define NUCLIDE_GEM_VDI_H

#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_VDI_ABI_MAGIC            0x47564449u /* "GVDI" */
#define GEM_VDI_ABI_VERSION          0x03010000u /* GEM/3.1 + VDI 5 clean-room */
#define GEM_VDI_CONSTITUTIONAL_MASK  0x09u       /* advisory_only=1, wet_lab_validation_required=1 */

#define GEM_VDI_MAX_WORKSTATIONS     16u
#define GEM_VDI_MAX_COLORS           256u
#define GEM_VDI_MAX_FONTS            16u
#define GEM_VDI_MAX_DRIVERS          8u
#define GEM_VDI_MAX_POLY_VERTS       256u
#define GEM_VDI_MAX_BEZ_OUT          512u
#define GEM_VDI_CONTOUR_STACK_CAP    512u

/* Status codes */
typedef enum gem_vdi_status {
    GEM_VDI_OK              = 0,
    GEM_VDI_ERR_INVAL       = -1,
    GEM_VDI_ERR_HANDLE      = -2,
    GEM_VDI_ERR_FULL        = -3,
    GEM_VDI_ERR_BOUNDS      = -4,
    GEM_VDI_ERR_UNSUPPORTED = -5,
    GEM_VDI_ERR_OVERFLOW    = -6
} gem_vdi_status_t;

/* Canonical VDI Opcodes (GEM/1..5) */
#define VDI_OP_OPNWK           1
#define VDI_OP_CLSWK           2
#define VDI_OP_CLRWK           3
#define VDI_OP_UPDWK           4
#define VDI_OP_ESCAPE          5
#define VDI_OP_PLINE           6
#define VDI_OP_PMARKER         7
#define VDI_OP_GTEXT           8
#define VDI_OP_FILLAREA        9
#define VDI_OP_CELLARRAY       10
#define VDI_OP_GDP             11
#define VDI_OP_VST_HEIGHT      12
#define VDI_OP_VST_ROTATION    13
#define VDI_OP_VS_COLOR        14
#define VDI_OP_VSL_TYPE        15
#define VDI_OP_VSL_WIDTH       16
#define VDI_OP_VSL_COLOR       17
#define VDI_OP_VSM_TYPE        18
#define VDI_OP_VSM_HEIGHT      19
#define VDI_OP_VSM_COLOR       20
#define VDI_OP_VST_FONT        21
#define VDI_OP_VST_COLOR       22
#define VDI_OP_VSF_INTERIOR    23
#define VDI_OP_VSF_STYLE       24
#define VDI_OP_VSF_COLOR       25
#define VDI_OP_VQ_COLOR        26
#define VDI_OP_VQ_CELLARRAY    27
#define VDI_OP_LOCATOR         28
#define VDI_OP_VALUATOR        29
#define VDI_OP_CHOICE          30
#define VDI_OP_STRING          31
#define VDI_OP_VSWR_MODE       32
#define VDI_OP_VSIN_MODE       33
#define VDI_OP_VQL_ATTRIBUTES  35
#define VDI_OP_VQM_ATTRIBUTES  36
#define VDI_OP_VQF_ATTRIBUTES  37
#define VDI_OP_VQT_ATTRIBUTES  38
#define VDI_OP_VST_ALIGNMENT   39
#define VDI_OP_OPNVWK          100
#define VDI_OP_CLSVWK          101
#define VDI_OP_VQ_EXTND        102
#define VDI_OP_CONTOURFILL     103
#define VDI_OP_VSF_PERIMETER   104
#define VDI_OP_V_GET_PIXEL     105
#define VDI_OP_VST_EFFECTS     106
#define VDI_OP_VST_POINT       107
#define VDI_OP_VSL_ENDS        108
#define VDI_OP_VRO_CPYFM       109
#define VDI_OP_VR_TRNFM        110
#define VDI_OP_VSC_FORM        111
#define VDI_OP_VSF_UDPAT       112
#define VDI_OP_VSL_UDSTY       113
#define VDI_OP_VR_RECFL        114
#define VDI_OP_VQIN_MODE       115
#define VDI_OP_VQT_EXTENT      116
#define VDI_OP_VQT_WIDTH       117
#define VDI_OP_VST_LOAD_FONTS  119
#define VDI_OP_VST_UNLOAD_FONTS 120
#define VDI_OP_VRT_CPYFM       121
#define VDI_OP_V_SHOW_C        122
#define VDI_OP_V_HIDE_C        123
#define VDI_OP_VQ_MOUSE        124
#define VDI_OP_VQ_KEY_S        128
#define VDI_OP_VS_CLIP         129
#define VDI_OP_VQT_NAME        130
#define VDI_OP_VQT_FONTINFO    131
#define VDI_OP_VQT_JUSTIFIED   132
#define VDI_OP_GDOS_ESCAPE     (-1)

/* GDP sub-opcodes (opcode 11, contrl[5]) */
#define VDI_GDP_BAR            1
#define VDI_GDP_ARC            2
#define VDI_GDP_PIESLICE       3
#define VDI_GDP_CIRCLE         4
#define VDI_GDP_ELLIPSE        5
#define VDI_GDP_ELLARC         6
#define VDI_GDP_ELLPIE         7
#define VDI_GDP_RBOX           8
#define VDI_GDP_RFBOX          9
#define VDI_GDP_JUSTIFIED      10
#define VDI_GDP_BEZ_CTRL       13

/* Escape sub-opcodes (opcode 5, contrl[5]) */
#define VDI_ESC_CHCELLS        1
#define VDI_ESC_META_EXTENTS   98
#define VDI_ESC_WRITE_META     99
#define VDI_ESC_VM_FILENAME    101

/* Writing modes (vswr_mode) */
#define VDI_MD_REPLACE         1
#define VDI_MD_TRANS           2
#define VDI_MD_XOR             3
#define VDI_MD_ERASE           4

/* Fill interiors (vsf_interior) */
#define VDI_FIS_HOLLOW         0
#define VDI_FIS_SOLID          1
#define VDI_FIS_PATTERN        2
#define VDI_FIS_HATCH          3
#define VDI_FIS_USER           4

/* Line end styles (vsl_ends) */
#define VDI_LE_SQUARED         0
#define VDI_LE_ARROWED         1
#define VDI_LE_ROUNDED         2

/* Text effects bitmask (vst_effects) */
#define VDI_TF_THICKENED       0x0001u
#define VDI_TF_LIGHT           0x0002u
#define VDI_TF_SKEWED          0x0004u
#define VDI_TF_UNDERLINED      0x0008u
#define VDI_TF_OUTLINED        0x0010u
#define VDI_TF_SHADOWED        0x0020u

/* Horizontal text alignment (vst_alignment hor) */
#define VDI_TA_LEFT            0
#define VDI_TA_CENTER          1
#define VDI_TA_RIGHT           2

/* Vertical text alignment (vst_alignment vert) */
#define VDI_TA_BASE            0
#define VDI_TA_HALF            1
#define VDI_TA_ASCENT          2
#define VDI_TA_BOTTOM          3
#define VDI_TA_DESCENT         4
#define VDI_TA_TOP             5

/* Coordinate system mode (work_in[10]) */
#define VDI_COORD_NDC          0
#define VDI_COORD_RC           2

/* Built-in device ID classes (Digital Research ASSIGN.SYS convention) */
#define VDI_DEV_SCREEN_ARGB32  1   /* 1..9: ARGB32 screen framebuffer */
#define VDI_DEV_PRINTER_MONO1  21  /* 21..29: 1-bit monochrome raster/printer */
#define VDI_DEV_METAFILE_GEM   31  /* 31..39: 0xFFFF v400 .GEM metafile */
#define VDI_DEV_SVG_VECTOR     41  /* 41..49: Lossless SVG 1.1 vector output */

/* All 16 vro_cpyfm Boolean Raster Ops */
#define VDI_ALL_WHITE          0
#define VDI_S_AND_D            1
#define VDI_S_AND_NOTD         2
#define VDI_S_ONLY             3
#define VDI_NOTS_AND_D         4
#define VDI_D_ONLY             5
#define VDI_S_XOR_D            6
#define VDI_S_OR_D             7
#define VDI_NOT_SORD           8
#define VDI_NOT_SXORD          9
#define VDI_D_INVERT           10
#define VDI_S_OR_NOTD          11
#define VDI_NOT_S              12
#define VDI_NOTS_OR_D          13
#define VDI_NOT_SANDD          14
#define VDI_ALL_BLACK          15

/* Canonical Digital Research VDIPB Parameter Block */
typedef struct gem_vdi_pb {
    int16_t *contrl; /* [0]=op, [1]=n_ptsin, [2]=n_ptsout, [3]=n_intin, [4]=n_intout, [5]=sub_id, [6]=handle */
    int16_t *intin;
    int16_t *ptsin;
    int16_t *intout;
    int16_t *ptsout;
    void    *ptr1;   /* CONTRL[7..8] far pointer equivalent (e.g. src MFDB) */
    void    *ptr2;   /* CONTRL[9..10] far pointer equivalent (e.g. dst MFDB) */
} gem_vdi_pb_t;

/* Memory Form Definition Block (MFDB) */
typedef struct gem_vdi_mfdb {
    void    *fd_addr;    /* NULL == workstation primary surface */
    uint16_t fd_w;       /* width in pixels */
    uint16_t fd_h;       /* height in scanlines */
    uint16_t fd_wdwidth; /* width in 16-bit words: (fd_w + 15) >> 4 */
    uint16_t fd_stand;   /* 1 = standard planar, 0 = device-specific chunky */
    uint16_t fd_nplanes; /* 1 (mono), 8 (indexed), 32 (ARGB32) */
    uint16_t fd_r1;
    uint16_t fd_r2;
    uint16_t fd_r3;
} gem_vdi_mfdb_t;

/* Inclusive clip rectangle in Raster Coordinates */
typedef struct gem_vdi_rect {
    int32_t x0;
    int32_t y0;
    int32_t x1;
    int32_t y1;
} gem_vdi_rect_t;

/* Caller-supplied stream write callback for Metafile / SVG / custom vector drivers */
typedef int32_t (*gem_vdi_write_fn)(void *user, const uint8_t *data, size_t len);

/* GDOS Bitmap Font Descriptor (supports built-in strikes & loaded .FNT/.VGA files) */
typedef struct gem_vdi_font {
    uint8_t        loaded;
    uint8_t        is_builtin;
    uint8_t        is_big_endian;
    uint8_t        is_monospace;
    uint16_t       font_id;
    uint16_t       point_size;
    char           face_name[33];
    uint16_t       first_ade;
    uint16_t       last_ade;
    uint16_t       top;
    uint16_t       ascent;
    uint16_t       half;
    uint16_t       descent;
    uint16_t       bottom;
    uint16_t       max_char_w;
    uint16_t       max_cell_w;
    uint16_t       left_off;
    uint16_t       right_off;
    uint16_t       thicken;
    uint16_t       ul_size;
    uint16_t       lighten;
    uint16_t       skew;
    uint16_t       flags;
    uint16_t       form_width;    /* bytes per raster row */
    uint16_t       form_height;   /* scanlines */
    uint32_t       char_off_pos;  /* byte offset of uint16_t[glyph_count+1] in raw_buf */
    uint32_t       bitmap_pos;    /* byte offset of bitmap form in raw_buf */
    const uint8_t *raw_buf;       /* caller-owned font buffer for external GDOS fonts */
    size_t         raw_len;
    uint8_t        builtin_kind;  /* 0=6x6, 1=8x8, 2=8x16 */
} gem_vdi_font_t;

/* Forward declarations for driver vtable */
typedef struct gem_vdi_ctx gem_vdi_ctx_t;
typedef struct gem_vdi_wk  gem_vdi_wk_t;

/* Pluggable Device Driver Operations Vtable (LDD3 / Fluent C Mechanism vs. Policy) */
typedef struct gem_vdi_driver_ops {
    const char *name;
    int16_t     dev_id_min;
    int16_t     dev_id_max;
    int16_t     ws_type;     /* 0=out, 2=in/out, 4=metafile */
    int32_t (*open)(gem_vdi_wk_t *wk);
    void    (*close)(gem_vdi_wk_t *wk);
    void    (*clear)(gem_vdi_wk_t *wk);
    void    (*update)(gem_vdi_wk_t *wk);
    /* Optional high-level vector overrides (NULL => fall back to software rasterizer) */
    void    (*pline)(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count);
    void    (*pmarker)(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count);
    void    (*fillarea)(gem_vdi_wk_t *wk, const int32_t *xy, uint16_t count);
    void    (*gdp)(gem_vdi_wk_t *wk, int16_t sub_id, const int32_t *xy, uint16_t n_pts,
                   const int16_t *intin, uint16_t n_intin);
    void    (*gtext)(gem_vdi_wk_t *wk, int32_t x, int32_t y, const uint8_t *text, uint16_t len);
    void    (*bez)(gem_vdi_wk_t *wk, int is_fill, const int32_t *xy, const uint8_t *bezarr, uint16_t count);
    void    (*set_clip)(gem_vdi_wk_t *wk);
    void    (*set_color)(gem_vdi_wk_t *wk, uint16_t idx, uint16_t r1000, uint16_t g1000, uint16_t b1000);
    /* Low-level pixel/span hooks for raster drivers */
    void    (*hline)(gem_vdi_wk_t *wk, int32_t y, int32_t x0, int32_t x1,
                     uint16_t color_idx, uint16_t pattern_row);
    void    (*put_pixel)(gem_vdi_wk_t *wk, int32_t x, int32_t y, uint16_t color_idx);
    int32_t (*get_pixel)(const gem_vdi_wk_t *wk, int32_t x, int32_t y, uint32_t *out_pel, uint16_t *out_idx);
} gem_vdi_driver_ops_t;

/* Per-workstation (Physical or Virtual) state */
struct gem_vdi_wk {
    uint8_t       active;
    uint8_t       is_virtual;
    int16_t       handle;          /* 1..GEM_VDI_MAX_WORKSTATIONS */
    int16_t       parent_handle;   /* physical workstation handle */
    int16_t       device_id;
    int16_t       coord_mode;      /* VDI_COORD_NDC or VDI_COORD_RC */
    uint16_t      width;
    uint16_t      height;
    uint16_t      nplanes;         /* 32, 8, or 1 */
    uint16_t      pixel_w_um;
    uint16_t      pixel_h_um;

    /* Surface / Output Sink */
    gem_vdi_mfdb_t    surface;
    gem_vdi_write_fn  write_fn;
    void             *write_user;
    uint8_t          *stream_buf;
    size_t            stream_cap;
    size_t            stream_len;
    uint8_t           stream_overflow;
    uint8_t           svg_header_written;
    uint8_t           meta_header_written;
    uint8_t           bez_enabled;
    uint16_t          bez_qual;

    /* Clipping */
    uint8_t        clip_on;
    gem_vdi_rect_t clip_user;
    gem_vdi_rect_t clip_eff;

    /* Modal Attributes */
    int16_t  wr_mode;         /* 1..4 */
    int16_t  line_type;       /* 1..7 */
    uint16_t line_udsty;      /* 16-bit user dash pattern */
    int16_t  line_width;      /* odd >= 1 */
    int16_t  line_color;
    int16_t  line_beg_end;    /* 0=square, 1=arrow, 2=round */
    int16_t  line_end_end;

    int16_t  marker_type;     /* 1..6 */
    int16_t  marker_height;
    int16_t  marker_color;

    int16_t  fill_interior;   /* 0..4 */
    int16_t  fill_style;      /* 1..24 or 1..12 */
    int16_t  fill_color;
    int16_t  fill_perimeter;  /* 0 or 1 */
    uint16_t fill_udpat[16];

    int16_t  text_font;       /* font_id */
    int16_t  text_color;
    int16_t  text_height;
    int16_t  text_point;
    int16_t  text_rotation;   /* tenths of deg: 0, 900, 1800, 2700 */
    int16_t  text_halign;     /* 0..2 */
    int16_t  text_valign;     /* 0..5 */
    uint16_t text_effects;    /* VDI_TF_* */

    /* Input & Mouse Cursor State */
    int16_t  input_modes[4];  /* 1=request, 2=sample */
    int16_t  mouse_x;
    int16_t  mouse_y;
    int16_t  mouse_buttons;
    int16_t  key_shift;
    uint16_t cursor_hide_depth;
    int16_t  cursor_form[37];

    /* Metafile Modal Attribute Deduplication Cache */
    int16_t  meta_last_wr_mode;
    int16_t  meta_last_ltype;
    int16_t  meta_last_lwidth;
    int16_t  meta_last_lcolor;
    int16_t  meta_last_lbeg;
    int16_t  meta_last_lend;
    int16_t  meta_last_finterior;
    int16_t  meta_last_fstyle;
    int16_t  meta_last_fcolor;
    int16_t  meta_last_fperim;
    int16_t  meta_last_tfont;
    int16_t  meta_last_tcolor;
    int16_t  meta_last_theight;
    int16_t  meta_last_trot;
    int16_t  meta_last_thalign;
    int16_t  meta_last_tvalign;
    int16_t  meta_last_teffects;
    int16_t  meta_page_w_mm10;
    int16_t  meta_page_h_mm10;
    uint32_t meta_dedup_skips;
    uint32_t svg_clip_id;
    uint32_t svg_pat_id;

    /* Palette (0..1000 RGB + cached ARGB32) */
    uint16_t rgb1000[GEM_VDI_MAX_COLORS][3];
    uint32_t palette_argb[GEM_VDI_MAX_COLORS];

    /* Driver Binding & Telemetry */
    const gem_vdi_driver_ops_t *ops;
    void                       *drv_priv;
    gem_vdi_ctx_t              *ctx;
    uint64_t                    opcodes_executed;
    uint64_t                    spans_drawn;
    uint64_t                    pixels_drawn;
    uint64_t                    clipped_rejects;
};

/* Zero-Heap Caller-Owned VDI Engine Context (Zero Globals) */
struct gem_vdi_ctx {
    uint32_t                    magic;
    uint32_t                    abi_version;
    uint32_t                    constitutional_mask;
    gem_vdi_wk_t                wks[GEM_VDI_MAX_WORKSTATIONS];
    gem_vdi_font_t              fonts[GEM_VDI_MAX_FONTS];
    uint16_t                    font_count;
    const gem_vdi_driver_ops_t *custom_drivers[GEM_VDI_MAX_DRIVERS];
    uint16_t                    custom_driver_count;
    /* Scratch arenas for zero-heap polygon clipping, AET scanline, Bezier, & contour fill */
    int32_t                     poly_clip_a[GEM_VDI_MAX_POLY_VERTS * 2];
    int32_t                     poly_clip_b[GEM_VDI_MAX_POLY_VERTS * 2];
    int32_t                     scan_xs[GEM_VDI_MAX_POLY_VERTS];
    int32_t                     bez_pts[GEM_VDI_MAX_BEZ_OUT * 2];
    int32_t                     contour_x0[GEM_VDI_CONTOUR_STACK_CAP];
    int32_t                     contour_x1[GEM_VDI_CONTOUR_STACK_CAP];
    int32_t                     contour_y[GEM_VDI_CONTOUR_STACK_CAP];
    int8_t                      contour_dir[GEM_VDI_CONTOUR_STACK_CAP];
};

/* =========================================================================
 * Context Lifecycle, Device Attachment & Pluggable Driver Registration
 * ========================================================================= */
size_t   gem_vdi_ctx_size(void);
uint32_t gem_vdi_constitutional_mask(void);
int32_t  gem_vdi_ctx_init(gem_vdi_ctx_t *ctx);
int32_t  gem_vdi_register_driver(gem_vdi_ctx_t *ctx, const gem_vdi_driver_ops_t *ops);

/* Attach backing framebuffer or output stream to an opened physical workstation */
int32_t  gem_vdi_attach_framebuffer(gem_vdi_ctx_t *ctx, int16_t handle,
                                    void *pixels, uint16_t width, uint16_t height,
                                    uint16_t nplanes);
int32_t  gem_vdi_attach_stream(gem_vdi_ctx_t *ctx, int16_t handle,
                               uint8_t *buf, size_t cap,
                               gem_vdi_write_fn write_fn, void *write_user,
                               uint16_t width, uint16_t height);

/* Load an external uncompressed GDOS .FNT/.VGA/.EGA bitmap font (PC LE or Atari BE) */
int32_t  gem_vdi_load_gdos_font(gem_vdi_ctx_t *ctx, const uint8_t *data, size_t len,
                                uint16_t *out_font_id);

/* Canonical Digital Research VDIPB Parameter-Block Dispatcher */
int32_t  gem_vdi_dispatch(gem_vdi_ctx_t *ctx, gem_vdi_pb_t *pb);

/* Replay any 0xFFFF .GEM VDI Metafile directly into any open VDI workstation */
int32_t  gem_vdi_replay_metafile(gem_vdi_ctx_t *ctx, int16_t handle,
                                 const uint8_t *meta_bytes, size_t meta_len,
                                 uint32_t *out_records_replayed);

/* Query telemetry counters & finalize stream output length */
int32_t  gem_vdi_get_stream_len(const gem_vdi_ctx_t *ctx, int16_t handle, size_t *out_len);
int32_t  gem_vdi_get_stats(const gem_vdi_ctx_t *ctx, int16_t handle,
                           uint64_t *out_opcodes, uint64_t *out_spans,
                           uint64_t *out_pixels, uint64_t *out_clipped);

/* Update synthetic mouse/keyboard state for input functions (vq_mouse, vq_key_s, vsm_locator) */
int32_t  gem_vdi_set_input_state(gem_vdi_ctx_t *ctx, int16_t handle,
                                 int16_t mx, int16_t my, int16_t buttons, int16_t key_shift);

/* =========================================================================
 * Direct C Bindings (Canonical Digital Research GEM VDI Function Set)
 * ========================================================================= */
int16_t  gem_v_opnwk(gem_vdi_ctx_t *ctx, const int16_t work_in[11], int16_t *handle, int16_t work_out[57]);
void     gem_v_clswk(gem_vdi_ctx_t *ctx, int16_t handle);
int16_t  gem_v_opnvwk(gem_vdi_ctx_t *ctx, const int16_t work_in[11], int16_t *handle, int16_t work_out[57]);
void     gem_v_clsvwk(gem_vdi_ctx_t *ctx, int16_t handle);
void     gem_v_clrwk(gem_vdi_ctx_t *ctx, int16_t handle);
void     gem_v_updwk(gem_vdi_ctx_t *ctx, int16_t handle);
void     gem_vq_extnd(gem_vdi_ctx_t *ctx, int16_t handle, int16_t owflag, int16_t work_out[57]);

/* Output Primitives & GDPs */
void     gem_v_pline(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy);
void     gem_v_pmarker(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy);
void     gem_v_gtext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str);
void     gem_v_fillarea(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy);
void     gem_vr_recfl(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]);
void     gem_v_bar(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]);
void     gem_v_arc(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r, int16_t sang, int16_t eang);
void     gem_v_pieslice(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r, int16_t sang, int16_t eang);
void     gem_v_circle(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t r);
void     gem_v_ellipse(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad);
void     gem_v_ellarc(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad, int16_t sang, int16_t eang);
void     gem_v_ellpie(gem_vdi_ctx_t *ctx, int16_t handle, int16_t xc, int16_t yc, int16_t xrad, int16_t yrad, int16_t sang, int16_t eang);
void     gem_v_rbox(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]);
void     gem_v_rfbox(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4]);
void     gem_v_justified(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str,
                         int16_t length, int16_t word_space, int16_t char_space);
void     gem_v_contourfill(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, int16_t index);
void     gem_v_bez(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy,
                   const uint8_t *bezarr, int16_t extent[4], int16_t *totpts, int16_t *totmoves);
void     gem_v_bez_fill(gem_vdi_ctx_t *ctx, int16_t handle, int16_t count, const int16_t *xy,
                        const uint8_t *bezarr, int16_t extent[4], int16_t *totpts, int16_t *totmoves);
int16_t  gem_v_bez_on(gem_vdi_ctx_t *ctx, int16_t handle);
void     gem_v_bez_off(gem_vdi_ctx_t *ctx, int16_t handle);

/* Attributes & Clipping */
void     gem_vs_clip(gem_vdi_ctx_t *ctx, int16_t handle, int16_t clip_flag, const int16_t xy[4]);
int16_t  gem_vswr_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t mode);
void     gem_vs_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index, const int16_t rgb[3]);
int16_t  gem_vq_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index, int16_t set_flag, int16_t rgb[3]);
int16_t  gem_vsl_type(gem_vdi_ctx_t *ctx, int16_t handle, int16_t style);
void     gem_vsl_udsty(gem_vdi_ctx_t *ctx, int16_t handle, uint16_t pattern);
int16_t  gem_vsl_width(gem_vdi_ctx_t *ctx, int16_t handle, int16_t width);
int16_t  gem_vsl_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color);
void     gem_vsl_ends(gem_vdi_ctx_t *ctx, int16_t handle, int16_t beg_style, int16_t end_style);
int16_t  gem_vsm_type(gem_vdi_ctx_t *ctx, int16_t handle, int16_t type);
int16_t  gem_vsm_height(gem_vdi_ctx_t *ctx, int16_t handle, int16_t height);
int16_t  gem_vsm_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color);
int16_t  gem_vsf_interior(gem_vdi_ctx_t *ctx, int16_t handle, int16_t style);
int16_t  gem_vsf_style(gem_vdi_ctx_t *ctx, int16_t handle, int16_t index);
int16_t  gem_vsf_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color);
int16_t  gem_vsf_perimeter(gem_vdi_ctx_t *ctx, int16_t handle, int16_t per_vis);
void     gem_vsf_udpat(gem_vdi_ctx_t *ctx, int16_t handle, const uint16_t pattern[16]);
int16_t  gem_vst_font(gem_vdi_ctx_t *ctx, int16_t handle, int16_t font);
int16_t  gem_vst_color(gem_vdi_ctx_t *ctx, int16_t handle, int16_t color);
void     gem_vst_height(gem_vdi_ctx_t *ctx, int16_t handle, int16_t height,
                        int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h);
int16_t  gem_vst_point(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                       int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h);
int16_t  gem_vst_rotation(gem_vdi_ctx_t *ctx, int16_t handle, int16_t angle);
uint16_t gem_vst_effects(gem_vdi_ctx_t *ctx, int16_t handle, uint16_t effect);
void     gem_vst_alignment(gem_vdi_ctx_t *ctx, int16_t handle, int16_t hor_in, int16_t vert_in,
                           int16_t *hor_out, int16_t *vert_out);

/* Raster Ops */
void     gem_vro_cpyfm(gem_vdi_ctx_t *ctx, int16_t handle, int16_t wr_mode, const int16_t xy[8],
                       const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb);
void     gem_vrt_cpyfm(gem_vdi_ctx_t *ctx, int16_t handle, int16_t wr_mode, const int16_t xy[8],
                       const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb,
                       int16_t fg_col, int16_t bg_col);
void     gem_vr_trnfm(gem_vdi_ctx_t *ctx, int16_t handle,
                      const gem_vdi_mfdb_t *src_mfdb, gem_vdi_mfdb_t *dst_mfdb);

/* Inquiries */
void     gem_vql_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]);
void     gem_vqm_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]);
void     gem_vqf_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[5]);
void     gem_vqt_attributes(gem_vdi_ctx_t *ctx, int16_t handle, int16_t attr[10]);
void     gem_vqt_extent(gem_vdi_ctx_t *ctx, int16_t handle, const char *str, int16_t extent[8]);
int16_t  gem_vqt_width(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                       int16_t *cell_w, int16_t *left_delta, int16_t *right_delta);
int16_t  gem_vqt_name(gem_vdi_ctx_t *ctx, int16_t handle, int16_t element_num, char name[33]);
int16_t  gem_vqt_fontinfo(gem_vdi_ctx_t *ctx, int16_t handle, int16_t *min_ade, int16_t *max_ade,
                          int16_t distances[5], int16_t *max_width, int16_t effects[3]);
int16_t  gem_v_get_pixel(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                         int16_t *pel, int16_t *index);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_VDI_H */
