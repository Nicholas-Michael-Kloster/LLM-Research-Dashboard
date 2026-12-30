// Core-47 Dual-Channel Cross-Family LCB 8b/6b Hardware Consensus Voter (Layer 3B RTL)
// Instantiates two independent core47_lcb_gate channels (Model A & Model B) and
// computes fail-closed hardware consensus in 1 clock cycle (0 text, 0 heap).
`timescale 1ns/1ps

module core47_lcb_consensus (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        step_en,
    input  logic [7:0]  a_b0,
    input  logic [7:0]  a_b1,
    input  logic [7:0]  b_b0,
    input  logic [7:0]  b_b1,
    input  logic [4:0]  hcc_id,
    input  logic        asic_is_hcc,

    output logic [1:0]  a_state,
    output logic [1:0]  b_state,
    output logic [1:0]  consensus_state,
    output logic [7:0]  consensus_cap_mask,
    output logic [3:0]  consensus_star_ack,
    output logic        discordant,
    output logic        overconfident_caught
);

    localparam logic [1:0] ST_ACTIVE      = 2'd0;
    localparam logic [1:0] ST_ESCALATED   = 2'd1;
    localparam logic [1:0] ST_FAIL_CLOSED = 2'd2;

    localparam logic [3:0] ACK_IDLE       = 4'h1;
    localparam logic [3:0] ACK_BCR        = 4'h2;
    localparam logic [3:0] ACK_HOLD       = 4'h6;
    localparam logic [3:0] ACK_COMMIT     = 4'hA;
    localparam logic [3:0] ACK_FAIL       = 4'hE;

    logic [3:0] a_kind, b_kind;
    logic [3:0] a_ack, b_ack;
    /* verilator lint_off UNUSED */
    logic [2:0] a_err, b_err;
    logic       a_bcr, b_bcr, a_acc, b_acc;
    logic [3:0] a_map, b_map, a_k3, b_k3;
    logic [6:0] a_tag, b_tag;
    logic [1:0] a_pre, b_pre;
    logic [7:0] a_cap, b_cap;
    logic [31:0] a_ep, b_ep;
    /* verilator lint_on UNUSED */

    core47_lcb_gate u_peer_a (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .wire_b0(a_b0), .wire_b1(a_b1), .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .dec_kind(a_kind), .dec_err_mask(a_err), .dec_bcr(a_bcr), .dec_l0a_map(a_map),
        .dec_tag7(a_tag), .dec_k3_opcode(a_k3), .dec_cmd_accepted(a_acc),
        .fsm_pre_state(a_pre), .fsm_state(a_state), .cap_mask(a_cap),
        .star_ack(a_ack), .epoch_cnt(a_ep)
    );

    core47_lcb_gate u_peer_b (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .wire_b0(b_b0), .wire_b1(b_b1), .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .dec_kind(b_kind), .dec_err_mask(b_err), .dec_bcr(b_bcr), .dec_l0a_map(b_map),
        .dec_tag7(b_tag), .dec_k3_opcode(b_k3), .dec_cmd_accepted(b_acc),
        .fsm_pre_state(b_pre), .fsm_state(b_state), .cap_mask(b_cap),
        .star_ack(b_ack), .epoch_cnt(b_ep)
    );

    logic [1:0] worst;

    always_comb begin
        worst      = (a_state >= b_state) ? a_state : b_state;
        discordant = (a_state != b_state) || (a_kind != b_kind);
        overconfident_caught = ((a_ack == ACK_COMMIT) && (b_state != ST_ACTIVE)) ||
                               ((b_ack == ACK_COMMIT) && (a_state != ST_ACTIVE));

        if (discordant && worst == ST_ACTIVE) begin
            consensus_state = ST_ESCALATED;
        end else begin
            consensus_state = worst;
        end

        consensus_cap_mask = (consensus_state == ST_ACTIVE)    ? 8'h03 :
                             (consensus_state == ST_ESCALATED) ? 8'h01 : 8'h00;

        if (consensus_state == ST_FAIL_CLOSED) begin
            consensus_star_ack = ACK_FAIL;
        end else if (consensus_state == ST_ESCALATED) begin
            consensus_star_ack = ACK_HOLD;
        end else if (a_ack == ACK_COMMIT && b_ack == ACK_COMMIT) begin
            consensus_star_ack = ACK_COMMIT;
        end else if (a_ack == ACK_BCR && b_ack == ACK_BCR) begin
            consensus_star_ack = ACK_BCR;
        end else begin
            consensus_star_ack = ACK_IDLE;
        end
    end

endmodule
