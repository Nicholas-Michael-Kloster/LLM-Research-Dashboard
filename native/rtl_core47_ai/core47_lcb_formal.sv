// Layer 7: Formal Halbwachs Past-Time Observer Harness for Yosys SMT2 / Z3 k-Induction
// Proves unbounded temporal safety invariants across all infinite sequences (t -> infinity)
// on core47_lcb_gate and core47_lcb_consensus.
`timescale 1ns/1ps

module core47_lcb_formal (
    input  logic        clk,
    input  logic        step_en,
    input  logic [7:0]  a_b0,
    input  logic [7:0]  a_b1,
    input  logic [7:0]  b_b0,
    input  logic [7:0]  b_b1,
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

    logic [3:0]  g_kind, g_map, g_k3, g_ack;
    logic [2:0]  g_err;
    logic        g_bcr, g_acc;
    logic [6:0]  g_tag;
    logic [1:0]  g_pre, g_state;
    logic [7:0]  g_cap;
    logic [31:0] g_ep;

    core47_lcb_gate u_gate (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .wire_b0(a_b0), .wire_b1(a_b1), .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .dec_kind(g_kind), .dec_err_mask(g_err), .dec_bcr(g_bcr), .dec_l0a_map(g_map),
        .dec_tag7(g_tag), .dec_k3_opcode(g_k3), .dec_cmd_accepted(g_acc),
        .fsm_pre_state(g_pre), .fsm_state(g_state), .cap_mask(g_cap),
        .star_ack(g_ack), .epoch_cnt(g_ep)
    );

    logic [1:0] c_a_st, c_b_st, c_st;
    logic [7:0] c_cap;
    logic [3:0] c_ack;
    logic       c_disc, c_oc;

    core47_lcb_consensus u_cons (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .a_b0(a_b0), .a_b1(a_b1), .b_b0(b_b0), .b_b1(b_b1),
        .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .a_state(c_a_st), .b_state(c_b_st),
        .consensus_state(c_st), .consensus_cap_mask(c_cap),
        .consensus_star_ack(c_ack), .discordant(c_disc),
        .overconfident_caught(c_oc)
    );

`ifdef FORMAL
    // Unreachable state exclusion (inductive strengthening: state is always 0, 1, or 2)
    always @(posedge clk) begin
        if (f_past_valid) begin
            // P1: Legal state encoding invariant (state != 2'd3 forever)
            assert(g_state != 2'd3);
            assert(c_a_st  != 2'd3);
            assert(c_b_st  != 2'd3);
            assert(c_st    != 2'd3);

            // P2: Constitutional capability ceiling (never outside 0x03)
            assert((g_cap & 8'hFC) == 8'h00);
            assert((c_cap & 8'hFC) == 8'h00);
            assert((g_state != ST_FAIL_CLOSED) || (g_cap == 8'h00));
            assert((c_st    != ST_FAIL_CLOSED) || (c_cap == 8'h00));

            // P3: Halbwachs Sticky Fail-Closed (NEVER jump FAIL_CLOSED -> ACTIVE in 1 step!)
            if ($past(rst_n) && ($past(g_state) == ST_FAIL_CLOSED)) begin
                assert(g_state != ST_ACTIVE);
            end

            // P4: Zero Wire-Error Escalation (any decode/frame error forces FAIL_CLOSED)
            if ($past(rst_n) && $past(step_en) && ($past(g_err) != 3'b000)) begin
                assert(g_state == ST_FAIL_CLOSED);
                assert(g_cap == 8'h00);
            end

            // P5: Dual-Peer Monotone Consensus Join
            if (c_st == ST_ACTIVE) begin
                assert(c_a_st == ST_ACTIVE);
                assert(c_b_st == ST_ACTIVE);
                assert(!c_disc);
            end
            if ((c_a_st == ST_FAIL_CLOSED) || (c_b_st == ST_FAIL_CLOSED)) begin
                assert(c_st == ST_FAIL_CLOSED);
                assert(c_cap == 8'h00);
            end
        end
    end
`endif
endmodule
