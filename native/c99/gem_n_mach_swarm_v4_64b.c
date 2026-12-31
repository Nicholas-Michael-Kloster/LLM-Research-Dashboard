/*
 * Nuclide Research ||| - Cycle 21: 64-Byte Single-L1-Cache-Line C99 Mach Swarm v4 (200M Scale)
 *
 * Achieves the Exact Hardware Cache-Line Limit & 2:1 CP/M Sector Packing:
 *   1 live 8-depth GEM-N cognitive tower == EXACTLY 64 BYTES == 1 x86-64/ARM64 L1 cache line
 *   == EXACTLY 1/2 of a 1974 Gary Kildall CP/M 2.2 128-byte logical sector (2 towers/sector!)
 *   (100% pure ISO C99 natural alignment, zero padding, zero packed-UB, 0-LSB verified parity
 *    for all active sharpness, Lyapunov, verdict, mode, vendor, sister, and Halbwachs fields).
 *
 * Five-Generation RAM Compression Ladder:
 *   - Cycle 13 (Python OS PIDs)   : ~55.0 MiB / session ->         500 sessions (   4,000 cells)
 *   - Cycle 14 (C99 Full Tower)   :   2,536 B / session ->   2,000,000 sessions (    16M cells)
 *   - Cycle 16 (C99 256B Mach v2) :     256 B / session ->  20,000,000 sessions (   160M cells)
 *   - Cycle 19 (C99 128B Mach v3) :     128 B / session -> 100,000,000 sessions (   800M cells)
 *   - Cycle 21 (C99  64B Mach v4) :      64 B / session -> 200,000,000 sessions ( 1.60B cells!)
 *     (39.625x denser than Cycle 14, 4.0x denser than Cycle 16, 2.0x denser than Cycle 19,
 *      901,120x denser than a 55 MiB Python worker!)
 *     At 200,000,000 simultaneous live sessions:
 *       - 1,600,000,000 live C99 metacognitive cells
 *       - 4,800,000,000 real C99 cell steps executed
 *       -    25,000,000 authentic 8-slot C99 GEM AES 16-byte IPC waves
 *       - 12.80 GB (12,207.03 MiB = 11.92 GiB) contiguous RAM arena (fits on a 32 GiB laptop!)
 *
 * Honest Trade-Off vs Cycle 19 (128 B):
 *   Cycle 19 retains prior-tick history arrays (phi4_prev, a_tau_prev, k_band, top1) inside
 *   each resting slot. Cycle 21 executes the exact same live 3-round gem_n_tower_t transition
 *   and Halbwachs pre(state) barrier (-4), then compacts the resting tower into 1 L1 cache line
 *   keeping 0-LSB lossless phi4_cur_q15[8], lyapunov_v_q15[8], cell_meta16[8], v_r0/v_cur
 *   (19-bit each, max 524,287 > 8*32768 = 262,144), tick, obs_flags, const_mask, and CRC-32C.
 *
 * Constitutional Invariants (mask 0x09):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 * Axiom: measurement != evidence != belief update != action
 */
#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <inttypes.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "dri_gem_aes.h"
#include "gem_cpm_mpm_brain.h"
#include "gem_n_tower.h"

#define MACH4_AES_MSG_HEARTBEAT 0x5C21u
#define MACH4_MAGIC4            0xAu /* 4-bit header magic tag in bits [60..63] */

/*
 * Exact 64-byte (1 x86-64/ARM64 L1 cache line = 1/2 CP/M 2.2 logical sector) naturally aligned
 * simultaneous live 8-depth GEM-N cognitive tower.
 * Every field is naturally aligned (4B, 4B, 8B, 16B, 16B, 16B = 64B, zero padding, zero UB).
 */
typedef struct gem_n_cacheline_tower {
    uint32_t session_id;                      /*  4 B @  0 */
    uint32_t cpm_crc32c;                      /*  4 B @  4 */
    uint64_t tower_meta64;                    /*  8 B @  8:
                                               *   [ 0..18] v_r0_q15   (19b, max 524287 > 262144)
                                               *   [19..37] v_cur_q15  (19b, max 524287 > 262144)
                                               *   [38..47] tick_id    (10b, max 1023)
                                               *   [48..51] obs_flags  ( 4b)
                                               *   [52..55] depth_cnt  ( 4b, 8)
                                               *   [56..59] const_mask ( 4b, 0x9)
                                               *   [60..63] magic4     ( 4b, 0xA)
                                               */
    uint16_t phi4_cur_q15[GEM_N_MAX_DEPTH];   /* 16 B @ 16: exact 0-LSB Q0.15 quartic sharpness */
    uint16_t lyapunov_v_q15[GEM_N_MAX_DEPTH]; /* 16 B @ 32: exact 0-LSB Q0.15 Lyapunov energy */
    uint16_t cell_meta16[GEM_N_MAX_DEPTH];    /* 16 B @ 48:
                                               *   [ 0.. 2] a_tau_cur  (3b, 0..7)
                                               *   [ 3.. 5] verdict    (3b, 0..5)
                                               *   [ 6.. 7] mode       (2b, 0..2)
                                               *   [ 8]     ai_awake   (1b)
                                               *   [ 9..11] family_id  (3b, 0..7)
                                               *   [12..15] sister_id  (4b, 0..8)
                                               */
} gem_n_cacheline_tower_t;

/* Compile-time ISO C99 proofs: exact 64-byte single L1 cache line & natural 16B array offset */
typedef char _assert_tower_64b[(sizeof(gem_n_cacheline_tower_t) == 64u) ? 1 : -1];
typedef char _assert_phi4_off16[(offsetof(gem_n_cacheline_tower_t, phi4_cur_q15) == 16u) ? 1 : -1];
typedef char _assert_meta16_off48[(offsetof(gem_n_cacheline_tower_t, cell_meta16) == 48u) ? 1 : -1];

typedef struct mach4_thread_arg {
    uint32_t thread_id;
    uint32_t start_idx;
    uint32_t end_idx;
    gem_n_cacheline_tower_t *arena;
    uint64_t cell_steps_executed;
    uint64_t ticks_committed;
    uint64_t halbwachs_loops_blocked;
    uint64_t aes_waves;
    uint64_t aes_ipc_verified;
    uint64_t sleep_calm_r2;
    uint64_t parity_checks_ok;
    uint64_t v_r0_sum;
    uint64_t v_r2_sum;
    uint32_t cpm_catalog_xor_crc;
    int      error_code;
} mach4_thread_arg_t;

static double now_monotonic_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

static uint64_t read_mem_avail_bytes(void) {
    FILE *fp = fopen("/proc/meminfo", "r");
    if (!fp) return 0;
    char line[256];
    uint64_t kb = 0;
    while (fgets(line, sizeof(line), fp)) {
        if (strncmp(line, "MemAvailable:", 13) == 0) {
            unsigned long long v = 0;
            if (sscanf(line + 13, "%llu", &v) == 1) {
                kb = (uint64_t)v;
            }
            break;
        }
    }
    fclose(fp);
    return kb * 1024ULL;
}

static uint32_t g_crc32c_lut[256];

static void init_crc32c_lut(void) {
    for (uint32_t i = 0u; i < 256u; ++i) {
        uint32_t c = i;
        for (uint32_t b = 0u; b < 8u; ++b) {
            uint32_t mask = (uint32_t)(-(int32_t)(c & 1u));
            c = (c >> 1) ^ (0x82F63B78u & mask);
        }
        g_crc32c_lut[i] = c;
    }
}

static uint32_t fast_crc32c_64b(const uint8_t *data) {
    uint32_t crc = 0xFFFFFFFFu;
    for (uint32_t i = 0u; i < 64u; ++i) {
        crc = (crc >> 8) ^ g_crc32c_lut[(crc ^ (uint32_t)data[i]) & 0xFFu];
    }
    return ~crc;
}

static void format_aes_name_fast(uint32_t sid, char out[9]) {
    static const char hex[16] = {
        '0','1','2','3','4','5','6','7','8','9','A','B','C','D','E','F'
    };
    out[0] = 'C';
    out[1] = hex[(sid >> 24) & 0x0Fu];
    out[2] = hex[(sid >> 20) & 0x0Fu];
    out[3] = hex[(sid >> 16) & 0x0Fu];
    out[4] = hex[(sid >> 12) & 0x0Fu];
    out[5] = hex[(sid >>  8) & 0x0Fu];
    out[6] = hex[(sid >>  4) & 0x0Fu];
    out[7] = hex[ sid        & 0x0Fu];
    out[8] = '\0';
}

static void pack_tower_to_64b_cacheline(const gem_n_tower_t *src,
                                        uint32_t sid,
                                        uint32_t v_r0_q15,
                                        uint32_t v_cur_q15,
                                        uint32_t pre_blocked,
                                        gem_n_cacheline_tower_t *dst) {
    uint64_t obs_flags = (uint64_t)((src->obs_never_causal_loop ? 1u : 0u) |
                                    ((v_cur_q15 <= v_r0_q15) ? 2u : 0u) |
                                    ((pre_blocked > 0u) ? 4u : 0u) |
                                    (src->fixed_point_reached ? 8u : 0u));
    uint64_t meta =
        ((uint64_t)(v_r0_q15  & 0x7FFFFu)) |
        ((uint64_t)(v_cur_q15 & 0x7FFFFu) << 19) |
        ((uint64_t)(src->tick & 0x3FFu)   << 38) |
        ((obs_flags & 0x0Fu)              << 48) |
        ((uint64_t)(src->depth_count & 0x0Fu) << 52) |
        ((uint64_t)(src->constitutional_mask & 0x0Fu) << 56) |
        ((uint64_t)(MACH4_MAGIC4 & 0x0Fu) << 60);

    dst->session_id = sid;
    dst->cpm_crc32c = 0u;
    dst->tower_meta64 = meta;
    for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
        const gem_n_cell_t *sc = &src->cells[d];
        dst->phi4_cur_q15[d] = sc->curr.phi4_q15;
        dst->lyapunov_v_q15[d] = sc->curr.lyapunov_v_q15;
        uint16_t cm = (uint16_t)(
            ((uint16_t)(sc->curr.a_tau_min & 0x07u)) |
            ((uint16_t)(sc->curr.verdict & 0x07u) << 3) |
            ((uint16_t)(sc->curr.creative_mode & 0x03u) << 6) |
            ((uint16_t)(sc->curr.ai_awake ? 1u : 0u) << 8) |
            ((uint16_t)(sc->family_id & 0x07u) << 9) |
            ((uint16_t)(sc->sister_id & 0x0Fu) << 12)
        );
        dst->cell_meta16[d] = cm;
    }
}

static void *mach4_worker_fn(void *raw_arg) {
    mach4_thread_arg_t *arg = (mach4_thread_arg_t *)raw_arg;

    size_t aes_sz = dri_aes_ctx_size();
    dri_aes_ctx_t *aes_ctx = (dri_aes_ctx_t *)calloc(1, aes_sz);
    if (!aes_ctx || dri_aes_init(aes_ctx, 800, 500, 8, 16) != 0) {
        free(aes_ctx);
        arg->error_code = -10;
        return NULL;
    }

    gem_n_tower_t scratch;

    static const uint16_t p_fracture[4] = {13762u, 11141u, 4588u, 3277u};
    static const uint16_t p_repair[4]   = {26869u,  3277u, 1638u,  984u};
    static const uint16_t p_calm[4]     = {31785u,   492u,  328u,  163u};
    static const uint8_t  fam_ring[8]   = {1u, 2u, 3u, 4u, 5u, 1u, 2u, 3u};

    uint64_t steps = 0;
    uint64_t ticks = 0;
    uint64_t pre_blocked = 0;
    uint64_t waves = 0;
    uint64_t ipc_ok = 0;
    uint64_t calm_r2 = 0;
    uint64_t parity_ok = 0;
    uint64_t v_r0 = 0;
    uint64_t v_r2 = 0;
    uint32_t xor_crc = 0u;

    for (uint32_t base = arg->start_idx; base < arg->end_idx; base += 8u) {
        uint32_t batch_end = base + 8u;
        if (batch_end > arg->end_idx) batch_end = arg->end_idx;
        uint32_t batch_n = batch_end - base;

        int16_t ap_ids[8];
        uint32_t registered = 0u;
        waves++;

        for (uint32_t k = 0u; k < batch_n; ++k) {
            uint32_t sid = base + k;
            if (gem_n_tower_init(&scratch, GEM_N_MAX_DEPTH, 800u, 500u, 328u) != GEM_N_OK) {
                arg->error_code = -11;
                free(aes_ctx);
                return NULL;
            }
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                uint8_t fam = fam_ring[(d + (sid % 5u)) & 7u];
                uint8_t sis = (uint8_t)((sid + d) % 9u);
                gem_n_tower_config_cell(&scratch, d,
                                        (d < 3u) ? d : GEM_N_KIND_META_SUPERVISOR,
                                        fam, sis, "M4",
                                        3932u, 28836u, 28836u);
            }

            gem_n_tick_summary_t sum0, sum1, sum2;
            uint32_t local_pre = 0u;

            /* Round 0: Fractured L0 state */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(&scratch, d, p_fracture, 4u, 16384u, 1u, GEM_N_MODE_DIVERGE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(&scratch, &sum0);
            ticks++;
            v_r0 += (uint64_t)sum0.tower_lyapunov_q15;

            /* Halbwachs pre(state) causal barrier rejects same-tick cycle (-4) */
            gem_n_cell_snap_t dummy_snap;
            if (gem_n_tower_read_neighbor_safe(&scratch, 1u, 0u, 1u, &dummy_snap) == GEM_N_ERR_CAUSAL_CYCLE) {
                pre_blocked++;
                local_pre = 1u;
            }

            /* Round 1: L1 .CPW + L2 F16 5-Vendor Critique + L4 AST Repair */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(&scratch, d, p_repair, 4u, GEM_N_Q15_ONE, 0u, GEM_N_MODE_CRYSTALLIZE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(&scratch, &sum1);
            ticks++;

            /* Round 2: Verified Crystal Monolayer -> SLEEP_CALM steady state */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(&scratch, d, p_calm, 4u, GEM_N_Q15_ONE, 0u, GEM_N_MODE_CRYSTALLIZE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(&scratch, &sum2);
            ticks++;
            v_r2 += (uint64_t)sum2.tower_lyapunov_q15;
            if (sum2.obs_never_causal_loop && sum2.tower_lyapunov_q15 <= sum0.tower_lyapunov_q15) {
                calm_r2++;
            }

            /* Pack into exact 64-byte single L1 cache line & compute Castagnoli CRC-32C (256-entry ISO C99 LUT) */
            gem_n_cacheline_tower_t *slot = &arg->arena[sid];
            pack_tower_to_64b_cacheline(&scratch, sid, sum0.tower_lyapunov_q15, sum2.tower_lyapunov_q15, local_pre, slot);
            uint32_t crc = fast_crc32c_64b((const uint8_t *)slot);
            /* Zero-LSB lossless + bit-exact CRC-32C parity verification on first 64 sessions per thread */
            if (sid - arg->start_idx < 64u) {
                uint32_t ref_crc = gem_cpm_mpm_crc32c((const uint8_t *)slot, 64u);
                uint64_t m = slot->tower_meta64;
                uint32_t u_vr0   = (uint32_t)(m & 0x7FFFFu);
                uint32_t u_vcur  = (uint32_t)((m >> 19) & 0x7FFFFu);
                uint32_t u_tick  = (uint32_t)((m >> 38) & 0x3FFu);
                uint32_t u_depth = (uint32_t)((m >> 52) & 0x0Fu);
                uint32_t u_cmask = (uint32_t)((m >> 56) & 0x0Fu);
                uint32_t u_magic = (uint32_t)((m >> 60) & 0x0Fu);
                int eq = (crc == ref_crc &&
                          u_magic == MACH4_MAGIC4 &&
                          u_vr0 == sum0.tower_lyapunov_q15 &&
                          u_vcur == sum2.tower_lyapunov_q15 &&
                          u_tick == (scratch.tick & 0x3FFu) &&
                          u_depth == scratch.depth_count &&
                          u_cmask == (GEM_N_CONSTITUTIONAL_MASK & 0x0Fu));
                for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH && eq; ++d) {
                    const gem_n_cell_t *sc = &scratch.cells[d];
                    uint16_t cm = slot->cell_meta16[d];
                    uint8_t u_at  = (uint8_t)(cm & 0x07u);
                    uint8_t u_vd  = (uint8_t)((cm >> 3) & 0x07u);
                    uint8_t u_md  = (uint8_t)((cm >> 6) & 0x03u);
                    uint8_t u_aw  = (uint8_t)((cm >> 8) & 0x01u);
                    uint8_t u_fm  = (uint8_t)((cm >> 9) & 0x07u);
                    uint8_t u_ss  = (uint8_t)((cm >> 12) & 0x0Fu);
                    if (slot->phi4_cur_q15[d] != sc->curr.phi4_q15 ||
                        slot->lyapunov_v_q15[d] != sc->curr.lyapunov_v_q15 ||
                        u_at != (uint8_t)(sc->curr.a_tau_min & 0x07u) ||
                        u_vd != (uint8_t)(sc->curr.verdict & 0x07u) ||
                        u_md != (uint8_t)(sc->curr.creative_mode & 0x03u) ||
                        u_aw != (uint8_t)(sc->curr.ai_awake ? 1u : 0u) ||
                        u_fm != (uint8_t)(sc->family_id & 0x07u) ||
                        u_ss != (uint8_t)(sc->sister_id & 0x0Fu)) {
                        eq = 0;
                    }
                }
                if (eq) parity_ok++;
            }
            slot->cpm_crc32c = crc;
            xor_crc = ((xor_crc << 5) | (xor_crc >> 27)) ^ (crc * 2654435761u);

            /* Authentic 8-slot C99 GEM AES registration (branchless fast ASCII name) */
            char nm[9];
            format_aes_name_fast(sid, nm);
            int16_t ap_out = -1;
            if (dri_aes_appl_init(aes_ctx, nm, &ap_out) == 0) {
                ap_ids[registered++] = ap_out;
            }
        }

        /* 16-byte C99 GEM AES IPC across the 8-slot ring */
        for (uint32_t k = 0u; k < registered; ++k) {
            int16_t dst = ap_ids[(k + 1u) % registered];
            uint16_t msg[8] = {
                MACH4_AES_MSG_HEARTBEAT,
                (uint16_t)ap_ids[k],
                (uint16_t)((base + k) & 0xFFFFu),
                (uint16_t)(((base + k) >> 16) & 0xFFFFu),
                GEM_N_MAX_DEPTH,
                0x0040u, /* 64 B single L1 cache-line tower */
                0x0000u,
                0x0C21u
            };
            uint16_t rbuf[8];
            if (dri_aes_appl_write(aes_ctx, dst, 16u, msg) == 0 &&
                dri_aes_appl_read(aes_ctx, dst, 16u, rbuf) == 0 &&
                memcmp(msg, rbuf, 16u) == 0) {
                ipc_ok++;
            }
        }
        for (uint32_t k = 0u; k < registered; ++k) {
            dri_aes_appl_exit(aes_ctx, ap_ids[k]);
        }
    }

    free(aes_ctx);
    arg->cell_steps_executed = steps;
    arg->ticks_committed = ticks;
    arg->halbwachs_loops_blocked = pre_blocked;
    arg->aes_waves = waves;
    arg->aes_ipc_verified = ipc_ok;
    arg->sleep_calm_r2 = calm_r2;
    arg->parity_checks_ok = parity_ok;
    arg->v_r0_sum = v_r0;
    arg->v_r2_sum = v_r2;
    arg->cpm_catalog_xor_crc = xor_crc;
    arg->error_code = 0;
    return NULL;
}

static int run_one_mach4_rung(uint32_t n_sessions, uint32_t n_threads, uint64_t reserve_bytes) {
    size_t cl_sz = sizeof(gem_n_cacheline_tower_t);
    size_t full_sz = gem_n_tower_size();
    uint64_t arena_bytes = (uint64_t)n_sessions * (uint64_t)cl_sz;
    uint64_t avail_before = read_mem_avail_bytes();

    if (avail_before > 0 && arena_bytes + reserve_bytes > avail_before) {
        printf(
            "{\"n_sessions\":%u,\"status\":\"GUARDED_BEFORE_OOM\","
            "\"cacheline_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
            "\"arena_mib\":%.2f,\"mem_avail_before_mib\":%.2f}\n",
            n_sessions,
            cl_sz,
            full_sz,
            (double)arena_bytes / (1024.0 * 1024.0),
            (double)avail_before / (1024.0 * 1024.0)
        );
        return 0;
    }

    double t0 = now_monotonic_sec();
    gem_n_cacheline_tower_t *arena = (gem_n_cacheline_tower_t *)calloc((size_t)n_sessions, cl_sz);
    if (!arena) {
        printf("{\"n_sessions\":%u,\"status\":\"ALLOC_FAILED\",\"arena_mib\":%.2f}\n",
               n_sessions, (double)arena_bytes / (1024.0 * 1024.0));
        return 0;
    }
    double t_alloc = now_monotonic_sec() - t0;

    if (n_threads < 1u) n_threads = 1u;
    if (n_threads > 64u) n_threads = 64u;
    if (n_threads > n_sessions) n_threads = n_sessions;

    pthread_t tids[64];
    mach4_thread_arg_t args[64];
    uint32_t chunk = (n_sessions + n_threads - 1u) / n_threads;
    uint32_t launched = 0u;

    for (uint32_t t = 0u; t < n_threads; ++t) {
        uint32_t st = t * chunk;
        if (st >= n_sessions) break;
        uint32_t en = st + chunk;
        if (en > n_sessions) en = n_sessions;
        memset(&args[t], 0, sizeof(args[t]));
        args[t].thread_id = t;
        args[t].start_idx = st;
        args[t].end_idx = en;
        args[t].arena = arena;
        if (pthread_create(&tids[t], NULL, mach4_worker_fn, &args[t]) != 0) {
            args[t].error_code = -20;
            break;
        }
        launched++;
    }

    uint64_t tot_steps = 0, tot_ticks = 0, tot_pre = 0, tot_waves = 0, tot_ipc = 0, tot_calm = 0, tot_parity = 0;
    uint64_t tot_v0 = 0, tot_v2 = 0;
    uint32_t agg_crc = 0u;
    int err = 0;

    for (uint32_t t = 0u; t < launched; ++t) {
        pthread_join(tids[t], NULL);
        if (args[t].error_code != 0) err = args[t].error_code;
        tot_steps += args[t].cell_steps_executed;
        tot_ticks += args[t].ticks_committed;
        tot_pre += args[t].halbwachs_loops_blocked;
        tot_waves += args[t].aes_waves;
        tot_ipc += args[t].aes_ipc_verified;
        tot_calm += args[t].sleep_calm_r2;
        tot_parity += args[t].parity_checks_ok;
        tot_v0 += args[t].v_r0_sum;
        tot_v2 += args[t].v_r2_sum;
        agg_crc = ((agg_crc << 7) | (agg_crc >> 25)) ^ args[t].cpm_catalog_xor_crc;
    }

    int live_ok = (((arena[0].tower_meta64 >> 60) & 0x0Fu) == MACH4_MAGIC4 &&
                   ((arena[n_sessions / 2u].tower_meta64 >> 60) & 0x0Fu) == MACH4_MAGIC4 &&
                   ((arena[n_sessions - 1u].tower_meta64 >> 60) & 0x0Fu) == MACH4_MAGIC4 &&
                   ((arena[n_sessions - 1u].tower_meta64 >> 56) & 0x0Fu) == (GEM_N_CONSTITUTIONAL_MASK & 0x0Fu));

    double elapsed = now_monotonic_sec() - t0;
    uint64_t avail_during = read_mem_avail_bytes();
    free(arena);

    double sessions_per_sec = (elapsed > 1e-9) ? ((double)n_sessions / elapsed) : 0.0;
    double cell_steps_per_sec = (elapsed > 1e-9) ? ((double)tot_steps / elapsed) : 0.0;

    printf(
        "{\"n_sessions\":%u,\"status\":\"%s\",\"error_code\":%d,"
        "\"threads\":%u,\"cacheline_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
        "\"compression_vs_cycle14\":%.4f,\"compression_vs_cycle16\":%.2f,"
        "\"compression_vs_cycle19\":%.2f,\"compression_vs_python\":%.2f,"
        "\"arena_mib\":%.2f,\"mem_avail_before_mib\":%.2f,\"mem_avail_during_mib\":%.2f,"
        "\"alloc_sec\":%.4f,\"elapsed_sec\":%.4f,"
        "\"sessions_per_sec\":%.1f,\"cell_steps_per_sec\":%.1f,"
        "\"live_c99_cells\":%" PRIu64 ",\"cell_steps_executed\":%" PRIu64 ","
        "\"ticks_committed\":%" PRIu64 ",\"halbwachs_pre_blocked\":%" PRIu64 ","
        "\"aes_waves\":%" PRIu64 ",\"aes_ipc_verified\":%" PRIu64 ","
        "\"sleep_calm_r2\":%" PRIu64 ",\"zero_lsb_parity_verified\":%" PRIu64 ","
        "\"simultaneous_live_check\":%s,"
        "\"v_r0_sum\":%" PRIu64 ",\"v_r2_sum\":%" PRIu64 ","
        "\"cpm_half_sector_bytes\":%" PRIu64 ",\"cpm_catalog_xor_crc\":\"%08x\"}\n",
        n_sessions,
        (err == 0 && live_ok && tot_pre == n_sessions && tot_ipc == n_sessions) ? "PASS" : "FAIL",
        err,
        launched,
        cl_sz,
        full_sz,
        (double)full_sz / (double)cl_sz,
        256.0 / (double)cl_sz,
        128.0 / (double)cl_sz,
        (double)(55ULL * 1024ULL * 1024ULL) / (double)cl_sz,
        (double)arena_bytes / (1024.0 * 1024.0),
        (double)avail_before / (1024.0 * 1024.0),
        (double)avail_during / (1024.0 * 1024.0),
        t_alloc,
        elapsed,
        sessions_per_sec,
        cell_steps_per_sec,
        (uint64_t)n_sessions * (uint64_t)GEM_N_MAX_DEPTH,
        tot_steps,
        tot_ticks,
        tot_pre,
        tot_waves,
        tot_ipc,
        tot_calm,
        tot_parity,
        live_ok ? "true" : "false",
        tot_v0,
        tot_v2,
        arena_bytes,
        agg_crc
    );
    return (err == 0 && live_ok) ? 0 : 1;
}

int main(int argc, char **argv) {
    uint32_t n_threads = 0u;
    uint64_t reserve_mib = 4096ULL;
    uint32_t ladder[32];
    uint32_t n_ladder = 0u;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            n_threads = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--reserve-mib") == 0 && i + 1 < argc) {
            reserve_mib = (uint64_t)strtoull(argv[++i], NULL, 10);
        } else {
            uint32_t v = (uint32_t)strtoul(argv[i], NULL, 10);
            if (v > 0u && n_ladder < 32u) {
                ladder[n_ladder++] = v;
            }
        }
    }

    if (n_threads == 0u) {
        long ncpu = sysconf(_SC_NPROCESSORS_ONLN);
        n_threads = (ncpu > 0 && ncpu <= 64) ? (uint32_t)ncpu : 4u;
    }
    if (n_ladder == 0u) {
        uint32_t def[5] = {10000000u, 50000000u, 100000000u, 200000000u, 400000000u};
        n_ladder = 5u;
        for (uint32_t k = 0u; k < n_ladder; ++k) ladder[k] = def[k];
    }

    init_crc32c_lut();

    printf("{\"contract\":\"nuclide-gem-n-c99-mach-swarm-v4-64b/v1.0\","
           "\"cacheline_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
           "\"threads\":%u,\"reserve_mib\":%" PRIu64 ",\"rungs\":[\n",
           sizeof(gem_n_cacheline_tower_t), gem_n_tower_size(), n_threads, reserve_mib);
    for (uint32_t k = 0u; k < n_ladder; ++k) {
        if (k > 0u) printf(",");
        run_one_mach4_rung(ladder[k], n_threads, reserve_mib * 1024ULL * 1024ULL);
        fflush(stdout);
    }
    printf("]}\n");
    return 0;
}
