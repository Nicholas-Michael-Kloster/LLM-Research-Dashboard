#ifndef ZOE_DRI_CDOS386_H
#define ZOE_DRI_CDOS386_H

/*
 * Pillar 11: Zero-Heap C99 Concurrent DOS XM 6.0 / Concurrent DOS 386 2.0-3.0
 * Orthogonal Kernel Extensions:
 *   - Pillar 11A: MWD (SYSDAT+98H) + MPAD (PD+34H) + INT 67h EMM Interceptor
 *                 (zeroed START/LENGTH discriminator, LIM_MAXSIZE per-process cap,
 *                 0x0FFF verbatim / 0xFFFF lock guard, IO_MPALLOC/MPFREE/MPSAVE/
 *                 MPRESTORE, PSF_NOBANK pinning, and atomic abort reclamation).
 *   - Pillar 11B: V386PTR (SYSDAT+C8H) + 1024-byte (8192-port) TSS IOPB scanned
 *                 with Willow Cove BMI1/BMI2 dri_bmi2_scan_mask64() + 16 KiB
 *                 MP_TABLE (0xFFFF OS/ROM/IO sentinel) + READ_ONLY_MEM_ROOT.
 *   - Pillar 11C: Sec. 7.6 PCMODE Dual-Dialect Bracketing Guard (F_MULTISEC==1 &
 *                 F_ERRMODE==0xFF) + Absolute Console-Detach Ban + Era 5 CHSET
 *                 (Table 4, 9 .CMD fields) & PIFED (.EXE/.COM Screen 0..5,
 *                 COM1/COM2 -> BANK=OFF auto-lock) Policy Firewall.
 *   - Pillar 11D: Feb 1989 CSPOOL Exclusive-Owner Priority Spooler (1..10
 *                 priorities, max 4 simultaneous printers, TIME_OUT auto-close,
 *                 NOT_PRINTER exclusions, and ^P direct-attach lockout).
 *
 * Clean-room C99 synthesis grounded in Digital Research 1986-1989 Concurrent DOS
 * manuals (System Guide Nov 87, Programmer's Guide XM 6.0/386 2.0, Reference
 * Guide Nov 87, 3.0 Release Notes Jan 89, Print Spooler User's Guide Feb 89).
 * Preserves all 7 non-clinical constitutional invariants via dri_kernel_abi.h.
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Self-contained Pillar 11 limits */
#define DRI_CDOS_MAX_MWD              16u
#define DRI_CDOS_MAX_MPAD             64u
#define DRI_CDOS_MAX_PAGES           256u  /* 256 x 16 KiB = 4 MiB tracked table */
#define DRI_CDOS_PAGE_RESERVED    0xFFFFu  /* MP_TABLE OS/ROM/IO sentinel */
#define DRI_CDOS_MWD_LOCK_VERBATIM 0x0FFFu /* System Guide Table 6-1 verbatim print */
#define DRI_CDOS_MWD_LOCK_FULL    0xFFFFu  /* 16-bit full lock sentinel */
#define DRI_CDOS_LIM_DEFAULT_MAX      64u  /* 64 x 16 KiB = 1 MiB default LIM_MAXSIZE */
#define DRI_CDOS_IOPB_WORDS          128u  /* 128 x 64 = 8192 ports = 1024-byte IOPB */
#define DRI_CDOS_IOPB_PORTS         8192u
#define DRI_CDOS_MAX_RO_RANGES        16u
#define DRI_CDOS_MAX_SPOOL_JOBS       32u
#define DRI_CDOS_MAX_PRINTERS          8u
#define DRI_CDOS_MAX_ACTIVE_PRINTERS   4u  /* CSPOOL max 4 concurrent physical printers */
#define DRI_CDOS_DEFAULT_TIMEOUT_S    15u
#define DRI_CDOS_DEFAULT_PRIO          5u

/* Non-overlapping Pillar 11 error codes (-60..-69) */
#define DRI_CDOS_ERR_MWD_LOCKED      (-60)
#define DRI_CDOS_ERR_EMM_QUOTA       (-61)
#define DRI_CDOS_ERR_MP_RESERVED     (-62)
#define DRI_CDOS_ERR_IOPB_TRAP       (-63)
#define DRI_CDOS_ERR_RO_WRITE_FAULT  (-64)
#define DRI_CDOS_ERR_PCMODE_BRACKET  (-65)
#define DRI_CDOS_ERR_PCMODE_DETACHED (-66)
#define DRI_CDOS_ERR_CHSET_PIFED     (-67)
#define DRI_CDOS_ERR_SPOOL_OWNED     (-68)
#define DRI_CDOS_ERR_SPOOL_FULL      (-69)

/* V386PTR flags (Appendix C, p. C-2) */
#define DRI_V386_FLAG_PM_V86        0x01u  /* bit 0: 1 = V86 or protected mode */
#define DRI_V386_FLAG_MOVE_SYSDAT   0x80u  /* bit 7: allow moving SYSDAT above video */

/* Era 5 CHSET Table 4 9-field bitmask (RG p. 30) */
#define DRI_CHSET_BANK              0x0001u
#define DRI_CHSET_8087_REQ          0x0002u
#define DRI_CHSET_8087_OPT          0x0004u
#define DRI_CHSET_SHARED            0x0008u
#define DRI_CHSET_SUSPEND           0x0010u
#define DRI_CHSET_MPMLOCK           0x0020u
#define DRI_CHSET_F1                0x0040u
#define DRI_CHSET_F2                0x0080u
#define DRI_CHSET_F3                0x0100u
#define DRI_CHSET_F4                0x0200u

/* Era 5 PIFED direct hardware port flags (RG pp. 83-85; RA p. 3, 7) */
#define DRI_PIFED_PORT_COM1         0x01u
#define DRI_PIFED_PORT_COM2         0x02u
#define DRI_PIFED_PORT_LPT1         0x04u
#define DRI_PIFED_PORT_LPT2         0x08u
#define DRI_PIFED_PORT_LPT3         0x10u

/* CSPOOL job lifecycle states */
typedef enum {
    DRI_SPOOL_FREE    = 0,
    DRI_SPOOL_OPEN    = 1, /* receiving bytes from app before close/TIME_OUT */
    DRI_SPOOL_QUEUED  = 2, /* closed, waiting for physical printer */
    DRI_SPOOL_ACTIVE  = 3, /* actively despooling to physical printer */
    DRI_SPOOL_DONE    = 4,
    DRI_SPOOL_STOPPED = 5
} dri_spool_state_t;

/* 5-word Memory Window Descriptor mirror (SYSDAT+98H MWDR) */
typedef struct {
    uint8_t  active;
    uint8_t  reserved;
    uint16_t start_para;
    uint16_t length_para;
    uint16_t flags;
    uint16_t ref_count; /* 0x0FFF verbatim or 0xFFFF = exclusively locked */
} dri_cdos_mwd_t;

/* 5-word Memory Page Allocation Descriptor mirror (PD+34H P_MPAR) */
typedef struct {
    uint8_t  active;
    uint8_t  pid;
    uint8_t  nobank;      /* PD.SFLAG bit 8 (PSF_NOBANK) */
    uint8_t  saved_state; /* 1 when IO_MPSAVE suspended mapping */
    uint16_t start_para;  /* 0 iff INT 67h Interceptor MPAD */
    uint16_t length_para; /* 0 iff INT 67h Interceptor MPAD */
    uint16_t xios_handle; /* EMM handle/PID or generic page-list anchor */
    uint16_t first_page;
    uint16_t page_count;
} dri_cdos_mpad_t;

/* READ_ONLY_MEM_ROOT range descriptor (Appendix C, p. C-2) */
typedef struct {
    uint8_t  active;
    uint8_t  reserved[7];
    uint64_t base;
    uint64_t size;
} dri_cdos_ro_range_t;

/* Per-process PCMODE dialect & CHSET/PIFED policy record */
typedef struct {
    uint8_t  is_cmd;            /* 1 = .CMD native, 0 = .EXE/.COM PC-DOS */
    uint8_t  console_detached;  /* 1 = C_DETACH called -> INT 21h permanently banned */
    uint8_t  open_cpm_files;    /* open INT E0h file count */
    uint8_t  multisec_cnt;      /* F_MULTISEC (1..128) */
    uint8_t  errmode;           /* F_ERRMODE (0x00, 0xFE, 0xFF) */
    uint8_t  pcmode_clobbered;  /* 1 after INT 21h until CP/M caller restores DMA/ERR/MS */
    uint8_t  pifed_screen_mode; /* 0..5 (0 = 24-line clean, 5 = direct video+ROS+ANSI) */
    uint8_t  pifed_ports;       /* DRI_PIFED_PORT_* */
    uint8_t  pifed_idle_yield;  /* 1 = yield on keyboard idle poll */
    uint8_t  is_foreground;     /* 1 = switched-in foreground VC */
    uint8_t  on_simple_serial;  /* 1 = running on Simple Serial Terminal (only mode 0) */
    uint8_t  reserved;
    uint16_t chset_flags;       /* DRI_CHSET_* */
} dri_cdos_proc_policy_t;

/* Exclusive-owner CSPOOL job record (Feb 1989 1172-2005-001) */
typedef struct {
    uint8_t  state;      /* dri_spool_state_t */
    uint8_t  pid;
    uint8_t  printer_id; /* 0..DRI_CDOS_MAX_PRINTERS-1 */
    uint8_t  priority;   /* 1 (highest) .. 10 (lowest) */
    uint32_t job_id;
    uint32_t idle_sec;
    uint32_t bytes_spooled;
    uint32_t seq;        /* monotonic FIFO tie-breaker */
} dri_cdos_spool_job_t;

typedef struct {
    /* Pillar 11A: MWD / MPAD + MP_TABLE + V386PTR LIM/386 controls */
    uint8_t  v386_flags;
    uint8_t  lim_enabled;     /* 0xFF = enabled, 0x00 = disabled */
    uint16_t lim_maxsize;     /* max 16 KiB pages per PID (default 64 = 1 MiB) */
    uint16_t npages;          /* configured 16 KiB pages (<= DRI_CDOS_MAX_PAGES) */
    uint16_t mp_table[DRI_CDOS_MAX_PAGES]; /* 0=free, 0xFFFF=reserved, pid+1=owned */
    dri_cdos_mwd_t  mwds[DRI_CDOS_MAX_MWD];
    dri_cdos_mpad_t mpads[DRI_CDOS_MAX_MPAD];

    /* Pillar 11B: 1024-byte (8192-port) TSS IOPB + READ_ONLY_MEM_ROOT */
    uint64_t iopb[DRI_CDOS_IOPB_WORDS];
    dri_cdos_ro_range_t ro_ranges[DRI_CDOS_MAX_RO_RANGES];

    /* Pillar 11C: Per-process PCMODE & CHSET/PIFED policy state */
    dri_cdos_proc_policy_t procs[DRI_MAX_PROCS];

    /* Pillar 11D: Feb 1989 CSPOOL exclusive-owner priority spooler */
    uint8_t  spool_running;
    uint8_t  not_printer_mask;     /* bits 0..7 excluded from spooler ownership */
    uint8_t  active_printer_mask;  /* bits 0..7 currently despooling (popcount <= 4) */
    uint8_t  default_priority;     /* 1..10, default 5 */
    uint32_t spool_timeout_sec;    /* default 15 */
    uint32_t next_job_id;
    uint32_t spool_seq;
    dri_cdos_spool_job_t jobs[DRI_CDOS_MAX_SPOOL_JOBS];

    /* Forensic telemetry counters (past-time observer counters) */
    uint32_t emm_intercept_allocs;
    uint32_t emm_abort_reclaims;
    uint32_t iopb_traps;
    uint32_t ro_write_faults;
    uint32_t pcmode_bracket_faults;
    uint32_t pcmode_detach_faults;
    uint32_t chset_pifed_faults;
    uint32_t spool_own_faults;
} dri_cdos386_ctx_t;

/* Initialization */
void    dri_cdos386_init(dri_cdos386_ctx_t *ctx, uint16_t npages);

/* Pillar 11A: MWD / MPAD / INT 67h EMM Interceptor / IO_MP* */
int32_t dri_cdos_mp_reserve_range(dri_cdos386_ctx_t *ctx, uint16_t start_page, uint16_t count);
int32_t dri_cdos_mwd_register(dri_cdos386_ctx_t *ctx, uint16_t start_para, uint16_t length_para,
                              uint16_t flags, uint16_t ref_count, uint32_t *out_mwd_id);
int32_t dri_cdos_mwd_attach(dri_cdos386_ctx_t *ctx, uint32_t mwd_id);
uint32_t dri_cdos_pid_page_count(const dri_cdos386_ctx_t *ctx, uint8_t pid);
int32_t dri_cdos_io_mpalloc(dri_cdos386_ctx_t *ctx, uint8_t pid, uint16_t start_para,
                            uint16_t length_para, uint16_t page_count, uint8_t nobank,
                            uint32_t *out_mpad_id);
int32_t dri_cdos_io_mpfree(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t mpad_id);
int32_t dri_cdos_emm_intercept_alloc(dri_cdos386_ctx_t *ctx, uint8_t pid, uint16_t emm_handle,
                                     uint16_t page_count, uint32_t *out_mpad_id);
int32_t dri_cdos_emm_intercept_close(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t mpad_id);
int32_t dri_cdos_io_mpsave(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t *out_saved_count);
int32_t dri_cdos_io_mprestore(dri_cdos386_ctx_t *ctx, uint8_t pid, uint32_t *out_restored_count);
uint32_t dri_cdos_abort_reclaim_pid(dri_cdos386_ctx_t *ctx, uint8_t pid);

/* Pillar 11B: 8192-port TSS IOPB + READ_ONLY_MEM_ROOT */
int32_t  dri_cdos_iopb_set_trap(dri_cdos386_ctx_t *ctx, uint16_t port, uint8_t trap);
int32_t  dri_cdos_iopb_check_port(dri_cdos386_ctx_t *ctx, uint16_t port);
uint32_t dri_cdos_iopb_scan_word(const dri_cdos386_ctx_t *ctx, uint32_t word_idx,
                                 uint16_t *out_ports, uint32_t max_out);
int32_t  dri_cdos_ro_add_range(dri_cdos386_ctx_t *ctx, uint64_t base, uint64_t size,
                               uint32_t *out_range_id);
int32_t  dri_cdos_ro_check_write(dri_cdos386_ctx_t *ctx, uint64_t addr, uint64_t len);

/* Pillar 11C: Sec. 7.6 PCMODE Dialect Bracketing + CHSET/PIFED Policy Gate */
int32_t dri_cdos_proc_configure(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t is_cmd,
                                uint16_t chset_flags, uint8_t pifed_screen_mode,
                                uint8_t pifed_ports, uint8_t on_simple_serial);
int32_t dri_cdos_proc_set_cpm_state(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t open_cpm_files,
                                    uint8_t multisec_cnt, uint8_t errmode, uint8_t is_foreground);
int32_t dri_cdos_proc_detach_console(dri_cdos386_ctx_t *ctx, uint8_t pid);
int32_t dri_cdos_pcmode_call_int21(dri_cdos386_ctx_t *ctx, uint8_t pid);
int32_t dri_cdos_pcmode_restore_cpm(dri_cdos386_ctx_t *ctx, uint8_t pid,
                                    uint8_t multisec_cnt, uint8_t errmode);
int32_t dri_cdos_validate_policy(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t wants_direct_io);

/* Pillar 11D: Feb 1989 CSPOOL Exclusive-Owner Priority Spooler */
void    dri_cdos_spool_configure(dri_cdos386_ctx_t *ctx, uint8_t not_printer_mask,
                                 uint32_t timeout_sec, uint8_t default_priority);
int32_t dri_cdos_spool_start(dri_cdos386_ctx_t *ctx);
int32_t dri_cdos_spool_quit(dri_cdos386_ctx_t *ctx);
int32_t dri_cdos_spool_check_direct_attach(dri_cdos386_ctx_t *ctx, uint8_t printer_id);
int32_t dri_cdos_spool_open_job(dri_cdos386_ctx_t *ctx, uint8_t pid, uint8_t printer_id,
                                uint8_t priority, uint32_t initial_bytes, uint32_t *out_job_id);
int32_t dri_cdos_spool_close_job(dri_cdos386_ctx_t *ctx, uint32_t job_id);
int32_t dri_cdos_spool_set_priority(dri_cdos386_ctx_t *ctx, uint32_t job_id, uint8_t priority);
int32_t dri_cdos_spool_stop_job(dri_cdos386_ctx_t *ctx, uint32_t job_id);
uint32_t dri_cdos_spool_tick(dri_cdos386_ctx_t *ctx, uint32_t elapsed_sec);
int32_t dri_cdos_spool_complete_active(dri_cdos386_ctx_t *ctx, uint32_t job_id);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_CDOS386_H */
