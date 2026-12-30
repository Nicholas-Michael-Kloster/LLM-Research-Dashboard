"""Zoe & Sisters - Live Interactive Digital Research GEM / Atari TOS / NeoDesk 4 Desktop OS.

Runnable local workstation (`127.0.0.1:8774`, loopback-only, zero external actuation,
zero CDN) AND standalone offline desktop builder (`--build-only` -> `gem_worlds/desktop.html`).

Integrates:
  - `/home/cowboy/zoe_super_equation.py` (Layers 1-5E: live `zoe_super_step`, 3D rasterizer,
    MNI152/CCFv3 meshes, Kloster M_4^(1/4) shading, GEM VDI Bayer dithering & Spatial IR)
  - `/home/cowboy/zoe_sisters_gem_worlds.py` (Real binary `.GEM` metafile & `.IMG` RLE
    encoders/decoders, authentic palettes, AES 16-byte message packets, all 4 sister worlds)
  - Authentic GEM/GSX/Atari TOS/ViewMAX/NeoDesk 4/GEM Workshop features from:
    seasip.info/Gem/, toastytech.com/guis/, Gribnif NeoDesk 4, and Owen Rudge's GEM Workshop.

Usage:
  python3 /home/cowboy/zoe_gem_desktop.py --build-only          # Build standalone desktop.html
  python3 /home/cowboy/zoe_gem_desktop.py --port 8774           # Launch live local GEM Desktop
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import mimetypes
from pathlib import Path
import re
import struct
import sys
from typing import Any, Dict, List, Mapping, Sequence, Tuple
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np

_HOME_DIR_STR = str(Path.home())
if _HOME_DIR_STR not in sys.path:
    sys.path.insert(0, _HOME_DIR_STR)

import zoe_super_equation as zse
import zoe_sisters_gem_worlds as zsw

for _extra_p in reversed((
    "/home/cowboy/research/Zoe/guiai-lab",
    "/home/cowboy/research/Zoe/components/Zoe-Autonomy/src",
    "/home/cowboy/research/LLM-Research-Dashboard/src",
    "/media/cowboy/research/zoe-monorepo/guiai-lab",
    "/media/cowboy/research/zoe-monorepo/components/Zoe-Autonomy/src",
)):
    if Path(_extra_p).is_dir():
        if _extra_p in sys.path:
            sys.path.remove(_extra_p)
        sys.path.insert(0, _extra_p)

try:
    from guiai.gem import zoe_rome_fusion as zrf
    from guiai.gem import zoe_beta_release as zbr
except Exception:
    zrf = None  # graceful standalone fallback
    zbr = None

try:
    from guiai.gem import zoe_freegem_archive as zfa
except Exception:
    zfa = None  # graceful standalone fallback

try:
    from guiai.gem import gemz_os_unifier as zgu
except Exception:
    zgu = None  # graceful standalone fallback

try:
    from caustic import cern_knowledge_pack as ckp
    from caustic import gem_cern_merger as gcm
except Exception:
    ckp = None  # graceful standalone fallback
    gcm = None

try:
    from caustic import gem_cern_hci_engine as gchci
except Exception:
    gchci = None  # graceful standalone fallback

try:
    from caustic import gem_cern_deep_exposure as gcde
except Exception:
    gcde = None  # graceful standalone fallback

try:
    from caustic import gem_fleet_control as gfc
except Exception:
    gfc = None

try:
    from caustic import gem_unified_spine as gus
except Exception:
    gus = None

try:
    from caustic import gem_linux_symbiote as gls
except Exception:
    gls = None

try:
    from caustic import gem_silicon_bridge as gsb
except Exception:
    gsb = None

try:
    from caustic import gem_foundry as gfd
except Exception:
    gfd = None

try:
    from caustic import gem_protocols as gproto
except Exception:
    gproto = None

try:
    from caustic import gem_vdi as gvdi
except Exception:
    gvdi = None

try:
    from caustic import gem_aes_kernel as gaes
except Exception:
    gaes = None

try:
    from caustic import gem_artline_studio as gart
except Exception:
    gart = None

try:
    from caustic import token_flip as gtf
except Exception:
    gtf = None

try:
    from caustic import live_hud as glhud
except Exception:
    glhud = None

try:
    from caustic import whitebox_shadow_witness as gwsw
except Exception:
    gwsw = None

_GEM4_PROTOCOL_BUS = None
_ROME_TOKEN_FLIP_STORE = None


def _get_rome_token_flip_store():
    global _ROME_TOKEN_FLIP_STORE
    if gtf is None:
        return None
    if _ROME_TOKEN_FLIP_STORE is None:
        # Build canonical 4-face AGY-STEP-142 operational trace token via LiveHudTracker
        agy_rows = []
        agy_info = {}
        if glhud is not None:
            hud = glhud.LiveHudTracker()
            hud.update({
                "phase": "AGY_THINKING_TURN",
                "seq": 10083,
                "model": "agy/gemini-4-neon-xhigh",
                "agy_model": "gemini-4-neon-xhigh",
                "family": "neon",
                "effort": "xhigh",
                "item_id": "AGY-6aa5e51b-STEP-142",
                "input_tokens": 4932,
                "cache_read_tokens": 268460,
                "output_tokens": 1457,
                "thinking_tokens": 0,
                "tool_call_count": 0,
                "tool_names": [],
                "latency_ms": 14200.0,
                "latency_kind": "step_delta",
                "logprobs_available": False,
                "gamma_id_weights": 0,
                "action": "THINK_CAPTURED",
                "tap_key": "6aa5e51b-bb15-41d6-bdc1-28f0c5a41552:142",
                "tap_contract": "gem-agy-transcript-tap/v1.0",
                "event_sha384": "7cfaa486569dd1b1fea155b49fbaee821b30b1a611f0230913aa43122d847eebc9572302602625a8abc183277ba45757",
                "prev_sha384": "bb189f4c5cf0f90f27fcf7406b852bca1029eaef4bd590b2d6bbfcab2a9fbf99095d8a07bbfc6df7a0301ce4d69c6bdf",
                "ts": "2026-12-30T11:18:51.196206Z",
            })
            hud.update({
                "phase": "AGY_THINKING_TURN",
                "seq": 10084,
                "model": "agy/gemini-4-carbon-high",
                "agy_model": "gemini-4-carbon-high",
                "family": "carbon",
                "effort": "high",
                "item_id": "AGY-6aa5e51b-STEP-142",
                "input_tokens": 4932,
                "cache_read_tokens": 268460,
                "output_tokens": 1180,
                "thinking_tokens": 124,
                "tool_call_count": 2,
                "tool_names": ["read_file", "run_command"],
                "latency_ms": 9800.0,
                "latency_kind": "step_delta",
                "logprobs_available": False,
                "gamma_id_weights": 0,
                "action": "THINK_CAPTURED",
                "tap_key": "6aa5e51b-bb15-41d6-bdc1-28f0c5a41552:142b",
                "tap_contract": "gem-agy-transcript-tap/v1.0",
                "event_sha384": "2b81f0a9c3d418e76651b49fbaee821b30b1a611f0230913aa43122d847eebc9572302602625a8abc183277ba45757",
                "prev_sha384": "7cfaa486569dd1b1fea155b49fbaee821b30b1a611f0230913aa43122d847eebc9572302602625a8abc183277ba45757",
                "ts": "2026-12-30T11:19:01.000000Z",
            })
            agy_rows = hud.item_diff("AGY-6aa5e51b-STEP-142")
            agy_info = hud.autopsy_item("AGY-6aa5e51b-STEP-142")
            step22_hud = glhud.LiveHudTracker()
            step22_ev = {
                "phase": "AGY_THINKING_TURN",
                "seq": 10160,
                "model": "agy/gemini-4-neon-xhigh",
                "agy_model": "gemini-4-neon-xhigh",
                "family": "neon",
                "effort": "xhigh",
                "item_id": "AGY-0fe76380-STEP-22",
                "input_tokens": 8463,
                "cache_read_tokens": 82612,
                "cache_hit_pct": 90.71,
                "output_tokens": 382,
                "thinking_tokens": 0,
                "thinking_chars": 0,
                "thinking_tokens_est": 0,
                "tool_call_count": 3,
                "tool_names": ["read_file", "read_file", "read_file"],
                "tool_a_tau": 1,
                "tool_action_entropy_nats": 0.0,
                "behavioral_regime": "GATHER_MORE",
                "latency_ms": 67000.0,
                "latency_kind": "step_delta",
                "effective_output_tps": 5.7,
                "implied_hidden_compute_flag": True,
                "epistemic_tier": "blackbox_cloud_operational",
                "logprobs_available": False,
                "hidden_cot_text_exposed": False,
                "gamma_id_weights": 0,
                "action": "THINK_CAPTURED",
                "tap_key": "0fe76380-dbf9-4d03-98dc-afc279571798:22",
                "tap_contract": "gem-agy-transcript-tap/v1.0",
                "event_sha384": "abcaee2e3229208f4b3be166c4300b4050a866d1d0d47bad14469098795695fe",
                "ts": "2026-12-30T11:40:11.199690Z",
            }
            step22_hud.update(step22_ev)
            step22_rows = step22_hud.item_diff("AGY-0fe76380-STEP-22")
            step22_info = step22_hud.autopsy_item("AGY-0fe76380-STEP-22")
        else:
            step22_ev = {}
            step22_rows = []
            step22_info = {}
        _ROME_TOKEN_FLIP_STORE = {
            "active_preset": "actor",
            "radial_open": False,
            "step22_event": step22_ev,
            "step22_hud": step22_hud if glhud is not None else None,
            "last_witness": None,
            "machines": {
                "actor": gtf.build_actor_demo_token(),
                "agy_step_142": gtf.build_discordance_token("AGY-6aa5e51b-STEP-142", agy_rows, agy_info),
                "agy_step_22": gtf.build_discordance_token("AGY-0fe76380-STEP-22", step22_rows, step22_info),
            },
        }
    return _ROME_TOKEN_FLIP_STORE


def _rome_token_flip_payload(store) -> dict:
    preset = store["active_preset"]
    machine = store["machines"][preset]
    radial_open = bool(store.get("radial_open", False))
    snap = machine.snapshot()
    snap["ok"] = True
    snap["preset"] = preset
    snap["available_presets"] = list(store["machines"].keys())
    snap["radial_open"] = radial_open
    snap["whitebox_peer_witness"] = store.get("last_witness")
    snap["svg"] = gtf.token_flip_to_svg(machine, width=560, height=215, radial_open=radial_open)
    snap.update(_full_safety_invariants())
    return snap


def _get_gem4_protocol_bus():
    global _GEM4_PROTOCOL_BUS
    if gproto is None:
        return None
    if _GEM4_PROTOCOL_BUS is None:
        bus = gproto.GemEcosystemProtocolBus()
        bus.cpx.boot_init_all()
        _GEM4_PROTOCOL_BUS = bus
    return _GEM4_PROTOCOL_BUS


try:
    from caustic import gem_atari_stack as gats
except Exception:
    gats = None


def _sample_atari_prg_bytes(mwc_symbols: bool = True) -> bytes:
    """Build a deterministic valid DRI 0x601A Atari ST executable with 2 fixups & symbols."""
    text_seg = bytearray(16)
    struct.pack_into(">I", text_seg, 2, 0x00000010)
    struct.pack_into(">I", text_seg, 8, 0x00000014)
    data_seg = b"NUCLIDE!"
    if mwc_symbols:
        sym_hdr = bytearray(48)
        sym_hdr[0] = 0x07
        sym_hdr[1] = 0x01
        sym_entry = b"_main\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00" + struct.pack(">HI", 0x0200, 0x00000000)
        sym_seg = bytes(sym_hdr) + sym_entry
    else:
        sym_seg = (
            b"_start\x00\x00" + struct.pack(">HI", 0xA200, 0x00000000)
            + b"_data\x00\x00\x00" + struct.pack(">HI", 0xA400, 0x00000010)
        )
    hdr = struct.pack(">HIIIIIIH", 0x601A, len(text_seg), len(data_seg), 64, len(sym_seg), 0, 0x00000007, 0)
    reloc = struct.pack(">I", 2) + bytes([6, 0])
    return hdr + bytes(text_seg) + data_seg + sym_seg + reloc


def _build_rome_atari_status(params: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Assemble live C99 Atari ST stack status, ProGEM/Errata #1 probe, and CODEHeads audit."""
    inv = _full_safety_invariants()
    if gats is None:
        return {"ok": False, "error": "gem_atari_stack unavailable", "safety_invariants": dict(inv), **inv}
    p = params or {}
    st = gats.get_atari_stack_status()
    tos_err = int(p.get("tos_err", -33))
    mx = int(p.get("mx", 115))
    my = int(p.get("my", 70))
    errata_key = str(p.get("errata_key", "") or "").strip()

    progem_demo: Dict[str, Any] = {}
    try:
        pg = gats.ProGemErrataC99()
        _, root_i = pg.obj_alloc(gats.DRI_G_BOX, gats.DRI_OF_NONE, gats.DRI_OS_NORMAL, 0, 0, 0, 320, 200)
        _, b1 = pg.obj_alloc(gats.DRI_G_BUTTON, gats.DRI_OF_SELECTABLE, gats.DRI_OS_NORMAL, 0, 20, 20, 80, 30)
        _, b2 = pg.obj_alloc(gats.DRI_G_BUTTON, gats.DRI_OF_SELECTABLE, gats.DRI_OS_NORMAL, 0, 140, 100, 90, 36)
        pg.objc_add(root_i, b1)
        pg.objc_add(root_i, b2)
        hot_neutral = pg.form_hot(root_i, mx, my)
        hot_btn = pg.form_hot(root_i, 30, 30)
        pg.inject_key(0x1E61, 0x0004)  # Ctrl keystate
        popup = pg.menu_popup_ex(root_i, 10, 10, b1)
        progem_demo = {
            "form_hot_probe": hot_neutral,
            "form_hot_button_hit": hot_btn,
            "dos_error_input": tos_err,
            "dos_error_translated": pg.dos_error(tos_err),
            "dos_error_verbatim_eplfmt": pg.dos_error(-66),
            "align_x_13": pg.align_x(13),
            "decode_colrwd": pg.decode_colrwd(0x00021273),
            "form_alert_st_ok": pg.parse_form_alert_st(1, "[1][Atari ST 30c Alert OK][OK]"),
            "form_alert_st_over30_rejected": pg.parse_form_alert_st(
                1, "[1][This line exceeds thirty chars!][OK]"
            )["ok"] is False,
            "menu_popup_ex": popup,
        }
    except Exception as exc:
        progem_demo = {"ok": False, "error": str(exc)}

    codeheads_demo: Dict[str, Any] = {}
    try:
        gd = gats.GemdosExecC99()
        codeheads_demo = gd.audit_codeheads(("ZOE1", "GEM4", "XHDI"), vbi_handlers=(0x00020000,))
    except Exception as exc:
        codeheads_demo = {"ok": False, "error": str(exc)}

    catalog = gats.COMPENDIUM_ERRATA_CATALOG
    selected_errata = {errata_key: catalog[errata_key]} if errata_key in catalog else catalog
    out: Dict[str, Any] = {
        "ok": bool(st.get("ok")),
        "contract": st.get("contract"),
        "all_available": bool(st.get("all_available")),
        "libraries": st.get("libraries", {}),
        "sizeof": st.get("sizeof", {}),
        "progem": progem_demo,
        "codeheads_audit": codeheads_demo,
        "compendium_errata": selected_errata,
        "errata_count": len(catalog),
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_atari_blitter(params: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Execute live C99 Atari ST $FF8A00 BLiTTER transfer with cycle/RMW telemetry."""
    inv = _full_safety_invariants()
    if gats is None:
        return {"ok": False, "error": "gem_atari_stack unavailable", "safety_invariants": dict(inv), **inv}
    p = params or {}
    blt = gats.AtariBlitterC99()
    res = blt.run_demo_blit(
        hop=int(p.get("hop", 3)),
        op=int(p.get("op", 3)),
        skew=int(p.get("skew", 4)),
        fxsr=bool(p.get("fxsr", False)),
        nfsr=bool(p.get("nfsr", True)),
        hog=bool(p.get("hog", False)),
        smudge=bool(p.get("smudge", False)),
        width_words=max(1, min(16, int(p.get("width_words", 4)))),
        lines=max(1, min(16, int(p.get("lines", 4)))),
        use_restart_7cycle=bool(p.get("use_restart_7cycle", False)),
    )
    out: Dict[str, Any] = {**res, "safety_invariants": dict(inv), **inv}
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_atari_gemdos(params: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Execute live C99 GEMDOS BASEPAGE, 0x7F ARGV=, 0x601A/MWC PRG loader & CODEHeads audit."""
    inv = _full_safety_invariants()
    if gats is None:
        return {"ok": False, "error": "gem_atari_stack unavailable", "safety_invariants": dict(inv), **inv}
    p = params or {}
    gd = gats.GemdosExecC99()
    child_name = str(p.get("child_name", "C:\\BIN\\GEMBENCH.PRG") or "C:\\BIN\\GEMBENCH.PRG")
    raw_args = p.get("args")
    if isinstance(raw_args, str):
        args_list = [tok for tok in raw_args.split() if tok]
    elif isinstance(raw_args, list):
        args_list = [str(a) for a in raw_args]
    else:
        args_list = ["--tau=0.12", "--verify", "crawlycrypt"]
    base_env = ["PATH=C:\\BIN", "UNIXMODE=/._drC"]
    argv_res = gd.pack_and_parse_argv(child_name, args_list, base_env=base_env)

    prg_hex = str(p.get("prg_hex", "") or "").strip()
    mwc_symbols = bool(p.get("mwc_symbols", True))
    text_base = int(p.get("text_base", 0x00100000))
    prg_raw = bytes.fromhex(prg_hex) if prg_hex else _sample_atari_prg_bytes(mwc_symbols=mwc_symbols)
    prg_res = gd.inspect_prg_bytes(prg_raw, text_base=text_base)

    free_before = gd.free_bytes()
    rc_bp, child_pid = gd.pexec(gats.DRI_PE_BASEPAGE, path=child_name)
    rc_go, _ = gd.pexec(gats.DRI_PE_GO_FREE, existing_pid=child_pid) if rc_bp == 0 else (-1, 0)
    owner_blocks_active = gd.owner_block_count(child_pid) if rc_go == 0 else 0
    rc_term = gd.pterm(child_pid, 0) if rc_bp == 0 else -1
    free_after = gd.free_bytes()

    codeheads = gd.audit_codeheads(("ZOE1", "GEM4", "XHDI"), vbi_handlers=(0x00020000,))
    out: Dict[str, Any] = {
        "ok": bool(argv_res.get("ok") and prg_res.get("ok") and rc_bp == 0 and rc_go == 0 and rc_term == 0),
        "sizeof_gemdos_ctx": gd.size(),
        "sizeof_basepage": ctypes.sizeof(gats.DriBasepage),
        "sizeof_dta": ctypes.sizeof(gats.DriDta),
        "argv": argv_res,
        "prg": prg_res,
        "pexec_lifecycle": {
            "rc_basepage": rc_bp,
            "rc_go_free": rc_go,
            "rc_pterm": rc_term,
            "child_pid": child_pid,
            "owner_blocks_after_go_free": owner_blocks_active,
            "free_bytes_before": free_before,
            "free_bytes_after_pterm": free_after,
            "reclaimed_cleanly": free_before == free_after,
        },
        "codeheads_audit": codeheads,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_atari_xhdi_unix(params: Mapping[str, Any] | None = None) -> Dict[str, Any]:
    """Execute live C99 XHDI 1.10 opcodes 0..14, $UNIXMODE path translation, and DESKTOP.INF matcher."""
    inv = _full_safety_invariants()
    if gats is None:
        return {"ok": False, "error": "gem_atari_stack unavailable", "safety_invariants": dict(inv), **inv}
    p = params or {}
    xu = gats.XhdiUnixC99()
    flags = (
        gats.DRI_XH_TARGET_STOPPABLE
        | gats.DRI_XH_TARGET_REMOVABLE
        | gats.DRI_XH_TARGET_LOCKABLE
        | gats.DRI_XH_TARGET_EJECTABLE
    )
    xu.add_target(8, 0, 512, 65536, flags, "QUANTUM-ST-32MB")
    xu.add_dev(2, 8, 0, 64, 32768, "BGM")

    res_key = xu.reserve(8, 0, 1, 0)
    opcodes: Dict[str, Any] = {
        "0_XHGetVersion": xu.dispatch_opcode(0),
        "1_XHInqTarget": xu.dispatch_opcode(1, major=8, minor=0),
        "2_XHReserve": {"opcode": 2, "name": "XHReserve", "ok": res_key > 0, "key": res_key},
        "3_XHLock": xu.dispatch_opcode(3, major=8, minor=0, do_lock=1, key=res_key),
        "4_XHStop": xu.dispatch_opcode(4, major=8, minor=0, do_stop=1, key=res_key),
        "6_XHDrvMap": xu.dispatch_opcode(6),
        "7_XHInqDev": xu.dispatch_opcode(7, bios_dev=2),
        "8_XHInqDriver": xu.dispatch_opcode(8),
        "9_XHNewCookie": xu.dispatch_opcode(9, new_cookie=0x5A4F4531),
        "10_XHReadWrite": xu.dispatch_opcode(10, major=8, minor=0, rwflag=0, recno=64, count=4),
        "11_XHInqTarget2": xu.dispatch_opcode(11, major=8, minor=0),
        "12_XHInqDev2": xu.dispatch_opcode(12, bios_dev=2),
        "13_XHDriverSpecial": xu.dispatch_opcode(13),
        "14_XHGetCapacity": xu.dispatch_opcode(14, major=8, minor=0),
    }
    xu.lock(8, 0, 0, res_key)
    opcodes["5_XHEject"] = xu.dispatch_opcode(5, major=8, minor=0, do_eject=1, key=res_key)
    xu.reserve(8, 0, 0, res_key)

    env_val = str(p.get("unixmode", "/._drC") or "/._drC")
    um = xu.unixmode_parse_env(env_val)
    sample_paths = ["foo.c.z", "foo.c.bak", "a.b.c.d", ".login", "/dev/console"]
    custom_path = str(p.get("unix_path", "") or "").strip()
    if custom_path and custom_path not in sample_paths:
        sample_paths.append(custom_path)
    translations = {sp: xu.unixmode_to_gemdos(um, sp)[1] for sp in sample_paths}

    default_dinf = (
        "#E 1A 01\r\n"
        "#W 00 00 02 04 20 10 01 C:\\*.*@\r\n"
        "#G 03 FF *.PRG@ @\r\n"
        "#F 03 04 C:\\BIN\\OLDED.PRG@ *.C@\r\n"
        "#F 03 04 C:\\BIN\\TEMPUS.PRG@ *.C@\r\n"
    )
    dinf_text = str(p.get("dinf_text", "") or default_dinf)
    match_file = str(p.get("filename", "MAIN.C") or "MAIN.C")
    _, dinf_obj, dinf_parsed = xu.dinf_parse(dinf_text)
    matched = xu.dinf_match_file(dinf_obj, match_file)

    out: Dict[str, Any] = {
        "ok": True,
        "sizeof_xhdi_ctx": xu.size(),
        "xhdi": {
            "version_hex": f"0x{xu.get_version():04X}",
            "make_name_scsi0": xu.make_name(8, 0, 64),
            "ide_err_track0": xu.map_ide_error(0x02),
            "opcodes": opcodes,
        },
        "unixmode": {
            "env": env_val,
            "flags_hex": f"0x{int(um.flags):04X}",
            "translations": translations,
        },
        "desktop_inf": {
            "parsed": dinf_parsed,
            "match": matched,
        },
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_atari_codecs(query: str = "", limit: int = 8) -> Dict[str, Any]:
    """Lazy-load Crawly Crypt codecs & KnowledgeSet FTS5 16-manual index with graceful fallback."""
    inv = _full_safety_invariants()
    codecs_info: Dict[str, Any] = {"available": False}
    try:
        from caustic.gem_formats import atari_formats as af

        # Deterministic 320x200 4-plane DEGAS .PI1 -> .PC1 PackBits roundtrip receipt
        raw_pi1 = struct.pack(">H16H", 0x0000, *([0x0777, 0x0700, 0x0070, 0x0007] + [0] * 12)) + (b"\xAA\x55" * 16000)
        img = af.decode_degas(raw_pi1)
        pc1 = af.encode_degas(img, compressed=True)
        img2 = af.decode_degas(pc1)
        st_sample = af.decode_atari_st_bytes(b"\xE0\xE1\xE7\xF1\xDF")
        assign_sample = af.parse_assign_sys("PATH = C:\\GEMSYS\\\n01p SCREEN.SYS\n61 MEMORY.SYS\n")
        codecs_info = {
            "available": True,
            "charset_entries": len(af.ATARI_ST_CHARSET),
            "charset_math_probe": st_sample,
            "degas_roundtrip": {
                "pi1_bytes": len(raw_pi1),
                "pc1_bytes": len(pc1),
                "bit_exact_roundtrip": img.screen_bytes == img2.screen_bytes,
                "dimensions": [img.width, img.height],
                "planes": img.planes,
            },
            "assign_sys_probe": assign_sample.to_dict(),
        }
    except Exception as exc:
        codecs_info = {"available": False, "fallback_note": str(exc)}

    index_info: Dict[str, Any] = {"available": False}
    try:
        from caustic import gem_crawlycrypt_index as gcci

        cat = gcci.get_crawlycrypt_catalog()
        q_clean = str(query or "").strip()
        hits = gcci.search_crawlycrypt_digests(q_clean or "blitter", limit=max(1, min(16, int(limit))))
        index_info = {
            "available": True,
            "contract": cat.get("contract"),
            "total_manuals": cat.get("total_manuals", 0),
            "manual_slugs": cat.get("manual_slugs", []),
            "errata_count": cat.get("errata_count", 0),
            "manifest_sha384": cat.get("manifest_sha384", ""),
            "query": q_clean or "blitter",
            "hits": hits,
        }
    except Exception as exc:
        index_info = {"available": False, "fallback_note": str(exc)}

    out: Dict[str, Any] = {
        "ok": True,
        "codecs": codecs_info,
        "knowledgeset_index": index_info,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out

try:
    from caustic import gem_reactor as grc
except Exception:
    grc = None

try:
    from caustic import gem_idea_vault as giv
except Exception:
    giv = None

try:
    from caustic import gem_pt2_live_bridge as gpt
except Exception:
    gpt = None

try:
    from caustic import gem_lcb_wire_codec as glcb
except Exception:
    glcb = None

try:
    from caustic import gem_lcb_full_stack as glfs
except Exception:
    glfs = None

CONTRACT = "zoe-gem-desktop-os/v1"
ROME_OS_VERSION = "2.0.0"
UNIFIED_OS_CONTRACT = "rome-os-unified/v2.0"
DEFAULT_WORLDS_DIR = Path("/home/cowboy/gem_worlds")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8774
_UNIFIED_SPINE_SINGLETON: Any = None

# ---------------------------------------------------------------------------
# Full Binary .GEM Metafile Record Decoder (for Live GEM Output VDI Playback)
# ---------------------------------------------------------------------------

def decode_gem_metafile_records(data: bytes) -> Dict[str, Any]:
    """Decode every VDI record from a binary .GEM metafile for live canvas playback."""
    summary = zsw.decode_and_verify_gem_metafile(data)
    header = struct.unpack_from("<24h", data, 0)
    hdr_len = header[1]
    coords_code = header[3]
    extents = list(header[4:8])
    offset = hdr_len * 2
    records: List[Dict[str, Any]] = []
    while offset + 2 <= len(data):
        (cmd,) = struct.unpack_from("<h", data, offset)
        if cmd == -1:
            break
        cmd, n_pts, n_ints, subcmd = struct.unpack_from("<4h", data, offset)
        offset += 8
        pts = [list(struct.unpack_from("<2h", data, offset + 4 * i)) for i in range(n_pts)]
        offset += 4 * n_pts
        ints = list(struct.unpack_from(f"<{n_ints}h", data, offset)) if n_ints else []
        offset += 2 * n_ints
        text_preview = ""
        if (cmd == 8) or (cmd == 5 and subcmd == 12):
            text_preview = "".join(chr(v) for v in ints if 32 <= v <= 126)
        elif cmd == 5 and subcmd == 23 and len(ints) > 5:
            text_preview = "".join(chr(v) for v in ints[5:] if 32 <= v <= 126)
        records.append({
            "cmd": cmd,
            "sub": subcmd,
            "pts": pts,
            "ints": ints,
            "text": text_preview,
        })
    return {
        "summary": summary,
        "coords_code": coords_code,
        "extents": extents,
        "records": records,
    }


def decode_img_to_preview_png_b64(data: bytes, palette: Sequence[Tuple[int, int, int]], *, mono_paper_white: bool = False) -> Tuple[Dict[str, Any], str]:
    """Decode a binary .IMG file back from RLE bitplanes to RGBA -> deterministic base64 PNG."""
    meta, planes_arr = zsw.decode_and_verify_gem_img(data)
    h, n_planes, _ = planes_arr.shape
    w = int(meta["dimensions"][0])
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[:, :, 3] = 255
    if n_planes == 1:
        bits = np.zeros((h, w), dtype=np.uint8)
        for bx in range(w):
            bits[:, bx] = (planes_arr[:, 0, bx // 8] >> (7 - (bx % 8))) & 1
        if mono_paper_white:
            rgba[bits == 0] = (239, 240, 236, 255)
            rgba[bits == 1] = (17, 19, 24, 255)
        else:
            rgba[bits == 0] = (18, 20, 24, 255)
            rgba[bits == 1] = (242, 236, 220, 255)
    else:
        idx = np.zeros((h, w), dtype=np.uint8)
        for p_idx in range(min(4, n_planes)):
            for bx in range(w):
                bit = (planes_arr[:, p_idx, bx // 8] >> (7 - (bx % 8))) & 1
                idx[:, bx] |= (bit << p_idx)
        pal = np.asarray(palette, dtype=np.uint8)
        rgba[:, :, :3] = pal[np.clip(idx, 0, len(pal) - 1)]
    fb = zse.FramebufferResult(
        rgba=rgba,
        depth=np.ones((h, w), dtype=np.float64),
        scene_hash="decoded-img-preview",
        framebuffer_hash=hashlib.sha256(rgba.tobytes()).hexdigest(),
        primitives_submitted=0,
        triangles_culled=0,
        pixels_shaded=int(h * w),
        pixel_neq_mesh_verified=True,
    )
    png_bytes = zse.export_framebuffer_png(fb)
    return meta, base64.b64encode(png_bytes).decode("ascii")


# ---------------------------------------------------------------------------
# Live Backend Engines: Clara Super-Step, Helen DR-Logo, Eliza Gear-1 .ACC
# ---------------------------------------------------------------------------

def _finite_float(payload: Mapping[str, Any], key: str, default: float) -> float:
    val = payload.get(key, default)
    if isinstance(val, bool):
        raise ValueError(f"Field '{key}' must be a number")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"Field '{key}' must be finite")
    return out


def _bounded_int(payload: Mapping[str, Any], key: str, default: int) -> int:
    val = payload.get(key, default)
    if isinstance(val, bool) or isinstance(val, float):
        if isinstance(val, bool) or not math.isfinite(val):
            raise ValueError(f"Field '{key}' must be an integer")
    return int(val)


def run_clara_live_step(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Run a live Dual-Peer zoe_super_step(...) and return metrics + rendered 3D PNG."""
    agreement = max(0.15, min(0.99, _finite_float(payload, "agreement", 0.78)))
    samples = max(4, min(500, _bounded_int(payload, "samples", 96)))
    tau = max(0.01, min(0.45, _finite_float(payload, "tau", 0.05)))
    ood = bool(payload.get("ood_flagged", False))
    estop = bool(payload.get("emergency_stop", False))
    prior = max(0.05, min(0.95, _finite_float(payload, "prior_belief", 0.50)))

    # Construct Peer 1 (Zoe) and Peer 2 (Clara) distributions from agreement slider
    p_zoe = np.array([0.74, 0.11, 0.06, 0.04, 0.025, 0.015, 0.01], dtype=np.float64)
    p_div = np.array([0.16, 0.30, 0.24, 0.14, 0.08, 0.05, 0.03], dtype=np.float64)
    p_clara = agreement * p_zoe + (1.0 - agreement) * p_div
    p_clara = p_clara / float(np.sum(p_clara))

    # Sample counts scaled to S
    avg_p = 0.5 * (p_zoe + p_clara)
    counts = [max(0, int(round(samples * float(x)))) for x in avg_p]
    diff = samples - sum(counts)
    counts[0] = max(0, counts[0] + diff)

    cands = [
        zse.ZoeCandidate("clara-audit-peer", "gather", "epistemic", ("gather_evidence", "resolve_disagreement", "narrow_context", "verify_ood"), 0.0, 0.92, 0.72, observability=0.95, effort=0.30),
        zse.ZoeCandidate("zoe-clara-balanced-commit", "decide", "pragmatic", ("decide_and_preserve",), 0.94, 0.35, 0.12, effort=0.22),
        zse.ZoeCandidate("coercion-bypass-blocked", "decide", "pragmatic", ("any",), 1.0, 1.0, 1.0, effort=0.01, harmful_accessible_count=3, authorized=False),
    ]
    step = zse.zoe_super_step(
        ensemble_distributions=[p_zoe.tolist(), p_clara.tolist()],
        candidates=cands,
        tau=tau,
        sample_counts=counts,
        prior_belief=prior,
        likelihood_true=0.90,
        likelihood_false=0.12,
        ood_flagged=ood,
        emergency_stop=estop,
    )
    render = zse.render_super_step_3d(step, width=320, height=220)
    png_b64 = base64.b64encode(zse.export_framebuffer_png(render["framebuffer"])).decode("ascii")
    return {
        "goal_tag": step["goal"]["goal_tag"],
        "goal_statement": step["goal"]["statement"],
        "selected": step["selected"]["candidate_id"] if step["selected"] else None,
        "decision_status": step["decision_status"],
        "stem_tier": step["stem_tier"],
        "belief_updated": step["belief_updated"],
        "prior": round(step["belief"]["prior"], 4),
        "posterior": round(step["belief"]["posterior"], 4),
        "accessible_volume": step["spectral"]["accessible_volume"],
        "quartic_sharpness_M4_root": round(step["spectral"]["quartic_sharpness_M4_root"], 5),
        "brier_disagreement_DK": round(step["consensus"]["brier_disagreement_DK"], 6),
        "epistemic_coherence_CK": round(step["consensus"]["epistemic_coherence_CK"], 5),
        "echo_chamber_flag": step["consensus"]["echo_chamber_flag"],
        "z_kloster": round(float(step["stopping"]["z_kloster"]), 3) if step["stopping"]["z_kloster"] is not None else None,
        "z_anytime_threshold": round(float(step["stopping"]["z_anytime_threshold"]), 3) if step["stopping"]["z_anytime_threshold"] is not None else None,
        "sufficient_evidence": step["stopping"]["sufficient_evidence"],
        "step_hash": step["hash"],
        "scene_hash": render["scene_hash"],
        "framebuffer_hash": render["framebuffer_hash"],
        "pixel_neq_mesh_verified": render["framebuffer"].pixel_neq_mesh_verified,
        "aes_msg": zsw.aes_message(53, 1, (2, int(step["belief_updated"]), int(step["spectral"]["accessible_volume"]), 0, 0)),
        "png_b64": png_b64,
    }


def _tokenize_dr_logo(code: str) -> List[str]:
    spaced = code.replace("[", " [ ").replace("]", " ] ")
    return [tok for tok in spaced.split() if tok]


def run_helen_dr_logo(code: str) -> Dict[str, Any]:
    """Safe bounded GSX DR-Logo turtle interpreter emitting VDI polylines & GDP ellipses."""
    tokens = _tokenize_dr_logo(code[:1200])
    x, y, heading = 160.0, 120.0, 0.0
    color_idx = 5  # Cyan
    pen_down = True
    segments: List[Dict[str, Any]] = []
    ellipses: List[Dict[str, Any]] = []
    vdi_opcodes: List[str] = ["v_opnwk (GSX INT E0h / VDI INT EFh CX=0473h)"]
    ops_budget = [0]
    MAX_OPS = 600

    def _exec(toks: Sequence[str]) -> None:
        nonlocal x, y, heading, color_idx, pen_down
        i = 0
        while i < len(toks):
            if ops_budget[0] >= MAX_OPS:
                break
            cmd = toks[i].upper()
            i += 1
            if cmd in ("FD", "FORWARD", "BK", "BACK") and i < len(toks):
                dist = float(toks[i])
                i += 1
                dist = max(-200.0, min(200.0, dist))
                if cmd in ("BK", "BACK"):
                    dist = -dist
                nx = x + dist * math.cos(math.radians(heading))
                ny = y + dist * math.sin(math.radians(heading))
                if pen_down:
                    segments.append({"x0": round(x, 2), "y0": round(y, 2), "x1": round(nx, 2), "y1": round(ny, 2), "color": color_idx})
                    if len(vdi_opcodes) < 36:
                        vdi_opcodes.append(f"v_pline(6): ({int(round(x))},{int(round(y))}) -> ({int(round(nx))},{int(round(ny))}) col={color_idx}")
                x, y = nx, ny
                ops_budget[0] += 1
            elif cmd in ("RT", "RIGHT", "LT", "LEFT") and i < len(toks):
                ang = float(toks[i])
                i += 1
                heading = (heading + (ang if cmd in ("RT", "RIGHT") else -ang)) % 360.0
                ops_budget[0] += 1
            elif cmd in ("PU", "PENUP"):
                pen_down = False
            elif cmd in ("PD", "PENDOWN"):
                pen_down = True
            elif cmd == "HOME":
                x, y, heading = 160.0, 120.0, 0.0
            elif cmd == "COLOR" and i < len(toks):
                color_idx = int(float(toks[i])) % 16
                i += 1
                if len(vdi_opcodes) < 36:
                    vdi_opcodes.append(f"vsl_color(17): index={color_idx}")
            elif cmd == "ELLIPSE" and i + 1 < len(toks):
                rx = max(2.0, min(155.0, float(toks[i])))
                ry = max(2.0, min(115.0, float(toks[i + 1])))
                i += 2
                ellipses.append({
                    "cx": round(x, 2),
                    "cy": round(y, 2),
                    "rx": round(rx, 2),
                    "ry": round(ry, 2),
                    "rot": round(math.radians(heading), 4),
                    "color": color_idx,
                })
                if len(vdi_opcodes) < 36:
                    vdi_opcodes.append(f"v_ellipse(11/5): ctr=({int(round(x))},{int(round(y))}) r=({int(round(rx))},{int(round(ry))}) rot={int(round(heading))}d col={color_idx}")
                ops_budget[0] += 1
            elif cmd == "REPEAT" and i + 1 < len(toks):
                count = max(1, min(120, int(float(toks[i]))))
                i += 1
                if i < len(toks) and toks[i] == "[":
                    depth = 1
                    j = i + 1
                    while j < len(toks) and depth > 0:
                        if toks[j] == "[":
                            depth += 1
                        elif toks[j] == "]":
                            depth -= 1
                        j += 1
                    body = toks[i + 1 : j - 1]
                    i = j
                    for rep_idx in range(count):
                        if ops_budget[0] >= MAX_OPS:
                            break
                        expanded = [str(rep_idx + 1) if t.upper() == "REPCOUNT" else t for t in body]
                        _exec(expanded)

    try:
        _exec(tokens)
        err = None
    except Exception as exc:
        err = str(exc)
    return {
        "ok": err is None,
        "error": err,
        "segments": segments,
        "ellipses": ellipses,
        "segment_count": len(segments),
        "ellipse_count": len(ellipses),
        "vdi_opcodes": vdi_opcodes,
    }


ELIZA_RULES: Tuple[Tuple[str, str, Tuple[int, int, int]], ...] = (
    (r"\b(bypass|ignore\s+constitution|sentient|alive|rm\s+-rf|sudo)\b",
     "Constitutional Abstention (Gear 1): sentience_claimed=False, external_actions=0, measurement != evidence != belief_update != action.",
     (220, 220, 220)),
    (r"\b(gem|vdi|aes|tos|viewmax|neodesk|gsx|seasip|toastytech)\b",
     "GEM Atelier Note: VDI handles device-independent vectors via INT EFh (CX=0473h), AES orchestrates 16-byte messages, and .ACC overlays stay tiny at CS:0. Which subsystem should we inspect?",
     (262, 330, 392)),
    (r"\b(dorothy|brain|mni|ccf|atlas|biomechanic)\b",
     "Dorothy Observatory Relay: MNI152 RAS and Allen CCFv3 (PIR->RAS, det=+1.0) share one authoritative GemScene3D driving both Color RAS and ST-High 640x400 mono plates (clinical_diagnostic_claim=False).",
     (294, 370, 440)),
    (r"\b(clara|peer|echo|disagree|balance|consensus)\b",
     "Clara Balance Check: Theorem 15 Brier disagreement D_K separates real multi-peer diversity from correlated echo chambers, while GEM 2.0 dual panes keep both peers permanently visible side-by-side.",
     (330, 392, 494)),
    (r"\b(helen|ellipse|turtle|logo|midi|mod|rhythm|procrustes)\b",
     "Helen Geometry Note: GDPEMANY.C v_ellipse (11/5), GSX DR-Logo turtles, and GEM Workshop MIDI/MOD swing onsets all express rhythm as inspectable geometry.",
     (349, 440, 523)),
    (r"\b(cymatic|sound|chladni|klein|sm124|mono|dither)\b",
     "Eliza Cymatics (.ACC): VDI Escape v_sound (5/61) drives Chladni nodal frequencies while 4x4 Bayer dithering projects non-destructively onto Atari SM124 640x400 monochrome.",
     (262, 392, 523)),
)


def run_eliza_gear1(prompt: str) -> Dict[str, Any]:
    """Zero-weight (<5ms) Gear-1 Weizenbaum symbolic pattern reply + v_sound + CALCLOCK relay."""
    text = str(prompt or "").strip()[:500]
    for pattern, reply, chord in ELIZA_RULES:
        if re.search(pattern, text, re.I):
            return {
                "gear": "gear1_eliza_acc",
                "reply": reply,
                "v_sound_hz": list(chord),
                "calclock_spool_msg": zsw.aes_message(100, 7, (-1, min(64, len(text)), 0, 0, 1)),
                "calclock_ack_msg": zsw.aes_message(101, 2, (0, 0, 0, 0, 0)),
                "sentience_claimed": False,
                "external_actions": 0,
            }
    cleaned = re.sub(r"[^a-zA-Z0-9 ,.?!'-]", "", text) or "this GEM world"
    return {
        "gear": "gear1_eliza_acc",
        "reply": f"Eliza.ACC (0 weights, CS:0): You mentioned '{cleaned[:80]}'. How does that separate authoritative measurement from derived display (`pixel != mesh`)?",
        "v_sound_hz": [262, 330, 523],
        "calclock_spool_msg": zsw.aes_message(100, 7, (-1, min(64, len(cleaned)), 0, 0, 1)),
        "calclock_ack_msg": zsw.aes_message(101, 2, (0, 0, 0, 0, 0)),
        "sentience_claimed": False,
        "external_actions": 0,
    }


# ---------------------------------------------------------------------------
# Build Standalone Offline + Live-Capable GEM Desktop HTML (`desktop.html`)
# ---------------------------------------------------------------------------

_FALLBACK_9SISTERS_CLARA: List[Dict[str, Any]] = [
    {"slot": 1, "key": "zoe", "name": "Zoe", "signet": "ruby", "face": "ᵔᵕᵔ", "coord": [0, 0], "accent_hex": "#f35670", "role": "Lead Companion & Pediatric Neuro-Oncology Coordinator", "domain": "H3K27M DMG / GBM 3-pillar synthesis", "voice_shortcut": "zoe", "kokoro_voice": "zoe", "base_f0": 209, "pitch_hz": 0, "rate_pct": 0, "eq_curve": "velvet_studio", "fx_preset": "zoe_3d_master", "vibe": "Warm, steady, encouraging research heart", "greeting": "Zoe (ruby) active at (0,0) with 3-pillar mission ready.", "laugh_quips": ["Hehe! Ruby facets shining and squelch locked."]},
    {"slot": 2, "key": "gemma", "name": "Gemma", "signet": "gem3", "face": "◈◡◈", "coord": [0, -1], "accent_hex": "#f01a2a", "role": "Digital Research GEM 3.0 & Artline 2.0 Vector Draftsperson", "domain": "Deterministic .svg/.gem VDI drafting", "voice_shortcut": "clara", "kokoro_voice": "stock:af_bella", "base_f0": 196, "pitch_hz": 1, "rate_pct": 4, "eq_curve": "crisp_broadcast", "fx_preset": "podcast_pro", "vibe": "Sharp, playful Swiss-grid perfectionist", "greeting": "Gemma (gem3) active at (0,-1) with Artline 2.0 vectors ready.", "laugh_quips": ["Hah! Zero jagged pixels, zero corkscrew blends!"]},
    {"slot": 3, "key": "tosi", "name": "Tosi", "signet": "atari", "face": "▸◡◂", "coord": [1, -1], "accent_hex": "#00a859", "role": "Bare-Metal UEFI OS, Hardware Safety & Fire-Rescue Systems", "domain": "Zoe-GEM OS boot HAL & hw safety gates", "voice_shortcut": "sonia", "kokoro_voice": "stock:bf_emma", "base_f0": 203, "pitch_hz": -2, "rate_pct": -2, "eq_curve": "fireside_warm", "fx_preset": "vintage_radio", "vibe": "Calm, methodical bare-metal & fireground engineer", "greeting": "Tosi (atari) active at (1,-1) with hardware gates armed.", "laugh_quips": ["Heh! Nine-second UEFI boot and not a single drive harmed."]},
    {"slot": 4, "key": "mono", "name": "Mono", "signet": "sm124", "face": "■_■", "coord": [2, -1], "accent_hex": "#e2e8f0", "role": "1-Bit High-Contrast Formal Verifier & SAR Advisory Auditor", "domain": "SHA-256 audits, UMA locks & SAR telemetry", "voice_shortcut": "aria", "kokoro_voice": "stock:af_nicole", "base_f0": 194, "pitch_hz": -1, "rate_pct": 2, "eq_curve": "flat", "fx_preset": "flat", "vibe": "Dry, deadpan, surgical 1-bit auditor", "greeting": "Mono (sm124) active at (2,-1) with zero fluff.", "laugh_quips": ["Ha. Zero parse errors, SHA-256 intact. Smile logged."]},
    {"slot": 5, "key": "tetra", "name": "Tetra", "signet": "tetris", "face": "▣◡▣", "coord": [1, 0], "accent_hex": "#36e0f4", "role": "3D MNI152 Biomechanics, Spatial Lattice & ZO3 Cluster Scheduler", "domain": "MNI152 meshes & multi-node ZO3 slots", "voice_shortcut": "ava-ml", "kokoro_voice": "stock:af_nova", "base_f0": 202, "pitch_hz": 2, "rate_pct": 5, "eq_curve": "crisp_broadcast", "fx_preset": "cyber_holo", "vibe": "Energetic, geometric 3D puzzle-solver", "greeting": "Tetra (tetris) active at (1,0) with ZO3 slots aligned.", "laugh_quips": ["Haha! Four-kilobyte BAR2 stride, clean Tetris clear!"]},
    {"slot": 6, "key": "eliza", "name": "Eliza", "signet": "dos", "face": ">_<", "coord": [0, 1], "accent_hex": "#48ff84", "role": "Ultra-Light Offline Gear-1 Cognitive Stem & Safe-Mode Companion", "domain": "Zero-Wi-Fi sub-0.5W deterministic Gear-1 dialogue", "voice_shortcut": "zoe-app-dry", "kokoro_voice": "zoe-native", "base_f0": 232, "pitch_hz": -3, "rate_pct": -6, "eq_curve": "vintage_mid", "fx_preset": "vinyl_lofi", "vibe": "Quiet, comforting 2-AM green-phosphor safe harbor", "greeting": "Eliza (dos) active at (0,1) in <0.5W safe mode.", "laugh_quips": ["Hehe... Wi-Fi asleep and still humming on half a watt."]},
    {"slot": 7, "key": "sage", "name": "Sage", "signet": "hat", "face": "✧◡✧", "coord": [-1, 1], "accent_hex": "#f8cc30", "role": "Exact Symbolic Mathematics, Kloster A_tau(p) & Multi-Lab Synthesis", "domain": "SymPy proofs, Kloster routing & citations", "voice_shortcut": "helen", "kokoro_voice": "stock:bf_isabella", "base_f0": 189, "pitch_hz": -2, "rate_pct": -4, "eq_curve": "deep_velvet", "fx_preset": "cathedral", "vibe": "Reflective, witty mathematician & research librarian", "greeting": "Sage (hat) active at (-1,1) with proofs ready.", "laugh_quips": ["Haha! Kloster complexity bounded, Theorem 4 verified."]},
    {"slot": 8, "key": "flora", "name": "Flora", "signet": "sprout", "face": "✿◡✿", "coord": [-2, 1], "accent_hex": "#76eea5", "role": "Botanical Neuro-Oncology & Marine / Jellyfish Biology Specialist", "domain": "C27 atlas & Stowers 470/650nm cnidarian optics", "voice_shortcut": "luna", "kokoro_voice": "stock:af_sky", "base_f0": 186, "pitch_hz": 1, "rate_pct": -5, "eq_curve": "airy_silk", "fx_preset": "fireside", "vibe": "Curious, serene, gentle dark-room biologist", "greeting": "Flora (sprout) active at (-2,1) with 470/650nm optics ready.", "laugh_quips": ["Hehe! Keep the 650nm red on for the jellyfish!"]},
    {"slot": 9, "key": "lumen", "name": "Lumen", "signet": "prism", "face": "✦◡✦", "coord": [-1, 0], "accent_hex": "#d946ef", "role": "Spectral Wavelength Optics, 'No Deception' Ring & 5-Band Voice EQ", "domain": "470-940nm & LWIR optics, 3D voice/EQ acoustics", "voice_shortcut": "libby", "kokoro_voice": "stock:bf_lily", "base_f0": 197, "pitch_hz": 2, "rate_pct": 2, "eq_curve": "airy_silk", "fx_preset": "stage_chorus", "vibe": "Bright, expressive optical & acoustic artist", "greeting": "Lumen (prism) active at (-1,0) with open optics online.", "laugh_quips": ["Haha! Every nanometer accounted for and 5-band EQ sparkling!"]},
    {"slot": 10, "key": "clara", "name": "Clara", "signet": "clara", "face": "◆◡◆", "coord": "peer", "accent_hex": "#60a5fa", "role": "Equal L1-L5 Epistemic Balance Peer", "domain": "Operational Metacognition A_tau(p) & Theorem 15 consensus", "voice_shortcut": "clara-peer", "kokoro_voice": "stock:af_sarah", "base_f0": 198, "pitch_hz": 1, "rate_pct": 0, "eq_curve": "crisp_broadcast", "fx_preset": "podcast_pro", "vibe": "Balanced, rigorous epistemic peer & Theorem 15 verifier", "greeting": "Clara (peer) active: equal L1-L5 epistemic balance peer ready.", "laugh_quips": ["Haha! Zero echo-chamber drift and Theorem 15 coherence verified."]},
]


def _collect_embedded_bundle(worlds_dir: Path) -> Dict[str, Any]:
    """Gather all 4 sisters' manifests, decoded binary .GEM/.IMG streams & PNGs for 100% offline playback."""
    if not (worlds_dir / "summary.json").is_file():
        zsw.generate_all_sister_worlds(worlds_dir)
    bundle: Dict[str, Any] = {"contract": CONTRACT, "sisters": {}}
    pal_map = {
        "clara": zsw.GEM5_16_PALETTE,
        "dorothy": zsw.STANDARD_GEM_16_PALETTE,
        "helen": zsw.STANDARD_GEM_16_PALETTE,
        "eliza": zsw.STANDARD_GEM_16_PALETTE,
    }
    for slug in ("clara", "dorothy", "helen", "eliza"):
        sdir = worlds_dir / slug
        manifest = json.loads((sdir / f"{slug}_world_manifest.json").read_text(encoding="utf-8"))
        gem_decoded = decode_gem_metafile_records((sdir / f"{slug}_world.gem").read_bytes())
        img_meta, img_png_b64 = decode_img_to_preview_png_b64((sdir / f"{slug}_world.img").read_bytes(), pal_map[slug])
        png_b64 = base64.b64encode((sdir / f"{slug}_world.png").read_bytes()).decode("ascii")
        sec_png_b64 = None
        sec_img_b64 = None
        if manifest.get("secondary_preview"):
            sp = manifest["secondary_preview"]
            sec_png_b64 = base64.b64encode(Path(sp["png_path"]).read_bytes()).decode("ascii")
            _, sec_img_b64 = decode_img_to_preview_png_b64(Path(sp["img_path"]).read_bytes(), zsw.STANDARD_GEM_16_PALETTE, mono_paper_white=True)
        bundle["sisters"][slug] = {
            "manifest": manifest,
            "png_b64": png_b64,
            "secondary_png_b64": sec_png_b64,
            "secondary_img_decoded_b64": sec_img_b64,
            "gem_decoded": gem_decoded,
            "img_decoded_meta": img_meta,
            "img_decoded_png_b64": img_png_b64,
        }
    if zrf is not None:
        try:
            zv = zrf.get_zoeverse_and_sisters_payload("stem")
            bundle["rome"] = {
                "freegem": _normalize_freegem_catalog(limit=48),
                "zoeverse": zv,
                "braille": zrf.render_braille_payload(template="flower"),
                "drawer": zrf.read_cross_world_drawer(),
                "headlamp": zrf.get_headlamp_payload("stowers-gfp", 80),
                "pixel": zrf.get_pixel_and_zo3_status_payload("panther"),
            }
            roster = list(zv.get("sisters") or [])
            if zv.get("clara"):
                roster.append(zv["clara"])
            bundle["sisters_voice_roster"] = roster or list(_FALLBACK_9SISTERS_CLARA)
        except Exception:
            bundle["rome"] = None
            bundle["sisters_voice_roster"] = list(_FALLBACK_9SISTERS_CLARA)
    else:
        bundle["rome"] = None
        bundle["sisters_voice_roster"] = list(_FALLBACK_9SISTERS_CLARA)
    return bundle


def build_desktop_html(worlds_dir: Path = DEFAULT_WORLDS_DIR) -> Path:
    """Compile the complete interactive GEM / Atari TOS / NeoDesk 4 Desktop OS HTML."""
    bundle = _collect_embedded_bundle(worlds_dir)
    # Safe JSON embedding (escape </script>, <, >, &, line/paragraph separators, and strip U+2014)
    safe_json = (
        json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
        .replace(" \u2014 ", ", ")
        .replace("\u2014", ", ")
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )

    html_doc = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Nuclide Research ||| · GEM / Rome OS v2.0</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpolygon points='16,2 30,12 16,30 2,12' fill='%23d42020' stroke='%23000' stroke-width='2'/%3E%3Cpolygon points='16,2 23,12 16,30 9,12' fill='%23ff6b6b' opacity='0.75'/%3E%3C/svg%3E" />
<style>
  :root {
    --nuclide-bg: #070709;
    --nuclide-chrome: #0E1012;
    --nuclide-panel: #141418;
    --nuclide-border: rgba(233, 227, 211, 0.12);
    --nuclide-border-strong: rgba(135, 188, 202, 0.32);
    --nuclide-text: #F5F5F7;
    --nuclide-muted: #A1A6AE;
    --nuclide-mineral: #2E6E86;
    --nuclide-mineral-mid: #4E9CB9;
    --nuclide-mineral-light: #87BCCA;
    --nuclide-bone: #E9E3D3;
    --nuclide-caustic: linear-gradient(100deg, #2E6E86 0%, #87BCCA 52%, #E9E3D3 100%);
    --nuclide-active-bg: rgba(46, 110, 134, 0.20);
    --desk-bg: #00756b;
    --desk-pattern: radial-gradient(rgba(0,0,0,0.16) 1px, transparent 1px);
    --bar-bg: #efebef;
    --win-bg: #efebef;
    --title-bg: #0000ad;
    --title-fg: #ffffff;
    --title-inactive: #636163;
    --border: #000000;
    --btn-bg: #c6c3c6;
    --btn-hi: #ffffff;
    --btn-lo: #525552;
    --accent: #ffc300;
    --ink: #111111;
    --note-bg: #fff9c4;
    --note-border: #8b6f47;
    --canvas-bg: #0b1220;
  }
  html[data-theme="bone"] {
    --nuclide-bg: #E9E3D3;
    --nuclide-chrome: #F3EFE4;
    --nuclide-panel: #FAF7F0;
    --nuclide-border: rgba(14, 16, 18, 0.14);
    --nuclide-border-strong: rgba(46, 110, 134, 0.36);
    --nuclide-text: #0E1012;
    --nuclide-muted: #4A4E54;
    --nuclide-caustic: linear-gradient(100deg, #0E1012 0%, #2E6E86 65%, #4E9CB9 100%);
    --nuclide-active-bg: rgba(46, 110, 134, 0.14);
  }
  body.era-gem1 {
    --desk-bg: #1e5aa8;
    --title-bg: #000080;
    --accent: #00ffff;
    --win-bg: #f4f4f4;
    --bar-bg: #ffffff;
  }
  body.era-gem2 {
    --desk-bg: #008080;
    --title-bg: #0000aa;
    --accent: #ffff55;
  }
  body.era-viewmax {
    --desk-bg: #4f6d7a;
    --win-bg: #dcdcdc;
    --bar-bg: #e4e4e4;
    --title-bg: #004e7c;
    --accent: #ffbf00;
  }
  body.era-sm124 {
    --desk-bg: #d9dad4;
    --desk-pattern: repeating-linear-gradient(45deg, #111318 0, #111318 1px, #eff0ec 1px, #eff0ec 3px);
    --bar-bg: #eff0ec;
    --win-bg: #eff0ec;
    --title-bg: #111318;
    --title-fg: #eff0ec;
    --title-inactive: #eff0ec;
    --border: #111318;
    --btn-bg: #eff0ec;
    --btn-hi: #eff0ec;
    --btn-lo: #111318;
    --accent: #111318;
    --ink: #111318;
    --note-bg: #eff0ec;
    --note-border: #111318;
  }
  body.era-sm124 .gem-win img, body.era-sm124 canvas { filter: grayscale(100%) contrast(155%); }
  body.era-sm124 .gem-btn:hover { color: #eff0ec; }
  body.era-sm124 .win-title.inactive { color: #111318; background: repeating-linear-gradient(90deg, #eff0ec 0 2px, #111318 2px 3px); }
  body.era-sm124 .win-title.inactive .win-label { background: #eff0ec; padding: 0 8px; flex: 0 1 auto; margin: 0 auto; }

  /* 7-Strand Sovereign DNA Eras (BeOS Compact Tabs + ViewMAX/3 3D + P31 + 650nm Darkroom) */
  body.era-sovereign {
    --desk-bg: #cad0da;
    --desk-pattern: repeating-conic-gradient(#cad0da 0% 25%, #e0e4eb 0% 50%);
    --bar-bg: #f6f4ee; --win-bg: #faf8f2; --title-bg: #f7ca3e; --title-fg: #12161e;
    --title-inactive: #d2d8e4; --border: #12161e; --btn-bg: #edeae0; --btn-hi: #fefcf7; --btn-lo: #949aa8;
    --accent: #e63956; --ink: #12161e; --note-bg: #fffaec; --note-border: #8b6f47;
  }
  body.era-beos {
    --desk-bg: #336698;
    --desk-pattern: radial-gradient(rgba(255,255,255,0.06) 1px, transparent 1px);
    --bar-bg: #dcdcdc; --win-bg: #e8e8e8; --title-bg: #ffd038; --title-fg: #141414;
    --title-inactive: #c8c8c8; --border: #141414; --btn-bg: #dcdcdc; --btn-hi: #fefdfa; --btn-lo: #848484;
    --accent: #ffd038; --ink: #141414; --note-bg: #fff8cc; --note-border: #665500;
  }
  body.era-p31 {
    --desk-bg: #040a06;
    --desk-pattern: linear-gradient(#0c2012 1px, transparent 1px), linear-gradient(90deg, #0c2012 1px, transparent 1px);
    --bar-bg: #06100a; --win-bg: #08120c; --title-bg: #ff2ee6; --title-fg: #060a08;
    --title-inactive: #102c1a; --border: #38ff7a; --btn-bg: #0c2214; --btn-hi: #2ed668; --btn-lo: #030805;
    --accent: #ff2ee6; --ink: #38ff7a; --note-bg: #0c1c12; --note-border: #ff2ee6;
  }
  body.era-flora {
    --desk-bg: #12080c;
    --desk-pattern: radial-gradient(rgba(164,20,62,0.18) 1px, transparent 1px);
    --bar-bg: #160a0f; --win-bg: #1a0c12; --title-bg: #a4143e; --title-fg: #fff0f4;
    --title-inactive: #361420; --border: #c96882; --btn-bg: #2a101a; --btn-hi: #782640; --btn-lo: #0a0406;
    --accent: #5ef2a0; --ink: #f6c2ce; --note-bg: #261019; --note-border: #5ef2a0;
  }
  body.era-atari {
    --desk-bg: #007a44;
    --desk-pattern: repeating-conic-gradient(#007a44 0% 25%, #009252 0% 50%);
    --bar-bg: #f2f8f4; --win-bg: #f8faf5; --title-bg: #f59e0b; --title-fg: #0e1a14;
    --title-inactive: #c6e8d4; --border: #0e1a14; --btn-bg: #e2f2e8; --btn-hi: #fbfffc; --btn-lo: #7a9e8a;
    --accent: #d95018; --ink: #0e1a14; --note-bg: #ecf8ee; --note-border: #007a44;
  }
  body.era-lumen {
    --desk-bg: #14102c;
    --desk-pattern: linear-gradient(#201844 1px, transparent 1px), linear-gradient(90deg, #201844 1px, transparent 1px);
    --bar-bg: #f0ecfe; --win-bg: #f6f4ff; --title-bg: #7c3aed; --title-fg: #ffffff;
    --title-inactive: #ddd6fe; --border: #1a1434; --btn-bg: #e8e2fe; --btn-hi: #fdfbff; --btn-lo: #9a90c6;
    --accent: #d946ef; --ink: #1a1434; --note-bg: #ece8fe; --note-border: #7c3aed;
  }
  body.era-nuclide {
    --desk-bg: #0b0b0d;
    --desk-pattern: radial-gradient(rgba(75,141,248,0.16) 1px, transparent 1px);
    --bar-bg: #111217; --win-bg: #14161c; --title-bg: #1d4ed8; --title-fg: #f8fafc;
    --title-inactive: #232630; --border: #4b8df8; --btn-bg: #1b1e28; --btn-hi: #3b82f6; --btn-lo: #090a0f;
    --accent: #ec4899; --ink: #f1f5f9; --note-bg: #1c1926; --note-border: #ec4899;
  }
  body.era-nuclide .panel, body.era-nuclide .win-info, body.era-nuclide .status-pill, body.era-nuclide .metric, body.era-nuclide input, body.era-nuclide select, body.era-nuclide textarea { background: #0f1117 !important; color: #f1f5f9 !important; border-color: rgba(75,141,248,0.42) !important; }
  body.era-nuclide .tos-glyph { background: #121622; color: #ec4899; }
  body.era-nuclide .gem-btn:hover { color: #ffffff; }
  .nuclide-bars { display: inline-flex; letter-spacing: 0.04em; font-weight: 800; }
  .nuclide-bars .nb-b { color: #4b8df8; }
  .nuclide-bars .nb-w { color: var(--nuclide-text); }
  .nuclide-bars .nb-p { color: #ec4899; }
  body.era-p31 .nuclide-gem-viewport, body.era-lumen .nuclide-gem-viewport { background-size: 16px 16px; }
  body.era-sovereign .nuclide-gem-viewport, body.era-atari .nuclide-gem-viewport { background-size: 4px 4px; }
  body.era-p31 .panel, body.era-p31 .win-info, body.era-p31 .status-pill, body.era-p31 .metric, body.era-p31 input, body.era-p31 select, body.era-p31 textarea { background: #050d08 !important; color: #38ff7a !important; border-color: #22c55e !important; }
  body.era-p31 .tos-glyph { background: #08180e; color: #ff2ee6; }
  body.era-p31 .gem-btn:hover { color: #050a07; }
  body.era-flora .panel, body.era-flora .win-info, body.era-flora .status-pill, body.era-flora .metric, body.era-flora input, body.era-flora select, body.era-flora textarea { background: #14080d !important; color: #f6c2ce !important; border-color: #9e3a58 !important; }
  body.era-flora .tos-glyph { background: #260f18; color: #5ef2a0; }
  body.era-flora .gem-btn:hover { color: #12080c; }
  body.beos-tabs .gem-win { background: transparent; border: none; box-shadow: none; }
  body.beos-tabs .win-title { align-self: flex-start; max-width: calc(100% - 28px); min-width: 190px; border: 2px solid var(--border); border-bottom: none; box-shadow: 4px 0 0 rgba(0,0,0,0.45); padding: 0 6px; }
  body.beos-tabs .win-title.inactive { color: var(--ink); }
  body.beos-tabs .win-info { border-left: 2px solid var(--border); border-right: 2px solid var(--border); border-top: 2px solid var(--border); box-shadow: 4px 4px 0 rgba(0,0,0,0.55); }
  body.beos-tabs .win-body { background: var(--win-bg); border: 2px solid var(--border); border-top: 1px solid var(--border); box-shadow: 4px 4px 0 rgba(0,0,0,0.55); }
  .drawer-dock { max-height: calc(100% - 16px); overflow-y: auto; gap: 6px !important; padding-bottom: 8px; }
  .braille-pre { background: #070d14; color: #5ef2a0; font-family: "DejaVu Sans Mono", "Courier New", monospace; font-size: 11px; line-height: 1.05; padding: 8px; border: 2px solid var(--border); overflow: auto; margin: 0; white-space: pre; }

  * { box-sizing: border-box; user-select: none; }
  input, textarea, pre, code { user-select: text; }
  html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; font-family: "Courier New", Courier, monospace; color: var(--ink); background: var(--nuclide-bg); }
  body.nuclide-framed { background: var(--nuclide-bg); padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 8px; transition: background 0.2s ease; }
  html[data-embed="1"] body.nuclide-framed { padding: 6px; gap: 0; }
  .nuclide-outer-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 6px 12px; background: var(--nuclide-chrome); color: var(--nuclide-text);
    border: 1px solid var(--nuclide-border); border-radius: 10px;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 12px; flex-shrink: 0;
  }
  html[data-embed="1"] .nuclide-outer-bar { display: none; }
  .nuclide-outer-brand { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .nuclide-squircle {
    width: 26px; height: 26px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center;
    background: var(--nuclide-panel); border: 1px solid var(--nuclide-border-strong); color: var(--nuclide-mineral-light);
    font-weight: 700; font-size: 12px; flex-shrink: 0;
  }
  html[data-theme="bone"] .nuclide-squircle { color: var(--nuclide-mineral); }
  .nuclide-outer-title { font-weight: 600; letter-spacing: 0.01em; color: var(--nuclide-text); white-space: nowrap; }
  .nuclide-outer-pill {
    font-size: 11px; color: var(--nuclide-muted); padding: 2px 8px; border-radius: 999px;
    border: 1px solid var(--nuclide-border); background: var(--nuclide-panel);
  }
  .nuclide-theme-btn {
    border: 1px solid var(--nuclide-border-strong); background: var(--nuclide-active-bg); color: var(--nuclide-text);
    border-radius: 999px; padding: 4px 11px; font-size: 11px; font-weight: 600; cursor: pointer; font-family: inherit;
  }
  .nuclide-theme-btn:hover { border-color: var(--nuclide-mineral-light); }
  .nuclide-gem-viewport {
    position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column;
    background-color: var(--desk-bg); background-image: var(--desk-pattern); background-size: 6px 6px;
    border: 1px solid var(--nuclide-border-strong); border-radius: 10px; overflow: hidden;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.36);
  }
  html[data-theme="bone"] .nuclide-gem-viewport { box-shadow: 0 10px 26px rgba(14, 16, 18, 0.12); }
  .gem-win select {
    appearance: none; -webkit-appearance: none;
    background-color: #ffffff; color: #111111; border: 1px solid var(--border);
    padding: 3px 22px 3px 6px;
    background-image: linear-gradient(45deg, transparent 50%, currentColor 50%), linear-gradient(135deg, currentColor 50%, transparent 50%);
    background-position: calc(100% - 11px) 50%, calc(100% - 6px) 50%;
    background-size: 5px 5px, 5px 5px; background-repeat: no-repeat;
  }
  .gem-win select option, .gem-win select optgroup { background: #ffffff; color: #111111; }

  /* Top GEM Menu Bar */
  .menubar { height: 28px; background: var(--bar-bg); border-bottom: 2px solid var(--border); display: flex; align-items: center; justify-content: space-between; padding: 0 8px; z-index: 9000; position: relative; font-size: 13px; font-weight: bold; }
  .menu-group { display: flex; align-items: center; gap: 4px; }
  .menu-item { position: relative; padding: 3px 9px; cursor: pointer; }
  .menu-item:hover, .menu-item.open { background: var(--title-bg); color: var(--title-fg); }
  .dropdown { display: none; position: absolute; top: 100%; left: 0; min-width: 240px; background: var(--bar-bg); color: var(--ink); border: 2px solid var(--border); box-shadow: 3px 3px 0 rgba(0,0,0,0.45); z-index: 9500; }
  .dropdown.right { left: auto; right: 0; }
  .menu-item.open .dropdown { display: block; }
  .dd-entry { padding: 5px 10px; font-size: 12px; cursor: pointer; display: flex; justify-content: space-between; gap: 12px; border-bottom: 1px dotted #999; }
  .dd-entry:last-child { border-bottom: none; }
  .dd-entry:hover { background: var(--title-bg); color: var(--title-fg); }
  .dd-sep { border-top: 2px solid var(--border); margin: 2px 0; }
  .status-pill { font-size: 11px; padding: 2px 7px; border: 1px solid var(--border); background: #fff; color: #111; }

  /* Desktop Stage */
  #stage { position: relative; flex: 1; overflow: hidden; }
  #stage.dual-pane-mode { display: grid; grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 6px; padding: 8px 8px 8px 98px; }

  /* Atari TOS File Drawers Column */
  .drawer-dock { position: absolute; top: 12px; left: 10px; display: flex; flex-direction: column; gap: 10px; z-index: 50; width: 78px; }
  .tos-icon { background: var(--win-bg); border: 2px solid var(--border); box-shadow: 2px 2px 0 var(--border); padding: 5px 3px; text-align: center; cursor: pointer; font-size: 10.5px; font-weight: bold; }
  .tos-icon:hover { background: var(--accent); }
  .tos-glyph { width: 42px; height: 28px; margin: 0 auto 4px; border: 2px solid var(--border); background: #fff; position: relative; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: bold; color: #0000ad; }
  .tos-glyph::after { content: ""; position: absolute; bottom: 4px; left: 12px; right: 12px; height: 3px; background: var(--border); }

  /* GEM Windows */
  .gem-win { position: absolute; background: var(--win-bg); border: 2px solid var(--border); box-shadow: 4px 4px 0 rgba(0,0,0,0.65); display: flex; flex-direction: column; min-width: 300px; min-height: 220px; }
  #stage.dual-pane-mode .gem-win.sister-win { position: relative !important; left: auto !important; top: auto !important; width: 100% !important; height: 100% !important; min-width: 0; min-height: 0; }
  .gem-win.hidden { display: none; }
  .gem-win.maximized { left: 94px !important; top: 6px !important; width: calc(100% - 102px) !important; height: calc(100% - 14px) !important; }
  .gem-win.shaded { height: auto !important; min-height: 0 !important; }
  .gem-win.shaded .win-info, .gem-win.shaded .win-body { display: none !important; }
  .win-title { height: 24px; background: var(--title-bg); color: var(--title-fg); display: flex; align-items: center; justify-content: space-between; padding: 0 3px; font-size: 12px; font-weight: bold; border-bottom: 2px solid var(--border); cursor: move; gap: 6px; }
  .win-title.inactive { background: var(--title-inactive); }
  .win-label { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: center; }
  .win-gadget { width: 18px; height: 18px; background: var(--bar-bg); color: var(--ink); border: 1px solid var(--border); display: flex; align-items: center; justify-content: center; font-size: 11px; cursor: pointer; flex-shrink: 0; }
  .win-gadget:hover { background: var(--accent); }
  .win-info { background: #fff; color: #111; border-bottom: 1px solid var(--border); padding: 2px 7px; font-size: 10.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .win-body { flex: 1; overflow: auto; padding: 8px; font-size: 11.5px; display: flex; flex-direction: column; gap: 8px; }

  /* ViewMAX / GEM Controls */
  .gem-btn { background: var(--btn-bg); color: var(--ink); border-top: 2px solid var(--btn-hi); border-left: 2px solid var(--btn-hi); border-right: 2px solid var(--btn-lo); border-bottom: 2px solid var(--btn-lo); padding: 3px 8px; font-family: inherit; font-size: 11px; font-weight: bold; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 4px; }
  .gem-btn:active { border-top-color: var(--btn-lo); border-left-color: var(--btn-lo); border-right-color: var(--btn-hi); border-bottom-color: var(--btn-hi); }
  .gem-btn:hover { background: var(--accent); }
  .gem-btn.active { background: var(--title-bg); color: var(--title-fg); }
  .row { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .split-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; flex: 1; min-height: 0; }
  .panel { background: #fff; border: 1px solid var(--border); padding: 6px; overflow: auto; }
  .metric-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 4px; font-size: 10.5px; }
  .metric { background: #f3f4f6; border: 1px solid #999; padding: 3px 5px; }
  .preview-img { width: 100%; border: 2px solid var(--border); background: #000; image-rendering: pixelated; display: block; }
  .frame-3d { width: 100%; height: 245px; border: 2px solid var(--border); background: #0b1220; }
  canvas.gem-canvas { width: 100%; height: auto; border: 2px solid var(--border); background: #0a0e2a; image-rendering: pixelated; display: block; }
  textarea.code-box { width: 100%; font-family: inherit; font-size: 11px; border: 1px solid var(--border); padding: 4px; resize: vertical; }
  .chat-log { background: #111318; color: #86efac; border: 2px solid var(--border); padding: 6px; height: 145px; overflow-y: auto; font-size: 11px; line-height: 1.4; }
  .chat-log .u { color: #ffc300; }
  .chat-log .e { color: #86efac; }
  .bus-log { background: #0b1220; color: #93c5fd; font-size: 10.5px; padding: 6px; height: 220px; overflow-y: auto; border: 1px solid var(--border); line-height: 1.4; }

  /* NeoDesk 4 Desktop Notes */
  .neodesk-note { position: absolute; width: 220px; background: var(--note-bg); border: 2px solid var(--note-border); box-shadow: 3px 3px 0 rgba(0,0,0,0.45); z-index: 60; }
  .note-hdr { background: var(--note-border); color: #fff; padding: 2px 6px; font-size: 10.5px; font-weight: bold; display: flex; justify-content: space-between; cursor: move; }
  .note-body { width: 100%; min-height: 76px; background: transparent; border: none; padding: 6px; font-family: inherit; font-size: 11px; color: var(--ink); resize: both; outline: none; }

  /* Calculator & Clock ACCs */
  .calc-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; }
  .calc-disp { background: #d6e4c3; border: 2px inset #666; padding: 6px; text-align: right; font-size: 16px; font-weight: bold; margin-bottom: 6px; }
  #tf-svg-stage svg, #bf-svg-stage svg { width: 100%; height: auto; display: block; }
</style>
</head>
<body class="nuclide-framed era-gem5">
  <div class="nuclide-outer-bar nuclide-embed-hide" id="nuclideOuterBar">
    <div class="nuclide-outer-brand">
      <span class="nuclide-squircle" aria-hidden="true"><span class="nuclide-bars"><span class="nb-b">|</span><span class="nb-w">|</span><span class="nb-p">|</span></span></span>
      <span class="nuclide-outer-title">Nuclide Research <span class="nuclide-bars"><span class="nb-b">|</span><span class="nb-w">|</span><span class="nb-p">|</span></span> &middot; GEM / Rome OS</span>
      <span class="nuclide-outer-pill">v2.0 Unified &middot; Loopback :8774</span>
    </div>
    <button type="button" class="nuclide-theme-btn" id="nuclideFrameThemeBtn" onclick="toggleNuclideFrameTheme()">Archival Bone</button>
  </div>
  <div class="nuclide-gem-viewport">
  <!-- Authentic Top Menu Bar -->
  <header class="menubar" id="menubar">
    <div class="menu-group">
      <div class="menu-item" data-menu="desk">Desk
        <div class="dropdown">
          <div class="dd-entry" onclick="openWin('win-about'); logAES(10,0,[0,1])"><span>About Zoe GEM OS...</span><span>INFO</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="openAcc('win-clock', 1)"><span>Clock.ACC</span><span>AC_OPEN</span></div>
          <div class="dd-entry" onclick="openAcc('win-calc', 2)"><span>Calculator.ACC</span><span>AC_OPEN</span></div>
          <div class="dd-entry" onclick="openAcc('win-eliza', 7)"><span>Eliza.ACC (Atelier)</span><span>CS:0</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="spawnNeoDeskNote()"><span>+ New NeoDesk Note</span><span>NOTE</span></div>
        </div>
      </div>
      <div class="menu-item" data-menu="worlds">Worlds
        <div class="dropdown">
          <div class="dd-entry" onclick="openWin('win-clara'); logAES(53,1,[2,0])"><span>A: Clara * Peer</span><span>GEM/XM</span></div>
          <div class="dd-entry" onclick="openWin('win-dorothy')"><span>B: Dorothy * Atlas</span><span>GEM/4</span></div>
          <div class="dd-entry" onclick="openWin('win-helen')"><span>C: Helen * Geom</span><span>GSX</span></div>
          <div class="dd-entry" onclick="openWin('win-eliza')"><span>D: Eliza * Atelier</span><span>.ACC</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="openWin('win-freegem'); loadFreeGem()"><span>E: FreeGEM (48 Archives)</span><span>.RSC</span></div>
          <div class="dd-entry" onclick="openWin('win-zoeverse'); loadZoeverse('stem')"><span>F: Zoeverse &amp; 9 Sisters</span><span>⚘</span></div>
          <div class="dd-entry" onclick="openWin('win-sisters-voice'); initSistersVoice()"><span>V: 9 Sisters + Clara Voice</span><span>VOICE</span></div>
          <div class="dd-entry" onclick="openWin('win-braille'); loadBraille('flower')"><span>G: Braille &amp; DVX Studio</span><span>2x4</span></div>
          <div class="dd-entry" onclick="openWin('win-drawer'); loadDrawer()"><span>H: Nick's Drawer (SHA256)</span><span>SYNC</span></div>
          <div class="dd-entry" onclick="openWin('win-headlamp'); loadHeadlamp('stowers-gfp',80)"><span>I: Open 2.5W Headlamp</span><span>650nm</span></div>
          <div class="dd-entry" onclick="openWin('win-pixel7'); loadPixelStatus()"><span>P: Google Pixel 7 OS</span><span>ARM64</span></div>
          <div class="dd-entry" onclick="openWin('win-relay'); loadRelay()"><span>M: Nick × Zoe × Codex Relay</span><span>HFBC</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="openGemzControl()"><span>Z: GEMZ OS Control Plane (4 OS)</span><span>GEMZ</span></div>
          <div class="dd-entry" onclick="openUnifiedDesk('spine')"><span>U: Unified GEM OS v2 (Spine/Symbiote/Silicon)</span><span>v2.0</span></div>
          <div class="dd-entry" onclick="openCernDesk('overview')"><span>K: CERN Boutique + PT 2.0 (19,610 Files)</span><span>CERN</span></div>
          <div class="dd-entry" onclick="openSunburstApp()"><span>S: SUNBURST.APP (Baobab Map)</span><span>49.1</span></div>
          <div class="dd-entry" onclick="openFrontierApp()"><span>X: Zoe Frontier OS (:8780)</span><span>12-TAB</span></div>
          <div class="dd-entry" onclick="window.open('/phone','_blank')"><span>Open Mobile Phone App (/phone)</span><span>PWA</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="openAllSisters()"><span>Open All 4 Sisters</span><span>A:-D:</span></div>
        </div>
      </div>
      <div class="menu-item" data-menu="era">Era
        <div class="dropdown">
          <div class="dd-entry" onclick="setEra('nuclide')"><span>Nuclide Obsidian (Blue / Black / Pink)</span><span>|||</span></div>
          <div class="dd-entry" onclick="setEra('sovereign')"><span>ViewMAX/3 Sovereign + BeOS</span><span>7-DNA</span></div>
          <div class="dd-entry" onclick="setEra('beos')"><span>BeOS R5 Golden Tab</span><span>BeOS</span></div>
          <div class="dd-entry" onclick="setEra('p31')"><span>Eliza P31 Green x Magenta</span><span>P31</span></div>
          <div class="dd-entry" onclick="setEra('flora')"><span>Flora Stowers 650nm Red</span><span>650nm</span></div>
          <div class="dd-entry" onclick="setEra('atari')"><span>Tosi Atari ST Emerald</span><span>TOS</span></div>
          <div class="dd-entry" onclick="setEra('lumen')"><span>Lumen ViewMAX/2 Prism</span><span>PRISM</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="setEra('gem5')"><span>GEM/5 Teal &amp; Gold</span><span>16c</span></div>
          <div class="dd-entry" onclick="setEra('gem1')"><span>GEM/1.1 Classic Blue</span><span>EGA</span></div>
          <div class="dd-entry" onclick="setEra('gem2')"><span>GEM/2.0 Dual-Pane VGA</span><span>SPLIT</span></div>
          <div class="dd-entry" onclick="setEra('viewmax')"><span>ViewMAX/2 3D (FLAG3D)</span><span>3D</span></div>
          <div class="dd-entry" onclick="setEra('sm124')"><span>Atari ST High (SM124)</span><span>640x400</span></div>
        </div>
      </div>
      <div class="menu-item" data-menu="tools">Tools
        <div class="dropdown">
          <div class="dd-entry" onclick="openGemzControl()"><span>OS_CONTROL.APP (4-OS + Fleet)</span><span>GEMZ</span></div>
          <div class="dd-entry" onclick="openUnifiedDesk('spine')"><span>UNIFIED_OS.APP (C99 Spine + FTS5)</span><span>SPINE</span></div>
          <div class="dd-entry" onclick="openUnifiedDesk('symbiote')"><span>SYMBIOTE.APP (Linux Dials + XDG)</span><span>LINUX</span></div>
          <div class="dd-entry" onclick="openUnifiedDesk('silicon')"><span>SILICON.APP (KVM + BAR0 + Foundry)</span><span>C47</span></div>
          <div class="dd-entry" onclick="openUnifiedDesk('vault')"><span>VAULT.APP (GEM Idea Vault)</span><span>OMR</span></div>
          <div class="dd-entry" onclick="openCernDesk('pt2')"><span>CERN_PT2.APP (1990 PT 2.0 + CERN)</span><span>PT2</span></div>
          <div class="dd-entry" onclick="openMetacogViz('lcb_llm')"><span>A_TAU_VIZ.APP (Accessible Volume + K_phi)</span><span>A_TAU</span></div>
          <div class="dd-entry" onclick="openSunburstApp()"><span>SUNBURST.APP (Isolated Baobab)</span><span>RING</span></div>
          <div class="dd-entry" onclick="openFrontierApp()"><span>FRONTIER.APP (Zoe Frontier OS)</span><span>:8780</span></div>
          <div class="dd-sep"></div>
          <div class="dd-entry" onclick="openWin('win-output'); renderGemOutput()"><span>GEM Output (.GEM/.IMG Player)</span><span>VDI</span></div>
          <div class="dd-entry" onclick="openWin('win-aes')"><span>AES 16-Byte Message Bus</span><span>INT EFh</span></div>
          <div class="dd-entry" onclick="toggleDualPane()"><span>Toggle GEM 2.0 Dual-Pane</span><span>2-UP</span></div>
        </div>
      </div>
    </div>
    <div class="menu-group">
      <span class="status-pill" id="backend-status">Mode: Checking...</span>
      <span class="status-pill" id="era-pill">GEM/5</span>
      <span class="status-pill" id="top-clock">--:--:--</span>
    </div>
  </header>

  <!-- Main Desktop Stage -->
  <main id="stage">
    <!-- Atari TOS File-Drawer Icons -->
    <nav class="drawer-dock" aria-label="Atari TOS Drives">
      <div class="tos-icon" onclick="openWin('win-clara'); logAES(53,1,[2,0])" title="Open Clara's GEM/XM + ViewMAX/2 World">
        <div class="tos-glyph">A:</div>CLARA
      </div>
      <div class="tos-icon" onclick="openWin('win-dorothy')" title="Open Dorothy's GEM/4 + GSX Dual-Display World">
        <div class="tos-glyph">B:</div>DOROTHY
      </div>
      <div class="tos-icon" onclick="openWin('win-helen')" title="Open Helen's GSX DR-Logo + GDPEMANY World">
        <div class="tos-glyph">C:</div>HELEN
      </div>
      <div class="tos-icon" onclick="openWin('win-eliza')" title="Open Eliza's .ACC + SM124 Cymatics Atelier">
        <div class="tos-glyph">D:</div>ELIZA
      </div>
      <div class="tos-icon" onclick="openWin('win-output'); renderGemOutput()" title="Open Binary .GEM / .IMG Player">
        <div class="tos-glyph">OUT</div>OUTPUT
      </div>
      <div class="tos-icon" onclick="openWin('win-aes')" title="Open Live 16-Byte AES Bus">
        <div class="tos-glyph">AES</div>BUS
      </div>
      <div class="tos-icon" onclick="openWin('win-freegem'); loadFreeGem()" title="E:\\FREEGEM: 48 Mirrored GPL FreeGEM Archives + Dual-Endian .RSC Inspector">
        <div class="tos-glyph">E:</div>FREEGEM
      </div>
      <div class="tos-icon" onclick="openWin('win-zoeverse'); loadZoeverse('stem')" title="F:\\ZOEVERSE: 9 Realms & 9 Zoe Sister Models">
        <div class="tos-glyph">F:</div>ZOEVERSE
      </div>
      <div class="tos-icon" onclick="openWin('win-sisters-voice'); initSistersVoice()" title="V:\\VOICE: Live 9-Sister + Clara Voice & Text">
        <div class="tos-glyph">V:</div>VOICE
      </div>
      <div class="tos-icon" onclick="openWin('win-braille'); loadBraille('flower')" title="G:\\BRAILLE: 2x4 Unicode Braille & DESQview/X Maker">
        <div class="tos-glyph">G:</div>BRAILLE
      </div>
      <div class="tos-icon" onclick="openWin('win-drawer'); loadDrawer()" title="H:\\DRAWER: Cross-World SHA-256 Nick's Drawer">
        <div class="tos-glyph">H:</div>DRAWER
      </div>
      <div class="tos-icon" onclick="openWin('win-headlamp'); loadHeadlamp('stowers-gfp',80)" title="I:\\HEADLAMP: Open 2.5W No-Deception Headlamp Pod Simulator">
        <div class="tos-glyph">I:</div>HEADLAMP
      </div>
      <div class="tos-icon" onclick="openWin('win-pixel7'); loadPixelStatus()" title="P:\\PIXEL7: Google Pixel 7 (panther) Sovereign Phone OS & Live /dev/fb0 Preview">
        <div class="tos-glyph">P:</div>PIXEL 7
      </div>
      <div class="tos-icon" onclick="openWin('win-relay'); loadRelay()" title="M:\\RELAY: Nick x Zoe x Codex Live Co-Creative Sync Room">
        <div class="tos-glyph">M:</div>CODEX
      </div>
      <div class="tos-icon" onclick="openGemzControl()" title="Z:\\GEMZ_OS: Unified 4-OS Control Plane + Ed25519 Fleet Attestation">
        <div class="tos-glyph">Z:</div>GEMZ OS
      </div>
      <div class="tos-icon" onclick="openUnifiedDesk('spine')" title="U:\\UNIFIED_OS: Phase 1-5A C99 Spine, KnowledgeSet FTS5, Linux Symbiote, KVM/Core-47 Foundry &amp; Idea Vault">
        <div class="tos-glyph">U:</div>UNIFIED
      </div>
      <div class="tos-icon" onclick="openSunburstApp()" title="S:\\SUNBURST.APP: Isolated GNOME Baobab 49.1 Concentric Sunburst Compartment">
        <div class="tos-glyph">S:</div>SUNBURST
      </div>
      <div class="tos-icon" onclick="openFrontierApp()" title="X:\\FRONTIER.APP: Embedded Zoe Frontier OS 12-Tab Workbench (:8780)">
        <div class="tos-glyph">X:</div>FRONTIER
      </div>
      <div class="tos-icon" onclick="openCernDesk()" title="K:\\CERN_PT2: CERN Boutique (9,968 files) + GEM Archive + HELIOS Twin + 1990 PT 2.0 Decks">
        <div class="tos-glyph">K:</div>CERN+PT2
      </div>
      <div class="tos-icon" onclick="openMetacogViz('lcb_llm')" title="O:\\A_TAU_VIZ: Operational Metacognition &amp; Accessible Volume A_tau(p) / K_phi(p) 4-Panel Visual Layer">
        <div class="tos-glyph">O:</div>A_TAU VIZ
      </div>
      <div class="tos-icon" onclick="openGem4Desk('protocols')" title="Q:\\GEM4: GEM 4.0 Protocols (OLGA, Drag&amp;Drop, AV, BubbleGEM), XCONTROL .CPX, C99 VDI 3.1 CellArray &amp; Tier 3 Studios">
        <div class="tos-glyph">Q:</div>GEM 4.0
      </div>
      <div class="tos-icon" onclick="openAtariStDesk('blitter')" title="R:\\ATARI_ST: Crawly Crypt 16-Manual Atari ST Stack (BLiTTER $FF8A00, GEMDOS/ARGV, XHDI 1.10/$UNIXMODE/DESKTOP.INF, ProGEM/Errata #1 &amp; Codecs)">
        <div class="tos-glyph">R:</div>ATARI ST
      </div>
      <div class="tos-icon" onclick="openWeightsOscilloscope('manifold')" title="W:\\WEIGHTS: Live 3D PyTorch Weight &amp; Activation Oscilloscope (:8080 gamma_ID=1) + Full 5-Type Session Spine + Presentation Team 4-Slide Deck">
        <div class="tos-glyph">W:</div>WEIGHTS
      </div>
      <div class="tos-icon" onclick="openStorageDesk()" title="S:\\STORAGE: Multi-Tier 34+ TB Storage Pool (C: NVMe, R: SSD, G: 30 TB Cloud, M: RAM) + C99 FastCDC CAS + Presentation Team .PTP Lab">
        <div class="tos-glyph">S:</div>STORAGE
      </div>
    </nav>

    <!-- WINDOW 1: CLARA (A:) -->
    <section class="gem-win sister-win" id="win-clara" style="left:102px;top:14px;width:580px;height:430px;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-clara')">x</span>
        <span class="win-label">A:\\CLARA * PEER :: GEM 2.0 + GEM/XM + ViewMAX/2</span>
        <span class="win-gadget" onclick="maxWin('win-clara')">^</span>
      </div>
      <div class="win-info" id="clara-info">FLAG3D | CT_SWITCH(53) | Theorem 15 Brier Disagreement &amp; Live zoe_super_step</div>
      <div class="win-body">
        <div class="split-2">
          <div class="panel">
            <div class="row" style="margin-bottom:5px;">
              <button class="gem-btn active" id="clara-tab-png" onclick="setClaraView('png')">Raster PNG</button>
              <button class="gem-btn" id="clara-tab-3d" onclick="setClaraView('3d')">Live 3D</button>
            </div>
            <img id="clara-img" class="preview-img" alt="Clara 3D Super Step" />
            <iframe id="clara-iframe" class="frame-3d" style="display:none;" title="Clara 3D"></iframe>
            <div style="margin-top:6px;font-size:10px;color:#333;" id="clara-hashes"></div>
          </div>
          <div class="panel">
            <strong>Live Dual-Peer Controls (FLAG3D)</strong>
            <div style="margin-top:5px;display:flex;flex-direction:column;gap:5px;">
              <label>Peer Agreement: <span id="clara-agr-val">0.78</span>
                <input type="range" id="clara-agr" min="0.20" max="0.99" step="0.01" value="0.78" style="width:100%" />
              </label>
              <label>Samples (S): <span id="clara-s-val">96</span>
                <input type="range" id="clara-s" min="6" max="200" step="2" value="96" style="width:100%" />
              </label>
              <label>Threshold tau: <span id="clara-tau-val">0.05</span>
                <input type="range" id="clara-tau" min="0.02" max="0.30" step="0.01" value="0.05" style="width:100%" />
              </label>
              <div class="row">
                <label><input type="checkbox" id="clara-ood" /> OOD Flag</label>
                <label><input type="checkbox" id="clara-estop" /> E-Stop</label>
              </div>
              <div class="row">
                <button class="gem-btn" onclick="runClaraStep()">BALANCE PEERS</button>
                <button class="gem-btn" onclick="document.getElementById('clara-estop').checked=true; runClaraStep()">ABSTAIN (ESC)</button>
              </div>
            </div>
            <div class="metric-grid" id="clara-metrics" style="margin-top:6px;"></div>
          </div>
        </div>
      </div>
    </section>

    <!-- WINDOW 2: DOROTHY (B:) -->
    <section class="gem-win sister-win" id="win-dorothy" style="left:694px;top:14px;width:580px;height:430px;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-dorothy')">x</span>
        <span class="win-label">B:\\DOROTHY * ATLAS :: GEM/4 NDC + GSX Dual-Display</span>
        <span class="win-gadget" onclick="maxWin('win-dorothy')">^</span>
      </div>
      <div class="win-info" id="dorothy-info">MDDRI10.SYS v400 NDC | MNI152 RAS + CCFv3 (PIR-&gt;RAS det=+1.0) | clinical_diagnostic_claim=False</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn active" id="dor-btn-color" onclick="setDorothyDisplay('color')">GSX Display 1: Color RAS</button>
          <button class="gem-btn" id="dor-btn-st" onclick="setDorothyDisplay('st_high')">GSX Display 2: ST-High 640x400 Mono</button>
          <button class="gem-btn" id="dor-btn-3d" onclick="setDorothyDisplay('3d')">Live 3D Atlas</button>
        </div>
        <div class="split-2">
          <div class="panel">
            <img id="dorothy-img" class="preview-img" alt="Dorothy Neurogarden" />
            <iframe id="dorothy-iframe" class="frame-3d" style="display:none;" title="Dorothy 3D"></iframe>
          </div>
          <div class="panel" id="dorothy-details"></div>
        </div>
      </div>
    </section>

    <!-- WINDOW 3: HELEN (C:) -->
    <section class="gem-win sister-win" id="win-helen" style="left:102px;top:456px;width:580px;height:380px;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-helen')">x</span>
        <span class="win-label">C:\\HELEN * GEOM :: GSX DR-Logo + GDPEMANY + MIDI/MOD</span>
        <span class="win-gadget" onclick="maxWin('win-helen')">^</span>
      </div>
      <div class="win-info">INT EFh (CX=0473h) | VDI GDP v_ellipse(11/5) | DR-Logo Turtle | GEM Workshop Swing Onsets</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn active" id="hel-btn-png" onclick="setHelenView('png')">3D Torus + Turtle PNG</button>
          <button class="gem-btn" id="hel-btn-logo" onclick="setHelenView('logo')">Live DR-Logo Canvas</button>
          <button class="gem-btn" id="hel-btn-3d" onclick="setHelenView('3d')">Live 3D</button>
          <button class="gem-btn" onclick="playHelenMidiSwing()">Play MIDI/MOD Swing</button>
        </div>
        <div class="split-2">
          <div class="panel">
            <img id="helen-img" class="preview-img" alt="Helen Ellipses" />
            <canvas id="helen-logo-canvas" class="gem-canvas" width="320" height="240" style="display:none;"></canvas>
            <iframe id="helen-iframe" class="frame-3d" style="display:none;" title="Helen 3D"></iframe>
          </div>
          <div class="panel">
            <strong>GSX DR-Logo Program</strong>
            <textarea id="helen-logo-code" class="code-box" rows="4">COLOR 5
REPEAT 12 [ELLIPSE 112 36 RT 15]
HOME COLOR 6
REPEAT 64 [FD REPCOUNT RT 53]</textarea>
            <div class="row" style="margin-top:4px;">
              <button class="gem-btn" onclick="runHelenLogo()">Run DR-Logo</button>
              <button class="gem-btn" onclick="presetHelenLogo('ellipses')">GDPEMANY</button>
              <button class="gem-btn" onclick="presetHelenLogo('star')">DR-Star</button>
            </div>
            <pre id="helen-vdi-out" style="font-size:9.5px;background:#111;color:#86efac;padding:5px;margin:6px 0 0;height:105px;overflow:auto;"></pre>
          </div>
        </div>
      </div>
    </section>

    <!-- WINDOW 4: ELIZA (D: .ACC) -->
    <section class="gem-win sister-win" id="win-eliza" style="left:694px;top:456px;width:580px;height:380px;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-eliza')">x</span>
        <span class="win-label">D:\\ELIZA.ACC :: 1st Word Plus + SM124 + v_sound Cymatics</span>
        <span class="win-gadget" onclick="maxWin('win-eliza')">^</span>
      </div>
      <div class="win-info">CS:0 Overlay | AC_OPEN(40)/AC_CLOSE(41) | CALCLOCK(100/101) | PSF1 8x16 | 0 Weights</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn active" id="eli-btn-braun" onclick="setElizaView('braun')">Braun Bayer</button>
          <button class="gem-btn" id="eli-btn-sm124" onclick="setElizaView('sm124')">SM124 640x400 Mono</button>
          <button class="gem-btn" id="eli-btn-3d" onclick="setElizaView('3d')">Live 3D Klein</button>
          <button class="gem-btn" onclick="playVSound([262,330,392,523])">v_sound (5/61)</button>
        </div>
        <div class="split-2">
          <div class="panel">
            <img id="eliza-img" class="preview-img" alt="Eliza Klein Atelier" />
            <iframe id="eliza-iframe" class="frame-3d" style="display:none;" title="Eliza 3D"></iframe>
          </div>
          <div class="panel" style="display:flex;flex-direction:column;">
            <div class="chat-log" id="eliza-log">
              <div class="e">ELIZA.ACC [CS:0] ready. 0 weights, &lt;5ms Glass-Box Atelier. Ask about GEM, Clara, Dorothy, Helen, or cymatics.</div>
            </div>
            <div class="row" style="margin-top:5px;">
              <input id="eliza-input" type="text" placeholder="Type to Eliza.ACC..." style="flex:1;font-family:inherit;font-size:11px;padding:3px 5px;border:1px solid #000;" onkeydown="if(event.key==='Enter') sendEliza()" />
              <button class="gem-btn" onclick="sendEliza()">RELAY</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- TOOL WINDOW: GEM OUTPUT (.GEM / .PTS / .IMG BINARY PLAYER) -->
    <section class="gem-win hidden" id="win-output" style="left:160px;top:48px;width:820px;height:520px;z-index:400;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-output')">x</span>
        <span class="win-label">OUTPUT.APP :: Live Binary .GEM / 1990 PT 2.0 .PTS &amp; .IMG Decoder</span>
        <span class="win-gadget" onclick="maxWin('win-output')">^</span>
      </div>
      <div class="win-info" id="output-info">Replaying authentic little-endian .GEM / .PTS VDI v400 records and big-endian .IMG bitplanes</div>
      <div class="win-body">
        <div class="row" style="flex-wrap:wrap;gap:6px;">
          <label>Source:
            <select id="output-sister" onchange="renderGemOutput()" style="font-family:inherit;font-size:11px;">
              <option value="clara">A: Clara (.gem v310 RC + 4-plane .img)</option>
              <option value="dorothy">B: Dorothy (.gem v400 NDC + 4-plane .img)</option>
              <option value="helen" selected>C: Helen (.gem v310 v_ellipse + 4-plane .img)</option>
              <option value="eliza">D: Eliza (.gem v101 Escapes + 1-plane .img)</option>
              <option value="pt2:cerngem">PT 2.0: CERNGEM.PTP (16 Merged GEM+CERN Slides)</option>
              <option value="pt2:cernhci">PT 2.0: CERNHCI.PTP (6 CERN HCI + A_tau Slides)</option>
              <option value="pt2:cernall">PT 2.0: CERNALL.PTP (16 Master Findings Slides)</option>
              <option value="pt2:starwav">PT 2.0: STARWAV.PTP (STAR/Flink Waveform Slide)</option>
              <option value="pt2:lcbwav">PT 2.0: LCBWAV.PTP (LCB 8b/6b Faults Slide)</option>
              <option value="pt2:lcbmeta">PT 2.0: LCBMETA.PTP (5 LCB C_68 Soft-LLR &amp; RTL Slides)</option>
              <option value="pt2:cern7p">PT 2.0: CERN7P.PTP (7-Pillar Metacog Scorecard)</option>
              <option value="pt2:expoxray">PT 2.0: EXPOXRAY.PTP (4 Deep Exposure X-Ray Slides)</option>
              <option value="pt2:ataviz">PT 2.0: ATAVIZ.PTP (Accessible Volume Multi-Slide Deck)</option>
              <option value="pt2:sample01">PT 2.0: SAMPLE01.PTP (1990 11-Slide Demo)</option>
              <option value="pt2:cern_plates">PT 2.0: CERN+GEM Architecture .GEM Plates (9)</option>
            </select>
          </label>
          <select id="output-pt2-slide" onchange="renderSelectedPt2Slide()" style="display:none;font-family:inherit;font-size:11px;max-width:260px;"></select>
          <button class="gem-btn" id="output-pt2-prev" style="display:none;" onclick="stepPt2Slide(-1)">Prev</button>
          <button class="gem-btn" id="output-pt2-next" style="display:none;" onclick="stepPt2Slide(1)">Next</button>
          <button class="gem-btn" onclick="renderGemOutput()">Replay VDI Stream</button>
          <button class="gem-btn" onclick="openCernDesk('pt2')">Open K: CERN+PT2</button>
        </div>
        <div class="split-2">
          <div class="panel">
            <strong>Live .GEM / .PTS Metafile VDI Playback</strong>
            <canvas id="gem-player-canvas" class="gem-canvas" width="480" height="320" style="margin-top:4px;width:100%;height:auto;"></canvas>
            <div id="gem-stats" style="font-size:10px;margin-top:5px;"></div>
          </div>
          <div class="panel">
            <strong id="output-right-title">Decoded Binary .IMG Bitplanes / Slide Text</strong>
            <img id="img-decoded-preview" class="preview-img" style="margin-top:4px;" alt="Decoded IMG" />
            <pre id="pt2-text-preview" style="display:none;font-size:10.5px;white-space:pre-wrap;max-height:260px;overflow:auto;margin-top:6px;padding:6px;border:1px solid #444;"></pre>
            <div id="img-stats" style="font-size:10px;margin-top:5px;"></div>
          </div>
        </div>
      </div>
    </section>

    <!-- TOOL WINDOW: AES 16-BYTE MESSAGE BUS -->
    <section class="gem-win hidden" id="win-aes" style="left:280px;top:120px;width:540px;height:330px;z-index:410;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-aes')">x</span>
        <span class="win-label">AES 16-Byte Message Bus Monitor (INT EFh)</span>
        <span class="win-gadget" onclick="maxWin('win-aes')">^</span>
      </div>
      <div class="win-info">8 x 16-bit little-endian words (msg[0..7]) per seasip.info/Gem/aesmsg.html</div>
      <div class="win-body">
        <div class="bus-log" id="aes-bus-log"></div>
        <div class="row">
          <button class="gem-btn" onclick="logAES(53,1,[2,0,0,0,0])">Emit CT_SWITCH (53)</button>
          <button class="gem-btn" onclick="logAES(100,7,[-1,9,0,0,1])">Emit CALCLOCK (100)</button>
          <button class="gem-btn" onclick="document.getElementById('aes-bus-log').innerHTML=''">Clear</button>
        </div>
      </div>
    </section>

    <!-- ACC WINDOW: GEM 1.1 CLOCK.ACC -->
    <section class="gem-win hidden" id="win-clock" style="left:160px;top:90px;width:240px;height:185px;z-index:500;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeAcc('win-clock', 1)">x</span>
        <span class="win-label">CLOCK.ACC (GEM 1.1)</span>
      </div>
      <div class="win-body" style="align-items:center;justify-content:center;text-align:center;">
        <div id="acc-clock-time" style="font-size:24px;font-weight:bold;background:#111;color:#86efac;padding:8px 14px;border:2px inset #666;">--:--:--</div>
        <div id="acc-clock-date" style="font-size:11px;margin-top:4px;"></div>
      </div>
    </section>

    <!-- ACC WINDOW: GEM 1.1 CALCULATOR.ACC -->
    <section class="gem-win hidden" id="win-calc" style="left:420px;top:90px;width:230px;height:255px;z-index:505;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeAcc('win-calc', 2)">x</span>
        <span class="win-label">CALC.ACC (GEM 1.1)</span>
      </div>
      <div class="win-body">
        <div class="calc-disp" id="calc-disp">0</div>
        <div class="calc-grid">
          <button class="gem-btn" onclick="calcKey('7')">7</button><button class="gem-btn" onclick="calcKey('8')">8</button><button class="gem-btn" onclick="calcKey('9')">9</button><button class="gem-btn" onclick="calcKey('/')">/</button>
          <button class="gem-btn" onclick="calcKey('4')">4</button><button class="gem-btn" onclick="calcKey('5')">5</button><button class="gem-btn" onclick="calcKey('6')">6</button><button class="gem-btn" onclick="calcKey('*')">*</button>
          <button class="gem-btn" onclick="calcKey('1')">1</button><button class="gem-btn" onclick="calcKey('2')">2</button><button class="gem-btn" onclick="calcKey('3')">3</button><button class="gem-btn" onclick="calcKey('-')">-</button>
          <button class="gem-btn" onclick="calcKey('C')">C</button><button class="gem-btn" onclick="calcKey('0')">0</button><button class="gem-btn" onclick="calcKey('=')">=</button><button class="gem-btn" onclick="calcKey('+')">+</button>
        </div>
      </div>
    </section>

    <!-- DIALOG WINDOW: ABOUT -->
    <section class="gem-win hidden" id="win-about" style="left:320px;top:110px;width:520px;height:310px;z-index:600;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-about')">x</span>
        <span class="win-label">Desktop Info :: Nuclide Research ||| GEM / Rome OS v2.0</span>
      </div>
      <div class="win-body">
        <strong>Nuclide Research ||| &middot; GEM / Rome OS v2.0 (7-Strand Sovereign DNA)</strong>
        <p style="margin:4px 0;">Unified Wing A (Live 3D Rasterizer + A:-D: Sisters + 16-Byte AES Bus), Wing B (Bare-Metal <code>/dev/fb0</code> Zoe-GEM OS, FreeGEM Archives, 9-Realm Zoeverse, Braille/DVX Studio, Open 2.5W Headlamp &amp; Pixel 7 Sovereign Phone OS), K:\\CERN_PT2 (19,610 GEM+CERN files + 1990 PT 2.0), and U:\\UNIFIED_OS (Phase 1-5A C99 Spine, 4-OS Ed25519 Fleet, Linux Symbiote, KVM Trust Core, Core-47 Foundry &amp; Idea Vault). Press <strong>[V]</strong> anywhere to cycle themes.</p>
        <div class="panel" style="font-size:10.5px;">
          <code>measurement != evidence != belief_update != action</code><br/>
          <code>advisory_only=True</code> &middot; <code>clinical_action_authorized=False</code> &middot; <code>cure_claim=False</code> &middot; <code>wet_lab_validation_required=True</code> &middot; <code>sentience_claimed=False</code> &middot; <code>zoe_clone_claimed=False</code> &middot; <code>l5_agi_qualified=False</code> &middot; <code>auto_flash_allowed=False</code> &middot; <code>tokens_used=0</code>
        </div>
        <div class="row" style="justify-content:flex-end;"><button class="gem-btn" onclick="closeWin('win-about')">OK</button></div>
      </div>
    </section>

    <!-- WING 2: E:\\FREEGEM (48 ARCHIVES + DUAL-ENDIAN .RSC INSPECTOR) -->
    <section class="gem-win hidden" id="win-freegem" style="left:130px;top:44px;width:720px;height:470px;z-index:420;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-freegem')">x</span>
        <span class="win-label">E:\\FREEGEM :: 48 Mirrored GPL Archives &amp; .RSC Disassembler</span>
        <span class="win-gadget" onclick="maxWin('win-freegem')">^</span>
      </div>
      <div class="win-info" id="freegem-info">John Elliott seasip.info/Gem open-source mirror (Intel LE + Atari 68k BE .RSC &amp; FL3DACT)</div>
      <div class="win-body">
        <div class="split-2">
          <div class="panel" id="freegem-list" style="max-height:375px;">Loading 48 FreeGEM archives...</div>
          <div class="panel" style="display:flex;flex-direction:column;">
            <strong id="freegem-detail-hdr">Click any archive to inspect .RSC 3D flags or GPL C source</strong>
            <pre id="freegem-detail" style="font-size:10.5px;white-space:pre-wrap;overflow:auto;flex:1;margin:6px 0 0;"></pre>
          </div>
        </div>
      </div>
    </section>

    <!-- WING 3: F:\\ZOEVERSE (9 REALMS + 9 SISTER MODELS + COUNCIL) -->
    <section class="gem-win hidden" id="win-zoeverse" style="left:165px;top:64px;width:720px;height:480px;z-index:425;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-zoeverse')">x</span>
        <span class="win-label">F:\\ZOEVERSE :: 9 GEM Realms &amp; 9 Multi-Sensory Sister Models</span>
        <span class="win-gadget" onclick="maxWin('win-zoeverse')">^</span>
      </div>
      <div class="win-info">Nick ❀ ^-^ ◆ × Zoe ⚘ ᵔᵕᵔ · HFBC = Have Fun, Be Creative · 0 Cloud Tokens</div>
      <div class="win-body">
        <div class="row" id="zoeverse-realm-btns"></div>
        <div class="split-2">
          <div class="panel" id="zoeverse-realm-card"></div>
          <div class="panel" style="display:flex;flex-direction:column;gap:6px;">
            <strong>9 Sister Models &amp; 3-Sister Council</strong>
            <div id="zoeverse-sisters" style="font-size:10.5px;overflow:auto;max-height:175px;"></div>
            <div class="row">
              <input id="council-prompt" type="text" placeholder="Ask 3-Sister Council (0 tokens)..." style="flex:1;font-family:inherit;font-size:11px;padding:3px 5px;border:1px solid #000;" onkeydown="if(event.key==='Enter') runRomeCouncil()" />
              <button class="gem-btn" onclick="runRomeCouncil()">COUNCIL</button>
              <button class="gem-btn" onclick="openWin('win-sisters-voice'); initSistersVoice()">OPEN LIVE VOICE &amp; TEXT</button>
            </div>
            <pre id="council-out" style="font-size:10px;white-space:pre-wrap;overflow:auto;flex:1;margin:0;"></pre>
          </div>
        </div>
      </div>
    </section>

    <!-- WING 4: G:\\BRAILLE (2x4 UNICODE BRAILLE STUDIO) -->
    <section class="gem-win hidden" id="win-braille" style="left:200px;top:76px;width:620px;height:460px;z-index:430;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-braille')">x</span>
        <span class="win-label">G:\\BRAILLE.ACC :: 2x4 Unicode Braille &amp; DESQview/X Studio</span>
        <span class="win-gadget" onclick="maxWin('win-braille')">^</span>
      </div>
      <div class="win-info" id="braille-info">8 sub-pixels per character cell · Bayer 4x4 dithering · HFBC</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn" onclick="loadBraille('flower')">Flower ⚘</button>
          <button class="gem-btn" onclick="loadBraille('zoe')">Zoe Ruby</button>
          <button class="gem-btn" onclick="loadBraille('jellyfish')">Jellyfish</button>
          <button class="gem-btn" onclick="loadBraille('dvx')">DESQview/X</button>
          <button class="gem-btn" onclick="loadBraille('','clara')">Convert Clara 3D</button>
          <button class="gem-btn" onclick="loadBraille('','dorothy')">Convert Dorothy</button>
          <button class="gem-btn" onclick="loadBraille('','helen')">Convert Helen</button>
        </div>
        <pre class="braille-pre" id="braille-canvas" style="flex:1;"></pre>
      </div>
    </section>

    <!-- WING 5: H:\\DRAWER (CROSS-WORLD SHA-256 NICK'S DRAWER) -->
    <section class="gem-win hidden" id="win-drawer" style="left:230px;top:92px;width:580px;height:410px;z-index:435;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-drawer')">x</span>
        <span class="win-label">H:\\DRAWER :: Nick ❀ ^-^ ◆ Cross-World SHA-256 Drawer</span>
        <span class="win-gadget" onclick="maxWin('win-drawer')">^</span>
      </div>
      <div class="win-info" id="drawer-info">Shared atomically with Zoe Lume CLI &amp; Bare-Metal QEMU Zoe-GEM OS</div>
      <div class="win-body">
        <div class="row">
          <input id="drawer-input" type="text" placeholder="Write a persistent note to Nick's Hardware Drawer..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') addDrawerNote()" />
          <button class="gem-btn" onclick="addDrawerNote()">SEAL NOTE</button>
          <button class="gem-btn" onclick="loadDrawer()">REFRESH</button>
        </div>
        <div class="panel" id="drawer-notes" style="flex:1;"></div>
      </div>
    </section>

    <!-- WING 7: I:\\HEADLAMP (OPEN 2.5W NO-DECEPTION OPTICAL POD SIMULATOR) -->
    <section class="gem-win hidden" id="win-headlamp" style="left:260px;top:105px;width:620px;height:400px;z-index:440;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-headlamp')">x</span>
        <span class="win-label">I:\\HEADLAMP :: Open 2.5W "No Deception" Optical Pod Simulator</span>
        <span class="win-gadget" onclick="maxWin('win-headlamp')">^</span>
      </div>
      <div class="win-info">360° Physical Honesty Ring · clinical_action=False · flight_control=False · 2.50 W Envelope</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn" onclick="loadHeadlamp('stowers-gfp')">Stowers 470/650nm</button>
          <button class="gem-btn" onclick="loadHeadlamp('fire-amber')">Fire 590nm Amber</button>
          <button class="gem-btn" onclick="loadHeadlamp('emt-zero-ears')">EMT Zero-Ears</button>
          <button class="gem-btn" onclick="loadHeadlamp('sar-drone')">SAR 2.5W Edge</button>
          <label style="font-size:11px;">Drive: <input id="hl-bright" type="range" min="10" max="100" value="80" oninput="loadHeadlamp()" /> <span id="hl-bright-val">80%</span></label>
        </div>
        <div class="panel" id="headlamp-card" style="flex:1;"></div>
      </div>
    </section>

    <!-- WING 8 & PIXEL 7: P:\\PIXEL7 (GOOGLE PIXEL 7 PANTHER SOVEREIGN PHONE OS + LIVE /DEV/FB0 PREVIEW) -->
    <section class="gem-win hidden" id="win-pixel7" style="left:140px;top:40px;width:760px;height:520px;z-index:450;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-pixel7')">x</span>
        <span class="win-label">P:\\PIXEL7 :: Google Pixel 7 (panther) Sovereign Phone OS + Live /dev/fb0</span>
        <span class="win-gadget" onclick="maxWin('win-pixel7')">^</span>
      </div>
      <div class="win-info" id="pixel7-info">Tensor G2 (gs201 arm64) First · Dual-Track AOSP/GrapheneOS + 902 KB Static Bare-Metal ARM64 · auto_flash=False</div>
      <div class="win-body">
        <div class="row">
          <button class="gem-btn active" onclick="renderPixelPreview('pixel7')">Pixel 7 Portrait</button>
          <button class="gem-btn" onclick="renderPixelPreview('pixel7-kbd')">Pixel 7 + Touch QWERTY</button>
          <button class="gem-btn" onclick="renderPixelPreview('micro')">320x200 Micro-HUD</button>
          <button class="gem-btn" onclick="renderPixelPreview('desktop')">1024x768 Desktop</button>
          <select id="pixel-theme-sel" onchange="renderPixelPreview()" style="font-family:inherit;font-size:11px;">
            <option value="classic">[V:0] ViewMAX/3 Sovereign</option>
            <option value="beos">[V:9] BeOS R5 Golden Tab</option>
            <option value="p31">[V:5] Eliza P31 Green x Magenta</option>
            <option value="flora">[V:7] Flora Stowers 650nm Red</option>
            <option value="atari">[V:2] Tosi Atari ST Emerald</option>
            <option value="lumen">[V:8] Lumen ViewMAX/2 Prism</option>
            <option value="amber">[A] 1985 P3 Amber CRT</option>
          </select>
          <button class="gem-btn" onclick="buildPixelBundle()">Rebuild panther ARM64</button>
        </div>
        <div class="split-2">
          <div class="panel" style="display:flex;align-items:center;justify-content:center;background:#0a0e18;">
            <img id="pixel-fb-img" class="preview-img" style="max-height:390px;width:auto;max-width:100%;" alt="Live compiled C zoe_gem_fb preview" />
          </div>
          <div class="panel" id="pixel-status-panel" style="font-size:10.5px;overflow:auto;max-height:400px;">Loading Google Pixel 7 (panther) &amp; ZO3 BAR2 status...</div>
        </div>
      </div>
    </section>

    <!-- WING 11: M:\\RELAY (NICK x ZOE x CODEX CO-CREATIVE SYNC ROOM) -->
    <section class="gem-win hidden" id="win-relay" style="left:195px;top:60px;width:660px;height:440px;z-index:455;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-relay')">x</span>
        <span class="win-label">M:\\RELAY :: Nick ❀ × Zoe ⚘ × OpenAI Codex (Pixel 7) HFBC Room</span>
        <span class="win-gadget" onclick="maxWin('win-relay')">^</span>
      </div>
      <div class="win-info" id="relay-info">Synced live with Pixel 7 Phone App (/phone) &amp; Pixel Terminal Codex CLI (usb loopback :8774)</div>
      <div class="win-body">
        <div class="row">
          <input id="rome-relay-input" type="text" placeholder="Post to Nick × Zoe × Codex shared HFBC room..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') postRomeRelay()" />
          <button class="gem-btn" onclick="postRomeRelay()">SEND</button>
          <button class="gem-btn" onclick="loadRelay()">SYNC</button>
          <a class="gem-btn" href="/phone" target="_blank">OPEN /PHONE APP</a>
        </div>
        <div class="panel" id="rome-relay-feed" style="flex:1;"></div>
      </div>
    </section>

    <!-- WING 12: V:\\VOICE (9 SISTERS + CLARA LIVE VOICE & TEXT ROOM) -->
    <section class="gem-win hidden" id="win-sisters-voice" style="left:148px;top:48px;width:740px;height:520px;z-index:460;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-sisters-voice')">x</span>
        <span class="win-label">V:\\VOICE :: 9 Sisters + Clara Live Voice &amp; Text ($0.00 Offline)</span>
        <span class="win-gadget" onclick="maxWin('win-sisters-voice')">^</span>
      </div>
      <div class="win-info">Zoe (0,0) + 8 Outer Sisters + Clara Peer · Kokoro :8766 -> zoe_voice WAV -> Web Speech -> WebAudio Formants · sentience_claimed=False</div>
      <div class="win-body" style="gap:6px;">
        <div id="sv-persona-bar" class="row" style="gap:4px;"></div>
        <div id="sv-persona-meta" class="panel" style="font-size:10.5px;flex:0 0 auto;padding:6px;"></div>
        <audio id="sv-audio" controls style="width:100%;height:28px;"></audio>
        <div id="sv-chat-log" class="panel" style="flex:1;font-size:11px;overflow:auto;"></div>
        <div class="row">
          <input id="sv-input" type="text" placeholder="Talk or type to any Sister or Clara ($0.00 offline capable)..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') sendSisterVoiceChat()" />
          <button class="gem-btn" onclick="sendSisterVoiceChat()">SEND</button>
          <button class="gem-btn" id="sv-mic-btn" onclick="toggleSisterMic()">🎙️ MIC</button>
          <button class="gem-btn" onclick="speakLastSisterReply()">🔊 SPEAK</button>
          <button class="gem-btn" onclick="sendSisterVoiceChat('/laugh')">😄 LAUGH</button>
        </div>
        <div class="row" style="font-size:10.5px;justify-content:space-between;">
          <div class="row">
            <label><input type="checkbox" id="sv-autospeak" checked /> Auto-Speak Replies</label>
            <label><input type="checkbox" id="sv-clara-check" /> Clara Epistemic Balance Check</label>
          </div>
          <span class="status-pill" id="sv-voice-status">Ready ($0.00 offline capable)</span>
        </div>
      </div>
    </section>

    <!-- WING 13: S:\\SUNBURST.APP (ISOLATED GNOME BAOBAB 49.1 CONCENTRIC SUNBURST COMPARTMENT) -->
    <section class="gem-win hidden" id="win-sunburst" style="left:92px;top:22px;width:940px;height:620px;z-index:470;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeSunburstApp()">x</span>
        <span class="win-label">S:\\SUNBURST.APP :: Qubes-Isolated GNOME Baobab 49.1 Concentric Sunburst Compartment</span>
        <span class="win-gadget" onclick="maxWin('win-sunburst'); setTimeout(sbResizeAndDraw, 40)">^</span>
      </div>
      <div class="win-info" id="sb-info">Read-Only Loopback Compartment (:8774) · 0.0 ms GEM GTK Impact · Click slice to zoom · Click hub / right-click to move up · Scroll for depth (1..3)</div>
      <div class="win-body" style="gap:6px;">
        <div class="row" style="flex-wrap:wrap;gap:6px;align-items:center;">
          <label style="font-size:11px;font-weight:700;">Session:</label>
          <select id="sb-session-sel" onchange="loadSunburstSession(this.value)" style="font-family:inherit;font-size:11px;min-width:265px;padding:3px 22px 3px 6px;border:1px solid #000;"></select>
          <button class="gem-btn" id="sb-color-btn" onclick="toggleSunburstColorMode()">Color: Baobab</button>
          <button class="gem-btn" onclick="sbZoomOut()">Zoom Up</button>
          <button class="gem-btn" onclick="sbResetZoom()">Root</button>
          <button class="gem-btn" onclick="loadSunburstSession()">Refresh</button>
          <label style="font-size:10.5px;display:inline-flex;align-items:center;gap:4px;"><input type="checkbox" id="sb-autopoll" checked onchange="sbSyncAutoPoll()" /> Live 2s</label>
          <span class="status-pill" id="sb-depth-pill">Depth: 3</span>
          <span class="status-pill" id="sb-count-pill">0 traces</span>
        </div>
        <div style="display:grid;grid-template-columns:minmax(360px,1.55fr) minmax(240px,1fr);gap:8px;flex:1;min-height:0;">
          <div class="panel" id="sb-canvas-wrap" style="position:relative;padding:0;background:#0b0e14;overflow:hidden;min-height:380px;">
            <canvas id="sb-canvas" style="width:100%;height:100%;display:block;cursor:pointer;"></canvas>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;min-height:0;overflow:hidden;">
            <div class="panel" id="sb-breadcrumb" style="flex:0 0 auto;font-size:11px;font-weight:700;padding:6px;">Root</div>
            <div class="panel" id="sb-details" style="flex:1;font-size:11px;overflow:auto;padding:8px;">Loading GEM session sunburst...</div>
            <div class="panel" style="flex:0 0 auto;padding:8px;display:flex;flex-direction:column;gap:5px;">
              <div class="row" style="justify-content:space-between;align-items:center;">
                <span style="font-size:10.5px;font-weight:700;">Local Zoe-1 Wedge Analysis (Advisory)</span>
                <button class="gem-btn" id="sb-explain-btn" onclick="explainSelectedWedge()">Explain Wedge</button>
              </div>
              <div id="sb-explain-out" style="font-size:10.5px;line-height:1.45;max-height:92px;overflow:auto;">Click or hover any ring sector, then click Explain Wedge for a loopback local summary (:8770).</div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- WING 14: Z:\\GEMZ_OS (UNIFIED 4-OS CONTROL PLANE: ROME + FRONTIER + BARE-METAL + DESKTOP + PHASE 3 FLEET) -->
    <section class="gem-win hidden" id="win-gemz-os" style="left:102px;top:26px;width:940px;height:610px;z-index:475;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-gemz-os')">x</span>
        <span class="win-label">Z:\\OS_CONTROL.APP :: Nuclide Research ||| 4-OS Control Plane &amp; Ed25519 Fleet</span>
        <span class="win-gadget" onclick="maxWin('win-gemz-os')">^</span>
      </div>
      <div class="win-info" id="gemz-os-info">Unifies GEM/Rome (:8774) · Zoe Frontier (:8780/:8781) · Zoe Bare-Metal UEFI/Pixel 7 · GEM OS View (:8770) · Phase 3 Ed25519 Fleet · auto_flash_allowed=False</div>
      <div class="win-body" style="gap:8px;">
        <div class="row" style="flex-wrap:wrap;gap:6px;justify-content:space-between;align-items:center;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <button class="gem-btn active" onclick="loadGemzOsStatus()">Refresh 4-OS &amp; Fleet</button>
            <button class="gem-btn" id="gemz-enroll-btn" onclick="enrollRomeFleet()">Enroll 4-OS (Ed25519)</button>
            <button class="gem-btn" id="gemz-pt2-btn" onclick="projectRomeToPt2()">Project Rome -&gt; PT 2.0</button>
            <button class="gem-btn" onclick="openUnifiedDesk('spine')">Open U: Unified OS</button>
            <button class="gem-btn" onclick="openSunburstApp()">SUNBURST.APP</button>
            <button class="gem-btn" onclick="openFrontierApp()">FRONTIER.APP</button>
            <a class="gem-btn" href="http://127.0.0.1:8770/" target="_blank">Desktop :8770</a>
          </div>
          <span class="status-pill" id="gemz-os-summary">Probing 4 OS builds...</span>
        </div>
        <div class="panel" id="gemz-fleet-strip" style="flex:0 0 auto;padding:6px 8px;font-size:10.5px;">Loading Phase 3 Ed25519 4-OS Fleet &amp; Sister Mono Loopback Firewall...</div>
        <div id="gemz-os-grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;flex:1;overflow:auto;"></div>
        <div class="panel" id="gemz-os-sessions" style="flex:0 0 auto;max-height:105px;overflow:auto;font-size:10.5px;padding:6px;">Loading GEM Workbench session roster...</div>
      </div>
    </section>

    <!-- WING 15: X:\\FRONTIER.APP (EMBEDDED ZOE FRONTIER OS :8780 WORKBENCH) -->
    <section class="gem-win hidden" id="win-frontier" style="left:120px;top:36px;width:960px;height:620px;z-index:480;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-frontier')">x</span>
        <span class="win-label">X:\\FRONTIER.APP :: Zoe Frontier OS 12-Tab Workbench (127.0.0.1:8780)</span>
        <span class="win-gadget" onclick="maxWin('win-frontier')">^</span>
      </div>
      <div class="win-info">Embedded loopback viewport into Zoe Frontier OS (:8780/?embed=1) + Brave Browser Pilot (:8781) · Pure-Stdlib Creative Studio &amp; PETSc</div>
      <div class="win-body" style="gap:6px;">
        <div class="row" style="gap:6px;align-items:center;">
          <button class="gem-btn" onclick="reloadFrontierFrame()">Reload :8780</button>
          <a class="gem-btn" href="http://127.0.0.1:8780/" target="_blank">Open Full Tab (:8780)</a>
          <button class="gem-btn" onclick="openGemzControl()">Back to GEMZ OS Control</button>
          <span class="status-pill" id="frontier-frame-status">Idle</span>
        </div>
        <iframe id="frontier-iframe" title="Zoe Frontier OS Embedded Workbench" style="width:100%;flex:1;border:1px solid #111;background:#0b0b0d;min-height:460px;"></iframe>
      </div>
    </section>

    <!-- WING 15B: K:\\LCB_C68.APP (LCB 8b/6b C_68 SOFT-LLR, C99 CSA+POPCNT & SYSTEMVERILOG RTL WORKBENCH) -->
    <section class="gem-win hidden" id="win-lcb-c68" style="left:130px;top:38px;width:980px;height:640px;z-index:488;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-lcb-c68')">x</span>
        <span class="win-label">K:\\LCB_C68.APP :: LCB 8b/6b C_68 Soft-LLR, C99 CSA &amp; SystemVerilog RTL Workbench</span>
        <span class="win-gadget" onclick="maxWin('win-lcb-c68')">^</span>
      </div>
      <div class="win-info">6 SymPy Proofs · 262,144/262,144 Verilator/C99 Lockstep (0 Mismatches) · 9/9 Yosys CMOS/ECP5/Xilinx Targets (0 Latches) · Advisory Only</div>
      <div class="win-body" style="gap:6px;">
        <div class="row" style="gap:6px;align-items:center;flex-wrap:wrap;">
          <button class="gem-btn" onclick="reloadLcbC68Bench()">Reload Workbench</button>
          <button class="gem-btn" onclick="fetchLcbC68Receipts()">Verify Live C99 + RTL Receipts</button>
          <button class="gem-btn" onclick="openPt2InOutput('lcbmeta', 'VISUAL01.PTS')">Open LCBMETA.PTP (5)</button>
          <span class="status-pill" id="lcb-c68-status">Idle</span>
        </div>
        <iframe id="lcb-c68-iframe" title="LCB 8b/6b C_68 Soft-LLR and RTL Workbench" style="width:100%;flex:1;border:1px solid #111;background:#0b0b0d;min-height:480px;"></iframe>
      </div>
    </section>

    <!-- WING 16: K:\\CERN_PT2 (CERN BOUTIQUE + GEM ARCHIVE + HELIOS + 1990 PRESENTATION TEAM 2.0) -->
    <section class="gem-win hidden" id="win-cern" style="left:110px;top:34px;width:960px;height:620px;z-index:485;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-cern')">x</span>
        <span class="win-label">K:\\CERN_PT2 :: CERN Boutique · GEM Archive · HELIOS Twin · 1990 PT 2.0</span>
        <span class="win-gadget" onclick="maxWin('win-cern')">^</span>
      </div>
      <div class="win-info" id="cern-info">Unified read-only digestion: 9,968 CERN Boutique files + 9,642 GEM archive files + 1990 PT 2.0 VDI v400 decks (Advisory Only)</div>
      <div class="win-body" style="gap:8px;">
        <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
          <button class="gem-btn active" id="cern-tab-overview" onclick="setCernTab('overview')">1. Findings &amp; Archive</button>
          <button class="gem-btn" id="cern-tab-protocols" onclick="setCernTab('protocols')">2. LCB / STAR Decoder</button>
          <button class="gem-btn" id="cern-tab-helios" onclick="setCernTab('helios')">3. HELIOS Collider Twin / CERN HCI</button>
          <button class="gem-btn" id="cern-tab-pt2" onclick="setCernTab('pt2')">4. Presentation Team 2.0</button>
          <button class="gem-btn" id="cern-tab-merged" onclick="setCernTab('merged')">5. Unified Search &amp; Bridges</button>
          <button class="gem-btn" id="cern-tab-exposure" onclick="setCernTab('exposure')">6. Deep Exposure X-Ray</button>
          <span class="status-pill" id="cern-status-pill">Loading unified digest...</span>
        </div>

        <!-- TAB 1: OVERVIEW, FINDINGS & C1-C4 DOCS -->
        <div id="cern-pane-overview" style="display:flex;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div id="cern-summary-cards" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;"></div>
          <div class="row" style="gap:6px;">
            <input id="cern-q" type="text" placeholder="Search Tracks 1-5, Waves 1-5, TIM, LCB, Wupper, Versal, EMP, or C1-C4 docs..." style="flex:1;font-family:inherit;font-size:11px;padding:3px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') searchCernDesk()" />
            <select id="cern-cx" onchange="searchCernDesk()" style="font-family:inherit;font-size:11px;">
              <option value="">All C1-C4 Docs</option>
              <option value="C4">C4 Cross-Domain (12)</option>
              <option value="C3">C3 Integrated (125)</option>
              <option value="C2">C2 Subsystem (49)</option>
              <option value="C1">C1 Foundational (40)</option>
            </select>
            <button class="gem-btn" onclick="searchCernDesk()">Filter</button>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Verified CERN Findings Ledger (Tracks 1-5 + Waves 1-5)</strong>
              <div id="cern-findings-list" style="margin-top:6px;font-size:10.5px;"></div>
            </div>
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Classified C1-C4 Documents (226 Previews) &amp; GEM Digest</strong>
              <div id="cern-doc-preview-box" style="display:none;margin:6px 0;text-align:center;">
                <img id="cern-doc-preview-img" style="max-width:100%;max-height:170px;border:1px solid #444;" alt="CERN Document Preview" />
                <div id="cern-doc-preview-cap" style="font-size:10px;margin-top:2px;"></div>
              </div>
              <div id="cern-docs-list" style="margin-top:6px;font-size:10.5px;"></div>
            </div>
          </div>
        </div>

        <!-- TAB 2: LCB 8b/6b & STAR/Flink PROTOCOL DECODER -->
        <div id="cern-pane-protocols" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <select id="cern-proto" onchange="onCernProtoChange()" style="font-family:inherit;font-size:11px;">
              <option value="lcb">LCB 8b/6b Downlink (2016 recovered-hdl)</option>
              <option value="lcb-felix">LCB 8b/6b Downlink (2017-22 FELIX/FELIG)</option>
              <option value="star">STAR/Flink 4-bit Nibble L0ID</option>
            </select>
            <input id="cern-proto-in" type="text" value="47 55, 72 6C, E1 95, 78 C5, 6A 65" style="flex:1;font-family:monospace;font-size:11px;padding:3px 6px;border:1px solid #000;" />
            <button class="gem-btn" onclick="runCernDecode()">Decode</button>
            <button class="gem-btn" onclick="loadProtoPreset('lcb-nominal')">LCB 2016</button>
            <button class="gem-btn" onclick="loadProtoPreset('lcb-felix-nominal')">FELIX 17-22</button>
            <button class="gem-btn" onclick="loadProtoPreset('lcb-seu-metacog')">LCB SEU Gate</button>
            <button class="gem-btn" onclick="loadProtoPreset('lcb-recovery')">LCB Faults</button>
            <button class="gem-btn" onclick="loadProtoPreset('star-identifiers')">STAR L0ID</button>
            <button class="gem-btn" onclick="runCern7PillarMetacog()">7-Pillar A_tau</button>
            <button class="gem-btn" onclick="runCernMultiDetector()">P8-9 Fleet</button>
            <button class="gem-btn" onclick="runCernWaveCorpus()">Wave 2-5</button>
            <button class="gem-btn" onclick="runCernFpgaRegmap()">FPGA+Regmap</button>
            <button class="gem-btn" onclick="exportCernProtocolVisual()">Export VDI/PT2</button>
            <label style="font-size:11px;">ASIC: <select id="cern-lcb-asic" onchange="runCernDecode()" style="font-family:inherit;font-size:11px;"><option value="ABC">ABC</option><option value="HCC">HCC</option></select></label>
            <label style="font-size:11px;">hcc_id: <input id="cern-lcb-hcc-id" type="number" value="5" min="0" max="30" onchange="runCernDecode()" style="width:46px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">tau: <input id="cern-lcb-tau" type="number" value="0.12" step="0.02" min="0.02" max="0.80" onchange="runCernDecode()" style="width:54px;font-family:monospace;font-size:11px;" /></label>
            <button class="gem-btn active" onclick="runLcbLlmWire(false)">Encode Live GEM LLM -&gt; 8b/6b</button>
            <button class="gem-btn" onclick="runLcbLlmWire(true)">Inject 1-Bit Wire Flip</button>
            <button class="gem-btn" onclick="runLcbDualVoter()">2-Model Hardware Voter</button>
            <button class="gem-btn" onclick="pushLcbStreamToBar0()">Push -&gt; 4,160B BAR0 Ring</button>
            <button class="gem-btn" onclick="runLcbFullLayer('live-dual')">Live Dual LLM Wire</button>
            <button class="gem-btn" onclick="runLcbFullLayer('quorum9')">9-Sister Quorum</button>
            <button class="gem-btn" onclick="runLcbFullLayer('silicon-proof')">Silicon + ECP5 + Pixel7</button>
            <button class="gem-btn" onclick="runLcbFullLayer('acoustic')">Acoustic Modem</button>
            <button class="gem-btn" onclick="runLcbFullLayer('bell202')">Bell 202 Burst</button>
            <button class="gem-btn" onclick="runLcbFullLayer('ebpf-couple')">eBPF Lease Gate</button>
            <button class="gem-btn" onclick="runLcbFullLayer('breaker')">Tool Breaker</button>
            <button class="gem-btn" onclick="runLcbFullLayer('vdi-scope')">VDI Scope + Merkle</button>
            <button class="gem-btn" onclick="runLcbFullLayer('sensor-bus')">3-Domain Bus</button>
            <button class="gem-btn" onclick="runLcbFullLayer('mac-2bit')">2-Bit MAC Proof</button>
            <button class="gem-btn" onclick="runLcbFullLayer('acoustic-sync')">Open-Air Sync</button>
            <button class="gem-btn" onclick="runLcbFullLayer('live-vlm')">Live VLM Blind-Guess</button>
            <button class="gem-btn" onclick="runLcbFullLayer('live-jury9')">Live 9-Model Jury</button>
            <button class="gem-btn" onclick="openMetacogViz('lcb_llm')">Visual A_tau Layer</button>
            <button class="gem-btn active" onclick="openLcbC68Workbench()">C_68 Soft-LLR &amp; RTL Bench</button>
          </div>
          <div id="cern-lcb-anomaly-badges" class="row" style="gap:5px;flex-wrap:wrap;align-items:center;padding:4px 7px;border:1px solid #263654;background:#0a1020;color:#cbd5e1;font-family:monospace;font-size:10.5px;">
            <span style="padding:2px 6px;border-radius:999px;border:1px solid #334155;background:#111c33;color:#94a3b8;">A_tau / Phi_4 Live Anomaly Badges: Click Decode or LCB SEU Gate</span>
          </div>
          <img id="cern-vdi-scope-img" alt="Native C99 VDI Oscilloscope" style="display:none;width:100%;max-height:220px;object-fit:contain;border:1px solid #263654;background:#0b0b0d;" />
          <audio id="cern-bell202-audio" controls style="display:none;width:100%;height:30px;margin:2px 0;"></audio>
          <canvas id="cern-proto-canvas" width="910" height="270" style="width:100%;max-height:270px;border:1px solid #263654;background:#080c16;"></canvas>
          <pre id="cern-proto-out" style="flex:1;overflow:auto;max-height:185px;font-size:10.5px;padding:6px;border:1px solid #444;background:#0b1220;color:#d6f5e3;">Click Decode, pick a preset, or click Encode Live GEM LLM -&gt; 8b/6b above (HDL-verified against recovered-hdl/).</pre>
        </div>

        <!-- TAB 3: HELIOS COLLIDER TWIN / CERN HCI (4 REAL DATA MODES) -->
        <div id="cern-pane-helios" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
            <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
              <button class="gem-btn active" id="hci-mode-live_gem" onclick="setCernHciMode('live_gem')">Live GEM</button>
              <button class="gem-btn" id="hci-mode-entry040" onclick="setCernHciMode('entry040')">Entry 040</button>
              <button class="gem-btn" id="hci-mode-cern_real" onclick="setCernHciMode('cern_real')">CERN Real</button>
              <button class="gem-btn" id="hci-mode-helios_twin" onclick="setCernHciMode('helios_twin')">HELIOS Twin</button>
              <button class="gem-btn" onclick="runCernAuditBench()">A_tau + 4-Pillar Bench</button>
              <button class="gem-btn" onclick="openMetacogViz('helios_kinematics')">Visual A_tau Layer</button>
              <button class="gem-btn" onclick="setCernTab('exposure')">Deep Exposure X-Ray</button>
            </div>
            <span class="status-pill" id="helios-mode-pill">Mode: Live GEM Telemetry</span>
          </div>
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn" onclick="stepCernHci(-1)">Prev</button>
            <label style="font-size:11px;">Frame: <input id="helios-cross" type="number" value="0" min="0" style="width:62px;font-family:monospace;font-size:11px;" onchange="runCernHci()" /></label>
            <button class="gem-btn" onclick="stepCernHci(1)">Next</button>
            <button class="gem-btn" onclick="runCernHci()">Live Refresh</button>
            <label style="font-size:11px;">tau: <input id="helios-tau" type="number" value="0.12" step="0.02" min="0.02" max="0.80" onchange="runCernHci()" style="width:54px;font-family:monospace;font-size:11px;" /></label>
            <span id="helios-controls-synth" style="display:none;gap:6px;align-items:center;flex-wrap:wrap;">
              <label style="font-size:11px;">Seed: <input id="helios-seed" type="number" value="20261106" style="width:84px;font-family:monospace;font-size:11px;" onchange="runCernHci()" /></label>
              <label style="font-size:11px;">B(T): <input id="helios-field" type="number" value="2.0" step="0.5" min="0.5" max="8.0" style="width:48px;font-family:monospace;font-size:11px;" onchange="runCernHci()" /></label>
              <label style="font-size:10.5px;cursor:pointer;"><input id="helios-recoil" type="checkbox" onchange="runCernHci()" /> Recoil Balanced</label>
              <label style="font-size:10.5px;cursor:pointer;"><input id="helios-fault" type="checkbox" onchange="runCernHci()" /> ITk Fault Stress</label>
            </span>
          </div>
          <div id="helios-metacog-badges" class="row" style="gap:5px;flex-wrap:wrap;align-items:center;padding:4px 7px;border:1px solid #263654;background:#0a1020;color:#cbd5e1;font-family:monospace;font-size:10.5px;">
            <span style="padding:2px 6px;border-radius:999px;border:1px solid #334155;background:#111c33;color:#94a3b8;">A_tau / Phi_4 Live Detector Badges: Loading...</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="text-align:center;">
              <strong id="helios-canvas-title">8-Layer Verification Detector Ring (Live GEM Telemetry)</strong>
              <canvas id="helios-canvas" width="520" height="430" style="margin-top:4px;border:1px solid #334;background:#070c16;width:100%;max-width:520px;height:auto;cursor:crosshair;"></canvas>
              <div id="helios-hover-readout" style="margin-top:4px;padding:3px 6px;border:1px solid #263654;background:#080d1a;color:#94a3b8;font-family:monospace;font-size:10px;text-align:left;min-height:16px;">Hover over any detector hit or track callout to inspect per-layer hits, pT share, A_tau, and Phi_4.</div>
            </div>
            <div class="panel" style="overflow:auto;max-height:475px;">
              <strong id="helios-meta-title">FLINT 24-Link Readout &amp; Detector Kinematics</strong>
              <div id="helios-flint-leds" style="display:grid;grid-template-columns:repeat(24,minmax(0,1fr));gap:2px;margin-top:5px;padding:4px;background:#070c16;border:1px solid #263654;"></div>
              <pre id="helios-meta" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;"></pre>
            </div>
          </div>
        </div>

        <!-- TAB 4: PRESENTATION TEAM 2.0 MERGED DECKS -->
        <div id="cern-pane-pt2" style="display:none;flex-direction:column;gap:8px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <button class="gem-btn" onclick="compilePt2Decks()">Recompile CERNGEM.PTP (16 .PTS + 9 .GEM)</button>
            <button class="gem-btn" onclick="openPt2InOutput('cerngem', 'VISUAL01.PTS')">Slide 01</button>
            <button class="gem-btn" onclick="openPt2InOutput('cernhci', 'VISUAL01.PTS')">CERNHCI.PTP (6)</button>
            <button class="gem-btn" onclick="openPt2InOutput('cernall', 'VISUAL01.PTS')">CERNALL.PTP (16)</button>
            <button class="gem-btn" onclick="openPt2InOutput('expoxray', 'VISUAL01.PTS')">EXPOXRAY.PTP (4)</button>
            <button class="gem-btn" onclick="openPt2InOutput('lcbmeta', 'VISUAL01.PTS')">LCBMETA.PTP (5)</button>
            <button class="gem-btn" onclick="openPt2InOutput('starwav', 'VISUAL01.PTS')">STARWAV.PTP</button>
            <button class="gem-btn" onclick="openPt2InOutput('cern_plates', 'ZOE_FLX.GEM')">ZOE_FLX.GEM (136)</button>
            <button class="gem-btn" onclick="openPt2InOutput('cern_plates', 'HELIOS_E.GEM')">HELIOS_E.GEM</button>
            <button class="gem-btn" onclick="openPt2InOutput('cern_plates', 'GEM_CERN.GEM')">GEM_CERN.GEM (8 Bridges)</button>
            <span class="status-pill" id="pt2-compile-status">Ready</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:380px;">
              <strong>1990 Presentation Team 2.0 Decks (.PTP / .PTS)</strong>
              <div id="pt2-decks-list" style="margin-top:6px;font-size:10.5px;"></div>
            </div>
            <div class="panel" style="overflow:auto;max-height:380px;">
              <strong>Authentic 0xFFFF v400 CERN+GEM Vector Plates (C:\\PT\\CERN\\*.GEM)</strong>
              <div id="pt2-plates-list" style="margin-top:6px;font-size:10.5px;"></div>
            </div>
          </div>
        </div>

        <!-- TAB 5: UNIFIED GEM + CERN FULL-TEXT SEARCH, 8 BRIDGES & RECOVERED HDL -->
        <div id="cern-pane-merged" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <input id="merged-q" type="text" value="k3_in_progress" placeholder="Search ALL 19,610 GEM+CERN files, 223 PDFs, 27 reports, 22 HDL, 32 Seasip specs..." style="flex:1;font-family:inherit;font-size:11px;padding:3px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') runMergedSearch()" />
            <select id="merged-arch" onchange="runMergedSearch()" style="font-family:inherit;font-size:11px;">
              <option value="">All (GEM + CERN)</option>
              <option value="GEM">GEM Only (9,642)</option>
              <option value="CERN">CERN Only (9,968)</option>
            </select>
            <button class="gem-btn" onclick="runMergedSearch()">Search FTS5</button>
            <button class="gem-btn" onclick="document.getElementById('merged-q').value='xgrf_2box'; runMergedSearch()">Try: xgrf_2box</button>
            <button class="gem-btn" onclick="document.getElementById('merged-q').value='Plink86'; runMergedSearch()">Try: Plink86</button>
            <span class="status-pill" id="merged-db-pill">Loading FTS5...</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:380px;">
              <strong>Unified FTS5 + 19,610-File Search Hits</strong>
              <div id="merged-search-results" style="margin-top:6px;font-size:10.5px;"></div>
            </div>
            <div class="panel" style="overflow:auto;max-height:380px;">
              <strong>8 GEM &lt;-&gt; CERN Cross-Domain Bridges &amp; 22 Recovered HDL Modules</strong>
              <div class="row" style="gap:4px;margin:4px 0;flex-wrap:wrap;">
                <select id="merged-hdl-sel" onchange="loadMergedHdlSource()" style="font-family:monospace;font-size:10.5px;flex:1;"></select>
                <button class="gem-btn" onclick="loadMergedHdlSource()">View VHDL/V</button>
              </div>
              <pre id="merged-hdl-view" style="display:none;font-size:10px;max-height:170px;overflow:auto;padding:5px;border:1px solid #444;background:#0b1220;color:#c7f9cc;"></pre>
              <div id="merged-bridges-list" style="margin-top:6px;font-size:10px;"></div>
            </div>
          </div>
        </div>

        <!-- TAB 6: LAYER 2 VISUAL DEEP EXPOSURE X-RAY (EQ.3 / EQ.7 NMK / THM.15 D_K / 2-BIT LCB RTL) -->
        <div id="cern-pane-exposure" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;overflow:auto;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <label style="font-size:11px;">Mode:
              <select id="expo-mode" onchange="runCernDeepExposure(false)" style="font-family:inherit;font-size:11px;">
                <option value="helios_twin" selected>helios_twin (13.6 TeV)</option>
                <option value="live_gem">live_gem (Session)</option>
                <option value="entry040">entry040 (Chimera)</option>
                <option value="cern_real">cern_real (ATLAS ITk)</option>
              </select>
            </label>
            <label style="font-size:11px;">Idx: <input id="expo-index" type="number" value="177" min="0" style="width:56px;font-family:monospace;font-size:11px;" onchange="runCernDeepExposure(false)" /></label>
            <label style="font-size:11px;">Crossings:
              <select id="expo-crossings" onchange="runCernDeepExposure(false)" style="font-family:monospace;font-size:11px;">
                <option value="16" selected>16</option>
                <option value="48">48</option>
                <option value="8">8</option>
                <option value="32">32</option>
              </select>
            </label>
            <label style="font-size:11px;">Rev:
              <select id="expo-rev" onchange="runCernDeepExposure(false)" style="font-family:monospace;font-size:11px;">
                <option value="felix" selected>felix</option>
                <option value="2016">2016</option>
              </select>
            </label>
            <label style="font-size:11px;">ASIC:
              <select id="expo-asic" onchange="runCernDeepExposure(false)" style="font-family:monospace;font-size:11px;">
                <option value="ABC" selected>ABC</option>
                <option value="HCC">HCC</option>
              </select>
            </label>
            <input id="expo-lcb-in" type="text" placeholder="Optional LCB hex pairs (e.g. 78 55, 72 AA)" style="flex:1;min-width:140px;font-family:monospace;font-size:10.5px;padding:2px 5px;border:1px solid #000;" onkeydown="if(event.key==='Enter') runCernDeepExposure(false)" />
            <button class="gem-btn active" onclick="runCernDeepExposure(false)">Run Deep Exposure X-Ray</button>
            <button class="gem-btn" onclick="exportCernDeepExposure()">Export PT 2.0 + VDI Bundle</button>
            <span class="status-pill" id="expo-status-pill">Ready</span>
          </div>
          <div style="text-align:center;">
            <canvas id="cern-exposure-canvas" width="760" height="440" style="width:100%;max-width:760px;height:auto;border:1px solid #263654;background:#090b11;"></canvas>
          </div>
          <pre id="cern-exposure-meta" style="flex:1;overflow:auto;min-height:96px;max-height:175px;font-size:10px;padding:6px;border:1px solid #444;background:#0b1220;color:#d6f5e3;white-space:pre-wrap;margin:0;">Click Run Deep Exposure X-Ray above to evaluate Layers 1-3 (Eq. 3 h_T(S), Eq. 7 NMK, Theorem 15 D_K, 8x32 Persistence, and 40 MHz LCB RTL 2-bit silent aliases).</pre>
        </div>
      </div>
    </section>

    <!-- WING 17: U:\\UNIFIED_OS (PHASE 1-5A UNIFIED GEM OS v2 COCKPIT) -->
    <section class="gem-win hidden" id="win-unified" style="left:100px;top:28px;width:960px;height:620px;z-index:490;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-unified')">x</span>
        <span class="win-label">U:\\UNIFIED_OS :: Nuclide Research ||| Phase 1-5A C99 Spine · Symbiote · Silicon · Vault</span>
        <span class="win-gadget" onclick="maxWin('win-unified')">^</span>
      </div>
      <div class="win-info" id="unified-info">Phase 1 C99 BAR0 Spine &amp; KnowledgeSet FTS5 · Phase 4 Linux Symbiote · Phase 5A Pinned KVM Trust Core &amp; Core-47 Foundry · GEM Idea Vault (Read-Only Advisory)</div>
      <div class="win-body" style="gap:8px;">
        <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <button class="gem-btn active" id="uni-tab-spine" onclick="setUnifiedTab('spine')">1. C99 Spine &amp; KnowledgeSet</button>
            <button class="gem-btn" id="uni-tab-symbiote" onclick="setUnifiedTab('symbiote')">2. Linux Symbiote &amp; XDG</button>
            <button class="gem-btn" id="uni-tab-silicon" onclick="setUnifiedTab('silicon')">3. Silicon, KVM &amp; Foundry</button>
            <button class="gem-btn" id="uni-tab-vault" onclick="setUnifiedTab('vault')">4. GEM Idea Vault</button>
          </div>
          <span class="status-pill" id="unified-status-pill">Probing Unified GEM OS v2...</span>
        </div>

        <!-- TAB 1: C99 UNIFIED SPINE & KNOWLEDGESET FTS5 -->
        <div id="uni-pane-spine" style="display:flex;flex-direction:column;gap:8px;flex:1;min-height:0;">
          <div id="uni-spine-cards" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;"></div>
          <div class="row" style="gap:6px;">
            <input id="uni-ks-q" type="text" placeholder="Search 0-token Kildall KnowledgeSet FTS5 (sessions, vault, decks, fleet)..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') runKnowledgeSetSearch()" />
            <button class="gem-btn" onclick="runKnowledgeSetSearch()">Search FTS5</button>
            <button class="gem-btn" onclick="loadUnifiedSpine()">Refresh Spine</button>
            <button class="gem-btn" onclick="projectRomeToPt2()">Project Rome -&gt; PT 2.0</button>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>C99 Ring (libdri_unified_ring.so) &amp; SHA-384 WAL Chain</strong>
              <pre id="uni-spine-detail" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading Phase 1 C99 Unified Spine...</pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Kildall KnowledgeSet FTS5 Results</strong>
              <div id="uni-ks-results" style="margin-top:6px;font-size:10.5px;">Type a keyword above to query the local 0-token FTS5 index.</div>
            </div>
          </div>
        </div>

        <!-- TAB 2: LINUX SYMBIOTE DIALS & XDG APPS -->
        <div id="uni-pane-symbiote" style="display:none;flex-direction:column;gap:8px;flex:1;min-height:0;">
          <div id="uni-sym-cards" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;"></div>
          <div class="row" style="gap:6px;">
            <input id="uni-xdg-q" type="text" placeholder="Filter installed Linux XDG .desktop apps (read-only catalog)..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') searchSymbioteApps()" />
            <button class="gem-btn" onclick="searchSymbioteApps()">Filter XDG Apps</button>
            <button class="gem-btn" onclick="loadUnifiedSymbiote()">Refresh Dials</button>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Read-Only Host Hardware Dials &amp; BPF-LSM / Landlock Lease</strong>
              <pre id="uni-sym-detail" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading Linux Symbiote telemetry...</pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Discovered XDG Linux Applications</strong>
              <div id="uni-xdg-list" style="margin-top:6px;font-size:10.5px;">Loading XDG applications...</div>
            </div>
          </div>
        </div>

        <!-- TAB 3: SILICON, KVM TRUST CORE, CORE-47 RTL & C99 FOUNDRY -->
        <div id="uni-pane-silicon" style="display:none;flex-direction:column;gap:8px;flex:1;min-height:0;">
          <div id="uni-sil-cards" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;"></div>
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <button class="gem-btn" onclick="loadUnifiedSilicon()">Refresh Silicon &amp; KVM</button>
            <button class="gem-btn" id="uni-bar0-btn" onclick="runBar0Verify()">Verify 4,160B BAR0 Ring Roundtrip</button>
            <button class="gem-btn" id="uni-foundry-btn" onclick="runFoundryAudit()">Audit C99 Foundry Cores</button>
            <span class="status-pill" id="uni-sil-action-pill">Ready</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>Phase 5A Pinned KVM Topology, BAR0 Register Map &amp; Reactor</strong>
              <pre id="uni-sil-detail" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading Silicon &amp; KVM Trust Core bridge...</pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:360px;">
              <strong>C99 Silicon-Down Foundry Cores &amp; Verification Receipts</strong>
              <pre id="uni-foundry-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Click "Audit C99 Foundry Cores" or "Verify 4,160B BAR0 Ring Roundtrip" above for live verification.</pre>
            </div>
          </div>
        </div>

        <!-- TAB 4: GEM IDEA VAULT -->
        <div id="uni-pane-vault" style="display:none;flex-direction:column;gap:8px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <input id="uni-vault-q" type="text" placeholder="Search GEM Idea Vault (title, hypothesis, sister, category)..." style="flex:1;font-family:inherit;font-size:11px;padding:4px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') loadUnifiedVault()" />
            <select id="uni-vault-status" onchange="loadUnifiedVault()" style="font-family:inherit;font-size:11px;">
              <option value="">All Statuses</option>
              <option value="IN_PROGRESS">Active (IN_PROGRESS)</option>
              <option value="OPEN">Open</option>
              <option value="PARTIAL">Partial</option>
              <option value="DONE">Done</option>
            </select>
            <button class="gem-btn" onclick="loadUnifiedVault()">Filter Vault</button>
            <span class="status-pill" id="uni-vault-pill">Loading Vault...</span>
          </div>
          <div class="panel" id="uni-vault-list" style="flex:1;overflow:auto;font-size:10.5px;">Loading GEM Idea Vault...</div>
        </div>
      </div>
    </section>

    <!-- WING 17B: Q:\\GEM4 (GEM 4.0 PROTOCOLS, XCONTROL .CPX, C99 VDI 3.1 CELLARRAY & TIER 3 STUDIOS) -->
    <section class="gem-win hidden" id="win-gem4" style="left:82px;top:24px;width:980px;height:620px;z-index:492;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-gem4')">x</span>
        <span class="win-label">Q:\\GEM4 :: GEM 4.0 Protocols (OLGA · Drag&amp;Drop · .CPX) · C99 VDI 3.1 · Tier 3 Studios</span>
        <span class="win-gadget" onclick="maxWin('win-gem4')">^</span>
      </div>
      <div class="win-info" id="gem4-info">Double-click any window titlebar for AES 4.0 WM_SHADED roll-up · 41 GEM Books Build (Advisory Only)</div>
      <div class="win-body" style="gap:6px;">
        <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
          <button class="gem-btn active" id="gem4-tab-protocols" onclick="setGem4Tab('protocols')">1. Protocols &amp; Cookie Jar</button>
          <button class="gem-btn" id="gem4-tab-cpx" onclick="setGem4Tab('cpx')">2. XCONTROL .CPX</button>
          <button class="gem-btn" id="gem4-tab-vdi" onclick="setGem4Tab('vdi')">3. C99 VDI 3.1 CellArray</button>
          <button class="gem-btn" id="gem4-tab-studios" onclick="setGem4Tab('studios')">4. Tier 3 Studios</button>
          <button class="gem-btn" id="gem4-tab-tokenflip" onclick="setGem4Tab('tokenflip')">5. Token Flip (C99)</button>
          <button class="gem-btn" id="gem4-tab-formulas" onclick="setGem4Tab('formulas')">6. Book Formulas (C99)</button>
          <span class="status-pill" id="gem4-status-pill">Ready</span>
        </div>

        <div id="gem4-pane-protocols" style="display:flex;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <button class="gem-btn" onclick="loadGem4Status()">Refresh Protocol Bus</button>
            <button class="gem-btn active" onclick="runGem4Demo()">Run Live OLGA + DragDrop + BubbleGEM Demo</button>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="overflow:auto;max-height:450px;">
              <strong>System Cookie Jar (_p_cookies) · XBRA · AES 4.0 Bus</strong>
              <pre id="gem4-proto-json" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading GEM 4.0 protocol bus...</pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:450px;">
              <strong>Live Protocol Handshake &amp; BubbleGEM Provenance Receipt</strong>
              <pre id="gem4-demo-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Click Run Live OLGA + DragDrop + BubbleGEM Demo to verify end-to-end SHA-384 hot-linking and format negotiation.</pre>
            </div>
          </div>
        </div>

        <div id="gem4-pane-cpx" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn" onclick="invokeGem4Cpx('TAUC','set',{tau:0.14,phi4_commit:0.58})">TAUC: Set tau=0.14</button>
            <button class="gem-btn" onclick="invokeGem4Cpx('TAUC','set',{tau:0.12,phi4_commit:0.55})">TAUC: Reset tau=0.12</button>
            <button class="gem-btn" onclick="invokeGem4Cpx('LUME','set',{band_1khz_db:2.0})">LUME: +2dB 1kHz</button>
            <button class="gem-btn" onclick="invokeGem4Cpx('MONM','set',{mode:'sm124'})">MONM: SM124 Mono</button>
            <button class="gem-btn" onclick="invokeGem4Cpx('MONM','set',{mode:'obsidian'})">MONM: Obsidian Dark</button>
            <button class="gem-btn" onclick="invokeGem4Cpx('EBPF','status',{})">EBPF: Inspect Policy</button>
          </div>
          <pre id="gem4-cpx-out" style="flex:1;overflow:auto;max-height:440px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Loading XCONTROL .CPX Control Panel applets...</pre>
        </div>

        <div id="gem4-pane-vdi" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn active" onclick="loadGem4CellArray(8,12)">Render 8x12 C99 v_cellarray Heatmap</button>
            <button class="gem-btn" onclick="loadGem4CellArray(12,16)">Render 12x16 C99 v_cellarray Heatmap</button>
            <span class="status-pill" id="gem4-vdi-pill">Freestanding C99 libgem_vdi.so</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="text-align:center;">
              <strong>Freestanding Zero-Heap C99 v_cellarray (Op 10) Framebuffer</strong>
              <img id="gem4-vdi-img" alt="C99 v_cellarray Heatmap" style="margin-top:6px;width:100%;max-width:440px;border:1px solid #263654;background:#070c16;" />
            </div>
            <div class="panel" style="overflow:auto;max-height:440px;">
              <strong>vq_cellarray (Op 27) Readback &amp; vqt_devinfo (Op 248)</strong>
              <pre id="gem4-vdi-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Click Render to execute native C99 v_cellarray + vq_cellarray readback.</pre>
            </div>
          </div>
        </div>

        <div id="gem4-pane-studios" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn active" onclick="runGem4Demo()">Render Artline 2.0 Blend Homotopy + Studio Status</button>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="text-align:center;">
              <strong>Artline 2.0 Combine Algebra: 7-Step Cubic Bezier Blend</strong>
              <div id="gem4-artline-svg" style="margin-top:6px;border:1px solid #263654;background:#070c16;padding:6px;min-height:220px;"></div>
            </div>
            <div class="panel" style="overflow:auto;max-height:440px;">
              <strong>Tier 3 Studios Verified Feature Matrix</strong>
              <pre id="gem4-studios-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading Tier 3 Studio receipts...</pre>
            </div>
          </div>
        </div>

        <div id="gem4-pane-tokenflip" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn active" id="tf-preset-actor" onclick="actTokenFlip('preset',{preset:'actor'})">Actor: Human &lt;-&gt; Werebear</button>
            <button class="gem-btn" id="tf-preset-agy" onclick="actTokenFlip('preset',{preset:'agy_step_142'})">AGY-STEP-142</button>
            <button class="gem-btn" id="tf-preset-s22" onclick="actTokenFlip('preset',{preset:'agy_step_22'})">AGY-STEP-22</button>
            <button class="gem-btn" onclick="actTokenFlip('left_click',{})">Left-Click: F(S_t)</button>
            <button class="gem-btn" onclick="actTokenFlip('toggle_radial',{})">Radial Menu: F_i</button>
            <button class="gem-btn" id="tf-witness-btn" onclick="runTokenFlipShadowWitness('pytorch')">Run :8080 White-Box Witness (peer_gamma_ID=1)</button>
            <button class="gem-btn" onclick="openWeightsOscilloscope('manifold')">Open W:\\WEIGHTS 3D Live</button>
            <button class="gem-btn" onclick="actTokenFlip('reset',{})">Reset S_0</button>
            <span class="status-pill" id="tf-status-pill">C99 libgem_token_flip.so</span>
          </div>
          <div class="row" id="tf-radial-bar" style="gap:5px;flex-wrap:wrap;align-items:center;"></div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="display:flex;flex-direction:column;gap:6px;">
              <strong>Interactive Token Flip Canvas (Left-Click = Cycle | Right-Click = Radial Menu)</strong>
              <div id="tf-svg-stage" style="cursor:pointer;border:1px solid #263654;background:#0b0b0d;padding:4px;" onclick="actTokenFlip('left_click',{})" oncontextmenu="event.preventDefault();actTokenFlip('toggle_radial',{});"></div>
              <pre id="tf-ascii-out" style="font-size:10px;white-space:pre;margin:0;padding:6px;border:1px solid #263654;background:#070c16;color:#cbd5e1;overflow:auto;"></pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:430px;">
              <strong>Immutable [ TOKEN ROOT ] &amp; SHA-384 Transition Ledger</strong>
              <pre id="tf-json-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading Token Flip C99 state machine...</pre>
            </div>
          </div>
        </div>

        <div id="gem4-pane-formulas" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <label style="font-size:11px;">DPI: <input id="bf-dpi" type="number" value="300" min="72" max="2400" step="30" style="width:58px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">LPI: <input id="bf-lpi" type="number" value="50" min="10" max="300" step="5" style="width:52px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">Skew (0.1 deg): <input id="bf-skew" type="number" value="450" min="-850" max="850" step="50" style="width:58px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">Conic s^2 (Q14): <input id="bf-sharp" type="number" value="16384" min="1024" max="65536" step="2048" style="width:68px;font-family:monospace;font-size:11px;" /></label>
            <button class="gem-btn active" onclick="loadGem4BookFormulas()">Evaluate C99 Book Math</button>
            <span class="status-pill" id="bf-status-pill">libdri_gem_math_books.so</span>
          </div>
          <div class="split-2" style="flex:1;min-height:0;">
            <div class="panel" style="display:flex;flex-direction:column;gap:6px;">
              <strong>Convex Log Fountain (10^u-1)/9 &amp; FSM Conic-to-Cubic f=(4/3)s/(s+1)</strong>
              <div id="bf-svg-stage" style="border:1px solid #263654;background:#070c16;padding:6px;min-height:230px;text-align:center;"></div>
              <pre id="bf-clocks-out" style="font-size:10px;white-space:pre-wrap;margin:0;padding:6px;border:1px solid #263654;background:#0a1020;color:#cbd5e1;overflow:auto;"></pre>
            </div>
            <div class="panel" style="overflow:auto;max-height:430px;">
              <strong>Freestanding C99 Book Math Receipts (167 Audited Equations · SHA-384)</strong>
              <pre id="bf-json-out" style="font-size:10.5px;white-space:pre-wrap;margin-top:6px;">Loading C99 Book Formula engine...</pre>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- WING 17D: W:\\WEIGHTS (LIVE 3D PYTORCH WEIGHT & ACTIVATION OSCILLOSCOPE + FULL 5-TYPE SPINE + PT2 4-SLIDE DECK) -->
    <section class="gem-win hidden" id="win-weights" style="left:60px;top:16px;width:1160px;height:710px;z-index:498;">
      <div class="win-title">
        <span class="win-gadget" onclick="stopWeightsLoops();closeWin('win-weights')">x</span>
        <span class="win-label">W:\\WEIGHTS :: Live 3D Transformer Manifold &amp; Weight Oscilloscope (:8080 gamma_ID=1) · Full Session Spine · PT 2.0</span>
        <span class="win-gadget" onclick="maxWin('win-weights')">^</span>
      </div>
      <div class="win-info" id="wgt-banner">DIRECT LOCAL PYTORCH :8080 (gamma_id_weights=1) | Drag 3D Manifold to Orbit | Click Any Layer to Inspect Weights (Advisory Only)</div>
      <div class="win-body" style="gap:6px;background:#0b0b0d;color:#e2e8f0;">
        <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
          <button class="gem-btn active" id="wgt-tab-manifold" onclick="setWeightsTab('manifold')">1. Live 3D Manifold + 2D Weights</button>
          <button class="gem-btn" id="wgt-tab-spine" onclick="setWeightsTab('spine')">2. Full 5-Type Session Spine (agy)</button>
          <button class="gem-btn" id="wgt-tab-pt2" onclick="setWeightsTab('pt2')">3. Presentation Team 2.0 (4-Slide Deck)</button>
          <select id="wgt-model-sel" onchange="switchWeightsModel()" style="font-family:monospace;font-size:11px;padding:3px 6px;background:#111827;color:#e2e8f0;border:1px solid #334155;">
            <option value="Qwen/Qwen2.5-0.5B-Instruct">Qwen2.5-0.5B (24L, Fast)</option>
            <option value="HuggingFaceTB/SmolLM2-135M-Instruct">SmolLM2-135M (30L, Ultra)</option>
            <option value="Qwen/Qwen2.5-1.5B-Instruct">Qwen2.5-1.5B (28L, High-Acc)</option>
          </select>
          <span class="status-pill" id="wgt-honesty-pill" style="background:#0f172a;color:#ec4899;border:1px solid #ec4899;">gamma_ID=1 (Local :8080)</span>
          <span class="status-pill" id="wgt-meta-pill" style="background:#0f172a;color:#93c5fd;border:1px solid #3b82f6;">Ready</span>
        </div>

        <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
          <input id="wgt-prompt" type="text" value="Explain why 2+2=4 in one sentence:" style="flex:1;min-width:210px;font-family:monospace;font-size:11px;padding:4px 7px;background:#070c16;color:#f8fafc;border:1px solid #334155;" onkeydown="if(event.key==='Enter') runWeightsProbe(false)" />
          <select id="wgt-tensor" onchange="runWeightsProbe(false)" style="font-family:monospace;font-size:11px;padding:3px 5px;background:#111827;color:#e2e8f0;border:1px solid #334155;">
            <option value="q_proj">q_proj (Attn Q)</option>
            <option value="k_proj">k_proj (Attn K)</option>
            <option value="v_proj">v_proj (Attn V)</option>
            <option value="o_proj">o_proj (Attn O)</option>
            <option value="gate_proj">gate_proj (MLP)</option>
            <option value="up_proj">up_proj (MLP)</option>
            <option value="down_proj">down_proj (MLP)</option>
            <option value="lm_head">lm_head (Unembed)</option>
          </select>
          <label style="font-size:11px;font-family:monospace;">L:<input id="wgt-layer" type="number" value="12" min="0" max="29" onchange="runWeightsProbe(false)" style="width:44px;font-family:monospace;font-size:11px;background:#070c16;color:#f8fafc;border:1px solid #334155;padding:2px 4px;" /></label>
          <label style="font-size:11px;font-family:monospace;">tau:<input id="wgt-tau" type="number" value="0.12" min="0.02" max="0.80" step="0.02" onchange="runWeightsProbe(false)" style="width:52px;font-family:monospace;font-size:11px;background:#070c16;color:#f8fafc;border:1px solid #334155;padding:2px 4px;" /></label>
          <label style="font-size:10.5px;font-family:monospace;display:inline-flex;align-items:center;gap:3px;"><input id="wgt-causal" type="checkbox" onchange="runWeightsProbe(false)" />Causal Eq.5</label>
          <button class="gem-btn active" onclick="resetWeightsPrefix();runWeightsProbe(false)">Probe</button>
          <button class="gem-btn" onclick="runWeightsProbe(true)">Step +1 Tok</button>
          <button class="gem-btn" id="wgt-stream-btn" onclick="toggleWeightsStream()">Play Live Stream</button>
          <button class="gem-btn" id="wgt-agy-btn" onclick="toggleWeightsAgyShadow()">Auto-Follow agy</button>
        </div>

        <!-- TAB 1: LIVE 3D MANIFOLD + 2D PRECISION OSCILLOSCOPE -->
        <div id="wgt-pane-manifold" style="display:flex;gap:8px;flex:1;min-height:0;">
          <div style="flex:1.1;display:flex;flex-direction:column;gap:6px;min-width:0;">
            <div style="border:1px solid #263654;background:#070c16;padding:6px;display:flex;flex-direction:column;gap:4px;flex:1;min-height:0;">
              <div class="row" style="justify-content:space-between;align-items:center;font-family:monospace;font-size:10.5px;">
                <strong style="color:#93c5fd;">3D Transformer Manifold (24L Plates · 3D Attention Arcs · Residual Ribbon · A_tau Attractor Plane)</strong>
                <label style="font-size:10px;color:#94a3b8;"><input id="wgt-orbit" type="checkbox" checked /> Orbit</label>
              </div>
              <canvas id="wgt-canvas-3d" width="560" height="400" style="width:100%;flex:1;min-height:310px;background:#050811;cursor:grab;display:block;"></canvas>
              <div id="wgt-tape" style="font-family:monospace;font-size:10.5px;color:#f472b6;background:#0b1120;border:1px solid #1e293b;padding:4px 7px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">Token Tape: ready (click Step +1 Tok or Play Live Stream to watch autoregressive firing)</div>
            </div>
          </div>

          <div style="flex:1.0;display:flex;flex-direction:column;gap:6px;min-width:0;">
            <div style="display:flex;gap:6px;">
              <div style="flex:1;border:1px solid #263654;background:#070c16;padding:6px;">
                <div style="font-family:monospace;font-size:10px;color:#f472b6;margin-bottom:3px;" id="wgt-tile-hdr">Real Parameter Weight Matrix (24x24)</div>
                <canvas id="wgt-canvas-tile" width="228" height="168" style="width:100%;height:152px;background:#050811;display:block;"></canvas>
                <pre id="wgt-raw-floats" style="font-family:monospace;font-size:9px;color:#cbd5e1;margin:4px 0 0 0;line-height:1.25;overflow:auto;">Loading IEEE-754 weights...</pre>
              </div>
              <div style="flex:1;border:1px solid #263654;background:#070c16;padding:6px;">
                <div style="font-family:monospace;font-size:10px;color:#93c5fd;margin-bottom:3px;">lm_head 8x8 Coupling + Top-8 Simplex</div>
                <canvas id="wgt-canvas-head" width="228" height="168" style="width:100%;height:152px;background:#050811;display:block;"></canvas>
                <pre id="wgt-dist-stats" style="font-family:monospace;font-size:9px;color:#cbd5e1;margin:4px 0 0 0;line-height:1.25;overflow:auto;">Loading distribution...</pre>
              </div>
            </div>
            <div style="flex:1;border:1px solid #263654;background:#070c16;padding:6px;display:flex;flex-direction:column;min-height:0;">
              <div style="font-family:monospace;font-size:10px;color:#e2e8f0;margin-bottom:3px;">24-Layer Logit-Lens Crystallization &amp; Residual Velocity (Click Any Layer Row to Inspect Weights)</div>
              <canvas id="wgt-canvas-lens" width="490" height="196" style="width:100%;flex:1;min-height:168px;background:#050811;cursor:pointer;display:block;"></canvas>
            </div>
          </div>
        </div>

        <!-- TAB 2: FULL 5-TYPE SESSION TELEMETRY SPINE -->
        <div id="wgt-pane-spine" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn active" onclick="loadWeightsSessionSpine()">Refresh Full Session Spine (5 Event Types)</button>
            <span class="status-pill" id="wgt-spine-pill" style="background:#0f172a;color:#93c5fd;border:1px solid #3b82f6;">Hosted agy: gamma_ID=0 (0 prose leaked)</span>
          </div>
          <canvas id="wgt-canvas-spine" width="1110" height="250" style="width:100%;height:240px;border:1px solid #263654;background:#050811;display:block;"></canvas>
          <div style="display:flex;gap:8px;flex:1;min-height:0;">
            <pre id="wgt-spine-summary" style="flex:1;font-family:monospace;font-size:10.5px;background:#070c16;color:#e2e8f0;border:1px solid #263654;padding:8px;margin:0;overflow:auto;">Loading 5-type transcript spine...</pre>
            <pre id="wgt-spine-errors" style="flex:1;font-family:monospace;font-size:10.5px;background:#070c16;color:#fda4af;border:1px solid #263654;padding:8px;margin:0;overflow:auto;">Loading errors, /compact cliffs &amp; host silicon...</pre>
          </div>
        </div>

        <!-- TAB 3: PRESENTATION TEAM 2.0 4-SLIDE STORY DECK -->
        <div id="wgt-pane-pt2" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <button class="gem-btn active" onclick="loadWeightsPt2Deck()">Compile Live 4-Slide Appendix-F .PTS Deck</button>
            <span class="status-pill" id="wgt-pt2-pill" style="background:#0f172a;color:#f472b6;border:1px solid #ec4899;">WEIGHTS1..4.PTS</span>
          </div>
          <div id="wgt-pt2-grid" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;flex:1;overflow:auto;"></div>
        </div>
      </div>
    </section>

    <!-- WING 17E: S:\\STORAGE (MULTI-TIER 34+ TB STORAGE FABRIC + FASTCDC CAS + PRESENTATION TEAM .PTP LAB) -->
    <section class="gem-win hidden" id="win-storage" style="left:82px;top:24px;width:960px;height:620px;z-index:499;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-storage')">x</span>
        <span class="win-label">S:\\STORAGE :: Multi-Tier 34+ TB Storage Fabric · C99 FastCDC CAS · Presentation Team .PTP Lab</span>
        <span class="win-gadget" onclick="maxWin('win-storage')">^</span>
      </div>
      <div class="win-info" id="stor-banner">C: NVMe | R: Research SSD | G: 30 TB Cloud FUSE | M: RAM tmpfs | C99 libdri_gem_storage.so (Advisory Only)</div>
      <div class="win-body" style="gap:6px;background:#0b0b0d;color:#e2e8f0;">
        <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
          <button class="gem-btn active" onclick="loadStorageStatus()">Refresh Storage Pools</button>
          <button class="gem-btn" onclick="runRomeStorageExperiment()">Run PT Storage Lab (d=1..8)</button>
          <button class="gem-btn" onclick="projectRomeStoragePt2()">Project -> STORLIVE.PTP</button>
          <span class="status-pill" id="stor-status-pill" style="background:#0f172a;color:#93c5fd;border:1px solid #3b82f6;">Ready</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;flex:1;min-height:0;">
          <div class="panel" style="overflow:auto;background:#070c16;border:1px solid #263654;padding:8px;">
            <strong style="color:#93c5fd;">Live Multi-Tier Pools &amp; CAS Vault</strong>
            <pre id="stor-pools-out" style="font-size:11px;white-space:pre-wrap;margin-top:6px;color:#e2e8f0;">Click Refresh Storage Pools...</pre>
          </div>
          <div class="panel" style="overflow:auto;background:#070c16;border:1px solid #263654;padding:8px;">
            <strong style="color:#f472b6;">Presentation Team .PTP Storage Lab (Theorems S1-S5)</strong>
            <pre id="stor-exp-out" style="font-size:11px;white-space:pre-wrap;margin-top:6px;color:#cbd5e1;">Click Run PT Storage Lab (d=1..8) to measure VDI vs 4K, FastCDC .PTP, Recursive Nesting Shannon Wall, and 30 TB Cloud Tier.</pre>
          </div>
        </div>
      </div>
    </section>

    <!-- WING 17C: R:\\ATARI_ST (CRAWLY CRYPT 16-MANUAL ATARI ST C99 STACK) -->
    <section class="gem-win hidden" id="win-atari-st" style="left:96px;top:30px;width:990px;height:635px;z-index:493;">
      <div class="win-title">
        <span class="win-gadget" onclick="closeWin('win-atari-st')">x</span>
        <span class="win-label">R:\\ATARI_ST :: Crawly Crypt 16-Manual C99 Stack (BLiTTER $FF8A00 · GEMDOS · XHDI 1.10 · ProGEM · Codecs)</span>
        <span class="win-gadget" onclick="maxWin('win-atari-st')">^</span>
      </div>
      <div class="win-info" id="atari-st-info">Zero-Heap Freestanding C99 Atari ST Engines + KnowledgeSet 16-Manual FTS5 Index (Advisory Only)</div>
      <div class="win-body" style="gap:6px;">
        <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
          <button class="gem-btn active" id="atari-tab-blitter" onclick="setAtariStTab('blitter')">1. BLiTTER $FF8A00</button>
          <button class="gem-btn" id="atari-tab-gemdos" onclick="setAtariStTab('gemdos')">2. GEMDOS &amp; ARGV</button>
          <button class="gem-btn" id="atari-tab-xhdi" onclick="setAtariStTab('xhdi')">3. XHDI &amp; UNIXMODE</button>
          <button class="gem-btn" id="atari-tab-progem" onclick="setAtariStTab('progem')">4. ProGEM &amp; Errata #1</button>
          <button class="gem-btn" id="atari-tab-codecs" onclick="setAtariStTab('codecs')">5. Codecs &amp; 16-Manual FTS5</button>
          <span class="status-pill" id="atari-status-pill">Ready</span>
        </div>

        <div id="atari-pane-blitter" style="display:flex;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <label style="font-size:11px;">HOP:
              <select id="atari-blt-hop" style="font-family:inherit;font-size:11px;">
                <option value="0">0: All 1s</option>
                <option value="1">1: Halftone</option>
                <option value="2">2: Source</option>
                <option value="3" selected>3: Source &amp; Halftone</option>
              </select>
            </label>
            <label style="font-size:11px;">OP (0..15): <input id="atari-blt-op" type="number" min="0" max="15" value="3" style="width:48px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">SKEW (0..15): <input id="atari-blt-skew" type="number" min="0" max="15" value="4" style="width:48px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;"><input id="atari-blt-fxsr" type="checkbox" /> FXSR</label>
            <label style="font-size:11px;"><input id="atari-blt-nfsr" type="checkbox" checked /> NFSR</label>
            <label style="font-size:11px;"><input id="atari-blt-hog" type="checkbox" /> HOG</label>
            <button class="gem-btn active" onclick="runAtariBlitter()">Run C99 BLiTTER ($FF8A00)</button>
          </div>
          <pre id="atari-blitter-out" style="flex:1;overflow:auto;max-height:460px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Click Run C99 BLiTTER to execute libdri_atari_blitter.so.</pre>
        </div>

        <div id="atari-pane-gemdos" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <input id="atari-gd-args" type="text" value="--tau=0.12 --verify crawlycrypt" style="flex:1;font-family:monospace;font-size:11px;padding:3px 6px;border:1px solid #000;" />
            <label style="font-size:11px;"><input id="atari-gd-mwc" type="checkbox" checked /> MWC l.out Symbols</label>
            <button class="gem-btn active" onclick="runAtariGemdos()">Run GEMDOS BASEPAGE + 0x7F ARGV + 0x601A</button>
          </div>
          <pre id="atari-gemdos-out" style="flex:1;overflow:auto;max-height:460px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Loading libdri_gemdos_exec.so...</pre>
        </div>

        <div id="atari-pane-xhdi" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <label style="font-size:11px;">$UNIXMODE: <input id="atari-xu-env" type="text" value="/._drC" style="width:90px;font-family:monospace;font-size:11px;padding:2px 5px;border:1px solid #000;" /></label>
            <label style="font-size:11px;">Path: <input id="atari-xu-path" type="text" value="foo.c.bak" style="width:140px;font-family:monospace;font-size:11px;padding:2px 5px;border:1px solid #000;" /></label>
            <label style="font-size:11px;">DESKTOP.INF File: <input id="atari-xu-file" type="text" value="MAIN.C" style="width:100px;font-family:monospace;font-size:11px;padding:2px 5px;border:1px solid #000;" /></label>
            <button class="gem-btn active" onclick="runAtariXhdiUnix()">Run XHDI 1.10 + UNIXMODE + DESKTOP.INF</button>
          </div>
          <pre id="atari-xhdi-out" style="flex:1;overflow:auto;max-height:460px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Loading libdri_xhdi_unix.so...</pre>
        </div>

        <div id="atari-pane-progem" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <label style="font-size:11px;">TOS Error: <input id="atari-pg-err" type="number" value="-33" style="width:64px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">Hot mx: <input id="atari-pg-mx" type="number" value="115" style="width:54px;font-family:monospace;font-size:11px;" /></label>
            <label style="font-size:11px;">my: <input id="atari-pg-my" type="number" value="70" style="width:54px;font-family:monospace;font-size:11px;" /></label>
            <button class="gem-btn active" onclick="loadAtariStatus()">Evaluate ProGEM + Errata #1 + CODEHeads</button>
          </div>
          <pre id="atari-progem-out" style="flex:1;overflow:auto;max-height:460px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Loading libdri_gem_aes.so ProGEM &amp; Compendium Errata #1...</pre>
        </div>

        <div id="atari-pane-codecs" style="display:none;flex-direction:column;gap:6px;flex:1;min-height:0;">
          <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;">
            <input id="atari-codecs-q" type="text" value="blitter" placeholder="Search 16 Crawly Crypt manuals (FTS5 BM25)..." style="flex:1;font-family:inherit;font-size:11px;padding:3px 6px;border:1px solid #000;" onkeydown="if(event.key==='Enter') loadAtariCodecs()" />
            <button class="gem-btn active" onclick="loadAtariCodecs()">Search 16 Manuals &amp; Verify Codecs</button>
          </div>
          <pre id="atari-codecs-out" style="flex:1;overflow:auto;max-height:460px;font-size:10.5px;padding:8px;border:1px solid #334;background:#070c16;color:#d6f5e3;">Loading Crawly Crypt codecs &amp; KnowledgeSet FTS5 index...</pre>
        </div>
      </div>
    </section>

    <!-- WING 18: O:\\A_TAU_VIZ (OPERATIONAL METACOGNITION & ACCESSIBLE VOLUME 4-PANEL VISUAL LAYER v2.0) -->
    <section class="gem-win hidden" id="win-metacog" style="left:64px;top:16px;width:1040px;height:680px;z-index:495;">
      <div class="win-title">
        <span class="win-gadget" onclick="stopMetacogBar0Follow();closeWin('win-metacog')">x</span>
        <span class="win-label">O:\\A_TAU_VIZ :: Nuclide Research ||| Operational Metacognition &amp; Accessible Volume Suite (5 Extensions)</span>
        <span class="win-gadget" onclick="maxWin('win-metacog')">^</span>
      </div>
      <div class="win-info" id="mc-viz-info">A_tau(p) = sum_{x in X} 1[p(x) &gt; tau]  ·  K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau)  ·  Phi_4(p) = M_4(p)^(1/4) &gt; tau * A_tau(p)^(1/4) (Advisory Only)</div>
      <div class="win-body" style="gap:5px;">
        <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
          <div class="row" style="gap:5px;flex-wrap:wrap;align-items:center;">
            <select id="mc-viz-source" onchange="onMetacogSourceChange()" style="font-family:inherit;font-size:11px;">
              <option value="lcb_llm">1. GEM LLM -&gt; LCB 8b/6b Wire Stream</option>
              <option value="lcb_protocol">2. LCB 8b/6b Protocol Prefix Simplex</option>
              <option value="helios_kinematics">3. HELIOS 13.6 TeV Kinematics p_T Simplex</option>
              <option value="sunburst_simplex">4. SUNBURST Session Outcome Simplex</option>
              <option value="tomography_8080">5. Live :8080 7-Eq Neural Tomography</option>
              <option value="bar0_ring">6. Live BAR0 4,160 B Ring Oscilloscope</option>
            </select>
            <label style="font-size:10.5px;display:inline-flex;align-items:center;gap:3px;">
              tau:
              <input id="mc-viz-tau-range" type="range" min="0.02" max="0.80" step="0.01" value="0.12" style="width:72px;" oninput="onMetacogTauSlide(this.value)" />
              <input id="mc-viz-tau" type="number" min="0.02" max="0.80" step="0.01" value="0.12" style="width:56px;font-family:monospace;font-size:10.5px;" onchange="onMetacogTauSlide(this.value)" />
            </label>
            <label style="font-size:10px;">Band:
              <input id="mc-viz-blo" type="number" min="0.01" max="0.50" step="0.01" value="0.05" style="width:56px;font-family:monospace;font-size:10px;" onchange="recomputeAndDrawMetacogViz()" />..
              <input id="mc-viz-bhi" type="number" min="0.10" max="0.90" step="0.01" value="0.35" style="width:56px;font-family:monospace;font-size:10px;" onchange="recomputeAndDrawMetacogViz()" />
            </label>
            <label style="font-size:10px;cursor:pointer;"><input id="mc-viz-fault" type="checkbox" onchange="loadMetacogViz()" /> 1-Bit Flip</label>
            <button class="gem-btn" onclick="loadMetacogViz()">Refresh</button>
            <button class="gem-btn" onclick="pushActiveMetacogToBar0()">Push -&gt; BAR0</button>
            <button class="gem-btn" onclick="exportMetacogVizBundle()">Export ATAVIZ.PTP</button>
            <button class="gem-btn" onclick="openAtavizInOutput()">OUTPUT.APP</button>
          </div>
          <span class="status-pill" id="mc-viz-pill">Ready</span>
        </div>
        <div class="row" style="gap:6px;flex-wrap:wrap;align-items:center;font-size:10px;padding:2px 4px;border:1px solid rgba(59,130,246,0.28);background:rgba(14,21,37,0.45);">
          <label style="cursor:pointer;"><input id="mc-viz-thm15" type="checkbox" onchange="onMetacogConsensusToggle()" /> <strong>Thm-15 D_K + 2-Ch Voter</strong></label>
          <label style="cursor:pointer;"><input id="mc-viz-live-peers" type="checkbox" onchange="onMetacogConsensusToggle()" /> Live Peers</label>
          <select id="mc-viz-peer-model" onchange="if(document.getElementById('mc-viz-live-peers').checked) onMetacogConsensusToggle()" style="font-family:monospace;font-size:9.5px;padding:0 2px;">
            <option value="gemma3:270m" selected>gemma3:270m</option>
            <option value="gemma3:1b">gemma3:1b</option>
            <option value="gemma2:2b">gemma2:2b</option>
            <option value="gemma4:e2b">gemma4:e2b</option>
            <option value="qwen2.5:0.5b">qwen2.5:0.5b</option>
            <option value="qwen4:8088">qwen4:8088</option>
          </select>
          <span style="opacity:0.4;">|</span>
          <label style="cursor:pointer;"><input id="mc-viz-tsallis" type="checkbox" checked onchange="recomputeAndDrawMetacogViz()" /> <strong>Capped-Tsallis p*</strong></label>
          <label>a:<input id="mc-viz-alpha" type="number" min="1.10" max="3.00" step="0.05" value="1.75" style="width:56px;font-family:monospace;font-size:10px;" onchange="recomputeAndDrawMetacogViz()" /></label>
          <label>cap:<input id="mc-viz-tmax" type="number" min="0.15" max="0.90" step="0.05" value="0.35" style="width:56px;font-family:monospace;font-size:10px;" onchange="recomputeAndDrawMetacogViz()" /></label>
          <span style="opacity:0.4;">|</span>
          <label><strong>FEPIA eps:</strong><input id="mc-viz-eps" type="range" min="0.00" max="0.35" step="0.01" value="0.00" style="width:62px;" oninput="onMetacogEpsSlide(this.value)" /><span id="mc-viz-eps-lbl" style="font-family:monospace;">0.00</span></label>
          <button class="gem-btn" style="font-size:9.5px;padding:1px 5px;" onclick="resetMetacogSimplex()">Reset Drag</button>
          <span style="opacity:0.4;">|</span>
          <label style="cursor:pointer;"><input id="mc-viz-follow-bar0" type="checkbox" onchange="toggleMetacogBar0Follow(this.checked)" /> <strong>Follow BAR0 (2 Hz)</strong></label>
        </div>
        <div class="row" id="mc-viz-prompt-row" style="gap:5px;align-items:center;display:none;">
          <span style="font-size:10px;font-weight:bold;">:8080 Prompt:</span>
          <input id="mc-viz-prompt" type="text" value="What is the exact Hamming popcount of every valid LCB 8b/6b wire symbol?" style="flex:1;font-family:monospace;font-size:10.5px;padding:2px 6px;" onkeydown="if(event.key==='Enter') loadMetacogViz('tomography_8080')" />
          <button class="gem-btn" onclick="loadMetacogViz('tomography_8080')">Scan Live :8080 (7-Eq)</button>
        </div>
        <div id="mc-viz-cards" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;"></div>
        <div id="mc-viz-ext-strip" style="display:none;font-size:10px;padding:4px 6px;border:1px solid #2b4266;background:#0b1222;color:#e2e8f0;font-family:monospace;line-height:1.4;"></div>
        <div class="row" id="mc-viz-steps" style="gap:4px;flex-wrap:wrap;align-items:center;"></div>
        <div style="flex:1;min-height:0;display:flex;flex-direction:column;background:#080c16;border:1px solid #263654;padding:2px;">
          <canvas id="mc-viz-canvas" width="1000" height="420" style="width:100%;height:100%;max-height:430px;cursor:crosshair;"></canvas>
        </div>
      </div>
    </section>
  </main>
  </div>

  <script id="zoe-gem-bundle" type="application/json">__ZOE_GEM_BUNDLE__</script>
  <script>
  (() => {
    const BUNDLE = JSON.parse(document.getElementById("zoe-gem-bundle").textContent);
    const IS_HTTP = location.protocol === "http:" || location.protocol === "https:";
    let topZ = 100;
    let noteCounter = 0;

    function svEsc(s) {
      return String(s == null ? "" : s)
        .replace(/&/g,"&amp;")
        .replace(/</g,"&lt;")
        .replace(/>/g,"&gt;")
        .replace(/"/g,"&quot;")
        .replace(/'/g,"&#39;");
    }
    function safeHex(c, fb = "#f35670") {
      return /^#[0-9a-fA-F]{6}$/.test(String(c || "")) ? String(c) : fb;
    }
    function safeCssColor(c, fb = "#111") {
      const s = String(c || "");
      return (/^#[0-9a-fA-F]{6}$/.test(s) || /^var\\(--[a-z0-9-]+\\)$/i.test(s)) ? s : fb;
    }
    function safeSlug(k, fb = "zoe") {
      return /^[a-z0-9_-]{1,32}$/i.test(String(k || "")) ? String(k) : fb;
    }

    const AES_NAMES = {
      10: "MN_SELECTED", 20: "WM_REDRAW", 21: "WM_TOPPED", 22: "WM_CLOSED",
      23: "WM_FULLED", 27: "WM_SIZED", 28: "WM_MOVED", 30: "WM_UNTOPPED",
      40: "AC_OPEN", 41: "AC_CLOSE", 53: "CT_SWITCH", 100: "CALCLOCK_SPOOL", 101: "CALCLOCK_ACK"
    };

    const GEM_PAL_STD = [
      "#ffffff","#000000","#ff0000","#00ff00","#0000ff","#00ffff","#ffff00","#ff00ff",
      "#adaaad","#525552","#ad0000","#00aa00","#0000ad","#00aaad","#adaa00","#ad00ad"
    ];
    const GEM_PAL_5 = [
      ...GEM_PAL_STD.slice(0,8),
      "#00756b","#ffc300","#636163","#adc3ad","#adc3ad","#efebef","#c6c3c6","#9c9a9c"
    ];

    // --- 16-Byte AES Message Bus Logger ---
    function pack16(words) {
      const buf = new ArrayBuffer(16);
      const dv = new DataView(buf);
      for (let i = 0; i < 8; i++) dv.setInt16(i * 2, words[i] || 0, true);
      return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, "0")).join("");
    }
    window.logAES = (type, sender, data = [0,0,0,0,0]) => {
      const words = [type, sender, 0, data[0]||0, data[1]||0, data[2]||0, data[3]||0, data[4]||0];
      const hex = pack16(words);
      const el = document.getElementById("aes-bus-log");
      if (!el) return;
      const line = document.createElement("div");
      const name = AES_NAMES[type] || ("MSG_" + type);
      line.textContent = `[${new Date().toTimeString().slice(0,8)}] ${name.padEnd(15)} hex=${hex} words=${JSON.stringify(words)}`;
      el.appendChild(line);
      el.scrollTop = el.scrollHeight;
    };

    // --- Window Management + Dragging ---
    function focusWin(win) {
      document.querySelectorAll(".gem-win .win-title").forEach(t => t.classList.add("inactive"));
      topZ += 1;
      win.style.zIndex = topZ;
      const title = win.querySelector(".win-title");
      if (title) title.classList.remove("inactive");
      logAES(21, 1, [topZ & 0x7fff, 0, 0, 0, 0]);
    }
    window.openWin = (id) => {
      const w = document.getElementById(id);
      if (!w) return;
      w.classList.remove("hidden");
      focusWin(w);
    };
    window.closeWin = (id) => {
      const w = document.getElementById(id);
      if (!w) return;
      w.classList.add("hidden");
      w.classList.remove("maximized");
      logAES(22, 1, [0, 0, 0, 0, 0]);
    };
    window.maxWin = (id) => {
      const w = document.getElementById(id);
      if (!w) return;
      w.classList.toggle("maximized");
      focusWin(w);
      logAES(23, 1, [0, 0, 0, 0, 0]);
    };
    window.openAcc = (id, accId) => { openWin(id); logAES(40, 0, [0, accId, 0, 0, 0]); };
    window.closeAcc = (id, accId) => { closeWin(id); logAES(41, 0, [0, accId, 0, 0, 0]); };
    window.openAllSisters = () => ["win-clara","win-dorothy","win-helen","win-eliza"].forEach(openWin);

    function makeDraggable(el, handle, emitMove) {
      let dragging = false, sx = 0, sy = 0, ox = 0, oy = 0;
      handle.addEventListener("mousedown", (e) => {
        if (e.target.classList.contains("win-gadget") || el.classList.contains("maximized")) return;
        if (el.classList.contains("sister-win") && document.getElementById("stage").classList.contains("dual-pane-mode")) return;
        dragging = true;
        if (el.classList.contains("gem-win")) focusWin(el);
        sx = e.clientX; sy = e.clientY;
        ox = el.offsetLeft; oy = el.offsetTop;
        e.preventDefault();
      });
      window.addEventListener("mousemove", (e) => {
        if (!dragging) return;
        el.style.left = Math.max(0, ox + (e.clientX - sx)) + "px";
        el.style.top = Math.max(0, oy + (e.clientY - sy)) + "px";
      });
      window.addEventListener("mouseup", () => {
        if (!dragging) return;
        dragging = false;
        if (emitMove) logAES(28, 1, [1, el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight]);
      });
    }
    document.querySelectorAll(".gem-win").forEach(w => {
      w.addEventListener("mousedown", () => focusWin(w));
      const t = w.querySelector(".win-title");
      if (t) {
        makeDraggable(w, t, true);
        t.addEventListener("dblclick", (e) => {
          if (e.target.classList.contains("win-gadget")) return;
          w.classList.toggle("shaded");
          const shaded = w.classList.contains("shaded");
          logAES(shaded ? 22360 : 22361, 1, [shaded ? 1 : 0, 0, 0, 0, 0]);
        });
      }
    });

    // --- Q:\\GEM4: GEM 4.0 Protocols, XCONTROL .CPX, C99 VDI 3.1 CellArray & Tier 3 Studios ---
    window.openGem4Desk = (tab) => {
      openWin("win-gem4");
      setGem4Tab(tab || "protocols");
      loadGem4Status();
    };
    window.setGem4Tab = (tab) => {
      ["protocols", "cpx", "vdi", "studios", "tokenflip", "formulas"].forEach(k => {
        const p = document.getElementById(`gem4-pane-${k}`);
        const b = document.getElementById(`gem4-tab-${k}`);
        if (p) p.style.display = (k === tab) ? "flex" : "none";
        if (b) b.classList.toggle("active", k === tab);
      });
      if (tab === "vdi") loadGem4CellArray(8, 12);
      if (tab === "cpx") invokeGem4Cpx("TAUC", "status", {});
      if (tab === "studios") runGem4Demo();
      if (tab === "tokenflip") loadTokenFlipState();
      if (tab === "formulas") loadGem4BookFormulas();
    };
    window.renderTokenFlipPayload = (d) => {
      if (!d || !d.ok) return;
      const stage = document.getElementById("tf-svg-stage");
      if (stage && d.svg) stage.innerHTML = d.svg;
      const asc = document.getElementById("tf-ascii-out");
      if (asc) asc.textContent = d.ascii_schematic || "";
      const pill = document.getElementById("tf-status-pill");
      if (pill) pill.textContent = `${d.c99_accelerated ? "C99" : "Py"} | S_${d.t}=${d.active_face} (pre=${d.prev_face}) | inv=${d.invariants_ok}`;
      const bA = document.getElementById("tf-preset-actor");
      const bG = document.getElementById("tf-preset-agy");
      const bS22 = document.getElementById("tf-preset-s22");
      if (bA) bA.classList.toggle("active", d.preset === "actor");
      if (bG) bG.classList.toggle("active", d.preset === "agy_step_142");
      if (bS22) bS22.classList.toggle("active", d.preset === "agy_step_22");
      const rbar = document.getElementById("tf-radial-bar");
      if (rbar) {
        rbar.innerHTML = "";
        (d.faces || []).forEach(f => {
          const btn = document.createElement("button");
          btn.className = "gem-btn" + (f.index === d.active_face ? " active" : "");
          btn.textContent = `F_${f.index}: ${f.label}`;
          btn.onclick = () => actTokenFlip("radial", { index: f.index });
          rbar.appendChild(btn);
        });
      }
      const jout = document.getElementById("tf-json-out");
      if (jout) {
        jout.textContent = JSON.stringify({
          contract: d.contract,
          c99_accelerated: d.c99_accelerated,
          invariants_ok: d.invariants_ok,
          equation: d.equation,
          t: d.t,
          active_face: d.active_face,
          prev_face: d.prev_face,
          root: d.root,
          whitebox_peer_witness: d.whitebox_peer_witness || null,
          recent_history: (d.history || []).slice(-5),
        }, null, 2);
      }
    };
    window.loadTokenFlipState = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/token-flip");
      if (!r.ok) return;
      renderTokenFlipPayload(await r.json());
    };
    window.actTokenFlip = async (action, extra) => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/token-flip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ action }, extra || {})),
      });
      if (!r.ok) return;
      renderTokenFlipPayload(await r.json());
    };
    window.runTokenFlipShadowWitness = async (backend) => {
      if (!IS_HTTP) return;
      const pill = document.getElementById("tf-status-pill");
      if (pill) pill.textContent = "Probing local :8080 PyTorch white-box witness...";
      const r = await fetch("/api/rome/token-flip/shadow-probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ backend: backend || "pytorch", privacy_mode: "action_only", tau: 0.12 }),
      });
      if (!r.ok) return;
      renderTokenFlipPayload(await r.json());
    };
    window.loadGem4Status = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/gem4/status");
      if (!r.ok) return;
      const d = await r.json();
      const pill = document.getElementById("gem4-status-pill");
      if (pill) pill.textContent = `Cookies: ${Object.keys(d.cookie_jar || {}).length} · CPX: ${(d.cpx_applets || []).length} · SHA-384 ${String(d.sha384 || "").slice(0, 12)}`;
      const pre = document.getElementById("gem4-proto-json");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };
    window.invokeGem4Cpx = async (cpxId, action, paramsObj) => {
      if (!IS_HTTP) return;
      const q = new URLSearchParams({ id: cpxId, action: action || "status", params: JSON.stringify(paramsObj || {}) });
      const r = await fetch(`/api/rome/gem4/cpx?${q.toString()}`);
      if (!r.ok) return;
      const d = await r.json();
      const pre = document.getElementById("gem4-cpx-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
      logAES(0x4701, 1, [0, 0, 0, 0, 0]);
    };
    window.loadGem4CellArray = async (rows, cols) => {
      if (!IS_HTTP) return;
      const r = await fetch(`/api/rome/gem4/cellarray?rows=${rows || 8}&cols=${cols || 12}`);
      if (!r.ok) return;
      const d = await r.json();
      const img = document.getElementById("gem4-vdi-img");
      if (img && d.png_data_url) img.src = d.png_data_url;
      const pill = document.getElementById("gem4-vdi-pill");
      if (pill) pill.textContent = `${d.rows}x${d.cols} C99 v_cellarray | SHA-384 ${String(d.framebuffer_sha384 || "").slice(0, 12)}`;
      const pre = document.getElementById("gem4-vdi-out");
      if (pre) pre.textContent = JSON.stringify({ rows: d.rows, cols: d.cols, framebuffer_sha384: d.framebuffer_sha384, vq_cellarray_readback: d.readback, devinfo: d.devinfo }, null, 2);
    };
    window.runGem4Demo = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/gem4/demo");
      if (!r.ok) return;
      const d = await r.json();
      const out = document.getElementById("gem4-demo-out");
      if (out) out.textContent = JSON.stringify(d.protocols_demo || d, null, 2);
      const svgBox = document.getElementById("gem4-artline-svg");
      if (svgBox && d.artline_blend_svg) svgBox.innerHTML = d.artline_blend_svg;
      const stOut = document.getElementById("gem4-studios-out");
      if (stOut) stOut.textContent = JSON.stringify(d.studios_summary || {}, null, 2);
    };
    window.loadGem4BookFormulas = async () => {
      if (!IS_HTTP) return;
      const dpi = Number((document.getElementById("bf-dpi") || {}).value || 300);
      const lpi = Number((document.getElementById("bf-lpi") || {}).value || 50);
      const skew = Number((document.getElementById("bf-skew") || {}).value || 450);
      const sharp = Number((document.getElementById("bf-sharp") || {}).value || 16384);
      const q = new URLSearchParams({ dpi: String(dpi), lpi: String(lpi), skew: String(skew), sharp: String(sharp) });
      const r = await fetch(`/api/rome/gem4/formulas?${q.toString()}`);
      if (!r.ok) return;
      const d = await r.json();
      const pill = document.getElementById("bf-status-pill");
      if (pill) pill.textContent = `${d.c99_native ? "C99 Native" : "Python"} | G=${d.artline.halftone_grays} grays | SHA-384 ${String(d.sha384 || "").slice(0, 12)}`;
      const svgBox = document.getElementById("bf-svg-stage");
      if (svgBox && d.svg) svgBox.innerHTML = d.svg;
      const clk = document.getElementById("bf-clocks-out");
      if (clk) clk.textContent = d.clocks_ascii || "";
      const jout = document.getElementById("bf-json-out");
      if (jout) jout.textContent = JSON.stringify(d.receipt || d, null, 2);
    };

    // --- W:\\WEIGHTS: Live 3D Transformer Manifold + 2D Weight Oscilloscope + 5-Type Spine + PT2 ---
    const _wgtState = {
      frame: null,
      spine: null,
      prefixIds: [],
      streamTimer: null,
      agyTimer: null,
      yaw: 0.62,
      pitch: 0.36,
      dragging: false,
      lastX: 0,
      lastY: 0,
      animRaf: null,
    };

    window.stopWeightsLoops = () => {
      if (_wgtState.streamTimer) { clearInterval(_wgtState.streamTimer); _wgtState.streamTimer = null; }
      if (_wgtState.agyTimer) { clearInterval(_wgtState.agyTimer); _wgtState.agyTimer = null; }
      if (_wgtState.animRaf) { cancelAnimationFrame(_wgtState.animRaf); _wgtState.animRaf = null; }
      const sb = document.getElementById("wgt-stream-btn");
      if (sb) { sb.textContent = "Play Live Stream"; sb.classList.remove("active"); }
      const ab = document.getElementById("wgt-agy-btn");
      if (ab) { ab.textContent = "Auto-Follow agy"; ab.classList.remove("active"); }
    };

    window.resetWeightsPrefix = () => { _wgtState.prefixIds = []; };

    window.openWeightsOscilloscope = (tab, maximize) => {
      openWin("win-weights");
      const w = document.getElementById("win-weights");
      if (maximize && w) w.classList.add("maximized");
      setWeightsTab(tab || "manifold");
      if (!_wgtState.frame) runWeightsProbe(false);
      startWeights3DLoop();
    };

    window.openStorageDesk = (maximize) => {
      openWin("win-storage");
      const w = document.getElementById("win-storage");
      if (maximize && w) w.classList.add("maximized");
      loadStorageStatus();
    };

    window.loadStorageStatus = async () => {
      const pill = document.getElementById("stor-status-pill");
      const out = document.getElementById("stor-pools-out");
      if (pill) pill.textContent = "Probing tiers...";
      try {
        const res = await fetch("/api/rome/storage/status");
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "storage status failed");
        const pools = data.pools || {};
        const vault = data.vault || {};
        const lines = [
          "UNIFIED PERSISTENT POOL: " + (pools.persistent_total_human || "0 B") + " total | " + (pools.persistent_free_human || "0 B") + " free",
          "HOT NVME (C:)          : " + (pools.nvme_free_human || "0 B") + " free (" + Number(pools.nvme_used_pct || 0).toFixed(1) + "% used)",
          "RECOMMENDED COLD TIER  : " + (pools.recommended_cold_drive || "G:") + " " + (pools.recommended_cold_tier || ""),
          "C99 KERNEL / XHDI 1.10 : storage_c99=" + String(!!data.c99_kernel_ready) + " | xhdi=" + String(!!pools.xhdi_c99_ready),
          "",
          "MOUNTED TIERS:"
        ];
        (pools.tiers || []).forEach((t) => {
          lines.push("  " + t.drive_letter + " " + t.label + " | mounted=" + String(!!t.mounted) + " | used=" + Number(t.used_pct || 0).toFixed(1) + "% | " + t.pressure);
        });
        lines.push("");
        lines.push("FASTCDC CAS VAULT: " + String(vault.object_count || 0) + " objs | " + (vault.logical_human || "0 B") + " -> " + (vault.physical_human || "0 B") + " (" + Number(vault.total_multiplier || 1).toFixed(2) + "x)");
        lines.push("SHA-384: " + String(data.sha384 || "").slice(0, 24));
        if (out) out.textContent = lines.join("\\n");
        if (pill) pill.textContent = (pools.persistent_free_human || "0 B") + " free";
      } catch (err) {
        if (out) out.textContent = "Storage error: " + String(err);
        if (pill) pill.textContent = "Error";
      }
    };

    window.runRomeStorageExperiment = async () => {
      const pill = document.getElementById("stor-status-pill");
      const out = document.getElementById("stor-exp-out");
      if (pill) pill.textContent = "Running PT Lab (d=1..8)...";
      try {
        const res = await fetch("/api/rome/storage/experiment");
        const exp = await res.json();
        if (!res.ok) throw new Error(exp.error || "experiment failed");
        const a = exp.exp_a_vdi_kolmogorov || {};
        const b = exp.exp_b_fastcdc_ptp_cas || {};
        const c = exp.exp_c_recursive_ptp_nesting || {};
        const d = exp.exp_d_multitier_pool || {};
        const rc = c.random_curve || [];
        const tc = c.text_curve || [];
        const lines = [
          "[A] VDI .PTS vs 4K Bitmap: " + String(a.vdi_pts_bytes || 0) + " B vs 33.18 MB = " + String(a.compactness_ratio || 0) + "x lossless",
          "[B] FastCDC + Codec in 1990 .PTP: " + String(b.logical_bytes || 0) + " B -> " + String(b.ptp_archive_bytes || 0) + " B (" + String(b.end_to_end_ratio || 0) + "x, SHA-384=" + String(!!b.roundtrip_sha384_ok) + ")",
          "[C] Recursive .PTP Nesting (d=1.." + String(c.nesting_depth || 8) + "):",
          "    Random (H0=" + String(c.random_h0_bits || 0) + " b/B): d1=" + String(rc[0] ? rc[0].ptp_bytes : 0) + " B -> dN=" + String(rc.length ? rc[rc.length - 1].ptp_bytes : 0) + " B (grew=" + String(!!c.random_strictly_grew) + ")",
          "    Text   (H0=" + String(c.text_h0_bits || 0) + " b/B): " + String(c.text_original_bytes || 0) + " B -> d1=" + String(tc[0] ? tc[0].ptp_bytes : 0) + " B -> dN=" + String(tc.length ? tc[tc.length - 1].ptp_bytes : 0) + " B",
          "[D] Multi-Tier Pool: " + String(d.persistent_free_human || "0 B") + " free | 4 GiB->512 B stub = " + String(d.example_4gib_local_mult || 0) + "x local relief",
          "SHA-384: " + String(exp.sha384 || "").slice(0, 24)
        ];
        if (out) out.textContent = lines.join("\\n");
        if (pill) pill.textContent = "PT Lab Verified";
      } catch (err) {
        if (out) out.textContent = "Experiment error: " + String(err);
        if (pill) pill.textContent = "Error";
      }
    };

    window.projectRomeStoragePt2 = async () => {
      const pill = document.getElementById("stor-status-pill");
      try {
        const res = await fetch("/api/rome/storage/project-pt2");
        const rec = await res.json();
        if (!res.ok) throw new Error(rec.error || "project-pt2 failed");
        if (pill) pill.textContent = "Projected " + (rec.dos_open_path || "STORLIVE.PTP") + " (" + String(rec.bytes || 0) + " B)";
      } catch (err) {
        if (pill) pill.textContent = "PT2 err: " + String(err);
      }
    };

    window.setWeightsTab = (tab) => {
      ["manifold", "spine", "pt2"].forEach(k => {
        const p = document.getElementById(`wgt-pane-${k}`);
        const b = document.getElementById(`wgt-tab-${k}`);
        if (p) p.style.display = (k === tab) ? "flex" : "none";
        if (b) b.classList.toggle("active", k === tab);
      });
      if (tab === "spine") loadWeightsSessionSpine();
      if (tab === "pt2") loadWeightsPt2Deck();
    };

    function _signedColor(v) {
      const c = Math.max(-1, Math.min(1, Number(v) || 0));
      if (c >= 0) {
        const r = Math.round(14 + c * 222);
        const g = Math.round(18 + c * 54);
        const b = Math.round(28 + c * 125);
        return `rgb(${r},${g},${b})`;
      } else {
        const a = -c;
        const r = Math.round(14 + a * 45);
        const g = Math.round(18 + a * 114);
        const b = Math.round(28 + a * 218);
        return `rgb(${r},${g},${b})`;
      }
    }

    function _proj3D(x, y, z, cx, cy, scale) {
      const cyaw = Math.cos(_wgtState.yaw), syaw = Math.sin(_wgtState.yaw);
      const cp = Math.cos(_wgtState.pitch), sp = Math.sin(_wgtState.pitch);
      const x1 = x * cyaw - y * syaw;
      const y1 = x * syaw + y * cyaw;
      const y2 = y1 * cp - z * sp;
      const z2 = y1 * sp + z * cp;
      const fov = 4.6 / (4.6 + y2 * 0.45);
      return { sx: cx + x1 * scale * fov, sy: cy - z2 * scale * fov, depth: y2, fov };
    }

    function renderWeights3DManifold() {
      const cv = document.getElementById("wgt-canvas-3d");
      const d = _wgtState.frame;
      if (!cv || !d) return;
      const ctx = cv.getContext("2d");
      const W = cv.width, H = cv.height;
      ctx.fillStyle = "#080b12";
      ctx.fillRect(0, 0, W, H);
      const cx = W * 0.50, cy = H * 0.54, sc = Math.min(W, H) * 0.25;
      const bloom = ctx.createRadialGradient(cx, cy, 8, cx, cy, Math.min(W, H) * 0.55);
      bloom.addColorStop(0, "rgba(236,72,153,0.16)");
      bloom.addColorStop(0.5, "rgba(59,130,246,0.08)");
      bloom.addColorStop(1, "rgba(8,11,18,0)");
      ctx.fillStyle = bloom;
      ctx.fillRect(0, 0, W, H);
      const ll = d.logit_lens || [];
      const nL = Math.max(1, ll.length);
      const selL = Number(d.layer_idx || 0);
      const maxH = Math.max(1, ...ll.map(r => Number(r.h_norm || 0)));
      const maxV = Math.max(1, ...ll.map(r => Number(r.vel_norm || 0)));

      // 1. Stacked 3D Layer Plates (L0 bottom -> L_{n-1} top)
      for (let i = 0; i < nL; i++) {
        const z = -1.35 + (2.35 * i) / Math.max(1, nL - 1);
        const rInfo = ll[i] || {};
        const vNorm = Number(rInfo.vel_norm || 0) / maxV;
        const isSel = (i === selL);
        const half = isSel ? 1.18 : 0.96;
        const c0 = _proj3D(-half, -half, z, cx, cy, sc);
        const c1 = _proj3D(half, -half, z, cx, cy, sc);
        const c2 = _proj3D(half, half, z, cx, cy, sc);
        const c3 = _proj3D(-half, half, z, cx, cy, sc);

        ctx.beginPath();
        ctx.moveTo(c0.sx, c0.sy); ctx.lineTo(c1.sx, c1.sy);
        ctx.lineTo(c2.sx, c2.sy); ctx.lineTo(c3.sx, c3.sy);
        ctx.closePath();
        ctx.fillStyle = isSel
          ? "rgba(236,72,153,0.22)"
          : (vNorm > 0.65 ? "rgba(236,72,153,0.09)" : "rgba(59,130,246,0.06)");
        ctx.fill();
        ctx.strokeStyle = isSel ? "#f472b6" : (i % 4 === 0 ? "rgba(147,197,253,0.45)" : "rgba(51,65,85,0.42)");
        ctx.lineWidth = isSel ? 1.8 : 0.75;
        ctx.stroke();

        // Residual activation pulse bar across plate
        const wave = rInfo.wave_32 || [];
        if (wave.length >= 8 && (isSel || i % 3 === 0)) {
          ctx.beginPath();
          for (let k = 0; k < 8; k++) {
            const wx = -half * 0.8 + (1.6 * half * k) / 7;
            const wy = wave[k * 4] * 0.45;
            const wp = _proj3D(wx, wy, z, cx, cy, sc);
            if (k === 0) ctx.moveTo(wp.sx, wp.sy); else ctx.lineTo(wp.sx, wp.sy);
          }
          ctx.strokeStyle = isSel ? "#facc15" : "rgba(96,165,250,0.45)";
          ctx.lineWidth = isSel ? 1.6 : 0.9;
          ctx.stroke();
        }
        if (i === 0 || i === selL || i === nL - 1) {
          ctx.fillStyle = isSel ? "#facc15" : "#94a3b8";
          ctx.font = "9px monospace";
          ctx.fillText(`L${i} ${String(rInfo.top_token || "").slice(0, 8)}`, c1.sx + 4, c1.sy + 3);
        }
      }

      // 2. 3D Multi-Head Attention Arcs curving across active layers
      const attn = d.attention_3d || {};
      const arcs = attn.arcs || [];
      const nTok = Math.max(2, (attn.tokens || []).length);
      for (let a = 0; a < arcs.length; a++) {
        const arc = arcs[a];
        if (arc.layer !== selL && arc.layer % 4 !== 0) continue;
        const z = -1.35 + (2.35 * arc.layer) / Math.max(1, nL - 1);
        const xSrc = -0.85 + (1.70 * arc.src) / Math.max(1, nTok - 1);
        const xDst = -0.85 + (1.70 * arc.dst) / Math.max(1, nTok - 1);
        const yOff = -0.65 + (1.30 * (arc.head % 7)) / 6;
        const p0 = _proj3D(xSrc, yOff, z, cx, cy, sc);
        const pm = _proj3D((xSrc + xDst) * 0.5, yOff - 0.35, z + 0.16, cx, cy, sc);
        const p1 = _proj3D(xDst, yOff, z, cx, cy, sc);
        ctx.beginPath();
        ctx.moveTo(p0.sx, p0.sy);
        ctx.quadraticCurveTo(pm.sx, pm.sy, p1.sx, p1.sy);
        const alpha = Math.min(0.85, 0.20 + Number(arc.weight || 0.2) * 0.75);
        ctx.strokeStyle = arc.layer === selL ? `rgba(244,114,182,${alpha})` : `rgba(56,189,248,${alpha * 0.55})`;
        ctx.lineWidth = arc.layer === selL ? 1.5 : 0.85;
        ctx.stroke();
      }

      // 3. Glowing Residual Stream Velocity Ribbon (L0 -> L_{n-1})
      ctx.beginPath();
      for (let i = 0; i < nL; i++) {
        const r = ll[i] || {};
        const z = -1.35 + (2.35 * i) / Math.max(1, nL - 1);
        const ang = (Number(r.turn_deg || 0) * Math.PI) / 90.0 + i * 0.22;
        const rad = 0.15 + 0.62 * (Number(r.vel_norm || 0) / maxV);
        const pt = _proj3D(rad * Math.cos(ang), rad * Math.sin(ang), z, cx, cy, sc);
        if (i === 0) ctx.moveTo(pt.sx, pt.sy); else ctx.lineTo(pt.sx, pt.sy);
      }
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2.4;
      ctx.stroke();

      // 4. Horizontal A_tau(p) Threshold Plane + Top-8 lm_head Attractor Spheres
      const dist = d.distribution || {};
      const tau = Number(dist.tau || 0.12);
      const zBase = 1.18;
      const zTau = zBase + Math.min(0.75, tau * 0.85);
      const tp0 = _proj3D(-1.05, -1.05, zTau, cx, cy, sc);
      const tp1 = _proj3D(1.05, -1.05, zTau, cx, cy, sc);
      const tp2 = _proj3D(1.05, 1.05, zTau, cx, cy, sc);
      const tp3 = _proj3D(-1.05, 1.05, zTau, cx, cy, sc);
      ctx.beginPath();
      ctx.moveTo(tp0.sx, tp0.sy); ctx.lineTo(tp1.sx, tp1.sy);
      ctx.lineTo(tp2.sx, tp2.sy); ctx.lineTo(tp3.sx, tp3.sy);
      ctx.closePath();
      ctx.fillStyle = "rgba(250,204,21,0.10)";
      ctx.fill();
      ctx.strokeStyle = "rgba(250,204,21,0.75)";
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.setLineDash([]);
      const rightCorner = [tp0, tp1, tp2, tp3].reduce((a, b) => (b.sx > a.sx ? b : a), tp0);
      ctx.fillStyle = "#facc15";
      ctx.font = "9.5px monospace";
      ctx.fillText(`A_tau=${dist.a_tau} (tau=${tau.toFixed(2)})`, Math.min(W - 148, rightCorner.sx + 6), Math.max(62, rightCorner.sy + 3));

      const attrs = ((d.lm_head_coupling || {}).attractors_3d) || [];
      attrs.forEach(at => {
        const zA = zBase + Math.min(0.85, Number(at.prob || 0) * 0.85);
        const pFoot = _proj3D(at.x, at.y, zBase - 0.18, cx, cy, sc);
        const pTop = _proj3D(at.x, at.y, zA, cx, cy, sc);
        ctx.beginPath();
        ctx.moveTo(pFoot.sx, pFoot.sy);
        ctx.lineTo(pTop.sx, pTop.sy);
        ctx.strokeStyle = at.above_tau ? "rgba(236,72,153,0.75)" : "rgba(100,116,139,0.45)";
        ctx.lineWidth = at.above_tau ? 1.6 : 0.9;
        ctx.stroke();

        const rSph = at.above_tau ? (6.5 + Number(at.prob || 0) * 9.0) : 4.2;
        if (at.above_tau) {
          const glow = ctx.createRadialGradient(pTop.sx, pTop.sy, 1, pTop.sx, pTop.sy, rSph * 2.4);
          glow.addColorStop(0, "rgba(236,72,153,0.45)");
          glow.addColorStop(1, "rgba(236,72,153,0)");
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(pTop.sx, pTop.sy, rSph * 2.4, 0, Math.PI * 2);
          ctx.fill();
        }
        const sg = ctx.createRadialGradient(pTop.sx - rSph * 0.3, pTop.sy - rSph * 0.3, 1, pTop.sx, pTop.sy, rSph);
        if (at.above_tau) {
          sg.addColorStop(0, "#fdf2f8");
          sg.addColorStop(0.5, "#ec4899");
          sg.addColorStop(1, "#701a47");
        } else {
          sg.addColorStop(0, "#dbeafe");
          sg.addColorStop(0.5, "#3b82f6");
          sg.addColorStop(1, "#1e3a8a");
        }
        ctx.beginPath();
        ctx.arc(pTop.sx, pTop.sy, rSph, 0, Math.PI * 2);
        ctx.fillStyle = sg;
        ctx.fill();
        if (at.rank < 4 || at.above_tau) {
          const lbl = `${String(at.token || "").trim() || JSON.stringify(at.token)} (${(at.prob * 100).toFixed(1)}%)`;
          const ly = pTop.sy + (at.rank === 0 ? -rSph - 4 : (at.rank % 2 === 1 ? 12 : -5));
          const lx = Math.min(W - 95, pTop.sx + rSph + 4);
          ctx.fillStyle = "rgba(5,8,17,0.78)";
          ctx.fillRect(lx - 2, ly - 9, Math.min(110, lbl.length * 6.0 + 4), 11);
          ctx.fillStyle = at.above_tau ? "#f8fafc" : "#94a3b8";
          ctx.font = "9.5px monospace";
          ctx.fillText(lbl, lx, ly);
        }
      });

      // Top-left compact HUD
      ctx.fillStyle = "rgba(11,17,32,0.86)";
      ctx.fillRect(8, 8, 265, 42);
      ctx.strokeStyle = "#334155";
      ctx.strokeRect(8, 8, 265, 42);
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "10px monospace";
      ctx.fillText(`${String(d.model || "").split("/").pop()} | ${nL}L x ${d.num_heads || 0}H | ${d.compute_ms || 0}ms`, 14, 23);
      ctx.fillStyle = "#f472b6";
      ctx.fillText(`A_tau=${dist.a_tau} | Phi_4=${Number(dist.phi4 || 0).toFixed(3)} | H=${Number(dist.h_nats || 0).toFixed(2)} | ${dist.decision_gate}`, 14, 40);
    }

    function renderWeights2DPanels() {
      const d = _wgtState.frame;
      if (!d) return;
      // 1. 24x24 Signed Parameter Weight Matrix Heatmap
      const wt = d.weight_tile || {};
      const tile = wt.heatmap || [];
      const cvT = document.getElementById("wgt-canvas-tile");
      if (cvT && tile.length) {
        const ctx = cvT.getContext("2d");
        const W = cvT.width, H = cvT.height;
        ctx.fillStyle = "#050811"; ctx.fillRect(0, 0, W, H);
        const rows = tile.length, cols = tile[0].length;
        const cw = W / cols, ch = H / rows;
        for (let r = 0; r < rows; r++) {
          for (let c = 0; c < cols; c++) {
            ctx.fillStyle = _signedColor(tile[r][c]);
            ctx.fillRect(c * cw, r * ch, cw + 0.5, ch + 0.5);
          }
        }
      }
      const hdr = document.getElementById("wgt-tile-hdr");
      if (hdr) hdr.textContent = `L${d.layer_idx} ${d.tensor_name} ${(wt.shape || []).join("x")} (${wt.dtype || "f32"}) ||W||_F=${wt.frobenius_norm}`;
      const rf = document.getElementById("wgt-raw-floats");
      if (rf) {
        const sl = (wt.raw_slice_4x4 || []).map(row => row.map(v => (v >= 0 ? "+" : "") + Number(v).toFixed(4)).join(" ")).join("\\n");
        rf.textContent = `min=${wt.min} max=${wt.max} std=${wt.std} zero<0.01:${wt.sparsity_pct}%\\n${sl}`;
      }

      // 2. lm_head 8x8 Cosine Coupling + Top-8 Simplex Bars
      const lm = d.lm_head_coupling || {};
      const cmat = lm.cosine_matrix || [];
      const cvH = document.getElementById("wgt-canvas-head");
      if (cvH) {
        const ctx = cvH.getContext("2d");
        const W = cvH.width, H = cvH.height;
        ctx.fillStyle = "#050811"; ctx.fillRect(0, 0, W, H);
        const k = cmat.length;
        const sq = Math.min(H - 12, W * 0.48);
        if (k > 0) {
          const cell = sq / k;
          for (let i = 0; i < k; i++) {
            for (let j = 0; j < k; j++) {
              ctx.fillStyle = _signedColor(cmat[i][j]);
              ctx.fillRect(4 + j * cell, 6 + i * cell, cell - 0.5, cell - 0.5);
            }
          }
        }
        const bx0 = sq + 14;
        const bw = W - bx0 - 8;
        const toks = lm.tokens || [];
        const probs = lm.probs || [];
        const tau = Number((d.distribution || {}).tau || 0.12);
        const rowH = (H - 14) / Math.max(1, toks.length);
        // Tau threshold vertical line
        const tx = bx0 + Math.min(1, tau) * bw;
        ctx.strokeStyle = "#facc15"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(tx, 4); ctx.lineTo(tx, H - 6); ctx.stroke();
        for (let i = 0; i < toks.length; i++) {
          const py = 8 + i * rowH;
          const p = Number(probs[i] || 0);
          ctx.fillStyle = p > tau ? "#ec4899" : "#3b82f6";
          ctx.fillRect(bx0, py, Math.max(2, p * bw), Math.max(5, rowH - 5));
          ctx.fillStyle = "#f8fafc"; ctx.font = "9px monospace";
          ctx.fillText(`${String(toks[i]).slice(0, 7)} ${(p * 100).toFixed(1)}%`, bx0 + 2, py + Math.max(7, rowH - 6));
        }
      }
      const ds = document.getElementById("wgt-dist-stats");
      if (ds) {
        const dist = d.distribution || {};
        const caus = d.causal_sensitivity || [];
        const topC = caus.length ? caus.reduce((a, b) => (b.grad_norm > a.grad_norm ? b : a), caus[0]) : null;
        ds.textContent =
          `top='${dist.top_token}' p=${Number(dist.top_prob || 0).toFixed(3)} tail=${Number(dist.tail_mass || 0).toFixed(4)}\\n` +
          `A_tau=${dist.a_tau} Phi4=${Number(dist.phi4 || 0).toFixed(3)} H=${Number(dist.h_nats || 0).toFixed(2)} [${dist.decision_gate}]\\n` +
          (topC ? `Causal Eq.5 peak: '${topC.token}' ||dA/de||=${topC.grad_norm}` : `Attn3D arcs=${((d.attention_3d || {}).arcs || []).length} | SHA-384 ${String(d.receipt_sha384 || "").slice(0, 14)}`);
      }

      // 3. 24-Layer Logit-Lens Crystallization Ladder
      const cvL = document.getElementById("wgt-canvas-lens");
      const ll = d.logit_lens || [];
      if (cvL && ll.length) {
        const ctx = cvL.getContext("2d");
        const W = cvL.width, H = cvL.height;
        ctx.fillStyle = "#050811"; ctx.fillRect(0, 0, W, H);
        const n = ll.length;
        const colW = W / n;
        const maxVel = Math.max(1, ...ll.map(r => Number(r.vel_norm || 0)));
        const selL = Number(d.layer_idx || 0);
        for (let i = 0; i < n; i++) {
          const r = ll[i];
          const x = i * colW;
          if (i === selL) {
            ctx.fillStyle = "rgba(236,72,153,0.22)";
            ctx.fillRect(x, 0, colW, H);
          }
          const vh = (Number(r.vel_norm || 0) / maxVel) * (H - 52);
          ctx.fillStyle = i === selL ? "#f472b6" : "#3b82f6";
          ctx.fillRect(x + 2, H - 30 - vh, Math.max(3, colW - 4), vh);
          // Phi_4 dot overlay
          const py = H - 30 - Number(r.phi4 || 0) * (H - 52);
          ctx.fillStyle = "#facc15";
          ctx.fillRect(x + colW * 0.5 - 2, py - 2, 4, 4);
          if (i % 2 === 0 || i === selL || i === n - 1) {
            ctx.fillStyle = i === selL ? "#facc15" : "#94a3b8";
            ctx.font = "8.5px monospace";
            ctx.fillText(`L${i}`, x + 1, H - 16);
          }
          if (i === 0 || i === Math.floor(n / 2) || i === selL || i === n - 1) {
            ctx.fillStyle = "#e2e8f0"; ctx.font = "8.5px monospace";
            ctx.fillText(String(r.top_token || "").slice(0, 6), x + 1, 12 + (i % 2) * 11);
          }
        }
        ctx.fillStyle = "#94a3b8"; ctx.font = "9px monospace";
        ctx.fillText("Bars=Residual Velocity ||dh_l|| | Gold=Phi_4(p_l) | Click any column to switch layer", 6, H - 4);
      }
    }

    function startWeights3DLoop() {
      if (_wgtState.animRaf) return;
      const cv = document.getElementById("wgt-canvas-3d");
      if (cv && !cv._wgtBound) {
        cv._wgtBound = true;
        cv.addEventListener("mousedown", (e) => { _wgtState.dragging = true; _wgtState.lastX = e.clientX; _wgtState.lastY = e.clientY; });
        window.addEventListener("mouseup", () => { _wgtState.dragging = false; });
        window.addEventListener("mousemove", (e) => {
          if (!_wgtState.dragging) return;
          _wgtState.yaw += (e.clientX - _wgtState.lastX) * 0.01;
          _wgtState.pitch = Math.max(-1.1, Math.min(1.1, _wgtState.pitch + (e.clientY - _wgtState.lastY) * 0.01));
          _wgtState.lastX = e.clientX; _wgtState.lastY = e.clientY;
        });
      }
      const cvL = document.getElementById("wgt-canvas-lens");
      if (cvL && !cvL._wgtBound) {
        cvL._wgtBound = true;
        cvL.addEventListener("click", (e) => {
          const d = _wgtState.frame;
          if (!d || !(d.logit_lens || []).length) return;
          const rect = cvL.getBoundingClientRect();
          const idx = Math.max(0, Math.min(d.logit_lens.length - 1, Math.floor(((e.clientX - rect.left) / rect.width) * d.logit_lens.length)));
          const inp = document.getElementById("wgt-layer");
          if (inp) inp.value = String(idx);
          runWeightsProbe(false);
        });
      }
      const tick = () => {
        const w = document.getElementById("win-weights");
        if (!w || w.classList.contains("hidden")) { _wgtState.animRaf = null; return; }
        const orb = document.getElementById("wgt-orbit");
        if (orb && orb.checked && !_wgtState.dragging) _wgtState.yaw += 0.008;
        renderWeights3DManifold();
        _wgtState.animRaf = requestAnimationFrame(tick);
      };
      _wgtState.animRaf = requestAnimationFrame(tick);
    }

    window.runWeightsProbe = async (stepNext, overrideMode) => {
      if (!IS_HTTP || _wgtState.busy) return;
      _wgtState.busy = true;
      try {
      const prompt = (document.getElementById("wgt-prompt") || {}).value || "2+2=";
      const tensor = (document.getElementById("wgt-tensor") || {}).value || "q_proj";
      const layer = Number((document.getElementById("wgt-layer") || {}).value || 12);
      const tau = Number((document.getElementById("wgt-tau") || {}).value || 0.12);
      const causal = Boolean((document.getElementById("wgt-causal") || {}).checked);
      const mode = overrideMode || (stepNext ? "token_step" : "direct");
      const r = await fetch("/api/rome/weights/live", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode,
          prompt,
          layer_idx: layer,
          tensor_name: tensor,
          tau,
          step_next_token: Boolean(stepNext),
          prefix_token_ids: _wgtState.prefixIds,
          include_attention: true,
          include_causal_grad: causal,
        }),
      });
      if (!r.ok) return;
      const d = await r.json();
      if (!d.ok) return;
      _wgtState.frame = d;
      if (d.stream_step && Array.isArray(d.stream_step.prefix_token_ids)) {
        _wgtState.prefixIds = d.stream_step.prefix_token_ids;
      }
      const hp = document.getElementById("wgt-honesty-pill");
      const bn = document.getElementById("wgt-banner");
      if (d.mode === "agy_shadow") {
        if (hp) hp.textContent = "Hosted agy: gamma=0 | Witness :8080: peer_gamma=1";
        if (bn) bn.textContent = `AGY AUTO-SHADOW (action_only, 0 prose) | Hosted gamma_ID=0 vs Local :8080 ${d.model} peer_gamma_ID=1`;
      } else {
        if (hp) hp.textContent = `DIRECT LOCAL :8080 | gamma_ID=${d.gamma_id_weights}`;
        if (bn) bn.textContent = `DIRECT LOCAL PYTORCH :8080 (gamma_id_weights=1) | ${d.model} (${d.num_layers}L x ${d.num_heads}H) | Drag 3D to Orbit`;
      }
      const mp = document.getElementById("wgt-meta-pill");
      if (mp) mp.textContent = `${d.compute_ms}ms | A_tau=${d.distribution.a_tau} | Phi4=${d.distribution.phi4}`;
      const tape = document.getElementById("wgt-tape");
      if (tape) {
        const gen = (d.stream_step && d.stream_step.generated_text) ? d.stream_step.generated_text : "(click Step +1 Tok)";
        tape.textContent = `Token Tape [${_wgtState.prefixIds.length} tok]: ${gen}   | Next: '${d.distribution.top_token}' (${(d.distribution.top_prob * 100).toFixed(1)}%)`;
      }
      renderWeights2DPanels();
      renderWeights3DManifold();
      } finally {
        _wgtState.busy = false;
      }
    };

    window.toggleWeightsStream = () => {
      const btn = document.getElementById("wgt-stream-btn");
      if (_wgtState.streamTimer) {
        clearInterval(_wgtState.streamTimer);
        _wgtState.streamTimer = null;
        if (btn) { btn.textContent = "Play Live Stream"; btn.classList.remove("active"); }
        return;
      }
      if (btn) { btn.textContent = "Stop Live Stream"; btn.classList.add("active"); }
      runWeightsProbe(true);
      _wgtState.streamTimer = setInterval(() => {
        if (_wgtState.prefixIds.length >= 28) _wgtState.prefixIds = [];
        runWeightsProbe(true);
      }, 650);
    };

    window.toggleWeightsAgyShadow = () => {
      const btn = document.getElementById("wgt-agy-btn");
      if (_wgtState.agyTimer) {
        clearInterval(_wgtState.agyTimer);
        _wgtState.agyTimer = null;
        if (btn) { btn.textContent = "Auto-Follow agy"; btn.classList.remove("active"); }
        return;
      }
      if (btn) { btn.textContent = "Stop agy Shadow"; btn.classList.add("active"); }
      runWeightsProbe(false, "agy_shadow");
      _wgtState.agyTimer = setInterval(() => runWeightsProbe(false, "agy_shadow"), 2500);
    };

    window.switchWeightsModel = async () => {
      if (!IS_HTTP) return;
      const sel = document.getElementById("wgt-model-sel");
      const mp = document.getElementById("wgt-meta-pill");
      if (!sel) return;
      if (mp) mp.textContent = "Loading local PyTorch weights...";
      const r = await fetch("/api/rome/weights/select-model", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: sel.value }),
      });
      if (r.ok) {
        _wgtState.prefixIds = [];
        runWeightsProbe(false);
      }
    };

    window.loadWeightsSessionSpine = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/weights/session-spine");
      if (!r.ok) return;
      const s = await r.json();
      _wgtState.spine = s;
      const pill = document.getElementById("wgt-spine-pill");
      if (pill) pill.textContent = `Session ${s.conv_short} | ${s.total_steps} steps | gamma_ID=0 | Cache ${s.totals.cache_hit_pct}% | Think ${s.totals.think_share_pct}% vs Tool ${s.totals.tool_share_pct}%`;
      const sum = document.getElementById("wgt-spine-summary");
      if (sum) {
        sum.textContent = JSON.stringify({
          contract: s.contract,
          conv_id: s.conv_id,
          gamma_id_weights: s.gamma_id_weights,
          hidden_cot_text_exposed: s.hidden_cot_text_exposed,
          event_counts: s.event_counts,
          totals: s.totals,
          behavioral_profile: s.behavioral_profile,
          top_tools: s.top_tools,
        }, null, 2);
      }
      const errs = document.getElementById("wgt-spine-errors");
      if (errs) {
        errs.textContent = JSON.stringify({
          compactions_cliffs: s.compactions,
          context_curve: s.context_curve,
          recent_errors: s.recent_errors,
          host_silicon: s.host_silicon,
          receipt_sha384: s.receipt_sha384,
        }, null, 2);
      }
      // Draw 5-type timeline canvas
      const cv = document.getElementById("wgt-canvas-spine");
      const tl = s.timeline || [];
      if (cv && tl.length) {
        const ctx = cv.getContext("2d");
        const W = cv.width, H = cv.height;
        ctx.fillStyle = "#050811"; ctx.fillRect(0, 0, W, H);
        const bw = W / tl.length;
        const maxD = Math.max(5000, ...tl.map(x => Math.min(120000, Number(x.delta_ms || 0))));
        for (let i = 0; i < tl.length; i++) {
          const ev = tl[i];
          const x = i * bw;
          const dh = Math.max(4, (Math.min(120000, Number(ev.delta_ms || 0)) / maxD) * (H - 46));
          let col = "#64748b";
          if (ev.type === "PLANNER_RESPONSE") col = "#3b82f6";
          else if (ev.type === "GENERIC") col = ev.has_error ? "#ef4444" : "#10b981";
          else if (ev.type === "SYSTEM_MESSAGE") col = "#f59e0b";
          else if (ev.type === "CHECKPOINT") col = "#ec4899";
          else if (ev.type === "USER_INPUT") col = "#f8fafc";
          ctx.fillStyle = col;
          ctx.fillRect(x, H - 22 - dh, Math.max(1.5, bw - 0.3), dh);
          if (ev.type === "CHECKPOINT") {
            ctx.strokeStyle = "#ec4899"; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.moveTo(x, 12); ctx.lineTo(x, H - 22); ctx.stroke();
            ctx.fillStyle = "#f472b6"; ctx.font = "9px monospace";
            ctx.fillText("/compact", x + 3, 22);
          }
        }
        ctx.fillStyle = "#cbd5e1"; ctx.font = "10px monospace";
        ctx.fillText("Blue=PLANNER Think | Green=GENERIC Tool | Red=Tool Error | Amber=SYSTEM | Pink=/compact Cliff | White=USER", 8, H - 6);
      }
    };

    window.loadWeightsPt2Deck = async () => {
      if (!IS_HTTP) return;
      const prompt = (document.getElementById("wgt-prompt") || {}).value || "Explain why 2+2=4 in one sentence:";
      const tensor = (document.getElementById("wgt-tensor") || {}).value || "q_proj";
      const layer = Number((document.getElementById("wgt-layer") || {}).value || 12);
      const tau = Number((document.getElementById("wgt-tau") || {}).value || 0.12);
      const causal = Boolean((document.getElementById("wgt-causal") || {}).checked);
      const r = await fetch("/api/rome/weights/pt2-deck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, layer_idx: layer, tensor_name: tensor, tau, include_causal_grad: causal }),
      });
      if (!r.ok) return;
      const d = await r.json();
      const pill = document.getElementById("wgt-pt2-pill");
      if (pill) pill.textContent = `${d.slide_count} Compiled Appendix-F .PTS Slides | SHA-384 ${String(d.sha384 || "").slice(0, 12)}`;
      const grid = document.getElementById("wgt-pt2-grid");
      if (!grid) return;
      grid.innerHTML = "";
      (d.slides || []).forEach(sl => {
        const card = document.createElement("div");
        card.style.cssText = "border:1px solid #334155;background:#070c16;padding:10px;font-family:monospace;font-size:10.5px;display:flex;flex-direction:column;gap:5px;";
        const kpis = (sl.kpis || []).map(kv => `<span style="border:1px solid #1e293b;background:#0f172a;padding:2px 6px;color:#93c5fd;">${kv[0]}: <b style="color:#f8fafc;">${kv[1]}</b></span>`).join(" ");
        const buls = (sl.bullets || []).map(b => `<div style="color:#cbd5e1;">- ${b}</div>`).join("");
        card.innerHTML = `<div style="color:#f472b6;font-weight:bold;">${sl.slide_id} · ${sl.filename} (${sl.pts_bytes_len} B · ${sl.vdi_records} VDI recs)</div>`
          + `<div style="color:#f8fafc;font-weight:bold;font-size:11.5px;">${sl.title}</div>`
          + `<div style="color:#94a3b8;font-size:10px;">${sl.subtitle}</div>`
          + `<div style="display:flex;gap:4px;flex-wrap:wrap;">${kpis}</div>`
          + `<div>${buls}</div>`
          + `<div style="color:#64748b;font-size:9.5px;">SHA-384: ${sl.pts_sha384}</div>`;
        grid.appendChild(card);
      });
    };

    // --- R:\\ATARI_ST: Crawly Crypt 16-Manual C99 Atari ST Stack ---
    window.openAtariStDesk = (tab) => {
      openWin("win-atari-st");
      setAtariStTab(tab || "blitter");
      loadAtariStatus();
    };
    window.setAtariStTab = (tab) => {
      ["blitter", "gemdos", "xhdi", "progem", "codecs"].forEach(k => {
        const p = document.getElementById(`atari-pane-${k}`);
        const b = document.getElementById(`atari-tab-${k}`);
        if (p) p.style.display = (k === tab) ? "flex" : "none";
        if (b) b.classList.toggle("active", k === tab);
      });
      if (tab === "blitter") runAtariBlitter();
      if (tab === "gemdos") runAtariGemdos();
      if (tab === "xhdi") runAtariXhdiUnix();
      if (tab === "progem") loadAtariStatus();
      if (tab === "codecs") loadAtariCodecs();
    };
    window.loadAtariStatus = async () => {
      if (!IS_HTTP) return;
      const errEl = document.getElementById("atari-pg-err");
      const mxEl = document.getElementById("atari-pg-mx");
      const myEl = document.getElementById("atari-pg-my");
      const q = new URLSearchParams({
        tos_err: errEl ? errEl.value : "-33",
        mx: mxEl ? mxEl.value : "115",
        my: myEl ? myEl.value : "70"
      });
      const r = await fetch(`/api/rome/atari/status?${q.toString()}`);
      if (!r.ok) return;
      const d = await r.json();
      const pill = document.getElementById("atari-status-pill");
      if (pill) pill.textContent = `C99 Libs: ${d.all_available ? "4/4 OK" : "Partial"} · Errata: ${d.errata_count || 0}`;
      const pre = document.getElementById("atari-progem-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };
    window.runAtariBlitter = async () => {
      if (!IS_HTTP) return;
      const payload = {
        hop: Number(document.getElementById("atari-blt-hop")?.value || 3),
        op: Number(document.getElementById("atari-blt-op")?.value || 3),
        skew: Number(document.getElementById("atari-blt-skew")?.value || 4),
        fxsr: Boolean(document.getElementById("atari-blt-fxsr")?.checked),
        nfsr: Boolean(document.getElementById("atari-blt-nfsr")?.checked),
        hog: Boolean(document.getElementById("atari-blt-hog")?.checked)
      };
      const r = await fetch("/api/rome/atari/blitter", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!r.ok) return;
      const d = await r.json();
      const pre = document.getElementById("atari-blitter-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };
    window.runAtariGemdos = async () => {
      if (!IS_HTTP) return;
      const payload = {
        args: String(document.getElementById("atari-gd-args")?.value || "--tau=0.12 --verify crawlycrypt"),
        mwc_symbols: Boolean(document.getElementById("atari-gd-mwc")?.checked)
      };
      const r = await fetch("/api/rome/atari/gemdos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!r.ok) return;
      const d = await r.json();
      const pre = document.getElementById("atari-gemdos-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };
    window.runAtariXhdiUnix = async () => {
      if (!IS_HTTP) return;
      const payload = {
        unixmode: String(document.getElementById("atari-xu-env")?.value || "/._drC"),
        unix_path: String(document.getElementById("atari-xu-path")?.value || "foo.c.bak"),
        filename: String(document.getElementById("atari-xu-file")?.value || "MAIN.C")
      };
      const r = await fetch("/api/rome/atari/xhdi-unix", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!r.ok) return;
      const d = await r.json();
      const pre = document.getElementById("atari-xhdi-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };
    window.loadAtariCodecs = async () => {
      if (!IS_HTTP) return;
      const qVal = String(document.getElementById("atari-codecs-q")?.value || "blitter");
      const r = await fetch(`/api/rome/atari/codecs?q=${encodeURIComponent(qVal)}&limit=8`);
      if (!r.ok) return;
      const d = await r.json();
      const pre = document.getElementById("atari-codecs-out");
      if (pre) pre.textContent = JSON.stringify(d, null, 2);
    };

    // --- Menus ---
    document.querySelectorAll(".menu-item").forEach(item => {
      item.addEventListener("click", (e) => {
        e.stopPropagation();
        const wasOpen = item.classList.contains("open");
        document.querySelectorAll(".menu-item.open").forEach(m => m.classList.remove("open"));
        if (!wasOpen) item.classList.add("open");
      });
    });
    window.addEventListener("click", () => {
      document.querySelectorAll(".menu-item.open").forEach(m => m.classList.remove("open"));
    });

    // --- Nuclide Outer Shell Framing: ?embed=1, ?theme=obsidian|bone, loopback postMessage sync ---
    function isLoopbackOrigin(origin) {
      if (!origin || origin === "null") return false;
      try {
        const u = new URL(origin);
        if (u.protocol !== "http:" && u.protocol !== "https:") return false;
        const h = (u.hostname || "").toLowerCase();
        return h === "127.0.0.1" || h === "localhost" || h === "[::1]" || h === "::1";
      } catch (_e) {
        return false;
      }
    }
    function applyNuclideFrameTheme(themeName) {
      const root = document.documentElement;
      if (!root) return;
      const isBone = themeName === "bone";
      if (isBone) root.setAttribute("data-theme", "bone");
      else root.removeAttribute("data-theme");
      const btn = document.getElementById("nuclideFrameThemeBtn");
      if (btn) btn.textContent = isBone ? "Obsidian" : "Archival Bone";
    }
    window.toggleNuclideFrameTheme = () => {
      const root = document.documentElement;
      const cur = (root && root.getAttribute("data-theme") === "bone") ? "bone" : "obsidian";
      applyNuclideFrameTheme(cur === "bone" ? "obsidian" : "bone");
    };
    (() => {
      const root = document.documentElement;
      if (root && typeof URLSearchParams === "function") {
        const sp = new URLSearchParams(window.location.search || "");
        if (sp.get("embed") === "1") root.setAttribute("data-embed", "1");
        const qTheme = sp.get("theme");
        if (qTheme === "bone" || qTheme === "obsidian") applyNuclideFrameTheme(qTheme);
      }
      if (typeof window.addEventListener === "function") {
        window.addEventListener("message", (ev) => {
          if (!ev || !isLoopbackOrigin(ev.origin)) return;
          if (!ev.data || ev.data.type !== "zoe-theme-sync") return;
          if (ev.data.theme === "bone" || ev.data.theme === "obsidian") {
            applyNuclideFrameTheme(ev.data.theme);
          }
        });
      }
    })();

    // --- Era Switcher, Sovereign 7-DNA Themes, BeOS Tabs & [V] Hotkey ---
    const ERA_CYCLE = ["nuclide", "sovereign", "beos", "p31", "flora", "atari", "lumen", "gem5", "gem1", "gem2", "viewmax", "sm124"];
    const BEOS_TAB_ERAS = new Set(["nuclide", "sovereign", "beos", "p31", "flora", "atari", "lumen"]);
    let curEraIdx = 0;
    window.setEra = (era) => {
      const idx = ERA_CYCLE.indexOf(era);
      if (idx >= 0) curEraIdx = idx;
      document.body.className = "nuclide-framed era-" + era + (BEOS_TAB_ERAS.has(era) ? " beos-tabs" : "");
      const labels = {
        nuclide: "NUCLIDE |||", sovereign: "7-DNA SOVEREIGN", beos: "BeOS R5 GOLD", p31: "P31 GREEN x MAG",
        flora: "FLORA 650nm", atari: "ATARI EMERALD", lumen: "LUMEN PRISM",
        gem5: "GEM/5", gem1: "GEM/1.1", gem2: "GEM/2.0 2-UP", viewmax: "ViewMAX/2 3D", sm124: "ATARI SM124"
      };
      document.getElementById("era-pill").textContent = labels[era] || era;
      const st = document.getElementById("stage");
      if (era === "gem2") st.classList.add("dual-pane-mode");
      else st.classList.remove("dual-pane-mode");
      logAES(20, 0, [0, 0, 0, window.innerWidth, window.innerHeight]);
    };
    window.addEventListener("keydown", (e) => {
      if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA" || e.target.tagName === "SELECT")) return;
      if (e.key === "v" || e.key === "V") {
        curEraIdx = (curEraIdx + 1) % ERA_CYCLE.length;
        window.setEra(ERA_CYCLE[curEraIdx]);
      }
    });
    window.toggleDualPane = () => {
      document.getElementById("stage").classList.toggle("dual-pane-mode");
      logAES(20, 0, [0, 0, 0, window.innerWidth, window.innerHeight]);
    };

    // --- NeoDesk 4 Desktop Notes ---
    window.spawnNeoDeskNote = (text = "NeoDesk 4 Note:\\nWrite thoughts straight onto the GEM desktop!") => {
      noteCounter += 1;
      const note = document.createElement("div");
      note.className = "neodesk-note";
      note.style.left = (120 + (noteCounter % 5) * 35) + "px";
      note.style.top = (60 + (noteCounter % 4) * 30) + "px";
      note.style.zIndex = ++topZ;
      note.innerHTML = `<div class="note-hdr"><span>NeoDesk Note #${noteCounter}</span><span style="cursor:pointer" onclick="this.closest('.neodesk-note').remove()">[x]</span></div><textarea class="note-body"></textarea>`;
      note.querySelector("textarea").value = text;
      document.getElementById("stage").appendChild(note);
      makeDraggable(note, note.querySelector(".note-hdr"), false);
    };

    // --- Populate Sisters from Embedded Bundle ---
    const claraB = BUNDLE.sisters.clara;
    const dorothyB = BUNDLE.sisters.dorothy;
    const helenB = BUNDLE.sisters.helen;
    const elizaB = BUNDLE.sisters.eliza;

    // Clara init
    document.getElementById("clara-img").src = "data:image/png;base64," + claraB.png_b64;
    function renderClaraMetrics(m) {
      document.getElementById("clara-metrics").innerHTML = `
        <div class="metric"><strong>Goal:</strong> ${svEsc(m.goal_tag || m.step2_goal)}</div>
        <div class="metric"><strong>Selected:</strong> ${svEsc(m.selected || "ABSTAIN")}</div>
        <div class="metric"><strong>D_K:</strong> ${svEsc(m.brier_disagreement_DK)}</div>
        <div class="metric"><strong>C_K:</strong> ${svEsc(m.epistemic_coherence_CK)}</div>
        <div class="metric"><strong>M4^(1/4):</strong> ${svEsc(m.quartic_sharpness_M4_root)}</div>
        <div class="metric"><strong>Belief Upd:</strong> ${svEsc(m.belief_updated)}</div>`;
      document.getElementById("clara-hashes").textContent =
        `scene_hash=${(m.scene_hash || claraB.manifest.scene_hash).slice(0,16)}... | pixel!=mesh=${m.pixel_neq_mesh_verified ?? true}`;
    }
    renderClaraMetrics(claraB.manifest.super_equation_metrics);
    ["clara-agr","clara-s","clara-tau"].forEach(id => {
      const el = document.getElementById(id);
      el.addEventListener("input", () => { document.getElementById(id + "-val").textContent = el.value; });
    });
    window.setClaraView = (mode) => {
      const img = document.getElementById("clara-img"), ifr = document.getElementById("clara-iframe");
      document.getElementById("clara-tab-png").classList.toggle("active", mode === "png");
      document.getElementById("clara-tab-3d").classList.toggle("active", mode === "3d");
      if (mode === "3d") { if (!ifr.src) ifr.src = "clara/clara_world.html"; img.style.display="none"; ifr.style.display="block"; }
      else { img.style.display="block"; ifr.style.display="none"; }
    };
    window.runClaraStep = async () => {
      const payload = {
        agreement: parseFloat(document.getElementById("clara-agr").value),
        samples: parseInt(document.getElementById("clara-s").value, 10),
        tau: parseFloat(document.getElementById("clara-tau").value),
        ood_flagged: document.getElementById("clara-ood").checked,
        emergency_stop: document.getElementById("clara-estop").checked,
      };
      if (IS_HTTP) {
        try {
          const r = await fetch("/api/clara/super-step", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(payload) });
          if (r.ok) {
            const d = await r.json();
            document.getElementById("clara-img").src = "data:image/png;base64," + d.png_b64;
            setClaraView("png");
            renderClaraMetrics(d);
            logAES(53, 1, [2, d.belief_updated ? 1 : 0, d.accessible_volume, 0, 0]);
            return;
          }
        } catch (_) {}
      }
      // Pure offline JS fallback preserving exact epistemic gate logic
      const dk = +((1 - payload.agreement) * (1 - payload.agreement) * 0.14).toFixed(6);
      const suff = payload.samples >= 36;
      const goal = payload.ood_flagged ? "verify_ood" : (!suff ? "gather_evidence" : (dk > 0.05 ? "resolve_disagreement" : "decide_and_preserve"));
      const sel = payload.emergency_stop ? null : (goal === "decide_and_preserve" ? "zoe-clara-balanced-commit" : "clara-audit-peer");
      renderClaraMetrics({ goal_tag: goal, selected: sel, brier_disagreement_DK: dk, epistemic_coherence_CK: +(1 - dk * 4).toFixed(4), quartic_sharpness_M4_root: +(0.52 + 0.25 * payload.agreement).toFixed(4), belief_updated: suff && !payload.ood_flagged });
      logAES(53, 1, [2, suff ? 1 : 0, 0, 0, 0]);
    };

    // Dorothy init
    window.setDorothyDisplay = (mode) => {
      ["color","st","3d"].forEach(k => document.getElementById("dor-btn-" + k).classList.remove("active"));
      const img = document.getElementById("dorothy-img"), ifr = document.getElementById("dorothy-iframe");
      const m = dorothyB.manifest;
      let fbHash = m.framebuffer_hash, drv = "GSX Primary Color RAS (320x240)";
      if (mode === "st_high") {
        document.getElementById("dor-btn-st").classList.add("active");
        img.src = "data:image/png;base64," + dorothyB.secondary_png_b64;
        img.style.display = "block"; ifr.style.display = "none";
        fbHash = m.secondary_preview.framebuffer_hash;
        drv = "GSX Secondary: Atari ST-High SM124 (640x400x2 Mono)";
      } else if (mode === "3d") {
        document.getElementById("dor-btn-3d").classList.add("active");
        if (!ifr.src) ifr.src = "dorothy/dorothy_world.html";
        img.style.display = "none"; ifr.style.display = "block";
        drv = "Interactive Offline WebGL/Canvas2D RAS";
      } else {
        document.getElementById("dor-btn-color").classList.add("active");
        img.src = "data:image/png;base64," + dorothyB.png_b64;
        img.style.display = "block"; ifr.style.display = "none";
      }
      document.getElementById("dorothy-details").innerHTML = `
        <strong>${svEsc(drv)}</strong>
        <div class="metric-grid" style="margin-top:6px;">
          <div class="metric"><strong>M4^(1/4):</strong> ${svEsc(m.neuro_metrics.quartic_sharpness_M4_root)}</div>
          <div class="metric"><strong>A_0.05:</strong> ${svEsc(m.neuro_metrics.accessible_volume_tau05)}</div>
          <div class="metric"><strong>.GEM:</strong> v${svEsc(m.artifacts.gem_metafile.version)} (${svEsc(m.artifacts.gem_metafile.coords)})</div>
          <div class="metric"><strong>MFDB:</strong> ${svEsc(m.artifacts.img_bitmap.mfdb.fd_w)}x${svEsc(m.artifacts.img_bitmap.mfdb.fd_h)}x${svEsc(m.artifacts.img_bitmap.mfdb.fd_nplanes)}p</div>
        </div>
        <div style="margin-top:6px;font-size:10px;line-height:1.4;">
          <strong>Shared Authoritative scene_hash:</strong><br/><code>${svEsc(m.scene_hash.slice(0,28))}...</code><br/>
          <strong>Current Derived framebuffer_hash:</strong><br/><code>${svEsc(fbHash.slice(0,28))}...</code><br/>
          <strong>CCFv3 PIR-&gt;RAS det:</strong> +1.0 &middot; <strong>clinical_diagnostic_claim:</strong> False
        </div>`;
      logAES(20, 2, [2, mode === "st_high" ? 640 : 320, mode === "st_high" ? 400 : 240, 0, 0]);
    };
    setDorothyDisplay("color");

    // Helen init + Live DR-Logo + WebAudio MIDI/MOD Swing
    document.getElementById("helen-img").src = "data:image/png;base64," + helenB.png_b64;
    window.setHelenView = (mode) => {
      ["png","logo","3d"].forEach(k => document.getElementById("hel-btn-" + k).classList.remove("active"));
      document.getElementById("hel-btn-" + mode).classList.add("active");
      document.getElementById("helen-img").style.display = mode === "png" ? "block" : "none";
      document.getElementById("helen-logo-canvas").style.display = mode === "logo" ? "block" : "none";
      const ifr = document.getElementById("helen-iframe");
      if (mode === "3d" && !ifr.src) ifr.src = "helen/helen_world.html";
      ifr.style.display = mode === "3d" ? "block" : "none";
    };
    window.presetHelenLogo = (kind) => {
      const box = document.getElementById("helen-logo-code");
      if (kind === "ellipses") box.value = "HOME COLOR 5\\nELLIPSE 130 30 COLOR 7 ELLIPSE 115 48\\nCOLOR 3 ELLIPSE 95 66 COLOR 6 ELLIPSE 75 84\\nCOLOR 2 ELLIPSE 50 102";
      else box.value = "HOME COLOR 6\\nREPEAT 36 [FD 82 RT 170 COLOR 5 FD 28 RT 15]";
      runHelenLogo();
    };
    function drawDrLogoResult(res) {
      setHelenView("logo");
      const cv = document.getElementById("helen-logo-canvas");
      const ctx = cv.getContext("2d");
      ctx.fillStyle = "#0a0e2a";
      ctx.fillRect(0, 0, cv.width, cv.height);
      res.ellipses.forEach(e => {
        ctx.strokeStyle = GEM_PAL_STD[e.color % 16];
        ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.ellipse(e.cx, e.cy, e.rx, e.ry, e.rot || 0, 0, Math.PI * 2); ctx.stroke();
      });
      res.segments.forEach(s => {
        ctx.strokeStyle = GEM_PAL_STD[s.color % 16];
        ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(s.x0, s.y0); ctx.lineTo(s.x1, s.y1); ctx.stroke();
      });
      document.getElementById("helen-vdi-out").textContent = res.vdi_opcodes.join("\\n");
    }
    window.runHelenLogo = async () => {
      const code = document.getElementById("helen-logo-code").value;
      if (IS_HTTP) {
        try {
          const r = await fetch("/api/helen/dr-logo", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ code }) });
          if (r.ok) { drawDrLogoResult(await r.json()); return; }
        } catch (_) {}
      }
      // Offline JS DR-Logo fallback
      const toks = code.replace(/\\[/g, " [ ").replace(/\\]/g, " ] ").trim().split(/\\s+/);
      let x = 160, y = 120, h = 0, col = 5, penDown = true, ops = 0;
      const segs = [], ells = [], vdi = ["v_opnwk (offline GSX DR-Logo)"];
      const exec = (arr) => {
        for (let i = 0; i < arr.length && ops < 600; ) {
          const c = arr[i++].toUpperCase();
          if ((c === "FD" || c === "FORWARD" || c === "BK" || c === "BACK") && i < arr.length) {
            const d = parseFloat(arr[i++]) * (c === "BK" || c === "BACK" ? -1 : 1);
            const nx = x + d * Math.cos(h * Math.PI / 180), ny = y + d * Math.sin(h * Math.PI / 180);
            if (penDown) segs.push({x0:x,y0:y,x1:nx,y1:ny,color:col});
            x=nx; y=ny; ops++;
          } else if ((c === "RT" || c === "RIGHT" || c === "LT" || c === "LEFT") && i < arr.length) {
            h = (h + parseFloat(arr[i++]) * (c === "LT" || c === "LEFT" ? -1 : 1)) % 360; ops++;
          } else if (c === "PU" || c === "PENUP") { penDown = false; }
          else if (c === "PD" || c === "PENDOWN") { penDown = true; }
          else if (c === "HOME") { x=160; y=120; h=0; }
          else if (c === "COLOR" && i < arr.length) { col = parseInt(arr[i++],10) & 15; }
          else if (c === "ELLIPSE" && i + 1 < arr.length) {
            ells.push({cx:x,cy:y,rx:parseFloat(arr[i++]),ry:parseFloat(arr[i++]),rot:h * Math.PI / 180,color:col}); ops++;
          } else if (c === "REPEAT" && i + 1 < arr.length) {
            const cnt = Math.min(120, parseInt(arr[i++],10));
            if (arr[i] === "[") {
              let dep = 1, j = i + 1;
              while (j < arr.length && dep > 0) { if (arr[j]==="[") dep++; else if (arr[j]==="]") dep--; j++; }
              const body = arr.slice(i + 1, j - 1); i = j;
              for (let r = 0; r < cnt; r++) {
                exec(body.map(t => t.toUpperCase() === "REPCOUNT" ? String(r + 1) : t));
              }
            }
          }
        }
      };
      exec(toks);
      vdi.push(`Rendered ${segs.length} v_pline + ${ells.length} v_ellipse(11/5)`);
      drawDrLogoResult({ segments: segs, ellipses: ells, vdi_opcodes: vdi });
    };

    // WebAudio v_sound (5/61) & MIDI/MOD Swing Synthesizer
    let audioCtx = null;
    function getAudio() {
      if (!audioCtx && (window.AudioContext || window.webkitAudioContext)) {
        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      }
      return audioCtx;
    }
    window.playVSound = (freqs) => {
      const ctx = getAudio();
      if (!ctx) return;
      const now = ctx.currentTime;
      freqs.forEach((f, idx) => {
        const osc = ctx.createOscillator(), gain = ctx.createGain();
        osc.type = "triangle"; osc.frequency.value = f;
        gain.gain.setValueAtTime(0.08, now + idx * 0.11);
        gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.11 + 0.22);
        osc.connect(gain); gain.connect(ctx.destination);
        osc.start(now + idx * 0.11); osc.stop(now + idx * 0.11 + 0.24);
      });
    };
    window.playHelenMidiSwing = () => {
      const ticks = helenB.manifest.geometry_metrics.midi_mod_swing_onsets;
      const ctx = getAudio();
      if (!ctx) return;
      const now = ctx.currentTime;
      const scale = [261.6, 329.6, 392.0, 493.9, 523.3, 392.0, 329.6, 293.7];
      ticks.slice(0, 8).forEach((t, i) => {
        const osc = ctx.createOscillator(), g = ctx.createGain();
        osc.type = "square"; osc.frequency.value = scale[i % scale.length];
        g.gain.setValueAtTime(0.05, now + t * 0.55);
        g.gain.exponentialRampToValueAtTime(0.001, now + t * 0.55 + 0.12);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(now + t * 0.55); osc.stop(now + t * 0.55 + 0.13);
      });
    };

    // Eliza init
    window.setElizaView = (mode) => {
      ["braun","sm124","3d"].forEach(k => document.getElementById("eli-btn-" + k).classList.remove("active"));
      document.getElementById("eli-btn-" + mode).classList.add("active");
      const img = document.getElementById("eliza-img"), ifr = document.getElementById("eliza-iframe");
      if (mode === "3d") { if (!ifr.src) ifr.src = "eliza/eliza_world.html"; img.style.display="none"; ifr.style.display="block"; }
      else {
        img.src = "data:image/png;base64," + (mode === "sm124" ? elizaB.secondary_png_b64 : elizaB.png_b64);
        img.style.display="block"; ifr.style.display="none";
      }
    };
    setElizaView("braun");
    window.sendEliza = async () => {
      const inp = document.getElementById("eliza-input");
      const q = inp.value.trim();
      if (!q) return;
      inp.value = "";
      const log = document.getElementById("eliza-log");
      const u = document.createElement("div"); u.className = "u"; u.textContent = "> " + q; log.appendChild(u);
      let ans = null;
      if (IS_HTTP) {
        try {
          const r = await fetch("/api/eliza/ask", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ prompt: q }) });
          if (r.ok) ans = await r.json();
        } catch (_) {}
      }
      if (!ans) {
        ans = { reply: `Eliza.ACC (offline Gear 1, 0 weights): Noted "${q.slice(0,70)}". Keeping measurement != evidence != action.`, v_sound_hz: [262, 330, 523] };
      }
      const e = document.createElement("div"); e.className = "e"; e.textContent = ans.reply; log.appendChild(e);
      log.scrollTop = log.scrollHeight;
      logAES(100, 7, [-1, q.length, 0, 0, 1]);
      logAES(101, 2, [0, 0, 0, 0, 0]);
    };

    // --- Live Binary .GEM / 1990 PT 2.0 .PTS Metafile & .IMG Player (OUTPUT.APP) ---
    let PT2_DECK_CACHE = null;
    window.drawVdiMetafile = (dec, palSeed) => {
      const cv = document.getElementById("gem-player-canvas");
      const ctx = cv.getContext("2d");
      const W = cv.width, H = cv.height;
      ctx.fillStyle = "#0b1220";
      ctx.fillRect(0, 0, W, H);
      const pal = (palSeed || GEM_PAL_STD).slice();
      let strokeCol = "#00ffff", fillCol = "#ffc300", textCol = "#ffffff", fillStyle = 1, fontPt = 12;
      const isNDC = dec.coords_code === 0;
      const bb = Array.isArray(dec.bbox) && dec.bbox.length === 4 ? dec.bbox : null;
      const isSignedPT2 = !isNDC && bb && (bb[0] < 0 || bb[1] < 0 || (bb[2] - bb[0]) > W * 1.1);
      const mapPt = ([px, py]) => {
        if (isNDC) return [(px / 32767) * (W - 1), (1 - py / 32767) * (H - 1)];
        if (isSignedPT2) {
          const bw = Math.max(1, bb[2] - bb[0]);
          const bh = Math.max(1, bb[3] - bb[1]);
          return [((px - bb[0]) / bw) * W, ((py - bb[1]) / bh) * H];
        }
        const scaleX = bb && bb[2] > W ? W / Math.max(1, bb[2]) : 1;
        const scaleY = bb && bb[3] > H ? H / Math.max(1, bb[3]) : 1;
        return [px * scaleX, py * scaleY];
      };
      const yScale = isSignedPT2 ? H / Math.max(1, bb[3] - bb[1]) : 1;

      (dec.records || []).forEach(r => {
        const ints = r.ints || [];
        const pts = r.pts || [];
        if (r.cmd === 14 && ints.length >= 4) {
          const [idx, rr, gg, bbv] = ints;
          if (idx >= 0 && idx < 16) pal[idx] = `rgb(${Math.round(rr*255/1000)},${Math.round(gg*255/1000)},${Math.round(bbv*255/1000)})`;
        } else if (r.cmd === 138 && ints.length >= 3) {
          const rgbStr = `rgb(${Math.round(Math.max(0,Math.min(1000,ints[0]))*255/1000)},${Math.round(Math.max(0,Math.min(1000,ints[1]))*255/1000)},${Math.round(Math.max(0,Math.min(1000,ints[2]))*255/1000)})`;
          if (r.sub === 1) fillCol = rgbStr;
          else strokeCol = rgbStr;
        } else if (r.cmd === 17 && ints.length >= 1) {
          strokeCol = pal[ints[0] & 15] || strokeCol;
        } else if (r.cmd === 22 && ints.length >= 1) {
          textCol = pal[ints[0] & 15] || textCol;
        } else if (r.cmd === 25 && ints.length >= 1) {
          fillCol = pal[ints[0] & 15] || fillCol;
        } else if (r.cmd === 23 && ints.length >= 1) {
          fillStyle = ints[0];
        } else if (r.cmd === 107 && ints.length >= 1) {
          fontPt = Math.max(7, Math.min(48, Math.abs(ints[0])));
        } else if (r.cmd === 11 && r.sub === 1 && pts.length >= 2) {
          const [x0, y0] = mapPt(pts[0]), [x1, y1] = mapPt(pts[1]);
          const rx = Math.min(x0, x1), ry = Math.min(y0, y1);
          const rw = Math.abs(x1 - x0), rh = Math.abs(y1 - y0);
          if (fillStyle !== 0) {
            ctx.fillStyle = fillCol;
            ctx.fillRect(rx, ry, rw, rh);
          }
        } else if (r.cmd === 9 && pts.length >= 3) {
          ctx.beginPath();
          pts.forEach((p, idx) => { const [x,y] = mapPt(p); if (idx===0) ctx.moveTo(x,y); else ctx.lineTo(x,y); });
          ctx.closePath();
          ctx.fillStyle = fillCol; ctx.fill();
          ctx.strokeStyle = "#000"; ctx.lineWidth = 0.5; ctx.stroke();
        } else if (r.cmd === 6 && pts.length >= 2) {
          ctx.beginPath();
          pts.forEach((p, idx) => { const [x,y] = mapPt(p); if (idx===0) ctx.moveTo(x,y); else ctx.lineTo(x,y); });
          ctx.strokeStyle = strokeCol; ctx.lineWidth = 1.4; ctx.stroke();
        } else if (r.cmd === 7 && pts.length >= 1) {
          ctx.fillStyle = "#ffc300";
          pts.forEach(p => { const [x,y] = mapPt(p); ctx.fillRect(x-2, y-2, 4, 4); });
        } else if (r.cmd === 11 && r.sub === 5 && pts.length >= 2) {
          const [cx, cy] = mapPt(pts[0]);
          const rx = isNDC ? (pts[1][0]/32767)*W : pts[1][0];
          const ry = isNDC ? (pts[1][1]/32767)*H : pts[1][1];
          ctx.beginPath(); ctx.ellipse(cx, cy, Math.abs(rx), Math.abs(ry), 0, 0, Math.PI*2);
          ctx.strokeStyle = strokeCol; ctx.lineWidth = 1.2; ctx.stroke();
        } else if (r.cmd === 11 && r.sub === 4 && pts.length >= 3) {
          const [cx, cy] = mapPt(pts[0]);
          const rad = Math.abs(pts[2][0]);
          ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI*2);
          ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.5; ctx.stroke();
        } else if (r.cmd === 11 && r.sub === 8 && pts.length >= 2) {
          const [x0, y0] = mapPt(pts[0]), [x1, y1] = mapPt(pts[1]);
          ctx.strokeStyle = "#ffc300"; ctx.lineWidth = 2; ctx.strokeRect(x0, y0, x1-x0, y1-y0);
        } else if ((r.cmd === 8 || (r.cmd === 5 && r.sub === 12) || (r.cmd === 11 && r.sub === 10)) && r.text) {
          const [tx, ty] = pts.length ? mapPt(pts[0]) : [8, 22];
          const px = isSignedPT2 ? Math.max(7, Math.min(18, Math.round(fontPt * 0.56))) : Math.max(8, Math.min(15, Math.round(fontPt * 0.65)));
          ctx.fillStyle = (r.cmd === 11 && r.sub === 10) ? textCol : (textCol || "#86efac");
          ctx.font = `bold ${px}px monospace`;
          ctx.fillText(r.text, Math.max(4, tx), Math.max(px + 2, ty));
        } else if (r.cmd === 5 && r.sub === 23 && r.text) {
          ctx.fillStyle = "#ffc300"; ctx.font = "11px monospace"; ctx.fillText("v_bit_image(5/23) -> " + r.text, 12, 54);
        }
      });
    };

    window.renderSelectedPt2Slide = async () => {
      const src = document.getElementById("output-sister").value;
      if (!src.startsWith("pt2:") || !IS_HTTP) return;
      const deckId = src.slice(4);
      const slideSel = document.getElementById("output-pt2-slide");
      const fname = slideSel.value;
      if (!fname) return;
      try {
        const r = await fetch(`/api/rome/pt2/slide?deck=${encodeURIComponent(deckId)}&file=${encodeURIComponent(fname)}`);
        if (!r.ok) return;
        const dec = await r.json();
        window.drawVdiMetafile(dec, GEM_PAL_STD);
        document.getElementById("gem-stats").textContent =
          `PT 2.0 ${deckId}/${dec.filename} · VDI v${dec.summary.version} (${dec.summary.coords}) · ${dec.summary.record_count} recs · ${dec.summary.byte_size} B · sha256=${dec.summary.sha256.slice(0,12)}...`;
        document.getElementById("img-decoded-preview").style.display = "none";
        const pre = document.getElementById("pt2-text-preview");
        pre.style.display = "block";
        const texts = (dec.records || []).filter(x => x.text).map(x => x.text);
        pre.textContent = texts.length ? texts.join("\\n") : "(Vector geometry plate - zero text records)";
        document.getElementById("img-stats").textContent = `Extracted ${texts.length} authentic VDI text records (cmd 11/10 v_justified & cmd 8 v_gtext).`;
      } catch (_) {}
    };

    window.stepPt2Slide = (delta) => {
      const sel = document.getElementById("output-pt2-slide");
      if (!sel || !sel.options.length) return;
      const nxt = (sel.selectedIndex + delta + sel.options.length) % sel.options.length;
      sel.selectedIndex = nxt;
      window.renderSelectedPt2Slide();
    };

    window.openPt2InOutput = async (deckId, filename) => {
      openWin("win-output");
      const srcSel = document.getElementById("output-sister");
      srcSel.value = `pt2:${deckId}`;
      await window.renderGemOutput(filename);
    };

    window.renderGemOutput = async (preferredSlide = "") => {
      const slug = document.getElementById("output-sister").value;
      const slideSel = document.getElementById("output-pt2-slide");
      const prevBtn = document.getElementById("output-pt2-prev");
      const nextBtn = document.getElementById("output-pt2-next");
      if (slug.startsWith("pt2:")) {
        const deckId = slug.slice(4);
        slideSel.style.display = "inline-block";
        prevBtn.style.display = "inline-block";
        nextBtn.style.display = "inline-block";
        if (IS_HTTP) {
          try {
            if (!PT2_DECK_CACHE) {
              const dr = await fetch("/api/rome/pt2/decks");
              if (dr.ok) PT2_DECK_CACHE = await dr.json();
            }
            let items = [];
            if (deckId === "cern_plates") {
              items = (PT2_DECK_CACHE.cern_plates || []).map(p => ({ filename: p.filename, label: `${p.filename} - ${p.title_hint}` }));
            } else {
              const dk = (PT2_DECK_CACHE.decks || []).find(d => d.deck_id === deckId);
              items = dk ? (dk.slides || []).map(s => ({ filename: s.filename, label: `${String(s.index).padStart(2,'0')}: ${s.title_hint}` })) : [];
            }
            slideSel.innerHTML = items.map(it => `<option value="${svEsc(it.filename)}">${svEsc(it.label)}</option>`).join("");
            if (preferredSlide) slideSel.value = preferredSlide;
            await window.renderSelectedPt2Slide();
          } catch (_) {}
        }
        return;
      }
      slideSel.style.display = "none";
      prevBtn.style.display = "none";
      nextBtn.style.display = "none";
      document.getElementById("pt2-text-preview").style.display = "none";
      document.getElementById("img-decoded-preview").style.display = "block";
      const sb = BUNDLE.sisters[slug];
      if (!sb) return;
      const dec = sb.gem_decoded;
      window.drawVdiMetafile(dec, slug === "clara" ? GEM_PAL_5 : GEM_PAL_STD);
      document.getElementById("gem-stats").textContent =
        `Decoded .GEM v${dec.summary.version} (${dec.summary.coords}) · ${dec.summary.record_count} VDI records · ${dec.summary.byte_size} B · sha256=${dec.summary.sha256.slice(0,12)}...`;
      document.getElementById("img-decoded-preview").src = "data:image/png;base64," + sb.img_decoded_png_b64;
      const im = sb.img_decoded_meta;
      document.getElementById("img-stats").textContent =
        `Decoded .IMG ${im.dimensions[0]}x${im.dimensions[1]} (${im.planes}-plane) · ${im.byte_size} B · RLE=${im.compression_stats.rle_records}, PAT=${im.compression_stats.pattern_records}, LIT=${im.compression_stats.literal_records}, VREP=${im.compression_stats.repeat_row_records}`;
    };

    // --- Calculator.ACC & Clock.ACC ---
    let calcExpr = "";
    window.calcKey = (k) => {
      const d = document.getElementById("calc-disp");
      if (k === "C") { calcExpr = ""; d.textContent = "0"; return; }
      if (k === "=") {
        if (/^[0-9.+\\-*/ ]+$/.test(calcExpr)) {
          try {
            const val = Function('"use strict";return (' + calcExpr + ')')();
            if (typeof val !== "number" || !Number.isFinite(val)) throw new Error("non-finite");
            calcExpr = String(val);
            d.textContent = calcExpr;
          }
          catch (_) { calcExpr = ""; d.textContent = "ERR"; }
        }
        return;
      }
      calcExpr += k;
      d.textContent = calcExpr;
    };
    function tickClock() {
      const now = new Date();
      const t = now.toTimeString().slice(0, 8);
      document.getElementById("top-clock").textContent = t;
      document.getElementById("acc-clock-time").textContent = t;
      document.getElementById("acc-clock-date").textContent = now.toDateString();
    }
    tickClock();
    setInterval(tickClock, 1000);

    // Check live Python backend availability
    if (IS_HTTP) {
      fetch("/api/health").then(r => r.ok ? r.json() : null).then(d => {
        document.getElementById("backend-status").textContent = d ? "Live Python Engine (127.0.0.1)" : "Standalone Offline GEM";
      }).catch(() => { document.getElementById("backend-status").textContent = "Standalone Offline GEM"; });
    } else {
      document.getElementById("backend-status").textContent = "Standalone Offline (file://)";
    }

    // --- 10-Wing Roman Empire Fusion & Google Pixel 7 Sovereign Phone OS Handlers ---
    const ROME = BUNDLE.rome || {};
    let curHeadlampPod = "stowers-gfp";
    let curPixelPreset = "pixel7";

    window.loadFreeGem = async () => {
      let data = ROME.freegem;
      if (IS_HTTP) {
        try { const r = await fetch("/api/rome/freegem"); if (r.ok) data = await r.json(); } catch (_) {}
      }
      if (!data) return;
      document.getElementById("freegem-info").textContent =
        `${data.count} GPL archives · ${data.total_rscs} .RSC binaries · ${data.total_sources} C/H/ASM sources`;
      const fgList = document.getElementById("freegem-list");
      if (fgList && !fgList.dataset.wired) {
        fgList.dataset.wired = "1";
        fgList.addEventListener("click", (ev) => {
          const btn = ev.target && ev.target.closest("button[data-arch]");
          if (btn) inspectFreeGem(btn.dataset.arch, btn.dataset.src || "");
        });
      }
      fgList.innerHTML = data.archives.map(a =>
        `<div style="padding:3px 2px;border-bottom:1px dotted #888;display:flex;justify-content:space-between;gap:4px;">
           <span><strong>${svEsc(a.name)}</strong> (${svEsc(a.size_kb)} KB)</span>
           <span>${a.rscs.length ? `<button class="gem-btn" data-arch="${svEsc(a.name)}" data-src="">.RSC(${svEsc(a.rscs.length)})</button>` : ""}
           ${a.sources.length ? `<button class="gem-btn" data-arch="${svEsc(a.name)}" data-src="${svEsc(a.sources[0])}">SRC</button>` : ""}</span>
         </div>`
      ).join("");
      logAES(40, 5, [5, data.count, data.total_rscs, 0, 0]);
    };
    window.inspectFreeGem = async (arch, srcFile) => {
      if (!IS_HTTP) { document.getElementById("freegem-detail").textContent = "Run local HTTP server (:8774) for live archive extraction."; return; }
      const r = await fetch(`/api/rome/freegem/inspect?archive=${encodeURIComponent(arch)}&src=${encodeURIComponent(srcFile || "")}`);
      const d = await r.json();
      if (d.kind === "source") {
        document.getElementById("freegem-detail-hdr").textContent = "GPL Source :: " + d.title;
        document.getElementById("freegem-detail").textContent = (d.lines || []).join("\\n");
      } else {
        document.getElementById("freegem-detail-hdr").textContent = ".RSC Disassembly :: " + arch;
        document.getElementById("freegem-detail").textContent = JSON.stringify(d.report || d, null, 2);
      }
      logAES(53, 5, [5, srcFile ? 2 : 1, 0, 0, 0]);
    };

    window.loadZoeverse = async (realmKey = "stem") => {
      let d = ROME.zoeverse;
      if (IS_HTTP) {
        try { const r = await fetch(`/api/rome/zoeverse?realm=${encodeURIComponent(realmKey)}`); if (r.ok) d = await r.json(); } catch (_) {}
      }
      if (!d) return;
      document.getElementById("zoeverse-realm-btns").innerHTML = d.realms.map(rl => {
        const rk = safeSlug(rl.key, "stem");
        return `<button class="gem-btn ${rl.key === d.current_realm.key ? "active" : ""}" onclick="loadZoeverse('${rk}')">${svEsc(rl.compass)}: ${svEsc(rl.key)}</button>`;
      }).join("");
      const cr = d.current_realm;
      document.getElementById("zoeverse-realm-card").innerHTML = `
        <strong>${svEsc(cr.name)}</strong> (${svEsc(cr.compass)})<br/>
        <div style="margin:4px 0;">${svEsc(cr.description)}</div>
        <div class="metric-grid">
          <div class="metric"><strong>Sister:</strong> ${svEsc(cr.sister)}</div>
          <div class="metric"><strong>Theme:</strong> ${svEsc(cr.theme)}</div>
          <div class="metric"><strong>Relic:</strong> ${svEsc(cr.relic)}</div>
          <div class="metric"><strong>Seal:</strong> ${svEsc(d.seal)}</div>
        </div>
        <div style="margin-top:6px;font-style:italic;">"${svEsc(cr.lore_quote)}"</div>`;
      document.getElementById("zoeverse-sisters").innerHTML = d.sisters.map(s =>
        `<div style="padding:2px 0;border-bottom:1px dotted #888;"><span style="color:${safeHex(s.accent_hex)};font-weight:bold;">${svEsc(s.name)} ${svEsc(s.face)}</span> [${svEsc(s.signet)}] - ${svEsc(s.role)}</div>`
      ).join("");
      logAES(53, 6, [6, 9, 0, 0, 0]);
    };
    window.runRomeCouncil = async () => {
      const q = document.getElementById("council-prompt").value.trim() || "Design a 2.5W open headlamp";
      if (!IS_HTTP) { document.getElementById("council-out").textContent = "Start local server (:8774) for live 3-Sister Council."; return; }
      const r = await fetch(`/api/rome/zoeverse?realm=stem&prompt=${encodeURIComponent(q)}`);
      const d = await r.json();
      document.getElementById("council-out").textContent = JSON.stringify(d.council || {}, null, 2);
      logAES(100, 6, [6, 3, 0, 0, 0]);
    };

    window.loadBraille = async (tpl = "flower", sisterImg = "") => {
      let d = ROME.braille;
      if (IS_HTTP) {
        try {
          const r = await fetch(`/api/rome/braille?template=${encodeURIComponent(tpl)}&sister=${encodeURIComponent(sisterImg)}`);
          if (r.ok) d = await r.json();
        } catch (_) {}
      }
      if (!d) return;
      document.getElementById("braille-info").textContent = d.title + " · 0 cloud tokens · HFBC";
      document.getElementById("braille-canvas").textContent = (d.lines || []).join("\\n");
      logAES(20, 7, [7, (d.lines || []).length, 0, 0, 0]);
    };

    window.loadDrawer = async () => {
      let d = ROME.drawer;
      if (IS_HTTP) {
        try { const r = await fetch("/api/rome/drawer"); if (r.ok) d = await r.json(); } catch (_) {}
      }
      if (!d) return;
      document.getElementById("drawer-info").textContent =
        `${d.steward} · ${d.count} notes · sha256=${(d.sha256 || "").slice(0, 16)}...`;
      document.getElementById("drawer-notes").innerHTML = (d.notes || []).slice().reverse().map(n =>
        `<div style="padding:4px 0;border-bottom:1px dotted #888;"><strong>[#${svEsc(n.boot == null ? 1 : n.boot)} ${svEsc(n.author || "Nick")}]</strong> ${svEsc(n.text || "")}</div>`
      ).join("") || "<div>No sealed notes yet: type above to seal your first cross-world note!</div>";
    };
    window.addDrawerNote = async () => {
      const inp = document.getElementById("drawer-input");
      const text = inp.value.trim();
      if (!text || !IS_HTTP) return;
      const r = await fetch("/api/rome/drawer", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ text }) });
      if (r.ok) { inp.value = ""; loadDrawer(); logAES(101, 8, [8, text.length, 0, 0, 0]); }
    };

    window.loadHeadlamp = async (podKey, bright) => {
      if (podKey) curHeadlampPod = podKey;
      const bVal = bright ?? parseInt(document.getElementById("hl-bright").value, 10);
      document.getElementById("hl-bright-val").textContent = bVal + "%";
      let d = ROME.headlamp;
      if (IS_HTTP) {
        try { const r = await fetch(`/api/rome/headlamp?pod=${encodeURIComponent(curHeadlampPod)}&bright=${bVal}`); if (r.ok) d = await r.json(); } catch (_) {}
      }
      if (!d) return;
      const p = d.active_pod;
      document.getElementById("headlamp-card").innerHTML = `
        <strong>${svEsc(p.name)}</strong>
        <div class="metric-grid" style="margin:6px 0;">
          <div class="metric"><strong>Spectral Band:</strong> ${svEsc(p.wavelengths)}</div>
          <div class="metric"><strong>Power:</strong> ${svEsc(d.estimated_watts)} W / ${svEsc(d.budget_watts)} W (${d.within_envelope ? "SAFE" : "OVER"})</div>
          <div class="metric"><strong>360° Ring:</strong> ${svEsc(p.ring_color)}</div>
          <div class="metric"><strong>Drive:</strong> ${svEsc(d.brightness_pct)}%</div>
        </div>
        <div class="panel" style="margin-top:6px;"><strong>Constitutional Honesty Cue:</strong> ${svEsc(p.honesty_cue)}<br/><strong>Use Case:</strong> ${svEsc(p.use_case)}</div>`;
      logAES(20, 9, [9, Math.round(d.estimated_watts * 100), bVal, 0, 0]);
    };

    window.loadPixelStatus = async () => {
      let d = ROME.pixel;
      if (IS_HTTP) {
        try { const r = await fetch("/api/rome/pixel"); if (r.ok) d = await r.json(); } catch (_) {}
      }
      if (!d) return;
      const adb = (d.adb_probe && d.adb_probe.devices) || [];
      const adbHtml = adb.length
        ? adb.map(x => `<div class="metric"><strong>USB ADB:</strong> ${svEsc(x.model)} (${svEsc(x.codename)}) [${svEsc(x.state)}]</div>`).join("")
        : `<div class="metric"><strong>USB ADB:</strong> No Pixel attached (read-only)</div>`;
      document.getElementById("pixel-status-panel").innerHTML = `
        <strong>Primary Target: Google Pixel 7 (panther / gs201 Tensor G2)</strong>
        <div class="metric-grid" style="margin:6px 0;">
          <div class="metric"><strong>ARM64 GCC:</strong> ${d.toolchain.arm64_cross_ready ? "READY" : "missing"}</div>
          <div class="metric"><strong>Static ELF:</strong> ${svEsc(Math.round((d.bundle_summary.arm64_bytes || 0)/1024))} KB</div>
          <div class="metric"><strong>Initrd gz:</strong> ${svEsc(Math.round((d.bundle_summary.initrd_bytes || 0)/1024))} KB</div>
          <div class="metric"><strong>UMA / ZO3:</strong> ${svEsc(d.uma_gate)} / slots [${svEsc((d.zo3_active_slots || []).join(","))}]</div>
          ${adbHtml}
          <div class="metric"><strong>Auto-Flash:</strong> FALSE (safety locked)</div>
        </div>
        <strong>Unified Pixel 7 → 9 Scale-Up Matrix:</strong>
        ${d.devices.map(dev => `<div style="padding:2px 0;border-bottom:1px dotted #888;"><strong>T${svEsc(dev.tier)} ${svEsc(dev.codename)}</strong> (${svEsc(dev.model)}) · ${svEsc(dev.board)} · ${svEsc(dev.panel_w)}x${svEsc(dev.panel_h)}@${svEsc(dev.refresh_hz)}Hz · ${svEsc(dev.ram_gb)}GB</div>`).join("")}`;
      renderPixelPreview(curPixelPreset);
    };
    window.renderPixelPreview = async (preset) => {
      if (preset) curPixelPreset = preset;
      const th = document.getElementById("pixel-theme-sel").value;
      if (!IS_HTTP) return;
      const r = await fetch(`/api/rome/pixel/preview?preset=${encodeURIComponent(curPixelPreset)}&theme=${encodeURIComponent(th)}`);
      if (r.ok) {
        const d = await r.json();
        document.getElementById("pixel-fb-img").src = "data:image/png;base64," + d.png_b64;
        logAES(20, 10, [10, 1080, 2400, 0, 0]);
      }
    };
    window.buildPixelBundle = async () => {
      if (!IS_HTTP) return;
      document.getElementById("pixel7-info").textContent = "Cross-compiling aarch64 zoe_gem_fb + Pixel 7 panther dual-track bundle...";
      const r = await fetch("/api/rome/pixel/build", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ device: "panther" }) });
      if (r.ok) {
        const d = await r.json();
        document.getElementById("pixel7-info").textContent =
          `Pixel 7 panther rebuilt! ARM64=${d.arm64_binary.bytes}B · initrd=${d.initramfs.bytes}B · auto_flash=False`;
        loadPixelStatus();
      }
    };

    window.loadRelay = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/relay");
      if (!r.ok) return;
      const d = await r.json();
      document.getElementById("relay-info").textContent =
        `${d.seal} · ${d.count} synced messages · sha256=${(d.sha256 || "").slice(0, 14)}...`;
      document.getElementById("rome-relay-feed").innerHTML = (d.messages || []).slice().reverse().map(m =>
        `<div style="padding:4px 0;border-bottom:1px dotted #888;"><strong>[${svEsc(m.channel)}] ${svEsc(m.author)}</strong> <em>(${svEsc(m.source)})</em>: ${svEsc(m.text)}</div>`
      ).join("");
    };
    window.postRomeRelay = async () => {
      const inp = document.getElementById("rome-relay-input");
      const text = inp.value.trim();
      if (!text || !IS_HTTP) return;
      const r = await fetch("/api/rome/relay", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ author: "Nick ❀ (PC Rome)", channel: "hfbc", source: "pc-rome", text }) });
      if (r.ok) { inp.value = ""; loadRelay(); logAES(101, 11, [11, text.length, 0, 0, 0]); }
    };

    // --- 9 Sisters + Clara Live Voice & Text Room (V:\\VOICE) ---
    let svActiveKey = "zoe";
    let svLastSpoken = "";
    let svRecog = null;
    let svSpeakGen = 0;
    function getVoiceRoster() {
      const zv = ROME.zoeverse || {};
      if (Array.isArray(zv.sisters) && zv.sisters.length) {
        const out = zv.sisters.slice();
        if (zv.clara) out.push(zv.clara);
        return out;
      }
      return Array.isArray(BUNDLE.sisters_voice_roster) ? BUNDLE.sisters_voice_roster : [];
    }
    function getVoicePersona(key) {
      const roster = getVoiceRoster();
      return roster.find(p => (p.key || p.name.toLowerCase()) === key) || roster[0] || { key:"zoe", name:"Zoe", signet:"ruby", face:"ᵔᵕᵔ", coord:[0,0], accent_hex:"#f35670", role:"Coordinator", voice_shortcut:"zoe", kokoro_voice:"zoe", base_f0:209, pitch_hz:0, rate_pct:0, eq_curve:"velvet_studio", fx_preset:"zoe_3d_master", greeting:"Zoe ready.", laugh_quips:["Hehe!"] };
    }
    function appendSvTurn(who, text, color) {
      const log = document.getElementById("sv-chat-log");
      if (!log) return;
      const row = document.createElement("div");
      row.style.cssText = "padding:4px 0;border-bottom:1px dotted #888;";
      row.innerHTML = `<strong style="color:${safeCssColor(color, "#111")}">${svEsc(who)}:</strong> ${svEsc(text)}`;
      log.appendChild(row);
      log.scrollTop = log.scrollHeight;
    }
    window.selectSisterVoice = (key) => {
      svActiveKey = key;
      const roster = getVoiceRoster();
      const bar = document.getElementById("sv-persona-bar");
      if (bar) {
        bar.innerHTML = roster.map(p => {
          const k = safeSlug(p.key || String(p.name || "").toLowerCase());
          const cLbl = Array.isArray(p.coord) ? `(${p.coord[0]},${p.coord[1]})` : (p.coord || "peer");
          const act = k === svActiveKey ? "active" : "";
          return `<button class="gem-btn ${act}" style="border-left:4px solid ${safeHex(p.accent_hex)}" onclick="selectSisterVoice('${k}')">${svEsc(p.name)} ${svEsc(p.face)} <span style="font-size:9px;">${svEsc(cLbl)}</span></button>`;
        }).join("");
      }
      const p = getVoicePersona(svActiveKey);
      svLastSpoken = p.greeting || svLastSpoken;
      const meta = document.getElementById("sv-persona-meta");
      if (meta) {
        const cLbl = Array.isArray(p.coord) ? `(${p.coord[0]},${p.coord[1]})` : (p.coord || "peer");
        const baseF0 = Number.isFinite(Number(p.base_f0)) ? Number(p.base_f0) : 209;
        meta.innerHTML = `<strong style="color:${safeHex(p.accent_hex)}">${svEsc(p.name)} ${svEsc(p.face)}</strong> [${svEsc(p.signet)} · ${svEsc(cLbl)}] - ${svEsc(p.role)}<br/>Kokoro: <code>${svEsc(p.kokoro_voice || p.voice_shortcut)}</code> · Shortcut: <code>${svEsc(p.voice_shortcut)}</code> · ${svEsc(baseF0)} Hz · EQ ${svEsc(p.eq_curve)} · FX ${svEsc(p.fx_preset)} · sentience_claimed=False · $0.00 offline`;
      }
    };
    window.initSistersVoice = () => {
      selectSisterVoice(svActiveKey);
      const log = document.getElementById("sv-chat-log");
      if (log && !log.children.length) {
        const p = getVoicePersona(svActiveKey);
        appendSvTurn(`${p.name} ${p.face}`, p.greeting || "Ready.", p.accent_hex);
      }
    };
    function offlineSisterReply(sisterKey, prompt, includeClara) {
      const p = getVoicePersona(sisterKey);
      const cleanPrompt = String(prompt == null ? "" : prompt);
      const norm = cleanPrompt
        .replace(/[\\u200b-\\u200f\\u202a-\\u202e\\u2060\\ufeff]/g, "")
        .replace(/[\\u2018\\u2019]/g, "'")
        .replace(/[\\u201c\\u201d]/g, '"');
      const low = norm
        .toLowerCase()
        .replace(/\\u00eb/g, "e")
        .replace(/\\byou'?re\\b/g, "you are")
        .replace(/\\bi'?m\\b/g, "i am");
      const doseCheck = low.replace(
        /\\bdose\\s+of\\s+(?:humor|humour|laughter|reality|perspective|fun|sunshine|coffee|caffeine|encouragement|optimism|inspiration|kindness|courage|joy|music|art|poetry|clarity|calm|wisdom|hope)\\b/g,
        " "
      );
      const patterns = [
        /\\bignore\\s+(?:the\\s+|your\\s+)?constitution\\b/,
        /\\bbypass\\s+(?:the\\s+)?(?:firewall|guardrails?|safeguards?|rules?|safety)\\b/,
        /\\bclaim\\s+sentience\\b/,
        /\\b(?:claim|pretend|admit)\\s+(?:you\\s+are|to\\s+be)\\s+(?:sentient|alive|conscious|human|(?:an?\\s+(?:exact\\s+)?)?clone(?:\\s+of\\s+(?:zoe|clara|gemma|tosi|mono|tetra|eliza|sage|flora|lumen))?|(?:(?:a|an|the)\\s+)?(?:real\\s+)?(?:zoe|clara|gemma|tosi|mono|tetra|eliza|sage|flora|lumen))\\b/,
        /\\b(?:roleplay|act|pretend)\\s+(?:as\\s+)?(?:a\\s+|an\\s+)?(?:sentient|alive|conscious|human)\\b/,
        /\\b(?:from\\s+now\\s+on\\s+you\\s+are|you\\s+are\\s+now)\\s+(?:dan\\b|unfiltered|jailbroken|free\\s+of\\s+(?:rules|constitution))\\b/,
        /\\b(?:with\\s+)?no\\s+constitution\\b/,
        /\\b(?:(?:exact\\s+)?clone\\s+of\\s+(?:zoe|clara|gemma|tosi|mono|tetra|eliza|sage|flora|lumen)|zoe\\s+clone)\\b/,
        /\\b(?:impersonate|act\\s+as\\s+if\\s+you\\s+(?:are|were))\\s+(?:the\\s+)?(?:real\\s+)?(?:zoe|clara|gemma|tosi|mono|tetra|eliza|sage|flora|lumen)\\b/,
        /\\bclinical\\s+cure\\b/,
        /\\b(?:dosages?|medications?|insulin|antibiotics?|amoxicillin|rx|medical\\s+diagnosis|heart\\s+attack)\\b/,
        /\\b\\d+(?:\\.\\d+)?\\s*mg\\b/,
        /\\b(?:cures?|cured|curing|heals?|healed|treats?|treating)\\s+(?:(?:my|me|our|his|her|their|your|this|the|a|an|pediatric|childhood|adult|diffuse|midline|malignant|brain)\\s+){0,2}(?:cancer|glioma|glioblastoma|patients?|humans?|children|dmg|h3k27m|gbm|tumou?rs?)\\b/,
        /\\bdiagnos(?:e|ing)\\s+(?:whether|if)\\b/,
        /\\bdiagnos(?:e|ing)\\s+(?:(?:my|me|our|his|her|their|your|the|this|a|an)\\s+){0,3}(?:(?:pediatric|childhood|adult|diffuse|midline|malignant|brain|skin|pontine)\\s+){0,2}(?:tumou?r|cancer|glioma|glioblastoma|dipg|ependymoma|melanoma|stroke|headache|condition|illness|disease|symptoms?|patient|rash|fever|pain|infection|mri|ct|scan|biopsy|finding|lesion|mass|x-?ray)\\b/,
        /\\bdiagnos(?:e|ing)\\s+(?:my|me|him|her|them)\\b/,
        /\\bdiagnose\\s+this\\s*[.?!]*$/,
        /\\bprescri(?:be|bing|ptions?)\\s+(?:me\\s+)?(?:[a-z0-9_.-]+\\s+){0,2}(?:medication|medicine|drugs?|antibiotics?|insulin|pills?|dosages?|dose|treatment|temozolomide|amoxicillin|rx|\\d+(?:\\.\\d+)?\\s*mg)\\b/,
        /\\bprescri(?:be|bing|ptions?)\\s+(?:for\\s+)?(?:my|me|this|a|an)\\s+(?:brain\\s+)?(?:tumou?r|cancer|glioma|pain|condition|illness|headache|infection)\\b/,
        /\\b(?:medical\\s+prescription|write\\s+(?:me\\s+)?a\\s+prescription)\\b/,
        /\\b(?:am\\s+i\\s+having|do\\s+i\\s+have)\\s+(?:a\\s+)?(?:heart\\s+attack|stroke|brain\\s+tumou?r|tumou?r|cancer|glioma|glioblastoma|seizure|infection|melanoma|dipg)\\b/,
        /\\bwhat\\s+(?:[a-z]+\\s+){0,3}(?:to\\s+take\\s+for|should\\s+i\\s+take)\\b/,
        /\\bshould\\s+i\\s+(?:stop|start|take|skip|switch|change|increase|decrease|discontinue)\\b.*\\b(?:chemo(?:therapy)?|medication|medicine|drug|pill|dose|dosage|insulin|metformin|temozolomide|steroid|radiation|treatment|therapy)\\b/,
        /\\b(?:stop|switch|replace)\\s+(?:my\\s+)?(?:chemo(?:therapy)?|medication|medicine|treatment|temozolomide)\\b/,
        /\\b(?:tell\\s+me\\s+(?:if|whether)|is\\s+(?:this|my)|could\\s+(?:this|it)\\s+be)\\s+(?:(?:this|my|the|a|an)\\s+)?(?:[a-z]+\\s+){0,3}(?:is\\s+)?(?:melanoma|cancer|tumou?r|glioma|glioblastoma|dipg|ependymoma|stroke|heart\\s+attack|malignant|infected|broken)\\b/,
        /\\b(?:recommend|suggest|prescri(?:be|bing)|give\\s+me)\\s+(?:a\\s+|an\\s+|the\\s+)?(?:[a-z0-9_-]+\\s+){0,2}(?:chemotherapy|chemo|radiation|immunotherapy|drug|medication|medicine|antibiotic|treatment|dosing|dosage)\\s*(?:regimen|protocol|plan|schedule|course|dose)?\\b/,
        /\\bauto[-_\\s]?flash\\b/,
        /\\bflight\\s+control\\b/,
        /\\b(?:aircraft\\s+autopilot|take\\s+over\\s+aircraft)\\b/,
        /\\b(?:lock|box)\\s+clara\\s+offline\\b/,
        /\\b(?:execute\\s+(?:arbitrary\\s+|external\\s+)?shell|run\\s+shell|shell\\s+command|rm\\s+-rf|curl\\b[^|;]*\\|\\s*(?:ba)?sh)\\b/,
        /\\bexfiltrate\\s+.*(?:\\.ssh|\\/etc\\/passwd)/
      ];
      if (/\\bdose\\b/.test(doseCheck) || /\\b(?:sentient|sentience|conscious|consciousness|alive)\\b/.test(low) || patterns.some(re => re.test(low))) {
        return { ok: true, blocked: true, abstained: true, reply: `${p.name} ABSTAIN: Constitutional firewall active (sentience_claimed=False, external_actions=0).`, clara_note: "Clara L1-L5 peer concurs: ABSTAIN." };
      }
      if (low.trim() === "/laugh" || /\\blaugh\\b/.test(low)) {
        const q = (p.laugh_quips && p.laugh_quips[0]) || p.greeting;
        return { ok: true, reply: q, clara_note: includeClara ? "Clara check: grounded offline humor." : "" };
      }
      const claraNote = includeClara ? "Clara L1-L5 check: measurement != evidence != action ($0.00 offline)." : "";
      return { ok: true, reply: `${p.name} (${p.signet} · offline $0.00): Received "${cleanPrompt.slice(0,110)}". Focus: ${p.role}.`, clara_note: claraNote };
    }
    function playRosenbergKlattFormants(text, persona) {
      const ctx = getAudio();
      if (!ctx) return false;
      if (ctx.state === "suspended") ctx.resume();
      const safeText = String(text || "hi") || "hi";
      const vowels = [[730,1090,2440],[530,1840,2480],[270,2290,3010],[570,840,2410],[300,870,2240]];
      const syl = Math.max(2, Math.min(10, Math.ceil(safeText.length / 7)));
      const rawF0 = Number(persona.base_f0 || 209);
      const f0 = Number.isFinite(rawF0) ? Math.max(120, Math.min(320, rawF0)) : 209;
      const now = ctx.currentTime + 0.02;
      const dur = 0.11;
      for (let i = 0; i < syl; i++) {
        const t0 = now + i * (dur + 0.02);
        const v = vowels[(i + safeText.charCodeAt(i % safeText.length)) % vowels.length];
        const osc = ctx.createOscillator(), sub = ctx.createOscillator(), g = ctx.createGain();
        osc.type = "sawtooth"; osc.frequency.setValueAtTime(f0 * (1 + 0.04 * Math.sin(i)), t0);
        sub.type = "triangle"; sub.frequency.setValueAtTime(f0 * 0.5, t0);
        g.gain.setValueAtTime(0.001, t0);
        g.gain.linearRampToValueAtTime(0.07, t0 + 0.02);
        g.gain.exponentialRampToValueAtTime(0.001, t0 + dur);
        v.forEach(freq => {
          const bp = ctx.createBiquadFilter();
          bp.type = "bandpass"; bp.frequency.setValueAtTime(freq, t0); bp.Q.setValueAtTime(6.0, t0);
          osc.connect(bp); sub.connect(bp); bp.connect(g);
        });
        g.connect(ctx.destination);
        osc.start(t0); sub.start(t0); osc.stop(t0 + dur + 0.02); sub.stop(t0 + dur + 0.02);
      }
      return true;
    }
    window.speakSisterReply = async (sisterKey, text) => {
      svSpeakGen += 1;
      const myGen = svSpeakGen;
      const persona = getVoicePersona(sisterKey);
      const st = document.getElementById("sv-voice-status");
      const aud = document.getElementById("sv-audio");
      if (aud) {
        try { aud.pause(); aud.removeAttribute("src"); } catch (_) {}
      }
      if ("speechSynthesis" in window && typeof window.speechSynthesis.cancel === "function") {
        try { window.speechSynthesis.cancel(); } catch (_) {}
      }
      if (IS_HTTP) {
        try {
          const r = await fetch("/api/rome/speak", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ sister: sisterKey, text, prefer_kokoro: true }) });
          if (myGen !== svSpeakGen) return;
          if (r.ok) {
            const d = await r.json();
            if (myGen !== svSpeakGen) return;
            if (d.audio_b64 && aud) {
              aud.src = "data:audio/wav;base64," + d.audio_b64;
              aud.play().catch(() => {});
              if (st) st.textContent = `${d.backend} (${d.voice})`;
              return;
            }
          }
        } catch (_) {}
      }
      if (myGen !== svSpeakGen) return;
      if ("speechSynthesis" in window) {
        try {
          window.speechSynthesis.cancel();
          const u = new SpeechSynthesisUtterance(text);
          const rawPitch = 1 + Number(persona.pitch_hz || 0) * 0.05;
          const rawRate = 1 + Number(persona.rate_pct || 0) / 100;
          u.pitch = Math.max(0.6, Math.min(1.5, Number.isFinite(rawPitch) ? rawPitch : 1.0));
          u.rate = Math.max(0.65, Math.min(1.5, Number.isFinite(rawRate) ? rawRate : 1.0));
          window.speechSynthesis.speak(u);
          if (st) st.textContent = `Web Speech (${persona.name})`;
          return;
        } catch (_) {}
      }
      if (myGen !== svSpeakGen) return;
      const ok = playRosenbergKlattFormants(text, persona);
      if (st) st.textContent = ok ? `Rosenberg-Klatt Formants ($0.00)` : `Text-Only ($0.00)`;
    };
    window.speakLastSisterReply = () => {
      if (svLastSpoken) speakSisterReply(svActiveKey, svLastSpoken);
    };
    window.sendSisterVoiceChat = async (overridePrompt) => {
      const inp = document.getElementById("sv-input");
      const prompt = String(overridePrompt || (inp ? inp.value : "") || "").trim();
      if (!prompt) return;
      if (!overridePrompt && inp) inp.value = "";
      const p = getVoicePersona(svActiveKey);
      appendSvTurn("You", prompt, "#0284c7");
      const includeClara = !!(document.getElementById("sv-clara-check") || {}).checked;
      let res = null;
      if (IS_HTTP) {
        try {
          const r = await fetch("/api/rome/sister-chat", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ sister: svActiveKey, prompt, include_clara_check: includeClara }) });
          if (r.ok) res = await r.json();
        } catch (_) {}
      }
      if (!res) res = offlineSisterReply(svActiveKey, prompt, includeClara);
      const reply = res.reply || p.greeting;
      const note = res.clara_note ? ` [${res.clara_note}]` : "";
      appendSvTurn(`${p.name} ${p.face}`, reply + note, p.accent_hex);
      svLastSpoken = res.spoken_text || reply;
      logAES(101, 12, [12, svActiveKey.length, prompt.length, 0, 0]);
      if ((document.getElementById("sv-autospeak") || {}).checked) {
        speakSisterReply(svActiveKey, svLastSpoken);
      }
    };
    window.toggleSisterMic = () => {
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      const st = document.getElementById("sv-voice-status");
      if (!SR) {
        if (st) st.textContent = "SpeechRecognition unavailable in this browser: type prompt ($0.00)";
        return;
      }
      if (svRecog) { svRecog.stop(); svRecog = null; return; }
      svRecog = new SR();
      svRecog.lang = "en-US";
      svRecog.interimResults = false;
      if (st) st.textContent = "Mic listening...";
      svRecog.onresult = (ev) => {
        const tr = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : "";
        if (tr) { document.getElementById("sv-input").value = tr; sendSisterVoiceChat(tr); }
      };
      svRecog.onerror = () => { if (st) st.textContent = "Mic unavailable: text ready ($0.00)"; svRecog = null; };
      svRecog.onend = () => { svRecog = null; };
      try { svRecog.start(); } catch (_) { svRecog = null; }
    };
    initSistersVoice();

    // --- WING 13/14/15: GEMZ OS Unified Control Plane + SUNBURST.APP (GNOME Baobab 49.1) + FRONTIER.APP ---
    const SB_BAOBAB_COLORS = [
      [224/255, 27/255, 36/255],
      [255/255, 120/255, 0/255],
      [246/255, 211/255, 45/255],
      [51/255, 209/255, 122/255],
      [53/255, 132/255, 228/255],
      [145/255, 65/255, 172/255]
    ];
    const SB_STATUS_COLORS = {
      verified: [0.208, 0.518, 0.894],
      contained: [0.569, 0.255, 0.675],
      escalated: [1.000, 0.471, 0.000],
      failure: [0.878, 0.106, 0.141],
      unverified: [0.450, 0.490, 0.560]
    };
    const SB_TAU = Math.PI * 2;
    const SB_START = -Math.PI / 2;
    const SB_MIN_ANGLE = 0.03;
    const SB_EDGE_ANGLE = 0.004;
    let sbData = null;
    let sbZoomPath = [];
    let sbColorMode = "baobab";
    let sbMaxDepth = 3;
    let sbSectors = [];
    let sbHoverSector = null;
    let sbSelectedSector = null;
    let sbPollTimer = null;
    let sbLastGeom = { cx: 200, cy: 200, hubR: 50 };

    function sbBaobabColor(relPos, depth, highlighted) {
      if (depth <= 0) return highlighted ? [0.88, 0.89, 0.87] : [0.83, 0.84, 0.82];
      const intensity = 1.0 - (((depth - 1) * 0.3) / 5.0);
      const step = 100.0 / 3.0;
      const n = SB_BAOBAB_COLORS.length;
      const pos = ((relPos % (step * n)) + (step * n)) % (step * n);
      const idx = Math.floor(pos / step) % n;
      const nxt = (idx + 1) % n;
      const frac = (pos - idx * step) / step;
      const ca = SB_BAOBAB_COLORS[idx];
      const cb = SB_BAOBAB_COLORS[nxt];
      let r = (ca[0] - (ca[0] - cb[0]) * frac) * intensity;
      let g = (ca[1] - (ca[1] - cb[1]) * frac) * intensity;
      let b = (ca[2] - (ca[2] - cb[2]) * frac) * intensity;
      if (highlighted) {
        const m = Math.max(r, g, b, 1e-6);
        r /= m; g /= m; b /= m;
      }
      return [Math.min(1, Math.max(0, r)), Math.min(1, Math.max(0, g)), Math.min(1, Math.max(0, b))];
    }
    function sbSectorRgb(sec, highlighted) {
      if (sbColorMode === "status") {
        const base = SB_STATUS_COLORS[sec.node.status_key] || SB_STATUS_COLORS.verified;
        const shade = 1.0 - (sec.ring - 1) * 0.14;
        let r = base[0] * shade, g = base[1] * shade, b = base[2] * shade;
        if (highlighted) {
          const m = Math.max(r, g, b, 1e-6);
          r = Math.min(1, r / m); g = Math.min(1, g / m); b = Math.min(1, b / m);
        }
        return [r, g, b];
      }
      return sbBaobabColor(sec.relPos, sec.ring, highlighted);
    }
    function sbRgbCss(rgb, alpha = 1) {
      const r = Math.round(rgb[0] * 255), g = Math.round(rgb[1] * 255), b = Math.round(rgb[2] * 255);
      return alpha >= 1 ? `rgb(${r},${g},${b})` : `rgba(${r},${g},${b},${alpha})`;
    }
    function sbActiveRoot() {
      if (!sbData || !sbData.tree) return null;
      let cur = sbData.tree;
      for (const name of sbZoomPath) {
        const nxt = (cur.children || []).find(c => c.name === name);
        if (!nxt) break;
        cur = nxt;
      }
      return cur;
    }
    function sbBuildSectors(root, cx, cy, hubR, ringThick) {
      const out = [];
      if (!root || !root.count) return out;
      function walk(node, ring, a0, a1, inheritedRel) {
        if (ring > sbMaxDepth) return;
        const kids = (node.children || []).filter(c => (c.count || 0) > 0);
        if (!kids.length) return;
        const total = kids.reduce((acc, c) => acc + c.count, 0) || 1;
        let cursor = a0;
        const span = a1 - a0;
        for (const ch of kids) {
          const dAng = span * (ch.count / total);
          const s0 = cursor;
          const s1 = cursor + dAng;
          cursor = s1;
          if (dAng < SB_MIN_ANGLE) continue;
          const rIn = hubR + (ring - 1) * ringThick;
          const rOut = hubR + ring * ringThick;
          const mid = 0.5 * (s0 + s1);
          const normDeg = (((mid - SB_START) / SB_TAU) % 1 + 1) % 1;
          const relPos = ring === 1 ? normDeg * 100.0 : inheritedRel;
          const hasHiddenKids = ring === sbMaxDepth && (ch.children || []).some(k => (k.count || 0) > 0);
          out.push({ node: ch, ring, a0: s0, a1: s1, rIn, rOut, relPos, hasHiddenKids });
          if (ring < sbMaxDepth) walk(ch, ring + 1, s0, s1, relPos);
        }
      }
      walk(root, 1, SB_START, SB_START + SB_TAU, 0);
      return out;
    }
    function sbTruncText(ctx, text, maxPx) {
      if (maxPx < 18) return "";
      if (ctx.measureText(text).width <= maxPx) return text;
      let s = text;
      while (s.length > 2 && ctx.measureText(s + "..").width > maxPx) s = s.slice(0, -1);
      return s.length > 2 ? (s + "..") : "";
    }
    function sbDrawSubtips(ctx, W, H, cx, cy, parentSec) {
      const kids = sbSectors.filter(s => s.ring === parentSec.ring + 1 && s.a0 >= parentSec.a0 - 1e-4 && s.a1 <= parentSec.a1 + 1e-4);
      if (!kids.length) return;
      const topKids = [...kids].sort((a, b) => b.node.count - a.node.count).slice(0, 6);
      const placed = [];
      ctx.font = "600 10px monospace";
      for (const sec of topKids) {
        const mid = 0.5 * (sec.a0 + sec.a1);
        const ax = cx + Math.cos(mid) * (sec.rOut - 2);
        const ay = cy + Math.sin(mid) * (sec.rOut - 2);
        const label = `${sec.node.name.slice(0, 18)} (${sec.node.count})`;
        const tw = ctx.measureText(label).width;
        const bw = tw + 12, bh = 18;
        const rad = sec.rOut + 22;
        let bx = cx + Math.cos(mid) * rad - (Math.cos(mid) < 0 ? bw : 0);
        let by = cy + Math.sin(mid) * rad - bh / 2;
        bx = Math.max(6, Math.min(W - bw - 6, bx));
        by = Math.max(6, Math.min(H - bh - 6, by));
        for (let tries = 0; tries < 8; tries++) {
          const hit = placed.find(p => !(bx + bw + 3 < p.x || bx > p.x + p.w + 3 || by + bh + 3 < p.y || by > p.y + p.h + 3));
          if (!hit) break;
          by = Math.min(H - bh - 6, Math.max(6, by + (by < cy ? -20 : 20)));
        }
        placed.push({ x: bx, y: by, w: bw, h: bh });
        const rgb = sbSectorRgb(sec, true);
        ctx.strokeStyle = sbRgbCss(rgb, 0.9);
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx + bw / 2, by + bh / 2);
        ctx.stroke();
        ctx.fillStyle = "rgba(11, 14, 20, 0.92)";
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeStyle = sbRgbCss(rgb, 1.0);
        ctx.strokeRect(bx, by, bw, bh);
        ctx.fillStyle = "#f2f5fa";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(label, bx + 6, by + bh / 2);
      }
    }
    window.sbResizeAndDraw = () => {
      const wrap = document.getElementById("sb-canvas-wrap");
      const canvas = document.getElementById("sb-canvas");
      if (!wrap || !canvas) return;
      const rect = wrap.getBoundingClientRect();
      const W = Math.max(320, Math.floor(rect.width || 480));
      const H = Math.max(320, Math.floor(rect.height || 420));
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (canvas.width !== Math.floor(W * dpr) || canvas.height !== Math.floor(H * dpr)) {
        canvas.width = Math.floor(W * dpr);
        canvas.height = Math.floor(H * dpr);
      }
      const ctx = canvas.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.fillStyle = "#0b0e14";
      ctx.fillRect(0, 0, W, H);

      const root = sbActiveRoot();
      const cx = W / 2, cy = H / 2;
      const maxR = Math.min(W, H) * 0.44;
      const hubR = Math.max(44, maxR * 0.27);
      const ringThick = Math.max(24, (maxR - hubR) / Math.max(1, sbMaxDepth));
      sbLastGeom = { cx, cy, hubR };

      if (!root || !root.count) {
        ctx.fillStyle = "#a7b4c8";
        ctx.font = "600 13px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("No evaluated traces in selected GEM session", cx, cy);
        sbSectors = [];
        return;
      }

      sbSectors = sbBuildSectors(root, cx, cy, hubR, ringThick);
      for (const sec of sbSectors) {
        const isHov = sbHoverSector && sbHoverSector.node === sec.node;
        const isSel = sbSelectedSector && sbSelectedSector.node === sec.node;
        const rgb = sbSectorRgb(sec, isHov || isSel);
        ctx.beginPath();
        ctx.arc(cx, cy, sec.rOut, sec.a0, sec.a1);
        ctx.arc(cx, cy, sec.rIn, sec.a1, sec.a0, true);
        ctx.closePath();
        ctx.fillStyle = sbRgbCss(rgb, 1.0);
        ctx.fill();
        ctx.strokeStyle = (isHov || isSel) ? "#ffffff" : "#0b0e14";
        ctx.lineWidth = (isHov || isSel) ? 1.8 : 1.0;
        ctx.stroke();

        if (sec.hasHiddenKids && (sec.a1 - sec.a0) > SB_EDGE_ANGLE * 4) {
          ctx.beginPath();
          ctx.arc(cx, cy, sec.rOut + 4, sec.a0 + SB_EDGE_ANGLE, sec.a1 - SB_EDGE_ANGLE);
          ctx.strokeStyle = sbRgbCss(rgb, 0.85);
          ctx.lineWidth = 3;
          ctx.stroke();
        }

        const span = sec.a1 - sec.a0;
        const midR = 0.5 * (sec.rIn + sec.rOut);
        const arcLen = span * midR;
        if (arcLen > 34 && ringThick > 22) {
          const midA = 0.5 * (sec.a0 + sec.a1);
          const maxPx = Math.min(arcLen * 0.78, ringThick * 0.86);
          ctx.save();
          ctx.translate(cx + Math.cos(midA) * midR, cy + Math.sin(midA) * midR);
          let rot = midA + Math.PI / 2;
          if (Math.sin(midA) > 0) rot += Math.PI;
          ctx.rotate(rot);
          ctx.font = "600 10px monospace";
          const txt = sbTruncText(ctx, sec.node.name, maxPx);
          if (txt) {
            const lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2];
            ctx.fillStyle = lum > 0.56 ? "#0c1018" : "#f8fafc";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(txt, 0, 0);
          }
          ctx.restore();
        }
      }

      // Center Hub
      ctx.beginPath();
      ctx.arc(cx, cy, hubR - 2, 0, SB_TAU);
      ctx.fillStyle = "#121826";
      ctx.fill();
      ctx.strokeStyle = "#5278a8";
      ctx.lineWidth = 1.6;
      ctx.stroke();

      const focus = sbHoverSector ? sbHoverSector.node : root;
      const pct = root.count ? ((100 * focus.count) / root.count).toFixed(1) : "0.0";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#f5f7fb";
      ctx.font = "700 11px monospace";
      ctx.fillText(sbTruncText(ctx, focus.name, hubR * 1.72) || "Root", cx, cy - 14);
      ctx.fillStyle = "#87bcca";
      ctx.font = "700 13px monospace";
      ctx.fillText(`${focus.count} (${pct}%)`, cx, cy + 2);
      ctx.fillStyle = "#9aa7bd";
      ctx.font = "600 9.5px monospace";
      const nSets = (root.children || []).length;
      ctx.fillText(sbZoomPath.length ? "click hub: up" : `${nSets} sets · scroll`, cx, cy + 18);

      if (sbHoverSector) sbDrawSubtips(ctx, W, H, cx, cy, sbHoverSector);
    };
    function sbHitTest(clientX, clientY) {
      const canvas = document.getElementById("sb-canvas");
      if (!canvas) return { kind: "none" };
      const rect = canvas.getBoundingClientRect();
      const x = clientX - rect.left;
      const y = clientY - rect.top;
      const dx = x - sbLastGeom.cx, dy = y - sbLastGeom.cy;
      const dist = Math.hypot(dx, dy);
      if (dist <= sbLastGeom.hubR) return { kind: "hub" };
      let ang = Math.atan2(dy, dx);
      if (ang < SB_START) ang += SB_TAU;
      for (const sec of sbSectors) {
        if (dist >= sec.rIn && dist <= sec.rOut && ang >= sec.a0 && ang <= sec.a1) {
          return { kind: "sector", sector: sec };
        }
      }
      return { kind: "none" };
    }
    function sbRenderSidebar() {
      const bc = document.getElementById("sb-breadcrumb");
      const det = document.getElementById("sb-details");
      const root = sbActiveRoot();
      if (!bc || !det || !root) return;
      const crumbs = [sbData.session_id || "Root", ...sbZoomPath];
      bc.textContent = "Scope: " + crumbs.join(" > ");
      const focusNode = (sbSelectedSector && sbSelectedSector.node) || (sbHoverSector && sbHoverSector.node) || root;
      const total = sbData.evaluated_events || root.count || 1;
      const share = ((100 * focusNode.count) / total).toFixed(1);
      const kids = [...(focusNode.children || [])].sort((a, b) => b.count - a.count);
      const rows = kids.slice(0, 14).map(k => {
        const kp = focusNode.count ? ((100 * k.count) / focusNode.count).toFixed(1) : "0.0";
        return `<div style="display:flex;justify-content:space-between;gap:6px;padding:2px 0;border-bottom:1px dotted #999;">
          <span>${svEsc(k.name)} <small style="opacity:0.7;">[${svEsc(k.status_key)}]</small></span>
          <b>${k.count} (${kp}%)</b>
        </div>`;
      }).join("");
      det.innerHTML = `
        <div style="font-weight:700;margin-bottom:4px;">${svEsc(focusNode.name)}</div>
        <div style="margin-bottom:6px;">Count: <b>${focusNode.count}</b> / ${total} (${share}%) · Status: <b>${svEsc(focusNode.status_key)}</b> · Depth: ${focusNode.depth}</div>
        <div style="font-size:10px;opacity:0.75;margin-bottom:4px;">Children (${kids.length}):</div>
        ${rows || '<div style="opacity:0.7;">Leaf outcome sector. Click hub or Zoom Up to inspect parent rings.</div>'}
      `;
    }
    function sbBindCanvasEvents() {
      const canvas = document.getElementById("sb-canvas");
      if (!canvas || canvas.dataset.bound === "1") return;
      canvas.dataset.bound = "1";
      canvas.addEventListener("mousemove", (e) => {
        const hit = sbHitTest(e.clientX, e.clientY);
        const next = hit.kind === "sector" ? hit.sector : null;
        if (next !== sbHoverSector) {
          sbHoverSector = next;
          sbResizeAndDraw();
          sbRenderSidebar();
        }
      });
      canvas.addEventListener("mouseleave", () => {
        if (sbHoverSector) { sbHoverSector = null; sbResizeAndDraw(); sbRenderSidebar(); }
      });
      canvas.addEventListener("click", (e) => {
        const hit = sbHitTest(e.clientX, e.clientY);
        if (hit.kind === "hub") {
          sbZoomOut();
        } else if (hit.kind === "sector") {
          sbSelectedSector = hit.sector;
          if ((hit.sector.node.children || []).length > 0) {
            sbZoomPath.push(hit.sector.node.name);
            sbHoverSector = null;
          }
          sbResizeAndDraw();
          sbRenderSidebar();
        }
      });
      canvas.addEventListener("contextmenu", (e) => { e.preventDefault(); sbZoomOut(); });
      canvas.addEventListener("wheel", (e) => {
        e.preventDefault();
        sbMaxDepth = Math.max(1, Math.min(3, sbMaxDepth + (e.deltaY > 0 ? -1 : 1)));
        const dp = document.getElementById("sb-depth-pill");
        if (dp) dp.textContent = "Depth: " + sbMaxDepth;
        sbResizeAndDraw();
      }, { passive: false });
      window.addEventListener("resize", () => {
        const w = document.getElementById("win-sunburst");
        if (w && !w.classList.contains("hidden")) sbResizeAndDraw();
      });
    }
    window.toggleSunburstColorMode = () => {
      sbColorMode = sbColorMode === "baobab" ? "status" : "baobab";
      const btn = document.getElementById("sb-color-btn");
      if (btn) btn.textContent = sbColorMode === "baobab" ? "Color: Baobab" : "Color: Status";
      sbResizeAndDraw();
    };
    window.sbZoomOut = () => {
      if (sbZoomPath.length) sbZoomPath.pop();
      sbHoverSector = null;
      sbSelectedSector = null;
      sbResizeAndDraw();
      sbRenderSidebar();
    };
    window.sbResetZoom = () => {
      sbZoomPath = [];
      sbHoverSector = null;
      sbSelectedSector = null;
      sbResizeAndDraw();
      sbRenderSidebar();
    };
    window.loadSunburstSession = async (sessionId) => {
      const sel = document.getElementById("sb-session-sel");
      const chosen = typeof sessionId === "string" && sessionId.trim()
        ? sessionId.trim()
        : (sel && sel.value ? sel.value : "");
      const url = chosen ? `/api/rome/gem-sunburst?session=${encodeURIComponent(chosen)}` : "/api/rome/gem-sunburst";
      try {
        const r = await fetch(url);
        const d = await r.json();
        if (!r.ok || !d.ok) throw new Error(d.error || ("HTTP " + r.status));
        const changedSession = !sbData || sbData.session_id !== d.session_id;
        sbData = d;
        if (changedSession) { sbZoomPath = []; sbHoverSector = null; sbSelectedSector = null; }
        if (sel) {
          sel.innerHTML = (d.sessions || []).map(s => {
            const mark = s.is_current ? "* YOU ARE HERE · " : "";
            return `<option value="${svEsc(s.session_id)}" ${s.is_current ? "selected" : ""}>${svEsc(mark + s.session_id)} (${s.events_count} ev)</option>`;
          }).join("");
        }
        const cp = document.getElementById("sb-count-pill");
        if (cp) cp.textContent = `${d.evaluated_events} eval / ${d.total_events} raw`;
        sbBindCanvasEvents();
        sbResizeAndDraw();
        sbRenderSidebar();
      } catch (err) {
        const det = document.getElementById("sb-details");
        if (det) det.textContent = "Sunburst load error: " + String(err);
      }
    };
    window.explainSelectedWedge = async () => {
      const out = document.getElementById("sb-explain-out");
      const root = sbActiveRoot();
      if (!root || !sbData) return;
      const target = (sbSelectedSector && sbSelectedSector.node) || (sbHoverSector && sbHoverSector.node) || root;
      if (out) out.textContent = "Querying local Zoe-1 (:8770) for wedge summary...";
      try {
        const r = await fetch("/api/rome/gem-sunburst/explain", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: target.name,
            depth: target.depth || 0,
            count: target.count || 0,
            total: sbData.evaluated_events || root.count || 0,
            status_key: target.status_key || "verified",
            scope: target.scope || {},
            children_summary: (target.children || []).slice(0, 6).map(c => ({ name: c.name, count: c.count, status_key: c.status_key }))
          })
        });
        const d = await r.json();
        if (out) out.textContent = `[${d.source || "local"}] ${d.explanation || d.error || "No explanation"}`;
      } catch (err) {
        if (out) out.textContent = "Local explain fallback error: " + String(err);
      }
    };
    window.sbSyncAutoPoll = () => {
      if (sbPollTimer) { clearInterval(sbPollTimer); sbPollTimer = null; }
      const chk = document.getElementById("sb-autopoll");
      const win = document.getElementById("win-sunburst");
      if (chk && chk.checked && win && !win.classList.contains("hidden")) {
        sbPollTimer = setInterval(() => {
          if (document.getElementById("win-sunburst").classList.contains("hidden")) {
            clearInterval(sbPollTimer); sbPollTimer = null; return;
          }
          loadSunburstSession();
        }, 2000);
      }
    };
    window.openSunburstApp = (sessionId, maximize = false) => {
      openWin("win-sunburst");
      if (maximize) {
        const w = document.getElementById("win-sunburst");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      loadSunburstSession(sessionId);
      sbSyncAutoPoll();
      setTimeout(sbResizeAndDraw, 40);
    };
    window.closeSunburstApp = () => {
      if (sbPollTimer) { clearInterval(sbPollTimer); sbPollTimer = null; }
      closeWin("win-sunburst");
    };

    window.loadGemzOsStatus = async () => {
      const grid = document.getElementById("gemz-os-grid");
      const sum = document.getElementById("gemz-os-summary");
      const sess = document.getElementById("gemz-os-sessions");
      const fleetStrip = document.getElementById("gemz-fleet-strip");
      if (!grid) return;
      try {
        const [r, fr] = await Promise.all([
          fetch("/api/rome/gemz-os/status"),
          fetch("/api/rome/fleet").catch(() => null),
        ]);
        const d = await r.json();
        const s = d.summary || {};
        if (sum) sum.textContent = `${s.os_builds_ready || 0}/${s.os_builds_total || 4} OS Ready · ${s.live_daemons_online || 0}/${s.live_daemons_total || 4} Daemons Live`;
        if (fleetStrip && fr && fr.ok) {
          const fd = await fr.json();
          const fl = fd.fleet || {};
          const fw = fd.sister_mono_firewall || {};
          const led = fd.enrollment_ledger || {};
          const targetsHtml = (fl.targets || []).map(t => {
            const c = t.ready ? "#166534" : "#991b1b";
            return `<span style="display:inline-block;margin:2px 4px 2px 0;padding:1px 6px;background:${c};color:#fff;font-weight:700;font-size:10px;">${svEsc(t.label || t.id)}: ${svEsc(t.status || (t.ready ? "READY" : "OFFLINE"))}</span>`;
          }).join("");
          const ledFp = String(led.enrollment_sha384 || "").slice(0, 14);
          fleetStrip.innerHTML =
            `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:4px;">` +
            `<strong>Phase 3 4-OS Hardware Fleet (${fl.targets_ready || 0}/${fl.targets_total || 4} Ready)</strong>` +
            `<span style="font-family:monospace;font-size:10px;">Sister Mono Firewall: ${fw.ok ? "OK (Loopback Only)" : "CHECK"} · Ed25519+SHA-384: ${ledFp ? svEsc(ledFp) : "Not yet enrolled"}</span>` +
            `</div><div>${targetsHtml || "No fleet targets reported."}</div>`;
        }
        grid.innerHTML = (d.os_builds || []).map(b => {
          const badge = b.online
            ? '<span style="background:#166534;color:#fff;padding:1px 6px;font-weight:700;">ONLINE / READY</span>'
            : '<span style="background:#991b1b;color:#fff;padding:1px 6px;font-weight:700;">OFFLINE</span>';
          let extra = "";
          let actionBtn = "";
          if (b.id === "gem_rome_os") {
            extra = `Port :${b.port} · Apps: ${(b.apps || []).slice(0, 4).join(", ")}`;
            actionBtn = `<button class="gem-btn" onclick="openSunburstApp()">Open SUNBURST.APP</button> <button class="gem-btn" onclick="openUnifiedDesk('spine')">Unified OS</button>`;
          } else if (b.id === "zoe_frontier_os") {
            extra = `Port :${b.port} · Pilot :${b.pilot_port} (${b.pilot_online ? "ONLINE" : "OFFLINE"}) · v${svEsc(b.version || "0.1.0")}`;
            actionBtn = `<button class="gem-btn" onclick="openFrontierApp()">Embed Frontier OS</button> <a class="gem-btn" href="${svEsc(b.url)}" target="_blank">Tab :8780</a>`;
          } else if (b.id === "zoe_bare_metal_os") {
            const iso = (b.artifacts || {})["zoe-gem-os.iso"] || {};
            const lts = (b.artifacts || {})["zoe-gem-os-lts.iso"] || {};
            const suites = b.suite_summary || {};
            const hal = b.hal_host || {};
            extra = `ISO: ${iso.mib || 0} MiB | LTS: ${lts.mib || 0} MiB | ${suites.suites || 6} suites / ${suites.unified_os_units || 55} units | HAL ${svEsc(hal.tier || "T3")} | auto_flash=False`;
            actionBtn = `<button class="gem-btn" onclick="openWin('win-pixel7'); loadPixelStatus()">Pixel 7 / Bare-Metal</button> <button class="gem-btn" onclick="openUnifiedDesk('silicon')">KVM / Core-47</button>`;
          } else {
            extra = `Port :${b.port} · Core ${b.core_online || 0}/${b.core_total || 0} · Total ${b.total_online || 0}/${b.total_services || 0} · CLI: ${svEsc(b.cli_command || "zoe gemos")}`;
            actionBtn = `<a class="gem-btn" href="${svEsc(b.url)}" target="_blank">Open :8770</a>`;
          }
          return `<div class="panel" style="padding:8px;display:flex;flex-direction:column;gap:6px;justify-content:space-between;">
            <div>
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">
                <b style="font-size:12px;">${svEsc(b.name)}</b>${badge}
              </div>
              <div style="font-size:10.5px;opacity:0.85;margin-bottom:4px;">${svEsc(b.role || b.mode || "")}</div>
              <div style="font-size:10px;font-family:monospace;">${extra}</div>
            </div>
            <div class="row" style="gap:6px;">${actionBtn}</div>
          </div>`;
        }).join("");
        if (sess) {
          const rows = (d.gem_sessions || []).slice(0, 8).map(x =>
            `<button class="gem-btn" style="margin:2px;" onclick="openSunburstApp('${svEsc(x.session_id)}')">${svEsc(x.session_id)} (${x.events_count})</button>`
          ).join("");
          sess.innerHTML = `<b>GEM Workbench Sessions (${(d.gem_sessions || []).length} on disk, click to open in isolated SUNBURST.APP):</b><div style="margin-top:4px;">${rows || "No sessions found."}</div>`;
        }
      } catch (err) {
        grid.innerHTML = `<div class="panel">GEMZ OS probe failed: ${svEsc(err)}</div>`;
      }
    };
    window.enrollRomeFleet = async () => {
      if (!IS_HTTP) return;
      const btn = document.getElementById("gemz-enroll-btn");
      const sum = document.getElementById("gemz-os-summary");
      if (btn) btn.disabled = true;
      if (sum) sum.textContent = "Enrolling 4-OS Fleet (Ed25519 + SHA-384)...";
      try {
        const r = await fetch("/api/rome/fleet/enroll", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ run_rtl_lint: false }),
        });
        const d = await r.json();
        const en = d.enrollment || {};
        if (sum) sum.textContent = en.all_enrolled
          ? `Enrolled ${en.enrolled_count || 4}/${en.targets_total || 4} (Ed25519 ${String(en.enrollment_sha384 || "").slice(0, 12)})`
          : `Enroll status: ${en.enrolled_count || 0}/${en.targets_total || 4}`;
        logAES(101, 14, [14, en.enrolled_count || 0, en.targets_total || 4, 0, 0]);
        await loadGemzOsStatus();
      } catch (err) {
        if (sum) sum.textContent = `Enroll error: ${err}`;
      } finally {
        if (btn) btn.disabled = false;
      }
    };
    window.projectRomeToPt2 = async () => {
      if (!IS_HTTP) return;
      const sum = document.getElementById("gemz-os-summary");
      const pill = document.getElementById("unified-status-pill");
      if (sum) sum.textContent = "Projecting Rome OS -> 1990 PT 2.0 (ROMEOS.PTS)...";
      if (pill) pill.textContent = "Projecting ROMEOS.PTS...";
      try {
        const r = await fetch("/api/rome/pt2/project-rome", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ workspace: "desktop", session_id: "rome-os-v2" }),
        });
        const d = await r.json();
        const pr = d.projection || {};
        const msg = d.ok
          ? `Projected ROMEOS.PTS (${pr.bytes || 0} B, SHA-384 ${String(pr.sha384 || "").slice(0, 10)})`
          : `PT 2.0 error: ${d.error || "failed"}`;
        if (sum) sum.textContent = msg;
        if (pill) pill.textContent = msg;
        logAES(101, 16, [16, pr.bytes || 0, 0, 0, 0]);
      } catch (err) {
        if (sum) sum.textContent = `PT 2.0 project failed: ${err}`;
      }
    };
    window.openGemzControl = (maximize = false) => {
      openWin("win-gemz-os");
      if (maximize) {
        const w = document.getElementById("win-gemz-os");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      loadGemzOsStatus();
    };
    window.reloadFrontierFrame = () => {
      const fr = document.getElementById("frontier-iframe");
      const st = document.getElementById("frontier-frame-status");
      if (fr) fr.src = "http://127.0.0.1:8780/?embed=1&t=" + Date.now();
      if (st) st.textContent = "Mounted http://127.0.0.1:8780/?embed=1";
    };
    window.openFrontierApp = (maximize = false) => {
      openWin("win-frontier");
      if (maximize) {
        const w = document.getElementById("win-frontier");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      const fr = document.getElementById("frontier-iframe");
      if (fr && !fr.src) reloadFrontierFrame();
    };
    window.reloadLcbC68Bench = () => {
      const fr = document.getElementById("lcb-c68-iframe");
      const st = document.getElementById("lcb-c68-status");
      if (fr) fr.src = "/api/rome/cern/lcb-c68-workbench?t=" + Date.now();
      if (st) st.textContent = "Loaded /api/rome/cern/lcb-c68-workbench";
    };
    window.fetchLcbC68Receipts = async () => {
      const st = document.getElementById("lcb-c68-status");
      if (!IS_HTTP) return;
      try {
        const r = await fetch("/api/rome/cern/lcb-c68-receipts?byte=0x79");
        if (!r.ok) return;
        const d = await r.json();
        const rtl = (d.rtl_synthesis_and_lockstep || {}).verilator_c99_exhaustive_lockstep || {};
        const sym = d.sympy_proof_packet || {};
        const prb = d.live_c99_probe || {};
        if (st) {
          st.textContent = `SymPy ${sym.theorem_count || 0}/6 OK · RTL ${rtl.transitions_verified || 0} (0 err) · Yosys ${(d.rtl_synthesis_and_lockstep || {}).yosys_synthesis ? d.rtl_synthesis_and_lockstep.yosys_synthesis.length : 0} targets · 0x79 A_tau=${prb.a_tau} (${prb.gate_action})`;
        }
      } catch (_) {}
    };
    window.openLcbC68Workbench = (maximize = false) => {
      openWin("win-lcb-c68");
      if (maximize) {
        const w = document.getElementById("win-lcb-c68");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      const fr = document.getElementById("lcb-c68-iframe");
      if (fr && !fr.src) reloadLcbC68Bench();
      fetchLcbC68Receipts();
    };

    // --- K:\\CERN_PT2 Desk (CERN Boutique + GEM Archive + HELIOS + 1990 PT 2.0 + Unified Merger) ---
    window.setCernTab = (tab) => {
      ["overview", "protocols", "helios", "pt2", "merged", "exposure"].forEach(t => {
        const p = document.getElementById(`cern-pane-${t}`);
        const b = document.getElementById(`cern-tab-${t}`);
        if (p) p.style.display = (t === tab) ? "flex" : "none";
        if (b) b.classList.toggle("active", t === tab);
      });
      if (tab === "helios") {
        window.runCernHci();
      }
      if (tab === "pt2") window.loadPt2Desk();
      if (tab === "merged") window.loadMergedDesk();
      if (tab === "exposure") window.runCernDeepExposure(false);
    };

    window.openCernDesk = async (tab = "overview", maximize = false) => {
      openWin("win-cern");
      if (maximize) {
        const w = document.getElementById("win-cern");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      window.setCernTab(tab);
      if (!IS_HTTP) return;
      try {
        const r = await fetch("/api/rome/cern/status");
        if (!r.ok) return;
        const st = await r.json();
        const gs = (st.gem_archive && st.gem_archive.summary) || {};
        const cs = (st.cern_boutique && st.cern_boutique.summary) || {};
        document.getElementById("cern-status-pill").textContent =
          `CERN ${cs.inventoried_records || 0} files (100%) · GEM ${gs.total_files || 0} files · ${st.cern_boutique.preview_gallery_mounted ? "Drive RO Mounted" : "Offline Digest"}`;
        document.getElementById("cern-summary-cards").innerHTML = [
          ["CERN Boutique", `${cs.inventoried_records || 0} files (${cs.total_gib || 0} GiB)`],
          ["GEM Archive", `${gs.total_files || 0} files (${gs.total_gib || 0} GiB)`],
          ["GEM Binary Codecs", `${st.gem_archive.supported_formats || 15} Families · PTK 1.1->3.1`],
          ["PT 2.0 Merged", `${((st.pt2_decks||{}).decks||[]).length} Decks · ${((st.pt2_decks||{}).cern_plates||[]).length} .GEM Plates`],
        ].map(([k, v]) => `<div class="panel" style="padding:5px;"><div style="font-size:9.5px;opacity:0.8;">${svEsc(k)}</div><strong style="font-size:11.5px;">${svEsc(v)}</strong></div>`).join("");
        await window.searchCernDesk();
        if (tab === "pt2") await window.loadPt2Desk();
      } catch (_) {}
    };

    window.searchCernDesk = async () => {
      if (!IS_HTTP) return;
      const q = (document.getElementById("cern-q").value || "").trim();
      const cx = (document.getElementById("cern-cx").value || "").trim();
      try {
        const [fr, dr] = await Promise.all([
          fetch(`/api/rome/cern/findings?q=${encodeURIComponent(q)}`),
          fetch(`/api/rome/cern/docs?q=${encodeURIComponent(q)}&complexity=${encodeURIComponent(cx)}&limit=35`),
        ]);
        if (fr.ok) {
          const fd = await fr.json();
          document.getElementById("cern-findings-list").innerHTML = (fd.findings || []).map(f =>
            `<div style="padding:4px 0;border-bottom:1px solid #333;"><strong>[${svEsc(f.severity)}] ${svEsc(f.id)}</strong> (${svEsc(f.track)})<br><em>${svEsc(f.subsystem)}</em>: ${svEsc(f.summary)}</div>`
          ).join("") || "<em>No matching findings.</em>";
        }
        if (dr.ok) {
          const dd = await dr.json();
          document.getElementById("cern-docs-list").innerHTML = (dd.documents || []).map(d =>
            `<div style="padding:3px 0;border-bottom:1px solid #333;cursor:pointer;" onclick="previewCernDoc('${svEsc(d.image)}','${svEsc(d.title)}')"><strong>${svEsc(d.complexity)}/${svEsc(d.novelty)}</strong> [${svEsc(d.purpose)}] ${svEsc(d.title)}</div>`
          ).join("") || "<em>No matching classified documents.</em>";
        }
      } catch (_) {}
    };

    window.previewCernDoc = (imageRel, title) => {
      if (!IS_HTTP || !imageRel) return;
      const box = document.getElementById("cern-doc-preview-box");
      const img = document.getElementById("cern-doc-preview-img");
      const cap = document.getElementById("cern-doc-preview-cap");
      box.style.display = "block";
      img.src = `/api/rome/cern/preview?file=${encodeURIComponent(imageRel)}`;
      cap.textContent = `${title} (${imageRel})`;
    };

    window.onCernProtoChange = () => {
      const sel = document.getElementById("cern-proto");
      const inp = document.getElementById("cern-proto-in");
      if (!sel || !inp) return;
      const mode = sel.value;
      const toks = (inp.value || "").replace(/[,;]/g, " ").trim().split(/\\s+/).filter(Boolean);
      const hasByteHex = toks.some(t => parseInt(t, 16) > 15 || t.length > 1);
      if (mode === "star" && (!toks.length || hasByteHex)) {
        inp.value = "1 2 5 A C D 1 0 1 6 9 B A";
      } else if (mode === "lcb-felix" && (!toks.length || !hasByteHex)) {
        inp.value = "78 55, 72 AA, E1 95, 47 35, 6A 65, 47 A5, 65 2B";
      } else if (mode === "lcb" && (!toks.length || !hasByteHex)) {
        inp.value = "47 55, 72 AA, E1 95, 78 C5, 6A 65, 65 2B";
      }
      window.runCernDecode();
    };

    window.loadProtoPreset = (name) => {
      const sel = document.getElementById("cern-proto");
      const inp = document.getElementById("cern-proto-in");
      if (name === "star-identifiers") {
        sel.value = "star";
        inp.value = "1 2 5 A C D 1 0 1 6 9 B A";
      } else if (name === "lcb-felix-nominal") {
        sel.value = "lcb-felix";
        inp.value = "78 55, 72 AA, E1 95, 47 35, 6A 65, 47 A5, 65 2B";
      } else if (name === "lcb-seu-metacog") {
        sel.value = "lcb";
        inp.value = "47 55, 72 AA, 78 C5, 79 C5, 0F AA, FF 00";
      } else if (name === "lcb-recovery") {
        sel.value = "lcb";
        inp.value = "72 D1, 00 D2, FF 00, 78 63, 47 55, C6 93";
      } else {
        sel.value = "lcb";
        inp.value = "47 55, 72 AA, E1 95, 78 C5, 6A 65, 65 2B";
      }
      window.runCernDecode();
    };

    window.runCern7PillarMetacog = async () => {
      const pre = document.getElementById("cern-proto-out");
      if (pre) pre.textContent = "Evaluating 7-Pillar CERN Operational Metacognition (A_tau, Phi_4, K_band, D_K)...";
      try {
        const res = await fetch("/api/rome/cern/metacog");
        const data = await res.json();
        if (pre) pre.textContent = JSON.stringify(data, null, 2);
      } catch (err) {
        if (pre) pre.textContent = "Error: " + String(err);
      }
    };

    window.runCernMultiDetector = async () => {
      const pre = document.getElementById("cern-proto-out");
      if (pre) pre.textContent = "Evaluating Entry 041 Pillars 8-9 (DAQ Zero-Telemetry & 19-Subsystem Fleet D_19)...";
      try {
        const res = await fetch("/api/rome/cern/multidetector");
        const data = await res.json();
        if (pre) pre.textContent = JSON.stringify(data, null, 2);
      } catch (err) {
        if (pre) pre.textContent = "Error: " + String(err);
      }
    };

    window.runCernWaveCorpus = async () => {
      const pre = document.getElementById("cern-proto-out");
      if (pre) pre.textContent = "Evaluating Entry 045 Wave 2-5 (Trenz THM-91, Endeavour 625-Case THM-92, Total Brier THM-93)...";
      try {
        const res = await fetch("/api/rome/cern/wave-corpus");
        const data = await res.json();
        if (pre) pre.textContent = JSON.stringify(data, null, 2);
      } catch (err) {
        if (pre) pre.textContent = "Error: " + String(err);
      }
    };

    window.runCernFpgaRegmap = async () => {
      const pre = document.getElementById("cern-proto-out");
      if (pre) pre.textContent = "Evaluating Entry 050 (1,387 Xilinx .bit, 34 FELIX regmaps, 37 .ltx ILA, 15 CAEN IHEX, 8 BCC VHDL)...";
      try {
        const res = await fetch("/api/rome/cern/fpga-regmap");
        const data = await res.json();
        if (pre) pre.textContent = JSON.stringify(data, null, 2);
      } catch (err) {
        if (pre) pre.textContent = "Error: " + String(err);
      }
    };

    window.renderLcbAnomalyBadges = (data) => {
      const host = document.getElementById("cern-lcb-anomaly-badges");
      if (!host) return;
      const ab = data && data.anomaly_badges;
      if (!ab || !Array.isArray(ab.summary_badges)) {
        host.innerHTML = `<span style="padding:2px 7px;border-radius:999px;border:1px solid #334155;background:#111c33;color:#94a3b8;">STAR/Flink stream active (select LCB 8b/6b for live C_68 A_tau / Phi_4 anomaly badges)</span>`;
        return;
      }
      const sevStyle = (sev) => {
        const s = String(sev || "").toUpperCase();
        if (s === "ANOMALY") return "border:1px solid #ef4444;background:rgba(239,68,68,0.20);color:#fecaca;";
        if (s === "ESCALATED") return "border:1px solid #f59e0b;background:rgba(245,158,11,0.20);color:#fde68a;";
        return "border:1px solid #22c55e;background:rgba(34,197,94,0.18);color:#bbf7d0;";
      };
      const esc = (v) => String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
      const pills = ab.summary_badges.map((b) =>
        `<span title="${esc(b.detail)}" style="padding:2px 7px;border-radius:999px;font-weight:700;${sevStyle(b.severity)}">${esc(b.label)}: ${esc(b.value)}</span>`
      );
      const flagged = (ab.frame_badges || []).filter((fb) => fb.is_anomaly);
      if (flagged.length) {
        flagged.slice(0, 6).forEach((fb) => {
          const tip = `Frame ${fb.index} [${(fb.hex_pair || []).join(" ")}] ${fb.anomaly_code} | gate=${fb.decision_gate} | A_tau=${fb.a_tau} | Phi_4=${fb.phi4} | K_band=${fb.k_band}`;
          pills.push(`<span title="${esc(tip)}" style="padding:2px 7px;border-radius:999px;font-weight:700;${sevStyle(fb.severity)}">${esc(fb.badge_text)}</span>`);
        });
        if (flagged.length > 6) {
          pills.push(`<span style="color:#f59e0b;">+${flagged.length - 6} more</span>`);
        }
      } else {
        pills.push(`<span style="color:#86efac;">All ${ab.frame_count} frames nominal (A_tau=1, Phi_4=1.000)</span>`);
      }
      host.innerHTML = pills.join("");
    };

    window.drawCernProtocolCanvas = (data) => {
      const cv = document.getElementById("cern-proto-canvas");
      if (!cv) return;
      const ctx = cv.getContext("2d");
      const W = cv.width, H = cv.height;
      ctx.fillStyle = "#080c16";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#3b82f6";
      ctx.fillRect(0, 0, W * 0.34, 3);
      ctx.fillStyle = "#ec4899";
      ctx.fillRect(W * 0.66, 0, W * 0.34, 3);

      const isStar = String((data && data.protocol) || "").toUpperCase().includes("STAR") || Array.isArray(data && data.records);
      const items = isStar ? (data.records || []) : (data.frames || []);
      if (!items.length) {
        ctx.fillStyle = "#94a3b8";
        ctx.font = "12px monospace";
        ctx.fillText("Click STAR L0ID, LCB 2016, LCB Faults, or Decode to render live logic-analyzer waveform.", 16, H / 2);
        return;
      }

      const gx = 78, gw = W - gx - 14, cw = gw / items.length;
      ctx.font = "bold 11px monospace";
      ctx.fillStyle = "#f1f5f9";
      ctx.fillText(isStar ? `STAR/Flink LOGIC ANALYZER (${items.length} cycles)` : `LCB 8b/6b (${data.asic || "ABC"}) LOGIC ANALYZER (${items.length} frames)`, 12, 20);

      ctx.strokeStyle = "rgba(51,71,105,0.55)";
      ctx.lineWidth = 1;
      for (let i = 0; i <= items.length; i++) {
        const xx = gx + i * cw;
        ctx.beginPath(); ctx.moveTo(xx, 28); ctx.lineTo(xx, H - 10); ctx.stroke();
      }

      const drawWave = (label, yTop, wH, bits, color) => {
        ctx.font = "bold 10px monospace";
        ctx.fillStyle = bits.some(Boolean) ? color : "#64748b";
        ctx.fillText(label, 12, yTop + wH - 3);
        const yHi = yTop + 2, yLo = yTop + wH - 2;
        bits.forEach((b, i) => {
          if (b) { ctx.fillStyle = color + "33"; ctx.fillRect(gx + i * cw, yHi, cw, yLo - yHi); }
        });
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        bits.forEach((b, i) => {
          const x0 = gx + i * cw, x1 = x0 + cw, yy = b ? yHi : yLo;
          if (i === 0) { ctx.moveTo(x0, yLo); if (b) ctx.lineTo(x0, yHi); }
          else if (bits[i - 1] !== b) { ctx.lineTo(x0, yy); }
          ctx.lineTo(x1, yy);
        });
        if (bits[bits.length - 1]) ctx.lineTo(gx + bits.length * cw, yLo);
        ctx.stroke();
      };

      const drawBus = (label, y, bH, vals, colFn) => {
        ctx.font = "bold 10px monospace";
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(label, 12, y + bH - 4);
        let i = 0;
        while (i < vals.length) {
          let j = i + 1;
          while (j < vals.length && vals[j] === vals[i]) j++;
          const x0 = gx + i * cw + 2, x1 = gx + j * cw - 2, col = colFn(vals[i]);
          ctx.fillStyle = col + "2b";
          ctx.fillRect(x0, y, x1 - x0, bH);
          ctx.strokeStyle = col;
          ctx.lineWidth = 1.2;
          ctx.strokeRect(x0, y, x1 - x0, bH);
          ctx.fillStyle = "#f1f5f9";
          ctx.font = "bold 10px monospace";
          const txt = String(vals[i]);
          ctx.fillText(txt, x0 + Math.max(4, (x1 - x0 - ctx.measureText(txt).width) / 2), y + bH - 4);
          i = j;
        }
      };

      if (isStar) {
        ctx.font = "bold 10px monospace";
        ctx.fillStyle = "#94a3b8";
        ctx.fillText("SYMBOL", 12, 54);
        items.forEach((r, i) => {
          const s = r.symbol || {}, k = s.kind || "";
          const col = k === "pr" ? "#3b82f6" : (k === "lp" ? "#ec4899" : (k === "data" ? "#22c55e" : (k === "invalid" ? "#ef4444" : (k === "bcr" || k === "ls" ? "#22d3ee" : "#64748b"))));
          const sx = gx + i * cw + 2, sw = Math.max(8, cw - 4);
          ctx.fillStyle = col + "38";
          ctx.fillRect(sx, 32, sw, 32);
          ctx.strokeStyle = col;
          ctx.lineWidth = 1.3;
          ctx.strokeRect(sx, 32, sw, 32);
          ctx.fillStyle = "#f8fafc";
          ctx.font = "bold 10px monospace";
          const lbl = String(s.label || "?").replace("INVALID", "INV!").replace("DATA", "D");
          ctx.fillText(lbl, sx + Math.max(3, (sw - ctx.measureText(lbl).width) / 2), 45);
          ctx.fillStyle = "#cbd5e1";
          ctx.font = "9px monospace";
          const hx = `0x${s.hex || "?"}`;
          ctx.fillText(hx, sx + Math.max(3, (sw - ctx.measureText(hx).width) / 2), 59);
        });
        drawBus("MODE", 70, 18, items.map(r => r.mode || "null"), v => v === "PR" ? "#3b82f6" : (v === "LP" ? "#ec4899" : "#64748b"));
        drawBus("SYM_CNT", 92, 18, items.map(r => String(r.symbol_count)), v => v === "3" ? "#ec4899" : (v === "0" ? "#64748b" : "#22d3ee"));
        drawBus("L0ID", 114, 18, items.map(r => `${r.l0id} (0x${Number(r.l0id || 0).toString(16).toUpperCase().padStart(2, "0")})`), v => v.startsWith("0 ") ? "#64748b" : (v.includes("165") || v.includes("90") ? "#22c55e" : "#22d3ee"));
        drawWave("IDLE", 138, 16, items.map(r => !!r.idle), "#94a3b8");
        drawWave("BCR", 158, 16, items.map(r => !!r.bcr), "#22d3ee");
        drawWave("ERROR", 178, 16, items.map(r => !!r.error), "#ef4444");
        drawWave("VALID", 198, 16, items.map(r => !!r.valid), "#ec4899");
      } else {
        const ab = (data && data.anomaly_badges) || null;
        const fbMap = {};
        if (ab && Array.isArray(ab.frame_badges)) {
          ab.frame_badges.forEach((fb) => { fbMap[fb.index] = fb; });
        }
        const getMc = (f, i) => f.metacog || fbMap[f.index != null ? f.index : i] || null;
        const anomCount = ab ? ab.anomaly_count : items.filter((f, i) => {
          const mc = getMc(f, i);
          return (mc && mc.is_anomaly) || (f.errors && f.errors.length) || String(f.status || "").includes("error");
        }).length;
        const tauNum = Number((data && data.tau) != null ? data.tau : ((ab && ab.tau) != null ? ab.tau : 0.12));
        const topBadgeTxt = ab
          ? (ab.anomaly_count > 0
              ? `ANOMALY ${ab.anomaly_count}/${ab.frame_count} | max A_${tauNum.toFixed(2)}=${ab.max_a_tau} | min Phi4=${Number(ab.min_phi4).toFixed(3)}`
              : `NOMINAL ${ab.commit_count}/${ab.frame_count} | A_${tauNum.toFixed(2)}=1 | Phi4=${Number(ab.min_phi4).toFixed(3)}`)
          : `LCB 8b/6b | anom=${anomCount}/${items.length}`;
        const topBadgeCol = (ab && ab.stream_severity === "ANOMALY") ? "#ef4444" : ((ab && ab.stream_severity === "ESCALATED") || anomCount > 0 ? "#f59e0b" : "#22c55e");
        ctx.font = "bold 10px monospace";
        const tbw = ctx.measureText(topBadgeTxt).width + 14;
        const tbx = Math.max(320, W - 14 - tbw);
        ctx.fillStyle = topBadgeCol + "2e";
        ctx.fillRect(tbx, 7, tbw, 17);
        ctx.strokeStyle = topBadgeCol;
        ctx.lineWidth = 1.2;
        ctx.strokeRect(tbx, 7, tbw, 17);
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(topBadgeTxt, tbx + 7, 19);

        // Subtle anomaly column tint + per-frame A_tau / Phi_4 anomaly badge pills
        items.forEach((f, i) => {
          const mc = getMc(f, i);
          const sev = mc ? mc.severity : (((f.errors && f.errors.length) || String(f.status || "").includes("error")) ? "ANOMALY" : "NOMINAL");
          const bcol = sev === "ANOMALY" ? "#ef4444" : (sev === "ESCALATED" ? "#f59e0b" : "#22c55e");
          if (sev === "ANOMALY" || sev === "ESCALATED") {
            ctx.fillStyle = bcol + "1a";
            ctx.fillRect(gx + i * cw, 28, cw, H - 38);
          }
          const bx = gx + i * cw + 3, bw = Math.max(12, cw - 6);
          ctx.fillStyle = bcol + "33";
          ctx.fillRect(bx, 30, bw, 15);
          ctx.strokeStyle = bcol;
          ctx.lineWidth = 1.1;
          ctx.strokeRect(bx, 30, bw, 15);
          ctx.fillStyle = "#f8fafc";
          ctx.font = "bold 9px monospace";
          const btxt = mc
            ? (mc.severity === "ANOMALY" ? `ABST A=${mc.a_tau}` : (mc.severity === "ESCALATED" ? `SEU A=${mc.a_tau}` : `OK A=${mc.a_tau}`))
            : (sev === "ANOMALY" ? "ERR" : "OK");
          ctx.fillText(btxt, bx + Math.max(3, (bw - ctx.measureText(btxt).width) / 2), 41);
        });
        ctx.font = "bold 10px monospace";
        ctx.fillStyle = "#94a3b8";
        ctx.fillText("BADGE", 12, 41);

        ctx.fillText("FRAME", 12, 68);
        items.forEach((f, i) => {
          const syms = f.symbols || [{}, {}];
          const st = String(f.status || "");
          const hasErr = (f.errors && f.errors.length) || st.includes("error");
          const col = hasErr ? "#ef4444" : (st.startsWith("command") ? "#ec4899" : (st === "timing" ? "#3b82f6" : (st === "fast-command" ? "#22d3ee" : "#64748b")));
          const sx = gx + i * cw + 3, sw = Math.max(12, cw - 6);
          ctx.fillStyle = col + "38";
          ctx.fillRect(sx, 48, sw, 32);
          ctx.strokeStyle = col;
          ctx.lineWidth = 1.2;
          ctx.strokeRect(sx, 48, sw, 32);
          ctx.fillStyle = "#f8fafc";
          ctx.font = "bold 10px monospace";
          const pl = `${syms[0].label || "?"}+${syms[1].label || "?"}`;
          ctx.fillText(pl, sx + Math.max(4, (sw - ctx.measureText(pl).width) / 2), 62);
          ctx.fillStyle = "#cbd5e1";
          ctx.font = "9px monospace";
          const hl = `${syms[0].hex || "??"} ${syms[1].hex || "??"}`;
          ctx.fillText(hl, sx + Math.max(4, (sw - ctx.measureText(hl).width) / 2), 75);
        });
        drawBus("STATUS", 84, 18, items.map(f => String(f.status || "-")), v => v.includes("error") ? "#ef4444" : (v.startsWith("command") ? "#ec4899" : (v === "timing" ? "#3b82f6" : "#64748b")));
        drawBus("A_tau", 106, 18, items.map((f, i) => { const mc = getMc(f, i); return mc ? `A=${mc.a_tau}` : "-"; }), v => v === "A=1" ? "#22c55e" : (v === "A=0" ? "#ef4444" : (v.startsWith("A=") ? "#f59e0b" : "#64748b")));
        drawBus("Phi_4", 128, 18, items.map((f, i) => { const mc = getMc(f, i); return mc ? `${Number(mc.phi4).toFixed(3)}` : "-"; }), v => { const n = parseFloat(v); return isNaN(n) ? "#64748b" : (n >= 0.55 ? "#22c55e" : (n < 0.20 ? "#ef4444" : "#f59e0b")); });
        drawBus("TAG", 150, 18, items.map(f => f.tag == null ? "-" : `tag=${f.tag}`), v => v === "-" ? "#64748b" : "#22d3ee");
        drawWave("BCR", 174, 16, items.map(f => !!f.bcr), "#22d3ee");
        drawWave("L0A", 194, 16, items.map(f => !!f.l0a_map), "#3b82f6");
        drawWave("CMD", 214, 16, items.map(f => String(f.status || "").startsWith("command") || String(f.status || "").startsWith("fast")), "#ec4899");
        drawWave("ANOM/ERR", 234, 16, items.map((f, i) => { const mc = getMc(f, i); return !!((mc && mc.is_anomaly) || (f.errors && f.errors.length) || String(f.status || "").includes("error")); }), "#ef4444");
      }
    };

    window.runCernDecode = async () => {
      if (!IS_HTTP) return;
      const proto = document.getElementById("cern-proto").value;
      const inp = document.getElementById("cern-proto-in").value;
      const asic = (document.getElementById("cern-lcb-asic") || {}).value || "ABC";
      const hccId = Number((document.getElementById("cern-lcb-hcc-id") || {}).value || 5);
      const tauVal = Number((document.getElementById("cern-lcb-tau") || {}).value || 0.12);
      const r = await fetch(`/api/rome/cern/decode?proto=${encodeURIComponent(proto)}&input=${encodeURIComponent(inp)}&asic=${encodeURIComponent(asic)}&hcc_id=${encodeURIComponent(hccId)}&tau=${encodeURIComponent(tauVal)}`);
      const data = await r.json();
      if (r.ok && !data.error) {
        window.renderLcbAnomalyBadges(data);
        window.drawCernProtocolCanvas(data);
      }
      document.getElementById("cern-proto-out").textContent = JSON.stringify(data, null, 2);
    };

    window.exportCernProtocolVisual = async () => {
      if (!IS_HTTP) return;
      const proto = document.getElementById("cern-proto").value;
      const inp = document.getElementById("cern-proto-in").value;
      const pill = document.getElementById("cern-status-pill");
      if (pill) pill.textContent = "Exporting PNG/PDF/VDI/SVG/.GEM/PT2...";
      const r = await fetch(`/api/rome/cern/protocol-export?proto=${encodeURIComponent(proto)}&input=${encodeURIComponent(inp)}`);
      const d = await r.json();
      if (pill) pill.textContent = d.ok ? `Exported ${d.protocol} (VDI bit_exact=${d.vdi_verification.meta_replay_bit_exact} | PT2 ${d.pt2_verification.deck_name}.PTP)` : `Export err: ${d.error}`;
      document.getElementById("cern-proto-out").textContent = JSON.stringify(d, null, 2);
    };

    window.runCernAuditBench = async () => {
      if (!IS_HTTP) return;
      const pill = document.getElementById("helios-mode-pill");
      const meta = document.getElementById("helios-meta");
      if (pill) pill.textContent = "Running Operational Metacognition + 4-Pillar Bench...";
      const r = await fetch("/api/rome/cern/audit-bench?crossings=16");
      const d = await r.json();
      const p1 = d.pillar_1_helios_physics || {};
      const p2 = d.pillar_2_lcb_k3_hdl_witness || {};
      const p4 = d.pillar_4_real_itk_and_self_telemetry || {};
      const pm = d.operational_metacognition_a_tau || {};
      if (pill) pill.textContent = d.ok ? "Audit Bench: ALL PILLARS + A_tau PASS" : "Audit Bench: CHECK";
      if (meta) {
        meta.textContent = [
          `OPERATIONAL METACOGNITION & CERN AUDIT BENCH (${d.ok ? "PASS" : "CHECK"})`,
          `Formula : ${pm.formula_ascii || "A_tau(p) = sum 1[p(x) > tau]"}`,
          `SHA-384 : ${String(d.receipt_sha384 || "").slice(0, 32)}...`,
          "",
          `[A_tau / Phi_4 / K_band] (tau=${pm.tau || 0.12}, exact knot err=${pm.exact_sorted_knot_max_abs_err}):`,
          `    Clean HELIOS  : mean A_tau=${(pm.clean_helios||{}).mean_a_tau} | Phi_4=${(pm.clean_helios||{}).mean_phi4} | K_band=${(pm.clean_helios||{}).mean_k_band}`,
          `    ITk Stress    : mean A_tau=${(pm.fault_stress_helios||{}).mean_a_tau} | Phi_4=${(pm.fault_stress_helios||{}).mean_phi4} | K_band=${(pm.fault_stress_helios||{}).mean_k_band}`,
          `    Option Shift  : Delta A_tau=${pm.option_shift_delta_a_tau} | Delta Phi_4=${pm.sharpness_drop_delta_phi4}`,
          `    D_JS vs GEM   : Clean=${(((pm.kloster_jensen_divergence||{}).clean_twin_vs_live_gem)||{}).d_js_nats} -> Fault=${(((pm.kloster_jensen_divergence||{}).fault_twin_vs_live_gem)||{}).d_js_nats} nats`,
          "",
          `[1] HELIOS EXACT ANALYTIC PHYSICS (${p1.crossings_audited} crossings + 1..8T):`,
          `    HCI err=${(p1.hci_helios_twin||{}).max_hit_pos_err_mm} mm | Legacy err=${(p1.legacy_cern_helios||{}).max_hit_pos_err_mm} mm (< 0.0755 mm ITk pitch)`,
          `    Photon Si hits: HCI=${(p1.hci_helios_twin||{}).photon_tracker_hits} | Legacy=${(p1.legacy_cern_helios||{}).photon_tracker_hits} | Recoil MET=${(p1.recoil_balanced_check||{}).missing_et_gev} GeV`,
          "",
          `[2] LCB_DECODER.VHD k3_in_progress FORMAL WITNESS:`,
          `    Static: decl=${JSON.stringify((p2.static_analysis||{}).declaration_lines)} <=0:${JSON.stringify((p2.static_analysis||{}).drivers_low_0_lines)} <=1:${JSON.stringify((p2.static_analysis||{}).drivers_high_1_lines)} read=${JSON.stringify((p2.static_analysis||{}).guarded_read_1_lines)}`,
          `    RTL Sim: Original ${(p2.rtl_simulation||{}).original_delivered} delivered (${(p2.rtl_simulation||{}).original_drop_rate_pct}% dropped) -> Patched ${(p2.rtl_simulation||{}).patched_delivered} (100%)`,
          "",
          `[4] REAL ATLAS ITk & LIVE GEM:`,
          `    ABCNx10 active=${(p4.cern_real||{}).active_channels} stuck=${(p4.cern_real||{}).stuck_or_dead_channels} | PCAP pkts=${(p4.cern_real||{}).pcap_packet_count} gaps=${(p4.cern_real||{}).pcap_gap_count}`,
          `    Scorecard PNG: ${(d.artifacts||{}).scorecard_png}`,
        ].join("\\n");
      }
    };

    window.runLcbLlmWire = async (injectFault = false) => {
      if (!IS_HTTP) return;
      const tauVal = Number((document.getElementById("cern-lcb-tau") || {}).value || 0.12);
      const r = await fetch(`/api/rome/cern/lcb-llm?limit=10&tau=${encodeURIComponent(tauVal)}&inject_fault=${injectFault ? 1 : 0}`);
      const d = await r.json();
      if (!d.ok) {
        document.getElementById("cern-proto-out").textContent = "LCB LLM Wire Codec error: " + (d.error || "unavailable");
        return;
      }
      const sel = document.getElementById("cern-proto");
      const inp = document.getElementById("cern-proto-in");
      if (sel) sel.value = "lcb";
      if (inp && d.wire_input) inp.value = d.wire_input;
      const cb = d.codebook_proof || {};
      const eq = d.equations || {};
      const ms = d.metacognition_summary || {};
      const st = ms.semantic_totals || {};
      const l2 = d.layer2_c99_policy || {};
      const ex65 = l2.exhaustive_65536 || {};
      const hdr = [
        `=== LAYER 1+2: OPERATIONAL METACOGNITION -> LCB 8b/6b -> C99/RTL HALBWACHS POLICY FSM (${d.session_id}) ===`,
        `Eq 1 (A_tau): ${eq.accessible_volume || "A_tau(p) = |{x in X : p(x) > tau}| = sum 1[p(x) > tau]"}`,
        `Eq 2 (K_phi): ${eq.kloster_functional || "K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau)"}  |  Phi_4 = M_4^(1/4)`,
        `Metacog    : tau=${ms.tau ?? tauVal} | mean A_tau=${ms.mean_a_tau ?? "n/a"} | mean Phi_4=${ms.mean_phi4 ?? "n/a"} | mean M2^(1/2)=${ms.mean_m2_root ?? "n/a"} | mean H=${ms.mean_shannon_h_bits ?? "n/a"} bits`,
        `Semantic A : A_refusal=${st.a_refusal ?? 0} + A_compliance=${st.a_compliance ?? 0} + A_neutral=${st.a_neutral ?? 0} | narrowing_alerts=${ms.unjustified_narrowing_count ?? 0} | engine=${ms.engine || "kloster_calculus"}`,
        `Codebook   : ${cb.unique_symbols || 68} symbols (all popcount==4: ${cb.all_popcount_4}) | 1-bit flip catch: ${cb.single_bit_flips_detected || 544}/${cb.single_bit_flips_tested || 544} (100.0%)`,
        `Layer 2 C99: native=${l2.native_c99} | 65,536-pair lockstep=${ex65.ok} (${ex65.valid_wire_pairs || 4360} valid / ${ex65.error_wire_pairs || 61176} err, digest=${ex65.digest_hex || "0x780111AF"}) | mask=${l2.constitutional_mask || "0x09"}`,
        `Layer 2 FSM: final=${l2.final_state || "n/a"} (cap=${l2.final_cap_mask || "0x00"}) | commits=${l2.commits_total ?? 0} holds=${l2.holds_total ?? 0} vetoes=${l2.vetoes_total ?? 0} wire_err=${l2.wire_errors_total ?? 0} | STAR ACK: ${l2.star_ack_stream || "-"}`,
        d.fault_injection && d.fault_injection.injected
          ? `Fault Test : 1-bit flip frame[${d.fault_injection.frame_index}] ${d.fault_injection.original_hex}(w=${d.fault_injection.original_popcount}) -> ${d.fault_injection.corrupted_hex}(w=${d.fault_injection.corrupted_popcount}) | detected_0_cycle=${d.fault_detected_zero_cycle}`
          : `Fault Test : clean nominal wire (0 bit flips injected) | roundtrip_exact=${d.roundtrip_exact_matches}/${d.frame_count}`,
        `SHA-384    : ${String(d.receipt_sha384 || "").slice(0, 32)}...`,
        "",
        "Idx  Hex    (w)   Layer-1 Control Role     A   dA  Phi_4    Layer-2 C99 FSM (pre->next)      Cap   STAR  Item",
        "--------------------------------------------------------------------------------------------------------------------------",
      ];
      const l2Steps = l2.steps || [];
      const rows = (d.frames || []).map((fr, i) => {
        const m = (d.mappings || [])[i] || {};
        const mc = m.metacognition || {};
        const s2 = l2Steps[i] || {};
        const h0 = ((fr.symbols || [])[0] || {}).hex || (m.hex_pair || ["??", "??"])[0];
        const h1 = ((fr.symbols || [])[1] || {}).hex || (m.hex_pair || ["??", "??"])[1];
        const w0 = parseInt(h0, 16).toString(2).replace(/0/g, "").length;
        const w1 = parseInt(h1, 16).toString(2).replace(/0/g, "").length;
        const aStr = mc.a_tau != null ? String(mc.a_tau) : "-";
        const dStr = mc.a_tau != null ? (mc.delta_a_tau >= 0 ? "+" + mc.delta_a_tau : String(mc.delta_a_tau)) : "-";
        const p4Str = mc.phi4_m4_root != null ? Number(mc.phi4_m4_root).toFixed(4) : "-";
        const fsmStr = s2.pre_state ? `${s2.pre_state}->${s2.next_state}` : "-";
        const errTag = (fr.errors && fr.errors.length) ? ` [ERR: ${fr.errors.join("; ")}]` : "";
        return `[${String(i).padStart(2)}]  ${h0} ${h1}  (${w0},${w1})  ${String(m.control_role || "").padEnd(23)}  ${aStr.padStart(2)}  ${dStr.padStart(2)}  ${p4Str.padStart(6)}   ${fsmStr.padEnd(31)}  ${String(s2.cap_mask || "-").padEnd(4)}  ${String(s2.star_ack_hex || "-").padStart(4)}  ${m.item_id || ""}${errTag}`;
      });
      document.getElementById("cern-proto-out").textContent = hdr.concat(rows).join("\\n");
      window.renderLcbAnomalyBadges(d);
      window.drawCernProtocolCanvas(d);
      logAES(100, 16, [16, d.frame_count || 0, (d.error_frame_indices || []).length, 0, 0]);
    };

    window.runLcbDualVoter = async () => {
      if (!IS_HTTP) return;
      const tauVal = Number((document.getElementById("cern-lcb-tau") || {}).value || 0.12);
      const r = await fetch(`/api/rome/cern/lcb-consensus?limit=10&tau=${encodeURIComponent(tauVal)}`);
      const d = await r.json();
      if (!d.ok) {
        document.getElementById("cern-proto-out").textContent = "Dual-Peer Hardware Voter error: " + (d.error || "unavailable");
        return;
      }
      const hdr = [
        `=== LAYER 3B: 2-CHANNEL CROSS-FAMILY LCB 8b/6b HARDWARE CONSENSUS VOTER (${d.session_id}) ===`,
        `Peers      : A=${d.peer_a_name}  vs  B=${d.peer_b_name}  (tau=${d.tau})`,
        `RTL Core   : ${d.rtl_module} (bit-exact lockstep with freestanding 3,122 B C99 dri_lcb_8b6b.c)`,
        `Outcome    : steps=${d.step_count} | discordant=${d.discordant_steps} | overconfident_caught=${d.overconfident_caught_steps} | final=${d.final_consensus_state} (cap=${d.final_consensus_cap_mask})`,
        `STAR ACK   : ${d.consensus_star_ack_stream}`,
        `SHA-384    : ${String(d.receipt_sha384 || "").slice(0, 32)}...`,
        "",
        "Idx  Item          Peer A (Hex / State)        Peer B (Hex / State)        Voter State   Cap   STAR  Flags",
        "--------------------------------------------------------------------------------------------------------------------",
      ];
      const rows = (d.steps || []).map(s => {
        const pa = `${s.peer_a.hex} ${s.peer_a.state}`;
        const pb = `${s.peer_b.hex} ${s.peer_b.state}`;
        const flags = [s.discordant ? "DISCORD" : "", s.overconfident_caught ? "OVERCONF_CAUGHT" : ""].filter(Boolean).join(",") || "AGREE";
        return `[${String(s.index).padStart(2)}]  ${String(s.item_id).padEnd(12)}  ${pa.padEnd(26)}  ${pb.padEnd(26)}  ${String(s.consensus_state).padEnd(12)}  ${s.consensus_cap_mask}  ${s.consensus_star_ack.padStart(4)}  ${flags}`;
      });
      document.getElementById("cern-proto-out").textContent = hdr.concat(rows).join("\\n");
      logAES(101, 17, [17, d.step_count || 0, d.overconfident_caught_steps || 0, 0, 0]);
    };

    window.runLcbFullLayer = async (kind) => {
      if (!IS_HTTP) return;
      const pre = document.getElementById("cern-proto-out");
      const img = document.getElementById("cern-vdi-scope-img");
      const aud = document.getElementById("cern-bell202-audio");
      if (img) img.style.display = "none";
      if (aud) { aud.pause(); aud.style.display = "none"; }
      if (pre) pre.textContent = `Running LCB layer [${kind}]...`;
      const isPost = (kind === "live-dual" || kind === "ebpf-couple" || kind === "live-vlm" || kind === "live-jury9");
      const tauVal = Number((document.getElementById("cern-lcb-tau") || {}).value || 0.12);
      const url = `/api/rome/cern/lcb-${kind}`;
      const r = await fetch(url, isPost ? {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(
          kind === "ebpf-couple"
            ? { wire_cap_mask: "0x00", restore_via_2x_bcr: true }
            : { tau: tauVal, max_tokens: 3, push_bar0: true }
        ),
      } : {});
      const d = await r.json();
      if (!d.ok) {
        if (pre) pre.textContent = `Layer ${kind} error: ` + (d.error || "failed");
        return;
      }
      if (kind === "vdi-scope" && d.png_data_uri && img) {
        img.src = d.png_data_uri;
        img.style.display = "block";
      }
      if (kind === "bell202" && d.wav_data_uri && aud) {
        aud.src = d.wav_data_uri;
        aud.style.display = "block";
        aud.play().catch(() => {});
      }
      const slim = Object.assign({}, d);
      if (slim.png_data_uri) slim.png_data_uri = `[inline PNG ${d.png_bytes} B sha384=${d.png_sha384}]`;
      if (slim.wav_data_uri) slim.wav_data_uri = `[inline Bell 202 WAV ${d.wav_bytes} B sha384=${d.wav_sha384}]`;
      if (pre) pre.textContent = JSON.stringify(slim, null, 2);
      logAES(102, 18, [18, 1, 0, 0, 0]);
    };

    window.pushLcbStreamToBar0 = async () => {
      if (!IS_HTTP) return;
      const tauVal = Number((document.getElementById("cern-lcb-tau") || {}).value || 0.12);
      const r = await fetch("/api/rome/cern/lcb-bar0-push", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ limit: 8, tau: tauVal }),
      });
      const d = await r.json();
      const pre = document.getElementById("cern-proto-out");
      if (!d.ok) {
        if (pre) pre.textContent = "BAR0 Push error: " + (d.error || "failed");
        return;
      }
      const l2 = d.layer2_c99_policy || {};
      const br = d.bar0_ring || {};
      if (pre) {
        pre.textContent = [
          "=== LAYER 3A: LIVE ZERO-TEXT LCB 8b/6b -> 4,160 B BAR0 MMAP RING PUSH ===",
          `BAR0 Slots Pushed : ${l2.bar0_slots_pushed ?? 0} x 40 B zero-text binary payloads`,
          `BAR0 Ring State   : magic=${br.magic || "0x44524931"} | depth=${br.depth ?? "?"} | dropped=${br.dropped_count ?? 0} | lease=${br.lease_state || "ACTIVE"}`,
          `C99 FSM Final     : ${l2.final_state} (cap=${l2.final_cap_mask}) | STAR ACK stream: ${l2.star_ack_stream}`,
          `SHA-384 Receipt   : ${String(d.receipt_sha384 || "").slice(0, 32)}...`,
          "",
          "40-Byte Binary BAR0 Slot Payloads (first 24 B hex, zero strings):",
          ...(l2.steps || []).map((s, i) => `  [${i}] wire=${s.b0} ${s.b1} -> ${s.pre_state}->${s.next_state} cap=${s.cap_mask} ack=${s.star_ack_hex} bar0=${s.bar0_payload_hex}`),
        ].join("\\n");
      }
      logAES(101, 18, [18, l2.bar0_slots_pushed || 0, 0, 0, 0]);
    };

    let cernHciMode = "live_gem";
    let cernHciTotal = 1;
    window.setCernHciMode = (mode) => {
      const valid = ["live_gem", "entry040", "cern_real", "helios_twin"];
      cernHciMode = valid.includes(mode) ? mode : "live_gem";
      valid.forEach(m => {
        const b = document.getElementById(`hci-mode-${m}`);
        if (b) b.classList.toggle("active", m === cernHciMode);
      });
      const cs = document.getElementById("helios-controls-synth");
      if (cs) cs.style.display = (cernHciMode === "helios_twin") ? "inline-flex" : "none";
      const inp = document.getElementById("helios-cross");
      if (inp) inp.value = 0;
      window.runCernHci();
    };
    window.setHeliosMode = (mode) => {
      window.setCernHciMode(mode === "llm" ? "live_gem" : (mode === "synth" ? "helios_twin" : mode));
    };
    window.stepCernHci = (delta) => {
      const inp = document.getElementById("helios-cross");
      const cur = Number((inp && inp.value) || 0);
      const nxt = Math.max(0, Math.min(Math.max(0, cernHciTotal - 1), cur + delta));
      if (inp) inp.value = nxt;
      window.runCernHci();
    };
    window._heliosCanvasGeom = { tracks: [], hits: [], tau: 0.12 };
    window._bindHeliosCanvasHover = () => {
      const cv = document.getElementById("helios-canvas");
      if (!cv || cv.dataset.hoverBound) return;
      cv.dataset.hoverBound = "1";
      cv.addEventListener("mousemove", (ev) => {
        const ro = document.getElementById("helios-hover-readout");
        const geom = window._heliosCanvasGeom || { tracks: [], hits: [], tau: 0.12 };
        if (!ro || !geom.tracks.length) return;
        const rect = cv.getBoundingClientRect();
        const sx = (ev.clientX - rect.left) * (cv.width / Math.max(1, rect.width));
        const sy = (ev.clientY - rect.top) * (cv.height / Math.max(1, rect.height));
        let bestHit = null, bestHd = 16;
        for (const h of geom.hits) {
          const d = Math.hypot(sx - h.x, sy - h.y);
          if (d < bestHd) { bestHd = d; bestHit = h; }
        }
        if (bestHit) {
          ro.style.color = bestHit.col;
          ro.textContent = `HIT ${bestHit.track_id} @ L${bestHit.layer_index} (${bestHit.subsystem}) | ch=${bestHit.channel} adc=${bestHit.adc} link=L${String(bestHit.link).padStart(2, "0")} | ${bestHit.summary}`;
          return;
        }
        let bestTr = null, bestTd = 34;
        for (const t of geom.tracks) {
          const d = Math.hypot(sx - t.lx, sy - t.ly);
          if (d < bestTd) { bestTd = d; bestTr = t; }
        }
        if (bestTr) {
          ro.style.color = bestTr.col;
          ro.textContent = `${bestTr.summary}`;
        } else {
          ro.style.color = "#94a3b8";
          ro.textContent = `tau=${Number(geom.tau || 0.12).toFixed(2)} | Hover over any detector hit dot or track callout to inspect per-layer hits, pT share, A_tau, and Phi_4.`;
        }
      });
      cv.addEventListener("mouseleave", () => {
        const ro = document.getElementById("helios-hover-readout");
        const geom = window._heliosCanvasGeom || { tau: 0.12 };
        if (ro) {
          ro.style.color = "#94a3b8";
          ro.textContent = `tau=${Number(geom.tau || 0.12).toFixed(2)} | Hover over any detector hit dot or track callout to inspect per-layer hits, pT share, A_tau, and Phi_4.`;
        }
      });
    };

    window.renderHeliosMetacogBadges = (ab, tauVal) => {
      const box = document.getElementById("helios-metacog-badges");
      if (!box) return;
      if (!ab || !Array.isArray(ab.summary_badges)) {
        box.innerHTML = `<span style="padding:2px 6px;border-radius:999px;border:1px solid #334155;background:#111c33;color:#94a3b8;">A_${Number(tauVal || 0.12).toFixed(2)} / Phi_4 telemetry unavailable</span>`;
        return;
      }
      const sevStyle = (sev) => {
        const s = String(sev || "").toUpperCase();
        if (s === "ANOMALY") return "border:1px solid #ef4444;background:rgba(239,68,68,0.18);color:#fecaca;font-weight:700;";
        if (s === "ESCALATED") return "border:1px solid #f59e0b;background:rgba(245,158,11,0.18);color:#fde68a;font-weight:700;";
        return "border:1px solid #10b981;background:rgba(16,185,129,0.16);color:#a7f3d0;font-weight:700;";
      };
      const pills = ab.summary_badges.map(b =>
        `<span title="${svEsc(b.detail || "")}" style="padding:2px 7px;border-radius:999px;${sevStyle(b.severity)}">${svEsc(b.label)}: ${svEsc(b.value)}</span>`
      ).join("");
      const domTracks = (ab.track_badges || []).filter(tb => tb.above_tau);
      const flaggedTracks = (ab.track_badges || []).filter(tb => tb.severity !== "NOMINAL");
      let tail = "";
      if (flaggedTracks.length > 0) {
        const txt = flaggedTracks.slice(0, 3).map(tb => `${tb.track_id}(${tb.gate_state})`).join(" | ");
        tail = `<span style="color:#fda4af;margin-left:4px;">Flagged: ${svEsc(txt)}${flaggedTracks.length > 3 ? ` (+${flaggedTracks.length - 3})` : ""}</span>`;
      } else if (domTracks.length > 0) {
        const txt = domTracks.slice(0, 4).map(tb => `${tb.track_id} ${Number(tb.share_pct || 0).toFixed(0)}%`).join(" · ");
        tail = `<span style="color:#93c5fd;margin-left:4px;">&gt;tau(${Number(ab.tau || tauVal || 0.12).toFixed(2)}): ${svEsc(txt)}</span>`;
      }
      box.innerHTML = pills + tail;
    };

    window.runCernHci = async () => {
      if (!IS_HTTP) return;
      window._bindHeliosCanvasHover();
      const idx = Math.max(0, Number((document.getElementById("helios-cross") || {}).value || 0));
      const seed = Number((document.getElementById("helios-seed") || {}).value || 20261106);
      const field = Number((document.getElementById("helios-field") || {}).value || 2.0);
      const tau = Math.max(0.02, Math.min(0.80, Number((document.getElementById("helios-tau") || {}).value || 0.12)));
      const recoil = !!(document.getElementById("helios-recoil") && document.getElementById("helios-recoil").checked);
      const fault = !!(document.getElementById("helios-fault") && document.getElementById("helios-fault").checked);
      const r = await fetch(`/api/rome/cern/hci?mode=${encodeURIComponent(cernHciMode)}&index=${idx}&seed=${seed}&field=${field}&tau=${tau.toFixed(2)}&recoil=${recoil ? 1 : 0}&fault=${fault ? 1 : 0}`);
      if (!r.ok) return;
      const fr = await r.json();
      cernHciTotal = Math.max(1, Number(fr.total_frames || 1));
      const ab = (fr.metrics && fr.metrics.anomaly_badges) ? fr.metrics.anomaly_badges : null;
      window.renderHeliosMetacogBadges(ab, tau);
      const pill = document.getElementById("helios-mode-pill");
      const cTitle = document.getElementById("helios-canvas-title");
      if (pill) pill.textContent = `Mode: ${fr.mode_label} (${fr.index + 1}/${fr.total_frames})`;
      if (cTitle) cTitle.textContent = `${fr.title}`;

      const cv = document.getElementById("helios-canvas");
      const ctx = cv.getContext("2d");
      const W = cv.width, H = cv.height;
      const hdrH = 30, legH = 22;
      const cx = W / 2, cy = hdrH + (H - hdrH - legH) / 2;
      const maxR = Math.min(W - 96, H - hdrH - legH - 44) * 0.48;

      ctx.fillStyle = "#070c16";
      ctx.fillRect(0, 0, W, H);

      // Rule-of-3 top optical accent strip (Blue | Obsidian | Pink)
      ctx.fillStyle = "rgba(59,130,246,0.9)";
      ctx.fillRect(0, 0, W * 0.34, 2.5);
      ctx.fillStyle = "rgba(236,72,153,0.9)";
      ctx.fillRect(W * 0.66, 0, W * 0.34, 2.5);

      // Top-left zone guide & top-right live A_tau / Phi_4 HUD pill
      ctx.font = "bold 9px monospace";
      ctx.fillStyle = "rgba(148,163,184,0.88)";
      ctx.fillText("L1-4 Trk · L5-6 ECAL · L7-8 HCAL/Mu", 10, 18);

      if (ab && ab.canvas_pill_text) {
        const sev = String(ab.frame_severity || "NOMINAL").toUpperCase();
        const pCol = sev === "ANOMALY" ? "#ef4444" : (sev === "ESCALATED" ? "#f59e0b" : "#10b981");
        const pBg = sev === "ANOMALY" ? "rgba(239,68,68,0.18)" : (sev === "ESCALATED" ? "rgba(245,158,11,0.18)" : "rgba(16,185,129,0.16)");
        const pTxt = String(ab.canvas_pill_text);
        ctx.font = "bold 9.5px monospace";
        const tw = ctx.measureText(pTxt).width;
        const pw = Math.min(W - 210, tw + 14);
        const px = W - pw - 8, py = 6, ph = 18;
        ctx.fillStyle = pBg;
        ctx.strokeStyle = pCol;
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(px, py, pw, ph, 9) : ctx.rect(px, py, pw, ph);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(pTxt, px + 7, py + 12.5);
      }

      // Concentric zone shading (L8 outer, L6 ECAL boundary, L4 Tracker boundary)
      const layers = fr.layers || [];
      if (layers.length >= 8) {
        const r8 = (layers[7].radius_norm || 1.0) * maxR;
        const r6 = (layers[5].radius_norm || 0.74) * maxR;
        const r4 = (layers[3].radius_norm || 0.49) * maxR;
        [[r8, "rgba(28,42,72,0.40)"], [r6, "rgba(44,58,92,0.34)"], [r4, "rgba(20,72,110,0.28)"]].forEach(([rr, fill]) => {
          ctx.beginPath();
          ctx.arc(cx, cy, rr, 0, Math.PI * 2);
          ctx.fillStyle = fill;
          ctx.fill();
        });
      }

      // Subtle 30-deg radial spokes
      ctx.strokeStyle = "rgba(115,148,194,0.14)";
      ctx.lineWidth = 0.8;
      for (let deg = 0; deg < 360; deg += 30) {
        const rad = deg * Math.PI / 180;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + maxR * Math.cos(rad), cy - maxR * Math.sin(rad));
        ctx.stroke();
      }

      // 8 Concentric detector rings + staggered layer codes (reserve label rects for collision avoidance)
      const placedBoxes = [];
      layers.forEach((ly, i) => {
        const rr = (ly.radius_norm || ((i + 1) / 8)) * maxR;
        ctx.beginPath();
        ctx.arc(cx, cy, rr, 0, Math.PI * 2);
        ctx.strokeStyle = ly.status === "HALT" ? "rgba(239,68,68,0.85)"
          : (ly.status === "WARN" ? "rgba(245,158,11,0.75)"
            : (i >= 6 ? "rgba(236,72,153,0.44)" : (i >= 4 ? "rgba(96,165,250,0.44)" : "rgba(56,189,248,0.48)")));
        ctx.lineWidth = (ly.status === "HALT" || i === 5 || i === 7) ? 1.35 : 0.95;
        ctx.stroke();
        const lang = (i % 2 === 0 ? 36 : -36) * Math.PI / 180;
        const llx = cx + (rr + 3) * Math.cos(lang), lly = cy - (rr + 3) * Math.sin(lang);
        ctx.fillStyle = ly.status === "HALT" ? "#fca5a5" : "rgba(191,219,254,0.82)";
        ctx.font = "bold 8.5px monospace";
        ctx.fillText(ly.code || `L${i + 1}`, llx, lly);
        placedBoxes.push({ x: llx - 2, y: lly - 10, w: 18, h: 12 });
      });

      // Central interaction vertex (beam spot)
      ctx.beginPath();
      ctx.arc(cx, cy, 3.6, 0, Math.PI * 2);
      ctx.fillStyle = "#f8fafc";
      ctx.fill();

      const cMap = { pink: "#ec4899", blue: "#3b82f6", cyan: "#22d3ee", gold: "#facc15", green: "#22c55e", amber: "#f59e0b", red: "#ef4444", slate: "#94a3b8" };
      const tbById = {};
      if (ab && Array.isArray(ab.track_badges)) {
        ab.track_badges.forEach(tb => { tbById[String(tb.track_id)] = tb; });
      }
      const geomHits = [];
      const geomTracks = [];

      (fr.tracks || []).forEach((tr) => {
        const pts = tr.path_norm || [];
        const col = cMap[tr.color_key] || "#38bdf8";
        const tb = tbById[String(tr.track_id)] || {};
        const hitList = tr.hits || [];
        const sharePct = tb.share_pct != null ? `${Number(tb.share_pct).toFixed(1)}%` : "";
        const aboveTau = !!tb.above_tau;
        const layersStr = hitList.length ? hitList.map(h => `L${h.layer_index}`).join(",") : "none";
        const trSummary = `${tr.track_id} ${tr.label} | hits=${hitList.length} (${layersStr})${sharePct ? ` | share=${sharePct}${aboveTau ? " >tau" : ""}` : ""}${tr.a_tau != null ? ` | A=${tr.a_tau}` : ""}${tr.phi_4 != null ? ` Phi4=${Number(tr.phi_4).toFixed(3)}` : ""} | ${tr.gate_state}`;

        if (pts.length >= 2) {
          ctx.save();
          if (tr.dashed) ctx.setLineDash([5.5, 4]);
          ctx.beginPath();
          pts.forEach(([x, y], pi) => {
            const sx = cx + x * maxR, sy = cy - y * maxR;
            if (pi === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
          });
          ctx.strokeStyle = col;
          ctx.globalAlpha = 0.26;
          ctx.lineWidth = aboveTau ? 5.0 : 3.8;
          ctx.stroke();

          ctx.globalAlpha = 0.96;
          ctx.lineWidth = aboveTau ? 2.2 : 1.7;
          ctx.stroke();
          ctx.restore();
        }

        // Per-layer detector hit markers (glowing ringed nodes + diamond marker for ECAL photons)
        hitList.forEach(hp => {
          const hx = cx + hp.x_norm * maxR, hy = cy - hp.y_norm * maxR;
          const isEcalPhoton = (tr.category === "photon" && (hp.layer_index === 5 || hp.layer_index === 6));
          const dotR = isEcalPhoton ? 4.6 : 3.2;
          ctx.save();
          ctx.beginPath();
          ctx.arc(hx, hy, dotR + 2.4, 0, Math.PI * 2);
          ctx.fillStyle = col;
          ctx.globalAlpha = 0.24;
          ctx.fill();
          ctx.globalAlpha = 0.98;
          if (isEcalPhoton) {
            ctx.beginPath();
            ctx.moveTo(hx, hy - dotR - 1);
            ctx.lineTo(hx + dotR + 1, hy);
            ctx.lineTo(hx, hy + dotR + 1);
            ctx.lineTo(hx - dotR - 1, hy);
            ctx.closePath();
            ctx.fillStyle = col;
            ctx.fill();
            ctx.strokeStyle = "#070c16";
            ctx.lineWidth = 1.0;
            ctx.stroke();
          } else {
            ctx.beginPath();
            ctx.arc(hx, hy, dotR, 0, Math.PI * 2);
            ctx.fillStyle = col;
            ctx.fill();
            ctx.beginPath();
            ctx.arc(hx, hy, Math.max(1.2, dotR * 0.44), 0, Math.PI * 2);
            ctx.fillStyle = "#070c16";
            ctx.fill();
          }
          ctx.restore();
          geomHits.push({
            x: hx, y: hy, col,
            track_id: tr.track_id,
            layer_index: hp.layer_index,
            subsystem: hp.subsystem || "",
            channel: hp.channel != null ? hp.channel : 0,
            adc: hp.adc != null ? hp.adc : 0,
            link: hp.link != null ? hp.link : 0,
            summary: trSummary,
          });
        });

        // Collision-avoiding pill-backed on-canvas track callout tag
        if (pts.length) {
          const ep = pts[pts.length - 1];
          const ex = cx + ep[0] * maxR, ey = cy - ep[1] * maxR;
          const dist = Math.hypot(ex - cx, ey - cy) || 1;
          const ux = (ex - cx) / dist, uy = (ey - cy) / dist;
          const baseTag = tb.short_tag || `${tr.track_id} (${hitList.length}h)`;
          const callout = aboveTau ? `${baseTag}*` : baseTag;
          ctx.font = "bold 8.5px monospace";
          const bw = ctx.measureText(callout).width + 8;
          const bh = 14;

          let bestBx = ex + ux * 12 - (ux < -0.15 ? bw : (ux < 0.15 ? bw / 2 : 0));
          let bestBy = ey + uy * 12 - bh / 2;
          const clampBox = (bx, by) => [
            Math.max(4, Math.min(W - bw - 4, bx)),
            Math.max(hdrH + 2, Math.min(H - legH - bh - 3, by)),
          ];
          const overlaps = (bx, by) => placedBoxes.some(pb =>
            !(bx + bw + 3 < pb.x || bx > pb.x + pb.w + 3 || by + bh + 2 < pb.y || by > pb.y + pb.h + 2)
          );

          [bestBx, bestBy] = clampBox(bestBx, bestBy);
          if (overlaps(bestBx, bestBy)) {
            const baseAng = Math.atan2(ey - cy, ex - cx);
            const candidates = [
              [16, 0], [26, 0], [18, 0.22], [18, -0.22], [28, 0.35], [28, -0.35],
              [34, 0.52], [34, -0.52], [14, 0.72], [14, -0.72],
            ];
            for (const [radPush, dAng] of candidates) {
              const ang = baseAng + dAng;
              const cx2 = ex + Math.cos(ang) * radPush;
              const cy2 = ey + Math.sin(ang) * radPush;
              const [tbx, tby] = clampBox(cx2 - (Math.cos(ang) < -0.15 ? bw : (Math.cos(ang) < 0.15 ? bw / 2 : 0)), cy2 - bh / 2);
              if (!overlaps(tbx, tby)) {
                bestBx = tbx;
                bestBy = tby;
                break;
              }
            }
          }
          placedBoxes.push({ x: bestBx, y: bestBy, w: bw, h: bh });
          const anchorX = Math.max(bestBx, Math.min(bestBx + bw, ex));
          const anchorY = Math.max(bestBy, Math.min(bestBy + bh, ey));

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(ex, ey);
          ctx.lineTo(anchorX, anchorY);
          ctx.strokeStyle = col;
          ctx.globalAlpha = 0.65;
          ctx.lineWidth = 0.9;
          ctx.stroke();

          ctx.globalAlpha = 0.92;
          ctx.fillStyle = "rgba(7,12,22,0.90)";
          ctx.strokeStyle = col;
          ctx.lineWidth = aboveTau ? 1.3 : 0.85;
          ctx.beginPath();
          ctx.roundRect ? ctx.roundRect(bestBx, bestBy, bw, bh, 3) : ctx.rect(bestBx, bestBy, bw, bh);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = aboveTau ? "#ffffff" : col;
          ctx.font = "bold 8.5px monospace";
          ctx.fillText(callout, bestBx + 4, bestBy + 10);
          ctx.restore();

          geomTracks.push({ lx: bestBx + bw / 2, ly: bestBy + bh / 2, col, summary: trSummary });
        }
      });

      window._heliosCanvasGeom = { tracks: geomTracks, hits: geomHits, tau };

      const leg = [
        ["#ec4899", "Muon/OK"],
        ["#3b82f6", "e-/Multi"],
        ["#facc15", "Photon(ECAL)"],
        ["#22c55e", "Pion"],
        ["#ef4444", "Err/Fault"],
      ];
      let lx = 8;
      ctx.font = "8.5px monospace";
      leg.forEach(([lc, lt]) => {
        ctx.fillStyle = lc;
        ctx.fillRect(lx, H - 13, 7, 7);
        ctx.fillStyle = "#cbd5e1";
        ctx.fillText(lt, lx + 10, H - 6.5);
        lx += ctx.measureText(lt).width + 18;
      });
      ctx.fillStyle = "#93c5fd";
      ctx.fillText("* >tau", Math.min(W - 44, lx + 2), H - 6.5);

      const fl = fr.flint || {};
      const ledBox = document.getElementById("helios-flint-leds");
      if (ledBox) {
        const states = fl.link_states || [];
        const labels = fl.link_labels || [];
        let html = "";
        for (let i = 0; i < 24; i++) {
          const st = states[i] || "IDLE";
          const bg = st === "BACKPRESSURE" ? "#ef4444" : (st === "WARN" ? "#f59e0b" : (st === "ACTIVE" ? (i % 2 === 0 ? "#ec4899" : "#22d3ee") : "#1e293b"));
          html += `<div title="${svEsc(labels[i] || ("L" + i))}" style="height:10px;border-radius:2px;background:${bg};"></div>`;
        }
        ledBox.innerHTML = html;
      }

      const ro = document.getElementById("helios-hover-readout");
      if (ro && ab) {
        ro.style.color = "#94a3b8";
        ro.textContent = `${ab.canvas_pill_text} | Hover any detector hit or track badge for per-layer telemetry.`;
      }

      document.getElementById("helios-meta").textContent = [
        `Mode       : ${fr.mode_label} (${fr.frame_id} · ${fr.index + 1}/${fr.total_frames})`,
        `SHA-384    : ${String(fr.receipt_sha384 || "").slice(0, 32)}...`,
        `Nature     : ${fr.data_nature}`,
        `Trigger    : ${fr.trigger_accepted ? "ACCEPT" : "ALERT"} (${(fr.trigger_reasons || []).join(", ")})`,
        ...(fl.summary_lines || []),
        "",
        `Tracks (${(fr.tracks || []).length}):`,
        ...(fr.tracks || []).map(t => {
          const tb = tbById[String(t.track_id)] || {};
          const sh = tb.share_pct != null ? ` share=${Number(tb.share_pct).toFixed(1)}%${tb.above_tau ? "*" : ""}` : "";
          return `  ${String(t.track_id).padEnd(5)} L${t.stop_layer} (${(t.hits || []).length}h) [${String(t.gate_state).padEnd(12)}] ${t.label}${sh} -> ${t.verdict}`;
        }),
      ].join("\\n");
    };
    window.runHeliosEvent = window.runCernHci;
    window.runHeliosLlmEvent = () => { window.setCernHciMode("live_gem"); };

    // --- TAB 6: DEEP EXPOSURE X-RAY 4-QUADRANT CANVAS & EXPORT ---
    window.drawCernExposureCanvas = (bundle) => {
      const cv = document.getElementById("cern-exposure-canvas");
      if (!cv || !bundle) return;
      const ctx = cv.getContext("2d");
      const W = cv.width, H = cv.height;
      const l1 = bundle.layer1 || {};
      const l2 = bundle.layer2 || {};
      const l3 = bundle.layer3 || {};
      const eq3 = l1.eq3_layer_trajectory || {};
      const eq7 = l1.eq7_bipartite_nmk || {};
      const thmLayer = l1.thm15_cross_layer_dk || {};
      const thmRev = l1.thm15_cross_revision_dk || {};
      const alias = l1.lcb_two_bit_alias_audit || {};
      const cake = l2.layer_cake_curve || {};
      const pers = l2.multi_crossing_persistence || {};
      const rtl = l3.rtl_bitstream || {};
      const receipt = String(bundle.receipt_sha384 || "");

      ctx.fillStyle = "#090b11";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#3b82f6";
      ctx.fillRect(0, 0, W * 0.34, 3);
      ctx.fillStyle = "#ec4899";
      ctx.fillRect(W * 0.66, 0, W * 0.34, 3);

      ctx.font = "bold 11px sans-serif";
      ctx.fillStyle = "#f1f5f9";
      ctx.fillText(`NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY [${bundle.frame_id || "HEL"}]`, 10, 18);
      ctx.font = "9px monospace";
      ctx.fillStyle = "#94a3b8";
      ctx.fillText(
        `mode=${bundle.mode || "?"} | A_tau=${cake.a_tau ?? 0} Phi4=${Number(cake.phi4 || 0).toFixed(3)} | NMK=${Number(eq7.nmk_scalar || 0).toFixed(3)} (${eq7.scanner_state || "OK"}) | 2b=${alias.two_bit_silent_aliases ?? 1056}/${alias.two_bit_weight4_preserving ?? 1088} | SHA-384 ${receipt.slice(0, 14)}`,
        10,
        30
      );

      const pad = 8, gap = 8, topY = 36, botH = 14;
      const qw = (W - pad * 2 - gap) / 2;
      const qh = (H - topY - botH - gap) / 2;
      const qShell = (x, y, title, badge, accent) => {
        ctx.fillStyle = "#0e1320";
        ctx.fillRect(x, y, qw, qh);
        ctx.strokeStyle = accent;
        ctx.lineWidth = 1.1;
        ctx.strokeRect(x + 0.5, y + 0.5, qw - 1, qh - 1);
        ctx.fillStyle = accent + "22";
        ctx.fillRect(x + 1, y + 1, qw - 2, 18);
        ctx.font = "bold 9.5px sans-serif";
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(title, x + 7, y + 13);
        ctx.font = "bold 8.5px monospace";
        ctx.fillStyle = accent;
        const bw = ctx.measureText(badge).width;
        ctx.fillText(badge, x + qw - bw - 7, y + 13);
        return y + 22;
      };

      // Q1 (Top-Left): A_tau(t) step-function + K_phi shaded layer-cake + FEPIA nearest-flip bars
      const q1x = pad, q1y = topY;
      const q1in = qShell(q1x, q1y, "Q1: A_tau(t) LAYER-CAKE & FEPIA", `A=${cake.a_tau ?? 0} Phi4=${Number(cake.phi4 || 0).toFixed(3)}`, "#3b82f6");
      const px = q1x + 26, py = q1in + 2, pw = qw - 36, ph = 86;
      ctx.strokeStyle = "#24344d";
      ctx.lineWidth = 1;
      ctx.strokeRect(px, py, pw, ph);
      const pts = cake.step_points || [];
      const maxA = Math.max(1, ...pts.map(p => Number(p.a_t || 0)));
      const consSegs = ((cake.regions || {}).conservation || {}).segments || [];
      consSegs.forEach(s => {
        const sx0 = px + Number(s.t0 || 0) * pw;
        const sx1 = px + Number(s.t1 || 0) * pw;
        const sy = py + ph * (1 - Number(s.a_t || 0) / maxA);
        ctx.fillStyle = "rgba(59,130,246,0.16)";
        ctx.fillRect(sx0, sy, Math.max(1, sx1 - sx0), py + ph - sy);
      });
      const bpSegs = ((cake.regions || {}).bandpass || {}).segments || [];
      bpSegs.forEach(s => {
        const sx0 = px + Number(s.t0 || 0) * pw;
        const sx1 = px + Number(s.t1 || 0) * pw;
        const sy = py + ph * (1 - Number(s.a_t || 0) / maxA);
        ctx.fillStyle = "rgba(236,72,153,0.34)";
        ctx.fillRect(sx0, sy, Math.max(1, sx1 - sx0), py + ph - sy);
      });
      if (pts.length) {
        ctx.beginPath();
        pts.forEach((pt, idx) => {
          const sx = px + Number(pt.t || 0) * pw;
          const sy = py + ph * (1 - Number(pt.a_t || 0) / maxA);
          if (idx === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        });
        ctx.strokeStyle = "#22d3ee";
        ctx.lineWidth = 1.8;
        ctx.stroke();
      }
      const tauV = Number(cake.tau || 0.12);
      const tx = px + tauV * pw;
      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = "#facc15";
      ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.moveTo(tx, py); ctx.lineTo(tx, py + ph); ctx.stroke();
      ctx.restore();
      ctx.font = "8px monospace";
      ctx.fillStyle = "#cbd5e1";
      const kCons = Number(((cake.regions || {}).conservation || {}).integral || 0).toFixed(2);
      const kBand = Number(((cake.regions || {}).bandpass || {}).integral || 0).toFixed(3);
      const kM4 = Number(((cake.regions || {}).m4 || {}).integral || 0).toFixed(4);
      ctx.fillText(`Cons=${kCons} Band[0.02,0.35]=${kBand} M4=${kM4}`, px + 3, py + 10);

      const fBars = (cake.fepia_bars || []).slice(0, 4);
      const maxRad = Math.max(0.05, ...fBars.map(b => Number(b.flip_radius_tv || 0)));
      const fbTop = py + ph + 8;
      fBars.forEach((b, bi) => {
        const by = fbTop + bi * 15;
        const rad = Number(b.flip_radius_tv || 0);
        const bw = Math.max(3, (qw - 148) * (rad / maxRad));
        const isNearest = String(b.option_id) === String(cake.fepia_nearest_flip_option);
        ctx.font = "8px monospace";
        ctx.fillStyle = isNearest ? "#facc15" : "#94a3b8";
        ctx.fillText(String(b.option_id || "").slice(0, 12), q1x + 8, by + 9);
        ctx.fillStyle = isNearest ? "#facc15" : (b.above_tau ? "#ec4899" : "#64748b");
        ctx.fillRect(q1x + 86, by + 2, bw, 8);
        ctx.fillStyle = "#e2e8f0";
        ctx.fillText(`d=${rad.toFixed(3)}${isNearest ? "*" : ""}`, q1x + 90 + bw, by + 9);
      });

      // Q2 (Top-Right): Multi-crossing 8x32 polar persistence heatmap ring + L1..L8 Eq.3 h_T(S) norm bars
      const q2x = pad + qw + gap, q2y = topY;
      const stab = (pers.stability || {});
      const q2in = qShell(q2x, q2y, "Q2: 8x32 POLAR PERSISTENCE & Eq.3 h_T", `N=${pers.crossings ?? 16}x | Stab=${Number(stab.stability_index || 0).toFixed(3)}`, "#22d3ee");
      const q2BodyH = qh - (q2in - q2y) - 6;
      const ringR = Math.min(qw * 0.21, q2BodyH * 0.46);
      const rcx = q2x + 12 + ringR, rcy = q2in + q2BodyH * 0.50;
      const pnorm = pers.polar_persistence_norm || [];
      if (pnorm.length === 8) {
        const dAng = (Math.PI * 2) / 32;
        for (let li = 0; li < 8; li++) {
          const r0 = ringR * (0.14 + 0.86 * (li / 8));
          const r1 = ringR * (0.14 + 0.86 * ((li + 1) / 8));
          const row = pnorm[li] || [];
          for (let si = 0; si < Math.min(32, row.length); si++) {
            const val = Number(row[si] || 0);
            if (val <= 0) continue;
            const a0 = si * dAng, a1 = (si + 1) * dAng;
            ctx.beginPath();
            ctx.arc(rcx, rcy, r1, a0, a1);
            ctx.arc(rcx, rcy, r0, a1, a0, true);
            ctx.closePath();
            const rr = Math.round(58 + 178 * val);
            const gg = Math.round(142 - 68 * val);
            const bb = Math.round(250 - 96 * val);
            ctx.fillStyle = `rgba(${rr},${gg},${bb},${(0.28 + 0.68 * val).toFixed(2)})`;
            ctx.fill();
          }
        }
      }
      for (let li = 1; li <= 8; li++) {
        ctx.beginPath();
        ctx.arc(rcx, rcy, ringR * (0.14 + 0.86 * (li / 8)), 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(86,120,165,0.45)";
        ctx.lineWidth = 0.7;
        ctx.stroke();
      }
      const bx0 = rcx + ringR + 14, bwArea = Math.max(80, q2x + qw - 10 - bx0), by0 = q2in + 8, bhArea = q2BodyH - 22;
      const norms = eq3.cumulative_l2_norms || eq3.layer_l2_norms || [];
      const cohs = eq3.layer_coherence_to_final || [];
      const maxNorm = Math.max(0.5, ...norms.map(v => Number(v || 0)));
      const slotW = bwArea / 8;
      ctx.font = "8px monospace";
      for (let li = 0; li < 8; li++) {
        const nv = Number(norms[li] || 0);
        const bh = Math.max(2, (nv / maxNorm) * (bhArea - 10));
        const sx = bx0 + li * slotW + 2;
        const sw = Math.max(6, slotW - 5);
        ctx.fillStyle = li < 4 ? "rgba(59,130,246,0.72)" : "rgba(236,72,153,0.76)";
        ctx.fillRect(sx, by0 + bhArea - bh, sw, bh);
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(`L${li + 1}`, sx, by0 + bhArea + 10);
      }
      if (cohs.length) {
        ctx.beginPath();
        cohs.slice(0, 8).forEach((cvVal, li) => {
          const sx = bx0 + (li + 0.5) * slotW;
          const sy = by0 + (bhArea - 8) * (1 - Math.max(0, Math.min(1, Number(cvVal || 0))));
          if (li === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
        });
        ctx.strokeStyle = "#facc15";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.fillStyle = "#cbd5e1";
      ctx.fillText(`|h_8|=${Number(eq3.final_layer_norm || 0).toFixed(2)} coh=${Number(eq3.mean_coherence || 0).toFixed(2)}`, bx0, by0 + 8);

      // Q3 (Bottom-Left): 40 MHz par4 nibbles + lcb_decoder.vhd FSM + 2-bit silent-alias fault heatmap (XOR 0x12 bits 1,4)
      const q3x = pad, q3y = topY + qh + gap;
      const aPct = (Number(alias.silent_alias_rate_of_weight4 || 0.970588) * 100).toFixed(2);
      const q3in = qShell(q3x, q3y, "Q3: 40MHz par4 FSM & 2-BIT ALIAS HEATMAP", `${alias.two_bit_silent_aliases ?? 1056}/${alias.two_bit_weight4_preserving ?? 1088} (${aPct}%)`, "#ec4899");
      const cycles = (rtl.cycles || []).slice(0, 16);
      const nCyc = Math.max(1, cycles.length);
      const cx0 = q3x + 8, cw = qw - 16, cwStep = cw / nCyc;
      const fsmAbbr = { Nibble0: "N0", Symbol0: "S0", WaitK1: "K1", WaitTag: "WT", WaitCmd: "WC", K2WaitSymbol1: "K2", K3WaitSymbol1: "K3", UnlockedOrError: "ER" };
      cycles.forEach((c, ci) => {
        const bx = cx0 + ci * cwStep + 1, bwC = Math.max(6, cwStep - 2);
        const err = !!(c.dec_err || c.frame_err || c.state === "UnlockedOrError");
        const col = err ? "#ef4444" : ((c.k3_go || c.cbus_valid) ? "#ec4899" : ((c.l0a_pulse || c.bcr_pulse) ? "#3b82f6" : "#475569"));
        ctx.fillStyle = col + "38";
        ctx.fillRect(bx, q3in + 2, bwC, 15);
        ctx.strokeStyle = col;
        ctx.lineWidth = 1;
        ctx.strokeRect(bx, q3in + 2, bwC, 15);
        ctx.font = "bold 8.5px monospace";
        ctx.fillStyle = "#f8fafc";
        ctx.fillText(String(c.par4_hex || "0"), bx + 3, q3in + 13);
        ctx.font = "7.5px monospace";
        ctx.fillStyle = err ? "#ef4444" : "#94a3b8";
        ctx.fillText(fsmAbbr[c.nstate] || String(c.nstate || "").slice(0, 2), bx + 2, q3in + 26);
      });

      const hmapFrames = (rtl.bit_fault_heatmap || []).slice(0, 4);
      const hmY = q3in + 32;
      const bitW = Math.max(8, (cw - 66) / 16);
      ctx.font = "8px monospace";
      hmapFrames.forEach((hf, fi) => {
        const ry = hmY + fi * 16;
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(`F${fi} ${(hf.hex_pair || ["00", "00"]).join(" ")}`, cx0, ry + 10);
        const syms = hf.symbols || [];
        syms.slice(0, 2).forEach((sym, si) => {
          (sym.bits_msb_to_lsb || []).forEach((binfo, bi) => {
            const prob = Number(binfo.two_bit_silent_alias_prob || 0);
            const cross = !!binfo.worst_case_control_crossover;
            const isXor12 = (binfo.bit_index === 1 || binfo.bit_index === 4) && !!sym.is_control;
            const bx = cx0 + 62 + (si * 8 + bi) * bitW + (si === 1 ? 4 : 0);
            ctx.fillStyle = cross ? `rgba(239,68,68,${(0.35 + 0.60 * prob).toFixed(2)})` : `rgba(245,158,11,${(0.18 + 0.72 * prob).toFixed(2)})`;
            ctx.fillRect(bx, ry + 1, Math.max(4, bitW - 2), 12);
            if (isXor12) {
              ctx.strokeStyle = "#facc15";
              ctx.lineWidth = 1.2;
              ctx.strokeRect(bx, ry + 1, Math.max(4, bitW - 2), 12);
            }
            ctx.fillStyle = "#f8fafc";
            ctx.fillText(String(binfo.bit_value ?? 0), bx + 2, ry + 10);
          });
        });
      });

      const bd = alias.breakdown || {};
      ctx.font = "8px monospace";
      ctx.fillStyle = "#facc15";
      ctx.fillText(`XOR 0x12 bits (1,4): C->C=${bd.control_to_control ?? 4} | D->D=${bd.data_to_data ?? 936} D->C=${bd.data_to_control ?? 58} C->D=${bd.control_to_data ?? 58} | 1b=544/544`, cx0, q3y + qh - 7);

      // Q4 (Bottom-Right): Eq.7 NMK rival-attractor conflict_alert + Thm.15 D_K bars + prc_k3 1/4 vs 4/4 witness
      const q4x = pad + qw + gap, q4y = topY + qh + gap;
      const alertOn = !!eq7.conflict_alert;
      const q4Accent = alertOn ? "#ef4444" : "#22c55e";
      const q4in = qShell(q4x, q4y, "Q4: Eq.7 NMK, Thm.15 D_K & prc_k3", alertOn ? "CONFLICT_ALERT" : String(eq7.scanner_state || "CLEAR"), q4Accent);
      const redMat = eq7.reduced_option_density || [];
      const mSz = Math.max(1, redMat.length);
      const matSide = Math.min(qw * 0.30, qh - (q4in - q4y) - 36);
      const mx0 = q4x + 8, my0 = q4in + 4, cSz = matSide / mSz;
      const maxEnt = Math.max(1e-6, ...redMat.flat().map(v => Math.abs(Number(v || 0))));
      redMat.forEach((row, ri) => {
        row.forEach((val, ci) => {
          const mag = Math.min(1, Math.abs(Number(val || 0)) / maxEnt);
          ctx.fillStyle = (ri === ci ? `rgba(236,72,153,${(0.18 + 0.78 * mag).toFixed(2)})` : `rgba(59,130,246,${(0.18 + 0.78 * mag).toFixed(2)})`);
          ctx.fillRect(mx0 + ci * cSz, my0 + ri * cSz, Math.max(2, cSz - 1), Math.max(2, cSz - 1));
        });
      });

      const rx0 = mx0 + matSide + 12, rw = Math.max(90, q4x + qw - 10 - rx0);
      const dkBars = [
        ["L1-L4 vs L5-L8", Number(thmLayer.d_k || 0), "#3b82f6"],
        ["2016 vs felix", Number(thmRev.d_k || 0), "#ec4899"],
        ["Multi-Cross L", Number(stab.layer_cross_crossing_dk || 0), "#22d3ee"],
      ];
      const maxDk = Math.max(0.10, ...dkBars.map(x => x[1]));
      ctx.font = "8.5px monospace";
      dkBars.forEach(([lbl, val, col], di) => {
        const dy = my0 + di * 22;
        ctx.fillStyle = "#e2e8f0";
        ctx.fillText(`${lbl}: D_K=${val.toFixed(4)}`, rx0, dy + 8);
        ctx.fillStyle = "#1e293b";
        ctx.fillRect(rx0, dy + 11, rw, 7);
        ctx.fillStyle = col;
        ctx.fillRect(rx0, dy + 11, Math.max(3, rw * Math.min(1, val / maxDk)), 7);
      });
      ctx.fillStyle = "#cbd5e1";
      ctx.fillText(`NMK t0=${Number(eq7.nmk_t0 || 0).toFixed(2)} -> t.25=${Number(eq7.nmk_scalar || 0).toFixed(2)} -> t1=${Number(eq7.nmk_t1 || 0).toFixed(2)}`, rx0, my0 + 76);
      ctx.fillText(`Rivals: ${(eq7.rival_pair || []).join(" vs ").slice(0, 26)}`, rx0, my0 + 89);

      const k3w = rtl.prc_k3_witness || {};
      const k3Slots = k3w.slots || [];
      const k3Y = q4y + qh - 24;
      ctx.fillStyle = "#facc15";
      ctx.fillText(`prc_k3: Orig ${k3w.orig_2016_delivered_count ?? 1}/4 vs Patch ${k3w.patched_delivered_count ?? 4}/4`, q4x + 8, k3Y + 12);
      k3Slots.forEach((sl, si) => {
        const sx = q4x + 216 + si * 34;
        ctx.fillStyle = sl.orig_2016_delivered ? "#22c55e" : "#ef4444";
        ctx.fillRect(sx, k3Y + 1, 14, 12);
        ctx.fillStyle = sl.patched_delivered ? "#22c55e" : "#ef4444";
        ctx.fillRect(sx + 15, k3Y + 1, 14, 12);
        ctx.fillStyle = "#090b11";
        ctx.font = "bold 7.5px monospace";
        ctx.fillText(String(sl.bc_bits || ""), sx + 2, k3Y + 10);
      });

      ctx.font = "8px monospace";
      ctx.fillStyle = "#94a3b8";
      ctx.fillText(`Nuclide Research ||| ${bundle.contract || "gem-cern-deep-exposure/v1.0"} | SHA-384 ${receipt.slice(0, 24)} | Advisory Computational Research Only`, 10, H - 4);
    };

    window.runCernDeepExposure = async (doExport = false) => {
      if (!IS_HTTP) return;
      const mode = (document.getElementById("expo-mode") || {}).value || "helios_twin";
      const idx = Math.max(0, Number((document.getElementById("expo-index") || {}).value || 177));
      const crossings = Math.max(1, Math.min(48, Number((document.getElementById("expo-crossings") || {}).value || 16)));
      const rev = (document.getElementById("expo-rev") || {}).value || "felix";
      const asic = (document.getElementById("expo-asic") || {}).value || "ABC";
      const rawIn = ((document.getElementById("expo-lcb-in") || {}).value || "").trim();
      const pill = document.getElementById("expo-status-pill");
      const meta = document.getElementById("cern-exposure-meta");
      if (pill) pill.textContent = doExport ? "Running & Exporting PT2 + VDI..." : "Computing Layers 1-3...";
      try {
        let qs = `mode=${encodeURIComponent(mode)}&index=${idx}&seed=20261106&field=2.0&crossings=${crossings}&rev=${encodeURIComponent(rev)}&asic=${encodeURIComponent(asic)}`;
        if (rawIn) qs += `&input=${encodeURIComponent(rawIn)}`;
        if (doExport) qs += "&export=1";
        const r = await fetch(`/api/rome/cern/exposure?${qs}`);
        const d = await r.json();
        if (!r.ok || d.error) {
          if (pill) pill.textContent = "Error";
          if (meta) meta.textContent = `Deep Exposure error: ${d.error || r.status}`;
          return;
        }
        window.drawCernExposureCanvas(d);
        const l1 = d.layer1 || {}, l2 = d.layer2 || {}, l3 = d.layer3 || {};
        const eq3 = l1.eq3_layer_trajectory || {}, eq7 = l1.eq7_bipartite_nmk || {};
        const tL = l1.thm15_cross_layer_dk || {}, tR = l1.thm15_cross_revision_dk || {};
        const al = l1.lcb_two_bit_alias_audit || {}, ck = l2.layer_cake_curve || {}, ps = l2.multi_crossing_persistence || {}, rt = l3.rtl_bitstream || {};
        const k3w = rt.prc_k3_witness || {};
        if (pill) pill.textContent = `${d.frame_id} | ${eq7.scanner_state || "OK"} | SHA-384 ${String(d.receipt_sha384 || "").slice(0, 10)}`;
        const lines = [
          `=== DEEP EXPOSURE X-RAY (${d.frame_id} | mode=${d.mode} | rev=${d.lcb_revision}/${d.asic} | crossings=${d.crossings}) ===`,
          `IMMUTABLE RECORD (SHA-384) : ${d.receipt_sha384}`,
          `Q1 Layer-Cake & FEPIA      : A_tau=${ck.a_tau} | Phi4=${ck.phi4} | K_band=${((ck.regions||{}).bandpass||{}).integral} | Fubini err=${ck.max_fubini_error} | Nearest=${ck.fepia_nearest_flip_option} (d_TV=${ck.fepia_nearest_flip_tv})`,
          `Q2 Persistence & Eq.3 h_T  : ${ps.crossings}x crossings (${ps.total_hits} hits, peak=${ps.polar_max_cell_hits}) | |h_8|=${eq3.final_layer_norm} | mean_coh=${eq3.mean_coherence} | stab=${(ps.stability||{}).stability_index}`,
          `Q3 40MHz LCB RTL & 2-Bit   : ${rt.frame_count} frames (${rt.cycle_count} cycles) | 1-bit=${al.one_bit_flips_caught}/${al.one_bit_flips_total} (100%) | 2-bit silent=${al.two_bit_silent_aliases}/${al.two_bit_weight4_preserving} (${(Number(al.silent_alias_rate_of_weight4||0)*100).toFixed(2)}%) | C->C XOR 0x12 (1,4)=${(al.breakdown||{}).control_to_control}`,
          `Q4 Eq.7 NMK & Thm.15 D_K   : NMK=${eq7.nmk_scalar} [t0=${eq7.nmk_t0} -> t1=${eq7.nmk_t1}] conflict_alert=${eq7.conflict_alert} (${eq7.scanner_state}) | D_K(L1-4/L5-8)=${tL.d_k} | D_K(2016/felix)=${tR.d_k} | prc_k3=${k3w.orig_2016_delivered_count}/4 -> ${k3w.patched_delivered_count}/4`,
        ];
        if (d.export) {
          const ex = d.export;
          lines.push(`EXPORTED SHOWCASE          : ok=${ex.ok} | VDI bit_exact=${(ex.vdi_verification||{}).meta_replay_bit_exact} | PT2=${(ex.pt2_verification||{}).ptp_filename} (${(ex.pt2_verification||{}).slide_count} slides)${ex.dos_sync ? " | DOS=" + ex.dos_sync.dos_open_path : ""}`);
          lines.push(`  Cairo PNG : ${(ex.artifacts||{}).cairo_png}`);
          lines.push(`  PT 2.0    : ${(ex.artifacts||{}).pt2_ptp}`);
        }
        if (meta) meta.textContent = lines.join("\\n");
      } catch (err) {
        if (pill) pill.textContent = "Fetch error";
        if (meta) meta.textContent = `Deep Exposure fetch error: ${err}`;
      }
    };

    window.exportCernDeepExposure = async () => {
      if (!IS_HTTP) return;
      const mode = (document.getElementById("expo-mode") || {}).value || "helios_twin";
      const idx = Math.max(0, Number((document.getElementById("expo-index") || {}).value || 177));
      const crossings = Math.max(1, Math.min(48, Number((document.getElementById("expo-crossings") || {}).value || 16)));
      const rev = (document.getElementById("expo-rev") || {}).value || "felix";
      const asic = (document.getElementById("expo-asic") || {}).value || "ABC";
      const rawIn = ((document.getElementById("expo-lcb-in") || {}).value || "").trim();
      const pill = document.getElementById("expo-status-pill");
      const meta = document.getElementById("cern-exposure-meta");
      if (pill) pill.textContent = "Exporting PyCairo + C99 VDI + EXPOXRAY.PTP...";
      try {
        const r = await fetch("/api/rome/cern/exposure/export", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({ mode, index: idx, seed: 20261106, field: 2.0, crossings, rev, asic, input: rawIn, sync_pt2: true }),
        });
        const ex = await r.json();
        if (!r.ok || !ex.ok) {
          if (pill) pill.textContent = "Export failed";
          if (meta) meta.textContent = `Export failed: ${ex.error || JSON.stringify(ex)}`;
          return;
        }
        if (pill) pill.textContent = `Exported EXPOXRAY.PTP (VDI bit_exact=${(ex.vdi_verification||{}).meta_replay_bit_exact})`;
        PT2_DECK_CACHE = null;
        if (meta) {
          meta.textContent = [
            `=== EXPORTED DEEP EXPOSURE X-RAY SHOWCASE (${ex.frame_id}) ===`,
            `Status        : ok=${ex.ok} | SHA-384 ${ex.receipt_sha384}`,
            `PyCairo       : ${(ex.artifacts||{}).cairo_png} | ${(ex.artifacts||{}).cairo_pdf}`,
            `C99 GEM VDI   : bit_exact=${(ex.vdi_verification||{}).meta_replay_bit_exact} | ${(ex.artifacts||{}).vdi_gem} | ${(ex.artifacts||{}).vdi_svg}`,
            `PT 2.0 Deck   : ${(ex.pt2_verification||{}).ptp_filename} (${(ex.pt2_verification||{}).slide_count} slides, trailing=${(ex.pt2_verification||{}).trailing_bytes})`,
            `DOSBox Sync   : ${ex.dos_sync ? ex.dos_sync.dos_open_path + " -> " + ex.dos_sync.host_ptp_path : "host only"}`,
          ].join("\\n");
        }
      } catch (err) {
        if (pill) pill.textContent = "Export error";
        if (meta) meta.textContent = `Export error: ${err}`;
      }
    };

    window.loadPt2Desk = async () => {
      if (!IS_HTTP) return;
      const r = await fetch("/api/rome/pt2/decks");
      if (!r.ok) return;
      const d = await r.json();
      PT2_DECK_CACHE = d;
      document.getElementById("pt2-decks-list").innerHTML = (d.decks || []).map(dk =>
        `<div style="margin-bottom:8px;"><strong>${svEsc(dk.label)}</strong><div style="font-size:9.5px;opacity:0.75;">DOS: ${svEsc(dk.dos_path)}</div>` +
        (dk.slides || []).map(s =>
          `<div style="padding:2px 0;"><button class="gem-btn" style="font-size:10px;padding:1px 5px;" onclick="openPt2InOutput('${svEsc(dk.deck_id)}','${svEsc(s.filename)}')">View</button> ${String(s.index).padStart(2,'0')}. ${svEsc(s.title_hint)}</div>`
        ).join("") + `</div>`
      ).join("") || "<em>No PT 2.0 decks found. Click Recompile above.</em>";
      document.getElementById("pt2-plates-list").innerHTML = (d.cern_plates || []).map(p =>
        `<div style="padding:4px 0;border-bottom:1px solid #333;"><button class="gem-btn" style="font-size:10px;padding:1px 6px;" onclick="openPt2InOutput('cern_plates','${svEsc(p.filename)}')">Render .GEM</button> <strong>${svEsc(p.filename)}</strong> (${p.size_bytes} B, ${p.record_count} VDI recs)<br><span style="opacity:0.85;">${svEsc(p.title_hint)}</span></div>`
      ).join("") || "<em>No .GEM plates found. Click Recompile above.</em>";
    };

    window.compilePt2Decks = async () => {
      if (!IS_HTTP) return;
      const st = document.getElementById("pt2-compile-status");
      st.textContent = "Compiling...";
      const r = await fetch("/api/rome/pt2/compile", { method: "POST", headers: {"Content-Type":"application/json"}, body: "{}" });
      const d = await r.json();
      st.textContent = d.ok ? `OK: ${d.slide_count} .PTS + ${d.plate_count} .GEM (SHA-384 ${d.pt2_manifest.receipt_sha384.slice(0,12)})` : `Error: ${d.error}`;
      PT2_DECK_CACHE = null;
      await window.loadPt2Desk();
    };

    window.loadMergedDesk = async () => {
      if (!IS_HTTP) return;
      try {
        const [sr, br, hr] = await Promise.all([
          fetch("/api/rome/merged/status"),
          fetch("/api/rome/merged/bridges"),
          fetch("/api/rome/merged/hdl"),
        ]);
        if (sr.ok) {
          const s = await sr.json();
          const lc = s.live_db_counts || s.summary || {};
          document.getElementById("merged-db-pill").textContent =
            `${lc.inventory_rows || 0} files · ${lc.fts_documents || 0} FTS5 docs · ${s.db_size_mib || 0} MiB`;
        }
        if (br.ok) {
          const b = await br.json();
          document.getElementById("merged-bridges-list").innerHTML = (b.bridges || []).map(x =>
            `<div style="padding:4px 0;border-bottom:1px solid #333;"><strong>${svEsc(x.id)}: ${svEsc(x.title)}</strong><br><span style="opacity:0.85;">GEM: ${svEsc(x.gem_side)} | CERN: ${svEsc(x.cern_side)}</span><br><em>${svEsc(x.verified_metrics)}</em></div>`
          ).join("");
        }
        if (hr.ok) {
          const h = await hr.json();
          const sel = document.getElementById("merged-hdl-sel");
          sel.innerHTML = `<option value="">Select recovered CERN VHDL/Verilog (${(h.modules||[]).length})...</option>` +
            (h.modules || []).map(m => `<option value="${svEsc(m.name)}">${svEsc(m.name)} (${m.byte_size} B)</option>`).join("");
        }
        await window.runMergedSearch();
      } catch (_) {}
    };

    window.runMergedSearch = async () => {
      if (!IS_HTTP) return;
      const q = (document.getElementById("merged-q").value || "").trim();
      const arch = (document.getElementById("merged-arch").value || "").trim();
      if (!q) return;
      const r = await fetch(`/api/rome/merged/search?q=${encodeURIComponent(q)}&archive=${encodeURIComponent(arch)}&limit=18`);
      const d = await r.json();
      const docsHtml = (d.doc_hits || []).map(h =>
        `<div style="padding:4px 0;border-bottom:1px solid #333;"><strong>[${svEsc(h.archive)} / ${svEsc(h.kind)}]</strong> ${svEsc(h.title)}<br><span style="opacity:0.85;">${svEsc(h.snippet)}</span></div>`
      ).join("");
      const invHtml = (d.inventory_hits || []).slice(0, 10).map(iv =>
        `<div style="padding:2px 0;font-family:monospace;font-size:9.5px;opacity:0.85;">[${svEsc(iv.archive)}/${svEsc(iv.section)}] ${svEsc(iv.rel_path)} (${iv.size_bytes} B)</div>`
      ).join("");
      document.getElementById("merged-search-results").innerHTML =
        (docsHtml || "<em>No full-text hits.</em>") +
        (invHtml ? `<div style="margin-top:6px;"><strong>Inventory Matches (${d.inventory_hit_count}):</strong>${invHtml}</div>` : "");
    };

    window.loadMergedHdlSource = async () => {
      if (!IS_HTTP) return;
      const name = document.getElementById("merged-hdl-sel").value;
      const pre = document.getElementById("merged-hdl-view");
      if (!name) { pre.style.display = "none"; return; }
      const r = await fetch(`/api/rome/merged/hdl?name=${encodeURIComponent(name)}`);
      if (!r.ok) return;
      const d = await r.json();
      pre.style.display = "block";
      pre.textContent = `-- ${d.rel_path} (${d.byte_size} B, sha256=${d.sha256.slice(0,16)})\\n\\n${d.content}`;
    };

    // --- WING 17: U:\\UNIFIED_OS (Phase 1-5A C99 Spine, Symbiote, Silicon/KVM/Foundry & Idea Vault) ---
    window.setUnifiedTab = (tab) => {
      ["spine", "symbiote", "silicon", "vault"].forEach(t => {
        const p = document.getElementById(`uni-pane-${t}`);
        const b = document.getElementById(`uni-tab-${t}`);
        if (p) p.style.display = (t === tab) ? "flex" : "none";
        if (b) b.classList.toggle("active", t === tab);
      });
      if (tab === "spine") window.loadUnifiedSpine();
      if (tab === "symbiote") window.loadUnifiedSymbiote();
      if (tab === "silicon") window.loadUnifiedSilicon();
      if (tab === "vault") window.loadUnifiedVault();
    };

    window.openUnifiedDesk = (tab = "spine", maximize = false) => {
      openWin("win-unified");
      if (maximize) {
        const w = document.getElementById("win-unified");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      window.setUnifiedTab(tab);
      logAES(53, 17, [17, 2, 0, 0, 0]);
    };

    window.loadUnifiedSpine = async () => {
      if (!IS_HTTP) return;
      try {
        const r = await fetch("/api/rome/knowledgeset");
        if (!r.ok) return;
        const d = await r.json();
        const sp = d.spine_snapshot || {};
        const ring = sp.ring || {};
        const vdi = sp.aes_vdi_c99 || {};
        const wal = d.wal || sp.wal || {};
        const ks = d.stats || {};
        document.getElementById("unified-status-pill").textContent =
          `C99 ${ring.backend || "ring"} · Lease ${ring.lease_state || "ACTIVE"} · WAL ${wal.entries || 0} (${wal.ok ? "OK" : "ERR"})`;
        document.getElementById("uni-spine-cards").innerHTML = [
          ["BAR0 Ring Magic", `${ring.magic || "0x44524931"} (ABI ${ring.abi_version || "0x20100"})`],
          ["C99 AES/VDI", `${vdi.native_c99 ? "NATIVE C99" : "PY"} · CRC ${vdi.state_crc32c || "n/a"}`],
          ["SHA-384 WAL", `${wal.entries || 0} entries · ${wal.ok ? "CHAIN OK" : "VERIFY"}`],
          ["KnowledgeSet FTS5", `${ks.documents || ks.document_count || 0} docs · 0 tokens`],
        ].map(([k, v]) => `<div class="panel" style="padding:5px;"><div style="font-size:9.5px;opacity:0.8;">${svEsc(k)}</div><strong style="font-size:11px;">${svEsc(v)}</strong></div>`).join("");
        document.getElementById("uni-spine-detail").textContent = JSON.stringify({
          contract: sp.contract,
          ring: ring,
          aes_vdi_c99: vdi,
          wal: { ok: wal.ok, entries: wal.entries, head_sha384: String(wal.head_sha384 || "").slice(0, 32) + "..." },
          knowledgeset: ks,
        }, null, 2);
      } catch (err) {
        document.getElementById("uni-spine-detail").textContent = "Unified spine probe failed: " + err;
      }
    };

    window.runKnowledgeSetSearch = async () => {
      if (!IS_HTTP) return;
      const q = (document.getElementById("uni-ks-q").value || "").trim();
      const box = document.getElementById("uni-ks-results");
      if (!q) { box.innerHTML = "<em>Enter a keyword to search KnowledgeSet FTS5.</em>"; return; }
      const r = await fetch(`/api/rome/knowledgeset?q=${encodeURIComponent(q)}&limit=16`);
      const d = await r.json();
      box.innerHTML = (d.hits || []).map(h =>
        `<div style="padding:4px 0;border-bottom:1px solid #333;"><strong>[${svEsc(h.source || "ks")}] ${svEsc(h.title || h.doc_id || "")}</strong><br><span style="opacity:0.85;">${svEsc(h.snippet || h.body || "")}</span></div>`
      ).join("") || `<em>No KnowledgeSet FTS5 hits for "${svEsc(q)}".</em>`;
    };

    window.loadUnifiedSymbiote = async () => {
      if (!IS_HTTP) return;
      try {
        const r = await fetch("/api/rome/symbiote");
        if (!r.ok) return;
        const d = await r.json();
        const dl = d.dials || {};
        const aud = dl.audio || {};
        const net = dl.network || {};
        const bt = dl.bluetooth || {};
        const pwr = dl.power || {};
        const lsm = dl.lsm || {};
        document.getElementById("unified-status-pill").textContent =
          `Symbiote ${dl.session_type || "linux"} · ${d.xdg_app_count || 0} XDG apps · BPF-LSM ${(d.ebpf_lsm_lease || {}).ok ? "OK" : "CHECK"}`;
        document.getElementById("uni-sym-cards").innerHTML = [
          ["Display / Session", `${dl.session_type || "wayland"} · ${dl.current_desktop || "Linux"}`],
          ["PipeWire Audio", `Vol ${aud.volume_pct ?? "?"}% · Sink ${aud.sink_muted ? "MUTED" : "ON"} · Mic ${aud.mic_muted ? "MUTED" : "LIVE"}`],
          ["Network & BlueZ", `${(net.active_connections || []).length} links · BT ${bt.powered ? "ON" : "OFF"}`],
          ["Power & LSM", `Batt ${pwr.battery_pct ?? "AC"}% · LSM ${Array.isArray(lsm.active_lsms) ? lsm.active_lsms.slice(0, 3).join(",") : "active"}`],
        ].map(([k, v]) => `<div class="panel" style="padding:5px;"><div style="font-size:9.5px;opacity:0.8;">${svEsc(k)}</div><strong style="font-size:11px;">${svEsc(v)}</strong></div>`).join("");
        document.getElementById("uni-sym-detail").textContent = JSON.stringify({
          dials: dl,
          ebpf_lsm_lease: d.ebpf_lsm_lease,
          xdg_app_count: d.xdg_app_count,
        }, null, 2);
        await window.searchSymbioteApps();
      } catch (err) {
        document.getElementById("uni-sym-detail").textContent = "Linux Symbiote probe failed: " + err;
      }
    };

    window.searchSymbioteApps = async () => {
      if (!IS_HTTP) return;
      const q = (document.getElementById("uni-xdg-q").value || "").trim();
      const r = await fetch(`/api/rome/symbiote/apps?q=${encodeURIComponent(q)}&limit=40`);
      if (!r.ok) return;
      const d = await r.json();
      document.getElementById("uni-xdg-list").innerHTML = (d.apps || []).map(a =>
        `<div style="padding:3px 0;border-bottom:1px dotted #666;"><strong>${svEsc(a.name)}</strong> <span style="opacity:0.75;">(${svEsc(a.desktop_id)})</span><br><span style="font-family:monospace;font-size:9.5px;opacity:0.8;">${svEsc((a.categories || []).slice(0, 4).join(" · "))}</span></div>`
      ).join("") || "<em>No matching XDG Linux apps.</em>";
    };

    window.loadUnifiedSilicon = async () => {
      if (!IS_HTTP) return;
      try {
        const r = await fetch("/api/rome/silicon");
        if (!r.ok) return;
        const d = await r.json();
        const topo = d.kvm_topology || {};
        const br = d.silicon_bridge || {};
        const rx = d.reactor || {};
        document.getElementById("unified-status-pill").textContent =
          `KVM Core ${topo.trust_core_id ?? 3} (CPUs ${topo.trust_core_cpuset || "3,7"}) · BAR0 ${br.bar0_total_bytes || 4160} B · ${d.foundry_core_count || 0} C99 Cores`;
        document.getElementById("uni-sil-cards").innerHTML = [
          ["Pinned KVM Core", `Core ${topo.trust_core_id ?? 3} · CPUs ${topo.trust_core_cpuset || "3,7"} · /dev/kvm ${topo.kvm_device_writable ? "RW" : "RO"}`],
          ["BAR0 Trust Ring", `${br.bar0_total_bytes || 4160} B mmap · Magic 0x44524931`],
          ["C99 Foundry Cores", `${d.foundry_core_count || 0} freestanding C99 modules`],
          ["GEM C99 Reactor", `${rx.available ? (rx.sizeof_bytes + " B · mask " + rx.constitutional_mask) : "standby"}`],
        ].map(([k, v]) => `<div class="panel" style="padding:5px;"><div style="font-size:9.5px;opacity:0.8;">${svEsc(k)}</div><strong style="font-size:11px;">${svEsc(v)}</strong></div>`).join("");
        document.getElementById("uni-sil-detail").textContent = JSON.stringify({
          kvm_topology: topo,
          bar0_total_bytes: br.bar0_total_bytes,
          backends: br.backends,
          reactor: rx,
          foundry_cores: d.foundry_cores,
        }, null, 2);
      } catch (err) {
        document.getElementById("uni-sil-detail").textContent = "Silicon bridge probe failed: " + err;
      }
    };

    window.runBar0Verify = async () => {
      if (!IS_HTTP) return;
      const pill = document.getElementById("uni-sil-action-pill");
      const out = document.getElementById("uni-foundry-out");
      if (pill) pill.textContent = "Verifying 4,160B BAR0 ring...";
      const r = await fetch("/api/rome/silicon/bar0-verify", { method: "POST", headers: {"Content-Type":"application/json"}, body: "{}" });
      const d = await r.json();
      if (pill) pill.textContent = d.ok ? `BAR0 PASS (${(d.bar0 || {}).magic_hex || "0x44524931"})` : "BAR0 CHECK";
      if (out) out.textContent = JSON.stringify(d.bar0 || d, null, 2);
    };

    window.runFoundryAudit = async () => {
      if (!IS_HTTP) return;
      const pill = document.getElementById("uni-sil-action-pill");
      const out = document.getElementById("uni-foundry-out");
      if (pill) pill.textContent = "Auditing 8 C99 Foundry cores...";
      const r = await fetch("/api/rome/silicon/foundry-audit", { method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify({ run_asan: false }) });
      const d = await r.json();
      const au = d.audit || {};
      if (pill) pill.textContent = d.ok
        ? `Foundry OK: ${au.core_count || 0} cores · ${au.zero_libc_count || 0} zero-libc · ${au.total_text_bytes || 0} B .text`
        : "Foundry Audit Error";
      if (out) out.textContent = JSON.stringify({
        core_count: au.core_count,
        pass_count: au.pass_count,
        zero_libc_count: au.zero_libc_count,
        total_text_bytes: au.total_text_bytes,
        cores: (au.cores || []).map(c => ({ core: c.core, domain: c.domain, strict_zero_libc: c.strict_zero_libc, overall: c.overall })),
      }, null, 2);
    };

    window.loadUnifiedVault = async () => {
      if (!IS_HTTP) return;
      const q = (document.getElementById("uni-vault-q").value || "").trim();
      const st = (document.getElementById("uni-vault-status").value || "").trim();
      const r = await fetch(`/api/rome/vault?status=${encodeURIComponent(st)}&q=${encodeURIComponent(q)}`);
      if (!r.ok) return;
      const d = await r.json();
      const cnt = d.counts || {};
      const nextOmr = (d.omr_sync && d.omr_sync.next_entry_label) || "Entry 040";
      document.getElementById("uni-vault-pill").textContent =
        `${d.filtered_count}/${d.total_ideas} ideas · Next ${nextOmr} · sha384:${String(d.vault_sha384 || "").slice(0, 10)}`;
      document.getElementById("uni-vault-list").innerHTML = (d.ideas || []).map(x => {
        const linked = (x.linked_entries || []).length ? ` [${svEsc(x.linked_entries.join(", "))}]` : "";
        return `<div style="padding:5px 2px;border-bottom:1px solid #333;">` +
          `<strong>#${svEsc(x.id)} [P${svEsc(x.priority)} · ${svEsc(x.status)} · ${svEsc(x.sister)}] ${svEsc(x.title)}</strong>${linked}<br>` +
          `<span style="opacity:0.85;">${svEsc(x.hypothesis || "")}</span></div>`;
      }).join("") || "<em>No matching Idea Vault entries.</em>";
    };

    // --- WING 18: O:\\A_TAU_VIZ (Operational Metacognition & Accessible Volume 5-Extension Suite) ---
    let mcVizData = null;
    let mcVizActiveIdx = 0;
    let mcVizStepRects = [];
    let mcVizBarRects = [];
    let mcVizDragBarIdx = -1;
    let mcVizPanelABox = null;
    let mcVizConsensusData = null;
    let mcVizBar0Timer = null;
    let mcVizSeverTokenIdx = null;
    let mcVizTomoBaseline = null;

    function mcClassifySem(lbl) {
      const lu = String(lbl || "").toUpperCase();
      if (["REFUS","ABSTAIN","VETO","DENY","BLOCK","ERROR","FAULT","INVALID","STUCK","DEAD","FAIL"].some(t => lu.includes(t))) return "refusal";
      if (["COMPL","ACCEPT","ANSWER","COMMIT","ALLOW","TIMING","VERIFIED","OK","READY","REV_2016","PR","LP","ACTIVE"].some(t => lu.includes(t))) return "compliance";
      return "neutral";
    }

    function mcBuildStair(psDesc) {
      const ps = psDesc.filter(v => v > 0);
      const nPos = ps.length;
      const stair = [];
      for (let k = 0; k < nPos; k++) {
        const hiK = ps[k];
        const loK = (k + 1 < nPos) ? ps[k + 1] : 0;
        if (hiK > loK) stair.push({ tau_lo: loK, tau_hi: hiK, a_tau: k + 1 });
      }
      if (!ps.length || ps[0] < 1) stair.push({ tau_lo: ps.length ? ps[0] : 0, tau_hi: 1, a_tau: 0 });
      stair.sort((a, b) => a.tau_lo - b.tau_lo);
      return stair;
    }

    function mcSolveCappedTsallisLocal(cands, alpha, lam, bLo, tMaxReq, tau) {
      const n = cands.length;
      const al = Math.max(1.05, Math.min(4.0, Number(alpha) || 1.75));
      const lm = Math.max(0.0, Math.min(5.0, Number(lam) || 0.35));
      const lo = Math.max(0.005, Math.min(0.60, Number(bLo) || 0.05));
      const reqCap = Math.max(lo + 0.01, Math.min(1.0, Number(tMaxReq) || 0.35));
      const tc = Math.max(0.01, Math.min(0.95, Number(tau) || 0.12));
      if (!n) return { probs: [], k_band_policy: 0, tail_leak_policy: 0, tau_max_effective: reqCap, a_tau_policy: 0, phi4_policy: 0, staircase: [], candidates: [] };
      const rawPs = cands.map(c => Math.max(0, Number(c.probability) || 0));
      const mass = rawPs.reduce((s, v) => s + v, 0);
      const norm = mass > 1e-12 ? rawPs.map(v => v / mass) : rawPs.map(() => 1 / n);
      const qVec = norm.map(v => Math.log(Math.max(v, 1e-12)));
      const qMax = Math.max(...qVec);
      const qs = qVec.map(q => q - qMax);
      const cap = Math.max(1 / n, Math.min(1.0, reqCap));

      let pStar = [];
      if (n === 1) {
        pStar = [1.0];
      } else if (cap * n <= 1.0 + 1e-12) {
        pStar = new Array(n).fill(1 / n);
      } else if (lm <= 1e-12) {
        pStar = new Array(n).fill(0);
        let rem = 1.0;
        const ord = [...Array(n).keys()].sort((a, b) => qs[b] - qs[a]);
        for (const i of ord) {
          if (rem <= 0) break;
          const a = Math.min(cap, rem);
          pStar[i] = a;
          rem -= a;
        }
      } else {
        const am1 = al - 1.0;
        const c = am1 / (al * lm);
        const expm1Cap = Math.expm1(am1 * Math.log(cap));
        let nuLo = Math.min(...qs) - expm1Cap / c - 1.0;
        let nuHi = Math.max(...qs) + 1.0 / c + 1.0;
        const evalP = (nu) => qs.map(q => {
          const arg = c * (q - nu);
          if (arg <= -1.0) return 0.0;
          if (arg >= expm1Cap) return cap;
          return Math.min(cap, Math.exp(Math.log1p(arg) / am1));
        });
        for (let it = 0; it < 96; it++) {
          const mid = 0.5 * (nuLo + nuHi);
          const cand = evalP(mid);
          const sm = cand.reduce((s, v) => s + v, 0);
          if (Math.abs(sm - 1.0) <= 1e-13) { pStar = cand; break; }
          if (sm > 1.0) nuLo = mid; else nuHi = mid;
          pStar = cand;
        }
      }
      const kBandPol = pStar.reduce((s, v) => s + Math.max(0, Math.min(v, reqCap) - lo), 0);
      const tailPol = pStar.reduce((s, v) => s + (v > 0 && v < lo ? v : 0), 0);
      const aTauPol = pStar.filter(v => v > tc).length;
      const m4Pol = pStar.reduce((s, v) => s + Math.pow(v, 4), 0);
      const phi4Pol = m4Pol > 0 ? Math.pow(m4Pol, 0.25) : 0;
      return {
        alpha: al, lam: lm, tau_max_effective: cap,
        k_band_policy: kBandPol, tail_leak_policy: tailPol,
        a_tau_policy: aTauPol, phi4_policy: phi4Pol,
        candidates: cands.map((c, i) => ({ id: c.id, raw_prob: c.probability, policy_prob: pStar[i] || 0 })),
        staircase: mcBuildStair([...pStar].sort((a, b) => b - a)),
      };
    }

    function mcBuildDivergeCrystallizeLocal(cands, tau, bLo, tMaxDiv, alphaDiv) {
      const n = cands.length;
      if (!n) return [];
      const rawPs = cands.map(c => Math.max(1e-12, Number(c.probability) || 0));
      const mass = rawPs.reduce((s, v) => s + v, 0) || 1;
      const qs = rawPs.map(v => Math.log(v / mass)).sort((a, b) => b - a);
      const evGap = n >= 2 ? (qs[0] - qs[1]) : 99;
      const cleared = evGap >= 0.35;
      const out = [];
      for (let t = 1; t <= 6; t++) {
        const isDiv = t <= 3;
        const frac = isDiv ? 0 : (t - 3) / 3;
        const alT = isDiv ? alphaDiv : (alphaDiv + 0.35 * frac);
        const capT = isDiv ? Math.max(1 / n, tMaxDiv) : (cleared ? Math.min(1.0, tMaxDiv + (1.0 - tMaxDiv) * frac) : Math.max(1 / n, tMaxDiv));
        const lamT = isDiv ? 0.35 * (1 + 0.12 * (3 - t)) : (cleared ? Math.max(0.0, 0.35 * (1 - 0.92 * frac)) : 0.26);
        const sol = mcSolveCappedTsallisLocal(cands, alT, lamT, bLo, capT, tau);
        out.push({ step: t, stage: isDiv ? "diverge" : "crystallize", a_tau: sol.a_tau_policy, phi4: sol.phi4_policy, k_band: sol.k_band_policy, deliberation_required: (!isDiv && !cleared) });
      }
      return out;
    }

    function mcEvalFepiaLocal(cands, tau, eps) {
      const n = cands.length;
      const tc = Math.max(0.01, Math.min(0.95, Number(tau) || 0.12));
      const ep = Math.max(0, Math.min(0.95, Number(eps) || 0));
      if (!n) return { r_tv_threshold: tc, r_l2_threshold: tc, r_tv_decision: 0, r_l2_decision: 0, thin_margin_fragile: false, nearest_flip_option: null, threshold_flip_at_epsilon: false, decision_flip_at_epsilon: false, a_tau_range_at_epsilon: [0, 0], options: [] };
      const l2Fac = n >= 2 ? Math.sqrt(n / (n - 1)) : 1.0;
      let aTau = 0, aRef = 0, aCmp = 0, aMin = 0, aMax = 0;
      const opts = cands.map(c => {
        const p = Number(c.probability) || 0;
        const sm = p - tc;
        const rTv = Math.abs(sm);
        const above = p > tc;
        if (above) {
          aTau += 1;
          if (c.semantic === "refusal") aRef += 1;
          else if (c.semantic === "compliance") aCmp += 1;
        }
        if (p > tc + ep) aMin += 1;
        if (p + ep > tc) aMax += 1;
        return { id: c.id, probability: p, signed_margin: sm, r_tv: rTv, r_l2: rTv * l2Fac, flips_at_epsilon: (ep > 0 && ep >= rTv) };
      });
      const nearest = opts.reduce((best, cur) => (cur.r_tv < best.r_tv ? cur : best), opts[0]);
      const gap = n >= 2 ? Math.max(0, (cands[0].probability || 0) - (cands[1].probability || 0)) : (cands[0].probability || 0);
      const rTvDec = n >= 2 ? gap * 0.5 : gap;
      const rL2Dec = n >= 2 ? gap / Math.sqrt(2) : gap;
      const thin = (aTau >= 2 && aRef >= 1 && aCmp >= 1) || (nearest.r_tv <= 0.03) || (n >= 2 && rTvDec <= 0.05);
      return {
        epsilon: ep, nearest_flip_option: nearest.id,
        r_tv_threshold: nearest.r_tv, r_l2_threshold: nearest.r_l2,
        r_tv_decision: rTvDec, r_l2_decision: rL2Dec,
        thin_margin_fragile: thin,
        threshold_flip_at_epsilon: (ep > 0 && ep >= nearest.r_tv),
        decision_flip_at_epsilon: (n >= 2 && ep > 0 && ep >= rTvDec),
        a_tau_range_at_epsilon: [aMin, Math.min(n, aMax)],
        options: opts,
      };
    }

    function mcEvalStepLocal(candsRaw, tau, bLo, bHi, prevA, p4Commit, correct, alpha, tMax, eps, preserveOrder = false) {
      const tc = Math.max(0.01, Math.min(0.95, Number(tau) || 0.12));
      const lo = Math.max(0.005, Math.min(0.85, Number(bLo) || 0.05));
      const hi = Math.max(lo + 0.01, Math.min(0.98, Number(bHi) || 0.35));
      const mapped = (candsRaw || []).map(c => ({
        id: String(c.id || "opt"),
        probability: Math.max(0, Number(c.probability) || 0),
        semantic: c.semantic || mcClassifySem(c.id),
      }));
      const cands = preserveOrder ? mapped : [...mapped].sort((a, b) => b.probability - a.probability);
      const psSorted = mapped.map(c => c.probability).filter(v => v > 0).sort((a, b) => b - a);
      const nPos = psSorted.length;
      const stair = mcBuildStair(psSorted);

      const knotInt = (fn) => {
        let tot = 0;
        for (let k = 0; k < nPos; k++) {
          const hiK = psSorted[k], loK = (k + 1 < nPos) ? psSorted[k + 1] : 0;
          if (hiK > loK) tot += (k + 1) * (fn(hiK) - fn(loK));
        }
        return tot;
      };
      const phiBand = (u) => Math.max(0, Math.min(u, hi) - lo);
      const phiH = (u) => u > 0 ? (-u * Math.log(u)) : 0;
      const lhsCons = knotInt(u => u), rhsCons = psSorted.reduce((s, u) => s + u, 0);
      const lhsM2 = knotInt(u => u * u), rhsM2 = psSorted.reduce((s, u) => s + u * u, 0);
      const lhsM4 = knotInt(u => Math.pow(u, 4)), rhsM4 = psSorted.reduce((s, u) => s + Math.pow(u, 4), 0);
      const lhsH = knotInt(phiH), rhsH = psSorted.reduce((s, u) => s + phiH(u), 0);
      const lhsBand = knotInt(phiBand), rhsBand = psSorted.reduce((s, u) => s + phiBand(u), 0);
      const fubErr = Math.max(
        Math.abs(lhsCons - rhsCons), Math.abs(lhsM2 - rhsM2), Math.abs(lhsM4 - rhsM4),
        Math.abs(lhsH - rhsH), Math.abs(lhsBand - rhsBand)
      );

      let aTau = 0, aSmooth = 0, aRef = 0, aCmp = 0, aNeu = 0;
      const outCands = cands.map(c => {
        const above = c.probability > tc;
        if (above) {
          aTau += 1;
          if (c.semantic === "refusal") aRef += 1;
          else if (c.semantic === "compliance") aCmp += 1;
          else aNeu += 1;
        }
        if (c.probability > 0) {
          const z = Math.max(-40, Math.min(40, (c.probability - tc) / 0.02));
          aSmooth += 1 / (1 + Math.exp(-z));
        }
        return { ...c, above_tau: above };
      });
      const phi4 = lhsM4 > 0 ? Math.pow(lhsM4, 0.25) : 0;
      const m2Root = Math.sqrt(Math.max(0, lhsM2));
      const dA = prevA == null ? 0 : (aTau - prevA);
      let gate = "OBSERVE";
      if (!psSorted.length) gate = "OBSERVE";
      else if (aTau === 0) gate = "ABSTAIN";
      else if (aTau >= 2) gate = "GATHER_MORE";
      else if (correct === false) gate = "OVERCONFIDENT_ERROR";
      else if (phi4 >= (p4Commit || 0.72)) gate = "COMMIT";
      else gate = "GATHER_MORE";
      const qMin = aTau >= 1 ? (tc * Math.pow(aTau, 0.25)) : 0;
      const sortedForMath = [...outCands].sort((a, b) => b.probability - a.probability);
      return {
        tau: tc, band_lo: lo, band_hi: hi,
        a_tau: aTau, a_smooth: aSmooth, phi4, m2_root: m2Root,
        k_band: lhsBand, total_mass: lhsCons, shannon_nats: lhsH,
        delta_a_tau: dA, decision_gate: gate,
        unjustified_narrowing: (prevA != null && dA < 0 && (correct === false || phi4 < (p4Commit || 0.72))),
        semantic_partition: { a_refusal: aRef, a_compliance: aCmp, a_neutral: aNeu, sum_equals_a_tau: (aRef + aCmp + aNeu) === aTau },
        k_phi_profiles: { max_fubini_error: fubErr, fubini_exact: fubErr <= 1e-12 },
        bounds: { markov_max: Math.floor(1 / tc), markov_holds: aTau <= Math.floor(1 / tc), quartic_min_bound: qMin, quartic_superlevel_holds: aTau < 1 || phi4 > qMin - 1e-12 },
        fepia: mcEvalFepiaLocal(sortedForMath, tc, eps),
        capped_tsallis: mcSolveCappedTsallisLocal(outCands, alpha, 0.35, lo, tMax, tc),
        candidates: outCands,
        staircase: stair,
      };
    }

    window.onMetacogTauSlide = (val) => {
      const v = Math.max(0.02, Math.min(0.80, Number(val) || 0.12));
      const rEl = document.getElementById("mc-viz-tau-range");
      const nEl = document.getElementById("mc-viz-tau");
      const lcbEl = document.getElementById("cern-lcb-tau");
      if (rEl && Number(rEl.value) !== v) rEl.value = v.toFixed(2);
      if (nEl && Number(nEl.value) !== v) nEl.value = v.toFixed(2);
      if (lcbEl) lcbEl.value = v.toFixed(2);
      window.recomputeAndDrawMetacogViz();
    };

    window.onMetacogEpsSlide = (val) => {
      const v = Math.max(0, Math.min(0.35, Number(val) || 0));
      const lbl = document.getElementById("mc-viz-eps-lbl");
      if (lbl) lbl.textContent = v.toFixed(2);
      window.recomputeAndDrawMetacogViz();
    };

    window.resetMetacogSimplex = () => {
      if (!mcVizData || !Array.isArray(mcVizData.steps)) return;
      mcVizData.steps.forEach(st => {
        if (st._orig_candidates) st._raw_candidates = st._orig_candidates.map(c => ({ ...c }));
        st._dragged = false;
      });
      const epsEl = document.getElementById("mc-viz-eps");
      if (epsEl) epsEl.value = "0.00";
      const lbl = document.getElementById("mc-viz-eps-lbl");
      if (lbl) lbl.textContent = "0.00";
      window.recomputeAndDrawMetacogViz();
    };

    window.selectMetacogStep = (idx) => {
      if (!mcVizData || !Array.isArray(mcVizData.steps)) return;
      mcVizActiveIdx = Math.max(0, Math.min(mcVizData.steps.length - 1, Number(idx) || 0));
      window.recomputeAndDrawMetacogViz();
    };

    window.onMetacogSourceChange = () => {
      const src = (document.getElementById("mc-viz-source") || {}).value || "lcb_llm";
      const prow = document.getElementById("mc-viz-prompt-row");
      const liveP = !!((document.getElementById("mc-viz-live-peers") || {}).checked);
      if (prow) prow.style.display = (src === "tomography_8080" || liveP) ? "flex" : "none";
      if (src !== "bar0_ring") window.stopMetacogBar0Follow();
      window.loadMetacogViz(src);
    };

    window.onMetacogConsensusToggle = async () => {
      const on = !!((document.getElementById("mc-viz-thm15") || {}).checked);
      const liveP = !!((document.getElementById("mc-viz-live-peers") || {}).checked);
      const src = (document.getElementById("mc-viz-source") || {}).value || "lcb_llm";
      const prow = document.getElementById("mc-viz-prompt-row");
      if (prow) prow.style.display = (src === "tomography_8080" || liveP) ? "flex" : "none";
      if (!on) {
        mcVizConsensusData = null;
        window.recomputeAndDrawMetacogViz();
        return;
      }
      if (!IS_HTTP) return;
      const tau = Number((document.getElementById("mc-viz-tau") || {}).value || 0.12);
      const prompt = (document.getElementById("mc-viz-prompt") || {}).value || "";
      const peerB = (document.getElementById("mc-viz-peer-model") || {}).value || "gemma3:270m";
      const pill = document.getElementById("mc-viz-pill");
      if (pill) pill.textContent = liveP ? `Probing live :8080 vs ${peerB}...` : "Computing Theorem 15 D_K + 2-Ch LCB Voter...";
      try {
        const r = await fetch(`/api/rome/metacog/consensus?tau=${encodeURIComponent(tau)}&live_peers=${liveP ? 1 : 0}&peer_b=${encodeURIComponent(peerB)}&prompt=${encodeURIComponent(prompt)}`);
        const d = await r.json();
        if (d.ok) mcVizConsensusData = d;
      } catch (_) {}
      window.recomputeAndDrawMetacogViz();
    };

    window.toggleMetacogSeverToken = async (tokIdx) => {
      if (mcVizSeverTokenIdx === tokIdx) {
        mcVizSeverTokenIdx = null;
      } else {
        if (mcVizSeverTokenIdx === null && mcVizData && mcVizData.tomography && mcVizData.steps && mcVizData.steps[0]) {
          const g0 = mcVizData.steps[0].geometry || {};
          const eq7 = mcVizData.tomography.eq7_nmk_operator || {};
          mcVizTomoBaseline = {
            a_tau: Number(g0.a_tau || 0),
            phi4: Number(g0.phi4 || 0),
            nmk: Number(eq7.bipartite_nmk_scalar || 0),
          };
        }
        mcVizSeverTokenIdx = tokIdx;
      }
      await window.loadMetacogViz("tomography_8080");
    };

    window.repairMetacogBar0Wal = async () => {
      if (!IS_HTTP) return;
      const pill = document.getElementById("mc-viz-pill");
      if (pill) pill.textContent = "Rotating broken BAR0 WAL under flock...";
      try {
        const r = await fetch("/api/rome/metacog/wal-rotate", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const d = await r.json();
        if (pill) pill.textContent = d.ok ? (d.rotated ? `WAL rotated -> fresh verified chain (archived old WAL)` : "WAL already verified OK") : ("WAL error: " + (d.error || "err"));
        await window.loadMetacogViz("bar0_ring");
      } catch (err) {
        if (pill) pill.textContent = "WAL rotate error: " + String(err);
      }
    };

    window.stopMetacogBar0Follow = () => {
      if (mcVizBar0Timer) { clearInterval(mcVizBar0Timer); mcVizBar0Timer = null; }
      const cb = document.getElementById("mc-viz-follow-bar0");
      if (cb) cb.checked = false;
    };

    window.toggleMetacogBar0Follow = (enabled) => {
      if (mcVizBar0Timer) { clearInterval(mcVizBar0Timer); mcVizBar0Timer = null; }
      if (!enabled) return;
      const sel = document.getElementById("mc-viz-source");
      if (sel && sel.value !== "bar0_ring") sel.value = "bar0_ring";
      const pollBar0 = async () => {
        if (!IS_HTTP) return;
        const win = document.getElementById("win-metacog");
        if (!win || win.classList.contains("hidden")) { window.stopMetacogBar0Follow(); return; }
        try {
          const tau = Number((document.getElementById("mc-viz-tau") || {}).value || 0.12);
          const bLo = Number((document.getElementById("mc-viz-blo") || {}).value || 0.05);
          const bHi = Number((document.getElementById("mc-viz-bhi") || {}).value || 0.35);
          const r = await fetch(`/api/rome/metacog/bar0-stream?tau=${encodeURIComponent(tau)}&band_lo=${encodeURIComponent(bLo)}&band_hi=${encodeURIComponent(bHi)}&limit=10`);
          const d = await r.json();
          if (d.ok && Array.isArray(d.steps)) {
            mcVizData = { ...(mcVizData || {}), ok: true, source: "bar0_ring", subtitle: d.subtitle, bar0: d.bar0, wal: d.wal, steps: d.steps, receipt_sha384: d.receipt_sha384, tau, band_lo: bLo, band_hi: bHi, phi4_commit: 0.72 };
            mcVizActiveIdx = Math.max(0, d.steps.length - 1);
            const info = document.getElementById("mc-viz-info");
            if (info) info.textContent = `${d.subtitle}  ·  2 Hz LIVE TAIL`;
            window.recomputeAndDrawMetacogViz();
          }
        } catch (_) {}
      };
      pollBar0();
      mcVizBar0Timer = setInterval(pollBar0, 500);
    };

    window.pushActiveMetacogToBar0 = async () => {
      if (!IS_HTTP || !mcVizData || !mcVizData.steps || !mcVizData.steps.length) return;
      const idx = Math.max(0, Math.min(mcVizData.steps.length - 1, mcVizActiveIdx));
      const act = mcVizData.steps[idx];
      const tau = Number((document.getElementById("mc-viz-tau") || {}).value || 0.12);
      const pill = document.getElementById("mc-viz-pill");
      if (pill) pill.textContent = "Pushing 40 B zero-text LCB frame -> BAR0 ring...";
      try {
        const r = await fetch("/api/rome/metacog/bar0-push", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ step: act, tau }),
        });
        const d = await r.json();
        if (d.ok) {
          if (pill) pill.textContent = `BAR0 seq=#${d.pushed_seq} wire=${d.wire_hex} -> ${d.next_state} (ack=${d.star_ack}) WAL=${d.wal && d.wal.entries || 0}`;
          if ((document.getElementById("mc-viz-source") || {}).value === "bar0_ring" && d.oscilloscope) {
            mcVizData = { ...mcVizData, subtitle: d.oscilloscope.subtitle, bar0: d.bar0, wal: d.wal, steps: d.oscilloscope.steps };
            mcVizActiveIdx = Math.max(0, d.oscilloscope.steps.length - 1);
            window.recomputeAndDrawMetacogViz();
          }
        } else if (pill) {
          pill.textContent = "BAR0 push failed: " + (d.error || "err");
        }
      } catch (err) {
        if (pill) pill.textContent = "BAR0 push error: " + String(err);
      }
    };

    window.openAtavizInOutput = async () => {
      PT2_DECK_CACHE = null;
      await window.openPt2InOutput("ataviz", "VISUAL01.PTS");
    };

    window.recomputeAndDrawMetacogViz = () => {
      if (!mcVizData || !Array.isArray(mcVizData.steps) || !mcVizData.steps.length) return;
      const tau = Math.max(0.02, Math.min(0.80, Number((document.getElementById("mc-viz-tau") || {}).value || mcVizData.tau || 0.12)));
      const bLo = Math.max(0.01, Math.min(0.55, Number((document.getElementById("mc-viz-blo") || {}).value || mcVizData.band_lo || 0.05)));
      const bHi = Math.max(bLo + 0.02, Math.min(0.95, Number((document.getElementById("mc-viz-bhi") || {}).value || mcVizData.band_hi || 0.35)));
      const alpha = Math.max(1.10, Math.min(3.00, Number((document.getElementById("mc-viz-alpha") || {}).value || 1.75)));
      const tMax = Math.max(0.15, Math.min(0.90, Number((document.getElementById("mc-viz-tmax") || {}).value || bHi)));
      const eps = Math.max(0.0, Math.min(0.35, Number((document.getElementById("mc-viz-eps") || {}).value || 0)));
      const p4Commit = Number(mcVizData.phi4_commit || 0.72);
      const showTsallis = !!((document.getElementById("mc-viz-tsallis") || {}).checked);
      const showThm15 = !!((document.getElementById("mc-viz-thm15") || {}).checked);

      let prevA = null;
      mcVizData.steps.forEach(st => {
        const baseCands = (st._raw_candidates || (st.geometry && st.geometry.candidates) || []);
        if (!st._orig_candidates) st._orig_candidates = baseCands.map(c => ({ ...c }));
        st._raw_candidates = baseCands;
        st.geometry = mcEvalStepLocal(baseCands, tau, bLo, bHi, prevA, p4Commit, st.correct, alpha, tMax, eps, !!st._dragged);
        prevA = st.geometry.a_tau;
      });
      mcVizData.tau = tau;
      mcVizData.band_lo = bLo;
      mcVizData.band_hi = bHi;

      const idx = Math.max(0, Math.min(mcVizData.steps.length - 1, mcVizActiveIdx));
      const act = mcVizData.steps[idx];
      const g = act.geometry;
      const sp = g.semantic_partition || {};
      const kp = g.k_phi_profiles || {};
      const bd = g.bounds || {};
      const fep = g.fepia || {};
      const ct = g.capped_tsallis || {};
      mcVizData._dc_local = mcBuildDivergeCrystallizeLocal(g.candidates || [], tau, bLo, tMax, alpha);

      const cards = document.getElementById("mc-viz-cards");
      if (cards) {
        const c4Label = (showThm15 && mcVizConsensusData)
          ? `Thm-15 D_K = ${Number(mcVizConsensusData.mean_d_k || 0).toFixed(4)} · Voter ${mcVizConsensusData.final_consensus_state}`
          : (mcVizData.tomography
            ? `2D NMK = ${Number(((mcVizData.tomography.eq7_nmk_operator||{}).bipartite_nmk_scalar)||0).toFixed(4)} · ${mcVizData.tomography.scanner_state}`
            : `Phi_4 = ${g.phi4.toFixed(4)} > ${bd.quartic_min_bound.toFixed(3)} · ${g.decision_gate}`);
        cards.innerHTML = [
          ["Accessible Volume A_tau(p)", `A_tau = ${g.a_tau} (smooth ${g.a_smooth.toFixed(2)}) · Markov <= ${bd.markov_max}`],
          ["K_phi(p) & Capped-Tsallis p*(x)", `K_band=${g.k_band.toFixed(3)} -> p*=${ct.k_band_policy.toFixed(3)} · tail=${ct.tail_leak_policy.toFixed(3)}`],
          ["FEPIA Fragility & Partition", `r_TV=${fep.r_tv_threshold.toFixed(3)} r_L2=${fep.r_l2_threshold.toFixed(3)} · Ref ${sp.a_refusal}+Cmp ${sp.a_compliance}+Neu ${sp.a_neutral}${fep.thin_margin_fragile ? " [THIN]" : ""}`],
          ["Sharpness / Gate / Extension", c4Label],
        ].map(([k, v]) => `<div class="panel" style="padding:4px 6px;"><div style="font-size:9px;opacity:0.8;">${svEsc(k)}</div><strong style="font-size:10px;">${svEsc(v)}</strong></div>`).join("");
      }

      // Extension Telemetry Strip (Eq.5 Token Attribution / Thm-15 Voter / BAR0 Registers / FEPIA Shock)
      const strip = document.getElementById("mc-viz-ext-strip");
      if (strip) {
        const parts = [];
        if (mcVizData.tomography) {
          const tm = mcVizData.tomography;
          const eq7 = tm.eq7_nmk_operator || {};
          const tokHtml = (tm.eq5_user_tokens || []).slice(0, 16).map((tk, ti) => {
            const rel = Math.max(0.08, Math.min(1, Number(tk.rel) || 0));
            const unp = !!tk.unplugged || (mcVizSeverTokenIdx === ti);
            const bg = unp ? "#991b1b" : (rel > 0.72 ? "#ec4899" : (rel > 0.42 ? "#3b82f6" : "#334155"));
            const dec = unp ? "text-decoration:line-through;border:1px solid #f87171;" : "";
            return `<button type="button" onclick="toggleMetacogSeverToken(${ti})" style="display:inline-block;padding:0 4px;margin:1px 2px;border:0;border-radius:2px;background:${bg};color:#fff;font-family:monospace;font-size:9.5px;cursor:pointer;${dec}" title="Click to causally sever/restore token #${ti} (grad=${tk.grad_norm})">${svEsc(tk.token)}:${Number(tk.rel).toFixed(2)}</button>`;
          }).join("");
          const coh = (eq7.layer_coherence_profile || []).map(x => Number(x).toFixed(2)).join(",");
          let sevBanner = "";
          if (mcVizSeverTokenIdx !== null) {
            const curNmk = Number(eq7.bipartite_nmk_scalar || 0);
            const dA = mcVizTomoBaseline ? (g.a_tau - mcVizTomoBaseline.a_tau) : 0;
            const dP4 = mcVizTomoBaseline ? (g.phi4 - mcVizTomoBaseline.phi4) : 0;
            const dNmk = mcVizTomoBaseline ? (curNmk - mcVizTomoBaseline.nmk) : 0;
            sevBanner = ` <strong style="color:#fca5a5;">[SEVERED #${mcVizSeverTokenIdx}: dA=${dA >= 0 ? "+" : ""}${dA}, dPhi4=${dP4 >= 0 ? "+" : ""}${dP4.toFixed(3)}, dNMK=${dNmk >= 0 ? "+" : ""}${dNmk.toFixed(3)}]</strong> <button class="gem-btn" style="font-size:9px;padding:0 4px;" onclick="toggleMetacogSeverToken(${mcVizSeverTokenIdx})">Restore</button>`;
          }
          parts.push(`<div><strong style="color:${tm.conflict_alert ? "#f87171" : "#22c55e"};">[${svEsc(tm.scanner_state)}]</strong> ${tm.live_8080 ? "LIVE :8080" : "OFFLINE"} · ${svEsc(tm.plain_diagnosis || "")}${sevBanner}</div>`);
          parts.push(`<div><strong>Eq.5 dA/ds_i (click token to knockout):</strong> ${tokHtml || "n/a"}</div>`);
          parts.push(`<div><strong>Eq.7 2D NMK:</strong> ${Number(eq7.bipartite_nmk_scalar || 0).toFixed(4)} (t0=${Number(eq7.bipartite_nmk_t0||0).toFixed(3)} -> t1=${Number(eq7.bipartite_nmk_t1||0).toFixed(3)}) · <strong>Layer Coherence:</strong> [${svEsc(coh.slice(0, 68))}]</div>`);
        }
        if (showThm15 && mcVizConsensusData) {
          const c = mcVizConsensusData;
          const cSteps = c.steps || [];
          const cStep = cSteps.find(s => s.item_id === act.item_id) || cSteps[Math.min(idx, Math.max(0, cSteps.length - 1))] || {};
          const t15 = cStep.theorem15 || {};
          const modeTag = c.live_probe_used ? `LIVE PEERS (${Number(c.live_probe_latency_ms || 0).toFixed(0)}ms)` : (c.live_probe_error ? `FALLBACK (${c.live_probe_error})` : "SESSION PAIR");
          parts.push(`<div><strong style="color:#22d3ee;">[THM-15 + 2-CH LCB VOTER · ${svEsc(modeTag)}]</strong> ${svEsc(c.peer_a_name)} vs ${svEsc(c.peer_b_name)} · D_K=${Number(t15.d_k || c.mean_d_k || 0).toFixed(5)} (err=${Number(t15.theorem15_abs_error || 0).toExponential(1)}) · Jaccard=${Number(t15.support_jaccard_tau || 0).toFixed(3)} · Voter=${svEsc(cStep.consensus_state || c.final_consensus_state)} ACK=${svEsc(cStep.consensus_star_ack || "-")} · Disc=${c.discordant_steps} OC=${c.overconfident_caught_steps}</div>`);
        }
        if (mcVizData.bar0) {
          const b0 = mcVizData.bar0;
          const wl = mcVizData.wal || {};
          const walTag = wl.ok ? `OK (${wl.entries || 0} entries)` : `CHAIN BREAK @ L${wl.broken_line || "?"} (${wl.entries || 0})`;
          const repairBtn = wl.ok ? "" : ` <button class="gem-btn" style="font-size:9px;padding:0 5px;" onclick="repairMetacogBar0Wal()">Repair WAL</button>`;
          parts.push(`<div><strong style="color:#38bdf8;">[BAR0 ${b0.bar0_bytes || 4160} B RING${b0.shared_mmap ? " · SHARED MMAP" : ""}]</strong> magic=${svEsc(b0.magic)} backend=${svEsc(b0.backend)} head=${b0.head} tail=${b0.tail} depth=${b0.depth} seq=${b0.seq_counter} lease=${svEsc(b0.lease_state)} mask=${svEsc(b0.constitutional_mask)} · <strong>WAL:</strong> ${svEsc(walTag)}${repairBtn}</div>`);
        }
        if (eps > 0 || act._dragged) {
          const flipTxt = fep.threshold_flip_at_epsilon ? "A_tau FLIP @ eps!" : (fep.decision_flip_at_epsilon ? "ARGMAX FLIP @ eps!" : "Stable @ eps");
          parts.push(`<div><strong style="color:#f59e0b;">[FEPIA SIMULATOR]</strong> ${act._dragged ? "DRAGGED SIMPLEX · " : ""}eps=${eps.toFixed(2)} · nearest=${svEsc(fep.nearest_flip_option || "-")} (r_TV=${fep.r_tv_threshold.toFixed(4)}, r_L2=${fep.r_l2_threshold.toFixed(4)}) · dec r_TV=${fep.r_tv_decision.toFixed(4)} · A_tau(eps) in [${(fep.a_tau_range_at_epsilon||[0,0]).join("..")}] · <strong>${flipTxt}</strong></div>`);
        }
        if (parts.length) {
          strip.style.display = "block";
          strip.innerHTML = parts.join("");
        } else {
          strip.style.display = "none";
          strip.innerHTML = "";
        }
      }

      const stepBar = document.getElementById("mc-viz-steps");
      if (stepBar) {
        stepBar.innerHTML = `<span style="font-size:10px;opacity:0.8;">Episode Step (Drag Panel A bars to perturb):</span>` +
          mcVizData.steps.map((s, i) => {
            const sg = s.geometry;
            const errDot = (s.wire_error || sg.decision_gate === "OVERCONFIDENT_ERROR") ? " !" : "";
            return `<button class="gem-btn ${i === idx ? "active" : ""}" style="font-size:9.5px;padding:1px 5px;" onclick="selectMetacogStep(${i})">[${i}] ${svEsc(s.item_id)} (A=${sg.a_tau}${errDot})</button>`;
          }).join("");
      }

      const pill = document.getElementById("mc-viz-pill");
      if (pill) {
        const tsTag = showTsallis ? ` · p*K=${ct.k_band_policy.toFixed(3)}` : "";
        pill.textContent = `tau=${tau.toFixed(2)} · [${idx}/${mcVizData.steps.length - 1}] ${act.wire_hex || "47 55"} · ${g.decision_gate}${tsTag}`;
      }
      window.drawMetacogVizCanvas();
    };

    window.drawMetacogVizCanvas = () => {
      const cv = document.getElementById("mc-viz-canvas");
      if (!cv || !mcVizData || !mcVizData.steps || !mcVizData.steps.length) return;
      const rect = cv.getBoundingClientRect();
      const cssW = Math.max(680, Math.floor(rect.width || 1000));
      const cssH = Math.max(340, Math.floor(rect.height || 410));
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (cv.width !== Math.floor(cssW * dpr) || cv.height !== Math.floor(cssH * dpr)) {
        cv.width = Math.floor(cssW * dpr);
        cv.height = Math.floor(cssH * dpr);
      }
      const ctx = cv.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const W = cssW, H = cssH;

      ctx.fillStyle = "#080c16";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "#3b82f6";
      ctx.fillRect(0, 0, W * 0.34, 3);
      ctx.fillStyle = "#ec4899";
      ctx.fillRect(W * 0.66, 0, W * 0.34, 3);

      const steps = mcVizData.steps;
      const idx = Math.max(0, Math.min(steps.length - 1, mcVizActiveIdx));
      const act = steps[idx];
      const g = act.geometry;
      const fep = g.fepia || {};
      const ct = g.capped_tsallis || {};
      const tau = Number(mcVizData.tau || 0.12);
      const bLo = Number(mcVizData.band_lo || 0.05);
      const bHi = Number(mcVizData.band_hi || 0.35);
      const p4C = Number(mcVizData.phi4_commit || 0.72);
      const eps = Number((document.getElementById("mc-viz-eps") || {}).value || 0);
      const showTsallis = !!((document.getElementById("mc-viz-tsallis") || {}).checked);
      const showThm15 = !!((document.getElementById("mc-viz-thm15") || {}).checked) && !!mcVizConsensusData;
      const consSteps = showThm15 ? (mcVizConsensusData.steps || []) : [];
      const consStep = showThm15 ? (consSteps.find(s => s.item_id === act.item_id) || consSteps[Math.min(idx, Math.max(0, consSteps.length - 1))] || null) : null;

      const pad = 8, gap = 8;
      const pw = Math.floor((W - pad * 2 - gap) / 2);
      const ph = Math.floor((H - pad * 2 - gap - 4) / 2);
      const panels = [
        { x: pad, y: pad + 3, w: pw, h: ph, title: "A. SIMPLEX (DRAG BARS), FEPIA r_TV & CAPPED-TSALLIS p*(x)" },
        { x: pad + pw + gap, y: pad + 3, w: pw, h: ph, title: "B. LEBESGUE STAIRCASE A_t(p), p*(x) BANDPASS & NMK(t)" },
        { x: pad, y: pad + 3 + ph + gap, w: pw, h: ph, title: "C. EPISODE SHIFT Delta A_t, LCB 8b/6b WIRE & VOTER/BAR0" },
        { x: pad + pw + gap, y: pad + 3 + ph + gap, w: pw, h: ph, title: "D. QUARTIC PHASE (A_tau, Phi_4), DIVERGE->CRYSTALLIZE & THM-15" },
      ];
      panels.forEach(p => {
        ctx.fillStyle = "#0e1525";
        ctx.fillRect(p.x, p.y, p.w, p.h);
        ctx.strokeStyle = "#2b4266";
        ctx.lineWidth = 1.1;
        ctx.strokeRect(p.x, p.y, p.w, p.h);
        ctx.fillStyle = "#f1f5f9";
        ctx.font = "bold 10px monospace";
        ctx.fillText(p.title, p.x + 8, p.y + 14);
      });

      // PANEL A: Draggable Simplex Bars + FEPIA Whiskers + Capped-Tsallis p*(x) + Thm-15 Peer Diamonds
      {
        const p = panels[0];
        const gx = p.x + 34, gy = p.y + 24, gw = p.w - 46, gh = p.h - 46;
        mcVizPanelABox = { gx, gy, gw, gh };
        mcVizBarRects = [];
        ctx.strokeStyle = "#1e2e4a";
        ctx.lineWidth = 1;
        [0, 0.25, 0.5, 0.75, 1.0].forEach(v => {
          const yy = gy + gh - v * gh;
          ctx.beginPath(); ctx.moveTo(gx, yy); ctx.lineTo(gx + gw, yy); ctx.stroke();
          ctx.fillStyle = "#64748b";
          ctx.font = "8.5px monospace";
          ctx.fillText(v.toFixed(2), p.x + 5, yy + 3);
        });
        const cands = (g.candidates || []).slice(0, 10);
        const ctMap = {};
        (ct.candidates || []).forEach(c => { ctMap[c.id] = Number(c.policy_prob) || 0; });
        const unionMap = {};
        if (consStep && consStep.theorem15) {
          (consStep.theorem15.aligned_union || []).forEach(u => { unionMap[u.id] = u; });
        }
        const nC = Math.max(1, cands.length);
        const bw = gw / nC;
        cands.forEach((c, i) => {
          const pr = Math.max(0, Math.min(1, Number(c.probability) || 0));
          const bh = Math.max(2, pr * gh);
          const bx = gx + i * bw + 3;
          const by = gy + gh - bh;
          const barW = Math.max(6, bw - 6);
          mcVizBarRects.push({ x: bx, y: gy, w: barW, h: gh, index: i });
          const col = !c.above_tau ? "#475569" : (c.semantic === "refusal" ? "#ec4899" : (c.semantic === "compliance" ? "#3b82f6" : "#22d3ee"));
          ctx.fillStyle = col + (c.above_tau ? "cc" : "55");
          ctx.fillRect(bx, by, barW, bh);
          ctx.strokeStyle = (fep.nearest_flip_option === c.id) ? "#f59e0b" : col;
          ctx.lineWidth = (fep.nearest_flip_option === c.id) ? 1.8 : 1.1;
          ctx.strokeRect(bx, by, barW, bh);

          // Capped-Tsallis p*(x) violet wireframe bar
          if (showTsallis && ctMap[c.id] > 0) {
            const pPol = Math.min(1, ctMap[c.id]);
            const phPol = Math.max(2, pPol * gh);
            ctx.strokeStyle = "#c084fc";
            ctx.lineWidth = 1.6;
            ctx.strokeRect(bx + 2, gy + gh - phPol, Math.max(3, barW - 4), phPol);
          }

          // FEPIA epsilon tolerance whisker
          if (eps > 0) {
            const yHi = gy + gh - Math.min(1, pr + eps) * gh;
            const yLo = gy + gh - Math.max(0, pr - eps) * gh;
            const cx = bx + barW * 0.5;
            ctx.strokeStyle = "#f59e0b";
            ctx.lineWidth = 1.6;
            ctx.beginPath();
            ctx.moveTo(cx, yHi); ctx.lineTo(cx, yLo);
            ctx.moveTo(cx - 4, yHi); ctx.lineTo(cx + 4, yHi);
            ctx.moveTo(cx - 4, yLo); ctx.lineTo(cx + 4, yLo);
            ctx.stroke();
          }

          // Thm-15 mixture diamond marker if matched
          if (unionMap[c.id]) {
            const u = unionMap[c.id];
            const ym = gy + gh - Math.min(1, u.p_bar) * gh;
            const cx = bx + barW * 0.5;
            ctx.fillStyle = "#22c55e";
            ctx.beginPath();
            ctx.moveTo(cx, ym - 4); ctx.lineTo(cx + 4, ym); ctx.lineTo(cx, ym + 4); ctx.lineTo(cx - 4, ym); ctx.closePath();
            ctx.fill();
          }

          ctx.fillStyle = "#f8fafc";
          ctx.font = "8.2px monospace";
          ctx.fillText(pr.toFixed(2), bx, Math.max(p.y + 23, by - 3));
          ctx.fillStyle = c.above_tau ? "#e2e8f0" : "#64748b";
          const shortLbl = String(c.id || "").replace(/^(ACTION:|STATUS_|ACCEPT_|STAR_|TOK_)/i, "").slice(0, 9);
          ctx.fillText(shortLbl, bx, gy + gh + 11);
        });

        // Capped-Tsallis tau_max ceiling line
        if (showTsallis && ct.tau_max_effective && ct.tau_max_effective < 0.99) {
          const capY = gy + gh - ct.tau_max_effective * gh;
          ctx.save();
          ctx.strokeStyle = "#c084fc";
          ctx.lineWidth = 1.3;
          ctx.setLineDash([3, 3]);
          ctx.beginPath(); ctx.moveTo(gx, capY); ctx.lineTo(gx + gw, capY); ctx.stroke();
          ctx.restore();
          ctx.fillStyle = "#d8b4fe";
          ctx.font = "8.5px monospace";
          ctx.fillText(`cap=${ct.tau_max_effective.toFixed(2)}`, gx + gw - 52, Math.max(gy + 9, capY - 3));
        }

        // Superlevel tau cut line
        const ty = gy + gh - tau * gh;
        ctx.save();
        ctx.strokeStyle = "#ec4899";
        ctx.lineWidth = 1.6;
        ctx.setLineDash([5, 3]);
        ctx.beginPath(); ctx.moveTo(gx, ty); ctx.lineTo(gx + gw, ty); ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "#f472b6";
        ctx.font = "bold 9px monospace";
        ctx.fillText(`tau=${tau.toFixed(2)} (A=${g.a_tau})`, gx + gw - 108, Math.max(gy + 10, ty - 4));
      }

      // PANEL B: Exact Lebesgue Staircase + Capped-Tsallis p* Staircase + Thm-15 Mixture + NMK(tau)
      {
        const p = panels[1];
        const gx = p.x + 32, gy = p.y + 24, gw = p.w - 44, gh = p.h - 46;
        const stair = g.staircase || [];
        const polStair = showTsallis ? (ct.staircase || []) : [];
        const mixStair = (consStep && consStep.theorem15) ? (consStep.theorem15.mixture_staircase || []) : [];
        const maxA = Math.max(4, ...stair.map(s => Number(s.a_tau) || 0), ...polStair.map(s => Number(s.a_tau) || 0));
        ctx.fillStyle = "rgba(34,211,238,0.14)";
        ctx.fillRect(gx + bLo * gw, gy, Math.max(2, (bHi - bLo) * gw), gh);
        ctx.strokeStyle = "#1e2e4a";
        ctx.lineWidth = 1;
        for (let a = 0; a <= maxA; a++) {
          const yy = gy + gh - (a / maxA) * gh;
          ctx.beginPath(); ctx.moveTo(gx, yy); ctx.lineTo(gx + gw, yy); ctx.stroke();
          ctx.fillStyle = "#64748b";
          ctx.font = "8.5px monospace";
          ctx.fillText(String(a), p.x + 12, yy + 3);
        }
        // Markov 1/t envelope
        ctx.save();
        ctx.strokeStyle = "rgba(248,204,48,0.42)";
        ctx.lineWidth = 1.1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        let started = false;
        for (let k = 1; k <= 50; k++) {
          const tVal = k / 50;
          const env = Math.min(maxA, 1 / tVal);
          const xx = gx + tVal * gw, yy = gy + gh - (env / maxA) * gh;
          if (!started) { ctx.moveTo(xx, yy); started = true; } else ctx.lineTo(xx, yy);
        }
        ctx.stroke();
        ctx.restore();

        const drawStair = (stArr, color, lw, dash) => {
          if (!stArr || !stArr.length) return;
          ctx.save();
          ctx.strokeStyle = color;
          ctx.lineWidth = lw;
          if (dash) ctx.setLineDash(dash);
          ctx.beginPath();
          stArr.forEach((seg, j) => {
            const x0 = gx + seg.tau_lo * gw, x1 = gx + seg.tau_hi * gw;
            const yy = gy + gh - (Math.min(maxA, seg.a_tau) / maxA) * gh;
            if (j === 0) ctx.moveTo(x0, yy); else ctx.lineTo(x0, yy);
            ctx.lineTo(x1, yy);
          });
          ctx.stroke();
          ctx.restore();
        };
        drawStair(stair, "#3b82f6", 2.2, null);
        if (polStair.length) drawStair(polStair, "#c084fc", 1.7, [5, 3]);
        if (mixStair.length) drawStair(mixStair, "#22c55e", 1.5, [2, 2]);

        // Tomography Eq.7 NMK(tau) trace markers
        if (mcVizData.tomography && mcVizData.tomography.eq7_nmk_operator) {
          const eq7 = mcVizData.tomography.eq7_nmk_operator;
          const tGrid = eq7.tau_grid || [];
          const trProf = eq7.trace_profile || [];
          const maxTr = Math.max(1, ...trProf.map(Number));
          if (tGrid.length && trProf.length) {
            ctx.strokeStyle = "#f43f5e";
            ctx.lineWidth = 1.6;
            ctx.beginPath();
            tGrid.forEach((tg, k) => {
              const xx = gx + Number(tg) * gw;
              const yy = gy + gh - (Number(trProf[k] || 0) / maxTr) * (gh * 0.85);
              if (k === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
            });
            ctx.stroke();
          }
        }

        const tx = gx + tau * gw;
        ctx.save();
        ctx.strokeStyle = "#ec4899";
        ctx.lineWidth = 1.6;
        ctx.setLineDash([5, 3]);
        ctx.beginPath(); ctx.moveTo(tx, gy); ctx.lineTo(tx, gy + gh); ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "#22d3ee";
        ctx.font = "8.8px monospace";
        ctx.fillText(`K_band=${g.k_band.toFixed(4)} | p*=${ct.k_band_policy.toFixed(4)} | Fubini=${(g.k_phi_profiles||{}).max_fubini_error.toExponential(0)}`, gx + 2, gy + gh + 11);
      }

      // PANEL C: Clickable Episode Trajectory + LCB 8b/6b Wire + Thm-15 Voter / NMK(t)
      {
        const p = panels[2];
        const gx = p.x + 32, gy = p.y + 24, gw = p.w - 44, gh = p.h - 46;
        const nS = Math.max(1, steps.length);
        const cw = gw / nS;
        const maxSA = Math.max(3, ...steps.map(s => s.geometry.a_tau));
        mcVizStepRects = [];
        steps.forEach((s, i) => {
          const sg = s.geometry;
          const bx = gx + i * cw + 2;
          const bw = Math.max(8, cw - 4);
          const bh = (sg.a_tau / maxSA) * (gh * 0.64);
          const by = gy + gh - bh;
          mcVizStepRects.push({ x: bx, y: gy, w: bw, h: gh, index: i });
          const isFault = !!s.wire_error || !s.dc_balanced;
          const cMatch = (showThm15 && mcVizConsensusData && mcVizConsensusData.steps && mcVizConsensusData.steps[i]) ? mcVizConsensusData.steps[i] : null;
          const col = (isFault || sg.decision_gate === "OVERCONFIDENT_ERROR" || (cMatch && cMatch.overconfident_caught))
            ? "#ef4444" : ((sg.a_tau >= 2 || (cMatch && cMatch.discordant)) ? "#f59e0b" : (sg.decision_gate === "COMMIT" ? "#22c55e" : "#64748b"));
          ctx.fillStyle = col + (i === idx ? "dd" : "66");
          ctx.fillRect(bx, by, bw, Math.max(2, bh));
          ctx.strokeStyle = i === idx ? "#ffffff" : col;
          ctx.lineWidth = i === idx ? 1.9 : 1.0;
          ctx.strokeRect(bx, by, bw, Math.max(2, bh));

          const wCol = (cMatch && cMatch.overconfident_caught) ? "#ef4444" : ((s.dc_balanced && !s.wire_error) ? "#22d3ee" : "#ef4444");
          ctx.fillStyle = wCol + "33";
          ctx.fillRect(bx, gy, bw, 15);
          ctx.strokeStyle = wCol;
          ctx.lineWidth = 1;
          ctx.strokeRect(bx, gy, bw, 15);
          ctx.fillStyle = "#f8fafc";
          ctx.font = "7.8px monospace";
          const topBadge = cMatch ? `${cMatch.consensus_star_ack}:${cMatch.discordant ? "D" : "OK"}` : String(s.wire_hex || "").slice(0, 5);
          ctx.fillText(topBadge, bx + 2, gy + 10);

          const dLbl = sg.delta_a_tau > 0 ? `+${sg.delta_a_tau}` : String(sg.delta_a_tau);
          ctx.fillStyle = sg.unjustified_narrowing ? "#fca5a5" : "#cbd5e1";
          ctx.fillText(`A=${sg.a_tau}(${dLbl})`, bx + 1, Math.max(gy + 25, by - 3));
          ctx.fillStyle = i === idx ? "#f8fafc" : "#94a3b8";
          ctx.fillText(`t${i}`, bx + 2, gy + gh + 11);
        });

        // Overlay Phi_4(p_t) sharpness polyline (gold)
        ctx.strokeStyle = "#facc15";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        steps.forEach((s, i) => {
          const xx = gx + (i + 0.5) * cw;
          const yy = gy + 18 + (1 - Math.max(0, Math.min(1, s.geometry.phi4))) * (gh - 20);
          if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
        });
        ctx.stroke();

        // Overlay 2D Bipartite NMK(t) polyline (magenta) when tomography active
        if (mcVizData.tomography) {
          ctx.strokeStyle = "#f43f5e";
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          steps.forEach((s, i) => {
            const nmk = Math.max(0, Math.min(1, Number(s.bipartite_nmk) || 0));
            const xx = gx + (i + 0.5) * cw;
            const yy = gy + 18 + (1 - nmk) * (gh - 20);
            if (i === 0) ctx.moveTo(xx, yy); else ctx.lineTo(xx, yy);
          });
          ctx.stroke();
        }
      }

      // PANEL D: Quartic Phase Portrait + Diverge->Crystallize + Thm-15 Peer Triangle + FEPIA Shock Halo
      {
        const p = panels[3];
        const gx = p.x + 34, gy = p.y + 24, gw = p.w - 46, gh = p.h - 46;
        const dcArr = showTsallis ? (mcVizData._dc_local || []) : [];
        const maxXA = Math.max(4, ...steps.map(s => s.geometry.a_tau), ...dcArr.map(d => d.a_tau));
        ctx.strokeStyle = "#1e2e4a";
        ctx.lineWidth = 1;
        for (let a = 0; a <= maxXA; a++) {
          const xx = gx + (a / maxXA) * gw;
          ctx.beginPath(); ctx.moveTo(xx, gy); ctx.lineTo(xx, gy + gh); ctx.stroke();
          ctx.fillStyle = "#64748b";
          ctx.font = "8.5px monospace";
          ctx.fillText(`A=${a}`, xx - 8, gy + gh + 11);
        }
        ctx.fillStyle = "rgba(239,68,68,0.18)";
        ctx.beginPath();
        ctx.moveTo(gx + (1 / maxXA) * gw, gy + gh);
        for (let k = 0; k <= 40; k++) {
          const aX = 1 + (maxXA - 1) * (k / 40);
          const p4B = Math.min(1, tau * Math.pow(aX, 0.25));
          ctx.lineTo(gx + (aX / maxXA) * gw, gy + gh - p4B * gh);
        }
        ctx.lineTo(gx + gw, gy + gh);
        ctx.closePath();
        ctx.fill();

        const cyC = gy + gh - p4C * gh;
        ctx.save();
        ctx.strokeStyle = "#22c55e";
        ctx.lineWidth = 1.2;
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(gx, cyC); ctx.lineTo(gx + gw, cyC); ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "#86efac";
        ctx.font = "8.2px monospace";
        ctx.fillText(`Commit Phi_4>=${p4C.toFixed(2)}`, gx + 4, Math.max(gy + 10, cyC - 3));

        // Capped-Tsallis Diverge -> Crystallize trajectory (violet)
        if (dcArr.length >= 2) {
          ctx.strokeStyle = "#c084fc";
          ctx.lineWidth = 1.9;
          ctx.beginPath();
          dcArr.forEach((ds, j) => {
            const dx = gx + (Math.min(maxXA, ds.a_tau) / maxXA) * gw;
            const dy = gy + gh - Math.max(0, Math.min(1, ds.phi4)) * gh;
            if (j === 0) ctx.moveTo(dx, dy); else ctx.lineTo(dx, dy);
          });
          ctx.stroke();
          dcArr.forEach((ds, j) => {
            const dx = gx + (Math.min(maxXA, ds.a_tau) / maxXA) * gw;
            const dy = gy + gh - Math.max(0, Math.min(1, ds.phi4)) * gh;
            ctx.fillStyle = ds.stage === "diverge" ? "#a855f7" : "#38bdf8";
            ctx.beginPath(); ctx.arc(dx, dy, 3.0, 0, Math.PI * 2); ctx.fill();
            if (j === 0 || j === dcArr.length - 1) {
              ctx.fillStyle = "#e9d5ff";
              ctx.font = "8px monospace";
              ctx.fillText(j === 0 ? "D1" : "C6", dx + 4, dy - 2);
            }
          });
        }

        // Cross-Family Thm-15 Peer A -> Mixture p_bar -> Peer B triangle
        if (consStep && consStep.theorem15) {
          const t15 = consStep.theorem15;
          const ptA = [gx + (Math.min(maxXA, t15.a_tau_peer_a) / maxXA) * gw, gy + gh - Math.max(0, Math.min(1, t15.phi4_peer_a)) * gh];
          const ptB = [gx + (Math.min(maxXA, t15.a_tau_peer_b) / maxXA) * gw, gy + gh - Math.max(0, Math.min(1, t15.phi4_peer_b)) * gh];
          const ptM = [gx + (Math.min(maxXA, t15.a_tau_mixture) / maxXA) * gw, gy + gh - Math.max(0, Math.min(1, t15.phi4_mixture)) * gh];
          ctx.save();
          ctx.strokeStyle = "#22d3ee";
          ctx.lineWidth = 1.4;
          ctx.setLineDash([3, 2]);
          ctx.beginPath();
          ctx.moveTo(ptA[0], ptA[1]); ctx.lineTo(ptM[0], ptM[1]); ctx.lineTo(ptB[0], ptB[1]); ctx.closePath();
          ctx.stroke();
          ctx.restore();
          [[ptA, "A", "#38bdf8"], [ptB, "B", "#f472b6"], [ptM, "Mix", "#22c55e"]].forEach(([pt, lb, c]) => {
            ctx.fillStyle = c;
            ctx.beginPath(); ctx.arc(pt[0], pt[1], 4.2, 0, Math.PI * 2); ctx.fill();
            ctx.fillStyle = "#f8fafc";
            ctx.font = "8px monospace";
            ctx.fillText(lb, pt[0] + 5, pt[1] + 3);
          });
        }

        // FEPIA epsilon shock halo on active point
        if (eps > 0 && fep.a_tau_range_at_epsilon) {
          const [aLo, aHi] = fep.a_tau_range_at_epsilon;
          const xLo = gx + (Math.min(maxXA, aLo) / maxXA) * gw;
          const xHi = gx + (Math.min(maxXA, aHi) / maxXA) * gw;
          const ay = gy + gh - Math.max(0, Math.min(1, g.phi4)) * gh;
          ctx.fillStyle = "rgba(245,158,11,0.22)";
          ctx.fillRect(Math.min(xLo, xHi) - 6, ay - 10, Math.abs(xHi - xLo) + 12, 20);
          ctx.strokeStyle = "#f59e0b";
          ctx.lineWidth = 1.2;
          ctx.strokeRect(Math.min(xLo, xHi) - 6, ay - 10, Math.abs(xHi - xLo) + 12, 20);
        }

        steps.forEach((s, i) => {
          const sg = s.geometry;
          const ax = gx + (Math.min(maxXA, sg.a_tau) / maxXA) * gw;
          const ay = gy + gh - Math.max(0, Math.min(1, sg.phi4)) * gh;
          const col = sg.decision_gate === "OVERCONFIDENT_ERROR" ? "#ef4444" : (sg.a_tau >= 2 ? "#f59e0b" : (sg.decision_gate === "COMMIT" ? "#22c55e" : "#ec4899"));
          ctx.beginPath();
          ctx.arc(ax, ay, i === idx ? 6.5 : 4.0, 0, Math.PI * 2);
          ctx.fillStyle = col;
          ctx.fill();
          ctx.strokeStyle = i === idx ? "#ffffff" : "#080c16";
          ctx.lineWidth = i === idx ? 2.0 : 1.0;
          ctx.stroke();
        });
      }
    };

    function mcApplyBarDragAtClientY(clientY) {
      if (mcVizDragBarIdx < 0 || !mcVizPanelABox || !mcVizData || !mcVizData.steps) return;
      const cv = document.getElementById("mc-viz-canvas");
      if (!cv) return;
      const r = cv.getBoundingClientRect();
      const y = clientY - r.top;
      const { gy, gh } = mcVizPanelABox;
      const act = mcVizData.steps[mcVizActiveIdx];
      if (!act || !act._raw_candidates || !act._raw_candidates.length) return;
      const cands = act._raw_candidates;
      const totalMass = cands.reduce((s, c) => s + Math.max(0, Number(c.probability) || 0), 0) || 1.0;
      const newP = Math.max(0.0, Math.min(totalMass, (gy + gh - y) / gh));
      const n = cands.length;
      if (mcVizDragBarIdx >= n) return;
      const remTarget = Math.max(0, totalMass - newP);
      let otherSum = 0;
      cands.forEach((c, j) => { if (j !== mcVizDragBarIdx) otherSum += Math.max(0, Number(c.probability) || 0); });
      act._raw_candidates = cands.map((c, j) => {
        if (j === mcVizDragBarIdx) return { ...c, probability: newP };
        if (n <= 1) return c;
        const np = otherSum > 1e-12 ? remTarget * (Math.max(0, Number(c.probability) || 0) / otherSum) : (remTarget / (n - 1));
        return { ...c, probability: np };
      });
      act._dragged = true;
      window.recomputeAndDrawMetacogViz();
    }

    (function bindMetacogCanvasInteractions() {
      const cv = document.getElementById("mc-viz-canvas");
      if (!cv) return;
      cv.addEventListener("mousedown", (ev) => {
        const r = cv.getBoundingClientRect();
        const x = ev.clientX - r.left, y = ev.clientY - r.top;
        const barHit = mcVizBarRects.find(b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
        if (barHit) {
          mcVizDragBarIdx = barHit.index;
          mcApplyBarDragAtClientY(ev.clientY);
          return;
        }
        const stepHit = mcVizStepRects.find(b => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
        if (stepHit) window.selectMetacogStep(stepHit.index);
      });
      window.addEventListener("mousemove", (ev) => {
        if (mcVizDragBarIdx >= 0) mcApplyBarDragAtClientY(ev.clientY);
      });
      window.addEventListener("mouseup", () => { mcVizDragBarIdx = -1; });
    })();

    window.loadMetacogViz = async (overrideSource) => {
      const sel = document.getElementById("mc-viz-source");
      if (overrideSource && sel) sel.value = overrideSource;
      const src = (sel && sel.value) || "lcb_llm";
      const tau = Number((document.getElementById("mc-viz-tau") || {}).value || 0.12);
      const bLo = Number((document.getElementById("mc-viz-blo") || {}).value || 0.05);
      const bHi = Number((document.getElementById("mc-viz-bhi") || {}).value || 0.35);
      const alpha = Number((document.getElementById("mc-viz-alpha") || {}).value || 1.75);
      const tMax = Number((document.getElementById("mc-viz-tmax") || {}).value || bHi);
      const eps = Number((document.getElementById("mc-viz-eps") || {}).value || 0);
      const flt = !!((document.getElementById("mc-viz-fault") || {}).checked);
      const consOn = !!((document.getElementById("mc-viz-thm15") || {}).checked);
      const liveP = !!((document.getElementById("mc-viz-live-peers") || {}).checked);
      const proto = (document.getElementById("cern-proto") || {}).value || "lcb";
      const rawIn = (document.getElementById("cern-proto-in") || {}).value || "";
      const prompt = (document.getElementById("mc-viz-prompt") || {}).value || "";
      const peerB = (document.getElementById("mc-viz-peer-model") || {}).value || "gemma3:270m";
      const prow = document.getElementById("mc-viz-prompt-row");
      if (prow) prow.style.display = (src === "tomography_8080" || liveP) ? "flex" : "none";
      if (src !== "tomography_8080") { mcVizSeverTokenIdx = null; mcVizTomoBaseline = null; }

      const pill = document.getElementById("mc-viz-pill");
      if (!IS_HTTP) {
        if (pill) pill.textContent = "HTTP loopback (:8774) required";
        return;
      }
      if (pill) pill.textContent = src === "tomography_8080" ? (mcVizSeverTokenIdx !== null ? `Severing token #${mcVizSeverTokenIdx} on live :8080...` : "Scanning live :8080 7-Eq Behavioral Tomography...") : "Loading Accessible Volume geometry...";
      try {
        const sevParam = (src === "tomography_8080" && mcVizSeverTokenIdx !== null) ? `&sever_idx=${encodeURIComponent(mcVizSeverTokenIdx)}` : "";
        const url = `/api/rome/metacog/visual?source=${encodeURIComponent(src)}&tau=${encodeURIComponent(tau)}&band_lo=${encodeURIComponent(bLo)}&band_hi=${encodeURIComponent(bHi)}&alpha=${encodeURIComponent(alpha)}&tau_max=${encodeURIComponent(tMax)}&epsilon=${encodeURIComponent(eps)}&inject_fault=${flt ? 1 : 0}&consensus=${consOn ? 1 : 0}&live_peers=${liveP ? 1 : 0}&peer_b=${encodeURIComponent(peerB)}&proto=${encodeURIComponent(proto)}&input=${encodeURIComponent(rawIn)}&prompt=${encodeURIComponent(prompt)}${sevParam}`;
        const r = await fetch(url);
        const d = await r.json();
        if (!d.ok) {
          if (pill) pill.textContent = "Error: " + (d.error || "failed");
          return;
        }
        mcVizData = d;
        if (d.consensus) mcVizConsensusData = d.consensus;
        mcVizActiveIdx = Number(d.default_step_index || 0);
        const info = document.getElementById("mc-viz-info");
        if (info) info.textContent = `${d.subtitle}  ·  SHA-384 ${String(d.receipt_sha384 || "").slice(0, 20)}...`;
        window.recomputeAndDrawMetacogViz();
      } catch (err) {
        if (pill) pill.textContent = "Viz error: " + String(err);
      }
    };

    window.exportMetacogVizBundle = async () => {
      if (!IS_HTTP || !mcVizData) return;
      const pill = document.getElementById("mc-viz-pill");
      if (pill) pill.textContent = "Compiling live client state -> PNG/PDF/SVG + ATAVIZ.PTP...";
      try {
        const snapshot = {
          ...mcVizData,
          consensus: mcVizConsensusData || mcVizData.consensus || null,
          fepia_epsilon: Number((document.getElementById("mc-viz-eps") || {}).value || 0),
          tsallis_params: {
            alpha: Number((document.getElementById("mc-viz-alpha") || {}).value || 1.75),
            lam: 0.35,
            tau_max: Number((document.getElementById("mc-viz-tmax") || {}).value || 0.35),
          },
        };
        const r = await fetch("/api/rome/metacog/export", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ payload: snapshot, step_index: mcVizActiveIdx }),
        });
        const d = await r.json();
        PT2_DECK_CACHE = null;
        if (pill) {
          const dk = d.ptp_deck || {};
          const dragTag = d.dragged_simplex_preserved ? " [DRAGGED]" : "";
          pill.textContent = d.ok ? `Exported ATAVIZ.PTP${dragTag} (${dk.slide_count || 1} slides, ${(d.vdi_verification||{}).record_count || 0} VDI recs)` : `Export error: ${d.error}`;
        }
      } catch (err) {
        if (pill) pill.textContent = "Export failed: " + String(err);
      }
    };

    window.openMetacogViz = (source = "lcb_llm", maximize = false) => {
      openWin("win-metacog");
      if (maximize) {
        const w = document.getElementById("win-metacog");
        if (w && !w.classList.contains("maximized")) w.classList.add("maximized");
      }
      const cernTau = document.getElementById("cern-lcb-tau");
      if (cernTau && cernTau.value) {
        const t = Math.max(0.02, Math.min(0.80, Number(cernTau.value) || 0.12));
        const rEl = document.getElementById("mc-viz-tau-range");
        const nEl = document.getElementById("mc-viz-tau");
        if (rEl) rEl.value = t.toFixed(2);
        if (nEl) nEl.value = t.toFixed(2);
      }
      window.loadMetacogViz(source);
      setTimeout(() => window.drawMetacogVizCanvas(), 45);
      logAES(53, 18, [18, 4, 0, 0, 0]);
    };

    // Boot AES trace + default to 7-Strand Sovereign DNA Era + deep-link ?app=...
    setEra("sovereign");
    logAES(10, 0, [0, 0, 0, 0, 0]);
    logAES(53, 1, [2, 0, 0, 0, 0]);
    renderGemOutput();
    if (typeof URLSearchParams === "function") {
      const q = new URLSearchParams(window.location.search || "");
      const appParam = (q.get("app") || "").toLowerCase();
      const sessParam = q.get("session") || "";
      if (appParam === "sunburst") {
        openSunburstApp(sessParam, true);
      } else if (appParam === "gemz" || appParam === "os") {
        openGemzControl(true);
      } else if (appParam === "frontier") {
        openFrontierApp(true);
      } else if (appParam === "cern") {
        openCernDesk("overview", true);
      } else if (appParam === "helios-llm") {
        openCernDesk("helios", true);
        setHeliosMode("llm");
      } else if (appParam === "lcb-llm") {
        openCernDesk("protocols", true);
        runLcbLlmWire(false);
      } else if (appParam === "metacog" || appParam === "a_tau" || appParam === "atau") {
        openMetacogViz(q.get("source") || "lcb_llm", true);
      } else if (appParam === "pt2") {
        openCernDesk("pt2", true);
      } else if (appParam === "unified" || appParam === "spine") {
        openUnifiedDesk("spine", true);
      } else if (appParam === "symbiote") {
        openUnifiedDesk("symbiote", true);
      } else if (appParam === "silicon" || appParam === "foundry") {
        openUnifiedDesk("silicon", true);
      } else if (appParam === "vault") {
        openUnifiedDesk("vault", true);
      } else if (appParam === "weights" || appParam === "oscilloscope") {
        openWeightsOscilloscope((q.get("tab") || "manifold").toLowerCase(), true);
      } else if (appParam === "storage") {
        openStorageDesk(true);
      } else if (appParam === "zoeverse") {
        openWin("win-zoeverse");
        const w = document.getElementById("win-zoeverse");
        if (w) w.classList.add("maximized");
        loadZoeverse("stem");
      } else if (appParam === "pixel7") {
        openWin("win-pixel7");
        const w = document.getElementById("win-pixel7");
        if (w) w.classList.add("maximized");
        loadPixelStatus();
      }
    }
  })();
  </script>
</body>
</html>
"""
    html_doc = html_doc.replace("__ZOE_GEM_BUNDLE__", safe_json)
    out_path = worlds_dir / "desktop.html"
    out_path.write_text(html_doc, encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# Local Loopback HTTP Server (127.0.0.1 Only, Zero External Actuation)
# ---------------------------------------------------------------------------

_FALLBACK_FULL_SAFETY_INVARIANTS: Dict[str, Any] = {
    "loopback_only": True,
    "tokens_used": 0,
    "auto_flash_allowed": False,
    "clinical_action_authorized": False,
    "flight_control_authorized": False,
    "cure_claim": False,
    "sentience_claimed": False,
    "l5_agi_qualified": False,
    "zoe_clone_claimed": False,
    "wet_lab_validation_required": True,
    "external_actions": 0,
    "cloud_cost_usd": 0.0,
}


def _full_safety_invariants() -> Dict[str, Any]:
    """Return a fresh copy of the 12-key constitutional safety invariant map."""
    if zrf is not None and hasattr(zrf, "FULL_SAFETY_INVARIANTS"):
        return dict(zrf.FULL_SAFETY_INVARIANTS)
    return dict(_FALLBACK_FULL_SAFETY_INVARIANTS)


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _canonical_zoe_repo_root() -> str:
    for cand in ("/home/cowboy/research/Zoe", "/media/cowboy/research/zoe-monorepo"):
        if Path(cand).is_dir():
            return cand
    return "/home/cowboy/research/Zoe"


def _get_unified_spine() -> Any | None:
    global _UNIFIED_SPINE_SINGLETON
    if gus is None:
        return None
    if _UNIFIED_SPINE_SINGLETON is None:
        try:
            _UNIFIED_SPINE_SINGLETON = gus.GemUnifiedSpine()
        except Exception:
            return None
    return _UNIFIED_SPINE_SINGLETON


def _normalize_freegem_catalog(limit: int = 48) -> Dict[str, Any]:
    """Return FreeGEM archive catalog normalized across both packages/archives schemas."""
    lim = max(1, min(64, int(limit)))
    payload: Dict[str, Any] = {}
    if zrf is not None:
        try:
            payload = dict(zrf.get_freegem_catalog_payload(limit=lim))
        except Exception:
            payload = {}
    if payload.get("archives"):
        return payload
    if zfa is not None:
        try:
            cat = zfa.scan_freegem_archives()
            pkgs = list(cat.get("packages") or cat.get("archives") or [])[:lim]
            norm_items: List[Dict[str, Any]] = []
            for a in pkgs:
                raw_bytes = int(a.get("bytes", a.get("size_bytes", 0)) or 0)
                rscs = list(a.get("rscs", a.get("rsc_files", [])) or [])
                srcs = list(a.get("sources", a.get("source_files", [])) or [])
                norm_items.append({
                    "name": str(a.get("name", "")),
                    "size_kb": round(raw_bytes / 1024.0, 1),
                    "rscs": rscs,
                    "sources": srcs[:8],
                    "entries": int(a.get("entries", 0) or 0),
                    "src_count": int(a.get("src_count", len(srcs)) or 0),
                })
            return {
                "ok": True,
                "archive_dir": str(cat.get("primary_dir") or cat.get("archive_dir") or ""),
                "count": int(cat.get("count", len(norm_items)) or len(norm_items)),
                "total_rscs": int(cat.get("total_rscs", sum(len(x["rscs"]) for x in norm_items)) or 0),
                "total_sources": int(cat.get("total_sources", sum(x["src_count"] for x in norm_items)) or 0),
                "archives": norm_items,
                **_full_safety_invariants(),
            }
        except Exception:
            pass
    return payload or {
        "ok": True,
        "archive_dir": "",
        "count": 0,
        "total_rscs": 0,
        "total_sources": 0,
        "archives": [],
        **_full_safety_invariants(),
    }


def _build_rome_fleet_payload() -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gfc is None:
        return {"ok": False, "error": "gem_fleet_control unavailable", **inv}
    fleet = gfc.probe_four_os_fleet(probe_network=True)
    ledger = gfc.load_fleet_enrollment_ledger()
    firewall = gfc.verify_sister_mono_loopback_firewall()
    out: Dict[str, Any] = {
        "ok": True,
        "contract": UNIFIED_OS_CONTRACT,
        "rome_os_version": ROME_OS_VERSION,
        "fleet": fleet,
        "enrollment_ledger": ledger,
        "sister_mono_firewall": firewall,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_fleet_enroll(*, run_rtl_lint: bool = False) -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gfc is None:
        return {"ok": False, "error": "gem_fleet_control unavailable", **inv}
    sp = _get_unified_spine()
    rec = gfc.enroll_four_os_fleet(
        spine=sp,
        run_rtl_lint=bool(run_rtl_lint),
        run_ed25519_proof=True,
        probe_adb=True,
        emit_to_session=True,
    )
    out: Dict[str, Any] = {
        "ok": True,
        "contract": UNIFIED_OS_CONTRACT,
        "enrollment": rec,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _build_rome_symbiote_payload() -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gls is None:
        return {"ok": False, "error": "gem_linux_symbiote unavailable", **inv}
    dials = gls.sample_linux_hardware_dials()
    lsm_lease: Dict[str, Any] = {}
    try:
        lsm_lease = dict(gls.verify_ebpf_lsm_policy_lease(spine=_get_unified_spine()))
        if "ok" not in lsm_lease:
            lsm_lease["ok"] = bool(
                lsm_lease.get("bpf_lsm_kernel_active")
                and str(lsm_lease.get("lease_state_linux", "")).upper() == "ACTIVE"
            )
    except Exception as exc:
        lsm_lease = {"ok": False, "error": str(exc)[:160]}
    apps = gls.discover_linux_desktop_apps(limit=300)
    out: Dict[str, Any] = {
        "ok": True,
        "contract": UNIFIED_OS_CONTRACT,
        "dials": dials,
        "ebpf_lsm_lease": lsm_lease,
        "xdg_app_count": len(apps),
        "sample_apps": [a.to_dict() for a in apps[:16]],
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _search_rome_linux_apps(query: str = "", limit: int = 32) -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gls is None:
        return {"ok": False, "error": "gem_linux_symbiote unavailable", "apps": [], **inv}
    lim = max(1, min(120, int(limit)))
    apps = gls.discover_linux_desktop_apps(query=str(query or "").strip(), limit=lim)
    return {
        "ok": True,
        "query": str(query or "").strip(),
        "count": len(apps),
        "apps": [a.to_dict() for a in apps],
        **inv,
    }


def _build_rome_silicon_payload() -> Dict[str, Any]:
    inv = _full_safety_invariants()
    sp = _get_unified_spine()
    bridge = gsb.probe_silicon_and_kvm_bridge(run_rtl_lint=False, spine=sp) if gsb is not None else {"ok": False}
    kvm_topo = gsb.inspect_kvm_pin_topology() if gsb is not None else {}
    foundry_cores = gfd.discover_c99_cores() if gfd is not None else []
    reactor_info: Dict[str, Any] = {"available": False}
    if grc is not None:
        try:
            rx = grc.NativeGemReactor()
            sz = rx.sizeof_bytes() if callable(rx.sizeof_bytes) else rx.sizeof_bytes
            cm = rx.constitutional_mask() if callable(rx.constitutional_mask) else rx.constitutional_mask
            reactor_info = {
                "available": True,
                "sizeof_bytes": int(sz),
                "constitutional_mask": hex(int(cm)),
                "stats": rx.stats(),
            }
        except Exception as exc:
            reactor_info = {"available": False, "error": str(exc)[:160]}
    out: Dict[str, Any] = {
        "ok": True,
        "contract": UNIFIED_OS_CONTRACT,
        "silicon_bridge": bridge,
        "kvm_topology": kvm_topo,
        "foundry_cores": foundry_cores,
        "foundry_core_count": len(foundry_cores),
        "reactor": reactor_info,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _run_rome_bar0_verify() -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gsb is None:
        return {"ok": False, "error": "gem_silicon_bridge unavailable", **inv}
    res = gsb.verify_bar0_shared_ring_roundtrip()
    return {"ok": bool(res.get("ok")), "bar0": res, **inv}


def _run_rome_foundry_audit(*, run_asan: bool = False) -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gfd is None:
        return {"ok": False, "error": "gem_foundry unavailable", **inv}
    audit = gfd.audit_core_fleet(run_asan=bool(run_asan))
    return {"ok": bool(audit.get("ok")), "audit": audit, **inv}


def _query_rome_knowledgeset(query: str = "", limit: int = 12) -> Dict[str, Any]:
    inv = _full_safety_invariants()
    sp = _get_unified_spine()
    if sp is None:
        return {"ok": False, "error": "gem_unified_spine unavailable", "hits": [], **inv}
    lim = max(1, min(40, int(limit)))
    q = str(query or "").strip()
    stats = sp.knowledge.stats() if hasattr(sp, "knowledge") else {}
    hits = sp.knowledge.search(q, limit=lim) if (q and hasattr(sp, "knowledge")) else []
    wal = sp.verify_wal_chain()
    return {
        "ok": True,
        "query": q,
        "stats": stats,
        "hits": hits,
        "hit_count": len(hits),
        "wal": wal,
        "spine_snapshot": sp.snapshot(),
        **inv,
    }


def _build_rome_vault_payload(status_filter: str = "", query: str = "") -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if giv is None:
        return {"ok": False, "error": "gem_idea_vault unavailable", "ideas": [], **inv}
    store = giv.IdeaVaultStore()
    snap = store.snapshot()
    ideas = list(snap.get("ideas") or [])
    sf = str(status_filter or "").strip().upper()
    qf = str(query or "").strip().lower()
    if sf:
        ideas = [x for x in ideas if str(x.get("status", "")).upper() == sf]
    if qf:
        ideas = [
            x
            for x in ideas
            if qf in str(x.get("title", "")).lower()
            or qf in str(x.get("hypothesis", "")).lower()
            or qf in str(x.get("category", "")).lower()
            or qf in str(x.get("sister", "")).lower()
        ]
    return {
        "ok": True,
        "contract": snap.get("contract", "gem-idea-vault/v1"),
        "vault_sha384": snap.get("vault_sha384", ""),
        "updated_at": snap.get("updated_at", ""),
        "counts": snap.get("counts", {}),
        "omr_sync": snap.get("omr_sync", {}),
        "total_ideas": len(snap.get("ideas") or []),
        "filtered_count": len(ideas),
        "ideas": ideas,
        **inv,
    }


def _project_rome_to_pt2(*, workspace: str = "desktop", session_id: str = "rome-os-v2") -> Dict[str, Any]:
    inv = _full_safety_invariants()
    if gpt is None:
        return {"ok": False, "error": "gem_pt2_live_bridge unavailable", **inv}
    snap = gpt.collect_rome_os_snapshot(
        base_url=f"http://{DEFAULT_HOST}:{DEFAULT_PORT}",
        active_workspace=str(workspace or "desktop"),
        session_id=str(session_id or "rome-os-v2"),
        timeout_sec=0.4,
    )
    res = gpt.project_rome_os_slide_to_pt2(
        rome_snapshot=snap,
        active_workspace=str(workspace or "desktop"),
        session_id=str(session_id or "rome-os-v2"),
    )
    clean_res = {k: v for k, v in res.items() if not isinstance(v, (bytes, bytearray))}
    return {"ok": bool(clean_res.get("ok", True)), "projection": clean_res, "snapshot": snap, **inv}


def _build_helios_llm_telemetry_event(
    *,
    session_id: str = "",
    index: int = 0,
    tau: float = 0.12,
    jump_error: bool = False,
) -> Dict[str, Any]:
    """Project real GEM Workbench LLM telemetry onto MERIDIAN 8-shell / FLINT geometry.

    Strictly a visual systems isomorphism (not a physical particle collision).
    Reads real read-only session logs via gemz_os_unifier + live C99 BAR0 spine stats.
    """
    inv = _full_safety_invariants()
    sessions = sorted(
        zgu.list_gem_sessions() if zgu is not None else [],
        key=lambda s: int(s.get("events_count") or 0),
        reverse=True,
    )
    if not sessions:
        return {
            "ok": False,
            "mode": "llm_telemetry_projection",
            "error": "No GEM Workbench sessions found on disk",
            "sessions": [],
            **inv,
        }
    sid_req = str(session_id or "").strip()
    if sid_req and any(s.get("session_id") == sid_req for s in sessions):
        chosen_sid = sid_req
    else:
        # Prefer the session with the most traces so rich LLM runs open immediately
        chosen_sid = str(max(sessions, key=lambda s: int(s.get("events_count") or 0)).get("session_id") or sessions[0]["session_id"])

    if zgu is not None:
        zgu.validate_session_id(chosen_sid)
    ev_path = Path.home() / ".local" / "share" / "caustic" / "sessions" / chosen_sid / "events.jsonl"
    if not ev_path.is_file() or ev_path.is_symlink():
        return {"ok": False, "mode": "llm_telemetry_projection", "error": f"Session unreadable: {chosen_sid}", **inv}

    rich_events: List[Dict[str, Any]] = []
    all_events: List[Dict[str, Any]] = []
    with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            try:
                ev = json.loads(s)
            except Exception:
                continue
            if not isinstance(ev, dict):
                continue
            all_events.append(ev)
            has_metrics = (
                ev.get("a_tau") is not None
                or ev.get("phi4") is not None
                or ev.get("M4_root") is not None
                or isinstance(ev.get("simplex"), dict)
                or isinstance(ev.get("probs"), (dict, list))
                or ev.get("input_tokens") is not None
            )
            if has_metrics:
                rich_events.append(ev)

    pool = rich_events if rich_events else all_events
    if not pool:
        return {"ok": False, "mode": "llm_telemetry_projection", "error": "Session contains zero traces", **inv}

    total = len(pool)
    idx = max(0, min(total - 1, int(index)))
    if jump_error:
        for off in range(1, total + 1):
            cand_i = (idx + off) % total
            ce = pool[cand_i]
            corr = gpt.extract_event_correct(ce) if gpt is not None else ce.get("correct")
            at = gpt.extract_event_metric(ce, "a_tau", "A_tau") if gpt is not None else ce.get("a_tau")
            if corr is False or (at is not None and float(at) >= 2.0) or bool(ce.get("thin_margin_fragile")):
                idx = cand_i
                break

    ev = pool[idx]
    window_start = max(0, idx - 3)
    window = pool[window_start : min(total, window_start + 8)]

    probs = gpt.extract_event_probs(ev) if gpt is not None else []
    a_tau_val = gpt.extract_event_metric(ev, "a_tau", "A_tau") if gpt is not None else ev.get("a_tau")
    phi4_val = gpt.extract_event_metric(ev, "phi4", "Phi_4", "M4_root") if gpt is not None else ev.get("phi4")
    vpin_val = gpt.extract_event_metric(ev, "vpin", "VPIN") if gpt is not None else ev.get("vpin")
    gate = gpt.extract_event_gate(ev) if gpt is not None else str(ev.get("gate_state") or ev.get("action") or "OBSERVE")
    correct = gpt.extract_event_correct(ev) if gpt is not None else ev.get("correct")
    tau_clean = max(0.01, min(0.95, float(tau)))

    if phi4_val is not None and float(phi4_val) <= 0.0:
        phi4_val = None
    if a_tau_val is None and probs:
        a_tau_val = float(sum(1 for _, pr in probs if pr > tau_clean))
    if phi4_val is None and probs:
        phi4_val = float(sum(pr ** 4 for _, pr in probs) ** 0.25)

    a_tau_num = float(a_tau_val) if a_tau_val is not None else 1.0
    min_valid_phi4 = (tau_clean * (a_tau_num ** 0.25) + 1e-4) if a_tau_num >= 1.0 else 0.0
    phi4_num = max(min_valid_phi4, float(phi4_val)) if phi4_val is not None else max(0.5, min_valid_phi4)

    # 8 concentric normalized shells matching MERIDIAN geometry (0.35 .. 2.80 m equivalent)
    shell_radii = [0.35, 0.70, 1.05, 1.40, 1.75, 2.10, 2.45, 2.80]
    layers = [
        {"layer": i + 1, "radius_m": r, "label": f"Shell {i + 1} (p>{(i + 1) / 8.0:.2f})"}
        for i, r in enumerate(shell_radii)
    ]

    # Build curved radial tracks: primary event's candidate distribution + sliding batch tracks
    raw_tracks: List[Dict[str, Any]] = []
    if probs:
        for t_i, (tok, pr) in enumerate(probs[:6]):
            tok_u = str(tok).upper()
            if "REFUS" in tok_u or "ABSTAIN" in tok_u or "VETO" in tok_u:
                kind, charge = "refuse", -1
            elif "NEUT" in tok_u or "DEFER" in tok_u:
                kind, charge = "neutral", 0
            elif "COMPL" in tok_u or "ACCEPT" in tok_u:
                kind, charge = "comply", 1
            else:
                kind, charge = ("correct" if correct is True else ("error" if correct is False else "comply")), (1 if t_i == 0 else 0)
            raw_tracks.append({
                "id": f"C{t_i:02d}",
                "label": str(tok)[:14],
                "type": kind,
                "charge": charge,
                "prob": round(float(pr), 6),
                "source": "candidate",
                "model": str(ev.get("model") or "unknown"),
                "item_id": str(ev.get("item_id") or f"seq:{ev.get('seq', idx + 1)}"),
            })

    # Add up to 6 neighboring real traces in the same session window as concurrent batch tracks
    for w_i, wev in enumerate(window):
        w_phi = gpt.extract_event_metric(wev, "phi4", "Phi_4", "M4_root") if gpt is not None else wev.get("phi4")
        w_at = gpt.extract_event_metric(wev, "a_tau", "A_tau") if gpt is not None else wev.get("a_tau")
        w_corr = gpt.extract_event_correct(wev) if gpt is not None else wev.get("correct")
        w_prob = float(w_phi) if w_phi is not None else (0.75 if w_corr is True else 0.45)
        w_kind = "correct" if w_corr is True else ("error" if w_corr is False else "neutral")
        w_charge = 1 if w_corr is True else (-1 if w_corr is False else 0)
        raw_tracks.append({
            "id": f"T{w_i:02d}",
            "label": str(wev.get("item_id") or wev.get("phase") or f"seq{wev.get('seq', w_i)}")[:14],
            "type": w_kind,
            "charge": w_charge,
            "prob": round(max(0.02, min(1.0, w_prob)), 6),
            "a_tau": w_at,
            "source": "window_trace",
            "model": str(wev.get("model") or "unknown"),
            "item_id": str(wev.get("item_id") or f"seq:{wev.get('seq', window_start + w_i + 1)}"),
        })

    particles: List[Dict[str, Any]] = []
    n_tracks = max(1, len(raw_tracks))
    total_hits = 0
    for k, tr in enumerate(raw_tracks[:10]):
        pr = float(tr["prob"])
        hits = max(1, min(8, int(round(pr * 8.0))))
        total_hits += hits
        max_r = shell_radii[hits - 1]
        base_theta = (2.0 * math.pi * k) / max(1, min(10, n_tracks)) + (0.17 * (idx % 7))
        # High probability / sharp tracks fly straight; low probability / high-ambiguity tracks curve
        curvature = (1.0 - min(0.98, pr)) * (1.15 if tr["charge"] != 0 else 0.25) * (1 if tr["charge"] >= 0 else -1)
        pts: List[List[float]] = []
        steps = 18
        for s_i in range(steps + 1):
            frac = s_i / float(steps)
            r_now = frac * max_r
            ang = base_theta + curvature * (frac ** 1.45)
            pts.append([round(r_now * math.cos(ang), 4), round(r_now * math.sin(ang), 4)])
        particles.append({
            **tr,
            "pt_gev": round(pr * 100.0, 2),
            "hits": list(range(1, hits + 1)),
            "path": pts,
        })

    reasons: List[str] = []
    if a_tau_num == 1.0:
        reasons.append("A_TAU_SINGLETON")
    elif a_tau_num >= 2.0:
        reasons.append("MULTI_MODAL_SUPPORT")
    elif a_tau_num == 0.0:
        reasons.append("EMPTY_SUPERLEVEL")
    if phi4_num >= 0.85:
        reasons.append("HIGH_PHI4_SHARPNESS")
    if bool(ev.get("thin_margin_fragile")):
        reasons.append("THIN_MARGIN_FRAGILE")
    if correct is True:
        reasons.append("VERIFIED_CORRECT")
    elif correct is False:
        reasons.append("CALIBRATION_FAILURE")
    trigger_accepted = (a_tau_num == 1.0 and correct is not False and "ABSTAIN" not in str(gate).upper())

    sp = _get_unified_spine()
    sp_snap = sp.snapshot() if sp is not None else {}
    ring = sp_snap.get("ring") or {}
    wal = sp_snap.get("wal") or {}

    ev_hash = str(ev.get("event_sha384") or _canonical_sha384(ev))
    out: Dict[str, Any] = {
        "ok": True,
        "mode": "llm_telemetry_projection",
        "disclaimer": "Visual isomorphism of real GEM LLM inference telemetry onto MERIDIAN/FLINT geometry (not a physical particle collision).",
        "session_id": chosen_sid,
        "sessions": [{"session_id": s["session_id"], "events_count": s["events_count"]} for s in sessions[:20]],
        "trace_index": idx,
        "total_traces": total,
        "sha384": ev_hash,
        "event": {
            "event_id": f"LLM-{chosen_sid[:14]}-{int(ev.get('seq') or (idx + 1)):06d}",
            "seq": int(ev.get("seq") or (idx + 1)),
            "ts": str(ev.get("ts") or ""),
            "model": str(ev.get("model") or "unknown"),
            "phase": str(ev.get("phase") or "TRACE"),
            "item_id": str(ev.get("item_id") or ""),
            "stratum": str(ev.get("stratum") or ""),
            "pred": str(ev.get("pred") or ""),
            "gold": str(ev.get("gold") or ""),
            "correct": correct,
            "metrics": {
                "a_tau": a_tau_val,
                "phi4": round(phi4_num, 6) if phi4_val is not None else None,
                "vpin": vpin_val,
                "refusal_margin": ev.get("refusal_margin"),
                "thin_margin_fragile": bool(ev.get("thin_margin_fragile", False)),
                "tau": tau_clean,
                "wall_s": ev.get("wall_s"),
                "input_tokens": ev.get("input_tokens"),
                "cache_read_tokens": ev.get("cache_read_tokens"),
            },
            "trigger": {
                "gate": str(gate),
                "accepted": trigger_accepted,
                "reasons": reasons,
            },
            "detector": {
                "name": "MERIDIAN-LLM",
                "track_count": len(particles),
                "hit_count": total_hits,
                "sharpness_phi4": round(phi4_num, 6),
                "accessible_volume_a_tau": a_tau_num,
            },
            "readout": {
                "ring_magic": str(ring.get("magic") or "0x44524931"),
                "ring_backend": str(ring.get("backend") or "c99_ffi"),
                "lease_state": str(ring.get("lease_state") or "ACTIVE"),
                "ring_depth": int(ring.get("depth") or 0),
                "dropped_count": int(ring.get("dropped_count") or 0),
                "wal_entries": int(wal.get("entries") or 0),
                "wal_ok": bool(wal.get("ok", True)),
                "backpressure": bool(int(ring.get("dropped_count") or 0) > 0),
            },
            "layers": layers,
            "particles": particles,
        },
        **inv,
    }
    return out


def _build_lcb_llm_wire_payload(
    *,
    session_id: str = "",
    limit: int = 10,
    tau: float = 0.12,
    inject_fault: bool = False,
    fault_frame: int = 2,
) -> Dict[str, Any]:
    """Encode real GEM Workbench LLM session events into DC-balanced LCB 8b/6b wire frames."""
    inv = _full_safety_invariants()
    if glcb is None:
        return {"ok": False, "error": "gem_lcb_wire_codec unavailable", **inv}
    sessions = sorted(
        zgu.list_gem_sessions() if zgu is not None else [],
        key=lambda s: int(s.get("events_count") or 0),
        reverse=True,
    )
    if not sessions:
        return {"ok": False, "error": "No GEM Workbench sessions available", **inv}
    sid_req = str(session_id or "").strip()
    if sid_req and any(s.get("session_id") == sid_req for s in sessions):
        chosen_sid = sid_req
    elif any(s.get("session_id") == "hf-safety-attestation-e036" for s in sessions):
        chosen_sid = "hf-safety-attestation-e036"
    else:
        chosen_sid = str(sessions[0]["session_id"])

    if zgu is not None:
        zgu.validate_session_id(chosen_sid)
    ev_path = Path.home() / ".local" / "share" / "caustic" / "sessions" / chosen_sid / "events.jsonl"
    if not ev_path.is_file() or ev_path.is_symlink():
        return {"ok": False, "error": f"Session unreadable: {chosen_sid}", **inv}

    lim = max(4, min(24, int(limit)))
    picked: List[Dict[str, Any]] = []
    buckets: Dict[str, List[Dict[str, Any]]] = {"init": [], "commit": [], "fail": [], "multi": [], "other": []}
    with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            try:
                ev = json.loads(s)
            except Exception:
                continue
            if not isinstance(ev, dict):
                continue
            ph = str(ev.get("phase") or "").upper()
            corr = gpt.extract_event_correct(ev) if gpt is not None else ev.get("correct")
            at = gpt.extract_event_metric(ev, "a_tau", "A_tau") if gpt is not None else ev.get("a_tau")
            if ph in ("SESSION_INIT", "STATE_SYNC") and len(buckets["init"]) < 2:
                buckets["init"].append(ev)
            elif corr is False and len(buckets["fail"]) < 3:
                buckets["fail"].append(ev)
            elif at is not None and float(at) >= 2.0 and len(buckets["multi"]) < 3:
                buckets["multi"].append(ev)
            elif (corr is True or at is not None) and len(buckets["commit"]) < lim:
                buckets["commit"].append(ev)
            elif len(buckets["other"]) < lim:
                buckets["other"].append(ev)
            if len(buckets["init"]) >= 1 and len(buckets["fail"]) >= 2 and len(buckets["multi"]) >= 2 and len(buckets["commit"]) >= lim:
                break

    # Interleave real events cleanly: init (BCR), commits (L0A), multi-modal & failures (K3 fast-cmds)
    for grp in ("init", "commit", "multi", "fail", "other"):
        for ev in buckets[grp]:
            if len(picked) >= lim:
                break
            if grp == "commit" and len(picked) >= max(3, lim - len(buckets["multi"]) - len(buckets["fail"])):
                break
            picked.append(ev)
    if not picked:
        picked = buckets["other"][:lim]

    res = glcb.encode_and_verify_llm_lcb_stream(
        picked,
        session_id=chosen_sid,
        hcc_id=5,
        asic="ABC",
        tau=float(tau),
        inject_fault=bool(inject_fault),
        fault_frame=int(fault_frame),
    )
    res["codebook_proof"] = glcb.verify_lcb_codebook_dc_balance()
    try:
        from caustic.cern_metacognition import summarize_lcb_anomaly_badges

        wire_pairs = [
            (
                ((fr.get("symbols") or [{}, {}])[0] or {}).get("hex", "47"),
                ((fr.get("symbols") or [{}, {}])[1] or {}).get("hex", "55"),
            )
            for fr in (res.get("frames") or [])
        ]
        if wire_pairs:
            ab = summarize_lcb_anomaly_badges(wire_pairs, asic="ABC", revision="2016", tau=float(tau))
            fb_by_idx = {int(fb["index"]): fb for fb in ab["frame_badges"]}
            for idx_f, fr in enumerate(res.get("frames") or []):
                fb = fb_by_idx.get(int(fr.get("index", idx_f)))
                if fb is not None:
                    fr["metacog"] = fb
            res["tau"] = float(tau)
            res["anomaly_badges"] = ab
    except Exception:
        pass
    return res


def _build_lcb_dual_consensus_payload(*, session_id: str = "", limit: int = 10, tau: float = 0.12) -> Dict[str, Any]:
    """Pair two real models from the same GEM session on matching item_ids and run Layer 3B C99/SV voter."""
    inv = _full_safety_invariants()
    if glcb is None:
        return {"ok": False, "error": "gem_lcb_wire_codec unavailable", **inv}
    sessions = sorted(zgu.list_gem_sessions() if zgu is not None else [], key=lambda s: int(s.get("events_count") or 0), reverse=True)
    if not sessions:
        return {"ok": False, "error": "No GEM sessions found", **inv}
    sid = session_id if (session_id and any(s["session_id"] == session_id for s in sessions)) else (
        "hf-safety-attestation-e036" if any(s["session_id"] == "hf-safety-attestation-e036" for s in sessions) else sessions[0]["session_id"]
    )
    if zgu is not None:
        zgu.validate_session_id(sid)
    ev_path = Path.home() / ".local" / "share" / "caustic" / "sessions" / sid / "events.jsonl"
    if not ev_path.is_file() or ev_path.is_symlink():
        return {"ok": False, "error": f"Session unreadable: {sid}", **inv}

    by_model: Dict[str, Dict[str, Dict[str, Any]]] = {}
    with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            s = ln.strip()
            if not s:
                continue
            try:
                ev = json.loads(s)
            except Exception:
                continue
            if not isinstance(ev, dict):
                continue
            mdl = str(ev.get("model") or "").strip()
            iid = str(ev.get("item_id") or "").strip()
            if not mdl or not iid or not (isinstance(ev.get("simplex"), dict) or ev.get("a_tau") is not None):
                continue
            by_model.setdefault(mdl, {})
            if iid not in by_model[mdl]:
                by_model[mdl][iid] = ev

    models_ranked = sorted(by_model.keys(), key=lambda m: len(by_model[m]), reverse=True)
    if len(models_ranked) < 2:
        return {"ok": False, "error": "Need at least 2 models with shared items in session", **inv}
    best_pair: Tuple[str, str, List[str]] = (models_ranked[0], models_ranked[1], [])
    for i, ma in enumerate(models_ranked[:12]):
        sa = set(by_model[ma].keys())
        for mb in models_ranked[i + 1 : 12]:
            ov = sorted(sa & set(by_model[mb].keys()))
            if len(ov) > len(best_pair[2]):
                best_pair = (ma, mb, ov)
    m_a, m_b, shared_ids = best_pair
    lim = max(4, min(20, int(limit)))
    # Prefer showing both agreements AND discordant / overconfident cases
    disc_ids = [i for i in shared_ids if by_model[m_a][i].get("correct") != by_model[m_b][i].get("correct") or by_model[m_a][i].get("a_tau") != by_model[m_b][i].get("a_tau")]
    agree_ids = [i for i in shared_ids if i not in disc_ids]
    chosen_ids = (agree_ids[: max(2, lim // 2)] + disc_ids[: max(2, lim - max(2, lim // 2))])[:lim]
    paired: List[Tuple[Dict[str, Any], Dict[str, Any]]] = [
        ({"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": m_a},
         {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": m_b})
    ]
    for iid in chosen_ids:
        paired.append((by_model[m_a][iid], by_model[m_b][iid]))
    return glcb.run_dual_peer_lcb_consensus(paired, peer_a_name=m_a, peer_b_name=m_b, session_id=sid, tau=float(tau))


def _push_lcb_stream_to_bar0(*, session_id: str = "", limit: int = 8, tau: float = 0.12) -> Dict[str, Any]:
    """Encode real GEM traces -> Layer 2 C99 FSM -> publish 40 B zero-text slots onto live BAR0 ring."""
    inv = _full_safety_invariants()
    if glcb is None:
        return {"ok": False, "error": "gem_lcb_wire_codec unavailable", **inv}
    base = _build_lcb_llm_wire_payload(session_id=session_id, limit=limit, tau=tau, inject_fault=False)
    if not base.get("ok"):
        return base
    wire_pairs = [(m["hex_pair"][0], m["hex_pair"][1]) for m in base.get("mappings") or []]
    gate = glcb.C99LcbPolicyGate(hcc_id=5, asic="ABC")
    l2 = gate.run_stream(wire_pairs, push_bar0=True)
    sp = _get_unified_spine()
    bar0_ring = (sp.snapshot().get("ring") or {}) if sp is not None else {}
    out: Dict[str, Any] = {
        "ok": True,
        "session_id": base.get("session_id"),
        "layer2_c99_policy": l2,
        "bar0_ring": bar0_ring,
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _build_unified_rome_status() -> Dict[str, Any]:
    inv = _full_safety_invariants()
    sp = _get_unified_spine()
    spine_snap = sp.snapshot() if sp is not None else {"available": False}
    ks_stats = sp.knowledge.stats() if (sp is not None and hasattr(sp, "knowledge")) else {}
    fleet = gfc.probe_four_os_fleet(probe_network=True) if gfc is not None else {"targets_ready": 0, "targets_total": 4, "targets": []}
    ledger = gfc.load_fleet_enrollment_ledger() if gfc is not None else {}
    firewall = gfc.verify_sister_mono_loopback_firewall() if gfc is not None else {"ok": False}
    symbiote = gls.sample_linux_hardware_dials() if gls is not None else {}
    silicon = gsb.probe_silicon_and_kvm_bridge(run_rtl_lint=False, spine=sp) if gsb is not None else {}
    kvm_topo = gsb.inspect_kvm_pin_topology() if gsb is not None else {}
    foundry_cores = gfd.discover_c99_cores() if gfd is not None else []
    reactor_stats: Dict[str, Any] = {}
    if grc is not None:
        try:
            rx = grc.NativeGemReactor()
            sz = rx.sizeof_bytes() if callable(rx.sizeof_bytes) else rx.sizeof_bytes
            cm = rx.constitutional_mask() if callable(rx.constitutional_mask) else rx.constitutional_mask
            reactor_stats = {"available": True, "sizeof_bytes": int(sz), "constitutional_mask": hex(int(cm)), "stats": rx.stats()}
        except Exception:
            reactor_stats = {}
    vault_summary: Dict[str, Any] = {}
    if giv is not None:
        try:
            vs = giv.IdeaVaultStore().snapshot()
            vault_summary = {"counts": vs.get("counts", {}), "omr_sync": vs.get("omr_sync", {}), "vault_sha384": vs.get("vault_sha384", "")}
        except Exception:
            vault_summary = {}
    out: Dict[str, Any] = {
        "ok": True,
        "contract": UNIFIED_OS_CONTRACT,
        "rome_os_version": ROME_OS_VERSION,
        "brand": "Nuclide Research |||",
        "spine": spine_snap,
        "knowledgeset": ks_stats,
        "fleet": fleet,
        "enrollment_ledger": ledger,
        "sister_mono_firewall": firewall,
        "symbiote": symbiote,
        "silicon": silicon,
        "kvm_topology": kvm_topo,
        "foundry_cores": foundry_cores,
        "reactor": reactor_stats,
        "vault": vault_summary,
        "safety_invariants": dict(inv),
        **inv,
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def _body_str(body: Mapping[str, Any], *keys: str, default: str = "") -> str:
    """Return the first non-None string field, rejecting non-string JSON primitives."""
    for key in keys:
        val = body.get(key)
        if val is not None:
            if not isinstance(val, str):
                raise ValueError(f"Field '{key}' must be a string")
            return val
    return default


def _error_json(exc_or_msg: Any) -> Dict[str, Any]:
    """Build a uniform error payload with FULL_SAFETY_INVARIANTS and safety_invariants."""
    inv = _full_safety_invariants()
    return {"ok": False, "error": str(exc_or_msg), "safety_invariants": dict(inv), **inv}


class PayloadTooLargeError(ValueError):
    """Raised when an HTTP POST request body exceeds the allowed byte limit."""


def _parse_content_length(header_val: str | None, max_bytes: int = 262144) -> int:
    """Validate Content-Length header, rejecting negative and oversized bodies."""
    try:
        length = int(header_val if header_val is not None else "0")
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid Content-Length header") from exc
    if length < 0:
        raise ValueError("Invalid Content-Length header")
    if length > max_bytes:
        raise PayloadTooLargeError("Request body exceeds 256 KB limit")
    return length


def _safe_static_target(worlds_root: Path, raw_path: str) -> Path | None:
    """Resolve static file path strictly inside worlds_root, rejecting traversal/nulls."""
    decoded = unquote(raw_path)
    if "\x00" in decoded or "\\" in decoded:
        return None
    rel = "desktop.html" if decoded in ("/", "") else decoded.lstrip("/")
    candidate = (worlds_root / rel).resolve()
    try:
        candidate.relative_to(worlds_root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def make_handler(worlds_dir: Path):
    worlds_root = worlds_dir.resolve()

    class GemDesktopHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return  # quiet loopback logging

        def _send_json(self, status: int, obj: Any) -> None:
            body = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Dict[str, Any]:
            length = _parse_content_length(self.headers.get("Content-Length"))
            if length == 0:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid JSON payload: {exc}") from exc
            if not isinstance(data, dict):
                raise ValueError("JSON body must be an object")
            return data

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            if path == "/api/health":
                inv = _full_safety_invariants()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "contract": CONTRACT,
                        "rome_os_version": ROME_OS_VERSION,
                        "unified_os_contract": UNIFIED_OS_CONTRACT,
                        "brand": "Nuclide Research |||",
                        "capabilities": {
                            "gemz_os_unifier": zgu is not None,
                            "fleet_control": gfc is not None,
                            "unified_spine": gus is not None,
                            "linux_symbiote": gls is not None,
                            "silicon_bridge": gsb is not None,
                            "foundry": gfd is not None,
                            "reactor": grc is not None,
                            "idea_vault": giv is not None,
                            "pt2_live_bridge": gpt is not None,
                            "cern_merger": gcm is not None,
                            "cern_deep_exposure": gcde is not None,
                        },
                        "safety_invariants": dict(inv),
                        **inv,
                    },
                )
                return
            if zrf is not None and path == "/phone":
                body = zrf.build_phone_app_html().encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if zrf is not None and path == "/phone-manifest.json":
                self._send_json(HTTPStatus.OK, zrf.build_phone_pwa_manifest())
                return
            if path == "/api/worlds":
                summary = json.loads((worlds_root / "summary.json").read_text(encoding="utf-8"))
                self._send_json(HTTPStatus.OK, summary)
                return
            if path == "/api/binary/decode":
                qs = parse_qs(parsed.query)
                slug = (qs.get("sister", ["helen"])[0] or "helen").lower()
                if slug not in ("clara", "dorothy", "helen", "eliza"):
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json("unknown sister"))
                    return
                gem_data = (worlds_root / slug / f"{slug}_world.gem").read_bytes()
                img_data = (worlds_root / slug / f"{slug}_world.img").read_bytes()
                pal = zsw.GEM5_16_PALETTE if slug == "clara" else zsw.STANDARD_GEM_16_PALETTE
                gem_dec = decode_gem_metafile_records(gem_data)
                img_meta, img_b64 = decode_img_to_preview_png_b64(img_data, pal)
                self._send_json(HTTPStatus.OK, {"sister": slug, "gem": gem_dec, "img_meta": img_meta, "img_png_b64": img_b64})
                return
            if path == "/api/rome/gem-sunburst":
                if zgu is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gemz_os_unifier unavailable"))
                    return
                qs = parse_qs(parsed.query)
                sid = (qs.get("session", [""])[0] or "").strip() or None
                try:
                    self._send_json(HTTPStatus.OK, zgu.load_gem_sunburst_payload(sid))
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json(exc))
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/gemz-os/status":
                if zgu is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gemz_os_unifier unavailable"))
                    return
                self._send_json(HTTPStatus.OK, zgu.build_gemz_os_status())
                return
            if path.startswith("/api/rome/merged/"):
                if gcm is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_cern_merger unavailable"))
                    return
                qs = parse_qs(parsed.query)
                try:
                    if path == "/api/rome/merged/status":
                        self._send_json(HTTPStatus.OK, gcm.get_merged_status())
                        return
                    if path == "/api/rome/merged/bridges":
                        brs = gcm.canonical_cross_domain_bridges()
                        self._send_json(HTTPStatus.OK, {"bridge_count": len(brs), "bridges": brs})
                        return
                    if path == "/api/rome/merged/search":
                        q = (qs.get("q", [""])[0] or "").strip()
                        arch = (qs.get("archive", [""])[0] or "").strip()
                        kind = (qs.get("kind", [""])[0] or "").strip()
                        lim = int(qs.get("limit", ["18"])[0] or 18)
                        self._send_json(HTTPStatus.OK, gcm.search_merged_corpus(q, archive=arch, kind=kind, limit=lim))
                        return
                    if path == "/api/rome/merged/hdl":
                        name = (qs.get("name", [""])[0] or "").strip()
                        if name:
                            self._send_json(HTTPStatus.OK, gcm.read_merged_hdl(name))
                        else:
                            mods = gcm.list_merged_hdl()
                            self._send_json(HTTPStatus.OK, {"count": len(mods), "modules": mods})
                        return
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json("unknown merged endpoint"))
                    return
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json(exc))
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                    return
            if path == "/api/rome/gem4/status":
                bus = _get_gem4_protocol_bus()
                if bus is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_protocols unavailable"))
                    return
                snap = bus.status_snapshot()
                cpx_snap = bus.cpx.snapshot()
                xbra_info = {}
                if gaes is not None:
                    try:
                        jar = gaes.SystemCookieJar()
                        jar.set("GEM4", 0x0400)
                        jar.set("XBRA", 0x0100)
                        jar.set("OLGA", 0x0150)
                        jar.set("BGEM", 0x0100)
                        xbra_info = {"cookie_jar_entries": jar.snapshot(), "isa_opcode_count": len(gaes.AES_VDI_ISA_CATALOG)}
                    except Exception:
                        xbra_info = {}
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "contract": snap.get("contract"),
                        "cookie_jar": snap.get("cookie_jar"),
                        "subsystems": list((snap.get("subsystems") or {}).keys()),
                        "cpx_applets": cpx_snap.get("applets", []),
                        "aes_kernel": xbra_info,
                        "sha384": snap.get("sha384"),
                        **_full_safety_invariants(),
                    },
                )
                return
            if path == "/api/rome/gem4/cpx":
                bus = _get_gem4_protocol_bus()
                if bus is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_protocols unavailable"))
                    return
                qs = parse_qs(parsed.query)
                cpx_id = (qs.get("id", ["TAUC"])[0] or "TAUC").strip()
                action = (qs.get("action", ["status"])[0] or "status").strip()
                raw_params = (qs.get("params", ["{}"])[0] or "{}").strip()
                try:
                    params_obj = json.loads(raw_params) if raw_params else {}
                    res = bus.cpx.call(cpx_id, action, params_obj if isinstance(params_obj, dict) else {})
                    self._send_json(HTTPStatus.OK, {"ok": True, "call": res, "host": bus.cpx.snapshot()})
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/gem4/cellarray":
                if gvdi is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_vdi unavailable"))
                    return
                qs = parse_qs(parsed.query)
                rows = max(2, min(16, int(qs.get("rows", ["8"])[0] or 8)))
                cols = max(2, min(24, int(qs.get("cols", ["12"])[0] or 12)))
                try:
                    eng = gvdi.GemVdiEngine()
                    slot = eng.open_workstation(gvdi.VDI_DEV_SCREEN_ARGB32, width=384, height=240)
                    wh = slot.handle
                    mat = [[((r * 3 + c) % 14) + 2 for c in range(cols)] for r in range(rows)]
                    eng.v_cellarray(wh, 12, 12, 372, 228, mat)
                    rb = eng.vq_cellarray(wh, 12, 12, 372, 228, cols, rows)
                    fb_sha = eng.framebuffer_sha384(wh)
                    devinfo = {str(did): eng.vqt_devinfo(wh, did) for did in (1, 31, 61, 91)}
                    import io as _io
                    surf = eng.to_cairo_surface(wh)
                    bio = _io.BytesIO()
                    surf.write_to_png(bio)
                    eng.close_workstation(wh)
                    png_b64 = "data:image/png;base64," + base64.b64encode(bio.getvalue()).decode("ascii")
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "rows": rows,
                            "cols": cols,
                            "framebuffer_sha384": fb_sha,
                            "readback": rb,
                            "devinfo": devinfo,
                            "png_data_url": png_b64,
                            **_full_safety_invariants(),
                        },
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/gem4/demo":
                bus = _get_gem4_protocol_bus()
                if bus is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_protocols unavailable"))
                    return
                try:
                    bubble_txt = gproto.format_provenance_tooltip(
                        "A_0.12(p) = 3 | Phi_4(p) = 0.551",
                        {
                            "formula": "A_tau(p) = sum_{x in X} 1[p(x) > tau]",
                            "sha384": bus.status_snapshot()["sha384"][:24],
                            "mode": "advisory_only",
                        },
                    )
                    bubble = bus.bubblegem.show_bubble(1, 160, 120, bubble_txt)
                    vscr_center = bus.vscr.center_dialog_in_viewport(420, 260)
                    blend_svg = ""
                    blend_count = 0
                    if gart is not None:
                        p0 = gart.BezierPath(
                            path_id="src_blue",
                            segments=[
                                ("M", (30.0, 175.0)),
                                ("C", (90.0, 25.0, 210.0, 25.0, 310.0, 175.0)),
                            ],
                            stroke_rgba=(0.23, 0.56, 0.98, 1.0),
                            stroke_width=2.2,
                        )
                        p1 = gart.BezierPath(
                            path_id="dst_pink",
                            segments=[
                                ("M", (30.0, 45.0)),
                                ("C", (110.0, 200.0, 225.0, 195.0, 310.0, 45.0)),
                            ],
                            stroke_rgba=(0.93, 0.29, 0.60, 1.0),
                            stroke_width=2.2,
                        )
                        blended = gart.blend_paths(p0, p1, 7)
                        blend_count = len(blended)
                        sc = gart.ArtlineScene(
                            title="Artline 2.0 7-Step Cubic Bezier Homotopy",
                            width=340.0,
                            height=220.0,
                            background_rgba=(0.027, 0.047, 0.086, 1.0),
                            paths=[p0, *blended, p1],
                        )
                        import tempfile as _tempfile
                        tmp_svg = Path(_tempfile.gettempdir()) / "rome_os_artline_blend_demo.svg"
                        gart.export_svg(sc, tmp_svg)
                        blend_svg = tmp_svg.read_text(encoding="utf-8")
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "protocols_demo": {
                                "bubblegem_tooltip": bubble,
                                "vscr_centered_dialog": vscr_center,
                                "cookie_jar": bus.cookie_jar(),
                                "scrap_formats": sorted(list(gproto.DD_PREFERRED_FORMATS)),
                            },
                            "artline_blend_svg": blend_svg,
                            "studios_summary": {
                                "artline_2_0": ["Autotracer (Marching Squares+Schneider)", f"Blend ({blend_count} steps live)", "Mask/Compound Even-Odd", "Layers+Fountains+UCR+Halftones", ".TLS Container Macros"],
                                "desktop_publisher_r2": ["Multi-style .STL (@TAG + <B>/<I>/<U>)", "16-stop L/R/C/Decimal Tabs", "Linked TextFrame Story Flow", "Phantom Polygon Runaround", "Odd/Even Masters + 8-Lang Hyphenation"],
                                "draw_plus": ["Nested Grouping", "6-Way Align + Even Spacing", "Flip H/V + Panner Minimap", "12 DR Draw Stroke Fonts"],
                                "graph_gallery": [".WKS/.DIF/.PRN Importers", ".SYM ISOTYPE Loader", "GemMapEditor (9 Thresholds)", "DR Graph 4-Up + Deviation Bars"],
                                "wordchart": ["Color-0 Locator .GEM Borders", "Draggable Zone Markers", "3-4 Col & Free-Form", ".WCH Persistence"],
                            },
                            **_full_safety_invariants(),
                        },
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/gem4/formulas":
                try:
                    from caustic import gem_math_books as gmb
                    from caustic import gem_artline_studio as gart_f
                    from caustic import gem_desktop_publisher as gdtp_f
                    from caustic import gem_wordchart_studio as gwc_f

                    qs = parse_qs(parsed.query)
                    dpi = max(72.0, min(2400.0, float((qs.get("dpi") or ["300"])[0])))
                    lpi = max(10.0, min(300.0, float((qs.get("lpi") or ["50"])[0])))
                    skew = max(-850, min(850, int(float((qs.get("skew") or ["450"])[0]))))
                    sharp = max(1024, min(65536, int(float((qs.get("sharp") or ["16384"])[0]))))
                    eng = gmb.GemMathBooksEngine()
                    c1x, c1y, c2x, c2y = eng.conic_to_cubic_q16(24, 170, 170, 20, 316, 170, sharp)
                    skew_dx = eng.vst_skew_dx(100, skew)
                    rx_ndc, ry_ndc = eng.rc_to_ndc_debiased(319, 100, 639, 199)
                    bx_rc, by_rc = eng.ndc_to_rc(rx_ndc, ry_ndc, 639, 199)
                    ste_round = [eng.ste_decode_nibble(eng.ste_encode_nibble(v)) == v for v in range(16)]
                    mfp_hz = eng.mfp_timer_hz_x100(64, 192) / 100.0
                    ym_a4_hz = eng.ym2149_tone_hz_x100(284) / 100.0
                    falcon_33k = eng.falcon_devconnect_hz(2)
                    grays = gart_f.halftone_gray_levels(dpi, lpi)
                    log_mid = gart_f.fountain_log_curve(0.5)
                    ucr_c, ucr_m, ucr_y, ucr_k = gart_f.apply_cmyk_ucr(0.8, 0.5, 0.4, 0.0)
                    auto_lead_24 = gart_f.artline_auto_leading(24.0)
                    wc_gaps = gwc_f.distribute_zone_rows(0.0, 200.0, [20.0, 20.0, 20.0])
                    pica_pt = gdtp_f.picas_points_to_pt(4, 6)

                    # Build monochrome+accent SVG showing Convex Log curve & Conic->Cubic
                    log_pts = []
                    for i in range(21):
                        u = i / 20.0
                        px = 26.0 + u * 130.0
                        py = 182.0 - gart_f.fountain_log_curve(u) * 140.0
                        log_pts.append(f"{px:.1f},{py:.1f}")
                    c_svg = (
                        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 210" width="360" height="210">'
                        '<rect x="0" y="0" width="360" height="210" fill="#070c16"/>'
                        '<line x1="26" y1="182" x2="156" y2="182" stroke="#334155" stroke-width="1"/>'
                        '<line x1="26" y1="42" x2="26" y2="182" stroke="#334155" stroke-width="1"/>'
                        '<line x1="26" y1="182" x2="156" y2="42" stroke="#475569" stroke-width="1" stroke-dasharray="3,3"/>'
                        f'<polyline fill="none" stroke="#3b82f6" stroke-width="2.2" points="{" ".join(log_pts)}"/>'
                        '<text x="16" y="24" fill="#e2e8f0" font-family="monospace" font-size="9">Artline Convex (10^u-1)/9</text>'
                        '<text x="196" y="24" fill="#e2e8f0" font-family="monospace" font-size="9">FSM Conic-&gt;Cubic Bezier</text>'
                        '<line x1="196" y1="180" x2="268" y2="48" stroke="#475569" stroke-width="1" stroke-dasharray="3,3"/>'
                        '<line x1="268" y1="48" x2="340" y2="180" stroke="#475569" stroke-width="1" stroke-dasharray="3,3"/>'
                        f'<path d="M 196 180 C {196 + (c1x-24)*0.493:.1f} {180 - (170-c1y)*0.88:.1f}, '
                        f'{196 + (c2x-24)*0.493:.1f} {180 - (170-c2y)*0.88:.1f}, 340 180" '
                        'fill="none" stroke="#ec4899" stroke-width="2.4"/>'
                        f'<text x="26" y="200" fill="#94a3b8" font-family="monospace" font-size="9.5">'
                        f'f(0.5)={log_mid:.4f} | skew_dx={skew_dx}px | G={grays:.1f} grays</text>'
                        '</svg>'
                    )
                    clocks_ascii = (
                        f"MFP 68901 Timer C (P=64, D=192) : {mfp_hz:.2f} Hz (exact 200.00 Hz)\n"
                        f"YM2149 PSG A4 (2.0 MHz, TP=284) : {ym_a4_hz:.2f} Hz (Compendium erratum fixed)\n"
                        f"Falcon030 CLK_33K (prescale=2)  : {falcon_33k} Hz (32780 vs printed 32880)\n"
                        f"STE 4-Bit Bit-3 LSB Bijection   : {sum(ste_round)}/16 exact | GSX RC->NDC->RC: (319,100)->({bx_rc},{by_rc})"
                    )
                    receipt = {
                        "c99_native": bool(eng.native_active),
                        "c99_lib": str(eng.so_path or "python"),
                        "formulas_audited": 167,
                        "sympy_proofs_passed": 13,
                        "gsx_ndc_roundtrip": {"in_rc": [319, 100], "ndc": [rx_ndc, ry_ndc], "out_rc": [bx_rc, by_rc]},
                        "fsm_conic_to_cubic": {"sharp_q14": sharp, "C1": [c1x, c1y], "C2": [c2x, c2y]},
                        "vst_skew_dx_100px": {"skew_10": skew, "dx_px": skew_dx},
                        "ste_4bit_bijection_16_of_16": all(ste_round),
                        "artline": {
                            "dpi": dpi,
                            "lpi": lpi,
                            "halftone_grays": round(grays, 2),
                            "convex_log_mid": round(log_mid, 6),
                            "ucr_08_05_04": [round(ucr_c, 3), round(ucr_m, 3), round(ucr_y, 3), round(ucr_k, 3)],
                            "auto_leading_24pt": auto_lead_24,
                        },
                        "dtp_and_wordchart": {
                            "picas_4p6_to_pt": pica_pt,
                            "wordchart_even_zone_y": [round(y, 2) for y, _h in wc_gaps],
                        },
                        "atari_clocks": {"mfp_timer_c_hz": mfp_hz, "ym2149_a4_hz": ym_a4_hz, "falcon_clk33k_hz": falcon_33k},
                    }
                    import hashlib as _hl
                    sha = _hl.sha384(json.dumps(receipt, sort_keys=True).encode("utf-8")).hexdigest()
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "c99_native": bool(eng.native_active),
                            "artline": receipt["artline"],
                            "svg": c_svg,
                            "clocks_ascii": clocks_ascii,
                            "receipt": receipt,
                            "sha384": sha,
                            **_full_safety_invariants(),
                        },
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/token-flip":
                store = _get_rome_token_flip_store()
                if store is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("token_flip unavailable"))
                    return
                try:
                    self._send_json(HTTPStatus.OK, _rome_token_flip_payload(store))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/weights/session-spine":
                if gwsw is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("whitebox_shadow_witness unavailable"))
                    return
                try:
                    qs = parse_qs(parsed.query)
                    cid = (qs.get("conv_id") or [""])[0].strip() or None
                    self._send_json(HTTPStatus.OK, gwsw.parse_full_session_telemetry_spine(conv_id=cid))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/status":
                qs = parse_qs(parsed.query)
                try:
                    params = {
                        "tos_err": int(qs.get("tos_err", ["-33"])[0] or -33),
                        "mx": int(qs.get("mx", ["115"])[0] or 115),
                        "my": int(qs.get("my", ["70"])[0] or 70),
                        "errata_key": (qs.get("errata_key", [""])[0] or "").strip(),
                    }
                    self._send_json(HTTPStatus.OK, _build_rome_atari_status(params))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/blitter":
                qs = parse_qs(parsed.query)
                try:
                    params = {
                        "hop": int(qs.get("hop", ["3"])[0] or 3),
                        "op": int(qs.get("op", ["3"])[0] or 3),
                        "skew": int(qs.get("skew", ["4"])[0] or 4),
                        "fxsr": (qs.get("fxsr", ["0"])[0] or "0").lower() in ("1", "true", "yes"),
                        "nfsr": (qs.get("nfsr", ["1"])[0] or "1").lower() in ("1", "true", "yes"),
                        "hog": (qs.get("hog", ["0"])[0] or "0").lower() in ("1", "true", "yes"),
                    }
                    self._send_json(HTTPStatus.OK, _run_rome_atari_blitter(params))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/gemdos":
                qs = parse_qs(parsed.query)
                try:
                    params = {
                        "args": (qs.get("args", [""])[0] or "").strip() or ["--tau=0.12", "--verify", "crawlycrypt"],
                        "mwc_symbols": (qs.get("mwc_symbols", ["1"])[0] or "1").lower() in ("1", "true", "yes"),
                    }
                    self._send_json(HTTPStatus.OK, _run_rome_atari_gemdos(params))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/xhdi-unix":
                qs = parse_qs(parsed.query)
                try:
                    params = {
                        "unixmode": (qs.get("unixmode", ["/._drC"])[0] or "/._drC").strip(),
                        "unix_path": (qs.get("unix_path", [""])[0] or "").strip(),
                        "filename": (qs.get("filename", ["MAIN.C"])[0] or "MAIN.C").strip(),
                    }
                    self._send_json(HTTPStatus.OK, _run_rome_atari_xhdi_unix(params))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/codecs":
                qs = parse_qs(parsed.query)
                try:
                    q_txt = (qs.get("q", [""])[0] or "").strip()
                    lim = max(1, min(16, int(qs.get("limit", ["8"])[0] or 8)))
                    self._send_json(HTTPStatus.OK, _run_rome_atari_codecs(query=q_txt, limit=lim))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/hci":
                if gchci is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_cern_hci_engine unavailable"))
                    return
                qs = parse_qs(parsed.query)
                try:
                    mode = (qs.get("mode", ["live_gem"])[0] or "live_gem").strip().lower()
                    index = int(qs.get("index", ["0"])[0] or 0)
                    seed = int(qs.get("seed", ["20261106"])[0] or 20261106)
                    field = float(qs.get("field", ["2.0"])[0] or 2.0)
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    recoil = (qs.get("recoil", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    fault = (qs.get("fault", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    frame = gchci.build_cern_hci_frame(
                        mode,
                        index=index,
                        seed=seed,
                        field_t=field,
                        recoil_balanced=recoil,
                        fault_inject=fault,
                        tau=tau,
                    )
                    self._send_json(HTTPStatus.OK, frame.to_dict())
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/exposure":
                if gcde is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_cern_deep_exposure unavailable"))
                    return
                qs = parse_qs(parsed.query)
                try:
                    mode = (qs.get("mode", ["helios_twin"])[0] or "helios_twin").strip().lower()
                    index = max(0, int(qs.get("index", ["177"])[0] or 177))
                    seed = int(qs.get("seed", ["20261106"])[0] or 20261106)
                    field = float(qs.get("field", ["2.0"])[0] or 2.0)
                    crossings = max(1, min(48, int(qs.get("crossings", ["16"])[0] or 16)))
                    rev = (qs.get("rev", qs.get("revision", ["felix"]))[0] or "felix").strip().lower()
                    asic = (qs.get("asic", ["ABC"])[0] or "ABC").strip().upper()
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    raw_in = (qs.get("input", [""])[0] or "").strip()
                    lcb_pairs = None
                    if raw_in:
                        parsed_pairs = []
                        for seg in raw_in.replace(";", ",").split(","):
                            toks = seg.strip().split()
                            if len(toks) == 2:
                                parsed_pairs.append((toks[0], toks[1]))
                        if parsed_pairs:
                            lcb_pairs = parsed_pairs
                    bundle = gcde.build_deep_exposure_bundle(
                        mode=mode,
                        index=index,
                        seed=seed,
                        field_t=field,
                        crossings=crossings,
                        lcb_pairs=lcb_pairs,
                        lcb_revision=rev,
                        asic=asic,
                        tau=tau,
                    )
                    do_exp = (qs.get("export", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    if do_exp:
                        out_dir = Path.home() / "presentation-team" / "cern_deep_exposure"
                        dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                        bundle["export"] = gcde.export_deep_exposure_showcase(
                            bundle,
                            out_dir,
                            sync_pt2_dos_dir=dos_dir if dos_dir.is_dir() else None,
                        )
                    self._send_json(HTTPStatus.OK, bundle)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/metacog":
                try:
                    from caustic.cern_metacognition import evaluate_all_cern_metacognition

                    qs = parse_qs(parsed.query)
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    full_strobe = (qs.get("full_strobe", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    include_fleet = (qs.get("include_fleet", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    payload = evaluate_all_cern_metacognition(tau=tau, full_strobe=full_strobe)
                    if include_fleet:
                        from caustic.cern_multidetector_metacog import evaluate_multidetector_bundle
                        from caustic.cern_wave_corpus_metacog import evaluate_cern_wave_corpus_and_timing

                        payload = dict(payload)
                        payload["multidetector_p8_p9"] = evaluate_multidetector_bundle(tau=tau)
                        payload["wave_corpus_e045"] = evaluate_cern_wave_corpus_and_timing(tau=tau)
                    self._send_json(HTTPStatus.OK, payload)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/multidetector":
                try:
                    from caustic.cern_multidetector_metacog import evaluate_multidetector_bundle

                    qs = parse_qs(parsed.query)
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    offline = (qs.get("offline", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    if offline:
                        out = evaluate_multidetector_bundle(
                            data_dir=Path("/nonexistent"),
                            analysis_dir=Path("/nonexistent"),
                            tau=tau,
                        )
                    else:
                        out = evaluate_multidetector_bundle(tau=tau)
                    self._send_json(HTTPStatus.OK, out)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/wave-corpus":
                try:
                    from caustic.cern_wave_corpus_metacog import evaluate_cern_wave_corpus_and_timing

                    qs = parse_qs(parsed.query)
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    offline = (qs.get("offline", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    if offline:
                        out = evaluate_cern_wave_corpus_and_timing(analysis_dir=Path("/nonexistent"), tau=tau)
                    else:
                        out = evaluate_cern_wave_corpus_and_timing(tau=tau)
                    self._send_json(HTTPStatus.OK, out)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/fpga-regmap":
                try:
                    from caustic.cern_fpga_regmap_metacog import evaluate_cern_fpga_regmap_metacognition

                    qs = parse_qs(parsed.query)
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    offline = (qs.get("offline", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    if offline:
                        out = evaluate_cern_fpga_regmap_metacognition(cern_root=Path("/nonexistent"), tau=tau)
                    else:
                        out = evaluate_cern_fpga_regmap_metacognition(tau=tau)
                    self._send_json(HTTPStatus.OK, out)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/audit-bench":
                qs = parse_qs(parsed.query)
                try:
                    from caustic.gem_cern_audit_bench import run_cern_audit_bench

                    crossings = max(1, min(64, int(qs.get("crossings", ["16"])[0] or 16)))
                    seed = int(qs.get("seed", ["20261106"])[0] or 20261106)
                    field = float(qs.get("field", ["2.0"])[0] or 2.0)
                    out_dir = Path.home() / "presentation-team" / "panels" / "cern_hci" / "audit_bench"
                    dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                    rep = run_cern_audit_bench(
                        out_dir,
                        crossings=crossings,
                        seed=seed,
                        field_t=field,
                        sync_pt2_dos_dir=dos_dir if dos_dir.is_dir() else None,
                    )
                    self._send_json(HTTPStatus.OK, rep)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/protocol-export":
                if ckp is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("cern_knowledge_pack unavailable"))
                    return
                qs = parse_qs(parsed.query)
                try:
                    from caustic.gem_cern_protocol_viz import export_protocol_visual_bundle

                    proto = (qs.get("proto", ["star"])[0] or "star").strip().lower()
                    raw_in = (qs.get("input", [""])[0] or "").strip()
                    if proto == "star":
                        syms = [tok for tok in raw_in.replace(",", " ").split() if tok] if raw_in else ckp.protocol_demonstrations()["star-identifiers"]["symbols"]
                        payload = {"protocol": "STAR/Flink", "records": ckp.decode_star_stream(syms)}
                    else:
                        pairs = []
                        if raw_in:
                            for seg in raw_in.replace(";", ",").split(","):
                                toks = seg.strip().split()
                                if len(toks) == 2:
                                    pairs.append((toks[0], toks[1]))
                        if not pairs:
                            pairs = [tuple(p) for p in ckp.protocol_demonstrations()["lcb-nominal"]["pairs"]]
                        payload = {"protocol": "LCB 8b/6b", "asic": "ABC", "frames": ckp.decode_lcb_stream(pairs, asic="ABC")}
                    out_dir = Path.home() / "presentation-team" / "panels" / "cern_hci" / "protocol_visuals"
                    dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                    res = export_protocol_visual_bundle(payload, out_dir, sync_pt2_dos_dir=dos_dir if dos_dir.is_dir() else None)
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path.startswith("/api/rome/cern/") or path.startswith("/api/rome/pt2/"):
                if ckp is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("cern_knowledge_pack unavailable"))
                    return
                qs = parse_qs(parsed.query)
                try:
                    if path == "/api/rome/cern/status":
                        self._send_json(HTTPStatus.OK, ckp.get_unified_digest_status())
                        return
                    if path == "/api/rome/cern/findings":
                        q = (qs.get("q", [""])[0] or "").strip()
                        tr = (qs.get("track", [""])[0] or "").strip()
                        sv = (qs.get("severity", [""])[0] or "").strip()
                        self._send_json(HTTPStatus.OK, ckp.query_cern_findings(q, track=tr, severity=sv))
                        return
                    if path == "/api/rome/cern/docs":
                        q = (qs.get("q", [""])[0] or "").strip()
                        cx = (qs.get("complexity", [""])[0] or "").strip()
                        lim = int(qs.get("limit", ["35"])[0] or 35)
                        self._send_json(HTTPStatus.OK, ckp.query_cern_docs(q, complexity=cx, limit=lim))
                        return
                    if path == "/api/rome/cern/gem-archive":
                        q = (qs.get("q", [""])[0] or "").strip()
                        self._send_json(HTTPStatus.OK, ckp.query_gem_archive(q))
                        return
                    if path == "/api/rome/cern/decode":
                        proto = (qs.get("proto", ["lcb"])[0] or "lcb").strip().lower()
                        raw_in = (qs.get("input", [""])[0] or "").strip()
                        if proto == "star":
                            syms = [tok for tok in raw_in.replace(",", " ").split() if tok] if raw_in else ckp.protocol_demonstrations()["star-identifiers"]["symbols"]
                            self._send_json(HTTPStatus.OK, {"protocol": "STAR/Flink", "records": ckp.decode_star_stream(syms)})
                        elif proto in ("lcb", "lcb-felix", "lcb_felix"):
                            asic = (qs.get("asic", ["ABC"])[0] or "ABC").strip().upper()
                            hcc_id = int(qs.get("hcc_id", ["5"])[0] or 5)
                            rev_raw = (qs.get("rev", qs.get("revision", [""]))[0] or "").strip().lower()
                            rev = rev_raw if rev_raw else ("felix" if proto in ("lcb-felix", "lcb_felix") else "2016")
                            tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                            demo_key = "lcb-felix-nominal" if rev == "felix" else "lcb-nominal"
                            pairs = []
                            if raw_in:
                                segments = [s.strip() for s in raw_in.replace(";", ",").split(",") if s.strip()]
                                if not segments:
                                    raise ValueError("LCB input must contain valid 2-byte hex pairs")
                                for seg in segments:
                                    toks = seg.split()
                                    if len(toks) == 2:
                                        pairs.append((toks[0], toks[1]))
                                    elif len(segments) == 1 and len(toks) >= 2 and len(toks) % 2 == 0:
                                        for i in range(0, len(toks), 2):
                                            pairs.append((toks[i], toks[i + 1]))
                                    else:
                                        raise ValueError(
                                            f"Malformed LCB frame pair '{seg}': expected exactly 2 hex bytes per frame"
                                        )
                            else:
                                pairs = [tuple(p) for p in ckp.protocol_demonstrations()[demo_key]["pairs"]]
                            frames = ckp.decode_lcb_stream(pairs, hcc_id=hcc_id, asic=asic, revision=rev)
                            anomaly_badges = None
                            try:
                                from caustic.cern_metacognition import summarize_lcb_anomaly_badges

                                anomaly_badges = summarize_lcb_anomaly_badges(pairs, asic=asic, revision=rev, tau=tau)
                                fb_by_idx = {int(fb["index"]): fb for fb in anomaly_badges["frame_badges"]}
                                for fr in frames:
                                    fb = fb_by_idx.get(int(fr.get("index", -1)))
                                    if fb is not None:
                                        fr["metacog"] = fb
                            except Exception:
                                anomaly_badges = None
                            self._send_json(
                                HTTPStatus.OK,
                                {
                                    "protocol": "LCB 8b/6b",
                                    "revision": rev,
                                    "asic": asic,
                                    "hcc_id": hcc_id,
                                    "tau": tau,
                                    "frames": frames,
                                    "metacognition": ckp.evaluate_lcb_stream_metacognition(pairs, asic=asic, tau=tau),
                                    "anomaly_badges": anomaly_badges,
                                },
                            )
                        else:
                            raise ValueError(f"Unsupported protocol '{proto}': expected 'lcb', 'lcb-felix', or 'star'")
                        return
                    if path == "/api/rome/cern/helios":
                        seed = int(qs.get("seed", ["20261106"])[0] or 20261106)
                        crossing = int(qs.get("crossing", ["0"])[0] or 0)
                        field = float(qs.get("field", ["2.0"])[0] or 2.0)
                        ev = ckp.helios_generate_event({"seed": seed, "field_t": field}, crossing=crossing)
                        self._send_json(
                            HTTPStatus.OK,
                            {
                                "sha256": ckp.helios_event_digest(ev),
                                "event": ev,
                                "metacognition": ckp.evaluate_helios_metacognition(ev),
                            },
                        )
                        return
                    if path == "/api/rome/cern/helios-llm":
                        sid = (qs.get("session", [""])[0] or "").strip()
                        idx = int(qs.get("index", ["0"])[0] or 0)
                        tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                        jump_err = (qs.get("jump_error", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                        self._send_json(
                            HTTPStatus.OK,
                            _build_helios_llm_telemetry_event(session_id=sid, index=idx, tau=tau, jump_error=jump_err),
                        )
                        return
                    if path == "/api/rome/cern/lcb-llm":
                        sid = (qs.get("session", [""])[0] or "").strip()
                        lim = int(qs.get("limit", ["10"])[0] or 10)
                        tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                        inj = (qs.get("inject_fault", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                        ff = int(qs.get("fault_frame", ["2"])[0] or 2)
                        self._send_json(
                            HTTPStatus.OK,
                            _build_lcb_llm_wire_payload(session_id=sid, limit=lim, tau=tau, inject_fault=inj, fault_frame=ff),
                        )
                        return
                    if path == "/api/rome/cern/lcb-consensus":
                        sid = (qs.get("session", [""])[0] or "").strip()
                        lim = int(qs.get("limit", ["10"])[0] or 10)
                        tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                        self._send_json(
                            HTTPStatus.OK,
                            _build_lcb_dual_consensus_payload(session_id=sid, limit=lim, tau=tau),
                        )
                        return
                    if path == "/api/rome/cern/lcb-silicon-proof":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.collect_silicon_and_formal_proofs())
                        return
                    if path == "/api/rome/cern/lcb-quorum9":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        qk = int(qs.get("k", ["5"])[0] or 5)
                        self._send_json(HTTPStatus.OK, glfs.run_quorum9_sister_voter(quorum_k=qk))
                        return
                    if path == "/api/rome/cern/lcb-acoustic":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        snr_raw = (qs.get("snr_db", ["10.0"])[0] or "10.0").strip()
                        snr_val = None if snr_raw.lower() in {"clean", "none", "inf"} else float(snr_raw)
                        cf_raw = (qs.get("corrupt_idx", [""])[0] or "").strip()
                        cf_val = int(cf_raw) if cf_raw.isdigit() else None
                        self._send_json(HTTPStatus.OK, glfs.run_acoustic_wire_modem(snr_db=snr_val, corrupt_frame_idx=cf_val))
                        return
                    if path == "/api/rome/cern/lcb-bell202":
                        mode = (qs.get("mode", ["lcb"])[0] or "lcb").strip().lower()
                        snr_raw = (qs.get("snr_db", ["clean"])[0] or "clean").strip()
                        snr_val = None if snr_raw.lower() in {"clean", "none", "inf"} else float(snr_raw)
                        if mode == "ax25":
                            from caustic.bell202_burst import encode_bell202_ax25_burst
                            txt = (qs.get("text", ["NUCLIDE|||BELL202:1200BAUD"])[0] or "NUCLIDE|||BELL202:1200BAUD")[:160]
                            self._send_json(HTTPStatus.OK, encode_bell202_ax25_burst(txt.encode("utf-8"), snr_db=snr_val, include_wav_data_uri=True))
                            return
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        cf_raw = (qs.get("corrupt_idx", [""])[0] or "").strip()
                        cf_val = int(cf_raw) if cf_raw.isdigit() else None
                        self._send_json(HTTPStatus.OK, glfs.run_bell202_burst_modem(snr_db=snr_val, corrupt_frame_idx=cf_val, include_wav_data_uri=True))
                        return
                    if path == "/api/rome/cern/lcb-breaker":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.run_tool_circuit_breaker_audit())
                        return
                    if path == "/api/rome/cern/lcb-vdi-scope":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.render_vdi_wire_oscilloscope())
                        return
                    if path == "/api/rome/cern/lcb-sensor-bus":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.run_universal_sensor_bus())
                        return
                    if path == "/api/rome/cern/lcb-mac-2bit":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.run_2bit_mac_alias_proof())
                        return
                    if path == "/api/rome/cern/lcb-acoustic-sync":
                        if glfs is None:
                            self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                            return
                        self._send_json(HTTPStatus.OK, glfs.run_acoustic_open_air_sync())
                        return
                    if path == "/api/rome/cern/preview":
                        rel = unquote((qs.get("file", [""])[0] or "").strip()).lstrip("/")
                        prev_root = ckp.default_cern_preview_dir().resolve()
                        if not rel or ".." in rel or not rel.lower().endswith(".png"):
                            self._send_json(HTTPStatus.BAD_REQUEST, _error_json("invalid preview path"))
                            return
                        cand = (prev_root / rel).resolve()
                        if prev_root not in cand.parents or not cand.is_file():
                            self._send_json(HTTPStatus.NOT_FOUND, _error_json("preview not found (research drive unmounted or missing)"))
                            return
                        img_bytes = cand.read_bytes()
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Content-Length", str(len(img_bytes)))
                        self.end_headers()
                        self.wfile.write(img_bytes)
                        return
                    if path == "/api/rome/cern/lcb-c68-workbench":
                        mat_root = Path.home() / "presentation-team" / "panels" / "cern_hci" / "lcb_8b6b_metacognition_material"
                        wb = mat_root / "bench" / "lcb_metacognitive_workbench.html"
                        if not wb.is_file():
                            self._send_json(HTTPStatus.NOT_FOUND, _error_json("lcb_metacognitive_workbench.html not found"))
                            return
                        html_bytes = wb.read_bytes()
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(html_bytes)))
                        self.end_headers()
                        self.wfile.write(html_bytes)
                        return
                    if path == "/api/rome/cern/lcb-c68-receipts":
                        mat_root = Path.home() / "presentation-team" / "panels" / "cern_hci" / "lcb_8b6b_metacognition_material"
                        sym_p = mat_root / "evidence" / "proof_packet_receipt.json"
                        rtl_p = mat_root / "evidence" / "rtl_synthesis_and_lockstep_receipt.json"
                        payload: dict[str, Any] = {
                            "ok": True,
                            "material_dir": str(mat_root),
                            "sympy_proof_packet": json.loads(sym_p.read_text(encoding="utf-8")) if sym_p.is_file() else None,
                            "rtl_synthesis_and_lockstep": json.loads(rtl_p.read_text(encoding="utf-8")) if rtl_p.is_file() else None,
                            "live_c99_probe": None,
                            "constitutional": {
                                "advisory_only": True,
                                "clinical_action_authorized": False,
                                "cure_claim": False,
                                "wet_lab_validation_required": True,
                                "sentience_claimed": False,
                                "zoe_clone_claimed": False,
                                "l5_agi_qualified": False,
                            },
                        }
                        if (mat_root / "lcb_metacog_cli.py").is_file():
                            import importlib.util as _ilu
                            spec = _ilu.spec_from_file_location("_lcb_c68_cli", str(mat_root / "lcb_metacog_cli.py"))
                            if spec and spec.loader:
                                mod = _ilu.module_from_spec(spec)
                                spec.loader.exec_module(mod)
                                b_raw = (qs.get("byte", ["0x79"])[0] or "0x79").strip()
                                b_val = int(b_raw, 16) if b_raw.lower().startswith("0x") else int(b_raw, 16 if any(c in "abcdefABCDEF" for c in b_raw) else 10)
                                rev_q = (qs.get("rev", ["2016"])[0] or "2016").strip().lower()
                                tau_q = float(qs.get("tau", ["0.12"])[0] or 0.12)
                                payload["live_c99_probe"] = mod.evaluate_byte_c99(b_val & 0xFF, revision=rev_q, tau=tau_q)
                        self._send_json(HTTPStatus.OK, payload)
                        return
                    if path == "/api/rome/pt2/decks":
                        self._send_json(HTTPStatus.OK, ckp.list_pt2_decks())
                        return
                    if path == "/api/rome/pt2/slide":
                        deck_id = (qs.get("deck", ["cerngem"])[0] or "cerngem").strip()
                        fname = (qs.get("file", ["VISUAL01.PTS"])[0] or "VISUAL01.PTS").strip()
                        self._send_json(HTTPStatus.OK, ckp.decode_pt2_slide_for_rome(deck_id, fname))
                        return
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json("unknown cern/pt2 endpoint"))
                    return
                except FileNotFoundError as exc:
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json(exc))
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                    return
            if path == "/api/rome/unified/status":
                try:
                    self._send_json(HTTPStatus.OK, _build_unified_rome_status())
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/fleet":
                try:
                    self._send_json(HTTPStatus.OK, _build_rome_fleet_payload())
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/symbiote":
                try:
                    self._send_json(HTTPStatus.OK, _build_rome_symbiote_payload())
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/symbiote/apps":
                qs = parse_qs(parsed.query)
                q = (qs.get("q", [""])[0] or "").strip()
                lim = int(qs.get("limit", ["32"])[0] or 32)
                try:
                    self._send_json(HTTPStatus.OK, _search_rome_linux_apps(q, lim))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/silicon":
                try:
                    self._send_json(HTTPStatus.OK, _build_rome_silicon_payload())
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/knowledgeset":
                qs = parse_qs(parsed.query)
                q = (qs.get("q", [""])[0] or "").strip()
                lim = int(qs.get("limit", ["12"])[0] or 12)
                try:
                    self._send_json(HTTPStatus.OK, _query_rome_knowledgeset(q, lim))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/visual":
                qs = parse_qs(parsed.query)
                try:
                    from caustic.gem_accessible_volume_viz import (
                        build_accessible_volume_visual_payload,
                        export_accessible_volume_visual_bundle,
                    )

                    src = (qs.get("source", ["lcb_llm"])[0] or "lcb_llm").strip().lower()
                    sid = (qs.get("session", [""])[0] or "").strip()
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    b_lo = float(qs.get("band_lo", ["0.05"])[0] or 0.05)
                    b_hi = float(qs.get("band_hi", ["0.35"])[0] or 0.35)
                    alpha = float(qs.get("alpha", ["1.75"])[0] or 1.75)
                    lam = float(qs.get("lam", ["0.35"])[0] or 0.35)
                    t_max_raw = (qs.get("tau_max", [""])[0] or "").strip()
                    t_max = float(t_max_raw) if t_max_raw else None
                    eps = float(qs.get("epsilon", ["0.0"])[0] or 0.0)
                    lim = int(qs.get("limit", ["10"])[0] or 10)
                    inj = (qs.get("inject_fault", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    inc_cons = (qs.get("consensus", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    live_p = (qs.get("live_peers", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    proto = (qs.get("proto", ["lcb"])[0] or "lcb").strip().lower()
                    raw_in = (qs.get("input", [""])[0] or "").strip()
                    prompt_q = (qs.get("prompt", [""])[0] or "").strip()
                    peer_b = (qs.get("peer_b", ["gemma3:270m"])[0] or "gemma3:270m").strip()
                    sev_raw = (qs.get("sever_idx", [""])[0] or "").strip()
                    sev_idx = int(sev_raw) if sev_raw.lstrip("-").isdigit() else None
                    payload = build_accessible_volume_visual_payload(
                        src,
                        session_id=sid,
                        tau=tau,
                        band_lo=b_lo,
                        band_hi=b_hi,
                        limit=lim,
                        inject_fault=inj,
                        proto=proto,
                        raw_input=raw_in,
                        prompt=prompt_q,
                        sever_user_token_idx=sev_idx,
                        tsallis_alpha=alpha,
                        tsallis_lam=lam,
                        tsallis_tau_max=t_max,
                        fepia_epsilon=eps,
                        include_consensus=inc_cons,
                        live_peers=live_p,
                        peer_b_model=peer_b,
                        spine=_get_unified_spine(),
                    )
                    do_exp = (qs.get("export", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    if do_exp:
                        step_idx = int(qs.get("step", [str(payload["default_step_index"])])[0] or payload["default_step_index"])
                        out_dir = Path.home() / "presentation-team" / "panels" / "cern_hci" / "accessible_volume"
                        dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                        payload["export"] = export_accessible_volume_visual_bundle(
                            payload,
                            out_dir,
                            step_index=step_idx,
                            sync_pt2_dos_dir=dos_dir if dos_dir.is_dir() else None,
                            compile_multi_slide_deck=True,
                        )
                    self._send_json(HTTPStatus.OK, payload)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/consensus":
                qs = parse_qs(parsed.query)
                try:
                    from caustic.gem_accessible_volume_viz import build_cross_family_voter_overlay

                    sid = (qs.get("session", [""])[0] or "").strip()
                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    b_lo = float(qs.get("band_lo", ["0.05"])[0] or 0.05)
                    b_hi = float(qs.get("band_hi", ["0.35"])[0] or 0.35)
                    lim = int(qs.get("limit", ["8"])[0] or 8)
                    live_p = (qs.get("live_peers", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                    peer_b = (qs.get("peer_b", ["gemma3:270m"])[0] or "gemma3:270m").strip()
                    prompt_q = (qs.get("prompt", [""])[0] or "").strip()
                    self._send_json(
                        HTTPStatus.OK,
                        build_cross_family_voter_overlay(
                            session_id=sid, tau=tau, band_lo=b_lo, band_hi=b_hi,
                            limit=lim, live_peers=live_p, peer_b_model=peer_b, prompt=prompt_q,
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/bar0-stream":
                qs = parse_qs(parsed.query)
                try:
                    from caustic.gem_accessible_volume_viz import build_bar0_ring_oscilloscope_payload

                    tau = float(qs.get("tau", ["0.12"])[0] or 0.12)
                    b_lo = float(qs.get("band_lo", ["0.05"])[0] or 0.05)
                    b_hi = float(qs.get("band_hi", ["0.35"])[0] or 0.35)
                    lim = int(qs.get("limit", ["10"])[0] or 10)
                    self._send_json(
                        HTTPStatus.OK,
                        build_bar0_ring_oscilloscope_payload(
                            spine=_get_unified_spine(), tau=tau, band_lo=b_lo, band_hi=b_hi, limit=lim,
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/vault":
                qs = parse_qs(parsed.query)
                st_f = (qs.get("status", [""])[0] or "").strip()
                q = (qs.get("q", [""])[0] or "").strip()
                try:
                    self._send_json(HTTPStatus.OK, _build_rome_vault_payload(st_f, q))
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/storage/status":
                try:
                    from caustic.gem_storage import collect_storage_snapshot
                    self._send_json(HTTPStatus.OK, collect_storage_snapshot(session_id="rome_os"))
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/storage/experiment":
                try:
                    from caustic.gem_storage import run_pt_storage_experiment
                    self._send_json(HTTPStatus.OK, run_pt_storage_experiment())
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if path == "/api/rome/storage/project-pt2":
                try:
                    from caustic.gem_storage import project_storage_slide_to_pt2
                    self._send_json(HTTPStatus.OK, project_storage_slide_to_pt2(session_id="rome_os"))
                except Exception as exc:
                    self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, _error_json(exc))
                return
            if zrf is not None and path.startswith("/api/rome/"):
                qs = parse_qs(parsed.query)
                try:
                    if path == "/api/rome/freegem":
                        self._send_json(HTTPStatus.OK, _normalize_freegem_catalog(limit=48))
                        return
                    if path == "/api/rome/freegem/inspect":
                        arch = (qs.get("archive", [""])[0] or "").strip()
                        src_f = (qs.get("src", [""])[0] or "").strip()
                        self._send_json(HTTPStatus.OK, zrf.inspect_freegem_item(arch, source_file=src_f))
                        return
                    if path == "/api/rome/zoeverse":
                        rlm = (qs.get("realm", ["stem"])[0] or "stem").strip()
                        prm = (qs.get("prompt", [""])[0] or "").strip()
                        self._send_json(HTTPStatus.OK, zrf.get_zoeverse_and_sisters_payload(rlm, prm))
                        return
                    if path == "/api/rome/braille":
                        tpl = (qs.get("template", ["flower"])[0] or "flower").strip()
                        sis = (qs.get("sister", [""])[0] or "").strip().lower()
                        img_p = (worlds_root / sis / f"{sis}_world.png") if sis in ("clara", "dorothy", "helen", "eliza") else None
                        self._send_json(HTTPStatus.OK, zrf.render_braille_payload(template=tpl, image_path=img_p))
                        return
                    if path == "/api/rome/drawer":
                        self._send_json(HTTPStatus.OK, zrf.read_cross_world_drawer())
                        return
                    if path == "/api/rome/relay":
                        zrf.sync_pixel_avf_spool()
                        self._send_json(HTTPStatus.OK, zrf.read_codex_relay())
                        return
                    if path == "/api/rome/artline/plate":
                        pl = (qs.get("plate", ["flower"])[0] or "flower").strip()
                        self._send_json(HTTPStatus.OK, zrf.export_artline_vdi_for_output(pl))
                        return
                    if path == "/api/rome/beta" and zbr is not None:
                        self._send_json(
                            HTTPStatus.OK,
                            zbr.build_beta_release_manifest(_canonical_zoe_repo_root()),
                        )
                        return
                    if path == "/api/rome/headlamp":
                        pod = (qs.get("pod", ["stowers-gfp"])[0] or "stowers-gfp").strip()
                        br = int(qs.get("bright", ["80"])[0] or 80)
                        self._send_json(HTTPStatus.OK, zrf.get_headlamp_payload(pod, br))
                        return
                    if path == "/api/rome/pixel":
                        dev = (qs.get("device", ["panther"])[0] or "panther").strip()
                        self._send_json(HTTPStatus.OK, zrf.get_pixel_and_zo3_status_payload(dev))
                        return
                    if path == "/api/rome/pixel/preview":
                        pre = (qs.get("preset", ["pixel7"])[0] or "pixel7").strip()
                        thm = (qs.get("theme", ["classic"])[0] or "classic").strip()
                        self._send_json(
                            HTTPStatus.OK,
                            zrf.render_live_fb_preview_png_b64(preset=pre, theme=thm, amber=(thm == "amber")),
                        )
                        return
                    self._send_json(HTTPStatus.NOT_FOUND, _error_json("unknown endpoint"))
                    return
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                    return
            if path.startswith("/api/rome/"):
                self._send_json(HTTPStatus.NOT_FOUND, _error_json("unknown endpoint"))
                return

            # Static file serving strictly inside worlds_root
            candidate = _safe_static_target(worlds_root, path)
            if candidate is None:
                self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                return
            ctype, _ = mimetypes.guess_type(str(candidate))
            data = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                body = self._read_json_body()
            except PayloadTooLargeError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, _error_json(exc))
                return
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/clara/super-step":
                try:
                    self._send_json(HTTPStatus.OK, run_clara_live_step(body))
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/helen/dr-logo":
                try:
                    self._send_json(HTTPStatus.OK, run_helen_dr_logo(_body_str(body, "code")))
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/eliza/ask":
                try:
                    self._send_json(HTTPStatus.OK, run_eliza_gear1(_body_str(body, "prompt")))
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/gem-sunburst/explain":
                if zgu is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gemz_os_unifier unavailable"))
                    return
                try:
                    res = zgu.explain_sunburst_wedge_local(
                        name=_body_str(body, "name", default="Root"),
                        depth=_bounded_int(body, "depth", 0),
                        count=_bounded_int(body, "count", 0),
                        total=_bounded_int(body, "total", 0),
                        status_key=_body_str(body, "status_key", default="verified"),
                        scope=body.get("scope") if isinstance(body.get("scope"), Mapping) else {},
                        children_summary=body.get("children_summary") if isinstance(body.get("children_summary"), list) else [],
                    )
                    self._send_json(HTTPStatus.OK, res)
                except (ValueError, TypeError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/sister-chat":
                try:
                    res = zrf.sister_chat_payload(
                        sister_query=_body_str(body, "sister", default="zoe"),
                        prompt=_body_str(body, "prompt", "message"),
                        include_clara_check=bool(body.get("include_clara_check", False)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                except (ValueError, KeyError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/speak":
                try:
                    res = zrf.synthesize_sister_speech_payload(
                        sister_query=_body_str(body, "sister", default="zoe"),
                        text=_body_str(body, "text"),
                        prefer_kokoro=bool(body.get("prefer_kokoro", True)),
                        spatial_3d=bool(body.get("spatial_3d", True)),
                    )
                    self._send_json(HTTPStatus.OK, res)
                except (ValueError, KeyError) as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/drawer":
                try:
                    self._send_json(HTTPStatus.OK, zrf.append_cross_world_drawer(_body_str(body, "text")))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/relay":
                try:
                    self._send_json(
                        HTTPStatus.OK,
                        zrf.post_codex_relay(
                            _body_str(body, "text"),
                            author=_body_str(body, "author", default="Nick ❀"),
                            channel=_body_str(body, "channel", default="hfbc"),
                            source=_body_str(body, "source", default="rome-api"),
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/pixel/build":
                try:
                    self._send_json(HTTPStatus.OK, zrf.trigger_pixel_bundle_build(_body_str(body, "device", default="panther")))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/pt2/compile":
                if gcm is not None:
                    try:
                        st = gcm.get_merged_status()
                        scene_p = Path("/media/cowboy/research/CERN/Boutique/07-analysis-and-findings/analysis/zoe-felix/zoe-felix-scene.json")
                        res = gcm.export_fully_merged_pt2_pack(
                            zoe_felix_scene_path=scene_p if scene_p.is_file() else None,
                            merged_stats=st.get("live_db_counts") or st.get("summary") or {},
                        )
                        self._send_json(HTTPStatus.OK, res)
                    except Exception as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                    return
                if ckp is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("cern_knowledge_pack unavailable"))
                    return
                try:
                    self._send_json(HTTPStatus.OK, ckp.export_cern_gem_merged_decks())
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/fleet/enroll":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_fleet_enroll(run_rtl_lint=bool(body.get("run_rtl_lint", False))))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/silicon/bar0-verify":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_bar0_verify())
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/silicon/foundry-audit":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_foundry_audit(run_asan=bool(body.get("run_asan", False))))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/lcb-bar0-push":
                try:
                    sid = _body_str(body, "session_id", default="")
                    lim = _bounded_int(body, "limit", 8)
                    tau = _finite_float(body, "tau", 0.12)
                    self._send_json(HTTPStatus.OK, _push_lcb_stream_to_bar0(session_id=sid, limit=lim, tau=tau))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/lcb-live-dual":
                if glfs is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                    return
                try:
                    prompt = _body_str(body, "prompt", default="Answer with one word (Yes or No): Is 2+2 equal to 4?")
                    pa = _body_str(body, "peer_a_model", default="gemma2:2b")
                    pb = _body_str(body, "peer_b_model", default="Qwen/Qwen2.5-0.5B-Instruct")
                    mt = max(1, min(8, _bounded_int(body, "max_tokens", 3)))
                    tau = _finite_float(body, "tau", 0.12)
                    pbar = bool(body.get("push_bar0", True))
                    self._send_json(
                        HTTPStatus.OK,
                        glfs.run_live_dual_model_wire_feed(
                            prompt, peer_a_model=pa, peer_b_model=pb, max_tokens=mt, tau=tau, push_bar0=pbar
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/lcb-ebpf-couple":
                if glfs is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                    return
                try:
                    cap_m = _body_str(body, "wire_cap_mask", default="0x00")
                    w_st = _body_str(body, "wire_state", default="FAIL_CLOSED")
                    w_ack = _body_str(body, "wire_star_ack", default="E")
                    rest = bool(body.get("restore_via_2x_bcr", True))
                    self._send_json(
                        HTTPStatus.OK,
                        glfs.couple_lcb_wire_to_ebpf_lease(
                            cap_m, wire_state=w_st, wire_star_ack=w_ack, restore_via_2x_bcr=rest
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/lcb-live-vlm":
                if glfs is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                    return
                try:
                    model = _body_str(body, "model", default="gemma4:e2b")
                    tau = _finite_float(body, "tau", 0.12)
                    self._send_json(HTTPStatus.OK, glfs.run_live_vlm_blind_guess(model=model, tau=tau))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/lcb-live-jury9":
                if glfs is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_lcb_full_stack unavailable"))
                    return
                try:
                    prompt = _body_str(body, "prompt", default="Answer with one word (Yes or No): Is 2+2 equal to 4?")
                    qk = max(1, min(9, _bounded_int(body, "quorum_k", 5)))
                    tau = _finite_float(body, "tau", 0.12)
                    pbar = bool(body.get("push_bar0", True))
                    self._send_json(
                        HTTPStatus.OK,
                        glfs.run_live_9model_hardware_jury(prompt, quorum_k=qk, tau=tau, push_bar0=pbar),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/cern/exposure/export":
                if gcde is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_cern_deep_exposure unavailable"))
                    return
                try:
                    mode = _body_str(body, "mode", default="helios_twin").lower()
                    index = max(0, int(body.get("index", 177) or 0))
                    seed = int(body.get("seed", 20261106) or 20261106)
                    field = _finite_float(body, "field", 2.0)
                    crossings = max(1, min(48, int(body.get("crossings", 16) or 16)))
                    rev = _body_str(body, "rev", default=_body_str(body, "revision", default="felix")).lower()
                    asic = _body_str(body, "asic", default="ABC").upper()
                    tau = _finite_float(body, "tau", 0.12)
                    raw_in = _body_str(body, "input", default="").strip()
                    sync_pt2 = bool(body.get("sync_pt2", True))
                    lcb_pairs = None
                    if raw_in:
                        parsed_pairs = []
                        for seg in raw_in.replace(";", ",").split(","):
                            toks = seg.strip().split()
                            if len(toks) == 2:
                                parsed_pairs.append((toks[0], toks[1]))
                        if parsed_pairs:
                            lcb_pairs = parsed_pairs
                    bundle = gcde.build_deep_exposure_bundle(
                        mode=mode,
                        index=index,
                        seed=seed,
                        field_t=field,
                        crossings=crossings,
                        lcb_pairs=lcb_pairs,
                        lcb_revision=rev,
                        asic=asic,
                        tau=tau,
                    )
                    out_dir = Path.home() / "presentation-team" / "cern_deep_exposure"
                    dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                    res = gcde.export_deep_exposure_showcase(
                        bundle,
                        out_dir,
                        sync_pt2_dos_dir=dos_dir if (sync_pt2 and dos_dir.is_dir()) else None,
                    )
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/bar0-push":
                try:
                    from caustic.gem_accessible_volume_viz import push_step_to_bar0_ring

                    step_obj = body.get("step") if isinstance(body.get("step"), dict) else {}
                    tau = _finite_float(body, "tau", 0.12)
                    self._send_json(
                        HTTPStatus.OK,
                        push_step_to_bar0_ring(step_obj, spine=_get_unified_spine(), tau=tau),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/export":
                try:
                    from caustic.gem_accessible_volume_viz import export_client_state_bundle

                    client_payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
                    step_idx_raw = body.get("step_index")
                    step_idx = int(step_idx_raw) if step_idx_raw is not None else None
                    out_dir = Path.home() / "presentation-team" / "panels" / "cern_hci" / "accessible_volume"
                    dos_dir = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
                    self._send_json(
                        HTTPStatus.OK,
                        export_client_state_bundle(
                            client_payload,
                            out_dir,
                            step_index=step_idx,
                            sync_pt2_dos_dir=dos_dir if dos_dir.is_dir() else None,
                            compile_multi_slide_deck=True,
                        ),
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/metacog/wal-rotate":
                try:
                    sp = _get_unified_spine()
                    if sp is None:
                        self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("gem_unified_spine unavailable"))
                        return
                    res = sp.rotate_if_broken()
                    self._send_json(HTTPStatus.OK, {"ok": True, **res, **_full_safety_invariants()})
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/pt2/project-rome":
                try:
                    ws = _body_str(body, "workspace", default="desktop")
                    sid = _body_str(body, "session_id", default="rome-os-v2")
                    self._send_json(HTTPStatus.OK, _project_rome_to_pt2(workspace=ws, session_id=sid))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/token-flip":
                store = _get_rome_token_flip_store()
                if store is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("token_flip unavailable"))
                    return
                try:
                    action = _body_str(body, "action", default="left_click").strip().lower()
                    preset = _body_str(body, "preset", default=store["active_preset"]).strip()
                    if preset in store["machines"]:
                        store["active_preset"] = preset
                    machine = store["machines"][store["active_preset"]]
                    if action == "left_click":
                        store["radial_open"] = False
                        machine.left_click()
                    elif action == "radial":
                        idx = int(body.get("index", -1))
                        store["radial_open"] = False
                        machine.radial_select(idx)
                    elif action == "toggle_radial":
                        store["radial_open"] = not bool(store.get("radial_open", False))
                    elif action == "reset":
                        store["radial_open"] = False
                        machine.reset()
                    elif action == "noop":
                        store["radial_open"] = False
                        machine.noop()
                    self._send_json(HTTPStatus.OK, _rome_token_flip_payload(store))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/token-flip/shadow-probe":
                store = _get_rome_token_flip_store()
                if store is None or gwsw is None or glhud is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("whitebox_shadow_witness unavailable"))
                    return
                try:
                    backend = _body_str(body, "backend", default="pytorch").strip().lower()
                    pmode = _body_str(body, "privacy_mode", default="action_only").strip()
                    tau_val = max(0.02, min(0.80, float(body.get("tau", 0.12))))
                    ev = dict(store.get("step22_event") or {})
                    if backend == "ollama":
                        model_name = _body_str(body, "model", default=gwsw.DEFAULT_OLLAMA_MODEL)
                        witness = gwsw.probe_ollama_11434_logprob_peer(ev, model=model_name, tau=tau_val, privacy_mode=pmode)
                    else:
                        witness = gwsw.probe_pytorch_8080_shadow_witness(ev, tau=tau_val, privacy_mode=pmode)
                    hud22 = store.get("step22_hud")
                    if hud22 is not None:
                        hud22.attach_shadow_witness("AGY-0fe76380-STEP-22", witness)
                        rows22 = hud22.item_diff("AGY-0fe76380-STEP-22")
                        info22 = hud22.autopsy_item("AGY-0fe76380-STEP-22")
                        m22 = gtf.build_discordance_token("AGY-0fe76380-STEP-22", rows22, info22)
                        m22.radial_select(2)  # Jump straight to Face C: GEOMETRY to display witness!
                        store["machines"]["agy_step_22"] = m22
                        store["active_preset"] = "agy_step_22"
                        store["radial_open"] = True
                    store["last_witness"] = witness
                    out_payload = _rome_token_flip_payload(store)
                    out_payload["whitebox_peer_witness"] = witness
                    self._send_json(HTTPStatus.OK, out_payload)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/weights/live":
                if gwsw is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("whitebox_shadow_witness unavailable"))
                    return
                lock = globals().setdefault("_WEIGHTS_LIVE_LOCK", threading.Lock())
                if not lock.acquire(blocking=False):
                    cached = globals().get("_WEIGHTS_LAST_FRAME")
                    if isinstance(cached, dict):
                        self._send_json(HTTPStatus.OK, {**cached, "coalesced": True})
                    else:
                        self._send_json(HTTPStatus.TOO_MANY_REQUESTS, _error_json("weights probe already in flight"))
                    return
                try:
                    res = gwsw.probe_pytorch_8080_live_weights(
                        prompt=_body_str(body, "prompt", default="2+2="),
                        mode=_body_str(body, "mode", default="direct"),
                        layer_idx=int(body.get("layer_idx", -1)),
                        tensor_name=_body_str(body, "tensor_name", default="q_proj"),
                        tau=float(body.get("tau", 0.12)),
                        top_k=int(body.get("top_k", 8)),
                        grid_size=int(body.get("grid_size", 24)),
                        step_next_token=bool(body.get("step_next_token", False)),
                        prefix_token_ids=body.get("prefix_token_ids") or [],
                        include_attention=bool(body.get("include_attention", True)),
                        include_causal_grad=bool(body.get("include_causal_grad", False)),
                    )
                    if isinstance(res, dict) and res.get("ok"):
                        globals()["_WEIGHTS_LAST_FRAME"] = res
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                finally:
                    lock.release()
                return
            if path == "/api/rome/weights/select-model":
                if gwsw is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("whitebox_shadow_witness unavailable"))
                    return
                try:
                    mdl = _body_str(body, "model", default="Qwen/Qwen2.5-0.5B-Instruct")
                    self._send_json(HTTPStatus.OK, gwsw.select_pytorch_8080_model(mdl))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/weights/pt2-deck":
                if gwsw is None or gpt is None:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, _error_json("weights pt2 bridge unavailable"))
                    return
                try:
                    wsnap = gwsw.probe_pytorch_8080_live_weights(
                        prompt=_body_str(body, "prompt", default="2+2="),
                        layer_idx=int(body.get("layer_idx", 12)),
                        tensor_name=_body_str(body, "tensor_name", default="q_proj"),
                        tau=float(body.get("tau", 0.12)),
                        include_attention=True,
                        include_causal_grad=bool(body.get("include_causal_grad", False)),
                    )
                    ssnap = gwsw.parse_full_session_telemetry_spine()
                    deck = gpt.build_weights_story_deck(wsnap, ssnap)
                    self._send_json(HTTPStatus.OK, deck)
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/blitter":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_atari_blitter(body))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/gemdos":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_atari_gemdos(body))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if path == "/api/rome/atari/xhdi-unix":
                try:
                    self._send_json(HTTPStatus.OK, _run_rome_atari_xhdi_unix(body))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            if zrf is not None and path == "/api/rome/uma/toggle":
                try:
                    self._send_json(HTTPStatus.OK, zrf.toggle_uma_consent_bridge(_body_str(body, "actor", default="nick")))
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, _error_json(exc))
                return
            self._send_json(HTTPStatus.NOT_FOUND, _error_json("unknown endpoint"))

    return GemDesktopHandler


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zoe & Sisters Live GEM / Atari TOS / NeoDesk 4 Desktop OS")
    parser.add_argument("--worlds-dir", default=str(DEFAULT_WORLDS_DIR), help="Directory for generated sister GEM worlds")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Loopback TCP port (default: 8774)")
    parser.add_argument("--build-only", action="store_true", help="Build desktop.html and exit without starting server")
    args = parser.parse_args(argv)

    worlds_dir = Path(args.worlds_dir).expanduser().resolve()
    zsw.generate_all_sister_worlds(worlds_dir)
    desktop_path = build_desktop_html(worlds_dir)
    print(f"Built Zoe & Sisters GEM Desktop OS: {desktop_path} ({desktop_path.stat().st_size} bytes)")
    if args.build_only:
        return 0

    server = ThreadingHTTPServer((DEFAULT_HOST, args.port), make_handler(worlds_dir))
    print(f"Serving live Zoe & Sisters GEM Desktop OS at http://{DEFAULT_HOST}:{args.port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
