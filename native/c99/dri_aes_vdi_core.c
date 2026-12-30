#include "dri_aes_vdi_core.h"

#include <string.h>

static inline int32_t i32_min(int32_t a, int32_t b) { return a < b ? a : b; }
static inline int32_t i32_max(int32_t a, int32_t b) { return a > b ? a : b; }

size_t dri_aes_vdi_ctx_size(void) {
    return sizeof(dri_aes_vdi_ctx_t);
}

void dri_aes_vdi_init(dri_aes_vdi_ctx_t *ctx) {
    if (ctx == NULL) return;
    memset(ctx, 0, sizeof(*ctx));
    ctx->last_crc32c = dri_aes_vdi_state_crc32c(ctx);
}

/* Exact Balma & Fitler (1986) p. 268 rc_intersect formula */
int32_t dri_rc_intersect(const dri_grect_t *src, dri_grect_t *dst_inout) {
    if (src == NULL || dst_inout == NULL) return 0;
    if (src->g_w <= 0 || src->g_h <= 0 || dst_inout->g_w <= 0 || dst_inout->g_h <= 0) {
        dst_inout->g_w = 0;
        dst_inout->g_h = 0;
        return 0;
    }
    int32_t tw = i32_min((int32_t)dst_inout->g_x + (int32_t)dst_inout->g_w,
                         (int32_t)src->g_x + (int32_t)src->g_w);
    int32_t th = i32_min((int32_t)dst_inout->g_y + (int32_t)dst_inout->g_h,
                         (int32_t)src->g_y + (int32_t)src->g_h);
    int32_t tx = i32_max((int32_t)dst_inout->g_x, (int32_t)src->g_x);
    int32_t ty = i32_max((int32_t)dst_inout->g_y, (int32_t)src->g_y);
    dst_inout->g_x = (int16_t)tx;
    dst_inout->g_y = (int16_t)ty;
    dst_inout->g_w = (int16_t)(tw - tx);
    dst_inout->g_h = (int16_t)(th - ty);
    return (tw > tx && th > ty) ? 1 : 0;
}

void dri_grect_to_vdi_pxy(const dri_grect_t *r, int16_t pxy_out[4]) {
    if (r == NULL || pxy_out == NULL) return;
    pxy_out[0] = r->g_x;
    pxy_out[1] = r->g_y;
    pxy_out[2] = (int16_t)(r->g_x + r->g_w - 1);
    pxy_out[3] = (int16_t)(r->g_y + r->g_h - 1);
}

int32_t dri_wind_update(dri_aes_vdi_ctx_t *ctx, int32_t mode) {
    if (ctx == NULL) return -1;
    switch (mode) {
        case DRI_BEG_UPDATE:
            ctx->update_depth++;
            break;
        case DRI_END_UPDATE:
            if (ctx->update_depth <= 0) return -2; /* unbalanced END_UPDATE */
            ctx->update_depth--;
            break;
        case DRI_BEG_MCTRL:
            ctx->mctrl_depth++;
            break;
        case DRI_END_MCTRL:
            if (ctx->mctrl_depth <= 0) return -2;
            ctx->mctrl_depth--;
            break;
        default:
            return -3;
    }
    ctx->tick++;
    ctx->last_crc32c = dri_aes_vdi_state_crc32c(ctx);
    return 0;
}

int32_t dri_rect_list_reset(dri_aes_vdi_ctx_t *ctx, const dri_grect_t *work_area) {
    if (ctx == NULL || work_area == NULL) return -1;
    ctx->rect_count = 0u;
    ctx->rect_cursor = 0u;
    if (work_area->g_w > 0 && work_area->g_h > 0) {
        ctx->rects[0] = *work_area;
        ctx->rect_count = 1u;
    }
    ctx->tick++;
    ctx->last_crc32c = dri_aes_vdi_state_crc32c(ctx);
    return (int32_t)ctx->rect_count;
}

/* Split every existing visible rect against an occluding upper window into <=4 disjoint bands */
int32_t dri_rect_list_subtract(dri_aes_vdi_ctx_t *ctx, const dri_grect_t *occluder) {
    if (ctx == NULL || occluder == NULL) return -1;
    if (occluder->g_w <= 0 || occluder->g_h <= 0) return (int32_t)ctx->rect_count;

    dri_grect_t next_rects[DRI_AES_RECT_CAP];
    uint32_t next_n = 0u;

    for (uint32_t i = 0u; i < ctx->rect_count; ++i) {
        dri_grect_t cur = ctx->rects[i];
        dri_grect_t hit = cur;
        if (!dri_rc_intersect(occluder, &hit)) {
            if (next_n < DRI_AES_RECT_CAP) {
                next_rects[next_n++] = cur;
            }
            continue;
        }
        int32_t cx0 = cur.g_x, cy0 = cur.g_y;
        int32_t cx1 = cx0 + cur.g_w, cy1 = cy0 + cur.g_h;
        int32_t hx0 = hit.g_x, hy0 = hit.g_y;
        int32_t hx1 = hx0 + hit.g_w, hy1 = hy0 + hit.g_h;

        /* Top strip */
        if (hy0 > cy0 && next_n < DRI_AES_RECT_CAP) {
            dri_grect_t r = {(int16_t)cx0, (int16_t)cy0, (int16_t)(cx1 - cx0), (int16_t)(hy0 - cy0)};
            next_rects[next_n++] = r;
        }
        /* Bottom strip */
        if (cy1 > hy1 && next_n < DRI_AES_RECT_CAP) {
            dri_grect_t r = {(int16_t)cx0, (int16_t)hy1, (int16_t)(cx1 - cx0), (int16_t)(cy1 - hy1)};
            next_rects[next_n++] = r;
        }
        /* Left band (between hy0 and hy1) */
        if (hx0 > cx0 && next_n < DRI_AES_RECT_CAP) {
            dri_grect_t r = {(int16_t)cx0, (int16_t)hy0, (int16_t)(hx0 - cx0), (int16_t)(hy1 - hy0)};
            next_rects[next_n++] = r;
        }
        /* Right band (between hy0 and hy1) */
        if (cx1 > hx1 && next_n < DRI_AES_RECT_CAP) {
            dri_grect_t r = {(int16_t)hx1, (int16_t)hy0, (int16_t)(cx1 - hx1), (int16_t)(hy1 - hy0)};
            next_rects[next_n++] = r;
        }
    }

    memcpy(ctx->rects, next_rects, sizeof(dri_grect_t) * next_n);
    ctx->rect_count = next_n;
    ctx->rect_cursor = 0u;
    ctx->tick++;
    ctx->last_crc32c = dri_aes_vdi_state_crc32c(ctx);
    return (int32_t)next_n;
}

int32_t dri_wind_get_first_xywh(dri_aes_vdi_ctx_t *ctx, dri_grect_t *out_rect) {
    if (ctx == NULL || out_rect == NULL) return 0;
    ctx->rect_cursor = 0u;
    return dri_wind_get_next_xywh(ctx, out_rect);
}

int32_t dri_wind_get_next_xywh(dri_aes_vdi_ctx_t *ctx, dri_grect_t *out_rect) {
    if (ctx == NULL || out_rect == NULL) return 0;
    if (ctx->rect_cursor >= ctx->rect_count) {
        out_rect->g_x = 0;
        out_rect->g_y = 0;
        out_rect->g_w = 0;
        out_rect->g_h = 0;
        return 0;
    }
    *out_rect = ctx->rects[ctx->rect_cursor++];
    return 1;
}

uint32_t dri_aes_msg_depth(const dri_aes_vdi_ctx_t *ctx) {
    if (ctx == NULL) return 0u;
    return ctx->msg_head - ctx->msg_tail;
}

int32_t dri_aes_msg_push(dri_aes_vdi_ctx_t *ctx, const int16_t msg[8]) {
    if (ctx == NULL || msg == NULL) return -1;
    if ((ctx->msg_head - ctx->msg_tail) >= DRI_AES_MSG_FIFO_CAP) {
        ctx->msg_dropped++;
        return -2;
    }
    uint32_t slot = ctx->msg_head & (DRI_AES_MSG_FIFO_CAP - 1u);
    memcpy(ctx->msg_fifo[slot].msg, msg, sizeof(int16_t) * 8u);
    ctx->msg_head++;
    ctx->tick++;
    ctx->last_crc32c = dri_aes_vdi_state_crc32c(ctx);
    return (int32_t)(ctx->msg_head - ctx->msg_tail);
}

int32_t dri_aes_msg_pop(dri_aes_vdi_ctx_t *ctx, int16_t out_msg[8]) {
    if (ctx == NULL || out_msg == NULL) return -1;
    if (ctx->msg_head == ctx->msg_tail) return 0;
    uint32_t slot = ctx->msg_tail & (DRI_AES_MSG_FIFO_CAP - 1u);
    memcpy(out_msg, ctx->msg_fifo[slot].msg, sizeof(int16_t) * 8u);
    ctx->msg_tail++;
    ctx->tick++;
    return 1;
}

/* Exact 16-op VDI vro_cpyfm bit-plane ALU (Balma & Fitler Table 3.16, mode 8 corrected) */
static inline uint32_t dri_vdi_raster_op_u32_inline(uint8_t mode, uint32_t s, uint32_t d) {
    switch (mode & 0x0Fu) {
        case 0u:  return 0u;               /* ALL_WHITE */
        case 1u:  return s & d;            /* S_AND_D */
        case 2u:  return s & ~d;           /* S_AND_NOTD */
        case 3u:  return s;                /* S_ONLY (replace) */
        case 4u:  return (~s) & d;         /* NOTS_AND_D (erase) */
        case 5u:  return d;                /* D_ONLY */
        case 6u:  return s ^ d;            /* S_XOR_D */
        case 7u:  return s | d;            /* S_OR_D (transparent) */
        case 8u:  return ~(s | d);         /* NOT_SORD (corrected from p.231 erratum) */
        case 9u:  return ~(s ^ d);         /* NOT_SXORD */
        case 10u: return ~d;               /* D_INVERT */
        case 11u: return s | ~d;           /* S_OR_NOTD */
        case 12u: return ~s;               /* NOT_S */
        case 13u: return (~s) | d;         /* NOTS_OR_D (rev-trans) */
        case 14u: return ~(s & d);         /* NOT_SANDD */
        case 15u: return 0xFFFFFFFFu;      /* ALL_BLACK */
        default:  return s;
    }
}

uint32_t dri_vdi_raster_op_u32(uint8_t mode, uint32_t s, uint32_t d) {
    return dri_vdi_raster_op_u32_inline(mode, s, d);
}

int32_t dri_vdi_raster_blit_u32(uint8_t mode, const uint32_t *src, uint32_t *dst, size_t n_words) {
    if (src == NULL || dst == NULL) return -1;
    switch (mode & 0x0Fu) {
        case 0u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = 0u;
            break;
        case 1u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = src[i] & dst[i];
            break;
        case 2u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = src[i] & ~dst[i];
            break;
        case 3u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = src[i];
            break;
        case 4u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = (~src[i]) & dst[i];
            break;
        case 5u:
            break;
        case 6u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] ^= src[i];
            break;
        case 7u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] |= src[i];
            break;
        case 8u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = ~(src[i] | dst[i]);
            break;
        case 9u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = ~(src[i] ^ dst[i]);
            break;
        case 10u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = ~dst[i];
            break;
        case 11u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = src[i] | ~dst[i];
            break;
        case 12u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = ~src[i];
            break;
        case 13u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = (~src[i]) | dst[i];
            break;
        case 14u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = ~(src[i] & dst[i]);
            break;
        case 15u:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = 0xFFFFFFFFu;
            break;
        default:
            for (size_t i = 0u; i < n_words; ++i) dst[i] = dri_vdi_raster_op_u32_inline(mode, src[i], dst[i]);
            break;
    }
    return 0;
}

/* Appendix F (pp. 490-491) + Ch. 6 metafile escape + PT 2.0 direct RGB/Bezier allowlist */
int32_t dri_vdi_metafile_opcode_valid(uint16_t opcode, uint16_t sub_opcode) {
    switch (opcode) {
        case 1u:   /* v_opnwk */
        case 2u:   /* v_clswk */
        case 3u:   /* v_clrwk */
        case 4u:   /* v_updwk */
        case 6u:   /* v_pline (sub 13 = v_bez) */
        case 7u:   /* v_pmarker */
        case 8u:   /* v_gtext */
        case 9u:   /* v_fillarea (sub 13 = v_bez_fill) */
        case 12u:  /* vst_height */
        case 13u:  /* vst_rotation */
        case 14u:  /* vs_color */
        case 15u:  /* vsl_type */
        case 16u:  /* vsl_width */
        case 17u:  /* vsl_color */
        case 18u:  /* vsm_type */
        case 19u:  /* vsm_height */
        case 20u:  /* vsm_color */
        case 21u:  /* vst_font */
        case 22u:  /* vst_color */
        case 23u:  /* vsf_interior */
        case 24u:  /* vsf_style */
        case 25u:  /* vsf_color */
        case 32u:  /* vswr_mode */
        case 39u:  /* vst_alignment */
        case 104u: /* vsf_perimeter */
        case 106u: /* vst_effects */
        case 107u: /* vst_point */
        case 108u: /* vsl_ends */
        case 112u: /* vsf_udpat */
        case 113u: /* vsl_udsty */
        case 114u: /* vr_recfl */
        case 119u: /* vst_load_fonts */
        case 120u: /* vst_unload_fonts */
        case 129u: /* vs_clip */
        case 138u: /* v_setrgb (PT 2.0 direct RGB) */
            return 1;
        case 5u:   /* VDI escapes valid in metafiles: vm_filename(100), v_meta_extents(98), v_write_meta(99), v_alpha_text(25) */
            return (sub_opcode == 98u || sub_opcode == 99u || sub_opcode == 100u || sub_opcode == 25u) ? 1 : 0;
        case 11u:  /* 10 canonical GDPs (1..10) + Bezier control (13) */
            return ((sub_opcode >= 1u && sub_opcode <= 10u) || sub_opcode == 13u) ? 1 : 0;
        default:
            return 0;
    }
}

/* Ch. 6 p. 371 invariant: world coordinate span must exceed physical page size in 0.1 mm */
int32_t dri_vdi_metafile_validate_extents(int16_t xmin, int16_t ymin, int16_t xmax, int16_t ymax,
                                          uint16_t page_w_mm10, uint16_t page_h_mm10) {
    int32_t span_x = (int32_t)xmax - (int32_t)xmin;
    int32_t span_y = (int32_t)ymax - (int32_t)ymin;
    if (span_x < 0) span_x = -span_x;
    if (span_y < 0) span_y = -span_y;
    if (span_x == 0 || span_y == 0) return -1;
    if (page_w_mm10 > 0u && span_x < (int32_t)page_w_mm10) return 0;
    if (page_h_mm10 > 0u && span_y < (int32_t)page_h_mm10) return 0;
    return 1;
}

uint32_t dri_aes_vdi_state_crc32c(const dri_aes_vdi_ctx_t *ctx) {
    if (ctx == NULL) return 0u;
    struct {
        uint32_t tick;
        int32_t  update_depth;
        int32_t  mctrl_depth;
        uint32_t msg_head;
        uint32_t msg_tail;
        uint32_t rect_count;
    } snap = {
        ctx->tick, ctx->update_depth, ctx->mctrl_depth,
        ctx->msg_head, ctx->msg_tail, ctx->rect_count
    };
    return dri_crc32c_hw(&snap, sizeof(snap), 0u);
}
