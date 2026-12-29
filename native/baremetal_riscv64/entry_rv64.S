/* Nuclide Research ||| GEM Core-47 AI - RISC-V 64 (RV64GC) M-Mode Entry */
.section .text.entry, "ax"
.global _start
.extern __bss_start
.extern __bss_end
.extern __stack_top
.extern gem_core47_rv64_kmain

_start:
    /* Only hart 0 boots the RT enclave; park auxiliary harts cleanly */
    csrr t0, mhartid
    bnez t0, .Lpark

    /* Set up static zero-heap M-mode stack */
    la sp, __stack_top

    /* Zero static BSS section */
    la t1, __bss_start
    la t2, __bss_end
.Lbss_loop:
    bgeu t1, t2, .Lbss_done
    sd zero, 0(t1)
    addi t1, t1, 8
    j .Lbss_loop
.Lbss_done:

    mv a0, t0
    call gem_core47_rv64_kmain

.Lpark:
    wfi
    j .Lpark
