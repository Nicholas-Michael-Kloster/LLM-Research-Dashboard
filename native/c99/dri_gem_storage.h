#ifndef ZOE_DRI_GEM_STORAGE_H
#define ZOE_DRI_GEM_STORAGE_H

/*
 * Zero-Heap Freestanding C99 GEM Storage Kernel (FastCDC + Q12 Shannon Entropy
 * + Kloster Byte-Simplex A_tau / Phi_4 + PackBits RLE + PT 2.0 TLV Validator).
 *
 * Guarantees:
 *   - -std=c99 -ffreestanding -nostdlib (nm -u == 0, bss == 0, zero FPU)
 *   - Zero heap allocations (caller-provided fixed structs & slices)
 *   - Exact shift-invariant FastCDC (Gear rolling hash, normalized masks)
 *   - Exact Q12 fixed-point Shannon empirical entropy H_0(X) in [0, 8*4096]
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

#define DRI_STORAGE_MAGIC          0x53544F52u /* 'STOR' */
#define DRI_STORAGE_ABI_VERSION    1u
#define DRI_STORAGE_Q15_ONE        32768u
#define DRI_STORAGE_H0_Q12_SCALE   4096u       /* 1.0 bit/byte == 4096 */
#define DRI_STORAGE_H0_MAX_Q12     32768u      /* 8.0 bits/byte == 32768 */

/* Presentation Team 2.0 custom TLV tag for embedded Storage CAS manifest */
#define DRI_PT2_TAG_STORAGE_CAS    0x53u       /* 'S' */

/* Tier recommendations derived strictly from empirical Shannon H_0(X) */
#define DRI_TIER_COMPRESS_LOCAL    0u  /* H_0 < 5.5 bits/byte: high lossless gain */
#define DRI_TIER_DEDUP_CAS         1u  /* 5.5 <= H_0 < 7.5: moderate gain + dedup */
#define DRI_TIER_OFFLOAD_COLD      2u  /* H_0 >= 7.5: near Shannon wall -> cold tier */

/* Status codes */
#define DRI_STOR_OK                0
#define DRI_STOR_ERR_INVAL        -1
#define DRI_STOR_ERR_BOUNDS       -2
#define DRI_STOR_ERR_CORRUPT      -3

typedef struct {
    uint64_t total_bytes;
    uint64_t shannon_min_bytes;   /* ceil(N * H_0 / 8) */
    uint32_t h0_q12;              /* empirical H_0 in [0..32768], /4096 -> bits/byte */
    uint32_t headroom_q15;        /* theoretical lossless savings ratio in Q15 */
    uint16_t a_tau;               /* Kloster A_tau(p_byte) over 256 symbols */
    uint16_t unique_bytes;        /* support size A_0(p_byte) in [0..256] */
    uint16_t phi4_q15;            /* Kloster quartic sharpness M_4^(1/4) in Q15 */
    uint16_t max_byte_prob_q15;   /* max_b p(b) in Q15 */
    uint32_t crc32c;              /* Castagnoli CRC-32C of input slice */
    uint8_t  tier_recommendation; /* DRI_TIER_* */
    uint8_t  advisory_only;
    uint8_t  clinical_action_authorized;
    uint8_t  cure_claim;
    uint8_t  wet_lab_validation_required;
    uint8_t  sentience_claimed;
    uint8_t  zoe_clone_claimed;
    uint8_t  l5_agi_qualified;
} dri_storage_stats_t;

typedef struct {
    uint64_t offset;
    uint32_t length;
    uint32_t crc32c;
    uint64_t fast_hash64;
} dri_cdc_chunk_t;

typedef struct {
    uint32_t total_records;
    uint32_t slide_records;
    uint32_t cas_records;
    uint32_t cas_payload_bytes;
    uint8_t  has_pt2_header;
    uint8_t  valid_tlv;
    uint8_t  pad[2];
} dri_ptp_storage_scan_t;

/* ABI & Metadata */
uint32_t dri_storage_abi_version(void);
size_t   dri_storage_stats_size(void);

/* Pure integer Castagnoli CRC-32C (0x82F63B78) */
uint32_t dri_storage_crc32c(const uint8_t *buf, size_t len, uint32_t seed);

/* Exact Q12 Shannon Entropy + Kloster A_tau(p_byte) + Phi_4(p_byte) analyzer */
int32_t  dri_storage_analyze_bytes(
    const uint8_t *buf,
    size_t len,
    uint16_t tau_q15,
    dri_storage_stats_t *out
);

/* Shift-invariant Gear-hash FastCDC chunker (returns chunk count or <0 on error) */
int32_t  dri_storage_fastcdc_split(
    const uint8_t *buf,
    size_t len,
    uint32_t min_sz,
    uint32_t avg_sz,
    uint32_t max_sz,
    dri_cdc_chunk_t *out_chunks,
    uint32_t max_chunks
);

/* Zero-heap GEM PackBits lossless RLE encode/decode (returns output bytes or <0) */
int32_t  dri_storage_packbits_encode(
    const uint8_t *src,
    size_t src_len,
    uint8_t *dst,
    size_t dst_cap
);

int32_t  dri_storage_packbits_decode(
    const uint8_t *src,
    size_t src_len,
    uint8_t *dst,
    size_t dst_cap
);

/* Presentation Team 2.0 .PTP TLV stream scanner (checks standard tags + 0x53 CAS tag) */
int32_t  dri_storage_scan_ptp_tlv(
    const uint8_t *buf,
    size_t len,
    dri_ptp_storage_scan_t *out
);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_GEM_STORAGE_H */
