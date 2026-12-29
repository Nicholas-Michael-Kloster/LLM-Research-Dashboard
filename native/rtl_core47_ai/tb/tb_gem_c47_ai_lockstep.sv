`timescale 1ns/1ps

// Nuclide Research ||| GEM Core-47 AI - 10,000-Vector C99 <-> SystemVerilog Lockstep Testbench
module tb_gem_c47_ai_lockstep;
  logic        clk = 1'b0;
  logic        rst_n = 1'b0;

  logic [15:0] pr_req = 16'd0;
  logic [15:0] lp_req = 16'd0;
  logic [15:0] quarantine_mask = 16'd0;
  logic [15:0] fault_mask = 16'd0;
  logic        frame_crc_ok = 1'b1;
  logic        k3_go = 1'b0;
  logic [1:0]  k3_bc = 2'b00;
  logic [3:0]  k3_data = 4'h0;
  logic [1:0]  frame_sync = 2'b00;
  logic [1:0]  mode = 2'b00;
  logic        reg_wr = 1'b0;
  logic        reg_is_ro = 1'b0;

  logic        cam_wr_en = 1'b0;
  logic [3:0]  cam_wr_slot = 4'd0;
  logic [7:0]  cam_wr_l0id = 8'd0;
  logic [63:0] cam_wr_key_q15 = 64'd0;
  logic [63:0] cam_query_q15 = 64'd0;
  logic [15:0] cam_thresh_l1 = 16'd500;
  logic        sort_clear = 1'b0;
  logic        sort_valid = 1'b0;
  logic [15:0] sort_score = 16'd0;
  logic [7:0]  sort_idx = 8'd0;

  logic        cfglut_wr = 1'b0;
  logic [15:0] cfglut_tau_min = 16'd3932;
  logic [15:0] cfglut_tau_max = 16'd16384;
  logic [15:0] cfglut_commit = 16'd23593;
  logic        use_ext_tau = 1'b1;
  logic [15:0] ext_tau_min = 16'd3932;
  logic [15:0] ext_tau_max = 16'd16384;
  logic [15:0] p0 = 16'd0, p1 = 16'd0, p2 = 16'd0, p3 = 16'd0;

  logic [1:0]  taint_class = 2'd0;
  logic [5:0]  req_cap = 6'd0;
  logic        destructive = 1'b0;
  logic [5:0]  curr_cap = 6'h3F;
  logic [5:0]  keep_cap = 6'h3F;
  logic [31:0] twokey_a = 32'd0, twokey_b = 32'd0, nonce_a = 32'd0, nonce_b = 32'd0;
  logic [31:0] pmp_lo = 32'h00100000, pmp_hi = 32'h00200000;
  logic [31:0] dma_addr = 32'h00100000;
  logic [15:0] dma_len = 16'd64;

  logic        fftv_event = 1'b0;
  logic [31:0] now_tick = 32'd0;
  logic        sw_fftv_disable = 1'b0;
  logic [31:0] seu_inject = 32'd0;

  logic        pr_grant, lp_grant, slverr, cam_hit;
  logic [3:0]  grant_port, fast_cmd, cam_best_slot;
  logic [7:0]  epoch_id, cam_best_l0id, sort_top0_idx, seu_scrub_count;
  logic [14:0] sparse_cluster;
  logic [15:0] sort_top0_val, k_band_q15;
  logic [2:0]  a_tau;
  logic [1:0]  route_verdict;
  logic [8:0]  sister_fork_mask;
  logic        taint_fault, cap_escalate, twokey_ok, dma_oob, exec_allow, fftv_veto, forensic_frozen;
  logic [5:0]  cap_next;
  logic [31:0] pol_voted;

  gem_c47_ai_top dut (
    .clk_i(clk), .rst_ni(rst_n),
    .pr_req_i(pr_req), .lp_req_i(lp_req),
    .quarantine_mask_i(quarantine_mask), .fault_mask_i(fault_mask),
    .frame_crc_ok_i(frame_crc_ok),
    .k3_go_i(k3_go), .k3_bc_i(k3_bc), .k3_data_i(k3_data), .frame_sync_i(frame_sync),
    .mode_i(mode), .reg_wr_i(reg_wr), .reg_is_ro_i(reg_is_ro),
    .cam_wr_en_i(cam_wr_en), .cam_wr_slot_i(cam_wr_slot), .cam_wr_l0id_i(cam_wr_l0id),
    .cam_wr_key_q15_i(cam_wr_key_q15), .cam_query_q15_i(cam_query_q15), .cam_thresh_l1_i(cam_thresh_l1),
    .sort_clear_i(sort_clear), .sort_valid_i(sort_valid), .sort_score_i(sort_score), .sort_idx_i(sort_idx),
    .cfglut_wr_i(cfglut_wr), .cfglut_tau_min_i(cfglut_tau_min),
    .cfglut_tau_max_i(cfglut_tau_max), .cfglut_commit_i(cfglut_commit),
    .use_ext_tau_i(use_ext_tau), .ext_tau_min_i(ext_tau_min), .ext_tau_max_i(ext_tau_max),
    .p0_q15_i(p0), .p1_q15_i(p1), .p2_q15_i(p2), .p3_q15_i(p3),
    .taint_class_i(taint_class), .req_cap_i(req_cap), .destructive_i(destructive),
    .curr_cap_i(curr_cap), .keep_cap_i(keep_cap),
    .twokey_a_i(twokey_a), .twokey_b_i(twokey_b), .nonce_a_i(nonce_a), .nonce_b_i(nonce_b),
    .pmp_lo_i(pmp_lo), .pmp_hi_i(pmp_hi), .dma_addr_i(dma_addr), .dma_len_i(dma_len),
    .fftv_event_i(fftv_event), .now_tick_i(now_tick), .sw_fftv_disable_i(sw_fftv_disable),
    .seu_inject_lane_a_i(seu_inject),
    .pr_grant_o(pr_grant), .lp_grant_o(lp_grant), .grant_port_o(grant_port),
    .fast_cmd_o(fast_cmd), .epoch_id_o(epoch_id), .slverr_o(slverr),
    .cam_hit_o(cam_hit), .cam_best_slot_o(cam_best_slot), .cam_best_l0id_o(cam_best_l0id),
    .sparse_cluster_o(sparse_cluster), .sort_top0_val_o(sort_top0_val), .sort_top0_idx_o(sort_top0_idx),
    .a_tau_o(a_tau), .k_band_q15_o(k_band_q15), .route_verdict_o(route_verdict),
    .sister_fork_mask_o(sister_fork_mask),
    .taint_fault_o(taint_fault), .cap_next_o(cap_next), .cap_escalate_o(cap_escalate),
    .twokey_ok_o(twokey_ok), .dma_oob_o(dma_oob), .exec_allow_o(exec_allow),
    .fftv_veto_o(fftv_veto), .pol_voted_o(pol_voted),
    .seu_scrub_count_o(seu_scrub_count), .forensic_frozen_o(forensic_frozen)
  );

  always #5 clk = ~clk;

  integer fd, r, vec_count, err_count;
  integer vp0, vp1, vp2, vp3, vtmin, vtmax, vtaint, vrcap, vccap, vkcap, vaddr, vlen;
  integer e_atau, e_tfault, e_oob, e_cnext;
  integer k3_seen;

  initial begin
    vec_count = 0;
    err_count = 0;
    rst_n = 1'b0;
    repeat (3) @(posedge clk);
    rst_n = 1'b1;
    @(posedge clk);

    // 1. Run 10,000-vector exact C99 <-> SystemVerilog lockstep sweep
    fd = $fopen("/tmp/gem_c47_rtl_vectors.hex", "r");
    if (fd == 0) begin
      $display("ERROR: cannot open /tmp/gem_c47_rtl_vectors.hex");
      $finish(1);
    end
    while (!$feof(fd)) begin
      r = $fscanf(fd, "%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n",
                  vp0, vp1, vp2, vp3, vtmin, vtmax, vtaint, vrcap, vccap, vkcap,
                  vaddr, vlen, e_atau, e_tfault, e_oob, e_cnext);
      if (r == 16) begin
        p0          = vp0[15:0];
        p1          = vp1[15:0];
        p2          = vp2[15:0];
        p3          = vp3[15:0];
        ext_tau_min = vtmin[15:0];
        ext_tau_max = vtmax[15:0];
        taint_class = vtaint[1:0];
        req_cap     = vrcap[5:0];
        curr_cap    = vccap[5:0];
        keep_cap    = vkcap[5:0];
        dma_addr    = vaddr[31:0];
        dma_len     = vlen[15:0];
        #1;
        if (a_tau !== e_atau[2:0] ||
            taint_fault !== e_tfault[0] ||
            dma_oob !== e_oob[0] ||
            cap_next !== e_cnext[5:0]) begin
          err_count = err_count + 1;
          if (err_count <= 5) begin
            $display("MISMATCH vec=%0d: atau=%0d/%0d tf=%0d/%0d oob=%0d/%0d cap=%02x/%02x",
                     vec_count, a_tau, e_atau, taint_fault, e_tfault, dma_oob, e_oob, cap_next, e_cnext);
          end
        end
        vec_count = vec_count + 1;
      end
    end
    $fclose(fd);

    // Clear security fault inputs & reset BCM for behavioral subsystem proofs
    @(negedge clk);
    taint_class = 2'd0; req_cap = 6'h01; dma_addr = 32'h00100000; dma_len = 16'd64;
    rst_n = 1'b0;
    @(negedge clk);
    rst_n = 1'b1;
    @(negedge clk);

    // 2. Prove fixed CERN LCB K3 fast-command works for BC=2'b10 (failed in CERN sims/lcb!)
    frame_sync = 2'b00; k3_go = 1'b1; k3_bc = 2'b10; k3_data = 4'hA;
    @(negedge clk);
    k3_go = 1'b0; frame_sync = 2'b01;
    @(negedge clk);
    frame_sync = 2'b10;
    @(negedge clk);
    k3_seen = (fast_cmd == 4'hA) ? 1 : 0;
    if (!k3_seen) begin
      $display("FAIL: fixed K3 fast-command BC=10 did not fire (got %h)", fast_cmd);
      err_count = err_count + 1;
    end

    // 3. Prove 1-cycle CAM associative hit + R3 preemption over L1 + Daisy-Chain Serial Sort
    cam_wr_en = 1'b1; cam_wr_slot = 4'd3; cam_wr_l0id = 8'h47;
    cam_wr_key_q15 = 64'h1000_2000_3000_4000;
    @(negedge clk);
    cam_wr_en = 1'b0;
    cam_query_q15 = 64'h1000_2000_3000_4000;
    lp_req = 16'h0010;
    #2;
    if (!cam_hit || cam_best_slot != 4'd3 || cam_best_l0id != 8'h47 || !pr_grant || lp_grant) begin
      $display("FAIL: CAM R3 hit / PR preemption failed (hit=%0d slot=%0d pr=%0d lp=%0d)",
               cam_hit, cam_best_slot, pr_grant, lp_grant);
      err_count = err_count + 1;
    end

    sort_clear = 1'b1; @(negedge clk); sort_clear = 1'b0;
    sort_valid = 1'b1; sort_score = 16'd1200; sort_idx = 8'd1; @(negedge clk);
    sort_score = 16'd29000; sort_idx = 8'd7; @(negedge clk);
    sort_score = 16'd9500; sort_idx = 8'd2; @(negedge clk);
    sort_valid = 1'b0; #2;
    if (sort_top0_val != 16'd29000 || sort_top0_idx != 8'd7) begin
      $display("FAIL: Daisy-Chain Serial Sort top0=%0d idx=%0d", sort_top0_val, sort_top0_idx);
      err_count = err_count + 1;
    end

    // 4. Prove Structural 3-Lane TMR SEU fault injection & automatic self-scrub
    seu_inject = 32'h00000002;
    @(negedge clk);
    seu_inject = 32'd0;
    @(negedge clk); // automatic scrub executes on posedge
    @(negedge clk);
    if (pol_voted != 32'h000000FF || seu_scrub_count < 8'd1) begin
      $display("FAIL: Structural 3-Lane TMR failed scrub (pol=%h scrubs=%0d)", pol_voted, seu_scrub_count);
      err_count = err_count + 1;
    end

    // 5. Prove eFUSE-Locked FFTV fires EVEN WHEN sw_fftv_disable = 1 (fixes TIM bit-12 flaw!)
    sw_fftv_disable = 1'b1;
    for (int t = 1; t <= 6; t = t + 1) begin
      fftv_event = 1'b1; now_tick = t * 32'd50; @(negedge clk);
      fftv_event = 1'b0; @(negedge clk);
    end
    if (!fftv_veto) begin
      $display("FAIL: eFUSE-locked FFTV did not preempt periodic 50-tick loop");
      err_count = err_count + 1;
    end

    // 6. Prove Two-Key destructive guard + BCM freeze on taint attack
    twokey_a = 32'hA55A1983; twokey_b = 32'h5AA52026; nonce_a = 32'h1234; nonce_b = 32'h1234;
    #2;
    if (!twokey_ok) begin
      $display("FAIL: Two-Key valid handshake did not assert");
      err_count = err_count + 1;
    end
    taint_class = 2'b10; req_cap = 6'b000100; @(negedge clk); @(negedge clk);
    if (!taint_fault || !forensic_frozen) begin
      $display("FAIL: Web taint fault did not freeze BCM flight recorder");
      err_count = err_count + 1;
    end

    $display("tb_gem_c47_ai_lockstep: vectors=%0d mismatches=%0d (K3=OK CAM=OK SORT=OK TMR=OK FFTV=OK BCM=OK)",
             vec_count, err_count);
    if (err_count != 0 || vec_count < 10000) begin
      $fatal(1, "LOCKSTEP VERIFICATION FAILED");
    end
    $finish(0);
  end
endmodule
