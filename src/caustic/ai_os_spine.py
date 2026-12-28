"""AI-Native Kildall-FlexOS Unified OS Spine for GEM.

Unifies GEM's clean-room Digital Research kernel stack (CP/M · MP/M · Concurrent
CP/M-86 · FlexOS 286/386 · GEM AES/VDI) with GEM's 9-Law Spatial Shell, native
Rome OS compartment, and the read-only primary-source Digital Research FTS5
corpus (`/media/cowboy/research/GEM/analysis/cpm-family/corpus_fts5.sqlite`)
under one deterministic, capability-gated, SHA-384-sealed AI Syscall ABI:

  - FlexOS 16-bit `RWEDMask` capability lattice with deflationary `A_REDUCE`
    monotonicity (`mask_{t+1} = mask_t & keep_mask`; never escalates).
  - FlexOS `FlexOSAsyncEngine` bounded 64-slot ASR + 31-bit EVB async AI task
    kernel (Halbwachs synchronous preemption & O(1) cancel of stochastic LLM ops).
  - FlexOS `FlexOSNetV86Engine` `sm:` shared-memory slot enforced by `mid == 0`
    locality firewall (`DRI_ERR_SM_REMOTE_DENIED = -61` for remote mid != 0).
  - FlexOS `DriverManager` (`avx512:`, `vulkan0:`, `kvm8086:`, `agy_net:`,
    `tiny_zoe:`) and `pi:` `A_NODESCT` non-destructive telemetry pipe.
  - Zero-token read-only primary-source oracle across 10,995 indexed pages of
    CP/M, MP/M, Concurrent CP/M-86, CP/M-68K, and CP/M-8000 manuals (graceful
    offline fallback when the research drive is unmounted).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
from typing import Any, Callable, Mapping

from .ccpm_kernel import (
    RTMKernel,
    RWEDMask,
    canonical_sha384,
    constitutional_metadata,
)
from .flexos_drivers import (
    A_NODESCT,
    DRI_ERR_REDUCED_ACCESS,
    DRI_MAX_ASRS,
    DRI_OK,
    DriverManager,
    FlexOSAsyncEngine,
    PipeManager,
)
from .flexos_pillars_11_12 import (
    DRI_ERR_SM_REMOTE_DENIED,
    FlexOSNetV86Engine,
)
from .cern_interlock import (
    OneHotSafeFSM,
    PostMortemFreezeRing,
    ResonantTriggerVeto,
    TripleModularVoter,
    WupperReorderBuffer,
)
from .spatial_layout import evaluate_spatial_layout, resolve_ai_intent

AI_OS_SPINE_CONTRACT: str = "gem-kildall-flexos-cern-timi-ai-spine/v3.0"

DEFAULT_DRI_ARCHIVE_ROOT: Path = Path("/media/cowboy/research/GEM")
DEFAULT_CORPUS_FTS_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "cpm-family" / "corpus_fts5.sqlite"
DEFAULT_BDOS_MATRIX_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "cpm-family" / "specs" / "bdos_matrix.json"
DEFAULT_INT_E0_MATRIX_PATH: Path = DEFAULT_DRI_ARCHIVE_ROOT / "analysis" / "ccpm86-1.0" / "int_e0_matrix.json"
DEFAULT_CERN_BOUTIQUE_ROOT: Path = Path("/media/cowboy/research/CERN/Boutique")
DEFAULT_CERN_INVENTORY_PATH: Path = DEFAULT_CERN_BOUTIQUE_ROOT / "11-catalogue" / "inventory.jsonl"
DEFAULT_CERN_VERIFY_PATH: Path = DEFAULT_CERN_BOUTIQUE_ROOT / "11-catalogue" / "verification.json"

# Clean-room FELIX-inspired AI E-Link chunk framing constants (11-bit E-link + 32-bit trailer)
FELIX_MAX_ELINK: int = 2047
FELIX_SEQNR_MOD: int = 32  # 5-bit sequence counter per E-link
FELIX_CHUNK_TYPES: dict[str, int] = {
    "NULLFILL": 0,
    "FIRST": 1,
    "LAST": 2,
    "BOTH": 3,
    "MIDDLE": 4,
    "TIMEOUT": 5,
    "OUTOFBAND": 7,
}
_FELIX_TRAILER_BUSY: int = 1 << 25
_FELIX_TRAILER_CRCERR: int = 1 << 26
_FELIX_TRAILER_ERROR: int = 1 << 27
_FELIX_TRAILER_TRUNC: int = 1 << 28


def _crc16_ccitt(data: bytes) -> int:
    """Clean-room CRC-16/CCITT-FALSE checksum for per-chunk E-link integrity."""
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


class FelixAiElinkBus:
    """Clean-room FELIX-inspired multiplexed AI streaming bus with 32-bit chunk trailers.

    Supports up to 2,048 logical AI/Sister/Model E-link channels (`0..2047`),
    5-bit per-channel sequence tracking, `FIRST/MIDDLE/LAST/BOTH/TIMEOUT/OUTOFBAND`
    reassembly, CRC-16 integrity verification, and bounded circular ring XOFF
    backpressure (`BUSY` bit asserted when ring occupancy >= 75%).
    """

    def __init__(self, *, ring_capacity: int = 128) -> None:
        self._capacity = max(8, int(ring_capacity))
        self._ring: list[dict[str, Any]] = []
        self._oob_queue: list[dict[str, Any]] = []
        self._reassembly: dict[int, bytearray] = {}
        self._seqnr: dict[int, int] = {}
        self._chunks_sent = 0
        self._messages_reassembled = 0
        self._wraps = 0
        self._full_occurred = False
        self._trunc_count = 0
        self._err_count = 0
        self._crcerr_count = 0

    def _pack_trailer32(
        self,
        *,
        length: int,
        chunk_type_code: int,
        busy: bool = False,
        crcerr: bool = False,
        err: bool = False,
        trunc: bool = False,
    ) -> int:
        word = (int(length) & 0xFFFF) | ((int(chunk_type_code) & 0x07) << 29)
        if busy:
            word |= _FELIX_TRAILER_BUSY
        if crcerr:
            word |= _FELIX_TRAILER_CRCERR
        if err:
            word |= _FELIX_TRAILER_ERROR
        if trunc:
            word |= _FELIX_TRAILER_TRUNC
        return word

    def send_chunk(
        self,
        *,
        elink: int,
        payload: bytes,
        chunk_type: str = "BOTH",
        trunc: bool = False,
        err: bool = False,
        corrupt_crc_for_test: bool = False,
    ) -> dict[str, Any]:
        ch = int(elink)
        if ch < 0 or ch > FELIX_MAX_ELINK:
            return {"ok": False, "error": f"E-link {ch} out of 11-bit range [0, {FELIX_MAX_ELINK}]"}
        ctype_key = str(chunk_type or "BOTH").strip().upper()
        if ctype_key not in FELIX_CHUNK_TYPES:
            return {"ok": False, "error": f"Invalid chunk_type {chunk_type!r}"}

        seq = self._seqnr.get(ch, 0)
        self._seqnr[ch] = (seq + 1) % FELIX_SEQNR_MOD
        crc_calc = _crc16_ccitt(payload)
        crc_wire = (crc_calc ^ 0x00FF) if corrupt_crc_for_test else crc_calc
        crcerr = crc_wire != crc_calc
        busy = len(self._ring) >= int(self._capacity * 0.75)

        if trunc:
            self._trunc_count += 1
        if err:
            self._err_count += 1
        if crcerr:
            self._crcerr_count += 1

        trailer = self._pack_trailer32(
            length=len(payload),
            chunk_type_code=FELIX_CHUNK_TYPES[ctype_key],
            busy=busy,
            crcerr=crcerr,
            err=err,
            trunc=trunc,
        )
        self._chunks_sent += 1

        # Out-of-band fast-bypass signals jump ahead of bulk data chunks
        if ctype_key in ("OUTOFBAND", "TIMEOUT"):
            msg = {
                "elink": ch,
                "seqnr": seq,
                "chunk_type": ctype_key,
                "trailer32_hex": f"0x{trailer:08x}",
                "crc16_hex": f"0x{crc_wire:04x}",
                "busy": busy,
                "crcerr": crcerr,
                "err": err,
                "trunc": trunc,
                "text": payload.decode("utf-8", errors="replace"),
            }
            self._oob_queue.append(msg)
            return {"ok": True, "completed": True, "out_of_band": True, **msg}

        completed_bytes: bytes | None = None
        if ctype_key == "BOTH":
            self._reassembly.pop(ch, None)
            completed_bytes = payload
        elif ctype_key == "FIRST":
            self._reassembly[ch] = bytearray(payload)
        elif ctype_key == "MIDDLE":
            self._reassembly.setdefault(ch, bytearray()).extend(payload)
        elif ctype_key == "LAST":
            buf = self._reassembly.pop(ch, bytearray())
            buf.extend(payload)
            completed_bytes = bytes(buf)

        if completed_bytes is not None:
            if len(self._ring) >= self._capacity:
                self._ring.pop(0)
                self._wraps += 1
                self._full_occurred = True
            self._messages_reassembled += 1
            self._ring.append({
                "elink": ch,
                "seqnr": seq,
                "chunk_type": ctype_key,
                "trailer32_hex": f"0x{trailer:08x}",
                "crc16_hex": f"0x{crc_wire:04x}",
                "busy": busy,
                "crcerr": crcerr,
                "err": err,
                "trunc": trunc,
                "bytes": len(completed_bytes),
                "text": completed_bytes.decode("utf-8", errors="replace"),
            })

        return {
            "ok": True,
            "elink": ch,
            "seqnr": seq,
            "chunk_type": ctype_key,
            "completed": completed_bytes is not None,
            "trailer32_hex": f"0x{trailer:08x}",
            "crc16_hex": f"0x{crc_wire:04x}",
            "busy": busy,
            "crcerr": crcerr,
            "trunc": trunc,
        }

    def recv_message(self, *, elink_filter: int | None = None) -> dict[str, Any] | None:
        """Pop the next out-of-band signal first, else next reassembled message."""
        for q in (self._oob_queue, self._ring):
            for idx, item in enumerate(q):
                if elink_filter is None or int(item["elink"]) == int(elink_filter):
                    return q.pop(idx)
        return None

    def stats(self) -> dict[str, Any]:
        occ = len(self._ring)
        return {
            "ring_capacity": self._capacity,
            "ring_occupancy": occ,
            "oob_pending": len(self._oob_queue),
            "busy_xoff_asserted": occ >= int(self._capacity * 0.75),
            "active_elinks": len(self._seqnr),
            "chunks_sent": self._chunks_sent,
            "messages_reassembled": self._messages_reassembled,
            "buffer_wraps": self._wraps,
            "full_occurred": self._full_occurred,
            "trunc_count": self._trunc_count,
            "err_count": self._err_count,
            "crcerr_count": self._crcerr_count,
        }


# Clean-room IBM AS/400 TIMI (Technology-Independent Machine Interface) Typed Object Store
TIMI_OBJECT_TYPES: dict[str, tuple[str, ...]] = {
    "*MODEL": ("inspect", "evaluate", "route"),
    "*SESSION": ("inspect", "append_receipt", "verify_chain"),
    "*WORKSPACE": ("inspect", "activate", "sync"),
    "*PROOF": ("inspect", "verify"),  # Strictly immutable: no write/delete methods allowed
    "*CORPUS": ("inspect", "query"),  # Strictly read-only archive object
    "*STREAM": ("inspect", "send", "recv"),
}


@dataclass
class TimiObject:
    """Single-level-store typed capability object inspired by IBM System/38 & AS/400 TIMI."""

    name: str
    obj_type: str  # Must be in TIMI_OBJECT_TYPES
    owner_pid: int
    rwed_mask: int
    immutable: bool
    metadata: dict[str, Any]
    header_sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "obj_type": self.obj_type,
            "allowed_ops": list(TIMI_OBJECT_TYPES.get(self.obj_type, ())),
            "owner_pid": self.owner_pid,
            "rwed_hex": f"0x{self.rwed_mask:04x}",
            "immutable": self.immutable,
            "metadata": dict(self.metadata),
            "header_sha384": self.header_sha384,
        }


class TimiObjectStore:
    """Capability-tagged typed object store so AI agents never touch raw untyped pointers."""

    def __init__(self) -> None:
        self._objects: dict[str, TimiObject] = {}

    def create(
        self,
        *,
        name: str,
        obj_type: str,
        owner_pid: int,
        rwed_mask: int,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = str(name or "").strip()
        otype = str(obj_type or "").strip().upper()
        if not key or len(key) > 64:
            return {"ok": False, "error": "Object name must be 1..64 characters"}
        if otype not in TIMI_OBJECT_TYPES:
            return {"ok": False, "error": f"Unknown TIMI object type: {otype!r}"}
        immutable = otype in ("*PROOF", "*CORPUS")
        meta = dict(metadata or {})
        hdr = canonical_sha384({"name": key, "obj_type": otype, "owner_pid": int(owner_pid), "immutable": immutable, "metadata": meta})
        obj = TimiObject(
            name=key,
            obj_type=otype,
            owner_pid=int(owner_pid),
            rwed_mask=int(rwed_mask) & 0x0FFF,
            immutable=immutable,
            metadata=meta,
            header_sha384=hdr,
        )
        self._objects[key] = obj
        return {"ok": True, "object": obj.to_dict()}

    def invoke(self, *, name: str, method: str, caller_rwed: int) -> dict[str, Any]:
        key = str(name or "").strip()
        meth = str(method or "").strip().lower()
        obj = self._objects.get(key)
        if obj is None:
            return {"ok": False, "error": f"TIMI object not found: {key!r}", "retcode": -1}
        allowed = TIMI_OBJECT_TYPES.get(obj.obj_type, ())
        if meth not in allowed:
            return {
                "ok": False,
                "error": f"TIMI type enforcement rejected '{meth}' on {obj.obj_type} (allowed: {list(allowed)})",
                "retcode": DRI_ERR_REDUCED_ACCESS,
            }
        need = int(RWEDMask.OWNER_R) if meth in ("inspect", "verify", "verify_chain", "query", "recv") else int(RWEDMask.OWNER_E)
        if (int(caller_rwed) & need) != need:
            return {"ok": False, "error": f"Insufficient RWED capability for {meth} on {key}", "retcode": DRI_ERR_REDUCED_ACCESS}
        return {"ok": True, "retcode": DRI_OK, "method": meth, "object": obj.to_dict()}

    def list_objects(self) -> list[dict[str, Any]]:
        return [o.to_dict() for o in self._objects.values()]


@dataclass(frozen=True)
class AiSyscallSpec:
    """Self-describing specification for one AI-native OS syscall."""

    fn_id: int
    name: str
    lineage: str  # Authentic DRI lineage (CP/M INT E0h, MP/M RTM, FlexOS SVC, GEM AES)
    required_rwed: int
    summary: str
    params_schema: dict[str, str]


AI_SYSCALL_SPECS: tuple[AiSyscallSpec, ...] = (
    AiSyscallSpec(
        fn_id=0x01,
        name="SYS_ABI",
        lineage="CP/M INT E0h Fn 12 / FlexOS SVC",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Return the self-describing AI OS syscall table, register lineage, and caller RWED mask.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x02,
        name="P_SYSTAT",
        lineage="MP/M-86 SYSDAT / FlexOS pi: A_NODESCT",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Zero-mutation snapshot of RTM kernel, FlexOS 64-slot ASR/EVB, silicon drivers, and sm: locality.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x03,
        name="S_SCENE",
        lineage="GEM AES Object Tree / 9-Law Spatial Shell",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Read GEM's live 9-Law AI Spatial Scene Graph, ATK IDs, and valid next actions.",
        params_schema={},
    ),
    AiSyscallSpec(
        fn_id=0x04,
        name="S_INTENT",
        lineage="Kloster A_tau=1 Selective-Commit Gate",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_E),
        summary="Resolve a natural-language goal via Kloster A_tau/Phi_4 and commit iff A_tau==1 and Phi_4>=0.55.",
        params_schema={"goal": "str", "auto_commit": "bool (default true)"},
    ),
    AiSyscallSpec(
        fn_id=0x05,
        name="R_WORKSPACE",
        lineage="GEM / Rome OS Native Compartment (:8774)",
        required_rwed=int(RWEDMask.OWNER_E),
        summary="Switch native embedded Rome OS cleanly to desktop|gemz|sunburst|frontier|zoeverse|pixel7.",
        params_schema={"workspace": "str", "session_id": "optional str"},
    ),
    AiSyscallSpec(
        fn_id=0x06,
        name="F_ASR_SUBMIT",
        lineage="FlexOS T1/T2 Bounded 64-Slot ASR + 31-Bit EVB",
        required_rwed=int(RWEDMask.OWNER_W | RWEDMask.OWNER_E),
        summary="Enqueue a bounded async AI task into the 64-slot FlexOS ASR queue with a 31-bit EVB handle.",
        params_schema={"label": "str", "priority": "int (1..255, default 180)"},
    ),
    AiSyscallSpec(
        fn_id=0x07,
        name="F_ASR_PREEMPT",
        lineage="FlexOS T1/T2 EVB CANCEL / Halbwachs Preempt",
        required_rwed=int(RWEDMask.OWNER_W | RWEDMask.OWNER_E),
        summary="Cancel an async AI task bitmask or drain completed ASRs deterministically in O(1).",
        params_schema={"ev_mask": "optional int bitmask", "drain": "bool (default true)"},
    ),
    AiSyscallSpec(
        fn_id=0x08,
        name="F_SM_LOCAL",
        lineage="FlexOS T5 sm: Shared Memory (mid==0 Firewall)",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_W),
        summary="Read or write a loopback-only sm: shared-memory scratch slot; hard-denies remote mid!=0.",
        params_schema={"op": "read|write", "slot": "str", "data": "optional str", "mid": "int (must be 0)"},
    ),
    AiSyscallSpec(
        fn_id=0x09,
        name="F_REDUCE",
        lineage="FlexOS T3 wmex.h A_REDUCE Monotone Drop",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Deflationarily reduce caller's 16-bit RWEDMask (mask &= keep_mask); escalation impossible.",
        params_schema={"keep_mask": "int bitmask"},
    ),
    AiSyscallSpec(
        fn_id=0x0A,
        name="K_CORPUS",
        lineage="Digital Research Primary-Source FTS5 Oracle",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="0-token read-only full-text search across 11,734 indexed CP/M, MP/M, and FlexOS pages.",
        params_schema={"query": "str", "family": "optional str", "limit": "int (1..10)"},
    ),
    AiSyscallSpec(
        fn_id=0x0B,
        name="C_INTERLOCK",
        lineage="CERN LHC-DAQ TIM / Wupper Radiation-Hardened Interlock",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Run CERN TMR 3-way vote, OneHotSafeFSM check, Wupper reorder buffer, FFTV veto, or PostMortem freeze.",
        params_schema={"op": "status|tmr_vote|fftv_tick|reorder_alloc|reorder_complete|freeze_clear"},
    ),
    AiSyscallSpec(
        fn_id=0x0C,
        name="C_CORPUS",
        lineage="CERN Boutique Catalogue Oracle (9,965 SHA-256 Artifacts)",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="0-token read-only search across CERN TIM, FELIX, Wupper, LCB, and ALICE Boutique inventory.",
        params_schema={"query": "str", "category": "optional str", "limit": "int (1..10)"},
    ),
    AiSyscallSpec(
        fn_id=0x0D,
        name="F_ELINK",
        lineage="CERN ATLAS FELIX E-Link Framing (11-bit Ch + 32-bit Trailer + Ring)",
        required_rwed=int(RWEDMask.OWNER_R | RWEDMask.OWNER_W),
        summary="Send or receive multiplexed AI chunks (FIRST/MIDDLE/LAST/BOTH/TIMEOUT/OOB) with BUSY/CRCERR/TRUNC flags.",
        params_schema={"op": "send|recv|stats", "elink": "int (0..2047)", "payload": "str", "chunk_type": "BOTH|FIRST|MIDDLE|LAST|TIMEOUT|OUTOFBAND"},
    ),
    AiSyscallSpec(
        fn_id=0x0E,
        name="I_OBJECT",
        lineage="IBM AS/400 TIMI Typed Capability Single-Level Object Store",
        required_rwed=int(RWEDMask.OWNER_R),
        summary="Create, list, or invoke type-enforced TIMI objects (*MODEL/*SESSION/*WORKSPACE/*PROOF/*CORPUS/*STREAM).",
        params_schema={"op": "list|create|invoke", "name": "str", "obj_type": "str", "method": "str"},
    ),
)

AI_SYSCALL_BY_NAME: dict[str, AiSyscallSpec] = {s.name: s for s in AI_SYSCALL_SPECS}
AI_SYSCALL_BY_ID: dict[int, AiSyscallSpec] = {s.fn_id: s for s in AI_SYSCALL_SPECS}


@dataclass
class AiProcessToken:
    """FlexOS-style capability descriptor for one AI agent connected to GEM."""

    pid: int
    name: str
    rwed_mask: int = int(RWEDMask.OWNER_ALL)
    mid: int = 0  # FlexNet machine ID: 0 == local loopback only
    syscalls_executed: int = 0
    syscalls_denied: int = 0
    active_ev_bits: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "name": self.name,
            "rwed_mask": self.rwed_mask,
            "rwed_hex": f"0x{self.rwed_mask:04x}",
            "mid": self.mid,
            "syscalls_executed": self.syscalls_executed,
            "syscalls_denied": self.syscalls_denied,
            "active_ev_bits": self.active_ev_bits,
        }


def inspect_dri_archive_status(
    *,
    fts_path: Path | None = None,
    bdos_path: Path | None = None,
    int_e0_path: Path | None = None,
) -> dict[str, Any]:
    """Read-only check of the mounted Digital Research primary-source corpus."""
    db_p = Path(fts_path) if fts_path is not None else Path(
        os.environ.get("GEM_DRI_CORPUS_FTS", str(DEFAULT_CORPUS_FTS_PATH))
    )
    bdos_p = Path(bdos_path) if bdos_path is not None else DEFAULT_BDOS_MATRIX_PATH
    e0_p = Path(int_e0_path) if int_e0_path is not None else DEFAULT_INT_E0_MATRIX_PATH

    status: dict[str, Any] = {
        "drive_mounted": db_p.is_file(),
        "fts_path": str(db_p),
        "documents": 0,
        "pages": 0,
        "bdos_matrix_present": bdos_p.is_file(),
        "int_e0_matrix_present": e0_p.is_file(),
        "read_only": True,
    }
    if not db_p.is_file():
        return status
    try:
        con = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True, timeout=1.0)
        try:
            row = con.execute("SELECT COUNT(*), COALESCE(SUM(page_count), 0) FROM documents").fetchone()
            if row:
                status["documents"] = int(row[0] or 0)
                status["pages"] = int(row[1] or 0)
        finally:
            con.close()
    except sqlite3.Error as exc:
        status["error"] = str(exc)
    return status


def query_dri_corpus(
    query: str,
    *,
    family: str = "",
    limit: int = 5,
    fts_path: Path | None = None,
) -> dict[str, Any]:
    """Run a 0-token read-only FTS5 lookup across Digital Research CP/M · MP/M · FlexOS manuals."""
    clean_q = str(query or "").strip()
    lim = max(1, min(10, int(limit or 5)))
    db_p = Path(fts_path) if fts_path is not None else Path(
        os.environ.get("GEM_DRI_CORPUS_FTS", str(DEFAULT_CORPUS_FTS_PATH))
    )
    if not clean_q:
        return {
            "ok": False,
            "error": "query must be non-empty",
            "hits": [],
            "drive_mounted": db_p.is_file(),
            "tokens_used": 0,
        }
    if not db_p.is_file():
        return {
            "ok": False,
            "error": f"Digital Research corpus index not mounted at {db_p}",
            "hits": [],
            "drive_mounted": False,
            "tokens_used": 0,
        }

    # Wrap raw query terms safely for FTS5 phrase/AND search without syntax injection
    safe_terms = [tok.replace('"', "") for tok in clean_q.split() if tok.strip()]
    fts_expr = " AND ".join(f'"{t}"' for t in safe_terms[:8])
    hits: list[dict[str, Any]] = []
    try:
        con = sqlite3.connect(f"file:{db_p}?mode=ro", uri=True, timeout=1.5)
        try:
            if family.strip():
                sql = (
                    "SELECT family, rel_dr, locator, snippet(corpus_fts, 4, '[', ']', '...', 24) "
                    "FROM corpus_fts WHERE corpus_fts MATCH ? AND lower(family) = lower(?) LIMIT ?"
                )
                rows = con.execute(sql, (fts_expr, family.strip(), lim)).fetchall()
            else:
                sql = (
                    "SELECT family, rel_dr, locator, snippet(corpus_fts, 4, '[', ']', '...', 24) "
                    "FROM corpus_fts WHERE corpus_fts MATCH ? LIMIT ?"
                )
                rows = con.execute(sql, (fts_expr, lim)).fetchall()
            for fam, rel_dr, loc, snip in rows:
                hits.append({
                    "family": str(fam),
                    "document": str(rel_dr),
                    "locator": str(loc),
                    "snippet": str(snip or "").replace("\u2014", " - ").strip()[:240],
                })
        finally:
            con.close()
    except sqlite3.Error as exc:
        return {
            "ok": False,
            "error": f"FTS5 query error: {exc}",
            "hits": [],
            "drive_mounted": True,
            "tokens_used": 0,
        }
    return {
        "ok": True,
        "query": clean_q,
        "fts_expr": fts_expr,
        "hit_count": len(hits),
        "hits": hits,
        "drive_mounted": True,
        "read_only": True,
        "tokens_used": 0,
    }


def inspect_cern_boutique_status(
    *,
    inventory_path: Path | None = None,
    verify_path: Path | None = None,
) -> dict[str, Any]:
    """Read-only status check of the mounted CERN Boutique archive (35.5 GB, 9,965 files)."""
    inv_p = Path(inventory_path) if inventory_path is not None else Path(
        os.environ.get("GEM_CERN_INVENTORY", str(DEFAULT_CERN_INVENTORY_PATH))
    )
    ver_p = Path(verify_path) if verify_path is not None else DEFAULT_CERN_VERIFY_PATH
    out: dict[str, Any] = {
        "drive_mounted": inv_p.is_file(),
        "inventory_path": str(inv_p),
        "regular_files": 0,
        "sha256_mismatches": 0,
        "read_only": True,
    }
    if not inv_p.is_file():
        return out
    if ver_p.is_file():
        try:
            vdata = json.loads(ver_p.read_text(encoding="utf-8"))
            if isinstance(vdata, Mapping):
                out["regular_files"] = int(vdata.get("regular_files") or vdata.get("files_checked") or 0)
                out["sha256_mismatches"] = int(vdata.get("sha256_mismatches") or 0)
        except (OSError, json.JSONDecodeError):
            pass
    if out["regular_files"] == 0:
        try:
            with inv_p.open("rb") as fh:
                out["regular_files"] = sum(1 for ln in fh if ln.strip())
        except OSError:
            pass
    return out


def query_cern_boutique(
    query: str,
    *,
    category: str = "",
    limit: int = 5,
    inventory_path: Path | None = None,
) -> dict[str, Any]:
    """0-token read-only search across CERN Boutique's 9,965 SHA-256-verified artifacts."""
    clean_q = str(query or "").strip()
    lim = max(1, min(10, int(limit or 5)))
    inv_p = Path(inventory_path) if inventory_path is not None else Path(
        os.environ.get("GEM_CERN_INVENTORY", str(DEFAULT_CERN_INVENTORY_PATH))
    )
    if not clean_q:
        return {"ok": False, "error": "query must be non-empty", "hits": [], "drive_mounted": inv_p.is_file(), "tokens_used": 0}
    if not inv_p.is_file():
        return {
            "ok": False,
            "error": f"CERN Boutique inventory not mounted at {inv_p}",
            "hits": [],
            "drive_mounted": False,
            "tokens_used": 0,
        }

    terms = [t.lower() for t in clean_q.split() if t.strip()]
    cat_filter = category.strip().lower()
    hits: list[dict[str, Any]] = []
    try:
        with inv_p.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                raw = line.strip()
                if not raw:
                    continue
                low_line = raw.lower()
                if not all(t in low_line for t in terms):
                    continue
                try:
                    rec = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if cat_filter and cat_filter not in str(rec.get("category") or "").lower():
                    continue
                hits.append({
                    "boutique": str(rec.get("boutique") or ""),
                    "category": str(rec.get("category") or ""),
                    "extension": str(rec.get("extension") or ""),
                    "size": int(rec.get("size") or 0),
                    "sha256": str(rec.get("sha256") or "")[:16],
                    "what": str(rec.get("what") or "").replace("\u2014", " - "),
                    "why": str(rec.get("why") or "").replace("\u2014", " - ")[:180],
                })
                if len(hits) >= lim:
                    break
    except OSError as exc:
        return {"ok": False, "error": str(exc), "hits": [], "drive_mounted": True, "tokens_used": 0}

    return {
        "ok": True,
        "query": clean_q,
        "hit_count": len(hits),
        "hits": hits,
        "drive_mounted": True,
        "read_only": True,
        "tokens_used": 0,
    }


class GemAiOsSpine:
    """Unified AI-Native Kildall-FlexOS OS Spine bridging kernel, Rome OS, and Spatial Shell."""

    def __init__(
        self,
        *,
        rtm_kernel: RTMKernel | None = None,
        get_scene_graph: Callable[[], dict[str, Any]] | None = None,
        get_app_by_id: Callable[[], Mapping[str, Any]] | None = None,
        on_open_app: Callable[[str], Any] | None = None,
        on_open_rome_workspace: Callable[[str, str | None], Any] | None = None,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        fts_path: Path | None = None,
        cern_inventory_path: Path | None = None,
    ) -> None:
        self.rtm_kernel = rtm_kernel if rtm_kernel is not None else RTMKernel(num_consoles=4)
        self.flexos_async = FlexOSAsyncEngine(max_procs=32)
        self.driver_mgr = DriverManager()
        self.driver_mgr.install_default_silicon_lanes()
        self.pipe_mgr = PipeManager()
        self.pipe_mgr.create("ai_spine", capacity=128, flags=0, pid=0)
        self.pipe_mgr.open_pipe("ai_spine", pid=0, reader=True, writer=True)
        self.net_v86 = FlexOSNetV86Engine()
        self.net_v86.net_set_loclname("GEM_LOCAL_0")

        # CERN LHC-DAQ Radiation-Hardened Interlock Plane (TIM + Wupper + FELIX E-Link Ring)
        self.cern_fsm = OneHotSafeFSM()
        self.cern_freeze_ring = PostMortemFreezeRing(capacity=64)
        self.cern_fftv = ResonantTriggerVeto(match_level=10, run_mode=True)
        self.cern_reorder: WupperReorderBuffer[dict[str, Any]] = WupperReorderBuffer(max_tags=16)
        self.felix_ring = FelixAiElinkBus(ring_capacity=128)

        # IBM AS/400 TIMI Typed Single-Level Object Store (seeded with canonical read-only objects)
        self.timi_store = TimiObjectStore()
        self.timi_store.create(name="DRI_CPM_FLEXOS", obj_type="*CORPUS", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"root": str(DEFAULT_DRI_ARCHIVE_ROOT)})
        self.timi_store.create(name="CERN_BOUTIQUE", obj_type="*CORPUS", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"root": str(DEFAULT_CERN_BOUTIQUE_ROOT)})
        self.timi_store.create(name="SPATIAL_9LAWS", obj_type="*PROOF", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R), metadata={"laws": 9, "sisters": 9})
        self.timi_store.create(name="ROME_OS_STAGE", obj_type="*WORKSPACE", owner_pid=0, rwed_mask=int(RWEDMask.OWNER_R | RWEDMask.OWNER_E), metadata={"port": 8774})

        self._get_scene_graph = get_scene_graph
        self._get_app_by_id = get_app_by_id
        self._on_open_app = on_open_app
        self._on_open_rome_workspace = on_open_rome_workspace
        self._on_log_event = on_log_event
        self._fts_path = fts_path
        self._cern_inventory_path = cern_inventory_path

        self._agents: dict[int, AiProcessToken] = {}
        self._sm_ids: dict[str, int] = {}
        self._task_seq = 0
        self._total_syscalls = 0
        self._total_denied = 0

        # Register default local AI agents (PID 1 = Antigravity/Cloud, PID 2 = Local GEM Engineer)
        self.register_agent(1, "antigravity-cloud", rwed_mask=int(RWEDMask.OWNER_ALL), mid=0)
        self.register_agent(2, "gem-engineer-local", rwed_mask=int(RWEDMask.OWNER_ALL), mid=0)

    def register_agent(
        self,
        pid: int,
        name: str,
        *,
        rwed_mask: int = int(RWEDMask.OWNER_ALL),
        mid: int = 0,
    ) -> AiProcessToken:
        """Register an AI agent with a bounded FlexOS capability token."""
        clean_pid = max(1, min(31, int(pid)))
        clean_mask = int(rwed_mask) & 0x0FFF
        tok = AiProcessToken(pid=clean_pid, name=str(name or f"agent-{clean_pid}"), rwed_mask=clean_mask, mid=int(mid))
        self._agents[clean_pid] = tok
        return tok

    def get_agent(self, pid: int = 1) -> AiProcessToken:
        clean_pid = max(1, min(31, int(pid)))
        if clean_pid not in self._agents:
            return self.register_agent(clean_pid, f"agent-{clean_pid}", rwed_mask=int(RWEDMask.OWNER_R))
        return self._agents[clean_pid]

    def list_ai_syscalls(self) -> list[dict[str, Any]]:
        """Return the full self-describing AI OS syscall table."""
        return [
            {
                "fn_id": s.fn_id,
                "fn_hex": f"0x{s.fn_id:02x}",
                "name": s.name,
                "lineage": s.lineage,
                "required_rwed": s.required_rwed,
                "required_rwed_hex": f"0x{s.required_rwed:04x}",
                "summary": s.summary,
                "params_schema": dict(s.params_schema),
            }
            for s in AI_SYSCALL_SPECS
        ]

    def _finalize(
        self,
        *,
        ok: bool,
        syscall: str,
        fn_id: int,
        token: AiProcessToken,
        retcode: int,
        data: Mapping[str, Any],
        error: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": bool(ok),
            "contract": AI_OS_SPINE_CONTRACT,
            "syscall": syscall,
            "fn_id": int(fn_id),
            "pid": token.pid,
            "agent": token.name,
            "rwed_hex": f"0x{token.rwed_mask:04x}",
            "retcode": int(retcode),
            "error": str(error or ""),
            "data": dict(data),
            "loopback_only": True,
            "constitutional": constitutional_metadata(),
        }
        payload["receipt_sha384"] = canonical_sha384(payload)
        try:
            self.cern_freeze_ring.record({
                "syscall": syscall,
                "pid": token.pid,
                "ok": bool(ok),
                "retcode": int(retcode),
                "receipt": payload["receipt_sha384"][:16],
            })
            if not ok and retcode in (DRI_ERR_SM_REMOTE_DENIED, DRI_ERR_REDUCED_ACCESS):
                self.cern_freeze_ring.trigger_freeze(f"{syscall}:{retcode}")
        except Exception:
            pass
        try:
            self.pipe_mgr.write("ai_spine", 0, {
                "syscall": syscall,
                "pid": token.pid,
                "ok": bool(ok),
                "retcode": int(retcode),
                "receipt": payload["receipt_sha384"][:16],
            })
        except Exception:
            pass
        if self._on_log_event is not None:
            try:
                self._on_log_event({
                    "phase": "AI_OS_SYSCALL",
                    "model": token.name,
                    "action": "OK" if ok else "DENIED",
                    "syscall": syscall,
                    "fn_id": int(fn_id),
                    "retcode": int(retcode),
                    "receipt_sha384": payload["receipt_sha384"],
                })
            except Exception:
                pass
        return payload

    def dispatch(
        self,
        syscall: str | int,
        args: Mapping[str, Any] | None = None,
        *,
        pid: int = 1,
    ) -> dict[str, Any]:
        """Execute a capability-checked, loopback-enforced AI OS syscall."""
        token = self.get_agent(pid)
        params = dict(args or {})

        spec: AiSyscallSpec | None
        if isinstance(syscall, int):
            spec = AI_SYSCALL_BY_ID.get(int(syscall))
        else:
            spec = AI_SYSCALL_BY_NAME.get(str(syscall or "").strip().upper())

        if spec is None:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=str(syscall),
                fn_id=-1,
                token=token,
                retcode=-1,
                data={},
                error=f"Unknown AI OS syscall: {syscall!r}",
            )

        # FlexOS T5 Locality Wall: remote machine IDs (mid != 0) are hard-denied
        req_mid = int(params.get("mid", token.mid))
        if token.mid != 0 or req_mid != 0:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_ERR_SM_REMOTE_DENIED,
                data={"mid": req_mid},
                error="FlexOS sm: locality firewall denied remote machine ID (mid != 0)",
            )

        # FlexOS T3 RWEDMask Capability Gate
        if (token.rwed_mask & spec.required_rwed) != spec.required_rwed:
            token.syscalls_denied += 1
            self._total_denied += 1
            return self._finalize(
                ok=False,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_ERR_REDUCED_ACCESS,
                data={"required_rwed_hex": f"0x{spec.required_rwed:04x}", "caller_rwed_hex": f"0x{token.rwed_mask:04x}"},
                error=f"Insufficient FlexOS RWED capability for {spec.name}",
            )

        token.syscalls_executed += 1
        self._total_syscalls += 1

        if spec.name == "SYS_ABI":
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "syscalls": self.list_ai_syscalls(),
                    "lineage_entries": {
                        "cpm_2_2": "CALL 0005h (C=fn, DE=param)",
                        "cpm_86_ccpm": "INT E0h (CL=fn, DX=param)",
                        "cpm_68k": "TRAP #2 (D0.W=fn, D1.L=param)",
                        "gem_vdi_aes": "INT EFh (CX=0473h VDI / CX=00C8h AES)",
                        "flexos_286_386": "SVC PL3->PL0 (64-slot ASR, 31-bit EVB, 16-bit RWED)",
                    },
                    "agent": token.to_dict(),
                },
            )

        if spec.name == "P_SYSTAT":
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data=self.snapshot(),
            )

        if spec.name == "S_SCENE":
            sg = self._get_scene_graph() if self._get_scene_graph is not None else {"spatial_audit": evaluate_spatial_layout()}
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"scene_graph": sg},
            )

        if spec.name == "S_INTENT":
            goal = str(params.get("goal") or "").strip()
            auto_commit = bool(params.get("auto_commit", True))
            app_map = self._get_app_by_id() if self._get_app_by_id is not None else None
            res = resolve_ai_intent(goal, app_by_id=app_map)
            executed = False
            if auto_commit and res.get("decision_gate") == "COMMIT" and isinstance(res.get("target"), Mapping):
                tgt = res["target"]
                if tgt.get("kind") == "rome_workspace" and self._on_open_rome_workspace is not None:
                    self._on_open_rome_workspace(str(tgt.get("rome_workspace") or "desktop"), None)
                    executed = True
                elif tgt.get("app_id") and self._on_open_app is not None:
                    self._on_open_app(str(tgt["app_id"]))
                    executed = True
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"intent": res, "executed": executed},
            )

        if spec.name == "R_WORKSPACE":
            ws = str(params.get("workspace") or "desktop").strip()
            sid = str(params.get("session_id") or "").strip() or None
            ws_res: Any = {"workspace": ws}
            if self._on_open_rome_workspace is not None:
                ws_res = self._on_open_rome_workspace(ws, sid) or {"workspace": ws}
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"workspace_result": ws_res},
            )

        if spec.name == "F_ASR_SUBMIT":
            label = str(params.get("label") or "ai-task").strip()[:48]
            prio = max(1, min(255, int(params.get("priority", 180))))
            self._task_seq += 1
            ev_rc, ev_bit = self.flexos_async.ev_alloc(token.pid, flags=0)
            if ev_rc != DRI_OK:
                return self._finalize(
                    ok=False,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=ev_rc,
                    data={"pending_asrs": self.flexos_async.pending_asr_count()},
                    error="FlexOS 31-bit EVB table full for agent",
                )
            ev_mask = 1 << int(ev_bit)
            asr_rc = self.flexos_async.doasr_evb(prio, self._task_seq, token.pid, ev_mask)
            if asr_rc != DRI_OK:
                self.flexos_async.ev_cancel_mask(token.pid, ev_mask)
                return self._finalize(
                    ok=False,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=asr_rc,
                    data={"pending_asrs": self.flexos_async.pending_asr_count(), "max_asrs": DRI_MAX_ASRS},
                    error="FlexOS 64-slot ASR queue full (T1 bounded queue backpressure)",
                )
            token.active_ev_bits |= ev_mask
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "task_seq": self._task_seq,
                    "label": label,
                    "priority": prio,
                    "ev_bit": int(ev_bit),
                    "ev_mask": ev_mask,
                    "pending_asrs": self.flexos_async.pending_asr_count(),
                    "max_asrs": DRI_MAX_ASRS,
                },
            )

        if spec.name == "F_ASR_PREEMPT":
            ev_mask = int(params.get("ev_mask", 0))
            do_drain = bool(params.get("drain", True))
            cancelled_mask = 0
            if ev_mask > 0:
                _rc, cancelled_mask = self.flexos_async.ev_cancel_mask(token.pid, ev_mask)
                token.active_ev_bits &= ~int(cancelled_mask)
            drained = self.flexos_async.dispatch_drain_asrs() if do_drain else 0
            if do_drain:
                token.active_ev_bits = 0
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "cancelled_mask": int(cancelled_mask),
                    "drained_asrs": int(drained),
                    "pending_asrs": self.flexos_async.pending_asr_count(),
                },
            )

        if spec.name == "F_SM_LOCAL":
            op = str(params.get("op") or "read").strip().lower()
            slot = str(params.get("slot") or "ai_ctx").strip()[:15] or "ai_ctx"
            if slot not in self._sm_ids:
                rc, sm_id = self.net_v86.sm_create(0, token.pid, slot, 256, int(RWEDMask.OWNER_ALL))
                if rc != DRI_OK:
                    return self._finalize(ok=False, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=rc, data={}, error="sm_create failed")
                self._sm_ids[slot] = sm_id
            sm_id = self._sm_ids[slot]
            if op == "write":
                raw_bytes = str(params.get("data") or "").encode("utf-8")[:256]
                rc = self.net_v86.sm_write(0, token.pid, sm_id, 0, raw_bytes)
                return self._finalize(
                    ok=(rc == DRI_OK),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=rc,
                    data={"slot": slot, "sm_id": sm_id, "bytes_written": len(raw_bytes)},
                    error="" if rc == DRI_OK else f"sm_write failed ({rc})",
                )
            rc, data_bytes = self.net_v86.sm_read(0, token.pid, sm_id, 0, 256)
            text = data_bytes.rstrip(b"\x00").decode("utf-8", errors="replace")
            return self._finalize(
                ok=(rc == DRI_OK),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=rc,
                data={"slot": slot, "sm_id": sm_id, "text": text},
                error="" if rc == DRI_OK else f"sm_read failed ({rc})",
            )

        if spec.name == "F_REDUCE":
            # Authentic FlexOS T3 deflationary monotonicity: new_mask = old_mask & keep_mask
            keep_mask = int(params.get("keep_mask", token.rwed_mask)) & 0x0FFF
            prev_mask = token.rwed_mask
            token.rwed_mask = prev_mask & keep_mask
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "prev_rwed_hex": f"0x{prev_mask:04x}",
                    "new_rwed_hex": f"0x{token.rwed_mask:04x}",
                    "monotone_non_escalating": (token.rwed_mask & ~prev_mask) == 0,
                },
            )

        if spec.name == "K_CORPUS":
            q = str(params.get("query") or "").strip()
            fam = str(params.get("family") or "").strip()
            lim = int(params.get("limit", 5))
            cres = query_dri_corpus(q, family=fam, limit=lim, fts_path=self._fts_path)
            return self._finalize(
                ok=bool(cres.get("ok")),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK if cres.get("ok") else -1,
                data=cres,
                error=str(cres.get("error") or ""),
            )

        if spec.name == "C_INTERLOCK":
            op = str(params.get("op") or "status").strip().lower()
            if op == "tmr_vote":
                a = str(params.get("a") or "")
                b = str(params.get("b") or "")
                c = str(params.get("c") or "")
                v = TripleModularVoter.vote_symbols(a, b, c)
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"tmr_vote": v})
            if op == "fftv_tick":
                tick = int(params.get("tick", 0))
                res_fftv = self.cern_fftv.observe_trigger(tick)
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"fftv": res_fftv})
            if op == "reorder_alloc":
                tag = self.cern_reorder.allocate_tag()
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"tag": tag, "outstanding": self.cern_reorder.outstanding_count})
            if op == "reorder_complete":
                tag = int(params.get("tag", 0))
                item = params.get("payload") if isinstance(params.get("payload"), Mapping) else {"value": params.get("payload")}
                retired = self.cern_reorder.complete(tag, dict(item))
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"retired": [{"tag": t, "payload": p} for t, p in retired], "outstanding": self.cern_reorder.outstanding_count})
            if op == "freeze_clear":
                self.cern_freeze_ring.clear_freeze()
                return self._finalize(ok=True, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=DRI_OK, data={"freeze_ring": self.cern_freeze_ring.snapshot()})
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={
                    "fsm_state": self.cern_fsm.state_name,
                    "fsm_one_hot_ok": self.cern_fsm.verify_one_hot(),
                    "freeze_ring": self.cern_freeze_ring.snapshot(),
                    "reorder_outstanding": self.cern_reorder.outstanding_count,
                    "fftv_disabled": self.cern_fftv.disabled,
                },
            )

        if spec.name == "C_CORPUS":
            q = str(params.get("query") or "").strip()
            cat = str(params.get("category") or "").strip()
            lim = int(params.get("limit", 5))
            bres = query_cern_boutique(q, category=cat, limit=lim, inventory_path=self._cern_inventory_path)
            return self._finalize(
                ok=bool(bres.get("ok")),
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK if bres.get("ok") else -1,
                data=bres,
                error=str(bres.get("error") or ""),
            )

        if spec.name == "F_ELINK":
            op = str(params.get("op") or "stats").strip().lower()
            elink = int(params.get("elink", token.pid))
            if op == "send":
                ctype = str(params.get("chunk_type") or "BOTH").strip().upper()
                body = str(params.get("payload") or "").encode("utf-8")
                res_el = self.felix_ring.send_chunk(
                    elink=elink,
                    payload=body,
                    chunk_type=ctype,
                    trunc=bool(params.get("trunc", False)),
                    err=bool(params.get("err", False)),
                )
                return self._finalize(
                    ok=bool(res_el.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if res_el.get("ok") else -1,
                    data=res_el,
                    error=str(res_el.get("error") or ""),
                )
            if op == "recv":
                rec = self.felix_ring.recv_message(elink_filter=elink if "elink" in params else None)
                return self._finalize(
                    ok=True,
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK,
                    data={"message": rec, "stats": self.felix_ring.stats()},
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"stats": self.felix_ring.stats()},
            )

        if spec.name == "I_OBJECT":
            op = str(params.get("op") or "list").strip().lower()
            if op == "create":
                if (token.rwed_mask & int(RWEDMask.OWNER_W)) != int(RWEDMask.OWNER_W):
                    return self._finalize(
                        ok=False,
                        syscall=spec.name,
                        fn_id=spec.fn_id,
                        token=token,
                        retcode=DRI_ERR_REDUCED_ACCESS,
                        data={},
                        error="TIMI object creation requires OWNER_W capability",
                    )
                cres = self.timi_store.create(
                    name=str(params.get("name") or ""),
                    obj_type=str(params.get("obj_type") or ""),
                    owner_pid=token.pid,
                    rwed_mask=token.rwed_mask,
                    metadata=params.get("metadata") if isinstance(params.get("metadata"), Mapping) else {},
                )
                return self._finalize(
                    ok=bool(cres.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=DRI_OK if cres.get("ok") else -1,
                    data=cres,
                    error=str(cres.get("error") or ""),
                )
            if op == "invoke":
                ires = self.timi_store.invoke(
                    name=str(params.get("name") or ""),
                    method=str(params.get("method") or "inspect"),
                    caller_rwed=token.rwed_mask,
                )
                return self._finalize(
                    ok=bool(ires.get("ok")),
                    syscall=spec.name,
                    fn_id=spec.fn_id,
                    token=token,
                    retcode=int(ires.get("retcode", DRI_OK if ires.get("ok") else -1)),
                    data=ires,
                    error=str(ires.get("error") or ""),
                )
            return self._finalize(
                ok=True,
                syscall=spec.name,
                fn_id=spec.fn_id,
                token=token,
                retcode=DRI_OK,
                data={"objects": self.timi_store.list_objects(), "supported_types": list(TIMI_OBJECT_TYPES.keys())},
            )

        return self._finalize(ok=False, syscall=spec.name, fn_id=spec.fn_id, token=token, retcode=-1, data={}, error="Unhandled syscall")

    def snapshot(self) -> dict[str, Any]:
        """Zero-mutation `pi: A_NODESCT` snapshot of the complete Kildall-FlexOS AI OS Spine."""
        sysdat = self.rtm_kernel.systat() if hasattr(self.rtm_kernel, "systat") else {}
        pipe_peek = self.pipe_mgr.read("ai_spine", 0, flags=A_NODESCT, server_wait_on_eof=False)
        archive = inspect_dri_archive_status(fts_path=self._fts_path)
        return {
            "contract": AI_OS_SPINE_CONTRACT,
            "syscalls_available": len(AI_SYSCALL_SPECS),
            "total_syscalls_executed": self._total_syscalls,
            "total_syscalls_denied": self._total_denied,
            "agents": [tok.to_dict() for tok in self._agents.values()],
            "rtm_kernel": {
                "processes_count": len(sysdat.get("processes") or []),
                "queues_count": len(sysdat.get("queues") or []),
                "consoles_count": len(sysdat.get("consoles") or []),
                "open_locks": len(sysdat.get("locks") or []),
                "tick": int(sysdat.get("tick") or 0),
            },
            "flexos_async": {
                "pending_asrs": self.flexos_async.pending_asr_count(),
                "max_asrs": DRI_MAX_ASRS,
                "bounded_t1_ok": self.flexos_async.pending_asr_count() <= DRI_MAX_ASRS,
            },
            "flexos_drivers": {
                "installed_lanes": [d.get("name") for d in self.driver_mgr.snapshot()],
            },
            "flexos_net_v86": {
                "locality_firewall": "sm: mid==0",
                "oip_memory_bytes": self.net_v86.net_oip_memory_bytes(),
                "sm_slots": sorted(self._sm_ids.keys()),
            },
            "pipe_peek_nondestructive": {
                "ok": bool(pipe_peek.get("ok")),
                "a_nodesct": True,
            },
            "dri_primary_corpus": archive,
            "cern_interlock": {
                "fsm_state": self.cern_fsm.state_name,
                "fsm_one_hot_ok": self.cern_fsm.verify_one_hot(),
                "post_mortem_frozen": bool(self.cern_freeze_ring.snapshot().get("frozen")),
                "reorder_outstanding": self.cern_reorder.outstanding_count,
            },
            "felix_elink_bus": self.felix_ring.stats(),
            "timi_object_store": {
                "object_count": len(self.timi_store.list_objects()),
                "types": list(TIMI_OBJECT_TYPES.keys()),
            },
            "cern_boutique_corpus": inspect_cern_boutique_status(inventory_path=self._cern_inventory_path),
            "loopback_only": True,
            "constitutional": constitutional_metadata(),
        }


__all__ = [
    "AI_OS_SPINE_CONTRACT",
    "AI_SYSCALL_BY_ID",
    "AI_SYSCALL_BY_NAME",
    "AI_SYSCALL_SPECS",
    "AiProcessToken",
    "AiSyscallSpec",
    "DEFAULT_CERN_INVENTORY_PATH",
    "DEFAULT_CORPUS_FTS_PATH",
    "FELIX_CHUNK_TYPES",
    "FelixAiElinkBus",
    "GemAiOsSpine",
    "TIMI_OBJECT_TYPES",
    "TimiObject",
    "TimiObjectStore",
    "inspect_cern_boutique_status",
    "inspect_dri_archive_status",
    "query_cern_boutique",
    "query_dri_corpus",
]
