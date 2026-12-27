#include "dri_sid_debug.h"

#include <string.h>

static int _is_space(char c) {
    return (c == ' ' || c == '\t' || c == '\r' || c == '\n');
}

static int _is_alpha(char c) {
    return ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_');
}

static int _is_digit(char c) {
    return (c >= '0' && c <= '9');
}

static int _is_ident_char(char c) {
    return (_is_alpha(c) || _is_digit(c));
}

static int _hex_val(char c) {
    if (c >= '0' && c <= '9') return (int)(c - '0');
    if (c >= 'a' && c <= 'f') return (int)(c - 'a' + 10);
    if (c >= 'A' && c <= 'F') return (int)(c - 'A' + 10);
    return -1;
}

static int _valid_sym_name(const char *name) {
    size_t i = 0u;
    if (!name || !_is_alpha(name[0])) return 0;
    while (name[i] != '\0') {
        if (i + 1u >= DRI_SID_SYM_NAME_LEN) return 0;
        if (!_is_ident_char(name[i])) return 0;
        i += 1u;
    }
    return (i > 0u) ? 1 : 0;
}

void dri_sid_init(dri_sid_ctx_t *ctx) {
    uint32_t seg_id = 0u;
    if (!ctx) return;
    memset(ctx, 0, sizeof(*ctx));
    ctx->vmem_base = (uint64_t)DRI_SID_CODE_BASE;
    ctx->last_stop_reason = (uint32_t)DRI_SID_STOP_NONE_VAL;
    ctx->last_hit_pp_slot = -1;

    dri_flexos_init(&ctx->flexos);
    /* Register canonical 3-segment W^X + 2-ring virtual RAM map over vmem[4096] */
    (void)dri_seg_register(&ctx->flexos, (uint8_t)DRI_SEG_CODE_VAL, (uint8_t)DRI_RING_PL3_VAL,
                           (uint8_t)(DRI_SEG_READ | DRI_SEG_EXEC),
                           (uint64_t)DRI_SID_CODE_BASE, (uint64_t)DRI_SID_CODE_SIZE,
                           1u, &seg_id);
    (void)dri_seg_register(&ctx->flexos, (uint8_t)DRI_SEG_DATA_VAL, (uint8_t)DRI_RING_PL3_VAL,
                           (uint8_t)(DRI_SEG_READ | DRI_SEG_WRITE),
                           (uint64_t)DRI_SID_DATA_BASE, (uint64_t)DRI_SID_DATA_SIZE,
                           6u, &seg_id);
    (void)dri_seg_register(&ctx->flexos, (uint8_t)DRI_SEG_DATA_VAL, (uint8_t)DRI_RING_PL0_VAL,
                           (uint8_t)(DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_MLOCK),
                           (uint64_t)DRI_SID_SYS_BASE, (uint64_t)DRI_SID_SYS_SIZE,
                           5u, &seg_id);
}

int32_t dri_sid_add_symbol(dri_sid_ctx_t *ctx, const char *name, uint64_t addr) {
    uint32_t i;
    int32_t free_slot = -1;
    if (!ctx || !_valid_sym_name(name)) return DRI_ERR_INVALID;

    for (i = 0u; i < DRI_SID_MAX_SYMBOLS; ++i) {
        if (ctx->symbols[i].active) {
            if (strcmp(ctx->symbols[i].name, name) == 0) {
                ctx->symbols[i].addr = addr;
                return DRI_OK;
            }
        } else if (free_slot < 0) {
            free_slot = (int32_t)i;
        }
    }
    if (free_slot < 0) return DRI_ERR_FULL;

    memset(&ctx->symbols[free_slot], 0, sizeof(ctx->symbols[free_slot]));
    ctx->symbols[free_slot].active = 1u;
    memcpy(ctx->symbols[free_slot].name, name, strlen(name) + 1u);
    ctx->symbols[free_slot].addr = addr;
    ctx->sym_count += 1u;
    return DRI_OK;
}

int32_t dri_sid_resolve_symbol(const dri_sid_ctx_t *ctx, const char *name, uint64_t *out_addr) {
    uint32_t i;
    if (!ctx || !name || !out_addr) return DRI_ERR_INVALID;
    for (i = 0u; i < DRI_SID_MAX_SYMBOLS; ++i) {
        if (ctx->symbols[i].active && strcmp(ctx->symbols[i].name, name) == 0) {
            *out_addr = ctx->symbols[i].addr;
            return DRI_OK;
        }
    }
    return DRI_ERR_SID_SYM_NOT_FOUND;
}

/* Deterministic zero-heap recursive-descent expression parser (modulo 2^64) */
typedef struct {
    const dri_sid_ctx_t *ctx;
    const char          *p;
    int32_t              err;
    uint32_t             depth;
} _expr_parser_t;

static void _skip_ws(_expr_parser_t *ep) {
    while (*ep->p && _is_space(*ep->p)) {
        ep->p += 1;
    }
}

static uint64_t _parse_bitor(_expr_parser_t *ep);

static uint64_t _parse_primary(_expr_parser_t *ep) {
    _skip_ws(ep);
    if (ep->err != DRI_OK) return 0u;
    if (ep->depth >= 32u) {
        ep->err = DRI_ERR_SID_EXPR_INVALID;
        return 0u;
    }

    if (*ep->p == '(') {
        uint64_t v;
        ep->p += 1;
        ep->depth += 1u;
        v = _parse_bitor(ep);
        ep->depth -= 1u;
        _skip_ws(ep);
        if (ep->err != DRI_OK) return 0u;
        if (*ep->p != ')') {
            ep->err = DRI_ERR_SID_EXPR_INVALID;
            return 0u;
        }
        ep->p += 1;
        return v;
    }

    /* Register reference: $r0 .. $r7 or $R0 .. $R7 */
    if (*ep->p == '$') {
        ep->p += 1;
        if ((ep->p[0] == 'r' || ep->p[0] == 'R') &&
            (ep->p[1] >= '0' && ep->p[1] <= '7') &&
            !_is_ident_char(ep->p[2])) {
            uint32_t ridx = (uint32_t)(ep->p[1] - '0');
            ep->p += 2;
            return ep->ctx->regs[ridx];
        }
        ep->err = DRI_ERR_SID_EXPR_INVALID;
        return 0u;
    }

    /* Hex literal 0x... / 0X... or decimal literal */
    if (_is_digit(*ep->p)) {
        uint64_t val = 0u;
        if (ep->p[0] == '0' && (ep->p[1] == 'x' || ep->p[1] == 'X')) {
            uint32_t digits = 0u;
            ep->p += 2;
            while (_hex_val(*ep->p) >= 0) {
                int hv = _hex_val(*ep->p);
                if (digits >= 16u) {
                    ep->err = DRI_ERR_SID_EXPR_INVALID;
                    return 0u;
                }
                val = (val << 4u) | (uint64_t)(uint32_t)hv;
                digits += 1u;
                ep->p += 1;
            }
            if (digits == 0u || _is_ident_char(*ep->p)) {
                ep->err = DRI_ERR_SID_EXPR_INVALID;
                return 0u;
            }
            return val;
        }
        while (_is_digit(*ep->p)) {
            uint64_t d = (uint64_t)(uint32_t)(*ep->p - '0');
            if (val > (UINT64_MAX - d) / 10u) {
                ep->err = DRI_ERR_SID_EXPR_INVALID;
                return 0u;
            }
            val = val * 10u + d;
            ep->p += 1;
        }
        if (_is_alpha(*ep->p)) {
            ep->err = DRI_ERR_SID_EXPR_INVALID;
            return 0u;
        }
        return val;
    }

    /* Symbol identifier */
    if (_is_alpha(*ep->p)) {
        char sym[DRI_SID_SYM_NAME_LEN];
        size_t len = 0u;
        uint64_t addr = 0u;
        int32_t rc;
        while (_is_ident_char(*ep->p)) {
            if (len + 1u >= DRI_SID_SYM_NAME_LEN) {
                ep->err = DRI_ERR_SID_EXPR_INVALID;
                return 0u;
            }
            sym[len++] = *ep->p++;
        }
        sym[len] = '\0';
        rc = dri_sid_resolve_symbol(ep->ctx, sym, &addr);
        if (rc != DRI_OK) {
            ep->err = rc;
            return 0u;
        }
        return addr;
    }

    ep->err = DRI_ERR_SID_EXPR_INVALID;
    return 0u;
}

static uint64_t _parse_unary(_expr_parser_t *ep) {
    _skip_ws(ep);
    if (ep->err != DRI_OK) return 0u;
    if (ep->depth >= 32u) {
        ep->err = DRI_ERR_SID_EXPR_INVALID;
        return 0u;
    }
    if (*ep->p == '+') {
        uint64_t v;
        ep->p += 1;
        ep->depth += 1u;
        v = _parse_unary(ep);
        ep->depth -= 1u;
        return v;
    }
    if (*ep->p == '-') {
        uint64_t v;
        ep->p += 1;
        ep->depth += 1u;
        v = _parse_unary(ep);
        ep->depth -= 1u;
        return (uint64_t)(0u - v);
    }
    if (*ep->p == '~') {
        uint64_t v;
        ep->p += 1;
        ep->depth += 1u;
        v = _parse_unary(ep);
        ep->depth -= 1u;
        return ~v;
    }
    return _parse_primary(ep);
}

static uint64_t _parse_mul(_expr_parser_t *ep) {
    uint64_t lhs = _parse_unary(ep);
    while (ep->err == DRI_OK) {
        char op;
        uint64_t rhs;
        _skip_ws(ep);
        op = *ep->p;
        if (op != '*' && op != '/') break;
        ep->p += 1;
        rhs = _parse_unary(ep);
        if (ep->err != DRI_OK) return 0u;
        if (op == '*') {
            lhs = lhs * rhs;
        } else {
            if (rhs == 0u) {
                ep->err = DRI_ERR_SID_EXPR_INVALID;
                return 0u;
            }
            lhs = lhs / rhs;
        }
    }
    return lhs;
}

static uint64_t _parse_add(_expr_parser_t *ep) {
    uint64_t lhs = _parse_mul(ep);
    while (ep->err == DRI_OK) {
        char op;
        uint64_t rhs;
        _skip_ws(ep);
        op = *ep->p;
        if (op != '+' && op != '-') break;
        ep->p += 1;
        rhs = _parse_mul(ep);
        if (ep->err != DRI_OK) return 0u;
        if (op == '+') {
            lhs = lhs + rhs;
        } else {
            lhs = lhs - rhs;
        }
    }
    return lhs;
}

static uint64_t _parse_bitand(_expr_parser_t *ep) {
    uint64_t lhs = _parse_add(ep);
    while (ep->err == DRI_OK) {
        uint64_t rhs;
        _skip_ws(ep);
        if (*ep->p != '&') break;
        ep->p += 1;
        rhs = _parse_add(ep);
        if (ep->err != DRI_OK) return 0u;
        lhs = lhs & rhs;
    }
    return lhs;
}

static uint64_t _parse_bitxor(_expr_parser_t *ep) {
    uint64_t lhs = _parse_bitand(ep);
    while (ep->err == DRI_OK) {
        uint64_t rhs;
        _skip_ws(ep);
        if (*ep->p != '^') break;
        ep->p += 1;
        rhs = _parse_bitand(ep);
        if (ep->err != DRI_OK) return 0u;
        lhs = lhs ^ rhs;
    }
    return lhs;
}

static uint64_t _parse_bitor(_expr_parser_t *ep) {
    uint64_t lhs = _parse_bitxor(ep);
    while (ep->err == DRI_OK) {
        uint64_t rhs;
        _skip_ws(ep);
        if (*ep->p != '|') break;
        ep->p += 1;
        rhs = _parse_bitxor(ep);
        if (ep->err != DRI_OK) return 0u;
        lhs = lhs | rhs;
    }
    return lhs;
}

int32_t dri_sid_eval_expr(const dri_sid_ctx_t *ctx, const char *expr, uint64_t *out_val) {
    _expr_parser_t ep;
    uint64_t val;
    if (!ctx || !expr || !out_val) return DRI_ERR_SID_EXPR_INVALID;

    ep.ctx = ctx;
    ep.p = expr;
    ep.err = DRI_OK;
    ep.depth = 0u;

    _skip_ws(&ep);
    if (*ep.p == '\0') return DRI_ERR_SID_EXPR_INVALID;

    val = _parse_bitor(&ep);
    if (ep.err != DRI_OK) return ep.err;
    _skip_ws(&ep);
    if (*ep.p != '\0') return DRI_ERR_SID_EXPR_INVALID;

    *out_val = val;
    return DRI_OK;
}

int32_t dri_sid_set_passpoint(dri_sid_ctx_t *ctx, uint64_t addr, uint32_t pass_count,
                              uint8_t pred_op, uint8_t pred_reg_idx, uint64_t pred_val,
                              uint32_t *out_slot) {
    uint32_t i;
    if (!ctx || !out_slot || pass_count == 0u ||
        pred_op > (uint8_t)DRI_SID_PRED_GT || pred_reg_idx >= (uint8_t)DRI_SID_NUM_REGS) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_SID_MAX_PASSPOINTS; ++i) {
        if (!ctx->passpoints[i].active) {
            dri_sid_passpoint_t *pp = &ctx->passpoints[i];
            memset(pp, 0, sizeof(*pp));
            pp->active = 1u;
            pp->addr = addr;
            pp->pass_count_init = pass_count;
            pp->pass_count_remaining = pass_count;
            pp->pred_op = pred_op;
            pp->pred_reg_idx = pred_reg_idx;
            pp->pred_val = pred_val;
            pp->hits = 0u;
            ctx->pp_count += 1u;
            *out_slot = i;
            return DRI_OK;
        }
    }
    return DRI_ERR_SID_PP_FULL;
}

int32_t dri_sid_clear_passpoint(dri_sid_ctx_t *ctx, uint32_t slot) {
    if (!ctx || slot >= DRI_SID_MAX_PASSPOINTS) return DRI_ERR_INVALID;
    if (!ctx->passpoints[slot].active) return DRI_ERR_INVALID;
    memset(&ctx->passpoints[slot], 0, sizeof(ctx->passpoints[slot]));
    if (ctx->pp_count > 0u) ctx->pp_count -= 1u;
    return DRI_OK;
}

static int _pred_matches(const dri_sid_ctx_t *ctx, const dri_sid_passpoint_t *pp) {
    uint64_t rv = ctx->regs[pp->pred_reg_idx];
    switch (pp->pred_op) {
        case DRI_SID_PRED_NONE: return 1;
        case DRI_SID_PRED_EQ:   return (rv == pp->pred_val) ? 1 : 0;
        case DRI_SID_PRED_NE:   return (rv != pp->pred_val) ? 1 : 0;
        case DRI_SID_PRED_LT:   return (rv <  pp->pred_val) ? 1 : 0;
        case DRI_SID_PRED_GT:   return (rv >  pp->pred_val) ? 1 : 0;
        default:                return 0;
    }
}

static void _record_trace(dri_sid_ctx_t *ctx, uint64_t pc, uint32_t reason, int32_t pp_slot) {
    dri_sid_trace_entry_t *e = &ctx->trace_ring[ctx->trace_write_idx];
    ctx->total_steps += 1u;
    e->step_seq = ctx->total_steps;
    e->pc = pc;
    e->stop_reason = reason;
    e->pp_slot = pp_slot;
    e->reg0_snap = ctx->regs[0];
    ctx->trace_write_idx = (ctx->trace_write_idx + 1u) % DRI_SID_TRACE_CAP;
    if (ctx->trace_count < DRI_SID_TRACE_CAP) {
        ctx->trace_count += 1u;
    }
    ctx->last_stop_reason = reason;
    ctx->last_hit_pp_slot = pp_slot;
}

uint32_t dri_sid_step(dri_sid_ctx_t *ctx, uint8_t caller_ring, uint64_t pc,
                      uint8_t halbwachs_veto, int32_t *out_pp_slot) {
    uint32_t reason = (uint32_t)DRI_SID_STOP_STEP_VAL;
    int32_t hit_slot = -1;
    uint32_t mr;
    uint32_t i;

    if (!ctx) {
        if (out_pp_slot) *out_pp_slot = -1;
        return (uint32_t)DRI_SID_STOP_NONE_VAL;
    }
    ctx->pc = pc;

    if (halbwachs_veto) {
        reason = (uint32_t)DRI_SID_STOP_HALBWACHS_VETO_VAL;
        _record_trace(ctx, pc, reason, -1);
        if (out_pp_slot) *out_pp_slot = -1;
        return reason;
    }

    mr = dri_mrange_check(&ctx->flexos, caller_ring, pc, 1u, 0u, 1u);
    if (mr == (uint32_t)DRI_MRANGE_E_ERR ||
        pc < ctx->vmem_base || (pc - ctx->vmem_base) >= (uint64_t)DRI_SID_VMEM_BYTES) {
        if (mr != (uint32_t)DRI_MRANGE_E_ERR) {
            ctx->flexos.mrange_faults += 1u;
        }
        reason = (uint32_t)DRI_SID_STOP_MRANGE_FAULT_VAL;
        _record_trace(ctx, pc, reason, -1);
        if (out_pp_slot) *out_pp_slot = -1;
        return reason;
    }

    for (i = 0u; i < DRI_SID_MAX_PASSPOINTS; ++i) {
        dri_sid_passpoint_t *pp = &ctx->passpoints[i];
        if (!pp->active || pp->addr != pc) continue;
        if (!_pred_matches(ctx, pp)) continue;

        pp->hits += 1u;
        if (pp->pass_count_remaining > 1u) {
            pp->pass_count_remaining -= 1u;
        } else {
            /* Reload countdown for next pass cycle; record first firing pass-point */
            pp->pass_count_remaining = pp->pass_count_init;
            if (hit_slot < 0) {
                hit_slot = (int32_t)i;
                reason = (pp->pass_count_init <= 1u)
                             ? (uint32_t)DRI_SID_STOP_BREAKPOINT_VAL
                             : (uint32_t)DRI_SID_STOP_PASSPOINT_VAL;
            }
        }
    }

    _record_trace(ctx, pc, reason, hit_slot);
    if (out_pp_slot) *out_pp_slot = hit_slot;
    return reason;
}

static int32_t _sid_check_span(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                               uint64_t addr, uint64_t len,
                               uint8_t want_write, uint8_t want_exec,
                               size_t *out_off) {
    uint32_t mr;
    if (!ctx || len == 0u || (addr + len < addr)) {
        if (ctx) ctx->flexos.mrange_faults += 1u;
        return DRI_ERR_MRANGE_FAULT;
    }
    mr = dri_mrange_check(&ctx->flexos, caller_ring, addr, len, want_write, want_exec);
    if (mr == (uint32_t)DRI_MRANGE_E_ERR) {
        return DRI_ERR_MRANGE_FAULT;
    }
    if (addr < ctx->vmem_base || (addr - ctx->vmem_base) + len > (uint64_t)DRI_SID_VMEM_BYTES) {
        ctx->flexos.mrange_faults += 1u;
        return DRI_ERR_MRANGE_FAULT;
    }
    if (out_off) *out_off = (size_t)(addr - ctx->vmem_base);
    return DRI_OK;
}

int32_t dri_sid_mem_fill(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t dst_addr, uint64_t len, uint8_t byte_val) {
    size_t dst_off = 0u;
    int32_t rc = _sid_check_span(ctx, caller_ring, dst_addr, len, 1u, 0u, &dst_off);
    if (rc != DRI_OK) return rc;
    memset(&ctx->vmem[dst_off], (int)byte_val, (size_t)len);
    return DRI_OK;
}

int32_t dri_sid_mem_move(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t src_addr, uint64_t dst_addr, uint64_t len) {
    size_t src_off = 0u;
    size_t dst_off = 0u;
    int32_t rc;
    rc = _sid_check_span(ctx, caller_ring, src_addr, len, 0u, 0u, &src_off);
    if (rc != DRI_OK) return rc;
    rc = _sid_check_span(ctx, caller_ring, dst_addr, len, 1u, 0u, &dst_off);
    if (rc != DRI_OK) return rc;
    memmove(&ctx->vmem[dst_off], &ctx->vmem[src_off], (size_t)len);
    return DRI_OK;
}

int32_t dri_sid_mem_compare(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                            uint64_t addr_a, uint64_t addr_b, uint64_t len,
                            uint64_t *out_first_diff, uint8_t *out_equal) {
    size_t off_a = 0u;
    size_t off_b = 0u;
    int32_t rc;
    uint64_t i;
    if (!out_first_diff || !out_equal) return DRI_ERR_INVALID;

    rc = _sid_check_span(ctx, caller_ring, addr_a, len, 0u, 0u, &off_a);
    if (rc != DRI_OK) return rc;
    rc = _sid_check_span(ctx, caller_ring, addr_b, len, 0u, 0u, &off_b);
    if (rc != DRI_OK) return rc;

    for (i = 0u; i < len; ++i) {
        if (ctx->vmem[off_a + (size_t)i] != ctx->vmem[off_b + (size_t)i]) {
            *out_first_diff = i;
            *out_equal = 0u;
            return DRI_OK;
        }
    }
    *out_first_diff = len;
    *out_equal = 1u;
    return DRI_OK;
}

int32_t dri_sid_mem_read(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t addr, uint8_t *out_buf, uint64_t len) {
    size_t off = 0u;
    int32_t rc;
    if (!out_buf) return DRI_ERR_INVALID;
    rc = _sid_check_span(ctx, caller_ring, addr, len, 0u, 0u, &off);
    if (rc != DRI_OK) return rc;
    memcpy(out_buf, &ctx->vmem[off], (size_t)len);
    return DRI_OK;
}

int32_t dri_sid_mem_write(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                          uint64_t addr, const uint8_t *src_buf, uint64_t len) {
    size_t off = 0u;
    int32_t rc;
    if (!src_buf) return DRI_ERR_INVALID;
    rc = _sid_check_span(ctx, caller_ring, addr, len, 1u, 0u, &off);
    if (rc != DRI_OK) return rc;
    memcpy(&ctx->vmem[off], src_buf, (size_t)len);
    return DRI_OK;
}
