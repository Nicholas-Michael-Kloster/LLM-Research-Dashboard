// Nuclide Research ||| GEM Core-47 AI - Xgemc47-AI Epistemic & Bandpass Unit
// Implements in 1 cycle:
//   1. Exact Kloster Multiplicity superlevel-set counter A_tau(p) = sum 1[p_i > tau_min]
//   2. Exact Layer-Cake Bandpass functional K_band(p) = sum max(0, min(p_i, tau_max) - tau_min)
//   3. CFGLUT-style runtime threshold scan register (microsecond tau_min/tau_max update)
//   4. Wide-cluster anti-monopoly veto (mitch_StripsRO -> tau_max ceiling)
//   5. System-1 R3_FAST_COMMIT vs System-2 L1_DELIBERATE vs ABSTAIN_WIDEN routing

module gem_c47_epistemic_unit (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Runtime CFGLUT threshold update interface (no bitstream rebuild needed)
  input  logic        cfglut_wr_i,
  input  logic [15:0] cfglut_tau_min_i,
  input  logic [15:0] cfglut_tau_max_i,
  input  logic [15:0] cfglut_commit_i,

  // Direct combinational override (for lockstep testbench & single-cycle ISA execution)
  input  logic        use_ext_tau_i,
  input  logic [15:0] ext_tau_min_i,
  input  logic [15:0] ext_tau_max_i,

  // 4-lane Q15 probability simplex inputs (0..32768)
  input  logic [15:0] p0_q15_i,
  input  logic [15:0] p1_q15_i,
  input  logic [15:0] p2_q15_i,
  input  logic [15:0] p3_q15_i,

  output logic [2:0]  a_tau_o,
  output logic [15:0] k_band_q15_o,
  output logic [15:0] max_p_q15_o,
  output logic        wide_cluster_veto_o,
  output logic [1:0]  route_verdict_o, // 0=R3_FAST, 1=L1_DELIB, 2=ABSTAIN
  output logic [8:0]  sister_fork_mask_o,
  output logic [2:0]  cfglut_ver_o
);

  logic [15:0] tau_min_q, tau_max_q, commit_q;
  logic [2:0]  cfglut_ver_q;

  logic [15:0] eff_tau_min, eff_tau_max;
  logic [15:0] p_arr [0:3];
  logic [2:0]  cnt;
  logic [17:0] kb_sum;
  logic [15:0] max_p;
  logic        cap_hit;

  assign eff_tau_min = use_ext_tau_i ? ext_tau_min_i : tau_min_q;
  assign eff_tau_max = use_ext_tau_i ? ext_tau_max_i : tau_max_q;

  always_comb begin
    logic [15:0] capped;
    p_arr[0] = p0_q15_i;
    p_arr[1] = p1_q15_i;
    p_arr[2] = p2_q15_i;
    p_arr[3] = p3_q15_i;

    cnt     = 3'd0;
    kb_sum  = 18'd0;
    max_p   = 16'd0;
    cap_hit = 1'b0;
    capped  = 16'd0;

    for (int i = 0; i < 4; i = i + 1) begin
      if (p_arr[i] > max_p) begin
        max_p = p_arr[i];
      end
      if (p_arr[i] > eff_tau_min) begin
        cnt    = cnt + 3'd1;
        capped = (p_arr[i] < eff_tau_max) ? p_arr[i] : eff_tau_max;
        if (capped > eff_tau_min) begin
          kb_sum = kb_sum + {2'b00, (capped - eff_tau_min)};
        end
      end
      if (p_arr[i] >= eff_tau_max && eff_tau_max < 16'd32768) begin
        cap_hit = 1'b1;
      end
    end
  end

  assign a_tau_o             = cnt;
  assign k_band_q15_o        = (kb_sum > 18'd32768) ? 16'd32768 : kb_sum[15:0];
  assign max_p_q15_o         = max_p;
  assign wide_cluster_veto_o = cap_hit;
  assign cfglut_ver_o        = cfglut_ver_q;

  always_comb begin
    if (cnt == 3'd0) begin
      route_verdict_o    = 2'd2;       // DRI_AI_ROUTE_ABSTAIN_WIDEN
      sister_fork_mask_o = 9'h1FF;     // All 9 Sisters widen exploration
    end else if (cnt == 3'd1 && max_p >= commit_q) begin
      route_verdict_o    = 2'd0;       // DRI_AI_ROUTE_R3_FAST_COMMIT (System 1)
      sister_fork_mask_o = 9'h001;     // Zoe fast commit
    end else begin
      route_verdict_o    = 2'd1;       // DRI_AI_ROUTE_L1_DELIBERATE (System 2)
      sister_fork_mask_o = (cnt >= 3'd3) ? 9'h1FF : 9'h055;
    end
  end

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      tau_min_q    <= 16'd3932;  // 0.12 in Q15
      tau_max_q    <= 16'd16384; // 0.50 in Q15
      commit_q     <= 16'd23593; // 0.72 in Q15
      cfglut_ver_q <= 3'd0;
    end else if (cfglut_wr_i) begin
      if (cfglut_tau_max_i > cfglut_tau_min_i && cfglut_tau_max_i <= 16'd32768) begin
        tau_min_q    <= cfglut_tau_min_i;
        tau_max_q    <= cfglut_tau_max_i;
        commit_q     <= cfglut_commit_i;
        cfglut_ver_q <= cfglut_ver_q + 3'd1;
      end
    end
  end

endmodule
