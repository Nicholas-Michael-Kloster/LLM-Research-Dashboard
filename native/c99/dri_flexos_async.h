#ifndef ZOE_DRI_FLEXOS_ASYNC_H
#define ZOE_DRI_FLEXOS_ASYNC_H

/*
 * Pillar 8: Zero-Heap C99 FlexOS 286/386 Two-Level ISR->ASR Dispatcher,
 * NEXTASR Continuation Chaining, 31-Bit Per-Process Async Event Masks
 * (reusing Willow Cove BMI1/BMI2 dri_bmi2_scan_mask64), SWI Upcalls,
 * and 2-Ring (PL0/PL3) W^X + mrange() Memory Segment Validator.
 *
 * Clean-room C99 synthesis preserving all 7 non-clinical constitutional
 * invariants (enforced via dri_abi.yaml -> dri_kernel_abi.h).
 * Priority convention follows FlexOS: lower numeric priority = higher urgency
 * (0 = highest, 150 = timer tick, 200 = shell/default; equal priorities FIFO).
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_FLEXOS_EXEC_LOG_CAP 64u
#define DRI_FLEXOS_EVENT_MASK31 0x7FFFFFFFu

typedef struct {
    uint8_t  active;
    uint8_t  priority;           /* 0 = highest urgency, 255 = lowest */
    uint8_t  from_evb;           /* 1 = ASR-originated event requiring NEXTASR or explicit terminal */
    uint8_t  allow_terminal;     /* 1 = explicitly marks final stage of continuation chain */
    uint16_t fn_id;
    uint16_t reserved;
    uint32_t seq;                /* monotonic FIFO tie-breaker */
    uint64_t arg0;
    uint64_t arg1;
} dri_asr_entry_t;

typedef struct {
    uint8_t  state;              /* dri_ev_state_t */
    uint8_t  flags;              /* DRI_EV_NOCANCEL | DRI_EV_COMPLETE | DRI_EV_ASR | DRI_EV_CANCEL */
    uint8_t  bit_idx;            /* 0..30 */
    uint8_t  swi_vector;         /* 0 = none, 1..255 = SWI trap vector */
    uint8_t  evasr_enabled;      /* 1 = auto-queue ASR via dri_doasr on completion */
    uint8_t  evasr_prio;
    uint16_t evasr_fn_id;
    int32_t  retcode;
    uint64_t tag;                /* Chamber-II arm ID / opaque correlation tag */
} dri_evb_t;

typedef struct {
    uint32_t  p_evbits;          /* allocated 31-bit mask (bits 0..30) */
    uint32_t  p_evwait;          /* currently awaited bitmask */
    uint32_t  p_evflg;           /* completed or cancelled ready bitmask */
    uint8_t   swi_enabled;       /* 1 = SWI upcalls enabled (F_ENABLE/F_DISABLE) */
    uint8_t   in_swi;            /* 1 = executing SWI handler */
    uint16_t  reserved;
    uint32_t  swi_pending_mask;  /* completed events awaiting SWI dispatch */
    uint32_t  swi_fire_count;
    uint32_t  cancel_count;
    uint32_t  nocancel_blocks;
    dri_evb_t slots[DRI_MAX_EVENTS_PER_PROC];
} dri_proc_ev_table_t;

typedef struct {
    uint8_t  active;
    uint8_t  kind;               /* dri_seg_kind_t: CODE/DATA/HEAP/STACK */
    uint8_t  ring;               /* dri_ring_level_t: PL0 or PL3 */
    uint8_t  perms;              /* DRI_SEG_READ | WRITE | EXEC | MLOCK | SYSTEM */
    uint8_t  draughts_sq;        /* 0 = unbound, 1..32 = Pillar 7 Draughts square */
    uint8_t  reserved[3];
    uint64_t base;
    uint64_t size;
} dri_mem_seg_t;

typedef struct dri_flexos_ctx dri_flexos_ctx_t;

typedef void (*dri_asr_fn_t)(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data);

struct dri_flexos_ctx {
    uint32_t indisp;             /* nested nodisp/okdisp lock (>0 defers ASR drain) */
    uint8_t  in_asr;             /* 1 while executing an ASR (forbids blocking WAIT) */
    uint8_t  current_needs_next; /* 1 if current ASR requires dri_nextasr() or terminal */
    uint8_t  current_did_next;   /* 1 once dri_nextasr() or dri_asr_mark_terminal() called */
    uint8_t  reserved;

    uint32_t asr_seq;
    uint32_t asrs_queued;
    uint32_t asrs_executed;
    uint32_t asrs_chained;
    uint32_t nextasr_faults;
    uint32_t wait_in_asr_blocks;
    uint32_t wx_violations;
    uint32_t mrange_faults;

    uint32_t exec_log_count;
    uint16_t exec_log_fn[DRI_FLEXOS_EXEC_LOG_CAP];

    dri_asr_entry_t     asr_pool[DRI_MAX_ASRS];
    dri_proc_ev_table_t procs[DRI_MAX_PROCS];
    dri_mem_seg_t       segs[DRI_MAX_SEGMENTS];
};

/* Lifecycle & dispatch deferral */
void    dri_flexos_init(dri_flexos_ctx_t *ctx);
void    dri_nodisp(dri_flexos_ctx_t *ctx);
int32_t dri_okdisp(dri_flexos_ctx_t *ctx);

/* Two-level ISR -> prioritized ASR + NEXTASR continuation engine */
int32_t  dri_doasr(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t fn_id,
                   uint64_t arg0, uint64_t arg1);
int32_t  dri_doasr_evb(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t fn_id,
                       uint64_t arg0, uint64_t arg1, uint8_t allow_terminal);
int32_t  dri_nextasr(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t next_fn_id,
                     uint64_t arg0, uint64_t arg1, uint8_t allow_terminal);
int32_t  dri_asr_mark_terminal(dri_flexos_ctx_t *ctx);
uint32_t dri_asr_pending_count(const dri_flexos_ctx_t *ctx);
int32_t  dri_dispatch_drain_asrs(dri_flexos_ctx_t *ctx, dri_asr_fn_t cb, void *user_data);

/* 31-bit per-process async event masks (FLAGEVENT / FLAGSET / WAIT / STATUS / RETURN / CANCEL / SWI) */
int32_t  dri_ev_alloc(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t flags,
                      uint8_t swi_vector, uint8_t evasr_enabled, uint8_t evasr_prio,
                      uint16_t evasr_fn_id, uint64_t tag, uint32_t *out_mask);
int32_t  dri_ev_complete(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t mask, int32_t retcode);
int32_t  dri_ev_wait_mask(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t wait_mask,
                          uint32_t *out_ready_mask);
uint32_t dri_ev_status(const dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t query_mask);
int32_t  dri_ev_return(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t bit_idx,
                       int32_t *out_retcode);
int32_t  dri_ev_cancel_mask(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t cancel_mask,
                            uint32_t *out_cancelled_mask);
int32_t  dri_swi_set_enable(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t enable);
uint32_t dri_swi_drain(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t *out_vectors,
                       uint32_t max_out);

/* 2-Ring (PL0/PL3) W^X + mrange() + MLOCK segment validator */
int32_t  dri_seg_register(dri_flexos_ctx_t *ctx, uint8_t kind, uint8_t ring,
                          uint8_t perms, uint64_t base, uint64_t size,
                          uint8_t draughts_sq, uint32_t *out_seg_id);
uint32_t dri_mrange_check(dri_flexos_ctx_t *ctx, uint8_t caller_ring,
                          uint64_t addr, uint64_t len,
                          uint8_t want_write, uint8_t want_exec);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_FLEXOS_ASYNC_H */
