#include "dri_cdos386.h"

#include <string.h>

/* Compile-time constitutional & geometry checks */
typedef char dri_cdos_chk_advisory[(DRI_ADVISORY_ONLY == 1) ? 1 : -1];
typedef char dri_cdos_chk_clinical[(DRI_CLINICAL_ACTION_AUTHORIZED == 0) ? 1 : -1];
typedef char dri_cdos_chk_iopb[(DRI_CDOS_IOPB_WORDS * 64u == DRI_CDOS_IOPB_PORTS) ? 1 : -1];

static int is_mwd_locked(uint16_t ref_count) {
    return (ref_count == DRI_CDOS_MWD_LOCK_VERBATIM || ref_count == DRI_CDOS_MWD_LOCK_FULL);
}

static uint32_t popcnt8(uint8_t x) {
    uint32_t c = 0u;
    while (x != 0u) {
        c += (x & 1u);
        x >>= 1u;
    }
    return c;
}

void dri_cdos386_init(dri_cdos386_ctx_t *ctx, uint16_t npages) {
    uint32_t i;
    if (!ctx) {
        return;
    }
    memset(ctx, 0, sizeof(*ctx));
    ctx->v386_flags = DRI_V386_FLAG_PM_V86;
    ctx->lim_enabled = 0xFFu;
    ctx->lim_maxsize = DRI_CDOS_LIM_DEFAULT_MAX;
    ctx->npages = (npages == 0u || npages > DRI_CDOS_MAX_PAGES) ? DRI_CDOS_MAX_PAGES : npages;
    ctx->default_priority = DRI_CDOS_DEFAULT_PRIO;
    ctx->spool_timeout_sec = DRI_CDOS_DEFAULT_TIMEOUT_S;
    ctx->next_job_id = 1u;

    for (i = 0u; i < DRI_MAX_PROCS; ++i) {
        ctx->procs[i].is_cmd = 1u;
        ctx->procs[i].multisec_cnt = 1u;
        ctx->procs[i].errmode = 0x00u;
        ctx->procs[i].chset_flags = DRI_CHSET_BANK;
        ctx->procs[i].pifed_screen_mode = 5u;
        ctx->procs[i].is_foreground = 1u;
    }
}

/* ---------------- Pillar 11A: MWD / MPAD / INT 67h EMM Interceptor ---------------- */

int32_t dri_cdos_mp_reserve_range(dri_cdos386_ctx_t *ctx, uint16_t start_page, uint16_t count) {
    uint32_t i;
    if (!ctx || count == 0u || (uint32_t)start_page + (uint32_t)count > (uint32_t)ctx->npages) {
        return DRI_ERR_INVALID;
    }
    for (i = start_page; i < (uint32_t)start_page + (uint32_t)count; ++i) {
        if (ctx->mp_table[i] != 0u && ctx->mp_table[i] != DRI_CDOS_PAGE_RESERVED) {
            return DRI_CDOS_ERR_MP_RESERVED;
        }
    }
    for (i = start_page; i < (uint32_t)start_page + (uint32_t)count; ++i) {
        ctx->mp_table[i] = DRI_CDOS_PAGE_RESERVED;
    }
    return DRI_OK;
}

int32_t dri_cdos_mwd_register(dri_cdos386_ctx_t *ctx, uint16_t start_para, uint16_t length_para,
                              uint16_t flags, uint16_t ref_count, uint32_t *out_mwd_id) {
    uint32_t i;
    if (!ctx || length_para == 0u) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_CDOS_MAX_MWD; ++i) {
        if (!ctx->mwds[i].active) {
            ctx->mwds[i].active = 1u;
            ctx->mwds[i].start_para = start_para;
            ctx->mwds[i].length_para = length_para;
            ctx->mwds[i].flags = flags;
            ctx->mwds[i].ref_count = ref_count;
            if (out_mwd_id) {
                *out_mwd_id = i;
            }
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_cdos_mwd_attach(dri_cdos386_ctx_t *ctx, uint32_t mwd_id) {
    if (!ctx || mwd_id >= DRI_CDOS_MAX_MWD || !ctx->mwds[mwd_id].active) {
        return DRI_ERR_INVALID;
    }
    if (is_mwd_locked(ctx->mwds[mwd_id].ref_count)) {
        return DRI_CDOS_ERR_MWD_LOCKED;
    }
    if (ctx->mwds[mwd_id].ref_count >= (uint16_t)(DRI_CDOS_MWD_LOCK_VERBATIM - 1u)) {
        return DRI_ERR_FULL;
    }
    ctx->mwds[mwd_id].ref_count++;
    return DRI_OK;
}

uint32_t dri_cdos_pid_page_count(const dri_cdos386_ctx_t *ctx, uint8_t pid) {
    uint32_t i;
    uint32_t total = 0u;
    uint16_t tag;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return 0u;
    }
    tag = (uint16_t)(pid + 1u);
    for (i = 0u; i < ctx->npages; ++i) {
        if (ctx->mp_table[i] == tag) {
            total++;
        }
    }
    return total;
}

static int32_t alloc_mpad_internal(dri_cdos386_ctx_t *ctx, uint8_t pid,
                                   uint16_t start_para, uint16_t length_para,
                                   uint16_t xios_handle, uint16_t page_count,
                                   uint8_t nobank, uint8_t is_interceptor,
                                   uint32_t *out_mpad_id) {
    uint32_t slot = DRI_CDOS_MAX_MPAD;
    uint32_t i;
    uint32_t run = 0u;
    uint32_t first = 0u;
    uint32_t current_pages;
    uint16_t tag;

    if (!ctx || pid >= DRI_MAX_PROCS || page_count == 0u) {
        return DRI_ERR_INVALID;
    }
    if (is_interceptor && ctx->lim_enabled == 0u) {
        return DRI_ERR_INVALID;
    }

    current_pages = dri_cdos_pid_page_count(ctx, pid);
    if (current_pages + (uint32_t)page_count > (uint32_t)ctx->lim_maxsize) {
        return DRI_CDOS_ERR_EMM_QUOTA;
    }

    for (i = 0u; i < DRI_CDOS_MAX_MPAD; ++i) {
        if (!ctx->mpads[i].active) {
            slot = i;
            break;
        }
    }
    if (slot == DRI_CDOS_MAX_MPAD) {
        return DRI_ERR_FULL;
    }

    /* Find contiguous run of unreserved free pages (0x0000); skip 0xFFFF sentinels */
    for (i = 0u; i < ctx->npages; ++i) {
        if (ctx->mp_table[i] == 0u) {
            if (run == 0u) {
                first = i;
            }
            run++;
            if (run == (uint32_t)page_count) {
                break;
            }
        } else {
            run = 0u;
        }
    }
    if (run < (uint32_t)page_count) {
        return DRI_CDOS_ERR_MP_RESERVED;
    }

    tag = (uint16_t)(pid + 1u);
    for (i = first; i < first + (uint32_t)page_count; ++i) {
        ctx->mp_table[i] = tag;
    }

    ctx->mpads[slot].active = 1u;
    ctx->mpads[slot].pid = pid;
    ctx->mpads[slot].nobank = nobank ? 1u : 0u;
    ctx->mpads[slot].saved_state = 0u;
    ctx->mpads[slot].start_para = is_interceptor ? 0u : start_para;
    ctx->mpads[slot].length_para = is_interceptor ? 0u : length_para;
    ctx->mpads[slot].xios_handle = xios_handle;
    ctx->mpads[slot].first_page = (uint16_t)first;
    ctx->mpads[slot].page_count = page_count;

    if (is_interceptor) {
        ctx->emm_intercept_allocs++;
    }
    if (out_mpad_id) {
        *out_mpad_id = slot;
    }
    return DRI_OK;
}

int32_t dri_cdos_io_mpalloc(dri_cdos386_ctx_t *ctx, uint8_t pid, uint16_t start_para,
                            uint16_t length_para, uint16_t page_count, uint8_t nobank,
                            uint32_t *out_mpad_id) {
    /* MEM MPADs MUST carry non-zero START and LENGTH (System Guide pp. 6-5..6-6) */
    if (start_para == 0u || length_para == 0u) {
        return DRI_ERR_INVALID;
    }
    return alloc_mpad_internal(ctx, pid, start_para, length_para,
                               (uint16_t)(0x1000u + pid), page_count, nobank, 0u, out_mpad_id);
}

int32_t dri_cdos_emm_intercept_alloc(dri_cdos386_ctx_t *ctx, uint8_t pid, uint16_t emm_handle,
                                     uint16_t page_count, uint32_t *out_mpad_id) {
    /* INT 67h Interceptor MPADs always set START=0 and LENGTH=0 */
    return alloc_mpad_internal(ctx, pid, 0u, 0u, emm_handle, page_count, 0u, 1u, out_mpad_id);
}

static void release_mpad_pages(dri_cdos386_ctx_t *ctx, dri_cdos_mpad_t *m) {
    uint32_t i;
    uint16_t tag = (uint16_t)(m->pid + 1u);
    for (i = m->first_page; i < (uint32_t)m->first_page + (uint32_t)m->page_count; ++i) {
        if (i < ctx->npages && ctx->mp_table[i] == tag) {
            ctx->mp_table[i] = 0u;
        }
    }
    memset(m, 0, sizeof(*m));
}

int32_t dri_cdos_io_mpfree(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t mpad_id) {
    dri_cdos_mpad_t *m;
    if (!ctx || mpad_id >= DRI_CDOS_MAX_MPAD) {
        return DRI_ERR_INVALID;
    }
    m = &ctx->mpads[mpad_id];
    if (!m->active || m->pid != pid) {
        return DRI_ERR_INVALID;
    }
    /* IO_MPFREE frees MEM-allocated MPADs (non-zero START & LENGTH) */
    if (m->start_para == 0u && m->length_para == 0u) {
        return DRI_ERR_INVALID;
    }
    release_mpad_pages(ctx, m);
    return DRI_OK;
}

int32_t dri_cdos_emm_intercept_close(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t mpad_id) {
    dri_cdos_mpad_t *m;
    if (!ctx || mpad_id >= DRI_CDOS_MAX_MPAD) {
        return DRI_ERR_INVALID;
    }
    m = &ctx->mpads[mpad_id];
    if (!m->active || m->pid != pid) {
        return DRI_ERR_INVALID;
    }
    /* System Guide pp. 6-5..6-6: Interceptor deletes MPAD ONLY if START==0 && LENGTH==0 */
    if (m->start_para != 0u || m->length_para != 0u) {
        return DRI_ERR_INVALID;
    }
    release_mpad_pages(ctx, m);
    return DRI_OK;
}

int32_t dri_cdos_io_mpsave(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t *out_saved_count) {
    uint32_t i;
    uint32_t saved = 0u;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_CDOS_MAX_MPAD; ++i) {
        if (ctx->mpads[i].active && ctx->mpads[i].pid == pid && !ctx->mpads[i].nobank) {
            ctx->mpads[i].saved_state = 1u;
            saved++;
        }
    }
    if (out_saved_count) {
        *out_saved_count = saved;
    }
    return DRI_OK;
}

int32_t dri_cdos_io_mprestore(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t *out_restored_count) {
    uint32_t i;
    uint32_t restored = 0u;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_CDOS_MAX_MPAD; ++i) {
        if (ctx->mpads[i].active && ctx->mpads[i].pid == pid && ctx->mpads[i].saved_state) {
            ctx->mpads[i].saved_state = 0u;
            restored++;
        }
    }
    if (out_restored_count) {
        *out_restored_count = restored;
    }
    return DRI_OK;
}

uint32_t dri_cdos_abort_reclaim_pid(dri_cdos386_ctx_t *ctx, uint8_t pid) {
    uint32_t i;
    uint32_t pages_freed = 0u;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return 0u;
    }
    for (i = 0u; i < DRI_CDOS_MAX_MPAD; ++i) {
        if (ctx->mpads[i].active && ctx->mpads[i].pid == pid) {
            pages_freed += ctx->mpads[i].page_count;
            release_mpad_pages(ctx, &ctx->mpads[i]);
        }
    }
    if (pages_freed > 0u) {
        ctx->emm_abort_reclaims++;
    }
    return pages_freed;
}

/* ---------------- Pillar 11B: 8192-Port TSS IOPB & READ_ONLY_MEM_ROOT ---------------- */

int32_t dri_cdos_iopb_set_trap(dri_cdos386_ctx_t *ctx, uint16_t port, uint8_t trap) {
    uint32_t word_idx;
    uint64_t bit;
    if (!ctx || port >= DRI_CDOS_IOPB_PORTS) {
        return DRI_ERR_INVALID;
    }
    word_idx = (uint32_t)port >> 6u;
    bit = 1ull << ((uint32_t)port & 63u);
    if (trap) {
        ctx->iopb[word_idx] |= bit;
    } else {
        ctx->iopb[word_idx] &= ~bit;
    }
    return DRI_OK;
}

int32_t dri_cdos_iopb_check_port(dri_cdos386_ctx_t *ctx, uint16_t port) {
    uint32_t word_idx;
    uint64_t bit;
    if (!ctx || port >= DRI_CDOS_IOPB_PORTS) {
        return DRI_ERR_INVALID;
    }
    word_idx = (uint32_t)port >> 6u;
    bit = 1ull << ((uint32_t)port & 63u);
    if ((ctx->iopb[word_idx] & bit) != 0ull) {
        ctx->iopb_traps++;
        return DRI_CDOS_ERR_IOPB_TRAP;
    }
    return DRI_OK;
}

uint32_t dri_cdos_iopb_scan_word(const dri_cdos386_ctx_t *ctx, uint32_t word_idx,
                                 uint16_t *out_ports, uint32_t max_out) {
    uint8_t bits[64];
    uint32_t n;
    uint32_t i;
    if (!ctx || word_idx >= DRI_CDOS_IOPB_WORDS || !out_ports || max_out == 0u) {
        return 0u;
    }
    n = dri_bmi2_scan_mask64(ctx->iopb[word_idx], bits, (max_out < 64u) ? max_out : 64u);
    for (i = 0u; i < n; ++i) {
        out_ports[i] = (uint16_t)((word_idx << 6u) + (uint32_t)bits[i]);
    }
    return n;
}

int32_t dri_cdos_ro_add_range(dri_cdos386_ctx_t *ctx, uint64_t base, uint64_t size,
                              uint32_t *out_range_id) {
    uint32_t i;
    if (!ctx || size == 0u || base > UINT64_MAX - size) {
        return DRI_ERR_INVALID;
    }
    for (i = 0u; i < DRI_CDOS_MAX_RO_RANGES; ++i) {
        if (!ctx->ro_ranges[i].active) {
            ctx->ro_ranges[i].active = 1u;
            ctx->ro_ranges[i].base = base;
            ctx->ro_ranges[i].size = size;
            if (out_range_id) {
                *out_range_id = i;
            }
            return DRI_OK;
        }
    }
    return DRI_ERR_FULL;
}

int32_t dri_cdos_ro_check_write(dri_cdos386_ctx_t *ctx, uint64_t addr, uint64_t len) {
    uint32_t i;
    uint64_t end;
    if (!ctx || len == 0u || addr > UINT64_MAX - len) {
        return DRI_ERR_INVALID;
    }
    end = addr + len;
    for (i = 0u; i < DRI_CDOS_MAX_RO_RANGES; ++i) {
        if (ctx->ro_ranges[i].active) {
            uint64_t rb = ctx->ro_ranges[i].base;
            uint64_t re = rb + ctx->ro_ranges[i].size;
            if (addr < re && end > rb) {
                ctx->ro_write_faults++;
                return DRI_CDOS_ERR_RO_WRITE_FAULT;
            }
        }
    }
    return DRI_OK;
}

/* ---------------- Pillar 11C: Sec. 7.6 PCMODE + CHSET/PIFED Policy Gate ---------------- */

int32_t dri_cdos_proc_configure(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t is_cmd,
                                uint16_t chset_flags, uint8_t pifed_screen_mode,
                                uint8_t pifed_ports, uint8_t on_simple_serial) {
    dri_cdos_proc_policy_t *p;
    if (!ctx || pid >= DRI_MAX_PROCS || pifed_screen_mode > 5u) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->procs[pid];
    p->is_cmd = is_cmd ? 1u : 0u;
    p->chset_flags = chset_flags;
    p->pifed_screen_mode = pifed_screen_mode;
    p->pifed_ports = pifed_ports;
    p->on_simple_serial = on_simple_serial ? 1u : 0u;
    return DRI_OK;
}

int32_t dri_cdos_proc_set_cpm_state(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t open_cpm_files,
                                    uint8_t multisec_cnt, uint8_t errmode, uint8_t is_foreground) {
    dri_cdos_proc_policy_t *p;
    if (!ctx || pid >= DRI_MAX_PROCS || multisec_cnt == 0u || multisec_cnt > 128u) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->procs[pid];
    p->open_cpm_files = open_cpm_files;
    p->multisec_cnt = multisec_cnt;
    p->errmode = errmode;
    p->is_foreground = is_foreground ? 1u : 0u;
    return DRI_OK;
}

int32_t dri_cdos_proc_detach_console(dri_cdos386_ctx_t *ctx, uint8_t pid) {
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return DRI_ERR_INVALID;
    }
    ctx->procs[pid].console_detached = 1u;
    return DRI_OK;
}

int32_t dri_cdos_pcmode_call_int21(dri_cdos386_ctx_t *ctx, uint8_t pid) {
    dri_cdos_proc_policy_t *p;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->procs[pid];
    /* Sec. 7.6 p. 7-101: Absolute Console-Detach Ban */
    if (p->console_detached) {
        ctx->pcmode_detach_faults++;
        return DRI_CDOS_ERR_PCMODE_DETACHED;
    }
    /* Sec. 7.6 p. 7-100: Open CP/M file requires F_MULTISEC(1) + F_ERRMODE(0xFF) bracket */
    if (p->open_cpm_files > 0u && (p->multisec_cnt != 1u || p->errmode != 0xFFu)) {
        ctx->pcmode_bracket_faults++;
        return DRI_CDOS_ERR_PCMODE_BRACKET;
    }
    p->pcmode_clobbered = 1u;
    return DRI_OK;
}

int32_t dri_cdos_pcmode_restore_cpm(dri_cdos386_ctx_t *ctx, uint8_t pid,
                                    uint8_t multisec_cnt, uint8_t errmode) {
    dri_cdos_proc_policy_t *p;
    if (!ctx || pid >= DRI_MAX_PROCS || multisec_cnt == 0u || multisec_cnt > 128u) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->procs[pid];
    p->multisec_cnt = multisec_cnt;
    p->errmode = errmode;
    p->pcmode_clobbered = 0u;
    return DRI_OK;
}

int32_t dri_cdos_validate_policy(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t wants_direct_io) {
    const dri_cdos_proc_policy_t *p;
    if (!ctx || pid >= DRI_MAX_PROCS) {
        return DRI_ERR_INVALID;
    }
    p = &ctx->procs[pid];

    /* RA Sec. 1.6 p. 3: Direct COM1/COM2 programs MUST run non-banked (BANK=OFF) */
    if ((p->pifed_ports & (DRI_PIFED_PORT_COM1 | DRI_PIFED_PORT_COM2)) != 0u &&
        (p->chset_flags & DRI_CHSET_BANK) != 0u) {
        ctx->chset_pifed_faults++;
        return DRI_CDOS_ERR_CHSET_PIFED;
    }
    /* RA Sec. 1.17 p. 8: Simple Serial Terminals permit ONLY Screen mode 0 (24-line) */
    if (p->on_simple_serial && p->pifed_screen_mode != 0u) {
        ctx->chset_pifed_faults++;
        return DRI_CDOS_ERR_CHSET_PIFED;
    }
    /* CHSET SUSPEND=ON or PIFED direct video in background blocks direct sink I/O */
    if (wants_direct_io && !p->is_foreground &&
        ((p->chset_flags & DRI_CHSET_SUSPEND) != 0u || (!p->is_cmd && p->pifed_screen_mode == 5u))) {
        ctx->chset_pifed_faults++;
        return DRI_CDOS_ERR_CHSET_PIFED;
    }
    return DRI_OK;
}

/* ---------------- Pillar 11D: Feb 1989 CSPOOL Exclusive-Owner Priority Spooler ---------------- */

void dri_cdos_spool_configure(dri_cdos386_ctx_t *ctx, uint8_t not_printer_mask,
                              uint32_t timeout_sec, uint8_t default_priority) {
    if (!ctx) {
        return;
    }
    ctx->not_printer_mask = not_printer_mask;
    ctx->spool_timeout_sec = (timeout_sec == 0u) ? DRI_CDOS_DEFAULT_TIMEOUT_S : timeout_sec;
    ctx->default_priority = (default_priority >= 1u && default_priority <= 10u)
                                ? default_priority
                                : DRI_CDOS_DEFAULT_PRIO;
}

static void dispatch_spool_queues(dri_cdos386_ctx_t *ctx) {
    uint32_t p;
    if (!ctx->spool_running) {
        return;
    }
    for (p = 0u; p < DRI_CDOS_MAX_PRINTERS; ++p) {
        uint8_t pbit = (uint8_t)(1u << p);
        uint32_t best_idx = DRI_CDOS_MAX_SPOOL_JOBS;
        uint32_t i;
        if ((ctx->not_printer_mask & pbit) != 0u) {
            continue;
        }
        if ((ctx->active_printer_mask & pbit) != 0u) {
            continue;
        }
        if (popcnt8(ctx->active_printer_mask) >= DRI_CDOS_MAX_ACTIVE_PRINTERS) {
            break;
        }
        for (i = 0u; i < DRI_CDOS_MAX_SPOOL_JOBS; ++i) {
            const dri_cdos_spool_job_t *j = &ctx->jobs[i];
            if (j->state != DRI_SPOOL_QUEUED || j->printer_id != p) {
                continue;
            }
            if (best_idx == DRI_CDOS_MAX_SPOOL_JOBS ||
                j->priority < ctx->jobs[best_idx].priority ||
                (j->priority == ctx->jobs[best_idx].priority && j->seq < ctx->jobs[best_idx].seq)) {
                best_idx = i;
            }
        }
        if (best_idx < DRI_CDOS_MAX_SPOOL_JOBS) {
            ctx->jobs[best_idx].state = DRI_SPOOL_ACTIVE;
            ctx->active_printer_mask |= pbit;
        }
    }
}

int32_t dri_cdos_spool_start(dri_cdos386_ctx_t *ctx) {
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    ctx->spool_running = 1u;
    dispatch_spool_queues(ctx);
    return DRI_OK;
}

int32_t dri_cdos_spool_quit(dri_cdos386_ctx_t *ctx) {
    uint32_t i;
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    /* PS p. 7: CSPOOL QUIT preserves pending queued jobs and closes open files */
    ctx->spool_running = 0u;
    for (i = 0u; i < DRI_CDOS_MAX_SPOOL_JOBS; ++i) {
        if (ctx->jobs[i].state == DRI_SPOOL_OPEN || ctx->jobs[i].state == DRI_SPOOL_ACTIVE) {
            ctx->jobs[i].state = DRI_SPOOL_QUEUED;
        }
    }
    ctx->active_printer_mask = 0u;
    return DRI_OK;
}

int32_t dri_cdos_spool_check_direct_attach(dri_cdos386_ctx_t *ctx, uint8_t printer_id) {
    if (!ctx || printer_id >= DRI_CDOS_MAX_PRINTERS) {
        return DRI_ERR_INVALID;
    }
    /* PS p. 5, 13: Spooler owns all legal printers not listed in NOT_PRINTER (^P banned) */
    if (ctx->spool_running && (ctx->not_printer_mask & (uint8_t)(1u << printer_id)) == 0u) {
        ctx->spool_own_faults++;
        return DRI_CDOS_ERR_SPOOL_OWNED;
    }
    return DRI_OK;
}

int32_t dri_cdos_spool_open_job(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t printer_id,
                                uint8_t priority, uint32_t initial_bytes, uint32_t *out_job_id) {
    uint32_t i;
    uint8_t eff_prio;
    if (!ctx || !ctx->spool_running || pid >= DRI_MAX_PROCS || printer_id >= DRI_CDOS_MAX_PRINTERS) {
        return DRI_ERR_INVALID;
    }
    if ((ctx->not_printer_mask & (uint8_t)(1u << printer_id)) != 0u) {
        return DRI_CDOS_ERR_SPOOL_OWNED;
    }
    eff_prio = (priority == 0u) ? ctx->default_priority : priority;
    if (eff_prio < 1u || eff_prio > 10u) {
        return DRI_CDOS_ERR_SPOOL_FULL;
    }
    for (i = 0u; i < DRI_CDOS_MAX_SPOOL_JOBS; ++i) {
        if (ctx->jobs[i].state == DRI_SPOOL_FREE || ctx->jobs[i].state == DRI_SPOOL_DONE ||
            ctx->jobs[i].state == DRI_SPOOL_STOPPED) {
            ctx->jobs[i].state = DRI_SPOOL_OPEN;
            ctx->jobs[i].pid = pid;
            ctx->jobs[i].printer_id = printer_id;
            ctx->jobs[i].priority = eff_prio;
            ctx->jobs[i].job_id = ctx->next_job_id++;
            ctx->jobs[i].idle_sec = 0u;
            ctx->jobs[i].bytes_spooled = initial_bytes;
            ctx->jobs[i].seq = ctx->spool_seq++;
            if (out_job_id) {
                *out_job_id = ctx->jobs[i].job_id;
            }
            return DRI_OK;
        }
    }
    return DRI_CDOS_ERR_SPOOL_FULL;
}

static int32_t find_job_slot(const dri_cdos386_ctx_t *ctx, uint32_t job_id) {
    uint32_t i;
    for (i = 0u; i < DRI_CDOS_MAX_SPOOL_JOBS; ++i) {
        if (ctx->jobs[i].state != DRI_SPOOL_FREE && ctx->jobs[i].job_id == job_id) {
            return (int32_t)i;
        }
    }
    return -1;
}

int32_t dri_cdos_spool_close_job(dri_cdos386_ctx_t *ctx, uint32_t job_id) {
    int32_t idx;
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    idx = find_job_slot(ctx, job_id);
    if (idx < 0 || ctx->jobs[idx].state != DRI_SPOOL_OPEN) {
        return DRI_ERR_INVALID;
    }
    ctx->jobs[idx].state = DRI_SPOOL_QUEUED;
    ctx->jobs[idx].idle_sec = 0u;
    dispatch_spool_queues(ctx);
    return DRI_OK;
}

int32_t dri_cdos_spool_set_priority(dri_cdos386_ctx_t *ctx, uint32_t job_id, uint8_t priority) {
    int32_t idx;
    if (!ctx || priority < 1u || priority > 10u) {
        return DRI_CDOS_ERR_SPOOL_FULL;
    }
    idx = find_job_slot(ctx, job_id);
    if (idx < 0 || (ctx->jobs[idx].state != DRI_SPOOL_QUEUED && ctx->jobs[idx].state != DRI_SPOOL_OPEN)) {
        return DRI_ERR_INVALID;
    }
    ctx->jobs[idx].priority = priority;
    return DRI_OK;
}

int32_t dri_cdos_spool_stop_job(dri_cdos386_ctx_t *ctx, uint32_t job_id) {
    int32_t idx;
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    idx = find_job_slot(ctx, job_id);
    if (idx < 0 || ctx->jobs[idx].state == DRI_SPOOL_DONE || ctx->jobs[idx].state == DRI_SPOOL_STOPPED) {
        return DRI_ERR_INVALID;
    }
    if (ctx->jobs[idx].state == DRI_SPOOL_ACTIVE) {
        ctx->active_printer_mask &= (uint8_t)~(1u << ctx->jobs[idx].printer_id);
    }
    ctx->jobs[idx].state = DRI_SPOOL_STOPPED;
    dispatch_spool_queues(ctx);
    return DRI_OK;
}

uint32_t dri_cdos_spool_tick(dri_cdos386_ctx_t *ctx, uint32_t elapsed_sec) {
    uint32_t i;
    uint32_t timed_out = 0u;
    if (!ctx || !ctx->spool_running || elapsed_sec == 0u) {
        return 0u;
    }
    for (i = 0u; i < DRI_CDOS_MAX_SPOOL_JOBS; ++i) {
        if (ctx->jobs[i].state == DRI_SPOOL_OPEN) {
            ctx->jobs[i].idle_sec += elapsed_sec;
            if (ctx->jobs[i].idle_sec >= ctx->spool_timeout_sec) {
                ctx->jobs[i].state = DRI_SPOOL_QUEUED;
                ctx->jobs[i].idle_sec = 0u;
                timed_out++;
            }
        }
    }
    if (timed_out > 0u) {
        dispatch_spool_queues(ctx);
    }
    return timed_out;
}

int32_t dri_cdos_spool_complete_active(dri_cdos386_ctx_t *ctx, uint32_t job_id) {
    int32_t idx;
    if (!ctx) {
        return DRI_ERR_INVALID;
    }
    idx = find_job_slot(ctx, job_id);
    if (idx < 0 || ctx->jobs[idx].state != DRI_SPOOL_ACTIVE) {
        return DRI_ERR_INVALID;
    }
    ctx->active_printer_mask &= (uint8_t)~(1u << ctx->jobs[idx].printer_id);
    ctx->jobs[idx].state = DRI_SPOOL_DONE;
    dispatch_spool_queues(ctx);
    return DRI_OK;
}
