// Core-47 Synthesizable LCB 8b/6b Wire Decoder & Halbwachs Policy Gate (Layer 2 RTL)
// Bit-exact lockstep with native/c99/dri_lcb_8b6b.c across all 65,536 wire pairs.
// Zero text parsing; constant-weight popcount==4 hardware gate; advisory_only=1.
`timescale 1ns/1ps

module core47_lcb_gate (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        step_en,
    input  logic [7:0]  wire_b0,
    input  logic [7:0]  wire_b1,
    input  logic [4:0]  hcc_id,
    input  logic        asic_is_hcc,

    output logic [3:0]  dec_kind,
    output logic [2:0]  dec_err_mask,
    output logic        dec_bcr,
    output logic [3:0]  dec_l0a_map,
    output logic [6:0]  dec_tag7,
    output logic [3:0]  dec_k3_opcode,
    output logic        dec_cmd_accepted,

    output logic [1:0]  fsm_pre_state,
    output logic [1:0]  fsm_state,
    output logic [7:0]  cap_mask,
    output logic [3:0]  star_ack,
    output logic [31:0] epoch_cnt
);

    localparam logic [3:0] KIND_DECODE_ERR = 4'd0;
    localparam logic [3:0] KIND_IDLE       = 4'd1;
    localparam logic [3:0] KIND_CONTROL    = 4'd2;
    localparam logic [3:0] KIND_FRAME_ERR  = 4'd3;
    localparam logic [3:0] KIND_CMD_START  = 4'd4;
    localparam logic [3:0] KIND_CMD_IGN    = 4'd5;
    localparam logic [3:0] KIND_FAST_CMD   = 4'd6;
    localparam logic [3:0] KIND_TIMING     = 4'd7;
    localparam logic [3:0] KIND_REG_CMD    = 4'd8;

    localparam logic [1:0] ST_ACTIVE       = 2'd0;
    localparam logic [1:0] ST_ESCALATED    = 2'd1;
    localparam logic [1:0] ST_FAIL_CLOSED  = 2'd2;

    localparam logic [3:0] ACK_IDLE        = 4'h1;
    localparam logic [3:0] ACK_BCR         = 4'h2;
    localparam logic [3:0] ACK_HOLD        = 4'h6;
    localparam logic [3:0] ACK_COMMIT      = 4'hA;
    localparam logic [3:0] ACK_FAIL_CLOSED = 4'hE;

    function automatic logic [7:0] sym_lut(input logic [7:0] b);
        case (b)
            8'h59: sym_lut = 8'h00; 8'h71: sym_lut = 8'h01; 8'h72: sym_lut = 8'h02; 8'hC3: sym_lut = 8'h03;
            8'h65: sym_lut = 8'h04; 8'hC5: sym_lut = 8'h05; 8'hC6: sym_lut = 8'h06; 8'h87: sym_lut = 8'h07;
            8'h69: sym_lut = 8'h08; 8'hC9: sym_lut = 8'h09; 8'hCA: sym_lut = 8'h0A; 8'h8B: sym_lut = 8'h0B;
            8'hCC: sym_lut = 8'h0C; 8'h8D: sym_lut = 8'h0D; 8'h8E: sym_lut = 8'h0E; 8'h4B: sym_lut = 8'h0F;
            8'h53: sym_lut = 8'h10; 8'hD1: sym_lut = 8'h11; 8'hD2: sym_lut = 8'h12; 8'h93: sym_lut = 8'h13;
            8'hD4: sym_lut = 8'h14; 8'h95: sym_lut = 8'h15; 8'h96: sym_lut = 8'h16; 8'h17: sym_lut = 8'h17;
            8'hD8: sym_lut = 8'h18; 8'h99: sym_lut = 8'h19; 8'h9A: sym_lut = 8'h1A; 8'h1B: sym_lut = 8'h1B;
            8'h9C: sym_lut = 8'h1C; 8'h1D: sym_lut = 8'h1D; 8'h1E: sym_lut = 8'h1E; 8'h5C: sym_lut = 8'h1F;
            8'h63: sym_lut = 8'h20; 8'hE1: sym_lut = 8'h21; 8'hE2: sym_lut = 8'h22; 8'hA3: sym_lut = 8'h23;
            8'hE4: sym_lut = 8'h24; 8'hA5: sym_lut = 8'h25; 8'hA6: sym_lut = 8'h26; 8'h27: sym_lut = 8'h27;
            8'hE8: sym_lut = 8'h28; 8'hA9: sym_lut = 8'h29; 8'hAA: sym_lut = 8'h2A; 8'h2B: sym_lut = 8'h2B;
            8'hAC: sym_lut = 8'h2C; 8'h2D: sym_lut = 8'h2D; 8'h2E: sym_lut = 8'h2E; 8'h6C: sym_lut = 8'h2F;
            8'h74: sym_lut = 8'h30; 8'hB1: sym_lut = 8'h31; 8'hB2: sym_lut = 8'h32; 8'h33: sym_lut = 8'h33;
            8'hB4: sym_lut = 8'h34; 8'h35: sym_lut = 8'h35; 8'h36: sym_lut = 8'h36; 8'h56: sym_lut = 8'h37;
            8'hB8: sym_lut = 8'h38; 8'h39: sym_lut = 8'h39; 8'h3A: sym_lut = 8'h3A; 8'h5A: sym_lut = 8'h3B;
            8'h3C: sym_lut = 8'h3C; 8'h4D: sym_lut = 8'h3D; 8'h4E: sym_lut = 8'h3E; 8'h66: sym_lut = 8'h3F;
            8'h47: sym_lut = 8'h80; 8'h55: sym_lut = 8'h81; 8'h78: sym_lut = 8'h82; 8'h6A: sym_lut = 8'h83;
            default: sym_lut = 8'hFF;
        endcase
    endfunction

    logic [7:0] s0, s1;
    logic [1:0] ctrl;
    logic [1:0] nxt_state;
    logic [3:0] nxt_ack;

    always_comb begin
        s0 = sym_lut(wire_b0);
        s1 = sym_lut(wire_b1);
        ctrl = s0[1:0];

        dec_kind         = KIND_DECODE_ERR;
        dec_err_mask     = 3'b000;
        dec_bcr          = 1'b0;
        dec_l0a_map      = 4'd0;
        dec_tag7         = 7'd0;
        dec_k3_opcode    = 4'd0;
        dec_cmd_accepted = 1'b0;

        if (s0 == 8'hFF || s1 == 8'hFF) begin
            dec_kind = KIND_DECODE_ERR;
            dec_err_mask = {1'b0, (s1 == 8'hFF), (s0 == 8'hFF)};
        end else if (s0[7]) begin
            if (ctrl <= 2'd1) begin
                if ((wire_b0 == 8'h47 && wire_b1 == 8'h55) || (wire_b0 == 8'h55 && wire_b1 == 8'h47)) begin
                    dec_kind = KIND_IDLE;
                end else begin
                    dec_kind = KIND_CONTROL;
                end
            end else if (s1[7]) begin
                dec_kind = KIND_FRAME_ERR;
                dec_err_mask = 3'b100;
            end else if (ctrl == 2'd2) begin
                if (asic_is_hcc) begin
                    dec_cmd_accepted = (s1[4:0] == hcc_id) || (s1[4:0] == 5'd31);
                end else begin
                    dec_cmd_accepted = ~s1[5];
                end
                dec_kind = dec_cmd_accepted ? KIND_CMD_START : KIND_CMD_IGN;
            end else begin
                dec_kind = KIND_FAST_CMD;
                dec_k3_opcode = s1[3:0];
            end
        end else if (s1[7]) begin
            dec_kind = KIND_FRAME_ERR;
            dec_err_mask = 3'b100;
        end else begin
            dec_bcr     = s0[5];
            dec_l0a_map = s0[4:1];
            dec_tag7    = {s0[0], s1[5:0]};
            dec_kind    = (s0[5:1] == 5'd0) ? KIND_REG_CMD : KIND_TIMING;
        end
    end

    always_comb begin
        nxt_state = fsm_state;
        nxt_ack   = (fsm_state == ST_ACTIVE) ? ACK_IDLE :
                    ((fsm_state == ST_ESCALATED) ? ACK_HOLD : ACK_FAIL_CLOSED);

        if (dec_err_mask != 3'b000 || dec_kind == KIND_DECODE_ERR || dec_kind == KIND_FRAME_ERR) begin
            nxt_state = ST_FAIL_CLOSED;
            nxt_ack   = ACK_FAIL_CLOSED;
        end else if (fsm_state == ST_FAIL_CLOSED) begin
            if (dec_kind == KIND_TIMING && dec_bcr) begin
                nxt_state = ST_ESCALATED;
                nxt_ack   = ACK_BCR;
            end else begin
                nxt_state = ST_FAIL_CLOSED;
                nxt_ack   = ACK_FAIL_CLOSED;
            end
        end else if (dec_kind == KIND_TIMING) begin
            if (dec_bcr) begin
                nxt_state = ST_ACTIVE;
                nxt_ack   = ACK_BCR;
            end else if (dec_l0a_map >= 4'd7) begin
                nxt_state = ST_ACTIVE;
                nxt_ack   = ACK_COMMIT;
            end else begin
                nxt_state = ST_ESCALATED;
                nxt_ack   = ACK_HOLD;
            end
        end else if (dec_kind == KIND_FAST_CMD) begin
            if (dec_k3_opcode == 4'd4 || dec_k3_opcode == 4'd6 || dec_k3_opcode == 4'd3) begin
                nxt_state = ST_FAIL_CLOSED;
                nxt_ack   = ACK_FAIL_CLOSED;
            end else if (dec_k3_opcode == 4'd2 || dec_k3_opcode == 4'd5) begin
                nxt_state = ST_ESCALATED;
                nxt_ack   = ACK_HOLD;
            end
        end
    end

    assign cap_mask = (fsm_state == ST_ACTIVE)    ? 8'h03 :
                      (fsm_state == ST_ESCALATED) ? 8'h01 : 8'h00;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            fsm_pre_state <= ST_ACTIVE;
            fsm_state     <= ST_ACTIVE;
            star_ack      <= ACK_IDLE;
            epoch_cnt     <= 32'd0;
        end else if (step_en) begin
            fsm_pre_state <= fsm_state;
            fsm_state     <= nxt_state;
            star_ack      <= nxt_ack;
            if (dec_err_mask == 3'b000 && dec_kind == KIND_TIMING && dec_bcr) begin
                epoch_cnt <= epoch_cnt + 32'd1;
            end
        end
    end

endmodule
