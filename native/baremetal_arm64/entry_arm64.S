/*
 * Freestanding 64-Bit ARMv8-A (AArch64) Bare-Metal Entry for GEM-FlexOS.
 * Targets ARM64 virt, Raspberry Pi 4/5, and Google Pixel 7 AVF/pKVM EL1 enclaves.
 * Zero libc, zero libgcc, zero heap.
 */

.section .text.boot, "ax"
.global _start
.extern gem_flexos_arm64_kmain
.extern __bss_start
.extern __bss_end

_start:
    /* Mask asynchronous interrupts (DAIF) */
    msr daifset, #0xf

    /* Park secondary CPUs (MPIDR_EL1 & 0xFF != 0) */
    mrs x0, mpidr_el1
    and x0, x0, #0xff
    cbnz x0, park_core

    /* Read current exception level (bits [3:2] of CurrentEL) -> x19 */
    mrs x19, CurrentEL
    lsr x19, x19, #2
    and x19, x19, #3

    /* Enable EL1 FP/SIMD access in CPACR_EL1 (bits [21:20] = 0b11) when in EL1 */
    cmp x19, #1
    b.ne skip_fp_en
    mov x0, #(3 << 20)
    msr cpacr_el1, x0
    isb
skip_fp_en:

    /* Set 64 KiB 16-byte-aligned static stack in .bss */
    ldr x0, =arm64_stack_top
    mov sp, x0

    /* Zero .bss cleanly */
    ldr x1, =__bss_start
    ldr x2, =__bss_end
bss_loop:
    cmp x1, x2
    b.hs bss_done
    str xzr, [x1], #8
    b bss_loop
bss_done:

    /* Call C99 kernel main(current_el) */
    mov x0, x19
    bl gem_flexos_arm64_kmain

park_core:
    wfe
    b park_core

.section .bss
.align 16
arm64_stack_bottom:
    .skip 65536
arm64_stack_top:
