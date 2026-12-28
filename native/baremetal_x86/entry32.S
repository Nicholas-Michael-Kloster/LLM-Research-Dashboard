/*
 * Dual-Entry 32-Bit Protected-Mode Kernel Head for GEM-FlexOS Bare-Metal x86.
 *
 * Linked at physical 0x00100000 (1 MiB):
 *   - Offset 0x00: 2-byte jump over the Multiboot1 header -> works as flat binary
 *     entered from boot_stage1.S (EAX = 0x47454D31 "GEM1").
 *   - Offset 0x04: Multiboot1 header (0x1BADB002) -> works directly with
 *     qemu-system-i386 -kernel gem_flexos.elf or GRUB (EAX = 0x2BADB002).
 */

.code32
.section .text.boot, "ax"
.global _start
.extern gem_flexos_kmain
.extern __bss_start
.extern __bss_end

_start:
    jmp _start_real

.align 4
multiboot_header:
    .long 0x1BADB002          /* Multiboot1 magic */
    .long 0x00000000          /* flags */
    .long -(0x1BADB002)       /* checksum */

_start_real:
    cli
    cld
    /* Preserve boot magic passed in EAX across BSS zeroing */
    mov %eax, %esi

    /* Establish 64 KiB static zero-heap kernel stack in .bss */
    mov $kernel_stack_top, %esp
    xor %ebp, %ebp

    /* Zero .bss cleanly (guaranteed for both flat binary and ELF boot) */
    mov $__bss_start, %edi
    mov $__bss_end, %ecx
    sub %edi, %ecx
    xor %eax, %eax
    rep stosb

    /* Invoke C99 bare-metal kernel main(boot_magic) */
    push %esi
    call gem_flexos_kmain
    add $4, %esp

halt_forever:
    cli
    hlt
    jmp halt_forever

.section .bss
.align 16
kernel_stack_bottom:
    .skip 65536
kernel_stack_top:
