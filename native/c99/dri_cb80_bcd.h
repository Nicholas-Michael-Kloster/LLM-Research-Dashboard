#ifndef DRI_CB80_BCD_H
#define DRI_CB80_BCD_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_CB80_BCD_DIGITS 14
#define DRI_CB80_EXP_BIAS 0x40
#define DRI_CB80_EXP_MIN (-63)
#define DRI_CB80_EXP_MAX 63
#define DRI_CB80_BIT15_OWNED 0x8000u
#define DRI_CB80_STR_MAX_LEN 32762u
#define DRI_CB80_MAX_SLOTS 32

#define DRI_CB80_OK 0
#define DRI_CB80_ERR_NULL (-1)
#define DRI_CB80_ERR_INVALID_BCD (-2)
#define DRI_CB80_ERR_OVERFLOW (-3)
#define DRI_CB80_ERR_FULL (-4)
#define DRI_CB80_ERR_BAD_HANDLE (-5)
#define DRI_CB80_ERR_BORROW_RELEASE (-11)
#define DRI_CB80_ERR_BORROW_MUTATE (-12)
#define DRI_CB80_ERR_DOUBLE_FREE (-13)

/* Exact Figure 5-3 8-byte Digital Research CB-80 / CB-86 packed BCD float. */
typedef struct {
    uint8_t bytes[8];
} dri_cb80_bcd_t;

/* Zero-heap fixed-slot bit-15 string ownership & borrow verifier. */
typedef struct {
    uint8_t active;
    uint8_t freed;
    uint8_t owned;
    uint16_t header_be; /* bit 15 = owned, bits 14..0 = length */
    uint16_t length;
} dri_cb80_str_slot_t;

typedef struct {
    dri_cb80_str_slot_t slots[DRI_CB80_MAX_SLOTS];
    uint32_t alloc_count;
    uint32_t release_count;
    uint32_t borrow_release_violations;
    uint32_t borrow_mutate_violations;
    uint32_t double_free_violations;
} dri_cb80_str_pool_t;

int32_t dri_cb80_bcd_zero(dri_cb80_bcd_t *out);
int32_t dri_cb80_bcd_encode_i64(int64_t mantissa, int32_t scale10, dri_cb80_bcd_t *out);
int32_t dri_cb80_bcd_decode_parts(
    const dri_cb80_bcd_t *in,
    int32_t *sign_out,
    int32_t *exp10_out,
    uint8_t digits_out[DRI_CB80_BCD_DIGITS]
);
int32_t dri_cb80_bcd_cmp(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b);
int32_t dri_cb80_bcd_add(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out);
int32_t dri_cb80_bcd_sub(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out);
int32_t dri_cb80_bcd_mul(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out);

void dri_cb80_pool_init(dri_cb80_str_pool_t *pool);
int32_t dri_cb80_str_alloc(dri_cb80_str_pool_t *pool, uint16_t length, uint8_t owned);
int32_t dri_cb80_str_mutate(dri_cb80_str_pool_t *pool, int32_t handle, uint16_t new_len);
int32_t dri_cb80_str_release(dri_cb80_str_pool_t *pool, int32_t handle);
size_t dri_cb80_abi_sizeof_bcd(void);
size_t dri_cb80_abi_sizeof_pool(void);

#ifdef __cplusplus
}
#endif

#endif /* DRI_CB80_BCD_H */
