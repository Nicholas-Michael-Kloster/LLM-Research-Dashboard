# Freestanding AArch64 Bare-Metal + Google Pixel 7 (Tensor G2 ARMv8.2-A) Build
# Builds ALL 12 zero-heap Digital Research C99 kernels for ARM64:
#   1. gem_flexos_arm64.elf / .bin : true -ffreestanding -nostdlib bare-metal EL1 kernel
#   2. gem_flexos_pixel7_arm64     : static ARM64 ELF binary for Google Pixel 7 (ADB/Termux/AVF)
#   3. libgem_flexos_arm64.so      : shared ARM64 library for Pixel 7 NextOS / Android JNI

ARM64_CC ?= aarch64-linux-gnu-gcc
ARM64_LD ?= aarch64-linux-gnu-ld
ARM64_OBJCOPY ?= aarch64-linux-gnu-objcopy

C99_DIR := ../c99
X86_DIR := ../baremetal_x86
BUILD_DIR ?= /tmp/gem_baremetal_arm64_build

BM_CFLAGS := -ffreestanding -nostdlib -fno-pie -fno-stack-protector \
             -ffunction-sections -fdata-sections \
             -O2 -std=c99 -Wall -Wextra -Werror \
             -I$(X86_DIR)/include -I$(C99_DIR)

PIXEL_CFLAGS := -march=armv8.2-a+crc -O2 -std=c99 -Wall -Wextra -Werror -I$(C99_DIR)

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

BM_OBJS := \
	$(BUILD_DIR)/entry_arm64.o \
	$(BUILD_DIR)/freestanding_rt.o \
	$(BUILD_DIR)/mpm_bridge.o \
	$(BUILD_DIR)/kmain_arm64.o \
	$(patsubst $(C99_DIR)/%.c,$(BUILD_DIR)/%.o,$(DRI_SRCS))

.PHONY: all clean baremetal pixel7

all: baremetal pixel7

baremetal: $(BUILD_DIR)/gem_flexos_arm64.elf $(BUILD_DIR)/gem_flexos_arm64.bin

pixel7: $(BUILD_DIR)/gem_flexos_pixel7_arm64 $(BUILD_DIR)/libgem_flexos_arm64.so

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/entry_arm64.o: entry_arm64.S | $(BUILD_DIR)
	$(ARM64_CC) -ffreestanding -c $< -o $@

$(BUILD_DIR)/freestanding_rt.o: $(X86_DIR)/freestanding_rt.c | $(BUILD_DIR)
	$(ARM64_CC) $(BM_CFLAGS) -c $< -o $@

$(BUILD_DIR)/mpm_bridge.o: $(X86_DIR)/mpm_bridge.c | $(BUILD_DIR)
	$(ARM64_CC) $(BM_CFLAGS) -c $< -o $@

$(BUILD_DIR)/kmain_arm64.o: kmain_arm64.c | $(BUILD_DIR)
	$(ARM64_CC) $(BM_CFLAGS) -c $< -o $@

$(BUILD_DIR)/dri_kernel.o: $(C99_DIR)/dri_kernel.c | $(BUILD_DIR)
	$(ARM64_CC) $(BM_CFLAGS) -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $< -o $@

$(BUILD_DIR)/%.o: $(C99_DIR)/%.c | $(BUILD_DIR)
	$(ARM64_CC) $(BM_CFLAGS) -c $< -o $@

$(BUILD_DIR)/gem_flexos_arm64.elf: $(BM_OBJS) linker_arm64.ld
	$(ARM64_LD) -T linker_arm64.ld --gc-sections -nostdlib --no-warn-rwx-segments $(BM_OBJS) -o $@

$(BUILD_DIR)/gem_flexos_arm64.bin: $(BUILD_DIR)/gem_flexos_arm64.elf
	$(ARM64_OBJCOPY) -O binary $< $@

$(BUILD_DIR)/gem_flexos_pixel7_arm64: pixel7_shell_main.c $(X86_DIR)/mpm_bridge.c $(DRI_SRCS) | $(BUILD_DIR)
	$(ARM64_CC) $(PIXEL_CFLAGS) -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $(C99_DIR)/dri_kernel.c -o $(BUILD_DIR)/p7_dri_kernel.o
	$(ARM64_CC) $(PIXEL_CFLAGS) -static \
		pixel7_shell_main.c $(X86_DIR)/mpm_bridge.c $(BUILD_DIR)/p7_dri_kernel.o \
		$(filter-out $(C99_DIR)/dri_kernel.c,$(DRI_SRCS)) -o $@

$(BUILD_DIR)/libgem_flexos_arm64.so: $(DRI_SRCS) | $(BUILD_DIR)
	$(ARM64_CC) $(PIXEL_CFLAGS) -fPIC -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $(C99_DIR)/dri_kernel.c -o $(BUILD_DIR)/so_dri_kernel.o
	$(ARM64_CC) $(PIXEL_CFLAGS) -fPIC -shared \
		$(BUILD_DIR)/so_dri_kernel.o \
		$(filter-out $(C99_DIR)/dri_kernel.c,$(DRI_SRCS)) -o $@

clean:
	rm -rf $(BUILD_DIR)
