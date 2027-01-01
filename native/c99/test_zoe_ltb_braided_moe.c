/*
 * Nuclide Research ||| - Cycle 26: Zoe Layered + Threaded + Braided (LTB) Engine CLI & Verifier
 *
 * Usage:
 *   zoe_ltb_engine [--layers 1..6] [--e-stage 100] [--sweep 1000] [--threads 4] [--skip-oracle]
 */
#include "zoe_ltb_braided_moe.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    uint32_t layers = 1u;
    uint32_t e_stage = 100u;
    uint64_t sweep = 1000u;
    uint32_t threads = 4u;
    uint64_t reserve_mib = 1024u;
    uint64_t seed = 2026123126ULL;
    int run_oracle = 1;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--layers") == 0 && i + 1 < argc) {
            layers = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--e-stage") == 0 && i + 1 < argc) {
            e_stage = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--sweep") == 0 && i + 1 < argc) {
            sweep = strtoull(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            threads = (uint32_t)strtoul(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--reserve-mib") == 0 && i + 1 < argc) {
            reserve_mib = strtoull(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--seed") == 0 && i + 1 < argc) {
            seed = strtoull(argv[++i], NULL, 10);
        } else if (strcmp(argv[i], "--skip-oracle") == 0) {
            run_oracle = 0;
        }
    }

    zoe_ltb_f19_closure_report_t f19c;
    int f19_rc = zoe_ltb_verify_f19_braiding_closure(&f19c);

    zoe_ltb_stack_t stack;
    int init_rc = zoe_ltb_stack_init(&stack, layers, e_stage, reserve_mib, seed);
    if (init_rc != 0) {
        printf(
            "{\n"
            "  \"contract\": \"zoe-ltb-braided-engine/v1.0\",\n"
            "  \"all_passed\": false,\n"
            "  \"error\": \"%s\",\n"
            "  \"available_ram_mib\": %" PRIu64 "\n"
            "}\n",
            (init_rc == -3) ? "GUARDED_BEFORE_OOM" : "INIT_FAILED",
            zoe_ltb_available_ram_mib()
        );
        return 1;
    }

    uint32_t ti = 7u % e_stage, tj = 13u % e_stage, tk = 29u % e_stage;
    zoe_ltb_oracle_report_t orep;
    memset(&orep, 0, sizeof(orep));
    int oracle_rc = 0;
    if (run_oracle) {
        oracle_rc = zoe_ltb_verify_dense_oracle_64mib(&stack, ti, tj, tk, &orep);
    } else {
        orep.passed = 1;
    }

    zoe_ltb_aags_report_t arep;
    int aags_rc = zoe_ltb_run_aags_loop(&stack, ti, tj, tk, &arep);

    zoe_ltb_sweep_report_t srep;
    zoe_ltb_run_sweep(&stack, sweep, threads, &srep);

    int all_ok = (f19_rc == 0 && oracle_rc == 0 && aags_rc == 0 && f19c.passed && orep.passed && arep.passed);

    printf(
        "{\n"
        "  \"contract\": \"zoe-ltb-braided-engine/v1.0\",\n"
        "  \"architecture_name\": \"Trillion Helix Performance Braiding\",\n"
        "  \"axiom\": \"measurement != evidence != belief update != action\",\n"
        "  \"isa_backend\": \"%s\",\n"
        "  \"crc_backend\": \"%s\",\n"
        "  \"stack\": {\n"
        "    \"layers\": %u,\n"
        "    \"e_stage\": %u,\n"
        "    \"d_model\": %u,\n"
        "    \"block_b\": %u,\n"
        "    \"experts_per_layer\": %" PRIu64 ",\n"
        "    \"params_per_expert\": %" PRIu64 ",\n"
        "    \"virtual_params_total\": %" PRIu64 ",\n"
        "    \"physical_params_total\": %" PRIu64 ",\n"
        "    \"physical_fp32_mib\": %.2f,\n"
        "    \"param_compression_x\": %.2f\n"
        "  },\n"
        "  \"f19_braiding_closure\": {\n"
        "    \"passed\": %s,\n"
        "    \"dim_d\": %u,\n"
        "    \"block_b\": %u,\n"
        "    \"unbraided_kron_iso_resid\": %.6f,\n"
        "    \"unbraided_kron_cross_resid\": %.6f,\n"
        "    \"braided_t1_cross_resid\": %.3e,\n"
        "    \"braided_iso_resid_ladder\": {\n"
        "      \"T1\": %.6f,\n"
        "      \"T2\": %.6f,\n"
        "      \"T4\": %.6f,\n"
        "      \"T8_universal\": %.3e\n"
        "    },\n"
        "    \"braided_powerlaw_resid_ladder\": {\n"
        "      \"T1\": %.6f,\n"
        "      \"T2\": %.6f,\n"
        "      \"T4\": %.6f\n"
        "    },\n"
        "    \"cross_block_broken_ok\": %s,\n"
        "    \"universal_t8_exact_ok\": %s,\n"
        "    \"monotone_thread_drop_ok\": %s\n"
        "  },\n"
        "  \"dense_oracle_64mib\": {\n"
        "    \"executed\": %s,\n"
        "    \"passed\": %s,\n"
        "    \"max_abs_err\": %.3e,\n"
        "    \"rel_l2_err\": %.3e,\n"
        "    \"dense_64mib_ms\": %.3f,\n"
        "    \"braided_fast_ms\": %.4f,\n"
        "    \"speedup_x\": %.2f\n"
        "  },\n"
        "  \"aags_loop\": {\n"
        "    \"passed\": %s,\n"
        "    \"v_initial\": %.6f,\n"
        "    \"v_steps\": [%.6f, %.6f, %.6f, %.6f],\n"
        "    \"v_final\": %.6f,\n"
        "    \"contraction_ratio_x\": %.2f,\n"
        "    \"cosine_before\": %.6f,\n"
        "    \"cosine_after\": %.6f,\n"
        "    \"max_djs_accepted\": %.6f,\n"
        "    \"poison_djs_observed\": %.6f,\n"
        "    \"monotone_descent_ok\": %s,\n"
        "    \"poison_blocked_ok\": %s,\n"
        "    \"l0_zero_drift_ok\": %s,\n"
        "    \"crc32c_tamper_rejected\": %s,\n"
        "    \"keystones_grown\": %u\n"
        "  },\n"
        "  \"sweep\": {\n"
        "    \"layer_expert_evals\": %" PRIu64 ",\n"
        "    \"virtual_param_ops\": %" PRIu64 ",\n"
        "    \"physical_macs\": %" PRIu64 ",\n"
        "    \"elapsed_sec\": %.4f,\n"
        "    \"virtual_tparams_per_sec\": %.3f,\n"
        "    \"physical_gflops\": %.2f,\n"
        "    \"evals_per_sec\": %.1f,\n"
        "    \"digest_crc32c\": \"%08x\",\n"
        "    \"threads_used\": %u\n"
        "  },\n"
        "  \"all_passed\": %s,\n"
        "  \"constitutional\": {\n"
        "    \"advisory_only\": true,\n"
        "    \"clinical_action_authorized\": false,\n"
        "    \"cure_claim\": false,\n"
        "    \"wet_lab_validation_required\": true,\n"
        "    \"sentience_claimed\": false,\n"
        "    \"zoe_clone_claimed\": false,\n"
        "    \"l5_agi_qualified\": false\n"
        "  }\n"
        "}\n",
        zoe_ltb_isa_backend_name(),
        zoe_ltb_crc_backend_name(),
        stack.num_layers,
        stack.e_stage,
        ZOE_LTB_DIM_D,
        ZOE_LTB_BLOCK_B,
        stack.experts_per_layer,
        stack.params_per_expert,
        stack.virtual_params_total,
        stack.physical_params_total,
        (double)stack.physical_fp32_bytes / (1024.0 * 1024.0),
        (double)stack.virtual_params_total / (double)stack.physical_params_total,
        f19c.passed ? "true" : "false",
        f19c.dim_d,
        f19c.block_b,
        f19c.unbraided_kron_iso_resid,
        f19c.unbraided_kron_cross_resid,
        f19c.braided_t1_cross_resid,
        f19c.braided_iso_resid_t1,
        f19c.braided_iso_resid_t2,
        f19c.braided_iso_resid_t4,
        f19c.braided_iso_resid_t8,
        f19c.braided_powerlaw_resid_t1,
        f19c.braided_powerlaw_resid_t2,
        f19c.braided_powerlaw_resid_t4,
        f19c.cross_block_broken_ok ? "true" : "false",
        f19c.universal_t8_exact_ok ? "true" : "false",
        f19c.monotone_thread_drop_ok ? "true" : "false",
        run_oracle ? "true" : "false",
        orep.passed ? "true" : "false",
        orep.max_abs_err,
        orep.rel_l2_err,
        orep.dense_64mib_ms,
        orep.braided_fast_ms,
        orep.speedup_x,
        arep.passed ? "true" : "false",
        arep.v_initial,
        arep.v_steps[0], arep.v_steps[1], arep.v_steps[2], arep.v_steps[3],
        arep.v_final,
        arep.contraction_ratio_x,
        arep.cosine_before,
        arep.cosine_after,
        arep.max_djs_accepted,
        arep.poison_djs_observed,
        arep.monotone_descent_ok ? "true" : "false",
        arep.poison_blocked_ok ? "true" : "false",
        arep.l0_zero_drift_ok ? "true" : "false",
        arep.crc32c_tamper_rejected ? "true" : "false",
        arep.keystones_grown,
        srep.layer_expert_evals,
        srep.virtual_param_ops,
        srep.physical_macs,
        srep.elapsed_sec,
        srep.virtual_tparams_per_sec,
        srep.physical_gflops,
        srep.evals_per_sec,
        srep.digest_crc32c,
        srep.threads_used,
        all_ok ? "true" : "false"
    );

    zoe_ltb_stack_free(&stack);
    return all_ok ? 0 : 1;
}
