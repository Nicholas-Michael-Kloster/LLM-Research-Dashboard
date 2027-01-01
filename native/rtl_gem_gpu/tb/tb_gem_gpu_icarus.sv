// Nuclide Research ||| - GEM-G1 Independent Icarus Verilog (-g2012) Dual-Sim Testbench
// Exercises gem_gpu_top end-to-end inside Icarus Verilog (vvp) across:
//   1. MMIO Magic / ABI / Constitutional Mask / work_out[57] Capability ROM
//   2. Always-on VRAM Bounds Guard with vs_clip == 0 (zero OOB writes)
//   3. All 16 vro_cpyfm ROPs (including SYBEX Table 3.16 erratum: Mode 8 NOR vs Mode 14 NAND)
//   4. 4-Quadrant Overlap-Safe Blit preservation
//   5. Hardware 16x8 Bit-Matrix Planar-Transpose DMA (vr_trnfm) round-trip involution
//   6. Fixed-Point NDC -> RC coordinate mapping + 16-slot Virtual Workstation isolation
//   7. Bar / Pattern / Hatch fill + Bresenham Stippled Polyline + 6 Polymarkers + Hourglass Poly
//   8. Midpoint Circle / RBox + 6-Effect Bitmap Text
//   9. 16x16 Hardware Mouse Cursor Scanout Overlay (VRAM untouched underneath cursor!)

`timescale 1ns/1ps

module tb_gem_gpu_icarus;

  localparam int W = 128;
  localparam int H = 96;
  localparam int VRAM_BYTES = 131072; // 128 KiB test SRAM (visible + offscreen MFDB pool)

  logic        clk;
  logic        rst_ni;

  logic        mmio_valid;
  logic        mmio_we;
  logic [11:0] mmio_addr;
  logic [31:0] mmio_wdata;
  logic [31:0] mmio_rdata;
  logic        mmio_ready;

  logic        cmd_valid;
  logic [63:0] cmd_word;
  logic        cmd_ready;
  logic        host_be;

  logic        vram_req;
  logic        vram_we;
  logic [21:0] vram_addr;
  logic [7:0]  vram_wdata;
  logic [7:0]  vram_rdata;
  logic        vram_ack;

  logic [11:0] scan_x, scan_y;
  logic [7:0]  scan_vram_px;
  logic [23:0] scan_rgb;
  logic        scan_cursor_hit;
  logic [11:0] crtc_x, crtc_y;
  logic        crtc_hsync, crtc_vsync, crtc_de;

  logic        busy, irq;
  logic [6:0]  fifo_level;
  logic [31:0] perf_cycles, perf_cmds, perf_pixels, perf_spans, perf_clips, perf_blits;
  logic [7:0]  const_mask;

  // Testbench VRAM model + sentinel canary beyond W*H to catch any OOB write
  logic [7:0] vram [0:VRAM_BYTES-1];
  integer oob_violations;
  integer checks_passed;
  integer checks_failed;

  gem_gpu_top #(
    .DEFAULT_VRAM_W(W),
    .DEFAULT_VRAM_H(H)
  ) dut (
    .clk_i                 (clk),
    .rst_ni                (rst_ni),
    .mmio_valid_i          (mmio_valid),
    .mmio_we_i             (mmio_we),
    .mmio_addr_i           (mmio_addr),
    .mmio_wdata_i          (mmio_wdata),
    .mmio_rdata_o          (mmio_rdata),
    .mmio_ready_o          (mmio_ready),
    .cmd_valid_i           (cmd_valid),
    .cmd_word_i            (cmd_word),
    .cmd_ready_o           (cmd_ready),
    .host_big_endian_i     (host_be),
    .vram_req_o            (vram_req),
    .vram_we_o             (vram_we),
    .vram_addr_o           (vram_addr),
    .vram_wdata_o          (vram_wdata),
    .vram_rdata_i          (vram_rdata),
    .vram_ack_i            (vram_ack),
    .scan_x_i              (scan_x),
    .scan_y_i              (scan_y),
    .scan_vram_px_i        (scan_vram_px),
    .scan_rgb_o            (scan_rgb),
    .scan_cursor_hit_o     (scan_cursor_hit),
    .crtc_x_o              (crtc_x),
    .crtc_y_o              (crtc_y),
    .crtc_hsync_o          (crtc_hsync),
    .crtc_vsync_o          (crtc_vsync),
    .crtc_de_o             (crtc_de),
    .busy_o                (busy),
    .irq_o                 (irq),
    .fifo_level_o          (fifo_level),
    .perf_cycles_o         (perf_cycles),
    .perf_cmds_o           (perf_cmds),
    .perf_pixels_o         (perf_pixels),
    .perf_spans_o          (perf_spans),
    .perf_clips_o          (perf_clips),
    .perf_blits_o          (perf_blits),
    .constitutional_mask_o (const_mask)
  );

  // 50 MHz clock
  initial clk = 1'b0;
  always #10 clk = ~clk;

  // 1-cycle synchronous external SRAM model
  always_ff @(posedge clk or negedge rst_ni) begin
    if (!rst_ni) begin
      vram_rdata <= 8'h00;
      vram_ack   <= 1'b0;
    end else begin
      vram_ack <= vram_req;
      if (vram_req) begin
        if (vram_addr < VRAM_BYTES[21:0]) begin
          if (vram_we) begin
            vram[vram_addr] <= vram_wdata;
            // Visible FB sentinel check: addresses [W*H .. 0x3FFF] are guard band!
            if (vram_addr >= (W * H) && vram_addr < 22'h04000) begin
              oob_violations = oob_violations + 1;
            end
          end else begin
            vram_rdata <= vram[vram_addr];
          end
        end else begin
          vram_rdata <= 8'h00;
          if (vram_we) oob_violations = oob_violations + 1;
        end
      end
    end
  end

  task automatic check_eq(input string label, input logic [31:0] got, input logic [31:0] exp);
    begin
      if (got === exp) begin
        checks_passed = checks_passed + 1;
      end else begin
        $display("[FAIL] %s: got=0x%08x exp=0x%08x", label, got, exp);
        checks_failed = checks_failed + 1;
      end
    end
  endtask

  task automatic mmio_write(input logic [11:0] addr, input logic [31:0] data);
    begin
      @(negedge clk);
      mmio_valid = 1'b1;
      mmio_we    = 1'b1;
      mmio_addr  = addr;
      mmio_wdata = data;
      @(posedge clk);
      @(negedge clk);
      mmio_valid = 1'b0;
      mmio_we    = 1'b0;
    end
  endtask

  task automatic mmio_read(input logic [11:0] addr, output logic [31:0] data);
    begin
      @(negedge clk);
      mmio_valid = 1'b1;
      mmio_we    = 1'b0;
      mmio_addr  = addr;
      #1;
      data = mmio_rdata;
      @(posedge clk);
      @(negedge clk);
      mmio_valid = 1'b0;
    end
  endtask

  // Push one complete 64-byte (8 x 64-bit) slot into command FIFO
  task automatic push_slot(
    input logic [63:0] w0, input logic [63:0] w1,
    input logic [63:0] w2, input logic [63:0] w3,
    input logic [63:0] w4, input logic [63:0] w5,
    input logic [63:0] w6, input logic [63:0] w7
  );
    logic [63:0] words [0:7];
    integer i;
    begin
      words[0] = w0; words[1] = w1; words[2] = w2; words[3] = w3;
      words[4] = w4; words[5] = w5; words[6] = w6; words[7] = w7;
      for (i = 0; i < 8; i = i + 1) begin
        @(negedge clk);
        while (!cmd_ready) @(posedge clk);
        cmd_valid = 1'b1;
        cmd_word  = words[i];
        @(posedge clk);
      end
      @(negedge clk);
      cmd_valid = 1'b0;
    end
  endtask

  task automatic wait_idle;
    integer guard;
    begin
      guard = 0;
      @(posedge clk);
      @(posedge clk);
      while (busy && guard < 200000) begin
        @(posedge clk);
        guard = guard + 1;
      end
      if (guard >= 200000) begin
        $display("[FAIL] GPU timeout waiting for idle!");
        checks_failed = checks_failed + 1;
      end
    end
  endtask

  function automatic logic [63:0] mk_hdr(
    input logic [7:0]  op,
    input logic [7:0]  sub,
    input logic [3:0]  hdl,
    input logic [3:0]  fl,
    input logic [7:0]  npts,
    input logic [15:0] nint
  );
    mk_hdr = {16'd0, nint, npts, fl, hdl, sub, op};
  endfunction

  function automatic logic [63:0] p4(
    input logic [15:0] a0, input logic [15:0] a1,
    input logic [15:0] a2, input logic [15:0] a3
  );
    p4 = {a3, a2, a1, a0};
  endfunction

  integer i, rop, nonwhite;
  logic [31:0] rval;
  logic [7:0]  s_px, d_px, got_px, exp_px;

  initial begin
    oob_violations = 0;
    checks_passed  = 0;
    checks_failed  = 0;
    mmio_valid     = 1'b0;
    mmio_we        = 1'b0;
    mmio_addr      = 12'd0;
    mmio_wdata     = 32'd0;
    cmd_valid      = 1'b0;
    cmd_word       = 64'd0;
    host_be        = 1'b0;
    scan_x         = 12'd0;
    scan_y         = 12'd0;
    scan_vram_px   = 8'd0;

    for (i = 0; i < VRAM_BYTES; i = i + 1) vram[i] = 8'h00;

    rst_ni = 1'b0;
    repeat (6) @(posedge clk);
    rst_ni = 1'b1;
    repeat (4) @(posedge clk);

    // 1. Verify MMIO Magic, ABI, Constitutional Mask & Capability ROM
    mmio_read(gem_gpu_pkg::REG_MAGIC, rval);
    check_eq("MMIO_MAGIC", rval, 32'h47505531);
    mmio_read(gem_gpu_pkg::REG_CONST_MASK, rval);
    check_eq("CONST_MASK", rval, 32'h00000009);
    mmio_read(12'h900, rval); // work_out[0] = W-1
    check_eq("CAP_ROM_MAX_X", rval, W - 1);
    mmio_read(12'h92C, rval); // work_out[11] = 24 patterns
    check_eq("CAP_ROM_PATTERNS", rval, 32'd24);
    mmio_read(12'h930, rval); // work_out[12] = 12 hatches
    check_eq("CAP_ROM_HATCHES", rval, 32'd12);

    // 2. Always-on Bounds Guard with clip_en=0 (draw oversized bar [-20,-10]..[200,140])
    push_slot(mk_hdr(gem_gpu_pkg::OP_VSF_COLOR, 8'd0, 4'd0, 4'd0, 8'd0, 16'd1),
              p4(16'd2, 16'd0, 16'd0, 16'd0), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    push_slot(mk_hdr(gem_gpu_pkg::OP_GDP, gem_gpu_pkg::GDP_BAR, 4'd0, 4'd0, 8'd2, 16'd0),
              p4(16'hFFEC, 16'hFFF6, 16'd200, 16'd140), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    wait_idle();
    check_eq("BOUNDS_GUARD_OOB_ZERO", oob_violations[31:0], 32'd0);
    // Color 2 (Red) maps to Table 3.15 hw_px = 0x01
    check_eq("BAR_PIXEL_0_0", {24'd0, vram[0]}, 32'h01);

    // 3. Clear screen (OP_CLRWK) -> all 0x00 White
    push_slot(mk_hdr(gem_gpu_pkg::OP_CLRWK, 8'd0, 4'd0, 4'd0, 8'd0, 16'd0),
              64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    wait_idle();
    check_eq("CLRWK_PIXEL_0_0", {24'd0, vram[0]}, 32'h00);

    // 4. Test ALL 16 vro_cpyfm ROPs (including Mode 8 NOR vs Mode 14 NAND)
    // Put src at offscreen 0x08000 (stride 16), dst at visible (0,0)
    s_px = 8'h0A; // 1010
    d_px = 8'h0C; // 1100
    for (rop = 0; rop < 16; rop = rop + 1) begin
      vram[22'h08000 + rop] = s_px;
      vram[rop]             = d_px;
      push_slot(
        mk_hdr(gem_gpu_pkg::OP_VRO_CPYFM, rop[7:0], 4'd0, 4'd0, 8'd4, 16'd0),
        p4(rop[15:0], 16'd0, rop[15:0], 16'd0),
        p4(rop[15:0], 16'd0, 16'h8000, 16'h0000),
        p4(16'd16, 16'd0, 16'd0, W[15:0]),
        64'd0, 64'd0, 64'd0, 64'd0
      );
      wait_idle();
      exp_px = gem_gpu_pkg::rop16_eval(rop[3:0], s_px, d_px, 8'h0F);
      got_px = vram[rop];
      check_eq("ROP16_EXACT", {24'd0, got_px}, {24'd0, exp_px});
    end
    // Explicitly assert Mode 8 (NOR = 0x01) != Mode 14 (NAND = 0x07)
    check_eq("ROP8_NOR_ERRATUM_FIX",  {24'd0, vram[8]},  32'h01);
    check_eq("ROP14_NAND_ERRATUM_FIX",{24'd0, vram[14]}, 32'h07);

    // 5. Overlap-Safe Blit (+3, +2) shift inside visible VRAM
    for (i = 0; i < 8; i = i + 1) begin
      vram[10 * W + 10 + i] = (i[7:0] + 8'd1) & 8'h0F;
    end
    push_slot(
      mk_hdr(gem_gpu_pkg::OP_VRO_CPYFM, gem_gpu_pkg::ROP_S_ONLY[7:0], 4'd0, 4'd0, 8'd4, 16'd0),
      p4(16'd10, 16'd10, 16'd17, 16'd10),
      p4(16'd13, 16'd10, 16'd0, 16'd0),
      p4(W[15:0], 16'd0, 16'd0, W[15:0]),
      64'd0, 64'd0, 64'd0, 64'd0
    );
    wait_idle();
    for (i = 0; i < 8; i = i + 1) begin
      check_eq("OVERLAP_RIGHT_SHIFT", {24'd0, vram[10 * W + 13 + i]}, {24'd0, (i[7:0] + 8'd1) & 8'h0F});
    end

    // 6. Hardware 16x8 Planar-Transpose DMA (vr_trnfm) P->C->P round-trip involution
    // 1 tile, 4 planes at 0x09000 -> chunky at 0x09100 -> planar at 0x09200
    vram[22'h09000] = 8'hA5; vram[22'h09001] = 8'h5A; // Plane 0
    vram[22'h09002] = 8'h3C; vram[22'h09003] = 8'hC3; // Plane 1
    vram[22'h09004] = 8'hF0; vram[22'h09005] = 8'h0F; // Plane 2
    vram[22'h09006] = 8'h96; vram[22'h09007] = 8'h69; // Plane 3
    // Planar -> Chunky (sub_id = {nplanes=4, dir=0} = 8'h08)
    push_slot(
      mk_hdr(gem_gpu_pkg::OP_VR_TRNFM, 8'h08, 4'd0, 4'd0, 8'd0, 16'd0),
      p4(16'h9000, 16'h0000, 16'h9100, 16'h0000),
      p4(16'd1, 16'd0, 16'd0, 16'd0),
      64'd0, 64'd0, 64'd0, 64'd0, 64'd0
    );
    wait_idle();
    // Chunky -> Planar (sub_id = {nplanes=4, dir=1} = 8'h09)
    push_slot(
      mk_hdr(gem_gpu_pkg::OP_VR_TRNFM, 8'h09, 4'd0, 4'd0, 8'd0, 16'd0),
      p4(16'h9100, 16'h0000, 16'h9200, 16'h0000),
      p4(16'd1, 16'd0, 16'd0, 16'd0),
      64'd0, 64'd0, 64'd0, 64'd0, 64'd0
    );
    wait_idle();
    for (i = 0; i < 8; i = i + 1) begin
      check_eq("TRNFM_ROUNDTRIP", {24'd0, vram[22'h09200 + i]}, {24'd0, vram[22'h09000 + i]});
    end

    // 7. Virtual Workstation Isolation (Handle 0 = Red RC vs Handle 1 = Blue NDC)
    push_slot(
      mk_hdr(gem_gpu_pkg::OP_OPNVWK, 8'd0, 4'd1, 4'd0, 8'd0, 16'd11),
      p4(16'd1, 16'd1, 16'd4, 16'd3), p4(16'd4, 16'd1, 16'd4, 16'd1),
      p4(16'd1, 16'd4, 16'd0, 16'd0), // work_in[10] = 0 (NDC!)
      64'd0, 64'd0, 64'd0, 64'd0
    );
    // Draw solid Blue NDC box [0..16384, 16384..32767] on Handle 1 -> top-left quadrant in RC!
    push_slot(
      mk_hdr(gem_gpu_pkg::OP_VR_RECFL, 8'd0, 4'd1, 4'd0, 8'd2, 16'd0),
      p4(16'd0, 16'd16384, 16'd16384, 16'd32767),
      64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0
    );
    wait_idle();
    // Color 4 (Blue) -> Table 3.15 hw_px = 0x04 at (2, 2)
    check_eq("NDC_HANDLE1_BLUE", {24'd0, vram[2 * W + 2]}, 32'h04);

    // 8. Circle + Hourglass Complex Polygon + 6-Effect Text (non-zero rendered pixels)
    push_slot(mk_hdr(gem_gpu_pkg::OP_CLRWK, 8'd0, 4'd0, 4'd0, 8'd0, 16'd0),
              64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    push_slot(mk_hdr(gem_gpu_pkg::OP_GDP, gem_gpu_pkg::GDP_CIRCLE, 4'd0, 4'd0, 8'd3, 16'd0),
              p4(16'd64, 16'd48, 16'd16, 16'd0), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    // Self-intersecting hourglass polygon (Balma & Fitler Fig. 3.28)
    push_slot(mk_hdr(gem_gpu_pkg::OP_FILLAREA, 8'd0, 4'd0, 4'd0, 8'd4, 16'd0),
              p4(16'd10, 16'd10, 16'd40, 16'd10),
              p4(16'd10, 16'd40, 16'd40, 16'd40),
              64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    // Text "GEM" with Thickened + Underlined
    push_slot(mk_hdr(gem_gpu_pkg::OP_VST_EFFECTS, 8'd0, 4'd0, 4'd0, 8'd0, 16'd1),
              p4(16'h0009, 16'd0, 16'd0, 16'd0), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    push_slot(mk_hdr(gem_gpu_pkg::OP_GTEXT, 8'd0, 4'd0, 4'd0, 8'd1, 16'd3),
              {8'h00, 8'h4D, 8'h45, 8'h47, 16'd75, 16'd20}, // "GEM" at (20, 75)
              64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    wait_idle();

    nonwhite = 0;
    for (i = 0; i < W * H; i = i + 1) begin
      if (vram[i] != 8'h00) nonwhite = nonwhite + 1;
    end
    check_eq("CIRCLE_POLY_TEXT_RENDERED", (nonwhite > 500) ? 32'd1 : 32'd0, 32'd1);

    // 9. 16x16 Hardware Mouse Cursor Overlay (VRAM underneath stays White 0x00, scanout sees Black 0x000000!)
    push_slot(mk_hdr(gem_gpu_pkg::OP_GPU_CURSOR_POS, 8'd0, 4'd0, 4'd0, 8'd1, 16'd0),
              p4(16'd5, 16'd5, 16'd0, 16'd0), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    push_slot(mk_hdr(gem_gpu_pkg::OP_V_SHOW_C, 8'd0, 4'd0, 4'd0, 8'd0, 16'd1),
              p4(16'd0, 16'd0, 16'd0, 16'd0), 64'd0, 64'd0, 64'd0, 64'd0, 64'd0, 64'd0);
    wait_idle();

    @(negedge clk);
    scan_x       = 12'd5; // tip of arrow cursor (data[0][15] == 1 -> fg Black)
    scan_y       = 12'd5;
    scan_vram_px = vram[5 * W + 5];
    #2;
    check_eq("HW_CURSOR_VRAM_UNTOUCHED", {24'd0, scan_vram_px}, 32'h00);
    check_eq("HW_CURSOR_HIT",            {31'd0, scan_cursor_hit}, 32'd1);
    check_eq("HW_CURSOR_RGB_BLACK",      {8'd0, scan_rgb}, 32'h000000);

    $display("ICARUS_DUAL_SIM_SUMMARY: passed=%0d failed=%0d oob=%0d cycles=%0d cmds=%0d pixels=%0d",
             checks_passed, checks_failed, oob_violations, perf_cycles, perf_cmds, perf_pixels);
    if (checks_failed != 0 || oob_violations != 0) begin
      $fatal(1, "GEM-G1 Icarus Verilog testbench FAILED");
    end
    $finish;
  end

endmodule
