#ifndef ZOE_DRI_ATARI_BLITTER_H
#define ZOE_DRI_ATARI_BLITTER_H

/*
 * Zero-Heap Freestanding C99 Atari ST BLiTTER Hardware Engine ($FF8A00..$FF8A3D)
 * Grounded in Atari Corp., "User Manual for the Atari ST Bit-Block Transfer
 * Processor (BLiTTER)" (15 June 1987, blit/blitter.man + Appendix A/B).
 *
 * Implements exact register-level and pipeline-level semantics:
 *   - 16x16 Halftone RAM ($FF8A00..$FF8A1E)
 *   - Signed 15-bit even Src/Dst X/Y increments ($FF8A20/$22/$2E/$30)
 *   - 23-bit word-aligned Src/Dst addresses ($FF8A24/$FF8A32)
 *   - Endmask 1 / 2 / 3 destination bit preservation ($FF8A28/$2A/$2C)
 *   - X_Count / Y_Count (0 encodes 65536, bounded by caller RAM window)
 *   - HOP (0=all-1s, 1=halftone, 2=source, 3=source & halftone)
 *   - All 16 Boolean OP rules ($FF8A3B, bit3=~s&~d .. bit0=s&d)
 *   - Line_Num[3:0], SMUDGE (bit 5), HOG (bit 6), BUSY (bit 7) ($FF8A3C)
 *   - SKEW[3:0], NFSR (bit 6), FXSR (bit 7) ($FF8A3D)
 *   - Exact NFSR-forces-RMW hardware quirk on final write of every scanline
 *   - Exact 64-cycle shared-bus yield accounting & 7-cycle premature restart
 *   - Exact Appendix A BLiT_iT 34-byte setup helper + 3-bit skew_flags[0..7] LUT
 *   - Safe ISR BUSY pause/restore helpers
 *
 * Constitutional Invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_BLIT_OK             0
#define DRI_BLIT_ERR_INVAL     -1
#define DRI_BLIT_ERR_WIDTH     -2  /* Byte access attempted on word-only reg */
#define DRI_BLIT_ERR_BOUNDS    -3  /* Address outside caller RAM window */
#define DRI_BLIT_ERR_BUSY      -4  /* Re-entry attempted while BUSY */

/* Register byte offsets relative to base $FF8A00 */
#define DRI_BLIT_BASE_ADDR      0x00FF8A00u
#define DRI_BLIT_REG_HALFTONE   0x00u  /* 0x00..0x1E: 16 x uint16 */
#define DRI_BLIT_REG_SRC_XINC   0x20u
#define DRI_BLIT_REG_SRC_YINC   0x22u
#define DRI_BLIT_REG_SRC_ADDR   0x24u  /* 32-bit (23-bit word-aligned) */
#define DRI_BLIT_REG_ENDMASK1   0x28u
#define DRI_BLIT_REG_ENDMASK2   0x2Au
#define DRI_BLIT_REG_ENDMASK3   0x2Cu
#define DRI_BLIT_REG_DST_XINC   0x2Eu
#define DRI_BLIT_REG_DST_YINC   0x30u
#define DRI_BLIT_REG_DST_ADDR   0x32u  /* 32-bit (23-bit word-aligned) */
#define DRI_BLIT_REG_X_COUNT    0x36u
#define DRI_BLIT_REG_Y_COUNT    0x38u
#define DRI_BLIT_REG_HOP        0x3Au  /* byte */
#define DRI_BLIT_REG_OP         0x3Bu  /* byte */
#define DRI_BLIT_REG_LINE_CTRL  0x3Cu  /* byte */
#define DRI_BLIT_REG_SKEW       0x3Du  /* byte */
#define DRI_BLIT_REG_SPACE_SIZE 0x3Eu

/* HOP modes ($FF8A3A) */
#define DRI_BLIT_HOP_ONES       0u
#define DRI_BLIT_HOP_HALFTONE   1u
#define DRI_BLIT_HOP_SOURCE     2u
#define DRI_BLIT_HOP_SRC_AND_HT 3u

/* LINE_CTRL bits ($FF8A3C) */
#define DRI_BLIT_LINE_MASK      0x0Fu
#define DRI_BLIT_LINE_SMUDGE    0x20u
#define DRI_BLIT_LINE_HOG       0x40u
#define DRI_BLIT_LINE_BUSY      0x80u

/* SKEW bits ($FF8A3D) */
#define DRI_BLIT_SKEW_MASK      0x0Fu
#define DRI_BLIT_SKEW_NFSR      0x40u
#define DRI_BLIT_SKEW_FXSR      0x80u

/* Shared bus quantum (Atari manual Sec. Bus Arbitration) */
#define DRI_BLIT_SHARED_CYCLES  64u

/* Appendix A 34-byte BLiT_iT Parameter Block */
typedef struct {
    uint32_t src_form;
    int16_t  src_nxwd;
    int16_t  src_nxln;
    int16_t  src_nxpl;
    int16_t  src_xmin;
    int16_t  src_ymin;
    uint32_t dst_form;
    int16_t  dst_nxwd;
    int16_t  dst_nxln;
    int16_t  dst_nxpl;
    int16_t  dst_xmin;
    int16_t  dst_ymin;
    uint16_t width;
    uint16_t height;
    uint16_t planes;
    uint8_t  hop;
    uint8_t  op;
    uint8_t  hog;
    uint8_t  smudge;
} dri_blit_it_params_t;

/* Caller-owned zero-heap Atari ST BLiTTER instance */
typedef struct {
    uint16_t halftone[16];
    int16_t  src_xinc;
    int16_t  src_yinc;
    uint32_t src_addr;
    uint16_t endmask1;
    uint16_t endmask2;
    uint16_t endmask3;
    int16_t  dst_xinc;
    int16_t  dst_yinc;
    uint32_t dst_addr;
    uint16_t x_count_reload;
    uint16_t x_count_cur;
    uint16_t y_count;
    uint8_t  hop;
    uint8_t  op;
    uint8_t  line_ctrl;
    uint8_t  skew;

    /* Internal 32-bit source pipeline latch + scanline FSM state */
    uint16_t latch_hi;
    uint16_t latch_lo;
    uint8_t  line_started;
    uint8_t  isr_paused;
    uint8_t  isr_saved_busy;
    uint8_t  pad0;

    /* Deterministic telemetry counters */
    uint32_t cycles_total;
    uint32_t bus_yields;
    uint32_t src_reads;
    uint32_t dst_rmw_reads;
    uint32_t dst_writes;

    /* Constitutional invariants */
    uint8_t  advisory_only;
    uint8_t  clinical_action_authorized;
    uint8_t  cure_claim;
    uint8_t  wet_lab_validation_required;
    uint8_t  sentience_claimed;
    uint8_t  zoe_clone_claimed;
    uint8_t  l5_agi_qualified;
    uint8_t  pad1;
} dri_blitter_t;

size_t   dri_blitter_size(void);
int32_t  dri_blitter_init(dri_blitter_t *blt);

/* Pure combinational primitives (verified 1:1 against RTL & Z3 SMT) */
uint16_t dri_blitter_eval_hop(uint8_t hop, uint16_t src, uint16_t halftone_word);
uint16_t dri_blitter_eval_op(uint8_t op, uint16_t hop_out, uint16_t dst);
int32_t  dri_blitter_op_needs_dst(uint8_t op);
uint8_t  dri_blitter_skew_flags(uint8_t src_x_mod16, uint8_t dst_x_mod16,
                                uint16_t src_span_words, uint16_t dst_span_words);
void     dri_blitter_calc_endmasks(uint16_t dst_xmin, uint16_t width,
                                   uint16_t *out_em1, uint16_t *out_em2, uint16_t *out_em3);

/* Register-mapped I/O enforcing hardware width and unused-bit masks */
int32_t  dri_blitter_write_u16(dri_blitter_t *blt, uint32_t offset, uint16_t val);
int32_t  dri_blitter_read_u16(const dri_blitter_t *blt, uint32_t offset, uint16_t *out_val);
int32_t  dri_blitter_write_u32(dri_blitter_t *blt, uint32_t offset, uint32_t val);
int32_t  dri_blitter_read_u32(const dri_blitter_t *blt, uint32_t offset, uint32_t *out_val);
int32_t  dri_blitter_write_u8(dri_blitter_t *blt, uint32_t offset, uint8_t val);
int32_t  dri_blitter_read_u8(const dri_blitter_t *blt, uint32_t offset, uint8_t *out_val);

/* Safe ISR pause / restore around BUSY */
int32_t  dri_blitter_isr_pause(dri_blitter_t *blt);
int32_t  dri_blitter_isr_restore(dri_blitter_t *blt);

/* Step one destination word, run one shared-bus burst, or run to completion */
int32_t  dri_blitter_step_word(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size);
int32_t  dri_blitter_run(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size, uint32_t max_words);
int32_t  dri_blitter_restart_7cycle(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size,
                                    uint32_t max_bursts, uint32_t *out_restarts);

/* High-level Appendix A BLiT_iT multi-plane overlap-safe driver */
int32_t  dri_blitter_blit_it(dri_blitter_t *blt, uint8_t *ram, uint32_t ram_size,
                             const dri_blit_it_params_t *p);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_ATARI_BLITTER_H */
