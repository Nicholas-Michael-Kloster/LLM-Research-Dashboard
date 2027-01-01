// Nuclide Research ||| - GEM-G1 Geometric Drawing Primitives (GDP) Curve Engine
// Implements all 8 geometric Balma & Fitler (1986) Chapter 3 GDPs with ZERO floats & ZERO dividers:
//   GDP 2: v_arc       (aspect-corrected circular arc, 0..3600 tenths-deg CCW from 3 o'clock)
//   GDP 3: v_pieslice  (aspect-corrected filled circular pie slice)
//   GDP 4: v_circle    (aspect-corrected midpoint filled circle + optional perimeter)
//   GDP 5: v_ellipse   (explicit xrad/yrad midpoint filled ellipse + optional perimeter)
//   GDP 6: v_ellarc    (elliptical arc via Q1.15 Sin/Cos ROM)
//   GDP 7: v_ellpie    (elliptical pie slice via Q1.15 Sin/Cos ROM -> AET polygon filler)
//   GDP 8: v_rbox      (outlined rounded box using line attributes)
//   GDP 9: v_rfbox     (filled rounded box using fill attributes + single-visit XOR-safe spans)

module gem_gpu_gdp_curve (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Job trigger
  input  logic        start_i,
  output logic        busy_o,
  input  logic [7:0]  gdp_sub_i,      // GDP_ARC..GDP_RFBOX (2..9)
  input  logic [15:0] xc_i,           // or x0 for rbox/rfbox
  input  logic [15:0] yc_i,           // or y0 for rbox/rfbox
  input  logic [15:0] xrad_i,         // or x1 for rbox/rfbox
  input  logic [15:0] yrad_i,         // or y1 for rbox/rfbox (already aspect-scaled for circles!)
  input  logic [15:0] sang_i,         // tenths of deg (0..3600)
  input  logic [15:0] eang_i,         // tenths of deg (0..3600)
  input  logic [7:0]  line_color_i,
  input  logic [7:0]  fill_color_i,
  input  logic        fill_perim_i,

  // Synchronous 901-entry Q1.15 quarter-wave Sin ROM port
  output logic [9:0]  sin_addr_o,
  input  logic [15:0] sin_data_i,

  // Downstream Span/Pixel Blitter port (for filled Circle, Ellipse, RBox, RFBox)
  output logic        emit_start_o,
  output logic        emit_is_span_o,
  output logic        emit_solid_ov_o,
  output logic [15:0] emit_x0_o,
  output logic [15:0] emit_y0_o,
  output logic [15:0] emit_x1_o,
  output logic [7:0]  emit_color_o,
  input  logic        blitter_busy_i,

  // Downstream Vertex loader + Line/Poly trigger (for Arc, PieSlice, EllArc, EllPie)
  output logic        poly_vtx_wr_o,
  output logic [5:0]  poly_vtx_idx_o,
  output logic [15:0] poly_vtx_x_o,
  output logic [15:0] poly_vtx_y_o,
  output logic        poly_start_o,
  output logic [1:0]  poly_kind_o,    // 0=PLINE (arc), 2=FILLAREA (pie)
  output logic [6:0]  poly_cnt_o,
  input  logic        poly_busy_i
);
  typedef enum logic [4:0] {
    ST_IDLE,
    ST_ELL_INIT0,
    ST_ELL_INIT1,
    ST_ELL_INIT2,
    ST_ELL_SPAN_TOP,
    ST_ELL_SPAN_BOT,
    ST_ELL_WAIT,
    ST_ELL_STEP,
    ST_ELL_R2_0,
    ST_ELL_R2_1,
    ST_ELL_R2_2,
    ST_ELL_R2_3,
    ST_ELL_R2_4,
    ST_ELL_OUTLINE,
    ST_ELL_OUT_WAIT,
    ST_RBOX_MID,
    ST_RBOX_WAIT,
    ST_ARC_SIN_REQ,
    ST_ARC_SIN_HOLD,
    ST_ARC_SIN_WAIT,
    ST_ARC_COS_HOLD,
    ST_ARC_COS_WAIT,
    ST_ARC_LAUNCH,
    ST_ARC_DONE_WAIT
  } state_t;

  state_t state;
  state_t ret_state;

  // Latched GDP params
  logic [7:0]         r_sub;
  logic signed [15:0] r_xc, r_yc;
  logic [15:0]        r_rx, r_ry;
  logic signed [15:0] r_bx0, r_by0, r_bx1, r_by1;
  logic [15:0]        r_sang, r_sweep;
  logic [7:0]         r_lcol, r_fcol;
  logic               r_perim;
  logic               is_rbox_mode;
  logic               is_outline_only;

  // Integer Midpoint Ellipse state (24x24 -> 48-bit DSP-friendly integer math;
  // max screen radii rx, ry <= 2047 -> rx^2 < 2^22, rx^2*ry^2 < 2^44, zero overflow!)
  logic signed [15:0] ex, ey;
  logic signed [15:0] last_ey;
  logic [21:0]        rx2, ry2;
  logic [22:0]        two_rx2, two_ry2;
  logic [32:0]        rx2_ry;
  logic [23:0]        tmp_sq;
  logic signed [47:0] px_acc, py_acc, d_err;
  logic               in_region2;
  logic [2:0]         quad_idx;
  logic signed [15:0] rbox_mid_y;

  // Arc / Pie angular vertex generator (32 steps using Q1.15 Sin/Cos ROM)
  logic [5:0]         arc_step;
  logic [5:0]         arc_steps_tot;
  logic [6:0]         arc_vtx_cnt;
  logic [15:0]        cur_ang;
  logic               sin_neg, cos_neg;
  logic signed [15:0] sin_val;

  // Shared 24x24 -> 48-bit unsigned multiplier (maps cleanly onto ECP5 MULT18X18D DSPs)
  logic [23:0]        mul_a, mul_b;
  logic [47:0]        mul_p;
  logic [10:0]        c_ey_m1_abs;

  // Pure combinational helper wires (0 BLKSEQ warnings, Icarus/Yosys/Verilator clean)
  logic signed [15:0] c_r1_nx, c_r1_ny, c_r2_nx, c_r2_ny;
  logic signed [47:0] c_r1_npx, c_r1_npy, c_r1_nd;
  logic signed [47:0] c_r2_npx, c_r2_npy, c_r2_nd;
  logic signed [15:0] c_ox, c_oy;
  logic [31:0]        c_ang_off;
  logic [10:0]        c_qs, c_qc;
  logic signed [15:0] c_cv;
  logic signed [31:0] c_xp, c_yp;

  assign busy_o = (state != ST_IDLE);

  // Normalize angle to 0..3599 (no divider: single conditional wrap)
  function automatic logic [15:0] norm_ang(input logic [15:0] a);
    logic signed [15:0] s;
    begin
      s = $signed(a);
      if (s < 16'sd0)         norm_ang = a + 16'd3600;
      else if (s >= 16'sd3600) norm_ang = a - 16'd3600;
      else                    norm_ang = a;
    end
  endfunction

  // Map 0..3599 angle into quarter-wave 0..900 ROM index + sign bit (exact 12-bit diff!)
  function automatic logic [10:0] quarter_sin(input logic [15:0] a);
    logic [15:0] na;
    logic [11:0] na12;
    logic [11:0] diff;
    begin
      na   = norm_ang(a);
      na12 = na[11:0];
      if (na <= 16'd900) begin
        quarter_sin = {1'b0, na12[9:0]};
      end else if (na <= 16'd1800) begin
        diff        = 12'd1800 - na12;
        quarter_sin = {1'b0, diff[9:0]};
      end else if (na <= 16'd2700) begin
        diff        = na12 - 12'd1800;
        quarter_sin = {1'b1, diff[9:0]};
      end else begin
        diff        = 12'd3600 - na12;
        quarter_sin = {1'b1, diff[9:0]};
      end
    end
  endfunction

  // Exact integer /6 via multiply-shift for rbox corner radius: min(20, span / 6)
  function automatic logic [15:0] rbox_corner_rad(input logic signed [15:0] p0, input logic signed [15:0] p1);
    logic [15:0] span;
    logic [31:0] q6;
    begin
      span = (p1 > p0) ? (p1 - p0) : 16'd0;
      q6   = ({16'd0, span} * 32'd10923) >> 16;
      rbox_corner_rad = (q6[15:0] > 16'd20) ? 16'd20 : q6[15:0];
    end
  endfunction

  // Precomputed start values
  logic signed [15:0] sb_x0, sb_y0, sb_x1, sb_y1;
  logic [15:0]        abs_xr, abs_yr;
  logic [15:0]        r_init_rx, r_init_ry;
  logic [15:0]        na0, na1, sw;

  always_comb begin
    sb_x0  = ($signed(xc_i) <= $signed(xrad_i)) ? $signed(xc_i) : $signed(xrad_i);
    sb_x1  = ($signed(xc_i) <= $signed(xrad_i)) ? $signed(xrad_i) : $signed(xc_i);
    sb_y0  = ($signed(yc_i) <= $signed(yrad_i)) ? $signed(yc_i) : $signed(yrad_i);
    sb_y1  = ($signed(yc_i) <= $signed(yrad_i)) ? $signed(yrad_i) : $signed(yc_i);
    abs_xr = xrad_i[15] ? (~xrad_i + 16'd1) : xrad_i;
    abs_yr = yrad_i[15] ? (~yrad_i + 16'd1) : yrad_i;
    r_init_rx = (gdp_sub_i == gem_gpu_pkg::GDP_RBOX || gdp_sub_i == gem_gpu_pkg::GDP_RFBOX)
                ? rbox_corner_rad(sb_x0, sb_x1)
                : ((abs_xr > 16'd2047) ? 16'd2047 : abs_xr);
    r_init_ry = (gdp_sub_i == gem_gpu_pkg::GDP_RBOX || gdp_sub_i == gem_gpu_pkg::GDP_RFBOX)
                ? rbox_corner_rad(sb_y0, sb_y1)
                : ((abs_yr > 16'd2047) ? 16'd2047 : abs_yr);
    na0 = norm_ang(sang_i);
    na1 = norm_ang(eang_i);
    sw  = (na1 > na0) ? (na1 - na0) : ((na1 == na0) ? 16'd3600 : (16'd3600 + na1 - na0));

    // |ey - 1| for 0 <= ey <= 2047 (fits strictly in 11 bits unsigned)
    c_ey_m1_abs = (ey >= 16'sd1) ? (ey[10:0] - 11'd1) : 11'd1;

    // Shared 24x24 -> 48-bit unsigned multiplier operand mux
    mul_a = 24'd0;
    mul_b = 24'd0;
    case (state)
      ST_ELL_INIT0: begin mul_a = {13'd0, r_rx[10:0]};         mul_b = {13'd0, r_rx[10:0]}; end
      ST_ELL_INIT1: begin mul_a = {13'd0, r_ry[10:0]};         mul_b = {13'd0, r_ry[10:0]}; end
      ST_ELL_INIT2: begin mul_a = {2'd0,  rx2};                mul_b = {13'd0, r_ry[10:0]}; end
      ST_ELL_R2_0:  begin mul_a = {12'd0, ex[10:0], 1'b1};     mul_b = {12'd0, ex[10:0], 1'b1}; end
      ST_ELL_R2_1:  begin mul_a = {2'd0,  ry2};                mul_b = tmp_sq; end
      ST_ELL_R2_2:  begin mul_a = {13'd0, c_ey_m1_abs};        mul_b = {13'd0, c_ey_m1_abs}; end
      ST_ELL_R2_3:  begin mul_a = {2'd0,  rx2};                mul_b = tmp_sq; end
      ST_ELL_R2_4:  begin mul_a = {2'd0,  rx2};                mul_b = {2'd0,  ry2}; end
      default:      begin mul_a = 24'd0;                       mul_b = 24'd0; end
    endcase
    mul_p = {24'd0, mul_a} * {24'd0, mul_b};

    // Region 1 next step (48-bit signed, zero overflow for rx, ry <= 2047)
    c_r1_nx  = ex + 16'sd1;
    c_r1_npx = px_acc + $signed({25'd0, two_ry2});
    if (d_err < 48'sd0) begin
      c_r1_ny  = ey;
      c_r1_npy = py_acc;
      c_r1_nd  = d_err + $signed({26'd0, ry2}) + c_r1_npx;
    end else begin
      c_r1_ny  = ey - 16'sd1;
      c_r1_npy = py_acc - $signed({25'd0, two_rx2});
      c_r1_nd  = d_err + $signed({26'd0, ry2}) + c_r1_npx - c_r1_npy;
    end

    // Region 2 next step (48-bit signed)
    c_r2_ny  = ey - 16'sd1;
    c_r2_npy = py_acc - $signed({25'd0, two_rx2});
    if (d_err > 48'sd0) begin
      c_r2_nx  = ex;
      c_r2_npx = px_acc;
      c_r2_nd  = d_err + $signed({26'd0, rx2}) - c_r2_npy;
    end else begin
      c_r2_nx  = ex + 16'sd1;
      c_r2_npx = px_acc + $signed({25'd0, two_ry2});
      c_r2_nd  = d_err + $signed({26'd0, rx2}) - c_r2_npy + c_r2_npx;
    end

    // 4-quadrant outline coords
    if (is_rbox_mode) begin
      case (quad_idx[1:0])
        2'd0:    begin c_ox = (r_bx1 - $signed(r_rx)) + ex; c_oy = (r_by0 + $signed(r_ry)) - ey; end
        2'd1:    begin c_ox = (r_bx0 + $signed(r_rx)) - ex; c_oy = (r_by0 + $signed(r_ry)) - ey; end
        2'd2:    begin c_ox = (r_bx0 + $signed(r_rx)) - ex; c_oy = (r_by1 - $signed(r_ry)) + ey; end
        default: begin c_ox = (r_bx1 - $signed(r_rx)) + ex; c_oy = (r_by1 - $signed(r_ry)) + ey; end
      endcase
    end else begin
      case (quad_idx[1:0])
        2'd0:    begin c_ox = r_xc + ex; c_oy = r_yc - ey; end
        2'd1:    begin c_ox = r_xc - ex; c_oy = r_yc - ey; end
        2'd2:    begin c_ox = r_xc - ex; c_oy = r_yc + ey; end
        default: begin c_ox = r_xc + ex; c_oy = r_yc + ey; end
      endcase
    end

    // Arc Q1.15 angle helpers
    c_ang_off = ({16'd0, r_sweep} * {26'd0, arc_step}) >> 5;
    c_qs      = quarter_sin(r_sang + c_ang_off[15:0]);
    c_qc      = quarter_sin(cur_ang + 16'd900);
    c_cv      = cos_neg ? -$signed(sin_data_i) : $signed(sin_data_i);
    c_xp      = ($signed({16'd0, r_rx}) * {{16{c_cv[15]}}, c_cv}) + 32'sd16384;
    c_yp      = ($signed({16'd0, r_ry}) * {{16{sin_val[15]}}, sin_val}) + 32'sd16384;
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      state           <= ST_IDLE;
      ret_state       <= ST_IDLE;
      r_sub           <= 8'd0;
      r_xc            <= 16'sd0;
      r_yc            <= 16'sd0;
      r_rx            <= 16'd0;
      r_ry            <= 16'd0;
      r_bx0           <= 16'sd0;
      r_by0           <= 16'sd0;
      r_bx1           <= 16'sd0;
      r_by1           <= 16'sd0;
      r_sang          <= 16'd0;
      r_sweep         <= 16'd0;
      r_lcol          <= 8'd1;
      r_fcol          <= 8'd1;
      r_perim         <= 1'b1;
      is_rbox_mode    <= 1'b0;
      is_outline_only <= 1'b0;
      ex              <= 16'sd0;
      ey              <= 16'sd0;
      last_ey         <= -16'sd1;
      rx2             <= 22'd1;
      ry2             <= 22'd1;
      two_rx2         <= 23'd2;
      two_ry2         <= 23'd2;
      rx2_ry          <= 33'd1;
      tmp_sq          <= 24'd0;
      px_acc          <= 48'sd0;
      py_acc          <= 48'sd0;
      d_err           <= 48'sd0;
      in_region2      <= 1'b0;
      quad_idx        <= 3'd0;
      rbox_mid_y      <= 16'sd0;
      arc_step        <= 6'd0;
      arc_steps_tot   <= 6'd32;
      arc_vtx_cnt     <= 7'd0;
      cur_ang         <= 16'd0;
      sin_neg         <= 1'b0;
      cos_neg         <= 1'b0;
      sin_val         <= 16'sd0;
      sin_addr_o      <= 10'd0;
      emit_start_o    <= 1'b0;
      emit_is_span_o  <= 1'b0;
      emit_solid_ov_o <= 1'b0;
      emit_x0_o       <= 16'd0;
      emit_y0_o       <= 16'd0;
      emit_x1_o       <= 16'd0;
      emit_color_o    <= 8'd1;
      poly_vtx_wr_o   <= 1'b0;
      poly_vtx_idx_o  <= 6'd0;
      poly_vtx_x_o    <= 16'd0;
      poly_vtx_y_o    <= 16'd0;
      poly_start_o    <= 1'b0;
      poly_kind_o     <= 2'd0;
      poly_cnt_o      <= 7'd0;
    end else begin
      emit_start_o  <= 1'b0;
      poly_vtx_wr_o <= 1'b0;
      poly_start_o  <= 1'b0;

      case (state)
        ST_IDLE: begin
          if (start_i) begin
            r_sub           <= gdp_sub_i;
            r_xc            <= $signed(xc_i);
            r_yc            <= $signed(yc_i);
            r_bx0           <= sb_x0;
            r_by0           <= sb_y0;
            r_bx1           <= sb_x1;
            r_by1           <= sb_y1;
            r_rx            <= r_init_rx;
            r_ry            <= r_init_ry;
            r_sang          <= na0;
            r_sweep         <= sw;
            r_lcol          <= line_color_i;
            r_fcol          <= fill_color_i;
            r_perim         <= fill_perim_i;
            is_rbox_mode    <= (gdp_sub_i == gem_gpu_pkg::GDP_RBOX || gdp_sub_i == gem_gpu_pkg::GDP_RFBOX);
            is_outline_only <= (gdp_sub_i == gem_gpu_pkg::GDP_RBOX);

            if (gdp_sub_i == gem_gpu_pkg::GDP_ARC || gdp_sub_i == gem_gpu_pkg::GDP_PIESLICE ||
                gdp_sub_i == gem_gpu_pkg::GDP_ELLARC || gdp_sub_i == gem_gpu_pkg::GDP_ELLPIE) begin
              // Arc / PieSlice: generate 32-step chord polygon using Q1.15 Sin/Cos ROM
              arc_step      <= 6'd0;
              arc_steps_tot <= 6'd32;
              if (gdp_sub_i == gem_gpu_pkg::GDP_PIESLICE || gdp_sub_i == gem_gpu_pkg::GDP_ELLPIE) begin
                // Vertex 0 is center (xc, yc)
                poly_vtx_wr_o  <= 1'b1;
                poly_vtx_idx_o <= 6'd0;
                poly_vtx_x_o   <= xc_i;
                poly_vtx_y_o   <= yc_i;
                arc_vtx_cnt    <= 7'd1;
              end else begin
                arc_vtx_cnt    <= 7'd0;
              end
              cur_ang <= na0;
              state   <= ST_ARC_SIN_REQ;
            end else begin
              // Midpoint Ellipse / Circle / RBox / RFBox
              ex         <= 16'sd0;
              ey         <= $signed(r_init_ry);
              last_ey    <= -16'sd1;
              in_region2 <= 1'b0;
              quad_idx   <= 3'd0;

              if (r_init_rx == 16'd0 || r_init_ry == 16'd0) begin
                if (gdp_sub_i == gem_gpu_pkg::GDP_RBOX || gdp_sub_i == gem_gpu_pkg::GDP_RFBOX) begin
                  rbox_mid_y <= sb_y0;
                  state      <= ST_RBOX_MID;
                end else begin
                  // Degenerate zero-radius dot
                  emit_start_o    <= 1'b1;
                  emit_is_span_o  <= 1'b0;
                  emit_solid_ov_o <= 1'b1;
                  emit_x0_o       <= xc_i;
                  emit_y0_o       <= yc_i;
                  emit_x1_o       <= xc_i;
                  emit_color_o    <= fill_color_i;
                  ret_state       <= ST_IDLE;
                  state           <= ST_ELL_WAIT;
                end
              end else begin
                state <= ST_ELL_INIT0;
              end
            end
          end
        end

        // 3-cycle shared 24x24->48-bit ellipse parameter setup (zero extra DSPs!)
        ST_ELL_INIT0: begin
          rx2     <= mul_p[21:0];
          two_rx2 <= {mul_p[21:0], 1'b0};
          state   <= ST_ELL_INIT1;
        end

        ST_ELL_INIT1: begin
          ry2     <= mul_p[21:0];
          two_ry2 <= {mul_p[21:0], 1'b0};
          state   <= ST_ELL_INIT2;
        end

        ST_ELL_INIT2: begin
          rx2_ry  <= mul_p[32:0];
          px_acc  <= 48'sd0;
          py_acc  <= $signed({14'd0, mul_p[32:0], 1'b0});
          d_err   <= $signed({26'd0, ry2}) - $signed({15'd0, mul_p[32:0]}) + $signed({28'd0, rx2[21:2]});
          state   <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? ST_ELL_OUTLINE : ST_ELL_SPAN_TOP;
        end

        // Emit single-visit top & bottom spans whenever ey changes (XOR-safe!)
        ST_ELL_SPAN_TOP: begin
          if (!blitter_busy_i) begin
            if (ey != last_ey) begin
              last_ey         <= ey;
              emit_start_o    <= 1'b1;
              emit_is_span_o  <= 1'b1;
              emit_solid_ov_o <= 1'b0;
              emit_color_o    <= r_fcol;
              if (is_rbox_mode) begin
                emit_x0_o <= (r_bx0 + $signed(r_rx)) - ex;
                emit_x1_o <= (r_bx1 - $signed(r_rx)) + ex;
                emit_y0_o <= (r_by0 + $signed(r_ry)) - ey;
              end else begin
                emit_x0_o <= r_xc - ex;
                emit_x1_o <= r_xc + ex;
                emit_y0_o <= r_yc - ey;
              end
              ret_state <= (ey != 16'sd0 || is_rbox_mode) ? ST_ELL_SPAN_BOT : ST_ELL_STEP;
              state     <= ST_ELL_WAIT;
            end else begin
              state <= ST_ELL_STEP;
            end
          end
        end

        ST_ELL_SPAN_BOT: begin
          if (!blitter_busy_i) begin
            emit_start_o    <= 1'b1;
            emit_is_span_o  <= 1'b1;
            emit_solid_ov_o <= 1'b0;
            emit_color_o    <= r_fcol;
            if (is_rbox_mode) begin
              emit_x0_o <= (r_bx0 + $signed(r_rx)) - ex;
              emit_x1_o <= (r_bx1 - $signed(r_rx)) + ex;
              emit_y0_o <= (r_by1 - $signed(r_ry)) + ey;
            end else begin
              emit_x0_o <= r_xc - ex;
              emit_x1_o <= r_xc + ex;
              emit_y0_o <= r_yc + ey;
            end
            ret_state <= ST_ELL_STEP;
            state     <= ST_ELL_WAIT;
          end
        end

        ST_ELL_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) state <= ret_state;
        end

        // Advance integer Midpoint Ellipse decision variables (Region 1 -> Region 2)
        ST_ELL_STEP: begin
          if (!in_region2) begin
            if (px_acc < py_acc) begin
              ex     <= c_r1_nx;
              ey     <= c_r1_ny;
              px_acc <= c_r1_npx;
              py_acc <= c_r1_npy;
              d_err  <= c_r1_nd;
              if (is_outline_only) state <= ST_ELL_OUTLINE;
              else                 state <= ST_ELL_SPAN_TOP;
            end else begin
              // Transition to Region 2 via 5-cycle shared 24x24->48-bit DSP sequence
              state <= ST_ELL_R2_0;
            end
          end else begin
            if (ey > 16'sd0) begin
              ex     <= c_r2_nx;
              ey     <= c_r2_ny;
              px_acc <= c_r2_npx;
              py_acc <= c_r2_npy;
              d_err  <= c_r2_nd;
              if (is_outline_only) state <= ST_ELL_OUTLINE;
              else                 state <= ST_ELL_SPAN_TOP;
            end else begin
              // Midpoint ellipse loop completed!
              if (is_rbox_mode && !is_outline_only) begin
                // Fill middle body of RFBOX between y0+ry+1 and y1-ry-1
                rbox_mid_y <= r_by0 + $signed(r_ry) + 16'sd1;
                state      <= ST_RBOX_MID;
              end else if (is_rbox_mode && is_outline_only) begin
                // Draw straight top/bottom/left/right edges of RBOX
                rbox_mid_y <= r_by0 + $signed(r_ry) + 16'sd1;
                quad_idx   <= 3'd0;
                state      <= ST_RBOX_MID;
              end else if (!is_outline_only && r_perim) begin
                // Second pass: crisp 1-px midpoint outline perimeter (reuses latched rx2_ry!)
                is_outline_only <= 1'b1;
                ex              <= 16'sd0;
                ey              <= $signed(r_ry);
                px_acc          <= 48'sd0;
                py_acc          <= $signed({14'd0, rx2_ry, 1'b0});
                d_err           <= $signed({26'd0, ry2}) - $signed({15'd0, rx2_ry}) + $signed({28'd0, rx2[21:2]});
                in_region2      <= 1'b0;
                quad_idx        <= 3'd0;
                state           <= ST_ELL_OUTLINE;
              end else begin
                state <= ST_IDLE;
              end
            end
          end
        end

        // Exact Region 2 transition using shared 24x24->48-bit unsigned multiplier:
        // d2 = ((ry^2 * (2*ex+1)^2) >> 2) + (rx^2 * (ey-1)^2) - (rx^2 * ry^2)
        ST_ELL_R2_0: begin
          tmp_sq <= mul_p[23:0];
          state  <= ST_ELL_R2_1;
        end

        ST_ELL_R2_1: begin
          d_err <= $signed({4'd0, mul_p[45:2]});
          state <= ST_ELL_R2_2;
        end

        ST_ELL_R2_2: begin
          tmp_sq <= mul_p[23:0];
          state  <= ST_ELL_R2_3;
        end

        ST_ELL_R2_3: begin
          d_err <= d_err + $signed({4'd0, mul_p[43:0]});
          state <= ST_ELL_R2_4;
        end

        ST_ELL_R2_4: begin
          d_err      <= d_err - $signed({4'd0, mul_p[43:0]});
          in_region2 <= 1'b1;
          state      <= ST_ELL_STEP;
        end

        // 4-quadrant outline pixel emitter (for Circle/Ellipse perimeter & RBox corners)
        ST_ELL_OUTLINE: begin
          if (!blitter_busy_i) begin
            emit_start_o    <= 1'b1;
            emit_is_span_o  <= 1'b0;
            emit_solid_ov_o <= 1'b1;
            emit_x0_o       <= c_ox;
            emit_y0_o       <= c_oy;
            emit_x1_o       <= c_ox;
            emit_color_o    <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? r_lcol : r_fcol;
            if (quad_idx[1:0] == 2'd3) begin
              quad_idx  <= 3'd0;
              ret_state <= ST_ELL_STEP;
            end else begin
              quad_idx  <= quad_idx + 3'd1;
              ret_state <= ST_ELL_OUTLINE;
            end
            state <= ST_ELL_OUT_WAIT;
          end
        end

        ST_ELL_OUT_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) state <= ret_state;
        end

        // RBox straight borders / RFBox middle body spans
        ST_RBOX_MID: begin
          if (!blitter_busy_i) begin
            if (!is_outline_only) begin
              if (rbox_mid_y <= r_by1 - $signed(r_ry) - 16'sd1) begin
                emit_start_o    <= 1'b1;
                emit_is_span_o  <= 1'b1;
                emit_solid_ov_o <= 1'b0;
                emit_x0_o       <= r_bx0;
                emit_x1_o       <= r_bx1;
                emit_y0_o       <= rbox_mid_y;
                emit_color_o    <= r_fcol;
                rbox_mid_y      <= rbox_mid_y + 16'sd1;
                ret_state       <= ST_RBOX_MID;
                state           <= ST_RBOX_WAIT;
              end else if (r_perim) begin
                // Outline pass for RFBOX when vsf_perimeter == 1 (reuses latched rx2_ry!)
                is_outline_only <= 1'b1;
                ex              <= 16'sd0;
                ey              <= $signed(r_ry);
                px_acc          <= 48'sd0;
                py_acc          <= $signed({14'd0, rx2_ry, 1'b0});
                d_err           <= $signed({26'd0, ry2}) - $signed({15'd0, rx2_ry}) + $signed({28'd0, rx2[21:2]});
                in_region2      <= 1'b0;
                quad_idx        <= 3'd0;
                state           <= (r_rx > 16'd0 && r_ry > 16'd0) ? ST_ELL_OUTLINE : ST_RBOX_MID;
                rbox_mid_y      <= r_by0 + $signed(r_ry) + 16'sd1;
              end else begin
                state <= ST_IDLE;
              end
            end else begin
              // Outline straight segments of RBOX/RFBOX: top, bottom, left, right
              if (quad_idx == 3'd0) begin
                emit_start_o    <= 1'b1;
                emit_is_span_o  <= 1'b1;
                emit_solid_ov_o <= 1'b1;
                emit_x0_o       <= r_bx0 + $signed(r_rx);
                emit_x1_o       <= r_bx1 - $signed(r_rx);
                emit_y0_o       <= r_by0;
                emit_color_o    <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? r_lcol : r_fcol;
                quad_idx        <= 3'd1;
                ret_state       <= ST_RBOX_MID;
                state           <= ST_RBOX_WAIT;
              end else if (quad_idx == 3'd1) begin
                emit_start_o    <= 1'b1;
                emit_is_span_o  <= 1'b1;
                emit_solid_ov_o <= 1'b1;
                emit_x0_o       <= r_bx0 + $signed(r_rx);
                emit_x1_o       <= r_bx1 - $signed(r_rx);
                emit_y0_o       <= r_by1;
                emit_color_o    <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? r_lcol : r_fcol;
                quad_idx        <= 3'd2;
                ret_state       <= ST_RBOX_MID;
                state           <= ST_RBOX_WAIT;
              end else if (quad_idx == 3'd2) begin
                if (rbox_mid_y <= r_by1 - $signed(r_ry) - 16'sd1) begin
                  emit_start_o    <= 1'b1;
                  emit_is_span_o  <= 1'b0;
                  emit_solid_ov_o <= 1'b1;
                  emit_x0_o       <= r_bx0;
                  emit_y0_o       <= rbox_mid_y;
                  emit_x1_o       <= r_bx0;
                  emit_color_o    <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? r_lcol : r_fcol;
                  quad_idx        <= 3'd3;
                  ret_state       <= ST_RBOX_MID;
                  state           <= ST_RBOX_WAIT;
                end else begin
                  state <= ST_IDLE;
                end
              end else begin
                emit_start_o    <= 1'b1;
                emit_is_span_o  <= 1'b0;
                emit_solid_ov_o <= 1'b1;
                emit_x0_o       <= r_bx1;
                emit_y0_o       <= rbox_mid_y;
                emit_x1_o       <= r_bx1;
                emit_color_o    <= (r_sub == gem_gpu_pkg::GDP_RBOX) ? r_lcol : r_fcol;
                rbox_mid_y      <= rbox_mid_y + 16'sd1;
                quad_idx        <= 3'd2;
                ret_state       <= ST_RBOX_MID;
                state           <= ST_RBOX_WAIT;
              end
            end
          end
        end

        ST_RBOX_WAIT: begin
          if (!blitter_busy_i && !emit_start_o) state <= ret_state;
        end

        // Arc / PieSlice Q1.15 Sin/Cos ROM chord vertex generator (0..32 steps)
        ST_ARC_SIN_REQ: begin
          cur_ang    <= norm_ang(r_sang + c_ang_off[15:0]);
          sin_neg    <= c_qs[10];
          sin_addr_o <= c_qs[9:0];
          state      <= ST_ARC_SIN_HOLD;
        end

        ST_ARC_SIN_HOLD: begin
          state <= ST_ARC_SIN_WAIT;
        end

        ST_ARC_SIN_WAIT: begin
          sin_val    <= sin_neg ? -$signed(sin_data_i) : $signed(sin_data_i);
          cos_neg    <= c_qc[10];
          sin_addr_o <= c_qc[9:0];
          state      <= ST_ARC_COS_HOLD;
        end

        ST_ARC_COS_HOLD: begin
          state <= ST_ARC_COS_WAIT;
        end

        ST_ARC_COS_WAIT: begin
          poly_vtx_wr_o  <= 1'b1;
          poly_vtx_idx_o <= arc_vtx_cnt[5:0];
          poly_vtx_x_o   <= r_xc + c_xp[30:15];
          poly_vtx_y_o   <= r_yc - c_yp[30:15];
          arc_vtx_cnt    <= arc_vtx_cnt + 7'd1;
          if (arc_step < arc_steps_tot) begin
            arc_step <= arc_step + 6'd1;
            state    <= ST_ARC_SIN_REQ;
          end else begin
            state    <= ST_ARC_LAUNCH;
          end
        end

        ST_ARC_LAUNCH: begin
          if (!poly_busy_i) begin
            poly_start_o <= 1'b1;
            poly_kind_o  <= (r_sub == gem_gpu_pkg::GDP_PIESLICE || r_sub == gem_gpu_pkg::GDP_ELLPIE) ? 2'd2 : 2'd0;
            poly_cnt_o   <= arc_vtx_cnt;
            state        <= ST_ARC_DONE_WAIT;
          end
        end

        ST_ARC_DONE_WAIT: begin
          if (!poly_busy_i && !poly_start_o) state <= ST_IDLE;
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule
