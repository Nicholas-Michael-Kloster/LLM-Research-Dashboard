// Nuclide Research ||| GEM Core-47 AI - Hardware Taint, Monotone RWEDMask
// Capability Reducer, Two-Key Destructive Interlock, & IOMMU/PMP Wupper DMA MMU
// Fixes CERN hardware/driver flaws:
//   1. Wupper remap_pfn_range() /dev/mem bypass & missing IOMMU bounds
//   2. ALICE command_decoder.vhd unauthenticated 0xFF000000 hardware resets
//   3. Prompt-injection control/data plane confusion via 2-bit hardware taint wire

module gem_c47_taint_cap_mmu (
  input  logic        taint_enforce_i,
  input  logic [1:0]  taint_class_i,  // bit 1 == 1 -> UNTRUSTED (WEB / TOOL)
  input  logic [5:0]  req_cap_i,      // [5:0] = {DMA, NET, DELETE, EXEC, WRITE, READ}
  input  logic        destructive_i,

  // Monotone RWEDMask capability attenuation
  input  logic [5:0]  curr_cap_i,
  input  logic [5:0]  keep_cap_i,

  // Two-Key destructive reset comparator (fixes ALICE unauthenticated resets)
  input  logic [31:0] twokey_a_i,
  input  logic [31:0] twokey_b_i,
  input  logic [31:0] nonce_a_i,
  input  logic [31:0] nonce_b_i,

  // Capability-Bounded Wupper DMA IOMMU/PMP range comparator
  input  logic [31:0] pmp_lo_i,
  input  logic [31:0] pmp_hi_i,
  input  logic [31:0] dma_addr_i,
  input  logic [15:0] dma_len_i,

  output logic        taint_fault_o,
  output logic [5:0]  cap_next_o,
  output logic        cap_escalate_o,
  output logic        twokey_ok_o,
  output logic        dma_oob_o,
  output logic        exec_allow_o
);

  // Privileged capability mask: WRITE(1) | EXEC(2) | DELETE(3) | DMA(5) = 6'b101110
  localparam logic [5:0] PRIV_CAP_MASK = 6'b101110;
  localparam logic [31:0] KEY_A_MAGIC  = 32'hA55A1983;
  localparam logic [31:0] KEY_B_MAGIC  = 32'h5AA52026;

  logic [32:0] dma_end_ext;
  logic        req_priv;
  logic        has_caps;

  assign req_priv       = (|(req_cap_i & PRIV_CAP_MASK)) || destructive_i;
  assign taint_fault_o  = taint_enforce_i && taint_class_i[1] && req_priv;

  // Monotone capability attenuation: bits can ONLY be cleared, never raised
  assign cap_next_o     = curr_cap_i & keep_cap_i;
  assign cap_escalate_o = |(keep_cap_i & (~curr_cap_i));

  // Two-Key interlock requires both independent magic registers + matching nonces
  assign twokey_ok_o    = (twokey_a_i == KEY_A_MAGIC) &&
                          (twokey_b_i == KEY_B_MAGIC) &&
                          (nonce_a_i == nonce_b_i) &&
                          (nonce_a_i != 32'd0);

  // Exact 33-bit overflow-safe IOMMU/PMP range check
  assign dma_end_ext    = {1'b0, dma_addr_i} + {17'd0, dma_len_i};
  assign dma_oob_o      = (dma_addr_i < pmp_lo_i) ||
                          (dma_end_ext > {1'b0, pmp_hi_i}) ||
                          dma_end_ext[32];

  assign has_caps       = ((curr_cap_i & req_cap_i) == req_cap_i);
  assign exec_allow_o   = !taint_fault_o && has_caps && (!destructive_i || twokey_ok_o);

endmodule
