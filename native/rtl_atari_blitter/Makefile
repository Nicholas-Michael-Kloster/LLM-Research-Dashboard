# ============================================================================
# Atari ST BLiTTER ($FF8A00..$FF8A3D) RTL Verification Makefile
# Track 2 of the Crawly Crypt 16-Manual GEM Port
# ============================================================================

BUILD_DIR    ?= /tmp/atari_blitter_rtl_build
VERILATOR    ?= verilator
IVERILOG     ?= iverilog
VVP          ?= vvp
CC           ?= gcc
PYTHON_Z3    ?= /home/cowboy/security-tools/bin/python3

RTL_SRCS     := rtl/atari_blitter_pkg.sv rtl/atari_blitter_core.sv
C99_DIR      := ../c99
C99_SRC      := $(C99_DIR)/dri_atari_blitter.c
TB_CPP       := tb/tb_atari_blitter_lockstep.cpp
TB_ICARUS    := tb/tb_atari_blitter_icarus.sv

ICARUS_VVP   := $(BUILD_DIR)/tb_atari_blitter_icarus.vvp
C99_OBJ      := $(BUILD_DIR)/dri_atari_blitter.o
VERILATOR_BIN := $(BUILD_DIR)/obj_dir/Vatari_blitter_core

.PHONY: all lint sim-icarus sim-verilator prove-z3 clean

all: lint sim-icarus sim-verilator prove-z3

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

lint: $(BUILD_DIR)
	$(VERILATOR) --lint-only -Wall $(RTL_SRCS) --top-module atari_blitter_core
	$(VERILATOR) --lint-only -Wall -DFORMAL $(RTL_SRCS) --top-module atari_blitter_core
	$(IVERILOG) -g2012 -Wall -o $(BUILD_DIR)/lint_check.vvp $(RTL_SRCS)
	@rm -f $(BUILD_DIR)/lint_check.vvp
	@echo "LINT_PASS: Verilator (-Wall + FORMAL) and Icarus (-g2012 -Wall) 0 warnings"

sim-icarus: $(BUILD_DIR)
	$(IVERILOG) -g2012 -Wall -o $(ICARUS_VVP) $(RTL_SRCS) $(TB_ICARUS)
	$(VVP) $(ICARUS_VVP)

$(C99_OBJ): $(C99_SRC) $(C99_DIR)/dri_atari_blitter.h | $(BUILD_DIR)
	$(CC) -std=c99 -O2 -Wall -Wextra -Werror -I$(C99_DIR) -c $(C99_SRC) -o $(C99_OBJ)

sim-verilator: $(C99_OBJ)
	$(VERILATOR) --cc --exe --build -j 0 -Wall --top-module atari_blitter_core \
		--Mdir $(BUILD_DIR)/obj_dir \
		-CFLAGS "-O2 -I$(abspath $(C99_DIR))" \
		$(RTL_SRCS) $(TB_CPP) $(C99_OBJ)
	$(VERILATOR_BIN)

prove-z3:
	$(PYTHON_Z3) prove_atari_blitter_z3.py

clean:
	rm -rf $(BUILD_DIR)
