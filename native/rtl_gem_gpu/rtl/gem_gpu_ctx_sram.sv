// Nuclide Research ||| - GEM-G1 Virtual Workstation Context SRAM & AES Scissor Table
// Implements 16 isolated hardware virtual workstations (contrl[6] = handle 1..16,
// Balma & Fitler Fig. 3.2), per-slot 16x16 user fill patterns (vsf_udpat),
// and a 16-rect hardware AES Window Scissor List (WF_FIRSTXYWH/WF_NEXTXYWH).

module gem_gpu_ctx_sram (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Active workstation handle lookup (0..15 maps to VDI handle 1..16)
  input  logic [3:0]  rd_handle_i,

  // Workstation open / close / attribute update
  input  logic        wk_init_en_i,
  input  logic [3:0]  wr_handle_i,
  input  logic [1:0]  init_coord_mode_i,
  input  logic [2:0]  init_ltype_i,
  input  logic [7:0]  init_lcolor_i,
  input  logic [2:0]  init_mtype_i,
  input  logic [7:0]  init_mcolor_i,
  input  logic [3:0]  init_tfont_i,
  input  logic [7:0]  init_tcolor_i,
  input  logic [2:0]  init_finterior_i,
  input  logic [4:0]  init_fstyle_i,
  input  logic [7:0]  init_fcolor_i,
  input  logic [11:0] vram_w_m1_i,
  input  logic [11:0] vram_h_m1_i,

  input  logic        attr_wr_en_i,
  input  logic [7:0]  attr_op_i,
  input  logic [15:0] attr_v0_i,
  input  logic [15:0] attr_v1_i,
  input  logic [15:0] attr_v2_i,
  input  logic [15:0] attr_v3_i,
  input  logic [15:0] attr_v4_i,

  // Per-handle 16x16 user fill pattern (vsf_udpat)
  input  logic        udpat_wr_en_i,
  input  logic [3:0]  udpat_row_i,
  input  logic [15:0] udpat_data_i,
  input  logic [3:0]  udpat_rd_row_i,
  output logic [15:0] udpat_rd_data_o,

  // Shared 16-entry AES Window Scissor List
  input  logic        scissor_clear_i,
  input  logic        scissor_add_i,
  input  logic [11:0] scissor_x0_i,
  input  logic [11:0] scissor_y0_i,
  input  logic [11:0] scissor_x1_i,
  input  logic [11:0] scissor_y1_i,
  input  logic [15:0] sc_px_i,
  input  logic [15:0] sc_py_i,
  output logic        sc_allow_o,
  output logic [4:0]  scissor_cnt_o,

  // Current active workstation attribute outputs
  output logic        ctx_active_o,
  output logic [1:0]  ctx_coord_mode_o,
  output logic [2:0]  ctx_wr_mode_o,
  output logic [2:0]  ctx_line_type_o,
  output logic [15:0] ctx_line_udsty_o,
  output logic [7:0]  ctx_line_width_o,
  output logic [7:0]  ctx_line_color_o,
  output logic [1:0]  ctx_line_beg_o,
  output logic [1:0]  ctx_line_end_o,
  output logic [2:0]  ctx_marker_type_o,
  output logic [7:0]  ctx_marker_height_o,
  output logic [7:0]  ctx_marker_color_o,
  output logic [2:0]  ctx_fill_interior_o,
  output logic [4:0]  ctx_fill_style_o,
  output logic [7:0]  ctx_fill_color_o,
  output logic        ctx_fill_perimeter_o,
  output logic [3:0]  ctx_text_font_o,
  output logic [7:0]  ctx_text_color_o,
  output logic [7:0]  ctx_text_height_o,
  output logic [1:0]  ctx_text_rot_o,
  output logic [1:0]  ctx_text_halign_o,
  output logic [2:0]  ctx_text_valign_o,
  output logic [5:0]  ctx_text_effects_o,
  output logic        ctx_clip_en_o,
  output logic [11:0] ctx_clip_x0_o,
  output logic [11:0] ctx_clip_y0_o,
  output logic [11:0] ctx_clip_x1_o,
  output logic [11:0] ctx_clip_y1_o
);
  // 16 Virtual Workstation Context Register Arrays
  logic        r_active      [0:15];
  logic [1:0]  r_coord_mode  [0:15];
  logic [2:0]  r_wr_mode     [0:15];
  logic [2:0]  r_line_type   [0:15];
  logic [15:0] r_line_udsty  [0:15];
  logic [7:0]  r_line_width  [0:15];
  logic [7:0]  r_line_color  [0:15];
  logic [1:0]  r_line_beg    [0:15];
  logic [1:0]  r_line_end    [0:15];
  logic [2:0]  r_marker_type [0:15];
  logic [7:0]  r_marker_h    [0:15];
  logic [7:0]  r_marker_col  [0:15];
  logic [2:0]  r_fill_int    [0:15];
  logic [4:0]  r_fill_style  [0:15];
  logic [7:0]  r_fill_color  [0:15];
  logic        r_fill_perim  [0:15];
  logic [3:0]  r_text_font   [0:15];
  logic [7:0]  r_text_color  [0:15];
  logic [7:0]  r_text_height [0:15];
  logic [1:0]  r_text_rot    [0:15];
  logic [1:0]  r_text_halign [0:15];
  logic [2:0]  r_text_valign [0:15];
  logic [5:0]  r_text_fx     [0:15];
  logic        r_clip_en     [0:15];
  logic [11:0] r_clip_x0     [0:15];
  logic [11:0] r_clip_y0     [0:15];
  logic [11:0] r_clip_x1     [0:15];
  logic [11:0] r_clip_y1     [0:15];

  // 256 x 16-bit User Fill Pattern SRAM (16 handles x 16 rows)
  logic [15:0] udpat_mem [0:255];

  // 16-Entry AES Window Scissor List
  logic [4:0]  sc_cnt;
  logic [11:0] sc_x0 [0:15];
  logic [11:0] sc_y0 [0:15];
  logic [11:0] sc_x1 [0:15];
  logic [11:0] sc_y1 [0:15];

  integer i;

  // Clip helper wires for sorting x0<=x1, y0<=y1
  logic [11:0] cx0_s, cy0_s, cx1_s, cy1_s;
  always_comb begin
    cx0_s = ($signed(attr_v1_i) <= $signed(attr_v3_i))
            ? (($signed(attr_v1_i) < 0) ? 12'd0 : attr_v1_i[11:0])
            : (($signed(attr_v3_i) < 0) ? 12'd0 : attr_v3_i[11:0]);
    cx1_s = ($signed(attr_v1_i) <= $signed(attr_v3_i))
            ? (($signed(attr_v3_i) < 0) ? 12'd0 : attr_v3_i[11:0])
            : (($signed(attr_v1_i) < 0) ? 12'd0 : attr_v1_i[11:0]);
    cy0_s = ($signed(attr_v2_i) <= $signed(attr_v4_i))
            ? (($signed(attr_v2_i) < 0) ? 12'd0 : attr_v2_i[11:0])
            : (($signed(attr_v4_i) < 0) ? 12'd0 : attr_v4_i[11:0]);
    cy1_s = ($signed(attr_v2_i) <= $signed(attr_v4_i))
            ? (($signed(attr_v4_i) < 0) ? 12'd0 : attr_v4_i[11:0])
            : (($signed(attr_v2_i) < 0) ? 12'd0 : attr_v2_i[11:0]);
  end

  initial begin : init_udpat
    integer ui;
    for (ui = 0; ui < 256; ui = ui + 1) begin
      udpat_mem[ui] = 16'hAA55;
    end
  end

  // Synchronous 256x16 User Fill Pattern SRAM (infers 1 DP16KD BRAM; sampled in ST_PAT_WAIT)
  always_ff @(posedge clk_i) begin
    if (udpat_wr_en_i) begin
      udpat_mem[{wr_handle_i, udpat_row_i}] <= udpat_data_i;
    end
    udpat_rd_data_o <= udpat_mem[{rd_handle_i, udpat_rd_row_i}];
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      sc_cnt <= 5'd0;
      for (i = 0; i < 16; i = i + 1) begin
        r_active[i]      <= (i == 0);
        r_coord_mode[i]  <= 2'd2; // RC default
        r_wr_mode[i]     <= gem_gpu_pkg::WR_REPLACE;
        r_line_type[i]   <= 3'd1;
        r_line_udsty[i]  <= 16'hFFFF;
        r_line_width[i]  <= 8'd1;
        r_line_color[i]  <= 8'd1;
        r_line_beg[i]    <= gem_gpu_pkg::LE_SQUARED;
        r_line_end[i]    <= gem_gpu_pkg::LE_SQUARED;
        r_marker_type[i] <= 3'd3; // Asterisk default
        r_marker_h[i]    <= 8'd8;
        r_marker_col[i]  <= 8'd1;
        r_fill_int[i]    <= gem_gpu_pkg::FIS_SOLID;
        r_fill_style[i]  <= 5'd1;
        r_fill_color[i]  <= 8'd1;
        r_fill_perim[i]  <= 1'b1;
        r_text_font[i]   <= 4'd1;
        r_text_color[i]  <= 8'd1;
        r_text_height[i] <= 8'd8;
        r_text_rot[i]    <= 2'd0;
        r_text_halign[i] <= 2'd0;
        r_text_valign[i] <= 3'd0;
        r_text_fx[i]     <= 6'd0;
        r_clip_en[i]     <= 1'b0;
        r_clip_x0[i]     <= 12'd0;
        r_clip_y0[i]     <= 12'd0;
        r_clip_x1[i]     <= 12'd639;
        r_clip_y1[i]     <= 12'd479;
        sc_x0[i]         <= 12'd0;
        sc_y0[i]         <= 12'd0;
        sc_x1[i]         <= 12'd0;
        sc_y1[i]         <= 12'd0;
      end
    end else begin
      if (wk_init_en_i) begin
        r_active[wr_handle_i]      <= 1'b1;
        r_coord_mode[wr_handle_i]  <= (init_coord_mode_i == 2'd0) ? 2'd0 : 2'd2;
        r_wr_mode[wr_handle_i]     <= gem_gpu_pkg::WR_REPLACE;
        r_line_type[wr_handle_i]   <= (init_ltype_i >= 3'd1) ? init_ltype_i : 3'd1;
        r_line_udsty[wr_handle_i]  <= 16'hFFFF;
        r_line_width[wr_handle_i]  <= 8'd1;
        r_line_color[wr_handle_i]  <= init_lcolor_i;
        r_line_beg[wr_handle_i]    <= gem_gpu_pkg::LE_SQUARED;
        r_line_end[wr_handle_i]    <= gem_gpu_pkg::LE_SQUARED;
        r_marker_type[wr_handle_i] <= (init_mtype_i >= 3'd1 && init_mtype_i <= 3'd6) ? init_mtype_i : 3'd3;
        r_marker_h[wr_handle_i]    <= 8'd8;
        r_marker_col[wr_handle_i]  <= init_mcolor_i;
        r_fill_int[wr_handle_i]    <= (init_finterior_i <= 3'd4) ? init_finterior_i : gem_gpu_pkg::FIS_SOLID;
        r_fill_style[wr_handle_i]  <= (init_fstyle_i >= 5'd1) ? init_fstyle_i : 5'd1;
        r_fill_color[wr_handle_i]  <= init_fcolor_i;
        r_fill_perim[wr_handle_i]  <= 1'b1;
        r_text_font[wr_handle_i]   <= (init_tfont_i >= 4'd1) ? init_tfont_i : 4'd1;
        r_text_color[wr_handle_i]  <= init_tcolor_i;
        r_text_height[wr_handle_i] <= 8'd8;
        r_text_rot[wr_handle_i]    <= 2'd0;
        r_text_halign[wr_handle_i] <= 2'd0;
        r_text_valign[wr_handle_i] <= 3'd0;
        r_text_fx[wr_handle_i]     <= 6'd0;
        r_clip_en[wr_handle_i]     <= 1'b0;
        r_clip_x0[wr_handle_i]     <= 12'd0;
        r_clip_y0[wr_handle_i]     <= 12'd0;
        r_clip_x1[wr_handle_i]     <= vram_w_m1_i;
        r_clip_y1[wr_handle_i]     <= vram_h_m1_i;
      end else if (attr_wr_en_i) begin
        case (attr_op_i)
          gem_gpu_pkg::OP_CLSWK, gem_gpu_pkg::OP_CLSVWK: r_active[wr_handle_i] <= 1'b0;
          gem_gpu_pkg::OP_VSWR_MODE: begin
            r_wr_mode[wr_handle_i] <= (attr_v0_i >= 16'd1 && attr_v0_i <= 16'd4) ? attr_v0_i[2:0] : gem_gpu_pkg::WR_REPLACE;
          end
          gem_gpu_pkg::OP_VSL_TYPE: begin
            r_line_type[wr_handle_i] <= (attr_v0_i >= 16'd1 && attr_v0_i <= 16'd7) ? attr_v0_i[2:0] : 3'd1;
          end
          gem_gpu_pkg::OP_VSL_UDSTY: r_line_udsty[wr_handle_i] <= attr_v0_i;
          gem_gpu_pkg::OP_VSL_WIDTH: begin
            // GEM enforces odd line width >= 1
            if (attr_v0_i <= 16'd1) r_line_width[wr_handle_i] <= 8'd1;
            else if (attr_v0_i > 16'd41) r_line_width[wr_handle_i] <= 8'd41;
            else r_line_width[wr_handle_i] <= {attr_v0_i[7:1], 1'b1};
          end
          gem_gpu_pkg::OP_VSL_COLOR: r_line_color[wr_handle_i] <= attr_v0_i[7:0];
          gem_gpu_pkg::OP_VSL_ENDS: begin
            r_line_beg[wr_handle_i] <= (attr_v0_i <= 16'd2) ? attr_v0_i[1:0] : gem_gpu_pkg::LE_SQUARED;
            r_line_end[wr_handle_i] <= (attr_v1_i <= 16'd2) ? attr_v1_i[1:0] : gem_gpu_pkg::LE_SQUARED;
          end
          gem_gpu_pkg::OP_VSM_TYPE: begin
            r_marker_type[wr_handle_i] <= (attr_v0_i >= 16'd1 && attr_v0_i <= 16'd6) ? attr_v0_i[2:0] : 3'd3;
          end
          gem_gpu_pkg::OP_VSM_HEIGHT: begin
            r_marker_h[wr_handle_i] <= (attr_v0_i <= 16'd1) ? 8'd1 : ((attr_v0_i > 16'd120) ? 8'd120 : attr_v0_i[7:0]);
          end
          gem_gpu_pkg::OP_VSM_COLOR: r_marker_col[wr_handle_i] <= attr_v0_i[7:0];
          gem_gpu_pkg::OP_VSF_INTERIOR: begin
            r_fill_int[wr_handle_i] <= (attr_v0_i <= 16'd4) ? attr_v0_i[2:0] : gem_gpu_pkg::FIS_HOLLOW;
          end
          gem_gpu_pkg::OP_VSF_STYLE: begin
            r_fill_style[wr_handle_i] <= (attr_v0_i >= 16'd1 && attr_v0_i <= 16'd24) ? attr_v0_i[4:0] : 5'd1;
          end
          gem_gpu_pkg::OP_VSF_COLOR:     r_fill_color[wr_handle_i] <= attr_v0_i[7:0];
          gem_gpu_pkg::OP_VSF_PERIMETER: r_fill_perim[wr_handle_i] <= (attr_v0_i != 16'd0);
          gem_gpu_pkg::OP_VST_FONT:      r_text_font[wr_handle_i]  <= (attr_v0_i >= 16'd1) ? attr_v0_i[3:0] : 4'd1;
          gem_gpu_pkg::OP_VST_COLOR:     r_text_color[wr_handle_i] <= attr_v0_i[7:0];
          gem_gpu_pkg::OP_VST_HEIGHT: begin
            r_text_height[wr_handle_i] <= (attr_v0_i <= 16'd6) ? 8'd8 : ((attr_v0_i > 16'd64) ? 8'd64 : attr_v0_i[7:0]);
          end
          gem_gpu_pkg::OP_VST_ROTATION: begin
            if (attr_v0_i >= 16'd450 && attr_v0_i < 16'd1350)      r_text_rot[wr_handle_i] <= 2'd1;
            else if (attr_v0_i >= 16'd1350 && attr_v0_i < 16'd2250) r_text_rot[wr_handle_i] <= 2'd2;
            else if (attr_v0_i >= 16'd2250 && attr_v0_i < 16'd3150) r_text_rot[wr_handle_i] <= 2'd3;
            else                                                    r_text_rot[wr_handle_i] <= 2'd0;
          end
          gem_gpu_pkg::OP_VST_ALIGNMENT: begin
            r_text_halign[wr_handle_i] <= (attr_v0_i <= 16'd2) ? attr_v0_i[1:0] : 2'd0;
            r_text_valign[wr_handle_i] <= (attr_v1_i <= 16'd5) ? attr_v1_i[2:0] : 3'd0;
          end
          gem_gpu_pkg::OP_VST_EFFECTS: r_text_fx[wr_handle_i] <= attr_v0_i[5:0];
          gem_gpu_pkg::OP_VS_CLIP: begin
            r_clip_en[wr_handle_i] <= (attr_v0_i != 16'd0);
            r_clip_x0[wr_handle_i] <= cx0_s;
            r_clip_y0[wr_handle_i] <= cy0_s;
            r_clip_x1[wr_handle_i] <= cx1_s;
            r_clip_y1[wr_handle_i] <= cy1_s;
          end
          default: ;
        endcase
      end

      if (scissor_clear_i) begin
        sc_cnt <= 5'd0;
      end else if (scissor_add_i && sc_cnt < 5'd16) begin
        sc_x0[sc_cnt[3:0]] <= scissor_x0_i;
        sc_y0[sc_cnt[3:0]] <= scissor_y0_i;
        sc_x1[sc_cnt[3:0]] <= scissor_x1_i;
        sc_y1[sc_cnt[3:0]] <= scissor_y1_i;
        sc_cnt             <= sc_cnt + 5'd1;
      end
    end
  end

  // Combinational readback of active handle context & user pattern
  assign ctx_active_o         = r_active[rd_handle_i];
  assign ctx_coord_mode_o     = r_coord_mode[rd_handle_i];
  assign ctx_wr_mode_o        = r_wr_mode[rd_handle_i];
  assign ctx_line_type_o      = r_line_type[rd_handle_i];
  assign ctx_line_udsty_o     = r_line_udsty[rd_handle_i];
  assign ctx_line_width_o     = r_line_width[rd_handle_i];
  assign ctx_line_color_o     = r_line_color[rd_handle_i];
  assign ctx_line_beg_o       = r_line_beg[rd_handle_i];
  assign ctx_line_end_o       = r_line_end[rd_handle_i];
  assign ctx_marker_type_o    = r_marker_type[rd_handle_i];
  assign ctx_marker_height_o  = r_marker_h[rd_handle_i];
  assign ctx_marker_color_o   = r_marker_col[rd_handle_i];
  assign ctx_fill_interior_o  = r_fill_int[rd_handle_i];
  assign ctx_fill_style_o     = r_fill_style[rd_handle_i];
  assign ctx_fill_color_o     = r_fill_color[rd_handle_i];
  assign ctx_fill_perimeter_o = r_fill_perim[rd_handle_i];
  assign ctx_text_font_o      = r_text_font[rd_handle_i];
  assign ctx_text_color_o     = r_text_color[rd_handle_i];
  assign ctx_text_height_o    = r_text_height[rd_handle_i];
  assign ctx_text_rot_o       = r_text_rot[rd_handle_i];
  assign ctx_text_halign_o    = r_text_halign[rd_handle_i];
  assign ctx_text_valign_o    = r_text_valign[rd_handle_i];
  assign ctx_text_effects_o   = r_text_fx[rd_handle_i];
  assign ctx_clip_en_o        = r_clip_en[rd_handle_i];
  assign ctx_clip_x0_o        = r_clip_x0[rd_handle_i];
  assign ctx_clip_y0_o        = r_clip_y0[rd_handle_i];
  assign ctx_clip_x1_o        = r_clip_x1[rd_handle_i];
  assign ctx_clip_y1_o        = r_clip_y1[rd_handle_i];
  assign scissor_cnt_o        = sc_cnt;

  // Parallel 16-rect AES Window Scissor predicate (0-cycle)
  integer s;
  always_comb begin
    s = 0;
    if (sc_cnt == 5'd0) begin
      sc_allow_o = 1'b1;
    end else begin
      sc_allow_o = 1'b0;
      for (s = 0; s < 16; s = s + 1) begin
        if (s < {27'd0, sc_cnt}) begin
          if ($signed(sc_px_i) >= $signed({4'd0, sc_x0[s]}) &&
              $signed(sc_px_i) <= $signed({4'd0, sc_x1[s]}) &&
              $signed(sc_py_i) >= $signed({4'd0, sc_y0[s]}) &&
              $signed(sc_py_i) <= $signed({4'd0, sc_y1[s]})) begin
            sc_allow_o = 1'b1;
          end
        end
      end
    end
  end

endmodule
