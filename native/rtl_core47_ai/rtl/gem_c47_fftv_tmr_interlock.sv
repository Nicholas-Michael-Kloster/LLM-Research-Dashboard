// Nuclide Research ||| GEM Core-47 AI - eFUSE-Locked FFTV Loop Veto,
// Real Structural 3-Lane 2-of-3 Bitwise TMR, & 64-Slot BCM Freeze Ring
// Fixes CERN hardware flaws:
//   1. TIM DEBUG_CTL 0x9c Bit-12 single-bit SW disable of FFTV (now eFUSE-locked)
//   2. FELIG fake behavioral TMR ("-- Is this really TMR?") -> 3 structural lanes

module gem_c47_fftv_tmr_interlock (
  input  logic        clk_i,
  input  logic        rst_ni,

  // Event trigger observation for eFUSE-locked FFTV periodic-loop detector
  input  logic        event_valid_i,
  input  logic [31:0] now_tick_i,
  input  logic        sw_disable_attempt_i, // Ignored when eFUSE locked!

  // Structural 3-lane TMR policy register + fault-injection port (for BIST/verification)
  input  logic        pol_wr_i,
  input  logic [31:0] pol_wdata_i,
  input  logic [31:0] seu_inject_lane_a_i,

  // BCM Freeze-On-Abort Forensic Flight Recorder
  input  logic        forensic_rec_i,
  input  logic        forensic_freeze_i,
  input  logic [31:0] forensic_code_i,

  output logic        fftv_veto_o,
  output logic        rod_busy_out_o,
  output logic [31:0] pol_voted_o,
  output logic [31:0] seu_detected_mask_o,
  output logic [7:0]  seu_scrub_count_o,
  output logic        forensic_frozen_o,
  output logic [6:0]  forensic_count_o
);

  // eFUSE hard-wired constant: software can NEVER mask FFTV safety veto
  localparam logic EFUSE_FFTV_LOCK = 1'b1;

  // Structurally preserved 3 independent TMR lanes (prevents synthesis merging)
  (* keep = "true" *) logic [31:0] tmr_lane_a_q;
  (* keep = "true" *) logic [31:0] tmr_lane_b_q;
  (* keep = "true" *) logic [31:0] tmr_lane_c_q;

  logic [31:0] tmr_maj;
  logic [31:0] tmr_seu;
  logic [7:0]  seu_cnt_q;

  // FFTV state (matches dri_fftv_t period window [4..1000], tol=2, match_thresh=3)
  logic        has_prev_ts_q;
  logic        has_prev_dt_q;
  logic [31:0] last_ts_q;
  logic [31:0] prev_dt_q;
  logic [3:0]  match_cnt_q;
  logic [7:0]  veto_rem_q;

  // 64-slot BCM Freeze-On-Abort Forensic Ring
  logic [31:0] bcm_ring [0:63];
  logic [5:0]  bcm_wr_ptr_q;
  logic [6:0]  bcm_cnt_q;
  logic        bcm_frozen_q;

  // Bitwise 2-of-3 majority voter & SEU syndrome
  assign tmr_maj             = (tmr_lane_a_q & tmr_lane_b_q) |
                               (tmr_lane_b_q & tmr_lane_c_q) |
                               (tmr_lane_a_q & tmr_lane_c_q);
  assign tmr_seu             = (tmr_lane_a_q ^ tmr_lane_b_q) |
                               (tmr_lane_b_q ^ tmr_lane_c_q);
  assign pol_voted_o         = tmr_maj;
  assign seu_detected_mask_o = tmr_seu;
  assign seu_scrub_count_o   = seu_cnt_q;

  // sw_disable_attempt_i is strictly suppressed by EFUSE_FFTV_LOCK
  assign fftv_veto_o         = (veto_rem_q != 8'd0) && (EFUSE_FFTV_LOCK || !sw_disable_attempt_i);
  assign rod_busy_out_o      = fftv_veto_o;
  assign forensic_frozen_o   = bcm_frozen_q;
  assign forensic_count_o    = bcm_cnt_q;

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      // Default policy: Advisory + Taint + FFTV eFUSE + DMA PMP + Zero Carrier
      tmr_lane_a_q  <= 32'h000000FF;
      tmr_lane_b_q  <= 32'h000000FF;
      tmr_lane_c_q  <= 32'h000000FF;
      seu_cnt_q     <= 8'd0;

      has_prev_ts_q <= 1'b0;
      has_prev_dt_q <= 1'b0;
      last_ts_q     <= 32'd0;
      prev_dt_q     <= 32'd0;
      match_cnt_q   <= 4'd0;
      veto_rem_q    <= 8'd0;

      bcm_wr_ptr_q  <= 6'd0;
      bcm_cnt_q     <= 7'd0;
      bcm_frozen_q  <= 1'b0;
    end else begin
      // 1. Structural TMR write / fault injection / automatic next-cycle self-scrub
      if (pol_wr_i) begin
        tmr_lane_a_q <= pol_wdata_i;
        tmr_lane_b_q <= pol_wdata_i;
        tmr_lane_c_q <= pol_wdata_i;
      end else if (seu_inject_lane_a_i != 32'd0) begin
        tmr_lane_a_q <= tmr_lane_a_q ^ seu_inject_lane_a_i;
      end else if (tmr_seu != 32'd0) begin
        // Automatic bitwise self-scrub back to voted majority!
        tmr_lane_a_q <= tmr_maj;
        tmr_lane_b_q <= tmr_maj;
        tmr_lane_c_q <= tmr_maj;
        seu_cnt_q    <= seu_cnt_q + 8'd1;
      end

      // 2. eFUSE-locked FFTV periodic resonant loop observer
      if (veto_rem_q != 8'd0) begin
        veto_rem_q <= veto_rem_q - 8'd1;
      end
      if (event_valid_i) begin
        if (has_prev_ts_q) begin
          logic [31:0] dt;
          logic [31:0] diff_dt;
          dt = now_tick_i - last_ts_q;
          if (dt >= 32'd4 && dt <= 32'd1000) begin
            if (has_prev_dt_q) begin
              diff_dt = (dt >= prev_dt_q) ? (dt - prev_dt_q) : (prev_dt_q - dt);
              if (diff_dt <= 32'd2) begin
                if (match_cnt_q + 4'd1 >= 4'd3) begin
                  veto_rem_q  <= 8'd64;
                  match_cnt_q <= 4'd0;
                end else begin
                  match_cnt_q <= match_cnt_q + 4'd1;
                end
              end else begin
                match_cnt_q <= (match_cnt_q >= 4'd2) ? (match_cnt_q - 4'd2) : 4'd0;
              end
            end
            prev_dt_q     <= dt;
            has_prev_dt_q <= 1'b1;
          end
        end
        last_ts_q     <= now_tick_i;
        has_prev_ts_q <= 1'b1;
      end

      // 3. BCM 64-slot Freeze-On-Abort Forensic Flight Recorder
      if (!bcm_frozen_q) begin
        if (forensic_rec_i) begin
          bcm_ring[bcm_wr_ptr_q] <= forensic_code_i;
          bcm_wr_ptr_q           <= bcm_wr_ptr_q + 6'd1;
          if (bcm_cnt_q < 7'd64) begin
            bcm_cnt_q <= bcm_cnt_q + 7'd1;
          end
        end
        if (forensic_freeze_i) begin
          bcm_frozen_q <= 1'b1;
        end
      end
    end
  end

endmodule
