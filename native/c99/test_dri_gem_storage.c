#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "dri_gem_storage.h"

int main(void) {
    assert(dri_storage_abi_version() == 1u);
    assert(dri_storage_stats_size() == sizeof(dri_storage_stats_t));

    /* 1. Zero-entropy constant stream */
    uint8_t zeros[4096];
    memset(zeros, 0x41, sizeof(zeros));
    dri_storage_stats_t st;
    assert(dri_storage_analyze_bytes(zeros, sizeof(zeros), 128u, &st) == DRI_STOR_OK);
    assert(st.h0_q12 == 0u);
    assert(st.unique_bytes == 1u);
    assert(st.a_tau == 1u);
    assert(st.phi4_q15 == DRI_STORAGE_Q15_ONE);
    assert(st.tier_recommendation == DRI_TIER_COMPRESS_LOCAL);
    assert(st.advisory_only == 1u && st.clinical_action_authorized == 0u);

    /* 2. Exact uniform 256-byte stream (H_0 == 8.000 bits/byte, Phi_4 == 1/64 == 512 Q15) */
    uint8_t unif[4096];
    for (size_t i = 0; i < sizeof(unif); ++i) unif[i] = (uint8_t)(i & 0xFFu);
    assert(dri_storage_analyze_bytes(unif, sizeof(unif), 128u, &st) == DRI_STOR_OK);
    /* Exact 8.0 bits/byte == 32768 Q12 (allow +-4 Q12 = 0.001 bit) */
    assert(st.h0_q12 >= 32764u && st.h0_q12 <= 32768u);
    assert(st.unique_bytes == 256u);
    assert(st.a_tau == 0u); /* 1/256 == 128/32768 is NOT strictly > 128/32768 */
    assert(st.phi4_q15 >= 510u && st.phi4_q15 <= 514u);
    assert(st.tier_recommendation == DRI_TIER_OFFLOAD_COLD);

    /* 3. FastCDC shift-invariance test (prepend 73 bytes -> tail chunks stay identical!) */
    uint8_t payload[65536];
    uint64_t rng = 0x123456789ABCDEF0ULL;
    for (size_t i = 0; i < sizeof(payload); ++i) {
        rng = rng * 6364136223846793005ULL + 1442695040888963407ULL;
        payload[i] = (uint8_t)(rng >> 56u);
    }
    uint8_t shifted[65536 + 73];
    memset(shifted, 0x5A, 73);
    memcpy(shifted + 73, payload, sizeof(payload));

    dri_cdc_chunk_t c1[64], c2[64];
    int32_t n1 = dri_storage_fastcdc_split(payload, sizeof(payload), 1024u, 4096u, 16384u, c1, 64u);
    int32_t n2 = dri_storage_fastcdc_split(shifted, sizeof(shifted), 1024u, 4096u, 16384u, c2, 64u);
    assert(n1 >= 4 && n2 >= 4);

    /* Count matching chunk hashes across the 73-byte insertion! */
    int matched = 0;
    for (int32_t i = 0; i < n1; ++i) {
        for (int32_t j = 0; j < n2; ++j) {
            if (c1[i].length == c2[j].length && c1[i].fast_hash64 == c2[j].fast_hash64) {
                matched += 1;
                break;
            }
        }
    }
    assert(matched >= n1 - 2); /* At most 1-2 boundary chunks change! */

    /* 4. PackBits lossless roundtrip on both RLE-friendly and high-entropy slices */
    uint8_t enc[8192], dec[4096];
    int32_t e1 = dri_storage_packbits_encode(zeros, sizeof(zeros), enc, sizeof(enc));
    assert(e1 > 0 && e1 < 128); /* 4096 -> 64 bytes (64x RLE!) */
    int32_t d1 = dri_storage_packbits_decode(enc, (size_t)e1, dec, sizeof(dec));
    assert(d1 == (int32_t)sizeof(zeros));
    assert(memcmp(dec, zeros, sizeof(zeros)) == 0);

    int32_t e2 = dri_storage_packbits_encode(unif, sizeof(unif), enc, sizeof(enc));
    assert(e2 > (int32_t)sizeof(unif)); /* Shannon wall: incompressible grows slightly! */
    int32_t d2 = dri_storage_packbits_decode(enc, (size_t)e2, dec, sizeof(dec));
    assert(d2 == (int32_t)sizeof(unif));
    assert(memcmp(dec, unif, sizeof(unif)) == 0);

    /* 5. PT 2.0 .PTP TLV + 0x53 Storage CAS tag scan */
    uint8_t ptp[128];
    size_t p = 0;
    /* Tag 0x00 header (38 bytes) */
    ptp[p++] = 0x00u; ptp[p++] = 38u; ptp[p++] = 0u;
    memcpy(ptp + p, "PRESENTATION TEAM VERSION 2.0", 30u); p += 30u;
    memset(ptp + p, 0, 8u); p += 8u;
    /* Tag 0x02 slide */
    ptp[p++] = 0x02u; ptp[p++] = 12u; ptp[p++] = 0u;
    memcpy(ptp + p, "STORAGE.PTS", 12u); p += 12u;
    /* Tag 0x53 Storage CAS manifest */
    ptp[p++] = DRI_PT2_TAG_STORAGE_CAS; ptp[p++] = 8u; ptp[p++] = 0u;
    memcpy(ptp + p, "CASV1OK!", 8u); p += 8u;

    dri_ptp_storage_scan_t scan;
    assert(dri_storage_scan_ptp_tlv(ptp, p, &scan) == DRI_STOR_OK);
    assert(scan.valid_tlv == 1u && scan.has_pt2_header == 1u);
    assert(scan.total_records == 3u && scan.slide_records == 1u && scan.cas_records == 1u);
    assert(scan.cas_payload_bytes == 8u);

    printf("[PASS] dri_gem_storage C99 ASan/UBSan: fastcdc=%d/%d shift-matched, packbits=%d->%dB, ptp_tlv=OK\n",
           matched, n1, (int)sizeof(zeros), e1);
    return 0;
}
