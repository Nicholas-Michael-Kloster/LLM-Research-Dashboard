#ifndef ZOE_DRI_SID_DEBUG_H
#define ZOE_DRI_SID_DEBUG_H

/*
 * Pillar 11C: Zero-Heap C99 Digital Research SID Symbolic & Pass-Point Debugger.
 *
 * Clean-room C99 synthesis built directly atop Pillar 8 dri_flexos_async.h:
 *   - Static symbol table [DRI_SID_MAX_SYMBOLS=64]
 *   - Static pass-point & conditional breakpoint table [DRI_SID_MAX_PASSPOINTS=16]
 *     with pass-count countdown and register predicate (NONE/EQ/NE/LT/GT)
 *   - Static 64-entry trace ring [DRI_SID_TRACE_CAP=64]
 *   - 8 virtual 64-bit registers regs[8]
 *   - Bounded 4096-byte virtual RAM scratch vmem[4096] backed by Pillar 8
 *     dri_flexos_ctx_t segments with strict W^X + PL0/PL3 dri_mrange_check()
 *   - Safe deterministic recursive-descent integer expression evaluator
 *     (+, -, *, /, &, |, ^, unary +, -, ~, parens, hex 0x..., decimal, symbols)
 *   - Bounded mrange-screened memory move, compare, fill, read, and write
 *
 * Constitutional invariants enforced via dri_kernel_abi.h:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_flexos_async.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_SID_SYM_NAME_LEN 32u
#define DRI_SID_NUM_REGS     8u
#define DRI_SID_VMEM_BYTES   4096u

/* Default 3-segment virtual memory map inside vmem[4096] */
#define DRI_SID_CODE_BASE    0x0000u
#define DRI_SID_CODE_SIZE    0x0400u /* 1024 B: PL3 CODE (R-X) */
#define DRI_SID_DATA_BASE    0x0400u
#define DRI_SID_DATA_SIZE    0x0800u /* 2048 B: PL3 DATA (RW-) */
#define DRI_SID_SYS_BASE     0x0C00u
#define DRI_SID_SYS_SIZE     0x0400u /* 1024 B: PL0 SYS  (RW- | SYSTEM) */

/* Pass-point register predicates */
#define DRI_SID_PRED_NONE    0u
#define DRI_SID_PRED_EQ      1u
#define DRI_SID_PRED_NE      2u
#define DRI_SID_PRED_LT      3u
#define DRI_SID_PRED_GT      4u

typedef struct {
    uint8_t  active;
    uint8_t  reserved[7];
    char     name[DRI_SID_SYM_NAME_LEN];
    uint64_t addr;
} dri_sid_symbol_t;

typedef struct {
    uint8_t  active;
    uint8_t  pred_op;
    uint8_t  pred_reg_idx;
    uint8_t  reserved;
    uint32_t pass_count_init;
    uint32_t pass_count_remaining;
    uint32_t hits;
    uint64_t addr;
    uint64_t pred_val;
} dri_sid_passpoint_t;

typedef struct {
    uint64_t step_seq;
    uint64_t pc;
    uint32_t stop_reason; /* dri_sid_stop_reason_t */
    int32_t  pp_slot;     /* -1 if none, else 0..15 */
    uint64_t reg0_snap;
} dri_sid_trace_entry_t;

typedef struct {
    uint64_t              pc;
    uint64_t              regs[DRI_SID_NUM_REGS];
    uint64_t              vmem_base;
    uint64_t              total_steps;
    uint32_t              last_stop_reason;
    int32_t               last_hit_pp_slot;
    uint32_t              trace_write_idx;
    uint32_t              trace_count;
    uint32_t              sym_count;
    uint32_t              pp_count;
    dri_sid_symbol_t      symbols[DRI_SID_MAX_SYMBOLS];
    dri_sid_passpoint_t   passpoints[DRI_SID_MAX_PASSPOINTS];
    dri_sid_trace_entry_t trace_ring[DRI_SID_TRACE_CAP];
    uint8_t               vmem[DRI_SID_VMEM_BYTES];
    dri_flexos_ctx_t      flexos;
} dri_sid_ctx_t;

/* Lifecycle */
void dri_sid_init(dri_sid_ctx_t *ctx);

/* Symbol table & deterministic expression evaluator */
int32_t dri_sid_add_symbol(dri_sid_ctx_t *ctx, const char *name, uint64_t addr);
int32_t dri_sid_resolve_symbol(const dri_sid_ctx_t *ctx, const char *name, uint64_t *out_addr);
int32_t dri_sid_eval_expr(const dri_sid_ctx_t *ctx, const char *expr, uint64_t *out_val);

/* Pass-points & execution stepping */
int32_t  dri_sid_set_passpoint(dri_sid_ctx_t *ctx, uint64_t addr, uint32_t pass_count,
                               uint8_t pred_op, uint8_t pred_reg_idx, uint64_t pred_val,
                               uint32_t *out_slot);
int32_t  dri_sid_clear_passpoint(dri_sid_ctx_t *ctx, uint32_t slot);
uint32_t dri_sid_step(dri_sid_ctx_t *ctx, uint8_t caller_ring, uint64_t pc,
                      uint8_t halbwachs_veto, int32_t *out_pp_slot);

/* Pillar 8 mrange()-screened bounded memory operations (W^X + PL0/PL3 enforced) */
int32_t dri_sid_mem_fill(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t dst_addr, uint64_t len, uint8_t byte_val);
int32_t dri_sid_mem_move(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t src_addr, uint64_t dst_addr, uint64_t len);
int32_t dri_sid_mem_compare(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                            uint64_t addr_a, uint64_t addr_b, uint64_t len,
                            uint64_t *out_first_diff, uint8_t *out_equal);
int32_t dri_sid_mem_read(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                         uint64_t addr, uint8_t *out_buf, uint64_t len);
int32_t dri_sid_mem_write(dri_sid_ctx_t *ctx, uint8_t caller_ring,
                          uint64_t addr, const uint8_t *src_buf, uint64_t len);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_SID_DEBUG_H */
