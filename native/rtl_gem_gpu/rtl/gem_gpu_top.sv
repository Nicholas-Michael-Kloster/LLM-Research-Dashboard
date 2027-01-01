// Nuclide Research ||| - GEM-G1 Hardware VDI GPU Top-Level Silicon (gem_gpu_top.sv)
// Complete synthesizable Balma & Fitler (1986) Digital Research GEM VDI GPU:
//   1. gem_gpu_cmd_fifo    (64x64b ring FIFO + 8086 LE / 68000 BE endian bridge)
//   2. gem_gpu_ctx_sram    (16 Virtual Workstations + 16x16 udpat + 16-rect AES scissor)
//   3. gem_gpu_xform_clip  (Fixed-point NDC->RC + aspect scaler + always-on VRAM guard)
//   4. gem_gpu_roms        (Bit-exact mirror of gem_vdi_tables.h: Sin Q1.15, 24 Pat, 12 Hatch, 8x8/8x16 Font)
//   5. gem_gpu_rop_blitter (16-ROP ALU + 4-Mode Mono + 4-Dir Overlap + 16x8 Transpose DMA + Span Filler)
//   6. gem_gpu_line_poly   (Stippled/Wide Bresenham + 6 Polymarkers + 64-Vtx AET Complex Polygon)
//   7. gem_gpu_gdp_curve   (Midpoint Circle/Ellipse/RBox/RFBox + Q1.15 Arc/PieSlice/EllArc/EllPie)
//   8. gem_gpu_text_fx     (8x8/8x16 Font + Alignment + 0/90/180/270 Rot + 6-Effect ALU + v_justified)
//   9. gem_gpu_crtc_cursor (CRTC Timing + 16x16 HW Mouse Cursor Overlay + 256x24 CLUT RAMDAC)
//  10. Built-in .GEM v400 Binary Metafile Hardware Display-List DMA Reader (OP_GPU_EXEC_META)
//
// Hard-locked Constitutional Invariants:
//   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
//   wet_lab_validation_required=1, sentience_claimed=0,
//   zoe_clone_claimed=0, l5_agi_qualified=0 (mask = 0x09).

module gem_gpu_top #(
  parameter int DEFAULT_VRAM_W = 640,
  parameter int DEFAULT_VRAM_H = 480
) (
  input  logic        clk_i,
  input  logic        rst_ni,

  // 32-bit BAR0 / MMIO Slave Bus
  input  logic        mmio_valid_i,
  input  logic        mmio_we_i,
  input  logic [11:0] mmio_addr_i,
  input  logic [31:0] mmio_wdata_i,
  output logic [31:0] mmio_rdata_o,
  output logic        mmio_ready_o,

  // High-speed 64-bit Command Ring Push Port (8 words = 64B cache-line slot)
  input  logic        cmd_valid_i,
  input  logic [63:0] cmd_word_i,
  output logic        cmd_ready_o,
  input  logic        host_big_endian_i,

  // Unified External VRAM Master Bus (4 MiB byte-addressable: visible FB + offscreen MFDB/Metafile)
  output logic        vram_req_o,
  output logic        vram_we_o,
  output logic [21:0] vram_addr_o,
  output logic [7:0]  vram_wdata_o,
  input  logic [7:0]  vram_rdata_i,
  input  logic        vram_ack_i,

  // CRTC / Hardware Cursor / 24-bit CLUT RAMDAC Scanout Port
  input  logic [11:0] scan_x_i,
  input  logic [11:0] scan_y_i,
  input  logic [7:0]  scan_vram_px_i,
  output logic [23:0] scan_rgb_o,
  output logic        scan_cursor_hit_o,
  output logic [11:0] crtc_x_o,
  output logic [11:0] crtc_y_o,
  output logic        crtc_hsync_o,
  output logic        crtc_vsync_o,
  output logic        crtc_de_o,

  // Live Status, IRQ & Silicon Telemetry Counters
  output logic        busy_o,
  output logic        irq_o,
  output logic [6:0]  fifo_level_o,
  output logic [31:0] perf_cycles_o,
  output logic [31:0] perf_cmds_o,
  output logic [31:0] perf_pixels_o,
  output logic [31:0] perf_spans_o,
  output logic [31:0] perf_clips_o,
  output logic [31:0] perf_blits_o,
  output logic [7:0]  constitutional_mask_o
);
  // =========================================================================
  // Global Control Registers & Telemetry Counters
  // =========================================================================
  logic [11:0] reg_vram_w;
  logic [11:0] reg_vram_h;
  logic [11:0] reg_aspect_q8;  // 256 = 1:1 square pixels
  logic [7:0]  reg_plane_mask; // 0x0F (4-plane Table 3.15) or 0xFF (8-plane)
  logic        reg_lut_en;
  logic        reg_crtc_en;
  logic        reg_big_endian;
  logic        reg_irq_en;
  logic        reg_irq_pend;
  logic [31:0] reg_cmd_lo;
  logic        mmio_push_en;
  logic [63:0] mmio_push_word;
  logic [31:0] reg_last_pixel;

  logic [31:0] cnt_cycles;
  logic [31:0] cnt_cmds;
  logic [31:0] cnt_pixels;
  logic [31:0] cnt_spans;
  logic [31:0] cnt_clips;
  logic [31:0] cnt_blits;

  assign constitutional_mask_o = gem_gpu_pkg::GEM_GPU_CONSTITUTIONAL_MASK;
  assign perf_cycles_o         = cnt_cycles;
  assign perf_cmds_o           = cnt_cmds;
  assign perf_pixels_o         = cnt_pixels;
  assign perf_spans_o          = cnt_spans;
  assign perf_clips_o          = cnt_clips;
  assign perf_blits_o          = cnt_blits;
  assign irq_o                 = reg_irq_pend & reg_irq_en;

  // =========================================================================
  // 1. Command FIFO (64 x 64-bit words = 8 full 64B slots)
  // =========================================================================
  logic        fifo_wr_en;
  logic [63:0] fifo_wr_data;
  logic        fifo_full;
  logic        fifo_rd_en;
  logic [63:0] fifo_rd_data;
  logic        fifo_empty;
  logic [6:0]  fifo_level;
  logic        fifo_flush;

  assign fifo_wr_en   = cmd_valid_i || mmio_push_en;
  assign fifo_wr_data = cmd_valid_i ? cmd_word_i : mmio_push_word;
  assign fifo_rd_en   = (dstate == DS_POP_SLOT);
  assign cmd_ready_o  = !fifo_full;
  assign fifo_level_o = fifo_level;

  gem_gpu_cmd_fifo #(.DEPTH(64)) u_cmd_fifo (
    .clk_i             (clk_i),
    .rst_ni            (rst_ni),
    .flush_i           (fifo_flush),
    .host_big_endian_i (host_big_endian_i | reg_big_endian),
    .wr_en_i           (fifo_wr_en),
    .wr_data_i         (fifo_wr_data),
    .full_o            (fifo_full),
    .rd_en_i           (fifo_rd_en),
    .rd_data_o         (fifo_rd_data),
    .empty_o           (fifo_empty),
    .level_o           (fifo_level)
  );

  // =========================================================================
  // 2. Virtual Workstation Context SRAM (16 handles + 16-rect AES Scissor)
  // =========================================================================
  logic [3:0]  cur_handle;
  logic        wk_init_en;
  logic [1:0]  init_coord_mode;
  logic [2:0]  init_ltype;
  logic [7:0]  init_lcolor;
  logic [2:0]  init_mtype;
  logic [7:0]  init_mcolor;
  logic [3:0]  init_tfont;
  logic [7:0]  init_tcolor;
  logic [2:0]  init_finterior;
  logic [4:0]  init_fstyle;
  logic [7:0]  init_fcolor;

  logic        attr_wr_en;
  logic [7:0]  attr_op;
  logic [15:0] attr_v0, attr_v1, attr_v2, attr_v3, attr_v4;

  logic        udpat_wr_en;
  logic [3:0]  udpat_wr_row;
  logic [15:0] udpat_wr_data;
  logic [3:0]  udpat_rd_row;
  logic [15:0] udpat_rd_data;

  logic        scissor_clear;
  logic        scissor_add;
  logic [11:0] scissor_x0, scissor_y0, scissor_x1, scissor_y1;
  logic [15:0] clip_px, clip_py;
  logic        sc_allow;
  logic [4:0]  scissor_cnt;

  logic        ctx_active;
  logic [1:0]  ctx_coord_mode;
  logic [2:0]  ctx_wr_mode;
  logic [2:0]  ctx_line_type;
  logic [15:0] ctx_line_udsty;
  logic [7:0]  ctx_line_width;
  logic [7:0]  ctx_line_color;
  logic [1:0]  ctx_line_beg;
  logic [1:0]  ctx_line_end;
  logic [2:0]  ctx_marker_type;
  logic [7:0]  ctx_marker_height;
  logic [7:0]  ctx_marker_color;
  logic [2:0]  ctx_fill_interior;
  logic [4:0]  ctx_fill_style;
  logic [7:0]  ctx_fill_color;
  logic        ctx_fill_perimeter;
  logic [3:0]  ctx_text_font;
  logic [7:0]  ctx_text_color;
  logic [7:0]  ctx_text_height;
  logic [1:0]  ctx_text_rot;
  logic [1:0]  ctx_text_halign;
  logic [2:0]  ctx_text_valign;
  logic [5:0]  ctx_text_effects;
  logic        ctx_clip_en;
  logic [11:0] ctx_clip_x0, ctx_clip_y0, ctx_clip_x1, ctx_clip_y1;

  gem_gpu_ctx_sram u_ctx_sram (
    .clk_i                (clk_i),
    .rst_ni               (rst_ni),
    .rd_handle_i          (cur_handle),
    .wk_init_en_i         (wk_init_en),
    .wr_handle_i          (cur_handle),
    .init_coord_mode_i    (init_coord_mode),
    .init_ltype_i         (init_ltype),
    .init_lcolor_i        (init_lcolor),
    .init_mtype_i         (init_mtype),
    .init_mcolor_i        (init_mcolor),
    .init_tfont_i         (init_tfont),
    .init_tcolor_i        (init_tcolor),
    .init_finterior_i     (init_finterior),
    .init_fstyle_i        (init_fstyle),
    .init_fcolor_i        (init_fcolor),
    .vram_w_m1_i          (reg_vram_w - 12'd1),
    .vram_h_m1_i          (reg_vram_h - 12'd1),
    .attr_wr_en_i         (attr_wr_en),
    .attr_op_i            (attr_op),
    .attr_v0_i            (attr_v0),
    .attr_v1_i            (attr_v1),
    .attr_v2_i            (attr_v2),
    .attr_v3_i            (attr_v3),
    .attr_v4_i            (attr_v4),
    .udpat_wr_en_i        (udpat_wr_en),
    .udpat_row_i          (udpat_wr_row),
    .udpat_data_i         (udpat_wr_data),
    .udpat_rd_row_i       (udpat_rd_row),
    .udpat_rd_data_o      (udpat_rd_data),
    .scissor_clear_i      (scissor_clear),
    .scissor_add_i        (scissor_add),
    .scissor_x0_i         (scissor_x0),
    .scissor_y0_i         (scissor_y0),
    .scissor_x1_i         (scissor_x1),
    .scissor_y1_i         (scissor_y1),
    .sc_px_i              (clip_px),
    .sc_py_i              (clip_py),
    .sc_allow_o           (sc_allow),
    .scissor_cnt_o        (scissor_cnt),
    .ctx_active_o         (ctx_active),
    .ctx_coord_mode_o     (ctx_coord_mode),
    .ctx_wr_mode_o        (ctx_wr_mode),
    .ctx_line_type_o      (ctx_line_type),
    .ctx_line_udsty_o     (ctx_line_udsty),
    .ctx_line_width_o     (ctx_line_width),
    .ctx_line_color_o     (ctx_line_color),
    .ctx_line_beg_o       (ctx_line_beg),
    .ctx_line_end_o       (ctx_line_end),
    .ctx_marker_type_o    (ctx_marker_type),
    .ctx_marker_height_o  (ctx_marker_height),
    .ctx_marker_color_o   (ctx_marker_color),
    .ctx_fill_interior_o  (ctx_fill_interior),
    .ctx_fill_style_o     (ctx_fill_style),
    .ctx_fill_color_o     (ctx_fill_color),
    .ctx_fill_perimeter_o (ctx_fill_perimeter),
    .ctx_text_font_o      (ctx_text_font),
    .ctx_text_color_o     (ctx_text_color),
    .ctx_text_height_o    (ctx_text_height),
    .ctx_text_rot_o       (ctx_text_rot),
    .ctx_text_halign_o    (ctx_text_halign),
    .ctx_text_valign_o    (ctx_text_valign),
    .ctx_text_effects_o   (ctx_text_effects),
    .ctx_clip_en_o        (ctx_clip_en),
    .ctx_clip_x0_o        (ctx_clip_x0),
    .ctx_clip_y0_o        (ctx_clip_y0),
    .ctx_clip_x1_o        (ctx_clip_x1),
    .ctx_clip_y1_o        (ctx_clip_y1)
  );

  // =========================================================================
  // 3. Fixed-Point NDC->RC Transform & Always-On Hardware Bounds Guard
  // =========================================================================
  logic [15:0] xform_in_x, xform_in_y, xform_in_xrad;
  logic [15:0] xform_out_x, xform_out_y, xform_out_yrad;
  logic        xform_in_vram, xform_pixel_allow, xform_clip_reject;

  gem_gpu_xform_clip u_xform_clip (
    .coord_mode_i  (ctx_coord_mode),
    .vram_w_i      (reg_vram_w),
    .vram_h_i      (reg_vram_h),
    .aspect_q8_i   (reg_aspect_q8),
    .in_x_i        (xform_in_x),
    .in_y_i        (xform_in_y),
    .in_xrad_i     (xform_in_xrad),
    .out_x_o       (xform_out_x),
    .out_y_o       (xform_out_y),
    .out_yrad_o    (xform_out_yrad),
    .px_i          (clip_px),
    .py_i          (clip_py),
    .clip_en_i     (ctx_clip_en),
    .clip_x0_i     (ctx_clip_x0),
    .clip_y0_i     (ctx_clip_y0),
    .clip_x1_i     (ctx_clip_x1),
    .clip_y1_i     (ctx_clip_y1),
    .sc_allow_i    (sc_allow),
    .in_vram_o     (xform_in_vram),
    .pixel_allow_o (xform_pixel_allow),
    .clip_reject_o (xform_clip_reject)
  );

  // =========================================================================
  // 4. Bit-Exact ROM Bank (Sin Q1.15, 24 Pat, 12 Hatch, 6 Line, 8x8/8x16 Font)
  // =========================================================================
  logic [9:0]  sin_addr;
  logic [15:0] sin_data;
  logic [4:0]  pat_style;
  logic [3:0]  pat_row;
  logic [15:0] pat_data;
  logic [3:0]  hatch_style;
  logic [3:0]  hatch_row;
  logic [15:0] hatch_data;
  logic [15:0] line_style_mask;
  logic [6:0]  f8_glyph, f16_glyph;
  logic [2:0]  f8_row;
  logic [3:0]  f16_row;
  logic [7:0]  f8_data, f16_data;
  logic [23:0] def_rgb_unused;

  gem_gpu_roms u_roms (
    .clk_i         (clk_i),
    .sin_addr_i    (sin_addr),
    .sin_data_o    (sin_data),
    .pat_style_i   (pat_style),
    .pat_row_i     (pat_row),
    .pat_data_o    (pat_data),
    .hatch_style_i (hatch_style),
    .hatch_row_i   (hatch_row),
    .hatch_data_o  (hatch_data),
    .line_style_i  ((ctx_line_type >= 3'd1 && ctx_line_type <= 3'd6) ? (ctx_line_type - 3'd1) : 3'd0),
    .line_mask_o   (line_style_mask),
    .f8_glyph_i    (f8_glyph),
    .f8_row_i      (f8_row),
    .f8_data_o     (f8_data),
    .f16_glyph_i   (f16_glyph),
    .f16_row_i     (f16_row),
    .f16_data_o    (f16_data),
    .def_col_idx_i (4'd0),
    .def_rgb888_o  (def_rgb_unused)
  );

  logic [15:0] active_line_mask;
  assign active_line_mask = (ctx_line_type == 3'd7) ? ctx_line_udsty : line_style_mask;

  // =========================================================================
  // 5-8. Sub-Engine Interconnect & Blitter Arbiter
  // =========================================================================
  // Direct blitter job signals from Top Dispatcher
  logic        top_blit_start;
  logic [2:0]  top_blit_mode;
  logic [3:0]  top_blit_rop;
  logic [2:0]  top_blit_wr_mode;
  logic [2:0]  top_blit_fill_int;
  logic [4:0]  top_blit_fill_st;
  logic        top_blit_perim;
  logic        top_blit_solid_ov;
  logic [7:0]  top_blit_fg;
  logic [7:0]  top_blit_bg;
  logic [15:0] top_blit_x0, top_blit_y0, top_blit_x1, top_blit_y1;
  logic [15:0] top_blit_dx0, top_blit_dy0;
  logic [21:0] top_blit_sbase, top_blit_dbase;
  logic [11:0] top_blit_sstride, top_blit_dstride;
  logic [15:0] top_blit_tiles;
  logic [3:0]  top_blit_planes;
  logic        top_blit_tdir;

  // Line/Poly engine signals
  logic        top_lp_vtx_wr;
  logic [5:0]  top_lp_vtx_idx;
  logic [15:0] top_lp_vtx_x, top_lp_vtx_y;
  logic        top_lp_start;
  logic [1:0]  top_lp_kind;
  logic [6:0]  top_lp_cnt;
  logic        lp_busy;
  logic        lp_emit_start, lp_emit_span, lp_emit_solid;
  logic [15:0] lp_emit_x0, lp_emit_y0, lp_emit_x1;
  logic [7:0]  lp_emit_col;

  // GDP Curve engine signals
  logic        top_gdp_start;
  logic [7:0]  top_gdp_sub;
  logic [15:0] top_gdp_xc, top_gdp_yc, top_gdp_xr, top_gdp_yr, top_gdp_sang, top_gdp_eang;
  logic        gdp_busy;
  logic        gdp_emit_start, gdp_emit_span, gdp_emit_solid;
  logic [15:0] gdp_emit_x0, gdp_emit_y0, gdp_emit_x1;
  logic [7:0]  gdp_emit_col;
  logic        gdp_poly_vtx_wr;
  logic [5:0]  gdp_poly_vtx_idx;
  logic [15:0] gdp_poly_vtx_x, gdp_poly_vtx_y;
  logic        gdp_poly_start;
  logic [1:0]  gdp_poly_kind;
  logic [6:0]  gdp_poly_cnt;

  // Text FX engine signals
  logic        top_txt_chr_wr;
  logic [5:0]  top_txt_chr_idx;
  logic [7:0]  top_txt_chr_data;
  logic        top_txt_start;
  logic        top_txt_just;
  logic [6:0]  top_txt_len;
  logic [15:0] top_txt_bx, top_txt_by, top_txt_jpx;
  logic        top_txt_jw, top_txt_jc;
  logic        txt_busy;
  logic        txt_emit_start;
  logic [15:0] txt_emit_x, txt_emit_y;
  logic [7:0]  txt_emit_col;

  // Blitter muxed inputs (only one engine runs at a time!)
  logic        blt_start;
  logic        blt_busy;
  logic [2:0]  blt_mode;
  logic [3:0]  blt_rop;
  logic [2:0]  blt_wr_mode;
  logic [2:0]  blt_fill_int;
  logic [4:0]  blt_fill_st;
  logic        blt_perim;
  logic        blt_solid_ov;
  logic [7:0]  blt_fg, blt_bg;
  logic [15:0] blt_x0, blt_y0, blt_x1, blt_y1, blt_dx0, blt_dy0;
  logic [21:0] blt_sbase, blt_dbase;
  logic [11:0] blt_sstride, blt_dstride;
  logic [15:0] blt_tiles;
  logic [3:0]  blt_planes;
  logic        blt_tdir;

  logic        blt_vram_req, blt_vram_we;
  logic [21:0] blt_vram_addr;
  logic [7:0]  blt_vram_wdata;
  logic        blt_px_written, blt_span_done, blt_clip_rej, blt_blit_done;

  always_comb begin
    blt_start    = top_blit_start;
    blt_mode     = top_blit_mode;
    blt_rop      = top_blit_rop;
    blt_wr_mode  = top_blit_wr_mode;
    blt_fill_int = top_blit_fill_int;
    blt_fill_st  = top_blit_fill_st;
    blt_perim    = top_blit_perim;
    blt_solid_ov = top_blit_solid_ov;
    blt_fg       = top_blit_fg;
    blt_bg       = top_blit_bg;
    blt_x0       = top_blit_x0;
    blt_y0       = top_blit_y0;
    blt_x1       = top_blit_x1;
    blt_y1       = top_blit_y1;
    blt_dx0      = top_blit_dx0;
    blt_dy0      = top_blit_dy0;
    blt_sbase    = top_blit_sbase;
    blt_dbase    = top_blit_dbase;
    blt_sstride  = top_blit_sstride;
    blt_dstride  = top_blit_dstride;
    blt_tiles    = top_blit_tiles;
    blt_planes   = top_blit_planes;
    blt_tdir     = top_blit_tdir;

    if (lp_emit_start) begin
      blt_start    = 1'b1;
      blt_mode     = lp_emit_span ? 3'd1 : 3'd0;
      blt_wr_mode  = ctx_wr_mode;
      blt_fill_int = ctx_fill_interior;
      blt_fill_st  = ctx_fill_style;
      blt_perim    = 1'b0;
      blt_solid_ov = lp_emit_solid;
      blt_fg       = lp_emit_col;
      blt_bg       = 8'd0;
      blt_x0       = lp_emit_x0;
      blt_y0       = lp_emit_y0;
      blt_x1       = lp_emit_x1;
      blt_y1       = lp_emit_y0;
      blt_dbase    = 22'd0;
      blt_dstride  = reg_vram_w;
    end else if (gdp_emit_start) begin
      blt_start    = 1'b1;
      blt_mode     = gdp_emit_span ? 3'd1 : 3'd0;
      blt_wr_mode  = ctx_wr_mode;
      blt_fill_int = ctx_fill_interior;
      blt_fill_st  = ctx_fill_style;
      blt_perim    = 1'b0;
      blt_solid_ov = gdp_emit_solid;
      blt_fg       = gdp_emit_col;
      blt_bg       = 8'd0;
      blt_x0       = gdp_emit_x0;
      blt_y0       = gdp_emit_y0;
      blt_x1       = gdp_emit_x1;
      blt_y1       = gdp_emit_y0;
      blt_dbase    = 22'd0;
      blt_dstride  = reg_vram_w;
    end else if (txt_emit_start) begin
      blt_start    = 1'b1;
      blt_mode     = 3'd0;
      blt_wr_mode  = ctx_wr_mode;
      blt_fill_int = gem_gpu_pkg::FIS_SOLID;
      blt_fill_st  = 5'd1;
      blt_perim    = 1'b0;
      blt_solid_ov = 1'b1;
      blt_fg       = txt_emit_col;
      blt_bg       = 8'd0;
      blt_x0       = txt_emit_x;
      blt_y0       = txt_emit_y;
      blt_x1       = txt_emit_x;
      blt_y1       = txt_emit_y;
      blt_dbase    = 22'd0;
      blt_dstride  = reg_vram_w;
    end
  end

  // Top DMA read port (for v_get_pixel, aux VRAM vertex/string fetch, & .GEM Metafile DMA)
  logic        dma_vram_req;
  logic [21:0] dma_vram_addr;

  assign vram_req_o   = dma_vram_req ? 1'b1 : blt_vram_req;
  assign vram_we_o    = dma_vram_req ? 1'b0 : blt_vram_we;
  assign vram_addr_o  = dma_vram_req ? dma_vram_addr : blt_vram_addr;
  assign vram_wdata_o = blt_vram_wdata;

  gem_gpu_rop_blitter u_blitter (
    .clk_i            (clk_i),
    .rst_ni           (rst_ni),
    .vram_w_i         (reg_vram_w),
    .vram_h_i         (reg_vram_h),
    .plane_mask_i     (reg_plane_mask),
    .lut_en_i         (reg_lut_en),
    .start_i          (blt_start),
    .busy_o           (blt_busy),
    .mode_i           (blt_mode),
    .rop_op_i         (blt_rop),
    .wr_mode_i        (blt_wr_mode),
    .fill_interior_i  (blt_fill_int),
    .fill_style_i     (blt_fill_st),
    .draw_perim_i     (blt_perim),
    .solid_override_i (blt_solid_ov),
    .fg_vdi_i         (blt_fg),
    .bg_vdi_i         (blt_bg),
    .x0_i             (blt_x0),
    .y0_i             (blt_y0),
    .x1_i             (blt_x1),
    .y1_i             (blt_y1),
    .dx0_i            (blt_dx0),
    .dy0_i            (blt_dy0),
    .src_base_i       (blt_sbase),
    .src_stride_i     (blt_sstride),
    .dst_base_i       (blt_dbase),
    .dst_stride_i     (blt_dstride),
    .trnfm_tiles_i    (blt_tiles),
    .trnfm_planes_i   (blt_planes),
    .trnfm_dir_i      (blt_tdir),
    .pat_style_o      (pat_style),
    .pat_row_o        (pat_row),
    .pat_data_i       (pat_data),
    .hatch_style_o    (hatch_style),
    .hatch_row_o      (hatch_row),
    .hatch_data_i     (hatch_data),
    .udpat_row_o      (udpat_rd_row),
    .udpat_data_i     (udpat_rd_data),
    .clip_px_o        (clip_px),
    .clip_py_o        (clip_py),
    .clip_allow_i     (xform_pixel_allow),
    .vram_req_o       (blt_vram_req),
    .vram_we_o        (blt_vram_we),
    .vram_addr_o      (blt_vram_addr),
    .vram_wdata_o     (blt_vram_wdata),
    .vram_rdata_i     (vram_rdata_i),
    .vram_ack_i       (vram_ack_i),
    .px_written_o     (blt_px_written),
    .span_done_o      (blt_span_done),
    .clip_rejected_o  (blt_clip_rej),
    .blit_done_o      (blt_blit_done)
  );

  gem_gpu_line_poly u_line_poly (
    .clk_i           (clk_i),
    .rst_ni          (rst_ni),
    .vram_h_i        (reg_vram_h),
    .vtx_wr_en_i     (top_lp_vtx_wr | gdp_poly_vtx_wr),
    .vtx_wr_idx_i    (gdp_poly_vtx_wr ? gdp_poly_vtx_idx : top_lp_vtx_idx),
    .vtx_wr_x_i      (gdp_poly_vtx_wr ? gdp_poly_vtx_x   : top_lp_vtx_x),
    .vtx_wr_y_i      (gdp_poly_vtx_wr ? gdp_poly_vtx_y   : top_lp_vtx_y),
    .start_i         (top_lp_start | gdp_poly_start),
    .busy_o          (lp_busy),
    .job_kind_i      (gdp_poly_start ? gdp_poly_kind : top_lp_kind),
    .vtx_count_i     (gdp_poly_start ? gdp_poly_cnt  : top_lp_cnt),
    .line_mask_i     (active_line_mask),
    .line_width_i    (ctx_line_width),
    .line_color_i    (ctx_line_color),
    .line_beg_i      (ctx_line_beg),
    .line_end_i      (ctx_line_end),
    .marker_type_i   (ctx_marker_type),
    .marker_height_i (ctx_marker_height),
    .marker_color_i  (ctx_marker_color),
    .fill_color_i    (ctx_fill_color),
    .fill_perim_i    (ctx_fill_perimeter),
    .emit_start_o    (lp_emit_start),
    .emit_is_span_o  (lp_emit_span),
    .emit_solid_ov_o (lp_emit_solid),
    .emit_x0_o       (lp_emit_x0),
    .emit_y0_o       (lp_emit_y0),
    .emit_x1_o       (lp_emit_x1),
    .emit_color_o    (lp_emit_col),
    .blitter_busy_i  (blt_busy)
  );

  gem_gpu_gdp_curve u_gdp_curve (
    .clk_i           (clk_i),
    .rst_ni          (rst_ni),
    .start_i         (top_gdp_start),
    .busy_o          (gdp_busy),
    .gdp_sub_i       (top_gdp_sub),
    .xc_i            (top_gdp_xc),
    .yc_i            (top_gdp_yc),
    .xrad_i          (top_gdp_xr),
    .yrad_i          (top_gdp_yr),
    .sang_i          (top_gdp_sang),
    .eang_i          (top_gdp_eang),
    .line_color_i    (ctx_line_color),
    .fill_color_i    (ctx_fill_color),
    .fill_perim_i    (ctx_fill_perimeter),
    .sin_addr_o      (sin_addr),
    .sin_data_i      (sin_data),
    .emit_start_o    (gdp_emit_start),
    .emit_is_span_o  (gdp_emit_span),
    .emit_solid_ov_o (gdp_emit_solid),
    .emit_x0_o       (gdp_emit_x0),
    .emit_y0_o       (gdp_emit_y0),
    .emit_x1_o       (gdp_emit_x1),
    .emit_color_o    (gdp_emit_col),
    .blitter_busy_i  (blt_busy),
    .poly_vtx_wr_o   (gdp_poly_vtx_wr),
    .poly_vtx_idx_o  (gdp_poly_vtx_idx),
    .poly_vtx_x_o    (gdp_poly_vtx_x),
    .poly_vtx_y_o    (gdp_poly_vtx_y),
    .poly_start_o    (gdp_poly_start),
    .poly_kind_o     (gdp_poly_kind),
    .poly_cnt_o      (gdp_poly_cnt),
    .poly_busy_i     (lp_busy)
  );

  gem_gpu_text_fx u_text_fx (
    .clk_i           (clk_i),
    .rst_ni          (rst_ni),
    .chr_wr_en_i     (top_txt_chr_wr),
    .chr_wr_idx_i    (top_txt_chr_idx),
    .chr_wr_data_i   (top_txt_chr_data),
    .start_i         (top_txt_start),
    .busy_o          (txt_busy),
    .is_justified_i  (top_txt_just),
    .str_len_i       (top_txt_len),
    .base_x_i        (top_txt_bx),
    .base_y_i        (top_txt_by),
    .just_len_px_i   (top_txt_jpx),
    .just_word_en_i  (top_txt_jw),
    .just_char_en_i  (top_txt_jc),
    .text_color_i    (ctx_text_color),
    .text_height_i   (ctx_text_height),
    .text_rot_i      (ctx_text_rot),
    .text_halign_i   (ctx_text_halign),
    .text_valign_i   (ctx_text_valign),
    .text_effects_i  (ctx_text_effects),
    .f8_glyph_o      (f8_glyph),
    .f8_row_o        (f8_row),
    .f8_data_i       (f8_data),
    .f16_glyph_o     (f16_glyph),
    .f16_row_o       (f16_row),
    .f16_data_i      (f16_data),
    .emit_start_o    (txt_emit_start),
    .emit_x_o        (txt_emit_x),
    .emit_y_o        (txt_emit_y),
    .emit_color_o    (txt_emit_col),
    .blitter_busy_i  (blt_busy)
  );

  // =========================================================================
  // 9. CRTC Scanout, 16x16 Hardware Mouse Cursor & 256x24 CLUT RAMDAC
  // =========================================================================
  logic        clut_wr_en;
  logic [7:0]  clut_wr_idx;
  logic [23:0] clut_wr_rgb;
  logic        cur_pos_wr;
  logic [11:0] cur_x_wr, cur_y_wr;
  logic        cur_show, cur_hide, cur_show_force;
  logic        cur_meta_wr;
  logic [3:0]  cur_hot_x, cur_hot_y;
  logic [7:0]  cur_fg_vdi, cur_bg_vdi;
  logic        cur_row_wr;
  logic [3:0]  cur_row_idx;
  logic [15:0] cur_row_mask, cur_row_data;
  logic [11:0] cur_x_rd, cur_y_rd;
  logic        cur_visible_rd;
  logic [7:0]  cur_hide_depth_rd;

  gem_gpu_crtc_cursor u_crtc_cursor (
    .clk_i             (clk_i),
    .rst_ni            (rst_ni),
    .crtc_en_i         (reg_crtc_en),
    .lut_en_i          (reg_lut_en),
    .vram_w_i          (reg_vram_w),
    .vram_h_i          (reg_vram_h),
    .clut_wr_en_i      (clut_wr_en),
    .clut_wr_vdi_idx_i (clut_wr_idx),
    .clut_wr_rgb888_i  (clut_wr_rgb),
    .cur_pos_wr_i      (cur_pos_wr),
    .cur_x_i           (cur_x_wr),
    .cur_y_i           (cur_y_wr),
    .cur_show_i        (cur_show),
    .cur_hide_i        (cur_hide),
    .cur_show_force_i  (cur_show_force),
    .cur_meta_wr_i     (cur_meta_wr),
    .cur_hot_x_i       (cur_hot_x),
    .cur_hot_y_i       (cur_hot_y),
    .cur_fg_vdi_i      (cur_fg_vdi),
    .cur_bg_vdi_i      (cur_bg_vdi),
    .cur_row_wr_i      (cur_row_wr),
    .cur_row_idx_i     (cur_row_idx),
    .cur_row_mask_i    (cur_row_mask),
    .cur_row_data_i    (cur_row_data),
    .scan_x_i          (scan_x_i),
    .scan_y_i          (scan_y_i),
    .scan_vram_px_i    (scan_vram_px_i),
    .scan_rgb_o        (scan_rgb_o),
    .scan_cursor_hit_o (scan_cursor_hit_o),
    .cur_x_o           (cur_x_rd),
    .cur_y_o           (cur_y_rd),
    .cur_visible_o     (cur_visible_rd),
    .cur_hide_depth_o  (cur_hide_depth_rd),
    .crtc_x_o          (crtc_x_o),
    .crtc_y_o          (crtc_y_o),
    .crtc_hsync_o      (crtc_hsync_o),
    .crtc_vsync_o      (crtc_vsync_o),
    .crtc_de_o         (crtc_de_o)
  );

  // =========================================================================
  // 10. Top Command Slot Dispatcher + .GEM v400 Hardware Display-List DMA
  // =========================================================================
  typedef enum logic [4:0] {
    DS_IDLE,
    DS_POP_SLOT,
    DS_DECODE,
    DS_XFORM_RECT_P1,
    DS_UDPAT_LOAD,
    DS_SCISSOR_LOAD,
    DS_VTX_INLINE,
    DS_VTX_DMA_LO,
    DS_VTX_DMA_HI,
    DS_TXT_INLINE,
    DS_TXT_DMA,
    DS_GET_PIXEL_RD,
    DS_META_HDR_RD,
    DS_META_SCALE_DIV,
    DS_META_REC_HDR,
    DS_META_REC_PTS,
    DS_META_REC_INT,
    DS_META_EXEC,
    DS_WAIT_ENG
  } disp_state_t;

  disp_state_t dstate;

  // Unpacked 64-byte slot (8 x 64-bit words)
  logic [63:0] slot_w [0:7];
  logic [3:0]  pop_idx;

  // Header fields extracted from slot_w[0]
  logic [7:0]  s_opcode;
  logic [7:0]  s_sub_id;
  logic [3:0]  s_handle;
  logic [3:0]  s_flags;
  logic [7:0]  s_n_pts;
  logic [15:0] s_n_int;
  logic [15:0] s_aux0;

  assign s_opcode = slot_w[0][7:0];
  assign s_sub_id = slot_w[0][15:8];
  assign s_handle = slot_w[0][19:16];
  assign s_flags  = slot_w[0][23:20];
  assign s_n_pts  = slot_w[0][31:24];
  assign s_n_int  = slot_w[0][47:32];
  assign s_aux0   = slot_w[0][63:48];

  // Unpack 28 x 16-bit arguments arg[0..27] from slot_w[1..7]
  logic [15:0] arg [0:27];
  genvar gi;
  generate
    for (gi = 0; gi < 7; gi = gi + 1) begin : gen_args
      assign arg[gi*4 + 0] = slot_w[gi + 1][15:0];
      assign arg[gi*4 + 1] = slot_w[gi + 1][31:16];
      assign arg[gi*4 + 2] = slot_w[gi + 1][47:32];
      assign arg[gi*4 + 3] = slot_w[gi + 1][63:48];
    end
  endgenerate

  // Unpack 56 payload bytes from slot_w[1..7] for inline strings
  logic [7:0] s_byte [0:55];
  genvar gb;
  generate
    for (gb = 0; gb < 7; gb = gb + 1) begin : gen_bytes
      assign s_byte[gb*8 + 0] = slot_w[gb + 1][7:0];
      assign s_byte[gb*8 + 1] = slot_w[gb + 1][15:8];
      assign s_byte[gb*8 + 2] = slot_w[gb + 1][23:16];
      assign s_byte[gb*8 + 3] = slot_w[gb + 1][31:24];
      assign s_byte[gb*8 + 4] = slot_w[gb + 1][39:32];
      assign s_byte[gb*8 + 5] = slot_w[gb + 1][47:40];
      assign s_byte[gb*8 + 6] = slot_w[gb + 1][55:48];
      assign s_byte[gb*8 + 7] = slot_w[gb + 1][63:56];
    end
  endgenerate

  // Multi-cycle helper registers
  logic [6:0]  step_i;
  logic [15:0] lat_x0, lat_y0;
  logic [21:0] aux_dma_ptr;
  logic [7:0]  dma_lo_byte;
  logic        dma_req_pend;
  logic [15:0] dma_cur_x;
  logic        dma_reading_y;
  logic [1:0]  pending_lp_kind;
  logic [6:0]  pending_cnt;
  logic        pending_txt_just;
  logic [5:0]  txt_inline_off;

  // Hardware .GEM v400 Metafile Display-List DMA Reader state
  logic        meta_active;
  logic [21:0] meta_ptr;
  logic [21:0] meta_end;
  logic [15:0] meta_hdr_words;
  logic [15:0] meta_word_idx;
  logic [15:0] meta_op, meta_npts, meta_nint, meta_sub;
  logic [15:0] meta_pts_x [0:63];
  logic [15:0] meta_pts_y [0:63];
  logic [15:0] meta_ints  [0:63];
  logic        meta_byte_hi;
  logic [7:0]  meta_lo_b;
  logic        meta_scale_en;
  logic signed [15:0] meta_min_x, meta_min_y, meta_max_x, meta_max_y;
  logic               meta_y_up;
  logic [15:0]        meta_scale_q15;
  logic signed [15:0] meta_off_x, meta_off_y;
  logic [15:0]        meta_draw_h;
  logic [31:0]        mdiv_num, mdiv_rem;
  logic [15:0]        mdiv_den, mdiv_quot;
  logic [4:0]         mdiv_bit;
  logic               mdiv_phase; // 0 = sx, 1 = sy
  logic [15:0]        mdiv_sx_lat;

  // Aspect-preserving fixed-point extent mapping for signed/unsigned .GEM metafiles
  function automatic logic [15:0] meta_map_x(
    input logic signed [15:0] mx,
    input logic               sc_en,
    input logic signed [15:0] min_x,
    input logic [15:0]        sc_q15,
    input logic signed [15:0] ox
  );
    logic signed [31:0] rel;
    logic signed [31:0] prod;
    begin
      if (!sc_en) begin
        meta_map_x = mx;
      end else begin
        rel        = {{16{mx[15]}}, mx} - {{16{min_x[15]}}, min_x};
        prod       = (rel * $signed({16'd0, sc_q15})) + 32'sd16384;
        meta_map_x = ox + prod[30:15];
      end
    end
  endfunction

  function automatic logic [15:0] meta_map_y(
    input logic signed [15:0] my,
    input logic               sc_en,
    input logic               y_up,
    input logic signed [15:0] min_y,
    input logic [15:0]        sc_q15,
    input logic signed [15:0] oy,
    input logic [15:0]        dh
  );
    logic signed [31:0] rel;
    logic signed [31:0] prod;
    logic signed [15:0] sc;
    begin
      if (!sc_en) begin
        meta_map_y = my;
      end else begin
        rel        = {{16{my[15]}}, my} - {{16{min_y[15]}}, min_y};
        prod       = (rel * $signed({16'd0, sc_q15})) + 32'sd16384;
        sc         = prod[30:15];
        meta_map_y = oy + (y_up ? ($signed(dh) - sc) : sc);
      end
    end
  endfunction

  assign busy_o = (dstate != DS_IDLE) || (fifo_level >= 7'd8) || blt_busy || lp_busy || gdp_busy || txt_busy || meta_active;

  // Combinational xform input mux
  always_comb begin
    xform_in_x    = arg[0];
    xform_in_y    = arg[1];
    xform_in_xrad = arg[2];
    if (dstate == DS_XFORM_RECT_P1) begin
      if (s_opcode == gem_gpu_pkg::OP_VS_CLIP) begin
        xform_in_x = arg[3];
        xform_in_y = arg[4];
      end else begin
        xform_in_x = arg[2];
        xform_in_y = arg[3];
      end
    end else if (dstate == DS_VTX_INLINE) begin
      xform_in_x = arg[{step_i[3:0], 1'b0}];
      xform_in_y = arg[{step_i[3:0], 1'b1}];
    end else if (dstate == DS_VTX_DMA_HI) begin
      xform_in_x = dma_cur_x;
      xform_in_y = {vram_rdata_i, dma_lo_byte};
    end else if (dstate == DS_DECODE && s_opcode == gem_gpu_pkg::OP_VS_CLIP) begin
      xform_in_x = arg[1];
      xform_in_y = arg[2];
    end
  end

  // MMIO read mux (including Balma & Fitler work_out[57] Capability ROM at 0x900)
  assign mmio_ready_o = 1'b1;

  logic [11:0] cap_off;
  logic [15:0] c_meta_w16;
  logic [6:0]  c_meta_pts_lim;
  logic [6:0]  c_meta_int_lim;
  logic [31:0] c_mdiv_nrem;
  logic [15:0] c_mdiv_fq;
  logic [15:0] c_meta_span_x, c_meta_span_y;
  logic [15:0] c_meta_usc;
  logic [31:0] c_meta_dw, c_meta_dh;

  assign c_meta_w16     = {vram_rdata_i, meta_lo_b};
  assign c_meta_pts_lim = (meta_npts > 16'd64) ? 7'd64 : meta_npts[6:0];
  assign c_meta_int_lim = (meta_nint > 16'd64) ? 7'd64 : meta_nint[6:0];

  always_comb begin
    c_mdiv_nrem = {mdiv_rem[30:0], mdiv_num[mdiv_bit]};
    c_mdiv_fq   = mdiv_quot;
    if (c_mdiv_nrem >= {16'd0, mdiv_den}) c_mdiv_fq[0] = 1'b1;

    c_meta_span_x = (meta_max_x > meta_min_x) ? (meta_max_x - meta_min_x) : 16'd32767;
    c_meta_span_y = (meta_max_y > meta_min_y) ? (meta_max_y - meta_min_y) : 16'd32767;
    c_meta_usc    = (mdiv_sx_lat < c_mdiv_fq) ? mdiv_sx_lat : c_mdiv_fq;
    c_meta_dw     = ({16'd0, c_meta_span_x} * {16'd0, c_meta_usc}) >> 15;
    c_meta_dh     = ({16'd0, c_meta_span_y} * {16'd0, c_meta_usc}) >> 15;
  end

  always_comb begin
    mmio_rdata_o = 32'd0;
    cap_off      = mmio_addr_i - 12'h900;
    if (mmio_addr_i >= 12'h900 && mmio_addr_i < 12'h9E4) begin
      // Hardware v_opnwk / vq_extnd Capability ROM (work_out[0..56])
      case (cap_off[11:2])
        10'd0:  mmio_rdata_o = {20'd0, reg_vram_w - 12'd1}; // max X
        10'd1:  mmio_rdata_o = {20'd0, reg_vram_h - 12'd1}; // max Y
        10'd2:  mmio_rdata_o = 32'd0;                       // device scaling
        10'd3:  mmio_rdata_o = 32'd265;                     // pixel width um
        10'd4:  mmio_rdata_o = 32'd265;                     // pixel height um
        10'd5:  mmio_rdata_o = 32'd4;                       // char heights
        10'd6:  mmio_rdata_o = 32'd7;                       // line types
        10'd7:  mmio_rdata_o = 32'd21;                      // line widths
        10'd8:  mmio_rdata_o = 32'd6;                       // marker types
        10'd9:  mmio_rdata_o = 32'd8;                       // marker heights
        10'd10: mmio_rdata_o = 32'd2;                       // built-in fonts
        10'd11: mmio_rdata_o = 32'd24;                      // 24 fill patterns
        10'd12: mmio_rdata_o = 32'd12;                      // 12 hatch styles
        10'd13: mmio_rdata_o = 32'd256;                     // 256 CLUT colors
        10'd14: mmio_rdata_o = 32'd10;                      // 10 GDPs
        10'd35: mmio_rdata_o = 32'd1;                       // color capable
        10'd36: mmio_rdata_o = 32'd1;                       // text rotation capable
        10'd37: mmio_rdata_o = 32'd1;                       // fill area capable
        10'd39: mmio_rdata_o = 32'd256;                     // palette levels
        default: mmio_rdata_o = 32'd0;
      endcase
    end else begin
      case (mmio_addr_i)
        gem_gpu_pkg::REG_MAGIC:       mmio_rdata_o = gem_gpu_pkg::GEM_GPU_MAGIC;
        gem_gpu_pkg::REG_ABI_VER:     mmio_rdata_o = gem_gpu_pkg::GEM_GPU_ABI_VERSION;
        gem_gpu_pkg::REG_STATUS:      mmio_rdata_o = {16'd0, 1'b0, fifo_level, 4'd0, cur_visible_rd, reg_irq_pend, fifo_full, busy_o};
        gem_gpu_pkg::REG_CTRL:        mmio_rdata_o = {27'd0, reg_irq_en, reg_big_endian, reg_crtc_en, reg_lut_en, 1'b0};
        gem_gpu_pkg::REG_VRAM_W:      mmio_rdata_o = {20'd0, reg_vram_w};
        gem_gpu_pkg::REG_VRAM_H:      mmio_rdata_o = {20'd0, reg_vram_h};
        gem_gpu_pkg::REG_ASPECT_Q8:   mmio_rdata_o = {20'd0, reg_aspect_q8};
        gem_gpu_pkg::REG_PLANE_MASK:  mmio_rdata_o = {24'd0, reg_plane_mask};
        gem_gpu_pkg::REG_CURSOR_XY:   mmio_rdata_o = {4'd0, cur_y_rd, 4'd0, cur_x_rd};
        gem_gpu_pkg::REG_CURSOR_CTRL: mmio_rdata_o = {16'd0, cur_hide_depth_rd, 7'd0, cur_visible_rd};
        gem_gpu_pkg::REG_PERF_CYCLES: mmio_rdata_o = cnt_cycles;
        gem_gpu_pkg::REG_PERF_CMDS:   mmio_rdata_o = cnt_cmds;
        gem_gpu_pkg::REG_PERF_PIXELS: mmio_rdata_o = cnt_pixels;
        gem_gpu_pkg::REG_PERF_SPANS:  mmio_rdata_o = cnt_spans;
        gem_gpu_pkg::REG_PERF_CLIPS:  mmio_rdata_o = cnt_clips;
        gem_gpu_pkg::REG_PERF_BLITS:  mmio_rdata_o = cnt_blits;
        gem_gpu_pkg::REG_LAST_PIXEL:  mmio_rdata_o = reg_last_pixel;
        gem_gpu_pkg::REG_CONST_MASK:  mmio_rdata_o = {24'd0, gem_gpu_pkg::GEM_GPU_CONSTITUTIONAL_MASK};
        default:         mmio_rdata_o = 32'd0;
      endcase
    end
  end

  integer si;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      reg_vram_w       <= DEFAULT_VRAM_W[11:0];
      reg_vram_h       <= DEFAULT_VRAM_H[11:0];
      reg_aspect_q8    <= 12'd256; // 1:1 default square pixels
      reg_plane_mask   <= 8'h0F;   // 4-plane Balma & Fitler Table 3.15 default
      reg_lut_en       <= 1'b1;
      reg_crtc_en      <= 1'b1;
      reg_big_endian   <= 1'b0;
      reg_irq_en       <= 1'b1;
      reg_irq_pend     <= 1'b0;
      reg_cmd_lo       <= 32'd0;
      mmio_push_en     <= 1'b0;
      mmio_push_word   <= 64'd0;
      reg_last_pixel   <= 32'd0;
      cnt_cycles       <= 32'd0;
      cnt_cmds         <= 32'd0;
      cnt_pixels       <= 32'd0;
      cnt_spans        <= 32'd0;
      cnt_clips        <= 32'd0;
      cnt_blits        <= 32'd0;
      fifo_flush       <= 1'b0;

      dstate           <= DS_IDLE;
      pop_idx          <= 4'd0;
      cur_handle       <= 4'd0;
      wk_init_en       <= 1'b0;
      init_coord_mode  <= 2'd2;
      init_ltype       <= 3'd1;
      init_lcolor      <= 8'd1;
      init_mtype       <= 3'd3;
      init_mcolor      <= 8'd1;
      init_tfont       <= 4'd1;
      init_tcolor      <= 8'd1;
      init_finterior   <= gem_gpu_pkg::FIS_SOLID;
      init_fstyle      <= 5'd1;
      init_fcolor      <= 8'd1;
      attr_wr_en       <= 1'b0;
      attr_op          <= 8'd0;
      attr_v0          <= 16'd0;
      attr_v1          <= 16'd0;
      attr_v2          <= 16'd0;
      attr_v3          <= 16'd0;
      attr_v4          <= 16'd0;
      udpat_wr_en      <= 1'b0;
      udpat_wr_row     <= 4'd0;
      udpat_wr_data    <= 16'd0;
      scissor_clear    <= 1'b0;
      scissor_add      <= 1'b0;
      scissor_x0       <= 12'd0;
      scissor_y0       <= 12'd0;
      scissor_x1       <= 12'd0;
      scissor_y1       <= 12'd0;

      clut_wr_en       <= 1'b0;
      clut_wr_idx      <= 8'd0;
      clut_wr_rgb      <= 24'd0;
      cur_pos_wr       <= 1'b0;
      cur_x_wr         <= 12'd0;
      cur_y_wr         <= 12'd0;
      cur_show         <= 1'b0;
      cur_hide         <= 1'b0;
      cur_show_force   <= 1'b0;
      cur_meta_wr      <= 1'b0;
      cur_hot_x        <= 4'd0;
      cur_hot_y        <= 4'd0;
      cur_fg_vdi       <= 8'd1;
      cur_bg_vdi       <= 8'd0;
      cur_row_wr       <= 1'b0;
      cur_row_idx      <= 4'd0;
      cur_row_mask     <= 16'd0;
      cur_row_data     <= 16'd0;

      top_blit_start   <= 1'b0;
      top_blit_mode    <= 3'd0;
      top_blit_rop     <= gem_gpu_pkg::ROP_S_ONLY;
      top_blit_wr_mode <= gem_gpu_pkg::WR_REPLACE;
      top_blit_fill_int<= gem_gpu_pkg::FIS_SOLID;
      top_blit_fill_st <= 5'd1;
      top_blit_perim   <= 1'b0;
      top_blit_solid_ov<= 1'b0;
      top_blit_fg      <= 8'd1;
      top_blit_bg      <= 8'd0;
      top_blit_x0      <= 16'd0;
      top_blit_y0      <= 16'd0;
      top_blit_x1      <= 16'd0;
      top_blit_y1      <= 16'd0;
      top_blit_dx0     <= 16'd0;
      top_blit_dy0     <= 16'd0;
      top_blit_sbase   <= 22'd0;
      top_blit_dbase   <= 22'd0;
      top_blit_sstride <= DEFAULT_VRAM_W[11:0];
      top_blit_dstride <= DEFAULT_VRAM_W[11:0];
      top_blit_tiles   <= 16'd0;
      top_blit_planes  <= 4'd4;
      top_blit_tdir    <= 1'b0;

      top_lp_vtx_wr    <= 1'b0;
      top_lp_vtx_idx   <= 6'd0;
      top_lp_vtx_x     <= 16'd0;
      top_lp_vtx_y     <= 16'd0;
      top_lp_start     <= 1'b0;
      top_lp_kind      <= 2'd0;
      top_lp_cnt       <= 7'd0;

      top_gdp_start    <= 1'b0;
      top_gdp_sub      <= 8'd0;
      top_gdp_xc       <= 16'd0;
      top_gdp_yc       <= 16'd0;
      top_gdp_xr       <= 16'd0;
      top_gdp_yr       <= 16'd0;
      top_gdp_sang     <= 16'd0;
      top_gdp_eang     <= 16'd0;

      top_txt_chr_wr   <= 1'b0;
      top_txt_chr_idx  <= 6'd0;
      top_txt_chr_data <= 8'd0;
      top_txt_start    <= 1'b0;
      top_txt_just     <= 1'b0;
      top_txt_len      <= 7'd0;
      top_txt_bx       <= 16'd0;
      top_txt_by       <= 16'd0;
      top_txt_jpx      <= 16'd0;
      top_txt_jw       <= 1'b0;
      top_txt_jc       <= 1'b0;

      dma_vram_req     <= 1'b0;
      dma_vram_addr    <= 22'd0;
      dma_req_pend     <= 1'b0;
      dma_lo_byte      <= 8'd0;
      dma_cur_x        <= 16'd0;
      dma_reading_y    <= 1'b0;
      aux_dma_ptr      <= 22'd0;
      step_i           <= 7'd0;
      lat_x0           <= 16'd0;
      lat_y0           <= 16'd0;
      pending_lp_kind  <= 2'd0;
      pending_cnt      <= 7'd0;
      pending_txt_just <= 1'b0;
      txt_inline_off   <= 6'd0;

      meta_active      <= 1'b0;
      meta_ptr         <= 22'd0;
      meta_end         <= 22'd0;
      meta_hdr_words   <= 16'd0;
      meta_word_idx    <= 16'd0;
      meta_op          <= 16'd0;
      meta_npts        <= 16'd0;
      meta_nint        <= 16'd0;
      meta_sub         <= 16'd0;
      meta_byte_hi     <= 1'b0;
      meta_lo_b        <= 8'd0;
      meta_scale_en    <= 1'b1;
      meta_min_x       <= 16'sd0;
      meta_min_y       <= 16'sd0;
      meta_max_x       <= 16'sd32767;
      meta_max_y       <= 16'sd32767;
      meta_y_up        <= 1'b1;
      meta_scale_q15   <= 16'd640;
      meta_off_x       <= 16'sd0;
      meta_off_y       <= 16'sd0;
      meta_draw_h      <= DEFAULT_VRAM_H[15:0];
      mdiv_num         <= 32'd0;
      mdiv_rem         <= 32'd0;
      mdiv_den         <= 16'd1;
      mdiv_quot        <= 16'd0;
      mdiv_bit         <= 5'd0;
      mdiv_phase       <= 1'b0;
      mdiv_sx_lat      <= 16'd640;

      for (si = 0; si < 8; si = si + 1) slot_w[si] <= 64'd0;
    end else begin
      // Default 1-cycle pulses
      mmio_push_en   <= 1'b0;
      fifo_flush     <= 1'b0;
      wk_init_en     <= 1'b0;
      attr_wr_en     <= 1'b0;
      udpat_wr_en    <= 1'b0;
      scissor_clear  <= 1'b0;
      scissor_add    <= 1'b0;
      clut_wr_en     <= 1'b0;
      cur_pos_wr     <= 1'b0;
      cur_show       <= 1'b0;
      cur_hide       <= 1'b0;
      cur_show_force <= 1'b0;
      cur_meta_wr    <= 1'b0;
      cur_row_wr     <= 1'b0;
      top_blit_start <= 1'b0;
      top_lp_vtx_wr  <= 1'b0;
      top_lp_start   <= 1'b0;
      top_gdp_start  <= 1'b0;
      top_txt_chr_wr <= 1'b0;
      top_txt_start  <= 1'b0;
      dma_vram_req   <= 1'b0;

      // Live Hardware Telemetry Counters
      if (busy_o) cnt_cycles <= cnt_cycles + 32'd1;
      if (blt_px_written) cnt_pixels <= cnt_pixels + 32'd1;
      if (blt_span_done)  cnt_spans  <= cnt_spans + 32'd1;
      if (blt_clip_rej)   cnt_clips  <= cnt_clips + 32'd1;
      if (blt_blit_done)  cnt_blits  <= cnt_blits + 32'd1;

      // MMIO / BAR0 Register Writes
      if (mmio_valid_i && mmio_we_i) begin
        if (mmio_addr_i >= 12'h400 && mmio_addr_i < 12'h800) begin
          clut_wr_en  <= 1'b1;
          clut_wr_idx <= mmio_addr_i[9:2];
          clut_wr_rgb <= mmio_wdata_i[23:0];
        end else if (mmio_addr_i >= 12'h800 && mmio_addr_i < 12'h840) begin
          cur_row_wr   <= 1'b1;
          cur_row_idx  <= mmio_addr_i[5:2];
          cur_row_mask <= mmio_wdata_i[31:16];
          cur_row_data <= mmio_wdata_i[15:0];
        end else begin
          case (mmio_addr_i)
            gem_gpu_pkg::REG_CTRL: begin
              if (mmio_wdata_i[0]) begin
                fifo_flush   <= 1'b1;
                reg_irq_pend <= 1'b0;
              end
              reg_lut_en     <= mmio_wdata_i[1];
              reg_crtc_en    <= mmio_wdata_i[2];
              reg_big_endian <= mmio_wdata_i[3];
              reg_irq_en     <= mmio_wdata_i[4];
            end
            gem_gpu_pkg::REG_STATUS: begin
              if (mmio_wdata_i[2]) reg_irq_pend <= 1'b0;
            end
            gem_gpu_pkg::REG_VRAM_W:     reg_vram_w     <= (mmio_wdata_i[11:0] > 12'd0) ? mmio_wdata_i[11:0] : 12'd640;
            gem_gpu_pkg::REG_VRAM_H:     reg_vram_h     <= (mmio_wdata_i[11:0] > 12'd0) ? mmio_wdata_i[11:0] : 12'd480;
            gem_gpu_pkg::REG_ASPECT_Q8:  reg_aspect_q8  <= (mmio_wdata_i[11:0] > 12'd0) ? mmio_wdata_i[11:0] : 12'd256;
            gem_gpu_pkg::REG_PLANE_MASK: reg_plane_mask <= mmio_wdata_i[7:0];
            gem_gpu_pkg::REG_CURSOR_XY: begin
              cur_pos_wr <= 1'b1;
              cur_x_wr   <= mmio_wdata_i[11:0];
              cur_y_wr   <= mmio_wdata_i[27:16];
            end
            gem_gpu_pkg::REG_CURSOR_CTRL: begin
              if (mmio_wdata_i[0]) begin cur_show <= 1'b1; cur_show_force <= 1'b1; end
              else                 begin cur_hide <= 1'b1; end
            end
            gem_gpu_pkg::REG_CMD_PUSH_LO: reg_cmd_lo <= mmio_wdata_i;
            gem_gpu_pkg::REG_CMD_PUSH_HI: begin
              mmio_push_en   <= 1'b1;
              mmio_push_word <= {mmio_wdata_i, reg_cmd_lo};
            end
            default: ;
          endcase
        end
      end

      // =====================================================================
      // Top Command Slot Dispatcher FSM
      // =====================================================================
      case (dstate)
        DS_IDLE: begin
          if (fifo_level >= 7'd8) begin
            pop_idx <= 4'd0;
            dstate  <= DS_POP_SLOT;
          end
        end

        DS_POP_SLOT: begin
          slot_w[pop_idx[2:0]] <= fifo_rd_data;
          if (pop_idx == 4'd7) begin
            cur_handle <= slot_w[0][19:16];
            dstate     <= DS_DECODE;
          end else begin
            pop_idx <= pop_idx + 4'd1;
          end
        end

        DS_DECODE: begin
          cnt_cmds <= cnt_cmds + 32'd1;
          if (s_flags[2]) reg_irq_pend <= 1'b1;

          case (s_opcode)
            gem_gpu_pkg::OP_NOP, gem_gpu_pkg::OP_UPDWK, gem_gpu_pkg::OP_VQ_EXTND: begin
              dstate <= DS_IDLE;
            end

            gem_gpu_pkg::OP_OPNWK, gem_gpu_pkg::OP_OPNVWK: begin
              wk_init_en      <= 1'b1;
              init_ltype      <= arg[1][2:0];
              init_lcolor     <= arg[2][7:0];
              init_mtype      <= arg[3][2:0];
              init_mcolor     <= arg[4][7:0];
              init_tfont      <= arg[5][3:0];
              init_tcolor     <= arg[6][7:0];
              init_finterior  <= arg[7][2:0];
              init_fstyle     <= arg[8][4:0];
              init_fcolor     <= arg[9][7:0];
              init_coord_mode <= arg[10][1:0];
              dstate          <= DS_IDLE;
            end

            gem_gpu_pkg::OP_CLSWK, gem_gpu_pkg::OP_CLSVWK,
            gem_gpu_pkg::OP_VSWR_MODE, gem_gpu_pkg::OP_VSL_TYPE, gem_gpu_pkg::OP_VSL_UDSTY, gem_gpu_pkg::OP_VSL_WIDTH, gem_gpu_pkg::OP_VSL_COLOR, gem_gpu_pkg::OP_VSL_ENDS,
            gem_gpu_pkg::OP_VSM_TYPE, gem_gpu_pkg::OP_VSM_HEIGHT, gem_gpu_pkg::OP_VSM_COLOR,
            gem_gpu_pkg::OP_VSF_INTERIOR, gem_gpu_pkg::OP_VSF_STYLE, gem_gpu_pkg::OP_VSF_COLOR, gem_gpu_pkg::OP_VSF_PERIMETER,
            gem_gpu_pkg::OP_VST_FONT, gem_gpu_pkg::OP_VST_COLOR, gem_gpu_pkg::OP_VST_HEIGHT, gem_gpu_pkg::OP_VST_ROTATION, gem_gpu_pkg::OP_VST_ALIGNMENT, gem_gpu_pkg::OP_VST_EFFECTS: begin
              attr_wr_en <= 1'b1;
              attr_op    <= s_opcode;
              attr_v0    <= arg[0];
              attr_v1    <= arg[1];
              attr_v2    <= arg[2];
              attr_v3    <= arg[3];
              attr_v4    <= arg[4];
              dstate     <= DS_IDLE;
            end

            gem_gpu_pkg::OP_VS_CLIP: begin
              lat_x0 <= xform_out_x;
              lat_y0 <= xform_out_y;
              dstate <= DS_XFORM_RECT_P1;
            end

            gem_gpu_pkg::OP_VS_COLOR: begin
              clut_wr_en  <= 1'b1;
              clut_wr_idx <= arg[0][7:0];
              clut_wr_rgb <= {gem_gpu_pkg::rgb1000_to_rgb8(arg[1]), gem_gpu_pkg::rgb1000_to_rgb8(arg[2]), gem_gpu_pkg::rgb1000_to_rgb8(arg[3])};
              dstate      <= DS_IDLE;
            end

            gem_gpu_pkg::OP_VSF_UDPAT: begin
              step_i <= 7'd0;
              dstate <= DS_UDPAT_LOAD;
            end

            gem_gpu_pkg::OP_CLRWK: begin
              top_blit_start    <= 1'b1;
              top_blit_mode     <= 3'd2; // M_RECT
              top_blit_wr_mode  <= gem_gpu_pkg::WR_REPLACE;
              top_blit_fill_int <= gem_gpu_pkg::FIS_SOLID;
              top_blit_fill_st  <= 5'd1;
              top_blit_perim    <= 1'b0;
              top_blit_solid_ov <= 1'b1;
              top_blit_fg       <= 8'd0; // White
              top_blit_bg       <= 8'd0;
              top_blit_x0       <= 16'd0;
              top_blit_y0       <= 16'd0;
              top_blit_x1       <= {4'd0, reg_vram_w - 12'd1};
              top_blit_y1       <= {4'd0, reg_vram_h - 12'd1};
              top_blit_dbase    <= 22'd0;
              top_blit_dstride  <= reg_vram_w;
              dstate            <= DS_WAIT_ENG;
            end

            gem_gpu_pkg::OP_VR_RECFL: begin
              lat_x0 <= xform_out_x;
              lat_y0 <= xform_out_y;
              dstate <= DS_XFORM_RECT_P1;
            end

            gem_gpu_pkg::OP_GDP: begin
              case (s_sub_id)
                gem_gpu_pkg::GDP_BAR, gem_gpu_pkg::GDP_RBOX, gem_gpu_pkg::GDP_RFBOX: begin
                  lat_x0 <= xform_out_x;
                  lat_y0 <= xform_out_y;
                  dstate <= DS_XFORM_RECT_P1;
                end
                gem_gpu_pkg::GDP_CIRCLE: begin
                  top_gdp_start <= 1'b1;
                  top_gdp_sub   <= gem_gpu_pkg::GDP_CIRCLE;
                  top_gdp_xc    <= xform_out_x;
                  top_gdp_yc    <= xform_out_y;
                  top_gdp_xr    <= arg[2];
                  top_gdp_yr    <= xform_out_yrad; // aspect-scaled!
                  top_gdp_sang  <= 16'd0;
                  top_gdp_eang  <= 16'd3600;
                  dstate        <= DS_WAIT_ENG;
                end
                gem_gpu_pkg::GDP_ELLIPSE: begin
                  top_gdp_start <= 1'b1;
                  top_gdp_sub   <= gem_gpu_pkg::GDP_ELLIPSE;
                  top_gdp_xc    <= xform_out_x;
                  top_gdp_yc    <= xform_out_y;
                  top_gdp_xr    <= arg[2];
                  top_gdp_yr    <= arg[3];
                  top_gdp_sang  <= 16'd0;
                  top_gdp_eang  <= 16'd3600;
                  dstate        <= DS_WAIT_ENG;
                end
                gem_gpu_pkg::GDP_ARC, gem_gpu_pkg::GDP_PIESLICE: begin
                  top_gdp_start <= 1'b1;
                  top_gdp_sub   <= s_sub_id;
                  top_gdp_xc    <= xform_out_x;
                  top_gdp_yc    <= xform_out_y;
                  top_gdp_xr    <= arg[2];
                  top_gdp_yr    <= xform_out_yrad; // aspect-scaled!
                  top_gdp_sang  <= arg[3];
                  top_gdp_eang  <= arg[4];
                  dstate        <= DS_WAIT_ENG;
                end
                gem_gpu_pkg::GDP_ELLARC, gem_gpu_pkg::GDP_ELLPIE: begin
                  top_gdp_start <= 1'b1;
                  top_gdp_sub   <= s_sub_id;
                  top_gdp_xc    <= xform_out_x;
                  top_gdp_yc    <= xform_out_y;
                  top_gdp_xr    <= arg[2];
                  top_gdp_yr    <= arg[3];
                  top_gdp_sang  <= arg[4];
                  top_gdp_eang  <= arg[5];
                  dstate        <= DS_WAIT_ENG;
                end
                gem_gpu_pkg::GDP_JUSTIFIED: begin
                  top_txt_bx       <= xform_out_x;
                  top_txt_by       <= xform_out_y;
                  top_txt_jpx      <= arg[2];
                  top_txt_jw       <= (arg[3] != 16'd0);
                  top_txt_jc       <= (arg[4] != 16'd0);
                  pending_txt_just <= 1'b1;
                  pending_cnt      <= (s_n_int > 16'd64) ? 7'd64 : s_n_int[6:0];
                  step_i           <= 7'd0;
                  txt_inline_off   <= 6'd10; // string starts at byte 10 (arg[5])
                  if (s_flags[1]) begin
                    aux_dma_ptr  <= {arg[6][5:0], arg[5]};
                    dma_req_pend <= 1'b0;
                    dstate       <= DS_TXT_DMA;
                  end else begin
                    dstate       <= DS_TXT_INLINE;
                  end
                end
                default: dstate <= DS_IDLE;
              endcase
            end

            gem_gpu_pkg::OP_PLINE, gem_gpu_pkg::OP_PMARKER, gem_gpu_pkg::OP_FILLAREA: begin
              pending_lp_kind <= (s_opcode == gem_gpu_pkg::OP_PLINE) ? 2'd0 : ((s_opcode == gem_gpu_pkg::OP_PMARKER) ? 2'd1 : 2'd2);
              pending_cnt     <= (s_n_pts > 8'd64) ? 7'd64 : s_n_pts[6:0];
              step_i          <= 7'd0;
              if (s_n_pts == 8'd0) begin
                dstate <= DS_IDLE;
              end else if (s_flags[1]) begin
                aux_dma_ptr   <= {arg[1][5:0], arg[0]};
                dma_req_pend  <= 1'b0;
                dma_reading_y <= 1'b0;
                dstate        <= DS_VTX_DMA_LO;
              end else begin
                dstate <= DS_VTX_INLINE;
              end
            end

            gem_gpu_pkg::OP_GTEXT: begin
              top_txt_bx       <= xform_out_x;
              top_txt_by       <= xform_out_y;
              top_txt_jpx      <= 16'd0;
              top_txt_jw       <= 1'b0;
              top_txt_jc       <= 1'b0;
              pending_txt_just <= 1'b0;
              pending_cnt      <= (s_n_int > 16'd64) ? 7'd64 : s_n_int[6:0];
              step_i           <= 7'd0;
              txt_inline_off   <= 6'd4; // string starts at byte 4 (arg[2])
              if (s_n_int == 16'd0) begin
                dstate <= DS_IDLE;
              end else if (s_flags[1]) begin
                aux_dma_ptr  <= {arg[3][5:0], arg[2]};
                dma_req_pend <= 1'b0;
                dstate       <= DS_TXT_DMA;
              end else begin
                dstate <= DS_TXT_INLINE;
              end
            end

            gem_gpu_pkg::OP_VRO_CPYFM: begin
              top_blit_start   <= 1'b1;
              top_blit_mode    <= 3'd3; // M_OPAQUE
              top_blit_rop     <= s_sub_id[3:0];
              top_blit_x0      <= arg[0];
              top_blit_y0      <= arg[1];
              top_blit_x1      <= arg[2];
              top_blit_y1      <= arg[3];
              top_blit_dx0     <= arg[4];
              top_blit_dy0     <= arg[5];
              top_blit_sbase   <= {arg[7][5:0], arg[6]};
              top_blit_sstride <= arg[8][11:0];
              top_blit_dbase   <= {arg[10][5:0], arg[9]};
              top_blit_dstride <= arg[11][11:0];
              dstate           <= DS_WAIT_ENG;
            end

            gem_gpu_pkg::OP_VRT_CPYFM: begin
              top_blit_start   <= 1'b1;
              top_blit_mode    <= 3'd4; // M_MONO
              top_blit_wr_mode <= s_sub_id[2:0];
              top_blit_x0      <= arg[0];
              top_blit_y0      <= arg[1];
              top_blit_x1      <= arg[2];
              top_blit_y1      <= arg[3];
              top_blit_dx0     <= arg[4];
              top_blit_dy0     <= arg[5];
              top_blit_sbase   <= {arg[7][5:0], arg[6]};
              top_blit_sstride <= arg[8][11:0];
              top_blit_dbase   <= {arg[10][5:0], arg[9]};
              top_blit_dstride <= arg[11][11:0];
              top_blit_fg      <= arg[12][7:0];
              top_blit_bg      <= arg[13][7:0];
              dstate           <= DS_WAIT_ENG;
            end

            gem_gpu_pkg::OP_VR_TRNFM: begin
              top_blit_start  <= 1'b1;
              top_blit_mode   <= 3'd5; // M_TRNFM
              top_blit_tdir   <= s_sub_id[0];
              top_blit_planes <= s_sub_id[4:1];
              top_blit_sbase  <= {arg[1][5:0], arg[0]};
              top_blit_dbase  <= {arg[3][5:0], arg[2]};
              top_blit_tiles  <= arg[4];
              dstate          <= DS_WAIT_ENG;
            end

            gem_gpu_pkg::OP_V_GET_PIXEL: begin
              if ($signed(xform_out_x) >= 16'sd0 && $signed(xform_out_x) < $signed({4'd0, reg_vram_w}) &&
                  $signed(xform_out_y) >= 16'sd0 && $signed(xform_out_y) < $signed({4'd0, reg_vram_h})) begin
                dma_vram_req  <= 1'b1;
                dma_vram_addr <= ({10'd0, xform_out_y[11:0]} * {10'd0, reg_vram_w}) + {10'd0, xform_out_x[11:0]};
                dstate        <= DS_GET_PIXEL_RD;
              end else begin
                reg_last_pixel <= 32'hFFFFFFFF;
                dstate         <= DS_IDLE;
              end
            end

            gem_gpu_pkg::OP_V_SHOW_C: begin
              cur_show       <= 1'b1;
              cur_show_force <= (arg[0] == 16'd0);
              dstate         <= DS_IDLE;
            end

            gem_gpu_pkg::OP_V_HIDE_C: begin
              cur_hide <= 1'b1;
              dstate   <= DS_IDLE;
            end

            gem_gpu_pkg::OP_VSC_FORM: begin
              cur_meta_wr <= 1'b1;
              cur_hot_x   <= arg[0][3:0];
              cur_hot_y   <= arg[1][3:0];
              cur_bg_vdi  <= arg[3][7:0];
              cur_fg_vdi  <= arg[4][7:0];
              dstate      <= DS_IDLE;
            end

            gem_gpu_pkg::OP_GPU_CURSOR_POS: begin
              cur_pos_wr <= 1'b1;
              cur_x_wr   <= arg[0][11:0];
              cur_y_wr   <= arg[1][11:0];
              dstate     <= DS_IDLE;
            end

            gem_gpu_pkg::OP_GPU_CURSOR_ROW: begin
              cur_row_wr   <= 1'b1;
              cur_row_idx  <= s_sub_id[3:0];
              cur_row_mask <= arg[0];
              cur_row_data <= arg[1];
              dstate       <= DS_IDLE;
            end

            gem_gpu_pkg::OP_GPU_CLIP_LIST: begin
              if (s_sub_id == 8'd0) begin
                scissor_clear <= 1'b1;
                dstate        <= DS_IDLE;
              end else begin
                step_i <= 7'd0;
                dstate <= DS_SCISSOR_LOAD;
              end
            end

            gem_gpu_pkg::OP_GPU_EXEC_META: begin
              meta_active    <= 1'b1;
              meta_ptr       <= {arg[1][5:0], arg[0]};
              meta_end       <= {arg[1][5:0], arg[0]} + {arg[3][5:0], arg[2]};
              meta_scale_en  <= (arg[4] != 16'd0);
              meta_hdr_words <= 16'd16;
              meta_word_idx  <= 16'd0;
              meta_byte_hi   <= 1'b0;
              dma_req_pend   <= 1'b0;
              meta_y_up      <= 1'b1;
              dstate         <= DS_META_HDR_RD;
            end

            default: dstate <= DS_IDLE;
          endcase
        end

        // Second transformed corner for OP_VS_CLIP / OP_VR_RECFL / GDP_BAR / GDP_RBOX / GDP_RFBOX
        DS_XFORM_RECT_P1: begin
          if (s_opcode == gem_gpu_pkg::OP_VS_CLIP) begin
            attr_wr_en <= 1'b1;
            attr_op    <= gem_gpu_pkg::OP_VS_CLIP;
            attr_v0    <= arg[0];
            attr_v1    <= lat_x0;
            attr_v2    <= lat_y0;
            attr_v3    <= xform_out_x;
            attr_v4    <= xform_out_y;
            dstate     <= DS_IDLE;
          end else if (s_opcode == gem_gpu_pkg::OP_VR_RECFL || (s_opcode == gem_gpu_pkg::OP_GDP && s_sub_id == gem_gpu_pkg::GDP_BAR)) begin
            top_blit_start    <= 1'b1;
            top_blit_mode     <= 3'd2; // M_RECT
            top_blit_wr_mode  <= ctx_wr_mode;
            top_blit_fill_int <= ctx_fill_interior;
            top_blit_fill_st  <= ctx_fill_style;
            top_blit_perim    <= (s_opcode == gem_gpu_pkg::OP_GDP) ? ctx_fill_perimeter : 1'b0;
            top_blit_solid_ov <= 1'b0;
            top_blit_fg       <= ctx_fill_color;
            top_blit_bg       <= 8'd0;
            top_blit_x0       <= lat_x0;
            top_blit_y0       <= lat_y0;
            top_blit_x1       <= xform_out_x;
            top_blit_y1       <= xform_out_y;
            top_blit_dbase    <= 22'd0;
            top_blit_dstride  <= reg_vram_w;
            dstate            <= DS_WAIT_ENG;
          end else begin
            // GDP_RBOX / GDP_RFBOX
            top_gdp_start <= 1'b1;
            top_gdp_sub   <= s_sub_id;
            top_gdp_xc    <= lat_x0;
            top_gdp_yc    <= lat_y0;
            top_gdp_xr    <= xform_out_x;
            top_gdp_yr    <= xform_out_y;
            top_gdp_sang  <= 16'd0;
            top_gdp_eang  <= 16'd3600;
            dstate        <= DS_WAIT_ENG;
          end
        end

        // Load 16 rows of 16-bit user pattern into ctx_sram
        DS_UDPAT_LOAD: begin
          udpat_wr_en   <= 1'b1;
          udpat_wr_row  <= step_i[3:0];
          udpat_wr_data <= arg[{1'b0, step_i[3:0]}];
          if (step_i == 7'd15) dstate <= DS_IDLE;
          else                 step_i <= step_i + 7'd1;
        end

        // Append up to 7 AES Scissor Rectangles per slot
        DS_SCISSOR_LOAD: begin
          if (step_i < {1'b0, s_n_pts[5:0]} && step_i < 7'd7) begin
            scissor_add <= 1'b1;
            scissor_x0  <= arg[{step_i[2:0], 2'd0}][11:0];
            scissor_y0  <= arg[{step_i[2:0], 2'd1}][11:0];
            scissor_x1  <= arg[{step_i[2:0], 2'd2}][11:0];
            scissor_y1  <= arg[{step_i[2:0], 2'd3}][11:0];
            step_i      <= step_i + 7'd1;
          end else begin
            dstate <= DS_IDLE;
          end
        end

        // Load inline vertices (up to 14 pairs) into line_poly
        DS_VTX_INLINE: begin
          if (step_i < pending_cnt && step_i < 7'd14) begin
            top_lp_vtx_wr  <= 1'b1;
            top_lp_vtx_idx <= step_i[5:0];
            top_lp_vtx_x   <= xform_out_x;
            top_lp_vtx_y   <= xform_out_y;
            step_i         <= step_i + 7'd1;
          end else begin
            top_lp_start <= 1'b1;
            top_lp_kind  <= pending_lp_kind;
            top_lp_cnt   <= (pending_cnt > 7'd14) ? 7'd14 : pending_cnt;
            dstate       <= DS_WAIT_ENG;
          end
        end

        // Load auxiliary VRAM vertices (up to 64 pairs, little-endian int16_t)
        DS_VTX_DMA_LO: begin
          if (step_i >= pending_cnt) begin
            top_lp_start <= 1'b1;
            top_lp_kind  <= pending_lp_kind;
            top_lp_cnt   <= pending_cnt;
            dstate       <= DS_WAIT_ENG;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= aux_dma_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            dma_lo_byte  <= vram_rdata_i;
            aux_dma_ptr  <= aux_dma_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            dstate       <= DS_VTX_DMA_HI;
          end
        end

        DS_VTX_DMA_HI: begin
          if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= aux_dma_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            aux_dma_ptr  <= aux_dma_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            if (!dma_reading_y) begin
              dma_cur_x     <= {vram_rdata_i, dma_lo_byte};
              dma_reading_y <= 1'b1;
              dstate        <= DS_VTX_DMA_LO;
            end else begin
              top_lp_vtx_wr  <= 1'b1;
              top_lp_vtx_idx <= step_i[5:0];
              top_lp_vtx_x   <= xform_out_x;
              top_lp_vtx_y   <= xform_out_y;
              dma_reading_y  <= 1'b0;
              step_i         <= step_i + 7'd1;
              dstate         <= DS_VTX_DMA_LO;
            end
          end
        end

        // Load inline string bytes into text_fx
        DS_TXT_INLINE: begin
          if (step_i < pending_cnt && ({1'b0, txt_inline_off} + step_i) < 7'd56) begin
            top_txt_chr_wr   <= 1'b1;
            top_txt_chr_idx  <= step_i[5:0];
            top_txt_chr_data <= s_byte[txt_inline_off + step_i[5:0]];
            step_i           <= step_i + 7'd1;
          end else begin
            top_txt_start <= 1'b1;
            top_txt_just  <= pending_txt_just;
            top_txt_len   <= step_i;
            dstate        <= DS_WAIT_ENG;
          end
        end

        // Load aux VRAM string bytes into text_fx
        DS_TXT_DMA: begin
          if (step_i >= pending_cnt) begin
            top_txt_start <= 1'b1;
            top_txt_just  <= pending_txt_just;
            top_txt_len   <= pending_cnt;
            dstate        <= DS_WAIT_ENG;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= aux_dma_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            top_txt_chr_wr   <= 1'b1;
            top_txt_chr_idx  <= step_i[5:0];
            top_txt_chr_data <= vram_rdata_i;
            aux_dma_ptr      <= aux_dma_ptr + 22'd1;
            dma_req_pend     <= 1'b0;
            step_i           <= step_i + 7'd1;
          end
        end

        DS_GET_PIXEL_RD: begin
          if (vram_ack_i) begin
            reg_last_pixel <= {16'd0, gem_gpu_pkg::hw_px_to_vdi_idx(vram_rdata_i, reg_lut_en), vram_rdata_i};
            dstate         <= DS_IDLE;
          end
        end

        // ===================================================================
        // Hardware .GEM v400 Binary Metafile Display-List DMA Reader
        // ===================================================================
        DS_META_HDR_RD: begin
          if (meta_ptr >= meta_end) begin
            meta_active <= 1'b0;
            dstate      <= DS_IDLE;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= meta_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            meta_ptr     <= meta_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            if (!meta_byte_hi) begin
              meta_lo_b    <= vram_rdata_i;
              meta_byte_hi <= 1'b1;
            end else begin
              meta_byte_hi <= 1'b0;
              if (meta_word_idx == 16'd0 && c_meta_w16 != 16'hFFFF) begin
                meta_active <= 1'b0;
                dstate      <= DS_IDLE;
              end else begin
                if (meta_word_idx == 16'd1 && c_meta_w16 >= 16'd3) meta_hdr_words <= c_meta_w16;
                if (meta_word_idx == 16'd3) meta_y_up  <= (c_meta_w16 != 16'd2);
                if (meta_word_idx == 16'd4) meta_min_x <= $signed(c_meta_w16);
                if (meta_word_idx == 16'd5) meta_min_y <= $signed(c_meta_w16);
                if (meta_word_idx == 16'd6) meta_max_x <= $signed(c_meta_w16);
                if (meta_word_idx == 16'd7) meta_max_y <= $signed(c_meta_w16);
                if (meta_word_idx + 16'd1 >= meta_hdr_words) begin
                  meta_word_idx <= 16'd0;
                  // Launch 32-cycle serial extent scale computation: sx = ((W-24)<<15)/span_x
                  mdiv_num   <= {5'd0, (reg_vram_w > 12'd32) ? (reg_vram_w - 12'd24) : reg_vram_w, 15'd0};
                  mdiv_den   <= (c_meta_span_x == 16'd0) ? 16'd1 : c_meta_span_x;
                  mdiv_rem   <= 32'd0;
                  mdiv_quot  <= 16'd0;
                  mdiv_bit   <= 5'd31;
                  mdiv_phase <= 1'b0;
                  dstate     <= DS_META_SCALE_DIV;
                end else begin
                  meta_word_idx <= meta_word_idx + 16'd1;
                end
              end
            end
          end
        end

        // Serial fixed-point reciprocal for exact aspect-preserving .GEM extent mapping
        DS_META_SCALE_DIV: begin
          if (c_mdiv_nrem >= {16'd0, mdiv_den}) begin
            mdiv_rem <= c_mdiv_nrem - {16'd0, mdiv_den};
            if (mdiv_bit < 5'd16) mdiv_quot[mdiv_bit[3:0]] <= 1'b1;
          end else begin
            mdiv_rem <= c_mdiv_nrem;
          end
          if (mdiv_bit == 5'd0) begin
            if (mdiv_phase == 1'b0) begin
              mdiv_sx_lat <= (c_mdiv_fq == 16'd0) ? 16'd1 : c_mdiv_fq;
              mdiv_num    <= {5'd0, (reg_vram_h > 12'd32) ? (reg_vram_h - 12'd24) : reg_vram_h, 15'd0};
              mdiv_den    <= (c_meta_span_y == 16'd0) ? 16'd1 : c_meta_span_y;
              mdiv_rem    <= 32'd0;
              mdiv_quot   <= 16'd0;
              mdiv_bit    <= 5'd31;
              mdiv_phase  <= 1'b1;
            end else begin
              meta_scale_q15 <= (c_meta_usc == 16'd0) ? 16'd1 : c_meta_usc;
              meta_draw_h    <= c_meta_dh[15:0];
              meta_off_x     <= ($signed({4'd0, reg_vram_w}) - $signed(c_meta_dw[15:0])) >>> 1;
              meta_off_y     <= ($signed({4'd0, reg_vram_h}) - $signed(c_meta_dh[15:0])) >>> 1;
              dstate         <= DS_META_REC_HDR;
            end
          end else begin
            mdiv_bit <= mdiv_bit - 5'd1;
          end
        end

        // Read 4-word .GEM record header: [opcode, n_pts, n_int, sub_id]
        DS_META_REC_HDR: begin
          if (meta_ptr >= meta_end) begin
            meta_active <= 1'b0;
            dstate      <= DS_IDLE;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= meta_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            meta_ptr     <= meta_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            if (!meta_byte_hi) begin
              meta_lo_b    <= vram_rdata_i;
              meta_byte_hi <= 1'b1;
            end else begin
              meta_byte_hi <= 1'b0;
              case (meta_word_idx[1:0])
                2'd0: begin
                  meta_op <= c_meta_w16;
                  if (c_meta_w16 == 16'hFFFF) begin
                    meta_active <= 1'b0;
                    dstate      <= DS_IDLE;
                  end else begin
                    meta_word_idx <= 16'd1;
                  end
                end
                2'd1: begin meta_npts <= c_meta_w16; meta_word_idx <= 16'd2; end
                2'd2: begin meta_nint <= c_meta_w16; meta_word_idx <= 16'd3; end
                default: begin
                  meta_sub      <= c_meta_w16;
                  meta_word_idx <= 16'd0;
                  if (meta_npts > 16'd0)      dstate <= DS_META_REC_PTS;
                  else if (meta_nint > 16'd0) dstate <= DS_META_REC_INT;
                  else                        dstate <= DS_META_EXEC;
                end
              endcase
            end
          end
        end

        // Stream record ptsin[] pairs (capped at 64 stored; remaining drained cleanly)
        DS_META_REC_PTS: begin
          if (meta_ptr >= meta_end) begin
            meta_active <= 1'b0;
            dstate      <= DS_IDLE;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= meta_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            meta_ptr     <= meta_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            if (!meta_byte_hi) begin
              meta_lo_b    <= vram_rdata_i;
              meta_byte_hi <= 1'b1;
            end else begin
              meta_byte_hi <= 1'b0;
              if (meta_word_idx[15:1] < 15'd64) begin
                if (meta_word_idx[0] == 1'b0) begin
                  meta_pts_x[meta_word_idx[6:1]] <= meta_map_x($signed(c_meta_w16), meta_scale_en, meta_min_x, meta_scale_q15, meta_off_x);
                end else begin
                  meta_pts_y[meta_word_idx[6:1]] <= meta_map_y($signed(c_meta_w16), meta_scale_en, meta_y_up, meta_min_y, meta_scale_q15, meta_off_y, meta_draw_h);
                end
              end
              if (meta_word_idx + 16'd1 >= {meta_npts[14:0], 1'b0}) begin
                meta_word_idx <= 16'd0;
                if (meta_nint > 16'd0) dstate <= DS_META_REC_INT;
                else                   dstate <= DS_META_EXEC;
              end else begin
                meta_word_idx <= meta_word_idx + 16'd1;
              end
            end
          end
        end

        // Stream record intin[] words
        DS_META_REC_INT: begin
          if (meta_ptr >= meta_end) begin
            meta_active <= 1'b0;
            dstate      <= DS_IDLE;
          end else if (!dma_req_pend) begin
            dma_vram_req  <= 1'b1;
            dma_vram_addr <= meta_ptr;
            dma_req_pend  <= 1'b1;
          end else if (vram_ack_i) begin
            meta_ptr     <= meta_ptr + 22'd1;
            dma_req_pend <= 1'b0;
            if (!meta_byte_hi) begin
              meta_lo_b    <= vram_rdata_i;
              meta_byte_hi <= 1'b1;
            end else begin
              meta_byte_hi <= 1'b0;
              if (meta_word_idx < 16'd64) meta_ints[meta_word_idx[5:0]] <= c_meta_w16;
              if (meta_word_idx + 16'd1 >= meta_nint) begin
                meta_word_idx <= 16'd0;
                step_i        <= 7'd0;
                dstate        <= DS_META_EXEC;
              end else begin
                meta_word_idx <= meta_word_idx + 16'd1;
              end
            end
          end
        end

        // Dispatch decoded .GEM Metafile record straight into GPU hardware engines!
        DS_META_EXEC: begin
          if (step_i == 7'd0) cnt_cmds <= cnt_cmds + 32'd1;
          case (meta_op[7:0])
            gem_gpu_pkg::OP_VSWR_MODE, gem_gpu_pkg::OP_VSL_TYPE, gem_gpu_pkg::OP_VSL_UDSTY, gem_gpu_pkg::OP_VSL_COLOR, gem_gpu_pkg::OP_VSL_ENDS,
            gem_gpu_pkg::OP_VSM_TYPE, gem_gpu_pkg::OP_VSM_COLOR,
            gem_gpu_pkg::OP_VSF_INTERIOR, gem_gpu_pkg::OP_VSF_STYLE, gem_gpu_pkg::OP_VSF_COLOR, gem_gpu_pkg::OP_VSF_PERIMETER,
            gem_gpu_pkg::OP_VST_FONT, gem_gpu_pkg::OP_VST_COLOR, gem_gpu_pkg::OP_VST_ROTATION, gem_gpu_pkg::OP_VST_ALIGNMENT, gem_gpu_pkg::OP_VST_EFFECTS: begin
              attr_wr_en    <= 1'b1;
              attr_op       <= meta_op[7:0];
              attr_v0       <= meta_ints[0];
              attr_v1       <= meta_ints[1];
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
            gem_gpu_pkg::OP_VSL_WIDTH: begin
              attr_wr_en    <= 1'b1;
              attr_op       <= gem_gpu_pkg::OP_VSL_WIDTH;
              attr_v0       <= (meta_pts_x[0] == 16'd0) ? 16'd1 : meta_pts_x[0];
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
            gem_gpu_pkg::OP_VST_HEIGHT: begin
              attr_wr_en    <= 1'b1;
              attr_op       <= gem_gpu_pkg::OP_VST_HEIGHT;
              attr_v0       <= (meta_pts_y[0] < 16'd8) ? 16'd8 : meta_pts_y[0];
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
            gem_gpu_pkg::OP_VS_COLOR: begin
              clut_wr_en    <= 1'b1;
              clut_wr_idx   <= meta_ints[0][7:0];
              clut_wr_rgb   <= {gem_gpu_pkg::rgb1000_to_rgb8(meta_ints[1]), gem_gpu_pkg::rgb1000_to_rgb8(meta_ints[2]), gem_gpu_pkg::rgb1000_to_rgb8(meta_ints[3])};
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
            gem_gpu_pkg::OP_VS_CLIP: begin
              attr_wr_en    <= 1'b1;
              attr_op       <= gem_gpu_pkg::OP_VS_CLIP;
              attr_v0       <= meta_ints[0];
              attr_v1       <= meta_pts_x[0];
              attr_v2       <= meta_pts_y[0];
              attr_v3       <= meta_pts_x[1];
              attr_v4       <= meta_pts_y[1];
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
            gem_gpu_pkg::OP_VR_RECFL: begin
              top_blit_start    <= 1'b1;
              top_blit_mode     <= 3'd2;
              top_blit_wr_mode  <= ctx_wr_mode;
              top_blit_fill_int <= ctx_fill_interior;
              top_blit_fill_st  <= ctx_fill_style;
              top_blit_perim    <= 1'b0;
              top_blit_solid_ov <= 1'b0;
              top_blit_fg       <= ctx_fill_color;
              top_blit_bg       <= 8'd0;
              top_blit_x0       <= meta_pts_x[0];
              top_blit_y0       <= meta_pts_y[0];
              top_blit_x1       <= meta_pts_x[1];
              top_blit_y1       <= meta_pts_y[1];
              top_blit_dbase    <= 22'd0;
              top_blit_dstride  <= reg_vram_w;
              dstate            <= DS_WAIT_ENG;
            end
            gem_gpu_pkg::OP_GDP: begin
              if (meta_sub[7:0] == gem_gpu_pkg::GDP_BAR) begin
                top_blit_start    <= 1'b1;
                top_blit_mode     <= 3'd2;
                top_blit_wr_mode  <= ctx_wr_mode;
                top_blit_fill_int <= ctx_fill_interior;
                top_blit_fill_st  <= ctx_fill_style;
                top_blit_perim    <= ctx_fill_perimeter;
                top_blit_solid_ov <= 1'b0;
                top_blit_fg       <= ctx_fill_color;
                top_blit_bg       <= 8'd0;
                top_blit_x0       <= meta_pts_x[0];
                top_blit_y0       <= meta_pts_y[0];
                top_blit_x1       <= meta_pts_x[1];
                top_blit_y1       <= meta_pts_y[1];
                top_blit_dbase    <= 22'd0;
                top_blit_dstride  <= reg_vram_w;
                dstate            <= DS_WAIT_ENG;
              end else if (meta_sub[7:0] == gem_gpu_pkg::GDP_CIRCLE) begin
                top_gdp_start <= 1'b1;
                top_gdp_sub   <= gem_gpu_pkg::GDP_CIRCLE;
                top_gdp_xc    <= meta_pts_x[0];
                top_gdp_yc    <= meta_pts_y[0];
                top_gdp_xr    <= meta_pts_x[2];
                top_gdp_yr    <= meta_pts_x[2];
                top_gdp_sang  <= 16'd0;
                top_gdp_eang  <= 16'd3600;
                dstate        <= DS_WAIT_ENG;
              end else if (meta_sub[7:0] == gem_gpu_pkg::GDP_ELLIPSE || meta_sub[7:0] == gem_gpu_pkg::GDP_RBOX || meta_sub[7:0] == gem_gpu_pkg::GDP_RFBOX) begin
                top_gdp_start <= 1'b1;
                top_gdp_sub   <= meta_sub[7:0];
                top_gdp_xc    <= meta_pts_x[0];
                top_gdp_yc    <= meta_pts_y[0];
                top_gdp_xr    <= meta_pts_x[1];
                top_gdp_yr    <= meta_pts_y[1];
                top_gdp_sang  <= 16'd0;
                top_gdp_eang  <= 16'd3600;
                dstate        <= DS_WAIT_ENG;
              end else if (meta_sub[7:0] == gem_gpu_pkg::GDP_ARC || meta_sub[7:0] == gem_gpu_pkg::GDP_PIESLICE) begin
                top_gdp_start <= 1'b1;
                top_gdp_sub   <= meta_sub[7:0];
                top_gdp_xc    <= meta_pts_x[0];
                top_gdp_yc    <= meta_pts_y[0];
                top_gdp_xr    <= meta_pts_x[3];
                top_gdp_yr    <= meta_pts_x[3];
                top_gdp_sang  <= meta_ints[0];
                top_gdp_eang  <= meta_ints[1];
                dstate        <= DS_WAIT_ENG;
              end else if (meta_sub[7:0] == gem_gpu_pkg::GDP_ELLARC || meta_sub[7:0] == gem_gpu_pkg::GDP_ELLPIE) begin
                top_gdp_start <= 1'b1;
                top_gdp_sub   <= meta_sub[7:0];
                top_gdp_xc    <= meta_pts_x[0];
                top_gdp_yc    <= meta_pts_y[0];
                top_gdp_xr    <= meta_pts_x[1];
                top_gdp_yr    <= meta_pts_y[1];
                top_gdp_sang  <= meta_ints[0];
                top_gdp_eang  <= meta_ints[1];
                dstate        <= DS_WAIT_ENG;
              end else begin
                meta_word_idx <= 16'd0;
                dstate        <= DS_META_REC_HDR;
              end
            end
            gem_gpu_pkg::OP_PLINE, gem_gpu_pkg::OP_PMARKER, gem_gpu_pkg::OP_FILLAREA: begin
              if (step_i < c_meta_pts_lim) begin
                top_lp_vtx_wr  <= 1'b1;
                top_lp_vtx_idx <= step_i[5:0];
                top_lp_vtx_x   <= meta_pts_x[step_i[5:0]];
                top_lp_vtx_y   <= meta_pts_y[step_i[5:0]];
                step_i         <= step_i + 7'd1;
              end else begin
                top_lp_start <= 1'b1;
                top_lp_kind  <= (meta_op[7:0] == gem_gpu_pkg::OP_PLINE) ? 2'd0 : ((meta_op[7:0] == gem_gpu_pkg::OP_PMARKER) ? 2'd1 : 2'd2);
                top_lp_cnt   <= c_meta_pts_lim;
                dstate       <= DS_WAIT_ENG;
              end
            end
            gem_gpu_pkg::OP_GTEXT: begin
              if (step_i < c_meta_int_lim) begin
                top_txt_chr_wr   <= 1'b1;
                top_txt_chr_idx  <= step_i[5:0];
                top_txt_chr_data <= meta_ints[step_i[5:0]][7:0];
                step_i           <= step_i + 7'd1;
              end else begin
                top_txt_start <= 1'b1;
                top_txt_just  <= 1'b0;
                top_txt_len   <= c_meta_int_lim;
                top_txt_bx    <= meta_pts_x[0];
                top_txt_by    <= meta_pts_y[0];
                dstate        <= DS_WAIT_ENG;
              end
            end
            default: begin
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end
          endcase
        end

        // Wait for launched sub-engine to complete
        DS_WAIT_ENG: begin
          if (!blt_busy && !lp_busy && !gdp_busy && !txt_busy &&
              !top_blit_start && !top_lp_start && !top_gdp_start && !top_txt_start) begin
            if (meta_active) begin
              meta_word_idx <= 16'd0;
              dstate        <= DS_META_REC_HDR;
            end else begin
              dstate        <= DS_IDLE;
            end
          end
        end

        default: dstate <= DS_IDLE;
      endcase
    end
  end

endmodule
