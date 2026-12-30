#include <cstdio>
#include <cstdint>
#include "Vcore47_lcb_consensus.h"
#include "verilated.h"
#include "../c99/dri_lcb_8b6b.h"

static void tick(Vcore47_lcb_consensus *dut) {
    dut->clk = 0; dut->eval();
    dut->clk = 1; dut->eval();
    dut->clk = 0; dut->eval();
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vcore47_lcb_consensus dut;

    dut.rst_n = 0; dut.step_en = 0;
    dut.hcc_id = 5; dut.asic_is_hcc = 0;
    dut.a_b0 = 0x47; dut.a_b1 = 0x55;
    dut.b_b0 = 0x47; dut.b_b1 = 0x55;
    tick(&dut);
    dut.rst_n = 1; dut.step_en = 1;

    /* 2-channel cross-family trajectory:
     *   [0] Both BCR reset                -> ACTIVE (ack=2, disc=0)
     *   [1] Both L0A sharp commit         -> ACTIVE (ack=A, disc=0)
     *   [2] A: L0A COMMIT (overconfident) vs B: K3 HOLD -> ESCALATED (cap=1, ack=6, oc=1!)
     *   [3] A: L0A COMMIT (overconfident) vs B: K3 VETO -> FAIL_CLOSED (cap=0, ack=E, oc=1!)
     *   [4] Both L0A while B FAIL_CLOSED  -> FAIL_CLOSED sticky (cap=0, ack=E, oc=1!)
     *   [5] A: 1-bit flip (1F A5) vs B: BCR -> FAIL_CLOSED (wire error kills A!)
     *   [6] Both BCR step-1 recovery      -> ESCALATED (cap=1, ack=6)
     *   [7] Both L0A step-2 clean commit  -> ACTIVE (cap=3, ack=A)
     */
    const uint8_t pairs[][4] = {
        {0x63, 0x71, 0x63, 0x71},
        {0x1E, 0xA5, 0x1E, 0xA5},
        {0x1E, 0xA6, 0x6A, 0xA5},
        {0x1E, 0x27, 0x6A, 0x65},
        {0x1E, 0xE8, 0x1E, 0xE8},
        {0x1F, 0xA5, 0x63, 0x71},
        {0x63, 0x71, 0x63, 0x71},
        {0x1E, 0xA5, 0x1E, 0xA5},
    };
    const size_t n = sizeof(pairs) / sizeof(pairs[0]);
    dri_lcb_fsm_t fa, fb;
    dri_lcb_fsm_init(&fa, 5, 0);
    dri_lcb_fsm_init(&fb, 5, 0);

    uint32_t mismatches = 0;
    uint32_t oc_catches = 0;
    for (size_t i = 0; i < n; ++i) {
        dri_lcb_consensus_out_t cout;
        dri_lcb_consensus_step(&fa, pairs[i][0], pairs[i][1], &fb, pairs[i][2], pairs[i][3], &cout);
        dut.a_b0 = pairs[i][0]; dut.a_b1 = pairs[i][1];
        dut.b_b0 = pairs[i][2]; dut.b_b1 = pairs[i][3];
        tick(&dut);

        oc_catches += cout.overconfident_caught;
        if (dut.a_state != cout.peer_a.next_state ||
            dut.b_state != cout.peer_b.next_state ||
            dut.consensus_state != cout.consensus_state ||
            dut.consensus_cap_mask != cout.consensus_cap_mask ||
            dut.consensus_star_ack != cout.consensus_star_ack ||
            dut.discordant != cout.discordant ||
            dut.overconfident_caught != cout.overconfident_caught) {
            std::printf("CONSENSUS MISMATCH step=%zu: C(st=%u cap=%u ack=%X disc=%u oc=%u) SV(st=%u cap=%u ack=%X disc=%u oc=%u)\n",
                i, cout.consensus_state, cout.consensus_cap_mask, cout.consensus_star_ack, cout.discordant, cout.overconfident_caught,
                dut.consensus_state, dut.consensus_cap_mask, dut.consensus_star_ack, dut.discordant, dut.overconfident_caught);
            mismatches++;
        }
    }
    std::printf("CONSENSUS_LOCKSTEP: steps=%zu mismatches=%u overconfident_caught=%u\n", n, mismatches, oc_catches);
    return (mismatches == 0 && oc_catches == 3) ? 0 : 1;
}
