#ifndef ZOE_DRI_AI_INTUITIVE_H
#define ZOE_DRI_AI_INTUITIVE_H

/*
 * Pillar 17: Zero-Heap Freestanding C99 AI-Intuitive Silicon & Universal
 * Star-Edge Infrastructure Core (Nuclide Research ||| GEM Core-47 AI).
 *
 * Synthesizes verified CERN 130nm/FPGA silicon mechanisms with Operational
 * Metacognition in pure portable C99 (zero malloc, zero libc, zero FPU,
 * zero 64-bit software division for bare-metal x86/ARM64/RV64/WASM):
 *   1. System-1 Associative L0ID + 1-Cycle PQ/LSH CAM + 22-LUT Daisy-Chain
 *      Serial Sort + CFGLUT runtime threshold scan register.
 *   2. Exact Fixed-Point Q15 Kloster A_tau(p), Quartic Sharpness Phi_4(p),
 *      Layer-Cake Bandpass K_band(p), and Capped-Tsallis p*(x) (0.0% tail leak,
 *      anti-cliche tau_max cap, wide-cluster attention-sink veto).
 *   3. Hardware 2-Bit Per-Token Provenance Taint Firewall + Monotone RWEDMask
 *      Capability Attenuation + Two-Key Destructive Interlock + Structural
 *      2-of-3 Bitwise TMR Policy Registers + 64-Slot BCM Freeze Flight Recorder.
 *   4. Draughts 32-Square KV-Cache Bitboard (Kings=Attention Sinks, Men=Stream,
 *      Single-Corner=Quarantine, Law 16-17 Huff, 40-Move Thrash Draw Lock) +
 *      IOMMU/PMP Capability-Bounded Wupper Endless DMA + Halbwachs pre(state)
 *      Epoch Barrier + eFUSE-Locked FFTV Resonant Loop Veto.
 *   5. 16-Port Universal GEM Star-Edge Plug-and-Adopt Membrane (Single-Corner
 *      Quarantine -> Attestation -> Active Semantic Port -> Isolated Fault ->
 *      Atomic DVRUNLK Detach) with hard Zero-Carrier/eSIM Write Lock.
 *
 * All 7 non-clinical constitutional invariants are enforced via dri_abi.yaml.
 */

#include "dri_cern_primitives.h"
#include "dri_comms_v2.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Draughts 32-square canonical bitmasks (mirrored from dri_kernel.h). */
#define DRI_AI_KV_EVEN_RANKS      0x0F0F0F0Fu
#define DRI_AI_KV_ODD_RANKS       0xF0F0F0F0u
#define DRI_AI_KV_DOUBLE_CORNERS  0x88000011u
#define DRI_AI_KV_SINGLE_CORNERS  0x10000008u
#define DRI_AI_KV_DRAW_LIMIT      40u

/* Default Q15 thresholds (32768 == 1.0). */
#define DRI_AI_Q15_ONE            32768u
#define DRI_AI_TAU_MIN_DEFAULT    3932u   /* 0.12 in Q15 */
#define DRI_AI_TAU_MAX_DEFAULT    16384u  /* 0.50 in Q15 */
#define DRI_AI_PHI4_COMMIT_DEF    23593u  /* 0.72 in Q15 */
#define DRI_AI_TSALLIS_LAM_DEF    8192u   /* 0.25 in Q15 */

/* Bitflags inside TMR-protected policy word (self-scrubbing 2-of-3 TMR). */
#define DRI_AI_POL_ADVISORY_LOCK   (1u << 0)
#define DRI_AI_POL_TAINT_ENFORCE   (1u << 1)
#define DRI_AI_POL_FFTV_EFUSE_LOCK (1u << 2)
#define DRI_AI_POL_DMA_PMP_LOCK    (1u << 3)
#define DRI_AI_POL_ZERO_CARRIER    (1u << 4)
#define DRI_AI_POL_SYS1_ENABLE     (1u << 5)
#define DRI_AI_POL_SYS2_TSALLIS    (1u << 6)
#define DRI_AI_POL_R3_PREEMPT_LP   (1u << 7)

typedef struct {
    uint32_t token_id;
    uint8_t  taint_class;   /* DRI_TAINT_SYS_TRUSTED..DRI_TAINT_TOOL_UNTRUSTED */
    uint8_t  cap_mask;      /* DRI_AI_CAP_READ..DRI_AI_CAP_DMA */
    uint16_t l0_id;         /* 0..255 CERN Star L0ID working-memory slot */
} dri_ai_tagged_token_t;

typedef struct {
    uint8_t  valid;
    uint8_t  taint_class;
    uint8_t  l0_id;
    uint8_t  kv_draughts_sq;            /* 1..32 bound Draughts KV slab */
    int16_t  key_q15[DRI_AI_CAM_DIM];   /* 8-dim PQ/LSH semantic key */
    uint32_t payload_tag;
    uint32_t hit_count;
} dri_ai_cam_slot_t;

typedef struct {
    uint16_t probs_q15[DRI_AI_MAX_LOGITS]; /* exact sum == 32768, 0 <= p_i <= tau_max */
    uint32_t a_tau;                        /* strict count |{i : p_i > tau_min}| */
    uint16_t phi4_q15;                     /* M_4^(1/4) quartic sharpness in Q15 */
    uint16_t k_band_q15;                   /* int_{tau_min}^{tau_max} A_tau(p) d(tau) */
    uint8_t  support_size;
    uint8_t  cliche_capped_count;
    uint8_t  tail_leak_zero;               /* 1 when zero strictly positive mass < tau_min */
    uint8_t  wide_cluster_veto;            /* 1 when top-1 hits tau_max monopoly ceiling */
    uint8_t  route_verdict;                /* DRI_AI_ROUTE_* */
    uint8_t  deliberation_required;
    uint16_t sister_fork_mask;             /* 9-bit Honeycomb parallel branch mask */
} dri_ai_intuition_out_t;

typedef struct {
    uint64_t phys_base;
    uint32_t byte_len;
    uint8_t  cap_mask;
    uint8_t  taint_class;
    uint8_t  draughts_sq;
    uint8_t  epoch_id;
    uint32_t crc32c;
} dri_ai_dma_desc_t;

typedef struct {
    uint8_t  active;
    uint8_t  port_id;          /* 0..15 Star Port */
    uint8_t  leaf_class;       /* DRI_LEAF_* */
    uint8_t  state;            /* DRI_LEAF_DETACHED..DRI_LEAF_ISOLATED_FAULT */
    uint8_t  taint_class;      /* starts untrusted until explicitly attested */
    uint8_t  cap_mask;         /* monotone RWEDMask ceiling */
    uint8_t  draughts_sq;      /* starts in Single-Corner 4 or 29 */
    uint8_t  vpin_gated;       /* 1 = Entry 025 Audio/Visual VPIN shield active */
    uint32_t attest_crc32c;
    uint32_t epoch_joined;
    uint32_t fault_count;
    char     name[DRI_AI_LEAF_NAME_LEN];
} dri_star_leaf_t;

typedef struct {
    /* TMR-protected policy & constitutional register (2-of-3 self-scrubbing) */
    dri_tmr32_t policy_tmr;

    /* Halbwachs synchronous mode & epoch barrier state */
    uint8_t  mode;
    uint8_t  pre_mode;
    uint8_t  epoch_id;
    uint8_t  hotplug_epoch;
    uint8_t  active_star_port;
    uint8_t  cfglut_ver;
    uint8_t  last_route;
    uint8_t  last_a_tau;

    /* Runtime CFGLUT-mutable metacognitive thresholds (Q15) */
    uint16_t tau_min_q15;
    uint16_t tau_max_q15;
    uint16_t lam_q15;
    uint16_t phi4_commit_q15;

    /* Last Tsallis / CAM / Star-Hub telemetry */
    uint16_t last_phi4_q15;
    uint16_t last_k_band_q15;
    uint16_t last_sister_fork_mask;
    uint8_t  last_cam_hit;
    uint8_t  last_cam_slot;
    uint8_t  last_cam_l0id;
    uint8_t  last_pr_valid;
    uint8_t  last_lp_valid;
    uint8_t  last_sparse_clusters;
    uint8_t  last_support_size;
    uint8_t  last_capped_count;
    uint8_t  last_tail_leak_zero;
    uint8_t  last_wide_cluster_veto;
    uint8_t  last_delib_req;
    uint8_t  last_taint_class;
    uint8_t  last_rwed_mask;
    uint8_t  pixel_peer_online;

    /* Hardware IOMMU / PMP DMA range bounds */
    uint64_t dma_pmp_lo;
    uint64_t dma_pmp_hi;
    uint32_t dma_submitted;
    uint32_t dma_oob_faults;

    /* Security, taint, capability & Two-Key counters */
    uint32_t taint_faults;
    uint32_t cap_faults;
    uint32_t epoch_switches;
    uint32_t cam_hits;
    uint32_t cam_misses;
    uint32_t pr_preemptions;
    dri_twokey_t twokey;

    /* Embedded Draughts 32-Square KV-Cache Bitboard */
    uint32_t kv_men_mask;
    uint32_t kv_kings_mask;
    uint32_t kv_quarantine_mask;
    uint32_t kv_expired_mask;
    uint8_t  kv_moves_no_progress;
    uint8_t  kv_draw_lock;
    uint16_t kv_huff_reclaims;

    /* eFUSE-locked FFTV loop veto + BCM forensic ring + Wupper SPSC DMA ring */
    dri_fftv_t          fftv;
    dri_forensic_ring_t forensic;
    dri_spsc_ring_t     dma_ring;

    /* 64-slot Associative CAM + 16-Port Universal Star-Edge Leaf Registry */
    dri_ai_cam_slot_t cam[DRI_AI_CAM_SLOTS];
    dri_star_leaf_t   leaves[DRI_AI_STAR_PORTS];
} dri_ai_ctx_t;

/* Lifecycle & packed 32-bit hardware status registers (matches dri_abi.yaml v2.0.0) */
void     dri_ai_ctx_init(dri_ai_ctx_t *ctx, uint64_t dma_pmp_lo, uint64_t dma_pmp_hi);
uint32_t dri_ai_intuition_ctl_reg(const dri_ai_ctx_t *ctx);
uint32_t dri_ai_taint_cap_ctl_reg(const dri_ai_ctx_t *ctx);
uint32_t dri_ai_cam_r3_status_reg(const dri_ai_ctx_t *ctx);
uint32_t dri_ai_tsallis_bandpass_reg(const dri_ai_ctx_t *ctx);
uint32_t dri_ai_star_edge_ctl_reg(const dri_ai_ctx_t *ctx);

/* Runtime CFGLUT threshold scan reconfiguration (microsecond live tuning) */
int32_t  dri_ai_cfglut_reconfig(dri_ai_ctx_t *ctx, uint16_t tau_min_q15,
                                uint16_t tau_max_q15, uint16_t lam_q15,
                                uint16_t phi4_commit_q15);

/* Hardware Monotone RWEDMask Capability Attenuation + 2-Bit Taint Execution Gate */
int32_t  dri_ai_cap_reduce(uint8_t curr_mask, uint8_t keep_mask, uint8_t *out_mask);
int32_t  dri_ai_taint_gate_exec(dri_ai_ctx_t *ctx, const dri_ai_tagged_token_t *tok,
                                uint8_t req_cap, uint8_t destructive, uint32_t twokey_nonce);

/* CERN Hypothesis Fig. 3.3 Daisy-Chain Serial Sort ("winner stays, loser moves on") */
uint32_t dri_ai_serial_sort_topk_q15(const int16_t *scores, uint32_t n,
                                     uint32_t k, int16_t *out_vals, uint8_t *out_idx);

/* 1-Cycle PQ/LSH Associative CAM + L0ID Working Memory + R3 Priority Readout */
int32_t  dri_ai_cam_insert(dri_ai_ctx_t *ctx, uint8_t l0_id, uint8_t taint_class,
                           const int16_t key_q15[DRI_AI_CAM_DIM], uint32_t payload_tag,
                           uint8_t want_king_kv);
int32_t  dri_ai_cam_query_r3(dri_ai_ctx_t *ctx, const int16_t query_q15[DRI_AI_CAM_DIM],
                             int32_t threshold_q15, uint8_t *out_slot, uint8_t *out_pr_valid);

/* Draughts 32-Square KV-Cache Slab Allocator (Kings=Sinks, Men=Stream, SC=Quarantine) */
int32_t  dri_ai_kv_alloc_slab(dri_ai_ctx_t *ctx, uint8_t want_king, uint8_t quarantine,
                              uint8_t *out_sq);
int32_t  dri_ai_kv_free_slab(dri_ai_ctx_t *ctx, uint8_t sq);

/* Exact Fixed-Point Q15 Capped-Tsallis p*(x) + A_tau(p) + Phi_4(p) + K_band(p) */
int32_t  dri_ai_capped_tsallis_q15(const int16_t *q_scores_q15, size_t n,
                                   uint16_t tau_min_q15, uint16_t tau_max_q15,
                                   uint16_t lam_q15, uint16_t phi4_commit_q15,
                                   dri_ai_intuition_out_t *out);

/* Full Bicameral Star-Hub Step (Taint -> FFTV -> Capped-Tsallis -> R3/L1/Abstain) */
int32_t  dri_ai_star_step(dri_ai_ctx_t *ctx, uint8_t port_id, uint64_t now_tick,
                          const dri_ai_tagged_token_t *tok, const int16_t *q_scores_q15,
                          size_t n_scores, dri_ai_intuition_out_t *out);

/* Halbwachs Synchronous pre(state) Mode-Switch Barrier (Fixes HSIO Frame 5740) */
int32_t  dri_ai_epoch_switch_barrier(dri_ai_ctx_t *ctx, uint8_t new_mode);

/* IOMMU/PMP Capability-Bounded Wupper DMA Submit (Fixes Wupper arbitrary mmap) */
int32_t  dri_ai_dma_submit(dri_ai_ctx_t *ctx, const dri_ai_dma_desc_t *desc,
                           const uint8_t *payload, uint16_t payload_len);

/* Universal GEM Star-Edge Plug-and-Adopt Membrane (Any Device / Peer / Socket) */
int32_t  dri_star_leaf_attach(dri_ai_ctx_t *ctx, const char *name, uint8_t leaf_class,
                              uint8_t *out_port_id);
int32_t  dri_star_leaf_attest_and_grant(dri_ai_ctx_t *ctx, uint8_t port_id,
                                        uint32_t attest_crc32c, uint8_t granted_cap_mask,
                                        uint8_t trusted_hid);
int32_t  dri_star_leaf_isolate_fault(dri_ai_ctx_t *ctx, uint8_t port_id, uint32_t fault_code);
int32_t  dri_star_leaf_detach(dri_ai_ctx_t *ctx, uint8_t port_id);
int32_t  dri_star_leaf_check_carrier_policy(const dri_ai_ctx_t *ctx, uint8_t write_carrier_esim);

/* Self-contained Pillar 17 Power-On BIST (used by x86/ARM64/RV64/WASM kmain) */
int32_t  dri_ai_run_bist(dri_ai_ctx_t *ctx);

const char *dri_ai_route_name(uint8_t route);
const char *dri_ai_taint_name(uint8_t taint);
const char *dri_star_leaf_class_name(uint8_t leaf_class);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_AI_INTUITIVE_H */
