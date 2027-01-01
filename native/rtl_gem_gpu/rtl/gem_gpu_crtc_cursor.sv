// Nuclide Research ||| - GEM-G1 CRTC Scanout, 16x16 HW Mouse Cursor & 256x24 CLUT RAMDAC
// Solves Balma & Fitler (1986) Ch. 6 p. 351 mouse save-under flicker:
//   The 16x16 2-bit MFORM cursor composites strictly at scanout AFTER VRAM read,
//   leaving VRAM pixels untouched underneath the pointer at all times.

module gem_gpu_crtc_cursor (
  input  logic        clk_i,
  input  logic        rst_ni,
  input  logic        crtc_en_i,
  input  logic        lut_en_i,
  input  logic [11:0] vram_w_i,
  input  logic [11:0] vram_h_i,

  // CLUT RAMDAC programming (vs_color / MMIO)
  input  logic        clut_wr_en_i,
  input  logic [7:0]  clut_wr_vdi_idx_i,
  input  logic [23:0] clut_wr_rgb888_i,

  // Hardware Cursor control (vsc_form / v_show_c / v_hide_c / cursor_pos)
  input  logic        cur_pos_wr_i,
  input  logic [11:0] cur_x_i,
  input  logic [11:0] cur_y_i,
  input  logic        cur_show_i,
  input  logic        cur_hide_i,
  input  logic        cur_show_force_i,
  input  logic        cur_meta_wr_i,
  input  logic [3:0]  cur_hot_x_i,
  input  logic [3:0]  cur_hot_y_i,
  input  logic [7:0]  cur_fg_vdi_i,
  input  logic [7:0]  cur_bg_vdi_i,
  input  logic        cur_row_wr_i,
  input  logic [3:0]  cur_row_idx_i,
  input  logic [15:0] cur_row_mask_i,
  input  logic [15:0] cur_row_data_i,

  // Scanout pixel lookup (external or CRTC-driven)
  input  logic [11:0] scan_x_i,
  input  logic [11:0] scan_y_i,
  input  logic [7:0]  scan_vram_px_i,
  output logic [23:0] scan_rgb_o,
  output logic        scan_cursor_hit_o,

  // Cursor status readout
  output logic [11:0] cur_x_o,
  output logic [11:0] cur_y_o,
  output logic        cur_visible_o,
  output logic [7:0]  cur_hide_depth_o,

  // CRTC 640x480@60Hz VGA timing signals
  output logic [11:0] crtc_x_o,
  output logic [11:0] crtc_y_o,
  output logic        crtc_hsync_o,
  output logic        crtc_vsync_o,
  output logic        crtc_de_o
);
  // 256 x 24-bit CLUT RAMDAC indexed by hardware pixel code
  logic [23:0] clut_ram [0:255];

  // 16x16 2-bit MFORM Hardware Cursor Sprite RAM
  logic [15:0] cur_mask [0:15];
  logic [15:0] cur_data [0:15];
  logic [11:0] r_cur_x;
  logic [11:0] r_cur_y;
  logic [3:0]  r_hot_x;
  logic [3:0]  r_hot_y;
  logic [7:0]  r_cur_fg_px;
  logic [7:0]  r_cur_bg_px;
  logic [7:0]  r_hide_depth; // 0 = visible, >0 = hidden (Balma & Fitler p. 351)

  // CRTC timing counters (standard 800x525 total for 640x480 active)
  logic [11:0] h_cnt;
  logic [11:0] v_cnt;

  function automatic logic [23:0] default_gem_rgb(input logic [3:0] idx);
    begin
      case (idx)
        4'd0:  default_gem_rgb = 24'hFFFFFF; // White
        4'd1:  default_gem_rgb = 24'h000000; // Black
        4'd2:  default_gem_rgb = 24'hFF0000; // Red
        4'd3:  default_gem_rgb = 24'h00FF00; // Green
        4'd4:  default_gem_rgb = 24'h0000FF; // Blue
        4'd5:  default_gem_rgb = 24'h00FFFF; // Cyan
        4'd6:  default_gem_rgb = 24'hFFFF00; // Yellow
        4'd7:  default_gem_rgb = 24'hFF00FF; // Magenta
        4'd8:  default_gem_rgb = 24'hADAAAD; // Light Gray
        4'd9:  default_gem_rgb = 24'h525552; // Dark Gray
        4'd10: default_gem_rgb = 24'hAD0000; // Light Red
        4'd11: default_gem_rgb = 24'h00AA00; // Light Green
        4'd12: default_gem_rgb = 24'h0000AD; // Light Blue
        4'd13: default_gem_rgb = 24'h00AAAD; // Light Cyan
        4'd14: default_gem_rgb = 24'hADAA00; // Light Yellow
        4'd15: default_gem_rgb = 24'hAD00AD; // Light Magenta
        default: default_gem_rgb = 24'hFFFFFF;
      endcase
    end
  endfunction

  integer k;
  logic [7:0] wr_hw_px;
  assign wr_hw_px = gem_gpu_pkg::vdi_idx_to_hw_px(clut_wr_vdi_idx_i, lut_en_i);

  // Power-on CLUT initialization (allows clean FPGA LUTRAM/BRAM inference)
  initial begin : init_clut
    integer ki;
    logic [7:0] iv;
    for (ki = 0; ki < 256; ki = ki + 1) begin
      iv = gem_gpu_pkg::hw_px_to_vdi_idx(ki[7:0], 1'b1);
      clut_ram[ki] = default_gem_rgb(iv[3:0]);
    end
  end

  // Reset-free CLUT RAM write enables clean LUTRAM (TRELLIS_DPR16X4) inference
  always_ff @(posedge clk_i) begin
    if (clut_wr_en_i) begin
      clut_ram[wr_hw_px] <= clut_wr_rgb888_i;
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      // Classic Digital Research GEM 16x16 Arrow Cursor (MFORM)
      cur_mask[0]  <= 16'hC000; cur_data[0]  <= 16'h8000;
      cur_mask[1]  <= 16'hE000; cur_data[1]  <= 16'hC000;
      cur_mask[2]  <= 16'hF000; cur_data[2]  <= 16'hA000;
      cur_mask[3]  <= 16'hF800; cur_data[3]  <= 16'h9000;
      cur_mask[4]  <= 16'hFC00; cur_data[4]  <= 16'h8800;
      cur_mask[5]  <= 16'hFE00; cur_data[5]  <= 16'h8400;
      cur_mask[6]  <= 16'hFF00; cur_data[6]  <= 16'h8200;
      cur_mask[7]  <= 16'hFF80; cur_data[7]  <= 16'h8100;
      cur_mask[8]  <= 16'hFFC0; cur_data[8]  <= 16'h8080;
      cur_mask[9]  <= 16'hFFE0; cur_data[9]  <= 16'h83C0;
      cur_mask[10] <= 16'hFE00; cur_data[10] <= 16'h9200;
      cur_mask[11] <= 16'hEF00; cur_data[11] <= 16'hA900;
      cur_mask[12] <= 16'hCF00; cur_data[12] <= 16'hC900;
      cur_mask[13] <= 16'h8780; cur_data[13] <= 16'h0480;
      cur_mask[14] <= 16'h0780; cur_data[14] <= 16'h0480;
      cur_mask[15] <= 16'h0300; cur_data[15] <= 16'h0300;

      r_cur_x      <= 12'd320;
      r_cur_y      <= 12'd240;
      r_hot_x      <= 4'd0;
      r_hot_y      <= 4'd0;
      r_cur_fg_px  <= 8'h0F; // Black in Table 3.15
      r_cur_bg_px  <= 8'h00; // White in Table 3.15
      r_hide_depth <= 8'd1;  // Hidden on power-up until v_show_c

      h_cnt        <= 12'd0;
      v_cnt        <= 12'd0;
    end else begin
      if (cur_pos_wr_i) begin
        r_cur_x <= cur_x_i;
        r_cur_y <= cur_y_i;
      end
      if (cur_hide_i) begin
        if (r_hide_depth != 8'hFF) r_hide_depth <= r_hide_depth + 8'd1;
      end else if (cur_show_i) begin
        if (cur_show_force_i) r_hide_depth <= 8'd0;
        else if (r_hide_depth > 8'd0) r_hide_depth <= r_hide_depth - 8'd1;
      end
      if (cur_meta_wr_i) begin
        r_hot_x     <= cur_hot_x_i;
        r_hot_y     <= cur_hot_y_i;
        r_cur_fg_px <= gem_gpu_pkg::vdi_idx_to_hw_px(cur_fg_vdi_i, lut_en_i);
        r_cur_bg_px <= gem_gpu_pkg::vdi_idx_to_hw_px(cur_bg_vdi_i, lut_en_i);
      end
      if (cur_row_wr_i) begin
        cur_mask[cur_row_idx_i] <= cur_row_mask_i;
        cur_data[cur_row_idx_i] <= cur_row_data_i;
      end

      if (crtc_en_i) begin
        if (h_cnt >= (vram_w_i + 12'd159)) begin
          h_cnt <= 12'd0;
          if (v_cnt >= (vram_h_i + 12'd44)) v_cnt <= 12'd0;
          else                              v_cnt <= v_cnt + 12'd1;
        end else begin
          h_cnt <= h_cnt + 12'd1;
        end
      end
    end
  end

  // Hardware cursor sprite overlay (combinational at scanout, zero VRAM mutation)
  logic signed [12:0] dx_cur;
  logic signed [12:0] dy_cur;
  logic               in_cur_box;
  logic [3:0]         cx_bit;
  logic [3:0]         cy_row;
  logic               m_bit;
  logic               d_bit;
  logic [7:0]         final_px;

  assign cur_x_o          = r_cur_x;
  assign cur_y_o          = r_cur_y;
  assign cur_hide_depth_o = r_hide_depth;
  assign cur_visible_o    = (r_hide_depth == 8'd0);

  always_comb begin
    dx_cur     = $signed({1'b0, scan_x_i}) - ($signed({1'b0, r_cur_x}) - $signed({9'd0, r_hot_x}));
    dy_cur     = $signed({1'b0, scan_y_i}) - ($signed({1'b0, r_cur_y}) - $signed({9'd0, r_hot_y}));
    in_cur_box = cur_visible_o && (dx_cur >= 13'sd0) && (dx_cur < 13'sd16) &&
                 (dy_cur >= 13'sd0) && (dy_cur < 13'sd16);
    cx_bit     = 4'd15 - dx_cur[3:0];
    cy_row     = dy_cur[3:0];
    m_bit      = in_cur_box ? cur_mask[cy_row][cx_bit] : 1'b0;
    d_bit      = in_cur_box ? cur_data[cy_row][cx_bit] : 1'b0;

    if (d_bit) begin
      final_px          = r_cur_fg_px;
      scan_cursor_hit_o = 1'b1;
    end else if (m_bit) begin
      final_px          = r_cur_bg_px;
      scan_cursor_hit_o = 1'b1;
    end else begin
      final_px          = scan_vram_px_i;
      scan_cursor_hit_o = 1'b0;
    end

    scan_rgb_o = clut_ram[final_px];
  end

  assign crtc_x_o     = h_cnt;
  assign crtc_y_o     = v_cnt;
  assign crtc_de_o    = (h_cnt < vram_w_i) && (v_cnt < vram_h_i);
  assign crtc_hsync_o = !((h_cnt >= (vram_w_i + 12'd16)) && (h_cnt < (vram_w_i + 12'd112)));
  assign crtc_vsync_o = !((v_cnt >= (vram_h_i + 12'd10)) && (v_cnt < (vram_h_i + 12'd12)));

endmodule
