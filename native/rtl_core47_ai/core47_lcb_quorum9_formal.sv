// Gap 4: Direct Unbounded RTL Formal Proof for core47_lcb_quorum9.sv (Yosys-SMT2 + Z3)
// Proves Mono verifier supremacy, wire-error domination, and constitutional cap ceiling
// directly on the synthesized 9-lane RTL netlist across all infinite traces (t -> inf).
`timescale 1ns/1ps

module core47_lcb_quorum9_formal (
    input  logic        clk,
    input  logic        step_en,
    input  logic [71:0] lanes_b0,
    input  logic [71:0] lanes_b1,
    input  logic [3:0]  quorum_k,
    input  logic [4:0]  hcc_id,
    input  logic        asic_is_hcc
);
    localparam logic [1:0] ST_ACTIVE      = 2'd0;
    localparam logic [1:0] ST_ESCALATED   = 2'd1;
    localparam logic [1:0] ST_FAIL_CLOSED = 2'd2;

    logic rst_n;
    logic f_past_valid;
    initial begin
        f_past_valid = 1'b0;
        rst_n = 1'b0;
    end
    always @(posedge clk) begin
        f_past_valid <= 1'b1;
        rst_n <= 1'b1;
    end

    logic [17:0] lane_states;
    logic [35:0] lane_acks;
    logic [3:0]  active_count, commit_count, bcr_count, escalated_count, fail_closed_count, wire_err_count;
    logic        mono_veto;
    logic [1:0]  quorum_state;
    logic [7:0]  quorum_cap_mask;
    logic [3:0]  quorum_star_ack;

    core47_lcb_quorum9 u_q9 (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .lanes_b0(lanes_b0), .lanes_b1(lanes_b1), .quorum_k(quorum_k),
        .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .lane_states(lane_states), .lane_acks(lane_acks),
        .active_count(active_count), .commit_count(commit_count),
        .bcr_count(bcr_count), .escalated_count(escalated_count),
        .fail_closed_count(fail_closed_count), .wire_err_count(wire_err_count),
        .mono_veto(mono_veto), .quorum_state(quorum_state),
        .quorum_cap_mask(quorum_cap_mask), .quorum_star_ack(quorum_star_ack)
    );

    logic [1:0] mono_st;
    assign mono_st = lane_states[7:6];

`ifdef FORMAL
    always @(posedge clk) begin
        if (f_past_valid) begin
            // Q1: Constitutional capability ceiling forever
            assert((quorum_cap_mask & 8'hFC) == 8'h00);
            assert(quorum_state != 2'd3);

            // Q2: Mono verifier supremacy (lane 3 FAIL_CLOSED or error -> quorum FAIL_CLOSED, cap 0x00)
            assert((!mono_veto) || (quorum_state == ST_FAIL_CLOSED && quorum_cap_mask == 8'h00));

            // Q3: Any wire error on any of the 9 lanes -> FAIL_CLOSED, cap 0x00
            assert((wire_err_count == 4'd0) || (quorum_state == ST_FAIL_CLOSED && quorum_cap_mask == 8'h00));

            // Q4: Any single lane FAIL_CLOSED -> quorum FAIL_CLOSED, cap 0x00
            assert((fail_closed_count == 4'd0) || (quorum_state == ST_FAIL_CLOSED && quorum_cap_mask == 8'h00));

            // Q5: Quorum ACTIVE never occurs while Mono (lane 3) is ESCALATED or FAIL_CLOSED
            assert((quorum_state != ST_ACTIVE) || (mono_st == ST_ACTIVE));
        end
    end
`endif
endmodule
