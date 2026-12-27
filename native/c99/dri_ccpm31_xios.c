#include "dri_ccpm31_xios.h"

#include <string.h>

static uint8_t _promote_vc_in_zorder(dri_win_mgr_t *wm, uint8_t vc) {
    uint32_t pos = 0u;
    uint32_t i;
    for (i = 0u; i < wm->nvc; ++i) {
        if (wm->priority[i] == vc) {
            pos = i;
            break;
        }
    }
    for (i = pos; i + 1u < wm->nvc; ++i) {
        wm->priority[i] = wm->priority[i + 1u];
    }
    wm->priority[wm->nvc - 1u] = vc;
    return vc;
}

static void _ser_update_rx_handshake(dri_ser_port_t *p) {
    if (p->rx_count >= DRI_CCPM31_SER_HI_WATER) {
        if ((p->rx_proto & DRI_SER_PROTO_DTR) != 0u) {
            p->dtr_out = 0u;
        }
        if ((p->rx_proto & DRI_SER_PROTO_RTS) != 0u) {
            p->rts_out = 0u;
        }
        if (((p->rx_proto & DRI_SER_PROTO_XON) != 0u) && p->xoff_sent == 0u) {
            p->xoff_sent = 1u;
            p->xoff_emitted += 1u;
        }
    } else if (p->rx_count == 0u) {
        if ((p->rx_proto & DRI_SER_PROTO_DTR) != 0u) {
            p->dtr_out = 1u;
        }
        if ((p->rx_proto & DRI_SER_PROTO_RTS) != 0u) {
            p->rts_out = 1u;
        }
        if (((p->rx_proto & DRI_SER_PROTO_XON) != 0u) && p->xoff_sent != 0u) {
            p->xoff_sent = 0u;
            p->xon_emitted += 1u;
        }
    }
}

void dri_ccpm31_init(dri_ccpm31_ctx_t *ctx, uint8_t ticks_per_sec, uint8_t npcns, uint8_t mbcbp) {
    uint32_t i;
    if (!ctx) {
        return;
    }
    memset(ctx, 0, sizeof(*ctx));

    /* Window Manager defaults (4007-1010 Tables 1-2 & 1-3) */
    ctx->wm.im_here = (uint8_t)DRI_WM_RESIDENT_IDLE_VAL;
    ctx->wm.nvc = (uint8_t)DRI_CCPM31_MAX_VCS;
    for (i = 0u; i < DRI_CCPM31_MAX_VCS; ++i) {
        dri_vc_win_t *w = &ctx->wm.vcs[i];
        w->vc_num = (uint8_t)i;
        w->vc_bit = (uint8_t)(1u << i);
        w->top = 0u;
        w->left = 0u;
        w->bot = (uint8_t)(DRI_CCPM31_CRT_ROWS - 1u);
        w->right = (uint8_t)(DRI_CCPM31_CRT_COLS - 1u);
        w->old_top = w->top;
        w->old_left = w->left;
        w->old_bot = w->bot;
        w->old_right = w->right;
        w->is_full = 1u;
        w->wrap_col = (uint8_t)(DRI_CCPM31_CRT_COLS - 1u);
        w->display_mode = 0u;
        w->attrib = 0x07u;
        w->mx_owner_pid = -1;
        /* Back-to-front: VC0 starts on top (index nvc-1) */
        ctx->wm.priority[DRI_CCPM31_MAX_VCS - 1u - i] = (uint8_t)i;
    }
    memset(ctx->wm.statline_chars, ' ', DRI_CCPM31_CRT_COLS);
    memset(ctx->wm.statline_attrs, 0x07, DRI_CCPM31_CRT_COLS);

    /* Queue-driven Serial Ports 0 (0x03F8) & 1 (0x02F8) */
    for (i = 0u; i < DRI_SER_PORTS; ++i) {
        dri_ser_port_t *sp = &ctx->serial[i];
        sp->io_base = (i == 0u) ? 0x03F8u : 0x02F8u;
        sp->rx_proto = 0x00u; /* Default receive: <none> (4007-1010 p. 2-4) */
        sp->tx_proto = (uint8_t)(DRI_SER_PROTO_DTR | DRI_SER_PROTO_XON); /* Default TX: 0x05 */
        sp->mx_owner_pid = -1;
        sp->dtr_out = 1u;
        sp->rts_out = 1u;
        sp->dsr_in = 1u;
        sp->cts_in = 1u;
    }

    /* 8087 default: present=1 (configurable), idle owner=-1 */
    ctx->ndp.present = 1u;
    ctx->ndp.owner_pid = -1;

    /* Shared-Code default budget 1024 KiB */
    ctx->shared_budget_kb = 1024u;

    /* TICK / CLOCK.RSP */
    ctx->ticks_per_sec = (ticks_per_sec == 50u) ? 50u : 60u;
    ctx->npcns = (npcns == 0u) ? 1u : npcns;

    /* Separate DIRBCB & DATBCB pools */
    ctx->mbcbp = (mbcbp == 0u) ? 4u : mbcbp;
    for (i = 0u; i < DRI_DIRBCB_SLOTS; ++i) {
        ctx->dir_bcbs[i].drv = 0xFFu;
        ctx->dir_bcbs[i].is_dir = 1u;
        ctx->dir_bcbs[i].owner_pid = -1;
    }
    for (i = 0u; i < DRI_DATBCB_SLOTS; ++i) {
        ctx->dat_bcbs[i].drv = 0xFFu;
        ctx->dat_bcbs[i].is_dir = 0u;
        ctx->dat_bcbs[i].owner_pid = -1;
    }
}

uint8_t dri_xios_top_vc(const dri_ccpm31_ctx_t *ctx) {
    if (!ctx || ctx->wm.nvc == 0u) {
        return 0u;
    }
    return ctx->wm.priority[ctx->wm.nvc - 1u];
}

uint32_t dri_ccpm31_pack_ctl_reg(const dri_ccpm31_ctx_t *ctx) {
    uint32_t reg = 0u;
    uint8_t top_vc;
    uint32_t owner_field;
    if (!ctx) {
        return 0u;
    }
    top_vc = dri_xios_top_vc(ctx);
    reg |= (((uint32_t)ctx->wm.im_here) << DRI_REG_CCPM31_CTL_WM_IM_HERE_SHIFT) &
           DRI_REG_CCPM31_CTL_WM_IM_HERE_MASK;
    if (ctx->wm.vcs[top_vc].gfx_mode != 0u) {
        reg |= DRI_REG_CCPM31_CTL_GFX_FG_LOCK_MASK;
    }
    if (ctx->door_flag != 0u) {
        reg |= DRI_REG_CCPM31_CTL_DOOR_OPEN_FLAG_MASK;
    }
    if (ctx->ndp.present != 0u) {
        reg |= DRI_REG_CCPM31_CTL_NDP_PRESENT_MASK;
    }
    if (ctx->ndp.irq_masked != 0u) {
        reg |= DRI_REG_CCPM31_CTL_NDP_IRQ_MASKED_MASK;
    }
    reg |= (((uint32_t)ctx->serial[0].rx_proto) << DRI_REG_CCPM31_CTL_SER0_RX_PROTO_SHIFT) &
           DRI_REG_CCPM31_CTL_SER0_RX_PROTO_MASK;
    reg |= (((uint32_t)ctx->serial[0].tx_proto) << DRI_REG_CCPM31_CTL_SER0_TX_PROTO_SHIFT) &
           DRI_REG_CCPM31_CTL_SER0_TX_PROTO_MASK;
    reg |= (((uint32_t)ctx->serial[1].rx_proto) << DRI_REG_CCPM31_CTL_SER1_RX_PROTO_SHIFT) &
           DRI_REG_CCPM31_CTL_SER1_RX_PROTO_MASK;
    reg |= (((uint32_t)ctx->serial[1].tx_proto) << DRI_REG_CCPM31_CTL_SER1_TX_PROTO_SHIFT) &
           DRI_REG_CCPM31_CTL_SER1_TX_PROTO_MASK;
    owner_field = (ctx->ndp.owner_pid < 0) ? 0xFFu : ((uint32_t)ctx->ndp.owner_pid & 0xFFu);
    reg |= (owner_field << DRI_REG_CCPM31_CTL_NDP_OWNER_PID_SHIFT) &
           DRI_REG_CCPM31_CTL_NDP_OWNER_PID_MASK;
    return reg;
}

/* =========================================================================
 * Pillar C1: Method-3 XIOS Window Compositor, ESC ! Firewall, & GSX Interlock
 * ========================================================================= */

int32_t dri_xios_wm_lock_sem(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t pid) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || pid < 0) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u && w->mx_owner_pid != pid) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->mx_locked = 1u;
    w->mx_owner_pid = pid;
    return DRI_OK;
}

int32_t dri_xios_wm_unlock_sem(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t pid) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || pid < 0) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked == 0u || w->mx_owner_pid != pid) {
        return DRI_ERR_UNOWNED_MX;
    }
    w->mx_locked = 0u;
    w->mx_owner_pid = -1;
    return DRI_OK;
}

int32_t dri_xios_wm_sync(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t caller_pid) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u && w->mx_owner_pid != caller_pid) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->needs_sync = 0u;
    w->sync_count += 1u;
    return DRI_OK;
}

int32_t dri_xios_io_switch(dri_ccpm31_ctx_t *ctx, uint8_t vc) {
    uint8_t top_vc;
    if (!ctx || vc >= ctx->wm.nvc) {
        return DRI_ERR_INVALID;
    }
    top_vc = dri_xios_top_vc(ctx);
    if (vc == top_vc) {
        /* 4007-1010 Table 1-4: if already on top, sync VC buffer with physical console */
        if (ctx->wm.vcs[vc].mx_locked != 0u) {
            return DRI_ERR_WIN_SEM_BUSY;
        }
        ctx->wm.vcs[vc].needs_sync = 0u;
        ctx->wm.vcs[vc].sync_count += 1u;
        return DRI_OK;
    }
    /* System Guide App. B: foreground graphics mode forbids screen switching */
    if (ctx->wm.vcs[top_vc].gfx_mode != 0u) {
        return DRI_ERR_GFX_SWITCH_LOCKED;
    }
    if (ctx->wm.vcs[vc].mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    _promote_vc_in_zorder(&ctx->wm, vc);
    if (ctx->wm.vcs[vc].gfx_wait_fg != 0u) {
        ctx->wm.vcs[vc].gfx_wait_fg = 0u;
        ctx->wm.vcs[vc].gfx_mode = 1u;
    }
    return DRI_OK;
}

int32_t dri_xios_io_im_here(dri_ccpm31_ctx_t *ctx, uint8_t cl_state, uint8_t dl_vc) {
    if (!ctx || cl_state > 3u) {
        return DRI_ERR_INVALID;
    }
    if (dl_vc != 0xFFu) {
        int32_t sw = dri_xios_io_switch(ctx, dl_vc);
        if (sw != DRI_OK) {
            return sw;
        }
    }
    if (cl_state <= 2u) {
        ctx->wm.im_here = cl_state;
    }
    return DRI_OK;
}

int32_t dri_xios_io_new_window(dri_ccpm31_ctx_t *ctx, uint8_t vc,
                               uint8_t top, uint8_t left, uint8_t bot, uint8_t right) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc) {
        return DRI_ERR_INVALID;
    }
    if (top > bot || left > right ||
        bot >= DRI_CCPM31_CRT_ROWS || right >= DRI_CCPM31_CRT_COLS) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->old_top = w->top;
    w->old_left = w->left;
    w->old_bot = w->bot;
    w->old_right = w->right;
    w->top = top;
    w->left = left;
    w->bot = bot;
    w->right = right;
    w->is_full = (top == 0u && left == 0u &&
                  bot == (uint8_t)(DRI_CCPM31_CRT_ROWS - 1u) &&
                  right == (uint8_t)(DRI_CCPM31_CRT_COLS - 1u)) ? 1u : 0u;
    w->needs_sync = (w->is_full != 0u && w->display_mode == 0u && dri_xios_top_vc(ctx) == vc) ? 1u : 0u;
    w->redraw_count += 1u;
    return DRI_OK;
}

int32_t dri_xios_io_cursor_view(dri_ccpm31_ctx_t *ctx, uint8_t vc,
                                uint8_t track_mode, uint8_t view_row, uint8_t view_col) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || track_mode > 1u ||
        view_row >= DRI_CCPM31_CRT_ROWS || view_col >= DRI_CCPM31_CRT_COLS) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->track_mode = track_mode;
    w->view_row = view_row;
    w->view_col = view_col;
    return DRI_OK;
}

int32_t dri_xios_io_wrap_column(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t wrap_col) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || wrap_col >= DRI_CCPM31_CRT_COLS) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->wrap_col = wrap_col;
    return DRI_OK;
}

int32_t dri_xios_io_full(dri_ccpm31_ctx_t *ctx, uint8_t vc) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    if (w->is_full != 0u) {
        uint8_t nt = w->old_top;
        uint8_t nl = w->old_left;
        uint8_t nb = w->old_bot;
        uint8_t nr = w->old_right;
        if (nt == 0u && nl == 0u &&
            nb == (uint8_t)(DRI_CCPM31_CRT_ROWS - 1u) &&
            nr == (uint8_t)(DRI_CCPM31_CRT_COLS - 1u)) {
            nt = 2u; nl = 4u; nb = 21u; nr = 75u;
        }
        w->old_top = w->top;
        w->old_left = w->left;
        w->old_bot = w->bot;
        w->old_right = w->right;
        w->top = nt; w->left = nl; w->bot = nb; w->right = nr;
        w->is_full = 0u;
    } else {
        w->old_top = w->top;
        w->old_left = w->left;
        w->old_bot = w->bot;
        w->old_right = w->right;
        w->top = 0u;
        w->left = 0u;
        w->bot = (uint8_t)(DRI_CCPM31_CRT_ROWS - 1u);
        w->right = (uint8_t)(DRI_CCPM31_CRT_COLS - 1u);
        w->is_full = 1u;
    }
    w->redraw_count += 1u;
    return DRI_OK;
}

int32_t dri_xios_io_display(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t display_mode) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || display_mode > 1u) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (w->mx_locked != 0u) {
        return DRI_ERR_WIN_SEM_BUSY;
    }
    w->display_mode = display_mode;
    return DRI_OK;
}

int32_t dri_xios_io_nstatline(dri_ccpm31_ctx_t *ctx, const uint8_t *chars,
                              const uint8_t *attrs, uint8_t len) {
    uint8_t top_vc;
    uint8_t copy_len;
    if (!ctx || !chars) {
        return DRI_ERR_INVALID;
    }
    top_vc = dri_xios_top_vc(ctx);
    /* System Guide App. B: suppress status line when foreground console is in graphics mode */
    if (ctx->wm.vcs[top_vc].gfx_mode != 0u) {
        ctx->wm.statline_suppressed_gfx += 1u;
        return DRI_OK;
    }
    copy_len = (len > DRI_CCPM31_CRT_COLS) ? (uint8_t)DRI_CCPM31_CRT_COLS : len;
    memset(ctx->wm.statline_chars, ' ', DRI_CCPM31_CRT_COLS);
    memset(ctx->wm.statline_attrs, 0x07, DRI_CCPM31_CRT_COLS);
    if (copy_len > 0u) {
        memcpy(ctx->wm.statline_chars, chars, copy_len);
        if (attrs != NULL) {
            memcpy(ctx->wm.statline_attrs, attrs, copy_len);
        }
    }
    ctx->wm.statline_updates += 1u;
    return DRI_OK;
}

int32_t dri_xios_io_screen(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t gfx_mode) {
    dri_vc_win_t *w;
    if (!ctx || vc >= ctx->wm.nvc || gfx_mode > 1u) {
        return DRI_ERR_INVALID;
    }
    w = &ctx->wm.vcs[vc];
    if (gfx_mode == 0u) {
        w->gfx_mode = 0u;
        w->gfx_wait_fg = 0u;
        return DRI_OK;
    }
    /* System Guide App. B: background VC requesting graphics blocks on foreground flag */
    if (dri_xios_top_vc(ctx) != vc) {
        w->gfx_wait_fg = 1u;
        return 1; /* Positive 1 = blocked waiting for foreground switch */
    }
    w->gfx_mode = 1u;
    w->gfx_wait_fg = 0u;
    return DRI_OK;
}

int32_t dri_xios_exec_escape(dri_ccpm31_ctx_t *ctx, const uint8_t seq[10]) {
    uint8_t al, bl, bh, cl, ch, dl, dh;
    if (!ctx || !seq) {
        return DRI_ERR_INVALID;
    }
    if (seq[0] != 0x1Bu || seq[1] != (uint8_t)'!') {
        ctx->wm.esc_denied_count += 1u;
        return DRI_ERR_XIOS_ESC_DENIED;
    }
    /* 4007-1010 Sec. 1.4: ESC ! al ah bl bh cl ch dl dh */
    al = seq[2];
    bl = seq[4];
    bh = seq[5];
    cl = seq[6];
    ch = seq[7];
    dl = seq[8];
    dh = seq[9];

    switch (al) {
        case DRI_XIOS_FN_SWITCH:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_switch(ctx, dl);
        case DRI_XIOS_FN_STATLINE:
        case DRI_XIOS_FN_NSTATLINE: {
            uint8_t tag[16];
            uint8_t attr[16];
            memset(tag, (al == DRI_XIOS_FN_STATLINE) ? 'S' : 'N', sizeof(tag));
            memset(attr, (al == DRI_XIOS_FN_STATLINE) ? 0x07 : 0x70, sizeof(attr));
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_nstatline(ctx, tag, attr, (uint8_t)sizeof(tag));
        }
        case DRI_XIOS_FN_IM_HERE:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_im_here(ctx, cl, dl);
        case DRI_XIOS_FN_NEW_WINDOW:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_new_window(ctx, dl, ch, cl, bh, bl);
        case DRI_XIOS_FN_CURSOR_VIEW:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_cursor_view(ctx, dl, dh, ch, cl);
        case DRI_XIOS_FN_WRAP_COL:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_wrap_column(ctx, dl, cl);
        case DRI_XIOS_FN_FULL:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_full(ctx, dl);
        case DRI_XIOS_FN_DISPLAY:
            ctx->wm.esc_allowed_count += 1u;
            return dri_xios_io_display(ctx, dl, cl);
        default:
            /* Strict allowlist rejects raw disk/BIOS codes (e.g., IO_WRITE=11, INT13=36) */
            ctx->wm.esc_denied_count += 1u;
            return DRI_ERR_XIOS_ESC_DENIED;
    }
}

/* =========================================================================
 * Pillar C1: Queue-Driven Serial Communications (SerIn/SerOut/MXSer)
 * ========================================================================= */

int32_t dri_ser_acquire_mx(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid) {
    dri_ser_port_t *p;
    if (!ctx || port >= DRI_SER_PORTS || pid < 0) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->mx_owner_pid >= 0 && p->mx_owner_pid != pid) {
        return DRI_ERR_SER_MX_UNOWNED;
    }
    p->mx_owner_pid = pid;
    return DRI_OK;
}

int32_t dri_ser_release_mx(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid) {
    dri_ser_port_t *p;
    if (!ctx || port >= DRI_SER_PORTS || pid < 0) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->mx_owner_pid != pid) {
        return DRI_ERR_UNOWNED_MX;
    }
    p->mx_owner_pid = -1;
    return DRI_OK;
}

int32_t dri_ser_isr_rx_byte(dri_ccpm31_ctx_t *ctx, uint8_t port, uint8_t byte_val) {
    dri_ser_port_t *p;
    if (!ctx || port >= DRI_SER_PORTS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->rx_count >= DRI_SER_RING_CAP) {
        p->rx_overruns += 1u;
        return DRI_ERR_RING_FULL;
    }
    p->rx_ring[p->rx_tail] = byte_val;
    p->rx_tail = (uint8_t)((p->rx_tail + 1u) % DRI_SER_RING_CAP);
    p->rx_count += 1u;
    _ser_update_rx_handshake(p);
    return DRI_OK;
}

int32_t dri_ser_input_rsp_step(dri_ccpm31_ctx_t *ctx, uint8_t port) {
    dri_ser_port_t *p;
    dri_ser_msg_t *slot;
    uint8_t take;
    uint8_t i;
    if (!ctx || port >= DRI_SER_PORTS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->rx_count == 0u) {
        _ser_update_rx_handshake(p);
        return DRI_ERR_RING_EMPTY;
    }
    if (p->in_count >= DRI_SER_IN_Q_CAP) {
        return DRI_ERR_RING_FULL;
    }
    take = (p->rx_count > DRI_SER_DATA_MAX) ? (uint8_t)DRI_SER_DATA_MAX : p->rx_count;
    slot = &p->ser_in[p->in_tail];
    memset(slot, 0, sizeof(*slot));
    slot->count = take;
    for (i = 0u; i < take; ++i) {
        slot->data[i] = p->rx_ring[p->rx_head];
        p->rx_head = (uint8_t)((p->rx_head + 1u) % DRI_SER_RING_CAP);
        p->rx_count -= 1u;
    }
    p->in_tail = (uint8_t)((p->in_tail + 1u) % DRI_SER_IN_Q_CAP);
    p->in_count += 1u;
    _ser_update_rx_handshake(p);
    return (int32_t)take;
}

int32_t dri_ser_read_in_msg(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid,
                            dri_ser_msg_t *out_msg) {
    dri_ser_port_t *p;
    if (!ctx || port >= DRI_SER_PORTS || !out_msg) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->mx_owner_pid != pid) {
        return DRI_ERR_SER_MX_UNOWNED;
    }
    if (p->in_count == 0u) {
        return DRI_ERR_RING_EMPTY;
    }
    *out_msg = p->ser_in[p->in_head];
    p->in_head = (uint8_t)((p->in_head + 1u) % DRI_SER_IN_Q_CAP);
    p->in_count -= 1u;
    return DRI_OK;
}

int32_t dri_ser_write_out_msg(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid,
                              const uint8_t raw17[DRI_SER_MSG_BYTES]) {
    dri_ser_port_t *p;
    dri_ser_msg_t *slot;
    uint8_t cmd;
    if (!ctx || port >= DRI_SER_PORTS || !raw17) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->mx_owner_pid != pid) {
        return DRI_ERR_SER_MX_UNOWNED;
    }
    cmd = raw17[0];
    if (cmd == 0xFEu || cmd == 0xFFu) {
        uint8_t proto = raw17[1];
        if (proto > 0x07u) {
            return DRI_ERR_SER_PROTO_INVALID;
        }
        if (cmd == 0xFEu) {
            p->rx_proto = proto;
            _ser_update_rx_handshake(p);
        } else {
            p->tx_proto = proto;
        }
        return DRI_OK;
    }
    if (cmd == 0u || cmd > DRI_SER_DATA_MAX) {
        return DRI_ERR_INVALID;
    }
    if (p->out_count >= DRI_SER_OUT_Q_CAP) {
        return DRI_ERR_RING_FULL;
    }
    slot = &p->ser_out[p->out_tail];
    slot->count = cmd;
    memcpy(slot->data, &raw17[1], DRI_SER_DATA_MAX);
    p->out_tail = (uint8_t)((p->out_tail + 1u) % DRI_SER_OUT_Q_CAP);
    p->out_count += 1u;
    return DRI_OK;
}

int32_t dri_ser_set_modem_lines(dri_ccpm31_ctx_t *ctx, uint8_t port,
                                uint8_t dsr_in, uint8_t cts_in, uint8_t peer_xoff) {
    dri_ser_port_t *p;
    if (!ctx || port >= DRI_SER_PORTS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    p->dsr_in = dsr_in ? 1u : 0u;
    p->cts_in = cts_in ? 1u : 0u;
    p->peer_xoff = peer_xoff ? 1u : 0u;
    return DRI_OK;
}

int32_t dri_ser_output_rsp_step(dri_ccpm31_ctx_t *ctx, uint8_t port) {
    dri_ser_port_t *p;
    uint8_t n;
    if (!ctx || port >= DRI_SER_PORTS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->serial[port];
    if (p->out_count == 0u) {
        return DRI_ERR_RING_EMPTY;
    }
    if (((p->tx_proto & DRI_SER_PROTO_DTR) != 0u && p->dsr_in == 0u) ||
        ((p->tx_proto & DRI_SER_PROTO_RTS) != 0u && p->cts_in == 0u) ||
        ((p->tx_proto & DRI_SER_PROTO_XON) != 0u && p->peer_xoff != 0u)) {
        p->tx_stalls += 1u;
        return 0; /* Handshake hold: zero bytes dropped */
    }
    n = p->ser_out[p->out_head].count;
    p->out_head = (uint8_t)((p->out_head + 1u) % DRI_SER_OUT_Q_CAP);
    p->out_count -= 1u;
    p->tx_bytes_sent += n;
    return (int32_t)n;
}

/* =========================================================================
 * Pillar C2: Asynchronous 8087 Ownership + Fixed in_8087 + Shared-Code LRU
 * ========================================================================= */

void dri_ndp_set_present(dri_ccpm31_ctx_t *ctx, uint8_t present) {
    if (!ctx) {
        return;
    }
    ctx->ndp.present = present ? 1u : 0u;
    if (!ctx->ndp.present) {
        ctx->ndp.owner_pid = -1;
    }
}

int32_t dri_ndp_assign_owner(dri_ccpm31_ctx_t *ctx, int32_t pid) {
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    if (!ctx->ndp.present) {
        return DRI_ERR_NDP_ABSENT;
    }
    ctx->ndp.owner_pid = pid;
    return DRI_OK;
}

int32_t dri_ndp_handle_exception(dri_ccpm31_ctx_t *ctx, uint16_t status_word,
                                 uint8_t sti_before_fldenv, uint8_t legacy_dri_bug_mode,
                                 int32_t *out_abort_pid) {
    if (out_abort_pid) {
        *out_abort_pid = -1;
    }
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    if (!ctx->ndp.present) {
        return DRI_ERR_NDP_ABSENT;
    }
    /* System Guide p. 3-18 / Prog Ref App. E Step 7: FLDENV MUST precede STI */
    if (sti_before_fldenv != 0u) {
        ctx->ndp.order_faults += 1u;
        return DRI_ERR_NDP_ORDER_FAULT;
    }
    ctx->ndp.irq_masked = 1u;
    ctx->ndp.last_status_word = status_word;
    ctx->ndp.exceptions_total += 1u;

    if (ctx->ndp.owner_pid < 0) {
        ctx->ndp.irq_masked = 0u;
        return DRI_OK;
    }

    if (legacy_dri_bug_mode != 0u) {
        /* Authentic 1984 Listing 3-3 / Listing E-1 bug: test ax, 0x3A; jnz end_87 */
        if ((status_word & (uint16_t)DRI_NDP_NONSEVERE_MASK) != 0u) {
            if ((status_word & (uint16_t)DRI_NDP_SEVERE_MASK) != 0u) {
                ctx->ndp.legacy_bug_swallows += 1u;
            }
            ctx->ndp.nonsevere_ignored += 1u;
            ctx->ndp.irq_masked = 0u;
            return DRI_OK;
        }
        if ((status_word & (uint16_t)DRI_NDP_SEVERE_MASK) != 0u) {
            if (out_abort_pid) {
                *out_abort_pid = ctx->ndp.owner_pid;
            }
            ctx->ndp.owner_pid = -1;
            ctx->ndp.severe_aborts += 1u;
            ctx->ndp.irq_masked = 0u;
            return DRI_ERR_NDP_SEVERE_ABORT;
        }
        ctx->ndp.nonsevere_ignored += 1u;
        ctx->ndp.irq_masked = 0u;
        return DRI_OK;
    }

    /* Fixed predicate: evaluate severe IE (0x01) | ZE (0x04) BEFORE sticky 0x3A bits */
    if ((status_word & (uint16_t)DRI_NDP_SEVERE_MASK) != 0u) {
        if (out_abort_pid) {
            *out_abort_pid = ctx->ndp.owner_pid;
        }
        ctx->ndp.owner_pid = -1;
        ctx->ndp.severe_aborts += 1u;
        ctx->ndp.irq_masked = 0u;
        return DRI_ERR_NDP_SEVERE_ABORT;
    }
    ctx->ndp.nonsevere_ignored += 1u;
    ctx->ndp.irq_masked = 0u;
    return DRI_OK;
}

int32_t dri_shared_code_evict_lru(dri_ccpm31_ctx_t *ctx, uint32_t *out_reclaimed_kb) {
    int32_t best = -1;
    uint32_t best_seq = 0xFFFFFFFFu;
    uint32_t i;
    if (out_reclaimed_kb) {
        *out_reclaimed_kb = 0u;
    }
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_SHARED_CODE_SLOTS; ++i) {
        const dri_shared_code_t *e = &ctx->shared_code[i];
        if (e->active != 0u && e->refcount == 0u && e->lru_seq < best_seq) {
            best_seq = e->lru_seq;
            best = (int32_t)i;
        }
    }
    if (best < 0) {
        return DRI_ERR_FULL;
    }
    if (out_reclaimed_kb) {
        *out_reclaimed_kb = ctx->shared_code[best].size_kb;
    }
    if (ctx->shared_used_kb >= ctx->shared_code[best].size_kb) {
        ctx->shared_used_kb -= ctx->shared_code[best].size_kb;
    } else {
        ctx->shared_used_kb = 0u;
    }
    memset(&ctx->shared_code[best], 0, sizeof(ctx->shared_code[best]));
    ctx->shared_evictions += 1u;
    return DRI_OK;
}

int32_t dri_shared_code_load(dri_ccpm31_ctx_t *ctx, uint32_t tag, uint8_t drive_id,
                             uint32_t size_kb, uint8_t g_type, uint8_t has_data_group,
                             uint8_t prog_flag_7f, uint32_t *out_slot) {
    uint32_t i;
    int32_t free_slot = -1;
    if (!ctx || size_kb == 0u || drive_id >= DRI_CCPM31_MAX_DRIVES) {
        return DRI_ERR_INVALID;
    }
    /* Prog Ref p. 3-2: 8080-model programs (no separate data group) cannot use shared code */
    if (g_type == DRI_CMD_GTYPE_SHARED_CODE && has_data_group == 0u) {
        return DRI_ERR_SHARE_8080_FORBIDDEN;
    }
    /* Prog Ref p. 3-2: Program Flag byte 0x7F bit 5 requires 8087 hardware */
    if ((prog_flag_7f & DRI_CMD_FLAG_8087_REQ) != 0u && ctx->ndp.present == 0u) {
        return DRI_ERR_NDP_ABSENT;
    }

    if (g_type == DRI_CMD_GTYPE_SHARED_CODE) {
        for (i = 0u; i < DRI_SHARED_CODE_SLOTS; ++i) {
            dri_shared_code_t *e = &ctx->shared_code[i];
            if (e->active != 0u && e->g_type == DRI_CMD_GTYPE_SHARED_CODE &&
                e->tag == tag && e->drive_id == drive_id) {
                ctx->shared_seq += 1u;
                e->refcount += 1u;
                e->lru_seq = ctx->shared_seq;
                ctx->shared_hits += 1u;
                if (out_slot) {
                    *out_slot = i;
                }
                return DRI_OK;
            }
        }
    }

    /* Drain zero-refcount LRU shared entries until space and slot are available */
    while (ctx->shared_used_kb + size_kb > ctx->shared_budget_kb) {
        uint32_t rec = 0u;
        if (dri_shared_code_evict_lru(ctx, &rec) != DRI_OK) {
            return DRI_ERR_FULL;
        }
    }
    for (i = 0u; i < DRI_SHARED_CODE_SLOTS; ++i) {
        if (ctx->shared_code[i].active == 0u) {
            free_slot = (int32_t)i;
            break;
        }
    }
    if (free_slot < 0) {
        uint32_t rec = 0u;
        if (dri_shared_code_evict_lru(ctx, &rec) != DRI_OK) {
            return DRI_ERR_FULL;
        }
        for (i = 0u; i < DRI_SHARED_CODE_SLOTS; ++i) {
            if (ctx->shared_code[i].active == 0u) {
                free_slot = (int32_t)i;
                break;
            }
        }
    }
    if (free_slot < 0) {
        return DRI_ERR_FULL;
    }

    ctx->shared_seq += 1u;
    ctx->shared_code[free_slot].active = 1u;
    ctx->shared_code[free_slot].drive_id = drive_id;
    ctx->shared_code[free_slot].g_type = g_type;
    ctx->shared_code[free_slot].prog_flag_7f = prog_flag_7f;
    ctx->shared_code[free_slot].tag = tag;
    ctx->shared_code[free_slot].size_kb = size_kb;
    ctx->shared_code[free_slot].refcount = 1u;
    ctx->shared_code[free_slot].lru_seq = ctx->shared_seq;
    ctx->shared_used_kb += size_kb;
    if (out_slot) {
        *out_slot = (uint32_t)free_slot;
    }
    return DRI_OK;
}

int32_t dri_shared_code_release(dri_ccpm31_ctx_t *ctx, uint32_t slot) {
    dri_shared_code_t *e;
    if (!ctx || slot >= DRI_SHARED_CODE_SLOTS) {
        return DRI_ERR_INVALID;
    }
    e = &ctx->shared_code[slot];
    if (e->active == 0u || e->refcount == 0u) {
        return DRI_ERR_INVALID;
    }
    e->refcount -= 1u;
    if (e->refcount == 0u && e->g_type != DRI_CMD_GTYPE_SHARED_CODE) {
        if (ctx->shared_used_kb >= e->size_kb) {
            ctx->shared_used_kb -= e->size_kb;
        } else {
            ctx->shared_used_kb = 0u;
        }
        memset(e, 0, sizeof(*e));
    }
    return DRI_OK;
}

uint32_t dri_shared_code_purge_drive(dri_ccpm31_ctx_t *ctx, uint8_t drive_id) {
    uint32_t purged = 0u;
    uint32_t i;
    if (!ctx || drive_id >= DRI_CCPM31_MAX_DRIVES) {
        return 0u;
    }
    for (i = 0u; i < DRI_SHARED_CODE_SLOTS; ++i) {
        dri_shared_code_t *e = &ctx->shared_code[i];
        if (e->active != 0u && e->drive_id == drive_id && e->refcount == 0u) {
            if (ctx->shared_used_kb >= e->size_kb) {
                ctx->shared_used_kb -= e->size_kb;
            } else {
                ctx->shared_used_kb = 0u;
            }
            memset(e, 0, sizeof(*e));
            purged += 1u;
        }
    }
    return purged;
}

int32_t dri_poll_register(dri_ccpm31_ctx_t *ctx, int32_t pid, uint8_t dev_id) {
    uint32_t i;
    if (!ctx || pid < 0 || dev_id >= 32u) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_POLL_LIST_CAP; ++i) {
        if (ctx->poll_list[i].active == 0u) {
            ctx->poll_list[i].active = 1u;
            ctx->poll_list[i].dev_id = dev_id;
            ctx->poll_list[i].pid = pid;
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

uint32_t dri_poll_step(dri_ccpm31_ctx_t *ctx, uint32_t ready_dev_mask,
                       int32_t *out_woken_pids, uint32_t max_out) {
    uint32_t woken = 0u;
    uint32_t i;
    if (!ctx) {
        return 0u;
    }
    for (i = 0u; i < DRI_POLL_LIST_CAP; ++i) {
        if (ctx->poll_list[i].active != 0u) {
            uint32_t bit = 1u << ctx->poll_list[i].dev_id;
            if ((ready_dev_mask & bit) != 0u) {
                if (out_woken_pids && woken < max_out) {
                    out_woken_pids[woken] = ctx->poll_list[i].pid;
                }
                woken += 1u;
                ctx->poll_list[i].active = 0u;
                ctx->poll_list[i].pid = -1;
            }
        }
    }
    return woken;
}

void dri_tick_step(dri_ccpm31_ctx_t *ctx, uint8_t delay_list_nonempty,
                   uint8_t *out_flag1_tick, uint8_t *out_flag2_sec,
                   uint8_t *out_statline_pc) {
    if (out_flag1_tick) {
        *out_flag1_tick = 0u;
    }
    if (out_flag2_sec) {
        *out_flag2_sec = 0u;
    }
    if (out_statline_pc) {
        *out_statline_pc = 0xFFu;
    }
    if (!ctx) {
        return;
    }
    if (delay_list_nonempty != 0u) {
        ctx->tick_flag1_sets += 1u;
        if (out_flag1_tick) {
            *out_flag1_tick = 1u;
        }
    }
    ctx->tick_accum += 1u;
    if (ctx->tick_accum >= ctx->ticks_per_sec) {
        ctx->tick_accum = 0u;
        ctx->sec_flag2_sets += 1u;
        if (out_flag2_sec) {
            *out_flag2_sec = 1u;
        }
        if (out_statline_pc) {
            *out_statline_pc = ctx->statline_pc_cursor;
        }
        ctx->statline_pc_cursor = (uint8_t)((ctx->statline_pc_cursor + 1u) % ctx->npcns);
    }
}

/* =========================================================================
 * Pillar C3: DIRBCB / DATBCB Pool & XIOS.DOOR / DPH.MF / CSV Integrity
 * ========================================================================= */

void dri_drive_set_csv(dri_ccpm31_ctx_t *ctx, uint8_t drv, uint32_t dir_crc32c) {
    if (!ctx || drv >= DRI_CCPM31_MAX_DRIVES) {
        return;
    }
    ctx->drive_csv_crc[drv] = dir_crc32c;
    ctx->drive_ro[drv] = 0u;
    ctx->dph_mf[drv] = 0u;
}

int32_t dri_door_open_irq(dri_ccpm31_ctx_t *ctx, uint8_t drv) {
    if (!ctx || drv >= DRI_CCPM31_MAX_DRIVES) {
        return DRI_ERR_INVALID;
    }
    ctx->door_flag = 0xFFu;
    ctx->dph_mf[drv] = 0xFFu;
    return DRI_OK;
}

int32_t dri_door_verify_media(dri_ccpm31_ctx_t *ctx, uint8_t drv, uint32_t observed_dir_crc32c) {
    uint32_t i;
    uint8_t any_mf = 0u;
    if (!ctx || drv >= DRI_CCPM31_MAX_DRIVES) {
        return DRI_ERR_INVALID;
    }
    /* System Guide App. A: discard DIRBCBs for drive before verifying directory */
    for (i = 0u; i < DRI_DIRBCB_SLOTS; ++i) {
        if (ctx->dir_bcbs[i].drv == drv) {
            ctx->dir_bcbs[i].drv = 0xFFu;
            ctx->dir_bcbs[i].wflg = 0u;
            ctx->dir_bcbs[i].owner_pid = -1;
        }
    }
    ctx->dph_mf[drv] = 0u;
    for (i = 0u; i < DRI_CCPM31_MAX_DRIVES; ++i) {
        if (ctx->dph_mf[i] != 0u) {
            any_mf = 1u;
            break;
        }
    }
    if (any_mf == 0u) {
        ctx->door_flag = 0u;
    }
    if (observed_dir_crc32c != ctx->drive_csv_crc[drv]) {
        ctx->drive_ro[drv] = 1u;
        ctx->media_changes_detected += 1u;
        return DRI_ERR_MEDIA_CHANGED;
    }
    return DRI_OK;
}

int32_t dri_bcb_access(dri_ccpm31_ctx_t *ctx, uint8_t is_dir, uint8_t drv,
                       uint32_t record, int32_t pid, uint8_t dirty_write,
                       uint8_t sequential, uint32_t payload_crc32c, uint32_t *out_slot) {
    dri_bcb_t *pool;
    uint32_t cap;
    uint32_t i;
    uint32_t owned = 0u;
    int32_t free_idx = -1;
    int32_t proc_lru = -1;
    uint32_t proc_lru_seq = 0xFFFFFFFFu;
    int32_t glob_lru = -1;
    uint32_t glob_lru_seq = 0xFFFFFFFFu;
    int32_t chosen = -1;

    if (!ctx || drv >= DRI_CCPM31_MAX_DRIVES || pid < 0) {
        return DRI_ERR_INVALID;
    }
    /* System Guide p. 5-44: DIRBCB MUST NEVER hold deferred dirty writes (WFLG == 0) */
    if (is_dir != 0u && dirty_write != 0u) {
        return DRI_ERR_BCB_DIRTY_DIR;
    }
    /* Gate disk access on unverified XIOS.DOOR + DPH.MF latch */
    if (ctx->door_flag != 0u && ctx->dph_mf[drv] != 0u) {
        return DRI_ERR_MEDIA_CHANGED;
    }

    pool = (is_dir != 0u) ? ctx->dir_bcbs : ctx->dat_bcbs;
    cap = (is_dir != 0u) ? DRI_DIRBCB_SLOTS : DRI_DATBCB_SLOTS;

    /* 1. Cache hit check */
    for (i = 0u; i < cap; ++i) {
        if (pool[i].drv == drv && pool[i].record == record) {
            ctx->bcb_seq += 1u;
            pool[i].lru_seq = ctx->bcb_seq;
            pool[i].owner_pid = pid;
            pool[i].crc32c = payload_crc32c;
            if (dirty_write != 0u) {
                pool[i].wflg = 0xFFu;
            }
            if (out_slot) {
                *out_slot = i;
            }
            return DRI_OK;
        }
    }

    /* 2. Sequential-scan reuse (System Guide p. 5-43 SEQ counter): avoid trashing cache */
    if (is_dir == 0u && sequential != 0u && record > 0u) {
        for (i = 0u; i < cap; ++i) {
            if (pool[i].drv == drv && pool[i].owner_pid == pid &&
                pool[i].seq != 0u && pool[i].record + 1u == record) {
                ctx->bcb_seq += 1u;
                pool[i].record = record;
                pool[i].seq = (pool[i].seq < 255u) ? (uint8_t)(pool[i].seq + 1u) : 255u;
                pool[i].wflg = dirty_write ? 0xFFu : 0u;
                pool[i].lru_seq = ctx->bcb_seq;
                pool[i].crc32c = payload_crc32c;
                ctx->datbcb_seq_reuses += 1u;
                if (out_slot) {
                    *out_slot = i;
                }
                return DRI_OK;
            }
        }
    }

    /* 3. Inspect per-process MBCBP quota, free slot, and global LRU */
    for (i = 0u; i < cap; ++i) {
        if (pool[i].drv == 0xFFu) {
            if (free_idx < 0) {
                free_idx = (int32_t)i;
            }
            continue;
        }
        if (pool[i].owner_pid == pid) {
            owned += 1u;
            if (pool[i].lru_seq < proc_lru_seq) {
                proc_lru_seq = pool[i].lru_seq;
                proc_lru = (int32_t)i;
            }
        }
        if (pool[i].lru_seq < glob_lru_seq) {
            glob_lru_seq = pool[i].lru_seq;
            glob_lru = (int32_t)i;
        }
    }

    if (owned >= ctx->mbcbp && proc_lru >= 0) {
        chosen = proc_lru;
        if (is_dir != 0u) {
            ctx->dirbcb_evictions += 1u;
        } else {
            ctx->datbcb_evictions += 1u;
        }
    } else if (free_idx >= 0) {
        chosen = free_idx;
    } else if (glob_lru >= 0) {
        chosen = glob_lru;
        if (is_dir != 0u) {
            ctx->dirbcb_evictions += 1u;
        } else {
            ctx->datbcb_evictions += 1u;
        }
    } else {
        return DRI_ERR_FULL;
    }

    ctx->bcb_seq += 1u;
    pool[chosen].drv = drv;
    pool[chosen].record = record;
    pool[chosen].wflg = dirty_write ? 0xFFu : 0u;
    pool[chosen].seq = sequential ? 1u : 0u;
    pool[chosen].owner_pid = pid;
    pool[chosen].lru_seq = ctx->bcb_seq;
    pool[chosen].crc32c = payload_crc32c;
    if (out_slot) {
        *out_slot = (uint32_t)chosen;
    }
    return DRI_OK;
}
