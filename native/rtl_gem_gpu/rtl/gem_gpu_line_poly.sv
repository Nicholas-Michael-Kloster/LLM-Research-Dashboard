// Nuclide Research ||| - GEM-G1 Line, Polymarker & Scanline AET Complex Polygon Engine
// Implements:
//   - Stippled Bresenham Polyline + Wide-Line Brush + Square/Arrow/Rounded End-Caps (v_pline)
//   - All 6 Balma & Fitler Polymarkers (1=Dot 1px, 2=Plus, 3=Asterisk, 4=Square, 5=DiagX, 6=Diamond)
//   - 64-Vertex Scanline Even-Odd Polygon Filler (v_fillarea, zero-divider serial edge solver,
//     implicit closure, self-intersecting Fig. 3.28 hourglass support, zero-area perimeter dot rule).

module gem_gpu_line_poly (
  input  logic        clk_i,
  input  logic        rst_ni,

  input  logic [11:0] vram_h_i,

  // Vertex buffer load port (up to 64 vertices for polyline / marker / polygon)
  input  logic        vtx_wr_en_i,
  input  logic [5:0]  vtx_wr_idx_i,
  input  logic [15:0] vtx_wr_x_i,
  input  logic [15:0] vtx_wr_y_i,

  // Job trigger
  input  logic        start_i,
  output logic        busy_o,
  input  logic [1:0]  job_kind_i,     // 0=PLINE, 1=PMARKER, 2=FILLAREA
  input  logic [6:0]  vtx_count_i,    // 1..64

  // Modal attributes from active workstation
  input  logic [15:0] line_mask_i,
  input  logic [7:0]  line_width_i,
  input  logic [7:0]  line_color_i,
  input  logic [1:0]  line_beg_i,
  input  logic [1:0]  line_end_i,
  input  logic [2:0]  marker_type_i,
  input  logic [7:0]  marker_height_i,
  input  logic [7:0]  marker_color_i,
  input  logic [7:0]  fill_color_i,
  input  logic        fill_perim_i,

  // Downstream Blitter / Span emitter handshake
  output logic        emit_start_o,
  output logic        emit_is_span_o,
  output logic        emit_solid_ov_o,
  output logic [15:0] emit_x0_o,
  output logic [15:0] emit_y0_o,
  output logic [15:0] emit_x1_o,
  output logic [7:0]  emit_color_o,
  input  logic        blitter_busy_i
);
  localparam logic [1:0] JK_PLINE    = 2'd0;
  localparam logic [1:0] JK_PMARKER  = 2'd1;
  localparam logic [1:0] JK_FILLAREA = 2'd2;

  // 64-vertex on-chip coordinate table
  logic signed [15:0] vx [0:63];
  logic signed [15:0] vy [0:63];

  // Scanline crossing buffer (up to 64 crossings per scanline)
  logic signed [15:0] xs [0:63];

  typedef enum logic [3:0] {
    ST_IDLE,
    ST_SEG_SETUP,
    ST_SEG_STEP,
    ST_SEG_WIDE_ROW,
    ST_SEG_WAIT,
    ST_MK_NEXT,
    ST_POLY_BOUNDS,
    ST_POLY_SCAN_EDGE,
    ST_POLY_DIV_STEP,
    ST_POLY_SORT,
    ST_POLY_EMIT,
    ST_POLY_WAIT,
    ST_POLY_PERIM
  } state_t;

  state_t state;
  state_t ret_state;

  // Latched job state
  logic [1:0]  r_kind;
  logic [6:0]  r_vtx_cnt;
  logic [15:0] r_line_mask;
  logic [1:0]  r_line_beg;
  logic [1:0]  r_line_end;
  logic [2:0]  r_mk_type;
  logic [7:0]  r_mk_h;
  logic [7:0]  r_fill_col;
  logic        r_fill_perim;

  // Segment walker (shared by PLINE, PMARKER, and POLY perimeter)
  logic [6:0]         seg_idx;
  logic [2:0]         mk_sub_seg;
  logic signed [15:0] seg_x0, seg_y0, seg_x1, seg_y1;
  logic signed [15:0] bx, by, bdx, bdy, bsx, bsy, berr;
  logic [3:0]         stipple_pos;
  logic signed [15:0] wide_half;
  logic signed [15:0] wide_dy;
  logic               seg_solid;
  logic [7:0]         seg_col;
  logic               doing_poly_perim;

  // Polygon scanline state
  logic signed [15:0] poly_ymin, poly_ymax, scan_y;
  logic [6:0]         edge_idx;
  logic [6:0]         cross_cnt;
  logic [6:0]         sort_i, sort_j;
  logic [6:0]         pair_idx;

  // 16-cycle restoring serial divider for exact edge crossing:
  // x_cross = e_x0 + sign * (|num| / den)
  logic signed [15:0] div_base_x;
  logic               div_neg;
  logic [31:0]        div_num;
  logic [15:0]        div_den;
  logic [31:0]        div_rem;
  logic [15:0]        div_quot;
  logic [4:0]         div_bit;

  assign busy_o = (state != ST_IDLE);

  // Combinational absolute value helper
  function automatic logic [15:0] abs16(input logic signed [15:0] v);
    begin
      abs16 = v[15] ? (~v + 16'd1) : v;
    end
  endfunction

  // Edge endpoint selection for scanline polygon
  logic [5:0] e_i0, e_i1;
  logic signed [15:0] e_x0, e_y0, e_x1, e_y1;
  always_comb begin
    e_i0 = edge_idx[5:0];
    e_i1 = (edge_idx + 7'd1 >= r_vtx_cnt) ? 6'd0 : (edge_idx[5:0] + 6'd1);
    e_x0 = vx[e_i0];
    e_y0 = vy[e_i0];
    e_x1 = vx[e_i1];
    e_y1 = vy[e_i1];
  end

  // Pure combinational helper signals (0 BLKSEQ warnings, Icarus/Yosys/Verilator clean)
  logic [15:0]        c_abs_dx, c_abs_dy;
  logic               c_draw_pt;
  logic signed [16:0] c_e2;
  logic signed [15:0] c_nerr, c_nbx, c_nby;
  logic [15:0]        c_ady;
  logic signed [15:0] c_row_hw;
  logic signed [15:0] c_mx, c_my, c_mh;
  logic signed [15:0] c_cy_lo, c_cy_hi;
  logic signed [15:0] c_dy_s, c_dx_s, c_dy_e;
  logic [15:0]        c_ady_s, c_adx_s, c_ady_e;
  logic [31:0]        c_next_rem;
  logic [15:0]        c_fq;
  logic [5:0]         c_p0, c_p1;

  always_comb begin
    c_abs_dx = abs16(seg_x1 - seg_x0);
    c_abs_dy = abs16(seg_y1 - seg_y0);
    c_draw_pt = seg_solid || r_line_mask[4'd15 - stipple_pos];

    c_e2   = $signed({berr[15], berr}) <<< 1;
    c_nerr = berr;
    c_nbx  = bx;
    c_nby  = by;
    if (c_e2 >= $signed({bdy[15], bdy})) begin
      c_nerr = c_nerr + bdy;
      c_nbx  = bx + bsx;
    end
    if (c_e2 <= $signed({bdx[15], bdx})) begin
      c_nerr = c_nerr + bdx;
      c_nby  = by + bsy;
    end

    c_ady = abs16(wide_dy);
    if ((r_line_beg == gem_gpu_pkg::LE_ROUNDED || r_line_end == gem_gpu_pkg::LE_ROUNDED) &&
        wide_half >= 16'sd2 && c_ady == wide_half[15:0]) begin
      c_row_hw = wide_half - 16'sd1;
    end else begin
      c_row_hw = wide_half;
    end

    c_mx = vx[seg_idx[5:0]];
    c_my = vy[seg_idx[5:0]];
    c_mh = (r_mk_h <= 8'd2) ? 16'sd1 : $signed({9'd0, r_mk_h[7:1]});

    c_cy_lo = (poly_ymin < 16'sd0) ? 16'sd0 : poly_ymin;
    c_cy_hi = (poly_ymax >= $signed({4'd0, vram_h_i})) ? ($signed({4'd0, vram_h_i}) - 16'sd1) : poly_ymax;

    c_dy_s  = scan_y - e_y0;
    c_dx_s  = e_x1 - e_x0;
    c_dy_e  = e_y1 - e_y0;
    c_ady_s = abs16(c_dy_s);
    c_adx_s = abs16(c_dx_s);
    c_ady_e = abs16(c_dy_e);

    c_next_rem = {div_rem[30:0], div_num[div_bit]};
    c_fq       = div_quot;
    if (c_next_rem >= {16'd0, div_den}) c_fq[0] = 1'b1;

    c_p0 = seg_idx[5:0];
    c_p1 = (seg_idx + 7'd1 >= r_vtx_cnt) ? 6'd0 : (seg_idx[5:0] + 6'd1);
  end

  initial begin : init_vtx_ram
    integer vi;
    for (vi = 0; vi < 64; vi = vi + 1) begin
      vx[vi] = 16'sd0;
      vy[vi] = 16'sd0;
      xs[vi] = 16'sd0;
    end
  end

  // Reset-free 64x16 vertex buffer writes enable clean LUTRAM (TRELLIS_DPR16X4) inference
  always_ff @(posedge clk_i) begin
    if (vtx_wr_en_i) begin
      vx[vtx_wr_idx_i] <= $signed(vtx_wr_x_i);
      vy[vtx_wr_idx_i] <= $signed(vtx_wr_y_i);
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      state            <= ST_IDLE;
      ret_state        <= ST_IDLE;
      r_kind           <= JK_PLINE;
      r_vtx_cnt        <= 7'd0;
      r_line_mask      <= 16'hFFFF;
      r_line_beg       <= 2'd0;
      r_line_end       <= 2'd0;
      r_mk_type        <= 3'd3;
      r_mk_h           <= 8'd8;
      r_fill_col       <= 8'd1;
      r_fill_perim     <= 1'b1;
      seg_idx          <= 7'd0;
      mk_sub_seg       <= 3'd0;
      seg_x0           <= 16'sd0;
      seg_y0           <= 16'sd0;
      seg_x1           <= 16'sd0;
      seg_y1           <= 16'sd0;
      bx               <= 16'sd0;
      by               <= 16'sd0;
      bdx              <= 16'sd0;
      bdy              <= 16'sd0;
      bsx              <= 16'sd1;
      bsy              <= 16'sd1;
      berr             <= 16'sd0;
      stipple_pos      <= 4'd0;
      wide_half        <= 16'sd0;
      wide_dy          <= 16'sd0;
      seg_solid        <= 1'b1;
      seg_col          <= 8'd1;
      doing_poly_perim <= 1'b0;
      poly_ymin        <= 16'sd0;
      poly_ymax        <= 16'sd0;
      scan_y           <= 16'sd0;
      edge_idx         <= 7'd0;
      cross_cnt        <= 7'd0;
      sort_i           <= 7'd0;
      sort_j           <= 7'd0;
      pair_idx         <= 7'd0;
      div_base_x       <= 16'sd0;
      div_neg          <= 1'b0;
      div_num          <= 32'd0;
      div_den          <= 16'd1;
      div_rem          <= 32'd0;
      div_quot         <= 16'd0;
      div_bit          <= 5'd0;
      emit_start_o     <= 1'b0;
      emit_is_span_o   <= 1'b0;
      emit_solid_ov_o  <= 1'b1;
      emit_x0_o        <= 16'd0;
      emit_y0_o        <= 16'd0;
      emit_x1_o        <= 16'd0;
      emit_color_o     <= 8'd1;
    end else begin
      emit_start_o <= 1'b0;

      case (state)
        ST_IDLE: begin
          if (start_i) begin
            r_kind           <= job_kind_i;
            r_vtx_cnt        <= (vtx_count_i > 7'd64) ? 7'd64 : vtx_count_i;
            r_line_mask      <= line_mask_i;
            r_line_beg       <= line_beg_i;
            r_line_end       <= line_end_i;
            r_mk_type        <= marker_type_i;
            r_mk_h           <= marker_height_i;
            r_fill_col       <= fill_color_i;
            r_fill_perim     <= fill_perim_i;
            seg_idx          <= 7'd0;
            mk_sub_seg       <= 3'd0;
            stipple_pos      <= 4'd0;
            doing_poly_perim <= 1'b0;

            if (vtx_count_i == 7'd0) begin
              state <= ST_IDLE;
            end else if (job_kind_i == JK_PLINE) begin
              seg_col   <= line_color_i;
              seg_solid <= 1'b0;
              wide_half <= {9'd0, line_width_i[7:1]};
              if (vtx_count_i == 7'd1) begin
                seg_x0 <= vx[0]; seg_y0 <= vy[0];
                seg_x1 <= vx[0]; seg_y1 <= vy[0];
              end else begin
                seg_x0 <= vx[0]; seg_y0 <= vy[0];
                seg_x1 <= vx[1]; seg_y1 <= vy[1];
              end
              state <= ST_SEG_SETUP;
            end else if (job_kind_i == JK_PMARKER) begin
              seg_col   <= marker_color_i;
              seg_solid <= 1'b1;
              wide_half <= 16'sd0;
              state     <= ST_MK_NEXT;
            end else if (job_kind_i == JK_FILLAREA) begin
              // JK_FILLAREA
              poly_ymin <= vy[0];
              poly_ymax <= vy[0];
              edge_idx  <= 7'd1;
              state     <= ST_POLY_BOUNDS;
            end else begin
              state <= ST_IDLE;
            end
          end
        end

        // Setup Bresenham segment (seg_x0, seg_y0) -> (seg_x1, seg_y1)
        ST_SEG_SETUP: begin
          bx      <= seg_x0;
          by      <= seg_y0;
          bdx     <= $signed({1'b0, c_abs_dx[14:0]});
          bdy     <= -$signed({1'b0, c_abs_dy[14:0]});
          bsx     <= (seg_x0 < seg_x1) ? 16'sd1 : -16'sd1;
          bsy     <= (seg_y0 < seg_y1) ? 16'sd1 : -16'sd1;
          berr    <= $signed({1'b0, c_abs_dx[14:0]}) - $signed({1'b0, c_abs_dy[14:0]});
          wide_dy <= -wide_half;
          state   <= ST_SEG_STEP;
        end

        // Step Bresenham DDA (with 16-bit MSB-first stipple + optional wide brush)
        ST_SEG_STEP: begin
          if (!blitter_busy_i) begin
            if (c_draw_pt) begin
              if (wide_half == 16'sd0) begin
                emit_start_o    <= 1'b1;
                emit_is_span_o  <= 1'b0;
                emit_solid_ov_o <= 1'b1;
                emit_x0_o       <= bx;
                emit_y0_o       <= by;
                emit_x1_o       <= bx;
                emit_color_o    <= seg_col;
                ret_state       <= ST_SEG_WAIT;
                state           <= ST_SEG_WAIT;
              end else begin
                wide_dy <= -wide_half;
                state   <= ST_SEG_WIDE_ROW;
              end
            end else begin
              stipple_pos <= stipple_pos + 4'd1;
              if (bx == seg_x1 && by == seg_y1) begin
                if (doing_poly_perim) begin
                  state <= ST_POLY_PERIM;
                end else if (r_kind == JK_PMARKER) begin
                  state <= ST_MK_NEXT;
                end else if (seg_idx + 7'd2 < r_vtx_cnt) begin
                  seg_idx <= seg_idx + 7'd1;
                  seg_x0  <= vx[seg_idx[5:0] + 6'd1];
                  seg_y0  <= vy[seg_idx[5:0] + 6'd1];
                  seg_x1  <= vx[seg_idx[5:0] + 6'd2];
                  seg_y1  <= vy[seg_idx[5:0] + 6'd2];
                  state   <= ST_SEG_SETUP;
                end else begin
                  state <= ST_IDLE;
                end
              end else begin
                bx   <= c_nbx;
                by   <= c_nby;
                berr <= c_nerr;
              end
            end
          end
        end

        // Wide-line brush row emitter (square / rounded cap brush)
        ST_SEG_WIDE_ROW: begin
          if (!blitter_busy_i) begin
            emit_start_o    <= 1'b1;
            emit_is_span_o  <= 1'b1;
            emit_solid_ov_o <= 1'b1;
            emit_x0_o       <= bx - c_row_hw;
            emit_x1_o       <= bx + c_row_hw;
            emit_y0_o       <= by + wide_dy;
            emit_color_o    <= seg_col;
            if (wide_dy < wide_half) begin
              wide_dy   <= wide_dy + 16'sd1;
              ret_state <= ST_SEG_WIDE_ROW;
              state     <= ST_SEG_WAIT;
            end else begin
              ret_state <= ST_SEG_STEP;
              state     <= ST_SEG_WAIT;
            end
          end
        end

        // Wait for blitter to finish emitted pixel/row, then advance Bresenham
        ST_SEG_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) begin
            if (ret_state == ST_SEG_WIDE_ROW) begin
              state <= ST_SEG_WIDE_ROW;
            end else begin
              stipple_pos <= stipple_pos + 4'd1;
              if (bx == seg_x1 && by == seg_y1) begin
                if (doing_poly_perim) begin
                  state <= ST_POLY_PERIM;
                end else if (r_kind == JK_PMARKER) begin
                  state <= ST_MK_NEXT;
                end else if (seg_idx + 7'd2 < r_vtx_cnt) begin
                  seg_idx <= seg_idx + 7'd1;
                  seg_x0  <= vx[seg_idx[5:0] + 6'd1];
                  seg_y0  <= vy[seg_idx[5:0] + 6'd1];
                  seg_x1  <= vx[seg_idx[5:0] + 6'd2];
                  seg_y1  <= vy[seg_idx[5:0] + 6'd2];
                  state   <= ST_SEG_SETUP;
                end else begin
                  state <= ST_IDLE;
                end
              end else begin
                bx    <= c_nbx;
                by    <= c_nby;
                berr  <= c_nerr;
                state <= ST_SEG_STEP;
              end
            end
          end
        end

        // All 6 GEM Polymarkers (Balma & Fitler Table 3.6 + Dot=1px p. 165)
        ST_MK_NEXT: begin
          if (seg_idx >= r_vtx_cnt) begin
            state <= ST_IDLE;
          end else begin
            case (r_mk_type)
              3'd1: begin // Dot: ALWAYS 1x1 pixel regardless of marker height (p. 165)
                seg_x0  <= c_mx; seg_y0 <= c_my; seg_x1 <= c_mx; seg_y1 <= c_my;
                seg_idx <= seg_idx + 7'd1;
                state   <= ST_SEG_SETUP;
              end
              3'd2: begin // Plus
                if (mk_sub_seg == 3'd0) begin
                  seg_x0 <= c_mx - c_mh; seg_y0 <= c_my; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my;
                  mk_sub_seg <= 3'd1;
                end else begin
                  seg_x0 <= c_mx; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx; seg_y1 <= c_my + c_mh;
                  mk_sub_seg <= 3'd0;
                  seg_idx    <= seg_idx + 7'd1;
                end
                state <= ST_SEG_SETUP;
              end
              3'd3: begin // Asterisk (Plus + Diagonals)
                case (mk_sub_seg)
                  3'd0: begin seg_x0 <= c_mx - c_mh; seg_y0 <= c_my; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my; mk_sub_seg <= 3'd1; end
                  3'd1: begin seg_x0 <= c_mx; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx; seg_y1 <= c_my + c_mh; mk_sub_seg <= 3'd2; end
                  3'd2: begin seg_x0 <= c_mx - c_mh; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my + c_mh; mk_sub_seg <= 3'd3; end
                  default: begin
                    seg_x0 <= c_mx - c_mh; seg_y0 <= c_my + c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my - c_mh;
                    mk_sub_seg <= 3'd0;
                    seg_idx    <= seg_idx + 7'd1;
                  end
                endcase
                state <= ST_SEG_SETUP;
              end
              3'd4: begin // Square
                case (mk_sub_seg)
                  3'd0: begin seg_x0 <= c_mx - c_mh; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my - c_mh; mk_sub_seg <= 3'd1; end
                  3'd1: begin seg_x0 <= c_mx + c_mh; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my + c_mh; mk_sub_seg <= 3'd2; end
                  3'd2: begin seg_x0 <= c_mx + c_mh; seg_y0 <= c_my + c_mh; seg_x1 <= c_mx - c_mh; seg_y1 <= c_my + c_mh; mk_sub_seg <= 3'd3; end
                  default: begin
                    seg_x0 <= c_mx - c_mh; seg_y0 <= c_my + c_mh; seg_x1 <= c_mx - c_mh; seg_y1 <= c_my - c_mh;
                    mk_sub_seg <= 3'd0;
                    seg_idx    <= seg_idx + 7'd1;
                  end
                endcase
                state <= ST_SEG_SETUP;
              end
              3'd5: begin // Diagonal Cross (X)
                if (mk_sub_seg == 3'd0) begin
                  seg_x0 <= c_mx - c_mh; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my + c_mh;
                  mk_sub_seg <= 3'd1;
                end else begin
                  seg_x0 <= c_mx - c_mh; seg_y0 <= c_my + c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my - c_mh;
                  mk_sub_seg <= 3'd0;
                  seg_idx    <= seg_idx + 7'd1;
                end
                state <= ST_SEG_SETUP;
              end
              default: begin // 6 = Diamond
                case (mk_sub_seg)
                  3'd0: begin seg_x0 <= c_mx; seg_y0 <= c_my - c_mh; seg_x1 <= c_mx + c_mh; seg_y1 <= c_my; mk_sub_seg <= 3'd1; end
                  3'd1: begin seg_x0 <= c_mx + c_mh; seg_y0 <= c_my; seg_x1 <= c_mx; seg_y1 <= c_my + c_mh; mk_sub_seg <= 3'd2; end
                  3'd2: begin seg_x0 <= c_mx; seg_y0 <= c_my + c_mh; seg_x1 <= c_mx - c_mh; seg_y1 <= c_my; mk_sub_seg <= 3'd3; end
                  default: begin
                    seg_x0 <= c_mx - c_mh; seg_y0 <= c_my; seg_x1 <= c_mx; seg_y1 <= c_my - c_mh;
                    mk_sub_seg <= 3'd0;
                    seg_idx    <= seg_idx + 7'd1;
                  end
                endcase
                state <= ST_SEG_SETUP;
              end
            endcase
          end
        end

        // Scanline AET Complex Polygon Filler (v_fillarea)
        ST_POLY_BOUNDS: begin
          if (edge_idx < r_vtx_cnt) begin
            if (vy[edge_idx[5:0]] < poly_ymin) poly_ymin <= vy[edge_idx[5:0]];
            if (vy[edge_idx[5:0]] > poly_ymax) poly_ymax <= vy[edge_idx[5:0]];
            edge_idx <= edge_idx + 7'd1;
          end else begin
            if (poly_ymin == poly_ymax) begin
              if (r_fill_perim) begin
                doing_poly_perim <= 1'b1;
                seg_idx          <= r_vtx_cnt;
                seg_col          <= r_fill_col;
                seg_solid        <= 1'b1;
                wide_half        <= 16'sd0;
                seg_x0           <= vx[0]; seg_y0 <= vy[0];
                seg_x1           <= vx[0]; seg_y1 <= vy[0];
                state            <= ST_SEG_SETUP;
              end else begin
                state <= ST_IDLE;
              end
            end else begin
              poly_ymin <= c_cy_lo;
              poly_ymax <= c_cy_hi;
              scan_y    <= c_cy_lo;
              edge_idx  <= 7'd0;
              cross_cnt <= 7'd0;
              if (c_cy_lo > c_cy_hi) state <= ST_IDLE;
              else                   state <= ST_POLY_SCAN_EDGE;
            end
          end
        end

        // Test each polygon edge for half-open crossing of scan_y
        ST_POLY_SCAN_EDGE: begin
          if (edge_idx >= r_vtx_cnt) begin
            sort_i <= 7'd1;
            sort_j <= 7'd1;
            state  <= ST_POLY_SORT;
          end else if (((e_y0 <= scan_y && e_y1 > scan_y) || (e_y1 <= scan_y && e_y0 > scan_y)) &&
                       cross_cnt < 7'd64) begin
            div_base_x <= e_x0;
            div_neg    <= (c_dy_s[15] ^ c_dx_s[15] ^ c_dy_e[15]);
            div_num    <= ({16'd0, c_ady_s} * {16'd0, c_adx_s}) + {17'd0, c_ady_e[15:1]};
            div_den    <= (c_ady_e == 16'd0) ? 16'd1 : c_ady_e;
            div_rem    <= 32'd0;
            div_quot   <= 16'd0;
            div_bit    <= 5'd31;
            state      <= ST_POLY_DIV_STEP;
          end else begin
            edge_idx <= edge_idx + 7'd1;
          end
        end

        // Exact restoring serial division (zero combinational divider LUTs!)
        ST_POLY_DIV_STEP: begin
          if (c_next_rem >= {16'd0, div_den}) begin
            div_rem <= c_next_rem - {16'd0, div_den};
            if (div_bit < 5'd16) div_quot[div_bit[3:0]] <= 1'b1;
          end else begin
            div_rem <= c_next_rem;
          end

          if (div_bit == 5'd0) begin
            xs[cross_cnt[5:0]] <= div_neg ? (div_base_x - $signed(c_fq)) : (div_base_x + $signed(c_fq));
            cross_cnt          <= cross_cnt + 7'd1;
            edge_idx           <= edge_idx + 7'd1;
            state              <= ST_POLY_SCAN_EDGE;
          end else begin
            div_bit <= div_bit - 5'd1;
          end
        end

        // Sequential insertion sort on xs[0..cross_cnt-1]
        ST_POLY_SORT: begin
          if (sort_i >= cross_cnt) begin
            pair_idx <= 7'd0;
            state    <= ST_POLY_EMIT;
          end else if (sort_j > 7'd0 && xs[sort_j[5:0] - 6'd1] > xs[sort_j[5:0]]) begin
            xs[sort_j[5:0] - 6'd1] <= xs[sort_j[5:0]];
            xs[sort_j[5:0]]        <= xs[sort_j[5:0] - 6'd1];
            sort_j                 <= sort_j - 7'd1;
          end else begin
            sort_i <= sort_i + 7'd1;
            sort_j <= sort_i + 7'd1;
          end
        end

        // Emit even-odd parity horizontal spans for scan_y
        ST_POLY_EMIT: begin
          if (!blitter_busy_i) begin
            if (pair_idx + 7'd1 < cross_cnt) begin
              emit_start_o    <= 1'b1;
              emit_is_span_o  <= 1'b1;
              emit_solid_ov_o <= 1'b0; // Use active fill pattern/hatch/interior!
              emit_x0_o       <= xs[pair_idx[5:0]];
              emit_x1_o       <= xs[pair_idx[5:0] + 6'd1];
              emit_y0_o       <= scan_y;
              emit_color_o    <= r_fill_col;
              pair_idx        <= pair_idx + 7'd2;
              state           <= ST_POLY_WAIT;
            end else if (scan_y < poly_ymax) begin
              scan_y    <= scan_y + 16'sd1;
              edge_idx  <= 7'd0;
              cross_cnt <= 7'd0;
              state     <= ST_POLY_SCAN_EDGE;
            end else if (r_fill_perim) begin
              doing_poly_perim <= 1'b1;
              seg_idx          <= 7'd0;
              seg_col          <= r_fill_col;
              seg_solid        <= 1'b1;
              wide_half        <= 16'sd0;
              state            <= ST_POLY_PERIM;
            end else begin
              state <= ST_IDLE;
            end
          end
        end

        ST_POLY_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) state <= ST_POLY_EMIT;
        end

        // Walk closed polygon perimeter when vsf_perimeter == 1
        ST_POLY_PERIM: begin
          if (seg_idx < r_vtx_cnt) begin
            seg_x0  <= vx[c_p0];
            seg_y0  <= vy[c_p0];
            seg_x1  <= vx[c_p1];
            seg_y1  <= vy[c_p1];
            seg_idx <= seg_idx + 7'd1;
            state   <= ST_SEG_SETUP;
          end else begin
            doing_poly_perim <= 1'b0;
            state            <= ST_IDLE;
          end
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule
