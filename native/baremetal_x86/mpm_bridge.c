/*
 * Bare-Metal Bridge for MP/M II Core Kernel (dri_kernel.c) + March BIST + Wupper Ring.
 * Kept in a separate translation unit so dri_intel_ops.h stays strictly isolated
 * from dri_cern_primitives.h while linking both into the single bare-metal ELF.
 */

#include "dri_kernel.h"

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t bist_ok;
    uint32_t mpm_ok;
    uint32_t procs_spawned;
    uint32_t lock_violations;
    uint32_t deadlock_cycles;
    uint32_t wupper_ok;
    uint64_t rdtsc_now;
} gem_mpm_bist_t;

static dri_kernel_t      g_mpm_kernel;
static dri_wupper_ring_t g_wupper_ring;
static uint8_t           g_bist_sram[4096];

int32_t gem_mpm_run_bist(gem_mpm_bist_t *out) {
    int32_t p_zoe, p_lumen, p_tosi, p_mono;
    int32_t mx_audio;
    uint8_t tx[16] = "WUPPER64_OK_GEM";
    uint8_t rx[16];
    int32_t n_pop;
    uint32_t i;

    if (out == NULL) {
        return DRI_ERR_INVALID;
    }

    /* 1. Startup March BIST checkerboard (0x55/0xAA + zero scrub) on 4 KiB scratch */
    out->bist_ok = (dri_march_bist_region(g_bist_sram, sizeof(g_bist_sram)) == DRI_OK) ? 1u : 0u;

    /* 2. MP/M II process descriptors, MX mutexes, lock hierarchy, record locks */
    dri_kernel_init(&g_mpm_kernel);
    p_zoe   = dri_spawn_process(&g_mpm_kernel, "ZOE_COORD",   10u, 1u, 1u);
    p_lumen = dri_spawn_process(&g_mpm_kernel, "LUMEN_VOICE", 20u, 1u, 1u);
    p_tosi  = dri_spawn_process(&g_mpm_kernel, "TOSI_XIOS",   30u, 1u, 1u);
    p_mono  = dri_spawn_process(&g_mpm_kernel, "MONO_GUARD",  15u, 1u, 1u);

    mx_audio = dri_create_mx(&g_mpm_kernel, "MX_AUDIO");
    (void)dri_lock_acquire(&g_mpm_kernel, DRI_LOCK_CLI);
    (void)dri_lock_acquire(&g_mpm_kernel, DRI_LOCK_QUEUE);
    (void)dri_lock_release(&g_mpm_kernel, DRI_LOCK_QUEUE);
    (void)dri_lock_release(&g_mpm_kernel, DRI_LOCK_CLI);

    (void)dri_acquire_mx(&g_mpm_kernel, mx_audio, p_lumen);
    (void)dri_lock_records(&g_mpm_kernel, 1u, p_mono, 0u, 7u);
    /* Second PID overlapping same record range must fail with DRI_ERR_LOCK_CONFLICT */
    int32_t conflict_rc = dri_lock_records(&g_mpm_kernel, 1u, p_tosi, 4u, 9u);
    (void)dri_unlock_records(&g_mpm_kernel, 1u, p_mono, 0u, 7u);
    (void)dri_release_mx(&g_mpm_kernel, mx_audio, p_lumen);
    (void)dri_step_tick(&g_mpm_kernel);

    out->procs_spawned = (uint32_t)((p_zoe >= 0) + (p_lumen >= 0) + (p_tosi >= 0) + (p_mono >= 0));
    out->lock_violations = g_mpm_kernel.lock_violations;
    out->deadlock_cycles = (uint32_t)dri_detect_mx_cycle(&g_mpm_kernel);
    out->mpm_ok = (out->procs_spawned == 4u &&
                   mx_audio >= 0 &&
                   conflict_rc == DRI_ERR_LOCK_CONFLICT &&
                   out->lock_violations == 0u &&
                   out->deadlock_cycles == 0u) ? 1u : 0u;

    /* 3. 64-byte Wupper cycle-parity ring push/pop */
    dri_wupper_ring_init(&g_wupper_ring);
    (void)dri_wupper_ring_push(&g_wupper_ring, tx, 15u);
    for (i = 0u; i < sizeof(rx); ++i) {
        rx[i] = 0u;
    }
    n_pop = dri_wupper_ring_pop(&g_wupper_ring, rx, sizeof(rx));
    out->wupper_ok = (n_pop == 15 && rx[0] == 'W' && rx[14] == 'M') ? 1u : 0u;
    out->rdtsc_now = dri_rdtsc_now();
    return (out->bist_ok && out->mpm_ok && out->wupper_ok) ? DRI_OK : DRI_ERR_BIST_FAIL;
}

uint32_t gem_mpm_proc_count(void) {
    uint32_t c = 0u;
    uint32_t i;
    for (i = 0u; i < DRI_MAX_PROCS; ++i) {
        if (g_mpm_kernel.procs[i].state != (uint8_t)DRI_PROC_FREE) {
            c++;
        }
    }
    return c;
}

const char *gem_mpm_proc_name(uint32_t idx) {
    if (idx >= DRI_MAX_PROCS || g_mpm_kernel.procs[idx].state == (uint8_t)DRI_PROC_FREE) {
        return NULL;
    }
    return g_mpm_kernel.procs[idx].name;
}

uint8_t gem_mpm_proc_prio(uint32_t idx) {
    if (idx >= DRI_MAX_PROCS) {
        return 255u;
    }
    return g_mpm_kernel.procs[idx].priority;
}

uint64_t gem_rdtsc(void) {
    return dri_rdtsc_now();
}
