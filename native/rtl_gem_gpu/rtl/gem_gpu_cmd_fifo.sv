// Nuclide Research ||| - GEM-G1 Command Ring FIFO & 8086/68000 Endian Bridge
// 64-entry x 64-bit synchronous FIFO with optional 16-bit halfword byte-swap
// (solves Balma & Fitler Ch. 6 p. 364 Intel 8086 LE vs Motorola 68000 BE mismatch).

module gem_gpu_cmd_fifo #(
  parameter int DEPTH = 64
) (
  input  logic        clk_i,
  input  logic        rst_ni,
  input  logic        flush_i,
  input  logic        host_big_endian_i,

  input  logic        wr_en_i,
  input  logic [63:0] wr_data_i,
  output logic        full_o,

  input  logic        rd_en_i,
  output logic [63:0] rd_data_o,
  output logic        empty_o,
  output logic [6:0]  level_o
);

  localparam int ADDR_W = 6; // 2^6 = 64 entries

  logic [63:0] mem [0:DEPTH-1];
  logic [ADDR_W-1:0] wr_ptr;
  logic [ADDR_W-1:0] rd_ptr;
  logic [ADDR_W:0]   count;

  logic [63:0] wr_swapped;
  logic        do_wr;
  logic        do_rd;

  // Swap bytes inside each 16-bit WORD when ingesting 68000 big-endian streams
  always_comb begin
    if (host_big_endian_i) begin
      wr_swapped = {
        wr_data_i[55:48], wr_data_i[63:56],
        wr_data_i[39:32], wr_data_i[47:40],
        wr_data_i[23:16], wr_data_i[31:24],
        wr_data_i[7:0],   wr_data_i[15:8]
      };
    end else begin
      wr_swapped = wr_data_i;
    end
  end

  assign full_o    = (count == DEPTH[ADDR_W:0]);
  assign empty_o   = (count == 7'd0);
  assign level_o   = count;
  assign do_wr     = wr_en_i && (!full_o || rd_en_i);
  assign do_rd     = rd_en_i && !empty_o;
  assign rd_data_o = mem[rd_ptr];

  // Reset-free memory write enables clean LUTRAM (TRELLIS_DPR16X4) inference
  always_ff @(posedge clk_i) begin
    if (!flush_i && do_wr) begin
      mem[wr_ptr] <= wr_swapped;
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      wr_ptr <= {ADDR_W{1'b0}};
      rd_ptr <= {ADDR_W{1'b0}};
      count  <= 7'd0;
    end else if (flush_i) begin
      wr_ptr <= {ADDR_W{1'b0}};
      rd_ptr <= {ADDR_W{1'b0}};
      count  <= 7'd0;
    end else begin
      if (do_wr) begin
        wr_ptr      <= wr_ptr + {{(ADDR_W-1){1'b0}}, 1'b1};
      end
      if (do_rd) begin
        rd_ptr <= rd_ptr + {{(ADDR_W-1){1'b0}}, 1'b1};
      end
      case ({do_wr, do_rd})
        2'b10:   count <= count + 7'd1;
        2'b01:   count <= count - 7'd1;
        default: count <= count;
      endcase
    end
  end

endmodule
