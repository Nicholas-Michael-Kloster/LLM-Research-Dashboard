# Nuclide Research ||| - GEM-G1 Hardware VDI GPU Build, Dual-Sim, Z3 & Silicon Synthesis
RTL_SRCS := \
	rtl/gem_gpu_pkg.sv \
	rtl/gem_gpu_roms.sv \
	rtl/gem_gpu_cmd_fifo.sv \
	rtl/gem_gpu_ctx_sram.sv \
	rtl/gem_gpu_xform_clip.sv \
	rtl/gem_gpu_rop_blitter.sv \
	rtl/gem_gpu_line_poly.sv \
	rtl/gem_gpu_gdp_curve.sv \
	rtl/gem_gpu_text_fx.sv \
	rtl/gem_gpu_crtc_cursor.sv \
	rtl/gem_gpu_top.sv

BUILD_DIR ?= /tmp/gem_gpu_rtl_build
C99_DIR   := ../c99
PYTHON3   ?= /home/cowboy/security-tools/bin/python3

.PHONY: all lint sim-icarus sim-verilator prove-z3 synth-ecp5 synth-sky130 shared clean

all: lint sim-icarus sim-verilator prove-z3 shared synth-ecp5

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

lint:
	verilator --lint-only -Wall -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM --top-module gem_gpu_top $(RTL_SRCS)
	verilator --lint-only -Wall -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM --top-module gem_gpu_fpga_top $(RTL_SRCS) rtl/gem_gpu_fpga_top.sv

sim-icarus: $(BUILD_DIR)
	iverilog -g2012 -o $(BUILD_DIR)/tb_gem_gpu_icarus.vvp $(RTL_SRCS) tb/tb_gem_gpu_icarus.sv
	vvp $(BUILD_DIR)/tb_gem_gpu_icarus.vvp

sim-verilator: $(BUILD_DIR)
	verilator --cc --exe --build -O2 -Wall -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM \
		--top-module gem_gpu_top \
		--Mdir $(BUILD_DIR)/obj_tb \
		-I$(C99_DIR) \
		-CFLAGS "-O2 -I$(CURDIR)/$(C99_DIR)" \
		$(RTL_SRCS) tb/tb_gem_gpu_lockstep.cpp \
		-o $(BUILD_DIR)/tb_gem_gpu_lockstep
	$(BUILD_DIR)/tb_gem_gpu_lockstep

shared: $(BUILD_DIR)
	verilator --cc -O2 -Wall -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM \
		--top-module gem_gpu_top \
		--Mdir $(BUILD_DIR)/obj_so \
		--prefix Vgem_gpu_top \
		-CFLAGS "-O2 -fPIC" \
		$(RTL_SRCS)
	$(MAKE) -C $(BUILD_DIR)/obj_so -f Vgem_gpu_top.mk CXXFLAGS="-O2 -fPIC"
	g++ -shared -fPIC -O2 -std=c++17 \
		-I$(BUILD_DIR)/obj_so \
		-I/usr/share/verilator/include \
		-I/usr/share/verilator/include/vltstd \
		-I$(C99_DIR) \
		$(C99_DIR)/gem_gpu_vdi_drv.cpp \
		$(BUILD_DIR)/obj_so/Vgem_gpu_top__ALL.a \
		/usr/share/verilator/include/verilated.cpp \
		/usr/share/verilator/include/verilated_threads.cpp \
		-L$(C99_DIR) -lgem_vdi -Wl,-rpath,'$$ORIGIN' \
		-o $(C99_DIR)/libgem_gpu_rtl.so
	@ls -lh $(C99_DIR)/libgem_gpu_rtl.so

prove-z3: $(BUILD_DIR)
	$(PYTHON3) prove_gem_gpu_z3.py $(BUILD_DIR)/gem_gpu_z3_receipt.json

synth-ecp5: $(BUILD_DIR)
	chmod +x synth_ecp5_gpu.sh
	./synth_ecp5_gpu.sh $(BUILD_DIR)/ecp5_proof

synth-sky130: $(BUILD_DIR)
	mkdir -p $(BUILD_DIR)/sky130_proof
	yosys -q -l $(BUILD_DIR)/sky130_proof/gem_gpu_sky130_yosys.log -p \
		"read_verilog -sv $(RTL_SRCS); synth -flatten -top gem_gpu_top; abc -g cmos2; stat"
	@grep -A 25 "^=== gem_gpu_top ===" $(BUILD_DIR)/sky130_proof/gem_gpu_sky130_yosys.log | tail -n 26

clean:
	rm -rf $(BUILD_DIR)
