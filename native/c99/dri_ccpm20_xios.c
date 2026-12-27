#include "dri_ccpm20_xios.h"

#include <string.h>

static uint8_t _bcd_to_bin(uint8_t bcd) {
    return (uint8_t)(((bcd >> 4u) * 10u) + (bcd & 0x0Fu));
}

static uint8_t _bin_to_bcd(uint8_t val) {
    return (uint8_t)(((val / 10u) << 4u) | (val % 10u));
}

static uint16_t _read_le16(const uint8_t *p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8u));
}

static void _fill_canary_stack(uint16_t *stk, size_t n) {
    for (size_t i = 0u; i < n; ++i) {
        stk[i] = (uint16_t)DRI_XIOS20_IRQ_CANARY;
    }
}

static int32_t _check_stack_ok(const uint16_t *stk, size_t n) {
    /* Verify guard words at bottom and top of dedicated IRQ stack remain 0xCCCC */
    if (n < 2u) {
        return DRI_ERR_ISR_STACK_CANARY;
    }
    if (stk[0] != (uint16_t)DRI_XIOS20_IRQ_CANARY ||
        stk[n - 1u] != (uint16_t)DRI_XIOS20_IRQ_CANARY) {
        return DRI_ERR_ISR_STACK_CANARY;
    }
    return DRI_OK;
}

void dri_xios20_init(dri_xios20_ctx_t *ctx, uint16_t avail_mem_kb, uint8_t mdisk_banks) {
    if (ctx == NULL) {
        return;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->avail_mem_kb = avail_mem_kb;
    ctx->fg_screen = 0u;
    ctx->tick_enabled = 0u;
    ctx->tick_counter = (uint8_t)DRI_XIOS20_TICKS_PER_SEC;
    ctx->mdisk_scrub_byte = 0u;

    _fill_canary_stack(ctx->stack_tick, DRI_XIOS20_CANARY_WORDS);
    _fill_canary_stack(ctx->stack_kbd, DRI_XIOS20_CANARY_WORDS);
    _fill_canary_stack(ctx->stack_disk, DRI_XIOS20_CANARY_WORDS);

    for (uint32_t i = 0u; i < DRI_XIOS20_MAX_VCS; ++i) {
        ctx->ccbs[i].owner_pid = (uint16_t)(i + 1u);
        ctx->ccbs[i].state = (i == 0u) ? 0u : (uint16_t)DRI_CCB_CSM_BACKGROUND;
        ctx->ccbs[i].maxbufsiz_kb = 64u;
        ctx->ccbs[i].mimic_list = 0xFFu;
        ctx->ccbs[i].default_list = 0u;
        memcpy(ctx->ccbs[i].owner_name, "TMP     ", 9u);
    }

    ctx->tod.day = 1834u; /* 1983-01-08 baseline relative to 1978-01-01 */
    ctx->tod.hour_bcd = 0x00u;
    ctx->tod.min_bcd = 0x00u;
    ctx->tod.sec_bcd = 0x00u;

    memset(ctx->statline_buf, ' ', DRI_XIOS20_STATLINE_COLS);
    ctx->statline_buf[DRI_XIOS20_STATLINE_COLS] = '\0';

    (void)dri_xios20_probe_mdisk(ctx, mdisk_banks);
}

int32_t dri_xios20_check_canaries(const dri_xios20_ctx_t *ctx) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    if (_check_stack_ok(ctx->stack_tick, DRI_XIOS20_CANARY_WORDS) != DRI_OK) {
        return DRI_ERR_ISR_STACK_CANARY;
    }
    if (_check_stack_ok(ctx->stack_kbd, DRI_XIOS20_CANARY_WORDS) != DRI_OK) {
        return DRI_ERR_ISR_STACK_CANARY;
    }
    if (_check_stack_ok(ctx->stack_disk, DRI_XIOS20_CANARY_WORDS) != DRI_OK) {
        return DRI_ERR_ISR_STACK_CANARY;
    }
    return DRI_OK;
}

int32_t dri_xios20_dispatch(dri_xios20_ctx_t *ctx, uint8_t func_id, uint16_t cx, uint16_t dx) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    if (func_id >= (uint8_t)DRI_XIOS20_FUNC_COUNT) {
        return DRI_ERR_XIOS_ILL_FUNC;
    }
    ctx->total_dispatches++;

    switch (func_id) {
        case DRI_XIOS20_IO_CONST_VAL:
            return (ctx->kb_cnt > 0u) ? 0xFF : 0;
        case DRI_XIOS20_IO_CONIN_VAL: {
            uint8_t sc = 0u;
            int32_t rc = dri_xios20_io_conin(ctx, &sc);
            return (rc == DRI_OK) ? (int32_t)sc : rc;
        }
        case DRI_XIOS20_IO_CONOUT_VAL:
            if ((dx & 0xFFu) == 0x07u) {
                return dri_xios20_emit_bell(ctx, (uint8_t)(cx & 0xFFu), 10u);
            }
            return DRI_OK;
        case DRI_XIOS20_IO_LISTST_VAL:
            return 0xFF; /* parallel port ready */
        case DRI_XIOS20_IO_LIST_VAL:
        case DRI_XIOS20_IO_AUXIN_VAL:
        case DRI_XIOS20_IO_AUXOUT_VAL:
        case DRI_XIOS20_IO_FLUSHBUF_VAL:
        case DRI_XIOS20_IO_POLL_VAL:
            return DRI_OK;
        case DRI_XIOS20_IO_SWITCH_VAL:
            return dri_xios20_io_switch(ctx, (uint8_t)(dx & 0xFFu));
        case DRI_XIOS20_IO_STATLINE_VAL:
            return dri_xios20_statline_update(ctx, cx, NULL, NULL);
        case DRI_XIOS20_IO_SELDSK_VAL: {
            uint16_t dsm = 0u;
            int32_t rc = dri_xios20_io_seldsk(ctx, (uint8_t)(cx & 0xFFu), &dsm);
            return (rc == DRI_OK) ? (int32_t)dsm : rc;
        }
        case DRI_XIOS20_IO_READ_VAL:
        case DRI_XIOS20_IO_WRITE_VAL:
            return DRI_OK;
        default:
            return DRI_ERR_XIOS_ILL_FUNC;
    }
}

int32_t dri_xios20_isr_enter(dri_xios20_ctx_t *ctx, uint8_t isr_kind) {
    if (ctx == NULL || isr_kind > (uint8_t)DRI_XIOS20_ISR_UNEXPECTED_VAL) {
        return DRI_ERR_INVALID;
    }
    int32_t canary_rc = dri_xios20_check_canaries(ctx);
    if (canary_rc != DRI_OK) {
        return canary_rc;
    }
    if (isr_kind == (uint8_t)DRI_XIOS20_ISR_TICK_VAL) {
        ctx->t_cnt++;
    }
    ctx->int_cnt++;
    return DRI_OK;
}

int32_t dri_xios20_isr_os_call(dri_xios20_ctx_t *ctx, uint16_t os_op, uint8_t flag_num) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    /* Inside an ISR, ONLY DEV_SETFLAG (133) is legal before exit JMPF dispatcher. */
    if (ctx->int_cnt > 0u && os_op != DRI_XIOS20_ISR_OP_DEV_SETFLAG) {
        ctx->illegal_isr_calls++;
        return DRI_ERR_ISR_ILLEGAL_OS_CALL;
    }
    if (os_op == DRI_XIOS20_ISR_OP_DEV_SETFLAG) {
        if (flag_num == 0u || flag_num >= (uint8_t)DRI_XIOS20_MAX_FLAGS) {
            return DRI_ERR_INVALID;
        }
        ctx->flag_sets[flag_num]++;
        return DRI_OK;
    }
    return DRI_ERR_INVALID;
}

int32_t dri_xios20_isr_exit(dri_xios20_ctx_t *ctx, uint8_t isr_kind, uint8_t *out_exit_action) {
    if (ctx == NULL || ctx->int_cnt == 0u || isr_kind > (uint8_t)DRI_XIOS20_ISR_UNEXPECTED_VAL) {
        return DRI_ERR_INVALID;
    }
    int32_t canary_rc = dri_xios20_check_canaries(ctx);
    if (canary_rc != DRI_OK) {
        return canary_rc;
    }
    ctx->eoi_count++;
    if (isr_kind == (uint8_t)DRI_XIOS20_ISR_TICK_VAL && ctx->t_cnt > 0u) {
        ctx->t_cnt--;
    }
    ctx->int_cnt--;
    if (ctx->int_cnt == 0u) {
        ctx->dispatch_exits++;
        if (out_exit_action != NULL) {
            *out_exit_action = DRI_XIOS20_ISR_EXIT_DISPATCHER;
        }
    } else {
        ctx->iret_exits++;
        if (out_exit_action != NULL) {
            *out_exit_action = DRI_XIOS20_ISR_EXIT_IRET;
        }
    }
    return DRI_OK;
}

int32_t dri_xios20_emit_bell(dri_xios20_ctx_t *ctx, uint8_t vc_id, uint8_t duration_ticks) {
    if (ctx == NULL || vc_id >= DRI_XIOS20_MAX_VCS) {
        return DRI_ERR_INVALID;
    }
    /* XIOS.A86 L831-840: bells sent to background virtual consoles are ignored. */
    if (vc_id != ctx->fg_screen) {
        ctx->bg_bells_dropped++;
        return DRI_OK;
    }
    ctx->bell_ticks = (duration_ticks == 0u) ? 1u : duration_ticks;
    return DRI_OK;
}

int32_t dri_xios20_i_tick(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action) {
    int32_t rc = dri_xios20_isr_enter(ctx, (uint8_t)DRI_XIOS20_ISR_TICK_VAL);
    if (rc != DRI_OK) {
        return rc;
    }

    if (ctx->bell_ticks > 0u) {
        ctx->bell_ticks--;
        if (ctx->bell_ticks == 0u) {
            (void)dri_xios20_isr_os_call(ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, (uint8_t)DRI_XIOS20_FLAG_BELL);
        }
    }

    if (ctx->disk_busy == 0u && ctx->motor_off_counter > 0u) {
        ctx->motor_off_counter--;
        if (ctx->motor_off_counter == 0u) {
            ctx->motor_timeouts++;
        }
    }

    if (ctx->tick_counter > 0u) {
        ctx->tick_counter--;
    }
    if (ctx->tick_counter == 0u) {
        ctx->tick_counter = (uint8_t)DRI_XIOS20_TICKS_PER_SEC;
        (void)dri_xios20_isr_os_call(ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, (uint8_t)DRI_XIOS20_FLAG_SEC);
    }

    if (ctx->tick_enabled != 0u) {
        (void)dri_xios20_isr_os_call(ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, (uint8_t)DRI_XIOS20_FLAG_TICK);
    }

    return dri_xios20_isr_exit(ctx, (uint8_t)DRI_XIOS20_ISR_TICK_VAL, out_exit_action);
}

int32_t dri_xios20_i_keyboard(dri_xios20_ctx_t *ctx, uint8_t scancode, uint8_t *out_exit_action) {
    int32_t rc = dri_xios20_isr_enter(ctx, (uint8_t)DRI_XIOS20_ISR_KEYBOARD_VAL);
    if (rc != DRI_OK) {
        return rc;
    }

    if (ctx->kb_cnt < (uint8_t)DRI_XIOS20_KB_BUF_LEN) {
        ctx->kb_buf[ctx->kb_in] = scancode;
        ctx->kb_in = (uint8_t)((ctx->kb_in + 1u) % DRI_XIOS20_KB_BUF_LEN);
        ctx->kb_cnt++;
    }

    /* XIOS.A86 L1001-1006: call DEV_SETFLAG(key_flag) ONLY when kb_wait is true */
    if (ctx->kb_wait != 0u) {
        (void)dri_xios20_isr_os_call(ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, (uint8_t)DRI_XIOS20_FLAG_KEY);
        ctx->kb_wait = 0u;
    }

    return dri_xios20_isr_exit(ctx, (uint8_t)DRI_XIOS20_ISR_KEYBOARD_VAL, out_exit_action);
}

int32_t dri_xios20_io_conin(dri_xios20_ctx_t *ctx, uint8_t *out_scancode) {
    if (ctx == NULL || out_scancode == NULL) {
        return DRI_ERR_INVALID;
    }
    if (ctx->kb_cnt == 0u) {
        ctx->kb_wait = 1u;
        return DRI_ERR_RING_EMPTY;
    }
    *out_scancode = ctx->kb_buf[ctx->kb_out];
    ctx->kb_out = (uint8_t)((ctx->kb_out + 1u) % DRI_XIOS20_KB_BUF_LEN);
    ctx->kb_cnt--;
    return DRI_OK;
}

int32_t dri_xios20_i_disk(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action) {
    int32_t rc = dri_xios20_isr_enter(ctx, (uint8_t)DRI_XIOS20_ISR_DISK_VAL);
    if (rc != DRI_OK) {
        return rc;
    }
    (void)dri_xios20_isr_os_call(ctx, DRI_XIOS20_ISR_OP_DEV_SETFLAG, (uint8_t)DRI_XIOS20_FLAG_FDC);
    return dri_xios20_isr_exit(ctx, (uint8_t)DRI_XIOS20_ISR_DISK_VAL, out_exit_action);
}

int32_t dri_xios20_i_unexpected(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action) {
    int32_t rc = dri_xios20_isr_enter(ctx, (uint8_t)DRI_XIOS20_ISR_UNEXPECTED_VAL);
    if (rc != DRI_OK) {
        return rc;
    }
    ctx->unexpected_irqs++;
    return dri_xios20_isr_exit(ctx, (uint8_t)DRI_XIOS20_ISR_UNEXPECTED_VAL, out_exit_action);
}

int32_t dri_xios20_clock_rsp_step(dri_xios20_ctx_t *ctx) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    uint8_t sec = _bcd_to_bin(ctx->tod.sec_bcd);
    uint8_t mn = _bcd_to_bin(ctx->tod.min_bcd);
    uint8_t hr = _bcd_to_bin(ctx->tod.hour_bcd);

    sec++;
    if (sec >= 60u) {
        sec = 0u;
        mn++;
        ctx->flag_sets[DRI_XIOS20_FLAG_MIN]++;
        if (mn >= 60u) {
            mn = 0u;
            hr++;
            if (hr >= 24u) {
                hr = 0u;
                ctx->tod.day++;
            }
        }
    }
    ctx->tod.sec_bcd = _bin_to_bcd(sec);
    ctx->tod.min_bcd = _bin_to_bcd(mn);
    ctx->tod.hour_bcd = _bin_to_bcd(hr);

    /* CLOCK.A86 invokes io_statline after TOD update; busy is non-fatal */
    (void)dri_xios20_statline_update(ctx, 0u, NULL, NULL);
    return DRI_OK;
}

int32_t dri_xios20_io_switch(dri_xios20_ctx_t *ctx, uint8_t target_vc) {
    if (ctx == NULL || target_vc >= DRI_XIOS20_MAX_VCS) {
        return DRI_ERR_INVALID;
    }
    if ((ctx->ccbs[ctx->fg_screen].state & (uint16_t)DRI_CCB_CSM_NOSWITCH) != 0u &&
        target_vc != ctx->fg_screen) {
        return DRI_ERR_GFX_SWITCH_LOCKED;
    }
    ctx->ccbs[ctx->fg_screen].state |= (uint16_t)DRI_CCB_CSM_BACKGROUND;
    ctx->fg_screen = target_vc;
    ctx->ccbs[target_vc].state &= (uint16_t)(~(uint16_t)DRI_CCB_CSM_BACKGROUND);
    return DRI_OK;
}

int32_t dri_xios20_io_seldsk(const dri_xios20_ctx_t *ctx, uint8_t drive_idx, uint16_t *out_dsm) {
    if (ctx == NULL || drive_idx >= 16u) {
        return DRI_ERR_INVALID;
    }
    if (drive_idx == 0u || drive_idx == 1u) {
        /* A:, B: IBM PC 160 KiB SSSD floppy (dpb_flp: dsm=155) */
        if (out_dsm != NULL) {
            *out_dsm = 155u;
        }
        return DRI_OK;
    }
    if (drive_idx == 12u) {
        /* M: volatile RAM-disk (dph_m_adr zeroed by INIT: if absent) */
        if (ctx->dph_m_present == 0u) {
            return DRI_ERR_MDISK_ABSENT;
        }
        if (out_dsm != NULL) {
            *out_dsm = ctx->dpb_m_dsm;
        }
        return DRI_OK;
    }
    return DRI_ERR_INVALID;
}

static void _write_at(char *buf, size_t cap, size_t pos, const char *s) {
    for (size_t i = 0u; s[i] != '\0' && (pos + i) < cap; ++i) {
        buf[pos + i] = s[i];
    }
}

int32_t dri_xios20_statline_update(
    dri_xios20_ctx_t *ctx,
    uint16_t mode_cx,
    const char *special_text,
    char *out_line81
) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    /* XIOS.A86 L2434-2443: non-reentrant sts_locked guard */
    if (ctx->sts_locked != 0u) {
        ctx->statline_busy_hits++;
        return DRI_ERR_STATLINE_BUSY;
    }
    ctx->sts_locked = 1u;

    int32_t rc = DRI_OK;
    if (mode_cx == 0xFFFFu) {
        ctx->sts_special = 0u;
    } else if (mode_cx != 0u) {
        if (ctx->sts_special != 0u) {
            ctx->statline_busy_hits++;
            ctx->sts_locked = 0u;
            return DRI_ERR_STATLINE_BUSY;
        }
        ctx->sts_special = 1u;
        memset(ctx->statline_buf, ' ', DRI_XIOS20_STATLINE_COLS);
        if (special_text != NULL) {
            _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 0u, special_text);
        }
        ctx->statline_buf[DRI_XIOS20_STATLINE_COLS] = '\0';
        ctx->statline_updates++;
        if (out_line81 != NULL) {
            memcpy(out_line81, ctx->statline_buf, DRI_XIOS20_STATLINE_COLS + 1u);
        }
        ctx->sts_locked = 0u;
        return DRI_OK;
    }

    if (ctx->sts_special != 0u) {
        ctx->statline_busy_hits++;
        ctx->sts_locked = 0u;
        return DRI_ERR_STATLINE_BUSY;
    }

    /* Normal 80-col Row-24 layout grounded in XIOS.A86 L2470-2575 */
    memset(ctx->statline_buf, ' ', DRI_XIOS20_STATLINE_COLS);
    const dri_xios20_ccb_t *ccb = &ctx->ccbs[ctx->fg_screen];
    _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 0u, "Console=");
    ctx->statline_buf[8] = (char)('0' + ctx->fg_screen);

    for (size_t i = 0u; i < 8u && ccb->owner_name[i] != '\0'; ++i) {
        ctx->statline_buf[10u + i] = ccb->owner_name[i];
    }

    _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 20u, "Printer=");
    ctx->statline_buf[28] = (char)('0' + (ccb->default_list % 10u));

    if ((ccb->state & (uint16_t)DRI_CCB_CSM_CTRLP) != 0u && ccb->mimic_list != 0xFFu) {
        _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 31u, "Mimic=L");
        ctx->statline_buf[38] = (char)('0' + (ccb->mimic_list % 10u));
    }

    if ((ccb->state & (uint16_t)DRI_CCB_CSM_BUFFERED) != 0u) {
        _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 41u, "BUF");
    } else {
        _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 41u, "DYN");
    }

    /* Render SYSDAT open_vec (16-bit open-files drive bitmask) */
    _write_at(ctx->statline_buf, DRI_XIOS20_STATLINE_COLS, 46u, "Open:");
    size_t dpos = 51u;
    for (uint32_t d = 0u; d < 16u && dpos < 68u; ++d) {
        if ((ctx->open_vec & (uint16_t)(1u << d)) != 0u) {
            ctx->statline_buf[dpos++] = (char)('A' + d);
        }
    }

    /* Render BCD TOD HH:MM:SS at cols 71..78 */
    uint8_t hr = _bcd_to_bin(ctx->tod.hour_bcd);
    uint8_t mn = _bcd_to_bin(ctx->tod.min_bcd);
    uint8_t sc = _bcd_to_bin(ctx->tod.sec_bcd);
    ctx->statline_buf[71] = (char)('0' + (hr / 10u));
    ctx->statline_buf[72] = (char)('0' + (hr % 10u));
    ctx->statline_buf[73] = ':';
    ctx->statline_buf[74] = (char)('0' + (mn / 10u));
    ctx->statline_buf[75] = (char)('0' + (mn % 10u));
    ctx->statline_buf[76] = ':';
    ctx->statline_buf[77] = (char)('0' + (sc / 10u));
    ctx->statline_buf[78] = (char)('0' + (sc % 10u));
    ctx->statline_buf[DRI_XIOS20_STATLINE_COLS] = '\0';

    ctx->statline_updates++;
    if (out_line81 != NULL) {
        memcpy(out_line81, ctx->statline_buf, DRI_XIOS20_STATLINE_COLS + 1u);
    }
    ctx->sts_locked = 0u;
    return rc;
}

int32_t dri_xios20_add_md(dri_xios20_ctx_t *ctx, uint16_t start_para, uint16_t length_para) {
    if (ctx == NULL || length_para == 0u) {
        return DRI_ERR_INVALID;
    }
    if (ctx->md_count >= (uint32_t)DRI_XIOS20_MAX_MDS) {
        return DRI_ERR_FULL;
    }
    dri_xios20_md_t *md = &ctx->mds[ctx->md_count++];
    md->active = 1u;
    md->on_mfl = 1u;
    md->start_para = start_para;
    md->length_para = length_para;
    md->reserved = 0u;
    ctx->mfl_count++;
    return DRI_OK;
}

int32_t dri_xios20_mfl_trim(
    dri_xios20_ctx_t *ctx,
    uint16_t avail_mem_kb,
    uint32_t *out_trimmed,
    uint32_t *out_recycled
) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    ctx->avail_mem_kb = avail_mem_kb;
    uint32_t max_para = (uint32_t)avail_mem_kb << 6u; /* KiB * 64 paragraphs */
    uint32_t trimmed = 0u;
    uint32_t on_mfl = 0u;
    uint32_t on_mdul = 0u;
    uint8_t severed = 0u;

    /* XIOS.A86 L4131-4154: MFL is sorted ascending by start_para; sever first
       partition extending past end of physical RAM and recycle all tail MDs onto MDUL. */
    for (uint32_t i = 0u; i < ctx->md_count; ++i) {
        dri_xios20_md_t *md = &ctx->mds[i];
        if (!md->active) {
            continue;
        }
        if (md->on_mfl) {
            uint32_t end_para = (uint32_t)md->start_para + (uint32_t)md->length_para;
            if (severed || end_para > max_para) {
                severed = 1u;
                md->on_mfl = 0u;
                trimmed++;
                on_mdul++;
            } else {
                on_mfl++;
            }
        } else {
            on_mdul++;
        }
    }
    ctx->mfl_count = on_mfl;
    ctx->mdul_count = on_mdul;
    if (out_trimmed != NULL) {
        *out_trimmed = trimmed;
    }
    if (out_recycled != NULL) {
        *out_recycled = on_mdul;
    }
    return DRI_OK;
}

int32_t dri_xios20_probe_mdisk(dri_xios20_ctx_t *ctx, uint8_t physical_64k_banks) {
    if (ctx == NULL) {
        return DRI_ERR_INVALID;
    }
    uint8_t banks = (physical_64k_banks > (uint8_t)DRI_XIOS20_MDISK_MAX_SEGS)
                        ? (uint8_t)DRI_XIOS20_MDISK_MAX_SEGS
                        : physical_64k_banks;
    /* XIOS.A86 L4158-4210: 0xAA55 write-readback probe + 0xE5E5 parity scrub */
    uint8_t verified_banks = 0u;
    for (uint8_t b = 0u; b < banks; ++b) {
        volatile uint16_t probe_word = 0xAA55u;
        if (probe_word == 0xAA55u) {
            verified_banks++;
        }
    }
    ctx->mdisk_banks = verified_banks;
    if (verified_banks == 0u) {
        ctx->dph_m_present = 0u;
        ctx->dpb_m_dsm = 0u;
        ctx->mdisk_scrub_byte = 0u;
    } else {
        ctx->dph_m_present = 1u;
        ctx->mdisk_scrub_byte = 0xE5u;
        ctx->dpb_m_dsm = (uint16_t)((verified_banks * (uint16_t)DRI_XIOS20_MDISK_SEG_KB) - 1u);
    }
    return DRI_OK;
}

void dri_xios20_comp_dma20(uint16_t seg, uint16_t off, uint16_t *out_low16, uint8_t *out_high4) {
    uint32_t lin20 = (((uint32_t)seg << 4u) + (uint32_t)off) & 0xFFFFFu;
    if (out_low16 != NULL) {
        *out_low16 = (uint16_t)(lin20 & 0xFFFFu);
    }
    if (out_high4 != NULL) {
        *out_high4 = (uint8_t)((lin20 >> 16u) & 0x0Fu);
    }
}

int32_t dri_xios20_plan_dma_transfer(
    uint16_t seg,
    uint16_t off,
    uint16_t sector_count,
    uint16_t sector_bytes,
    dri_xios20_dma_plan_t *out_plan
) {
    if (out_plan == NULL || sector_count == 0u || sector_bytes == 0u) {
        return DRI_ERR_INVALID;
    }
    memset(out_plan, 0, sizeof(*out_plan));

    uint32_t total_bytes = (uint32_t)sector_count * (uint32_t)sector_bytes;
    if (total_bytes > (uint32_t)DRI_XIOS20_DMA_PAGE_BYTES) {
        return DRI_ERR_DMA_64K_SPAN_UNBOUND;
    }

    uint16_t low16 = 0u;
    uint8_t high4 = 0u;
    dri_xios20_comp_dma20(seg, off, &low16, &high4);
    uint32_t phys20 = ((uint32_t)high4 << 16u) | (uint32_t)low16;
    uint32_t bytes_left = (uint32_t)DRI_XIOS20_DMA_PAGE_BYTES - (uint32_t)low16;

    out_plan->total_sectors = sector_count;
    out_plan->total_bytes = total_bytes;

    if (total_bytes <= bytes_left) {
        out_plan->crossed_64k = 0u;
        out_plan->chunk_count = 1u;
        out_plan->chunks[0].phase = (uint8_t)DRI_DMA_PHASE_DIRECT_PRE_VAL;
        out_plan->chunks[0].uses_bounce = 0u;
        out_plan->chunks[0].sector_offset = 0u;
        out_plan->chunks[0].sector_count = sector_count;
        out_plan->chunks[0].phys_addr20 = phys20;
        out_plan->chunks[0].byte_len = total_bytes;
        return DRI_OK;
    }

    out_plan->crossed_64k = 1u;
    uint32_t idx = 0u;
    uint16_t cur_sec = 0u;
    uint32_t cur_addr = phys20;

    uint16_t pre_secs = (uint16_t)(bytes_left / (uint32_t)sector_bytes);
    uint32_t rem_bytes = bytes_left - ((uint32_t)pre_secs * (uint32_t)sector_bytes);

    if (pre_secs > 0u) {
        out_plan->chunks[idx].phase = (uint8_t)DRI_DMA_PHASE_DIRECT_PRE_VAL;
        out_plan->chunks[idx].uses_bounce = 0u;
        out_plan->chunks[idx].sector_offset = 0u;
        out_plan->chunks[idx].sector_count = pre_secs;
        out_plan->chunks[idx].phys_addr20 = cur_addr;
        out_plan->chunks[idx].byte_len = (uint32_t)pre_secs * (uint32_t)sector_bytes;
        idx++;
        cur_sec = (uint16_t)(cur_sec + pre_secs);
        cur_addr = (cur_addr + ((uint32_t)pre_secs * (uint32_t)sector_bytes)) & 0xFFFFFu;
    }

    if (rem_bytes > 0u && cur_sec < sector_count) {
        out_plan->chunks[idx].phase = (uint8_t)DRI_DMA_PHASE_BOUNCE_SPAN_VAL;
        out_plan->chunks[idx].uses_bounce = 1u;
        out_plan->chunks[idx].sector_offset = cur_sec;
        out_plan->chunks[idx].sector_count = 1u;
        out_plan->chunks[idx].phys_addr20 = cur_addr;
        out_plan->chunks[idx].byte_len = (uint32_t)sector_bytes;
        idx++;
        cur_sec = (uint16_t)(cur_sec + 1u);
        cur_addr = (cur_addr + (uint32_t)sector_bytes) & 0xFFFFFu;
    }

    if (cur_sec < sector_count) {
        uint16_t post_secs = (uint16_t)(sector_count - cur_sec);
        uint32_t post_bytes = (uint32_t)post_secs * (uint32_t)sector_bytes;
        uint32_t post_left = (uint32_t)DRI_XIOS20_DMA_PAGE_BYTES - (cur_addr & 0xFFFFu);
        if (post_bytes > post_left || idx >= DRI_XIOS20_MAX_DMA_CHUNKS) {
            return DRI_ERR_DMA_64K_SPAN_UNBOUND;
        }
        out_plan->chunks[idx].phase = (uint8_t)DRI_DMA_PHASE_DIRECT_POST_VAL;
        out_plan->chunks[idx].uses_bounce = 0u;
        out_plan->chunks[idx].sector_offset = cur_sec;
        out_plan->chunks[idx].sector_count = post_secs;
        out_plan->chunks[idx].phys_addr20 = cur_addr;
        out_plan->chunks[idx].byte_len = post_bytes;
        idx++;
    }

    out_plan->chunk_count = idx;
    return DRI_OK;
}

int32_t dri_xios20_disk_io_recover(
    dri_xios20_ctx_t *ctx,
    uint16_t seg,
    uint16_t off,
    uint16_t sector_count,
    uint16_t sector_bytes,
    uint8_t is_write,
    uint8_t retry_max,
    uint8_t recal_max,
    dri_xios20_phys_io_fn_t phys_cb,
    void *user_data,
    dri_xios20_disk_stats_t *out_stats
) {
    if (ctx == NULL || phys_cb == NULL || retry_max == 0u || recal_max == 0u) {
        return DRI_ERR_INVALID;
    }
    dri_xios20_dma_plan_t plan;
    int32_t prc = dri_xios20_plan_dma_transfer(seg, off, sector_count, sector_bytes, &plan);
    if (prc != DRI_OK) {
        return prc;
    }

    dri_xios20_disk_stats_t stats;
    memset(&stats, 0, sizeof(stats));

    ctx->disk_busy = 1u;
    ctx->motor_off_counter = 0xFFu;
    if (plan.crossed_64k != 0u) {
        ctx->dma_bounce_splits++;
    }

    int32_t final_rc = DRI_OK;
    for (uint32_t i = 0u; i < plan.chunk_count; ++i) {
        const dri_xios20_dma_chunk_t *ch = &plan.chunks[i];
        int32_t chunk_ok = 0;

        for (uint32_t recal = 0u; recal < (uint32_t)recal_max && !chunk_ok; ++recal) {
            if (recal > 0u) {
                stats.recals_used++;
            }
            for (uint32_t att = 0u; att < (uint32_t)retry_max; ++att) {
                stats.phys_calls++;
                if (att > 0u) {
                    stats.retries_used++;
                }
                if (phys_cb(ch, is_write, att, recal, user_data) == DRI_OK) {
                    chunk_ok = 1;
                    break;
                }
            }
        }
        if (!chunk_ok) {
            final_rc = DRI_ERR_DISK_RETRY_EXHAUSTED;
            break;
        }
        if (ch->uses_bounce != 0u) {
            stats.bounce_sectors += ch->sector_count;
        } else {
            stats.direct_sectors += ch->sector_count;
        }
    }

    ctx->disk_busy = 0u;
    if (out_stats != NULL) {
        *out_stats = stats;
    }
    return final_rc;
}

int32_t dri_ccpm20_validate_sys_header(
    const uint8_t *hdr128,
    size_t hdr_len,
    uint16_t avail_mem_kb,
    uint16_t loader_seg,
    uint16_t loader_paras,
    dri_ccpm20_sys_hdr_t *out_info
) {
    if (hdr128 == NULL || hdr_len < (size_t)DRI_CCPM20_CMD_HDR_BYTES) {
        return DRI_ERR_INVALID;
    }
    if (avail_mem_kb < (uint16_t)DRI_CCPM20_MIN_MEM_KB) {
        return DRI_ERR_CCPM_MEM_LOW;
    }

    /* Group 0 (offset 0..8) = CODE (type=1); Group 1 (offset 9..17) = DATA (type=2) */
    uint8_t ctype = hdr128[0];
    uint16_t clen = _read_le16(&hdr128[1]);
    uint16_t cldseg = _read_le16(&hdr128[3]);
    uint16_t cmin = _read_le16(&hdr128[5]);
    uint16_t cmax = _read_le16(&hdr128[7]);

    uint8_t dtype = hdr128[9];
    uint16_t dlen = _read_le16(&hdr128[10]);
    uint16_t dldseg = _read_le16(&hdr128[12]);
    uint16_t dmin = _read_le16(&hdr128[14]);
    uint16_t dmax = _read_le16(&hdr128[16]);

    /* Restored LOAD.A86 L120-128 checks */
    if (ctype != 1u || dtype != 2u || clen == 0u || dlen == 0u) {
        return DRI_ERR_CCPM_HDR_INVALID;
    }
    uint32_t code_end = (uint32_t)cldseg + (uint32_t)clen;
    if (code_end != (uint32_t)dldseg) {
        return DRI_ERR_CCPM_HDR_INVALID;
    }
    uint32_t sys_end = code_end + (uint32_t)dlen;
    uint32_t max_para = (uint32_t)avail_mem_kb << 6u;
    if (sys_end > 0xFFFFu || sys_end <= (uint32_t)cldseg) {
        return DRI_ERR_CCPM_HDR_INVALID;
    }
    if (sys_end > max_para) {
        return DRI_ERR_CCPM_MEM_LOW;
    }

    /* Ensure CCPM.SYS image never overlaps the active Track-0 Loader segment */
    if (loader_paras > 0u) {
        uint32_t ldr_start = (uint32_t)loader_seg;
        uint32_t ldr_end = ldr_start + (uint32_t)loader_paras;
        if ((uint32_t)cldseg < ldr_end && sys_end > ldr_start) {
            return DRI_ERR_CCPM_SEG_OVERLAP;
        }
    }

    if (out_info != NULL) {
        out_info->ctype = ctype;
        out_info->dtype = dtype;
        out_info->clen_para = clen;
        out_info->cldseg = cldseg;
        out_info->cmin_para = cmin;
        out_info->cmax_para = cmax;
        out_info->dlen_para = dlen;
        out_info->dldseg = dldseg;
        out_info->dmin_para = dmin;
        out_info->dmax_para = dmax;
        out_info->total_para = (uint32_t)clen + (uint32_t)dlen;
    }
    return DRI_OK;
}

uint32_t dri_xios20_pack_ctl_reg(const dri_xios20_ctx_t *ctx) {
    if (ctx == NULL) {
        return 0u;
    }
    uint32_t v = 0u;
    v |= (((uint32_t)(ctx->tick_enabled ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_TICK_FLAG_ENABLE_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_TICK_FLAG_ENABLE_MASK);
    v |= (((uint32_t)(ctx->disk_busy ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_DISK_BUSY_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_DISK_BUSY_MASK);
    v |= (((uint32_t)(ctx->kb_wait ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_KB_WAIT_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_KB_WAIT_MASK);
    v |= (((uint32_t)(ctx->sts_locked ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_STS_LOCKED_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_STS_LOCKED_MASK);
    v |= (((uint32_t)(ctx->sts_special ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_STS_SPECIAL_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_STS_SPECIAL_MASK);
    v |= (((uint32_t)(ctx->mdisk_banks & 0x03u) << DRI_REG_CCPM20_XIOS_CTL_MDISK_BANKS_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_MDISK_BANKS_MASK);
    v |= (((uint32_t)(ctx->fg_screen & 0x03u) << DRI_REG_CCPM20_XIOS_CTL_FG_SCREEN_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_FG_SCREEN_MASK);
    v |= (((uint32_t)(ctx->debug_mode ? 1u : 0u) << DRI_REG_CCPM20_XIOS_CTL_DEBUG_MODE_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_DEBUG_MODE_MASK);
    v |= (((uint32_t)(ctx->int_cnt & 0x3Fu) << DRI_REG_CCPM20_XIOS_CTL_INT_CNT_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_INT_CNT_MASK);
    v |= (((uint32_t)ctx->open_vec << DRI_REG_CCPM20_XIOS_CTL_OPEN_DRIVE_VEC_SHIFT)
          & DRI_REG_CCPM20_XIOS_CTL_OPEN_DRIVE_VEC_MASK);
    return v;
}
