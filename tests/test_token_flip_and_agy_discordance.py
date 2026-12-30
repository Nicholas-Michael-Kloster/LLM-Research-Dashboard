"""Unit, C99-parity, Cairo-render, and AGY-STEP-142 regression tests for Token Flip & Discordance."""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import subprocess
import sys

import pytest

try:
    import cairo
except Exception:  # pragma: no cover
    cairo = None  # type: ignore[assignment]

from caustic.agy_transcript_tap import AgyTranscriptTap, transcript_line_to_gem_event
from caustic.live_hud import LiveHudTracker
from caustic.token_flip import (
    CONSTITUTIONAL_INVARIANTS,
    EV_LEFT_CLICK,
    EV_NONE,
    EV_RADIAL_SELECT,
    EV_RESET,
    TOKEN_FLIP_CONTRACT,
    TokenFace,
    TokenFlipMachine,
    TokenRoot,
    build_actor_demo_token,
    build_discordance_token,
    format_token_flip_ascii,
    radial_hit_sector,
    render_token_flip_cairo,
    token_flip_to_svg,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_c99_freestanding_nm_u_zero_and_asan_ubsan(tmp_path: Path) -> None:
    """Verify native/c99/gem_token_flip.c compiles freestanding (nm -u == 0) & passes ASan+UBSan."""
    c99_dir = REPO_ROOT / "native" / "c99"
    obj_path = tmp_path / "gem_token_flip.o"
    bin_path = tmp_path / "test_gem_token_flip"

    subprocess.run(
        [
            "gcc", "-O2", "-std=c99", "-Wall", "-Wextra", "-Werror",
            "-ffreestanding", "-nostdlib", "-fno-builtin",
            "-fno-tree-loop-distribute-patterns",
            "-c", str(c99_dir / "gem_token_flip.c"), "-o", str(obj_path),
        ],
        check=True,
    )
    nm_out = subprocess.run(["nm", "-u", str(obj_path)], check=True, capture_output=True, text=True)
    assert nm_out.stdout.strip() == "", f"Expected nm -u == 0, got: {nm_out.stdout}"

    subprocess.run(
        [
            "gcc", "-O1", "-g", "-std=c99", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=address,undefined",
            str(c99_dir / "test_gem_token_flip.c"),
            str(c99_dir / "gem_token_flip.c"),
            "-lm", "-o", str(bin_path),
        ],
        check=True,
    )
    run = subprocess.run([str(bin_path)], check=True, capture_output=True, text=True)
    assert "PASS: gem_token_flip freestanding C99 suite" in run.stdout


def test_token_flip_equation_c99_python_exact_parity_5000_steps() -> None:
    """Verify C99 and pure-Python FSM agree bit-for-bit across 5,000 randomized transitions."""
    rng = random.Random(20261230)
    for k in (1, 2, 4, 6, 8):
        root = TokenRoot(token_id=f"ROOT-{k}", title="TOKEN ROOT", base_stats={"k": k, "hp": 100})
        faces = [TokenFace(index=i, face_id=f"f{i}", label=f"FACE {i}") for i in range(k)]
        m_c = TokenFlipMachine(root, faces, use_c99=True)
        m_p = TokenFlipMachine(root, faces, use_c99=False)
        assert m_c.c99_accelerated is True
        assert m_p.c99_accelerated is False

        # Cyclic periodicity F^k(S_0) == S_0
        for _ in range(k):
            fc = m_c.left_click()
            fp = m_p.left_click()
            assert fc.index == fp.index
        assert m_c.active_index == 0 and m_p.active_index == 0

        for _ in range(1000):
            ev = rng.choice([EV_NONE, EV_LEFT_CLICK, EV_RADIAL_SELECT, EV_RESET])
            idx = rng.randint(-2, k + 2)
            before = m_c.active_index
            fc = m_c.step(ev, idx)
            fp = m_p.step(ev, idx)
            assert fc.index == fp.index
            assert m_c.prev_index == before and m_p.prev_index == before
            assert m_c.verify_invariants() is True
            assert m_p.verify_invariants() is True
            assert m_c.root.root_sha384 == root.root_sha384


def test_radial_hit_sector_c99_and_python_parity_360_deg() -> None:
    """Verify exact polar radial hit-test parity & center dead-zone cancel."""
    assert radial_hit_sector(0, 0, 24, 96, 4, use_c99=True) == -1
    assert radial_hit_sector(0, 0, 24, 96, 4, use_c99=False) == -1
    assert radial_hit_sector(110, 0, 24, 96, 4, use_c99=True) == -1
    assert radial_hit_sector(0, -60, 24, 96, 4, use_c99=True) == 0  # Top
    assert radial_hit_sector(60, 0, 24, 96, 4, use_c99=True) == 1   # Right
    assert radial_hit_sector(0, 60, 24, 96, 4, use_c99=True) == 2   # Bottom
    assert radial_hit_sector(-60, 0, 24, 96, 4, use_c99=True) == 3  # Left

    for k in (2, 3, 4, 6):
        seen: set[int] = set()
        for deg in range(360):
            rad = math.radians(deg)
            dx = round(60.0 * math.cos(rad))
            dy = round(60.0 * math.sin(rad))
            sc = radial_hit_sector(dx, dy, 24, 96, k, use_c99=True)
            sp = radial_hit_sector(dx, dy, 24, 96, k, use_c99=False)
            assert 0 <= sc < k and 0 <= sp < k
            # Allow boundary pixel tie only within 1 degree of sector edge
            if sc != sp:
                assert abs(((deg + 90 + 180.0 / k) % (360.0 / k))) < 1.5 or abs(((deg + 90 + 180.0 / k) % (360.0 / k)) - (360.0 / k)) < 1.5
            seen.add(sc)
        assert seen == set(range(k))


def test_actor_demo_token_svg_ascii_and_cairo() -> None:
    """Verify Actor Demo token flips Human <-> Werebear, emits zero <ellipse>, zero em-dash."""
    m = build_actor_demo_token()
    assert m.active_face.label == "FACE A"
    assert m.active_face.subtitle == "Standard Human Form"
    root_sha = m.root.root_sha384

    m.left_click()
    assert m.active_face.label == "FACE B"
    assert m.active_face.subtitle == "Transformed Werebear"
    assert m.root.root_sha384 == root_sha

    m.radial_select(0)
    assert m.active_face.label == "FACE A"
    # Out-of-bounds radial index preserves S_t
    m.radial_select(99)
    assert m.active_face.label == "FACE A"

    svg_closed = token_flip_to_svg(m, radial_open=False)
    svg_radial = token_flip_to_svg(m, radial_open=True, hover_sector=1)
    assert "<ellipse" not in svg_closed and "<ellipse" not in svg_radial
    assert "\u2014" not in svg_closed and "\u2014" not in svg_radial
    asc = format_token_flip_ascii(m)
    assert "TOKEN ROOT" in asc and "\u2014" not in asc
    snap = m.snapshot()
    assert snap["contract"] == TOKEN_FLIP_CONTRACT
    assert snap["constitutional_invariants"] == CONSTITUTIONAL_INVARIANTS

    if cairo is not None:
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 560, 220)
        render_token_flip_cairo(cairo.Context(surf), 560, 220, m, radial_open=True, hover_sector=1)
        assert surf.get_width() == 560


def test_agy_step_142_collision_latency_operational_trace_and_4face_token(tmp_path: Path) -> None:
    """Reproduce exact AGY-STEP-142 scenario and prove all 4 bugs are fixed."""
    # 1. Conversation-scoped item_id prevents cross-conversation step collision
    conv_a = "6aa5e51b-bb15-41d6-bdc1-28f0c5a41552"
    conv_b = "9a325a77-b990-4c1d-aa2f-efc74ade60e7"
    line_a = {
        "type": "PLANNER_RESPONSE",
        "status": "DONE",
        "model": "gemini-4-neon-xhigh",
        "step_index": 142,
        "input_tokens": 4932,
        "cache_read_tokens": 268460,
        "output_tokens": 1457,
        "thinking_tokens": 0,
        "tool_calls": [],
        "created_at": "2026-12-30T11:18:51.196206Z",
    }
    line_b = dict(line_a, model="gemini-4-carbon-high", output_tokens=980)

    ev_a = transcript_line_to_gem_event(
        line_a,
        conv_id=conv_a,
        last_user_ts=1798628000.0,  # > 600s stale user_ts
        last_step_ts=1798629517.0,  # 14.2s fresh previous step!
    )
    ev_b = transcript_line_to_gem_event(
        line_b,
        conv_id=conv_b,
        last_user_ts=1798628000.0,  # > 600s stale user_ts, no prev step -> flagged stale_clamped
        last_step_ts=None,
    )
    assert ev_a is not None and ev_b is not None
    assert ev_a["item_id"] == "AGY-6aa5e51b-STEP-142"
    assert ev_b["item_id"] == "AGY-9a325a77-STEP-142"
    assert ev_a["item_id"] != ev_b["item_id"]
    # Step-delta prevents stale 600s clamp when a prior step timestamp exists
    assert ev_a["latency_kind"] == "step_delta"
    assert ev_a["latency_clamped"] is False
    assert 13_000.0 <= ev_a["latency_ms"] <= 15_000.0
    # Truly stale gap without prior step is explicitly flagged stale_clamped
    assert ev_b["latency_kind"] == "stale_clamped"
    assert ev_b["latency_clamped"] is True
    assert "[stale]" in ev_b["message"]

    # 2. LiveHudTracker handles legacy bare AGY-STEP-142 cleanly with OPERATIONAL_TRACE_ONLY
    hud = LiveHudTracker()
    legacy_ev1 = dict(ev_a, item_id="AGY-STEP-142", seq=10083, latency_ms=600000.0, latency_kind="stale_clamped")
    legacy_ev2 = dict(ev_b, item_id="AGY-STEP-142", seq=10084, latency_ms=12500.0, latency_kind="step_delta")
    hud.update(legacy_ev1)
    hud.update(legacy_ev2)

    aut = hud.autopsy_item("AGY-STEP-142")
    assert aut["pattern"] == "OPERATIONAL_TRACE_ONLY"
    assert aut["operational_trace_only"] is True
    aut_txt = hud.format_autopsy("AGY-STEP-142")
    assert "=== CROSS-FAMILY DISCORDANCE: AGY-STEP-142 [OPERATIONAL_TRACE_ONLY] ===" in aut_txt
    assert "0-TOKEN FLIP AUTOPSY" not in aut_txt
    assert "Legacy step-ID collision detected across 2 conversations" in aut_txt
    assert "logprobs=unavailable (gamma_ID=0)" in aut_txt

    diff_txt = hud.format_item_diff("AGY-STEP-142")
    assert "OPERATIONAL TRACE COMPARISON: AGY-STEP-142" in diff_txt
    assert "268,460 (98.2%)" in diff_txt
    assert "1,457" in diff_txt

    cells = hud.radar_cells()
    assert cells[0]["status"] == "operational"

    # 3. 4-face Discordance TokenFlipMachine opens on Face 1 (Telemetry) for operational traces
    tf = build_discordance_token("AGY-STEP-142", hud.item_diff("AGY-STEP-142"), aut)
    assert tf.face_count == 4
    assert tf.active_index == 1  # Operational Telemetry face
    assert "98.2%" in "\n".join(tf.active_face.body_lines)
    # Left-Click -> Face 2 (Distributional Geometry with honest logprobs unavailable note)
    f2 = tf.left_click()
    assert f2.face_id == "geometry"
    assert "logprobs_available=false" in "\n".join(f2.body_lines)
    # Radial select -> Face 3 (Immutable SHA-384)
    f3 = tf.radial_select(3)
    assert f3.face_id == "immutable"
    assert tf.verify_invariants() is True

    # 4. End-to-end AgyTranscriptTap poll emits conversation-scoped IDs + step_delta
    brain = tmp_path / "brain"
    log_dir = brain / conv_a / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    tp = log_dir / "transcript.jsonl"
    tp.write_text(
        "\n".join([
            json.dumps({"type": "USER_INPUT", "created_at": "2026-12-30T11:00:00Z"}),
            json.dumps(dict(line_a, step_index=141, created_at="2026-12-30T11:18:40Z")),
            json.dumps(dict(line_a, step_index=142, created_at="2026-12-30T11:18:51Z")),
        ]) + "\n",
        encoding="utf-8",
    )
    tap = AgyTranscriptTap(brain_root=brain, initial_tail_steps=5)
    evs = tap.poll(explicit_conv_id=conv_a)
    assert len(evs) == 2
    assert evs[0]["item_id"] == "AGY-6aa5e51b-STEP-141"
    assert evs[1]["item_id"] == "AGY-6aa5e51b-STEP-142"
    assert evs[1]["latency_kind"] == "step_delta"
    assert abs(evs[1]["latency_ms"] - 11_000.0) < 1.0
