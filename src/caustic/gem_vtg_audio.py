"""GEM-N VTG (Visual Telemetry Graphics) Real-Time Reactive PipeWire Stereo Audio Engine.

Zero-stall procedural stereo synthesizer streamed directly to Linux PipeWire
(`pw-cat --playback --raw --rate 44100 --channels 2 --format s16`) on a dedicated
lightweight daemon thread (~1% CPU, zero OpenGL/GTK frame-loop blocking):

  - Orbital 3D Earth Mode: Lush Aurora Chill Lydian harmonic drone pad (D2/A2/D3/A3/E4)
    modulated continuously by live Quartic Sharpness Phi_4(p), Intel Iris Xe GPU boost,
    and 12-service mesh health.
  - Planetary Flight Deck Mode: Supersonic twin-turbine harmonic engine + stereo
    low-pass alpine slipstream wind dynamically driven by real Mach speed, throttle,
    G-load, AGL altitude, and Halbwachs corridor gate passages.
  - Live VTG Event Chimes:
      * 9-Sister unique musical signatures when locking a Sister Beacon (stereo-panned)
      * Soft 12-service radar sonar pulse (Mint nominal vs Amber/Rose alert)
      * Local AI / Zoe 17-Eq probe lock triad (ANSWER / GATHER_MORE / ABSTAIN)
      * Halbwachs C2 terrain pull-up alert tone & sleek mode-transition sweeps
  - Hard safety ergonomics: smooth fade-in, soft tanh limiter, comfortable default
    master gain (0.28) so playback never clips or startles, instant mute (`M`),
    and deterministic PipeWire teardown on close/unmap.

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from collections import deque
import math
import shutil
import subprocess
import threading
import time
from typing import Any, Mapping

import numpy as np

VTG_AUDIO_CONTRACT: str = "gem-vtg-reactive-audio/v1.0"
SAMPLE_RATE: int = 44100
CHUNK_FRAMES: int = 1024  # ~23.2 ms per stereo frame block

# Distinct D-Lydian / Aurora Chill pitch frequency (Hz) for each of the 9 Zoe Sisters
SISTER_CHIME_HZ: dict[str, float] = {
    "zoe": 587.33,    # D5
    "gemma": 659.25,  # E5
    "tosi": 739.99,   # F#5
    "mono": 880.00,   # A5
    "tetra": 987.77,  # B5
    "eliza": 523.25,  # C5
    "sage": 440.00,   # A4
    "flora": 493.88,  # B4
    "lumen": 1174.66, # D6
}


class _ActiveChime:
    """Single polyphonic decaying stereo chime or telemetry pulse."""

    __slots__ = ("freq_hz", "freq_end_hz", "amp", "decay_s", "pan", "elapsed_s", "duration_s", "phase", "harmonic")

    def __init__(
        self,
        freq_hz: float,
        *,
        freq_end_hz: float | None = None,
        amp: float = 0.22,
        decay_s: float = 0.45,
        duration_s: float = 0.85,
        pan: float = 0.0,
        harmonic: float = 0.28,
    ) -> None:
        self.freq_hz = float(freq_hz)
        self.freq_end_hz = float(freq_end_hz if freq_end_hz is not None else freq_hz)
        self.amp = float(amp)
        self.decay_s = max(0.03, float(decay_s))
        self.duration_s = max(0.05, float(duration_s))
        self.pan = max(-0.85, min(0.85, float(pan)))
        self.elapsed_s = 0.0
        self.phase = 0.0
        self.harmonic = float(harmonic)


class VtgAudioSynthesizer:
    """Pure-NumPy vectorized stereo VTG audio synthesizer (testable headless without PipeWire)."""

    def __init__(self, *, sample_rate: int = SAMPLE_RATE, master_gain: float = 0.28) -> None:
        self.sample_rate = int(sample_rate)
        self._lock = threading.Lock()
        self._muted: bool = False
        self._master_gain: float = max(0.0, min(0.85, float(master_gain)))
        self._t: float = 0.0
        self._fade_env: float = 0.0
        self._voice_duck_target: float = 1.0
        self._voice_duck_env: float = 1.0
        self._mode_blend: float = 0.0  # 0.0=cockpit, 1.0=orbit (smoothly crossfaded)

        # Live reactive telemetry state (written by UI/hub, read lock-free-style under tiny lock)
        self._cam_mode: int = 0
        self._mach: float = 1.15
        self._throttle: float = 0.72
        self._g_load: float = 1.0
        self._agl_km: float = 1.5
        self._roll: float = 0.0
        self._pos_z: float = 0.0
        self._last_gate_idx: int = 0
        self._gate_state: int = 0
        self._phi4: float = 0.91
        self._a_tau: int = 1
        self._gpu_boost: float = 0.50
        self._srv_health: float = 1.0
        self._mars_alt_km: float = 0.0
        self._mars_plasma: float = 0.0
        self._mars_engines: int = 0
        self._cern_dose_msv_day: float = 0.0
        self._solar_warp: float = 0.0
        self._geiger_timer: float = 0.0
        self._turb_intensity: float = 0.0
        self._greyout_level: float = 0.0
        self._bh_lapse: float = 1.0
        self._bh_singularity: float = 0.0
        self._land_nozzle_deg: float = 0.0
        self._beta_c: float = 0.0
        self._hangout_site_idx: int = 0

        # Continuous phase accumulators (zero phase discontinuities between chunks)
        self._eng_phase1: float = 0.0
        self._eng_phase2: float = 0.0
        self._pad_phases = np.zeros(5, dtype=np.float64)
        self._wind_l_state: float = 0.0
        self._wind_r_state: float = 0.0
        self._rng = np.random.default_rng(471985)
        self._chimes: deque[_ActiveChime] = deque(maxlen=18)
        self._radar_timer: float = 0.0
        self._c2_timer: float = 0.0

    @property
    def muted(self) -> bool:
        with self._lock:
            return self._muted

    @property
    def master_gain(self) -> float:
        with self._lock:
            return self._master_gain

    def set_muted(self, muted: bool) -> bool:
        with self._lock:
            self._muted = bool(muted)
            return self._muted

    def toggle_muted(self) -> bool:
        with self._lock:
            self._muted = not self._muted
            return self._muted

    def set_volume(self, gain: float) -> float:
        with self._lock:
            self._master_gain = max(0.0, min(0.85, float(gain)))
            return self._master_gain

    def set_voice_ducking(self, speaking: bool, *, enabled: bool = True) -> float:
        """Smoothly duck ambient synth to 26% while Kokoro neural voice TTS is speaking."""
        with self._lock:
            self._voice_duck_target = 0.26 if (bool(speaking) and bool(enabled)) else 1.0
            return self._voice_duck_target

    @property
    def voice_duck_env(self) -> float:
        with self._lock:
            return self._voice_duck_env

    def update_telemetry(
        self,
        *,
        cam_mode: int | None = None,
        mach: float | None = None,
        throttle: float | None = None,
        g_load: float | None = None,
        agl_km: float | None = None,
        roll: float | None = None,
        pos_z: float | None = None,
        gate_state: int | None = None,
        phi4: float | None = None,
        a_tau: int | None = None,
        gpu_boost: float | None = None,
        srv_health: float | None = None,
        mars_alt_km: float | None = None,
        mars_plasma: float | None = None,
        mars_engines: int | None = None,
        cern_dose_msv_day: float | None = None,
        solar_warp: float | None = None,
        turb_intensity: float | None = None,
        greyout_level: float | None = None,
        bh_lapse: float | None = None,
        bh_singularity: float | None = None,
        land_nozzle_deg: float | None = None,
        beta_c: float | None = None,
        hangout_site_idx: int | None = None,
    ) -> None:
        with self._lock:
            if cam_mode is not None:
                self._cam_mode = int(cam_mode)
            if mach is not None:
                self._mach = max(0.0, min(28.0, float(mach)))
            if throttle is not None:
                self._throttle = max(0.0, min(1.5, float(throttle)))
            if g_load is not None:
                self._g_load = max(0.0, min(12.0, float(g_load)))
            if agl_km is not None:
                self._agl_km = max(0.0, min(400.0, float(agl_km)))
            if roll is not None:
                self._roll = max(-1.6, min(1.6, float(roll)))
            if pos_z is not None:
                pz = float(pos_z)
                g_idx = int(math.floor(pz / 22.0))
                if self._cam_mode in (0, 2, 3) and self._last_gate_idx != 0 and g_idx > self._last_gate_idx:
                    # Subtle Doppler shimmer on Halbwachs telemetry gate pass-through
                    self._chimes.append(
                        _ActiveChime(520.0, freq_end_hz=260.0, amp=0.14, decay_s=0.24, duration_s=0.40, pan=0.0, harmonic=0.20)
                    )
                self._last_gate_idx = g_idx
                self._pos_z = pz
            if gate_state is not None:
                self._gate_state = int(gate_state)
            if phi4 is not None:
                self._phi4 = max(0.0, min(1.0, float(phi4)))
            if a_tau is not None:
                self._a_tau = max(0, int(a_tau))
            if gpu_boost is not None:
                self._gpu_boost = max(0.0, min(1.0, float(gpu_boost)))
            if srv_health is not None:
                self._srv_health = max(0.0, min(1.0, float(srv_health)))
            if mars_alt_km is not None:
                self._mars_alt_km = max(0.0, float(mars_alt_km))
            if mars_plasma is not None:
                self._mars_plasma = max(0.0, min(1.0, float(mars_plasma)))
            if mars_engines is not None:
                self._mars_engines = max(0, int(mars_engines))
            if cern_dose_msv_day is not None:
                self._cern_dose_msv_day = max(0.0, float(cern_dose_msv_day))
            if solar_warp is not None:
                self._solar_warp = max(0.0, min(1.0, float(solar_warp)))
            if turb_intensity is not None:
                self._turb_intensity = max(0.0, min(1.0, float(turb_intensity)))
            if greyout_level is not None:
                self._greyout_level = max(0.0, min(1.0, float(greyout_level)))
            if bh_lapse is not None:
                self._bh_lapse = max(0.0, min(1.0, float(bh_lapse)))
            if bh_singularity is not None:
                self._bh_singularity = max(0.0, min(1.0, float(bh_singularity)))
            if land_nozzle_deg is not None:
                self._land_nozzle_deg = max(0.0, min(90.0, float(land_nozzle_deg)))
            if beta_c is not None:
                self._beta_c = max(0.0, min(0.9999, float(beta_c)))
            if hangout_site_idx is not None:
                self._hangout_site_idx = max(0, min(2, int(hangout_site_idx)))

    def trigger_event(self, event: str, *, sister: str = "", pan: float = 0.0, gate: str = "ANSWER") -> None:
        ev = str(event or "").strip().lower()
        with self._lock:
            if ev == "startup":
                # Warm Aurora Chill 3-note welcome chord
                self._chimes.append(_ActiveChime(293.66, amp=0.16, decay_s=0.75, duration_s=1.2, pan=-0.25))
                self._chimes.append(_ActiveChime(440.00, amp=0.15, decay_s=0.80, duration_s=1.3, pan=0.0))
                self._chimes.append(_ActiveChime(659.25, amp=0.13, decay_s=0.90, duration_s=1.4, pan=0.25))
            elif ev == "beacon_lock":
                hz = SISTER_CHIME_HZ.get(sister.strip().lower(), 587.33)
                self._chimes.append(_ActiveChime(hz, amp=0.22, decay_s=0.42, duration_s=0.78, pan=pan, harmonic=0.35))
                self._chimes.append(_ActiveChime(hz * 1.5, amp=0.10, decay_s=0.32, duration_s=0.60, pan=-pan * 0.4, harmonic=0.15))
            elif ev == "mode_switch":
                self._chimes.append(_ActiveChime(330.0, freq_end_hz=587.33, amp=0.17, decay_s=0.30, duration_s=0.45, pan=0.0))
            elif ev == "ai_probe":
                g = str(gate or "ANSWER").upper()
                if g == "ANSWER":
                    notes = (587.33, 739.99, 880.00)
                elif g == "GATHER_MORE":
                    notes = (440.00, 587.33, 659.25)
                else:
                    notes = (523.25, 440.00, 349.23)
                for idx, hz in enumerate(notes):
                    self._chimes.append(
                        _ActiveChime(hz, amp=0.15, decay_s=0.35, duration_s=0.65, pan=-0.3 + 0.3 * idx)
                    )
            elif ev == "core3_engage":
                self._chimes.append(_ActiveChime(220.0, freq_end_hz=880.0, amp=0.18, decay_s=0.35, duration_s=0.55, pan=0.0))
            elif ev == "mars_stage_flip":
                self._chimes.append(_ActiveChime(110.0, freq_end_hz=220.0, amp=0.24, decay_s=0.45, duration_s=0.80, pan=-0.15, harmonic=0.42))
                self._chimes.append(_ActiveChime(440.0, freq_end_hz=659.25, amp=0.16, decay_s=0.50, duration_s=0.90, pan=0.15, harmonic=0.25))
            elif ev == "phone_connect":
                self._chimes.append(_ActiveChime(587.33, amp=0.18, decay_s=0.30, duration_s=0.50, pan=-0.2))
                self._chimes.append(_ActiveChime(880.00, amp=0.18, decay_s=0.45, duration_s=0.75, pan=0.2))
            elif ev == "radar_ping":
                hz = 1318.5 if self._srv_health >= 0.99 else 783.99
                self._chimes.append(_ActiveChime(hz, amp=0.065, decay_s=0.14, duration_s=0.32, pan=pan, harmonic=0.10))
            elif ev == "singularity_dive":
                self._chimes.append(_ActiveChime(180.0, freq_end_hz=38.0, amp=0.28, decay_s=0.75, duration_s=1.25, pan=0.0, harmonic=0.50))
            elif ev == "horizon_touch":
                # Serene Kerr QNM (l=2, m=2) damped sub-bass ringdown + luminous D-Lydian harmonic overtone
                self._chimes.append(_ActiveChime(73.42, freq_end_hz=55.0, amp=0.24, decay_s=0.95, duration_s=1.65, pan=0.0, harmonic=0.38))
                self._chimes.append(_ActiveChime(293.66, freq_end_hz=369.99, amp=0.14, decay_s=0.80, duration_s=1.35, pan=-0.22, harmonic=0.24))
                self._chimes.append(_ActiveChime(554.37, freq_end_hz=587.33, amp=0.10, decay_s=0.85, duration_s=1.40, pan=0.22, harmonic=0.18))
            elif ev == "time_jump":
                self._chimes.append(_ActiveChime(320.0, freq_end_hz=960.0, amp=0.18, decay_s=0.36, duration_s=0.62, pan=-0.20, harmonic=0.32))
                self._chimes.append(_ActiveChime(480.0, freq_end_hz=1280.0, amp=0.14, decay_s=0.40, duration_s=0.68, pan=0.20, harmonic=0.24))
            elif ev == "touchdown":
                self._chimes.append(_ActiveChime(440.0, amp=0.20, decay_s=0.32, duration_s=0.55, pan=-0.15))
                self._chimes.append(_ActiveChime(659.25, amp=0.20, decay_s=0.42, duration_s=0.70, pan=0.15))
            elif ev == "copilot_comms":
                self._chimes.append(_ActiveChime(784.0, freq_end_hz=987.77, amp=0.14, decay_s=0.22, duration_s=0.36, pan=0.22, harmonic=0.20))
            elif ev == "studio_preset":
                # Sleek Obsidian D-Lydian triad shimmer when switching GEM-N World Studio presets
                self._chimes.append(_ActiveChime(440.00, amp=0.13, decay_s=0.45, duration_s=0.75, pan=-0.25, harmonic=0.22))
                self._chimes.append(_ActiveChime(659.25, amp=0.13, decay_s=0.50, duration_s=0.82, pan=0.0, harmonic=0.22))
                self._chimes.append(_ActiveChime(880.00, amp=0.11, decay_s=0.55, duration_s=0.90, pan=0.25, harmonic=0.18))
            elif ev == "studio_build":
                # Architectural crystal materialize lock chime
                self._chimes.append(_ActiveChime(587.33, freq_end_hz=880.0, amp=0.16, decay_s=0.32, duration_s=0.52, pan=0.0, harmonic=0.26))
                self._chimes.append(_ActiveChime(1174.66, amp=0.09, decay_s=0.38, duration_s=0.60, pan=0.18, harmonic=0.15))
            elif ev == "photo_shutter":
                # Clean mechanical Leica-style optical shutter tick
                self._chimes.append(_ActiveChime(1850.0, freq_end_hz=640.0, amp=0.16, decay_s=0.045, duration_s=0.09, pan=0.0, harmonic=0.12))
            elif ev == "footstep":
                # Soft tactile obsidian-slate EVA boot step (stereo L/R panned, ultra-low fatigue)
                self._chimes.append(_ActiveChime(124.0, freq_end_hz=62.0, amp=0.095, decay_s=0.032, duration_s=0.065, pan=pan, harmonic=0.14))
                self._chimes.append(_ActiveChime(860.0, freq_end_hz=420.0, amp=0.028, decay_s=0.018, duration_s=0.036, pan=pan, harmonic=0.08))
            elif ev == "jump_land":
                # Cushioned low-gravity dual-boot promenade landing thump + faint resonant settle
                self._chimes.append(_ActiveChime(152.0, freq_end_hz=50.0, amp=0.16, decay_s=0.055, duration_s=0.11, pan=0.0, harmonic=0.22))
                self._chimes.append(_ActiveChime(440.0, freq_end_hz=330.0, amp=0.048, decay_s=0.085, duration_s=0.16, pan=0.0, harmonic=0.10))

    def render_chunk_int16(self, num_frames: int = CHUNK_FRAMES) -> bytes:
        """Synthesize one interleaved stereo s16le PCM chunk (num_frames * 4 bytes)."""
        n = max(64, int(num_frames))
        sr = float(self.sample_rate)
        dt = n / sr

        with self._lock:
            muted = self._muted
            gain = self._master_gain
            duck_target = self._voice_duck_target
            cam_mode = self._cam_mode
            mach = self._mach
            throttle = self._throttle
            g_load = self._g_load
            agl_km = self._agl_km
            roll = self._roll
            gate_state = self._gate_state
            phi4 = self._phi4
            gpu_boost = self._gpu_boost
            srv_health = self._srv_health
            mars_alt_km = self._mars_alt_km
            mars_plasma = self._mars_plasma
            mars_engines = self._mars_engines
            cern_dose = self._cern_dose_msv_day
            solar_warp = self._solar_warp
            turb_i = self._turb_intensity
            greyout = self._greyout_level
            bh_lapse = self._bh_lapse
            bh_sing = self._bh_singularity
            land_noz = self._land_nozzle_deg
            beta_c = self._beta_c
            hng_site = self._hangout_site_idx

            # Subtle CERN Geiger / Cosmic-Ray harmonic click proportional to live AMS-02 + belt dose (Mode 8)
            if cam_mode == 8 and cern_dose > 0.2:
                rate_hz = min(14.0, 0.35 + 1.8 * math.log10(1.0 + cern_dose))
                self._geiger_timer += dt * rate_hz
                if self._geiger_timer >= 1.0:
                    self._geiger_timer -= 1.0
                    click_hz = 2200.0 if cern_dose >= 15.0 else 1560.0
                    self._chimes.append(
                        _ActiveChime(click_hz, freq_end_hz=click_hz * 0.72, amp=0.065, decay_s=0.032, duration_s=0.06, pan=float(self._rng.uniform(-0.5, 0.5)), harmonic=0.12)
                    )

            # Periodic subtle radar sonar pulse every 3.6 seconds (muted in peaceful Walkable Hangout Mode 13)
            if cam_mode != 13:
                self._radar_timer += dt
                if self._radar_timer >= 3.6:
                    self._radar_timer = 0.0
                    hz_r = 1318.5 if srv_health >= 0.99 else 698.46
                    self._chimes.append(
                        _ActiveChime(hz_r, amp=0.052, decay_s=0.13, duration_s=0.28, pan=0.35 * math.sin(self._t), harmonic=0.08)
                    )

            # Halbwachs C2 terrain pull-up avionics tone every 0.85s while in C2
            if gate_state >= 2 and cam_mode in (0, 2, 3):
                self._c2_timer += dt
                if self._c2_timer >= 0.85:
                    self._c2_timer = 0.0
                    self._chimes.append(
                        _ActiveChime(880.0, freq_end_hz=660.0, amp=0.18, decay_s=0.18, duration_s=0.30, pan=0.0, harmonic=0.25)
                    )
            else:
                self._c2_timer = 0.70

            active_chimes = list(self._chimes)

        # Smooth crossfade between Cockpit/Rocket/Landing (0.0) and Orbital/Solar/BH/Universe/Station/Hangout (1.0)
        target_blend = 1.0 if cam_mode in (1, 5, 6, 8, 9, 11, 12, 13) else 0.0
        blend_start = self._mode_blend
        blend_end = blend_start + (target_blend - blend_start) * min(1.0, dt * 3.2)
        self._mode_blend = blend_end
        blend = np.linspace(blend_start, blend_end, n, dtype=np.float64)

        # Smooth fade-in / mute envelope (zero clicks)
        target_env = 0.0 if muted else 1.0
        env_start = self._fade_env
        env_end = env_start + (target_env - env_start) * min(1.0, dt * 6.5)
        self._fade_env = env_end
        env = np.linspace(env_start, env_end, n, dtype=np.float64)

        t_arr = self._t + np.arange(n, dtype=np.float64) / sr
        self._t += dt

        # 1. Cockpit Layer: Supersonic Twin-Turbine Harmonic Hum + Stereo Alpine Slipstream Wind
        f_eng1 = 48.0 + 26.0 * throttle + 14.0 * mach
        f_eng2 = f_eng1 * (1.502 + 0.015 * min(3.0, g_load))
        ph1 = self._eng_phase1 + 2.0 * math.pi * f_eng1 * (np.arange(n, dtype=np.float64) / sr)
        ph2 = self._eng_phase2 + 2.0 * math.pi * f_eng2 * (np.arange(n, dtype=np.float64) / sr)
        self._eng_phase1 = float((ph1[-1] + 2.0 * math.pi * f_eng1 / sr) % (2.0 * math.pi))
        self._eng_phase2 = float((ph2[-1] + 2.0 * math.pi * f_eng2 / sr) % (2.0 * math.pi))

        turbine = (0.24 * np.sin(ph1) + 0.12 * np.sin(ph1 * 2.0) + 0.09 * np.sin(ph2)) * (0.72 + 0.28 * throttle)

        # Vectorized 1-pole low-pass stereo airflow rush (very low CPU)
        raw_l = self._rng.uniform(-1.0, 1.0, n)
        raw_r = self._rng.uniform(-1.0, 1.0, n)
        alpha = min(0.16, 0.035 + 0.032 * mach + 0.025 * max(0.0, 2.0 - agl_km))
        # Fast cumulative exponential smoothing approximation via block 4-tap moving filter
        k_wind = np.array([0.25, 0.25, 0.25, 0.25], dtype=np.float64)
        wind_l = np.convolve(raw_l, k_wind, mode="same") * (0.22 + 0.45 * alpha)
        wind_r = np.convolve(raw_r, k_wind, mode="same") * (0.22 + 0.45 * alpha)
        # Second smoothing pass for silky low-pass aerodynamic rush (not harsh static!)
        wind_l = np.convolve(wind_l, k_wind, mode="same") * (0.45 + 0.14 * mach)
        wind_r = np.convolve(wind_r, k_wind, mode="same") * (0.45 + 0.14 * mach)

        bank_pan = max(-0.45, min(0.45, roll * 0.40))
        cockpit_l = turbine * (1.0 - bank_pan * 0.35) + wind_l * (1.0 + bank_pan * 0.45)
        cockpit_r = turbine * (1.0 + bank_pan * 0.35) + wind_r * (1.0 - bank_pan * 0.45)

        # 1B. Mars Launch (33-Raptor Methalox Sub-Bass + Altitude Attenuation) & Mars EDL Plasma/Flip-Burn
        if cam_mode in (4, 7):
            atmo_fac = math.exp(-mars_alt_km / 28.0) if cam_mode == 4 else 1.0
            eng_scale = min(1.0, (mars_engines / 12.0)) if mars_engines > 0 else 0.0
            raptor_pwr = throttle * (0.45 + 0.55 * eng_scale) * (0.28 + 0.72 * atmo_fac)
            sub_rumble = (
                0.38 * np.sin(2.0 * math.pi * (34.0 + 14.0 * throttle) * t_arr)
                + 0.22 * np.sin(2.0 * math.pi * (51.0 + 18.0 * throttle) * t_arr)
            ) * raptor_pwr
            # Filtered shock-layer crackle for Raptor exhaust & Sutton-Graves CO2 entry plasma
            roar_gain = raptor_pwr * (0.85 * atmo_fac + 0.15) + (mars_plasma * 0.78 if cam_mode == 7 else 0.0)
            cockpit_l = sub_rumble + wind_l * (0.45 + 1.85 * roar_gain)
            cockpit_r = sub_rumble + wind_r * (0.45 + 1.85 * roar_gain)
            if cam_mode == 4 and mars_alt_km > 45.0:
                # Smoothly unveil ethereal deep-space harmonics above stratosphere
                vac_mix = min(0.75, (mars_alt_km - 45.0) / 80.0)
                blend = np.maximum(blend, vac_mix)

        # 2. Orbital 3D Earth Layer: Aurora Chill Lydian Space Pad (driven by Phi_4 & GPU boost)
        # D2 (73.42), A2 (110.0), D3 (146.83), A3 (220.0), E4 (329.63) + gentle detune
        base_freqs = np.array([73.42, 110.00, 146.83, 220.00, 329.63], dtype=np.float64)
        # Slight harmonic lift when Phi_4 sharpness & Iris Xe GPU boost rise
        shimmer = 0.55 + 0.45 * phi4
        boost_mod = 1.0 + 0.008 * gpu_boost * np.sin(2.0 * math.pi * 0.18 * t_arr)
        pad_l = np.zeros(n, dtype=np.float64)
        pad_r = np.zeros(n, dtype=np.float64)
        weights = (0.24, 0.18, 0.15, 0.11 * shimmer, 0.075 * shimmer)
        pans = (-0.15, 0.20, -0.30, 0.35, -0.25)
        for idx in range(5):
            f_hz = base_freqs[idx]
            dphi = 2.0 * math.pi * f_hz * (1.0 / sr)
            ph = self._pad_phases[idx] + dphi * np.arange(n, dtype=np.float64)
            self._pad_phases[idx] = float((ph[-1] + dphi) % (2.0 * math.pi))
            lfo = 0.78 + 0.22 * np.sin(2.0 * math.pi * (0.09 + 0.03 * idx) * t_arr + idx * 1.1)
            voice = np.sin(ph * boost_mod) * weights[idx] * lfo
            p = pans[idx]
            pad_l += voice * (1.0 - p * 0.5)
            pad_r += voice * (1.0 + p * 0.5)

        # Warm orbital sub-pulse heartbeat + deep Solar Super-Cruise / Black Hole / 4D Universe layers
        orb_pulse = 0.06 * np.sin(2.0 * math.pi * 55.0 * t_arr) * (0.5 + 0.5 * np.sin(2.0 * math.pi * 0.45 * t_arr))
        if cam_mode == 8 and solar_warp > 0.04:
            warp_hz = 92.0 + 185.0 * solar_warp
            orb_pulse = orb_pulse + (0.14 * solar_warp) * np.sin(2.0 * math.pi * warp_hz * t_arr)
        elif cam_mode == 9:
            # General-Relativistic Black Hole gravitational bass drone + accretion plasma shimmer
            f_bh = 36.0 + 24.0 * max(0.15, bh_lapse) - 14.0 * bh_sing
            bh_drone = (
                0.34 * np.sin(2.0 * math.pi * f_bh * t_arr)
                + 0.18 * np.sin(2.0 * math.pi * (f_bh * 1.498) * t_arr)
            ) * (0.65 + 0.55 * (1.0 - bh_lapse) + 0.45 * bh_sing)
            orb_pulse = orb_pulse + bh_drone
        elif cam_mode == 11:
            # 4D Universe Explorer relativistic Doppler shimmer
            dop_hz = 110.0 * (1.0 + 0.85 * beta_c)
            orb_pulse = orb_pulse + (0.11 + 0.12 * beta_c) * np.sin(2.0 * math.pi * dop_hz * t_arr)
        elif cam_mode == 12:
            # Futuristic Alien-Tech Orbital Station crystalline harmonic shimmer
            stn_sh = (0.075 * np.sin(2.0 * math.pi * 528.0 * t_arr) + 0.045 * np.sin(2.0 * math.pi * 792.0 * t_arr)) * (
                0.55 + 0.45 * np.sin(2.0 * math.pi * 0.22 * t_arr)
            )
            orb_pulse = orb_pulse + stn_sh
        elif cam_mode == 13:
            # Mode 13 Walkable Hangout: Per-World Authentic Spatial Ambient Soundscape!
            if hng_site == 1:
                # Mars Jezero Bio-Dome Plaza: Warm resonant Martian canyon breeze + crystal bio-dome life-support harmonic
                breeze_env = 0.14 + 0.10 * np.sin(2.0 * math.pi * 0.09 * t_arr)
                mars_harm = (
                    0.048 * np.sin(2.0 * math.pi * 196.00 * t_arr)
                    + 0.036 * np.sin(2.0 * math.pi * 293.66 * t_arr)
                    + 0.022 * np.sin(2.0 * math.pi * 440.00 * t_arr)
                ) * (0.65 + 0.35 * np.sin(2.0 * math.pi * 0.11 * t_arr))
                orb_pulse = orb_pulse * 0.40 + mars_harm
                pad_l += wind_l * breeze_env * 0.24
                pad_r += wind_r * breeze_env * 0.24
            elif hng_site == 2:
                # Aetherion Ring Sky-Deck: 1.92 RPM centrifugal habitat resonance + serene orbital crystal choir
                ring_hum = (
                    0.052 * np.sin(2.0 * math.pi * 64.00 * t_arr)
                    + 0.040 * np.sin(2.0 * math.pi * 528.00 * t_arr)
                    + 0.026 * np.sin(2.0 * math.pi * 792.00 * t_arr)
                ) * (0.60 + 0.40 * np.sin(2.0 * math.pi * 0.19 * t_arr))
                orb_pulse = orb_pulse * 0.45 + ring_hum
            else:
                # TRAPPIST-1 e Twilight Observatory Promenade: Twilight fifths + rolling exoplanet coastal ocean surf swell
                surf_l = 0.12 + 0.11 * np.sin(2.0 * math.pi * 0.14 * t_arr)
                surf_r = 0.12 + 0.11 * np.sin(2.0 * math.pi * 0.14 * t_arr + 0.65)
                hng_sh = (
                    0.052 * np.sin(2.0 * math.pi * 293.66 * t_arr)
                    + 0.040 * np.sin(2.0 * math.pi * 440.00 * t_arr)
                    + 0.026 * np.sin(2.0 * math.pi * 587.33 * t_arr)
                ) * (0.62 + 0.38 * np.sin(2.0 * math.pi * 0.14 * t_arr))
                orb_pulse = orb_pulse * 0.50 + hng_sh
                pad_l += wind_l * surf_l * 0.22
                pad_r += wind_r * surf_r * 0.22
        pad_l += orb_pulse
        pad_r += orb_pulse

        if cam_mode == 10:
            # F-35X STOVL vectored plasma hover roar + ground-effect acoustic wash
            gnd_boost = 1.0 + 0.65 * math.exp(-max(0.0, agl_km * 1000.0) / 45.0)
            stovl_hz = 58.0 + 34.0 * throttle + 12.0 * (land_noz / 90.0)
            stovl_roar = 0.28 * np.sin(2.0 * math.pi * stovl_hz * t_arr) * (0.4 + 0.6 * throttle) * gnd_boost
            cockpit_l = stovl_roar + wind_l * (0.55 + 1.15 * throttle * gnd_boost)
            cockpit_r = stovl_roar + wind_r * (0.55 + 1.15 * throttle * gnd_boost)

        out_l = cockpit_l * (1.0 - blend) + pad_l * blend
        out_r = cockpit_r * (1.0 - blend) + pad_r * blend

        # Multi-source space turbulence low-frequency structural rumble
        if turb_i > 0.08:
            rumble_f = 28.0 + 18.0 * turb_i
            rumble = (0.18 * turb_i) * np.sin(2.0 * math.pi * rumble_f * t_arr)
            out_l = out_l + rumble + wind_l * (0.38 * turb_i)
            out_r = out_r + rumble + wind_r * (0.38 * turb_i)

        # Physiological G-LOC progressive auditory muffling under sustained high +Gz
        if greyout > 0.08:
            muffle = max(0.28, 1.0 - 0.68 * greyout)
            out_l = out_l * muffle
            out_r = out_r * muffle

        # 3. Mix Polyphonic Live Telemetry Chimes (Beacons, Radar Sonar, AI Probe, C2 Alerts)
        keep: list[_ActiveChime] = []
        idx_arr = np.arange(n, dtype=np.float64) / sr
        for ch in active_chimes:
            if ch.elapsed_s >= ch.duration_s:
                continue
            ct = ch.elapsed_s + idx_arr
            alive = ct < ch.duration_s
            frac = np.clip(ct / ch.duration_s, 0.0, 1.0)
            freq_inst = ch.freq_hz + (ch.freq_end_hz - ch.freq_hz) * frac
            dph = 2.0 * math.pi * freq_inst / sr
            ph_c = ch.phase + np.cumsum(dph)
            ch.phase = float(ph_c[-1] % (2.0 * math.pi))
            attack = np.clip(ct / 0.012, 0.0, 1.0)
            decay = np.exp(-ct / ch.decay_s)
            sig = (np.sin(ph_c) + ch.harmonic * np.sin(ph_c * 2.0)) * ch.amp * attack * decay * alive
            out_l += sig * (1.0 - ch.pan * 0.5)
            out_r += sig * (1.0 + ch.pan * 0.5)
            ch.elapsed_s += dt
            if ch.elapsed_s < ch.duration_s:
                keep.append(ch)

        with self._lock:
            # Preserve any chimes added concurrently during synthesis
            existing_ids = {id(c) for c in active_chimes}
            newly_added = [c for c in self._chimes if id(c) not in existing_ids]
            self._chimes.clear()
            for c in keep + newly_added:
                self._chimes.append(c)

        # Smooth voice TTS ambient ducking envelope (fast attack, silky release)
        slew = 0.30 if duck_target < self._voice_duck_env else 0.08
        self._voice_duck_env += (duck_target - self._voice_duck_env) * slew
        duck_gain = gain * self._voice_duck_env

        # Soft-clip limiter (tanh) + smooth mute/startup envelope -> zero harsh clipping
        out_l = np.tanh(out_l * duck_gain * 1.45) * env
        out_r = np.tanh(out_r * duck_gain * 1.45) * env

        stereo = np.empty(n * 2, dtype=np.int16)
        stereo[0::2] = np.clip(out_l * 30000.0, -32767.0, 32767.0).astype(np.int16)
        stereo[1::2] = np.clip(out_r * 30000.0, -32767.0, 32767.0).astype(np.int16)
        return stereo.tobytes()


class VtgAudioEngine:
    """Managed PipeWire (`pw-cat`) background streamer wrapping `VtgAudioSynthesizer`."""

    def __init__(self, *, enabled: bool = True, master_gain: float = 0.28) -> None:
        self.synth = VtgAudioSynthesizer(sample_rate=SAMPLE_RATE, master_gain=master_gain)
        self._enabled: bool = bool(enabled)
        self._running: bool = False
        self._thread: threading.Thread | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self._backend: str = "none"
        self._last_error: str = ""

    def status(self) -> dict[str, Any]:
        return {
            "contract": VTG_AUDIO_CONTRACT,
            "enabled": self._enabled,
            "running": self._running and self._proc is not None and self._proc.poll() is None,
            "muted": self.synth.muted,
            "volume": round(self.synth.master_gain, 3),
            "voice_duck_env": round(self.synth.voice_duck_env, 3),
            "backend": self._backend,
            "sample_rate": SAMPLE_RATE,
            "error": self._last_error,
        }

    def start(self) -> bool:
        if not self._enabled or self._running:
            return False
        pw_cat = shutil.which("pw-cat")
        aplay = shutil.which("aplay")
        if pw_cat:
            cmd = [
                pw_cat,
                "--playback",
                "--raw",
                "--rate",
                str(SAMPLE_RATE),
                "--channels",
                "2",
                "--format",
                "s16",
                "--latency",
                "60ms",
                "-P",
                "media.name=GEM-N VTG Audio",
                "-",
            ]
            self._backend = "pipewire:pw-cat"
        elif aplay:
            cmd = [aplay, "-q", "-t", "raw", "-f", "S16_LE", "-r", str(SAMPLE_RATE), "-c", "2", "-"]
            self._backend = "alsa:aplay"
        else:
            self._last_error = "No pw-cat or aplay playback utility found"
            self._backend = "none"
            return False

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )
        except Exception as exc:
            self._last_error = str(exc)
            self._proc = None
            return False

        self._running = True
        self.synth.trigger_event("startup")

        def _stream_loop() -> None:
            proc = self._proc
            if proc is None or proc.stdin is None:
                return
            try:
                while self._running and proc.poll() is None:
                    pcm = self.synth.render_chunk_int16(CHUNK_FRAMES)
                    proc.stdin.write(pcm)
            except (BrokenPipeError, OSError):
                pass
            finally:
                try:
                    if proc.stdin:
                        proc.stdin.close()
                except Exception:
                    pass

        self._thread = threading.Thread(target=_stream_loop, daemon=True, name="gem-vtg-audio")
        self._thread.start()
        return True

    def stop(self) -> None:
        self._running = False
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=0.6)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
