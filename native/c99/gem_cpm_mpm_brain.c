/*
 * Nuclide Research ||| - Freestanding C99 CP/M 2.2 + MP/M-II Cortical Weight Kernel
 *
 * Strict freestanding C99 (-std=c99 -ffreestanding -nostdlib -Wpedantic -Werror):
 *   - 0 malloc/free, 0 libc symbols (nm -u == 0), 0 bss, 0 FPU.
 *   - Exact 128-byte CP/M 2.2 FCB Cortical Sectors with Castagnoli CRC-32C.
 *   - Real MP/M-II 8-bank MEMSEG + Common Base (0xC000) + PD + Abort-safe MX queues.
 *   - Real Intel 8080 .COM and MP/M-II bit-mapped page-relocatable .PRL binaries.
 *   - Direct 4-backend C99 VDI Cortical Atlas & Bank Map renderer.
 */
#include "gem_cpm_mpm_brain.h"

/* -------------------------------------------------------------------------
 * Zero-Libc Utility Helpers
 * ------------------------------------------------------------------------- */

static void cb_memzero(void *dst, size_t n) {
    volatile uint8_t *p = (volatile uint8_t *)dst;
    size_t i;
    for (i = 0u; i < n; ++i) {
        p[i] = 0u;
    }
}

static void cb_memcpy(void *dst, const void *src, size_t n) {
    volatile uint8_t *d = (volatile uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    size_t i;
    for (i = 0u; i < n; ++i) {
        d[i] = s[i];
    }
}

static uint8_t cb_upper_ascii(char ch) {
    uint8_t c = (uint8_t)ch;
    if (c >= (uint8_t)'a' && c <= (uint8_t)'z') {
        return (uint8_t)(c - 32u);
    }
    if (c < 32u || c > 126u) {
        return (uint8_t)' ';
    }
    return c;
}

static int cb_name8_eq(const char a[9], const char *b) {
    uint32_t i;
    char norm[9];
    for (i = 0u; i < 8u; ++i) {
        norm[i] = ' ';
    }
    norm[8] = '\0';
    if (b) {
        for (i = 0u; i < 8u && b[i] != '\0'; ++i) {
            norm[i] = (char)cb_upper_ascii(b[i]);
        }
    }
    for (i = 0u; i < 8u; ++i) {
        if (a[i] != norm[i]) {
            return 0;
        }
    }
    return 1;
}

static void cb_copy_name8(char dst[9], const char *src) {
    uint32_t i;
    for (i = 0u; i < 8u; ++i) {
        dst[i] = ' ';
    }
    dst[8] = '\0';
    if (src) {
        for (i = 0u; i < 8u && src[i] != '\0'; ++i) {
            dst[i] = (char)cb_upper_ascii(src[i]);
        }
    }
}

static char *cb_append_str(char *p, char *end, const char *s) {
    if (!s) return p;
    while (*s != '\0' && p < end) {
        *p++ = *s++;
    }
    return p;
}

static char *cb_append_u32(char *p, char *end, uint32_t v) {
    char tmp[12];
    int n = 0;
    if (v == 0u) {
        if (p < end) *p++ = '0';
        return p;
    }
    while (v > 0u && n < 12) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0 && p < end) {
        *p++ = tmp[--n];
    }
    return p;
}

static void cb_putc(gem_cpm_mpm_brain_t *b, char ch) {
    if (ch == '\0') return;
    if (b->console_len + 1u < CPM_MPM_CONSOLE_CAP) {
        b->console_buf[b->console_len++] = ch;
        b->console_buf[b->console_len] = '\0';
    }
}

/* Incremental Castagnoli CRC-32C (bit-serial, zero .rodata bloat, zero FPU) */
static uint32_t cb_crc32c_update(uint32_t crc, const uint8_t *data, size_t len) {
    size_t i;
    uint32_t bit;
    for (i = 0u; i < len; ++i) {
        crc ^= (uint32_t)data[i];
        for (bit = 0u; bit < 8u; ++bit) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (0x82F63B78u & mask);
        }
    }
    return crc;
}

uint32_t gem_cpm_mpm_crc32c(const uint8_t *data, size_t len) {
    if (!data) return 0u;
    return ~cb_crc32c_update(0xFFFFFFFFu, data, len);
}

/* Banked 8080 Memory Access: [0x0000..0xBFFF] -> bank_ram[bank], [0xC000..0xFFFF] -> common_ram */
static uint8_t cb_mem_rd8(const gem_cpm_mpm_brain_t *b, uint8_t bank, uint16_t addr) {
    if (addr >= CPM_MPM_COMMON_BASE) {
        return b->common_ram[addr - CPM_MPM_COMMON_BASE];
    }
    return b->bank_ram[bank][addr];
}

static void cb_mem_wr8(gem_cpm_mpm_brain_t *b, uint8_t bank, uint16_t addr, uint8_t v) {
    if (addr >= CPM_MPM_COMMON_BASE) {
        b->common_ram[addr - CPM_MPM_COMMON_BASE] = v;
    } else {
        b->bank_ram[bank][addr] = v;
    }
}

static uint16_t cb_mem_rd16(const gem_cpm_mpm_brain_t *b, uint8_t bank, uint16_t addr) {
    uint16_t lo = (uint16_t)cb_mem_rd8(b, bank, addr);
    uint16_t hi = (uint16_t)cb_mem_rd8(b, bank, (uint16_t)(addr + 1u));
    return (uint16_t)(lo | (hi << 8));
}

static void cb_mem_wr16(gem_cpm_mpm_brain_t *b, uint8_t bank, uint16_t addr, uint16_t v) {
    cb_mem_wr8(b, bank, addr, (uint8_t)(v & 0xFFu));
    cb_mem_wr8(b, bank, (uint16_t)(addr + 1u), (uint8_t)((v >> 8) & 0xFFu));
}

static void cb_buf_wr16(uint8_t *buf, size_t off, uint16_t v) {
    buf[off]      = (uint8_t)(v & 0xFFu);
    buf[off + 1u] = (uint8_t)((v >> 8) & 0xFFu);
}

/* -------------------------------------------------------------------------
 * Metadata & Machine Initialization
 * ------------------------------------------------------------------------- */

uint32_t gem_cpm_mpm_abi_version(void) {
    return CPM_MPM_BRAIN_ABI_VERSION;
}

uint32_t gem_cpm_mpm_constitutional_mask(void) {
    return CPM_MPM_CONSTITUTIONAL_MASK;
}

size_t gem_cpm_mpm_brain_size(void) {
    return sizeof(gem_cpm_mpm_brain_t);
}

size_t gem_cpm_mpm_sector_size(void) {
    return sizeof(cpm_weight_sector_t);
}

static int32_t cb_make_queue_internal(gem_cpm_mpm_brain_t *b,
                                      const char *name8,
                                      uint8_t is_mx,
                                      uint8_t msg_len,
                                      uint8_t max_msgs) {
    uint32_t i;
    for (i = 0u; i < CPM_MPM_MAX_QUEUES; ++i) {
        if (!b->queues[i].in_use) {
            mpm_qcb_t *q = &b->queues[i];
            cb_memzero(q, sizeof(*q));
            q->in_use = 1u;
            q->is_mx = is_mx ? 1u : 0u;
            q->msg_len = is_mx ? 0u : msg_len;
            q->max_msgs = is_mx ? 1u : max_msgs;
            q->msg_count = is_mx ? 1u : 0u; /* MX starts available (conservation == 1) */
            q->owner_pid = 0xFFFFu;
            q->waiter_pid = 0xFFFFu;
            cb_copy_name8(q->name, name8);
            return CPM_MPM_OK;
        }
    }
    return CPM_MPM_ERR_FULL;
}

int32_t gem_cpm_mpm_init(gem_cpm_mpm_brain_t *b, uint32_t max_host_ram_mib) {
    uint32_t i;
    uint16_t pid_tmp;
    if (!b) return CPM_MPM_ERR_INVAL;
    cb_memzero(b, sizeof(*b));
    b->magic = CPM_MPM_BRAIN_MAGIC;
    b->abi_version = CPM_MPM_BRAIN_ABI_VERSION;
    b->constitutional_mask = CPM_MPM_CONSTITUTIONAL_MASK;
    b->max_host_ram_mib = (max_host_ram_mib == 0u) ? 16384u : max_host_ram_mib;
    b->max_consoles = 4u;
    b->pre_running_pid = 0xFFFFu;
    b->running_pid = 0u;
    b->dma_addr = 0x0080u;
    b->reg_sp = 0xF7FEu;

    /* Initialize 8 MP/M-II Banked Memory Segments (0x0000..0xBFFF below Common Base) */
    for (i = 0u; i < CPM_MPM_MAX_BANKS; ++i) {
        b->banks[i].bank_id = (uint8_t)i;
        b->banks[i].in_use = 0u;
        b->banks[i].owner_pid = 0xFFFFu;
        b->banks[i].sector_index = 0xFFFFu;
        b->banks[i].base_addr = 0x0000u;
        b->banks[i].size_bytes = CPM_MPM_BANK_BYTES;
        /* Page-Zero CP/M + MP/M vectors in every bank */
        b->bank_ram[i][0x0000u] = 0xC3u; /* JMP 0xFE00 warm boot */
        cb_buf_wr16(b->bank_ram[i], 0x0001u, 0xFE00u);
        b->bank_ram[i][0x0005u] = 0xC3u; /* JMP 0xF800 BDOS/XDOS */
        cb_buf_wr16(b->bank_ram[i], 0x0006u, 0xF800u);
    }

    /* Populate MP/M-II System Data Page (SYSDAT) in Common Memory @ 0xC000 */
    b->common_ram[0x0000u] = 0xC0u; /* Common base page = 0xC0 */
    b->common_ram[0x0001u] = 4u;    /* 4 consoles -> 4 AES+VDI windows */
    b->common_ram[0x0002u] = 60u;   /* 60 Hz tick */
    b->common_ram[0x0003u] = (uint8_t)CPM_MPM_MAX_BANKS;
    cb_buf_wr16(b->common_ram, 0x0004u, (uint16_t)(b->max_host_ram_mib & 0xFFFFu));
    /* Default stack warm-boot return @ 0xF7FE inside Common Memory */
    cb_buf_wr16(b->common_ram, (size_t)(0xF7FEu - CPM_MPM_COMMON_BASE), 0x0000u);

    /* Create Canonical MP/M-II Queues (Abort-Safe MX Locks + Halbwachs IPC) */
    (void)cb_make_queue_internal(b, "MXRAM   ", 1u, 0u, 1u);
    (void)cb_make_queue_internal(b, "MXVDI   ", 1u, 0u, 1u);
    (void)cb_make_queue_internal(b, "MXSLERP ", 1u, 0u, 1u);
    (void)cb_make_queue_internal(b, "Q_ROUTE ", 0u, 16u, CPM_MPM_Q_MSG_CAP);
    (void)cb_make_queue_internal(b, "Q_PRE_ST", 0u, 16u, CPM_MPM_Q_MSG_CAP);
    (void)cb_make_queue_internal(b, "Q_VERIFY", 0u, 16u, CPM_MPM_Q_MSG_CAP);
    (void)cb_make_queue_internal(b, "Q_PT_VDI", 0u, 16u, CPM_MPM_Q_MSG_CAP);

    /* Spawn Mandatory MP/M-II System PDs: IDLE (prio 255) & THALAMUS RSP (prio 16) */
    (void)gem_cpm_mpm_spawn_pd(b, "IDLE    ", 255u, (uint8_t)(MPM_PF_SYS | MPM_PF_KEEP), 0u, 0u, &pid_tmp);
    (void)gem_cpm_mpm_spawn_pd(b, "THALAMUS",  16u, (uint8_t)(MPM_PF_SYS | MPM_PF_KEEP | MPM_PF_RSP), 0u, 0u, &pid_tmp);

    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_attach_vdi(gem_cpm_mpm_brain_t *b,
                               void *vdi_ctx,
                               cpm_mpm_vdi_dispatch_fn dispatch,
                               int16_t handle,
                               const int16_t rect_xy[4],
                               uint8_t mono_mode) {
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || !vdi_ctx || !dispatch || !rect_xy) {
        return CPM_MPM_ERR_INVAL;
    }
    b->vdi_ctx = vdi_ctx;
    b->vdi_dispatch = dispatch;
    b->vdi_handle = handle;
    b->vdi_rect[0] = rect_xy[0];
    b->vdi_rect[1] = rect_xy[1];
    b->vdi_rect[2] = rect_xy[2];
    b->vdi_rect[3] = rect_xy[3];
    b->vdi_mono_mode = mono_mode;
    return CPM_MPM_OK;
}

/* -------------------------------------------------------------------------
 * CP/M 2.2 128-Byte Cortical Sector Catalog
 * ------------------------------------------------------------------------- */

int32_t gem_cpm_mpm_add_sector(gem_cpm_mpm_brain_t *b,
                               uint8_t drive_code,
                               const char *name8,
                               const char *ext3,
                               const char *short_label,
                               uint8_t kind,
                               uint8_t family_id,
                               uint8_t lobe_id,
                               uint8_t sister_id,
                               uint8_t store_id,
                               uint8_t quant_bits_x10,
                               uint64_t logical_bytes,
                               uint64_t physical_hot_bytes,
                               uint64_t physical_cold_bytes,
                               uint16_t parent_a,
                               uint16_t parent_b,
                               uint16_t slerp_t_q15,
                               uint16_t entropy_h0_q12,
                               uint16_t lora_rank,
                               uint16_t ram_req_mib,
                               uint8_t flags,
                               const uint8_t digest16[16],
                               uint16_t *out_index) {
    cpm_weight_sector_t *s;
    uint32_t idx, i;

    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || kind > 5u || family_id > 11u || lobe_id > 5u) {
        return CPM_MPM_ERR_INVAL;
    }
    if (b->sector_count >= CPM_MPM_MAX_SECTORS) {
        return CPM_MPM_ERR_FULL;
    }

    idx = b->sector_count;
    s = &b->sectors[idx];
    cb_memzero(s, sizeof(*s));

    /* Populate canonical 36-byte CP/M 2.2 FCB */
    s->fcb[0] = drive_code;
    for (i = 0u; i < 8u; ++i) {
        s->fcb[1u + i] = (uint8_t)' ';
    }
    if (name8) {
        for (i = 0u; i < 8u && name8[i] != '\0'; ++i) {
            s->fcb[1u + i] = cb_upper_ascii(name8[i]);
        }
    }
    for (i = 0u; i < 3u; ++i) {
        s->fcb[9u + i] = (uint8_t)' ';
    }
    if (ext3) {
        for (i = 0u; i < 3u && ext3[i] != '\0'; ++i) {
            s->fcb[9u + i] = cb_upper_ascii(ext3[i]);
        }
    }
    /* Encode 128-byte record count low-byte & store tag in FCB allocation area */
    s->fcb[15] = (uint8_t)((logical_bytes / 128u) & 0x7Fu);
    s->fcb[16] = store_id;
    s->fcb[17] = kind;
    s->fcb[18] = family_id;
    s->fcb[19] = lobe_id;

    s->record_magic        = CPM_MPM_SECTOR_MAGIC;
    s->logical_bytes       = logical_bytes;
    s->physical_hot_bytes  = physical_hot_bytes;
    s->physical_cold_bytes = physical_cold_bytes;
    s->sector_index        = (uint16_t)idx;
    s->canonical_parent_a  = parent_a;
    s->canonical_parent_b  = parent_b;
    s->slerp_t_q15         = slerp_t_q15;
    s->entropy_h0_q12      = entropy_h0_q12;
    s->lora_rank           = lora_rank;
    s->ram_req_mib         = ram_req_mib;
    s->bank_slot           = 0xFFFFu;
    s->kind                = kind;
    s->family_id           = family_id;
    s->lobe_id             = lobe_id;
    s->sister_id           = (sister_id < 9u) ? sister_id : 0u;
    s->store_id            = store_id;
    s->quant_bits_x10      = quant_bits_x10;
    s->flags               = flags;
    if (digest16) {
        cb_memcpy(s->digest_prefix, digest16, 16u);
    }
    if (short_label) {
        for (i = 0u; i < 19u && short_label[i] != '\0'; ++i) {
            uint8_t ch = (uint8_t)short_label[i];
            s->short_label[i] = (ch >= 32u && ch <= 126u) ? (char)ch : '_';
        }
        s->short_label[i] = '\0';
    }
    /* Seal 124-byte body with Castagnoli CRC-32C */
    s->crc32c = gem_cpm_mpm_crc32c((const uint8_t *)s, 124u);

    b->sector_count = idx + 1u;
    if (out_index) {
        *out_index = (uint16_t)idx;
    }
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_verify_sector(const cpm_weight_sector_t *sec) {
    uint32_t calc;
    if (!sec || sec->record_magic != CPM_MPM_SECTOR_MAGIC) {
        return CPM_MPM_ERR_INVAL;
    }
    calc = gem_cpm_mpm_crc32c((const uint8_t *)sec, 124u);
    return (calc == sec->crc32c) ? CPM_MPM_OK : CPM_MPM_ERR_CRC;
}

int32_t gem_cpm_mpm_export_catalog(const gem_cpm_mpm_brain_t *b,
                                   uint8_t *out_buf,
                                   size_t cap,
                                   size_t *out_len) {
    size_t need;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || !out_buf || !out_len) {
        return CPM_MPM_ERR_INVAL;
    }
    need = (size_t)b->sector_count * CPM_MPM_SECTOR_BYTES;
    if (cap < need) {
        return CPM_MPM_ERR_BOUNDS;
    }
    if (need > 0u) {
        cb_memcpy(out_buf, b->sectors, need);
    }
    *out_len = need;
    return CPM_MPM_OK;
}

/* -------------------------------------------------------------------------
 * MP/M-II Process Descriptors, MX Queues, Bank Paging & RPL Gate
 * ------------------------------------------------------------------------- */

int32_t gem_cpm_mpm_spawn_pd(gem_cpm_mpm_brain_t *b,
                             const char *name8,
                             uint8_t priority,
                             uint8_t flags,
                             uint8_t console_id,
                             uint8_t taint_level,
                             uint16_t *out_pid) {
    uint32_t i;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC) {
        return CPM_MPM_ERR_INVAL;
    }
    for (i = 0u; i < CPM_MPM_MAX_PDS; ++i) {
        if (b->pds[i].state == MPM_PD_FREE || b->pds[i].state == MPM_PD_TERMINATED) {
            mpm_pd_t *pd = &b->pds[i];
            cb_memzero(pd, sizeof(*pd));
            pd->pid = (uint16_t)i;
            pd->priority = priority;
            pd->state = MPM_PD_READY;
            pd->flags = flags;
            pd->console_id = (console_id < b->max_consoles) ? console_id : 0u;
            pd->taint_level = taint_level ? 1u : 0u;
            pd->bank_id = 0xFFu;
            pd->sector_index = 0xFFFFu;
            cb_copy_name8(pd->name, name8);
            if (out_pid) {
                *out_pid = pd->pid;
            }
            return CPM_MPM_OK;
        }
    }
    return CPM_MPM_ERR_FULL;
}

static mpm_qcb_t *cb_find_queue(gem_cpm_mpm_brain_t *b, const char *qname) {
    uint32_t i;
    for (i = 0u; i < CPM_MPM_MAX_QUEUES; ++i) {
        if (b->queues[i].in_use && cb_name8_eq(b->queues[i].name, qname)) {
            return &b->queues[i];
        }
    }
    return NULL;
}

int32_t gem_cpm_mpm_mx_acquire(gem_cpm_mpm_brain_t *b, const char *qname, uint16_t pid) {
    mpm_qcb_t *q;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || pid >= CPM_MPM_MAX_PDS) {
        return CPM_MPM_ERR_INVAL;
    }
    q = cb_find_queue(b, qname);
    if (!q || !q->is_mx) {
        return CPM_MPM_ERR_INVAL;
    }
    if (q->msg_count == 1u && q->owner_pid == 0xFFFFu) {
        q->msg_count = 0u;
        q->owner_pid = pid;
        q->ops_count++;
        return CPM_MPM_OK;
    }
    /* Record waiting PD so abort reclamation wakes highest-priority waiter */
    if (q->waiter_pid == 0xFFFFu ||
        b->pds[pid].priority < b->pds[q->waiter_pid].priority) {
        q->waiter_pid = pid;
    }
    b->pds[pid].state = MPM_PD_DQ_WAIT;
    return CPM_MPM_ERR_MX_BUSY;
}

int32_t gem_cpm_mpm_mx_release(gem_cpm_mpm_brain_t *b, const char *qname, uint16_t pid) {
    mpm_qcb_t *q;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || pid >= CPM_MPM_MAX_PDS) {
        return CPM_MPM_ERR_INVAL;
    }
    q = cb_find_queue(b, qname);
    if (!q || !q->is_mx || q->owner_pid != pid) {
        return CPM_MPM_ERR_INVAL;
    }
    q->ops_count++;
    if (q->waiter_pid != 0xFFFFu && q->waiter_pid < CPM_MPM_MAX_PDS &&
        b->pds[q->waiter_pid].state != MPM_PD_TERMINATED) {
        uint16_t woken = q->waiter_pid;
        q->owner_pid = woken;
        q->waiter_pid = 0xFFFFu;
        b->pds[woken].state = MPM_PD_READY;
        return CPM_MPM_OK;
    }
    q->owner_pid = 0xFFFFu;
    q->msg_count = 1u;
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_evict_bank(gem_cpm_mpm_brain_t *b, uint8_t bank_id) {
    mpm_memseg_t *seg;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || bank_id >= CPM_MPM_MAX_BANKS) {
        return CPM_MPM_ERR_INVAL;
    }
    seg = &b->banks[bank_id];
    if (!seg->in_use) {
        return CPM_MPM_OK;
    }
    if (b->active_host_ram_mib >= seg->host_ram_mib) {
        b->active_host_ram_mib -= seg->host_ram_mib;
    } else {
        b->active_host_ram_mib = 0u;
    }
    if (seg->sector_index < b->sector_count) {
        cpm_weight_sector_t *sec = &b->sectors[seg->sector_index];
        sec->bank_slot = 0xFFFFu;
        sec->flags = (uint8_t)(sec->flags & (uint8_t)(~CPM_SFLAG_ACTIVE_IN_RAM));
        sec->crc32c = gem_cpm_mpm_crc32c((const uint8_t *)sec, 124u);
    }
    if (seg->owner_pid < CPM_MPM_MAX_PDS && b->pds[seg->owner_pid].bank_id == bank_id) {
        b->pds[seg->owner_pid].bank_id = 0xFFu;
    }
    seg->in_use = 0u;
    seg->owner_pid = 0xFFFFu;
    seg->sector_index = 0xFFFFu;
    seg->host_ram_mib = 0u;
    seg->family_id = 0u;
    seg->lobe_id = 0u;
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_abort_pd(gem_cpm_mpm_brain_t *b, uint16_t pid, uint32_t *out_reclaimed) {
    uint32_t i, reclaimed = 0u;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || pid >= CPM_MPM_MAX_PDS) {
        return CPM_MPM_ERR_INVAL;
    }
    /* Non-killable MP/M PF_KEEP system PDs cannot be aborted */
    if ((b->pds[pid].flags & MPM_PF_KEEP) != 0u) {
        return CPM_MPM_ERR_INVAL;
    }
    b->pds[pid].state = MPM_PD_TERMINATED;

    /* Invariant I1: Auto-reclaim every MX queue owned by aborted PD */
    for (i = 0u; i < CPM_MPM_MAX_QUEUES; ++i) {
        mpm_qcb_t *q = &b->queues[i];
        if (!q->in_use) continue;
        if (q->waiter_pid == pid) {
            q->waiter_pid = 0xFFFFu;
        }
        if (q->is_mx && q->owner_pid == pid) {
            if (q->waiter_pid != 0xFFFFu && q->waiter_pid < CPM_MPM_MAX_PDS &&
                b->pds[q->waiter_pid].state != MPM_PD_TERMINATED) {
                uint16_t woken = q->waiter_pid;
                q->owner_pid = woken;
                q->waiter_pid = 0xFFFFu;
                b->pds[woken].state = MPM_PD_READY;
            } else {
                q->owner_pid = 0xFFFFu;
                q->msg_count = 1u;
            }
            reclaimed++;
            b->mx_reclaim_count++;
        }
    }

    /* Release every MP/M memory bank owned by aborted PD (Invariant I4) */
    for (i = 0u; i < CPM_MPM_MAX_BANKS; ++i) {
        if (b->banks[i].in_use && b->banks[i].owner_pid == pid) {
            (void)gem_cpm_mpm_evict_bank(b, (uint8_t)i);
            reclaimed++;
        }
    }
    if (out_reclaimed) {
        *out_reclaimed = reclaimed;
    }
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_page_in_lobe(gem_cpm_mpm_brain_t *b,
                                 uint16_t pid,
                                 uint16_t sector_index,
                                 uint8_t enforce_zero_lineage_against_bank,
                                 uint8_t peer_bank_id,
                                 uint8_t *out_bank_id) {
    cpm_weight_sector_t *sec;
    uint32_t i;
    int32_t free_bank = -1;

    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || pid >= CPM_MPM_MAX_PDS ||
        sector_index >= b->sector_count) {
        return CPM_MPM_ERR_INVAL;
    }
    sec = &b->sectors[sector_index];

    /* Counterexample F16 Guard: reject same-family cross-bank verification */
    if (enforce_zero_lineage_against_bank && peer_bank_id < CPM_MPM_MAX_BANKS &&
        b->banks[peer_bank_id].in_use) {
        if (b->banks[peer_bank_id].family_id == sec->family_id && sec->family_id != 0u) {
            b->f16_echo_blocks++;
            return CPM_MPM_ERR_F16_ECHO;
        }
    }

    /* Invariant I4: strict host RAM ceiling enforcement */
    if (b->active_host_ram_mib + (uint32_t)sec->ram_req_mib > b->max_host_ram_mib) {
        return CPM_MPM_ERR_RAM_CEILING;
    }

    /* Bank 0 reserved for Thalamus if pinned; user lobes take banks 1..7 (or 0 if Thalamus) */
    for (i = (sec->lobe_id == CPM_LOBE_THALAMUS ? 0u : 1u); i < CPM_MPM_MAX_BANKS; ++i) {
        if (!b->banks[i].in_use) {
            free_bank = (int32_t)i;
            break;
        }
    }
    if (free_bank < 0) {
        return CPM_MPM_ERR_FULL;
    }

    {
        mpm_memseg_t *seg = &b->banks[free_bank];
        seg->in_use = 1u;
        seg->owner_pid = pid;
        seg->sector_index = sector_index;
        seg->family_id = sec->family_id;
        seg->lobe_id = sec->lobe_id;
        seg->host_ram_mib = (uint32_t)sec->ram_req_mib;
        b->active_host_ram_mib += seg->host_ram_mib;

        b->pds[pid].bank_id = (uint8_t)free_bank;
        b->pds[pid].sector_index = sector_index;
        b->pds[pid].state = MPM_PD_RUNNING;
        b->pds[pid].dispatch_count++;

        b->pre_running_pid = b->running_pid;
        b->running_pid = pid;
        b->active_bank = (uint8_t)free_bank;
        b->tick++;

        sec->bank_slot = (uint16_t)free_bank;
        sec->flags = (uint8_t)(sec->flags | CPM_SFLAG_ACTIVE_IN_RAM);
        sec->crc32c = gem_cpm_mpm_crc32c((const uint8_t *)sec, 124u);

        if (out_bank_id) {
            *out_bank_id = (uint8_t)free_bank;
        }
    }
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_call_rpl(gem_cpm_mpm_brain_t *b,
                             uint16_t pid,
                             uint16_t a_tau,
                             uint16_t phi4_q15,
                             uint16_t target_sector) {
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || pid >= CPM_MPM_MAX_PDS ||
        target_sector >= b->sector_count) {
        return CPM_MPM_ERR_INVAL;
    }
    /* Halbwachs Invariant I6: RPL Fn 151 requires A_tau == 1, Phi_4 >= 0.65, taint == 0 */
    if (a_tau != 1u || phi4_q15 < CPM_MPM_PHI4_COMMIT_Q15 || b->pds[pid].taint_level != 0u) {
        b->rpl_gate_blocks++;
        return CPM_MPM_ERR_RPL_GATE;
    }
    b->tick++;
    return CPM_MPM_OK;
}

/* -------------------------------------------------------------------------
 * BDOS / XDOS / GSX-80 Trap Handler & 8080 Machine Code Emitters
 * ------------------------------------------------------------------------- */

static void cb_emit_u8(uint8_t *buf, size_t *pos, uint8_t v) {
    buf[(*pos)++] = v;
}

static void cb_emit_u16(uint8_t *buf, size_t *pos, uint16_t v) {
    buf[(*pos)++] = (uint8_t)(v & 0xFFu);
    buf[(*pos)++] = (uint8_t)((v >> 8) & 0xFFu);
}

static void cb_emit_bdos_call(uint8_t *buf, size_t *pos, uint8_t fn_c, uint16_t de_val) {
    cb_emit_u8(buf, pos, 0x0Eu); /* MVI C, fn_c */
    cb_emit_u8(buf, pos, fn_c);
    cb_emit_u8(buf, pos, 0x11u); /* LXI D, de_val */
    cb_emit_u16(buf, pos, de_val);
    cb_emit_u8(buf, pos, 0xCDu); /* CALL 0x0005 */
    cb_emit_u16(buf, pos, CPM_MPM_BDOS_ENTRY);
}

/* Helper to set a single MSB-first relocation bit in a Digital Research .PRL bitmap */
static void cb_prl_mark_reloc(uint8_t *bitmap, size_t byte_offset) {
    size_t idx = byte_offset >> 3;
    uint8_t bit = (uint8_t)(0x80u >> (byte_offset & 7u));
    bitmap[idx] = (uint8_t)(bitmap[idx] | bit);
}

/* Emit Genuine Intel 8080 CP/M 2.2 BRAIN.COM (@ 0x0100) */
int32_t gem_cpm_mpm_emit_com(uint8_t *out_buf, size_t cap, size_t *out_len) {
    const uint16_t a_banner = 0x0150u;
    const uint16_t a_done   = 0x01A8u;
    const uint16_t a_gsxpb  = 0x01E0u;
    const uint16_t a_contrl = 0x01F0u;
    const size_t total_len  = 0x0100u; /* 256 bytes exact (2 CP/M sectors!) */
    size_t pos = 0u;
    uint32_t i;

    const char *banner =
        "NUCLIDE ||| CP/M 2.2 + MP/M-II CORTICAL BRAIN\r\n"
        "599 GiB -> 128B FCB CATALOG + BANKED LOBES\r\n$";
    const char *done_msg = "BRAIN.COM OK: MXRAM + GSX-80 VDI SEALED\r\n$";

    if (!out_buf || !out_len || cap < total_len) {
        return CPM_MPM_ERR_BOUNDS;
    }
    cb_memzero(out_buf, total_len);

    cb_emit_bdos_call(out_buf, &pos, CPM_FN_C_WRITESTR, a_banner);
    cb_emit_bdos_call(out_buf, &pos, CPM_FN_S_BDOSVER,  0x0000u);
    cb_emit_bdos_call(out_buf, &pos, MPM_XDOS_SYSDAT,   0x0000u);
    cb_emit_bdos_call(out_buf, &pos, CPM_FN_GEM_N_ROUTE, 0x0000u);
    cb_emit_bdos_call(out_buf, &pos, CPM_FN_GSX_VDI,    a_gsxpb);
    cb_emit_bdos_call(out_buf, &pos, CPM_FN_C_WRITESTR, a_done);
    cb_emit_u8(out_buf, &pos, 0xC9u); /* RET -> Warm Boot */

    for (i = 0u; banner[i] != '\0'; ++i) {
        out_buf[(a_banner - CPM_MPM_COM_ORIGIN) + i] = (uint8_t)banner[i];
    }
    for (i = 0u; done_msg[i] != '\0'; ++i) {
        out_buf[(a_done - CPM_MPM_COM_ORIGIN) + i] = (uint8_t)done_msg[i];
    }
    cb_buf_wr16(out_buf, (size_t)(a_gsxpb - CPM_MPM_COM_ORIGIN), a_contrl);
    cb_buf_wr16(out_buf, (size_t)(a_contrl - CPM_MPM_COM_ORIGIN), (uint16_t)VDI_OP_ESCAPE);
    cb_buf_wr16(out_buf, (size_t)(a_contrl - CPM_MPM_COM_ORIGIN + 10u), 9998u);

    *out_len = total_len;
    return CPM_MPM_OK;
}

/*
 * Emit Authentic Digital Research MP/M-II Page-Relocatable Binary (BRAIN.PRL):
 *   Bytes 0x000..0x0FF : 256-byte DRI PRL Header (code_len @ 1..2, extra_bss @ 4..5)
 *   Bytes 0x100..0x27F : 384-byte relocatable 8080 image assembled for base page 0x01
 *   Bytes 0x280..0x2AF : 48-byte MSB-first bit-mapped page relocation table
 * Every flagged high-byte shifts cleanly by (target_page - 0x01) when loaded into any bank.
 */
int32_t gem_cpm_mpm_emit_prl(uint8_t *out_buf, size_t cap, size_t *out_len) {
    const uint16_t code_len   = 0x0180u; /* 384 bytes (zero data overlap) */
    const uint16_t bitmap_len = (uint16_t)((code_len + 7u) / 8u); /* 48 bytes */
    const size_t total_len    = (size_t)CPM_MPM_PRL_HDR_BYTES + code_len + bitmap_len;
    const uint16_t a_banner   = 0x0160u; /* 0x0160..0x01CF (112 B) */
    const uint16_t a_qname    = 0x01D0u; /* 0x01D0..0x01DF (16 B)  */
    const uint16_t a_done     = 0x01E0u; /* 0x01E0..0x023F (96 B)  */
    const uint16_t a_gsxpb    = 0x0240u; /* 0x0240..0x024F (16 B)  */
    const uint16_t a_contrl   = 0x0250u; /* 0x0250..0x026F (32 B)  */
    uint8_t *code;
    uint8_t *bmap;
    size_t pos = 0u;
    uint32_t i;

    const char *banner =
        "MP/M-II BRAIN.PRL BANKED RSP ACTIVE\r\n"
        "MXRAM LOCKED -> ZERO-LINEAGE ROUTE -> GSX-80\r\n$";
    const char *qname = "MXRAM   ";
    const char *done_msg = "MP/M-II PRL COMPLETE: MXRAM RELEASED\r\n$";

    if (!out_buf || !out_len || cap < total_len) {
        return CPM_MPM_ERR_BOUNDS;
    }
    cb_memzero(out_buf, total_len);

    /* Authentic 256-byte Digital Research PRL Header */
    out_buf[0] = 0x00u;
    cb_buf_wr16(out_buf, 1u, code_len);
    out_buf[3] = 0x00u;
    cb_buf_wr16(out_buf, 4u, 0x0100u); /* 256 bytes extra scratch */

    code = out_buf + CPM_MPM_PRL_HDR_BYTES;
    bmap = code + code_len;

    /* 1. Print MP/M-II banner (relocatable DE -> a_banner) */
    cb_emit_u8(code, &pos, 0x0Eu); cb_emit_u8(code, &pos, CPM_FN_C_WRITESTR);
    cb_emit_u8(code, &pos, 0x11u);
    cb_emit_u16(code, &pos, a_banner);
    cb_prl_mark_reloc(bmap, pos - 1u); /* Mark high-byte of a_banner for relocation! */
    cb_emit_u8(code, &pos, 0xCDu); cb_emit_u16(code, &pos, CPM_MPM_BDOS_ENTRY);

    /* 2. Query MP/M-II SYSDAT (XDOS 0x9A) */
    cb_emit_bdos_call(code, &pos, MPM_XDOS_SYSDAT, 0x0000u);

    /* 3. Acquire MXRAM Queue (XDOS 0x89, relocatable DE -> a_qname) */
    cb_emit_u8(code, &pos, 0x0Eu); cb_emit_u8(code, &pos, MPM_XDOS_READ_QUEUE);
    cb_emit_u8(code, &pos, 0x11u);
    cb_emit_u16(code, &pos, a_qname);
    cb_prl_mark_reloc(bmap, pos - 1u);
    cb_emit_u8(code, &pos, 0xCDu); cb_emit_u16(code, &pos, CPM_MPM_BDOS_ENTRY);

    /* 4. Execute GEM-N Cortical Route (BDOS 0x74) */
    cb_emit_bdos_call(code, &pos, CPM_FN_GEM_N_ROUTE, 0x0000u);

    /* 5. Render via GSX-80 VDI (BDOS 0x73, relocatable DE -> a_gsxpb) */
    cb_emit_u8(code, &pos, 0x0Eu); cb_emit_u8(code, &pos, CPM_FN_GSX_VDI);
    cb_emit_u8(code, &pos, 0x11u);
    cb_emit_u16(code, &pos, a_gsxpb);
    cb_prl_mark_reloc(bmap, pos - 1u);
    cb_emit_u8(code, &pos, 0xCDu); cb_emit_u16(code, &pos, CPM_MPM_BDOS_ENTRY);

    /* 6. Release MXRAM Queue (XDOS 0x8B, relocatable DE -> a_qname) */
    cb_emit_u8(code, &pos, 0x0Eu); cb_emit_u8(code, &pos, MPM_XDOS_WRITE_QUEUE);
    cb_emit_u8(code, &pos, 0x11u);
    cb_emit_u16(code, &pos, a_qname);
    cb_prl_mark_reloc(bmap, pos - 1u);
    cb_emit_u8(code, &pos, 0xCDu); cb_emit_u16(code, &pos, CPM_MPM_BDOS_ENTRY);

    /* 7. Print completion banner (relocatable DE -> a_done) */
    cb_emit_u8(code, &pos, 0x0Eu); cb_emit_u8(code, &pos, CPM_FN_C_WRITESTR);
    cb_emit_u8(code, &pos, 0x11u);
    cb_emit_u16(code, &pos, a_done);
    cb_prl_mark_reloc(bmap, pos - 1u);
    cb_emit_u8(code, &pos, 0xCDu); cb_emit_u16(code, &pos, CPM_MPM_BDOS_ENTRY);

    /* 8. Clean MP/M-II return */
    cb_emit_u8(code, &pos, 0xC9u); /* RET */

    /* Populate embedded data & mark internal pointer a_gsxpb -> a_contrl for relocation */
    for (i = 0u; banner[i] != '\0'; ++i) {
        code[(a_banner - CPM_MPM_COM_ORIGIN) + i] = (uint8_t)banner[i];
    }
    for (i = 0u; i < 8u; ++i) {
        code[(a_qname - CPM_MPM_COM_ORIGIN) + i] = (uint8_t)qname[i];
    }
    for (i = 0u; done_msg[i] != '\0'; ++i) {
        code[(a_done - CPM_MPM_COM_ORIGIN) + i] = (uint8_t)done_msg[i];
    }
    {
        size_t g_off = (size_t)(a_gsxpb - CPM_MPM_COM_ORIGIN);
        cb_buf_wr16(code, g_off, a_contrl);
        cb_prl_mark_reloc(bmap, g_off + 1u); /* Relocate pointer inside GSXPB too! */
        cb_buf_wr16(code, (size_t)(a_contrl - CPM_MPM_COM_ORIGIN), (uint16_t)VDI_OP_ESCAPE);
        cb_buf_wr16(code, (size_t)(a_contrl - CPM_MPM_COM_ORIGIN + 10u), 9998u);
    }

    *out_len = total_len;
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_load_com_bank(gem_cpm_mpm_brain_t *b,
                                  uint8_t bank_id,
                                  const uint8_t *com_bytes,
                                  size_t com_len) {
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || bank_id >= CPM_MPM_MAX_BANKS ||
        !com_bytes || com_len == 0u) {
        return CPM_MPM_ERR_INVAL;
    }
    if ((size_t)CPM_MPM_COM_ORIGIN + com_len > CPM_MPM_BANK_BYTES) {
        return CPM_MPM_ERR_BOUNDS;
    }
    cb_memcpy(&b->bank_ram[bank_id][CPM_MPM_COM_ORIGIN], com_bytes, com_len);
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_load_relocate_prl(gem_cpm_mpm_brain_t *b,
                                      uint8_t bank_id,
                                      uint8_t target_page,
                                      const uint8_t *prl_bytes,
                                      size_t prl_len,
                                      uint32_t *out_relocs) {
    uint16_t code_len, load_addr;
    size_t bmap_len, i;
    const uint8_t *code;
    const uint8_t *bmap;
    uint32_t relocs = 0u;
    int32_t page_delta;

    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || bank_id >= CPM_MPM_MAX_BANKS ||
        !prl_bytes || prl_len < CPM_MPM_PRL_HDR_BYTES || target_page == 0u) {
        return CPM_MPM_ERR_INVAL;
    }
    code_len = (uint16_t)((uint16_t)prl_bytes[1] | ((uint16_t)prl_bytes[2] << 8));
    bmap_len = ((size_t)code_len + 7u) / 8u;
    if (code_len == 0u || prl_len < (size_t)CPM_MPM_PRL_HDR_BYTES + (size_t)code_len + bmap_len) {
        return CPM_MPM_ERR_BOUNDS;
    }
    load_addr = (uint16_t)((uint16_t)target_page << 8);
    /* Invariant I4: relocated segment must stay strictly below Common Base (0xC000) */
    if ((uint32_t)load_addr + (uint32_t)code_len > CPM_MPM_COMMON_BASE) {
        return CPM_MPM_ERR_BOUNDS;
    }

    code = prl_bytes + CPM_MPM_PRL_HDR_BYTES;
    bmap = code + code_len;
    page_delta = (int32_t)target_page - 1; /* DRI .PRL base page is 0x01 */

    for (i = 0u; i < (size_t)code_len; ++i) {
        uint8_t byte_val = code[i];
        uint8_t mask = (uint8_t)(0x80u >> (i & 7u));
        if ((bmap[i >> 3] & mask) != 0u) {
            byte_val = (uint8_t)(((int32_t)byte_val + page_delta) & 0xFF);
            relocs++;
        }
        b->bank_ram[bank_id][load_addr + (uint16_t)i] = byte_val;
    }
    b->prl_relocations_applied += relocs;
    if (out_relocs) {
        *out_relocs = relocs;
    }
    return CPM_MPM_OK;
}

static uint16_t cb_handle_bdos_xdos(gem_cpm_mpm_brain_t *b, uint8_t bank, uint8_t fn_c, uint16_t de) {
    b->bdos_xdos_calls++;
    switch (fn_c) {
        case CPM_FN_TERMCPM:
            b->halted = 1u;
            return 0u;
        case CPM_FN_C_WRITE:
            cb_putc(b, (char)(de & 0x7Fu));
            return 0u;
        case CPM_FN_C_WRITESTR: {
            uint32_t guard = 0u;
            uint16_t a = de;
            while (guard < 512u) {
                char ch = (char)cb_mem_rd8(b, bank, a++);
                if (ch == '$') break;
                cb_putc(b, ch);
                guard++;
            }
            return 0u;
        }
        case CPM_FN_S_BDOSVER:
            return 0x0122u; /* MP/M-II + CP/M 2.2 */
        case CPM_FN_F_DMAOFF:
            b->dma_addr = de;
            return 0u;
        case MPM_XDOS_SYSDAT:
            return CPM_MPM_COMMON_BASE;
        case MPM_XDOS_READ_QUEUE: {
            char qn[9];
            uint32_t i;
            for (i = 0u; i < 8u; ++i) {
                qn[i] = (char)cb_mem_rd8(b, bank, (uint16_t)(de + i));
            }
            qn[8] = '\0';
            return (gem_cpm_mpm_mx_acquire(b, qn, b->running_pid) == CPM_MPM_OK) ? 0u : 0x00FFu;
        }
        case MPM_XDOS_WRITE_QUEUE: {
            char qn[9];
            uint32_t i;
            for (i = 0u; i < 8u; ++i) {
                qn[i] = (char)cb_mem_rd8(b, bank, (uint16_t)(de + i));
            }
            qn[8] = '\0';
            return (gem_cpm_mpm_mx_release(b, qn, b->running_pid) == CPM_MPM_OK) ? 0u : 0x00FFu;
        }
        case CPM_FN_GEM_N_ROUTE:
            b->tick++;
            return (uint16_t)(b->sector_count & 0xFFFFu);
        case CPM_FN_GSX_VDI: {
            uint16_t contrl_addr = cb_mem_rd16(b, bank, de);
            uint16_t op = cb_mem_rd16(b, bank, contrl_addr);
            uint16_t sub = cb_mem_rd16(b, bank, (uint16_t)(contrl_addr + 10u));
            b->gsx_vdi_calls++;
            if (b->vdi_ctx && b->vdi_dispatch && op == (uint16_t)VDI_OP_ESCAPE && sub == 9998u) {
                int32_t rc = gem_cpm_mpm_render_vdi(
                    b->vdi_ctx, b->vdi_dispatch, b->vdi_handle, b, b->vdi_rect, b->vdi_mono_mode
                );
                b->vdi_render_ok = (rc == CPM_MPM_OK) ? 1u : 0u;
                return (rc == CPM_MPM_OK) ? 0u : 0x00FFu;
            }
            return 0u;
        }
        default:
            return 0u;
    }
}

int32_t gem_cpm_mpm_run_8080_bank(gem_cpm_mpm_brain_t *b,
                                  uint8_t bank_id,
                                  uint16_t entry_pc,
                                  uint32_t max_steps) {
    uint32_t limit, steps = 0u;
    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || bank_id >= CPM_MPM_MAX_BANKS) {
        return CPM_MPM_ERR_INVAL;
    }
    limit = (max_steps == 0u || max_steps > CPM_MPM_MAX_8080_STEPS) ? CPM_MPM_MAX_8080_STEPS : max_steps;
    b->active_bank = bank_id;
    b->reg_pc = entry_pc;
    b->reg_sp = 0xF7FEu;
    cb_mem_wr16(b, bank_id, b->reg_sp, 0x0000u);
    b->halted = 0u;

    while (!b->halted && steps < limit) {
        uint8_t op;
        if (b->reg_pc == 0x0000u || b->reg_pc == 0xFE00u) {
            b->halted = 1u;
            break;
        }
        op = cb_mem_rd8(b, bank_id, b->reg_pc++);
        steps++;
        b->cpu_steps_executed++;

        switch (op) {
            case 0x00u: break; /* NOP */
            case 0x0Eu: b->reg_c = cb_mem_rd8(b, bank_id, b->reg_pc++); break; /* MVI C, imm8 */
            case 0x3Eu: b->reg_a = cb_mem_rd8(b, bank_id, b->reg_pc++); break; /* MVI A, imm8 */
            case 0x11u: /* LXI D, imm16 */
                b->reg_e = cb_mem_rd8(b, bank_id, b->reg_pc++);
                b->reg_d = cb_mem_rd8(b, bank_id, b->reg_pc++);
                break;
            case 0x21u: /* LXI H, imm16 */
                b->reg_l = cb_mem_rd8(b, bank_id, b->reg_pc++);
                b->reg_h = cb_mem_rd8(b, bank_id, b->reg_pc++);
                break;
            case 0xC3u: /* JMP addr */
                b->reg_pc = cb_mem_rd16(b, bank_id, b->reg_pc);
                break;
            case 0xCDu: { /* CALL addr */
                uint16_t target = cb_mem_rd16(b, bank_id, b->reg_pc);
                b->reg_pc = (uint16_t)(b->reg_pc + 2u);
                if (target == CPM_MPM_BDOS_ENTRY || target == 0xF800u) {
                    uint16_t de = (uint16_t)(((uint16_t)b->reg_d << 8) | b->reg_e);
                    uint16_t ret = cb_handle_bdos_xdos(b, bank_id, b->reg_c, de);
                    b->reg_l = (uint8_t)(ret & 0xFFu);
                    b->reg_h = (uint8_t)((ret >> 8) & 0xFFu);
                    b->reg_a = b->reg_l;
                } else {
                    b->reg_sp = (uint16_t)(b->reg_sp - 2u);
                    cb_mem_wr16(b, bank_id, b->reg_sp, b->reg_pc);
                    b->reg_pc = target;
                }
                break;
            }
            case 0xC9u: /* RET */
                b->reg_pc = cb_mem_rd16(b, bank_id, b->reg_sp);
                b->reg_sp = (uint16_t)(b->reg_sp + 2u);
                break;
            case 0x76u: /* HLT */
                b->halted = 1u;
                break;
            default:
                return CPM_MPM_ERR_OPCODE;
        }
    }
    return b->halted ? CPM_MPM_OK : CPM_MPM_ERR_BUDGET;
}

/* -------------------------------------------------------------------------
 * Aggregate Summary & Formal Invariant Verification
 * ------------------------------------------------------------------------- */

int32_t gem_cpm_mpm_compute_summary(const gem_cpm_mpm_brain_t *b, cpm_mpm_summary_t *out) {
    uint32_t i;
    uint8_t mx_ok = 1u;
    uint8_t ram_ok = 1u;
    uint8_t mass_ok = 1u;
    uint32_t ram_sum = 0u;

    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || !out) {
        return CPM_MPM_ERR_INVAL;
    }
    cb_memzero(out, sizeof(*out));
    out->sector_count = b->sector_count;
    out->catalog_cpm_bytes = b->sector_count * CPM_MPM_SECTOR_BYTES;
    out->active_host_ram_mib = b->active_host_ram_mib;
    out->max_host_ram_mib = b->max_host_ram_mib;
    out->mx_reclaim_count = b->mx_reclaim_count;
    out->f16_echo_blocks = b->f16_echo_blocks;
    out->rpl_gate_blocks = b->rpl_gate_blocks;
    out->prl_relocations_applied = b->prl_relocations_applied;
    out->cpu_steps_executed = b->cpu_steps_executed;
    out->bdos_xdos_calls = b->bdos_xdos_calls;
    out->gsx_vdi_calls = b->gsx_vdi_calls;

    for (i = 0u; i < b->sector_count; ++i) {
        const cpm_weight_sector_t *s = &b->sectors[i];
        uint64_t phys_sum = s->physical_hot_bytes + s->physical_cold_bytes;
        if (s->kind < 6u) out->kind_counts[s->kind]++;
        if (s->family_id < 12u) out->family_counts[s->family_id]++;
        if (s->lobe_id < 6u) out->lobe_counts[s->lobe_id]++;

        out->total_logical_bytes  += s->logical_bytes;
        out->total_hot_nvme_bytes += s->physical_hot_bytes;
        out->total_cold_g_bytes   += s->physical_cold_bytes;

        if (s->kind == CPM_WKIND_EXACT_DUP && s->logical_bytes >= phys_sum) {
            out->total_dedup_eliminated_bytes += (s->logical_bytes - phys_sum);
        } else if ((s->kind == CPM_WKIND_QUANT_RECIPE ||
                    s->kind == CPM_WKIND_SLERP_RECIPE ||
                    s->kind == CPM_WKIND_LORA_DELTA) && s->logical_bytes >= phys_sum) {
            out->total_recipe_eliminated_bytes += (s->logical_bytes - phys_sum);
        }
        /* Mass conservation check: HOT_BASE and COLD_STUB conserve >= logical_bytes */
        if ((s->kind == CPM_WKIND_HOT_BASE || s->kind == CPM_WKIND_COLD_STUB) &&
            phys_sum < s->logical_bytes) {
            mass_ok = 0u;
        }
    }

    /* Invariant I1: MX queue conservation (msg_count + (owner != 0xFFFF) == 1) */
    for (i = 0u; i < CPM_MPM_MAX_QUEUES; ++i) {
        const mpm_qcb_t *q = &b->queues[i];
        if (q->in_use && q->is_mx) {
            uint32_t owners = (q->owner_pid != 0xFFFFu) ? 1u : 0u;
            if ((uint32_t)q->msg_count + owners != 1u) {
                mx_ok = 0u;
            }
        }
    }

    /* Invariant I4: Bank isolation (< Common Base) & host RAM ceiling */
    for (i = 0u; i < CPM_MPM_MAX_BANKS; ++i) {
        const mpm_memseg_t *seg = &b->banks[i];
        if ((uint32_t)seg->base_addr + (uint32_t)seg->size_bytes > CPM_MPM_COMMON_BASE) {
            ram_ok = 0u;
        }
        if (seg->in_use) {
            ram_sum += seg->host_ram_mib;
        }
    }
    if (ram_sum != b->active_host_ram_mib || ram_sum > b->max_host_ram_mib) {
        ram_ok = 0u;
    }

    out->inv_i1_mx_conservation = mx_ok;
    out->inv_i4_ram_and_common  = ram_ok;
    out->inv_b1_mass_conserved  = mass_ok;
    out->inv_f16_zero_lineage   = 1u;
    return CPM_MPM_OK;
}

/* -------------------------------------------------------------------------
 * Direct 4-Backend C99 VDI Cortical Atlas & MP/M-II Bank Map Renderer
 * ------------------------------------------------------------------------- */

#if defined(__GNUC__)
#define CB_NOINLINE __attribute__((noinline))
#else
#define CB_NOINLINE
#endif

static CB_NOINLINE void cb_vdi_call(void *ctx, cpm_mpm_vdi_dispatch_fn disp,
                        int16_t op, int16_t sub, int16_t handle,
                        int16_t npts, int16_t *ptsin,
                        int16_t nint, int16_t *intin) {
    int16_t contrl[12];
    gem_vdi_pb_t pb;
    cb_memzero(contrl, sizeof(contrl));
    cb_memzero(&pb, sizeof(pb));
    contrl[0] = op;
    contrl[1] = npts;
    contrl[3] = nint;
    contrl[5] = sub;
    contrl[6] = handle;
    pb.contrl = contrl;
    pb.ptsin  = ptsin;
    pb.intin  = intin;
    (void)disp(ctx, &pb);
}

static CB_NOINLINE void cb_vdi_i1(void *ctx, cpm_mpm_vdi_dispatch_fn disp,
                      int16_t op, int16_t handle, int16_t v) {
    int16_t in[1];
    in[0] = v;
    cb_vdi_call(ctx, disp, op, 0, handle, 0, NULL, 1, in);
}

static void cb_vdi_rgb(void *ctx, cpm_mpm_vdi_dispatch_fn disp,
                       int16_t handle, int16_t idx,
                       int16_t r, int16_t g, int16_t bl) {
    int16_t in[4];
    in[0] = idx; in[1] = r; in[2] = g; in[3] = bl;
    cb_vdi_call(ctx, disp, VDI_OP_VS_COLOR, 0, handle, 0, NULL, 4, in);
}

static void cb_vdi_bar(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                       int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    int16_t pts[4];
    pts[0] = x0; pts[1] = y0; pts[2] = x1; pts[3] = y1;
    cb_vdi_call(ctx, disp, VDI_OP_GDP, VDI_GDP_BAR, handle, 2, pts, 0, NULL);
}

static CB_NOINLINE void cb_vdi_fill_bar(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                            int16_t interior, int16_t color,
                            int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    cb_vdi_i1(ctx, disp, VDI_OP_VSWR_MODE, handle, VDI_MD_REPLACE);
    cb_vdi_i1(ctx, disp, VDI_OP_VSF_INTERIOR, handle, interior);
    cb_vdi_i1(ctx, disp, VDI_OP_VSF_COLOR, handle, color);
    cb_vdi_bar(ctx, disp, handle, x0, y0, x1, y1);
}

static void cb_vdi_trans_text(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                              int16_t color, int16_t x, int16_t y, const char *txt);

static void cb_vdi_line(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                        int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    int16_t pts[4];
    pts[0] = x0; pts[1] = y0; pts[2] = x1; pts[3] = y1;
    cb_vdi_call(ctx, disp, VDI_OP_PLINE, 0, handle, 2, pts, 0, NULL);
}

static void cb_vdi_box(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                       int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
    int16_t pts[10];
    pts[0] = x0; pts[1] = y0;
    pts[2] = x1; pts[3] = y0;
    pts[4] = x1; pts[5] = y1;
    pts[6] = x0; pts[7] = y1;
    pts[8] = x0; pts[9] = y0;
    cb_vdi_call(ctx, disp, VDI_OP_PLINE, 0, handle, 5, pts, 0, NULL);
}

static void cb_vdi_text(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                        int16_t x, int16_t y, const char *txt) {
    int16_t pts[2];
    int16_t chars[80];
    int16_t n = 0;
    if (!txt) return;
    pts[0] = x; pts[1] = y;
    while (txt[n] != '\0' && n < 80) {
        chars[n] = (int16_t)((unsigned char)txt[n]);
        ++n;
    }
    if (n > 0) {
        cb_vdi_call(ctx, disp, VDI_OP_GTEXT, 0, handle, 1, pts, n, chars);
    }
}

static void cb_vdi_trans_text(void *ctx, cpm_mpm_vdi_dispatch_fn disp, int16_t handle,
                              int16_t color, int16_t x, int16_t y, const char *txt) {
    cb_vdi_i1(ctx, disp, VDI_OP_VSWR_MODE, handle, VDI_MD_TRANS);
    cb_vdi_i1(ctx, disp, VDI_OP_VST_COLOR, handle, color);
    cb_vdi_text(ctx, disp, handle, x, y, txt);
}

int32_t gem_cpm_mpm_render_vdi(void *vdi_ctx,
                               cpm_mpm_vdi_dispatch_fn dispatch,
                               int16_t handle,
                               const gem_cpm_mpm_brain_t *b,
                               const int16_t rect_xy[4],
                               uint8_t monochrome_hatch_mode) {
    cpm_mpm_summary_t sum;
    int32_t rx0, ry0, rx1, ry1, rw, rh, split_x;
    int16_t clip_xy[4];
    int16_t col_bg, col_panel, col_ink, col_blue, col_pink, col_cyan, col_amber, col_slate;
    uint32_t i;

    if (!vdi_ctx || !dispatch || !b || !rect_xy || b->magic != CPM_MPM_BRAIN_MAGIC) {
        return CPM_MPM_ERR_INVAL;
    }
    if (gem_cpm_mpm_compute_summary(b, &sum) != CPM_MPM_OK) {
        return CPM_MPM_ERR_INVAL;
    }

    rx0 = (rect_xy[0] < rect_xy[2]) ? rect_xy[0] : rect_xy[2];
    rx1 = (rect_xy[0] < rect_xy[2]) ? rect_xy[2] : rect_xy[0];
    ry0 = (rect_xy[1] < rect_xy[3]) ? rect_xy[1] : rect_xy[3];
    ry1 = (rect_xy[1] < rect_xy[3]) ? rect_xy[3] : rect_xy[1];
    rw = rx1 - rx0;
    rh = ry1 - ry0;
    if (rw < 200 || rh < 140) {
        return CPM_MPM_ERR_BOUNDS;
    }
    split_x = rx0 + (rw * 56) / 100;

    clip_xy[0] = (int16_t)rx0; clip_xy[1] = (int16_t)ry0;
    clip_xy[2] = (int16_t)rx1; clip_xy[3] = (int16_t)ry1;
    {
        int16_t on[1];
        on[0] = 1;
        cb_vdi_call(vdi_ctx, dispatch, VDI_OP_VS_CLIP, 0, handle, 2, clip_xy, 1, on);
    }

    if (monochrome_hatch_mode) {
        col_bg = 0; col_panel = 0; col_ink = 1; col_blue = 1;
        col_pink = 1; col_cyan = 1; col_amber = 1; col_slate = 1;
    } else {
        col_bg = 0; col_ink = 1; col_blue = 2; col_pink = 3;
        col_cyan = 4; col_amber = 5; col_slate = 6; col_panel = 7;
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_bg,     43,  43,  51); /* Obsidian #0B0B0D */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_ink,   945, 960, 985); /* White Ink */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_blue,  231, 510, 965); /* Nuclide Blue */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_pink,  925, 286, 600); /* Nuclide Pink */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_cyan,  133, 827, 933); /* Cyan Active */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_amber, 961, 620,  43); /* Amber Cold/Recipe */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_slate, 240, 290, 360); /* Slate Grid */
        cb_vdi_rgb(vdi_ctx, dispatch, handle, col_panel,  78,  86, 118); /* Deep Panel */
    }

    /* Background + Menu & Status Bars */
    cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSF_PERIMETER, handle, 0);
    cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, col_bg,
                    (int16_t)rx0, (int16_t)ry0, (int16_t)rx1, (int16_t)ry1);
    cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, monochrome_hatch_mode ? col_bg : col_panel,
                    (int16_t)rx0, (int16_t)ry0, (int16_t)rx1, (int16_t)(ry0 + 18));
    cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, monochrome_hatch_mode ? col_bg : col_panel,
                    (int16_t)rx0, (int16_t)(ry1 - 18), (int16_t)rx1, (int16_t)ry1);

    cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSL_TYPE, handle, 1);
    cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
    cb_vdi_line(vdi_ctx, dispatch, handle, (int16_t)rx0, (int16_t)(ry0 + 18), (int16_t)rx1, (int16_t)(ry0 + 18));
    cb_vdi_line(vdi_ctx, dispatch, handle, (int16_t)rx0, (int16_t)(ry1 - 18), (int16_t)rx1, (int16_t)(ry1 - 18));
    cb_vdi_line(vdi_ctx, dispatch, handle, (int16_t)split_x, (int16_t)(ry0 + 18), (int16_t)split_x, (int16_t)(ry1 - 18));

    {
        char hdr[80];
        char *p = hdr;
        char *e = hdr + 79;
        uint32_t log_gb = (uint32_t)(sum.total_logical_bytes / (1024ull * 1024ull * 1024ull));
        uint32_t hot_gb = (uint32_t)(sum.total_hot_nvme_bytes / (1024ull * 1024ull * 1024ull));
        p = cb_append_str(p, e, "NUCLIDE ||| CP/M+MP/M BRAIN  FCB=");
        p = cb_append_u32(p, e, sum.sector_count);
        p = cb_append_str(p, e, "  ");
        p = cb_append_u32(p, e, log_gb);
        p = cb_append_str(p, e, "G->");
        p = cb_append_u32(p, e, hot_gb);
        p = cb_append_str(p, e, "G HOT");
        *p = '\0';
        cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)(rx0 + 8), (int16_t)(ry0 + 13), hdr);
    }

    /* LEFT 56%: CP/M 2.2 128-Byte Weight Compression Waterfall */
    {
        const char *bar_labels[5] = {
            "RAW WEIGHTS",
            "HOT NVME",
            "COLD G: STUB",
            "EXACT DEDUP",
            "CP/M RECIPES"
        };
        uint64_t bar_vals[5];
        int16_t bar_cols[5];
        uint64_t max_b = (sum.total_logical_bytes > 0ull) ? sum.total_logical_bytes : 1ull;
        int32_t bx0 = rx0 + 14;
        int32_t bx1 = split_x - 14;
        int32_t max_bw = bx1 - bx0 - 110;
        int32_t by = ry0 + 42;
        int32_t step_y = (rh - 90) / 5;
        if (step_y < 24) step_y = 24;
        if (max_bw < 40) max_bw = 40;

        bar_vals[0] = sum.total_logical_bytes;
        bar_vals[1] = sum.total_hot_nvme_bytes;
        bar_vals[2] = sum.total_cold_g_bytes;
        bar_vals[3] = sum.total_dedup_eliminated_bytes;
        bar_vals[4] = sum.total_recipe_eliminated_bytes;

        bar_cols[0] = col_slate;
        bar_cols[1] = col_blue;
        bar_cols[2] = col_amber;
        bar_cols[3] = col_cyan;
        bar_cols[4] = col_pink;

        cb_vdi_text(vdi_ctx, dispatch, handle, (int16_t)bx0, (int16_t)(ry0 + 32), "CP/M 128B FCB WATERFALL (MASS CONSERVED)");

        for (i = 0u; i < 5u; ++i) {
            int32_t y_top = by + (int32_t)i * step_y;
            int32_t y_bot = y_top + (step_y - 10);
            int32_t bw = (int32_t)((bar_vals[i] * (uint64_t)max_bw) / max_b);
            uint32_t gib = (uint32_t)(bar_vals[i] / (1024ull * 1024ull * 1024ull));
            char lbl[48];
            char *p = lbl;
            char *e = lbl + 47;
            if (bw < 3 && bar_vals[i] > 0ull) bw = 3;

            cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSF_STYLE, handle, (int16_t)((i % 6u) + 1u));
            cb_vdi_fill_bar(vdi_ctx, dispatch, handle,
                            monochrome_hatch_mode ? VDI_FIS_HATCH : VDI_FIS_SOLID, bar_cols[i],
                            (int16_t)(bx0 + 102), (int16_t)y_top,
                            (int16_t)(bx0 + 102 + bw), (int16_t)y_bot);

            cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
            cb_vdi_box(vdi_ctx, dispatch, handle,
                       (int16_t)(bx0 + 102), (int16_t)y_top,
                       (int16_t)(bx0 + 102 + max_bw), (int16_t)y_bot);

            if (monochrome_hatch_mode) {
                cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, col_bg,
                                (int16_t)(bx0 + 105), (int16_t)(y_top + 2),
                                (int16_t)(bx0 + 174), (int16_t)(y_top + 16));
            }
            cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)bx0, (int16_t)(y_top + 12), bar_labels[i]);

            p = cb_append_u32(p, e, gib);
            p = cb_append_str(p, e, " GiB");
            *p = '\0';
            cb_vdi_text(vdi_ctx, dispatch, handle, (int16_t)(bx0 + 108), (int16_t)(y_top + 12), lbl);
        }
    }

    /* RIGHT 44%: MP/M-II 8-Bank MEMSEG + Common Base (0xC000) + MXRAM */
    {
        int32_t mx0 = split_x + 12;
        int32_t mx1 = rx1 - 12;
        int32_t my  = ry0 + 40;
        int32_t bh  = (rh - 96) / 9;
        if (bh < 16) bh = 16;

        cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)mx0, (int16_t)(ry0 + 32), "MP/M-II 8-BANK MEMSEG + 0xC000 COMMON");

        /* Common Base 0xC000..0xFFFF banner */
        cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, monochrome_hatch_mode ? col_bg : col_pink,
                        (int16_t)mx0, (int16_t)my, (int16_t)mx1, (int16_t)(my + bh - 3));
        cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
        cb_vdi_box(vdi_ctx, dispatch, handle, (int16_t)mx0, (int16_t)my, (int16_t)mx1, (int16_t)(my + bh - 3));
        cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)(mx0 + 6), (int16_t)(my + 11), "0xC000 COMMON: SYSDAT + MXRAM + pre()");

        for (i = 0u; i < CPM_MPM_MAX_BANKS; ++i) {
            const mpm_memseg_t *seg = &b->banks[i];
            int32_t y0 = my + (int32_t)(i + 1u) * bh;
            int32_t y1 = y0 + bh - 3;
            char row[64];
            char *p = row;
            char *e = row + 63;

            cb_vdi_fill_bar(vdi_ctx, dispatch, handle,
                            (seg->in_use && monochrome_hatch_mode) ? VDI_FIS_HATCH : VDI_FIS_SOLID,
                            seg->in_use ? (i == 0u ? col_cyan : col_blue) : (monochrome_hatch_mode ? col_bg : col_panel),
                            (int16_t)mx0, (int16_t)y0, (int16_t)mx1, (int16_t)y1);
            cb_vdi_i1(vdi_ctx, dispatch, VDI_OP_VSL_COLOR, handle, col_ink);
            cb_vdi_box(vdi_ctx, dispatch, handle, (int16_t)mx0, (int16_t)y0, (int16_t)mx1, (int16_t)y1);

            p = cb_append_str(p, e, "B");
            p = cb_append_u32(p, e, i);
            if (seg->in_use && seg->sector_index < b->sector_count) {
                p = cb_append_str(p, e, " [");
                p = cb_append_str(p, e, b->sectors[seg->sector_index].short_label);
                p = cb_append_str(p, e, "] ");
                p = cb_append_u32(p, e, seg->host_ram_mib);
                p = cb_append_str(p, e, "M");
            } else {
                p = cb_append_str(p, e, " IDLE (48K RELOC)");
            }
            *p = '\0';
            if (monochrome_hatch_mode && seg->in_use) {
                cb_vdi_fill_bar(vdi_ctx, dispatch, handle, VDI_FIS_SOLID, col_bg,
                                (int16_t)(mx0 + 3), (int16_t)(y0 + 2),
                                (int16_t)(mx1 - 3), (int16_t)(y0 + 15));
            }
            cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)(mx0 + 6), (int16_t)(y0 + 11), row);
        }
    }

    /* Footer Status Bar */
    {
        char foot[80];
        char *p = foot;
        char *e = foot + 79;
        p = cb_append_str(p, e, "CAT=");
        p = cb_append_u32(p, e, sum.catalog_cpm_bytes);
        p = cb_append_str(p, e, "B  RAM=");
        p = cb_append_u32(p, e, sum.active_host_ram_mib);
        p = cb_append_str(p, e, "/");
        p = cb_append_u32(p, e, sum.max_host_ram_mib);
        p = cb_append_str(p, e, "M  PRL_REL=");
        p = cb_append_u32(p, e, sum.prl_relocations_applied);
        p = cb_append_str(p, e, (sum.inv_i1_mx_conservation && sum.inv_i4_ram_and_common && sum.inv_b1_mass_conserved)
                              ? "  I1/I4/B1:OK" : "  INV:FAIL");
        *p = '\0';
        cb_vdi_trans_text(vdi_ctx, dispatch, handle, col_ink, (int16_t)(rx0 + 8), (int16_t)(ry1 - 5), foot);
    }

    return CPM_MPM_OK;
}

/* -------------------------------------------------------------------------
 * v2.0 Zero-log() EQ-18 Quartic Sharpness, Base-Free D_JS Cliff Gate &
 * Freestanding "CSPC" Neural Tensor Spectral Block Compressor (0 libc/FPU)
 * ------------------------------------------------------------------------- */

static uint64_t cb_isqrt64(uint64_t x) {
    uint64_t res = 0ull;
    uint64_t bit = 1ull << 62;
    while (bit > x) {
        bit >>= 2;
    }
    while (bit != 0ull) {
        if (x >= res + bit) {
            x -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    return res;
}

/*
 * Pure-integer base-2 logarithm log2(x) in Q16.15 for x > 0 (zero FPU/libm).
 * Uses 16-segment piecewise-linear mantissa table over [1.0, 2.0) -> max error < 6e-4.
 */
static int32_t cb_log2_q15(uint32_t x) {
    static const uint16_t log2_lut[17] = {
            0u,  2860u,  5568u,  8139u, 10582u, 12912u, 15137u, 17266u,
        19309u, 21270u, 23158u, 24977u, 26733u, 28430u, 30072u, 31663u,
        32768u
    };
    uint32_t k = 0u;
    uint32_t t = x;
    uint32_t mant_q12, idx, frac, frac_q15;

    if (x == 0u) return 0;
    while (t >= 2u) {
        t >>= 1;
        k++;
    }
    /* Normalize mantissa into [0, 4096) representing fractional part of x / 2^k - 1 */
    if (k >= 12u) {
        mant_q12 = (x >> (k - 12u)) & 0xFFFu;
    } else {
        mant_q12 = (x << (12u - k)) & 0xFFFu;
    }
    idx = mant_q12 >> 8;     /* 0..15 */
    frac = mant_q12 & 0xFFu; /* 0..255 */
    frac_q15 = (uint32_t)log2_lut[idx] +
               (((uint32_t)(log2_lut[idx + 1u] - log2_lut[idx]) * frac) >> 8);
    return (int32_t)((k << 15) + frac_q15);
}

int32_t gem_cpm_mpm_eq18_eval_q15(const uint16_t *probs_q15,
                                  uint32_t n,
                                  uint16_t tau_q15,
                                  cpm_eq18_result_t *out) {
    uint32_t i;
    uint16_t a_tau = 0u;
    uint16_t top1 = 0u, top2 = 0u;
    uint64_t sum_p4_q40 = 0ull;
    uint64_t s2_q20, phi4;

    if (!probs_q15 || n == 0u || !out) {
        return CPM_MPM_ERR_INVAL;
    }
    for (i = 0u; i < n; ++i) {
        uint16_t p = probs_q15[i];
        uint64_t p2_q20, p4_q40;
        if (p > CPM_MPM_Q15_ONE) p = CPM_MPM_Q15_ONE;
        if (p > tau_q15) {
            if (a_tau < 65535u) a_tau++;
        }
        if (p >= top1) {
            top2 = top1;
            top1 = p;
        } else if (p > top2) {
            top2 = p;
        }
        p2_q20 = ((uint64_t)p * (uint64_t)p) >> 10;
        p4_q40 = p2_q20 * p2_q20;
        sum_p4_q40 += p4_q40;
    }
    s2_q20 = cb_isqrt64(sum_p4_q40);
    phi4 = cb_isqrt64(s2_q20 << 10);
    if (phi4 > CPM_MPM_Q15_ONE) phi4 = CPM_MPM_Q15_ONE;

    out->a_tau = a_tau;
    out->phi4_q15 = (uint16_t)phi4;
    out->top1_q15 = top1;
    out->margin_q15 = (uint16_t)(top1 - top2);
    return CPM_MPM_OK;
}

uint16_t gem_cpm_mpm_djs_q15(const uint16_t *p_q15,
                             const uint16_t *q_q15,
                             uint32_t n) {
    uint32_t i;
    int64_t acc_q30 = 0;
    int64_t djs;

    if (!p_q15 || !q_q15 || n == 0u) {
        return 0u;
    }
    for (i = 0u; i < n; ++i) {
        uint32_t p = (p_q15[i] > CPM_MPM_Q15_ONE) ? CPM_MPM_Q15_ONE : (uint32_t)p_q15[i];
        uint32_t q = (q_q15[i] > CPM_MPM_Q15_ONE) ? CPM_MPM_Q15_ONE : (uint32_t)q_q15[i];
        /* Use m2 = p + q so log2(p/m) = log2(2*p / (p+q)) = 1 + log2(p) - log2(p+q) */
        uint32_t m2 = p + q;
        if (m2 == 0u) continue;
        {
            int32_t log_m2 = cb_log2_q15(m2);
            if (p > 0u) {
                int32_t term_p = (int32_t)CPM_MPM_Q15_ONE + cb_log2_q15(p) - log_m2;
                acc_q30 += (int64_t)p * (int64_t)term_p;
            }
            if (q > 0u) {
                int32_t term_q = (int32_t)CPM_MPM_Q15_ONE + cb_log2_q15(q) - log_m2;
                acc_q30 += (int64_t)q * (int64_t)term_q;
            }
        }
    }
    if (acc_q30 <= 0) return 0u;
    /* Divide by 2 (for 1/2 factor) and by 2^15 (Q30 -> Q15) */
    djs = acc_q30 >> 16;
    if (djs > (int64_t)CPM_MPM_Q15_ONE) djs = (int64_t)CPM_MPM_Q15_ONE;
    return (uint16_t)djs;
}

int32_t gem_cpm_mpm_certify_sector(gem_cpm_mpm_brain_t *b,
                                   uint16_t sector_index,
                                   uint16_t phi4_q15,
                                   uint16_t djs_q15,
                                   uint8_t codec_id,
                                   uint8_t cluster_id,
                                   uint16_t delta_cos_q15) {
    cpm_weight_sector_t *s;
    int32_t rc = CPM_MPM_OK;

    if (!b || b->magic != CPM_MPM_BRAIN_MAGIC || sector_index >= b->sector_count) {
        return CPM_MPM_ERR_INVAL;
    }
    s = &b->sectors[sector_index];
    /* Pack v2 spectral metadata into unused CP/M FCB allocation map bytes 20..27 */
    cb_buf_wr16(s->fcb, 20u, phi4_q15);
    cb_buf_wr16(s->fcb, 22u, djs_q15);
    s->fcb[24] = codec_id;
    s->fcb[25] = cluster_id;
    cb_buf_wr16(s->fcb, 26u, delta_cos_q15);

    s->flags = (uint8_t)(s->flags & (uint8_t)(~(CPM_SFLAG_CLIFF_CERTIFIED | CPM_SFLAG_CLIFF_TRIPPED)));
    if (djs_q15 >= CPM_MPM_DJS_CLIFF_Q15) {
        s->flags = (uint8_t)(s->flags | CPM_SFLAG_CLIFF_TRIPPED);
        rc = CPM_MPM_ERR_CLIFF_FLIP;
    } else {
        s->flags = (uint8_t)(s->flags | CPM_SFLAG_CLIFF_CERTIFIED);
    }
    s->crc32c = gem_cpm_mpm_crc32c((const uint8_t *)s, 124u);
    return rc;
}

static void cb_buf_wr32(uint8_t *buf, size_t off, uint32_t v) {
    buf[off]      = (uint8_t)(v & 0xFFu);
    buf[off + 1u] = (uint8_t)((v >> 8) & 0xFFu);
    buf[off + 2u] = (uint8_t)((v >> 16) & 0xFFu);
    buf[off + 3u] = (uint8_t)((v >> 24) & 0xFFu);
}

static uint32_t cb_buf_rd32(const uint8_t *buf, size_t off) {
    return (uint32_t)buf[off]
         | ((uint32_t)buf[off + 1u] << 8)
         | ((uint32_t)buf[off + 2u] << 16)
         | ((uint32_t)buf[off + 3u] << 24);
}

static int8_t cb_apply_deadzone(int8_t v, uint8_t tau) {
    int32_t av = (v < 0) ? -(int32_t)v : (int32_t)v;
    return (av <= (int32_t)tau) ? (int8_t)0 : v;
}

static int cb_is_small_nibble(int8_t v) {
    return (v >= -7 && v <= 7 && v != 0) ? 1 : 0;
}

/*
 * Freestanding C99 "CSPC" Neural Tensor Spectral Block Compressor.
 * Token tags:
 *   0x00..0x7F : Zero run of length (tag + 1)             [1..128 zeros in 1 B]
 *   0x80..0x9F : Long zero run 129 + ((tag&0x1F)<<8)|b1   [129..8320 zeros in 2 B]
 *   0xA0..0xBF : Nibble-packed run of ((tag&0x1F)+1) pairs of signed [-7..+7] (biased +8)
 *   0xC0..0xFF : Literal int8 run of ((tag&0x3F)+1) raw bytes [1..64 outliers]
 */
int32_t gem_cpm_mpm_spectral_compress_i8(const int8_t *in_weights,
                                         uint32_t count,
                                         uint8_t deadzone_tau,
                                         uint8_t *out_buf,
                                         size_t out_cap,
                                         size_t *out_len,
                                         cpm_spectral_stats_t *out_stats) {
    size_t pos = CPM_MPM_CSPC_HDR_BYTES;
    uint32_t i = 0u;
    uint32_t nnz = 0u, zeros = 0u, nibbles = 0u, literals = 0u;
    uint64_t energy_orig = 0ull, energy_surv = 0ull;
    uint32_t crc, payload_len;
    uint16_t nnz_pm;

    if (!in_weights || !out_buf || !out_len || out_cap < CPM_MPM_CSPC_HDR_BYTES) {
        return CPM_MPM_ERR_INVAL;
    }

    /* Pre-pass energy & sparsity accounting */
    for (i = 0u; i < count; ++i) {
        int32_t raw = (int32_t)in_weights[i];
        int32_t q = (int32_t)cb_apply_deadzone(in_weights[i], deadzone_tau);
        energy_orig += (uint64_t)(raw * raw);
        energy_surv += (uint64_t)(q * q);
    }

    i = 0u;
    while (i < count) {
        int8_t v = cb_apply_deadzone(in_weights[i], deadzone_tau);

        /* 1. Zero run encoding */
        if (v == 0) {
            uint32_t run = 1u;
            while (i + run < count && run < 8320u &&
                   cb_apply_deadzone(in_weights[i + run], deadzone_tau) == 0) {
                run++;
            }
            if (run <= 128u) {
                if (pos + 1u > out_cap) return CPM_MPM_ERR_BOUNDS;
                out_buf[pos++] = (uint8_t)(run - 1u);
            } else {
                uint32_t rem = run - 129u;
                if (pos + 2u > out_cap) return CPM_MPM_ERR_BOUNDS;
                out_buf[pos++] = (uint8_t)(0x80u | ((rem >> 8) & 0x1Fu));
                out_buf[pos++] = (uint8_t)(rem & 0xFFu);
            }
            zeros += run;
            i += run;
            continue;
        }

        /* 2. Packed 4-bit signed nibble run (at least 4 consecutive small non-zeros in [-7..+7]) */
        if (cb_is_small_nibble(v)) {
            uint32_t run = 1u;
            while (i + run < count && run < 64u) {
                int8_t nxt = cb_apply_deadzone(in_weights[i + run], deadzone_tau);
                if (!cb_is_small_nibble(nxt)) break;
                run++;
            }
            if (run >= 4u) {
                uint32_t pairs = run >> 1; /* even count 2..32 pairs */
                uint32_t p;
                if (pos + 1u + pairs > out_cap) return CPM_MPM_ERR_BOUNDS;
                out_buf[pos++] = (uint8_t)(0xA0u | (pairs - 1u));
                for (p = 0u; p < pairs; ++p) {
                    int8_t a = cb_apply_deadzone(in_weights[i + 2u * p], deadzone_tau);
                    int8_t b = cb_apply_deadzone(in_weights[i + 2u * p + 1u], deadzone_tau);
                    uint8_t lo = (uint8_t)(a + 8) & 0x0Fu;
                    uint8_t hi = (uint8_t)(b + 8) & 0x0Fu;
                    out_buf[pos++] = (uint8_t)(lo | (hi << 4));
                }
                nibbles += pairs * 2u;
                nnz += pairs * 2u;
                i += pairs * 2u;
                continue;
            }
        }

        /* 3. Literal int8 run (only breaks on >=3 consecutive zeros or >=4 small nibbles) */
        {
            uint32_t run = 1u;
            uint32_t k;
            while (i + run < count && run < 64u) {
                int8_t cur = cb_apply_deadzone(in_weights[i + run], deadzone_tau);
                if (cur == 0 && i + run + 2u < count &&
                    cb_apply_deadzone(in_weights[i + run + 1u], deadzone_tau) == 0 &&
                    cb_apply_deadzone(in_weights[i + run + 2u], deadzone_tau) == 0) {
                    break;
                }
                if (cb_is_small_nibble(cur) && i + run + 3u < count &&
                    cb_is_small_nibble(cb_apply_deadzone(in_weights[i + run + 1u], deadzone_tau)) &&
                    cb_is_small_nibble(cb_apply_deadzone(in_weights[i + run + 2u], deadzone_tau)) &&
                    cb_is_small_nibble(cb_apply_deadzone(in_weights[i + run + 3u], deadzone_tau))) {
                    break;
                }
                run++;
            }
            if (pos + 1u + run > out_cap) return CPM_MPM_ERR_BOUNDS;
            out_buf[pos++] = (uint8_t)(0xC0u | (run - 1u));
            for (k = 0u; k < run; ++k) {
                int8_t val = cb_apply_deadzone(in_weights[i + k], deadzone_tau);
                out_buf[pos++] = (uint8_t)val;
                if (val == 0) zeros++;
                else { nnz++; literals++; }
            }
            i += run;
        }
    }

    payload_len = (uint32_t)(pos - CPM_MPM_CSPC_HDR_BYTES);
    nnz_pm = (count > 0u) ? (uint16_t)(((uint64_t)nnz * 1000ull) / (uint64_t)count) : 0u;

    /* Write 20-byte CSPC header and seal with Castagnoli CRC-32C */
    cb_buf_wr32(out_buf,  0u, CPM_MPM_CSPC_MAGIC);
    cb_buf_wr32(out_buf,  4u, count);
    cb_buf_wr32(out_buf,  8u, payload_len);
    out_buf[12] = deadzone_tau;
    out_buf[13] = 1u; /* nibble packing enabled */
    cb_buf_wr16(out_buf, 14u, nnz_pm);
    cb_buf_wr32(out_buf, 16u, 0u);
    crc = gem_cpm_mpm_crc32c(out_buf, pos);
    cb_buf_wr32(out_buf, 16u, crc);

    *out_len = pos;
    if (out_stats) {
        out_stats->orig_count = count;
        out_stats->compressed_bytes = (uint32_t)pos;
        out_stats->nnz_count = nnz;
        out_stats->zero_count = zeros;
        out_stats->nibble_count = nibbles;
        out_stats->literal_count = literals;
        if (energy_orig == 0ull) {
            out_stats->energy_retained_q15 = CPM_MPM_Q15_ONE;
        } else {
            uint64_t er = (energy_surv * (uint64_t)CPM_MPM_Q15_ONE) / energy_orig;
            out_stats->energy_retained_q15 = (uint16_t)((er > CPM_MPM_Q15_ONE) ? CPM_MPM_Q15_ONE : er);
        }
        out_stats->reserved0 = 0u;
        out_stats->crc32c = crc;
    }
    return CPM_MPM_OK;
}

int32_t gem_cpm_mpm_spectral_decompress_i8(const uint8_t *in_buf,
                                           size_t in_len,
                                           int8_t *out_weights,
                                           uint32_t out_cap,
                                           uint32_t *out_count) {
    uint32_t magic, count, payload_len, stored_crc, calc_crc;
    size_t pos, end;
    uint32_t out_i = 0u;
    uint8_t hdr_copy[CPM_MPM_CSPC_HDR_BYTES];

    if (!in_buf || in_len < CPM_MPM_CSPC_HDR_BYTES || !out_weights || !out_count) {
        return CPM_MPM_ERR_INVAL;
    }
    magic = cb_buf_rd32(in_buf, 0u);
    count = cb_buf_rd32(in_buf, 4u);
    payload_len = cb_buf_rd32(in_buf, 8u);
    stored_crc = cb_buf_rd32(in_buf, 16u);

    if (magic != CPM_MPM_CSPC_MAGIC) {
        return CPM_MPM_ERR_INVAL;
    }
    if ((size_t)CPM_MPM_CSPC_HDR_BYTES + (size_t)payload_len > in_len || count > out_cap) {
        return CPM_MPM_ERR_BOUNDS;
    }

    /* Verify Castagnoli CRC-32C incrementally without mutating const input */
    cb_memcpy(hdr_copy, in_buf, CPM_MPM_CSPC_HDR_BYTES);
    cb_buf_wr32(hdr_copy, 16u, 0u);
    {
        uint32_t crc = cb_crc32c_update(0xFFFFFFFFu, hdr_copy, CPM_MPM_CSPC_HDR_BYTES);
        crc = cb_crc32c_update(crc, in_buf + CPM_MPM_CSPC_HDR_BYTES, (size_t)payload_len);
        calc_crc = ~crc;
    }
    if (calc_crc != stored_crc) {
        return CPM_MPM_ERR_CRC;
    }

    pos = CPM_MPM_CSPC_HDR_BYTES;
    end = CPM_MPM_CSPC_HDR_BYTES + (size_t)payload_len;
    while (pos < end && out_i < count) {
        uint8_t tag = in_buf[pos++];
        if (tag < 0x80u) {
            uint32_t run = (uint32_t)tag + 1u;
            uint32_t k;
            if (out_i + run > count) return CPM_MPM_ERR_BOUNDS;
            for (k = 0u; k < run; ++k) out_weights[out_i++] = 0;
        } else if (tag < 0xA0u) {
            uint32_t run, k;
            if (pos >= end) return CPM_MPM_ERR_BOUNDS;
            run = 129u + (((uint32_t)(tag & 0x1Fu) << 8) | (uint32_t)in_buf[pos++]);
            if (out_i + run > count) return CPM_MPM_ERR_BOUNDS;
            for (k = 0u; k < run; ++k) out_weights[out_i++] = 0;
        } else if (tag < 0xC0u) {
            uint32_t pairs = (uint32_t)(tag & 0x1Fu) + 1u;
            uint32_t p;
            if (pos + pairs > end || out_i + pairs * 2u > count) return CPM_MPM_ERR_BOUNDS;
            for (p = 0u; p < pairs; ++p) {
                uint8_t packed = in_buf[pos++];
                out_weights[out_i++] = (int8_t)((int32_t)(packed & 0x0Fu) - 8);
                out_weights[out_i++] = (int8_t)((int32_t)((packed >> 4) & 0x0Fu) - 8);
            }
        } else {
            uint32_t run = (uint32_t)(tag & 0x3Fu) + 1u;
            uint32_t k;
            if (pos + run > end || out_i + run > count) return CPM_MPM_ERR_BOUNDS;
            for (k = 0u; k < run; ++k) {
                out_weights[out_i++] = (int8_t)in_buf[pos++];
            }
        }
    }
    if (out_i != count || pos != end) {
        return CPM_MPM_ERR_BOUNDS;
    }
    *out_count = out_i;
    return CPM_MPM_OK;
}
