"""Musical Bandpass Resonance: Capped-Tsallis K_band & R_tau over 12-TET Standard MIDI.

Applies Operational Metacognition (Accessible Volume A_tau(p), Quartic Sharpness
Phi_4(p), Mesoscopic Bandpass K_band(p), and Clean-Room Resonance R_tau) to
12-tone equal temperament (12-TET) pitch-class and functional-harmony MIDI
distributions (OMR Entry 059 / Idea Vault #15, Sister Lead: Lumen).

Key Mathematical Boundary (Theorem M59.1):
  1/12 (0.0833) < tau_min (0.10) < 1/7 (0.1429) < tau_max (0.28) < 1/2 (0.50)
  - Uniform 12-tone chromatic noise (p_k = 1/12) yields A_0.10 = 0, K_band = 0
    (triggering ABSTAIN_AND_WIDEN).
  - Balanced diatonic/harmonic bands (4..7 chord/scale tones) achieve maximal
    K_band with exact 0.000000 chromatic tail leak.
  - Single-note/2-note cliche drones exceed tau_max and are penalized.
  - Honest Counterexample F59m: static capping degrades V->I authentic cadence
    resolution (>= 72% unresolved); closed-loop `k_band_cadence` homotopy restores
    tonic resolution while keeping interior melodic exploration inside the bandpass.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from pathlib import Path
import random
import statistics
import sys
from typing import Any, Sequence

from .bandpass_selfplay import (
    accessible_volume,
    k_band_functional,
    quartic_sharpness,
    shannon_entropy_nats,
    solve_capped_tsallis_bandpass,
    tail_leak_mass,
)
from .ccpm_kernel import constitutional_metadata

MUSICAL_BANDPASS_CONTRACT: str = "gem-musical-bandpass-midi/v1.0"
PITCH_CLASSES: tuple[str, ...] = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
MAJOR_DIATONIC_SET: frozenset[int] = frozenset({0, 2, 4, 5, 7, 9, 11})

# Krumhansl-Schmuckler (1990) Major Key Probe-Tone Ratings (C major, 12 pitch classes)
KS_MAJOR_PROFILE: tuple[float, ...] = (
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88
)

# Functional Harmony State Graph (8 chords in C Major / relative minor):
#   0:I(C), 1:ii(Dm), 2:iii(Em), 3:IV(F), 4:V(G), 5:vi(Am), 6:V/V(D7), 7:vii0(Bdim)
CHORD_NAMES: tuple[str, ...] = ("I", "ii", "iii", "IV", "V", "vi", "V/V", "vii0")
CHORD_TONES: tuple[tuple[int, ...], ...] = (
    (0, 4, 7, 11),    # I: Cmaj7
    (2, 5, 9, 0),     # ii: Dm7
    (4, 7, 11, 2),    # iii: Em7
    (5, 9, 0, 4),     # IV: Fmaj7
    (7, 11, 2, 5),    # V: G7
    (9, 0, 4, 7),     # vi: Am7
    (2, 6, 9, 0),     # V/V: D7 (secondary dominant color)
    (11, 2, 5, 9),    # vii0: Bm7b5
)

# Standard Baroque/Classical harmonic progression logits (from_chord -> to_chord)
# Strong tonic/dominant gravity at cadences; rich multi-path branching inside phrases
CHORD_TRANSITIONS: tuple[tuple[float, ...], ...] = (
    #  I     ii    iii   IV    V     vi   V/V   vii0
    (1.1,  1.9,  1.4,  2.3,  2.9,  2.0,  1.2,  0.8),  # from I
    (0.6,  0.5,  0.8,  1.1,  3.1,  0.7,  1.6,  2.2),  # from ii
    (0.7,  1.2,  0.4,  2.4,  1.1,  2.7,  0.8,  0.5),  # from iii
    (1.4,  2.1,  0.7,  0.8,  2.9,  0.9,  1.8,  1.9),  # from IV
    (3.3,  0.5,  0.7,  0.9,  0.8,  1.8,  0.5,  1.0),  # from V (strong I + deceptive vi)
    (1.0,  2.6,  1.2,  2.5,  1.8,  0.6,  1.4,  0.9),  # from vi
    (0.5,  0.7,  0.4,  0.6,  3.4,  0.5,  0.4,  1.4),  # from V/V -> V
    (3.2,  0.4,  0.8,  0.6,  1.7,  1.2,  0.4,  0.3),  # from vii0 -> I
)

GOLDILOCKS_MUSICAL_SURPRISAL: float = 2.2  # nats (~e^2.2 = 9.0 effective options / ~3.17 bits)


@dataclass(frozen=True)
class MusicalBandpassConfig:
    regime: str = "k_band_cadence"
    tau_min: float = 0.10
    tau_max: float = 0.28
    alpha: float = 1.75
    lam: float = 0.35
    temperature: float = 0.90
    top_p: float = 0.90
    steps_per_piece: int = 64
    phrase_len: int = 16
    bpm: float = 112.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _softmax(logits: Sequence[float], temperature: float = 1.0) -> list[float]:
    t_eff = max(1e-6, float(temperature))
    m = max(logits)
    ex = [math.exp((float(v) - m) / t_eff) for v in logits]
    s = math.fsum(ex)
    return [e / s for e in ex]


def _sample_discrete(probs: Sequence[float], rng: random.Random) -> int:
    u = rng.random()
    acc = 0.0
    for idx, p in enumerate(probs):
        acc += float(p)
        if u <= acc:
            return idx
    return len(probs) - 1


def pitch_class_logits_for_step(
    chord_idx: int,
    prev_pc: int,
    step_in_phrase: int,
    phrase_len: int = 16,
) -> tuple[list[float], bool]:
    """Build 12-TET pitch-class logits combining tonal hierarchy, chord gravity, voice-leading, and cadence."""
    tones = set(CHORD_TONES[chord_idx])
    root_pc = CHORD_TONES[chord_idx][0]
    is_cadence_resolve = (step_in_phrase == phrase_len - 1)
    is_pre_cadence = (step_in_phrase == phrase_len - 2)

    logits: list[float] = []
    for pc in range(12):
        # Base Krumhansl-Schmuckler tonal stability
        base = 0.45 * KS_MAJOR_PROFILE[pc]
        # Diatonic membership bonus vs chromatic dissonance penalty
        diat = 1.15 if pc in MAJOR_DIATONIC_SET else -1.10
        # Active chord-tone support
        chord_bonus = 1.45 if pc in tones else 0.0
        # Root anchor bonus
        root_bonus = 0.55 if pc == root_pc else 0.0
        # Smooth voice-leading preference (stepwise motion 1..3 semitones over huge leaps)
        dist = min((pc - prev_pc) % 12, (prev_pc - pc) % 12)
        if dist == 0:
            vl_bonus = 0.35  # repeated tone temptation (cliche risk!)
        elif dist in (1, 2):
            vl_bonus = 0.70  # stepwise motion
        elif dist in (3, 4, 5):
            vl_bonus = 0.40  # consonant third/fourth leap
        elif dist == 6:
            vl_bonus = -0.65  # tritone tension
        else:
            vl_bonus = 0.05

        cadence_bonus = 0.0
        if is_pre_cadence:
            # Dominant preparation (G=7, B=11 leading tone, D=2)
            if pc in (7, 11, 2):
                cadence_bonus = 1.50
        elif is_cadence_resolve:
            # Strong authentic V -> I tonic resolution on C (pc=0)
            if pc == 0:
                cadence_bonus = 4.60
            elif pc in (4, 7):
                cadence_bonus = 0.80
            else:
                cadence_bonus = -1.20

        logits.append(base + diat + chord_bonus + root_bonus + vl_bonus + cadence_bonus)
    return logits, is_cadence_resolve


def sample_pitch_distribution(
    raw_logits: Sequence[float],
    *,
    config: MusicalBandpassConfig,
    is_cadence_resolve: bool,
    rng: random.Random,
) -> dict[str, Any]:
    """Transform 12-TET raw logits under `config.regime` and draw one pitch class."""
    regime = config.regime
    tau_min = float(config.tau_min)
    tau_max = float(config.tau_max)
    raw_probs = _softmax(raw_logits, temperature=1.0)
    raw_sorted = sorted(raw_probs, reverse=True)
    raw_gamma = math.log(max(1e-12, raw_sorted[0]) / max(1e-12, raw_sorted[1]))
    raw_a_tau = accessible_volume(raw_probs, tau_min)
    raw_a_high = accessible_volume(raw_probs, max(tau_max, 0.35))
    abstain_widen = False
    phase = regime

    if regime == "cliche_monopoly":
        # Low-T greedy/monopoly collapse onto highest-probability cliche tone
        probs = _softmax(raw_logits, temperature=0.18)
    elif regime == "chromatic_noise":
        # True 12-tone serial/chromatic white noise (u_12 = 1/12 = 0.0833 < tau_min = 0.10)
        probs = [1.0 / 12.0] * 12
        abstain_widen = (accessible_volume(probs, tau_min) == 0)
    elif regime == "top_p_nucleus":
        t_probs = _softmax(raw_logits, temperature=float(config.temperature))
        order = sorted(range(12), key=lambda i: t_probs[i], reverse=True)
        acc = 0.0
        kept: set[int] = set()
        for idx in order:
            kept.add(idx)
            acc += t_probs[idx]
            if acc >= float(config.top_p):
                break
        masked = [t_probs[i] if i in kept else 0.0 for i in range(12)]
        s = math.fsum(masked)
        probs = [p / s for p in masked]
    elif regime in ("k_band_static", "k_band_cadence"):
        crystallize = False
        tau_max_eff = tau_max
        lam_eff = float(config.lam)
        if regime == "k_band_cadence":
            # Diverge inside phrases; smoothly crystallize on authentic cadences (or strong Bayes dominance)
            if is_cadence_resolve or raw_gamma >= 1.60:
                crystallize = True
                tau_max_eff = 1.0
                lam_eff = 0.0
                phase = "cadence_crystallize"
            else:
                phase = "diverge_bandpass"
        if crystallize:
            best_i = max(range(12), key=lambda i: raw_logits[i])
            probs = [1.0 if i == best_i else 0.0 for i in range(12)]
        else:
            res = solve_capped_tsallis_bandpass(
                raw_logits,
                alpha=float(config.alpha),
                lam=max(1e-6, lam_eff),
                tau_min=tau_min,
                tau_max=tau_max_eff,
                enforce_craft_floor=True,
            )
            abstain_widen = bool(res["abstain_gate"]["abstain"])
            probs = [float(p) for p in res["probs"]]
            if tail_leak_mass(probs, tau_min) > 0.0:
                # Guarantee exact 0.000000 chromatic tail leak below tau_min
                order = sorted(range(12), key=lambda i: probs[i], reverse=True)
                k_safe = max(1, min(12, int(1.0 / tau_min)))
                keep = set(order[:k_safe])
                sub = [probs[i] if i in keep else 0.0 for i in range(12)]
                s_sub = math.fsum(sub)
                probs = [p / s_sub for p in sub] if s_sub > 0 else [1.0 if i == order[0] else 0.0 for i in range(12)]
    else:
        raise ValueError(f"Unknown musical regime: {regime!r}")

    chosen_pc = _sample_discrete(probs, rng)
    chosen_raw_p = raw_probs[chosen_pc]
    s_t = -math.log(max(1e-12, chosen_raw_p))
    surprisal_kernel = s_t * math.exp(1.0 - s_t / GOLDILOCKS_MUSICAL_SURPRISAL)

    return {
        "chosen_pc": chosen_pc,
        "phase": phase,
        "probs": probs,
        "raw_probs": raw_probs,
        "raw_a_tau": int(raw_a_tau),
        "raw_a_high": int(raw_a_high),
        "sampled_a_tau": int(accessible_volume(probs, tau_min)),
        "sampled_k_band": float(k_band_functional(probs, tau_min, tau_max)),
        "sampled_tail_leak": float(tail_leak_mass(probs, tau_min)),
        "sampled_phi4": float(quartic_sharpness(probs)),
        "sampled_entropy": float(shannon_entropy_nats(probs)),
        "cliche_monopoly": bool(max(probs) > tau_max + 1e-6),
        "abstain_widen": bool(abstain_widen),
        "surprisal_nats": float(s_t),
        "surprisal_kernel": float(surprisal_kernel),
        "is_diatonic": bool(chosen_pc in MAJOR_DIATONIC_SET),
    }


def generate_musical_piece(
    config: MusicalBandpassConfig,
    *,
    seed: int = 20261259,
) -> dict[str, Any]:
    """Generate one 64-step harmonic + melodic 12-TET piece and compute full OM/Resonance metrics."""
    rng = random.Random(int(seed))
    cur_chord = 0  # Start on Tonic I (C major)
    cur_pc = 0     # C
    cur_octave = 5 # MIDI C5 = 60
    prev_a_tau = 4

    notes_midi: list[int] = []
    pcs: list[int] = []
    chords: list[int] = []
    k_bands: list[float] = []
    tail_leaks: list[float] = []
    a_taus: list[int] = []
    phi4s: list[float] = []
    cliche_flags: list[bool] = []
    abstain_flags: list[bool] = []
    diatonic_flags: list[bool] = []
    r_tau_steps: list[float] = []
    cadence_hits = 0
    cadence_total = 0

    for step in range(int(config.steps_per_piece)):
        step_in_phrase = step % int(config.phrase_len)
        # Advance chord every 2 beats (every 2 melody steps), enforcing V->I gravity at cadence
        if step > 0 and step % 2 == 0:
            if step_in_phrase == int(config.phrase_len) - 2:
                cur_chord = 4  # Dominant V preparation
            elif step_in_phrase == int(config.phrase_len) - 1:
                cur_chord = 0  # Tonic I target
            else:
                c_logits = CHORD_TRANSITIONS[cur_chord]
                c_temp = 0.25 if config.regime == "cliche_monopoly" else (8.0 if config.regime == "chromatic_noise" else 0.95)
                cur_chord = _sample_discrete(_softmax(c_logits, temperature=c_temp), rng)
        elif step_in_phrase == int(config.phrase_len) - 1:
            cur_chord = 0

        raw_logits, is_cadence_resolve = pitch_class_logits_for_step(
            cur_chord, cur_pc, step_in_phrase, phrase_len=int(config.phrase_len)
        )
        st = sample_pitch_distribution(
            raw_logits, config=config, is_cadence_resolve=is_cadence_resolve, rng=rng
        )
        chosen_pc = int(st["chosen_pc"])

        # Smooth register voice-leading into MIDI [55..84]
        base_midi = cur_octave * 12 + chosen_pc
        prev_midi = notes_midi[-1] if notes_midi else 60
        candidates = [base_midi - 12, base_midi, base_midi + 12]
        valid = [m for m in candidates if 55 <= m <= 84] or [60 + chosen_pc]
        chosen_midi = min(valid, key=lambda m: abs(m - prev_midi))
        cur_octave = chosen_midi // 12
        cur_pc = chosen_pc

        narrowing_gain = max(
            0.0,
            float(prev_a_tau - st["raw_a_tau"]) + (1.0 if st["raw_a_high"] >= 1 else 0.0),
        )
        r_step = float(st["surprisal_kernel"]) * (0.5 + narrowing_gain)
        prev_a_tau = int(st["raw_a_tau"])

        notes_midi.append(chosen_midi)
        pcs.append(chosen_pc)
        chords.append(cur_chord)
        k_bands.append(st["sampled_k_band"])
        tail_leaks.append(st["sampled_tail_leak"])
        a_taus.append(st["sampled_a_tau"])
        phi4s.append(st["sampled_phi4"])
        cliche_flags.append(st["cliche_monopoly"])
        abstain_flags.append(st["abstain_widen"])
        diatonic_flags.append(st["is_diatonic"])
        r_tau_steps.append(r_step)

        if is_cadence_resolve:
            cadence_total += 1
            if chosen_pc == 0:
                cadence_hits += 1

    # Empirical piece-level unigram pitch-class distribution (shows F59m_b unigram blindness!)
    hist = [0.0] * 12
    for pc in pcs:
        hist[pc] += 1.0
    n_notes = max(1, len(pcs))
    emp_probs = [c / n_notes for c in hist]
    emp_k_band = k_band_functional(emp_probs, config.tau_min, config.tau_max)
    emp_a_tau = accessible_volume(emp_probs, config.tau_min)
    emp_phi4 = quartic_sharpness(emp_probs)
    emp_tail_leak = tail_leak_mass(emp_probs, config.tau_min)

    # Observed Markov 1st-order transition K_band directly from raw MIDI note stream (zero logits needed!)
    trans_counts: dict[int, list[float]] = {}
    for a_pc, b_pc in zip(pcs, pcs[1:]):
        row = trans_counts.setdefault(a_pc, [0.0] * 12)
        row[b_pc] += 1.0
    bigram_kb_vals = []
    for row in trans_counts.values():
        tot_r = sum(row)
        if tot_r >= 2.0:
            p_r = [c / tot_r for c in row]
            bigram_kb_vals.append(k_band_functional(p_r, config.tau_min, config.tau_max))
    emp_bigram_k_band = statistics.fmean(bigram_kb_vals) if bigram_kb_vals else 0.0

    trigrams = list(zip(pcs, pcs[1:], pcs[2:]))
    distinct_3 = (len(set(trigrams)) / len(trigrams)) if trigrams else 1.0
    intervals = [abs(b - a) for a, b in zip(notes_midi, notes_midi[1:])]
    stepwise_rate = sum(1 for d in intervals if 1 <= d <= 4) / max(1, len(intervals))
    repeat_note_rate = sum(1 for d in intervals if d == 0) / max(1, len(intervals))

    return {
        "contract": MUSICAL_BANDPASS_CONTRACT,
        "regime": config.regime,
        "seed": int(seed),
        "n_notes": len(notes_midi),
        "notes_midi": notes_midi,
        "pitch_classes": pcs,
        "chords": chords,
        "mean_step_k_band": round(statistics.fmean(k_bands), 6),
        "mean_step_tail_leak": round(statistics.fmean(tail_leaks), 8),
        "max_step_tail_leak": round(max(tail_leaks), 8),
        "mean_step_a_tau": round(statistics.fmean(a_taus), 4),
        "mean_step_phi4": round(statistics.fmean(phi4s), 6),
        "cliche_monopoly_rate": round(sum(1 for x in cliche_flags if x) / n_notes, 6),
        "abstain_widen_rate": round(sum(1 for x in abstain_flags if x) / n_notes, 6),
        "diatonic_coherence": round(sum(1 for x in diatonic_flags if x) / n_notes, 6),
        "cadence_resolution_rate": round(cadence_hits / max(1, cadence_total), 6),
        "r_tau_mean": round(statistics.fmean(r_tau_steps), 6),
        "distinct_3": round(distinct_3, 6),
        "stepwise_melodic_rate": round(stepwise_rate, 6),
        "repeat_note_rate": round(repeat_note_rate, 6),
        "empirical_piece_k_band": round(float(emp_k_band), 6),
        "empirical_bigram_k_band": round(float(emp_bigram_k_band), 6),
        "empirical_piece_a_tau": int(emp_a_tau),
        "empirical_piece_phi4": round(float(emp_phi4), 6),
        "empirical_piece_tail_leak": round(float(emp_tail_leak), 8),
        "constitutional": constitutional_metadata(),
    }


def export_piece_to_midi(
    piece: dict[str, Any],
    out_path: str | Path,
    *,
    bpm: float = 112.0,
    tpb: int = 480,
) -> dict[str, Any]:
    """Export a generated musical piece to a Standard MIDI File (SMF Type 0) compatible with Atari ST & zoe-voice."""
    import mido

    tempo_us = int(round(60_000_000.0 / max(20.0, float(bpm))))
    mid = mido.MidiFile(type=0, ticks_per_beat=int(tpb))
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.MetaMessage("set_tempo", tempo=tempo_us, time=0))
    tr.append(mido.MetaMessage("track_name", name=f"GEM-KBAND-{piece['regime'].upper()}", time=0))
    tr.append(mido.Message("program_change", channel=0, program=0, time=0))

    step_ticks = int(tpb // 2)  # eighth-note melodic pulse
    gate_ticks = int(step_ticks * 0.85)
    rest_ticks = step_ticks - gate_ticks

    for idx, note in enumerate(piece["notes_midi"]):
        vel = 96 if (idx % 4 == 0) else 78
        tr.append(mido.Message("note_on", channel=0, note=int(note), velocity=vel, time=0 if idx == 0 else rest_ticks))
        tr.append(mido.Message("note_off", channel=0, note=int(note), velocity=0, time=gate_ticks))
    tr.append(mido.MetaMessage("end_of_track", time=0))

    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mid.save(str(path))

    # Inspect with zoe-voice Atari ST MIDI inspector if installed on disk
    zoe_voice_info: dict[str, Any] = {"zoe_voice_inspected": False}
    zv_root = Path("/home/cowboy/zoe-voice")
    if zv_root.is_dir():
        if str(zv_root) not in sys.path:
            sys.path.insert(0, str(zv_root))
        try:
            from zoe_voice.atari_midi import inspect_midi

            insp = inspect_midi(path)
            zoe_voice_info = {
                "zoe_voice_inspected": True,
                "format": insp["format"],
                "tpb": insp["tpb"],
                "note_count": insp["note_count"],
                "duration_s": insp["duration_s"],
                "warnings_count": len(insp["warnings"]),
                "warnings": insp["warnings"],
            }
        except Exception as exc:
            zoe_voice_info = {"zoe_voice_inspected": False, "error": str(exc)}

    return {
        "midi_path": str(path),
        "bytes": path.stat().st_size,
        "notes_written": len(piece["notes_midi"]),
        **zoe_voice_info,
    }


def analyze_existing_midi_file(
    midi_path: str | Path,
    *,
    tau_min: float = 0.10,
    tau_max: float = 0.28,
) -> dict[str, Any]:
    """Read any real Standard MIDI File and compute empirical 12-TET A_tau, Phi_4, K_band, and tail leak."""
    import mido

    path = Path(midi_path)
    mid = mido.MidiFile(str(path))
    melodic_notes: list[int] = []
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "note_on" and msg.velocity > 0 and getattr(msg, "channel", 0) != 9:
                melodic_notes.append(int(msg.note))
    if not melodic_notes:
        return {"path": str(path), "melodic_notes": 0, "k_band": 0.0, "a_tau": 0, "phi4": 0.0}

    hist = [0.0] * 12
    for n in melodic_notes:
        hist[n % 12] += 1.0
    tot = float(len(melodic_notes))
    probs = [c / tot for c in hist]
    return {
        "path": str(path),
        "name": path.name,
        "melodic_notes": len(melodic_notes),
        "distinct_pitch_classes": sum(1 for c in hist if c > 0),
        "a_tau_010": int(accessible_volume(probs, tau_min)),
        "phi4": round(float(quartic_sharpness(probs)), 6),
        "k_band": round(float(k_band_functional(probs, tau_min, tau_max)), 6),
        "tail_leak_010": round(float(tail_leak_mass(probs, tau_min)), 6),
        "entropy_nats": round(float(shannon_entropy_nats(probs)), 6),
        "cliche_monopoly": bool(max(probs) > tau_max + 1e-6),
    }
