/*
 * gem_aes_vdi_abi.h - Zero-Heap Freestanding C99 AES/VDI Binding ABI (Ch. 6 Contract)
 *
 * Implements the clean-room, zero-stdlib C parameter-block data structures,
 * flat-array OBJECT[] node layout, 16-byte typed IPC packet, event-tape tuple,
 * and Chapter 6 bounded invariants for Core-47 / GEM Studio C99 kernels.
 *
 * Axiom: measurement != evidence != belief update != action
 * Constitutional: advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0, zoe_clone_claimed=0, l5_agi_qualified=0
 */
#ifndef GEM_AES_VDI_ABI_H
#define GEM_AES_VDI_ABI_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_ABI_VERSION          0x0400u
#define GEM_MAX_OBJECTS          256u
#define GEM_MAX_IPC_QUEUE        128u
#define GEM_MAX_TAPE_EVENTS      1024u

/* Canonical Object Types (Ch. 2, pp. 66-76 + AES 4.0 G_CICON) */
#define GEM_G_BOX                20u
#define GEM_G_TEXT               21u
#define GEM_G_BOXTEXT            22u
#define GEM_G_IMAGE              23u
#define GEM_G_PROGDEF            24u
#define GEM_G_IBOX               25u
#define GEM_G_BUTTON             26u
#define GEM_G_BOXCHAR            27u
#define GEM_G_STRING             28u
#define GEM_G_FTEXT              29u
#define GEM_G_FBOXTEXT           30u
#define GEM_G_ICON               31u
#define GEM_G_TITLE              32u
#define GEM_G_CICON              33u

/* Object Flags Bitmask */
#define GEM_OF_NONE              0x0000u
#define GEM_OF_SELECTABLE        0x0001u
#define GEM_OF_DEFAULT           0x0002u
#define GEM_OF_EXIT              0x0004u
#define GEM_OF_EDITABLE          0x0008u
#define GEM_OF_RBUTTON           0x0010u
#define GEM_OF_LASTOB            0x0020u
#define GEM_OF_TOUCHEXIT         0x0040u
#define GEM_OF_HIDETREE          0x0080u
#define GEM_OF_INDIRECT          0x0100u

/* Object States Bitmask */
#define GEM_OS_NORMAL            0x0000u
#define GEM_OS_SELECTED          0x0001u
#define GEM_OS_CROSSED           0x0002u
#define GEM_OS_CHECKED           0x0004u
#define GEM_OS_DISABLED          0x0008u
#define GEM_OS_OUTLINED          0x0010u
#define GEM_OS_SHADOWED          0x0020u

/* Canonical 16-Byte (8-Word) AES & AES 4.0 / MagiC Message Opcodes */
#define GEM_MN_SELECTED          10u
#define GEM_WM_REDRAW            20u
#define GEM_WM_TOPPED            21u
#define GEM_WM_CLOSED            22u
#define GEM_WM_FULLED            23u
#define GEM_WM_ARROWED           24u
#define GEM_WM_HSLID             25u
#define GEM_WM_VSLID             26u
#define GEM_WM_SIZED             27u
#define GEM_WM_MOVED             28u
#define GEM_WM_NEWTOP            29u
#define GEM_WM_UNTOPPED          30u
#define GEM_WM_ONTOP             31u
#define GEM_WM_BOTTOMED          33u
#define GEM_WM_ICONIFY           34u
#define GEM_WM_UNICONIFY         35u
#define GEM_WM_ALLICONIFY        36u
#define GEM_WM_TOOLBAR           37u
#define GEM_AC_OPEN              40u
#define GEM_AC_CLOSE             41u
#define GEM_AP_TERM              50u
#define GEM_AP_TFAIL             51u
#define GEM_CH_EXIT              80u
#define GEM_WM_SHADED            22360u
#define GEM_WM_UNSHADED          22361u

/* AV-Protocol reserved range (0x4700..0x47FF: do not collide) */
#define GEM_AV_PROTOKOLL         0x4700u
#define GEM_VA_PROTOSTATUS       0x4701u
#define GEM_AV_GETSTATUS         0x4703u
#define GEM_AV_STATUS            0x4704u

/* Nuclide GEM Studio Typed IPC Extensions (relocated to 0x5801..0x5804) */
#define GEM_MSG_NODE_FOCUS       0x5801u
#define GEM_MSG_APERTURE_SET     0x5802u
#define GEM_MSG_TAINT_ALERT      0x5803u
#define GEM_MSG_POLICY_EVOLVE    0x5804u

/* Form Dial Modes */
#define GEM_FMD_START            0u
#define GEM_FMD_GROW             1u
#define GEM_FMD_SHRINK           2u
#define GEM_FMD_FINISH           3u

typedef struct gem_grect {
    int16_t x;
    int16_t y;
    int16_t w;
    int16_t h;
} gem_grect_t;

typedef struct gem_object {
    int16_t  ob_next;
    int16_t  ob_head;
    int16_t  ob_tail;
    uint16_t ob_type;
    uint16_t ob_flags;
    uint16_t ob_state;
    uint32_t ob_spec;
    int16_t  ob_x;
    int16_t  ob_y;
    int16_t  ob_w;
    int16_t  ob_h;
} gem_object_t;

/* Exact 16-Byte (8 x uint16_t) Typed Inter-Instrument IPC Packet (appl_write) */
typedef struct gem_ipc_msg {
    uint16_t words[8];
} gem_ipc_msg_t;

/* Deterministic Replay Event Tape Entry (appl_trecord / appl_tplay) */
typedef struct gem_tape_event {
    uint16_t ev_type;
    uint16_t ev_value;
    uint32_t dt_ms;
} gem_tape_event_t;

/* Exact Chapter 6 AES Parameter Block (AESPB, pp. 379-382) */
typedef struct gem_aes_pb {
    int16_t *control;   /* [opcode, int_in_len, int_out_len, addr_in_len, addr_out_len] */
    int16_t *global;    /* [version, count, ap_id, ...] */
    int16_t *int_in;
    int16_t *int_out;
    void   **addr_in;
    void   **addr_out;
} gem_aes_pb_t;

/* Exact Chapter 6 VDI Parameter Block (VDIPB, pp. 379-382) */
typedef struct gem_vdi_pb {
    int16_t *contrl;    /* [opcode, n_ptsin, n_ptsout, n_intin, n_intout, sub_id, handle, ...] */
    int16_t *intin;
    int16_t *ptsin;
    int16_t *intout;
    int16_t *ptsout;
} gem_vdi_pb_t;

/* Zero-Heap Inline Helpers (Verified Freestanding C99) */

static inline int16_t gem_grect_contains(const gem_grect_t *r, int16_t mx, int16_t my) {
    if (!r) {
        return 0;
    }
    return (mx >= r->x && mx < (int16_t)(r->x + r->w) &&
            my >= r->y && my < (int16_t)(r->y + r->h)) ? 1 : 0;
}

static inline void gem_graf_dragbox_clamp(
    int16_t w,
    int16_t h,
    int16_t sx,
    int16_t sy,
    const gem_grect_t *bounds,
    int16_t *out_x,
    int16_t *out_y
) {
    int16_t fx = sx;
    int16_t fy = sy;
    if (bounds) {
        int16_t max_x = (int16_t)(bounds->x + bounds->w - w);
        int16_t max_y = (int16_t)(bounds->y + bounds->h - h);
        if (fx < bounds->x) fx = bounds->x;
        if (fx > max_x)     fx = max_x;
        if (fy < bounds->y) fy = bounds->y;
        if (fy > max_y)     fy = max_y;
    }
    if (out_x) *out_x = fx;
    if (out_y) *out_y = fy;
}

static inline int16_t gem_objc_find_flat(
    const gem_object_t *tree,
    uint16_t count,
    int16_t mx,
    int16_t my
) {
    int16_t best = -1;
    uint16_t i;
    if (!tree || count == 0u || count > GEM_MAX_OBJECTS) {
        return -1;
    }
    for (i = 0u; i < count; ++i) {
        const gem_object_t *ob = &tree[i];
        gem_grect_t r;
        if (ob->ob_flags & GEM_OF_HIDETREE) {
            continue;
        }
        r.x = ob->ob_x;
        r.y = ob->ob_y;
        r.w = ob->ob_w;
        r.h = ob->ob_h;
        if (gem_grect_contains(&r, mx, my)) {
            best = (int16_t)i;
        }
    }
    return best;
}

/* Chapter 6 Static Design Compliance Verifier (Zero-Heap) */
static inline int gem_ch6_verify_invariants(
    uint32_t max_handler_ms,
    int32_t  wind_update_depth,
    uint16_t object_count,
    uint16_t ipc_queue_depth,
    uint8_t  disjoint_ok,
    uint8_t  pre_delay_ok,
    uint8_t  advisory_only
) {
    if (max_handler_ms > 16u) return 0;
    if (wind_update_depth != 0) return 0;
    if (object_count > GEM_MAX_OBJECTS) return 0;
    if (ipc_queue_depth > GEM_MAX_IPC_QUEUE) return 0;
    if (!disjoint_ok || !pre_delay_ok || !advisory_only) return 0;
    return 1;
}

#ifdef __cplusplus
}
#endif

#endif /* GEM_AES_VDI_ABI_H */
