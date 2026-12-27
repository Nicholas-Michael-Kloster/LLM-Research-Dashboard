#include "dri_flexos_async.h"

#include <string.h>

void dri_flexos_init(dri_flexos_ctx_t *ctx) {
    uint32_t i;
    if (!ctx) return;
    memset(ctx, 0, sizeof(*ctx));
    for (i = 0u; i < DRI_MAX_PROCS; ++i) {
        ctx->procs[i].swi_enabled = 1u;
    }
}

void dri_nodisp(dri_flexos_ctx_t *ctx) {
    if (!ctx) return;
    if (ctx->indisp < 0xFFFFFFFFu) {
        ctx->indisp += 1u;
    }
}

int32_t dri_okdisp(dri_flexos_ctx_t *ctx) {
    if (!ctx || ctx->indisp == 0u) return DRI_ERR_INVALID;
    ctx->indisp -= 1u;
    return DRI_OK;
}

static int32_t _enqueue_asr(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t fn_id,
                            uint64_t arg0, uint64_t arg1, uint8_t from_evb,
                            uint8_t allow_terminal) {
    uint32_t i;
    if (!ctx) return DRI_ERR_INVALID;
    for (i = 0u; i < DRI_MAX_ASRS; ++i) {
        if (!ctx->asr_pool[i].active) {
            dri_asr_entry_t *e = &ctx->asr_pool[i];
            e->active = 1u;
            e->priority = priority;
            e->from_evb = from_evb ? 1u : 0u;
            e->allow_terminal = allow_terminal ? 1u : 0u;
            e->fn_id = fn_id;
            e->reserved = 0u;
            ctx->asr_seq += 1u;
            e->seq = ctx->asr_seq;
            e->arg0 = arg0;
            e->arg1 = arg1;
            ctx->asrs_queued += 1u;
            return DRI_OK;
        }
    }
    return DRI_ERR_ASR_FULL;
}

int32_t dri_doasr(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t fn_id,
                  uint64_t arg0, uint64_t arg1) {
    return _enqueue_asr(ctx, priority, fn_id, arg0, arg1, 0u, 1u);
}

int32_t dri_doasr_evb(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t fn_id,
                      uint64_t arg0, uint64_t arg1, uint8_t allow_terminal) {
    return _enqueue_asr(ctx, priority, fn_id, arg0, arg1, 1u, allow_terminal);
}

int32_t dri_nextasr(dri_flexos_ctx_t *ctx, uint8_t priority, uint16_t next_fn_id,
                    uint64_t arg0, uint64_t arg1, uint8_t allow_terminal) {
    int32_t rc;
    if (!ctx || !ctx->in_asr) return DRI_ERR_INVALID;
    rc = _enqueue_asr(ctx, priority, next_fn_id, arg0, arg1, 1u, allow_terminal);
    if (rc == DRI_OK) {
        ctx->current_did_next = 1u;
        ctx->asrs_chained += 1u;
    }
    return rc;
}

int32_t dri_asr_mark_terminal(dri_flexos_ctx_t *ctx) {
    if (!ctx || !ctx->in_asr) return DRI_ERR_INVALID;
    ctx->current_did_next = 1u;
    return DRI_OK;
}

uint32_t dri_asr_pending_count(const dri_flexos_ctx_t *ctx) {
    uint32_t i;
    uint32_t cnt = 0u;
    if (!ctx) return 0u;
    for (i = 0u; i < DRI_MAX_ASRS; ++i) {
        if (ctx->asr_pool[i].active) cnt += 1u;
    }
    return cnt;
}

int32_t dri_dispatch_drain_asrs(dri_flexos_ctx_t *ctx, dri_asr_fn_t cb, void *user_data) {
    int32_t drained = 0;
    if (!ctx) return DRI_ERR_INVALID;
    if (ctx->indisp > 0u) return 0; /* deferred by NODISP */
    if (ctx->in_asr) return DRI_ERR_INVALID;

    for (;;) {
        uint32_t i;
        int32_t best_idx = -1;
        for (i = 0u; i < DRI_MAX_ASRS; ++i) {
            const dri_asr_entry_t *cand = &ctx->asr_pool[i];
            if (!cand->active) continue;
            if (best_idx < 0) {
                best_idx = (int32_t)i;
            } else {
                const dri_asr_entry_t *best = &ctx->asr_pool[best_idx];
                if (cand->priority < best->priority ||
                    (cand->priority == best->priority && cand->seq < best->seq)) {
                    best_idx = (int32_t)i;
                }
            }
        }
        if (best_idx < 0) break;

        dri_asr_entry_t snapshot = ctx->asr_pool[best_idx];
        ctx->asr_pool[best_idx].active = 0u;

        ctx->in_asr = 1u;
        ctx->current_needs_next = (snapshot.from_evb && !snapshot.allow_terminal) ? 1u : 0u;
        ctx->current_did_next = 0u;

        if (ctx->exec_log_count < DRI_FLEXOS_EXEC_LOG_CAP) {
            ctx->exec_log_fn[ctx->exec_log_count] = snapshot.fn_id;
        }
        ctx->exec_log_count += 1u;
        ctx->asrs_executed += 1u;

        if (cb) {
            cb(ctx, &snapshot, user_data);
        }

        uint8_t faulted = (ctx->current_needs_next && !ctx->current_did_next) ? 1u : 0u;
        ctx->in_asr = 0u;
        ctx->current_needs_next = 0u;
        ctx->current_did_next = 0u;
        drained += 1;

        if (faulted) {
            ctx->nextasr_faults += 1u;
            return DRI_ERR_NEXTASR_REQUIRED;
        }
    }
    return drained;
}

int32_t dri_ev_alloc(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t flags,
                     uint8_t swi_vector, uint8_t evasr_enabled, uint8_t evasr_prio,
                     uint16_t evasr_fn_id, uint64_t tag, uint32_t *out_mask) {
    dri_proc_ev_table_t *pt;
    uint32_t free_mask;
    uint8_t idx = 0u;
    uint32_t found;
    dri_evb_t *ev;

    if (!ctx || pid >= DRI_MAX_PROCS || !out_mask) return DRI_ERR_INVALID;
    pt = &ctx->procs[pid];
    free_mask = (~pt->p_evbits) & DRI_FLEXOS_EVENT_MASK31;
    if (free_mask == 0u) return DRI_ERR_FULL;

    /* Reuse Willow Cove BMI1/BMI2 scanner from dri_cern_primitives.h */
    found = dri_bmi2_scan_mask64((uint64_t)free_mask, &idx, 1u);
    if (found == 0u || idx >= DRI_MAX_EVENTS_PER_PROC) return DRI_ERR_FULL;

    pt->p_evbits |= (1u << idx);
    pt->p_evflg &= ~(1u << idx);
    pt->p_evwait &= ~(1u << idx);
    pt->swi_pending_mask &= ~(1u << idx);

    ev = &pt->slots[idx];
    memset(ev, 0, sizeof(*ev));
    ev->state = (uint8_t)DRI_EV_PENDING_VAL;
    ev->flags = (uint8_t)(flags & (DRI_EV_NOCANCEL | DRI_EV_ASR));
    ev->bit_idx = idx;
    ev->swi_vector = swi_vector;
    ev->evasr_enabled = evasr_enabled ? 1u : 0u;
    ev->evasr_prio = evasr_prio;
    ev->evasr_fn_id = evasr_fn_id;
    ev->retcode = 0;
    ev->tag = tag;

    *out_mask = (1u << idx);
    return DRI_OK;
}

int32_t dri_ev_complete(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t mask, int32_t retcode) {
    dri_proc_ev_table_t *pt;
    uint32_t target;
    uint8_t indices[DRI_MAX_EVENTS_PER_PROC];
    uint32_t count;
    uint32_t i;

    if (!ctx || pid >= DRI_MAX_PROCS) return DRI_ERR_INVALID;
    pt = &ctx->procs[pid];
    target = mask & pt->p_evbits & DRI_FLEXOS_EVENT_MASK31;
    if (target == 0u) return DRI_ERR_INVALID;

    count = dri_bmi2_scan_mask64((uint64_t)target, indices, DRI_MAX_EVENTS_PER_PROC);
    for (i = 0u; i < count; ++i) {
        uint8_t idx = indices[i];
        dri_evb_t *ev;
        if (idx >= DRI_MAX_EVENTS_PER_PROC) continue;
        ev = &pt->slots[idx];
        if (ev->state != (uint8_t)DRI_EV_PENDING_VAL) continue;
        ev->state = (uint8_t)DRI_EV_DONE_VAL;
        ev->flags |= (uint8_t)DRI_EV_COMPLETE;
        ev->retcode = retcode;
        pt->p_evflg |= (1u << idx);
        if (ev->swi_vector != 0u) {
            pt->swi_pending_mask |= (1u << idx);
        }
        if (ev->evasr_enabled) {
            int32_t rc = dri_doasr_evb(ctx, ev->evasr_prio, ev->evasr_fn_id,
                                       (uint64_t)pid, ev->tag, 1u);
            if (rc != DRI_OK) return rc;
        }
    }
    return DRI_OK;
}

int32_t dri_ev_wait_mask(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t wait_mask,
                         uint32_t *out_ready_mask) {
    dri_proc_ev_table_t *pt;
    uint32_t valid;
    uint32_t ready;

    if (!ctx || pid >= DRI_MAX_PROCS || !out_ready_mask) return DRI_ERR_INVALID;
    if (ctx->in_asr) {
        ctx->wait_in_asr_blocks += 1u;
        *out_ready_mask = 0u;
        return DRI_ERR_ASR_CANNOT_WAIT;
    }

    pt = &ctx->procs[pid];
    valid = wait_mask & pt->p_evbits & DRI_FLEXOS_EVENT_MASK31;
    if (valid == 0u) {
        *out_ready_mask = 0u;
        return DRI_ERR_INVALID;
    }

    ready = pt->p_evflg & valid;
    if (ready != 0u) {
        pt->p_evwait &= ~ready;
        *out_ready_mask = ready;
        return DRI_OK;
    }

    pt->p_evwait |= valid;
    *out_ready_mask = 0u;
    return DRI_OK;
}

uint32_t dri_ev_status(const dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t query_mask) {
    const dri_proc_ev_table_t *pt;
    if (!ctx || pid >= DRI_MAX_PROCS) return 0u;
    pt = &ctx->procs[pid];
    return pt->p_evflg & query_mask & pt->p_evbits & DRI_FLEXOS_EVENT_MASK31;
}

int32_t dri_ev_return(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t bit_idx,
                      int32_t *out_retcode) {
    dri_proc_ev_table_t *pt;
    uint32_t bit;
    dri_evb_t *ev;

    if (!ctx || pid >= DRI_MAX_PROCS || bit_idx >= DRI_MAX_EVENTS_PER_PROC) {
        return DRI_ERR_INVALID;
    }
    pt = &ctx->procs[pid];
    bit = 1u << bit_idx;
    if ((pt->p_evbits & bit) == 0u || (pt->p_evflg & bit) == 0u) {
        return DRI_ERR_INVALID;
    }
    ev = &pt->slots[bit_idx];
    if (out_retcode) *out_retcode = ev->retcode;

    pt->p_evbits &= ~bit;
    pt->p_evflg &= ~bit;
    pt->p_evwait &= ~bit;
    pt->swi_pending_mask &= ~bit;
    memset(ev, 0, sizeof(*ev));
    return DRI_OK;
}

int32_t dri_ev_cancel_mask(dri_flexos_ctx_t *ctx, uint32_t pid, uint32_t cancel_mask,
                           uint32_t *out_cancelled_mask) {
    dri_proc_ev_table_t *pt;
    uint32_t target;
    uint8_t indices[DRI_MAX_EVENTS_PER_PROC];
    uint32_t count;
    uint32_t i;
    uint32_t cancelled = 0u;
    uint32_t blocked = 0u;

    if (!ctx || pid >= DRI_MAX_PROCS || !out_cancelled_mask) return DRI_ERR_INVALID;
    pt = &ctx->procs[pid];
    target = cancel_mask & pt->p_evbits & DRI_FLEXOS_EVENT_MASK31;
    count = dri_bmi2_scan_mask64((uint64_t)target, indices, DRI_MAX_EVENTS_PER_PROC);

    for (i = 0u; i < count; ++i) {
        uint8_t idx = indices[i];
        dri_evb_t *ev;
        if (idx >= DRI_MAX_EVENTS_PER_PROC) continue;
        ev = &pt->slots[idx];
        if (ev->state != (uint8_t)DRI_EV_PENDING_VAL) continue;
        if ((ev->flags & (uint8_t)DRI_EV_NOCANCEL) != 0u) {
            pt->nocancel_blocks += 1u;
            blocked += 1u;
            continue;
        }
        ev->state = (uint8_t)DRI_EV_CANCELLED_VAL;
        ev->flags |= (uint8_t)DRI_EV_CANCEL;
        ev->retcode = DRI_ERR_EVENT_CANCELLED;
        pt->p_evflg |= (1u << idx);
        pt->cancel_count += 1u;
        cancelled |= (1u << idx);
    }

    *out_cancelled_mask = cancelled;
    if (cancelled == 0u && blocked > 0u) {
        return DRI_ERR_EVENT_NOCANCEL;
    }
    return DRI_OK;
}

int32_t dri_swi_set_enable(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t enable) {
    if (!ctx || pid >= DRI_MAX_PROCS) return DRI_ERR_INVALID;
    ctx->procs[pid].swi_enabled = enable ? 1u : 0u;
    return DRI_OK;
}

uint32_t dri_swi_drain(dri_flexos_ctx_t *ctx, uint32_t pid, uint8_t *out_vectors,
                       uint32_t max_out) {
    dri_proc_ev_table_t *pt;
    uint8_t indices[DRI_MAX_EVENTS_PER_PROC];
    uint32_t count;
    uint32_t emitted = 0u;
    uint32_t i;

    if (!ctx || pid >= DRI_MAX_PROCS) return 0u;
    pt = &ctx->procs[pid];
    if (!pt->swi_enabled || pt->swi_pending_mask == 0u) return 0u;

    count = dri_bmi2_scan_mask64((uint64_t)pt->swi_pending_mask, indices,
                                 DRI_MAX_EVENTS_PER_PROC);
    pt->in_swi = 1u;
    for (i = 0u; i < count && emitted < max_out; ++i) {
        uint8_t idx = indices[i];
        uint8_t vec;
        if (idx >= DRI_MAX_EVENTS_PER_PROC) continue;
        vec = pt->slots[idx].swi_vector;
        pt->swi_pending_mask &= ~(1u << idx);
        if (vec != 0u) {
            if (out_vectors) out_vectors[emitted] = vec;
            emitted += 1u;
            pt->swi_fire_count += 1u;
        }
    }
    pt->in_swi = 0u;
    return emitted;
}

int32_t dri_seg_register(dri_flexos_ctx_t *ctx, uint8_t kind, uint8_t ring,
                         uint8_t perms, uint64_t base, uint64_t size,
                         uint8_t draughts_sq, uint32_t *out_seg_id) {
    uint32_t i;
    if (!ctx || size == 0u || !out_seg_id) return DRI_ERR_INVALID;
    if (ring != (uint8_t)DRI_RING_PL0_VAL && ring != (uint8_t)DRI_RING_PL3_VAL) {
        return DRI_ERR_INVALID;
    }
    if (draughts_sq > 32u) return DRI_ERR_INVALID;
    /* Overflow guard on [base, base + size) */
    if (base + size < base) return DRI_ERR_INVALID;

    /* Strict W^X enforcement + kind discipline */
    if ((perms & DRI_SEG_WRITE) && (perms & DRI_SEG_EXEC)) {
        ctx->wx_violations += 1u;
        return DRI_ERR_WX_VIOLATION;
    }
    if (kind == (uint8_t)DRI_SEG_CODE_VAL && (perms & DRI_SEG_WRITE)) {
        ctx->wx_violations += 1u;
        return DRI_ERR_WX_VIOLATION;
    }
    if ((kind == (uint8_t)DRI_SEG_DATA_VAL || kind == (uint8_t)DRI_SEG_HEAP_VAL ||
         kind == (uint8_t)DRI_SEG_STACK_VAL) && (perms & DRI_SEG_EXEC)) {
        ctx->wx_violations += 1u;
        return DRI_ERR_WX_VIOLATION;
    }

    for (i = 0u; i < DRI_MAX_SEGMENTS; ++i) {
        if (!ctx->segs[i].active) {
            dri_mem_seg_t *s = &ctx->segs[i];
            s->active = 1u;
            s->kind = kind;
            s->ring = ring;
            s->perms = perms;
            if (ring == (uint8_t)DRI_RING_PL0_VAL) {
                s->perms |= (uint8_t)DRI_SEG_SYSTEM;
            }
            s->draughts_sq = draughts_sq;
            s->base = base;
            s->size = size;
            *out_seg_id = i;
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

uint32_t dri_mrange_check(dri_flexos_ctx_t *ctx, uint8_t caller_ring,
                          uint64_t addr, uint64_t len,
                          uint8_t want_write, uint8_t want_exec) {
    uint32_t i;
    if (!ctx || len == 0u || (addr + len < addr)) {
        if (ctx) ctx->mrange_faults += 1u;
        return (uint32_t)DRI_MRANGE_E_ERR;
    }
    if (caller_ring != (uint8_t)DRI_RING_PL0_VAL && caller_ring != (uint8_t)DRI_RING_PL3_VAL) {
        ctx->mrange_faults += 1u;
        return (uint32_t)DRI_MRANGE_E_ERR;
    }

    for (i = 0u; i < DRI_MAX_SEGMENTS; ++i) {
        const dri_mem_seg_t *s = &ctx->segs[i];
        if (!s->active) continue;
        if (addr >= s->base && (addr + len) <= (s->base + s->size)) {
            uint32_t attrs = 0u;
            /* PL3 user process cannot touch PL0 / SYSTEM segments */
            if (caller_ring == (uint8_t)DRI_RING_PL3_VAL &&
                (s->ring == (uint8_t)DRI_RING_PL0_VAL || (s->perms & DRI_SEG_SYSTEM))) {
                ctx->mrange_faults += 1u;
                return (uint32_t)DRI_MRANGE_E_ERR;
            }
            if (want_write && (s->perms & DRI_SEG_WRITE) == 0u) {
                ctx->mrange_faults += 1u;
                return (uint32_t)DRI_MRANGE_E_ERR;
            }
            if (want_exec && (s->perms & DRI_SEG_EXEC) == 0u) {
                ctx->mrange_faults += 1u;
                return (uint32_t)DRI_MRANGE_E_ERR;
            }
            if ((s->perms & DRI_SEG_WRITE) == 0u) {
                attrs |= (uint32_t)DRI_MRANGE_RD_ONLY;
            }
            if (s->ring == (uint8_t)DRI_RING_PL0_VAL || (s->perms & DRI_SEG_SYSTEM)) {
                attrs |= (uint32_t)DRI_MRANGE_SYS_SPC;
            }
            return attrs;
        }
    }
    ctx->mrange_faults += 1u;
    return (uint32_t)DRI_MRANGE_E_ERR;
}
