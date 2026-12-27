#ifndef ZOE_DRI_INTEL_OPS_H
#define ZOE_DRI_INTEL_OPS_H

/* Clean-room zero-heap Intel Willow Cove (x86_64 SSE4.2 / BMI1 / BMI2 / POPCNT /
 * RDTSC) hardware-intrinsic helpers with bit-exact portable C99 fallbacks.
 *
 * Designed for Core i5-1145G7 (AVX-512 VNNI, SSE4.2 CRC-32C, SHA-NI, BMI1/BMI2,
 * POPCNT, RDTSC) while compiling cleanly under -std=c99 -Wall -Wextra -Werror
 * on both x86_64 and non-x86 architectures.
 */

#include <stddef.h>
#include <stdint.h>

#if defined(__SSE4_2__) && (defined(__x86_64__) || defined(__i386__))
#include <nmmintrin.h>
#endif

#ifdef __cplusplus
extern "C" {
#endif

#if defined(__STDC_VERSION__) && __STDC_VERSION__ >= 201112L
#define DRI_ALIGN64 _Alignas(64)
#elif defined(__GNUC__) || defined(__clang__)
#define DRI_ALIGN64 __attribute__((aligned(64)))
#else
#define DRI_ALIGN64
#endif

/* Reflected Castagnoli CRC-32C polynomial (0x1EDC6F41 bit-reversed). */
#define DRI_CRC32C_POLY_REFLECTED 0x82F63B78u

/* Portable bit-exact Castagnoli CRC-32C (RFC 3720 / iSCSI convention:
 * dri_crc32c_sw("123456789", 9, 0) == 0xE3069283u).
 */
static inline uint32_t dri_crc32c_sw(const void *buf, size_t len, uint32_t init) {
    const uint8_t *p = (const uint8_t *)buf;
    uint32_t crc = ~init;
    if (p == NULL) {
        return ~crc;
    }
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint32_t)p[i];
        for (unsigned bit = 0; bit < 8u; ++bit) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (DRI_CRC32C_POLY_REFLECTED & mask);
        }
    }
    return ~crc;
}

static inline int32_t dri_intel_has_hw_crc32c(void) {
#if defined(__SSE4_2__) && (defined(__x86_64__) || defined(__i386__))
    return 1;
#else
    return 0;
#endif
}

/* Hardware SSE4.2 Castagnoli CRC-32C with bit-exact portable C99 fallback. */
static inline uint32_t dri_crc32c_hw(const void *buf, size_t len, uint32_t init) {
#if defined(__SSE4_2__) && defined(__x86_64__)
    const uint8_t *p = (const uint8_t *)buf;
    uint64_t crc = (uint64_t)(~init);
    if (p == NULL) {
        return (uint32_t)(~crc);
    }
    size_t i = 0;
    while (i + 8u <= len) {
        uint64_t word = 0;
        /* Unaligned-safe byte gather (optimizes to movq on x86_64 with -O2). */
        for (size_t k = 0; k < 8u; ++k) {
            word |= ((uint64_t)p[i + k]) << (k * 8u);
        }
        crc = _mm_crc32_u64(crc, word);
        i += 8u;
    }
    uint32_t crc32 = (uint32_t)crc;
    while (i < len) {
        crc32 = _mm_crc32_u8(crc32, p[i]);
        ++i;
    }
    return ~crc32;
#elif defined(__SSE4_2__) && defined(__i386__)
    const uint8_t *p = (const uint8_t *)buf;
    uint32_t crc = ~init;
    if (p == NULL) {
        return ~crc;
    }
    for (size_t i = 0; i < len; ++i) {
        crc = _mm_crc32_u8(crc, p[i]);
    }
    return ~crc;
#else
    return dri_crc32c_sw(buf, len, init);
#endif
}

/* Single-cycle Intel POPCNT / TZCNT / LZCNT / BLSR / BEXTR bitmask helpers. */
static inline uint32_t dri_popcnt64(uint64_t x) {
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_popcountll(x);
#else
    uint32_t c = 0u;
    while (x != 0u) {
        x &= (x - 1u);
        c++;
    }
    return c;
#endif
}

static inline uint32_t dri_tzcnt64(uint64_t x) {
    if (x == 0u) {
        return 64u;
    }
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_ctzll(x);
#else
    uint32_t n = 0u;
    while ((x & 1u) == 0u) {
        x >>= 1;
        n++;
    }
    return n;
#endif
}

static inline uint32_t dri_lzcnt64(uint64_t x) {
    if (x == 0u) {
        return 64u;
    }
#if defined(__GNUC__) || defined(__clang__)
    return (uint32_t)__builtin_clzll(x);
#else
    uint32_t n = 0u;
    uint64_t mask = (uint64_t)1u << 63;
    while ((x & mask) == 0u) {
        mask >>= 1;
        n++;
    }
    return n;
#endif
}

/* Reset lowest set bit (compiles directly to Intel BMI1 BLSR). */
static inline uint64_t dri_blsr64(uint64_t x) {
    return x & (x - 1u);
}

/* Bitfield extract (compiles directly to Intel BMI1 BEXTR when -mbmi enabled). */
static inline uint64_t dri_bextr64(uint64_t x, uint32_t start, uint32_t len) {
    if (start >= 64u || len == 0u) {
        return 0u;
    }
    uint64_t shifted = x >> start;
    if (len >= 64u) {
        return shifted;
    }
    return shifted & (((uint64_t)1u << len) - 1u);
}

/* 4-instruction branchless Triple Modular Redundancy (TMR) majority voter.
 * Returns Y = (a & b) | (b & c) | (a & c) and writes SEU = (a ^ b) | (b ^ c).
 */
static inline uint32_t dri_tmr_vote_u32(uint32_t a, uint32_t b, uint32_t c, uint32_t *seu_out) {
    uint32_t majority = (a & b) | (b & c) | (a & c);
    if (seu_out != NULL) {
        *seu_out = (a ^ b) | (b ^ c);
    }
    return majority;
}

/* Hardware cycle counter (RDTSC on x86/x86_64; deterministic monotonic counter fallback). */
static inline uint64_t dri_rdtsc_now(void) {
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    uint32_t lo = 0u, hi = 0u;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | (uint64_t)lo;
#elif defined(__i386__) && (defined(__GNUC__) || defined(__clang__))
    uint64_t v = 0u;
    __asm__ __volatile__("rdtsc" : "=A"(v));
    return v;
#else
    static uint64_t fallback_tsc = 0u;
    return ++fallback_tsc;
#endif
}

/* Hardware spin-wait hint (PAUSE on x86/x86_64 to avoid memory-order pipeline clears). */
static inline void dri_cpu_pause(void) {
#if (defined(__x86_64__) || defined(__i386__)) && (defined(__GNUC__) || defined(__clang__))
    __asm__ __volatile__("pause" ::: "memory");
#endif
}

/* Fixed-size zero-heap RDTSC cycle-jitter recorder (256 slots = 2 KiB). */
#define DRI_RDTSC_RING_CAP 256u

typedef struct {
    uint64_t deltas[DRI_RDTSC_RING_CAP];
    uint32_t head;
    uint32_t count;
    uint64_t min_delta;
    uint64_t max_delta;
    uint64_t sum_delta;
} dri_rdtsc_ring_t;

static inline void dri_rdtsc_ring_init(dri_rdtsc_ring_t *r) {
    if (r == NULL) {
        return;
    }
    for (uint32_t i = 0; i < DRI_RDTSC_RING_CAP; ++i) {
        r->deltas[i] = 0u;
    }
    r->head = 0u;
    r->count = 0u;
    r->min_delta = UINT64_MAX;
    r->max_delta = 0u;
    r->sum_delta = 0u;
}

static inline void dri_rdtsc_ring_record(dri_rdtsc_ring_t *r, uint64_t delta_cycles) {
    if (r == NULL) {
        return;
    }
    r->deltas[r->head] = delta_cycles;
    r->head = (r->head + 1u) & (DRI_RDTSC_RING_CAP - 1u);
    if (r->count < DRI_RDTSC_RING_CAP) {
        r->count++;
    }
    if (delta_cycles < r->min_delta) {
        r->min_delta = delta_cycles;
    }
    if (delta_cycles > r->max_delta) {
        r->max_delta = delta_cycles;
    }
    r->sum_delta += delta_cycles;
}

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_INTEL_OPS_H */
