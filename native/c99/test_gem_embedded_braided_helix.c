/*
 * ASan/UBSan C99 Test Harness for 7-Tier Embedded Braided Trillion Helix.
 */
#include "gem_embedded_braided_helix.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

static gem_ebh_engine_t g_eng;
static gem_ebh_hyper59_engine_t g_hyper;

int main(void) {
    if (!gem_ebh_verify_b2_identities()) {
        fprintf(stderr, "FAIL: B_2 motto identities failed\n");
        return 1;
    }

    if (gem_ebh_init(&g_eng, GEM_EBH_DEFAULT_EXONS, 20270101ULL) != 0) {
        fprintf(stderr, "FAIL: gem_ebh_init failed\n");
        return 2;
    }
    if (g_eng.virtual_braid_configs != 100000000000000ULL) {
        fprintf(stderr, "FAIL: expected 100T configs, got %llu\n", (unsigned long long)g_eng.virtual_braid_configs);
        return 3;
    }
    if (g_eng.physical_bytes != 1433600ULL) {
        fprintf(stderr, "FAIL: expected 1,433,600 B, got %llu\n", (unsigned long long)g_eng.physical_bytes);
        return 4;
    }

    float x_in[GEM_EBH_DIM];
    float y_out[GEM_EBH_DIM];
    for (uint32_t i = 0; i < GEM_EBH_DIM; ++i) {
        x_in[i] = sinf((float)(i + 1u) * 0.37f) + 0.25f * cosf((float)(i + 1u) * 1.13f);
    }

    uint32_t path[GEM_EBH_TIERS] = {7u, 19u, 42u, 63u, 81u, 94u, 99u};
    gem_ebh_run_report_t rep;
    if (gem_ebh_run_braid(&g_eng, path, x_in, y_out, 0.10f, 0.04f, 0.25f, 99u, &rep) != 0) {
        fprintf(stderr, "FAIL: gem_ebh_run_braid returned error\n");
        return 5;
    }
    if (!rep.passed || !rep.surpass_achieved || !rep.germline_intact_ok || !rep.causal_dag_ok) {
        fprintf(stderr, "FAIL: nominal 7-tier braid did not reach SURPASS (passed=%d b2=%u)\n", rep.passed, rep.final_b2_state);
        return 6;
    }
    if (rep.vdi_op_count != GEM_EBH_TOTAL_VDI_OPS) {
        fprintf(stderr, "FAIL: expected %u VDI ops, got %u\n", GEM_EBH_TOTAL_VDI_OPS, rep.vdi_op_count);
        return 7;
    }
    if (fabs(rep.homeostasis_ratio - 1.0) >= 1e-4) {
        fprintf(stderr, "FAIL: homeostasis ratio drift %.9f\n", rep.homeostasis_ratio);
        return 8;
    }
    if (rep.dense_oracle_max_abs_err >= 1e-4) {
        fprintf(stderr, "FAIL: dense oracle error %.9g\n", rep.dense_oracle_max_abs_err);
        return 9;
    }

    /* Fail-closed integrity fault injection at final tier 6 -> must drop SURPASS to IDLE */
    gem_ebh_run_report_t rep_fault;
    if (gem_ebh_run_braid(&g_eng, path, x_in, y_out, 0.10f, 0.04f, 0.25f, 6u, &rep_fault) != 0) {
        fprintf(stderr, "FAIL: fault-injected run returned error\n");
        return 10;
    }
    if (rep_fault.surpass_achieved != 0u || rep_fault.final_b2_state != GEM_EBH_B2_IDLE || !rep_fault.passed) {
        fprintf(stderr, "FAIL: fault injection did not fail closed (b2=%u)\n", rep_fault.final_b2_state);
        return 11;
    }

    /* Germline 1-float tamper detection -> must flag germline_intact_ok == 0 and drop SURPASS */
    float orig = g_eng.exons[3][42][17];
    g_eng.exons[3][42][17] = orig + 0.01f;
    gem_ebh_run_report_t rep_tamper;
    if (gem_ebh_run_braid(&g_eng, path, x_in, y_out, 0.10f, 0.04f, 0.25f, 99u, &rep_tamper) != 0) {
        fprintf(stderr, "FAIL: tamper run returned error\n");
        return 12;
    }
    g_eng.exons[3][42][17] = orig;
    if (rep_tamper.germline_intact_ok != 0u || rep_tamper.surpass_achieved != 0u) {
        fprintf(stderr, "FAIL: germline tamper was not detected\n");
        return 13;
    }

    /* 10^59 Nested Hyper-Braided Helix test: 1,000 seeds x (100^7)^4 = 10^59 in 5.71 MiB */
    if (gem_ebh_hyper59_init(&g_hyper, 20270101ULL) != 0) {
        fprintf(stderr, "FAIL: gem_ebh_hyper59_init failed\n");
        return 14;
    }
    if (g_hyper.physical_bytes != 5990400ULL) {
        fprintf(stderr, "FAIL: expected 5,990,400 B for hyper59, got %llu\n", (unsigned long long)g_hyper.physical_bytes);
        return 15;
    }
    uint32_t hpaths[GEM_EBH_HYPER_HELICES][GEM_EBH_TIERS] = {
        {7u, 19u, 42u, 63u, 81u, 94u, 99u},
        {3u, 14u, 27u, 51u, 68u, 82u, 95u},
        {11u, 22u, 33u, 44u, 55u, 66u, 77u},
        {5u, 17u, 29u, 47u, 59u, 73u, 89u}
    };
    gem_ebh_hyper59_report_t hrep;
    if (gem_ebh_hyper59_run(&g_hyper, 777u, hpaths, x_in, y_out, 0.10f, 0.04f, 0.25f, 99u, &hrep) != 0) {
        fprintf(stderr, "FAIL: gem_ebh_hyper59_run failed\n");
        return 16;
    }
    if (!hrep.passed || !hrep.surpass_achieved || hrep.stages_executed != 29u || hrep.total_vdi_ops != 112u || hrep.lie_dim_o64 != 2016u) {
        fprintf(stderr, "FAIL: hyper59 report check failed (passed=%d b2=%u stages=%u vdi=%u)\n",
                hrep.passed, hrep.final_b2_state, hrep.stages_executed, hrep.total_vdi_ops);
        return 17;
    }
    gem_ebh_hyper59_report_t hrep_fault;
    if (gem_ebh_hyper59_run(&g_hyper, 777u, hpaths, x_in, y_out, 0.10f, 0.04f, 0.25f, 3u, &hrep_fault) != 0) {
        fprintf(stderr, "FAIL: hyper59 fault run failed\n");
        return 18;
    }
    if (!hrep_fault.passed || hrep_fault.surpass_achieved != 0u || hrep_fault.final_b2_state != GEM_EBH_B2_IDLE) {
        fprintf(stderr, "FAIL: hyper59 fault did not fail closed\n");
        return 19;
    }

    printf(
        "PASS gem_embedded_braided_helix: tiers=%u configs=%llu bytes=%llu homeostasis=%.7f oracle_err=%.3e vdi_ops=%u b2=%u crc=0x%08x | hyper59: stages=%u bytes=%llu homeostasis=%.7f oracle_err=%.3e vdi=%u lie_o64=%u\n",
        rep.tiers_executed,
        (unsigned long long)rep.virtual_braid_configs,
        (unsigned long long)rep.physical_bytes,
        rep.homeostasis_ratio,
        rep.dense_oracle_max_abs_err,
        rep.vdi_op_count,
        rep.final_b2_state,
        rep.chain_crc32c,
        hrep.stages_executed,
        (unsigned long long)hrep.physical_bytes,
        hrep.homeostasis_ratio,
        hrep.dense_oracle_max_abs_err,
        hrep.total_vdi_ops,
        hrep.lie_dim_o64
    );
    return 0;
}
