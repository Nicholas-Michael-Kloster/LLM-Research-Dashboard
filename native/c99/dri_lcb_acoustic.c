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

static uint64_t iq_energy(const int16_t *seg, uint32_t phase_inc) {
    int64_t acc_i = 0;
    int64_t acc_q = 0;
    uint32_t phase = 0u;
    uint32_t s;
    for (s = 0u; s < DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT; ++s) {
        uint8_t si = (uint8_t)(phase >> 24);
        uint8_t ci = (uint8_t)(si + 64u);
        int64_t x = (int64_t)seg[s];
        acc_i += x * (int64_t)SIN_Q15_256[ci];
        acc_q += x * (int64_t)SIN_Q15_256[si];
        phase += phase_inc;
    }
    acc_i >>= 12;
    acc_q >>= 12;
    return (uint64_t)(acc_i * acc_i + acc_q * acc_q);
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
    uint8_t pre;
    uint8_t b0;
    uint8_t b1;

    if (pcm_in == NULL || fsm == NULL || out == NULL || n_samples < DRI_LCB_ACOUSTIC_FRAME_SAMPLES) {
        return -1;
    }

    for (bit_idx = 0u; bit_idx < DRI_LCB_ACOUSTIC_FRAME_BITS; ++bit_idx) {
        const int16_t *seg = pcm_in + (size_t)(bit_idx * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT);
        uint64_t e0 = iq_energy(seg, PHASE_INC_SPACE_1200);
        uint64_t e1 = iq_energy(seg, PHASE_INC_MARK_2200);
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
