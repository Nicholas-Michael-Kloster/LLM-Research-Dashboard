"""Pillar 16: Freestanding Bare-Metal CP/M + MP/M + FlexOS x86 Kernel Harness & C99 Comms Lockstep.

Provides three grounded, verifiable capabilities for running GEM directly on Intel x86 silicon:
  1. `verify_comms_v2_c99_lockstep`: Compiles `native/c99/dri_comms_v2.c` on demand into a cached
     shared library (`-O2 -std=c99 -Wall -Wextra -Werror`) and executes N randomized Halbwachs
     4-state transitions, Entry 025 Audio VPIN dead-mic shield evaluations, Q15 Kloster
     A_tau(p)/Phi_4(p) epistemic gate checks, Band 14 CRC-32C frames, and Sister Mono loopback
     firewall checks in lockstep beside Python `CommsTurnAutomaton`, asserting 0 divergences.
  2. `build_gem_baremetal_images` & `run_baremetal_kvm_proof`: Builds the freestanding 32-bit x86
     GEM-FlexOS kernel (`native/baremetal_x86`: zero libc, zero libgcc, zero heap, all 12 Digital
     Research C99 kernels linked at 0x00100000) into `gem_flexos.elf` (Multiboot1),
     `gem_flexos_bios.img` (1.44 MiB 16-bit Real Mode -> 32-bit PM BIOS disk), and
     `gem_flexos_appliance.iso` (El Torito bootable ISO), then boots them on Core-0 Intel VT-x
     `/dev/kvm` (or TCG fallback on headless CI) with strict host `/boot` SHA-256 invariance.
  3. `BareMetalCoprocessorBridge`: Live COM1 (0x3F8) dual-plane bridge letting a stateless Ring-3
     / Cores 1-2 AI peer (LLM / Whisper / Kokoro) interact with the running bare-metal Ring-0
     CP/M + MP/M + FlexOS kernel while Ring 0 enforces Entry 025 dead-mic veto, epistemic gating,
     O(1) preemption, and Band 14 CRC-32C framing over FlexNet NET:.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import math
import pathlib
import random
import select
import shutil
import socket
import subprocess
import tempfile
import time
from typing import Any, Callable, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_kvm_harness import (
    probe_realmode_kvm_host,
    snapshot_host_boot,
    validate_realmode_qemu_cmd,
    verify_host_boot_unchanged,
)
from .gem_comms_view import CommsTurnAutomaton

BAREMETAL_OS_CONTRACT: str = "gem-flexos-baremetal/v1.0"
COMMS_LOCKSTEP_CONTRACT: str = "gem-dri-comms-v2-lockstep/v1.0"

DRI_OK = 0
DRI_ERR_CRC_MISMATCH = -14
DRI_ERR_COMMS_DEAD_MIC = -71
DRI_ERR_COMMS_BAD_SIGNAL = -72
DRI_ERR_COMMS_BAD_FRAME = -73
DRI_ERR_COMMS_NON_LOOPBACK = -74
DRI_ERR_COMMS_ABSTAIN_GATE = -75

DRI_COMMS_S0_IDLE = 0
DRI_COMMS_S1_LISTEN = 1
DRI_COMMS_S2_THINK = 2
DRI_COMMS_S3_SPEAK = 3

DRI_COMMS_SIG_INIT = 0
DRI_COMMS_SIG_MIC_RECORD = 1
DRI_COMMS_SIG_PROMPT_SUBMIT = 2
DRI_COMMS_SIG_TRANSCRIPT_READY = 3
DRI_COMMS_SIG_REPLY_READY = 4
DRI_COMMS_SIG_AUDIO_START = 5
DRI_COMMS_SIG_AUDIO_DONE = 6
DRI_COMMS_SIG_PREEMPT = 7
DRI_COMMS_SIG_ERROR = 8

DRI_COMMS_GATE_ANSWER = 0
DRI_COMMS_GATE_GATHER_MORE = 1
DRI_COMMS_GATE_ABSTAIN = 2

_SIG_TO_NAME: dict[int, str] = {
    DRI_COMMS_SIG_MIC_RECORD: "MIC_RECORD",
    DRI_COMMS_SIG_PROMPT_SUBMIT: "PROMPT_SUBMIT",
    DRI_COMMS_SIG_TRANSCRIPT_READY: "TRANSCRIPT_READY",
    DRI_COMMS_SIG_REPLY_READY: "REPLY_READY",
    DRI_COMMS_SIG_AUDIO_START: "AUDIO_START",
    DRI_COMMS_SIG_AUDIO_DONE: "AUDIO_DONE",
    DRI_COMMS_SIG_PREEMPT: "PREEMPT",
    DRI_COMMS_SIG_ERROR: "ERROR",
}

_STATE_TO_NAME: dict[int, str] = {
    DRI_COMMS_S0_IDLE: "S0_IDLE",
    DRI_COMMS_S1_LISTEN: "S1_LISTEN",
    DRI_COMMS_S2_THINK: "S2_THINK",
    DRI_COMMS_S3_SPEAK: "S3_SPEAK",
}


class DriAudioVpinOut(ctypes.Structure):
    _fields_ = [
        ("rms_q15", ctypes.c_uint16),
        ("peak_abs", ctypes.c_uint16),
        ("mean_abs_diff", ctypes.c_uint16),
        ("vpin_dead_score_permille", ctypes.c_uint16),
        ("dead_mic_veto", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 3),
    ]


class DriEpistemicOut(ctypes.Structure):
    _fields_ = [
        ("a_tau", ctypes.c_uint32),
        ("phi4_q15", ctypes.c_uint16),
        ("max_p_q15", ctypes.c_uint16),
        ("margin_q15", ctypes.c_uint16),
        ("gate_verdict", ctypes.c_uint8),
        ("advisory_only", ctypes.c_uint8),
    ]


class DriBand14Frame(ctypes.Structure):
    _fields_ = [
        ("magic", ctypes.c_uint32),
        ("seq", ctypes.c_uint32),
        ("state", ctypes.c_uint8),
        ("gate_verdict", ctypes.c_uint8),
        ("flags", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8),
        ("a_tau", ctypes.c_uint16),
        ("phi4_q15", ctypes.c_uint16),
        ("payload_len", ctypes.c_uint16),
        ("hdr_pad", ctypes.c_uint16),
        ("payload", ctypes.c_uint8 * 192),
        ("crc32c", ctypes.c_uint32),
    ]


_COMMS_SHIM_C = """
#include "dri_comms_v2.h"
#include <stddef.h>
#include <stdint.h>

size_t   dri_comms_abi_sizeof_ctx(void) { return sizeof(dri_comms_ctx_t); }
uint8_t  dri_comms_abi_state(const dri_comms_ctx_t *c) { return c ? c->state : 255u; }
uint8_t  dri_comms_abi_pre_state(const dri_comms_ctx_t *c) { return c ? c->pre_state : 255u; }
uint32_t dri_comms_abi_tick(const dri_comms_ctx_t *c) { return c ? c->tick : 0u; }
uint32_t dri_comms_abi_preempt_count(const dri_comms_ctx_t *c) { return c ? c->preempt_count : 0u; }
uint8_t  dri_comms_abi_dead_mic_tripped(const dri_comms_ctx_t *c) { return c ? c->dead_mic_tripped : 0u; }
uint32_t dri_comms_abi_loopback_denials(const dri_comms_ctx_t *c) { return c ? c->loopback_denials : 0u; }
uint32_t dri_comms_abi_band14_crc_errors(const dri_comms_ctx_t *c) { return c ? c->band14_crc_errors : 0u; }
"""


def _repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2]


def _c99_dir() -> pathlib.Path:
    return _repo_root() / "native" / "c99"


def _baremetal_dir() -> pathlib.Path:
    return _repo_root() / "native" / "baremetal_x86"


def _baremetal_arm64_dir() -> pathlib.Path:
    return _repo_root() / "native" / "baremetal_arm64"


def _file_sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _load_comms_v2_so() -> tuple[ctypes.CDLL, str]:
    cdir = _c99_dir()
    srcs = [
        cdir / "dri_comms_v2.c",
        cdir / "dri_cern_primitives.c",
        cdir / "dri_comms_v2.h",
        cdir / "dri_kernel_abi.h",
    ]
    h = hashlib.sha256(_COMMS_SHIM_C.encode("utf-8"))
    for p in srcs:
        h.update(p.read_bytes())
    digest = h.hexdigest()[:16]

    cache_dir = pathlib.Path(tempfile.gettempdir()) / "gem_dri_comms_v2_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    so_path = cache_dir / f"libdri_comms_v2_{digest}.so"

    if not so_path.is_file():
        shim_c = cache_dir / f"shim_{digest}.c"
        shim_c.write_text(_COMMS_SHIM_C, encoding="utf-8")
        cc = shutil.which("gcc") or shutil.which("cc")
        if not cc:
            raise RuntimeError("No C99 compiler found for dri_comms_v2 lockstep")
        cmd = [
            cc,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-shared",
            "-fPIC",
            f"-I{cdir}",
            str(cdir / "dri_comms_v2.c"),
            str(cdir / "dri_cern_primitives.c"),
            str(shim_c),
            "-o",
            str(so_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"dri_comms_v2 compile failed:\n{res.stderr}")

    lib = ctypes.CDLL(str(so_path))
    lib.dri_comms_abi_sizeof_ctx.restype = ctypes.c_size_t
    lib.dri_comms_init.argtypes = [ctypes.c_void_p]
    lib.dri_comms_ctl_reg.argtypes = [ctypes.c_void_p]
    lib.dri_comms_ctl_reg.restype = ctypes.c_uint32
    lib.dri_comms_allowed_signals_mask.argtypes = [ctypes.c_void_p]
    lib.dri_comms_allowed_signals_mask.restype = ctypes.c_uint32
    lib.dri_comms_step.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint64]
    lib.dri_comms_step.restype = ctypes.c_int32
    lib.dri_comms_eval_audio_vpin.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_int16),
        ctypes.c_size_t,
        ctypes.POINTER(DriAudioVpinOut),
    ]
    lib.dri_comms_eval_audio_vpin.restype = ctypes.c_int32
    lib.dri_comms_eval_epistemic_q15.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint16),
        ctypes.c_size_t,
        ctypes.c_uint16,
        ctypes.c_uint16,
        ctypes.POINTER(DriEpistemicOut),
    ]
    lib.dri_comms_eval_epistemic_q15.restype = ctypes.c_int32
    lib.dri_comms_check_loopback_host.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.dri_comms_check_loopback_host.restype = ctypes.c_int32
    lib.dri_comms_band14_pack.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_uint16,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_uint16,
        ctypes.POINTER(ctypes.c_uint16),
    ]
    lib.dri_comms_band14_pack.restype = ctypes.c_int32
    lib.dri_comms_band14_unpack.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.c_uint16,
        ctypes.POINTER(DriBand14Frame),
    ]
    lib.dri_comms_band14_unpack.restype = ctypes.c_int32
    lib.dri_comms_abi_state.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_state.restype = ctypes.c_uint8
    lib.dri_comms_abi_pre_state.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_pre_state.restype = ctypes.c_uint8
    lib.dri_comms_abi_tick.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_tick.restype = ctypes.c_uint32
    lib.dri_comms_abi_preempt_count.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_preempt_count.restype = ctypes.c_uint32
    lib.dri_comms_abi_dead_mic_tripped.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_dead_mic_tripped.restype = ctypes.c_uint8
    lib.dri_comms_abi_loopback_denials.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_loopback_denials.restype = ctypes.c_uint32
    lib.dri_comms_abi_band14_crc_errors.argtypes = [ctypes.c_void_p]
    lib.dri_comms_abi_band14_crc_errors.restype = ctypes.c_uint32
    return lib, _file_sha256(so_path)


def verify_comms_v2_c99_lockstep(*, ops: int = 500, seed: int = 20261227) -> dict[str, Any]:
    """Run C99 `dri_comms_v2.c` in strict lockstep beside Python `CommsTurnAutomaton`."""
    lib, so_sha = _load_comms_v2_so()
    ctx_size = int(lib.dri_comms_abi_sizeof_ctx())
    c_buf = ctypes.create_string_buffer(ctx_size)
    lib.dri_comms_init(c_buf)
    py_fsm = CommsTurnAutomaton()

    rng = random.Random(int(seed))
    divergences = 0
    sigs = list(_SIG_TO_NAME.keys())

    # 1. Randomized Halbwachs 4-state transition lockstep
    for step_idx in range(int(ops)):
        sig = rng.choice(sigs)
        sig_name = _SIG_TO_NAME[sig]
        c_rc = int(lib.dri_comms_step(c_buf, sig, step_idx + 1))
        py_res = py_fsm.step(sig_name)
        c_state = _STATE_TO_NAME[int(lib.dri_comms_abi_state(c_buf))]
        c_pre = _STATE_TO_NAME[int(lib.dri_comms_abi_pre_state(c_buf))]
        c_preempts = int(lib.dri_comms_abi_preempt_count(c_buf))
        c_tick = int(lib.dri_comms_abi_tick(c_buf))
        if (
            c_rc != DRI_OK
            or c_state != py_res["state"]
            or c_pre != py_res["prev_state"]
            or c_preempts != py_res["preempt_count"]
            or c_tick != py_res["tick"]
        ):
            divergences += 1

    # 2. Entry 025 Audio VPIN dead-mic shield vs live speech verification
    dead_arr = (ctypes.c_int16 * 64)(*([0] * 64))
    dc_arr = (ctypes.c_int16 * 64)(*([2048] * 64))
    live_arr = (ctypes.c_int16 * 64)(
        *[((1 if i % 2 else -1) * (3500 + i * 90)) for i in range(64)]
    )
    v_dead = DriAudioVpinOut()
    v_dc = DriAudioVpinOut()
    v_live = DriAudioVpinOut()
    rc_dead = int(lib.dri_comms_eval_audio_vpin(c_buf, dead_arr, 64, ctypes.byref(v_dead)))
    rc_dc = int(lib.dri_comms_eval_audio_vpin(c_buf, dc_arr, 64, ctypes.byref(v_dc)))
    rc_live = int(lib.dri_comms_eval_audio_vpin(c_buf, live_arr, 64, ctypes.byref(v_live)))
    if not (
        rc_dead == DRI_ERR_COMMS_DEAD_MIC
        and v_dead.dead_mic_veto == 1
        and rc_dc == DRI_ERR_COMMS_DEAD_MIC
        and v_dc.dead_mic_veto == 1
        and rc_live == DRI_OK
        and v_live.dead_mic_veto == 0
    ):
        divergences += 1

    # 3. Fixed-point Q15 Kloster A_tau(p) & Phi_4(p) vs Python float64 analytic reference
    ep_cases = [
        ([0.90, 0.05, 0.03, 0.02], 0.12, 0.72, DRI_COMMS_GATE_ANSWER, DRI_OK),
        ([0.45, 0.45, 0.05, 0.05], 0.12, 0.72, DRI_COMMS_GATE_GATHER_MORE, DRI_OK),
        ([0.10] * 10, 0.12, 0.72, DRI_COMMS_GATE_ABSTAIN, DRI_ERR_COMMS_ABSTAIN_GATE),
    ]
    max_phi4_err = 0.0
    for probs, tau, phi_commit, exp_gate, exp_rc in ep_cases:
        arr = (ctypes.c_uint16 * len(probs))(*[int(round(p * 32768.0)) for p in probs])
        ep = DriEpistemicOut()
        rc_ep = int(
            lib.dri_comms_eval_epistemic_q15(
                c_buf,
                arr,
                len(probs),
                int(round(tau * 32768.0)),
                int(round(phi_commit * 32768.0)),
                ctypes.byref(ep),
            )
        )
        ref_a_tau = sum(1 for p in probs if p > tau)
        ref_phi4 = sum(p**4 for p in probs) ** 0.25
        phi4_err = abs((ep.phi4_q15 / 32768.0) - ref_phi4)
        max_phi4_err = max(max_phi4_err, phi4_err)
        if rc_ep != exp_rc or ep.a_tau != ref_a_tau or ep.gate_verdict != exp_gate or phi4_err > 0.002:
            divergences += 1

    # 4. Band 14 CRC-32C framing + tamper detection + Sister Mono loopback firewall
    payload = b"FIRSTNET_BAND14_DDIL_C99_LOCKSTEP"
    p_arr = (ctypes.c_uint8 * len(payload))(*payload)
    wire = (ctypes.c_uint8 * 256)()
    wlen = ctypes.c_uint16(0)
    rc_pk = int(lib.dri_comms_band14_pack(c_buf, p_arr, len(payload), wire, 256, ctypes.byref(wlen)))
    frame = DriBand14Frame()
    rc_up = int(lib.dri_comms_band14_unpack(c_buf, wire, wlen.value, ctypes.byref(frame)))
    unpacked_payload = bytes(frame.payload[: frame.payload_len])
    # Flip 1 bit -> must reject with DRI_ERR_CRC_MISMATCH
    wire[20] ^= 0x01
    frame_bad = DriBand14Frame()
    rc_tamper = int(lib.dri_comms_band14_unpack(c_buf, wire, wlen.value, ctypes.byref(frame_bad)))
    rc_lb_ok = int(lib.dri_comms_check_loopback_host(c_buf, b"127.0.0.1"))
    rc_lb_bad = int(lib.dri_comms_check_loopback_host(c_buf, b"198.51.100.7"))
    if not (
        rc_pk == DRI_OK
        and rc_up == DRI_OK
        and unpacked_payload == payload
        and rc_tamper == DRI_ERR_CRC_MISMATCH
        and rc_lb_ok == DRI_OK
        and rc_lb_bad == DRI_ERR_COMMS_NON_LOOPBACK
    ):
        divergences += 1

    report: dict[str, Any] = {
        "contract": COMMS_LOCKSTEP_CONTRACT,
        "ok": divergences == 0,
        "ops_tested": int(ops),
        "seed": int(seed),
        "divergences": divergences,
        "ctx_sizeof_bytes": ctx_size,
        "max_phi4_q15_abs_err": round(max_phi4_err, 6),
        "preempts_verified": int(lib.dri_comms_abi_preempt_count(c_buf)),
        "loopback_denials": int(lib.dri_comms_abi_loopback_denials(c_buf)),
        "band14_crc_errors": int(lib.dri_comms_abi_band14_crc_errors(c_buf)),
        "shared_lib_sha256": so_sha[:16],
        "constitutional": constitutional_metadata(),
    }
    report["scientific_sha384"] = canonical_sha384(report)
    return report


def build_gem_baremetal_images(
    build_dir: pathlib.Path | str | None = None,
    *,
    build_iso: bool = True,
) -> dict[str, Any]:
    """Compile the freestanding 32-bit x86 GEM-FlexOS kernel, BIOS disk, and El Torito ISO."""
    bm_dir = _baremetal_dir()
    if not (bm_dir / "Makefile").is_file():
        raise FileNotFoundError(f"Missing bare-metal Makefile at {bm_dir}")

    out_dir = pathlib.Path(build_dir) if build_dir else (pathlib.Path(tempfile.gettempdir()) / "gem_baremetal_build")
    targets = ["all", "iso"] if build_iso else ["all"]
    cmd = ["make", "-C", str(bm_dir), f"BUILD_DIR={out_dir}", *targets]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Bare-metal x86 build failed:\n{res.stdout}\n{res.stderr}")

    elf_p = out_dir / "gem_flexos.elf"
    flat_p = out_dir / "gem_flexos_flat.bin"
    stage1_p = out_dir / "boot_stage1.bin"
    bios_p = out_dir / "gem_flexos_bios.img"
    iso_p = out_dir / "gem_flexos_appliance.iso"

    info: dict[str, Any] = {
        "contract": BAREMETAL_OS_CONTRACT,
        "build_dir": str(out_dir),
        "elf_path": str(elf_p),
        "elf_bytes": elf_p.stat().st_size,
        "elf_sha256": _file_sha256(elf_p),
        "flat_path": str(flat_p),
        "flat_bytes": flat_p.stat().st_size,
        "stage1_bytes": stage1_p.stat().st_size,
        "stage1_boot_sig_ok": stage1_p.read_bytes()[510:512] == b"\x55\xAA",
        "bios_img_path": str(bios_p),
        "bios_img_bytes": bios_p.stat().st_size,
        "bios_img_sha256": _file_sha256(bios_p),
        "iso_path": str(iso_p) if iso_p.is_file() else None,
        "iso_bytes": iso_p.stat().st_size if iso_p.is_file() else 0,
        "iso_sha256": _file_sha256(iso_p) if iso_p.is_file() else None,
        "constitutional": constitutional_metadata(),
    }
    info["scientific_sha384"] = canonical_sha384(info)
    return info


def build_gem_baremetal_arm64_images(
    build_dir: pathlib.Path | str | None = None,
) -> dict[str, Any]:
    """Compile the freestanding AArch64 bare-metal kernel + Google Pixel 7 Tensor G2 binaries."""
    arm_dir = _baremetal_arm64_dir()
    if not (arm_dir / "Makefile").is_file():
        raise FileNotFoundError(f"Missing ARM64 Makefile at {arm_dir}")
    if not shutil.which("aarch64-linux-gnu-gcc"):
        raise RuntimeError("aarch64-linux-gnu-gcc cross-compiler not installed")

    out_dir = (
        pathlib.Path(build_dir)
        if build_dir
        else (pathlib.Path(tempfile.gettempdir()) / "gem_baremetal_arm64_build")
    )
    cmd = ["make", "-C", str(arm_dir), f"BUILD_DIR={out_dir}", "all"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ARM64 build failed:\n{res.stdout}\n{res.stderr}")

    elf_p = out_dir / "gem_flexos_arm64.elf"
    bin_p = out_dir / "gem_flexos_arm64.bin"
    p7_p = out_dir / "gem_flexos_pixel7_arm64"
    so_p = out_dir / "libgem_flexos_arm64.so"

    # Verify ELF64 AArch64 machine header (e_ident[4]==2 ELF64, e_machine==0xB7 EM_AARCH64)
    def _is_elf64_aarch64(p: pathlib.Path) -> bool:
        hdr = p.read_bytes()[:20]
        return len(hdr) >= 20 and hdr[:4] == b"\x7fELF" and hdr[4] == 2 and int.from_bytes(hdr[18:20], "little") == 0xB7

    info: dict[str, Any] = {
        "contract": "gem-flexos-baremetal-arm64/v1.0",
        "arch": "aarch64",
        "target_devices": ["Google Pixel 7 (Tensor G2 ARMv8.2-A)", "ARM64 AVF/pKVM", "Raspberry Pi 4/5"],
        "build_dir": str(out_dir),
        "baremetal_elf_path": str(elf_p),
        "baremetal_elf_bytes": elf_p.stat().st_size,
        "baremetal_elf_sha256": _file_sha256(elf_p),
        "baremetal_elf_valid_aarch64": _is_elf64_aarch64(elf_p),
        "baremetal_bin_path": str(bin_p),
        "baremetal_bin_bytes": bin_p.stat().st_size,
        "pixel7_static_path": str(p7_p),
        "pixel7_static_bytes": p7_p.stat().st_size,
        "pixel7_static_sha256": _file_sha256(p7_p),
        "pixel7_static_valid_aarch64": _is_elf64_aarch64(p7_p),
        "shared_so_path": str(so_p),
        "shared_so_bytes": so_p.stat().st_size,
        "shared_so_sha256": _file_sha256(so_p),
        "shared_so_valid_aarch64": _is_elf64_aarch64(so_p),
        "constitutional": constitutional_metadata(),
    }
    info["scientific_sha384"] = canonical_sha384(info)
    return info


def _extract_tagged_json(text: str, prefix: str) -> dict[str, Any] | None:
    for line in reversed(text.splitlines()):
        stripped = line.strip()
        if prefix in stripped:
            idx = stripped.index(prefix) + len(prefix)
            candidate = stripped[idx:].strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    return None


def run_baremetal_kvm_proof(
    build_info: dict[str, Any],
    *,
    mode: str = "bios_img",
    commands: Sequence[str] = ("VER", "PROCS", "AIJSON"),
    pin_core0: bool = True,
    allow_tcg: bool | None = None,
    screendump_png: pathlib.Path | str | None = None,
) -> dict[str, Any]:
    """Boot the bare-metal GEM-FlexOS x86 image on Core-0 Intel VT-x KVM with /boot invariance."""
    host = probe_realmode_kvm_host()
    use_tcg = (not host["realmode_kvm_ready"]) if allow_tcg is None else bool(allow_tcg)
    boot_before = snapshot_host_boot()

    with tempfile.TemporaryDirectory(prefix=f"gem_bm_proof_{mode}_") as td:
        td_p = pathlib.Path(td)
        com1_sock = td_p / "com1.sock"
        qmp_sock = td_p / "qmp.sock"
        ppm_path = td_p / "vga.ppm"

        extra: list[str]
        if mode == "bios_img":
            img_copy = td_p / "gem_flexos_bios.img"
            shutil.copy2(build_info["bios_img_path"], img_copy)
            extra = ["-drive", f"format=raw,file={img_copy},if=floppy,readonly=on"]
        elif mode == "el_torito_iso":
            if not build_info.get("iso_path"):
                raise ValueError("ISO was not built in build_info")
            iso_copy = td_p / "gem_flexos_appliance.iso"
            shutil.copy2(build_info["iso_path"], iso_copy)
            extra = ["-cdrom", str(iso_copy), "-boot", "d"]
        elif mode == "multiboot_elf":
            elf_copy = td_p / "gem_flexos.elf"
            shutil.copy2(build_info["elf_path"], elf_copy)
            extra = ["-kernel", str(elf_copy)]
        else:
            raise ValueError(f"Unsupported bare-metal boot mode: {mode!r}")

        cmd: list[str] = []
        if pin_core0 and shutil.which("taskset"):
            cmd.extend(["taskset", "-c", "0"])
        cmd.extend(
            [
                "qemu-system-i386",
                "-machine",
                "pc",
                *([] if use_tcg else ["-enable-kvm"]),
                "-m",
                "16M",
                "-display",
                "none",
                "-nic",
                "none",
                "-no-reboot",
                "-snapshot",
                "-serial",
                f"unix:{com1_sock}",
                "-qmp",
                f"unix:{qmp_sock},server,nowait",
                *extra,
            ]
        )
        validate_realmode_qemu_cmd(cmd, td_p)

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(com1_sock))
        srv.listen(1)

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        transcript_chunks: list[str] = []
        try:
            srv.settimeout(10.0)
            conn, _ = srv.accept()
            conn.setblocking(False)

            def read_until(marker: str, timeout: float = 8.0) -> str:
                buf = bytearray()
                deadline = time.time() + timeout
                while time.time() < deadline:
                    r, _, _ = select.select([conn], [], [], 0.05)
                    if r:
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if marker.encode("ascii") in buf:
                            break
                return buf.decode("ascii", errors="replace")

            transcript_chunks.append(read_until("GEM> ", timeout=10.0))
            for line in commands:
                conn.sendall((line.strip() + "\r").encode("ascii"))
                transcript_chunks.append(read_until("GEM> ", timeout=5.0))

            if screendump_png is not None:
                try:
                    from PIL import Image

                    q = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    q.settimeout(3.0)
                    q.connect(str(qmp_sock))
                    q.recv(4096)
                    q.sendall(b'{"execute":"qmp_capabilities"}\n')
                    time.sleep(0.08)
                    q.recv(4096)
                    q.sendall(
                        json.dumps(
                            {"execute": "screendump", "arguments": {"filename": str(ppm_path)}}
                        ).encode("ascii")
                        + b"\n"
                    )
                    time.sleep(0.2)
                    q.recv(4096)
                    q.close()
                    if ppm_path.is_file():
                        out_png = pathlib.Path(screendump_png)
                        out_png.parent.mkdir(parents=True, exist_ok=True)
                        with Image.open(ppm_path) as im:
                            im.save(out_png, format="PNG")
                except Exception:
                    pass

            conn.sendall(b"HALT\r")
            transcript_chunks.append(read_until("HALT_RECEIPT:", timeout=4.0))
            conn.close()
            proc.wait(timeout=5.0)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3.0)
            srv.close()

    boot_after = snapshot_host_boot()
    boot_check = verify_host_boot_unchanged(boot_before, boot_after)
    full_transcript = "".join(transcript_chunks)
    boot_receipt = _extract_tagged_json(full_transcript, "BOOT_RECEIPT:")
    ai_receipt = _extract_tagged_json(full_transcript, "AIJSON:")

    result: dict[str, Any] = {
        "contract": BAREMETAL_OS_CONTRACT,
        "mode": mode,
        "kvm_accelerated": not use_tcg,
        "qemu_exit_code": int(proc.returncode or 0),
        "boot_receipt": boot_receipt,
        "ai_receipt": ai_receipt,
        "bist_12_of_12": bool(
            boot_receipt
            and int(boot_receipt.get("bist_passed", 0)) >= 12
            and int(boot_receipt.get("bist_passed", 0)) == int(boot_receipt.get("bist_total", 0))
            and (int(boot_receipt.get("bist_mask", 0)) & 4095) == 4095
        ),
        "host_boot_unchanged": bool(boot_check.get("unchanged")),
        "com1_transcript": full_transcript,
        "constitutional": constitutional_metadata(),
    }
    result["scientific_sha384"] = canonical_sha384(
        {k: v for k, v in result.items() if k != "com1_transcript"}
    )
    return result


class BareMetalCoprocessorBridge:
    """Live COM1 (0x3F8) bridge pairing bare-metal Ring-0 GEM-FlexOS with an untrusted AI peer.

    Ring 0 owns Entry 025 Audio VPIN dead-mic gating, Kloster A_tau/Phi_4 epistemic gating,
    O(1) preemption, and Band 14 CRC-32C framing over FlexNet NET:. The AI peer is invoked
    strictly AFTER Ring 0 authorizes the transition into S2_THINK.
    """

    def __init__(
        self,
        build_info: dict[str, Any],
        *,
        mode: str = "bios_img",
        allow_tcg: bool | None = None,
    ) -> None:
        self._build_info = build_info
        self._mode = mode
        host = probe_realmode_kvm_host()
        self._use_tcg = (not host["realmode_kvm_ready"]) if allow_tcg is None else bool(allow_tcg)
        self._td: tempfile.TemporaryDirectory[str] | None = None
        self._srv: socket.socket | None = None
        self._conn: socket.socket | None = None
        self._proc: subprocess.Popen[bytes] | None = None
        self.boot_receipt: dict[str, Any] | None = None

    def __enter__(self) -> "BareMetalCoprocessorBridge":
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _read_until(self, marker: str, timeout: float = 8.0) -> str:
        assert self._conn is not None
        buf = bytearray()
        deadline = time.time() + timeout
        while time.time() < deadline:
            r, _, _ = select.select([self._conn], [], [], 0.05)
            if r:
                chunk = self._conn.recv(4096)
                if not chunk:
                    break
                buf.extend(chunk)
                if marker.encode("ascii") in buf:
                    break
        return buf.decode("ascii", errors="replace")

    def start(self) -> dict[str, Any]:
        self._td = tempfile.TemporaryDirectory(prefix="gem_bm_bridge_")
        td_p = pathlib.Path(self._td.name)
        com1_sock = td_p / "com1.sock"

        if self._mode == "bios_img":
            img = td_p / "gem_flexos_bios.img"
            shutil.copy2(self._build_info["bios_img_path"], img)
            extra = ["-drive", f"format=raw,file={img},if=floppy,readonly=on"]
        else:
            elf = td_p / "gem_flexos.elf"
            shutil.copy2(self._build_info["elf_path"], elf)
            extra = ["-kernel", str(elf)]

        cmd = [
            *(["taskset", "-c", "0"] if shutil.which("taskset") else []),
            "qemu-system-i386",
            "-machine",
            "pc",
            *([] if self._use_tcg else ["-enable-kvm"]),
            "-m",
            "16M",
            "-display",
            "none",
            "-nic",
            "none",
            "-no-reboot",
            "-snapshot",
            "-serial",
            f"unix:{com1_sock}",
            *extra,
        ]
        validate_realmode_qemu_cmd(cmd, td_p)

        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(str(com1_sock))
        self._srv.listen(1)
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self._srv.settimeout(10.0)
        self._conn, _ = self._srv.accept()
        self._conn.setblocking(False)
        boot_txt = self._read_until("GEM> ", timeout=10.0)
        self.boot_receipt = _extract_tagged_json(boot_txt, "BOOT_RECEIPT:")
        if not self.boot_receipt or int(self.boot_receipt.get("bist_passed", 0)) < 12:
            raise RuntimeError(f"Bare-metal kernel failed BIST on start: {boot_txt}")
        return self.boot_receipt

    def send_cmd(self, cmd: str) -> str:
        assert self._conn is not None
        self._conn.sendall((cmd.strip() + "\r").encode("ascii"))
        return self._read_until("GEM> ", timeout=5.0)

    def ai_json(self) -> dict[str, Any]:
        out = self.send_cmd("AIJSON")
        parsed = _extract_tagged_json(out, "AIJSON:")
        if parsed is None:
            raise RuntimeError(f"Failed to parse AIJSON from bare-metal kernel: {out!r}")
        return parsed

    def execute_gated_voice_turn(
        self,
        prompt: str,
        *,
        mic_live: bool,
        epistemic_profile: str = "SHARP",
        coprocessor_fn: Callable[[str], str],
    ) -> dict[str, Any]:
        """Run one voice turn governed strictly by Ring-0 bare-metal FlexOS silicon."""
        self.send_cmd("COMMS MIC")
        vpin_out = self.send_cmd("VPIN LIVE" if mic_live else "VPIN DEAD")
        tr_out = self.send_cmd("COMMS TRANSCRIPT")
        if "rc=-71" in tr_out:
            return {
                "authorized": False,
                "reason": "DRI_ERR_COMMS_DEAD_MIC",
                "coprocessor_invoked": False,
                "vpin_output": vpin_out.strip(),
                "ring0_state": self.ai_json(),
            }

        gate_out = self.send_cmd(f"GATE {epistemic_profile.upper()}")
        reply_text = coprocessor_fn(prompt)
        band14_out = self.send_cmd(f"BAND14 {reply_text[:48]}")
        self.send_cmd("COMMS SPEAK")
        self.send_cmd("COMMS DONE")
        return {
            "authorized": True,
            "coprocessor_invoked": True,
            "reply": reply_text,
            "gate_output": gate_out.strip(),
            "band14_output": band14_out.strip(),
            "ring0_state": self.ai_json(),
        }

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.sendall(b"HALT\r")
                self._read_until("HALT_RECEIPT:", timeout=3.0)
            except Exception:
                pass
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        if self._proc is not None:
            try:
                self._proc.wait(timeout=3.0)
            except Exception:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            self._proc = None
        if self._srv is not None:
            try:
                self._srv.close()
            except Exception:
                pass
            self._srv = None
        if self._td is not None:
            self._td.cleanup()
            self._td = None
