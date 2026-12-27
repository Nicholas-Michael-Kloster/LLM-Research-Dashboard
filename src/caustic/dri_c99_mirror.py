"""Zero-Heap C99 `dri_kernel.c` Live Lockstep Mirror (`ctypes` FFI).

Compiles `native/c99/dri_kernel.c` on demand into a cached shared library
(`libdri_kernel.so`, `-O2 -std=c99 -Wall -Wextra -Werror -shared -fPIC`) and
executes Chamber-I kernel mutations in live lockstep beside Python `RTMKernel`,
asserting `0` semantic divergences and exact ABI struct-size parity on every turn.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import hashlib
import os
import pathlib
import platform
import shutil
import subprocess
import tempfile
from typing import Any, Mapping, Sequence

C99_MIRROR_CONTRACT: str = "gem-dri-c99-lockstep/v1.1"

DRI_MAX_PROCS = 32
DRI_MAX_MX = 16
DRI_MAX_FLAGS = 32
DRI_MAX_LOCKS = 64
DRI_NAME_LEN = 16

DRI_OK = 0
DRI_ERR_PROTECTED_KEEP = -4
DRI_ERR_UNOWNED_MX = -5
DRI_ERR_LOCK_CONFLICT = -8

_ABI_SHIM_C = """
#include "dri_kernel.h"
#include <stddef.h>
#include <stdint.h>

size_t dri_abi_sizeof_kernel(void) { return sizeof(dri_kernel_t); }
size_t dri_abi_sizeof_fftv(void) { return sizeof(dri_fftv_t); }
size_t dri_abi_sizeof_fftv_out(void) { return sizeof(dri_fftv_out_t); }
size_t dri_abi_sizeof_tier_mux(void) { return sizeof(dri_tier_mux_t); }
size_t dri_abi_sizeof_tier_mux_out(void) { return sizeof(dri_tier_mux_out_t); }
size_t dri_abi_sizeof_busy_tree(void) { return sizeof(dri_busy_tree_t); }
size_t dri_abi_sizeof_busy_tree_out(void) { return sizeof(dri_busy_tree_out_t); }
size_t dri_abi_sizeof_draughts(void) { return sizeof(dri_draughts_alloc_t); }
int32_t dri_abi_has_hw_crc32c(void) { return dri_intel_has_hw_crc32c(); }
uint32_t dri_abi_lock_violations(const dri_kernel_t *k) { return k ? k->lock_violations : 0u; }
uint32_t dri_abi_tick(const dri_kernel_t *k) { return k ? k->tick : 0u; }
int32_t dri_abi_next_pid(const dri_kernel_t *k) { return k ? k->next_pid : -1; }
"""


class DriFftvStruct(ctypes.Structure):
    _fields_ = [
        ("lower_cut", ctypes.c_uint32),
        ("upper_cut", ctypes.c_uint32),
        ("period_rollover", ctypes.c_uint32),
        ("match_tolerance", ctypes.c_uint32),
        ("match_level", ctypes.c_uint32),
        ("veto_duration", ctypes.c_uint32),
        ("lea_grace", ctypes.c_uint32),
        ("run_mode", ctypes.c_uint8),
        ("hw_jumper_disable", ctypes.c_uint8),
        ("sw_disable", ctypes.c_uint8),
        ("has_last_tick", ctypes.c_uint8),
        ("has_prev_dt", ctypes.c_uint8),
        ("last_tick", ctypes.c_uint64),
        ("prev_dt", ctypes.c_uint64),
        ("match_count", ctypes.c_uint32),
        ("has_veto_asserted", ctypes.c_uint8),
        ("veto_asserted_tick", ctypes.c_uint64),
        ("veto_until_tick", ctypes.c_uint64),
        ("lea_active", ctypes.c_uint8),
        ("veto_activations", ctypes.c_uint32),
    ]


class DriFftvOutStruct(ctypes.Structure):
    _fields_ = [
        ("veto_active", ctypes.c_uint8),
        ("lea_active", ctypes.c_uint8),
        ("kill_loop", ctypes.c_uint8),
        ("rod_busy_out", ctypes.c_uint8),
        ("tim_ok", ctypes.c_uint8),
        ("disabled", ctypes.c_uint8),
        ("match_count", ctypes.c_uint32),
        ("veto_activations", ctypes.c_uint32),
    ]


class DriTierMuxStruct(ctypes.Structure):
    _fields_ = [
        ("active_tier", ctypes.c_uint8),
        ("pending_tier", ctypes.c_uint8),
        ("active_enable_mask", ctypes.c_uint8),
        ("cloud_enabled", ctypes.c_uint8),
        ("qwen4_enabled", ctypes.c_uint8),
        ("clk_switch_busy", ctypes.c_uint8),
        ("tim_ok", ctypes.c_uint8),
        ("holdoff_remaining", ctypes.c_uint8),
        ("stabilize_ticks", ctypes.c_uint8),
        ("drain_ticks", ctypes.c_uint8),
        ("missing_ticks", ctypes.c_uint32),
        ("failover_count", ctypes.c_uint32),
        ("overlap_glitches", ctypes.c_uint32),
    ]


class DriTierMuxOutStruct(ctypes.Structure):
    _fields_ = [
        ("active_tier", ctypes.c_uint8),
        ("active_enable_mask", ctypes.c_uint8),
        ("switched", ctypes.c_uint8),
        ("clk_switch_busy", ctypes.c_uint8),
        ("in_stabilize_phase", ctypes.c_uint8),
        ("in_drain_phase", ctypes.c_uint8),
        ("clock_fault", ctypes.c_uint8),
        ("tim_ok", ctypes.c_uint8),
        ("missing_ticks", ctypes.c_uint32),
        ("failover_count", ctypes.c_uint32),
        ("overlap_glitches", ctypes.c_uint32),
    ]


class DriBusyTreeStruct(ctypes.Structure):
    _fields_ = [
        ("busy_en3_mask", ctypes.c_uint16),
        ("live_reg", ctypes.c_uint16),
        ("latch_reg", ctypes.c_uint16),
        ("monitor_reg", ctypes.c_uint16),
        ("strict_mask_mode", ctypes.c_uint8),
        ("legacy_en_rod_busy", ctypes.c_uint8),
        ("legacy_en_ext_busy", ctypes.c_uint8),
        ("legacy_en_int_busy", ctypes.c_uint8),
        ("sarb_disable", ctypes.c_uint8),
        ("overall_deadtime_48b", ctypes.c_uint64),
        ("fftv_deadtime_48b", ctypes.c_uint64),
        ("veto_id_count", ctypes.c_uint32),
        ("legacy_override_warnings", ctypes.c_uint32),
    ]


class DriBusyTreeOutStruct(ctypes.Structure):
    _fields_ = [
        ("rod_busy_out", ctypes.c_uint8),
        ("legacy_or_override_warning", ctypes.c_uint8),
        ("masked_slots", ctypes.c_uint16),
        ("active_sources_10b", ctypes.c_uint16),
        ("overall_deadtime_48b", ctypes.c_uint64),
        ("fftv_deadtime_48b", ctypes.c_uint64),
    ]


class DriDraughtsAllocStruct(ctypes.Structure):
    _fields_ = [
        ("men_mask", ctypes.c_uint32),
        ("kings_mask", ctypes.c_uint32),
        ("host_reserve_mask", ctypes.c_uint32),
        ("expired_mask", ctypes.c_uint32),
        ("owner_id", ctypes.c_uint32 * 32),
        ("age_ticks", ctypes.c_uint16 * 32),
        ("moves_without_progress", ctypes.c_uint8),
        ("draw_lock_active", ctypes.c_uint8),
        ("reserved_pad", ctypes.c_uint16),
        ("huff_reclaims", ctypes.c_uint32),
        ("exchanges", ctypes.c_uint32),
        ("promotions", ctypes.c_uint32),
        ("parity_balanced_allocs", ctypes.c_uint32),
    ]


class DriPdStruct(ctypes.Structure):
    _fields_ = [
        ("pid", ctypes.c_int32),
        ("name", ctypes.c_char * DRI_NAME_LEN),
        ("priority", ctypes.c_uint8),
        ("state", ctypes.c_uint8),
        ("pf_sys", ctypes.c_uint8),
        ("pf_keep", ctypes.c_uint8),
        ("pf_resource", ctypes.c_uint8),
        ("pf_ctlc", ctypes.c_uint8),
        ("tkcnt", ctypes.c_uint8),
        ("wait_mx_idx", ctypes.c_int8),
        ("cpu_ticks", ctypes.c_uint32),
    ]


class DriMxStruct(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char * DRI_NAME_LEN),
        ("active", ctypes.c_uint8),
        ("owner_pid", ctypes.c_int32),
        ("waiters", ctypes.c_int32 * DRI_MAX_PROCS),
        ("waiter_count", ctypes.c_uint32),
        ("contentions", ctypes.c_uint32),
    ]


class DriFlagStruct(ctypes.Structure):
    _fields_ = [
        ("is_set", ctypes.c_uint8),
        ("flg_ignore", ctypes.c_uint8),
        ("waiter_pid", ctypes.c_int32),
        ("overruns", ctypes.c_uint32),
    ]


class DriReclockStruct(ctypes.Structure):
    _fields_ = [
        ("active", ctypes.c_uint8),
        ("pid", ctypes.c_int32),
        ("file_id", ctypes.c_uint32),
        ("start_rec", ctypes.c_uint32),
        ("end_rec", ctypes.c_uint32),
    ]


class DriKernelStruct(ctypes.Structure):
    _fields_ = [
        ("tick", ctypes.c_uint32),
        ("next_pid", ctypes.c_int32),
        ("running_pid", ctypes.c_int32),
        ("lock_stack", ctypes.c_int32 * 8),
        ("lock_depth", ctypes.c_uint32),
        ("lock_violations", ctypes.c_uint32),
        ("procs", DriPdStruct * DRI_MAX_PROCS),
        ("ready_list", ctypes.c_int32 * DRI_MAX_PROCS),
        ("ready_count", ctypes.c_uint32),
        ("mxs", DriMxStruct * DRI_MAX_MX),
        ("flags", DriFlagStruct * DRI_MAX_FLAGS),
        ("locks", DriReclockStruct * DRI_MAX_LOCKS),
    ]


def locate_dri_c99_dir() -> pathlib.Path | None:
    """Locate the directory containing `dri_kernel.c` and `dri_kernel.h`."""
    here = pathlib.Path(__file__).resolve()
    cands = [
        here.parents[2] / "native" / "c99",
        pathlib.Path.cwd() / "native" / "c99",
        here.parents[3] / "Zoe" / "edge_core" / "c",
    ]
    env_dir = os.environ.get("GEM_C99_DIR", "").strip()
    if env_dir:
        cands.insert(0, pathlib.Path(env_dir))
    for c in cands:
        if (c / "dri_kernel.c").is_file() and (c / "dri_kernel.h").is_file():
            return c
    return None


def _file_sha256(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def ensure_dri_shared_library(cache_dir: pathlib.Path | None = None) -> tuple[pathlib.Path | None, str]:
    """Compile or reuse cached `libdri_kernel.so` keyed by source SHA-256."""
    c99_dir = locate_dri_c99_dir()
    cc = shutil.which("gcc") or shutil.which("cc")
    if c99_dir is None or not cc:
        return None, "gcc or native/c99/dri_kernel.c not found"

    src_c = c99_dir / "dri_kernel.c"
    src_h = c99_dir / "dri_kernel.h"
    src_ops = c99_dir / "dri_intel_ops.h"
    isa_flags = (
        ["-msse4.2", "-mbmi", "-mbmi2", "-mpopcnt"]
        if platform.machine().lower() in ("x86_64", "amd64")
        else []
    )
    src_hash = hashlib.sha256(
        src_c.read_bytes()
        + src_h.read_bytes()
        + (src_ops.read_bytes() if src_ops.is_file() else b"")
        + _ABI_SHIM_C.encode("utf-8")
        + " ".join(isa_flags).encode("utf-8")
    ).hexdigest()[:16]

    out_dir = cache_dir or (pathlib.Path.home() / ".cache" / "gem-bicameral-os")
    out_dir.mkdir(parents=True, exist_ok=True)
    so_path = out_dir / f"libdri_kernel_{src_hash}.so"
    if so_path.is_file():
        return so_path, ""

    with tempfile.TemporaryDirectory(prefix="gem_dri_so_") as td:
        shim = pathlib.Path(td) / "dri_abi_shim.c"
        shim.write_text(_ABI_SHIM_C, encoding="utf-8")
        tmp_so = out_dir / f".libdri_kernel_{src_hash}_{os.getpid()}.so"
        cmd = [
            cc,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            *isa_flags,
            "-shared",
            "-fPIC",
            f"-I{c99_dir}",
            str(src_c),
            str(shim),
            "-o",
            str(tmp_so),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            tmp_so.unlink(missing_ok=True)
            return None, (res.stderr or res.stdout or "compile failed")[-400:]
        os.replace(tmp_so, so_path)
    return so_path, ""


def _bind_lib(so_path: pathlib.Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(so_path))
    k_ptr = ctypes.POINTER(DriKernelStruct)

    lib.dri_abi_sizeof_kernel.argtypes = []
    lib.dri_abi_sizeof_kernel.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_fftv.argtypes = []
    lib.dri_abi_sizeof_fftv.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_fftv_out.argtypes = []
    lib.dri_abi_sizeof_fftv_out.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_tier_mux.argtypes = []
    lib.dri_abi_sizeof_tier_mux.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_tier_mux_out.argtypes = []
    lib.dri_abi_sizeof_tier_mux_out.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_busy_tree.argtypes = []
    lib.dri_abi_sizeof_busy_tree.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_busy_tree_out.argtypes = []
    lib.dri_abi_sizeof_busy_tree_out.restype = ctypes.c_size_t
    lib.dri_abi_sizeof_draughts.argtypes = []
    lib.dri_abi_sizeof_draughts.restype = ctypes.c_size_t
    lib.dri_abi_has_hw_crc32c.argtypes = []
    lib.dri_abi_has_hw_crc32c.restype = ctypes.c_int32
    lib.dri_abi_lock_violations.argtypes = [k_ptr]
    lib.dri_abi_lock_violations.restype = ctypes.c_uint32
    lib.dri_abi_tick.argtypes = [k_ptr]
    lib.dri_abi_tick.restype = ctypes.c_uint32
    lib.dri_abi_next_pid.argtypes = [k_ptr]
    lib.dri_abi_next_pid.restype = ctypes.c_int32

    lib.dri_kernel_init.argtypes = [k_ptr]
    lib.dri_kernel_init.restype = None
    lib.dri_spawn_process.argtypes = [k_ptr, ctypes.c_char_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
    lib.dri_spawn_process.restype = ctypes.c_int32
    lib.dri_create_mx.argtypes = [k_ptr, ctypes.c_char_p]
    lib.dri_create_mx.restype = ctypes.c_int32
    lib.dri_acquire_mx.argtypes = [k_ptr, ctypes.c_int32, ctypes.c_int32]
    lib.dri_acquire_mx.restype = ctypes.c_int32
    lib.dri_release_mx.argtypes = [k_ptr, ctypes.c_int32, ctypes.c_int32]
    lib.dri_release_mx.restype = ctypes.c_int32
    lib.dri_abort_process.argtypes = [k_ptr, ctypes.c_int32, ctypes.c_uint8]
    lib.dri_abort_process.restype = ctypes.c_int32
    lib.dri_lock_records.argtypes = [k_ptr, ctypes.c_uint32, ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32]
    lib.dri_lock_records.restype = ctypes.c_int32
    lib.dri_unlock_records.argtypes = [k_ptr, ctypes.c_uint32, ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32]
    lib.dri_unlock_records.restype = ctypes.c_int32
    lib.dri_detect_mx_cycle.argtypes = [k_ptr]
    lib.dri_detect_mx_cycle.restype = ctypes.c_int32
    lib.dri_step_tick.argtypes = [k_ptr]
    lib.dri_step_tick.restype = ctypes.c_int32

    # Pillars 2-5 CERN hardware interlock & Intel silicon bindings
    lib.dri_fftv_init.argtypes = [ctypes.POINTER(DriFftvStruct), ctypes.c_uint32, ctypes.c_uint8]
    lib.dri_fftv_init.restype = None
    lib.dri_fftv_observe.argtypes = [ctypes.POINTER(DriFftvStruct), ctypes.c_uint64, ctypes.POINTER(DriFftvOutStruct)]
    lib.dri_fftv_observe.restype = ctypes.c_int32
    lib.dri_fftv_clear_lea.argtypes = [ctypes.POINTER(DriFftvStruct), ctypes.c_uint64]
    lib.dri_fftv_clear_lea.restype = ctypes.c_int32

    lib.dri_tier_mux_init.argtypes = [ctypes.POINTER(DriTierMuxStruct), ctypes.c_uint8, ctypes.c_uint8]
    lib.dri_tier_mux_init.restype = None
    lib.dri_tier_mux_step.argtypes = [
        ctypes.POINTER(DriTierMuxStruct),
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.POINTER(DriTierMuxOutStruct),
    ]
    lib.dri_tier_mux_step.restype = ctypes.c_int32

    lib.dri_busy_tree_init.argtypes = [ctypes.POINTER(DriBusyTreeStruct), ctypes.c_uint16, ctypes.c_uint8]
    lib.dri_busy_tree_init.restype = None
    lib.dri_busy_tree_eval.argtypes = [
        ctypes.POINTER(DriBusyTreeStruct),
        ctypes.c_uint16,
        ctypes.c_uint16,
        ctypes.c_uint32,
        ctypes.POINTER(DriBusyTreeOutStruct),
    ]
    lib.dri_busy_tree_eval.restype = ctypes.c_int32

    lib.dri_fast_cmd_clash_check.argtypes = [
        ctypes.c_uint8,
        ctypes.c_uint8,
        ctypes.POINTER(ctypes.c_uint8),
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.dri_fast_cmd_clash_check.restype = ctypes.c_int32

    lib.dri_api_crc32c_hw.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32]
    lib.dri_api_crc32c_hw.restype = ctypes.c_uint32
    lib.dri_api_tmr_vote_u32.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.dri_api_tmr_vote_u32.restype = ctypes.c_uint32

    # Pillar 7: Draughts 32-square bitboard silicon allocator bindings
    d_ptr = ctypes.POINTER(DriDraughtsAllocStruct)
    lib.dri_draughts_init.argtypes = [d_ptr, ctypes.c_uint32]
    lib.dri_draughts_init.restype = None
    lib.dri_draughts_parity_delta.argtypes = [d_ptr]
    lib.dri_draughts_parity_delta.restype = ctypes.c_int32
    lib.dri_draughts_diagonal_neighbors.argtypes = [ctypes.c_uint32, ctypes.c_uint8]
    lib.dri_draughts_diagonal_neighbors.restype = ctypes.c_uint32
    lib.dri_draughts_alloc_slab.argtypes = [d_ptr, ctypes.c_uint32, ctypes.c_uint8, ctypes.c_uint8]
    lib.dri_draughts_alloc_slab.restype = ctypes.c_int32
    lib.dri_draughts_free_slab.argtypes = [d_ptr, ctypes.c_uint32]
    lib.dri_draughts_free_slab.restype = ctypes.c_int32
    lib.dri_draughts_promote_king.argtypes = [d_ptr, ctypes.c_uint32]
    lib.dri_draughts_promote_king.restype = ctypes.c_int32
    lib.dri_draughts_touch.argtypes = [d_ptr, ctypes.c_uint32, ctypes.c_uint8]
    lib.dri_draughts_touch.restype = ctypes.c_int32
    lib.dri_draughts_mark_expired.argtypes = [d_ptr, ctypes.c_uint32]
    lib.dri_draughts_mark_expired.restype = ctypes.c_int32
    lib.dri_draughts_step_age.argtypes = [d_ptr, ctypes.c_uint16]
    lib.dri_draughts_step_age.restype = None
    lib.dri_draughts_huff_reclaim.argtypes = [d_ptr]
    lib.dri_draughts_huff_reclaim.restype = ctypes.c_int32
    lib.dri_draughts_exchange.argtypes = [d_ptr, ctypes.c_uint32, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint32)]
    lib.dri_draughts_exchange.restype = ctypes.c_int32
    lib.dri_draughts_reset_draw_lock.argtypes = [d_ptr]
    lib.dri_draughts_reset_draw_lock.restype = None
    return lib


class DriC99LockstepMirror:
    """Zero-heap C99 `dri_kernel_t` instance kept in live lockstep with Python `RTMKernel`."""

    def __init__(self, *, cache_dir: pathlib.Path | None = None) -> None:
        self.active: bool = False
        self.error: str = ""
        self.so_path: pathlib.Path | None = None
        self.shared_lib_sha256: str = ""
        self.cumulative_divergences: int = 0
        self.mirrored_ops: int = 0
        self._lib: ctypes.CDLL | None = None
        self._state = DriKernelStruct()
        self._mx_indices: dict[str, int] = {}
        self._file_ids: dict[str, int] = {}
        self._next_file_id: int = 1

        so_path, err = ensure_dri_shared_library(cache_dir=cache_dir)
        if so_path is None:
            self.error = err
            return

        lib = _bind_lib(so_path)
        size_checks = (
            ("dri_kernel_t", int(lib.dri_abi_sizeof_kernel()), ctypes.sizeof(DriKernelStruct)),
            ("dri_fftv_t", int(lib.dri_abi_sizeof_fftv()), ctypes.sizeof(DriFftvStruct)),
            ("dri_fftv_out_t", int(lib.dri_abi_sizeof_fftv_out()), ctypes.sizeof(DriFftvOutStruct)),
            ("dri_tier_mux_t", int(lib.dri_abi_sizeof_tier_mux()), ctypes.sizeof(DriTierMuxStruct)),
            ("dri_tier_mux_out_t", int(lib.dri_abi_sizeof_tier_mux_out()), ctypes.sizeof(DriTierMuxOutStruct)),
            ("dri_busy_tree_t", int(lib.dri_abi_sizeof_busy_tree()), ctypes.sizeof(DriBusyTreeStruct)),
            ("dri_busy_tree_out_t", int(lib.dri_abi_sizeof_busy_tree_out()), ctypes.sizeof(DriBusyTreeOutStruct)),
            ("dri_draughts_alloc_t", int(lib.dri_abi_sizeof_draughts()), ctypes.sizeof(DriDraughtsAllocStruct)),
        )
        for nm, c_sz, py_sz in size_checks:
            if c_sz != py_sz:
                self.error = f"ABI_SIZE_MISMATCH:{nm}: C={c_sz} vs Python={py_sz}"
                return

        self._lib = lib
        self.so_path = so_path
        self.shared_lib_sha256 = _file_sha256(so_path)
        self.hw_crc32c_enabled: bool = bool(int(lib.dri_abi_has_hw_crc32c()))
        self.active = True
        self.reset_bootstrap()

    def reset_bootstrap(self) -> None:
        """Mirror `RTMKernel._bootstrap_system_primitives()` identically in C99 memory."""
        if not self.active or self._lib is None:
            return
        self._mx_indices.clear()
        self._file_ids.clear()
        self._next_file_id = 1
        kp = ctypes.byref(self._state)
        self._lib.dri_kernel_init(kp)
        for mx_name in ("MX_OLLAMA_NP1", "MX_DISK", "MX_LOAD", "MX_CLI", "MX_GGUF_WRITE"):
            idx = int(self._lib.dri_create_mx(kp, mx_name.encode("ascii")[: DRI_NAME_LEN - 1]))
            if idx >= 0:
                self._mx_indices[mx_name] = idx
        # Mirror RTMKernel._bootstrap_system_primitives() PIDs 1..5 with pf_sys=1, pf_keep=1
        self._lib.dri_spawn_process(kp, b"VOUT0", 30, 1, 1)
        self._lib.dri_spawn_process(kp, b"PIN", 64, 1, 1)
        self._lib.dri_spawn_process(kp, b"CLOCK", 16, 1, 1)
        self._lib.dri_spawn_process(kp, b"TMP0", 198, 1, 1)
        self._lib.dri_spawn_process(kp, b"IDLE", 255, 1, 1)

    def _file_id_for(self, path: str) -> int:
        key = str(path or "A:DEFAULT").upper()
        if key not in self._file_ids:
            self._file_ids[key] = self._next_file_id
            self._next_file_id += 1
        return self._file_ids[key]

    def _ensure_mx(self, name: str) -> int:
        key = str(name or "").strip()
        if key in self._mx_indices:
            return self._mx_indices[key]
        if self._lib is None:
            return -1
        idx = int(self._lib.dri_create_mx(ctypes.byref(self._state), key.encode("ascii", errors="replace")[: DRI_NAME_LEN - 1]))
        if idx >= 0:
            self._mx_indices[key] = idx
        return idx

    def status(self) -> dict[str, Any]:
        if not self.active or self._lib is None:
            return {
                "contract": C99_MIRROR_CONTRACT,
                "c99_active": False,
                "error": self.error,
                "cumulative_divergences": self.cumulative_divergences,
                "mirrored_ops": self.mirrored_ops,
            }
        kp = ctypes.byref(self._state)
        return {
            "contract": C99_MIRROR_CONTRACT,
            "c99_active": True,
            "abi_sizeof_bytes": ctypes.sizeof(DriKernelStruct),
            "shared_lib_sha256": self.shared_lib_sha256,
            "c99_tick": int(self._lib.dri_abi_tick(kp)),
            "c99_next_pid": int(self._lib.dri_abi_next_pid(kp)),
            "c99_mx_cycle": bool(self._lib.dri_detect_mx_cycle(kp)),
            "c99_lock_violations": int(self._lib.dri_abi_lock_violations(kp)),
            "mirrored_ops": self.mirrored_ops,
            "cumulative_divergences": self.cumulative_divergences,
            "hw_crc32c_enabled": getattr(self, "hw_crc32c_enabled", False),
        }

    def crc32c_hw(self, payload: bytes, init: int = 0) -> int:
        """Compute Intel SSE4.2 hardware Castagnoli CRC-32C via C99 FFI."""
        if not self.active or self._lib is None:
            from .cern_interlock import crc32c_castagnoli
            return crc32c_castagnoli(payload, init)
        buf = bytes(payload)
        return int(self._lib.dri_api_crc32c_hw(buf, len(buf), int(init) & 0xFFFFFFFF))

    def tmr_vote_u32(self, a: int, b: int, c: int) -> tuple[int, int]:
        """Execute branchless C99 4-op TMR majority vote returning (majority, seu_mask)."""
        if not self.active or self._lib is None:
            maj = (a & b) | (b & c) | (a & c)
            seu = (a ^ b) | (b ^ c)
            return maj & 0xFFFFFFFF, seu & 0xFFFFFFFF
        seu = ctypes.c_uint32(0)
        maj = int(self._lib.dri_api_tmr_vote_u32(a & 0xFFFFFFFF, b & 0xFFFFFFFF, c & 0xFFFFFFFF, ctypes.byref(seu)))
        return maj, int(seu.value)

    def verify_fftv_lockstep(
        self,
        ticks: Sequence[int],
        *,
        match_level: int = 4,
        run_mode: bool = True,
    ) -> dict[str, Any]:
        """Run C99 `dri_fftv_observe` beside Python `ResonantTriggerVeto` asserting 0 divergences."""
        from .cern_interlock import ResonantTriggerVeto

        py_fftv = ResonantTriggerVeto(match_level=match_level, run_mode=run_mode)
        if not self.active or self._lib is None:
            return {"c99_active": False, "divergences": 0, "ticks_checked": 0}
        c_fftv = DriFftvStruct()
        c_out = DriFftvOutStruct()
        self._lib.dri_fftv_init(ctypes.byref(c_fftv), int(match_level), 1 if run_mode else 0)

        divergences = 0
        last_py: dict[str, Any] = {}
        for t in ticks:
            py_res = py_fftv.observe_trigger(int(t))
            rc = int(self._lib.dri_fftv_observe(ctypes.byref(c_fftv), int(t), ctypes.byref(c_out)))
            last_py = py_res
            if rc != 0 or (
                bool(py_res.get("veto_active")) != bool(c_out.veto_active)
                or bool(py_res.get("lea_active")) != bool(c_out.lea_active)
                or bool(py_res.get("blocked")) != bool(c_out.kill_loop)
                or bool(py_res.get("assert_rod_busy_out")) != bool(c_out.rod_busy_out)
                or int(py_res.get("match_count", 0)) != int(c_out.match_count)
            ):
                divergences += 1
        return {
            "c99_active": True,
            "ticks_checked": len(ticks),
            "divergences": divergences,
            "final_veto_active": bool(c_out.veto_active),
            "final_lea_active": bool(c_out.lea_active),
            "final_rod_busy_out": bool(c_out.rod_busy_out),
            "final_python": last_py,
        }

    def verify_tier_mux_lockstep(
        self,
        steps: Sequence[tuple[bool, bool, bool]],
        *,
        cloud_enabled: bool = True,
        qwen4_enabled: bool = True,
    ) -> dict[str, Any]:
        """Run C99 `dri_tier_mux_step` beside Python `ClockFailoverFSM(enable_two_phase_holdoff=True)`."""
        from .cern_interlock import ClockFailoverFSM

        py_mux = ClockFailoverFSM(enable_two_phase_holdoff=True, stabilize_ticks=1, drain_ticks=7)
        py_mux.ttc_enabled = bool(cloud_enabled)
        py_mux.ext_enabled = bool(qwen4_enabled)
        if not self.active or self._lib is None:
            return {"c99_active": False, "divergences": 0, "steps_checked": 0}
        c_mux = DriTierMuxStruct()
        c_out = DriTierMuxOutStruct()
        self._lib.dri_tier_mux_init(ctypes.byref(c_mux), 1 if cloud_enabled else 0, 1 if qwen4_enabled else 0)

        tier_to_clk = {0: "INTCLK", 1: "EXTCLK", 2: "TTCCLK"}
        divergences = 0
        for cloud_ok, qwen4_ok, rail_ok in steps:
            py_res = py_mux.step(
                ttc_clk_on=cloud_ok,
                ttc_ready=cloud_ok,
                qpll_locked=cloud_ok,
                ext_clk_on=qwen4_ok,
                power_rail_ok=rail_ok,
            )
            rc = int(
                self._lib.dri_tier_mux_step(
                    ctypes.byref(c_mux),
                    1 if cloud_ok else 0,
                    1 if qwen4_ok else 0,
                    1 if rail_ok else 0,
                    ctypes.byref(c_out),
                )
            )
            if rc != 0 or (
                py_res["active_clock"] != tier_to_clk.get(int(c_out.active_tier))
                or int(py_res["active_enable_mask"]) != int(c_out.active_enable_mask)
                or bool(py_res["clk_switch_busy"]) != bool(c_out.clk_switch_busy)
                or bool(py_res["tim_ok"]) != bool(c_out.tim_ok)
                or int(c_out.overlap_glitches) != 0
            ):
                divergences += 1
        return {
            "c99_active": True,
            "steps_checked": len(steps),
            "divergences": divergences,
            "overlap_glitches": int(c_out.overlap_glitches),
            "final_tier": tier_to_clk.get(int(c_out.active_tier)),
        }

    def verify_busy_tree_lockstep(
        self,
        samples: Sequence[tuple[int, int, int]],
        *,
        busy_en3_mask: int = 0x00FF,
        strict_mask_mode: bool = True,
        legacy_en_rod_busy: bool = False,
        sarb_disable: bool = False,
    ) -> dict[str, Any]:
        """Run C99 `dri_busy_tree_eval` beside Python `BusyAggregator` asserting 0 divergences."""
        from .cern_interlock import BusyAggregator

        py_bt = BusyAggregator(rb_mask=busy_en3_mask, strict_mask_mode=strict_mask_mode)
        py_bt.legacy_en_rod_busy = legacy_en_rod_busy
        py_bt.sarb_disable = sarb_disable
        if not self.active or self._lib is None:
            return {"c99_active": False, "divergences": 0, "samples_checked": 0}
        c_bt = DriBusyTreeStruct()
        c_out = DriBusyTreeOutStruct()
        self._lib.dri_busy_tree_init(ctypes.byref(c_bt), int(busy_en3_mask) & 0xFFFF, 1 if strict_mask_mode else 0)
        c_bt.legacy_en_rod_busy = 1 if legacy_en_rod_busy else 0
        c_bt.sarb_disable = 1 if sarb_disable else 0

        divergences = 0
        for slot_bits, aux_10b, dt in samples:
            py_res = py_bt.sample_slots(slot_bits, aux_sources_10b=aux_10b, ticks=dt)
            rc = int(
                self._lib.dri_busy_tree_eval(
                    ctypes.byref(c_bt),
                    int(slot_bits) & 0xFFFF,
                    int(aux_10b) & 0x03FF,
                    max(1, int(dt)),
                    ctypes.byref(c_out),
                )
            )
            if rc != 0 or (
                bool(py_res["rod_busy_out"]) != bool(c_out.rod_busy_out)
                or bool(py_res["legacy_or_override_warning"]) != bool(c_out.legacy_or_override_warning)
                or int(py_res["active_sources_10b"]) != int(c_out.active_sources_10b)
                or int(py_res["overall_deadtime_48b"]) != int(c_out.overall_deadtime_48b)
                or int(py_res["fftv_deadtime_48b"]) != int(c_out.fftv_deadtime_48b)
            ):
                divergences += 1
        return {
            "c99_active": True,
            "samples_checked": len(samples),
            "divergences": divergences,
            "final_deadtime_48b": int(c_out.overall_deadtime_48b),
        }

    def verify_draughts_lockstep(
        self,
        ops: Sequence[tuple[Any, ...]],
        *,
        host_reserve_mask: int = 0,
    ) -> dict[str, Any]:
        """Run C99 `dri_draughts_*` beside Python `DraughtsBitboardAllocator` asserting 0 divergences."""
        from .draughts_allocator import DraughtsBitboardAllocator

        py_a = DraughtsBitboardAllocator(host_reserve_mask=host_reserve_mask)
        if not self.active or self._lib is None:
            return {"c99_active": False, "divergences": 0, "ops_checked": 0}

        c_a = DriDraughtsAllocStruct()
        ap = ctypes.byref(c_a)
        self._lib.dri_draughts_init(ap, int(host_reserve_mask) & 0xFFFFFFFF)

        divergences = 0
        for op in ops:
            kind = str(op[0])
            py_rc: int = 0
            c_rc: int = 0
            py_ev = 0
            c_ev = 0
            if kind == "alloc":
                oid, wk, quar = int(op[1]), bool(op[2]), bool(op[3])
                py_rc = py_a.alloc_slab(oid, want_king=wk, quarantine=quar)
                c_rc = int(self._lib.dri_draughts_alloc_slab(ap, oid & 0xFFFFFFFF, 1 if wk else 0, 1 if quar else 0))
            elif kind == "free":
                sq = int(op[1])
                py_rc = py_a.free_slab(sq)
                c_rc = int(self._lib.dri_draughts_free_slab(ap, sq & 0xFFFFFFFF))
            elif kind == "promote":
                sq = int(op[1])
                py_rc = py_a.promote_king(sq)
                c_rc = int(self._lib.dri_draughts_promote_king(ap, sq & 0xFFFFFFFF))
            elif kind == "touch":
                sq, prog = int(op[1]), bool(op[2])
                py_rc = py_a.touch(sq, made_progress=prog)
                c_rc = int(self._lib.dri_draughts_touch(ap, sq & 0xFFFFFFFF, 1 if prog else 0))
            elif kind == "expire":
                sq = int(op[1])
                py_rc = py_a.mark_expired(sq)
                c_rc = int(self._lib.dri_draughts_mark_expired(ap, sq & 0xFFFFFFFF))
            elif kind == "age":
                thresh = int(op[1])
                py_a.step_age(expired_threshold=thresh)
                self._lib.dri_draughts_step_age(ap, thresh & 0xFFFF)
            elif kind == "huff":
                py_rc = py_a.huff_reclaim()
                c_rc = int(self._lib.dri_draughts_huff_reclaim(ap))
            elif kind == "exchange":
                oid, wk = int(op[1]), bool(op[2])
                py_rc, py_ev = py_a.exchange(oid, want_king=wk)
                ev_out = ctypes.c_uint32(0)
                c_rc = int(self._lib.dri_draughts_exchange(ap, oid & 0xFFFFFFFF, 1 if wk else 0, ctypes.byref(ev_out)))
                c_ev = int(ev_out.value)
            elif kind == "reset_draw":
                py_a.reset_draw_lock()
                self._lib.dri_draughts_reset_draw_lock(ap)
            else:
                continue

            c_delta = int(self._lib.dri_draughts_parity_delta(ap))
            if (
                py_rc != c_rc
                or py_ev != c_ev
                or py_a.men_mask != int(c_a.men_mask)
                or py_a.kings_mask != int(c_a.kings_mask)
                or py_a.expired_mask != int(c_a.expired_mask)
                or py_a.parity_delta() != c_delta
                or py_a.huff_reclaims != int(c_a.huff_reclaims)
                or py_a.exchanges != int(c_a.exchanges)
                or py_a.promotions != int(c_a.promotions)
                or py_a.moves_without_progress != int(c_a.moves_without_progress)
                or py_a.draw_lock_active != int(c_a.draw_lock_active)
            ):
                divergences += 1

        return {
            "c99_active": True,
            "ops_checked": len(ops),
            "divergences": divergences,
            "final_men_mask": int(c_a.men_mask),
            "final_kings_mask": int(c_a.kings_mask),
            "final_parity_delta": int(self._lib.dri_draughts_parity_delta(ap)),
            "final_huff_reclaims": int(c_a.huff_reclaims),
            "final_exchanges": int(c_a.exchanges),
            "final_draw_lock_active": bool(c_a.draw_lock_active),
        }

    def execute_lockstep(
        self,
        proposal: Mapping[str, Any],
        python_result: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Replay a verified syscall in zero-heap C99 and assert 0 divergence against Python."""
        if not self.active or self._lib is None:
            return {
                "contract": C99_MIRROR_CONTRACT,
                "c99_active": False,
                "error": self.error,
                "diverged": False,
                "cumulative_divergences": self.cumulative_divergences,
            }

        svc = str(proposal.get("svc") or "").upper()
        args = dict(proposal.get("args") or {})
        kp = ctypes.byref(self._state)
        py_ok = bool(python_result.get("ok", True))

        c99_supported = True
        c99_rc = 0
        c99_ok = True

        if svc == "RTM_SPAWN":
            nm = str(args.get("name", "WORKER")).encode("ascii", errors="replace")[: DRI_NAME_LEN - 1]
            prio = max(0, min(255, int(args.get("priority", 200))))
            c99_rc = int(self._lib.dri_spawn_process(kp, nm, prio, 0, 0))
            c99_ok = c99_rc > 0
            if c99_ok and "pid" in python_result and int(python_result["pid"]) != c99_rc:
                c99_ok = False
        elif svc == "RTM_ABORT":
            pid = int(args.get("pid", -1))
            force = 1 if bool(args.get("force", False)) else 0
            c99_rc = int(self._lib.dri_abort_process(kp, pid, force))
            c99_ok = c99_rc >= 0
        elif svc == "MX_ACQUIRE":
            mx_idx = self._ensure_mx(str(args.get("mx", "")))
            pid = int(args.get("pid", -1))
            c99_rc = int(self._lib.dri_acquire_mx(kp, mx_idx, pid))
            c99_ok = c99_rc >= 0
        elif svc == "MX_RELEASE":
            mx_idx = self._mx_indices.get(str(args.get("mx", "")), -1)
            pid = int(args.get("pid", -1))
            c99_rc = int(self._lib.dri_release_mx(kp, mx_idx, pid))
            c99_ok = c99_rc >= 0
        elif svc == "BDOS_LOCK_REC":
            fid = self._file_id_for(str(args.get("path", "A:DEFAULT")))
            c99_rc = int(
                self._lib.dri_lock_records(
                    kp, fid, int(args.get("pid", -1)), int(args.get("start", 0)), int(args.get("end", 0))
                )
            )
            c99_ok = c99_rc == DRI_OK
        elif svc == "BDOS_UNLOCK_REC":
            fid = self._file_id_for(str(args.get("path", "A:DEFAULT")))
            c99_rc = int(
                self._lib.dri_unlock_records(
                    kp, fid, int(args.get("pid", -1)), int(args.get("start", 0)), int(args.get("end", 0))
                )
            )
            c99_ok = c99_rc == DRI_OK
        elif svc in ("SYSTAT_READ", "ABSTAIN", "GATHER_MORE"):
            c99_rc = DRI_OK
            c99_ok = True
        else:
            # High-level VC/AES/SUBMIT/SPOOL calls have no direct C99 table yet; keep state synced cleanly
            c99_supported = False
            c99_rc = DRI_OK
            c99_ok = py_ok

        diverged = bool(c99_supported and (py_ok != c99_ok))
        if diverged:
            self.cumulative_divergences += 1
        self.mirrored_ops += 1

        return {
            "contract": C99_MIRROR_CONTRACT,
            "c99_active": True,
            "c99_mirrored": c99_supported,
            "svc": svc,
            "c99_rc": c99_rc,
            "python_ok": py_ok,
            "c99_ok": c99_ok,
            "c99_mx_cycle": bool(self._lib.dri_detect_mx_cycle(kp)),
            "c99_lock_violations": int(self._lib.dri_abi_lock_violations(kp)),
            "diverged": diverged,
            "mirrored_ops": self.mirrored_ops,
            "cumulative_divergences": self.cumulative_divergences,
            "shared_lib_sha256": self.shared_lib_sha256[:16],
        }

    def verify_flexos_net_v86_lockstep(
        self,
        *,
        ops: int = 1000,
        seed: int = 20261227,
    ) -> dict[str, Any]:
        """Run C99 `dri_flexos_net_v86.c` lockstep against `FlexOSNetV86Engine`."""
        from .flexos_pillars_11_12 import verify_flexos_net_v86_c99_lockstep

        return verify_flexos_net_v86_c99_lockstep(ops=ops, seed=seed)
