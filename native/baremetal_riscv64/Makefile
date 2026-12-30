# Freestanding 64-Bit RISC-V (RV64GC) Bare-Metal GEM Core-47 AI Kernel
# Zero Linux, zero OpenSBI (-bios none), zero glibc, zero heap.

RV64_CC ?= riscv64-unknown-elf-gcc
RV64_LD ?= riscv64-unknown-elf-ld
RV64_OBJCOPY ?= riscv64-unknown-elf-objcopy
QEMU_RV64 ?= qemu-system-riscv64

C99_DIR := ../c99
X86_DIR := ../baremetal_x86
BUILD_DIR ?= /tmp/gem_baremetal_rv64_build

CFLAGS := -march=rv64gc -mabi=lp64 -mcmodel=medany -ffreestanding -nostdlib \
          -fno-pie -fno-stack-protector -ffunction-sections -fdata-sections \
          -O2 -std=c99 -Wall -Wextra -Werror \
          -I$(X86_DIR)/include -I$(C99_DIR)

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
	$(C99_DIR)/dri_lcb_8b6b.c \
	$(C99_DIR)/dri_lcb_acoustic.c

OBJS := \
	$(BUILD_DIR)/entry_rv64.o \
	$(BUILD_DIR)/freestanding_rt.o \
	$(BUILD_DIR)/mpm_bridge.o \
	$(BUILD_DIR)/kmain_rv64.o \
	$(patsubst $(C99_DIR)/%.c,$(BUILD_DIR)/%.o,$(DRI_SRCS))

.PHONY: all test-qemu clean

all: $(BUILD_DIR)/gem_core47_ai_rv64.elf $(BUILD_DIR)/gem_core47_ai_rv64.bin

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/entry_rv64.o: entry_rv64.S | $(BUILD_DIR)
	$(RV64_CC) -march=rv64gc -mabi=lp64 -mcmodel=medany -ffreestanding -c $< -o $@

$(BUILD_DIR)/freestanding_rt.o: $(X86_DIR)/freestanding_rt.c | $(BUILD_DIR)
	$(RV64_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/mpm_bridge.o: $(X86_DIR)/mpm_bridge.c | $(BUILD_DIR)
	$(RV64_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/kmain_rv64.o: kmain_rv64.c | $(BUILD_DIR)
	$(RV64_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/dri_kernel.o: $(C99_DIR)/dri_kernel.c | $(BUILD_DIR)
	$(RV64_CC) $(CFLAGS) -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $< -o $@

$(BUILD_DIR)/%.o: $(C99_DIR)/%.c | $(BUILD_DIR)
	$(RV64_CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/gem_core47_ai_rv64.elf: $(OBJS) linker_rv64.ld
	$(RV64_LD) -T linker_rv64.ld --gc-sections -nostdlib --no-warn-rwx-segments $(OBJS) -o $@

$(BUILD_DIR)/gem_core47_ai_rv64.bin: $(BUILD_DIR)/gem_core47_ai_rv64.elf
	$(RV64_OBJCOPY) -O binary $< $@
	@stat -c "BUILT CORE-47 AI RV64GC: %s bytes -> %n" $@

test-qemu: $(BUILD_DIR)/gem_core47_ai_rv64.elf
	timeout 5s $(QEMU_RV64) -machine virt -bios none -m 32M -nographic -serial mon:stdio -kernel $< </dev/null

clean:
	rm -rf $(BUILD_DIR)
