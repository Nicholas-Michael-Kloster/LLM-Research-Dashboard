#include "dri_kernel.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_core_rtm_and_bdos(void) {
    dri_kernel_t k;
    dri_kernel_init(&k);

    /* 1. Constitutional flags */
    assert(DRI_ADVISORY_ONLY == 1);
    assert(DRI_CLINICAL_ACTION_AUTHORIZED == 0);
    assert(DRI_SENTIENCE_CLAIMED == 0);

    /* 2. Lock hierarchy CLI -> QUEUE -> MEM -> THREAD */
    assert(dri_lock_acquire(&k, DRI_LOCK_MEM) == DRI_OK);
    assert(dri_lock_acquire(&k, DRI_LOCK_QUEUE) == DRI_ERR_LOCK_ORDER);
    assert(k.lock_violations == 1u);
    assert(dri_lock_release(&k, DRI_LOCK_MEM) == DRI_OK);

    /* 3. Protected pf_keep + rlsmx restart-from-head auto-release */
    int32_t vout = dri_spawn_process(&k, "VOUT0", 180u, 1u, 1u);
    int32_t w1 = dri_spawn_process(&k, "WORK1", 200u, 0u, 0u);
    int32_t w2 = dri_spawn_process(&k, "WORK2", 200u, 0u, 0u);
    assert(dri_abort_process(&k, vout, 0u) == DRI_ERR_PROTECTED_KEEP);

    int32_t mx_llm = dri_create_mx(&k, "MX_OLLAMA");
    int32_t mx_dsk = dri_create_mx(&k, "MX_DISK");
    assert(dri_acquire_mx(&k, mx_llm, w1) == 1);
    assert(dri_acquire_mx(&k, mx_dsk, w1) == 1);
    assert(dri_acquire_mx(&k, mx_llm, w2) == 0); /* blocked */
    assert(dri_detect_mx_cycle(&k) == 0);

    /* Circular wait cycle test via w3 <-> w4 */
    int32_t w3 = dri_spawn_process(&k, "CYC1", 200u, 0u, 0u);
    int32_t w4 = dri_spawn_process(&k, "CYC2", 200u, 0u, 0u);
    int32_t mxa = dri_create_mx(&k, "MX_A");
    int32_t mxb = dri_create_mx(&k, "MX_B");
    assert(dri_acquire_mx(&k, mxa, w3) == 1);
    assert(dri_acquire_mx(&k, mxb, w4) == 1);
    assert(dri_acquire_mx(&k, mxb, w3) == 0);
    assert(dri_acquire_mx(&k, mxa, w4) == 0);
    assert(dri_detect_mx_cycle(&k) == 1);
    assert(dri_abort_process(&k, w3, 0u) == DRI_OK);
    assert(dri_detect_mx_cycle(&k) == 0);

    /* rlsmx auto-release on w1 abort transfers MX_OLLAMA to w2 and frees MX_DISK */
    assert(dri_abort_process(&k, w1, 0u) == DRI_OK);
    assert(k.mxs[mx_llm].owner_pid == w2);
    assert(k.mxs[mx_dsk].owner_pid == -1);

    /* 4. pf_tempkeep deferred abort + flg_ignore stale IRQ absorption */
    int32_t w5 = dri_spawn_process(&k, "CRIT", 200u, 0u, 0u);
    assert(dri_enter_tempkeep(&k, w5) == 1);
    assert(dri_abort_process(&k, w5, 0u) == 1); /* deferred */
    assert(dri_exit_tempkeep(&k, w5) == DRI_OK);

    int32_t w6 = dri_spawn_process(&k, "IRQW", 195u, 0u, 0u);
    assert(dri_flag_wait(&k, 3u, w6) == 0);
    assert(dri_abort_process(&k, w6, 0u) == DRI_OK);
    assert(dri_flag_set(&k, 3u) == 2); /* stale IRQ absorbed */

    /* 5. BDOS 4-way record-lock SPLIT algebra + conflict check */
    assert(dri_lock_records(&k, 1u, w2, 0u, 100u) >= 0);
    assert(dri_lock_records(&k, 1u, w4, 50u, 60u) == DRI_ERR_LOCK_CONFLICT);
    assert(dri_unlock_records(&k, 1u, w2, 40u, 60u) == DRI_OK);
    uint32_t active_locks = 0u;
    for (uint32_t i = 0; i < DRI_MAX_LOCKS; ++i) {
        if (k.locks[i].active) {
            active_locks++;
        }
    }
    assert(active_locks == 2u);

    /* 6. Tick dispatch */
    assert(dri_step_tick(&k) > 0);
}

static void test_pillar5_intel_ops(void) {
    /* RFC 3720 standard Castagnoli CRC-32C("123456789") == 0xE3069283 */
    const char *vec = "123456789";
    uint32_t sw = dri_crc32c_sw(vec, 9u, 0u);
    uint32_t hw = dri_crc32c_hw(vec, 9u, 0u);
    assert(sw == 0xE3069283u);
    assert(hw == 0xE3069283u);

    /* Incremental chaining parity */
    uint32_t c1 = dri_crc32c_hw(vec, 4u, 0u);
    uint32_t c2 = dri_crc32c_hw(vec + 4, 5u, c1);
    assert(c2 == 0xE3069283u);

    /* Multi-word > 8-byte buffer parity between SW and HW SSE4.2 */
    const char *long_msg = "Bicameral-GEM-OS-Willow-Cove-SSE42-Castagnoli-Check";
    assert(dri_crc32c_hw(long_msg, strlen(long_msg), 0u) == dri_crc32c_sw(long_msg, strlen(long_msg), 0u));

    /* BMI1/BMI2 / POPCNT bitmask operations */
    uint64_t mask = 0x0000F000000000A0ULL;
    assert(dri_popcnt64(mask) == 6u);
    assert(dri_tzcnt64(mask) == 5u);
    assert(dri_tzcnt64(0u) == 64u);
    assert(dri_lzcnt64(0u) == 64u);
    assert(dri_blsr64(0xA0ULL) == 0x80ULL);
    assert(dri_bextr64(0xABCD1234ULL, 8u, 8u) == 0x12ULL);

    /* Branchless 4-op TMR voter */
    uint32_t seu = 0u;
    assert(dri_tmr_vote_u32(0x1357u, 0x1357u, 0x1357u, &seu) == 0x1357u);
    assert(seu == 0u);
    assert(dri_tmr_vote_u32(0x1357u, 0x1357u, 0x1356u, &seu) == 0x1357u);
    assert(seu == 1u);

    /* Zero-heap RDTSC jitter ring */
    dri_rdtsc_ring_t rr;
    dri_rdtsc_ring_init(&rr);
    uint64_t t0 = dri_rdtsc_now();
    dri_cpu_pause();
    uint64_t t1 = dri_rdtsc_now();
    dri_rdtsc_ring_record(&rr, (t1 >= t0) ? (t1 - t0) : 0u);
    assert(rr.count == 1u);
}

static void test_pillar1_memory_pipes(void) {
    /* 1a. 64B-aligned Wupper cycle-parity ring (16x64B = 1 KiB) */
    dri_wupper_ring_t ring;
    dri_wupper_ring_init(&ring);
    assert(sizeof(ring.slots) == 1024u);
    assert(dri_wupper_ring_is_empty(&ring) == 1);
    assert(dri_wupper_ring_is_full(&ring) == 0);

    for (uint32_t i = 0; i < DRI_WUPPER_RING_SLOTS; ++i) {
        assert(dri_wupper_ring_push(&ring, &i, (uint16_t)sizeof(i)) == DRI_OK);
    }
    assert(dri_wupper_ring_is_full(&ring) == 1);
    assert(dri_wupper_ring_count(&ring) == DRI_WUPPER_RING_SLOTS);
    uint32_t extra = 99u;
    assert(dri_wupper_ring_push(&ring, &extra, (uint16_t)sizeof(extra)) == DRI_ERR_FULL);
    assert(ring.drops == 1u);

    for (uint32_t i = 0; i < DRI_WUPPER_RING_SLOTS; ++i) {
        uint32_t got = 0xFFFFFFFFu;
        assert(dri_wupper_ring_pop(&ring, &got, (uint16_t)sizeof(got)) == (int32_t)sizeof(got));
        assert(got == i);
    }
    assert(dri_wupper_ring_is_empty(&ring) == 1);

    /* 1b. Shared-memory torn-write guard (exact 64B cache line) */
    assert(sizeof(dri_torn_msg_t) == 64u);
    dri_torn_msg_t msg;
    assert(dri_torn_write_pack(&msg, 42u, "VC_MODE_BUFFERED", 16u) == DRI_OK);
    assert(dri_torn_write_verify(&msg) == DRI_OK);
    msg.tail_len = 8u; /* simulate half-written shared-memory update */
    assert(dri_torn_write_verify(&msg) == DRI_ERR_TORN_WRITE);
    msg.tail_len = 16u;
    msg.payload[3] ^= 0x01u; /* simulate single-bit flip */
    assert(dri_torn_write_verify(&msg) == DRI_ERR_TORN_WRITE);

    /* 1c. March BIST checkerboard (0x55/0xAA + zero scrub) */
    uint8_t scratch[256];
    assert(dri_march_bist_region(scratch, sizeof(scratch)) == DRI_OK);
    assert(scratch[0] == 0x00u && scratch[255] == 0x00u);

    /* 1d. Freeze-on-abort forensic ring */
    dri_freeze_ring_t fr;
    dri_freeze_ring_init(&fr);
    assert(dri_freeze_ring_record(&fr, 1u, 0x10u, 100u) == 1);
    dri_freeze_ring_trigger(&fr, 0xDEADu);
    assert(dri_freeze_ring_record(&fr, 2u, 0x11u, 200u) == 0);
    assert(fr.count == 1u && fr.frozen == 1u && fr.freeze_code == 0xDEADu);
    dri_freeze_ring_clear(&fr);
    assert(dri_freeze_ring_record(&fr, 3u, 0x12u, 300u) == 1);
    assert(fr.count == 2u);
}

static void test_pillar2_t1a_fftv(void) {
    /* Run mode: asserts RODBUSYOUT without killing trace IDs; triggers LEA past 2 us */
    dri_fftv_t f;
    dri_fftv_out_t out;
    dri_fftv_init(&f, 4u, 1u);

    uint64_t t = 0u;
    for (int i = 0; i < 6; ++i) {
        t += 500u; /* 12.5 us = 80 kHz periodic spiral inside [85, 2666) */
        assert(dri_fftv_observe(&f, t, &out) == DRI_OK);
    }
    assert(out.veto_active == 1u);
    assert(out.rod_busy_out == 1u);
    assert(out.kill_loop == 0u);
    assert(out.lea_active == 0u);

    /* Trigger persisting > 80 ticks (2 us) after veto assertion trips LEA */
    assert(dri_fftv_observe(&f, t + 100u, &out) == DRI_OK);
    assert(out.lea_active == 1u);
    assert(out.tim_ok == 0u);
    assert(dri_fftv_clear_lea(&f, t + 1000u) == 0); /* refused during 1 ms veto */
    assert(dri_fftv_clear_lea(&f, t + 45000u) == 1); /* cleared after 1 ms */

    /* Standalone mode kills loop directly; dual-lock disable requires BOTH bits */
    dri_fftv_t fs;
    dri_fftv_init(&fs, 3u, 0u);
    fs.sw_disable = 1u; /* single lock only: must NOT disable! */
    t = 0u;
    for (int i = 0; i < 5; ++i) {
        t += 400u;
        assert(dri_fftv_observe(&fs, t, &out) == DRI_OK);
    }
    assert(out.veto_active == 1u && out.kill_loop == 1u && out.disabled == 0u);
    fs.hw_jumper_disable = 1u; /* now BOTH hardware jumper + software bit set */
    assert(dri_fftv_observe(&fs, t + 400u, &out) == DRI_OK);
    assert(out.disabled == 1u);
}

static void test_pillar3_t1b_tier_mux(void) {
    dri_tier_mux_t m;
    dri_tier_mux_out_t out;
    dri_tier_mux_init(&m, 1u, 1u);
    assert(m.active_tier == DRI_TIER_ELIZA);

    /* Promote Eliza -> Cloud through 1/8 stabilize (enable_mask=0) + 7/8 drain */
    assert(dri_tier_mux_step(&m, 1u, 1u, 1u, &out) == DRI_OK);
    assert(out.switched == 1u);
    assert(out.in_stabilize_phase == 1u);
    assert(out.active_enable_mask == 0u);
    assert(out.clk_switch_busy == 1u);
    assert(out.overlap_glitches == 0u);

    for (int i = 0; i < 8; ++i) {
        assert(dri_tier_mux_step(&m, 1u, 1u, 1u, &out) == DRI_OK);
        assert(dri_popcnt64((uint64_t)out.active_enable_mask) <= 1u);
        assert(out.overlap_glitches == 0u);
    }
    assert(out.active_tier == DRI_TIER_CLOUD);
    assert(out.clk_switch_busy == 0u);

    /* Drop Cloud heartbeat: <= 3 ticks auto-failover to Qwen4, > 4 ticks drops tim_ok */
    assert(dri_tier_mux_step(&m, 0u, 1u, 1u, &out) == DRI_OK);
    assert(out.missing_ticks == 1u && out.tim_ok == 1u);
    assert(dri_tier_mux_step(&m, 0u, 1u, 1u, &out) == DRI_OK);
    assert(out.missing_ticks == 2u && out.tim_ok == 1u);
    assert(dri_tier_mux_step(&m, 0u, 1u, 1u, &out) == DRI_OK);
    assert(out.switched == 1u && out.failover_count == 1u && out.active_enable_mask == 0u);
    assert(dri_tier_mux_step(&m, 0u, 1u, 1u, &out) == DRI_OK);
    assert(out.active_tier == DRI_TIER_QWEN4 && out.in_drain_phase == 1u);
    assert(dri_tier_mux_step(&m, 0u, 1u, 1u, &out) == DRI_OK);
    assert(out.clock_fault == 1u && out.tim_ok == 0u);
    assert(out.overlap_glitches == 0u);
}

static void test_pillar4_t2_sched_twokey_watchdog_busytree(void) {
    /* 4a. HCC 4-class scheduler + early XOFF at cap-1 */
    dri_prio_sched_t s;
    dri_prio_sched_init(&s, 2u, 1u);
    assert(dri_prio_sched_enqueue(&s, DRI_CLASS_LOW, 100u) == DRI_OK);
    assert(dri_prio_sched_enqueue(&s, DRI_CLASS_RIGHT, 200u) == DRI_OK);
    assert(dri_prio_sched_enqueue(&s, DRI_CLASS_HIGH, 300u) == DRI_OK);

    uint32_t tok = 0u;
    uint8_t cls = 0u;
    assert(dri_prio_sched_dequeue(&s, &tok, &cls) == 1);
    assert(cls == DRI_CLASS_HIGH && tok == 300u && s.high_preemptions == 1u);

    /* Fill LOW to cap-1 (7 items) -> early XOFF bit 3 asserts */
    for (uint32_t i = 0; i < 6u; ++i) {
        assert(dri_prio_sched_enqueue(&s, DRI_CLASS_LOW, 101u + i) == DRI_OK);
    }
    assert((dri_prio_sched_xoff_mask(&s) & (1u << DRI_CLASS_LOW)) != 0u);

    /* 4b. Two-key kill switch */
    dri_two_key_t tk;
    dri_two_key_init(&tk);
    dri_two_key_arm_a(&tk, DRI_TWO_KEY_A, 77u);
    assert(dri_two_key_fire(&tk, 77u) == DRI_ERR_AUTH_LOCKED); /* missing key B */
    dri_two_key_arm_a(&tk, DRI_TWO_KEY_A, 78u);
    dri_two_key_arm_b(&tk, DRI_TWO_KEY_B, 78u);
    assert(dri_two_key_fire(&tk, 78u) == DRI_OK);
    assert(dri_two_key_fire(&tk, 78u) == DRI_ERR_AUTH_LOCKED); /* auto-disarmed, zero replay */
    assert(tk.fires_approved == 1u && tk.fires_denied == 2u);

    /* 4c. Stuck-command echo watchdog (0xBnnn unsolicited error) */
    dri_echo_watchdog_t wd;
    dri_echo_watchdog_init(&wd);
    dri_echo_watchdog_arm(&wd, 0x0042u, 100u, 50u);
    assert(dri_echo_watchdog_poll(&wd, 150u) == 0u);
    assert(dri_echo_watchdog_poll(&wd, 151u) == 0xB042u);
    assert(wd.timeouts_emitted == 1u);

    /* 4d. 10-source BUSY tree + legacy OR-override audit + DebugCtl:9 + TIM_plds clash */
    dri_busy_tree_t bt;
    dri_busy_tree_out_t bo;
    dri_busy_tree_init(&bt, 0x000Fu, 1u); /* strict mask mode */
    bt.legacy_en_rod_busy = 1u;
    /* Slot 8 masked off by BusyEn3=0x000F -> strict mode blocks legacy bypass & warns */
    assert(dri_busy_tree_eval(&bt, 0x0100u, 0u, 10u, &bo) == DRI_OK);
    assert(bo.rod_busy_out == 0u);
    assert(bo.legacy_or_override_warning == 1u);
    assert(bt.legacy_override_warnings == 1u);

    /* DebugCtl:9 SARBdisable masks active slot 0 */
    bt.sarb_disable = 1u;
    assert(dri_busy_tree_eval(&bt, 0x0001u, 0u, 5u, &bo) == DRI_OK);
    assert(bo.rod_busy_out == 0u);
    bt.sarb_disable = 0u;
    assert(dri_busy_tree_eval(&bt, 0x0001u, DRI_BUSY_SRC_FFTV, 25u, &bo) == DRI_OK);
    assert(bo.rod_busy_out == 1u && bo.overall_deadtime_48b == 25u && bo.fftv_deadtime_48b == 25u);

    /* TIM_plds delayed-trigger clash & precedence BCR > FER > TRIG > CAL > ECR > SPARE */
    uint8_t winner = 0u, clash = 0u;
    assert(dri_fast_cmd_clash_check(DRI_FCMD_CAL, 1u, &winner, &clash) == DRI_ERR_CMD_CLASH);
    assert(clash == 1u && winner == DRI_FCMD_TRIG);
    assert(dri_fast_cmd_clash_check(DRI_FCMD_BCR, 1u, &winner, &clash) == DRI_ERR_CMD_CLASH);
    assert(clash == 1u && winner == DRI_FCMD_BCR);
    assert(dri_fast_cmd_clash_check(DRI_FCMD_ECR, 0u, &winner, &clash) == DRI_OK);
    assert(clash == 0u && winner == DRI_FCMD_ECR);
}

static void test_pillar7_draughts_bitboard_allocator(void) {
    /* 1. Exact 1..32 Lees' Guide dark-square corner geometry */
    assert(dri_popcnt64((uint64_t)DRI_DRAUGHTS_EVEN_RANKS) == 16u);
    assert(dri_popcnt64((uint64_t)DRI_DRAUGHTS_ODD_RANKS) == 16u);
    assert((DRI_DRAUGHTS_EVEN_RANKS & DRI_DRAUGHTS_ODD_RANKS) == 0u);
    assert((DRI_DRAUGHTS_EVEN_RANKS | DRI_DRAUGHTS_ODD_RANKS) == 0xFFFFFFFFu);

    /* Single Corners (4, 29) have exactly 1 exit; Double Corners (1, 5, 28, 32) have 2 exits */
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(4u, 1u)) == 1u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(29u, 1u)) == 1u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(1u, 1u)) == 2u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(5u, 1u)) == 2u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(28u, 1u)) == 2u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(32u, 1u)) == 2u);
    /* Interior square 14: 2 forward moves for man, 4 bidirectional moves for King */
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(14u, 0u)) == 2u);
    assert(dri_popcnt64((uint64_t)dri_draughts_diagonal_neighbors(14u, 1u)) == 4u);

    /* 2. Double-Corner King pinning, Single-Corner quarantine, & bipartite parity <= 1 */
    dri_draughts_alloc_t a;
    dri_draughts_init(&a, 0u);
    int32_t k1 = dri_draughts_alloc_slab(&a, 101u, 1u, 0u);
    int32_t k2 = dri_draughts_alloc_slab(&a, 102u, 1u, 0u);
    assert(k1 == 1 && k2 == 5); /* Double Corners 1 (even) and 5 (odd) */
    assert(dri_draughts_parity_delta(&a) == 0);

    int32_t q1 = dri_draughts_alloc_slab(&a, 201u, 0u, 1u);
    int32_t q2 = dri_draughts_alloc_slab(&a, 202u, 0u, 1u);
    assert(q1 == 4 && q2 == 29); /* Single Corners 4 (even) and 29 (odd) */
    assert(dri_draughts_parity_delta(&a) == 0);

    /* Fill remaining 28 squares as streaming men: parity stays within [-1, +1] at every step! */
    for (uint32_t i = 0; i < 28u; ++i) {
        int32_t sq = dri_draughts_alloc_slab(&a, 300u + i, 0u, 0u);
        assert(sq >= 1 && sq <= 32);
        int32_t d = dri_draughts_parity_delta(&a);
        assert(d >= -1 && d <= 1);
    }
    assert(dri_draughts_alloc_slab(&a, 999u, 0u, 0u) == DRI_ERR_FULL);

    /* 3. Law 16-17 Huff forced reclamation never touches pinned Kings */
    assert(dri_draughts_mark_expired(&a, (uint32_t)k1) == DRI_ERR_PROTECTED_KEEP);
    assert(dri_draughts_mark_expired(&a, (uint32_t)q1) == DRI_OK);
    assert(dri_draughts_mark_expired(&a, (uint32_t)q2) == DRI_OK);
    assert(dri_draughts_huff_reclaim(&a) == 2);
    assert(a.huff_reclaims == 2u);
    assert((a.kings_mask & (1u << (k1 - 1))) != 0u);
    assert((a.men_mask & (1u << (q1 - 1))) == 0u);

    /* Refill the 2 reclaimed slots so board is full again (32/32) */
    assert(dri_draughts_alloc_slab(&a, 401u, 0u, 1u) > 0);
    assert(dri_draughts_alloc_slab(&a, 402u, 0u, 1u) > 0);

    /* 4. Atomic 1-for-1 Exchange (zero overshoot) & Law 19 40-Move Thrash Draw Lock */
    dri_draughts_step_age(&a, 10u);
    for (uint32_t step = 0; step < DRI_DRAUGHTS_DRAW_LIMIT; ++step) {
        uint32_t evicted_sq = 0u;
        int32_t nsq = dri_draughts_exchange(&a, 500u + step, 0u, &evicted_sq);
        assert(nsq >= 1 && nsq <= 32);
        assert(evicted_sq >= 1u && evicted_sq <= 32u);
        /* Total active slabs NEVER exceeds 32 (zero temporary overshoot) */
        assert(dri_popcnt64((uint64_t)(a.men_mask | a.kings_mask)) == 32u);
        /* Pinned Kings stay untouched */
        assert((a.kings_mask & (1u << (k1 - 1))) != 0u);
        assert((a.kings_mask & (1u << (k2 - 1))) != 0u);
    }
    assert(a.draw_lock_active == 1u);
    assert(dri_draughts_exchange(&a, 999u, 0u, NULL) == DRI_ERR_DRAW_LOCK);

    /* Crowning a man to King resets the Law 19 40-Move Draw Clock */
    uint32_t first_man = dri_tzcnt64((uint64_t)a.men_mask) + 1u;
    assert(dri_draughts_promote_king(&a, first_man) == DRI_OK);
    assert(a.draw_lock_active == 0u && a.moves_without_progress == 0u && a.promotions == 1u);
}

int main(void) {
    test_core_rtm_and_bdos();
    test_pillar5_intel_ops();
    test_pillar1_memory_pipes();
    test_pillar2_t1a_fftv();
    test_pillar3_t1b_tier_mux();
    test_pillar4_t2_sched_twokey_watchdog_busytree();
    test_pillar7_draughts_bitboard_allocator();
    printf(
        "test_dri_kernel: ALL ZERO-HEAP C99 + 6-PILLAR CERN + DRAUGHTS-32 ALLOCATOR CHECKS PASSED (hw_crc32c=%d)\n",
        dri_intel_has_hw_crc32c()
    );
    return 0;
}
