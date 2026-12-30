/*
 * Zero-Heap Freestanding C99 Digital Research GEM AES Window, Object, & Event Kernel
 * Grounded in Balma & Fitler (1986), "Programmer's Guide to GEM" (Ch 2, 4, 5, 6, App B/C/G).
 */

#include "dri_gem_aes.h"

#include <string.h>

/* =========================================================================
 * Internal Helpers (Zero libc/stdio/malloc)
 * ========================================================================= */

static void normalize_app_name(const char *src, char out[9]) {
    size_t i = 0u;
    if (src) {
        while (i < 8u && src[i] != '\0') {
            out[i] = src[i];
            i++;
        }
    }
    while (i < 8u) {
        out[i++] = ' ';
    }
    out[8] = '\0';
}

static int point_in_rect(int16_t px, int16_t py, const dri_grect_t *r) {
    return (px >= r->g_x) && (py >= r->g_y) &&
           (px < (int32_t)r->g_x + r->g_w) &&
           (py < (int32_t)r->g_y + r->g_h);
}

static void record_tape(dri_aes_ctx_t *ctx, uint16_t ev_type, uint32_t ev_data) {
    if (!ctx || !ctx->tape_recording || ctx->tape_count >= DRI_AES_TAPE_MAX) {
        return;
    }
    ctx->tape[ctx->tape_count].ev_type = ev_type;
    ctx->tape[ctx->tape_count].ev_data = ev_data;
    ctx->tape_count++;
}

static int check_reentrant(const dri_aes_ctx_t *ctx) {
    return (ctx && ctx->in_userdef) ? DRI_AES_ERR_REENTRANT : DRI_AES_OK;
}

/* =========================================================================
 * Initialization & Application Registry
 * ========================================================================= */

size_t dri_aes_ctx_size(void) {
    return sizeof(dri_aes_ctx_t);
}

int32_t dri_aes_set_desktop(dri_aes_ctx_t *ctx, int16_t x, int16_t y, int16_t w, int16_t h) {
    if (!ctx || w <= 0 || h <= 0) {
        return DRI_AES_ERR_INVAL;
    }
    ctx->desktop.g_x = x;
    ctx->desktop.g_y = y;
    ctx->desktop.g_w = w;
    ctx->desktop.g_h = h;
    return DRI_AES_OK;
}

int32_t dri_aes_init(dri_aes_ctx_t *ctx, int16_t desk_w, int16_t desk_h, int16_t char_w, int16_t char_h) {
    if (!ctx || desk_w <= 0 || desk_h <= 0) {
        return DRI_AES_ERR_INVAL;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->desktop.g_x   = 0;
    ctx->desktop.g_y   = 0;
    ctx->desktop.g_w   = desk_w;
    ctx->desktop.g_h   = desk_h;
    ctx->char_w        = (char_w > 0) ? char_w : 8;
    ctx->char_h        = (char_h > 0) ? char_h : 16;
    ctx->box_w         = (int16_t)(ctx->char_w + 2);
    ctx->box_h         = (int16_t)(ctx->char_h + 2);
    ctx->top_whandle   = DRI_AES_NIL;
    ctx->next_z        = 1;
    ctx->orect_whandle = DRI_AES_NIL;
    ctx->update_owner  = DRI_AES_NIL;
    ctx->mctrl_owner   = DRI_AES_NIL;

    /* Hard-lock all 7 non-clinical constitutional invariants */
    ctx->advisory_only               = 1u;
    ctx->clinical_action_authorized  = 0u;
    ctx->cure_claim                  = 0u;
    ctx->wet_lab_validation_required = 1u;
    ctx->sentience_claimed           = 0u;
    ctx->zoe_clone_claimed           = 0u;
    ctx->l5_agi_qualified            = 0u;
    return DRI_AES_OK;
}

int32_t dri_aes_appl_init(dri_aes_ctx_t *ctx, const char *name8, int16_t *out_ap_id) {
    uint32_t i;
    if (!ctx || !out_ap_id) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    for (i = 0u; i < DRI_AES_MAX_APPS; ++i) {
        if (!ctx->apps[i].active) {
            memset(&ctx->apps[i], 0, sizeof(ctx->apps[i]));
            ctx->apps[i].active = 1u;
            normalize_app_name(name8, ctx->apps[i].name);
            *out_ap_id = (int16_t)(i + 1u);
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_FULL;
}

int32_t dri_aes_appl_exit(dri_aes_ctx_t *ctx, int16_t ap_id) {
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    if (!ctx->apps[ap_id - 1].active) return DRI_AES_ERR_NOTFOUND;
    (void)dri_aes_abort_app(ctx, ap_id);
    ctx->apps[ap_id - 1].active = 0u;
    return DRI_AES_OK;
}

int32_t dri_aes_appl_find(const dri_aes_ctx_t *ctx, const char *name8) {
    char target[9];
    uint32_t i;
    if (!ctx || !name8) return DRI_AES_ERR_INVAL;
    normalize_app_name(name8, target);
    for (i = 0u; i < DRI_AES_MAX_APPS; ++i) {
        if (ctx->apps[i].active && memcmp(ctx->apps[i].name, target, 8u) == 0) {
            return (int32_t)(i + 1u);
        }
    }
    return DRI_AES_ERR_NOTFOUND;
}

int32_t dri_aes_abort_app(dri_aes_ctx_t *ctx, int16_t ap_id) {
    uint32_t i;
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    /* Crash-safe release of orphaned Screen/Mouse locks (cures GEM SM deadlock) */
    if (ctx->update_owner == ap_id && ctx->update_depth > 0u) {
        ctx->update_depth = 0u;
        ctx->update_owner = DRI_AES_NIL;
        ctx->orphaned_locks_recovered++;
    }
    if (ctx->mctrl_owner == ap_id && ctx->mctrl_depth > 0u) {
        ctx->mctrl_depth = 0u;
        ctx->mctrl_owner = DRI_AES_NIL;
        ctx->orphaned_locks_recovered++;
    }
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].owner_ap_id == ap_id) {
            ctx->wins[i].open = 0u;
            ctx->wins[i].allocated = 0u;
        }
    }
    /* Recompute top window */
    ctx->top_whandle = DRI_AES_NIL;
    {
        int16_t best_z = -1;
        for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
            if (ctx->wins[i].allocated && ctx->wins[i].open && ctx->wins[i].z_order > best_z) {
                best_z = ctx->wins[i].z_order;
                ctx->top_whandle = (int16_t)(i + 1u);
            }
        }
    }
    return DRI_AES_OK;
}

/* =========================================================================
 * 16-Byte + Word-2 Overflow IPC Pipes (appl_write / appl_read)
 * ========================================================================= */

int32_t dri_aes_appl_write(dri_aes_ctx_t *ctx, int16_t dst_ap_id, uint16_t len, const void *buf) {
    dri_aes_app_t *app;
    const uint8_t *src = (const uint8_t *)buf;
    uint16_t i;
    if (!ctx || !buf || len == 0u || dst_ap_id < 1 || dst_ap_id > (int16_t)DRI_AES_MAX_APPS) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    app = &ctx->apps[dst_ap_id - 1];
    if (!app->active) return DRI_AES_ERR_NOTFOUND;
    if ((uint32_t)app->count + (uint32_t)len > DRI_AES_PIPE_BYTES) {
        return DRI_AES_ERR_FULL;
    }
    for (i = 0u; i < len; ++i) {
        app->pipe[app->tail] = src[i];
        app->tail = (uint16_t)((app->tail + 1u) % DRI_AES_PIPE_BYTES);
        app->count++;
    }
    return DRI_AES_OK;
}

int32_t dri_aes_appl_read(dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t len, void *buf) {
    dri_aes_app_t *app;
    uint8_t *dst = (uint8_t *)buf;
    uint16_t i;
    if (!ctx || !buf || len == 0u || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    app = &ctx->apps[ap_id - 1];
    if (!app->active) return DRI_AES_ERR_NOTFOUND;
    if (app->count < len) return DRI_AES_ERR_NOTFOUND;
    for (i = 0u; i < len; ++i) {
        dst[i] = app->pipe[app->head];
        app->head = (uint16_t)((app->head + 1u) % DRI_AES_PIPE_BYTES);
        app->count--;
    }
    return DRI_AES_OK;
}

/* =========================================================================
 * Flat 24-Byte OBJECT[] Sibling-Child Ring, rsrc_obfix, G_USERDEF & TEDINFO
 * ========================================================================= */

int32_t dri_aes_obj_reset(dri_aes_ctx_t *ctx) {
    if (!ctx) return DRI_AES_ERR_INVAL;
    memset(ctx->objs, 0, sizeof(ctx->objs));
    ctx->obj_count = 0u;
    return DRI_AES_OK;
}

int32_t dri_aes_obj_load_rsh(dri_aes_ctx_t *ctx, const dri_gem_obj_t *rsh_objs, uint16_t count) {
    if (!ctx || !rsh_objs || count == 0u || count > DRI_AES_MAX_OBJS) {
        return DRI_AES_ERR_INVAL;
    }
    memcpy(ctx->objs, rsh_objs, (size_t)count * sizeof(dri_gem_obj_t));
    ctx->obj_count = count;
    return DRI_AES_OK;
}

int32_t dri_aes_obj_alloc(dri_aes_ctx_t *ctx, uint16_t ob_type, uint16_t ob_flags, uint16_t ob_state,
                          uint32_t ob_spec, int16_t x, int16_t y, int16_t w, int16_t h, int16_t *out_idx) {
    uint16_t idx;
    dri_gem_obj_t *o;
    if (!ctx || !out_idx) return DRI_AES_ERR_INVAL;
    if (ctx->obj_count >= DRI_AES_MAX_OBJS) return DRI_AES_ERR_FULL;
    idx = ctx->obj_count++;
    o = &ctx->objs[idx];
    o->ob_next   = DRI_AES_NIL;
    o->ob_head   = DRI_AES_NIL;
    o->ob_tail   = DRI_AES_NIL;
    o->ob_type   = ob_type;
    o->ob_flags  = ob_flags;
    o->ob_state  = ob_state;
    o->ob_spec   = ob_spec;
    o->ob_x      = x;
    o->ob_y      = y;
    o->ob_width  = w;
    o->ob_height = h;
    *out_idx = (int16_t)idx;
    return DRI_AES_OK;
}

int32_t dri_aes_objc_add(dri_aes_ctx_t *ctx, int16_t parent, int16_t child) {
    dri_gem_obj_t *p;
    dri_gem_obj_t *c;
    if (!ctx || parent < 0 || child < 0 || parent == child ||
        (uint16_t)parent >= ctx->obj_count || (uint16_t)child >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    p = &ctx->objs[parent];
    c = &ctx->objs[child];
    /* Authentic Balma & Fitler ring: tail child's ob_next wraps back to parent */
    if (p->ob_head == DRI_AES_NIL) {
        p->ob_head = child;
        p->ob_tail = child;
        c->ob_next = parent;
    } else {
        ctx->objs[p->ob_tail].ob_next = child;
        p->ob_tail = child;
        c->ob_next = parent;
    }
    return DRI_AES_OK;
}

int32_t dri_aes_objc_parent(const dri_aes_ctx_t *ctx, int16_t obj) {
    int16_t cur, nxt;
    uint16_t guard = 0u;
    if (!ctx || obj <= 0 || (uint16_t)obj >= ctx->obj_count) {
        return DRI_AES_NIL;
    }
    cur = obj;
    while (guard++ < DRI_AES_MAX_OBJS) {
        nxt = ctx->objs[cur].ob_next;
        if (nxt == DRI_AES_NIL || nxt < 0 || (uint16_t)nxt >= ctx->obj_count) {
            return DRI_AES_NIL;
        }
        if (ctx->objs[nxt].ob_tail == cur) {
            return (int32_t)nxt;
        }
        cur = nxt;
    }
    return DRI_AES_NIL;
}

int32_t dri_aes_objc_offset(const dri_aes_ctx_t *ctx, int16_t obj, int16_t *out_x, int16_t *out_y) {
    int32_t x = 0, y = 0;
    int16_t cur = obj;
    uint16_t guard = 0u;
    if (!ctx || !out_x || !out_y || obj < 0 || (uint16_t)obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    while (cur != DRI_AES_NIL && cur >= 0 && (uint16_t)cur < ctx->obj_count && guard++ < DRI_AES_MAX_OBJS) {
        x += ctx->objs[cur].ob_x;
        y += ctx->objs[cur].ob_y;
        cur = (int16_t)dri_aes_objc_parent(ctx, cur);
    }
    *out_x = (int16_t)x;
    *out_y = (int16_t)y;
    return DRI_AES_OK;
}

static int16_t find_recursive(const dri_aes_ctx_t *ctx, int16_t obj, int16_t depth,
                              int16_t ox, int16_t oy, int16_t mx, int16_t my) {
    const dri_gem_obj_t *o;
    dri_grect_t r;
    int16_t best, ch;
    uint16_t guard = 0u;
    if (obj < 0 || (uint16_t)obj >= ctx->obj_count) return DRI_AES_NIL;
    o = &ctx->objs[obj];
    if (o->ob_flags & DRI_OF_HIDETREE) return DRI_AES_NIL;
    r.g_x = (int16_t)(ox + o->ob_x);
    r.g_y = (int16_t)(oy + o->ob_y);
    r.g_w = o->ob_width;
    r.g_h = o->ob_height;
    if (!point_in_rect(mx, my, &r)) return DRI_AES_NIL;

    best = obj;
    if (depth > 0 && o->ob_head != DRI_AES_NIL) {
        ch = o->ob_head;
        while (ch != DRI_AES_NIL && ch != obj && guard++ < DRI_AES_MAX_OBJS) {
            int16_t hit = find_recursive(ctx, ch, (int16_t)(depth - 1), r.g_x, r.g_y, mx, my);
            if (hit != DRI_AES_NIL) {
                best = hit;
            }
            if (ch == o->ob_tail) break;
            ch = ctx->objs[ch].ob_next;
        }
    }
    return best;
}

int32_t dri_aes_objc_find(const dri_aes_ctx_t *ctx, int16_t start_obj, int16_t depth, int16_t mx, int16_t my) {
    int16_t px = 0, py = 0;
    int16_t par;
    if (!ctx || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_NIL;
    }
    par = (int16_t)dri_aes_objc_parent(ctx, start_obj);
    if (par != DRI_AES_NIL) {
        (void)dri_aes_objc_offset(ctx, par, &px, &py);
    }
    return (int32_t)find_recursive(ctx, start_obj, depth, px, py, mx, my);
}

int32_t dri_aes_objc_change(dri_aes_ctx_t *ctx, int16_t obj, uint16_t new_state) {
    if (!ctx || obj < 0 || (uint16_t)obj >= ctx->obj_count) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    ctx->objs[obj].ob_state = new_state;
    return DRI_AES_OK;
}

static int16_t obfix_coord(int16_t packed, int16_t cell_size) {
    /* Authentic GEM rsrc_obfix: low byte = char cells, high byte = fine pixel offset */
    int16_t cells = (int16_t)(packed & 0x00FF);
    int16_t fine  = (int16_t)((packed >> 8) & 0x00FF);
    if (fine >= 128) fine -= 256;
    return (int16_t)(cells * cell_size + fine);
}

int32_t dri_aes_rsrc_obfix(dri_aes_ctx_t *ctx, int16_t obj) {
    dri_gem_obj_t *o;
    if (!ctx || obj < 0 || (uint16_t)obj >= ctx->obj_count) return DRI_AES_ERR_INVAL;
    o = &ctx->objs[obj];
    o->ob_x      = obfix_coord(o->ob_x, ctx->char_w);
    o->ob_y      = obfix_coord(o->ob_y, ctx->char_h);
    o->ob_width  = obfix_coord(o->ob_width, ctx->char_w);
    o->ob_height = obfix_coord(o->ob_height, ctx->char_h);
    return DRI_AES_OK;
}

int32_t dri_aes_register_userdef(dri_aes_ctx_t *ctx, uint8_t slot, dri_aes_userdef_fn fn, uintptr_t parm) {
    if (!ctx || slot >= 16u || !fn) return DRI_AES_ERR_INVAL;
    ctx->userblks[slot].ub_code = fn;
    ctx->userblks[slot].ub_parm = parm;
    return DRI_AES_OK;
}

static int32_t draw_obj_recursive(dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                                  int16_t obj, int16_t depth, int16_t ox, int16_t oy,
                                  const dri_grect_t *clip) {
    const dri_gem_obj_t *o;
    dri_grect_t r, vis;
    uint16_t base_type;
    int16_t ch;
    uint16_t guard = 0u;
    if (obj < 0 || (uint16_t)obj >= ctx->obj_count) return DRI_AES_OK;
    o = &ctx->objs[obj];
    if (o->ob_flags & DRI_OF_HIDETREE) return DRI_AES_OK;

    r.g_x = (int16_t)(ox + o->ob_x);
    r.g_y = (int16_t)(oy + o->ob_y);
    r.g_w = o->ob_width;
    r.g_h = o->ob_height;
    vis = r;
    if (clip && !dri_rc_intersect(clip, &vis)) {
        return DRI_AES_OK;
    }

    base_type = (uint16_t)(o->ob_type & 0x00FFu);
    if (base_type == DRI_G_USERDEF) {
        uint8_t slot = (uint8_t)(o->ob_spec & 0x0Fu);
        if (ctx->userblks[slot].ub_code != NULL) {
            dri_aes_parmblk_t pb;
            pb.pb_tree      = ctx->objs;
            pb.pb_obj       = obj;
            pb.pb_prevstate = o->ob_state;
            pb.pb_currstate = o->ob_state;
            pb.pb_rect      = r;
            pb.pb_clip      = clip ? *clip : r;
            pb.pb_parm      = ctx->userblks[slot].ub_parm;
            /* Enforce Balma & Fitler Ch 5 p. 331: dr_code is VDI-only, zero AES reentry */
            ctx->in_userdef = 1u;
            (void)ctx->userblks[slot].ub_code(&pb, vdi, vwk);
            ctx->in_userdef = 0u;
        }
    } else if (vdi != NULL && vwk > 0) {
        uint32_t col = (o->ob_state & DRI_OS_SELECTED) ? vdi->palette[4] : vdi->palette[0];
        if (vdi->screen.fd_nplanes != 32u) {
            col = (o->ob_state & DRI_OS_SELECTED) ? 4u : 0u;
        }
        if (base_type == DRI_G_BOX || base_type == DRI_G_BUTTON || base_type == DRI_G_BOXTEXT) {
            (void)dri_vdi_vsf_color(vdi, vwk, col);
            (void)dri_vdi_v_bar(vdi, vwk, &vis);
        }
    }

    if (depth > 0 && o->ob_head != DRI_AES_NIL) {
        ch = o->ob_head;
        while (ch != DRI_AES_NIL && ch != obj && guard++ < DRI_AES_MAX_OBJS) {
            (void)draw_obj_recursive(ctx, vdi, vwk, ch, (int16_t)(depth - 1), r.g_x, r.g_y, clip);
            if (ch == o->ob_tail) break;
            ch = ctx->objs[ch].ob_next;
        }
    }
    return DRI_AES_OK;
}

int32_t dri_aes_objc_draw(dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                          int16_t start_obj, int16_t depth, const dri_grect_t *clip) {
    int16_t px = 0, py = 0, par;
    if (!ctx || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    par = (int16_t)dri_aes_objc_parent(ctx, start_obj);
    if (par != DRI_AES_NIL) {
        (void)dri_aes_objc_offset(ctx, par, &px, &py);
    }
    if (vdi && vwk > 0 && clip) {
        (void)dri_vdi_vs_clip(vdi, vwk, 1, clip);
    }
    return draw_obj_recursive(ctx, vdi, vwk, start_obj, depth, px, py, clip);
}

int32_t dri_aes_ted_validate_char(char mask_ch, char input_ch) {
    /* Authentic Balma & Fitler Table 2.5 TEDINFO te_pvalid validators */
    int is_dig   = (input_ch >= '0' && input_ch <= '9');
    int is_upper = (input_ch >= 'A' && input_ch <= 'Z');
    int is_lower = (input_ch >= 'a' && input_ch <= 'z');
    int is_alpha = is_upper || is_lower;
    int is_space = (input_ch == ' ');
    int is_fname = is_upper || is_dig || input_ch == '_' || input_ch == '-' || input_ch == '.';
    switch (mask_ch) {
        case '9': return is_dig;
        case 'A': return is_upper || is_space;
        case 'a': return is_alpha || is_space;
        case 'N': return is_upper || is_dig || is_space;
        case 'n': return is_alpha || is_dig || is_space;
        case 'F': return is_fname || input_ch == '?' || input_ch == '*';
        case 'P': return is_fname || input_ch == '\\' || input_ch == ':' || input_ch == '?' || input_ch == '*';
        case 'p': return is_fname || input_ch == '\\' || input_ch == ':';
        case 'X': return (input_ch >= 32 && input_ch <= 126);
        default:  return 0;
    }
}

/* =========================================================================
 * Balanced wind_update & Overlapping Window ORECT Subtracter
 * ========================================================================= */

int32_t dri_aes_wind_update(dri_aes_ctx_t *ctx, int16_t ap_id, int32_t code) {
    if (!ctx || ap_id < 1) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    if (code == DRI_BEG_UPDATE) {
        if (ctx->update_depth > 0u && ctx->update_owner != ap_id) return DRI_AES_ERR_LOCKED;
        ctx->update_owner = ap_id;
        ctx->update_depth++;
        return DRI_AES_OK;
    }
    if (code == DRI_END_UPDATE) {
        if (ctx->update_depth == 0u || ctx->update_owner != ap_id) return DRI_AES_ERR_LOCKED;
        ctx->update_depth--;
        if (ctx->update_depth == 0u) ctx->update_owner = DRI_AES_NIL;
        return DRI_AES_OK;
    }
    if (code == DRI_BEG_MCTRL) {
        if (ctx->mctrl_depth > 0u && ctx->mctrl_owner != ap_id) return DRI_AES_ERR_LOCKED;
        ctx->mctrl_owner = ap_id;
        ctx->mctrl_depth++;
        return DRI_AES_OK;
    }
    if (code == DRI_END_MCTRL) {
        if (ctx->mctrl_depth == 0u || ctx->mctrl_owner != ap_id) return DRI_AES_ERR_LOCKED;
        ctx->mctrl_depth--;
        if (ctx->mctrl_depth == 0u) ctx->mctrl_owner = DRI_AES_NIL;
        return DRI_AES_OK;
    }
    return DRI_AES_ERR_INVAL;
}

static void copy_cstr_bounded(char *dst, size_t cap, const char *src) {
    size_t i = 0u;
    if (!dst || cap == 0u) return;
    if (src) {
        while (i + 1u < cap && src[i] != '\0') {
            dst[i] = src[i];
            i++;
        }
    }
    dst[i] = '\0';
}

int32_t dri_aes_wind_calc(int32_t wc_type, uint16_t kind, const dri_grect_t *in_r, dri_grect_t *out_r) {
    int16_t title_h = (kind & DRI_WK_NAME) ? 18 : 2;
    int16_t info_h  = (kind & DRI_WK_INFO) ? 16 : 0;
    int16_t top_h   = (int16_t)(title_h + info_h);
    int16_t bot_h   = (kind & (DRI_WK_HSLIDE | DRI_WK_SIZER)) ? 14 : 2;
    int16_t right_w = (kind & (DRI_WK_VSLIDE | DRI_WK_SIZER)) ? 14 : 2;
    int16_t left_w  = 2;
    if (!in_r || !out_r) return DRI_AES_ERR_INVAL;
    if (wc_type == DRI_WC_WORK) {
        out_r->g_x = (int16_t)(in_r->g_x + left_w);
        out_r->g_y = (int16_t)(in_r->g_y + top_h);
        out_r->g_w = (int16_t)((in_r->g_w > left_w + right_w) ? (in_r->g_w - left_w - right_w) : 0);
        out_r->g_h = (int16_t)((in_r->g_h > top_h + bot_h) ? (in_r->g_h - top_h - bot_h) : 0);
        return DRI_AES_OK;
    }
    if (wc_type == DRI_WC_BORDER) {
        out_r->g_x = (int16_t)(in_r->g_x - left_w);
        out_r->g_y = (int16_t)(in_r->g_y - top_h);
        out_r->g_w = (int16_t)(in_r->g_w + left_w + right_w);
        out_r->g_h = (int16_t)(in_r->g_h + top_h + bot_h);
        return DRI_AES_OK;
    }
    return DRI_AES_ERR_INVAL;
}

static dri_grect_t clamp_win_rect(const dri_aes_ctx_t *ctx, const dri_grect_t *in_r) {
    dri_grect_t r = *in_r;
    int16_t min_w = 140;
    int16_t min_h = 88;
    int16_t min_y = ctx->desktop.g_y;
    int16_t max_x = (int16_t)(ctx->desktop.g_x + ctx->desktop.g_w - 48);
    int16_t max_y = (int16_t)(ctx->desktop.g_y + ctx->desktop.g_h - 32);
    if (r.g_w < min_w) r.g_w = min_w;
    if (r.g_h < min_h) r.g_h = min_h;
    if (r.g_w > ctx->desktop.g_w) r.g_w = ctx->desktop.g_w;
    if (r.g_h > ctx->desktop.g_h) r.g_h = ctx->desktop.g_h;
    if (r.g_y < min_y) r.g_y = min_y;
    if (r.g_x + r.g_w < ctx->desktop.g_x + 48) r.g_x = (int16_t)(ctx->desktop.g_x + 48 - r.g_w);
    if (r.g_x > max_x) r.g_x = max_x;
    if (r.g_y > max_y) r.g_y = max_y;
    return r;
}

int32_t dri_aes_wind_create(dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t kind, const dri_grect_t *full_r, int16_t *out_wh) {
    uint32_t i;
    if (!ctx || !full_r || !out_wh || ap_id < 1) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (!ctx->wins[i].allocated) {
            dri_aes_win_t *w = &ctx->wins[i];
            memset(w, 0, sizeof(*w));
            w->allocated   = 1u;
            w->open        = 0u;
            w->owner_ap_id = ap_id;
            w->kind        = kind;
            w->full        = *full_r;
            w->hslsiz      = 1000u;
            w->vslsiz      = 1000u;
            *out_wh = (int16_t)(i + 1u);
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_FULL;
}

int32_t dri_aes_wind_open(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *curr_r) {
    dri_aes_win_t *w;
    if (!ctx || !curr_r || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    w->curr = *curr_r;
    w->prev = *curr_r;
    w->is_fulled = 0u;
    (void)dri_aes_wind_calc(DRI_WC_WORK, w->kind, &w->curr, &w->work);
    w->open = 1u;
    w->z_order = ctx->next_z++;
    ctx->top_whandle = wh;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_close(dri_aes_ctx_t *ctx, int16_t wh) {
    uint32_t i;
    int16_t best_z = -1;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated) return DRI_AES_ERR_NOTFOUND;
    ctx->wins[wh - 1].open = 0u;
    ctx->top_whandle = DRI_AES_NIL;
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].open && ctx->wins[i].z_order > best_z) {
            best_z = ctx->wins[i].z_order;
            ctx->top_whandle = (int16_t)(i + 1u);
        }
    }
    return DRI_AES_OK;
}

int32_t dri_aes_wind_delete(dri_aes_ctx_t *ctx, int16_t wh) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    (void)dri_aes_wind_close(ctx, wh);
    ctx->wins[wh - 1].allocated = 0u;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_top(dri_aes_ctx_t *ctx, int16_t wh) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated || !ctx->wins[wh - 1].open) return DRI_AES_ERR_NOTFOUND;
    ctx->wins[wh - 1].z_order = ctx->next_z++;
    ctx->top_whandle = wh;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_curr(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *curr_r) {
    dri_aes_win_t *w;
    if (!ctx || !curr_r || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    w->prev = w->curr;
    w->curr = clamp_win_rect(ctx, curr_r);
    w->is_fulled = 0u;
    (void)dri_aes_wind_calc(DRI_WC_WORK, w->kind, &w->curr, &w->work);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_full(dri_aes_ctx_t *ctx, int16_t wh) {
    dri_aes_win_t *w;
    dri_grect_t target;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open) return DRI_AES_ERR_NOTFOUND;
    if (w->is_fulled) {
        target = w->prev;
        w->is_fulled = 0u;
    } else {
        w->prev = w->curr;
        target = w->full;
        if (target.g_w <= 0 || target.g_h <= 0) target = ctx->desktop;
        w->is_fulled = 1u;
    }
    w->curr = clamp_win_rect(ctx, &target);
    (void)dri_aes_wind_calc(DRI_WC_WORK, w->kind, &w->curr, &w->work);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_title(dri_aes_ctx_t *ctx, int16_t wh, const char *title) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated) return DRI_AES_ERR_NOTFOUND;
    copy_cstr_bounded(ctx->wins[wh - 1].title, sizeof(ctx->wins[wh - 1].title), title);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_info(dri_aes_ctx_t *ctx, int16_t wh, const char *info) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated) return DRI_AES_ERR_NOTFOUND;
    copy_cstr_bounded(ctx->wins[wh - 1].info, sizeof(ctx->wins[wh - 1].info), info);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_slider(dri_aes_ctx_t *ctx, int16_t wh, int32_t is_vert, uint16_t pos, uint16_t size) {
    dri_aes_win_t *w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    if (pos > 1000u) pos = 1000u;
    if (size < 80u) size = 80u;
    if (size > 1000u) size = 1000u;
    if (is_vert) {
        w->vslide = pos;
        w->vslsiz = size;
    } else {
        w->hslide = pos;
        w->hslsiz = size;
    }
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_rect(const dri_aes_ctx_t *ctx, int16_t wh, int32_t field, dri_grect_t *out_r) {
    const dri_aes_win_t *w;
    if (!ctx || !out_r || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    switch (field) {
        case DRI_WF_WORKXYWH: *out_r = w->work; return DRI_AES_OK;
        case DRI_WF_CURRXYWH: *out_r = w->curr; return DRI_AES_OK;
        case DRI_WF_PREVXYWH: *out_r = w->prev; return DRI_AES_OK;
        case DRI_WF_FULLXYWH: *out_r = w->full; return DRI_AES_OK;
        default: return DRI_AES_ERR_INVAL;
    }
}

int32_t dri_aes_wind_get_meta(const dri_aes_ctx_t *ctx, int16_t wh,
                              int16_t *out_open, int16_t *out_z, uint16_t *out_kind,
                              uint16_t *out_hslide, uint16_t *out_vslide,
                              uint16_t *out_hslsiz, uint16_t *out_vslsiz,
                              char *out_title, size_t title_cap,
                              char *out_info, size_t info_cap) {
    const dri_aes_win_t *w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    if (out_open)   *out_open   = (int16_t)w->open;
    if (out_z)      *out_z      = w->z_order;
    if (out_kind)   *out_kind   = w->kind;
    if (out_hslide) *out_hslide = w->hslide;
    if (out_vslide) *out_vslide = w->vslide;
    if (out_hslsiz) *out_hslsiz = w->hslsiz;
    if (out_vslsiz) *out_vslsiz = w->vslsiz;
    if (out_title && title_cap > 0u) copy_cstr_bounded(out_title, title_cap, w->title);
    if (out_info  && info_cap  > 0u) copy_cstr_bounded(out_info,  info_cap,  w->info);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_top(const dri_aes_ctx_t *ctx) {
    if (!ctx) return DRI_AES_NIL;
    return (int32_t)ctx->top_whandle;
}

int32_t dri_aes_wind_z_order(const dri_aes_ctx_t *ctx, int16_t *out_handles, uint16_t cap, uint16_t *out_count) {
    int16_t tmp[DRI_AES_MAX_WINS];
    uint16_t n = 0u, i, j;
    if (!ctx || !out_handles || !out_count) return DRI_AES_ERR_INVAL;
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].open) {
            tmp[n++] = (int16_t)(i + 1u);
        }
    }
    /* Insertion sort back-to-front by ascending z_order */
    for (i = 1u; i < n; ++i) {
        int16_t key = tmp[i];
        int16_t kz = ctx->wins[key - 1].z_order;
        j = i;
        while (j > 0u && ctx->wins[tmp[j - 1u] - 1].z_order > kz) {
            tmp[j] = tmp[j - 1u];
            j--;
        }
        tmp[j] = key;
    }
    if (n > cap) n = cap;
    for (i = 0u; i < n; ++i) out_handles[i] = tmp[i];
    *out_count = n;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_find(const dri_aes_ctx_t *ctx, int16_t mx, int16_t my) {
    int16_t best_wh = 0;
    int16_t best_z = -1;
    uint32_t i;
    if (!ctx) return 0;
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        const dri_aes_win_t *w = &ctx->wins[i];
        if (w->allocated && w->open && point_in_rect(mx, my, &w->curr)) {
            if (w->z_order > best_z) {
                best_z = w->z_order;
                best_wh = (int16_t)(i + 1u);
            }
        }
    }
    return (int32_t)best_wh;
}

int32_t dri_aes_wind_hit_test(const dri_aes_ctx_t *ctx, int16_t wh, int16_t mx, int16_t my) {
    const dri_aes_win_t *w;
    int16_t rx, ry, x1, y1, title_h, info_h, bot_h, right_w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_WHIT_NONE;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open || !point_in_rect(mx, my, &w->curr)) return DRI_WHIT_NONE;
    if (point_in_rect(mx, my, &w->work)) return DRI_WHIT_WORK;

    rx = w->curr.g_x;
    ry = w->curr.g_y;
    x1 = (int16_t)(rx + w->curr.g_w);
    y1 = (int16_t)(ry + w->curr.g_h);
    title_h = (w->kind & DRI_WK_NAME) ? 18 : 2;
    info_h  = (w->kind & DRI_WK_INFO) ? 16 : 0;
    bot_h   = (w->kind & (DRI_WK_HSLIDE | DRI_WK_SIZER)) ? 14 : 2;
    right_w = (w->kind & (DRI_WK_VSLIDE | DRI_WK_SIZER)) ? 14 : 2;

    /* Title bar strip */
    if ((w->kind & DRI_WK_NAME) && my >= ry && my < (int16_t)(ry + title_h)) {
        if ((w->kind & DRI_WK_CLOSER) && mx < (int16_t)(rx + 20)) return DRI_WHIT_CLOSER;
        if ((w->kind & DRI_WK_FULLER) && mx >= (int16_t)(x1 - 20)) return DRI_WHIT_FULLER;
        return DRI_WHIT_TITLE;
    }
    /* Info line strip */
    if ((w->kind & DRI_WK_INFO) && my >= (int16_t)(ry + title_h) && my < (int16_t)(ry + title_h + info_h)) {
        return DRI_WHIT_INFO;
    }
    /* Bottom-right sizer corner */
    if ((w->kind & DRI_WK_SIZER) && mx >= (int16_t)(x1 - right_w) && my >= (int16_t)(y1 - bot_h)) {
        return DRI_WHIT_SIZER;
    }
    /* Right vertical scrollbar */
    if ((w->kind & DRI_WK_VSLIDE) && mx >= (int16_t)(x1 - right_w) &&
        my >= (int16_t)(ry + title_h + info_h) && my < (int16_t)(y1 - bot_h)) {
        if ((w->kind & DRI_WK_UPARROW) && my < (int16_t)(ry + title_h + info_h + 14)) return DRI_WHIT_UPARROW;
        if ((w->kind & DRI_WK_DNARROW) && my >= (int16_t)(y1 - bot_h - 14)) return DRI_WHIT_DNARROW;
        return DRI_WHIT_VSLIDE;
    }
    /* Bottom horizontal scrollbar */
    if ((w->kind & DRI_WK_HSLIDE) && my >= (int16_t)(y1 - bot_h) && mx < (int16_t)(x1 - right_w)) {
        if ((w->kind & DRI_WK_LFARROW) && mx < (int16_t)(rx + 16)) return DRI_WHIT_LFARROW;
        if ((w->kind & DRI_WK_RTARROW) && mx >= (int16_t)(x1 - right_w - 16)) return DRI_WHIT_RTARROW;
        return DRI_WHIT_HSLIDE;
    }
    return DRI_WHIT_BORDER;
}

int32_t dri_aes_wind_post_msg(dri_aes_ctx_t *ctx, int16_t wh, int16_t msg_type,
                              int16_t p4, int16_t p5, int16_t p6, int16_t p7) {
    int16_t msg[8];
    const dri_aes_win_t *w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    msg[0] = msg_type;
    msg[1] = 0; /* AES sender */
    msg[2] = 0; /* 0 extra bytes */
    msg[3] = wh;
    msg[4] = p4;
    msg[5] = p5;
    msg[6] = p6;
    msg[7] = p7;
    return dri_aes_appl_write(ctx, w->owner_ap_id, 16u, msg);
}

/* Exact geometric subtraction of occluder `occ` from `list[0..*count]` into disjoint ORECTs */
static void subtract_occluder(dri_grect_t *list, uint16_t *count, uint16_t cap, const dri_grect_t *occ) {
    dri_grect_t next[DRI_AES_MAX_ORECTS];
    uint16_t out_n = 0u;
    uint16_t i;
    for (i = 0u; i < *count; ++i) {
        dri_grect_t r = list[i];
        dri_grect_t inter = r;
        if (!dri_rc_intersect(occ, &inter)) {
            if (out_n < cap) next[out_n++] = r;
            continue;
        }
        /* Top strip above occluder */
        if (inter.g_y > r.g_y && out_n < cap) {
            dri_grect_t t = {r.g_x, r.g_y, r.g_w, (int16_t)(inter.g_y - r.g_y)};
            next[out_n++] = t;
        }
        /* Bottom strip below occluder */
        {
            int16_t r_bot = (int16_t)(r.g_y + r.g_h);
            int16_t i_bot = (int16_t)(inter.g_y + inter.g_h);
            if (i_bot < r_bot && out_n < cap) {
                dri_grect_t b = {r.g_x, i_bot, r.g_w, (int16_t)(r_bot - i_bot)};
                next[out_n++] = b;
            }
        }
        /* Left strip alongside occluder */
        if (inter.g_x > r.g_x && out_n < cap) {
            dri_grect_t l = {r.g_x, inter.g_y, (int16_t)(inter.g_x - r.g_x), inter.g_h};
            next[out_n++] = l;
        }
        /* Right strip alongside occluder */
        {
            int16_t r_rgt = (int16_t)(r.g_x + r.g_w);
            int16_t i_rgt = (int16_t)(inter.g_x + inter.g_w);
            if (i_rgt < r_rgt && out_n < cap) {
                dri_grect_t rg = {i_rgt, inter.g_y, (int16_t)(r_rgt - i_rgt), inter.g_h};
                next[out_n++] = rg;
            }
        }
    }
    memcpy(list, next, (size_t)out_n * sizeof(dri_grect_t));
    *count = out_n;
}

int32_t dri_aes_wind_first_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box) {
    const dri_aes_win_t *w;
    dri_grect_t seed;
    uint32_t i;
    if (!ctx || !out_box || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open) {
        out_box->g_x = out_box->g_y = out_box->g_w = out_box->g_h = 0;
        return DRI_AES_OK;
    }
    seed = w->work;
    if (!dri_rc_intersect(&ctx->desktop, &seed)) {
        ctx->orect_count = 0u;
        ctx->orect_cursor = 0u;
        out_box->g_x = out_box->g_y = out_box->g_w = out_box->g_h = 0;
        return DRI_AES_OK;
    }
    ctx->orects[0] = seed;
    ctx->orect_count = 1u;
    ctx->orect_cursor = 0u;
    ctx->orect_whandle = wh;

    /* Subtract every higher Z-order open window's outer border rect */
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if ((int16_t)(i + 1u) == wh) continue;
        if (ctx->wins[i].allocated && ctx->wins[i].open && ctx->wins[i].z_order > w->z_order) {
            subtract_occluder(ctx->orects, &ctx->orect_count, DRI_AES_MAX_ORECTS, &ctx->wins[i].curr);
        }
    }
    return dri_aes_wind_next_xywh(ctx, wh, out_box);
}

int32_t dri_aes_wind_next_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box) {
    if (!ctx || !out_box) return DRI_AES_ERR_INVAL;
    if (ctx->orect_whandle != wh || ctx->orect_cursor >= ctx->orect_count) {
        out_box->g_x = out_box->g_y = out_box->g_w = out_box->g_h = 0;
        return DRI_AES_OK;
    }
    *out_box = ctx->orects[ctx->orect_cursor++];
    return DRI_AES_OK;
}

int32_t dri_aes_wind_all_orects(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_rects, uint16_t cap, uint16_t *out_count) {
    dri_grect_t box;
    uint16_t n = 0u;
    if (!ctx || !out_rects || !out_count) return DRI_AES_ERR_INVAL;
    if (dri_aes_wind_first_xywh(ctx, wh, &box) != DRI_AES_OK) {
        *out_count = 0u;
        return DRI_AES_ERR_INVAL;
    }
    while (box.g_w > 0 && box.g_h > 0 && n < cap) {
        out_rects[n++] = box;
        if (dri_aes_wind_next_xywh(ctx, wh, &box) != DRI_AES_OK) break;
    }
    *out_count = n;
    return DRI_AES_OK;
}

/* =========================================================================
 * Unified 6-Flag evnt_multi & 6-Byte Deterministic Replay Tape
 * ========================================================================= */

void dri_aes_inject_mouse(dri_aes_ctx_t *ctx, int16_t x, int16_t y, uint16_t btn) {
    if (!ctx) return;
    if (x != ctx->mouse_x || y != ctx->mouse_y) {
        record_tape(ctx, DRI_TAPE_MOUSE, (((uint32_t)(uint16_t)x) << 16) | (uint32_t)(uint16_t)y);
    }
    if (btn != ctx->mouse_btn) {
        record_tape(ctx, DRI_TAPE_BUTTON, (uint32_t)btn);
    }
    ctx->mouse_x   = x;
    ctx->mouse_y   = y;
    ctx->mouse_btn = btn;
}

int32_t dri_aes_inject_key(dri_aes_ctx_t *ctx, uint16_t keycode, uint16_t kstate) {
    if (!ctx) return DRI_AES_ERR_INVAL;
    ctx->kbd_state = kstate;
    if (ctx->keyq_count >= DRI_AES_KEYQ_MAX) return DRI_AES_ERR_FULL;
    ctx->keyq[ctx->keyq_tail] = keycode;
    ctx->keyq_tail = (uint16_t)((ctx->keyq_tail + 1u) % DRI_AES_KEYQ_MAX);
    ctx->keyq_count++;
    record_tape(ctx, DRI_TAPE_KEY, (((uint32_t)kstate) << 16) | (uint32_t)keycode);
    return DRI_AES_OK;
}

void dri_aes_advance_clock(dri_aes_ctx_t *ctx, uint32_t delta_ms) {
    if (!ctx) return;
    ctx->now_ms += delta_ms;
    record_tape(ctx, DRI_TAPE_TIMER, delta_ms);
}

int32_t dri_aes_evnt_multi(dri_aes_ctx_t *ctx, int16_t ap_id, const dri_evnt_req_t *req, dri_evnt_out_t *out) {
    uint16_t fired = 0u;
    if (!ctx || !req || !out || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    memset(out, 0, sizeof(*out));
    out->mx      = ctx->mouse_x;
    out->my      = ctx->mouse_y;
    out->mbutton = ctx->mouse_btn;
    out->kstate  = ctx->kbd_state;

    if ((req->flags & DRI_MU_MESAG) && ctx->apps[ap_id - 1].active && ctx->apps[ap_id - 1].count >= 16u) {
        if (dri_aes_appl_read(ctx, ap_id, 16u, out->msg) == DRI_AES_OK) {
            fired |= DRI_MU_MESAG;
        }
    }
    if ((req->flags & DRI_MU_KEYBD) && ctx->keyq_count > 0u) {
        out->kreturn = ctx->keyq[ctx->keyq_head];
        ctx->keyq_head = (uint16_t)((ctx->keyq_head + 1u) % DRI_AES_KEYQ_MAX);
        ctx->keyq_count--;
        fired |= DRI_MU_KEYBD;
    }
    if (req->flags & DRI_MU_BUTTON) {
        if ((ctx->mouse_btn & req->bmask) == (req->bstate & req->bmask)) {
            out->breturn = (req->bclicks > 0u) ? 1u : 0u;
            fired |= DRI_MU_BUTTON;
        }
    }
    if (req->flags & DRI_MU_M1) {
        int inside = point_in_rect(ctx->mouse_x, ctx->mouse_y, &req->m1_rect);
        if ((req->m1_exit == 0u && inside) || (req->m1_exit != 0u && !inside)) {
            fired |= DRI_MU_M1;
        }
    }
    if (req->flags & DRI_MU_M2) {
        int inside = point_in_rect(ctx->mouse_x, ctx->mouse_y, &req->m2_rect);
        if ((req->m2_exit == 0u && inside) || (req->m2_exit != 0u && !inside)) {
            fired |= DRI_MU_M2;
        }
    }
    if (req->flags & DRI_MU_TIMER) {
        if (req->timer_ms == 0u) {
            /* Cooperative evnt_timer(0,0) yield (Balma & Fitler Ch 6 p. 341) */
            ctx->yield_count++;
            fired |= DRI_MU_TIMER;
        } else if (fired == 0u && ctx->now_ms >= req->timer_ms) {
            fired |= DRI_MU_TIMER;
        }
    }
    out->which = fired;
    return DRI_AES_OK;
}

void dri_aes_trecord_start(dri_aes_ctx_t *ctx) {
    if (!ctx) return;
    ctx->tape_count     = 0u;
    ctx->tape_play_idx  = 0u;
    ctx->tape_recording = 1u;
}

void dri_aes_trecord_stop(dri_aes_ctx_t *ctx) {
    if (!ctx) return;
    ctx->tape_recording = 0u;
    ctx->tape_play_idx  = 0u;
}

int32_t dri_aes_tplay_step(dri_aes_ctx_t *ctx) {
    dri_aes_tape_ev_t ev;
    uint8_t prev_rec;
    if (!ctx || ctx->tape_play_idx >= ctx->tape_count) {
        return DRI_AES_ERR_NOTFOUND;
    }
    ev = ctx->tape[ctx->tape_play_idx++];
    prev_rec = ctx->tape_recording;
    ctx->tape_recording = 0u;
    switch (ev.ev_type) {
        case DRI_TAPE_TIMER:
            ctx->now_ms += ev.ev_data;
            break;
        case DRI_TAPE_BUTTON:
            ctx->mouse_btn = (uint16_t)(ev.ev_data & 0xFFFFu);
            break;
        case DRI_TAPE_MOUSE:
            ctx->mouse_x = (int16_t)((ev.ev_data >> 16) & 0xFFFFu);
            ctx->mouse_y = (int16_t)(ev.ev_data & 0xFFFFu);
            break;
        case DRI_TAPE_KEY:
            (void)dri_aes_inject_key(ctx, (uint16_t)(ev.ev_data & 0xFFFFu), (uint16_t)((ev.ev_data >> 16) & 0xFFFFu));
            break;
        default:
            break;
    }
    ctx->tape_recording = prev_rec;
    return DRI_AES_OK;
}

/* =========================================================================
 * Bounded Declarative form_alert Parser ([icon 0..3][<=5x40c][<=3 btns])
 * ========================================================================= */

static const char *parse_bracket_span(const char *p, const char **out_start, size_t *out_len) {
    const char *end;
    if (!p || *p != '[') return NULL;
    p++;
    end = p;
    while (*end != '\0' && *end != ']') end++;
    if (*end != ']') return NULL;
    *out_start = p;
    *out_len = (size_t)(end - p);
    return end + 1;
}

int32_t dri_aes_parse_form_alert(int32_t def_button, const char *spec, dri_form_alert_t *out) {
    const char *s1, *s2, *s3, *p;
    size_t l1, l2, l3, i, col;
    if (!spec || !out) return DRI_AES_ERR_INVAL;
    memset(out, 0, sizeof(*out));

    p = parse_bracket_span(spec, &s1, &l1);
    p = parse_bracket_span(p, &s2, &l2);
    p = parse_bracket_span(p, &s3, &l3);
    if (!p || l1 != 1u || s1[0] < '0' || s1[0] > '3' || l2 == 0u || l3 == 0u) {
        return DRI_AES_ERR_INVAL;
    }
    out->icon_id = (uint8_t)(s1[0] - '0');

    /* Split body into <= 5 lines x <= 40 chars separated by '|' */
    out->line_count = 1u;
    col = 0u;
    for (i = 0u; i < l2; ++i) {
        if (s2[i] == '|') {
            if (out->line_count >= 5u) return DRI_AES_ERR_INVAL;
            out->line_count++;
            col = 0u;
        } else {
            if (col >= 40u) return DRI_AES_ERR_INVAL;
            out->lines[out->line_count - 1u][col++] = s2[i];
        }
    }

    /* Split buttons into <= 3 labels x <= 20 chars separated by '|' */
    out->button_count = 1u;
    col = 0u;
    for (i = 0u; i < l3; ++i) {
        if (s3[i] == '|') {
            if (out->button_count >= 3u) return DRI_AES_ERR_INVAL;
            out->button_count++;
            col = 0u;
        } else {
            if (col >= 20u) return DRI_AES_ERR_INVAL;
            out->buttons[out->button_count - 1u][col++] = s3[i];
        }
    }

    if (def_button < 0 || def_button > (int32_t)out->button_count) {
        return DRI_AES_ERR_INVAL;
    }
    out->default_button = (uint8_t)def_button;
    return DRI_AES_OK;
}
