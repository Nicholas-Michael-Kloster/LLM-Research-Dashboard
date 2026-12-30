/*
 * Clean-Room 512-Byte 16-Bit Real-Mode -> 32-Bit Protected-Mode BIOS Stage-1 Loader.
 *
 * Loaded by BIOS / SeaBIOS / El Torito at 0000:7C00 in 16-bit Real Mode (CR0.PE=0).
 * 1. Initializes COM1 (0x3F8) and prints CP/M-86 real-mode handoff banner.
 * 2. Reads KERNEL_SECTORS contiguous 512-byte sectors from LBA 1 onward on a
 *    1.44 MiB (18 sec/trk, 2 heads) disk into physical 0x00010000, advancing ES by
 *    0x0020 paragraphs per sector so 64 KiB DMA boundary wraparound is impossible.
 * 3. Enables A20 via port 0x92, loads a FlexOS-style PL0/PL3 flat 32-bit GDT,
 *    sets CR0.PE = 1, and far-jumps to 32-bit Protected Mode.
 * 4. Copies the loaded flat kernel from 0x00010000 up to 0x00100000 (1 MiB),
 *    sets EAX = 0x47454D31 ("GEM1" BIOS-stage1 magic), and enters _start at 1 MiB.
 */

#ifndef KERNEL_SECTORS
#define KERNEL_SECTORS 240
#endif

.code16
.section .text
.global _boot16

_boot16:
    cli
    cld
    xor %ax, %ax
    mov %ax, %ds
    mov %ax, %es
    mov %ax, %ss
    mov $0x7C00, %sp
    mov %dl, boot_drive

    /* Initialize COM1 0x3F8 (115200 8N1) for early real-mode serial trace */
    mov $0x03F9, %dx
    xor %al, %al
    out %al, %dx              /* IER = 0 */
    mov $0x03FB, %dx
    mov $0x80, %al
    out %al, %dx              /* DLAB = 1 */
    mov $0x03F8, %dx
    mov $0x01, %al
    out %al, %dx              /* divisor lo = 1 (115200) */
    mov $0x03F9, %dx
    xor %al, %al
    out %al, %dx              /* divisor hi = 0 */
    mov $0x03FB, %dx
    mov $0x03, %al
    out %al, %dx              /* 8N1 */
    mov $0x03FA, %dx
    mov $0xC7, %al
    out %al, %dx              /* FIFO enable/clear */

    mov $msg_stage1, %si
    call print_com1_16

    /* Re-enable BIOS interrupts for INT 13h floppy/CD IRQ6 completion */
    sti

    /* Read KERNEL_SECTORS sectors starting at LBA=1 into ES:0000 (0x1000:0000 = 64 KiB) */
    mov $1, %bp               /* current LBA */
    mov $KERNEL_SECTORS, %di  /* remaining sectors */
    mov $0x1000, %ax
    mov %ax, %es

read_loop:
    test %di, %di
    jz read_done

    /* Convert LBA (%bp) -> CHS for 1.44 MiB floppy (18 sectors/track, 2 heads) */
    mov %bp, %ax
    xor %dx, %dx
    mov $18, %bx
    div %bx                   /* ax = track, dx = sec0 (0..17) */
    inc %dl                   /* sector is 1-based (1..18) */
    mov %dl, %cl              /* CL = sector (preserved across next div via BX!) */

    xor %dx, %dx
    mov $2, %bx
    div %bx                   /* ax = cyl, dx = head (0..1) */
    mov %al, %ch              /* CH = cyl low 8 bits */
    shl $6, %ah
    or %ah, %cl               /* CL[7:6] = cyl high 2 bits */
    mov %dl, %dh              /* DH = head */
    mov boot_drive, %dl       /* DL = BIOS drive */

    mov $3, %si               /* 3 retries per sector */
retry_read:
    push %ax
    push %cx
    push %dx
    xor %bx, %bx              /* ES:0000 */
    mov $0x0201, %ax          /* INT 13h AH=02h, AL=1 sector */
    int $0x13
    pop %dx
    pop %cx
    pop %ax
    jnc read_ok

    dec %si
    jz disk_fail
    push %ax
    xor %ax, %ax              /* INT 13h AH=00h reset drive */
    int $0x13
    pop %ax
    jmp retry_read

read_ok:
    mov %es, %ax
    add $0x0020, %ax          /* advance destination by 512 bytes (32 paragraphs) */
    mov %ax, %es
    inc %bp
    dec %di
    jmp read_loop

disk_fail:
    mov $msg_err, %si
    call print_com1_16
halt16:
    cli
    hlt
    jmp halt16

read_done:
    cli
    /* Enable Fast A20 gate */
    in $0x92, %al
    or $0x02, %al
    and $0xFE, %al
    out %al, $0x92

    /* Load flat FlexOS 32-bit GDT (PL0 + PL3 segments) and enter Protected Mode */
    lgdt gdt_desc
    mov %cr0, %eax
    or $0x00000001, %eax
    mov %eax, %cr0
    ljmp $0x08, $pm32_trampoline

print_com1_16:
    lodsb
    test %al, %al
    jz print_done_16
    push %ax
    mov $0x03FD, %dx
wait_tx_16:
    in %dx, %al
    test $0x20, %al
    jz wait_tx_16
    pop %ax
    mov $0x03F8, %dx
    out %al, %dx
    jmp print_com1_16
print_done_16:
    ret

.code32
pm32_trampoline:
    mov $0x10, %ax
    mov %ax, %ds
    mov %ax, %es
    mov %ax, %fs
    mov %ax, %gs
    mov %ax, %ss
    mov $0x00090000, %esp

    /* Copy loaded flat kernel image from 0x00010000 -> 0x00100000 (1 MiB) */
    cld
    mov $0x00010000, %esi
    mov $0x00100000, %edi
    mov $(KERNEL_SECTORS * 128), %ecx
    rep movsl

    /* Pass "GEM1" BIOS Stage-1 boot magic in EAX and jump to 1 MiB kernel entry */
    mov $0x47454D31, %eax
    mov $0x00100000, %edx
    jmp *%edx

.align 8
gdt_start:
    /* 0x00: NULL */
    .quad 0x0000000000000000
    /* 0x08: PL0 Ring-0 32-bit Code (base=0, limit=4 GiB) */
    .quad 0x00CF9A000000FFFF
    /* 0x10: PL0 Ring-0 32-bit Data (base=0, limit=4 GiB) */
    .quad 0x00CF92000000FFFF
    /* 0x18: PL3 Ring-3 32-bit Code (base=0, limit=4 GiB) */
    .quad 0x00CFFA000000FFFF
    /* 0x20: PL3 Ring-3 32-bit Data (base=0, limit=4 GiB) */
    .quad 0x00CFF2000000FFFF
gdt_end:

gdt_desc:
    .word (gdt_end - gdt_start - 1)
    .long gdt_start

boot_drive:
    .byte 0

msg_stage1:
#ifdef GEM_CORE47_PUBLIC
    .asciz "[GEM-CORE47] CR0.PE=0 -> PM32...\r\n"
msg_err:
    .asciz "[GEM-CORE47] INT13 ERR\r\n"
#else
    .asciz "[CPM86-STAGE1] CR0.PE=0 -> FLEXOS32 PM...\r\n"
msg_err:
    .asciz "[CPM86-STAGE1] INT13 ERR\r\n"
#endif

.org 510
.word 0xAA55
