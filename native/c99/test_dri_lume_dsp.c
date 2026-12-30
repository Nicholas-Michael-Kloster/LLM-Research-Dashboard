#include "dri_lume_dsp.h"

#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static void test_automaton_and_preempt(void) {
    dri_lume_ctx_t ctx;
    dri_lume_init(&ctx, 44100);
    assert(ctx.state == DRI_LUME_S0_IDLE);
    assert(ctx.pre_state == DRI_LUME_S0_IDLE);
    assert(ctx.generation == 0u);

    /* Dictation cycle */
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_DICTATE_START, 100u) == DRI_LUME_S1_LISTEN);
    assert(ctx.pre_state == DRI_LUME_S0_IDLE);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_TRANSCRIPT_READY, 200u) == DRI_LUME_S0_IDLE);
    assert(ctx.pre_state == DRI_LUME_S1_LISTEN);

    /* Speak -> Pause -> Resume -> Preempt */
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_SPEAK_REQ, 300u) == DRI_LUME_S2_SYNTH);
    assert(ctx.generation == 1u);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_FIRST_CHUNK_READY, 400u) == DRI_LUME_S3_SPEAK);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_PAUSE, 500u) == DRI_LUME_S4_PAUSED);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_RESUME, 600u) == DRI_LUME_S3_SPEAK);

    uint32_t g = dri_lume_preempt(&ctx, 700u);
    assert(g == 2u);
    assert(ctx.state == DRI_LUME_S0_IDLE);
    assert(ctx.pre_state == DRI_LUME_S3_SPEAK);
    assert(ctx.preempt_count == 1u);

    /* O(1) PREEMPT works from S1_LISTEN, S2_SYNTH, and S4_PAUSED */
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_DICTATE_START, 800u) == DRI_LUME_S1_LISTEN);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_PREEMPT, 810u) == DRI_LUME_S0_IDLE);
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_SPEAK_REQ, 820u) == DRI_LUME_S2_SYNTH);
    assert(dri_lume_preempt(&ctx, 830u) > g);
    assert(ctx.state == DRI_LUME_S0_IDLE);

    /* Invalid transition returns -2 and preserves state */
    assert(dri_lume_step(&ctx, DRI_LUME_SIG_RESUME, 900u) == -2);
    assert(ctx.state == DRI_LUME_S0_IDLE);
}

static void test_all_11_fx_stability_and_limiter(void) {
    dri_lume_ctx_t ctx;
    dri_lume_init(&ctx, 44100);

    float buf[2048 * 2];
    for (uint8_t fx = 0u; fx < (uint8_t)DRI_LUME_FX_COUNT; ++fx) {
        dri_lume_reset_audio_state(&ctx);
        dri_lume_set_fx(&ctx, fx);
        dri_lume_set_limiter(&ctx, 1u);
        dri_lume_set_volume_pct(&ctx, 35.0f);  /* deliberately hot to verify hard ceiling */

        for (size_t i = 0u; i < 2048u; ++i) {
            float t = (float)i / 44100.0f;
            /* Rich multi-tone speech-like test signal with hot peak */
            float s = 0.75f * sinf(2.0f * (float)M_PI * 220.0f * t)
                    + 0.45f * sinf(2.0f * (float)M_PI * 1200.0f * t)
                    + 0.30f * sinf(2.0f * (float)M_PI * 3200.0f * t);
            buf[2u * i] = s;
            buf[2u * i + 1u] = s * 0.95f;
        }

        assert(dri_lume_process_stereo(&ctx, buf, 2048u) == 0);
        for (size_t i = 0u; i < 4096u; ++i) {
            assert(isfinite(buf[i]));
            assert(fabsf(buf[i]) <= DRI_LUME_PEAK_CEILING + 1e-4f);
        }

        dri_lume_telemetry_t tel;
        dri_lume_get_telemetry(&ctx, &tel);
        assert(tel.peak_db <= -0.95f);
        assert(tel.rms_db > -30.0f);
        assert(tel.config_crc32c != 0u);
    }
}

static void test_eq_curve_response_and_spectrum(void) {
    dri_lume_ctx_t ctx;
    dri_lume_init(&ctx, 44100);

    float gains[DRI_LUME_EQ_BANDS] = {0.0f, 0.0f, 0.0f, 6.0f, 0.0f};
    dri_lume_set_eq(&ctx, gains);

    float freqs[3] = {120.0f, 3200.0f, 9000.0f};
    float resp[3] = {0.0f, 0.0f, 0.0f};
    assert(dri_lume_eq_response_db(&ctx, freqs, 3u, resp) == 0);
    assert(fabsf(resp[1] - 6.0f) < 0.25f);
    assert(fabsf(resp[0]) < 0.35f);

    /* Spectrum peak should land near 1 kHz bin for pure 1 kHz sine */
    dri_lume_apply_eq_curve(&ctx, DRI_LUME_CURVE_FLAT);
    dri_lume_set_fx(&ctx, DRI_LUME_FX_FLAT);
    dri_lume_set_spatial_3d(&ctx, 0u);
    float tone[1024 * 2];
    for (size_t i = 0u; i < 1024u; ++i) {
        float s = 0.5f * sinf(2.0f * (float)M_PI * 1108.0f * ((float)i / 44100.0f));
        tone[2u * i] = s;
        tone[2u * i + 1u] = s;
    }
    assert(dri_lume_process_stereo(&ctx, tone, 1024u) == 0);
    dri_lume_telemetry_t tel;
    dri_lume_get_telemetry(&ctx, &tel);
    /* Bin 16 is centered at 1108.0 Hz */
    assert(tel.spectrum_db[16] > tel.spectrum_db[0] + 15.0f);
    assert(tel.spectrum_db[16] > tel.spectrum_db[31] + 15.0f);
}

static void test_audio_vpin_dead_mic(void) {
    dri_lume_ctx_t ctx;
    dri_lume_init(&ctx, 44100);

    int16_t silent[1024];
    memset(silent, 0, sizeof(silent));
    dri_lume_vpin_out_t out;
    assert(dri_lume_eval_audio_vpin(&ctx, silent, 1024u, &out) == 0);
    assert(out.dead_mic_veto == 1u);
    assert(out.vpin_dead_score_permille == 1000u);

    /* Flat DC offset must also be vetoed */
    int16_t dc[1024];
    for (size_t i = 0u; i < 1024u; ++i) dc[i] = 2400;
    assert(dri_lume_eval_audio_vpin(&ctx, dc, 1024u, &out) == 0);
    assert(out.dead_mic_veto == 1u);

    /* Real speech-level sine passes cleanly */
    int16_t speech[1024];
    for (size_t i = 0u; i < 1024u; ++i) {
        speech[i] = (int16_t)(6000.0 * sin(2.0 * M_PI * 440.0 * ((double)i / 16000.0)));
    }
    assert(dri_lume_eval_audio_vpin(&ctx, speech, 1024u, &out) == 0);
    assert(out.dead_mic_veto == 0u);
    assert(out.rms_q15 > 3500u);
}

static void test_auto_level_loudness_parity(void) {
    dri_lume_ctx_t ctx;
    dri_lume_init(&ctx, 44100);
    dri_lume_set_fx(&ctx, (uint8_t)DRI_LUME_FX_FLAT);
    dri_lume_apply_eq_curve(&ctx, (uint8_t)DRI_LUME_CURVE_FLAT);
    dri_lume_set_spatial_3d(&ctx, 0u);
    dri_lume_set_limiter(&ctx, 1u);
    dri_lume_set_auto_level(&ctx, 1u);

    /* Simulate quiet Kyutai Pocket Marius (~ -31 dBFS RMS) -> must lift near -20 dBFS */
    float buf[4096 * 2];
    for (size_t b = 0; b < 6; ++b) {
        for (size_t i = 0; i < 4096; ++i) {
            float s = 0.04f * sinf(2.0f * 3.14159265f * 440.0f * (float)i / 44100.0f);
            buf[i * 2] = s;
            buf[i * 2 + 1] = s;
        }
        assert(dri_lume_process_stereo(&ctx, buf, 4096) == 0);
    }
    dri_lume_telemetry_t tel;
    dri_lume_get_telemetry(&ctx, &tel);
    assert(tel.rms_db > -23.0f && tel.rms_db < -16.0f);
    assert(tel.peak_db <= -0.95f);

    /* Silence below -48 dBFS must NOT be boosted */
    dri_lume_reset_audio_state(&ctx);
    for (size_t i = 0; i < 4096; ++i) {
        float s = 0.0005f * sinf(2.0f * 3.14159265f * 440.0f * (float)i / 44100.0f);
        buf[i * 2] = s;
        buf[i * 2 + 1] = s;
    }
    assert(dri_lume_process_stereo(&ctx, buf, 4096) == 0);
    dri_lume_get_telemetry(&ctx, &tel);
    assert(tel.rms_db < -50.0f);
}

int main(void) {
    test_automaton_and_preempt();
    test_all_11_fx_stability_and_limiter();
    test_eq_curve_response_and_spectrum();
    test_audio_vpin_dead_mic();
    test_auto_level_loudness_parity();
    printf("PASS test_dri_lume_dsp (ctx=%zu bytes, 11 FX, 9 EQ curves, auto-leveler, 32-band FFT, Audio VPIN, CRC-32C HW=%d)\n",
           dri_lume_ctx_size(), dri_intel_has_hw_crc32c());
    return 0;
}
