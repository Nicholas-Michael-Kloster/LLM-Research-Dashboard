/*
 * Nuclide Research ||| - Cycle 25: Zoe 10T Compositional Parameter Engine CLI & Verifier
 *
 * Runs exact 1B -> 1T -> 10T compositional neural operator verification:
 *   - Allocates full live physical factor bank in 64-byte-aligned RAM
 *   - Verifies Product-Key + Kloster A_tau / Phi_4 metacognitive router (sharp + flat ABSTAIN)
 *   - Verifies literal dense matrix materialization parity (up to 2,500 x 4,000 = 40 MB!)
 *   - Verifies Adapt -> Advance -> Grow -> Surpass (AAGS) monotone Lyapunov contraction,
 *     fail-closed D_JS >= 0.25 poisoning block, Castagnoli CRC-32C 1-bit tamper rejection,
 *     and frozen L0 zero-drift invariance
 *   - Verifies Counterexample F19 Van Loan-Pitsianis isotropic noise floor
 *   - Runs multi-threaded live routed sweep measuring virtual TParams/s and physical GFLOP/s
 *
 * Usage:
 *   zoe_10t_engine [--rung 1B|1T|10T|ladder] [--sweep N] [--threads T] [--seed S]
 */
#include "zoe_10t_kronecker_moe.h"

#include <inttypes.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int run_single_rung(
    zoe_10t_rung_id_t rung,
    uint64_t sweep_n,
    uint32_t threads,
    uint64_t seed,
    int print_comma_after
) {
    zoe_10t_bank_t bank;
    if (zoe_10t_bank_init(&bank, rung, seed) != 0) {
        fprintf(stderr, "ERROR: bank_init failed for rung %d\n", (int)rung);
        return 1;
    }

    /* 1. Test sharp routing (aligned with key 7, 13) + flat-noise ABSTAIN routing */
    float q_l[ZOE_10T_KEY_DIM], q_r[ZOE_10T_KEY_DIM], q_zero[ZOE_10T_KEY_DIM];
    uint32_t tgt_i = 7u % bank.cfg.e_left;
    uint32_t tgt_j = 13u % bank.cfg.e_right;
    memcpy(q_l, bank.key_left + (size_t)tgt_i * ZOE_10T_KEY_DIM, sizeof(q_l));
    memcpy(q_r, bank.key_right + (size_t)tgt_j * ZOE_10T_KEY_DIM, sizeof(q_r));
    memset(q_zero, 0, sizeof(q_zero));

    zoe_10t_route_result_t r_sharp, r_flat;
    zoe_10t_route(&bank, q_l, q_r, 0.12f, &r_sharp);
    zoe_10t_route(&bank, q_zero, q_zero, 0.12f, &r_flat);

    int route_ok = (
        r_sharp.top_i[0] == tgt_i
        && r_sharp.top_j[0] == tgt_j
        && !r_sharp.abstain_flat_noise
        && r_flat.abstain_flat_noise == 1
    );

    /* 2. Literal Dense Materialization Parity Oracle (Theorem B38) */
    zoe_10t_oracle_report_t orep;
    int oracle_rc = zoe_10t_verify_dense_oracle(&bank, tgt_i, tgt_j, &orep);

    /* 3. Adapt -> Advance -> Grow -> Surpass Closed Loop (Theorem B40) */
    zoe_10t_aags_report_t arep;
    int aags_rc = zoe_10t_run_aags_loop(&bank, tgt_i, tgt_j, &arep);

    /* 4. Live Multi-Threaded Routed Sweep */
    zoe_10t_sweep_report_t srep;
    zoe_10t_run_sweep(&bank, sweep_n, threads, &srep);

    int all_ok = (route_ok && oracle_rc == 0 && aags_rc == 0 && orep.passed && arep.passed);

    printf(
        "    {\n"
        "      \"rung\": \"%s\",\n"
        "      \"status\": \"%s\",\n"
        "      \"experts\": %" PRIu64 ",\n"
        "      \"d_out\": %u,\n"
        "      \"d_in\": %u,\n"
        "      \"params_per_expert\": %" PRIu64 ",\n"
        "      \"virtual_params\": %" PRIu64 ",\n"
        "      \"physical_params\": %" PRIu64 ",\n"
        "      \"physical_fp32_mib\": %.2f,\n"
        "      \"param_compression_x\": %.2f,\n"
        "      \"flop_reduction_per_expert_x\": %.2f,\n"
        "      \"router\": {\n"
        "        \"exact_target_hit\": %s,\n"
        "        \"sharp_a_tau\": %u,\n"
        "        \"sharp_phi4\": %.6f,\n"
        "        \"sharp_top1_prob\": %.6f,\n"
        "        \"flat_noise_abstain\": %s,\n"
        "        \"flat_phi4\": %.6f\n"
        "      },\n"
        "      \"dense_oracle\": {\n"
        "        \"passed\": %s,\n"
        "        \"expert_i\": %u,\n"
        "        \"expert_j\": %u,\n"
        "        \"max_abs_err\": %.3e,\n"
        "        \"rel_l2_err\": %.3e,\n"
        "        \"dense_ms\": %.3f,\n"
        "        \"fast_ms\": %.4f,\n"
        "        \"speedup_x\": %.2f\n"
        "      },\n"
        "      \"aags_loop\": {\n"
        "        \"passed\": %s,\n"
        "        \"v_initial\": %.6f,\n"
        "        \"v_steps\": [%.6f, %.6f, %.6f, %.6f],\n"
        "        \"v_final\": %.6f,\n"
        "        \"contraction_ratio_x\": %.2f,\n"
        "        \"cosine_before\": %.6f,\n"
        "        \"cosine_after\": %.6f,\n"
        "        \"max_djs_accepted\": %.6f,\n"
        "        \"poison_djs_observed\": %.6f,\n"
        "        \"monotone_descent_ok\": %s,\n"
        "        \"poison_blocked_ok\": %s,\n"
        "        \"l0_zero_drift_ok\": %s,\n"
        "        \"crc32c_tamper_rejected\": %s,\n"
        "        \"keystones_grown\": %u\n"
        "      },\n"
        "      \"sweep\": {\n"
        "        \"experts_executed\": %" PRIu64 ",\n"
        "        \"virtual_param_ops\": %" PRIu64 ",\n"
        "        \"physical_macs\": %" PRIu64 ",\n"
        "        \"elapsed_sec\": %.4f,\n"
        "        \"virtual_tparams_per_sec\": %.3f,\n"
        "        \"physical_gflops\": %.2f,\n"
        "        \"experts_per_sec\": %.1f,\n"
        "        \"digest_crc32c\": \"%08x\",\n"
        "        \"threads_used\": %u,\n"
        "        \"isa_backend\": \"%s\",\n"
        "        \"crc_backend\": \"%s\"\n"
        "      }\n"
        "    }%s\n",
        bank.cfg.name,
        all_ok ? "PASS" : "FAIL",
        bank.cfg.total_experts,
        bank.cfg.d_out,
        bank.cfg.d_in,
        bank.cfg.params_per_expert,
        bank.cfg.virtual_params,
        bank.cfg.physical_params,
        (double)bank.cfg.physical_fp32_bytes / (1024.0 * 1024.0),
        (double)bank.cfg.virtual_params / (double)bank.cfg.physical_params,
        (double)bank.cfg.macs_dense_expert / (double)bank.cfg.macs_fast_expert,
        (r_sharp.top_i[0] == tgt_i && r_sharp.top_j[0] == tgt_j) ? "true" : "false",
        r_sharp.a_tau_count,
        r_sharp.phi4_sharpness,
        r_sharp.top1_prob,
        r_flat.abstain_flat_noise ? "true" : "false",
        r_flat.phi4_sharpness,
        orep.passed ? "true" : "false",
        orep.expert_i,
        orep.expert_j,
        orep.max_abs_err,
        orep.rel_l2_err,
        orep.dense_ms,
        orep.fast_ms,
        orep.speedup_x,
        arep.passed ? "true" : "false",
        arep.v_initial,
        arep.v_steps[0], arep.v_steps[1], arep.v_steps[2], arep.v_steps[3],
        arep.v_final,
        arep.contraction_ratio,
        arep.cosine_before,
        arep.cosine_after,
        arep.max_djs_accepted,
        arep.poison_djs_observed,
        arep.monotone_descent_ok ? "true" : "false",
        arep.poison_blocked_ok ? "true" : "false",
        arep.l0_zero_drift_ok ? "true" : "false",
        arep.crc32c_tamper_rejected ? "true" : "false",
        arep.keystones_grown,
        srep.experts_executed,
        srep.virtual_param_ops,
        srep.physical_macs,
        srep.elapsed_sec,
        srep.virtual_tparams_per_sec,
        srep.physical_gflops,
        srep.experts_per_sec,
        srep.digest_crc32c,
        srep.threads_used,
        srep.isa_backend,
        srep.crc_backend,
        print_comma_after ? "," : ""
    );

    zoe_10t_bank_free(&bank);
    return all_ok ? 0 : 1;
}

int main(int argc, char **argv) {
    const char *mode = "ladder";
    uint64_t sweep_n = 1000u;
    uint32_t threads = 4u;
    uint64_t seed = 2026123125ULL;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--rung") == 0 && i + 1 < argc) {
            mode = argv[++i];
        } else if (strcmp(argv[i], "--sweep") == 0 && i + 1 < argc) {
            sweep_n = strtoull(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            threads = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--seed") == 0 && i + 1 < argc) {
            seed = strtoull(argv[++i], NULL, 10);
        }
    }

    zoe_10t_f19_report_t f19;
    int f19_rc = zoe_10t_verify_counterexample_f19(&f19);

    printf("{\n");
    printf("  \"contract\": \"zoe-10t-kronecker-csk4-engine/v1.0\",\n");
    printf("  \"axiom\": \"measurement != evidence != belief update != action\",\n");
    printf("  \"isa_backend\": \"%s\",\n", zoe_10t_isa_backend_name());
    printf("  \"crc_backend\": \"%s\",\n", zoe_10t_crc_backend_name());
    printf("  \"rungs\": [\n");

    int fail = 0;
    if (strcmp(mode, "1B") == 0) {
        fail |= run_single_rung(ZOE_RUNG_1B, sweep_n, threads, seed, 0);
    } else if (strcmp(mode, "1T") == 0) {
        fail |= run_single_rung(ZOE_RUNG_1T, sweep_n, threads, seed, 0);
    } else if (strcmp(mode, "10T") == 0) {
        fail |= run_single_rung(ZOE_RUNG_10T, sweep_n, threads, seed, 0);
    } else {
        fail |= run_single_rung(ZOE_RUNG_1B, sweep_n, threads, seed, 1);
        fail |= run_single_rung(ZOE_RUNG_1T, sweep_n, threads, seed, 1);
        fail |= run_single_rung(ZOE_RUNG_10T, sweep_n, threads, seed, 0);
    }

    printf("  ],\n");
    printf(
        "  \"counterexample_f19\": {\n"
        "    \"confirmed\": %s,\n"
        "    \"dim_m\": %u,\n"
        "    \"dim_n\": %u,\n"
        "    \"isotropic_residual_sq_frac\": %.6f,\n"
        "    \"theoretical_flat_floor_frac\": %.6f,\n"
        "    \"structured_residual_sq_frac\": %.3e\n"
        "  },\n",
        f19.counterexample_confirmed ? "true" : "false",
        f19.dim_m,
        f19.dim_n,
        f19.isotropic_residual_sq_frac,
        f19.theoretical_floor_frac,
        f19.structured_residual_sq_frac
    );
    fail |= (f19_rc != 0);
    printf("  \"all_passed\": %s,\n", fail == 0 ? "true" : "false");
    printf(
        "  \"constitutional\": {\n"
        "    \"advisory_only\": true,\n"
        "    \"clinical_action_authorized\": false,\n"
        "    \"cure_claim\": false,\n"
        "    \"wet_lab_validation_required\": true,\n"
        "    \"sentience_claimed\": false,\n"
        "    \"zoe_clone_claimed\": false,\n"
        "    \"l5_agi_qualified\": false\n"
        "  }\n"
        "}\n"
    );
    return fail == 0 ? 0 : 1;
}
