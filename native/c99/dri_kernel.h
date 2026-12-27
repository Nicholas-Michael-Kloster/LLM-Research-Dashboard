#ifndef ZOE_DRI_KERNEL_H
#define ZOE_DRI_KERNEL_H

#include <stddef.h>
#include <stdint.h>

#include "dri_intel_ops.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Zero-heap fixed capacity limits for bare-metal UEFI & edge C99 mirror. */
#define DRI_MAX_PROCS   32u
#define DRI_MAX_MX      16u
#define DRI_MAX_FLAGS   32u
#define DRI_MAX_LOCKS   64u
#define DRI_NAME_LEN    16u

/* Constitutional invariants (non-clinical advisory research). */
#define DRI_ADVISORY_ONLY              1
#define DRI_CLINICAL_ACTION_AUTHORIZED 0
#define DRI_CURE_CLAIM                 0
#define DRI_WET_LAB_REQUIRED           1
#define DRI_SENTIENCE_CLAIMED          0
#define DRI_CLONE_CLAIMED              0
#define DRI_L5_AGI_QUALIFIED           0

/* Error codes (0 = OK, negative = error). */
#define DRI_OK                    0
#define DRI_ERR_INVALID          -1
#define DRI_ERR_FULL             -2
#define DRI_ERR_LOCK_ORDER       -3
#define DRI_ERR_PROTECTED_KEEP   -4
#define DRI_ERR_UNOWNED_MX       -5
#define DRI_ERR_FLAG_UNDERRUN    -6
#define DRI_ERR_FLAG_OVERRUN     -7
#define DRI_ERR_LOCK_CONFLICT    -8
#define DRI_ERR_SPLIT_OVERFLOW   -9
#define DRI_ERR_TORN_WRITE      -10
#define DRI_ERR_BIST_FAIL       -11
#define DRI_ERR_AUTH_LOCKED     -12
#define DRI_ERR_CMD_CLASH       -13
#define DRI_ERR_DRAW_LOCK       -14

/* Mandatory global lock hierarchy: CLI(1) -> QUEUE(2) -> MEM(3) -> THREAD(4). */
typedef enum {
    DRI_LOCK_NONE   = 0,
    DRI_LOCK_CLI    = 1,
    DRI_LOCK_QUEUE  = 2,
    DRI_LOCK_MEM    = 3,
    DRI_LOCK_THREAD = 4
} dri_lock_level_t;

typedef enum {
    DRI_PROC_FREE      = 0,
    DRI_PROC_READY     = 1,
    DRI_PROC_RUN       = 2,
    DRI_PROC_WAIT_MX   = 3,
    DRI_PROC_WAIT_FLAG = 4,
    DRI_PROC_TERM      = 5
} dri_proc_state_t;

typedef struct {
    int32_t pid;
    char name[DRI_NAME_LEN];
    uint8_t priority;     /* 0 = highest, 255 = idle */
    uint8_t state;        /* dri_proc_state_t */
    uint8_t pf_sys;
    uint8_t pf_keep;
    uint8_t pf_resource;
    uint8_t pf_ctlc;
    uint8_t tkcnt;        /* pf_tempkeep nested deferral depth */
    int8_t  wait_mx_idx;  /* -1 if none */
    uint32_t cpu_ticks;
} dri_pd_t;

typedef struct {
    char name[DRI_NAME_LEN];
    uint8_t active;
    int32_t owner_pid;    /* -1 if free */
    int32_t waiters[DRI_MAX_PROCS];
    uint32_t waiter_count;
    uint32_t contentions;
} dri_mx_t;

typedef struct {
    uint8_t is_set;
    uint8_t flg_ignore;   /* absorbs stale IRQ completion after abtflg */
    int32_t waiter_pid;   /* -1 if none */
    uint32_t overruns;
} dri_flag_t;

typedef struct {
    uint8_t active;
    int32_t pid;
    uint32_t file_id;
    uint32_t start_rec;
    uint32_t end_rec;     /* inclusive */
} dri_reclock_t;

typedef struct {
    uint32_t tick;
    int32_t next_pid;
    int32_t running_pid;
    dri_lock_level_t lock_stack[8];
    uint32_t lock_depth;
    uint32_t lock_violations;
    dri_pd_t procs[DRI_MAX_PROCS];
    int32_t ready_list[DRI_MAX_PROCS];
    uint32_t ready_count;
    dri_mx_t mxs[DRI_MAX_MX];
    dri_flag_t flags[DRI_MAX_FLAGS];
    dri_reclock_t locks[DRI_MAX_LOCKS];
} dri_kernel_t;

void    dri_kernel_init(dri_kernel_t *k);
int32_t dri_lock_acquire(dri_kernel_t *k, dri_lock_level_t level);
int32_t dri_lock_release(dri_kernel_t *k, dri_lock_level_t level);

int32_t dri_spawn_process(dri_kernel_t *k, const char *name, uint8_t prio, uint8_t pf_sys, uint8_t pf_keep);
int32_t dri_create_mx(dri_kernel_t *k, const char *name);
int32_t dri_acquire_mx(dri_kernel_t *k, int32_t mx_idx, int32_t pid);
int32_t dri_release_mx(dri_kernel_t *k, int32_t mx_idx, int32_t pid);

int32_t dri_flag_wait(dri_kernel_t *k, uint32_t flag_id, int32_t pid);
int32_t dri_flag_set(dri_kernel_t *k, uint32_t flag_id);

int32_t dri_enter_tempkeep(dri_kernel_t *k, int32_t pid);
int32_t dri_exit_tempkeep(dri_kernel_t *k, int32_t pid);
int32_t dri_abort_process(dri_kernel_t *k, int32_t pid, uint8_t force);

int32_t dri_lock_records(dri_kernel_t *k, uint32_t file_id, int32_t pid, uint32_t start_rec, uint32_t end_rec);
int32_t dri_unlock_records(dri_kernel_t *k, uint32_t file_id, int32_t pid, uint32_t start_rec, uint32_t end_rec);

int32_t dri_detect_mx_cycle(const dri_kernel_t *k);
int32_t dri_step_tick(dri_kernel_t *k);

/* =========================================================================
 * CERN LHC-DAQ & TIM3C Clean-Room Silicon Interlocks (Pillars 1-5)
 * Strictly additive, zero-heap, portable C99.
 * ========================================================================= */

/* --- Pillar 1: 64B-Aligned Wupper Cycle-Parity Ring, Torn-Write Guard,
 *               March BIST Checkerboard, & Freeze-On-Abort Forensic Ring --- */
#define DRI_WUPPER_RING_SLOTS   16u
#define DRI_WUPPER_SLOT_BYTES   64u
#define DRI_TORN_PAYLOAD_MAX    48u
#define DRI_FREEZE_RING_CAP     64u

typedef struct {
    DRI_ALIGN64 uint8_t slots[DRI_WUPPER_RING_SLOTS][DRI_WUPPER_SLOT_BYTES];
    uint16_t slot_lens[DRI_WUPPER_RING_SLOTS];
    uint32_t write_idx;
    uint32_t read_idx;
    uint8_t  even_write;
    uint8_t  even_read;
    uint32_t drops;
} dri_wupper_ring_t;

void     dri_wupper_ring_init(dri_wupper_ring_t *r);
int32_t  dri_wupper_ring_is_empty(const dri_wupper_ring_t *r);
int32_t  dri_wupper_ring_is_full(const dri_wupper_ring_t *r);
uint32_t dri_wupper_ring_count(const dri_wupper_ring_t *r);
int32_t  dri_wupper_ring_push(dri_wupper_ring_t *r, const void *data, uint16_t len);
int32_t  dri_wupper_ring_pop(dri_wupper_ring_t *r, void *out_buf, uint16_t max_len);

/* Shared-memory torn-write guard frame (exact 64-byte single Willow Cove cache line). */
typedef struct {
    uint32_t head_len;
    uint32_t seq;
    uint8_t  payload[DRI_TORN_PAYLOAD_MAX];
    uint32_t crc32c;
    uint32_t tail_len;
} dri_torn_msg_t;

int32_t dri_torn_write_pack(dri_torn_msg_t *msg, uint32_t seq, const void *data, uint32_t len);
int32_t dri_torn_write_verify(const dri_torn_msg_t *msg);

/* Startup March BIST checkerboard (0x55 / 0xAA) + zero scrub. */
int32_t dri_march_bist_region(uint8_t *buf, size_t len);

/* Freeze-on-abort forensic black-box ring. */
typedef struct {
    uint64_t tsc;
    uint32_t tick;
    uint32_t code;
    uint32_t detail;
} dri_freeze_event_t;

typedef struct {
    dri_freeze_event_t events[DRI_FREEZE_RING_CAP];
    uint32_t head;
    uint32_t count;
    uint8_t  frozen;
    uint32_t freeze_code;
} dri_freeze_ring_t;

void    dri_freeze_ring_init(dri_freeze_ring_t *f);
int32_t dri_freeze_ring_record(dri_freeze_ring_t *f, uint32_t tick, uint32_t code, uint32_t detail);
void    dri_freeze_ring_trigger(dri_freeze_ring_t *f, uint32_t freeze_code);
void    dri_freeze_ring_clear(dri_freeze_ring_t *f);

/* --- Pillar 2 [T1a]: O(1) Zero-Heap Fixed-Frequency Trigger Veto (FFTV) --- */
#define DRI_FFTV_LOWER_CUT        85u
#define DRI_FFTV_UPPER_CUT      2666u
#define DRI_FFTV_PERIOD_ROLLOVER 3026u
#define DRI_FFTV_MATCH_TOL        40u
#define DRI_FFTV_VETO_DURATION 40000u
#define DRI_FFTV_LEA_GRACE        80u

typedef struct {
    uint32_t lower_cut;
    uint32_t upper_cut;
    uint32_t period_rollover;
    uint32_t match_tolerance;
    uint32_t match_level;       /* 2..10 */
    uint32_t veto_duration;
    uint32_t lea_grace;
    uint8_t  run_mode;          /* 1 = assert RODBUSYOUT (0 desync), 0 = standalone kill */
    uint8_t  hw_jumper_disable;
    uint8_t  sw_disable;
    uint8_t  has_last_tick;
    uint8_t  has_prev_dt;
    uint64_t last_tick;
    uint64_t prev_dt;
    uint32_t match_count;
    uint8_t  has_veto_asserted;
    uint64_t veto_asserted_tick;
    uint64_t veto_until_tick;
    uint8_t  lea_active;
    uint32_t veto_activations;
} dri_fftv_t;

typedef struct {
    uint8_t  veto_active;
    uint8_t  lea_active;
    uint8_t  kill_loop;
    uint8_t  rod_busy_out;
    uint8_t  tim_ok;
    uint8_t  disabled;
    uint32_t match_count;
    uint32_t veto_activations;
} dri_fftv_out_t;

void    dri_fftv_init(dri_fftv_t *f, uint32_t match_level, uint8_t run_mode);
int32_t dri_fftv_observe(dri_fftv_t *f, uint64_t tick, dri_fftv_out_t *out);
int32_t dri_fftv_clear_lea(dri_fftv_t *f, uint64_t current_tick);

/* --- Pillar 3 [T1b]: Cross-Coupled Glitch-Free 3-Tier Stem-Layering MUX --- */
typedef enum {
    DRI_TIER_ELIZA = 0,  /* Safe power-on default: offline Gear-1 Eliza / local crystal */
    DRI_TIER_QWEN4 = 1,  /* Local Intel silicon Qwen4 / Vulkan0 / AVX-512 */
    DRI_TIER_CLOUD = 2   /* Hosted Frontier Cloud (Neon / Carbon) */
} dri_tier_t;

typedef struct {
    uint8_t  active_tier;        /* dri_tier_t */
    uint8_t  pending_tier;       /* dri_tier_t */
    uint8_t  active_enable_mask; /* 3-bit one-hot/zero-hot: popcount <= 1 ALWAYS */
    uint8_t  cloud_enabled;
    uint8_t  qwen4_enabled;
    uint8_t  clk_switch_busy;
    uint8_t  tim_ok;
    uint8_t  holdoff_remaining;
    uint8_t  stabilize_ticks;    /* default 1 (1/8 of 8-tick window: break-before-make) */
    uint8_t  drain_ticks;        /* default 7 (7/8 of 8-tick window: drain in-flight) */
    uint32_t missing_ticks;
    uint32_t failover_count;
    uint32_t overlap_glitches;   /* invariant: always 0 */
} dri_tier_mux_t;

typedef struct {
    uint8_t  active_tier;
    uint8_t  active_enable_mask;
    uint8_t  switched;
    uint8_t  clk_switch_busy;
    uint8_t  in_stabilize_phase;
    uint8_t  in_drain_phase;
    uint8_t  clock_fault;
    uint8_t  tim_ok;
    uint32_t missing_ticks;
    uint32_t failover_count;
    uint32_t overlap_glitches;
} dri_tier_mux_out_t;

void    dri_tier_mux_init(dri_tier_mux_t *m, uint8_t cloud_enabled, uint8_t qwen4_enabled);
int32_t dri_tier_mux_step(
    dri_tier_mux_t *m,
    uint8_t cloud_ok,
    uint8_t qwen4_ok,
    uint8_t rail_ok,
    dri_tier_mux_out_t *out
);

/* --- Pillar 4 [T2]: HCC 4-Class Scheduler, Two-Key Kill Switch,
 *                    0xBnnn Stuck-Cmd Watchdog, & 10-Source BUSY Tree --- */
#define DRI_PRIO_CLASSES 4u
#define DRI_PRIO_Q_CAP   8u

typedef enum {
    DRI_CLASS_HIGH  = 0,
    DRI_CLASS_RIGHT = 1,
    DRI_CLASS_LEFT  = 2,
    DRI_CLASS_LOW   = 3
} dri_prio_class_t;

typedef struct {
    uint32_t items[DRI_PRIO_CLASSES][DRI_PRIO_Q_CAP];
    uint8_t  head[DRI_PRIO_CLASSES];
    uint8_t  tail[DRI_PRIO_CLASSES];
    uint8_t  count[DRI_PRIO_CLASSES];
    uint8_t  weight_right;
    uint8_t  weight_left;
    uint8_t  rr_budget_right;
    uint8_t  rr_budget_left;
    uint8_t  rr_prefer_right;
    uint32_t high_preemptions;
} dri_prio_sched_t;

void    dri_prio_sched_init(dri_prio_sched_t *s, uint8_t weight_right, uint8_t weight_left);
int32_t dri_prio_sched_enqueue(dri_prio_sched_t *s, dri_prio_class_t cls, uint32_t token_id);
int32_t dri_prio_sched_dequeue(dri_prio_sched_t *s, uint32_t *token_out, uint8_t *cls_out);
uint8_t dri_prio_sched_xoff_mask(const dri_prio_sched_t *s);

/* Two-key destructive-kill interlock (separate independent registers). */
#define DRI_TWO_KEY_A 0xA55A1983u
#define DRI_TWO_KEY_B 0x5AA52026u

typedef struct {
    uint32_t reg_key_a;
    uint32_t reg_key_b;
    uint32_t expected_nonce;
    uint32_t armed_nonce_a;
    uint32_t armed_nonce_b;
    uint32_t fires_approved;
    uint32_t fires_denied;
} dri_two_key_t;

void    dri_two_key_init(dri_two_key_t *tk);
void    dri_two_key_arm_a(dri_two_key_t *tk, uint32_t key_a, uint32_t nonce);
void    dri_two_key_arm_b(dri_two_key_t *tk, uint32_t key_b, uint32_t nonce);
int32_t dri_two_key_fire(dri_two_key_t *tk, uint32_t nonce);

/* Stuck-command echo watchdog emitting unsolicited 0xBnnn error reply. */
typedef struct {
    uint8_t  armed;
    uint16_t cmd_id;
    uint64_t deadline_tick;
    uint32_t timeouts_emitted;
    uint16_t last_error_code;
} dri_echo_watchdog_t;

void     dri_echo_watchdog_init(dri_echo_watchdog_t *w);
void     dri_echo_watchdog_arm(dri_echo_watchdog_t *w, uint16_t cmd_id, uint64_t now_tick, uint64_t timeout_ticks);
int32_t  dri_echo_watchdog_ack(dri_echo_watchdog_t *w, uint16_t cmd_id);
uint16_t dri_echo_watchdog_poll(dri_echo_watchdog_t *w, uint64_t now_tick);

/* 10-source TIM3C BUSY tree + Red Box Legacy-OR override guard + DebugCtl:9 + TIM_plds clash. */
#define DRI_BUSY_SRC_RB         (1u << 0)
#define DRI_BUSY_SRC_XRB        (1u << 1)
#define DRI_BUSY_SRC_VRB        (1u << 2)
#define DRI_BUSY_SRC_XB         (1u << 3)
#define DRI_BUSY_SRC_VBUSY      (1u << 4)
#define DRI_BUSY_SRC_BURST      (1u << 5)
#define DRI_BUSY_SRC_TEST       (1u << 6)
#define DRI_BUSY_SRC_FFTV       (1u << 7)
#define DRI_BUSY_SRC_CLK_SWITCH (1u << 8)
#define DRI_BUSY_SRC_DTB        (1u << 9)

/* TIM_plds fast-command precedence bits (BCR > FER > TRIG > CAL > ECR > SPARE). */
#define DRI_FCMD_BCR   (1u << 5)
#define DRI_FCMD_FER   (1u << 4)
#define DRI_FCMD_TRIG  (1u << 3)
#define DRI_FCMD_CAL   (1u << 2)
#define DRI_FCMD_ECR   (1u << 1)
#define DRI_FCMD_SPARE (1u << 0)

typedef struct {
    uint16_t busy_en3_mask;       /* 16-slot granular ROD mask (Red Box) */
    uint16_t live_reg;
    uint16_t latch_reg;
    uint16_t monitor_reg;
    uint8_t  strict_mask_mode;    /* 1 = block silent legacy OR-override bypass */
    uint8_t  legacy_en_rod_busy;
    uint8_t  legacy_en_ext_busy;
    uint8_t  legacy_en_int_busy;
    uint8_t  sarb_disable;        /* DebugCtl:9 standalone ROD busy mask */
    uint64_t overall_deadtime_48b;
    uint64_t fftv_deadtime_48b;
    uint32_t veto_id_count;
    uint32_t legacy_override_warnings;
} dri_busy_tree_t;

typedef struct {
    uint8_t  rod_busy_out;
    uint8_t  legacy_or_override_warning;
    uint16_t masked_slots;
    uint16_t active_sources_10b;
    uint64_t overall_deadtime_48b;
    uint64_t fftv_deadtime_48b;
} dri_busy_tree_out_t;

void    dri_busy_tree_init(dri_busy_tree_t *b, uint16_t busy_en3_mask, uint8_t strict_mask_mode);
int32_t dri_busy_tree_eval(
    dri_busy_tree_t *b,
    uint16_t slot_busy_bits,
    uint16_t aux_sources_10b,
    uint32_t ticks,
    dri_busy_tree_out_t *out
);
int32_t dri_fast_cmd_clash_check(
    uint8_t cmd_mask,
    uint8_t delayed_trig_pending,
    uint8_t *winner_cmd_out,
    uint8_t *clash_detected_out
);

/* Exposed ABI helpers for Python ctypes zero-divergence lockstep. */
uint32_t dri_api_crc32c_hw(const void *buf, size_t len, uint32_t init);
uint32_t dri_api_tmr_vote_u32(uint32_t a, uint32_t b, uint32_t c, uint32_t *seu_out);

/* =========================================================================
 * Pillar 7: Clean-Room Draughts 32-Square Bitboard Silicon Resource Allocator
 * Canonical 1..32 dark-square bitmasks (bit = sq - 1), bipartite Even/Odd
 * rank balancing, Double-Corner King refuges (1,5,28,32), Single-Corner
 * quarantine (4,29), atomic 1-for-1 Exchange (0 overshoot), Law 16-17 Huff
 * forced reclamation, and Law 19 40-Move Thrash Draw Lock.
 * ========================================================================= */
#define DRI_DRAUGHTS_SQUARES         32u
#define DRI_DRAUGHTS_EVEN_RANKS      0x0F0F0F0Fu
#define DRI_DRAUGHTS_ODD_RANKS       0xF0F0F0F0u
#define DRI_DRAUGHTS_DOUBLE_CORNERS  0x88000011u
#define DRI_DRAUGHTS_SINGLE_CORNERS  0x10000008u
#define DRI_DRAUGHTS_CROWNHEAD_MASK  0xF000000Fu
#define DRI_DRAUGHTS_DRAW_LIMIT      40u

typedef struct {
    uint32_t men_mask;          /* Ephemeral streaming slabs (evictable) */
    uint32_t kings_mask;        /* Promoted hot Trunks / pinned critical invariants */
    uint32_t host_reserve_mask; /* OS-reserved slabs (never allocatable) */
    uint32_t expired_mask;      /* Expired/stalled leases eligible for Law 16-17 Huff */
    uint32_t owner_id[DRI_DRAUGHTS_SQUARES];
    uint16_t age_ticks[DRI_DRAUGHTS_SQUARES];
    uint8_t  moves_without_progress;
    uint8_t  draw_lock_active;
    uint16_t reserved_pad;
    uint32_t huff_reclaims;
    uint32_t exchanges;
    uint32_t promotions;
    uint32_t parity_balanced_allocs;
} dri_draughts_alloc_t;

void     dri_draughts_init(dri_draughts_alloc_t *a, uint32_t host_reserve_mask);
int32_t  dri_draughts_parity_delta(const dri_draughts_alloc_t *a);
uint32_t dri_draughts_diagonal_neighbors(uint32_t sq, uint8_t is_king);
int32_t  dri_draughts_alloc_slab(dri_draughts_alloc_t *a, uint32_t owner_id, uint8_t want_king, uint8_t quarantine);
int32_t  dri_draughts_free_slab(dri_draughts_alloc_t *a, uint32_t sq);
int32_t  dri_draughts_promote_king(dri_draughts_alloc_t *a, uint32_t sq);
int32_t  dri_draughts_touch(dri_draughts_alloc_t *a, uint32_t sq, uint8_t made_progress);
int32_t  dri_draughts_mark_expired(dri_draughts_alloc_t *a, uint32_t sq);
void     dri_draughts_step_age(dri_draughts_alloc_t *a, uint16_t expired_threshold);
int32_t  dri_draughts_huff_reclaim(dri_draughts_alloc_t *a);
int32_t  dri_draughts_exchange(dri_draughts_alloc_t *a, uint32_t new_owner_id, uint8_t want_king, uint32_t *evicted_sq_out);
void     dri_draughts_reset_draw_lock(dri_draughts_alloc_t *a);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_KERNEL_H */
