/*
 * gem_reactor.h - Zero-Heap Freestanding C99 Unified Cooperative Event Reactor
 *
 * Unifies all 6 classic-to-modern event-driven OS/runtime primitives into one
 * deterministic, zero-stdlib C99 engine compilable for both bare-metal RTOS
 * silicon (-ffreestanding -nostdlib) and Linux/macOS/Windows shared FFI:
 *
 *   1. Multi-Source Event Multiplexer (evnt_multi / epoll / kqueue / poll)
 *   2. Single-Threaded Cooperative Event Loop (libuv / asyncio / Tokio)
 *   3. Zero-Delay Cooperative Yield Queue (evnt_timer(0) / setTimeout(0) / sched_yield)
 *   4. Disjoint Damage-Rectangle Compositor (WF_FIRSTXYWH / Wayland / WM_PAINT)
 *   5. Fixed-Width SQE/CQE Wire Ring (32B SQE + 16B CQE / io_uring / XEvent / Mach IPC)
 *   6. Cooperative RTOS State Machine with Halbwachs pre(state) & O(1) Preemption
 *
 * Constitutional Axiom:
 *   measurement != evidence != belief update != action
 * Constitutional Invariants (mask 0x09):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0
 */
#ifndef GEM_REACTOR_H
#define GEM_REACTOR_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_REACTOR_MAGIC            0x47524354u /* "GRCT" */
#define GEM_REACTOR_ABI_VERSION      0x00010000u /* v1.0.0 */

/* Ring and static pool capacities (zero dynamic heap allocation) */
#define GEM_REACTOR_SQ_SLOTS         64u
#define GEM_REACTOR_SQ_MASK          (GEM_REACTOR_SQ_SLOTS - 1u)
#define GEM_REACTOR_CQ_SLOTS         64u
#define GEM_REACTOR_CQ_MASK          (GEM_REACTOR_CQ_SLOTS - 1u)
#define GEM_REACTOR_MAX_TASKS        32u
#define GEM_REACTOR_MAX_TIMERS       32u
#define GEM_REACTOR_MAX_SURFACES     16u
#define GEM_REACTOR_MAX_CLIP_RECTS   64u
#define GEM_REACTOR_MAX_TRACE        128u

/* Default Chapter 6 single-handler non-blocking budget (16 ms = 16000 us) */
#define GEM_REACTOR_BUDGET_US        16000u

/* Constitutional bitmask: bit0=advisory_only, bit3=wet_lab_validation_required */
#define GEM_REACTOR_CONST_MASK       0x09u

/* Event Source Bitmask (evnt_multi / epoll readiness unification) */
#define GEM_EV_NONE                  0x0000u
#define GEM_EV_IO_READ               0x0001u
#define GEM_EV_IO_WRITE              0x0002u
#define GEM_EV_TIMER                 0x0004u
#define GEM_EV_IPC                   0x0008u
#define GEM_EV_YIELD0                0x0010u
#define GEM_EV_DAMAGE                0x0020u
#define GEM_EV_RECT_M1               0x0040u
#define GEM_EV_RECT_M2               0x0080u
#define GEM_EV_PREEMPT               0x8000u

/* Cooperative Task States (FreeRTOS / Zephyr / libuv / Tokio parity) */
#define GEM_TASK_DORMANT             0u
#define GEM_TASK_READY               1u
#define GEM_TASK_RUNNING             2u
#define GEM_TASK_YIELDED_0           3u
#define GEM_TASK_WAITING_IO          4u
#define GEM_TASK_WAITING_TIMER       5u
#define GEM_TASK_WAITING_IPC         6u
#define GEM_TASK_DONE                7u

/* Halbwachs RTOS Kernel FSM States (pre(state) tracked every tick) */
#define GEM_FSM_S0_IDLE              0u
#define GEM_FSM_S1_POLL              1u
#define GEM_FSM_S2_DISPATCH          2u
#define GEM_FSM_S3_COMPOSITE         3u

/* SQE Opcodes (io_uring-style Submission Queue Entries) */
#define GEM_SQE_NOP                  0u
#define GEM_SQE_IO_READY             1u
#define GEM_SQE_IPC_SEND             2u
#define GEM_SQE_TIMER_ARM            3u
#define GEM_SQE_YIELD0               4u
#define GEM_SQE_DAMAGE_RECT          5u
#define GEM_SQE_PREEMPT              6u

/* CQE Status / Opcode Tags (16-byte fixed wire completion frames) */
#define GEM_CQE_OK                   0u
#define GEM_CQE_IO_EVENT             1u
#define GEM_CQE_IPC_MSG              2u
#define GEM_CQE_TIMER_FIRED          3u
#define GEM_CQE_YIELD0_TURN          4u
#define GEM_CQE_WM_REDRAW            20u
#define GEM_CQE_PREEMPTED            99u
#define GEM_CQE_BUDGET_WARN          100u

/* 2D Integer Rectangle (Wayland / Win32 / GEM GRECT parity) */
typedef struct gem_rect {
    int32_t x;
    int32_t y;
    int32_t w;
    int32_t h;
} gem_rect_t;

/* Exact 32-Byte Submission Queue Entry (io_uring SQE / XEvent wire parity) */
typedef struct gem_sqe {
    uint16_t opcode;
    uint16_t flags;
    int32_t  fd;
    uint32_t task_id;
    uint32_t user_tag;
    uint64_t arg0;
    uint64_t arg1;
} gem_sqe_t;

/* Exact 16-Byte Completion Queue Entry (8 x uint16_t / io_uring CQE / GEM msg[8] parity) */
typedef struct gem_cqe {
    uint16_t opcode;
    uint16_t task_id;
    uint16_t status;
    uint16_t flags;
    uint32_t user_tag;
    int32_t  result;
} gem_cqe_t;

/* Static Cooperative Task Control Block (zero malloc) */
typedef struct gem_task_tcb {
    uint8_t  active;
    uint8_t  state;
    uint8_t  pre_state;
    uint8_t  priority;       /* 0 = highest urgency, 255 = lowest */
    uint16_t task_id;
    uint16_t wait_mask;
    int32_t  wait_fd;
    uint64_t wake_time_us;
    uint64_t run_count;
    uint64_t yield0_count;
    uint64_t total_exec_us;
    uint32_t fifo_order;
    uint32_t user_cookie;
} gem_task_tcb_t;

/* Compositor Surface Entry (z-ordered; higher z occludes lower z) */
typedef struct gem_surface {
    uint8_t    active;
    uint8_t    visible;
    uint8_t    dirty;
    uint8_t    reserved;
    uint16_t   surface_id;
    int16_t    z_order;
    gem_rect_t bounds;
    gem_rect_t damage;
} gem_surface_t;

/* Lightweight Trace Entry (for deterministic replay & Gantt visualization) */
typedef struct gem_trace_entry {
    uint32_t tick_seq;
    uint16_t task_id;
    uint16_t ev_mask;
    uint8_t  fsm_pre;
    uint8_t  fsm_cur;
    uint16_t duration_us;
} gem_trace_entry_t;

/* Complete Zero-Heap Unified Reactor Control Block */
typedef struct gem_reactor {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t constitutional_mask;
    uint32_t budget_us;

    /* Halbwachs synchronous FSM state with explicit pre(state) delay */
    uint8_t  fsm_state;
    uint8_t  fsm_pre_state;
    uint8_t  wind_update_locked;
    uint8_t  reserved0;

    /* Monotonic clock and counters */
    uint64_t now_us;
    uint64_t ticks_total;
    uint32_t seq_counter;
    uint32_t fifo_clock;
    uint32_t sqe_submitted;
    uint32_t sqe_processed;
    uint32_t sqe_dropped;
    uint32_t cqe_emitted;
    uint32_t cqe_dropped;
    uint32_t yield0_turns;
    uint32_t timer_fires;
    uint32_t io_events;
    uint32_t ipc_events;
    uint32_t damage_dispatches;
    uint32_t preempt_count;
    uint32_t budget_violations;
    uint32_t integrity_acc;

    /* Lockless SPSC Submission & Completion Rings */
    uint32_t sq_head;
    uint32_t sq_tail;
    uint32_t cq_head;
    uint32_t cq_tail;
    gem_sqe_t sq_ring[GEM_REACTOR_SQ_SLOTS];
    gem_cqe_t cq_ring[GEM_REACTOR_CQ_SLOTS];

    /* Static Cooperative Task Table */
    uint32_t task_count;
    gem_task_tcb_t tasks[GEM_REACTOR_MAX_TASKS];

    /* Compositor Surfaces + Last Computed Disjoint Clip List */
    uint32_t surface_count;
    gem_surface_t surfaces[GEM_REACTOR_MAX_SURFACES];
    uint32_t last_clip_count;
    gem_rect_t last_clips[GEM_REACTOR_MAX_CLIP_RECTS];

    /* Deterministic Execution Trace Ring */
    uint32_t trace_count;
    gem_trace_entry_t trace[GEM_REACTOR_MAX_TRACE];
} gem_reactor_t;

/* Compile-time ABI size assertions */
typedef char gem_sqe_size_assert[(sizeof(gem_sqe_t) == 32u) ? 1 : -1];
typedef char gem_cqe_size_assert[(sizeof(gem_cqe_t) == 16u) ? 1 : -1];

/* --- Core Lifecycle & Constitutional Verification --- */
void     gem_reactor_init(gem_reactor_t *r, uint32_t budget_us);
uint32_t gem_reactor_constitutional_mask(void);
uint32_t gem_reactor_sizeof(void);

/* --- Layer 5: Fixed-Width 32B SQE / 16B CQE Ring Operations --- */
int32_t  gem_reactor_submit_sqe(gem_reactor_t *r, const gem_sqe_t *sqe);
int32_t  gem_reactor_pop_cqe(gem_reactor_t *r, gem_cqe_t *out_cqe);
uint32_t gem_reactor_sq_depth(const gem_reactor_t *r);
uint32_t gem_reactor_cq_depth(const gem_reactor_t *r);

/* --- Layer 2 & 3: Cooperative Single-Thread Tasks & Zero-Delay Yield --- */
int32_t  gem_reactor_task_spawn(gem_reactor_t *r, uint8_t priority, uint32_t cookie, uint16_t *out_task_id);
int32_t  gem_reactor_task_yield0(gem_reactor_t *r, uint16_t task_id);
int32_t  gem_reactor_task_sleep_us(gem_reactor_t *r, uint16_t task_id, uint64_t delay_us);
int32_t  gem_reactor_task_wait_io(gem_reactor_t *r, uint16_t task_id, int32_t fd, uint16_t ev_mask);
int32_t  gem_reactor_task_wait_ipc(gem_reactor_t *r, uint16_t task_id);
int32_t  gem_reactor_task_complete(gem_reactor_t *r, uint16_t task_id);
int32_t  gem_reactor_notify_io(gem_reactor_t *r, int32_t fd, uint16_t ev_mask, uint32_t user_tag);
int32_t  gem_reactor_send_ipc(gem_reactor_t *r, uint16_t dst_task_id, uint32_t user_tag, int32_t payload32);

/* --- Layer 1 & 6: evnt_multi Single-Step Multiplexer + O(1) Preemption --- */
uint16_t gem_reactor_step(gem_reactor_t *r, uint64_t now_us, uint32_t handler_exec_us, uint16_t *out_dispatched_task);
int32_t  gem_reactor_preempt(gem_reactor_t *r, uint32_t reason_tag);
int64_t  gem_reactor_next_deadline_us(const gem_reactor_t *r);

/* --- Layer 4: Disjoint Unoccluded Damage-Rectangle Compositor --- */
int32_t  gem_compositor_set_surface(
    gem_reactor_t *r,
    uint16_t surface_id,
    int16_t z_order,
    int32_t x,
    int32_t y,
    int32_t w,
    int32_t h,
    uint8_t visible
);
int32_t  gem_compositor_mark_damage(
    gem_reactor_t *r,
    uint16_t surface_id,
    int32_t x,
    int32_t y,
    int32_t w,
    int32_t h
);
uint32_t gem_compositor_subtract_rect(
    const gem_rect_t *src,
    const gem_rect_t *occ,
    gem_rect_t out_pieces[4]
);
uint32_t gem_compositor_compute_visible(
    gem_reactor_t *r,
    uint16_t surface_id,
    gem_rect_t *out_rects,
    uint32_t max_rects
);
uint32_t gem_compositor_flush_damage(gem_reactor_t *r);

#ifdef __cplusplus
}
#endif

#endif /* GEM_REACTOR_H */
