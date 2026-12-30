package com.nuclide.gem;

import java.util.Locale;

/**
 * JNI bridge to libgem_android_jni.so (freestanding zero-heap C99 kernels compiled for arm64-v8a).
 *
 * Links unmodified native/c99/ kernels:
 *   - dri_lcb_8b6b.c (16-bit LCB 8b/6b constant-weight wire FSM, 2-peer consensus, 9-sister quorum, CRC-8 MAC)
 *   - dri_ai_intuitive.c (Q15 Kloster A_tau, Phi_4, K_band, Capped-Tsallis p*, Core-47 BIST)
 *   - dri_cern_primitives.c & dri_comms_v2.c
 */
public final class GemNativeBridge {

    public static final int ROUTE_R3_FAST_COMMIT = 0;
    public static final int ROUTE_L1_DELIBERATE = 1;
    public static final int ROUTE_ABSTAIN_WIDEN = 2;
    public static final int ROUTE_FFTV_PREEMPT = 3;

    public static final int STATE_ACTIVE = 0;
    public static final int STATE_ESCALATED = 1;
    public static final int STATE_FAIL_CLOSED = 2;

    public static final int Q15_ONE = 32768;

    private static volatile boolean sLoaded = false;
    private static volatile String sLoadError = "";

    static {
        try {
            System.loadLibrary("gem_android_jni");
            sLoaded = true;
        } catch (Throwable t) {
            sLoaded = false;
            sLoadError = t.getClass().getSimpleName() + ": " + t.getMessage();
        }
    }

    private GemNativeBridge() {}

    public static boolean isNativeLoaded() {
        return sLoaded;
    }

    public static String getLoadError() {
        return sLoadError;
    }

    private static native long[] nativeRunSelfTest();
    private static native int[] nativeEvalCappedTsallis(
            int[] qScoresQ15, int tauMinQ15, int tauMaxQ15, int lamQ15, int phi4CommitQ15);
    private static native int[] nativeStepLcbWire(int prevState, int b0, int b1);
    private static native int[] nativeStepLcbConsensus(int a0, int a1, int b0, int b1);
    private static native int[] nativeStepLcbQuorum9(int[] b0Lanes, int[] b1Lanes, int quorumK);
    private static native int[] nativeVerifyMacAlias(int b0, int b1, int mutB0, int mutB1);

    public static final class SelfTestResult {
        public final boolean nativeLoaded;
        public final boolean allOk;
        public final long aiLockstepCrc32c;
        public final long lcb65536Digest;
        public final long lcbValidPairs;
        public final long lcbErrPairs;
        public final long flags;
        public final long abiVersion;
        public final long constitutionalMask;
        public final String error;

        public SelfTestResult(boolean nativeLoaded, boolean allOk, long aiLockstepCrc32c,
                              long lcb65536Digest, long lcbValidPairs, long lcbErrPairs,
                              long flags, long abiVersion, long constitutionalMask, String error) {
            this.nativeLoaded = nativeLoaded;
            this.allOk = allOk;
            this.aiLockstepCrc32c = aiLockstepCrc32c;
            this.lcb65536Digest = lcb65536Digest;
            this.lcbValidPairs = lcbValidPairs;
            this.lcbErrPairs = lcbErrPairs;
            this.flags = flags;
            this.abiVersion = abiVersion;
            this.constitutionalMask = constitutionalMask;
            this.error = error;
        }

        public boolean hasFlag(int bit) {
            return ((flags >>> bit) & 1L) != 0L;
        }

        public String lockstepHex() {
            return String.format(Locale.US, "0x%08X", aiLockstepCrc32c & 0xFFFFFFFFL);
        }

        public String lcbDigestHex() {
            return String.format(Locale.US, "0x%08X", lcb65536Digest & 0xFFFFFFFFL);
        }
    }

    public static final class TsallisResult {
        public final int rc;
        public final int aTau;
        public final double phi4;
        public final double kBand;
        public final int supportSize;
        public final int clicheCappedCount;
        public final boolean tailLeakZero;
        public final boolean wideClusterVeto;
        public final int routeVerdict;
        public final boolean deliberationRequired;
        public final int sisterForkMask;
        public final double[] probs;

        public TsallisResult(int rc, int aTau, double phi4, double kBand,
                             int supportSize, int clicheCappedCount, boolean tailLeakZero,
                             boolean wideClusterVeto, int routeVerdict, boolean deliberationRequired,
                             int sisterForkMask, double[] probs) {
            this.rc = rc;
            this.aTau = aTau;
            this.phi4 = phi4;
            this.kBand = kBand;
            this.supportSize = supportSize;
            this.clicheCappedCount = clicheCappedCount;
            this.tailLeakZero = tailLeakZero;
            this.wideClusterVeto = wideClusterVeto;
            this.routeVerdict = routeVerdict;
            this.deliberationRequired = deliberationRequired;
            this.sisterForkMask = sisterForkMask;
            this.probs = probs;
        }

        public String routeLabel() {
            switch (routeVerdict) {
                case ROUTE_R3_FAST_COMMIT: return "COMMIT (R3)";
                case ROUTE_L1_DELIBERATE:  return "DELIBERATE (L1)";
                case ROUTE_ABSTAIN_WIDEN:  return "SELECTIVE ABSTENTION";
                case ROUTE_FFTV_PREEMPT:   return "LOOP PREEMPTED (FFTV)";
                default:                   return "HOLD";
            }
        }

        public String halbwachsState() {
            if (routeVerdict == ROUTE_FFTV_PREEMPT || routeVerdict == ROUTE_ABSTAIN_WIDEN) {
                return "C2_CONTAINED";
            }
            if (routeVerdict == ROUTE_L1_DELIBERATE || aTau >= 2 || deliberationRequired) {
                return "C1_ESCALATED";
            }
            return "C0_READY";
        }
    }

    public static final class LcbStepResult {
        public final int kind;
        public final int k3Opcode;
        public final int l0aMap;
        public final int errMask;
        public final int preState;
        public final int nextState;
        public final int capMask;
        public final int starAck;
        public final int integrityAcc;
        public final int macB0;
        public final int macB1;
        public final boolean macOk;

        public LcbStepResult(int kind, int k3Opcode, int l0aMap, int errMask,
                             int preState, int nextState, int capMask, int starAck,
                             int integrityAcc, int macB0, int macB1, boolean macOk) {
            this.kind = kind;
            this.k3Opcode = k3Opcode;
            this.l0aMap = l0aMap;
            this.errMask = errMask;
            this.preState = preState;
            this.nextState = nextState;
            this.capMask = capMask;
            this.starAck = starAck;
            this.integrityAcc = integrityAcc;
            this.macB0 = macB0;
            this.macB1 = macB1;
            this.macOk = macOk;
        }
    }

    public static final class ConsensusResult {
        public final int consensusState;
        public final int consensusCapMask;
        public final int consensusStarAck;
        public final boolean discordant;
        public final boolean overconfidentCaught;
        public final int peerAState;
        public final int peerBState;
        public final int constitutionalMask;

        public ConsensusResult(int consensusState, int consensusCapMask, int consensusStarAck,
                               boolean discordant, boolean overconfidentCaught,
                               int peerAState, int peerBState, int constitutionalMask) {
            this.consensusState = consensusState;
            this.consensusCapMask = consensusCapMask;
            this.consensusStarAck = consensusStarAck;
            this.discordant = discordant;
            this.overconfidentCaught = overconfidentCaught;
            this.peerAState = peerAState;
            this.peerBState = peerBState;
            this.constitutionalMask = constitutionalMask;
        }
    }

    public static final class Quorum9Result {
        public final int quorumState;
        public final int quorumCapMask;
        public final int quorumStarAck;
        public final int activeCount;
        public final int commitCount;
        public final int escalatedCount;
        public final int failClosedCount;
        public final int wireErrCount;
        public final boolean monoVeto;
        public final int quorumK;
        public final int constitutionalMask;
        public final int bcrCount;

        public Quorum9Result(int quorumState, int quorumCapMask, int quorumStarAck,
                             int activeCount, int commitCount, int escalatedCount,
                             int failClosedCount, int wireErrCount, boolean monoVeto,
                             int quorumK, int constitutionalMask, int bcrCount) {
            this.quorumState = quorumState;
            this.quorumCapMask = quorumCapMask;
            this.quorumStarAck = quorumStarAck;
            this.activeCount = activeCount;
            this.commitCount = commitCount;
            this.escalatedCount = escalatedCount;
            this.failClosedCount = failClosedCount;
            this.wireErrCount = wireErrCount;
            this.monoVeto = monoVeto;
            this.quorumK = quorumK;
            this.constitutionalMask = constitutionalMask;
            this.bcrCount = bcrCount;
        }
    }

    public static final class MacAliasResult {
        public final int expectedCrc8;
        public final int receivedCrc8;
        public final boolean macOk;
        public final boolean aliasCaught;
        public final int nextState;
        public final int capMask;

        public MacAliasResult(int expectedCrc8, int receivedCrc8, boolean macOk,
                              boolean aliasCaught, int nextState, int capMask) {
            this.expectedCrc8 = expectedCrc8;
            this.receivedCrc8 = receivedCrc8;
            this.macOk = macOk;
            this.aliasCaught = aliasCaught;
            this.nextState = nextState;
            this.capMask = capMask;
        }
    }

    public static String stateName(int state) {
        switch (state) {
            case STATE_ACTIVE:      return "C0_READY (ACTIVE)";
            case STATE_ESCALATED:   return "C1_ESCALATED";
            case STATE_FAIL_CLOSED: return "C2_CONTAINED (FAIL_CLOSED)";
            default:                return "UNKNOWN";
        }
    }

    public static String starAckName(int ack) {
        switch (ack) {
            case 0x1: return "0x1 IDLE";
            case 0x2: return "0x2 BCR";
            case 0x6: return "0x6 HOLD";
            case 0xA: return "0xA COMMIT";
            case 0xE: return "0xE FAIL_CLOSED";
            default:  return String.format(Locale.US, "0x%X", ack);
        }
    }

    public static String frameKindName(int kind) {
        switch (kind) {
            case 0: return "DECODE_ERROR";
            case 1: return "IDLE";
            case 2: return "CONTROL";
            case 3: return "FRAME_ERROR";
            case 4: return "CMD_START";
            case 5: return "CMD_IGNORED";
            case 6: return "FAST_CMD (K3)";
            case 7: return "TIMING (L0A)";
            case 8: return "REG_CMD";
            default: return "KIND_" + kind;
        }
    }

    public static SelfTestResult runSelfTest() {
        if (!sLoaded) {
            return new SelfTestResult(false, false, 0L, 0L, 0L, 0L, 0L, 0L, 0x09L, sLoadError);
        }
        try {
            long[] r = nativeRunSelfTest();
            if (r == null || r.length < 8) {
                return new SelfTestResult(true, false, 0L, 0L, 0L, 0L, 0L, 0L, 0x09L, "Short JNI return");
            }
            return new SelfTestResult(
                    true, r[0] == 1L, r[1], r[2], r[3], r[4], r[5], r[6], r[7], "");
        } catch (Throwable t) {
            return new SelfTestResult(true, false, 0L, 0L, 0L, 0L, 0L, 0L, 0x09L, t.toString());
        }
    }

    public static TsallisResult evalCappedTsallis(
            int[] qScoresQ15, double tauMin, double tauMax, double lambda, double phi4Commit) {
        int tMin = clampQ15(tauMin);
        int tMax = clampQ15(tauMax);
        int lam = clampQ15(lambda);
        int p4 = clampQ15(phi4Commit);

        if (sLoaded) {
            try {
                int[] r = nativeEvalCappedTsallis(qScoresQ15, tMin, tMax, lam, p4);
                if (r != null && r.length >= 28) {
                    int n = Math.max(0, Math.min(16, r[11]));
                    double[] probs = new double[n];
                    for (int i = 0; i < n; i++) {
                        probs[i] = r[12 + i] / (double) Q15_ONE;
                    }
                    return new TsallisResult(
                            r[0], r[1],
                            r[2] / (double) Q15_ONE,
                            r[3] / (double) Q15_ONE,
                            r[4], r[5],
                            r[6] == 1, r[7] == 1,
                            r[8], r[9] == 1, r[10], probs);
                }
            } catch (Throwable ignored) {}
        }

        // Deterministic fallback if JNI library is unavailable (e.g., host JVM tests)
        int n = qScoresQ15 == null ? 0 : Math.min(16, qScoresQ15.length);
        double[] probs = new double[n];
        double sum = 0.0;
        for (int i = 0; i < n; i++) {
            double v = Math.max(0.0, qScoresQ15[i] / (double) Q15_ONE);
            probs[i] = v;
            sum += v;
        }
        int aTau = 0;
        double sum4 = 0.0;
        for (int i = 0; i < n; i++) {
            probs[i] = sum > 0.0 ? probs[i] / sum : (n > 0 ? 1.0 / n : 0.0);
            if (probs[i] > tauMin) aTau++;
            double p2 = probs[i] * probs[i];
            sum4 += p2 * p2;
        }
        double phi4 = Math.pow(sum4, 0.25);
        int route = (aTau == 0) ? ROUTE_ABSTAIN_WIDEN
                : ((aTau == 1 && phi4 >= phi4Commit) ? ROUTE_R3_FAST_COMMIT : ROUTE_L1_DELIBERATE);
        return new TsallisResult(0, aTau, phi4, Math.max(0.0, tauMax - tauMin) * aTau,
                n, 0, true, false, route, route != ROUTE_R3_FAST_COMMIT, 0x1FF, probs);
    }

    public static LcbStepResult stepLcbWire(int prevState, int b0, int b1) {
        if (!sLoaded) {
            return new LcbStepResult(0, 0, 0, 1, prevState, STATE_FAIL_CLOSED, 0, 0xE, 0, 0, 0, false);
        }
        int[] r = nativeStepLcbWire(prevState, b0, b1);
        return new LcbStepResult(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], r[10], r[11] == 1);
    }

    public static ConsensusResult stepLcbConsensus(int a0, int a1, int b0, int b1) {
        if (!sLoaded) {
            return new ConsensusResult(STATE_FAIL_CLOSED, 0, 0xE, true, false, STATE_FAIL_CLOSED, STATE_FAIL_CLOSED, 0x09);
        }
        int[] r = nativeStepLcbConsensus(a0, a1, b0, b1);
        return new ConsensusResult(r[0], r[1], r[2], r[3] == 1, r[4] == 1, r[5], r[6], r[7]);
    }

    public static Quorum9Result stepLcbQuorum9(int[] b0Lanes, int[] b1Lanes, int quorumK) {
        if (!sLoaded) {
            return new Quorum9Result(STATE_FAIL_CLOSED, 0, 0xE, 0, 0, 0, 9, 0, true, quorumK, 0x09, 0);
        }
        int[] r = nativeStepLcbQuorum9(b0Lanes, b1Lanes, quorumK);
        return new Quorum9Result(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8] == 1, r[9], r[10], r[11]);
    }

    public static MacAliasResult verifyMacAlias(int b0, int b1, int mutB0, int mutB1) {
        if (!sLoaded) {
            return new MacAliasResult(0, 0, false, false, STATE_FAIL_CLOSED, 0);
        }
        int[] r = nativeVerifyMacAlias(b0, b1, mutB0, mutB1);
        return new MacAliasResult(r[0], r[1], r[2] == 1, r[3] == 1, r[4], r[5]);
    }

    private static int clampQ15(double x) {
        int v = (int) Math.round(x * Q15_ONE);
        if (v < 0) return 0;
        if (v > Q15_ONE) return Q15_ONE;
        return v;
    }
}
