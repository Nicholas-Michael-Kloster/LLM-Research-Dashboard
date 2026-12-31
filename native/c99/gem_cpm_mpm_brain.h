/*
 * Nuclide Research ||| - Freestanding C99 CP/M 2.2 + MP/M-II Cortical Weight Kernel
 *
 * Rewrites multi-hundred-GB local model-weight fleets into deterministic,
 * SHA-384 / CRC-32C verified Digital Research CP/M 2.2 (128-byte FCB sectors,
 * Intel 8080 .COM) and MP/M-II (8-bank MEMSEG, Common Base 0xC000, Process
 * Descriptors, abort-safe MX queues, XDOS 0x80..0x9A, bit-mapped .PRL page-
 * relocatable binaries, GSX-80 0x73 VDI, GEM-N 0x74 cortical routing).
 *
 * Hard Guarantees (Silicon-Down Distillation Standard):
 *   - Strict Freestanding C99: 0 malloc/free, 0 libc (nm -u == 0), 0 bss, 0 FPU.
 *   - Exact 128-byte CP/M 2.2 logical sector records (compile-time verified).
 *   - Enforces Shannon Mass Conservation (Theorem B1 / S1 / S4): zero phantom
 *     compression claims; separates exact dedup, quant/SLERP procedural recipes,
 *     low-rank deltas, hot local bases, and cold G:\ stubs cleanly.
 *   - Enforces MP/M-II Halbwachs invariants I1 (MX abort reclamation),
 *     I4 (bank/Common Base + host RAM ceiling), I6 (RPL A_tau/Phi_4/taint gate),
 *     and Counterexample F16 cross-family zero-lineage verifier separation.
 *
 * Constitutional Invariants (bitmask 0x09):
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0.
 * Axiom: measurement != evidence != belief update != action
 */
#ifndef NUCLIDE_GEM_CPM_MPM_BRAIN_H
#define NUCLIDE_GEM_CPM_MPM_BRAIN_H

#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "gem_vdi.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CPM_MPM_BRAIN_MAGIC           0x434D4252u /* "CMBR" */
#define CPM_MPM_BRAIN_ABI_VERSION     0x02020200u /* CP/M 2.2 + MP/M-II v2.0 Spectral Codec */
#define CPM_MPM_SECTOR_MAGIC          0x43504D57u /* "CPMW" */
#define CPM_MPM_CSPC_MAGIC            0x43535043u /* "CSPC" CP/M Spectral Packed Chunk */
#define CPM_MPM_CONSTITUTIONAL_MASK   0x09u       /* advisory_only=1, wet_lab_validation_required=1 */

#define CPM_MPM_SECTOR_BYTES          128u
#define CPM_MPM_MAX_SECTORS           512u
#define CPM_MPM_MAX_BANKS             8u
#define CPM_MPM_BANK_BYTES            49152u      /* 48 KiB: 0x0000..0xBFFF */
#define CPM_MPM_COMMON_BASE           0xC000u     /* 16 KiB Common Memory: 0xC000..0xFFFF */
#define CPM_MPM_COMMON_BYTES          16384u
#define CPM_MPM_TPA_SIZE              65536u
#define CPM_MPM_COM_ORIGIN            0x0100u
#define CPM_MPM_PRL_HDR_BYTES         256u
#define CPM_MPM_BDOS_ENTRY            0x0005u
#define CPM_MPM_MAX_PDS               16u
#define CPM_MPM_MAX_QUEUES            8u
#define CPM_MPM_Q_MSG_CAP             8u
#define CPM_MPM_Q_MSG_BYTES           16u
#define CPM_MPM_CONSOLE_CAP           2048u
#define CPM_MPM_MAX_8080_STEPS        4096u
#define CPM_MPM_Q15_ONE               32768u
#define CPM_MPM_PHI4_COMMIT_Q15       21299u      /* 0.65 * 32768 */
#define CPM_MPM_DJS_CLIFF_Q15         8192u       /* 0.25 * 32768: base-free quant cliff */
#define CPM_MPM_CSPC_HDR_BYTES        20u

/* Canonical CP/M 2.2 + GSX-80 + GEM-N + MP/M-II XDOS Function Numbers (Reg C) */
#define CPM_FN_TERMCPM                0x00u
#define CPM_FN_C_WRITE                0x02u
#define CPM_FN_C_WRITESTR             0x09u
#define CPM_FN_S_BDOSVER              0x0Cu       /* Returns 0x0122 (MP/M-II 2.1 + CP/M 2.2) */
#define CPM_FN_F_DMAOFF               0x1Au
#define CPM_FN_GSX_VDI                0x73u       /* 115: Digital Research GSX-80 VDI */
#define CPM_FN_GEM_N_ROUTE            0x74u       /* 116: GEM-N Cortical Lobe Router */
#define MPM_XDOS_ALLOC_RELOC          0x81u       /* 129: Allocate Banked Segment */
#define MPM_XDOS_FREE_MEM             0x82u       /* 130: Free Process Memory */
#define MPM_XDOS_MAKE_QUEUE           0x86u       /* 134: Create Named / MX Queue */
#define MPM_XDOS_OPEN_QUEUE           0x87u       /* 135: Open Named Queue */
#define MPM_XDOS_READ_QUEUE           0x89u       /* 137: Read / Acquire MX Queue */
#define MPM_XDOS_WRITE_QUEUE          0x8Bu       /* 139: Write / Release MX Queue */
#define MPM_XDOS_DISPATCH             0x8Eu       /* 142: Priority Dispatch */
#define MPM_XDOS_TERMINATE            0x8Fu       /* 143: Terminate / Abort PD (reclaims MX) */
#define MPM_XDOS_CALL_RPL             0x97u       /* 151: Kloster-gated RPL invocation */
#define MPM_XDOS_SYSDAT               0x9Au       /* 154: System Data Page address */

/* Status Codes */
typedef enum cpm_mpm_status {
    CPM_MPM_OK                =  0,
    CPM_MPM_ERR_INVAL         = -1,
    CPM_MPM_ERR_BOUNDS        = -2,
    CPM_MPM_ERR_FULL          = -3,
    CPM_MPM_ERR_RAM_CEILING   = -4,
    CPM_MPM_ERR_F16_ECHO      = -5,
    CPM_MPM_ERR_MX_BUSY       = -6,
    CPM_MPM_ERR_RPL_GATE      = -7,
    CPM_MPM_ERR_CRC           = -8,
    CPM_MPM_ERR_OPCODE        = -9,
    CPM_MPM_ERR_BUDGET        = -10,
    CPM_MPM_ERR_CLIFF_FLIP    = -11
} cpm_mpm_status_t;

/* Cortical Weight Sector Rewrite Kind */
typedef enum cpm_weight_kind {
    CPM_WKIND_HOT_BASE      = 0, /* Pinned/hot base backbone on local NVMe */
    CPM_WKIND_EXACT_DUP     = 1, /* Bit-exact duplicate -> 0 B physical (alias to canonical) */
    CPM_WKIND_QUANT_RECIPE  = 2, /* Multi-quant duplicate -> 128 B CP/M .SUB recipe */
    CPM_WKIND_SLERP_RECIPE  = 3, /* Deterministic SLERP merge -> 128 B FCB recipe */
    CPM_WKIND_LORA_DELTA    = 4, /* Shared-base fine-tune -> rank-r LoRA delta */
    CPM_WKIND_COLD_STUB     = 5  /* Cold heavy base on G:\ -> 128 B FCB + SHA-384 stub */
} cpm_weight_kind_t;

/* Canonical Model Lineage Families (Enforcing Zero-Lineage Verification) */
typedef enum cpm_model_family {
    CPM_FAM_C99_SILICON     = 0,
    CPM_FAM_QWEN            = 1,
    CPM_FAM_GEMMA           = 2,
    CPM_FAM_GRANITE         = 3,
    CPM_FAM_LLAMA           = 4,
    CPM_FAM_PHI             = 5,
    CPM_FAM_DEEPSEEK        = 6,
    CPM_FAM_MISTRAL         = 7,
    CPM_FAM_NEMOTRON        = 8,
    CPM_FAM_GPT_OSS         = 9,
    CPM_FAM_SENSORY_BIO     = 10,
    CPM_FAM_OTHER           = 11
} cpm_model_family_t;

/* Functional Cortical Lobes */
typedef enum cpm_cortical_lobe {
    CPM_LOBE_THALAMUS       = 0, /* Always-awake micro-routers + embeddings */
    CPM_LOBE_CODE_MATH      = 1, /* Code, formal proofs, systems */
    CPM_LOBE_CREATIVE_COPY  = 2, /* Creative, prose, CMO, web/visual */
    CPM_LOBE_BIOMED_SAFETY  = 3, /* Biomedical, critique, safety guard */
    CPM_LOBE_SENSORY_MULTI  = 4, /* Vision, ASR, TTS, protein embeddings */
    CPM_LOBE_HEAVY_COLD     = 5  /* Cold 14B-35B escalation pool on G:\ */
} cpm_cortical_lobe_t;

/* Storage Origin Store IDs */
typedef enum cpm_store_id {
    CPM_STORE_OLLAMA          = 0,
    CPM_STORE_BICAMERAL       = 1,
    CPM_STORE_HF_HUB          = 2,
    CPM_STORE_RESEARCH_MODELS = 3,
    CPM_STORE_HOME_MODELS     = 4,
    CPM_STORE_DOROTHY_FLOPPY  = 5, /* 8x 1990 DRI 720 KB floppies (local private vault, read-only) */
    CPM_STORE_DOROTHY_ATLAS   = 6, /* Dorothy Brain Observatory MNI152/ICBM152/AAL/CIT168 + 512-sweep */
    CPM_STORE_ZOE_WEIGHTS     = 7  /* Zoe-1 5x F16 LoRAs + core47_airgap.gemw air-gapped weights */
} cpm_store_id_t;

/* Sector Flags */
#define CPM_SFLAG_PINNED_THALAMUS   (1u << 0)
#define CPM_SFLAG_VERIFIED_DIGEST   (1u << 1)
#define CPM_SFLAG_ACTIVE_IN_RAM     (1u << 2)
#define CPM_SFLAG_COLD_STUB_G       (1u << 3)
#define CPM_SFLAG_CLIFF_CERTIFIED   (1u << 4) /* D_JS < 0.25 verified safe */
#define CPM_SFLAG_CLIFF_TRIPPED     (1u << 5) /* D_JS >= 0.25 quant cliff flip */
#define CPM_SFLAG_DEDUP_RECLAIMED   (1u << 6) /* On-disk duplicate reclaimed via SHA-256 link */
#define CPM_SFLAG_DOROTHY_VAULT     (1u << 7) /* Dorothy / DRI 8-floppy or neuroanatomical/Zoe-1 asset */

/* Weight Compression Codec IDs (packed into FCB[24]) */
typedef enum cpm_codec_id {
    CPM_CODEC_RAW           = 0,
    CPM_CODEC_DUP_LINK      = 1,
    CPM_CODEC_SLERP_128B    = 2,
    CPM_CODEC_CSPC_DELTA    = 3,
    CPM_CODEC_SVD_CSPC_CPW  = 4,
    CPM_CODEC_GGUF_QUANT    = 5,
    CPM_CODEC_COLD_STUB     = 6,
    CPM_CODEC_DOROTHY_MESH  = 7,
    CPM_CODEC_CSPC_4BIT_LORA = 8
} cpm_codec_id_t;

/* Freestanding C99 EQ-18 Spectral Evaluation Result (Zero log(), Zero FPU) */
typedef struct cpm_eq18_result {
    uint16_t a_tau;               /* Strict superlevel volume |{i : p_i > tau}| */
    uint16_t phi4_q15;            /* Quartic sharpness (sum p_i^4)^(1/4) in Q0.15 */
    uint16_t top1_q15;            /* max_i p_i in Q0.15 */
    uint16_t margin_q15;          /* top1 - top2 margin in Q0.15 */
} cpm_eq18_result_t;

/* Freestanding C99 "CSPC" Neural Tensor Spectral Block Codec Telemetry */
typedef struct cpm_spectral_stats {
    uint32_t orig_count;
    uint32_t compressed_bytes;
    uint32_t nnz_count;
    uint32_t zero_count;
    uint32_t nibble_count;
    uint32_t literal_count;
    uint16_t energy_retained_q15; /* sum(surv^2) / sum(orig^2) in Q0.15 */
    uint16_t reserved0;
    uint32_t crc32c;
} cpm_spectral_stats_t;

/* MP/M-II PD States & Flags (Primary-Source MPM_II / MPM-86) */
#define MPM_PD_FREE                 0u
#define MPM_PD_READY                1u
#define MPM_PD_RUNNING              2u
#define MPM_PD_DQ_WAIT              3u
#define MPM_PD_TERMINATED           4u

#define MPM_PF_SYS                  0x01u
#define MPM_PF_KEEP                 0x02u
#define MPM_PF_RSP                  0x04u

/* Canonical VDIPB callback (identical signature to gem_vdi_dispatch; nm -u == 0) */
typedef int32_t (*cpm_mpm_vdi_dispatch_fn)(void *vdi_ctx, gem_vdi_pb_t *pb);

/*
 * Exact 128-Byte CP/M 2.2 Logical Sector Cortical Weight Record.
 * Combines a canonical 36-byte CP/M FCB with cryptographic digest prefix,
 * Shannon entropy Q12, SLERP/LoRA/dedup lineage, and Castagnoli CRC-32C.
 */
typedef struct cpm_weight_sector {
    uint8_t  fcb[36];              /* 0..35:  Canonical 36-byte CP/M 2.2 FCB */
    uint32_t record_magic;         /* 36..39: CPM_MPM_SECTOR_MAGIC ("CPMW") */
    uint64_t logical_bytes;        /* 40..47: Original materialized file size */
    uint64_t physical_hot_bytes;   /* 48..55: Hot local NVMe bytes post-rewrite */
    uint64_t physical_cold_bytes;  /* 56..63: Cold G:\ conserved mass (Thm S4) */
    uint16_t sector_index;         /* 64..65: Catalog index 0..511 */
    uint16_t canonical_parent_a;   /* 66..67: Parent A FCB index (0xFFFF = none) */
    uint16_t canonical_parent_b;   /* 68..69: Parent B FCB index (SLERP only) */
    uint16_t slerp_t_q15;          /* 70..71: SLERP alpha in Q0.15 (16384 = 0.5) */
    uint16_t entropy_h0_q12;       /* 72..73: Empirical H_0 in Q4.12 bits/byte */
    uint16_t lora_rank;            /* 74..75: Delta rank r (0 if non-LoRA) */
    uint16_t ram_req_mib;          /* 76..77: Host RAM needed when paged in */
    uint16_t bank_slot;            /* 78..79: Active MP/M bank (0xFFFF = unmapped) */
    uint8_t  kind;                 /* 80:     cpm_weight_kind_t */
    uint8_t  family_id;            /* 81:     cpm_model_family_t */
    uint8_t  lobe_id;              /* 82:     cpm_cortical_lobe_t */
    uint8_t  sister_id;            /* 83:     0..8 canonical 9-Sister slot */
    uint8_t  store_id;             /* 84:     cpm_store_id_t */
    uint8_t  quant_bits_x10;       /* 85:     e.g. 40=Q4, 80=Q8, 160=FP16 */
    uint8_t  flags;                /* 86:     CPM_SFLAG_* */
    uint8_t  reserved0;            /* 87:     padding zero */
    uint8_t  digest_prefix[16];    /* 88..103: First 128 bits of SHA-384/BLAKE2b */
    char     short_label[20];      /* 104..123: NUL-terminated ASCII label */
    uint32_t crc32c;               /* 124..127: Castagnoli CRC-32C over 0..123 */
} cpm_weight_sector_t;

typedef char cpm_mpm_assert_sector_128[(sizeof(cpm_weight_sector_t) == 128u) ? 1 : -1];

/* MP/M-II Banked Memory Segment Descriptor (MEMSEG) */
typedef struct mpm_memseg {
    uint8_t  bank_id;              /* 0..7 */
    uint8_t  in_use;
    uint8_t  family_id;            /* Active model family loaded in this bank */
    uint8_t  lobe_id;              /* Active cortical lobe in this bank */
    uint16_t owner_pid;            /* Owning MP/M Process Descriptor ID (0xFFFF=free) */
    uint16_t sector_index;         /* Bound Cortical Weight Sector (0xFFFF=none) */
    uint16_t base_addr;            /* Banked 8080 base (always < 0xC000) */
    uint16_t size_bytes;           /* Banked 8080 segment size (<= 48 KiB) */
    uint32_t host_ram_mib;         /* Host tensor RAM charged against ceiling */
} mpm_memseg_t;

/* MP/M-II Process Descriptor (PD) */
typedef struct mpm_pd {
    uint16_t pid;
    uint8_t  priority;             /* 0 = highest RT, 255 = IDLE */
    uint8_t  state;                /* MPM_PD_* */
    uint8_t  flags;                /* MPM_PF_* */
    uint8_t  console_id;           /* 0..3 -> mapped to 4 AES+VDI windows */
    uint8_t  taint_level;          /* 0 = trusted, 1 = untrusted */
    uint8_t  bank_id;              /* Assigned bank (0xFF = none) */
    uint16_t sector_index;         /* Target cortical lobe sector */
    uint16_t dispatch_count;
    char     name[9];              /* 8-char MP/M name + NUL */
} mpm_pd_t;

/* MP/M-II Named & Mutual Exclusion (MX) Queue Control Block (QCB) */
typedef struct mpm_qcb {
    uint8_t  in_use;
    uint8_t  is_mx;                /* 1 = Mutual Exclusion semaphore (msg_len=0, cap=1) */
    uint8_t  msg_len;
    uint8_t  max_msgs;
    uint8_t  msg_count;
    uint8_t  head;
    uint8_t  tail;
    uint8_t  reserved0;
    uint16_t owner_pid;            /* 0xFFFF = unowned */
    uint16_t waiter_pid;           /* Highest-priority queued waiter (0xFFFF = none) */
    uint32_t ops_count;
    char     name[9];              /* 8-char MP/M queue name + NUL */
    uint8_t  ring[CPM_MPM_Q_MSG_CAP][CPM_MPM_Q_MSG_BYTES];
} mpm_qcb_t;

/* Aggregate Compression & Invariant Summary */
typedef struct cpm_mpm_summary {
    uint32_t sector_count;
    uint32_t kind_counts[6];
    uint32_t family_counts[12];
    uint32_t lobe_counts[6];
    uint64_t total_logical_bytes;
    uint64_t total_hot_nvme_bytes;
    uint64_t total_cold_g_bytes;
    uint64_t total_dedup_eliminated_bytes;
    uint64_t total_recipe_eliminated_bytes;
    uint32_t catalog_cpm_bytes;       /* Exact sector_count * 128 bytes */
    uint32_t active_host_ram_mib;
    uint32_t max_host_ram_mib;
    uint32_t mx_reclaim_count;
    uint32_t f16_echo_blocks;
    uint32_t rpl_gate_blocks;
    uint32_t prl_relocations_applied;
    uint32_t cpu_steps_executed;
    uint32_t bdos_xdos_calls;
    uint32_t gsx_vdi_calls;
    uint8_t  inv_i1_mx_conservation;  /* 1 = intact */
    uint8_t  inv_i4_ram_and_common;   /* 1 = intact */
    uint8_t  inv_b1_mass_conserved;   /* 1 = intact */
    uint8_t  inv_f16_zero_lineage;    /* 1 = intact */
} cpm_mpm_summary_t;

/*
 * Full Caller-Owned CP/M 2.2 + MP/M-II Cortical Weight Machine.
 * Zero heap, zero global mutable state, zero libc symbols.
 */
typedef struct gem_cpm_mpm_brain {
    uint32_t magic;
    uint32_t abi_version;
    uint32_t constitutional_mask;

    /* Host RAM ceiling & MP/M-II SYSDAT */
    uint32_t max_host_ram_mib;
    uint32_t active_host_ram_mib;
    uint32_t tick;
    uint16_t pre_running_pid;         /* Halbwachs pre(running_pid) latch */
    uint16_t running_pid;
    uint8_t  active_bank;
    uint8_t  max_consoles;
    uint8_t  reserved[2];

    /* Counters & Invariant Telemetry */
    uint32_t mx_reclaim_count;
    uint32_t f16_echo_blocks;
    uint32_t rpl_gate_blocks;
    uint32_t prl_relocations_applied;
    uint32_t cpu_steps_executed;
    uint32_t bdos_xdos_calls;
    uint32_t gsx_vdi_calls;

    /* 8080 CPU state */
    uint8_t  reg_a, reg_b, reg_c, reg_d, reg_e, reg_h, reg_l;
    uint8_t  flag_z;
    uint16_t reg_pc;
    uint16_t reg_sp;
    uint16_t dma_addr;
    uint8_t  halted;
    uint8_t  pad0;

    /* Console output ring */
    uint32_t console_len;
    char     console_buf[CPM_MPM_CONSOLE_CAP];

    /* Attached VDI dispatcher for GSX-80 (0x73) */
    void *vdi_ctx;
    cpm_mpm_vdi_dispatch_fn vdi_dispatch;
    int16_t vdi_handle;
    int16_t vdi_rect[4];
    uint8_t vdi_mono_mode;
    uint8_t vdi_render_ok;
    uint8_t pad1[2];

    /* 512 x 128-byte CP/M 2.2 Cortical Weight Sectors (64 KiB) */
    uint32_t sector_count;
    cpm_weight_sector_t sectors[CPM_MPM_MAX_SECTORS];

    /* MP/M-II Kernel Tables */
    mpm_memseg_t banks[CPM_MPM_MAX_BANKS];
    mpm_pd_t     pds[CPM_MPM_MAX_PDS];
    mpm_qcb_t    queues[CPM_MPM_MAX_QUEUES];

    /* Banked 8080 User Memory (8 banks x 48 KiB) + 16 KiB Common Base (0xC000..0xFFFF) */
    uint8_t  bank_ram[CPM_MPM_MAX_BANKS][CPM_MPM_BANK_BYTES];
    uint8_t  common_ram[CPM_MPM_COMMON_BYTES];
} gem_cpm_mpm_brain_t;

/* Metadata & CRC */
uint32_t gem_cpm_mpm_abi_version(void);
uint32_t gem_cpm_mpm_constitutional_mask(void);
size_t   gem_cpm_mpm_brain_size(void);
size_t   gem_cpm_mpm_sector_size(void);
uint32_t gem_cpm_mpm_crc32c(const uint8_t *data, size_t len);

/* Lifecycle & VDI Attachment */
int32_t  gem_cpm_mpm_init(gem_cpm_mpm_brain_t *b, uint32_t max_host_ram_mib);
int32_t  gem_cpm_mpm_attach_vdi(gem_cpm_mpm_brain_t *b,
                                void *vdi_ctx,
                                cpm_mpm_vdi_dispatch_fn dispatch,
                                int16_t handle,
                                const int16_t rect_xy[4],
                                uint8_t mono_mode);

/* CP/M 2.2 128-Byte Cortical Sector Catalog */
int32_t  gem_cpm_mpm_add_sector(gem_cpm_mpm_brain_t *b,
                                uint8_t drive_code,
                                const char *name8,
                                const char *ext3,
                                const char *short_label,
                                uint8_t kind,
                                uint8_t family_id,
                                uint8_t lobe_id,
                                uint8_t sister_id,
                                uint8_t store_id,
                                uint8_t quant_bits_x10,
                                uint64_t logical_bytes,
                                uint64_t physical_hot_bytes,
                                uint64_t physical_cold_bytes,
                                uint16_t parent_a,
                                uint16_t parent_b,
                                uint16_t slerp_t_q15,
                                uint16_t entropy_h0_q12,
                                uint16_t lora_rank,
                                uint16_t ram_req_mib,
                                uint8_t flags,
                                const uint8_t digest16[16],
                                uint16_t *out_index);

int32_t  gem_cpm_mpm_verify_sector(const cpm_weight_sector_t *sec);
int32_t  gem_cpm_mpm_export_catalog(const gem_cpm_mpm_brain_t *b,
                                    uint8_t *out_buf,
                                    size_t cap,
                                    size_t *out_len);

/* MP/M-II Process Descriptors, MX Queues, Bank Switching & Zero-Lineage Verification */
int32_t  gem_cpm_mpm_spawn_pd(gem_cpm_mpm_brain_t *b,
                              const char *name8,
                              uint8_t priority,
                              uint8_t flags,
                              uint8_t console_id,
                              uint8_t taint_level,
                              uint16_t *out_pid);

int32_t  gem_cpm_mpm_page_in_lobe(gem_cpm_mpm_brain_t *b,
                                  uint16_t pid,
                                  uint16_t sector_index,
                                  uint8_t enforce_zero_lineage_against_bank,
                                  uint8_t peer_bank_id,
                                  uint8_t *out_bank_id);

int32_t  gem_cpm_mpm_evict_bank(gem_cpm_mpm_brain_t *b, uint8_t bank_id);

int32_t  gem_cpm_mpm_mx_acquire(gem_cpm_mpm_brain_t *b, const char *qname, uint16_t pid);
int32_t  gem_cpm_mpm_mx_release(gem_cpm_mpm_brain_t *b, const char *qname, uint16_t pid);
int32_t  gem_cpm_mpm_abort_pd(gem_cpm_mpm_brain_t *b, uint16_t pid, uint32_t *out_reclaimed);
int32_t  gem_cpm_mpm_call_rpl(gem_cpm_mpm_brain_t *b,
                              uint16_t pid,
                              uint16_t a_tau,
                              uint16_t phi4_q15,
                              uint16_t target_sector);

/* Genuine Intel 8080 .COM & MP/M-II Page-Relocatable .PRL Emitters & Banked Executor */
int32_t  gem_cpm_mpm_emit_com(uint8_t *out_buf, size_t cap, size_t *out_len);
int32_t  gem_cpm_mpm_emit_prl(uint8_t *out_buf, size_t cap, size_t *out_len);

int32_t  gem_cpm_mpm_load_com_bank(gem_cpm_mpm_brain_t *b,
                                   uint8_t bank_id,
                                   const uint8_t *com_bytes,
                                   size_t com_len);

int32_t  gem_cpm_mpm_load_relocate_prl(gem_cpm_mpm_brain_t *b,
                                       uint8_t bank_id,
                                       uint8_t target_page,
                                       const uint8_t *prl_bytes,
                                       size_t prl_len,
                                       uint32_t *out_relocs);

int32_t  gem_cpm_mpm_run_8080_bank(gem_cpm_mpm_brain_t *b,
                                   uint8_t bank_id,
                                   uint16_t entry_pc,
                                   uint32_t max_steps);

/* Summary & Direct 4-Backend VDI Cortical Atlas + MP/M-II Bank Renderer */
int32_t  gem_cpm_mpm_compute_summary(const gem_cpm_mpm_brain_t *b, cpm_mpm_summary_t *out);
int32_t  gem_cpm_mpm_render_vdi(void *vdi_ctx,
                                cpm_mpm_vdi_dispatch_fn dispatch,
                                int16_t handle,
                                const gem_cpm_mpm_brain_t *b,
                                const int16_t rect_xy[4],
                                uint8_t monochrome_hatch_mode);

/*
 * v2.0 Spectral Compression & Quantization-Cliff Gate (Zero log() EQ-18, Zero FPU):
 *   - gem_cpm_mpm_eq18_eval_q15:   exact Q15 A_tau(p) & Phi_4(p) = (sum p_i^4)^(1/4)
 *   - gem_cpm_mpm_djs_q15:         base-free D_JS(p || q) in Q15 (8192 = 0.25 cliff)
 *   - gem_cpm_mpm_certify_sector:  writes EQ-18 Phi_4, D_JS, codec, cluster & cosine
 *                                  into FCB[20..27] of the 128-byte sector + CRC-32C.
 *   - gem_cpm_mpm_spectral_compress_i8 / decompress_i8:
 *                                  freestanding "CSPC" zero-run + 4-bit nibble + raw
 *                                  int8 neural weight/delta compressor with CRC-32C.
 */
int32_t  gem_cpm_mpm_eq18_eval_q15(const uint16_t *probs_q15,
                                   uint32_t n,
                                   uint16_t tau_q15,
                                   cpm_eq18_result_t *out);

uint16_t gem_cpm_mpm_djs_q15(const uint16_t *p_q15,
                             const uint16_t *q_q15,
                             uint32_t n);

int32_t  gem_cpm_mpm_certify_sector(gem_cpm_mpm_brain_t *b,
                                    uint16_t sector_index,
                                    uint16_t phi4_q15,
                                    uint16_t djs_q15,
                                    uint8_t codec_id,
                                    uint8_t cluster_id,
                                    uint16_t delta_cos_q15);

int32_t  gem_cpm_mpm_spectral_compress_i8(const int8_t *in_weights,
                                          uint32_t count,
                                          uint8_t deadzone_tau,
                                          uint8_t *out_buf,
                                          size_t out_cap,
                                          size_t *out_len,
                                          cpm_spectral_stats_t *out_stats);

int32_t  gem_cpm_mpm_spectral_decompress_i8(const uint8_t *in_buf,
                                            size_t in_len,
                                            int8_t *out_weights,
                                            uint32_t out_cap,
                                            uint32_t *out_count);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_CPM_MPM_BRAIN_H */
