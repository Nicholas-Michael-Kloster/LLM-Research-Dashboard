"""Clean-Room Pillar 12 DR NET Peer Server/Requester Mesh.

Builds on Pillar 10 CP/NET Phase-2 `encode_nd_rpc` / `decode_nd_rpc` envelopes
from `flexos_drivers.py` to implement an authentic Digital Research DR NET
peer-to-peer mesh where every `DrNetNode` simultaneously operates as:
  - Server: exports local shares, enforces distributed record locks with
    monotonic tick-based lease expiry, and executes bounded verb handlers.
  - Requester: issues HMAC-SHA384 authenticated, SHA-384 attested RPCs to peer nodes.

Security & Formal Verification:
  - `HalbwachsDrNetGate` (`P'` synchronous wrapper) verifies frame SHA-384
    integrity, HMAC-SHA384 peer authentication, monotonic anti-replay nonces,
    bounded payload size, and an explicit verb allowlist, returning
    `DRI_ERR_DRNET_AUTH (-38)` on any tampered, replayed, or unauthorized frame.
  - Strictly loopback / in-memory transport (zero external network sockets).
  - Preserves all 7 non-clinical constitutional invariants.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata
from .flexos_drivers import NdRpcFrame, decode_nd_rpc, encode_nd_rpc

DRNET_CONTRACT: str = "gem-drnet-peer-mesh/v1.0"

DRI_OK = 0
DRI_ERR_INVALID = -1
DRI_ERR_LOCK_CONFLICT = -8
DRI_ERR_DRNET_AUTH = -38

# Canonical DR NET / NDOS RPC verb codes
DRNET_FN_PING = 0x01
DRNET_FN_READ_SHARE = 0x10
DRNET_FN_WRITE_SHARE = 0x11
DRNET_FN_LOCK_REC = 0x20
DRNET_FN_UNLOCK_REC = 0x21
DRNET_FN_SYSTAT_PEER = 0x30
DRNET_FN_PRIV_EXEC = 0xFF  # Unauthorized verb blocked by Halbwachs P' gate

ALLOWED_DRNET_VERBS: frozenset[int] = frozenset(
    {
        DRNET_FN_PING,
        DRNET_FN_READ_SHARE,
        DRNET_FN_WRITE_SHARE,
        DRNET_FN_LOCK_REC,
        DRNET_FN_UNLOCK_REC,
        DRNET_FN_SYSTAT_PEER,
    }
)


def _compute_peer_hmac(
    secret: bytes,
    *,
    src_node: int,
    dest_node: int,
    func_code: int,
    nonce: int,
    body: Mapping[str, Any],
) -> str:
    msg = json.dumps(
        {
            "src": int(src_node) & 0xFF,
            "dest": int(dest_node) & 0xFF,
            "fn": int(func_code) & 0xFF,
            "nonce": int(nonce),
            "body": dict(body),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha384).hexdigest()[:32]


@dataclass
class DistributedRecordLock:
    lock_id: int
    share: str
    resource: str
    start_rec: int
    end_rec: int
    owner_node: int
    acquired_tick: int
    lease_expires_tick: int


@dataclass
class DrNetShare:
    name: str
    readonly: bool = False
    allowed_nodes: set[int] | None = None
    records: dict[str, dict[int, str]] = field(default_factory=dict)


class DrNetNode:
    """Simultaneous DR NET Server (local shares + distributed locks) and Requester."""

    def __init__(self, node_id: int, name: str) -> None:
        if not (0 <= int(node_id) <= 255):
            raise ValueError(f"DR NET node_id must be in 0..255, got {node_id}")
        self.node_id: int = int(node_id)
        self.name: str = str(name)
        self.shares: dict[str, DrNetShare] = {}
        self.locks: dict[int, DistributedRecordLock] = {}
        self._next_lock_id: int = 1
        self.custom_handlers: dict[int, Callable[[NdRpcFrame, "DrNetNode"], dict[str, Any]]] = {}
        self.requests_served: int = 0
        self.requests_issued: int = 0
        self.leases_expired: int = 0
        self._mesh: DrNetMesh | None = None

    def export_share(
        self,
        name: str,
        *,
        readonly: bool = False,
        allowed_nodes: Sequence[int] | None = None,
        initial_records: Mapping[str, Mapping[int, str]] | None = None,
    ) -> DrNetShare:
        key = name.strip().upper()
        recs = {
            str(r).upper(): {int(k): str(v) for k, v in rec_map.items()}
            for r, rec_map in (initial_records or {}).items()
        }
        share = DrNetShare(
            name=key,
            readonly=bool(readonly),
            allowed_nodes=set(int(n) for n in allowed_nodes) if allowed_nodes is not None else None,
            records=recs,
        )
        self.shares[key] = share
        return share

    def register_handler(
        self,
        func_code: int,
        handler: Callable[[NdRpcFrame, "DrNetNode"], dict[str, Any]],
    ) -> None:
        self.custom_handlers[int(func_code) & 0xFF] = handler

    def expire_leases(self, current_tick: int) -> int:
        """Monotonically expire all distributed record locks with lease_expires_tick <= current_tick."""
        expired_ids = [
            lid for lid, lk in self.locks.items() if lk.lease_expires_tick <= int(current_tick)
        ]
        for lid in expired_ids:
            del self.locks[lid]
        self.leases_expired += len(expired_ids)
        return len(expired_ids)

    def acquire_distributed_lock(
        self,
        share_name: str,
        resource: str,
        start_rec: int,
        end_rec: int,
        owner_node: int,
        current_tick: int,
        *,
        lease_ticks: int = 10,
    ) -> dict[str, Any]:
        self.expire_leases(current_tick)
        skey = share_name.strip().upper()
        rkey = resource.strip().upper()
        if skey not in self.shares:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": f"SHARE_NOT_FOUND:{skey}"}
        if end_rec < start_rec or lease_ticks <= 0:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "INVALID_LOCK_PARAMS"}

        share = self.shares[skey]
        if share.allowed_nodes is not None and owner_node not in share.allowed_nodes:
            return {"ok": False, "code": DRI_ERR_DRNET_AUTH, "error": "NODE_ACL_DENIED"}

        for lk in self.locks.values():
            if lk.share == skey and lk.resource == rkey and lk.owner_node != owner_node:
                if not (end_rec < lk.start_rec or start_rec > lk.end_rec):
                    return {
                        "ok": False,
                        "code": DRI_ERR_LOCK_CONFLICT,
                        "error": "DISTRIBUTED_LOCK_CONFLICT",
                        "holder_node": lk.owner_node,
                        "lease_expires_tick": lk.lease_expires_tick,
                    }

        lid = self._next_lock_id
        self._next_lock_id += 1
        entry = DistributedRecordLock(
            lock_id=lid,
            share=skey,
            resource=rkey,
            start_rec=int(start_rec),
            end_rec=int(end_rec),
            owner_node=int(owner_node),
            acquired_tick=int(current_tick),
            lease_expires_tick=int(current_tick) + int(lease_ticks),
        )
        self.locks[lid] = entry
        return {
            "ok": True,
            "code": DRI_OK,
            "lock_id": lid,
            "lease_expires_tick": entry.lease_expires_tick,
        }

    def release_distributed_lock(
        self,
        share_name: str,
        resource: str,
        start_rec: int,
        end_rec: int,
        owner_node: int,
    ) -> dict[str, Any]:
        skey = share_name.strip().upper()
        rkey = resource.strip().upper()
        drop = [
            lid
            for lid, lk in self.locks.items()
            if lk.share == skey
            and lk.resource == rkey
            and lk.owner_node == owner_node
            and not (end_rec < lk.start_rec or start_rec > lk.end_rec)
        ]
        for lid in drop:
            del self.locks[lid]
        return {"ok": True, "code": DRI_OK, "released": len(drop)}

    def handle_request(self, frame: NdRpcFrame, current_tick: int) -> dict[str, Any]:
        """Server-side bounded verb dispatcher."""
        self.expire_leases(current_tick)
        self.requests_served += 1
        fn = frame.func_code
        body = dict(frame.payload.get("body") or {})
        src = frame.src_node

        if fn in self.custom_handlers:
            return dict(self.custom_handlers[fn](frame, self))

        if fn == DRNET_FN_PING:
            return {
                "ok": True,
                "code": DRI_OK,
                "node_id": self.node_id,
                "name": self.name,
                "tick": current_tick,
                "echo": body.get("msg", "PONG"),
            }

        if fn == DRNET_FN_SYSTAT_PEER:
            return {
                "ok": True,
                "code": DRI_OK,
                "node_id": self.node_id,
                "name": self.name,
                "shares": sorted(self.shares.keys()),
                "active_locks": len(self.locks),
                "requests_served": self.requests_served,
                "requests_issued": self.requests_issued,
            }

        if fn == DRNET_FN_LOCK_REC:
            return self.acquire_distributed_lock(
                str(body.get("share", "")),
                str(body.get("resource", "")),
                int(body.get("start_rec", 0)),
                int(body.get("end_rec", 0)),
                src,
                current_tick,
                lease_ticks=int(body.get("lease_ticks", 10)),
            )

        if fn == DRNET_FN_UNLOCK_REC:
            return self.release_distributed_lock(
                str(body.get("share", "")),
                str(body.get("resource", "")),
                int(body.get("start_rec", 0)),
                int(body.get("end_rec", 0)),
                src,
            )

        if fn == DRNET_FN_READ_SHARE:
            skey = str(body.get("share", "")).strip().upper()
            rkey = str(body.get("resource", "")).strip().upper()
            rec_no = int(body.get("rec_no", 0))
            share = self.shares.get(skey)
            if share is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": f"SHARE_NOT_FOUND:{skey}"}
            if share.allowed_nodes is not None and src not in share.allowed_nodes:
                return {"ok": False, "code": DRI_ERR_DRNET_AUTH, "error": "NODE_ACL_DENIED"}
            val = share.records.get(rkey, {}).get(rec_no)
            return {"ok": True, "code": DRI_OK, "share": skey, "resource": rkey, "rec_no": rec_no, "value": val}

        if fn == DRNET_FN_WRITE_SHARE:
            skey = str(body.get("share", "")).strip().upper()
            rkey = str(body.get("resource", "")).strip().upper()
            rec_no = int(body.get("rec_no", 0))
            value = str(body.get("value", ""))
            share = self.shares.get(skey)
            if share is None:
                return {"ok": False, "code": DRI_ERR_INVALID, "error": f"SHARE_NOT_FOUND:{skey}"}
            if share.allowed_nodes is not None and src not in share.allowed_nodes:
                return {"ok": False, "code": DRI_ERR_DRNET_AUTH, "error": "NODE_ACL_DENIED"}
            if share.readonly:
                return {"ok": False, "code": DRI_ERR_DRNET_AUTH, "error": "SHARE_READONLY"}
            for lk in self.locks.values():
                if (
                    lk.share == skey
                    and lk.resource == rkey
                    and lk.owner_node != src
                    and lk.start_rec <= rec_no <= lk.end_rec
                ):
                    return {
                        "ok": False,
                        "code": DRI_ERR_LOCK_CONFLICT,
                        "error": "RECORD_LOCKED_BY_PEER",
                        "holder_node": lk.owner_node,
                    }
            share.records.setdefault(rkey, {})[rec_no] = value
            return {"ok": True, "code": DRI_OK, "share": skey, "resource": rkey, "rec_no": rec_no}

        return {"ok": False, "code": DRI_ERR_DRNET_AUTH, "error": f"UNAUTHORIZED_VERB:0x{fn:02X}"}

    # Requester API (Peer Client Role)
    def request(self, dest_node: int, func_code: int, body: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if self._mesh is None:
            return {"ok": False, "code": DRI_ERR_INVALID, "error": "NODE_NOT_ATTACHED_TO_MESH"}
        self.requests_issued += 1
        return self._mesh.send_request(self.node_id, int(dest_node), int(func_code), body or {})

    def remote_ping(self, dest_node: int, msg: str = "PING") -> dict[str, Any]:
        return self.request(dest_node, DRNET_FN_PING, {"msg": msg})

    def remote_read(self, dest_node: int, share: str, resource: str, rec_no: int) -> dict[str, Any]:
        return self.request(
            dest_node, DRNET_FN_READ_SHARE, {"share": share, "resource": resource, "rec_no": int(rec_no)}
        )

    def remote_write(
        self, dest_node: int, share: str, resource: str, rec_no: int, value: str
    ) -> dict[str, Any]:
        return self.request(
            dest_node,
            DRNET_FN_WRITE_SHARE,
            {"share": share, "resource": resource, "rec_no": int(rec_no), "value": str(value)},
        )

    def remote_lock(
        self,
        dest_node: int,
        share: str,
        resource: str,
        start_rec: int,
        end_rec: int,
        *,
        lease_ticks: int = 10,
    ) -> dict[str, Any]:
        return self.request(
            dest_node,
            DRNET_FN_LOCK_REC,
            {
                "share": share,
                "resource": resource,
                "start_rec": int(start_rec),
                "end_rec": int(end_rec),
                "lease_ticks": int(lease_ticks),
            },
        )

    def remote_unlock(
        self, dest_node: int, share: str, resource: str, start_rec: int, end_rec: int
    ) -> dict[str, Any]:
        return self.request(
            dest_node,
            DRNET_FN_UNLOCK_REC,
            {
                "share": share,
                "resource": resource,
                "start_rec": int(start_rec),
                "end_rec": int(end_rec),
            },
        )


class DrNetMesh:
    """In-memory DR NET peer transport router with HMAC-SHA384 auth & Halbwachs P' gate."""

    def __init__(
        self,
        *,
        allowed_verbs: Sequence[int] | None = None,
        max_frame_bytes: int = 8192,
    ) -> None:
        self.nodes: dict[int, DrNetNode] = {}
        self._node_secrets: dict[int, bytes] = {}
        self._tx_nonces: dict[tuple[int, int], int] = {}
        self._rx_nonces: dict[tuple[int, int], int] = {}
        self.allowed_verbs: set[int] = set(
            ALLOWED_DRNET_VERBS if allowed_verbs is None else (int(v) & 0xFF for v in allowed_verbs)
        )
        self.max_frame_bytes: int = max(256, int(max_frame_bytes))
        self.tick: int = 0
        self.auth_denials: int = 0
        self.frames_delivered: int = 0
        self.audit_log: list[dict[str, Any]] = []

    def register_node(self, node: DrNetNode, *, shared_secret: bytes | str | None = None) -> None:
        if node.node_id in self.nodes:
            raise ValueError(f"Duplicate DR NET node_id {node.node_id}")
        if shared_secret is None:
            secret_b = hashlib.sha384(f"drnet-peer:{node.node_id}:{node.name}".encode("utf-8")).digest()
        elif isinstance(shared_secret, str):
            secret_b = shared_secret.encode("utf-8")
        else:
            secret_b = bytes(shared_secret)
        self.nodes[node.node_id] = node
        self._node_secrets[node.node_id] = secret_b
        node._mesh = self

    def advance_tick(self, delta: int = 1) -> dict[str, Any]:
        """Advance monotonic mesh clock and expire stale distributed record lock leases."""
        step = max(1, int(delta))
        self.tick += step
        expired_total = 0
        for node in self.nodes.values():
            expired_total += node.expire_leases(self.tick)
        return {"tick": self.tick, "leases_expired": expired_total}

    def build_signed_frame(
        self,
        src_node: int,
        dest_node: int,
        func_code: int,
        body: Mapping[str, Any],
        *,
        secret_override: bytes | None = None,
        nonce_override: int | None = None,
    ) -> bytes:
        pair = (int(src_node), int(dest_node))
        if nonce_override is None:
            nonce = self._tx_nonces.get(pair, 0) + 1
            self._tx_nonces[pair] = nonce
        else:
            nonce = int(nonce_override)
        secret = secret_override if secret_override is not None else self._node_secrets.get(int(src_node), b"")
        mac = _compute_peer_hmac(
            secret,
            src_node=src_node,
            dest_node=dest_node,
            func_code=func_code,
            nonce=nonce,
            body=body,
        )
        envelope_payload = {
            "nonce": nonce,
            "hmac_sha384": mac,
            "body": dict(body),
        }
        return encode_nd_rpc(dest_node=dest_node, src_node=src_node, func_code=func_code, payload=envelope_payload, fmt=0)

    def _reject_auth(self, reason: str, **extra: Any) -> dict[str, Any]:
        self.auth_denials += 1
        rec = {
            "ok": False,
            "code": DRI_ERR_DRNET_AUTH,
            "gate": "HALBWACHS_P_PRIME_VETO",
            "reason": reason,
            "tick": self.tick,
            **extra,
        }
        self.audit_log.append(rec)
        return rec

    def transmit_raw(self, frame_bytes: bytes) -> dict[str, Any]:
        """Screen a raw NdRpcFrame through the Halbwachs P' gate and deliver to target peer."""
        if len(frame_bytes) > self.max_frame_bytes:
            return self._reject_auth("FRAME_EXCEEDS_BOUNDED_LIMIT", size=len(frame_bytes))

        # 1. Verify SHA-384 frame integrity via Pillar 10 decode_nd_rpc
        try:
            frame = decode_nd_rpc(frame_bytes)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return self._reject_auth(f"ND_RPC_TAMPER:{exc}")

        if frame.src_node not in self.nodes or frame.dest_node not in self.nodes:
            return self._reject_auth("UNKNOWN_PEER_NODE", src=frame.src_node, dest=frame.dest_node)

        # 2. Halbwachs P' verb allowlist & constitutional non-clinical guard
        if frame.func_code not in self.allowed_verbs:
            return self._reject_auth(
                f"UNAUTHORIZED_VERB:0x{frame.func_code:02X}",
                src=frame.src_node,
                dest=frame.dest_node,
            )

        body = frame.payload.get("body")
        if not isinstance(body, Mapping):
            return self._reject_auth("MALFORMED_BODY", src=frame.src_node, dest=frame.dest_node)
        if body.get("clinical_action_authorized") is True:
            return self._reject_auth("CONSTITUTIONAL_INVARIANT_VIOLATION", src=frame.src_node)

        # 3. Verify HMAC-SHA384 peer authentication token
        got_mac = str(frame.payload.get("hmac_sha384", ""))
        nonce = int(frame.payload.get("nonce", 0))
        secret = self._node_secrets[frame.src_node]
        expected_mac = _compute_peer_hmac(
            secret,
            src_node=frame.src_node,
            dest_node=frame.dest_node,
            func_code=frame.func_code,
            nonce=nonce,
            body=body,
        )
        if not hmac.compare_digest(got_mac, expected_mac):
            return self._reject_auth("HMAC_AUTH_MISMATCH", src=frame.src_node, dest=frame.dest_node)

        # 4. Monotonic anti-replay nonce check
        pair = (frame.src_node, frame.dest_node)
        last_rx = self._rx_nonces.get(pair, 0)
        if nonce <= last_rx:
            return self._reject_auth(
                "REPLAY_NONCE_REJECTED", src=frame.src_node, dest=frame.dest_node, nonce=nonce, last_rx=last_rx
            )
        self._rx_nonces[pair] = nonce

        # 5. Deliver to destination peer server and attest response with NdRpcFrame fmt=1
        target = self.nodes[frame.dest_node]
        resp_body = target.handle_request(frame, self.tick)
        resp_bytes = encode_nd_rpc(
            dest_node=frame.src_node,
            src_node=frame.dest_node,
            func_code=frame.func_code,
            payload=resp_body,
            fmt=1,
        )
        verified_resp = decode_nd_rpc(resp_bytes)
        self.frames_delivered += 1
        out = dict(verified_resp.payload)
        out["request_sha384"] = frame.sha384
        out["response_sha384"] = verified_resp.sha384
        out["tick"] = self.tick
        self.audit_log.append(
            {
                "ok": bool(out.get("ok", False)),
                "src": frame.src_node,
                "dest": frame.dest_node,
                "fn": frame.func_code,
                "nonce": nonce,
                "request_sha384": frame.sha384,
                "response_sha384": verified_resp.sha384,
                "tick": self.tick,
            }
        )
        return out

    def send_request(
        self,
        src_node: int,
        dest_node: int,
        func_code: int,
        body: Mapping[str, Any],
    ) -> dict[str, Any]:
        frame_bytes = self.build_signed_frame(src_node, dest_node, func_code, body)
        return self.transmit_raw(frame_bytes)

    def snapshot(self) -> dict[str, Any]:
        return {
            "contract": DRNET_CONTRACT,
            "tick": self.tick,
            "nodes": [
                {
                    "node_id": n.node_id,
                    "name": n.name,
                    "shares": sorted(n.shares.keys()),
                    "active_locks": len(n.locks),
                    "requests_served": n.requests_served,
                    "requests_issued": n.requests_issued,
                    "leases_expired": n.leases_expired,
                }
                for n in sorted(self.nodes.values(), key=lambda x: x.node_id)
            ],
            "frames_delivered": self.frames_delivered,
            "auth_denials": self.auth_denials,
            "constitutional": constitutional_metadata(),
        }
