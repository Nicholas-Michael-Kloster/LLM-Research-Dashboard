#include "dri_cb80_bcd.h"

#include <string.h>

static int32_t _pack_normalized(
    int32_t neg,
    int32_t exp10,
    const uint8_t digits[DRI_CB80_BCD_DIGITS],
    dri_cb80_bcd_t *out
) {
    int all_zero = 1;
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (digits[i] != 0) {
            all_zero = 0;
            break;
        }
    }
    if (all_zero) {
        memset(out->bytes, 0, sizeof(out->bytes));
        return DRI_CB80_OK;
    }
    if (exp10 < DRI_CB80_EXP_MIN) {
        memset(out->bytes, 0, sizeof(out->bytes));
        return DRI_CB80_OK;
    }
    if (exp10 > DRI_CB80_EXP_MAX) {
        return DRI_CB80_ERR_OVERFLOW;
    }
    uint8_t b0 = (uint8_t)((exp10 + DRI_CB80_EXP_BIAS) & 0x7F);
    if (neg) {
        b0 |= 0x80u;
    }
    out->bytes[0] = b0;
    for (int pair = 0; pair < 7; ++pair) {
        uint8_t hi = (uint8_t)(digits[pair * 2] & 0x0Fu);
        uint8_t lo = (uint8_t)(digits[pair * 2 + 1] & 0x0Fu);
        out->bytes[7 - pair] = (uint8_t)((hi << 4) | lo);
    }
    return DRI_CB80_OK;
}

static int32_t _round_and_pack_wide(
    int32_t neg,
    int32_t top_exp,
    const uint8_t *wide,
    int wide_len,
    dri_cb80_bcd_t *out
) {
    int first = 0;
    while (first < wide_len && wide[first] == 0) {
        first++;
    }
    if (first >= wide_len) {
        memset(out->bytes, 0, sizeof(out->bytes));
        return DRI_CB80_OK;
    }
    int32_t exp10 = top_exp - first;
    uint8_t d[DRI_CB80_BCD_DIGITS];
    memset(d, 0, sizeof(d));
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (first + i < wide_len) {
            d[i] = wide[first + i];
        }
    }
    /* Commercial ROUND_HALF_UP on digit 14 */
    if (first + DRI_CB80_BCD_DIGITS < wide_len && wide[first + DRI_CB80_BCD_DIGITS] >= 5) {
        int carry = 1;
        for (int i = DRI_CB80_BCD_DIGITS - 1; i >= 0 && carry; --i) {
            int s = (int)d[i] + carry;
            if (s >= 10) {
                d[i] = (uint8_t)(s - 10);
                carry = 1;
            } else {
                d[i] = (uint8_t)s;
                carry = 0;
            }
        }
        if (carry) {
            for (int i = DRI_CB80_BCD_DIGITS - 1; i >= 1; --i) {
                d[i] = d[i - 1];
            }
            d[0] = 1;
            exp10 += 1;
        }
    }
    return _pack_normalized(neg, exp10, d, out);
}

int32_t dri_cb80_bcd_zero(dri_cb80_bcd_t *out) {
    if (!out) {
        return DRI_CB80_ERR_NULL;
    }
    memset(out->bytes, 0, sizeof(out->bytes));
    return DRI_CB80_OK;
}

int32_t dri_cb80_bcd_encode_i64(int64_t mantissa, int32_t scale10, dri_cb80_bcd_t *out) {
    if (!out) {
        return DRI_CB80_ERR_NULL;
    }
    if (mantissa == 0) {
        memset(out->bytes, 0, sizeof(out->bytes));
        return DRI_CB80_OK;
    }
    int32_t neg = 0;
    uint64_t mag = 0;
    if (mantissa < 0) {
        neg = 1;
        mag = (uint64_t)(-(mantissa + 1)) + 1u;
    } else {
        mag = (uint64_t)mantissa;
    }
    uint8_t rev[24];
    int n = 0;
    while (mag > 0 && n < 24) {
        rev[n++] = (uint8_t)(mag % 10u);
        mag /= 10u;
    }
    uint8_t fwd[24];
    for (int i = 0; i < n; ++i) {
        fwd[i] = rev[n - 1 - i];
    }
    /* Value = 0.<fwd[0..n-1]> * 10^(n + scale10) */
    return _round_and_pack_wide(neg, n + scale10, fwd, n, out);
}

int32_t dri_cb80_bcd_decode_parts(
    const dri_cb80_bcd_t *in,
    int32_t *sign_out,
    int32_t *exp10_out,
    uint8_t digits_out[DRI_CB80_BCD_DIGITS]
) {
    if (!in || !sign_out || !exp10_out || !digits_out) {
        return DRI_CB80_ERR_NULL;
    }
    uint8_t b0 = in->bytes[0];
    uint8_t biased = (uint8_t)(b0 & 0x7Fu);
    if (biased == 0) {
        *sign_out = 0;
        *exp10_out = 0;
        memset(digits_out, 0, DRI_CB80_BCD_DIGITS);
        return DRI_CB80_OK;
    }
    *sign_out = (b0 & 0x80u) ? 1 : 0;
    *exp10_out = (int32_t)biased - DRI_CB80_EXP_BIAS;
    int all_zero = 1;
    for (int pair = 0; pair < 7; ++pair) {
        uint8_t byte_val = in->bytes[7 - pair];
        uint8_t hi = (uint8_t)((byte_val >> 4) & 0x0Fu);
        uint8_t lo = (uint8_t)(byte_val & 0x0Fu);
        if (hi > 9u || lo > 9u) {
            return DRI_CB80_ERR_INVALID_BCD;
        }
        digits_out[pair * 2] = hi;
        digits_out[pair * 2 + 1] = lo;
        if (hi != 0 || lo != 0) {
            all_zero = 0;
        }
    }
    if (all_zero) {
        *sign_out = 0;
        *exp10_out = 0;
    }
    return DRI_CB80_OK;
}

static int _cmp_abs_parts(
    int32_t ea,
    const uint8_t da[DRI_CB80_BCD_DIGITS],
    int32_t eb,
    const uint8_t db[DRI_CB80_BCD_DIGITS]
) {
    int az = 1, bz = 1;
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (da[i] != 0) az = 0;
        if (db[i] != 0) bz = 0;
    }
    if (az && bz) return 0;
    if (az) return -1;
    if (bz) return 1;
    if (ea != eb) return (ea < eb) ? -1 : 1;
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (da[i] != db[i]) return (da[i] < db[i]) ? -1 : 1;
    }
    return 0;
}

int32_t dri_cb80_bcd_cmp(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b) {
    int32_t sa = 0, sb = 0, ea = 0, eb = 0;
    uint8_t da[DRI_CB80_BCD_DIGITS], db[DRI_CB80_BCD_DIGITS];
    if (dri_cb80_bcd_decode_parts(a, &sa, &ea, da) != DRI_CB80_OK) return 0;
    if (dri_cb80_bcd_decode_parts(b, &sb, &eb, db) != DRI_CB80_OK) return 0;
    int az = (da[0] == 0);
    int bz = (db[0] == 0);
    for (int i = 1; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (da[i]) az = 0;
        if (db[i]) bz = 0;
    }
    if (az && bz) return 0;
    if (az) return sb ? 1 : -1;
    if (bz) return sa ? -1 : 1;
    if (sa != sb) return sa ? -1 : 1;
    int mag = _cmp_abs_parts(ea, da, eb, db);
    return sa ? -mag : mag;
}

static int32_t _add_signed(
    int32_t sa,
    int32_t ea,
    const uint8_t da[DRI_CB80_BCD_DIGITS],
    int32_t sb,
    int32_t eb,
    const uint8_t db[DRI_CB80_BCD_DIGITS],
    dri_cb80_bcd_t *out
) {
    int az = 1, bz = 1;
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        if (da[i]) az = 0;
        if (db[i]) bz = 0;
    }
    if (az) return _pack_normalized(sb, eb, db, out);
    if (bz) return _pack_normalized(sa, ea, da, out);

    int cmp = _cmp_abs_parts(ea, da, eb, db);
    if (sa != sb && cmp == 0) {
        memset(out->bytes, 0, sizeof(out->bytes));
        return DRI_CB80_OK;
    }

    int32_t big_s = sa, big_e = ea, sml_e = eb;
    const uint8_t *big_d = da;
    const uint8_t *sml_d = db;
    if (cmp < 0) {
        big_s = sb;
        big_e = eb;
        sml_e = ea;
        big_d = db;
        sml_d = da;
    }

    int32_t diff = big_e - sml_e;
    if (diff > 20) {
        return _pack_normalized(big_s, big_e, big_d, out);
    }

    /* Aligned 36-digit buffer: index 0 = carry, index 1..14 = big_d, shifted sml_d */
    uint8_t a_buf[36];
    uint8_t b_buf[36];
    uint8_t r_buf[36];
    memset(a_buf, 0, sizeof(a_buf));
    memset(b_buf, 0, sizeof(b_buf));
    memset(r_buf, 0, sizeof(r_buf));
    for (int i = 0; i < DRI_CB80_BCD_DIGITS; ++i) {
        a_buf[1 + i] = big_d[i];
        if (1 + i + diff < 36) {
            b_buf[1 + i + diff] = sml_d[i];
        }
    }

    if (sa == sb) {
        int carry = 0;
        for (int i = 35; i >= 0; --i) {
            int s = (int)a_buf[i] + (int)b_buf[i] + carry;
            if (s >= 10) {
                r_buf[i] = (uint8_t)(s - 10);
                carry = 1;
            } else {
                r_buf[i] = (uint8_t)s;
                carry = 0;
            }
        }
    } else {
        int borrow = 0;
        for (int i = 35; i >= 0; --i) {
            int d = (int)a_buf[i] - (int)b_buf[i] - borrow;
            if (d < 0) {
                r_buf[i] = (uint8_t)(d + 10);
                borrow = 1;
            } else {
                r_buf[i] = (uint8_t)d;
                borrow = 0;
            }
        }
    }
    return _round_and_pack_wide(big_s, big_e + 1, r_buf, 36, out);
}

int32_t dri_cb80_bcd_add(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out) {
    if (!a || !b || !out) return DRI_CB80_ERR_NULL;
    int32_t sa = 0, sb = 0, ea = 0, eb = 0;
    uint8_t da[DRI_CB80_BCD_DIGITS], db[DRI_CB80_BCD_DIGITS];
    int32_t rc = dri_cb80_bcd_decode_parts(a, &sa, &ea, da);
    if (rc != DRI_CB80_OK) return rc;
    rc = dri_cb80_bcd_decode_parts(b, &sb, &eb, db);
    if (rc != DRI_CB80_OK) return rc;
    return _add_signed(sa, ea, da, sb, eb, db, out);
}

int32_t dri_cb80_bcd_sub(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out) {
    if (!a || !b || !out) return DRI_CB80_ERR_NULL;
    int32_t sa = 0, sb = 0, ea = 0, eb = 0;
    uint8_t da[DRI_CB80_BCD_DIGITS], db[DRI_CB80_BCD_DIGITS];
    int32_t rc = dri_cb80_bcd_decode_parts(a, &sa, &ea, da);
    if (rc != DRI_CB80_OK) return rc;
    rc = dri_cb80_bcd_decode_parts(b, &sb, &eb, db);
    if (rc != DRI_CB80_OK) return rc;
    return _add_signed(sa, ea, da, sb ^ 1, eb, db, out);
}

int32_t dri_cb80_bcd_mul(const dri_cb80_bcd_t *a, const dri_cb80_bcd_t *b, dri_cb80_bcd_t *out) {
    if (!a || !b || !out) return DRI_CB80_ERR_NULL;
    int32_t sa = 0, sb = 0, ea = 0, eb = 0;
    uint8_t da[DRI_CB80_BCD_DIGITS], db[DRI_CB80_BCD_DIGITS];
    int32_t rc = dri_cb80_bcd_decode_parts(a, &sa, &ea, da);
    if (rc != DRI_CB80_OK) return rc;
    rc = dri_cb80_bcd_decode_parts(b, &sb, &eb, db);
    if (rc != DRI_CB80_OK) return rc;

    uint16_t prod[28];
    memset(prod, 0, sizeof(prod));
    for (int i = DRI_CB80_BCD_DIGITS - 1; i >= 0; --i) {
        for (int j = DRI_CB80_BCD_DIGITS - 1; j >= 0; --j) {
            prod[i + j + 1] = (uint16_t)(prod[i + j + 1] + (uint16_t)da[i] * (uint16_t)db[j]);
        }
    }
    for (int k = 27; k >= 1; --k) {
        prod[k - 1] = (uint16_t)(prod[k - 1] + (prod[k] / 10u));
        prod[k] = (uint16_t)(prod[k] % 10u);
    }
    uint8_t wide[28];
    for (int k = 0; k < 28; ++k) {
        wide[k] = (uint8_t)prod[k];
    }
    return _round_and_pack_wide(sa ^ sb, ea + eb, wide, 28, out);
}

/* ---- Zero-heap Bit-15 String Borrow-Flag State Machine ---- */

void dri_cb80_pool_init(dri_cb80_str_pool_t *pool) {
    if (!pool) return;
    memset(pool, 0, sizeof(*pool));
}

int32_t dri_cb80_str_alloc(dri_cb80_str_pool_t *pool, uint16_t length, uint8_t owned) {
    if (!pool) return DRI_CB80_ERR_NULL;
    if (length > DRI_CB80_STR_MAX_LEN) return DRI_CB80_ERR_OVERFLOW;
    for (int32_t i = 0; i < DRI_CB80_MAX_SLOTS; ++i) {
        if (!pool->slots[i].active) {
            pool->slots[i].active = 1u;
            pool->slots[i].freed = 0u;
            pool->slots[i].owned = owned ? 1u : 0u;
            pool->slots[i].length = length;
            pool->slots[i].header_be = (uint16_t)((owned ? DRI_CB80_BIT15_OWNED : 0u) | (length & 0x7FFFu));
            pool->alloc_count++;
            return i;
        }
    }
    return DRI_CB80_ERR_FULL;
}

int32_t dri_cb80_str_mutate(dri_cb80_str_pool_t *pool, int32_t handle, uint16_t new_len) {
    if (!pool) return DRI_CB80_ERR_NULL;
    if (handle < 0 || handle >= DRI_CB80_MAX_SLOTS || !pool->slots[handle].active) {
        return DRI_CB80_ERR_BAD_HANDLE;
    }
    dri_cb80_str_slot_t *s = &pool->slots[handle];
    if (s->freed) {
        pool->borrow_mutate_violations++;
        return DRI_CB80_ERR_BORROW_MUTATE;
    }
    if (!s->owned) {
        pool->borrow_mutate_violations++;
        return DRI_CB80_ERR_BORROW_MUTATE;
    }
    if (new_len > DRI_CB80_STR_MAX_LEN) return DRI_CB80_ERR_OVERFLOW;
    s->length = new_len;
    s->header_be = (uint16_t)(DRI_CB80_BIT15_OWNED | (new_len & 0x7FFFu));
    return DRI_CB80_OK;
}

int32_t dri_cb80_str_release(dri_cb80_str_pool_t *pool, int32_t handle) {
    if (!pool) return DRI_CB80_ERR_NULL;
    if (handle < 0 || handle >= DRI_CB80_MAX_SLOTS || !pool->slots[handle].active) {
        return DRI_CB80_ERR_BAD_HANDLE;
    }
    dri_cb80_str_slot_t *s = &pool->slots[handle];
    if (s->freed) {
        pool->double_free_violations++;
        return DRI_CB80_ERR_DOUBLE_FREE;
    }
    if (!s->owned) {
        pool->borrow_release_violations++;
        return DRI_CB80_ERR_BORROW_RELEASE;
    }
    s->freed = 1u;
    pool->release_count++;
    return DRI_CB80_OK;
}

size_t dri_cb80_abi_sizeof_bcd(void) {
    return sizeof(dri_cb80_bcd_t);
}

size_t dri_cb80_abi_sizeof_pool(void) {
    return sizeof(dri_cb80_str_pool_t);
}
