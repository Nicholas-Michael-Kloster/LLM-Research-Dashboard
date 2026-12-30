/*
 * gem_reactor.c - Zero-Heap Freestanding C99 Unified Cooperative Event Reactor
 *
 * Strictly freestanding C99 (-ffreestanding -nostdlib -Wall -Wextra -Werror):
 * zero libc imports, zero malloc/free, bounded loops, deterministic FNV-1a
 * integrity accumulator, Halbwachs pre(state) transitions, and exact 2D
 * disjoint damage-rectangle subtraction.
 */
#include "gem_reactor.h"

static void gem_zero_bytes(void *dst, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    while (n > 0u && (((uintptr_t)p) & 7u) != 0u) {
        *p++ = 0u;
        n--;
    }
    uint64_t *w = (uint64_t *)p;
    while (n >= 8u) {
        *w++ = 0u;
        n -= 8u;
    }
    p = (uint8_t *)w;
    while (n > 0u) {
        *p++ = 0u;
        n--;
    }
}

static uint32_t gem_fnv1a_mix(uint32_t acc, uint32_t word) {
    uint32_t h = acc ? acc : 2166136261u;
    uint32_t b;
    for (b = 0u; b < 4u; ++b) {
        h ^= (word >> (b * 8u)) & 0xFFu;
        h *= 16777619u;
    }
    return h;
}

static int32_t gem_min_i32(int32_t a, int32_t b) { return (a < b) ? a : b; }
static int32_t gem_max_i32(int32_t a, int32_t b) { return (a > b) ? a : b; }

static int gem_rect_valid(const gem_rect_t *a) {
    return (a && a->w > 0 && a->h > 0) ? 1 : 0;
}

static int gem_rect_intersect(const gem_rect_t *a, const gem_rect_t *b, gem_rect_t *out) {
    int32_t x1, y1, x2, y2;
    if (!gem_rect_valid(a) || !gem_rect_valid(b)) {
        return 0;
    }
    x1 = gem_max_i32(a->x, b->x);
    y1 = gem_max_i32(a->y, b->y);
    x2 = gem_min_i32(a->x + a->w, b->x + b->w);
    y2 = gem_min_i32(a->y + a->h, b->y + b->h);
    if (x2 <= x1 || y2 <= y1) {
        return 0;
    }
    if (out) {
        out->x = x1;
        out->y = y1;
        out->w = x2 - x1;
        out->h = y2 - y1;
    }
    return 1;
}

static void gem_fsm_transition(gem_reactor_t *r, uint8_t next_state) {
    r->fsm_pre_state = r->fsm_state;
    r->fsm_state = next_state;
}

static void gem_trace_push(gem_reactor_t *r, uint16_t task_id, uint16_t ev_mask, uint16_t dur_us) {
    uint32_t idx = r->trace_count % GEM_REACTOR_MAX_TRACE;
    gem_trace_entry_t *e = &r->trace[idx];
    e->tick_seq = (uint32_t)r->ticks_total;
    e->task_id = task_id;
    e->ev_mask = ev_mask;
    e->fsm_pre = r->fsm_pre_state;
    e->fsm_cur = r->fsm_state;
    e->duration_us = dur_us;
    r->trace_count += 1u;
}

static int32_t gem_push_cqe(
    gem_reactor_t *r,
    uint16_t opcode,
    uint16_t task_id,
    uint16_t status,
    uint16_t flags,
    uint32_t user_tag,
    int32_t result
) {
    uint32_t depth;
    gem_cqe_t *slot;
    if (!r) {
        return -1;
    }
    depth = r->cq_head - r->cq_tail;
    if (depth >= GEM_REACTOR_CQ_SLOTS) {
        r->cqe_dropped += 1u;
        return -2;
    }
    slot = &r->cq_ring[r->cq_head & GEM_REACTOR_CQ_MASK];
    slot->opcode = opcode;
    slot->task_id = task_id;
    slot->status = status;
    slot->flags = flags;
    slot->user_tag = user_tag;
    slot->result = result;
    r->cq_head += 1u;
    r->cqe_emitted += 1u;
    r->integrity_acc = gem_fnv1a_mix(r->integrity_acc, ((uint32_t)opcode << 16u) | (uint32_t)task_id);
    r->integrity_acc = gem_fnv1a_mix(r->integrity_acc, user_tag ^ (uint32_t)result);
    return 0;
}

static gem_task_tcb_t *gem_find_task(gem_reactor_t *r, uint16_t task_id) {
    uint32_t i;
    if (!r || task_id == 0u) {
        return NULL;
    }
    /* O(1) direct slot probe (task_id is allocated as idx + 1) */
    if ((uint32_t)(task_id - 1u) < GEM_REACTOR_MAX_TASKS) {
        gem_task_tcb_t *cand = &r->tasks[task_id - 1u];
        if (cand->active && cand->task_id == task_id) {
            return cand;
        }
    }
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        if (r->tasks[i].active && r->tasks[i].task_id == task_id) {
            return &r->tasks[i];
        }
    }
    return NULL;
}

static void gem_task_set_state(gem_task_tcb_t *t, uint8_t next_state) {
    t->pre_state = t->state;
    t->state = next_state;
}

/* --- Core Lifecycle --- */

void gem_reactor_init(gem_reactor_t *r, uint32_t budget_us) {
    if (!r) {
        return;
    }
    gem_zero_bytes(r, sizeof(*r));
    r->magic = GEM_REACTOR_MAGIC;
    r->abi_version = GEM_REACTOR_ABI_VERSION;
    r->constitutional_mask = GEM_REACTOR_CONST_MASK;
    r->budget_us = (budget_us > 0u) ? budget_us : GEM_REACTOR_BUDGET_US;
    r->fsm_state = GEM_FSM_S0_IDLE;
    r->fsm_pre_state = GEM_FSM_S0_IDLE;
    r->integrity_acc = 2166136261u;
}

uint32_t gem_reactor_constitutional_mask(void) {
    return GEM_REACTOR_CONST_MASK;
}

uint32_t gem_reactor_sizeof(void) {
    return (uint32_t)sizeof(gem_reactor_t);
}

/* --- Layer 5: Fixed-Width 32B SQE / 16B CQE Ring --- */

int32_t gem_reactor_submit_sqe(gem_reactor_t *r, const gem_sqe_t *sqe) {
    uint32_t depth;
    if (!r || !sqe || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    depth = r->sq_head - r->sq_tail;
    if (depth >= GEM_REACTOR_SQ_SLOTS) {
        r->sqe_dropped += 1u;
        return -2;
    }
    r->sq_ring[r->sq_head & GEM_REACTOR_SQ_MASK] = *sqe;
    r->sq_head += 1u;
    r->sqe_submitted += 1u;
    r->seq_counter += 1u;
    r->integrity_acc = gem_fnv1a_mix(r->integrity_acc, ((uint32_t)sqe->opcode << 16u) | (sqe->user_tag & 0xFFFFu));
    return 0;
}

int32_t gem_reactor_pop_cqe(gem_reactor_t *r, gem_cqe_t *out_cqe) {
    if (!r || !out_cqe || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    if (r->cq_head == r->cq_tail) {
        return 0;
    }
    *out_cqe = r->cq_ring[r->cq_tail & GEM_REACTOR_CQ_MASK];
    r->cq_tail += 1u;
    return 1;
}

uint32_t gem_reactor_sq_depth(const gem_reactor_t *r) {
    return r ? (r->sq_head - r->sq_tail) : 0u;
}

uint32_t gem_reactor_cq_depth(const gem_reactor_t *r) {
    return r ? (r->cq_head - r->cq_tail) : 0u;
}

/* --- Layer 2 & 3: Cooperative Single-Thread Tasks & Zero-Delay Yield --- */

int32_t gem_reactor_task_spawn(gem_reactor_t *r, uint8_t priority, uint32_t cookie, uint16_t *out_task_id) {
    uint32_t i;
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        if (!r->tasks[i].active) {
            gem_task_tcb_t *t = &r->tasks[i];
            gem_zero_bytes(t, sizeof(*t));
            t->active = 1u;
            t->task_id = (uint16_t)(i + 1u);
            t->priority = priority;
            t->pre_state = GEM_TASK_DORMANT;
            t->state = GEM_TASK_READY;
            t->wait_fd = -1;
            t->fifo_order = ++r->fifo_clock;
            t->user_cookie = cookie;
            r->task_count += 1u;
            if (out_task_id) {
                *out_task_id = t->task_id;
            }
            return 0;
        }
    }
    return -2;
}

int32_t gem_reactor_task_yield0(gem_reactor_t *r, uint16_t task_id) {
    gem_task_tcb_t *t = gem_find_task(r, task_id);
    if (!t || t->state == GEM_TASK_DONE) {
        return -1;
    }
    gem_task_set_state(t, GEM_TASK_YIELDED_0);
    t->fifo_order = ++r->fifo_clock;
    t->yield0_count += 1u;
    r->yield0_turns += 1u;
    (void)gem_push_cqe(r, GEM_CQE_YIELD0_TURN, task_id, GEM_CQE_OK, GEM_EV_YIELD0, t->user_cookie, (int32_t)t->yield0_count);
    return 0;
}

int32_t gem_reactor_task_sleep_us(gem_reactor_t *r, uint16_t task_id, uint64_t delay_us) {
    gem_task_tcb_t *t = gem_find_task(r, task_id);
    if (!t || t->state == GEM_TASK_DONE) {
        return -1;
    }
    if (delay_us == 0u) {
        return gem_reactor_task_yield0(r, task_id);
    }
    gem_task_set_state(t, GEM_TASK_WAITING_TIMER);
    t->wait_mask = GEM_EV_TIMER;
    t->wake_time_us = r->now_us + delay_us;
    t->fifo_order = ++r->fifo_clock;
    return 0;
}

int32_t gem_reactor_task_wait_io(gem_reactor_t *r, uint16_t task_id, int32_t fd, uint16_t ev_mask) {
    gem_task_tcb_t *t = gem_find_task(r, task_id);
    if (!t || t->state == GEM_TASK_DONE || fd < 0) {
        return -1;
    }
    gem_task_set_state(t, GEM_TASK_WAITING_IO);
    t->wait_fd = fd;
    t->wait_mask = (uint16_t)(ev_mask ? ev_mask : GEM_EV_IO_READ);
    return 0;
}

int32_t gem_reactor_task_wait_ipc(gem_reactor_t *r, uint16_t task_id) {
    gem_task_tcb_t *t = gem_find_task(r, task_id);
    if (!t || t->state == GEM_TASK_DONE) {
        return -1;
    }
    gem_task_set_state(t, GEM_TASK_WAITING_IPC);
    t->wait_mask = GEM_EV_IPC;
    return 0;
}

int32_t gem_reactor_task_complete(gem_reactor_t *r, uint16_t task_id) {
    gem_task_tcb_t *t = gem_find_task(r, task_id);
    if (!t) {
        return -1;
    }
    gem_task_set_state(t, GEM_TASK_DONE);
    t->wait_fd = -1;
    t->wait_mask = GEM_EV_NONE;
    return 0;
}

int32_t gem_reactor_notify_io(gem_reactor_t *r, int32_t fd, uint16_t ev_mask, uint32_t user_tag) {
    gem_sqe_t sqe;
    gem_zero_bytes(&sqe, sizeof(sqe));
    sqe.opcode = GEM_SQE_IO_READY;
    sqe.flags = ev_mask ? ev_mask : GEM_EV_IO_READ;
    sqe.fd = fd;
    sqe.user_tag = user_tag;
    return gem_reactor_submit_sqe(r, &sqe);
}

int32_t gem_reactor_send_ipc(gem_reactor_t *r, uint16_t dst_task_id, uint32_t user_tag, int32_t payload32) {
    gem_sqe_t sqe;
    gem_zero_bytes(&sqe, sizeof(sqe));
    sqe.opcode = GEM_SQE_IPC_SEND;
    sqe.flags = GEM_EV_IPC;
    sqe.fd = -1;
    sqe.task_id = dst_task_id;
    sqe.user_tag = user_tag;
    sqe.arg0 = (uint64_t)(uint32_t)payload32;
    return gem_reactor_submit_sqe(r, &sqe);
}

/* --- Layer 1 & 6: evnt_multi Single-Step Multiplexer + O(1) Preemption --- */

int32_t gem_reactor_preempt(gem_reactor_t *r, uint32_t reason_tag) {
    uint32_t i;
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    gem_fsm_transition(r, GEM_FSM_S0_IDLE);
    r->wind_update_locked = 0u;
    r->preempt_count += 1u;
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        if (r->tasks[i].active && r->tasks[i].state == GEM_TASK_RUNNING) {
            gem_task_set_state(&r->tasks[i], GEM_TASK_READY);
            r->tasks[i].fifo_order = ++r->fifo_clock;
        }
    }
    (void)gem_push_cqe(r, GEM_CQE_PREEMPTED, 0u, GEM_CQE_OK, GEM_EV_PREEMPT, reason_tag, (int32_t)r->preempt_count);
    gem_trace_push(r, 0u, GEM_EV_PREEMPT, 0u);
    return 0;
}

int64_t gem_reactor_next_deadline_us(const gem_reactor_t *r) {
    uint32_t i;
    int found = 0;
    uint64_t best = 0u;
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        const gem_task_tcb_t *t = &r->tasks[i];
        if (!t->active) {
            continue;
        }
        if (t->state == GEM_TASK_READY || t->state == GEM_TASK_YIELDED_0) {
            return 0;
        }
        if (t->state == GEM_TASK_WAITING_TIMER) {
            uint64_t rem = (t->wake_time_us > r->now_us) ? (t->wake_time_us - r->now_us) : 0u;
            if (!found || rem < best) {
                best = rem;
                found = 1;
            }
        }
    }
    if (!found) {
        return -1;
    }
    return (int64_t)best;
}

static uint16_t gem_drain_sqes(gem_reactor_t *r) {
    uint16_t fired = GEM_EV_NONE;
    uint32_t processed = 0u;
    while (r->sq_head != r->sq_tail && processed < GEM_REACTOR_SQ_SLOTS) {
        gem_sqe_t sqe = r->sq_ring[r->sq_tail & GEM_REACTOR_SQ_MASK];
        uint32_t i;
        r->sq_tail += 1u;
        r->sqe_processed += 1u;
        processed += 1u;

        if (sqe.opcode == GEM_SQE_PREEMPT) {
            (void)gem_reactor_preempt(r, sqe.user_tag);
            return (uint16_t)(fired | GEM_EV_PREEMPT);
        } else if (sqe.opcode == GEM_SQE_IO_READY) {
            fired |= (uint16_t)(sqe.flags ? sqe.flags : GEM_EV_IO_READ);
            r->io_events += 1u;
            for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
                gem_task_tcb_t *t = &r->tasks[i];
                if (t->active && t->state == GEM_TASK_WAITING_IO &&
                    t->wait_fd == sqe.fd && (t->wait_mask & sqe.flags)) {
                    gem_task_set_state(t, GEM_TASK_READY);
                    t->wait_fd = -1;
                    t->fifo_order = ++r->fifo_clock;
                    (void)gem_push_cqe(r, GEM_CQE_IO_EVENT, t->task_id, GEM_CQE_OK, sqe.flags, sqe.user_tag, sqe.fd);
                }
            }
        } else if (sqe.opcode == GEM_SQE_IPC_SEND) {
            gem_task_tcb_t *dst = gem_find_task(r, (uint16_t)sqe.task_id);
            fired |= GEM_EV_IPC;
            r->ipc_events += 1u;
            if (dst && dst->state == GEM_TASK_WAITING_IPC) {
                gem_task_set_state(dst, GEM_TASK_READY);
                dst->fifo_order = ++r->fifo_clock;
            }
            (void)gem_push_cqe(r, GEM_CQE_IPC_MSG, (uint16_t)sqe.task_id, GEM_CQE_OK, GEM_EV_IPC, sqe.user_tag, (int32_t)(uint32_t)sqe.arg0);
        } else if (sqe.opcode == GEM_SQE_YIELD0) {
            fired |= GEM_EV_YIELD0;
            (void)gem_reactor_task_yield0(r, (uint16_t)sqe.task_id);
        } else if (sqe.opcode == GEM_SQE_TIMER_ARM) {
            (void)gem_reactor_task_sleep_us(r, (uint16_t)sqe.task_id, sqe.arg0);
        } else if (sqe.opcode == GEM_SQE_DAMAGE_RECT) {
            int32_t x = (int32_t)(sqe.arg0 & 0xFFFFFFFFu);
            int32_t y = (int32_t)((sqe.arg0 >> 32u) & 0xFFFFFFFFu);
            int32_t w = (int32_t)(sqe.arg1 & 0xFFFFFFFFu);
            int32_t h = (int32_t)((sqe.arg1 >> 32u) & 0xFFFFFFFFu);
            fired |= GEM_EV_DAMAGE;
            (void)gem_compositor_mark_damage(r, (uint16_t)sqe.task_id, x, y, w, h);
        }
    }
    return fired;
}

uint16_t gem_reactor_step(gem_reactor_t *r, uint64_t now_us, uint32_t handler_exec_us, uint16_t *out_dispatched_task) {
    uint16_t ev_mask = GEM_EV_NONE;
    uint32_t i;
    int32_t best_idx = -1;
    if (out_dispatched_task) {
        *out_dispatched_task = 0u;
    }
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return GEM_EV_NONE;
    }
    if (now_us >= r->now_us) {
        r->now_us = now_us;
    }
    r->ticks_total += 1u;

    /* Phase 1: S1_POLL - drain fixed-width SQE ring & expire monotonic timers */
    gem_fsm_transition(r, GEM_FSM_S1_POLL);
    ev_mask |= gem_drain_sqes(r);
    if (ev_mask & GEM_EV_PREEMPT) {
        return ev_mask;
    }

    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        gem_task_tcb_t *t = &r->tasks[i];
        if (!t->active) {
            continue;
        }
        if (t->state == GEM_TASK_WAITING_TIMER && r->now_us >= t->wake_time_us) {
            gem_task_set_state(t, GEM_TASK_READY);
            t->fifo_order = ++r->fifo_clock;
            r->timer_fires += 1u;
            ev_mask |= GEM_EV_TIMER;
            (void)gem_push_cqe(r, GEM_CQE_TIMER_FIRED, t->task_id, GEM_CQE_OK, GEM_EV_TIMER, t->user_cookie, 0);
        }
    }

    /* Promote any zero-delay YIELDED_0 tasks to READY for this turn (fair FIFO order preserved) */
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        gem_task_tcb_t *t = &r->tasks[i];
        if (t->active && t->state == GEM_TASK_YIELDED_0) {
            gem_task_set_state(t, GEM_TASK_READY);
            ev_mask |= GEM_EV_YIELD0;
        }
    }

    /* Phase 2: S2_DISPATCH - pick highest-urgency (lowest priority num), FIFO tie-break */
    for (i = 0u; i < GEM_REACTOR_MAX_TASKS; ++i) {
        gem_task_tcb_t *t = &r->tasks[i];
        if (!t->active || t->state != GEM_TASK_READY) {
            continue;
        }
        if (best_idx < 0) {
            best_idx = (int32_t)i;
        } else {
            gem_task_tcb_t *b = &r->tasks[best_idx];
            if (t->priority < b->priority ||
                (t->priority == b->priority && t->fifo_order < b->fifo_order)) {
                best_idx = (int32_t)i;
            }
        }
    }

    if (best_idx >= 0) {
        gem_task_tcb_t *run_t = &r->tasks[best_idx];
        gem_fsm_transition(r, GEM_FSM_S2_DISPATCH);
        gem_task_set_state(run_t, GEM_TASK_RUNNING);
        run_t->run_count += 1u;
        run_t->total_exec_us += handler_exec_us;
        if (out_dispatched_task) {
            *out_dispatched_task = run_t->task_id;
        }
        if (handler_exec_us > r->budget_us) {
            r->budget_violations += 1u;
            (void)gem_push_cqe(
                r, GEM_CQE_BUDGET_WARN, run_t->task_id, GEM_CQE_BUDGET_WARN,
                ev_mask, run_t->user_cookie, (int32_t)handler_exec_us
            );
        }
        /* Cooperative turn completes back to READY unless handler explicitly slept/yielded/finished */
        gem_task_set_state(run_t, GEM_TASK_READY);
        run_t->fifo_order = ++r->fifo_clock;
        gem_trace_push(r, run_t->task_id, ev_mask, (uint16_t)(handler_exec_us > 65535u ? 65535u : handler_exec_us));
    }

    /* Phase 3: S3_COMPOSITE - flush dirty compositor surfaces via disjoint damage rects */
    {
        uint32_t flushed = gem_compositor_flush_damage(r);
        if (flushed > 0u) {
            ev_mask |= GEM_EV_DAMAGE;
        }
    }

    if (best_idx < 0 && !(ev_mask & GEM_EV_DAMAGE)) {
        gem_fsm_transition(r, GEM_FSM_S0_IDLE);
    }
    return ev_mask;
}

/* --- Layer 4: Disjoint Unoccluded Damage-Rectangle Compositor --- */

int32_t gem_compositor_set_surface(
    gem_reactor_t *r,
    uint16_t surface_id,
    int16_t z_order,
    int32_t x,
    int32_t y,
    int32_t w,
    int32_t h,
    uint8_t visible
) {
    uint32_t i;
    gem_surface_t *slot = NULL;
    if (!r || r->magic != GEM_REACTOR_MAGIC || surface_id == 0u || w <= 0 || h <= 0) {
        return -1;
    }
    for (i = 0u; i < GEM_REACTOR_MAX_SURFACES; ++i) {
        if (r->surfaces[i].active && r->surfaces[i].surface_id == surface_id) {
            slot = &r->surfaces[i];
            break;
        }
        if (!r->surfaces[i].active && !slot) {
            slot = &r->surfaces[i];
        }
    }
    if (!slot) {
        return -2;
    }
    if (!slot->active) {
        r->surface_count += 1u;
    }
    slot->active = 1u;
    slot->visible = visible ? 1u : 0u;
    slot->surface_id = surface_id;
    slot->z_order = z_order;
    slot->bounds.x = x;
    slot->bounds.y = y;
    slot->bounds.w = w;
    slot->bounds.h = h;
    return 0;
}

int32_t gem_compositor_mark_damage(
    gem_reactor_t *r,
    uint16_t surface_id,
    int32_t x,
    int32_t y,
    int32_t w,
    int32_t h
) {
    uint32_t i;
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return -1;
    }
    for (i = 0u; i < GEM_REACTOR_MAX_SURFACES; ++i) {
        gem_surface_t *s = &r->surfaces[i];
        if (s->active && s->surface_id == surface_id) {
            gem_rect_t req;
            gem_rect_t clipped;
            req.x = x;
            req.y = y;
            req.w = (w > 0) ? w : s->bounds.w;
            req.h = (h > 0) ? h : s->bounds.h;
            if (!gem_rect_intersect(&s->bounds, &req, &clipped)) {
                return 0;
            }
            if (!s->dirty) {
                s->damage = clipped;
                s->dirty = 1u;
            } else {
                int32_t x1 = gem_min_i32(s->damage.x, clipped.x);
                int32_t y1 = gem_min_i32(s->damage.y, clipped.y);
                int32_t x2 = gem_max_i32(s->damage.x + s->damage.w, clipped.x + clipped.w);
                int32_t y2 = gem_max_i32(s->damage.y + s->damage.h, clipped.y + clipped.h);
                s->damage.x = x1;
                s->damage.y = y1;
                s->damage.w = x2 - x1;
                s->damage.h = y2 - y1;
            }
            return 1;
        }
    }
    return -2;
}

/*
 * Exact 2D Rectangle Subtraction: returns 0..4 pairwise-disjoint rectangles
 * covering `src \ occ` (matching GEM WF_FIRSTXYWH / Wayland pixman_region).
 */
uint32_t gem_compositor_subtract_rect(
    const gem_rect_t *src,
    const gem_rect_t *occ,
    gem_rect_t out_pieces[4]
) {
    gem_rect_t hit;
    uint32_t count = 0u;
    int32_t sx2, sy2, hx2, hy2;
    if (!gem_rect_valid(src) || !out_pieces) {
        return 0u;
    }
    if (!gem_rect_intersect(src, occ, &hit)) {
        out_pieces[0] = *src;
        return 1u;
    }
    sx2 = src->x + src->w;
    sy2 = src->y + src->h;
    hx2 = hit.x + hit.w;
    hy2 = hit.y + hit.h;

    /* 1. Top strip */
    if (hit.y > src->y) {
        out_pieces[count].x = src->x;
        out_pieces[count].y = src->y;
        out_pieces[count].w = src->w;
        out_pieces[count].h = hit.y - src->y;
        count += 1u;
    }
    /* 2. Bottom strip */
    if (hy2 < sy2) {
        out_pieces[count].x = src->x;
        out_pieces[count].y = hy2;
        out_pieces[count].w = src->w;
        out_pieces[count].h = sy2 - hy2;
        count += 1u;
    }
    /* 3. Middle-left strip */
    if (hit.x > src->x) {
        out_pieces[count].x = src->x;
        out_pieces[count].y = hit.y;
        out_pieces[count].w = hit.x - src->x;
        out_pieces[count].h = hit.h;
        count += 1u;
    }
    /* 4. Middle-right strip */
    if (hx2 < sx2) {
        out_pieces[count].x = hx2;
        out_pieces[count].y = hit.y;
        out_pieces[count].w = sx2 - hx2;
        out_pieces[count].h = hit.h;
        count += 1u;
    }
    return count;
}

uint32_t gem_compositor_compute_visible(
    gem_reactor_t *r,
    uint16_t surface_id,
    gem_rect_t *out_rects,
    uint32_t max_rects
) {
    gem_rect_t buf_a[GEM_REACTOR_MAX_CLIP_RECTS];
    gem_rect_t buf_b[GEM_REACTOR_MAX_CLIP_RECTS];
    uint32_t cur_count = 0u;
    uint32_t i, j, k;
    const gem_surface_t *target = NULL;

    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return 0u;
    }
    for (i = 0u; i < GEM_REACTOR_MAX_SURFACES; ++i) {
        if (r->surfaces[i].active && r->surfaces[i].surface_id == surface_id) {
            target = &r->surfaces[i];
            break;
        }
    }
    if (!target || !target->visible) {
        r->last_clip_count = 0u;
        return 0u;
    }
    gem_rect_t *cur_buf = buf_a;
    gem_rect_t *nxt_buf = buf_b;
    cur_buf[0] = target->dirty ? target->damage : target->bounds;
    cur_count = 1u;

    /* Subtract every visible higher-z occluder (wind_update + WF_FIRSTXYWH exact geometry) */
    for (i = 0u; i < GEM_REACTOR_MAX_SURFACES; ++i) {
        const gem_surface_t *occ = &r->surfaces[i];
        uint32_t next_count = 0u;
        if (!occ->active || !occ->visible || occ->surface_id == surface_id) {
            continue;
        }
        if (occ->z_order < target->z_order ||
            (occ->z_order == target->z_order && occ->surface_id < target->surface_id)) {
            continue;
        }
        for (j = 0u; j < cur_count; ++j) {
            gem_rect_t pieces[4];
            uint32_t np = gem_compositor_subtract_rect(&cur_buf[j], &occ->bounds, pieces);
            for (k = 0u; k < np && next_count < GEM_REACTOR_MAX_CLIP_RECTS; ++k) {
                nxt_buf[next_count++] = pieces[k];
            }
        }
        {
            gem_rect_t *tmp = cur_buf;
            cur_buf = nxt_buf;
            nxt_buf = tmp;
        }
        cur_count = next_count;
        if (cur_count == 0u) {
            break;
        }
    }

    r->last_clip_count = cur_count;
    for (i = 0u; i < cur_count; ++i) {
        r->last_clips[i] = cur_buf[i];
        if (out_rects && i < max_rects) {
            out_rects[i] = cur_buf[i];
        }
    }
    return cur_count;
}

uint32_t gem_compositor_flush_damage(gem_reactor_t *r) {
    uint32_t i;
    uint32_t flushed_rects = 0u;
    if (!r || r->magic != GEM_REACTOR_MAGIC) {
        return 0u;
    }
    r->wind_update_locked = 1u;
    for (i = 0u; i < GEM_REACTOR_MAX_SURFACES; ++i) {
        gem_surface_t *s = &r->surfaces[i];
        if (s->active && s->visible && s->dirty) {
            gem_rect_t clips[GEM_REACTOR_MAX_CLIP_RECTS];
            uint32_t n = gem_compositor_compute_visible(r, s->surface_id, clips, GEM_REACTOR_MAX_CLIP_RECTS);
            gem_fsm_transition(r, GEM_FSM_S3_COMPOSITE);
            s->dirty = 0u;
            flushed_rects += n;
            r->damage_dispatches += 1u;
            (void)gem_push_cqe(r, GEM_CQE_WM_REDRAW, s->surface_id, GEM_CQE_OK, GEM_EV_DAMAGE, (uint32_t)s->z_order, (int32_t)n);
        }
    }
    r->wind_update_locked = 0u;
    return flushed_rects;
}
