// Nuclide Research ||| - GEM-G1 Raster, 16-ROP Blitter, 4-Mode Expander & 16x8 Transpose DMA
// Unified pixel writeback path: EVERY pixel write to visible VRAM passes through
// gem_gpu_xform_clip's always-on hardware bounds guard + clip + 16-rect AES scissor.
//
// Modes:
//   0 (BLIT_PIXEL) : Single pixel at (x0, y0) with wr_mode (1..4)
//   1 (BLIT_SPAN)  : Horizontal span y=y0, x=x0..x1 tiled with interior/pattern/hatch/user
//   2 (BLIT_RECT)  : Filled rectangle (vr_recfl / v_bar / v_clrwk) + optional 1-px perimeter
//   3 (BLIT_OPAQUE): vro_cpyfm 16-mode ROP with 4-quadrant overlap-safe scan
//   4 (BLIT_MONO)  : vrt_cpyfm 4-mode 1-bpp monochrome-to-color expander
//   5 (BLIT_TRNFM) : vr_trnfm hardware 16x8 bit-matrix planar <-> chunky transpose DMA

module gem_gpu_rop_blitter (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Global screen geometry & LUT config
  input  logic [11:0] vram_w_i,
  input  logic [11:0] vram_h_i,
  input  logic [7:0]  plane_mask_i,
  input  logic        lut_en_i,

  // Job request handshake
  input  logic        start_i,
  output logic        busy_o,
  input  logic [2:0]  mode_i,         // 0=PIXEL, 1=SPAN, 2=RECT, 3=OPAQUE, 4=MONO, 5=TRNFM
  input  logic [3:0]  rop_op_i,       // 0..15 for vro_cpyfm
  input  logic [2:0]  wr_mode_i,      // 1..4 for PIXEL/SPAN/RECT/MONO
  input  logic [2:0]  fill_interior_i,// 0..4
  input  logic [4:0]  fill_style_i,   // 1..24 or 1..12
  input  logic        draw_perim_i,   // 1 = draw 1-px perimeter around RECT
  input  logic        solid_override_i, // 1 = ignore pattern mask (solid fg)
  input  logic [7:0]  fg_vdi_i,
  input  logic [7:0]  bg_vdi_i,

  // Coordinates / Rects (signed 16-bit for safe clipping)
  input  logic [15:0] x0_i,
  input  logic [15:0] y0_i,
  input  logic [15:0] x1_i,
  input  logic [15:0] y1_i,
  input  logic [15:0] dx0_i,          // dst x0 for BLIT_OPAQUE / BLIT_MONO
  input  logic [15:0] dy0_i,          // dst y0 for BLIT_OPAQUE / BLIT_MONO

  // Offscreen MFDB parameters (0 = visible screen VRAM)
  input  logic [21:0] src_base_i,
  input  logic [11:0] src_stride_i,   // bytes/row (or words/row * 2 for MONO)
  input  logic [21:0] dst_base_i,
  input  logic [11:0] dst_stride_i,
  input  logic [15:0] trnfm_tiles_i,  // total 16-pixel tiles for vr_trnfm
  input  logic [3:0]  trnfm_planes_i, // 1..8 planes
  input  logic        trnfm_dir_i,    // 0 = planar->chunky, 1 = chunky->planar

  // Pattern / Hatch / User Pattern ROM lookup
  output logic [4:0]  pat_style_o,
  output logic [3:0]  pat_row_o,
  input  logic [15:0] pat_data_i,
  output logic [3:0]  hatch_style_o,
  output logic [3:0]  hatch_row_o,
  input  logic [15:0] hatch_data_i,
  output logic [3:0]  udpat_row_o,
  input  logic [15:0] udpat_data_i,

  // Always-on hardware clip / bounds guard interface
  output logic [15:0] clip_px_o,
  output logic [15:0] clip_py_o,
  input  logic        clip_allow_i,

  // Unified VRAM bus master
  output logic        vram_req_o,
  output logic        vram_we_o,
  output logic [21:0] vram_addr_o,
  output logic [7:0]  vram_wdata_o,
  input  logic [7:0]  vram_rdata_i,
  input  logic        vram_ack_i,

  // Hardware telemetry pulses
  output logic        px_written_o,
  output logic        span_done_o,
  output logic        clip_rejected_o,
  output logic        blit_done_o
);
  localparam logic [2:0] M_PIXEL  = 3'd0;
  localparam logic [2:0] M_SPAN   = 3'd1;
  localparam logic [2:0] M_RECT   = 3'd2;
  localparam logic [2:0] M_OPAQUE = 3'd3;
  localparam logic [2:0] M_MONO   = 3'd4;
  localparam logic [2:0] M_TRNFM  = 3'd5;

  typedef enum logic [3:0] {
    ST_IDLE,
    ST_PAT_REQ,
    ST_PAT_WAIT,
    ST_SPAN_STEP,
    ST_SPAN_RD_WAIT,
    ST_SPAN_WR_WAIT,
    ST_BLIT_RD_SRC,
    ST_BLIT_RD_DST,
    ST_BLIT_WR_DST,
    ST_BLIT_WR_WAIT,
    ST_TRNFM_RD,
    ST_TRNFM_XPOSE,
    ST_TRNFM_WR,
    ST_PERIM_STEP
  } state_t;

  state_t state;

  // Latched job registers
  logic [2:0]  r_mode;
  logic [3:0]  r_rop;
  logic [2:0]  r_wr_mode;
  logic [2:0]  r_fill_int;
  logic [4:0]  r_fill_style;
  logic        r_draw_perim;
  logic        r_solid_ov;
  logic [7:0]  r_fg_px;
  logic [7:0]  r_bg_px;
  logic signed [15:0] r_x0, r_y0, r_x1, r_y1;
  logic signed [15:0] r_dx0, r_dy0;
  logic [21:0] r_src_base, r_dst_base;
  logic [11:0] r_src_stride, r_dst_stride;
  logic [15:0] r_trnfm_tiles;
  logic [3:0]  r_trnfm_planes;
  logic        r_trnfm_dir;

  // Active iteration state
  logic signed [15:0] cur_x, cur_y;
  logic signed [15:0] span_x0, span_x1;
  logic [15:0]        cur_pat_mask;
  logic               in_perim_pass;
  logic [1:0]         perim_edge; // 0=top, 1=bottom, 2=left, 3=right

  // Blit 4-quadrant overlap-safe iterators
  logic [15:0] blit_w, blit_h;
  logic [15:0] blit_ix, blit_iy;
  logic        blit_x_rev, blit_y_rev;
  logic [7:0]  src_px_lat;
  logic        mono_bit_lat;
  logic [21:0] dst_addr_lat;

  // Hardware 16x8 Transpose DMA buffers
  logic [15:0]  trnfm_tile_idx;
  logic [4:0]   trnfm_byte_idx;
  logic         trnfm_pending;
  logic [127:0] trnfm_in_buf;
  logic [127:0] trnfm_out_buf;

  // Active coordinate for clip check & VRAM address calculation
  logic signed [15:0] eff_px, eff_py;
  logic [21:0]        eff_dst_addr;
  logic [21:0]        eff_src_addr;

  logic [15:0] blit_sx_off, blit_sy_off;
  logic signed [15:0] blit_sx, blit_sy, blit_dx, blit_dy;
  logic               dst_is_screen;

  always_comb begin
    blit_sx_off = blit_x_rev ? (blit_w - 16'd1 - blit_ix) : blit_ix;
    blit_sy_off = blit_y_rev ? (blit_h - 16'd1 - blit_iy) : blit_iy;
    blit_sx     = r_x0 + $signed(blit_sx_off);
    blit_sy     = r_y0 + $signed(blit_sy_off);
    blit_dx     = r_dx0 + $signed(blit_sx_off);
    blit_dy     = r_dy0 + $signed(blit_sy_off);
    dst_is_screen = (r_dst_base == 22'd0);

    if (r_mode == M_OPAQUE || r_mode == M_MONO) begin
      eff_px = blit_dx;
      eff_py = blit_dy;
    end else begin
      eff_px = cur_x;
      eff_py = cur_y;
    end

    clip_px_o = eff_px;
    clip_py_o = eff_py;

    // 22-bit byte address calculation (zero divider, single multiplier)
    if (eff_px >= 16'sd0 && eff_py >= 16'sd0) begin
      eff_dst_addr = r_dst_base + ({10'd0, eff_py[11:0]} * {10'd0, r_dst_stride}) + {10'd0, eff_px[11:0]};
    end else begin
      eff_dst_addr = 22'd0;
    end

    if (r_mode == M_MONO) begin
      eff_src_addr = r_src_base + ({10'd0, blit_sy[11:0]} * {10'd0, r_src_stride}) + {13'd0, blit_sx[11:3]};
    end else begin
      eff_src_addr = r_src_base + ({10'd0, blit_sy[11:0]} * {10'd0, r_src_stride}) + {10'd0, blit_sx[11:0]};
    end

    pat_style_o   = (r_fill_style > 5'd0) ? (r_fill_style - 5'd1) : 5'd0;
    pat_row_o     = cur_y[3:0];
    hatch_style_o = (r_fill_style > 5'd0 && r_fill_style <= 5'd12) ? (r_fill_style[3:0] - 4'd1) : 4'd0;
    hatch_row_o   = cur_y[3:0];
    udpat_row_o   = cur_y[3:0];
  end

  assign busy_o = (state != ST_IDLE);

  // Selected pattern word combinational mux (after 1-cycle ROM read)
  logic [15:0] active_pat_word;
  always_comb begin
    if (r_solid_ov || in_perim_pass || r_mode == M_PIXEL) begin
      active_pat_word = 16'hFFFF;
    end else begin
      case (r_fill_int)
        gem_gpu_pkg::FIS_HOLLOW:  active_pat_word = 16'h0000;
        gem_gpu_pkg::FIS_SOLID:   active_pat_word = 16'hFFFF;
        gem_gpu_pkg::FIS_PATTERN: active_pat_word = pat_data_i;
        gem_gpu_pkg::FIS_HATCH:   active_pat_word = hatch_data_i;
        gem_gpu_pkg::FIS_USER:    active_pat_word = udpat_data_i;
        default:     active_pat_word = 16'hFFFF;
      endcase
    end
  end

  logic       cur_pat_bit;
  logic [8:0] span_wr_res;
  logic [8:0] mono_wr_res;
  logic [7:0] rop_res;

  always_comb begin
    cur_pat_bit = cur_pat_mask[4'd15 - cur_x[3:0]];
    span_wr_res = gem_gpu_pkg::wr4_eval(r_wr_mode, cur_pat_bit, r_fg_px, r_bg_px, vram_rdata_i, plane_mask_i);
    mono_wr_res = gem_gpu_pkg::wr4_eval(r_wr_mode, mono_bit_lat, r_fg_px, r_bg_px, vram_rdata_i, plane_mask_i);
    rop_res     = gem_gpu_pkg::rop16_eval(r_rop, src_px_lat, vram_rdata_i, plane_mask_i);
  end

  // Helper: does destination pixel pass bounds+clip check?
  logic dst_pixel_ok;
  always_comb begin
    if (dst_is_screen) begin
      dst_pixel_ok = clip_allow_i;
    end else begin
      dst_pixel_ok = (eff_px >= 16'sd0) && (eff_py >= 16'sd0) &&
                     (eff_px < $signed({4'd0, r_dst_stride}));
    end
  end

  // Sorted rectangle bounds on start
  logic signed [15:0] sx0_s, sy0_s, sx1_s, sy1_s;
  always_comb begin
    sx0_s = ($signed(x0_i) <= $signed(x1_i)) ? $signed(x0_i) : $signed(x1_i);
    sx1_s = ($signed(x0_i) <= $signed(x1_i)) ? $signed(x1_i) : $signed(x0_i);
    sy0_s = ($signed(y0_i) <= $signed(y1_i)) ? $signed(y0_i) : $signed(y1_i);
    sy1_s = ($signed(y0_i) <= $signed(y1_i)) ? $signed(y1_i) : $signed(y0_i);
  end

  // Hardware 16x8 Transpose combinational wires
  logic [127:0] xpose_p2c_wire;
  logic [127:0] xpose_c2p_wire;
  assign xpose_p2c_wire = gem_gpu_pkg::transpose_p2c_16x8(trnfm_in_buf);
  assign xpose_c2p_wire = gem_gpu_pkg::transpose_c2p_16x8(trnfm_in_buf);

  // Plane stride in bytes for vr_trnfm: each plane has trnfm_tiles * 2 bytes
  logic [21:0] trnfm_plane_stride;
  assign trnfm_plane_stride = {5'd0, r_trnfm_tiles, 1'b0};

  logic [4:0] trnfm_rd_count;
  logic [4:0] trnfm_wr_count;
  always_comb begin
    if (r_trnfm_dir == 1'b0) begin
      // Planar -> Chunky: read nplanes*2 bytes, write 16 bytes
      trnfm_rd_count = {r_trnfm_planes, 1'b0};
      trnfm_wr_count = 5'd16;
    end else begin
      // Chunky -> Planar: read 16 bytes, write nplanes*2 bytes
      trnfm_rd_count = 5'd16;
      trnfm_wr_count = {r_trnfm_planes, 1'b0};
    end
  end

  logic [21:0] trnfm_cur_rd_addr;
  logic [21:0] trnfm_cur_wr_addr;
  always_comb begin
    if (r_trnfm_dir == 1'b0) begin
      // Planar read: plane = trnfm_byte_idx[3:1], hi/lo byte = trnfm_byte_idx[0] (MSB-first word)
      trnfm_cur_rd_addr = r_src_base +
                          ({19'd0, trnfm_byte_idx[3:1]} * trnfm_plane_stride) +
                          {5'd0, trnfm_tile_idx, 1'b0} +
                          {21'd0, trnfm_byte_idx[0]};
      trnfm_cur_wr_addr = r_dst_base + {2'd0, trnfm_tile_idx, 4'd0} + {17'd0, trnfm_byte_idx};
    end else begin
      trnfm_cur_rd_addr = r_src_base + {2'd0, trnfm_tile_idx, 4'd0} + {17'd0, trnfm_byte_idx};
      trnfm_cur_wr_addr = r_dst_base +
                          ({19'd0, trnfm_byte_idx[3:1]} * trnfm_plane_stride) +
                          {5'd0, trnfm_tile_idx, 1'b0} +
                          {21'd0, trnfm_byte_idx[0]};
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      state           <= ST_IDLE;
      r_mode          <= M_PIXEL;
      r_rop           <= gem_gpu_pkg::ROP_S_ONLY;
      r_wr_mode       <= gem_gpu_pkg::WR_REPLACE;
      r_fill_int      <= gem_gpu_pkg::FIS_SOLID;
      r_fill_style    <= 5'd1;
      r_draw_perim    <= 1'b0;
      r_solid_ov      <= 1'b0;
      r_fg_px         <= 8'h0F;
      r_bg_px         <= 8'h00;
      r_x0            <= 16'sd0;
      r_y0            <= 16'sd0;
      r_x1            <= 16'sd0;
      r_y1            <= 16'sd0;
      r_dx0           <= 16'sd0;
      r_dy0           <= 16'sd0;
      r_src_base      <= 22'd0;
      r_dst_base      <= 22'd0;
      r_src_stride    <= 12'd640;
      r_dst_stride    <= 12'd640;
      r_trnfm_tiles   <= 16'd0;
      r_trnfm_planes  <= 4'd4;
      r_trnfm_dir     <= 1'b0;
      cur_x           <= 16'sd0;
      cur_y           <= 16'sd0;
      span_x0         <= 16'sd0;
      span_x1         <= 16'sd0;
      cur_pat_mask    <= 16'hFFFF;
      in_perim_pass   <= 1'b0;
      perim_edge      <= 2'd0;
      blit_w          <= 16'd0;
      blit_h          <= 16'd0;
      blit_ix         <= 16'd0;
      blit_iy         <= 16'd0;
      blit_x_rev      <= 1'b0;
      blit_y_rev      <= 1'b0;
      src_px_lat      <= 8'd0;
      mono_bit_lat    <= 1'b0;
      dst_addr_lat    <= 22'd0;
      trnfm_tile_idx  <= 16'd0;
      trnfm_byte_idx  <= 5'd0;
      trnfm_pending   <= 1'b0;
      trnfm_in_buf    <= 128'd0;
      trnfm_out_buf   <= 128'd0;
      vram_req_o      <= 1'b0;
      vram_we_o       <= 1'b0;
      vram_addr_o     <= 22'd0;
      vram_wdata_o    <= 8'd0;
      px_written_o    <= 1'b0;
      span_done_o     <= 1'b0;
      clip_rejected_o <= 1'b0;
      blit_done_o     <= 1'b0;
    end else begin
      vram_req_o      <= 1'b0;
      vram_we_o       <= 1'b0;
      px_written_o    <= 1'b0;
      span_done_o     <= 1'b0;
      clip_rejected_o <= 1'b0;
      blit_done_o     <= 1'b0;

      case (state)
        ST_IDLE: begin
          if (start_i) begin
            r_mode         <= mode_i;
            r_rop          <= rop_op_i;
            r_wr_mode      <= wr_mode_i;
            r_fill_int     <= fill_interior_i;
            r_fill_style   <= fill_style_i;
            r_draw_perim   <= draw_perim_i;
            r_solid_ov     <= solid_override_i;
            r_fg_px        <= gem_gpu_pkg::vdi_idx_to_hw_px(fg_vdi_i, lut_en_i);
            r_bg_px        <= gem_gpu_pkg::vdi_idx_to_hw_px(bg_vdi_i, lut_en_i);
            r_src_base     <= src_base_i;
            r_dst_base     <= dst_base_i;
            r_src_stride   <= (src_stride_i == 12'd0) ? vram_w_i : src_stride_i;
            r_dst_stride   <= (dst_stride_i == 12'd0) ? vram_w_i : dst_stride_i;
            r_trnfm_tiles  <= trnfm_tiles_i;
            r_trnfm_planes <= (trnfm_planes_i == 4'd0 || trnfm_planes_i > 4'd8) ? 4'd4 : trnfm_planes_i;
            r_trnfm_dir    <= trnfm_dir_i;
            in_perim_pass  <= 1'b0;
            perim_edge     <= 2'd0;

            case (mode_i)
              M_PIXEL: begin
                r_x0         <= $signed(x0_i);
                r_y0         <= $signed(y0_i);
                r_x1         <= $signed(x0_i);
                r_y1         <= $signed(y0_i);
                cur_x        <= $signed(x0_i);
                cur_y        <= $signed(y0_i);
                span_x0      <= $signed(x0_i);
                span_x1      <= $signed(x0_i);
                cur_pat_mask <= 16'hFFFF;
                state        <= ST_SPAN_STEP;
              end
              M_SPAN: begin
                r_x0    <= sx0_s;
                r_x1    <= sx1_s;
                r_y0    <= $signed(y0_i);
                r_y1    <= $signed(y0_i);
                span_x0 <= sx0_s;
                span_x1 <= sx1_s;
                cur_x   <= sx0_s;
                cur_y   <= $signed(y0_i);
                state   <= ST_PAT_REQ;
              end
              M_RECT: begin
                r_x0    <= sx0_s;
                r_x1    <= sx1_s;
                r_y0    <= sy0_s;
                r_y1    <= sy1_s;
                span_x0 <= sx0_s;
                span_x1 <= sx1_s;
                cur_x   <= sx0_s;
                cur_y   <= sy0_s;
                state   <= ST_PAT_REQ;
              end
              M_OPAQUE, M_MONO: begin
                r_x0       <= sx0_s;
                r_y0       <= sy0_s;
                r_x1       <= sx1_s;
                r_y1       <= sy1_s;
                r_dx0      <= $signed(dx0_i);
                r_dy0      <= $signed(dy0_i);
                blit_w     <= (sx1_s - sx0_s) + 16'd1;
                blit_h     <= (sy1_s - sy0_s) + 16'd1;
                blit_ix    <= 16'd0;
                blit_iy    <= 16'd0;
                // 4-quadrant overlap-safe scan direction when src and dst share buffer
                if (src_base_i == dst_base_i && mode_i == M_OPAQUE) begin
                  blit_y_rev <= ($signed(dy0_i) > sy0_s);
                  blit_x_rev <= ($signed(dx0_i) > sx0_s);
                end else begin
                  blit_y_rev <= 1'b0;
                  blit_x_rev <= 1'b0;
                end
                state      <= ST_BLIT_RD_SRC;
              end
              M_TRNFM: begin
                trnfm_tile_idx <= 16'd0;
                trnfm_byte_idx <= 5'd0;
                trnfm_pending  <= 1'b0;
                trnfm_in_buf   <= 128'd0;
                if (trnfm_tiles_i == 16'd0) begin
                  blit_done_o <= 1'b1;
                  state       <= ST_IDLE;
                end else begin
                  state       <= ST_TRNFM_RD;
                end
              end
              default: state <= ST_IDLE;
            endcase
          end
        end

        // Present cur_y to synchronous ROMs, then sample on next cycle
        ST_PAT_REQ: begin
          state <= ST_PAT_WAIT;
        end

        // Latch synchronous ROM lookup (pat_rom / hatch_rom)
        ST_PAT_WAIT: begin
          cur_pat_mask <= active_pat_word;
          // Fast-clamp horizontal span X to visible screen [0, vram_w-1] when safe
          if (span_x1 < 16'sd0 || span_x0 >= $signed({4'd0, vram_w_i}) ||
              cur_y < 16'sd0 || cur_y >= $signed({4'd0, vram_h_i})) begin
            // Entire span outside visible VRAM
            clip_rejected_o <= 1'b1;
            if (r_mode == M_RECT && !in_perim_pass && cur_y < r_y1) begin
              cur_y <= cur_y + 16'sd1;
              cur_x <= span_x0;
              state <= ST_PAT_REQ;
            end else if (r_mode == M_RECT && !in_perim_pass && r_draw_perim) begin
              in_perim_pass <= 1'b1;
              perim_edge    <= 2'd0;
              cur_pat_mask  <= 16'hFFFF;
              cur_x         <= r_x0;
              cur_y         <= r_y0;
              state         <= ST_PERIM_STEP;
            end else begin
              span_done_o <= 1'b1;
              state       <= ST_IDLE;
            end
          end else begin
            cur_x <= (span_x0 < 16'sd0) ? 16'sd0 : span_x0;
            span_x1 <= (span_x1 >= $signed({4'd0, vram_w_i})) ? ($signed({4'd0, vram_w_i}) - 16'sd1) : span_x1;
            state <= ST_SPAN_STEP;
          end
        end

        // Emit pixel in active span/pixel
        ST_SPAN_STEP: begin
          if (!dst_pixel_ok) begin
            clip_rejected_o <= 1'b1;
            if (cur_x < span_x1) begin
              cur_x <= cur_x + 16'sd1;
            end else begin
              span_done_o <= 1'b1;
              if (r_mode == M_RECT && !in_perim_pass && cur_y < r_y1) begin
                cur_y   <= cur_y + 16'sd1;
                span_x0 <= r_x0;
                span_x1 <= r_x1;
                state   <= ST_PAT_REQ;
              end else if (r_mode == M_RECT && !in_perim_pass && r_draw_perim) begin
                in_perim_pass <= 1'b1;
                perim_edge    <= 2'd0;
                cur_pat_mask  <= 16'hFFFF;
                cur_x         <= r_x0;
                cur_y         <= r_y0;
                state         <= ST_PERIM_STEP;
              end else begin
                state <= ST_IDLE;
              end
            end
          end else if (r_wr_mode == gem_gpu_pkg::WR_XOR) begin
            // Need Read-Modify-Write for XOR
            dst_addr_lat <= eff_dst_addr;
            vram_req_o   <= 1'b1;
            vram_we_o    <= 1'b0;
            vram_addr_o  <= eff_dst_addr;
            state        <= ST_SPAN_RD_WAIT;
          end else begin
            // Direct write (no VRAM read needed for REPLACE / TRANS / ERASE!)
            if (span_wr_res[8]) begin
              vram_req_o   <= 1'b1;
              vram_we_o    <= 1'b1;
              vram_addr_o  <= eff_dst_addr;
              vram_wdata_o <= span_wr_res[7:0];
              px_written_o <= 1'b1;
              state        <= ST_SPAN_WR_WAIT;
            end else begin
              if (cur_x < span_x1) begin
                cur_x <= cur_x + 16'sd1;
              end else begin
                span_done_o <= 1'b1;
                if (r_mode == M_RECT && !in_perim_pass && cur_y < r_y1) begin
                  cur_y   <= cur_y + 16'sd1;
                  span_x0 <= r_x0;
                  span_x1 <= r_x1;
                  state   <= ST_PAT_REQ;
                end else if (r_mode == M_RECT && !in_perim_pass && r_draw_perim) begin
                  in_perim_pass <= 1'b1;
                  perim_edge    <= 2'd0;
                  cur_pat_mask  <= 16'hFFFF;
                  cur_x         <= r_x0;
                  cur_y         <= r_y0;
                  state         <= ST_PERIM_STEP;
                end else begin
                  state <= ST_IDLE;
                end
              end
            end
          end
        end

        ST_SPAN_RD_WAIT: begin
          if (vram_ack_i) begin
            if (span_wr_res[8]) begin
              vram_req_o   <= 1'b1;
              vram_we_o    <= 1'b1;
              vram_addr_o  <= dst_addr_lat;
              vram_wdata_o <= span_wr_res[7:0];
              px_written_o <= 1'b1;
              state        <= ST_SPAN_WR_WAIT;
            end else begin
              if (in_perim_pass) begin
                state <= ST_PERIM_STEP;
              end else if (cur_x < span_x1) begin
                cur_x <= cur_x + 16'sd1;
                state <= ST_SPAN_STEP;
              end else begin
                span_done_o <= 1'b1;
                if (r_mode == M_RECT && cur_y < r_y1) begin
                  cur_y   <= cur_y + 16'sd1;
                  span_x0 <= r_x0;
                  span_x1 <= r_x1;
                  state   <= ST_PAT_REQ;
                end else if (r_mode == M_RECT && r_draw_perim) begin
                  in_perim_pass <= 1'b1;
                  perim_edge    <= 2'd0;
                  cur_pat_mask  <= 16'hFFFF;
                  cur_x         <= r_x0;
                  cur_y         <= r_y0;
                  state         <= ST_PERIM_STEP;
                end else begin
                  state <= ST_IDLE;
                end
              end
            end
          end
        end

        ST_SPAN_WR_WAIT: begin
          if (vram_ack_i) begin
            if (in_perim_pass) begin
              // Advance perimeter edge cursor
              if (perim_edge == 2'd0) begin
                if (cur_x < r_x1) begin
                  cur_x <= cur_x + 16'sd1;
                  state <= ST_PERIM_STEP;
                end else begin
                  perim_edge <= 2'd1;
                  cur_x      <= r_x0;
                  cur_y      <= r_y1;
                  state      <= ST_PERIM_STEP;
                end
              end else if (perim_edge == 2'd1) begin
                if (cur_x < r_x1) begin
                  cur_x <= cur_x + 16'sd1;
                  state <= ST_PERIM_STEP;
                end else begin
                  perim_edge <= 2'd2;
                  cur_x      <= r_x0;
                  cur_y      <= r_y0 + 16'sd1;
                  state      <= ST_PERIM_STEP;
                end
              end else if (perim_edge == 2'd2) begin
                if (cur_y < r_y1 - 16'sd1) begin
                  cur_y <= cur_y + 16'sd1;
                  state <= ST_PERIM_STEP;
                end else begin
                  perim_edge <= 2'd3;
                  cur_x      <= r_x1;
                  cur_y      <= r_y0 + 16'sd1;
                  state      <= ST_PERIM_STEP;
                end
              end else begin
                if (cur_y < r_y1 - 16'sd1) begin
                  cur_y <= cur_y + 16'sd1;
                  state <= ST_PERIM_STEP;
                end else begin
                  state <= ST_IDLE;
                end
              end
            end else if (cur_x < span_x1) begin
              cur_x <= cur_x + 16'sd1;
              state <= ST_SPAN_STEP;
            end else begin
              span_done_o <= 1'b1;
              if (r_mode == M_RECT && cur_y < r_y1) begin
                cur_y   <= cur_y + 16'sd1;
                span_x0 <= r_x0;
                span_x1 <= r_x1;
                state   <= ST_PAT_REQ;
              end else if (r_mode == M_RECT && r_draw_perim) begin
                in_perim_pass <= 1'b1;
                perim_edge    <= 2'd0;
                cur_pat_mask  <= 16'hFFFF;
                cur_x         <= r_x0;
                cur_y         <= r_y0;
                state         <= ST_PERIM_STEP;
              end else begin
                state <= ST_IDLE;
              end
            end
          end
        end

        // 1-px perimeter outline pass for v_bar (respects vsf_perimeter & clip)
        ST_PERIM_STEP: begin
          if ((perim_edge == 2'd2 || perim_edge == 2'd3) && (r_y1 - r_y0 <= 16'sd1)) begin
            state <= ST_IDLE;
          end else if (!dst_pixel_ok) begin
            clip_rejected_o <= 1'b1;
            // Skip clipped pixel along perimeter
            if (perim_edge == 2'd0) begin
              if (cur_x < r_x1) cur_x <= cur_x + 16'sd1;
              else begin perim_edge <= 2'd1; cur_x <= r_x0; cur_y <= r_y1; end
            end else if (perim_edge == 2'd1) begin
              if (cur_x < r_x1) cur_x <= cur_x + 16'sd1;
              else begin perim_edge <= 2'd2; cur_x <= r_x0; cur_y <= r_y0 + 16'sd1; end
            end else if (perim_edge == 2'd2) begin
              if (cur_y < r_y1 - 16'sd1) cur_y <= cur_y + 16'sd1;
              else begin perim_edge <= 2'd3; cur_x <= r_x1; cur_y <= r_y0 + 16'sd1; end
            end else begin
              if (cur_y < r_y1 - 16'sd1) cur_y <= cur_y + 16'sd1;
              else state <= ST_IDLE;
            end
          end else if (r_wr_mode == gem_gpu_pkg::WR_XOR) begin
            dst_addr_lat <= eff_dst_addr;
            vram_req_o   <= 1'b1;
            vram_we_o    <= 1'b0;
            vram_addr_o  <= eff_dst_addr;
            state        <= ST_SPAN_RD_WAIT;
          end else if (r_wr_mode == gem_gpu_pkg::WR_ERASE) begin
            // Reverse Transparent writes only on mask_bit == 0; perimeter has mask_bit == 1 -> no write!
            if (perim_edge == 2'd0) begin
              if (cur_x < r_x1) cur_x <= cur_x + 16'sd1;
              else begin perim_edge <= 2'd1; cur_x <= r_x0; cur_y <= r_y1; end
            end else if (perim_edge == 2'd1) begin
              if (cur_x < r_x1) cur_x <= cur_x + 16'sd1;
              else begin perim_edge <= 2'd2; cur_x <= r_x0; cur_y <= r_y0 + 16'sd1; end
            end else if (perim_edge == 2'd2) begin
              if (cur_y < r_y1 - 16'sd1) cur_y <= cur_y + 16'sd1;
              else begin perim_edge <= 2'd3; cur_x <= r_x1; cur_y <= r_y0 + 16'sd1; end
            end else begin
              if (cur_y < r_y1 - 16'sd1) cur_y <= cur_y + 16'sd1;
              else state <= ST_IDLE;
            end
          end else begin
            vram_req_o   <= 1'b1;
            vram_we_o    <= 1'b1;
            vram_addr_o  <= eff_dst_addr;
            vram_wdata_o <= r_fg_px & plane_mask_i;
            px_written_o <= 1'b1;
            state        <= ST_SPAN_WR_WAIT;
          end
        end

        // vro_cpyfm (16-ROP) & vrt_cpyfm (4-mode mono) read source
        ST_BLIT_RD_SRC: begin
          if (!dst_pixel_ok) begin
            clip_rejected_o <= 1'b1;
            if (blit_ix + 16'd1 < blit_w) begin
              blit_ix <= blit_ix + 16'd1;
            end else if (blit_iy + 16'd1 < blit_h) begin
              blit_ix <= 16'd0;
              blit_iy <= blit_iy + 16'd1;
            end else begin
              blit_done_o <= 1'b1;
              state       <= ST_IDLE;
            end
          end else begin
            dst_addr_lat <= eff_dst_addr;
            vram_req_o   <= 1'b1;
            vram_we_o    <= 1'b0;
            vram_addr_o  <= eff_src_addr;
            state        <= ST_BLIT_RD_DST;
          end
        end

        // Latch source pixel/bit and read destination pixel
        ST_BLIT_RD_DST: begin
          if (vram_ack_i) begin
            src_px_lat   <= vram_rdata_i;
            mono_bit_lat <= vram_rdata_i[3'd7 - blit_sx[2:0]];
            vram_req_o   <= 1'b1;
            vram_we_o    <= 1'b0;
            vram_addr_o  <= dst_addr_lat;
            state        <= ST_BLIT_WR_DST;
          end
        end

        // Evaluate 16-ROP or 4-Mode Mono ALU and write destination pixel
        ST_BLIT_WR_DST: begin
          if (vram_ack_i) begin
            if (r_mode == M_OPAQUE) begin
              vram_req_o   <= 1'b1;
              vram_we_o    <= 1'b1;
              vram_addr_o  <= dst_addr_lat;
              vram_wdata_o <= rop_res;
              px_written_o <= 1'b1;
              state        <= ST_BLIT_WR_WAIT;
            end else if (mono_wr_res[8]) begin
              vram_req_o   <= 1'b1;
              vram_we_o    <= 1'b1;
              vram_addr_o  <= dst_addr_lat;
              vram_wdata_o <= mono_wr_res[7:0];
              px_written_o <= 1'b1;
              state        <= ST_BLIT_WR_WAIT;
            end else begin
              // Unwritten transparent pixel: advance immediately
              if (blit_ix + 16'd1 < blit_w) begin
                blit_ix <= blit_ix + 16'd1;
                state   <= ST_BLIT_RD_SRC;
              end else if (blit_iy + 16'd1 < blit_h) begin
                blit_ix <= 16'd0;
                blit_iy <= blit_iy + 16'd1;
                state   <= ST_BLIT_RD_SRC;
              end else begin
                blit_done_o <= 1'b1;
                state       <= ST_IDLE;
              end
            end
          end
        end

        ST_BLIT_WR_WAIT: begin
          if (vram_ack_i) begin
            if (blit_ix + 16'd1 < blit_w) begin
              blit_ix <= blit_ix + 16'd1;
              state   <= ST_BLIT_RD_SRC;
            end else if (blit_iy + 16'd1 < blit_h) begin
              blit_ix <= 16'd0;
              blit_iy <= blit_iy + 16'd1;
              state   <= ST_BLIT_RD_SRC;
            end else begin
              blit_done_o <= 1'b1;
              state       <= ST_IDLE;
            end
          end
        end

        // Hardware 16x8 Bit-Matrix Planar-Transpose DMA (vr_trnfm)
        ST_TRNFM_RD: begin
          if (!trnfm_pending) begin
            vram_req_o    <= 1'b1;
            vram_we_o     <= 1'b0;
            vram_addr_o   <= trnfm_cur_rd_addr;
            trnfm_pending <= 1'b1;
          end else if (vram_ack_i) begin
            trnfm_pending <= 1'b0;
            if (r_trnfm_dir == 1'b0) begin
              // Big-endian standard planar 16-bit word: byte 0 = [15:8], byte 1 = [7:0]
              if (trnfm_byte_idx[0] == 1'b0) begin
                trnfm_in_buf[{trnfm_byte_idx[3:1], 4'd8} +: 8] <= vram_rdata_i;
              end else begin
                trnfm_in_buf[{trnfm_byte_idx[3:1], 4'd0} +: 8] <= vram_rdata_i;
              end
            end else begin
              trnfm_in_buf[{trnfm_byte_idx[3:0], 3'd0} +: 8] <= vram_rdata_i;
            end

            if (trnfm_byte_idx + 5'd1 < trnfm_rd_count) begin
              trnfm_byte_idx <= trnfm_byte_idx + 5'd1;
            end else begin
              state <= ST_TRNFM_XPOSE;
            end
          end
        end

        // Single-cycle 16x8 bit-matrix systolic transpose
        ST_TRNFM_XPOSE: begin
          trnfm_out_buf  <= (r_trnfm_dir == 1'b0) ? xpose_p2c_wire : xpose_c2p_wire;
          trnfm_byte_idx <= 5'd0;
          trnfm_pending  <= 1'b0;
          state          <= ST_TRNFM_WR;
        end

        ST_TRNFM_WR: begin
          if (!trnfm_pending) begin
            vram_req_o    <= 1'b1;
            vram_we_o     <= 1'b1;
            vram_addr_o   <= trnfm_cur_wr_addr;
            trnfm_pending <= 1'b1;
            if (r_trnfm_dir == 1'b0) begin
              vram_wdata_o <= trnfm_out_buf[{trnfm_byte_idx[3:0], 3'd0} +: 8];
            end else begin
              if (trnfm_byte_idx[0] == 1'b0) begin
                vram_wdata_o <= trnfm_out_buf[{trnfm_byte_idx[3:1], 4'd8} +: 8];
              end else begin
                vram_wdata_o <= trnfm_out_buf[{trnfm_byte_idx[3:1], 4'd0} +: 8];
              end
            end
          end else if (vram_ack_i) begin
            trnfm_pending <= 1'b0;
            px_written_o  <= 1'b1;
            if (trnfm_byte_idx + 5'd1 < trnfm_wr_count) begin
              trnfm_byte_idx <= trnfm_byte_idx + 5'd1;
            end else if (trnfm_tile_idx + 16'd1 < r_trnfm_tiles) begin
              trnfm_tile_idx <= trnfm_tile_idx + 16'd1;
              trnfm_byte_idx <= 5'd0;
              trnfm_in_buf   <= 128'd0;
              state          <= ST_TRNFM_RD;
            end else begin
              blit_done_o <= 1'b1;
              state       <= ST_IDLE;
            end
          end
        end

        default: state <= ST_IDLE;
      endcase
    end
  end

endmodule
