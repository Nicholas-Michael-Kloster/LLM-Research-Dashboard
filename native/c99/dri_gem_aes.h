#ifndef ZOE_DRI_GEM_AES_H
#define ZOE_DRI_GEM_AES_H

/*
 * Zero-Heap Freestanding C99 Digital Research GEM AES Window, Object, & Event Kernel
 * Grounded in Balma & Fitler (1986), "Programmer's Guide to GEM" (Ch 2, 4, 5, 6, App B/C/G).
 *
 * Features (zero malloc, zero stdio, zero libm, zero FPU/SSE required in Ring 0):
 *   - Flat 24-byte OBJECT[] sibling-child ring (ob_next/ob_head/ob_tail, NIL=-1)
 *     supporting ROM/rodata .RSH static const trees, high-byte extended OB_TYPE,
 *     OB_FLAGS (SELECTABLE..INDIRECT), OB_STATE (NORMAL..SHADOWED), rsrc_obfix,
 *     objc_offset, objc_find, objc_change, and TEDINFO input-mask validation.
 *   - G_USERDEF (APPLBLK/PARMBLK) custom draw callbacks with strict non-reentrancy
 *     firewall (VDI-only inside dr_code; nested AES calls rejected with ERR_REENTRANT).
 *   - Zero-backing-store overlapping Window Manager with exact ORECT visible-rectangle
 *     subtraction (WF_FIRSTXYWH=11 / WF_NEXTXYWH=12) and wind_calc (WC_BORDER/WC_WORK).
 *   - Balanced crash-safe wind_update (END_UPDATE/BEG_UPDATE/END_MCTRL/BEG_MCTRL)
 *     with dri_aes_abort_app() auto-releasing orphaned locks to prevent SM deadlocks.
 *   - Unified 6-flag evnt_multi multiplexer (MU_KEYBD | MU_BUTTON | MU_M1 | MU_M2 |
 *     MU_MESAG | MU_TIMER) with dual mouse-rectangle hysteresis and evnt_timer(0) yield.
 *   - Full appl_find + 16-byte + Word-2 overflow appl_write / appl_read IPC pipes.
 *   - 6-byte deterministic event tape (appl_trecord / appl_tplay) for zero-flakiness replay.
 *   - Miller-bounded declarative form_alert parser ([icon 0..3][<=5x40c][<=3 btns]).
 *
 * Constitutional Invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_gem_vdi.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_AES_OK              0
#define DRI_AES_ERR_INVAL      -1
#define DRI_AES_ERR_FULL       -2
#define DRI_AES_ERR_NOTFOUND   -3
#define DRI_AES_ERR_REENTRANT  -4
#define DRI_AES_ERR_LOCKED     -5

#define DRI_AES_NIL            (-1)
#define DRI_AES_MAX_OBJS        256u
#define DRI_AES_MAX_WINS        16u
#define DRI_AES_MAX_ORECTS      128u
#define DRI_AES_MAX_APPS        8u
#define DRI_AES_PIPE_BYTES      256u
#define DRI_AES_KEYQ_MAX        32u
#define DRI_AES_TAPE_MAX        256u

/* Standard AES Object Types (low byte; high byte 0xFF00 = app extended sub-op) */
#define DRI_G_BOX               20u
#define DRI_G_TEXT              21u
#define DRI_G_BOXTEXT           22u
#define DRI_G_IMAGE             23u
#define DRI_G_USERDEF           24u
#define DRI_G_IBOX              25u
#define DRI_G_BUTTON            26u
#define DRI_G_BOXCHAR           27u
#define DRI_G_STRING            28u
#define DRI_G_FTEXT             29u
#define DRI_G_FBOXTEXT          30u
#define DRI_G_ICON              31u
#define DRI_G_TITLE             32u

/* Standard AES OB_FLAGS */
#define DRI_OF_NONE             0x0000u
#define DRI_OF_SELECTABLE       0x0001u
#define DRI_OF_DEFAULT          0x0002u
#define DRI_OF_EXIT             0x0004u
#define DRI_OF_EDITABLE         0x0008u
#define DRI_OF_RBUTTON          0x0010u
#define DRI_OF_LASTOB           0x0020u
#define DRI_OF_TOUCHEXIT        0x0040u
#define DRI_OF_HIDETREE         0x0080u
#define DRI_OF_INDIRECT         0x0100u

/* Standard AES OB_STATE */
#define DRI_OS_NORMAL           0x0000u
#define DRI_OS_SELECTED         0x0001u
#define DRI_OS_CROSSED          0x0002u
#define DRI_OS_CHECKED          0x0004u
#define DRI_OS_DISABLED         0x0008u
#define DRI_OS_OUTLINED         0x0010u
#define DRI_OS_SHADOWED         0x0020u

/* wind_update codes */
#define DRI_END_UPDATE          0
#define DRI_BEG_UPDATE          1
#define DRI_END_MCTRL           2
#define DRI_BEG_MCTRL           3

/* wind_get / wind_set / wind_calc modes */
#define DRI_WF_WORKXYWH         4
#define DRI_WF_CURRXYWH         5
#define DRI_WF_TOP              10
#define DRI_WF_FIRSTXYWH        11
#define DRI_WF_NEXTXYWH         12
#define DRI_WC_BORDER           0
#define DRI_WC_WORK             1

/* evnt_multi flags (Balma & Fitler Table 2.1) */
#define DRI_MU_KEYBD            0x0001u
#define DRI_MU_BUTTON           0x0002u
#define DRI_MU_M1               0x0004u
#define DRI_MU_M2               0x0008u
#define DRI_MU_MESAG            0x0010u
#define DRI_MU_TIMER            0x0020u

/* Standard 16-byte AES Message Types */
#define DRI_MN_SELECTED         10
#define DRI_WM_REDRAW           20
#define DRI_WM_TOPPED           21
#define DRI_WM_CLOSED           22
#define DRI_WM_FULLED           23
#define DRI_WM_ARROWED          24
#define DRI_WM_HSLID            25
#define DRI_WM_VSLID            26
#define DRI_WM_SIZED            27
#define DRI_WM_MOVED            28
#define DRI_AC_OPEN             30
#define DRI_AC_CLOSE            31

/* 6-byte appl_trecord / appl_tplay Event Types (Ch 2 p. 110) */
#define DRI_TAPE_TIMER          0u
#define DRI_TAPE_BUTTON         1u
#define DRI_TAPE_MOUSE          2u
#define DRI_TAPE_KEY            3u

/* Exact 24-byte GEM AES OBJECT struct (Balma & Fitler App D OBDEFS.H) */
typedef struct {
    int16_t  ob_next;
    int16_t  ob_head;
    int16_t  ob_tail;
    uint16_t ob_type;    /* low byte = G_* (20..32), high byte = app ext_type */
    uint16_t ob_flags;
    uint16_t ob_state;
    uint32_t ob_spec;    /* 32-bit spec/index/handle */
    int16_t  ob_x;
    int16_t  ob_y;
    int16_t  ob_width;
    int16_t  ob_height;
} dri_gem_obj_t;

/* G_USERDEF callback parameter block (PARMBLK) */
typedef struct {
    const dri_gem_obj_t *pb_tree;
    int16_t              pb_obj;
    uint16_t             pb_prevstate;
    uint16_t             pb_currstate;
    dri_grect_t          pb_rect;
    dri_grect_t          pb_clip;
    uintptr_t            pb_parm;
} dri_aes_parmblk_t;

typedef uint16_t (*dri_aes_userdef_fn)(const dri_aes_parmblk_t *pb, dri_vdi_ctx_t *vdi, int32_t vwk);

typedef struct {
    dri_aes_userdef_fn ub_code;
    uintptr_t          ub_parm;
} dri_aes_userblk_t;

/* Window Descriptor (zero backing store; Z-order driven ORECT subtraction) */
typedef struct {
    uint8_t     allocated;
    uint8_t     open;
    int16_t     owner_ap_id;
    uint16_t    kind;
    int16_t     z_order;       /* higher = closer to top */
    dri_grect_t curr;          /* outer border rectangle */
    dri_grect_t work;          /* inner client work rectangle */
    dri_grect_t full;          /* maximized geometry */
    uint16_t    hslide;        /* 0..1000 */
    uint16_t    vslide;        /* 0..1000 */
    uint16_t    hslsiz;        /* 0..1000 */
    uint16_t    vslsiz;        /* 0..1000 */
    char        title[32];
} dri_aes_win_t;

/* Per-application IPC pipe (16-byte + Word-2 overflow byte stream) */
typedef struct {
    uint8_t  active;
    char     name[9];          /* 8-char GEM appl_find name + NUL */
    uint16_t head;
    uint16_t tail;
    uint16_t count;
    uint8_t  pipe[DRI_AES_PIPE_BYTES];
} dri_aes_app_t;

/* Exact 6-byte packed appl_trecord / appl_tplay event record */
typedef struct {
    uint16_t ev_type;          /* DRI_TAPE_TIMER..DRI_TAPE_KEY */
    uint32_t ev_data;          /* ticks / button / (x<<16|y) / keycode */
} dri_aes_tape_ev_t;

/* evnt_multi request & output structures */
typedef struct {
    uint16_t    flags;
    uint16_t    bclicks;
    uint16_t    bmask;
    uint16_t    bstate;
    uint8_t     m1_exit;       /* 0 = fire on enter, 1 = fire on exit */
    dri_grect_t m1_rect;
    uint8_t     m2_exit;
    dri_grect_t m2_rect;
    uint32_t    timer_ms;
} dri_evnt_req_t;

typedef struct {
    uint16_t which;
    int16_t  mx;
    int16_t  my;
    uint16_t mbutton;
    uint16_t kstate;
    uint16_t kreturn;
    uint16_t breturn;
    int16_t  msg[8];
} dri_evnt_out_t;

/* Miller-bounded declarative form_alert parsed result */
typedef struct {
    uint8_t icon_id;           /* 0=none, 1=NOTE, 2=WAIT, 3=STOP */
    uint8_t line_count;        /* 1..5 */
    uint8_t button_count;      /* 1..3 */
    uint8_t default_button;    /* 1..button_count */
    char    lines[5][41];      /* <= 40 chars + NUL each */
    char    buttons[3][21];    /* <= 20 chars + NUL each */
} dri_form_alert_t;

/* Master Zero-Heap AES Kernel Context */
typedef struct {
    dri_grect_t        desktop;
    int16_t            char_w;
    int16_t            char_h;
    int16_t            box_w;
    int16_t            box_h;

    /* Object tree pool + G_USERDEF registry */
    dri_gem_obj_t      objs[DRI_AES_MAX_OBJS];
    uint16_t           obj_count;
    dri_aes_userblk_t  userblks[16];
    uint8_t            in_userdef;       /* reentrancy firewall flag */
    uint8_t            pad0[3];

    /* Window table + disjoint ORECT walk scratchpad */
    dri_aes_win_t      wins[DRI_AES_MAX_WINS];
    int16_t            top_whandle;
    int16_t            next_z;
    dri_grect_t        orects[DRI_AES_MAX_ORECTS];
    uint16_t           orect_count;
    uint16_t           orect_cursor;
    int16_t            orect_whandle;

    /* Balanced wind_update screen & mouse locks */
    int16_t            update_owner;
    uint16_t           update_depth;
    int16_t            mctrl_owner;
    uint16_t           mctrl_depth;
    uint32_t           orphaned_locks_recovered;

    /* Multi-app IPC registry */
    dri_aes_app_t      apps[DRI_AES_MAX_APPS];

    /* Live input & clock state for evnt_multi */
    int16_t            mouse_x;
    int16_t            mouse_y;
    uint16_t           mouse_btn;
    uint16_t           kbd_state;
    uint16_t           keyq[DRI_AES_KEYQ_MAX];
    uint16_t           keyq_head;
    uint16_t           keyq_tail;
    uint16_t           keyq_count;
    uint32_t           now_ms;
    uint32_t           yield_count;

    /* Deterministic 6-byte replay tape (appl_trecord / appl_tplay) */
    dri_aes_tape_ev_t  tape[DRI_AES_TAPE_MAX];
    uint16_t           tape_count;
    uint16_t           tape_play_idx;
    uint8_t            tape_recording;
    uint8_t            pad1[3];

    /* Constitutional invariants */
    uint8_t            advisory_only;
    uint8_t            clinical_action_authorized;
    uint8_t            cure_claim;
    uint8_t            wet_lab_validation_required;
    uint8_t            sentience_claimed;
    uint8_t            zoe_clone_claimed;
    uint8_t            l5_agi_qualified;
    uint8_t            pad2;
} dri_aes_ctx_t;

/* --- Initialization & Application Registry --- */
int32_t  dri_aes_init(dri_aes_ctx_t *ctx, int16_t desk_w, int16_t desk_h, int16_t char_w, int16_t char_h);
int32_t  dri_aes_appl_init(dri_aes_ctx_t *ctx, const char *name8, int16_t *out_ap_id);
int32_t  dri_aes_appl_exit(dri_aes_ctx_t *ctx, int16_t ap_id);
int32_t  dri_aes_appl_find(const dri_aes_ctx_t *ctx, const char *name8);
int32_t  dri_aes_abort_app(dri_aes_ctx_t *ctx, int16_t ap_id);

/* --- 16-Byte + Word-2 Overflow IPC Pipes --- */
int32_t  dri_aes_appl_write(dri_aes_ctx_t *ctx, int16_t dst_ap_id, uint16_t len, const void *buf);
int32_t  dri_aes_appl_read(dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t len, void *buf);

/* --- Flat 24-Byte OBJECT[] Tree, rsrc_obfix, G_USERDEF, & TEDINFO --- */
int32_t  dri_aes_obj_reset(dri_aes_ctx_t *ctx);
int32_t  dri_aes_obj_load_rsh(dri_aes_ctx_t *ctx, const dri_gem_obj_t *rsh_objs, uint16_t count);
int32_t  dri_aes_obj_alloc(dri_aes_ctx_t *ctx, uint16_t ob_type, uint16_t ob_flags, uint16_t ob_state,
                           uint32_t ob_spec, int16_t x, int16_t y, int16_t w, int16_t h, int16_t *out_idx);
int32_t  dri_aes_objc_add(dri_aes_ctx_t *ctx, int16_t parent, int16_t child);
int32_t  dri_aes_objc_parent(const dri_aes_ctx_t *ctx, int16_t obj);
int32_t  dri_aes_objc_offset(const dri_aes_ctx_t *ctx, int16_t obj, int16_t *out_x, int16_t *out_y);
int32_t  dri_aes_objc_find(const dri_aes_ctx_t *ctx, int16_t start_obj, int16_t depth, int16_t mx, int16_t my);
int32_t  dri_aes_objc_change(dri_aes_ctx_t *ctx, int16_t obj, uint16_t new_state);
int32_t  dri_aes_rsrc_obfix(dri_aes_ctx_t *ctx, int16_t obj);
int32_t  dri_aes_register_userdef(dri_aes_ctx_t *ctx, uint8_t slot, dri_aes_userdef_fn fn, uintptr_t parm);
int32_t  dri_aes_objc_draw(dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                           int16_t start_obj, int16_t depth, const dri_grect_t *clip);
int32_t  dri_aes_ted_validate_char(char mask_ch, char input_ch);

/* --- Balanced Screen/Mouse Mutex & Overlapping Window ORECT Subtracter --- */
int32_t  dri_aes_wind_update(dri_aes_ctx_t *ctx, int16_t ap_id, int32_t code);
int32_t  dri_aes_wind_calc(int32_t wc_type, uint16_t kind, const dri_grect_t *in_r, dri_grect_t *out_r);
int32_t  dri_aes_wind_create(dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t kind, const dri_grect_t *full_r, int16_t *out_wh);
int32_t  dri_aes_wind_open(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *curr_r);
int32_t  dri_aes_wind_close(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_delete(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_top(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_first_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box);
int32_t  dri_aes_wind_next_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box);

/* --- Unified 6-Flag evnt_multi & 6-Byte Deterministic Replay Tape --- */
void     dri_aes_inject_mouse(dri_aes_ctx_t *ctx, int16_t x, int16_t y, uint16_t btn);
int32_t  dri_aes_inject_key(dri_aes_ctx_t *ctx, uint16_t keycode, uint16_t kstate);
void     dri_aes_advance_clock(dri_aes_ctx_t *ctx, uint32_t delta_ms);
int32_t  dri_aes_evnt_multi(dri_aes_ctx_t *ctx, int16_t ap_id, const dri_evnt_req_t *req, dri_evnt_out_t *out);
void     dri_aes_trecord_start(dri_aes_ctx_t *ctx);
void     dri_aes_trecord_stop(dri_aes_ctx_t *ctx);
int32_t  dri_aes_tplay_step(dri_aes_ctx_t *ctx);

/* --- Bounded Declarative form_alert Grammar --- */
int32_t  dri_aes_parse_form_alert(int32_t def_button, const char *spec, dri_form_alert_t *out);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_GEM_AES_H */
