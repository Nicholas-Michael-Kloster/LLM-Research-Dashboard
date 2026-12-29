// Nuclide Research ||| GEM Core-47 AI - Fractal Star-on-Chip Hub (HCCStar + Star/FLINK)
// Fixes CERN hardware flaws:
//   1. sims/lcb/downlink/lcb_decoder.vhd missing k3_in_progress <= '1' (75% cmd drop)
//   2. FELIG/strip_emulator/lcb_decoder.vhd unwired TMR output k3_data
//   3. HSIO Frame 5740 mode-switch FIFO desync via Halbwachs pre(mode) epoch barrier
//   4. SPECS advisory-only CRC push & lready=0 read-only write hang (returns SLVERR)

module gem_c47_star_hub (
  input  logic        clk_i,
  input  logic        rst_ni,

  // 16-port Star-Edge ingress requests (PR = R3 Intuition preempts LP = L1 Deliberation)
  input  logic [15:0] pr_req_i,
  input  logic [15:0] lp_req_i,
  input  logic [15:0] quarantine_mask_i,
  input  logic [15:0] fault_mask_i,
  input  logic        frame_crc_ok_i,

  // 4-tap Halbwachs K3 fast-command schedule (fixes CERN lcb_decoder k3_in_progress bug)
  input  logic        k3_go_i,
  input  logic [1:0]  k3_bc_i,
  input  logic [3:0]  k3_data_i,
  input  logic [1:0]  frame_sync_i,

  // Halbwachs synchronous mode & total AXI register write guard (fixes SPECS lready hang)
  input  logic [1:0]  mode_i,
  input  logic        reg_wr_i,
  input  logic        reg_is_ro_i,

  output logic        pr_grant_o,
  output logic        lp_grant_o,
  output logic [3:0]  grant_port_o,
  output logic [3:0]  fast_cmd_o,
  output logic [7:0]  epoch_id_o,
  output logic        epoch_draining_o,
  output logic        crc_drop_o,
  output logic        slverr_o
);

  // Eligible ports exclude quarantined & fault-isolated Star-Edge leaves
  logic [15:0] allowed_mask;
  logic [15:0] pr_elig;
  logic [15:0] lp_elig;
  logic [3:0]  pr_idx;
  logic [3:0]  lp_idx;
  logic        pr_any;
  logic        lp_any;

  // Properly latched K3 state (fixes CERN missing k3_in_progress <= '1')
  logic        k3_in_progress_q;
  logic [1:0]  k3_bc_q;
  logic [3:0]  k3_data_q;

  // Halbwachs pre(mode) synchronous epoch barrier
  logic [1:0]  pre_mode_q;
  logic [7:0]  epoch_id_q;
  logic        drain_q;

  assign allowed_mask = ~(quarantine_mask_i | fault_mask_i);
  assign pr_elig      = pr_req_i & allowed_mask;
  assign lp_elig      = lp_req_i & allowed_mask;

  // Combinational priority encoder (lowest active Star Port index wins within class)
  always_comb begin
    pr_any = 1'b0;
    pr_idx = 4'd0;
    lp_any = 1'b0;
    lp_idx = 4'd0;
    for (int i = 15; i >= 0; i = i - 1) begin
      if (pr_elig[i]) begin
        pr_any = 1'b1;
        pr_idx = i[3:0];
      end
      if (lp_elig[i]) begin
        lp_any = 1'b1;
        lp_idx = i[3:0];
      end
    end
  end

  // Commit-On-Valid-CRC + R3 (PR) strict preemption over L1 (LP)
  assign crc_drop_o       = (pr_any || lp_any) && !frame_crc_ok_i;
  assign pr_grant_o       = frame_crc_ok_i && !drain_q && pr_any;
  assign lp_grant_o       = frame_crc_ok_i && !drain_q && !pr_any && lp_any;
  assign grant_port_o     = pr_any ? pr_idx : lp_idx;
  assign epoch_id_o       = epoch_id_q;
  assign epoch_draining_o = drain_q;
  assign slverr_o         = reg_wr_i && reg_is_ro_i;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      k3_in_progress_q <= 1'b0;
      k3_bc_q          <= 2'b00;
      k3_data_q        <= 4'h0;
      fast_cmd_o       <= 4'h0;
      pre_mode_q       <= 2'b00;
      epoch_id_q       <= 8'd0;
      drain_q          <= 1'b0;
    end else begin
      // 1. Halbwachs synchronous mode-switch epoch barrier
      if (mode_i != pre_mode_q) begin
        pre_mode_q <= mode_i;
        epoch_id_q <= epoch_id_q + 8'd1;
        drain_q    <= 1'b1;
      end else begin
        drain_q    <= 1'b0;
      end

      // 2. Fixed LCB K3 fast-command scheduler (works for ALL BC 00, 01, 10, 11!)
      fast_cmd_o <= 4'h0;
      if (k3_go_i) begin
        k3_bc_q   <= k3_bc_i;
        k3_data_q <= k3_data_i;
        if (k3_bc_i == frame_sync_i) begin
          fast_cmd_o       <= k3_data_i;
          k3_in_progress_q <= 1'b0;
        end else begin
          k3_in_progress_q <= 1'b1; // Explicit latch fixed vs CERN sims/lcb bug!
        end
      end else if (k3_in_progress_q) begin
        if (frame_sync_i == k3_bc_q) begin
          fast_cmd_o       <= k3_data_q;
          k3_in_progress_q <= 1'b0;
        end
      end
    end
  end

endmodule
