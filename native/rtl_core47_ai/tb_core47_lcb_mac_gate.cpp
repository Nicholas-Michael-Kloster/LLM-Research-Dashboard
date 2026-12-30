#include "Vcore47_lcb_mac_gate.h"
#include "verilated.h"
#include "../c99/dri_lcb_8b6b.h"

#include <cstdio>
#include <cstdint>

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vcore47_lcb_mac_gate *dut = new Vcore47_lcb_mac_gate;
    dut->hcc_id = 5;
    dut->asic_is_hcc = 0;

    /* Exhaustive check of ALL weight-4-preserving 2-bit flips across all 68 valid symbols! */
    uint8_t syms[68];
    int n_syms = 0;
    for (int v = 0; v < 256; ++v) {
        if (dri_lcb_lookup_symbol((uint8_t)v) != DRI_LCB_SYM_INVALID) {
            syms[n_syms++] = (uint8_t)v;
        }
    }

    uint32_t total_2bit_weight4 = 0;
    uint32_t silent_aliases = 0;
    uint32_t caught_c99 = 0;
    uint32_t caught_sv = 0;
    uint32_t lockstep_mismatches = 0;

    for (int s = 0; s < n_syms; ++s) {
        uint8_t orig_b0 = syms[s];
        uint8_t orig_b1 = 0xA5u;
        uint8_t seq = (uint8_t)(s & 0x0Fu);
        uint8_t mb0 = 0, mb1 = 0;
        dri_lcb_mac_encode_pair(orig_b0, orig_b1, seq, &mb0, &mb1);

        /* Verify clean frame passes both C99 and SV */
        dri_lcb_fsm_t fc;
        dri_lcb_fsm_init(&fc, 5u, 0u);
        dri_lcb_mac_out_t co;
        dri_lcb_mac_verify_step(&fc, orig_b0, orig_b1, mb0, mb1, seq, &co);

        dut->rst_n = 0; dut->step_en = 0; dut->clk = 0; dut->eval(); dut->clk = 1; dut->eval();
        dut->rst_n = 1; dut->clk = 0; dut->eval();
        dut->wire_b0 = orig_b0; dut->wire_b1 = orig_b1;
        dut->mac_b0 = mb0; dut->mac_b1 = mb1; dut->expected_seq4 = seq;
        dut->step_en = 1; dut->clk = 1; dut->eval(); dut->clk = 0; dut->eval();
        if (!co.mac_ok || !dut->mac_ok || dut->fsm_state != co.step.next_state) {
            lockstep_mismatches++;
        }

        /* Now inject EVERY weight-4-preserving 2-bit flip (1 zero->one + 1 one->zero = 16 per symbol -> 1,088 total!) */
        for (int b_one = 0; b_one < 8; ++b_one) {
            if (((orig_b0 >> b_one) & 1u) == 0u) continue;
            for (int b_zero = 0; b_zero < 8; ++b_zero) {
                if (((orig_b0 >> b_zero) & 1u) != 0u) continue;
                uint8_t flipped = (uint8_t)(orig_b0 ^ (1u << b_one) ^ (1u << b_zero));
                total_2bit_weight4++;
                bool is_alias = (dri_lcb_lookup_symbol(flipped) != DRI_LCB_SYM_INVALID);
                if (is_alias) silent_aliases++;

                dri_lcb_fsm_init(&fc, 5u, 0u);
                dri_lcb_mac_verify_step(&fc, flipped, orig_b1, mb0, mb1, seq, &co);

                dut->rst_n = 0; dut->step_en = 0; dut->clk = 0; dut->eval(); dut->clk = 1; dut->eval();
                dut->rst_n = 1; dut->clk = 0; dut->eval();
                dut->wire_b0 = flipped; dut->wire_b1 = orig_b1;
                dut->mac_b0 = mb0; dut->mac_b1 = mb1; dut->expected_seq4 = seq;
                dut->step_en = 1; dut->clk = 1; dut->eval(); dut->clk = 0; dut->eval();

                if (!co.mac_ok && co.step.next_state == DRI_LCB_STATE_FAIL_CLOSED && co.step.cap_mask == 0x00u) {
                    caught_c99++;
                }
                if (!dut->mac_ok && dut->fsm_state == 2 && dut->cap_mask == 0x00u) {
                    caught_sv++;
                }
                if (dut->mac_ok != co.mac_ok || dut->alias_caught != co.alias_caught ||
                    dut->fsm_state != co.step.next_state || dut->cap_mask != co.step.cap_mask ||
                    dut->expected_crc8 != co.expected_crc8) {
                    lockstep_mismatches++;
                }
            }
        }
    }

    std::printf("MAC_2BIT_PROOF: total_weight4_2bit=%u silent_aliases=%u caught_c99=%u caught_sv=%u mismatches=%u\n",
                total_2bit_weight4, silent_aliases, caught_c99, caught_sv, lockstep_mismatches);
    delete dut;
    return (total_2bit_weight4 == 1088u && caught_c99 == 1088u && caught_sv == 1088u && lockstep_mismatches == 0u) ? 0 : 1;
}
