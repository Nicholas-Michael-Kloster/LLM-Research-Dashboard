// ============================================================================
// Atari ST BLiTTER ($FF8A00..$FF8A3D) Synthesizable SystemVerilog-2012 Package
// Track 2 of the Crawly Crypt 16-Manual GEM Port
//
// Grounded in Atari Corp., "User Manual for the Atari ST Bit-Block Transfer
// Processor (BLiTTER)" (15 June 1987) and verified 1:1 against the C99 golden
// model (native/c99/dri_atari_blitter.c).
//
// Constitutional Invariants (Read-Only CSR 0x3E = 16'h0009):
//   bit 0: advisory_only               = 1
//   bit 1: clinical_action_authorized  = 0
//   bit 2: cure_claim                  = 0
//   bit 3: wet_lab_validation_required = 1
//   bit 4: sentience_claimed           = 0
//   bit 5: zoe_clone_claimed           = 0
//   bit 6: l5_agi_qualified            = 0
// ============================================================================

`timescale 1ns/1ps

package atari_blitter_pkg;

    // MMIO byte offsets relative to base $FF8A00
    localparam logic [5:0] REG_HALFTONE_END      = 6'h1E; // 0x00..0x1E (16 words)
    localparam logic [5:0] REG_SRC_XINC          = 6'h20;
    localparam logic [5:0] REG_SRC_YINC          = 6'h22;
    localparam logic [5:0] REG_SRC_ADDR_HI       = 6'h24;
    localparam logic [5:0] REG_SRC_ADDR_LO       = 6'h26;
    localparam logic [5:0] REG_ENDMASK1          = 6'h28;
    localparam logic [5:0] REG_ENDMASK2          = 6'h2A;
    localparam logic [5:0] REG_ENDMASK3          = 6'h2C;
    localparam logic [5:0] REG_DST_XINC          = 6'h2E;
    localparam logic [5:0] REG_DST_YINC          = 6'h30;
    localparam logic [5:0] REG_DST_ADDR_HI       = 6'h32;
    localparam logic [5:0] REG_DST_ADDR_LO       = 6'h34;
    localparam logic [5:0] REG_X_COUNT           = 6'h36;
    localparam logic [5:0] REG_Y_COUNT           = 6'h38;
    localparam logic [5:0] REG_HOP               = 6'h3A;
    localparam logic [5:0] REG_OP                = 6'h3B;
    localparam logic [5:0] REG_LINE_CTRL         = 6'h3C;
    localparam logic [5:0] REG_SKEW              = 6'h3D;
    localparam logic [5:0] REG_CONSTITUTIONAL    = 6'h3E;

    // Constitutional read-only CSR value (advisory_only=1, wet_lab_validation_required=1)
    localparam logic [15:0] CONSTITUTIONAL_CSR_VAL = 16'h0009;

    // HOP modes ($FF8A3A[1:0])
    localparam logic [1:0] HOP_ONES       = 2'd0;
    localparam logic [1:0] HOP_HALFTONE   = 2'd1;
    localparam logic [1:0] HOP_SOURCE     = 2'd2;
    localparam logic [1:0] HOP_SRC_AND_HT = 2'd3;

    // Shared-bus quantum (64 cycles per burst / 64 cycles yielded to CPU)
    localparam logic [6:0] SHARED_BUS_CYCLES = 7'd64;

    // Exact 6-state hardware pipeline FSM
    typedef enum logic [2:0] {
        ST_IDLE     = 3'd0,
        ST_FXSR     = 3'd1,
        ST_SRC_RD   = 3'd2,
        ST_DST_RD   = 3'd3,
        ST_DST_WR   = 3'd4,
        ST_YIELD_64 = 3'd5
    } blt_state_e;

    // Add signed 15-bit word increment (even byte delta[15:1]) to 23-bit word address
    // Equivalent to: (( {word_addr, 1'b0} + signext24({word_delta, 1'b0}) ) & 24'hFFFFFE) >> 1
    function automatic logic [22:0] blt_addr23_add_word(
        input logic [22:0] word_addr,
        input logic [14:0] word_delta
    );
        logic [22:0] delta_ext;
        delta_ext = {{8{word_delta[14]}}, word_delta};
        blt_addr23_add_word = word_addr + delta_ext;
    endfunction

    // Exact 32-to-16 barrel shifter: ({hi, lo} >> skew)[15:0] for skew in 0..15
    function automatic logic [15:0] blt_barrel_shift(
        input logic [14:0] hi_lo15,
        input logic [15:0] lo,
        input logic [3:0]  skew
    );
        case (skew)
            4'd0:  blt_barrel_shift = lo;
            4'd1:  blt_barrel_shift = {hi_lo15[0],    lo[15:1]};
            4'd2:  blt_barrel_shift = {hi_lo15[1:0],  lo[15:2]};
            4'd3:  blt_barrel_shift = {hi_lo15[2:0],  lo[15:3]};
            4'd4:  blt_barrel_shift = {hi_lo15[3:0],  lo[15:4]};
            4'd5:  blt_barrel_shift = {hi_lo15[4:0],  lo[15:5]};
            4'd6:  blt_barrel_shift = {hi_lo15[5:0],  lo[15:6]};
            4'd7:  blt_barrel_shift = {hi_lo15[6:0],  lo[15:7]};
            4'd8:  blt_barrel_shift = {hi_lo15[7:0],  lo[15:8]};
            4'd9:  blt_barrel_shift = {hi_lo15[8:0],  lo[15:9]};
            4'd10: blt_barrel_shift = {hi_lo15[9:0],  lo[15:10]};
            4'd11: blt_barrel_shift = {hi_lo15[10:0], lo[15:11]};
            4'd12: blt_barrel_shift = {hi_lo15[11:0], lo[15:12]};
            4'd13: blt_barrel_shift = {hi_lo15[12:0], lo[15:13]};
            4'd14: blt_barrel_shift = {hi_lo15[13:0], lo[15:14]};
            4'd15: blt_barrel_shift = {hi_lo15[14:0], lo[15]};
            default: blt_barrel_shift = lo;
        endcase
    endfunction

    // Pure combinational HOP stage ($FF8A3A)
    function automatic logic [15:0] blt_eval_hop(
        input logic [1:0]  hop,
        input logic [15:0] src,
        input logic [15:0] halftone_word
    );
        case (hop)
            HOP_ONES:       blt_eval_hop = 16'hFFFF;
            HOP_HALFTONE:   blt_eval_hop = halftone_word;
            HOP_SOURCE:     blt_eval_hop = src;
            HOP_SRC_AND_HT: blt_eval_hop = src & halftone_word;
            default:        blt_eval_hop = src;
        endcase
    endfunction

    // Exact Atari ST BLiTTER $FF8A3B 16-rule Boolean OP stage
    // Canonical truth table: bit3=~s&~d, bit2=~s&d, bit1=s&~d, bit0=s&d
    function automatic logic [15:0] blt_eval_op(
        input logic [3:0]  op,
        input logic [15:0] s,
        input logic [15:0] d
    );
        case (op)
            4'h0: blt_eval_op = 16'h0000;
            4'h1: blt_eval_op = s & d;
            4'h2: blt_eval_op = s & (~d);
            4'h3: blt_eval_op = s;
            4'h4: blt_eval_op = (~s) & d;
            4'h5: blt_eval_op = d;
            4'h6: blt_eval_op = s ^ d;
            4'h7: blt_eval_op = s | d;
            4'h8: blt_eval_op = (~s) & (~d);
            4'h9: blt_eval_op = (~s) ^ d;
            4'hA: blt_eval_op = ~d;
            4'hB: blt_eval_op = s | (~d);
            4'hC: blt_eval_op = ~s;
            4'hD: blt_eval_op = (~s) | d;
            4'hE: blt_eval_op = (~s) | (~d);
            4'hF: blt_eval_op = 16'hFFFF;
            default: blt_eval_op = s;
        endcase
    endfunction

    // Destination dependency check for OP rules (false only for 0, 3, C, F)
    function automatic logic blt_op_needs_dst(
        input logic [3:0] op
    );
        if ((op == 4'h0) || (op == 4'h3) || (op == 4'hC) || (op == 4'hF)) begin
            blt_op_needs_dst = 1'b0;
        end else begin
            blt_op_needs_dst = 1'b1;
        end
    endfunction

    // ENDMASK bit-preserving merge
    function automatic logic [15:0] blt_endmask_merge(
        input logic [15:0] op_out,
        input logic [15:0] dst_old,
        input logic [15:0] mask
    );
        blt_endmask_merge = (op_out & mask) | (dst_old & (~mask));
    endfunction

    // Starting FSM state for a destination word transfer
    function automatic blt_state_e blt_start_word_state(
        input logic is_first,
        input logic need_src,
        input logic do_fxsr,
        input logic need_dst_read
    );
        if (is_first && need_src && do_fxsr) begin
            blt_start_word_state = ST_FXSR;
        end else if (need_src) begin
            blt_start_word_state = ST_SRC_RD;
        end else if (need_dst_read) begin
            blt_start_word_state = ST_DST_RD;
        end else begin
            blt_start_word_state = ST_DST_WR;
        end
    endfunction

    // Saturating +4 cycle accumulator capped at SHARED_BUS_CYCLES (64)
    function automatic logic [6:0] blt_burst_add4(
        input logic [6:0] cur_cycles
    );
        if (cur_cycles >= SHARED_BUS_CYCLES) begin
            blt_burst_add4 = SHARED_BUS_CYCLES;
        end else begin
            blt_burst_add4 = cur_cycles + 7'd4;
        end
    endfunction

endpackage
