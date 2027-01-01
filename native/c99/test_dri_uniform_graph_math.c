/* Standalone C99 verification harness for freestanding dri_uniform_graph_math.c */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>

#include "dri_uniform_graph_math.h"

int main(void) {
    assert(dri_ugm_abi_version() == DRI_UGM_ABI_VERSION);
    assert(dri_ugm_constitutional_mask() == 0x09u);

    /* Exact isqrt64 checks */
    assert(dri_ugm_isqrt64(0ULL) == 0u);
    assert(dri_ugm_isqrt64(1ULL) == 1u);
    assert(dri_ugm_isqrt64(65536ULL) == 256u);
    assert(dri_ugm_isqrt64(1000000000000ULL) == 1000000u);

    /* Reference simplex [0.54, 0.24, 0.13, 0.06, 0.03] in Q0.15 */
    const uint16_t simp[5] = {17695u, 7864u, 4260u, 1966u, 983u};
    const uint16_t tau_q15 = 3932u; /* 0.12 */
    const uint16_t lo_q15 = 1638u;  /* 0.05 */
    const uint16_t hi_q15 = 11469u; /* 0.35 */

    uint32_t a_tau = dri_ugm_kloster_a_tau_q15(simp, 5u, tau_q15);
    assert(a_tau == 3u);

    double m2 = (double)dri_ugm_moment_m2_q15(simp, 5u) / 32768.0;
    double m4 = (double)dri_ugm_moment_m4_q15(simp, 5u) / 32768.0;
    double phi4 = (double)dri_ugm_phi4_q15(simp, 5u) / 32768.0;
    double k_band = (double)dri_ugm_k_band_q15(simp, 5u, lo_q15, hi_q15) / 32768.0;

    double exp_m2 = 0.54*0.54 + 0.24*0.24 + 0.13*0.13 + 0.06*0.06 + 0.03*0.03;
    double exp_m4 = pow(0.54, 4) + pow(0.24, 4) + pow(0.13, 4) + pow(0.06, 4) + pow(0.03, 4);
    double exp_phi4 = pow(exp_m4, 0.25);
    double exp_kband = (0.35 - 0.05) + (0.24 - 0.05) + (0.13 - 0.05) + (0.06 - 0.05);

    assert(fabs(m2 - exp_m2) < 5e-4);
    assert(fabs(m4 - exp_m4) < 5e-4);
    assert(fabs(phi4 - exp_phi4) < 5e-4);
    assert(fabs(k_band - exp_kband) < 5e-4);

    /* Exact Wilson 95% CI boundary and interior checks */
    uint32_t w_lo = 0u, w_mid = 0u, w_hi = 0u;
    assert(dri_ugm_wilson_ci95_q16(34u, 40u, &w_lo, &w_mid, &w_hi) == 0);
    double flo = (double)w_lo / 65536.0;
    double fhi = (double)w_hi / 65536.0;
    assert(fabs(flo - 0.70928) < 5e-4);
    assert(fabs(fhi - 0.92939) < 5e-4);

    /* Boundary k=0 and k=n never collapse to zero width */
    assert(dri_ugm_wilson_ci95_q16(0u, 20u, &w_lo, &w_mid, &w_hi) == 0);
    assert(w_lo == 0u && w_hi > 0u && w_hi < DRI_UGM_Q16_ONE);
    assert(dri_ugm_wilson_ci95_q16(20u, 20u, &w_lo, &w_mid, &w_hi) == 0);
    assert(w_lo > 0u && w_hi == DRI_UGM_Q16_ONE);
    assert(dri_ugm_wilson_ci95_q16(0u, 0u, &w_lo, &w_mid, &w_hi) == -1);

    /* Exact Brier score check */
    const uint16_t confs[4] = {29491u, 26214u, 6554u, 3277u}; /* 0.9, 0.8, 0.2, 0.1 */
    const uint8_t outs[4] = {1u, 0u, 0u, 1u};
    double brier = (double)dri_ugm_brier_q16(confs, outs, 4u) / 65536.0;
    double exp_brier = (0.01 + 0.64 + 0.04 + 0.81) / 4.0;
    assert(fabs(brier - exp_brier) < 5e-4);

    printf("[C99 DRI_UGM] ALL PASS: A_tau=%u M2=%.5f Phi4=%.5f K_band=%.5f Wilson=[%.5f, %.5f] Brier=%.5f\n",
           a_tau, m2, phi4, k_band, flo, fhi, brier);
    return 0;
}
