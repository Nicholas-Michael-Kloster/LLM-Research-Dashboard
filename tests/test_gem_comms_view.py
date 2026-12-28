"""Unit & GTK3 integration tests for GEM's AI-Native Multimodal Comms Cockpit (`GemCommsView` v2.0)."""
from __future__ import annotations

import io
import math
import os
from pathlib import Path
import struct
import tempfile
import time
import wave

import cairo
import pytest

from caustic.gem_comms_view import (
    AUTOMATON_STATES,
    COMMS_CHANNELS,
    COMMS_CONTRACT,
    COMMS_CSS,
    CommsTurnAutomaton,
    GemCommsView,
    _parse_wpctl_volume,
    extract_wav_envelope,
    is_loopback_comms_url,
    normalize_comms_channel,
    probe_comms_status,
    probe_video_devices,
    render_comms_automaton_strip,
)
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.spatial_layout import ALL_GEM_PAGE_IDS, app_role_cue, resolve_ai_intent


def test_halbwachs_4state_turn_automaton_and_preemption() -> None:
    auto = CommsTurnAutomaton()
    assert auto.state == "S0_IDLE"
    assert auto.preempt_count == 0

    s1 = auto.step("MIC_RECORD")
    assert s1["state"] == "S1_LISTEN"
    assert s1["prev_state"] == "S0_IDLE"
    assert s1["preemptible"] is True

    s2 = auto.step("TRANSCRIPT_READY")
    assert s2["state"] == "S2_THINK"
    assert s2["prev_state"] == "S1_LISTEN"

    s3 = auto.step("AUDIO_START")
    assert s3["state"] == "S3_SPEAK"

    # Unconditional O(1) PREEMPT resets any active state to S0_IDLE
    sp = auto.step("PREEMPT")
    assert sp["state"] == "S0_IDLE"
    assert sp["prev_state"] == "S3_SPEAK"
    assert sp["preempt_count"] == 1
    assert sp["preemptible"] is False

    # PREEMPT from S2_THINK also increments preempt_count
    auto.step("PROMPT_SUBMIT")
    assert auto.state == "S2_THINK"
    sp2 = auto.step("PREEMPT")
    assert sp2["state"] == "S0_IDLE"
    assert sp2["preempt_count"] == 2


def test_wav_envelope_extraction_and_cairo_strip_render() -> None:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        frames = [int(16000 * math.sin(2.0 * math.pi * 440.0 * i / 16000.0)) for i in range(4800)]
        wf.writeframes(struct.pack(f"<{len(frames)}h", *frames))
    env = extract_wav_envelope(buf.getvalue(), bars=24)
    assert len(env) == 24
    assert max(env) == 1.0
    assert min(env) >= 0.08

    # Render Cairo strip cleanly across all 4 states
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 72)
    cr = cairo.Context(surf)
    for st in AUTOMATON_STATES:
        render_comms_automaton_strip(
            cr,
            620.0,
            72.0,
            state=st,
            envelope=env,
            a_tau=1,
            phi_4=0.94,
            k_band=0.62,
            latency_ms=180,
            preempt_count=1,
        )


def test_loopback_firewall_and_channel_normalization() -> None:
    assert is_loopback_comms_url("http://127.0.0.1:8767/") is True
    assert is_loopback_comms_url("http://localhost:8769/") is True
    assert is_loopback_comms_url("https://[::1]:8766/api/status") is True

    for bad in (
        "",
        "https://example.com/",
        "http://192.168.1.42:8767/",
        "http://10.0.0.5:8769/",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://127.0.0.1:8767/",
    ):
        assert is_loopback_comms_url(bad) is False, f"Expected reject for {bad!r}"

    assert [c.id for c in COMMS_CHANNELS] == ["voice", "video", "studio"]
    assert normalize_comms_channel("facetime") == "video"
    assert normalize_comms_channel("talk") == "voice"
    assert normalize_comms_channel("kokoro") == "studio"
    assert normalize_comms_channel("unknown_alias") == "voice"


def test_theme_neutral_css_and_hygiene() -> None:
    assert "background-color" not in COMMS_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in COMMS_CSS.lower()
    src_path = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_comms_view.py"
    assert "\u2014" not in src_path.read_text(encoding="utf-8")


def test_wpctl_parser_and_v4l2_device_scan() -> None:
    assert _parse_wpctl_volume("Volume: 0.53") == (0.53, False)
    assert _parse_wpctl_volume("Volume: 0.00 [MUTED]") == (0.0, True)
    assert _parse_wpctl_volume("") == (None, None)

    with tempfile.TemporaryDirectory() as td:
        Path(td, "video0").write_text("", encoding="utf-8")
        Path(td, "video1").write_text("", encoding="utf-8")
        Path(td, "video_meta").write_text("", encoding="utf-8")
        devs = probe_video_devices(dev_root=td)
        assert [d["name"] for d in devs] == ["video0", "video1"]
        assert all(d["readable"] is True for d in devs)


def test_probe_comms_status_constitutional_and_receipt() -> None:
    rep = probe_comms_status(channels=(), probe_hardware=False)
    assert rep["contract"] == COMMS_CONTRACT
    assert rep["transport"] == "loopback_http_webrtc"
    assert rep["loopback_only"] is True
    assert rep["channels_total"] == 0
    assert len(rep["receipt_sha384"]) == 96
    c = rep["constitutional"]
    assert c["advisory_only"] is True
    assert c["clinical_action_authorized"] is False
    assert c["cure_claim"] is False
    assert c["wet_lab_validation_required"] is True
    assert c["sentience_claimed"] is False
    assert c["zoe_clone_claimed"] is False
    assert c["l5_agi_qualified"] is False


def test_kloster_intent_routing_and_spatial_catalog_for_comms() -> None:
    assert "comms" in GEM_APP_BY_ID
    assert "comms" in ALL_GEM_PAGE_IDS
    assert app_role_cue("comms") == "Voice & Video"

    for query in ("comms", "video call", "facetime"):
        res = resolve_ai_intent(query, app_by_id=GEM_APP_BY_ID)
        assert res["target"] is not None, f"No match for {query!r}"
        assert res["target"]["app_id"] == "comms", f"Unexpected target for {query!r}: {res}"


@pytest.mark.skipif(
    not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
    reason="GTK display required",
)
def test_gtk_gem_comms_v2_ai_cockpit_turns_preempt_packet_and_window() -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    def _pump() -> None:
        for _ in range(15):
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(0.01)

    events: list[dict] = []
    popouts: list[str] = []
    mic_state = {"muted": False}

    def _fake_probe() -> dict:
        return {
            "ok": True,
            "contract": COMMS_CONTRACT,
            "transport": "loopback_http_webrtc",
            "loopback_only": True,
            "channels_online": 3,
            "channels_total": 3,
            "channels": [
                {"id": "voice", "label": "Voice", "port": 8767, "online": True, "detail": "Whisper base.en"},
                {"id": "video", "label": "Video", "port": 8769, "online": True, "detail": "HTTP 200 Loopback"},
                {"id": "studio", "label": "Studio", "port": 8766, "online": True, "detail": "Voice zoe-native"},
            ],
            "audio": {
                "backend": "pipewire",
                "mic_available": True,
                "mic_volume": 0.53,
                "mic_muted": mic_state["muted"],
                "sink_available": True,
                "sink_volume": 1.0,
                "sink_muted": False,
            },
            "cameras": [{"device": "/dev/video0", "name": "video0", "label": "Integrated Camera", "readable": True}],
        }

    def _fake_toggle_mic() -> dict:
        mic_state["muted"] = not mic_state["muted"]
        return {"ok": True, "audio": _fake_probe()["audio"]}

    def _fake_talk(text: str, *, voice: str = "zoe1-neural", direct_speak: bool = False) -> dict:
        return {
            "ok": True,
            "mode": "direct_speak" if direct_speak else "talk_8767",
            "reply": f"Verified local response to: {text}",
            "voice": voice,
            "audio_url": "",
            "a_tau": 1,
            "phi_4": 0.94,
            "k_band": 0.62,
            "equations_wired": 17,
            "latency_ms": 140,
        }

    view = GemCommsView(
        on_log_event=events.append,
        on_popout_url=popouts.append,
        enable_webkit=False,
        probe_fn=_fake_probe,
        mic_toggle_fn=_fake_toggle_mic,
        talk_fn=_fake_talk,
    )
    snap0 = view.snapshot().to_dict()
    assert snap0["contract"] == COMMS_CONTRACT
    assert snap0["view_mode"] == "cockpit"
    assert snap0["mounted"] is False
    assert snap0["automaton_state"] == "S0_IDLE"

    # Verify full AI-Native AT-SPI ATK coverage
    assert view.prompt_entry.get_accessible().get_name() == "gem-comms:prompt"
    assert view.send_btn.get_accessible().get_name() == "gem-comms:send"
    assert view.preempt_btn.get_accessible().get_name() == "gem-comms:preempt"
    assert view.rec_btn.get_accessible().get_name() == "gem-comms:rec-mic"
    assert view.copy_packet_btn.get_accessible().get_name() == "gem-comms:copy-packet"
    assert view._chan_buttons["voice"].get_accessible().get_name() == "gem-comms:voice"
    assert view._chan_buttons["video"].get_accessible().get_name() == "gem-comms:video"
    assert view._chan_buttons["studio"].get_accessible().get_name() == "gem-comms:studio"
    assert view.mic_btn.get_accessible().get_name() == "gem-comms:mic-toggle"

    # Sister Mono loopback-only media permission gate
    class _FakeUserMediaReq:
        def __init__(self) -> None:
            self.allowed = False
            self.denied = False

        def allow(self) -> None:
            self.allowed = True

        def deny(self) -> None:
            self.denied = True

    class _FakeOtherReq:
        def __init__(self) -> None:
            self.allowed = False
            self.denied = False

        def allow(self) -> None:
            self.allowed = True

        def deny(self) -> None:
            self.denied = True

    class _FakeWK:
        UserMediaPermissionRequest = _FakeUserMediaReq
        DeviceInfoPermissionRequest = None

    class _FakeWV:
        def __init__(self, uri: str) -> None:
            self._uri = uri

        def get_uri(self) -> str:
            return self._uri

    r_ok = _FakeUserMediaReq()
    view._on_permission_request(_FakeWV("http://127.0.0.1:8769/"), r_ok, _FakeWK)
    assert r_ok.allowed is True and r_ok.denied is False

    r_ext = _FakeUserMediaReq()
    view._on_permission_request(_FakeWV("https://evil.example.org/"), r_ext, _FakeWK)
    assert r_ext.allowed is False and r_ext.denied is True

    r_other = _FakeOtherReq()
    view._on_permission_request(_FakeWV("http://127.0.0.1:8769/"), r_other, _FakeWK)
    assert r_other.allowed is False and r_other.denied is True

    # Dispatch structured AI turn & inspect SHA-384 turn ledger + AI packet
    view.open_channel("video", show_live=False)
    view.send_turn("Verify optical calibration", play_audio=False)
    _pump()
    assert len(view.turns) == 2
    assert view.turns[0].role == "HUMAN"
    assert view.turns[1].role == "AI"
    assert view.turns[1].a_tau == 1
    assert view.turns[1].phi_4 == 0.94
    assert len(view.turns[1].receipt_sha384) == 96
    assert view.automaton.state == "S0_IDLE"

    pkt = view.export_ai_packet()
    assert pkt["contract"] == COMMS_CONTRACT
    assert pkt["latest_metrics"]["a_tau"] == 1
    assert pkt["latest_metrics"]["phi_4"] == 0.94
    assert len(pkt["recent_turns"]) == 2
    assert len(pkt["valid_actions"]) >= 5
    assert len(pkt["receipt_sha384"]) == 96

    # Preempt & mic toggle
    view.automaton.step("AUDIO_START")
    assert view.automaton.state == "S3_SPEAK"
    view.preempt()
    assert view.automaton.state == "S0_IDLE"
    assert view.automaton.preempt_count == 1
    assert any(e.get("phase") == "COMMS_PREEMPTED" for e in events)

    view.toggle_mic_async()
    _pump()
    assert "MUTED" in view.mic_btn.get_label()

    url = view.popout_current_channel()
    assert url == "http://127.0.0.1:8769/"
    assert popouts == ["http://127.0.0.1:8769/"]

    # Mode switcher (cockpit -> deck -> cockpit)
    assert view.toggle_view_mode("deck") == "deck"
    assert view.toggle_view_mode("cockpit") == "cockpit"

    # Full CausticWindow integration check
    from caustic.gtk_app import CausticWindow

    win = CausticWindow()
    try:
        win.open_comms_room("voice", show_live=False)
        _pump()
        assert win.bp_stack.get_visible_child_name() == "comms"
        sg = win.export_spatial_scene_graph()
        assert sg["active_page"] == "comms"
        assert sg["comms"]["contract"] == COMMS_CONTRACT
        assert sg["page_harmony"]["all_pages_total"] == 27
    finally:
        win.destroy()
