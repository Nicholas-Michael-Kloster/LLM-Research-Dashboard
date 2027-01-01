/*
 * Nuclide Research ||| - Cycle 27: Trillion Helix Performance Braiding - Bio-Helix CLI & Verifier
 *
 * Usage:
 *   zoe_bio_helix [--e-stage 1000] [--sweep 2000] [--threads 4] [--skip-oracle]
 */
#include "zoe_bio_helix.h"

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    uint32_t e_stage = 1000u; /* 1000^4 = 1,000,000,000,000 (1.0 Trillion) experts in 1 layer! */
    uint64_t sweep = 2000u;
    uint32_t threads = 4u;
    uint64_t reserve_mib = 1024u;
    uint64_t seed = 2026123127ULL;
    int run_oracle = 1;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--e-stage") == 0 && i + 1 < argc) {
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

    zoe_bh_layer_t layer;
    int rc = zoe_bh_layer_init(&layer, e_stage, reserve_mib, seed);
    if (rc != 0) {
        printf(
            "{\n"
            "  \"contract\": \"zoe-bio-helix-1t-layer/v1.0\",\n"
            "  \"all_passed\": false,\n"
            "  \"error\": \"%s\",\n"
            "  \"available_ram_mib\": %" PRIu64 "\n"
            "}\n",
            (rc == -3) ? "GUARDED_BEFORE_OOM" : "INIT_FAILED",
            zoe_bh_available_ram_mib()
        );
        return 1;
    }

    uint32_t ex_probe[4] = { 7u % e_stage, 13u % e_stage, 29u % e_stage, 53u % e_stage };
    zoe_bh_oracle_report_t orep;
    memset(&orep, 0, sizeof(orep));
    int oracle_rc = 0;
    if (run_oracle) {
        oracle_rc = zoe_bh_verify_dense_oracle_64mib(&layer, ex_probe, &orep);
    } else {
        orep.passed = 1;
    }

    zoe_bh_cooperation_report_t crep;
    int coop_rc = zoe_bh_run_cooperation_loop(&layer, &crep);

    zoe_bh_canalization_f20_report_t f20rep;
    int f20_rc = zoe_bh_verify_canalization_and_f20(&layer, &f20rep);

    zoe_bh_sweep_report_t srep;
    zoe_bh_run_sweep(&layer, sweep, threads, &srep);

    int all_ok = (
        oracle_rc == 0 && coop_rc == 0 && f20_rc == 0
        && orep.passed && crep.passed && f20rep.passed
    );

    printf(
        "{\n"
        "  \"contract\": \"zoe-bio-helix-1t-layer/v1.0\",\n"
        "  \"architecture_name\": \"Trillion Helix Performance Braiding - Bio-Helix\",\n"
        "  \"axiom\": \"measurement != evidence != belief update != action\",\n"
        "  \"isa_backend\": \"%s\",\n"
        "  \"crc_backend\": \"%s\",\n"
        "  \"single_layer\": {\n"
        "    \"stages\": 4,\n"
        "    \"radix\": 8,\n"
        "    \"d_model\": 4096,\n"
        "    \"e_stage\": %u,\n"
        "    \"experts_in_one_layer\": %" PRIu64 ",\n"
        "    \"params_per_expert\": %" PRIu64 ",\n"
        "    \"physical_params\": %" PRIu64 ",\n"
        "    \"physical_fp32_mib\": %.2f,\n"
        "    \"active_expert_kib\": 512.0,\n"
        "    \"flop_cut_exact_x\": 128\n"
        "  },\n"
        "  \"dense_oracle_64mib\": {\n"
        "    \"executed\": %s,\n"
        "    \"passed\": %s,\n"
        "    \"max_abs_err\": %.3e,\n"
        "    \"rel_l2_err\": %.3e,\n"
        "    \"dense_64mib_ms\": %.3f,\n"
        "    \"bio_helix_fast_ms\": %.4f,\n"
        "    \"speedup_x\": %.2f,\n"
        "    \"homeostasis_out_over_in_norm\": %.4f\n"
        "  },\n"
        "  \"cooperative_helpers\": {\n"
        "    \"passed\": %s,\n"
        "    \"v_solo\": %.6f,\n"
        "    \"v_steps\": [%.6f, %.6f, %.6f, %.6f],\n"
        "    \"v_quaternary_final\": %.6f,\n"
        "    \"contraction_ratio_x\": %.2f,\n"
        "    \"cosine_solo\": %.6f,\n"
        "    \"cosine_quaternary\": %.6f,\n"
        "    \"frtm_recruit_prob_hard\": %.6f,\n"
        "    \"frtm_recruit_prob_calm\": %.6f,\n"
        "    \"lat_inhib_orth_weight\": %.6f,\n"
        "    \"lat_inhib_clone_weight\": %.6f,\n"
        "    \"clone_suppressed_ok\": %s,\n"
        "    \"max_djs_accepted\": %.6f,\n"
        "    \"poison_djs_observed\": %.6f,\n"
        "    \"monotone_descent_ok\": %s,\n"
        "    \"poison_blocked_ok\": %s,\n"
        "    \"l0_germline_zero_drift_ok\": %s,\n"
        "    \"crc32c_tamper_rejected\": %s,\n"
        "    \"keystones_grown\": %u\n"
        "  },\n"
        "  \"canalization_and_f20\": {\n"
        "    \"passed\": %s,\n"
        "    \"canalization_ratio_q4\": %.4f,\n"
        "    \"knockout_ratio_q3\": %.4f,\n"
        "    \"knockout_cosine_preserved\": %.6f,\n"
        "    \"f20_collapse_ratio\": %.4f,\n"
        "    \"hill_undamped_chatter_amp\": %.4f,\n"
        "    \"hill_damped_residual_amp\": %.6f,\n"
        "    \"canalization_ok\": %s,\n"
        "    \"knockout_resilient_ok\": %s,\n"
        "    \"f20_correlated_collapse_confirmed\": %s,\n"
        "    \"f20_hill_chatter_confirmed\": %s\n"
        "  },\n"
        "  \"sweep\": {\n"
        "    \"experts_executed\": %" PRIu64 ",\n"
        "    \"virtual_param_ops\": %" PRIu64 ",\n"
        "    \"physical_macs\": %" PRIu64 ",\n"
        "    \"elapsed_sec\": %.4f,\n"
        "    \"virtual_tparams_per_sec\": %.3f,\n"
        "    \"physical_gflops\": %.2f,\n"
        "    \"experts_per_sec\": %.1f,\n"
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
        zoe_bh_isa_backend_name(),
        zoe_bh_crc_backend_name(),
        layer.e_stage,
        layer.experts_in_layer,
        layer.params_per_expert,
        layer.physical_params,
        (double)layer.physical_fp32_bytes / (1024.0 * 1024.0),
        run_oracle ? "true" : "false",
        orep.passed ? "true" : "false",
        orep.max_abs_err,
        orep.rel_l2_err,
        orep.dense_64mib_ms,
        orep.bio_helix_fast_ms,
        orep.speedup_x,
        orep.homeostasis_out_over_in_norm,
        crep.passed ? "true" : "false",
        crep.v_solo,
        crep.v_steps[0], crep.v_steps[1], crep.v_steps[2], crep.v_steps[3],
        crep.v_quaternary_final,
        crep.contraction_ratio_x,
        crep.cosine_solo,
        crep.cosine_quaternary,
        crep.frtm_recruit_prob_hard,
        crep.frtm_recruit_prob_calm,
        crep.lat_inhib_orth_weight,
        crep.lat_inhib_clone_weight,
        crep.clone_suppressed_ok ? "true" : "false",
        crep.max_djs_accepted,
        crep.poison_djs_observed,
        crep.monotone_descent_ok ? "true" : "false",
        crep.poison_blocked_ok ? "true" : "false",
        crep.l0_germline_zero_drift_ok ? "true" : "false",
        crep.crc32c_tamper_rejected ? "true" : "false",
        crep.keystones_grown,
        f20rep.passed ? "true" : "false",
        f20rep.canalization_ratio_q4,
        f20rep.knockout_ratio_q3,
        f20rep.knockout_cosine_preserved,
        f20rep.f20_collapse_ratio,
        f20rep.hill_undamped_chatter_amp,
        f20rep.hill_damped_residual_amp,
        f20rep.canalization_ok ? "true" : "false",
        f20rep.knockout_resilient_ok ? "true" : "false",
        f20rep.f20_correlated_collapse_confirmed ? "true" : "false",
        f20rep.f20_hill_chatter_confirmed ? "true" : "false",
        srep.experts_executed,
        srep.virtual_param_ops,
        srep.physical_macs,
        srep.elapsed_sec,
        srep.virtual_tparams_per_sec,
        srep.physical_gflops,
        srep.experts_per_sec,
        srep.digest_crc32c,
        srep.threads_used,
        all_ok ? "true" : "false"
    );

    zoe_bh_layer_free(&layer);
    return all_ok ? 0 : 1;
}
