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
#define GEM_VDI_GLYPH_CACHE_CAP      32u
#define GEM_VDI_GLYPH_CACHE_MAGIC    0x47434348u /* "GCCH" */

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
#define VDI_OP_VEX_TIMV        118
#define VDI_OP_VST_LOAD_FONTS  119
#define VDI_OP_VST_UNLOAD_FONTS 120
#define VDI_OP_VRT_CPYFM       121
#define VDI_OP_V_SHOW_C        122
#define VDI_OP_V_HIDE_C        123
#define VDI_OP_VQ_MOUSE        124
#define VDI_OP_VEX_BUTV        125
#define VDI_OP_VEX_MOTV        126
#define VDI_OP_VEX_CURV        127
#define VDI_OP_VQ_KEY_S        128
#define VDI_OP_VS_CLIP         129
#define VDI_OP_VQT_NAME        130
#define VDI_OP_VQT_FONTINFO    131
#define VDI_OP_VQT_JUSTIFIED   132
#define VDI_OP_VS_GRAYOVERRIDE 133
#define VDI_OP_V_PAT_ROTATE    134
/* FSM-GDOS / NVDI Core Opcodes (240..255) */
#define VDI_OP_VQT_F_EXTENT    240
#define VDI_OP_V_FTEXT         241
#define VDI_OP_V_KILLOUTLINE   242
#define VDI_OP_V_GETOUTLINE    243
#define VDI_OP_VST_ERROR       245
#define VDI_OP_VST_ARBPT       246
#define VDI_OP_VQT_ADVANCE     247
#define VDI_OP_VQT_DEVINFO     248
#define VDI_OP_V_SAVECACHE     249
#define VDI_OP_V_LOADCACHE     250
#define VDI_OP_V_FLUSHCACHE    251
#define VDI_OP_VST_SETSIZE     252
#define VDI_OP_VST_SKEW        253
#define VDI_OP_VQT_CACHESIZE   255
#define VDI_OP_GDOS_ESCAPE     (-1)

/* GDOS Escape (-1) sub-opcodes */
#define VDI_GDOS_SET_APP_BUFF  6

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
#define VDI_GDP_ETEXT          11
#define VDI_GDP_BEZ_CTRL       13

/* Escape sub-opcodes (opcode 5, contrl[5]) */
#define VDI_ESC_CHCELLS        1
#define VDI_ESC_EXIT_CUR       2
#define VDI_ESC_ENTER_CUR      3
#define VDI_ESC_CURUP          4
#define VDI_ESC_CURDOWN        5
#define VDI_ESC_CURRIGHT       6
#define VDI_ESC_CURLEFT        7
#define VDI_ESC_CURHOME        8
#define VDI_ESC_EEOS           9
#define VDI_ESC_EEOL           10
#define VDI_ESC_CURADDRESS     11
#define VDI_ESC_CURTEXT        12
#define VDI_ESC_RVON           13
#define VDI_ESC_RVOFF          14
#define VDI_ESC_Q_CURADDRESS   15
#define VDI_ESC_Q_TABSTATUS    16
#define VDI_ESC_HARDCOPY       17
#define VDI_ESC_DSPCUR         18
#define VDI_ESC_RMCUR          19
#define VDI_ESC_OUTPUT_WINDOW  21
#define VDI_ESC_CLEAR_DISP_LIST 22
#define VDI_ESC_BIT_IMAGE      23
#define VDI_ESC_VQ_SCAN        24
#define VDI_ESC_ORIENT         27
#define VDI_ESC_COPIES         28
#define VDI_ESC_TRAY           29
#define VDI_ESC_PS_HALFTONE    32
#define VDI_ESC_META_EXTENTS   98
#define VDI_ESC_WRITE_META     99
#define VDI_ESC_VM_FILENAME_100 100
#define VDI_ESC_VM_FILENAME    101
#define VDI_ESC_VS_BKCOLOR     102
#define VDI_ESC_SETRGBI        0x4844
#define VDI_ESC_TOPBOT         0x4845

/* v_write_meta (5-99) semantic sub-opcodes */
#define VDI_WM_PAGESIZE        0
#define VDI_WM_COORDS          1
#define VDI_WM_GROUP           10
#define VDI_WM_BEZ_QUAL        32
#define VDI_WM_NO_LINE         49
#define VDI_WM_SHADOW_ON       50
#define VDI_WM_SHADOW_OFF      51
#define VDI_WM_COMPOUND_START  80
#define VDI_WM_COMPOUND_END    81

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
#define VDI_DEV_SCREEN_ARGB32    1   /* 1..9: ARGB32 screen framebuffer */
#define VDI_DEV_PRINTER_MONO1    21  /* 21..29: 1-bit monochrome raster/printer */
#define VDI_DEV_METAFILE_GEM     31  /* 31..39: 0xFFFF v400 .GEM metafile */
#define VDI_DEV_SVG_VECTOR       41  /* 41..49: Lossless SVG 1.1 vector output */
#define VDI_DEV_MEMORY_OFFSCREEN 61  /* 61..69: MEMORY.SYS offscreen memory workstation */
#define VDI_DEV_IMG_RASTER       91  /* 91..99: IMG.SYS raster sink */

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

/* Chainable physical-workstation interrupt vector hook (vex_timv/butv/motv/curv) */
typedef void (*gem_vdi_hook_fn)(void *user, int16_t a, int16_t b);

typedef struct gem_vdi_vec_hook {
    gem_vdi_hook_fn fn;
    void           *user;
} gem_vdi_vec_hook_t;

/* Bounded zero-heap FSM-GDOS / NVDI glyph cache entry */
typedef struct gem_vdi_glyph_cache_entry {
    uint16_t font_id;
    uint16_t point_size;
    uint16_t glyph_ch;
    int16_t  adv_x;
    uint16_t adv_rem;
    uint16_t hits;
} gem_vdi_glyph_cache_entry_t;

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
    uint8_t  text_dialect;    /* GEM_VDI_DIALECT_ARTLINE (0) | GEM_VDI_DIALECT_VENTURA_PT2 (1) */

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

    /* GEM/3.1 + GSX + Escape + FSM-GDOS / NVDI Extended State */
    int16_t  valuator_val;      /* 1..100 */
    int16_t  valuator_status;   /* 0=none, 1=updated, 2=terminated */
    int16_t  choice_key;        /* 1..N */
    int16_t  choice_status;     /* 0=none, 1=choice, 2=non-choice */
    uint8_t  input_string[64];
    uint16_t input_string_len;
    int16_t  string_status;
    uint8_t  locator_moved;

    /* Alpha cursor / GSX escape state (5-2..19) */
    uint8_t  alpha_mode;
    uint8_t  alpha_rev_video;
    uint8_t  tablet_present;
    int16_t  alpha_row;         /* 1-based */
    int16_t  alpha_col;         /* 1-based */
    uint32_t hardcopy_count;
    uint32_t disp_list_clears;
    uint32_t alpha_chars_written;
    int16_t  scan_band_h;       /* vq_scan slice height (default 64) */
    int16_t  page_orient;       /* 0=portrait, 1=landscape */
    int16_t  page_copies;       /* >= 1 */
    int16_t  tray_in;
    int16_t  tray_out;
    int16_t  ps_ht_type;        /* 0=dot, 1=line, 2=ellipse */
    int16_t  ps_ht_angle;       /* tenths of degree */
    int16_t  ps_ht_lpi;         /* lines per inch */
    int16_t  bg_color;          /* vs_bkcolor */
    int16_t  band_top;          /* v_topbot */
    int16_t  band_bot;
    uint16_t direct_rgb1000[3]; /* v_setrgbi */
    gem_vdi_rect_t output_win;  /* v_output_window */
    int16_t  meta_extents[4];   /* v_meta_extents */
    int16_t  meta_coords[4];    /* vm_coords */
    int16_t  meta_group_depth;  /* v_write_meta 10 */
    uint8_t  meta_no_line;      /* v_write_meta 49 */
    uint8_t  meta_shadow_on;    /* v_write_meta 50/51 */
    int16_t  meta_shadow_dx;
    int16_t  meta_shadow_dy;
    int16_t  meta_compound_depth; /* v_write_meta 80/81 */
    char     meta_filename[64]; /* vm_filename */
    char     bit_image_path[64];/* v_bit_image */

    /* Chainable physical-workstation interrupt vector hooks */
    gem_vdi_vec_hook_t hook_timv;
    gem_vdi_vec_hook_t hook_butv;
    gem_vdi_vec_hook_t hook_motv;
    gem_vdi_vec_hook_t hook_curv;
    int16_t            timer_tick_ms;

    /* GEM/3.1 precision vector & attributes */
    int32_t *app_bez_buf;       /* caller-owned Bezier scratch arena (v_set_app_buff) */
    uint16_t app_bez_cap;       /* max (x,y) point pairs in app_bez_buf */
    int16_t  gray_override;     /* -1=off, 0..1000 tenths-% */
    int16_t  pat_rotate;        /* 0, 90, 180, 270 */

    /* FSM-GDOS / NVDI outline typography state */
    int16_t  arb_pt;            /* >0 arbitrary point size */
    int16_t  arb_setsize;       /* >0 horizontal char width */
    uint8_t  text_mirror_x;     /* negative vst_arbpt / vst_setsize */
    int16_t  text_skew_10;      /* -900..+900 tenths of deg */
    uint8_t  outline_active;
    int16_t  fsm_error_mode;    /* 0=off, 1=screen, 2=app var */
    int16_t  fsm_last_error;
    int16_t *fsm_error_ptr;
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
    /* Bounded persistent glyph cache (v_savecache/loadcache/flushcache/vqt_cachesize) */
    gem_vdi_glyph_cache_entry_t glyph_cache[GEM_VDI_GLYPH_CACHE_CAP];
    uint16_t                    glyph_cache_count;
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
/* Update GKS logical input state (Valuator, Choice, String) & fire timer tick */
int32_t  gem_vdi_set_gks_input(gem_vdi_ctx_t *ctx, int16_t handle,
                               int16_t valuator_val, int16_t valuator_status,
                               int16_t choice_key, int16_t choice_status,
                               const char *str, int16_t str_status);
int32_t  gem_vdi_fire_timer_tick(gem_vdi_ctx_t *ctx, int16_t handle, int16_t tick_count);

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

/* Cellarray, GKS Input, Justified Hit-Test, Vector Hooks, GEM/3.1 & FSM-GDOS / NVDI Bindings */
void     gem_v_cellarray(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4],
                         int16_t row_length, int16_t el_used, int16_t num_rows,
                         int16_t wrt_mode, const int16_t *colarray);
void     gem_vq_cellarray(gem_vdi_ctx_t *ctx, int16_t handle, const int16_t xy[4],
                          int16_t row_length, int16_t num_rows,
                          int16_t *el_used, int16_t *rows_used, int16_t *status,
                          int16_t *colarray);
int16_t  gem_vsin_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t dev_type, int16_t mode);
int16_t  gem_vqin_mode(gem_vdi_ctx_t *ctx, int16_t handle, int16_t dev_type);
int16_t  gem_vqt_justified(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                           const char *str, int16_t length, int16_t word_space,
                           int16_t char_space, int16_t *offsets_xy, int16_t max_chars);
int16_t  gem_vex_timv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                      gem_vdi_hook_fn *old_fn, void **old_user, int16_t *tick_ms);
void     gem_vex_butv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                      gem_vdi_hook_fn *old_fn, void **old_user);
void     gem_vex_motv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                      gem_vdi_hook_fn *old_fn, void **old_user);
void     gem_vex_curv(gem_vdi_ctx_t *ctx, int16_t handle, gem_vdi_hook_fn new_fn, void *new_user,
                      gem_vdi_hook_fn *old_fn, void **old_user);
int16_t  gem_v_bez_qual(gem_vdi_ctx_t *ctx, int16_t handle, int16_t prcnt);
int16_t  gem_v_set_app_buff(gem_vdi_ctx_t *ctx, int16_t handle, int32_t *buf, uint16_t cap_pts);
void     gem_v_etext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y,
                     const char *str, const int16_t *offsets_xy);
int16_t  gem_vs_grayoverride(gem_vdi_ctx_t *ctx, int16_t handle, int16_t gray_1000);
int16_t  gem_v_pat_rotate(gem_vdi_ctx_t *ctx, int16_t handle, int16_t angle_deg);
int16_t  gem_vsf_xperimeter(gem_vdi_ctx_t *ctx, int16_t handle, int16_t vis, int16_t style);
int16_t  gem_vst_ex_load_fonts(gem_vdi_ctx_t *ctx, int16_t handle, int16_t select,
                               int16_t font_max, int16_t font_free, int16_t *out_free);
void     gem_vq_scan(gem_vdi_ctx_t *ctx, int16_t handle, int16_t *g_slice, int16_t *g_page,
                     int16_t *a_slice, int16_t *a_page, int16_t *div_fac);
void     gem_vqt_f_extent(gem_vdi_ctx_t *ctx, int16_t handle, const char *str, int16_t extent[8]);
void     gem_v_ftext(gem_vdi_ctx_t *ctx, int16_t handle, int16_t x, int16_t y, const char *str);
void     gem_v_killoutline(gem_vdi_ctx_t *ctx, int16_t handle);
int16_t  gem_v_getoutline(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                          int16_t *xy_out, uint8_t *bez_out, int16_t max_pts);
int16_t  gem_vst_error(gem_vdi_ctx_t *ctx, int16_t handle, int16_t mode, int16_t *errorvar);
int16_t  gem_vst_arbpt(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                       int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h);
void     gem_vqt_advance(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t ch,
                         int16_t *x_adv, int16_t *y_adv, int16_t *x_rem, int16_t *y_rem);
int16_t  gem_vqt_devinfo(gem_vdi_ctx_t *ctx, int16_t handle, int16_t devnum,
                         int16_t *dev_open, char name_out[64]);
int16_t  gem_v_savecache(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t *buf, int16_t cap_bytes,
                         int16_t *entries_saved);
int16_t  gem_v_loadcache(gem_vdi_ctx_t *ctx, int16_t handle, const uint8_t *buf, int16_t len_bytes,
                         int16_t append_flag);
int16_t  gem_v_flushcache(gem_vdi_ctx_t *ctx, int16_t handle);
int16_t  gem_vst_setsize(gem_vdi_ctx_t *ctx, int16_t handle, int16_t point,
                         int16_t *char_w, int16_t *char_h, int16_t *cell_w, int16_t *cell_h);
int16_t  gem_vst_skew(gem_vdi_ctx_t *ctx, int16_t handle, int16_t skew_10);
int32_t  gem_vqt_cachesize(gem_vdi_ctx_t *ctx, int16_t handle, int16_t which_cache);

/* =========================================================================
 * Freestanding Zero-FPU FSMGDOS / NVDI / Operational Metacognition Kernels
 *
 * Effective C (2nd Ed.) UB-free contract:
 *   - Exact-width <stdint.h> types throughout
 *   - Explicit widening to int64_t / uint64_t before multiplication
 *   - Portable signed Euclidean floor division (zero signed >> assumptions)
 *   - Unsigned types exclusively for bitmasks and bit shifts
 *   - Zero libm, zero libc (nm -u == 0), zero heap, zero static .bss (bss == 0)
 * ========================================================================= */

#define GEM_VDI_FSM_Q14_SCALE          ((int64_t)16384)
#define GEM_VDI_FSM_Q14_HALF           ((int64_t)8192)
#define GEM_VDI_METACOG_Q15_SCALE      ((uint32_t)32768u)
#define GEM_VDI_DEFAULT_BEZ_PARAGRAPHS ((uint32_t)512u) /* 512 * 16 = 8192 bytes */

/* 1991 FSMGDOS p. 11 fixed-point coordinate pair (remainder mod 16384) */
typedef struct gem_vdi_fsm_int {
    int16_t value;
    int16_t remainder;
} gem_vdi_fsm_int_t;

typedef struct gem_vdi_fsm_cursor {
    int64_t x_q14;
    int64_t y_q14;
} gem_vdi_fsm_cursor_t;

typedef struct gem_vdi_vec2d {
    double x;
    double y;
} gem_vdi_vec2d_t;

typedef struct gem_vdi_cubic_bezier {
    gem_vdi_vec2d_t p0;
    gem_vdi_vec2d_t c1;
    gem_vdi_vec2d_t c2;
    gem_vdi_vec2d_t p3;
    double          sharpness;
    double          ratio_f;
} gem_vdi_cubic_bezier_t;

typedef struct gem_vdi_nvdi_cache_cfg {
    uint32_t attribut_bytes;
    uint32_t bitmap_bytes;
    uint32_t file_bytes;
    uint32_t kerning_bytes;
    uint32_t width_bytes;
} gem_vdi_nvdi_cache_cfg_t;

/* Pure-integer Operational Metacognition result (zero FPU) */
typedef struct gem_vdi_metacog_q_result {
    uint32_t scale;
    uint32_t n;
    uint32_t a_lo;             /* A_{tau_lo}(q) = |{i : q_i > tau_lo}| */
    uint32_t a_hi;             /* A_{tau_hi}(q) = |{i : q_i > tau_hi}| */
    uint32_t edge_band_count;  /* A_{tau_lo} - A_{tau_hi} */
    uint64_t k_id_sum_q;       /* sum q_i (exact layer-cake integral * scale) */
    uint64_t k_band_sum_q;     /* sum (min(q_i, tau_hi) - min(q_i, tau_lo)) */
    uint64_t m2_q;             /* floor((sum q_i^2) / scale) [64-bit exact] */
    uint64_t m2_per_term_q;    /* sum floor(q_i^2 / scale) [ZoeCard INS 0x03 0-LSB match] */
    uint64_t m2_exact_num;     /* sum q_i^2 (exact integer numerator over scale^2) */
    uint64_t m4_scaled_q;      /* sum floor((q_i^2 / scale)^2 / scale) */
    bool     markov_strict_ok; /* tau_lo * a_lo < k_id_sum_q when tau_lo > 0 */
} gem_vdi_metacog_q_result_t;

/* Pure-integer Stencil-vs-AA Aliasing Envelope audit (Theorem 6) */
typedef struct gem_vdi_stencil_aliasing_audit {
    uint32_t n_pixels;
    uint32_t a_half;             /* FSMGDOS 1-bit lit pixels: |{i : c_i > 8192}| */
    uint32_t a_eps;              /* Overestimated conservative rasterization */
    uint32_t a_one_minus_eps;    /* Underestimated conservative rasterization */
    uint32_t edge_band_pixels;   /* a_eps - a_one_minus_eps */
    uint64_t k_id_q14;           /* Analytic GPU ink mass * 16384 = sum c_i */
    uint64_t abs_area_err_q14;   /* |a_half * 16384 - k_id_q14| */
    uint64_t bound_rhs_q14;      /* 8192 * edge_band + eps * (N - edge_band) */
    bool     theorem6_holds;     /* abs_area_err_q14 <= bound_rhs_q14 */
} gem_vdi_stencil_aliasing_audit_t;

/* --- 1. FSMGDOS Q14 arithmetic, rounding, cursor & Bezier --- */
int64_t           gem_vdi_fsm_floor_div_i64(int64_t num, int64_t den);
int64_t           gem_vdi_fsm_q14_from_parts(gem_vdi_fsm_int_t v);
gem_vdi_fsm_int_t gem_vdi_fsm_q14_to_parts(int64_t q14);
int64_t           gem_vdi_fsm_q14_round_half_up(int64_t q14);
void              gem_vdi_fsm_cursor_init(gem_vdi_fsm_cursor_t *cur, int32_t x_px, int32_t y_px);
void              gem_vdi_fsm_cursor_advance(gem_vdi_fsm_cursor_t *cur,
                                             int16_t adv_x, int16_t adv_y,
                                             int16_t rem_x, int16_t rem_y);
int32_t           gem_vdi_fsm_cursor_x_px(const gem_vdi_fsm_cursor_t *cur);
int32_t           gem_vdi_fsm_cursor_y_px(const gem_vdi_fsm_cursor_t *cur);

bool              gem_vdi_fsm_conic_to_cubic(gem_vdi_vec2d_t p0, gem_vdi_vec2d_t pt,
                                             gem_vdi_vec2d_t p2, double sharp_sq,
                                             gem_vdi_cubic_bezier_t *out);
uint32_t          gem_vdi_fsm_bez_segment_count(uint8_t depth);
uint32_t          gem_vdi_fsm_bez_flag_words(uint32_t n_vertices);
uint64_t          gem_vdi_fsm_app_buff_bytes(uint32_t nparagraphs);
int32_t           gem_vdi_fsm_vsl_width_snap(int32_t requested_width);
size_t            gem_vdi_fsm_bez_flatten_cubic(const gem_vdi_cubic_bezier_t *curve, uint8_t depth,
                                                gem_vdi_vec2d_t *out_pts, size_t max_pts);
bool              gem_vdi_fsm_bez_fits_buffer(uint32_t n_curves, uint8_t depth,
                                              uint32_t nparagraphs, uint64_t *bytes_needed);
uint64_t          gem_vdi_fsm_misc_cache_bytes(uint32_t width, uint32_t height);

/* --- 2. NVDI Raster, MFDB, Layout Transforms & Caches --- */
uint32_t          gem_vdi_nvdi_mfdb_wdwidth(uint32_t fd_w);
uint64_t          gem_vdi_nvdi_rop2_u64(uint8_t mode, uint64_t src, uint64_t dst);
void              gem_vdi_nvdi_rop2_buffer(uint8_t mode, const uint64_t *src, uint64_t *dst,
                                           size_t n_words);
uint32_t          gem_vdi_nvdi_vswr_pixel(uint8_t mode, uint32_t src, uint32_t dst, uint32_t fg);
bool              gem_vdi_nvdi_vr_trnfm_interleaved_to_standard(const uint16_t *src, uint16_t *dst,
                                                                uint32_t wdwidth, uint32_t height,
                                                                uint32_t nplanes);
bool              gem_vdi_nvdi_vr_trnfm_standard_to_interleaved(const uint16_t *src, uint16_t *dst,
                                                                uint32_t wdwidth, uint32_t height,
                                                                uint32_t nplanes);
bool              gem_vdi_nvdi_interleaved_to_packed8(const uint16_t *src, uint8_t *dst,
                                                      uint32_t width, uint32_t height,
                                                      uint32_t nplanes);
bool              gem_vdi_nvdi_packed8_to_interleaved(const uint8_t *src, uint16_t *dst,
                                                      uint32_t width, uint32_t height,
                                                      uint32_t nplanes);
uint64_t          gem_vdi_nvdi_cache_total_bytes(const gem_vdi_nvdi_cache_cfg_t *cfg);
bool              gem_vdi_nvdi_cache_meets_minimums(const gem_vdi_nvdi_cache_cfg_t *cfg);
uint64_t          gem_vdi_nvdi_print_data_scale_bytes(uint64_t base_bytes, uint32_t base_dpi,
                                                      uint32_t target_dpi);

/* --- 3. Zero-FPU Operational Metacognition & Accessible Volume --- */
uint32_t          gem_vdi_metacog_popcount_u64(uint64_t x);
uint32_t          gem_vdi_metacog_bitmask_a_tau_u16(const uint16_t *q, size_t n, uint16_t tau_q,
                                                    uint64_t *out_masks, size_t max_masks);
bool              gem_vdi_metacog_bandpass_eval_q(const uint16_t *q, size_t n, uint32_t scale,
                                                  uint16_t tau_lo, uint16_t tau_hi,
                                                  gem_vdi_metacog_q_result_t *out);
bool              gem_vdi_metacog_stencil_aliasing_audit_q14(const uint16_t *cov_q14, size_t n,
                                                             uint16_t eps_q14,
                                                             gem_vdi_stencil_aliasing_audit_t *out);

/* --- 4. GEM / Artline 2.0 Appendix A Charset LUTs (International, Symbol 128, Wombats 129/131) --- */
#define GEM_VDI_CHARSET_INTERNATIONAL 0u
#define GEM_VDI_CHARSET_SYMBOL        1u
#define GEM_VDI_CHARSET_WOMBATS       2u

#define GEM_VDI_DIALECT_ARTLINE       0u
#define GEM_VDI_DIALECT_VENTURA_PT2   1u

#define GEM_VDI_FONT_ID_SYMBOL        128u
#define GEM_VDI_FONT_ID_WOMBATS       129u
#define GEM_VDI_FONT_ID_WOMBATS_ALIAS 131u

uint8_t           gem_vdi_charset_for_font_id(int16_t font_id);
uint16_t          gem_vdi_code_to_unicode(uint8_t charset, uint8_t code, uint8_t dialect);
int16_t           gem_vdi_unicode_to_code(uint8_t charset, uint16_t codepoint, uint8_t dialect);
int32_t           gem_vdi_set_text_dialect(gem_vdi_ctx_t *ctx, int16_t handle, uint8_t dialect);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_VDI_H */
