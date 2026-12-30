/* Nuclide Research ||| - Zero-Heap C99 Balma-Fitler (1986) GEM VDI/AES Optimization Kernel */
#include "dri_gem_vdi_opt.h"

#define DRI_MAX_WORK_RECTS 128

static inline int32_t i32_min(int32_t a, int32_t b) { return a < b ? a : b; }
static inline int32_t i32_max(int32_t a, int32_t b) { return a > b ? a : b; }

uint32_t dri_vdi_opt_constitutional_mask(void) {
    return DRI_VDI_OPT_CONSTITUTIONAL_MASK;
}

uint32_t dri_vdi_opt_object_size(void) {
    return (uint32_t)sizeof(dri_object_t);
}

/* Exact Balma DEMO.C p. 451 word-boundary snap:
 *   align_x(x) = (x & 0xfff0) + ((x & 0x000c) ? 0x0010 : 0)
 * Rounds to nearest 16-pixel word boundary (threshold >= 4 px).
 */
int32_t dri_align_x(int32_t x) {
    if (x < 0) {
        return 0;
    }
    return (x & ~15) + ((x & 12) ? 16 : 0);
}

/* Balma DEMO.C p. 455 & 473 "-1 border compensation":
 * places outer frame 1 px left so interior work_area.x lands on 16-px boundary.
 */
int32_t dri_align_window_x(int32_t x) {
    int32_t aligned = dri_align_x(x);
    return (aligned > 0) ? (aligned - 1) : 0;
}

/* Balma DEMO.C p. 448 YSCALE(x) = UMUL_DIV(x, scrn_xsize, scrn_ysize) */
int32_t dri_yscale(int32_t step, int32_t x_micron, int32_t y_micron) {
    if (y_micron <= 0 || x_micron <= 0) {
        return step;
    }
    int64_t num = (int64_t)step * (int64_t)x_micron;
    int64_t rounded = (num >= 0) ? (num + (y_micron / 2)) : (num - (y_micron / 2));
    return (int32_t)(rounded / (int64_t)y_micron);
}

static int64_t vdi_opt_sym_mul_div64(int64_t a, int64_t b, int64_t d) {
    if (d == 0LL) {
        return 0LL;
    }
    int64_t prod = a * b;
    int64_t q0 = prod / d;
    int64_t r0 = prod % d;
    return q0 + ((2LL * r0) / d);
}

static int32_t vdi_opt_clamp_i32(int64_t v) {
    if (v > 2147483647LL) return 2147483647;
    if (v < -2147483647LL - 1LL) return (-2147483647 - 1);
    return (int32_t)v;
}

static uint64_t vdi_opt_isqrt64_round(uint64_t n) {
    uint64_t bit = (uint64_t)1u << 62;
    uint64_t res = 0u;
    uint64_t rem = n;
    while (bit > rem) {
        bit >>= 2;
    }
    while (bit != 0u) {
        if (rem >= res + bit) {
            rem -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    if (rem > res) {
        res += 1u;
    }
    return res;
}

/* Exact signed symmetric half-up X_MUL_DIV using int64_t intermediate */
int32_t dri_x_mul_div(int32_t m1, int32_t m2, int32_t d1) {
    if (d1 == 0) {
        return 0;
    }
    return vdi_opt_clamp_i32(vdi_opt_sym_mul_div64((int64_t)m1, (int64_t)m2, (int64_t)d1));
}

/* Arithmetic-safe floor((fix31 + 32768) / 65536) without signed-shift or int32 overflow UB */
int32_t dri_fix31_round_px(int32_t fix31) {
    int64_t sum = (int64_t)fix31 + 32768LL;
    if (sum >= 0LL) {
        return (int32_t)(sum / 65536LL);
    }
    return (int32_t)(-((-sum + 65535LL) / 65536LL));
}

/* FSM-GDOS conic-to-cubic Q16 conversion: s = sqrt(sharp_q14) in Q14, f = 4s / (3*(s+16384)) */
int32_t dri_conic_to_cubic_q16(
    int32_t p0x, int32_t p0y,
    int32_t tx,  int32_t ty,
    int32_t p2x, int32_t p2y,
    uint32_t sharp_q14,
    int32_t *c1x, int32_t *c1y,
    int32_t *c2x, int32_t *c2y
) {
    if (sharp_q14 == 0u) {
        return 0;
    }
    uint64_t s_q14 = vdi_opt_isqrt64_round(((uint64_t)sharp_q14) << 14);
    int64_t f_num = 4LL * (int64_t)s_q14;
    int64_t f_den = 3LL * ((int64_t)s_q14 + 16384LL);
    if (c1x) *c1x = vdi_opt_clamp_i32((int64_t)p0x + vdi_opt_sym_mul_div64((int64_t)tx - (int64_t)p0x, f_num, f_den));
    if (c1y) *c1y = vdi_opt_clamp_i32((int64_t)p0y + vdi_opt_sym_mul_div64((int64_t)ty - (int64_t)p0y, f_num, f_den));
    if (c2x) *c2x = vdi_opt_clamp_i32((int64_t)p2x + vdi_opt_sym_mul_div64((int64_t)tx - (int64_t)p2x, f_num, f_den));
    if (c2y) *c2y = vdi_opt_clamp_i32((int64_t)p2y + vdi_opt_sym_mul_div64((int64_t)ty - (int64_t)p2y, f_num, f_den));
    return 1;
}

int32_t dri_rc_intersect(const dri_grect_t *a, const dri_grect_t *b, dri_grect_t *out) {
    if (!a || !b || a->w <= 0 || a->h <= 0 || b->w <= 0 || b->h <= 0) {
        if (out) {
            out->x = 0; out->y = 0; out->w = 0; out->h = 0;
        }
        return 0;
    }
    int32_t tx = i32_max(a->x, b->x);
    int32_t ty = i32_max(a->y, b->y);
    int32_t tw = i32_min(a->x + a->w, b->x + b->w);
    int32_t th = i32_min(a->y + a->h, b->y + b->h);
    if (tw > tx && th > ty) {
        if (out) {
            out->x = tx;
            out->y = ty;
            out->w = tw - tx;
            out->h = th - ty;
        }
        return 1;
    }
    if (out) {
        out->x = 0; out->y = 0; out->w = 0; out->h = 0;
    }
    return 0;
}

void dri_rc_union(const dri_grect_t *a, const dri_grect_t *b, dri_grect_t *out) {
    if (!out) {
        return;
    }
    int32_t a_ok = (a && a->w > 0 && a->h > 0);
    int32_t b_ok = (b && b->w > 0 && b->h > 0);
    if (!a_ok && !b_ok) {
        out->x = 0; out->y = 0; out->w = 0; out->h = 0;
        return;
    }
    if (!a_ok) {
        *out = *b;
        return;
    }
    if (!b_ok) {
        *out = *a;
        return;
    }
    int32_t x0 = i32_min(a->x, b->x);
    int32_t y0 = i32_min(a->y, b->y);
    int32_t x1 = i32_max(a->x + a->w, b->x + b->w);
    int32_t y1 = i32_max(a->y + a->h, b->y + b->h);
    out->x = x0;
    out->y = y0;
    out->w = x1 - x0;
    out->h = y1 - y0;
}

/* Compute minimal non-overlapping visible rectangles (AES WF_FIRSTXYWH/WF_NEXTXYWH).
 * Zero heap: operates strictly on fixed stack ping-pong buffers (DRI_MAX_WORK_RECTS).
 */
int32_t dri_rectlist_subtract(
    const dri_grect_t *work,
    const dri_grect_t *occluders,
    int32_t n_occluders,
    dri_grect_t *out_rects,
    int32_t max_out
) {
    if (!work || !out_rects || max_out <= 0 || work->w <= 0 || work->h <= 0) {
        return 0;
    }
    dri_grect_t buf_a[DRI_MAX_WORK_RECTS];
    dri_grect_t buf_b[DRI_MAX_WORK_RECTS];
    dri_grect_t *cur = buf_a;
    dri_grect_t *nxt = buf_b;
    int32_t cur_n = 1;
    cur[0] = *work;

    for (int32_t oi = 0; oi < n_occluders && occluders; ++oi) {
        const dri_grect_t *occ = &occluders[oi];
        if (occ->w <= 0 || occ->h <= 0) {
            continue;
        }
        int32_t nxt_n = 0;
        for (int32_t ri = 0; ri < cur_n; ++ri) {
            dri_grect_t r = cur[ri];
            dri_grect_t cut;
            if (!dri_rc_intersect(&r, occ, &cut)) {
                if (nxt_n < DRI_MAX_WORK_RECTS) {
                    nxt[nxt_n++] = r;
                }
                continue;
            }
            /* Split r around cut into up to 4 non-overlapping bands (top, bottom, left, right) */
            int32_t r_x1 = r.x + r.w;
            int32_t r_y1 = r.y + r.h;
            int32_t c_x1 = cut.x + cut.w;
            int32_t c_y1 = cut.y + cut.h;

            /* Top band */
            if (cut.y > r.y && nxt_n < DRI_MAX_WORK_RECTS) {
                nxt[nxt_n++] = (dri_grect_t){r.x, r.y, r.w, cut.y - r.y};
            }
            /* Bottom band */
            if (c_y1 < r_y1 && nxt_n < DRI_MAX_WORK_RECTS) {
                nxt[nxt_n++] = (dri_grect_t){r.x, c_y1, r.w, r_y1 - c_y1};
            }
            /* Left middle band */
            if (cut.x > r.x && nxt_n < DRI_MAX_WORK_RECTS) {
                nxt[nxt_n++] = (dri_grect_t){r.x, cut.y, cut.x - r.x, cut.h};
            }
            /* Right middle band */
            if (c_x1 < r_x1 && nxt_n < DRI_MAX_WORK_RECTS) {
                nxt[nxt_n++] = (dri_grect_t){c_x1, cut.y, r_x1 - c_x1, cut.h};
            }
        }
        dri_grect_t *tmp = cur;
        cur = nxt;
        nxt = tmp;
        cur_n = nxt_n;
        if (cur_n == 0) {
            break;
        }
    }

    /* Coalesce exact horizontally/vertically adjacent slices for minimum rectangle count */
    int32_t merged = 1;
    while (merged && cur_n > 1) {
        merged = 0;
        for (int32_t i = 0; i < cur_n && !merged; ++i) {
            for (int32_t j = i + 1; j < cur_n; ++j) {
                if (cur[i].x == cur[j].x && cur[i].w == cur[j].w &&
                    (cur[i].y + cur[i].h == cur[j].y || cur[j].y + cur[j].h == cur[i].y)) {
                    dri_rc_union(&cur[i], &cur[j], &cur[i]);
                    cur[j] = cur[cur_n - 1];
                    cur_n -= 1;
                    merged = 1;
                    break;
                }
                if (cur[i].y == cur[j].y && cur[i].h == cur[j].h &&
                    (cur[i].x + cur[i].w == cur[j].x || cur[j].x + cur[j].w == cur[i].x)) {
                    dri_rc_union(&cur[i], &cur[j], &cur[i]);
                    cur[j] = cur[cur_n - 1];
                    cur_n -= 1;
                    merged = 1;
                    break;
                }
            }
        }
    }

    int32_t out_n = i32_min(cur_n, max_out);
    for (int32_t i = 0; i < out_n; ++i) {
        out_rects[i] = cur[i];
    }
    return out_n;
}

/* Exact Balma Ch. 5 do_redraw() double rc_intersect:
 * Intersects each dirty rect against work_area and each visible rect,
 * deduplicating overlapping dirty regions so pixels are blitted once.
 */
int32_t dri_dirty_clip_list(
    const dri_grect_t *dirty_rects,
    int32_t n_dirty,
    const dri_grect_t *visible_rects,
    int32_t n_visible,
    const dri_grect_t *work_area,
    dri_grect_t *out_blits,
    int32_t max_out,
    int64_t *out_clipped_pixels
) {
    if (out_clipped_pixels) {
        *out_clipped_pixels = 0;
    }
    if (!dirty_rects || n_dirty <= 0 || !work_area || !out_blits || max_out <= 0) {
        return 0;
    }
    dri_grect_t default_vis[1];
    const dri_grect_t *vis = visible_rects;
    int32_t n_vis = n_visible;
    if (!vis || n_vis <= 0) {
        default_vis[0] = *work_area;
        vis = default_vis;
        n_vis = 1;
    }

    /* Coalesce overlapping dirty rects cleanly to prevent redundant double-blits */
    dri_grect_t merged_dirty[DRI_MAX_WORK_RECTS];
    int32_t md_n = 0;
    for (int32_t i = 0; i < n_dirty && md_n < DRI_MAX_WORK_RECTS; ++i) {
        dri_grect_t clipped_d;
        if (!dri_rc_intersect(&dirty_rects[i], work_area, &clipped_d)) {
            continue;
        }
        int32_t absorbed = 0;
        for (int32_t j = 0; j < md_n; ++j) {
            dri_grect_t ov;
            if (dri_rc_intersect(&merged_dirty[j], &clipped_d, &ov)) {
                dri_rc_union(&merged_dirty[j], &clipped_d, &merged_dirty[j]);
                absorbed = 1;
                break;
            }
        }
        if (!absorbed) {
            merged_dirty[md_n++] = clipped_d;
        }
    }

    int32_t out_n = 0;
    int64_t px_total = 0;
    for (int32_t di = 0; di < md_n; ++di) {
        for (int32_t vi = 0; vi < n_vis; ++vi) {
            dri_grect_t step1;
            dri_grect_t final_box;
            if (!dri_rc_intersect(&vis[vi], work_area, &step1)) {
                continue;
            }
            if (!dri_rc_intersect(&step1, &merged_dirty[di], &final_box)) {
                continue;
            }
            if (out_n < max_out) {
                out_blits[out_n++] = final_box;
                px_total += (int64_t)final_box.w * (int64_t)final_box.h;
            }
        }
    }
    if (out_clipped_pixels) {
        *out_clipped_pixels = px_total;
    }
    return out_n;
}

/* ---------------------------------------------------------------------------
 * 2. Flat 24-Byte AES OBJECT Tree Engine (Balma Ch 2 & App D get_parent)
 * --------------------------------------------------------------------------- */

int32_t dri_objc_parent(const dri_object_t *tree, int32_t count, int32_t obj) {
    if (!tree || count <= 0 || obj <= 0 || obj >= count) {
        return -1;
    }
    int32_t cur = obj;
    for (int32_t guard = 0; guard < count; ++guard) {
        int32_t nxt = tree[cur].ob_next;
        if (nxt < 0 || nxt >= count) {
            return -1;
        }
        if (tree[nxt].ob_tail == cur) {
            return nxt;
        }
        cur = nxt;
    }
    return -1;
}

int32_t dri_objc_offset(
    const dri_object_t *tree,
    int32_t count,
    int32_t obj,
    int32_t *out_x,
    int32_t *out_y
) {
    if (!tree || count <= 0 || obj < 0 || obj >= count || !out_x || !out_y) {
        return 0;
    }
    int32_t x = 0;
    int32_t y = 0;
    int32_t cur = obj;
    for (int32_t guard = 0; guard < count && cur >= 0; ++guard) {
        x += (int32_t)tree[cur].ob_x;
        y += (int32_t)tree[cur].ob_y;
        if (cur == 0) {
            break;
        }
        cur = dri_objc_parent(tree, count, cur);
    }
    *out_x = x;
    *out_y = y;
    return 1;
}

/* Iterative zero-recursion depth-bounded hit test (topmost later sibling wins). */
int32_t dri_objc_find(
    const dri_object_t *tree,
    int32_t count,
    int32_t start_obj,
    int32_t max_depth,
    int32_t mx,
    int32_t my
) {
    if (!tree || count <= 0 || start_obj < 0 || start_obj >= count || max_depth < 0) {
        return -1;
    }
    if (tree[start_obj].ob_flags & DRI_OF_HIDETREE) {
        return -1;
    }
    int32_t base_x = 0;
    int32_t base_y = 0;
    if (!dri_objc_offset(tree, count, start_obj, &base_x, &base_y)) {
        return -1;
    }
    if (mx < base_x || my < base_y ||
        mx >= base_x + (int32_t)tree[start_obj].ob_w ||
        my >= base_y + (int32_t)tree[start_obj].ob_h) {
        return -1;
    }

    int32_t found = start_obj;
    int32_t parent = start_obj;
    int32_t parent_x = base_x;
    int32_t parent_y = base_y;

    for (int32_t depth = 1; depth <= max_depth; ++depth) {
        int32_t child = tree[parent].ob_head;
        if (child < 0 || child >= count) {
            break;
        }
        int32_t hit = -1;
        int32_t hit_x = 0;
        int32_t hit_y = 0;
        int32_t guard = 0;
        while (child >= 0 && child < count && child != parent && guard++ < count) {
            const dri_object_t *ob = &tree[child];
            if (!(ob->ob_flags & DRI_OF_HIDETREE)) {
                int32_t cx = parent_x + (int32_t)ob->ob_x;
                int32_t cy = parent_y + (int32_t)ob->ob_y;
                if (mx >= cx && my >= cy && mx < cx + (int32_t)ob->ob_w && my < cy + (int32_t)ob->ob_h) {
                    /* Later sibling sits visually on top in GEM object trees */
                    hit = child;
                    hit_x = cx;
                    hit_y = cy;
                }
            }
            if (child == tree[parent].ob_tail) {
                break;
            }
            child = ob->ob_next;
        }
        if (hit < 0) {
            break;
        }
        found = hit;
        parent = hit;
        parent_x = hit_x;
        parent_y = hit_y;
    }
    return found;
}

/* Balma App D p. 476 redraw_do(): OUTLINED -> (-3,-3,+6,+6); SHADOWED -> (0,0,+2,+2) */
int32_t dri_objc_dirty_bbox(
    const dri_object_t *tree,
    int32_t count,
    int32_t obj,
    dri_grect_t *out_rect
) {
    if (!tree || !out_rect || count <= 0 || obj < 0 || obj >= count) {
        return 0;
    }
    int32_t ox = 0;
    int32_t oy = 0;
    if (!dri_objc_offset(tree, count, obj, &ox, &oy)) {
        return 0;
    }
    int32_t dx = 0;
    int32_t dy = 0;
    int32_t dw = 0;
    int32_t dh = 0;
    uint16_t st = tree[obj].ob_state;
    if (st & DRI_OS_OUTLINED) {
        dx -= 3;
        dy -= 3;
        dw += 6;
        dh += 6;
    }
    if (st & DRI_OS_SHADOWED) {
        dw += 2;
        dh += 2;
    }
    out_rect->x = ox + dx;
    out_rect->y = oy + dy;
    out_rect->w = (int32_t)tree[obj].ob_w + dw;
    out_rect->h = (int32_t)tree[obj].ob_h + dh;
    return 1;
}

/* ---------------------------------------------------------------------------
 * 3. MFDB 16-Op Raster BitBlt Engine (Balma Ch 3 Table 3.16, pp. 220-237)
 * --------------------------------------------------------------------------- */

static inline uint32_t apply_rop16_rgb24(int32_t op, uint32_t s_argb, uint32_t d_argb) {
    uint32_t s = s_argb & 0x00FFFFFFu;
    uint32_t d = d_argb & 0x00FFFFFFu;
    uint32_t r = 0u;
    switch (op & 15) {
        case DRI_ALL_WHITE:  r = 0x00FFFFFFu; break;
        case DRI_S_AND_D:    r = s & d; break;
        case DRI_S_AND_NOTD: r = s & (~d); break;
        case DRI_S_ONLY:     r = s; break;
        case DRI_NOTS_AND_D: r = (~s) & d; break;
        case DRI_D_ONLY:     r = d; break;
        case DRI_S_XOR_D:    r = s ^ d; break;
        case DRI_S_OR_D:     r = s | d; break;
        case DRI_NOT_SORD:   r = ~(s | d); break;
        case DRI_NOT_SXORD:  r = ~(s ^ d); break;
        case DRI_NOT_D:      r = ~d; break;
        case DRI_S_OR_NOTD:  r = s | (~d); break;
        case DRI_NOT_S:      r = ~s; break;
        case DRI_NOTS_OR_D:  r = (~s) | d; break;
        case DRI_NOT_SANDD:  r = ~(s & d); break;
        case DRI_ALL_BLACK:  r = 0x00000000u; break;
        default:             r = s; break;
    }
    return 0xFF000000u | (r & 0x00FFFFFFu);
}

/* Overlap-safe 16-op BitBlt across ARGB32 Cairo buffers; returns count of non-zero
 * diff/changed pixels (enabling zero-extra-pass Slide X-Ray Diff telemetry).
 */
int64_t dri_vro_cpyfm_argb32(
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
) {
    if (!dst_pixels || copy_w <= 0 || copy_h <= 0 || dst_stride_px <= 0) {
        return -1;
    }
    int32_t op = logic_op & 15;
    int32_t needs_src = !(op == DRI_ALL_WHITE || op == DRI_ALL_BLACK || op == DRI_D_ONLY || op == DRI_NOT_D);
    if (needs_src && (!src_pixels || src_stride_px <= 0)) {
        return -1;
    }

    /* Clamp source/destination rectangle symmetrically (Atari ST portability rule, Ch 3 p. 231) */
    if (sx < 0) { dx -= sx; copy_w += sx; sx = 0; }
    if (sy < 0) { dy -= sy; copy_h += sy; sy = 0; }
    if (dx < 0) { sx -= dx; copy_w += dx; dx = 0; }
    if (dy < 0) { sy -= dy; copy_h += dy; dy = 0; }
    if (needs_src) {
        copy_w = i32_min(copy_w, src_w - sx);
        copy_h = i32_min(copy_h, src_h - sy);
    }
    copy_w = i32_min(copy_w, dst_w - dx);
    copy_h = i32_min(copy_h, dst_h - dy);
    if (copy_w <= 0 || copy_h <= 0) {
        return 0;
    }

    /* Safe scan order when src and dst alias (screen-to-screen scroll blit, Ch 3 p. 231) */
    int32_t same_buf = (needs_src && (const void *)src_pixels == (const void *)dst_pixels);
    int32_t y_rev = (same_buf && dy > sy);
    int32_t x_rev = (same_buf && dy == sy && dx > sx);

    int64_t changed = 0;
    for (int32_t row = 0; row < copy_h; ++row) {
        int32_t yr = y_rev ? (copy_h - 1 - row) : row;
        uint32_t *drow = dst_pixels + (size_t)(dy + yr) * (size_t)dst_stride_px + dx;
        const uint32_t *srow = needs_src
            ? (src_pixels + (size_t)(sy + yr) * (size_t)src_stride_px + sx)
            : NULL;

        if (op == DRI_S_ONLY && !same_buf) {
            for (int32_t col = 0; col < copy_w; ++col) {
                uint32_t nv = srow[col];
                if (drow[col] != nv) {
                    changed += 1;
                }
                drow[col] = nv;
            }
            continue;
        }
        if (op == DRI_S_XOR_D) {
            for (int32_t step = 0; step < copy_w; ++step) {
                int32_t col = x_rev ? (copy_w - 1 - step) : step;
                uint32_t xr = (srow[col] ^ drow[col]) & 0x00FFFFFFu;
                if (xr != 0u) {
                    changed += 1;
                }
                drow[col] = 0xFF000000u | xr;
            }
            continue;
        }
        for (int32_t step = 0; step < copy_w; ++step) {
            int32_t col = x_rev ? (copy_w - 1 - step) : step;
            uint32_t sv = needs_src ? srow[col] : 0u;
            uint32_t dv = drow[col];
            uint32_t nv = apply_rop16_rgb24(op, sv, dv);
            if (nv != dv) {
                changed += 1;
            }
            drow[col] = nv;
        }
    }
    return changed;
}

/* Balma Ch 3 p. 232 vrt_cpyfm: 1-bit monochrome MFDB -> ARGB32 color expansion */
int64_t dri_vrt_cpyfm_mono1_to_argb32(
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
) {
    if (!src_words || !dst_pixels || src_wdwidth <= 0 || src_h <= 0 || dst_stride_px <= 0) {
        return -1;
    }
    int32_t src_w = src_wdwidth * 16;
    if (sx < 0) { dx -= sx; copy_w += sx; sx = 0; }
    if (sy < 0) { dy -= sy; copy_h += sy; sy = 0; }
    if (dx < 0) { sx -= dx; copy_w += dx; dx = 0; }
    if (dy < 0) { sy -= dy; copy_h += dy; dy = 0; }
    copy_w = i32_min(copy_w, i32_min(src_w - sx, dst_w - dx));
    copy_h = i32_min(copy_h, i32_min(src_h - sy, dst_h - dy));
    if (copy_w <= 0 || copy_h <= 0) {
        return 0;
    }

    int64_t written = 0;
    for (int32_t row = 0; row < copy_h; ++row) {
        const uint16_t *srow = src_words + (size_t)(sy + row) * (size_t)src_wdwidth;
        uint32_t *drow = dst_pixels + (size_t)(dy + row) * (size_t)dst_stride_px + dx;
        for (int32_t col = 0; col < copy_w; ++col) {
            int32_t px = sx + col;
            uint16_t word = srow[px >> 4];
            uint32_t bit = (uint32_t)((word >> (15 - (px & 15))) & 1u);
            if (wr_mode == DRI_MD_REPLACE) {
                drow[col] = bit ? fg_argb : bg_argb;
                written += 1;
            } else if (wr_mode == DRI_MD_TRANS) {
                if (bit) {
                    drow[col] = fg_argb;
                    written += 1;
                }
            } else if (wr_mode == DRI_MD_XOR) {
                if (bit) {
                    drow[col] = 0xFF000000u | ((drow[col] ^ fg_argb) & 0x00FFFFFFu);
                    written += 1;
                }
            } else if (wr_mode == DRI_MD_ERASE) {
                if (!bit) {
                    drow[col] = fg_argb;
                    written += 1;
                }
            }
        }
    }
    return written;
}

/* Balma Ch 3 p. 226 & 232 vr_trnfm: plane-sequential standard format -> packed pixel indices */
int32_t dri_vr_trnfm_plane_to_packed(
    const uint16_t *src_planes,
    int32_t wdwidth,
    int32_t height,
    int32_t nplanes,
    uint8_t *dst_packed
) {
    if (!src_planes || !dst_packed || wdwidth <= 0 || height <= 0 || nplanes <= 0 || nplanes > 8) {
        return -1;
    }
    size_t plane_words = (size_t)wdwidth * (size_t)height;
    int32_t width = wdwidth * 16;
    for (int32_t y = 0; y < height; ++y) {
        uint8_t *out_row = dst_packed + (size_t)y * (size_t)width;
        for (int32_t w = 0; w < wdwidth; ++w) {
            size_t row_off = (size_t)y * (size_t)wdwidth + (size_t)w;
            for (int32_t b = 0; b < 16; ++b) {
                uint8_t idx = 0u;
                int32_t shift = 15 - b;
                for (int32_t p = 0; p < nplanes; ++p) {
                    uint16_t word = src_planes[(size_t)p * plane_words + row_off];
                    if ((word >> shift) & 1u) {
                        idx |= (uint8_t)(1u << p);
                    }
                }
                out_row[w * 16 + b] = idx;
            }
        }
    }
    return width * height;
}

/* ---------------------------------------------------------------------------
 * 4. Virtual Workstation Attribute Deduplicator & World->RC Batch Transform
 * --------------------------------------------------------------------------- */

void dri_vdi_attr_init(dri_vdi_attr_state_t *st) {
    if (!st) {
        return;
    }
    uint8_t *p = (uint8_t *)st;
    for (size_t i = 0u; i < sizeof(*st); ++i) {
        p[i] = 0u;
    }
    st->magic = DRI_VDI_OPT_MAGIC;
}

int32_t dri_vdi_attr_should_emit(
    dri_vdi_attr_state_t *st,
    int32_t attr_key,
    int32_t v0,
    int32_t v1,
    int32_t v2,
    int32_t v3,
    int32_t v4
) {
    if (!st || st->magic != DRI_VDI_OPT_MAGIC || attr_key < 1 || attr_key > 17) {
        return 1;
    }
    uint32_t bit = 1u << (uint32_t)attr_key;
    int32_t have = (st->valid_mask & bit) != 0u;
    int32_t same = 0;
    st->total_queries += 1u;

    switch (attr_key) {
        case DRI_ATTR_WR_MODE:
            same = have && (st->wr_mode == v0);
            st->wr_mode = v0;
            break;
        case DRI_ATTR_LINE_TYPE:
            same = have && (st->line_type == v0);
            st->line_type = v0;
            break;
        case DRI_ATTR_LINE_WIDTH:
            same = have && (st->line_width == v0);
            st->line_width = v0;
            break;
        case DRI_ATTR_LINE_COLOR:
            same = have && (st->line_color == v0);
            st->line_color = v0;
            break;
        case DRI_ATTR_LINE_ENDS:
            same = have && (st->line_ends_a == v0 && st->line_ends_b == v1);
            st->line_ends_a = v0; st->line_ends_b = v1;
            break;
        case DRI_ATTR_FILL_INTERIOR:
            same = have && (st->fill_interior == v0);
            st->fill_interior = v0;
            break;
        case DRI_ATTR_FILL_STYLE:
            same = have && (st->fill_style == v0);
            st->fill_style = v0;
            break;
        case DRI_ATTR_FILL_COLOR:
            same = have && (st->fill_color == v0);
            st->fill_color = v0;
            break;
        case DRI_ATTR_FILL_PERIM:
            same = have && (st->fill_perim == v0);
            st->fill_perim = v0;
            break;
        case DRI_ATTR_TEXT_FONT:
            same = have && (st->text_font == v0);
            st->text_font = v0;
            break;
        case DRI_ATTR_TEXT_POINT:
            same = have && (st->text_point == v0);
            st->text_point = v0;
            break;
        case DRI_ATTR_TEXT_COLOR:
            same = have && (st->text_color == v0);
            st->text_color = v0;
            break;
        case DRI_ATTR_TEXT_EFFECTS:
            same = have && (st->text_effects == v0);
            st->text_effects = v0;
            break;
        case DRI_ATTR_TEXT_ALIGN:
            same = have && (st->text_halign == v0 && st->text_valign == v1);
            st->text_halign = v0; st->text_valign = v1;
            break;
        case DRI_ATTR_TEXT_ROT:
            same = have && (st->text_rot == v0);
            st->text_rot = v0;
            break;
        case DRI_ATTR_CLIP_STATE:
            same = have && (st->clip_flag == v0 && st->clip_x0 == v1 &&
                            st->clip_y0 == v2 && st->clip_x1 == v3 && st->clip_y1 == v4);
            st->clip_flag = v0; st->clip_x0 = v1; st->clip_y0 = v2;
            st->clip_x1 = v3; st->clip_y1 = v4;
            break;
        case DRI_ATTR_RGB_OVERRIDE:
            same = have && (st->rgb_r == v0 && st->rgb_g == v1 && st->rgb_b == v2);
            st->rgb_r = v0; st->rgb_g = v1; st->rgb_b = v2;
            break;
        default:
            return 1;
    }

    st->valid_mask |= bit;
    if (same) {
        st->skipped_redundant += 1u;
        return 0;
    }
    return 1;
}

/* Single-pass World -> RC coordinate transform preserving physical aspect ratio
 * using work_out[3]/work_out[4] pixel microns (Balma Ch 3 p. 137-138, Ch 6 p. 360).
 */
int32_t dri_world_to_rc_batch(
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
) {
    if (!in_xy || !out_xy || n_points <= 0 || rc_w <= 0 || rc_h <= 0) {
        return 0;
    }
    double span_x = (double)(wx1 - wx0);
    double span_y = (double)(wy1 - wy0);
    if (span_x == 0.0) { span_x = 1.0; }
    if (span_y == 0.0) { span_y = 1.0; }
    double abs_sx = span_x < 0.0 ? -span_x : span_x;
    double abs_sy = span_y < 0.0 ? -span_y : span_y;

    double px_w = (x_micron > 0) ? (double)x_micron : 1.0;
    double px_h = (y_micron > 0) ? (double)y_micron : 1.0;
    double phys_w = (double)rc_w * px_w;
    double phys_h = (double)rc_h * px_h;
    double scale_phys = (phys_w / abs_sx < phys_h / abs_sy) ? (phys_w / abs_sx) : (phys_h / abs_sy);
    double scale_x = scale_phys / px_w;
    double scale_y = scale_phys / px_h;

    double used_w = abs_sx * scale_x;
    double used_h = abs_sy * scale_y;
    double off_x = (double)rc_x + ((double)rc_w - used_w) * 0.5;
    double off_y = (double)rc_y + ((double)rc_h - used_h) * 0.5;
    double min_x = (wx0 < wx1) ? (double)wx0 : (double)wx1;
    double min_y = (wy0 < wy1) ? (double)wy0 : (double)wy1;

    for (int32_t i = 0; i < n_points; ++i) {
        double ux = ((double)in_xy[2 * i] - min_x) * scale_x;
        double uy = ((double)in_xy[2 * i + 1] - min_y) * scale_y;
        int32_t rx = (int32_t)(off_x + ux + 0.5);
        int32_t ry = y_down
            ? (int32_t)(off_y + uy + 0.5)
            : (int32_t)((double)rc_y + (double)rc_h - (off_y - (double)rc_y + uy) + 0.5);
        out_xy[2 * i] = rx;
        out_xy[2 * i + 1] = ry;
    }
    return n_points;
}
