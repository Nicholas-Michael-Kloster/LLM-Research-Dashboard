// Nuclide Research ||| GEM Core-47 AI - 1-Cycle PQ/LSH Associative CAM +
// L0ID Working-Memory Bank + 22-LUT Daisy-Chain Serial Sort (Hypothesis Fig. 3.3)

module gem_c47_cam_l0 #(
  parameter int unsigned N_SLOTS = 16
) (
  input  logic        clk_i,
  input  logic        rst_ni,

  // CAM write port (L0ID working-memory insertion)
  input  logic        wr_en_i,
  input  logic [3:0]  wr_slot_i,
  input  logic [7:0]  wr_l0id_i,
  input  logic [63:0] wr_key_q15_i, // 4 x 16-bit signed PQ/LSH sub-keys

  // Parallel 1-cycle associative query port
  input  logic [63:0] query_q15_i,
  input  logic [15:0] thresh_l1_i,  // max allowed L1 distance for R3 hit

  // Daisy-Chain Serial Sort streaming input (Hypothesis_documentation.pdf Fig. 3.3)
  input  logic        sort_clear_i,
  input  logic        sort_valid_i,
  input  logic [15:0] sort_score_i,
  input  logic [7:0]  sort_idx_i,

  output logic        cam_hit_o,
  output logic        pr_valid_o,
  output logic [3:0]  best_slot_o,
  output logic [7:0]  best_l0id_o,
  output logic [14:0] sparse_cluster_o, // 12-bit base + 3-bit adjacency bitmap (ABC130)
  output logic [15:0] sort_top0_val_o,
  output logic [7:0]  sort_top0_idx_o,
  output logic [15:0] sort_top1_val_o,
  output logic [7:0]  sort_top1_idx_o
);

  logic [N_SLOTS-1:0] valid_q;
  logic [7:0]         l0id_mem  [0:N_SLOTS-1];
  logic [63:0]        key_mem   [0:N_SLOTS-1];

  // 4-stage Daisy-Chain Serial Sort ("winner stays, loser moves on")
  logic [15:0] s_val_q [0:3];
  logic [7:0]  s_idx_q [0:3];

  function automatic logic [15:0] abs_diff16(input logic [15:0] a, input logic [15:0] b);
    logic signed [16:0] d;
    begin
      d = $signed({a[15], a}) - $signed({b[15], b});
      abs_diff16 = d[16] ? (-d[15:0]) : d[15:0];
    end
  endfunction

  // Per-slot parallel combinational L1-distance comparators (genvar -> clean Icarus/Verilator/Yosys)
  logic [15:0] slot_dist [0:N_SLOTS-1];
  genvar gi;
  generate
    for (gi = 0; gi < N_SLOTS; gi = gi + 1) begin : g_cam_dist
      logic [17:0] dsum;
      assign dsum = {2'b00, abs_diff16(query_q15_i[15:0],  key_mem[gi][15:0])}  +
                    {2'b00, abs_diff16(query_q15_i[31:16], key_mem[gi][31:16])} +
                    {2'b00, abs_diff16(query_q15_i[47:32], key_mem[gi][47:32])} +
                    {2'b00, abs_diff16(query_q15_i[63:48], key_mem[gi][63:48])};
      assign slot_dist[gi] = dsum[17:2];
    end
  endgenerate

  // Parallel 1-cycle associative winner reduction
  logic [15:0] best_dist;
  logic [3:0]  best_slot;
  logic        hit_any;
  logic [2:0]  adj_bits;

  always_comb begin
    best_dist = 16'hFFFF;
    best_slot = 4'd0;
    hit_any   = 1'b0;
    adj_bits  = 3'b000;

    for (int i = 0; i < N_SLOTS; i = i + 1) begin
      if (valid_q[i]) begin
        if (slot_dist[i] <= thresh_l1_i && slot_dist[i] < best_dist) begin
          best_dist = slot_dist[i];
          best_slot = i[3:0];
          hit_any   = 1'b1;
        end
      end
    end

    // ABC130-style 3-bit adjacency bitmap for neighbor slots
    if (hit_any) begin
      adj_bits[0] = (best_slot < 4'd15) ? valid_q[best_slot + 4'd1] : 1'b0;
      adj_bits[1] = (best_slot < 4'd14) ? valid_q[best_slot + 4'd2] : 1'b0;
      adj_bits[2] = (best_slot < 4'd13) ? valid_q[best_slot + 4'd3] : 1'b0;
    end
  end

  assign cam_hit_o        = hit_any;
  assign pr_valid_o       = hit_any;
  assign best_slot_o      = best_slot;
  assign best_l0id_o      = hit_any ? l0id_mem[best_slot] : 8'd0;
  assign sparse_cluster_o = {l0id_mem[best_slot], best_slot, adj_bits};

  assign sort_top0_val_o  = s_val_q[0];
  assign sort_top0_idx_o  = s_idx_q[0];
  assign sort_top1_val_o  = s_val_q[1];
  assign sort_top1_idx_o  = s_idx_q[1];

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      valid_q <= '0;
      for (int i = 0; i < N_SLOTS; i = i + 1) begin
        l0id_mem[i] <= 8'd0;
        key_mem[i]  <= 64'd0;
      end
      for (int s = 0; s < 4; s = s + 1) begin
        s_val_q[s] <= 16'd0;
        s_idx_q[s] <= 8'hFF;
      end
    end else begin
      if (wr_en_i) begin
        valid_q[wr_slot_i]  <= 1'b1;
        l0id_mem[wr_slot_i] <= wr_l0id_i;
        key_mem[wr_slot_i]  <= wr_key_q15_i;
      end

      if (sort_clear_i) begin
        for (int s = 0; s < 4; s = s + 1) begin
          s_val_q[s] <= 16'd0;
          s_idx_q[s] <= 8'hFF;
        end
      end else if (sort_valid_i) begin
        // Daisy-chain serial sort insertion (exact Fig. 3.3 winner-stays shift)
        logic [15:0] cv;
        logic [7:0]  ci;
        cv = sort_score_i;
        ci = sort_idx_i;
        for (int s = 0; s < 4; s = s + 1) begin
          if (s_idx_q[s] == 8'hFF || cv > s_val_q[s]) begin
            logic [15:0] tv;
            logic [7:0]  ti;
            tv         = s_val_q[s];
            ti         = s_idx_q[s];
            s_val_q[s] <= cv;
            s_idx_q[s] <= ci;
            cv         = tv;
            ci         = ti;
          end
        end
      end
    end
  end

endmodule
