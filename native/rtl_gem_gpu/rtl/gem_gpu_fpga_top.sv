// Nuclide Research ||| - GEM-G1 Lattice ECP5-85F CABGA756 Board-Level FPGA Top Wrapper
// Instantiates the full unmodified gem_gpu_top silicon core behind a 160-pin FPGA I/O
// pinout (160 / 365 TRELLIS_IO = 43.8% on LFE5U-85F-6BG756C):
//   - 32-bit BAR0 MMIO bus (commands via REG_CMD_PUSH_LO/HI, all 6 perf counters, CLUT,
//     cursor control, capability ROM work_out[57], endian control via REG_CTRL[3])
//   - Unified 4 MiB byte-addressable VRAM bus master
//   - Live on-chip CRTC VGA/RGB888 scanout with internal crtc_x/crtc_y -> cursor overlay
//   - Status & IRQ lines (busy_o, irq_o)
//
// Zero core logic trimmed: every engine, FIFO, 16-slot context SRAM, 16-ROP blitter,
// 16x8 transpose DMA, AET polygon filler, 24x24->48-bit GDP curve engine, 6-effect text
// ALU, .GEM v400 metafile DMA, CRTC, cursor, and CLUT RAMDAC remain 100% live.

module gem_gpu_fpga_top (
  input  logic        clk_i,
  input  logic        rst_ni,

  // 32-bit BAR0 / MMIO Slave Bus
  input  logic        mmio_valid_i,
  input  logic        mmio_we_i,
  input  logic [11:0] mmio_addr_i,
  input  logic [31:0] mmio_wdata_i,
  output logic [31:0] mmio_rdata_o,
  output logic        mmio_ready_o,

  // Unified External VRAM Master Bus (4 MiB)
  output logic        vram_req_o,
  output logic        vram_we_o,
  output logic [21:0] vram_addr_o,
  output logic [7:0]  vram_wdata_o,
  input  logic [7:0]  vram_rdata_i,
  input  logic        vram_ack_i,

  // Live CRTC VGA / 24-bit RGB888 RAMDAC Scanout
  input  logic [7:0]  scan_vram_px_i,
  output logic [23:0] scan_rgb_o,
  output logic        scan_cursor_hit_o,
  output logic        crtc_hsync_o,
  output logic        crtc_vsync_o,
  output logic        crtc_de_o,

  // Status & Interrupt
  output logic        busy_o,
  output logic        irq_o
);

  logic [11:0] crtc_x_w;
  logic [11:0] crtc_y_w;

  // Unused direct testbench-only taps (all reachable via BAR0 MMIO REG_PERF_* / REG_CMD_PUSH_*)
  logic        unused_cmd_ready;
  logic [6:0]  unused_fifo_level;
  logic [31:0] unused_perf_cycles;
  logic [31:0] unused_perf_cmds;
  logic [31:0] unused_perf_pixels;
  logic [31:0] unused_perf_spans;
  logic [31:0] unused_perf_clips;
  logic [31:0] unused_perf_blits;
  logic [7:0]  unused_const_mask;

  gem_gpu_top #(
    .DEFAULT_VRAM_W (640),
    .DEFAULT_VRAM_H (480)
  ) u_core (
    .clk_i                 (clk_i),
    .rst_ni                (rst_ni),
    .mmio_valid_i          (mmio_valid_i),
    .mmio_we_i             (mmio_we_i),
    .mmio_addr_i           (mmio_addr_i),
    .mmio_wdata_i          (mmio_wdata_i),
    .mmio_rdata_o          (mmio_rdata_o),
    .mmio_ready_o          (mmio_ready_o),
    .cmd_valid_i           (1'b0),
    .cmd_word_i            (64'd0),
    .cmd_ready_o           (unused_cmd_ready),
    .host_big_endian_i     (1'b0),
    .vram_req_o            (vram_req_o),
    .vram_we_o             (vram_we_o),
    .vram_addr_o           (vram_addr_o),
    .vram_wdata_o          (vram_wdata_o),
    .vram_rdata_i          (vram_rdata_i),
    .vram_ack_i            (vram_ack_i),
    .scan_x_i              (crtc_x_w),
    .scan_y_i              (crtc_y_w),
    .scan_vram_px_i        (scan_vram_px_i),
    .scan_rgb_o            (scan_rgb_o),
    .scan_cursor_hit_o     (scan_cursor_hit_o),
    .crtc_x_o              (crtc_x_w),
    .crtc_y_o              (crtc_y_w),
    .crtc_hsync_o          (crtc_hsync_o),
    .crtc_vsync_o          (crtc_vsync_o),
    .crtc_de_o             (crtc_de_o),
    .busy_o                (busy_o),
    .irq_o                 (irq_o),
    .fifo_level_o          (unused_fifo_level),
    .perf_cycles_o         (unused_perf_cycles),
    .perf_cmds_o           (unused_perf_cmds),
    .perf_pixels_o         (unused_perf_pixels),
    .perf_spans_o          (unused_perf_spans),
    .perf_clips_o          (unused_perf_clips),
    .perf_blits_o          (unused_perf_blits),
    .constitutional_mask_o (unused_const_mask)
  );

endmodule
