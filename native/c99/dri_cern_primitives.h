#ifndef ZOE_DRI_CERN_PRIMITIVES_H
#define ZOE_DRI_CERN_PRIMITIVES_H

#include "dri_kernel_abi.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* =========================================================================
 * 1. Intel Willow Cove SSE4.2 Castagnoli CRC-32C + BMI1/BMI2 Bit Scanners
 *    Clean-room C99 synthesis inspired by FELIX Interlaken CRC-32C,
 *    ABCN zero_supp2_matt prefix peel-off, BCM edge scan, & parseBuffer.
 * ========================================================================= */

uint32_t dri_crc32c_sw(uint32_t crc_init, const uint8_t *data, size_t len);
uint32_t dri_crc32c_hw(uint32_t crc_init, const uint8_t *data, size_t len);
int      dri_crc32c_has_hw_accel(void);

/* Extract lowest-set bit indices from a 64-bit mask using TZCNT/BLSR. */
uint32_t dri_bmi2_scan_mask64(uint64_t mask, uint8_t *out_indices, uint32_t max_out);

/* Branchless rising/falling edge pulse bounds (first/last set bit via TZCNT/LZCNT). */
typedef struct {
    uint8_t  valid;
    uint8_t  first_bit;
    uint8_t  last_bit;
    uint8_t  width;
    uint8_t  popcount;
    uint64_t rising_edges;
    uint64_t falling_edges;
} dri_edge_scan_t;

void dri_bmi2_edge_scan64(uint64_t prev_word, uint64_t curr_word, dri_edge_scan_t *out);

/* Circular 64-bit wraparound bitfield extraction (0..32 bits, parseBuffer/hawaiiFIFO). */
uint32_t dri_bmi2_wrap_extract64(uint64_t window, uint32_t rd_bit, uint32_t width);

/* Fast superlevel A_tau(p) bitmask builder (n <= 64) for BMI2 O(k) peel-off. */
uint32_t dri_a_tau_bitmask_f64(const double *probs, uint32_t n, double tau, uint64_t *out_mask);

/* =========================================================================
 * 2. Wupper 1-Bit Parity Lock-Free SPSC Ring + MSG_LIST Torn-Write Guard
 *    64-byte Willow Cove cache-line isolated producer/consumer states.
 * ========================================================================= */

typedef struct __attribute__((aligned(64))) {
    uint32_t magic;
    uint32_t seq_id;
    uint16_t head_len;
    uint16_t opcode;
    uint8_t  payload[DRI_SPSC_PAYLOAD_MAX]; /* 48 B -> total 64 B slot = 1 cache line */
    uint16_t tail_len;
    uint16_t flags;
    uint32_t crc32c;
} dri_spsc_slot_t;

/* Compile-time proof that each ring slot is aligned cleanly to cache lines (<= 128 B). */
typedef char dri_spsc_slot_size_check[(sizeof(dri_spsc_slot_t) == 64u || sizeof(dri_spsc_slot_t) == 128u) ? 1 : -1];

typedef struct {
    /* Producer cache line (even_wr in bit 16, wr_idx in bits 5:0). */
    uint32_t wr_state __attribute__((aligned(64)));
    uint32_t push_count;
    uint32_t full_rejects;
    uint32_t xoff_events;

    /* Consumer cache line (even_rd in bit 16, rd_idx in bits 5:0). */
    uint32_t rd_state __attribute__((aligned(64)));
    uint32_t pop_count;
    uint32_t torn_rejects;
    uint32_t crc_rejects;

    dri_spsc_slot_t slots[DRI_SPSC_RING_SLOTS] __attribute__((aligned(64)));
} dri_spsc_ring_t;

void     dri_spsc_init(dri_spsc_ring_t *r);
uint32_t dri_spsc_occupancy(const dri_spsc_ring_t *r);
int      dri_spsc_is_full(const dri_spsc_ring_t *r);
int      dri_spsc_is_empty(const dri_spsc_ring_t *r);
int      dri_spsc_is_xoff(const dri_spsc_ring_t *r);
uint32_t dri_spsc_contiguous_readable(const dri_spsc_ring_t *r);
int32_t  dri_spsc_push(dri_spsc_ring_t *r, uint32_t seq_id, uint16_t opcode,
                       const uint8_t *payload, uint16_t len);
int32_t  dri_spsc_pop(dri_spsc_ring_t *r, uint32_t *out_seq_id, uint16_t *out_opcode,
                      uint8_t *out_payload, uint16_t max_len, uint16_t *out_len);

/* =========================================================================
 * 3. TIM FFTV O(1) Bandpass Periodic-Loop Resonance Veto
 *    Prevents resonant oscillatory tool/LLM loops while preserving trace IDs.
 * ========================================================================= */

typedef struct {
    uint32_t period_min;
    uint32_t period_max;
    uint32_t tolerance;
    uint32_t rollover_period;
    uint32_t match_threshold;
    uint32_t veto_hold_ticks;
    uint32_t emergency_grace_events;
    uint8_t  run_mode;          /* 0 = standalone (KILL), 1 = run_mode (BUSY) */
    uint8_t  fast_decay;        /* 0 = -1 on miss, 1 = -2 on miss (TIM v49) */
    uint8_t  override_disable;  /* explicit audited kill-switch (TIM v5d) */

    /* Runtime state */
    uint8_t  has_prev_ts;
    uint8_t  has_prev_dt;
    uint8_t  veto_active;
    uint8_t  emergency_latched;
    uint64_t last_ts;
    uint32_t prev_dt;
    uint32_t match_count;
    uint32_t veto_remaining;
    uint32_t ignored_busy_events;
    uint64_t total_veto_ticks;
    uint64_t total_veto_events;
} dri_fftv_t;

int32_t dri_fftv_init(dri_fftv_t *f, uint32_t period_min, uint32_t period_max,
                      uint32_t tolerance, uint32_t rollover_period,
                      uint32_t match_threshold, uint32_t veto_hold_ticks,
                      uint32_t emergency_grace_events, uint8_t run_mode,
                      uint8_t fast_decay);
int32_t dri_fftv_observe(dri_fftv_t *f, uint64_t now_tick);
void    dri_fftv_step_idle(dri_fftv_t *f, uint32_t elapsed_ticks);

/* =========================================================================
 * 4. TIM3C Glitch-Free 3-Tier Cross-Coupled Failover + 2-Phase Quiesce
 *    Guarantees popcount(active_mask) <= 1 at every tick + pipeline drain.
 * ========================================================================= */

typedef struct {
    uint8_t  active_mask;        /* bit 0=PRIMARY, bit 1=SECONDARY, bit 2=FALLBACK */
    uint8_t  active_tier;        /* dri_tier_id_t */
    uint8_t  target_tier;        /* dri_tier_id_t */
    uint8_t  tier_stable;        /* 0 during Phase 1 (1/8), 1 during Phase 2 (7/8) & steady */
    uint8_t  switch_busy;        /* 1 during Phase 1 + Phase 2 quiesce */
    uint32_t holdoff_total;      /* total quiesce ticks (must be >= 8) */
    uint32_t holdoff_remaining;
    uint32_t switch_count;
} dri_tier_switch_t;

int32_t dri_tier_init(dri_tier_switch_t *s, uint32_t holdoff_total);
void    dri_tier_step(dri_tier_switch_t *s, uint8_t primary_ok, uint8_t secondary_ok,
                      uint8_t fallback_ok);

/* =========================================================================
 * 5. TIM3C 16-Channel Masked BUSY Aggregator (Sliding-Window + Override Audit)
 * ========================================================================= */

typedef struct {
    uint16_t channel_mask;            /* 1 = channel enabled */
    uint16_t sustained_threshold;     /* exact consecutive cycles -> sustained stall */
    uint8_t  strict_no_legacy_or;     /* 1 = forbid coarse override of disabled channels */
    uint16_t live_masked;
    uint16_t sticky_latch;            /* single-cycle transient OR latch (clear-on-read) */
    uint16_t sustained_mask;          /* exact sliding-window sustained stall bitmap */
    uint16_t run_len[DRI_BUSY_CHANNELS];
    uint64_t cumulative_busy_ticks;
    uint32_t override_conflicts;
} dri_busy_agg_t;

int32_t dri_busy_init(dri_busy_agg_t *b, uint16_t channel_mask,
                      uint16_t sustained_threshold, uint8_t strict_no_legacy_or);
int32_t dri_busy_sample(dri_busy_agg_t *b, uint16_t raw_busy_bits,
                        uint16_t legacy_override_bits, uint8_t *out_busy);
uint16_t dri_busy_read_clear_latch(dri_busy_agg_t *b);

/* =========================================================================
 * 6. HCC 4-Class Weighted Arbiter + Credit Hysteresis + Bark Watchdog + Two-Key
 * ========================================================================= */

typedef struct {
    uint8_t  weight_right;
    uint8_t  weight_left;
    uint32_t max_eof_ticks;      /* prevents ll_syncmux_ctrl unbounded WaitEOF deadlock */
    uint8_t  current_grant;      /* dri_arb_class_t */
    uint8_t  rr_prefer_left;     /* toggles between RIGHT and LEFT after quantum */
    uint8_t  quantum_used;
    uint32_t hold_ticks;
    uint32_t eof_preemptions;
} dri_arbiter_t;

int32_t dri_arbiter_init(dri_arbiter_t *a, uint8_t weight_right, uint8_t weight_left,
                         uint32_t max_eof_ticks);
uint8_t dri_arbiter_step(dri_arbiter_t *a, uint8_t req_high, uint8_t req_right,
                         uint8_t req_left, uint8_t req_low, uint8_t current_eof);

typedef struct {
    uint32_t max_credits;
    uint32_t busy_on;
    uint32_t busy_off;
    uint32_t outstanding;
    uint8_t  busy;
    uint32_t sat_high_hits;
    uint32_t sat_low_hits;
} dri_credit_hyst_t;

int32_t dri_credit_init(dri_credit_hyst_t *c, uint32_t max_credits,
                        uint32_t busy_on, uint32_t busy_off);
uint8_t dri_credit_step(dri_credit_hyst_t *c, uint8_t req_issued, uint8_t resp_seen);

typedef struct {
    uint32_t warn_ticks;
    uint32_t bark_ticks;
    uint8_t  armed;
    uint16_t active_opcode;
    uint32_t elapsed;
    uint32_t warn_count;
    uint32_t bark_count;
} dri_watchdog_t;

int32_t dri_watchdog_init(dri_watchdog_t *w, uint32_t warn_ticks, uint32_t bark_ticks);
void    dri_watchdog_arm(dri_watchdog_t *w, uint16_t opcode);
void    dri_watchdog_ack(dri_watchdog_t *w);
/* Returns 0=OK, 1=WARNING, DRI_ERR_WATCHDOG_BARK (-16) with *out_bark_code = 0xB000|(op&0x0FFF). */
int32_t dri_watchdog_tick(dri_watchdog_t *w, uint16_t *out_bark_code);

typedef struct {
    uint32_t global_arm_magic;
    uint32_t channel_arm_mask;
    uint32_t denied_attempts;
    uint32_t authorized_actions;
} dri_twokey_t;

void    dri_twokey_init(dri_twokey_t *t);
void    dri_twokey_set_global(dri_twokey_t *t, uint32_t magic);
void    dri_twokey_set_channels(dri_twokey_t *t, uint32_t mask);
int32_t dri_twokey_authorize(dri_twokey_t *t, uint8_t channel_bit);

/* =========================================================================
 * 7. ABCN Self-Scrubbing 2-of-3 Bitwise TMR + LCB Hysteresis Lock + BCM Forensic Ring
 * ========================================================================= */

typedef struct {
    uint32_t r0;
    uint32_t r1;
    uint32_t r2;
    uint32_t seu_events;
} dri_tmr32_t;

void     dri_tmr32_write(dri_tmr32_t *t, uint32_t val);
uint32_t dri_tmr32_read_and_scrub(dri_tmr32_t *t, uint32_t *out_seu_mask);

typedef struct {
    uint32_t lock_max;
    uint32_t count;
    uint8_t  locked;
    uint32_t lock_drops;
} dri_hyst_lock_t;

int32_t dri_hyst_lock_init(dri_hyst_lock_t *h, uint32_t lock_max);
uint8_t dri_hyst_lock_step(dri_hyst_lock_t *h, uint8_t sample_ok);

typedef struct {
    uint64_t tick;
    uint32_t code;
    uint32_t arg0;
    uint32_t arg1;
} dri_forensic_rec_t;

typedef struct {
    uint8_t            frozen;
    uint32_t           write_idx;
    uint32_t           count;
    uint64_t           dropped_after_freeze;
    dri_forensic_rec_t records[DRI_FORENSIC_SLOTS];
} dri_forensic_ring_t;

void     dri_forensic_init(dri_forensic_ring_t *f);
int      dri_forensic_record(dri_forensic_ring_t *f, uint64_t tick, uint32_t code,
                             uint32_t arg0, uint32_t arg1);
void     dri_forensic_freeze(dri_forensic_ring_t *f);
uint32_t dri_forensic_snapshot(const dri_forensic_ring_t *f, dri_forensic_rec_t *out_buf,
                               uint32_t max_out);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_CERN_PRIMITIVES_H */
