#include "dri_cb80_bcd.h"

#include <stdio.h>
#include <string.h>

static int _expect_hex(const dri_cb80_bcd_t *v, const uint8_t want[8], const char *label) {
    if (memcmp(v->bytes, want, 8) != 0) {
        fprintf(stderr, "FAIL %s: got ", label);
        for (int i = 0; i < 8; ++i) fprintf(stderr, "%02X", v->bytes[i]);
        fprintf(stderr, " want ");
        for (int i = 0; i < 8; ++i) fprintf(stderr, "%02X", want[i]);
        fprintf(stderr, "\n");
        return 1;
    }
    return 0;
}

int main(void) {
    int fails = 0;
    dri_cb80_bcd_t a, b, c, r12;

    /* 12.345 -> 42 00 00 00 00 50 34 12 */
    if (dri_cb80_bcd_encode_i64(12345, -3, &r12) != DRI_CB80_OK) return 1;
    const uint8_t want_12345[8] = {0x42, 0x00, 0x00, 0x00, 0x00, 0x50, 0x34, 0x12};
    fails += _expect_hex(&r12, want_12345, "encode 12.345");

    /* Exact 0.1 + 0.2 == 0.3 */
    dri_cb80_bcd_encode_i64(1, -1, &a);
    dri_cb80_bcd_encode_i64(2, -1, &b);
    dri_cb80_bcd_add(&a, &b, &c);
    dri_cb80_bcd_t want03;
    dri_cb80_bcd_encode_i64(3, -1, &want03);
    fails += _expect_hex(&c, want03.bytes, "0.1 + 0.2 == 0.3");
    if (dri_cb80_bcd_cmp(&c, &want03) != 0) fails++;

    /* 1250.00 * 0.0825 == 103.125 */
    dri_cb80_bcd_encode_i64(125000, -2, &a);
    dri_cb80_bcd_encode_i64(825, -4, &b);
    dri_cb80_bcd_mul(&a, &b, &c);
    dri_cb80_bcd_t want_tax;
    dri_cb80_bcd_encode_i64(103125, -3, &want_tax);
    fails += _expect_hex(&c, want_tax.bytes, "1250 * 0.0825 == 103.125");

    /* Bit-15 borrow safety state machine */
    dri_cb80_str_pool_t pool;
    dri_cb80_pool_init(&pool);
    int32_t h_own = dri_cb80_str_alloc(&pool, 8, 1);
    int32_t h_bor = dri_cb80_str_alloc(&pool, 8, 0);
    if (h_own < 0 || h_bor < 0) fails++;
    if (dri_cb80_str_mutate(&pool, h_bor, 4) != DRI_CB80_ERR_BORROW_MUTATE) fails++;
    if (dri_cb80_str_release(&pool, h_bor) != DRI_CB80_ERR_BORROW_RELEASE) fails++;
    if (dri_cb80_str_mutate(&pool, h_own, 12) != DRI_CB80_OK) fails++;
    if (dri_cb80_str_release(&pool, h_own) != DRI_CB80_OK) fails++;
    if (dri_cb80_str_release(&pool, h_own) != DRI_CB80_ERR_DOUBLE_FREE) fails++;
    if (pool.borrow_mutate_violations != 1 || pool.borrow_release_violations != 1 || pool.double_free_violations != 1) {
        fails++;
    }

    if (fails == 0) {
        printf("PASS dri_cb80_bcd C99 self-test (sizeof_bcd=%zu, sizeof_pool=%zu)\n",
               dri_cb80_abi_sizeof_bcd(), dri_cb80_abi_sizeof_pool());
    }
    return fails ? 1 : 0;
}
