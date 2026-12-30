#ifndef DRI_LCB_ACOUSTIC_H
#define DRI_LCB_ACOUSTIC_H

/*
 * Layer 5: Zero-Heap Freestanding C99 Air-Gapped Acoustic BFSK Wire Modem
 * Modulates 16-bit DC-balanced (popcount==4) LCB 8b/6b metacognitive frames
 * onto 1200 Hz (space=0) / 2200 Hz (mark=1) audio tones at 44,100 Hz (300 bps,
 * 147 samples/bit, 24 bits/frame = 3,528 samples = 80.0 ms) and demodulates
 * via quadrature I/Q matched filter directly into dri_lcb_fsm_step().
 *
 * Invariants:
 *   - 0 B dynamic heap, 0 libc / 0 libm calls (nm -u == 0)
 *   - Deterministic Q15 sine/cosine LUT (256-entry)
 *   - Any acoustic single-bit error breaks popcount==4 -> immediate FAIL_CLOSED
 */

#include "dri_lcb_8b6b.h"
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define DRI_LCB_ACOUSTIC_SAMPLE_RATE     44100u
#define DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT 147u   /* 44100 / 300 = 147 exact */
#define DRI_LCB_ACOUSTIC_PREAMBLE_BYTE   0xA5u
#define DRI_LCB_ACOUSTIC_FRAME_BITS      24u    /* 8-bit preamble + b0 + b1 */
#define DRI_LCB_ACOUSTIC_FRAME_SAMPLES   (DRI_LCB_ACOUSTIC_FRAME_BITS * DRI_LCB_ACOUSTIC_SAMPLES_PER_BIT)
#define DRI_LCB_ACOUSTIC_FREQ_SPACE_HZ   1200u
#define DRI_LCB_ACOUSTIC_FREQ_MARK_HZ    2200u

/* True Bell 202 1200-baud AFSK Burst Mode (48,000 Hz -> exact 40 samples/bit).
 * Standard Bell 202 polarity: 1200 Hz = mark (1), 2200 Hz = space (0).
 * 24 bits/frame (8-bit 0xA5 preamble + b0 + b1) = 960 samples = 20.0 ms exact. */
#define DRI_LCB_BELL202_SAMPLE_RATE      48000u
#define DRI_LCB_BELL202_BAUD             1200u
#define DRI_LCB_BELL202_SAMPLES_PER_BIT  40u    /* 48000 / 1200 = 40 exact */
#define DRI_LCB_BELL202_FRAME_BITS       24u    /* 8-bit 0xA5 preamble + b0 + b1 */
#define DRI_LCB_BELL202_FRAME_SAMPLES    (DRI_LCB_BELL202_FRAME_BITS * DRI_LCB_BELL202_SAMPLES_PER_BIT)
#define DRI_LCB_BELL202_FREQ_MARK_HZ     1200u  /* logic 1 (Bell 202 mark) */
#define DRI_LCB_BELL202_FREQ_SPACE_HZ    2200u  /* logic 0 (Bell 202 space) */

typedef struct {
    uint8_t  preamble_rx;
    uint8_t  preamble_ok;
    uint8_t  rx_b0;
    uint8_t  rx_b1;
    uint32_t min_bit_margin_permille;
    uint32_t mean_bit_margin_permille;
    dri_lcb_step_out_t gate_out;
} dri_lcb_acoustic_rx_t;

/* Modulate one 16-bit LCB 8b/6b frame into 3,528 int16 PCM samples. Returns samples written. */
size_t dri_lcb_acoustic_modulate_frame(
    uint8_t b0,
    uint8_t b1,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
);

/* Demodulate 3,528 int16 PCM samples and step the Halbwachs LCB policy FSM. Returns 0 on sync lock, -1 on no sync. */
int32_t dri_lcb_acoustic_demodulate_and_gate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    dri_lcb_acoustic_rx_t *out
);

/* Gap 1: Sliding-window 0xA5 preamble synchronizer for arbitrary open-air / PipeWire latency offsets.
 * Scans [0 .. n_samples - FRAME_SAMPLES] coarse-to-fine, locks peak preamble offset, and runs FSM. */
int32_t dri_lcb_acoustic_sync_and_demodulate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    size_t *out_offset,
    dri_lcb_acoustic_rx_t *out
);

/* Bell 202 1200-baud AFSK: modulate one 16-bit LCB frame into 960 int16 PCM samples (20.0 ms @ 48 kHz). */
size_t dri_lcb_bell202_modulate_frame(
    uint8_t b0,
    uint8_t b1,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
);

/* Bell 202 1200-baud continuous-phase burst: lead 1200 Hz carrier mark bits + n_frames LCB frames
 * + trailing 1200 Hz carrier mark bits with click-free 8-sample linear edge taper. */
size_t dri_lcb_bell202_modulate_burst(
    const uint8_t *b0_arr,
    const uint8_t *b1_arr,
    size_t n_frames,
    uint32_t lead_mark_bits,
    uint32_t tail_mark_bits,
    int16_t amplitude_q15,
    int16_t *pcm_out,
    size_t max_samples
);

/* Bell 202 1200-baud AFSK: demodulate 960 int16 PCM samples (48 kHz) and step the Halbwachs LCB FSM. */
int32_t dri_lcb_bell202_demodulate_and_gate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    dri_lcb_acoustic_rx_t *out
);

/* Bell 202 1200-baud AFSK: arbitrary-offset sliding-window 0xA5 synchronizer + FSM gate (48 kHz). */
int32_t dri_lcb_bell202_sync_and_demodulate(
    const int16_t *pcm_in,
    size_t n_samples,
    dri_lcb_fsm_t *fsm,
    size_t *out_offset,
    dri_lcb_acoustic_rx_t *out
);

#ifdef __cplusplus
}
#endif

#endif /* DRI_LCB_ACOUSTIC_H */
