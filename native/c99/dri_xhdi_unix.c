#include "dri_xhdi_unix.h"

static void xu_zero(void *ptr, size_t n) {
    uint8_t *p = (uint8_t *)ptr;
    size_t i;
    for (i = 0u; i < n; ++i) p[i] = 0u;
}

static void xu_strcpy(char *dst, size_t cap, const char *src) {
    size_t i = 0u;
    if (!dst || cap == 0u) return;
    if (src) {
        while (i + 1u < cap && src[i] != '\0') {
            dst[i] = src[i];
            i++;
        }
    }
    dst[i] = '\0';
}

static char xu_toupper(char c) {
    if (c >= 'a' && c <= 'z') return (char)(c - 'a' + 'A');
    return c;
}

static int32_t xu_streq(const char *a, const char *b) {
    size_t i = 0u;
    if (!a || !b) return 0;
    while (a[i] != '\0' && b[i] != '\0') {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return (a[i] == b[i]) ? 1 : 0;
}

static int32_t xu_is_alnum(char c) {
    return ((c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) ? 1 : 0;
}

static size_t xu_append_str(char *dst, size_t cap, size_t pos, const char *src) {
    size_t i = 0u;
    while (src && src[i] != '\0' && pos + 1u < cap) {
        dst[pos++] = src[i++];
    }
    if (cap > 0u) dst[pos] = '\0';
    return pos;
}

static size_t xu_append_u32(char *dst, size_t cap, size_t pos, uint32_t v) {
    char tmp[12];
    size_t n = 0u;
    if (v == 0u) {
        if (pos + 1u < cap) dst[pos++] = '0';
        if (cap > 0u) dst[pos] = '\0';
        return pos;
    }
    while (v > 0u && n < sizeof(tmp)) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    while (n > 0u && pos + 1u < cap) {
        dst[pos++] = tmp[--n];
    }
    if (cap > 0u) dst[pos] = '\0';
    return pos;
}

/* =========================================================================
 * XHDI 1.10 Engine
 * ========================================================================= */

size_t dri_xhdi_ctx_size(void) {
    return sizeof(dri_xhdi_ctx_t);
}

int32_t dri_xhdi_init(dri_xhdi_ctx_t *ctx) {
    if (!ctx) return DRI_XH_ERROR;
    xu_zero(ctx, sizeof(*ctx));
    ctx->magic_prefix = DRI_XHDI_MAGIC;
    ctx->version      = DRI_XHDI_VERSION_110;
    ctx->ahdi_version = 0x0400u;
    ctx->max_ipl      = 5u;
    ctx->next_key     = 0x1001u;
    xu_strcpy(ctx->driver_name, sizeof(ctx->driver_name), "DRI-XHDI");
    xu_strcpy(ctx->driver_ver,  sizeof(ctx->driver_ver),  "1.10");
    xu_strcpy(ctx->company,     sizeof(ctx->company),     "Nuclide");
    ctx->advisory_only               = 1u;
    ctx->clinical_action_authorized  = 0u;
    ctx->cure_claim                  = 0u;
    ctx->wet_lab_validation_required = 1u;
    ctx->sentience_claimed           = 0u;
    ctx->zoe_clone_claimed           = 0u;
    ctx->l5_agi_qualified            = 0u;
    return DRI_XH_OK;
}

static int32_t find_target(const dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor) {
    uint32_t i;
    for (i = 0u; i < DRI_XH_MAX_TARGETS; ++i) {
        if (ctx->targets[i].active &&
            ctx->targets[i].major == major &&
            ctx->targets[i].minor == minor) {
            return (int32_t)i;
        }
    }
    return -1;
}

int32_t dri_xhdi_add_target(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                            uint32_t blocksize, uint32_t blocks, uint32_t flags,
                            const char *product_name) {
    uint32_t i;
    if (!ctx || blocksize == 0u) return DRI_XH_ERROR;
    if (find_target(ctx, major, minor) >= 0) return DRI_XH_EACCDN;
    for (i = 0u; i < DRI_XH_MAX_TARGETS; ++i) {
        if (!ctx->targets[i].active) {
            ctx->targets[i].active       = 1u;
            ctx->targets[i].major        = major;
            ctx->targets[i].minor        = minor;
            ctx->targets[i].blocksize    = blocksize;
            ctx->targets[i].blocks       = blocks;
            ctx->targets[i].device_flags = flags & (~DRI_XH_TARGET_RESERVED);
            xu_strcpy(ctx->targets[i].product_name, sizeof(ctx->targets[i].product_name),
                      product_name ? product_name : "ATARI-DISK");
            return DRI_XH_OK;
        }
    }
    return DRI_XH_ERROR;
}

int32_t dri_xhdi_add_dev(dri_xhdi_ctx_t *ctx, uint16_t bios_dev, uint16_t major, uint16_t minor,
                         uint32_t start_sector, uint32_t blocks, const char partid[4]) {
    uint32_t i;
    if (!ctx || bios_dev >= 32u) return DRI_XH_EDRIVE;
    for (i = 0u; i < DRI_XH_MAX_DEVS; ++i) {
        if (!ctx->devs[i].active) {
            ctx->devs[i].active       = 1u;
            ctx->devs[i].bios_dev     = bios_dev;
            ctx->devs[i].major        = major;
            ctx->devs[i].minor        = minor;
            ctx->devs[i].start_sector = start_sector;
            ctx->devs[i].blocks       = blocks;
            ctx->devs[i].recsiz       = 512u;
            ctx->devs[i].clsiz        = 2u;
            if (partid) {
                ctx->devs[i].partid[0] = partid[0];
                ctx->devs[i].partid[1] = partid[1];
                ctx->devs[i].partid[2] = partid[2];
                ctx->devs[i].partid[3] = '\0';
            }
            return DRI_XH_OK;
        }
    }
    return DRI_XH_ERROR;
}

uint16_t dri_xhdi_get_version(const dri_xhdi_ctx_t *ctx) {
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return 0u;
    return ctx->version;
}

uint32_t dri_xhdi_drv_map(const dri_xhdi_ctx_t *ctx) {
    uint32_t i, mask = 0u;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return 0u;
    for (i = 0u; i < DRI_XH_MAX_DEVS; ++i) {
        if (ctx->devs[i].active && ctx->devs[i].bios_dev < 32u) {
            mask |= (1u << ctx->devs[i].bios_dev);
        }
    }
    return mask;
}

/* Always NULL-checks every optional output pointer per xhdispec.eng */
int32_t dri_xhdi_inq_target2(const dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                             uint32_t *out_blocksize, uint32_t *out_flags,
                             char *out_product, uint16_t str_len) {
    int32_t slot;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if (out_blocksize) *out_blocksize = ctx->targets[slot].blocksize;
    if (out_flags) {
        uint32_t fl = ctx->targets[slot].device_flags;
        if (ctx->targets[slot].reserved) fl |= DRI_XH_TARGET_RESERVED;
        *out_flags = fl;
    }
    if (out_product && str_len > 0u) {
        xu_strcpy(out_product, str_len, ctx->targets[slot].product_name);
    }
    return DRI_XH_OK;
}

int32_t dri_xhdi_reserve(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                         uint16_t do_reserve, uint16_t key) {
    int32_t slot;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if (do_reserve) {
        if (ctx->targets[slot].reserved) return DRI_XH_EACCDN;
        ctx->targets[slot].reserved    = 1u;
        ctx->targets[slot].reserve_key = ctx->next_key++;
        if (ctx->next_key == 0u) ctx->next_key = 1u;
        return (int32_t)ctx->targets[slot].reserve_key;
    }
    if (!ctx->targets[slot].reserved) return DRI_XH_OK;
    if (ctx->targets[slot].reserve_key != key) return DRI_XH_EACCDN;
    ctx->targets[slot].reserved    = 0u;
    ctx->targets[slot].reserve_key = 0u;
    return DRI_XH_OK;
}

static int32_t check_reserve_key(const dri_xhdi_target_t *t, uint16_t key) {
    if (t->reserved && t->reserve_key != key) return DRI_XH_EACCDN;
    return DRI_XH_OK;
}

int32_t dri_xhdi_lock(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                      uint16_t do_lock, uint16_t key) {
    int32_t slot, rc;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if ((ctx->targets[slot].device_flags & DRI_XH_TARGET_LOCKABLE) == 0u) return DRI_XH_EINVFN;
    rc = check_reserve_key(&ctx->targets[slot], key);
    if (rc != DRI_XH_OK) return rc;
    ctx->targets[slot].locked = do_lock ? 1u : 0u;
    return DRI_XH_OK;
}

int32_t dri_xhdi_stop(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                      uint16_t do_stop, uint16_t key) {
    int32_t slot, rc;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if ((ctx->targets[slot].device_flags & DRI_XH_TARGET_STOPPABLE) == 0u) return DRI_XH_EINVFN;
    rc = check_reserve_key(&ctx->targets[slot], key);
    if (rc != DRI_XH_OK) return rc;
    ctx->targets[slot].stopped = do_stop ? 1u : 0u;
    return DRI_XH_OK;
}

int32_t dri_xhdi_eject(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                       uint16_t do_eject, uint16_t key) {
    int32_t slot, rc;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if ((ctx->targets[slot].device_flags & DRI_XH_TARGET_EJECTABLE) == 0u) return DRI_XH_EINVFN;
    if (do_eject && ctx->targets[slot].locked) return DRI_XH_EACCDN;
    rc = check_reserve_key(&ctx->targets[slot], key);
    if (rc != DRI_XH_OK) return rc;
    return DRI_XH_OK;
}

int32_t dri_xhdi_inq_dev2(const dri_xhdi_ctx_t *ctx, uint16_t bios_dev,
                          uint16_t *out_major, uint16_t *out_minor,
                          uint32_t *out_start, uint32_t *out_blocks, char out_partid[4]) {
    uint32_t i;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    for (i = 0u; i < DRI_XH_MAX_DEVS; ++i) {
        if (ctx->devs[i].active && ctx->devs[i].bios_dev == bios_dev) {
            if (out_major)  *out_major  = ctx->devs[i].major;
            if (out_minor)  *out_minor  = ctx->devs[i].minor;
            if (out_start)  *out_start  = ctx->devs[i].inaccessible ? 0xFFFFFFFFu : ctx->devs[i].start_sector;
            if (out_blocks) *out_blocks = ctx->devs[i].blocks;
            if (out_partid) {
                out_partid[0] = ctx->devs[i].partid[0];
                out_partid[1] = ctx->devs[i].partid[1];
                out_partid[2] = ctx->devs[i].partid[2];
                out_partid[3] = '\0';
            }
            return ctx->devs[i].inaccessible ? DRI_XH_EDRVNR : DRI_XH_OK;
        }
    }
    return DRI_XH_EDRIVE;
}

/* Opcode 9: XHNewCookie (German xhdispec.txt tail-chaining without moving cookie ptr) */
int32_t dri_xhdi_new_cookie(dri_xhdi_ctx_t *ctx, uint32_t new_cookie) {
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC || new_cookie == 0u) return DRI_XH_EINVFN;
    if (ctx->chain_count >= DRI_XH_MAX_CHAIN) return DRI_XH_ERROR;
    ctx->chained_cookies[ctx->chain_count++] = new_cookie;
    return DRI_XH_OK;
}

int32_t dri_xhdi_read_write(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                            uint16_t rwflag, uint32_t recno, uint16_t count) {
    int32_t slot;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    /* Auto-restart stopped drive on access per xhdispec.eng */
    if (ctx->targets[slot].stopped) ctx->targets[slot].stopped = 0u;
    if ((uint64_t)recno + (uint64_t)count > (uint64_t)ctx->targets[slot].blocks) {
        return DRI_XH_ERROR;
    }
    if ((rwflag & 1u) != 0u) ctx->rw_writes += count;
    else                     ctx->rw_reads  += count;
    return DRI_XH_OK;
}

int32_t dri_xhdi_get_capacity(const dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                              uint32_t *out_blocks, uint32_t *out_blocksize) {
    int32_t slot;
    if (!ctx || ctx->magic_prefix != DRI_XHDI_MAGIC) return DRI_XH_EINVFN;
    slot = find_target(ctx, major, minor);
    if (slot < 0) return DRI_XH_EUNDEV;
    if (out_blocks)    *out_blocks    = ctx->targets[slot].blocks;
    if (out_blocksize) *out_blocksize = ctx->targets[slot].blocksize;
    return DRI_XH_OK;
}

/* Client-side XHMakeName matching xhdi.c */
int32_t dri_xhdi_make_name(uint16_t major, uint16_t minor, uint32_t start_sector,
                           char *out_name, size_t cap) {
    size_t pos = 0u;
    if (!out_name || cap < 16u) return DRI_XH_ERROR;
    out_name[0] = '\0';
    if (major <= 7u) {
        pos = xu_append_str(out_name, cap, pos, "ACSI.");
        pos = xu_append_u32(out_name, cap, pos, major);
        pos = xu_append_str(out_name, cap, pos, ".");
        pos = xu_append_u32(out_name, cap, pos, minor);
    } else if (major <= 15u) {
        pos = xu_append_str(out_name, cap, pos, "SCSI.");
        pos = xu_append_u32(out_name, cap, pos, (uint32_t)(major - 8u));
        pos = xu_append_str(out_name, cap, pos, ".");
        pos = xu_append_u32(out_name, cap, pos, minor);
    } else if (major <= 17u) {
        pos = xu_append_str(out_name, cap, pos, "IDE.");
        pos = xu_append_u32(out_name, cap, pos, (uint32_t)(major - 16u));
    } else if (major == 64u) {
        pos = xu_append_str(out_name, cap, pos, "FD.");
        pos = xu_append_u32(out_name, cap, pos, minor);
    } else {
        pos = xu_append_str(out_name, cap, pos, "XHDI.");
        pos = xu_append_u32(out_name, cap, pos, major);
        pos = xu_append_str(out_name, cap, pos, ".");
        pos = xu_append_u32(out_name, cap, pos, minor);
    }
    pos = xu_append_str(out_name, cap, pos, ".");
    xu_append_u32(out_name, cap, pos, start_sector);
    return DRI_XH_OK;
}

/* Exact XHDI 1.10 priority-ordered IDE error bit -> SCSI ASC error mapping */
int32_t dri_xhdi_map_ide_error(uint8_t err_reg) {
    if (err_reg == 0u) return DRI_XH_OK;
    if (err_reg & 0x02u) return -206; /* bit 1: Track 0 -> $06 */
    if (err_reg & 0x01u) return -219; /* bit 0: DAM -> $13 */
    if (err_reg & 0x10u) return -218; /* bit 4: ID-Field -> $12 */
    if (err_reg & 0x80u) return -216; /* bit 7: Bad block -> $10 */
    if (err_reg & 0x40u) return -217; /* bit 6: Uncorrectable -> $11 */
    if (err_reg & 0x04u) return -232; /* bit 2: Aborted -> $20 */
    if (err_reg & 0x20u) return -240; /* bit 5: Media Change -> $28 */
    if (err_reg & 0x08u) return -290; /* bit 3: MC requested -> $5A */
    return -456 - (int32_t)err_reg;
}

/* =========================================================================
 * UNIXMODE Extended Filename Standard (unixmode.doc, Feb 1994)
 * ========================================================================= */

int32_t dri_unixmode_parse_env(dri_unixmode_t *um, const char *env_val) {
    size_t i = 0u;
    if (!um) return DRI_XH_ERROR;
    xu_zero(um, sizeof(*um));
    if (!env_val) return DRI_XH_OK;

    while (env_val[i] != '\0') {
        char c = env_val[i++];
        switch (c) {
            case '/': um->flags |= DRI_UM_SLASH; break;
            case '-': break; /* guaranteed no-op */
            case '.':
                if (env_val[i] != '\0' && !xu_is_alnum(env_val[i])) {
                    um->flags   |= DRI_UM_DOTMAP;
                    um->dot_char = env_val[i++];
                }
                break;
            case 'd': um->flags |= DRI_UM_DEVDIR; break;
            case 'r':
                if (env_val[i] != '\0') {
                    um->flags     |= DRI_UM_ROOTDRV;
                    um->root_drive = xu_toupper(env_val[i++]);
                }
                break;
            case 'L': um->flags |= DRI_UM_SYMLINKS; break;
            case 'A': um->flags |= DRI_UM_AUTOALIAS; break;
            case 'H': um->flags |= DRI_UM_HIDE_DIR; break;
            case 'c': um->flags |= DRI_UM_CASE_SENS; break;
            case 'u': um->flags |= DRI_UM_UNLIMITED; break;
            case 'b': um->flags |= DRI_UM_BINARY; break;
            case 'x': um->flags |= DRI_UM_EXEC_SNIFF; break;
            default:  break; /* unrecognized chars silently ignored per spec */
        }
    }
    return DRI_XH_OK;
}

int32_t dri_unixmode_add_dir_entry(dri_unixmode_t *um, const char *line) {
    size_t i = 0u, n = 0u, d = 0u;
    dri_um_link_t *lk;
    if (!um || !line || um->link_count >= DRI_UM_MAX_LINKS) return DRI_XH_ERROR;
    lk = &um->links[um->link_count];
    xu_zero(lk, sizeof(*lk));
    while (line[i] != '\0' && line[i] != '\t' && line[i] != '\r' && line[i] != '\n') {
        if (n + 1u < sizeof(lk->user_name)) lk->user_name[n++] = line[i];
        i++;
    }
    if (line[i] != '\t' || n == 0u) return DRI_XH_ERROR;
    i++;
    while (line[i] != '\0' && line[i] != '\t' && line[i] != '\r' && line[i] != '\n') {
        if (d + 1u < sizeof(lk->dest_path)) lk->dest_path[d++] = line[i];
        i++;
    }
    if (d == 0u) return DRI_XH_ERROR;
    if (line[i] == '\t') {
        i++;
        while (line[i] != '\0' && line[i] != '\r' && line[i] != '\n') {
            if (line[i] == 'A') lk->is_auto = 1u;
            i++;
        }
    }
    lk->active = 1u;
    um->link_count++;
    return DRI_XH_OK;
}

/* Map single filename component minimizing 8+3 truncation per unixmode.doc .<c> rules */
static size_t map_um_component(const dri_unixmode_t *um, const char *comp, size_t clen,
                               char *out, size_t cap, size_t pos) {
    size_t i;
    int32_t chosen_dot = -1;

    /* Preserve '.' and '..' verbatim */
    if ((clen == 1u && comp[0] == '.') || (clen == 2u && comp[0] == '.' && comp[1] == '.')) {
        for (i = 0u; i < clen && pos + 1u < cap; ++i) out[pos++] = comp[i];
        out[pos] = '\0';
        return pos;
    }

    if ((um->flags & DRI_UM_UNLIMITED) == 0u) {
        /* Choose rightmost dot within [1..min(8,clen-1)] where tail <= 3, else rightmost dot > 0 */
        int32_t best_loss = 9999;
        for (i = 1u; i < clen; ++i) {
            if (comp[i] == '.') {
                size_t head_len = i;
                size_t tail_len = clen - i - 1u;
                int32_t loss = (head_len > 8u ? (int32_t)(head_len - 8u) : 0) +
                               (tail_len > 3u ? (int32_t)(tail_len - 3u) : 0);
                if (loss < best_loss) {
                    best_loss  = loss;
                    chosen_dot = (int32_t)i;
                }
            }
        }
    }

    {
        size_t head_emitted = 0u, tail_emitted = 0u;
        int32_t in_tail = 0;
        for (i = 0u; i < clen && pos + 1u < cap; ++i) {
            char c = comp[i];
            if ((int32_t)i == chosen_dot) {
                out[pos++] = '.';
                in_tail = 1;
                continue;
            }
            if (c == '.' && (um->flags & DRI_UM_DOTMAP) != 0u) {
                c = um->dot_char;
            }
            if ((um->flags & DRI_UM_CASE_SENS) == 0u) {
                c = xu_toupper(c);
            }
            if ((um->flags & DRI_UM_UNLIMITED) == 0u) {
                if (!in_tail) {
                    if (head_emitted >= 8u) continue;
                    head_emitted++;
                } else {
                    if (tail_emitted >= 3u) continue;
                    tail_emitted++;
                }
            }
            out[pos++] = c;
        }
    }
    if (cap > 0u) out[pos] = '\0';
    return pos;
}

int32_t dri_unixmode_to_gemdos(const dri_unixmode_t *um, const char *unix_path,
                               char *out_gemdos, size_t cap) {
    size_t i = 0u, pos = 0u;
    if (!um || !unix_path || !out_gemdos || cap < 8u) return DRI_XH_ERROR;
    out_gemdos[0] = '\0';

    /* 1. Pseudo-device /dev/ mapping when 'd' enabled */
    if ((um->flags & DRI_UM_DEVDIR) != 0u) {
        if (xu_streq(unix_path, "/dev/console") || xu_streq(unix_path, "\\dev\\console")) {
            xu_strcpy(out_gemdos, cap, "CON:");
            return DRI_XH_OK;
        }
        if (xu_streq(unix_path, "/dev/tty1") || xu_streq(unix_path, "\\dev\\tty1")) {
            xu_strcpy(out_gemdos, cap, "AUX:");
            return DRI_XH_OK;
        }
        if (xu_streq(unix_path, "/dev/lp") || xu_streq(unix_path, "\\dev\\lp")) {
            xu_strcpy(out_gemdos, cap, "PRN:");
            return DRI_XH_OK;
        }
    }

    /* 2. .dir symlink lookup when 'L' enabled */
    if ((um->flags & DRI_UM_SYMLINKS) != 0u) {
        uint8_t k;
        for (k = 0u; k < um->link_count; ++k) {
            if (um->links[k].active && xu_streq(um->links[k].user_name, unix_path)) {
                unix_path = um->links[k].dest_path;
                break;
            }
        }
    }

    /* 3. Drive prefix or default root drive 'r<c>' */
    if (unix_path[0] != '\0' && unix_path[1] == ':') {
        if (pos + 2u < cap) {
            out_gemdos[pos++] = xu_toupper(unix_path[0]);
            out_gemdos[pos++] = ':';
        }
        i = 2u;
    } else if ((unix_path[0] == '\\' || ((um->flags & DRI_UM_SLASH) && unix_path[0] == '/')) &&
               (um->flags & DRI_UM_ROOTDRV) != 0u) {
        if (pos + 2u < cap) {
            out_gemdos[pos++] = um->root_drive;
            out_gemdos[pos++] = ':';
        }
    }

    /* 4. Component-by-component translation */
    while (unix_path[i] != '\0' && pos + 1u < cap) {
        if (unix_path[i] == '\\' || ((um->flags & DRI_UM_SLASH) && unix_path[i] == '/')) {
            out_gemdos[pos++] = '\\';
            i++;
            continue;
        }
        {
            size_t start = i;
            while (unix_path[i] != '\0' && unix_path[i] != '\\' &&
                   !((um->flags & DRI_UM_SLASH) && unix_path[i] == '/')) {
                i++;
            }
            pos = map_um_component(um, unix_path + start, i - start, out_gemdos, cap, pos);
        }
    }
    out_gemdos[pos] = '\0';
    return DRI_XH_OK;
}

/* =========================================================================
 * DESKTOP.INF Parser & Reverse-Order Matcher (desktop.doc + more.dsk)
 * ========================================================================= */

static int32_t hex_nibble(char c) {
    if (c >= '0' && c <= '9') return (int32_t)(c - '0');
    if (c >= 'A' && c <= 'F') return (int32_t)(c - 'A' + 10);
    if (c >= 'a' && c <= 'f') return (int32_t)(c - 'a' + 10);
    return -1;
}

static uint8_t parse_hex2(const char *s, size_t *io_pos, size_t end) {
    int32_t hi, lo;
    while (*io_pos < end && s[*io_pos] == ' ') (*io_pos)++;
    if (*io_pos + 1u >= end) return 0u;
    hi = hex_nibble(s[*io_pos]);
    lo = hex_nibble(s[*io_pos + 1u]);
    if (hi < 0 || lo < 0) return 0u;
    *io_pos += 2u;
    return (uint8_t)((hi << 4) | lo);
}

static void parse_at_field(const char *s, size_t *io_pos, size_t end, char *dst, size_t cap) {
    size_t n = 0u;
    while (*io_pos < end && s[*io_pos] == ' ') (*io_pos)++;
    while (*io_pos < end && s[*io_pos] != '@' && s[*io_pos] != '\r' && s[*io_pos] != '\n') {
        if (n + 1u < cap) dst[n++] = s[*io_pos];
        (*io_pos)++;
    }
    if (*io_pos < end && s[*io_pos] == '@') (*io_pos)++;
    if (cap > 0u) dst[n] = '\0';
}

int32_t dri_dinf_parse(dri_dinf_t *dinf, const char *text, size_t len) {
    size_t p = 0u;
    if (!dinf || !text) return DRI_XH_ERROR;
    xu_zero(dinf, sizeof(*dinf));
    dinf->active_win_index = -1;

    while (p < len) {
        size_t line_start = p;
        size_t line_end;
        while (p < len && text[p] != '\n') p++;
        line_end = p;
        if (p < len && text[p] == '\n') p++;
        if (line_end > line_start && text[line_end - 1u] == '\r') line_end--;
        if (line_end - line_start < 2u || text[line_start] != '#') continue;

        {
            char tag = text[line_start + 1u];
            size_t cur = line_start + 2u;
            if (tag == 'E') {
                dinf->pref_byte             = parse_hex2(text, &cur, line_end);
                dinf->res_byte              = parse_hex2(text, &cur, line_end);
                dinf->text_view             = (dinf->pref_byte & 0x80u) ? 1u : 0u;
                dinf->sort_mode             = (uint8_t)((dinf->pref_byte >> 5) & 0x03u);
                dinf->confirm_delete        = (dinf->pref_byte & 0x10u) ? 1u : 0u;
                dinf->confirm_copy          = (dinf->pref_byte & 0x08u) ? 1u : 0u;
                dinf->dclick_rate           = (uint8_t)(dinf->pref_byte & 0x07u);
                dinf->mouse_disabled_hazard = (dinf->dclick_rate >= 5u) ? 1u : 0u;
            } else if (tag == 'W' && dinf->win_count < DRI_DINF_MAX_WINS) {
                dri_dinf_win_t *w = &dinf->wins[dinf->win_count];
                w->hs        = parse_hex2(text, &cur, line_end);
                w->vs        = parse_hex2(text, &cur, line_end);
                w->x         = parse_hex2(text, &cur, line_end);
                w->y         = parse_hex2(text, &cur, line_end);
                w->w         = parse_hex2(text, &cur, line_end);
                w->h         = parse_hex2(text, &cur, line_end);
                w->open_flag = parse_hex2(text, &cur, line_end);
                parse_at_field(text, &cur, line_end, w->path, sizeof(w->path));
                if (w->open_flag != 0x00u && w->open_flag != 0xFFu && w->path[0] != '\0') {
                    dinf->active_win_index = (int16_t)dinf->win_count; /* Bottom-most open is top */
                }
                dinf->win_count++;
            } else if ((tag == 'F' || tag == 'D' || tag == 'G' || tag == 'P') &&
                       dinf->rule_count < DRI_DINF_MAX_RULES) {
                dri_dinf_rule_t *r = &dinf->rules[dinf->rule_count++];
                r->tag   = tag;
                r->icon1 = parse_hex2(text, &cur, line_end);
                r->icon2 = parse_hex2(text, &cur, line_end);
                parse_at_field(text, &cur, line_end, r->app, sizeof(r->app));
                parse_at_field(text, &cur, line_end, r->mask, sizeof(r->mask));
            }
        }
    }
    return DRI_XH_OK;
}

static int32_t wildcard_match_ci(const char *pat, const char *str) {
    size_t pi = 0u, si = 0u;
    int32_t star_p = -1, star_s = 0;
    if (!pat || !str || pat[0] == '\0') return 0;
    while (str[si] != '\0') {
        if (pat[pi] == '?' || xu_toupper(pat[pi]) == xu_toupper(str[si])) {
            pi++;
            si++;
        } else if (pat[pi] == '*') {
            star_p = (int32_t)pi++;
            star_s = (int32_t)si;
        } else if (star_p >= 0) {
            pi = (size_t)(star_p + 1);
            si = (size_t)(++star_s);
        } else {
            return 0;
        }
    }
    while (pat[pi] == '*') pi++;
    return (pat[pi] == '\0') ? 1 : 0;
}

/* Reverse-order (bottom-to-top) matching engine per more.dsk */
int32_t dri_dinf_match_file(const dri_dinf_t *dinf, const char *filename,
                            int16_t *out_rule_idx, char *out_app, size_t app_cap) {
    int32_t i;
    if (!dinf || !filename || !out_rule_idx) return DRI_XH_ERROR;
    *out_rule_idx = -1;
    if (out_app && app_cap > 0u) out_app[0] = '\0';

    for (i = (int32_t)dinf->rule_count - 1; i >= 0; --i) {
        const dri_dinf_rule_t *r = &dinf->rules[i];
        if (r->mask[0] != '\0' && wildcard_match_ci(r->mask, filename)) {
            *out_rule_idx = (int16_t)i;
            if (out_app && app_cap > 0u) {
                xu_strcpy(out_app, app_cap, r->app[0] ? r->app : "SHOW_PRINT_CANCEL");
            }
            return DRI_XH_OK;
        }
        if (r->app[0] != '\0' && wildcard_match_ci(r->app, filename)) {
            *out_rule_idx = (int16_t)i;
            if (out_app && app_cap > 0u) xu_strcpy(out_app, app_cap, filename);
            return DRI_XH_OK;
        }
    }
    return DRI_XH_EUNDEV;
}
