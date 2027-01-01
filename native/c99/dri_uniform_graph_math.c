/* Nuclide Research ||| - Freestanding C99 Uniform Native Graphs Mathematical Core
 *
 * Compiles cleanly under:
 *   gcc -std=c99 -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fPIC -c
 * with zero libc undefined symbols (`nm -u == 0`), zero heap allocation, and zero FPU.
 */
#include "dri_uniform_graph_math.h"

/* z_95^2 = (1.959963984540054)^2 = 3.841458820694124 -> Q16.16 = 251754 */
#define DRI_UGM_Z95_SQ_Q16 251754ULL

uint32_t dri_ugm_abi_version(void) {
    return DRI_UGM_ABI_VERSION;
}

uint32_t dri_ugm_constitutional_mask(void) {
    return DRI_UGM_CONSTITUTIONAL_MASK;
}

uint32_t dri_ugm_isqrt64(uint64_t x) {
    uint64_t res = 0ULL;
    uint64_t bit = 1ULL << 62;
    while (bit > x) {
        bit >>= 2;
    }
    while (bit != 0ULL) {
        if (x >= res + bit) {
            x -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    return (uint32_t)res;
}

uint32_t dri_ugm_kloster_a_tau_q15(
    const uint16_t *probs_q15,
    uint32_t len,
    uint16_t tau_q15
) {
    uint32_t count = 0u;
    if (probs_q15 == NULL || len == 0u) {
        return 0u;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        if (probs_q15[i] > tau_q15) {
            ++count;
        }
    }
    return count;
}

uint32_t dri_ugm_moment_m2_q15(const uint16_t *probs_q15, uint32_t len) {
    uint64_t sum_q30 = 0ULL;
    if (probs_q15 == NULL || len == 0u) {
        return 0u;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        uint64_t p = (uint64_t)probs_q15[i];
        if (p > DRI_UGM_Q15_ONE) {
            p = DRI_UGM_Q15_ONE;
        }
        sum_q30 += p * p;
    }
    uint64_t m2 = (sum_q30 + 16384ULL) >> 15;
    if (m2 > DRI_UGM_Q15_ONE) {
        m2 = DRI_UGM_Q15_ONE;
    }
    return (uint32_t)m2;
}

uint32_t dri_ugm_moment_m4_q15(const uint16_t *probs_q15, uint32_t len) {
    uint64_t sum_q30 = 0ULL;
    if (probs_q15 == NULL || len == 0u) {
        return 0u;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        uint64_t p = (uint64_t)probs_q15[i];
        if (p > DRI_UGM_Q15_ONE) {
            p = DRI_UGM_Q15_ONE;
        }
        uint64_t p2 = p * p;                     /* Q30 <= 2^30 */
        uint64_t p4_q30 = (p2 * p2 + (1ULL << 29)) >> 30; /* Q30 */
        sum_q30 += p4_q30;
    }
    uint64_t m4 = (sum_q30 + 16384ULL) >> 15;
    if (m4 > DRI_UGM_Q15_ONE) {
        m4 = DRI_UGM_Q15_ONE;
    }
    return (uint32_t)m4;
}

uint32_t dri_ugm_phi4_q15(const uint16_t *probs_q15, uint32_t len) {
    /* Accumulate M_4 in Q48 so double isqrt64 recovers exact Q15 with zero FPU:
     *   p2 = p^2 (Q30), p4_q48 = (p2 * p2 + 2^11) >> 12 (Q48 <= 2^48).
     *   s1 = isqrt64(sum_q48) (Q24 <= 2^24).
     *   phi4_q15 = isqrt64(s1 << 6) (sqrt(Q30) = Q15 <= 32768). */
    uint64_t sum_q48 = 0ULL;
    if (probs_q15 == NULL || len == 0u) {
        return 0u;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        uint64_t p = (uint64_t)probs_q15[i];
        if (p > DRI_UGM_Q15_ONE) {
            p = DRI_UGM_Q15_ONE;
        }
        uint64_t p2 = p * p;
        uint64_t p4_q48 = (p2 * p2 + (1ULL << 11)) >> 12;
        sum_q48 += p4_q48;
    }
    uint64_t s1_q24 = (uint64_t)dri_ugm_isqrt64(sum_q48);
    uint32_t phi4 = dri_ugm_isqrt64(s1_q24 << 6);
    if (phi4 > DRI_UGM_Q15_ONE) {
        phi4 = DRI_UGM_Q15_ONE;
    }
    return phi4;
}

uint32_t dri_ugm_k_band_q15(
    const uint16_t *probs_q15,
    uint32_t len,
    uint16_t tau_lo_q15,
    uint16_t tau_hi_q15
) {
    uint64_t total = 0ULL;
    if (probs_q15 == NULL || len == 0u || tau_hi_q15 <= tau_lo_q15) {
        return 0u;
    }
    uint32_t lo = (uint32_t)tau_lo_q15;
    uint32_t hi = (uint32_t)tau_hi_q15;
    if (hi > DRI_UGM_Q15_ONE) {
        hi = DRI_UGM_Q15_ONE;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        uint32_t p = (uint32_t)probs_q15[i];
        if (p > DRI_UGM_Q15_ONE) {
            p = DRI_UGM_Q15_ONE;
        }
        if (p > lo) {
            uint32_t capped = (p < hi) ? p : hi;
            total += (uint64_t)(capped - lo);
        }
    }
    if (total > 0xFFFFFFFFULL) {
        return 0xFFFFFFFFu;
    }
    return (uint32_t)total;
}

int32_t dri_ugm_wilson_ci95_q16(
    uint32_t k,
    uint32_t n,
    uint32_t *out_lo_q16,
    uint32_t *out_mid_q16,
    uint32_t *out_hi_q16
) {
    if (n == 0u || out_lo_q16 == NULL || out_mid_q16 == NULL || out_hi_q16 == NULL) {
        return -1;
    }
    if (k > n) {
        k = n;
    }
    uint64_t n64 = (uint64_t)n;
    uint64_t k64 = (uint64_t)k;
    uint64_t denom_q16 = (n64 << 16) + DRI_UGM_Z95_SQ_Q16; /* (n + z^2) in Q16 */
    uint64_t two_denom = denom_q16 << 1;

    /* center = (2*k + z^2) / (2*(n + z^2)) in Q16 */
    uint64_t num_center_q16 = (k64 << 17) + DRI_UGM_Z95_SQ_Q16;
    uint64_t mid_q16 = ((num_center_q16 << 16) + denom_q16) / two_denom;

    /* rad = sqrt(z^2 * (4*k*(n-k)/n + z^2)) / (2*(n + z^2)) in Q16.
     * Compute 4*k*(n-k)*2^16 / n carefully without overflow for n up to 1e7. */
    uint64_t kk = k64 * (n64 - k64);
    uint64_t term_q16;
    if (kk <= (1ULL << 44)) {
        term_q16 = ((kk << 18) + (n64 >> 1)) / n64;
    } else {
        /* Split quotient + remainder to prevent overflow at huge n */
        uint64_t q_div = kk / n64;
        uint64_t r_mod = kk % n64;
        term_q16 = (q_div << 18) + ((r_mod << 18) / n64);
    }
    uint64_t inner_q16 = term_q16 + DRI_UGM_Z95_SQ_Q16;
    uint64_t rad_num_q16 = (uint64_t)dri_ugm_isqrt64(DRI_UGM_Z95_SQ_Q16 * inner_q16);
    uint64_t rad_q16 = ((rad_num_q16 << 16) + denom_q16) / two_denom;

    uint64_t lo_q16 = (mid_q16 > rad_q16) ? (mid_q16 - rad_q16) : 0ULL;
    uint64_t hi_q16 = mid_q16 + rad_q16;
    if (hi_q16 > DRI_UGM_Q16_ONE) {
        hi_q16 = DRI_UGM_Q16_ONE;
    }
    if (mid_q16 > DRI_UGM_Q16_ONE) {
        mid_q16 = DRI_UGM_Q16_ONE;
    }
    *out_lo_q16 = (uint32_t)lo_q16;
    *out_mid_q16 = (uint32_t)mid_q16;
    *out_hi_q16 = (uint32_t)hi_q16;
    return 0;
}

uint32_t dri_ugm_brier_q16(
    const uint16_t *conf_q15,
    const uint8_t *outcomes,
    uint32_t len
) {
    uint64_t sum_q30 = 0ULL;
    if (conf_q15 == NULL || outcomes == NULL || len == 0u) {
        return 0u;
    }
    for (uint32_t i = 0u; i < len; ++i) {
        int64_t c = (int64_t)conf_q15[i];
        if (c > (int64_t)DRI_UGM_Q15_ONE) {
            c = (int64_t)DRI_UGM_Q15_ONE;
        }
        int64_t y = outcomes[i] ? (int64_t)DRI_UGM_Q15_ONE : 0LL;
        int64_t d = c - y;
        sum_q30 += (uint64_t)(d * d);
    }
    /* Convert mean Q30 to Q16: divide by (len * 2^14) with rounding */
    uint64_t denom = (uint64_t)len << 14;
    uint64_t brier = (sum_q30 + (denom >> 1)) / denom;
    if (brier > DRI_UGM_Q16_ONE) {
        brier = DRI_UGM_Q16_ONE;
    }
    return (uint32_t)brier;
}
