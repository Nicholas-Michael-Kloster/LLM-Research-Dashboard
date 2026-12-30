# Freestanding Zero-Heap WebAssembly (wasm32) GEM Core-47 (C47) Silicon Kernel
# Links ALL 12 zero-heap Digital Research C99 kernels into a < 64 KiB (C47 < C64)
# zero-import, zero-libc, zero-heap wasm32 binary for Commodore64 (iPhone 15 A16).

WASM_CC ?= clang-18
WASM_LD ?= wasm-ld-18
PYTHON3 ?= python3

C99_DIR := ../c99
X86_DIR := ../baremetal_x86
BUILD_DIR ?= /tmp/gem_baremetal_wasm_build

CFLAGS := --target=wasm32 -Oz -flto -std=c99 -ffreestanding -nostdlib \
          -fno-builtin -fno-stack-protector \
          -ffunction-sections -fdata-sections \
          -Wall -Wextra -Werror -DGEM_CORE47_PUBLIC=1 \
          -I$(X86_DIR)/include -I$(C99_DIR)

LDFLAGS := --no-entry --gc-sections --strip-all --allow-undefined-file=/dev/null

DRI_SRCS := \
	$(C99_DIR)/dri_kernel.c \
	$(C99_DIR)/dri_cern_primitives.c \
	$(C99_DIR)/dri_flexos_async.c \
	$(C99_DIR)/dri_flexos_net_v86.c \
	$(C99_DIR)/dri_ccpm20_xios.c \
	$(C99_DIR)/dri_ccpm31_xios.c \
	$(C99_DIR)/dri_cdos386.c \
	$(C99_DIR)/dri_cdos_vmm.c \
	$(C99_DIR)/dri_access_btree.c \
	$(C99_DIR)/dri_cb80_bcd.c \
	$(C99_DIR)/dri_sid_debug.c \
	$(C99_DIR)/dri_comms_v2.c \
	$(C99_DIR)/dri_ai_intuitive.c \
	$(C99_DIR)/dri_lcb_8b6b.c

OBJS := \
	$(BUILD_DIR)/freestanding_rt.o \
	$(BUILD_DIR)/mpm_bridge.o \
	$(BUILD_DIR)/kmain_wasm.o \
	$(patsubst $(C99_DIR)/%.c,$(BUILD_DIR)/%.o,$(DRI_SRCS))

.PHONY: all clean check

all: $(BUILD_DIR)/core47_c64.wasm check

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/freestanding_rt.o: $(X86_DIR)/freestanding_rt.c | $(BUILD_DIR)
	$(WASM_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/mpm_bridge.o: $(X86_DIR)/mpm_bridge.c | $(BUILD_DIR)
	$(WASM_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/kmain_wasm.o: kmain_wasm.c | $(BUILD_DIR)
	$(WASM_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/dri_kernel.o: $(C99_DIR)/dri_kernel.c | $(BUILD_DIR)
	$(WASM_CC) $(CFLAGS) -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $< -o $@

$(BUILD_DIR)/%.o: $(C99_DIR)/%.c | $(BUILD_DIR)
	$(WASM_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/core47_c64.wasm: $(OBJS)
	$(WASM_LD) --no-entry --gc-sections --strip-all $(OBJS) -o $@

check: $(BUILD_DIR)/core47_c64.wasm
	@$(PYTHON3) -c 'import hashlib, pathlib, sys; \
p = pathlib.Path(sys.argv[1]); \
b = p.read_bytes(); \
assert b[:4] == b"\x00asm", "invalid wasm magic"; \
assert len(b) <= 65536, f"C47<C64 violation: {len(b)} B > 65536 B"; \
spare = 65536 - len(b); \
sha = hashlib.sha384(b).hexdigest()[:24]; \
print(f"BUILT CORE-47 WASM: {len(b)} bytes | Spare inside 64 KB C64 RAM: {spare} bytes ({spare/1024:.1f} KB) | SHA-384={sha}...")' $(BUILD_DIR)/core47_c64.wasm

clean:
	rm -rf $(BUILD_DIR)
