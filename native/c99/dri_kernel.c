#include "dri_kernel.h"

#include <string.h>

static void copy_name(char dst[DRI_NAME_LEN], const char *src) {
    size_t i = 0;
    if (src != NULL) {
        for (; i + 1u < DRI_NAME_LEN && src[i] != '\0'; ++i) {
            dst[i] = src[i];
        }
    }
    dst[i] = '\0';
}

static dri_pd_t *find_pd(dri_kernel_t *k, int32_t pid) {
    for (uint32_t i = 0; i < DRI_MAX_PROCS; ++i) {
        if (k->procs[i].state != DRI_PROC_FREE && k->procs[i].pid == pid) {
            return &k->procs[i];
        }
    }
    return NULL;
}

static const dri_pd_t *find_pd_const(const dri_kernel_t *k, int32_t pid) {
    for (uint32_t i = 0; i < DRI_MAX_PROCS; ++i) {
        if (k->procs[i].state != DRI_PROC_FREE && k->procs[i].pid == pid) {
            return &k->procs[i];
        }
    }
    return NULL;
}

static void ready_remove(dri_kernel_t *k, int32_t pid) {
    for (uint32_t i = 0; i < k->ready_count; ++i) {
        if (k->ready_list[i] == pid) {
            for (uint32_t j = i; j + 1u < k->ready_count; ++j) {
                k->ready_list[j] = k->ready_list[j + 1u];
            }
            k->ready_count--;
            return;
        }
    }
}

static void ready_insert(dri_kernel_t *k, int32_t pid, uint8_t resource_boost) {
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL) {
        return;
    }
    ready_remove(k, pid);
    pd->state = DRI_PROC_READY;
    if (k->ready_count >= DRI_MAX_PROCS) {
        return;
    }
    uint32_t pos = k->ready_count;
    for (uint32_t i = 0; i < k->ready_count; ++i) {
        const dri_pd_t *other = find_pd_const(k, k->ready_list[i]);
        if (other == NULL) {
            continue;
        }
        if (resource_boost) {
            if (pd->priority <= other->priority) {
                pos = i;
                break;
            }
        } else {
            if (pd->priority < other->priority) {
                pos = i;
                break;
            }
        }
    }
    for (uint32_t j = k->ready_count; j > pos; --j) {
        k->ready_list[j] = k->ready_list[j - 1u];
    }
    k->ready_list[pos] = pid;
    k->ready_count++;
}

void dri_kernel_init(dri_kernel_t *k) {
    if (k == NULL) {
        return;
    }
    memset(k, 0, sizeof(*k));
    k->next_pid = 1;
    k->running_pid = -1;
    for (uint32_t i = 0; i < DRI_MAX_PROCS; ++i) {
        k->procs[i].wait_mx_idx = -1;
    }
    for (uint32_t i = 0; i < DRI_MAX_MX; ++i) {
        k->mxs[i].owner_pid = -1;
    }
    for (uint32_t i = 0; i < DRI_MAX_FLAGS; ++i) {
        k->flags[i].waiter_pid = -1;
    }
}

int32_t dri_lock_acquire(dri_kernel_t *k, dri_lock_level_t level) {
    if (k == NULL || level == DRI_LOCK_NONE || k->lock_depth >= 8u) {
        return DRI_ERR_INVALID;
    }
    if (k->lock_depth > 0u && level <= k->lock_stack[k->lock_depth - 1u]) {
        k->lock_violations++;
        return DRI_ERR_LOCK_ORDER;
    }
    k->lock_stack[k->lock_depth++] = level;
    return DRI_OK;
}

int32_t dri_lock_release(dri_kernel_t *k, dri_lock_level_t level) {
    if (k == NULL || k->lock_depth == 0u || k->lock_stack[k->lock_depth - 1u] != level) {
        if (k != NULL) {
            k->lock_violations++;
        }
        return DRI_ERR_LOCK_ORDER;
    }
    k->lock_depth--;
    return DRI_OK;
}

int32_t dri_spawn_process(dri_kernel_t *k, const char *name, uint8_t prio, uint8_t pf_sys, uint8_t pf_keep) {
    if (k == NULL) {
        return DRI_ERR_INVALID;
    }
    for (uint32_t i = 0; i < DRI_MAX_PROCS; ++i) {
        if (k->procs[i].state == DRI_PROC_FREE || k->procs[i].state == DRI_PROC_TERM) {
            dri_pd_t *pd = &k->procs[i];
            memset(pd, 0, sizeof(*pd));
            pd->pid = k->next_pid++;
            copy_name(pd->name, name);
            pd->priority = prio;
            pd->state = DRI_PROC_READY;
            pd->pf_sys = pf_sys;
            pd->pf_keep = pf_keep;
            pd->wait_mx_idx = -1;
            ready_insert(k, pd->pid, 0u);
            return pd->pid;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_create_mx(dri_kernel_t *k, const char *name) {
    if (k == NULL) {
        return DRI_ERR_INVALID;
    }
    for (uint32_t i = 0; i < DRI_MAX_MX; ++i) {
        if (!k->mxs[i].active) {
            memset(&k->mxs[i], 0, sizeof(k->mxs[i]));
            copy_name(k->mxs[i].name, name);
            k->mxs[i].active = 1u;
            k->mxs[i].owner_pid = -1;
            return (int32_t)i;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_acquire_mx(dri_kernel_t *k, int32_t mx_idx, int32_t pid) {
    if (k == NULL || mx_idx < 0 || (uint32_t)mx_idx >= DRI_MAX_MX || !k->mxs[mx_idx].active) {
        return DRI_ERR_INVALID;
    }
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL || pd->state == DRI_PROC_TERM) {
        return DRI_ERR_INVALID;
    }
    dri_mx_t *mx = &k->mxs[mx_idx];
    if (mx->owner_pid < 0 || mx->owner_pid == pid) {
        mx->owner_pid = pid;
        return 1; /* acquired */
    }
    mx->contentions++;
    ready_remove(k, pid);
    if (k->running_pid == pid) {
        k->running_pid = -1;
    }
    pd->state = DRI_PROC_WAIT_MX;
    pd->pf_resource = 1u;
    pd->wait_mx_idx = (int8_t)mx_idx;
    if (mx->waiter_count < DRI_MAX_PROCS) {
        /* Priority-ordered waiter insertion */
        uint32_t pos = mx->waiter_count;
        for (uint32_t i = 0; i < mx->waiter_count; ++i) {
            const dri_pd_t *other = find_pd_const(k, mx->waiters[i]);
            if (other != NULL && pd->priority < other->priority) {
                pos = i;
                break;
            }
        }
        for (uint32_t j = mx->waiter_count; j > pos; --j) {
            mx->waiters[j] = mx->waiters[j - 1u];
        }
        mx->waiters[pos] = pid;
        mx->waiter_count++;
    }
    return 0; /* blocked */
}

int32_t dri_release_mx(dri_kernel_t *k, int32_t mx_idx, int32_t pid) {
    if (k == NULL || mx_idx < 0 || (uint32_t)mx_idx >= DRI_MAX_MX || !k->mxs[mx_idx].active) {
        return DRI_ERR_INVALID;
    }
    dri_mx_t *mx = &k->mxs[mx_idx];
    if (mx->owner_pid != pid) {
        return DRI_ERR_UNOWNED_MX;
    }
    if (mx->waiter_count > 0u) {
        int32_t next_pid = mx->waiters[0];
        for (uint32_t j = 0; j + 1u < mx->waiter_count; ++j) {
            mx->waiters[j] = mx->waiters[j + 1u];
        }
        mx->waiter_count--;
        mx->owner_pid = next_pid;
        dri_pd_t *npd = find_pd(k, next_pid);
        if (npd != NULL) {
            npd->wait_mx_idx = -1;
            ready_insert(k, next_pid, 1u); /* pf_resource wake-boost */
        }
        return next_pid;
    }
    mx->owner_pid = -1;
    return DRI_OK;
}

static void rlsmx_restart_from_head(dri_kernel_t *k, int32_t pid) {
    for (;;) {
        int32_t found = -1;
        for (uint32_t i = 0; i < DRI_MAX_MX; ++i) {
            if (k->mxs[i].active && k->mxs[i].owner_pid == pid) {
                found = (int32_t)i;
                break;
            }
        }
        if (found < 0) {
            break;
        }
        dri_release_mx(k, found, pid);
    }
}

int32_t dri_flag_wait(dri_kernel_t *k, uint32_t flag_id, int32_t pid) {
    if (k == NULL || flag_id >= DRI_MAX_FLAGS) {
        return DRI_ERR_INVALID;
    }
    dri_flag_t *f = &k->flags[flag_id];
    if (f->is_set) {
        f->is_set = 0u;
        return 1; /* consumed */
    }
    if (f->waiter_pid >= 0 && f->waiter_pid != pid) {
        return DRI_ERR_FLAG_UNDERRUN;
    }
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL) {
        return DRI_ERR_INVALID;
    }
    ready_remove(k, pid);
    pd->state = DRI_PROC_WAIT_FLAG;
    pd->pf_resource = 1u;
    f->waiter_pid = pid;
    return 0; /* blocked */
}

int32_t dri_flag_set(dri_kernel_t *k, uint32_t flag_id) {
    if (k == NULL || flag_id >= DRI_MAX_FLAGS) {
        return DRI_ERR_INVALID;
    }
    dri_flag_t *f = &k->flags[flag_id];
    if (f->flg_ignore) {
        f->flg_ignore = 0u;
        return 2; /* absorbed stale IRQ */
    }
    if (f->waiter_pid >= 0) {
        int32_t wpid = f->waiter_pid;
        f->waiter_pid = -1;
        ready_insert(k, wpid, 1u);
        return 1; /* woke waiter */
    }
    if (f->is_set) {
        f->overruns++;
        return DRI_ERR_FLAG_OVERRUN;
    }
    f->is_set = 1u;
    return DRI_OK;
}

int32_t dri_enter_tempkeep(dri_kernel_t *k, int32_t pid) {
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL) {
        return DRI_ERR_INVALID;
    }
    if (pd->tkcnt < 255u) {
        pd->tkcnt++;
    }
    return (int32_t)pd->tkcnt;
}

int32_t dri_exit_tempkeep(dri_kernel_t *k, int32_t pid) {
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL) {
        return DRI_ERR_INVALID;
    }
    if (pd->tkcnt > 0u) {
        pd->tkcnt--;
    }
    if (pd->tkcnt == 0u && pd->pf_ctlc) {
        return dri_abort_process(k, pid, 0u);
    }
    return DRI_OK;
}

int32_t dri_abort_process(dri_kernel_t *k, int32_t pid, uint8_t force) {
    dri_pd_t *pd = find_pd(k, pid);
    if (pd == NULL) {
        return DRI_ERR_INVALID;
    }
    if (pd->pf_keep && !force) {
        return DRI_ERR_PROTECTED_KEEP;
    }
    if (pd->tkcnt > 0u && !force) {
        pd->pf_ctlc = 1u;
        return 1; /* deferred until exit_tempkeep */
    }
    ready_remove(k, pid);
    if (k->running_pid == pid) {
        k->running_pid = -1;
    }
    for (uint32_t i = 0; i < DRI_MAX_MX; ++i) {
        dri_mx_t *mx = &k->mxs[i];
        for (uint32_t j = 0; j < mx->waiter_count; ++j) {
            if (mx->waiters[j] == pid) {
                for (uint32_t m = j; m + 1u < mx->waiter_count; ++m) {
                    mx->waiters[m] = mx->waiters[m + 1u];
                }
                mx->waiter_count--;
                break;
            }
        }
    }
    for (uint32_t i = 0; i < DRI_MAX_FLAGS; ++i) {
        if (k->flags[i].waiter_pid == pid) {
            k->flags[i].waiter_pid = -1;
            k->flags[i].flg_ignore = 1u;
        }
    }
    rlsmx_restart_from_head(k, pid);
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        if (k->locks[i].active && k->locks[i].pid == pid) {
            k->locks[i].active = 0u;
        }
    }
    pd->state = DRI_PROC_TERM;
    pd->wait_mx_idx = -1;
    return DRI_OK;
}

int32_t dri_lock_records(dri_kernel_t *k, uint32_t file_id, int32_t pid, uint32_t start_rec, uint32_t end_rec) {
    if (k == NULL || end_rec < start_rec) {
        return DRI_ERR_INVALID;
    }
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        const dri_reclock_t *lk = &k->locks[i];
        if (lk->active && lk->file_id == file_id && lk->pid != pid) {
            if (!(end_rec < lk->start_rec || start_rec > lk->end_rec)) {
                return DRI_ERR_LOCK_CONFLICT;
            }
        }
    }
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        if (!k->locks[i].active) {
            k->locks[i].active = 1u;
            k->locks[i].pid = pid;
            k->locks[i].file_id = file_id;
            k->locks[i].start_rec = start_rec;
            k->locks[i].end_rec = end_rec;
            return (int32_t)i;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_unlock_records(dri_kernel_t *k, uint32_t file_id, int32_t pid, uint32_t start_rec, uint32_t end_rec) {
    if (k == NULL || end_rec < start_rec) {
        return DRI_ERR_INVALID;
    }
    /* Pass 1: atomic capacity pre-check for SPLIT cases */
    int32_t active_cnt = 0;
    int32_t delta = 0;
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        const dri_reclock_t *lk = &k->locks[i];
        if (!lk->active) {
            continue;
        }
        active_cnt++;
        if (lk->file_id != file_id || lk->pid != pid) {
            continue;
        }
        if (end_rec < lk->start_rec || start_rec > lk->end_rec) {
            continue;
        }
        if (start_rec <= lk->start_rec && end_rec >= lk->end_rec) {
            delta--; /* COVER */
        } else if (start_rec > lk->start_rec && end_rec < lk->end_rec) {
            delta++; /* SPLIT */
        }
    }
    if (active_cnt + delta > (int32_t)DRI_MAX_LOCKS) {
        return DRI_ERR_SPLIT_OVERFLOW;
    }

    /* Pass 2: apply 4-way algebra atomically */
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        dri_reclock_t *lk = &k->locks[i];
        if (!lk->active || lk->file_id != file_id || lk->pid != pid) {
            continue;
        }
        if (end_rec < lk->start_rec || start_rec > lk->end_rec) {
            continue;
        }
        if (start_rec <= lk->start_rec && end_rec >= lk->end_rec) {
            lk->active = 0u; /* COVER */
        } else if (start_rec > lk->start_rec && end_rec < lk->end_rec) {
            uint32_t orig_end = lk->end_rec;
            lk->end_rec = start_rec - 1u; /* SPLIT left */
            for (uint32_t s = 0; s < DRI_MAX_LOCKS; ++s) {
                if (!k->locks[s].active) {
                    k->locks[s].active = 1u;
                    k->locks[s].pid = pid;
                    k->locks[s].file_id = file_id;
                    k->locks[s].start_rec = end_rec + 1u;
                    k->locks[s].end_rec = orig_end;
                    break;
                }
            }
        } else if (start_rec <= lk->start_rec) {
            lk->start_rec = end_rec + 1u; /* PREFIX */
        } else {
            lk->end_rec = start_rec - 1u; /* SUFFIX */
        }
    }
    return DRI_OK;
}

int32_t dri_detect_mx_cycle(const dri_kernel_t *k) {
    if (k == NULL) {
        return 0;
    }
    for (uint32_t i = 0; i < DRI_MAX_PROCS; ++i) {
        if (k->procs[i].state != DRI_PROC_WAIT_MX) {
            continue;
        }
        int32_t start_pid = k->procs[i].pid;
        int32_t cur = start_pid;
        for (uint32_t hop = 0; hop < DRI_MAX_PROCS; ++hop) {
            const dri_pd_t *pd = find_pd_const(k, cur);
            if (pd == NULL || pd->state != DRI_PROC_WAIT_MX || pd->wait_mx_idx < 0) {
                break;
            }
            int32_t owner = k->mxs[pd->wait_mx_idx].owner_pid;
            if (owner < 0) {
                break;
            }
            if (owner == start_pid) {
                return 1; /* circular deadlock detected */
            }
            cur = owner;
        }
    }
    return 0;
}

int32_t dri_step_tick(dri_kernel_t *k) {
    if (k == NULL) {
        return DRI_ERR_INVALID;
    }
    k->tick++;
    if (k->ready_count == 0u) {
        k->running_pid = -1;
        return 0;
    }
    int32_t pid = k->ready_list[0];
    ready_remove(k, pid);
    dri_pd_t *pd = find_pd(k, pid);
    if (pd != NULL) {
        pd->state = DRI_PROC_RUN;
        pd->cpu_ticks++;
        k->running_pid = pid;
        ready_insert(k, pid, 0u);
    }
    return pid;
}

/* =========================================================================
 * Pillar 1: 64B-Aligned Wupper Ring, Torn-Write Guard, March BIST, Freeze
 * ========================================================================= */

void dri_wupper_ring_init(dri_wupper_ring_t *r) {
    if (r == NULL) {
        return;
    }
    memset(r, 0, sizeof(*r));
    r->even_write = 1u;
    r->even_read = 1u;
}

int32_t dri_wupper_ring_is_empty(const dri_wupper_ring_t *r) {
    if (r == NULL) {
        return 1;
    }
    return (r->write_idx == r->read_idx && r->even_write == r->even_read) ? 1 : 0;
}

int32_t dri_wupper_ring_is_full(const dri_wupper_ring_t *r) {
    if (r == NULL) {
        return 0;
    }
    return (r->write_idx == r->read_idx && r->even_write != r->even_read) ? 1 : 0;
}

uint32_t dri_wupper_ring_count(const dri_wupper_ring_t *r) {
    if (r == NULL) {
        return 0u;
    }
    if (dri_wupper_ring_is_full(r)) {
        return DRI_WUPPER_RING_SLOTS;
    }
    if (r->write_idx >= r->read_idx) {
        return r->write_idx - r->read_idx;
    }
    return DRI_WUPPER_RING_SLOTS - (r->read_idx - r->write_idx);
}

int32_t dri_wupper_ring_push(dri_wupper_ring_t *r, const void *data, uint16_t len) {
    if (r == NULL || data == NULL || len > DRI_WUPPER_SLOT_BYTES) {
        return DRI_ERR_INVALID;
    }
    if (dri_wupper_ring_is_full(r)) {
        r->drops++;
        return DRI_ERR_FULL;
    }
    memset(r->slots[r->write_idx], 0, DRI_WUPPER_SLOT_BYTES);
    if (len > 0u) {
        memcpy(r->slots[r->write_idx], data, len);
    }
    r->slot_lens[r->write_idx] = len;
    r->write_idx++;
    if (r->write_idx == DRI_WUPPER_RING_SLOTS) {
        r->write_idx = 0u;
        r->even_write ^= 1u;
    }
    return DRI_OK;
}

int32_t dri_wupper_ring_pop(dri_wupper_ring_t *r, void *out_buf, uint16_t max_len) {
    if (r == NULL || out_buf == NULL) {
        return DRI_ERR_INVALID;
    }
    if (dri_wupper_ring_is_empty(r)) {
        return 0;
    }
    uint16_t len = r->slot_lens[r->read_idx];
    if (len > max_len) {
        return DRI_ERR_INVALID;
    }
    if (len > 0u) {
        memcpy(out_buf, r->slots[r->read_idx], len);
    }
    r->slot_lens[r->read_idx] = 0u;
    r->read_idx++;
    if (r->read_idx == DRI_WUPPER_RING_SLOTS) {
        r->read_idx = 0u;
        r->even_read ^= 1u;
    }
    return (int32_t)len;
}

int32_t dri_torn_write_pack(dri_torn_msg_t *msg, uint32_t seq, const void *data, uint32_t len) {
    if (msg == NULL || len > DRI_TORN_PAYLOAD_MAX || (len > 0u && data == NULL)) {
        return DRI_ERR_INVALID;
    }
    memset(msg, 0, sizeof(*msg));
    msg->head_len = len;
    msg->seq = seq;
    if (len > 0u) {
        memcpy(msg->payload, data, len);
    }
    uint32_t crc = dri_crc32c_hw(&msg->head_len, sizeof(msg->head_len), 0u);
    crc = dri_crc32c_hw(&msg->seq, sizeof(msg->seq), crc);
    crc = dri_crc32c_hw(msg->payload, len, crc);
    msg->crc32c = crc;
    msg->tail_len = len;
    return DRI_OK;
}

int32_t dri_torn_write_verify(const dri_torn_msg_t *msg) {
    if (msg == NULL) {
        return DRI_ERR_INVALID;
    }
    if (msg->head_len != msg->tail_len || msg->head_len > DRI_TORN_PAYLOAD_MAX) {
        return DRI_ERR_TORN_WRITE;
    }
    uint32_t crc = dri_crc32c_hw(&msg->head_len, sizeof(msg->head_len), 0u);
    crc = dri_crc32c_hw(&msg->seq, sizeof(msg->seq), crc);
    crc = dri_crc32c_hw(msg->payload, msg->head_len, crc);
    if (crc != msg->crc32c) {
        return DRI_ERR_TORN_WRITE;
    }
    return DRI_OK;
}

int32_t dri_march_bist_region(uint8_t *buf, size_t len) {
    if (buf == NULL || len == 0u) {
        return DRI_ERR_INVALID;
    }
    /* Pass 1: write 0x55 ascending */
    for (size_t i = 0; i < len; ++i) {
        buf[i] = 0x55u;
    }
    /* Pass 2: read 0x55 and write 0xAA ascending */
    for (size_t i = 0; i < len; ++i) {
        if (buf[i] != 0x55u) {
            return DRI_ERR_BIST_FAIL;
        }
        buf[i] = 0xAAu;
    }
    /* Pass 3: read 0xAA and scrub 0x00 descending */
    for (size_t i = len; i > 0u; --i) {
        if (buf[i - 1u] != 0xAAu) {
            return DRI_ERR_BIST_FAIL;
        }
        buf[i - 1u] = 0x00u;
    }
    for (size_t i = 0; i < len; ++i) {
        if (buf[i] != 0x00u) {
            return DRI_ERR_BIST_FAIL;
        }
    }
    return DRI_OK;
}

void dri_freeze_ring_init(dri_freeze_ring_t *f) {
    if (f == NULL) {
        return;
    }
    memset(f, 0, sizeof(*f));
}

int32_t dri_freeze_ring_record(dri_freeze_ring_t *f, uint32_t tick, uint32_t code, uint32_t detail) {
    if (f == NULL) {
        return DRI_ERR_INVALID;
    }
    if (f->frozen) {
        return 0;
    }
    f->events[f->head].tsc = dri_rdtsc_now();
    f->events[f->head].tick = tick;
    f->events[f->head].code = code;
    f->events[f->head].detail = detail;
    f->head = (f->head + 1u) & (DRI_FREEZE_RING_CAP - 1u);
    if (f->count < DRI_FREEZE_RING_CAP) {
        f->count++;
    }
    return 1;
}

void dri_freeze_ring_trigger(dri_freeze_ring_t *f, uint32_t freeze_code) {
    if (f == NULL || f->frozen) {
        return;
    }
    f->frozen = 1u;
    f->freeze_code = freeze_code;
}

void dri_freeze_ring_clear(dri_freeze_ring_t *f) {
    if (f == NULL) {
        return;
    }
    f->frozen = 0u;
    f->freeze_code = 0u;
}

/* =========================================================================
 * Pillar 2 [T1a]: O(1) Zero-Heap Fixed-Frequency Trigger Veto (FFTV)
 * ========================================================================= */

void dri_fftv_init(dri_fftv_t *f, uint32_t match_level, uint8_t run_mode) {
    if (f == NULL) {
        return;
    }
    memset(f, 0, sizeof(*f));
    f->lower_cut = DRI_FFTV_LOWER_CUT;
    f->upper_cut = DRI_FFTV_UPPER_CUT;
    f->period_rollover = DRI_FFTV_PERIOD_ROLLOVER;
    f->match_tolerance = DRI_FFTV_MATCH_TOL;
    if (match_level < 2u) {
        match_level = 2u;
    } else if (match_level > 10u) {
        match_level = 10u;
    }
    f->match_level = match_level;
    f->veto_duration = DRI_FFTV_VETO_DURATION;
    f->lea_grace = DRI_FFTV_LEA_GRACE;
    f->run_mode = run_mode ? 1u : 0u;
}

int32_t dri_fftv_observe(dri_fftv_t *f, uint64_t tick, dri_fftv_out_t *out) {
    if (f == NULL || out == NULL) {
        return DRI_ERR_INVALID;
    }
    memset(out, 0, sizeof(*out));
    uint8_t dual_disabled = (f->hw_jumper_disable && f->sw_disable) ? 1u : 0u;
    if (dual_disabled) {
        f->has_last_tick = 1u;
        f->last_tick = tick;
        out->disabled = 1u;
        out->tim_ok = 1u;
        out->match_count = f->match_count;
        out->veto_activations = f->veto_activations;
        return DRI_OK;
    }

    if (f->lea_active) {
        f->has_last_tick = 1u;
        f->last_tick = tick;
        out->veto_active = 1u;
        out->lea_active = 1u;
        out->kill_loop = 1u;
        out->rod_busy_out = 1u;
        out->tim_ok = 0u;
        out->match_count = f->match_count;
        out->veto_activations = f->veto_activations;
        return DRI_OK;
    }

    /* Check Local Emergency Action: triggers continuing > 2 us after veto assertion */
    if (f->has_veto_asserted && tick <= f->veto_until_tick) {
        if (tick > f->veto_asserted_tick && (tick - f->veto_asserted_tick) > (uint64_t)f->lea_grace) {
            f->lea_active = 1u;
            f->has_last_tick = 1u;
            f->last_tick = tick;
            out->veto_active = 1u;
            out->lea_active = 1u;
            out->kill_loop = 1u;
            out->rod_busy_out = 1u;
            out->tim_ok = 0u;
            out->match_count = f->match_count;
            out->veto_activations = f->veto_activations;
            return DRI_OK;
        }
    }

    if (f->has_last_tick) {
        uint64_t dt = (tick >= f->last_tick) ? (tick - f->last_tick) : 0u;
        if (dt < (uint64_t)f->lower_cut) {
            /* Below 2.125 us bandpass floor: ignore without decaying */
        } else if (dt >= (uint64_t)f->upper_cut) {
            uint64_t decay = (f->period_rollover > 0u) ? (dt / (uint64_t)f->period_rollover) : 1u;
            if (decay < 1u) {
                decay = 1u;
            }
            if (decay >= (uint64_t)f->match_count) {
                f->match_count = 0u;
            } else {
                f->match_count -= (uint32_t)decay;
            }
            f->has_prev_dt = 0u;
        } else {
            if (f->has_prev_dt) {
                uint64_t diff = (dt >= f->prev_dt) ? (dt - f->prev_dt) : (f->prev_dt - dt);
                if (diff <= (uint64_t)f->match_tolerance) {
                    f->match_count++;
                } else if (f->match_count > 0u) {
                    f->match_count--;
                }
            } else if (f->match_count > 0u) {
                f->match_count--;
            }
            f->prev_dt = dt;
            f->has_prev_dt = 1u;
        }
    }

    f->has_last_tick = 1u;
    f->last_tick = tick;

    if (f->match_count >= f->match_level && (!f->has_veto_asserted || tick > f->veto_until_tick)) {
        f->has_veto_asserted = 1u;
        f->veto_asserted_tick = tick;
        f->veto_until_tick = tick + (uint64_t)f->veto_duration;
        f->veto_activations++;
    }

    uint8_t veto_active = (f->has_veto_asserted && tick <= f->veto_until_tick) ? 1u : 0u;
    out->veto_active = veto_active;
    out->lea_active = f->lea_active;
    out->kill_loop = (f->lea_active || (veto_active && !f->run_mode)) ? 1u : 0u;
    out->rod_busy_out = (f->lea_active || (veto_active && f->run_mode)) ? 1u : 0u;
    out->tim_ok = f->lea_active ? 0u : 1u;
    out->match_count = f->match_count;
    out->veto_activations = f->veto_activations;
    return DRI_OK;
}

int32_t dri_fftv_clear_lea(dri_fftv_t *f, uint64_t current_tick) {
    if (f == NULL) {
        return DRI_ERR_INVALID;
    }
    if (f->has_veto_asserted && current_tick <= f->veto_until_tick) {
        return 0; /* refuse clear before 1 ms veto expires */
    }
    f->lea_active = 0u;
    f->match_count = 0u;
    f->has_prev_dt = 0u;
    f->has_veto_asserted = 0u;
    return 1;
}

/* =========================================================================
 * Pillar 3 [T1b]: Cross-Coupled Glitch-Free 3-Tier Stem-Layering MUX
 * ========================================================================= */

void dri_tier_mux_init(dri_tier_mux_t *m, uint8_t cloud_enabled, uint8_t qwen4_enabled) {
    if (m == NULL) {
        return;
    }
    memset(m, 0, sizeof(*m));
    m->active_tier = (uint8_t)DRI_TIER_ELIZA;
    m->pending_tier = (uint8_t)DRI_TIER_ELIZA;
    m->active_enable_mask = (uint8_t)(1u << DRI_TIER_ELIZA);
    m->cloud_enabled = cloud_enabled ? 1u : 0u;
    m->qwen4_enabled = qwen4_enabled ? 1u : 0u;
    m->tim_ok = 1u;
    m->stabilize_ticks = 1u; /* 1/8 of 8-tick window: all enables 0 (break-before-make) */
    m->drain_ticks = 7u;     /* 7/8 of 8-tick window: drain in-flight while BUSY high */
}

int32_t dri_tier_mux_step(
    dri_tier_mux_t *m,
    uint8_t cloud_ok,
    uint8_t qwen4_ok,
    uint8_t rail_ok,
    dri_tier_mux_out_t *out
) {
    if (m == NULL || out == NULL) {
        return DRI_ERR_INVALID;
    }
    memset(out, 0, sizeof(*out));

    uint8_t cloud_healthy = (m->cloud_enabled && cloud_ok) ? 1u : 0u;
    uint8_t qwen4_healthy = (m->qwen4_enabled && qwen4_ok) ? 1u : 0u;
    uint8_t backup_tier = qwen4_healthy ? (uint8_t)DRI_TIER_QWEN4 : (uint8_t)DRI_TIER_ELIZA;

    if (m->cloud_enabled && !cloud_healthy) {
        m->missing_ticks++;
    } else {
        m->missing_ticks = 0u;
    }

    uint8_t desired_tier = m->active_tier;
    if (cloud_healthy) {
        desired_tier = (uint8_t)DRI_TIER_CLOUD;
    } else if (m->active_tier == (uint8_t)DRI_TIER_CLOUD && m->missing_ticks >= 3u) {
        desired_tier = backup_tier;
    } else if (!m->cloud_enabled) {
        desired_tier = backup_tier;
    } else if (m->active_tier != (uint8_t)DRI_TIER_CLOUD) {
        desired_tier = backup_tier;
    }

    uint8_t switched = 0u;
    if (m->holdoff_remaining == 0u && desired_tier != m->active_tier) {
        /* Initiate cross-coupled break-before-make 2-phase holdoff */
        m->pending_tier = desired_tier;
        m->active_enable_mask = 0u; /* break old enable before asserting new enable */
        m->holdoff_remaining = (uint8_t)(m->stabilize_ticks + m->drain_ticks);
        m->clk_switch_busy = 1u;
        if (m->active_tier == (uint8_t)DRI_TIER_CLOUD && desired_tier != (uint8_t)DRI_TIER_CLOUD) {
            m->failover_count++;
        }
        switched = 1u;
    }

    uint8_t in_stabilize = 0u;
    uint8_t in_drain = 0u;
    if (m->holdoff_remaining > 0u) {
        if (m->holdoff_remaining > m->drain_ticks) {
            /* Phase 1 (1/8): stabilize with 0 active enables (zero overlap possible) */
            m->active_enable_mask = 0u;
            in_stabilize = 1u;
        } else {
            /* Phase 2 (7/8): enable ONLY pending tier while holding clk_switch_busy=1 */
            m->active_tier = m->pending_tier;
            m->active_enable_mask = (uint8_t)(1u << m->active_tier);
            in_drain = 1u;
        }
        m->clk_switch_busy = 1u;
        m->holdoff_remaining--;
        if (m->holdoff_remaining == 0u) {
            m->active_tier = m->pending_tier;
            m->active_enable_mask = (uint8_t)(1u << m->active_tier);
        }
    } else {
        m->active_enable_mask = (uint8_t)(1u << m->active_tier);
        m->clk_switch_busy = 0u;
    }

    /* Hardware mutual-exclusion invariant: popcount(active_enable_mask) <= 1 ALWAYS */
    if (dri_popcnt64((uint64_t)m->active_enable_mask) > 1u) {
        m->overlap_glitches++;
        m->active_tier = (uint8_t)DRI_TIER_ELIZA;
        m->active_enable_mask = (uint8_t)(1u << DRI_TIER_ELIZA);
    }

    uint8_t clock_fault = (m->cloud_enabled && m->missing_ticks > 4u) ? 1u : 0u;
    m->tim_ok = (rail_ok && !clock_fault) ? 1u : 0u;

    out->active_tier = m->active_tier;
    out->active_enable_mask = m->active_enable_mask;
    out->switched = switched;
    out->clk_switch_busy = m->clk_switch_busy;
    out->in_stabilize_phase = in_stabilize;
    out->in_drain_phase = in_drain;
    out->clock_fault = clock_fault;
    out->tim_ok = m->tim_ok;
    out->missing_ticks = m->missing_ticks;
    out->failover_count = m->failover_count;
    out->overlap_glitches = m->overlap_glitches;
    return DRI_OK;
}

/* =========================================================================
 * Pillar 4 [T2]: HCC 4-Class Scheduler, Two-Key Kill, Watchdog, BUSY Tree
 * ========================================================================= */

void dri_prio_sched_init(dri_prio_sched_t *s, uint8_t weight_right, uint8_t weight_left) {
    if (s == NULL) {
        return;
    }
    memset(s, 0, sizeof(*s));
    s->weight_right = (weight_right > 0u) ? weight_right : 1u;
    s->weight_left = (weight_left > 0u) ? weight_left : 1u;
    s->rr_budget_right = s->weight_right;
    s->rr_budget_left = s->weight_left;
    s->rr_prefer_right = 1u;
}

int32_t dri_prio_sched_enqueue(dri_prio_sched_t *s, dri_prio_class_t cls, uint32_t token_id) {
    if (s == NULL || (uint32_t)cls >= DRI_PRIO_CLASSES) {
        return DRI_ERR_INVALID;
    }
    uint32_t c = (uint32_t)cls;
    if (s->count[c] >= DRI_PRIO_Q_CAP) {
        return DRI_ERR_FULL;
    }
    s->items[c][s->tail[c]] = token_id;
    s->tail[c] = (uint8_t)((s->tail[c] + 1u) % DRI_PRIO_Q_CAP);
    s->count[c]++;
    return DRI_OK;
}

static uint32_t prio_pop_class(dri_prio_sched_t *s, uint32_t c) {
    uint32_t tok = s->items[c][s->head[c]];
    s->head[c] = (uint8_t)((s->head[c] + 1u) % DRI_PRIO_Q_CAP);
    s->count[c]--;
    return tok;
}

int32_t dri_prio_sched_dequeue(dri_prio_sched_t *s, uint32_t *token_out, uint8_t *cls_out) {
    if (s == NULL || token_out == NULL || cls_out == NULL) {
        return DRI_ERR_INVALID;
    }
    if (s->count[DRI_CLASS_HIGH] > 0u) {
        if (s->count[DRI_CLASS_LOW] > 0u || s->count[DRI_CLASS_RIGHT] > 0u || s->count[DRI_CLASS_LEFT] > 0u) {
            s->high_preemptions++;
        }
        *token_out = prio_pop_class(s, DRI_CLASS_HIGH);
        *cls_out = (uint8_t)DRI_CLASS_HIGH;
        return 1;
    }
    if (s->count[DRI_CLASS_RIGHT] > 0u || s->count[DRI_CLASS_LEFT] > 0u) {
        if (s->rr_budget_right == 0u && s->rr_budget_left == 0u) {
            s->rr_budget_right = s->weight_right;
            s->rr_budget_left = s->weight_left;
        }
        uint32_t chosen = DRI_CLASS_RIGHT;
        if (s->count[DRI_CLASS_RIGHT] > 0u && s->count[DRI_CLASS_LEFT] > 0u) {
            if (s->rr_prefer_right && s->rr_budget_right > 0u) {
                chosen = DRI_CLASS_RIGHT;
                s->rr_budget_right--;
                if (s->rr_budget_right == 0u) {
                    s->rr_prefer_right = 0u;
                }
            } else if (s->rr_budget_left > 0u) {
                chosen = DRI_CLASS_LEFT;
                s->rr_budget_left--;
                if (s->rr_budget_left == 0u) {
                    s->rr_prefer_right = 1u;
                }
            } else {
                chosen = DRI_CLASS_RIGHT;
                s->rr_budget_right = (s->weight_right > 0u) ? (uint8_t)(s->weight_right - 1u) : 0u;
            }
        } else if (s->count[DRI_CLASS_RIGHT] > 0u) {
            chosen = DRI_CLASS_RIGHT;
            if (s->rr_budget_right > 0u) {
                s->rr_budget_right--;
            }
        } else {
            chosen = DRI_CLASS_LEFT;
            if (s->rr_budget_left > 0u) {
                s->rr_budget_left--;
            }
        }
        *token_out = prio_pop_class(s, chosen);
        *cls_out = (uint8_t)chosen;
        return 1;
    }
    if (s->count[DRI_CLASS_LOW] > 0u) {
        *token_out = prio_pop_class(s, DRI_CLASS_LOW);
        *cls_out = (uint8_t)DRI_CLASS_LOW;
        return 1;
    }
    return 0;
}

uint8_t dri_prio_sched_xoff_mask(const dri_prio_sched_t *s) {
    if (s == NULL) {
        return 0u;
    }
    uint8_t mask = 0u;
    for (uint32_t c = 0; c < DRI_PRIO_CLASSES; ++c) {
        if (s->count[c] >= (DRI_PRIO_Q_CAP - 1u)) {
            mask |= (uint8_t)(1u << c);
        }
    }
    return mask;
}

void dri_two_key_init(dri_two_key_t *tk) {
    if (tk == NULL) {
        return;
    }
    memset(tk, 0, sizeof(*tk));
}

void dri_two_key_arm_a(dri_two_key_t *tk, uint32_t key_a, uint32_t nonce) {
    if (tk == NULL) {
        return;
    }
    tk->reg_key_a = key_a;
    tk->armed_nonce_a = nonce;
}

void dri_two_key_arm_b(dri_two_key_t *tk, uint32_t key_b, uint32_t nonce) {
    if (tk == NULL) {
        return;
    }
    tk->reg_key_b = key_b;
    tk->armed_nonce_b = nonce;
}

int32_t dri_two_key_fire(dri_two_key_t *tk, uint32_t nonce) {
    if (tk == NULL) {
        return DRI_ERR_INVALID;
    }
    int32_t ok = (
        tk->reg_key_a == DRI_TWO_KEY_A &&
        tk->reg_key_b == DRI_TWO_KEY_B &&
        tk->armed_nonce_a == nonce &&
        tk->armed_nonce_b == nonce &&
        nonce != 0u
    ) ? 1 : 0;
    /* Always auto-disarm both independent registers after any fire attempt */
    tk->reg_key_a = 0u;
    tk->reg_key_b = 0u;
    tk->armed_nonce_a = 0u;
    tk->armed_nonce_b = 0u;
    if (!ok) {
        tk->fires_denied++;
        return DRI_ERR_AUTH_LOCKED;
    }
    tk->fires_approved++;
    return DRI_OK;
}

void dri_echo_watchdog_init(dri_echo_watchdog_t *w) {
    if (w == NULL) {
        return;
    }
    memset(w, 0, sizeof(*w));
}

void dri_echo_watchdog_arm(dri_echo_watchdog_t *w, uint16_t cmd_id, uint64_t now_tick, uint64_t timeout_ticks) {
    if (w == NULL) {
        return;
    }
    w->armed = 1u;
    w->cmd_id = (uint16_t)(cmd_id & 0x0FFFu);
    w->deadline_tick = now_tick + timeout_ticks;
}

int32_t dri_echo_watchdog_ack(dri_echo_watchdog_t *w, uint16_t cmd_id) {
    if (w == NULL || !w->armed) {
        return 0;
    }
    if ((uint16_t)(cmd_id & 0x0FFFu) == w->cmd_id) {
        w->armed = 0u;
        return 1;
    }
    return 0;
}

uint16_t dri_echo_watchdog_poll(dri_echo_watchdog_t *w, uint64_t now_tick) {
    if (w == NULL || !w->armed) {
        return 0u;
    }
    if (now_tick > w->deadline_tick) {
        uint16_t err = (uint16_t)(0xB000u | (w->cmd_id & 0x0FFFu));
        w->armed = 0u;
        w->timeouts_emitted++;
        w->last_error_code = err;
        return err;
    }
    return 0u;
}

void dri_busy_tree_init(dri_busy_tree_t *b, uint16_t busy_en3_mask, uint8_t strict_mask_mode) {
    if (b == NULL) {
        return;
    }
    memset(b, 0, sizeof(*b));
    b->busy_en3_mask = busy_en3_mask;
    b->strict_mask_mode = strict_mask_mode ? 1u : 0u;
}

int32_t dri_busy_tree_eval(
    dri_busy_tree_t *b,
    uint16_t slot_busy_bits,
    uint16_t aux_sources_10b,
    uint32_t ticks,
    dri_busy_tree_out_t *out
) {
    if (b == NULL || out == NULL) {
        return DRI_ERR_INVALID;
    }
    memset(out, 0, sizeof(*out));
    const uint64_t mask48 = (((uint64_t)1u) << 48) - 1u;

    uint16_t masked = (uint16_t)(slot_busy_bits & b->busy_en3_mask);
    if (b->sarb_disable) {
        masked = 0u; /* DebugCtl:9 SARBdisable masks standalone ROD busy inputs */
    }
    b->live_reg = masked;
    b->latch_reg |= masked;
    b->monitor_reg |= slot_busy_bits;

    uint16_t active_10b = (uint16_t)(aux_sources_10b & 0x03FFu);
    if (masked != 0u) {
        active_10b |= DRI_BUSY_SRC_RB;
    }

    /* Audit legacy TIM3C EnRodBusy / EnExtBusy / EnIntBusy OR-override hazard */
    uint8_t legacy_override_hit = 0u;
    if (b->legacy_en_rod_busy && slot_busy_bits != 0u && masked == 0u && !b->sarb_disable) {
        legacy_override_hit = 1u;
    }
    if (b->legacy_en_ext_busy && (aux_sources_10b & (DRI_BUSY_SRC_XB | DRI_BUSY_SRC_XRB)) != 0u && b->busy_en3_mask == 0u) {
        legacy_override_hit = 1u;
    }
    if (b->legacy_en_int_busy && (aux_sources_10b & (DRI_BUSY_SRC_VBUSY | DRI_BUSY_SRC_TEST)) != 0u && b->busy_en3_mask == 0u) {
        legacy_override_hit = 1u;
    }
    if (legacy_override_hit) {
        b->legacy_override_warnings++;
    }

    uint8_t rod_busy_out = (active_10b != 0u) ? 1u : 0u;
    if (!b->strict_mask_mode && legacy_override_hit) {
        rod_busy_out = 1u;
        active_10b |= DRI_BUSY_SRC_RB;
    }

    uint32_t dt = (ticks > 0u) ? ticks : 1u;
    if (rod_busy_out) {
        b->overall_deadtime_48b = (b->overall_deadtime_48b + (uint64_t)dt) & mask48;
    }
    if ((active_10b & DRI_BUSY_SRC_FFTV) != 0u) {
        b->fftv_deadtime_48b = (b->fftv_deadtime_48b + (uint64_t)dt) & mask48;
        b->veto_id_count++;
    }

    out->rod_busy_out = rod_busy_out;
    out->legacy_or_override_warning = legacy_override_hit;
    out->masked_slots = masked;
    out->active_sources_10b = active_10b;
    out->overall_deadtime_48b = b->overall_deadtime_48b;
    out->fftv_deadtime_48b = b->fftv_deadtime_48b;
    return DRI_OK;
}

int32_t dri_fast_cmd_clash_check(
    uint8_t cmd_mask,
    uint8_t delayed_trig_pending,
    uint8_t *winner_cmd_out,
    uint8_t *clash_detected_out
) {
    if (winner_cmd_out == NULL || clash_detected_out == NULL) {
        return DRI_ERR_INVALID;
    }
    uint8_t eff_mask = (uint8_t)(cmd_mask & 0x3Fu);
    if (delayed_trig_pending) {
        eff_mask |= DRI_FCMD_TRIG;
    }
    uint8_t clash = (dri_popcnt64((uint64_t)eff_mask) > 1u) ? 1u : 0u;
    *clash_detected_out = clash;

    /* TIM_plds Precedence Matrix: BCR > FER > TRIG > CAL > ECR > SPARE */
    if (eff_mask & DRI_FCMD_BCR) {
        *winner_cmd_out = DRI_FCMD_BCR;
    } else if (eff_mask & DRI_FCMD_FER) {
        *winner_cmd_out = DRI_FCMD_FER;
    } else if (eff_mask & DRI_FCMD_TRIG) {
        *winner_cmd_out = DRI_FCMD_TRIG;
    } else if (eff_mask & DRI_FCMD_CAL) {
        *winner_cmd_out = DRI_FCMD_CAL;
    } else if (eff_mask & DRI_FCMD_ECR) {
        *winner_cmd_out = DRI_FCMD_ECR;
    } else if (eff_mask & DRI_FCMD_SPARE) {
        *winner_cmd_out = DRI_FCMD_SPARE;
    } else {
        *winner_cmd_out = 0u;
    }
    return clash ? DRI_ERR_CMD_CLASH : DRI_OK;
}

uint32_t dri_api_crc32c_hw(const void *buf, size_t len, uint32_t init) {
    return dri_crc32c_hw(buf, len, init);
}

uint32_t dri_api_tmr_vote_u32(uint32_t a, uint32_t b, uint32_t c, uint32_t *seu_out) {
    return dri_tmr_vote_u32(a, b, c, seu_out);
}

/* =========================================================================
 * Pillar 7: Clean-Room Draughts 32-Square Bitboard Silicon Resource Allocator
 * ========================================================================= */

void dri_draughts_init(dri_draughts_alloc_t *a, uint32_t host_reserve_mask) {
    if (a == NULL) {
        return;
    }
    memset(a, 0, sizeof(*a));
    a->host_reserve_mask = host_reserve_mask;
}

int32_t dri_draughts_parity_delta(const dri_draughts_alloc_t *a) {
    if (a == NULL) {
        return 0;
    }
    uint32_t active = a->men_mask | a->kings_mask;
    uint32_t even_cnt = dri_popcnt64((uint64_t)(active & DRI_DRAUGHTS_EVEN_RANKS));
    uint32_t odd_cnt = dri_popcnt64((uint64_t)(active & DRI_DRAUGHTS_ODD_RANKS));
    return (int32_t)even_cnt - (int32_t)odd_cnt;
}

uint32_t dri_draughts_diagonal_neighbors(uint32_t sq, uint8_t is_king) {
    if (sq < 1u || sq > DRI_DRAUGHTS_SQUARES) {
        return 0u;
    }
    int32_t idx = (int32_t)(sq - 1u);
    int32_t r = idx / 4;
    int32_t c = idx % 4;
    int32_t col = ((r & 1) == 0) ? (2 * c + 1) : (2 * c);
    uint32_t mask = 0u;

    int32_t dr_list[2] = { 1, -1 };
    int32_t n_dirs = is_king ? 2 : 1;
    for (int32_t di = 0; di < n_dirs; ++di) {
        int32_t nr = r + dr_list[di];
        if (nr < 0 || nr >= 8) {
            continue;
        }
        int32_t dc_list[2] = { -1, 1 };
        for (int32_t cj = 0; cj < 2; ++cj) {
            int32_t ncel = col + dc_list[cj];
            if (ncel < 0 || ncel >= 8) {
                continue;
            }
            uint32_t nidx = (uint32_t)(nr * 4 + (ncel / 2));
            if (nidx < DRI_DRAUGHTS_SQUARES) {
                mask |= (1u << nidx);
            }
        }
    }
    return mask;
}

int32_t dri_draughts_alloc_slab(dri_draughts_alloc_t *a, uint32_t owner_id, uint8_t want_king, uint8_t quarantine) {
    if (a == NULL || owner_id == 0u) {
        return DRI_ERR_INVALID;
    }
    uint32_t occupied = a->men_mask | a->kings_mask | a->host_reserve_mask;
    uint32_t free_mask = ~occupied;
    if (free_mask == 0u) {
        return DRI_ERR_FULL;
    }

    int32_t delta = dri_draughts_parity_delta(a);
    uint32_t pref_parity = 0xFFFFFFFFu;
    if (delta > 0) {
        pref_parity = DRI_DRAUGHTS_ODD_RANKS;
    } else if (delta < 0) {
        pref_parity = DRI_DRAUGHTS_EVEN_RANKS;
    }

    uint32_t zone = ~(DRI_DRAUGHTS_DOUBLE_CORNERS | DRI_DRAUGHTS_SINGLE_CORNERS);
    if (quarantine) {
        zone = DRI_DRAUGHTS_SINGLE_CORNERS;
    } else if (want_king) {
        zone = DRI_DRAUGHTS_DOUBLE_CORNERS;
    }

    uint32_t cand = free_mask & pref_parity & zone;
    if (cand == 0u) {
        cand = free_mask & pref_parity;
    }
    if (cand == 0u) {
        cand = free_mask & zone;
    }
    if (cand == 0u) {
        cand = free_mask;
    }

    uint32_t idx = dri_tzcnt64((uint64_t)cand);
    if (idx >= DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_FULL;
    }

    uint32_t bit = (1u << idx);
    if (want_king && !quarantine) {
        a->kings_mask |= bit;
        a->men_mask &= ~bit;
    } else {
        a->men_mask |= bit;
        a->kings_mask &= ~bit;
    }
    a->expired_mask &= ~bit;
    a->owner_id[idx] = owner_id;
    a->age_ticks[idx] = 0u;

    int32_t new_delta = dri_draughts_parity_delta(a);
    if (new_delta >= -1 && new_delta <= 1) {
        a->parity_balanced_allocs++;
    }
    return (int32_t)(idx + 1u);
}

int32_t dri_draughts_free_slab(dri_draughts_alloc_t *a, uint32_t sq) {
    if (a == NULL || sq < 1u || sq > DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_INVALID;
    }
    uint32_t idx = sq - 1u;
    uint32_t bit = (1u << idx);
    if ((a->host_reserve_mask & bit) != 0u) {
        return DRI_ERR_PROTECTED_KEEP;
    }
    if (((a->men_mask | a->kings_mask) & bit) == 0u) {
        return DRI_ERR_INVALID;
    }
    a->men_mask &= ~bit;
    a->kings_mask &= ~bit;
    a->expired_mask &= ~bit;
    a->owner_id[idx] = 0u;
    a->age_ticks[idx] = 0u;
    return DRI_OK;
}

int32_t dri_draughts_promote_king(dri_draughts_alloc_t *a, uint32_t sq) {
    if (a == NULL || sq < 1u || sq > DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_INVALID;
    }
    uint32_t idx = sq - 1u;
    uint32_t bit = (1u << idx);
    if ((a->host_reserve_mask & bit) != 0u) {
        return DRI_ERR_PROTECTED_KEEP;
    }
    if ((a->men_mask & bit) == 0u) {
        if ((a->kings_mask & bit) != 0u) {
            return DRI_OK; /* already crowned */
        }
        return DRI_ERR_INVALID;
    }
    a->men_mask &= ~bit;
    a->kings_mask |= bit;
    a->expired_mask &= ~bit;
    a->age_ticks[idx] = 0u;
    a->promotions++;
    /* Law 19: crowning a King is irreversible progress -> resets 40-move clock */
    a->moves_without_progress = 0u;
    a->draw_lock_active = 0u;
    return DRI_OK;
}

int32_t dri_draughts_touch(dri_draughts_alloc_t *a, uint32_t sq, uint8_t made_progress) {
    if (a == NULL || sq < 1u || sq > DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_INVALID;
    }
    uint32_t idx = sq - 1u;
    uint32_t bit = (1u << idx);
    if (((a->men_mask | a->kings_mask) & bit) == 0u) {
        return DRI_ERR_INVALID;
    }
    a->age_ticks[idx] = 0u;
    a->expired_mask &= ~bit;
    if (made_progress) {
        a->moves_without_progress = 0u;
        a->draw_lock_active = 0u;
    }
    return DRI_OK;
}

int32_t dri_draughts_mark_expired(dri_draughts_alloc_t *a, uint32_t sq) {
    if (a == NULL || sq < 1u || sq > DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_INVALID;
    }
    uint32_t idx = sq - 1u;
    uint32_t bit = (1u << idx);
    if ((a->men_mask & bit) == 0u) {
        return DRI_ERR_PROTECTED_KEEP; /* Kings & host-reserve slabs cannot be marked for Huff */
    }
    a->expired_mask |= bit;
    return DRI_OK;
}

void dri_draughts_step_age(dri_draughts_alloc_t *a, uint16_t expired_threshold) {
    if (a == NULL) {
        return;
    }
    uint64_t active = (uint64_t)(a->men_mask | a->kings_mask);
    while (active != 0u) {
        uint32_t idx = dri_tzcnt64(active);
        active = dri_blsr64(active);
        if (idx < DRI_DRAUGHTS_SQUARES) {
            if (a->age_ticks[idx] < UINT16_MAX) {
                a->age_ticks[idx]++;
            }
            if (expired_threshold > 0u && a->age_ticks[idx] >= expired_threshold) {
                if ((a->men_mask & (1u << idx)) != 0u) {
                    a->expired_mask |= (1u << idx);
                }
            }
        }
    }
}

int32_t dri_draughts_huff_reclaim(dri_draughts_alloc_t *a) {
    if (a == NULL) {
        return DRI_ERR_INVALID;
    }
    /* Standard Laws 16-17 Huff: zero-turn-cost forced reclamation of expired non-King slabs */
    uint32_t reclaim = a->expired_mask & a->men_mask & ~a->kings_mask & ~a->host_reserve_mask;
    uint64_t rem = (uint64_t)reclaim;
    int32_t count = 0;
    while (rem != 0u) {
        uint32_t idx = dri_tzcnt64(rem);
        rem = dri_blsr64(rem);
        if (idx < DRI_DRAUGHTS_SQUARES) {
            uint32_t bit = (1u << idx);
            a->men_mask &= ~bit;
            a->expired_mask &= ~bit;
            a->owner_id[idx] = 0u;
            a->age_ticks[idx] = 0u;
            a->huff_reclaims++;
            count++;
        }
    }
    return count;
}

int32_t dri_draughts_exchange(
    dri_draughts_alloc_t *a,
    uint32_t new_owner_id,
    uint8_t want_king,
    uint32_t *evicted_sq_out
) {
    if (a == NULL || new_owner_id == 0u) {
        return DRI_ERR_INVALID;
    }
    if (a->draw_lock_active) {
        return DRI_ERR_DRAW_LOCK;
    }
    if (a->men_mask == 0u) {
        return DRI_ERR_FULL; /* Only Kings / host reserve remain; never evict pinned Kings */
    }

    int32_t delta = dri_draughts_parity_delta(a);
    uint32_t pool = a->men_mask;
    if (delta > 0 && (pool & DRI_DRAUGHTS_EVEN_RANKS) != 0u) {
        pool &= DRI_DRAUGHTS_EVEN_RANKS;
    } else if (delta < 0 && (pool & DRI_DRAUGHTS_ODD_RANKS) != 0u) {
        pool &= DRI_DRAUGHTS_ODD_RANKS;
    }

    /* Select oldest evictable man via BMI1 BLSR scan (tie-break lowest square index) */
    uint64_t scan = (uint64_t)pool;
    uint32_t victim_idx = DRI_DRAUGHTS_SQUARES;
    uint16_t best_age = 0u;
    int32_t have_victim = 0;
    while (scan != 0u) {
        uint32_t idx = dri_tzcnt64(scan);
        scan = dri_blsr64(scan);
        if (idx < DRI_DRAUGHTS_SQUARES) {
            if (!have_victim || a->age_ticks[idx] > best_age) {
                have_victim = 1;
                best_age = a->age_ticks[idx];
                victim_idx = idx;
            }
        }
    }
    if (!have_victim || victim_idx >= DRI_DRAUGHTS_SQUARES) {
        return DRI_ERR_FULL;
    }

    /* Atomic 1-for-1 Exchange: EVICT FIRST -> 0 temporary overshoot / 0 swap spikes */
    uint32_t vbit = (1u << victim_idx);
    a->men_mask &= ~vbit;
    a->expired_mask &= ~vbit;
    a->owner_id[victim_idx] = 0u;
    a->age_ticks[victim_idx] = 0u;
    if (evicted_sq_out != NULL) {
        *evicted_sq_out = victim_idx + 1u;
    }

    int32_t new_sq = dri_draughts_alloc_slab(a, new_owner_id, want_king, 0u);
    if (new_sq < 0) {
        return new_sq;
    }
    a->exchanges++;
    if (a->moves_without_progress < UINT8_MAX) {
        a->moves_without_progress++;
    }
    if (a->moves_without_progress >= DRI_DRAUGHTS_DRAW_LIMIT) {
        a->draw_lock_active = 1u;
    }
    return new_sq;
}

void dri_draughts_reset_draw_lock(dri_draughts_alloc_t *a) {
    if (a == NULL) {
        return;
    }
    a->moves_without_progress = 0u;
    a->draw_lock_active = 0u;
}
