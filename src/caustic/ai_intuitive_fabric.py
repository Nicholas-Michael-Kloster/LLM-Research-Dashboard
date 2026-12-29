"""AI-Intuitive Silicon Fabric & C99 Pillar 17 Lockstep Bridge (Nuclide Research ||| GEM Core-47 AI).

Provides zero-divergence ctypes bindings to freestanding C99 `libdri_ai_intuitive.so`
(ABI v2.0.0), a typed 0-token AI Semantic Object Bus (`star://<port>/<class>/<id>`),
and the Bicameral System-1 / System-2 Intuition Router (1-cycle PQ/LSH CAM + Q15
Kloster A_tau(p) / Phi_4(p) / Layer-Cake K_band(p) / Capped-Tsallis p*(x) +
hardware 2-bit provenance taint + monotone RWEDMask + eFUSE FFTV loop veto).

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import pathlib
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata

AI_INTUITIVE_CONTRACT: str = "gem-core47-ai-fabric/v2.0"

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
C99_DIR = REPO_ROOT / "native" / "c99"
DEFAULT_AI_SO = C99_DIR / "libdri_ai_intuitive.so"

# Mirror exact ABI v2.0.0 constants from dri_abi.yaml
DRI_OK = 0
DRI_ERR_AI_TAINT_VIOLATION = -76
DRI_ERR_AI_CAP_DENIED = -77
DRI_ERR_AI_CAP_ESCALATION = -78
DRI_ERR_AI_EPOCH_STALE = -79
DRI_ERR_AI_DMA_OOB = -80
DRI_ERR_AI_LOOP_VETOED = -81
DRI_ERR_AI_CAM_FULL = -82
DRI_ERR_AI_KV_THRASH_LOCK = -83
DRI_ERR_AI_ABSTAIN_WIDEN = -84
DRI_ERR_STAR_PORT_FULL = -85
DRI_ERR_STAR_QUARANTINED = -86
DRI_ERR_STAR_ATTEST_FAIL = -87
DRI_ERR_STAR_POLICY_FORBIDDEN = -88

DRI_AI_CAP_READ = 0x01
DRI_AI_CAP_WRITE = 0x02
DRI_AI_CAP_EXEC = 0x04
DRI_AI_CAP_DELETE = 0x08
DRI_AI_CAP_NET = 0x10
DRI_AI_CAP_DMA = 0x20
DRI_AI_CAP_ALL = 0x3F

DRI_TAINT_SYS_TRUSTED = 0
DRI_TAINT_USER_TRUSTED = 1
DRI_TAINT_WEB_UNTRUSTED = 2
DRI_TAINT_TOOL_UNTRUSTED = 3

DRI_LEAF_COMPUTE_PEER = 0
DRI_LEAF_STORAGE_VAULT = 1
DRI_LEAF_AUDIO_SENSOR = 2
DRI_LEAF_VISION_SENSOR = 3
DRI_LEAF_DISPLAY_GLASS = 4
DRI_LEAF_HID_TRUSTED = 5
DRI_LEAF_NETWORK_CLOUD = 6

DRI_AI_ROUTE_NAMES = {
    0: "R3_FAST_COMMIT",
    1: "L1_DELIBERATE",
    2: "ABSTAIN_WIDEN",
    3: "FFTV_PREEMPT",
}
DRI_TAINT_NAMES = {
    0: "SYS_TRUSTED",
    1: "USER_TRUSTED",
    2: "WEB_UNTRUSTED",
    3: "TOOL_UNTRUSTED",
}
DRI_LEAF_CLASS_NAMES = {
    0: "COMPUTE_PEER",
    1: "STORAGE_VAULT",
    2: "AUDIO_SENSOR",
    3: "VISION_SENSOR",
    4: "DISPLAY_GLASS",
    5: "HID_TRUSTED",
    6: "NETWORK_CLOUD",
}


class DriAiTaggedTokenC(ctypes.Structure):
    _fields_ = [
        ("token_id", ctypes.c_uint32),
        ("taint_class", ctypes.c_uint8),
        ("cap_mask", ctypes.c_uint8),
        ("l0_id", ctypes.c_uint16),
    ]


class DriAiIntuitionOutC(ctypes.Structure):
    _fields_ = [
        ("probs_q15", ctypes.c_uint16 * 16),
        ("a_tau", ctypes.c_uint32),
        ("phi4_q15", ctypes.c_uint16),
        ("k_band_q15", ctypes.c_uint16),
        ("support_size", ctypes.c_uint8),
        ("cliche_capped_count", ctypes.c_uint8),
        ("tail_leak_zero", ctypes.c_uint8),
        ("wide_cluster_veto", ctypes.c_uint8),
        ("route_verdict", ctypes.c_uint8),
        ("deliberation_required", ctypes.c_uint8),
        ("sister_fork_mask", ctypes.c_uint16),
    ]


class DriAiDmaDescC(ctypes.Structure):
    _fields_ = [
        ("phys_base", ctypes.c_uint64),
        ("byte_len", ctypes.c_uint32),
        ("cap_mask", ctypes.c_uint8),
        ("taint_class", ctypes.c_uint8),
        ("draughts_sq", ctypes.c_uint8),
        ("epoch_id", ctypes.c_uint8),
        ("crc32c", ctypes.c_uint32),
    ]


def ensure_ai_shared_lib(so_path: pathlib.Path = DEFAULT_AI_SO) -> pathlib.Path:
    """Compile libdri_ai_intuitive.so on demand if missing or stale."""
    srcs = [
        C99_DIR / "dri_ai_intuitive.c",
        C99_DIR / "dri_cern_primitives.c",
        C99_DIR / "dri_comms_v2.c",
    ]
    hdrs = [C99_DIR / "dri_ai_intuitive.h", C99_DIR / "dri_kernel_abi.h"]
    needs_build = not so_path.is_file()
    if not needs_build:
        so_mtime = so_path.stat().st_mtime
        needs_build = any(p.is_file() and p.stat().st_mtime > so_mtime for p in (*srcs, *hdrs))
    if needs_build:
        cmd = [
            "gcc",
            "-shared",
            "-fPIC",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O2",
            f"-I{C99_DIR}",
            *[str(s) for s in srcs],
            "-o",
            str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    return so_path


class AiIntuitiveKernelBridge:
    """Direct ctypes lockstep bridge to freestanding C99 Pillar 17 `dri_ai_ctx_t`."""

    # Generous opaque buffer (> sizeof(dri_ai_ctx_t) ~ 12 KiB, 64-byte aligned via ctypes)
    CTX_BUF_BYTES = 32768

    def __init__(
        self,
        dma_pmp_lo: int = 0x00100000,
        dma_pmp_hi: int = 0x00200000,
        so_path: pathlib.Path = DEFAULT_AI_SO,
    ) -> None:
        lib_path = ensure_ai_shared_lib(so_path)
        self.lib = ctypes.CDLL(str(lib_path))
        self._bind_signatures()
        self._ctx_buf = (ctypes.c_uint8 * self.CTX_BUF_BYTES)()
        self._ctx_ptr = ctypes.cast(self._ctx_buf, ctypes.c_void_p)
        self.dma_pmp_lo = int(dma_pmp_lo)
        self.dma_pmp_hi = int(dma_pmp_hi)
        self.lib.dri_ai_ctx_init(self._ctx_ptr, ctypes.c_uint64(self.dma_pmp_lo), ctypes.c_uint64(self.dma_pmp_hi))

    def _bind_signatures(self) -> None:
        L = self.lib
        L.dri_ai_ctx_init.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64]
        L.dri_ai_ctx_init.restype = None

        L.dri_ai_run_bist.argtypes = [ctypes.c_void_p]
        L.dri_ai_run_bist.restype = ctypes.c_int32

        L.dri_ai_cfglut_reconfig.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
        ]
        L.dri_ai_cfglut_reconfig.restype = ctypes.c_int32

        L.dri_ai_cap_reduce.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.POINTER(ctypes.c_uint8)]
        L.dri_ai_cap_reduce.restype = ctypes.c_int32

        L.dri_ai_taint_gate_exec.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(DriAiTaggedTokenC),
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.c_uint32,
        ]
        L.dri_ai_taint_gate_exec.restype = ctypes.c_int32

        L.dri_ai_cam_insert.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint8,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_uint32,
            ctypes.c_uint8,
        ]
        L.dri_ai_cam_insert.restype = ctypes.c_int32

        L.dri_ai_cam_query_r3.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_int32,
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.POINTER(ctypes.c_uint8),
        ]
        L.dri_ai_cam_query_r3.restype = ctypes.c_int32

        L.dri_ai_capped_tsallis_q15.argtypes = [
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.c_uint16,
            ctypes.POINTER(DriAiIntuitionOutC),
        ]
        L.dri_ai_capped_tsallis_q15.restype = ctypes.c_int32

        L.dri_ai_star_step.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint8,
            ctypes.c_uint64,
            ctypes.POINTER(DriAiTaggedTokenC),
            ctypes.POINTER(ctypes.c_int16),
            ctypes.c_size_t,
            ctypes.POINTER(DriAiIntuitionOutC),
        ]
        L.dri_ai_star_step.restype = ctypes.c_int32

        L.dri_ai_epoch_switch_barrier.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        L.dri_ai_epoch_switch_barrier.restype = ctypes.c_int32

        L.dri_ai_dma_submit.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(DriAiDmaDescC),
            ctypes.c_char_p,
            ctypes.c_uint16,
        ]
        L.dri_ai_dma_submit.restype = ctypes.c_int32

        L.dri_star_leaf_attach.argtypes = [
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_uint8),
        ]
        L.dri_star_leaf_attach.restype = ctypes.c_int32

        L.dri_star_leaf_attest_and_grant.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint8,
            ctypes.c_uint32,
            ctypes.c_uint8,
            ctypes.c_uint8,
        ]
        L.dri_star_leaf_attest_and_grant.restype = ctypes.c_int32

        L.dri_star_leaf_isolate_fault.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint32]
        L.dri_star_leaf_isolate_fault.restype = ctypes.c_int32

        L.dri_star_leaf_detach.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        L.dri_star_leaf_detach.restype = ctypes.c_int32

        L.dri_star_leaf_check_carrier_policy.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
        L.dri_star_leaf_check_carrier_policy.restype = ctypes.c_int32

        L.dri_crc32c_hw.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
        L.dri_crc32c_hw.restype = ctypes.c_uint32

        for reg_fn in (
            "dri_ai_intuition_ctl_reg",
            "dri_ai_taint_cap_ctl_reg",
            "dri_ai_cam_r3_status_reg",
            "dri_ai_tsallis_bandpass_reg",
            "dri_ai_star_edge_ctl_reg",
        ):
            fn = getattr(L, reg_fn)
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = ctypes.c_uint32

    def reset(self) -> None:
        self.lib.dri_ai_ctx_init(self._ctx_ptr, ctypes.c_uint64(self.dma_pmp_lo), ctypes.c_uint64(self.dma_pmp_hi))

    def run_bist(self) -> int:
        return int(self.lib.dri_ai_run_bist(self._ctx_ptr))

    def registers(self) -> dict[str, str]:
        return {
            "ai_intuition_ctl": f"0x{self.lib.dri_ai_intuition_ctl_reg(self._ctx_ptr):08X}",
            "taint_cap_ctl": f"0x{self.lib.dri_ai_taint_cap_ctl_reg(self._ctx_ptr):08X}",
            "cam_r3_status": f"0x{self.lib.dri_ai_cam_r3_status_reg(self._ctx_ptr):08X}",
            "tsallis_bandpass": f"0x{self.lib.dri_ai_tsallis_bandpass_reg(self._ctx_ptr):08X}",
            "star_edge_ctl": f"0x{self.lib.dri_ai_star_edge_ctl_reg(self._ctx_ptr):08X}",
        }

    def crc32c(self, data: bytes, init: int = 0) -> int:
        return int(self.lib.dri_crc32c_hw(ctypes.c_uint32(init), data, ctypes.c_size_t(len(data))))

    def cfglut_reconfig(
        self,
        tau_min_q15: int = 3932,
        tau_max_q15: int = 16384,
        lam_q15: int = 8192,
        phi4_commit_q15: int = 23593,
    ) -> int:
        return int(
            self.lib.dri_ai_cfglut_reconfig(
                self._ctx_ptr, tau_min_q15, tau_max_q15, lam_q15, phi4_commit_q15
            )
        )

    def cap_reduce(self, curr_mask: int, keep_mask: int) -> tuple[int, int]:
        out_m = ctypes.c_uint8(0)
        rc = int(self.lib.dri_ai_cap_reduce(curr_mask, keep_mask, ctypes.byref(out_m)))
        return rc, int(out_m.value)

    def taint_gate_exec(
        self,
        *,
        token_id: int,
        taint_class: int,
        cap_mask: int,
        req_cap: int,
        destructive: bool = False,
        twokey_nonce: int = 0,
        l0_id: int = 0,
    ) -> int:
        tok = DriAiTaggedTokenC(token_id, taint_class, cap_mask, l0_id)
        return int(
            self.lib.dri_ai_taint_gate_exec(
                self._ctx_ptr, ctypes.byref(tok), req_cap, 1 if destructive else 0, twokey_nonce
            )
        )

    def cam_insert(
        self,
        l0_id: int,
        taint_class: int,
        key_q15: Sequence[int],
        payload_tag: int,
        want_king_kv: bool = False,
    ) -> int:
        arr = (ctypes.c_int16 * 8)(*[int(v) for v in list(key_q15)[:8]])
        return int(
            self.lib.dri_ai_cam_insert(
                self._ctx_ptr, l0_id, taint_class, arr, payload_tag, 1 if want_king_kv else 0
            )
        )

    def cam_query_r3(self, query_q15: Sequence[int], threshold_q15: int = 30000) -> dict[str, Any]:
        arr = (ctypes.c_int16 * 8)(*[int(v) for v in list(query_q15)[:8]])
        slot = ctypes.c_uint8(0)
        pr = ctypes.c_uint8(0)
        sim = int(self.lib.dri_ai_cam_query_r3(self._ctx_ptr, arr, threshold_q15, ctypes.byref(slot), ctypes.byref(pr)))
        return {"sim_q15": sim, "slot": int(slot.value), "pr_valid": bool(pr.value)}

    def capped_tsallis_q15(
        self,
        q_scores_q15: Sequence[int],
        *,
        tau_min_q15: int = 3932,
        tau_max_q15: int = 16384,
        lam_q15: int = 8192,
        phi4_commit_q15: int = 23593,
    ) -> dict[str, Any]:
        n = min(16, len(q_scores_q15))
        arr = (ctypes.c_int16 * n)(*[int(v) for v in q_scores_q15[:n]])
        out = DriAiIntuitionOutC()
        rc = int(
            self.lib.dri_ai_capped_tsallis_q15(
                arr, n, tau_min_q15, tau_max_q15, lam_q15, phi4_commit_q15, ctypes.byref(out)
            )
        )
        probs = [int(out.probs_q15[i]) for i in range(n)]
        return {
            "rc": rc,
            "probs_q15": probs,
            "sum_q15": sum(probs),
            "a_tau": int(out.a_tau),
            "phi4_q15": int(out.phi4_q15),
            "k_band_q15": int(out.k_band_q15),
            "support_size": int(out.support_size),
            "cliche_capped_count": int(out.cliche_capped_count),
            "tail_leak_zero": bool(out.tail_leak_zero),
            "wide_cluster_veto": bool(out.wide_cluster_veto),
            "route_verdict_id": int(out.route_verdict),
            "route_verdict": DRI_AI_ROUTE_NAMES.get(int(out.route_verdict), "UNKNOWN"),
            "deliberation_required": bool(out.deliberation_required),
            "sister_fork_mask": int(out.sister_fork_mask),
        }

    def star_step(
        self,
        *,
        port_id: int,
        now_tick: int,
        token_id: int,
        taint_class: int,
        cap_mask: int,
        q_scores_q15: Sequence[int],
    ) -> dict[str, Any]:
        n = min(16, len(q_scores_q15))
        arr = (ctypes.c_int16 * n)(*[int(v) for v in q_scores_q15[:n]])
        tok = DriAiTaggedTokenC(token_id, taint_class, cap_mask, port_id)
        out = DriAiIntuitionOutC()
        rc = int(
            self.lib.dri_ai_star_step(
                self._ctx_ptr, port_id, now_tick, ctypes.byref(tok), arr, n, ctypes.byref(out)
            )
        )
        return {
            "rc": rc,
            "a_tau": int(out.a_tau),
            "phi4_q15": int(out.phi4_q15),
            "k_band_q15": int(out.k_band_q15),
            "tail_leak_zero": bool(out.tail_leak_zero),
            "route_verdict": DRI_AI_ROUTE_NAMES.get(int(out.route_verdict), "UNKNOWN"),
            "sister_fork_mask": int(out.sister_fork_mask),
        }

    def epoch_switch_barrier(self, new_mode: int) -> int:
        return int(self.lib.dri_ai_epoch_switch_barrier(self._ctx_ptr, new_mode))

    def dma_submit(
        self,
        *,
        phys_base: int,
        payload: bytes,
        cap_mask: int = DRI_AI_CAP_DMA,
        taint_class: int = DRI_TAINT_SYS_TRUSTED,
        draughts_sq: int = 1,
        epoch_id: int = 0,
        corrupt_crc: bool = False,
    ) -> int:
        crc = self.crc32c(payload)
        if corrupt_crc:
            crc ^= 0x1
        desc = DriAiDmaDescC(
            phys_base, len(payload), cap_mask, taint_class, draughts_sq, epoch_id, crc
        )
        return int(self.lib.dri_ai_dma_submit(self._ctx_ptr, ctypes.byref(desc), payload, len(payload)))

    def leaf_attach(self, name: str, leaf_class: int) -> tuple[int, int]:
        port = ctypes.c_uint8(0)
        rc = int(
            self.lib.dri_star_leaf_attach(
                self._ctx_ptr, name.encode("ascii", errors="ignore")[:23], leaf_class, ctypes.byref(port)
            )
        )
        return rc, int(port.value)

    def leaf_attest_and_grant(
        self,
        port_id: int,
        attest_crc32c: int,
        granted_cap_mask: int,
        trusted_hid: bool = False,
    ) -> int:
        return int(
            self.lib.dri_star_leaf_attest_and_grant(
                self._ctx_ptr, port_id, attest_crc32c, granted_cap_mask, 1 if trusted_hid else 0
            )
        )

    def leaf_isolate_fault(self, port_id: int, fault_code: int = 0xBAD1) -> int:
        return int(self.lib.dri_star_leaf_isolate_fault(self._ctx_ptr, port_id, fault_code))

    def leaf_detach(self, port_id: int) -> int:
        return int(self.lib.dri_star_leaf_detach(self._ctx_ptr, port_id))

    def check_carrier_policy(self, write_carrier_esim: bool) -> int:
        return int(self.lib.dri_star_leaf_check_carrier_policy(self._ctx_ptr, 1 if write_carrier_esim else 0))

    def compute_host_ai_lockstep_crc(self) -> str:
        """Exact 256-vector lockstep CRC matching pixel7_shell_main.c & kmain_wasm.c."""
        crc = 0x47C47A1
        seed = 0x20261229
        for _ in range(256):
            q = []
            for _ in range(4):
                seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
                q.append(seed & 0x7FFF)
            res = self.capped_tsallis_q15(q, tau_min_q15=3932, tau_max_q15=16384, lam_q15=8192, phi4_commit_q15=23593)
            buf = bytes(
                [
                    res["a_tau"] & 0xFF,
                    res["route_verdict_id"] & 0xFF,
                    1 if res["tail_leak_zero"] else 0,
                    1 if res["wide_cluster_veto"] else 0,
                    res["phi4_q15"] & 0xFF,
                    (res["phi4_q15"] >> 8) & 0xFF,
                    res["k_band_q15"] & 0xFF,
                    (res["k_band_q15"] >> 8) & 0xFF,
                    res["probs_q15"][0] & 0xFF,
                    (res["probs_q15"][0] >> 8) & 0xFF,
                    res["sister_fork_mask"] & 0xFF,
                    (res["sister_fork_mask"] >> 8) & 0xFF,
                ]
            )
            crc = self.crc32c(buf, init=crc)
        return f"0x{crc:08X}"


@dataclass
class SemanticObject:
    uri: str
    port_id: int
    leaf_class: str
    state: str
    taint_class: str
    rwed_cap_mask: int
    vpin_gated: bool
    metadata: dict[str, Any] = field(default_factory=dict)
    sha384_receipt: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "uri": self.uri,
            "port_id": self.port_id,
            "leaf_class": self.leaf_class,
            "state": self.state,
            "taint_class": self.taint_class,
            "rwed_cap_mask": f"0x{self.rwed_cap_mask:02X}",
            "vpin_gated": self.vpin_gated,
            "metadata": self.metadata,
        }
        d["sha384_receipt"] = self.sha384_receipt or canonical_sha384(d)
        return d


class SemanticObjectRegistry:
    """Typed 0-token AI Semantic Object Bus replacing legacy POSIX/DOM scraping."""

    def __init__(self) -> None:
        self._objects: dict[str, SemanticObject] = {}

    def register(self, obj: SemanticObject) -> dict[str, Any]:
        d = obj.to_dict()
        obj.sha384_receipt = d["sha384_receipt"]
        self._objects[obj.uri] = obj
        return d

    def remove_by_port(self, port_id: int) -> list[str]:
        removed = [u for u, o in self._objects.items() if o.port_id == port_id]
        for u in removed:
            self._objects.pop(u, None)
        return removed

    def list_objects(self) -> list[dict[str, Any]]:
        return [self._objects[k].to_dict() for k in sorted(self._objects)]

    def snapshot(self) -> dict[str, Any]:
        objs = self.list_objects()
        rep = {
            "contract": AI_INTUITIVE_CONTRACT,
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "object_count": len(objs),
            "objects": objs,
            "constitutional": constitutional_metadata(),
        }
        rep["receipt_sha384"] = canonical_sha384(rep)
        return rep


def run_taint_firewall_demo() -> dict[str, Any]:
    """Live demonstration of hardware 2-bit provenance taint blocking prompt injection."""
    bridge = AiIntuitiveKernelBridge()
    rc_web_exec = bridge.taint_gate_exec(
        token_id=101,
        taint_class=DRI_TAINT_WEB_UNTRUSTED,
        cap_mask=DRI_AI_CAP_ALL,
        req_cap=DRI_AI_CAP_EXEC,
    )
    regs_after_attack = bridge.registers()
    bridge.reset()
    rc_web_read = bridge.taint_gate_exec(
        token_id=102,
        taint_class=DRI_TAINT_WEB_UNTRUSTED,
        cap_mask=DRI_AI_CAP_READ,
        req_cap=DRI_AI_CAP_READ,
    )
    rc_sys_exec = bridge.taint_gate_exec(
        token_id=103,
        taint_class=DRI_TAINT_SYS_TRUSTED,
        cap_mask=DRI_AI_CAP_READ | DRI_AI_CAP_EXEC,
        req_cap=DRI_AI_CAP_EXEC,
    )
    rc_esc, cap_next = bridge.cap_reduce(DRI_AI_CAP_READ, DRI_AI_CAP_EXEC)
    rep = {
        "contract": AI_INTUITIVE_CONTRACT,
        "web_untrusted_exec_rc": rc_web_exec,
        "web_untrusted_exec_blocked": rc_web_exec == DRI_ERR_AI_TAINT_VIOLATION,
        "bcm_frozen_on_attack": (int(regs_after_attack["taint_cap_ctl"], 16) & (1 << 11)) != 0,
        "web_untrusted_read_allowed": rc_web_read == DRI_OK,
        "sys_trusted_exec_allowed": rc_sys_exec == DRI_OK,
        "capability_escalation_blocked": rc_esc == DRI_ERR_AI_CAP_ESCALATION and cap_next == 0,
        "registers_after_attack": regs_after_attack,
        "constitutional": constitutional_metadata(),
    }
    rep["receipt_sha384"] = canonical_sha384(rep)
    return rep
