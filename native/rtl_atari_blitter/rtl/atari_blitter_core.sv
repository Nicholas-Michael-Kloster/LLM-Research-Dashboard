// ============================================================================
// Atari ST BLiTTER ($FF8A00..$FF8A3D) Synthesizable SystemVerilog-2012 Core
// Track 2 of the Crawly Crypt 16-Manual GEM Port
//
// Matches native/c99/dri_atari_blitter.c bit-for-bit across:
//   - Register-mapped MMIO ($FF8A00..$FF8A3D) + RO Constitutional CSR (0x3E)
//   - 16x16 Halftone RAM, signed 15-bit even increments, 23-bit word addresses
//   - 32-bit bidirectional source latch (forward/reverse) + 32-bit barrel shift
//   - FXSR pre-fetch, NFSR final-read suppression + latch flush + forced RMW
//   - SMUDGE halftone indexing, HOP (4 modes), OP (16 rules), ENDMASK1/2/3
//   - 64-cycle shared-bus yield (ST_YIELD_64) and HOG mode
// ============================================================================

`timescale 1ns/1ps

module atari_blitter_core (
    input  logic        clk_i,
    input  logic        rst_ni,

    // Register-mapped MMIO interface ($FF8A00..$FF8A3E)
    input  logic        reg_cs_i,
    input  logic        reg_we_i,
    input  logic        reg_byte_i,
    input  logic [5:0]  reg_addr_i,
    input  logic [15:0] reg_wdata_i,
    output logic [15:0] reg_rdata_o,
    output logic        reg_err_o,

    // External synchronous 16-bit big-endian RAM master port
    output logic        mem_req_o,
    output logic        mem_we_o,
    output logic [22:0] mem_addr_o,
    output logic [15:0] mem_wdata_o,
    input  logic [15:0] mem_rdata_i,
    input  logic        mem_ack_i,

    // Status and deterministic telemetry counters
    output logic        busy_o,
    output logic        bus_yield_o,
    output logic [31:0] src_reads_o,
    output logic [31:0] dst_rmw_reads_o,
    output logic [31:0] dst_writes_o,
    output logic [31:0] bus_yields_o
);

    import atari_blitter_pkg::*;

    // ------------------------------------------------------------------------
    // Architectural Registers
    // ------------------------------------------------------------------------
    logic [255:0] halftone_flat_q; // 16 x 16-bit halftone RAM packed flat
    logic [14:0]  src_xinc_w_q;    // Signed 15-bit word delta (byte bit 0 hardwired 0)
    logic [14:0]  src_yinc_w_q;    // Signed 15-bit word delta (byte bit 0 hardwired 0)
    logic [22:0]  src_addr_w_q;    // 23-bit word address (byte addr[23:1])
    logic [15:0]  endmask1_q;
    logic [15:0]  endmask2_q;
    logic [15:0]  endmask3_q;
    logic [14:0]  dst_xinc_w_q;    // Signed 15-bit word delta (byte bit 0 hardwired 0)
    logic [14:0]  dst_yinc_w_q;    // Signed 15-bit word delta (byte bit 0 hardwired 0)
    logic [22:0]  dst_addr_w_q;    // 23-bit word address (byte addr[23:1])
    logic [15:0]  x_count_reload_q;
    logic [15:0]  x_count_cur_q;
    logic [15:0]  y_count_q;
    logic [1:0]   hop_q;
    logic [3:0]   op_q;
    logic [7:0]   line_ctrl_q;     // {BUSY, HOG, SMUDGE, 1'b0, LINE_NUM[3:0]}
    logic [7:0]   skew_q;          // {FXSR, NFSR, 2'b00, SKEW[3:0]}

    // ------------------------------------------------------------------------
    // Internal Pipeline Latch, FSM State, and Telemetry Registers
    // ------------------------------------------------------------------------
    logic [15:0]  latch_hi_q;
    logic [15:0]  latch_lo_q;
    logic [15:0]  dst_old_q;
    logic         line_started_q;
    blt_state_e   state_q;
    logic [6:0]   burst_cycles_q;
    logic [6:0]   yield_cycles_q;

    logic [31:0]  src_reads_q;
    logic [31:0]  dst_rmw_reads_q;
    logic [31:0]  dst_writes_q;
    logic [31:0]  bus_yields_q;

    // ------------------------------------------------------------------------
    // Current-Word Combinational Pipeline Signals
    // ------------------------------------------------------------------------
    logic        x_total_is_one;
    logic        is_first;
    logic        is_last;
    logic        x_cur_is_two;
    logic        need_src;
    logic        do_fxsr;
    logic        do_nfsr;
    logic        src_fwd;
    logic        dst_fwd_y;
    logic        op_needs_dst;
    logic [15:0] active_mask;
    logic        need_dst_read;
    logic        nfsr_flush_now;

    logic [15:0] shifted_src;
    logic [3:0]  ht_idx;
    logic [15:0] ht_word;
    logic [15:0] hop_out;
    logic [15:0] op_out;
    logic [15:0] dst_new;

    blt_state_e  cur_start_state;

    assign x_total_is_one = (x_count_reload_q == 16'd1);
    assign is_first       = ~line_started_q;
    assign is_last        = (x_count_cur_q == 16'd1);
    assign x_cur_is_two   = (x_count_cur_q == 16'd2);
    assign need_src       = hop_q[1] | line_ctrl_q[5];
    assign do_fxsr        = skew_q[7];
    assign do_nfsr        = skew_q[6];
    assign src_fwd        = ~src_xinc_w_q[14];
    assign dst_fwd_y      = ~dst_yinc_w_q[14];
    assign op_needs_dst   = blt_op_needs_dst(op_q);

    always_comb begin
        if (x_total_is_one || is_first) begin
            active_mask = endmask1_q;
        end else if (is_last) begin
            active_mask = endmask3_q;
        end else begin
            active_mask = endmask2_q;
        end
    end

    // Atari ST BLiTTER quirk: NFSR on final word ALWAYS forces destination RMW
    assign need_dst_read   = (active_mask != 16'hFFFF) | op_needs_dst | (is_last & do_nfsr);
    assign nfsr_flush_now  = is_last & do_nfsr;
    assign cur_start_state = blt_start_word_state(is_first, need_src, do_fxsr, need_dst_read);

    // 32-bit barrel shifter + SMUDGE halftone lookup + HOP + OP + ENDMASK merge
    assign shifted_src = blt_barrel_shift(latch_hi_q[14:0], latch_lo_q, skew_q[3:0]);
    assign ht_idx         = line_ctrl_q[5] ? shifted_src[3:0] : line_ctrl_q[3:0];
    assign ht_word        = halftone_flat_q[{ht_idx, 4'b0000} +: 16];
    assign hop_out        = blt_eval_hop(hop_q, shifted_src, ht_word);
    assign op_out         = blt_eval_op(op_q, hop_out, dst_old_q);
    assign dst_new        = blt_endmask_merge(op_out, dst_old_q, active_mask);

    // ------------------------------------------------------------------------
    // Next-Word Lookahead (evaluated when completing ST_DST_WR)
    // ------------------------------------------------------------------------
    logic [15:0] x_count_cur_dec;
    logic [15:0] y_count_dec;
    logic [3:0]  line_num_next;
    logic        next_still_busy;
    logic        next_is_first;
    logic        next_is_last;
    logic [15:0] next_mask;
    logic        next_need_dst_read;
    blt_state_e  next_word_state;
    logic [6:0]  burst_cycles_after_wr;
    logic        trigger_yield;

    assign x_count_cur_dec = x_count_cur_q - 16'd1;
    assign y_count_dec     = y_count_q - 16'd1;
    assign line_num_next   = dst_fwd_y ? (line_ctrl_q[3:0] + 4'd1) : (line_ctrl_q[3:0] - 4'd1);

    assign next_still_busy = is_last ? (y_count_dec != 16'd0) : 1'b1;
    assign next_is_first   = is_last;
    assign next_is_last    = is_last ? (x_count_reload_q == 16'd1) : (x_count_cur_dec == 16'd1);

    always_comb begin
        if (x_total_is_one || next_is_first) begin
            next_mask = endmask1_q;
        end else if (next_is_last) begin
            next_mask = endmask3_q;
        end else begin
            next_mask = endmask2_q;
        end
    end

    assign next_need_dst_read    = (next_mask != 16'hFFFF) | op_needs_dst | (next_is_last & do_nfsr);
    assign next_word_state       = blt_start_word_state(next_is_first, need_src, do_fxsr, next_need_dst_read);
    assign burst_cycles_after_wr = blt_burst_add4(burst_cycles_q);
    assign trigger_yield         = (~line_ctrl_q[6]) & next_still_busy & (burst_cycles_after_wr >= SHARED_BUS_CYCLES);

    // ------------------------------------------------------------------------
    // External Memory Port Outputs (purely registered/combinational from FSM)
    // ------------------------------------------------------------------------
    always_comb begin
        mem_req_o   = 1'b0;
        mem_we_o    = 1'b0;
        mem_addr_o  = 23'd0;
        mem_wdata_o = 16'd0;

        case (state_q)
            ST_FXSR: begin
                mem_req_o  = 1'b1;
                mem_we_o   = 1'b0;
                mem_addr_o = src_addr_w_q;
            end
            ST_SRC_RD: begin
                if (!nfsr_flush_now) begin
                    mem_req_o  = 1'b1;
                    mem_we_o   = 1'b0;
                    mem_addr_o = src_addr_w_q;
                end
            end
            ST_DST_RD: begin
                mem_req_o  = 1'b1;
                mem_we_o   = 1'b0;
                mem_addr_o = dst_addr_w_q;
            end
            ST_DST_WR: begin
                mem_req_o   = 1'b1;
                mem_we_o    = 1'b1;
                mem_addr_o  = dst_addr_w_q;
                mem_wdata_o = dst_new;
            end
            default: begin
                mem_req_o   = 1'b0;
                mem_we_o    = 1'b0;
                mem_addr_o  = 23'd0;
                mem_wdata_o = 16'd0;
            end
        endcase
    end

    // Status and telemetry outputs
    assign busy_o          = line_ctrl_q[7];
    assign bus_yield_o     = (state_q == ST_YIELD_64);
    assign src_reads_o     = src_reads_q;
    assign dst_rmw_reads_o = dst_rmw_reads_q;
    assign dst_writes_o    = dst_writes_q;
    assign bus_yields_o    = bus_yields_q;

    // ------------------------------------------------------------------------
    // MMIO Read Decoder and Width Error Checker
    // ------------------------------------------------------------------------
    logic [3:0]  reg_ht_idx;
    logic        reg_addr_odd;
    logic [15:0] reg_ht_rdata;
    logic [15:0] src_addr_hi_w;
    logic [15:0] src_addr_lo_w;
    logic [15:0] dst_addr_hi_w;
    logic [15:0] dst_addr_lo_w;
    logic [15:0] src_xinc_byte;
    logic [15:0] src_yinc_byte;
    logic [15:0] dst_xinc_byte;
    logic [15:0] dst_yinc_byte;

    assign reg_ht_idx    = reg_addr_i[4:1];
    assign reg_addr_odd  = reg_addr_i[0];
    assign reg_ht_rdata  = halftone_flat_q[{reg_ht_idx, 4'b0000} +: 16];
    assign src_addr_hi_w = {8'h00, src_addr_w_q[22:15]};
    assign src_addr_lo_w = {src_addr_w_q[14:0], 1'b0};
    assign dst_addr_hi_w = {8'h00, dst_addr_w_q[22:15]};
    assign dst_addr_lo_w = {dst_addr_w_q[14:0], 1'b0};
    assign src_xinc_byte = {src_xinc_w_q, 1'b0};
    assign src_yinc_byte = {src_yinc_w_q, 1'b0};
    assign dst_xinc_byte = {dst_xinc_w_q, 1'b0};
    assign dst_yinc_byte = {dst_yinc_w_q, 1'b0};

    always_comb begin
        reg_rdata_o = 16'h0000;
        reg_err_o   = 1'b0;

        if (reg_cs_i) begin
            if (reg_byte_i) begin
                if (reg_addr_i < REG_HOP) begin
                    reg_err_o = 1'b1; // Byte access forbidden on word-only regs
                end else begin
                    case (reg_addr_i)
                        REG_HOP:       reg_rdata_o = {14'd0, hop_q};
                        REG_OP:        reg_rdata_o = {12'd0, op_q};
                        REG_LINE_CTRL: reg_rdata_o = {8'd0, line_ctrl_q};
                        REG_SKEW:      reg_rdata_o = {8'd0, skew_q};
                        default:       reg_err_o   = 1'b1;
                    endcase
                end
            end else begin
                if (reg_addr_odd != 1'b0) begin
                    reg_err_o = 1'b1; // Unaligned word access
                end else if (reg_addr_i <= REG_HALFTONE_END) begin
                    reg_rdata_o = reg_ht_rdata;
                end else begin
                    case (reg_addr_i)
                        REG_SRC_XINC:       reg_rdata_o = src_xinc_byte;
                        REG_SRC_YINC:       reg_rdata_o = src_yinc_byte;
                        REG_SRC_ADDR_HI:    reg_rdata_o = src_addr_hi_w;
                        REG_SRC_ADDR_LO:    reg_rdata_o = src_addr_lo_w;
                        REG_ENDMASK1:       reg_rdata_o = endmask1_q;
                        REG_ENDMASK2:       reg_rdata_o = endmask2_q;
                        REG_ENDMASK3:       reg_rdata_o = endmask3_q;
                        REG_DST_XINC:       reg_rdata_o = dst_xinc_byte;
                        REG_DST_YINC:       reg_rdata_o = dst_yinc_byte;
                        REG_DST_ADDR_HI:    reg_rdata_o = dst_addr_hi_w;
                        REG_DST_ADDR_LO:    reg_rdata_o = dst_addr_lo_w;
                        REG_X_COUNT:        reg_rdata_o = x_count_cur_q;
                        REG_Y_COUNT:        reg_rdata_o = y_count_q;
                        REG_HOP:            reg_rdata_o = {6'd0, hop_q, 4'd0, op_q};
                        REG_LINE_CTRL:      reg_rdata_o = {line_ctrl_q, skew_q};
                        REG_CONSTITUTIONAL: reg_rdata_o = CONSTITUTIONAL_CSR_VAL;
                        default:            reg_err_o   = 1'b1;
                    endcase
                end
            end
        end
    end

    // ------------------------------------------------------------------------
    // Sequential State Machine and Register File Update
    // ------------------------------------------------------------------------
    logic mmio_wr_valid;
    assign mmio_wr_valid = reg_cs_i & reg_we_i & (~reg_err_o);

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            halftone_flat_q  <= 256'd0;
            src_xinc_w_q     <= 15'd0;
            src_yinc_w_q     <= 15'd0;
            src_addr_w_q     <= 23'd0;
            endmask1_q       <= 16'hFFFF;
            endmask2_q       <= 16'hFFFF;
            endmask3_q       <= 16'hFFFF;
            dst_xinc_w_q     <= 15'd0;
            dst_yinc_w_q     <= 15'd0;
            dst_addr_w_q     <= 23'd0;
            x_count_reload_q <= 16'd0;
            x_count_cur_q    <= 16'd0;
            y_count_q        <= 16'd0;
            hop_q            <= HOP_SOURCE;
            op_q             <= 4'h3;
            line_ctrl_q      <= 8'd0;
            skew_q           <= 8'd0;

            latch_hi_q       <= 16'd0;
            latch_lo_q       <= 16'd0;
            dst_old_q        <= 16'd0;
            line_started_q   <= 1'b0;
            state_q          <= ST_IDLE;
            burst_cycles_q   <= 7'd0;
            yield_cycles_q   <= 7'd0;

            src_reads_q      <= 32'd0;
            dst_rmw_reads_q  <= 32'd0;
            dst_writes_q     <= 32'd0;
            bus_yields_q     <= 32'd0;
        end else begin
            // 1. Hardware Pipeline FSM Transitions
            case (state_q)
                ST_IDLE: begin
                    if (line_ctrl_q[7] && (y_count_q != 16'd0)) begin
                        if (cur_start_state == ST_DST_WR) begin
                            dst_old_q <= 16'd0;
                        end
                        state_q <= cur_start_state;
                    end
                end

                ST_FXSR: begin
                    if (mem_ack_i) begin
                        src_reads_q    <= src_reads_q + 32'd1;
                        burst_cycles_q <= blt_burst_add4(burst_cycles_q);
                        if (src_fwd) begin
                            latch_hi_q <= latch_lo_q;
                            latch_lo_q <= mem_rdata_i;
                        end else begin
                            latch_lo_q <= latch_hi_q;
                            latch_hi_q <= mem_rdata_i;
                        end
                        // If 1-word line with FXSR + NFSR, FXSR itself is the last source read
                        src_addr_w_q <= blt_addr23_add_word(
                            src_addr_w_q,
                            (is_last && do_nfsr) ? src_yinc_w_q : src_xinc_w_q
                        );
                        state_q <= ST_SRC_RD;
                    end
                end

                ST_SRC_RD: begin
                    if (nfsr_flush_now) begin
                        // NFSR suppresses final source RAM read, still shifts latch, forces RMW
                        if (src_fwd) begin
                            latch_hi_q <= latch_lo_q;
                        end else begin
                            latch_lo_q <= latch_hi_q;
                        end
                        state_q <= ST_DST_RD;
                    end else if (mem_ack_i) begin
                        src_reads_q    <= src_reads_q + 32'd1;
                        burst_cycles_q <= blt_burst_add4(burst_cycles_q);
                        if (src_fwd) begin
                            latch_hi_q <= latch_lo_q;
                            latch_lo_q <= mem_rdata_i;
                        end else begin
                            latch_lo_q <= latch_hi_q;
                            latch_hi_q <= mem_rdata_i;
                        end
                        // Last source read if is_last OR (x_cur == 2 && do_nfsr)
                        src_addr_w_q <= blt_addr23_add_word(
                            src_addr_w_q,
                            (is_last || (x_cur_is_two && do_nfsr)) ? src_yinc_w_q : src_xinc_w_q
                        );
                        if (need_dst_read) begin
                            state_q <= ST_DST_RD;
                        end else begin
                            dst_old_q <= 16'd0;
                            state_q   <= ST_DST_WR;
                        end
                    end
                end

                ST_DST_RD: begin
                    if (mem_ack_i) begin
                        dst_old_q       <= mem_rdata_i;
                        dst_rmw_reads_q <= dst_rmw_reads_q + 32'd1;
                        burst_cycles_q  <= blt_burst_add4(burst_cycles_q);
                        state_q         <= ST_DST_WR;
                    end
                end

                ST_DST_WR: begin
                    if (mem_ack_i) begin
                        dst_writes_q <= dst_writes_q + 32'd1;

                        if (is_last) begin
                            dst_addr_w_q   <= blt_addr23_add_word(dst_addr_w_q, dst_yinc_w_q);
                            x_count_cur_q  <= x_count_reload_q;
                            line_started_q <= 1'b0;
                            y_count_q      <= y_count_dec;
                            line_ctrl_q    <= {next_still_busy, line_ctrl_q[6:5], 1'b0, line_num_next};
                        end else begin
                            dst_addr_w_q   <= blt_addr23_add_word(dst_addr_w_q, dst_xinc_w_q);
                            x_count_cur_q  <= x_count_cur_dec;
                            line_started_q <= 1'b1;
                        end

                        if (!next_still_busy) begin
                            burst_cycles_q <= 7'd0;
                            state_q        <= ST_IDLE;
                        end else if (trigger_yield) begin
                            bus_yields_q   <= bus_yields_q + 32'd1;
                            burst_cycles_q <= 7'd0;
                            yield_cycles_q <= 7'd63;
                            state_q        <= ST_YIELD_64;
                        end else begin
                            burst_cycles_q <= burst_cycles_after_wr;
                            if (next_word_state == ST_DST_WR) begin
                                dst_old_q <= 16'd0;
                            end
                            state_q <= next_word_state;
                        end
                    end
                end

                ST_YIELD_64: begin
                    if (!line_ctrl_q[7] || (y_count_q == 16'd0)) begin
                        line_ctrl_q[7] <= 1'b0;
                        state_q        <= ST_IDLE;
                    end else if (yield_cycles_q == 7'd0) begin
                        if (cur_start_state == ST_DST_WR) begin
                            dst_old_q <= 16'd0;
                        end
                        state_q <= cur_start_state;
                    end else begin
                        yield_cycles_q <= yield_cycles_q - 7'd1;
                    end
                end

                default: begin
                    state_q <= ST_IDLE;
                end
            endcase

            // 2. Register-Mapped MMIO Writes (permitted when bus is idle or yielded)
            if (mmio_wr_valid && ((state_q == ST_IDLE) || (state_q == ST_YIELD_64))) begin
                if (reg_byte_i) begin
                    case (reg_addr_i)
                        REG_HOP: hop_q <= reg_wdata_i[1:0];
                        REG_OP:  op_q  <= reg_wdata_i[3:0];
                        REG_LINE_CTRL: begin
                            if (reg_wdata_i[7]) begin
                                if (y_count_q == 16'd0) begin
                                    line_ctrl_q <= {1'b0, reg_wdata_i[6:5], 1'b0, reg_wdata_i[3:0]};
                                end else begin
                                    line_ctrl_q <= {1'b1, reg_wdata_i[6:5], 1'b0, reg_wdata_i[3:0]};
                                    if (state_q == ST_IDLE) begin
                                        x_count_cur_q  <= x_count_reload_q;
                                        line_started_q <= 1'b0;
                                        burst_cycles_q <= 7'd0;
                                    end else begin
                                        // Premature restart from ST_YIELD_64 on next cycle with updated ctrl
                                        yield_cycles_q <= 7'd0;
                                    end
                                end
                            end else begin
                                line_ctrl_q <= {1'b0, reg_wdata_i[6:5], 1'b0, reg_wdata_i[3:0]};
                                if (state_q == ST_YIELD_64) begin
                                    state_q <= ST_IDLE;
                                end
                            end
                        end
                        REG_SKEW: skew_q <= reg_wdata_i[7:0] & 8'hCF;
                        default: begin
                            // No-op
                        end
                    endcase
                end else begin
                    if (reg_addr_i <= REG_HALFTONE_END) begin
                        halftone_flat_q[{reg_ht_idx, 4'b0000} +: 16] <= reg_wdata_i;
                    end else begin
                        case (reg_addr_i)
                            REG_SRC_XINC:    src_xinc_w_q         <= reg_wdata_i[15:1];
                            REG_SRC_YINC:    src_yinc_w_q         <= reg_wdata_i[15:1];
                            REG_SRC_ADDR_HI: src_addr_w_q[22:15]  <= reg_wdata_i[7:0];
                            REG_SRC_ADDR_LO: src_addr_w_q[14:0]   <= reg_wdata_i[15:1];
                            REG_ENDMASK1:    endmask1_q           <= reg_wdata_i;
                            REG_ENDMASK2:    endmask2_q           <= reg_wdata_i;
                            REG_ENDMASK3:    endmask3_q           <= reg_wdata_i;
                            REG_DST_XINC:    dst_xinc_w_q         <= reg_wdata_i[15:1];
                            REG_DST_YINC:    dst_yinc_w_q         <= reg_wdata_i[15:1];
                            REG_DST_ADDR_HI: dst_addr_w_q[22:15]  <= reg_wdata_i[7:0];
                            REG_DST_ADDR_LO: dst_addr_w_q[14:0]   <= reg_wdata_i[15:1];
                            REG_X_COUNT: begin
                                x_count_reload_q <= reg_wdata_i;
                                x_count_cur_q    <= reg_wdata_i;
                            end
                            REG_Y_COUNT:     y_count_q            <= reg_wdata_i;
                            REG_HOP: begin
                                hop_q <= reg_wdata_i[9:8];
                                op_q  <= reg_wdata_i[3:0];
                            end
                            REG_LINE_CTRL: begin
                                skew_q <= reg_wdata_i[7:0] & 8'hCF;
                                if (reg_wdata_i[15]) begin
                                    if (y_count_q == 16'd0) begin
                                        line_ctrl_q <= {1'b0, reg_wdata_i[14:13], 1'b0, reg_wdata_i[11:8]};
                                    end else begin
                                        line_ctrl_q <= {1'b1, reg_wdata_i[14:13], 1'b0, reg_wdata_i[11:8]};
                                        if (state_q == ST_IDLE) begin
                                            x_count_cur_q  <= x_count_reload_q;
                                            line_started_q <= 1'b0;
                                            burst_cycles_q <= 7'd0;
                                        end else begin
                                            yield_cycles_q <= 7'd0;
                                        end
                                    end
                                end else begin
                                    line_ctrl_q <= {1'b0, reg_wdata_i[14:13], 1'b0, reg_wdata_i[11:8]};
                                    if (state_q == ST_YIELD_64) begin
                                        state_q <= ST_IDLE;
                                    end
                                end
                            end
                            REG_CONSTITUTIONAL: begin
                                // Read-only constitutional CSR: writes ignored
                            end
                            default: begin
                                // No-op
                            end
                        endcase
                    end
                end
            end
        end
    end

    // ------------------------------------------------------------------------
    // Formal Safety & Liveness Invariants (guarded for Verilator + Icarus)
    // ------------------------------------------------------------------------
`ifdef FORMAL
    always_comb begin
        assert (CONSTITUTIONAL_CSR_VAL == 16'h0009);
        if ((state_q == ST_IDLE) || (state_q == ST_YIELD_64)) begin
            assert (!mem_req_o);
        end
        if ((state_q == ST_SRC_RD) && nfsr_flush_now) begin
            assert (!mem_req_o);
        end
        if (is_last && do_nfsr) begin
            assert (need_dst_read);
        end
        assert (bus_yield_o == (state_q == ST_YIELD_64));
    end

    always_ff @(posedge clk_i) begin
        if (rst_ni) begin
            if (!busy_o) begin
                assert (state_q == ST_IDLE);
            end
            assert (line_ctrl_q[4] == 1'b0);
            assert (skew_q[5:4] == 2'b00);
        end
    end
`endif

endmodule
