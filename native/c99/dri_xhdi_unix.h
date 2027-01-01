#ifndef ZOE_DRI_XHDI_UNIX_H
#define ZOE_DRI_XHDI_UNIX_H

/*
 * Zero-Heap Freestanding C99 XHDI 1.10, UNIXMODE & DESKTOP.INF Kernel
 * Grounded in:
 *   - xhdi_110/ (xhdispec.eng, xhdispec.txt German opcode 9, xhdi.h, xhdi.c; May 1993)
 *   - unixmode/unixmode.doc (Feb 24, 1994)
 *   - dsktpinf/desktop.doc & dsktpinf/more.dsk (Jan 1991)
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

/* XHDI 1.10 Cookie, Magic & Version */
#define DRI_XHDI_COOKIE_ID       0x58484449u /* 'XHDI' */
#define DRI_XHDI_MAGIC           0x27011992u /* offset -4 before handler */
#define DRI_XHDI_VERSION_110     0x0110u

/* XHDI 1.10 Opcodes (all 15 opcodes 0..14) */
#define DRI_XH_GET_VERSION       0u
#define DRI_XH_INQ_TARGET        1u
#define DRI_XH_RESERVE           2u
#define DRI_XH_LOCK              3u
#define DRI_XH_STOP              4u
#define DRI_XH_EJECT             5u
#define DRI_XH_DRV_MAP           6u
#define DRI_XH_INQ_DEV           7u
#define DRI_XH_INQ_DRIVER        8u
#define DRI_XH_NEW_COOKIE        9u   /* German-only xhdispec.txt tail-chain */
#define DRI_XH_READ_WRITE        10u
#define DRI_XH_INQ_TARGET2       11u
#define DRI_XH_INQ_DEV2          12u
#define DRI_XH_DRIVER_SPECIAL    13u
#define DRI_XH_GET_CAPACITY      14u

/* XHDI Device Flags */
#define DRI_XH_TARGET_STOPPABLE  0x00000001u
#define DRI_XH_TARGET_REMOVABLE  0x00000002u
#define DRI_XH_TARGET_LOCKABLE   0x00000004u
#define DRI_XH_TARGET_EJECTABLE  0x00000008u
#define DRI_XH_TARGET_RESERVED   0x80000000u

/* Error codes (TOS + SCSI -200..-455 + IDE -456..-711) */
#define DRI_XH_OK                0
#define DRI_XH_ERROR            -1
#define DRI_XH_EDRVNR           -2
#define DRI_XH_EUNDEV          -15
#define DRI_XH_EINVFN          -32
#define DRI_XH_EACCDN          -36
#define DRI_XH_EDRIVE          -46

#define DRI_XH_MAX_TARGETS       8u
#define DRI_XH_MAX_DEVS          16u
#define DRI_XH_MAX_CHAIN         4u

/* UNIXMODE flag bits */
#define DRI_UM_SLASH             0x0001u  /* '/' */
#define DRI_UM_DOTMAP            0x0002u  /* '.<c>' */
#define DRI_UM_DEVDIR            0x0004u  /* 'd' */
#define DRI_UM_ROOTDRV           0x0008u  /* 'r<c>' */
#define DRI_UM_SYMLINKS          0x0010u  /* 'L' */
#define DRI_UM_AUTOALIAS         0x0020u  /* 'A' */
#define DRI_UM_HIDE_DIR          0x0040u  /* 'H' */
#define DRI_UM_CASE_SENS         0x0080u  /* 'c' */
#define DRI_UM_UNLIMITED         0x0100u  /* 'u' */
#define DRI_UM_BINARY            0x0200u  /* 'b' */
#define DRI_UM_EXEC_SNIFF        0x0400u  /* 'x' */

#define DRI_UM_MAX_LINKS         16u

/* DESKTOP.INF limits */
#define DRI_DINF_MAX_WINS        8u
#define DRI_DINF_MAX_RULES       32u

typedef struct {
    uint8_t  active;
    uint8_t  reserved;
    uint8_t  locked;
    uint8_t  stopped;
    uint16_t major;
    uint16_t minor;
    uint16_t reserve_key;
    uint16_t pad0;
    uint32_t blocksize;
    uint32_t blocks;
    uint32_t device_flags;
    char     product_name[41];
} dri_xhdi_target_t;

typedef struct {
    uint8_t  active;
    uint8_t  inaccessible;
    uint16_t bios_dev;
    uint16_t major;
    uint16_t minor;
    uint32_t start_sector;
    uint32_t blocks;
    uint16_t recsiz;
    uint16_t clsiz;
    char     partid[4]; /* GEM, BGM, RAW, MAC, MIX, SWP, UNX */
} dri_xhdi_dev_t;

typedef struct {
    uint32_t          magic_prefix;     /* MUST equal 0x27011992u */
    uint16_t          version;          /* 0x0110 */
    uint16_t          ahdi_version;     /* 0x0400 */
    uint16_t          max_ipl;          /* 5 */
    uint16_t          next_key;
    char              driver_name[17];
    char              driver_ver[7];
    char              company[17];
    uint32_t          chained_cookies[DRI_XH_MAX_CHAIN];
    uint8_t           chain_count;
    uint8_t           pad0[3];
    dri_xhdi_target_t targets[DRI_XH_MAX_TARGETS];
    dri_xhdi_dev_t    devs[DRI_XH_MAX_DEVS];
    uint32_t          rw_reads;
    uint32_t          rw_writes;

    /* Constitutional invariants */
    uint8_t           advisory_only;
    uint8_t           clinical_action_authorized;
    uint8_t           cure_claim;
    uint8_t           wet_lab_validation_required;
    uint8_t           sentience_claimed;
    uint8_t           zoe_clone_claimed;
    uint8_t           l5_agi_qualified;
    uint8_t           pad1;
} dri_xhdi_ctx_t;

/* UNIXMODE configuration & .dir symlink table */
typedef struct {
    char    user_name[32];
    char    dest_path[64];
    uint8_t is_auto; /* 'A' flag in .dir */
    uint8_t active;
} dri_um_link_t;

typedef struct {
    uint16_t      flags;
    char          dot_char;
    char          root_drive;
    dri_um_link_t links[DRI_UM_MAX_LINKS];
    uint8_t       link_count;
    uint8_t       pad0[3];
} dri_unixmode_t;

/* DESKTOP.INF parsed state (TOS 1.x desktop.doc + more.dsk) */
typedef struct {
    uint8_t hs, vs, x, y, w, h, open_flag;
    char    path[64];
} dri_dinf_win_t;

typedef struct {
    char    tag;        /* F, D, G, P */
    uint8_t icon1;
    uint8_t icon2;
    char    app[48];
    char    mask[24];
} dri_dinf_rule_t;

typedef struct {
    uint8_t         pref_byte;
    uint8_t         res_byte;
    uint8_t         text_view;
    uint8_t         sort_mode;
    uint8_t         confirm_delete;
    uint8_t         confirm_copy;
    uint8_t         dclick_rate;
    uint8_t         mouse_disabled_hazard; /* dclick 5..7 trap! */
    int16_t         active_win_index;      /* bottom-most open #W */
    uint16_t        win_count;
    uint16_t        rule_count;
    dri_dinf_win_t  wins[DRI_DINF_MAX_WINS];
    dri_dinf_rule_t rules[DRI_DINF_MAX_RULES];
} dri_dinf_t;

/* --- XHDI 1.10 APIs --- */
size_t   dri_xhdi_ctx_size(void);
int32_t  dri_xhdi_init(dri_xhdi_ctx_t *ctx);
int32_t  dri_xhdi_add_target(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                             uint32_t blocksize, uint32_t blocks, uint32_t flags,
                             const char *product_name);
int32_t  dri_xhdi_add_dev(dri_xhdi_ctx_t *ctx, uint16_t bios_dev, uint16_t major, uint16_t minor,
                          uint32_t start_sector, uint32_t blocks, const char partid[4]);
uint16_t dri_xhdi_get_version(const dri_xhdi_ctx_t *ctx);
uint32_t dri_xhdi_drv_map(const dri_xhdi_ctx_t *ctx);
int32_t  dri_xhdi_inq_target2(const dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                              uint32_t *out_blocksize, uint32_t *out_flags,
                              char *out_product, uint16_t str_len);
int32_t  dri_xhdi_reserve(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                          uint16_t do_reserve, uint16_t key);
int32_t  dri_xhdi_lock(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                       uint16_t do_lock, uint16_t key);
int32_t  dri_xhdi_stop(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                       uint16_t do_stop, uint16_t key);
int32_t  dri_xhdi_eject(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                        uint16_t do_eject, uint16_t key);
int32_t  dri_xhdi_inq_dev2(const dri_xhdi_ctx_t *ctx, uint16_t bios_dev,
                           uint16_t *out_major, uint16_t *out_minor,
                           uint32_t *out_start, uint32_t *out_blocks, char out_partid[4]);
int32_t  dri_xhdi_new_cookie(dri_xhdi_ctx_t *ctx, uint32_t new_cookie);
int32_t  dri_xhdi_read_write(dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                             uint16_t rwflag, uint32_t recno, uint16_t count);
int32_t  dri_xhdi_get_capacity(const dri_xhdi_ctx_t *ctx, uint16_t major, uint16_t minor,
                               uint32_t *out_blocks, uint32_t *out_blocksize);
int32_t  dri_xhdi_make_name(uint16_t major, uint16_t minor, uint32_t start_sector,
                            char *out_name, size_t cap);
int32_t  dri_xhdi_map_ide_error(uint8_t ide_err_reg);

/* --- UNIXMODE APIs --- */
int32_t  dri_unixmode_parse_env(dri_unixmode_t *um, const char *env_val);
int32_t  dri_unixmode_add_dir_entry(dri_unixmode_t *um, const char *line);
int32_t  dri_unixmode_to_gemdos(const dri_unixmode_t *um, const char *unix_path,
                                char *out_gemdos, size_t cap);

/* --- DESKTOP.INF APIs --- */
int32_t  dri_dinf_parse(dri_dinf_t *dinf, const char *text, size_t len);
int32_t  dri_dinf_match_file(const dri_dinf_t *dinf, const char *filename,
                             int16_t *out_rule_idx, char *out_app, size_t app_cap);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_XHDI_UNIX_H */
