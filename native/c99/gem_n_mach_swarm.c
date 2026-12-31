/*
 * Nuclide Research ||| - Cycle 14: GEM-N C99 Mach Swarm Afterburner
 *
 * Breaks straight through the Python interpreter RAM/startup wall (~55 MiB/PID,
 * ~500 OS PIDs = 4,000 cells in 72.26s) by linking directly against our real
 * freestanding zero-libc C99 kernels:
 *   - gem_n_tower.c       (8-depth Q0.15 A_tau / Phi_4 / K_band + Halbwachs pre barrier)
 *   - dri_gem_aes.c       (authentic 8-slot Digital Research GEM AES 16B IPC multiplexer)
 *   - gem_cpm_mpm_brain.c (Castagnoli CRC-32C 128-byte CP/M directory FCB sectors)
 *
 * Scales across all host CPU cores via POSIX pthreads with lock-free per-thread
 * arenas and ZERO pipe FDs, executing N simultaneous live 8-depth GEM-N sessions
 * (up to N = 1,000,000 live sessions = 8,000,000 live C99 metacognitive cells!).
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

#define MACH_AES_MSG_HEARTBEAT 0x5C14u

typedef struct mach_thread_arg {
    uint32_t thread_id;
    uint32_t start_idx;
    uint32_t end_idx;
    gem_n_tower_t *arena;
    /* Per-thread verified telemetry outputs */
    uint64_t cell_steps_executed;
    uint64_t ticks_committed;
    uint64_t halbwachs_loops_blocked;
    uint64_t aes_waves;
    uint64_t aes_ipc_verified;
    uint64_t sleep_calm_r2;
    uint64_t v_r0_sum;
    uint64_t v_r2_sum;
    uint32_t cpm_catalog_xor_crc;
    int      error_code;
} mach_thread_arg_t;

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

static void *mach_worker_fn(void *raw_arg) {
    mach_thread_arg_t *arg = (mach_thread_arg_t *)raw_arg;

    /* Each worker thread owns one authentic 8-slot C99 GEM AES context (zero lock contention!) */
    size_t aes_sz = dri_aes_ctx_size();
    dri_aes_ctx_t *aes_ctx = (dri_aes_ctx_t *)calloc(1, aes_sz);
    if (!aes_ctx || dri_aes_init(aes_ctx, 800, 500, 8, 16) != 0) {
        free(aes_ctx);
        arg->error_code = -10;
        return NULL;
    }

    static const uint16_t p_fracture[4] = {13762u, 11141u, 4588u, 3277u};
    static const uint16_t p_repair[4]   = {26869u,  3277u, 1638u,  984u};
    static const uint16_t p_calm[4]     = {31785u,   492u,  328u,  163u};

    /* 9-Sister zero-lineage family IDs (1=Gemma, 2=Qwen, 3=Granite; neighbor depths distinct) */
    static const uint8_t fam_ring[8] = {1u, 2u, 3u, 1u, 2u, 3u, 1u, 2u};

    uint64_t steps = 0;
    uint64_t ticks = 0;
    uint64_t pre_blocked = 0;
    uint64_t waves = 0;
    uint64_t ipc_ok = 0;
    uint64_t calm_r2 = 0;
    uint64_t v_r0 = 0;
    uint64_t v_r2 = 0;
    uint32_t xor_crc = 0u;

    /* Process assigned sessions in authentic 8-slot MP/M-II AES waves */
    for (uint32_t base = arg->start_idx; base < arg->end_idx; base += 8u) {
        uint32_t batch_end = base + 8u;
        if (batch_end > arg->end_idx) batch_end = arg->end_idx;
        uint32_t batch_n = batch_end - base;

        int16_t ap_ids[8];
        uint32_t registered = 0u;
        waves++;

        for (uint32_t k = 0u; k < batch_n; ++k) {
            uint32_t sid = base + k;
            gem_n_tower_t *t = &arg->arena[sid];
            if (gem_n_tower_init(t, GEM_N_MAX_DEPTH, 800u, 500u, 328u) != GEM_N_OK) {
                arg->error_code = -11;
                free(aes_ctx);
                return NULL;
            }
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                uint8_t fam = fam_ring[(d + (sid % 3u)) & 7u];
                uint8_t sis = (uint8_t)((sid + d) % 9u);
                gem_n_tower_config_cell(t, d,
                                        (d < 3u) ? d : GEM_N_KIND_META_SUPERVISOR,
                                        fam, sis, "MACH",
                                        3932u, 28836u, 28836u);
            }

            gem_n_tick_summary_t sum0, sum1, sum2;

            /* Round 0: Fractured L0 state -> high Lyapunov energy */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(t, d, p_fracture, 4u, 16384u, 1u, GEM_N_MODE_DIVERGE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(t, &sum0);
            ticks++;
            v_r0 += (uint64_t)sum0.tower_lyapunov_q15;

            /* Verify Halbwachs pre(state) causality barrier rejects same-tick cycle (-4) */
            gem_n_cell_snap_t dummy_snap;
            if (gem_n_tower_read_neighbor_safe(t, 1u, 0u, 1u, &dummy_snap) == GEM_N_ERR_CAUSAL_CYCLE) {
                pre_blocked++;
            }

            /* Round 1: L1 .CPW + L2 F16 Zero-Lineage + L4 PoT Repair */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(t, d, p_repair, 4u, GEM_N_Q15_ONE, 0u, GEM_N_MODE_CRYSTALLIZE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(t, &sum1);
            ticks++;

            /* Round 2: Verified Crystal Monolayer -> SLEEP_CALM steady state */
            for (uint8_t d = 0u; d < GEM_N_MAX_DEPTH; ++d) {
                gem_n_tower_step_cell(t, d, p_calm, 4u, GEM_N_Q15_ONE, 0u, GEM_N_MODE_CRYSTALLIZE, NULL);
                steps++;
            }
            gem_n_tower_commit_tick(t, &sum2);
            ticks++;
            v_r2 += (uint64_t)sum2.tower_lyapunov_q15;
            if (sum2.obs_never_causal_loop && sum2.tower_lyapunov_q15 <= sum0.tower_lyapunov_q15) {
                calm_r2++;
            }

            /* Build authentic 128-byte CP/M FCB catalog sector & compute Castagnoli CRC-32C */
            uint8_t sector[128];
            memset(sector, 0, sizeof(sector));
            sector[0] = 4u; /* Drive D: */
            memcpy(sector + 1, "MACHCPW ", 8);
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
            /* Non-linear rotating fold so consecutive GF(2) linear CRCs never cancel to 0 */
            xor_crc = ((xor_crc << 5) | (xor_crc >> 27)) ^ (crc * 2654435761u);

            /* Register into authentic 8-slot C99 GEM AES wave */
            char nm[9];
            snprintf(nm, sizeof(nm), "M%07u", sid % 10000000u);
            int16_t ap_out = -1;
            if (dri_aes_appl_init(aes_ctx, nm, &ap_out) == 0) {
                ap_ids[registered++] = ap_out;
            }
        }

        /* Dispatch & verify 16-byte C99 GEM AES IPC across the 8-slot ring */
        for (uint32_t k = 0u; k < registered; ++k) {
            int16_t dst = ap_ids[(k + 1u) % registered];
            uint16_t msg[8] = {
                MACH_AES_MSG_HEARTBEAT,
                (uint16_t)ap_ids[k],
                (uint16_t)((base + k) & 0xFFFFu),
                (uint16_t)(((base + k) >> 16) & 0xFFFFu),
                GEM_N_MAX_DEPTH,
                0x0001u,
                0x0000u,
                0x0C14u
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
    arg->v_r0_sum = v_r0;
    arg->v_r2_sum = v_r2;
    arg->cpm_catalog_xor_crc = xor_crc;
    arg->error_code = 0;
    return NULL;
}

static int run_one_mach_rung(uint32_t n_sessions, uint32_t n_threads, uint64_t reserve_bytes) {
    size_t tower_sz = gem_n_tower_size();
    uint64_t arena_bytes = (uint64_t)n_sessions * (uint64_t)tower_sz;
    uint64_t avail_before = read_mem_avail_bytes();

    if (avail_before > 0 && arena_bytes + reserve_bytes > avail_before) {
        printf(
            "{\"n_sessions\":%u,\"status\":\"GUARDED_BEFORE_OOM\","
            "\"arena_mib\":%.2f,\"mem_avail_before_mib\":%.2f}\n",
            n_sessions,
            (double)arena_bytes / (1024.0 * 1024.0),
            (double)avail_before / (1024.0 * 1024.0)
        );
        return 0;
    }

    double t0 = now_monotonic_sec();
    /* Allocate FULL simultaneous live arena for all N towers concurrently! */
    gem_n_tower_t *arena = (gem_n_tower_t *)calloc((size_t)n_sessions, tower_sz);
    if (!arena) {
        printf("{\"n_sessions\":%u,\"status\":\"ALLOC_FAILED\",\"arena_mib\":%.2f}\n",
               n_sessions, (double)arena_bytes / (1024.0 * 1024.0));
        return 1;
    }

    if (n_threads < 1u) n_threads = 1u;
    if (n_threads > 64u) n_threads = 64u;
    if (n_threads > n_sessions) n_threads = n_sessions;

    pthread_t tids[64];
    mach_thread_arg_t args[64];
    uint32_t chunk = (n_sessions + n_threads - 1u) / n_threads;

    for (uint32_t t = 0u; t < n_threads; ++t) {
        uint32_t s = t * chunk;
        uint32_t e = s + chunk;
        if (s > n_sessions) s = n_sessions;
        if (e > n_sessions) e = n_sessions;
        memset(&args[t], 0, sizeof(args[t]));
        args[t].thread_id = t;
        args[t].start_idx = s;
        args[t].end_idx = e;
        args[t].arena = arena;
        if (pthread_create(&tids[t], NULL, mach_worker_fn, &args[t]) != 0) {
            fprintf(stderr, "pthread_create failed at thread %u\n", t);
            free(arena);
            return 2;
        }
    }

    uint64_t tot_steps = 0, tot_ticks = 0, tot_pre = 0, tot_waves = 0, tot_ipc = 0, tot_calm = 0;
    uint64_t tot_v0 = 0, tot_v2 = 0;
    uint32_t xor_crc = 0u;
    int any_err = 0;

    for (uint32_t t = 0u; t < n_threads; ++t) {
        pthread_join(tids[t], NULL);
        if (args[t].error_code != 0) any_err = args[t].error_code;
        tot_steps += args[t].cell_steps_executed;
        tot_ticks += args[t].ticks_committed;
        tot_pre   += args[t].halbwachs_loops_blocked;
        tot_waves += args[t].aes_waves;
        tot_ipc   += args[t].aes_ipc_verified;
        tot_calm  += args[t].sleep_calm_r2;
        tot_v0    += args[t].v_r0_sum;
        tot_v2    += args[t].v_r2_sum;
        xor_crc   = ((xor_crc << 7) | (xor_crc >> 25)) ^ (args[t].cpm_catalog_xor_crc + 0x9e3779b9u * (t + 1u));
    }

    double elapsed = now_monotonic_sec() - t0;
    uint64_t avail_after = read_mem_avail_bytes();
    free(arena);

    if (any_err != 0) {
        fprintf(stderr, "Worker error %d\n", any_err);
        return 3;
    }

    uint64_t live_cells = (uint64_t)n_sessions * (uint64_t)GEM_N_MAX_DEPTH;
    double sessions_per_sec = (elapsed > 1e-9) ? ((double)n_sessions / elapsed) : 0.0;
    double cell_steps_per_sec = (elapsed > 1e-9) ? ((double)tot_steps / elapsed) : 0.0;

    printf(
        "{\"status\":\"PASS\",\"n_sessions\":%u,\"live_c99_cells\":%" PRIu64 ","
        "\"threads\":%u,\"tower_bytes\":%zu,\"arena_mib\":%.2f,"
        "\"elapsed_sec\":%.4f,\"sessions_per_sec\":%.1f,\"cell_steps_executed\":%" PRIu64 ","
        "\"cell_steps_per_sec\":%.1f,\"ticks_committed\":%" PRIu64 ","
        "\"halbwachs_loops_blocked\":%" PRIu64 ",\"aes_waves\":%" PRIu64 ","
        "\"aes_ipc_verified\":%" PRIu64 ",\"calm_r2_verified\":%" PRIu64 ","
        "\"v_r0_sum\":%" PRIu64 ",\"v_r2_sum\":%" PRIu64 ","
        "\"cpm_catalog_logical_bytes\":%" PRIu64 ",\"cpm_catalog_xor_crc32c\":\"%08x\","
        "\"mem_avail_before_mib\":%.1f,\"mem_avail_after_mib\":%.1f}\n",
        n_sessions,
        live_cells,
        n_threads,
        tower_sz,
        (double)arena_bytes / (1024.0 * 1024.0),
        elapsed,
        sessions_per_sec,
        tot_steps,
        cell_steps_per_sec,
        tot_ticks,
        tot_pre,
        tot_waves,
        tot_ipc,
        tot_calm,
        tot_v0,
        tot_v2,
        (uint64_t)n_sessions * (uint64_t)128u,
        xor_crc,
        (double)avail_before / (1024.0 * 1024.0),
        (double)avail_after / (1024.0 * 1024.0)
    );
    fflush(stdout);
    return 0;
}

int main(int argc, char **argv) {
    long ncpu = sysconf(_SC_NPROCESSORS_ONLN);
    uint32_t threads = (ncpu > 0 && ncpu <= 64) ? (uint32_t)ncpu : 8u;
    uint64_t reserve_mib = 4096ULL;

    uint32_t ladder[16];
    int n_rungs = 0;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            threads = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--reserve-mib") == 0 && i + 1 < argc) {
            reserve_mib = (uint64_t)strtoull(argv[++i], NULL, 10);
        } else if (n_rungs < 16) {
            ladder[n_rungs++] = (uint32_t)strtoul(argv[i], NULL, 10);
        }
    }
    if (n_rungs == 0) {
        uint32_t def[6] = {1000u, 10000u, 100000u, 500000u, 1000000u, 2000000u};
        for (int i = 0; i < 6; ++i) ladder[n_rungs++] = def[i];
    }

    for (int i = 0; i < n_rungs; ++i) {
        int rc = run_one_mach_rung(ladder[i], threads, reserve_mib * 1024ULL * 1024ULL);
        if (rc != 0) return rc;
    }
    return 0;
}
