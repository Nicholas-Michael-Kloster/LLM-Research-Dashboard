"""Comprehensive tests for GEM's optimized C99 Lume Accessibility & Zoe Signature Studio."""
from __future__ import annotations

import array
import io
import json
import math
import os
from pathlib import Path
import struct
import sys
import wave

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.events import CausticSession
from caustic.explain_anything import build_spoken_explanation
from caustic.lume_accessibility import (
    EQ_CURVE_SPECS,
    FX_PRESET_SPECS,
    LUME_SAMPLE_RATE,
    SIG_DICTATE_START,
    SIG_FIRST_CHUNK_READY,
    SIG_PAUSE,
    SIG_QUEUE_DRAINED,
    SIG_RESUME,
    SIG_SPEAK_REQ,
    SIG_TRANSCRIPT_READY,
    LumeAccessibilityEngine,
    LumeDspBridge,
    emit_lume_live_event,
    load_full_lume_catalog,
    load_lume_prefs,
    prepare_spoken_text,
    resolve_voice_shortcut,
    save_lume_prefs,
    split_spoken_chunks,
    wav_bytes_to_stereo_f32,
)
from caustic.lume_cli import _extract_last_assistant_reply, main as lume_cli_main
from caustic.plain_interpreter import interpret_event_plain_english


def _make_sine_wav(freq_hz: float = 440.0, duration_s: float = 0.25, sr: int = 24000, amp: float = 0.5) -> bytes:
    n = int(sr * duration_s)
    pcm = array.array("h", [int(amp * 32767.0 * math.sin(2.0 * math.pi * freq_hz * (i / sr))) for i in range(n)])
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_c99_dsp_bridge_automaton_11fx_eq_spectrum_vpin() -> None:
    dsp = LumeDspBridge(sample_rate=LUME_SAMPLE_RATE)
    assert dsp.native_active is True
    assert len(dsp.build_hash) == 16

    # Halbwachs 5-state transitions + O(1) PREEMPT
    assert dsp.get_telemetry()["state"] == "S0_IDLE"
    assert dsp.step(SIG_DICTATE_START) == 1
    assert dsp.step(SIG_TRANSCRIPT_READY) == 0
    assert dsp.step(SIG_SPEAK_REQ) == 2
    assert dsp.step(SIG_FIRST_CHUNK_READY) == 3
    assert dsp.step(SIG_PAUSE) == 4
    assert dsp.step(SIG_RESUME) == 3
    g = dsp.preempt()
    assert g >= 2
    tel = dsp.get_telemetry()
    assert tel["state"] == "S0_IDLE"
    assert tel["pre_state"] == "S3_SPEAK"
    assert tel["preempt_count"] == 1

    # All 11 Studio FX modes stay finite and <= -1.0 dBFS ceiling even when driven hot
    for _fx_id, fx_key, _lbl, _desc in FX_PRESET_SPECS:
        dsp.reset_audio_state()
        crc = dsp.configure(
            eq_bands=[2.0, -1.5, 0.5, 3.5, 2.0],
            effect=fx_key,
            volume_pct=30.0,
            spatial_3d=True,
            limiter=True,
            bypass=False,
        )
        assert crc != 0
        blk = array.array("f", [0.0] * (2048 * 2))
        for i in range(2048):
            s = 0.85 * math.sin(2.0 * math.pi * 1108.0 * (i / float(LUME_SAMPLE_RATE)))
            blk[2 * i] = s
            blk[2 * i + 1] = s
        dsp.process_stereo_f32(blk)
        assert all(math.isfinite(x) and abs(x) <= 0.892 for x in blk)
        t_fx = dsp.get_telemetry()
        assert t_fx["peak_db"] <= -0.95
        assert t_fx["rms_db"] > -30.0

    # Analytical EQ curve matches +6 dB boost at 3200 Hz
    dsp.configure(eq_bands=[0.0, 0.0, 0.0, 6.0, 0.0], bypass=False)
    resp = dsp.eq_response_curve([120.0, 3200.0, 9000.0])
    assert abs(resp[1] - 6.0) < 0.35
    assert abs(resp[0]) < 0.5

    # Entry 025 Audio VPIN dead-mic shield
    silent = bytes(2048)
    v_dead = dsp.eval_audio_vpin(silent)
    assert v_dead["dead_mic_veto"] is True
    assert v_dead["vpin_dead_score_permille"] == 1000

    live_pcm = array.array("h", [int(7000 * math.sin(2 * math.pi * 440 * i / 16000)) for i in range(1024)]).tobytes()
    v_live = dsp.eval_audio_vpin(live_pcm)
    assert v_live["dead_mic_veto"] is False
    assert v_live["rms_q15"] > 3500


def test_full_lume_voice_catalog_and_blend_resolution() -> None:
    voices = load_full_lume_catalog(include_custom=True)
    assert len(voices) >= 116
    fams = {v.family for v in voices}
    for required in ("private_master", "zoe_signature", "kokoro", "pocket", "chatterbox", "qwen3", "orpheus", "cloud_neural"):
        assert required in fams, f"Missing family {required}"
    assert resolve_voice_shortcut("zoe", voices) is not None
    assert resolve_voice_shortcut("master", voices) is not None
    blend = resolve_voice_shortcut("kokoro:af_nicole:50,am_michael:50", voices)
    assert blend is not None and blend.family == "kokoro" and blend.is_local is True


def test_zoe_special_setting_isolation_and_atomic_prefs(tmp_path: Path) -> None:
    prefs_file = tmp_path / "preferences.json"
    prefs_file.write_text(json.dumps({"layout": "bp_right", "terminal": {"scheme": "Nuclide Obsidian"}}), encoding="utf-8")
    sess = CausticSession(session_dir=tmp_path / "sess")
    eng = LumeAccessibilityEngine(session=sess, prefs_path=prefs_file)

    # Default Zoe Special active
    eff0 = eng.active_voice_settings()
    assert eff0["zoe_special_active"] is True
    assert eff0["effect"] == "zoe_3d_master"

    # Customize Zoe's locked setting
    eng.update_prefs({"zoe_special": {"voice_id": "ZoeNatasha-3D", "eq_bands": [2.0, -1.0, 0.5, 2.5, 3.0]}})
    # Switch to another voice from the 120-voice catalog -> must NOT overwrite Zoe's saved setting
    eng.update_prefs({"use_zoe_special": False, "voice_id": "pocket:alba", "effect": "fireside"})
    assert eng.active_voice_settings()["voice_id"] == "pocket:alba"
    assert eng.active_voice_settings()["zoe_special_active"] is False

    # Re-activating Zoe Special restores her exact locked tuning
    eng.activate_zoe_special()
    eff_zoe = eng.active_voice_settings()
    assert eff_zoe["zoe_special_active"] is True
    assert eff_zoe["voice_id"] == "ZoeNatasha-3D"
    assert eff_zoe["eq_bands"] == [2.0, -1.0, 0.5, 2.5, 3.0]

    # Unrelated GEM preferences remained intact on disk
    disk = json.loads(prefs_file.read_text(encoding="utf-8"))
    assert disk["layout"] == "bp_right"
    assert disk["terminal"]["scheme"] == "Nuclide Obsidian"
    assert "lume_accessibility" in disk

    # Live panel session recorded valid SHA-384 chain events
    ok, _msg = sess.verify_chain()
    assert ok is True
    evs = sess.load_events()
    assert any(e.get("phase") == "LUME_CONFIG_CHANGE" for e in evs)


def test_speech_sanitizer_redacts_secrets_and_cleans_markdown() -> None:
    raw = (
        "\x1b[32m### Status Report\x1b[0m\n"
        "Here is an accidental key ghp_1234567890abcdef1234567890abcdef1234 and "
        "token sk-abcdefghij1234567890abcd.\n"
        "```python\nprint('secret')\n```\n"
        "See [docs](https://example.com) and /home/cowboy/research/LLM-Research-Dashboard/src/caustic/gtk_app.py\n"
    )
    spoken, hits = prepare_spoken_text(raw, verbosity="plain")
    assert hits >= 2
    assert "ghp_" not in spoken
    assert "sk-abcdefghij" not in spoken
    assert "\x1b" not in spoken
    assert "\u2014" not in spoken
    assert "Code block omitted" in spoken
    assert "gtk_app.py" in spoken

    chunks = split_spoken_chunks("First sentence is crisp. Second sentence gives detail. Third confirms clarity.")
    assert len(chunks) >= 1


def test_wav_resampling_and_plain_interpreter_lume_phases(tmp_path: Path) -> None:
    wav_b = _make_sine_wav(freq_hz=440.0, duration_s=0.2, sr=24000)
    stereo, sr, dur = wav_bytes_to_stereo_f32(wav_b, LUME_SAMPLE_RATE)
    assert sr == LUME_SAMPLE_RATE
    assert abs(dur - 0.2) < 0.02
    assert len(stereo) > 15000

    for phase, sample_ev in (
        ("LUME_SPEAK", {"phase": "LUME_SPEAK", "voice_id": "kokoro:local_lume_master", "backend": "warm_8779:kokoro", "ttfa_ms": 95.0, "audio_duration_s": 1.4, "zoe_special_active": True}),
        ("LUME_VOICE_AUDIT", {"phase": "LUME_VOICE_AUDIT", "voice_id": "pocket:alba", "backend": "warm_8779:pocket", "ok": True, "latency_ms": 380.0, "duration_s": 1.2, "rms_db": -16.0, "peak_db": -1.2}),
        ("LUME_VOICE_BUG", {"phase": "LUME_VOICE_BUG", "voice_id": "orpheus:tara", "backend": "lume_cli:orpheus", "defect_code": "SYNTHESIS_FAILED", "error": "timeout"}),
        ("LUME_PREEMPT", {"phase": "LUME_PREEMPT", "interrupted_state": "S3_SPEAK", "stop_latency_ms": 1.4, "generation": 5}),
        ("LUME_DICTATE", {"phase": "LUME_DICTATE", "ok": False, "dead_mic_veto": True, "vpin": {"rms_q15": 0, "vpin_dead_score_permille": 1000}}),
        ("LUME_CONFIG_CHANGE", {"phase": "LUME_CONFIG_CHANGE", "voice_id": "ZoeNatasha-3D", "effect": "zoe_3d_master", "enabled": True, "zoe_special_active": True}),
    ):
        summary = interpret_event_plain_english(sample_ev)
        assert summary["verdict_tag"]
        assert summary["headline"]
        assert "\u2014" not in summary["headline"]
        assert "\u2014" not in summary["math_decoded"]


def test_cli_transcript_extraction_and_spoken_explanation(tmp_path: Path) -> None:
    tr = tmp_path / "transcript.jsonl"
    tr.write_text(
        json.dumps({"role": "user", "text": "hello"}) + "\n"
        + json.dumps({"role": "assistant", "text": "All 120 Lume voices are ready."}) + "\n",
        encoding="utf-8",
    )
    assert _extract_last_assistant_reply(tr) == "All 120 Lume voices are ready."

    spoken = build_spoken_explanation({
        "display_name": "Halbwachs Safety Gate",
        "glossary_summary": "Shows C0, C1, or C2 safety status.",
        "selected_text": "C0_READY",
        "event_row": {"phase": "LUME_SPEAK", "model": "kokoro", "action": "ANSWER"},
    })
    assert "Halbwachs Safety Gate" in spoken
    assert "C0_READY" in spoken
    assert "\u2014" not in spoken


def test_gtk3_lume_panel_terminal_settings_and_gem_settings_integration(tmp_path: Path) -> None:
    if not os.environ.get("DISPLAY"):
        pytest.skip("No X11/Wayland DISPLAY available for GTK3 UI test")
    from caustic.gem_os_shell import GEM_APP_BY_ID, GemSettingsView
    from caustic.lume_settings_ui import LumeAccessibilityPanel
    from caustic.terminal_pane import TerminalPane
    import gi

    gi.require_version("Pango", "1.0")
    from gi.repository import Pango

    assert "settings:terminal" in GEM_APP_BY_ID
    sess = CausticSession(session_dir=tmp_path / "gtk_sess")
    eng = LumeAccessibilityEngine(session=sess, prefs_path=tmp_path / "prefs.json")

    panel = LumeAccessibilityPanel(eng)
    assert len(panel._voice_store) >= 116
    assert panel.canvas.get_accessible().get_name() == "gem-lume:eq-spectrum-canvas"
    assert panel.sw_zoe_special.get_accessible().get_name() == "gem-lume:zoe-special-switch"

    # TerminalPane 5th Settings tab (`lume`) + caption bar
    tp = TerminalPane(
        env_provider=lambda: [],
        agents_provider=lambda: [("shell", "Shell", ["/bin/bash"])],
        bridge_prompt="",
        cwd=str(tmp_path),
        mono_font=Pango.FontDescription.from_string("Monospace 10"),
        prefs={},
        on_save_prefs=lambda _p: None,
        on_new_session=lambda: None,
        on_apply_layout=lambda _l, _p: None,
        on_reset_order=lambda: None,
        on_scale_delta=lambda _d: None,
        on_toggle_proprioception=lambda _b: None,
        lume_engine=eng,
    )
    tp.set_lume_caption("Testing live captions")
    assert tp.lume_caption_revealer.get_reveal_child() is True
    win = tp.open_preferences_dialog(initial_page="lume")
    assert tp._prefs_stack is not None
    assert tp._prefs_stack.get_visible_child_name() == "lume"
    win.destroy()
    tp.stop_all()

    # GemSettingsView mounts Lume Voice accessibility category
    sv = GemSettingsView(
        get_shell_prefs=lambda: {
            "shell_dock_pins": [],
            "shell_dock_visible": True,
            "shell_show_workspace_strip": True,
            "shell_canvas_icons": [],
            "shell_icon_pack": "bare_ink",
            "shell_app_looks": {},
            "shell_canvas_backdrop": "clean",
            "shell_graph_prefs": {},
        },
        get_runtime_info=lambda: {"layout_mode": "bp_right", "font_scale": 1.0, "session_id": "test", "events": 0},
        on_set_dock_visible=lambda _v: None,
        on_set_workspace_strip=lambda _v: None,
        on_reset_dock_pins=lambda: None,
        on_clear_canvas=lambda: None,
        on_toggle_pin=lambda _a: True,
        on_set_layout=lambda _l: None,
        on_toggle_detach_terminal=lambda: None,
        on_set_font_scale_abs=lambda _s: None,
        on_evaluate_session=lambda: None,
        on_toggle_intercept=lambda _b: None,
        on_open_models=lambda: None,
        lume_engine=eng,
    )
    sv.widget.show_all()
    sv.select_category("accessibility")
    assert sv.stack.get_visible_child_name() == "accessibility"
    assert sv._lume_panel is not None
    eng.close()
