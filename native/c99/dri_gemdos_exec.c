#include "dri_gemdos_exec.h"

/* Compile-time verification of exact 256-byte BASEPAGE and 44-byte DTA sizes */
typedef char dri_assert_basepage_256[(sizeof(dri_basepage_t) == 256u) ? 1 : -1];
typedef char dri_assert_dta_44[(sizeof(dri_dta_t) == 44u) ? 1 : -1];

static void gd_zero(void *ptr, size_t n) {
    uint8_t *p = (uint8_t *)ptr;
    size_t i;
    for (i = 0u; i < n; ++i) p[i] = 0u;
}

static void gd_copy(uint8_t *dst, const uint8_t *src, size_t n) {
    size_t i;
    for (i = 0u; i < n; ++i) dst[i] = src[i];
}

static uint32_t gd_strlen(const char *s, uint32_t cap) {
    uint32_t n = 0u;
    if (!s) return 0u;
    while (n < cap && s[n] != '\0') n++;
    return n;
}

static uint16_t rd_be16(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | (uint16_t)p[1]);
}

static uint32_t rd_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8)  | (uint32_t)p[3];
}

static void wr_be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)((v >> 24) & 0xFFu);
    p[1] = (uint8_t)((v >> 16) & 0xFFu);
    p[2] = (uint8_t)((v >> 8)  & 0xFFu);
    p[3] = (uint8_t)(v & 0xFFu);
}

size_t dri_gemdos_ctx_size(void) {
    return sizeof(dri_gemdos_ctx_t);
}

int32_t dri_gemdos_init(dri_gemdos_ctx_t *ctx, uint32_t tpa_bytes) {
    uint32_t i;
    if (!ctx || tpa_bytes < 8192u) return DRI_GD_ERANGE;
    gd_zero(ctx, sizeof(*ctx));
    ctx->tpa_total            = tpa_bytes;
    ctx->tpa_cursor           = 0x00010000u;
    ctx->sversion             = 0x1300u; /* GEMDOS 0.19 byte-reversed */
    ctx->cur_pid              = 1u;
    ctx->cur_drv              = 2u;      /* C: */
    ctx->drv_mask             = 0x00000007u; /* A, B, C */
    ctx->sysbase              = 0x00FC0000u;
    ctx->strict_20block_limit = 1u;

    /* Standard handles 0..5 open at boot */
    for (i = 0u; i < DRI_GEMDOS_MAX_HANDLES; ++i) {
        if (i < 6u) {
            ctx->handle_open[i] = 1u;
            ctx->handle_map[i]  = (int16_t)i;
        } else {
            ctx->handle_open[i] = 0u;
            ctx->handle_map[i]  = -1;
        }
    }

    /* Seed PID 1 (Root Desktop / Shell) */
    ctx->procs[0].active      = 1u;
    ctx->procs[0].state       = 2u;
    ctx->procs[0].pid         = 1u;
    ctx->procs[0].parent_pid  = 0u;
    ctx->procs[0].bp.p_lowtpa = 0x00008000u;
    ctx->procs[0].bp.p_hitpa  = 0x00008000u + 4096u;
    ctx->procs[0].bp.p_dta    = 0x00008000u + 0x80u;
    ctx->procs[0].bp.p_curdrv = (uint8_t)ctx->cur_drv;
    for (i = 0u; i < 6u; ++i) ctx->procs[0].bp.p_uft[i] = (int8_t)i;

    ctx->advisory_only               = 1u;
    ctx->clinical_action_authorized  = 0u;
    ctx->cure_claim                  = 0u;
    ctx->wet_lab_validation_required = 1u;
    ctx->sentience_claimed           = 0u;
    ctx->zoe_clone_claimed           = 0u;
    ctx->l5_agi_qualified            = 0u;
    return DRI_GD_E_OK;
}

uint32_t dri_gemdos_free_bytes(const dri_gemdos_ctx_t *ctx) {
    uint32_t i, used = 0u;
    if (!ctx) return 0u;
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (ctx->blocks[i].active) used += ctx->blocks[i].size;
    }
    if (used >= ctx->tpa_total) return 0u;
    return ctx->tpa_total - used;
}

uint32_t dri_gemdos_owner_block_count(const dri_gemdos_ctx_t *ctx, uint16_t owner_pid) {
    uint32_t i, cnt = 0u;
    if (!ctx) return 0u;
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (ctx->blocks[i].active && ctx->blocks[i].owner_pid == owner_pid) cnt++;
    }
    return cnt;
}

int32_t dri_gemdos_malloc(dri_gemdos_ctx_t *ctx, uint16_t owner_pid, int32_t amount,
                          uint32_t *out_addr) {
    uint32_t i, req, free_b;
    int32_t  slot = -1;
    if (!ctx || !out_addr) return DRI_GD_ERANGE;
    free_b = dri_gemdos_free_bytes(ctx);
    if (amount == -1) {
        *out_addr = free_b;
        return DRI_GD_E_OK;
    }
    if (amount <= 0) return DRI_GD_ENSMEM;
    req = (uint32_t)amount;
    if ((req & 1u) != 0u) req++; /* 68000 even word alignment */
    if (req > free_b) return DRI_GD_ENSMEM;

    /* Enforce TOS 20-block Malloc fragment limit */
    if (ctx->strict_20block_limit &&
        dri_gemdos_owner_block_count(ctx, owner_pid) >= DRI_GEMDOS_MAX_BLOCKS) {
        return DRI_GD_ENSMEM;
    }
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (!ctx->blocks[i].active) {
            slot = (int32_t)i;
            break;
        }
    }
    if (slot < 0) return DRI_GD_ENSMEM;

    ctx->blocks[slot].active    = 1u;
    ctx->blocks[slot].is_ttram  = 0u;
    ctx->blocks[slot].owner_pid = owner_pid;
    ctx->blocks[slot].base      = ctx->tpa_cursor;
    ctx->blocks[slot].size      = req;
    ctx->tpa_cursor            += req;
    *out_addr                   = ctx->blocks[slot].base;
    return DRI_GD_E_OK;
}

int32_t dri_gemdos_mfree(dri_gemdos_ctx_t *ctx, uint32_t addr) {
    uint32_t i;
    if (!ctx || addr == 0u) return DRI_GD_EIMBA;
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (ctx->blocks[i].active && ctx->blocks[i].base == addr) {
            ctx->blocks[i].active = 0u;
            ctx->blocks[i].size   = 0u;
            return DRI_GD_E_OK;
        }
    }
    return DRI_GD_EIMBA;
}

int32_t dri_gemdos_mshrink(dri_gemdos_ctx_t *ctx, uint16_t zero_pad, uint32_t addr, uint32_t new_size) {
    uint32_t i;
    if (!ctx || zero_pad != 0u || addr == 0u) return DRI_GD_EIMBA;
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (ctx->blocks[i].active && ctx->blocks[i].base == addr) {
            if (new_size > ctx->blocks[i].size) return DRI_GD_EGSBF; /* shrink-only! */
            ctx->blocks[i].size = new_size;
            return DRI_GD_E_OK;
        }
    }
    return DRI_GD_EIMBA;
}

int32_t dri_gemdos_fdup(dri_gemdos_ctx_t *ctx, int16_t stdh, int16_t *out_nonstd) {
    uint32_t i;
    if (!ctx || !out_nonstd || stdh < 0 || stdh >= 6) return DRI_GD_EIHNDL;
    for (i = 6u; i < DRI_GEMDOS_MAX_HANDLES; ++i) {
        if (!ctx->handle_open[i]) {
            ctx->handle_open[i] = 1u;
            ctx->handle_map[i]  = ctx->handle_map[stdh];
            *out_nonstd         = (int16_t)i;
            return DRI_GD_E_OK;
        }
    }
    return DRI_GD_ENHNDL;
}

int32_t dri_gemdos_fforce(dri_gemdos_ctx_t *ctx, int16_t stdh, int16_t nonstdh) {
    if (!ctx || stdh < 0 || stdh >= 6) return DRI_GD_EIHNDL;
    if (nonstdh < 6 || nonstdh >= (int16_t)DRI_GEMDOS_MAX_HANDLES || !ctx->handle_open[nonstdh]) {
        return DRI_GD_EIHNDL;
    }
    ctx->handle_map[stdh] = ctx->handle_map[nonstdh];
    return DRI_GD_E_OK;
}

static int32_t find_proc_slot(const dri_gemdos_ctx_t *ctx, uint16_t pid) {
    uint32_t i;
    for (i = 0u; i < DRI_GEMDOS_MAX_PROCS; ++i) {
        if (ctx->procs[i].active && ctx->procs[i].pid == pid) return (int32_t)i;
    }
    return -1;
}

int32_t dri_gemdos_pexec(dri_gemdos_ctx_t *ctx, uint16_t mode,
                         const char *path, const uint8_t *cmdlin, const uint8_t *env,
                         uint16_t existing_pid, uint16_t *out_pid) {
    uint32_t i, tpa_addr = 0u, env_addr = 0u, free_b;
    int32_t  slot = -1;
    uint16_t new_pid, owner;
    int32_t  rc;

    if (!ctx || !out_pid) return DRI_GD_ERANGE;

    /* Modes 4 (GO) & 6 (GO_FREE, GEMDOS 0.15) execute existing basepage */
    if (mode == DRI_PE_GO || mode == DRI_PE_GO_FREE) {
        slot = find_proc_slot(ctx, existing_pid);
        if (slot < 0) return DRI_GD_EIMBA;
        ctx->procs[slot].state = 2u;
        ctx->cur_pid           = existing_pid;
        *out_pid               = existing_pid;
        if (mode == DRI_PE_GO_FREE) {
            /* Transfer TPA & env ownership to child so Pterm frees them */
            for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
                if (ctx->blocks[i].active &&
                    (ctx->blocks[i].base == ctx->procs[slot].bp.p_lowtpa ||
                     ctx->blocks[i].base == ctx->procs[slot].bp.p_env)) {
                    ctx->blocks[i].owner_pid = existing_pid;
                }
            }
        }
        return DRI_GD_E_OK;
    }

    if (mode != DRI_PE_LOADGO && mode != DRI_PE_LOAD && mode != DRI_PE_BASEPAGE) {
        return DRI_GD_EINVFN;
    }
    if ((mode == DRI_PE_LOADGO || mode == DRI_PE_LOAD) && (!path || path[0] == '\0')) {
        return DRI_GD_EFILNF;
    }

    /* Low-memory Pexec bug guard (pexeccbk.txt) */
    free_b = dri_gemdos_free_bytes(ctx);
    if (free_b < DRI_GEMDOS_LOWRAM_FLOOR) return DRI_GD_ENSMEM;

    for (i = 0u; i < DRI_GEMDOS_MAX_PROCS; ++i) {
        if (!ctx->procs[i].active) {
            slot = (int32_t)i;
            break;
        }
    }
    if (slot < 0) return DRI_GD_ENSMEM;

    new_pid = (uint16_t)(slot + 1u);
    /* Mode 0: blocks owned by child; Modes 3 & 5: blocks owned by parent (pexeccbk.txt) */
    owner = (mode == DRI_PE_LOADGO) ? new_pid : ctx->cur_pid;

    rc = dri_gemdos_malloc(ctx, owner, 512, &env_addr);
    if (rc != DRI_GD_E_OK) return rc;
    rc = dri_gemdos_malloc(ctx, owner, 2048, &tpa_addr);
    if (rc != DRI_GD_E_OK) {
        dri_gemdos_mfree(ctx, env_addr);
        return rc;
    }

    gd_zero(&ctx->procs[slot], sizeof(ctx->procs[slot]));
    ctx->procs[slot].active      = 1u;
    ctx->procs[slot].state       = (mode == DRI_PE_LOADGO) ? 2u : 1u;
    ctx->procs[slot].pid         = new_pid;
    ctx->procs[slot].parent_pid  = ctx->cur_pid;
    ctx->procs[slot].bp.p_lowtpa = tpa_addr;
    ctx->procs[slot].bp.p_hitpa  = tpa_addr + 2048u;
    ctx->procs[slot].bp.p_tbase  = (mode == DRI_PE_BASEPAGE) ? 0u : (tpa_addr + 0x100u);
    ctx->procs[slot].bp.p_dta    = tpa_addr + 0x80u; /* Default DTA at basepage + 0x80 */
    ctx->procs[slot].bp.p_parent = ctx->cur_pid;
    ctx->procs[slot].bp.p_env    = env_addr;
    ctx->procs[slot].bp.p_curdrv = (uint8_t)ctx->cur_drv;
    for (i = 0u; i < 6u; ++i) ctx->procs[slot].bp.p_uft[i] = (int8_t)ctx->handle_map[i];

    /* Copy command tail preserving 0x7F ARGV sentinel or clamping to 125 bytes */
    if (cmdlin) {
        uint8_t len_b = cmdlin[0];
        if (len_b == DRI_ARGV_SENTINEL) {
            ctx->procs[slot].bp.p_cmdlin[0] = DRI_ARGV_SENTINEL;
            for (i = 1u; i < 127u && cmdlin[i] != 0u; ++i) {
                ctx->procs[slot].bp.p_cmdlin[i] = cmdlin[i];
            }
            ctx->procs[slot].bp.p_cmdlin[i] = 0u;
        } else {
            uint8_t lim = (len_b > DRI_GEMDOS_MAX_CMDLIN) ? (uint8_t)DRI_GEMDOS_MAX_CMDLIN : len_b;
            ctx->procs[slot].bp.p_cmdlin[0] = lim;
            for (i = 1u; i <= (uint32_t)lim && cmdlin[i] != 0u; ++i) {
                ctx->procs[slot].bp.p_cmdlin[i] = cmdlin[i];
            }
            ctx->procs[slot].bp.p_cmdlin[i] = 0u;
        }
    }
    (void)env;
    if (mode == DRI_PE_LOADGO) ctx->cur_pid = new_pid;
    *out_pid = new_pid;
    return DRI_GD_E_OK;
}

int32_t dri_gemdos_pterm(dri_gemdos_ctx_t *ctx, uint16_t pid, uint16_t exit_code) {
    int32_t  slot;
    uint32_t i;
    if (!ctx) return DRI_GD_ERANGE;
    slot = find_proc_slot(ctx, pid);
    if (slot < 0) return DRI_GD_EIMBA;

    /* Free all blocks owned by terminating child */
    for (i = 0u; i < DRI_GEMDOS_MAX_BLOCKS; ++i) {
        if (ctx->blocks[i].active && ctx->blocks[i].owner_pid == pid) {
            ctx->blocks[i].active = 0u;
            ctx->blocks[i].size   = 0u;
        }
    }
    ctx->procs[slot].exit_code = exit_code;
    ctx->procs[slot].state     = 4u;
    ctx->procs[slot].active    = 0u;
    if (ctx->cur_pid == pid && ctx->procs[slot].parent_pid != 0u) {
        ctx->cur_pid = ctx->procs[slot].parent_pid;
    }
    return DRI_GD_E_OK;
}

int32_t dri_gemdos_ptermres(dri_gemdos_ctx_t *ctx, uint16_t pid, uint32_t keep_bytes, uint16_t exit_code) {
    int32_t slot;
    if (!ctx) return DRI_GD_ERANGE;
    slot = find_proc_slot(ctx, pid);
    if (slot < 0) return DRI_GD_EIMBA;
    ctx->procs[slot].keep_bytes = keep_bytes;
    ctx->procs[slot].exit_code  = exit_code;
    ctx->procs[slot].state      = 3u; /* Resident TSR; blocks preserved */
    if (ctx->cur_pid == pid && ctx->procs[slot].parent_pid != 0u) {
        ctx->cur_pid = ctx->procs[slot].parent_pid;
    }
    return DRI_GD_E_OK;
}

/* Pack ARGV= environment and 0x7F command tail per argv/argv.txt (1990) */
int32_t dri_argv_pack(const char *child_name, const char *const *argv, uint16_t argc,
                      const char *const *base_env, uint16_t env_count,
                      uint8_t out_tail[128], uint8_t *out_env, uint32_t env_cap,
                      uint32_t *out_env_len) {
    uint32_t pos = 0u, tpos = 1u;
    uint16_t i;
    const char *hdr = "ARGV=";

    if (!child_name || !out_tail || !out_env || !out_env_len || env_cap < 16u) {
        return DRI_GD_ERANGE;
    }
    gd_zero(out_tail, 128u);
    out_tail[0] = DRI_ARGV_SENTINEL;

    /* Copy existing env vars skipping any stale ARGV= */
    for (i = 0u; i < env_count; ++i) {
        const char *e = base_env ? base_env[i] : NULL;
        uint32_t len;
        if (!e || e[0] == '\0') continue;
        if (e[0] == 'A' && e[1] == 'R' && e[2] == 'G' && e[3] == 'V' && e[4] == '=') continue;
        len = gd_strlen(e, env_cap);
        if (pos + len + 2u >= env_cap) return DRI_GD_ENSMEM;
        gd_copy(out_env + pos, (const uint8_t *)e, len);
        pos += len;
        out_env[pos++] = 0u;
    }

    /* Append ARGV=\0 at end of environment */
    if (pos + 7u >= env_cap) return DRI_GD_ENSMEM;
    gd_copy(out_env + pos, (const uint8_t *)hdr, 5u);
    pos += 5u;
    out_env[pos++] = 0u;

    /* Append argv[0] = child_name */
    {
        uint32_t clen = gd_strlen(child_name, env_cap);
        if (pos + clen + 2u >= env_cap) return DRI_GD_ENSMEM;
        gd_copy(out_env + pos, (const uint8_t *)child_name, clen);
        pos += clen;
        out_env[pos++] = 0u;
    }

    /* Append argv[1..argc-1] to env and mirror space-separated into tail[1..126] */
    for (i = 0u; i < argc; ++i) {
        const char *a = argv ? argv[i] : NULL;
        uint32_t alen, j;
        if (!a) a = "";
        alen = gd_strlen(a, env_cap);
        if (pos + alen + 2u >= env_cap) return DRI_GD_ENSMEM;
        gd_copy(out_env + pos, (const uint8_t *)a, alen);
        pos += alen;
        out_env[pos++] = 0u;

        if (tpos < 126u) {
            if (i > 0u && tpos < 126u) out_tail[tpos++] = (uint8_t)' ';
            for (j = 0u; j < alen && tpos < 126u; ++j) {
                out_tail[tpos++] = (uint8_t)a[j];
            }
        }
    }
    out_tail[tpos] = 0u;
    out_env[pos++] = 0u; /* Final double-NUL terminator */
    if ((pos & 1u) != 0u && pos < env_cap) {
        out_env[pos++] = 0u; /* Even rounding per EXECV.C */
    }
    *out_env_len = pos;
    return DRI_GD_E_OK;
}

/* Parse ARGV= environment with 0x7F validation, in-place truncate & DTA-at-0x80 guard */
int32_t dri_argv_parse(const uint8_t tail[128], uint8_t *env_buf, uint32_t env_len,
                       uint32_t dta_addr, uint32_t basepage_addr,
                       uint32_t out_arg_offsets[], uint16_t max_args,
                       uint16_t *out_argc, uint8_t *out_used_argv, uint8_t *out_dta_hazard) {
    uint32_t pos = 0u;
    uint16_t argc = 0u;
    int32_t  found_argv = 0;

    if (!tail || !out_argc || !out_used_argv || !out_dta_hazard) return DRI_GD_ERANGE;
    *out_argc       = 0u;
    *out_used_argv  = 0u;
    *out_dta_hazard = (dta_addr == (basepage_addr + 0x80u)) ? 1u : 0u;

    /* Scan env_buf for ARGV= */
    if (env_buf && env_len >= 6u) {
        while (pos < env_len && env_buf[pos] != 0u) {
            if (pos + 5u <= env_len &&
                env_buf[pos] == 'A' && env_buf[pos + 1u] == 'R' &&
                env_buf[pos + 2u] == 'G' && env_buf[pos + 3u] == 'V' &&
                env_buf[pos + 4u] == '=') {
                uint32_t a_pos = pos;
                /* Advance past arbitrary value after ARGV= to first NUL */
                pos += 5u;
                while (pos < env_len && env_buf[pos] != 0u) pos++;
                /* Truncate environment in place by zeroing 'A' (ARGSTART.S) */
                env_buf[a_pos] = 0u;
                if (pos < env_len) pos++; /* skip NUL after ARGV=<val> */
                found_argv = 1;
                break;
            }
            while (pos < env_len && env_buf[pos] != 0u) pos++;
            if (pos < env_len) pos++;
        }
    }

    /* Validate tail[0] == 0x7F before trusting ARGV= */
    if (found_argv && tail[0] == DRI_ARGV_SENTINEL) {
        *out_used_argv = 1u;
        while (pos < env_len && env_buf[pos] != 0u) {
            if (out_arg_offsets && argc < max_args) {
                out_arg_offsets[argc] = pos;
            }
            argc++;
            while (pos < env_len && env_buf[pos] != 0u) pos++;
            if (pos < env_len) pos++;
        }
        *out_argc = argc;
        return DRI_GD_E_OK;
    }

    /* Fallback: parse tail[1..min(tail[0], 125)], strip Desktop <CR>, split on spaces */
    {
        uint32_t lim = tail[0];
        uint32_t idx = 1u;
        if (lim > DRI_GEMDOS_MAX_CMDLIN) lim = DRI_GEMDOS_MAX_CMDLIN;
        while (idx <= lim && tail[idx] != 0u && tail[idx] != '\r') {
            while (idx <= lim && tail[idx] == ' ') idx++;
            if (idx > lim || tail[idx] == 0u || tail[idx] == '\r') break;
            if (out_arg_offsets && argc < max_args) {
                out_arg_offsets[argc] = idx;
            }
            argc++;
            while (idx <= lim && tail[idx] != 0u && tail[idx] != '\r' && tail[idx] != ' ') idx++;
        }
        *out_argc = argc;
    }
    return DRI_GD_E_OK;
}

/* Parse 28-byte DRI 0x601A header + detect MWC l.out (0x07 0x01) vs 14B DRI symbols */
int32_t dri_prg_parse_header(const uint8_t *img, uint32_t img_len, dri_prg_hdr_t *out_hdr) {
    uint64_t end_off;
    if (!img || !out_hdr || img_len < 28u) return DRI_GD_EPLFMT;
    gd_zero(out_hdr, sizeof(*out_hdr));
    out_hdr->magic = rd_be16(img + 0u);
    if (out_hdr->magic != DRI_PRG_MAGIC) return DRI_GD_EPLFMT;

    out_hdr->tlen     = rd_be32(img + 2u);
    out_hdr->dlen     = rd_be32(img + 6u);
    out_hdr->blen     = rd_be32(img + 10u);
    out_hdr->slen     = rd_be32(img + 14u);
    out_hdr->res1     = rd_be32(img + 18u);
    out_hdr->prgflags = rd_be32(img + 22u);
    out_hdr->absflag  = rd_be16(img + 26u);

    end_off = 28u + (uint64_t)out_hdr->tlen + (uint64_t)out_hdr->dlen + (uint64_t)out_hdr->slen;
    if (end_off > (uint64_t)img_len) return DRI_GD_EPLFMT;
    out_hdr->reloc_offset = (uint32_t)end_off;

    if (out_hdr->slen > 0u) {
        uint32_t sym_off = 28u + out_hdr->tlen + out_hdr->dlen;
        if (out_hdr->slen >= 48u && img[sym_off] == 0x07u && img[sym_off + 1u] == 0x01u &&
            ((out_hdr->slen - 48u) % 22u) == 0u) {
            out_hdr->sym_format = 2u; /* MWC l.out */
            out_hdr->sym_count  = (uint16_t)((out_hdr->slen - 48u) / 22u);
        } else if ((out_hdr->slen % 14u) == 0u) {
            out_hdr->sym_format = 1u; /* DRI 14-byte */
            out_hdr->sym_count  = (uint16_t)(out_hdr->slen / 14u);
        }
    }
    return DRI_GD_E_OK;
}

/* Copy TEXT+DATA and apply TOS relocation stream (stops at 0x00, tolerates 0..1 pad byte) */
int32_t dri_prg_relocate(const uint8_t *img, uint32_t img_len, uint32_t text_base,
                         uint8_t *out_seg, uint32_t seg_cap, uint32_t *out_fixup_count) {
    dri_prg_hdr_t hdr;
    uint32_t seg_len, roff, cur_off, fixups = 0u, first_off;
    int32_t  rc;

    if (!img || !out_seg || !out_fixup_count) return DRI_GD_ERANGE;
    rc = dri_prg_parse_header(img, img_len, &hdr);
    if (rc != DRI_GD_E_OK) return rc;

    seg_len = hdr.tlen + hdr.dlen;
    if (seg_len > seg_cap) return DRI_GD_ENSMEM;
    gd_copy(out_seg, img + 28u, seg_len);
    *out_fixup_count = 0u;

    if (hdr.absflag != 0u || hdr.reloc_offset + 4u > img_len) {
        return DRI_GD_E_OK;
    }

    roff      = hdr.reloc_offset;
    first_off = rd_be32(img + roff);
    roff     += 4u;
    if (first_off == 0u) return DRI_GD_E_OK;

    cur_off = first_off;
    if ((cur_off & 1u) != 0u || cur_off + 4u > seg_len) return DRI_GD_EPLFMT;
    wr_be32(out_seg + cur_off, rd_be32(out_seg + cur_off) + text_base);
    fixups++;

    while (roff < img_len) {
        uint8_t b = img[roff++];
        if (b == 0x00u) break; /* Terminate immediately; ignore trailing alignment byte */
        if (b == 0x01u) {
            cur_off += 254u;
            continue;
        }
        if ((b & 1u) != 0u) return DRI_GD_EPLFMT; /* Odd delta reserved */
        cur_off += (uint32_t)b;
        if ((cur_off & 1u) != 0u || cur_off + 4u > seg_len) return DRI_GD_EPLFMT;
        wr_be32(out_seg + cur_off, rd_be32(out_seg + cur_off) + text_base);
        fixups++;
    }
    *out_fixup_count = fixups;
    return DRI_GD_E_OK;
}

uint32_t dri_bpb_cluster_to_lsn(const dri_bpb_t *bpb, uint16_t cluster) {
    if (!bpb || cluster < 2u) return 0u;
    return (uint32_t)(cluster - 2u) * (uint32_t)bpb->clsiz + (uint32_t)bpb->datrec;
}

uint16_t dri_bpb_first_fat_sector(const dri_bpb_t *bpb) {
    if (!bpb || bpb->fatrec < bpb->fsiz) return 0u;
    return (uint16_t)(bpb->fatrec - bpb->fsiz);
}

uint16_t dri_bpb_root_dir_sector(const dri_bpb_t *bpb) {
    if (!bpb) return 0u;
    return (uint16_t)(bpb->fatrec + bpb->fsiz);
}

int32_t dri_fat_is_eof(uint16_t entry, uint8_t is_fat16) {
    if (is_fat16) return (entry >= 0xFFF8u) ? 1 : 0;
    return ((entry & 0x0FFFu) >= 0x0FF8u) ? 1 : 0;
}

int32_t dri_vbi_install(dri_gemdos_ctx_t *ctx, uint32_t handler_addr, uint8_t *out_slot) {
    uint32_t i;
    if (!ctx || handler_addr == 0u || !out_slot) return DRI_GD_ERANGE;
    /* Commandment I: scan for empty 0L slot; never overwrite occupied slot */
    for (i = 0u; i < DRI_GEMDOS_VBI_SLOTS; ++i) {
        if (ctx->vbi_queue[i] == 0u) {
            ctx->vbi_queue[i] = handler_addr;
            *out_slot = (uint8_t)i;
            return DRI_GD_E_OK;
        }
    }
    return DRI_GD_ENSMEM;
}

int32_t dri_vbi_remove(dri_gemdos_ctx_t *ctx, uint32_t handler_addr) {
    uint32_t i;
    if (!ctx || handler_addr == 0u) return DRI_GD_ERANGE;
    for (i = 0u; i < DRI_GEMDOS_VBI_SLOTS; ++i) {
        if (ctx->vbi_queue[i] == handler_addr) {
            ctx->vbi_queue[i] = 0u;
            return DRI_GD_E_OK;
        }
    }
    return DRI_GD_EFILNF;
}

int32_t dri_cmdments_audit(const dri_gemdos_ctx_t *ctx, const uint32_t *xbra_ids, uint16_t xbra_count,
                           uint32_t trap13_target, uint32_t os_beg, uint32_t os_end,
                           dri_cmdments_report_t *out_rep) {
    uint16_t i, j;
    uint8_t  vbi_cnt = 0u;
    if (!ctx || !out_rep) return DRI_GD_ERANGE;
    gd_zero(out_rep, sizeof(*out_rep));

    out_rep->xbra_valid      = 1u;
    out_rep->no_duplicate_id = 1u;
    out_rep->no_self_loop    = 1u;
    out_rep->longframe_mode  = (ctx->longframe != 0u) ? 1u : 0u;

    for (i = 0u; i < xbra_count; ++i) {
        if (!xbra_ids || xbra_ids[i] == 0u) {
            out_rep->xbra_valid = 0u;
            out_rep->violations++;
            continue;
        }
        for (j = (uint16_t)(i + 1u); j < xbra_count; ++j) {
            if (xbra_ids[i] == xbra_ids[j]) {
                out_rep->no_duplicate_id = 0u;
                out_rep->violations++;
            }
        }
    }

    /* Commandment X: verify Setexc(0x101) target lies in OS ROM range [os_beg, os_end) */
    if (os_end > os_beg && trap13_target >= os_beg && trap13_target < os_end) {
        out_rep->trap13_guards_trap2 = 1u;
    } else {
        out_rep->trap13_guards_trap2 = 0u;
    }

    for (i = 0u; i < DRI_GEMDOS_VBI_SLOTS; ++i) {
        if (ctx->vbi_queue[i] != 0u) vbi_cnt++;
    }
    out_rep->vbi_slots_used = vbi_cnt;
    return DRI_GD_E_OK;
}
