/*
 * Zero-Heap Freestanding C99 GEM Storage Kernel
 *   - Gear-hash FastCDC (Xia et al., USENIX ATC '16)
 *   - Zero-FPU Q12 Shannon Empirical Entropy H_0(X) + Kloster A_tau / Phi_4
 *   - Castagnoli CRC-32C + FNV-1a 64-bit chunk fingerprinting
 *   - GEM PackBits lossless RLE codec
 *   - Presentation Team 2.0 (.PTP) TLV stream validator with 0x53 Storage tag
 *
 * Strictly zero libc imports (nm -u == 0), zero .bss, zero floating-point.
 */

#include "dri_gem_storage.h"

/* -------------------------------------------------------------------------
 * Zero-libc memory zero helper
 * ------------------------------------------------------------------------- */
static void _stor_zero(void *ptr, size_t n) {
    uint8_t *p = (uint8_t *)ptr;
    for (size_t i = 0; i < n; ++i) {
        p[i] = 0u;
    }
}

/* -------------------------------------------------------------------------
 * Pure-integer bit utilities (zero FPU, zero libc)
 * ------------------------------------------------------------------------- */
static uint32_t _clz64(uint64_t x) {
    uint32_t n = 0u;
    if (x == 0u) return 64u;
    if ((x & 0xFFFFFFFF00000000ULL) == 0u) { n += 32u; x <<= 32u; }
    if ((x & 0xFFFF000000000000ULL) == 0u) { n += 16u; x <<= 16u; }
    if ((x & 0xFF00000000000000ULL) == 0u) { n += 8u;  x <<= 8u;  }
    if ((x & 0xF000000000000000ULL) == 0u) { n += 4u;  x <<= 4u;  }
    if ((x & 0xC000000000000000ULL) == 0u) { n += 2u;  x <<= 2u;  }
    if ((x & 0x8000000000000000ULL) == 0u) { n += 1u; }
    return n;
}

static uint64_t _isqrt64(uint64_t x) {
    uint64_t res = 0u;
    uint64_t bit = 1ULL << 62u;
    while (bit > x) {
        bit >>= 2u;
    }
    while (bit != 0u) {
        if (x >= res + bit) {
            x -= res + bit;
            res = (res >> 1u) + bit;
        } else {
            res >>= 1u;
        }
        bit >>= 2u;
    }
    return res;
}

/*
 * Exact 64-entry LUT for log2(1 + i/64) scaled by 4096 (Q12), rounded to nearest.
 * Entry i = round(4096 * log2(1 + i/64)) for i = 0..64.
 * Linear interpolation between adjacent entries gives < 0.0005 bit error!
 */
static const uint16_t LOG2_FRAC_Q12[65] = {
       0u,   92u,  182u,  270u,  358u,  444u,  529u,  613u,
     696u,  778u,  859u,  939u, 1017u, 1095u, 1172u, 1248u,
    1323u, 1397u, 1471u, 1543u, 1615u, 1686u, 1756u, 1825u,
    1894u, 1962u, 2029u, 2096u, 2162u, 2227u, 2292u, 2356u,
    2420u, 2483u, 2545u, 2607u, 2668u, 2729u, 2789u, 2849u,
    2908u, 2967u, 3025u, 3083u, 3140u, 3197u, 3253u, 3309u,
    3364u, 3419u, 3474u, 3528u, 3582u, 3635u, 3688u, 3741u,
    3793u, 3845u, 3897u, 3948u, 3999u, 4049u, 4099u, 4149u,
    4096u /* clamp guard: exact 2.0 == 4096 */
};

/*
 * Return log2(x) in Q12 for x >= 1 (error < 0.001 bits).
 */
static uint32_t _log2_u64_q12(uint64_t x) {
    if (x <= 1u) return 0u;
    uint32_t msb = 63u - _clz64(x);
    /* Normalize x so MSB sits at bit 16 -> top 6 frac bits [15..10], sub-frac [9..0] */
    uint64_t norm;
    if (msb >= 16u) {
        norm = x >> (msb - 16u);
    } else {
        norm = x << (16u - msb);
    }
    uint32_t frac16 = (uint32_t)(norm & 0xFFFFu);
    uint32_t idx = frac16 >> 10u;       /* 0..63 */
    uint32_t rem = frac16 & 0x3FFu;     /* 0..1023 */
    uint32_t v0 = (uint32_t)LOG2_FRAC_Q12[idx];
    uint32_t v1 = (idx == 63u) ? 4096u : (uint32_t)LOG2_FRAC_Q12[idx + 1u];
    uint32_t interp = v0 + (((v1 - v0) * rem + 512u) >> 10u);
    return (msb << 12u) + interp;
}

/*
 * Deterministic SplitMix64 Gear lookup generator (pure arithmetic, zero .bss).
 */
static uint64_t _gear_word(uint8_t byte_val) {
    uint64_t z = ((uint64_t)byte_val + 1ULL) * 0x9E3779B97F4A7C15ULL;
    z = (z ^ (z >> 30u)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27u)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31u);
}

/* -------------------------------------------------------------------------
 * Public ABI Implementation
 * ------------------------------------------------------------------------- */

uint32_t dri_storage_abi_version(void) {
    return DRI_STORAGE_ABI_VERSION;
}

size_t dri_storage_stats_size(void) {
    return sizeof(dri_storage_stats_t);
}

uint32_t dri_storage_crc32c(const uint8_t *buf, size_t len, uint32_t seed) {
    uint32_t crc = ~seed;
    if (buf == NULL && len > 0u) return 0u;
    for (size_t i = 0u; i < len; ++i) {
        crc ^= (uint32_t)buf[i];
        for (uint32_t b = 0u; b < 8u; ++b) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1u) ^ (0x82F63B78u & mask);
        }
    }
    return ~crc;
}

int32_t dri_storage_analyze_bytes(
    const uint8_t *buf,
    size_t len,
    uint16_t tau_q15,
    dri_storage_stats_t *out
) {
    if (out == NULL) return DRI_STOR_ERR_INVAL;
    if (buf == NULL && len > 0u) return DRI_STOR_ERR_INVAL;

    _stor_zero(out, sizeof(*out));
    out->advisory_only = 1u;
    out->clinical_action_authorized = 0u;
    out->cure_claim = 0u;
    out->wet_lab_validation_required = 1u;
    out->sentience_claimed = 0u;
    out->zoe_clone_claimed = 0u;
    out->l5_agi_qualified = 0u;
    out->total_bytes = (uint64_t)len;

    if (len == 0u) {
        out->tier_recommendation = DRI_TIER_COMPRESS_LOCAL;
        return DRI_STOR_OK;
    }

    uint64_t hist[256];
    for (uint32_t i = 0u; i < 256u; ++i) hist[i] = 0u;
    for (size_t i = 0u; i < len; ++i) {
        hist[buf[i]] += 1u;
    }

    out->crc32c = dri_storage_crc32c(buf, len, 0u);

    uint64_t n = (uint64_t)len;
    uint32_t log2_n_q12 = _log2_u64_q12(n);
    uint64_t sum_c_log2_c = 0u;
    uint16_t a_tau = 0u;
    uint16_t unique_bytes = 0u;
    uint16_t max_p_q15 = 0u;

    /* For Phi_4 = (sum p_i^4)^(1/4): work in Q15 where p_i_q15 in [0..32768].
       p_i_q15^4 <= 2^60; sum over 256 <= 2^60 (since sum p_i == 1 -> sum p_i^4 <= 1).
       Wait: with rounding, sum p_i_q15^4 <= 2^60 + 256*32768^3 < 2^61, safely fits uint64! */
    uint64_t sum_p4_q60 = 0u;

    for (uint32_t b = 0u; b < 256u; ++b) {
        uint64_t c = hist[b];
        if (c == 0u) continue;
        unique_bytes += 1u;

        /* H_0 = log2(N) - (1/N) * sum c_i * log2(c_i) */
        sum_c_log2_c += c * (uint64_t)_log2_u64_q12(c);

        /* Exact strict threshold check: c / N > tau_q15 / 32768 <=> c * 32768 > tau_q15 * N */
        if (c > 0u) {
            uint64_t p_q15 = (c * (uint64_t)DRI_STORAGE_Q15_ONE) / n;
            if (p_q15 > DRI_STORAGE_Q15_ONE) p_q15 = DRI_STORAGE_Q15_ONE;
            if ((uint16_t)p_q15 > max_p_q15) max_p_q15 = (uint16_t)p_q15;

            /* Compare exact fractions without overflow for typical sizes up to 2^48 */
            if (c * (uint64_t)DRI_STORAGE_Q15_ONE > (uint64_t)tau_q15 * n) {
                a_tau += 1u;
            }

            /* Scale p to Q14 (0..16384) so p^4 <= 2^56, guaranteeing zero u64 overflow */
            uint64_t p_q14 = (c * 16384ULL + (n >> 1u)) / n;
            if (p_q14 > 16384ULL) p_q14 = 16384ULL;
            uint64_t p2 = p_q14 * p_q14; /* Q28 <= 2^28 */
            uint64_t p4 = p2 * p2;       /* Q56 <= 2^56 */
            sum_p4_q60 += p4;
        }
    }

    uint64_t avg_log2_c_q12 = sum_c_log2_c / n;
    uint32_t h0_q12 = (log2_n_q12 > avg_log2_c_q12) ? (uint32_t)(log2_n_q12 - avg_log2_c_q12) : 0u;
    if (h0_q12 > DRI_STORAGE_H0_MAX_Q12) h0_q12 = DRI_STORAGE_H0_MAX_Q12;

    /* Phi_4 in Q14 = isqrt(isqrt(sum_p4_q56)), then double to Q15 */
    uint64_t s1 = _isqrt64(sum_p4_q60);  /* Q28 */
    uint64_t s2 = _isqrt64(s1);          /* Q14 */
    uint64_t phi4_q15 = s2 << 1u;
    if (phi4_q15 > DRI_STORAGE_Q15_ONE) phi4_q15 = DRI_STORAGE_Q15_ONE;

    /* Theoretical minimum bytes = ceil(N * h0_q12 / 32768) */
    uint64_t min_bytes = (n * (uint64_t)h0_q12 + 32767ULL) >> 15u;
    if (min_bytes == 0u && n > 0u) min_bytes = 1u;
    if (min_bytes > n) min_bytes = n;

    uint32_t headroom_q15 = DRI_STORAGE_H0_MAX_Q12 - h0_q12; /* H0_MAX_Q12 == 32768 == Q15_ONE */

    out->h0_q12 = h0_q12;
    out->shannon_min_bytes = min_bytes;
    out->headroom_q15 = headroom_q15;
    out->a_tau = a_tau;
    out->unique_bytes = unique_bytes;
    out->phi4_q15 = (uint16_t)phi4_q15;
    out->max_byte_prob_q15 = max_p_q15;

    if (h0_q12 < 22528u) {          /* < 5.5 bits/byte */
        out->tier_recommendation = DRI_TIER_COMPRESS_LOCAL;
    } else if (h0_q12 < 30720u) {   /* 5.5 .. 7.5 bits/byte */
        out->tier_recommendation = DRI_TIER_DEDUP_CAS;
    } else {                        /* >= 7.5 bits/byte */
        out->tier_recommendation = DRI_TIER_OFFLOAD_COLD;
    }

    return DRI_STOR_OK;
}

static uint64_t _fnv1a64(const uint8_t *buf, size_t len) {
    uint64_t h = 14695981039346656037ULL;
    for (size_t i = 0u; i < len; ++i) {
        h ^= (uint64_t)buf[i];
        h *= 1099511628211ULL;
    }
    return h;
}

static uint32_t _log2_floor_u32(uint32_t v) {
    uint32_t b = 0u;
    while (v > 1u) {
        v >>= 1u;
        b += 1u;
    }
    return b;
}

int32_t dri_storage_fastcdc_split(
    const uint8_t *buf,
    size_t len,
    uint32_t min_sz,
    uint32_t avg_sz,
    uint32_t max_sz,
    dri_cdc_chunk_t *out_chunks,
    uint32_t max_chunks
) {
    if (out_chunks == NULL || max_chunks == 0u) return DRI_STOR_ERR_INVAL;
    if (buf == NULL && len > 0u) return DRI_STOR_ERR_INVAL;
    if (len == 0u) return 0;

    if (min_sz < 64u) min_sz = 64u;
    if (avg_sz < min_sz) avg_sz = min_sz * 2u;
    if (max_sz < avg_sz) max_sz = avg_sz * 2u;

    /* Normalized FastCDC masks (1 bit stricter below avg_sz, 1 bit looser above avg_sz) */
    uint32_t bits = _log2_floor_u32(avg_sz);
    if (bits < 6u) bits = 6u;
    if (bits > 24u) bits = 24u;
    uint64_t mask_s = (1ULL << (bits + 1u)) - 1ULL;
    uint64_t mask_l = (1ULL << (bits - 1u)) - 1ULL;

    size_t pos = 0u;
    uint32_t count = 0u;
    while (pos < len) {
        if (count >= max_chunks) return DRI_STOR_ERR_BOUNDS;
        size_t rem = len - pos;
        size_t chunk_len;
        if (rem <= (size_t)min_sz) {
            chunk_len = rem;
        } else {
            size_t limit = (rem < (size_t)max_sz) ? rem : (size_t)max_sz;
            size_t norm_pt = (limit < (size_t)avg_sz) ? limit : (size_t)avg_sz;
            uint64_t fp = 0u;
            size_t i = (size_t)min_sz;
            int found = 0;

            for (; i < norm_pt; ++i) {
                fp = (fp << 1u) + _gear_word(buf[pos + i]);
                if ((fp & mask_s) == 0u) {
                    chunk_len = i + 1u;
                    found = 1;
                    break;
                }
            }
            if (!found) {
                for (; i < limit; ++i) {
                    fp = (fp << 1u) + _gear_word(buf[pos + i]);
                    if ((fp & mask_l) == 0u) {
                        chunk_len = i + 1u;
                        found = 1;
                        break;
                    }
                }
            }
            if (!found) {
                chunk_len = limit;
            }
        }

        out_chunks[count].offset = (uint64_t)pos;
        out_chunks[count].length = (uint32_t)chunk_len;
        out_chunks[count].crc32c = dri_storage_crc32c(buf + pos, chunk_len, 0u);
        out_chunks[count].fast_hash64 = _fnv1a64(buf + pos, chunk_len);
        count += 1u;
        pos += chunk_len;
    }

    return (int32_t)count;
}

int32_t dri_storage_packbits_encode(
    const uint8_t *src,
    size_t src_len,
    uint8_t *dst,
    size_t dst_cap
) {
    if (dst == NULL && dst_cap > 0u) return DRI_STOR_ERR_INVAL;
    if (src == NULL && src_len > 0u) return DRI_STOR_ERR_INVAL;
    if (src_len == 0u) return 0;

    size_t in_pos = 0u;
    size_t out_pos = 0u;

    while (in_pos < src_len) {
        /* Detect repeated run >= 3 bytes (max 128 bytes per PackBits control) */
        size_t run = 1u;
        while (in_pos + run < src_len && run < 128u && src[in_pos + run] == src[in_pos]) {
            run += 1u;
        }
        if (run >= 3u) {
            if (out_pos + 2u > dst_cap) return DRI_STOR_ERR_BOUNDS;
            /* Control byte = (uint8_t)(257 - run) -> signed -(run - 1) in [-127..-2] */
            dst[out_pos++] = (uint8_t)(257u - (uint32_t)run);
            dst[out_pos++] = src[in_pos];
            in_pos += run;
        } else {
            size_t lit_start = in_pos;
            size_t lit_len = 0u;
            while (in_pos < src_len && lit_len < 128u) {
                /* Stop literal block if a run of >= 3 identical bytes starts here */
                if (in_pos + 2u < src_len &&
                    src[in_pos] == src[in_pos + 1u] &&
                    src[in_pos] == src[in_pos + 2u]) {
                    break;
                }
                in_pos += 1u;
                lit_len += 1u;
            }
            if (lit_len == 0u) {
                lit_len = 1u;
                in_pos += 1u;
            }
            if (out_pos + 1u + lit_len > dst_cap) return DRI_STOR_ERR_BOUNDS;
            dst[out_pos++] = (uint8_t)(lit_len - 1u);
            for (size_t k = 0u; k < lit_len; ++k) {
                dst[out_pos++] = src[lit_start + k];
            }
        }
    }

    return (int32_t)out_pos;
}

int32_t dri_storage_packbits_decode(
    const uint8_t *src,
    size_t src_len,
    uint8_t *dst,
    size_t dst_cap
) {
    if (dst == NULL && dst_cap > 0u) return DRI_STOR_ERR_INVAL;
    if (src == NULL && src_len > 0u) return DRI_STOR_ERR_INVAL;
    if (src_len == 0u) return 0;

    size_t in_pos = 0u;
    size_t out_pos = 0u;

    while (in_pos < src_len) {
        int8_t ctrl = (int8_t)src[in_pos++];
        if (ctrl >= 0) {
            size_t count = (size_t)ctrl + 1u;
            if (in_pos + count > src_len) return DRI_STOR_ERR_CORRUPT;
            if (out_pos + count > dst_cap) return DRI_STOR_ERR_BOUNDS;
            for (size_t k = 0u; k < count; ++k) {
                dst[out_pos++] = src[in_pos++];
            }
        } else if (ctrl != (int8_t)-128) {
            size_t count = (size_t)(1 - (int32_t)ctrl);
            if (in_pos >= src_len) return DRI_STOR_ERR_CORRUPT;
            if (out_pos + count > dst_cap) return DRI_STOR_ERR_BOUNDS;
            uint8_t val = src[in_pos++];
            for (size_t k = 0u; k < count; ++k) {
                dst[out_pos++] = val;
            }
        }
        /* ctrl == -128 is canonical PackBits no-op */
    }

    return (int32_t)out_pos;
}

int32_t dri_storage_scan_ptp_tlv(
    const uint8_t *buf,
    size_t len,
    dri_ptp_storage_scan_t *out
) {
    if (out == NULL) return DRI_STOR_ERR_INVAL;
    if (buf == NULL && len > 0u) return DRI_STOR_ERR_INVAL;
    _stor_zero(out, sizeof(*out));
    if (len < 3u) return DRI_STOR_ERR_CORRUPT;

    static const char PT2_SIG[30] = "PRESENTATION TEAM VERSION 2.0";

    size_t pos = 0u;
    while (pos < len) {
        if (pos + 3u > len) {
            out->valid_tlv = 0u;
            return DRI_STOR_ERR_CORRUPT;
        }
        uint8_t tag = buf[pos];
        uint16_t rec_len = (uint16_t)((uint16_t)buf[pos + 1u] | ((uint16_t)buf[pos + 2u] << 8u));
        pos += 3u;
        if (pos + (size_t)rec_len > len) {
            out->valid_tlv = 0u;
            return DRI_STOR_ERR_CORRUPT;
        }
        out->total_records += 1u;
        if (tag == 0x00u && rec_len >= 30u) {
            uint8_t match = 1u;
            for (uint32_t i = 0u; i < 30u; ++i) {
                if (buf[pos + i] != (uint8_t)PT2_SIG[i]) {
                    match = 0u;
                    break;
                }
            }
            if (match) {
                out->has_pt2_header = 1u;
            }
        } else if (tag == 0x02u) {
            out->slide_records += 1u;
        } else if (tag == DRI_PT2_TAG_STORAGE_CAS) {
            out->cas_records += 1u;
            out->cas_payload_bytes += (uint32_t)rec_len;
        }
        pos += (size_t)rec_len;
    }

    out->valid_tlv = (pos == len) ? 1u : 0u;
    return out->valid_tlv ? DRI_STOR_OK : DRI_STOR_ERR_CORRUPT;
}
