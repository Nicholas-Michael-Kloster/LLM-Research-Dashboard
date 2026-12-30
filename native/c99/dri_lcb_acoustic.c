#include "dri_lcb_acoustic.h"

/* Exact 256-entry Q15 sine table: round(32767 * sin(2*pi*i/256)) -> 0 libm needed */
static const int16_t SIN_Q15_256[256] = {
        0,   804,  1608,  2410,  3212,  4011,  4808,  5602,  6393,  7179,  7962,  8739,  9512, 10278, 11039, 11793,
    12539, 13279, 14010, 14732, 15446, 16151, 16846, 17530, 18204, 18868, 19519, 20159, 20787, 21403, 22005, 22594,
    23170, 23731, 24279, 24811, 25329, 25832, 26319, 26790, 27245, 27683, 28105, 28510, 28898, 29268, 29621, 29956,
    30273, 30571, 30852, 31113, 31356, 31580, 31785, 31971, 32137, 32285, 32412, 32521, 32609, 32678, 32728, 32757,
    32767, 32757, 32728, 32678, 32609, 32521, 32412, 32285, 32137, 31971, 31785, 31580, 31356, 31113, 30852, 30571,
    30273, 29956, 29621, 29268, 28898, 28510, 28105, 27683, 27245, 26790, 26319, 25832, 25329, 24811, 24279, 23731,
    23170, 22594, 22005, 21403, 20787, 20159, 19519, 18868, 18204, 17530, 16846, 16151, 15446, 14732, 14010, 13279,
    12539, 11793, 11039, 10278,  9512,  8739,  7962,  7179,  6393,  5602,  4808,  4011,  3212,  2410,  1608,   804,
        0,  -804, -1608, -2410, -3212, -4011, -4808, -5602, -6393, -7179, -7962, -8739, -9512,-10278,-11039,-11793,
   -12539,-13279,-14010,-14732,-15446,-16151,-16846,-17530,-18204,-18868,-19519,-20159,-20787,-21403,-22005,-22594,
   -23170,-23731,-24279,-24811,-25329,-25832,-26319,-26790,-27245,-27683,-28105,-28510,-28898,-29268,-29621,-29956,
   -30273,-30571,-30852,-31113,-31356,-31580,-31785,-31971,-32137,-32285,-32412,-32521,-32609,-32678,-32728,-32757,
   -32767,-32757,-32728,-32678,-32609,-32521,-32412,-32285,-32137,-31971,-31785,-31580,-31356,-31113,-30852,-30571,
   -30273,-29956,-29621,-29268,-28898,-28510,-28105,-27683,-27245,-26790,-26319,-25832,-25329,-24811,-24279,-23731,
   -23170,-22594,-22005,-21403,-20787,-20159,-19519,-18868,-18204,-17530,-16846,-16151,-15446,-14732,-14010,-13279,
   -12539,-11793,-11039,-10278, -9512, -8739, -7962, -7179, -6393, -5602, -4808, -4011, -3212, -2410, -1608,  -804
};

/* 32-bit phase increments: round(freq_hz * 2^32 / 44100) */
#define PHASE_INC_SPACE_1200  116870007u
#define PHASE_INC_MARK_2200   214261680u

size_t dri_lcb_acoustic_modulate_frame(
    uint8_t b0,
    uint8_t b1,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
) {
    uint32_t word24;
    uint32_t phase = 0u;
    uint32_t bit_idx;
    size_t pos = 0u;

    if (pcm_out == NULL || max_samples < DRI_LCB_ACOUSTIC_FRAME_SAMPLES) {
        return 0u;
    }

    word24 = ((uint32_t)DRI_LCB_ACOUSTIC_PREAMBLE_BYTE << 16) |
             ((uint32_t)b0 << 8) |
             (uint32_t)b1;

    for (bit_idx = 0u; bit_idx < DRI_LCB_ACOUSTIC_FRAME_BITS; ++bit_idx) {
        uint8_t bit = (uint8_t)((word24 >> (23u - bit_idx)) & 1u);
        uint32_t inc = bit ? PHASE_INC_MARK_2200 : PHASE_INC_SPACE_1200;
        uint32_t s;
        for (s = 0u; s < DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT; ++s) {
            uint8_t idx = (uint8_t)(phase >> 24);
            int32_t sample = ((int32_t)SIN_Q15_256[idx] * (int32_t)amplitude_q15) >> 15;
            pcm_out[pos++] = (int16_t)sample;
            phase += inc;
        }
    }
    return pos;
}

/* Guard-interval core inside each 147-sample (3.33 ms) BFSK bit to reject
 * ~0.9 ms physical room reverberation / speaker inter-symbol interference (ISI). */
#define ACOUSTIC_GUARD_START  40u
#define ACOUSTIC_GUARD_END    138u
/* Full-symbol symmetric window for razor-sharp timing acquisition (+/- 2 samples). */
#define ACOUSTIC_SYNC_START   0u
#define ACOUSTIC_SYNC_END     DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT

static uint64_t iq_energy_win(const int16_t *seg, uint32_t phase_inc, uint32_t s_start, uint32_t s_end) {
    int64_t acc_i = 0;
    int64_t acc_q = 0;
    uint32_t phase = 0u;
    uint32_t s;
    for (s = s_start; s < s_end; ++s) {
        uint8_t si = (uint8_t)(phase >> 24);
        uint8_t ci = (uint8_t)(si + 64u);
        int64_t x = (int64_t)seg[s];
        acc_i += x * (int64_t)SIN_Q15_256[ci];
        acc_q += x * (int64_t)SIN_Q15_256[si];
        phase += phase_inc;
    }
    acc_i >>= 13;
    acc_q >>= 13;
    return (uint64_t)(acc_i * acc_i + acc_q * acc_q);
}

static uint64_t iq_energy(const int16_t *seg, uint32_t phase_inc) {
    return iq_energy_win(seg, phase_inc, ACOUSTIC_GUARD_START, ACOUSTIC_GUARD_END);
}

/* Estimate 2-tone channel frequency-tilt equalizer strictly from the known
 * 8-bit 0xA5 (10100101) preamble (4 space bits + 4 mark bits), clamped to [0.25x, 4.0x]. */
static void estimate_preamble_eq_q10(
    const int16_t *pcm_in,
    uint32_t s_start,
    uint32_t s_end,
    uint64_t *w_space_q10,
    uint64_t *w_mark_q10
) {
    uint64_t g_space = 0u;
    uint64_t g_mark = 0u;
    uint32_t bit_idx;
    for (bit_idx = 0u; bit_idx < 8u; ++bit_idx) {
        const int16_t *seg = pcm_in + (size_t)(bit_idx * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT);
        uint8_t exp_bit = (uint8_t)((DRI_LCB_ACOUSTIC_PREAMBLE_BYTE >> (7u - bit_idx)) & 1u);
        if (exp_bit == 0u) {
            g_space += iq_energy_win(seg, PHASE_INC_SPACE_1200, s_start, s_end);
        } else {
            g_mark += iq_energy_win(seg, PHASE_INC_MARK_2200, s_start, s_end);
        }
    }
    if (g_space < 64u || g_mark < 64u) {
        *w_space_q10 = 1024u;
        *w_mark_q10 = 1024u;
        return;
    }
    if (g_mark >= g_space) {
        uint64_t ratio = (g_mark * 1024u) / g_space;
        if (ratio > 4096u) {
            ratio = 4096u;
        }
        *w_space_q10 = ratio;
        *w_mark_q10 = 1024u;
    } else {
        uint64_t ratio = (g_space * 1024u) / g_mark;
        if (ratio > 4096u) {
            ratio = 4096u;
        }
        *w_space_q10 = 1024u;
        *w_mark_q10 = ratio;
    }
}

int32_t dri_lcb_acoustic_demodulate_and_gate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    dri_lcb_acoustic_rx_t *out
) {
    uint32_t word24 = 0u;
    uint32_t bit_idx;
    uint32_t min_margin = 1000u;
    uint32_t sum_margin = 0u;
    uint64_t w_space_q10 = 1024u;
    uint64_t w_mark_q10 = 1024u;
    uint8_t pre;
    uint8_t b0;
    uint8_t b1;

    if (pcm_in == NULL || fsm == NULL || out == NULL || n_samples < DRI_LCB_ACOUSTIC_FRAME_SAMPLES) {
        return -1;
    }

    estimate_preamble_eq_q10(pcm_in, ACOUSTIC_GUARD_START, ACOUSTIC_GUARD_END, &w_space_q10, &w_mark_q10);

    for (bit_idx = 0u; bit_idx < DRI_LCB_ACOUSTIC_FRAME_BITS; ++bit_idx) {
        const int16_t *seg = pcm_in + (size_t)(bit_idx * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT);
        uint64_t e0 = iq_energy(seg, PHASE_INC_SPACE_1200) * w_space_q10;
        uint64_t e1 = iq_energy(seg, PHASE_INC_MARK_2200) * w_mark_q10;
        uint64_t hi = (e1 >= e0) ? e1 : e0;
        uint64_t lo = (e1 >= e0) ? e0 : e1;
        uint32_t margin = (hi > 0u) ? (uint32_t)(((hi - lo) * 1000u) / hi) : 0u;
        uint8_t bit = (e1 >= e0) ? 1u : 0u;

        word24 = (word24 << 1) | (uint32_t)bit;
        if (margin < min_margin) {
            min_margin = margin;
        }
        sum_margin += margin;
    }

    pre = (uint8_t)((word24 >> 16) & 0xFFu);
    b0  = (uint8_t)((word24 >> 8) & 0xFFu);
    b1  = (uint8_t)(word24 & 0xFFu);

    out->preamble_rx = pre;
    out->preamble_ok = (pre == DRI_LCB_ACOUSTIC_PREAMBLE_BYTE) ? 1u : 0u;
    out->rx_b0 = b0;
    out->rx_b1 = b1;
    out->min_bit_margin_permille = min_margin;
    out->mean_bit_margin_permille = sum_margin / DRI_LCB_ACOUSTIC_FRAME_BITS;

    if (out->preamble_ok == 0u) {
        /* Lost acoustic sync -> feed guaranteed invalid byte pair (0x00, 0x00) to fail-closed! */
        dri_lcb_fsm_step(fsm, 0x00u, 0x00u, &out->gate_out);
        return -1;
    }

    dri_lcb_fsm_step(fsm, b0, b1, &out->gate_out);
    return 0;
}

static int64_t preamble_sync_score(const int16_t *base, uint64_t min_bit_energy) {
    int64_t score = 0;
    uint64_t pre_energy = 0u;
    uint64_t pay_energy = 0u;
    uint32_t bit_idx;

    for (bit_idx = 0u; bit_idx < 8u; ++bit_idx) {
        const int16_t *seg = base + (size_t)(bit_idx * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT);
        uint64_t e0 = iq_energy_win(seg, PHASE_INC_SPACE_1200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END);
        uint64_t e1 = iq_energy_win(seg, PHASE_INC_MARK_2200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END);
        uint64_t tot = e0 + e1;
        int64_t norm = (tot > 0u) ? (int64_t)(((int64_t)e1 - (int64_t)e0) * 1000 / (int64_t)tot) : 0;
        uint8_t exp_bit = (uint8_t)((DRI_LCB_ACOUSTIC_PREAMBLE_BYTE >> (7u - bit_idx)) & 1u);
        pre_energy += tot;
        score += exp_bit ? norm : -norm;
    }
    /* Require genuine tone energy in both preamble and 16-bit payload window
     * (rejects lead/tail AWGN noise and false locks on trailing 0xA5 payload bytes). */
    {
        const uint32_t probes[4] = {9u, 13u, 18u, 22u};
        uint32_t pi;
        for (pi = 0u; pi < 4u; ++pi) {
            const int16_t *pseg = base + (size_t)(probes[pi] * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT);
            pay_energy += iq_energy_win(pseg, PHASE_INC_SPACE_1200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END)
                        + iq_energy_win(pseg, PHASE_INC_MARK_2200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END);
        }
    }
    if (pre_energy < (min_bit_energy * 8u) || pay_energy < (min_bit_energy * 4u)) {
        return -1000000;
    }
    return score;
}

int32_t dri_lcb_acoustic_sync_and_demodulate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    size_t *out_offset,
    dri_lcb_acoustic_rx_t *out
) {
    size_t max_off;
    size_t best_off = 0u;
    int64_t best_score = -1000000000;
    uint64_t peak_bit_energy = 0u;
    uint64_t min_bit_energy;
    size_t off;
    size_t fine_lo;
    size_t fine_hi;

    if (pcm_in == NULL || fsm == NULL || out == NULL || n_samples < DRI_LCB_ACOUSTIC_FRAME_SAMPLES) {
        return -1;
    }
    max_off = n_samples - DRI_LCB_ACOUSTIC_FRAME_SAMPLES;

    /* Pass 0: Measure peak tone energy across capture so lead/tail noise cannot outscore the burst */
    for (off = 0u; off + DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT <= n_samples; off += DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT) {
        const int16_t *seg = pcm_in + off;
        uint64_t e = iq_energy_win(seg, PHASE_INC_SPACE_1200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END)
                   + iq_energy_win(seg, PHASE_INC_MARK_2200, ACOUSTIC_SYNC_START, ACOUSTIC_SYNC_END);
        if (e > peak_bit_energy) {
            peak_bit_energy = e;
        }
    }
    min_bit_energy = peak_bit_energy / 8u;
    if (min_bit_energy < 64u) {
        min_bit_energy = 64u;
    }

    /* Coarse pass: step 12 samples (~0.27 ms) across arbitrary capture latency */
    for (off = 0u; off <= max_off; off += 12u) {
        int64_t sc = preamble_sync_score(pcm_in + off, min_bit_energy);
        if (sc > best_score) {
            best_score = sc;
            best_off = off;
        }
    }
    /* Fine pass: single-sample peak lock around coarse optimum */
    fine_lo = (best_off > 12u) ? (best_off - 12u) : 0u;
    fine_hi = (best_off + 12u <= max_off) ? (best_off + 12u) : max_off;
    for (off = fine_lo; off <= fine_hi; ++off) {
        int64_t sc = preamble_sync_score(pcm_in + off, min_bit_energy);
        if (sc > best_score) {
            best_score = sc;
            best_off = off;
        }
    }

    if (out_offset != NULL) {
        *out_offset = best_off;
    }
    return dri_lcb_acoustic_demodulate_and_gate(
        pcm_in + best_off,
        n_samples - best_off,
        fsm,
        out
    );
}

/* =========================================================================
 * True Bell 202 1200-Baud AFSK Burst Modem (48,000 Hz, 40 samples/bit)
 * Standard Bell 202 polarity: 1200 Hz = mark (1), 2200 Hz = space (0).
 * 24-bit LCB frame (0xA5 + b0 + b1) = 960 samples = 20.0 ms exact.
 * ========================================================================= */

/* 32-bit phase increments at 48,000 Hz: round(freq_hz * 2^32 / 48000) */
#define PHASE_INC_B202_MARK_1200   107374182u
#define PHASE_INC_B202_SPACE_2200  196852668u

/* Guard interval inside each 40-sample (0.833 ms) Bell 202 bit: 37 samples
 * reject edge transients while keeping |sinc(0.771)|^2 = 7.4% (>920 permille margin). */
#define B202_GUARD_START  2u
#define B202_GUARD_END    39u
#define B202_SYNC_START   0u
#define B202_SYNC_END     DRI_LCB_BELL202_SAMPLES_PER_BIT

static size_t bell202_emit_bit(
    uint8_t bit,
    int16_t amplitude_q15,
    uint32_t *phase_io,
    int16_t *pcm_out
) {
    uint32_t inc = bit ? PHASE_INC_B202_MARK_1200 : PHASE_INC_B202_SPACE_2200;
    uint32_t phase = *phase_io;
    uint32_t s;
    for (s = 0u; s < DRI_LCB_BELL202_SAMPLES_PER_BIT; ++s) {
        uint8_t idx = (uint8_t)(phase >> 24);
        int32_t sample = ((int32_t)SIN_Q15_256[idx] * (int32_t)amplitude_q15) >> 15;
        pcm_out[s] = (int16_t)sample;
        phase += inc;
    }
    *phase_io = phase;
    return DRI_LCB_BELL202_SAMPLES_PER_BIT;
}

size_t dri_lcb_bell202_modulate_frame(
    uint8_t b0,
    uint8_t b1,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
) {
    uint32_t word24;
    uint32_t phase = 0u;
    uint32_t bit_idx;
    size_t pos = 0u;

    if (pcm_out == NULL || max_samples < DRI_LCB_BELL202_FRAME_SAMPLES) {
        return 0u;
    }

    word24 = ((uint32_t)DRI_LCB_ACOUSTIC_PREAMBLE_BYTE << 16) |
             ((uint32_t)b0 << 8) |
             (uint32_t)b1;

    for (bit_idx = 0u; bit_idx < DRI_LCB_BELL202_FRAME_BITS; ++bit_idx) {
        uint8_t bit = (uint8_t)((word24 >> (23u - bit_idx)) & 1u);
        pos += bell202_emit_bit(bit, amplitude_q15, &phase, pcm_out + pos);
    }
    return pos;
}

size_t dri_lcb_bell202_modulate_burst(
    const uint8_t *b0_arr,
    const uint8_t *b1_arr,
    size_t n_frames,
    uint32_t lead_mark_bits,
    uint32_t tail_mark_bits,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
) {
    size_t needed;
    size_t pos = 0u;
    size_t f;
    uint32_t b;
    uint32_t phase = 0u;

    if (pcm_out == NULL || (n_frames > 0u && (b0_arr == NULL || b1_arr == NULL))) {
        return 0u;
    }
    needed = ((size_t)lead_mark_bits + (size_t)tail_mark_bits) * DRI_LCB_BELL202_SAMPLES_PER_BIT
           + n_frames * DRI_LCB_BELL202_FRAME_SAMPLES;
    if (needed == 0u || max_samples < needed) {
        return 0u;
    }

    for (b = 0u; b < lead_mark_bits; ++b) {
        pos += bell202_emit_bit(1u, amplitude_q15, &phase, pcm_out + pos);
    }
    for (f = 0u; f < n_frames; ++f) {
        uint32_t word24 = ((uint32_t)DRI_LCB_ACOUSTIC_PREAMBLE_BYTE << 16) |
                          ((uint32_t)b0_arr[f] << 8) |
                          (uint32_t)b1_arr[f];
        for (b = 0u; b < DRI_LCB_BELL202_FRAME_BITS; ++b) {
            uint8_t bit = (uint8_t)((word24 >> (23u - b)) & 1u);
            pos += bell202_emit_bit(bit, amplitude_q15, &phase, pcm_out + pos);
        }
    }
    for (b = 0u; b < tail_mark_bits; ++b) {
        pos += bell202_emit_bit(1u, amplitude_q15, &phase, pcm_out + pos);
    }

    /* Click-free 8-sample linear edge taper on burst onset and release */
    if (pos >= 16u) {
        size_t k;
        for (k = 0u; k < 8u; ++k) {
            int32_t scale = (int32_t)(k + 1u);
            pcm_out[k] = (int16_t)(((int32_t)pcm_out[k] * scale) / 8);
            pcm_out[pos - 1u - k] = (int16_t)(((int32_t)pcm_out[pos - 1u - k] * scale) / 8);
        }
    }
    return pos;
}

static void estimate_bell202_eq_q10(
    const int16_t *pcm_in,
    uint32_t s_start,
    uint32_t s_end,
    uint64_t *w_mark_q10,
    uint64_t *w_space_q10
) {
    uint64_t g_mark = 0u;
    uint64_t g_space = 0u;
    uint32_t bit_idx;
    for (bit_idx = 0u; bit_idx < 8u; ++bit_idx) {
        const int16_t *seg = pcm_in + (size_t)(bit_idx * DRI_LCB_BELL202_SAMPLES_PER_BIT);
        uint8_t exp_bit = (uint8_t)((DRI_LCB_ACOUSTIC_PREAMBLE_BYTE >> (7u - bit_idx)) & 1u);
        if (exp_bit == 1u) {
            g_mark += iq_energy_win(seg, PHASE_INC_B202_MARK_1200, s_start, s_end);
        } else {
            g_space += iq_energy_win(seg, PHASE_INC_B202_SPACE_2200, s_start, s_end);
        }
    }
    if (g_mark < 64u || g_space < 64u) {
        *w_mark_q10 = 1024u;
        *w_space_q10 = 1024u;
        return;
    }
    if (g_mark >= g_space) {
        uint64_t ratio = (g_mark * 1024u) / g_space;
        if (ratio > 4096u) {
            ratio = 4096u;
        }
        *w_mark_q10 = 1024u;
        *w_space_q10 = ratio;
    } else {
        uint64_t ratio = (g_space * 1024u) / g_mark;
        if (ratio > 4096u) {
            ratio = 4096u;
        }
        *w_mark_q10 = ratio;
        *w_space_q10 = 1024u;
    }
}

int32_t dri_lcb_bell202_demodulate_and_gate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    dri_lcb_acoustic_rx_t *out
) {
    uint32_t word24 = 0u;
    uint32_t bit_idx;
    uint32_t min_margin = 1000u;
    uint32_t sum_margin = 0u;
    uint64_t w_mark_q10 = 1024u;
    uint64_t w_space_q10 = 1024u;
    uint8_t pre;
    uint8_t b0;
    uint8_t b1;

    if (pcm_in == NULL || fsm == NULL || out == NULL || n_samples < DRI_LCB_BELL202_FRAME_SAMPLES) {
        return -1;
    }

    estimate_bell202_eq_q10(pcm_in, B202_GUARD_START, B202_GUARD_END, &w_mark_q10, &w_space_q10);

    for (bit_idx = 0u; bit_idx < DRI_LCB_BELL202_FRAME_BITS; ++bit_idx) {
        const int16_t *seg = pcm_in + (size_t)(bit_idx * DRI_LCB_BELL202_SAMPLES_PER_BIT);
        uint64_t e_mark = iq_energy_win(seg, PHASE_INC_B202_MARK_1200, B202_GUARD_START, B202_GUARD_END) * w_mark_q10;
        uint64_t e_space = iq_energy_win(seg, PHASE_INC_B202_SPACE_2200, B202_GUARD_START, B202_GUARD_END) * w_space_q10;
        uint64_t hi = (e_mark >= e_space) ? e_mark : e_space;
        uint64_t lo = (e_mark >= e_space) ? e_space : e_mark;
        uint32_t margin = (hi > 0u) ? (uint32_t)(((hi - lo) * 1000u) / hi) : 0u;
        uint8_t bit = (e_mark >= e_space) ? 1u : 0u;

        word24 = (word24 << 1) | (uint32_t)bit;
        if (margin < min_margin) {
            min_margin = margin;
        }
        sum_margin += margin;
    }

    pre = (uint8_t)((word24 >> 16) & 0xFFu);
    b0  = (uint8_t)((word24 >> 8) & 0xFFu);
    b1  = (uint8_t)(word24 & 0xFFu);

    out->preamble_rx = pre;
    out->preamble_ok = (pre == DRI_LCB_ACOUSTIC_PREAMBLE_BYTE) ? 1u : 0u;
    out->rx_b0 = b0;
    out->rx_b1 = b1;
    out->min_bit_margin_permille = min_margin;
    out->mean_bit_margin_permille = sum_margin / DRI_LCB_BELL202_FRAME_BITS;

    if (out->preamble_ok == 0u) {
        dri_lcb_fsm_step(fsm, 0x00u, 0x00u, &out->gate_out);
        return -1;
    }

    dri_lcb_fsm_step(fsm, b0, b1, &out->gate_out);
    return 0;
}

static int64_t bell202_preamble_sync_score(const int16_t *base, uint64_t min_bit_energy) {
    int64_t score = 0;
    uint64_t pre_energy = 0u;
    uint64_t pay_mark_e = 0u;
    uint64_t pay_space_e = 0u;
    uint32_t bit_idx;

    for (bit_idx = 0u; bit_idx < 8u; ++bit_idx) {
        const int16_t *seg = base + (size_t)(bit_idx * DRI_LCB_BELL202_SAMPLES_PER_BIT);
        uint64_t e_mark = iq_energy_win(seg, PHASE_INC_B202_MARK_1200, B202_SYNC_START, B202_SYNC_END);
        uint64_t e_space = iq_energy_win(seg, PHASE_INC_B202_SPACE_2200, B202_SYNC_START, B202_SYNC_END);
        uint64_t tot = e_mark + e_space;
        int64_t norm = (tot > 0u) ? (int64_t)(((int64_t)e_mark - (int64_t)e_space) * 1000 / (int64_t)tot) : 0;
        uint8_t exp_bit = (uint8_t)((DRI_LCB_ACOUSTIC_PREAMBLE_BYTE >> (7u - bit_idx)) & 1u);
        pre_energy += tot;
        score += exp_bit ? norm : -norm;
    }
    /* Every DC-balanced LCB payload (b0, b1) has active tone energy across all 16 bits
     * (8 mark bits + 8 space bits), rejecting false locks on a trailing 0xA5 payload byte
     * followed by pure 1200 Hz tail carrier or silence. */
    for (bit_idx = 8u; bit_idx < DRI_LCB_BELL202_FRAME_BITS; ++bit_idx) {
        const int16_t *pseg = base + (size_t)(bit_idx * DRI_LCB_BELL202_SAMPLES_PER_BIT);
        uint64_t em = iq_energy_win(pseg, PHASE_INC_B202_MARK_1200, B202_SYNC_START, B202_SYNC_END);
        uint64_t es = iq_energy_win(pseg, PHASE_INC_B202_SPACE_2200, B202_SYNC_START, B202_SYNC_END);
        if ((em + es) < min_bit_energy) {
            return -1000000;
        }
        pay_mark_e += em;
        pay_space_e += es;
    }
    if (pre_energy < (min_bit_energy * 8u) ||
        pay_mark_e < (min_bit_energy * 2u) ||
        pay_space_e < (min_bit_energy * 2u)) {
        return -1000000;
    }
    return score;
}

int32_t dri_lcb_bell202_sync_and_demodulate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    size_t *out_offset,
    dri_lcb_acoustic_rx_t *out
) {
    size_t max_off;
    size_t best_off = 0u;
    int64_t best_score = -1000000000;
    uint64_t peak_bit_energy = 0u;
    uint64_t min_bit_energy;
    size_t off;
    size_t fine_lo;
    size_t fine_hi;

    if (pcm_in == NULL || fsm == NULL || out == NULL || n_samples < DRI_LCB_BELL202_FRAME_SAMPLES) {
        return -1;
    }
    max_off = n_samples - DRI_LCB_BELL202_FRAME_SAMPLES;

    for (off = 0u; off + DRI_LCB_BELL202_SAMPLES_PER_BIT <= n_samples; off += DRI_LCB_BELL202_SAMPLES_PER_BIT) {
        const int16_t *seg = pcm_in + off;
        uint64_t e = iq_energy_win(seg, PHASE_INC_B202_MARK_1200, B202_SYNC_START, B202_SYNC_END)
                   + iq_energy_win(seg, PHASE_INC_B202_SPACE_2200, B202_SYNC_START, B202_SYNC_END);
        if (e > peak_bit_energy) {
            peak_bit_energy = e;
        }
    }
    min_bit_energy = peak_bit_energy / 8u;
    if (min_bit_energy < 64u) {
        min_bit_energy = 64u;
    }

    {
        int locked_first = 0;
        size_t lock_end = max_off;
        for (off = 0u; off <= max_off; off += 4u) {
            int64_t sc = bell202_preamble_sync_score(pcm_in + off, min_bit_energy);
            if (sc > best_score) {
                best_score = sc;
                best_off = off;
            }
            /* First-onset lock: once a strong 0xA5 preamble (>= 80% mean bit correlation)
             * is acquired, finish the local peak window (+20 samples) and lock Frame 0
             * so multi-frame bursts cannot slip onto a later interior b1==0xA5 byte. */
            if (!locked_first && sc >= 6400) {
                locked_first = 1;
                lock_end = (off + 20u <= max_off) ? (off + 20u) : max_off;
            }
            if (locked_first && off >= lock_end) {
                break;
            }
        }
    }
    fine_lo = (best_off > 4u) ? (best_off - 4u) : 0u;
    fine_hi = (best_off + 4u <= max_off) ? (best_off + 4u) : max_off;
    for (off = fine_lo; off <= fine_hi; ++off) {
        int64_t sc = bell202_preamble_sync_score(pcm_in + off, min_bit_energy);
        if (sc > best_score) {
            best_score = sc;
            best_off = off;
        }
    }

    if (out_offset != NULL) {
        *out_offset = best_off;
    }
    return dri_lcb_bell202_demodulate_and_gate(
        pcm_in + best_off,
        n_samples - best_off,
        fsm,
        out
    );
}
