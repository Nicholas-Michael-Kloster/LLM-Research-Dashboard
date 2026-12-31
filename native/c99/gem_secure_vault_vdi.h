/*
 * Nuclide Research ||| - GEM Secure Vault, C99 mlock/explicit_bzero,
 * OpenSSL 3.5 CNSA 2.0 (FIPS 203 ML-KEM-1024 + FIPS 204 ML-DSA-87),
 * Kloster A_tau(p) Entropy Verifier & VDI Anti-Phishing Seal
 *
 * Strictly local workstation research & personal security tooling.
 * Constitutional invariants:
 *   advisory_only=1, clinical_action_authorized=0, cure_claim=0,
 *   wet_lab_validation_required=1, sentience_claimed=0,
 *   zoe_clone_claimed=0, l5_agi_qualified=0
 * Regulatory posture:
 *   dod_endorsed=0, authority_to_operate=0, fips_140_cmvp_certified=0
 */
#ifndef NUCLIDE_GEM_SECURE_VAULT_VDI_H
#define NUCLIDE_GEM_SECURE_VAULT_VDI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GEM_SECVAULT_ABI_MAGIC   0x47535631u /* "GSV1" */
#define GEM_SECVAULT_ABI_VERSION 0x01000000u /* v1.0.0 */

#define GEM_SECVAULT_OK              0
#define GEM_SECVAULT_ERR_INVAL      -1
#define GEM_SECVAULT_ERR_NOMEM      -2
#define GEM_SECVAULT_ERR_OVERFLOW   -3
#define GEM_SECVAULT_ERR_CRYPTO     -4
#define GEM_SECVAULT_ERR_VERIFY     -5
#define GEM_SECVAULT_ERR_UNSUP      -6

#define GEM_MLKEM1024_CT_MAX        2048u
#define GEM_MLKEM1024_SS_LEN        32u
#define GEM_MLKEM1024_PUB_MAX       2048u
#define GEM_MLKEM1024_PRIV_MAX      4096u

#define GEM_MLDSA87_SIG_MAX         5120u
#define GEM_MLDSA87_PUB_MAX         3072u
#define GEM_MLDSA87_PRIV_MAX        6144u

typedef struct gem_secbuf_s gem_secbuf_t;

typedef struct gem_secbuf_info_s {
    uint32_t capacity;
    uint32_t length;
    uint8_t  mlocked;
    uint8_t  dontdump;
    uint8_t  wiped;
    uint8_t  reserved;
} gem_secbuf_info_t;

typedef struct gem_entropy_audit_s {
    uint64_t total_bytes;
    uint16_t unique_bytes;
    uint16_t a_tau;
    double   tau;
    double   shannon_h0_bits;
    double   phi4_sharpness;
    double   max_byte_prob;
    double   chi_square_uniform;
    uint8_t  uniform_pass;
    uint8_t  advisory_only;
    uint8_t  clinical_action_authorized;
    uint8_t  wet_lab_validation_required;
} gem_entropy_audit_t;

typedef struct gem_vdi_seal_meta_s {
    uint32_t width;
    uint32_t height;
    uint32_t vdi_opcode_count;
    uint32_t aes_modal_flag;      /* 1 = BEG_MCTRL isolated modal surface */
    uint8_t  fingerprint16[16];   /* 128-bit display fingerprint */
    char     seal_code[18];       /* e.g. "GEM-A1B2-C3D4" NUL-terminated */
} gem_vdi_seal_meta_t;

/* ABI & capability queries */
uint32_t gem_secvault_abi_version(void);
int32_t  gem_secvault_has_cnsa2_pqc(void);

/* mlock() + MADV_DONTDUMP + OPENSSL_cleanse()/explicit_bzero() secret buffer */
gem_secbuf_t *gem_secbuf_create(size_t capacity);
int32_t       gem_secbuf_write(gem_secbuf_t *sb, const uint8_t *src, size_t len);
int32_t       gem_secbuf_read(const gem_secbuf_t *sb, uint8_t *dst, size_t dst_cap, size_t *out_len);
int32_t       gem_secbuf_info(const gem_secbuf_t *sb, gem_secbuf_info_t *out);
void          gem_secbuf_wipe(gem_secbuf_t *sb);
void          gem_secbuf_destroy(gem_secbuf_t *sb);

/* Constant-time byte comparison & explicit memory wipe */
int32_t gem_secvault_ct_equal(const uint8_t *a, const uint8_t *b, size_t len);
void    gem_secvault_explicit_wipe(void *ptr, size_t len);

/* NIST FIPS 203 ML-KEM-1024 (CNSA 2.0 Key Encapsulation via OpenSSL 3.5 EVP) */
int32_t gem_cnsa2_mlkem1024_keygen(
    uint8_t *pub_der,  size_t *pub_len,
    uint8_t *priv_der, size_t *priv_len
);
int32_t gem_cnsa2_mlkem1024_encapsulate(
    const uint8_t *pub_der, size_t pub_len,
    uint8_t *ct_out,        size_t *ct_len,
    uint8_t  ss_out[32]
);
int32_t gem_cnsa2_mlkem1024_decapsulate(
    const uint8_t *priv_der, size_t priv_len,
    const uint8_t *ct,       size_t ct_len,
    uint8_t        ss_out[32]
);

/* NIST FIPS 204 ML-DSA-87 (CNSA 2.0 Digital Signature via OpenSSL 3.5 EVP) */
int32_t gem_cnsa2_mldsa87_keygen(
    uint8_t *pub_der,  size_t *pub_len,
    uint8_t *priv_der, size_t *priv_len
);
int32_t gem_cnsa2_mldsa87_sign(
    const uint8_t *priv_der, size_t priv_len,
    const uint8_t *msg,      size_t msg_len,
    uint8_t       *sig_out,  size_t *sig_len
);
int32_t gem_cnsa2_mldsa87_verify(
    const uint8_t *pub_der, size_t pub_len,
    const uint8_t *msg,     size_t msg_len,
    const uint8_t *sig,     size_t sig_len
);

/* Kloster A_tau(p), Phi_4(p) = M_4^(1/4), Shannon H_0(X) Byte-Uniformity Audit */
int32_t gem_cnsa2_audit_entropy(
    const uint8_t       *buf,
    size_t               len,
    double               tau,
    gem_entropy_audit_t *out
);

/* Deterministic Per-Device Anti-Phishing VDI Geometric Seal (ARGB32 framebuffer) */
int32_t gem_vdi_render_antiphish_seal(
    const uint8_t       device_seed[32],
    uint32_t           *argb_fb,
    int32_t             width,
    int32_t             height,
    gem_vdi_seal_meta_t *out_meta
);

#ifdef __cplusplus
}
#endif

#endif /* NUCLIDE_GEM_SECURE_VAULT_VDI_H */
