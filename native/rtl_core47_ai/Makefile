# Nuclide Research ||| GEM Core-47 AI - SystemVerilog Lockstep & Open-PDK Synthesis
RTL_SRCS := \
	rtl/gem_core47_ai_abi_pkg.sv \
	rtl/gem_c47_star_hub.sv \
	rtl/gem_c47_cam_l0.sv \
	rtl/gem_c47_epistemic_unit.sv \
	rtl/gem_c47_taint_cap_mmu.sv \
	rtl/gem_c47_fftv_tmr_interlock.sv \
	rtl/gem_c47_ai_top.sv

BUILD_DIR ?= /tmp/gem_rtl_core47_ai
VECTORS ?= /tmp/gem_c47_rtl_vectors.hex

.PHONY: all sim lint synth-ecp5 synth-sky130 clean

all: lint sim synth-ecp5 synth-sky130

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME -Wno-UNUSED --top-module gem_c47_ai_top $(RTL_SRCS)

sim: $(BUILD_DIR)
	test -f $(VECTORS)
	iverilog -g2012 -o $(BUILD_DIR)/sim_lockstep $(RTL_SRCS) tb/tb_gem_c47_ai_lockstep.sv
	vvp $(BUILD_DIR)/sim_lockstep

synth-ecp5: $(BUILD_DIR)
	yosys -q -l $(BUILD_DIR)/yosys_ecp5.log -p "read_verilog -sv $(RTL_SRCS); synth_ecp5 -top gem_c47_ai_top -json $(BUILD_DIR)/gem_c47_ai_ecp5.json; stat"
	@echo "=== YOSYS LATTICE ECP5-85F SYNTHESIS SUMMARY ==="
	@grep -A 30 "Printing statistics." $(BUILD_DIR)/yosys_ecp5.log | tail -n 32

synth-sky130: $(BUILD_DIR)
	yosys -q -l $(BUILD_DIR)/yosys_sky130.log -p "read_verilog -sv $(RTL_SRCS); synth -flatten -top gem_c47_ai_top; abc -g cmos2; stat"
	@echo "=== YOSYS 130NM SKY130 CMOS2 FLATTENED STANDARD-CELL GATE SUMMARY ==="
	@grep -A 25 "Printing statistics." $(BUILD_DIR)/yosys_sky130.log | tail -n 26

clean:
	rm -rf $(BUILD_DIR)
