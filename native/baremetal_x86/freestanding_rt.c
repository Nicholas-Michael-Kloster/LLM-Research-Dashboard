/*
 * Zero-Heap Freestanding C99 Runtime for 32-Bit x86 GEM-FlexOS Bare-Metal Kernel.
 * Provides strictly the 6 byte/string primitives used by all 12 Digital Research
 * C99 kernels plus 64-bit unsigned integer division helpers (__udivdi3/__umoddi3)
 * so linking needs ZERO glibc and ZERO libgcc.
 */

#include <stddef.h>
#include <stdint.h>

void *memset(void *dst, int c, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    uint8_t val = (uint8_t)c;
    size_t i;
    for (i = 0u; i < n; ++i) {
        p[i] = val;
    }
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    size_t i;
    for (i = 0u; i < n; ++i) {
        d[i] = s[i];
    }
    return dst;
}

void *memmove(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    size_t i;
    if (d == s || n == 0u) {
        return dst;
    }
    if (d < s) {
        for (i = 0u; i < n; ++i) {
            d[i] = s[i];
        }
    } else {
        for (i = n; i > 0u; --i) {
            d[i - 1u] = s[i - 1u];
        }
    }
    return dst;
}

int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *pa = (const uint8_t *)a;
    const uint8_t *pb = (const uint8_t *)b;
    size_t i;
    for (i = 0u; i < n; ++i) {
        if (pa[i] != pb[i]) {
            return (int)pa[i] - (int)pb[i];
        }
    }
    return 0;
}

size_t strlen(const char *s) {
    size_t n = 0u;
    if (s == NULL) {
        return 0u;
    }
    while (s[n] != '\0') {
        n++;
    }
    return n;
}

int strcmp(const char *a, const char *b) {
    const uint8_t *pa = (const uint8_t *)a;
    const uint8_t *pb = (const uint8_t *)b;
    while (*pa != 0u && *pa == *pb) {
        pa++;
        pb++;
    }
    return (int)(*pa) - (int)(*pb);
}

/* Pure C99 binary long division for 64-bit unsigned arithmetic on 32-bit x86. */
static uint64_t udivmod64(uint64_t num, uint64_t den, uint64_t *rem_out) {
    uint64_t q = 0u;
    uint64_t r = 0u;
    int bit;
    if (den == 0u) {
        if (rem_out != NULL) {
            *rem_out = 0u;
        }
        return 0u;
    }
    for (bit = 63; bit >= 0; --bit) {
        r = (r << 1) | ((num >> (unsigned)bit) & 1u);
        if (r >= den) {
            r -= den;
            q |= ((uint64_t)1u << (unsigned)bit);
        }
    }
    if (rem_out != NULL) {
        *rem_out = r;
    }
    return q;
}

uint64_t __udivdi3(uint64_t num, uint64_t den) {
    return udivmod64(num, den, NULL);
}

uint64_t __umoddi3(uint64_t num, uint64_t den) {
    uint64_t rem = 0u;
    (void)udivmod64(num, den, &rem);
    return rem;
}

uint64_t __udivmoddi4(uint64_t num, uint64_t den, uint64_t *rem) {
    return udivmod64(num, den, rem);
}

int __popcountsi2(unsigned int x) {
    int c = 0;
    while (x != 0u) {
        x &= (x - 1u);
        c++;
    }
    return c;
}

int __popcountdi2(uint64_t x) {
    int c = 0;
    while (x != 0u) {
        x &= (x - 1u);
        c++;
    }
    return c;
}
