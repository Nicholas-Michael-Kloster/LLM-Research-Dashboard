// Nuclide Research ||| - GEM-G1 Hardware VDI GPU Canonical Package
// Grounded in Balma & Fitler (1986), "Programmer's Guide to GEM" (SYBEX)
// and native/c99/gem_vdi.h + native/c99/gem_gpu_abi.h.

package gem_gpu_pkg;

  // ABI Identity & Hard-Locked Non-Clinical Constitutional Invariants
  localparam logic [31:0] GEM_GPU_MAGIC              = 32'h47505531; // "GPU1"
  localparam logic [31:0] GEM_GPU_ABI_VERSION        = 32'h00010000; // v1.0.0
  localparam logic [7:0]  GEM_GPU_CONSTITUTIONAL_MASK = 8'h09;
  localparam logic        GEM_ADVISORY_ONLY          = 1'b1;
  localparam logic        GEM_CLINICAL_ACTION_AUTH   = 1'b0;
  localparam logic        GEM_CURE_CLAIM             = 1'b0;
  localparam logic        GEM_WET_LAB_REQUIRED       = 1'b1;
  localparam logic        GEM_SENTIENCE_CLAIMED      = 1'b0;
  localparam logic        GEM_ZOE_CLONE_CLAIMED      = 1'b0;
  localparam logic        GEM_L5_AGI_QUALIFIED       = 1'b0;

  // Canonical GEM VDI Opcodes (Balma & Fitler Ch. 3 & App. B)
  localparam logic [7:0] OP_NOP           = 8'd0;
  localparam logic [7:0] OP_OPNWK         = 8'd1;
  localparam logic [7:0] OP_CLSWK         = 8'd2;
  localparam logic [7:0] OP_CLRWK         = 8'd3;
  localparam logic [7:0] OP_UPDWK         = 8'd4;
  localparam logic [7:0] OP_PLINE         = 8'd6;
  localparam logic [7:0] OP_PMARKER       = 8'd7;
  localparam logic [7:0] OP_GTEXT         = 8'd8;
  localparam logic [7:0] OP_FILLAREA      = 8'd9;
  localparam logic [7:0] OP_GDP           = 8'd11;
  localparam logic [7:0] OP_VST_HEIGHT    = 8'd12;
  localparam logic [7:0] OP_VST_ROTATION  = 8'd13;
  localparam logic [7:0] OP_VS_COLOR      = 8'd14;
  localparam logic [7:0] OP_VSL_TYPE      = 8'd15;
  localparam logic [7:0] OP_VSL_WIDTH     = 8'd16;
  localparam logic [7:0] OP_VSL_COLOR     = 8'd17;
  localparam logic [7:0] OP_VSM_TYPE      = 8'd18;
  localparam logic [7:0] OP_VSM_HEIGHT    = 8'd19;
  localparam logic [7:0] OP_VSM_COLOR     = 8'd20;
  localparam logic [7:0] OP_VST_FONT      = 8'd21;
  localparam logic [7:0] OP_VST_COLOR     = 8'd22;
  localparam logic [7:0] OP_VSF_INTERIOR  = 8'd23;
  localparam logic [7:0] OP_VSF_STYLE     = 8'd24;
  localparam logic [7:0] OP_VSF_COLOR     = 8'd25;
  localparam logic [7:0] OP_VSWR_MODE     = 8'd32;
  localparam logic [7:0] OP_VST_ALIGNMENT = 8'd39;
  localparam logic [7:0] OP_OPNVWK        = 8'd100;
  localparam logic [7:0] OP_CLSVWK        = 8'd101;
  localparam logic [7:0] OP_VQ_EXTND      = 8'd102;
  localparam logic [7:0] OP_VSF_PERIMETER = 8'd104;
  localparam logic [7:0] OP_V_GET_PIXEL   = 8'd105;
  localparam logic [7:0] OP_VST_EFFECTS   = 8'd106;
  localparam logic [7:0] OP_VSL_ENDS      = 8'd108;
  localparam logic [7:0] OP_VRO_CPYFM     = 8'd109;
  localparam logic [7:0] OP_VR_TRNFM      = 8'd110;
  localparam logic [7:0] OP_VSC_FORM      = 8'd111;
  localparam logic [7:0] OP_VSF_UDPAT     = 8'd112;
  localparam logic [7:0] OP_VSL_UDSTY     = 8'd113;
  localparam logic [7:0] OP_VR_RECFL      = 8'd114;
  localparam logic [7:0] OP_VRT_CPYFM     = 8'd121;
  localparam logic [7:0] OP_V_SHOW_C      = 8'd122;
  localparam logic [7:0] OP_V_HIDE_C      = 8'd123;
  localparam logic [7:0] OP_VS_CLIP       = 8'd129;

  // GEM-G1 Hardware-Native Extensions (AES Scissor, Metafile DMA, HW Cursor)
  localparam logic [7:0] OP_GPU_CLIP_LIST = 8'hF0;
  localparam logic [7:0] OP_GPU_EXEC_META = 8'hF1;
  localparam logic [7:0] OP_GPU_CURSOR_POS= 8'hF2;
  localparam logic [7:0] OP_GPU_CURSOR_ROW= 8'hF3;

  // GDP Sub-Opcodes (Opcode 11, contrl[5])
  localparam logic [7:0] GDP_BAR          = 8'd1;
  localparam logic [7:0] GDP_ARC          = 8'd2;
  localparam logic [7:0] GDP_PIESLICE     = 8'd3;
  localparam logic [7:0] GDP_CIRCLE       = 8'd4;
  localparam logic [7:0] GDP_ELLIPSE      = 8'd5;
  localparam logic [7:0] GDP_ELLARC       = 8'd6;
  localparam logic [7:0] GDP_ELLPIE       = 8'd7;
  localparam logic [7:0] GDP_RBOX         = 8'd8;
  localparam logic [7:0] GDP_RFBOX        = 8'd9;
  localparam logic [7:0] GDP_JUSTIFIED    = 8'd10;

  // Writing Modes (vswr_mode, Balma & Fitler Table 3.5)
  localparam logic [2:0] WR_REPLACE       = 3'd1;
  localparam logic [2:0] WR_TRANS         = 3'd2;
  localparam logic [2:0] WR_XOR           = 3'd3;
  localparam logic [2:0] WR_ERASE         = 3'd4;

  // Fill Interiors (vsf_interior, Table 3.13)
  localparam logic [2:0] FIS_HOLLOW       = 3'd0;
  localparam logic [2:0] FIS_SOLID        = 3'd1;
  localparam logic [2:0] FIS_PATTERN      = 3'd2;
  localparam logic [2:0] FIS_HATCH        = 3'd3;
  localparam logic [2:0] FIS_USER         = 3'd4;

  // Line End Styles (vsl_ends)
  localparam logic [1:0] LE_SQUARED       = 2'd0;
  localparam logic [1:0] LE_ARROWED       = 2'd1;
  localparam logic [1:0] LE_ROUNDED       = 2'd2;

  // Text Effects Bitmask (vst_effects, Table 3.10)
  localparam logic [5:0] TF_THICKENED     = 6'h01;
  localparam logic [5:0] TF_LIGHT         = 6'h02;
  localparam logic [5:0] TF_SKEWED        = 6'h04;
  localparam logic [5:0] TF_UNDERLINED    = 6'h08;
  localparam logic [5:0] TF_OUTLINED      = 6'h10;
  localparam logic [5:0] TF_SHADOWED      = 6'h20;

  // All 16 Canonical GEM vro_cpyfm ROP Modes
  // Note: Fixes SYBEX 1986 Table 3.16 p.231 erratum (Mode 8 = NOR, Mode 14 = NAND).
  localparam logic [3:0] ROP_ALL_WHITE    = 4'd0;
  localparam logic [3:0] ROP_S_AND_D      = 4'd1;
  localparam logic [3:0] ROP_S_AND_NOTD   = 4'd2;
  localparam logic [3:0] ROP_S_ONLY       = 4'd3;
  localparam logic [3:0] ROP_NOTS_AND_D   = 4'd4;
  localparam logic [3:0] ROP_D_ONLY       = 4'd5;
  localparam logic [3:0] ROP_S_XOR_D      = 4'd6;
  localparam logic [3:0] ROP_S_OR_D       = 4'd7;
  localparam logic [3:0] ROP_NOT_SORD     = 4'd8;   // ~(S | D) NOR
  localparam logic [3:0] ROP_NOT_SXORD    = 4'd9;   // ~(S ^ D) XNOR
  localparam logic [3:0] ROP_D_INVERT     = 4'd10;  // ~D
  localparam logic [3:0] ROP_S_OR_NOTD    = 4'd11;  // S | ~D
  localparam logic [3:0] ROP_NOT_S        = 4'd12;  // ~S
  localparam logic [3:0] ROP_NOTS_OR_D    = 4'd13;  // ~S | D
  localparam logic [3:0] ROP_NOT_SANDD    = 4'd14;  // ~(S & D) NAND
  localparam logic [3:0] ROP_ALL_BLACK    = 4'd15;

  // MMIO / BAR0 Register Offsets (matches native/c99/gem_gpu_abi.h)
  localparam logic [11:0] REG_MAGIC       = 12'h000;
  localparam logic [11:0] REG_ABI_VER     = 12'h004;
  localparam logic [11:0] REG_STATUS      = 12'h008;
  localparam logic [11:0] REG_CTRL        = 12'h00C;
  localparam logic [11:0] REG_VRAM_W      = 12'h010;
  localparam logic [11:0] REG_VRAM_H      = 12'h014;
  localparam logic [11:0] REG_ASPECT_Q8   = 12'h018;
  localparam logic [11:0] REG_PLANE_MASK  = 12'h01C;
  localparam logic [11:0] REG_CURSOR_XY   = 12'h020;
  localparam logic [11:0] REG_CURSOR_CTRL = 12'h024;
  localparam logic [11:0] REG_CMD_PUSH_LO = 12'h028;
  localparam logic [11:0] REG_CMD_PUSH_HI = 12'h02C;
  localparam logic [11:0] REG_PERF_CYCLES = 12'h040;
  localparam logic [11:0] REG_PERF_CMDS   = 12'h044;
  localparam logic [11:0] REG_PERF_PIXELS = 12'h048;
  localparam logic [11:0] REG_PERF_SPANS  = 12'h04C;
  localparam logic [11:0] REG_PERF_CLIPS  = 12'h050;
  localparam logic [11:0] REG_PERF_BLITS  = 12'h054;
  localparam logic [11:0] REG_LAST_PIXEL  = 12'h058;
  localparam logic [11:0] REG_CONST_MASK  = 12'h05C;

  // Balma & Fitler Tables 3.14-3.15: Bijective VDI Color Index <-> Hardware Pixel Code
  // 0 (White) -> 0x00, 1 (Black) -> 0x0F so 4-plane XOR with Black inverts all 4 bitplanes.
  function automatic logic [7:0] vdi_idx_to_hw_px(input logic [7:0] idx, input logic lut_en);
    begin
      if (!lut_en || idx[7:4] != 4'h0) begin
        vdi_idx_to_hw_px = idx;
      end else begin
        case (idx[3:0])
          4'd0:  vdi_idx_to_hw_px = 8'h00; // White
          4'd1:  vdi_idx_to_hw_px = 8'h0F; // Black
          4'd2:  vdi_idx_to_hw_px = 8'h01; // Red
          4'd3:  vdi_idx_to_hw_px = 8'h02; // Green
          4'd4:  vdi_idx_to_hw_px = 8'h04; // Blue
          4'd5:  vdi_idx_to_hw_px = 8'h06; // Cyan
          4'd6:  vdi_idx_to_hw_px = 8'h03; // Yellow
          4'd7:  vdi_idx_to_hw_px = 8'h05; // Magenta
          4'd8:  vdi_idx_to_hw_px = 8'h07; // Light Gray
          4'd9:  vdi_idx_to_hw_px = 8'h08; // Dark Gray
          4'd10: vdi_idx_to_hw_px = 8'h09; // Light Red
          4'd11: vdi_idx_to_hw_px = 8'h0A; // Light Green
          4'd12: vdi_idx_to_hw_px = 8'h0C; // Light Blue
          4'd13: vdi_idx_to_hw_px = 8'h0E; // Light Cyan
          4'd14: vdi_idx_to_hw_px = 8'h0B; // Light Yellow
          4'd15: vdi_idx_to_hw_px = 8'h0D; // Light Magenta
          default: vdi_idx_to_hw_px = idx;
        endcase
      end
    end
  endfunction

  function automatic logic [7:0] hw_px_to_vdi_idx(input logic [7:0] px, input logic lut_en);
    begin
      if (!lut_en || px[7:4] != 4'h0) begin
        hw_px_to_vdi_idx = px;
      end else begin
        case (px[3:0])
          4'h0: hw_px_to_vdi_idx = 8'd0;
          4'h1: hw_px_to_vdi_idx = 8'd2;
          4'h2: hw_px_to_vdi_idx = 8'd3;
          4'h3: hw_px_to_vdi_idx = 8'd6;
          4'h4: hw_px_to_vdi_idx = 8'd4;
          4'h5: hw_px_to_vdi_idx = 8'd7;
          4'h6: hw_px_to_vdi_idx = 8'd5;
          4'h7: hw_px_to_vdi_idx = 8'd8;
          4'h8: hw_px_to_vdi_idx = 8'd9;
          4'h9: hw_px_to_vdi_idx = 8'd10;
          4'hA: hw_px_to_vdi_idx = 8'd11;
          4'hB: hw_px_to_vdi_idx = 8'd14;
          4'hC: hw_px_to_vdi_idx = 8'd12;
          4'hD: hw_px_to_vdi_idx = 8'd15;
          4'hE: hw_px_to_vdi_idx = 8'd13;
          4'hF: hw_px_to_vdi_idx = 8'd1;
          default: hw_px_to_vdi_idx = px;
        endcase
      end
    end
  endfunction

  // Combinational 16-Mode Boolean ROP ALU (plane-by-plane on chunky 8-bpp pixels)
  function automatic logic [7:0] rop16_eval(
    input logic [3:0] op,
    input logic [7:0] s,
    input logic [7:0] d,
    input logic [7:0] pmask
  );
    logic [7:0] res;
    begin
      case (op)
        ROP_ALL_WHITE:  res = 8'h00;
        ROP_S_AND_D:    res = s & d;
        ROP_S_AND_NOTD: res = s & (~d);
        ROP_S_ONLY:     res = s;
        ROP_NOTS_AND_D: res = (~s) & d;
        ROP_D_ONLY:     res = d;
        ROP_S_XOR_D:    res = s ^ d;
        ROP_S_OR_D:     res = s | d;
        ROP_NOT_SORD:   res = ~(s | d);
        ROP_NOT_SXORD:  res = ~(s ^ d);
        ROP_D_INVERT:   res = ~d;
        ROP_S_OR_NOTD:  res = s | (~d);
        ROP_NOT_S:      res = ~s;
        ROP_NOTS_OR_D:  res = (~s) | d;
        ROP_NOT_SANDD:  res = ~(s & d);
        ROP_ALL_BLACK:  res = 8'hFF;
        default:        res = d;
      endcase
      rop16_eval = res & pmask;
    end
  endfunction

  // Combinational 4-Mode Writing / Mono Expander ALU
  // Returns {write_en, out_pixel[7:0]}
  function automatic logic [8:0] wr4_eval(
    input logic [2:0] mode,
    input logic       mask_bit,
    input logic [7:0] fg,
    input logic [7:0] bg,
    input logic [7:0] dst,
    input logic [7:0] pmask
  );
    logic       wen;
    logic [7:0] opx;
    begin
      wen = 1'b0;
      opx = dst;
      case (mode)
        WR_REPLACE: begin
          wen = 1'b1;
          opx = (mask_bit ? fg : bg) & pmask;
        end
        WR_TRANS: begin
          wen = mask_bit;
          opx = fg & pmask;
        end
        WR_XOR: begin
          wen = mask_bit;
          opx = (dst ^ fg) & pmask;
        end
        WR_ERASE: begin
          wen = ~mask_bit;
          opx = fg & pmask;
        end
        default: begin
          wen = 1'b1;
          opx = (mask_bit ? fg : bg) & pmask;
        end
      endcase
      wr4_eval = {wen, opx};
    end
  endfunction

  // Hardware 16x8 Bit-Matrix Transpose: Planar (8 x 16b) -> Chunky (16 x 8b)
  // planes_in[p*16 +: 16] is 16-pixel MSB-first plane p (p=0..7)
  // out[px*8 +: 8] is 8-bit chunky pixel px (px=0..15, px=0 is leftmost bit 15)
  function automatic logic [127:0] transpose_p2c_16x8(input logic [127:0] planes_in);
    integer px, pl;
    logic [127:0] out_v;
    begin
      out_v = 128'd0;
      for (px = 0; px < 16; px = px + 1) begin
        for (pl = 0; pl < 8; pl = pl + 1) begin
          out_v[px * 8 + pl] = planes_in[pl * 16 + (15 - px)];
        end
      end
      transpose_p2c_16x8 = out_v;
    end
  endfunction

  // Hardware 16x8 Bit-Matrix Transpose: Chunky (16 x 8b) -> Planar (8 x 16b)
  // Exact combinational involution: transpose_c2p_16x8(transpose_p2c_16x8(X)) == X
  function automatic logic [127:0] transpose_c2p_16x8(input logic [127:0] chunky_in);
    integer px, pl;
    logic [127:0] out_v;
    begin
      out_v = 128'd0;
      for (pl = 0; pl < 8; pl = pl + 1) begin
        for (px = 0; px < 16; px = px + 1) begin
          out_v[pl * 16 + (15 - px)] = chunky_in[px * 8 + pl];
        end
      end
      transpose_c2p_16x8 = out_v;
    end
  endfunction

  // Zero-divider exact fixed-point RGB 0..1000 -> 0..255 (0 mismatches over 0..1000)
  function automatic logic [7:0] rgb1000_to_rgb8(input logic [15:0] v);
    logic [15:0] cl;
    logic [31:0] prod;
    begin
      cl   = (v > 16'd1000) ? 16'd1000 : v;
      prod = ({16'd0, cl} * 32'd267387) + 32'd524288;
      rgb1000_to_rgb8 = prod[27:20];
    end
  endfunction

endpackage
