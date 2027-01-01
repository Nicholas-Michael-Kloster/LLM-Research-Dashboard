/* Nuclide Research ||| - Freestanding C99 Uniform Native Graphs Mathematical Core
 *
 * Pure integer / fixed-point (Q0.15 & Q16.16) C99 hardware-parity implementations
 * of GEM's core Operational Metacognition & statistical uncertainty functionals:
 *   - Kloster Superlevel-Set Volume A_tau(p) in Q0.15
 *   - Quadratic Purity M_2(p), Quartic M_4(p), and Quartic Sharpness Phi_4(p)
 *   - Mesoscopic Bandpass Lebesgue-Stieltjes Integral K_band(p)
 *   - Exact Integer Wilson 95% Score Confidence Interval in Q16.16
 *   - Exact Integer Brier Score in Q16.16
 *   - 64-bit Exact Bit-Restoring Integer Square Root (isqrt64)
 *
 * Strict freestanding constraints:
 *   - C99 (-std=c99 -ffreestanding -nostdlib -fno-builtin)
 *   - Zero libc imports (nm -u == 0), zero heap allocation, zero FPU/libm
 *   - Constitutional bitmask 0x09 (advisory_only=1, clinical_action_authorized=0,
 *     cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 *     zoe_clone_claimed=0, l5_agi_qualified=0)
 */
#ifndef DRI_UNIFORM_GRAPH_MATH_H
#define DRI_UNIFORM_GRAPH_MATH_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_UGM_MAGIC                0x55474D31u /* "UGM1" */
#define DRI_UGM_ABI_VERSION          0x00010000u /* v1.0.0 */
#define DRI_UGM_CONSTITUTIONAL_MASK  0x09u
#define DRI_UGM_Q15_ONE              32768u
#define DRI_UGM_Q16_ONE              65536u

/* ABI & Constitutional Probes */
uint32_t dri_ugm_abi_version(void);
uint32_t dri_ugm_constitutional_mask(void);

/* Exact 64-bit floor integer square root (zero FPU, overflow-free for all uint64_t) */
uint32_t dri_ugm_isqrt64(uint64_t x);

/* Exact Kloster strict superlevel-set volume A_tau(p) = |{i : probs_q15[i] > tau_q15}| */
uint32_t dri_ugm_kloster_a_tau_q15(
    const uint16_t *probs_q15,
    uint32_t len,
    uint16_t tau_q15
);

/* Quadratic purity M_2(p) = sum p_i^2 in Q0.15 */
uint32_t dri_ugm_moment_m2_q15(const uint16_t *probs_q15, uint32_t len);

/* Quartic moment M_4(p) = sum p_i^4 in Q0.15 */
uint32_t dri_ugm_moment_m4_q15(const uint16_t *probs_q15, uint32_t len);

/* Quartic sharpness Phi_4(p) = (sum p_i^4)^(1/4) in Q0.15 via exact double isqrt64 */
uint32_t dri_ugm_phi4_q15(const uint16_t *probs_q15, uint32_t len);

/* Mesoscopic bandpass Lebesgue-Stieltjes integral K_band(p) in Q0.15 */
uint32_t dri_ugm_k_band_q15(
    const uint16_t *probs_q15,
    uint32_t len,
    uint16_t tau_lo_q15,
    uint16_t tau_hi_q15
);

/* Exact integer Wilson 95% score confidence interval (z = 1.9599639845) in Q16.16.
 * Returns 0 on success, -1 if n == 0 or any output pointer is NULL. */
int32_t dri_ugm_wilson_ci95_q16(
    uint32_t k,
    uint32_t n,
    uint32_t *out_lo_q16,
    uint32_t *out_mid_q16,
    uint32_t *out_hi_q16
);

/* Exact integer Brier score (1/n) * sum (c_i - y_i)^2 in Q16.16 */
uint32_t dri_ugm_brier_q16(
    const uint16_t *conf_q15,
    const uint8_t *outcomes,
    uint32_t len
);

#ifdef __cplusplus
}
#endif

#endif /* DRI_UNIFORM_GRAPH_MATH_H */
