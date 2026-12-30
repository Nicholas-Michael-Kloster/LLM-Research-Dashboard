// Gap 3 (Layer 2B RTL): Hardware Paired-Frame CRC-8 (poly 0x2F) Wire Gate
// Closes all 1,088 weight-4-preserving 2-bit silent symbol aliases (incl. K0<->K3 XOR 0x12)
// in 1 clock cycle while remaining bit-exact with dri_lcb_8b6b.c::dri_lcb_mac_verify_step.
`timescale 1ns/1ps

module core47_lcb_mac_gate (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        step_en,
    input  logic [7:0]  wire_b0,
    input  logic [7:0]  wire_b1,
    input  logic [7:0]  mac_b0,
    input  logic [7:0]  mac_b1,
    input  logic [3:0]  expected_seq4,
    input  logic [4:0]  hcc_id,
    input  logic        asic_is_hcc,

    output logic [7:0]  expected_crc8,
    output logic [7:0]  received_crc8,
    output logic        mac_ok,
    output logic        alias_caught,
    output logic [1:0]  fsm_state,
    output logic [7:0]  cap_mask,
    output logic [3:0]  star_ack
);
    function automatic logic [7:0] sym_lut_mac(input logic [7:0] b);
        case (b)
            8'h59: sym_lut_mac = 8'h00; 8'h71: sym_lut_mac = 8'h01; 8'h72: sym_lut_mac = 8'h02; 8'hC3: sym_lut_mac = 8'h03;
            8'h65: sym_lut_mac = 8'h04; 8'hC5: sym_lut_mac = 8'h05; 8'hC6: sym_lut_mac = 8'h06; 8'h87: sym_lut_mac = 8'h07;
            8'h69: sym_lut_mac = 8'h08; 8'hC9: sym_lut_mac = 8'h09; 8'hCA: sym_lut_mac = 8'h0A; 8'h8B: sym_lut_mac = 8'h0B;
            8'hCC: sym_lut_mac = 8'h0C; 8'h8D: sym_lut_mac = 8'h0D; 8'h8E: sym_lut_mac = 8'h0E; 8'h4B: sym_lut_mac = 8'h0F;
            8'h53: sym_lut_mac = 8'h10; 8'hD1: sym_lut_mac = 8'h11; 8'hD2: sym_lut_mac = 8'h12; 8'h93: sym_lut_mac = 8'h13;
            8'hD4: sym_lut_mac = 8'h14; 8'h95: sym_lut_mac = 8'h15; 8'h96: sym_lut_mac = 8'h16; 8'h17: sym_lut_mac = 8'h17;
            8'hD8: sym_lut_mac = 8'h18; 8'h99: sym_lut_mac = 8'h19; 8'h9A: sym_lut_mac = 8'h1A; 8'h1B: sym_lut_mac = 8'h1B;
            8'h9C: sym_lut_mac = 8'h1C; 8'h1D: sym_lut_mac = 8'h1D; 8'h1E: sym_lut_mac = 8'h1E; 8'h5C: sym_lut_mac = 8'h1F;
            8'h63: sym_lut_mac = 8'h20; 8'hE1: sym_lut_mac = 8'h21; 8'hE2: sym_lut_mac = 8'h22; 8'hA3: sym_lut_mac = 8'h23;
            8'hE4: sym_lut_mac = 8'h24; 8'hA5: sym_lut_mac = 8'h25; 8'hA6: sym_lut_mac = 8'h26; 8'h27: sym_lut_mac = 8'h27;
            8'hE8: sym_lut_mac = 8'h28; 8'hA9: sym_lut_mac = 8'h29; 8'hAA: sym_lut_mac = 8'h2A; 8'h2B: sym_lut_mac = 8'h2B;
            8'hAC: sym_lut_mac = 8'h2C; 8'h2D: sym_lut_mac = 8'h2D; 8'h2E: sym_lut_mac = 8'h2E; 8'h6C: sym_lut_mac = 8'h2F;
            8'h74: sym_lut_mac = 8'h30; 8'hB1: sym_lut_mac = 8'h31; 8'hB2: sym_lut_mac = 8'h32; 8'h33: sym_lut_mac = 8'h33;
            8'hB4: sym_lut_mac = 8'h34; 8'h35: sym_lut_mac = 8'h35; 8'h36: sym_lut_mac = 8'h36; 8'h56: sym_lut_mac = 8'h37;
            8'hB8: sym_lut_mac = 8'h38; 8'h39: sym_lut_mac = 8'h39; 8'h3A: sym_lut_mac = 8'h3A; 8'h5A: sym_lut_mac = 8'h3B;
            8'h3C: sym_lut_mac = 8'h3C; 8'h4D: sym_lut_mac = 8'h3D; 8'h4E: sym_lut_mac = 8'h3E; 8'h66: sym_lut_mac = 8'h3F;
            8'h47: sym_lut_mac = 8'h80; 8'h55: sym_lut_mac = 8'h81; 8'h78: sym_lut_mac = 8'h82; 8'h6A: sym_lut_mac = 8'h83;
            default: sym_lut_mac = 8'hFF;
        endcase
    endfunction

    function automatic logic [7:0] crc8_step(input logic [7:0] crc_in, input logic [7:0] data_in);
        logic [7:0] c;
        integer i;
        c = crc_in ^ data_in;
        for (i = 0; i < 8; i = i + 1) begin
            if (c[7]) c = {c[6:0], 1'b0} ^ 8'h2F;
            else      c = {c[6:0], 1'b0};
        end
        crc8_step = c;
    endfunction

    logic [7:0] ms0, ms1, ds0, ds1;
    logic [7:0] c1, c2;
    logic [3:0] rx_seq;
    logic [7:0] eff_b0, eff_b1;

    always_comb begin
        ms0 = sym_lut_mac(mac_b0);
        ms1 = sym_lut_mac(mac_b1);
        ds0 = sym_lut_mac(wire_b0);
        ds1 = sym_lut_mac(wire_b1);
        c1  = crc8_step(8'hFF, wire_b0);
        c2  = crc8_step(c1, wire_b1);
        expected_crc8 = crc8_step(c2, {4'b0000, expected_seq4});

        if (ms0 < 8'h40 && ms1 < 8'h40) begin
            received_crc8 = {ms0[5:0], ms1[5:4]};
            rx_seq        = ms1[3:0];
            mac_ok        = (received_crc8 == expected_crc8) && (rx_seq == expected_seq4);
        end else begin
            received_crc8 = 8'h00;
            rx_seq        = 4'hF;
            mac_ok        = 1'b0;
        end

        alias_caught = (!mac_ok) && (ds0 != 8'hFF) && (ds1 != 8'hFF);
        eff_b0 = mac_ok ? wire_b0 : 8'h00;
        eff_b1 = mac_ok ? wire_b1 : 8'h00;
    end

    /* verilator lint_off UNUSED */
    logic [3:0]  u_kind, u_map, u_k3;
    logic [2:0]  u_err;
    logic        u_bcr, u_acc;
    logic [6:0]  u_tag;
    logic [1:0]  u_pre;
    logic [31:0] u_ep;
    /* verilator lint_on UNUSED */

    core47_lcb_gate u_gate (
        .clk(clk), .rst_n(rst_n), .step_en(step_en),
        .wire_b0(eff_b0), .wire_b1(eff_b1), .hcc_id(hcc_id), .asic_is_hcc(asic_is_hcc),
        .dec_kind(u_kind), .dec_err_mask(u_err), .dec_bcr(u_bcr), .dec_l0a_map(u_map),
        .dec_tag7(u_tag), .dec_k3_opcode(u_k3), .dec_cmd_accepted(u_acc),
        .fsm_pre_state(u_pre), .fsm_state(fsm_state), .cap_mask(cap_mask),
        .star_ack(star_ack), .epoch_cnt(u_ep)
    );

endmodule
