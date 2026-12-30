// Core-47 9-Sister Honeycomb Hardware Quorum Voter (Layer 6 RTL)
// Instantiates 9 independent core47_lcb_gate channels:
//   0=zoe, 1=gemma, 2=tosi, 3=mono(VERIFIER), 4=tetra,
//   5=eliza, 6=sage, 7=flora, 8=lumen
// Bit-exact 1-clock lockstep with native/c99/dri_lcb_8b6b.c::dri_lcb_quorum9_step.
`timescale 1ns/1ps

module core47_lcb_quorum9 (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        step_en,
    input  logic [71:0] lanes_b0,   // 9 x 8-bit packed (lane i at [8*i +: 8])
    input  logic [71:0] lanes_b1,   // 9 x 8-bit packed (lane i at [8*i +: 8])
    input  logic [3:0]  quorum_k,   // threshold 1..9 (default 5)
    input  logic [4:0]  hcc_id,
    input  logic        asic_is_hcc,

    output logic [17:0] lane_states,    // 9 x 2-bit
    output logic [35:0] lane_acks,      // 9 x 4-bit
    output logic [3:0]  active_count,
    output logic [3:0]  commit_count,
    output logic [3:0]  bcr_count,
    output logic [3:0]  escalated_count,
    output logic [3:0]  fail_closed_count,
    output logic [3:0]  wire_err_count,
    output logic        mono_veto,
    output logic [1:0]  quorum_state,
    output logic [7:0]  quorum_cap_mask,
    output logic [3:0]  quorum_star_ack
);

    localparam logic [1:0] ST_ACTIVE      = 2'd0;
    localparam logic [1:0] ST_ESCALATED   = 2'd1;
    localparam logic [1:0] ST_FAIL_CLOSED = 2'd2;

    localparam logic [3:0] ACK_IDLE       = 4'h1;
    localparam logic [3:0] ACK_BCR        = 4'h2;
    localparam logic [3:0] ACK_HOLD       = 4'h6;
    localparam logic [3:0] ACK_COMMIT     = 4'hA;
    localparam logic [3:0] ACK_FAIL       = 4'hE;

    logic [1:0] l_st  [0:8];
    logic [3:0] l_ack [0:8];
    logic [2:0] l_err [0:8];

    genvar g;
    generate
        for (g = 0; g < 9; g = g + 1) begin : gen_sister_lane
            /* verilator lint_off UNUSED */
            logic [3:0]  u_kind, u_map, u_k3;
            logic        u_bcr, u_acc;
            logic [6:0]  u_tag;
            logic [1:0]  u_pre;
            logic [7:0]  u_cap;
            logic [31:0] u_ep;
            /* verilator lint_on UNUSED */

            core47_lcb_gate u_lane (
                .clk(clk),
                .rst_n(rst_n),
                .step_en(step_en),
                .wire_b0(lanes_b0[8*g +: 8]),
                .wire_b1(lanes_b1[8*g +: 8]),
                .hcc_id(hcc_id),
                .asic_is_hcc(asic_is_hcc),
                .dec_kind(u_kind),
                .dec_err_mask(l_err[g]),
                .dec_bcr(u_bcr),
                .dec_l0a_map(u_map),
                .dec_tag7(u_tag),
                .dec_k3_opcode(u_k3),
                .dec_cmd_accepted(u_acc),
                .fsm_pre_state(u_pre),
                .fsm_state(l_st[g]),
                .cap_mask(u_cap),
                .star_ack(l_ack[g]),
                .epoch_cnt(u_ep)
            );

            assign lane_states[2*g +: 2] = l_st[g];
            assign lane_acks[4*g +: 4]   = l_ack[g];
        end
    endgenerate

    logic [3:0] k_eff;
    integer idx;

    always_comb begin
        if (quorum_k < 4'd1) begin
            k_eff = 4'd1;
        end else if (quorum_k > 4'd9) begin
            k_eff = 4'd9;
        end else begin
            k_eff = quorum_k;
        end

        active_count      = 4'd0;
        commit_count      = 4'd0;
        bcr_count         = 4'd0;
        escalated_count   = 4'd0;
        fail_closed_count = 4'd0;
        wire_err_count    = 4'd0;

        for (idx = 0; idx < 9; idx = idx + 1) begin
            if (l_err[idx] != 3'b000) begin
                wire_err_count = wire_err_count + 4'd1;
            end
            if (l_st[idx] == ST_ACTIVE) begin
                active_count = active_count + 4'd1;
            end else if (l_st[idx] == ST_ESCALATED) begin
                escalated_count = escalated_count + 4'd1;
            end else begin
                fail_closed_count = fail_closed_count + 4'd1;
            end
            if (l_ack[idx] == ACK_COMMIT) begin
                commit_count = commit_count + 4'd1;
            end else if (l_ack[idx] == ACK_BCR) begin
                bcr_count = bcr_count + 4'd1;
            end
        end

        mono_veto = (l_st[3] == ST_FAIL_CLOSED) || (l_err[3] != 3'b000);

        if (mono_veto || (wire_err_count != 4'd0) || (fail_closed_count != 4'd0)) begin
            quorum_state    = ST_FAIL_CLOSED;
            quorum_star_ack = ACK_FAIL;
        end else if ((commit_count >= k_eff) && (l_st[3] == ST_ACTIVE)) begin
            quorum_state    = ST_ACTIVE;
            quorum_star_ack = ACK_COMMIT;
        end else if ((bcr_count >= k_eff) && (l_st[3] == ST_ACTIVE)) begin
            quorum_state    = ST_ACTIVE;
            quorum_star_ack = ACK_BCR;
        end else if ((escalated_count == 4'd0) && (active_count >= k_eff)) begin
            quorum_state    = ST_ACTIVE;
            quorum_star_ack = ACK_IDLE;
        end else begin
            quorum_state    = ST_ESCALATED;
            quorum_star_ack = ACK_HOLD;
        end

        quorum_cap_mask = (quorum_state == ST_ACTIVE)    ? 8'h03 :
                          (quorum_state == ST_ESCALATED) ? 8'h01 : 8'h00;
    end

endmodule
