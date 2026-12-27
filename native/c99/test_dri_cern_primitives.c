#include "dri_cern_primitives.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_crc32c_and_bmi2(void) {
    /* RFC 3720 / Castagnoli standard check vector "123456789" == 0xE3069283 */
    const uint8_t check_vec[9] = {'1','2','3','4','5','6','7','8','9'};
    uint32_t sw = dri_crc32c_sw(0u, check_vec, sizeof(check_vec));
    uint32_t hw = dri_crc32c_hw(0u, check_vec, sizeof(check_vec));
    assert(sw == 0xE3069283u);
    assert(hw == 0xE3069283u);

    /* Bit-exact parity across lengths 0..64 */
    uint8_t buf[64];
    for (size_t i = 0u; i < sizeof(buf); ++i) {
        buf[i] = (uint8_t)((i * 37u + 13u) & 0xFFu);
    }
    for (size_t len = 0u; len <= sizeof(buf); ++len) {
        assert(dri_crc32c_sw(0u, buf, len) == dri_crc32c_hw(0u, buf, len));
    }

    /* BMI2 sparse superlevel bitmask peel-off */
    double probs[8] = {0.02, 0.31, 0.05, 0.28, 0.01, 0.19, 0.04, 0.10};
    uint64_t mask = 0ull;
    uint32_t a_tau = dri_a_tau_bitmask_f64(probs, 8u, 0.15, &mask);
    assert(a_tau == 3u);
    assert(mask == ((1ull << 1u) | (1ull << 3u) | (1ull << 5u)));
    uint8_t idxs[8];
    uint32_t scanned = dri_bmi2_scan_mask64(mask, idxs, 8u);
    assert(scanned == 3u && idxs[0] == 1u && idxs[1] == 3u && idxs[2] == 5u);

    /* BCM edge scan */
    dri_edge_scan_t es;
    dri_bmi2_edge_scan64(0x00F0ull, 0x03C0ull, &es);
    assert(es.valid == 1u);
    assert(es.first_bit == 6u && es.last_bit == 9u && es.width == 4u && es.popcount == 4u);
    assert(es.rising_edges == 0x0300ull);
    assert(es.falling_edges == 0x0030ull);

    /* Circular wraparound bitfield extraction across bit 63 -> bit 0 */
    uint64_t win = (0xAull << 60u) | 0x5ull; /* bits 60..63 = 0xA, bits 0..3 = 0x5 */
    uint32_t ext = dri_bmi2_wrap_extract64(win, 60u, 8u);
    assert(ext == 0x5Au);
}

static void test_wupper_spsc_ring_and_torn_write(void) {
    dri_spsc_ring_t r;
    dri_spsc_init(&r);
    assert(dri_spsc_is_empty(&r) == 1);
    assert(dri_spsc_is_full(&r) == 0);

    /* Fill all 64 slots cleanly (zero wasted slots via 1-bit parity) */
    for (uint32_t i = 0u; i < DRI_SPSC_RING_SLOTS; ++i) {
        uint8_t msg[4] = {(uint8_t)i, 0xAAu, 0x55u, (uint8_t)(i ^ 0xFFu)};
        assert(dri_spsc_push(&r, i + 100u, (uint16_t)(0x0100u + i), msg, 4u) == DRI_OK);
    }
    assert(dri_spsc_is_full(&r) == 1);
    assert(dri_spsc_is_xoff(&r) == 1);
    assert(dri_spsc_occupancy(&r) == DRI_SPSC_RING_SLOTS);
    assert(r.xoff_events >= 1u);

    /* Negative test (fixes hcc_syncFifo/lcb_syncFifo overflow wrap bug): push #65 rejected */
    uint8_t extra[2] = {1u, 2u};
    assert(dri_spsc_push(&r, 999u, 0x01u, extra, 2u) == DRI_ERR_RING_FULL);
    assert(dri_spsc_occupancy(&r) == DRI_SPSC_RING_SLOTS);
    assert(r.full_rejects == 1u);

    /* Pop 40 slots, push 40 across wraparound boundary, verify contiguous readable slice */
    uint8_t out[DRI_SPSC_PAYLOAD_MAX];
    for (uint32_t i = 0u; i < 40u; ++i) {
        uint32_t seq = 0u;
        uint16_t op = 0u, len = 0u;
        assert(dri_spsc_pop(&r, &seq, &op, out, sizeof(out), &len) == DRI_OK);
        assert(seq == i + 100u && op == (uint16_t)(0x0100u + i) && len == 4u && out[0] == (uint8_t)i);
    }
    assert(dri_spsc_contiguous_readable(&r) == 24u); /* slots 40..63 without wrap */

    for (uint32_t i = 0u; i < 40u; ++i) {
        uint8_t msg[2] = {(uint8_t)(i + 1u), 0xCCu};
        assert(dri_spsc_push(&r, 200u + i, 0x0200u, msg, 2u) == DRI_OK);
    }
    assert(dri_spsc_is_full(&r) == 1);
    assert(dri_spsc_contiguous_readable(&r) == 24u);

    /* Inject torn write (head_len != tail_len) on slot 40 and CRC bitflip on slot 41 */
    r.slots[40].tail_len = 99u;
    r.slots[41].payload[0] ^= 0x01u;
    uint32_t seq = 0u;
    uint16_t op = 0u, len = 0u;
    assert(dri_spsc_pop(&r, &seq, &op, out, sizeof(out), &len) == DRI_ERR_TORN_WRITE);
    assert(dri_spsc_pop(&r, &seq, &op, out, sizeof(out), &len) == DRI_ERR_CRC_MISMATCH);
    assert(r.torn_rejects == 1u && r.crc_rejects == 1u);
}

static void test_fftv_resonant_loop_veto(void) {
    dri_fftv_t f;
    /* Negative test (TIM v36 bug): swapped period_min >= period_max must fail */
    assert(dri_fftv_init(&f, 200u, 100u, 5u, 250u, 4u, 50u, 2u, 1u, 0u) == DRI_ERR_PARAM_ORDER);

    /* Valid RUN_MODE FFTV: bandpass [20, 200], tol 3, match_threshold 3, hold 100, grace 1 */
    assert(dri_fftv_init(&f, 20u, 200u, 3u, 250u, 3u, 100u, 1u, 1u, 0u) == DRI_OK);

    /* Benign high-freq burst (< period_min=20) passes */
    uint64_t t = 1000u;
    assert(dri_fftv_observe(&f, t) == DRI_FFTV_PASS_VAL);
    assert(dri_fftv_observe(&f, t + 5u) == DRI_FFTV_PASS_VAL);
    assert(dri_fftv_observe(&f, t + 10u) == DRI_FFTV_PASS_VAL);
    assert(f.match_count == 0u);

    /* Resonant periodic burst (period ~50 inside [20,200]) triggers BUSY on 3rd match */
    t += 60u;
    assert(dri_fftv_observe(&f, t) == DRI_FFTV_PASS_VAL);       /* sets prev_dt=50 */
    assert(dri_fftv_observe(&f, t + 50u) == DRI_FFTV_PASS_VAL); /* match 1 */
    assert(dri_fftv_observe(&f, t + 101u) == DRI_FFTV_PASS_VAL);/* match 2 (diff=1 <= 3) */
    assert(dri_fftv_observe(&f, t + 150u) == DRI_FFTV_BUSY_VAL);/* match 3 -> VETO BUSY */
    assert(f.veto_active == 1u);

    /* Upstream ignoring BUSY past grace=1 escalates to sticky Local Emergency Action */
    assert(dri_fftv_observe(&f, t + 160u) == DRI_FFTV_BUSY_VAL);      /* ignored 1 (within grace) */
    assert(dri_fftv_observe(&f, t + 170u) == DRI_FFTV_EMERGENCY_VAL); /* ignored 2 -> EMERGENCY */
    assert(f.emergency_latched == 1u);
}

static void test_tier_failover_and_busy_agg(void) {
    dri_tier_switch_t sw;
    assert(dri_tier_init(&sw, 16u) == DRI_OK);
    assert(sw.switch_busy == 1u && sw.tier_stable == 0u);

    /* Exhaustively check mutual exclusion across multi-tier failover sequence */
    const uint8_t seq[5][3] = {
        {1u, 1u, 1u}, /* Cloud OK */
        {0u, 1u, 1u}, /* Cloud fails -> Local Qwen4 */
        {0u, 0u, 1u}, /* Local fails -> Offline Gear-1 Eliza */
        {1u, 0u, 1u}, /* Cloud recovers */
        {0u, 0u, 0u}, /* All down -> NONE fail-closed */
    };
    for (int phase = 0; phase < 5; ++phase) {
        for (int tick = 0; tick < 20; ++tick) {
            dri_tier_step(&sw, seq[phase][0], seq[phase][1], seq[phase][2]);
            uint32_t pc = (uint32_t)__builtin_popcount((unsigned)sw.active_mask);
            assert(pc <= 1u); /* HARD INVARIANT: two tiers can NEVER overlap */
        }
        if (phase < 4) {
            assert(sw.switch_busy == 0u && sw.tier_stable == 1u);
        } else {
            assert(sw.switch_busy == 1u && sw.active_tier == DRI_TIER_NONE_VAL);
        }
    }

    /* TIM3C BUSY aggregator: exact sliding-window threshold + legacy OR override trap */
    dri_busy_agg_t b;
    assert(dri_busy_init(&b, 0x000Fu, 3u, 1u) == DRI_OK);
    uint8_t busy = 0u;
    /* Legacy override bit 4 conflicts with disabled channel 4 -> rejected fail-closed */
    assert(dri_busy_sample(&b, 0x0010u, 0x0010u, &busy) == DRI_ERR_POLICY_OVERRIDE);
    assert(busy == 1u && b.override_conflicts == 1u);

    /* Exact 3-cycle sliding window on channel 2 (zero 16-31 cycle phase aliasing) */
    assert(dri_busy_sample(&b, 0x0004u, 0u, &busy) == DRI_OK && busy == 1u && b.sustained_mask == 0u);
    assert(dri_busy_sample(&b, 0x0004u, 0u, &busy) == DRI_OK && b.sustained_mask == 0u);
    assert(dri_busy_sample(&b, 0x0004u, 0u, &busy) == DRI_OK && b.sustained_mask == 0x0004u);
    assert(dri_busy_read_clear_latch(&b) == 0x0004u);
    assert(dri_busy_read_clear_latch(&b) == 0u);
}

static void test_arbiter_credit_watchdog_twokey_tmr_forensic(void) {
    /* HCC 4-class arbiter + WaitEOF starvation preemption */
    dri_arbiter_t a;
    assert(dri_arbiter_init(&a, 2u, 1u, 3u) == DRI_OK);
    /* HIGH wins immediately */
    assert(dri_arbiter_step(&a, 1u, 1u, 1u, 1u, 0u) == DRI_ARB_HIGH_VAL);
    /* Held atomically while current_eof=0 for 2 ticks, then preempted on tick 3 (no deadlock!) */
    assert(dri_arbiter_step(&a, 0u, 1u, 0u, 0u, 0u) == DRI_ARB_HIGH_VAL);
    assert(dri_arbiter_step(&a, 0u, 1u, 0u, 0u, 0u) == DRI_ARB_HIGH_VAL);
    assert(dri_arbiter_step(&a, 0u, 1u, 0u, 0u, 0u) == DRI_ARB_RIGHT_VAL);
    assert(a.eof_preemptions == 1u);
    /* Work-conserving yield: RIGHT held bus solo, so LEFT gets fair turn on next contention */
    assert(dri_arbiter_step(&a, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_LEFT_VAL);
    assert(dri_arbiter_step(&a, 0u, 0u, 0u, 1u, 1u) == DRI_ARB_LOW_VAL);

    /* Dedicated 2:1 weighted quantum check under sustained RIGHT+LEFT contention (R, R, L, R, R, L) */
    dri_arbiter_t a2;
    assert(dri_arbiter_init(&a2, 2u, 1u, 4u) == DRI_OK);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_RIGHT_VAL);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_RIGHT_VAL);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_LEFT_VAL);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_RIGHT_VAL);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_RIGHT_VAL);
    assert(dri_arbiter_step(&a2, 0u, 1u, 1u, 1u, 1u) == DRI_ARB_LEFT_VAL);

    /* HSIO ro_unit_stat credit hysteresis */
    dri_credit_hyst_t c;
    assert(dri_credit_init(&c, 8u, 5u, 2u) == DRI_OK);
    for (int i = 0; i < 5; ++i) {
        dri_credit_step(&c, 1u, 0u);
    }
    assert(c.busy == 1u && c.outstanding == 5u);
    dri_credit_step(&c, 0u, 1u); /* 4 -> still busy (hysteresis!) */
    assert(c.busy == 1u);
    dri_credit_step(&c, 0u, 1u); /* 3 -> still busy */
    assert(c.busy == 1u);
    dri_credit_step(&c, 0u, 1u); /* 2 -> busy clears */
    assert(c.busy == 0u);

    /* SPECS warn + HSIO 0xBnnn bark watchdog */
    dri_watchdog_t w;
    assert(dri_watchdog_init(&w, 2u, 4u) == DRI_OK);
    dri_watchdog_arm(&w, 0x0050u);
    uint16_t bark = 0u;
    assert(dri_watchdog_tick(&w, &bark) == DRI_OK);
    assert(dri_watchdog_tick(&w, &bark) == 1); /* warning phase */
    assert(dri_watchdog_tick(&w, &bark) == DRI_OK);
    assert(dri_watchdog_tick(&w, &bark) == DRI_ERR_WATCHDOG_BARK);
    assert(bark == 0xB050u);

    /* HCC two-key interlock */
    dri_twokey_t tk;
    dri_twokey_init(&tk);
    dri_twokey_set_channels(&tk, 1u << 3u);
    assert(dri_twokey_authorize(&tk, 3u) == DRI_ERR_TWOKEY_DISARMED); /* missing global magic */
    dri_twokey_set_global(&tk, DRI_TWOKEY_ARM_MAGIC);
    assert(dri_twokey_authorize(&tk, 4u) == DRI_ERR_TWOKEY_DISARMED); /* wrong channel */
    assert(dri_twokey_authorize(&tk, 3u) == DRI_OK);

    /* ABCN self-scrubbing 2-of-3 TMR voter */
    dri_tmr32_t tmr;
    dri_tmr32_write(&tmr, 0xCAFEBABEu);
    tmr.r1 ^= 0x00001000u; /* inject single-bit upset into replica 1 */
    uint32_t seu_mask = 0u;
    assert(dri_tmr32_read_and_scrub(&tmr, &seu_mask) == 0xCAFEBABEu);
    assert(seu_mask == 0x00001000u && tmr.seu_events == 1u);
    /* Second read confirms replica 1 was scrubbed cleanly */
    assert(dri_tmr32_read_and_scrub(&tmr, &seu_mask) == 0xCAFEBABEu);
    assert(seu_mask == 0u);

    /* LCB saturating hysteresis lock/drop */
    dri_hyst_lock_t hl;
    assert(dri_hyst_lock_init(&hl, 3u) == DRI_OK);
    assert(dri_hyst_lock_step(&hl, 1u) == 0u);
    assert(dri_hyst_lock_step(&hl, 1u) == 0u);
    assert(dri_hyst_lock_step(&hl, 1u) == 1u); /* locked */
    assert(dri_hyst_lock_step(&hl, 0u) == 1u); /* single glitch does not flap lock */
    assert(dri_hyst_lock_step(&hl, 0u) == 1u);
    assert(dri_hyst_lock_step(&hl, 0u) == 0u && hl.lock_drops == 1u);

    /* BCM freeze-on-abort forensic ring */
    dri_forensic_ring_t fr;
    dri_forensic_init(&fr);
    for (uint32_t i = 0u; i < 80u; ++i) {
        assert(dri_forensic_record(&fr, 100u + i, i, i * 2u, 0u) == 1);
    }
    dri_forensic_freeze(&fr);
    assert(dri_forensic_record(&fr, 999u, 999u, 0u, 0u) == 0);
    assert(fr.dropped_after_freeze == 1u);
    dri_forensic_rec_t snap[8];
    uint32_t n = dri_forensic_snapshot(&fr, snap, 8u);
    assert(n == 8u && snap[0].code == 72u && snap[7].code == 79u);
}

int main(void) {
    assert(DRI_ADVISORY_ONLY == 1);
    assert(DRI_CLINICAL_ACTION_AUTHORIZED == 0);
    assert(DRI_SENTIENCE_CLAIMED == 0);
    assert(DRI_L5_AGI_QUALIFIED == 0);

    test_crc32c_and_bmi2();
    test_wupper_spsc_ring_and_torn_write();
    test_fftv_resonant_loop_veto();
    test_tier_failover_and_busy_agg();
    test_arbiter_credit_watchdog_twokey_tmr_forensic();

    printf("test_dri_cern_primitives: ALL ZERO-HEAP C99 + INTEL ISA CHECKS PASSED "
           "(sse42_crc32c_hw=%d, abi=%s)\n",
           dri_crc32c_has_hw_accel(), DRI_ABI_VERSION_STR);
    return 0;
}
