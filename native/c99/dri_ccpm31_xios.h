#ifndef ZOE_DRI_CCPM31_XIOS_H
#define ZOE_DRI_CCPM31_XIOS_H

/*
 * Concurrent CP/M 3.1 + Windows Pillars (C1-C3) Zero-Heap C99 Core:
 *   - Pillar C1: Method-3 XIOS Window Compositor (Fn 16-24, 7, 8), vs_mxsemaphore,
 *                ESC ! 10-byte allowlist firewall (9 documented codes only),
 *                GSX IO_SCREEN (Fn 30) graphics switch interlock, and Queue-Driven
 *                Serial Communications (SerIn0/1, SerOut0/1, MXSer0/1, 17B [N,data],
 *                0xFE/0xFF DTR/DSR + RTS/CTS + XON/XOFF backpressure).
 *   - Pillar C2: Asynchronous 8087 Coprocessor Ownership (OWNER_8087) with fix for
 *                the 1984 Digital Research in_8087 status-word mask bug (IE|ZE
 *                checked before sticky 0x3A bits) + Step-7 FLDENV-before-STI guard,
 *                Shared-Code LRU / CHSET G_Type=0x09 loader, DEV_POLL/IO_POLL,
 *                and 60/50 Hz TICK + CLOCK.RSP multi-console rotation.
 *   - Pillar C3: Physically separated DIRBCB (WFLG==0 write-through) vs DATBCB
 *                (MBCBP per-process LRU + SEQ sequential reuse) pool and
 *                XIOS.DOOR + DPH.MF + CSV removable-media integrity guard.
 *
 * Clean-room C99 synthesis grounded in Digital Research 1984 manuals
 * (1034-2003, 1034-2013, 1034-2023, 4007-1010) enforcing all 7 non-clinical
 * constitutional invariants via dri_abi.yaml -> dri_kernel_abi.h.
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_CCPM31_MAX_DRIVES    16u
#define DRI_CCPM31_SER_HI_WATER  48u

/* XIOS Function Codes (1034-2013 Table 3-3 & 4007-1010 Table 1-1 / 1-4) */
#define DRI_XIOS_FN_SWITCH       7u
#define DRI_XIOS_FN_STATLINE     8u
#define DRI_XIOS_FN_POINTER     16u
#define DRI_XIOS_FN_KEY         17u
#define DRI_XIOS_FN_NSTATLINE   18u
#define DRI_XIOS_FN_IM_HERE     19u
#define DRI_XIOS_FN_NEW_WINDOW  20u
#define DRI_XIOS_FN_CURSOR_VIEW 21u
#define DRI_XIOS_FN_WRAP_COL    22u
#define DRI_XIOS_FN_FULL        23u
#define DRI_XIOS_FN_DISPLAY     24u
#define DRI_XIOS_FN_SCREEN      30u

/* CMD Group Descriptor & Program Flag (0x7F) constants (1034-2023 Sec. 3.1-3.2) */
#define DRI_CMD_GTYPE_CODE        0x01u
#define DRI_CMD_GTYPE_DATA        0x02u
#define DRI_CMD_GTYPE_SHARED_CODE 0x09u
#define DRI_CMD_FLAG_8087_REQ     0x20u /* bit 5: 8087 required */
#define DRI_CMD_FLAG_8087_OPT     0x40u /* bit 6: 8087 optional / emulated */

/* 17-byte Queue-Driven Serial message (4007-1010 Sec. 2.1) */
typedef struct {
    uint8_t count;                      /* 1..16 data bytes, or 0xFE/0xFF protocol ctrl */
    uint8_t data[DRI_SER_DATA_MAX];
} dri_ser_msg_t;

/* Virtual Console Structure (4007-1010 Table 1-2 clean-room mirror) */
typedef struct {
    uint8_t  vc_num;
    uint8_t  vc_bit;
    uint8_t  top;
    uint8_t  left;
    uint8_t  bot;
    uint8_t  right;
    uint8_t  old_top;
    uint8_t  old_left;
    uint8_t  old_bot;
    uint8_t  old_right;
    uint8_t  is_full;
    uint8_t  view_row;
    uint8_t  view_col;
    uint8_t  cursor_row;
    uint8_t  cursor_col;
    uint8_t  track_mode;     /* 0 = fixed window, 1 = track scrolling cursor */
    uint8_t  wrap_col;       /* 0..79 */
    uint8_t  display_mode;   /* 0 = monochrome, 1 = color */
    uint8_t  attrib;
    uint8_t  gfx_mode;       /* 0 = alphanumeric, 1 = GSX graphics */
    uint8_t  gfx_wait_fg;    /* 1 = background gfx request blocked on fg switch */
    uint8_t  needs_sync;     /* 1 = direct full-screen mono buffer needs wm_sync */
    uint8_t  mx_locked;      /* vs_mxsemaphore (byte 52) */
    uint8_t  reserved;
    int32_t  mx_owner_pid;   /* -1 if free */
    uint32_t redraw_count;
    uint32_t sync_count;
} dri_vc_win_t;

/* Window Data Block (4007-1010 Table 1-3) */
typedef struct {
    uint8_t      im_here;    /* dri_wm_state_t: 0, 1, 2 */
    uint8_t      nvc;
    uint8_t      priority[DRI_CCPM31_MAX_VCS]; /* back-to-front Z-order; [nvc-1] is top */
    uint8_t      reserved[2];
    uint32_t     statline_updates;
    uint32_t     statline_suppressed_gfx;
    uint32_t     esc_allowed_count;
    uint32_t     esc_denied_count;
    uint8_t      statline_chars[DRI_CCPM31_CRT_COLS];
    uint8_t      statline_attrs[DRI_CCPM31_CRT_COLS];
    dri_vc_win_t vcs[DRI_CCPM31_MAX_VCS];
} dri_win_mgr_t;

/* Queue-Driven Serial Port State (4007-1010 Sec. 2.1-2.2) */
typedef struct {
    uint16_t      io_base;      /* 0x03F8 (Port 0) or 0x02F8 (Port 1) */
    uint8_t       rx_proto;     /* default 0x00 (<none>) */
    uint8_t       tx_proto;     /* default 0x05 (DTR/DSR + XON/XOFF) */
    int32_t       mx_owner_pid; /* -1 if free (MXSer0 / MXSer1) */
    uint8_t       dtr_out;
    uint8_t       rts_out;
    uint8_t       xoff_sent;
    uint8_t       dsr_in;
    uint8_t       cts_in;
    uint8_t       peer_xoff;
    uint8_t       rx_head;
    uint8_t       rx_tail;
    uint8_t       rx_count;
    uint8_t       in_head;
    uint8_t       in_tail;
    uint8_t       in_count;
    uint8_t       out_head;
    uint8_t       out_tail;
    uint8_t       out_count;
    uint8_t       reserved;
    uint32_t      rx_overruns;
    uint32_t      tx_bytes_sent;
    uint32_t      tx_stalls;
    uint32_t      xon_emitted;
    uint32_t      xoff_emitted;
    uint8_t       rx_ring[DRI_SER_RING_CAP];
    dri_ser_msg_t ser_in[DRI_SER_IN_Q_CAP];
    dri_ser_msg_t ser_out[DRI_SER_OUT_Q_CAP];
} dri_ser_port_t;

/* Asynchronous 8087 Numeric Coprocessor Context (1034-2013 Sec. 3.7, 1034-2023 App. E) */
typedef struct {
    uint8_t  present;            /* 1 = installed, 0 = absent (SYSDAT OWNER_8087 == 0xFFFF) */
    uint8_t  irq_masked;
    uint16_t last_status_word;
    int32_t  owner_pid;          /* -1 = idle */
    uint32_t exceptions_total;
    uint32_t severe_aborts;
    uint32_t nonsevere_ignored;
    uint32_t order_faults;
    uint32_t legacy_bug_swallows;
} dri_ndp8087_t;

/* Shared-Code LRU Entry (1034-2023 Sec. 3.1.1) */
typedef struct {
    uint8_t  active;
    uint8_t  drive_id;
    uint8_t  g_type;             /* DRI_CMD_GTYPE_SHARED_CODE (0x09) */
    uint8_t  prog_flag_7f;
    uint32_t tag;
    uint32_t size_kb;
    uint32_t refcount;
    uint32_t lru_seq;
} dri_shared_code_t;

/* Cooperative DEV_POLL / IO_POLL Entry (1034-2013 Sec. 3.5 & 4.5) */
typedef struct {
    uint8_t active;
    uint8_t dev_id;
    uint16_t reserved;
    int32_t pid;
} dri_poll_entry_t;

/* DIRBCB / DATBCB Entry (1034-2013 Sec. 5.6) */
typedef struct {
    uint8_t  drv;                /* 0xFF = free */
    uint8_t  wflg;               /* 0 = clean, 0xFF = dirty (ALWAYS 0 for DIRBCB!) */
    uint8_t  seq;                /* sequential access counter */
    uint8_t  is_dir;             /* 1 = DIRBCB, 0 = DATBCB */
    uint32_t record;
    int32_t  owner_pid;
    uint32_t lru_seq;
    uint32_t crc32c;
} dri_bcb_t;

typedef struct {
    dri_win_mgr_t     wm;
    dri_ser_port_t    serial[DRI_SER_PORTS];
    dri_ndp8087_t     ndp;

    /* Shared-Code LRU state */
    uint32_t          shared_seq;
    uint32_t          shared_budget_kb;
    uint32_t          shared_used_kb;
    uint32_t          shared_evictions;
    uint32_t          shared_hits;
    dri_shared_code_t shared_code[DRI_SHARED_CODE_SLOTS];

    /* DEV_POLL / TICK / CLOCK.RSP state */
    uint8_t           ticks_per_sec;      /* 60 or 50 */
    uint8_t           tick_accum;
    uint8_t           npcns;              /* physical consoles rotated by CLOCK.RSP */
    uint8_t           statline_pc_cursor;
    uint32_t          tick_flag1_sets;
    uint32_t          sec_flag2_sets;
    dri_poll_entry_t  poll_list[DRI_POLL_LIST_CAP];

    /* DIRBCB / DATBCB + XIOS.DOOR / DPH.MF / CSV */
    uint8_t           mbcbp;              /* max BCBs per process (default 4) */
    uint8_t           door_flag;          /* XIOS Header DOOR (0 or 0xFF) */
    uint16_t          reserved_bcb;
    uint32_t          bcb_seq;
    uint32_t          dirbcb_evictions;
    uint32_t          datbcb_evictions;
    uint32_t          datbcb_seq_reuses;
    uint32_t          media_changes_detected;
    uint8_t           dph_mf[DRI_CCPM31_MAX_DRIVES];
    uint8_t           drive_ro[DRI_CCPM31_MAX_DRIVES];
    uint32_t          drive_csv_crc[DRI_CCPM31_MAX_DRIVES];
    dri_bcb_t         dir_bcbs[DRI_DIRBCB_SLOTS];
    dri_bcb_t         dat_bcbs[DRI_DATBCB_SLOTS];
} dri_ccpm31_ctx_t;

/* Lifecycle */
void     dri_ccpm31_init(dri_ccpm31_ctx_t *ctx, uint8_t ticks_per_sec, uint8_t npcns, uint8_t mbcbp);
uint32_t dri_ccpm31_pack_ctl_reg(const dri_ccpm31_ctx_t *ctx);

/* Pillar C1: Method-3 Windowing, ESC ! Firewall, & GSX IO_SCREEN */
uint8_t  dri_xios_top_vc(const dri_ccpm31_ctx_t *ctx);
int32_t  dri_xios_wm_lock_sem(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t pid);
int32_t  dri_xios_wm_unlock_sem(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t pid);
int32_t  dri_xios_wm_sync(dri_ccpm31_ctx_t *ctx, uint8_t vc, int32_t caller_pid);
int32_t  dri_xios_io_switch(dri_ccpm31_ctx_t *ctx, uint8_t vc);
int32_t  dri_xios_io_im_here(dri_ccpm31_ctx_t *ctx, uint8_t cl_state, uint8_t dl_vc);
int32_t  dri_xios_io_new_window(dri_ccpm31_ctx_t *ctx, uint8_t vc,
                                uint8_t top, uint8_t left, uint8_t bot, uint8_t right);
int32_t  dri_xios_io_cursor_view(dri_ccpm31_ctx_t *ctx, uint8_t vc,
                                 uint8_t track_mode, uint8_t view_row, uint8_t view_col);
int32_t  dri_xios_io_wrap_column(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t wrap_col);
int32_t  dri_xios_io_full(dri_ccpm31_ctx_t *ctx, uint8_t vc);
int32_t  dri_xios_io_display(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t display_mode);
int32_t  dri_xios_io_nstatline(dri_ccpm31_ctx_t *ctx, const uint8_t *chars,
                               const uint8_t *attrs, uint8_t len);
int32_t  dri_xios_io_screen(dri_ccpm31_ctx_t *ctx, uint8_t vc, uint8_t gfx_mode);
int32_t  dri_xios_exec_escape(dri_ccpm31_ctx_t *ctx, const uint8_t seq[10]);

/* Pillar C1: Queue-Driven Serial Communications (SerIn0/1, SerOut0/1, MXSer0/1) */
int32_t  dri_ser_acquire_mx(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid);
int32_t  dri_ser_release_mx(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid);
int32_t  dri_ser_isr_rx_byte(dri_ccpm31_ctx_t *ctx, uint8_t port, uint8_t byte_val);
int32_t  dri_ser_input_rsp_step(dri_ccpm31_ctx_t *ctx, uint8_t port);
int32_t  dri_ser_read_in_msg(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid,
                             dri_ser_msg_t *out_msg);
int32_t  dri_ser_write_out_msg(dri_ccpm31_ctx_t *ctx, uint8_t port, int32_t pid,
                               const uint8_t raw17[DRI_SER_MSG_BYTES]);
int32_t  dri_ser_set_modem_lines(dri_ccpm31_ctx_t *ctx, uint8_t port,
                                 uint8_t dsr_in, uint8_t cts_in, uint8_t peer_xoff);
int32_t  dri_ser_output_rsp_step(dri_ccpm31_ctx_t *ctx, uint8_t port);

/* Pillar C2: Asynchronous 8087 Ownership + Fixed in_8087 + Shared-Code LRU + Poll/Tick */
void     dri_ndp_set_present(dri_ccpm31_ctx_t *ctx, uint8_t present);
int32_t  dri_ndp_assign_owner(dri_ccpm31_ctx_t *ctx, int32_t pid);
int32_t  dri_ndp_handle_exception(dri_ccpm31_ctx_t *ctx, uint16_t status_word,
                                  uint8_t sti_before_fldenv, uint8_t legacy_dri_bug_mode,
                                  int32_t *out_abort_pid);
int32_t  dri_shared_code_load(dri_ccpm31_ctx_t *ctx, uint32_t tag, uint8_t drive_id,
                              uint32_t size_kb, uint8_t g_type, uint8_t has_data_group,
                              uint8_t prog_flag_7f, uint32_t *out_slot);
int32_t  dri_shared_code_release(dri_ccpm31_ctx_t *ctx, uint32_t slot);
int32_t  dri_shared_code_evict_lru(dri_ccpm31_ctx_t *ctx, uint32_t *out_reclaimed_kb);
uint32_t dri_shared_code_purge_drive(dri_ccpm31_ctx_t *ctx, uint8_t drive_id);
int32_t  dri_poll_register(dri_ccpm31_ctx_t *ctx, int32_t pid, uint8_t dev_id);
uint32_t dri_poll_step(dri_ccpm31_ctx_t *ctx, uint32_t ready_dev_mask,
                       int32_t *out_woken_pids, uint32_t max_out);
void     dri_tick_step(dri_ccpm31_ctx_t *ctx, uint8_t delay_list_nonempty,
                       uint8_t *out_flag1_tick, uint8_t *out_flag2_sec,
                       uint8_t *out_statline_pc);

/* Pillar C3: DIRBCB/DATBCB Pool + XIOS.DOOR / DPH.MF / CSV Integrity */
void     dri_drive_set_csv(dri_ccpm31_ctx_t *ctx, uint8_t drv, uint32_t dir_crc32c);
int32_t  dri_door_open_irq(dri_ccpm31_ctx_t *ctx, uint8_t drv);
int32_t  dri_door_verify_media(dri_ccpm31_ctx_t *ctx, uint8_t drv, uint32_t observed_dir_crc32c);
int32_t  dri_bcb_access(dri_ccpm31_ctx_t *ctx, uint8_t is_dir, uint8_t drv,
                        uint32_t record, int32_t pid, uint8_t dirty_write,
                        uint8_t sequential, uint32_t payload_crc32c, uint32_t *out_slot);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_CCPM31_XIOS_H */
