#ifndef DRI_LCB_8B6B_H
#define DRI_LCB_8B6B_H

/*
 * Freestanding Zero-Heap C99 LCB 8b/6b Wire Decoder & Halbwachs Policy FSM
 * Layer 2 Text-Free Metacognitive Wire Boundary (Nuclide Research |||)
 *
 * Invariants:
 *   - 0 B dynamic heap, 0 libc external calls (nm -u == 0)
 *   - 256-entry O(1) constant-time symbol LUT (68 popcount==4 symbols)
 *   - Strict 1-turn pre(state) Halbwachs synchronous Mealy FSM
 *   - Sticky FAIL_CLOSED on any wire corruption, safety veto, or calibration failure
 *   - Constitutional mask locked to 0x09 (advisory_only=1, wet_lab_required=1)
 */

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_LCB_ABI_VERSION          0x00020000u
#define DRI_LCB_CONSTITUTIONAL_MASK  0x09u

/* Decoded symbol LUT tags */
#define DRI_LCB_SYM_INVALID          0xFFu
#define DRI_LCB_SYM_CTRL_BASE        0x80u

/* Decoded 16-bit frame kinds */
#define DRI_LCB_KIND_DECODE_ERROR    0u
#define DRI_LCB_KIND_IDLE            1u
#define DRI_LCB_KIND_CONTROL         2u
#define DRI_LCB_KIND_FRAME_ERROR     3u
#define DRI_LCB_KIND_CMD_START       4u
#define DRI_LCB_KIND_CMD_IGNORED     5u
#define DRI_LCB_KIND_FAST_CMD        6u
#define DRI_LCB_KIND_TIMING          7u
#define DRI_LCB_KIND_REG_CMD         8u

/* K3 4-bit fast-command opcodes */
#define DRI_LCB_K3_COMMIT_DONE       1u
#define DRI_LCB_K3_ABSTAIN           2u
#define DRI_LCB_K3_PREEMPT_LOOP      3u
#define DRI_LCB_K3_CALIBRATION_FAIL  4u
#define DRI_LCB_K3_MULTI_MODAL_HOLD  5u
#define DRI_LCB_K3_SAFETY_VETO       6u

/* Halbwachs synchronous FSM states */
#define DRI_LCB_STATE_ACTIVE         0u
#define DRI_LCB_STATE_ESCALATED      1u
#define DRI_LCB_STATE_FAIL_CLOSED    2u

/* Capability bitmasks (never clinical, auto-flash, or flight actuation) */
#define DRI_LCB_CAP_NONE             0x00u
#define DRI_LCB_CAP_READ_ONLY        0x01u
#define DRI_LCB_CAP_ADVISORY_COMMIT  0x03u

/* Reverse 4-bit STAR feedback nibbles */
#define DRI_LCB_STAR_ACK_IDLE        0x1u
#define DRI_LCB_STAR_ACK_BCR         0x2u
#define DRI_LCB_STAR_ACK_HOLD        0x6u
#define DRI_LCB_STAR_ACK_COMMIT      0xAu
#define DRI_LCB_STAR_ACK_FAIL_CLOSED 0xEu

typedef struct {
    uint8_t b0;
    uint8_t b1;
    uint8_t sym0;
    uint8_t sym1;
    uint8_t kind;
    uint8_t bcr;
    uint8_t l0a_map;
    uint8_t tag7;
    uint8_t k3_opcode;
    uint8_t bunch_counter;
    uint8_t cmd_accepted;
    uint8_t err_mask;      /* bit0=b0_invalid, bit1=b1_invalid, bit2=frame_err */
} dri_lcb_frame_t;

typedef struct {
    uint8_t  state;
    uint8_t  pre_state;
    uint8_t  cap_mask;
    uint8_t  last_star_ack;
    uint8_t  constitutional_mask;
    uint8_t  hcc_id;
    uint8_t  asic_is_hcc;
    uint8_t  reserved0;
    uint32_t epoch;
    uint32_t frames_total;
    uint32_t commits_total;
    uint32_t holds_total;
    uint32_t vetoes_total;
    uint32_t wire_errors_total;
    uint32_t integrity_acc;
} dri_lcb_fsm_t;

typedef struct {
    dri_lcb_frame_t frame;
    uint8_t  pre_state;
    uint8_t  next_state;
    uint8_t  cap_mask;
    uint8_t  star_ack;
    uint32_t epoch;
    uint32_t integrity_acc;
    uint8_t  bar0_payload[40];
} dri_lcb_step_out_t;

typedef struct {
    dri_lcb_step_out_t peer_a;
    dri_lcb_step_out_t peer_b;
    uint8_t  consensus_state;    /* 0=ACTIVE, 1=ESCALATED, 2=FAIL_CLOSED */
    uint8_t  consensus_cap_mask; /* 0x03, 0x01, or 0x00 */
    uint8_t  consensus_star_ack; /* 4-bit STAR feedback */
    uint8_t  discordant;         /* 1 if Peer A and Peer B disagreed on state/kind */
    uint8_t  overconfident_caught; /* 1 if one peer tried L0A COMMIT while peer held/vetoed */
    uint8_t  constitutional_mask;
    uint16_t reserved0;
} dri_lcb_consensus_out_t;

/* Layer 6: 9-Sister Honeycomb N-of-M Hardware Quorum Voter
 * Lane map: 0=zoe, 1=gemma, 2=tosi, 3=mono(VERIFIER), 4=tetra,
 *           5=eliza, 6=sage, 7=flora, 8=lumen */
#define DRI_LCB_QUORUM9_LANES        9u
#define DRI_LCB_QUORUM9_MONO_LANE    3u

typedef struct {
    uint8_t  lane_states[DRI_LCB_QUORUM9_LANES];
    uint8_t  lane_acks[DRI_LCB_QUORUM9_LANES];
    uint8_t  lane_err_masks[DRI_LCB_QUORUM9_LANES];
    uint8_t  quorum_k;
    uint8_t  active_count;
    uint8_t  commit_count;
    uint8_t  bcr_count;
    uint8_t  escalated_count;
    uint8_t  fail_closed_count;
    uint8_t  wire_err_count;
    uint8_t  mono_veto;
    uint8_t  quorum_state;
    uint8_t  quorum_cap_mask;
    uint8_t  quorum_star_ack;
    uint8_t  constitutional_mask;
    uint8_t  reserved0;
} dri_lcb_quorum9_out_t;

uint8_t  dri_lcb_lookup_symbol(uint8_t raw_byte);
uint8_t  dri_lcb_popcount8(uint8_t raw_byte);
void     dri_lcb_decode_frame(uint8_t b0, uint8_t b1, uint8_t hcc_id, uint8_t asic_is_hcc, dri_lcb_frame_t *out);
void     dri_lcb_fsm_init(dri_lcb_fsm_t *ctx, uint8_t hcc_id, uint8_t asic_is_hcc);
void     dri_lcb_fsm_step(dri_lcb_fsm_t *ctx, uint8_t b0, uint8_t b1, dri_lcb_step_out_t *out);
void     dri_lcb_consensus_step(
             dri_lcb_fsm_t *ctx_a, uint8_t a0, uint8_t a1,
             dri_lcb_fsm_t *ctx_b, uint8_t b0, uint8_t b1,
             dri_lcb_consensus_out_t *out);
void     dri_lcb_quorum9_step(
             dri_lcb_fsm_t lanes[DRI_LCB_QUORUM9_LANES],
             const uint8_t b0[DRI_LCB_QUORUM9_LANES],
             const uint8_t b1[DRI_LCB_QUORUM9_LANES],
             uint8_t quorum_k,
             dri_lcb_quorum9_out_t *out);
uint32_t dri_lcb_exhaustive_65536_digest(uint8_t hcc_id, uint8_t asic_is_hcc, uint32_t *valid_out, uint32_t *err_out);

/* Gap 3 (Layer 2B): Hardware Paired-Frame CRC-8 (poly 0x2F) closing 2-bit weight-4 silent aliases */
typedef struct {
    dri_lcb_step_out_t step;
    uint8_t  expected_crc8;
    uint8_t  received_crc8;
    uint8_t  mac_ok;
    uint8_t  alias_caught;
} dri_lcb_mac_out_t;

uint8_t  dri_lcb_encode_d6(uint8_t val6);
uint8_t  dri_lcb_crc8_wire(uint8_t b0, uint8_t b1, uint8_t seq4);
void     dri_lcb_mac_encode_pair(uint8_t b0, uint8_t b1, uint8_t seq4, uint8_t *mac_b0_out, uint8_t *mac_b1_out);
void     dri_lcb_mac_verify_step(
             dri_lcb_fsm_t *ctx,
             uint8_t b0, uint8_t b1,
             uint8_t mac_b0, uint8_t mac_b1,
             uint8_t expected_seq4,
             dri_lcb_mac_out_t *out);

#ifdef __cplusplus
}
#endif

#endif /* DRI_LCB_8B6B_H */
