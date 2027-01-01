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
#define DRI_AES_MAX_INDIRECT    32u
#define DRI_AES_MAX_TEDS        16u
#define DRI_AES_MAX_CICONS      8u
#define DRI_AES_MAX_SUBMENUS    16u
#define DRI_AES_MAX_ACC_SLOTS   6u
#define DRI_AES_MAX_XBRA_HOOKS  16u
#define DRI_AES_MAX_XBRA_VECS   8u
#define DRI_AES_MAX_COOKIES     32u

/* Special non-blocking appl_read app ID (AES 4.0 / MagiC APR_NOWAIT) */
#define DRI_APR_NOWAIT          (-1)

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
#define DRI_G_CICON             33u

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

/* objc_edit modes */
#define DRI_ED_START            0
#define DRI_ED_INIT             1
#define DRI_ED_CHAR             2
#define DRI_ED_END              3

/* wind_update codes (+ AES 4.0 / MagiC 0x0100 non-blocking try-lock) */
#define DRI_END_UPDATE          0
#define DRI_BEG_UPDATE          1
#define DRI_END_MCTRL           2
#define DRI_BEG_MCTRL           3
#define DRI_WIND_UPDATE_NOBLOCK 0x0100
#define DRI_BEG_UPDATE_TRY      (DRI_BEG_UPDATE | DRI_WIND_UPDATE_NOBLOCK) /* 257 */
#define DRI_BEG_MCTRL_TRY       (DRI_BEG_MCTRL  | DRI_WIND_UPDATE_NOBLOCK) /* 259 */

/* AES 4.0 / MagiC graf_mouse ownership modes */
#define DRI_M_OFF               256
#define DRI_M_ON                257
#define DRI_M_SAVE              258
#define DRI_M_RESTORE           259
#define DRI_M_LAST              260
#define DRI_M_FORCE             0x8000

/* wind_get / wind_set / wind_calc modes (+ AES 4.0 / MagiC extensions) */
#define DRI_WF_WORKXYWH         4
#define DRI_WF_CURRXYWH         5
#define DRI_WF_PREVXYWH         6
#define DRI_WF_FULLXYWH         7
#define DRI_WF_HSLIDE           8
#define DRI_WF_VSLIDE           9
#define DRI_WF_TOP              10
#define DRI_WF_FIRSTXYWH        11
#define DRI_WF_NEXTXYWH         12
#define DRI_WF_NEWDESK          14
#define DRI_WF_HSLSIZE          15
#define DRI_WF_VSLSIZE          16
#define DRI_WF_SCREEN           17
#define DRI_WF_COLOR            18
#define DRI_WF_DCOLOR           19
#define DRI_WF_OWNER            20
#define DRI_WF_BEVENT           24
#define DRI_WF_BOTTOM           25
#define DRI_WF_ICONIFY          26
#define DRI_WF_UNICONIFY        27
#define DRI_WF_UNICONIFYXYWH    28
#define DRI_WF_TOOLBAR          30
#define DRI_WF_SHADE            22365
#define DRI_WC_BORDER           0
#define DRI_WC_WORK             1

/* Canonical GEM AES Window Element Kind Bitmask (Balma & Fitler Table 2.2 + AES 4.1) */
#define DRI_WK_NAME             0x0001u /* Title bar (18px) */
#define DRI_WK_CLOSER           0x0002u /* Top-left close box */
#define DRI_WK_FULLER           0x0004u /* Top-right full/restore box */
#define DRI_WK_MOVER            0x0008u /* Title bar drag move */
#define DRI_WK_INFO             0x0010u /* Sub-title info line (16px) */
#define DRI_WK_HSLIDE           0x0020u /* Bottom horizontal scroll bar (14px) */
#define DRI_WK_VSLIDE           0x0040u /* Right vertical scroll bar (14px) */
#define DRI_WK_SIZER            0x0080u /* Bottom-right resize box */
#define DRI_WK_UPARROW          0x0100u
#define DRI_WK_DNARROW          0x0200u
#define DRI_WK_LFARROW          0x0400u
#define DRI_WK_RTARROW          0x0800u
#define DRI_WK_SMALLER          0x4000u /* AES 4.1 iconifier gadget */
#define DRI_WK_ALL              0x0FFFu

/* Interactive Window Chrome Hit-Test Part Codes */
#define DRI_WHIT_NONE           0
#define DRI_WHIT_WORK           1
#define DRI_WHIT_TITLE          2
#define DRI_WHIT_CLOSER         3
#define DRI_WHIT_FULLER         4
#define DRI_WHIT_INFO           5
#define DRI_WHIT_SIZER          6
#define DRI_WHIT_UPARROW        7
#define DRI_WHIT_DNARROW        8
#define DRI_WHIT_VSLIDE         9
#define DRI_WHIT_LFARROW        10
#define DRI_WHIT_RTARROW        11
#define DRI_WHIT_HSLIDE         12
#define DRI_WHIT_BORDER         13
#define DRI_WHIT_SMALLER        14
#define DRI_WHIT_TOOLBAR        15

/* evnt_multi flags (Balma & Fitler Table 2.1 + AES 4.0 negated button OR) */
#define DRI_MU_KEYBD            0x0001u
#define DRI_MU_BUTTON           0x0002u
#define DRI_MU_M1               0x0004u
#define DRI_MU_M2               0x0008u
#define DRI_MU_MESAG            0x0010u
#define DRI_MU_TIMER            0x0020u
#define DRI_EVNT_BCLICK_NEGATE  0x0100u /* Negated multi-button OR match on bclicks */

/* menu_attach flags */
#define DRI_ME_INQUIRE          0
#define DRI_ME_ATTACH           1
#define DRI_ME_REMOVE           2

/* appl_search modes & app types (AES 4.0 op 18) */
#define DRI_APP_FIRST           0
#define DRI_APP_NEXT            1
#define DRI_APP_SYSTEM          0x01
#define DRI_APP_APPLICATION     0x02
#define DRI_APP_ACCESSORY       0x04

/* XBRA 12-byte hook magic & Cookie Jar tag helper */
#define DRI_XBRA_MAGIC          0x58425241u /* "XBRA" */
#define DRI_COOKIE_TAG(a,b,c,d) \
    ((((uint32_t)(uint8_t)(a)) << 24) | (((uint32_t)(uint8_t)(b)) << 16) | \
     (((uint32_t)(uint8_t)(c)) << 8)  | ((uint32_t)(uint8_t)(d)))

/* Standard 16-byte AES & AES 4.0 / MagiC Message Types */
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
#define DRI_WM_NEWTOP           29
#define DRI_WM_UNTOPPED         30
#define DRI_WM_ONTOP            31
#define DRI_WM_BOTTOMED         33
#define DRI_WM_ICONIFY          34
#define DRI_WM_UNICONIFY        35
#define DRI_WM_ALLICONIFY       36
#define DRI_WM_TOOLBAR          37
#define DRI_AC_OPEN             40
#define DRI_AC_CLOSE            41
#define DRI_AP_TERM             50
#define DRI_AP_TFAIL            51
#define DRI_CH_EXIT             80
#define DRI_WM_SHADED           22360
#define DRI_WM_UNSHADED         22361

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

/* TEDINFO structured editable text descriptor (te_ptmplt '_' slots + '@' blank sentinel) */
typedef struct {
    uint8_t  active;
    uint8_t  pad_ted[3];
    char     te_ptext[64];
    char     te_ptmplt[64];
    char     te_pvalid[64];
    int16_t  te_font;
    int16_t  te_just;
    uint16_t te_color;
    int16_t  te_thickness;
} dri_tedinfo_t;

/* AES 4.0 G_CICON (33) color icon with mandatory SM124 1-bit fallback */
typedef struct {
    uint8_t         active;
    uint8_t         num_planes;   /* 32 if argb32_data available, else 1 */
    uint16_t        w;
    uint16_t        h;
    uint16_t        pad_ci;
    const uint32_t *argb32_data;
    const uint16_t *mono_data;
    const uint16_t *mono_mask;
    uint32_t        fg_color;
    uint32_t        bg_color;
} dri_cicon_t;

/* AES 4.0 MN_SET hierarchical menu timing hysteresis */
typedef struct {
    int32_t display_ms;  /* default 200 ms */
    int32_t drag_ms;     /* default 10000 ms */
    int32_t delay_ms;    /* default 250 ms */
    int32_t speed_ms;    /* default 0 ms */
    int16_t height;      /* default 16 rows */
    int16_t pad_mn;
} dri_mn_set_t;

/* Attached submenu descriptor (menu_attach / menu_popup) */
typedef struct {
    uint8_t active;
    uint8_t scroll;
    int16_t parent_item;
    int16_t sub_root;
    int16_t start_item;
    int16_t sel_item;
    int16_t pad_sub;
} dri_menu_sub_t;

/* Host Desk Accessory slot (menu_register / AC_OPEN / AC_CLOSE) */
typedef struct {
    uint8_t active;
    uint8_t pad_acc;
    int16_t ap_id;
    int16_t menu_id;
    char    title[32];
} dri_acc_slot_t;

/* Exact 12-byte Atari XBRA protocol wire header ("XBRA" + 4B ID + 4B old_vec) */
typedef struct {
    uint32_t magic;
    uint32_t id;
    uint32_t old_vec;
} dri_xbra_hdr12_t;

/* XBRA hook chain node (zero-heap fixed pool) */
typedef struct {
    dri_xbra_hdr12_t hdr;
    int16_t          prev_slot;  /* previous hook slot on same vector (-1 = base) */
    uint8_t          active;
    uint8_t          vector_id;
    uintptr_t        handler;
} dri_xbra_hook_t;

/* System Cookie Jar slot (_p_cookies; null tag 0 terminates with value=capacity) */
typedef struct {
    uint32_t tag;
    uint32_t value;
} dri_cookie_t;

/* Window Descriptor (zero backing store; Z-order driven ORECT subtraction + AES 4.0/MagiC) */
typedef struct {
    uint8_t     allocated;
    uint8_t     open;
    uint8_t     is_fulled;
    uint8_t     bevent_flags;   /* WF_BEVENT bit 0: background click-through */
    uint8_t     iconified;      /* WF_ICONIFY active */
    uint8_t     shaded;         /* WF_SHADE rolled up to title bar */
    uint8_t     has_toolbar;    /* WF_TOOLBAR attached */
    uint8_t     pad_win;
    int16_t     owner_ap_id;
    uint16_t    kind;
    int16_t     z_order;       /* higher = closer to top */
    int16_t     toolbar_root;  /* root object index in ctx->objs[] or -1 */
    int16_t     toolbar_h;     /* toolbar strip height in px */
    dri_grect_t curr;          /* outer border rectangle */
    dri_grect_t work;          /* inner client work rectangle */
    dri_grect_t prev;          /* previous geometry before WF_FULL */
    dri_grect_t full;          /* maximized geometry */
    dri_grect_t uniconify_rect;/* saved pre-iconify geometry */
    dri_grect_t unshade_rect;  /* saved pre-shade geometry */
    uint16_t    hslide;        /* 0..1000 */
    uint16_t    vslide;        /* 0..1000 */
    uint16_t    hslsiz;        /* 0..1000 */
    uint16_t    vslsiz;        /* 0..1000 */
    uint16_t    w_color[4];    /* WF_COLOR per-window element colors */
    char        title[40];
    char        info[64];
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

    /* Object tree pool + G_USERDEF, OF_INDIRECT, TEDINFO & G_CICON registries */
    dri_gem_obj_t      objs[DRI_AES_MAX_OBJS];
    uint16_t           obj_count;
    dri_aes_userblk_t  userblks[16];
    uint32_t           indirect_specs[DRI_AES_MAX_INDIRECT];
    uintptr_t          indirect_aux[DRI_AES_MAX_INDIRECT];
    dri_tedinfo_t      teds[DRI_AES_MAX_TEDS];
    dri_cicon_t        cicons[DRI_AES_MAX_CICONS];
    uint8_t            in_userdef;       /* reentrancy firewall flag */
    uint8_t            pad0[3];

    /* Window table + disjoint ORECT walk scratchpad + AES 4.0 global chrome */
    dri_aes_win_t      wins[DRI_AES_MAX_WINS];
    int16_t            top_whandle;
    int16_t            next_z;
    int16_t            min_z;
    int16_t            newdesk_root;     /* WF_NEWDESK tree root (-1 = default) */
    uint16_t           dcolor[4];        /* WF_DCOLOR global default colors */
    uintptr_t          screen_buf_addr;  /* WF_SCREEN buffer pointer */
    uint32_t           screen_buf_len;   /* WF_SCREEN buffer length */
    dri_grect_t        orects[DRI_AES_MAX_ORECTS];
    uint16_t           orect_count;
    uint16_t           orect_cursor;
    int16_t            orect_whandle;

    /* Balanced wind_update screen & mouse locks + graf_mouse ownership */
    int16_t            update_owner;
    uint16_t           update_depth;
    int16_t            mctrl_owner;
    uint16_t           mctrl_depth;
    uint32_t           orphaned_locks_recovered;
    int16_t            mouse_form;
    int16_t            mouse_prev_form;
    int16_t            mouse_saved_form;
    int16_t            mouse_owner_ap_id;
    uint16_t           mouse_hide_depth;
    uint8_t            mouse_saved_valid;
    uint8_t            dclick_rate;      /* evnt_dclick 0..4 (default 2) */

    /* Multi-app IPC registry + appl_search cursor + current_ap_id */
    dri_aes_app_t      apps[DRI_AES_MAX_APPS];
    int16_t            current_ap_id;
    uint16_t           app_search_cursor;

    /* Hierarchical menus (MN_SET) + Desk Accessory slots */
    dri_mn_set_t       mn_set;
    dri_menu_sub_t     submenus[DRI_AES_MAX_SUBMENUS];
    dri_acc_slot_t     acc_slots[DRI_AES_MAX_ACC_SLOTS];

    /* XBRA 12-byte hook chain registry + System Cookie Jar (_p_cookies) */
    dri_xbra_hook_t    xbra_hooks[DRI_AES_MAX_XBRA_HOOKS];
    int16_t            xbra_heads[DRI_AES_MAX_XBRA_VECS];
    dri_cookie_t       cookies[DRI_AES_MAX_COOKIES];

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
size_t   dri_aes_ctx_size(void);
int32_t  dri_aes_init(dri_aes_ctx_t *ctx, int16_t desk_w, int16_t desk_h, int16_t char_w, int16_t char_h);
int32_t  dri_aes_set_desktop(dri_aes_ctx_t *ctx, int16_t x, int16_t y, int16_t w, int16_t h);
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
int32_t  dri_aes_wind_set_curr(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *curr_r);
int32_t  dri_aes_wind_full(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_set_title(dri_aes_ctx_t *ctx, int16_t wh, const char *title);
int32_t  dri_aes_wind_set_info(dri_aes_ctx_t *ctx, int16_t wh, const char *info);
int32_t  dri_aes_wind_set_slider(dri_aes_ctx_t *ctx, int16_t wh, int32_t is_vert, uint16_t pos, uint16_t size);
int32_t  dri_aes_wind_get_rect(const dri_aes_ctx_t *ctx, int16_t wh, int32_t field, dri_grect_t *out_r);
int32_t  dri_aes_wind_get_meta(const dri_aes_ctx_t *ctx, int16_t wh,
                               int16_t *out_open, int16_t *out_z, uint16_t *out_kind,
                               uint16_t *out_hslide, uint16_t *out_vslide,
                               uint16_t *out_hslsiz, uint16_t *out_vslsiz,
                               char *out_title, size_t title_cap,
                               char *out_info, size_t info_cap);
int32_t  dri_aes_wind_get_top(const dri_aes_ctx_t *ctx);
int32_t  dri_aes_wind_z_order(const dri_aes_ctx_t *ctx, int16_t *out_handles, uint16_t cap, uint16_t *out_count);
int32_t  dri_aes_wind_find(const dri_aes_ctx_t *ctx, int16_t mx, int16_t my);
int32_t  dri_aes_wind_hit_test(const dri_aes_ctx_t *ctx, int16_t wh, int16_t mx, int16_t my);
int32_t  dri_aes_wind_post_msg(dri_aes_ctx_t *ctx, int16_t wh, int16_t msg_type,
                               int16_t p4, int16_t p5, int16_t p6, int16_t p7);
int32_t  dri_aes_wind_first_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box);
int32_t  dri_aes_wind_next_xywh(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_box);
int32_t  dri_aes_wind_all_orects(dri_aes_ctx_t *ctx, int16_t wh, dri_grect_t *out_rects, uint16_t cap, uint16_t *out_count);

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

/* --- Tim Oren O(1)-Stack Iterative map_tree (rsrctree.5, prune-on-zero) --- */
typedef int32_t (*dri_aes_map_fn)(dri_aes_ctx_t *ctx, int16_t obj, int16_t abs_x, int16_t abs_y,
                                  int16_t depth, void *userdata);
typedef int32_t (*dri_aes_map_const_fn)(const dri_aes_ctx_t *ctx, int16_t obj, int16_t abs_x, int16_t abs_y,
                                        int16_t depth, void *userdata);
int32_t  dri_aes_map_tree(dri_aes_ctx_t *ctx, int16_t start_obj, int16_t stop_obj, int16_t max_depth,
                          dri_aes_map_fn fn, void *userdata);
int32_t  dri_aes_map_tree_const(const dri_aes_ctx_t *ctx, int16_t start_obj, int16_t stop_obj, int16_t max_depth,
                                dri_aes_map_const_fn fn, void *userdata);

/* --- OF_INDIRECT, Extended OB_TYPE, TEDINFO te_ptmplt, objc_edit, & G_CICON --- */
uint8_t  dri_aes_objc_extype(const dri_aes_ctx_t *ctx, int16_t obj);
uint8_t  dri_aes_objc_basetype(const dri_aes_ctx_t *ctx, int16_t obj);
int32_t  dri_aes_set_indirect_spec(dri_aes_ctx_t *ctx, uint16_t slot, uint32_t actual_spec, uintptr_t aux_data);
int32_t  dri_aes_resolve_indirect(const dri_aes_ctx_t *ctx, int16_t obj, uint32_t *out_spec, uintptr_t *out_aux);
int32_t  dri_aes_ted_register(dri_aes_ctx_t *ctx, uint16_t slot, const char *ptext, const char *ptmplt, const char *pvalid);
int32_t  dri_aes_ted_format_template(const dri_tedinfo_t *ted, char *out_buf, size_t out_cap);
int32_t  dri_aes_objc_edit(dri_aes_ctx_t *ctx, int16_t obj, uint16_t kc, int16_t *io_idx, int32_t kind);
int32_t  dri_aes_register_cicon(dri_aes_ctx_t *ctx, uint8_t slot, const dri_cicon_t *cicon);
int32_t  dri_aes_draw_cicon(const dri_aes_ctx_t *ctx, dri_vdi_ctx_t *vdi, int32_t vwk,
                            uint8_t slot, const dri_grect_t *rect, uint8_t *out_used_planes);

/* --- AES 4.0 / MagiC graf_mouse Ownership & Window/Chrome Extensions --- */
int32_t  dri_aes_graf_mouse(dri_aes_ctx_t *ctx, int16_t ap_id, int32_t mode, dri_vdi_ctx_t *vdi);
int32_t  dri_aes_wind_set_newdesk(dri_aes_ctx_t *ctx, int16_t root_obj);
int32_t  dri_aes_wind_get_newdesk(const dri_aes_ctx_t *ctx, int16_t *out_root);
int32_t  dri_aes_wind_set_screen_buf(dri_aes_ctx_t *ctx, uintptr_t addr, uint32_t len);
int32_t  dri_aes_wind_get_screen_buf(const dri_aes_ctx_t *ctx, uintptr_t *out_addr, uint32_t *out_len);
int32_t  dri_aes_wind_set_color(dri_aes_ctx_t *ctx, int16_t wh, uint8_t elem, uint16_t color_val);
int32_t  dri_aes_wind_get_color(const dri_aes_ctx_t *ctx, int16_t wh, uint8_t elem, uint16_t *out_val);
int32_t  dri_aes_wind_get_owner(const dri_aes_ctx_t *ctx, int16_t wh,
                                int16_t *out_owner, int16_t *out_open,
                                int16_t *out_above, int16_t *out_below);
int32_t  dri_aes_wind_set_bevent(dri_aes_ctx_t *ctx, int16_t wh, uint8_t bevent_flags);
int32_t  dri_aes_wind_get_bevent(const dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_top_notify(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_click(dri_aes_ctx_t *ctx, int16_t mx, int16_t my, int16_t *out_wh, int16_t *out_topped);
int32_t  dri_aes_wind_bottom(dri_aes_ctx_t *ctx, int16_t wh);
int32_t  dri_aes_wind_iconify(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *icon_rect);
int32_t  dri_aes_wind_uniconify(dri_aes_ctx_t *ctx, int16_t wh, const dri_grect_t *restore_rect);
int32_t  dri_aes_wind_alliconify(dri_aes_ctx_t *ctx, int16_t ap_id, const dri_grect_t *icon_rect);
int32_t  dri_aes_wind_set_toolbar(dri_aes_ctx_t *ctx, int16_t wh, int16_t root_obj, int16_t height);
int32_t  dri_aes_wind_click_toolbar(dri_aes_ctx_t *ctx, int16_t wh, int16_t obj);
int32_t  dri_aes_wind_shade(dri_aes_ctx_t *ctx, int16_t wh, int32_t shade_on);
int32_t  dri_aes_smart_redraw_rects(const dri_grect_t *old_work, const dri_grect_t *new_work,
                                    dri_grect_t out_strips[2], uint16_t *out_count);

/* --- Non-Blocking Modeless Form Factoring, Menus, DAs, evnt_dclick, & xgrf --- */
int32_t  dri_aes_form_keybd(dri_aes_ctx_t *ctx, int16_t edit_obj, uint16_t kchar,
                            int16_t *out_next_obj, uint16_t *out_kchar);
int32_t  dri_aes_form_button(dri_aes_ctx_t *ctx, int16_t obj, int16_t clicks, int16_t *out_next_obj);
int32_t  dri_aes_menu_attach(dri_aes_ctx_t *ctx, int32_t flag, int16_t item_obj,
                             int16_t sub_root, int16_t start_item, uint8_t scroll,
                             dri_menu_sub_t *out_sub);
int32_t  dri_aes_menu_popup(dri_aes_ctx_t *ctx, int16_t menu_root, int16_t xpos, int16_t ypos,
                            int16_t click_obj, int16_t *out_selected_obj);
int32_t  dri_aes_menu_settings(dri_aes_ctx_t *ctx, int32_t flag, dri_mn_set_t *mn_set);
int32_t  dri_aes_menu_register(dri_aes_ctx_t *ctx, int16_t ap_id, const char *title, int16_t *out_menu_id);
int32_t  dri_aes_menu_unregister(dri_aes_ctx_t *ctx, int16_t menu_id);
int32_t  dri_aes_ac_open(dri_aes_ctx_t *ctx, int16_t menu_id);
int32_t  dri_aes_ac_close(dri_aes_ctx_t *ctx, int16_t menu_id);
int32_t  dri_aes_evnt_dclick(dri_aes_ctx_t *ctx, int16_t new_rate, int16_t set_flag);
int32_t  dri_aes_xgrf_stepcalc(int16_t orgw, int16_t orgh, int16_t xc, int16_t yc, int16_t w, int16_t h,
                               int16_t *out_cx, int16_t *out_cy, int16_t *out_cnt,
                               int16_t *out_xstep, int16_t *out_ystep);
int32_t  dri_aes_xgrf_2box(int16_t xc, int16_t yc, int16_t w, int16_t h, int16_t corners,
                           int16_t cnt, int16_t xstep, int16_t ystep, int16_t doubled,
                           dri_grect_t *out_frames, uint16_t cap, uint16_t *out_nframes);

/* --- XBRA 12-Byte Hook Chains, Cookie Jar (_p_cookies), appl_getinfo, appl_search, rsrc_rcfix --- */
int32_t  dri_xbra_install(dri_aes_ctx_t *ctx, uint8_t vector_id, uint32_t xbra_id, uintptr_t handler);
int32_t  dri_xbra_unlink(dri_aes_ctx_t *ctx, uint8_t vector_id, uint32_t xbra_id);
int32_t  dri_xbra_walk(const dri_aes_ctx_t *ctx, uint8_t vector_id, uint32_t *out_ids, uint16_t cap, uint16_t *out_count);
int32_t  dri_cookie_set(dri_aes_ctx_t *ctx, uint32_t tag, uint32_t value);
int32_t  dri_cookie_get(const dri_aes_ctx_t *ctx, uint32_t tag, uint32_t *out_value);
int32_t  dri_aes_set_current_app(dri_aes_ctx_t *ctx, int16_t ap_id);
int32_t  dri_aes_appl_peek(const dri_aes_ctx_t *ctx, int16_t ap_id, uint16_t len, void *buf);
int32_t  dri_aes_appl_getinfo(const dri_aes_ctx_t *ctx, int16_t type,
                              int16_t *out1, int16_t *out2, int16_t *out3, int16_t *out4);
int32_t  dri_aes_appl_search(dri_aes_ctx_t *ctx, int16_t mode, char out_name[9],
                             int16_t *out_type, int16_t *out_ap_id);
int32_t  dri_aes_rsrc_rcfix(dri_aes_ctx_t *ctx, const dri_gem_obj_t *rsh_objs, uint16_t count);

/* --- Tim Oren Professional GEM (Parts 1-15) & Atari Compendium Errata #1 --- */

/* Tim Oren forms.13 maximal-empty-rectangle hot-spot result (fixes line-557 break_y bug) */
typedef struct {
    int16_t     hot_obj;     /* SELECTABLE object under cursor, or DRI_AES_NIL */
    uint8_t     m1_exit;     /* 0 = wait enter ROOT (outside), 1 = wait exit hot_rect */
    uint8_t     pad0;
    dri_grect_t hot_rect;    /* object rect or maximal empty rectangle around (mx, my) */
} dri_form_hot_t;

/* Tim Oren hooks.11 color word decoded from G_BOX/G_BOXCHAR ob_spec */
typedef struct {
    uint8_t bgc;             /* bits 3:0 */
    uint8_t fill_interior;   /* 0=hollow, 1=solid, 2=pattern, 3=hatch */
    uint8_t fill_style;      /* 0..7 */
    uint8_t chc;             /* bits 11:8 (reused as selected bgc) */
    uint8_t bdc;             /* bits 15:12 */
    int8_t  border_width;    /* signed byte forced odd when non-zero */
    uint8_t pad0[2];
} dri_oren_colrwd_t;

/* Atari Compendium Errata #1: FSMC cookie GDOS_INFO struct */
#define DRI_FSMC_TYPE_FSM    DRI_COOKIE_TAG('_','F','S','M')
#define DRI_FSMC_TYPE_FNT    DRI_COOKIE_TAG('_','F','N','T')
#define DRI_FSMC_TYPE_SPD    DRI_COOKIE_TAG('_','S','P','D')
#define DRI_FSMC_QUAL_DEF    (-1)
#define DRI_FSMC_QUAL_DRAFT  0
#define DRI_FSMC_QUAL_FINAL  1

typedef struct {
    uint32_t gdos_type;      /* '_FSM', '_FNT', or '_SPD' */
    uint16_t gdos_version;   /* hi=major, lo=minor */
    int16_t  gdos_quality;   /* 0xFFFF default, 0 draft, 1 final */
} dri_fsmc_gdos_info_t;

/* Atari Compendium Errata #1: MENU struct with 5th field mn_keystate */
typedef struct {
    int16_t  mn_tree_root;
    int16_t  mn_menu;
    int16_t  mn_item;
    int16_t  mn_scroll;
    uint16_t mn_keystate;
} dri_aes_menu_ex_t;

int32_t  dri_aes_form_hot(const dri_aes_ctx_t *ctx, int16_t root_obj,
                          int16_t mx, int16_t my, dri_form_hot_t *out_hot);
int32_t  dri_aes_dos_error(int32_t tos_err);
int16_t  dri_aes_align_x(int16_t x);
void     dri_aes_decode_colrwd(uint32_t ob_spec, dri_oren_colrwd_t *out_cw);
int32_t  dri_aes_parse_form_alert_st(int32_t def_button, const char *spec, dri_form_alert_t *out);
int32_t  dri_aes_menu_popup_ex(dri_aes_ctx_t *ctx, const dri_aes_menu_ex_t *in_menu,
                               int16_t xpos, int16_t ypos, int16_t click_obj,
                               dri_aes_menu_ex_t *out_menu);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_GEM_AES_H */
