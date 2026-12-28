#ifndef ZOE_DRI_COMMS_V2_H
#define ZOE_DRI_COMMS_V2_H

/*
 * Pillar 16: Zero-Heap Freestanding C99 GEM Comms v2 Kernel.
 *
 * Implements directly in bare-metal-ready C99 (zero malloc, zero stdio,
 * zero libm, zero FPU instructions required in Ring 0):
 *   1. Halbwachs 4-State Synchronous Turn Automaton (S0_IDLE..S3_SPEAK)
 *      with delayed pre(state) and O(1) unconditional PREEMPT? barge-in.
 *   2. Entry 025 Audio VPIN Dead-Mic Shield (pure integer Q15 RMS + temporal
 *      first-difference variance + dead-mic veto before ASR prompt dispatch).
 *   3. Exact Fixed-Point Q15 Kloster Accessible Volume A_tau(p), L4 Sharpness
 *      Phi_4(p) = M_4^(1/4), and Advisory Decision Gate (ANSWER/GATHER_MORE/ABSTAIN).
 *   4. Band 14 / DDIL Wire Frame Packing & Unpacking with Castagnoli CRC-32C
 *      (fits cleanly inside FlexNet NET: 256-byte datagrams).
 *   5. Sister Mono Loopback-Only Host Firewall & Chained Turn Integrity Ledger.
 *
 * All 7 non-clinical constitutional invariants are enforced via dri_abi.yaml.
 */

#include "dri_cern_primitives.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_COMMS_BAND14_HDR_BYTES 20u
#define DRI_COMMS_BAND14_MAX_WIRE  (DRI_COMMS_BAND14_HDR_BYTES + DRI_COMMS_BAND14_PAYLOAD_MAX + 4u)

typedef enum {
    DRI_COMMS_S0_IDLE   = DRI_COMMS_S0_IDLE_VAL,
    DRI_COMMS_S1_LISTEN = DRI_COMMS_S1_LISTEN_VAL,
    DRI_COMMS_S2_THINK  = DRI_COMMS_S2_THINK_VAL,
    DRI_COMMS_S3_SPEAK  = DRI_COMMS_S3_SPEAK_VAL
} dri_comms_state_t;

typedef enum {
    DRI_COMMS_SIG_INIT             = DRI_COMMS_SIG_INIT_VAL,
    DRI_COMMS_SIG_MIC_RECORD       = DRI_COMMS_SIG_MIC_RECORD_VAL,
    DRI_COMMS_SIG_PROMPT_SUBMIT    = DRI_COMMS_SIG_PROMPT_SUBMIT_VAL,
    DRI_COMMS_SIG_TRANSCRIPT_READY = DRI_COMMS_SIG_TRANSCRIPT_READY_VAL,
    DRI_COMMS_SIG_REPLY_READY      = DRI_COMMS_SIG_REPLY_READY_VAL,
    DRI_COMMS_SIG_AUDIO_START      = DRI_COMMS_SIG_AUDIO_START_VAL,
    DRI_COMMS_SIG_AUDIO_DONE       = DRI_COMMS_SIG_AUDIO_DONE_VAL,
    DRI_COMMS_SIG_PREEMPT          = DRI_COMMS_SIG_PREEMPT_VAL,
    DRI_COMMS_SIG_ERROR            = DRI_COMMS_SIG_ERROR_VAL
} dri_comms_sig_t;

typedef enum {
    DRI_COMMS_ROLE_SYSTEM = DRI_COMMS_ROLE_SYSTEM_VAL,
    DRI_COMMS_ROLE_HUMAN  = DRI_COMMS_ROLE_HUMAN_VAL,
    DRI_COMMS_ROLE_AI     = DRI_COMMS_ROLE_AI_VAL
} dri_comms_role_t;

typedef enum {
    DRI_COMMS_GATE_ANSWER      = DRI_COMMS_GATE_ANSWER_VAL,
    DRI_COMMS_GATE_GATHER_MORE = DRI_COMMS_GATE_GATHER_MORE_VAL,
    DRI_COMMS_GATE_ABSTAIN     = DRI_COMMS_GATE_ABSTAIN_VAL
} dri_comms_gate_t;

/* Bitmask of allowed signals indexed by (1u << dri_comms_sig_t). */
#define DRI_COMMS_SIG_BIT(sig) (1u << (uint32_t)(sig))

typedef struct {
    uint16_t rms_q15;                  /* 0..32768 integer RMS energy */
    uint16_t peak_abs;                 /* 0..32768 max |sample| */
    uint16_t mean_abs_diff;            /* mean |s[i] - s[i-1]| temporal activity */
    uint16_t vpin_dead_score_permille; /* 0..1000 (1000 = certain dead/null mic) */
    uint8_t  dead_mic_veto;            /* 1 = Entry 025 shield vetoed silent/DC mic */
    uint8_t  reserved[3];
} dri_audio_vpin_out_t;

typedef struct {
    uint32_t a_tau;          /* strict count |{i : p_i > tau}| */
    uint16_t phi4_q15;       /* M_4^(1/4) in Q15 (32768 == 1.0) */
    uint16_t max_p_q15;      /* max probability in Q15 */
    uint16_t margin_q15;     /* top1 - top2 probability margin in Q15 */
    uint8_t  gate_verdict;   /* dri_comms_gate_t: ANSWER / GATHER_MORE / ABSTAIN */
    uint8_t  advisory_only;  /* always DRI_ADVISORY_ONLY (1) */
} dri_epistemic_out_t;

typedef struct {
    uint32_t seq;
    uint64_t tsc;
    uint8_t  role;           /* dri_comms_role_t */
    uint8_t  state;          /* dri_comms_state_t */
    uint8_t  gate_verdict;   /* dri_comms_gate_t */
    uint8_t  dead_mic_veto;
    uint16_t a_tau;
    uint16_t phi4_q15;
    uint32_t chain_crc32c;   /* chained Castagnoli CRC-32C integrity digest */
    char     text[DRI_COMMS_TEXT_MAX];
} dri_comms_turn_t;

typedef struct {
    uint32_t magic;          /* DRI_COMMS_BAND14_MAGIC ("B14G") */
    uint32_t seq;
    uint8_t  state;          /* dri_comms_state_t */
    uint8_t  gate_verdict;   /* dri_comms_gate_t */
    uint8_t  flags;          /* bit0=advisory_only, bit1=band14_ddil, bit2=dead_mic */
    uint8_t  reserved;
    uint16_t a_tau;
    uint16_t phi4_q15;
    uint16_t payload_len;
    uint16_t hdr_pad;
    uint8_t  payload[DRI_COMMS_BAND14_PAYLOAD_MAX];
    uint32_t crc32c;
} dri_band14_frame_t;

typedef struct {
    uint8_t  state;          /* current dri_comms_state_t */
    uint8_t  pre_state;      /* Halbwachs delayed pre(state) */
    uint8_t  last_signal;    /* dri_comms_sig_t */
    uint8_t  dead_mic_shield_enabled;
    uint8_t  dead_mic_tripped;
    uint8_t  loopback_only_lock;
    uint8_t  band14_ddil_mode;
    uint8_t  last_gate_verdict;

    uint32_t tick;
    uint32_t preempt_count;
    uint32_t dead_mic_veto_count;
    uint32_t loopback_denials;
    uint32_t band14_tx_count;
    uint32_t band14_rx_count;
    uint32_t band14_crc_errors;

    uint16_t last_a_tau;
    uint16_t last_phi4_q15;
    uint16_t last_rms_q15;
    uint16_t last_vpin_permille;

    uint64_t last_tsc;
    uint32_t ledger_seq;
    uint32_t ledger_head;
    uint32_t ledger_count;
    uint32_t ledger_chain_crc32c;

    dri_comms_turn_t ledger[DRI_COMMS_LEDGER_CAP];
} dri_comms_ctx_t;

/* Lifecycle & packed hardware status register */
void     dri_comms_init(dri_comms_ctx_t *ctx);
uint32_t dri_comms_ctl_reg(const dri_comms_ctx_t *ctx);

/* Halbwachs 4-state Mealy automaton */
uint32_t dri_comms_allowed_signals_mask(const dri_comms_ctx_t *ctx);
int32_t  dri_comms_step(dri_comms_ctx_t *ctx, uint8_t signal, uint64_t tsc);
int32_t  dri_comms_preempt(dri_comms_ctx_t *ctx, uint64_t tsc);

/* Entry 025 Audio VPIN Dead-Mic Shield (pure integer Q15, zero FPU) */
int32_t  dri_comms_eval_audio_vpin(dri_comms_ctx_t *ctx, const int16_t *pcm,
                                   size_t n_samples, dri_audio_vpin_out_t *out);

/* Fixed-point Q15 Kloster A_tau(p) & Phi_4(p) = M_4^(1/4) Epistemic Gate */
int32_t  dri_comms_eval_epistemic_q15(dri_comms_ctx_t *ctx, const uint16_t *probs_q15,
                                      size_t n, uint16_t tau_q15,
                                      uint16_t phi4_commit_q15,
                                      dri_epistemic_out_t *out);

/* Sister Mono loopback-only endpoint firewall */
int32_t  dri_comms_check_loopback_host(dri_comms_ctx_t *ctx, const char *host);

/* Band 14 / DDIL compact wire framing (CRC-32C protected, <= 216 B wire) */
int32_t  dri_comms_band14_pack(dri_comms_ctx_t *ctx, const uint8_t *payload,
                               uint16_t payload_len, uint8_t *out_wire,
                               uint16_t wire_cap, uint16_t *out_wire_len);
int32_t  dri_comms_band14_unpack(dri_comms_ctx_t *ctx, const uint8_t *wire,
                                 uint16_t wire_len, dri_band14_frame_t *out_frame);

/* Zero-heap circular turn integrity ledger */
int32_t  dri_comms_record_turn(dri_comms_ctx_t *ctx, uint8_t role,
                               const char *text, uint64_t tsc);
const dri_comms_turn_t *dri_comms_latest_turn(const dri_comms_ctx_t *ctx);

/* Freestanding integer helpers exposed for diagnostics */
uint32_t dri_isqrt64(uint64_t x);
const char *dri_comms_state_name(uint8_t state);
const char *dri_comms_gate_name(uint8_t gate);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_COMMS_V2_H */
