#include "dri_cern_primitives.h"

#include <string.h>

/* =========================================================================
 * 1. Intel Willow Cove SSE4.2 Castagnoli CRC-32C + BMI1/BMI2 Bit Scanners
 * ========================================================================= */

uint32_t dri_crc32c_sw(uint32_t crc_init, const uint8_t *data, size_t len) {
    uint32_t crc = ~crc_init;
    if (data == NULL && len > 0u) {
        return 0u;
    }
    for (size_t i = 0u; i < len; ++i) {
        crc ^= (uint32_t)data[i];
        for (int b = 0; b < 8; ++b) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1u) ^ (0x82F63B78u & mask);
        }
    }
    return ~crc;
}

int dri_crc32c_has_hw_accel(void) {
#if defined(__SSE4_2__) && (defined(__x86_64__) || defined(_M_X64))
    return 1;
#else
    return 0;
#endif
}

uint32_t dri_crc32c_hw(uint32_t crc_init, const uint8_t *data, size_t len) {
    if (data == NULL && len > 0u) {
        return 0u;
    }
#if defined(__SSE4_2__) && (defined(__x86_64__) || defined(_M_X64))
    uint64_t crc = (uint64_t)(~crc_init);
    size_t i = 0u;
    while (i + 8u <= len) {
        uint64_t word = 0u;
        memcpy(&word, data + i, sizeof(word));
        crc = __builtin_ia32_crc32di(crc, word);
        i += 8u;
    }
    uint32_t crc32 = (uint32_t)crc;
    while (i < len) {
        crc32 = __builtin_ia32_crc32qi(crc32, data[i]);
        i += 1u;
    }
    return ~crc32;
#else
    return dri_crc32c_sw(crc_init, data, len);
#endif
}

static uint32_t dri_ctz64(uint64_t v) {
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_ctzll(v);
#else
    uint32_t n = 0u;
    while ((v & 1ull) == 0ull) {
        v >>= 1u;
        n += 1u;
    }
    return n;
#endif
}

static uint32_t dri_clz64(uint64_t v) {
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_clzll(v);
#else
    uint32_t n = 0u;
    while ((v & (1ull << 63u)) == 0ull) {
        v <<= 1u;
        n += 1u;
    }
    return n;
#endif
}

static uint32_t dri_popcnt64(uint64_t v) {
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_popcountll(v);
#else
    uint32_t c = 0u;
    while (v != 0ull) {
        v &= (v - 1ull);
        c += 1u;
    }
    return c;
#endif
}

uint32_t dri_bmi2_scan_mask64(uint64_t mask, uint8_t *out_indices, uint32_t max_out) {
    uint32_t count = 0u;
    while (mask != 0ull) {
        uint32_t bit = dri_ctz64(mask);
        if (out_indices != NULL && count < max_out) {
            out_indices[count] = (uint8_t)bit;
        }
        count += 1u;
        mask &= (mask - 1ull); /* Compiles to single BLSR on Willow Cove BMI1 */
    }
    return count;
}

void dri_bmi2_edge_scan64(uint64_t prev_word, uint64_t curr_word, dri_edge_scan_t *out) {
    if (out == NULL) {
        return;
    }
    memset(out, 0, sizeof(*out));
    out->rising_edges = (~prev_word) & curr_word;
    out->falling_edges = prev_word & (~curr_word);
    if (curr_word != 0ull) {
        uint32_t first = dri_ctz64(curr_word);
        uint32_t last = 63u - dri_clz64(curr_word);
        out->valid = 1u;
        out->first_bit = (uint8_t)first;
        out->last_bit = (uint8_t)last;
        out->width = (uint8_t)((last - first) + 1u);
        out->popcount = (uint8_t)dri_popcnt64(curr_word);
    }
}

uint32_t dri_bmi2_wrap_extract64(uint64_t window, uint32_t rd_bit, uint32_t width) {
    if (width == 0u || width > 32u) {
        return 0u;
    }
    uint32_t shift = rd_bit & 63u;
    /* Circular right-rotate places rd_bit at bit 0 cleanly without branching across wrap. */
    uint64_t rotated = (shift == 0u) ? window : ((window >> shift) | (window << (64u - shift)));
    uint64_t mask = (width == 32u) ? 0xFFFFFFFFull : ((1ull << width) - 1ull);
    return (uint32_t)(rotated & mask);
}

uint32_t dri_a_tau_bitmask_f64(const double *probs, uint32_t n, double tau, uint64_t *out_mask) {
    uint64_t mask = 0ull;
    if (probs == NULL) {
        if (out_mask != NULL) {
            *out_mask = 0ull;
        }
        return 0u;
    }
    uint32_t limit = (n > 64u) ? 64u : n;
    for (uint32_t i = 0u; i < limit; ++i) {
        if (probs[i] > tau) {
            mask |= (1ull << i);
        }
    }
    if (out_mask != NULL) {
        *out_mask = mask;
    }
    return dri_popcnt64(mask);
}

/* =========================================================================
 * 2. Wupper 1-Bit Parity Lock-Free SPSC Ring + MSG_LIST Torn-Write Guard
 * ========================================================================= */

#define DRI_SPSC_IDX_MASK  (DRI_SPSC_RING_SLOTS - 1u)
#define DRI_SPSC_EVEN_BIT  (1u << 16u)

static uint32_t spsc_load_acq(const uint32_t *ptr) {
    return __atomic_load_n(ptr, __ATOMIC_ACQUIRE);
}

static void spsc_store_rel(uint32_t *ptr, uint32_t val) {
    __atomic_store_n(ptr, val, __ATOMIC_RELEASE);
}

void dri_spsc_init(dri_spsc_ring_t *r) {
    if (r == NULL) {
        return;
    }
    memset(r, 0, sizeof(*r));
}

uint32_t dri_spsc_occupancy(const dri_spsc_ring_t *r) {
    if (r == NULL) {
        return 0u;
    }
    uint32_t w = spsc_load_acq(&r->wr_state);
    uint32_t rd = spsc_load_acq(&r->rd_state);
    uint32_t wi = w & DRI_SPSC_IDX_MASK;
    uint32_t ri = rd & DRI_SPSC_IDX_MASK;
    uint32_t we = (w & DRI_SPSC_EVEN_BIT) != 0u;
    uint32_t re = (rd & DRI_SPSC_EVEN_BIT) != 0u;
    if (wi == ri) {
        return (we == re) ? 0u : DRI_SPSC_RING_SLOTS;
    }
    return (wi - ri) & DRI_SPSC_IDX_MASK;
}

int dri_spsc_is_full(const dri_spsc_ring_t *r) {
    return dri_spsc_occupancy(r) >= DRI_SPSC_RING_SLOTS;
}

int dri_spsc_is_empty(const dri_spsc_ring_t *r) {
    return dri_spsc_occupancy(r) == 0u;
}

int dri_spsc_is_xoff(const dri_spsc_ring_t *r) {
    return dri_spsc_occupancy(r) >= (DRI_SPSC_RING_SLOTS - 1u);
}

uint32_t dri_spsc_contiguous_readable(const dri_spsc_ring_t *r) {
    if (r == NULL) {
        return 0u;
    }
    uint32_t occ = dri_spsc_occupancy(r);
    if (occ == 0u) {
        return 0u;
    }
    uint32_t ri = spsc_load_acq(&r->rd_state) & DRI_SPSC_IDX_MASK;
    uint32_t to_end = DRI_SPSC_RING_SLOTS - ri;
    return (occ < to_end) ? occ : to_end;
}

static uint32_t spsc_slot_crc(const dri_spsc_slot_t *slot) {
    /* CRC over all bytes preceding crc32c field. */
    return dri_crc32c_hw(0u, (const uint8_t *)slot, offsetof(dri_spsc_slot_t, crc32c));
}

int32_t dri_spsc_push(dri_spsc_ring_t *r, uint32_t seq_id, uint16_t opcode,
                      const uint8_t *payload, uint16_t len) {
    if (r == NULL || len > DRI_SPSC_PAYLOAD_MAX || (len > 0u && payload == NULL)) {
        return DRI_ERR_INVALID;
    }
    if (dri_spsc_is_full(r)) {
        r->full_rejects += 1u;
        return DRI_ERR_RING_FULL;
    }

    uint32_t w = spsc_load_acq(&r->wr_state);
    uint32_t wi = w & DRI_SPSC_IDX_MASK;
    uint32_t we = w & DRI_SPSC_EVEN_BIT;

    dri_spsc_slot_t *slot = &r->slots[wi];
    memset(slot, 0, sizeof(*slot));
    slot->magic = DRI_MSG_LIST_MAGIC;
    slot->seq_id = seq_id;
    slot->head_len = len;
    slot->opcode = opcode;
    if (len > 0u) {
        memcpy(slot->payload, payload, len);
    }
    slot->tail_len = len;
    slot->flags = 0u;
    slot->crc32c = spsc_slot_crc(slot);

    uint32_t next_wi = (wi + 1u) & DRI_SPSC_IDX_MASK;
    uint32_t next_we = (next_wi == 0u) ? (we ^ DRI_SPSC_EVEN_BIT) : we;
    spsc_store_rel(&r->wr_state, next_we | next_wi);
    r->push_count += 1u;
    if (dri_spsc_is_xoff(r)) {
        r->xoff_events += 1u;
    }
    return DRI_OK;
}

int32_t dri_spsc_pop(dri_spsc_ring_t *r, uint32_t *out_seq_id, uint16_t *out_opcode,
                     uint8_t *out_payload, uint16_t max_len, uint16_t *out_len) {
    if (r == NULL) {
        return DRI_ERR_INVALID;
    }
    if (dri_spsc_is_empty(r)) {
        return DRI_ERR_RING_EMPTY;
    }

    uint32_t rd = spsc_load_acq(&r->rd_state);
    uint32_t ri = rd & DRI_SPSC_IDX_MASK;
    uint32_t re = rd & DRI_SPSC_EVEN_BIT;

    dri_spsc_slot_t copy;
    memcpy(&copy, &r->slots[ri], sizeof(copy));

    /* Advance consumer pointer cleanly even if slot fails integrity (fail-closed discard). */
    uint32_t next_ri = (ri + 1u) & DRI_SPSC_IDX_MASK;
    uint32_t next_re = (next_ri == 0u) ? (re ^ DRI_SPSC_EVEN_BIT) : re;
    spsc_store_rel(&r->rd_state, next_re | next_ri);

    if (copy.magic != DRI_MSG_LIST_MAGIC || copy.head_len != copy.tail_len ||
        copy.head_len > DRI_SPSC_PAYLOAD_MAX) {
        r->torn_rejects += 1u;
        return DRI_ERR_TORN_WRITE;
    }
    uint32_t expected_crc = spsc_slot_crc(&copy);
    if (copy.crc32c != expected_crc) {
        r->crc_rejects += 1u;
        return DRI_ERR_CRC_MISMATCH;
    }
    if (copy.head_len > max_len || (copy.head_len > 0u && out_payload == NULL)) {
        return DRI_ERR_INVALID;
    }
    if (out_seq_id != NULL) {
        *out_seq_id = copy.seq_id;
    }
    if (out_opcode != NULL) {
        *out_opcode = copy.opcode;
    }
    if (out_len != NULL) {
        *out_len = copy.head_len;
    }
    if (copy.head_len > 0u) {
        memcpy(out_payload, copy.payload, copy.head_len);
    }
    r->pop_count += 1u;
    return DRI_OK;
}

/* =========================================================================
 * 3. TIM FFTV O(1) Bandpass Periodic-Loop Resonance Veto
 * ========================================================================= */

int32_t dri_fftv_init(dri_fftv_t *f, uint32_t period_min, uint32_t period_max,
                      uint32_t tolerance, uint32_t rollover_period,
                      uint32_t match_threshold, uint32_t veto_hold_ticks,
                      uint32_t emergency_grace_events, uint8_t run_mode,
                      uint8_t fast_decay) {
    if (f == NULL || match_threshold == 0u || rollover_period == 0u) {
        return DRI_ERR_INVALID;
    }
    /* Catch CERN TIM v36 swapped min/max register defect at initialization. */
    if (period_min == 0u || period_min >= period_max) {
        return DRI_ERR_PARAM_ORDER;
    }
    memset(f, 0, sizeof(*f));
    f->period_min = period_min;
    f->period_max = period_max;
    f->tolerance = tolerance;
    f->rollover_period = rollover_period;
    f->match_threshold = match_threshold;
    f->veto_hold_ticks = (veto_hold_ticks == 0u) ? 1u : veto_hold_ticks;
    f->emergency_grace_events = emergency_grace_events;
    f->run_mode = (run_mode != 0u) ? 1u : 0u;
    f->fast_decay = (fast_decay != 0u) ? 1u : 0u;
    return DRI_OK;
}

static void fftv_advance_veto_timer(dri_fftv_t *f, uint64_t elapsed) {
    if (!f->veto_active || elapsed == 0u) {
        return;
    }
    if (elapsed >= (uint64_t)f->veto_remaining) {
        f->total_veto_ticks += (uint64_t)f->veto_remaining;
        f->veto_remaining = 0u;
        f->veto_active = 0u;
        f->ignored_busy_events = 0u;
        /* Clear prev_dt on veto exit so stale pre-veto intervals cannot falsely re-match. */
        f->has_prev_dt = 0u;
        f->prev_dt = 0u;
    } else {
        f->total_veto_ticks += elapsed;
        f->veto_remaining -= (uint32_t)elapsed;
    }
}

void dri_fftv_step_idle(dri_fftv_t *f, uint32_t elapsed_ticks) {
    if (f == NULL || elapsed_ticks == 0u) {
        return;
    }
    fftv_advance_veto_timer(f, (uint64_t)elapsed_ticks);
    uint32_t decay = elapsed_ticks / f->rollover_period;
    if (decay >= f->match_count) {
        f->match_count = 0u;
    } else {
        f->match_count -= decay;
    }
    if (f->has_prev_ts) {
        f->last_ts += (uint64_t)elapsed_ticks;
    }
}

int32_t dri_fftv_observe(dri_fftv_t *f, uint64_t now_tick) {
    if (f == NULL) {
        return DRI_ERR_INVALID;
    }
    if (f->override_disable) {
        return (int32_t)DRI_FFTV_PASS_VAL;
    }
    if (f->emergency_latched) {
        return (int32_t)DRI_FFTV_EMERGENCY_VAL;
    }
    if (!f->has_prev_ts) {
        f->has_prev_ts = 1u;
        f->last_ts = now_tick;
        return (int32_t)DRI_FFTV_PASS_VAL;
    }
    if (now_tick < f->last_ts) {
        return DRI_ERR_INVALID;
    }

    uint64_t dt64 = now_tick - f->last_ts;
    f->last_ts = now_tick;
    fftv_advance_veto_timer(f, dt64);

    if (f->veto_active) {
        f->total_veto_events += 1u;
        if (f->run_mode) {
            f->ignored_busy_events += 1u;
            if (f->emergency_grace_events > 0u &&
                f->ignored_busy_events > f->emergency_grace_events) {
                f->emergency_latched = 1u;
                return (int32_t)DRI_FFTV_EMERGENCY_VAL;
            }
            return (int32_t)DRI_FFTV_BUSY_VAL;
        }
        return (int32_t)DRI_FFTV_KILL_VAL;
    }

    /* High-frequency events below period_min are ignored (not counted as resonant). */
    if (dt64 < (uint64_t)f->period_min) {
        return (int32_t)DRI_FFTV_PASS_VAL;
    }

    /* Low-frequency events above period_max decay match_count via rollover quanta. */
    if (dt64 > (uint64_t)f->period_max) {
        uint64_t decay = dt64 / (uint64_t)f->rollover_period;
        if (decay == 0u) {
            decay = 1u;
        }
        if (decay >= (uint64_t)f->match_count) {
            f->match_count = 0u;
        } else {
            f->match_count -= (uint32_t)decay;
        }
        f->has_prev_dt = 0u;
        f->prev_dt = 0u;
        return (int32_t)DRI_FFTV_PASS_VAL;
    }

    uint32_t dt = (uint32_t)dt64;
    if (!f->has_prev_dt) {
        f->has_prev_dt = 1u;
        f->prev_dt = dt;
        return (int32_t)DRI_FFTV_PASS_VAL;
    }

    uint32_t diff = (dt >= f->prev_dt) ? (dt - f->prev_dt) : (f->prev_dt - dt);
    f->prev_dt = dt;
    if (diff <= f->tolerance) {
        f->match_count += 1u;
        if (f->match_count >= f->match_threshold) {
            f->veto_active = 1u;
            f->veto_remaining = f->veto_hold_ticks;
            f->match_count = 0u;
            f->has_prev_dt = 0u;
            f->prev_dt = 0u;
            f->total_veto_events += 1u;
            return f->run_mode ? (int32_t)DRI_FFTV_BUSY_VAL : (int32_t)DRI_FFTV_KILL_VAL;
        }
    } else {
        uint32_t dec = f->fast_decay ? 2u : 1u;
        f->match_count = (f->match_count > dec) ? (f->match_count - dec) : 0u;
    }
    return (int32_t)DRI_FFTV_PASS_VAL;
}

/* =========================================================================
 * 4. TIM3C Glitch-Free 3-Tier Cross-Coupled Failover + 2-Phase Quiesce
 * ========================================================================= */

static uint8_t tier_to_mask(uint8_t tier) {
    if (tier == DRI_TIER_PRIMARY_CLOUD_VAL) {
        return 0x01u;
    }
    if (tier == DRI_TIER_SECONDARY_LOCAL_VAL) {
        return 0x02u;
    }
    if (tier == DRI_TIER_FALLBACK_GEAR1_VAL) {
        return 0x04u;
    }
    return 0x00u;
}

int32_t dri_tier_init(dri_tier_switch_t *s, uint32_t holdoff_total) {
    if (s == NULL || holdoff_total < 8u) {
        return DRI_ERR_INVALID;
    }
    memset(s, 0, sizeof(*s));
    /* Fail-closed boot matching TIM3C samode_rtl.vhd: switch_busy=1, stable=0. */
    s->active_mask = 0u;
    s->active_tier = (uint8_t)DRI_TIER_NONE_VAL;
    s->target_tier = (uint8_t)DRI_TIER_NONE_VAL;
    s->tier_stable = 0u;
    s->switch_busy = 1u;
    s->holdoff_total = holdoff_total;
    s->holdoff_remaining = holdoff_total;
    return DRI_OK;
}

void dri_tier_step(dri_tier_switch_t *s, uint8_t primary_ok, uint8_t secondary_ok,
                   uint8_t fallback_ok) {
    if (s == NULL) {
        return;
    }
    /* Priority select: PRIMARY_CLOUD > SECONDARY_LOCAL > FALLBACK_GEAR1 > NONE. */
    uint8_t desired = (uint8_t)DRI_TIER_NONE_VAL;
    if (primary_ok) {
        desired = (uint8_t)DRI_TIER_PRIMARY_CLOUD_VAL;
    } else if (secondary_ok) {
        desired = (uint8_t)DRI_TIER_SECONDARY_LOCAL_VAL;
    } else if (fallback_ok) {
        desired = (uint8_t)DRI_TIER_FALLBACK_GEAR1_VAL;
    }

    if (desired != s->target_tier) {
        /* Break-before-make: deassert old active_mask first so two tiers NEVER overlap. */
        s->active_mask = 0u;
        s->active_tier = (uint8_t)DRI_TIER_NONE_VAL;
        s->target_tier = desired;
        s->tier_stable = 0u;
        s->switch_busy = 1u;
        s->holdoff_remaining = s->holdoff_total;
        s->switch_count += 1u;
        return;
    }

    if (s->target_tier == DRI_TIER_NONE_VAL) {
        s->active_mask = 0u;
        s->active_tier = (uint8_t)DRI_TIER_NONE_VAL;
        s->tier_stable = 0u;
        s->switch_busy = 1u;
        return;
    }

    if (s->holdoff_remaining > 0u) {
        s->holdoff_remaining -= 1u;
        uint32_t phase1_ticks = s->holdoff_total / 8u;
        uint32_t elapsed = s->holdoff_total - s->holdoff_remaining;
        /* Engage single target tier after break-before-make tick; popcount strictly 1. */
        s->active_tier = s->target_tier;
        s->active_mask = tier_to_mask(s->target_tier);
        if (elapsed >= phase1_ticks) {
            s->tier_stable = 1u; /* Phase 2: stable, draining downstream pipelines */
        } else {
            s->tier_stable = 0u; /* Phase 1: stabilizing */
        }
        s->switch_busy = (s->holdoff_remaining > 0u) ? 1u : 0u;
    } else {
        s->active_tier = s->target_tier;
        s->active_mask = tier_to_mask(s->target_tier);
        s->tier_stable = 1u;
        s->switch_busy = 0u;
    }
}

/* =========================================================================
 * 5. TIM3C 16-Channel Masked BUSY Aggregator (Sliding-Window + Override Audit)
 * ========================================================================= */

int32_t dri_busy_init(dri_busy_agg_t *b, uint16_t channel_mask,
                      uint16_t sustained_threshold, uint8_t strict_no_legacy_or) {
    if (b == NULL || sustained_threshold == 0u) {
        return DRI_ERR_INVALID;
    }
    memset(b, 0, sizeof(*b));
    b->channel_mask = channel_mask;
    b->sustained_threshold = sustained_threshold;
    b->strict_no_legacy_or = (strict_no_legacy_or != 0u) ? 1u : 0u;
    return DRI_OK;
}

int32_t dri_busy_sample(dri_busy_agg_t *b, uint16_t raw_busy_bits,
                        uint16_t legacy_override_bits, uint8_t *out_busy) {
    if (b == NULL) {
        return DRI_ERR_INVALID;
    }
    /* Detect TIM3C_Busy_Flow red-box hazard: legacy override enabling disabled channels. */
    uint16_t conflict_bits = (uint16_t)(legacy_override_bits & (uint16_t)(~b->channel_mask));
    if (conflict_bits != 0u) {
        b->override_conflicts += 1u;
        if (b->strict_no_legacy_or) {
            if (out_busy != NULL) {
                *out_busy = 1u; /* Fail-closed BUSY on policy conflict */
            }
            return DRI_ERR_POLICY_OVERRIDE;
        }
    }

    uint16_t effective_mask = b->strict_no_legacy_or
                                  ? b->channel_mask
                                  : (uint16_t)(b->channel_mask | legacy_override_bits);
    uint16_t masked = (uint16_t)(raw_busy_bits & effective_mask);
    b->live_masked = masked;
    b->sticky_latch |= masked;

    uint16_t sustained = 0u;
    for (uint32_t ch = 0u; ch < DRI_BUSY_CHANNELS; ++ch) {
        if ((masked & (1u << ch)) != 0u) {
            if (b->run_len[ch] < 0xFFFFu) {
                b->run_len[ch] += 1u;
            }
            if (b->run_len[ch] >= b->sustained_threshold) {
                sustained |= (uint16_t)(1u << ch);
            }
        } else {
            b->run_len[ch] = 0u;
        }
    }
    b->sustained_mask = sustained;
    uint8_t busy = (masked != 0u) ? 1u : 0u;
    if (busy) {
        b->cumulative_busy_ticks += 1u;
    }
    if (out_busy != NULL) {
        *out_busy = busy;
    }
    return DRI_OK;
}

uint16_t dri_busy_read_clear_latch(dri_busy_agg_t *b) {
    if (b == NULL) {
        return 0u;
    }
    uint16_t val = b->sticky_latch;
    b->sticky_latch = 0u;
    return val;
}

/* =========================================================================
 * 6. HCC 4-Class Weighted Arbiter + Credit Hysteresis + Bark Watchdog + Two-Key
 * ========================================================================= */

int32_t dri_arbiter_init(dri_arbiter_t *a, uint8_t weight_right, uint8_t weight_left,
                         uint32_t max_eof_ticks) {
    if (a == NULL || weight_right == 0u || weight_left == 0u || max_eof_ticks == 0u) {
        return DRI_ERR_INVALID;
    }
    memset(a, 0, sizeof(*a));
    a->weight_right = weight_right;
    a->weight_left = weight_left;
    a->max_eof_ticks = max_eof_ticks;
    a->current_grant = (uint8_t)DRI_ARB_NONE_VAL;
    return DRI_OK;
}

uint8_t dri_arbiter_step(dri_arbiter_t *a, uint8_t req_high, uint8_t req_right,
                         uint8_t req_left, uint8_t req_low, uint8_t current_eof) {
    if (a == NULL) {
        return (uint8_t)DRI_ARB_NONE_VAL;
    }
    /* Hold active packet atomically until EOF, bounded by max_eof_ticks watchdog. */
    if (a->current_grant != DRI_ARB_NONE_VAL) {
        if (current_eof) {
            a->current_grant = (uint8_t)DRI_ARB_NONE_VAL;
            a->hold_ticks = 0u;
        } else {
            a->hold_ticks += 1u;
            if (a->hold_ticks < a->max_eof_ticks) {
                return a->current_grant;
            }
            /* Bounded WaitEOF timeout prevents ll_syncmux_ctrl.vhd permanent starvation. */
            a->eof_preemptions += 1u;
            a->current_grant = (uint8_t)DRI_ARB_NONE_VAL;
            a->hold_ticks = 0u;
        }
    }

    uint8_t chosen = (uint8_t)DRI_ARB_NONE_VAL;
    if (req_high) {
        chosen = (uint8_t)DRI_ARB_HIGH_VAL;
    } else if (req_right || req_left) {
        if (req_right && !req_left) {
            chosen = (uint8_t)DRI_ARB_RIGHT_VAL;
            a->rr_prefer_left = 1u;
            a->quantum_used = 0u;
        } else if (req_left && !req_right) {
            chosen = (uint8_t)DRI_ARB_LEFT_VAL;
            a->rr_prefer_left = 0u;
            a->quantum_used = 0u;
        } else {
            if (!a->rr_prefer_left) {
                chosen = (uint8_t)DRI_ARB_RIGHT_VAL;
                a->quantum_used += 1u;
                if (a->quantum_used >= a->weight_right) {
                    a->quantum_used = 0u;
                    a->rr_prefer_left = 1u;
                }
            } else {
                chosen = (uint8_t)DRI_ARB_LEFT_VAL;
                a->quantum_used += 1u;
                if (a->quantum_used >= a->weight_left) {
                    a->quantum_used = 0u;
                    a->rr_prefer_left = 0u;
                }
            }
        }
    } else if (req_low) {
        chosen = (uint8_t)DRI_ARB_LOW_VAL;
    }

    a->current_grant = chosen;
    a->hold_ticks = 0u;
    return chosen;
}

int32_t dri_credit_init(dri_credit_hyst_t *c, uint32_t max_credits,
                        uint32_t busy_on, uint32_t busy_off) {
    if (c == NULL || max_credits == 0u || busy_on > max_credits || busy_off >= busy_on) {
        return DRI_ERR_PARAM_ORDER;
    }
    memset(c, 0, sizeof(*c));
    c->max_credits = max_credits;
    c->busy_on = busy_on;
    c->busy_off = busy_off;
    return DRI_OK;
}

uint8_t dri_credit_step(dri_credit_hyst_t *c, uint8_t req_issued, uint8_t resp_seen) {
    if (c == NULL) {
        return 1u;
    }
    /* Exact 2-bit saturating delta matching HSIO ro_unit_stat.vhd (post-2012 fix). */
    if (req_issued && !resp_seen) {
        if (c->outstanding < c->max_credits) {
            c->outstanding += 1u;
        } else {
            c->sat_high_hits += 1u;
        }
    } else if (!req_issued && resp_seen) {
        if (c->outstanding > 0u) {
            c->outstanding -= 1u;
        } else {
            c->sat_low_hits += 1u;
        }
    }
    if (c->outstanding >= c->busy_on) {
        c->busy = 1u;
    } else if (c->outstanding <= c->busy_off) {
        c->busy = 0u;
    }
    return c->busy;
}

int32_t dri_watchdog_init(dri_watchdog_t *w, uint32_t warn_ticks, uint32_t bark_ticks) {
    if (w == NULL || warn_ticks == 0u || warn_ticks >= bark_ticks) {
        return DRI_ERR_PARAM_ORDER;
    }
    memset(w, 0, sizeof(*w));
    w->warn_ticks = warn_ticks;
    w->bark_ticks = bark_ticks;
    return DRI_OK;
}

void dri_watchdog_arm(dri_watchdog_t *w, uint16_t opcode) {
    if (w == NULL) {
        return;
    }
    w->armed = 1u;
    w->active_opcode = opcode;
    w->elapsed = 0u;
}

void dri_watchdog_ack(dri_watchdog_t *w) {
    if (w == NULL) {
        return;
    }
    w->armed = 0u;
    w->elapsed = 0u;
}

int32_t dri_watchdog_tick(dri_watchdog_t *w, uint16_t *out_bark_code) {
    if (w == NULL) {
        return DRI_ERR_INVALID;
    }
    if (!w->armed) {
        return DRI_OK;
    }
    w->elapsed += 1u;
    if (w->elapsed >= w->bark_ticks) {
        w->bark_count += 1u;
        w->armed = 0u;
        w->elapsed = 0u;
        if (out_bark_code != NULL) {
            /* HSIO ocb_echo_watchdog.vhd convention: overwrite top nibble to 0xB. */
            *out_bark_code = (uint16_t)(0xB000u | (w->active_opcode & 0x0FFFu));
        }
        return DRI_ERR_WATCHDOG_BARK;
    }
    if (w->elapsed == w->warn_ticks) {
        w->warn_count += 1u;
        return 1; /* Phase 1 warning before hard bark (SPECS timout.v) */
    }
    return DRI_OK;
}

void dri_twokey_init(dri_twokey_t *t) {
    if (t == NULL) {
        return;
    }
    memset(t, 0, sizeof(*t));
}

void dri_twokey_set_global(dri_twokey_t *t, uint32_t magic) {
    if (t != NULL) {
        t->global_arm_magic = magic;
    }
}

void dri_twokey_set_channels(dri_twokey_t *t, uint32_t mask) {
    if (t != NULL) {
        t->channel_arm_mask = mask;
    }
}

int32_t dri_twokey_authorize(dri_twokey_t *t, uint8_t channel_bit) {
    if (t == NULL || channel_bit >= 32u) {
        return DRI_ERR_INVALID;
    }
    uint32_t bit = 1u << channel_bit;
    if (t->global_arm_magic == DRI_TWOKEY_ARM_MAGIC && (t->channel_arm_mask & bit) != 0u) {
        t->authorized_actions += 1u;
        return DRI_OK;
    }
    t->denied_attempts += 1u;
    return DRI_ERR_TWOKEY_DISARMED;
}

/* =========================================================================
 * 7. ABCN Self-Scrubbing 2-of-3 Bitwise TMR + LCB Hysteresis Lock + BCM Forensic Ring
 * ========================================================================= */

void dri_tmr32_write(dri_tmr32_t *t, uint32_t val) {
    if (t == NULL) {
        return;
    }
    t->r0 = val;
    t->r1 = val;
    t->r2 = val;
}

uint32_t dri_tmr32_read_and_scrub(dri_tmr32_t *t, uint32_t *out_seu_mask) {
    if (t == NULL) {
        if (out_seu_mask != NULL) {
            *out_seu_mask = 0u;
        }
        return 0u;
    }
    uint32_t a = t->r0;
    uint32_t b = t->r1;
    uint32_t c = t->r2;
    /* ABCN TRIPLE_VOTE_LOGIC_WIDTH majority + orthogonal SEU syndrome bitmask. */
    uint32_t voted = (a & b) | (b & c) | (a & c);
    uint32_t seu_mask = (a ^ b) | (b ^ c);
    if (seu_mask != 0u) {
        t->seu_events += 1u;
        /* Continuous self-healing scrub fixes SPECS TVcell.v idle-no-scrub defect. */
        t->r0 = voted;
        t->r1 = voted;
        t->r2 = voted;
    }
    if (out_seu_mask != NULL) {
        *out_seu_mask = seu_mask;
    }
    return voted;
}

int32_t dri_hyst_lock_init(dri_hyst_lock_t *h, uint32_t lock_max) {
    if (h == NULL || lock_max == 0u) {
        return DRI_ERR_INVALID;
    }
    memset(h, 0, sizeof(*h));
    h->lock_max = lock_max;
    return DRI_OK;
}

uint8_t dri_hyst_lock_step(dri_hyst_lock_t *h, uint8_t sample_ok) {
    if (h == NULL) {
        return 0u;
    }
    if (sample_ok) {
        if (h->count < h->lock_max) {
            h->count += 1u;
        }
        if (h->count == h->lock_max) {
            h->locked = 1u;
        }
    } else {
        if (h->count > 0u) {
            h->count -= 1u;
        }
        if (h->count == 0u && h->locked) {
            h->locked = 0u;
            h->lock_drops += 1u;
        }
    }
    return h->locked;
}

void dri_forensic_init(dri_forensic_ring_t *f) {
    if (f == NULL) {
        return;
    }
    memset(f, 0, sizeof(*f));
}

int dri_forensic_record(dri_forensic_ring_t *f, uint64_t tick, uint32_t code,
                        uint32_t arg0, uint32_t arg1) {
    if (f == NULL) {
        return 0;
    }
    if (f->frozen) {
        f->dropped_after_freeze += 1u;
        return 0;
    }
    uint32_t idx = f->write_idx & (DRI_FORENSIC_SLOTS - 1u);
    f->records[idx].tick = tick;
    f->records[idx].code = code;
    f->records[idx].arg0 = arg0;
    f->records[idx].arg1 = arg1;
    f->write_idx = (idx + 1u) & (DRI_FORENSIC_SLOTS - 1u);
    if (f->count < DRI_FORENSIC_SLOTS) {
        f->count += 1u;
    }
    return 1;
}

void dri_forensic_freeze(dri_forensic_ring_t *f) {
    if (f != NULL) {
        f->frozen = 1u;
    }
}

uint32_t dri_forensic_snapshot(const dri_forensic_ring_t *f, dri_forensic_rec_t *out_buf,
                               uint32_t max_out) {
    if (f == NULL || out_buf == NULL || max_out == 0u || f->count == 0u) {
        return 0u;
    }
    uint32_t n = (f->count < max_out) ? f->count : max_out;
    /* Emit oldest-to-newest chronological forensic trace. */
    uint32_t oldest = (f->count < DRI_FORENSIC_SLOTS) ? 0u : (f->write_idx & (DRI_FORENSIC_SLOTS - 1u));
    uint32_t skip = f->count - n;
    for (uint32_t i = 0u; i < n; ++i) {
        uint32_t src = (oldest + skip + i) & (DRI_FORENSIC_SLOTS - 1u);
        out_buf[i] = f->records[src];
    }
    return n;
}
