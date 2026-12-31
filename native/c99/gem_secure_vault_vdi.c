/*
 * Nuclide Research ||| - GEM Secure Vault C99 Native Implementation
 *
 * Implements:
 *   1. POSIX mlock() + MADV_DONTDUMP + OPENSSL_cleanse() secret buffers
 *   2. NIST FIPS 203 ML-KEM-1024 (CNSA 2.0 KEM) via OpenSSL 3.5+ EVP_PKEY
 *   3. NIST FIPS 204 ML-DSA-87 (CNSA 2.0 Digital Signature) via OpenSSL 3.5+ EVP_PKEY
 *   4. Kloster A_tau(p), quartic sharpness Phi_4(p) = M_4^(1/4), & Shannon H_0(X)
 *      byte-uniformity verifier for hidden compartments and CSPRNG streams
 *   5. Deterministic per-device Anti-Phishing VDI Geometric Seal renderer
 *      (v_circle rings, v_bar spokes, central obsidian/blue/pink optical gem)
 */
#define _DEFAULT_SOURCE
#include "gem_secure_vault_vdi.h"

#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include <openssl/crypto.h>
#include <openssl/evp.h>
#include <openssl/hmac.h>
#include <openssl/sha.h>
#include <openssl/x509.h>

struct gem_secbuf_s {
    uint8_t *data;
    size_t   alloc_size;
    size_t   capacity;
    size_t   length;
    uint8_t  mlocked;
    uint8_t  dontdump;
    uint8_t  wiped;
};

static size_t _page_align_up(size_t n) {
    long ps = sysconf(_SC_PAGESIZE);
    size_t page = (ps > 0) ? (size_t)ps : 4096u;
    if (n == 0u) return page;
    size_t rem = n % page;
    return (rem == 0u) ? n : (n + (page - rem));
}

uint32_t gem_secvault_abi_version(void) {
    return GEM_SECVAULT_ABI_VERSION;
}

int32_t gem_secvault_has_cnsa2_pqc(void) {
    EVP_PKEY *k1 = EVP_PKEY_Q_keygen(NULL, NULL, "ML-KEM-1024");
    if (!k1) return 0;
    EVP_PKEY_free(k1);
    EVP_PKEY *k2 = EVP_PKEY_Q_keygen(NULL, NULL, "ML-DSA-87");
    if (!k2) return 0;
    EVP_PKEY_free(k2);
    return 1;
}

void gem_secvault_explicit_wipe(void *ptr, size_t len) {
    if (ptr == NULL || len == 0u) return;
    OPENSSL_cleanse(ptr, len);
    volatile uint8_t *vp = (volatile uint8_t *)ptr;
    for (size_t i = 0u; i < len; ++i) {
        vp[i] = 0u;
    }
}

int32_t gem_secvault_ct_equal(const uint8_t *a, const uint8_t *b, size_t len) {
    if (a == NULL || b == NULL) return 0;
    if (len == 0u) return 1;
    return (CRYPTO_memcmp(a, b, len) == 0) ? 1 : 0;
}

gem_secbuf_t *gem_secbuf_create(size_t capacity) {
    if (capacity == 0u || capacity > (16u * 1024u * 1024u)) {
        return NULL;
    }
    gem_secbuf_t *sb = (gem_secbuf_t *)calloc(1u, sizeof(gem_secbuf_t));
    if (!sb) return NULL;

    size_t alloc_sz = _page_align_up(capacity);
    void *mem = NULL;
    long ps = sysconf(_SC_PAGESIZE);
    size_t page = (ps > 0) ? (size_t)ps : 4096u;
    if (posix_memalign(&mem, page, alloc_sz) != 0 || mem == NULL) {
        free(sb);
        return NULL;
    }
    memset(mem, 0, alloc_sz);

    sb->data = (uint8_t *)mem;
    sb->alloc_size = alloc_sz;
    sb->capacity = capacity;
    sb->length = 0u;
    sb->wiped = 1u;

    if (mlock(sb->data, sb->alloc_size) == 0) {
        sb->mlocked = 1u;
    }
#ifdef MADV_DONTDUMP
    if (madvise(sb->data, sb->alloc_size, MADV_DONTDUMP) == 0) {
        sb->dontdump = 1u;
    }
#endif
    return sb;
}

int32_t gem_secbuf_write(gem_secbuf_t *sb, const uint8_t *src, size_t len) {
    if (!sb || (!src && len > 0u)) return GEM_SECVAULT_ERR_INVAL;
    if (len > sb->capacity) return GEM_SECVAULT_ERR_OVERFLOW;
    gem_secvault_explicit_wipe(sb->data, sb->alloc_size);
    if (len > 0u) {
        memcpy(sb->data, src, len);
    }
    sb->length = len;
    sb->wiped = (len == 0u) ? 1u : 0u;
    return GEM_SECVAULT_OK;
}

int32_t gem_secbuf_read(const gem_secbuf_t *sb, uint8_t *dst, size_t dst_cap, size_t *out_len) {
    if (!sb || !out_len) return GEM_SECVAULT_ERR_INVAL;
    *out_len = sb->length;
    if (sb->length == 0u) return GEM_SECVAULT_OK;
    if (!dst || dst_cap < sb->length) return GEM_SECVAULT_ERR_OVERFLOW;
    memcpy(dst, sb->data, sb->length);
    return GEM_SECVAULT_OK;
}

int32_t gem_secbuf_info(const gem_secbuf_t *sb, gem_secbuf_info_t *out) {
    if (!sb || !out) return GEM_SECVAULT_ERR_INVAL;
    out->capacity = (uint32_t)sb->capacity;
    out->length = (uint32_t)sb->length;
    out->mlocked = sb->mlocked;
    out->dontdump = sb->dontdump;
    out->wiped = sb->wiped;
    out->reserved = 0u;
    return GEM_SECVAULT_OK;
}

void gem_secbuf_wipe(gem_secbuf_t *sb) {
    if (!sb) return;
    if (sb->data) {
        gem_secvault_explicit_wipe(sb->data, sb->alloc_size);
    }
    sb->length = 0u;
    sb->wiped = 1u;
}

void gem_secbuf_destroy(gem_secbuf_t *sb) {
    if (!sb) return;
    gem_secbuf_wipe(sb);
    if (sb->data) {
        if (sb->mlocked) {
            (void)munlock(sb->data, sb->alloc_size);
        }
        free(sb->data);
        sb->data = NULL;
    }
    gem_secvault_explicit_wipe(sb, sizeof(*sb));
    free(sb);
}

/* ---------------------------------------------------------------------------
 * Internal DER encode/decode helpers for OpenSSL 3.5 EVP_PKEY
 * --------------------------------------------------------------------------- */

static int32_t _export_pkey_der(
    EVP_PKEY *pkey,
    uint8_t  *pub_der,  size_t *pub_len,
    uint8_t  *priv_der, size_t *priv_len
) {
    if (!pkey || !pub_der || !pub_len || !priv_der || !priv_len) {
        return GEM_SECVAULT_ERR_INVAL;
    }
    int need_pub = i2d_PUBKEY(pkey, NULL);
    int need_priv = i2d_PrivateKey(pkey, NULL);
    if (need_pub <= 0 || need_priv <= 0) {
        return GEM_SECVAULT_ERR_CRYPTO;
    }
    if ((size_t)need_pub > *pub_len || (size_t)need_priv > *priv_len) {
        *pub_len = (size_t)need_pub;
        *priv_len = (size_t)need_priv;
        return GEM_SECVAULT_ERR_OVERFLOW;
    }
    unsigned char *p_pub = pub_der;
    unsigned char *p_priv = priv_der;
    int w_pub = i2d_PUBKEY(pkey, &p_pub);
    int w_priv = i2d_PrivateKey(pkey, &p_priv);
    if (w_pub <= 0 || w_priv <= 0) {
        gem_secvault_explicit_wipe(priv_der, *priv_len);
        return GEM_SECVAULT_ERR_CRYPTO;
    }
    *pub_len = (size_t)w_pub;
    *priv_len = (size_t)w_priv;
    return GEM_SECVAULT_OK;
}

static EVP_PKEY *_import_pubkey_der(const uint8_t *der, size_t len) {
    if (!der || len == 0u) return NULL;
    const unsigned char *p = der;
    return d2i_PUBKEY(NULL, &p, (long)len);
}

static EVP_PKEY *_import_privkey_der(const uint8_t *der, size_t len) {
    if (!der || len == 0u) return NULL;
    const unsigned char *p = der;
    return d2i_AutoPrivateKey(NULL, &p, (long)len);
}

/* ---------------------------------------------------------------------------
 * NIST FIPS 203 ML-KEM-1024 (CNSA 2.0 Key Encapsulation)
 * --------------------------------------------------------------------------- */

int32_t gem_cnsa2_mlkem1024_keygen(
    uint8_t *pub_der,  size_t *pub_len,
    uint8_t *priv_der, size_t *priv_len
) {
    EVP_PKEY *pkey = EVP_PKEY_Q_keygen(NULL, NULL, "ML-KEM-1024");
    if (!pkey) return GEM_SECVAULT_ERR_UNSUP;
    int32_t rc = _export_pkey_der(pkey, pub_der, pub_len, priv_der, priv_len);
    EVP_PKEY_free(pkey);
    return rc;
}

int32_t gem_cnsa2_mlkem1024_encapsulate(
    const uint8_t *pub_der, size_t pub_len,
    uint8_t       *ct_out,  size_t *ct_len,
    uint8_t        ss_out[32]
) {
    if (!pub_der || !ct_out || !ct_len || !ss_out) return GEM_SECVAULT_ERR_INVAL;
    EVP_PKEY *pkey = _import_pubkey_der(pub_der, pub_len);
    if (!pkey) return GEM_SECVAULT_ERR_CRYPTO;

    int32_t rc = GEM_SECVAULT_ERR_CRYPTO;
    EVP_PKEY_CTX *ctx = EVP_PKEY_CTX_new_from_pkey(NULL, pkey, NULL);
    if (ctx && EVP_PKEY_encapsulate_init(ctx, NULL) > 0) {
        size_t need_ct = 0u, need_ss = 0u;
        if (EVP_PKEY_encapsulate(ctx, NULL, &need_ct, NULL, &need_ss) > 0) {
            if (need_ss != 32u || need_ct > *ct_len) {
                *ct_len = need_ct;
                rc = GEM_SECVAULT_ERR_OVERFLOW;
            } else {
                size_t got_ct = *ct_len;
                size_t got_ss = 32u;
                if (EVP_PKEY_encapsulate(ctx, ct_out, &got_ct, ss_out, &got_ss) > 0 && got_ss == 32u) {
                    *ct_len = got_ct;
                    rc = GEM_SECVAULT_OK;
                }
            }
        }
    }
    EVP_PKEY_CTX_free(ctx);
    EVP_PKEY_free(pkey);
    return rc;
}

int32_t gem_cnsa2_mlkem1024_decapsulate(
    const uint8_t *priv_der, size_t priv_len,
    const uint8_t *ct,       size_t ct_len,
    uint8_t        ss_out[32]
) {
    if (!priv_der || !ct || ct_len == 0u || !ss_out) return GEM_SECVAULT_ERR_INVAL;
    EVP_PKEY *pkey = _import_privkey_der(priv_der, priv_len);
    if (!pkey) return GEM_SECVAULT_ERR_CRYPTO;

    int32_t rc = GEM_SECVAULT_ERR_CRYPTO;
    EVP_PKEY_CTX *ctx = EVP_PKEY_CTX_new_from_pkey(NULL, pkey, NULL);
    if (ctx && EVP_PKEY_decapsulate_init(ctx, NULL) > 0) {
        size_t got_ss = 32u;
        if (EVP_PKEY_decapsulate(ctx, ss_out, &got_ss, ct, ct_len) > 0 && got_ss == 32u) {
            rc = GEM_SECVAULT_OK;
        }
    }
    EVP_PKEY_CTX_free(ctx);
    EVP_PKEY_free(pkey);
    return rc;
}

/* ---------------------------------------------------------------------------
 * NIST FIPS 204 ML-DSA-87 (CNSA 2.0 Digital Signature)
 * --------------------------------------------------------------------------- */

int32_t gem_cnsa2_mldsa87_keygen(
    uint8_t *pub_der,  size_t *pub_len,
    uint8_t *priv_der, size_t *priv_len
) {
    EVP_PKEY *pkey = EVP_PKEY_Q_keygen(NULL, NULL, "ML-DSA-87");
    if (!pkey) return GEM_SECVAULT_ERR_UNSUP;
    int32_t rc = _export_pkey_der(pkey, pub_der, pub_len, priv_der, priv_len);
    EVP_PKEY_free(pkey);
    return rc;
}

int32_t gem_cnsa2_mldsa87_sign(
    const uint8_t *priv_der, size_t priv_len,
    const uint8_t *msg,      size_t msg_len,
    uint8_t       *sig_out,  size_t *sig_len
) {
    if (!priv_der || (!msg && msg_len > 0u) || !sig_out || !sig_len) {
        return GEM_SECVAULT_ERR_INVAL;
    }
    EVP_PKEY *pkey = _import_privkey_der(priv_der, priv_len);
    if (!pkey) return GEM_SECVAULT_ERR_CRYPTO;

    int32_t rc = GEM_SECVAULT_ERR_CRYPTO;
    EVP_MD_CTX *mctx = EVP_MD_CTX_new();
    if (mctx && EVP_DigestSignInit_ex(mctx, NULL, NULL, NULL, NULL, pkey, NULL) > 0) {
        size_t need_sig = 0u;
        if (EVP_DigestSign(mctx, NULL, &need_sig, msg, msg_len) > 0) {
            if (need_sig > *sig_len) {
                *sig_len = need_sig;
                rc = GEM_SECVAULT_ERR_OVERFLOW;
            } else {
                size_t got_sig = *sig_len;
                if (EVP_DigestSign(mctx, sig_out, &got_sig, msg, msg_len) > 0) {
                    *sig_len = got_sig;
                    rc = GEM_SECVAULT_OK;
                }
            }
        }
    }
    EVP_MD_CTX_free(mctx);
    EVP_PKEY_free(pkey);
    return rc;
}

int32_t gem_cnsa2_mldsa87_verify(
    const uint8_t *pub_der, size_t pub_len,
    const uint8_t *msg,     size_t msg_len,
    const uint8_t *sig,     size_t sig_len
) {
    if (!pub_der || (!msg && msg_len > 0u) || !sig || sig_len == 0u) {
        return GEM_SECVAULT_ERR_INVAL;
    }
    EVP_PKEY *pkey = _import_pubkey_der(pub_der, pub_len);
    if (!pkey) return GEM_SECVAULT_ERR_CRYPTO;

    int32_t rc = GEM_SECVAULT_ERR_VERIFY;
    EVP_MD_CTX *mctx = EVP_MD_CTX_new();
    if (mctx && EVP_DigestVerifyInit_ex(mctx, NULL, NULL, NULL, NULL, pkey, NULL) > 0) {
        int vok = EVP_DigestVerify(mctx, sig, sig_len, msg, msg_len);
        rc = (vok == 1) ? 1 : 0;
    }
    EVP_MD_CTX_free(mctx);
    EVP_PKEY_free(pkey);
    return rc;
}

/* ---------------------------------------------------------------------------
 * Kloster A_tau(p), Quartic Sharpness Phi_4(p) = M_4^(1/4), & Shannon H_0(X)
 * --------------------------------------------------------------------------- */

int32_t gem_cnsa2_audit_entropy(
    const uint8_t       *buf,
    size_t               len,
    double               tau,
    gem_entropy_audit_t *out
) {
    if (!out) return GEM_SECVAULT_ERR_INVAL;
    memset(out, 0, sizeof(*out));
    out->advisory_only = 1u;
    out->clinical_action_authorized = 0u;
    out->wet_lab_validation_required = 1u;
    out->tau = (tau > 0.0 && tau < 1.0) ? tau : (1.0 / 512.0);

    if (!buf || len == 0u) {
        return GEM_SECVAULT_OK;
    }

    uint64_t counts[256];
    memset(counts, 0, sizeof(counts));
    for (size_t i = 0u; i < len; ++i) {
        counts[buf[i]] += 1u;
    }

    double n = (double)len;
    double expected = n / 256.0;
    double h0 = 0.0;
    double m4_sum = 0.0;
    double max_p = 0.0;
    double chi2 = 0.0;
    uint16_t uniq = 0u;
    uint16_t a_tau = 0u;

    for (int b = 0; b < 256; ++b) {
        double c = (double)counts[b];
        if (expected > 0.0) {
            double diff = c - expected;
            chi2 += (diff * diff) / expected;
        }
        if (counts[b] > 0u) {
            uniq += 1u;
            double p = c / n;
            if (p > out->tau) {
                a_tau += 1u;
            }
            if (p > max_p) {
                max_p = p;
            }
            h0 -= p * log2(p);
            double p2 = p * p;
            m4_sum += p2 * p2;
        }
    }

    double phi4 = pow(m4_sum, 0.25);

    /* Uniformity gate: for >= 4096 bytes, CSPRNG/ciphertext has H0 >= 7.85 bits/byte,
       Phi_4 near 1/256^(3/4) ~= 0.0156 (strictly < 0.03), and A_tau >= 220 at tau=1/512. */
    uint8_t pass = 0u;
    if (len >= 4096u) {
        pass = (h0 >= 7.85 && phi4 <= 0.030 && uniq >= 250u && a_tau >= 200u) ? 1u : 0u;
    } else if (len >= 256u) {
        pass = (h0 >= 6.80 && phi4 <= 0.080 && uniq >= 140u) ? 1u : 0u;
    } else {
        pass = (h0 >= 3.50 && uniq >= 12u) ? 1u : 0u;
    }

    out->total_bytes = (uint64_t)len;
    out->unique_bytes = uniq;
    out->a_tau = a_tau;
    out->shannon_h0_bits = h0;
    out->phi4_sharpness = phi4;
    out->max_byte_prob = max_p;
    out->chi_square_uniform = chi2;
    out->uniform_pass = pass;
    return GEM_SECVAULT_OK;
}

/* ---------------------------------------------------------------------------
 * Deterministic Per-Device Anti-Phishing VDI Geometric Seal (ARGB32)
 * Uses canonical VDI primitives: v_bar, v_circle, v_pline, v_fillarea
 * --------------------------------------------------------------------------- */

static inline void _put_px(uint32_t *fb, int32_t w, int32_t h, int32_t x, int32_t y, uint32_t argb) {
    if (x >= 0 && x < w && y >= 0 && y < h) {
        fb[(size_t)y * (size_t)w + (size_t)x] = argb;
    }
}

static void _vdi_bar(
    uint32_t *fb, int32_t w, int32_t h,
    int32_t x0, int32_t y0, int32_t x1, int32_t y1,
    uint32_t argb, uint32_t *ops
) {
    if (x0 > x1) { int32_t t = x0; x0 = x1; x1 = t; }
    if (y0 > y1) { int32_t t = y0; y0 = y1; y1 = t; }
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= w) x1 = w - 1;
    if (y1 >= h) y1 = h - 1;
    for (int32_t y = y0; y <= y1; ++y) {
        uint32_t *row = fb + (size_t)y * (size_t)w;
        for (int32_t x = x0; x <= x1; ++x) {
            row[x] = argb;
        }
    }
    if (ops) *ops += 1u;
}

static void _vdi_line(
    uint32_t *fb, int32_t w, int32_t h,
    int32_t x0, int32_t y0, int32_t x1, int32_t y1,
    uint32_t argb, int32_t thick, uint32_t *ops
) {
    int32_t dx = abs(x1 - x0), sx = (x0 < x1) ? 1 : -1;
    int32_t dy = -abs(y1 - y0), sy = (y0 < y1) ? 1 : -1;
    int32_t err = dx + dy;
    int32_t rad = (thick > 1) ? (thick / 2) : 0;
    for (;;) {
        for (int32_t oy = -rad; oy <= rad; ++oy) {
            for (int32_t ox = -rad; ox <= rad; ++ox) {
                _put_px(fb, w, h, x0 + ox, y0 + oy, argb);
            }
        }
        if (x0 == x1 && y0 == y1) break;
        int32_t e2 = 2 * err;
        if (e2 >= dy) { err += dy; x0 += sx; }
        if (e2 <= dx) { err += dx; y0 += sy; }
    }
    if (ops) *ops += 1u;
}

static void _vdi_circle_ring(
    uint32_t *fb, int32_t w, int32_t h,
    double cx, double cy, double r_in, double r_out,
    uint32_t argb, uint32_t *ops
) {
    int32_t x0 = (int32_t)floor(cx - r_out - 1.0);
    int32_t x1 = (int32_t)ceil(cx + r_out + 1.0);
    int32_t y0 = (int32_t)floor(cy - r_out - 1.0);
    int32_t y1 = (int32_t)ceil(cy + r_out + 1.0);
    double r_in2 = r_in * r_in;
    double r_out2 = r_out * r_out;
    for (int32_t y = y0; y <= y1; ++y) {
        double dy = (double)y - cy;
        for (int32_t x = x0; x <= x1; ++x) {
            double dx = (double)x - cx;
            double d2 = dx * dx + dy * dy;
            if (d2 >= r_in2 && d2 <= r_out2) {
                _put_px(fb, w, h, x, y, argb);
            }
        }
    }
    if (ops) *ops += 1u;
}

int32_t gem_vdi_render_antiphish_seal(
    const uint8_t        device_seed[32],
    uint32_t            *argb_fb,
    int32_t              width,
    int32_t              height,
    gem_vdi_seal_meta_t *out_meta
) {
    if (!device_seed || !argb_fb || width < 32 || height < 32 || width > 1024 || height > 1024) {
        return GEM_SECVAULT_ERR_INVAL;
    }

    /* One-way HMAC-SHA-384 derivation so the visual seal never leaks raw device_seed bytes */
    static const char DOMAIN[] = "GEM-VDI-ANTIPHISH-SEAL/v1";
    unsigned char digest[48];
    unsigned int dlen = 0u;
    if (HMAC(EVP_sha384(), device_seed, 32, (const unsigned char *)DOMAIN, sizeof(DOMAIN) - 1u, digest, &dlen) == NULL || dlen < 32u) {
        return GEM_SECVAULT_ERR_CRYPTO;
    }

    /* Rule-of-3 Optical Palette (Obsidian, Blue, Pink, White) */
    const uint32_t COL_BG     = 0xFF0B0B0Du;
    const uint32_t COL_PANEL  = 0xFF141822u;
    const uint32_t COL_BLUE   = 0xFF3B82F6u;
    const uint32_t COL_BLUE2  = 0xFF60A5FAu;
    const uint32_t COL_PINK   = 0xFFEC4899u;
    const uint32_t COL_EMER   = 0xFF22C55Eu;
    const uint32_t COL_WHITE  = 0xFFF3F4F6u;

    uint32_t ops = 0u;
    _vdi_bar(argb_fb, width, height, 0, 0, width - 1, height - 1, COL_BG, &ops);
    _vdi_bar(argb_fb, width, height, 2, 2, width - 3, height - 3, COL_PANEL, &ops);

    /* Top optical Rule-of-3 stripe (Blue | Obsidian | Pink) */
    int32_t s3 = (width - 8) / 3;
    _vdi_bar(argb_fb, width, height, 4, 4, 4 + s3, 6, COL_BLUE, &ops);
    _vdi_bar(argb_fb, width, height, 4 + s3 + 1, 4, 4 + 2 * s3, 6, COL_WHITE, &ops);
    _vdi_bar(argb_fb, width, height, 4 + 2 * s3 + 1, 4, width - 5, 6, COL_PINK, &ops);

    double cx = (double)width * 0.5;
    double cy = (double)height * 0.52;
    double min_dim = (double)((width < height) ? width : height);
    double r_outer = min_dim * 0.37;
    double r_mid = min_dim * 0.25;
    double r_inner = min_dim * 0.13;

    /* Concentric VDI circles */
    _vdi_circle_ring(argb_fb, width, height, cx, cy, r_outer - 2.0, r_outer, COL_BLUE, &ops);
    _vdi_circle_ring(argb_fb, width, height, cx, cy, r_mid - 1.8, r_mid, COL_PINK, &ops);
    _vdi_circle_ring(argb_fb, width, height, cx, cy, 0.0, r_inner, COL_BG, &ops);
    _vdi_circle_ring(argb_fb, width, height, cx, cy, r_inner - 1.6, r_inner, COL_EMER, &ops);

    /* Deterministic 12-spoke unique device constellation driven by digest bits */
    const double PI2 = 6.28318530717958647692;
    for (int i = 0; i < 12; ++i) {
        uint8_t b = digest[i];
        int active = (b & 1u) != 0u || (i % 3 == 0);
        if (!active) continue;
        double ang = (PI2 * (double)i) / 12.0 + ((double)(digest[12 + (i % 4)] & 0x0Fu) * 0.015);
        double r0 = r_inner + 2.0;
        double r1 = (b & 2u) ? (r_outer - 3.0) : (r_mid + (r_outer - r_mid) * 0.65);
        int32_t x0 = (int32_t)llround(cx + cos(ang) * r0);
        int32_t y0 = (int32_t)llround(cy + sin(ang) * r0);
        int32_t x1 = (int32_t)llround(cx + cos(ang) * r1);
        int32_t y1 = (int32_t)llround(cy + sin(ang) * r1);
        uint32_t col = (b & 4u) ? COL_PINK : ((b & 8u) ? COL_BLUE2 : COL_WHITE);
        _vdi_line(argb_fb, width, height, x0, y0, x1, y1, col, 2, &ops);
        _vdi_circle_ring(argb_fb, width, height, (double)x1, (double)y1, 0.0, 2.6, col, &ops);
    }

    /* Central unique polygon chord linking 4 digest-selected vertices on r_mid */
    int32_t px[4], py[4];
    for (int k = 0; k < 4; ++k) {
        double a = (PI2 * (double)(digest[16 + k] % 24u)) / 24.0;
        px[k] = (int32_t)llround(cx + cos(a) * (r_mid * 0.82));
        py[k] = (int32_t)llround(cy + sin(a) * (r_mid * 0.82));
    }
    for (int k = 0; k < 4; ++k) {
        int nk = (k + 1) % 4;
        _vdi_line(argb_fb, width, height, px[k], py[k], px[nk], py[nk], COL_WHITE, 1, &ops);
    }

    /* Outer 1px border */
    _vdi_line(argb_fb, width, height, 0, 0, width - 1, 0, COL_BLUE, 1, &ops);
    _vdi_line(argb_fb, width, height, width - 1, 0, width - 1, height - 1, COL_PINK, 1, &ops);
    _vdi_line(argb_fb, width, height, width - 1, height - 1, 0, height - 1, COL_BLUE, 1, &ops);
    _vdi_line(argb_fb, width, height, 0, height - 1, 0, 0, COL_PINK, 1, &ops);

    if (out_meta) {
        static const char HEX[] = "0123456789ABCDEF";
        out_meta->width = (uint32_t)width;
        out_meta->height = (uint32_t)height;
        out_meta->vdi_opcode_count = ops;
        out_meta->aes_modal_flag = 1u; /* BEG_MCTRL isolated trusted window */
        memcpy(out_meta->fingerprint16, digest, 16u);
        /* Format: "GEM-XXXX-YYYY" (13 chars + NUL) */
        out_meta->seal_code[0] = 'G';
        out_meta->seal_code[1] = 'E';
        out_meta->seal_code[2] = 'M';
        out_meta->seal_code[3] = '-';
        out_meta->seal_code[4] = HEX[(digest[0] >> 4) & 0xFu];
        out_meta->seal_code[5] = HEX[digest[0] & 0xFu];
        out_meta->seal_code[6] = HEX[(digest[1] >> 4) & 0xFu];
        out_meta->seal_code[7] = HEX[digest[1] & 0xFu];
        out_meta->seal_code[8] = '-';
        out_meta->seal_code[9] = HEX[(digest[2] >> 4) & 0xFu];
        out_meta->seal_code[10] = HEX[digest[2] & 0xFu];
        out_meta->seal_code[11] = HEX[(digest[3] >> 4) & 0xFu];
        out_meta->seal_code[12] = HEX[digest[3] & 0xFu];
        out_meta->seal_code[13] = '\0';
    }

    gem_secvault_explicit_wipe(digest, sizeof(digest));
    return GEM_SECVAULT_OK;
}
