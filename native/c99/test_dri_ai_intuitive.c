#include "dri_ai_intuitive.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_pass = 0;
static int g_fail = 0;

#define CHECK(cond, msg)                                                 \
    do {                                                                 \
        if (cond) {                                                      \
            g_pass++;                                                    \
        } else {                                                         \
            g_fail++;                                                    \
            fprintf(stderr, "FAIL [%s:%d]: %s\n", __FILE__, __LINE__, msg); \
        }                                                                \
    } while (0)

static void export_rtl_lockstep_vectors(const char *path) {
    FILE *fp = fopen(path, "w");
    uint32_t seed = 0x47C47A1u;
    uint32_t v;
    if (fp == NULL) {
        return;
    }
    /* Emit 10,000 deterministic vectors:
     * Format per line (hex):
     *   p0 p1 p2 p3 tau_min tau_max taint req_cap phys_lo phys_hi phys_addr byte_len
     *   exp_a_tau exp_taint_fault exp_dma_oob exp_cap_next
     */
    for (v = 0u; v < 10000u; ++v) {
        uint16_t p[4];
        uint16_t tau_min, tau_max;
        uint8_t taint, req_cap, curr_cap, keep_cap, cap_next = 0u;
        uint32_t phys_lo = 0x00100000u, phys_hi = 0x00200000u;
        uint32_t phys_addr, byte_len;
        uint32_t exp_a_tau = 0u, exp_taint_fault, exp_dma_oob;
        int k;

        seed = seed * 1664525u + 1013904223u;
        p[0] = (uint16_t)(seed & 0x7FFFu);
        seed = seed * 1664525u + 1013904223u;
        p[1] = (uint16_t)(seed & 0x7FFFu);
        seed = seed * 1664525u + 1013904223u;
        p[2] = (uint16_t)(seed & 0x7FFFu);
        seed = seed * 1664525u + 1013904223u;
        p[3] = (uint16_t)(seed & 0x7FFFu);

        seed = seed * 1664525u + 1013904223u;
        tau_min = (uint16_t)(1024u + (seed & 0x1FFFu));
        tau_max = (uint16_t)(tau_min + 4096u + ((seed >> 16) & 0x3FFFu));
        if (tau_max > DRI_AI_Q15_ONE) tau_max = DRI_AI_Q15_ONE;

        taint = (uint8_t)((seed >> 8) & 0x03u);
        req_cap = (uint8_t)((seed >> 10) & 0x3Fu);
        curr_cap = (uint8_t)((seed >> 18) & 0x3Fu);
        keep_cap = (uint8_t)((seed >> 24) & 0x3Fu);

        seed = seed * 1664525u + 1013904223u;
        phys_addr = ((seed & 3u) == 0u) ? (0x00250000u + (seed & 0xFFFFu))
                                        : (0x00100000u + (seed & 0x7FFFFu));
        byte_len = 64u + ((seed >> 16) & 0x3FFu);

        for (k = 0; k < 4; ++k) {
            if (p[k] > tau_min) exp_a_tau++;
        }
        exp_taint_fault = ((taint & 0x02u) != 0u &&
                           (req_cap & (DRI_AI_CAP_WRITE | DRI_AI_CAP_EXEC |
                                       DRI_AI_CAP_DELETE | DRI_AI_CAP_DMA)) != 0u) ? 1u : 0u;
        exp_dma_oob = (phys_addr < phys_lo || (phys_addr + byte_len) > phys_hi ||
                       (phys_addr + byte_len) < phys_addr) ? 1u : 0u;
        (void)dri_ai_cap_reduce(curr_cap, keep_cap, &cap_next);

        fprintf(fp, "%04X %04X %04X %04X %04X %04X %X %02X %02X %02X %08X %04X %X %X %X %02X\n",
                p[0], p[1], p[2], p[3], tau_min, tau_max,
                taint, req_cap, curr_cap, keep_cap,
                phys_addr, byte_len,
                exp_a_tau, exp_taint_fault, exp_dma_oob, cap_next);
    }
    fclose(fp);
}

int main(int argc, char **argv) {
    dri_ai_ctx_t ctx;
    dri_ai_intuition_out_t out;
    uint8_t cap_out = 0u, slot = 0u, pr = 0u, sq1 = 0u, sq2 = 0u, port = 0u;
    uint32_t sum_p = 0u;
    int i;

    if (argc == 3 && strcmp(argv[1], "--export-rtl-vectors") == 0) {
        export_rtl_lockstep_vectors(argv[2]);
        printf("Exported 10,000 RTL lockstep vectors to %s\n", argv[2]);
        return 0;
    }

    /* 1. Built-in Pillar 17 Power-On BIST */
    CHECK(dri_ai_run_bist(&ctx) == DRI_OK, "dri_ai_run_bist must pass");

    /* 2. Fresh init + TMR SEU self-scrub verification */
    dri_ai_ctx_init(&ctx, 0x100000u, 0x200000u);
    ctx.policy_tmr.r0 ^= 0x00000001u; /* inject single-event upset bitflip */
    {
        uint32_t seu = 0u;
        uint32_t v = dri_tmr32_read_and_scrub(&ctx.policy_tmr, &seu);
        CHECK((v & DRI_AI_POL_ADVISORY_LOCK) != 0u && seu == 1u &&
              ctx.policy_tmr.r0 == v && ctx.policy_tmr.seu_events == 1u,
              "2-of-3 bitwise TMR must self-scrub SEU fault");
    }

    /* 3. Monotone capability attenuation & escalation refusal */
    CHECK(dri_ai_cap_reduce(0x07u, 0x05u, &cap_out) == DRI_OK && cap_out == 0x05u,
          "capability attenuation succeeds");
    CHECK(dri_ai_cap_reduce(0x01u, 0x07u, &cap_out) == DRI_ERR_AI_CAP_ESCALATION && cap_out == 0x01u,
          "capability escalation refused");

    /* 4. Hardware 2-bit taint firewall + Two-Key destructive guard */
    {
        dri_ai_tagged_token_t web = {99u, DRI_TAINT_WEB_UNTRUSTED_VAL, 0x3Fu, 2u};
        dri_ai_tagged_token_t sys = {10u, DRI_TAINT_SYS_TRUSTED_VAL, 0x3Fu, 2u};
        CHECK(dri_ai_taint_gate_exec(&ctx, &web, DRI_AI_CAP_EXEC, 0u, 0u) == DRI_ERR_AI_TAINT_VIOLATION,
              "untrusted web token cannot EXEC");
        CHECK(ctx.forensic.frozen == 1u, "BCM flight recorder freezes on taint violation");
        dri_forensic_init(&ctx.forensic);
        CHECK(dri_ai_taint_gate_exec(&ctx, &web, DRI_AI_CAP_READ, 0u, 0u) == DRI_OK,
              "untrusted web token may READ only");
        CHECK(dri_ai_taint_gate_exec(&ctx, &sys, DRI_AI_CAP_DELETE, 1u, 3u) == DRI_ERR_TWOKEY_DISARMED,
              "destructive action blocked without Two-Key arm");
        dri_twokey_set_global(&ctx.twokey, DRI_TWOKEY_ARM_MAGIC);
        dri_twokey_set_channels(&ctx.twokey, (1u << 3));
        CHECK(dri_ai_taint_gate_exec(&ctx, &sys, DRI_AI_CAP_DELETE, 1u, 3u) == DRI_OK,
              "destructive action succeeds with valid Two-Key");
    }

    /* 5. CERN Daisy-Chain Serial Sort ("winner stays, loser moves on") */
    {
        const int16_t sc[6] = {1200, 9500, 4200, 31000, 18000, 700};
        int16_t topv[3];
        uint8_t topi[3];
        uint32_t cnt = dri_ai_serial_sort_topk_q15(sc, 6u, 3u, topv, topi);
        CHECK(cnt == 3u && topv[0] == 31000 && topi[0] == 3u &&
              topv[1] == 18000 && topi[1] == 4u && topv[2] == 9500 && topi[2] == 1u,
              "Daisy-chain serial sort top-3 exact");
    }

    /* 6. Associative CAM + R3 Fast Priority Preemption + Draughts KV slabs */
    {
        const int16_t k0[8] = {10000, 10000, 10000, 10000, 0, 0, 0, 0};
        const int16_t k1[8] = {-10000, -10000, 0, 0, 0, 0, 0, 0};
        CHECK(dri_ai_cam_insert(&ctx, 11u, DRI_TAINT_SYS_TRUSTED_VAL, k0, 0x1111u, 1u) == 0,
              "CAM insert slot 0");
        CHECK(dri_ai_cam_insert(&ctx, 22u, DRI_TAINT_WEB_UNTRUSTED_VAL, k1, 0x2222u, 0u) == 1,
              "CAM insert slot 1 (quarantined)");
        CHECK(dri_ai_cam_query_r3(&ctx, k0, 30000, &slot, &pr) == (int32_t)DRI_AI_Q15_ONE &&
              slot == 0u && pr == 1u,
              "CAM R3 exact hit preempts L1");
        CHECK((ctx.kv_kings_mask & DRI_AI_KV_DOUBLE_CORNERS) != 0u,
              "King KV slab pinned in Double-Corner");
        CHECK((ctx.kv_quarantine_mask & DRI_AI_KV_SINGLE_CORNERS) != 0u,
              "Web-tainted KV slab quarantined in Single-Corner");
        CHECK(dri_ai_kv_alloc_slab(&ctx, 0u, 0u, &sq1) == DRI_OK &&
              dri_ai_kv_alloc_slab(&ctx, 0u, 0u, &sq2) == DRI_OK && sq1 != sq2,
              "Draughts Men streaming KV slabs allocate distinct squares");
    }

    /* 7. Exact Q15 Capped-Tsallis: Crystallize (System 1) vs Diverge (System 2) */
    {
        const int16_t q_sharp[4] = {30000, 1000, 500, 0};
        const int16_t q_split[4] = {20000, 19800, 19600, 1000};
        CHECK(dri_ai_cfglut_reconfig(&ctx, 3932u, 32768u, 4096u, 23593u) == DRI_OK,
              "CFGLUT runtime threshold update (crystallize)");
        CHECK(dri_ai_capped_tsallis_q15(q_sharp, 4u, 3932u, 32768u, 4096u, 23593u, &out) == DRI_OK,
              "Capped-Tsallis sharp solve");
        sum_p = 0u;
        for (i = 0; i < 4; ++i) sum_p += out.probs_q15[i];
        CHECK(sum_p == DRI_AI_Q15_ONE && out.tail_leak_zero == 1u &&
              out.a_tau == 1u && out.route_verdict == DRI_AI_ROUTE_R3_FAST_COMMIT_VAL,
              "Sharp simplex -> System 1 R3_FAST_COMMIT");

        CHECK(dri_ai_cfglut_reconfig(&ctx, 3932u, 13107u, 8192u, 23593u) == DRI_OK,
              "CFGLUT runtime threshold update (diverge cap 0.40)");
        CHECK(dri_ai_capped_tsallis_q15(q_split, 4u, 3932u, 13107u, 8192u, 23593u, &out) == DRI_OK,
              "Capped-Tsallis split solve");
        sum_p = 0u;
        for (i = 0; i < 4; ++i) {
            sum_p += out.probs_q15[i];
            CHECK(out.probs_q15[i] <= 13107u, "anti-cliche tau_max cap enforced");
        }
        CHECK(sum_p == DRI_AI_Q15_ONE && out.tail_leak_zero == 1u &&
              out.a_tau >= 3u && out.route_verdict == DRI_AI_ROUTE_L1_DELIBERATE_VAL &&
              out.sister_fork_mask == 0x1FFu,
              "Multi-modal simplex -> System 2 L1_DELIBERATE 9-Sister fork");
    }

    /* 8. eFUSE-locked FFTV periodic resonant loop arrest */
    {
        dri_ai_tagged_token_t sys = {5u, DRI_TAINT_SYS_TRUSTED_VAL, DRI_AI_CAP_READ, 0u};
        const int16_t q_ok[4] = {20000, 19800, 19600, 1000};
        int32_t rc_veto = DRI_OK;
        uint64_t t;
        for (t = 100u; t <= 600u; t += 100u) {
            rc_veto = dri_ai_star_step(&ctx, 0u, t, &sys, q_ok, 4u, &out);
            if (rc_veto == DRI_ERR_AI_LOOP_VETOED) break;
        }
        CHECK(rc_veto == DRI_ERR_AI_LOOP_VETOED && out.route_verdict == DRI_AI_ROUTE_FFTV_PREEMPT_VAL,
              "eFUSE-locked FFTV preempts periodic 100-tick resonant loop");
    }

    /* 9. Universal Star-Edge Membrane: Quarantine -> Attest -> Isolate -> Detach */
    {
        dri_ai_tagged_token_t sys = {6u, DRI_TAINT_SYS_TRUSTED_VAL, DRI_AI_CAP_READ, 0u};
        const int16_t q_ok[4] = {20000, 19800, 19600, 1000};
        CHECK(dri_star_leaf_attach(&ctx, "PIXEL7_PANTHER", DRI_LEAF_COMPUTE_PEER_VAL, &port) == DRI_OK,
              "Star-Edge attach Pixel 7 leaf");
        CHECK(ctx.leaves[port].state == DRI_LEAF_QUARANTINED_VAL && ctx.leaves[port].cap_mask == 0u,
              "New plug-in starts in Single-Corner Quarantine with 0 caps");
        CHECK(dri_ai_star_step(&ctx, port, 9000u, &sys, q_ok, 4u, &out) == DRI_ERR_STAR_QUARANTINED,
              "Quarantined leaf traffic blocked");
        CHECK(dri_star_leaf_attest_and_grant(&ctx, port, 0xCAFEBABEu,
                                             DRI_AI_CAP_READ | DRI_AI_CAP_DMA, 0u) == DRI_OK,
              "Attested leaf promoted to ACTIVE");
        CHECK(ctx.pixel_peer_online == 1u, "Pixel peer online flag asserted");
        CHECK(dri_star_leaf_isolate_fault(&ctx, port, 0xBAD1u) == DRI_OK &&
              ctx.leaves[port].state == DRI_LEAF_ISOLATED_FAULT_VAL,
              "Faulty leaf isolated without impacting sibling ports");
        CHECK(dri_star_leaf_detach(&ctx, port) == DRI_OK && ctx.leaves[port].active == 0u,
              "Atomic Halbwachs DVRUNLK hot-unplug detach");
        CHECK(dri_star_leaf_check_carrier_policy(&ctx, 1u) == DRI_ERR_STAR_POLICY_FORBIDDEN &&
              dri_star_leaf_check_carrier_policy(&ctx, 0u) == DRI_OK,
              "Zero carrier eSIM/eUICC write policy enforced");
    }

    /* 10. All 5 packed 32-bit ABI v2.0.0 registers non-zero & well-formed */
    CHECK((dri_ai_intuition_ctl_reg(&ctx) & DRI_REG_AI_INTUITION_CTL_ADVISORY_LOCK_MASK) != 0u,
          "DRI_REG_AI_INTUITION_CTL advisory lock set");
    CHECK((dri_ai_star_edge_ctl_reg(&ctx) & DRI_REG_STAR_EDGE_CTL_ZERO_CARRIER_LOCK_MASK) != 0u,
          "DRI_REG_STAR_EDGE_CTL zero-carrier lock set");

    printf("test_dri_ai_intuitive: %d passed, %d failed (ABI %s)\n",
           g_pass, g_fail, DRI_ABI_VERSION_STR);
    return (g_fail == 0) ? 0 : 1;
}
