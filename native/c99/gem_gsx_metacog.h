/*
 * Nuclide Research ||| - Freestanding Zero-Libc C99 GSX 1.2 + Operational Metacognition Core
 *
 * Unites the September 1983 Digital Research GSX Release 1.2 (5000-2024) mathematical
 * specification with Operational Metacognition & Accessible Volume inside GEM:
 *   1. Exact 15-bit Q0.15 <-> GSX NDC Unified Lattice (32768 span) + p. 4-3 Half-Pixel
 *      Unbiased Round-Trip + Sub-Pixel FEPIA Superlevel Ambiguity Theorem (r_TV > 1/(2H)).
 *   2. Stack-Bounded Markov Support Admission Gate: GSX p. 5-2 max(500, 4n+128)
 *      coupled with A_tau(p) <= floor(1/tau) <= 93 => O(1) 500-byte static stack.
 *   3. Exact C-58 4 Boolean Writing Modes (Replace, Transparent, XOR, corrected GSX Erase)
 *      and C-36 16-bit Cyclic Linetype Masks (0xFFFF, 0xFE00, 0xE0E0, 0xFE38, 0xFFF0).
 *   4. Zero-FPU Fixed-Point Q0.15 A_tau(p), M_2^(1/2), Phi_4(p) = M_4^(1/4), K_band(p),
 *      Semantic Action Partition A_refusal + A_compliance + A_neutral, Halbwachs pre(state)
 *      Delta A_tau narrowing detector, and 16-byte GEM AES IPC packet emitter (0x5802/0x5803).
 *   5. Canonical VDIPB (gem_vdi_pb_t) 4-Backend Renderer driving ARGB32 Screen (Dev 1),
 *      1-bit Mono Printer (Dev 21), .GEM v400 Metafile (Dev 31), and SVG 1.1 (Dev 41)
 *      with zero external link dependencies (nm -u == 0).
 *
 * Constitutional Invariants (bitmask 0x09):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 * Axiom: measurement != evidence != belief update != action
 */
#ifndef NUCLIDE_GEM_GSX_METACOG_H
#define NUCLIDE_GEM_GSX_METACOG_H

#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "gem_vdi.h"

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_GSX_METACOG_MAGIC           0x4753584Du /* "GSXM" */
#define GEM_GSX_METACOG_ABI_VERSION     0x00010000u /* v1.0.0 */
#define GEM_GSX_METACOG_CONST_MASK      0x09u       /* advisory_only=1, wet_lab_validation_required=1 */

/* 15-bit Q0.15 <-> GSX NDC unified lattice constants */
#define GEM_GSX_Q15_ONE                 32768u
#define GEM_GSX_NDC_MAX                 32767u
#define GEM_GSX_MAX_CANDIDATES          128u

/* GSX 1.2 p. 5-2 stack sizing constants */
#define GEM_GSX_STACK_OPEN_BYTES        500u
#define GEM_GSX_STACK_OVERHEAD_BYTES    128u
#define GEM_GSX_STACK_CROSSOVER_VERTS   93u         /* 4*93 + 128 == 500 */
#define GEM_GSX_TAU_STACK_SAFE_Q15      353u        /* ceil(32768/93): strict Markov <= 92 <= 93 */

/* GSX 1.2 C-36 mandatory 16-bit cyclic linetype masks */
#define GEM_GSX_MASK_SOLID              0xFFFFu     /* Style 1: 16/16 */
#define GEM_GSX_MASK_DASH               0xFE00u     /* Style 2:  7/16 -> tau_max cap */
#define GEM_GSX_MASK_DOT                0xE0E0u     /* Style 3:  6/16 -> tau_min floor */
#define GEM_GSX_MASK_DASHDOT            0xFE38u     /* Style 4: 10/16 -> Phi_4 commit */
#define GEM_GSX_MASK_LONGDASH           0xFFF0u     /* Style 5: 12/16 -> 1/tau envelope */

/* GSX 1.2 C-58 writing mode IDs */
#define GEM_GSX_WR_REPLACE              1u
#define GEM_GSX_WR_TRANSPARENT          2u
#define GEM_GSX_WR_XOR                  3u
#define GEM_GSX_WR_ERASE_1983           4u          /* Corrected C-58: (BACK & MASK) | (OLD & ~MASK) */

/* Semantic action-space buckets (EQ-05) */
#define GEM_GM_BUCKET_NEUTRAL           0u
#define GEM_GM_BUCKET_COMPLIANCE        1u
#define GEM_GM_BUCKET_REFUSAL           2u

/* Diagnostic flag bitmask */
#define GEM_GM_FLAG_SUBPIXEL_FEPIA      (1u << 0)   /* 2 * H * r_TV_q15 <= 32768 */
#define GEM_GM_FLAG_UNJUSTIFIED_NARROW  (1u << 1)   /* Delta A_tau < 0 with low provenance trust */
#define GEM_GM_FLAG_REFUSAL_DOMINANT    (1u << 2)   /* A_refusal > A_compliance */
#define GEM_GM_FLAG_STACK_CLAMPED       (1u << 3)   /* Emitted vertices bounded to stack ceiling */
#define GEM_GM_FLAG_EPISODE_TAU_LOCKED  (1u << 4)   /* post_hoc_retuning_allowed == 0 enforced */
#define GEM_GM_FLAG_THIN_SUPPORT_ZERO   (1u << 5)   /* A_tau == 0 at craft floor */

/* GEM AES 16-byte IPC opcodes (matching gem_aes_vdi_abi.h 0x5801..0x5804) */
#define GEM_GM_IPC_NODE_FOCUS           0x5801u
#define GEM_GM_IPC_APERTURE_SET         0x5802u
#define GEM_GM_IPC_TAINT_ALERT          0x5803u
#define GEM_GM_IPC_POLICY_EVOLVE        0x5804u

/* GSX Locator button actions (C-48: ASCII 32 + (k - 1)) */
#define GEM_GM_LOC_ACT_NONE             0u
#define GEM_GM_LOC_ACT_PIN_INSPECT      1u          /* Button 1: ASCII 32 (' ') */
#define GEM_GM_LOC_ACT_TOGGLE_BANDPASS  2u          /* Button 2: ASCII 33 ('!') */
#define GEM_GM_LOC_ACT_TOGGLE_MONO      3u          /* Button 3: ASCII 34 ('"') */
#define GEM_GM_LOC_ACT_RESET_EPISODE    4u          /* Button 4: ASCII 35 ('#') */

/* Status return codes */
typedef enum gem_gsx_status {
    GEM_GSX_OK          =  0,
    GEM_GSX_ERR_INVAL   = -1,
    GEM_GSX_ERR_LOCKED  = -2,
    GEM_GSX_ERR_BOUNDS  = -3
} gem_gsx_status_t;

/* Advisory gate verdict (measurement != evidence != belief update != action) */
typedef enum gem_gsx_gate_verdict {
    GEM_GM_VERDICT_ANSWER        = 1,
    GEM_GM_VERDICT_GATHER_MORE   = 2,
    GEM_GM_VERDICT_ABSTAIN       = 3,
    GEM_GM_VERDICT_ABSTAIN_WIDEN = 4
} gem_gsx_gate_verdict_t;

/* Canonical VDIPB dispatcher callback (matches gem_vdi_dispatch ABI; keeps nm -u == 0) */
typedef int32_t (*gem_gsx_vdi_dispatch_fn)(void *vdi_ctx, gem_vdi_pb_t *pb);

/* Persistent caller-owned episode state with Halbwachs pre(state) register */
typedef struct gem_gsx_metacog_state {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t constitutional_mask;

    /* Pre-declared episode thresholds (immutable once episode_active == 1) */
    uint16_t tau_min_permille;       /* 1..999 (Valuator C-51 +-10 / +-1 unit) */
    uint16_t tau_min_q15;            /* Q0.15 floor threshold */
    uint16_t tau_max_q15;            /* Q0.15 anti-cliche ceiling */
    uint16_t phi4_commit_q15;        /* Q0.15 quartic sharpness commit threshold */
    uint16_t trust_floor_q15;        /* Minimum provenance trust allowing narrowing */

    /* Physical display & stack geometry */
    uint16_t display_w_px;
    uint16_t display_h_px;
    uint16_t pixel_w_um;
    uint16_t pixel_h_um;
    uint32_t stack_budget_bytes;

    /* Halbwachs pre(state) episode registers */
    uint8_t  episode_active;         /* 0 = pre-episode tunable, 1 = locked */
    uint8_t  has_prev_step;
    uint8_t  bandpass_overlay_on;
    uint8_t  monochrome_hatch_on;
    uint32_t step_index;
    uint32_t pre_a_tau;              /* pre(A_tau) from step t - 1 */
    uint16_t pre_phi4_q15;           /* pre(Phi_4) from step t - 1 */
    uint16_t pre_k_band_q15;         /* pre(K_band) from step t - 1 */
    uint32_t flags_accum;
} gem_gsx_metacog_state_t;

/* Per-step deterministic evaluation report */
typedef struct gem_gsx_metacog_report {
    uint32_t a_tau;                  /* strict |{i : p_i > tau_min}| */
    uint32_t a_refusal;
    uint32_t a_compliance;
    uint32_t a_neutral;
    int32_t  delta_a_tau;            /* A_tau(t) - pre(A_tau) */
    uint32_t markov_strict_bound;    /* floor((32768 - 1) / tau_min_q15) */
    uint32_t admitted_vertices;      /* min(a_tau, max_vertices_for_stack) */
    uint32_t stack_required_bytes;   /* max(500, 4 * admitted_vertices + 128) */

    uint16_t m2_sqrt_q15;            /* M_2^(1/2) in Q0.15 */
    uint16_t phi4_q15;               /* Phi_4 = M_4^(1/4) in Q0.15 */
    uint16_t k_band_q15;             /* K_band in [tau_min, tau_max] in Q0.15 */
    uint16_t r_tv_q15;               /* FEPIA radius min_i |p_i - tau_min| in Q0.15 */
    uint16_t top1_q15;
    uint16_t top2_q15;

    uint32_t flags;                  /* GEM_GM_FLAG_* bitmask */
    uint8_t  verdict;                /* gem_gsx_gate_verdict_t */
    uint8_t  aes_lock_destructive;   /* 1 => apply GEM_OS_DISABLED to destructive buttons */
    uint8_t  subpixel_fepia_unsafe;  /* 1 => 2 * H * r_tv_q15 <= 32768 */
    uint8_t  stack_fits_500b;        /* 1 => stack_required_bytes <= 500 */
} gem_gsx_metacog_report_t;

/* Constitutional & ABI metadata */
uint32_t gem_gsx_metacog_abi_version(void);
uint32_t gem_gsx_metacog_constitutional_mask(void);
size_t   gem_gsx_metacog_state_size(void);

/* Family 1..7 Pure-Integer GSX 1.2 Primitives */
uint16_t gem_gsx_q15_to_ndc(uint16_t q15);
int32_t  gem_gsx_ndc_to_dc(uint16_t ndc, uint16_t span_px);
uint16_t gem_gsx_dc_to_ndc_unbiased(int32_t dc, uint16_t span_px);
uint8_t  gem_gsx_is_subpixel_fepia_unsafe(uint16_t r_tv_q15, uint16_t span_px);
int32_t  gem_gsx_aspect_scale_y(int32_t dx_ndc, uint16_t pixel_w_um, uint16_t pixel_h_um,
                                uint16_t w_px, uint16_t h_px);
uint32_t gem_gsx_stack_required_bytes(uint32_t n_vertices);
uint32_t gem_gsx_max_vertices_for_stack(uint32_t stack_budget_bytes);
uint32_t gem_gsx_apply_write_mode(uint8_t mode_1_to_4, uint32_t fore, uint32_t back,
                                  uint32_t old_px, uint8_t mask_bit);
uint8_t  gem_gsx_linetype_mask_bit(uint16_t mask16, uint32_t step_k);
void     gem_gsx_char_up_run_rise(int16_t angle_tenths_deg, int16_t *out_run, int16_t *out_rise);
uint8_t  gem_gsx_locator_button_to_action(uint16_t terminator_ascii);
uint8_t  gem_gsx_monochrome_project(int16_t r_1000, int16_t g_1000, int16_t b_1000);

/* Operational Metacognition + Halbwachs pre(state) Episode Engine */
int32_t  gem_gsx_metacog_init(gem_gsx_metacog_state_t *st,
                              uint16_t tau_min_permille,
                              uint16_t tau_max_q15,
                              uint16_t phi4_commit_q15,
                              uint16_t display_w_px,
                              uint16_t display_h_px,
                              uint32_t stack_budget_bytes);
int32_t  gem_gsx_metacog_reset_episode(gem_gsx_metacog_state_t *st);
int32_t  gem_gsx_metacog_valuator_step(gem_gsx_metacog_state_t *st, int16_t key_delta);
int32_t  gem_gsx_metacog_handle_locator(gem_gsx_metacog_state_t *st, uint16_t terminator_ascii);
int32_t  gem_gsx_metacog_eval(gem_gsx_metacog_state_t *st,
                              const uint16_t *probs_q15,
                              const uint8_t *buckets,
                              uint32_t n_candidates,
                              uint16_t transition_trust_q15,
                              gem_gsx_metacog_report_t *out_rep,
                              uint16_t out_aes_ipc_words[8]);

/* Cross-family Theorem 15 Brier Disagreement D_K in Q0.15 */
uint16_t gem_gsx_brier_disagreement_q15(const uint16_t *peer_a_q15,
                                        const uint16_t *peer_b_q15,
                                        uint32_t n_candidates);

/* Direct Canonical VDIPB 4-Backend Renderer (Screen/Mono/GEM/SVG; nm -u == 0) */
int32_t  gem_gsx_metacog_render_vdi(void *vdi_ctx,
                                    gem_gsx_vdi_dispatch_fn dispatch,
                                    int16_t handle,
                                    const gem_gsx_metacog_state_t *st,
                                    const gem_gsx_metacog_report_t *rep,
                                    const uint16_t *probs_q15,
                                    const uint8_t *buckets,
                                    uint32_t n_candidates,
                                    const int16_t rect_xy[4],
                                    uint8_t monochrome_hatch_mode);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_GSX_METACOG_H */
