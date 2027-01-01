#include "dri_atari_blitter.h"

/* Zero-libc internal byte zeroing */
static void blt_zero(void *ptr, size_t n) {
    uint8_t *p = (uint8_t *)ptr;
    size_t i;
    for (i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

/* Sign-extend signed 15-bit even increment (bit 0 forced 0) */
static int16_t mask_even_inc(int16_t v) {
    uint16_t u = (uint16_t)v;
    u &= 0xFFFEu;
    return (int16_t)u;
}

/* Mask 23-bit word-aligned Atari ST address */
static uint32_t mask_addr23(uint32_t addr) {
    return addr & 0x00FFFFFEu;
}

/* Add signed 16-bit byte delta to 23-bit word address without signed overflow UB */
static uint32_t addr23_add(uint32_t addr, int16_t delta) {
    uint32_t udelta = (uint32_t)(int32_t)delta;
    return (addr + udelta) & 0x00FFFFFEu;
}

/* Big-endian 16-bit RAM access (Motorola 68000 / Atari ST bus order) */
static int32_t ram_read_be16(const uint8_t *ram, uint32_t ram_size, uint32_t addr, uint16_t *out) {
    if (!ram || !out) return DRI_BLIT_ERR_INVAL;
    if (addr >= ram_size || (ram_size - addr) < 2u) return DRI_BLIT_ERR_BOUNDS;
    *out = (uint16_t)(((uint16_t)ram[addr] << 8) | (uint16_t)ram[addr + 1u]);
    return DRI_BLIT_OK;
}

static int32_t ram_write_be16(uint8_t *ram, uint32_t ram_size, uint32_t addr, uint16_t val) {
    if (!ram) return DRI_BLIT_ERR_INVAL;
    if (addr >= ram_size || (ram_size - addr) < 2u) return DRI_BLIT_ERR_BOUNDS;
    ram[addr]      = (uint8_t)((val >> 8) & 0xFFu);
    ram[addr + 1u] = (uint8_t)(val & 0xFFu);
    return DRI_BLIT_OK;
}

size_t dri_blitter_size(void) {
    return sizeof(dri_blitter_t);
}

int32_t dri_blitter_init(dri_blitter_t *blt) {
    if (!blt) return DRI_BLIT_ERR_INVAL;
    blt_zero(blt, sizeof(*blt));
    blt->endmask1 = 0xFFFFu;
    blt->endmask2 = 0xFFFFu;
    blt->endmask3 = 0xFFFFu;
    blt->hop      = DRI_BLIT_HOP_SOURCE;
    blt->op       = 3u; /* Replace (S) */
    blt->advisory_only               = 1u;
    blt->clinical_action_authorized  = 0u;
    blt->cure_claim                  = 0u;
    blt->wet_lab_validation_required = 1u;
    blt->sentience_claimed           = 0u;
    blt->zoe_clone_claimed           = 0u;
    blt->l5_agi_qualified            = 0u;
    return DRI_BLIT_OK;
}

uint16_t dri_blitter_eval_hop(uint8_t hop, uint16_t src, uint16_t halftone_word) {
    switch (hop & 0x03u) {
        case DRI_BLIT_HOP_ONES:       return 0xFFFFu;
        case DRI_BLIT_HOP_HALFTONE:   return halftone_word;
        case DRI_BLIT_HOP_SOURCE:     return src;
        case DRI_BLIT_HOP_SRC_AND_HT: return (uint16_t)(src & halftone_word);
        default:                      return src;
    }
}

/* Exact Atari ST BLiTTER $FF8A3B OP truth table (bit 3=~s&~d, 2=~s&d, 1=s&~d, 0=s&d) */
uint16_t dri_blitter_eval_op(uint8_t op, uint16_t s, uint16_t d) {
    switch (op & 0x0Fu) {
        case 0x0u: return 0x0000u;
        case 0x1u: return (uint16_t)(s & d);
        case 0x2u: return (uint16_t)(s & (uint16_t)(~d));
        case 0x3u: return s;
        case 0x4u: return (uint16_t)((uint16_t)(~s) & d);
        case 0x5u: return d;
        case 0x6u: return (uint16_t)(s ^ d);
        case 0x7u: return (uint16_t)(s | d);
        case 0x8u: return (uint16_t)((uint16_t)(~s) & (uint16_t)(~d));
        case 0x9u: return (uint16_t)((uint16_t)(~s) ^ d);
        case 0xAu: return (uint16_t)(~d);
        case 0xBu: return (uint16_t)(s | (uint16_t)(~d));
        case 0xCu: return (uint16_t)(~s);
        case 0xDu: return (uint16_t)((uint16_t)(~s) | d);
        case 0xEu: return (uint16_t)((uint16_t)(~s) | (uint16_t)(~d));
        case 0xFu: return 0xFFFFu;
        default:   return s;
    }
}

int32_t dri_blitter_op_needs_dst(uint8_t op) {
    uint8_t m = op & 0x0Fu;
    if (m == 0x0u || m == 0x3u || m == 0xCu || m == 0xFu) {
        return 0;
    }
    return 1;
}

/* Exact Appendix A 3-bit skew_flags[0..7] LUT */
uint8_t dri_blitter_skew_flags(uint8_t src_x_mod16, uint8_t dst_x_mod16,
                               uint16_t src_span_words, uint16_t dst_span_words) {
    static const uint8_t k_lut[8] = {
        DRI_BLIT_SKEW_NFSR,                        /* 0: multi-dst, spans!=, Sx<=Dx */
        DRI_BLIT_SKEW_FXSR,                        /* 1: multi-dst, spans!=, Sx>Dx  */
        0x00u,                                     /* 2: multi-dst, spans==, Sx<=Dx */
        (uint8_t)(DRI_BLIT_SKEW_FXSR | DRI_BLIT_SKEW_NFSR), /* 3: multi-dst, spans==, Sx>Dx */
        0x00u,                                     /* 4: 1-word dst, spans!=, Sx<=Dx (impossible) */
        DRI_BLIT_SKEW_FXSR,                        /* 5: 1-word dst, spans!=, Sx>Dx  */
        0x00u,                                     /* 6: 1-word dst, spans==, Sx<=Dx */
        0x00u                                      /* 7: 1-word dst, spans==, Sx>Dx  */
    };
    uint8_t idx = 0u;
    if ((src_x_mod16 & 0x0Fu) > (dst_x_mod16 & 0x0Fu)) idx |= 1u;
    if (src_span_words == dst_span_words)              idx |= 2u;
    if (dst_span_words == 1u)                          idx |= 4u;
    return k_lut[idx];
}

void dri_blitter_calc_endmasks(uint16_t dst_xmin, uint16_t width,
                               uint16_t *out_em1, uint16_t *out_em2, uint16_t *out_em3) {
    uint16_t dst_xmax;
    uint16_t lf, rt;
    uint16_t w_start, w_end;
    if (width == 0u) {
        if (out_em1) *out_em1 = 0u;
        if (out_em2) *out_em2 = 0u;
        if (out_em3) *out_em3 = 0u;
        return;
    }
    dst_xmax = (uint16_t)(dst_xmin + width - 1u);
    lf = (uint16_t)(0xFFFFu >> (dst_xmin & 0x0Fu));
    rt = (uint16_t)(~(uint16_t)(0x7FFFu >> (dst_xmax & 0x0Fu)));
    w_start = (uint16_t)(dst_xmin >> 4);
    w_end   = (uint16_t)(dst_xmax >> 4);
    if (w_start == w_end) {
        if (out_em1) *out_em1 = (uint16_t)(lf & rt);
        if (out_em2) *out_em2 = 0xFFFFu;
        if (out_em3) *out_em3 = 0xFFFFu;
    } else {
        if (out_em1) *out_em1 = lf;
        if (out_em2) *out_em2 = 0xFFFFu;
        if (out_em3) *out_em3 = rt;
    }
}

int32_t dri_blitter_write_u16(dri_blitter_t *blt, uint32_t offset, uint16_t val) {
    if (!blt || (offset & 1u) != 0u || offset >= DRI_BLIT_REG_HOP) {
        return DRI_BLIT_ERR_INVAL;
    }
    if (offset < 0x20u) {
        blt->halftone[offset >> 1] = val;
        return DRI_BLIT_OK;
    }
    switch (offset) {
        case DRI_BLIT_REG_SRC_XINC: blt->src_xinc = mask_even_inc((int16_t)val); break;
        case DRI_BLIT_REG_SRC_YINC: blt->src_yinc = mask_even_inc((int16_t)val); break;
        case DRI_BLIT_REG_SRC_ADDR:
            blt->src_addr = mask_addr23((blt->src_addr & 0x0000FFFFu) | ((uint32_t)val << 16));
            break;
        case DRI_BLIT_REG_SRC_ADDR + 2u:
            blt->src_addr = mask_addr23((blt->src_addr & 0x00FF0000u) | (uint32_t)val);
            break;
        case DRI_BLIT_REG_ENDMASK1: blt->endmask1 = val; break;
        case DRI_BLIT_REG_ENDMASK2: blt->endmask2 = val; break;
        case DRI_BLIT_REG_ENDMASK3: blt->endmask3 = val; break;
        case DRI_BLIT_REG_DST_XINC: blt->dst_xinc = mask_even_inc((int16_t)val); break;
        case DRI_BLIT_REG_DST_YINC: blt->dst_yinc = mask_even_inc((int16_t)val); break;
        case DRI_BLIT_REG_DST_ADDR:
            blt->dst_addr = mask_addr23((blt->dst_addr & 0x0000FFFFu) | ((uint32_t)val << 16));
            break;
        case DRI_BLIT_REG_DST_ADDR + 2u:
            blt->dst_addr = mask_addr23((blt->dst_addr & 0x00FF0000u) | (uint32_t)val);
            break;
        case DRI_BLIT_REG_X_COUNT:
            blt->x_count_reload = val;
            blt->x_count_cur    = val;
            break;
        case DRI_BLIT_REG_Y_COUNT:
            blt->y_count = val;
            break;
        default:
            return DRI_BLIT_ERR_INVAL;
    }
    return DRI_BLIT_OK;
}

int32_t dri_blitter_read_u16(const dri_blitter_t *blt, uint32_t offset, uint16_t *out_val) {
    if (!blt || !out_val || (offset & 1u) != 0u || offset >= DRI_BLIT_REG_HOP) {
        return DRI_BLIT_ERR_INVAL;
    }
    if (offset < 0x20u) {
        *out_val = blt->halftone[offset >> 1];
        return DRI_BLIT_OK;
    }
    switch (offset) {
        case DRI_BLIT_REG_SRC_XINC:      *out_val = (uint16_t)blt->src_xinc; break;
        case DRI_BLIT_REG_SRC_YINC:      *out_val = (uint16_t)blt->src_yinc; break;
        case DRI_BLIT_REG_SRC_ADDR:      *out_val = (uint16_t)((blt->src_addr >> 16) & 0x00FFu); break;
        case DRI_BLIT_REG_SRC_ADDR + 2u: *out_val = (uint16_t)(blt->src_addr & 0xFFFEu); break;
        case DRI_BLIT_REG_ENDMASK1:      *out_val = blt->endmask1; break;
        case DRI_BLIT_REG_ENDMASK2:      *out_val = blt->endmask2; break;
        case DRI_BLIT_REG_ENDMASK3:      *out_val = blt->endmask3; break;
        case DRI_BLIT_REG_DST_XINC:      *out_val = (uint16_t)blt->dst_xinc; break;
        case DRI_BLIT_REG_DST_YINC:      *out_val = (uint16_t)blt->dst_yinc; break;
        case DRI_BLIT_REG_DST_ADDR:      *out_val = (uint16_t)((blt->dst_addr >> 16) & 0x00FFu); break;
        case DRI_BLIT_REG_DST_ADDR + 2u: *out_val = (uint16_t)(blt->dst_addr & 0xFFFEu); break;
        case DRI_BLIT_REG_X_COUNT:       *out_val = blt->x_count_cur; break;
        case DRI_BLIT_REG_Y_COUNT:       *out_val = blt->y_count; break;
        default:                         return DRI_BLIT_ERR_INVAL;
    }
    return DRI_BLIT_OK;
}

int32_t dri_blitter_write_u32(dri_blitter_t *blt, uint32_t offset, uint32_t val) {
    if (!blt) return DRI_BLIT_ERR_INVAL;
    if (offset == DRI_BLIT_REG_SRC_ADDR) {
        blt->src_addr = mask_addr23(val);
        return DRI_BLIT_OK;
    }
    if (offset == DRI_BLIT_REG_DST_ADDR) {
        blt->dst_addr = mask_addr23(val);
        return DRI_BLIT_OK;
    }
    return DRI_BLIT_ERR_INVAL;
}

int32_t dri_blitter_read_u32(const dri_blitter_t *blt, uint32_t offset, uint32_t *out_val) {
    if (!blt || !out_val) return DRI_BLIT_ERR_INVAL;
    if (offset == DRI_BLIT_REG_SRC_ADDR) {
        *out_val = mask_addr23(blt->src_addr);
        return DRI_BLIT_OK;
    }
    if (offset == DRI_BLIT_REG_DST_ADDR) {
        *out_val = mask_addr23(blt->dst_addr);
        return DRI_BLIT_OK;
    }
    return DRI_BLIT_ERR_INVAL;
}

int32_t dri_blitter_write_u8(dri_blitter_t *blt, uint32_t offset, uint8_t val) {
    if (!blt) return DRI_BLIT_ERR_INVAL;
    if (offset < DRI_BLIT_REG_HOP) {
        return DRI_BLIT_ERR_WIDTH; /* Atari ST BLiTTER forbids byte access to word regs */
    }
    switch (offset) {
        case DRI_BLIT_REG_HOP:
            blt->hop = (uint8_t)(val & 0x03u);
            return DRI_BLIT_OK;
        case DRI_BLIT_REG_OP:
            blt->op = (uint8_t)(val & 0x0Fu);
            return DRI_BLIT_OK;
        case DRI_BLIT_REG_LINE_CTRL:
            blt->line_ctrl = (uint8_t)(val & 0xEFu); /* bit 4 unused -> 0 */
            if ((val & DRI_BLIT_LINE_BUSY) != 0u) {
                if (blt->y_count == 0u) {
                    blt->line_ctrl &= (uint8_t)(~DRI_BLIT_LINE_BUSY);
                } else {
                    blt->x_count_cur  = blt->x_count_reload;
                    blt->line_started = 0u;
                }
            }
            return DRI_BLIT_OK;
        case DRI_BLIT_REG_SKEW:
            blt->skew = (uint8_t)(val & 0xCFu); /* bits 5:4 unused -> 0 */
            return DRI_BLIT_OK;
        default:
            return DRI_BLIT_ERR_INVAL;
    }
}

int32_t dri_blitter_read_u8(const dri_blitter_t *blt, uint32_t offset, uint8_t *out_val) {
    if (!blt || !out_val) return DRI_BLIT_ERR_INVAL;
    if (offset < DRI_BLIT_REG_HOP) return DRI_BLIT_ERR_WIDTH;
    switch (offset) {
        case DRI_BLIT_REG_HOP:       *out_val = (uint8_t)(blt->hop & 0x03u); return DRI_BLIT_OK;
        case DRI_BLIT_REG_OP:        *out_val = (uint8_t)(blt->op & 0x0Fu); return DRI_BLIT_OK;
        case DRI_BLIT_REG_LINE_CTRL: *out_val = (uint8_t)(blt->line_ctrl & 0xEFu); return DRI_BLIT_OK;
        case DRI_BLIT_REG_SKEW:      *out_val = (uint8_t)(blt->skew & 0xCFu); return DRI_BLIT_OK;
        default:                     return DRI_BLIT_ERR_INVAL;
    }
}

int32_t dri_blitter_isr_pause(dri_blitter_t *blt) {
    if (!blt) return DRI_BLIT_ERR_INVAL;
    if (blt->isr_paused) return DRI_BLIT_ERR_BUSY;
    blt->isr_saved_busy = (uint8_t)((blt->line_ctrl & DRI_BLIT_LINE_BUSY) ? 1u : 0u);
    blt->line_ctrl     &= (uint8_t)(~DRI_BLIT_LINE_BUSY);
    blt->isr_paused     = 1u;
    return DRI_BLIT_OK;
}

int32_t dri_blitter_isr_restore(dri_blitter_t *blt) {
    if (!blt || !blt->isr_paused) return DRI_BLIT_ERR_INVAL;
    if (blt->isr_saved_busy && blt->y_count != 0u) {
        blt->line_ctrl |= DRI_BLIT_LINE_BUSY;
    }
    blt->isr_saved_busy = 0u;
    blt->isr_paused     = 0u;
    return DRI_BLIT_OK;
}

/* Fetch one source word into the 32-bit shift latch per Src_Xinc direction */
static int32_t fetch_source_word(dri_blitter_t *blt, const uint8_t *ram, uint32_t ram_size,
                                 int32_t is_last_src_of_line) {
    uint16_t w = 0u;
    int32_t rc = ram_read_be16(ram, ram_size, blt->src_addr, &w);
    if (rc != DRI_BLIT_OK) return rc;
    blt->src_reads++;
    blt->cycles_total += 4u;
    if (blt->src_xinc >= 0) {
        blt->latch_hi = blt->latch_lo;
        blt->latch_lo = w;
    } else {
        blt->latch_lo = blt->latch_hi;
        blt->latch_hi = w;
    }
    blt->src_addr = addr23_add(blt->src_addr, is_last_src_of_line ? blt->src_yinc : blt->src_xinc);
    return DRI_BLIT_OK;
}

/* Execute one destination word transfer matching Atari ST BLiTTER hardware pipeline */
int32_t dri_blitter_step_word(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size) {
    uint32_t x_total, x_cur;
    int32_t  is_first, is_last, need_src, do_fxsr, do_nfsr;
    uint16_t mask, shifted_src, ht_word, hop_out, dst_old = 0u, op_out, dst_new;
    uint8_t  skew_amt, ht_idx, line_num;
    int32_t  need_dst_read, rc;

    if (!blt || !ram) return DRI_BLIT_ERR_INVAL;
    if ((blt->line_ctrl & DRI_BLIT_LINE_BUSY) == 0u || blt->y_count == 0u) {
        return DRI_BLIT_OK;
    }

    x_total  = (blt->x_count_reload == 0u) ? 65536u : (uint32_t)blt->x_count_reload;
    x_cur    = (blt->x_count_cur == 0u) ? 65536u : (uint32_t)blt->x_count_cur;
    is_first = (blt->line_started == 0u) ? 1 : 0;
    is_last  = (x_cur == 1u) ? 1 : 0;
    need_src = ((blt->hop & 0x02u) != 0u || (blt->line_ctrl & DRI_BLIT_LINE_SMUDGE) != 0u) ? 1 : 0;
    do_fxsr  = ((blt->skew & DRI_BLIT_SKEW_FXSR) != 0u) ? 1 : 0;
    do_nfsr  = ((blt->skew & DRI_BLIT_SKEW_NFSR) != 0u) ? 1 : 0;

    /* 1. FXSR pre-fetch at start of scanline */
    if (is_first && need_src && do_fxsr) {
        /* If 1-word line with FXSR + NFSR, FXSR itself is the last source read */
        int32_t fxsr_is_last = (is_last && do_nfsr) ? 1 : 0;
        rc = fetch_source_word(blt, ram, ram_size, fxsr_is_last);
        if (rc != DRI_BLIT_OK) return rc;
    }

    /* 2. Normal source read OR NFSR flush shift on last word of line */
    if (need_src) {
        if (is_last && do_nfsr) {
            /* NFSR suppresses final source RAM read but STILL shifts latch */
            if (blt->src_xinc >= 0) {
                blt->latch_hi = blt->latch_lo;
            } else {
                blt->latch_lo = blt->latch_hi;
            }
        } else {
            /* Next source read is the last source read if is_last OR (x_cur==2 && do_nfsr) */
            int32_t last_src = (is_last || (x_cur == 2u && do_nfsr)) ? 1 : 0;
            rc = fetch_source_word(blt, ram, ram_size, last_src);
            if (rc != DRI_BLIT_OK) return rc;
        }
    }

    /* 3. 32-bit barrel shifter right-shift by SKEW (0..15) */
    skew_amt = (uint8_t)(blt->skew & DRI_BLIT_SKEW_MASK);
    {
        uint32_t combined = ((uint32_t)blt->latch_hi << 16) | (uint32_t)blt->latch_lo;
        shifted_src = (uint16_t)((combined >> skew_amt) & 0xFFFFu);
    }

    /* 4. Halftone lookup (SMUDGE overrides LINE_NUM with low 4 bits of skewed source) */
    line_num = (uint8_t)(blt->line_ctrl & DRI_BLIT_LINE_MASK);
    ht_idx   = ((blt->line_ctrl & DRI_BLIT_LINE_SMUDGE) != 0u) ? (uint8_t)(shifted_src & 0x0Fu) : line_num;
    ht_word  = blt->halftone[ht_idx];

    /* 5. HOP stage */
    hop_out = dri_blitter_eval_hop(blt->hop, shifted_src, ht_word);

    /* 6. Active ENDMASK selection */
    if (x_total == 1u || is_first) {
        mask = blt->endmask1;
    } else if (is_last) {
        mask = blt->endmask3;
    } else {
        mask = blt->endmask2;
    }

    /* 7. Destination RMW read (Note: Atari BLiTTER hardware ALWAYS forces RMW on NFSR last word!) */
    need_dst_read = (mask != 0xFFFFu || dri_blitter_op_needs_dst(blt->op) || (is_last && do_nfsr)) ? 1 : 0;
    if (need_dst_read) {
        rc = ram_read_be16(ram, ram_size, blt->dst_addr, &dst_old);
        if (rc != DRI_BLIT_OK) return rc;
        blt->dst_rmw_reads++;
        blt->cycles_total += 4u;
    }

    /* 8. 16-OP Boolean ALU + Endmask merge + Destination write */
    op_out  = dri_blitter_eval_op(blt->op, hop_out, dst_old);
    dst_new = (uint16_t)((op_out & mask) | (dst_old & (uint16_t)(~mask)));
    rc = ram_write_be16(ram, ram_size, blt->dst_addr, dst_new);
    if (rc != DRI_BLIT_OK) return rc;
    blt->dst_writes++;
    blt->cycles_total += 4u;

    /* 9. Advance destination address, X_Count, Y_Count, and Halftone Line_Num */
    if (is_last) {
        blt->dst_addr     = addr23_add(blt->dst_addr, blt->dst_yinc);
        blt->x_count_cur  = blt->x_count_reload;
        blt->line_started = 0u;
        blt->y_count      = (uint16_t)(blt->y_count - 1u);
        if (blt->dst_yinc >= 0) {
            line_num = (uint8_t)((line_num + 1u) & 0x0Fu);
        } else {
            line_num = (uint8_t)((line_num - 1u) & 0x0Fu);
        }
        blt->line_ctrl = (uint8_t)((blt->line_ctrl & 0xF0u) | line_num);
        if (blt->y_count == 0u) {
            blt->line_ctrl &= (uint8_t)(~DRI_BLIT_LINE_BUSY);
        }
    } else {
        blt->dst_addr     = addr23_add(blt->dst_addr, blt->dst_xinc);
        blt->x_count_cur  = (uint16_t)(x_cur - 1u);
        blt->line_started = 1u;
    }

    return DRI_BLIT_OK;
}

int32_t dri_blitter_run(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size, uint32_t max_words) {
    uint32_t steps = 0u;
    uint32_t burst_start_cyc;
    if (!blt || !ram) return DRI_BLIT_ERR_INVAL;
    if (max_words == 0u) max_words = 1048576u;
    burst_start_cyc = blt->cycles_total;
    while ((blt->line_ctrl & DRI_BLIT_LINE_BUSY) != 0u && steps < max_words) {
        int32_t rc = dri_blitter_step_word(blt, ram, ram_size);
        if (rc != DRI_BLIT_OK) return rc;
        steps++;
        if ((blt->line_ctrl & DRI_BLIT_LINE_HOG) == 0u &&
            (blt->line_ctrl & DRI_BLIT_LINE_BUSY) != 0u &&
            (blt->cycles_total - burst_start_cyc) >= DRI_BLIT_SHARED_CYCLES) {
            blt->bus_yields++;
            blt->cycles_total += DRI_BLIT_SHARED_CYCLES; /* 64-cycle CPU share */
            burst_start_cyc = blt->cycles_total;
        }
    }
    return DRI_BLIT_OK;
}

/* Models Appendix B 7-cycle premature restart idiom: bset #7,(a2); nop; bne restart */
int32_t dri_blitter_restart_7cycle(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size,
                                   uint32_t max_bursts, uint32_t *out_restarts) {
    uint32_t restarts = 0u;
    if (!blt || !ram) return DRI_BLIT_ERR_INVAL;
    if (max_bursts == 0u) max_bursts = 65536u;
    blt->line_ctrl &= (uint8_t)(~DRI_BLIT_LINE_HOG); /* Shared mode required for interrupt servicing */
    while ((blt->line_ctrl & DRI_BLIT_LINE_BUSY) != 0u && restarts < max_bursts) {
        uint32_t start_cyc = blt->cycles_total;
        while ((blt->line_ctrl & DRI_BLIT_LINE_BUSY) != 0u &&
               (blt->cycles_total - start_cyc) < DRI_BLIT_SHARED_CYCLES) {
            int32_t rc = dri_blitter_step_word(blt, ram, ram_size);
            if (rc != DRI_BLIT_OK) return rc;
        }
        if ((blt->line_ctrl & DRI_BLIT_LINE_BUSY) != 0u) {
            blt->bus_yields++;
            blt->cycles_total += 7u; /* 7-cycle premature restart instead of 64-cycle wait */
            restarts++;
        }
    }
    if (out_restarts) *out_restarts = restarts;
    return DRI_BLIT_OK;
}

/* Exact Appendix A BLiT_iT multi-plane driver with overlap direction detection */
int32_t dri_blitter_blit_it(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size,
                            const dri_blit_it_params_t *p) {
    uint16_t src_xmax, dst_xmax, src_w0, src_w1, dst_w0, dst_w1;
    uint16_t src_span, dst_span, em1, em2, em3;
    uint8_t  skew_amt, sflags;
    uint32_t src_base, dst_base;
    int32_t  reverse_scan;
    uint16_t plane;

    if (!blt || !ram || !p) return DRI_BLIT_ERR_INVAL;
    if (p->width == 0u || p->height == 0u || p->planes == 0u) return DRI_BLIT_OK;
    if (p->src_xmin < 0 || p->src_ymin < 0 || p->dst_xmin < 0 || p->dst_ymin < 0) {
        return DRI_BLIT_ERR_INVAL;
    }

    src_xmax = (uint16_t)((uint16_t)p->src_xmin + p->width - 1u);
    dst_xmax = (uint16_t)((uint16_t)p->dst_xmin + p->width - 1u);
    src_w0   = (uint16_t)((uint16_t)p->src_xmin >> 4);
    src_w1   = (uint16_t)(src_xmax >> 4);
    dst_w0   = (uint16_t)((uint16_t)p->dst_xmin >> 4);
    dst_w1   = (uint16_t)(dst_xmax >> 4);
    src_span = (uint16_t)(src_w1 - src_w0 + 1u);
    dst_span = (uint16_t)(dst_w1 - dst_w0 + 1u);

    dri_blitter_calc_endmasks((uint16_t)p->dst_xmin, p->width, &em1, &em2, &em3);
    skew_amt = (uint8_t)(((uint16_t)p->dst_xmin - (uint16_t)p->src_xmin) & 0x0Fu);
    sflags   = dri_blitter_skew_flags((uint8_t)(p->src_xmin & 0x0Fu),
                                      (uint8_t)(p->dst_xmin & 0x0Fu),
                                      src_span, dst_span);

    src_base = mask_addr23(p->src_form +
                           (uint32_t)(uint16_t)p->src_ymin * (uint32_t)(uint16_t)p->src_nxln +
                           (uint32_t)src_w0 * (uint32_t)(uint16_t)p->src_nxwd);
    dst_base = mask_addr23(p->dst_form +
                           (uint32_t)(uint16_t)p->dst_ymin * (uint32_t)(uint16_t)p->dst_nxln +
                           (uint32_t)dst_w0 * (uint32_t)(uint16_t)p->dst_nxwd);

    /* Overlap check: if same surface and dst > src, scan bottom-right to top-left */
    reverse_scan = (p->src_form == p->dst_form && dst_base > src_base) ? 1 : 0;

    for (plane = 0u; plane < p->planes; ++plane) {
        uint32_t p_src, p_dst;
        int16_t  sxinc, syinc, dxinc, dyinc;
        uint16_t use_em1 = em1, use_em2 = em2, use_em3 = em3;
        uint8_t  use_skew;

        if (!reverse_scan) {
            p_src = mask_addr23(src_base + (uint32_t)plane * (uint32_t)(uint16_t)p->src_nxpl);
            p_dst = mask_addr23(dst_base + (uint32_t)plane * (uint32_t)(uint16_t)p->dst_nxpl);
            sxinc = p->src_nxwd;
            syinc = (int16_t)((int32_t)p->src_nxln - (int32_t)p->src_nxwd * (int32_t)(src_w1 - src_w0));
            dxinc = p->dst_nxwd;
            dyinc = (int16_t)((int32_t)p->dst_nxln - (int32_t)p->dst_nxwd * (int32_t)(dst_w1 - dst_w0));
            use_skew = (uint8_t)(sflags | skew_amt);
        } else {
            uint16_t src_ymax = (uint16_t)((uint16_t)p->src_ymin + p->height - 1u);
            uint16_t dst_ymax = (uint16_t)((uint16_t)p->dst_ymin + p->height - 1u);
            uint8_t  rev_flags = 0u;
            /* Mirror endmasks for right-to-left scan */
            if (dst_span > 1u) {
                use_em1 = em3;
                use_em3 = em1;
            }
            /* Reverse scan FXSR/NFSR logic (mirror of left-to-right spans) */
            if (dst_span == 1u) {
                if (src_span > 1u) rev_flags = DRI_BLIT_SKEW_FXSR;
            } else if (src_span > dst_span) {
                rev_flags = DRI_BLIT_SKEW_FXSR;
            } else if (src_span < dst_span) {
                rev_flags = DRI_BLIT_SKEW_NFSR;
            } else if ((uint8_t)(p->src_xmin & 0x0Fu) < (uint8_t)(p->dst_xmin & 0x0Fu)) {
                rev_flags = (uint8_t)(DRI_BLIT_SKEW_FXSR | DRI_BLIT_SKEW_NFSR);
            }
            p_src = mask_addr23(p->src_form +
                                (uint32_t)src_ymax * (uint32_t)(uint16_t)p->src_nxln +
                                (uint32_t)src_w1 * (uint32_t)(uint16_t)p->src_nxwd +
                                (uint32_t)plane * (uint32_t)(uint16_t)p->src_nxpl);
            p_dst = mask_addr23(p->dst_form +
                                (uint32_t)dst_ymax * (uint32_t)(uint16_t)p->dst_nxln +
                                (uint32_t)dst_w1 * (uint32_t)(uint16_t)p->dst_nxwd +
                                (uint32_t)plane * (uint32_t)(uint16_t)p->dst_nxpl);
            sxinc = (int16_t)(-(int32_t)p->src_nxwd);
            syinc = (int16_t)(-(int32_t)p->src_nxln + (int32_t)p->src_nxwd * (int32_t)(src_w1 - src_w0));
            dxinc = (int16_t)(-(int32_t)p->dst_nxwd);
            dyinc = (int16_t)(-(int32_t)p->dst_nxln + (int32_t)p->dst_nxwd * (int32_t)(dst_w1 - dst_w0));
            use_skew = (uint8_t)(rev_flags | skew_amt);
        }

        dri_blitter_write_u16(blt, DRI_BLIT_REG_SRC_XINC, (uint16_t)sxinc);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_SRC_YINC, (uint16_t)syinc);
        dri_blitter_write_u32(blt, DRI_BLIT_REG_SRC_ADDR, p_src);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_ENDMASK1, use_em1);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_ENDMASK2, use_em2);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_ENDMASK3, use_em3);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_DST_XINC, (uint16_t)dxinc);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_DST_YINC, (uint16_t)dyinc);
        dri_blitter_write_u32(blt, DRI_BLIT_REG_DST_ADDR, p_dst);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_X_COUNT, dst_span);
        dri_blitter_write_u16(blt, DRI_BLIT_REG_Y_COUNT, p->height);
        dri_blitter_write_u8(blt, DRI_BLIT_REG_HOP, p->hop);
        dri_blitter_write_u8(blt, DRI_BLIT_REG_OP, p->op);
        dri_blitter_write_u8(blt, DRI_BLIT_REG_SKEW, use_skew);

        {
            uint8_t ctrl = (uint8_t)(DRI_BLIT_LINE_BUSY |
                                     (p->hog ? DRI_BLIT_LINE_HOG : 0u) |
                                     (p->smudge ? DRI_BLIT_LINE_SMUDGE : 0u) |
                                     ((uint8_t)(reverse_scan ? ((p->dst_ymin + p->height - 1u) & 0x0Fu)
                                                             : ((uint16_t)p->dst_ymin & 0x0Fu))));
            int32_t rc;
            dri_blitter_write_u8(blt, DRI_BLIT_REG_LINE_CTRL, ctrl);
            rc = dri_blitter_run(blt, ram, ram_size, 0u);
            if (rc != DRI_BLIT_OK) return rc;
        }
    }
    return DRI_BLIT_OK;
}
