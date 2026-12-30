#include "dri_lume_dsp.h"

#include <math.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* Canonical 5-band EQ center frequencies & Q matching Lume voice_profiles.json */
static const double kEqFreqHz[DRI_LUME_EQ_BANDS] = {120.0, 350.0, 1200.0, 3200.0, 9000.0};
static const double kEqQ[DRI_LUME_EQ_BANDS]      = {1.0,   1.0,   1.0,    1.1,    0.9};

static const float kEqCurves[DRI_LUME_CURVE_COUNT][DRI_LUME_EQ_BANDS] = {
    /* 0 flat            */ { 0.0f,  0.0f,  0.0f,  0.0f,  0.0f},
    /* 1 velvet_studio   */ { 1.5f, -1.0f, -0.5f,  1.8f,  3.5f},
    /* 2 crisp_broadcast */ { 2.0f, -2.5f,  0.5f,  3.0f,  2.5f},
    /* 3 fireside_warm   */ { 3.5f,  0.5f, -0.5f, -1.5f, -2.5f},
    /* 4 airy_silk       */ { 0.5f, -1.5f,  0.5f,  2.5f,  5.0f},
    /* 5 deep_velvet     */ { 4.0f, -1.0f, -1.0f,  1.0f,  1.5f},
    /* 6 vintage_mid     */ {-4.0f,  1.5f,  4.0f,  2.0f, -5.0f},
    /* 7 speech_clarity  */ { 0.5f, -2.2f,  0.8f,  3.6f,  1.8f},
    /* 8 low_fatigue     */ { 1.2f,  0.0f, -0.5f, -1.6f, -3.2f},
};

/* Log-spaced 32-band center frequencies spanning 80 Hz .. 14000 Hz */
static const double kSpecFreqHz[DRI_LUME_SPECTRUM_BINS] = {
       80.0,    94.3,   111.1,   130.9,   154.3,   181.9,   214.4,   252.6,
      297.7,   350.9,   413.5,   487.4,   574.4,   676.9,   797.8,   940.2,
     1108.0,  1305.8,  1538.9,  1813.7,  2137.5,  2519.0,  2968.7,  3498.7,
     4123.3,  4859.3,  5726.8,  6749.1,  7953.9,  9373.8, 11047.2, 13019.3,
};

static inline double clamp_d(double v, double lo, double hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static inline float clamp_f(float v, float lo, float hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static inline int is_finite_f(float v) {
    return isfinite(v) ? 1 : 0;
}

static dri_lume_biquad_coeffs_t make_peaking_eq(double freq_hz, double q, double gain_db, double sr) {
    dri_lume_biquad_coeffs_t out = {1.0, 0.0, 0.0, 0.0, 0.0};
    if (sr <= 1000.0 || fabs(gain_db) < 0.001) {
        return out;
    }
    double f = clamp_d(freq_hz, 20.0, sr * 0.45);
    double A = pow(10.0, gain_db / 40.0);
    double w0 = 2.0 * M_PI * f / sr;
    double cw = cos(w0);
    double sw = sin(w0);
    double alpha = sw / (2.0 * clamp_d(q, 0.25, 8.0));

    double b0 = 1.0 + alpha * A;
    double b1 = -2.0 * cw;
    double b2 = 1.0 - alpha * A;
    double a0 = 1.0 + alpha / A;
    double a1 = -2.0 * cw;
    double a2 = 1.0 - alpha / A;

    out.b0 = b0 / a0;
    out.b1 = b1 / a0;
    out.b2 = b2 / a0;
    out.a1 = a1 / a0;
    out.a2 = a2 / a0;
    return out;
}

static dri_lume_biquad_coeffs_t make_highpass(double freq_hz, double q, double sr) {
    dri_lume_biquad_coeffs_t out = {1.0, 0.0, 0.0, 0.0, 0.0};
    if (sr <= 1000.0) return out;
    double f = clamp_d(freq_hz, 15.0, sr * 0.45);
    double w0 = 2.0 * M_PI * f / sr;
    double cw = cos(w0);
    double sw = sin(w0);
    double alpha = sw / (2.0 * clamp_d(q, 0.25, 8.0));

    double b0 = (1.0 + cw) * 0.5;
    double b1 = -(1.0 + cw);
    double b2 = (1.0 + cw) * 0.5;
    double a0 = 1.0 + alpha;
    double a1 = -2.0 * cw;
    double a2 = 1.0 - alpha;

    out.b0 = b0 / a0;
    out.b1 = b1 / a0;
    out.b2 = b2 / a0;
    out.a1 = a1 / a0;
    out.a2 = a2 / a0;
    return out;
}

static dri_lume_biquad_coeffs_t make_lowpass(double freq_hz, double q, double sr) {
    dri_lume_biquad_coeffs_t out = {1.0, 0.0, 0.0, 0.0, 0.0};
    if (sr <= 1000.0) return out;
    double f = clamp_d(freq_hz, 100.0, sr * 0.45);
    double w0 = 2.0 * M_PI * f / sr;
    double cw = cos(w0);
    double sw = sin(w0);
    double alpha = sw / (2.0 * clamp_d(q, 0.25, 8.0));

    double b0 = (1.0 - cw) * 0.5;
    double b1 = 1.0 - cw;
    double b2 = (1.0 - cw) * 0.5;
    double a0 = 1.0 + alpha;
    double a1 = -2.0 * cw;
    double a2 = 1.0 - alpha;

    out.b0 = b0 / a0;
    out.b1 = b1 / a0;
    out.b2 = b2 / a0;
    out.a1 = a1 / a0;
    out.a2 = a2 / a0;
    return out;
}

static inline void biquad_reset(dri_lume_stereo_biquad_t *bq) {
    bq->z1_l = 0.0;
    bq->z2_l = 0.0;
    bq->z1_r = 0.0;
    bq->z2_r = 0.0;
}

static inline void biquad_process_frame(dri_lume_stereo_biquad_t *bq, float *l, float *r) {
    double xl = (double)(*l);
    double yl = bq->c.b0 * xl + bq->z1_l;
    bq->z1_l = bq->c.b1 * xl - bq->c.a1 * yl + bq->z2_l;
    bq->z2_l = bq->c.b2 * xl - bq->c.a2 * yl;

    double xr = (double)(*r);
    double yr = bq->c.b0 * xr + bq->z1_r;
    bq->z1_r = bq->c.b1 * xr - bq->c.a1 * yr + bq->z2_r;
    bq->z2_r = bq->c.b2 * xr - bq->c.a2 * yr;

    *l = (float)yl;
    *r = (float)yr;
}

static void configure_fx_filters(dri_lume_ctx_t *ctx) {
    double sr = (double)(ctx->sample_rate > 0 ? ctx->sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT);
    ctx->use_hp = 0u;
    ctx->use_lp = 0u;
    switch ((dri_lume_fx_t)ctx->fx_id) {
        case DRI_LUME_FX_ZOE_3D_MASTER:
            ctx->fx_hp.c = make_highpass(65.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_ZOE_VELVET:
            ctx->fx_hp.c = make_highpass(70.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_PODCAST_PRO:
            ctx->fx_hp.c = make_highpass(85.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_FIRESIDE:
            ctx->fx_hp.c = make_highpass(65.0, 0.707, sr);
            ctx->fx_lp.c = make_lowpass(7500.0, 0.707, sr);
            ctx->use_hp = 1u;
            ctx->use_lp = 1u;
            break;
        case DRI_LUME_FX_CATHEDRAL:
            ctx->fx_hp.c = make_highpass(80.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_VINTAGE_RADIO:
            ctx->fx_hp.c = make_highpass(320.0, 0.85, sr);
            ctx->fx_lp.c = make_lowpass(3400.0, 0.85, sr);
            ctx->use_hp = 1u;
            ctx->use_lp = 1u;
            break;
        case DRI_LUME_FX_CYBER_HOLO:
            ctx->fx_hp.c = make_highpass(120.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_WHISPER_ASMR:
            ctx->fx_hp.c = make_highpass(60.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_VINYL_LOFI:
            ctx->fx_hp.c = make_highpass(90.0, 0.707, sr);
            ctx->fx_lp.c = make_lowpass(5600.0, 0.707, sr);
            ctx->use_hp = 1u;
            ctx->use_lp = 1u;
            break;
        case DRI_LUME_FX_STAGE_CHORUS:
            ctx->fx_hp.c = make_highpass(75.0, 0.707, sr);
            ctx->use_hp = 1u;
            break;
        case DRI_LUME_FX_FLAT:
        default:
            break;
    }
}

static void refresh_eq_coeffs(dri_lume_ctx_t *ctx, int snap_immediate) {
    double sr = (double)(ctx->sample_rate > 0 ? ctx->sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT);
    for (uint32_t i = 0; i < DRI_LUME_EQ_BANDS; ++i) {
        if (snap_immediate) {
            ctx->smoothed_eq_db[i] = ctx->target_eq_db[i];
            ctx->eq_filters[i].c = make_peaking_eq(
                kEqFreqHz[i], kEqQ[i], (double)ctx->smoothed_eq_db[i], sr);
        } else {
            float diff = ctx->target_eq_db[i] - ctx->smoothed_eq_db[i];
            if (fabsf(diff) < 1e-4f) {
                if (diff != 0.0f) {
                    ctx->smoothed_eq_db[i] = ctx->target_eq_db[i];
                    ctx->eq_filters[i].c = make_peaking_eq(
                        kEqFreqHz[i], kEqQ[i], (double)ctx->smoothed_eq_db[i], sr);
                }
                continue;
            }
            ctx->smoothed_eq_db[i] += 0.30f * diff;
            ctx->eq_filters[i].c = make_peaking_eq(
                kEqFreqHz[i], kEqQ[i], (double)ctx->smoothed_eq_db[i], sr);
        }
    }
}

static float s_hann_win[DRI_LUME_SPEC_WIN];
static int s_hann_ready = 0;
static double s_goertzel_sr = 0.0;
static double s_goertzel_coeff[DRI_LUME_SPECTRUM_BINS];
static uint8_t s_goertzel_valid[DRI_LUME_SPECTRUM_BINS];

static void ensure_spectrum_tables(double sr) {
    if (!s_hann_ready) {
        const uint32_t N = DRI_LUME_SPEC_WIN;
        const double scale = (2.0 * M_PI) / (double)(N - 1u);
        for (uint32_t n = 0; n < N; ++n) {
            s_hann_win[n] = (float)(0.5 * (1.0 - cos(scale * (double)n)));
        }
        s_hann_ready = 1;
    }
    if (s_goertzel_sr != sr) {
        for (uint32_t b = 0; b < DRI_LUME_SPECTRUM_BINS; ++b) {
            double f = kSpecFreqHz[b];
            if (f >= sr * 0.48) {
                s_goertzel_valid[b] = 0u;
                s_goertzel_coeff[b] = 0.0;
            } else {
                s_goertzel_valid[b] = 1u;
                s_goertzel_coeff[b] = 2.0 * cos((2.0 * M_PI * f) / sr);
            }
        }
        s_goertzel_sr = sr;
    }
}

static uint32_t isqrt64_local(uint64_t x) {
    if (x == 0u) return 0u;
    uint64_t op = x;
    uint64_t res = 0u;
    uint64_t one = (uint64_t)1u << 62;
    while (one > op) {
        one >>= 2;
    }
    while (one != 0u) {
        if (op >= res + one) {
            op -= res + one;
            res = (res >> 1) + one;
        } else {
            res >>= 1;
        }
        one >>= 2;
    }
    return (uint32_t)res;
}

static void update_spectrum_goertzel(dri_lume_ctx_t *ctx) {
    double sr = (double)(ctx->sample_rate > 0 ? ctx->sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT);
    const uint32_t N = DRI_LUME_SPEC_WIN;
    uint32_t start = ctx->spec_write;
    ensure_spectrum_tables(sr);

    /* Copy ring into a small stack buffer using precomputed Hann window (zero heap, zero cos()) */
    float win[DRI_LUME_SPEC_WIN];
    for (uint32_t n = 0; n < N; ++n) {
        uint32_t idx = (start + n) & (DRI_LUME_SPEC_WIN - 1u);
        win[n] = ctx->spec_ring[idx] * s_hann_win[n];
    }

    for (uint32_t b = 0; b < DRI_LUME_SPECTRUM_BINS; ++b) {
        if (!s_goertzel_valid[b]) {
            ctx->spectrum_db[b] = -60.0f;
            continue;
        }
        double coeff = s_goertzel_coeff[b];
        double s1 = 0.0;
        double s2 = 0.0;
        for (uint32_t n = 0; n < N; ++n) {
            double s0 = (double)win[n] + coeff * s1 - s2;
            s2 = s1;
            s1 = s0;
        }
        double power = s1 * s1 + s2 * s2 - coeff * s1 * s2;
        if (power < 0.0) power = 0.0;
        double mag = sqrt(power) / ((double)N * 0.25);
        double db = (mag > 1e-6) ? (20.0 * log10(mag)) : -60.0;
        db = clamp_d(db, -60.0, 0.0);
        /* Gentle visual decay smoothing so 60fps bars glide cleanly */
        float prev = ctx->spectrum_db[b];
        float cur = (float)db;
        ctx->spectrum_db[b] = (cur > prev) ? (prev + 0.65f * (cur - prev)) : (prev + 0.28f * (cur - prev));
    }
}

/* ------------------------------------------------------------------- Public */

size_t dri_lume_ctx_size(void) {
    return sizeof(dri_lume_ctx_t);
}

void dri_lume_init(dri_lume_ctx_t *ctx, int32_t sample_rate) {
    if (ctx == NULL) return;
    memset(ctx, 0, sizeof(*ctx));
    ctx->sample_rate = (sample_rate >= 8000 && sample_rate <= 192000)
        ? sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT;
    ctx->state = (uint8_t)DRI_LUME_S0_IDLE;
    ctx->pre_state = (uint8_t)DRI_LUME_S0_IDLE;
    ctx->last_signal = (uint8_t)DRI_LUME_SIG_INIT;
    ctx->fx_id = (uint8_t)DRI_LUME_FX_ZOE_3D_MASTER;
    ctx->spatial_3d = 1u;
    ctx->limiter_enabled = 1u;
    ctx->bypass_dsp = 0u;
    ctx->auto_level_enabled = 1u;
    ctx->volume_pct = 0.0f;
    ctx->smoothed_gain = 1.0f;
    ctx->auto_level_gain = 1.0f;
    ctx->auto_level_env_sq = 0.01f;
    ctx->rms_db = -60.0f;
    ctx->peak_db = -60.0f;
    ctx->limiter_gr_db = 0.0f;
    for (uint32_t i = 0; i < DRI_LUME_SPECTRUM_BINS; ++i) {
        ctx->spectrum_db[i] = -60.0f;
    }
    dri_lume_apply_eq_curve(ctx, (uint8_t)DRI_LUME_CURVE_SPEECH_CLARITY);
    refresh_eq_coeffs(ctx, 1);
    configure_fx_filters(ctx);
}

void dri_lume_reset_audio_state(dri_lume_ctx_t *ctx) {
    if (ctx == NULL) return;
    for (uint32_t i = 0; i < DRI_LUME_EQ_BANDS; ++i) {
        biquad_reset(&ctx->eq_filters[i]);
    }
    biquad_reset(&ctx->fx_hp);
    biquad_reset(&ctx->fx_lp);
    ctx->comp_env = 0.0;
    ctx->lfo_phase = 0.0;
    ctx->auto_level_gain = 1.0f;
    ctx->auto_level_env_sq = 0.01f;
    memset(ctx->delay_l, 0, sizeof(ctx->delay_l));
    memset(ctx->delay_r, 0, sizeof(ctx->delay_r));
    ctx->delay_write = 0u;
    memset(ctx->spec_ring, 0, sizeof(ctx->spec_ring));
    ctx->spec_write = 0u;
    ctx->frames_since_spec = 0u;
    ctx->rms_db = -60.0f;
    ctx->peak_db = -60.0f;
    ctx->limiter_gr_db = 0.0f;
    for (uint32_t i = 0; i < DRI_LUME_SPECTRUM_BINS; ++i) {
        ctx->spectrum_db[i] = -60.0f;
    }
}

int32_t dri_lume_step(dri_lume_ctx_t *ctx, uint8_t signal, uint64_t tsc) {
    if (ctx == NULL) return -1;
    uint8_t cur = ctx->state;
    uint8_t nxt = cur;

    if (signal == (uint8_t)DRI_LUME_SIG_PREEMPT) {
        dri_lume_preempt(ctx, tsc);
        return (int32_t)ctx->state;
    }
    if (signal == (uint8_t)DRI_LUME_SIG_ERROR) {
        ctx->pre_state = cur;
        ctx->state = (uint8_t)DRI_LUME_S0_IDLE;
        ctx->last_signal = signal;
        ctx->tick++;
        ctx->last_tsc = tsc ? tsc : dri_rdtsc_now();
        return (int32_t)ctx->state;
    }

    switch ((dri_lume_state_t)cur) {
        case DRI_LUME_S0_IDLE:
            if (signal == (uint8_t)DRI_LUME_SIG_DICTATE_START) {
                nxt = (uint8_t)DRI_LUME_S1_LISTEN;
            } else if (signal == (uint8_t)DRI_LUME_SIG_SPEAK_REQ) {
                nxt = (uint8_t)DRI_LUME_S2_SYNTH;
                ctx->generation++;
            } else if (signal == (uint8_t)DRI_LUME_SIG_INIT) {
                nxt = (uint8_t)DRI_LUME_S0_IDLE;
            } else {
                return -2;
            }
            break;

        case DRI_LUME_S1_LISTEN:
            if (signal == (uint8_t)DRI_LUME_SIG_TRANSCRIPT_READY ||
                signal == (uint8_t)DRI_LUME_SIG_DEAD_MIC_VETO) {
                nxt = (uint8_t)DRI_LUME_S0_IDLE;
            } else {
                return -2;
            }
            break;

        case DRI_LUME_S2_SYNTH:
            if (signal == (uint8_t)DRI_LUME_SIG_FIRST_CHUNK_READY) {
                nxt = (uint8_t)DRI_LUME_S3_SPEAK;
            } else if (signal == (uint8_t)DRI_LUME_SIG_QUEUE_DRAINED) {
                nxt = (uint8_t)DRI_LUME_S0_IDLE;
            } else {
                return -2;
            }
            break;

        case DRI_LUME_S3_SPEAK:
            if (signal == (uint8_t)DRI_LUME_SIG_PAUSE) {
                nxt = (uint8_t)DRI_LUME_S4_PAUSED;
            } else if (signal == (uint8_t)DRI_LUME_SIG_QUEUE_DRAINED) {
                nxt = (uint8_t)DRI_LUME_S0_IDLE;
            } else if (signal == (uint8_t)DRI_LUME_SIG_SPEAK_REQ) {
                /* Direct seamless preemption into a new speech request */
                ctx->generation++;
                nxt = (uint8_t)DRI_LUME_S2_SYNTH;
            } else {
                return -2;
            }
            break;

        case DRI_LUME_S4_PAUSED:
            if (signal == (uint8_t)DRI_LUME_SIG_RESUME) {
                nxt = (uint8_t)DRI_LUME_S3_SPEAK;
            } else if (signal == (uint8_t)DRI_LUME_SIG_QUEUE_DRAINED) {
                nxt = (uint8_t)DRI_LUME_S0_IDLE;
            } else {
                return -2;
            }
            break;

        default:
            nxt = (uint8_t)DRI_LUME_S0_IDLE;
            break;
    }

    ctx->pre_state = cur;
    ctx->state = nxt;
    ctx->last_signal = signal;
    ctx->tick++;
    ctx->last_tsc = tsc ? tsc : dri_rdtsc_now();
    return (int32_t)ctx->state;
}

uint32_t dri_lume_preempt(dri_lume_ctx_t *ctx, uint64_t tsc) {
    if (ctx == NULL) return 0u;
    ctx->pre_state = ctx->state;
    ctx->state = (uint8_t)DRI_LUME_S0_IDLE;
    ctx->last_signal = (uint8_t)DRI_LUME_SIG_PREEMPT;
    ctx->tick++;
    ctx->generation++;
    ctx->preempt_count++;
    ctx->last_tsc = tsc ? tsc : dri_rdtsc_now();
    return ctx->generation;
}

const char *dri_lume_state_name(uint8_t state) {
    switch ((dri_lume_state_t)state) {
        case DRI_LUME_S0_IDLE:   return "S0_IDLE";
        case DRI_LUME_S1_LISTEN: return "S1_LISTEN";
        case DRI_LUME_S2_SYNTH:  return "S2_SYNTH";
        case DRI_LUME_S3_SPEAK:  return "S3_SPEAK";
        case DRI_LUME_S4_PAUSED: return "S4_PAUSED";
        default:                 return "UNKNOWN";
    }
}

void dri_lume_set_eq(dri_lume_ctx_t *ctx, const float gains_db[DRI_LUME_EQ_BANDS]) {
    if (ctx == NULL || gains_db == NULL) return;
    for (uint32_t i = 0; i < DRI_LUME_EQ_BANDS; ++i) {
        float g = is_finite_f(gains_db[i]) ? clamp_f(gains_db[i], -12.0f, 12.0f) : 0.0f;
        ctx->target_eq_db[i] = g;
    }
}

void dri_lume_apply_eq_curve(dri_lume_ctx_t *ctx, uint8_t curve_id) {
    if (ctx == NULL) return;
    uint8_t idx = (curve_id < (uint8_t)DRI_LUME_CURVE_COUNT) ? curve_id : 0u;
    dri_lume_set_eq(ctx, kEqCurves[idx]);
}

void dri_lume_set_fx(dri_lume_ctx_t *ctx, uint8_t fx_id) {
    if (ctx == NULL) return;
    uint8_t clamped = (fx_id < (uint8_t)DRI_LUME_FX_COUNT) ? fx_id : (uint8_t)DRI_LUME_FX_FLAT;
    if (ctx->fx_id != clamped) {
        ctx->fx_id = clamped;
        configure_fx_filters(ctx);
        biquad_reset(&ctx->fx_hp);
        biquad_reset(&ctx->fx_lp);
    }
}

void dri_lume_set_volume_pct(dri_lume_ctx_t *ctx, float volume_pct) {
    if (ctx == NULL) return;
    ctx->volume_pct = is_finite_f(volume_pct) ? clamp_f(volume_pct, -80.0f, 60.0f) : 0.0f;
}

void dri_lume_set_spatial_3d(dri_lume_ctx_t *ctx, uint8_t enabled) {
    if (ctx == NULL) return;
    ctx->spatial_3d = enabled ? 1u : 0u;
}

void dri_lume_set_limiter(dri_lume_ctx_t *ctx, uint8_t enabled) {
    if (ctx == NULL) return;
    ctx->limiter_enabled = enabled ? 1u : 0u;
}

void dri_lume_set_auto_level(dri_lume_ctx_t *ctx, uint8_t enabled) {
    if (ctx == NULL) return;
    ctx->auto_level_enabled = enabled ? 1u : 0u;
    if (!ctx->auto_level_enabled) {
        ctx->auto_level_gain = 1.0f;
    }
}

void dri_lume_set_bypass(dri_lume_ctx_t *ctx, uint8_t bypass) {
    if (ctx == NULL) return;
    ctx->bypass_dsp = bypass ? 1u : 0u;
}

int32_t dri_lume_process_stereo(dri_lume_ctx_t *ctx, float *interleaved_lr, size_t num_frames) {
    if (ctx == NULL || interleaved_lr == NULL) return -1;
    if (num_frames == 0u) return 0;

    double sr = (double)(ctx->sample_rate > 0 ? ctx->sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT);
    float target_gain = 1.0f + (ctx->volume_pct / 100.0f);
    if (target_gain < 0.05f) target_gain = 0.05f;
    if (target_gain > 2.2f) target_gain = 2.2f;

    /* Per-FX compressor & spatial parameters (matches Lume voice_profiles.json) */
    double comp_thresh = 0.14;  /* ~ -17 dBFS */
    double comp_ratio = 2.0;
    double comp_makeup = 1.12;
    uint32_t tap1_frames = 0u;
    uint32_t tap2_frames = 0u;
    float tap1_wet = 0.0f;
    float tap2_wet = 0.0f;
    float mod_depth_frames = 0.0f;
    double mod_rate_hz = 0.0;

    switch ((dri_lume_fx_t)ctx->fx_id) {
        case DRI_LUME_FX_ZOE_3D_MASTER:
            comp_thresh = 0.125; comp_ratio = 1.8; comp_makeup = 1.15;
            break;
        case DRI_LUME_FX_ZOE_VELVET:
            comp_thresh = 0.125; comp_ratio = 2.2; comp_makeup = 1.22;
            tap1_frames = (uint32_t)(sr * 0.018); tap1_wet = 0.08f;
            break;
        case DRI_LUME_FX_PODCAST_PRO:
            comp_thresh = 0.100; comp_ratio = 3.2; comp_makeup = 1.38;
            break;
        case DRI_LUME_FX_FIRESIDE:
            comp_thresh = 0.125; comp_ratio = 2.0; comp_makeup = 1.16;
            tap1_frames = (uint32_t)(sr * 0.022); tap1_wet = 0.10f;
            break;
        case DRI_LUME_FX_CATHEDRAL:
            comp_thresh = 0.125; comp_ratio = 2.0; comp_makeup = 1.18;
            tap1_frames = (uint32_t)(sr * 0.045); tap1_wet = 0.26f;
            tap2_frames = (uint32_t)(sr * 0.090); tap2_wet = 0.17f;
            break;
        case DRI_LUME_FX_VINTAGE_RADIO:
            comp_thresh = 0.080; comp_ratio = 4.0; comp_makeup = 1.45;
            break;
        case DRI_LUME_FX_CYBER_HOLO:
            comp_thresh = 0.130; comp_ratio = 2.1; comp_makeup = 1.16;
            tap1_frames = (uint32_t)(sr * 0.016); tap1_wet = 0.14f;
            mod_depth_frames = (float)(sr * 0.0022); mod_rate_hz = 0.70;
            break;
        case DRI_LUME_FX_WHISPER_ASMR:
            comp_thresh = 0.065; comp_ratio = 3.5; comp_makeup = 1.35;
            tap1_frames = (uint32_t)(sr * 0.012); tap1_wet = 0.06f;
            break;
        case DRI_LUME_FX_VINYL_LOFI:
            comp_thresh = 0.112; comp_ratio = 2.5; comp_makeup = 1.22;
            tap1_frames = (uint32_t)(sr * 0.014); tap1_wet = 0.07f;
            break;
        case DRI_LUME_FX_STAGE_CHORUS:
            comp_thresh = 0.125; comp_ratio = 2.0; comp_makeup = 1.16;
            tap1_frames = (uint32_t)(sr * 0.028); tap1_wet = 0.14f;
            mod_depth_frames = (float)(sr * 0.0035); mod_rate_hz = 0.45;
            break;
        case DRI_LUME_FX_FLAT:
        default:
            comp_thresh = 0.250; comp_ratio = 1.25; comp_makeup = 1.00;
            break;
    }

    if (tap1_frames >= DRI_LUME_DELAY_CAP - 16u) tap1_frames = DRI_LUME_DELAY_CAP - 16u;
    if (tap2_frames >= DRI_LUME_DELAY_CAP - 16u) tap2_frames = DRI_LUME_DELAY_CAP - 16u;

    const uint32_t itd_frames = (ctx->spatial_3d && sr >= 16000.0) ? (uint32_t)(sr * 0.00026) : 0u;
    static double s_env_sr = 0.0;
    static double s_atk_coeff = 0.0;
    static double s_rel_coeff = 0.0;
    if (s_env_sr != sr) {
        s_atk_coeff = exp(-1.0 / (sr * 0.012));
        s_rel_coeff = exp(-1.0 / (sr * 0.130));
        s_env_sr = sr;
    }
    const double atk_coeff = s_atk_coeff;
    const double rel_coeff = s_rel_coeff;
    const double lfo_inc = (mod_rate_hz > 0.0) ? (2.0 * M_PI * mod_rate_hz / sr) : 0.0;
    const double lfo_cos_inc = (lfo_inc > 0.0) ? cos(lfo_inc) : 1.0;
    const double lfo_sin_inc = (lfo_inc > 0.0) ? sin(lfo_inc) : 0.0;
    const double comp_exp = (1.0 / comp_ratio) - 1.0;

    double sum_sq = 0.0;
    float max_abs = 0.0f;
    double min_gr_lin = 1.0;

    size_t pos = 0u;
    while (pos < num_frames) {
        size_t chunk = num_frames - pos;
        if (chunk > 256u) chunk = 256u;

        uint8_t eq_active_mask = 0u;
        if (!ctx->bypass_dsp) {
            refresh_eq_coeffs(ctx, 0);
            for (uint32_t b = 0u; b < DRI_LUME_EQ_BANDS; ++b) {
                if (fabsf(ctx->smoothed_eq_db[b]) >= 1e-3f) {
                    eq_active_mask |= (uint8_t)(1u << b);
                }
            }
        }
        double lfo_s = (mod_depth_frames > 0.0f) ? sin(ctx->lfo_phase) : 0.0;
        double lfo_c = (mod_depth_frames > 0.0f) ? cos(ctx->lfo_phase) : 1.0;

        /* Block-level RMS auto-makeup loudness leveling (-20.0 dBFS target,
         * voiced gate > -48 dBFS so silence/noise floor is never amplified). */
        float block_auto_gain = 1.0f;
        if (!ctx->bypass_dsp && ctx->limiter_enabled && ctx->auto_level_enabled) {
            double blk_sq = 0.0;
            for (size_t i = 0u; i < chunk; ++i) {
                size_t idx = (pos + i) * 2u;
                float sl = is_finite_f(interleaved_lr[idx]) ? interleaved_lr[idx] : 0.0f;
                float sr_s = is_finite_f(interleaved_lr[idx + 1u]) ? interleaved_lr[idx + 1u] : 0.0f;
                double m = 0.5 * ((double)sl + (double)sr_s);
                blk_sq += m * m;
            }
            double blk_rms = sqrt(blk_sq / (double)chunk);
            if (blk_rms > 0.004) { /* voiced activity above -48 dBFS */
                double target_rms = 0.10; /* -20.0 dBFS parity with Kokoro/Zoe */
                float desired = clamp_f((float)(target_rms / blk_rms), 0.75f, 3.50f);
                float alpha = (desired < ctx->auto_level_gain) ? 0.25f : 0.12f;
                ctx->auto_level_gain += alpha * (desired - ctx->auto_level_gain);
            }
            block_auto_gain = ctx->auto_level_gain;
        }

        for (size_t i = 0u; i < chunk; ++i) {
            size_t idx = (pos + i) * 2u;
            float l = interleaved_lr[idx];
            float r = interleaved_lr[idx + 1u];
            if (!is_finite_f(l)) l = 0.0f;
            if (!is_finite_f(r)) r = 0.0f;

            if (!ctx->bypass_dsp) {
                if (block_auto_gain != 1.0f) {
                    l *= block_auto_gain;
                    r *= block_auto_gain;
                }
                /* 1. FX highpass / lowpass shaping */
                if (ctx->use_hp) biquad_process_frame(&ctx->fx_hp, &l, &r);
                if (ctx->use_lp) biquad_process_frame(&ctx->fx_lp, &l, &r);

                /* 2. 5-band parametric peaking EQ (skip flat 0 dB bands) */
                if (eq_active_mask != 0u) {
                    for (uint32_t b = 0u; b < DRI_LUME_EQ_BANDS; ++b) {
                        if (eq_active_mask & (uint8_t)(1u << b)) {
                            biquad_process_frame(&ctx->eq_filters[b], &l, &r);
                        }
                    }
                }

                /* 3. Write clean pre-delay into fixed ring buffer */
                uint32_t w = ctx->delay_write;
                ctx->delay_l[w] = l;
                ctx->delay_r[w] = r;

                /* 4. Optional Zoe 3D Binaural subtle ITD + stereo air width */
                if (itd_frames > 0u) {
                    uint32_t r_itd = (w - itd_frames) & (DRI_LUME_DELAY_CAP - 1u);
                    float mid = 0.5f * (l + r);
                    float side = 0.5f * (l - r);
                    l = mid + 1.12f * side;
                    r = 0.88f * (mid - 1.12f * side) + 0.12f * ctx->delay_r[r_itd];
                }

                /* 5. Room / cathedral / chorus / holo taps (2-mul quadrature phasor LFO) */
                if (tap1_frames > 0u) {
                    uint32_t off1 = tap1_frames;
                    if (mod_depth_frames > 0.0f) {
                        int32_t m = (int32_t)(lfo_s * (double)mod_depth_frames);
                        int32_t cand = (int32_t)off1 + m;
                        if (cand < 8) cand = 8;
                        if (cand >= (int32_t)(DRI_LUME_DELAY_CAP - 4u)) cand = (int32_t)(DRI_LUME_DELAY_CAP - 4u);
                        off1 = (uint32_t)cand;
                        double ns = lfo_s * lfo_cos_inc + lfo_c * lfo_sin_inc;
                        double nc = lfo_c * lfo_cos_inc - lfo_s * lfo_sin_inc;
                        lfo_s = ns;
                        lfo_c = nc;
                        ctx->lfo_phase += lfo_inc;
                        if (ctx->lfo_phase > 2.0 * M_PI) ctx->lfo_phase -= 2.0 * M_PI;
                    }
                    uint32_t r1 = (w - off1) & (DRI_LUME_DELAY_CAP - 1u);
                    /* Cross-coupled L/R taps give lush stereo ambience */
                    l += tap1_wet * ctx->delay_r[r1];
                    r += tap1_wet * ctx->delay_l[r1];
                }
                if (tap2_frames > 0u) {
                    uint32_t r2 = (w - tap2_frames) & (DRI_LUME_DELAY_CAP - 1u);
                    l += tap2_wet * ctx->delay_l[r2];
                    r += tap2_wet * ctx->delay_r[r2];
                }
                ctx->delay_write = (w + 1u) & (DRI_LUME_DELAY_CAP - 1u);

                /* 6. Soft-knee feed-forward vocal leveler / compressor */
                if (ctx->limiter_enabled && comp_ratio > 1.01) {
                    double det = fabs((double)l) > fabs((double)r) ? fabs((double)l) : fabs((double)r);
                    if (det > ctx->comp_env) {
                        ctx->comp_env = atk_coeff * ctx->comp_env + (1.0 - atk_coeff) * det;
                    } else {
                        ctx->comp_env = rel_coeff * ctx->comp_env + (1.0 - rel_coeff) * det;
                    }
                    double g = comp_makeup;
                    if (ctx->comp_env > comp_thresh) {
                        double over = ctx->comp_env / comp_thresh;
                        double red = pow(over, comp_exp);
                        g *= red;
                        if (red < min_gr_lin) min_gr_lin = red;
                    }
                    l = (float)((double)l * g);
                    r = (float)((double)r * g);
                }
            }

            /* 7. Smoothed master volume gain */
            ctx->smoothed_gain += 0.004f * (target_gain - ctx->smoothed_gain);
            l *= ctx->smoothed_gain;
            r *= ctx->smoothed_gain;

            /* 8. Ear-safe soft-clip + strict <= -1.0 dBFS hard peak ceiling */
            if (ctx->limiter_enabled) {
                float pre_pk = fabsf(l) > fabsf(r) ? fabsf(l) : fabsf(r);
                if (pre_pk > DRI_LUME_PEAK_CEILING) {
                    float scale = DRI_LUME_PEAK_CEILING / pre_pk;
                    if ((double)scale < min_gr_lin) min_gr_lin = (double)scale;
                    l *= scale;
                    r *= scale;
                }
            } else {
                l = clamp_f(l, -1.0f, 1.0f);
                r = clamp_f(r, -1.0f, 1.0f);
            }

            interleaved_lr[idx] = l;
            interleaved_lr[idx + 1u] = r;

            /* 9. Update meters & 512-sample mono spectrum ring */
            float mono = 0.5f * (l + r);
            ctx->spec_ring[ctx->spec_write] = mono;
            ctx->spec_write = (ctx->spec_write + 1u) & (DRI_LUME_SPEC_WIN - 1u);
            ctx->frames_since_spec++;

            sum_sq += (double)mono * (double)mono;
            float pk = fabsf(l) > fabsf(r) ? fabsf(l) : fabsf(r);
            if (pk > max_abs) max_abs = pk;
        }
        pos += chunk;
    }

    ctx->frames_processed += (uint64_t)num_frames;
    double rms = sqrt(sum_sq / (double)num_frames);
    ctx->rms_db = (rms > 1e-6) ? (float)clamp_d(20.0 * log10(rms), -60.0, 0.0) : -60.0f;
    ctx->peak_db = (max_abs > 1e-6f) ? (float)clamp_d(20.0 * log10((double)max_abs), -60.0, 0.0) : -60.0f;
    ctx->limiter_gr_db = (min_gr_lin < 0.999999)
        ? (float)(20.0 * log10(min_gr_lin > 1e-6 ? min_gr_lin : 1e-6))
        : 0.0f;

    if (ctx->frames_since_spec >= 256u) {
        update_spectrum_goertzel(ctx);
        ctx->frames_since_spec = 0u;
    }
    return 0;
}

int32_t dri_lume_eq_response_db(const dri_lume_ctx_t *ctx, const float *freqs_hz,
                                size_t n_freqs, float *out_db) {
    if (ctx == NULL || freqs_hz == NULL || out_db == NULL) return -1;
    double sr = (double)(ctx->sample_rate > 0 ? ctx->sample_rate : DRI_LUME_SAMPLE_RATE_DEFAULT);

    /* Compute exact target biquad coefficients without mutating ctx */
    dri_lume_biquad_coeffs_t coeffs[DRI_LUME_EQ_BANDS];
    for (uint32_t b = 0u; b < DRI_LUME_EQ_BANDS; ++b) {
        coeffs[b] = make_peaking_eq(kEqFreqHz[b], kEqQ[b], (double)ctx->target_eq_db[b], sr);
    }

    for (size_t i = 0u; i < n_freqs; ++i) {
        double f = clamp_d((double)freqs_hz[i], 20.0, sr * 0.48);
        double w = 2.0 * M_PI * f / sr;
        double cw = cos(w);
        double sw = sin(w);
        double c2w = cos(2.0 * w);
        double s2w = sin(2.0 * w);

        double total_db = 0.0;
        if (!ctx->bypass_dsp) {
            for (uint32_t b = 0u; b < DRI_LUME_EQ_BANDS; ++b) {
                const dri_lume_biquad_coeffs_t *c = &coeffs[b];
                double nr = c->b0 + c->b1 * cw + c->b2 * c2w;
                double ni = -(c->b1 * sw + c->b2 * s2w);
                double dr = 1.0 + c->a1 * cw + c->a2 * c2w;
                double di = -(c->a1 * sw + c->a2 * s2w);
                double num2 = nr * nr + ni * ni;
                double den2 = dr * dr + di * di;
                if (den2 > 1e-18 && num2 > 1e-18) {
                    total_db += 10.0 * log10(num2 / den2);
                }
            }
        }
        out_db[i] = (float)clamp_d(total_db, -18.0, 18.0);
    }
    return 0;
}

uint32_t dri_lume_config_crc32c(const dri_lume_ctx_t *ctx) {
    if (ctx == NULL) return 0u;
    struct {
        int32_t sample_rate;
        uint8_t fx_id;
        uint8_t spatial_3d;
        uint8_t limiter_enabled;
        uint8_t bypass_dsp;
        int32_t eq_milli_db[DRI_LUME_EQ_BANDS];
        int32_t vol_milli_pct;
    } snap;
    memset(&snap, 0, sizeof(snap));
    snap.sample_rate = ctx->sample_rate;
    snap.fx_id = ctx->fx_id;
    snap.spatial_3d = ctx->spatial_3d;
    snap.limiter_enabled = ctx->limiter_enabled;
    snap.bypass_dsp = ctx->bypass_dsp;
    for (uint32_t i = 0u; i < DRI_LUME_EQ_BANDS; ++i) {
        snap.eq_milli_db[i] = (int32_t)lrintf(ctx->target_eq_db[i] * 1000.0f);
    }
    snap.vol_milli_pct = (int32_t)lrintf(ctx->volume_pct * 1000.0f);
    return dri_crc32c_hw(&snap, sizeof(snap), 0u);
}

void dri_lume_get_telemetry(const dri_lume_ctx_t *ctx, dri_lume_telemetry_t *out) {
    if (ctx == NULL || out == NULL) return;
    memset(out, 0, sizeof(*out));
    out->rms_db = ctx->rms_db;
    out->peak_db = ctx->peak_db;
    out->limiter_gr_db = ctx->limiter_gr_db;
    memcpy(out->spectrum_db, ctx->spectrum_db, sizeof(out->spectrum_db));
    out->state = ctx->state;
    out->pre_state = ctx->pre_state;
    out->fx_id = ctx->fx_id;
    out->spatial_3d = ctx->spatial_3d;
    out->limiter_enabled = ctx->limiter_enabled;
    out->bypass_dsp = ctx->bypass_dsp;
    out->generation = ctx->generation;
    out->preempt_count = ctx->preempt_count;
    out->tick = ctx->tick;
    out->config_crc32c = dri_lume_config_crc32c(ctx);
    out->frames_processed = ctx->frames_processed;
}

int32_t dri_lume_eval_audio_vpin(dri_lume_ctx_t *ctx, const int16_t *pcm,
                                 size_t n_samples, dri_lume_vpin_out_t *out) {
    if (out == NULL) return -1;
    memset(out, 0, sizeof(*out));
    if (pcm == NULL || n_samples == 0u) {
        out->vpin_dead_score_permille = 1000u;
        out->dead_mic_veto = 1u;
        if (ctx != NULL) ctx->dead_mic_veto_count++;
        return 0;
    }

    uint64_t sum_sq = 0u;
    uint64_t sum_diff = 0u;
    uint32_t peak = 0u;
    int32_t prev = (int32_t)pcm[0];

    for (size_t i = 0u; i < n_samples; ++i) {
        int32_t s = (int32_t)pcm[i];
        uint32_t a = (s < 0) ? (uint32_t)(-s) : (uint32_t)s;
        if (a > peak) peak = a;
        sum_sq += (uint64_t)a * (uint64_t)a;
        if (i > 0u) {
            int32_t d = s - prev;
            sum_diff += (uint64_t)((d < 0) ? -d : d);
        }
        prev = s;
    }

    uint32_t rms = isqrt64_local(sum_sq / (uint64_t)n_samples);
    uint32_t mad = (n_samples > 1u) ? (uint32_t)(sum_diff / (uint64_t)(n_samples - 1u)) : 0u;

    out->rms_q15 = (uint16_t)(rms > 32768u ? 32768u : rms);
    out->peak_abs = (uint16_t)(peak > 32768u ? 32768u : peak);
    out->mean_abs_diff = (uint16_t)(mad > 32768u ? 32768u : mad);

    /* Dead-mic veto: silence (rms < 36) OR flat DC offset (mad < 8) */
    uint32_t score = 0u;
    if (rms < 36u || mad < 8u || peak < 80u) {
        score = 1000u;
        out->dead_mic_veto = 1u;
        if (ctx != NULL) ctx->dead_mic_veto_count++;
    } else if (rms < 120u) {
        score = 500u;
        out->dead_mic_veto = 0u;
    } else {
        score = 0u;
        out->dead_mic_veto = 0u;
    }
    out->vpin_dead_score_permille = (uint16_t)score;
    return 0;
}

int32_t dri_lume_get_curve_gains(uint8_t curve_id, float out_gains_db[DRI_LUME_EQ_BANDS]) {
    if (out_gains_db == NULL || curve_id >= (uint8_t)DRI_LUME_CURVE_COUNT) {
        return -1;
    }
    memcpy(out_gains_db, kEqCurves[curve_id], sizeof(float) * DRI_LUME_EQ_BANDS);
    return 0;
}
