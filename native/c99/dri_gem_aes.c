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

static size_t cstr_len_bounded(const char *s, size_t max_n) {
    size_t n = 0u;
    if (!s) return 0u;
    while (n < max_n && s[n] != '\0') {
        n++;
    }
    return n;
}

static int16_t resolve_ap_id(const dri_aes_ctx_t *ctx, int16_t ap_id) {
    uint32_t i;
    if (!ctx) return DRI_AES_NIL;
    if (ap_id == DRI_APR_NOWAIT) {
        if (ctx->current_ap_id >= 1 && ctx->current_ap_id <= (int16_t)DRI_AES_MAX_APPS &&
            ctx->apps[ctx->current_ap_id - 1].active) {
            return ctx->current_ap_id;
        }
        for (i = 0u; i < DRI_AES_MAX_APPS; ++i) {
            if (ctx->apps[i].active) return (int16_t)(i + 1u);
        }
        return DRI_AES_NIL;
    }
    if (ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_NIL;
    return ap_id;
}

static void recompute_top_window(dri_aes_ctx_t *ctx) {
    uint32_t i;
    int16_t best_z = -32768;
    int found = 0;
    ctx->top_whandle = DRI_AES_NIL;
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].open) {
            if (!found || ctx->wins[i].z_order > best_z) {
                best_z = ctx->wins[i].z_order;
                ctx->top_whandle = (int16_t)(i + 1u);
                found = 1;
            }
        }
    }
}

static void apply_win_work_rect(dri_aes_win_t *w) {
    (void)dri_aes_wind_calc(DRI_WC_WORK, w->kind, &w->curr, &w->work);
    if (w->shaded) {
        w->work.g_h = 0;
    } else if (w->has_toolbar && w->toolbar_h > 0) {
        int16_t th = w->toolbar_h;
        if (th > w->work.g_h) th = w->work.g_h;
        w->work.g_y = (int16_t)(w->work.g_y + th);
        w->work.g_h = (int16_t)(w->work.g_h - th);
    }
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
    uint32_t i;
    if (!ctx || desk_w <= 0 || desk_h <= 0) {
        return DRI_AES_ERR_INVAL;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->desktop.g_x       = 0;
    ctx->desktop.g_y       = 0;
    ctx->desktop.g_w       = desk_w;
    ctx->desktop.g_h       = desk_h;
    ctx->char_w            = (char_w > 0) ? char_w : 8;
    ctx->char_h            = (char_h > 0) ? char_h : 16;
    ctx->box_w             = (int16_t)(ctx->char_w + 2);
    ctx->box_h             = (int16_t)(ctx->char_h + 2);
    ctx->top_whandle       = DRI_AES_NIL;
    ctx->next_z            = 1;
    ctx->min_z             = 1;
    ctx->newdesk_root      = DRI_AES_NIL;
    ctx->dcolor[0]         = 0u;
    ctx->dcolor[1]         = 1u;
    ctx->dcolor[2]         = 0u;
    ctx->dcolor[3]         = 4u;
    ctx->orect_whandle     = DRI_AES_NIL;
    ctx->update_owner      = DRI_AES_NIL;
    ctx->mctrl_owner       = DRI_AES_NIL;
    ctx->mouse_form        = DRI_MOUSE_ARROW;
    ctx->mouse_prev_form   = DRI_MOUSE_ARROW;
    ctx->mouse_saved_form  = DRI_MOUSE_ARROW;
    ctx->mouse_owner_ap_id = DRI_AES_NIL;
    ctx->dclick_rate       = 2u;
    ctx->current_ap_id     = DRI_AES_NIL;

    /* AES 4.0 MN_SET default hysteresis (200 ms display / 10000 ms drag) */
    ctx->mn_set.display_ms = 200;
    ctx->mn_set.drag_ms    = 10000;
    ctx->mn_set.delay_ms   = 250;
    ctx->mn_set.speed_ms   = 0;
    ctx->mn_set.height     = 16;

    /* Initialize XBRA vector heads */
    for (i = 0u; i < DRI_AES_MAX_XBRA_VECS; ++i) {
        ctx->xbra_heads[i] = DRI_AES_NIL;
    }

    /* Initialize System Cookie Jar (_p_cookies) sentinel + default AES 4.0/MagiC cookies */
    ctx->cookies[0].tag   = 0u;
    ctx->cookies[0].value = DRI_AES_MAX_COOKIES;
    (void)dri_cookie_set(ctx, DRI_COOKIE_TAG('_', 'C', 'P', 'U'), 0x0000003Cu);
    (void)dri_cookie_set(ctx, DRI_COOKIE_TAG('M', 'a', 'g', 'X'), 0x00000600u);
    (void)dri_cookie_set(ctx, DRI_COOKIE_TAG('N', 'U', 'C', 'L'), 0x00040000u);
    (void)dri_cookie_set(ctx, DRI_COOKIE_TAG('W', 'D', 'B', 'G'), 0x00000001u);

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
            if (ctx->current_ap_id == DRI_AES_NIL) {
                ctx->current_ap_id = *out_ap_id;
            }
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_FULL;
}

int32_t dri_aes_appl_exit(dri_aes_ctx_t *ctx, int16_t ap_id) {
    uint32_t i;
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    if (!ctx->apps[ap_id - 1].active) return DRI_AES_ERR_NOTFOUND;
    (void)dri_aes_abort_app(ctx, ap_id);
    for (i = 0u; i < DRI_AES_MAX_ACC_SLOTS; ++i) {
        if (ctx->acc_slots[i].active && ctx->acc_slots[i].ap_id == ap_id) {
            ctx->acc_slots[i].active = 0u;
        }
    }
    ctx->apps[ap_id - 1].active = 0u;
    if (ctx->current_ap_id == ap_id) {
        ctx->current_ap_id = DRI_AES_NIL;
        for (i = 0u; i < DRI_AES_MAX_APPS; ++i) {
            if (ctx->apps[i].active) {
                ctx->current_ap_id = (int16_t)(i + 1u);
                break;
            }
        }
    }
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
    if (ctx->mouse_owner_ap_id == ap_id) {
        ctx->mouse_owner_ap_id = DRI_AES_NIL;
    }
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].owner_ap_id == ap_id) {
            ctx->wins[i].open = 0u;
            ctx->wins[i].allocated = 0u;
        }
    }
    recompute_top_window(ctx);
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
    int16_t resolved;
    uint16_t i;
    if (!ctx || !buf || len == 0u) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    if (ap_id != DRI_APR_NOWAIT && (ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS)) {
        return DRI_AES_ERR_INVAL;
    }
    resolved = resolve_ap_id(ctx, ap_id);
    if (resolved == DRI_AES_NIL) return DRI_AES_ERR_NOTFOUND;
    app = &ctx->apps[resolved - 1];
    if (!app->active) return DRI_AES_ERR_NOTFOUND;
    if (app->count < len) return DRI_AES_ERR_NOTFOUND;
    for (i = 0u; i < len; ++i) {
        dst[i] = app->pipe[app->head];
        app->head = (uint16_t)((app->head + 1u) % DRI_AES_PIPE_BYTES);
        app->count--;
    }
    return DRI_AES_OK;
}

int32_t dri_aes_set_current_app(dri_aes_ctx_t *ctx, int16_t ap_id) {
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    if (!ctx->apps[ap_id - 1].active) return DRI_AES_ERR_NOTFOUND;
    ctx->current_ap_id = ap_id;
    return DRI_AES_OK;
}

int32_t dri_aes_appl_peek(const dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t len, void *buf) {
    const dri_aes_app_t *app;
    uint8_t *dst = (uint8_t *)buf;
    int16_t resolved;
    uint16_t i, pos;
    if (!ctx || !buf || len == 0u) return DRI_AES_ERR_INVAL;
    if (ap_id != DRI_APR_NOWAIT && (ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS)) {
        return DRI_AES_ERR_INVAL;
    }
    resolved = resolve_ap_id(ctx, ap_id);
    if (resolved == DRI_AES_NIL) return DRI_AES_ERR_NOTFOUND;
    app = &ctx->apps[resolved - 1];
    if (!app->active || app->count < len) return DRI_AES_ERR_NOTFOUND;
    pos = app->head;
    for (i = 0u; i < len; ++i) {
        dst[i] = app->pipe[pos];
        pos = (uint16_t)((pos + 1u) % DRI_AES_PIPE_BYTES);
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

/* =========================================================================
 * Tim Oren O(1)-Stack Iterative map_tree (rsrctree.5, prune-on-zero)
 * ========================================================================= */

int32_t dri_aes_map_tree_const(const dri_aes_ctx_t *ctx, int16_t start_obj, int16_t stop_obj,
                               int16_t max_depth, dri_aes_map_const_fn fn, void *userdata) {
    int16_t this_obj, last_obj, look;
    int16_t par, cur_depth = 0;
    int16_t px = 0, py = 0;
    uint32_t guard = 0u;
    const uint32_t max_steps = (uint32_t)DRI_AES_MAX_OBJS * 4u;

    if (!ctx || !fn || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    par = (int16_t)dri_aes_objc_parent(ctx, start_obj);
    if (par != DRI_AES_NIL) {
        (void)dri_aes_objc_offset(ctx, par, &px, &py);
    }
    last_obj = (stop_obj == DRI_AES_NIL) ? ctx->objs[start_obj].ob_next : stop_obj;
    this_obj = start_obj;
    look = DRI_AES_NIL;

    while (this_obj != last_obj && this_obj != DRI_AES_NIL && guard++ < max_steps) {
        const dri_gem_obj_t *o;
        if (this_obj < 0 || (uint16_t)this_obj >= ctx->obj_count) {
            break;
        }
        o = &ctx->objs[this_obj];
        if (look != DRI_AES_NIL && look == o->ob_tail) {
            /* Returning upward from tail child via ob_next parent backlink */
            px = (int16_t)(px - o->ob_x);
            py = (int16_t)(py - o->ob_y);
            if (cur_depth > 0) cur_depth--;
            look = this_obj;
            this_obj = o->ob_next;
        } else {
            int16_t ax = (int16_t)(px + o->ob_x);
            int16_t ay = (int16_t)(py + o->ob_y);
            int32_t descend = fn(ctx, this_obj, ax, ay, cur_depth, userdata);
            if (descend != 0 && cur_depth < max_depth && o->ob_head != DRI_AES_NIL) {
                px = ax;
                py = ay;
                cur_depth++;
                look = this_obj;
                this_obj = o->ob_head;
            } else {
                look = this_obj;
                this_obj = o->ob_next;
            }
        }
    }
    return DRI_AES_OK;
}

int32_t dri_aes_map_tree(dri_aes_ctx_t *ctx, int16_t start_obj, int16_t stop_obj,
                         int16_t max_depth, dri_aes_map_fn fn, void *userdata) {
    int16_t this_obj, last_obj, look;
    int16_t par, cur_depth = 0;
    int16_t px = 0, py = 0;
    uint32_t guard = 0u;
    const uint32_t max_steps = (uint32_t)DRI_AES_MAX_OBJS * 4u;

    if (!ctx || !fn || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    par = (int16_t)dri_aes_objc_parent(ctx, start_obj);
    if (par != DRI_AES_NIL) {
        (void)dri_aes_objc_offset(ctx, par, &px, &py);
    }
    last_obj = (stop_obj == DRI_AES_NIL) ? ctx->objs[start_obj].ob_next : stop_obj;
    this_obj = start_obj;
    look = DRI_AES_NIL;

    while (this_obj != last_obj && this_obj != DRI_AES_NIL && guard++ < max_steps) {
        const dri_gem_obj_t *o;
        if (this_obj < 0 || (uint16_t)this_obj >= ctx->obj_count) {
            break;
        }
        o = &ctx->objs[this_obj];
        if (look != DRI_AES_NIL && look == o->ob_tail) {
            px = (int16_t)(px - o->ob_x);
            py = (int16_t)(py - o->ob_y);
            if (cur_depth > 0) cur_depth--;
            look = this_obj;
            this_obj = o->ob_next;
        } else {
            int16_t ax = (int16_t)(px + o->ob_x);
            int16_t ay = (int16_t)(py + o->ob_y);
            int32_t descend = fn(ctx, this_obj, ax, ay, cur_depth, userdata);
            if (descend != 0 && cur_depth < max_depth && o->ob_head != DRI_AES_NIL) {
                px = ax;
                py = ay;
                cur_depth++;
                look = this_obj;
                this_obj = o->ob_head;
            } else {
                look = this_obj;
                this_obj = o->ob_next;
            }
        }
    }
    return DRI_AES_OK;
}

typedef struct {
    int16_t mx;
    int16_t my;
    int16_t best;
} find_map_state_t;

static int32_t find_map_cb(const dri_aes_ctx_t *ctx, int16_t obj, int16_t abs_x, int16_t abs_y,
                           int16_t depth, void *userdata) {
    find_map_state_t *st = (find_map_state_t *)userdata;
    const dri_gem_obj_t *o = &ctx->objs[obj];
    dri_grect_t r;
    (void)depth;
    if (o->ob_flags & DRI_OF_HIDETREE) return 0; /* prune hidden subtree */
    r.g_x = abs_x;
    r.g_y = abs_y;
    r.g_w = o->ob_width;
    r.g_h = o->ob_height;
    if (!point_in_rect(st->mx, st->my, &r)) return 0; /* prune non-containing subtree */
    st->best = obj;
    return 1;
}

int32_t dri_aes_objc_find(const dri_aes_ctx_t *ctx, int16_t start_obj, int16_t depth, int16_t mx, int16_t my) {
    find_map_state_t st;
    if (!ctx || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_NIL;
    }
    st.mx   = mx;
    st.my   = my;
    st.best = DRI_AES_NIL;
    (void)dri_aes_map_tree_const(ctx, start_obj, DRI_AES_NIL, depth, find_map_cb, &st);
    return (int32_t)st.best;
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

typedef struct {
    dri_vdi_ctx_t     *vdi;
    int32_t            vwk;
    const dri_grect_t *clip;
} draw_map_state_t;

static int32_t draw_map_cb(dri_aes_ctx_t *ctx, int16_t obj, int16_t abs_x, int16_t abs_y,
                           int16_t depth, void *userdata) {
    draw_map_state_t *st = (draw_map_state_t *)userdata;
    const dri_gem_obj_t *o = &ctx->objs[obj];
    dri_grect_t r, vis;
    uint16_t base_type;
    uint32_t eff_spec = o->ob_spec;
    (void)depth;
    if (o->ob_flags & DRI_OF_HIDETREE) return 0; /* prune hidden subtree */

    r.g_x = abs_x;
    r.g_y = abs_y;
    r.g_w = o->ob_width;
    r.g_h = o->ob_height;
    vis = r;
    if (st->clip && !dri_rc_intersect(st->clip, &vis)) {
        return 0; /* prune clipped-out subtree */
    }
    if (o->ob_flags & DRI_OF_INDIRECT) {
        (void)dri_aes_resolve_indirect(ctx, obj, &eff_spec, NULL);
    }

    base_type = (uint16_t)(o->ob_type & 0x00FFu);
    if (base_type == DRI_G_USERDEF) {
        uint8_t slot = (uint8_t)(eff_spec & 0x0Fu);
        if (ctx->userblks[slot].ub_code != NULL) {
            dri_aes_parmblk_t pb;
            pb.pb_tree      = ctx->objs;
            pb.pb_obj       = obj;
            pb.pb_prevstate = o->ob_state;
            pb.pb_currstate = o->ob_state;
            pb.pb_rect      = r;
            pb.pb_clip      = st->clip ? *st->clip : r;
            pb.pb_parm      = ctx->userblks[slot].ub_parm;
            /* Enforce Balma & Fitler Ch 5 p. 331: dr_code is VDI-only, zero AES reentry */
            ctx->in_userdef = 1u;
            (void)ctx->userblks[slot].ub_code(&pb, st->vdi, st->vwk);
            ctx->in_userdef = 0u;
        }
    } else if (base_type == DRI_G_CICON && st->vdi != NULL && st->vwk > 0) {
        uint8_t slot = (uint8_t)(eff_spec & 0x07u);
        (void)dri_aes_draw_cicon(ctx, st->vdi, st->vwk, slot, &r, NULL);
    } else if (st->vdi != NULL && st->vwk > 0) {
        uint32_t col = (o->ob_state & DRI_OS_SELECTED) ? st->vdi->palette[4] : st->vdi->palette[0];
        if (st->vdi->screen.fd_nplanes != 32u) {
            col = (o->ob_state & DRI_OS_SELECTED) ? 4u : 0u;
        }
        if (base_type == DRI_G_BOX || base_type == DRI_G_BUTTON || base_type == DRI_G_BOXTEXT) {
            (void)dri_vdi_vsf_color(st->vdi, st->vwk, col);
            (void)dri_vdi_v_bar(st->vdi, st->vwk, &vis);
        }
    }
    return 1;
}

int32_t dri_aes_objc_draw(dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                          int16_t start_obj, int16_t depth, const dri_grect_t *clip) {
    draw_map_state_t st;
    if (!ctx || start_obj < 0 || (uint16_t)start_obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    if (vdi && vwk > 0 && clip) {
        (void)dri_vdi_vs_clip(vdi, vwk, 1, clip);
    }
    st.vdi  = vdi;
    st.vwk  = vwk;
    st.clip = clip;
    return dri_aes_map_tree(ctx, start_obj, DRI_AES_NIL, depth, draw_map_cb, &st);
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

    /* AES 4.0 / MagiC Non-Blocking Try-Lock (BEG_UPDATE|0x100=257, BEG_MCTRL|0x100=259) */
    if (code == DRI_BEG_UPDATE_TRY) {
        if (ctx->update_depth > 0u && ctx->update_owner != ap_id) return 0;
        ctx->update_owner = ap_id;
        ctx->update_depth++;
        return 1;
    }
    if (code == DRI_BEG_MCTRL_TRY) {
        if (ctx->mctrl_depth > 0u && ctx->mctrl_owner != ap_id) return 0;
        ctx->mctrl_owner = ap_id;
        ctx->mctrl_depth++;
        return 1;
    }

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
            w->allocated    = 1u;
            w->open         = 0u;
            w->owner_ap_id  = ap_id;
            w->kind         = kind;
            w->toolbar_root = DRI_AES_NIL;
            w->full         = *full_r;
            w->hslsiz       = 1000u;
            w->vslsiz       = 1000u;
            memcpy(w->w_color, ctx->dcolor, sizeof(w->w_color));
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
    apply_win_work_rect(w);
    w->open = 1u;
    w->z_order = ctx->next_z++;
    ctx->top_whandle = wh;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_close(dri_aes_ctx_t *ctx, int16_t wh) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated) return DRI_AES_ERR_NOTFOUND;
    ctx->wins[wh - 1].open = 0u;
    recompute_top_window(ctx);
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
    apply_win_work_rect(w);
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
    apply_win_work_rect(w);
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
        if ((w->kind & DRI_WK_SMALLER) && mx >= (int16_t)(x1 - 40) && mx < (int16_t)(x1 - 20)) return DRI_WHIT_SMALLER;
        return DRI_WHIT_TITLE;
    }
    /* Info line strip */
    if ((w->kind & DRI_WK_INFO) && my >= (int16_t)(ry + title_h) && my < (int16_t)(ry + title_h + info_h)) {
        return DRI_WHIT_INFO;
    }
    /* Toolbar strip below title/info bar */
    if (w->has_toolbar && w->toolbar_h > 0 && !w->shaded &&
        my >= (int16_t)(ry + title_h + info_h) &&
        my < (int16_t)(ry + title_h + info_h + w->toolbar_h) &&
        mx >= (int16_t)(rx + 2) && mx < (int16_t)(x1 - right_w)) {
        return DRI_WHIT_TOOLBAR;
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
        uint16_t eff_clicks = (uint16_t)(req->bclicks & 0x00FFu);
        int matched;
        if (req->bclicks & DRI_EVNT_BCLICK_NEGATE) {
            /* AES 4.0 / Tim Oren 0x0100 negated multi-button OR matching */
            matched = ((ctx->mouse_btn & req->bmask) != (req->bstate & req->bmask));
        } else {
            matched = ((ctx->mouse_btn & req->bmask) == (req->bstate & req->bmask));
        }
        if (matched) {
            out->breturn = (eff_clicks > 0u) ? 1u : 0u;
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

/* =========================================================================
 * OF_INDIRECT, Extended OB_TYPE, TEDINFO te_ptmplt, objc_edit, & G_CICON
 * ========================================================================= */

uint8_t dri_aes_objc_extype(const dri_aes_ctx_t *ctx, int16_t obj) {
    if (!ctx || obj < 0 || (uint16_t)obj >= ctx->obj_count) return 0u;
    return (uint8_t)((ctx->objs[obj].ob_type >> 8) & 0x00FFu);
}

uint8_t dri_aes_objc_basetype(const dri_aes_ctx_t *ctx, int16_t obj) {
    if (!ctx || obj < 0 || (uint16_t)obj >= ctx->obj_count) return 0u;
    return (uint8_t)(ctx->objs[obj].ob_type & 0x00FFu);
}

int32_t dri_aes_set_indirect_spec(dri_aes_ctx_t *ctx, uint16_t slot, uint32_t actual_spec, uintptr_t aux_data) {
    if (!ctx || slot >= DRI_AES_MAX_INDIRECT) return DRI_AES_ERR_INVAL;
    ctx->indirect_specs[slot] = actual_spec;
    ctx->indirect_aux[slot]   = aux_data;
    return DRI_AES_OK;
}

int32_t dri_aes_resolve_indirect(const dri_aes_ctx_t *ctx, int16_t obj, uint32_t *out_spec, uintptr_t *out_aux) {
    const dri_gem_obj_t *o;
    if (!ctx || !out_spec || obj < 0 || (uint16_t)obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    o = &ctx->objs[obj];
    if (o->ob_flags & DRI_OF_INDIRECT) {
        if (o->ob_spec >= DRI_AES_MAX_INDIRECT) return DRI_AES_ERR_INVAL;
        *out_spec = ctx->indirect_specs[o->ob_spec];
        if (out_aux) *out_aux = ctx->indirect_aux[o->ob_spec];
    } else {
        *out_spec = o->ob_spec;
        if (out_aux) *out_aux = 0u;
    }
    return DRI_AES_OK;
}

int32_t dri_aes_ted_register(dri_aes_ctx_t *ctx, uint16_t slot, const char *ptext,
                             const char *ptmplt, const char *pvalid) {
    dri_tedinfo_t *t;
    if (!ctx || slot >= DRI_AES_MAX_TEDS || !ptmplt || !pvalid) return DRI_AES_ERR_INVAL;
    t = &ctx->teds[slot];
    memset(t, 0, sizeof(*t));
    t->active = 1u;
    copy_cstr_bounded(t->te_ptext, sizeof(t->te_ptext), ptext ? ptext : "");
    copy_cstr_bounded(t->te_ptmplt, sizeof(t->te_ptmplt), ptmplt);
    copy_cstr_bounded(t->te_pvalid, sizeof(t->te_pvalid), pvalid);
    t->te_font = 3;
    t->te_thickness = 1;
    return DRI_AES_OK;
}

int32_t dri_aes_ted_format_template(const dri_tedinfo_t *ted, char *out_buf, size_t out_cap) {
    size_t tmpl_i = 0u, txt_i = 0u, out_i = 0u;
    int blank_sentinel;
    if (!ted || !out_buf || out_cap == 0u) return DRI_AES_ERR_INVAL;
    /* Authentic GEM '@' sentinel in te_ptext[0] means logical empty field */
    blank_sentinel = (ted->te_ptext[0] == '@');
    while (ted->te_ptmplt[tmpl_i] != '\0' && out_i + 1u < out_cap) {
        char tc = ted->te_ptmplt[tmpl_i++];
        if (tc == '_') {
            if (!blank_sentinel && ted->te_ptext[txt_i] != '\0') {
                out_buf[out_i++] = ted->te_ptext[txt_i++];
            } else {
                out_buf[out_i++] = '_';
            }
        } else {
            out_buf[out_i++] = tc;
        }
    }
    out_buf[out_i] = '\0';
    return (int32_t)out_i;
}

static size_t ted_count_slots(const dri_tedinfo_t *ted) {
    size_t i = 0u, slots = 0u;
    while (i < sizeof(ted->te_ptmplt) && ted->te_ptmplt[i] != '\0') {
        if (ted->te_ptmplt[i] == '_') slots++;
        i++;
    }
    if (slots >= sizeof(ted->te_ptext)) slots = sizeof(ted->te_ptext) - 1u;
    return slots;
}

int32_t dri_aes_objc_edit(dri_aes_ctx_t *ctx, int16_t obj, uint16_t kc, int16_t *io_idx, int32_t kind) {
    const dri_gem_obj_t *o;
    uint32_t spec = 0u;
    dri_tedinfo_t *t;
    size_t cur_len, max_slots, vlen, idx;
    if (!ctx || !io_idx || obj < 0 || (uint16_t)obj >= ctx->obj_count) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    o = &ctx->objs[obj];
    if (!(o->ob_flags & DRI_OF_EDITABLE)) return DRI_AES_ERR_INVAL;
    if (dri_aes_resolve_indirect(ctx, obj, &spec, NULL) != DRI_AES_OK) return DRI_AES_ERR_INVAL;
    if (spec >= DRI_AES_MAX_TEDS || !ctx->teds[spec].active) return DRI_AES_ERR_NOTFOUND;
    t = &ctx->teds[spec];

    /* Normalize '@' blank sentinel before editing */
    if (t->te_ptext[0] == '@') {
        cur_len = 0u;
    } else {
        cur_len = cstr_len_bounded(t->te_ptext, sizeof(t->te_ptext) - 1u);
    }
    max_slots = ted_count_slots(t);
    if (max_slots == 0u) max_slots = sizeof(t->te_ptext) - 1u;

    if (kind == DRI_ED_START || kind == DRI_ED_END) {
        return DRI_AES_OK;
    }
    if (kind == DRI_ED_INIT) {
        *io_idx = (int16_t)cur_len;
        return DRI_AES_OK;
    }
    if (kind != DRI_ED_CHAR) {
        return DRI_AES_ERR_INVAL;
    }

    if (*io_idx < 0) *io_idx = 0;
    if ((size_t)(*io_idx) > cur_len) *io_idx = (int16_t)cur_len;
    idx = (size_t)(*io_idx);

    {
        uint8_t scan = (uint8_t)((kc >> 8) & 0xFFu);
        char ch      = (char)(kc & 0xFFu);

        if (ch == 0x1B || scan == 0x01u) {
            /* ESC clears editable buffer */
            t->te_ptext[0] = '\0';
            *io_idx = 0;
            return DRI_AES_OK;
        }
        if (ch == 0x08 || scan == 0x0Eu) {
            /* Backspace */
            if (idx > 0u && cur_len > 0u) {
                size_t k;
                for (k = idx - 1u; k < cur_len; ++k) {
                    t->te_ptext[k] = t->te_ptext[k + 1u];
                }
                t->te_ptext[cur_len - 1u] = '\0';
                *io_idx = (int16_t)(idx - 1u);
            }
            return DRI_AES_OK;
        }
        if (ch == 0x7F || scan == 0x53u) {
            /* Delete */
            if (idx < cur_len) {
                size_t k;
                for (k = idx; k < cur_len; ++k) {
                    t->te_ptext[k] = t->te_ptext[k + 1u];
                }
                t->te_ptext[cur_len - 1u] = '\0';
            }
            return DRI_AES_OK;
        }
        if (scan == 0x4Bu && ch == 0) {
            if (idx > 0u) *io_idx = (int16_t)(idx - 1u);
            return DRI_AES_OK;
        }
        if (scan == 0x4Du && ch == 0) {
            if (idx < cur_len) *io_idx = (int16_t)(idx + 1u);
            return DRI_AES_OK;
        }
        if (ch >= 32 && ch <= 126) {
            char mask_ch = 'X';
            vlen = cstr_len_bounded(t->te_pvalid, sizeof(t->te_pvalid) - 1u);
            if (vlen > 0u) {
                mask_ch = (idx < vlen) ? t->te_pvalid[idx] : t->te_pvalid[vlen - 1u];
            }
            if (!dri_aes_ted_validate_char(mask_ch, ch)) {
                return DRI_AES_ERR_INVAL;
            }
            if (cur_len >= max_slots) {
                return DRI_AES_ERR_FULL;
            }
            if (t->te_ptext[0] == '@') {
                t->te_ptext[0] = '\0';
                cur_len = 0u;
                idx = 0u;
            }
            {
                size_t k;
                for (k = cur_len + 1u; k > idx; --k) {
                    t->te_ptext[k] = t->te_ptext[k - 1u];
                }
                t->te_ptext[idx] = ch;
                t->te_ptext[cur_len + 1u] = '\0';
                *io_idx = (int16_t)(idx + 1u);
            }
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_INVAL;
}

int32_t dri_aes_register_cicon(dri_aes_ctx_t *ctx, uint8_t slot, const dri_cicon_t *cicon) {
    if (!ctx || !cicon || slot >= DRI_AES_MAX_CICONS || cicon->w == 0u || cicon->h == 0u || !cicon->mono_data) {
        return DRI_AES_ERR_INVAL;
    }
    ctx->cicons[slot] = *cicon;
    ctx->cicons[slot].active = 1u;
    return DRI_AES_OK;
}

int32_t dri_aes_draw_cicon(const dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                           uint8_t slot, const dri_grect_t *rect, uint8_t *out_used_planes) {
    const dri_cicon_t *ci;
    if (!ctx || !vdi || vwk < 1 || !rect || slot >= DRI_AES_MAX_CICONS) return DRI_AES_ERR_INVAL;
    ci = &ctx->cicons[slot];
    if (!ci->active) return DRI_AES_ERR_NOTFOUND;

    if (vdi->screen.fd_nplanes == 32u && ci->num_planes >= 32u && ci->argb32_data != NULL) {
        dri_mfdb_t src;
        dri_grect_t sr;
        src.fd_addr    = (void *)(uintptr_t)ci->argb32_data;
        src.fd_w       = ci->w;
        src.fd_h       = ci->h;
        src.fd_wdwidth = (uint16_t)((ci->w + 15u) >> 4);
        src.fd_stand   = 0u;
        src.fd_nplanes = 32u;
        src.fd_r1 = src.fd_r2 = src.fd_r3 = 0u;
        sr.g_x = 0; sr.g_y = 0; sr.g_w = (int16_t)ci->w; sr.g_h = (int16_t)ci->h;
        if (out_used_planes) *out_used_planes = 32u;
        return dri_vdi_vro_cpyfm(vdi, vwk, DRI_S_ONLY, &sr, &src, rect, NULL);
    }
    /* Mandatory SM124 1-bit monochrome fallback */
    {
        dri_mfdb_t m1;
        dri_grect_t sr;
        m1.fd_addr    = (void *)(uintptr_t)ci->mono_data;
        m1.fd_w       = ci->w;
        m1.fd_h       = ci->h;
        m1.fd_wdwidth = (uint16_t)((ci->w + 15u) >> 4);
        m1.fd_stand   = 1u;
        m1.fd_nplanes = 1u;
        m1.fd_r1 = m1.fd_r2 = m1.fd_r3 = 0u;
        sr.g_x = 0; sr.g_y = 0; sr.g_w = (int16_t)ci->w; sr.g_h = (int16_t)ci->h;
        if (out_used_planes) *out_used_planes = 1u;
        return dri_vdi_vrt_cpyfm(vdi, vwk, DRI_MD_TRANS, &sr, &m1, rect, NULL, ci->fg_color, ci->bg_color);
    }
}

/* =========================================================================
 * AES 4.0 / MagiC graf_mouse Ownership & Window/Chrome Extensions
 * ========================================================================= */

int32_t dri_aes_graf_mouse(dri_aes_ctx_t *ctx, int16_t ap_id, int32_t mode, dri_vdi_ctx_t *vdi) {
    int32_t forced = (mode & DRI_M_FORCE) != 0;
    int32_t base   = mode & ~DRI_M_FORCE;
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    if (ctx->mouse_owner_ap_id != DRI_AES_NIL && ctx->mouse_owner_ap_id != ap_id && !forced) {
        return DRI_AES_ERR_LOCKED;
    }
    ctx->mouse_owner_ap_id = ap_id;

    if (base == DRI_M_OFF) {
        ctx->mouse_hide_depth++;
        if (vdi) (void)dri_vdi_graf_mouse(vdi, DRI_MOUSE_M_OFF, ctx->mouse_x, ctx->mouse_y);
        return DRI_AES_OK;
    }
    if (base == DRI_M_ON) {
        if (ctx->mouse_hide_depth > 0u) ctx->mouse_hide_depth--;
        if (vdi) (void)dri_vdi_graf_mouse(vdi, DRI_MOUSE_M_ON, ctx->mouse_x, ctx->mouse_y);
        return DRI_AES_OK;
    }
    if (base == DRI_M_SAVE) {
        ctx->mouse_saved_form  = ctx->mouse_form;
        ctx->mouse_saved_valid = 1u;
        return DRI_AES_OK;
    }
    if (base == DRI_M_RESTORE) {
        if (!ctx->mouse_saved_valid) return DRI_AES_ERR_NOTFOUND;
        ctx->mouse_prev_form = ctx->mouse_form;
        ctx->mouse_form      = ctx->mouse_saved_form;
        if (vdi) (void)dri_vdi_graf_mouse(vdi, ctx->mouse_form, ctx->mouse_x, ctx->mouse_y);
        return DRI_AES_OK;
    }
    if (base == DRI_M_LAST) {
        int16_t tmp          = ctx->mouse_form;
        ctx->mouse_form      = ctx->mouse_prev_form;
        ctx->mouse_prev_form = tmp;
        if (vdi) (void)dri_vdi_graf_mouse(vdi, ctx->mouse_form, ctx->mouse_x, ctx->mouse_y);
        return DRI_AES_OK;
    }
    if (base >= 0 && base <= 7) {
        ctx->mouse_prev_form = ctx->mouse_form;
        ctx->mouse_form      = (int16_t)base;
        if (vdi) (void)dri_vdi_graf_mouse(vdi, base, ctx->mouse_x, ctx->mouse_y);
        return DRI_AES_OK;
    }
    return DRI_AES_ERR_INVAL;
}

int32_t dri_aes_wind_set_newdesk(dri_aes_ctx_t *ctx, int16_t root_obj) {
    if (!ctx) return DRI_AES_ERR_INVAL;
    if (root_obj != DRI_AES_NIL && (root_obj < 0 || (uint16_t)root_obj >= ctx->obj_count)) {
        return DRI_AES_ERR_INVAL;
    }
    ctx->newdesk_root = root_obj;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_newdesk(const dri_aes_ctx_t *ctx, int16_t *out_root) {
    if (!ctx || !out_root) return DRI_AES_ERR_INVAL;
    *out_root = ctx->newdesk_root;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_screen_buf(dri_aes_ctx_t *ctx, uintptr_t addr, uint32_t len) {
    if (!ctx) return DRI_AES_ERR_INVAL;
    ctx->screen_buf_addr = addr;
    ctx->screen_buf_len  = len;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_screen_buf(const dri_aes_ctx_t *ctx, uintptr_t *out_addr, uint32_t *out_len) {
    if (!ctx || !out_addr || !out_len) return DRI_AES_ERR_INVAL;
    *out_addr = ctx->screen_buf_addr;
    *out_len  = ctx->screen_buf_len;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_color(dri_aes_ctx_t *ctx, int16_t wh, uint8_t elem, uint16_t color_val) {
    if (!ctx || elem >= 4u) return DRI_AES_ERR_INVAL;
    if (wh == 0) {
        /* WF_DCOLOR: global default element color */
        ctx->dcolor[elem] = color_val;
        return DRI_AES_OK;
    }
    if (wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS || !ctx->wins[wh - 1].allocated) {
        return DRI_AES_ERR_NOTFOUND;
    }
    ctx->wins[wh - 1].w_color[elem] = color_val;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_color(const dri_aes_ctx_t *ctx, int16_t wh, uint8_t elem, uint16_t *out_val) {
    if (!ctx || !out_val || elem >= 4u) return DRI_AES_ERR_INVAL;
    if (wh == 0) {
        *out_val = ctx->dcolor[elem];
        return DRI_AES_OK;
    }
    if (wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS || !ctx->wins[wh - 1].allocated) {
        return DRI_AES_ERR_NOTFOUND;
    }
    *out_val = ctx->wins[wh - 1].w_color[elem];
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_owner(const dri_aes_ctx_t *ctx, int16_t wh,
                               int16_t *out_owner, int16_t *out_open,
                               int16_t *out_above, int16_t *out_below) {
    const dri_aes_win_t *w;
    int16_t z_list[DRI_AES_MAX_WINS];
    uint16_t z_cnt = 0u, i;
    int16_t above = DRI_AES_NIL, below = DRI_AES_NIL;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    if (dri_aes_wind_z_order(ctx, z_list, DRI_AES_MAX_WINS, &z_cnt) == DRI_AES_OK) {
        for (i = 0u; i < z_cnt; ++i) {
            if (z_list[i] == wh) {
                if (i > 0u) below = z_list[i - 1u];
                if (i + 1u < z_cnt) above = z_list[i + 1u];
                break;
            }
        }
    }
    if (out_owner) *out_owner = w->owner_ap_id;
    if (out_open)  *out_open  = (int16_t)w->open;
    if (out_above) *out_above = above;
    if (out_below) *out_below = below;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_set_bevent(dri_aes_ctx_t *ctx, int16_t wh, uint8_t bevent_flags) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated) return DRI_AES_ERR_NOTFOUND;
    ctx->wins[wh - 1].bevent_flags = bevent_flags;
    return DRI_AES_OK;
}

int32_t dri_aes_wind_get_bevent(const dri_aes_ctx_t *ctx, int16_t wh) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS || !ctx->wins[wh - 1].allocated) {
        return DRI_AES_ERR_NOTFOUND;
    }
    return (int32_t)ctx->wins[wh - 1].bevent_flags;
}

int32_t dri_aes_wind_top_notify(dri_aes_ctx_t *ctx, int16_t wh) {
    int16_t prev_top;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated || !ctx->wins[wh - 1].open) return DRI_AES_ERR_NOTFOUND;
    prev_top = ctx->top_whandle;
    ctx->wins[wh - 1].z_order = ctx->next_z++;
    ctx->top_whandle = wh;
    if (prev_top != DRI_AES_NIL && prev_top != wh && ctx->wins[prev_top - 1].open) {
        (void)dri_aes_wind_post_msg(ctx, prev_top, DRI_WM_UNTOPPED, 0, 0, 0, 0);
    }
    if (prev_top != wh) {
        (void)dri_aes_wind_post_msg(ctx, wh, DRI_WM_ONTOP, 0, 0, 0, 0);
    }
    return DRI_AES_OK;
}

int32_t dri_aes_wind_click(dri_aes_ctx_t *ctx, int16_t mx, int16_t my, int16_t *out_wh, int16_t *out_topped) {
    int16_t wh;
    if (!ctx || !out_wh || !out_topped) return DRI_AES_ERR_INVAL;
    wh = (int16_t)dri_aes_wind_find(ctx, mx, my);
    *out_wh = wh;
    *out_topped = 0;
    if (wh <= 0) return DRI_AES_OK;
    if (wh != ctx->top_whandle) {
        /* WF_BEVENT bit 0: click-through to background window without topping */
        if (ctx->wins[wh - 1].bevent_flags & 0x01u) {
            *out_topped = 0;
        } else {
            (void)dri_aes_wind_top_notify(ctx, wh);
            *out_topped = 1;
        }
    }
    return DRI_AES_OK;
}

int32_t dri_aes_wind_bottom(dri_aes_ctx_t *ctx, int16_t wh) {
    int16_t prev_top;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated || !ctx->wins[wh - 1].open) return DRI_AES_ERR_NOTFOUND;
    prev_top = ctx->top_whandle;
    ctx->min_z--;
    ctx->wins[wh - 1].z_order = ctx->min_z;
    recompute_top_window(ctx);
    (void)dri_aes_wind_post_msg(ctx, wh, DRI_WM_BOTTOMED, 0, 0, 0, 0);
    if (ctx->top_whandle != DRI_AES_NIL && ctx->top_whandle != prev_top) {
        (void)dri_aes_wind_post_msg(ctx, ctx->top_whandle, DRI_WM_ONTOP, 0, 0, 0, 0);
    }
    return DRI_AES_OK;
}

int32_t dri_aes_wind_iconify(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *icon_rect) {
    dri_aes_win_t *w;
    dri_grect_t ir;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open) return DRI_AES_ERR_NOTFOUND;
    if (!w->iconified) {
        w->uniconify_rect = w->curr;
    }
    if (icon_rect && icon_rect->g_w > 0 && icon_rect->g_h > 0) {
        ir = *icon_rect;
    } else {
        ir.g_x = ctx->desktop.g_x;
        ir.g_y = (int16_t)(ctx->desktop.g_y + ctx->desktop.g_h - 72);
        ir.g_w = 72;
        ir.g_h = 72;
    }
    w->curr      = ir;
    w->iconified = 1u;
    apply_win_work_rect(w);
    return dri_aes_wind_post_msg(ctx, wh, DRI_WM_ICONIFY, ir.g_x, ir.g_y, ir.g_w, ir.g_h);
}

int32_t dri_aes_wind_uniconify(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *restore_rect) {
    dri_aes_win_t *w;
    dri_grect_t rr;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open) return DRI_AES_ERR_NOTFOUND;
    rr = (restore_rect && restore_rect->g_w > 0 && restore_rect->g_h > 0)
         ? *restore_rect
         : w->uniconify_rect;
    w->curr      = clamp_win_rect(ctx, &rr);
    w->iconified = 0u;
    apply_win_work_rect(w);
    return dri_aes_wind_post_msg(ctx, wh, DRI_WM_UNICONIFY, w->curr.g_x, w->curr.g_y, w->curr.g_w, w->curr.g_h);
}

int32_t dri_aes_wind_alliconify(dri_aes_ctx_t *ctx, int16_t ap_id, const dri_grect_t *icon_rect) {
    uint32_t i;
    int16_t primary_wh = DRI_AES_NIL;
    dri_grect_t ir;
    if (!ctx || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) return DRI_AES_ERR_INVAL;
    if (icon_rect && icon_rect->g_w > 0 && icon_rect->g_h > 0) {
        ir = *icon_rect;
    } else {
        ir.g_x = ctx->desktop.g_x;
        ir.g_y = (int16_t)(ctx->desktop.g_y + ctx->desktop.g_h - 72);
        ir.g_w = 72;
        ir.g_h = 72;
    }
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        dri_aes_win_t *w = &ctx->wins[i];
        if (w->allocated && w->open && w->owner_ap_id == ap_id) {
            if (!w->iconified) w->uniconify_rect = w->curr;
            w->curr      = ir;
            w->iconified = 1u;
            apply_win_work_rect(w);
            if (primary_wh == DRI_AES_NIL) primary_wh = (int16_t)(i + 1u);
        }
    }
    if (primary_wh == DRI_AES_NIL) return DRI_AES_ERR_NOTFOUND;
    return dri_aes_wind_post_msg(ctx, primary_wh, DRI_WM_ALLICONIFY, ir.g_x, ir.g_y, ir.g_w, ir.g_h);
}

int32_t dri_aes_wind_set_toolbar(dri_aes_ctx_t *ctx, int16_t wh, int16_t root_obj, int16_t height) {
    dri_aes_win_t *w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated) return DRI_AES_ERR_NOTFOUND;
    if (root_obj == DRI_AES_NIL || height <= 0) {
        w->has_toolbar  = 0u;
        w->toolbar_root = DRI_AES_NIL;
        w->toolbar_h    = 0;
    } else {
        if (root_obj < 0 || (uint16_t)root_obj >= ctx->obj_count) return DRI_AES_ERR_INVAL;
        w->has_toolbar  = 1u;
        w->toolbar_root = root_obj;
        w->toolbar_h    = height;
    }
    apply_win_work_rect(w);
    return DRI_AES_OK;
}

int32_t dri_aes_wind_click_toolbar(dri_aes_ctx_t *ctx, int16_t wh, int16_t obj) {
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    if (!ctx->wins[wh - 1].allocated || !ctx->wins[wh - 1].has_toolbar) return DRI_AES_ERR_NOTFOUND;
    return dri_aes_wind_post_msg(ctx, wh, DRI_WM_TOOLBAR, obj, 1, (int16_t)ctx->kbd_state, 0);
}

int32_t dri_aes_wind_shade(dri_aes_ctx_t *ctx, int16_t wh, int32_t shade_on) {
    dri_aes_win_t *w;
    if (!ctx || wh < 1 || wh > (int16_t)DRI_AES_MAX_WINS) return DRI_AES_ERR_INVAL;
    w = &ctx->wins[wh - 1];
    if (!w->allocated || !w->open) return DRI_AES_ERR_NOTFOUND;
    if (shade_on) {
        if (!w->shaded) {
            w->unshade_rect = w->curr;
            w->curr.g_h     = (w->kind & DRI_WK_NAME) ? 18 : 4;
            w->shaded       = 1u;
            apply_win_work_rect(w);
        }
        return dri_aes_wind_post_msg(ctx, wh, DRI_WM_SHADED, w->curr.g_x, w->curr.g_y, w->curr.g_w, w->curr.g_h);
    }
    if (w->shaded) {
        w->curr   = w->unshade_rect;
        w->shaded = 0u;
        apply_win_work_rect(w);
    }
    return dri_aes_wind_post_msg(ctx, wh, DRI_WM_UNSHADED, w->curr.g_x, w->curr.g_y, w->curr.g_w, w->curr.g_h);
}

int32_t dri_aes_smart_redraw_rects(const dri_grect_t *old_work, const dri_grect_t *new_work,
                                   dri_grect_t out_strips[2], uint16_t *out_count) {
    uint16_t n = 0u;
    if (!old_work || !new_work || !out_strips || !out_count) return DRI_AES_ERR_INVAL;
    if (new_work->g_w <= 0 || new_work->g_h <= 0) {
        *out_count = 0u;
        return DRI_AES_OK;
    }
    /* MagiC Smart Redraw: origin unchanged -> emit <= 2 disjoint L-shaped delta strips */
    if (new_work->g_x == old_work->g_x && new_work->g_y == old_work->g_y) {
        int16_t shared_h = (new_work->g_h < old_work->g_h) ? new_work->g_h : old_work->g_h;
        if (new_work->g_w > old_work->g_w && shared_h > 0) {
            out_strips[n].g_x = (int16_t)(old_work->g_x + old_work->g_w);
            out_strips[n].g_y = new_work->g_y;
            out_strips[n].g_w = (int16_t)(new_work->g_w - old_work->g_w);
            out_strips[n].g_h = shared_h;
            n++;
        }
        if (new_work->g_h > old_work->g_h) {
            out_strips[n].g_x = new_work->g_x;
            out_strips[n].g_y = (int16_t)(old_work->g_y + old_work->g_h);
            out_strips[n].g_w = new_work->g_w;
            out_strips[n].g_h = (int16_t)(new_work->g_h - old_work->g_h);
            n++;
        }
        *out_count = n;
        return DRI_AES_OK;
    }
    /* Origin moved: full new_work redraw */
    out_strips[0] = *new_work;
    *out_count = 1u;
    return DRI_AES_OK;
}

/* =========================================================================
 * Non-Blocking Modeless Form Factoring (form_keybd op 55, form_button op 56)
 * ========================================================================= */

static int16_t find_next_editable(const dri_aes_ctx_t *ctx, int16_t cur, int dir) {
    uint16_t step;
    int16_t idx;
    if (!ctx || ctx->obj_count == 0u) return DRI_AES_NIL;
    idx = (cur >= 0 && (uint16_t)cur < ctx->obj_count) ? cur : 0;
    for (step = 0u; step < ctx->obj_count; ++step) {
        idx = (int16_t)((idx + dir + (int)ctx->obj_count) % (int)ctx->obj_count);
        if ((ctx->objs[idx].ob_flags & DRI_OF_EDITABLE) &&
            !(ctx->objs[idx].ob_flags & DRI_OF_HIDETREE) &&
            !(ctx->objs[idx].ob_state & DRI_OS_DISABLED)) {
            return idx;
        }
    }
    return cur;
}

int32_t dri_aes_form_keybd(dri_aes_ctx_t *ctx, int16_t edit_obj, uint16_t kchar,
                           int16_t *out_next_obj, uint16_t *out_kchar) {
    uint8_t scan;
    uint8_t ch;
    uint16_t i;
    if (!ctx || !out_next_obj || !out_kchar) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    scan = (uint8_t)((kchar >> 8) & 0xFFu);
    ch   = (uint8_t)(kchar & 0xFFu);

    /* Return / Enter activates OF_DEFAULT button and exits dialog (returns 0) */
    if (ch == 0x0Du || scan == 0x1Cu) {
        for (i = 0u; i < ctx->obj_count; ++i) {
            const dri_gem_obj_t *o = &ctx->objs[i];
            if ((o->ob_flags & DRI_OF_DEFAULT) &&
                !(o->ob_flags & DRI_OF_HIDETREE) &&
                !(o->ob_state & DRI_OS_DISABLED)) {
                ctx->objs[i].ob_state |= DRI_OS_SELECTED;
                *out_next_obj = (int16_t)i;
                *out_kchar    = 0u;
                return 0; /* exit dialog */
            }
        }
        *out_next_obj = edit_obj;
        *out_kchar    = 0u;
        return 1;
    }
    /* Tab / Down -> next OF_EDITABLE field */
    if (ch == 0x09u || (scan == 0x50u && ch == 0u)) {
        *out_next_obj = find_next_editable(ctx, edit_obj, +1);
        *out_kchar    = 0u;
        return 1;
    }
    /* Up -> previous OF_EDITABLE field */
    if (scan == 0x48u && ch == 0u) {
        *out_next_obj = find_next_editable(ctx, edit_obj, -1);
        *out_kchar    = 0u;
        return 1;
    }
    /* Unhandled key passed through to objc_edit */
    *out_next_obj = edit_obj;
    *out_kchar    = kchar;
    return 1;
}

int32_t dri_aes_form_button(dri_aes_ctx_t *ctx, int16_t obj, int16_t clicks, int16_t *out_next_obj) {
    dri_gem_obj_t *o;
    if (!ctx || !out_next_obj || obj < 0 || (uint16_t)obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    o = &ctx->objs[obj];
    if ((o->ob_flags & DRI_OF_HIDETREE) || (o->ob_state & DRI_OS_DISABLED)) {
        *out_next_obj = 0;
        return 1;
    }

    if (o->ob_flags & DRI_OF_RBUTTON) {
        int16_t par = (int16_t)dri_aes_objc_parent(ctx, obj);
        if (par != DRI_AES_NIL) {
            int16_t sib = ctx->objs[par].ob_head;
            uint16_t guard = 0u;
            while (sib != DRI_AES_NIL && sib != par && guard++ < DRI_AES_MAX_OBJS) {
                if (ctx->objs[sib].ob_flags & DRI_OF_RBUTTON) {
                    ctx->objs[sib].ob_state &= (uint16_t)(~DRI_OS_SELECTED);
                }
                if (sib == ctx->objs[par].ob_tail) break;
                sib = ctx->objs[sib].ob_next;
            }
        }
        o->ob_state |= DRI_OS_SELECTED;
    } else if (o->ob_flags & DRI_OF_SELECTABLE) {
        o->ob_state ^= DRI_OS_SELECTED;
    }

    if ((o->ob_flags & DRI_OF_TOUCHEXIT) || ((o->ob_flags & DRI_OF_EXIT) && (o->ob_flags & DRI_OF_SELECTABLE))) {
        if (clicks >= 2 && (o->ob_flags & DRI_OF_TOUCHEXIT)) {
            *out_next_obj = (int16_t)((uint16_t)obj | 0x8000u);
        } else {
            *out_next_obj = obj;
        }
        return 0; /* exit dialog */
    }
    if (o->ob_flags & DRI_OF_EDITABLE) {
        *out_next_obj = obj;
        return 1;
    }
    *out_next_obj = 0;
    return 1;
}

/* =========================================================================
 * Hierarchical Menus, Desk Accessories (AC_OPEN/AC_CLOSE), evnt_dclick, xgrf
 * ========================================================================= */

int32_t dri_aes_menu_attach(dri_aes_ctx_t *ctx, int32_t flag, int16_t item_obj,
                            int16_t sub_root, int16_t start_item, uint8_t scroll,
                            dri_menu_sub_t *out_sub) {
    uint32_t i;
    int32_t free_idx = -1;
    if (!ctx || item_obj < 0) return DRI_AES_ERR_INVAL;
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;

    for (i = 0u; i < DRI_AES_MAX_SUBMENUS; ++i) {
        if (ctx->submenus[i].active && ctx->submenus[i].parent_item == item_obj) {
            if (flag == DRI_ME_INQUIRE) {
                if (out_sub) *out_sub = ctx->submenus[i];
                return DRI_AES_OK;
            }
            if (flag == DRI_ME_REMOVE) {
                ctx->submenus[i].active = 0u;
                return DRI_AES_OK;
            }
            if (flag == DRI_ME_ATTACH) {
                ctx->submenus[i].sub_root   = sub_root;
                ctx->submenus[i].start_item = start_item;
                ctx->submenus[i].scroll     = scroll;
                ctx->submenus[i].sel_item   = start_item;
                if (out_sub) *out_sub = ctx->submenus[i];
                return DRI_AES_OK;
            }
            return DRI_AES_ERR_INVAL;
        }
        if (!ctx->submenus[i].active && free_idx < 0) {
            free_idx = (int32_t)i;
        }
    }
    if (flag == DRI_ME_ATTACH) {
        if (free_idx < 0) return DRI_AES_ERR_FULL;
        ctx->submenus[free_idx].active      = 1u;
        ctx->submenus[free_idx].scroll      = scroll;
        ctx->submenus[free_idx].parent_item = item_obj;
        ctx->submenus[free_idx].sub_root    = sub_root;
        ctx->submenus[free_idx].start_item  = start_item;
        ctx->submenus[free_idx].sel_item    = start_item;
        if (out_sub) *out_sub = ctx->submenus[free_idx];
        return DRI_AES_OK;
    }
    return DRI_AES_ERR_NOTFOUND;
}

int32_t dri_aes_menu_popup(dri_aes_ctx_t *ctx, int16_t menu_root, int16_t xpos, int16_t ypos,
                           int16_t click_obj, int16_t *out_selected_obj) {
    int16_t hit;
    dri_gem_obj_t *root;
    if (!ctx || !out_selected_obj || menu_root < 0 || (uint16_t)menu_root >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    if (check_reentrant(ctx) != DRI_AES_OK) return DRI_AES_ERR_REENTRANT;
    root = &ctx->objs[menu_root];
    /* Clamp popup anchor inside desktop bounds */
    if (xpos + root->ob_width > ctx->desktop.g_x + ctx->desktop.g_w) {
        xpos = (int16_t)(ctx->desktop.g_x + ctx->desktop.g_w - root->ob_width);
    }
    if (ypos + root->ob_height > ctx->desktop.g_y + ctx->desktop.g_h) {
        ypos = (int16_t)(ctx->desktop.g_y + ctx->desktop.g_h - root->ob_height);
    }
    if (xpos < ctx->desktop.g_x) xpos = ctx->desktop.g_x;
    if (ypos < ctx->desktop.g_y) ypos = ctx->desktop.g_y;
    root->ob_x = xpos;
    root->ob_y = ypos;

    if (click_obj >= 0 && (uint16_t)click_obj < ctx->obj_count) {
        hit = click_obj;
    } else {
        hit = (int16_t)dri_aes_objc_find(ctx, menu_root, 4, xpos, ypos);
    }
    if (hit < 0 || (ctx->objs[hit].ob_state & DRI_OS_DISABLED)) {
        *out_selected_obj = DRI_AES_NIL;
        return DRI_AES_ERR_NOTFOUND;
    }
    *out_selected_obj = hit;
    return DRI_AES_OK;
}

int32_t dri_aes_menu_settings(dri_aes_ctx_t *ctx, int32_t flag, dri_mn_set_t *mn_set) {
    if (!ctx || !mn_set) return DRI_AES_ERR_INVAL;
    if (flag == 0) {
        *mn_set = ctx->mn_set;
        return DRI_AES_OK;
    }
    if (flag == 1) {
        if (mn_set->display_ms >= 0) ctx->mn_set.display_ms = mn_set->display_ms;
        if (mn_set->drag_ms    >= 0) ctx->mn_set.drag_ms    = mn_set->drag_ms;
        if (mn_set->delay_ms   >= 0) ctx->mn_set.delay_ms   = mn_set->delay_ms;
        if (mn_set->speed_ms   >= 0) ctx->mn_set.speed_ms   = mn_set->speed_ms;
        if (mn_set->height >= 5 && mn_set->height <= 64) {
            ctx->mn_set.height = mn_set->height;
        }
        *mn_set = ctx->mn_set;
        return DRI_AES_OK;
    }
    return DRI_AES_ERR_INVAL;
}

int32_t dri_aes_menu_register(dri_aes_ctx_t *ctx, int16_t ap_id, const char *title, int16_t *out_menu_id) {
    uint32_t i;
    if (!ctx || !title || !out_menu_id || ap_id < 1 || ap_id > (int16_t)DRI_AES_MAX_APPS) {
        return DRI_AES_ERR_INVAL;
    }
    if (!ctx->apps[ap_id - 1].active) return DRI_AES_ERR_NOTFOUND;
    for (i = 0u; i < DRI_AES_MAX_ACC_SLOTS; ++i) {
        if (!ctx->acc_slots[i].active) {
            ctx->acc_slots[i].active  = 1u;
            ctx->acc_slots[i].ap_id   = ap_id;
            ctx->acc_slots[i].menu_id = (int16_t)i;
            copy_cstr_bounded(ctx->acc_slots[i].title, sizeof(ctx->acc_slots[i].title), title);
            *out_menu_id = (int16_t)i;
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_FULL;
}

int32_t dri_aes_menu_unregister(dri_aes_ctx_t *ctx, int16_t menu_id) {
    if (!ctx || menu_id < 0 || (uint16_t)menu_id >= DRI_AES_MAX_ACC_SLOTS) return DRI_AES_ERR_INVAL;
    if (!ctx->acc_slots[menu_id].active) return DRI_AES_ERR_NOTFOUND;
    ctx->acc_slots[menu_id].active = 0u;
    return DRI_AES_OK;
}

int32_t dri_aes_ac_open(dri_aes_ctx_t *ctx, int16_t menu_id) {
    int16_t msg[8];
    if (!ctx || menu_id < 0 || (uint16_t)menu_id >= DRI_AES_MAX_ACC_SLOTS) return DRI_AES_ERR_INVAL;
    if (!ctx->acc_slots[menu_id].active) return DRI_AES_ERR_NOTFOUND;
    memset(msg, 0, sizeof(msg));
    msg[0] = DRI_AC_OPEN;
    msg[4] = menu_id;
    return dri_aes_appl_write(ctx, ctx->acc_slots[menu_id].ap_id, 16u, msg);
}

int32_t dri_aes_ac_close(dri_aes_ctx_t *ctx, int16_t menu_id) {
    int16_t msg[8];
    int16_t da_ap_id;
    uint32_t i;
    if (!ctx || menu_id < 0 || (uint16_t)menu_id >= DRI_AES_MAX_ACC_SLOTS) return DRI_AES_ERR_INVAL;
    if (!ctx->acc_slots[menu_id].active) return DRI_AES_ERR_NOTFOUND;
    da_ap_id = ctx->acc_slots[menu_id].ap_id;
    /* Mandatory Desk Accessory handle teardown on AC_CLOSE (windows + locks released; DA stays resident) */
    for (i = 0u; i < DRI_AES_MAX_WINS; ++i) {
        if (ctx->wins[i].allocated && ctx->wins[i].owner_ap_id == da_ap_id) {
            ctx->wins[i].open      = 0u;
            ctx->wins[i].allocated = 0u;
        }
    }
    if (ctx->update_owner == da_ap_id) {
        ctx->update_depth = 0u;
        ctx->update_owner = DRI_AES_NIL;
    }
    if (ctx->mctrl_owner == da_ap_id) {
        ctx->mctrl_depth = 0u;
        ctx->mctrl_owner = DRI_AES_NIL;
    }
    recompute_top_window(ctx);
    memset(msg, 0, sizeof(msg));
    msg[0] = DRI_AC_CLOSE;
    msg[3] = menu_id;
    return dri_aes_appl_write(ctx, da_ap_id, 16u, msg);
}

int32_t dri_aes_evnt_dclick(dri_aes_ctx_t *ctx, int16_t new_rate, int16_t set_flag) {
    if (!ctx) return DRI_AES_ERR_INVAL;
    if (set_flag != 0) {
        if (new_rate < 0 || new_rate > 4) return DRI_AES_ERR_INVAL;
        ctx->dclick_rate = (uint8_t)new_rate;
    }
    return (int32_t)ctx->dclick_rate;
}

int32_t dri_aes_xgrf_stepcalc(int16_t orgw, int16_t orgh, int16_t xc, int16_t yc, int16_t w, int16_t h,
                              int16_t *out_cx, int16_t *out_cy, int16_t *out_cnt,
                              int16_t *out_xstep, int16_t *out_ystep) {
    int16_t dw, dh, cnt, xs, ys;
    if (!out_cx || !out_cy || !out_cnt || !out_xstep || !out_ystep) return DRI_AES_ERR_INVAL;
    *out_cx = (int16_t)(xc + w / 2);
    *out_cy = (int16_t)(yc + h / 2);
    dw = (int16_t)((w - orgw) / 2);
    dh = (int16_t)((h - orgh) / 2);
    {
        int16_t adw = (dw < 0) ? (int16_t)(-dw) : dw;
        int16_t adh = (dh < 0) ? (int16_t)(-dh) : dh;
        int16_t max_d = (adw > adh) ? adw : adh;
        cnt = (int16_t)(max_d / 16);
        if (cnt < 2) cnt = 2;
        if (cnt > 16) cnt = 16;
    }
    xs = (int16_t)(dw / cnt);
    ys = (int16_t)(dh / cnt);
    if (xs == 0 && dw != 0) xs = (dw > 0) ? 1 : -1;
    if (ys == 0 && dh != 0) ys = (dh > 0) ? 1 : -1;
    *out_cnt   = cnt;
    *out_xstep = xs;
    *out_ystep = ys;
    return DRI_AES_OK;
}

int32_t dri_aes_xgrf_2box(int16_t xc, int16_t yc, int16_t w, int16_t h, int16_t corners,
                          int16_t cnt, int16_t xstep, int16_t ystep, int16_t doubled,
                          dri_grect_t *out_frames, uint16_t cap, uint16_t *out_nframes) {
    int16_t i;
    uint16_t n = 0u;
    int16_t cur_x = xc, cur_y = yc, cur_w = w, cur_h = h;
    if (!out_frames || !out_nframes || cnt <= 0) return DRI_AES_ERR_INVAL;
    for (i = 0; i < cnt && n < cap; ++i) {
        dri_grect_t fr;
        if (corners) {
            fr.g_x = cur_x;
            fr.g_y = cur_y;
        } else {
            fr.g_x = (int16_t)(cur_x - cur_w / 2);
            fr.g_y = (int16_t)(cur_y - cur_h / 2);
        }
        fr.g_w = (cur_w > 0) ? cur_w : 1;
        fr.g_h = (cur_h > 0) ? cur_h : 1;
        out_frames[n++] = fr;
        if (doubled && n < cap) {
            dri_grect_t fr2 = fr;
            fr2.g_x = (int16_t)(fr.g_x + 2);
            fr2.g_y = (int16_t)(fr.g_y + 2);
            out_frames[n++] = fr2;
        }
        cur_w = (int16_t)(cur_w + (int16_t)(2 * xstep));
        cur_h = (int16_t)(cur_h + (int16_t)(2 * ystep));
    }
    *out_nframes = n;
    return DRI_AES_OK;
}

/* =========================================================================
 * XBRA 12-Byte Hook Chains, Cookie Jar (_p_cookies), appl_getinfo, appl_search, rsrc_rcfix
 * ========================================================================= */

int32_t dri_xbra_install(dri_aes_ctx_t *ctx, uint8_t vector_id, uint32_t xbra_id, uintptr_t handler) {
    uint32_t i;
    int16_t cur;
    int32_t free_slot = -1;
    uint16_t guard = 0u;
    if (!ctx || vector_id >= DRI_AES_MAX_XBRA_VECS || xbra_id == 0u || handler == 0u) {
        return DRI_AES_ERR_INVAL;
    }
    /* Reject duplicate xbra_id already installed on this vector */
    cur = ctx->xbra_heads[vector_id];
    while (cur != DRI_AES_NIL && guard++ < DRI_AES_MAX_XBRA_HOOKS) {
        if (ctx->xbra_hooks[cur].active && ctx->xbra_hooks[cur].hdr.id == xbra_id) {
            return DRI_AES_ERR_LOCKED;
        }
        cur = ctx->xbra_hooks[cur].prev_slot;
    }
    for (i = 0u; i < DRI_AES_MAX_XBRA_HOOKS; ++i) {
        if (!ctx->xbra_hooks[i].active) {
            free_slot = (int32_t)i;
            break;
        }
    }
    if (free_slot < 0) return DRI_AES_ERR_FULL;
    ctx->xbra_hooks[free_slot].hdr.magic   = DRI_XBRA_MAGIC;
    ctx->xbra_hooks[free_slot].hdr.id      = xbra_id;
    ctx->xbra_hooks[free_slot].hdr.old_vec = (uint32_t)(ctx->xbra_heads[vector_id] + 1);
    ctx->xbra_hooks[free_slot].prev_slot   = ctx->xbra_heads[vector_id];
    ctx->xbra_hooks[free_slot].active      = 1u;
    ctx->xbra_hooks[free_slot].vector_id   = vector_id;
    ctx->xbra_hooks[free_slot].handler     = handler;
    ctx->xbra_heads[vector_id]             = (int16_t)free_slot;
    return DRI_AES_OK;
}

int32_t dri_xbra_unlink(dri_aes_ctx_t *ctx, uint8_t vector_id, uint32_t xbra_id) {
    int16_t cur, parent = DRI_AES_NIL;
    uint16_t guard = 0u;
    if (!ctx || vector_id >= DRI_AES_MAX_XBRA_VECS || xbra_id == 0u) return DRI_AES_ERR_INVAL;
    cur = ctx->xbra_heads[vector_id];
    while (cur != DRI_AES_NIL && guard++ < DRI_AES_MAX_XBRA_HOOKS) {
        dri_xbra_hook_t *hk = &ctx->xbra_hooks[cur];
        if (!hk->active || hk->hdr.magic != DRI_XBRA_MAGIC) return DRI_AES_ERR_INVAL;
        if (hk->hdr.id == xbra_id) {
            if (parent == DRI_AES_NIL) {
                ctx->xbra_heads[vector_id] = hk->prev_slot;
            } else {
                ctx->xbra_hooks[parent].prev_slot   = hk->prev_slot;
                ctx->xbra_hooks[parent].hdr.old_vec = hk->hdr.old_vec;
            }
            hk->active    = 0u;
            hk->prev_slot = DRI_AES_NIL;
            return DRI_AES_OK;
        }
        parent = cur;
        cur = hk->prev_slot;
    }
    return DRI_AES_ERR_NOTFOUND;
}

int32_t dri_xbra_walk(const dri_aes_ctx_t *ctx, uint8_t vector_id,
                      uint32_t *out_ids, uint16_t cap, uint16_t *out_count) {
    int16_t cur;
    uint16_t n = 0u, guard = 0u;
    if (!ctx || !out_ids || !out_count || vector_id >= DRI_AES_MAX_XBRA_VECS) {
        return DRI_AES_ERR_INVAL;
    }
    cur = ctx->xbra_heads[vector_id];
    while (cur != DRI_AES_NIL && guard++ < DRI_AES_MAX_XBRA_HOOKS) {
        const dri_xbra_hook_t *hk = &ctx->xbra_hooks[cur];
        if (!hk->active || hk->hdr.magic != DRI_XBRA_MAGIC) break;
        if (n < cap) out_ids[n++] = hk->hdr.id;
        cur = hk->prev_slot;
    }
    *out_count = n;
    return DRI_AES_OK;
}

int32_t dri_cookie_set(dri_aes_ctx_t *ctx, uint32_t tag, uint32_t value) {
    uint32_t i;
    if (!ctx || tag == 0u) return DRI_AES_ERR_INVAL;
    for (i = 0u; i < DRI_AES_MAX_COOKIES; ++i) {
        if (ctx->cookies[i].tag == tag) {
            ctx->cookies[i].value = value;
            return DRI_AES_OK;
        }
        if (ctx->cookies[i].tag == 0u) {
            uint32_t jar_cap = ctx->cookies[i].value;
            if (jar_cap == 0u) jar_cap = DRI_AES_MAX_COOKIES;
            if (i + 1u >= jar_cap || i + 1u >= DRI_AES_MAX_COOKIES) {
                return DRI_AES_ERR_FULL;
            }
            ctx->cookies[i].tag        = tag;
            ctx->cookies[i].value      = value;
            ctx->cookies[i + 1u].tag   = 0u;
            ctx->cookies[i + 1u].value = jar_cap;
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_FULL;
}

int32_t dri_cookie_get(const dri_aes_ctx_t *ctx, uint32_t tag, uint32_t *out_value) {
    uint32_t i;
    if (!ctx || !out_value || tag == 0u) return DRI_AES_ERR_INVAL;
    for (i = 0u; i < DRI_AES_MAX_COOKIES; ++i) {
        if (ctx->cookies[i].tag == 0u) break;
        if (ctx->cookies[i].tag == tag) {
            *out_value = ctx->cookies[i].value;
            return DRI_AES_OK;
        }
    }
    return DRI_AES_ERR_NOTFOUND;
}

int32_t dri_aes_appl_getinfo(const dri_aes_ctx_t *ctx, int16_t type,
                             int16_t *out1, int16_t *out2, int16_t *out3, int16_t *out4) {
    int16_t a1 = 0, a2 = 0, a3 = 0, a4 = 0;
    if (!ctx) return DRI_AES_ERR_INVAL;
    switch (type) {
        case 0:  a1 = ctx->char_h; a2 = 1; a3 = 0; a4 = 0; break;
        case 1:  a1 = (int16_t)(ctx->char_h / 2); a2 = 1; a3 = 0; a4 = 0; break;
        case 2:  a1 = 1; a2 = 16; a3 = 1; a4 = 1; break;      /* G_CICON + ext rsrc */
        case 3:  a1 = 0; a2 = 0; a3 = 0; a4 = 0; break;       /* English */
        case 4:  a1 = 1; a2 = 1; a3 = 1; a4 = 1; break;       /* appl_search + rsrc_rcfix */
        case 5:  a1 = 0; a2 = 0; a3 = 1; a4 = 1; break;
        case 6:  a1 = 1; a2 = 1; a3 = 1; a4 = 1; break;       /* appl_read(-1) supported */
        case 7:  a1 = 0x001F; a2 = 0; a3 = 0; a4 = 0; break;  /* WDIALOG suite bits */
        case 9:  a1 = 1; a2 = 1; a3 = 1; a4 = 1; break;       /* menu_attach/popup/scroll */
        case 10: a1 = 0x003F; a2 = 1; a3 = 1; a4 = 1; break;  /* MultiTOS shel_write */
        case 11: a1 = 0x01FF; a2 = 0x0007; a3 = 0x0003; a4 = 0; break; /* AES 4.0 WF_* + try-lock */
        case 12: a1 = 0x01FF; a2 = 0x0003; a3 = 1; a4 = 0; break;      /* WM_UNTOPPED/BOTTOM/ICONIFY/SHADED */
        case 13: a1 = 1; a2 = 1; a3 = 1; a4 = 1; break;       /* G_CICON + OF_INDIRECT */
        case 14: a1 = 1; a2 = 1; a3 = 1; a4 = 1; break;       /* form_keybd/form_button */
        default: return DRI_AES_ERR_NOTFOUND;
    }
    if (out1) *out1 = a1;
    if (out2) *out2 = a2;
    if (out3) *out3 = a3;
    if (out4) *out4 = a4;
    return DRI_AES_OK;
}

static int16_t classify_app_type(const dri_aes_ctx_t *ctx, int16_t ap_id) {
    uint32_t j;
    for (j = 0u; j < DRI_AES_MAX_ACC_SLOTS; ++j) {
        if (ctx->acc_slots[j].active && ctx->acc_slots[j].ap_id == ap_id) {
            return DRI_APP_ACCESSORY;
        }
    }
    if (memcmp(ctx->apps[ap_id - 1].name, "AES     ", 8u) == 0 ||
        memcmp(ctx->apps[ap_id - 1].name, "GEM_DESK", 8u) == 0) {
        return DRI_APP_SYSTEM;
    }
    return DRI_APP_APPLICATION;
}

int32_t dri_aes_appl_search(dri_aes_ctx_t *ctx, int16_t mode, char out_name[9],
                            int16_t *out_type, int16_t *out_ap_id) {
    uint32_t i;
    if (!ctx || !out_name || !out_type || !out_ap_id) return DRI_AES_ERR_INVAL;
    if (mode == DRI_APP_FIRST) {
        ctx->app_search_cursor = 0u;
    } else if (mode != DRI_APP_NEXT) {
        return DRI_AES_ERR_INVAL;
    }
    for (i = ctx->app_search_cursor; i < DRI_AES_MAX_APPS; ++i) {
        if (ctx->apps[i].active) {
            int16_t aid = (int16_t)(i + 1u);
            memcpy(out_name, ctx->apps[i].name, 9u);
            *out_type  = classify_app_type(ctx, aid);
            *out_ap_id = aid;
            ctx->app_search_cursor = (uint16_t)(i + 1u);
            return DRI_AES_OK;
        }
    }
    ctx->app_search_cursor = DRI_AES_MAX_APPS;
    return DRI_AES_ERR_NOTFOUND;
}

int32_t dri_aes_rsrc_rcfix(dri_aes_ctx_t *ctx, const dri_gem_obj_t *rsh_objs, uint16_t count) {
    uint16_t i;
    int32_t rc;
    if (!ctx || !rsh_objs || count == 0u || count > DRI_AES_MAX_OBJS) return DRI_AES_ERR_INVAL;
    rc = dri_aes_obj_load_rsh(ctx, rsh_objs, count);
    if (rc != DRI_AES_OK) return rc;
    for (i = 0u; i < count; ++i) {
        rc = dri_aes_rsrc_obfix(ctx, (int16_t)i);
        if (rc != DRI_AES_OK) return rc;
    }
    return DRI_AES_OK;
}

/* =========================================================================
 * Tim Oren Professional GEM (Parts 1-15) & Atari Compendium Errata #1
 * ========================================================================= */

typedef struct {
    int16_t     mx;
    int16_t     my;
    int16_t     root_obj;
    int16_t     hit_obj;
    dri_grect_t hit_rect;
    dri_grect_t br_rect;
    uint8_t     togl;
} oren_hot_walk_t;

static int32_t grect_contains_pt(const dri_grect_t *r, int16_t x, int16_t y) {
    return (x >= r->g_x && y >= r->g_y &&
            x < (int16_t)(r->g_x + r->g_w) &&
            y < (int16_t)(r->g_y + r->g_h)) ? 1 : 0;
}

static int32_t grect_overlaps(const dri_grect_t *a, const dri_grect_t *b) {
    return (a->g_x < (int16_t)(b->g_x + b->g_w) &&
            (int16_t)(a->g_x + a->g_w) > b->g_x &&
            a->g_y < (int16_t)(b->g_y + b->g_h) &&
            (int16_t)(a->g_y + a->g_h) > b->g_y) ? 1 : 0;
}

/* Split br_rect horizontally around obstacle while keeping (mx,my) inside */
static int32_t oren_break_x(oren_hot_walk_t *st, const dri_grect_t *ob) {
    int16_t ob_x1 = ob->g_x;
    int16_t ob_x2 = (int16_t)(ob->g_x + ob->g_w);
    if (st->mx < ob_x1) {
        int16_t nw = (int16_t)(ob_x1 - st->br_rect.g_x);
        if (nw < st->br_rect.g_w) st->br_rect.g_w = nw;
        return 1;
    }
    if (st->mx >= ob_x2) {
        int16_t br_x2 = (int16_t)(st->br_rect.g_x + st->br_rect.g_w);
        if (ob_x2 > st->br_rect.g_x) {
            st->br_rect.g_x = ob_x2;
            st->br_rect.g_w = (int16_t)(br_x2 - ob_x2);
        }
        return 1;
    }
    return 0;
}

/* Split br_rect vertically around obstacle (FIXES forms.13 line-557 pxy[1]->pxy[2] bug!) */
static int32_t oren_break_y(oren_hot_walk_t *st, const dri_grect_t *ob) {
    int16_t ob_y1 = ob->g_y;
    int16_t ob_y2 = (int16_t)(ob->g_y + ob->g_h);
    if (st->my < ob_y1) {
        int16_t nh = (int16_t)(ob_y1 - st->br_rect.g_y);
        if (nh < st->br_rect.g_h) st->br_rect.g_h = nh;
        return 1;
    }
    if (st->my >= ob_y2) {
        int16_t br_y2 = (int16_t)(st->br_rect.g_y + st->br_rect.g_h);
        if (ob_y2 > st->br_rect.g_y) {
            st->br_rect.g_y = ob_y2;
            st->br_rect.g_h = (int16_t)(br_y2 - ob_y2);
        }
        return 1;
    }
    return 0;
}

static int32_t oren_hot_cb(const dri_aes_ctx_t *ctx, int16_t obj,
                           int16_t abs_x, int16_t abs_y, int16_t depth, void *ud) {
    oren_hot_walk_t *st = (oren_hot_walk_t *)ud;
    const dri_gem_obj_t *o = &ctx->objs[obj];
    dri_grect_t ob_r;
    (void)depth;
    if ((o->ob_flags & DRI_OF_HIDETREE) != 0u) return 0; /* prune hidden subtree */
    ob_r.g_x = abs_x;
    ob_r.g_y = abs_y;
    ob_r.g_w = o->ob_width;
    ob_r.g_h = o->ob_height;

    if (obj != st->root_obj &&
        (o->ob_flags & DRI_OF_SELECTABLE) != 0u &&
        (o->ob_state & DRI_OS_DISABLED) == 0u) {
        if (grect_contains_pt(&ob_r, st->mx, st->my)) {
            st->hit_obj  = obj;
            st->hit_rect = ob_r;
        } else if (grect_overlaps(&st->br_rect, &ob_r)) {
            /* Alternate X/Y shrinks to keep neutral rectangle near-square */
            if (st->togl) {
                if (!oren_break_x(st, &ob_r)) (void)oren_break_y(st, &ob_r);
            } else {
                if (!oren_break_y(st, &ob_r)) (void)oren_break_x(st, &ob_r);
            }
            st->togl ^= 1u;
        }
    }
    return 1;
}

int32_t dri_aes_form_hot(const dri_aes_ctx_t *ctx, int16_t root_obj,
                         int16_t mx, int16_t my, dri_form_hot_t *out_hot) {
    oren_hot_walk_t st;
    int16_t rx = 0, ry = 0;
    dri_grect_t root_r;

    if (!ctx || !out_hot || root_obj < 0 || (uint16_t)root_obj >= ctx->obj_count) {
        return DRI_AES_ERR_INVAL;
    }
    if (dri_aes_objc_offset(ctx, root_obj, &rx, &ry) != DRI_AES_OK) {
        return DRI_AES_ERR_INVAL;
    }
    root_r.g_x = rx;
    root_r.g_y = ry;
    root_r.g_w = ctx->objs[root_obj].ob_width;
    root_r.g_h = ctx->objs[root_obj].ob_height;

    out_hot->hot_obj = DRI_AES_NIL;
    out_hot->pad0    = 0u;
    if (!grect_contains_pt(&root_r, mx, my)) {
        out_hot->m1_exit  = 0u; /* Wait for mouse to enter ROOT */
        out_hot->hot_rect = root_r;
        return DRI_AES_OK;
    }

    st.mx       = mx;
    st.my       = my;
    st.root_obj = root_obj;
    st.hit_obj  = DRI_AES_NIL;
    st.hit_rect = root_r;
    st.br_rect  = root_r;
    st.togl     = 0u;

    (void)dri_aes_map_tree_const(ctx, root_obj, DRI_AES_NIL, 16, oren_hot_cb, &st);
    out_hot->m1_exit = 1u; /* Wait for mouse to exit hot object or neutral rect */
    if (st.hit_obj != DRI_AES_NIL) {
        out_hot->hot_obj  = st.hit_obj;
        out_hot->hot_rect = st.hit_rect;
    } else {
        out_hot->hot_obj  = DRI_AES_NIL;
        out_hot->hot_rect = st.br_rect;
    }
    return DRI_AES_OK;
}

/* Tim Oren gemdos.15: PC-DOS form_error translation (tos_err <= -50 verbatim!) */
int32_t dri_aes_dos_error(int32_t tos_err) {
    if (tos_err > -50 && tos_err < 0) {
        return -(tos_err + 31);
    }
    return tos_err;
}

/* Tim Oren vditext.10: word-aligned screen coordinate (fixes windows.2 n/4 - 1 bug) */
int16_t dri_aes_align_x(int16_t x) {
    uint16_t u = (uint16_t)x;
    u = (uint16_t)((u & 0xFFF0u) + ((u & 0x0008u) ? 0x0010u : 0u));
    return (int16_t)u;
}

/* Tim Oren hooks.11 get_colrwd(): decode packed G_BOX/G_BOXCHAR ob_spec word */
void dri_aes_decode_colrwd(uint32_t ob_spec, dri_oren_colrwd_t *out_cw) {
    uint16_t lo;
    uint8_t  pat;
    int8_t   bw;
    if (!out_cw) return;
    lo = (uint16_t)(ob_spec & 0xFFFFu);
    out_cw->bgc  = (uint8_t)(lo & 0x0Fu);
    pat          = (uint8_t)((lo >> 4) & 0x07u);
    out_cw->chc  = (uint8_t)((lo >> 8) & 0x0Fu);
    out_cw->bdc  = (uint8_t)((lo >> 12) & 0x0Fu);
    out_cw->pad0[0] = 0u;
    out_cw->pad0[1] = 0u;

    if (pat == 0u) {
        out_cw->fill_interior = 0u; /* hollow */
        out_cw->fill_style    = 0u;
    } else if (pat == 7u) {
        out_cw->fill_interior = 1u; /* solid */
        out_cw->fill_style    = 7u;
    } else {
        out_cw->fill_interior = ((lo & 0x0080u) != 0u) ? 3u : 2u; /* hatch vs pattern */
        out_cw->fill_style    = pat;
    }

    bw = (int8_t)((ob_spec >> 16) & 0xFFu);
    if (bw > 0 && (bw & 1) == 0) bw = (int8_t)(bw - 1);
    if (bw < 0 && ((-bw) & 1) == 0) bw = (int8_t)(bw + 1);
    out_cw->border_width = bw;
}

/* Compendium Errata #1: Atari ST form_alert enforces max 30 chars/line (not 40) */
int32_t dri_aes_parse_form_alert_st(int32_t def_button, const char *spec, dri_form_alert_t *out) {
    int32_t rc = dri_aes_parse_form_alert(def_button, spec, out);
    uint8_t i;
    if (rc != DRI_AES_OK) return rc;
    for (i = 0u; i < out->line_count; ++i) {
        size_t len = 0u;
        while (len < 41u && out->lines[i][len] != '\0') len++;
        if (len > 30u) return DRI_AES_ERR_INVAL;
    }
    return DRI_AES_OK;
}

/* Compendium Errata #1: menu_popup returning 5th MENU field mn_keystate */
int32_t dri_aes_menu_popup_ex(dri_aes_ctx_t *ctx, const dri_aes_menu_ex_t *in_menu,
                              int16_t xpos, int16_t ypos, int16_t click_obj,
                              dri_aes_menu_ex_t *out_menu) {
    int16_t sel = DRI_AES_NIL;
    int32_t rc;
    if (!ctx || !in_menu || !out_menu) return DRI_AES_ERR_INVAL;
    rc = dri_aes_menu_popup(ctx, in_menu->mn_tree_root, xpos, ypos, click_obj, &sel);
    if (rc != DRI_AES_OK) return rc;
    out_menu->mn_tree_root = in_menu->mn_tree_root;
    out_menu->mn_menu      = in_menu->mn_menu;
    out_menu->mn_item      = sel;
    out_menu->mn_scroll    = in_menu->mn_scroll;
    out_menu->mn_keystate  = ctx->kbd_state;
    return DRI_AES_OK;
}
