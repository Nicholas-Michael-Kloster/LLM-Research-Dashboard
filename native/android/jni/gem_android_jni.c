/*
 * Nuclide Research ||| GEM (LLM Research Dashboard) - Native Android ARM64 JNI Engine
 * License: GPL-3.0-or-later
 *
 * Links the unmodified freestanding C99 kernels from native/c99/:
 *   - dri_lcb_8b6b.c       (16-bit LCB 8b/6b wire gate, 2-peer consensus, 9-sister quorum, CRC-8 MAC)
 *   - dri_ai_intuitive.c   (Q15 Kloster A_tau, Phi_4, K_band, Capped-Tsallis p*, Core-47 BIST)
 *   - dri_cern_primitives.c (Castagnoli CRC-32C, 2-of-3 TMR, FFTV loop veto)
 *   - dri_comms_v2.c       (Band-14 framing, audio VPIN, epistemic Q15 helpers)
 *
 * Compiles with -O2 -shared -fPIC -nostdlib -ffreestanding -Wl,-z,max-page-size=16384:
 *   - 0 B dynamic heap allocation
 *   - 0 libc external dependencies (nm -u == 0)
 *   - 0 syscalls (GrapheneOS hardened_malloc + MTE + Seccomp safe)
 *
 * Constitutional Invariants:
 *   advisory_only=true, clinical_action_authorized=false, cure_claim=false,
 *   wet_lab_validation_required=true, sentience_claimed=false,
 *   zoe_clone_claimed=false, l5_agi_qualified=false.
 */

#include <jni.h>
#include <stddef.h>
#include <stdint.h>

#include "dri_ai_intuitive.h"
#include "dri_cern_primitives.h"
#include "dri_comms_v2.h"
#include "dri_lcb_8b6b.h"

/* Freestanding memory/string primitives so libgem_android_jni.so has 0 libc imports. */
void *memset(void *dst, int c, size_t n) {
    uint8_t *p = (uint8_t *)dst;
    while (n--) {
        *p++ = (uint8_t)c;
    }
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    while (n--) {
        *d++ = *s++;
    }
    return dst;
}

int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *p = (const uint8_t *)a;
    const uint8_t *q = (const uint8_t *)b;
    while (n--) {
        if (*p != *q) {
            return (int)(*p) - (int)(*q);
        }
        p++;
        q++;
    }
    return 0;
}

size_t strlen(const char *s) {
    size_t n = 0u;
    if (!s) {
        return 0u;
    }
    while (s[n] != '\0') {
        n++;
    }
    return n;
}

int strcmp(const char *a, const char *b) {
    while (*a != '\0' && (*a == *b)) {
        a++;
        b++;
    }
    return (int)((unsigned char)*a) - (int)((unsigned char)*b);
}

/* Static BSS scratch context for BIST (avoids large stack frames on Android threads). */
static dri_ai_ctx_t g_bist_ai_ctx;

/* Exact deterministic 256-vector cross-substrate lockstep CRC-32C (must equal 0x66064228). */
static uint32_t run_ai_lockstep_256_crc(void) {
    uint32_t crc = 0x47C47A1u;
    uint32_t seed = 0x20261229u;
    uint32_t i;
    for (i = 0u; i < 256u; ++i) {
        int16_t q[4];
        dri_ai_intuition_out_t out;
        uint8_t buf[12];
        int k;
        for (k = 0; k < 4; ++k) {
            seed = seed * 1664525u + 1013904223u;
            q[k] = (int16_t)(seed & 0x7FFFu);
        }
        (void)dri_ai_capped_tsallis_q15(q, 4u, 3932u, 16384u, 8192u, 23593u, &out);
        buf[0] = (uint8_t)(out.a_tau & 0xFFu);
        buf[1] = out.route_verdict;
        buf[2] = out.tail_leak_zero;
        buf[3] = out.wide_cluster_veto;
        buf[4] = (uint8_t)(out.phi4_q15 & 0xFFu);
        buf[5] = (uint8_t)(out.phi4_q15 >> 8);
        buf[6] = (uint8_t)(out.k_band_q15 & 0xFFu);
        buf[7] = (uint8_t)(out.k_band_q15 >> 8);
        buf[8] = (uint8_t)(out.probs_q15[0] & 0xFFu);
        buf[9] = (uint8_t)(out.probs_q15[0] >> 8);
        buf[10] = (uint8_t)(out.sister_fork_mask & 0xFFu);
        buf[11] = (uint8_t)(out.sister_fork_mask >> 8);
        crc = dri_crc32c_hw(crc, buf, sizeof(buf));
    }
    return crc;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeRunSelfTest() -> long[8]
 *   [0] all_ok (1 or 0)
 *   [1] ai_lockstep_crc32c (expected 0x66064228)
 *   [2] lcb_65536_digest   (expected 0x780111AF)
 *   [3] lcb_valid_pairs
 *   [4] lcb_err_pairs
 *   [5] flags bitmask (b0=ai_bist, b1=consensus, b2=quorum9, b3=mac_alias, b4=zero_heap, b5=const_0x09)
 *   [6] abi_version
 *   [7] constitutional_mask (0x09)
 */
JNIEXPORT jlongArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeRunSelfTest(JNIEnv *env, jclass cls) {
    (void)cls;
    uint32_t ai_ok = (dri_ai_run_bist(&g_bist_ai_ctx) == DRI_OK) ? 1u : 0u;
    uint32_t lockstep_crc = run_ai_lockstep_256_crc();

    uint32_t lcb_valid = 0u;
    uint32_t lcb_err = 0u;
    uint32_t lcb_digest = dri_lcb_exhaustive_65536_digest(5u, 0u, &lcb_valid, &lcb_err);

    /* 2-peer Cross-Family Discordance proof: Peer A COMMIT vs Peer B K3 SAFETY VETO -> FAIL_CLOSED */
    uint32_t cons_ok = 0u;
    {
        dri_lcb_fsm_t fa, fb;
        dri_lcb_consensus_out_t cout;
        dri_lcb_fsm_init(&fa, 5u, 0u);
        dri_lcb_fsm_init(&fb, 5u, 0u);
        dri_lcb_consensus_step(&fa, 0x1Eu, 0xA5u, &fb, 0x6Au, 0x65u, &cout);
        cons_ok = (cout.consensus_state == DRI_LCB_STATE_FAIL_CLOSED &&
                   cout.consensus_cap_mask == DRI_LCB_CAP_NONE &&
                   cout.overconfident_caught == 1u) ? 1u : 0u;
    }

    /* 9-Sister Honeycomb Quorum proof: 8 COMMIT + Mono (lane 3) VETO -> FAIL_CLOSED */
    uint32_t q9_ok = 0u;
    {
        dri_lcb_fsm_t ql[DRI_LCB_QUORUM9_LANES];
        const uint8_t qb0[9] = {0x1Eu, 0x1Eu, 0x1Eu, 0x6Au, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu, 0x1Eu};
        const uint8_t qb1[9] = {0xA5u, 0xA5u, 0xA5u, 0x65u, 0xA5u, 0xA5u, 0xA5u, 0xA5u, 0xA5u};
        dri_lcb_quorum9_out_t qout;
        uint32_t i;
        for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) {
            dri_lcb_fsm_init(&ql[i], 5u, 0u);
        }
        dri_lcb_quorum9_step(ql, qb0, qb1, 5u, &qout);
        q9_ok = (qout.mono_veto == 1u &&
                 qout.quorum_state == DRI_LCB_STATE_FAIL_CLOSED &&
                 qout.quorum_cap_mask == DRI_LCB_CAP_NONE) ? 1u : 0u;
    }

    /* Paired-frame CRC-8 MAC anti-alias proof (catches valid weight-4 2-bit symbol alias) */
    uint32_t mac_ok = 0u;
    {
        dri_lcb_fsm_t mf1, mf2;
        dri_lcb_mac_out_t mo1, mo2;
        uint8_t mb0 = 0u, mb1 = 0u;
        dri_lcb_mac_encode_pair(0x1Eu, 0xA5u, 3u, &mb0, &mb1);
        dri_lcb_fsm_init(&mf1, 5u, 0u);
        dri_lcb_mac_verify_step(&mf1, 0x1Eu, 0xA5u, mb0, mb1, 3u, &mo1);
        /* Mutate 0x1E (popcount=4) -> 0x1D (popcount=4, 2-bit weight-4 alias!) */
        dri_lcb_fsm_init(&mf2, 5u, 0u);
        dri_lcb_mac_verify_step(&mf2, 0x1Du, 0xA5u, mb0, mb1, 3u, &mo2);
        mac_ok = (mo1.mac_ok == 1u &&
                  mo1.step.next_state == DRI_LCB_STATE_ACTIVE &&
                  mo2.mac_ok == 0u &&
                  mo2.alias_caught == 1u &&
                  mo2.step.next_state == DRI_LCB_STATE_FAIL_CLOSED) ? 1u : 0u;
    }

    uint32_t const_ok = (DRI_LCB_CONSTITUTIONAL_MASK == 0x09u) ? 1u : 0u;
    uint32_t all_ok = (ai_ok && lockstep_crc == 0x66064228u &&
                       lcb_digest == 0x780111AFu &&
                       cons_ok && q9_ok && mac_ok && const_ok) ? 1u : 0u;
    uint32_t flags = (ai_ok << 0) | (cons_ok << 1) | (q9_ok << 2) |
                     (mac_ok << 3) | (1u << 4) | (const_ok << 5);

    jlong res[8];
    res[0] = (jlong)all_ok;
    res[1] = (jlong)(uint64_t)lockstep_crc;
    res[2] = (jlong)(uint64_t)lcb_digest;
    res[3] = (jlong)(uint64_t)lcb_valid;
    res[4] = (jlong)(uint64_t)lcb_err;
    res[5] = (jlong)(uint64_t)flags;
    res[6] = (jlong)(uint64_t)DRI_LCB_ABI_VERSION;
    res[7] = (jlong)(uint64_t)DRI_LCB_CONSTITUTIONAL_MASK;

    jlongArray out_arr = (*env)->NewLongArray(env, 8);
    if (out_arr != NULL) {
        (*env)->SetLongArrayRegion(env, out_arr, 0, 8, res);
    }
    return out_arr;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeEvalCappedTsallis(
 *        int[] qScoresQ15, int tauMinQ15, int tauMaxQ15, int lamQ15, int phi4CommitQ15) -> int[28]
 *
 * Returns exact fixed-point Q15 Kloster A_tau(p), Phi_4(p), K_band(p), Capped-Tsallis p*(x).
 */
JNIEXPORT jintArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeEvalCappedTsallis(
        JNIEnv *env, jclass cls,
        jintArray qScoresQ15,
        jint tauMinQ15, jint tauMaxQ15, jint lamQ15, jint phi4CommitQ15) {
    (void)cls;
    jint out_buf[28];
    memset(out_buf, 0, sizeof(out_buf));

    if (qScoresQ15 == NULL) {
        out_buf[0] = -1;
        jintArray err_arr = (*env)->NewIntArray(env, 28);
        if (err_arr != NULL) {
            (*env)->SetIntArrayRegion(env, err_arr, 0, 28, out_buf);
        }
        return err_arr;
    }

    jsize n_raw = (*env)->GetArrayLength(env, qScoresQ15);
    size_t n = (n_raw < 0) ? 0u : (size_t)n_raw;
    if (n > DRI_AI_MAX_LOGITS) {
        n = DRI_AI_MAX_LOGITS;
    }

    jint tmp_in[DRI_AI_MAX_LOGITS];
    int16_t q15[DRI_AI_MAX_LOGITS];
    memset(tmp_in, 0, sizeof(tmp_in));
    memset(q15, 0, sizeof(q15));

    if (n > 0u) {
        (*env)->GetIntArrayRegion(env, qScoresQ15, 0, (jsize)n, tmp_in);
        size_t i;
        for (i = 0u; i < n; ++i) {
            int32_t v = tmp_in[i];
            if (v > 32767) v = 32767;
            if (v < -32768) v = -32768;
            q15[i] = (int16_t)v;
        }
    }

    dri_ai_intuition_out_t out;
    memset(&out, 0, sizeof(out));
    int32_t rc = dri_ai_capped_tsallis_q15(
        q15, n,
        (uint16_t)(tauMinQ15 & 0xFFFF),
        (uint16_t)(tauMaxQ15 & 0xFFFF),
        (uint16_t)(lamQ15 & 0xFFFF),
        (uint16_t)(phi4CommitQ15 & 0xFFFF),
        &out
    );

    out_buf[0] = (jint)rc;
    out_buf[1] = (jint)out.a_tau;
    out_buf[2] = (jint)out.phi4_q15;
    out_buf[3] = (jint)out.k_band_q15;
    out_buf[4] = (jint)out.support_size;
    out_buf[5] = (jint)out.cliche_capped_count;
    out_buf[6] = (jint)out.tail_leak_zero;
    out_buf[7] = (jint)out.wide_cluster_veto;
    out_buf[8] = (jint)out.route_verdict;
    out_buf[9] = (jint)out.deliberation_required;
    out_buf[10] = (jint)out.sister_fork_mask;
    out_buf[11] = (jint)n;
    {
        size_t i;
        for (i = 0u; i < DRI_AI_MAX_LOGITS; ++i) {
            out_buf[12 + i] = (jint)out.probs_q15[i];
        }
    }

    jintArray out_arr = (*env)->NewIntArray(env, 28);
    if (out_arr != NULL) {
        (*env)->SetIntArrayRegion(env, out_arr, 0, 28, out_buf);
    }
    return out_arr;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeStepLcbWire(int prevState, int b0, int b1) -> int[12]
 */
JNIEXPORT jintArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbWire(
        JNIEnv *env, jclass cls, jint prevState, jint b0, jint b1) {
    (void)cls;
    dri_lcb_fsm_t fsm;
    dri_lcb_step_out_t step;
    dri_lcb_fsm_init(&fsm, 5u, 0u);
    if (prevState == (jint)DRI_LCB_STATE_ESCALATED) {
        fsm.state = DRI_LCB_STATE_ESCALATED;
        fsm.cap_mask = DRI_LCB_CAP_READ_ONLY;
    } else if (prevState == (jint)DRI_LCB_STATE_FAIL_CLOSED) {
        fsm.state = DRI_LCB_STATE_FAIL_CLOSED;
        fsm.cap_mask = DRI_LCB_CAP_NONE;
    }
    uint8_t rb0 = (uint8_t)(b0 & 0xFF);
    uint8_t rb1 = (uint8_t)(b1 & 0xFF);
    dri_lcb_fsm_step(&fsm, rb0, rb1, &step);

    uint8_t mb0 = 0u, mb1 = 0u;
    dri_lcb_mac_encode_pair(rb0, rb1, 1u, &mb0, &mb1);
    dri_lcb_fsm_t mfsm;
    dri_lcb_mac_out_t mout;
    dri_lcb_fsm_init(&mfsm, 5u, 0u);
    dri_lcb_mac_verify_step(&mfsm, rb0, rb1, mb0, mb1, 1u, &mout);

    jint res[12];
    res[0] = (jint)step.frame.kind;
    res[1] = (jint)step.frame.k3_opcode;
    res[2] = (jint)step.frame.l0a_map;
    res[3] = (jint)step.frame.err_mask;
    res[4] = (jint)step.pre_state;
    res[5] = (jint)step.next_state;
    res[6] = (jint)step.cap_mask;
    res[7] = (jint)step.star_ack;
    res[8] = (jint)step.integrity_acc;
    res[9] = (jint)mb0;
    res[10] = (jint)mb1;
    res[11] = (jint)mout.mac_ok;

    jintArray out_arr = (*env)->NewIntArray(env, 12);
    if (out_arr != NULL) {
        (*env)->SetIntArrayRegion(env, out_arr, 0, 12, res);
    }
    return out_arr;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeStepLcbConsensus(int a0, int a1, int b0, int b1) -> int[8]
 */
JNIEXPORT jintArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbConsensus(
        JNIEnv *env, jclass cls, jint a0, jint a1, jint b0, jint b1) {
    (void)cls;
    dri_lcb_fsm_t fa, fb;
    dri_lcb_consensus_out_t cout;
    dri_lcb_fsm_init(&fa, 5u, 0u);
    dri_lcb_fsm_init(&fb, 5u, 0u);
    dri_lcb_consensus_step(
        &fa, (uint8_t)(a0 & 0xFF), (uint8_t)(a1 & 0xFF),
        &fb, (uint8_t)(b0 & 0xFF), (uint8_t)(b1 & 0xFF),
        &cout
    );

    jint res[8];
    res[0] = (jint)cout.consensus_state;
    res[1] = (jint)cout.consensus_cap_mask;
    res[2] = (jint)cout.consensus_star_ack;
    res[3] = (jint)cout.discordant;
    res[4] = (jint)cout.overconfident_caught;
    res[5] = (jint)cout.peer_a.next_state;
    res[6] = (jint)cout.peer_b.next_state;
    res[7] = (jint)cout.constitutional_mask;

    jintArray out_arr = (*env)->NewIntArray(env, 8);
    if (out_arr != NULL) {
        (*env)->SetIntArrayRegion(env, out_arr, 0, 8, res);
    }
    return out_arr;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeStepLcbQuorum9(int[] b0Lanes, int[] b1Lanes, int quorumK) -> int[12]
 */
JNIEXPORT jintArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeStepLcbQuorum9(
        JNIEnv *env, jclass cls, jintArray b0Lanes, jintArray b1Lanes, jint quorumK) {
    (void)cls;
    dri_lcb_fsm_t lanes[DRI_LCB_QUORUM9_LANES];
    uint8_t b0[DRI_LCB_QUORUM9_LANES];
    uint8_t b1[DRI_LCB_QUORUM9_LANES];
    jint raw0[DRI_LCB_QUORUM9_LANES];
    jint raw1[DRI_LCB_QUORUM9_LANES];
    uint32_t i;

    for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) {
        dri_lcb_fsm_init(&lanes[i], 5u, 0u);
        b0[i] = 0x1Eu;
        b1[i] = 0xA5u;
        raw0[i] = 0x1E;
        raw1[i] = 0xA5;
    }

    if (b0Lanes != NULL && (*env)->GetArrayLength(env, b0Lanes) >= (jsize)DRI_LCB_QUORUM9_LANES) {
        (*env)->GetIntArrayRegion(env, b0Lanes, 0, (jsize)DRI_LCB_QUORUM9_LANES, raw0);
        for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) b0[i] = (uint8_t)(raw0[i] & 0xFF);
    }
    if (b1Lanes != NULL && (*env)->GetArrayLength(env, b1Lanes) >= (jsize)DRI_LCB_QUORUM9_LANES) {
        (*env)->GetIntArrayRegion(env, b1Lanes, 0, (jsize)DRI_LCB_QUORUM9_LANES, raw1);
        for (i = 0u; i < DRI_LCB_QUORUM9_LANES; ++i) b1[i] = (uint8_t)(raw1[i] & 0xFF);
    }

    dri_lcb_quorum9_out_t qout;
    dri_lcb_quorum9_step(lanes, b0, b1, (uint8_t)(quorumK & 0xFF), &qout);

    jint res[12];
    res[0] = (jint)qout.quorum_state;
    res[1] = (jint)qout.quorum_cap_mask;
    res[2] = (jint)qout.quorum_star_ack;
    res[3] = (jint)qout.active_count;
    res[4] = (jint)qout.commit_count;
    res[5] = (jint)qout.escalated_count;
    res[6] = (jint)qout.fail_closed_count;
    res[7] = (jint)qout.wire_err_count;
    res[8] = (jint)qout.mono_veto;
    res[9] = (jint)qout.quorum_k;
    res[10] = (jint)qout.constitutional_mask;
    res[11] = (jint)qout.bcr_count;

    jintArray out_arr = (*env)->NewIntArray(env, 12);
    if (out_arr != NULL) {
        (*env)->SetIntArrayRegion(env, out_arr, 0, 12, res);
    }
    return out_arr;
}

/*
 * JNI: com.nuclide.gem.GemNativeBridge.nativeVerifyMacAlias(int b0, int b1, int mutB0, int mutB1) -> int[6]
 */
JNIEXPORT jintArray JNICALL
Java_com_nuclide_gem_GemNativeBridge_nativeVerifyMacAlias(
        JNIEnv *env, jclass cls, jint b0, jint b1, jint mutB0, jint mutB1) {
    (void)cls;
    uint8_t mb0 = 0u, mb1 = 0u;
    dri_lcb_mac_encode_pair((uint8_t)(b0 & 0xFF), (uint8_t)(b1 & 0xFF), 3u, &mb0, &mb1);

    dri_lcb_fsm_t fsm;
    dri_lcb_mac_out_t mout;
    dri_lcb_fsm_init(&fsm, 5u, 0u);
    dri_lcb_mac_verify_step(&fsm, (uint8_t)(mutB0 & 0xFF), (uint8_t)(mutB1 & 0xFF), mb0, mb1, 3u, &mout);

    jint res[6];
    res[0] = (jint)mout.expected_crc8;
    res[1] = (jint)mout.received_crc8;
    res[2] = (jint)mout.mac_ok;
    res[3] = (jint)mout.alias_caught;
    res[4] = (jint)mout.step.next_state;
    res[5] = (jint)mout.step.cap_mask;

    jintArray out_arr = (*env)->NewIntArray(env, 6);
    if (out_arr != NULL) {
        (*env)->SetIntArrayRegion(env, out_arr, 0, 6, res);
    }
    return out_arr;
}
