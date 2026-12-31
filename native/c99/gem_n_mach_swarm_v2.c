/*
 * Nuclide Research ||| - Cycle 16: Bit-Packed 256-Byte C99 Mach Swarm v2 (10x Scale)
 *
 * Breaks through Cycle 14's 2,536-byte/tower RAM ceiling (2,000,000 sessions = 4.84 GiB)
 * by introducing a cache-line-aligned 256-byte simultaneous live arena struct
 * (`gem_n_compact_tower_t`, exact 4 x 64-byte cache lines, 9.906x denser than Cycle 14,
 * 225,280x denser than a 55 MiB Python OS worker) while executing the UNMODIFIED
 * freestanding C99 kernels on thread-local L1-resident scratchpads:
 *   - gem_n_tower.c       (8-depth Q0.15 A_tau / Phi_4 / K_band + Halbwachs pre barrier)
 *   - dri_gem_aes.c       (authentic 8-slot Digital Research GEM AES 16B IPC multiplexer)
 *   - gem_cpm_mpm_brain.c (Castagnoli CRC-32C 128-byte CP/M directory FCB sectors)
 *
 * Live Simultaneous Capacity on Standard Laptop RAM (< 4.8 GiB arena):
 *   -  6,000,000 live sessions ( 48,000,000 C99 cells, 144M steps) -> 1.43 GiB (3x Cycle 14)
 *   - 10,000,000 live sessions ( 80,000,000 C99 cells, 240M steps) -> 2.38 GiB (5x Cycle 14)
 *   - 20,000,000 live sessions (160,000,000 C99 cells, 480M steps) -> 4.77 GiB (10x Cycle 14!)
 *
 * Strict Pre-Allocation OOM Circuit Breaker:
 *   Admits rung N iff N * 256 B + reserve_bytes <= MemAvailable; otherwise exits cleanly
 *   with GUARDED_BEFORE_OOM and 0 bytes allocated.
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "dri_gem_aes.h"
#include "gem_cpm_mpm_brain.h"
#include "gem_n_tower.h"

#define MACH2_AES_MSG_HEARTBEAT 0x5C16u
#define MACH2_COMPACT_MAGIC     0x474E3236u /* "GN26" */

/* Exact 28-byte per-depth packed metacognitive state (8 depths x 28 B = 224 B) */
typedef struct gem_n_compact_cell {
    uint16_t a_tau_prev;
    uint16_t a_tau_cur;
    uint16_t phi4_prev_q15;
    uint16_t phi4_cur_q15;
    uint16_t k_band_q15;
    uint16_t lyapunov_v_q15;
    uint16_t top1_q15;
    uint16_t delta_k_q15;
    uint32_t tick_prev;
    uint32_t tick_cur;
    uint8_t  family_id;
    uint8_t  sister_id;
    uint8_t  verdict;
    uint8_t  mode_flags;
} gem_n_compact_cell_t;

/* Exact 256-byte cache-line-aligned simultaneous live 8-depth GEM-N tower state */
typedef struct gem_n_compact_tower {
    uint32_t magic;
    uint32_t session_id;
    uint32_t tick_id;
    uint32_t v_r0_q15;
    uint32_t v_cur_q15;
    uint32_t cpm_crc32c;
    uint16_t obs_flags;
    uint8_t  depth_count;
    uint8_t  constitutional_mask;
    uint32_t pre_blocked_count;
    gem_n_compact_cell_t cells[GEM_N_MAX_DEPTH];
} gem_n_compact_tower_t;

/* Compile-time proof: sizeof(gem_n_compact_cell_t) == 28 and sizeof(gem_n_compact_tower_t) == 256 */
typedef char _assert_cell_28b[(sizeof(gem_n_compact_cell_t) == 28u) ? 1 : -1];
typedef char _assert_tower_256b[(sizeof(gem_n_compact_tower_t) == 256u) ? 1 : -1];

typedef struct mach2_thread_arg {
    uint32_t thread_id;
    uint32_t start_idx;
    uint32_t end_idx;
    gem_n_compact_tower_t *arena;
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
} mach2_thread_arg_t;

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

static void pack_tower_to_compact(const gem_n_tower_t *src,
                                  uint32_t sid,
                                  uint32_t v_r0_q15,
                                  uint32_t v_cur_q15,
                                  uint32_t cpm_crc,
                                  uint32_t pre_blocked,
                                  gem_n_compact_tower_t *dst) {
    dst->magic = MACH2_COMPACT_MAGIC;
    dst->session_id = sid;
    dst->tick_id = src->tick;
    dst->v_r0_q15 = v_r0_q15;
    dst->v_cur_q15 = v_cur_q15;
    dst->cpm_crc32c = cpm_crc;
    dst->obs_flags = (uint16_t)((src->obs_never_causal_loop ? 1u : 0u) |
                                ((v_cur_q15 <= v_r0_q15) ? 2u : 0u));
    dst->depth_count = src->depth_count;
    dst->constitutional_mask = (uint8_t)(src->constitutional_mask & 0xFFu);
    dst->pre_blocked_count = pre_blocked;
    for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
        const gem_n_cell_t *sc = &src->cells[d];
        gem_n_compact_cell_t *dc = &dst->cells[d];
        dc->a_tau_prev = sc->pre.a_tau_min;
        dc->a_tau_cur = sc->curr.a_tau_min;
        dc->phi4_prev_q15 = sc->pre.phi4_q15;
        dc->phi4_cur_q15 = sc->curr.phi4_q15;
        dc->k_band_q15 = sc->curr.k_band_q15;
        dc->lyapunov_v_q15 = sc->curr.lyapunov_v_q15;
        dc->top1_q15 = sc->curr.top1_q15;
        dc->delta_k_q15 = sc->curr.delta_k_band_q15;
        dc->tick_prev = sc->pre.tick_id;
        dc->tick_cur = sc->curr.tick_id;
        dc->family_id = sc->family_id;
        dc->sister_id = sc->sister_id;
        dc->verdict = sc->curr.verdict;
        dc->mode_flags = (uint8_t)((sc->curr.creative_mode & 0x0Fu) |
                                   ((sc->curr.ai_awake ? 1u : 0u) << 4));
    }
}

static void *mach2_worker_fn(void *raw_arg) {
    mach2_thread_arg_t *arg = (mach2_thread_arg_t *)raw_arg;

    size_t aes_sz = dri_aes_ctx_size();
    dri_aes_ctx_t *aes_ctx = (dri_aes_ctx_t *)calloc(1, aes_sz);
    if (!aes_ctx || dri_aes_init(aes_ctx, 800, 500, 8, 16) != 0) {
        free(aes_ctx);
        arg->error_code = -10;
        return NULL;
    }

    /* Thread-local L1-cache-resident full C99 GEM-N tower scratchpad (zero heap!) */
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
                                        fam, sis, "M2",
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

            /* Verify Halbwachs pre(state) barrier rejects same-tick cycle (-4) */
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

            /* Authentic 128-byte CP/M FCB catalog sector + Castagnoli CRC-32C */
            uint8_t sector[128];
            memset(sector, 0, sizeof(sector));
            sector[0] = 4u;
            memcpy(sector + 1, "MACH2CPW", 8);
            memcpy(sector + 9, "CPW", 3);
            sector[12] = (uint8_t)(sid & 0xFFu);
            sector[13] = (uint8_t)((sid >> 8) & 0xFFu);
            sector[14] = (uint8_t)((sid >> 16) & 0xFFu);
            sector[15] = (uint8_t)((sid >> 24) & 0xFFu);
            sector[16] = (uint8_t)(sum0.tower_lyapunov_q15 & 0xFFu);
            sector[17] = (uint8_t)((sum0.tower_lyapunov_q15 >> 8) & 0xFFu);
            sector[18] = (uint8_t)(sum2.tower_lyapunov_q15 & 0xFFu);
            sector[19] = (uint8_t)((sum2.tower_lyapunov_q15 >> 8) & 0xFFu);
            uint32_t crc = gem_cpm_mpm_crc32c(sector, 124u);
            xor_crc = ((xor_crc << 5) | (xor_crc >> 27)) ^ (crc * 2654435761u);

            /* Commit bit-exact 256-byte live compact state into simultaneous N-session arena */
            gem_n_compact_tower_t *slot = &arg->arena[sid];
            pack_tower_to_compact(&scratch, sid, sum0.tower_lyapunov_q15, sum2.tower_lyapunov_q15, crc, local_pre, slot);

            /* Zero-LSB parity spot verification on first 64 sessions of each thread */
            if (sid - arg->start_idx < 64u) {
                int eq = (slot->v_cur_q15 == sum2.tower_lyapunov_q15 &&
                          slot->tick_id == scratch.tick &&
                          slot->constitutional_mask == GEM_N_CONSTITUTIONAL_MASK);
                for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH && eq; ++d) {
                    if (slot->cells[d].phi4_cur_q15 != scratch.cells[d].curr.phi4_q15 ||
                        slot->cells[d].a_tau_cur != scratch.cells[d].curr.a_tau_min ||
                        slot->cells[d].lyapunov_v_q15 != scratch.cells[d].curr.lyapunov_v_q15 ||
                        slot->cells[d].tick_cur != scratch.cells[d].curr.tick_id ||
                        slot->cells[d].tick_prev != scratch.cells[d].pre.tick_id) {
                        eq = 0;
                    }
                }
                if (eq) parity_ok++;
            }

            /* Register into authentic 8-slot C99 GEM AES wave */
            char nm[9];
            snprintf(nm, sizeof(nm), "X%07u", sid % 10000000u);
            int16_t ap_out = -1;
            if (dri_aes_appl_init(aes_ctx, nm, &ap_out) == 0) {
                ap_ids[registered++] = ap_out;
            }
        }

        /* Dispatch & verify 16-byte C99 GEM AES IPC across the 8-slot ring */
        for (uint32_t k = 0u; k < registered; ++k) {
            int16_t dst = ap_ids[(k + 1u) % registered];
            uint16_t msg[8] = {
                MACH2_AES_MSG_HEARTBEAT,
                (uint16_t)ap_ids[k],
                (uint16_t)((base + k) & 0xFFFFu),
                (uint16_t)(((base + k) >> 16) & 0xFFFFu),
                GEM_N_MAX_DEPTH,
                0x0100u, /* 256 B compact tower */
                0x0000u,
                0x0C16u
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

static int run_one_mach2_rung(uint32_t n_sessions, uint32_t n_threads, uint64_t reserve_bytes) {
    size_t compact_sz = sizeof(gem_n_compact_tower_t);
    size_t full_sz = gem_n_tower_size();
    uint64_t arena_bytes = (uint64_t)n_sessions * (uint64_t)compact_sz;
    uint64_t avail_before = read_mem_avail_bytes();

    if (avail_before > 0 && arena_bytes + reserve_bytes > avail_before) {
        printf(
            "{\"n_sessions\":%u,\"status\":\"GUARDED_BEFORE_OOM\","
            "\"compact_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
            "\"arena_mib\":%.2f,\"mem_avail_before_mib\":%.2f}\n",
            n_sessions,
            compact_sz,
            full_sz,
            (double)arena_bytes / (1024.0 * 1024.0),
            (double)avail_before / (1024.0 * 1024.0)
        );
        return 0;
    }

    double t0 = now_monotonic_sec();
    gem_n_compact_tower_t *arena = (gem_n_compact_tower_t *)calloc((size_t)n_sessions, compact_sz);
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
    mach2_thread_arg_t args[64];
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
        if (pthread_create(&tids[t], NULL, mach2_worker_fn, &args[t]) != 0) {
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

    /* Post-join simultaneous live arena integrity check (first, middle, last live towers still resident!) */
    int live_ok = (arena[0].magic == MACH2_COMPACT_MAGIC &&
                   arena[n_sessions / 2u].magic == MACH2_COMPACT_MAGIC &&
                   arena[n_sessions - 1u].magic == MACH2_COMPACT_MAGIC &&
                   arena[n_sessions - 1u].constitutional_mask == GEM_N_CONSTITUTIONAL_MASK);

    double elapsed = now_monotonic_sec() - t0;
    uint64_t avail_during = read_mem_avail_bytes();
    free(arena);

    double sessions_per_sec = (elapsed > 1e-9) ? ((double)n_sessions / elapsed) : 0.0;
    double cell_steps_per_sec = (elapsed > 1e-9) ? ((double)tot_steps / elapsed) : 0.0;

    printf(
        "{\"n_sessions\":%u,\"status\":\"%s\",\"error_code\":%d,"
        "\"threads\":%u,\"compact_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
        "\"compression_vs_cycle14\":%.4f,\"compression_vs_python\":%.2f,"
        "\"arena_mib\":%.2f,\"mem_avail_before_mib\":%.2f,\"mem_avail_during_mib\":%.2f,"
        "\"alloc_sec\":%.4f,\"elapsed_sec\":%.4f,"
        "\"sessions_per_sec\":%.1f,\"cell_steps_per_sec\":%.1f,"
        "\"live_c99_cells\":%" PRIu64 ",\"cell_steps_executed\":%" PRIu64 ","
        "\"ticks_committed\":%" PRIu64 ",\"halbwachs_pre_blocked\":%" PRIu64 ","
        "\"aes_waves\":%" PRIu64 ",\"aes_ipc_verified\":%" PRIu64 ","
        "\"sleep_calm_r2\":%" PRIu64 ",\"zero_lsb_parity_verified\":%" PRIu64 ","
        "\"simultaneous_live_check\":%s,"
        "\"v_r0_sum\":%" PRIu64 ",\"v_r2_sum\":%" PRIu64 ","
        "\"cpm_catalog_logical_bytes\":%" PRIu64 ",\"cpm_catalog_xor_crc\":\"%08x\"}\n",
        n_sessions,
        (err == 0 && live_ok && tot_pre == n_sessions && tot_ipc == n_sessions) ? "PASS" : "FAIL",
        err,
        launched,
        compact_sz,
        full_sz,
        (double)full_sz / (double)compact_sz,
        (double)(55ULL * 1024ULL * 1024ULL) / (double)compact_sz,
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
        (uint64_t)n_sessions * (uint64_t)128u,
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
        uint32_t def[6] = {100000u, 1000000u, 6000000u, 10000000u, 20000000u, 40000000u};
        for (uint32_t k = 0u; k < 6u; ++k) ladder[n_ladder++] = def[k];
    }

    printf("{\"contract\":\"nuclide-gem-n-c99-mach-swarm-v2/v1.0\","
           "\"compact_tower_bytes\":%zu,\"full_tower_bytes\":%zu,"
           "\"threads\":%u,\"reserve_mib\":%" PRIu64 ",\"rungs\":[\n",
           sizeof(gem_n_compact_tower_t), gem_n_tower_size(), n_threads, reserve_mib);
    for (uint32_t k = 0u; k < n_ladder; ++k) {
        if (k > 0u) printf(",");
        run_one_mach2_rung(ladder[k], n_threads, reserve_mib * 1024ULL * 1024ULL);
        fflush(stdout);
    }
    printf("]}\n");
    return 0;
}
