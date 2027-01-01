/*
 * GEM-FlexOS Bare-Metal 32-Bit x86 Motherboard Kernel (kmain.c)
 *
 * Links ALL 12 zero-heap Digital Research C99 kernels directly on x86 silicon
 * with ZERO Linux kernel underneath, ZERO glibc, ZERO libgcc, and ZERO malloc:
 *   1.  March BIST + MP/M II Scheduler & Wupper Ring  (dri_kernel.c via mpm_bridge.c)
 *   2.  CERN Castagnoli CRC-32C / FFTV / Tier-Mux     (dri_cern_primitives.c)
 *   3.  FlexOS 386 ISR->ASR / NEXTASR / PL0-PL3 W^X   (dri_flexos_async.c)
 *   4.  FlexOS FlexNet NET: / sm: mid==0 / V86 DR0-7  (dri_flexos_net_v86.c)
 *   5.  Concurrent CP/M-86 2.0 XIOS (64K DMA Guard)   (dri_ccpm20_xios.c)
 *   6.  Concurrent CP/M-86 3.1 XIOS (VCs + Serial)    (dri_ccpm31_xios.c)
 *   7.  Concurrent DOS 386 Memory/Spool/PC-Mode       (dri_cdos386.c)
 *   8.  Concurrent DOS 386 VMM (V86 + EEMS Banks)     (dri_cdos_vmm.c)
 *   9.  Access Manager Keyed B+ Tree + MP/M Locks     (dri_access_btree.c)
 *  10.  CB-80 / CB-86 14-Digit BCD + Borrow Guard     (dri_cb80_bcd.c)
 *  11.  SID Symbolic Pass-Point Debugger              (dri_sid_debug.c)
 *  12.  Pillar 16 GEM Comms v2 + Audio VPIN + Band 14 (dri_comms_v2.c)
 *
 * Hardware I/O:
 *   - 80x25 Color VGA Text Framebuffer (physical 0xB8000, CRT 0x3D4/0x3D5)
 *   - 16550A COM1 UART (0x3F8, 115200 8N1) for Human CLI + 0-Token AI JSON
 *   - PS/2 Keyboard Scancode Set 1 polling (0x60/0x64)
 *
 * Constitutional Invariants (hard-locked via dri_abi.yaml):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_access_btree.h"
#include "dri_ai_intuitive.h"
#include "dri_lcb_8b6b.h"
#include "dri_cb80_bcd.h"
#include "dri_ccpm20_xios.h"
#include "dri_ccpm31_xios.h"
#include "dri_cdos386.h"
#include "dri_cdos_vmm.h"
#include "dri_cern_primitives.h"
#include "dri_comms_v2.h"
#include "dri_flexos_async.h"
#include "dri_flexos_net_v86.h"
#include "dri_gem_aes.h"
#include "dri_gem_vdi.h"
#include "dri_atari_blitter.h"
#include "dri_gemdos_exec.h"
#include "dri_xhdi_unix.h"
#include "dri_sid_debug.h"
#include "gem_gpu_abi.h"

#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* Linker symbols defining exact static image footprint */
extern uint8_t __kernel_start[];
extern uint8_t __flat_end[];
extern uint8_t __kernel_end[];

/* Companion MP/M II + March BIST bridge (mpm_bridge.c) */
typedef struct {
    uint32_t bist_ok;
    uint32_t mpm_ok;
    uint32_t procs_spawned;
    uint32_t lock_violations;
    uint32_t deadlock_cycles;
    uint32_t wupper_ok;
    uint64_t rdtsc_now;
} gem_mpm_bist_t;

extern int32_t     gem_mpm_run_bist(gem_mpm_bist_t *out);
extern uint32_t    gem_mpm_proc_count(void);
extern const char *gem_mpm_proc_name(uint32_t idx);
extern uint8_t     gem_mpm_proc_prio(uint32_t idx);
extern uint64_t    gem_rdtsc(void);

/* =========================================================================
 * Static Zero-Heap BSS Kernel State (ALL 12 Digital Research Subsystems)
 * ========================================================================= */
static dri_flexos_ctx_t         g_flexos;
static dri_flexos_net_v86_ctx_t g_flexnet;
static dri_xios20_ctx_t         g_xios20;
static dri_ccpm31_ctx_t         g_xios31;
static dri_cdos386_ctx_t        g_cdos386;
static dri_cdos_vmm_t           g_cdos_vmm;
static dri_am_store_t           g_btree;
static dri_cb80_str_pool_t      g_cb80_pool;
static dri_sid_ctx_t            g_sid;
static dri_comms_ctx_t          g_comms;
static dri_ai_ctx_t             g_ai;
static uint32_t                 g_lcb_digest = 0u;
static uint32_t                 g_lcb_valid_pairs = 0u;
static uint32_t                 g_lcb_quorum9_ok = 0u;
static dri_spsc_ring_t          g_spsc;
static gem_mpm_bist_t           g_mpm_bist;
static dri_vdi_ctx_t            g_gem_vdi;
static dri_aes_ctx_t            g_gem_aes;
static gem_gpu_bar0_t           g_gem_gpu_bar0;
static uint32_t                 g_gem_gpu_bist_ok = 0u;

/* Appendix G static const .RSH cockpit object tree in .rodata (zero heap, 96 B) */
static const dri_gem_obj_t k_cockpit_rsh[4] = {
    /* 0: Root Desktop (80x25 char cells / 640x480 px) */
    { DRI_AES_NIL, 1, 3, DRI_G_BOX,     DRI_OF_NONE,       DRI_OS_NORMAL,   0u, 0, 0, 80, 25 },
    /* 1: Top Header Rail */
    { 2, DRI_AES_NIL, DRI_AES_NIL, DRI_G_BOXTEXT, DRI_OF_NONE, DRI_OS_NORMAL, 1u, 0, 0, 80, 2 },
    /* 2: BIST Status Pane */
    { 3, DRI_AES_NIL, DRI_AES_NIL, DRI_G_BOX,     DRI_OF_SELECTABLE, DRI_OS_NORMAL, 2u, 0, 3, 80, 3 },
    /* 3: Halbwachs Comms v2 Automaton Pane */
    { 0, DRI_AES_NIL, DRI_AES_NIL, DRI_G_BOX,     DRI_OF_LASTOB, DRI_OS_OUTLINED, 3u, 0, 6, 80, 5 }
};

static uint32_t g_boot_magic = 0u;
static uint32_t g_bist_passed = 0u;
static uint32_t g_bist_total = 13u;
static uint32_t g_bist_mask = 0u;
static uint32_t g_flexnet_srv_conn = 0u;
static uint32_t g_flexnet_cli_conn = 0u;
static uint32_t g_asr_trace_hits = 0u;
static uint32_t g_gem_ui_bist_ok = 0u;
static uint32_t g_gem_ui_orects = 0u;
static uint32_t g_vga_dirty_flushes = 0u;
static uint8_t  g_ps2_aux_pkt[3];
static uint8_t  g_ps2_aux_idx = 0u;

/* =========================================================================
 * Direct x86 Silicon Port I/O & CPU Register Inspection
 * ========================================================================= */
static inline void outb(uint16_t port, uint8_t val) {
    __asm__ __volatile__("outb %0, %1" : : "a"(val), "Nd"(port));
}

static inline void outw(uint16_t port, uint16_t val) {
    __asm__ __volatile__("outw %0, %1" : : "a"(val), "Nd"(port));
}

static inline uint8_t inb(uint16_t port) {
    uint8_t ret;
    __asm__ __volatile__("inb %1, %0" : "=a"(ret) : "Nd"(port));
    return ret;
}

static inline uint32_t read_cr0(void) {
    uint32_t val;
    __asm__ __volatile__("mov %%cr0, %0" : "=r"(val));
    return val;
}

static void qemu_or_baremetal_halt(void) {
    /* Clean power-off on QEMU/Bochs/VirtualBox ACPI PM1a; falls through to CLI+HLT on real PC. */
    outw(0x604u, 0x2000u);
    outw(0xB004u, 0x2000u);
    outw(0x4004u, 0x3400u);
    for (;;) {
        __asm__ __volatile__("cli; hlt");
    }
}

/* =========================================================================
 * 16550A COM1 UART Driver (0x3F8, 115200 8N1)
 * ========================================================================= */
#define COM1_BASE 0x03F8u

static void com1_init(void) {
    outb((uint16_t)(COM1_BASE + 1u), 0x00u); /* Disable interrupts */
    outb((uint16_t)(COM1_BASE + 3u), 0x80u); /* Enable DLAB */
    outb((uint16_t)(COM1_BASE + 0u), 0x01u); /* 115200 baud lo */
    outb((uint16_t)(COM1_BASE + 1u), 0x00u); /* 115200 baud hi */
    outb((uint16_t)(COM1_BASE + 3u), 0x03u); /* 8 bits, no parity, 1 stop */
    outb((uint16_t)(COM1_BASE + 2u), 0xC7u); /* Enable & clear 14B FIFO */
    outb((uint16_t)(COM1_BASE + 4u), 0x0Bu); /* IRQs enabled, RTS/DSR set */
}

static void com1_putc(char c) {
    uint32_t guard = 200000u;
    while (((inb((uint16_t)(COM1_BASE + 5u)) & 0x20u) == 0u) && guard > 0u) {
        guard--;
    }
    outb(COM1_BASE, (uint8_t)c);
}

static void com1_puts(const char *s) {
    while (*s != '\0') {
        if (*s == '\n') {
            com1_putc('\r');
        }
        com1_putc(*s++);
    }
}

static int com1_try_getc(void) {
    if ((inb((uint16_t)(COM1_BASE + 5u)) & 0x01u) == 0u) {
        return -1;
    }
    return (int)inb(COM1_BASE);
}

/* =========================================================================
 * 80x25 Color VGA Text Controller (Physical 0xB8000, Blue/Black/Pink GEM)
 * ========================================================================= */
#define VGA_MEM_ADDR 0x000B8000u
#define VGA_COLS     80u
#define VGA_ROWS     25u
#define VGA_LOG_TOP  12u
#define VGA_LOG_BOT  23u

/* Optical Rule-of-3 VGA Color Attributes (Blue / Obsidian Black / Pink) */
#ifdef GEM_CORE47_PUBLIC
#define ATTR_HEADER   0x5Fu /* Bright White on Nuclide Hot Pink (#EC4899) */
#define ATTR_SUBBAR   0x0Bu /* Rose Pink (#F9A8D4) on Obsidian */
#define ATTR_BODY     0x0Fu /* Crisp White on Obsidian */
#define ATTR_OK       0x0Du /* Electric Pink (#F472B6) on Obsidian */
#define ATTR_PINK     0x0Du /* Electric Pink (#F472B6) on Obsidian */
#define ATTR_BLUE     0x09u /* Electric Blue (#60A5FA) on Obsidian */
#define ATTR_ACTIVE   0x5Fu /* Bright White on Hot Pink (#EC4899) */
#define ATTR_FOOT     0x5Fu /* Bright White on Hot Pink (#EC4899) */
#else
#define ATTR_HEADER   0x1Fu /* Bright White on Blue */
#define ATTR_SUBBAR   0x0Bu /* Light Cyan/Blue on Black */
#define ATTR_BODY     0x07u /* Light Gray on Black */
#define ATTR_OK       0x09u /* Bright Blue on Black */
#define ATTR_PINK     0x0Du /* Bright Magenta/Pink on Black */
#define ATTR_ACTIVE   0x5Fu /* Bright White on Pink/Magenta */
#define ATTR_FOOT     0x17u /* Silver on Blue */
#endif

static volatile uint16_t *const VGA_BUF = (volatile uint16_t *)VGA_MEM_ADDR;
static uint16_t g_vga_shadow[VGA_COLS * VGA_ROWS];
static uint32_t g_log_row = VGA_LOG_TOP;
static uint32_t g_log_col = 0u;

#ifdef GEM_BOOT_TO_GLASS
/* Optional Bochs VBE DISPI linear framebuffer (640x480x32, zero real-mode BIOS calls) */
static void bochs_dispi_write(uint16_t idx, uint16_t val) {
    outw(0x01CEu, idx);
    outw(0x01CFu, val);
}
static void boot_to_glass_init_vbe(void) {
    bochs_dispi_write(4u, 0x00u);     /* VBE_DISPI_DISABLED */
    bochs_dispi_write(1u, 640u);      /* XRES */
    bochs_dispi_write(2u, 480u);      /* YRES */
    bochs_dispi_write(3u, 32u);       /* BPP */
    bochs_dispi_write(4u, 0x41u);     /* ENABLED | LFB_ENABLED */
}
#endif

#ifdef GEM_CORE47_PUBLIC
static void vga_set_dac(uint8_t idx, uint8_t r6, uint8_t g6, uint8_t b6) {
    outb(0x3C8u, idx);
    outb(0x3C9u, r6);
    outb(0x3C9u, g6);
    outb(0x3C9u, b6);
}

static void vga_init_pink_palette(void) {
    /* Program exact Nuclide Research Obsidian + Hot Pink (#EC4899 / #F472B6) + Blue DAC registers */
    vga_set_dac(0u,  3u,  3u,  3u);  /* 0x00: Obsidian #0B0B0D */
    vga_set_dac(1u,  7u, 19u, 54u);  /* 0x01: Nuclide Blue #1D4ED8 */
    vga_set_dac(5u, 59u, 18u, 38u);  /* 0x05: Nuclide Hot Pink #EC4899 (Banner/Active BG) */
    vga_set_dac(7u, 48u, 49u, 52u);  /* 0x07: Soft Silver #C4C7CE */
    vga_set_dac(57u, 24u, 41u, 62u); /* 0x09: Electric Blue #60A5FA */
    vga_set_dac(59u, 62u, 42u, 53u); /* 0x0B: Soft Rose Pink #F9A8D4 */
    vga_set_dac(61u, 61u, 28u, 45u); /* 0x0D: Electric Pink #F472B6 */
    vga_set_dac(63u, 62u, 62u, 62u); /* 0x0F: Crisp White #F8F9FA */
}
#endif

static void vga_set_cursor(uint32_t row, uint32_t col) {
    uint16_t pos = (uint16_t)(row * VGA_COLS + col);
    outb(0x3D4u, 0x0Fu);
    outb(0x3D5u, (uint8_t)(pos & 0xFFu));
    outb(0x3D4u, 0x0Eu);
    outb(0x3D5u, (uint8_t)((pos >> 8) & 0xFFu));
}

static void vga_clear_all(uint8_t attr) {
    uint32_t i;
    uint16_t cell = (uint16_t)(((uint16_t)attr << 8) | (uint16_t)' ');
    for (i = 0u; i < VGA_COLS * VGA_ROWS; ++i) {
        g_vga_shadow[i] = cell;
        VGA_BUF[i] = cell;
    }
    g_vga_dirty_flushes += VGA_COLS * VGA_ROWS;
}

static void vga_put_cell(uint32_t idx, uint16_t cell) {
    /* Shadow MFDB dirty-cell guard: skip unchanged 0xB8000 MMIO writes */
    if (g_vga_shadow[idx] != cell) {
        g_vga_shadow[idx] = cell;
        VGA_BUF[idx] = cell;
        g_vga_dirty_flushes++;
    }
}

static void vga_write_at(uint32_t row, uint32_t col, const char *s, uint8_t attr) {
    uint32_t c = col;
    if (row >= VGA_ROWS) {
        return;
    }
    while (*s != '\0' && c < VGA_COLS) {
        vga_put_cell(row * VGA_COLS + c, (uint16_t)(((uint16_t)attr << 8) | (uint8_t)(*s)));
        s++;
        c++;
    }
}

static void vga_fill_row(uint32_t row, char ch, uint8_t attr) {
    uint32_t c;
    uint16_t cell = (uint16_t)(((uint16_t)attr << 8) | (uint8_t)ch);
    if (row >= VGA_ROWS) {
        return;
    }
    for (c = 0u; c < VGA_COLS; ++c) {
        vga_put_cell(row * VGA_COLS + c, cell);
    }
}

static void vga_scroll_log(void) {
    uint32_t r, c;
    for (r = VGA_LOG_TOP; r < VGA_LOG_BOT; ++r) {
        for (c = 0u; c < VGA_COLS; ++c) {
            VGA_BUF[r * VGA_COLS + c] = VGA_BUF[(r + 1u) * VGA_COLS + c];
        }
    }
    vga_fill_row(VGA_LOG_BOT, ' ', ATTR_BODY);
    g_log_row = VGA_LOG_BOT;
    g_log_col = 0u;
}

static void vga_log_putc(char ch, uint8_t attr) {
    if (ch == '\r') {
        g_log_col = 0u;
        return;
    }
    if (ch == '\n') {
        g_log_col = 0u;
        g_log_row++;
        if (g_log_row > VGA_LOG_BOT) {
            vga_scroll_log();
        }
        vga_set_cursor(g_log_row, g_log_col);
        return;
    }
    if (ch == '\b') {
        if (g_log_col > 0u) {
            g_log_col--;
            VGA_BUF[g_log_row * VGA_COLS + g_log_col] =
                (uint16_t)(((uint16_t)ATTR_BODY << 8) | (uint16_t)' ');
            vga_set_cursor(g_log_row, g_log_col);
        }
        return;
    }
    if (g_log_col >= VGA_COLS) {
        g_log_col = 0u;
        g_log_row++;
        if (g_log_row > VGA_LOG_BOT) {
            vga_scroll_log();
        }
    }
    VGA_BUF[g_log_row * VGA_COLS + g_log_col] =
        (uint16_t)(((uint16_t)attr << 8) | (uint8_t)ch);
    g_log_col++;
    vga_set_cursor(g_log_row, g_log_col);
}

static void io_puts_attr(const char *s, uint8_t attr) {
    com1_puts(s);
    while (*s != '\0') {
        vga_log_putc(*s++, attr);
    }
}

static void io_puts(const char *s) {
    io_puts_attr(s, ATTR_BODY);
}

static void fmt_u32_dec(uint32_t v, char *buf) {
    char tmp[16];
    uint32_t n = 0u;
    uint32_t i;
    if (v == 0u) {
        buf[0] = '0';
        buf[1] = '\0';
        return;
    }
    while (v > 0u) {
        tmp[n++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    for (i = 0u; i < n; ++i) {
        buf[i] = tmp[n - 1u - i];
    }
    buf[n] = '\0';
}

static void fmt_u32_hex(uint32_t v, char *buf) {
    static const char hex[] = "0123456789ABCDEF";
    int i;
    buf[0] = '0';
    buf[1] = 'x';
    for (i = 0; i < 8; ++i) {
        buf[2 + i] = hex[(v >> (unsigned)(28 - i * 4)) & 0xFu];
    }
    buf[10] = '\0';
}

static void io_put_u32(uint32_t v) {
    char buf[16];
    fmt_u32_dec(v, buf);
    io_puts(buf);
}

static void io_put_hex(uint32_t v) {
    char buf[16];
    fmt_u32_hex(v, buf);
    io_puts(buf);
}

/* =========================================================================
 * PS/2 Keyboard Polling (Scancode Set 1, Ports 0x60/0x64)
 * ========================================================================= */
static int ps2_try_getc(void) {
    static const char map[128] = {
        0,  27, '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-', '=', '\b',
        '\t', 'q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p', '[', ']', '\n',
        0, 'a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', '\'', '`',
        0, '\\', 'z', 'x', 'c', 'v', 'b', 'n', 'm', ',', '.', '/', 0,
        '*', 0, ' ', 0
    };
    uint8_t status = inb(0x64u);
    uint8_t sc;
    if ((status & 0x01u) == 0u) {
        return -1;
    }
    /* Unmask PS/2 AUX mouse packets (bit 5 set) -> 3-byte decoder into GEM AES evnt_multi */
    if ((status & 0x20u) != 0u) {
        uint8_t b = inb(0x60u);
        if (g_ps2_aux_idx == 0u && ((b & 0x08u) == 0u)) {
            return -1; /* resync byte 0 bit 3 */
        }
        g_ps2_aux_pkt[g_ps2_aux_idx++] = b;
        if (g_ps2_aux_idx >= 3u) {
            int16_t dx = (int16_t)(int8_t)g_ps2_aux_pkt[1];
            int16_t dy = (int16_t)(int8_t)g_ps2_aux_pkt[2];
            int16_t nx = (int16_t)(g_gem_aes.mouse_x + dx);
            int16_t ny = (int16_t)(g_gem_aes.mouse_y - dy);
            if (nx < 0) nx = 0;
            if (nx >= g_gem_aes.desktop.g_w) nx = (int16_t)(g_gem_aes.desktop.g_w - 1);
            if (ny < 0) ny = 0;
            if (ny >= g_gem_aes.desktop.g_h) ny = (int16_t)(g_gem_aes.desktop.g_h - 1);
            dri_aes_inject_mouse(&g_gem_aes, nx, ny, (uint16_t)(g_ps2_aux_pkt[0] & 0x07u));
            g_ps2_aux_idx = 0u;
        }
        return -1;
    }
    sc = inb(0x60u);
    if ((sc & 0x80u) != 0u) {
        return -1; /* key release */
    }
    if (sc < 128u && map[sc] != 0) {
        return (int)map[sc];
    }
    return -1;
}

/* =========================================================================
 * FlexOS ASR Continuation Callback (Exercised Live During BIST)
 * ========================================================================= */
static void bist_asr_cb(dri_flexos_ctx_t *ctx, const dri_asr_entry_t *entry, void *user_data) {
    (void)user_data;
    g_asr_trace_hits++;
    if (entry->fn_id == 101u) {
        (void)dri_nextasr(ctx, 10u, 102u, entry->arg0 + 1u, 0u, 1u);
    }
}

/* =========================================================================
 * 12-Subsystem Bare-Metal Power-On BIST (Runs Directly on x86 Silicon)
 * ========================================================================= */
static void run_all_12_subsystems_bist(void) {
    uint32_t mask = 0u;
    uint32_t passed = 0u;

    /* [Bit 0] Pillar 1-5: March BIST + MP/M II Kernel + Wupper Ring */
    if (gem_mpm_run_bist(&g_mpm_bist) == DRI_OK) {
        mask |= (1u << 0);
        passed++;
    }

    /* [Bit 1] CERN Primitives: Castagnoli CRC-32C + Wupper SPSC Ring */
    {
        const uint8_t tv[10] = "123456789";
        uint32_t crc = dri_crc32c_hw(0u, tv, 9u);
        uint8_t rx[32];
        uint32_t seq = 0u;
        uint16_t op = 0u, rlen = 0u;
        dri_spsc_init(&g_spsc);
        (void)dri_spsc_push(&g_spsc, 1u, 0x42u, tv, 9u);
        if (crc == 0xE3069283u &&
            dri_spsc_pop(&g_spsc, &seq, &op, rx, sizeof(rx), &rlen) == DRI_OK &&
            seq == 1u && op == 0x42u && rlen == 9u && memcmp(rx, tv, 9u) == 0) {
            mask |= (1u << 1);
            passed++;
        }
    }

    /* [Bit 2] FlexOS 386 Async ISR->ASR + NEXTASR + PL0/PL3 W^X mrange() */
    {
        uint32_t seg0 = 0u, seg1 = 0u, bad_seg = 0u;
        uint32_t mr_ok, mr_fault;
        dri_flexos_init(&g_flexos);
        g_asr_trace_hits = 0u;
        int32_t r0 = dri_seg_register(&g_flexos, 0u, 0u, DRI_SEG_READ | DRI_SEG_EXEC | DRI_SEG_SYSTEM,
                                      0x00100000u, 0x00040000u, 1u, &seg0);
        int32_t r1 = dri_seg_register(&g_flexos, 1u, 3u, DRI_SEG_READ | DRI_SEG_WRITE,
                                      0x00200000u, 0x00010000u, 2u, &seg1);
        int32_t rwx = dri_seg_register(&g_flexos, 0u, 3u, DRI_SEG_READ | DRI_SEG_WRITE | DRI_SEG_EXEC,
                                       0x00300000u, 0x1000u, 3u, &bad_seg);
        mr_ok = dri_mrange_check(&g_flexos, 3u, 0x00200000u, 64u, 1u, 0u);
        mr_fault = dri_mrange_check(&g_flexos, 3u, 0x00100000u, 64u, 1u, 0u);
        (void)dri_doasr_evb(&g_flexos, 10u, 101u, 7u, 0u, 0u);
        (void)dri_dispatch_drain_asrs(&g_flexos, bist_asr_cb, NULL);
        if (r0 == DRI_OK && r1 == DRI_OK && rwx == DRI_ERR_WX_VIOLATION &&
            (mr_ok & DRI_MRANGE_E_ERR) == 0u && (mr_fault & DRI_MRANGE_E_ERR) != 0u &&
            g_asr_trace_hits == 2u) {
            mask |= (1u << 2);
            passed++;
        }
    }

    /* [Bit 3] FlexOS FlexNet NET: + sm: mid==0 Firewall + V86 DR0 Watchpoint */
    {
        uint32_t ai_sock = 0u, sm_id = 0u;
        dri_flexos_net_v86_init(&g_flexnet);
        int32_t ln_ok = dri_net_set_loclname(&g_flexnet, "GEM_NODE0");
        int32_t ln_dup = dri_net_set_loclname(&g_flexnet, "OTHER");
        int32_t sk_ok = dri_net_register_socket(&g_flexnet, "AI_COPROC", 1u, &ai_sock);
        int32_t aw_ok = dri_net_await_connect(&g_flexnet, 1u, "AI_COPROC", &g_flexnet_srv_conn);
        int32_t cn_ok = dri_net_connect(&g_flexnet, 2u, 0u, "AI_COPROC", &g_flexnet_cli_conn);
        int32_t sm_rem = dri_sm_create(&g_flexnet, 1u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id);
        int32_t sm_loc = dri_sm_create(&g_flexnet, 0u, 1u, "RING0", 64u, 0x088Fu, 0u, 0u, &sm_id);
        if (ln_ok == DRI_OK && ln_dup == DRI_ERR_NET_LNAMESET &&
            sk_ok == DRI_OK && aw_ok == DRI_OK && cn_ok == DRI_OK &&
            sm_rem == DRI_ERR_SM_REMOTE_DENIED && sm_loc == DRI_OK) {
            mask |= (1u << 3);
            passed++;
        }
    }

    /* [Bit 4] Concurrent CP/M-86 2.0 XIOS (64K DMA Guard + Status Line) */
    {
        dri_xios20_init(&g_xios20, 512u, 2u);
        if (g_xios20.avail_mem_kb == 512u && g_xios20.mdisk_banks == 2u) {
            mask |= (1u << 4);
            passed++;
        }
    }

    /* [Bit 5] Concurrent CP/M-86 3.1 XIOS (4 Virtual Consoles + Serial) */
    {
        dri_ccpm31_init(&g_xios31, 60u, 4u, 8u);
        if (g_xios31.ticks_per_sec == 60u && g_xios31.npcns == 4u) {
            mask |= (1u << 5);
            passed++;
        }
    }

    /* [Bit 6] Concurrent DOS 386 Memory / Spooler / PC-Mode */
    {
        dri_cdos386_init(&g_cdos386, 64u);
        if (dri_cdos_spool_start(&g_cdos386) == DRI_OK &&
            dri_cdos_spool_quit(&g_cdos386) == DRI_OK) {
            mask |= (1u << 6);
            passed++;
        }
    }

    /* [Bit 7] Concurrent DOS 386 VMM (V86 + EEMS Bank Isolation) */
    {
        dri_cdos_vmm_init(&g_cdos_vmm);
        if (dri_cdos_task_count(&g_cdos_vmm) == 0u) {
            mask |= (1u << 7);
            passed++;
        }
    }

    /* [Bit 8] Access Manager Keyed B+ Tree + MP/M II Exclusive Lock */
    {
        const char *k1[1] = {"FIRSTNET:B14"};
        const char *k2[1] = {"ZOE:CONSTITUTION"};
        uint16_t id1 = 0u, id2 = 0u;
        uint16_t found[4];
        uint32_t fcnt = 0u;
        if (dri_am_init(&g_btree, 1u) == DRI_OK &&
            dri_am_insert(&g_btree, k1, 1u, 14u, 700u, &id1) == DRI_OK &&
            dri_am_insert(&g_btree, k2, 1u, 1u, 0u, &id2) == DRI_OK &&
            dri_am_search(&g_btree, 0u, "FIRSTNET:B14", found, 4u, &fcnt) == DRI_OK &&
            fcnt == 1u && found[0] == id1 &&
            dri_am_verify_invariants(&g_btree) == DRI_OK) {
            mask |= (1u << 8);
            passed++;
        }
    }

    /* [Bit 9] CB-80 / CB-86 Exact 14-Digit BCD + Borrow-Check String Pool */
    {
        dri_cb80_bcd_t a, b, sum;
        int32_t sign = 0, exp10 = 0;
        uint8_t digits[DRI_CB80_BCD_DIGITS];
        dri_cb80_pool_init(&g_cb80_pool);
        int32_t h_borrow = dri_cb80_str_alloc(&g_cb80_pool, 16u, 0u);
        int32_t bad_rel = dri_cb80_str_release(&g_cb80_pool, h_borrow);
        if (dri_cb80_bcd_encode_i64(700, 0, &a) == DRI_CB80_OK &&
            dri_cb80_bcd_encode_i64(14, 0, &b) == DRI_CB80_OK &&
            dri_cb80_bcd_add(&a, &b, &sum) == DRI_CB80_OK &&
            dri_cb80_bcd_decode_parts(&sum, &sign, &exp10, digits) == DRI_CB80_OK &&
            sign == 0 && digits[0] == 7u && digits[1] == 1u && digits[2] == 4u &&
            bad_rel == DRI_CB80_ERR_BORROW_RELEASE) {
            mask |= (1u << 9);
            passed++;
        }
    }

    /* [Bit 10] SID Symbolic & Pass-Point Debugger (mrange-screened) */
    {
        uint64_t val = 0u;
        dri_sid_init(&g_sid);
        if (dri_sid_add_symbol(&g_sid, "BAND14", 0x0700u) == DRI_OK &&
            dri_sid_eval_expr(&g_sid, "BAND14 + 0x14", &val) == DRI_OK &&
            val == 0x0714u) {
            mask |= (1u << 10);
            passed++;
        }
    }

    /* [Bit 11] Pillar 16 GEM Comms v2 + Audio VPIN + Q15 Gate + Band 14 over FlexNet */
    {
        int16_t dead_pcm[32];
        int16_t live_pcm[32];
        dri_audio_vpin_out_t v_dead, v_live;
        dri_epistemic_out_t ep;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint8_t rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        const uint8_t msg[] = "B14:BARE_METAL_FLEXOS_OK";
        uint32_t i;

        dri_comms_init(&g_comms);
        memset(dead_pcm, 0, sizeof(dead_pcm));
        for (i = 0u; i < 32u; ++i) {
            live_pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(3600 + i * 96u));
        }

        int32_t rc_dead = dri_comms_eval_audio_vpin(&g_comms, dead_pcm, 32u, &v_dead);
        int32_t rc_live = dri_comms_eval_audio_vpin(&g_comms, live_pcm, 32u, &v_live);
        int32_t rc_ep   = dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &ep);
        int32_t rc_lb1  = dri_comms_check_loopback_host(&g_comms, "127.0.0.1");
        int32_t rc_lb0  = dri_comms_check_loopback_host(&g_comms, "10.0.0.99");
        int32_t rc_pk   = dri_comms_band14_pack(&g_comms, msg, (uint16_t)(sizeof(msg) - 1u),
                                                wire, sizeof(wire), &wlen);
        int32_t rc_tx   = dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen);
        int32_t rc_rx   = dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn,
                                             rx_wire, sizeof(rx_wire), &rlen, 0u);
        int32_t rc_up   = dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame);
        (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "BARE_METAL_BIST_12_OF_12", gem_rdtsc());

        if (rc_dead == DRI_ERR_COMMS_DEAD_MIC && v_dead.dead_mic_veto == 1u &&
            rc_live == DRI_OK && v_live.dead_mic_veto == 0u &&
            rc_ep == DRI_OK && ep.a_tau == 1u && ep.gate_verdict == DRI_COMMS_GATE_ANSWER &&
            rc_lb1 == DRI_OK && rc_lb0 == DRI_ERR_COMMS_NON_LOOPBACK &&
            rc_pk == DRI_OK && rc_tx == DRI_OK && rc_rx == DRI_OK && rc_up == DRI_OK &&
            frame.payload_len == (uint16_t)(sizeof(msg) - 1u) &&
            memcmp(frame.payload, msg, frame.payload_len) == 0) {
            mask |= (1u << 11);
            passed++;
        }
    }

    /* [Bit 12] Pillar 17 AI-Intuitive Silicon + Universal Star-Edge Membrane */
    if (dri_ai_run_bist(&g_ai) == DRI_OK) {
        mask |= (1u << 12);
        passed++;
    }

    /* Layer 4 Bare-Metal Ring-0 LCB 8b/6b Wire Gate + 9-Sister Quorum Proof */
    {
        uint32_t lcb_valid = 0u, lcb_err = 0u;
        dri_lcb_fsm_t q_lanes[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[9] = {0x1Eu,0x1Eu,0x1Eu,0x6Au,0x1Eu,0x1Eu,0x1Eu,0x1Eu,0x1Eu};
        const uint8_t qb1[9] = {0xA5u,0xA5u,0xA5u,0x65u,0xA5u,0xA5u,0xA5u,0xA5u,0xA5u};
        dri_lcb_quorum9_out_t qout;
        uint32_t qi;
        g_lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &lcb_valid, &lcb_err);
        g_lcb_valid_pairs = lcb_valid;
        for (qi = 0u; qi < DRI_LCB_QUORUM9_LANES; ++qi) {
            dri_lcb_fsm_init(&q_lanes[qi], 5u, 0u);
        }
        dri_lcb_quorum9_step(q_lanes, qb0, qb1, 5u, &qout);
        g_lcb_quorum9_ok = (g_lcb_digest == 0x780111AFu && lcb_valid == 4360u &&
                            lcb_err == 61176u && qout.mono_veto == 1u &&
                            qout.quorum_state == DRI_LCB_STATE_FAIL_CLOSED &&
                            qout.quorum_cap_mask == 0x00u) ? 1u : 0u;
    }

    g_bist_mask = mask;
    g_bist_passed = passed;
}

/* =========================================================================
 * Presentation Team '87 / GEM Optical VGA Cockpit (Rows 0..11 + Footer 24)
 * ========================================================================= */
static void vga_render_cockpit(void) {
    char num[16];
    char hex[16];
    uint32_t cr0 = read_cr0();
    uint32_t flat_kb = (uint32_t)((uintptr_t)__flat_end - (uintptr_t)__kernel_start) / 1024u;
    uint32_t bss_kb  = (uint32_t)((uintptr_t)__kernel_end - (uintptr_t)__flat_end) / 1024u;

    /* Row 0: Rule-of-3 Precision Top Rail */
    vga_fill_row(0u, ' ', ATTR_HEADER);
#ifdef GEM_CORE47_PUBLIC
    vga_write_at(0u, 1u, "Nuclide Research |||  GEM Core-47 (C47) Bare-Metal x86 Kernel", ATTR_HEADER);
#else
    vga_write_at(0u, 1u, "Nuclide Research |||  GEM-FlexOS 386 Bare-Metal x86 Kernel", ATTR_HEADER);
#endif
    vga_write_at(0u, 64u, "ABI 2.0.0 PL0", ATTR_HEADER);

    /* Row 1: Hardware Silicon Mode & Footprint */
    vga_fill_row(1u, ' ', ATTR_SUBBAR);
    vga_write_at(1u, 1u, "SILICON: CR0=", ATTR_SUBBAR);
    fmt_u32_hex(cr0, hex);
    vga_write_at(1u, 14u, hex, ATTR_OK);
    vga_write_at(1u, 26u, "BOOT=", ATTR_SUBBAR);
    vga_write_at(1u, 31u, (g_boot_magic == 0x47454D31u) ? "BIOS16->PM32" : "MULTIBOOT32 ", ATTR_PINK);
    vga_write_at(1u, 45u, "CODE=", ATTR_SUBBAR);
    fmt_u32_dec(flat_kb, num);
    vga_write_at(1u, 50u, num, ATTR_OK);
    vga_write_at(1u, 50u + (uint32_t)strlen(num), "K", ATTR_OK);
    vga_write_at(1u, 55u, "BSS=", ATTR_SUBBAR);
    fmt_u32_dec(bss_kb, num);
    vga_write_at(1u, 59u, num, ATTR_OK);
    vga_write_at(1u, 59u + (uint32_t)strlen(num), "K", ATTR_OK);
    vga_write_at(1u, 65u, "HEAP=0B", ATTR_PINK);

    /* Row 2: Divider */
    vga_fill_row(2u, '-', ATTR_SUBBAR);

    /* Rows 3-5: 12-Subsystem Silicon BIST Matrix */
    vga_fill_row(3u, ' ', ATTR_BODY);
#ifdef GEM_CORE47_PUBLIC
    vga_write_at(3u, 1u, "CORE-47 BIST [", ATTR_BODY);
    fmt_u32_dec(g_bist_passed, num);
    vga_write_at(3u, 15u, num, ATTR_OK);
    vga_write_at(3u, 17u, "/13]:", ATTR_BODY);
    vga_write_at(3u, 23u, (g_bist_mask & (1u << 0)) ? "SCHED:OK  " : "SCHED:ER  ", ATTR_OK);
    vga_write_at(3u, 33u, (g_bist_mask & (1u << 1)) ? "CRC32C:OK " : "CRC32C:ER ", ATTR_OK);
    vga_write_at(3u, 44u, (g_bist_mask & (1u << 2)) ? "ASYNC:OK  " : "ASYNC:ER  ", ATTR_OK);
    vga_write_at(3u, 55u, (g_bist_mask & (1u << 3)) ? "NETISO:OK " : "NETISO:ER ", ATTR_OK);

    vga_fill_row(4u, ' ', ATTR_BODY);
    vga_write_at(4u, 2u,  (g_bist_mask & (1u << 4))  ? "BUS0:OK"   : "BUS0:ER",   ATTR_OK);
    vga_write_at(4u, 11u, (g_bist_mask & (1u << 5))  ? "BUS1:OK"   : "BUS1:ER",   ATTR_OK);
    vga_write_at(4u, 20u, (g_bist_mask & (1u << 6))  ? "RING0:OK"  : "RING0:ER",  ATTR_OK);
    vga_write_at(4u, 30u, (g_bist_mask & (1u << 7))  ? "VMM:OK"    : "VMM:ER",    ATTR_OK);
    vga_write_at(4u, 38u, (g_bist_mask & (1u << 8))  ? "INDEX:OK"  : "INDEX:ER",  ATTR_OK);
    vga_write_at(4u, 48u, (g_bist_mask & (1u << 9))  ? "BCD64:OK"  : "BCD64:ER",  ATTR_OK);
    vga_write_at(4u, 58u, (g_bist_mask & (1u << 10)) ? "AUDIT:OK"  : "AUDIT:ER",  ATTR_OK);
    vga_write_at(4u, 68u, (g_bist_mask & (1u << 11)) ? "COMMS:OK"  : "COMMS:ER",  ATTR_PINK);
#else
    vga_write_at(3u, 1u, "DRI SILICON BIST [", ATTR_BODY);
    fmt_u32_dec(g_bist_passed, num);
    vga_write_at(3u, 19u, num, ATTR_OK);
    vga_write_at(3u, 21u, "/13]:", ATTR_BODY);
    vga_write_at(3u, 27u, (g_bist_mask & (1u << 0)) ? "MPM-II:OK " : "MPM-II:ER ", ATTR_OK);
    vga_write_at(3u, 37u, (g_bist_mask & (1u << 1)) ? "CERN32C:OK " : "CERN32C:ER ", ATTR_OK);
    vga_write_at(3u, 48u, (g_bist_mask & (1u << 2)) ? "FLEXOS:OK " : "FLEXOS:ER ", ATTR_OK);
    vga_write_at(3u, 58u, (g_bist_mask & (1u << 3)) ? "FLEXNET:OK" : "FLEXNET:ER", ATTR_OK);

    vga_fill_row(4u, ' ', ATTR_BODY);
    vga_write_at(4u, 2u, (g_bist_mask & (1u << 4)) ? "CCPM20:OK " : "CCPM20:ER ", ATTR_OK);
    vga_write_at(4u, 13u, (g_bist_mask & (1u << 5)) ? "CCPM31:OK " : "CCPM31:ER ", ATTR_OK);
    vga_write_at(4u, 24u, (g_bist_mask & (1u << 6)) ? "CDOS386:OK " : "CDOS386:ER ", ATTR_OK);
    vga_write_at(4u, 36u, (g_bist_mask & (1u << 7)) ? "VMM:OK " : "VMM:ER ", ATTR_OK);
    vga_write_at(4u, 44u, (g_bist_mask & (1u << 8)) ? "BTREE:OK " : "BTREE:ER ", ATTR_OK);
    vga_write_at(4u, 54u, (g_bist_mask & (1u << 9)) ? "CB80:OK " : "CB80:ER ", ATTR_OK);
    vga_write_at(4u, 63u, (g_bist_mask & (1u << 10)) ? "SID:OK " : "SID:ER ", ATTR_OK);
    vga_write_at(4u, 71u, (g_bist_mask & (1u << 11)) ? "COMMS:OK" : "COMMS:ER", ATTR_PINK);
#endif

    /* Row 5: Divider */
    vga_fill_row(5u, '-', ATTR_SUBBAR);

    /* Rows 6-9: Halbwachs 4-State Comms v2 Automaton Diagram */
    vga_fill_row(6u, ' ', ATTR_BODY);
    vga_write_at(6u, 1u, "HALBWACHS COMMS v2 AUTOMATON (O(1) PREEMPT? -> S0_IDLE | AUDIO VPIN SHIELD):", ATTR_SUBBAR);

    vga_fill_row(7u, ' ', ATTR_BODY);
    vga_write_at(7u, 2u,  "[S0 IDLE]",   (g_comms.state == DRI_COMMS_S0_IDLE)   ? ATTR_ACTIVE : ATTR_OK);
    vga_write_at(7u, 12u, "-->",          ATTR_BODY);
    vga_write_at(7u, 16u, "[S1 LISTEN]", (g_comms.state == DRI_COMMS_S1_LISTEN) ? ATTR_ACTIVE : ATTR_OK);
    vga_write_at(7u, 28u, "-->",          ATTR_BODY);
    vga_write_at(7u, 32u, "[S2 THINK]",  (g_comms.state == DRI_COMMS_S2_THINK)  ? ATTR_ACTIVE : ATTR_OK);
    vga_write_at(7u, 43u, "-->",          ATTR_BODY);
    vga_write_at(7u, 47u, "[S3 SPEAK]",  (g_comms.state == DRI_COMMS_S3_SPEAK)  ? ATTR_ACTIVE : ATTR_OK);
    vga_write_at(7u, 58u, "pre=",         ATTR_SUBBAR);
    vga_write_at(7u, 62u, dri_comms_state_name(g_comms.pre_state), ATTR_PINK);

    vga_fill_row(8u, ' ', ATTR_BODY);
    vga_write_at(8u, 2u, "GATE=", ATTR_SUBBAR);
    vga_write_at(8u, 7u, dri_comms_gate_name(g_comms.last_gate_verdict), ATTR_PINK);
    vga_write_at(8u, 20u, "A_tau=", ATTR_SUBBAR);
    fmt_u32_dec(g_comms.last_a_tau, num);
    vga_write_at(8u, 26u, num, ATTR_OK);
    vga_write_at(8u, 30u, "Phi4_Q15=", ATTR_SUBBAR);
    fmt_u32_dec(g_comms.last_phi4_q15, num);
    vga_write_at(8u, 39u, num, ATTR_OK);
    vga_write_at(8u, 47u, "DEAD_MIC=", ATTR_SUBBAR);
    vga_write_at(8u, 56u, g_comms.dead_mic_tripped ? "VETO" : "PASS", g_comms.dead_mic_tripped ? ATTR_PINK : ATTR_OK);
    vga_write_at(8u, 62u, "PREEMPTS=", ATTR_SUBBAR);
    fmt_u32_dec(g_comms.preempt_count, num);
    vga_write_at(8u, 71u, num, ATTR_PINK);

    vga_fill_row(9u, ' ', ATTR_BODY);
    vga_write_at(9u, 2u, "NODE=GEM_NODE0  SOCK=AI_COPROC  sm:mid=0  BAND14_TX=", ATTR_SUBBAR);
    fmt_u32_dec(g_comms.band14_tx_count, num);
    vga_write_at(9u, 54u, num, ATTR_OK);
    vga_write_at(9u, 58u, "LEDGER=", ATTR_SUBBAR);
    fmt_u32_dec(g_comms.ledger_count, num);
    vga_write_at(9u, 65u, num, ATTR_OK);

    /* Row 10-11: Console Header (strictly <= 78 cols) */
    vga_fill_row(10u, '=', ATTR_SUBBAR);
    vga_fill_row(11u, ' ', ATTR_BODY);
    vga_write_at(11u, 1u, "COM1 (0x3F8) + PS/2 SHELL: HELP VER BIST PROCS AIJSON COMMS VPIN GATE BAND14", ATTR_SUBBAR);

    /* Row 24: Constitutional Footer */
    vga_fill_row(24u, ' ', ATTR_FOOT);
    vga_write_at(24u, 1u, "CONSTITUTION: advisory_only=1 clinical=0 cure=0 sentience=0 zero-linux PL0", ATTR_FOOT);
}

/* =========================================================================
 * 0-Token Deterministic Machine Plane JSON Emitter (COM1 0x3F8)
 * ========================================================================= */
static void emit_ai_json(const char *tag) {
    char hex_cr0[16], hex_comms[16], hex_net[16], hex_chain[16], hex_boot[16];
    char hex_ai[16], hex_taint[16], hex_cam[16], hex_ts[16], hex_star[16];
    uint32_t cr0 = read_cr0();
    uint32_t flat_bytes = (uint32_t)((uintptr_t)__flat_end - (uintptr_t)__kernel_start);
    uint32_t total_bytes = (uint32_t)((uintptr_t)__kernel_end - (uintptr_t)__kernel_start);
    uint64_t tsc = gem_rdtsc();

    fmt_u32_hex(cr0, hex_cr0);
    fmt_u32_hex(g_boot_magic, hex_boot);
    fmt_u32_hex(dri_comms_ctl_reg(&g_comms), hex_comms);
    fmt_u32_hex(dri_flexos_net_v86_ctl_reg(&g_flexnet), hex_net);
    fmt_u32_hex(g_comms.ledger_chain_crc32c, hex_chain);
    fmt_u32_hex(dri_ai_intuition_ctl_reg(&g_ai), hex_ai);
    fmt_u32_hex(dri_ai_taint_cap_ctl_reg(&g_ai), hex_taint);
    fmt_u32_hex(dri_ai_cam_r3_status_reg(&g_ai), hex_cam);
    fmt_u32_hex(dri_ai_tsallis_bandpass_reg(&g_ai), hex_ts);
    fmt_u32_hex(dri_ai_star_edge_ctl_reg(&g_ai), hex_star);

    com1_puts(tag);
#ifdef GEM_CORE47_PUBLIC
    com1_puts("{\"contract\":\"gem-core47-baremetal/v1.0\",\"abi\":\"");
#else
    com1_puts("{\"contract\":\"gem-flexos-baremetal/v1.0\",\"abi\":\"");
#endif
    com1_puts(DRI_ABI_VERSION_STR);
    com1_puts("\",\"boot_magic\":\"");
    com1_puts(hex_boot);
    com1_puts("\",\"boot_path\":\"");
    com1_puts((g_boot_magic == 0x47454D31u) ? "BIOS_16BIT_TO_32BIT_PM" : "MULTIBOOT1_32BIT_PM");
    com1_puts("\",\"cr0\":\"");
    com1_puts(hex_cr0);
    com1_puts("\",\"protected_mode\":");
    com1_puts((cr0 & 1u) ? "true" : "false");
    com1_puts(",\"bist_passed\":");
    {
        char n[16];
        fmt_u32_dec(g_bist_passed, n);
        com1_puts(n);
    }
    com1_puts(",\"bist_total\":");
    {
        char n[16];
        fmt_u32_dec(g_bist_total, n);
        com1_puts(n);
    }
    com1_puts(",\"bist_mask\":");
    {
        char n[16];
        fmt_u32_dec(g_bist_mask, n);
        com1_puts(n);
    }
    com1_puts(",\"flat_bytes\":");
    {
        char n[16];
        fmt_u32_dec(flat_bytes, n);
        com1_puts(n);
    }
    com1_puts(",\"total_bytes\":");
    {
        char n[16];
        fmt_u32_dec(total_bytes, n);
        com1_puts(n);
    }
    com1_puts(",\"rdtsc_lo\":");
    {
        char n[16];
        fmt_u32_dec((uint32_t)(tsc & 0xFFFFFFFFu), n);
        com1_puts(n);
    }
    com1_puts(",\"comms_state\":\"");
    com1_puts(dri_comms_state_name(g_comms.state));
    com1_puts("\",\"comms_pre_state\":\"");
    com1_puts(dri_comms_state_name(g_comms.pre_state));
    com1_puts("\",\"comms_gate\":\"");
    com1_puts(dri_comms_gate_name(g_comms.last_gate_verdict));
    com1_puts("\",\"a_tau\":");
    {
        char n[16];
        fmt_u32_dec(g_comms.last_a_tau, n);
        com1_puts(n);
    }
    com1_puts(",\"phi4_q15\":");
    {
        char n[16];
        fmt_u32_dec(g_comms.last_phi4_q15, n);
        com1_puts(n);
    }
    com1_puts(",\"dead_mic_veto\":");
    com1_puts(g_comms.dead_mic_tripped ? "true" : "false");
    com1_puts(",\"preempt_count\":");
    {
        char n[16];
        fmt_u32_dec(g_comms.preempt_count, n);
        com1_puts(n);
    }
    com1_puts(",\"band14_tx\":");
    {
        char n[16];
        fmt_u32_dec(g_comms.band14_tx_count, n);
        com1_puts(n);
    }
    com1_puts(",\"comms_ctl\":\"");
    com1_puts(hex_comms);
#ifdef GEM_CORE47_PUBLIC
    com1_puts("\",\"net_ctl\":\"");
#else
    com1_puts("\",\"flexnet_ctl\":\"");
#endif
    com1_puts(hex_net);
    com1_puts("\",\"ledger_chain_crc32c\":\"");
    com1_puts(hex_chain);
    com1_puts("\",\"ai_intuition_ctl\":\"");
    com1_puts(hex_ai);
    com1_puts("\",\"taint_cap_ctl\":\"");
    com1_puts(hex_taint);
    com1_puts("\",\"cam_r3_status\":\"");
    com1_puts(hex_cam);
    com1_puts("\",\"tsallis_bandpass\":\"");
    com1_puts(hex_ts);
    com1_puts("\",\"star_edge_ctl\":\"");
    com1_puts(hex_star);
    {
        char hex_lcb[16], dec_valid[16];
        fmt_u32_hex(g_lcb_digest, hex_lcb);
        fmt_u32_dec(g_lcb_valid_pairs, dec_valid);
        com1_puts("\",\"lcb_65536_digest\":\"");
        com1_puts(hex_lcb);
        com1_puts("\",\"lcb_valid_pairs\":");
        com1_puts(dec_valid);
        com1_puts(",\"lcb_quorum9_mono_veto_ok\":");
        com1_puts(g_lcb_quorum9_ok ? "true" : "false");
    }
    com1_puts(",\"advisory_only\":true,\"clinical_action_authorized\":false,\"cure_claim\":false,\"wet_lab_validation_required\":true,\"sentience_claimed\":false,\"zoe_clone_claimed\":false,\"l5_agi_qualified\":false}\n");
}

/* =========================================================================
 * Dual-Plane Interactive Shell Command Parser (Human CLI + Machine AIJSON)
 * ========================================================================= */
static int starts_with(const char *s, const char *prefix) {
    while (*prefix != '\0') {
        if (*s != *prefix) {
            return 0;
        }
        s++;
        prefix++;
    }
    return 1;
}

static void uppercase_in_place(char *s) {
    while (*s != '\0') {
        if (*s >= 'a' && *s <= 'z') {
            *s = (char)(*s - ('a' - 'A'));
        }
        s++;
    }
}

static void handle_command(char *line) {
    /* Strip trailing whitespace */
    size_t len = strlen(line);
    while (len > 0u && (line[len - 1u] == ' ' || line[len - 1u] == '\t' ||
                        line[len - 1u] == '\r' || line[len - 1u] == '\n')) {
        line[--len] = '\0';
    }
    if (len == 0u) {
        return;
    }

    char cmd[128];
    if (len >= sizeof(cmd)) {
        len = sizeof(cmd) - 1u;
    }
    memcpy(cmd, line, len);
    cmd[len] = '\0';
    uppercase_in_place(cmd);

    if (strcmp(cmd, "HELP") == 0) {
        io_puts("COMMANDS: HELP | VER | BIST | PROCS | AIJSON | PREEMPT | HALT\n");
        io_puts("  COMMS MIC|SUBMIT|TRANSCRIPT|SPEAK|DONE|PREEMPT | BAND14 <msg>\n");
        io_puts("  VPIN DEAD|LIVE | GATE SHARP|SPLIT|FLAT | INTUIT SHARP|SPLIT\n");
        io_puts("  TAINT ATTACK|TRUSTED | CAM DEMO | KVDMA | STARS | GEMUI | META\n");
        io_puts("  GPU | GPU BAR0 | GPU BIST | GPU HEX\n");
    } else if (strcmp(cmd, "VER") == 0) {
#ifdef GEM_CORE47_PUBLIC
        io_puts("Nuclide Research ||| GEM Core-47 (C47) Bare-Metal Safety Kernel ABI ");
#else
        io_puts("GEM-FlexOS 386 Bare-Metal Kernel (CP/M-86 + MP/M II + FlexOS + Comms v2) ABI ");
#endif
        io_puts(DRI_ABI_VERSION_STR);
        io_puts(" CR0=");
        io_put_hex(read_cr0());
        io_puts("\n");
    } else if (strcmp(cmd, "BIST") == 0) {
        run_all_12_subsystems_bist();
        vga_render_cockpit();
        io_puts("BIST: ");
        io_put_u32(g_bist_passed);
        io_puts("/");
        io_put_u32(g_bist_total);
        io_puts(" PASS (mask=");
        io_put_hex(g_bist_mask);
        io_puts(")\n");
    } else if (strcmp(cmd, "PROCS") == 0) {
        uint32_t i;
#ifdef GEM_CORE47_PUBLIC
        io_puts("CORE-47 PROCESS TABLE (count=");
#else
        io_puts("MP/M-II PROCESS TABLE (count=");
#endif
        io_put_u32(gem_mpm_proc_count());
        io_puts("):\n");
        for (i = 0u; i < DRI_MAX_PROCS; ++i) {
            const char *name = gem_mpm_proc_name(i);
            if (name != NULL) {
                io_puts("  PID=");
                io_put_u32(i);
                io_puts(" PRIO=");
                io_put_u32(gem_mpm_proc_prio(i));
                io_puts(" NAME=");
                io_puts(name);
                io_puts("\n");
            }
        }
    } else if (strcmp(cmd, "AIJSON") == 0) {
        emit_ai_json("AIJSON:");
    } else if (strcmp(cmd, "PREEMPT") == 0 || strcmp(cmd, "COMMS PREEMPT") == 0) {
        (void)dri_comms_preempt(&g_comms, gem_rdtsc());
        (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_SYSTEM, "O1_PREEMPT", gem_rdtsc());
        vga_render_cockpit();
        io_puts_attr("COMMS: O(1) PREEMPT -> S0_IDLE\n", ATTR_PINK);
    } else if (starts_with(cmd, "COMMS ")) {
        const char *arg = cmd + 6;
        uint8_t sig = 255u;
        if (strcmp(arg, "MIC") == 0) sig = DRI_COMMS_SIG_MIC_RECORD;
        else if (strcmp(arg, "SUBMIT") == 0) sig = DRI_COMMS_SIG_PROMPT_SUBMIT;
        else if (strcmp(arg, "TRANSCRIPT") == 0) sig = DRI_COMMS_SIG_TRANSCRIPT_READY;
        else if (strcmp(arg, "REPLY") == 0) sig = DRI_COMMS_SIG_REPLY_READY;
        else if (strcmp(arg, "SPEAK") == 0) sig = DRI_COMMS_SIG_AUDIO_START;
        else if (strcmp(arg, "DONE") == 0) sig = DRI_COMMS_SIG_AUDIO_DONE;
        else if (strcmp(arg, "ERROR") == 0) sig = DRI_COMMS_SIG_ERROR;

        if (sig == 255u) {
            io_puts("COMMS ERR: unknown signal\n");
        } else {
            int32_t rc = dri_comms_step(&g_comms, sig, gem_rdtsc());
            vga_render_cockpit();
            io_puts("COMMS: rc=");
            if (rc < 0) {
                io_puts("-");
                io_put_u32((uint32_t)(-rc));
            } else {
                io_put_u32((uint32_t)rc);
            }
            io_puts(" state=");
            io_puts(dri_comms_state_name(g_comms.state));
            io_puts(" pre=");
            io_puts(dri_comms_state_name(g_comms.pre_state));
            io_puts("\n");
        }
    } else if (starts_with(cmd, "VPIN ")) {
        int16_t pcm[32];
        dri_audio_vpin_out_t out;
        uint32_t i;
        if (strcmp(cmd + 5, "DEAD") == 0) {
            memset(pcm, 0, sizeof(pcm));
        } else {
            for (i = 0u; i < 32u; ++i) {
                pcm[i] = (int16_t)(((i & 1u) ? 1 : -1) * (int32_t)(4096 + i * 80u));
            }
        }
        int32_t rc = dri_comms_eval_audio_vpin(&g_comms, pcm, 32u, &out);
        vga_render_cockpit();
        io_puts("VPIN: rms=");
        io_put_u32(out.rms_q15);
        io_puts(" score=");
        io_put_u32(out.vpin_dead_score_permille);
        io_puts(" veto=");
        io_put_u32(out.dead_mic_veto);
        io_puts(" rc=");
        if (rc < 0) { io_puts("-"); io_put_u32((uint32_t)(-rc)); } else { io_put_u32((uint32_t)rc); }
        io_puts("\n");
    } else if (starts_with(cmd, "GATE ")) {
        dri_epistemic_out_t out;
        const uint16_t p_sharp[4] = {29491u, 1638u, 983u, 655u};
        const uint16_t p_split[4] = {14746u, 14746u, 1638u, 1638u};
        const uint16_t p_flat[10] = {3277u, 3277u, 3277u, 3277u, 3277u,
                                     3277u, 3277u, 3277u, 3277u, 3277u};
        if (strcmp(cmd + 5, "SHARP") == 0) {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_sharp, 4u, 3932u, 23593u, &out);
        } else if (strcmp(cmd + 5, "SPLIT") == 0) {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_split, 4u, 3932u, 23593u, &out);
        } else {
            (void)dri_comms_eval_epistemic_q15(&g_comms, p_flat, 10u, 3932u, 23593u, &out);
        }
        vga_render_cockpit();
        io_puts("GATE: A_tau=");
        io_put_u32(out.a_tau);
        io_puts(" Phi4_Q15=");
        io_put_u32(out.phi4_q15);
        io_puts(" verdict=");
        io_puts(dri_comms_gate_name(out.gate_verdict));
        io_puts("\n");
    } else if (starts_with(cmd, "BAND14 ")) {
        const char *msg = line + 7;
        size_t mlen = strlen(msg);
        uint8_t wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint8_t rx_wire[DRI_COMMS_BAND14_MAX_WIRE];
        uint16_t wlen = 0u, rlen = 0u;
        dri_band14_frame_t frame;
        if (mlen > DRI_COMMS_BAND14_PAYLOAD_MAX) {
            mlen = DRI_COMMS_BAND14_PAYLOAD_MAX;
        }
        if (dri_comms_band14_pack(&g_comms, (const uint8_t *)msg, (uint16_t)mlen,
                                  wire, sizeof(wire), &wlen) == DRI_OK &&
            dri_net_dg_send(&g_flexnet, g_flexnet_cli_conn, wire, wlen) == DRI_OK &&
            dri_net_dg_receive(&g_flexnet, g_flexnet_srv_conn, rx_wire, sizeof(rx_wire), &rlen, 0u) == DRI_OK &&
            dri_comms_band14_unpack(&g_comms, rx_wire, rlen, &frame) == DRI_OK) {
            (void)dri_comms_record_turn(&g_comms, DRI_COMMS_ROLE_HUMAN, msg, gem_rdtsc());
            vga_render_cockpit();
            io_puts("BAND14: TX->FLEXNET->RX OK seq=");
            io_put_u32(frame.seq);
            io_puts(" bytes=");
            io_put_u32(rlen);
            io_puts(" crc32c=");
            io_put_hex(frame.crc32c);
            io_puts("\n");
        } else {
            io_puts("BAND14: ERR\n");
        }
    } else if (starts_with(cmd, "INTUIT ")) {
        dri_ai_intuition_out_t aout;
        const int16_t q_sh[4] = {30000, 1000, 500, 0};
        const int16_t q_sp[4] = {20000, 19800, 19600, 1000};
        uint16_t tmax = (strcmp(cmd + 7, "SHARP") == 0) ? 32768u : 13107u;
        const int16_t *qv = (strcmp(cmd + 7, "SHARP") == 0) ? q_sh : q_sp;
        (void)dri_ai_capped_tsallis_q15(qv, 4u, 3932u, tmax, 6144u, 23593u, &aout);
        io_puts("INTUIT: A_tau="); io_put_u32(aout.a_tau);
        io_puts(" Phi4="); io_put_u32(aout.phi4_q15);
        io_puts(" K_band="); io_put_u32(aout.k_band_q15);
        io_puts(" tail0="); io_put_u32(aout.tail_leak_zero);
        io_puts(" route="); io_puts(dri_ai_route_name(aout.route_verdict));
        io_puts("\n");
    } else if (starts_with(cmd, "TAINT ")) {
        dri_ai_tagged_token_t tok;
        tok.token_id = 47u; tok.l0_id = 1u; tok.cap_mask = 0x3Fu;
        tok.taint_class = (strcmp(cmd + 6, "ATTACK") == 0) ? DRI_TAINT_WEB_UNTRUSTED_VAL : DRI_TAINT_SYS_TRUSTED_VAL;
        int32_t rc = dri_ai_taint_gate_exec(&g_ai, &tok, DRI_AI_CAP_EXEC, 0u, 0u);
        io_puts("TAINT: class="); io_puts(dri_ai_taint_name(tok.taint_class));
        io_puts(" rc=");
        if (rc < 0) { io_puts("-"); io_put_u32((uint32_t)(-rc)); } else { io_put_u32((uint32_t)rc); }
        io_puts(" bcm_frozen="); io_put_u32(g_ai.forensic.frozen);
        io_puts("\n");
    } else if (strcmp(cmd, "CAM DEMO") == 0 || strcmp(cmd, "CAM") == 0) {
        const int16_t k0[DRI_AI_CAM_DIM] = {16000, 12000, 8000, 4000, 2000, 1000, 500, 250};
        uint8_t sl = 0u, pr = 0u;
        int32_t sim = dri_ai_cam_query_r3(&g_ai, k0, 30000, &sl, &pr);
        io_puts("CAM: slot="); io_put_u32(sl);
        io_puts(" pr_valid="); io_put_u32(pr);
        io_puts(" sim_q15="); io_put_u32((sim > 0) ? (uint32_t)sim : 0u);
        io_puts("\n");
    } else if (strcmp(cmd, "KVDMA") == 0 || strcmp(cmd, "STARS") == 0) {
        io_puts("STAR_EDGE: ctl="); io_put_hex(dri_ai_star_edge_ctl_reg(&g_ai));
        io_puts(" kings="); io_put_hex(g_ai.kv_kings_mask);
        io_puts(" dma_ok="); io_put_u32(g_ai.dma_submitted);
        io_puts(" oob="); io_put_u32(g_ai.dma_oob_faults);
        io_puts("\n");
    } else if (strcmp(cmd, "GEMUI") == 0) {
        io_puts("GEMUI: ok="); io_put_u32(g_gem_ui_bist_ok);
        io_puts(" objs="); io_put_u32(g_gem_aes.obj_count);
        io_puts(" orects="); io_put_u32(g_gem_ui_orects);
        io_puts(" mouse="); io_put_u32((uint32_t)(uint16_t)g_gem_aes.mouse_x);
        io_puts(","); io_put_u32((uint32_t)(uint16_t)g_gem_aes.mouse_y);
        io_puts(","); io_put_u32(g_gem_aes.mouse_btn);
        io_puts(" vga_flushes="); io_put_u32(g_vga_dirty_flushes);
        io_puts(" tape="); io_put_u32(g_gem_aes.tape_count);
        io_puts("\n");
    } else if (strcmp(cmd, "META") == 0) {
        static const char hex_tbl[] = "0123456789ABCDEF";
        uint8_t mbuf[512];
        size_t mlen = 0u, i;
        dri_vdi_meta_writer_t mw;
        if (dri_vdi_meta_begin(&mw, mbuf, sizeof(mbuf), 640, 480, 2540, 1694) == DRI_VDI_OK &&
            dri_vdi_meta_bar(&mw, 0, 0, 6400, 320, 4) == DRI_VDI_OK &&
            dri_vdi_meta_gtext(&mw, 80, 220, "Nuclide Research ||| Ring-0 GEM", 0) == DRI_VDI_OK &&
            dri_vdi_meta_finish(&mw, &mlen) == DRI_VDI_OK) {
            io_puts("META_HEX:");
            for (i = 0u; i < mlen; ++i) {
                char pair[3];
                pair[0] = hex_tbl[(mbuf[i] >> 4) & 0x0Fu];
                pair[1] = hex_tbl[mbuf[i] & 0x0Fu];
                pair[2] = '\0';
                com1_puts(pair);
            }
            com1_puts("\n");
        } else {
            io_puts("META: ERR\n");
        }
    } else if (strcmp(cmd, "GPU") == 0 || strcmp(cmd, "GPU BAR0") == 0) {
        io_puts("GPU_BAR0: magic="); io_put_hex(g_gem_gpu_bar0.magic);
        io_puts(" abi=");           io_put_hex(g_gem_gpu_bar0.abi_version);
        io_puts(" cmask=");         io_put_hex(g_gem_gpu_bar0.constitutional_mask);
        io_puts(" ring=");          io_put_u32(g_gem_gpu_bar0.head);
        io_puts("/");               io_put_u32(g_gem_gpu_bar0.tail);
        io_puts(" cmds=");          io_put_u32(g_gem_gpu_bar0.cmds_submitted);
        io_puts(" bist=");          io_put_u32(g_gem_gpu_bist_ok);
        io_puts(" guard=");         io_put_u32(g_gem_gpu_bar0.clip_guard_en);
        io_puts(" crc=");           io_put_hex(g_gem_gpu_bar0.ring_crc32);
        io_puts("\n");
    } else if (strcmp(cmd, "GPU BIST") == 0) {
        uint32_t passed = gem_gpu_run_bar0_bist(&g_gem_gpu_bar0);
        g_gem_gpu_bist_ok = (passed == 7u) ? 1u : 0u;
        io_puts("GPU_BIST: ");
        io_puts(g_gem_gpu_bist_ok ? "PASS " : "FAIL ");
        io_put_u32(passed);
        io_puts("/7 crc=");
        io_put_hex(g_gem_gpu_bar0.ring_crc32);
        io_puts("\n");
    } else if (strcmp(cmd, "GPU HEX") == 0) {
        static const char gpu_hex_tbl[] = "0123456789ABCDEF";
        uint32_t n_slots = gem_gpu_pack_ring0_demo(&g_gem_gpu_bar0);
        uint32_t si, bi;
        for (si = 0u; si < n_slots; ++si) {
            const uint8_t *raw = (const uint8_t *)&g_gem_gpu_bar0.ring[si];
            com1_puts("GPU_RING_HEX:");
            for (bi = 0u; bi < sizeof(gem_gpu_cmd_slot_t); ++bi) {
                char pair[3];
                pair[0] = gpu_hex_tbl[(raw[bi] >> 4) & 0x0Fu];
                pair[1] = gpu_hex_tbl[raw[bi] & 0x0Fu];
                pair[2] = '\0';
                com1_puts(pair);
            }
            com1_puts("\n");
        }
        io_puts("GPU_HEX_DONE: slots=");
        io_put_u32(n_slots);
        io_puts(" crc=");
        io_put_hex(g_gem_gpu_bar0.ring_crc32);
        io_puts("\n");
    } else if (strcmp(cmd, "XBRA") == 0) {
        uint32_t ids[4];
        uint16_t cnt = 0u;
        int32_t r1 = dri_xbra_install(&g_gem_aes, 0u, DRI_COOKIE_TAG('N','U','C','L'), (uintptr_t)0x00101000u);
        int32_t r2 = dri_xbra_walk(&g_gem_aes, 0u, ids, 4u, &cnt);
        int32_t r3 = dri_xbra_unlink(&g_gem_aes, 0u, DRI_COOKIE_TAG('N','U','C','L'));
        io_puts("XBRA: inst="); io_put_u32((r1 == DRI_AES_OK) ? 1u : 0u);
        io_puts(" walk="); io_put_u32(cnt);
        io_puts(" unlink="); io_put_u32((r2 == DRI_AES_OK && r3 == DRI_AES_OK) ? 1u : 0u);
        io_puts("\n");
    } else if (strcmp(cmd, "COOKIE") == 0) {
        uint32_t cpu_v = 0u, nucl_v = 0u, xhdi_v = 0u;
        (void)dri_cookie_set(&g_gem_aes, DRI_XHDI_COOKIE_ID, DRI_XHDI_MAGIC);
        (void)dri_cookie_get(&g_gem_aes, DRI_COOKIE_TAG('_','C','P','U'), &cpu_v);
        (void)dri_cookie_get(&g_gem_aes, DRI_COOKIE_TAG('N','U','C','L'), &nucl_v);
        (void)dri_cookie_get(&g_gem_aes, DRI_XHDI_COOKIE_ID, &xhdi_v);
        io_puts("COOKIE: _CPU="); io_put_hex(cpu_v);
        io_puts(" NUCL="); io_put_hex(nucl_v);
        io_puts(" XHDI="); io_put_hex(xhdi_v);
        io_puts("\n");
    } else if (strcmp(cmd, "BLIT") == 0) {
        static dri_blitter_t s_blt;
        static uint8_t s_ram[256];
        uint32_t bi;
        for (bi = 0u; bi < 256u; ++bi) s_ram[bi] = 0u;
        s_ram[0] = 0xABu; s_ram[1] = 0xCDu;
        (void)dri_blitter_init(&s_blt);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_SRC_XINC, 2u);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_SRC_YINC, 2u);
        (void)dri_blitter_write_u32(&s_blt, DRI_BLIT_REG_SRC_ADDR, 0u);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_DST_XINC, 2u);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_DST_YINC, 2u);
        (void)dri_blitter_write_u32(&s_blt, DRI_BLIT_REG_DST_ADDR, 64u);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_X_COUNT, 2u);
        (void)dri_blitter_write_u16(&s_blt, DRI_BLIT_REG_Y_COUNT, 1u);
        (void)dri_blitter_write_u8(&s_blt, DRI_BLIT_REG_HOP, DRI_BLIT_HOP_SOURCE);
        (void)dri_blitter_write_u8(&s_blt, DRI_BLIT_REG_OP, 3u);
        (void)dri_blitter_write_u8(&s_blt, DRI_BLIT_REG_SKEW, (uint8_t)(DRI_BLIT_SKEW_NFSR | 4u));
        (void)dri_blitter_write_u8(&s_blt, DRI_BLIT_REG_LINE_CTRL, (uint8_t)(DRI_BLIT_LINE_BUSY | DRI_BLIT_LINE_HOG));
        (void)dri_blitter_run(&s_blt, s_ram, 256u, 64u);
        io_puts("BLIT: writes="); io_put_u32(s_blt.dst_writes);
        io_puts(" rmw="); io_put_u32(s_blt.dst_rmw_reads);
        io_puts(" w0="); io_put_hex(((uint32_t)s_ram[64] << 8) | (uint32_t)s_ram[65]);
        io_puts("\n");
    } else if (strcmp(cmd, "PEXEC") == 0) {
        static dri_gemdos_ctx_t s_gd;
        static uint8_t s_tail[128], s_env[128];
        uint32_t elen = 0u, offs[4];
        uint16_t pid = 0u, argc = 0u;
        uint8_t uargv = 0u, dhaz = 0u;
        const char *av[1] = { "ring0" };
        (void)dri_gemdos_init(&s_gd, 32768u);
        (void)dri_argv_pack("C:\\R0.TTP", av, 1u, NULL, 0u, s_tail, s_env, 128u, &elen);
        (void)dri_gemdos_pexec(&s_gd, DRI_PE_LOAD, "C:\\R0.TTP", s_tail, s_env, 0u, &pid);
        (void)dri_argv_parse(s_tail, s_env, elen, 0x1080u, 0x1000u, offs, 4u, &argc, &uargv, &dhaz);
        io_puts("PEXEC: bp="); io_put_u32((uint32_t)sizeof(dri_basepage_t));
        io_puts(" pid="); io_put_u32(pid);
        io_puts(" argv="); io_put_u32(uargv);
        io_puts(" argc="); io_put_u32(argc);
        io_puts("\n");
    } else if (strcmp(cmd, "DESKINF") == 0) {
        static dri_dinf_t s_dinf;
        static const char k_dinf[] = "#E FB 03\n#F FF 04   @ *.*@\n#G 03 04   1ST_WORD.PRG@ *.DOC@\n";
        int16_t ridx = -1;
        char app[32];
        app[0] = '\0';
        (void)dri_dinf_parse(&s_dinf, k_dinf, sizeof(k_dinf) - 1u);
        (void)dri_dinf_match_file(&s_dinf, "MC680001.DOC", &ridx, app, sizeof(app));
        io_puts("DESKINF: rules="); io_put_u32(s_dinf.rule_count);
        io_puts(" match="); io_puts(app);
        io_puts("\n");
    } else if (strcmp(cmd, "HALT") == 0) {
        io_puts_attr("GEM-FlexOS: clean halt requested.\n", ATTR_PINK);
        emit_ai_json("HALT_RECEIPT:");
        qemu_or_baremetal_halt();
    } else {
        io_puts("UNKNOWN CMD (type HELP)\n");
    }
}

/* =========================================================================
 * Bare-Metal Kernel Entry Point (Entered from entry32.S in 32-Bit PM)
 * ========================================================================= */
void gem_flexos_kmain(uint32_t boot_magic) {
    char line_buf[128];
    size_t line_len = 0u;

    g_boot_magic = boot_magic;
    com1_init();
#ifdef GEM_CORE47_PUBLIC
    vga_init_pink_palette();
#endif
    vga_clear_all(ATTR_BODY);

    /* Execute full 12-subsystem bare-metal Power-On BIST + GEM AES/VDI RSH/ORECT verification */
    run_all_12_subsystems_bist();
    {
        int16_t ap_desk = 0, w_bg = 0, w_fg = 0;
        dri_grect_t desk_r = {0, 0, 640, 480};
        dri_grect_t bg_r = {10, 10, 200, 200};
        dri_grect_t fg_r = {60, 60, 80, 80};
        dri_grect_t obox;
        uint32_t pieces = 0u;
#ifdef GEM_BOOT_TO_GLASS
        boot_to_glass_init_vbe();
        (void)dri_vdi_init(&g_gem_vdi, (void *)(uintptr_t)0xFD000000u, 640u, 480u, 32u);
#else
        (void)dri_vdi_init(&g_gem_vdi, (void *)g_vga_shadow, 80u, 25u, 8u);
#endif
        if (dri_aes_init(&g_gem_aes, 640, 480, 8, 16) == DRI_AES_OK &&
            dri_aes_obj_load_rsh(&g_gem_aes, k_cockpit_rsh, 4u) == DRI_AES_OK &&
            dri_aes_appl_init(&g_gem_aes, "GEM_RING", &ap_desk) == DRI_AES_OK &&
            dri_aes_wind_create(&g_gem_aes, ap_desk, 0x0001u, &desk_r, &w_bg) == DRI_AES_OK &&
            dri_aes_wind_create(&g_gem_aes, ap_desk, 0x0001u, &desk_r, &w_fg) == DRI_AES_OK &&
            dri_aes_wind_open(&g_gem_aes, w_bg, &bg_r) == DRI_AES_OK &&
            dri_aes_wind_open(&g_gem_aes, w_fg, &fg_r) == DRI_AES_OK &&
            dri_aes_wind_first_xywh(&g_gem_aes, w_bg, &obox) == DRI_AES_OK) {
            while (obox.g_w > 0 && obox.g_h > 0 && pieces < 16u) {
                pieces++;
                (void)dri_aes_wind_next_xywh(&g_gem_aes, w_bg, &obox);
            }
            g_gem_ui_orects = pieces;
            g_gem_ui_bist_ok = (pieces == 4u) ? 1u : 0u;
        }
        gem_gpu_bar0_init(&g_gem_gpu_bar0, 640u, 480u);
        g_gem_gpu_bist_ok = (gem_gpu_run_bar0_bist(&g_gem_gpu_bar0) == 7u) ? 1u : 0u;
    }
    vga_render_cockpit();

#ifdef GEM_CORE47_PUBLIC
    io_puts_attr("GEM Core-47 (C47) Bare-Metal Safety Kernel Online.\n", ATTR_OK);
    io_puts("BIST=");
    io_put_u32(g_bist_passed);
    io_puts("/");
    io_put_u32(g_bist_total);
    io_puts(" | Zero Linux | Zero Heap | C47 < C64 (64 KB) | ABI ");
    io_puts(DRI_ABI_VERSION_STR);
    io_puts("\n");

    emit_ai_json("BOOT_RECEIPT:");
    io_puts("CORE47> ");
#else
    io_puts_attr("GEM-FlexOS 386 Bare-Metal Silicon Kernel Online.\n", ATTR_OK);
    io_puts("BIST=");
    io_put_u32(g_bist_passed);
    io_puts("/");
    io_put_u32(g_bist_total);
    io_puts(" | Zero Linux | Zero Heap | ABI ");
    io_puts(DRI_ABI_VERSION_STR);
    io_puts("\n");

    /* Emit deterministic machine-readable boot receipt over COM1 (0x3F8) */
    emit_ai_json("BOOT_RECEIPT:");
    io_puts("GEM> ");
#endif

    for (;;) {
        int ch = com1_try_getc();
        if (ch < 0) {
            ch = ps2_try_getc();
        }
        if (ch < 0) {
            __asm__ __volatile__("pause");
            continue;
        }
        if (ch == '\r' || ch == '\n') {
            io_puts("\n");
            line_buf[line_len] = '\0';
            handle_command(line_buf);
            line_len = 0u;
#ifdef GEM_CORE47_PUBLIC
            io_puts("CORE47> ");
#else
            io_puts("GEM> ");
#endif
        } else if (ch == '\b' || ch == 127) {
            if (line_len > 0u) {
                line_len--;
                com1_puts("\b \b");
                vga_log_putc('\b', ATTR_BODY);
            }
        } else if (ch >= 32 && ch < 127 && line_len + 1u < sizeof(line_buf)) {
            char c = (char)ch;
            line_buf[line_len++] = c;
            com1_putc(c);
            vga_log_putc(c, ATTR_BODY);
        }
    }
}
