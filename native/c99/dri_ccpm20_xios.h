#ifndef ZOE_DRI_CCPM20_XIOS_H
#define ZOE_DRI_CCPM20_XIOS_H

/*
 * Zero-Heap C99 Concurrent CP/M-86 Version 2.0 (8-inch SSSD OEM Kit, 4/8/83)
 * XIOS Hardware-Boundary, 64 KiB DMA Guard, MFL->MDUL RAM Trim, M: RAM-Disk
 * Auto-Probe, IO_STATLINE, & Restored LOAD.A86 CCPM.SYS Header Verifier.
 *
 * Clean-room C99 synthesis grounded in Digital Research Concurrent CP/M-86 2.0
 * architecture (XIOS.A86, BOOT.A86, LOAD.A86, CLOCK.A86, TMP.A86, ECHO.A86,
 * GENCCPM.IN). Zero proprietary source or binaries included.
 * All 7 non-clinical constitutional invariants are enforced via dri_kernel_abi.h.
 */

#include "dri_kernel_abi.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_XIOS20_MAX_VCS         4u
#define DRI_XIOS20_MAX_FLAGS       8u
#define DRI_XIOS20_CANARY_WORDS    32u
#define DRI_XIOS20_MAX_DMA_CHUNKS  3u

/* Authentic 2-entrypoint ISR legal OS call codes (XIOS.A86 L177-179) */
#define DRI_XIOS20_ISR_OP_DEV_SETFLAG 133u
#define DRI_XIOS20_ISR_OP_DISPATCHER  0xFFFFu

/* ISR exit actions based on int_cnt nesting depth */
#define DRI_XIOS20_ISR_EXIT_IRET       1u
#define DRI_XIOS20_ISR_EXIT_DISPATCHER 2u

/* Console Control Block (clean-room mirror of XIOS.A86 44B CCB) */
typedef struct {
    uint16_t owner_pid;
    uint16_t state;             /* DRI_CCB_CSM_* bitmask */
    uint16_t maxbufsiz_kb;
    uint8_t  mimic_list;        /* 0xFF = none, else list device index */
    uint8_t  default_list;      /* default list device for owner */
    char     owner_name[9];     /* 8-char process name + NUL */
    uint8_t  reserved[3];
} dri_xios20_ccb_t;

/* Memory Descriptor node for GENCCPM MFL -> INIT: MDUL trimming */
typedef struct {
    uint8_t  active;
    uint8_t  on_mfl;            /* 1 = on MFL (free), 0 = recycled onto MDUL */
    uint16_t start_para;        /* paragraph base address */
    uint16_t length_para;       /* length in 16-byte paragraphs */
    uint16_t reserved;
} dri_xios20_md_t;

/* BCD Time-of-Day record (SYSDAT + 0x7E) */
typedef struct {
    uint16_t day;               /* binary days since Jan 1, 1978 */
    uint8_t  hour_bcd;
    uint8_t  min_bcd;
    uint8_t  sec_bcd;
    uint8_t  reserved[3];
} dri_xios20_tod_t;

/* Single 8237 DMA scatter/bounce transfer chunk */
typedef struct {
    uint8_t  phase;             /* dri_dma_phase_t */
    uint8_t  uses_bounce;       /* 1 = routed through XIOS aligned local_buf */
    uint16_t sector_offset;
    uint16_t sector_count;
    uint16_t reserved;
    uint32_t phys_addr20;       /* 20-bit linear address */
    uint32_t byte_len;
} dri_xios20_dma_chunk_t;

typedef struct {
    uint32_t               chunk_count;
    uint32_t               total_sectors;
    uint32_t               total_bytes;
    uint8_t                crossed_64k;
    uint8_t                reserved[3];
    dri_xios20_dma_chunk_t chunks[DRI_XIOS20_MAX_DMA_CHUNKS];
} dri_xios20_dma_plan_t;

typedef struct {
    uint32_t phys_calls;
    uint32_t retries_used;
    uint32_t recals_used;
    uint32_t bounce_sectors;
    uint32_t direct_sectors;
} dri_xios20_disk_stats_t;

/* Decoded & validated 128-byte CCPM.SYS header (LOAD.A86 L120-128) */
typedef struct {
    uint8_t  ctype;
    uint8_t  dtype;
    uint16_t clen_para;
    uint16_t cldseg;
    uint16_t cmin_para;
    uint16_t cmax_para;
    uint16_t dlen_para;
    uint16_t dldseg;
    uint16_t dmin_para;
    uint16_t dmax_para;
    uint32_t total_para;
} dri_ccpm20_sys_hdr_t;

typedef struct {
    uint16_t avail_mem_kb;
    uint8_t  fg_screen;
    uint8_t  tick_enabled;
    uint8_t  disk_busy;
    uint8_t  motor_off_counter;
    uint8_t  bell_ticks;
    uint8_t  tick_counter;
    uint8_t  kb_wait;
    uint8_t  kb_cnt;
    uint8_t  kb_in;
    uint8_t  kb_out;
    uint8_t  sts_locked;
    uint8_t  sts_special;
    uint8_t  debug_mode;
    uint8_t  mdisk_banks;       /* 0..3 -> 0 / 64 / 128 / 192 KiB */
    uint8_t  dph_m_present;
    uint8_t  mdisk_scrub_byte;  /* 0xE5 after parity scrub */
    uint16_t dpb_m_dsm;         /* 0, 63, 127, or 191 */
    uint16_t open_vec;          /* SYSDAT + 0x88 open-files drive bitmask */
    uint16_t reserved0;

    uint32_t int_cnt;
    uint32_t t_cnt;
    uint32_t eoi_count;
    uint32_t dispatch_exits;
    uint32_t iret_exits;
    uint32_t illegal_isr_calls;
    uint32_t unexpected_irqs;
    uint32_t bg_bells_dropped;
    uint32_t motor_timeouts;
    uint32_t statline_updates;
    uint32_t statline_busy_hits;
    uint32_t dma_bounce_splits;
    uint32_t total_dispatches;

    uint32_t flag_sets[DRI_XIOS20_MAX_FLAGS];
    uint8_t  kb_buf[DRI_XIOS20_KB_BUF_LEN];
    uint16_t stack_tick[DRI_XIOS20_CANARY_WORDS];
    uint16_t stack_kbd[DRI_XIOS20_CANARY_WORDS];
    uint16_t stack_disk[DRI_XIOS20_CANARY_WORDS];

    dri_xios20_ccb_t ccbs[DRI_XIOS20_MAX_VCS];
    dri_xios20_md_t  mds[DRI_XIOS20_MAX_MDS];
    uint32_t         md_count;
    uint32_t         mfl_count;
    uint32_t         mdul_count;
    dri_xios20_tod_t tod;
    char             statline_buf[DRI_XIOS20_STATLINE_COLS + 1];
} dri_xios20_ctx_t;

typedef int32_t (*dri_xios20_phys_io_fn_t)(
    const dri_xios20_dma_chunk_t *chunk,
    uint8_t is_write,
    uint32_t attempt,
    uint32_t recal_idx,
    void *user_data
);

/* Lifecycle, 14-fn XIOS dispatch, & stack canary checks */
void    dri_xios20_init(dri_xios20_ctx_t *ctx, uint16_t avail_mem_kb, uint8_t mdisk_banks);
int32_t dri_xios20_dispatch(dri_xios20_ctx_t *ctx, uint8_t func_id, uint16_t cx, uint16_t dx);
int32_t dri_xios20_check_canaries(const dri_xios20_ctx_t *ctx);

/* 2-Entrypoint ISR discipline & hardware IRQ handlers */
int32_t dri_xios20_isr_enter(dri_xios20_ctx_t *ctx, uint8_t isr_kind);
int32_t dri_xios20_isr_os_call(dri_xios20_ctx_t *ctx, uint16_t os_op, uint8_t flag_num);
int32_t dri_xios20_isr_exit(dri_xios20_ctx_t *ctx, uint8_t isr_kind, uint8_t *out_exit_action);

int32_t dri_xios20_i_tick(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action);
int32_t dri_xios20_i_keyboard(dri_xios20_ctx_t *ctx, uint8_t scancode, uint8_t *out_exit_action);
int32_t dri_xios20_io_conin(dri_xios20_ctx_t *ctx, uint8_t *out_scancode);
int32_t dri_xios20_emit_bell(dri_xios20_ctx_t *ctx, uint8_t vc_id, uint8_t duration_ticks);
int32_t dri_xios20_i_disk(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action);
int32_t dri_xios20_i_unexpected(dri_xios20_ctx_t *ctx, uint8_t *out_exit_action);

/* CLOCK.RSP BCD TOD & Console Switching / IO_STATLINE */
int32_t dri_xios20_clock_rsp_step(dri_xios20_ctx_t *ctx);
int32_t dri_xios20_io_switch(dri_xios20_ctx_t *ctx, uint8_t target_vc);
int32_t dri_xios20_io_seldsk(const dri_xios20_ctx_t *ctx, uint8_t drive_idx, uint16_t *out_dsm);
int32_t dri_xios20_statline_update(
    dri_xios20_ctx_t *ctx,
    uint16_t mode_cx,
    const char *special_text,
    char *out_line81
);

/* INIT: MFL -> MDUL RAM trimming & M: volatile RAM-disk auto-probe */
int32_t dri_xios20_add_md(dri_xios20_ctx_t *ctx, uint16_t start_para, uint16_t length_para);
int32_t dri_xios20_mfl_trim(
    dri_xios20_ctx_t *ctx,
    uint16_t avail_mem_kb,
    uint32_t *out_trimmed,
    uint32_t *out_recycled
);
int32_t dri_xios20_probe_mdisk(dri_xios20_ctx_t *ctx, uint8_t physical_64k_banks);

/* 8237 DMA 20-bit address, 64 KiB bounce-buffer planner, & 2-tier retry/recal recovery */
void    dri_xios20_comp_dma20(uint16_t seg, uint16_t off, uint16_t *out_low16, uint8_t *out_high4);
int32_t dri_xios20_plan_dma_transfer(
    uint16_t seg,
    uint16_t off,
    uint16_t sector_count,
    uint16_t sector_bytes,
    dri_xios20_dma_plan_t *out_plan
);
int32_t dri_xios20_disk_io_recover(
    dri_xios20_ctx_t *ctx,
    uint16_t seg,
    uint16_t off,
    uint16_t sector_count,
    uint16_t sector_bytes,
    uint8_t is_write,
    uint8_t retry_max,
    uint8_t recal_max,
    dri_xios20_phys_io_fn_t phys_cb,
    void *user_data,
    dri_xios20_disk_stats_t *out_stats
);

/* Restored LOAD.A86 128-byte CCPM.SYS header & BOOT.A86 160K/non-overlap verifier */
int32_t dri_ccpm20_validate_sys_header(
    const uint8_t *hdr128,
    size_t hdr_len,
    uint16_t avail_mem_kb,
    uint16_t loader_seg,
    uint16_t loader_paras,
    dri_ccpm20_sys_hdr_t *out_info
);

/* Pack DRI_REG_CCPM20_XIOS_CTL register snapshot */
uint32_t dri_xios20_pack_ctl_reg(const dri_xios20_ctx_t *ctx);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_CCPM20_XIOS_H */
