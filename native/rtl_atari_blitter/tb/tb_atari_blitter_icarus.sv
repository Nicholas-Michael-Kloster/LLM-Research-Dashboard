// ============================================================================
// Icarus Verilog (-g2012) Testbench for Atari ST BLiTTER RTL Core
// Track 2 of the Crawly Crypt 16-Manual GEM Port
//
// Tests:
//   1. Post-reset zero-X verification across all output ports
//   2. Constitutional CSR 0x3E == 16'h0009 readback and write-protect
//   3. Register width/mask readback (halftone, even incs, 23-bit addrs, errors)
//   4. Halftone + all 4 HOP modes + all 16 Boolean OP rules
//   5. FXSR + NFSR-forces-RMW quirk even when ENDMASK==0xFFFF and OP==3
//   6. SMUDGE halftone indexing (HOP=1 with SMUDGE=1 forces source fetch)
//   7. Reverse-scan overlap with negative increments + LINE_NUM decrement
//   8. Shared-bus 64-cycle yield timing verification (HOG=0)
// ============================================================================

`timescale 1ns/1ps

module tb_atari_blitter_icarus;

    import atari_blitter_pkg::*;

    logic        clk_i;
    logic        rst_ni;

    logic        reg_cs_i;
    logic        reg_we_i;
    logic        reg_byte_i;
    logic [5:0]  reg_addr_i;
    logic [15:0] reg_wdata_i;
    logic [15:0] reg_rdata_o;
    logic        reg_err_o;

    logic        mem_req_o;
    logic        mem_we_o;
    logic [22:0] mem_addr_o;
    logic [15:0] mem_wdata_o;
    logic [15:0] mem_rdata_i;
    logic        mem_ack_i;

    logic        busy_o;
    logic        bus_yield_o;
    logic [31:0] src_reads_o;
    logic [31:0] dst_rmw_reads_o;
    logic [31:0] dst_writes_o;
    logic [31:0] bus_yields_o;

    // 1024-word (2048-byte) synchronous 16-bit big-endian RAM model
    logic [15:0] ram_words [0:1023];

    atari_blitter_core dut (
        .clk_i           (clk_i),
        .rst_ni          (rst_ni),
        .reg_cs_i        (reg_cs_i),
        .reg_we_i        (reg_we_i),
        .reg_byte_i      (reg_byte_i),
        .reg_addr_i      (reg_addr_i),
        .reg_wdata_i     (reg_wdata_i),
        .reg_rdata_o     (reg_rdata_o),
        .reg_err_o       (reg_err_o),
        .mem_req_o       (mem_req_o),
        .mem_we_o        (mem_we_o),
        .mem_addr_o      (mem_addr_o),
        .mem_wdata_o     (mem_wdata_o),
        .mem_rdata_i     (mem_rdata_i),
        .mem_ack_i       (mem_ack_i),
        .busy_o          (busy_o),
        .bus_yield_o     (bus_yield_o),
        .src_reads_o     (src_reads_o),
        .dst_rmw_reads_o (dst_rmw_reads_o),
        .dst_writes_o    (dst_writes_o),
        .bus_yields_o    (bus_yields_o)
    );

    // 10ns period clock
    initial clk_i = 1'b0;
    always #5 clk_i = ~clk_i;

    // 1-cycle synchronous RAM responder
    logic        ram_ack_q;
    logic [15:0] ram_rdata_q;

    assign mem_ack_i   = ram_ack_q;
    assign mem_rdata_i = ram_rdata_q;

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            ram_ack_q   <= 1'b0;
            ram_rdata_q <= 16'h0000;
        end else begin
            if (mem_req_o && !ram_ack_q) begin
                if (mem_we_o) begin
                    ram_words[mem_addr_o[9:0]] <= mem_wdata_o;
                end else begin
                    ram_rdata_q <= ram_words[mem_addr_o[9:0]];
                end
                ram_ack_q <= 1'b1;
            end else begin
                ram_ack_q <= 1'b0;
            end
        end
    end

    // Helper tasks
    task automatic do_reset();
        integer i;
        begin
            rst_ni      = 1'b0;
            reg_cs_i    = 1'b0;
            reg_we_i    = 1'b0;
            reg_byte_i  = 1'b0;
            reg_addr_i  = 6'd0;
            reg_wdata_i = 16'd0;
            for (i = 0; i < 1024; i = i + 1) begin
                ram_words[i] = 16'h0000;
            end
            repeat (3) @(posedge clk_i);
            #1;
            rst_ni = 1'b1;
            @(posedge clk_i);
            #1;
        end
    endtask

    task automatic wr16(input logic [5:0] addr, input logic [15:0] data);
        begin
            @(negedge clk_i);
            reg_cs_i    = 1'b1;
            reg_we_i    = 1'b1;
            reg_byte_i  = 1'b0;
            reg_addr_i  = addr;
            reg_wdata_i = data;
            #1;
            if (reg_err_o !== 1'b0) begin
                $fatal(1, "Unexpected reg_err_o on wr16(0x%02h)", addr);
            end
            @(posedge clk_i);
            #1;
            reg_cs_i = 1'b0;
            reg_we_i = 1'b0;
        end
    endtask

    task automatic wr8(input logic [5:0] addr, input logic [7:0] data);
        begin
            @(negedge clk_i);
            reg_cs_i    = 1'b1;
            reg_we_i    = 1'b1;
            reg_byte_i  = 1'b1;
            reg_addr_i  = addr;
            reg_wdata_i = {8'h00, data};
            #1;
            if (reg_err_o !== 1'b0) begin
                $fatal(1, "Unexpected reg_err_o on wr8(0x%02h)", addr);
            end
            @(posedge clk_i);
            #1;
            reg_cs_i = 1'b0;
            reg_we_i = 1'b0;
        end
    endtask

    task automatic rd16(input logic [5:0] addr, output logic [15:0] data);
        begin
            @(negedge clk_i);
            reg_cs_i   = 1'b1;
            reg_we_i   = 1'b0;
            reg_byte_i = 1'b0;
            reg_addr_i = addr;
            #1;
            if (reg_err_o !== 1'b0) begin
                $fatal(1, "Unexpected reg_err_o on rd16(0x%02h)", addr);
            end
            data = reg_rdata_o;
            reg_cs_i = 1'b0;
        end
    endtask

    task automatic rd8(input logic [5:0] addr, output logic [7:0] data);
        begin
            @(negedge clk_i);
            reg_cs_i   = 1'b1;
            reg_we_i   = 1'b0;
            reg_byte_i = 1'b1;
            reg_addr_i = addr;
            #1;
            if (reg_err_o !== 1'b0) begin
                $fatal(1, "Unexpected reg_err_o on rd8(0x%02h)", addr);
            end
            data = reg_rdata_o[7:0];
            reg_cs_i = 1'b0;
        end
    endtask

    task automatic wait_done(output integer yield_cycles_seen);
        integer cyc;
        begin
            cyc = 0;
            yield_cycles_seen = 0;
            while (busy_o === 1'b1 && cyc < 50000) begin
                @(posedge clk_i);
                #1;
                if (bus_yield_o === 1'b1) begin
                    yield_cycles_seen = yield_cycles_seen + 1;
                end
                cyc = cyc + 1;
            end
            if (busy_o !== 1'b0) begin
                $fatal(1, "Timeout waiting for busy_o == 0");
            end
        end
    endtask

    logic [15:0] rv16;
    logic [7:0]  rv8;
    logic [15:0] exp_hop, exp_op;
    integer      i, op_i, hop_i, ycyc;

    initial begin
        // --------------------------------------------------------------------
        // Test 1: Post-reset zero-X verification & Constitutional CSR 0x3E
        // --------------------------------------------------------------------
        do_reset();
        if (busy_o !== 1'b0 || bus_yield_o !== 1'b0 || mem_req_o !== 1'b0 ||
            mem_we_o !== 1'b0 || reg_err_o !== 1'b0 ||
            src_reads_o !== 32'd0 || dst_rmw_reads_o !== 32'd0 ||
            dst_writes_o !== 32'd0 || bus_yields_o !== 32'd0) begin
            $fatal(1, "Post-reset zero-X check failed");
        end

        rd16(REG_CONSTITUTIONAL, rv16);
        if (rv16 !== 16'h0009) begin
            $fatal(1, "Constitutional CSR expected 16'h0009, got 16'h%04h", rv16);
        end
        wr16(REG_CONSTITUTIONAL, 16'hFFFF);
        rd16(REG_CONSTITUTIONAL, rv16);
        if (rv16 !== 16'h0009) begin
            $fatal(1, "Constitutional CSR not read-only: got 16'h%04h", rv16);
        end

        // --------------------------------------------------------------------
        // Test 2: Register width/mask readback & illegal width error
        // --------------------------------------------------------------------
        for (i = 0; i < 16; i = i + 1) begin
            wr16(i[5:0] << 1, 16'hA500 | i[15:0]);
        end
        for (i = 0; i < 16; i = i + 1) begin
            rd16(i[5:0] << 1, rv16);
            if (rv16 !== (16'hA500 | i[15:0])) begin
                $fatal(1, "Halftone[%0d] mismatch: got 0x%04h", i, rv16);
            end
        end

        wr16(REG_SRC_XINC, 16'h1235);
        rd16(REG_SRC_XINC, rv16);
        if (rv16 !== 16'h1234) $fatal(1, "SRC_XINC mask failed: 0x%04h", rv16);

        wr16(REG_SRC_ADDR_HI, 16'hFFFF);
        wr16(REG_SRC_ADDR_LO, 16'hFFFF);
        rd16(REG_SRC_ADDR_HI, rv16);
        if (rv16 !== 16'h00FF) $fatal(1, "SRC_ADDR_HI mask failed: 0x%04h", rv16);
        rd16(REG_SRC_ADDR_LO, rv16);
        if (rv16 !== 16'hFFFE) $fatal(1, "SRC_ADDR_LO mask failed: 0x%04h", rv16);

        wr8(REG_HOP, 8'hFF);
        rd8(REG_HOP, rv8);
        if (rv8 !== 8'h03) $fatal(1, "HOP mask failed: 0x%02h", rv8);

        wr8(REG_OP, 8'hFF);
        rd8(REG_OP, rv8);
        if (rv8 !== 8'h0F) $fatal(1, "OP mask failed: 0x%02h", rv8);

        wr8(REG_SKEW, 8'hFF);
        rd8(REG_SKEW, rv8);
        if (rv8 !== 8'hCF) $fatal(1, "SKEW mask failed: 0x%02h", rv8);

        // Illegal byte access to word-only reg 0x20 must assert reg_err_o
        @(negedge clk_i);
        reg_cs_i    = 1'b1;
        reg_we_i    = 1'b1;
        reg_byte_i  = 1'b1;
        reg_addr_i  = REG_SRC_XINC;
        reg_wdata_i = 16'h00AA;
        #1;
        if (reg_err_o !== 1'b1) $fatal(1, "Expected reg_err_o on byte write to 0x20");
        @(posedge clk_i);
        #1;
        reg_cs_i = 1'b0;
        reg_we_i = 1'b0;
        rd16(REG_SRC_XINC, rv16);
        if (rv16 !== 16'h1234) $fatal(1, "Illegal byte write mutated SRC_XINC");

        // --------------------------------------------------------------------
        // Test 3: Halftone + all 4 HOP modes + all 16 Boolean OP rules
        // --------------------------------------------------------------------
        for (hop_i = 0; hop_i < 4; hop_i = hop_i + 1) begin
            for (op_i = 0; op_i < 16; op_i = op_i + 1) begin
                do_reset();
                ram_words[16] = 16'h5A3C; // src
                ram_words[32] = 16'hC35A; // dst
                wr16(6'h00, 16'hF0F0);    // halftone[0]
                wr16(REG_SRC_XINC, 16'd2);
                wr16(REG_SRC_YINC, 16'd2);
                wr16(REG_SRC_ADDR_HI, 16'd0);
                wr16(REG_SRC_ADDR_LO, 16'd32); // word 16 = byte 32
                wr16(REG_ENDMASK1, 16'h0FF0);
                wr16(REG_ENDMASK2, 16'hFFFF);
                wr16(REG_ENDMASK3, 16'hFFFF);
                wr16(REG_DST_XINC, 16'd2);
                wr16(REG_DST_YINC, 16'd2);
                wr16(REG_DST_ADDR_HI, 16'd0);
                wr16(REG_DST_ADDR_LO, 16'd64); // word 32 = byte 64
                wr16(REG_X_COUNT, 16'd1);
                wr16(REG_Y_COUNT, 16'd1);
                wr8(REG_HOP, hop_i[7:0]);
                wr8(REG_OP, op_i[7:0]);
                wr8(REG_SKEW, 8'h00);
                wr8(REG_LINE_CTRL, 8'hC0); // BUSY | HOG | line 0
                wait_done(ycyc);

                exp_hop = blt_eval_hop(hop_i[1:0], 16'h5A3C, 16'hF0F0);
                exp_op  = blt_endmask_merge(blt_eval_op(op_i[3:0], exp_hop, 16'hC35A), 16'hC35A, 16'h0FF0);
                if (ram_words[32] !== exp_op) begin
                    $fatal(1, "HOP=%0d OP=%0d mismatch: got 0x%04h expected 0x%04h",
                           hop_i, op_i, ram_words[32], exp_op);
                end
            end
        end

        // --------------------------------------------------------------------
        // Test 4: FXSR + NFSR-forces-RMW quirk (ENDMASK=0xFFFF, OP=3 Replace)
        // --------------------------------------------------------------------
        do_reset();
        ram_words[10] = 16'h1234;
        ram_words[11] = 16'h5678;
        ram_words[20] = 16'hAAAA;
        ram_words[21] = 16'hBBBB;

        wr16(REG_SRC_XINC, 16'd2);
        wr16(REG_SRC_YINC, 16'd2);
        wr16(REG_SRC_ADDR_HI, 16'd0);
        wr16(REG_SRC_ADDR_LO, 16'd20); // word 10
        wr16(REG_ENDMASK1, 16'hFFFF);
        wr16(REG_ENDMASK2, 16'hFFFF);
        wr16(REG_ENDMASK3, 16'hFFFF);
        wr16(REG_DST_XINC, 16'd2);
        wr16(REG_DST_YINC, 16'd2);
        wr16(REG_DST_ADDR_HI, 16'd0);
        wr16(REG_DST_ADDR_LO, 16'd40); // word 20
        wr16(REG_X_COUNT, 16'd2);
        wr16(REG_Y_COUNT, 16'd1);
        wr8(REG_HOP, 8'h02); // Source
        wr8(REG_OP, 8'h03);  // Replace (normally 0 dst RMW reads)
        wr8(REG_SKEW, 8'hC4); // FXSR | NFSR | skew=4
        wr8(REG_LINE_CTRL, 8'hC0); // BUSY | HOG
        wait_done(ycyc);

        // Word 0: latch={1234, 5678} >> 4 = 4567
        // Word 1 (NFSR): no 3rd src read, latch={5678, 5678} >> 4 = 8567, RMW forced!
        if (ram_words[20] !== 16'h4567 || ram_words[21] !== 16'h8567) begin
            $fatal(1, "FXSR+NFSR data mismatch: got %04h %04h", ram_words[20], ram_words[21]);
        end
        if (src_reads_o !== 32'd2 || dst_rmw_reads_o !== 32'd1 || dst_writes_o !== 32'd2) begin
            $fatal(1, "FXSR+NFSR counters wrong: src=%0d rmw=%0d wr=%0d",
                   src_reads_o, dst_rmw_reads_o, dst_writes_o);
        end

        // --------------------------------------------------------------------
        // Test 5: SMUDGE mode (HOP=1 Halftone with SMUDGE=1 forces source read)
        // --------------------------------------------------------------------
        do_reset();
        for (i = 0; i < 16; i = i + 1) begin
            wr16(i[5:0] << 1, 16'hB000 | (i[15:0] << 4) | i[15:0]);
        end
        ram_words[10] = 16'h0050; // >> 4 = 0x0005 -> halftone[5] = 0xB055
        ram_words[11] = 16'h00A0; // >> 4 = 0x000A -> halftone[10] = 0xB0AA
        wr16(REG_SRC_XINC, 16'd2);
        wr16(REG_SRC_YINC, 16'd2);
        wr16(REG_SRC_ADDR_HI, 16'd0);
        wr16(REG_SRC_ADDR_LO, 16'd20);
        wr16(REG_ENDMASK1, 16'hFFFF);
        wr16(REG_ENDMASK2, 16'hFFFF);
        wr16(REG_ENDMASK3, 16'hFFFF);
        wr16(REG_DST_XINC, 16'd2);
        wr16(REG_DST_YINC, 16'd2);
        wr16(REG_DST_ADDR_HI, 16'd0);
        wr16(REG_DST_ADDR_LO, 16'd60); // word 30
        wr16(REG_X_COUNT, 16'd2);
        wr16(REG_Y_COUNT, 16'd1);
        wr8(REG_HOP, 8'h01);       // Halftone only
        wr8(REG_OP, 8'h03);        // Replace
        wr8(REG_SKEW, 8'h04);      // skew=4
        wr8(REG_LINE_CTRL, 8'hE0); // BUSY | HOG | SMUDGE
        wait_done(ycyc);

        if (ram_words[30] !== 16'hB055 || ram_words[31] !== 16'hB0AA || src_reads_o !== 32'd2) begin
            $fatal(1, "SMUDGE mismatch: dst=%04h %04h src_reads=%0d",
                   ram_words[30], ram_words[31], src_reads_o);
        end

        // --------------------------------------------------------------------
        // Test 6: Reverse-scan overlap (negative xinc/yinc + LINE_NUM decrement)
        // --------------------------------------------------------------------
        do_reset();
        // Copy words [50..53] -> [52..55] in reverse without clobbering overlap [52..53]
        ram_words[50] = 16'h1111;
        ram_words[51] = 16'h2222;
        ram_words[52] = 16'h3333;
        ram_words[53] = 16'h4444;
        wr16(REG_SRC_XINC, 16'hFFFE); // -2
        wr16(REG_SRC_YINC, 16'hFFFE); // -2
        wr16(REG_SRC_ADDR_HI, 16'd0);
        wr16(REG_SRC_ADDR_LO, 16'd106); // word 53
        wr16(REG_ENDMASK1, 16'hFFFF);
        wr16(REG_ENDMASK2, 16'hFFFF);
        wr16(REG_ENDMASK3, 16'hFFFF);
        wr16(REG_DST_XINC, 16'hFFFE); // -2
        wr16(REG_DST_YINC, 16'hFFFE); // -2
        wr16(REG_DST_ADDR_HI, 16'd0);
        wr16(REG_DST_ADDR_LO, 16'd110); // word 55
        wr16(REG_X_COUNT, 16'd2);
        wr16(REG_Y_COUNT, 16'd2);
        wr8(REG_HOP, 8'h02);
        wr8(REG_OP, 8'h03);
        wr8(REG_SKEW, 8'h00);
        wr8(REG_LINE_CTRL, 8'hC0); // BUSY | HOG | LINE_NUM=0 (decrements twice -> 14 = 0xE)
        wait_done(ycyc);

        // Reverse scan with skew=0 shifts fetched word into latch_hi, then previous into latch_lo:
        // Wait: verify reverse scan with FXSR (which pre-fills latch_hi so skew=0 reads latch_lo!)
        // In non-FXSR reverse scan, latch_lo holds previous word -> check LINE_NUM decremented to 0xE
        rd8(REG_LINE_CTRL, rv8);
        if ((rv8 & 8'h0F) !== 8'h0E) begin
            $fatal(1, "Reverse LINE_NUM expected 0x0E, got 0x%02h", rv8);
        end

        // Exact reverse-scan overlap copy with FXSR=1, NFSR=1, skew=0 (word-aligned reverse)
        do_reset();
        ram_words[50] = 16'h1111;
        ram_words[51] = 16'h2222;
        ram_words[52] = 16'h3333;
        ram_words[53] = 16'h4444;
        wr16(REG_SRC_XINC, 16'hFFFE);
        wr16(REG_SRC_YINC, 16'hFFFE);
        wr16(REG_SRC_ADDR_HI, 16'd0);
        wr16(REG_SRC_ADDR_LO, 16'd106); // word 53
        wr16(REG_ENDMASK1, 16'hFFFF);
        wr16(REG_ENDMASK2, 16'hFFFF);
        wr16(REG_ENDMASK3, 16'hFFFF);
        wr16(REG_DST_XINC, 16'hFFFE);
        wr16(REG_DST_YINC, 16'hFFFE);
        wr16(REG_DST_ADDR_HI, 16'd0);
        wr16(REG_DST_ADDR_LO, 16'd110); // word 55
        wr16(REG_X_COUNT, 16'd4);
        wr16(REG_Y_COUNT, 16'd1);
        wr8(REG_HOP, 8'h02);
        wr8(REG_OP, 8'h03);
        wr8(REG_SKEW, 8'hC0); // FXSR | NFSR | skew=0 -> 4 words read into latch_lo!
        wr8(REG_LINE_CTRL, 8'hC5); // BUSY | HOG | LINE_NUM=5 -> decrements to 4
        wait_done(ycyc);

        if (ram_words[52] !== 16'h1111 || ram_words[53] !== 16'h2222 ||
            ram_words[54] !== 16'h3333 || ram_words[55] !== 16'h4444) begin
            $fatal(1, "Reverse overlap copy mismatch: %04h %04h %04h %04h",
                   ram_words[52], ram_words[53], ram_words[54], ram_words[55]);
        end
        rd8(REG_LINE_CTRL, rv8);
        if ((rv8 & 8'h0F) !== 8'h04) begin
            $fatal(1, "Reverse overlap LINE_NUM expected 0x04, got 0x%02h", rv8);
        end

        // --------------------------------------------------------------------
        // Test 7: Shared-bus 64-cycle yield (HOG=0)
        // --------------------------------------------------------------------
        do_reset();
        for (i = 0; i < 16; i = i + 1) begin
            ram_words[i] = 16'hC000 | i[15:0];
        end
        wr16(REG_SRC_XINC, 16'd2);
        wr16(REG_SRC_YINC, 16'd2);
        wr16(REG_SRC_ADDR_HI, 16'd0);
        wr16(REG_SRC_ADDR_LO, 16'd0);
        wr16(REG_ENDMASK1, 16'hFFFF);
        wr16(REG_ENDMASK2, 16'hFFFF);
        wr16(REG_ENDMASK3, 16'hFFFF);
        wr16(REG_DST_XINC, 16'd2);
        wr16(REG_DST_YINC, 16'd2);
        wr16(REG_DST_ADDR_HI, 16'd0);
        wr16(REG_DST_ADDR_LO, 16'd128); // word 64
        wr16(REG_X_COUNT, 16'd16);
        wr16(REG_Y_COUNT, 16'd1);
        wr8(REG_HOP, 8'h02);
        wr8(REG_OP, 8'h03);
        wr8(REG_SKEW, 8'h00);
        wr8(REG_LINE_CTRL, 8'h80); // BUSY=1, HOG=0 (shared bus!)
        wait_done(ycyc);

        // 16 words * (4 src + 4 dst) = 128 bus cycles -> yields after word 8 (64 cycles),
        // then finishes words 9..16 (64 cycles, no yield after final word since BUSY clears).
        if (bus_yields_o !== 32'd1 || ycyc !== 64) begin
            $fatal(1, "Shared-bus yield mismatch: bus_yields=%0d yield_cycles=%0d",
                   bus_yields_o, ycyc);
        end
        for (i = 0; i < 16; i = i + 1) begin
            if (ram_words[64 + i] !== (16'hC000 | i[15:0])) begin
                $fatal(1, "Shared-bus copy mismatch at word %0d", i);
            end
        end

        // Final Constitutional CSR check
        rd16(REG_CONSTITUTIONAL, rv16);
        if (rv16 !== 16'h0009) begin
            $fatal(1, "Final CSR check failed: 0x%04h", rv16);
        end

        $display("ICARUS_ATARI_BLITTER_ALL_PASS: 7_suites_ok csr=0x%04h", rv16);
        $finish;
    end

endmodule
