#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include "Vcore47_lcb_gate.h"
#include "verilated.h"
#include "../c99/dri_lcb_8b6b.h"

static void tick(Vcore47_lcb_gate *dut) {
    dut->clk = 0; dut->eval();
    dut->clk = 1; dut->eval();
    dut->clk = 0; dut->eval();
}

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Vcore47_lcb_gate dut;

    dut.rst_n = 0;
    dut.step_en = 0;
    dut.hcc_id = 5;
    dut.asic_is_hcc = 0;
    dut.wire_b0 = 0x47;
    dut.wire_b1 = 0x55;
    tick(&dut);
    dut.rst_n = 1;

    /* 1. Exhaustive 65,536-pair combinational lockstep (256 x 256) */
    uint32_t mismatches = 0;
    uint32_t valid_cnt = 0;
    uint32_t err_cnt = 0;
    for (uint32_t i = 0; i < 65536u; ++i) {
        uint8_t b0 = (uint8_t)((i >> 8) & 0xFFu);
        uint8_t b1 = (uint8_t)(i & 0xFFu);
        dri_lcb_frame_t cfr;
        dri_lcb_decode_frame(b0, b1, 5, 0, &cfr);

        dut.wire_b0 = b0;
        dut.wire_b1 = b1;
        dut.eval();

        if (cfr.err_mask == 0u) valid_cnt++; else err_cnt++;

        if (dut.dec_kind != cfr.kind ||
            dut.dec_err_mask != cfr.err_mask ||
            dut.dec_bcr != cfr.bcr ||
            dut.dec_l0a_map != cfr.l0a_map ||
            dut.dec_tag7 != cfr.tag7 ||
            dut.dec_k3_opcode != cfr.k3_opcode ||
            dut.dec_cmd_accepted != cfr.cmd_accepted) {
            if (mismatches < 5) {
                std::printf("MISMATCH b0=%02X b1=%02X: C(kind=%u err=%u bcr=%u l0a=%u tag=%u k3=%u acc=%u) SV(kind=%u err=%u bcr=%u l0a=%u tag=%u k3=%u acc=%u)\n",
                    b0, b1, cfr.kind, cfr.err_mask, cfr.bcr, cfr.l0a_map, cfr.tag7, cfr.k3_opcode, cfr.cmd_accepted,
                    dut.dec_kind, dut.dec_err_mask, dut.dec_bcr, dut.dec_l0a_map, dut.dec_tag7, dut.dec_k3_opcode, dut.dec_cmd_accepted);
            }
            mismatches++;
        }
    }

    /* 2. Stateful Halbwachs pre(state) FSM trajectory lockstep (including sticky FAIL_CLOSED & 2-step BCR recovery) */
    const uint8_t seq[][2] = {
        {0x63, 0x71}, /* BCR -> ACTIVE (epoch 1) */
        {0x1E, 0xA5}, /* L0A map=15 -> ACTIVE COMMIT (ack=0xA) */
        {0x6A, 0xA5}, /* K3 opcode=5 MULTI_MODAL_HOLD -> ESCALATED (cap=0x01, ack=0x6) */
        {0x1E, 0xA6}, /* L0A map=15 -> ACTIVE COMMIT */
        {0x6A, 0x65}, /* K3 opcode=4 CALIBRATION_FAILURE -> FAIL_CLOSED (cap=0x00, ack=0xE) */
        {0x1E, 0x27}, /* L0A while FAIL_CLOSED -> MUST STAY FAIL_CLOSED (sticky!) */
        {0x1F, 0x27}, /* 1-bit wire flip -> MUST STAY FAIL_CLOSED */
        {0x63, 0x71}, /* BCR recovery step 1 -> ESCALATED (cap=0x01, epoch 2, NEVER straight to ACTIVE!) */
        {0x1E, 0xE8}, /* L0A clean step 2 -> ACTIVE (cap=0x03, ack=0xA) */
        {0x47, 0x55}, /* K0/K1 IDLE -> ACTIVE (ack=0x1) */
    };
    const size_t n_seq = sizeof(seq) / sizeof(seq[0]);

    dri_lcb_fsm_t cfsm;
    dri_lcb_fsm_init(&cfsm, 5, 0);
    dut.rst_n = 0; dut.step_en = 0; tick(&dut);
    dut.rst_n = 1; dut.step_en = 1;

    uint32_t fsm_mismatches = 0;
    for (size_t k = 0; k < n_seq; ++k) {
        dri_lcb_step_out_t cout;
        dri_lcb_fsm_step(&cfsm, seq[k][0], seq[k][1], &cout);
        dut.wire_b0 = seq[k][0];
        dut.wire_b1 = seq[k][1];
        tick(&dut);

        if (dut.fsm_pre_state != cout.pre_state ||
            dut.fsm_state != cout.next_state ||
            dut.cap_mask != cout.cap_mask ||
            dut.star_ack != cout.star_ack ||
            dut.epoch_cnt != cout.epoch) {
            std::printf("FSM MISMATCH step=%zu: C(pre=%u st=%u cap=%u ack=%X ep=%u) SV(pre=%u st=%u cap=%u ack=%X ep=%u)\n",
                k, cout.pre_state, cout.next_state, cout.cap_mask, cout.star_ack, cout.epoch,
                dut.fsm_pre_state, dut.fsm_state, dut.cap_mask, dut.star_ack, dut.epoch_cnt);
            fsm_mismatches++;
        }
    }

    uint32_t c_v = 0, c_e = 0;
    uint32_t digest = dri_lcb_exhaustive_65536_digest(5, 0, &c_v, &c_e);
    std::printf("LOCKSTEP_65536: valid=%u err=%u mismatches=%u fsm_steps=%zu fsm_mismatches=%u digest=0x%08X\n",
                valid_cnt, err_cnt, mismatches, n_seq, fsm_mismatches, digest);
    return (mismatches == 0 && fsm_mismatches == 0 && c_v == valid_cnt && c_e == err_cnt) ? 0 : 1;
}
