/*
 * Zero-Heap Freestanding C99 Digital Research GEM VDI Graphics Engine
 * Grounded in Balma & Fitler (1986), "Programmer's Guide to GEM" (Ch 3, 5, 6, App B/F).
 */

#include "dri_gem_vdi.h"

#include <string.h>

/* Default 16-color GEM VDI ARGB32 palette (0=White, 1=Black, 4=Blue, 7=Pink/Magenta, ...) */
static const uint32_t k_vdi_default_palette[16] = {
    0xFFFFFFFFu, 0xFF0F1117u, 0xFFD92938u, 0xFF1FAD57u,
    0xFF266BEBu, 0xFF14B8CCu, 0xFFF0C71Fu, 0xFFDB389Eu,
    0xFFC2C7D1u, 0xFF6B7380u, 0xFF941A24u, 0xFF147038u,
    0xFF143894u, 0xFF0D7080u, 0xFF9E800Fu, 0xFF8A1F61u
};

/* Compact 5x7 uppercase + digit + symbol bitmap font (static const .rodata, zero heap).
 * Each glyph is 5 bytes (columns 0..4, LSB = top row 0..6), mapped across ASCII 32..95. */
static const uint8_t k_font5x7[64][5] = {
    {0x00,0x00,0x00,0x00,0x00}, /* ' ' */
    {0x00,0x00,0x5F,0x00,0x00}, /* '!' */
    {0x00,0x07,0x00,0x07,0x00}, /* '"' */
    {0x14,0x7F,0x14,0x7F,0x14}, /* '#' */
    {0x24,0x2A,0x7F,0x2A,0x12}, /* '$' */
    {0x23,0x13,0x08,0x64,0x62}, /* '%' */
    {0x36,0x49,0x55,0x22,0x50}, /* '&' */
    {0x00,0x05,0x03,0x00,0x00}, /* '\'' */
    {0x00,0x1C,0x22,0x41,0x00}, /* '(' */
    {0x00,0x41,0x22,0x1C,0x00}, /* ')' */
    {0x14,0x08,0x3E,0x08,0x14}, /* '*' */
    {0x08,0x08,0x3E,0x08,0x08}, /* '+' */
    {0x00,0x50,0x30,0x00,0x00}, /* ',' */
    {0x08,0x08,0x08,0x08,0x08}, /* '-' */
    {0x00,0x60,0x60,0x00,0x00}, /* '.' */
    {0x20,0x10,0x08,0x04,0x02}, /* '/' */
    {0x3E,0x51,0x49,0x45,0x3E}, /* '0' */
    {0x00,0x42,0x7F,0x40,0x00}, /* '1' */
    {0x42,0x61,0x51,0x49,0x46}, /* '2' */
    {0x21,0x41,0x45,0x4B,0x31}, /* '3' */
    {0x18,0x14,0x12,0x7F,0x10}, /* '4' */
    {0x27,0x45,0x45,0x45,0x39}, /* '5' */
    {0x3C,0x4A,0x49,0x49,0x30}, /* '6' */
    {0x01,0x71,0x09,0x05,0x03}, /* '7' */
    {0x36,0x49,0x49,0x49,0x36}, /* '8' */
    {0x06,0x49,0x49,0x29,0x1E}, /* '9' */
    {0x00,0x36,0x36,0x00,0x00}, /* ':' */
    {0x00,0x56,0x36,0x00,0x00}, /* ';' */
    {0x08,0x14,0x22,0x41,0x00}, /* '<' */
    {0x14,0x14,0x14,0x14,0x14}, /* '=' */
    {0x00,0x41,0x22,0x14,0x08}, /* '>' */
    {0x02,0x01,0x51,0x09,0x06}, /* '?' */
    {0x32,0x49,0x79,0x41,0x3E}, /* '@' */
    {0x7E,0x11,0x11,0x11,0x7E}, /* 'A' */
    {0x7F,0x49,0x49,0x49,0x36}, /* 'B' */
    {0x3E,0x41,0x41,0x41,0x22}, /* 'C' */
    {0x7F,0x41,0x41,0x22,0x1C}, /* 'D' */
    {0x7F,0x49,0x49,0x49,0x41}, /* 'E' */
    {0x7F,0x09,0x09,0x09,0x01}, /* 'F' */
    {0x3E,0x41,0x49,0x49,0x7A}, /* 'G' */
    {0x7F,0x08,0x08,0x08,0x7F}, /* 'H' */
    {0x00,0x41,0x7F,0x41,0x00}, /* 'I' */
    {0x20,0x40,0x41,0x3F,0x01}, /* 'J' */
    {0x7F,0x08,0x14,0x22,0x41}, /* 'K' */
    {0x7F,0x40,0x40,0x40,0x40}, /* 'L' */
    {0x7F,0x02,0x0C,0x02,0x7F}, /* 'M' */
    {0x7F,0x04,0x08,0x10,0x7F}, /* 'N' */
    {0x3E,0x41,0x41,0x41,0x3E}, /* 'O' */
    {0x7F,0x09,0x09,0x09,0x06}, /* 'P' */
    {0x3E,0x41,0x51,0x21,0x5E}, /* 'Q' */
    {0x7F,0x09,0x19,0x29,0x46}, /* 'R' */
    {0x46,0x49,0x49,0x49,0x31}, /* 'S' */
    {0x01,0x01,0x7F,0x01,0x01}, /* 'T' */
    {0x3F,0x40,0x40,0x40,0x3F}, /* 'U' */
    {0x1F,0x20,0x40,0x20,0x1F}, /* 'V' */
    {0x3F,0x40,0x38,0x40,0x3F}, /* 'W' */
    {0x63,0x14,0x08,0x14,0x63}, /* 'X' */
    {0x07,0x08,0x70,0x08,0x07}, /* 'Y' */
    {0x61,0x51,0x49,0x45,0x43}, /* 'Z' */
    {0x00,0x7F,0x41,0x41,0x00}, /* '[' */
    {0x02,0x04,0x08,0x10,0x20}, /* '\\' */
    {0x00,0x41,0x41,0x7F,0x00}, /* ']' */
    {0x04,0x02,0x01,0x02,0x04}, /* '^' */
    {0x40,0x40,0x40,0x40,0x40}  /* '_' */
};

/* =========================================================================
 * GRECT Geometry Helpers (Balma & Fitler Ch 4/5)
 * ========================================================================= */

int dri_rc_intersect(const dri_grect_t *p1, dri_grect_t *p2) {
    int32_t tx, ty, tw, th;
    if (!p1 || !p2) {
        return 0;
    }
    tx = (p2->g_x > p1->g_x) ? p2->g_x : p1->g_x;
    ty = (p2->g_y > p1->g_y) ? p2->g_y : p1->g_y;
    tw = ((int32_t)p2->g_x + p2->g_w < (int32_t)p1->g_x + p1->g_w)
             ? ((int32_t)p2->g_x + p2->g_w)
             : ((int32_t)p1->g_x + p1->g_w);
    th = ((int32_t)p2->g_y + p2->g_h < (int32_t)p1->g_y + p1->g_h)
             ? ((int32_t)p2->g_y + p2->g_h)
             : ((int32_t)p1->g_y + p1->g_h);
    p2->g_x = (int16_t)tx;
    p2->g_y = (int16_t)ty;
    p2->g_w = (int16_t)((tw > tx) ? (tw - tx) : 0);
    p2->g_h = (int16_t)((th > ty) ? (th - ty) : 0);
    return (tw > tx) && (th > ty);
}

int dri_rc_equal(const dri_grect_t *p1, const dri_grect_t *p2) {
    if (!p1 || !p2) {
        return 0;
    }
    return (p1->g_x == p2->g_x) && (p1->g_y == p2->g_y) &&
           (p1->g_w == p2->g_w) && (p1->g_h == p2->g_h);
}

void dri_rc_copy(const dri_grect_t *src, dri_grect_t *dst) {
    if (src && dst) {
        *dst = *src;
    }
}

void dri_grect_to_array(const dri_grect_t *area, int16_t xy[4]) {
    if (!area || !xy) {
        return;
    }
    xy[0] = area->g_x;
    xy[1] = area->g_y;
    xy[2] = (int16_t)(area->g_x + area->g_w - 1);
    xy[3] = (int16_t)(area->g_y + area->g_h - 1);
}

int16_t dri_align_x(int16_t x) {
    /* Balma & Fitler DEMO align_x(): snap to 16-pixel word boundary */
    uint16_t ux = (uint16_t)x;
    return (int16_t)((ux & 0xFFF0u) + ((ux & 0x000Cu) ? 0x0010u : 0u));
}

/* =========================================================================
 * Internal Pixel Accessors & 16-Op Boolean Logic
 * ========================================================================= */

static const dri_mfdb_t *resolve_src_mfdb(const dri_vdi_ctx_t *ctx, const dri_mfdb_t *m) {
    return (m && m->fd_addr != NULL) ? m : &ctx->screen;
}

static dri_mfdb_t *resolve_dst_mfdb(dri_vdi_ctx_t *ctx, dri_mfdb_t *m) {
    return (m && m->fd_addr != NULL) ? m : &ctx->screen;
}

static uint32_t mfdb_get_px(const dri_mfdb_t *m, int32_t x, int32_t y) {
    if (!m || !m->fd_addr || x < 0 || y < 0 || x >= m->fd_w || y >= m->fd_h) {
        return 0u;
    }
    if (m->fd_nplanes == 32u) {
        const uint32_t *p = (const uint32_t *)m->fd_addr;
        return p[(size_t)y * (size_t)m->fd_w + (size_t)x];
    }
    if (m->fd_nplanes == 8u) {
        const uint8_t *p = (const uint8_t *)m->fd_addr;
        return (uint32_t)p[(size_t)y * (size_t)m->fd_w + (size_t)x];
    }
    /* 1-bit monochrome MSB-leftmost word-aligned raster */
    {
        const uint16_t *p = (const uint16_t *)m->fd_addr;
        uint32_t wd = (uint32_t)m->fd_wdwidth ? (uint32_t)m->fd_wdwidth : (((uint32_t)m->fd_w + 15u) >> 4);
        uint16_t word = p[(size_t)y * (size_t)wd + (size_t)(x >> 4)];
        return (uint32_t)((word >> (15 - (x & 15))) & 1u);
    }
}

static void mfdb_set_px(dri_mfdb_t *m, int32_t x, int32_t y, uint32_t val) {
    if (!m || !m->fd_addr || x < 0 || y < 0 || x >= m->fd_w || y >= m->fd_h) {
        return;
    }
    if (m->fd_nplanes == 32u) {
        uint32_t *p = (uint32_t *)m->fd_addr;
        p[(size_t)y * (size_t)m->fd_w + (size_t)x] = val;
        return;
    }
    if (m->fd_nplanes == 8u) {
        uint8_t *p = (uint8_t *)m->fd_addr;
        p[(size_t)y * (size_t)m->fd_w + (size_t)x] = (uint8_t)(val & 0xFFu);
        return;
    }
    {
        uint16_t *p = (uint16_t *)m->fd_addr;
        uint32_t wd = (uint32_t)m->fd_wdwidth ? (uint32_t)m->fd_wdwidth : (((uint32_t)m->fd_w + 15u) >> 4);
        uint16_t bit = (uint16_t)(1u << (15 - (x & 15)));
        size_t idx = (size_t)y * (size_t)wd + (size_t)(x >> 4);
        if (val & 1u) {
            p[idx] |= bit;
        } else {
            p[idx] &= (uint16_t)(~bit);
        }
    }
}

static uint32_t apply_logic_op(int32_t op, uint32_t s, uint32_t d, uint32_t mask) {
    uint32_t res = d;
    switch (op & 15) {
        case DRI_ALL_WHITE:  res = 0u; break;
        case DRI_S_AND_D:    res = s & d; break;
        case DRI_S_AND_NOTD: res = s & (~d); break;
        case DRI_S_ONLY:     res = s; break;
        case DRI_NOTS_AND_D: res = (~s) & d; break;
        case DRI_D_ONLY:     res = d; break;
        case DRI_S_XOR_D:    res = s ^ d; break;
        case DRI_S_OR_D:     res = s | d; break;
        case DRI_NOT_SORD:   res = ~(s | d); break;
        case DRI_NOT_SXORD:  res = ~(s ^ d); break;
        case DRI_D_INVERT:   res = ~d; break;
        case DRI_S_OR_NOTD:  res = s | (~d); break;
        case DRI_NOT_S:      res = ~s; break;
        case DRI_NOTS_OR_D:  res = (~s) | d; break;
        case DRI_NOT_SANDD:  res = ~(s & d); break;
        case DRI_ALL_BLACK:  res = mask; break;
        default:             res = d; break;
    }
    return res & mask;
}

static uint32_t plane_mask(uint16_t nplanes) {
    if (nplanes == 32u) return 0xFFFFFFFFu;
    if (nplanes == 8u)  return 0xFFu;
    return 1u;
}

static int point_in_clip(dri_vdi_ctx_t *ctx, const dri_vdi_vwk_t *vwk,
                         const dri_mfdb_t *dst, int32_t x, int32_t y) {
    if (x < 0 || y < 0 || x >= dst->fd_w || y >= dst->fd_h) {
        ctx->clipped_pixels_prevented++;
        return 0;
    }
    if (vwk && vwk->clip_on) {
        if (x < vwk->clip_rect.g_x || y < vwk->clip_rect.g_y ||
            x >= (int32_t)vwk->clip_rect.g_x + vwk->clip_rect.g_w ||
            y >= (int32_t)vwk->clip_rect.g_y + vwk->clip_rect.g_h) {
            ctx->clipped_pixels_prevented++;
            return 0;
        }
    }
    return 1;
}

static dri_vdi_vwk_t *get_vwk(dri_vdi_ctx_t *ctx, int32_t handle) {
    if (!ctx || handle < 1 || handle > (int32_t)DRI_VDI_MAX_VWKS) {
        return NULL;
    }
    if (!ctx->vwks[handle - 1].active) {
        return NULL;
    }
    return &ctx->vwks[handle - 1];
}

static void put_clipped_px(dri_vdi_ctx_t *ctx, const dri_vdi_vwk_t *vwk,
                           dri_mfdb_t *dst, int32_t x, int32_t y, uint32_t color) {
    if (!point_in_clip(ctx, vwk, dst, x, y)) {
        return;
    }
    uint32_t mask = plane_mask(dst->fd_nplanes);
    if (vwk->wr_mode == DRI_MD_XOR) {
        uint32_t cur = mfdb_get_px(dst, x, y);
        mfdb_set_px(dst, x, y, (cur ^ color) & mask);
    } else {
        mfdb_set_px(dst, x, y, color & mask);
    }
}

/* =========================================================================
 * Workstation & Capability Lifecycle
 * ========================================================================= */

int32_t dri_vdi_init(dri_vdi_ctx_t *ctx, void *fb_addr, uint16_t width, uint16_t height, uint16_t nplanes) {
    if (!ctx || width == 0u || height == 0u) {
        return DRI_VDI_ERR_INVAL;
    }
    if (nplanes != 1u && nplanes != 8u && nplanes != 32u) {
        return DRI_VDI_ERR_INVAL;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->screen.fd_addr    = fb_addr;
    ctx->screen.fd_w       = width;
    ctx->screen.fd_h       = height;
    ctx->screen.fd_wdwidth = (uint16_t)((width + 15u) >> 4);
    ctx->screen.fd_stand   = 0u;
    ctx->screen.fd_nplanes = nplanes;
    ctx->pixel_w_um        = 264u; /* ~96 DPI square pixels */
    ctx->pixel_h_um        = 264u;
    memcpy(ctx->palette, k_vdi_default_palette, sizeof(ctx->palette));
    ctx->cursor.form       = DRI_MOUSE_ARROW;
    ctx->cursor.hide_depth = 0u;

    /* Hard-lock all 7 non-clinical constitutional invariants */
    ctx->advisory_only               = 1u;
    ctx->clinical_action_authorized  = 0u;
    ctx->cure_claim                  = 0u;
    ctx->wet_lab_validation_required = 1u;
    ctx->sentience_claimed           = 0u;
    ctx->zoe_clone_claimed           = 0u;
    ctx->l5_agi_qualified            = 0u;
    return DRI_VDI_OK;
}

int32_t dri_vdi_opnvwk(dri_vdi_ctx_t *ctx, int32_t *out_handle) {
    uint32_t i;
    if (!ctx || !out_handle) {
        return DRI_VDI_ERR_INVAL;
    }
    for (i = 0u; i < DRI_VDI_MAX_VWKS; ++i) {
        if (!ctx->vwks[i].active) {
            dri_vdi_vwk_t *v = &ctx->vwks[i];
            memset(v, 0, sizeof(*v));
            v->active         = 1u;
            v->clip_on        = 1u;
            v->wr_mode        = DRI_MD_REPLACE;
            v->fill_interior  = 1u;
            v->fill_style     = 1u;
            v->fill_perimeter = 1u;
            v->line_type      = 1u;
            v->line_color     = (ctx->screen.fd_nplanes == 32u) ? ctx->palette[1] : 1u;
            v->fill_color     = (ctx->screen.fd_nplanes == 32u) ? ctx->palette[4] : 1u;
            v->text_color     = (ctx->screen.fd_nplanes == 32u) ? ctx->palette[1] : 1u;
            v->clip_rect.g_x  = 0;
            v->clip_rect.g_y  = 0;
            v->clip_rect.g_w  = (int16_t)ctx->screen.fd_w;
            v->clip_rect.g_h  = (int16_t)ctx->screen.fd_h;
            *out_handle = (int32_t)(i + 1u);
            return DRI_VDI_OK;
        }
    }
    return DRI_VDI_ERR_FULL;
}

int32_t dri_vdi_clsvwk(dri_vdi_ctx_t *ctx, int32_t handle) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v) {
        return DRI_VDI_ERR_HANDLE;
    }
    v->active = 0u;
    return DRI_VDI_OK;
}

int32_t dri_vdi_vq_extnd(const dri_vdi_ctx_t *ctx, int32_t handle, int32_t owflag, int16_t work_out[57]) {
    if (!ctx || !work_out || handle < 1 || handle > (int32_t)DRI_VDI_MAX_VWKS || !ctx->vwks[handle - 1].active) {
        return DRI_VDI_ERR_HANDLE;
    }
    memset(work_out, 0, sizeof(int16_t) * 57u);
    if (owflag == 0) {
        work_out[0]  = (int16_t)(ctx->screen.fd_w - 1u);
        work_out[1]  = (int16_t)(ctx->screen.fd_h - 1u);
        work_out[3]  = (int16_t)ctx->pixel_w_um;
        work_out[4]  = (int16_t)ctx->pixel_h_um;
        work_out[13] = (ctx->screen.fd_nplanes == 1u) ? 2 : 16; /* simultaneous colors */
        work_out[35] = (ctx->screen.fd_nplanes > 1u) ? 1 : 0;   /* color flag */
        work_out[39] = 16;                                      /* palette entries */
    } else {
        /* Extended inquire (Balma & Fitler Table 3.9) */
        work_out[0]  = 4;                                       /* raster screen + alpha */
        work_out[1]  = 0;                                       /* no bg color levels */
        work_out[2]  = 0x1F;                                    /* text effects mask */
        work_out[3]  = 1;                                       /* raster scaling */
        work_out[4]  = (int16_t)ctx->screen.fd_nplanes;         /* CRITICAL: bit-plane count */
        work_out[5]  = 1;                                       /* CLUT supported */
        work_out[6]  = 1000;                                    /* 16x16 raster ops/sec nominal */
        work_out[14] = 128;                                     /* max ptsin vertices */
        work_out[15] = 128;                                     /* max intin elements */
        work_out[19] = 1;                                       /* clipping active */
    }
    return DRI_VDI_OK;
}

/* =========================================================================
 * Attributes, Clipping & Cursor Save-Under (M_OFF / M_ON)
 * ========================================================================= */

int32_t dri_vdi_vs_clip(dri_vdi_ctx_t *ctx, int32_t handle, int32_t enable, const dri_grect_t *rect) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v) {
        return DRI_VDI_ERR_HANDLE;
    }
    v->clip_on = enable ? 1u : 0u;
    if (enable && rect) {
        dri_grect_t scr = {0, 0, (int16_t)ctx->screen.fd_w, (int16_t)ctx->screen.fd_h};
        dri_grect_t clp = *rect;
        if (dri_rc_intersect(&scr, &clp)) {
            v->clip_rect = clp;
        } else {
            v->clip_rect.g_x = 0;
            v->clip_rect.g_y = 0;
            v->clip_rect.g_w = 0;
            v->clip_rect.g_h = 0;
        }
    }
    return DRI_VDI_OK;
}

int32_t dri_vdi_vswr_mode(dri_vdi_ctx_t *ctx, int32_t handle, int32_t mode) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v || mode < DRI_MD_REPLACE || mode > DRI_MD_ERASE) {
        return DRI_VDI_ERR_INVAL;
    }
    v->wr_mode = (uint8_t)mode;
    return DRI_VDI_OK;
}

int32_t dri_vdi_vsf_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v) return DRI_VDI_ERR_HANDLE;
    v->fill_color = color;
    return DRI_VDI_OK;
}

int32_t dri_vdi_vsl_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v) return DRI_VDI_ERR_HANDLE;
    v->line_color = color;
    return DRI_VDI_OK;
}

int32_t dri_vdi_vst_color(dri_vdi_ctx_t *ctx, int32_t handle, uint32_t color) {
    dri_vdi_vwk_t *v = get_vwk(ctx, handle);
    if (!v) return DRI_VDI_ERR_HANDLE;
    v->text_color = color;
    return DRI_VDI_OK;
}

static void cursor_restore_under(dri_vdi_ctx_t *ctx) {
    uint32_t dy, dx;
    if (!ctx->cursor.saved_valid || !ctx->screen.fd_addr) {
        return;
    }
    for (dy = 0u; dy < DRI_VDI_CURSOR_SIZE; ++dy) {
        for (dx = 0u; dx < DRI_VDI_CURSOR_SIZE; ++dx) {
            int32_t px = (int32_t)ctx->cursor.x + (int32_t)dx;
            int32_t py = (int32_t)ctx->cursor.y + (int32_t)dy;
            if (px >= 0 && py >= 0 && px < ctx->screen.fd_w && py < ctx->screen.fd_h) {
                mfdb_set_px(&ctx->screen, px, py, ctx->cursor.save_under[dy * DRI_VDI_CURSOR_SIZE + dx]);
            }
        }
    }
    ctx->cursor.saved_valid = 0u;
}

static void cursor_save_and_draw(dri_vdi_ctx_t *ctx) {
    uint32_t dy, dx;
    uint32_t fg;
    if (!ctx->screen.fd_addr || ctx->cursor.hide_depth > 0u) {
        return;
    }
    fg = (ctx->screen.fd_nplanes == 32u) ? ctx->palette[1] : 1u;
    for (dy = 0u; dy < DRI_VDI_CURSOR_SIZE; ++dy) {
        for (dx = 0u; dx < DRI_VDI_CURSOR_SIZE; ++dx) {
            int32_t px = (int32_t)ctx->cursor.x + (int32_t)dx;
            int32_t py = (int32_t)ctx->cursor.y + (int32_t)dy;
            uint32_t orig = mfdb_get_px(&ctx->screen, px, py);
            ctx->cursor.save_under[dy * DRI_VDI_CURSOR_SIZE + dx] = orig;
            /* Minimal crisp arrow diagonal + shaft inside 16x16 sprite */
            if (px >= 0 && py >= 0 && px < ctx->screen.fd_w && py < ctx->screen.fd_h) {
                if (dx == 0u || dy == dx || (dy == 10u && dx <= 6u)) {
                    mfdb_set_px(&ctx->screen, px, py, fg);
                }
            }
        }
    }
    ctx->cursor.saved_valid = 1u;
}

int32_t dri_vdi_graf_mouse(dri_vdi_ctx_t *ctx, int32_t monumber, int16_t x, int16_t y) {
    if (!ctx) {
        return DRI_VDI_ERR_INVAL;
    }
    if (monumber == DRI_MOUSE_M_OFF) {
        if (ctx->cursor.hide_depth == 0u) {
            cursor_restore_under(ctx);
        }
        ctx->cursor.hide_depth++;
        return DRI_VDI_OK;
    }
    if (monumber == DRI_MOUSE_M_ON) {
        if (ctx->cursor.hide_depth > 0u) {
            ctx->cursor.hide_depth--;
        }
        if (ctx->cursor.hide_depth == 0u) {
            cursor_save_and_draw(ctx);
        }
        return DRI_VDI_OK;
    }
    /* Reposition / change cursor form cleanly using save-under */
    if (ctx->cursor.hide_depth == 0u) {
        cursor_restore_under(ctx);
    }
    ctx->cursor.form = (int16_t)monumber;
    ctx->cursor.x    = x;
    ctx->cursor.y    = y;
    if (ctx->cursor.hide_depth == 0u) {
        cursor_save_and_draw(ctx);
    }
    return DRI_VDI_OK;
}

/* =========================================================================
 * Load-Time Format Transform (vr_trnfm) & Raster Ops (vro_cpyfm / vrt_cpyfm)
 * ========================================================================= */

int32_t dri_vdi_vr_trnfm(const dri_mfdb_t *src, dri_mfdb_t *dst) {
    uint32_t x, y;
    if (!src || !dst || !src->fd_addr || !dst->fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    if (src->fd_w != dst->fd_w || src->fd_h != dst->fd_h) {
        return DRI_VDI_ERR_BOUNDS;
    }
    /* Convert standard planar (fd_stand=1, sequential 1-bit planes) <-> chunky device (fd_stand=0) */
    if (src->fd_stand == 1u && dst->fd_stand == 0u) {
        uint32_t wd = (uint32_t)src->fd_wdwidth ? (uint32_t)src->fd_wdwidth : (((uint32_t)src->fd_w + 15u) >> 4);
        size_t plane_words = (size_t)wd * (size_t)src->fd_h;
        const uint16_t *sp = (const uint16_t *)src->fd_addr;
        uint16_t npl = (src->fd_nplanes > 8u) ? 8u : src->fd_nplanes;
        for (y = 0u; y < src->fd_h; ++y) {
            for (x = 0u; x < src->fd_w; ++x) {
                uint32_t px = 0u;
                uint16_t p;
                for (p = 0u; p < npl; ++p) {
                    uint16_t word = sp[(size_t)p * plane_words + (size_t)y * (size_t)wd + (size_t)(x >> 4)];
                    if ((word >> (15u - (x & 15u))) & 1u) {
                        px |= (1u << p);
                    }
                }
                mfdb_set_px(dst, (int32_t)x, (int32_t)y, px);
            }
        }
        return DRI_VDI_OK;
    }
    if (src->fd_stand == 0u && dst->fd_stand == 1u) {
        uint32_t wd = (uint32_t)dst->fd_wdwidth ? (uint32_t)dst->fd_wdwidth : (((uint32_t)dst->fd_w + 15u) >> 4);
        size_t plane_words = (size_t)wd * (size_t)dst->fd_h;
        uint16_t *dp = (uint16_t *)dst->fd_addr;
        uint16_t npl = (dst->fd_nplanes > 8u) ? 8u : dst->fd_nplanes;
        memset(dp, 0, plane_words * (size_t)npl * sizeof(uint16_t));
        for (y = 0u; y < src->fd_h; ++y) {
            for (x = 0u; x < src->fd_w; ++x) {
                uint32_t px = mfdb_get_px(src, (int32_t)x, (int32_t)y);
                uint16_t p;
                for (p = 0u; p < npl; ++p) {
                    if ((px >> p) & 1u) {
                        dp[(size_t)p * plane_words + (size_t)y * (size_t)wd + (size_t)(x >> 4)] |=
                            (uint16_t)(1u << (15u - (x & 15u)));
                    }
                }
            }
        }
        return DRI_VDI_OK;
    }
    /* Same format copy */
    for (y = 0u; y < src->fd_h; ++y) {
        for (x = 0u; x < src->fd_w; ++x) {
            mfdb_set_px(dst, (int32_t)x, (int32_t)y, mfdb_get_px(src, (int32_t)x, (int32_t)y));
        }
    }
    return DRI_VDI_OK;
}

static int clip_blit_rects(dri_vdi_ctx_t *ctx, const dri_vdi_vwk_t *vwk,
                           const dri_mfdb_t *sm, const dri_mfdb_t *dm,
                           const dri_grect_t *src_rect, const dri_grect_t *dst_rect,
                           int32_t *out_sx, int32_t *out_sy, int32_t *out_dx, int32_t *out_dy,
                           int32_t *out_w, int32_t *out_h) {
    int32_t w = (src_rect->g_w < dst_rect->g_w) ? src_rect->g_w : dst_rect->g_w;
    int32_t h = (src_rect->g_h < dst_rect->g_h) ? src_rect->g_h : dst_rect->g_h;
    int32_t sx = src_rect->g_x, sy = src_rect->g_y;
    int32_t dx = dst_rect->g_x, dy = dst_rect->g_y;
    dri_grect_t dm_bounds = {0, 0, (int16_t)dm->fd_w, (int16_t)dm->fd_h};
    dri_grect_t dbox = {(int16_t)dx, (int16_t)dy, (int16_t)w, (int16_t)h};
    int32_t orig_area = (w > 0 && h > 0) ? (w * h) : 0;

    if (w <= 0 || h <= 0) return 0;
    if (!dri_rc_intersect(&dm_bounds, &dbox)) {
        ctx->clipped_pixels_prevented += (uint32_t)orig_area;
        return 0;
    }
    if (vwk->clip_on && !dri_rc_intersect(&vwk->clip_rect, &dbox)) {
        ctx->clipped_pixels_prevented += (uint32_t)orig_area;
        return 0;
    }
    sx += (int32_t)dbox.g_x - dx;
    sy += (int32_t)dbox.g_y - dy;
    dx = dbox.g_x;
    dy = dbox.g_y;
    w  = dbox.g_w;
    h  = dbox.g_h;
    if (sm != NULL) {
        if (sx < 0) { int32_t d = -sx; sx = 0; dx += d; w -= d; }
        if (sy < 0) { int32_t d = -sy; sy = 0; dy += d; h -= d; }
        if (sx + w > (int32_t)sm->fd_w) w = (int32_t)sm->fd_w - sx;
        if (sy + h > (int32_t)sm->fd_h) h = (int32_t)sm->fd_h - sy;
    }
    if (w <= 0 || h <= 0) {
        ctx->clipped_pixels_prevented += (uint32_t)orig_area;
        return 0;
    }
    if (orig_area > w * h) {
        ctx->clipped_pixels_prevented += (uint32_t)(orig_area - w * h);
    }
    *out_sx = sx; *out_sy = sy;
    *out_dx = dx; *out_dy = dy;
    *out_w  = w;  *out_h  = h;
    return 1;
}

/* Alignment-safe 64-bit dual-pixel scanline helpers (portable C99, zero SSE/AVX, zero UB) */
static void fill_u32_row(uint32_t *row, int32_t w, uint32_t val) {
    int32_t i = 0;
    uint64_t val64 = ((uint64_t)val << 32) | (uint64_t)val;
    if (w <= 0) return;
    if (((uintptr_t)row & 7u) != 0u) {
        row[i++] = val;
    }
    {
        uint64_t *p64 = (uint64_t *)(void *)(row + i);
        int32_t pairs = (w - i) >> 1;
        int32_t k = 0;
        for (; k + 4 <= pairs; k += 4) {
            p64[k]     = val64;
            p64[k + 1] = val64;
            p64[k + 2] = val64;
            p64[k + 3] = val64;
        }
        for (; k < pairs; ++k) {
            p64[k] = val64;
        }
        i += pairs << 1;
    }
    if (i < w) {
        row[i] = val;
    }
}

static void xor_u32_row_const(uint32_t *row, int32_t w, uint32_t val) {
    int32_t i = 0;
    uint64_t val64 = ((uint64_t)val << 32) | (uint64_t)val;
    if (w <= 0) return;
    if (((uintptr_t)row & 7u) != 0u) {
        row[i++] ^= val;
    }
    {
        uint64_t *p64 = (uint64_t *)(void *)(row + i);
        int32_t pairs = (w - i) >> 1;
        int32_t k = 0;
        for (; k + 4 <= pairs; k += 4) {
            p64[k]     ^= val64;
            p64[k + 1] ^= val64;
            p64[k + 2] ^= val64;
            p64[k + 3] ^= val64;
        }
        for (; k < pairs; ++k) {
            p64[k] ^= val64;
        }
        i += pairs << 1;
    }
    if (i < w) {
        row[i] ^= val;
    }
}

static void xor_u32_row_fwd(uint32_t *drow, const uint32_t *srow, int32_t w) {
    int32_t i = 0;
    if ((((uintptr_t)drow ^ (uintptr_t)srow) & 7u) == 0u && w >= 4) {
        if (((uintptr_t)drow & 7u) != 0u) {
            drow[i] ^= srow[i];
            ++i;
        }
        {
            uint64_t *dp64 = (uint64_t *)(void *)(drow + i);
            const uint64_t *sp64 = (const uint64_t *)(const void *)(srow + i);
            int32_t pairs = (w - i) >> 1;
            int32_t k = 0;
            for (; k + 4 <= pairs; k += 4) {
                dp64[k]     ^= sp64[k];
                dp64[k + 1] ^= sp64[k + 1];
                dp64[k + 2] ^= sp64[k + 2];
                dp64[k + 3] ^= sp64[k + 3];
            }
            for (; k < pairs; ++k) dp64[k] ^= sp64[k];
            i += pairs << 1;
        }
    }
    for (; i + 4 <= w; i += 4) {
        drow[i]     ^= srow[i];
        drow[i + 1] ^= srow[i + 1];
        drow[i + 2] ^= srow[i + 2];
        drow[i + 3] ^= srow[i + 3];
    }
    for (; i < w; ++i) drow[i] ^= srow[i];
}

static void or_u32_row_fwd(uint32_t *drow, const uint32_t *srow, int32_t w) {
    int32_t i = 0;
    if ((((uintptr_t)drow ^ (uintptr_t)srow) & 7u) == 0u && w >= 4) {
        if (((uintptr_t)drow & 7u) != 0u) {
            drow[i] |= srow[i];
            ++i;
        }
        {
            uint64_t *dp64 = (uint64_t *)(void *)(drow + i);
            const uint64_t *sp64 = (const uint64_t *)(const void *)(srow + i);
            int32_t pairs = (w - i) >> 1;
            int32_t k = 0;
            for (; k + 4 <= pairs; k += 4) {
                dp64[k]     |= sp64[k];
                dp64[k + 1] |= sp64[k + 1];
                dp64[k + 2] |= sp64[k + 2];
                dp64[k + 3] |= sp64[k + 3];
            }
            for (; k < pairs; ++k) dp64[k] |= sp64[k];
            i += pairs << 1;
        }
    }
    for (; i < w; ++i) drow[i] |= srow[i];
}

static void and_u32_row_fwd(uint32_t *drow, const uint32_t *srow, int32_t w) {
    int32_t i = 0;
    if ((((uintptr_t)drow ^ (uintptr_t)srow) & 7u) == 0u && w >= 4) {
        if (((uintptr_t)drow & 7u) != 0u) {
            drow[i] &= srow[i];
            ++i;
        }
        {
            uint64_t *dp64 = (uint64_t *)(void *)(drow + i);
            const uint64_t *sp64 = (const uint64_t *)(const void *)(srow + i);
            int32_t pairs = (w - i) >> 1;
            int32_t k = 0;
            for (; k + 4 <= pairs; k += 4) {
                dp64[k]     &= sp64[k];
                dp64[k + 1] &= sp64[k + 1];
                dp64[k + 2] &= sp64[k + 2];
                dp64[k + 3] &= sp64[k + 3];
            }
            for (; k < pairs; ++k) dp64[k] &= sp64[k];
            i += pairs << 1;
        }
    }
    for (; i < w; ++i) drow[i] &= srow[i];
}

int32_t dri_vdi_vro_cpyfm(dri_vdi_ctx_t *ctx, int32_t handle, int32_t logic_op,
                          const dri_grect_t *src_rect, const dri_mfdb_t *src_mfdb,
                          const dri_grect_t *dst_rect, dri_mfdb_t *dst_mfdb) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    const dri_mfdb_t *sm;
    dri_mfdb_t *dm;
    int32_t sx0, sy0, dx0, dy0, w, h, row_step, col_step, y_start, y_end, x_start, x_end, y, x;
    int32_t op = logic_op & 15;
    uint32_t mask;

    if (!vwk || !src_rect || !dst_rect) {
        return DRI_VDI_ERR_INVAL;
    }
    sm = resolve_src_mfdb(ctx, src_mfdb);
    dm = resolve_dst_mfdb(ctx, dst_mfdb);
    if (!sm->fd_addr || !dm->fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    if (!clip_blit_rects(ctx, vwk, (op == DRI_ALL_WHITE || op == DRI_ALL_BLACK || op == DRI_D_ONLY || op == DRI_D_INVERT) ? NULL : sm,
                         dm, src_rect, dst_rect, &sx0, &sy0, &dx0, &dy0, &w, &h)) {
        return DRI_VDI_OK;
    }
    if (op == DRI_D_ONLY) {
        ctx->blits_executed++;
        return DRI_VDI_OK;
    }

    /* Fast scanline paths for 32-bit ARGB & 8-bit chunky MFDBs (Balma & Fitler Ch 3/5) */
    if (dm->fd_nplanes == 32u && (op == DRI_ALL_WHITE || op == DRI_ALL_BLACK)) {
        uint32_t fill_v = (op == DRI_ALL_BLACK) ? 0xFFFFFFFFu : 0u;
        uint32_t *base = (uint32_t *)dm->fd_addr;
        for (y = 0; y < h; ++y) {
            uint32_t *drow = base + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
            if (fill_v == 0u) {
                memset(drow, 0, (size_t)w * sizeof(uint32_t));
            } else {
                fill_u32_row(drow, w, fill_v);
            }
        }
        ctx->blits_executed++;
        return DRI_VDI_OK;
    }
    if (dm->fd_nplanes == 8u && (op == DRI_ALL_WHITE || op == DRI_ALL_BLACK)) {
        int fill_b = (op == DRI_ALL_BLACK) ? 0xFF : 0x00;
        uint8_t *base = (uint8_t *)dm->fd_addr;
        for (y = 0; y < h; ++y) {
            memset(base + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0, fill_b, (size_t)w);
        }
        ctx->blits_executed++;
        return DRI_VDI_OK;
    }

    row_step = 1; col_step = 1;
    y_start = 0; y_end = h;
    x_start = 0; x_end = w;
    if (sm->fd_addr == dm->fd_addr) {
        if (dy0 > sy0) {
            row_step = -1; y_start = h - 1; y_end = -1;
        } else if (dy0 == sy0 && dx0 > sx0) {
            col_step = -1; x_start = w - 1; x_end = -1;
        }
    }

    if (sm->fd_nplanes == 32u && dm->fd_nplanes == 32u) {
        const uint32_t *sbase = (const uint32_t *)sm->fd_addr;
        uint32_t *dbase = (uint32_t *)dm->fd_addr;
        if (op == DRI_S_ONLY) {
            size_t row_bytes = (size_t)w * sizeof(uint32_t);
            for (y = y_start; y != y_end; y += row_step) {
                const uint32_t *srow = sbase + (size_t)(sy0 + y) * (size_t)sm->fd_w + (size_t)sx0;
                uint32_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
                if (col_step == 1 && sm->fd_addr != dm->fd_addr) {
                    memcpy(drow, srow, row_bytes);
                } else {
                    for (x = x_start; x != x_end; x += col_step) drow[x] = srow[x];
                }
            }
            ctx->blits_executed++;
            return DRI_VDI_OK;
        }
        if (op == DRI_S_XOR_D) {
            for (y = y_start; y != y_end; y += row_step) {
                const uint32_t *srow = sbase + (size_t)(sy0 + y) * (size_t)sm->fd_w + (size_t)sx0;
                uint32_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
                if (col_step == 1 && sm->fd_addr != dm->fd_addr) {
                    xor_u32_row_fwd(drow, srow, w);
                } else {
                    for (x = x_start; x != x_end; x += col_step) drow[x] ^= srow[x];
                }
            }
            ctx->blits_executed++;
            return DRI_VDI_OK;
        }
        if (op == DRI_S_OR_D) {
            for (y = y_start; y != y_end; y += row_step) {
                const uint32_t *srow = sbase + (size_t)(sy0 + y) * (size_t)sm->fd_w + (size_t)sx0;
                uint32_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
                if (col_step == 1 && sm->fd_addr != dm->fd_addr) {
                    or_u32_row_fwd(drow, srow, w);
                } else {
                    for (x = x_start; x != x_end; x += col_step) drow[x] |= srow[x];
                }
            }
            ctx->blits_executed++;
            return DRI_VDI_OK;
        }
        if (op == DRI_S_AND_D) {
            for (y = y_start; y != y_end; y += row_step) {
                const uint32_t *srow = sbase + (size_t)(sy0 + y) * (size_t)sm->fd_w + (size_t)sx0;
                uint32_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
                if (col_step == 1 && sm->fd_addr != dm->fd_addr) {
                    and_u32_row_fwd(drow, srow, w);
                } else {
                    for (x = x_start; x != x_end; x += col_step) drow[x] &= srow[x];
                }
            }
            ctx->blits_executed++;
            return DRI_VDI_OK;
        }
    }

    if (sm->fd_nplanes == 8u && dm->fd_nplanes == 8u && op == DRI_S_ONLY) {
        const uint8_t *sbase = (const uint8_t *)sm->fd_addr;
        uint8_t *dbase = (uint8_t *)dm->fd_addr;
        for (y = y_start; y != y_end; y += row_step) {
            const uint8_t *srow = sbase + (size_t)(sy0 + y) * (size_t)sm->fd_w + (size_t)sx0;
            uint8_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
            if (col_step == 1 && sm->fd_addr != dm->fd_addr) {
                memcpy(drow, srow, (size_t)w);
            } else {
                for (x = x_start; x != x_end; x += col_step) drow[x] = srow[x];
            }
        }
        ctx->blits_executed++;
        return DRI_VDI_OK;
    }

    /* Generic pre-clipped fallback for all remaining 16-op / 1-bit combinations */
    mask = plane_mask(dm->fd_nplanes);
    for (y = y_start; y != y_end; y += row_step) {
        for (x = x_start; x != x_end; x += col_step) {
            uint32_t spx = mfdb_get_px(sm, sx0 + x, sy0 + y);
            uint32_t dpx = mfdb_get_px(dm, dx0 + x, dy0 + y);
            mfdb_set_px(dm, dx0 + x, dy0 + y, apply_logic_op(op, spx, dpx, mask));
        }
    }
    ctx->blits_executed++;
    return DRI_VDI_OK;
}

int32_t dri_vdi_vrt_cpyfm(dri_vdi_ctx_t *ctx, int32_t handle, int32_t wr_mode,
                          const dri_grect_t *src_rect, const dri_mfdb_t *src_1bit,
                          const dri_grect_t *dst_rect, dri_mfdb_t *dst_mfdb,
                          uint32_t fg_color, uint32_t bg_color) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    dri_mfdb_t *dm;
    int32_t sx0, sy0, dx0, dy0, w, h, y, x;
    uint32_t mask, swd;
    const uint16_t *sp;

    if (!vwk || !src_rect || !src_1bit || !src_1bit->fd_addr || !dst_rect || src_1bit->fd_nplanes != 1u) {
        return DRI_VDI_ERR_INVAL;
    }
    dm = resolve_dst_mfdb(ctx, dst_mfdb);
    if (!dm->fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    if (!clip_blit_rects(ctx, vwk, src_1bit, dm, src_rect, dst_rect, &sx0, &sy0, &dx0, &dy0, &w, &h)) {
        return DRI_VDI_OK;
    }
    swd = (uint32_t)src_1bit->fd_wdwidth ? (uint32_t)src_1bit->fd_wdwidth : (((uint32_t)src_1bit->fd_w + 15u) >> 4);
    sp = (const uint16_t *)src_1bit->fd_addr;

    /* Fast word-at-a-time 1-bit -> 32-bit expansion skipping 0x0000 words in TRANS/XOR (Balma Ch 3) */
    if (dm->fd_nplanes == 32u) {
        uint32_t *dbase = (uint32_t *)dm->fd_addr;
        for (y = 0; y < h; ++y) {
            const uint16_t *srow = sp + (size_t)(sy0 + y) * (size_t)swd;
            uint32_t *drow = dbase + (size_t)(dy0 + y) * (size_t)dm->fd_w + (size_t)dx0;
            x = 0;
            while (x < w) {
                int32_t sx = sx0 + x;
                uint16_t word = srow[sx >> 4];
                int32_t bit_off = sx & 15;
                int32_t chunk = 16 - bit_off;
                if (chunk > w - x) chunk = w - x;
                if (word == 0u && (wr_mode == DRI_MD_TRANS || wr_mode == DRI_MD_XOR)) {
                    x += chunk;
                    continue;
                }
                if (word == 0xFFFFu && wr_mode == DRI_MD_ERASE) {
                    x += chunk;
                    continue;
                }
                {
                    int32_t k;
                    for (k = 0; k < chunk; ++k) {
                        uint32_t bit = (uint32_t)((word >> (15 - (bit_off + k))) & 1u);
                        if (wr_mode == DRI_MD_REPLACE) {
                            drow[x + k] = bit ? fg_color : bg_color;
                        } else if (wr_mode == DRI_MD_TRANS) {
                            if (bit) drow[x + k] = fg_color;
                        } else if (wr_mode == DRI_MD_XOR) {
                            if (bit) drow[x + k] ^= fg_color;
                        } else if (wr_mode == DRI_MD_ERASE) {
                            if (!bit) drow[x + k] = bg_color;
                        }
                    }
                }
                x += chunk;
            }
        }
        ctx->blits_executed++;
        return DRI_VDI_OK;
    }

    mask = plane_mask(dm->fd_nplanes);
    for (y = 0; y < h; ++y) {
        const uint16_t *srow = sp + (size_t)(sy0 + y) * (size_t)swd;
        for (x = 0; x < w; ++x) {
            int32_t sx = sx0 + x;
            uint32_t bit = (uint32_t)((srow[sx >> 4] >> (15 - (sx & 15))) & 1u);
            if (wr_mode == DRI_MD_REPLACE) {
                mfdb_set_px(dm, dx0 + x, dy0 + y, (bit ? fg_color : bg_color) & mask);
            } else if (wr_mode == DRI_MD_TRANS) {
                if (bit) mfdb_set_px(dm, dx0 + x, dy0 + y, fg_color & mask);
            } else if (wr_mode == DRI_MD_XOR) {
                if (bit) mfdb_set_px(dm, dx0 + x, dy0 + y, (mfdb_get_px(dm, dx0 + x, dy0 + y) ^ fg_color) & mask);
            } else if (wr_mode == DRI_MD_ERASE) {
                if (!bit) mfdb_set_px(dm, dx0 + x, dy0 + y, bg_color & mask);
            }
        }
    }
    ctx->blits_executed++;
    return DRI_VDI_OK;
}

/* =========================================================================
 * Vector Primitives & Word-Aligned Pre-Clipped Text (Ch 3 & Ch 6 p. 365-366)
 * ========================================================================= */

int32_t dri_vdi_vr_recfl(dri_vdi_ctx_t *ctx, int32_t handle, const dri_grect_t *rect) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    dri_grect_t r, scr;
    int32_t y, x;
    uint32_t col;
    if (!vwk || !rect || !ctx->screen.fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    r = *rect;
    scr.g_x = 0; scr.g_y = 0;
    scr.g_w = (int16_t)ctx->screen.fd_w;
    scr.g_h = (int16_t)ctx->screen.fd_h;
    if (!dri_rc_intersect(&scr, &r)) {
        return DRI_VDI_OK;
    }
    if (vwk->clip_on && !dri_rc_intersect(&vwk->clip_rect, &r)) {
        return DRI_VDI_OK;
    }
    col = vwk->fill_color;
    if (ctx->screen.fd_nplanes == 32u) {
        uint32_t *base = (uint32_t *)ctx->screen.fd_addr;
        if (vwk->wr_mode == DRI_MD_XOR) {
            for (y = r.g_y; y < (int32_t)r.g_y + r.g_h; ++y) {
                uint32_t *row = base + (size_t)y * (size_t)ctx->screen.fd_w + (size_t)r.g_x;
                xor_u32_row_const(row, r.g_w, col);
            }
        } else {
            for (y = r.g_y; y < (int32_t)r.g_y + r.g_h; ++y) {
                uint32_t *row = base + (size_t)y * (size_t)ctx->screen.fd_w + (size_t)r.g_x;
                fill_u32_row(row, r.g_w, col);
            }
        }
        return DRI_VDI_OK;
    }
    if (ctx->screen.fd_nplanes == 8u && vwk->wr_mode != DRI_MD_XOR) {
        uint8_t *base = (uint8_t *)ctx->screen.fd_addr;
        int cb = (int)(col & 0xFFu);
        for (y = r.g_y; y < (int32_t)r.g_y + r.g_h; ++y) {
            memset(base + (size_t)y * (size_t)ctx->screen.fd_w + (size_t)r.g_x, cb, (size_t)r.g_w);
        }
        return DRI_VDI_OK;
    }
    for (y = r.g_y; y < (int32_t)r.g_y + r.g_h; ++y) {
        for (x = r.g_x; x < (int32_t)r.g_x + r.g_w; ++x) {
            put_clipped_px(ctx, vwk, &ctx->screen, x, y, col);
        }
    }
    return DRI_VDI_OK;
}

int32_t dri_vdi_v_bar(dri_vdi_ctx_t *ctx, int32_t handle, const dri_grect_t *rect) {
    return dri_vdi_vr_recfl(ctx, handle, rect);
}

static uint8_t cs_outcode(int32_t x, int32_t y, int32_t xmin, int32_t ymin, int32_t xmax, int32_t ymax) {
    uint8_t code = 0u;
    if (x < xmin) code |= 1u;
    else if (x > xmax) code |= 2u;
    if (y < ymin) code |= 4u;
    else if (y > ymax) code |= 8u;
    return code;
}

int32_t dri_vdi_v_pline(dri_vdi_ctx_t *ctx, int32_t handle, int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    dri_grect_t clip = {0, 0, 0, 0};
    int32_t cx0 = x0, cy0 = y0, cx1 = x1, cy1 = y1;
    int32_t xmin, ymin, xmax, ymax;
    uint8_t c0, c1;
    int32_t dx, dy, sx, sy, err, e2;

    if (!vwk || !ctx->screen.fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    clip.g_w = (int16_t)ctx->screen.fd_w;
    clip.g_h = (int16_t)ctx->screen.fd_h;
    if (vwk->clip_on && !dri_rc_intersect(&vwk->clip_rect, &clip)) {
        ctx->clipped_pixels_prevented++;
        return DRI_VDI_OK;
    }
    xmin = clip.g_x;
    ymin = clip.g_y;
    xmax = (int32_t)clip.g_x + clip.g_w - 1;
    ymax = (int32_t)clip.g_y + clip.g_h - 1;
    if (xmax < xmin || ymax < ymin) {
        return DRI_VDI_OK;
    }

    /* Fast path: axis-aligned horizontal span uses 64-bit scanline fill */
    if (cy0 == cy1 && ctx->screen.fd_nplanes == 32u) {
        int32_t lx0 = (cx0 < cx1) ? cx0 : cx1;
        int32_t lx1 = (cx0 < cx1) ? cx1 : cx0;
        if (cy0 < ymin || cy0 > ymax || lx1 < xmin || lx0 > xmax) {
            ctx->clipped_pixels_prevented++;
            return DRI_VDI_OK;
        }
        if (lx0 < xmin) { ctx->clipped_pixels_prevented += (uint32_t)(xmin - lx0); lx0 = xmin; }
        if (lx1 > xmax) { ctx->clipped_pixels_prevented += (uint32_t)(lx1 - xmax); lx1 = xmax; }
        {
            uint32_t *row = (uint32_t *)ctx->screen.fd_addr + (size_t)cy0 * (size_t)ctx->screen.fd_w + (size_t)lx0;
            int32_t span = lx1 - lx0 + 1;
            if (vwk->wr_mode == DRI_MD_XOR) xor_u32_row_const(row, span, vwk->line_color);
            else fill_u32_row(row, span, vwk->line_color);
        }
        return DRI_VDI_OK;
    }

    /* Cohen-Sutherland outcode pre-clipping (zero per-pixel bounds checks in inner Bresenham) */
    c0 = cs_outcode(cx0, cy0, xmin, ymin, xmax, ymax);
    c1 = cs_outcode(cx1, cy1, xmin, ymin, xmax, ymax);
    for (;;) {
        if ((c0 | c1) == 0u) {
            break;
        }
        if ((c0 & c1) != 0u) {
            ctx->clipped_pixels_prevented++;
            return DRI_VDI_OK;
        }
        {
            uint8_t out = c0 ? c0 : c1;
            int32_t nx = 0, ny = 0;
            int64_t ldx = (int64_t)cx1 - (int64_t)cx0;
            int64_t ldy = (int64_t)cy1 - (int64_t)cy0;
            if (out & 8u) {
                ny = ymax;
                nx = (ldy != 0) ? (int32_t)(cx0 + (ldx * (int64_t)(ymax - cy0)) / ldy) : cx0;
            } else if (out & 4u) {
                ny = ymin;
                nx = (ldy != 0) ? (int32_t)(cx0 + (ldx * (int64_t)(ymin - cy0)) / ldy) : cx0;
            } else if (out & 2u) {
                nx = xmax;
                ny = (ldx != 0) ? (int32_t)(cy0 + (ldy * (int64_t)(xmax - cx0)) / ldx) : cy0;
            } else {
                nx = xmin;
                ny = (ldx != 0) ? (int32_t)(cy0 + (ldy * (int64_t)(xmin - cx0)) / ldx) : cy0;
            }
            ctx->clipped_pixels_prevented++;
            if (out == c0) {
                cx0 = nx; cy0 = ny;
                c0 = cs_outcode(cx0, cy0, xmin, ymin, xmax, ymax);
            } else {
                cx1 = nx; cy1 = ny;
                c1 = cs_outcode(cx1, cy1, xmin, ymin, xmax, ymax);
            }
        }
    }

    dx = (cx1 >= cx0) ? (cx1 - cx0) : (cx0 - cx1);
    dy = -((cy1 >= cy0) ? (cy1 - cy0) : (cy0 - cy1));
    sx = (cx0 < cx1) ? 1 : -1;
    sy = (cy0 < cy1) ? 1 : -1;
    err = dx + dy;

    if (ctx->screen.fd_nplanes == 32u) {
        uint32_t *base = (uint32_t *)ctx->screen.fd_addr;
        uint32_t stride = (uint32_t)ctx->screen.fd_w;
        uint32_t col = vwk->line_color;
        if (vwk->wr_mode == DRI_MD_XOR) {
            for (;;) {
                base[(size_t)cy0 * (size_t)stride + (size_t)cx0] ^= col;
                if (cx0 == cx1 && cy0 == cy1) break;
                e2 = 2 * err;
                if (e2 >= dy) { err += dy; cx0 += sx; }
                if (e2 <= dx) { err += dx; cy0 += sy; }
            }
        } else {
            for (;;) {
                base[(size_t)cy0 * (size_t)stride + (size_t)cx0] = col;
                if (cx0 == cx1 && cy0 == cy1) break;
                e2 = 2 * err;
                if (e2 >= dy) { err += dy; cx0 += sx; }
                if (e2 <= dx) { err += dx; cy0 += sy; }
            }
        }
        return DRI_VDI_OK;
    }

    for (;;) {
        put_clipped_px(ctx, vwk, &ctx->screen, cx0, cy0, vwk->line_color);
        if (cx0 == cx1 && cy0 == cy1) {
            break;
        }
        e2 = 2 * err;
        if (e2 >= dy) { err += dy; cx0 += sx; }
        if (e2 <= dx) { err += dx; cy0 += sy; }
    }
    return DRI_VDI_OK;
}

int32_t dri_vdi_v_fillarea(dri_vdi_ctx_t *ctx, int32_t handle, const int16_t *xy, uint16_t n_pts) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    dri_grect_t clip = {0, 0, 0, 0};
    int32_t min_y, max_y, y;
    uint16_t i;
    int32_t xs[64];

    if (!vwk || !xy || n_pts < 3u || !ctx->screen.fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    if (n_pts > 64u) {
        n_pts = 64u;
    }
    clip.g_w = (int16_t)ctx->screen.fd_w;
    clip.g_h = (int16_t)ctx->screen.fd_h;
    if (vwk->clip_on && !dri_rc_intersect(&vwk->clip_rect, &clip)) {
        return DRI_VDI_OK;
    }
    if (clip.g_w <= 0 || clip.g_h <= 0) {
        return DRI_VDI_OK;
    }

    min_y = xy[1];
    max_y = xy[1];
    for (i = 1u; i < n_pts; ++i) {
        int32_t py = xy[(size_t)i * 2u + 1u];
        if (py < min_y) min_y = py;
        if (py > max_y) max_y = py;
    }
    if (min_y < clip.g_y) min_y = clip.g_y;
    if (max_y > (int32_t)clip.g_y + clip.g_h - 1) max_y = (int32_t)clip.g_y + clip.g_h - 1;
    if (min_y > max_y) {
        return DRI_VDI_OK;
    }

    for (y = min_y; y <= max_y; ++y) {
        uint16_t count = 0u;
        uint16_t a, b;
        for (i = 0u; i < n_pts; ++i) {
            uint16_t j = (uint16_t)((i + 1u == n_pts) ? 0u : (i + 1u));
            int32_t x0 = xy[(size_t)i * 2u];
            int32_t y0 = xy[(size_t)i * 2u + 1u];
            int32_t x1 = xy[(size_t)j * 2u];
            int32_t y1 = xy[(size_t)j * 2u + 1u];
            if ((y0 <= y && y1 > y) || (y1 <= y && y0 > y)) {
                int32_t ix = x0 + (int32_t)(((int64_t)(y - y0) * (int64_t)(x1 - x0)) / (int64_t)(y1 - y0));
                if (count < 64u) {
                    xs[count++] = ix;
                }
            }
        }
        /* Insertion sort intersections (count <= 64, branch-light & zero-heap) */
        for (a = 1u; a < count; ++a) {
            int32_t key = xs[a];
            b = a;
            while (b > 0u && xs[b - 1u] > key) {
                xs[b] = xs[b - 1u];
                --b;
            }
            xs[b] = key;
        }
        for (a = 0u; a + 1u < count; a = (uint16_t)(a + 2u)) {
            int32_t lx0 = xs[a];
            int32_t lx1 = xs[a + 1u];
            if (lx1 < clip.g_x || lx0 >= (int32_t)clip.g_x + clip.g_w) continue;
            if (lx0 < clip.g_x) lx0 = clip.g_x;
            if (lx1 >= (int32_t)clip.g_x + clip.g_w) lx1 = (int32_t)clip.g_x + clip.g_w - 1;
            if (lx1 >= lx0) {
                if (ctx->screen.fd_nplanes == 32u) {
                    uint32_t *row = (uint32_t *)ctx->screen.fd_addr + (size_t)y * (size_t)ctx->screen.fd_w + (size_t)lx0;
                    int32_t span = lx1 - lx0 + 1;
                    if (vwk->wr_mode == DRI_MD_XOR) xor_u32_row_const(row, span, vwk->fill_color);
                    else fill_u32_row(row, span, vwk->fill_color);
                } else {
                    dri_grect_t span_r = {(int16_t)lx0, (int16_t)y, (int16_t)(lx1 - lx0 + 1), 1};
                    dri_vdi_vr_recfl(ctx, handle, &span_r);
                }
            }
        }
    }
    return DRI_VDI_OK;
}

int32_t dri_vdi_v_gtext(dri_vdi_ctx_t *ctx, int32_t handle, int16_t x, int16_t y,
                        const char *text, int32_t align_word_x) {
    dri_vdi_vwk_t *vwk = get_vwk(ctx, handle);
    int32_t cur_x, max_x;
    size_t i, len;
    if (!vwk || !text || !ctx->screen.fd_addr) {
        return DRI_VDI_ERR_INVAL;
    }
    /* Ch 6 p. 365: optional 8/16-pixel byte/word alignment for zero bit-shift text blits */
    cur_x = align_word_x ? (int32_t)(x & ~7) : (int32_t)x;
    max_x = vwk->clip_on
                ? ((int32_t)vwk->clip_rect.g_x + vwk->clip_rect.g_w)
                : (int32_t)ctx->screen.fd_w;

    /* Ch 6 p. 366: pre-clip string count to fully displayable glyphs before drawing */
    len = strlen(text);
    for (i = 0u; i < len; ++i) {
        uint8_t ch;
        uint32_t col, row;
        if (cur_x + 6 > max_x) {
            ctx->text_chars_preclipped += (uint32_t)(len - i);
            break;
        }
        ch = (uint8_t)text[i];
        if (ch >= 'a' && ch <= 'z') {
            ch = (uint8_t)(ch - ('a' - 'A'));
        }
        if (ch < 32u || ch > 95u) {
            ch = (uint8_t)'?';
        }
        for (col = 0u; col < 5u; ++col) {
            uint8_t bits = k_font5x7[ch - 32u][col];
            for (row = 0u; row < 7u; ++row) {
                if ((bits >> row) & 1u) {
                    put_clipped_px(ctx, vwk, &ctx->screen, cur_x + (int32_t)col, (int32_t)y + (int32_t)row, vwk->text_color);
                }
            }
        }
        cur_x += 6;
        ctx->text_chars_drawn++;
    }
    return DRI_VDI_OK;
}

/* =========================================================================
 * Zero-Heap 0xFFFF v400 Binary GEM VDI Metafile Writer (Ch 6 CTRLMETA.C)
 * ========================================================================= */

static void meta_put_u16(dri_vdi_meta_writer_t *w, uint16_t v) {
    if (w->len + 2u > w->cap) {
        w->overflow = 1u;
        return;
    }
    w->buf[w->len++] = (uint8_t)(v & 0xFFu);
    w->buf[w->len++] = (uint8_t)((v >> 8) & 0xFFu);
}

static void meta_put_i16(dri_vdi_meta_writer_t *w, int16_t v) {
    meta_put_u16(w, (uint16_t)v);
}

static void meta_put_rec(dri_vdi_meta_writer_t *w, uint16_t op, uint16_t npts, uint16_t nint, uint16_t sub) {
    meta_put_u16(w, op);
    meta_put_u16(w, npts);
    meta_put_u16(w, nint);
    meta_put_u16(w, sub);
}

int32_t dri_vdi_meta_begin(dri_vdi_meta_writer_t *w, uint8_t *buf, size_t cap,
                           int16_t width_px, int16_t height_px,
                           int16_t page_w_mm10, int16_t page_h_mm10) {
    int32_t scale = 1;
    int16_t ww, wh;
    uint32_t i;
    if (!w || !buf || cap < 96u || width_px <= 0 || height_px <= 0) {
        return DRI_VDI_ERR_INVAL;
    }
    memset(w, 0, sizeof(*w));
    w->buf = buf;
    w->cap = cap;
    w->last_fill_col = -1;
    w->last_line_col = -1;
    w->last_text_col = -1;
    w->last_interior = -1;
    w->page_w_mm10 = (page_w_mm10 > 0) ? page_w_mm10 : 2540;
    w->page_h_mm10 = (page_h_mm10 > 0) ? page_h_mm10 : 1694;

    /* Ch 6 p. 371 OUTPUT.APP rule: scale world coords > page size in 0.1 mm */
    if (width_px <= w->page_w_mm10 || height_px <= w->page_h_mm10) {
        int32_t max_d = (width_px > height_px) ? width_px : height_px;
        scale = 32000 / max_d;
        if (scale > 10) scale = 10;
        if (scale < 1)  scale = 1;
    }
    ww = (int16_t)((int32_t)width_px * scale);
    wh = (int16_t)((int32_t)height_px * scale);
    w->world_w = ww;
    w->world_h = wh;

    /* 24-word (48-byte) GEM v400 RC Metafile header */
    meta_put_u16(w, 0xFFFFu);
    meta_put_i16(w, 24);
    meta_put_i16(w, 400);
    meta_put_i16(w, 2);       /* RC coords */
    meta_put_i16(w, 0);       /* xmin */
    meta_put_i16(w, 0);       /* ymin */
    meta_put_i16(w, ww);      /* xmax */
    meta_put_i16(w, wh);      /* ymax */
    meta_put_i16(w, w->page_w_mm10);
    meta_put_i16(w, w->page_h_mm10);
    meta_put_i16(w, 0);       /* llx */
    meta_put_i16(w, wh);      /* lly (RC upper-left origin) */
    meta_put_i16(w, ww);      /* urx */
    meta_put_i16(w, 0);       /* ury */
    meta_put_i16(w, 0);       /* flags */
    for (i = 15u; i < 24u; ++i) {
        meta_put_i16(w, 0);
    }

    /* Emit explicit CTRLMETA.C 5/99 vm_pagesize + vm_coords */
    meta_put_rec(w, 5u, 0u, 3u, 99u);
    meta_put_i16(w, 0);
    meta_put_i16(w, w->page_w_mm10);
    meta_put_i16(w, w->page_h_mm10);

    meta_put_rec(w, 5u, 0u, 5u, 99u);
    meta_put_i16(w, 1);
    meta_put_i16(w, 0);
    meta_put_i16(w, wh);
    meta_put_i16(w, ww);
    meta_put_i16(w, 0);

    return w->overflow ? DRI_VDI_ERR_FULL : DRI_VDI_OK;
}

int32_t dri_vdi_meta_bar(dri_vdi_meta_writer_t *w, int16_t x0, int16_t y0, int16_t x1, int16_t y1, int16_t fill_col) {
    if (!w || w->finalized) return DRI_VDI_ERR_INVAL;
    if (w->last_interior != 1) {
        meta_put_rec(w, 23u, 0u, 1u, 0u); meta_put_i16(w, 1);
        w->last_interior = 1;
    }
    if (w->last_fill_col != fill_col) {
        meta_put_rec(w, 25u, 0u, 1u, 0u); meta_put_i16(w, fill_col);
        w->last_fill_col = fill_col;
    }
    meta_put_rec(w, 11u, 2u, 0u, 1u);                             /* v_bar (GDP 11/1) */
    meta_put_i16(w, x0); meta_put_i16(w, y0);
    meta_put_i16(w, x1); meta_put_i16(w, y1);
    return w->overflow ? DRI_VDI_ERR_FULL : DRI_VDI_OK;
}

int32_t dri_vdi_meta_pline(dri_vdi_meta_writer_t *w, const int16_t *xy, uint16_t n_pts, int16_t line_col) {
    uint16_t i;
    if (!w || w->finalized || !xy || n_pts < 2u) return DRI_VDI_ERR_INVAL;
    if (w->last_line_col != line_col) {
        meta_put_rec(w, 17u, 0u, 1u, 0u); meta_put_i16(w, line_col);
        w->last_line_col = line_col;
    }
    meta_put_rec(w, 6u, n_pts, 0u, 0u);                           /* v_pline */
    for (i = 0u; i < n_pts; ++i) {
        meta_put_i16(w, xy[2u * i]);
        meta_put_i16(w, xy[2u * i + 1u]);
    }
    return w->overflow ? DRI_VDI_ERR_FULL : DRI_VDI_OK;
}

int32_t dri_vdi_meta_gtext(dri_vdi_meta_writer_t *w, int16_t x, int16_t y, const char *text, int16_t text_col) {
    size_t len, i;
    if (!w || w->finalized || !text) return DRI_VDI_ERR_INVAL;
    len = strlen(text);
    if (len == 0u || len > 120u) return DRI_VDI_ERR_INVAL;
    if (w->last_text_col != text_col) {
        meta_put_rec(w, 22u, 0u, 1u, 0u); meta_put_i16(w, text_col);
        w->last_text_col = text_col;
    }
    meta_put_rec(w, 8u, 1u, (uint16_t)len, 0u);                   /* v_gtext */
    meta_put_i16(w, x); meta_put_i16(w, y);
    for (i = 0u; i < len; ++i) {
        meta_put_i16(w, (int16_t)(uint8_t)text[i]);
    }
    return w->overflow ? DRI_VDI_ERR_FULL : DRI_VDI_OK;
}

int32_t dri_vdi_meta_finish(dri_vdi_meta_writer_t *w, size_t *out_len) {
    if (!w || w->finalized) return DRI_VDI_ERR_INVAL;
    meta_put_u16(w, 0xFFFFu); /* GEM Metafile EOF sentinel */
    w->finalized = 1u;
    if (out_len) {
        *out_len = w->len;
    }
    return w->overflow ? DRI_VDI_ERR_FULL : DRI_VDI_OK;
}
