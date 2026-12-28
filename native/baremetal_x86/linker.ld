ENTRY(_start)

SECTIONS
{
    . = 0x00100000;
    __kernel_start = .;

    .text ALIGN(4) : {
        *(.text.boot)
        *(.text*)
    }

    .rodata ALIGN(16) : {
        *(.rodata*)
    }

    .data ALIGN(16) : {
        *(.data*)
    }

    __flat_end = .;

    .bss ALIGN(16) : {
        __bss_start = .;
        *(COMMON)
        *(.bss*)
        __bss_end = .;
    }

    __kernel_end = .;

    /DISCARD/ : {
        *(.eh_frame*)
        *(.comment*)
        *(.note*)
    }
}
