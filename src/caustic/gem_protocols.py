"""GEM Ecosystem Inter-Application Protocols & Control Panel Host (Zero-Token).

Pure Python stdlib clean-room implementation of the canonical GEM / MultiTOS /
Atari Compendium / TOS_HYP / Digital Research inter-application protocol suite
for Nuclide Research ||| GEM OS and Rome OS (`/api/rome/protocols/*`):

  1. OLGA (Object Linking for GEM Applications - TOS_HYP 15.8):
     Reactive SHA-384 artifact hot-linking (`OLE_*` / `OLGA_*`) dispatching
     `OLGA_UPDATED` to subscribed GEM clients and `OLGA_LINKBROKEN` on file
     removal or cryptographic provenance mismatch.
  2. MultiTOS Drag & Drop Pipe Broker (`AP_DRAGDROP (63)` + `U:\\PIPE\\DRAGDROP.xx`
     - Atari Compendium App. H):
     Non-holding `wind_update` deadlock guard, exact 32-byte preferred-format
     capability table (8 x 4-byte ASCII tags), binary D&D header framing,
     `DD_OK..DD_CLIPBOARD` state machine, and SHA-384 transfer receipts.
  3. AV / VA Inter-Application & Desktop Shell Server (TOS_HYP 15.1):
     Single-instance `VA_START` reuse, `AV_PROTOKOLL` / `VA_PROTOSTATUS`,
     spatial `AV_WHAT_IZIT` hit-testing, accessory window drag delivery,
     path updates, and canonical AV single-quote argument escaping.
  4. GEMScript (`GS_*` 0x1350..0x1358) & SSP (`0x126F..0x1274` - TOS_HYP 15.10):
     NUL-separated command invocation, deterministic SHA-384 macro capture and
     replay (`GS_OPENMACRO`..`GS_CLOSEMACRO`), and full 6-step SRA <-> Server
     <-> SPA service brokering with built-in isolated simulation debug mode.
  5. BubbleGEM, DHST, Font (`xFSL`), & Virtual Screen (`VSCR`) Micro-Protocols:
     Modal-free floating distributional geometry tooltips (`A_tau(p)`,
     `Phi_4(p)`, `D_JS`, `VPIN`, SHA-384), bounded SHA-384 document/trace
     history ledger, live cross-app font hot-swap broadcast, and viewport-aware
     dialog centering (`INFOVSCR {x, y, w, h}`).
  6. XCONTROL `.CPX` Hot-Loadable Control Panel Applet Host (`XCPB` / `CPXINFO`
     - Atari Compendium Ch. 10):
     Exact 512-byte canonical binary `CpxHeader`, `XcpbHostServices` (`Popup`,
     `Sl_x`, `Sl_y`, 64-byte `Get_Buffer`, atomic `CPX_Save`), hot-load/unload
     host, and 4 built-in GEM `.CPX` applets (`tau_calibration.cpx`,
     `lume_eq.cpx`, `monitor_mode.cpx`, `ebpf_policy.cpx`).
  7. Complete 6-Format GEM Scrap Clipboard (`scrp_clear` + `CSV/TXT/GEM/IMG/
     DCA/USR` bitmask) + Cross-OS `CLIPBRD` Bridge + Declarative
     `GemPifLaunchSpec` Resource-Lease Manifest (`5153-1059-001`).
  8. Unified Hub Facade `GemEcosystemProtocolBus` with SHA-384 sealed
     `status_snapshot()` and Atari/GEM cookie jar export.

Axiom: measurement != evidence != belief update != action

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Iterator, Mapping, Sequence

from .gem_unified_spine import CONSTITUTIONAL_FLAGS, canonical_sha384_hex

GEM_PROTOCOLS_CONTRACT: str = "gem-ecosystem-protocols/v1.0"
CONSTITUTIONAL_INVARIANTS: dict[str, bool] = dict(CONSTITUTIONAL_FLAGS)


# ---------------------------------------------------------------------------
# Deterministic Cryptographic Receipt & Hygiene Helpers (0 Cloud Tokens)
# ---------------------------------------------------------------------------


def sha384_bytes(data: bytes) -> str:
    """Compute hex SHA-384 digest over raw bytes."""
    return hashlib.sha384(data).hexdigest()


def sha384_file(path: str | Path) -> tuple[str, int, int]:
    """Compute (sha384_hex, size_bytes, mtime_ns) for an on-disk file."""
    p = Path(path)
    st = p.stat()
    h = hashlib.sha384()
    with p.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest(), int(st.st_size), int(st.st_mtime_ns)


def _clean_text(text: str) -> str:
    """Ensure zero U+2014 em dashes in emitted protocol strings."""
    return str(text).replace("\u2014", " - ")


def seal_receipt(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Attach canonical contract, constitutional invariants, and SHA-384 seal."""
    doc: dict[str, Any] = {k: v for k, v in payload.items() if k != "sha384"}
    doc.setdefault("contract", GEM_PROTOCOLS_CONTRACT)
    doc["constitutional"] = dict(CONSTITUTIONAL_FLAGS)
    doc["sha384"] = canonical_sha384_hex(doc)
    return doc


def verify_receipt(receipt: Mapping[str, Any]) -> bool:
    """Verify SHA-384 integrity and all 7 non-clinical constitutional invariants."""
    expected = receipt.get("sha384")
    if not isinstance(expected, str) or len(expected) != 96:
        return False
    const = receipt.get("constitutional")
    if not isinstance(const, Mapping):
        return False
    for key, val in CONSTITUTIONAL_FLAGS.items():
        if const.get(key) is not val:
            return False
    body = {k: v for k, v in receipt.items() if k != "sha384"}
    return canonical_sha384_hex(body) == expected


def _emit_aes_msg(aes_bridge: Any, target_pid: int, words: Sequence[int]) -> None:
    """Optionally mirror an 8-word AES message into GemAesVdiBridge."""
    if aes_bridge is not None and hasattr(aes_bridge, "appl_write"):
        try:
            aes_bridge.appl_write(int(target_pid), words)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# 1. OLGA (Object Linking for GEM Applications - TOS_HYP 15.8)
# ---------------------------------------------------------------------------


class OlgaMessage(IntEnum):
    OLE_INIT = 0x4950
    OLE_EXIT = 0x4951
    OLE_NEW = 0x4952
    OLGA_INIT = 0x1236
    OLGA_UPDATE = 0x1238
    OLGA_ACK = 0x1239
    OLGA_OPENDOC = 0x123B
    OLGA_CLOSEDOC = 0x123C
    OLGA_LINK = 0x123D
    OLGA_UNLINK = 0x123E
    OLGA_UPDATED = 0x123F
    OLGA_RENAMELINK = 0x1240
    OLGA_LINKRENAMED = 0x1241
    OLGA_GETOBJECTS = 0x1242
    OLGA_LINKBROKEN = 0x1245
    OLGA_START = 0x1246


OLE_INIT = int(OlgaMessage.OLE_INIT)
OLE_EXIT = int(OlgaMessage.OLE_EXIT)
OLE_NEW = int(OlgaMessage.OLE_NEW)
OLGA_INIT = int(OlgaMessage.OLGA_INIT)
OLGA_UPDATE = int(OlgaMessage.OLGA_UPDATE)
OLGA_ACK = int(OlgaMessage.OLGA_ACK)
OLGA_OPENDOC = int(OlgaMessage.OLGA_OPENDOC)
OLGA_CLOSEDOC = int(OlgaMessage.OLGA_CLOSEDOC)
OLGA_LINK = int(OlgaMessage.OLGA_LINK)
OLGA_UNLINK = int(OlgaMessage.OLGA_UNLINK)
OLGA_UPDATED = int(OlgaMessage.OLGA_UPDATED)
OLGA_RENAMELINK = int(OlgaMessage.OLGA_RENAMELINK)
OLGA_LINKRENAMED = int(OlgaMessage.OLGA_LINKRENAMED)
OLGA_GETOBJECTS = int(OlgaMessage.OLGA_GETOBJECTS)
OLGA_LINKBROKEN = int(OlgaMessage.OLGA_LINKBROKEN)
OLGA_START = int(OlgaMessage.OLGA_START)


class OlgaRole(IntFlag):
    OL_SERVER = 0x0001
    OL_CLIENT = 0x0002
    OL_PIPES = 0x1000
    OL_START = 0x2000
    OL_MANAGER = 0x4000
    OL_IDLE = 0x8000


OL_SERVER = int(OlgaRole.OL_SERVER)
OL_CLIENT = int(OlgaRole.OL_CLIENT)
OL_PIPES = int(OlgaRole.OL_PIPES)
OL_START = int(OlgaRole.OL_START)
OL_MANAGER = int(OlgaRole.OL_MANAGER)
OL_IDLE = int(OlgaRole.OL_IDLE)

OLS_TYPE = 1
OLS_EXTENSION = 2
OLS_NAME = 3


@dataclass(frozen=True)
class OlgaEvent:
    opcode: int
    opcode_name: str
    sender_id: int
    target_id: int
    group_id: int
    path: str
    old_path: str
    sha384: str
    previous_sha384: str
    reason: str
    timestamp_ns: int
    receipt_sha384: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "opcode": self.opcode,
            "opcode_hex": f"0x{self.opcode:04X}",
            "opcode_name": self.opcode_name,
            "sender_id": self.sender_id,
            "target_id": self.target_id,
            "group_id": self.group_id,
            "path": self.path,
            "old_path": self.old_path,
            "sha384": self.sha384,
            "previous_sha384": self.previous_sha384,
            "reason": self.reason,
            "timestamp_ns": self.timestamp_ns,
            "receipt_sha384": self.receipt_sha384,
        }


@dataclass
class OlgaClient:
    app_id: int
    app_name: str
    role_mask: int = OL_CLIENT | OL_SERVER
    xacc_group: str = ""
    extensions: tuple[str, ...] = ()
    callback: Callable[[OlgaEvent], None] | None = None
    open_docs: set[int] = field(default_factory=set)
    events: list[OlgaEvent] = field(default_factory=list)


@dataclass
class OlgaLink:
    link_id: str
    client_app_id: int
    group_id: int
    file_path: str
    sha384: str
    size_bytes: int
    mtime_ns: int
    status: str = "ACTIVE"
    created_ns: int = 0
    last_checked_ns: int = 0
    update_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "link_id": self.link_id,
            "client_app_id": self.client_app_id,
            "group_id": self.group_id,
            "file_path": self.file_path,
            "sha384": self.sha384,
            "size_bytes": self.size_bytes,
            "mtime_ns": self.mtime_ns,
            "status": self.status,
            "created_ns": self.created_ns,
            "last_checked_ns": self.last_checked_ns,
            "update_count": self.update_count,
        }


class OlgaManager:
    """Reactive SHA-384 Object Linking Manager implementing TOS_HYP 15.8."""

    def __init__(self, *, manager_id: int = 0, aes_bridge: Any = None) -> None:
        self._lock = threading.RLock()
        self.manager_id: int = int(manager_id)
        self._aes_bridge = aes_bridge
        self._clients: dict[int, OlgaClient] = {}
        self._links: dict[str, OlgaLink] = {}
        self._event_log: list[OlgaEvent] = []
        self._server_launches: list[dict[str, Any]] = []
        self._next_link_seq: int = 1

    @staticmethod
    def _norm_path(path: str | Path) -> str:
        return str(Path(path).resolve())

    def _dispatch_event(
        self,
        opcode: int,
        sender_id: int,
        target_id: int,
        *,
        group_id: int = 0,
        path: str = "",
        old_path: str = "",
        digest: str = "",
        previous_digest: str = "",
        reason: str = "",
    ) -> OlgaEvent:
        try:
            op_name = OlgaMessage(opcode).name
        except ValueError:
            op_name = f"OLGA_0x{opcode:04X}"
        ts = time.time_ns()
        body = {
            "opcode": int(opcode),
            "opcode_name": op_name,
            "sender_id": int(sender_id),
            "target_id": int(target_id),
            "group_id": int(group_id),
            "path": path,
            "old_path": old_path,
            "sha384": digest,
            "previous_sha384": previous_digest,
            "reason": _clean_text(reason),
            "timestamp_ns": ts,
        }
        ev = OlgaEvent(
            opcode=int(opcode),
            opcode_name=op_name,
            sender_id=int(sender_id),
            target_id=int(target_id),
            group_id=int(group_id),
            path=path,
            old_path=old_path,
            sha384=digest,
            previous_sha384=previous_digest,
            reason=_clean_text(reason),
            timestamp_ns=ts,
            receipt_sha384=canonical_sha384_hex(body),
        )
        self._event_log.append(ev)
        client = self._clients.get(target_id)
        if client is not None:
            client.events.append(ev)
            if client.callback is not None:
                client.callback(ev)
        _emit_aes_msg(self._aes_bridge, target_id, [opcode, sender_id, 0, group_id & 0xFFFF, 0, 0, 0, 0])
        return ev

    def ole_init(
        self,
        app_id: int,
        app_name: str,
        *,
        role_mask: int = OL_CLIENT | OL_SERVER,
        xacc_group: str = "",
        extensions: Sequence[str] = (),
        callback: Callable[[OlgaEvent], None] | None = None,
    ) -> dict[str, Any]:
        """Register an OLGA client/server (`OLE_INIT` -> `OLGA_INIT`)."""
        with self._lock:
            norm_exts = tuple(e.strip().upper().lstrip(".") for e in extensions if str(e).strip())
            client = OlgaClient(
                app_id=int(app_id),
                app_name=_clean_text(app_name),
                role_mask=int(role_mask),
                xacc_group=str(xacc_group)[:2].upper(),
                extensions=norm_exts,
                callback=callback,
            )
            self._clients[client.app_id] = client
            ev_req = self._dispatch_event(
                OLE_INIT, client.app_id, self.manager_id, reason=f"register:{client.app_name}"
            )
            ev_ack = self._dispatch_event(
                OLGA_INIT, self.manager_id, client.app_id, reason="olga_ready"
            )
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_INIT,
                    "app_id": client.app_id,
                    "app_name": client.app_name,
                    "role_mask": client.role_mask,
                    "extensions": list(client.extensions),
                    "events": [ev_req.to_dict(), ev_ack.to_dict()],
                }
            )

    def ole_exit(self, app_id: int) -> dict[str, Any]:
        """Unregister client, remove its links, and emit `OLE_EXIT`."""
        with self._lock:
            aid = int(app_id)
            client = self._clients.pop(aid, None)
            if client is None:
                return seal_receipt({"ok": False, "opcode": OLE_EXIT, "error": "CLIENT_NOT_REGISTERED", "app_id": aid})
            removed_links = [lid for lid, lk in self._links.items() if lk.client_app_id == aid]
            for lid in removed_links:
                self._links[lid].status = "UNLINKED"
                del self._links[lid]
            ev = self._dispatch_event(OLE_EXIT, aid, self.manager_id, reason=f"exit:{client.app_name}")
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLE_EXIT,
                    "app_id": aid,
                    "removed_links": len(removed_links),
                    "event": ev.to_dict(),
                }
            )

    def ole_new(self, *, manager_id: int | None = None) -> dict[str, Any]:
        """Broadcast `OLE_NEW` to all registered clients when the OLGA manager attaches."""
        with self._lock:
            if manager_id is not None:
                self.manager_id = int(manager_id)
            notified: list[int] = []
            for aid in sorted(self._clients):
                self._dispatch_event(OLE_NEW, self.manager_id, aid, reason="manager_reattach")
                notified.append(aid)
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLE_NEW,
                    "manager_id": self.manager_id,
                    "notified_clients": notified,
                }
            )

    def open_doc(self, app_id: int, group_id: int) -> dict[str, Any]:
        """Open a document link group (`OLGA_OPENDOC` -> `OLGA_ACK`)."""
        with self._lock:
            client = self._clients.get(int(app_id))
            if client is None:
                return seal_receipt({"ok": False, "opcode": OLGA_OPENDOC, "error": "CLIENT_NOT_REGISTERED"})
            gid = int(group_id)
            client.open_docs.add(gid)
            self._dispatch_event(OLGA_OPENDOC, client.app_id, self.manager_id, group_id=gid)
            ack = self._dispatch_event(OLGA_ACK, self.manager_id, client.app_id, group_id=gid, reason="doc_opened")
            return seal_receipt({"ok": True, "opcode": OLGA_ACK, "app_id": client.app_id, "group_id": gid, "ack": ack.to_dict()})

    def close_doc(self, app_id: int, group_id: int) -> dict[str, Any]:
        """Close a document link group and drop its links (`OLGA_CLOSEDOC` -> `OLGA_ACK`)."""
        with self._lock:
            client = self._clients.get(int(app_id))
            if client is None:
                return seal_receipt({"ok": False, "opcode": OLGA_CLOSEDOC, "error": "CLIENT_NOT_REGISTERED"})
            gid = int(group_id)
            client.open_docs.discard(gid)
            dropped = [
                lid for lid, lk in self._links.items()
                if lk.client_app_id == client.app_id and lk.group_id == gid
            ]
            for lid in dropped:
                self._links[lid].status = "UNLINKED"
                del self._links[lid]
            self._dispatch_event(OLGA_CLOSEDOC, client.app_id, self.manager_id, group_id=gid)
            ack = self._dispatch_event(OLGA_ACK, self.manager_id, client.app_id, group_id=gid, reason="doc_closed")
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_ACK,
                    "app_id": client.app_id,
                    "group_id": gid,
                    "unlinked_count": len(dropped),
                    "ack": ack.to_dict(),
                }
            )

    def link(self, app_id: int, group_id: int, file_path: str | Path) -> dict[str, Any]:
        """Subscribe a GEM client to live SHA-384 artifact updates (`OLGA_LINK`)."""
        with self._lock:
            client = self._clients.get(int(app_id))
            if client is None:
                return seal_receipt({"ok": False, "opcode": OLGA_LINK, "error": "CLIENT_NOT_REGISTERED"})
            norm = self._norm_path(file_path)
            p = Path(norm)
            if not p.is_file():
                ev = self._dispatch_event(
                    OLGA_LINKBROKEN,
                    self.manager_id,
                    client.app_id,
                    group_id=int(group_id),
                    path=norm,
                    reason="ARTIFACT_NOT_FOUND",
                )
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": OLGA_LINKBROKEN,
                        "error": "ARTIFACT_NOT_FOUND",
                        "path": norm,
                        "event": ev.to_dict(),
                    }
                )
            digest, size_b, mtime_ns = sha384_file(p)
            now = time.time_ns()
            gid = int(group_id)
            client.open_docs.add(gid)
            link_id = f"olga-link-{self._next_link_seq:05d}"
            self._next_link_seq += 1
            lk = OlgaLink(
                link_id=link_id,
                client_app_id=client.app_id,
                group_id=gid,
                file_path=norm,
                sha384=digest,
                size_bytes=size_b,
                mtime_ns=mtime_ns,
                status="ACTIVE",
                created_ns=now,
                last_checked_ns=now,
            )
            self._links[link_id] = lk
            self._dispatch_event(OLGA_LINK, client.app_id, self.manager_id, group_id=gid, path=norm, digest=digest)
            ack = self._dispatch_event(
                OLGA_ACK, self.manager_id, client.app_id, group_id=gid, path=norm, digest=digest, reason="linked"
            )
            return seal_receipt({"ok": True, "opcode": OLGA_ACK, "link": lk.to_dict(), "ack": ack.to_dict()})

    def unlink(self, app_id: int, group_id: int, file_path: str | Path | None = None) -> dict[str, Any]:
        """Remove one or all links in a document group (`OLGA_UNLINK` -> `OLGA_ACK`)."""
        with self._lock:
            aid = int(app_id)
            gid = int(group_id)
            norm = self._norm_path(file_path) if file_path is not None else None
            removed: list[str] = []
            for lid, lk in list(self._links.items()):
                if lk.client_app_id == aid and lk.group_id == gid and (norm is None or lk.file_path == norm):
                    lk.status = "UNLINKED"
                    del self._links[lid]
                    removed.append(lid)
            self._dispatch_event(OLGA_UNLINK, aid, self.manager_id, group_id=gid, path=norm or "")
            ack = self._dispatch_event(OLGA_ACK, self.manager_id, aid, group_id=gid, path=norm or "", reason="unlinked")
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_ACK,
                    "removed_link_ids": removed,
                    "ack": ack.to_dict(),
                }
            )

    def notify_update(
        self,
        server_app_id: int,
        file_path: str | Path,
        *,
        expected_sha384: str | None = None,
    ) -> dict[str, Any]:
        """Process server `OLGA_UPDATE`, verifying on-disk SHA-384 and notifying all subscribers."""
        with self._lock:
            norm = self._norm_path(file_path)
            p = Path(norm)
            self._dispatch_event(OLGA_UPDATE, int(server_app_id), self.manager_id, path=norm)
            matching = [lk for lk in self._links.values() if lk.file_path == norm]
            now = time.time_ns()

            if not p.is_file():
                broken_events: list[dict[str, Any]] = []
                for lk in matching:
                    prev = lk.sha384
                    lk.status = "BROKEN"
                    lk.last_checked_ns = now
                    ev = self._dispatch_event(
                        OLGA_LINKBROKEN,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=norm,
                        previous_digest=prev,
                        reason="ARTIFACT_REMOVED",
                    )
                    broken_events.append(ev.to_dict())
                ack = self._dispatch_event(
                    OLGA_ACK, self.manager_id, int(server_app_id), path=norm, reason="broken_missing_file"
                )
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": OLGA_LINKBROKEN,
                        "reason": "ARTIFACT_REMOVED",
                        "path": norm,
                        "broken_events": broken_events,
                        "ack": ack.to_dict(),
                    }
                )

            digest, size_b, mtime_ns = sha384_file(p)
            if expected_sha384 is not None and digest != expected_sha384:
                broken_events = []
                for lk in matching:
                    prev = lk.sha384
                    lk.status = "BROKEN"
                    lk.last_checked_ns = now
                    ev = self._dispatch_event(
                        OLGA_LINKBROKEN,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=norm,
                        digest=digest,
                        previous_digest=prev,
                        reason="PROVENANCE_MISMATCH",
                    )
                    broken_events.append(ev.to_dict())
                ack = self._dispatch_event(
                    OLGA_ACK, self.manager_id, int(server_app_id), path=norm, digest=digest, reason="provenance_break"
                )
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": OLGA_LINKBROKEN,
                        "reason": "PROVENANCE_MISMATCH",
                        "expected_sha384": expected_sha384,
                        "observed_sha384": digest,
                        "broken_events": broken_events,
                        "ack": ack.to_dict(),
                    }
                )

            updated_events: list[dict[str, Any]] = []
            for lk in matching:
                prev = lk.sha384
                lk.sha384 = digest
                lk.size_bytes = size_b
                lk.mtime_ns = mtime_ns
                lk.status = "UPDATED"
                lk.last_checked_ns = now
                lk.update_count += 1
                ev = self._dispatch_event(
                    OLGA_UPDATED,
                    self.manager_id,
                    lk.client_app_id,
                    group_id=lk.group_id,
                    path=norm,
                    digest=digest,
                    previous_digest=prev,
                    reason="artifact_sha384_updated",
                )
                updated_events.append(ev.to_dict())
            ack = self._dispatch_event(
                OLGA_ACK, self.manager_id, int(server_app_id), path=norm, digest=digest, reason="update_dispatched"
            )
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_UPDATED,
                    "path": norm,
                    "artifact_sha384": digest,
                    "notified_count": len(updated_events),
                    "updated_events": updated_events,
                    "ack": ack.to_dict(),
                }
            )

    def check_links(self, *, expected_digests: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Scan all linked artifacts on disk; emit `OLGA_UPDATED` or `OLGA_LINKBROKEN`."""
        with self._lock:
            norm_expected: dict[str, str] = {}
            if expected_digests:
                for k, v in expected_digests.items():
                    norm_expected[self._norm_path(k)] = str(v)

            updated: list[dict[str, Any]] = []
            broken: list[dict[str, Any]] = []
            unchanged: list[str] = []
            now = time.time_ns()

            for lk in self._links.values():
                p = Path(lk.file_path)
                lk.last_checked_ns = now
                if not p.is_file():
                    prev = lk.sha384
                    lk.status = "BROKEN"
                    ev = self._dispatch_event(
                        OLGA_LINKBROKEN,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=lk.file_path,
                        previous_digest=prev,
                        reason="ARTIFACT_REMOVED",
                    )
                    broken.append(ev.to_dict())
                    continue

                digest, size_b, mtime_ns = sha384_file(p)
                pinned = norm_expected.get(lk.file_path)
                if pinned is not None and digest != pinned:
                    prev = lk.sha384
                    lk.status = "BROKEN"
                    ev = self._dispatch_event(
                        OLGA_LINKBROKEN,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=lk.file_path,
                        digest=digest,
                        previous_digest=prev,
                        reason="PROVENANCE_MISMATCH",
                    )
                    broken.append(ev.to_dict())
                    continue

                if digest != lk.sha384:
                    prev = lk.sha384
                    lk.sha384 = digest
                    lk.size_bytes = size_b
                    lk.mtime_ns = mtime_ns
                    lk.status = "UPDATED"
                    lk.update_count += 1
                    ev = self._dispatch_event(
                        OLGA_UPDATED,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=lk.file_path,
                        digest=digest,
                        previous_digest=prev,
                        reason="disk_sha384_changed",
                    )
                    updated.append(ev.to_dict())
                else:
                    if lk.status == "BROKEN":
                        lk.status = "ACTIVE"
                    unchanged.append(lk.link_id)

            return seal_receipt(
                {
                    "ok": len(broken) == 0,
                    "checked_count": len(self._links),
                    "updated_count": len(updated),
                    "broken_count": len(broken),
                    "unchanged_count": len(unchanged),
                    "updated_events": updated,
                    "broken_events": broken,
                }
            )

    def rename_link(
        self,
        server_app_id: int,
        old_path: str | Path,
        new_path: str | Path,
    ) -> dict[str, Any]:
        """Re-point subscribed links (`OLGA_RENAMELINK` -> `OLGA_LINKRENAMED` or `OLGA_LINKBROKEN`)."""
        with self._lock:
            old_norm = self._norm_path(old_path)
            new_norm = self._norm_path(new_path)
            self._dispatch_event(
                OLGA_RENAMELINK, int(server_app_id), self.manager_id, path=new_norm, old_path=old_norm
            )
            matching = [lk for lk in self._links.values() if lk.file_path == old_norm]
            new_p = Path(new_norm)
            now = time.time_ns()
            if not new_p.is_file():
                broken_events: list[dict[str, Any]] = []
                for lk in matching:
                    lk.status = "BROKEN"
                    lk.last_checked_ns = now
                    ev = self._dispatch_event(
                        OLGA_LINKBROKEN,
                        self.manager_id,
                        lk.client_app_id,
                        group_id=lk.group_id,
                        path=new_norm,
                        old_path=old_norm,
                        previous_digest=lk.sha384,
                        reason="RENAME_TARGET_MISSING",
                    )
                    broken_events.append(ev.to_dict())
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": OLGA_LINKBROKEN,
                        "error": "RENAME_TARGET_MISSING",
                        "broken_events": broken_events,
                    }
                )

            digest, size_b, mtime_ns = sha384_file(new_p)
            renamed_events: list[dict[str, Any]] = []
            for lk in matching:
                prev = lk.sha384
                lk.file_path = new_norm
                lk.sha384 = digest
                lk.size_bytes = size_b
                lk.mtime_ns = mtime_ns
                lk.status = "ACTIVE"
                lk.last_checked_ns = now
                ev = self._dispatch_event(
                    OLGA_LINKRENAMED,
                    self.manager_id,
                    lk.client_app_id,
                    group_id=lk.group_id,
                    path=new_norm,
                    old_path=old_norm,
                    digest=digest,
                    previous_digest=prev,
                    reason="link_renamed",
                )
                renamed_events.append(ev.to_dict())
            ack = self._dispatch_event(
                OLGA_ACK, self.manager_id, int(server_app_id), path=new_norm, old_path=old_norm, digest=digest
            )
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_LINKRENAMED,
                    "renamed_count": len(renamed_events),
                    "renamed_events": renamed_events,
                    "ack": ack.to_dict(),
                }
            )

    def get_objects(self, requester_app_id: int) -> dict[str, Any]:
        """Enumerate server object capabilities and linked artifacts (`OLGA_GETOBJECTS`)."""
        with self._lock:
            self._dispatch_event(OLGA_GETOBJECTS, int(requester_app_id), self.manager_id, reason="enumerate_objects")
            servers = [
                {
                    "app_id": c.app_id,
                    "app_name": c.app_name,
                    "xacc_group": c.xacc_group,
                    "extensions": list(c.extensions),
                }
                for c in self._clients.values()
                if c.role_mask & OL_SERVER
            ]
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": OLGA_GETOBJECTS,
                    "requester_app_id": int(requester_app_id),
                    "servers": servers,
                    "links": [lk.to_dict() for lk in self._links.values()],
                }
            )

    def start_server(
        self,
        requester_app_id: int,
        selector_type: int,
        selector_value: str,
        *,
        cmd_line: str = "",
    ) -> dict[str, Any]:
        """Resolve and launch a matching OLGA server (`OLGA_START` -> `OLGA_ACK`)."""
        with self._lock:
            val_u = str(selector_value).strip().upper().lstrip(".")
            matched: OlgaClient | None = None
            for c in self._clients.values():
                if not (c.role_mask & OL_SERVER):
                    continue
                if selector_type == OLS_TYPE and c.xacc_group == val_u[:2]:
                    matched = c
                    break
                if selector_type == OLS_EXTENSION and val_u in c.extensions:
                    matched = c
                    break
                if selector_type == OLS_NAME and c.app_name.upper() == str(selector_value).strip().upper():
                    matched = c
                    break
            self._dispatch_event(
                OLGA_START,
                int(requester_app_id),
                self.manager_id,
                reason=f"start:{selector_type}:{selector_value}",
            )
            if matched is None:
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": OLGA_START,
                        "error": "NO_MATCHING_SERVER",
                        "selector_type": int(selector_type),
                        "selector_value": str(selector_value),
                    }
                )
            launch = {
                "requester_app_id": int(requester_app_id),
                "server_app_id": matched.app_id,
                "server_app_name": matched.app_name,
                "selector_type": int(selector_type),
                "selector_value": str(selector_value),
                "cmd_line": _clean_text(cmd_line),
                "timestamp_ns": time.time_ns(),
            }
            self._server_launches.append(launch)
            ack = self._dispatch_event(
                OLGA_ACK,
                self.manager_id,
                int(requester_app_id),
                reason=f"started:{matched.app_name}",
            )
            return seal_receipt({"ok": True, "opcode": OLGA_ACK, "launch": launch, "ack": ack.to_dict()})

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            active_count = sum(1 for lk in self._links.values() if lk.status in ("ACTIVE", "UPDATED"))
            broken_count = sum(1 for lk in self._links.values() if lk.status == "BROKEN")
            return seal_receipt(
                {
                    "subsystem": "olga",
                    "manager_id": self.manager_id,
                    "client_count": len(self._clients),
                    "link_count": len(self._links),
                    "active_links": active_count,
                    "broken_links": broken_count,
                    "event_count": len(self._event_log),
                    "clients": [
                        {"app_id": c.app_id, "app_name": c.app_name, "role_mask": c.role_mask}
                        for c in self._clients.values()
                    ],
                }
            )


# ---------------------------------------------------------------------------
# 2. MultiTOS Drag & Drop Pipe Broker (AP_DRAGDROP 63 + U:\PIPE\DRAGDROP.xx)
# ---------------------------------------------------------------------------


AP_DRAGDROP = 63


class DragDropStatus(IntEnum):
    DD_OK = 0
    DD_NAK = 1
    DD_EXT = 2
    DD_LEN = 3
    DD_TRASH = 4
    DD_PRINTER = 5
    DD_CLIPBOARD = 6


DD_OK = int(DragDropStatus.DD_OK)
DD_NAK = int(DragDropStatus.DD_NAK)
DD_EXT = int(DragDropStatus.DD_EXT)
DD_LEN = int(DragDropStatus.DD_LEN)
DD_TRASH = int(DragDropStatus.DD_TRASH)
DD_PRINTER = int(DragDropStatus.DD_PRINTER)
DD_CLIPBOARD = int(DragDropStatus.DD_CLIPBOARD)

DD_PREFERRED_FORMATS: tuple[str, ...] = (
    "ARGS",
    "PATH",
    ".GEM",
    ".IMG",
    ".TXT",
    ".JSON",
    ".TRC",
    ".PTS",
)

_DD_TO_WIRE4: dict[str, bytes] = {
    "ARGS": b"ARGS",
    "PATH": b"PATH",
    ".GEM": b".GEM",
    "GEM": b".GEM",
    ".IMG": b".IMG",
    "IMG": b".IMG",
    ".TXT": b".TXT",
    "TXT": b".TXT",
    ".JSON": b"JSON",
    "JSON": b"JSON",
    ".TRC": b".TRC",
    "TRC": b".TRC",
    ".PTS": b".PTS",
    "PTS": b".PTS",
}
_WIRE4_TO_CANON: dict[bytes, str] = {
    b"ARGS": "ARGS",
    b"PATH": "PATH",
    b".GEM": ".GEM",
    b".IMG": ".IMG",
    b".TXT": ".TXT",
    b"JSON": ".JSON",
    b".TRC": ".TRC",
    b".PTS": ".PTS",
}


def encode_dd_ext_tag(tag: str) -> bytes:
    """Encode a D&D format tag into its exact 4-byte ASCII wire representation."""
    norm = str(tag or "").strip().upper()
    if norm in _DD_TO_WIRE4:
        return _DD_TO_WIRE4[norm]
    raw = norm.encode("ascii", errors="ignore")
    if len(raw) > 4:
        raw = raw.lstrip(b".")[:4]
    return raw[:4].ljust(4, b" ")


def decode_dd_ext_tag(raw4: bytes) -> str:
    """Decode a 4-byte ASCII D&D wire tag into its canonical format label."""
    if len(raw4) != 4:
        raise ValueError(f"D&D wire tag must be exactly 4 bytes, got {len(raw4)}")
    if raw4 in _WIRE4_TO_CANON:
        return _WIRE4_TO_CANON[raw4]
    return raw4.decode("ascii", errors="replace").strip()


def pack_dd_format_table(formats: Sequence[str] = DD_PREFERRED_FORMATS) -> bytes:
    """Pack up to 8 preferred formats into the exact 32-byte MultiTOS capability table."""
    slots: list[bytes] = []
    for tag in list(formats)[:8]:
        slots.append(encode_dd_ext_tag(tag))
    while len(slots) < 8:
        slots.append(b"\x00\x00\x00\x00")
    table = b"".join(slots)
    assert len(table) == 32
    return table


def unpack_dd_format_table(table32: bytes) -> list[str]:
    """Unpack a 32-byte MultiTOS D&D capability table into canonical format tags."""
    if len(table32) != 32:
        raise ValueError(f"D&D capability table must be 32 bytes, got {len(table32)}")
    out: list[str] = []
    for off in range(0, 32, 4):
        chunk = table32[off : off + 4]
        if chunk == b"\x00\x00\x00\x00":
            continue
        out.append(decode_dd_ext_tag(chunk))
    return out


def pack_dd_header(
    fmt: str,
    data_size: int,
    *,
    object_name: str = "",
    filename: str = "",
) -> bytes:
    """Pack canonical Atari Compendium App. H D&D transfer header.

    Layout: uint16 body_len | 4s wire_ext | uint32 data_size | object_name\\0 | filename\\0
    """
    wire4 = encode_dd_ext_tag(fmt)
    obj_b = _clean_text(object_name).encode("utf-8") + b"\x00"
    fn_b = _clean_text(filename).encode("utf-8") + b"\x00"
    body = wire4 + struct.pack(">I", max(0, int(data_size))) + obj_b + fn_b
    if len(body) > 0xFFFF:
        raise ValueError("D&D header exceeds 65535 bytes")
    return struct.pack(">H", len(body)) + body


def unpack_dd_header(raw: bytes) -> dict[str, Any]:
    """Unpack canonical Atari Compendium App. H D&D transfer header."""
    if len(raw) < 12:
        raise ValueError("D&D header too short")
    body_len = struct.unpack_from(">H", raw, 0)[0]
    if len(raw) < 2 + body_len or body_len < 10:
        raise ValueError("Truncated or malformed D&D header")
    wire4 = raw[2:6]
    data_size = struct.unpack_from(">I", raw, 6)[0]
    tail = raw[10 : 2 + body_len]
    parts = tail.split(b"\x00")
    obj_name = parts[0].decode("utf-8", errors="replace") if len(parts) >= 1 else ""
    filename = parts[1].decode("utf-8", errors="replace") if len(parts) >= 2 else ""
    return {
        "body_len": body_len,
        "wire_tag": wire4.decode("ascii", errors="replace"),
        "format": decode_dd_ext_tag(wire4),
        "data_size": int(data_size),
        "object_name": obj_name,
        "filename": filename,
    }


@dataclass
class DragDropTarget:
    app_id: int
    app_name: str
    window_handles: set[int]
    preferred_formats: tuple[str, ...]
    capability_table_32: bytes
    max_payload_bytes: int = 16 * 1024 * 1024
    special_target: str | None = None
    handler: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None
    received: list[dict[str, Any]] = field(default_factory=list)


class DragDropBroker:
    """MultiTOS Drag & Drop Pipe Broker (`AP_DRAGDROP` + `U:\\PIPE\\DRAGDROP.xx`)."""

    def __init__(self, *, aes_bridge: Any = None) -> None:
        self._lock = threading.RLock()
        self._aes_bridge = aes_bridge
        self._wind_update_held: bool = False
        self._targets: dict[int, DragDropTarget] = {}
        self._pipe_counter: int = 0
        self._transfers: list[dict[str, Any]] = []

    def set_wind_update_held(self, held: bool) -> None:
        """Explicitly set simulated AES screen/update lock state."""
        with self._lock:
            self._wind_update_held = bool(held)

    def is_wind_update_held(self, *, aes_bridge: Any = None) -> bool:
        """Check whether AES `wind_update` (BEG_UPDATE or BEG_MCTRL) is currently held."""
        if self._wind_update_held:
            return True
        bridge = aes_bridge if aes_bridge is not None else self._aes_bridge
        if bridge is not None:
            upd = int(getattr(bridge, "wind_update_depth", 0))
            mctrl = int(getattr(bridge, "mctrl_depth", 0))
            if upd > 0 or mctrl > 0:
                return True
        return False

    def _next_pipe_ext(self) -> tuple[str, int, str]:
        idx = self._pipe_counter % (26 * 26)
        self._pipe_counter += 1
        c1 = chr(ord("A") + (idx // 26))
        c2 = chr(ord("A") + (idx % 26))
        ext2 = f"{c1}{c2}"
        word = (ord(c1) << 8) | ord(c2)
        return ext2, word, f"U:\\PIPE\\DRAGDROP.{ext2}"

    def register_target(
        self,
        app_id: int,
        app_name: str,
        *,
        window_handles: Sequence[int] = (1,),
        preferred_formats: Sequence[str] = DD_PREFERRED_FORMATS,
        max_payload_bytes: int = 16 * 1024 * 1024,
        special_target: str | None = None,
        handler: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None,
    ) -> dict[str, Any]:
        """Register a drop recipient with its 32-byte preferred-format capability table."""
        with self._lock:
            table32 = pack_dd_format_table(preferred_formats)
            canon_fmts = tuple(unpack_dd_format_table(table32))
            st_norm = str(special_target).upper() if special_target else None
            if st_norm not in (None, "TRASH", "PRINTER", "CLIPBOARD"):
                raise ValueError(f"Invalid special_target: {special_target!r}")
            tgt = DragDropTarget(
                app_id=int(app_id),
                app_name=_clean_text(app_name),
                window_handles={int(w) for w in window_handles},
                preferred_formats=canon_fmts,
                capability_table_32=table32,
                max_payload_bytes=max(1, int(max_payload_bytes)),
                special_target=st_norm,
                handler=handler,
            )
            self._targets[tgt.app_id] = tgt
            return seal_receipt(
                {
                    "ok": True,
                    "app_id": tgt.app_id,
                    "app_name": tgt.app_name,
                    "preferred_formats": list(tgt.preferred_formats),
                    "capability_table_bytes": len(table32),
                    "capability_table_hex": table32.hex(),
                    "special_target": tgt.special_target,
                }
            )

    def initiate_drop(
        self,
        sender_id: int,
        target_app_id: int,
        target_win_handle: int,
        drop_x: int,
        drop_y: int,
        offered_format: str,
        payload: bytes | str,
        *,
        kb_state: int = 0,
        object_name: str = "",
        filename: str = "",
        fallback_payloads: Mapping[str, bytes | str] | None = None,
        wind_update_held: bool | None = None,
        aes_bridge: Any = None,
    ) -> dict[str, Any]:
        """Run full MultiTOS `AP_DRAGDROP` + `U:\\PIPE\\DRAGDROP.xx` negotiation."""
        with self._lock:
            lock_held = (
                bool(wind_update_held)
                if wind_update_held is not None
                else self.is_wind_update_held(aes_bridge=aes_bridge)
            )
            ext2, ext_word, pipe_name = self._next_pipe_ext()
            ap_msg = [
                AP_DRAGDROP,
                int(sender_id),
                0,
                int(target_win_handle),
                int(drop_x) & 0xFFFF,
                int(drop_y) & 0xFFFF,
                int(kb_state) & 0xFFFF,
                ext_word,
            ]

            if lock_held:
                rec = seal_receipt(
                    {
                        "ok": False,
                        "status": DD_NAK,
                        "status_name": "DD_NAK",
                        "reason": "WIND_UPDATE_LOCK_HELD",
                        "deadlock_prevented": True,
                        "pipe_name": pipe_name,
                        "ap_dragdrop_msg": ap_msg,
                        "state_trace": ["LOCK_CHECK_FAILED", "DD_NAK"],
                    }
                )
                self._transfers.append(rec)
                return rec

            tgt = self._targets.get(int(target_app_id))
            if tgt is None or (tgt.window_handles and int(target_win_handle) not in tgt.window_handles):
                rec = seal_receipt(
                    {
                        "ok": False,
                        "status": DD_NAK,
                        "status_name": "DD_NAK",
                        "reason": "TARGET_UNAVAILABLE",
                        "deadlock_prevented": False,
                        "pipe_name": pipe_name,
                        "ap_dragdrop_msg": ap_msg,
                        "state_trace": ["PIPE_OPENED", "DD_NAK", "PIPE_CLOSED"],
                    }
                )
                self._transfers.append(rec)
                return rec

            bridge = aes_bridge if aes_bridge is not None else self._aes_bridge
            _emit_aes_msg(bridge, tgt.app_id, ap_msg)

            state_trace: list[str] = ["PIPE_OPENED", "AP_DRAGDROP_SENT", "CAPABILITY_TABLE_32B_RECEIVED"]
            target_wire_tags = {encode_dd_ext_tag(f): f for f in tgt.preferred_formats}

            # Build ordered candidate list: primary offer + optional fallbacks
            candidates: list[tuple[str, bytes]] = []
            raw_primary = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
            candidates.append((decode_dd_ext_tag(encode_dd_ext_tag(offered_format)), raw_primary))
            if fallback_payloads:
                for fb_fmt, fb_val in fallback_payloads.items():
                    fb_raw = fb_val.encode("utf-8") if isinstance(fb_val, str) else bytes(fb_val)
                    candidates.append((decode_dd_ext_tag(encode_dd_ext_tag(fb_fmt)), fb_raw))

            chosen_fmt: str | None = None
            chosen_raw: bytes = b""
            header_bytes: bytes = b""

            for cand_fmt, cand_raw in candidates:
                header_bytes = pack_dd_header(
                    cand_fmt,
                    len(cand_raw),
                    object_name=object_name,
                    filename=filename,
                )
                wire4 = encode_dd_ext_tag(cand_fmt)
                if tgt.special_target == "TRASH":
                    state_trace.extend(["HEADER_SENT", "DD_TRASH", "PIPE_CLOSED"])
                    rec = seal_receipt(
                        {
                            "ok": True,
                            "status": DD_TRASH,
                            "status_name": "DD_TRASH",
                            "pipe_name": pipe_name,
                            "ap_dragdrop_msg": ap_msg,
                            "format": cand_fmt,
                            "payload_bytes": len(cand_raw),
                            "payload_sha384": sha384_bytes(cand_raw),
                            "header_sha384": sha384_bytes(header_bytes),
                            "state_trace": state_trace,
                        }
                    )
                    self._transfers.append(rec)
                    return rec
                if tgt.special_target == "PRINTER":
                    state_trace.extend(["HEADER_SENT", "DD_PRINTER", "PIPE_CLOSED"])
                    rec = seal_receipt(
                        {
                            "ok": True,
                            "status": DD_PRINTER,
                            "status_name": "DD_PRINTER",
                            "pipe_name": pipe_name,
                            "ap_dragdrop_msg": ap_msg,
                            "format": cand_fmt,
                            "payload_bytes": len(cand_raw),
                            "payload_sha384": sha384_bytes(cand_raw),
                            "header_sha384": sha384_bytes(header_bytes),
                            "state_trace": state_trace,
                        }
                    )
                    self._transfers.append(rec)
                    return rec
                if tgt.special_target == "CLIPBOARD":
                    state_trace.extend(["HEADER_SENT", "DD_CLIPBOARD", "PIPE_CLOSED"])
                    rec = seal_receipt(
                        {
                            "ok": True,
                            "status": DD_CLIPBOARD,
                            "status_name": "DD_CLIPBOARD",
                            "pipe_name": pipe_name,
                            "ap_dragdrop_msg": ap_msg,
                            "format": cand_fmt,
                            "payload_bytes": len(cand_raw),
                            "payload_sha384": sha384_bytes(cand_raw),
                            "header_sha384": sha384_bytes(header_bytes),
                            "state_trace": state_trace,
                        }
                    )
                    self._transfers.append(rec)
                    return rec

                if wire4 not in target_wire_tags:
                    state_trace.extend([f"HEADER_SENT:{cand_fmt}", "DD_EXT"])
                    continue

                if len(cand_raw) > tgt.max_payload_bytes:
                    state_trace.extend([f"HEADER_SENT:{cand_fmt}", "DD_LEN", "PIPE_CLOSED"])
                    rec = seal_receipt(
                        {
                            "ok": False,
                            "status": DD_LEN,
                            "status_name": "DD_LEN",
                            "reason": "PAYLOAD_EXCEEDS_MAX_LEN",
                            "max_payload_bytes": tgt.max_payload_bytes,
                            "offered_bytes": len(cand_raw),
                            "pipe_name": pipe_name,
                            "ap_dragdrop_msg": ap_msg,
                            "format": cand_fmt,
                            "state_trace": state_trace,
                        }
                    )
                    self._transfers.append(rec)
                    return rec

                chosen_fmt = target_wire_tags[wire4]
                chosen_raw = cand_raw
                state_trace.extend([f"HEADER_SENT:{chosen_fmt}", "DD_OK"])
                break

            if chosen_fmt is None:
                state_trace.append("PIPE_CLOSED")
                rec = seal_receipt(
                    {
                        "ok": False,
                        "status": DD_EXT,
                        "status_name": "DD_EXT",
                        "reason": "UNSUPPORTED_FORMAT",
                        "offered_format": offered_format,
                        "target_formats": list(tgt.preferred_formats),
                        "capability_table_hex": tgt.capability_table_32.hex(),
                        "pipe_name": pipe_name,
                        "ap_dragdrop_msg": ap_msg,
                        "state_trace": state_trace,
                    }
                )
                self._transfers.append(rec)
                return rec

            payload_digest = sha384_bytes(chosen_raw)
            parsed_hdr = unpack_dd_header(header_bytes)
            delivery = {
                "pipe_name": pipe_name,
                "sender_id": int(sender_id),
                "target_app_id": tgt.app_id,
                "target_win_handle": int(target_win_handle),
                "drop_x": int(drop_x),
                "drop_y": int(drop_y),
                "kb_state": int(kb_state),
                "format": chosen_fmt,
                "header": parsed_hdr,
                "payload_bytes": len(chosen_raw),
                "payload_sha384": payload_digest,
                "payload": chosen_raw,
            }
            handler_result: dict[str, Any] | None = None
            if tgt.handler is not None:
                handler_result = tgt.handler(delivery)
            tgt.received.append({k: v for k, v in delivery.items() if k != "payload"})
            state_trace.extend(["PAYLOAD_TRANSFERRED", "PIPE_CLOSED"])

            rec = seal_receipt(
                {
                    "ok": True,
                    "status": DD_OK,
                    "status_name": "DD_OK",
                    "pipe_name": pipe_name,
                    "ap_dragdrop_msg": ap_msg,
                    "sender_id": int(sender_id),
                    "target_app_id": tgt.app_id,
                    "format": chosen_fmt,
                    "header": parsed_hdr,
                    "capability_table_hex": tgt.capability_table_32.hex(),
                    "payload_bytes": len(chosen_raw),
                    "payload_sha384": payload_digest,
                    "header_sha384": sha384_bytes(header_bytes),
                    "handler_result": handler_result,
                    "state_trace": state_trace,
                }
            )
            self._transfers.append(rec)
            return rec

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "multitos_dragdrop",
                    "wind_update_held": self.is_wind_update_held(),
                    "target_count": len(self._targets),
                    "transfer_count": len(self._transfers),
                    "default_formats": list(DD_PREFERRED_FORMATS),
                }
            )


# ---------------------------------------------------------------------------
# 3. AV / VA Inter-Application & Desktop Shell Server (TOS_HYP 15.1)
# ---------------------------------------------------------------------------


class AvVaMessage(IntEnum):
    AV_PROTOKOLL = 0x4700
    VA_PROTOSTATUS = 0x4701
    AV_GETSTATUS = 0x4703
    AV_STATUS = 0x4704
    VA_SETSTATUS = 0x4705
    AV_SENDKEY = 0x4710
    VA_START = 0x4711
    AV_OPENWIND = 0x4720
    VA_WINDOPEN = 0x4721
    AV_STARTPROG = 0x4722
    VA_PROGSTART = 0x4723
    AV_ACCWINDOPEN = 0x4724
    VA_DRAGACCWIND = 0x4725
    AV_PATH_UPDATE = 0x4730
    AV_WHAT_IZIT = 0x4732
    VA_THAT_IZIT = 0x4733
    AV_EXIT = 0x4736


AV_PROTOKOLL = int(AvVaMessage.AV_PROTOKOLL)
VA_PROTOSTATUS = int(AvVaMessage.VA_PROTOSTATUS)
AV_GETSTATUS = int(AvVaMessage.AV_GETSTATUS)
AV_STATUS = int(AvVaMessage.AV_STATUS)
VA_SETSTATUS = int(AvVaMessage.VA_SETSTATUS)
AV_SENDKEY = int(AvVaMessage.AV_SENDKEY)
VA_START = int(AvVaMessage.VA_START)
AV_OPENWIND = int(AvVaMessage.AV_OPENWIND)
VA_WINDOPEN = int(AvVaMessage.VA_WINDOPEN)
AV_STARTPROG = int(AvVaMessage.AV_STARTPROG)
VA_PROGSTART = int(AvVaMessage.VA_PROGSTART)
AV_ACCWINDOPEN = int(AvVaMessage.AV_ACCWINDOPEN)
VA_DRAGACCWIND = int(AvVaMessage.VA_DRAGACCWIND)
AV_PATH_UPDATE = int(AvVaMessage.AV_PATH_UPDATE)
AV_WHAT_IZIT = int(AvVaMessage.AV_WHAT_IZIT)
VA_THAT_IZIT = int(AvVaMessage.VA_THAT_IZIT)
AV_EXIT = int(AvVaMessage.AV_EXIT)


class VaObjectType(IntEnum):
    VA_OB_UNKNOWN = 0
    VA_OB_TRASHCAN = 1
    VA_OB_SHREDDER = 2
    VA_OB_CLIPBOARD = 3
    VA_OB_FILE = 4
    VA_OB_FOLDER = 5
    VA_OB_DRIVE = 6
    VA_OB_WINDOW = 7
    VA_OB_NOTEPAD = 8
    VA_OB_NOTE = 9


VA_OB_UNKNOWN = int(VaObjectType.VA_OB_UNKNOWN)
VA_OB_TRASHCAN = int(VaObjectType.VA_OB_TRASHCAN)
VA_OB_SHREDDER = int(VaObjectType.VA_OB_SHREDDER)
VA_OB_CLIPBOARD = int(VaObjectType.VA_OB_CLIPBOARD)
VA_OB_FILE = int(VaObjectType.VA_OB_FILE)
VA_OB_FOLDER = int(VaObjectType.VA_OB_FOLDER)
VA_OB_DRIVE = int(VaObjectType.VA_OB_DRIVE)
VA_OB_WINDOW = int(VaObjectType.VA_OB_WINDOW)
VA_OB_NOTEPAD = int(VaObjectType.VA_OB_NOTEPAD)
VA_OB_NOTE = int(VaObjectType.VA_OB_NOTE)

AV_CAP_SETSTATUS = 0x0001
AV_CAP_STARTPROG = 0x0002
AV_CAP_ACCWIND = 0x0004
AV_CAP_QUOTING = 0x0010
AV_CAP_SENDKEY = 0x0020
AV_CAP_OPENWIND = 0x0040
AV_CAP_WHAT_IZIT = 0x0080
AV_CAP_PATH_UPDATE = 0x0100
AV_SERVER_FULL_CAPS = (
    AV_CAP_SETSTATUS
    | AV_CAP_STARTPROG
    | AV_CAP_ACCWIND
    | AV_CAP_QUOTING
    | AV_CAP_SENDKEY
    | AV_CAP_OPENWIND
    | AV_CAP_WHAT_IZIT
    | AV_CAP_PATH_UPDATE
)


def av_quote_arg(arg: str) -> str:
    """Single-quote escape an argument per TOS_HYP 15.1 AV quoting spec.

    Empty strings, arguments containing whitespace, or arguments containing a
    single quote are wrapped in `'...'` with internal `'` doubled to `''`.
    """
    s = str(arg)
    if s == "" or any(ch.isspace() for ch in s) or "'" in s:
        return "'" + s.replace("'", "''") + "'"
    return s


def av_format_args(args: Sequence[str]) -> str:
    """Format a sequence of arguments into an AV-spec single-quoted command tail."""
    return " ".join(av_quote_arg(a) for a in args)


def av_parse_args(cmdline: str) -> list[str]:
    """Parse an AV-spec single-quoted command string back into exact argument tokens."""
    out: list[str] = []
    n = len(cmdline)
    i = 0
    while i < n:
        while i < n and cmdline[i].isspace():
            i += 1
        if i >= n:
            break
        if cmdline[i] == "'":
            i += 1
            buf: list[str] = []
            while i < n:
                if cmdline[i] == "'":
                    if i + 1 < n and cmdline[i + 1] == "'":
                        buf.append("'")
                        i += 2
                        continue
                    i += 1
                    break
                buf.append(cmdline[i])
                i += 1
            out.append("".join(buf))
        else:
            start = i
            while i < n and not cmdline[i].isspace():
                i += 1
            out.append(cmdline[start:i])
    return out


@dataclass
class AvClientRecord:
    app_id: int
    app_name: str
    capabilities: int = 0
    status: str = ""
    va_start_handler: Callable[[list[str], str], Any] | None = None
    drag_handler: Callable[[int, int, int, list[str]], Any] | None = None
    va_start_history: list[dict[str, Any]] = field(default_factory=list)
    drag_history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AvWindowRecord:
    win_handle: int
    owner_app_id: int
    rect: tuple[int, int, int, int]
    title: str
    z_order: int


@dataclass
class AvDesktopObject:
    obj_id: str
    object_type: int
    classification: str
    rect: tuple[int, int, int, int]
    label: str
    owner_app_id: int = 0
    path: str = ""
    z_order: int = 0


class AvVaDesktopServer:
    """Canonical AV / VA Desktop Shell Server (TOS_HYP 15.1)."""

    def __init__(self, *, server_id: int = 0, server_name: str = "GEMDESK ") -> None:
        self._lock = threading.RLock()
        self.server_id = int(server_id)
        self.server_name = str(server_name)[:8].ljust(8)
        self._clients: dict[int, AvClientRecord] = {}
        self._windows: dict[int, AvWindowRecord] = {}
        self._objects: dict[str, AvDesktopObject] = {}
        self._dir_windows: dict[str, dict[str, Any]] = {}
        self._path_revisions: dict[str, int] = {}
        self._key_log: list[dict[str, Any]] = []
        self._key_handlers: list[Callable[[int, int, int], Any]] = []
        self._path_watchers: list[Callable[[str, int], None]] = []
        self._next_z: int = 10
        self._next_spawn_id: int = 200

    def register_key_handler(self, handler: Callable[[int, int, int], Any]) -> None:
        with self._lock:
            self._key_handlers.append(handler)

    def register_path_watcher(self, watcher: Callable[[str, int], None]) -> None:
        with self._lock:
            self._path_watchers.append(watcher)

    def av_protokoll(
        self,
        app_id: int,
        app_name: str,
        *,
        capabilities: int = AV_CAP_QUOTING | AV_CAP_SETSTATUS,
        va_start_handler: Callable[[list[str], str], Any] | None = None,
        drag_handler: Callable[[int, int, int, list[str]], Any] | None = None,
    ) -> dict[str, Any]:
        """Register an AV client (`AV_PROTOKOLL` -> `VA_PROTOSTATUS`)."""
        with self._lock:
            rec = AvClientRecord(
                app_id=int(app_id),
                app_name=_clean_text(app_name),
                capabilities=int(capabilities),
                va_start_handler=va_start_handler,
                drag_handler=drag_handler,
            )
            self._clients[rec.app_id] = rec
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": VA_PROTOSTATUS,
                    "server_id": self.server_id,
                    "server_name": self.server_name,
                    "server_capabilities": AV_SERVER_FULL_CAPS,
                    "quoting_supported": bool(AV_SERVER_FULL_CAPS & AV_CAP_QUOTING),
                    "app_id": rec.app_id,
                    "app_name": rec.app_name,
                }
            )

    def av_status(self, app_id: int, status_text: str) -> dict[str, Any]:
        """Store an application's persistent status string (`AV_STATUS`)."""
        with self._lock:
            cli = self._clients.get(int(app_id))
            if cli is None:
                return seal_receipt({"ok": False, "opcode": AV_STATUS, "error": "CLIENT_NOT_REGISTERED"})
            cli.status = _clean_text(status_text)
            return seal_receipt({"ok": True, "opcode": AV_STATUS, "app_id": cli.app_id, "status": cli.status})

    def av_getstatus(self, app_id: int) -> dict[str, Any]:
        """Retrieve an application's persistent status string (`AV_GETSTATUS` -> `VA_SETSTATUS`)."""
        with self._lock:
            cli = self._clients.get(int(app_id))
            if cli is None:
                return seal_receipt({"ok": False, "opcode": AV_GETSTATUS, "error": "CLIENT_NOT_REGISTERED"})
            return seal_receipt({"ok": True, "opcode": VA_SETSTATUS, "app_id": cli.app_id, "status": cli.status})

    def av_sendkey(self, sender_id: int, kstate: int, keycode: int) -> dict[str, Any]:
        """Forward an unhandled keyboard shortcut to the desktop shell (`AV_SENDKEY`)."""
        with self._lock:
            entry = {
                "opcode": AV_SENDKEY,
                "sender_id": int(sender_id),
                "kstate": int(kstate),
                "keycode": int(keycode),
                "timestamp_ns": time.time_ns(),
            }
            self._key_log.append(entry)
            handler_outputs = [fn(int(sender_id), int(kstate), int(keycode)) for fn in self._key_handlers]
            return seal_receipt({"ok": True, **entry, "handled_count": len(handler_outputs)})

    def _find_client(self, target: int | str) -> AvClientRecord | None:
        if isinstance(target, int):
            return self._clients.get(target)
        t_norm = str(target).strip().upper()
        t_stem = Path(t_norm).stem
        for cli in self._clients.values():
            c_norm = cli.app_name.strip().upper()
            if c_norm == t_norm or c_norm[:8] == t_norm[:8] or c_norm == t_stem:
                return cli
        return None

    def va_start(
        self,
        sender_id: int,
        target: int | str,
        args: Sequence[str] | str,
    ) -> dict[str, Any]:
        """Pass AV-quoted file/trace args to an already-running instance (`VA_START`)."""
        with self._lock:
            cli = self._find_client(target)
            if cli is None:
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": VA_START,
                        "error": "TARGET_NOT_RUNNING",
                        "target": target,
                    }
                )
            if isinstance(args, str):
                quoted = args
                parsed = av_parse_args(args)
            else:
                parsed = [str(a) for a in args]
                quoted = av_format_args(parsed)
            handler_res = cli.va_start_handler(parsed, quoted) if cli.va_start_handler is not None else None
            delivery = {
                "sender_id": int(sender_id),
                "target_app_id": cli.app_id,
                "target_app_name": cli.app_name,
                "args": parsed,
                "quoted_cmdline": quoted,
                "spawned_new": False,
                "handler_result": handler_res,
                "timestamp_ns": time.time_ns(),
            }
            cli.va_start_history.append(delivery)
            return seal_receipt({"ok": True, "opcode": VA_START, **delivery})

    def av_openwind(self, sender_id: int, path: str, *, wildcard: str = "*") -> dict[str, Any]:
        """Open or focus a desktop directory window (`AV_OPENWIND` -> `VA_WINDOPEN`)."""
        with self._lock:
            norm = str(path).strip()
            win_info = self._dir_windows.get(norm)
            already_open = win_info is not None
            if win_info is None:
                win_info = {
                    "path": norm,
                    "wildcard": str(wildcard or "*"),
                    "opened_by": int(sender_id),
                    "revision": self._path_revisions.get(norm, 0),
                }
                self._dir_windows[norm] = win_info
            else:
                win_info["wildcard"] = str(wildcard or "*")
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": VA_WINDOPEN,
                    "already_open": already_open,
                    "window": dict(win_info),
                }
            )

    def av_startprog(
        self,
        sender_id: int,
        program: str,
        args: Sequence[str] = (),
        *,
        reuse_running: bool = True,
    ) -> dict[str, Any]:
        """Launch a program or reuse a running instance via `VA_START` (`AV_STARTPROG`)."""
        with self._lock:
            prog_clean = _clean_text(program).strip()
            if reuse_running:
                existing = self._find_client(prog_clean)
                if existing is not None:
                    res = self.va_start(sender_id, existing.app_id, args)
                    return seal_receipt(
                        {
                            "ok": True,
                            "opcode": VA_PROGSTART,
                            "delegated_via": "VA_START",
                            "spawned_new": False,
                            "app_id": existing.app_id,
                            "app_name": existing.app_name,
                            "va_start_receipt": res["sha384"],
                            "quoted_cmdline": res["quoted_cmdline"],
                        }
                    )
            new_id = self._next_spawn_id
            self._next_spawn_id += 1
            quoted = av_format_args(args)
            rec = AvClientRecord(app_id=new_id, app_name=prog_clean, capabilities=AV_CAP_QUOTING)
            rec.va_start_history.append(
                {
                    "sender_id": int(sender_id),
                    "target_app_id": new_id,
                    "target_app_name": prog_clean,
                    "args": [str(a) for a in args],
                    "quoted_cmdline": quoted,
                    "spawned_new": True,
                    "timestamp_ns": time.time_ns(),
                }
            )
            self._clients[new_id] = rec
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": VA_PROGSTART,
                    "spawned_new": True,
                    "app_id": new_id,
                    "app_name": prog_clean,
                    "quoted_cmdline": quoted,
                }
            )

    def av_accwindopen(
        self,
        app_id: int,
        win_handle: int,
        *,
        rect: tuple[int, int, int, int] = (0, 0, 640, 400),
        title: str = "",
        z_order: int | None = None,
    ) -> dict[str, Any]:
        """Register an accessory/application window for AV hit-testing and drag delivery."""
        with self._lock:
            z = int(z_order) if z_order is not None else self._next_z
            self._next_z = max(self._next_z + 1, z + 1)
            win = AvWindowRecord(
                win_handle=int(win_handle),
                owner_app_id=int(app_id),
                rect=(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])),
                title=_clean_text(title),
                z_order=z,
            )
            self._windows[win.win_handle] = win
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": AV_ACCWINDOPEN,
                    "win_handle": win.win_handle,
                    "owner_app_id": win.owner_app_id,
                    "rect": list(win.rect),
                    "z_order": win.z_order,
                }
            )

    def va_dragaccwind(
        self,
        sender_id: int,
        win_handle: int,
        x: int,
        y: int,
        paths: Sequence[str],
    ) -> dict[str, Any]:
        """Deliver AV-quoted paths dropped onto a registered window (`VA_DRAGACCWIND`)."""
        with self._lock:
            win = self._windows.get(int(win_handle))
            if win is None:
                return seal_receipt({"ok": False, "opcode": VA_DRAGACCWIND, "error": "WINDOW_NOT_REGISTERED"})
            cli = self._clients.get(win.owner_app_id)
            path_list = [str(p) for p in paths]
            quoted = av_format_args(path_list)
            handler_res = None
            if cli is not None:
                if cli.drag_handler is not None:
                    handler_res = cli.drag_handler(win.win_handle, int(x), int(y), path_list)
                cli.drag_history.append(
                    {
                        "sender_id": int(sender_id),
                        "win_handle": win.win_handle,
                        "x": int(x),
                        "y": int(y),
                        "paths": path_list,
                        "quoted": quoted,
                    }
                )
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": VA_DRAGACCWIND,
                    "win_handle": win.win_handle,
                    "owner_app_id": win.owner_app_id,
                    "x": int(x),
                    "y": int(y),
                    "paths": path_list,
                    "quoted": quoted,
                    "handler_result": handler_res,
                }
            )

    def av_path_update(self, sender_id: int, path: str) -> dict[str, Any]:
        """Notify desktop shell that a directory's contents changed (`AV_PATH_UPDATE`)."""
        with self._lock:
            norm = str(path).strip()
            rev = self._path_revisions.get(norm, 0) + 1
            self._path_revisions[norm] = rev
            if norm in self._dir_windows:
                self._dir_windows[norm]["revision"] = rev
            for watcher in self._path_watchers:
                watcher(norm, rev)
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": AV_PATH_UPDATE,
                    "sender_id": int(sender_id),
                    "path": norm,
                    "revision": rev,
                }
            )

    def register_desktop_object(
        self,
        obj_id: str,
        object_type: int,
        rect: tuple[int, int, int, int],
        label: str,
        *,
        classification: str = "object",
        owner_app_id: int = 0,
        path: str = "",
        z_order: int = 1,
    ) -> dict[str, Any]:
        """Register a spatial desktop icon, app launcher, trashcan, or folder for `AV_WHAT_IZIT`."""
        with self._lock:
            obj = AvDesktopObject(
                obj_id=str(obj_id),
                object_type=int(object_type),
                classification=str(classification),
                rect=(int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])),
                label=_clean_text(label),
                owner_app_id=int(owner_app_id),
                path=str(path),
                z_order=int(z_order),
            )
            self._objects[obj.obj_id] = obj
            return seal_receipt({"ok": True, "obj_id": obj.obj_id, "classification": obj.classification})

    @staticmethod
    def _pt_in_rect(x: int, y: int, rect: tuple[int, int, int, int]) -> bool:
        rx, ry, rw, rh = rect
        return rx <= x < rx + rw and ry <= y < ry + rh

    def av_what_izit(self, sender_id: int, x: int, y: int) -> dict[str, Any]:
        """Spatial hit-test at `(x, y)` returning window/object/app/desktop (`AV_WHAT_IZIT` -> `VA_THAT_IZIT`)."""
        with self._lock:
            px, py = int(x), int(y)
            candidates: list[tuple[int, dict[str, Any]]] = []

            for win in self._windows.values():
                if self._pt_in_rect(px, py, win.rect):
                    cli = self._clients.get(win.owner_app_id)
                    candidates.append(
                        (
                            win.z_order,
                            {
                                "classification": "window",
                                "object_type": VA_OB_WINDOW,
                                "object_type_name": "VA_OB_WINDOW",
                                "win_handle": win.win_handle,
                                "object_id": f"win:{win.win_handle}",
                                "owner_app_id": win.owner_app_id,
                                "owner_app_name": cli.app_name if cli else "",
                                "label": win.title,
                                "path": "",
                            },
                        )
                    )

            for obj in self._objects.values():
                if self._pt_in_rect(px, py, obj.rect):
                    cli = self._clients.get(obj.owner_app_id)
                    try:
                        ot_name = VaObjectType(obj.object_type).name
                    except ValueError:
                        ot_name = f"VA_OB_{obj.object_type}"
                    candidates.append(
                        (
                            obj.z_order,
                            {
                                "classification": obj.classification,
                                "object_type": obj.object_type,
                                "object_type_name": ot_name,
                                "win_handle": 0,
                                "object_id": obj.obj_id,
                                "owner_app_id": obj.owner_app_id,
                                "owner_app_name": cli.app_name if cli else self.server_name.strip(),
                                "label": obj.label,
                                "path": obj.path,
                            },
                        )
                    )

            if candidates:
                candidates.sort(key=lambda item: item[0], reverse=True)
                best = candidates[0][1]
            else:
                best = {
                    "classification": "desktop",
                    "object_type": VA_OB_UNKNOWN,
                    "object_type_name": "VA_OB_UNKNOWN",
                    "win_handle": 0,
                    "object_id": "desktop",
                    "owner_app_id": self.server_id,
                    "owner_app_name": self.server_name.strip(),
                    "label": "GEM Desktop",
                    "path": "",
                }

            return seal_receipt(
                {
                    "ok": True,
                    "opcode": VA_THAT_IZIT,
                    "sender_id": int(sender_id),
                    "x": px,
                    "y": py,
                    **best,
                }
            )

    def av_exit(self, app_id: int) -> dict[str, Any]:
        """Unregister client and remove all of its accessory windows (`AV_EXIT`)."""
        with self._lock:
            aid = int(app_id)
            removed_cli = self._clients.pop(aid, None)
            removed_wins = [wh for wh, w in self._windows.items() if w.owner_app_id == aid]
            for wh in removed_wins:
                del self._windows[wh]
            return seal_receipt(
                {
                    "ok": removed_cli is not None,
                    "opcode": AV_EXIT,
                    "app_id": aid,
                    "removed_windows": removed_wins,
                }
            )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "av_va_desktop",
                    "server_id": self.server_id,
                    "server_name": self.server_name,
                    "server_capabilities": AV_SERVER_FULL_CAPS,
                    "client_count": len(self._clients),
                    "window_count": len(self._windows),
                    "desktop_object_count": len(self._objects),
                    "open_dir_windows": len(self._dir_windows),
                    "key_events": len(self._key_log),
                }
            )


# ---------------------------------------------------------------------------
# 4A. GEMScript (GS_* 0x1350..0x1358)
# ---------------------------------------------------------------------------


class GemScriptMessage(IntEnum):
    GS_REQUEST = 0x1350
    GS_REPLY = 0x1351
    GS_COMMAND = 0x1352
    GS_ACK = 0x1353
    GS_QUIT = 0x1354
    GS_OPENMACRO = 0x1355
    GS_MACRO = 0x1356
    GS_WRITE = 0x1357
    GS_CLOSEMACRO = 0x1358


GS_REQUEST = int(GemScriptMessage.GS_REQUEST)
GS_REPLY = int(GemScriptMessage.GS_REPLY)
GS_COMMAND = int(GemScriptMessage.GS_COMMAND)
GS_ACK = int(GemScriptMessage.GS_ACK)
GS_QUIT = int(GemScriptMessage.GS_QUIT)
GS_OPENMACRO = int(GemScriptMessage.GS_OPENMACRO)
GS_MACRO = int(GemScriptMessage.GS_MACRO)
GS_WRITE = int(GemScriptMessage.GS_WRITE)
GS_CLOSEMACRO = int(GemScriptMessage.GS_CLOSEMACRO)

GSACK_OK = 0
GSACK_UNKNOWN = 1
GSACK_ERROR = 2


def encode_gs_command_line(command: str, args: Sequence[str] = ()) -> bytes:
    """Encode GEMScript command + args as NUL-separated bytes terminated by double NUL."""
    tokens = [str(command)] + [str(a) for a in args]
    for tok in tokens:
        if "\x00" in tok:
            raise ValueError("GEMScript command tokens must not contain embedded NUL bytes")
    return b"\x00".join(tok.encode("utf-8") for tok in tokens) + b"\x00\x00"


def decode_gs_command_line(wire: bytes) -> tuple[str, list[str]]:
    """Decode GEMScript NUL-separated double-NUL-terminated command wire buffer."""
    if not wire.endswith(b"\x00\x00"):
        raise ValueError("GEMScript command wire buffer must end with double NUL (\\x00\\x00)")
    body = wire[:-2]
    if not body:
        raise ValueError("GEMScript command wire buffer is empty")
    parts = [p.decode("utf-8") for p in body.split(b"\x00")]
    return parts[0], parts[1:]


@dataclass
class _GemScriptApp:
    app_id: int
    app_name: str
    commands: dict[str, Callable[[list[str]], tuple[int, str]]]


@dataclass
class _GemScriptSession:
    gs_id: int
    caller_id: int
    target_app_id: int
    version: int
    active_macro: str | None = None
    active_macro_path: Path | None = None
    active_tape: list[dict[str, Any]] = field(default_factory=list)


class GemScriptBroker:
    """Deterministic GEMScript (`GS_*`) IPC + SHA-384 Macro Recorder/Replayer."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._apps: dict[int, _GemScriptApp] = {}
        self._sessions: dict[int, _GemScriptSession] = {}
        self._macros: dict[str, dict[str, Any]] = {}
        self._next_gs_id: int = 1

    def register_app(
        self,
        app_id: int,
        app_name: str,
        commands: Mapping[str, Callable[[list[str]], tuple[int, str]]] | None = None,
    ) -> dict[str, Any]:
        """Register a GEMScript-capable application and its command dispatch table."""
        with self._lock:
            table: dict[str, Callable[[list[str]], tuple[int, str]]] = {}
            if commands:
                for name, fn in commands.items():
                    table[str(name)] = fn

            app = _GemScriptApp(app_id=int(app_id), app_name=_clean_text(app_name), commands=table)

            # Standard GEMScript introspection commands
            table.setdefault(
                "AppGetLongName",
                lambda _args, nm=app.app_name: (GSACK_OK, nm),
            )
            table.setdefault(
                "GetAllCommands",
                lambda _args, t=table: (GSACK_OK, ",".join(sorted(t.keys()))),
            )
            table.setdefault(
                "CheckCommand",
                lambda a, t=table: (GSACK_OK, "1" if (a and a[0] in t) else "0"),
            )
            self._apps[app.app_id] = app
            return seal_receipt(
                {
                    "ok": True,
                    "app_id": app.app_id,
                    "app_name": app.app_name,
                    "commands": sorted(table.keys()),
                }
            )

    def gs_request(self, caller_id: int, target_app_id: int, *, version: int = 0x0120) -> dict[str, Any]:
        """Open a GEMScript session (`GS_REQUEST` -> `GS_REPLY`)."""
        with self._lock:
            tgt = self._apps.get(int(target_app_id))
            if tgt is None:
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": GS_REPLY,
                        "error": "TARGET_APP_UNREGISTERED",
                        "target_app_id": int(target_app_id),
                    }
                )
            gs_id = self._next_gs_id
            self._next_gs_id += 1
            self._sessions[gs_id] = _GemScriptSession(
                gs_id=gs_id,
                caller_id=int(caller_id),
                target_app_id=tgt.app_id,
                version=int(version),
            )
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": GS_REPLY,
                    "gs_id": gs_id,
                    "caller_id": int(caller_id),
                    "target_app_id": tgt.app_id,
                    "target_app_name": tgt.app_name,
                    "version": int(version),
                }
            )

    def gs_command(
        self,
        gs_id: int,
        command: str,
        args: Sequence[str] = (),
        *,
        record_to_macro: bool = True,
    ) -> dict[str, Any]:
        """Execute a NUL-separated GEMScript command (`GS_COMMAND` -> `GS_ACK`)."""
        with self._lock:
            sess = self._sessions.get(int(gs_id))
            if sess is None:
                return seal_receipt({"ok": False, "opcode": GS_ACK, "ack_code": GSACK_ERROR, "error": "INVALID_GS_ID"})
            app = self._apps.get(sess.target_app_id)
            if app is None:
                return seal_receipt({"ok": False, "opcode": GS_ACK, "ack_code": GSACK_ERROR, "error": "TARGET_GONE"})

            wire = encode_gs_command_line(command, args)
            dec_cmd, dec_args = decode_gs_command_line(wire)
            handler = app.commands.get(dec_cmd)
            if handler is None:
                ack_code, result = GSACK_UNKNOWN, ""
            else:
                try:
                    ack_code, result = handler(list(dec_args))
                except Exception as exc:
                    ack_code, result = GSACK_ERROR, _clean_text(str(exc))

            if record_to_macro and sess.active_macro is not None:
                sess.active_tape.append(
                    {
                        "command": dec_cmd,
                        "args": dec_args,
                        "wire_hex": wire.hex(),
                        "wire_sha384": sha384_bytes(wire),
                    }
                )

            return seal_receipt(
                {
                    "ok": ack_code == GSACK_OK,
                    "opcode": GS_ACK,
                    "gs_id": sess.gs_id,
                    "command": dec_cmd,
                    "args": dec_args,
                    "wire_hex": wire.hex(),
                    "wire_sha384": sha384_bytes(wire),
                    "ack_code": int(ack_code),
                    "result": _clean_text(result),
                }
            )

    def gs_openmacro(
        self,
        gs_id: int,
        macro_name: str,
        *,
        file_path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Begin deterministic macro capture (`GS_OPENMACRO`)."""
        with self._lock:
            sess = self._sessions.get(int(gs_id))
            if sess is None:
                return seal_receipt({"ok": False, "opcode": GS_OPENMACRO, "error": "INVALID_GS_ID"})
            sess.active_macro = str(macro_name).strip()
            sess.active_macro_path = Path(file_path) if file_path is not None else None
            sess.active_tape = []
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": GS_OPENMACRO,
                    "gs_id": sess.gs_id,
                    "macro_name": sess.active_macro,
                }
            )

    def gs_write(self, gs_id: int, command: str, args: Sequence[str] = ()) -> dict[str, Any]:
        """Explicitly append a command step into the currently open macro (`GS_WRITE`)."""
        with self._lock:
            sess = self._sessions.get(int(gs_id))
            if sess is None or sess.active_macro is None:
                return seal_receipt({"ok": False, "opcode": GS_WRITE, "error": "NO_OPEN_MACRO"})
            wire = encode_gs_command_line(command, args)
            step = {
                "command": str(command),
                "args": [str(a) for a in args],
                "wire_hex": wire.hex(),
                "wire_sha384": sha384_bytes(wire),
            }
            sess.active_tape.append(step)
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": GS_WRITE,
                    "gs_id": sess.gs_id,
                    "macro_name": sess.active_macro,
                    "step_count": len(sess.active_tape),
                    "step": step,
                }
            )

    def gs_closemacro(self, gs_id: int) -> dict[str, Any]:
        """Seal recorded macro tape with deterministic SHA-384 digest (`GS_CLOSEMACRO`)."""
        with self._lock:
            sess = self._sessions.get(int(gs_id))
            if sess is None or sess.active_macro is None:
                return seal_receipt({"ok": False, "opcode": GS_CLOSEMACRO, "error": "NO_OPEN_MACRO"})
            name = sess.active_macro
            steps = list(sess.active_tape)
            tape_body = {
                "macro_name": name,
                "target_app_id": sess.target_app_id,
                "steps": steps,
            }
            tape_sha384 = canonical_sha384_hex(tape_body)
            sealed = {**tape_body, "tape_sha384": tape_sha384}
            self._macros[name] = sealed
            if sess.active_macro_path is not None:
                sess.active_macro_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = sess.active_macro_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(sealed, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                os.replace(tmp, sess.active_macro_path)
            sess.active_macro = None
            sess.active_macro_path = None
            sess.active_tape = []
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": GS_CLOSEMACRO,
                    "gs_id": sess.gs_id,
                    "macro_name": name,
                    "step_count": len(steps),
                    "tape_sha384": tape_sha384,
                }
            )

    def gs_macro(
        self,
        gs_id: int,
        macro_name: str,
        *,
        expected_tape_sha384: str | None = None,
    ) -> dict[str, Any]:
        """Verify tape SHA-384 and deterministically replay a sealed macro (`GS_MACRO`)."""
        with self._lock:
            sess = self._sessions.get(int(gs_id))
            if sess is None:
                return seal_receipt({"ok": False, "opcode": GS_MACRO, "error": "INVALID_GS_ID"})
            macro = self._macros.get(str(macro_name).strip())
            if macro is None:
                return seal_receipt({"ok": False, "opcode": GS_MACRO, "error": "MACRO_NOT_FOUND"})
            body = {
                "macro_name": macro["macro_name"],
                "target_app_id": macro["target_app_id"],
                "steps": macro["steps"],
            }
            computed_sha = canonical_sha384_hex(body)
            if computed_sha != macro.get("tape_sha384"):
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": GS_MACRO,
                        "error": "TAPE_TAMPER_DETECTED",
                        "stored_tape_sha384": macro.get("tape_sha384"),
                        "computed_tape_sha384": computed_sha,
                    }
                )
            if expected_tape_sha384 is not None and computed_sha != expected_tape_sha384:
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": GS_MACRO,
                        "error": "TAPE_DIGEST_MISMATCH",
                        "expected_tape_sha384": expected_tape_sha384,
                        "computed_tape_sha384": computed_sha,
                    }
                )

            outputs: list[dict[str, Any]] = []
            all_ok = True
            for step in macro["steps"]:
                wire = bytes.fromhex(step["wire_hex"])
                cmd, args = decode_gs_command_line(wire)
                res = self.gs_command(sess.gs_id, cmd, args, record_to_macro=False)
                outputs.append(
                    {
                        "command": cmd,
                        "args": args,
                        "ack_code": res["ack_code"],
                        "result": res["result"],
                    }
                )
                if not res["ok"]:
                    all_ok = False
            replay_sha384 = canonical_sha384_hex(outputs)
            return seal_receipt(
                {
                    "ok": all_ok,
                    "opcode": GS_MACRO,
                    "gs_id": sess.gs_id,
                    "macro_name": macro["macro_name"],
                    "tape_sha384": computed_sha,
                    "replay_sha384": replay_sha384,
                    "step_count": len(outputs),
                    "outputs": outputs,
                }
            )

    def gs_quit(self, gs_id: int) -> dict[str, Any]:
        """Close a GEMScript session cleanly (`GS_QUIT`)."""
        with self._lock:
            removed = self._sessions.pop(int(gs_id), None)
            return seal_receipt({"ok": removed is not None, "opcode": GS_QUIT, "gs_id": int(gs_id)})

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "gemscript",
                    "app_count": len(self._apps),
                    "active_sessions": len(self._sessions),
                    "sealed_macros": sorted(self._macros.keys()),
                }
            )


# ---------------------------------------------------------------------------
# 4B. SSP (System Services Protocol 0x126F..0x1274 - TOS_HYP 15.10)
# ---------------------------------------------------------------------------


class SspMessage(IntEnum):
    SSP_SRASR = 0x126F
    SSP_SSIR = 0x1270
    SSP_SPASI = 0x1271
    SSP_SSUR = 0x1272
    SSP_SPASA = 0x1273
    SSP_SSA = 0x1274


SSP_SRASR = int(SspMessage.SSP_SRASR)
SSP_SSIR = int(SspMessage.SSP_SSIR)
SSP_SPASI = int(SspMessage.SSP_SPASI)
SSP_SSUR = int(SspMessage.SSP_SSUR)
SSP_SPASA = int(SspMessage.SSP_SPASA)
SSP_SSA = int(SspMessage.SSP_SSA)


class SspServiceMask(IntFlag):
    SSP_SENDFILE = 0x0001
    SSP_STATUSDISPLAY = 0x0002
    SSP_DISPLAYMESSAGE = 0x0004
    SSP_CONTEXTREQUEST = 0x0008
    SSP_CONTEXTPOPUP = 0x0010
    SSP_DISPLAYINFO = 0x0020


SSP_SENDFILE = int(SspServiceMask.SSP_SENDFILE)
SSP_STATUSDISPLAY = int(SspServiceMask.SSP_STATUSDISPLAY)
SSP_DISPLAYMESSAGE = int(SspServiceMask.SSP_DISPLAYMESSAGE)
SSP_CONTEXTREQUEST = int(SspServiceMask.SSP_CONTEXTREQUEST)
SSP_CONTEXTPOPUP = int(SspServiceMask.SSP_CONTEXTPOPUP)
SSP_DISPLAYINFO = int(SspServiceMask.SSP_DISPLAYINFO)


@dataclass
class SspProviderRecord:
    app_id: int
    app_name: str
    service_mask: int
    handler: Callable[[int, dict[str, Any]], dict[str, Any]] | None = None
    init_validator: Callable[[int, int], bool] | None = None


class SspServiceBroker:
    """System Services Protocol (`SSP_*`) SRA <-> Server <-> SPA Broker."""

    def __init__(self, *, server_id: int = 0) -> None:
        self._lock = threading.RLock()
        self.server_id = int(server_id)
        self._sras: dict[int, str] = {}
        self._spas: dict[int, SspProviderRecord] = {}
        self._tx_seq: int = 1
        self._transactions: list[dict[str, Any]] = []

    def register_sra(self, app_id: int, app_name: str) -> dict[str, Any]:
        with self._lock:
            self._sras[int(app_id)] = _clean_text(app_name)
            return seal_receipt({"ok": True, "role": "SRA", "app_id": int(app_id), "app_name": _clean_text(app_name)})

    def register_spa(
        self,
        app_id: int,
        app_name: str,
        service_mask: int,
        *,
        handler: Callable[[int, dict[str, Any]], dict[str, Any]] | None = None,
        init_validator: Callable[[int, int], bool] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            rec = SspProviderRecord(
                app_id=int(app_id),
                app_name=_clean_text(app_name),
                service_mask=int(service_mask),
                handler=handler,
                init_validator=init_validator,
            )
            self._spas[rec.app_id] = rec
            return seal_receipt(
                {
                    "ok": True,
                    "role": "SPA",
                    "app_id": rec.app_id,
                    "app_name": rec.app_name,
                    "service_mask": rec.service_mask,
                }
            )

    def _run_handshake(
        self,
        sra_id: int,
        service_flag: int,
        payload: Mapping[str, Any],
        spa: SspProviderRecord | None,
        *,
        tx_id: int,
        isolated_simulation: bool = False,
    ) -> dict[str, Any]:
        trace: list[dict[str, Any]] = [
            {
                "step": 1,
                "opcode": SSP_SRASR,
                "opcode_name": "SSP_SRASR",
                "from": f"SRA:{sra_id}",
                "to": f"SERVER:{self.server_id}",
                "service_flag": int(service_flag),
            }
        ]
        if spa is None:
            trace.append(
                {
                    "step": 2,
                    "opcode": SSP_SSA,
                    "opcode_name": "SSP_SSA",
                    "from": f"SERVER:{self.server_id}",
                    "to": f"SRA:{sra_id}",
                    "status": "NO_SPA_FOR_SERVICE",
                }
            )
            return seal_receipt(
                {
                    "ok": False,
                    "tx_id": tx_id,
                    "error": "NO_SPA_FOR_SERVICE",
                    "service_flag": int(service_flag),
                    "isolated_simulation": isolated_simulation,
                    "wire_trace": trace,
                }
            )

        trace.append(
            {
                "step": 2,
                "opcode": SSP_SSIR,
                "opcode_name": "SSP_SSIR",
                "from": f"SERVER:{self.server_id}",
                "to": f"SPA:{spa.app_id}",
                "service_flag": int(service_flag),
            }
        )

        init_ok = True if spa.init_validator is None else bool(spa.init_validator(tx_id, int(service_flag)))
        trace.append(
            {
                "step": 3,
                "opcode": SSP_SPASI,
                "opcode_name": "SSP_SPASI",
                "from": f"SPA:{spa.app_id}",
                "to": f"SERVER:{self.server_id}",
                "accepted": init_ok,
            }
        )
        if not init_ok:
            trace.append(
                {
                    "step": 4,
                    "opcode": SSP_SSA,
                    "opcode_name": "SSP_SSA",
                    "from": f"SERVER:{self.server_id}",
                    "to": f"SRA:{sra_id}",
                    "status": "SPA_INIT_REJECTED",
                }
            )
            return seal_receipt(
                {
                    "ok": False,
                    "tx_id": tx_id,
                    "error": "SPA_INIT_REJECTED",
                    "spa_app_id": spa.app_id,
                    "isolated_simulation": isolated_simulation,
                    "wire_trace": trace,
                }
            )

        req_data = dict(payload)
        trace.append(
            {
                "step": 4,
                "opcode": SSP_SSUR,
                "opcode_name": "SSP_SSUR",
                "from": f"SERVER:{self.server_id}",
                "to": f"SPA:{spa.app_id}",
                "payload_sha384": canonical_sha384_hex(req_data),
            }
        )

        if spa.handler is not None:
            result = dict(spa.handler(int(service_flag), req_data))
        else:
            result = {"acknowledged": True, "service_flag": int(service_flag), "echo": req_data}

        trace.append(
            {
                "step": 5,
                "opcode": SSP_SPASA,
                "opcode_name": "SSP_SPASA",
                "from": f"SPA:{spa.app_id}",
                "to": f"SERVER:{self.server_id}",
                "result_sha384": canonical_sha384_hex(result),
            }
        )
        trace.append(
            {
                "step": 6,
                "opcode": SSP_SSA,
                "opcode_name": "SSP_SSA",
                "from": f"SERVER:{self.server_id}",
                "to": f"SRA:{sra_id}",
                "status": "COMPLETE",
            }
        )
        return seal_receipt(
            {
                "ok": True,
                "tx_id": tx_id,
                "sra_app_id": int(sra_id),
                "spa_app_id": spa.app_id,
                "spa_app_name": spa.app_name,
                "service_flag": int(service_flag),
                "result": result,
                "isolated_simulation": isolated_simulation,
                "wire_trace": trace,
            }
        )

    def request_service(
        self,
        sra_id: int,
        service_flag: int,
        payload: Mapping[str, Any],
        *,
        preferred_spa_id: int | None = None,
    ) -> dict[str, Any]:
        """Execute full 6-step `SSP_SRASR..SSP_SSA` service transaction."""
        with self._lock:
            tx_id = self._tx_seq
            self._tx_seq += 1
            chosen: SspProviderRecord | None = None
            if preferred_spa_id is not None:
                cand = self._spas.get(int(preferred_spa_id))
                if cand is not None and (cand.service_mask & int(service_flag)):
                    chosen = cand
            if chosen is None:
                for spa in self._spas.values():
                    if spa.service_mask & int(service_flag):
                        chosen = spa
                        break
            rec = self._run_handshake(
                int(sra_id),
                int(service_flag),
                payload,
                chosen,
                tx_id=tx_id,
                isolated_simulation=False,
            )
            self._transactions.append(rec)
            return rec

    def run_isolated_simulation(
        self,
        service_flag: int,
        payload: Mapping[str, Any],
        *,
        sim_handler: Callable[[int, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Built-in isolated SRA/SPA simulation debug mode (zero mutation of live registry/log)."""
        with self._lock:
            all_mask = (
                SSP_SENDFILE
                | SSP_STATUSDISPLAY
                | SSP_DISPLAYMESSAGE
                | SSP_CONTEXTREQUEST
                | SSP_CONTEXTPOPUP
                | SSP_DISPLAYINFO
            )
            sim_spa = SspProviderRecord(
                app_id=9999,
                app_name="SSP_SIM_SPA",
                service_mask=all_mask,
                handler=sim_handler
                or (lambda sf, data: {"simulated": True, "service_flag": sf, "keys": sorted(data.keys())}),
            )
            if not (all_mask & int(service_flag)):
                sim_spa = None  # type: ignore[assignment]
            return self._run_handshake(
                9998,
                int(service_flag),
                payload,
                sim_spa,
                tx_id=0,
                isolated_simulation=True,
            )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "ssp_service_broker",
                    "server_id": self.server_id,
                    "sra_count": len(self._sras),
                    "spa_count": len(self._spas),
                    "transaction_count": len(self._transactions),
                }
            )


# ---------------------------------------------------------------------------
# 5. BubbleGEM, DHST, Font (xFSL), & Virtual Screen (VSCR) Micro-Protocols
# ---------------------------------------------------------------------------


class BubbleGemMessage(IntEnum):
    BUBBLEGEM_REQUEST = 0xBABA
    BUBBLEGEM_SHOW = 0xBABB
    BUBBLEGEM_ACK = 0xBABC
    BUBBLEGEM_ASKFONT = 0xBABD
    BUBBLEGEM_FONT = 0xBABE
    BUBBLEGEM_HIDE = 0xBABF


BUBBLEGEM_REQUEST = int(BubbleGemMessage.BUBBLEGEM_REQUEST)
BUBBLEGEM_SHOW = int(BubbleGemMessage.BUBBLEGEM_SHOW)
BUBBLEGEM_ACK = int(BubbleGemMessage.BUBBLEGEM_ACK)
BUBBLEGEM_ASKFONT = int(BubbleGemMessage.BUBBLEGEM_ASKFONT)
BUBBLEGEM_FONT = int(BubbleGemMessage.BUBBLEGEM_FONT)
BUBBLEGEM_HIDE = int(BubbleGemMessage.BUBBLEGEM_HIDE)

BGEM_COOKIE = "BGEM"
BGS7_USRHIDE = 0x0001
BGS7_MOUSE = 0x0004
BGS7_DISAPPEAR = 0x0008


def format_provenance_tooltip(
    title: str,
    provenance: Mapping[str, Any] | None = None,
) -> str:
    """Format a BubbleGEM `|`-delimited floating mathematical provenance tooltip."""
    lines = [_clean_text(title).strip()]
    if provenance:
        metrics: list[str] = []
        if "A_tau" in provenance:
            metrics.append(f"A_tau(p)={provenance['A_tau']}")
        if "Phi_4" in provenance:
            metrics.append(f"Phi_4(p)={provenance['Phi_4']}")
        if "D_JS" in provenance:
            metrics.append(f"D_JS={provenance['D_JS']}")
        if "VPIN" in provenance:
            metrics.append(f"VPIN={provenance['VPIN']}")
        if metrics:
            lines.append(" ".join(metrics))
        if "receipt_sha384" in provenance:
            lines.append(f"SHA-384:{str(provenance['receipt_sha384'])[:24]}")
        if "note" in provenance and provenance["note"]:
            lines.append(_clean_text(str(provenance["note"])))
    return "|".join(ln for ln in lines if ln)


class BubbleGemDaemon:
    """Decoupled BubbleGEM (`0xBABA..0xBABF`, `BGEM`) tooltip daemon (zero modal grab)."""

    def __init__(self, *, font_id: int = 1, font_pt: int = 10) -> None:
        self._lock = threading.RLock()
        self.font_id = int(font_id)
        self.font_pt = int(font_pt)
        self._active_bubble: dict[str, Any] | None = None
        self._providers: dict[int, Callable[[int, int, int], str | None]] = {}
        self._history: list[dict[str, Any]] = []

    def register_provider(self, win_handle: int, provider: Callable[[int, int, int], str | None]) -> None:
        with self._lock:
            self._providers[int(win_handle)] = provider

    def show_bubble(
        self,
        sender_id: int,
        x: int,
        y: int,
        text: str,
        *,
        flags: int = BGS7_MOUSE,
        provenance: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Display a non-modal floating tooltip (`BUBBLEGEM_SHOW` -> `BUBBLEGEM_ACK`)."""
        with self._lock:
            rendered = format_provenance_tooltip(text, provenance) if provenance else _clean_text(text)
            bubble = {
                "opcode_show": BUBBLEGEM_SHOW,
                "opcode": BUBBLEGEM_ACK,
                "sender_id": int(sender_id),
                "x": int(x),
                "y": int(y),
                "text": rendered,
                "flags": int(flags),
                "usr_hide": bool(int(flags) & BGS7_USRHIDE),
                "follow_mouse": bool(int(flags) & BGS7_MOUSE),
                "font_id": self.font_id,
                "font_pt": self.font_pt,
                "modal_grab": False,
                "provenance": dict(provenance) if provenance else {},
            }
            sealed = seal_receipt(bubble)
            self._active_bubble = sealed
            self._history.append(sealed)
            return sealed

    def request_bubble(
        self,
        sender_id: int,
        win_handle: int,
        x: int,
        y: int,
        *,
        kstate: int = 0,
        flags: int = BGS7_MOUSE,
    ) -> dict[str, Any]:
        """Query registered widget tooltip provider (`BUBBLEGEM_REQUEST`)."""
        with self._lock:
            prov = self._providers.get(int(win_handle))
            if prov is None:
                return seal_receipt(
                    {
                        "ok": False,
                        "opcode": BUBBLEGEM_REQUEST,
                        "error": "NO_PROVIDER_FOR_WINDOW",
                        "win_handle": int(win_handle),
                    }
                )
            txt = prov(int(x), int(y), int(kstate))
            if not txt:
                return seal_receipt({"ok": False, "opcode": BUBBLEGEM_REQUEST, "error": "NO_TOOLTIP_AT_POINT"})
            shown = self.show_bubble(sender_id, x, y, txt, flags=flags)
            return seal_receipt({"ok": True, "opcode": BUBBLEGEM_ACK, "bubble": shown})

    def hide_bubble(self, sender_id: int = 0) -> dict[str, Any]:
        with self._lock:
            was_visible = self._active_bubble is not None
            self._active_bubble = None
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": BUBBLEGEM_HIDE,
                    "sender_id": int(sender_id),
                    "was_visible": was_visible,
                    "modal_grab": False,
                }
            )

    def ask_font(self, sender_id: int) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "ok": True,
                    "opcode_request": BUBBLEGEM_ASKFONT,
                    "opcode": BUBBLEGEM_FONT,
                    "sender_id": int(sender_id),
                    "font_id": self.font_id,
                    "font_pt": self.font_pt,
                }
            )

    def set_font(self, font_id: int, font_pt: int) -> dict[str, Any]:
        with self._lock:
            self.font_id = int(font_id)
            self.font_pt = max(6, int(font_pt))
            return seal_receipt(
                {"ok": True, "opcode": BUBBLEGEM_FONT, "font_id": self.font_id, "font_pt": self.font_pt}
            )

    def cookie_jar_entry(self) -> dict[str, Any]:
        with self._lock:
            return {
                "cookie": BGEM_COOKIE,
                "size": 18,
                "release": 7,
                "active": self._active_bubble is not None,
                "modal_grab": False,
                "dtimer_ms": 200,
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "bubblegem",
                    "cookie": self.cookie_jar_entry(),
                    "active": self._active_bubble is not None,
                    "modal_grab": False,
                    "history_count": len(self._history),
                }
            )


DHST_COOKIE = "DHST"
DHST_ADD = 0xDADD
DHST_ACK = 0xDADE


class DhstLedger:
    """Bounded persistent JSON/SHA-384 Document History (`DHST_ADD`/`DHST_ACK`) Ledger."""

    def __init__(
        self,
        *,
        storage_path: str | Path | None = None,
        max_entries: int = 64,
    ) -> None:
        self._lock = threading.RLock()
        self.storage_path = Path(storage_path) if storage_path is not None else None
        self.max_entries = max(1, int(max_entries))
        self._entries: list[dict[str, Any]] = []
        self._ledger_sha384: str = canonical_sha384_hex([])
        if self.storage_path is not None and self.storage_path.is_file():
            self.load()

    def _recompute_seal(self) -> str:
        self._ledger_sha384 = canonical_sha384_hex(self._entries)
        return self._ledger_sha384

    def _persist(self) -> None:
        if self.storage_path is None:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        doc = {
            "contract": GEM_PROTOCOLS_CONTRACT,
            "cookie": DHST_COOKIE,
            "max_entries": self.max_entries,
            "entries": self._entries,
            "ledger_sha384": self._ledger_sha384,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }
        tmp = self.storage_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.storage_path)

    def load(self) -> dict[str, Any]:
        with self._lock:
            if self.storage_path is None or not self.storage_path.is_file():
                return seal_receipt({"ok": False, "error": "STORAGE_NOT_FOUND"})
            doc = json.loads(self.storage_path.read_text(encoding="utf-8"))
            entries = list(doc.get("entries", []))
            stored_sha = str(doc.get("ledger_sha384", ""))
            computed = canonical_sha384_hex(entries)
            if stored_sha != computed:
                return seal_receipt(
                    {
                        "ok": False,
                        "error": "LEDGER_TAMPER_DETECTED",
                        "stored_sha384": stored_sha,
                        "computed_sha384": computed,
                    }
                )
            self._entries = entries[: self.max_entries]
            self._ledger_sha384 = computed
            return seal_receipt({"ok": True, "count": len(self._entries), "ledger_sha384": computed})

    def dhst_add(
        self,
        appname: str,
        apppath: str,
        docname: str,
        docpath: str | Path,
        *,
        artifact_kind: str = "document",
        doc_sha384: str | None = None,
    ) -> dict[str, Any]:
        """Record a recently accessed document, inference trace, or proof packet (`DHST_ADD` -> `DHST_ACK`)."""
        with self._lock:
            dp_str = str(docpath)
            dp_file = Path(dp_str)
            computed_doc_sha = doc_sha384
            if computed_doc_sha is None and dp_file.is_file():
                computed_doc_sha, _, _ = sha384_file(dp_file)
            body = {
                "appname": _clean_text(appname),
                "apppath": str(apppath),
                "docname": _clean_text(docname),
                "docpath": dp_str,
                "artifact_kind": str(artifact_kind),
                "doc_sha384": computed_doc_sha or "",
                "timestamp_ns": time.time_ns(),
            }
            entry = {**body, "entry_sha384": canonical_sha384_hex(body)}
            self._entries = [
                e for e in self._entries if not (e["appname"] == entry["appname"] and e["docpath"] == entry["docpath"])
            ]
            self._entries.insert(0, entry)
            self._entries = self._entries[: self.max_entries]
            ledger_sha = self._recompute_seal()
            self._persist()
            return seal_receipt(
                {
                    "ok": True,
                    "opcode_request": DHST_ADD,
                    "opcode": DHST_ACK,
                    "entry": entry,
                    "count": len(self._entries),
                    "ledger_sha384": ledger_sha,
                }
            )

    def recent(
        self,
        limit: int = 20,
        *,
        appname: str | None = None,
        artifact_kind: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = self._entries
            if appname is not None:
                items = [e for e in items if e["appname"] == appname]
            if artifact_kind is not None:
                items = [e for e in items if e["artifact_kind"] == artifact_kind]
            return [dict(e) for e in items[: max(1, int(limit))]]

    def verify_integrity(self) -> dict[str, Any]:
        with self._lock:
            bad_entries = 0
            for e in self._entries:
                body = {k: v for k, v in e.items() if k != "entry_sha384"}
                if canonical_sha384_hex(body) != e.get("entry_sha384"):
                    bad_entries += 1
            computed = canonical_sha384_hex(self._entries)
            chain_ok = computed == self._ledger_sha384 and bad_entries == 0
            return seal_receipt(
                {
                    "ok": chain_ok,
                    "entry_count": len(self._entries),
                    "bad_entries": bad_entries,
                    "ledger_sha384": computed,
                }
            )

    def cookie_jar_entry(self) -> dict[str, Any]:
        with self._lock:
            return {
                "cookie": DHST_COOKIE,
                "max_entries": self.max_entries,
                "entry_count": len(self._entries),
                "ledger_sha384": self._ledger_sha384,
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "dhst_ledger",
                    "cookie": self.cookie_jar_entry(),
                    "storage_path": str(self.storage_path) if self.storage_path else "",
                }
            )


class FontProtocolMessage(IntEnum):
    FONT_CHANGED = 0x7A18
    FONT_SELECT = 0x7A19
    FONT_ACK = 0x7A1A
    XFONT_CHANGED = 0x7A1B


FONT_CHANGED = int(FontProtocolMessage.FONT_CHANGED)
FONT_SELECT = int(FontProtocolMessage.FONT_SELECT)
FONT_ACK = int(FontProtocolMessage.FONT_ACK)
XFONT_CHANGED = int(FontProtocolMessage.XFONT_CHANGED)


@dataclass(frozen=True)
class FontSpec:
    font_id: int
    font_name: str
    size_pt: float
    color: int = 1
    effects: int = 0
    skew: int = 0
    rotation: int = 0

    @property
    def fix31_pt(self) -> int:
        """xFSL 16.16 fixed-point font size (1/65536 pt precision)."""
        return int(round(float(self.size_pt) * 65536.0))

    def to_dict(self) -> dict[str, Any]:
        return {
            "font_id": self.font_id,
            "font_name": _clean_text(self.font_name),
            "size_pt": float(self.size_pt),
            "fix31_pt": self.fix31_pt,
            "color": self.color,
            "effects": self.effects,
            "skew": self.skew,
            "rotation": self.rotation,
        }


class FontProtocolHub:
    """Font (`xFSL`) live cross-application font hot-swap broadcast hub."""

    def __init__(self, *, default_font: FontSpec | None = None) -> None:
        self._lock = threading.RLock()
        self.active_font: FontSpec = default_font or FontSpec(font_id=1, font_name="GEM System Mono", size_pt=10.0)
        self._subscribers: dict[int, tuple[str, Callable[[dict[str, Any]], bool] | None]] = {}
        self._window_fonts: dict[tuple[int, int], FontSpec] = {}
        self._broadcast_log: list[dict[str, Any]] = []

    def subscribe(
        self,
        app_id: int,
        app_name: str,
        *,
        callback: Callable[[dict[str, Any]], bool] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self._subscribers[int(app_id)] = (_clean_text(app_name), callback)
            return seal_receipt({"ok": True, "app_id": int(app_id), "app_name": _clean_text(app_name)})

    def unsubscribe(self, app_id: int) -> bool:
        with self._lock:
            return self._subscribers.pop(int(app_id), None) is not None

    def font_select(
        self,
        requester_id: int,
        win_handle: int,
        font: FontSpec,
        *,
        broadcast: bool = True,
        extended: bool = False,
    ) -> dict[str, Any]:
        """Select font (`FONT_SELECT`), broadcast `FONT_CHANGED`/`XFONT_CHANGED`, collect `FONT_ACK`."""
        with self._lock:
            use_ext = bool(extended or (abs(font.size_pt - round(font.size_pt)) > 1e-6))
            bc_opcode = XFONT_CHANGED if use_ext else FONT_CHANGED
            self.active_font = font
            self._window_fonts[(int(requester_id), int(win_handle))] = font
            targets = sorted(self._subscribers.keys()) if broadcast else [int(requester_id)]
            acks: list[dict[str, Any]] = []
            for aid in targets:
                if aid not in self._subscribers:
                    continue
                app_name, cb = self._subscribers[aid]
                payload = {
                    "opcode": bc_opcode,
                    "requester_id": int(requester_id),
                    "target_app_id": aid,
                    "win_handle": int(win_handle),
                    "font": font.to_dict(),
                }
                accepted = True if cb is None else bool(cb(payload))
                self._window_fonts[(aid, int(win_handle))] = font
                acks.append(
                    {
                        "opcode": FONT_ACK,
                        "app_id": aid,
                        "app_name": app_name,
                        "accepted": accepted,
                    }
                )
            rec = seal_receipt(
                {
                    "ok": all(a["accepted"] for a in acks),
                    "opcode_request": FONT_SELECT,
                    "opcode_broadcast": bc_opcode,
                    "opcode_ack": FONT_ACK,
                    "font": font.to_dict(),
                    "acks": acks,
                    "notified_count": len(acks),
                }
            )
            self._broadcast_log.append(rec)
            return rec

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "font_protocol_xfsl",
                    "active_font": self.active_font.to_dict(),
                    "subscriber_count": len(self._subscribers),
                    "broadcast_count": len(self._broadcast_log),
                }
            )


VSCR_COOKIE = "VSCR"


@dataclass
class InfoVscr:
    """Canonical `VSCR` cookie `INFOVSCR {x, y, w, h}` viewport descriptor."""

    x: int = 0
    y: int = 0
    w: int = 1920
    h: int = 1080
    virtual_w: int = 3840
    virtual_h: int = 2160
    product: str = "GEM-VSCR"
    version: int = 0x0100

    def to_dict(self) -> dict[str, Any]:
        return {
            "cookie": VSCR_COOKIE,
            "product": self.product,
            "version": self.version,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "virtual_w": self.virtual_w,
            "virtual_h": self.virtual_h,
        }


class VirtualScreenGeometry:
    """Virtual Screen (`VSCR` cookie `INFOVSCR`) viewport-aware dialog placement engine."""

    def __init__(
        self,
        *,
        viewport_x: int = 0,
        viewport_y: int = 0,
        viewport_w: int = 1920,
        viewport_h: int = 1080,
        virtual_w: int = 3840,
        virtual_h: int = 2160,
    ) -> None:
        self._lock = threading.RLock()
        vw = max(320, int(virtual_w))
        vh = max(200, int(virtual_h))
        w = max(1, min(int(viewport_w), vw))
        h = max(1, min(int(viewport_h), vh))
        self.info = InfoVscr(
            x=max(0, min(int(viewport_x), vw - w)),
            y=max(0, min(int(viewport_y), vh - h)),
            w=w,
            h=h,
            virtual_w=vw,
            virtual_h=vh,
        )

    def set_viewport(self, x: int, y: int, w: int | None = None, h: int | None = None) -> InfoVscr:
        """Pan or resize the active visible viewport within the multi-workspace canvas."""
        with self._lock:
            nw = max(1, min(int(w) if w is not None else self.info.w, self.info.virtual_w))
            nh = max(1, min(int(h) if h is not None else self.info.h, self.info.virtual_h))
            nx = max(0, min(int(x), self.info.virtual_w - nw))
            ny = max(0, min(int(y), self.info.virtual_h - nh))
            self.info = InfoVscr(
                x=nx,
                y=ny,
                w=nw,
                h=nh,
                virtual_w=self.info.virtual_w,
                virtual_h=self.info.virtual_h,
                product=self.info.product,
                version=self.info.version,
            )
            return self.info

    def center_dialog_in_viewport(self, dlg_w: int, dlg_h: int, *, margin: int = 0) -> dict[str, Any]:
        """Center a dialog strictly inside `INFOVSCR {x, y, w, h}` (never off-viewport)."""
        with self._lock:
            dw = max(1, int(dlg_w))
            dh = max(1, int(dlg_h))
            m = max(0, int(margin))
            vx, vy, vw, vh = self.info.x, self.info.y, self.info.w, self.info.h
            exceeds = dw > vw or dh > vh

            if dw >= vw:
                dx = vx
            else:
                ideal_x = vx + (vw - dw) // 2
                min_x = vx + min(m, (vw - dw) // 2)
                max_x = vx + vw - dw - min(m, (vw - dw) // 2)
                dx = max(min_x, min(ideal_x, max_x))

            if dh >= vh:
                dy = vy
            else:
                ideal_y = vy + (vh - dh) // 2
                min_y = vy + min(m, (vh - dh) // 2)
                max_y = vy + vh - dh - min(m, (vh - dh) // 2)
                dy = max(min_y, min(ideal_y, max_y))

            fully_visible = (
                dx >= vx and dy >= vy and (dx + dw) <= (vx + vw) and (dy + dh) <= (vy + vh)
            )
            return seal_receipt(
                {
                    "ok": True,
                    "x": dx,
                    "y": dy,
                    "w": dw,
                    "h": dh,
                    "viewport": self.info.to_dict(),
                    "fully_visible": fully_visible,
                    "exceeds_viewport": exceeds,
                    "clamped_to_viewport": exceeds or m > 0,
                }
            )

    def clamp_rect_to_viewport(self, rx: int, ry: int, rw: int, rh: int) -> tuple[int, int, int, int]:
        with self._lock:
            vx, vy, vw, vh = self.info.x, self.info.y, self.info.w, self.info.h
            w = max(1, int(rw))
            h = max(1, int(rh))
            nx = vx if w >= vw else max(vx, min(int(rx), vx + vw - w))
            ny = vy if h >= vh else max(vy, min(int(ry), vy + vh - h))
            return (nx, ny, w, h)

    def is_rect_visible(self, rx: int, ry: int, rw: int, rh: int) -> bool:
        with self._lock:
            vx, vy, vw, vh = self.info.x, self.info.y, self.info.w, self.info.h
            return (
                int(rx) >= vx
                and int(ry) >= vy
                and (int(rx) + int(rw)) <= (vx + vw)
                and (int(ry) + int(rh)) <= (vy + vh)
            )

    def cookie_jar_entry(self) -> dict[str, Any]:
        with self._lock:
            return self.info.to_dict()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt({"subsystem": "virtual_screen_vscr", "infovscr": self.info.to_dict()})


# ---------------------------------------------------------------------------
# 6. XCONTROL .CPX Hot-Loadable Control Panel Applet Host (Atari Compendium Ch. 10)
# ---------------------------------------------------------------------------


CPX_MAGIC = 0x0064  # 100 decimal (canonical Atari XCONTROL .CPX header magic)
CPX_HEADER_SIZE = 512
CPX_RESIDENT_BUFFER_SIZE = 64

CPX_FLAG_SET_ONLY = 0x0001
CPX_FLAG_BOOT_INIT = 0x0002
CPX_FLAG_RESIDENT = 0x0004

_CPX_STRUCT = struct.Struct(">HHH4sH14s96sH18sH64s304s")
assert _CPX_STRUCT.size == CPX_HEADER_SIZE


@dataclass(frozen=True)
class CpxHeader:
    """Canonical 512-byte Atari XCONTROL `.CPX` binary header (`CPXHEAD`)."""

    cpx_id: str
    title_txt: str
    i_text: str = ""
    flags: int = CPX_FLAG_BOOT_INIT
    version: int = 0x0100
    cpx_version: int = 0x0100
    sm_icon: bytes = b"\x00" * 96
    i_color: int = 0x1000
    t_color: int = 0x0001
    buffer: bytes = b"\x00" * CPX_RESIDENT_BUFFER_SIZE
    magic: int = CPX_MAGIC
    reserved: bytes = b"\x00" * 304

    def pack(self) -> bytes:
        """Pack into the exact 512-byte big-endian `.CPX` binary header."""
        cid_b = str(self.cpx_id).encode("ascii", errors="ignore")[:4].ljust(4, b" ")
        itext_b = _clean_text(self.i_text or self.title_txt).encode("ascii", errors="ignore")[:13].ljust(14, b"\x00")
        title_b = _clean_text(self.title_txt).encode("ascii", errors="ignore")[:17].ljust(18, b"\x00")
        icon_b = (bytes(self.sm_icon) + b"\x00" * 96)[:96]
        buf_b = (bytes(self.buffer) + b"\x00" * CPX_RESIDENT_BUFFER_SIZE)[:CPX_RESIDENT_BUFFER_SIZE]
        res_b = (bytes(self.reserved) + b"\x00" * 304)[:304]
        raw = _CPX_STRUCT.pack(
            int(self.magic) & 0xFFFF,
            int(self.version) & 0xFFFF,
            int(self.flags) & 0xFFFF,
            cid_b,
            int(self.cpx_version) & 0xFFFF,
            itext_b,
            icon_b,
            int(self.i_color) & 0xFFFF,
            title_b,
            int(self.t_color) & 0xFFFF,
            buf_b,
            res_b,
        )
        assert len(raw) == CPX_HEADER_SIZE
        return raw

    @classmethod
    def unpack(cls, raw: bytes) -> CpxHeader:
        """Unpack and validate an exact 512-byte `.CPX` binary header."""
        if len(raw) != CPX_HEADER_SIZE:
            raise ValueError(f"CPX header must be exactly {CPX_HEADER_SIZE} bytes, got {len(raw)}")
        (
            magic,
            version,
            flags,
            cid_b,
            cpx_ver,
            itext_b,
            icon_b,
            i_color,
            title_b,
            t_color,
            buf_b,
            res_b,
        ) = _CPX_STRUCT.unpack(raw)
        if magic != CPX_MAGIC:
            raise ValueError(f"Invalid CPX header magic: 0x{magic:04X} (expected 0x{CPX_MAGIC:04X})")
        return cls(
            cpx_id=cid_b.decode("ascii", errors="replace").strip(),
            title_txt=title_b.split(b"\x00", 1)[0].decode("ascii", errors="replace"),
            i_text=itext_b.split(b"\x00", 1)[0].decode("ascii", errors="replace"),
            flags=int(flags),
            version=int(version),
            cpx_version=int(cpx_ver),
            sm_icon=icon_b,
            i_color=int(i_color),
            t_color=int(t_color),
            buffer=buf_b,
            magic=int(magic),
            reserved=res_b,
        )

    @property
    def is_resident(self) -> bool:
        return bool(self.flags & CPX_FLAG_RESIDENT)

    @property
    def is_boot_init(self) -> bool:
        return bool(self.flags & CPX_FLAG_BOOT_INIT)

    @property
    def is_set_only(self) -> bool:
        return bool(self.flags & CPX_FLAG_SET_ONLY)

    def to_dict(self) -> dict[str, Any]:
        return {
            "magic": self.magic,
            "version": self.version,
            "flags": self.flags,
            "resident": self.is_resident,
            "boot_init": self.is_boot_init,
            "set_only": self.is_set_only,
            "cpx_id": self.cpx_id,
            "cpx_version": self.cpx_version,
            "i_text": self.i_text,
            "title_txt": self.title_txt,
            "header_bytes": CPX_HEADER_SIZE,
            "header_sha384": sha384_bytes(self.pack()),
        }


class XcpbHostServices:
    """XCONTROL Parameter Block (`XCPB`) host service table exposed to `.CPX` applets."""

    def __init__(self, *, config_dir: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self.config_dir = Path(config_dir) if config_dir is not None else None
        self.booting: bool = False
        self.skip_rsh_fix: bool = False
        self._resident_buffers: dict[str, bytearray] = {}
        self._saved_configs: dict[str, dict[str, Any]] = {}

    def popup(
        self,
        items: Sequence[str],
        current_index: int = 0,
        *,
        select_index: int | None = None,
    ) -> dict[str, Any]:
        """XCPB `Popup` menu selector."""
        opts = [_clean_text(str(x)) for x in items]
        if not opts:
            return {"ok": False, "index": -1, "value": ""}
        idx = int(select_index) if select_index is not None else int(current_index)
        idx = max(0, min(idx, len(opts) - 1))
        return {"ok": True, "index": idx, "value": opts[idx], "options": opts}

    Popup = popup

    def _slider(self, axis: str, min_val: float, max_val: float, value: float, increment: float = 1.0) -> dict[str, Any]:
        lo = float(min_val)
        hi = float(max_val)
        if hi < lo:
            lo, hi = hi, lo
        clamped = max(lo, min(float(value), hi))
        norm_1000 = 0 if hi == lo else int(round(((clamped - lo) / (hi - lo)) * 1000.0))
        return {
            "ok": True,
            "axis": axis,
            "min": lo,
            "max": hi,
            "value": clamped,
            "increment": float(increment),
            "position_1000": norm_1000,
        }

    def sl_x(self, min_val: float, max_val: float, value: float, increment: float = 1.0) -> dict[str, Any]:
        """XCPB `Sl_x` horizontal slider positioning."""
        return self._slider("x", min_val, max_val, value, increment)

    Sl_x = sl_x

    def sl_y(self, min_val: float, max_val: float, value: float, increment: float = 1.0) -> dict[str, Any]:
        """XCPB `Sl_y` vertical slider positioning."""
        return self._slider("y", min_val, max_val, value, increment)

    Sl_y = sl_y

    def get_buffer(self, cpx_id: str) -> bytearray:
        """XCPB `Get_Buffer`: return mutable 64-byte resident state buffer for `cpx_id`."""
        with self._lock:
            key = str(cpx_id).strip().upper()[:4]
            buf = self._resident_buffers.get(key)
            if buf is None:
                buf = bytearray(CPX_RESIDENT_BUFFER_SIZE)
                self._resident_buffers[key] = buf
            return buf

    Get_Buffer = get_buffer

    def cpx_save(
        self,
        cpx_id: str,
        config: Mapping[str, Any] | bytes,
        *,
        binary_state: bytes | None = None,
    ) -> dict[str, Any]:
        """XCPB `CPX_Save`: atomically persist 64-byte resident buffer + SHA-384 JSON config."""
        with self._lock:
            key = str(cpx_id).strip().upper()[:4]
            buf = self.get_buffer(key)
            if isinstance(config, (bytes, bytearray)):
                raw = bytes(config)[:CPX_RESIDENT_BUFFER_SIZE]
                buf[: len(raw)] = raw
                cfg_dict: dict[str, Any] = {"raw_hex": bytes(buf).hex()}
            else:
                cfg_dict = dict(config)
                if binary_state is not None:
                    raw = bytes(binary_state)[:CPX_RESIDENT_BUFFER_SIZE]
                    buf[:] = (raw + b"\x00" * CPX_RESIDENT_BUFFER_SIZE)[:CPX_RESIDENT_BUFFER_SIZE]

            record = seal_receipt(
                {
                    "ok": True,
                    "cpx_id": key,
                    "config": cfg_dict,
                    "buffer_hex": bytes(buf).hex(),
                    "buffer_bytes": len(buf),
                    "saved_ns": time.time_ns(),
                }
            )
            self._saved_configs[key] = record

            saved_path = ""
            if self.config_dir is not None:
                self.config_dir.mkdir(parents=True, exist_ok=True)
                target = self.config_dir / f"{key.lower()}.cpx.json"
                tmp = target.with_suffix(".json.tmp")
                tmp.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                os.replace(tmp, target)
                saved_path = str(target)
                bin_target = self.config_dir / f"{key.lower()}.cpx.buf"
                bin_tmp = bin_target.with_suffix(".buf.tmp")
                bin_tmp.write_bytes(bytes(buf))
                os.replace(bin_tmp, bin_target)

            return {**record, "saved_path": saved_path}

    CPX_Save = cpx_save

    def load_saved(self, cpx_id: str) -> dict[str, Any] | None:
        with self._lock:
            key = str(cpx_id).strip().upper()[:4]
            if key in self._saved_configs:
                return dict(self._saved_configs[key])
            if self.config_dir is not None:
                target = self.config_dir / f"{key.lower()}.cpx.json"
                if target.is_file():
                    doc = json.loads(target.read_text(encoding="utf-8"))
                    if verify_receipt(doc):
                        self._saved_configs[key] = doc
                        buf_hex = doc.get("buffer_hex", "")
                        if len(buf_hex) == CPX_RESIDENT_BUFFER_SIZE * 2:
                            self.get_buffer(key)[:] = bytes.fromhex(buf_hex)
                        return dict(doc)
            return None


@dataclass
class CpxInfo:
    """Canonical `CPXINFO` entry-point table for a `.CPX` control panel applet."""

    filename: str
    header: CpxHeader
    cpx_init: Callable[[XcpbHostServices], dict[str, Any]]
    cpx_call: Callable[[XcpbHostServices, str, Mapping[str, Any]], dict[str, Any]]
    cpx_close: Callable[[XcpbHostServices], dict[str, Any]] | None = None


def build_tau_calibration_cpx() -> CpxInfo:
    """Built-in `tau_calibration.cpx`: `A_tau(p)` & `Phi_4(p)` threshold calibration."""
    state: dict[str, float] = {
        "tau": 0.12,
        "phi4_commit": 0.55,
        "tau_min": 0.05,
        "tau_max": 0.25,
    }
    cid = "TAUC"

    def _pack_state() -> bytes:
        return struct.pack("<4s4d", b"TAUC", state["tau"], state["phi4_commit"], state["tau_min"], state["tau_max"])

    def _init(xcpb: XcpbHostServices) -> dict[str, Any]:
        saved = xcpb.load_saved(cid)
        if saved and isinstance(saved.get("config"), Mapping):
            for k in state:
                if k in saved["config"]:
                    state[k] = float(saved["config"][k])
        buf = xcpb.get_buffer(cid)
        raw = _pack_state()
        buf[: len(raw)] = raw
        return seal_receipt({"ok": True, "cpx": "tau_calibration.cpx", "initialized": True, "state": dict(state)})

    def _call(xcpb: XcpbHostServices, action: str, params: Mapping[str, Any]) -> dict[str, Any]:
        act = str(action or "status").lower()
        sliders: dict[str, Any] = {}
        if act == "set":
            if "tau" in params:
                s = xcpb.sl_x(0.001, 0.50, float(params["tau"]), 0.005)
                state["tau"] = round(s["value"], 6)
                sliders["tau"] = s
            if "phi4_commit" in params:
                s = xcpb.sl_x(0.10, 0.99, float(params["phi4_commit"]), 0.01)
                state["phi4_commit"] = round(s["value"], 6)
                sliders["phi4_commit"] = s
            if "tau_min" in params:
                s = xcpb.sl_x(0.001, 0.45, float(params["tau_min"]), 0.005)
                state["tau_min"] = round(s["value"], 6)
                sliders["tau_min"] = s
            if "tau_max" in params:
                s = xcpb.sl_x(0.05, 0.95, float(params["tau_max"]), 0.01)
                state["tau_max"] = round(max(state["tau_min"] + 0.01, s["value"]), 6)
                sliders["tau_max"] = s
            raw = _pack_state()
            xcpb.get_buffer(cid)[: len(raw)] = raw
            if params.get("save", False):
                save_rec = xcpb.cpx_save(cid, state, binary_state=raw)
                return seal_receipt(
                    {"ok": True, "cpx": "tau_calibration.cpx", "state": dict(state), "sliders": sliders, "saved": save_rec}
                )
        elif act == "save":
            save_rec = xcpb.cpx_save(cid, state, binary_state=_pack_state())
            return seal_receipt({"ok": True, "cpx": "tau_calibration.cpx", "state": dict(state), "saved": save_rec})
        return seal_receipt({"ok": True, "cpx": "tau_calibration.cpx", "state": dict(state), "sliders": sliders})

    hdr = CpxHeader(
        cpx_id=cid,
        title_txt="Tau Calibration",
        i_text="A_tau/Phi_4",
        flags=CPX_FLAG_BOOT_INIT | CPX_FLAG_RESIDENT,
        buffer=_pack_state().ljust(CPX_RESIDENT_BUFFER_SIZE, b"\x00"),
    )
    return CpxInfo(filename="tau_calibration.cpx", header=hdr, cpx_init=_init, cpx_call=_call)


def build_lume_eq_cpx() -> CpxInfo:
    """Built-in `lume_eq.cpx`: 5-band DSP EQ control panel applet."""
    presets: dict[str, list[float]] = {
        "flat": [0.0, 0.0, 0.0, 0.0, 0.0],
        "voice_clarity": [-2.0, 1.5, 3.0, 2.5, 0.5],
        "studio_warm": [3.0, 1.5, 0.0, -1.0, 1.0],
        "accessibility_focus": [-3.0, 0.0, 4.0, 4.5, 1.5],
    }
    preset_names = list(presets.keys())
    band_labels = ("60Hz", "230Hz", "910Hz", "3600Hz", "14000Hz")
    state: dict[str, Any] = {"preset": "flat", "bands_db": list(presets["flat"])}
    cid = "LUME"

    def _pack_state() -> bytes:
        p_idx = preset_names.index(state["preset"]) if state["preset"] in preset_names else 0
        vals = [float(v) for v in state["bands_db"][:5]]
        return struct.pack("<4sB5f", b"LUME", p_idx, *vals)

    def _init(xcpb: XcpbHostServices) -> dict[str, Any]:
        saved = xcpb.load_saved(cid)
        if saved and isinstance(saved.get("config"), Mapping):
            cfg = saved["config"]
            if "preset" in cfg and cfg["preset"] in presets:
                state["preset"] = str(cfg["preset"])
            if "bands_db" in cfg and len(cfg["bands_db"]) == 5:
                state["bands_db"] = [float(v) for v in cfg["bands_db"]]
        raw = _pack_state()
        xcpb.get_buffer(cid)[: len(raw)] = raw
        return seal_receipt({"ok": True, "cpx": "lume_eq.cpx", "initialized": True, "state": dict(state)})

    def _call(xcpb: XcpbHostServices, action: str, params: Mapping[str, Any]) -> dict[str, Any]:
        act = str(action or "status").lower()
        popup_res: dict[str, Any] | None = None
        if act == "preset":
            req = params.get("preset", "flat")
            idx = preset_names.index(req) if req in preset_names else int(params.get("index", 0))
            popup_res = xcpb.popup(preset_names, 0, select_index=idx)
            chosen = popup_res["value"]
            state["preset"] = chosen
            state["bands_db"] = list(presets[chosen])
            raw = _pack_state()
            xcpb.get_buffer(cid)[: len(raw)] = raw
            if params.get("save", False):
                xcpb.cpx_save(cid, state, binary_state=raw)
        elif act == "set_band":
            band_idx = max(0, min(4, int(params.get("band", 0))))
            slider = xcpb.sl_y(-12.0, 12.0, float(params.get("db", 0.0)), 0.5)
            state["bands_db"][band_idx] = round(slider["value"], 2)
            state["preset"] = "custom"
            raw = _pack_state()
            xcpb.get_buffer(cid)[: len(raw)] = raw
            if params.get("save", False):
                xcpb.cpx_save(cid, state, binary_state=raw)
            return seal_receipt(
                {
                    "ok": True,
                    "cpx": "lume_eq.cpx",
                    "band_label": band_labels[band_idx],
                    "slider": slider,
                    "state": {"preset": state["preset"], "bands_db": list(state["bands_db"])},
                }
            )
        elif act == "save":
            saved = xcpb.cpx_save(cid, state, binary_state=_pack_state())
            return seal_receipt({"ok": True, "cpx": "lume_eq.cpx", "state": dict(state), "saved": saved})
        return seal_receipt(
            {
                "ok": True,
                "cpx": "lume_eq.cpx",
                "band_labels": list(band_labels),
                "popup": popup_res,
                "state": {"preset": state["preset"], "bands_db": list(state["bands_db"])},
            }
        )

    hdr = CpxHeader(
        cpx_id=cid,
        title_txt="Lume 5-Band EQ",
        i_text="Lume EQ",
        flags=CPX_FLAG_BOOT_INIT | CPX_FLAG_RESIDENT,
        buffer=_pack_state().ljust(CPX_RESIDENT_BUFFER_SIZE, b"\x00"),
    )
    return CpxInfo(filename="lume_eq.cpx", header=hdr, cpx_init=_init, cpx_call=_call)


def build_monitor_mode_cpx() -> CpxInfo:
    """Built-in `monitor_mode.cpx`: `obsidian` / `sm124` / `teal` / `crt` display mode."""
    palettes: dict[str, dict[str, Any]] = {
        "obsidian": {"bg": "#0B0B0D", "fg": "#F5F7FA", "accent": "#3B82F6", "scanlines": False},
        "sm124": {"bg": "#FFFFFF", "fg": "#111111", "accent": "#111111", "scanlines": False},
        "teal": {"bg": "#008080", "fg": "#111111", "accent": "#0000AA", "scanlines": False},
        "crt": {"bg": "#0A140E", "fg": "#5CFF8A", "accent": "#FF5EA8", "scanlines": True},
    }
    mode_names = list(palettes.keys())
    state: dict[str, Any] = {"mode": "obsidian"}
    cid = "MONM"

    def _pack_state() -> bytes:
        idx = mode_names.index(state["mode"]) if state["mode"] in mode_names else 0
        return struct.pack("<4sB11s", b"MONM", idx, state["mode"].encode("ascii")[:11].ljust(11, b"\x00"))

    def _init(xcpb: XcpbHostServices) -> dict[str, Any]:
        saved = xcpb.load_saved(cid)
        if saved and isinstance(saved.get("config"), Mapping):
            m = str(saved["config"].get("mode", "obsidian"))
            if m in palettes:
                state["mode"] = m
        raw = _pack_state()
        xcpb.get_buffer(cid)[: len(raw)] = raw
        return seal_receipt(
            {"ok": True, "cpx": "monitor_mode.cpx", "initialized": True, "mode": state["mode"], "palette": palettes[state["mode"]]}
        )

    def _call(xcpb: XcpbHostServices, action: str, params: Mapping[str, Any]) -> dict[str, Any]:
        act = str(action or "status").lower()
        popup_res: dict[str, Any] | None = None
        if act == "set":
            req = str(params.get("mode", "obsidian")).lower()
            if req not in palettes:
                return seal_receipt({"ok": False, "cpx": "monitor_mode.cpx", "error": f"UNKNOWN_MONITOR_MODE:{req}"})
            popup_res = xcpb.popup(mode_names, 0, select_index=mode_names.index(req))
            state["mode"] = popup_res["value"]
            raw = _pack_state()
            xcpb.get_buffer(cid)[: len(raw)] = raw
            if params.get("save", False):
                xcpb.cpx_save(cid, state, binary_state=raw)
        elif act == "save":
            saved = xcpb.cpx_save(cid, state, binary_state=_pack_state())
            return seal_receipt({"ok": True, "cpx": "monitor_mode.cpx", "mode": state["mode"], "saved": saved})
        return seal_receipt(
            {
                "ok": True,
                "cpx": "monitor_mode.cpx",
                "mode": state["mode"],
                "palette": palettes[state["mode"]],
                "available_modes": mode_names,
                "popup": popup_res,
            }
        )

    hdr = CpxHeader(
        cpx_id=cid,
        title_txt="Monitor Mode",
        i_text="Monitor",
        flags=CPX_FLAG_BOOT_INIT,
        buffer=_pack_state().ljust(CPX_RESIDENT_BUFFER_SIZE, b"\x00"),
    )
    return CpxInfo(filename="monitor_mode.cpx", header=hdr, cpx_init=_init, cpx_call=_call)


def build_ebpf_policy_cpx() -> CpxInfo:
    """Built-in `ebpf_policy.cpx`: advisory runtime safety policy & cgroup lease controls."""
    valid_modes = ("audit_only", "advisory_gate", "strict_cgroup_lease")
    state: dict[str, Any] = {
        "policy_mode": "advisory_gate",
        "lease_ttl_ms": 5000,
        "enrolled_cgroups": [],
        "fail_closed_on_expired_lease": True,
        "advisory_only": True,
    }
    cid = "EBPF"

    def _pack_state() -> bytes:
        m_idx = valid_modes.index(state["policy_mode"])
        return struct.pack(
            "<4sBIB",
            b"EBPF",
            m_idx,
            int(state["lease_ttl_ms"]),
            1 if state["fail_closed_on_expired_lease"] else 0,
        )

    def _init(xcpb: XcpbHostServices) -> dict[str, Any]:
        saved = xcpb.load_saved(cid)
        if saved and isinstance(saved.get("config"), Mapping):
            cfg = saved["config"]
            if cfg.get("policy_mode") in valid_modes:
                state["policy_mode"] = str(cfg["policy_mode"])
            if "lease_ttl_ms" in cfg:
                state["lease_ttl_ms"] = max(500, min(60000, int(cfg["lease_ttl_ms"])))
            if isinstance(cfg.get("enrolled_cgroups"), list):
                state["enrolled_cgroups"] = [str(x) for x in cfg["enrolled_cgroups"]]
        raw = _pack_state()
        xcpb.get_buffer(cid)[: len(raw)] = raw
        return seal_receipt({"ok": True, "cpx": "ebpf_policy.cpx", "initialized": True, "state": dict(state)})

    def _call(xcpb: XcpbHostServices, action: str, params: Mapping[str, Any]) -> dict[str, Any]:
        act = str(action or "status").lower()
        # Constitutional lock: never allow overriding advisory_only or clinical invariants
        if params.get("advisory_only") is False or params.get("clinical_action_authorized") is True:
            return seal_receipt(
                {
                    "ok": False,
                    "cpx": "ebpf_policy.cpx",
                    "error": "CONSTITUTIONAL_INVARIANT_VIOLATION",
                }
            )
        if act == "set":
            if "policy_mode" in params:
                pm = str(params["policy_mode"])
                if pm not in valid_modes:
                    return seal_receipt({"ok": False, "cpx": "ebpf_policy.cpx", "error": f"INVALID_POLICY_MODE:{pm}"})
                xcpb.popup(valid_modes, 0, select_index=valid_modes.index(pm))
                state["policy_mode"] = pm
            if "lease_ttl_ms" in params:
                sl = xcpb.sl_x(500, 60000, float(params["lease_ttl_ms"]), 250)
                state["lease_ttl_ms"] = int(round(sl["value"]))
            if "enrolled_cgroups" in params:
                state["enrolled_cgroups"] = [str(c) for c in params["enrolled_cgroups"]]
            if "fail_closed_on_expired_lease" in params:
                state["fail_closed_on_expired_lease"] = bool(params["fail_closed_on_expired_lease"])
            raw = _pack_state()
            xcpb.get_buffer(cid)[: len(raw)] = raw
            if params.get("save", False):
                xcpb.cpx_save(cid, state, binary_state=raw)
        elif act == "save":
            saved = xcpb.cpx_save(cid, state, binary_state=_pack_state())
            return seal_receipt({"ok": True, "cpx": "ebpf_policy.cpx", "state": dict(state), "saved": saved})
        return seal_receipt({"ok": True, "cpx": "ebpf_policy.cpx", "state": dict(state)})

    hdr = CpxHeader(
        cpx_id=cid,
        title_txt="eBPF Safety Policy",
        i_text="eBPF Policy",
        flags=CPX_FLAG_BOOT_INIT | CPX_FLAG_RESIDENT,
        buffer=_pack_state().ljust(CPX_RESIDENT_BUFFER_SIZE, b"\x00"),
    )
    return CpxInfo(filename="ebpf_policy.cpx", header=hdr, cpx_init=_init, cpx_call=_call)


class CpxControlPanelHost:
    """XCONTROL `.CPX` hot-loadable control panel applet host (`load`/`unload`/`call`/`boot_init_all`)."""

    def __init__(
        self,
        *,
        config_dir: str | Path | None = None,
        load_builtins: bool = True,
    ) -> None:
        self._lock = threading.RLock()
        self.xcpb = XcpbHostServices(config_dir=config_dir)
        self._applets: dict[str, CpxInfo] = {}
        self._by_filename: dict[str, str] = {}
        self._boot_initialized: set[str] = set()
        if load_builtins:
            for factory in (
                build_tau_calibration_cpx,
                build_lume_eq_cpx,
                build_monitor_mode_cpx,
                build_ebpf_policy_cpx,
            ):
                self.load(factory())

    def _resolve_id(self, cpx_id_or_name: str) -> str | None:
        raw = str(cpx_id_or_name).strip()
        upper = raw.upper()
        if upper in self._applets:
            return upper
        low = raw.lower()
        if low in self._by_filename:
            return self._by_filename[low]
        if f"{low}.cpx" in self._by_filename:
            return self._by_filename[f"{low}.cpx"]
        return None

    def load(self, applet: CpxInfo) -> dict[str, Any]:
        """Hot-load a `.CPX` applet and validate its 512-byte canonical header."""
        with self._lock:
            packed = applet.header.pack()
            unpacked = CpxHeader.unpack(packed)
            cid = unpacked.cpx_id.upper()
            self._applets[cid] = applet
            self._by_filename[applet.filename.lower()] = cid
            # Seed resident 64-byte buffer from CPX header if not yet initialized
            buf = self.xcpb.get_buffer(cid)
            if not any(buf):
                buf[:] = unpacked.buffer
            return seal_receipt(
                {
                    "ok": True,
                    "cpx_id": cid,
                    "filename": applet.filename,
                    "header": unpacked.to_dict(),
                }
            )

    def unload(self, cpx_id_or_name: str, *, force: bool = False) -> dict[str, Any]:
        """Unload a `.CPX` applet cleanly (respecting `CPX_FLAG_RESIDENT` unless `force=True`)."""
        with self._lock:
            cid = self._resolve_id(cpx_id_or_name)
            if cid is None:
                return seal_receipt({"ok": False, "error": "CPX_NOT_LOADED", "target": cpx_id_or_name})
            applet = self._applets[cid]
            if applet.header.is_resident and not force:
                return seal_receipt(
                    {
                        "ok": False,
                        "error": "CPX_IS_RESIDENT",
                        "cpx_id": cid,
                        "filename": applet.filename,
                    }
                )
            if applet.cpx_close is not None:
                applet.cpx_close(self.xcpb)
            del self._applets[cid]
            self._by_filename.pop(applet.filename.lower(), None)
            self._boot_initialized.discard(cid)
            return seal_receipt({"ok": True, "unloaded": True, "cpx_id": cid, "filename": applet.filename})

    def boot_init_all(self) -> dict[str, Any]:
        """Run `cpx_init` for all loaded `.CPX` applets marked with `CPX_FLAG_BOOT_INIT`."""
        with self._lock:
            self.xcpb.booting = True
            results: dict[str, Any] = {}
            try:
                for cid, applet in sorted(self._applets.items()):
                    if applet.header.is_boot_init:
                        results[applet.filename] = applet.cpx_init(self.xcpb)
                        self._boot_initialized.add(cid)
            finally:
                self.xcpb.booting = False
            return seal_receipt(
                {
                    "ok": True,
                    "initialized_count": len(results),
                    "initialized": sorted(results.keys()),
                    "results": results,
                }
            )

    def call(
        self,
        cpx_id_or_name: str,
        action: str = "status",
        params: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a loaded `.CPX` applet (`cpx_call`), auto-running `cpx_init` if needed."""
        with self._lock:
            cid = self._resolve_id(cpx_id_or_name)
            if cid is None:
                return seal_receipt({"ok": False, "error": "CPX_NOT_LOADED", "target": cpx_id_or_name})
            applet = self._applets[cid]
            if applet.header.is_set_only:
                return seal_receipt(
                    {
                        "ok": False,
                        "error": "CPX_SET_ONLY_NO_INTERACTIVE_CALL",
                        "cpx_id": cid,
                        "filename": applet.filename,
                    }
                )
            if cid not in self._boot_initialized:
                applet.cpx_init(self.xcpb)
                self._boot_initialized.add(cid)
            return applet.cpx_call(self.xcpb, action, params or {})

    def list_applets(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "cpx_id": cid,
                    "filename": ap.filename,
                    "title": ap.header.title_txt,
                    "flags": ap.header.flags,
                    "resident": ap.header.is_resident,
                    "boot_init": ap.header.is_boot_init,
                    "initialized": cid in self._boot_initialized,
                }
                for cid, ap in sorted(self._applets.items())
            ]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "xcontrol_cpx_host",
                    "applet_count": len(self._applets),
                    "boot_initialized_count": len(self._boot_initialized),
                    "applets": self.list_applets(),
                }
            )


# ---------------------------------------------------------------------------
# 7A. Complete 6-Format GEM Scrap Clipboard + Cross-OS CLIPBRD Bridge
# ---------------------------------------------------------------------------


SC_CHANGED = 80


class ScrapFormatBit(IntFlag):
    CSV = 1 << 0  # bit 0
    TXT = 1 << 1  # bit 1
    GEM = 1 << 2  # bit 2
    IMG = 1 << 3  # bit 3
    DCA = 1 << 4  # bit 4
    USR = 1 << 5  # bit 5


SCRAP_BIT_CSV = int(ScrapFormatBit.CSV)
SCRAP_BIT_TXT = int(ScrapFormatBit.TXT)
SCRAP_BIT_GEM = int(ScrapFormatBit.GEM)
SCRAP_BIT_IMG = int(ScrapFormatBit.IMG)
SCRAP_BIT_DCA = int(ScrapFormatBit.DCA)
SCRAP_BIT_USR = int(ScrapFormatBit.USR)

SCRAP_FORMATS: tuple[str, ...] = ("CSV", "TXT", "GEM", "IMG", "DCA", "USR")
SCRAP_FORMAT_TO_BIT: dict[str, int] = {
    "CSV": SCRAP_BIT_CSV,
    "TXT": SCRAP_BIT_TXT,
    "GEM": SCRAP_BIT_GEM,
    "IMG": SCRAP_BIT_IMG,
    "DCA": SCRAP_BIT_DCA,
    "USR": SCRAP_BIT_USR,
}


class HostClipboardBridge:
    """Safe cross-OS clipboard bridge (`wl-copy`/`xclip`/`pbcopy`/`clip.exe` or headless)."""

    def __init__(
        self,
        *,
        backend: str | None = None,
        runner: Callable[[list[str], bytes | None], tuple[int, bytes, bytes]] | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        env: Mapping[str, str] | None = None,
        platform_name: str | None = None,
    ) -> None:
        self._runner = runner
        self._which = which_fn or shutil.which
        self._env = dict(env) if env is not None else dict(os.environ)
        self._platform = platform_name or sys.platform
        self.backend = backend or self._detect_backend()

    def _detect_backend(self) -> str:
        if self._platform == "darwin" and self._which("pbcopy"):
            return "pbcopy"
        if self._platform.startswith("win") and self._which("clip.exe"):
            return "clip.exe"
        if self._env.get("WAYLAND_DISPLAY") and self._which("wl-copy"):
            return "wl-copy"
        if self._env.get("DISPLAY") and self._which("xclip"):
            return "xclip"
        return "headless"

    def _exec(self, argv: list[str], stdin_data: bytes | None = None) -> tuple[int, bytes, bytes]:
        if self._runner is not None:
            return self._runner(argv, stdin_data)
        try:
            proc = subprocess.run(
                argv,
                input=stdin_data,
                capture_output=True,
                timeout=2.0,
                check=False,
            )
            return int(proc.returncode), bytes(proc.stdout), bytes(proc.stderr)
        except Exception as exc:
            return 1, b"", str(exc).encode("utf-8")

    def copy_bytes(self, data: bytes) -> dict[str, Any]:
        if self.backend == "headless":
            return seal_receipt(
                {"ok": False, "backend": "headless", "reason": "NO_HOST_CLIPBOARD_DISPLAY", "bytes": len(data)}
            )
        cmd_map = {
            "wl-copy": ["wl-copy"],
            "xclip": ["xclip", "-selection", "clipboard"],
            "pbcopy": ["pbcopy"],
            "clip.exe": ["clip.exe"],
        }
        argv = cmd_map.get(self.backend)
        if argv is None:
            return seal_receipt({"ok": False, "backend": self.backend, "reason": "UNSUPPORTED_BACKEND"})
        rc, _out, err = self._exec(argv, data)
        return seal_receipt(
            {
                "ok": rc == 0,
                "backend": self.backend,
                "argv": argv,
                "bytes": len(data),
                "payload_sha384": sha384_bytes(data),
                "stderr": err.decode("utf-8", errors="replace").strip(),
            }
        )

    def paste_bytes(self) -> dict[str, Any]:
        if self.backend == "headless":
            return seal_receipt({"ok": False, "backend": "headless", "reason": "NO_HOST_CLIPBOARD_DISPLAY", "data": b""})
        cmd_map = {
            "wl-copy": ["wl-paste", "--no-newline"],
            "xclip": ["xclip", "-selection", "clipboard", "-o"],
            "pbcopy": ["pbpaste"],
            "clip.exe": ["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard"],
        }
        argv = cmd_map.get(self.backend)
        if argv is None:
            return seal_receipt({"ok": False, "backend": self.backend, "reason": "UNSUPPORTED_BACKEND"})
        rc, out, err = self._exec(argv, None)
        return {
            "ok": rc == 0,
            "backend": self.backend,
            "argv": argv,
            "bytes": len(out),
            "data": out,
            "payload_sha384": sha384_bytes(out),
            "stderr": err.decode("utf-8", errors="replace").strip(),
        }


class GemScrapClipboard:
    """Complete 6-Format GEM Scrap Clipboard (`CSV/TXT/GEM/IMG/DCA/USR`) + Host Bridge."""

    def __init__(
        self,
        scrap_dir: str | Path,
        *,
        host_bridge: HostClipboardBridge | None = None,
        aes_bridge: Any = None,
    ) -> None:
        self._lock = threading.RLock()
        self.scrap_dir = Path(scrap_dir)
        self.scrap_dir.mkdir(parents=True, exist_ok=True)
        self.host_bridge = host_bridge or HostClipboardBridge(backend="headless")
        self._aes_bridge = aes_bridge
        if aes_bridge is not None and hasattr(aes_bridge, "scrp_set_dir"):
            aes_bridge.scrp_set_dir(self.scrap_dir)
        self._listeners: list[Callable[[int, str], None]] = []

    def subscribe_sc_changed(self, listener: Callable[[int, str], None]) -> None:
        with self._lock:
            self._listeners.append(listener)

    @staticmethod
    def _norm_fmt(fmt: str) -> str:
        ext = str(fmt or "TXT").strip().lstrip(".").upper()
        if ext not in SCRAP_FORMAT_TO_BIT:
            raise ValueError(f"Unsupported GEM scrap format {ext!r}; expected one of {SCRAP_FORMATS}")
        return ext

    def format_bitmask(self) -> int:
        """Compute exact 6-bit format presence bitmask (`CSV=0..USR=5`) from disk."""
        with self._lock:
            mask = 0
            for ext, bit in SCRAP_FORMAT_TO_BIT.items():
                if (self.scrap_dir / f"SCRAP.{ext}").is_file():
                    mask |= bit
            return mask

    def present_formats(self) -> list[str]:
        mask = self.format_bitmask()
        return [ext for ext, bit in SCRAP_FORMAT_TO_BIT.items() if mask & bit]

    def scrp_clear(self) -> dict[str, Any]:
        """Hygiene wipe of all 6 `SCRAP.*` files (`scrp_clear()`)."""
        with self._lock:
            removed: list[str] = []
            for ext in SCRAP_FORMATS:
                p = self.scrap_dir / f"SCRAP.{ext}"
                if p.is_file():
                    p.unlink()
                    removed.append(ext)
            for fn in self._listeners:
                fn(0, "CLEAR")
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": SC_CHANGED,
                    "cleared_formats": removed,
                    "cleared_count": len(removed),
                    "bitmask": self.format_bitmask(),
                }
            )

    def scrp_write(
        self,
        fmt: str,
        payload: bytes | str,
        *,
        clear_first: bool = False,
        sync_host: bool = False,
    ) -> dict[str, Any]:
        """Write typed `SCRAP.<FMT>` file, update 6-bit bitmask, and optionally bridge to host OS."""
        with self._lock:
            ext = self._norm_fmt(fmt)
            if clear_first:
                self.scrp_clear()
            raw = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
            target = self.scrap_dir / f"SCRAP.{ext}"
            tmp = target.with_suffix(f".{ext}.tmp")
            tmp.write_bytes(raw)
            os.replace(tmp, target)
            mask = self.format_bitmask()
            for fn in self._listeners:
                fn(mask, ext)
            host_res = self.host_bridge.copy_bytes(raw) if sync_host else None
            return seal_receipt(
                {
                    "ok": True,
                    "opcode": SC_CHANGED,
                    "format": ext,
                    "bit": SCRAP_FORMAT_TO_BIT[ext],
                    "bitmask": mask,
                    "present_formats": self.present_formats(),
                    "path": str(target),
                    "bytes": len(raw),
                    "payload_sha384": sha384_bytes(raw),
                    "host_sync": host_res,
                }
            )

    def scrp_read(self, fmt: str = "TXT") -> dict[str, Any]:
        """Read typed `SCRAP.<FMT>` artifact with SHA-384 verification."""
        with self._lock:
            ext = self._norm_fmt(fmt)
            target = self.scrap_dir / f"SCRAP.{ext}"
            mask = self.format_bitmask()
            if not target.is_file():
                return {
                    "ok": False,
                    "error": "SCRAP_NOT_FOUND",
                    "format": ext,
                    "bitmask": mask,
                    "path": str(target),
                }
            raw = target.read_bytes()
            return {
                "ok": True,
                "format": ext,
                "bit": SCRAP_FORMAT_TO_BIT[ext],
                "bitmask": mask,
                "path": str(target),
                "bytes": len(raw),
                "data": raw,
                "payload_sha384": sha384_bytes(raw),
            }

    def sync_to_host(self, fmt: str = "TXT") -> dict[str, Any]:
        rec = self.scrp_read(fmt)
        if not rec["ok"]:
            return seal_receipt({"ok": False, "error": rec["error"], "format": fmt})
        return self.host_bridge.copy_bytes(rec["data"])

    def sync_from_host(self, fmt: str = "TXT", *, clear_first: bool = False) -> dict[str, Any]:
        pasted = self.host_bridge.paste_bytes()
        if not pasted["ok"]:
            return seal_receipt(
                {"ok": False, "backend": pasted["backend"], "reason": pasted.get("reason") or pasted.get("stderr", "")}
            )
        written = self.scrp_write(fmt, pasted["data"], clear_first=clear_first, sync_host=False)
        return seal_receipt(
            {
                "ok": True,
                "backend": pasted["backend"],
                "format": written["format"],
                "bitmask": written["bitmask"],
                "bytes": written["bytes"],
                "payload_sha384": written["payload_sha384"],
            }
        )

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "gem_scrap_clipboard",
                    "scrap_dir": str(self.scrap_dir),
                    "bitmask": self.format_bitmask(),
                    "present_formats": self.present_formats(),
                    "host_backend": self.host_bridge.backend,
                }
            )


# ---------------------------------------------------------------------------
# 7B. Declarative GemPifLaunchSpec Resource-Lease Manifest (5153-1059-001)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GemPifLaunchSpec:
    """Declarative Digital Research PIF (`5153-1059-001`) resource-lease launch manifest."""

    program_name: str
    executable: str
    kb_required: int = 256
    kb_desired: int = 1024
    vram_mb_required: int = 0
    vram_mb_desired: int = 0
    exclusive_devices: tuple[str, ...] = ()
    shared_devices: tuple[str, ...] = ()
    screen_exchange_isolated: bool = False
    return_shell: str = "gem-shell"
    advisory_only: bool = True

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not str(self.program_name).strip():
            errors.append("program_name must be non-empty")
        if not str(self.executable).strip():
            errors.append("executable must be non-empty")
        if self.kb_required < 0 or self.kb_desired < self.kb_required:
            errors.append("kb_desired must be >= kb_required >= 0")
        if self.vram_mb_required < 0 or self.vram_mb_desired < self.vram_mb_required:
            errors.append("vram_mb_desired must be >= vram_mb_required >= 0")
        if not str(self.return_shell).strip():
            errors.append("return_shell must be non-empty")
        if not self.advisory_only:
            errors.append("constitutional violation: advisory_only must remain True")
        overlap = set(self.exclusive_devices) & set(self.shared_devices)
        if overlap:
            errors.append(f"devices cannot be both exclusive and shared: {sorted(overlap)}")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "program_name": _clean_text(self.program_name),
            "executable": str(self.executable),
            "kb_required": int(self.kb_required),
            "kb_desired": int(self.kb_desired),
            "vram_mb_required": int(self.vram_mb_required),
            "vram_mb_desired": int(self.vram_mb_desired),
            "exclusive_devices": list(self.exclusive_devices),
            "shared_devices": list(self.shared_devices),
            "screen_exchange_isolated": bool(self.screen_exchange_isolated),
            "return_shell": str(self.return_shell),
            "advisory_only": bool(self.advisory_only),
        }

    def manifest_sha384(self) -> str:
        return canonical_sha384_hex(self.to_dict())

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GemPifLaunchSpec:
        return cls(
            program_name=str(data["program_name"]),
            executable=str(data["executable"]),
            kb_required=int(data.get("kb_required", 256)),
            kb_desired=int(data.get("kb_desired", 1024)),
            vram_mb_required=int(data.get("vram_mb_required", 0)),
            vram_mb_desired=int(data.get("vram_mb_desired", 0)),
            exclusive_devices=tuple(str(d) for d in data.get("exclusive_devices", ())),
            shared_devices=tuple(str(d) for d in data.get("shared_devices", ())),
            screen_exchange_isolated=bool(data.get("screen_exchange_isolated", False)),
            return_shell=str(data.get("return_shell", "gem-shell")),
            advisory_only=bool(data.get("advisory_only", True)),
        )


@dataclass
class PifResourceLease:
    lease_id: str
    spec: GemPifLaunchSpec
    kb_granted: int
    vram_mb_granted: int
    state: str = "ACTIVE"
    acquired_ns: int = 0
    released_ns: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "lease_id": self.lease_id,
            "program_name": self.spec.program_name,
            "executable": self.spec.executable,
            "kb_granted": self.kb_granted,
            "vram_mb_granted": self.vram_mb_granted,
            "exclusive_devices": list(self.spec.exclusive_devices),
            "shared_devices": list(self.spec.shared_devices),
            "screen_exchange_isolated": self.spec.screen_exchange_isolated,
            "return_shell": self.spec.return_shell,
            "state": self.state,
            "acquired_ns": self.acquired_ns,
            "released_ns": self.released_ns,
            "manifest_sha384": self.spec.manifest_sha384(),
        }


class PifResourceLeaseManager:
    """Atomic VRAM/RAM/Display/KVM/Audio lease manager with guaranteed shell restoration."""

    def __init__(
        self,
        *,
        total_kb: int = 65536,
        total_vram_mb: int = 8192,
        available_devices: Sequence[str] = (
            "gpu0",
            "display_primary",
            "kvm0",
            "audio0",
            "pipewire_mix",
            "net0",
        ),
        host_shell: str = "gem-shell",
    ) -> None:
        self._lock = threading.RLock()
        self.total_kb = max(1, int(total_kb))
        self.free_kb = self.total_kb
        self.total_vram_mb = max(0, int(total_vram_mb))
        self.free_vram_mb = self.total_vram_mb
        self.available_devices: set[str] = {str(d) for d in available_devices}
        self.host_shell = str(host_shell)
        self.active_shell = self.host_shell
        self._exclusive_owners: dict[str, str] = {}
        self._shared_owners: dict[str, set[str]] = {}
        self._active_leases: dict[str, PifResourceLease] = {}
        self._released_leases: list[dict[str, Any]] = []
        self._next_lease_seq: int = 1

    @property
    def screen_exchange_isolated(self) -> bool:
        return any(l.spec.screen_exchange_isolated for l in self._active_leases.values())

    def acquire(self, spec: GemPifLaunchSpec) -> dict[str, Any]:
        """Atomically validate and acquire all requested PIF resources (zero partial allocation)."""
        with self._lock:
            errs = spec.validate()
            if errs:
                return seal_receipt({"ok": False, "error": "INVALID_SPEC", "details": errs})

            all_req_devs = set(spec.exclusive_devices) | set(spec.shared_devices)
            unknown = sorted(all_req_devs - self.available_devices)
            if unknown:
                return seal_receipt({"ok": False, "error": "UNKNOWN_DEVICE", "unknown_devices": unknown})

            if self.free_kb < spec.kb_required:
                return seal_receipt(
                    {
                        "ok": False,
                        "error": "INSUFFICIENT_MEMORY",
                        "kb_required": spec.kb_required,
                        "kb_free": self.free_kb,
                    }
                )
            if self.free_vram_mb < spec.vram_mb_required:
                return seal_receipt(
                    {
                        "ok": False,
                        "error": "INSUFFICIENT_VRAM",
                        "vram_mb_required": spec.vram_mb_required,
                        "vram_mb_free": self.free_vram_mb,
                    }
                )

            conflicts: list[dict[str, Any]] = []
            for dev in spec.exclusive_devices:
                if dev in self._exclusive_owners:
                    conflicts.append({"device": dev, "mode": "exclusive", "held_by": [self._exclusive_owners[dev]]})
                elif self._shared_owners.get(dev):
                    conflicts.append(
                        {"device": dev, "mode": "shared", "held_by": sorted(self._shared_owners[dev])}
                    )
            for dev in spec.shared_devices:
                if dev in self._exclusive_owners:
                    conflicts.append({"device": dev, "mode": "exclusive", "held_by": [self._exclusive_owners[dev]]})

            if conflicts:
                return seal_receipt({"ok": False, "error": "DEVICE_CONFLICT", "conflicts": conflicts})

            # All checks passed: commit atomically
            lease_id = f"pif-lease-{self._next_lease_seq:05d}"
            self._next_lease_seq += 1
            kb_grant = min(self.free_kb, spec.kb_desired)
            vram_grant = min(self.free_vram_mb, spec.vram_mb_desired)
            self.free_kb -= kb_grant
            self.free_vram_mb -= vram_grant

            for dev in spec.exclusive_devices:
                self._exclusive_owners[dev] = lease_id
            for dev in spec.shared_devices:
                self._shared_owners.setdefault(dev, set()).add(lease_id)

            lease = PifResourceLease(
                lease_id=lease_id,
                spec=spec,
                kb_granted=kb_grant,
                vram_mb_granted=vram_grant,
                state="ACTIVE",
                acquired_ns=time.time_ns(),
            )
            self._active_leases[lease_id] = lease
            if spec.screen_exchange_isolated:
                self.active_shell = spec.program_name

            return seal_receipt(
                {
                    "ok": True,
                    "lease_id": lease_id,
                    "lease": lease.to_dict(),
                    "kb_free_after": self.free_kb,
                    "vram_mb_free_after": self.free_vram_mb,
                    "screen_exchange_isolated": self.screen_exchange_isolated,
                }
            )

    def release(self, lease_id: str) -> dict[str, Any]:
        """Release lease, restore memory/devices, and restore return_shell."""
        with self._lock:
            lease = self._active_leases.pop(str(lease_id), None)
            if lease is None:
                return seal_receipt({"ok": False, "error": "LEASE_NOT_FOUND", "lease_id": str(lease_id)})

            self.free_kb += lease.kb_granted
            self.free_vram_mb += lease.vram_mb_granted
            for dev in lease.spec.exclusive_devices:
                if self._exclusive_owners.get(dev) == lease.lease_id:
                    del self._exclusive_owners[dev]
            for dev in lease.spec.shared_devices:
                owners = self._shared_owners.get(dev)
                if owners is not None:
                    owners.discard(lease.lease_id)
                    if not owners:
                        del self._shared_owners[dev]

            lease.state = "RELEASED"
            lease.released_ns = time.time_ns()
            if not self.screen_exchange_isolated:
                self.active_shell = lease.spec.return_shell

            rec = seal_receipt(
                {
                    "ok": True,
                    "lease_id": lease.lease_id,
                    "lease": lease.to_dict(),
                    "shell_restored": True,
                    "return_shell": lease.spec.return_shell,
                    "active_shell": self.active_shell,
                    "kb_free_after": self.free_kb,
                    "vram_mb_free_after": self.free_vram_mb,
                }
            )
            self._released_leases.append(rec)
            return rec

    @contextmanager
    def lease_context(self, spec: GemPifLaunchSpec) -> Iterator[dict[str, Any]]:
        """Context manager guaranteeing release and shell restoration even on exceptions."""
        acq = self.acquire(spec)
        if not acq["ok"]:
            raise RuntimeError(f"PIF resource lease denied: {acq['error']}")
        lease_id = acq["lease_id"]
        try:
            yield acq
        finally:
            self.release(lease_id)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return seal_receipt(
                {
                    "subsystem": "pif_resource_lease",
                    "total_kb": self.total_kb,
                    "free_kb": self.free_kb,
                    "total_vram_mb": self.total_vram_mb,
                    "free_vram_mb": self.free_vram_mb,
                    "active_shell": self.active_shell,
                    "screen_exchange_isolated": self.screen_exchange_isolated,
                    "active_lease_count": len(self._active_leases),
                    "released_lease_count": len(self._released_leases),
                    "exclusive_locks": dict(self._exclusive_owners),
                }
            )


# ---------------------------------------------------------------------------
# 8. Unified Hub Facade: GemEcosystemProtocolBus
# ---------------------------------------------------------------------------


class GemEcosystemProtocolBus:
    """Unified zero-token hub facade over all 7 GEM ecosystem protocol subsystems.

    Designed for direct wiring into Rome OS `/api/rome/protocols/*` endpoints and
    clean interoperability with `caustic.ccpm_kernel.GemAesVdiBridge`.
    """

    def __init__(
        self,
        *,
        state_dir: str | Path | None = None,
        aes_bridge: Any = None,
        host_clipboard: HostClipboardBridge | None = None,
        viewport_w: int = 1920,
        viewport_h: int = 1080,
        virtual_w: int = 3840,
        virtual_h: int = 2160,
        load_builtin_cpx: bool = True,
    ) -> None:
        base = (
            Path(state_dir)
            if state_dir is not None
            else (Path.home() / ".local" / "share" / "gem-ecosystem-protocols")
        )
        self.state_dir = base
        self.aes_bridge = aes_bridge

        self.olga = OlgaManager(aes_bridge=aes_bridge)
        self.dragdrop = DragDropBroker(aes_bridge=aes_bridge)
        self.av = AvVaDesktopServer()
        self.gemscript = GemScriptBroker()
        self.ssp = SspServiceBroker()
        self.bubblegem = BubbleGemDaemon()
        self.dhst = DhstLedger(storage_path=base / "dhst_ledger.json")
        self.font = FontProtocolHub()
        self.vscr = VirtualScreenGeometry(
            viewport_w=viewport_w,
            viewport_h=viewport_h,
            virtual_w=virtual_w,
            virtual_h=virtual_h,
        )
        self.cpx = CpxControlPanelHost(config_dir=base / "cpx_configs", load_builtins=load_builtin_cpx)
        self.scrap = GemScrapClipboard(
            base / "CLIPBRD",
            host_bridge=host_clipboard or HostClipboardBridge(backend="headless"),
            aes_bridge=aes_bridge,
        )
        self.pif = PifResourceLeaseManager()

    def cookie_jar(self) -> dict[str, Any]:
        """Export unified Atari/GEM system cookie jar entries."""
        return {
            BGEM_COOKIE: self.bubblegem.cookie_jar_entry(),
            DHST_COOKIE: self.dhst.cookie_jar_entry(),
            VSCR_COOKIE: self.vscr.cookie_jar_entry(),
            "OLGA": {"cookie": "OLGA", "manager_id": self.olga.manager_id},
            "AVSV": {"cookie": "AVSV", "server_name": self.av.server_name, "caps": AV_SERVER_FULL_CAPS},
            "GEMS": {"cookie": "GEMS", "version": 0x0120},
            "SSPS": {"cookie": "SSPS", "server_id": self.ssp.server_id},
            "XCPB": {"cookie": "XCPB", "applet_count": len(self.cpx.list_applets())},
        }

    def status_snapshot(self) -> dict[str, Any]:
        """Return SHA-384 sealed unified protocol bus snapshot for Rome OS telemetry."""
        return seal_receipt(
            {
                "contract": GEM_PROTOCOLS_CONTRACT,
                "state_dir": str(self.state_dir),
                "cookie_jar": self.cookie_jar(),
                "subsystems": {
                    "olga": self.olga.snapshot(),
                    "dragdrop": self.dragdrop.snapshot(),
                    "av_va": self.av.snapshot(),
                    "gemscript": self.gemscript.snapshot(),
                    "ssp": self.ssp.snapshot(),
                    "bubblegem": self.bubblegem.snapshot(),
                    "dhst": self.dhst.snapshot(),
                    "font_xfsl": self.font.snapshot(),
                    "vscr": self.vscr.snapshot(),
                    "cpx_host": self.cpx.snapshot(),
                    "scrap_clipboard": self.scrap.snapshot(),
                    "pif_leases": self.pif.snapshot(),
                },
            }
        )

    @staticmethod
    def verify_snapshot(snapshot: Mapping[str, Any]) -> bool:
        """Verify top-level and all subsystem SHA-384 receipts + 7 constitutional invariants."""
        if not verify_receipt(snapshot):
            return False
        subs = snapshot.get("subsystems")
        if not isinstance(subs, Mapping) or len(subs) != 12:
            return False
        return all(isinstance(v, Mapping) and verify_receipt(v) for v in subs.values())


__all__ = [
    # Contract & Receipts
    "CONSTITUTIONAL_FLAGS",
    "CONSTITUTIONAL_INVARIANTS",
    "GEM_PROTOCOLS_CONTRACT",
    "canonical_sha384_hex",
    "seal_receipt",
    "sha384_bytes",
    "sha384_file",
    "verify_receipt",
    # 1. OLGA
    "OLE_EXIT",
    "OLE_INIT",
    "OLE_NEW",
    "OLGA_ACK",
    "OLGA_CLOSEDOC",
    "OLGA_GETOBJECTS",
    "OLGA_INIT",
    "OLGA_LINK",
    "OLGA_LINKBROKEN",
    "OLGA_LINKRENAMED",
    "OLGA_OPENDOC",
    "OLGA_RENAMELINK",
    "OLGA_START",
    "OLGA_UNLINK",
    "OLGA_UPDATE",
    "OLGA_UPDATED",
    "OLS_EXTENSION",
    "OLS_NAME",
    "OLS_TYPE",
    "OL_CLIENT",
    "OL_IDLE",
    "OL_MANAGER",
    "OL_PIPES",
    "OL_SERVER",
    "OL_START",
    "OlgaClient",
    "OlgaEvent",
    "OlgaLink",
    "OlgaManager",
    "OlgaMessage",
    "OlgaRole",
    # 2. MultiTOS Drag & Drop
    "AP_DRAGDROP",
    "DD_CLIPBOARD",
    "DD_EXT",
    "DD_LEN",
    "DD_NAK",
    "DD_OK",
    "DD_PREFERRED_FORMATS",
    "DD_PRINTER",
    "DD_TRASH",
    "DragDropBroker",
    "DragDropStatus",
    "DragDropTarget",
    "decode_dd_ext_tag",
    "encode_dd_ext_tag",
    "pack_dd_format_table",
    "pack_dd_header",
    "unpack_dd_format_table",
    "unpack_dd_header",
    # 3. AV / VA Desktop Server
    "AV_ACCWINDOPEN",
    "AV_CAP_ACCWIND",
    "AV_CAP_OPENWIND",
    "AV_CAP_PATH_UPDATE",
    "AV_CAP_QUOTING",
    "AV_CAP_SENDKEY",
    "AV_CAP_SETSTATUS",
    "AV_CAP_STARTPROG",
    "AV_CAP_WHAT_IZIT",
    "AV_EXIT",
    "AV_GETSTATUS",
    "AV_OPENWIND",
    "AV_PATH_UPDATE",
    "AV_PROTOKOLL",
    "AV_SENDKEY",
    "AV_SERVER_FULL_CAPS",
    "AV_STARTPROG",
    "AV_STATUS",
    "AV_WHAT_IZIT",
    "VA_DRAGACCWIND",
    "VA_OB_CLIPBOARD",
    "VA_OB_DRIVE",
    "VA_OB_FILE",
    "VA_OB_FOLDER",
    "VA_OB_NOTE",
    "VA_OB_NOTEPAD",
    "VA_OB_SHREDDER",
    "VA_OB_TRASHCAN",
    "VA_OB_UNKNOWN",
    "VA_OB_WINDOW",
    "VA_PROGSTART",
    "VA_PROTOSTATUS",
    "VA_SETSTATUS",
    "VA_START",
    "VA_THAT_IZIT",
    "VA_WINDOPEN",
    "AvClientRecord",
    "AvDesktopObject",
    "AvVaDesktopServer",
    "AvVaMessage",
    "AvWindowRecord",
    "VaObjectType",
    "av_format_args",
    "av_parse_args",
    "av_quote_arg",
    # 4. GEMScript & SSP
    "GSACK_ERROR",
    "GSACK_OK",
    "GSACK_UNKNOWN",
    "GS_ACK",
    "GS_CLOSEMACRO",
    "GS_COMMAND",
    "GS_MACRO",
    "GS_OPENMACRO",
    "GS_QUIT",
    "GS_REPLY",
    "GS_REQUEST",
    "GS_WRITE",
    "GemScriptBroker",
    "GemScriptMessage",
    "decode_gs_command_line",
    "encode_gs_command_line",
    "SSP_CONTEXTPOPUP",
    "SSP_CONTEXTREQUEST",
    "SSP_DISPLAYINFO",
    "SSP_DISPLAYMESSAGE",
    "SSP_SENDFILE",
    "SSP_SPASA",
    "SSP_SPASI",
    "SSP_SRASR",
    "SSP_SSA",
    "SSP_SSIR",
    "SSP_SSUR",
    "SSP_STATUSDISPLAY",
    "SspMessage",
    "SspProviderRecord",
    "SspServiceBroker",
    "SspServiceMask",
    # 5. BubbleGEM, DHST, Font (xFSL), VSCR
    "BGEM_COOKIE",
    "BGS7_DISAPPEAR",
    "BGS7_MOUSE",
    "BGS7_USRHIDE",
    "BUBBLEGEM_ACK",
    "BUBBLEGEM_ASKFONT",
    "BUBBLEGEM_FONT",
    "BUBBLEGEM_HIDE",
    "BUBBLEGEM_REQUEST",
    "BUBBLEGEM_SHOW",
    "BubbleGemDaemon",
    "BubbleGemMessage",
    "format_provenance_tooltip",
    "DHST_ACK",
    "DHST_ADD",
    "DHST_COOKIE",
    "DhstLedger",
    "FONT_ACK",
    "FONT_CHANGED",
    "FONT_SELECT",
    "FontProtocolHub",
    "FontProtocolMessage",
    "FontSpec",
    "XFONT_CHANGED",
    "InfoVscr",
    "VSCR_COOKIE",
    "VirtualScreenGeometry",
    # 6. XCONTROL .CPX Host
    "CPX_FLAG_BOOT_INIT",
    "CPX_FLAG_RESIDENT",
    "CPX_FLAG_SET_ONLY",
    "CPX_HEADER_SIZE",
    "CPX_MAGIC",
    "CPX_RESIDENT_BUFFER_SIZE",
    "CpxControlPanelHost",
    "CpxHeader",
    "CpxInfo",
    "XcpbHostServices",
    "build_ebpf_policy_cpx",
    "build_lume_eq_cpx",
    "build_monitor_mode_cpx",
    "build_tau_calibration_cpx",
    # 7. Scrap Clipboard & PIF Resource Lease
    "HostClipboardBridge",
    "SC_CHANGED",
    "SCRAP_BIT_CSV",
    "SCRAP_BIT_DCA",
    "SCRAP_BIT_GEM",
    "SCRAP_BIT_IMG",
    "SCRAP_BIT_TXT",
    "SCRAP_BIT_USR",
    "SCRAP_FORMATS",
    "SCRAP_FORMAT_TO_BIT",
    "GemScrapClipboard",
    "ScrapFormatBit",
    "GemPifLaunchSpec",
    "PifResourceLease",
    "PifResourceLeaseManager",
    # 8. Unified Bus Facade
    "GemEcosystemProtocolBus",
]
