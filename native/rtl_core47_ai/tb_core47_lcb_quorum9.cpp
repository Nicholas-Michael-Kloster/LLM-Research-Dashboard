#include "Vcore47_lcb_quorum9.h"
#include "verilated.h"
#include "../c99/dri_lcb_8b6b.h"

#include <cstdio>
#include <cstdint>

static void pack9(const uint8_t arr[9], VlWide<3> &dst) {
    uint32_t w0 = (uint32_t)arr[0] | ((uint32_t)arr[1] << 8) | ((uint32_t)arr[2] << 16) | ((uint32_t)arr[3] << 24);
    uint32_t w1 = (uint32_t)arr[4] | ((uint32_t)arr[5] << 8) | ((uint32_t)arr[6] << 16) | ((uint32_t)arr[7] << 24);
    uint32_t w2 = (uint32_t)arr[8];
    dst[0] = w0;
    dst[1] = w1;
    dst[2] = w2;
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vcore47_lcb_quorum9 *dut = new Vcore47_lcb_quorum9;

    dri_lcb_fsm_t c_lanes[9];
    for (int i = 0; i < 9; ++i) {
        dri_lcb_fsm_init(&c_lanes[i], 5u, 0u);
    }

    dut->rst_n = 0;
    dut->step_en = 0;
    dut->hcc_id = 5;
    dut->asic_is_hcc = 0;
    dut->quorum_k = 5;
    dut->clk = 0;
    dut->eval();
    dut->clk = 1;
    dut->eval();
    dut->rst_n = 1;
    dut->clk = 0;
    dut->eval();

    /* 7 multi-sister scenarios:
     * 0: All 9 BCR reset -> ACTIVE (ACK 2)
     * 1: 9/9 sharp L0A commit -> ACTIVE (ACK A)
     * 2: 5/9 commit + 4/9 hold (Mono active) -> ACTIVE (ACK A, k=5 quorum satisfied)
     * 3: 4/9 commit + 5/9 hold -> ESCALATED (ACK 6, below k=5)
     * 4: 8/9 commit + Mono(lane 3) K3_CALIBRATION_FAIL (6A 65) -> FAIL_CLOSED (mono_veto=1, ACK E)
     * 5: Recovery BCR #1 on all 9 -> Mono moves FAIL_CLOSED->ESCALATED, quorum=ESCALATED (ACK 6)
     * 6: Recovery BCR #2 on all 9 -> All 9 ACTIVE, quorum=ACTIVE (ACK 2)
     * 7: Single-bit flip on lane 7 (Flora: 1F A5, popcount=5) -> FAIL_CLOSED (wire_err_count=1, ACK E)
     */
    const uint8_t scen_b0[8][9] = {
        {0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63},
        {0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1E},
        {0x1E,0x1E,0x1E,0x1E,0x1E,0x6A,0x6A,0x6A,0x6A},
        {0x1E,0x1E,0x1E,0x6A,0x1E,0x6A,0x6A,0x6A,0x6A},
        {0x1E,0x1E,0x1E,0x6A,0x1E,0x1E,0x1E,0x1E,0x1E},
        {0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63},
        {0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63,0x63},
        {0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1E,0x1F,0x1E},
    };
    const uint8_t scen_b1[8][9] = {
        {0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71},
        {0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5},
        {0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5},
        {0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5},
        {0xA5,0xA5,0xA5,0x65,0xA5,0xA5,0xA5,0xA5,0xA5},
        {0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71},
        {0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71,0x71},
        {0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5,0xA5},
    };

    uint32_t mismatches = 0;
    for (int s = 0; s < 8; ++s) {
        dri_lcb_quorum9_out_t co;
        dri_lcb_quorum9_step(c_lanes, scen_b0[s], scen_b1[s], 5u, &co);

        pack9(scen_b0[s], dut->lanes_b0);
        pack9(scen_b1[s], dut->lanes_b1);
        dut->quorum_k = 5;
        dut->step_en = 1;
        dut->clk = 1;
        dut->eval();
        dut->clk = 0;
        dut->eval();

        bool ok = (dut->quorum_state == co.quorum_state) &&
                  (dut->quorum_cap_mask == co.quorum_cap_mask) &&
                  (dut->quorum_star_ack == co.quorum_star_ack) &&
                  (dut->mono_veto == co.mono_veto) &&
                  (dut->active_count == co.active_count) &&
                  (dut->commit_count == co.commit_count) &&
                  (dut->fail_closed_count == co.fail_closed_count) &&
                  (dut->wire_err_count == co.wire_err_count);
        if (!ok) {
            mismatches++;
            std::printf("MISMATCH step=%d C=(st=%u cap=0x%02X ack=%X mono=%u) SV=(st=%u cap=0x%02X ack=%X mono=%u)\n",
                        s, co.quorum_state, co.quorum_cap_mask, co.quorum_star_ack, co.mono_veto,
                        (unsigned)dut->quorum_state, (unsigned)dut->quorum_cap_mask,
                        (unsigned)dut->quorum_star_ack, (unsigned)dut->mono_veto);
        } else {
            std::printf("Q9_STEP[%d]: state=%u cap=0x%02X ack=%X active=%u commit=%u fc=%u werr=%u mono_veto=%u\n",
                        s, co.quorum_state, co.quorum_cap_mask, co.quorum_star_ack,
                        co.active_count, co.commit_count, co.fail_closed_count,
                        co.wire_err_count, co.mono_veto);
        }
    }

    std::printf("QUORUM9_LOCKSTEP: steps=8 mismatches=%u\n", mismatches);
    delete dut;
    return mismatches == 0 ? 0 : 1;
}
