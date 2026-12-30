"""Accessible Terminal `/config` CLI & Antigravity Lifecycle Hook Runner for GEM Lume.

Shares `~/.config/caustic/preferences.json` (`lume_accessibility`) and the local
UNIX control socket (`~/.cache/caustic/lume_ctl.sock`) with GEM Workbench so terminal
changes apply live in GEM and every utterance, config update, dictation, and voice
audit streams directly into GEM's `Live` inspect panel (`$GEM_SESSION`).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

from .lume_accessibility import (
    EQ_CURVE_GAINS,
    EQ_CURVE_SPECS,
    FAMILY_LABELS,
    FX_KEY_TO_ID,
    FX_PRESET_SPECS,
    ZOE_SPECIAL_QUICK_VOICES,
    LumeAccessibilityEngine,
    audit_lume_voices,
    load_lume_prefs,
    resolve_voice_shortcut,
    send_control_command,
)


def _bool_arg(val: str) -> bool:
    low = str(val or "").strip().lower()
    if low in ("1", "true", "on", "yes", "enable", "enabled"):
        return True
    if low in ("0", "false", "off", "no", "disable", "disabled"):
        return False
    raise ValueError(f"Expected on/off boolean, got: {val!r}")


def _extract_last_assistant_reply(transcript_path: str | Path) -> str:
    """Extract the most recent assistant visible text reply from an Antigravity transcript.jsonl."""
    p = Path(str(transcript_path or "")).expanduser()
    if not p.is_file():
        return ""
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for raw in reversed(lines[-80:]):
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        # Handle common transcript shapes (role=assistant/model, text, content, message, response)
        role = str(obj.get("role") or obj.get("author") or obj.get("type") or "").lower()
        if role in ("assistant", "model", "agent", "cortex_step_type_planner_response", "planner_response"):
            for key in ("text", "response", "content", "message", "output"):
                val = obj.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
                if isinstance(val, list):
                    parts = [
                        str(it.get("text") or "")
                        for it in val
                        if isinstance(it, dict) and str(it.get("text") or "").strip()
                    ]
                    if parts:
                        return "\n".join(parts).strip()
        # Nested plannerResponse / response field
        pr = obj.get("plannerResponse") or obj.get("planner_response")
        if isinstance(pr, dict):
            for key in ("response", "modifiedResponse", "text"):
                val = pr.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
    return ""


def _interactive_config_menu(eng: LumeAccessibilityEngine) -> int:
    """Plain-ASCII, screen-reader-friendly interactive terminal `/config` menu."""
    while True:
        snap = eng.status_snapshot()
        print("\n=== GEM Lume Accessibility /config (Nuclide Research |||) ===")
        print(f"  Master Lume:   {'ON' if snap['enabled'] else 'OFF'}")
        print(f"  Zoe Special:   {'ACTIVE' if snap['zoe_special_active'] else 'off'} (Active Voice: {snap['voice_id']})")
        print(f"  FX / EQ:       fx={snap['effect']} | curve={snap['eq_curve']} | 3D={snap['spatial_3d']} | bands={snap['eq_bands']}")
        print(f"  Prosody:       rate={snap['rate_pct']:+d}% | pitch={snap['pitch_hz']:+d}Hz | vol={snap['volume_pct']:+d}% | mode={snap['verbosity']}")
        print(f"  Live Voice:    auto_read_ai={snap['auto_read_ai_replies']} | explain_cards={snap['auto_read_explain_cards']} | barge_in={snap['barge_in_on_input']} | captions={snap['high_contrast_captions']}")
        print(f"  Engine:        C99={snap['dsp']['native_c99']} | Warm :8779={'READY' if snap['warm_8779_online'] else 'standby'} | Voices={snap['voice_catalog_count']}")
        print("-------------------------------------------------------------")
        print("  1) Toggle Master Lume ON/OFF")
        print("  2) Activate Zoe Special Setting (Zoe Signature Studio)")
        print("  3) Pick Voice (browse / search all 120+ plugged-in voices)")
        print("  4) Choose Studio FX (all 11 presets) or EQ Curve (all 9)")
        print("  5) Adjust Speed / Pitch / Reading Mode (plain/concise/full)")
        print("  6) Toggle Auto-Read AI Replies (Live Voice Mode)")
        print("  7) Test Voice Aloud Now")
        print("  8) Stop Speaking (O(1) Preempt)")
        print("  9) Run Full Multi-Backend Voice Audit -> GEM Live Panel")
        print("  0) Exit")
        try:
            choice = input("Select [0-9]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("")
            return 0

        if choice == "0" or choice.lower() in ("q", "quit", "exit"):
            return 0
        if choice == "1":
            eng.update_prefs({"enabled": not eng.prefs.get("enabled", False)}, reason="cli_menu_toggle")
            send_control_command({"cmd": "reload"})
        elif choice == "2":
            print("Zoe Quick Voices:")
            for idx, (vid, lbl) in enumerate(ZOE_SPECIAL_QUICK_VOICES, start=1):
                print(f"  {idx}) {lbl} [{vid}]")
            pick = input("Choose [1-4, Enter=keep current]: ").strip()
            vid = None
            if pick.isdigit() and 1 <= int(pick) <= len(ZOE_SPECIAL_QUICK_VOICES):
                vid = ZOE_SPECIAL_QUICK_VOICES[int(pick) - 1][0]
            eng.activate_zoe_special(voice_id=vid, enable_lume=True)
            send_control_command({"cmd": "reload"})
        elif choice == "3":
            q = input("Search voice (blank=show first 25): ").strip()
            matches = eng.list_voices(query=q)
            for idx, v in enumerate(matches[:25], start=1):
                tag = "LOCAL" if v.is_local else "CLOUD"
                sc = f" (shortcut: {v.shortcut})" if v.shortcut else ""
                print(f"  {idx:2d}) {v.id:<30} [{tag:<5}] {v.display_name}{sc}")
            pick = input("Enter number, voice ID, or custom kokoro blend (blank=cancel): ").strip()
            if pick:
                if pick.isdigit() and 1 <= int(pick) <= min(25, len(matches)):
                    target = matches[int(pick) - 1].id
                else:
                    res = resolve_voice_shortcut(pick, eng.list_voices())
                    target = res.id if res else pick
                eng.update_prefs({"use_zoe_special": False, "voice_id": target, "enabled": True}, reason="cli_menu_voice")
                send_control_command({"cmd": "reload"})
        elif choice == "4":
            print("Studio FX:", ", ".join(k for _i, k, _l, _d in FX_PRESET_SPECS))
            fx_in = input("FX key (blank=skip): ").strip()
            if fx_in in FX_KEY_TO_ID:
                if eng.prefs.get("use_zoe_special"):
                    eng.update_prefs({"zoe_special": {"effect": fx_in}}, reason="cli_menu_fx")
                else:
                    eng.update_prefs({"effect": fx_in}, reason="cli_menu_fx")
            print("EQ Curves:", ", ".join(k for _i, k, _l, _g in EQ_CURVE_SPECS))
            eq_in = input("EQ curve key (blank=skip): ").strip()
            if eq_in in EQ_CURVE_GAINS:
                upd = {"eq_curve": eq_in, "eq_bands": list(EQ_CURVE_GAINS[eq_in])}
                if eng.prefs.get("use_zoe_special"):
                    eng.update_prefs({"zoe_special": upd}, reason="cli_menu_eq")
                else:
                    eng.update_prefs(upd, reason="cli_menu_eq")
            send_control_command({"cmd": "reload"})
        elif choice == "5":
            r_in = input("Speed % (-40..+40, blank=skip): ").strip()
            m_in = input("Reading mode (plain / concise / full, blank=skip): ").strip().lower()
            upd: dict[str, Any] = {}
            if r_in and (r_in.lstrip("+-").isdigit()):
                if eng.prefs.get("use_zoe_special"):
                    upd["zoe_special"] = {"rate_pct": int(r_in)}
                else:
                    upd["rate_pct"] = int(r_in)
            if m_in in ("plain", "concise", "full"):
                upd["verbosity"] = m_in
            if upd:
                eng.update_prefs(upd, reason="cli_menu_prosody")
                send_control_command({"cmd": "reload"})
        elif choice == "6":
            cur = bool(eng.prefs.get("auto_read_ai_replies", False))
            eng.update_prefs({"enabled": True, "auto_read_ai_replies": not cur}, reason="cli_menu_auto_read")
            send_control_command({"cmd": "reload"})
        elif choice == "7":
            txt = "Hello from GEM Lume Accessibility. All local C99 equalizer bands and Live inspect receipts are active."
            if not send_control_command({"cmd": "speak", "text": txt, "source": "cli_test", "force": True}):
                eng.speak(txt, source="cli_test", force=True, blocking=True)
        elif choice == "8":
            send_control_command({"cmd": "stop", "reason": "cli_menu_stop"})
            eng.preempt(reason="cli_menu_stop")
        elif choice == "9":
            rep = audit_lume_voices(probe_all_116=False, emit_live=True, on_progress=print)
            print(f"Audit complete: {rep['probes_passed']}/{rep['probes_run']} passed, {len(rep['bugs'])} bugs.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gem-lume",
        description="GEM Lume Accessibility & Zoe Signature Studio terminal /config CLI",
    )
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("config", help="Open screen-reader-friendly interactive terminal /config menu")

    p_st = sub.add_parser("status", help="Show active Lume accessibility status")
    p_st.add_argument("--json", action="store_true")

    sub.add_parser("on", help="Enable Lume Accessibility")
    sub.add_parser("off", help="Disable Lume Accessibility")

    p_zoe = sub.add_parser("zoe", help="Activate Zoe's Dedicated Special Setting (optional quick voice override)")
    p_zoe.add_argument("voice", nargs="?", default=None)
    sub.add_parser("zoe-save", help="Lock current voice, EQ, and FX into Zoe's Special Setting")

    p_vs = sub.add_parser("voices", help="List all 120+ plugged-in Lume voices")
    p_vs.add_argument("--family", default="all", choices=list(FAMILY_LABELS.keys()))
    p_vs.add_argument("--search", default="")
    p_vs.add_argument("--json", action="store_true")

    p_v = sub.add_parser("voice", help="Select any of Lume's 120+ voices by ID or shortcut")
    p_v.add_argument("name")

    p_bl = sub.add_parser("blend", help="Set a live Kokoro multi-voice blend (e.g. af_nicole:50,am_michael:50)")
    p_bl.add_argument("recipe")

    p_fx = sub.add_parser("fx", help="Set Studio FX preset (all 11 Lume presets)")
    p_fx.add_argument("preset", choices=list(FX_KEY_TO_ID.keys()))

    p_eq = sub.add_parser("eq", help="Apply named EQ curve or 5 comma-separated dB values")
    p_eq.add_argument("spec")

    p_rt = sub.add_parser("rate", help="Set speaking speed percent (-40..+40)")
    p_rt.add_argument("pct", type=int)

    p_pt = sub.add_parser("pitch", help="Set pitch offset Hz (-12..+12)")
    p_pt.add_argument("hz", type=int)

    p_vol = sub.add_parser("volume", help="Set volume gain percent (-50..+25)")
    p_vol.add_argument("pct", type=int)

    p_md = sub.add_parser("mode", help="Set spoken reading mode")
    p_md.add_argument("verbosity", choices=["plain", "concise", "full"])

    p_ar = sub.add_parser("auto-read", help="Toggle Live Voice Mode (auto-read AI replies)")
    p_ar.add_argument("state")

    p_cap = sub.add_parser("captions", help="Toggle high-contrast live captions")
    p_cap.add_argument("state")

    p_sp3 = sub.add_parser("spatial", help="Toggle Zoe 3D Binaural HRTF spatializer")
    p_sp3.add_argument("state")

    p_sp = sub.add_parser("speak", help="Read text aloud via Lume and log SHA-384 receipt to Live panel")
    p_sp.add_argument("text", nargs="*")
    p_sp.add_argument("--voice", default=None)
    p_sp.add_argument("--mode", default=None, choices=["plain", "concise", "full"])
    p_sp.add_argument("--no-audio", action="store_true")
    p_sp.add_argument("--force", action="store_true", default=True)
    p_sp.add_argument("--json", action="store_true")

    sub.add_parser("stop", help="Instant O(1) barge-in stop")
    sub.add_parser("pause", help="Toggle Pause / Resume")

    p_dic = sub.add_parser("dictate", help="Record local PipeWire mic -> C99 Audio VPIN -> Whisper :8767")
    p_dic.add_argument("--seconds", type=float, default=4.0)
    p_dic.add_argument("--json", action="store_true")

    p_aud = sub.add_parser("audit", help="Run multi-backend voice audit -> GEM Live inspect panel")
    p_aud.add_argument("--all-116", action="store_true", help="Synthesize every single catalog voice instead of representative family probes")
    p_aud.add_argument("--no-live-panel", action="store_true")
    p_aud.add_argument("--json", action="store_true")

    p_ch = sub.add_parser("chime", help="Play or synthesize an ear-safe Bell 202 1200-baud telemetry chime")
    p_ch.add_argument("preset", nargs="?", default="bell202", choices=["bell202", "ack", "aprs", "commit", "escalate", "veto"])
    p_ch.add_argument("--text", default=None, help="Optional custom UTF-8 payload for AX.25 Bell 202 burst")
    p_ch.add_argument("--out", default=None, help="Optional output WAV path")
    p_ch.add_argument("--no-audio", action="store_true")
    p_ch.add_argument("--json", action="store_true")

    # Antigravity CLI lifecycle hooks (strict protojson `{}` fail-open output)
    sub.add_parser("hook-stop", help="Antigravity Stop hook: auto-read finished AI reply when enabled")
    sub.add_parser("hook-pre-invocation", help="Antigravity PreInvocation hook: O(1) barge-in stop on new prompt")

    args = parser.parse_args(argv)

    # Fast path for lifecycle hooks (< 15 ms, zero blocking!)
    if args.cmd == "hook-pre-invocation":
        try:
            raw_in = sys.stdin.read()
            payload = json.loads(raw_in) if raw_in.strip() else {}
            if isinstance(payload, dict) and int(payload.get("invocationNum", 0)) == 0:
                prefs = load_lume_prefs()
                if prefs.get("enabled") and prefs.get("barge_in_on_input", True):
                    send_control_command({"cmd": "stop", "reason": "agy_pre_invocation_barge_in"}, timeout=0.25)
        except Exception:
            pass
        print("{}")
        return 0

    if args.cmd == "hook-stop":
        try:
            raw_in = sys.stdin.read()
            payload = json.loads(raw_in) if raw_in.strip() else {}
            prefs = load_lume_prefs()
            if (
                isinstance(payload, dict)
                and prefs.get("enabled")
                and prefs.get("auto_read_ai_replies")
                and str(payload.get("terminationReason") or "NO_TOOL_CALL") == "NO_TOOL_CALL"
            ):
                reply = _extract_last_assistant_reply(str(payload.get("transcriptPath") or ""))
                if reply:
                    sent = send_control_command(
                        {"cmd": "speak", "text": reply[:2400], "source": "agy_stop_hook", "force": False},
                        timeout=0.35,
                    )
                    if not sent:
                        # Spawn detached non-blocking speaker so the CLI Stop hook never stalls
                        exe = Path.home() / "bin" / "gem-lume"
                        if exe.is_file():
                            subprocess.Popen(
                                [str(exe), "speak", "--", reply[:1600]],
                                stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                start_new_session=True,
                            )
        except Exception:
            pass
        print("{}")
        return 0

    eng = LumeAccessibilityEngine()

    if args.cmd in (None, "config"):
        return _interactive_config_menu(eng)

    if args.cmd == "status":
        snap = eng.status_snapshot()
        if args.json:
            print(json.dumps(snap, indent=2))
        else:
            print(f"Lume Accessibility: {'ON' if snap['enabled'] else 'OFF'}")
            print(f"Active Voice:       {snap['voice_id']} (Zoe Special: {snap['zoe_special_active']})")
            print(f"Studio FX / EQ:     {snap['effect']} / {snap['eq_curve']} {snap['eq_bands']} (3D={snap['spatial_3d']})")
            print(f"Prosody / Mode:     rate={snap['rate_pct']:+d}% pitch={snap['pitch_hz']:+d}Hz vol={snap['volume_pct']:+d}% mode={snap['verbosity']}")
            print(f"Live Voice / Caps:  auto_read={snap['auto_read_ai_replies']} explain={snap['auto_read_explain_cards']} captions={snap['high_contrast_captions']}")
            print(f"C99 DSP / Catalog:  native_c99={snap['dsp']['native_c99']} ({snap['dsp']['build_hash']}) | warm_8779={snap['warm_8779_online']} | voices={snap['voice_catalog_count']}")
        return 0

    if args.cmd == "on":
        eng.update_prefs({"enabled": True}, reason="cli_on")
        send_control_command({"cmd": "reload"})
        print("Lume Accessibility enabled.")
        return 0

    if args.cmd == "off":
        send_control_command({"cmd": "stop", "reason": "cli_off"})
        eng.update_prefs({"enabled": False}, reason="cli_off")
        send_control_command({"cmd": "reload"})
        print("Lume Accessibility disabled.")
        return 0

    if args.cmd == "zoe":
        vid = args.voice
        if vid:
            res = resolve_voice_shortcut(vid, eng.list_voices())
            vid = res.id if res else vid
        eng.activate_zoe_special(voice_id=vid, enable_lume=True)
        send_control_command({"cmd": "reload"})
        eff = eng.active_voice_settings()
        print(f"Zoe Signature Studio active: voice={eff['voice_id']}, fx={eff['effect']}, 3D={eff['spatial_3d']}.")
        return 0

    if args.cmd == "zoe-save":
        eng.save_current_to_zoe_special()
        send_control_command({"cmd": "reload"})
        print("Saved current tuning into Zoe Signature Studio.")
        return 0

    if args.cmd == "voices":
        items = eng.list_voices(family=args.family, query=args.search)
        if args.json:
            print(json.dumps([v.to_dict() for v in items], indent=2))
        else:
            print(f"Found {len(items)} Lume voices (family={args.family}):")
            for v in items:
                tag = "LOCAL" if v.is_local else "CLOUD"
                sc = f" [{v.shortcut}]" if v.shortcut else ""
                print(f"  {v.id:<32} {tag:<5} {v.family:<14} {v.locale:<7} {v.display_name}{sc}")
        return 0

    if args.cmd == "voice":
        res = resolve_voice_shortcut(args.name, eng.list_voices())
        target = res.id if res else args.name
        eng.update_prefs({"use_zoe_special": False, "voice_id": target, "enabled": True}, reason="cli_voice")
        send_control_command({"cmd": "reload"})
        print(f"Active Lume voice set to: {target}")
        return 0

    if args.cmd == "blend":
        recipe = args.recipe.strip()
        if not recipe.lower().startswith("kokoro:"):
            recipe = "kokoro:" + recipe
        eng.update_prefs({"use_zoe_special": False, "voice_id": recipe, "enabled": True}, reason="cli_blend")
        send_control_command({"cmd": "reload"})
        print(f"Active Kokoro live blend set to: {recipe}")
        return 0

    if args.cmd == "fx":
        if eng.prefs.get("use_zoe_special"):
            eng.update_prefs({"zoe_special": {"effect": args.preset}}, reason="cli_fx")
        else:
            eng.update_prefs({"effect": args.preset}, reason="cli_fx")
        send_control_command({"cmd": "reload"})
        print(f"Studio FX set to: {args.preset}")
        return 0

    if args.cmd == "eq":
        spec = args.spec.strip()
        if spec in EQ_CURVE_GAINS:
            upd = {"eq_curve": spec, "eq_bands": list(EQ_CURVE_GAINS[spec])}
        else:
            parts = [float(x.strip()) for x in spec.split(",")]
            if len(parts) != 5:
                print("Expected EQ curve name or 5 comma-separated dB gains.", file=sys.stderr)
                return 2
            upd = {"eq_curve": "custom", "eq_bands": parts}
        if eng.prefs.get("use_zoe_special"):
            eng.update_prefs({"zoe_special": upd}, reason="cli_eq")
        else:
            eng.update_prefs(upd, reason="cli_eq")
        send_control_command({"cmd": "reload"})
        print(f"EQ updated: {upd}")
        return 0

    if args.cmd in ("rate", "pitch", "volume"):
        key_map = {"rate": ("rate_pct", args.pct), "pitch": ("pitch_hz", args.hz), "volume": ("volume_pct", args.pct)}
        k, val = key_map[args.cmd]
        if eng.prefs.get("use_zoe_special"):
            eng.update_prefs({"zoe_special": {k: val}}, reason=f"cli_{args.cmd}")
        else:
            eng.update_prefs({k: val}, reason=f"cli_{args.cmd}")
        send_control_command({"cmd": "reload"})
        print(f"Updated {k}={val}")
        return 0

    if args.cmd == "mode":
        eng.update_prefs({"verbosity": args.verbosity}, reason="cli_mode")
        send_control_command({"cmd": "reload"})
        print(f"Reading mode set to: {args.verbosity}")
        return 0

    if args.cmd in ("auto-read", "captions", "spatial"):
        bval = _bool_arg(args.state)
        if args.cmd == "auto-read":
            upd = {"auto_read_ai_replies": bval}
            if bval:
                upd["enabled"] = True
            eng.update_prefs(upd, reason="cli_auto_read")
        elif args.cmd == "captions":
            eng.update_prefs({"high_contrast_captions": bval}, reason="cli_captions")
        else:
            if eng.prefs.get("use_zoe_special"):
                eng.update_prefs({"zoe_special": {"spatial_3d": bval}}, reason="cli_spatial")
            else:
                eng.update_prefs({"spatial_3d": bval}, reason="cli_spatial")
        send_control_command({"cmd": "reload"})
        print(f"Updated {args.cmd} -> {bval}")
        return 0

    if args.cmd == "speak":
        txt = " ".join(args.text).strip() if args.text else sys.stdin.read().strip()
        if not txt:
            return 0
        if not args.no_audio and not args.json:
            sent = send_control_command(
                {"cmd": "speak", "text": txt, "voice_id": args.voice, "verbosity": args.mode, "source": "cli_speak", "force": True},
                timeout=0.5,
            )
            if sent and sent.get("ok"):
                print(f"Dispatched to live GEM Lume engine ({sent.get('voice_id')}).")
                return 0
        res = eng.speak(
            txt,
            source="cli_speak",
            voice_override=args.voice,
            verbosity_override=args.mode,
            force=bool(args.force),
            blocking=True,
            no_audio=bool(args.no_audio),
        )
        if args.json:
            print(json.dumps(res, indent=2, default=str))
        else:
            print(f"Spoke via {res.get('voice_id')} ({res.get('backend')}, TTFA={res.get('ttfa_ms')} ms, dur={res.get('audio_duration_s')}s)")
        return 0

    if args.cmd == "stop":
        r = send_control_command({"cmd": "stop", "reason": "cli_stop"})
        if r is None:
            r = eng.preempt(reason="cli_stop")
        print(json.dumps(r))
        return 0

    if args.cmd == "pause":
        r = send_control_command({"cmd": "pause"})
        print(json.dumps(r or {"ok": False, "reason": "no_live_gem_engine"}))
        return 0

    if args.cmd == "dictate":
        res = eng.dictate_once(seconds=args.seconds)
        if args.json:
            print(json.dumps(res, indent=2, default=str))
        elif res.get("ok"):
            print(res.get("transcript", ""))
        else:
            print(res.get("error") or "Dead mic vetoed by Audio VPIN.", file=sys.stderr)
            return 1
        return 0

    if args.cmd == "audit":
        rep = audit_lume_voices(
            probe_all_116=bool(args.all_116),
            emit_live=not bool(args.no_live_panel),
            on_progress=(None if args.json else print),
        )
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            print(
                f"\n=== LUME VOICE AUDIT SUMMARY ===\n"
                f"Catalog: {rep['catalog_total_voices']} voices | Probes: {rep['probes_passed']}/{rep['probes_run']} PASS | "
                f"C99 FX: {rep['fx_verified']}/{rep['fx_total']} PASS | Bugs: {len(rep['bugs'])} ({rep['elapsed_s']}s)"
            )
            if rep["bugs"]:
                print("\nReported Bugs:")
                for b in rep["bugs"]:
                    print(f"  [{b['severity']}] {b['voice_id']} ({b['family']} / {b['defect_code']}): {b['error']}")
        return 0

    if args.cmd == "chime":
        from .bell202_burst import synthesize_bell202_chime

        res = synthesize_bell202_chime(
            args.preset,
            text=args.text,
            out_wav=(Path(args.out) if args.out else None),
            play=(not bool(args.no_audio)),
        )
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(
                f"Lume Bell 202 chime [{res['preset']}]: {res['duration_ms']} ms -> {res['wav_path']} "
                f"(played={res['played']}, sha384={res.get('wav_sha384', '')})"
            )
        return 0 if res.get("ok") else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
