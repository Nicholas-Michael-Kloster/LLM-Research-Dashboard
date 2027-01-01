// Nuclide Research ||| - GEM-G1 Streaming Bitmap Text & 6-Effect Row ALU (gem_gpu_text_fx.sv)
// Implements Balma & Fitler (1986) Ch. 3 pp. 180-199:
//   - v_gtext & v_justified (Bresenham word/char justification with zero divider)
//   - Clean-room 8x8 and 8x16 System Font ROM strikes + 2x integer scaling
//   - 3 Horizontal x 6 Vertical alignments (Tables 3.8-3.9)
//   - 0 / 90 / 180 / 270 degree rotation (vst_rotation)
//   - Single-pass 3-row sliding-window 6-effect hardware filter (Table 3.10):
//       0x01 Thickened | 0x02 Light | 0x04 Skewed | 0x08 Underlined | 0x10 Outlined | 0x20 Shadowed
//   - Streams directly into Blitter pixel path across all 4 writing modes with zero alignment stall.

module gem_gpu_text_fx (
  input  logic        clk_i,
  input  logic        rst_ni,

  // On-chip 64-byte string buffer loader
  input  logic        chr_wr_en_i,
  input  logic [5:0]  chr_wr_idx_i,
  input  logic [7:0]  chr_wr_data_i,

  // Job trigger
  input  logic        start_i,
  output logic        busy_o,
  input  logic        is_justified_i,
  input  logic [6:0]  str_len_i,       // 0..64 chars
  input  logic [15:0] base_x_i,
  input  logic [15:0] base_y_i,
  input  logic [15:0] just_len_px_i,   // target pixel length for v_justified
  input  logic        just_word_en_i,
  input  logic        just_char_en_i,

  // Modal text attributes
  input  logic [7:0]  text_color_i,
  input  logic [7:0]  text_height_i,
  input  logic [1:0]  text_rot_i,      // 0=0, 1=90 CCW, 2=180, 3=270
  input  logic [1:0]  text_halign_i,   // 0=Left, 1=Center, 2=Right
  input  logic [2:0]  text_valign_i,   // 0=Base, 1=Half, 2=Ascent, 3=Bottom, 4=Descent, 5=Top
  input  logic [5:0]  text_effects_i,  // 6-bit Table 3.10 bitmask

  // Synchronous Font ROM ports (8x8 and 8x16)
  output logic [6:0]  f8_glyph_o,
  output logic [2:0]  f8_row_o,
  input  logic [7:0]  f8_data_i,
  output logic [6:0]  f16_glyph_o,
  output logic [3:0]  f16_row_o,
  input  logic [7:0]  f16_data_i,

  // Downstream Blitter pixel emitter
  output logic        emit_start_o,
  output logic [15:0] emit_x_o,
  output logic [15:0] emit_y_o,
  output logic [7:0]  emit_color_o,
  input  logic        blitter_busy_i
);
  logic [7:0] str_buf [0:63];

  typedef enum logic [3:0] {
    ST_IDLE,
    ST_PREP_JUST,
    ST_CHAR_INIT,
    ST_ROW_PRE_REQ,
    ST_ROW_CUR_REQ,
    ST_ROW_NXT_REQ,
    ST_ROW_LATCH,
    ST_ROW_EVAL,
    ST_COL_EMIT,
    ST_COL_WAIT
  } state_t;

  state_t state;

  // Latched parameters
  logic        r_just;
  logic [6:0]  r_len;
  logic signed [15:0] r_bx, r_by;
  logic [15:0] r_just_px;
  logic        r_jw_en, r_jc_en;
  logic [7:0]  r_col;
  logic [1:0]  r_rot;
  logic [5:0]  r_fx;

  logic        use_16;
  logic [1:0]  scale;       // 1 or 2
  logic [4:0]  cell_h;      // 8 or 16
  logic [4:0]  base_row;    // baseline row within cell (6 for 8x8, 13 for 8x16)

  // Alignment & cursor state
  logic signed [15:0] pen_x, pen_y;
  logic [6:0]         ch_idx;
  logic [6:0]         cur_glyph;
  logic [4:0]         row_idx;
  logic [3:0]         col_idx;
  logic [1:0]         sx_rep, sy_rep;
  logic               shadow_pass;

  // Justification Bresenham state
  logic [6:0]         space_cnt;
  logic [15:0]        extra_px;
  logic [15:0]        gap_cnt;
  logic [15:0]        just_err;

  // 3-Row Sliding Window (12-bit padded for skew/thick/outline)
  logic [11:0] win_prev, win_curr;
  logic [11:0] fx_row_bits;

  // Pure combinational helper signals (0 BLKSEQ warnings, Icarus/Yosys/Verilator clean)
  logic        c_u16;
  logic [1:0]  c_sc;
  logic [4:0]  c_ch, c_br;
  logic [6:0]  c_clamped_len;
  logic [15:0] c_tot_w, c_nat_w;
  logic signed [15:0] c_oy, c_ox;
  logic [7:0]  c_raw_c;
  logic [11:0] c_pr, c_cr, c_nr, c_eff;
  logic [4:0]  c_skew_tmp;
  logic        c_bit_on;
  logic [15:0] c_adv, c_acc, c_next_err;
  logic        c_just_hit;

  assign busy_o = (state != ST_IDLE);

  // Selected ROM byte
  logic [7:0] rom_byte;
  assign rom_byte = use_16 ? f16_data_i : f8_data_i;

  // Rotate (lx, ly) around (r_bx, r_by) by 0/90/180/270 degrees
  logic signed [15:0] lx_cur, ly_cur;
  logic signed [15:0] rot_x, rot_y;

  always_comb begin
    lx_cur = pen_x + $signed({12'd0, col_idx}) * $signed({14'd0, scale}) + $signed({14'd0, sx_rep}) +
             (shadow_pass ? 16'sd1 : 16'sd0);
    ly_cur = pen_y + $signed({11'd0, row_idx}) * $signed({14'd0, scale}) + $signed({14'd0, sy_rep}) +
             (shadow_pass ? 16'sd1 : 16'sd0);

    case (r_rot)
      2'd0:    begin rot_x = r_bx + lx_cur; rot_y = r_by + ly_cur; end
      2'd1:    begin rot_x = r_bx + ly_cur; rot_y = r_by - lx_cur; end // 90 deg CCW
      2'd2:    begin rot_x = r_bx - lx_cur; rot_y = r_by - ly_cur; end // 180 deg
      default: begin rot_x = r_bx - ly_cur; rot_y = r_by + lx_cur; end // 270 deg
    endcase

    // Start-of-job alignment & scaling combinational decode
    c_u16         = (text_height_i > 8'd10);
    c_sc          = (text_height_i >= 8'd24) ? 2'd2 : 2'd1;
    c_ch          = c_u16 ? 5'd16 : 5'd8;
    c_br          = c_u16 ? 5'd13 : 5'd6;
    c_clamped_len = (str_len_i > 7'd64) ? 7'd64 : str_len_i;
    c_tot_w       = ({9'd0, c_clamped_len} * 16'd8) * {14'd0, c_sc};
    if (is_justified_i && just_len_px_i > c_tot_w) c_tot_w = just_len_px_i;

    case (text_halign_i)
      2'd1:    c_ox = -$signed({1'b0, c_tot_w[15:1]});
      2'd2:    c_ox = -$signed(c_tot_w);
      default: c_ox = 16'sd0;
    endcase

    case (text_valign_i)
      3'd0:    c_oy = -$signed({11'd0, c_br}) * $signed({14'd0, c_sc});
      3'd1:    c_oy = -$signed({12'd0, c_br[4:1]}) * $signed({14'd0, c_sc});
      3'd2:    c_oy = -$signed({14'd0, c_sc});
      3'd3:    c_oy = -$signed({11'd0, c_ch}) * $signed({14'd0, c_sc});
      3'd4:    c_oy = -$signed({11'd0, c_ch - 5'd1}) * $signed({14'd0, c_sc});
      default: c_oy = 16'sd0;
    endcase

    c_nat_w = ({9'd0, r_len} * 16'd8) * {14'd0, scale};
    c_raw_c = str_buf[ch_idx[5:0]];

    // Combinational 6-Effect Row ALU (Table 3.10)
    c_pr = win_prev;
    c_cr = win_curr;
    c_nr = (row_idx + 5'd1 < cell_h) ? {2'b00, rom_byte, 2'b00} : 12'd0;
    if (r_fx[0]) begin
      c_pr = c_pr | (c_pr >> 1);
      c_cr = c_cr | (c_cr >> 1);
      c_nr = c_nr | (c_nr >> 1);
    end
    if (r_fx[4]) c_eff = (c_pr | c_nr | (c_cr << 1) | (c_cr >> 1)) & (~c_cr);
    else         c_eff = c_cr;
    c_skew_tmp = (cell_h - 5'd1 - row_idx) >> 2;
    if (r_fx[2]) c_eff = c_eff >> c_skew_tmp[2:0];
    if (r_fx[1]) c_eff = c_eff & (row_idx[0] ? 12'h555 : 12'hAAA);
    if (r_fx[3] && row_idx == (base_row + 5'd1)) c_eff = 12'h3FC;

    c_bit_on   = fx_row_bits[4'd11 - col_idx];
    c_just_hit = r_just && (extra_px > 16'd0) &&
                 ((r_jw_en && str_buf[ch_idx[5:0]] == 8'h20) || (!r_jw_en && r_jc_en));
    c_acc      = just_err + extra_px;
    c_adv      = 16'd8 * {14'd0, scale};
    c_next_err = just_err;
    if (c_just_hit) begin
      if (c_acc >= gap_cnt) begin
        c_adv      = c_adv + 16'd1;
        c_next_err = c_acc - gap_cnt;
      end else begin
        c_next_err = c_acc;
      end
    end
  end

  initial begin : init_str_buf
    integer ci;
    for (ci = 0; ci < 64; ci = ci + 1) str_buf[ci] = 8'h20;
  end

  // Reset-free 64x8 string buffer write enables clean LUTRAM (TRELLIS_DPR16X4) inference
  always_ff @(posedge clk_i) begin
    if (chr_wr_en_i) begin
      str_buf[chr_wr_idx_i] <= chr_wr_data_i;
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      state        <= ST_IDLE;
      r_just       <= 1'b0;
      r_len        <= 7'd0;
      r_bx         <= 16'sd0;
      r_by         <= 16'sd0;
      r_just_px    <= 16'd0;
      r_jw_en      <= 1'b0;
      r_jc_en      <= 1'b0;
      r_col        <= 8'd1;
      r_rot        <= 2'd0;
      r_fx         <= 6'd0;
      use_16       <= 1'b0;
      scale        <= 2'd1;
      cell_h       <= 5'd8;
      base_row     <= 5'd6;
      pen_x        <= 16'sd0;
      pen_y        <= 16'sd0;
      ch_idx       <= 7'd0;
      cur_glyph    <= 7'd0;
      row_idx      <= 5'd0;
      col_idx      <= 4'd0;
      sx_rep       <= 2'd0;
      sy_rep       <= 2'd0;
      shadow_pass  <= 1'b0;
      space_cnt    <= 7'd0;
      extra_px     <= 16'd0;
      gap_cnt      <= 16'd1;
      just_err     <= 16'd0;
      win_prev     <= 12'd0;
      win_curr     <= 12'd0;
      fx_row_bits  <= 12'd0;
      f8_glyph_o   <= 7'd0;
      f8_row_o     <= 3'd0;
      f16_glyph_o  <= 7'd0;
      f16_row_o    <= 4'd0;
      emit_start_o <= 1'b0;
      emit_x_o     <= 16'd0;
      emit_y_o     <= 16'd0;
      emit_color_o <= 8'd1;
    end else begin
      emit_start_o <= 1'b0;

      case (state)
        ST_IDLE: begin
          if (start_i && str_len_i > 7'd0) begin
            r_just      <= is_justified_i;
            r_len       <= c_clamped_len;
            r_bx        <= $signed(base_x_i);
            r_by        <= $signed(base_y_i);
            r_just_px   <= just_len_px_i;
            r_jw_en     <= just_word_en_i;
            r_jc_en     <= just_char_en_i;
            r_col       <= text_color_i;
            r_rot       <= text_rot_i;
            r_fx        <= text_effects_i;
            use_16      <= c_u16;
            scale       <= c_sc;
            cell_h      <= c_ch;
            base_row    <= c_br;
            pen_x       <= c_ox;
            pen_y       <= c_oy;
            ch_idx      <= 7'd0;
            space_cnt   <= 7'd0;
            extra_px    <= 16'd0;
            gap_cnt     <= 16'd1;
            just_err    <= 16'd0;
            shadow_pass <= 1'b0;

            if (is_justified_i) state <= ST_PREP_JUST;
            else                state <= ST_CHAR_INIT;
          end
        end

        // Count spaces for Bresenham v_justified distribution
        ST_PREP_JUST: begin
          if (ch_idx < r_len) begin
            if (str_buf[ch_idx[5:0]] == 8'h20) space_cnt <= space_cnt + 7'd1;
            ch_idx <= ch_idx + 7'd1;
          end else begin
            if (r_just_px > c_nat_w) extra_px <= r_just_px - c_nat_w;
            else                     extra_px <= 16'd0;
            if (r_jw_en && space_cnt > 7'd0)  gap_cnt <= {9'd0, space_cnt};
            else if (r_jc_en && r_len > 7'd1) gap_cnt <= {9'd0, r_len - 7'd1};
            else                              gap_cnt <= 16'd1;
            ch_idx <= 7'd0;
            state  <= ST_CHAR_INIT;
          end
        end

        ST_CHAR_INIT: begin
          if (ch_idx >= r_len) begin
            state <= ST_IDLE;
          end else begin
            if (c_raw_c >= 8'd32 && c_raw_c <= 8'd126) cur_glyph <= c_raw_c[6:0] - 7'd32;
            else                                       cur_glyph <= 7'd0;
            row_idx     <= 5'd0;
            shadow_pass <= 1'b0;
            state       <= ST_ROW_PRE_REQ;
          end
        end

        // 3-row sliding window synchronous BRAM fetch: prev (row-1), curr (row), next (row+1)
        ST_ROW_PRE_REQ: begin
          f8_glyph_o  <= cur_glyph;
          f16_glyph_o <= cur_glyph;
          if (row_idx == 5'd0) begin
            win_prev  <= 12'd0;
            f8_row_o  <= 3'd0;
            f16_row_o <= 4'd0;
          end else begin
            f8_row_o  <= row_idx[2:0] - 3'd1;
            f16_row_o <= row_idx[3:0] - 4'd1;
          end
          state <= ST_ROW_CUR_REQ;
        end

        ST_ROW_CUR_REQ: begin
          // BRAM is registering prev row at this posedge; drive curr row addr now
          f8_row_o  <= row_idx[2:0];
          f16_row_o <= row_idx[3:0];
          state     <= ST_ROW_NXT_REQ;
        end

        ST_ROW_NXT_REQ: begin
          // rom_byte now holds prev row; BRAM is registering curr row; drive next row addr
          if (row_idx > 5'd0) win_prev <= {2'b00, rom_byte, 2'b00};
          if (row_idx + 5'd1 < cell_h) begin
            f8_row_o  <= row_idx[2:0] + 3'd1;
            f16_row_o <= row_idx[3:0] + 4'd1;
          end else begin
            f8_row_o  <= 3'd0;
            f16_row_o <= 4'd0;
          end
          state <= ST_ROW_LATCH;
        end

        ST_ROW_LATCH: begin
          // rom_byte now holds curr row; BRAM is registering next row
          win_curr <= {2'b00, rom_byte, 2'b00};
          state    <= ST_ROW_EVAL;
        end

        // Latch combinational 6-Effect Row ALU result (Table 3.10)
        ST_ROW_EVAL: begin
          fx_row_bits <= c_eff;
          col_idx     <= 4'd0;
          sx_rep      <= 2'd0;
          sy_rep      <= 2'd0;
          shadow_pass <= 1'b0;
          state       <= ST_COL_EMIT;
        end

        // Stream lit bits in the 12-bit row window to the Blitter pixel path
        ST_COL_EMIT: begin
          if (!blitter_busy_i) begin
            if (c_bit_on) begin
              emit_start_o <= 1'b1;
              emit_x_o     <= rot_x;
              emit_y_o     <= rot_y;
              emit_color_o <= r_col;
              state        <= ST_COL_WAIT;
            end else begin
              if (col_idx < 4'd11) begin
                col_idx <= col_idx + 4'd1;
              end else if (r_fx[5] && !shadow_pass) begin
                shadow_pass <= 1'b1;
                col_idx     <= 4'd0;
              end else if (row_idx + 5'd1 < cell_h) begin
                shadow_pass <= 1'b0;
                row_idx     <= row_idx + 5'd1;
                state       <= ST_ROW_PRE_REQ;
              end else begin
                just_err    <= c_next_err;
                pen_x       <= pen_x + $signed(c_adv);
                ch_idx      <= ch_idx + 7'd1;
                shadow_pass <= 1'b0;
                state       <= ST_CHAR_INIT;
              end
            end
          end
        end

        ST_COL_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) begin
            if (sx_rep + 2'd1 < scale) begin
              sx_rep <= sx_rep + 2'd1;
              state  <= ST_COL_EMIT;
            end else if (sy_rep + 2'd1 < scale) begin
              sx_rep <= 2'd0;
              sy_rep <= sy_rep + 2'd1;
              state  <= ST_COL_EMIT;
            end else begin
              sx_rep <= 2'd0;
              sy_rep <= 2'd0;
              if (col_idx < 4'd11) begin
                col_idx <= col_idx + 4'd1;
                state   <= ST_COL_EMIT;
              end else if (r_fx[5] && !shadow_pass) begin
                shadow_pass <= 1'b1;
                col_idx     <= 4'd0;
                state       <= ST_COL_EMIT;
              end else if (row_idx + 5'd1 < cell_h) begin
                shadow_pass <= 1'b0;
                row_idx     <= row_idx + 5'd1;
                state       <= ST_ROW_PRE_REQ;
              end else begin
                just_err    <= c_next_err;
                pen_x       <= pen_x + $signed(c_adv);
                ch_idx      <= ch_idx + 7'd1;
                shadow_pass <= 1'b0;
                state       <= ST_CHAR_INIT;
              end
            end
          end
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule
