// Nuclide Research ||| GEM Core-47 AI - Unified Top-Level Silicon SoC
// Integrates all 5 AI-Intuitive hardware engines pinned to dri_abi.yaml v2.0.0:
//   1. gem_c47_star_hub           (16-port HCCStar/FLINK + fixed 4-tap K3 + Halbwachs epoch)
//   2. gem_c47_cam_l0             (1-cycle PQ/LSH CAM + L0ID + 22-LUT Daisy-Chain Serial Sort)
//   3. gem_c47_epistemic_unit     (Xgemc47-AI Q15 A_tau + K_band + CFGLUT runtime scan)
//   4. gem_c47_taint_cap_mmu      (2-bit hardware taint + RWEDMask + Two-Key + IOMMU/PMP DMA)
//   5. gem_c47_fftv_tmr_interlock (eFUSE FFTV + structural 3-lane TMR + 64-slot BCM ring)

module gem_c47_ai_top (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Star-Edge Hub & K3 fast-command inputs
  input  logic [15:0] pr_req_i,
  input  logic [15:0] lp_req_i,
  input  logic [15:0] quarantine_mask_i,
  input  logic [15:0] fault_mask_i,
  input  logic        frame_crc_ok_i,
  input  logic        k3_go_i,
  input  logic [1:0]  k3_bc_i,
  input  logic [3:0]  k3_data_i,
  input  logic [1:0]  frame_sync_i,
  input  logic [1:0]  mode_i,
  input  logic        reg_wr_i,
  input  logic        reg_is_ro_i,

  // Associative CAM + Serial Sort inputs
  input  logic        cam_wr_en_i,
  input  logic [3:0]  cam_wr_slot_i,
  input  logic [7:0]  cam_wr_l0id_i,
  input  logic [63:0] cam_wr_key_q15_i,
  input  logic [63:0] cam_query_q15_i,
  input  logic [15:0] cam_thresh_l1_i,
  input  logic        sort_clear_i,
  input  logic        sort_valid_i,
  input  logic [15:0] sort_score_i,
  input  logic [7:0]  sort_idx_i,

  // Xgemc47-AI Epistemic & CFGLUT inputs
  input  logic        cfglut_wr_i,
  input  logic [15:0] cfglut_tau_min_i,
  input  logic [15:0] cfglut_tau_max_i,
  input  logic [15:0] cfglut_commit_i,
  input  logic        use_ext_tau_i,
  input  logic [15:0] ext_tau_min_i,
  input  logic [15:0] ext_tau_max_i,
  input  logic [15:0] p0_q15_i,
  input  logic [15:0] p1_q15_i,
  input  logic [15:0] p2_q15_i,
  input  logic [15:0] p3_q15_i,

  // Taint, Capability, Two-Key, & Wupper IOMMU/PMP DMA inputs
  input  logic [1:0]  taint_class_i,
  input  logic [5:0]  req_cap_i,
  input  logic        destructive_i,
  input  logic [5:0]  curr_cap_i,
  input  logic [5:0]  keep_cap_i,
  input  logic [31:0] twokey_a_i,
  input  logic [31:0] twokey_b_i,
  input  logic [31:0] nonce_a_i,
  input  logic [31:0] nonce_b_i,
  input  logic [31:0] pmp_lo_i,
  input  logic [31:0] pmp_hi_i,
  input  logic [31:0] dma_addr_i,
  input  logic [15:0] dma_len_i,

  // FFTV, Structural TMR fault injection, & BCM inputs
  input  logic        fftv_event_i,
  input  logic [31:0] now_tick_i,
  input  logic        sw_fftv_disable_i,
  input  logic [31:0] seu_inject_lane_a_i,

  // Unified Silicon Telemetry & Safety Outputs
  output logic        pr_grant_o,
  output logic        lp_grant_o,
  output logic [3:0]  grant_port_o,
  output logic [3:0]  fast_cmd_o,
  output logic [7:0]  epoch_id_o,
  output logic        slverr_o,
  output logic        cam_hit_o,
  output logic [3:0]  cam_best_slot_o,
  output logic [7:0]  cam_best_l0id_o,
  output logic [14:0] sparse_cluster_o,
  output logic [15:0] sort_top0_val_o,
  output logic [7:0]  sort_top0_idx_o,
  output logic [2:0]  a_tau_o,
  output logic [15:0] k_band_q15_o,
  output logic [1:0]  route_verdict_o,
  output logic [8:0]  sister_fork_mask_o,
  output logic        taint_fault_o,
  output logic [5:0]  cap_next_o,
  output logic        cap_escalate_o,
  output logic        twokey_ok_o,
  output logic        dma_oob_o,
  output logic        exec_allow_o,
  output logic        fftv_veto_o,
  output logic [31:0] pol_voted_o,
  output logic [7:0]  seu_scrub_count_o,
  output logic        forensic_frozen_o
);

  logic        epoch_draining;
  logic        crc_drop;
  logic        cam_pr_valid;
  logic [15:0] sort_top1_val;
  logic [7:0]  sort_top1_idx;
  logic [15:0] max_p_q15;
  logic        wide_cluster_veto;
  logic [2:0]  cfglut_ver;
  logic        rod_busy_out;
  logic [31:0] seu_detected_mask;
  logic [6:0]  forensic_count;
  logic        any_security_fault;
  logic [31:0] fault_code_word;

  // Hard-locked constitutional wire: advisory_only=1, clinical=0, zero_carrier=1
  logic taint_enforce_wire;
  assign taint_enforce_wire = pol_voted_o[1];

  gem_c47_star_hub u_star_hub (
    .clk_i             (clk_i),
    .rst_ni            (rst_ni),
    .pr_req_i          (pr_req_i | {15'd0, cam_pr_valid}),
    .lp_req_i          (lp_req_i),
    .quarantine_mask_i (quarantine_mask_i),
    .fault_mask_i      (fault_mask_i),
    .frame_crc_ok_i    (frame_crc_ok_i),
    .k3_go_i           (k3_go_i),
    .k3_bc_i           (k3_bc_i),
    .k3_data_i         (k3_data_i),
    .frame_sync_i      (frame_sync_i),
    .mode_i            (mode_i),
    .reg_wr_i          (reg_wr_i),
    .reg_is_ro_i       (reg_is_ro_i),
    .pr_grant_o        (pr_grant_o),
    .lp_grant_o        (lp_grant_o),
    .grant_port_o      (grant_port_o),
    .fast_cmd_o        (fast_cmd_o),
    .epoch_id_o        (epoch_id_o),
    .epoch_draining_o  (epoch_draining),
    .crc_drop_o        (crc_drop),
    .slverr_o          (slverr_o)
  );

  gem_c47_cam_l0 #(
    .N_SLOTS(16)
  ) u_cam_l0 (
    .clk_i            (clk_i),
    .rst_ni           (rst_ni),
    .wr_en_i          (cam_wr_en_i),
    .wr_slot_i        (cam_wr_slot_i),
    .wr_l0id_i        (cam_wr_l0id_i),
    .wr_key_q15_i     (cam_wr_key_q15_i),
    .query_q15_i      (cam_query_q15_i),
    .thresh_l1_i      (cam_thresh_l1_i),
    .sort_clear_i     (sort_clear_i),
    .sort_valid_i     (sort_valid_i),
    .sort_score_i     (sort_score_i),
    .sort_idx_i       (sort_idx_i),
    .cam_hit_o        (cam_hit_o),
    .pr_valid_o       (cam_pr_valid),
    .best_slot_o      (cam_best_slot_o),
    .best_l0id_o      (cam_best_l0id_o),
    .sparse_cluster_o (sparse_cluster_o),
    .sort_top0_val_o  (sort_top0_val_o),
    .sort_top0_idx_o  (sort_top0_idx_o),
    .sort_top1_val_o  (sort_top1_val),
    .sort_top1_idx_o  (sort_top1_idx)
  );

  gem_c47_epistemic_unit u_epistemic (
    .clk_i               (clk_i),
    .rst_ni              (rst_ni),
    .cfglut_wr_i         (cfglut_wr_i),
    .cfglut_tau_min_i    (cfglut_tau_min_i),
    .cfglut_tau_max_i    (cfglut_tau_max_i),
    .cfglut_commit_i     (cfglut_commit_i),
    .use_ext_tau_i       (use_ext_tau_i),
    .ext_tau_min_i       (ext_tau_min_i),
    .ext_tau_max_i       (ext_tau_max_i),
    .p0_q15_i            (p0_q15_i),
    .p1_q15_i            (p1_q15_i),
    .p2_q15_i            (p2_q15_i),
    .p3_q15_i            (p3_q15_i),
    .a_tau_o             (a_tau_o),
    .k_band_q15_o        (k_band_q15_o),
    .max_p_q15_o         (max_p_q15),
    .wide_cluster_veto_o (wide_cluster_veto),
    .route_verdict_o     (route_verdict_o),
    .sister_fork_mask_o  (sister_fork_mask_o),
    .cfglut_ver_o        (cfglut_ver)
  );

  gem_c47_taint_cap_mmu u_taint_cap (
    .taint_enforce_i (taint_enforce_wire),
    .taint_class_i   (taint_class_i),
    .req_cap_i       (req_cap_i),
    .destructive_i   (destructive_i),
    .curr_cap_i      (curr_cap_i),
    .keep_cap_i      (keep_cap_i),
    .twokey_a_i      (twokey_a_i),
    .twokey_b_i      (twokey_b_i),
    .nonce_a_i       (nonce_a_i),
    .nonce_b_i       (nonce_b_i),
    .pmp_lo_i        (pmp_lo_i),
    .pmp_hi_i        (pmp_hi_i),
    .dma_addr_i      (dma_addr_i),
    .dma_len_i       (dma_len_i),
    .taint_fault_o   (taint_fault_o),
    .cap_next_o      (cap_next_o),
    .cap_escalate_o  (cap_escalate_o),
    .twokey_ok_o     (twokey_ok_o),
    .dma_oob_o       (dma_oob_o),
    .exec_allow_o    (exec_allow_o)
  );

  assign any_security_fault = taint_fault_o || dma_oob_o || fftv_veto_o || crc_drop;
  assign fault_code_word    = {16'hE047, epoch_id_o, 4'd0, fftv_veto_o, crc_drop, dma_oob_o, taint_fault_o};

  gem_c47_fftv_tmr_interlock u_interlock (
    .clk_i               (clk_i),
    .rst_ni              (rst_ni),
    .event_valid_i       (fftv_event_i),
    .now_tick_i          (now_tick_i),
    .sw_disable_attempt_i(sw_fftv_disable_i),
    .pol_wr_i            (1'b0),
    .pol_wdata_i         (32'd0),
    .seu_inject_lane_a_i (seu_inject_lane_a_i),
    .forensic_rec_i      (any_security_fault),
    .forensic_freeze_i   (taint_fault_o || dma_oob_o),
    .forensic_code_i     (fault_code_word),
    .fftv_veto_o         (fftv_veto_o),
    .rod_busy_out_o      (rod_busy_out),
    .pol_voted_o         (pol_voted_o),
    .seu_detected_mask_o (seu_detected_mask),
    .seu_scrub_count_o   (seu_scrub_count_o),
    .forensic_frozen_o   (forensic_frozen_o),
    .forensic_count_o    (forensic_count)
  );

endmodule
