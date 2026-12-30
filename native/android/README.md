# GEM (LLM Research Dashboard) for Android (ARM64) · Nuclide Research |||

Native Android (`arm64-v8a`, minSdk 31 / targetSdk 36) peer to GEM's Linux GTK3, macOS Swift, and Windows C# WPF desktop applications.

## Architecture and Invariants

```
+-------------------------------------------------------------------+
|  Android UI (com.nuclide.gem)                                     |
|  PROBE | DIAG | WIRE | TRACES (SHA-384) | BRIDGE (127.0.0.1 only) |
+---------------------------+---------------------------------------+
                            | JNI (zero-syscall)
                            v
+-------------------------------------------------------------------+
|  libgem_android_jni.so (arm64-v8a, -nostdlib, 16KB page-aligned)  |
|  - native/c99/dri_lcb_8b6b.c        (16-bit LCB + 9-Sister + MAC) |
|  - native/c99/dri_ai_intuitive.c    (Q15 A_tau, Phi_4, Tsallis)   |
|  - native/c99/dri_cern_primitives.c (CRC-32C, TMR, FFTV)          |
|  - native/c99/dri_comms_v2.c        (epistemic Q15, Band-14)      |
|  Invariant: nm -u == 0 (0 B heap, 0 libc imports, 0 syscalls)     |
+-------------------------------------------------------------------+
```

- **Offline-first:** Distributional Gate Probes (`A_tau`, `Phi_4`, `K_band`, Capped-Tsallis `p*`), ABLATION 0-token preflight taint checks, 16-bit LCB 8b/6b wire verification, 9-Sister quorum proofs, and the SHA-384 hash-chained trace ledger execute locally on device with zero network dependency.
- **USB Loopback Bridge:** When plugged into a desktop host via USB debugging, `scripts/deploy_android_pixel.sh` sets up strictly loopback `adb reverse` tunnels (`127.0.0.1:11434` Ollama, `127.0.0.1:8770` Zoe, `127.0.0.1:8774` Rome OS, `127.0.0.1:8782` Star-Edge). Non-loopback URLs are rejected fail-closed in both `GemBridgeClient` and `GemRomeWebActivity`.
- **Constitutional Guardrails:** Non-clinical computational research tooling only (`advisory_only=true`, `clinical_action_authorized=false`, `cure_claim=false`, `wet_lab_validation_required=true`, `sentience_claimed=false`, `zoe_clone_claimed=false`, `l5_agi_qualified=false`).

## Build and Deploy

```bash
chmod +x native/android/build_android_apk.sh
./native/android/build_android_apk.sh
./scripts/deploy_android_pixel.sh
```

Requires JDK 11+, Android SDK (API 31..36 `aapt2`, `d8`, `zipalign`, `apksigner`), `aarch64-linux-gnu-gcc`, and `rsvg-convert`.
