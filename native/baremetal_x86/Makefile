# Freestanding 32-Bit x86 Bare-Metal GEM-FlexOS Kernel & Bootable Image Build
# Zero glibc, zero libgcc, zero heap, zero host /boot mutations.

CC ?= gcc
LD ?= ld
OBJCOPY ?= objcopy
XORRISO ?= xorriso
PYTHON3 ?= python3

C99_DIR := ../c99
BUILD_DIR ?= /tmp/gem_baremetal_build
KERNEL_SECTORS ?= 256

CFLAGS := -m32 -ffreestanding -nostdlib -fno-pie -fno-stack-protector \
          -ffunction-sections -fdata-sections \
          -mno-sse -mno-mmx -mno-avx -O2 -std=c99 -Wall -Wextra -Werror \
          -Iinclude -I$(C99_DIR) $(EXTRA_CFLAGS)

LDFLAGS := -m elf_i386 -T linker.ld --gc-sections -nostdlib --no-warn-rwx-segments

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
	$(C99_DIR)/dri_gem_vdi.c \
	$(C99_DIR)/dri_gem_aes.c \
	$(C99_DIR)/dri_atari_blitter.c \
	$(C99_DIR)/dri_gemdos_exec.c \
	$(C99_DIR)/dri_xhdi_unix.c

LOCAL_SRCS := freestanding_rt.c mpm_bridge.c kmain.c

OBJS := $(BUILD_DIR)/entry32.o \
        $(patsubst %.c,$(BUILD_DIR)/%.o,$(LOCAL_SRCS)) \
        $(patsubst $(C99_DIR)/%.c,$(BUILD_DIR)/%.o,$(DRI_SRCS))

.PHONY: all clean iso check

all: $(BUILD_DIR)/gem_flexos.elf $(BUILD_DIR)/gem_flexos_bios.img

iso: $(BUILD_DIR)/gem_flexos_appliance.iso

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/entry32.o: entry32.S | $(BUILD_DIR)
	$(CC) -m32 -ffreestanding -c $< -o $@

$(BUILD_DIR)/%.o: %.c | $(BUILD_DIR)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/dri_kernel.o: $(C99_DIR)/dri_kernel.c | $(BUILD_DIR)
	$(CC) $(CFLAGS) -Ddri_fftv_init=dri_kernel_fftv_init -Ddri_fftv_observe=dri_kernel_fftv_observe -c $< -o $@

$(BUILD_DIR)/%.o: $(C99_DIR)/%.c | $(BUILD_DIR)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD_DIR)/gem_flexos.elf: $(OBJS) linker.ld
	$(LD) $(LDFLAGS) $(OBJS) -o $@

$(BUILD_DIR)/gem_flexos_flat.bin: $(BUILD_DIR)/gem_flexos.elf
	$(OBJCOPY) -O binary $< $@

$(BUILD_DIR)/boot_stage1.bin: boot_stage1.S $(BUILD_DIR)/gem_flexos_flat.bin
	$(CC) -m32 -ffreestanding -DKERNEL_SECTORS=$(KERNEL_SECTORS) $(EXTRA_CFLAGS) -c boot_stage1.S -o $(BUILD_DIR)/boot_stage1.o
	$(LD) -m elf_i386 -Ttext 0x7C00 --oformat binary $(BUILD_DIR)/boot_stage1.o -o $@

$(BUILD_DIR)/gem_flexos_bios.img: $(BUILD_DIR)/boot_stage1.bin $(BUILD_DIR)/gem_flexos_flat.bin
	$(PYTHON3) -c 'import pathlib, sys; \
b = pathlib.Path(sys.argv[1]).read_bytes(); \
k = pathlib.Path(sys.argv[2]).read_bytes(); \
max_k = int(sys.argv[4]) * 512; \
assert len(b) == 512 and b[510:512] == b"\x55\xAA", f"bad stage1 len={len(b)}"; \
assert len(k) <= max_k, f"flat kernel {len(k)} B exceeds {max_k} B ({sys.argv[4]} sectors)"; \
img = bytearray(1474560); \
img[0:512] = b; \
img[512:512+len(k)] = k; \
pathlib.Path(sys.argv[3]).write_bytes(bytes(img)); \
print(f"BUILT BIOS 1.44MiB IMG: stage1=512B flat_kernel={len(k)}B ({(len(k)+511)//512} sectors) -> {sys.argv[3]}")' \
	$(BUILD_DIR)/boot_stage1.bin $(BUILD_DIR)/gem_flexos_flat.bin $@ $(KERNEL_SECTORS)

$(BUILD_DIR)/gem_flexos_appliance.iso: $(BUILD_DIR)/gem_flexos_bios.img
	mkdir -p $(BUILD_DIR)/iso_root
	cp $(BUILD_DIR)/gem_flexos_bios.img $(BUILD_DIR)/iso_root/gem_flexos_bios.img
	$(XORRISO) -as mkisofs -quiet -R -J -V "GEM_FLEXOS_386" \
		-b gem_flexos_bios.img -c boot.cat \
		-o $@ $(BUILD_DIR)/iso_root
	ls -lh $@

clean:
	rm -rf $(BUILD_DIR)
