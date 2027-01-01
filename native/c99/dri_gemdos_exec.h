#ifndef ZOE_DRI_GEMDOS_EXEC_H
#define ZOE_DRI_GEMDOS_EXEC_H

/*
 * Zero-Heap Freestanding C99 GEMDOS Process, ARGV, Pexec, 0x601A Loader, BPB & CODEHeads Kernel
 * Grounded in:
 *   - argv/argv.txt (Allan Pratt / kbad, Aug 22, 1990)
 *   - pexec/pexeccbk.txt (Allan Pratt, Dale Schumacher, Leo de Wit, May 14, 1990)
 *   - gemdos/gemdos.man (Atari GEMDOS Reference Manual, Apr 4, 1986)
 *   - cmdments/cmdments.txt (CodeHead Software, Feb 14, 1990)
 *   - errata1/errata1.txt (Atari Compendium Errata #1, Nov 1, 1993)
 *
 * Constitutional Invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Canonical BIOS (-1..-17) & GEMDOS (-32..-67) error codes */
#define DRI_GD_E_OK        0
#define DRI_GD_ERROR      -1
#define DRI_GD_EDRVNR     -2
#define DRI_GD_EUNCMD     -3
#define DRI_GD_E_CRC      -4
#define DRI_GD_EBADRQ     -5
#define DRI_GD_E_SEEK     -6
#define DRI_GD_EMEDIA     -7
#define DRI_GD_ESECNF     -8
#define DRI_GD_EPAPER     -9
#define DRI_GD_EWRITF    -10
#define DRI_GD_EREADF    -11
#define DRI_GD_EWRPRO    -13
#define DRI_GD_E_CHNG    -14
#define DRI_GD_EUNDEV    -15
#define DRI_GD_EBADSF    -16
#define DRI_GD_EOTHER    -17

#define DRI_GD_EINVFN    -32
#define DRI_GD_EFILNF    -33
#define DRI_GD_EPTHNF    -34
#define DRI_GD_ENHNDL    -35
#define DRI_GD_EACCDN    -36
#define DRI_GD_EIHNDL    -37
#define DRI_GD_ENSMEM    -39
#define DRI_GD_EIMBA     -40
#define DRI_GD_EDRIVE    -46
#define DRI_GD_ENMFIL    -47
#define DRI_GD_ENSAME    -48
#define DRI_GD_ERANGE    -64
#define DRI_GD_EINTRN    -65
#define DRI_GD_EPLFMT    -66
#define DRI_GD_EGSBF     -67

/* GEMDOS Trap #1 opcodes (gemdos.man + Mxalloc + Errata1) */
#define DRI_GD_OP_PTERM0    0x00u
#define DRI_GD_OP_CCONIN    0x01u
#define DRI_GD_OP_CCONOUT   0x02u
#define DRI_GD_OP_DSETDRV   0x0Eu
#define DRI_GD_OP_DGETDRV   0x19u
#define DRI_GD_OP_FSETDTA   0x1Au
#define DRI_GD_OP_SUPER     0x20u
#define DRI_GD_OP_TGETDATE  0x2Au
#define DRI_GD_OP_TSETDATE  0x2Bu
#define DRI_GD_OP_TGETTIME  0x2Cu
#define DRI_GD_OP_TSETTIME  0x2Du
#define DRI_GD_OP_FGETDTA   0x2Fu
#define DRI_GD_OP_SVERSION  0x30u
#define DRI_GD_OP_PTERMRES  0x31u
#define DRI_GD_OP_DFREE     0x36u
#define DRI_GD_OP_DCREATE   0x39u
#define DRI_GD_OP_DDELETE   0x3Au
#define DRI_GD_OP_DSETPATH  0x3Bu
#define DRI_GD_OP_FCREATE   0x3Cu
#define DRI_GD_OP_FOPEN     0x3Du
#define DRI_GD_OP_FCLOSE    0x3Eu
#define DRI_GD_OP_FREAD     0x3Fu
#define DRI_GD_OP_FWRITE    0x40u
#define DRI_GD_OP_FDELETE   0x41u
#define DRI_GD_OP_FSEEK     0x42u
#define DRI_GD_OP_FATTRIB   0x43u
#define DRI_GD_OP_MXALLOC   0x44u
#define DRI_GD_OP_FDUP      0x45u
#define DRI_GD_OP_FFORCE    0x46u
#define DRI_GD_OP_DGETPATH  0x47u
#define DRI_GD_OP_MALLOC    0x48u
#define DRI_GD_OP_MFREE     0x49u
#define DRI_GD_OP_MSHRINK   0x4Au
#define DRI_GD_OP_PEXEC     0x4Bu
#define DRI_GD_OP_PTERM     0x4Cu
#define DRI_GD_OP_FSFIRST   0x4Eu
#define DRI_GD_OP_FSNEXT    0x4Fu
#define DRI_GD_OP_FRENAME   0x56u
#define DRI_GD_OP_FDATIME   0x57u

/* Errata #1 Fcntl constants */
#define DRI_FCNTL_F_SETLKW       0x0007u
#define DRI_FCNTL_SHMGETBLK      0x4E00u
#define DRI_FCNTL_SHMSETBLK      0x4E01u
#define DRI_FCNTL_PTRACESFLAGS   0x5006u
#define DRI_FCNTL_PTRACEGFLAGS   0x5007u
#define DRI_FCNTL_PTRACEGO       0x5008u
#define DRI_FCNTL_PTRACESTEP     0x500Au
#define DRI_FCNTL_PLOADINFO      0x500Cu
#define DRI_FCNTL_PSETFLAGS      0x5404u
#define DRI_FCNTL_PGETFLAGS      0x5405u
#define DRI_FCNTL_TIOCSTOP       0x5409u
#define DRI_FCNTL_TIOCGXKEY      0x540Du
#define DRI_FCNTL_TIOCSXKEY      0x540Eu

/* Pexec modes (0, 3, 4, 5, 6) */
#define DRI_PE_LOADGO     0u
#define DRI_PE_LOAD       3u
#define DRI_PE_GO         4u
#define DRI_PE_BASEPAGE   5u
#define DRI_PE_GO_FREE    6u  /* GEMDOS 0.15 per errata1.txt */

/* Extended logical vectors (Setexc 0x100..0x102) */
#define DRI_VEC_ETV_TIMER  0x100u
#define DRI_VEC_ETV_CRITIC 0x101u
#define DRI_VEC_ETV_TERM   0x102u

/* ARGV 1990 sentinel & limits */
#define DRI_ARGV_SENTINEL       0x7Fu
#define DRI_GEMDOS_MAX_CMDLIN   125u
#define DRI_GEMDOS_MAX_BLOCKS   20u   /* Critical TOS 20-block Malloc fragment limit */
#define DRI_GEMDOS_LOWRAM_FLOOR 4096u /* Guard against TOS ~2KB low-RAM Pexec corruption */
#define DRI_GEMDOS_MAX_PROCS    8u
#define DRI_GEMDOS_MAX_HANDLES  16u
#define DRI_GEMDOS_VBI_SLOTS    8u    /* CodeHeads Commandment I: 8 default VBI slots */

/* DRI 0x601A executable magic & flags */
#define DRI_PRG_MAGIC           0x601Au
#define DRI_PF_FASTLOAD         0x00000001u
#define DRI_PF_TTRAMLOAD        0x00000002u
#define DRI_PF_TTRAMMEM         0x00000004u

/* Exact 256-byte GEMDOS BASEPAGE (pexeccbk.txt Dale Schumacher + Leo de Wit layout) */
typedef struct {
    uint32_t p_lowtpa;        /* 0x00 */
    uint32_t p_hitpa;         /* 0x04 */
    uint32_t p_tbase;         /* 0x08 */
    uint32_t p_tlen;          /* 0x0C */
    uint32_t p_dbase;         /* 0x10 */
    uint32_t p_dlen;          /* 0x14 */
    uint32_t p_bbase;         /* 0x18 */
    uint32_t p_blen;          /* 0x1C */
    uint32_t p_dta;           /* 0x20: init to basepage + 0x80 */
    uint32_t p_parent;        /* 0x24 */
    uint32_t p_reserved;      /* 0x28 */
    uint32_t p_env;           /* 0x2C */
    int8_t   p_uft[6];        /* 0x30..0x35: std handles 0..5 */
    uint8_t  p_undef_36;      /* 0x36 */
    uint8_t  p_curdrv;        /* 0x37: current drive 0..15 */
    uint8_t  p_undef_38[8];   /* 0x38..0x3F */
    uint8_t  p_cwd_handles[16]; /* 0x40..0x4F: per-drive CWD handles */
    uint8_t  p_undef_50[24];  /* 0x50..0x67 */
    uint32_t p_regsave[6];    /* 0x68..0x7F */
    uint8_t  p_cmdlin[128];   /* 0x80..0xFF: Pascal length + up to 125 chars */
} dri_basepage_t;

/* Exact 44-byte GEMDOS DTA (errata1.txt & gemdos.man, wire-aligned zero-pad) */
typedef struct {
    uint8_t  d_reserved[21];
    uint8_t  d_attrib;
    uint16_t d_time;
    uint16_t d_date;
    uint8_t  d_length_be[4];  /* offset 26: big-endian u32 (avoids 4-byte align pad) */
    char     d_fname[14];     /* offset 30..43 */
} dri_dta_t;

/* Exact 9-word BIOS Parameter Block (gemdos.man) */
typedef struct {
    uint16_t recsiz;   /* bytes per sector (512) */
    uint16_t clsiz;    /* sectors per cluster (2) */
    uint16_t clsizb;   /* bytes per cluster (1024) */
    uint16_t rdlen;    /* root dir length in sectors */
    uint16_t fsiz;     /* FAT size in sectors */
    uint16_t fatrec;   /* start sector of 2nd FAT (1st FAT = fatrec - fsiz) */
    uint16_t datrec;   /* start sector of cluster 2 data area */
    uint16_t numcl;    /* total data clusters */
    uint16_t bflags;   /* bit 0: 1=FAT16, 0=FAT12 */
} dri_bpb_t;

/* Parsed DRI 0x601A Executable Header */
typedef struct {
    uint16_t magic;
    uint32_t tlen;
    uint32_t dlen;
    uint32_t blen;
    uint32_t slen;
    uint32_t res1;
    uint32_t prgflags;
    uint16_t absflag;
    uint8_t  sym_format;      /* 0=none, 1=DRI-14B, 2=MWC-l.out */
    uint8_t  pad0;
    uint16_t sym_count;
    uint32_t reloc_offset;    /* file offset of fixup stream */
} dri_prg_hdr_t;

/* Owner-tagged Memory Descriptor (MD.m_own) */
typedef struct {
    uint8_t  active;
    uint8_t  is_ttram;
    uint16_t owner_pid;
    uint32_t base;
    uint32_t size;
} dri_mem_desc_t;

/* Process Slot */
typedef struct {
    uint8_t        active;
    uint8_t        state;      /* 0=free, 1=loaded, 2=running, 3=tsr, 4=exited */
    uint16_t       pid;
    uint16_t       parent_pid;
    uint16_t       exit_code;
    uint32_t       keep_bytes; /* Ptermres */
    uint8_t        dta_collides_cmdlin;
    uint8_t        pad0[3];
    dri_basepage_t bp;
} dri_gemdos_proc_t;

/* CODEHeads 11 Commandments XBRA Compliance Audit Report */
typedef struct {
    uint8_t  xbra_valid;
    uint8_t  no_duplicate_id;
    uint8_t  no_self_loop;
    uint8_t  trap13_guards_trap2;
    uint8_t  vbi_slots_used;
    uint8_t  longframe_mode;   /* 0=68000 (6B frame), 1=68010+ (8B frame) */
    uint16_t violations;
} dri_cmdments_report_t;

/* Master Zero-Heap GEMDOS Context */
typedef struct {
    uint32_t          tpa_total;
    uint32_t          tpa_cursor;
    uint32_t          sversion;    /* byte-reversed: 0x1300 = GEMDOS 0.19 */
    uint16_t          cur_pid;
    uint16_t          cur_drv;
    uint32_t          drv_mask;
    uint16_t          dos_date;
    uint16_t          dos_time;
    uint32_t          etv_timer;
    uint32_t          etv_critic;
    uint32_t          etv_term;
    uint32_t          shell_p;     /* _shell_p ($4F6) */
    uint32_t          sysbase;     /* _sysbase ($4F2) */
    uint16_t          longframe;   /* _longframe ($59E) */
    uint8_t           strict_20block_limit;
    uint8_t           pad0;
    uint32_t          vbi_queue[DRI_GEMDOS_VBI_SLOTS];
    dri_mem_desc_t    blocks[DRI_GEMDOS_MAX_BLOCKS];
    dri_gemdos_proc_t procs[DRI_GEMDOS_MAX_PROCS];
    int16_t           handle_map[DRI_GEMDOS_MAX_HANDLES]; /* >0 open, -1 closed */
    uint8_t           handle_open[DRI_GEMDOS_MAX_HANDLES];

    /* Constitutional invariants */
    uint8_t           advisory_only;
    uint8_t           clinical_action_authorized;
    uint8_t           cure_claim;
    uint8_t           wet_lab_validation_required;
    uint8_t           sentience_claimed;
    uint8_t           zoe_clone_claimed;
    uint8_t           l5_agi_qualified;
    uint8_t           pad1;
} dri_gemdos_ctx_t;

size_t   dri_gemdos_ctx_size(void);
int32_t  dri_gemdos_init(dri_gemdos_ctx_t *ctx, uint32_t tpa_bytes);

/* Memory allocator with 20-block TOS fragment cap + owner-tagged Mfree/Mshrink */
int32_t  dri_gemdos_malloc(dri_gemdos_ctx_t *ctx, uint16_t owner_pid, int32_t amount,
                           uint32_t *out_addr);
int32_t  dri_gemdos_mfree(dri_gemdos_ctx_t *ctx, uint32_t addr);
int32_t  dri_gemdos_mshrink(dri_gemdos_ctx_t *ctx, uint16_t zero_pad, uint32_t addr, uint32_t new_size);
uint32_t dri_gemdos_free_bytes(const dri_gemdos_ctx_t *ctx);
uint32_t dri_gemdos_owner_block_count(const dri_gemdos_ctx_t *ctx, uint16_t owner_pid);

/* File handle Fdup/Fforce redirection */
int32_t  dri_gemdos_fdup(dri_gemdos_ctx_t *ctx, int16_t stdh, int16_t *out_nonstd);
int32_t  dri_gemdos_fforce(dri_gemdos_ctx_t *ctx, int16_t stdh, int16_t nonstdh);

/* Pexec modes 0, 3, 4, 5, 6 + Leo de Wit preload + Pterm/Ptermres */
int32_t  dri_gemdos_pexec(dri_gemdos_ctx_t *ctx, uint16_t mode,
                          const char *path, const uint8_t *cmdlin, const uint8_t *env,
                          uint16_t existing_pid, uint16_t *out_pid);
int32_t  dri_gemdos_pterm(dri_gemdos_ctx_t *ctx, uint16_t pid, uint16_t exit_code);
int32_t  dri_gemdos_ptermres(dri_gemdos_ctx_t *ctx, uint16_t pid, uint32_t keep_bytes, uint16_t exit_code);

/* ARGV 1990 extended argument handshake (0x7F sentinel + ARGV= env) */
int32_t  dri_argv_pack(const char *child_name, const char *const *argv, uint16_t argc,
                       const char *const *base_env, uint16_t env_count,
                       uint8_t out_tail[128], uint8_t *out_env, uint32_t env_cap,
                       uint32_t *out_env_len);
int32_t  dri_argv_parse(const uint8_t tail[128], uint8_t *env_buf, uint32_t env_len,
                        uint32_t dta_addr, uint32_t basepage_addr,
                        uint32_t out_arg_offsets[], uint16_t max_args,
                        uint16_t *out_argc, uint8_t *out_used_argv, uint8_t *out_dta_hazard);

/* DRI 0x601A Executable Header & Relocation Fixup Engine (+ MWC l.out detection) */
int32_t  dri_prg_parse_header(const uint8_t *img, uint32_t img_len, dri_prg_hdr_t *out_hdr);
int32_t  dri_prg_relocate(const uint8_t *img, uint32_t img_len, uint32_t text_base,
                          uint8_t *out_seg, uint32_t seg_cap, uint32_t *out_fixup_count);

/* BPB & FAT12/FAT16 LSN math (gemdos.man Appendix) */
uint32_t dri_bpb_cluster_to_lsn(const dri_bpb_t *bpb, uint16_t cluster);
uint16_t dri_bpb_first_fat_sector(const dri_bpb_t *bpb);
uint16_t dri_bpb_root_dir_sector(const dri_bpb_t *bpb);
int32_t  dri_fat_is_eof(uint16_t entry, uint8_t is_fat16);

/* CODEHeads 11 Commandments: VBI 8-slot queue & XBRA/Trap#2 audit */
int32_t  dri_vbi_install(dri_gemdos_ctx_t *ctx, uint32_t handler_addr, uint8_t *out_slot);
int32_t  dri_vbi_remove(dri_gemdos_ctx_t *ctx, uint32_t handler_addr);
int32_t  dri_cmdments_audit(const dri_gemdos_ctx_t *ctx, const uint32_t *xbra_ids, uint16_t xbra_count,
                            uint32_t trap13_target, uint32_t os_beg, uint32_t os_end,
                            dri_cmdments_report_t *out_rep);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_GEMDOS_EXEC_H */
