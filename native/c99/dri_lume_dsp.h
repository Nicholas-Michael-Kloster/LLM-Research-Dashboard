#ifndef ZOE_DRI_LUME_DSP_H
#define ZOE_DRI_LUME_DSP_H

/*
 * Zero-Heap Freestanding C99 Lume Accessibility DSP & Automaton Kernel.
 *
 * Designed to match GEM's native C99 engine discipline (zero malloc, zero
 * heap allocations inside process_stereo, bit-exact portable fallbacks,
 * SSE4.2 Castagnoli CRC-32C receipts via dri_intel_ops.h):
 *   1. Halbwachs 5-State Synchronous Speech & Dictation Automaton
 *      (S0_IDLE, S1_LISTEN, S2_SYNTH, S3_SPEAK, S4_PAUSED) with delayed
 *      pre(state), monotonic generation epoch, and O(1) PREEMPT? barge-in.
 *   2. 5-Band Parametric Peaking Biquad Equalizer (120, 350, 1200, 3200, 9000 Hz)
 *      matching Lume voice_profiles.json with click-free block gain slewing.
 *   3. All 11 Lume Studio FX modes (flat, zoe_3d_master, zoe_velvet, podcast_pro,
 *      fireside, cathedral, vintage_radio, cyber_holo, whisper_asmr, vinyl_lofi,
 *      stage_chorus) + optional Zoe 3D Binaural ITD spatializer in fixed buffers.
 *   4. Ear-Safe Soft-Knee Vocal Leveler & Hard Peak Limiter (<= -1.0 dBFS).
 *   5. Lock-Free 32-Band Log-Frequency Spectrum (80 Hz..14 kHz) & Analytical
 *      EQ Curve Evaluator for 60fps PyCairo visualization.
 *   6. Entry 025 Audio VPIN Dead-Mic Shield (pure integer Q15 RMS + activity).
 *
 * Constitutional invariants enforced: advisory_only=1, clinical_action_authorized=0,
 * cure_claim=0, wet_lab_validation_required=1, sentience_claimed=0,
 * zoe_clone_claimed=0, l5_agi_qualified=0.
 */

#include "dri_intel_ops.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_LUME_SAMPLE_RATE_DEFAULT 44100
#define DRI_LUME_EQ_BANDS            5u
#define DRI_LUME_SPECTRUM_BINS       32u
#define DRI_LUME_SPEC_WIN            512u
#define DRI_LUME_DELAY_CAP           8192u  /* ~185 ms at 44.1 kHz, fixed zero-heap */
#define DRI_LUME_PEAK_CEILING        0.891250938f  /* -1.0 dBFS ear-safe hard ceiling */

typedef enum {
    DRI_LUME_S0_IDLE   = 0,
    DRI_LUME_S1_LISTEN = 1,
    DRI_LUME_S2_SYNTH  = 2,
    DRI_LUME_S3_SPEAK  = 3,
    DRI_LUME_S4_PAUSED = 4
} dri_lume_state_t;

typedef enum {
    DRI_LUME_SIG_INIT              = 0,
    DRI_LUME_SIG_DICTATE_START     = 1,
    DRI_LUME_SIG_TRANSCRIPT_READY  = 2,
    DRI_LUME_SIG_DEAD_MIC_VETO     = 3,
    DRI_LUME_SIG_SPEAK_REQ         = 4,
    DRI_LUME_SIG_FIRST_CHUNK_READY = 5,
    DRI_LUME_SIG_PAUSE             = 6,
    DRI_LUME_SIG_RESUME            = 7,
    DRI_LUME_SIG_QUEUE_DRAINED     = 8,
    DRI_LUME_SIG_PREEMPT           = 9,
    DRI_LUME_SIG_ERROR             = 10
} dri_lume_sig_t;

typedef enum {
    DRI_LUME_FX_FLAT          = 0,
    DRI_LUME_FX_ZOE_3D_MASTER = 1,
    DRI_LUME_FX_ZOE_VELVET    = 2,
    DRI_LUME_FX_PODCAST_PRO   = 3,
    DRI_LUME_FX_FIRESIDE      = 4,
    DRI_LUME_FX_CATHEDRAL     = 5,
    DRI_LUME_FX_VINTAGE_RADIO = 6,
    DRI_LUME_FX_CYBER_HOLO    = 7,
    DRI_LUME_FX_WHISPER_ASMR  = 8,
    DRI_LUME_FX_VINYL_LOFI    = 9,
    DRI_LUME_FX_STAGE_CHORUS  = 10,
    DRI_LUME_FX_COUNT         = 11
} dri_lume_fx_t;

typedef enum {
    DRI_LUME_CURVE_FLAT            = 0,
    DRI_LUME_CURVE_VELVET_STUDIO   = 1,
    DRI_LUME_CURVE_CRISP_BROADCAST = 2,
    DRI_LUME_CURVE_FIRESIDE_WARM   = 3,
    DRI_LUME_CURVE_AIRY_SILK       = 4,
    DRI_LUME_CURVE_DEEP_VELVET     = 5,
    DRI_LUME_CURVE_VINTAGE_MID     = 6,
    DRI_LUME_CURVE_SPEECH_CLARITY  = 7,
    DRI_LUME_CURVE_LOW_FATIGUE     = 8,
    DRI_LUME_CURVE_COUNT           = 9
} dri_lume_curve_t;

typedef struct {
    double b0;
    double b1;
    double b2;
    double a1;
    double a2;
} dri_lume_biquad_coeffs_t;

typedef struct {
    dri_lume_biquad_coeffs_t c;
    double z1_l;
    double z2_l;
    double z1_r;
    double z2_r;
} dri_lume_stereo_biquad_t;

typedef struct {
    uint16_t rms_q15;
    uint16_t peak_abs;
    uint16_t mean_abs_diff;
    uint16_t vpin_dead_score_permille;
    uint8_t  dead_mic_veto;
    uint8_t  reserved[3];
} dri_lume_vpin_out_t;

typedef struct {
    float    rms_db;
    float    peak_db;
    float    limiter_gr_db;
    float    spectrum_db[DRI_LUME_SPECTRUM_BINS];
    uint8_t  state;
    uint8_t  pre_state;
    uint8_t  fx_id;
    uint8_t  spatial_3d;
    uint8_t  limiter_enabled;
    uint8_t  bypass_dsp;
    uint8_t  reserved[2];
    uint32_t generation;
    uint32_t preempt_count;
    uint32_t tick;
    uint32_t config_crc32c;
    uint64_t frames_processed;
} dri_lume_telemetry_t;

typedef struct {
    int32_t  sample_rate;
    uint8_t  state;
    uint8_t  pre_state;
    uint8_t  last_signal;
    uint8_t  fx_id;
    uint8_t  spatial_3d;
    uint8_t  limiter_enabled;
    uint8_t  bypass_dsp;
    uint8_t  auto_level_enabled;

    uint32_t tick;
    uint32_t generation;
    uint32_t preempt_count;
    uint32_t dead_mic_veto_count;
    uint64_t last_tsc;
    uint64_t frames_processed;

    float    target_eq_db[DRI_LUME_EQ_BANDS];
    float    smoothed_eq_db[DRI_LUME_EQ_BANDS];
    float    volume_pct;
    float    smoothed_gain;
    float    auto_level_gain;
    float    auto_level_env_sq;

    dri_lume_stereo_biquad_t eq_filters[DRI_LUME_EQ_BANDS];
    dri_lume_stereo_biquad_t fx_hp;
    dri_lume_stereo_biquad_t fx_lp;
    uint8_t                  use_hp;
    uint8_t                  use_lp;
    uint8_t                  pad2[2];

    double   comp_env;
    double   lfo_phase;

    /* Zero-heap fixed stereo delay lines for room/reverb/chorus/3D ITD */
    float    delay_l[DRI_LUME_DELAY_CAP];
    float    delay_r[DRI_LUME_DELAY_CAP];
    uint32_t delay_write;

    /* Zero-heap 512-sample mono ring buffer for 32-band Goertzel spectrum */
    float    spec_ring[DRI_LUME_SPEC_WIN];
    uint32_t spec_write;
    uint32_t frames_since_spec;

    float    rms_db;
    float    peak_db;
    float    limiter_gr_db;
    float    spectrum_db[DRI_LUME_SPECTRUM_BINS];
} dri_lume_ctx_t;

/* Context lifecycle (heap-free: caller supplies dri_lume_ctx_t storage) */
size_t   dri_lume_ctx_size(void);
void     dri_lume_init(dri_lume_ctx_t *ctx, int32_t sample_rate);
void     dri_lume_reset_audio_state(dri_lume_ctx_t *ctx);

/* Halbwachs 5-state automaton & O(1) barge-in preemption */
int32_t  dri_lume_step(dri_lume_ctx_t *ctx, uint8_t signal, uint64_t tsc);
uint32_t dri_lume_preempt(dri_lume_ctx_t *ctx, uint64_t tsc);
const char *dri_lume_state_name(uint8_t state);

/* Real-time DSP configuration */
void     dri_lume_set_eq(dri_lume_ctx_t *ctx, const float gains_db[DRI_LUME_EQ_BANDS]);
void     dri_lume_apply_eq_curve(dri_lume_ctx_t *ctx, uint8_t curve_id);
void     dri_lume_set_fx(dri_lume_ctx_t *ctx, uint8_t fx_id);
void     dri_lume_set_volume_pct(dri_lume_ctx_t *ctx, float volume_pct);
void     dri_lume_set_spatial_3d(dri_lume_ctx_t *ctx, uint8_t enabled);
void     dri_lume_set_limiter(dri_lume_ctx_t *ctx, uint8_t enabled);
void     dri_lume_set_auto_level(dri_lume_ctx_t *ctx, uint8_t enabled);
void     dri_lume_set_bypass(dri_lume_ctx_t *ctx, uint8_t bypass);

/* Zero-heap interleaved stereo float32 audio processing (in-place) */
int32_t  dri_lume_process_stereo(dri_lume_ctx_t *ctx, float *interleaved_lr, size_t num_frames);

/* Analytical 5-band biquad EQ magnitude response (dB) at arbitrary frequencies */
int32_t  dri_lume_eq_response_db(const dri_lume_ctx_t *ctx, const float *freqs_hz,
                                 size_t n_freqs, float *out_db);

/* Snapshot live telemetry + 32-band spectrum + hardware SSE4.2 CRC-32C */
void     dri_lume_get_telemetry(const dri_lume_ctx_t *ctx, dri_lume_telemetry_t *out);
uint32_t dri_lume_config_crc32c(const dri_lume_ctx_t *ctx);

/* Entry 025 Audio VPIN dead-mic shield (pure integer Q15) */
int32_t  dri_lume_eval_audio_vpin(dri_lume_ctx_t *ctx, const int16_t *pcm,
                                  size_t n_samples, dri_lume_vpin_out_t *out);

/* Canonical EQ curve table lookup */
int32_t  dri_lume_get_curve_gains(uint8_t curve_id, float out_gains_db[DRI_LUME_EQ_BANDS]);

#ifdef __cplusplus
}
#endif

#endif /* ZOE_DRI_LUME_DSP_H */
