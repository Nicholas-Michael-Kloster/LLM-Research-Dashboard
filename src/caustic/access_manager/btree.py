"""Height-balanced B+ Tree index file engine (.IDX) for Digital Research Access Manager.

Implements exact Reference Manual (March 1983) B+ tree semantics:
  - Fixed page size = NNSEC% * 128 bytes; MAXKV = floor_even(((page_size - 10) / (KEYLEN% + 4))).
  - All (key, 32-bit DRN) entries stored in doubly-linked leaf nodes for O(1) NXTKEY/PRVKEY.
  - Local left/right sibling key rotation before splitting (Reference Manual p. 3-69).
  - Sibling borrow and merge on deletion preserving >= MAXKV // 2 occupancy on non-root nodes.
  - Automatic 2-byte duplicate-key sequence suffixing (DUPKEY%=1, KEYTYP%=0), exhaustion warning
    (ADDKEY=0 on 0xFFFF), and immediate reuse when the tail duplicate is deleted.
  - Signed little-endian two's complement integer keys (KEYTYP%=1) and space-padded alphanumeric keys.
  - Dirty-open corruption detection (40/BH), password verification (89/EI), 65,535-node ceiling
    (155/IK), shared LRU node buffering, CRC32C page side-checksums, SHA-384 header seal, and WAL.
"""
from __future__ import annotations

import os
import struct
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import (
    AMError,
    AccessManagerInternalError,
    AccessManagerUserError,
    AddKeyResult,
    DelKeyResult,
    KEY_DRN_BYTES,
    KeyType,
    MAX_NODES_16BIT,
    MIN_KEYS_PER_NODE,
    NODE_HEADER_BYTES,
    SECTOR_BYTES,
    UpdPtrResult,
    compute_max_keys_per_node,
)
from .keys import (
    KeyInput,
    attach_dup_seq,
    encode_dup_prefix,
    extract_dup_seq,
    is_null_key,
    key_sort_value,
    normalize_key,
    validate_index_key_spec,
)
from .wal_buffer import (
    AccessManagerWAL,
    LRUBufferPool,
    crc32c,
    sha384_bytes,
)

IDX_SIGNATURE: bytes = b"AMIDX11\x00"
IDX_VERSION: int = 1
# 128-byte index file header (bytes 0..127 of page 0)
_IDX_HDR_STRUCT = struct.Struct("<8sHHHBBHHHHHHIBBBB32sQI32s16x")
assert _IDX_HDR_STRUCT.size == 128

NODE_KIND_FREE: int = 0
NODE_KIND_LEAF: int = 1
NODE_KIND_INTERNAL: int = 2
# 10-byte node header matching exact ((NNSEC*128) - 10) / (KEYLEN + 4) formula
_NODE_HDR_STRUCT = struct.Struct("<BHHHHB")
assert _NODE_HDR_STRUCT.size == NODE_HEADER_BYTES

_CRC_ENTRY_STRUCT = struct.Struct("<I")


def _hash_password(password: str) -> bytes:
    return sha384_bytes(b"AMIDX-PW:" + password.encode("utf-8"))[:32]


@dataclass
class BTreeNode:
    node_id: int
    kind: int  # NODE_KIND_LEAF | NODE_KIND_INTERNAL | NODE_KIND_FREE
    keys: list[bytes]
    drns: list[int]  # Leaf only (len == len(keys))
    children: list[int]  # Internal only (len == len(keys) + 1)
    prev_leaf: int = 0  # Leaf only (also next_free when FREE)
    next_leaf: int = 0  # Leaf only


@dataclass
class IndexHeader:
    nnsec: int
    keylen: int
    keytyp: int
    dupkey: int
    maxkv: int
    root_node: int = 0
    first_leaf: int = 0
    last_leaf: int = 0
    num_nodes: int = 0
    free_node_head: int = 0
    num_keys: int = 0
    dirty_flag: int = 0
    hardened_flag: int = 1
    pw_flag: int = 0
    pw_hash: bytes = b"\x00" * 32
    wal_lsn: int = 0

    def pack(self, page_size: int) -> bytes:
        prefix = struct.pack(
            "<8sHHHBBHHHHHHIBBBB32sQ",
            IDX_SIGNATURE,
            IDX_VERSION,
            self.nnsec,
            self.keylen,
            self.keytyp,
            self.dupkey,
            self.maxkv,
            self.root_node,
            self.first_leaf,
            self.last_leaf,
            self.num_nodes,
            self.free_node_head,
            self.num_keys,
            self.dirty_flag,
            self.hardened_flag,
            self.pw_flag,
            0,
            self.pw_hash,
            self.wal_lsn,
        )
        chk = crc32c(prefix)
        with_crc = prefix + struct.pack("<I", chk)
        seal = sha384_bytes(with_crc)[:32]
        hdr128 = with_crc + seal + (b"\x00" * 16)
        assert len(hdr128) == 128
        if page_size > 128:
            return hdr128 + (b"\x00" * (page_size - 128))
        return hdr128

    @classmethod
    def unpack(cls, page0: bytes, *, check_integrity: bool = True) -> "IndexHeader":
        if len(page0) < 128:
            raise AccessManagerUserError(AMError.AG_IDX_NO_HEADER, "Index header shorter than 128 bytes")
        hdr128 = page0[:128]
        (
            sig,
            version,
            nnsec,
            keylen,
            keytyp,
            dupkey,
            maxkv,
            root_node,
            first_leaf,
            last_leaf,
            num_nodes,
            free_node_head,
            num_keys,
            dirty_flag,
            hardened_flag,
            pw_flag,
            _res,
            pw_hash,
            wal_lsn,
            stored_crc,
            stored_seal,
        ) = _IDX_HDR_STRUCT.unpack(hdr128)
        if sig != IDX_SIGNATURE or version != IDX_VERSION:
            if check_integrity:
                raise AccessManagerUserError(AMError.AG_IDX_NO_HEADER, "Invalid index header signature")
        if check_integrity and hardened_flag:
            calc_crc = crc32c(hdr128[:76])
            calc_seal = sha384_bytes(hdr128[:80])[:32]
            if calc_crc != stored_crc or calc_seal != stored_seal:
                raise AccessManagerUserError(
                    AMError.BH_IDX_CORRUPT,
                    "Index header CRC32C/SHA-384 seal mismatch",
                )
        return cls(
            nnsec=nnsec,
            keylen=keylen,
            keytyp=keytyp,
            dupkey=dupkey,
            maxkv=maxkv,
            root_node=root_node,
            first_leaf=first_leaf,
            last_leaf=last_leaf,
            num_nodes=num_nodes,
            free_node_head=free_node_head,
            num_keys=num_keys,
            dirty_flag=dirty_flag,
            hardened_flag=hardened_flag,
            pw_flag=pw_flag,
            pw_hash=pw_hash,
            wal_lsn=wal_lsn,
        )


def pack_node(node: BTreeNode, keylen: int, page_size: int) -> bytes:
    """Serialize a BTreeNode into an exact `page_size`-byte buffer."""
    buf = bytearray(page_size)
    if node.kind == NODE_KIND_FREE:
        _NODE_HDR_STRUCT.pack_into(buf, 0, NODE_KIND_FREE, 0, node.prev_leaf, 0, 0, 0)
        return bytes(buf)

    count = len(node.keys)
    if node.kind == NODE_KIND_LEAF:
        _NODE_HDR_STRUCT.pack_into(buf, 0, NODE_KIND_LEAF, count, node.prev_leaf, node.next_leaf, 0, 0)
        off = NODE_HEADER_BYTES
        for k, drn in zip(node.keys, node.drns):
            buf[off : off + keylen] = k
            struct.pack_into("<I", buf, off + keylen, int(drn) & 0xFFFFFFFF)
            off += keylen + KEY_DRN_BYTES
        return bytes(buf)

    if node.kind == NODE_KIND_INTERNAL:
        rightmost = node.children[-1] if node.children else 0
        _NODE_HDR_STRUCT.pack_into(buf, 0, NODE_KIND_INTERNAL, count, rightmost, 0, 0, 0)
        off = NODE_HEADER_BYTES
        for i, k in enumerate(node.keys):
            struct.pack_into("<H", buf, off, int(node.children[i]) & 0xFFFF)
            buf[off + 2 : off + 2 + keylen] = k
            off += keylen + 2
        return bytes(buf)

    raise AccessManagerInternalError("N1", f"Unknown node kind {node.kind}")


def unpack_node(node_id: int, raw: bytes, keylen: int) -> BTreeNode:
    """Deserialize a `page_size`-byte buffer into a BTreeNode."""
    kind, count, link_a, link_b, _res, _flags = _NODE_HDR_STRUCT.unpack_from(raw, 0)
    if kind == NODE_KIND_FREE:
        return BTreeNode(node_id=node_id, kind=NODE_KIND_FREE, keys=[], drns=[], children=[], prev_leaf=link_a)

    if kind == NODE_KIND_LEAF:
        keys: list[bytes] = []
        drns: list[int] = []
        off = NODE_HEADER_BYTES
        stride = keylen + KEY_DRN_BYTES
        for _ in range(count):
            k = bytes(raw[off : off + keylen])
            (drn,) = struct.unpack_from("<I", raw, off + keylen)
            keys.append(k)
            drns.append(drn)
            off += stride
        return BTreeNode(
            node_id=node_id,
            kind=NODE_KIND_LEAF,
            keys=keys,
            drns=drns,
            children=[],
            prev_leaf=link_a,
            next_leaf=link_b,
        )

    if kind == NODE_KIND_INTERNAL:
        keys = []
        children: list[int] = []
        off = NODE_HEADER_BYTES
        stride = keylen + 2
        for _ in range(count):
            (child_id,) = struct.unpack_from("<H", raw, off)
            k = bytes(raw[off + 2 : off + 2 + keylen])
            children.append(child_id)
            keys.append(k)
            off += stride
        children.append(link_a)  # rightmost child
        return BTreeNode(
            node_id=node_id,
            kind=NODE_KIND_INTERNAL,
            keys=keys,
            drns=[],
            children=children,
        )

    raise AccessManagerInternalError("N2", f"Corrupt node kind {kind} in node {node_id}")


class BTreeIndexFile:
    """One open Access Manager B+ tree index file bound to a shared LRU buffer pool and optional WAL."""

    def __init__(
        self,
        *,
        path: Path,
        file_tag: int,
        nnsec: int,
        keylen: int,
        keytyp: int,
        dupkey: int,
        buffer_pool: LRUBufferPool,
        password: str | None = None,
        allow_corrupt: bool = False,
        hardened: bool = True,
        wal: AccessManagerWAL | None = None,
        max_nodes: int = MAX_NODES_16BIT,
    ) -> None:
        validate_index_key_spec(keylen, keytyp, dupkey)
        maxkv = compute_max_keys_per_node(nnsec, keylen)
        if maxkv < MIN_KEYS_PER_NODE:
            raise AccessManagerUserError(
                AMError.BG_KEYLEN_TOO_LONG_FOR_NNSEC,
                f"KEYLEN%={keylen} with NNSEC%={nnsec} yields MAXKV={maxkv} < {MIN_KEYS_PER_NODE}",
            )

        self.path = Path(path)
        self.crc_path = self.path.with_suffix(self.path.suffix + ".crc")
        self.file_tag = int(file_tag)
        self.nnsec = int(nnsec)
        self.page_size = self.nnsec * SECTOR_BYTES
        self.buffer_pool = buffer_pool
        self.hardened = bool(hardened)
        self.wal = wal
        self.max_nodes = int(max_nodes)

        # Sequential cursor (invalidated on any add/del/upd per Manual p. 3-59)
        self._cursor: tuple[int, int] | None = None
        self._modified: bool = False
        self._open: bool = False
        self._page_crcs: dict[int, int] = {}
        self._fh: Any = None
        self.rotations_performed: int = 0
        self.splits_performed: int = 0
        self.merges_performed: int = 0
        self.borrows_performed: int = 0

        self.path.parent.mkdir(parents=True, exist_ok=True)
        exists = self.path.exists()
        if exists:
            size = self.path.stat().st_size
            if size < 128:
                if not allow_corrupt:
                    raise AccessManagerUserError(AMError.AG_IDX_NO_HEADER, f"Index file {self.path.name} has no header")
                self._create_new_file(keylen, keytyp, dupkey, maxkv, password)
            else:
                self._open_existing_file(keylen, keytyp, dupkey, password, allow_corrupt=allow_corrupt)
        else:
            self._create_new_file(keylen, keytyp, dupkey, maxkv, password)

    def _create_new_file(
        self,
        keylen: int,
        keytyp: int,
        dupkey: int,
        maxkv: int,
        password: str | None,
    ) -> None:
        eff_dup = 1 if (dupkey == 1 and keytyp == KeyType.ALPHANUMERIC) else 0
        self.header = IndexHeader(
            nnsec=self.nnsec,
            keylen=keylen,
            keytyp=keytyp,
            dupkey=eff_dup,
            maxkv=maxkv,
            dirty_flag=0,
            hardened_flag=1 if self.hardened else 0,
            pw_flag=1 if password else 0,
            pw_hash=_hash_password(password) if password else (b"\x00" * 32),
        )
        self._fh = self.path.open("w+b")
        hdr_bytes = self.header.pack(self.page_size)
        self._fh.seek(0)
        self._fh.write(hdr_bytes)
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._page_crcs = {0: crc32c(hdr_bytes)}
        if self.hardened:
            self._save_crc_sidecar()
        self.buffer_pool.register_flusher(self.file_tag, self._write_page_direct)
        self._open = True

    def _open_existing_file(
        self,
        keylen: int,
        keytyp: int,
        dupkey: int,
        password: str | None,
        *,
        allow_corrupt: bool,
    ) -> None:
        self._fh = self.path.open("r+b")
        self._fh.seek(0)
        raw0 = self._fh.read(self.page_size)
        if len(raw0) < 128:
            self._fh.close()
            raise AccessManagerUserError(AMError.AG_IDX_NO_HEADER, "Truncated index header")
        hdr = IndexHeader.unpack(raw0, check_integrity=not allow_corrupt)

        # Replay WAL before judging dirty flag when WAL is active
        if self.wal is not None and self.wal.enabled and self.wal.wal_path.exists():
            def _apply(ft: int, pno: int, payload: bytes) -> None:
                if ft == self.file_tag and len(payload) == self.page_size:
                    self._fh.seek(pno * self.page_size)
                    self._fh.write(payload)
                    self._page_crcs[pno] = crc32c(payload)
            rep = self.wal.recover(_apply)
            if rep.replayed_pages > 0:
                self._fh.flush()
                os.fsync(self._fh.fileno())
                self._fh.seek(0)
                raw0 = self._fh.read(self.page_size)
                hdr = IndexHeader.unpack(raw0, check_integrity=not allow_corrupt)
                if hdr.dirty_flag:
                    hdr.dirty_flag = 0
                    self._write_header_direct(hdr)

        if not allow_corrupt:
            if hdr.dirty_flag != 0:
                self._fh.close()
                raise AccessManagerUserError(
                    AMError.BH_IDX_CORRUPT,
                    f"Index file {self.path.name} was not closed cleanly (dirty_flag=1)",
                )
            if hdr.nnsec != self.nnsec:
                self._fh.close()
                raise AccessManagerUserError(
                    AMError.II_IDX_BAD_PARAM,
                    f"Index NNSEC% mismatch: file has {hdr.nnsec}, SETUP has {self.nnsec}",
                )
            if hdr.keylen != keylen or hdr.keytyp != keytyp:
                self._fh.close()
                raise AccessManagerUserError(
                    AMError.II_IDX_BAD_PARAM,
                    f"Index key spec mismatch: file has ({hdr.keylen},{hdr.keytyp}), got ({keylen},{keytyp})",
                )
            if hdr.pw_flag:
                if not password or _hash_password(password) != hdr.pw_hash:
                    self._fh.close()
                    raise AccessManagerUserError(AMError.EI_IDX_BAD_PASSWORD, "Incorrect or missing index password")

        self.header = hdr
        if self.hardened and self.crc_path.exists():
            self._load_crc_sidecar()
        self.buffer_pool.register_flusher(self.file_tag, self._write_page_direct)
        self._open = True

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def keylen(self) -> int:
        return self.header.keylen

    @property
    def keytyp(self) -> int:
        return self.header.keytyp

    @property
    def dupkey(self) -> int:
        return self.header.dupkey

    @property
    def maxkv(self) -> int:
        return self.header.maxkv

    @property
    def minkv(self) -> int:
        return self.header.maxkv // 2

    def _load_crc_sidecar(self) -> None:
        raw = self.crc_path.read_bytes()
        count = len(raw) // 4
        self._page_crcs = {i: struct.unpack_from("<I", raw, i * 4)[0] for i in range(count)}

    def _save_crc_sidecar(self) -> None:
        if not self.hardened:
            return
        max_page = max(self._page_crcs.keys(), default=0)
        buf = bytearray((max_page + 1) * 4)
        for pno, cval in self._page_crcs.items():
            struct.pack_into("<I", buf, pno * 4, cval & 0xFFFFFFFF)
        tmp = self.crc_path.with_suffix(self.crc_path.suffix + ".tmp")
        with tmp.open("wb") as fh:
            fh.write(buf)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.crc_path)

    def _write_page_direct(self, file_tag: int, page_no: int, raw: bytes) -> None:
        if file_tag != self.file_tag:
            return
        if self.wal is not None and self.wal.enabled:
            self.header.wal_lsn = self.wal.write_batch_atomic([(self.file_tag, page_no, raw)], do_fsync=True)
        self._fh.seek(page_no * self.page_size)
        self._fh.write(raw)
        self._page_crcs[page_no] = crc32c(raw)

    def _write_header_direct(self, hdr: IndexHeader | None = None) -> None:
        h = hdr or self.header
        raw0 = h.pack(self.page_size)
        self._fh.seek(0)
        self._fh.write(raw0)
        self._fh.flush()
        os.fsync(self._fh.fileno())
        self._page_crcs[0] = crc32c(raw0)

    def _mark_mutated(self) -> None:
        self._cursor = None
        if not self._modified:
            self._modified = True
            if self.header.dirty_flag == 0:
                self.header.dirty_flag = 1
                self._write_header_direct()

    def _read_node(self, node_id: int) -> BTreeNode:
        slot = self.buffer_pool.get(self.file_tag, node_id)
        if slot is not None:
            return unpack_node(node_id, bytes(slot.data), self.keylen)

        self._fh.seek(node_id * self.page_size)
        raw = self._fh.read(self.page_size)
        if len(raw) != self.page_size:
            raise AccessManagerUserError(AMError.AG_IDX_NO_HEADER, f"Short read on index node {node_id}")
        if self.hardened and node_id in self._page_crcs:
            if crc32c(raw) != self._page_crcs[node_id]:
                raise AccessManagerUserError(
                    AMError.BH_IDX_CORRUPT,
                    f"CRC32C mismatch on index page {node_id} of {self.path.name}",
                )
        self.buffer_pool.put(self.file_tag, node_id, raw, dirty=False, flush_cb=self._write_page_direct)
        return unpack_node(node_id, raw, self.keylen)

    def _write_node(self, node: BTreeNode) -> None:
        raw = pack_node(node, self.keylen, self.page_size)
        self.buffer_pool.put(
            self.file_tag,
            node.node_id,
            raw,
            dirty=True,
            flush_cb=self._write_page_direct,
        )

    def _alloc_node(self, kind: int) -> BTreeNode:
        if self.header.free_node_head != 0:
            nid = self.header.free_node_head
            free_node = self._read_node(nid)
            self.header.free_node_head = free_node.prev_leaf
            node = BTreeNode(node_id=nid, kind=kind, keys=[], drns=[], children=[])
            self._write_node(node)
            return node

        if self.header.num_nodes >= self.max_nodes:
            raise AccessManagerUserError(
                AMError.IK_NODES_EXCEED_65535,
                f"Index node limit ({self.max_nodes}) exceeded",
            )
        self.header.num_nodes += 1
        nid = self.header.num_nodes
        node = BTreeNode(node_id=nid, kind=kind, keys=[], drns=[], children=[])
        self._write_node(node)
        return node

    def _free_node(self, node: BTreeNode) -> None:
        node.kind = NODE_KIND_FREE
        node.keys = []
        node.drns = []
        node.children = []
        node.prev_leaf = self.header.free_node_head
        node.next_leaf = 0
        self.header.free_node_head = node.node_id
        self._write_node(node)

    # -----------------------------------------------------------------------
    # Key Ordering Helpers
    # -----------------------------------------------------------------------

    def _find_insert_pos(self, keys: list[bytes], target: bytes, *, right: bool = False) -> int:
        if self.keytyp == KeyType.ALPHANUMERIC:
            return bisect_right(keys, target) if right else bisect_left(keys, target)
        tval = key_sort_value(target, self.keytyp)
        vals = [key_sort_value(k, self.keytyp) for k in keys]
        return bisect_right(vals, tval) if right else bisect_left(vals, tval)

    def _descend_path(self, target: bytes) -> list[tuple[BTreeNode, int]]:
        """Descend from root to the leaf covering `target`, returning [(internal_node, child_idx), ..., (leaf, -1)]."""
        if self.header.root_node == 0:
            return []
        path: list[tuple[BTreeNode, int]] = []
        cur_id = self.header.root_node
        visited = 0
        while True:
            visited += 1
            if visited > 64:
                raise AccessManagerInternalError("T1", "B+ tree height exceeded 64 (cycle detected)")
            node = self._read_node(cur_id)
            if node.kind == NODE_KIND_LEAF:
                path.append((node, -1))
                return path
            if node.kind != NODE_KIND_INTERNAL:
                raise AccessManagerInternalError("T2", f"Unexpected node kind {node.kind} during descent")
            cidx = self._find_insert_pos(node.keys, target, right=True)
            path.append((node, cidx))
            cur_id = node.children[cidx]

    # -----------------------------------------------------------------------
    # Search Operations
    # -----------------------------------------------------------------------

    def frs_key(self) -> tuple[int, bytes | None]:
        if self.header.first_leaf == 0:
            self._cursor = None
            return 0, None
        leaf = self._read_node(self.header.first_leaf)
        if not leaf.keys:
            self._cursor = None
            return 0, None
        self._cursor = (leaf.node_id, 0)
        return leaf.drns[0], leaf.keys[0]

    def las_key(self) -> tuple[int, bytes | None]:
        if self.header.last_leaf == 0:
            self._cursor = None
            return 0, None
        leaf = self._read_node(self.header.last_leaf)
        if not leaf.keys:
            self._cursor = None
            return 0, None
        idx = len(leaf.keys) - 1
        self._cursor = (leaf.node_id, idx)
        return leaf.drns[idx], leaf.keys[idx]

    def get_key(self, raw_key: KeyInput) -> tuple[int, bytes | None]:
        target = normalize_key(raw_key, self.keylen, self.keytyp)
        return self._get_exact_normalized(target)

    def _get_exact_normalized(self, target: bytes) -> tuple[int, bytes | None]:
        path = self._descend_path(target)
        if not path:
            self._cursor = None
            return 0, None
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, target, right=False)
        if pos < len(leaf.keys) and leaf.keys[pos] == target:
            self._cursor = (leaf.node_id, pos)
            return leaf.drns[pos], leaf.keys[pos]
        self._cursor = None
        return 0, None

    def ser_key(self, raw_key: KeyInput) -> tuple[int, bytes | None]:
        """First entry >= target."""
        target = normalize_key(raw_key, self.keylen, self.keytyp)
        return self._ser_normalized(target)

    def _ser_normalized(self, target: bytes) -> tuple[int, bytes | None]:
        path = self._descend_path(target)
        if not path:
            self._cursor = None
            return 0, None
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, target, right=False)
        if pos < len(leaf.keys):
            self._cursor = (leaf.node_id, pos)
            return leaf.drns[pos], leaf.keys[pos]
        if leaf.next_leaf != 0:
            nxt = self._read_node(leaf.next_leaf)
            if nxt.keys:
                self._cursor = (nxt.node_id, 0)
                return nxt.drns[0], nxt.keys[0]
        self._cursor = None
        return 0, None

    def aft_key(self, raw_key: KeyInput) -> tuple[int, bytes | None]:
        """First entry strictly > target."""
        target = normalize_key(raw_key, self.keylen, self.keytyp)
        return self._aft_normalized(target)

    def _aft_normalized(self, target: bytes) -> tuple[int, bytes | None]:
        path = self._descend_path(target)
        if not path:
            self._cursor = None
            return 0, None
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, target, right=True)
        if pos < len(leaf.keys):
            self._cursor = (leaf.node_id, pos)
            return leaf.drns[pos], leaf.keys[pos]
        if leaf.next_leaf != 0:
            nxt = self._read_node(leaf.next_leaf)
            if nxt.keys:
                self._cursor = (nxt.node_id, 0)
                return nxt.drns[0], nxt.keys[0]
        self._cursor = None
        return 0, None

    def bef_key(self, raw_key: KeyInput) -> tuple[int, bytes | None]:
        """Last entry strictly < target."""
        target = normalize_key(raw_key, self.keylen, self.keytyp)
        return self._bef_normalized(target)

    def _bef_normalized(self, target: bytes) -> tuple[int, bytes | None]:
        path = self._descend_path(target)
        if not path:
            self._cursor = None
            return 0, None
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, target, right=False) - 1
        if pos >= 0:
            self._cursor = (leaf.node_id, pos)
            return leaf.drns[pos], leaf.keys[pos]
        if leaf.prev_leaf != 0:
            prv = self._read_node(leaf.prev_leaf)
            if prv.keys:
                idx = len(prv.keys) - 1
                self._cursor = (prv.node_id, idx)
                return prv.drns[idx], prv.keys[idx]
        self._cursor = None
        return 0, None

    def nxt_key(self) -> tuple[int, bytes | None]:
        if self._cursor is None:
            return 0, None
        leaf_id, pos = self._cursor
        leaf = self._read_node(leaf_id)
        if pos + 1 < len(leaf.keys):
            self._cursor = (leaf_id, pos + 1)
            return leaf.drns[pos + 1], leaf.keys[pos + 1]
        if leaf.next_leaf != 0:
            nxt = self._read_node(leaf.next_leaf)
            if nxt.keys:
                self._cursor = (nxt.node_id, 0)
                return nxt.drns[0], nxt.keys[0]
        self._cursor = None
        return 0, None

    def prv_key(self) -> tuple[int, bytes | None]:
        if self._cursor is None:
            return 0, None
        leaf_id, pos = self._cursor
        leaf = self._read_node(leaf_id)
        if pos - 1 >= 0:
            self._cursor = (leaf_id, pos - 1)
            return leaf.drns[pos - 1], leaf.keys[pos - 1]
        if leaf.prev_leaf != 0:
            prv = self._read_node(leaf.prev_leaf)
            if prv.keys:
                idx = len(prv.keys) - 1
                self._cursor = (prv.node_id, idx)
                return prv.drns[idx], prv.keys[idx]
        self._cursor = None
        return 0, None

    # -----------------------------------------------------------------------
    # Update Operations: ADDKEY, DELKEY, UPDPTR
    # -----------------------------------------------------------------------

    def add_key(self, raw_key: KeyInput, drn32: int) -> AddKeyResult:
        if is_null_key(raw_key):
            return AddKeyResult.OK
        if drn32 <= 0:
            raise AccessManagerUserError(AMError.BD_ZERO_DRN, "ADDKEY received zero data record number")

        seq_exhausted = False
        if self.dupkey == 1 and self.keytyp == KeyType.ALPHANUMERIC:
            prefix = encode_dup_prefix(raw_key, self.keylen)
            max_probe = attach_dup_seq(prefix, 0xFFFF)
            existing_max, _ = self._get_exact_normalized(max_probe)
            if existing_max != 0:
                return AddKeyResult.DUPLICATE_EXISTS
            prev_drn, prev_key = self._bef_normalized(max_probe)
            if prev_drn != 0 and prev_key is not None and prev_key[:-2] == prefix:
                next_seq = extract_dup_seq(prev_key) + 1
            else:
                next_seq = 0
            key = attach_dup_seq(prefix, next_seq)
            if next_seq == 0xFFFF:
                seq_exhausted = True
        else:
            key = normalize_key(raw_key, self.keylen, self.keytyp)

        if self.header.root_node == 0:
            self._mark_mutated()
            root = self._alloc_node(NODE_KIND_LEAF)
            root.keys = [key]
            root.drns = [int(drn32)]
            self._write_node(root)
            self.header.root_node = root.node_id
            self.header.first_leaf = root.node_id
            self.header.last_leaf = root.node_id
            self.header.num_keys = 1
            return AddKeyResult.DUP_SEQ_EXHAUSTED if seq_exhausted else AddKeyResult.OK

        path = self._descend_path(key)
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, key, right=False)
        if pos < len(leaf.keys) and leaf.keys[pos] == key:
            return AddKeyResult.DUPLICATE_EXISTS

        self._mark_mutated()
        leaf.keys.insert(pos, key)
        leaf.drns.insert(pos, int(drn32))
        self.header.num_keys += 1

        if len(leaf.keys) <= self.maxkv:
            self._write_node(leaf)
            return AddKeyResult.DUP_SEQ_EXHAUSTED if seq_exhausted else AddKeyResult.OK

        # Leaf overflow: try local sibling rotation before splitting (Manual p. 3-69)
        if len(path) >= 2:
            parent, cidx = path[-2]
            if self._try_rotate_leaf_overflow(parent, cidx, leaf):
                self.rotations_performed += 1
                return AddKeyResult.DUP_SEQ_EXHAUSTED if seq_exhausted else AddKeyResult.OK

        # Split leaf
        sep_key, right_id = self._split_leaf(leaf)
        self.splits_performed += 1
        self._propagate_insert(path[:-1], sep_key, right_id)
        return AddKeyResult.DUP_SEQ_EXHAUSTED if seq_exhausted else AddKeyResult.OK

    def _try_rotate_leaf_overflow(self, parent: BTreeNode, cidx: int, leaf: BTreeNode) -> bool:
        # Rotate smallest key to left sibling if it has room
        if cidx > 0:
            left = self._read_node(parent.children[cidx - 1])
            if len(left.keys) < self.maxkv:
                left.keys.append(leaf.keys.pop(0))
                left.drns.append(leaf.drns.pop(0))
                parent.keys[cidx - 1] = leaf.keys[0]
                self._write_node(left)
                self._write_node(leaf)
                self._write_node(parent)
                return True
        # Rotate largest key to right sibling if it has room
        if cidx + 1 < len(parent.children):
            right = self._read_node(parent.children[cidx + 1])
            if len(right.keys) < self.maxkv:
                right.keys.insert(0, leaf.keys.pop())
                right.drns.insert(0, leaf.drns.pop())
                parent.keys[cidx] = right.keys[0]
                self._write_node(leaf)
                self._write_node(right)
                self._write_node(parent)
                return True
        return False

    def _split_leaf(self, leaf: BTreeNode) -> tuple[bytes, int]:
        mid = len(leaf.keys) // 2
        right = self._alloc_node(NODE_KIND_LEAF)
        right.keys = leaf.keys[mid:]
        right.drns = leaf.drns[mid:]
        leaf.keys = leaf.keys[:mid]
        leaf.drns = leaf.drns[:mid]

        old_next = leaf.next_leaf
        right.prev_leaf = leaf.node_id
        right.next_leaf = old_next
        leaf.next_leaf = right.node_id
        if old_next != 0:
            nxt_node = self._read_node(old_next)
            nxt_node.prev_leaf = right.node_id
            self._write_node(nxt_node)
        else:
            self.header.last_leaf = right.node_id

        self._write_node(leaf)
        self._write_node(right)
        return right.keys[0], right.node_id

    def _propagate_insert(self, ancestors: list[tuple[BTreeNode, int]], sep_key: bytes, right_id: int) -> None:
        idx = len(ancestors) - 1
        while idx >= 0:
            node, cidx = ancestors[idx]
            node.keys.insert(cidx, sep_key)
            node.children.insert(cidx + 1, right_id)
            if len(node.keys) <= self.maxkv:
                self._write_node(node)
                return

            # Try internal sibling rotation before splitting
            if idx > 0:
                gp, gp_cidx = ancestors[idx - 1]
                if self._try_rotate_internal_overflow(gp, gp_cidx, node):
                    self.rotations_performed += 1
                    return

            # Split internal node
            mid = len(node.keys) // 2
            promote = node.keys[mid]
            right_node = self._alloc_node(NODE_KIND_INTERNAL)
            right_node.keys = node.keys[mid + 1 :]
            right_node.children = node.children[mid + 1 :]
            node.keys = node.keys[:mid]
            node.children = node.children[: mid + 1]
            self._write_node(node)
            self._write_node(right_node)
            self.splits_performed += 1

            sep_key = promote
            right_id = right_node.node_id
            idx -= 1

        # Create new root
        old_root = self.header.root_node
        new_root = self._alloc_node(NODE_KIND_INTERNAL)
        new_root.keys = [sep_key]
        new_root.children = [old_root, right_id]
        self._write_node(new_root)
        self.header.root_node = new_root.node_id

    def _try_rotate_internal_overflow(self, parent: BTreeNode, cidx: int, node: BTreeNode) -> bool:
        if cidx > 0:
            left = self._read_node(parent.children[cidx - 1])
            if len(left.keys) < self.maxkv:
                left.keys.append(parent.keys[cidx - 1])
                left.children.append(node.children.pop(0))
                parent.keys[cidx - 1] = node.keys.pop(0)
                self._write_node(left)
                self._write_node(node)
                self._write_node(parent)
                return True
        if cidx + 1 < len(parent.children):
            right = self._read_node(parent.children[cidx + 1])
            if len(right.keys) < self.maxkv:
                right.keys.insert(0, parent.keys[cidx])
                right.children.insert(0, node.children.pop())
                parent.keys[cidx] = node.keys.pop()
                self._write_node(node)
                self._write_node(right)
                self._write_node(parent)
                return True
        return False

    def upd_ptr(self, raw_key: KeyInput, new_drn32: int) -> UpdPtrResult:
        if new_drn32 <= 0:
            raise AccessManagerUserError(AMError.BD_ZERO_DRN, "UPDPTR received zero data record number")
        key = normalize_key(raw_key, self.keylen, self.keytyp)
        path = self._descend_path(key)
        if not path:
            return UpdPtrResult.NOT_FOUND
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, key, right=False)
        if pos >= len(leaf.keys) or leaf.keys[pos] != key:
            return UpdPtrResult.NOT_FOUND
        self._mark_mutated()
        leaf.drns[pos] = int(new_drn32)
        self._write_node(leaf)
        return UpdPtrResult.OK

    def del_key(self, raw_key: KeyInput, drn32: int) -> DelKeyResult:
        if is_null_key(raw_key):
            return DelKeyResult.OK
        if self.header.root_node == 0:
            return DelKeyResult.NOT_FOUND

        if self.dupkey == 1 and self.keytyp == KeyType.ALPHANUMERIC:
            prefix = encode_dup_prefix(raw_key, self.keylen)
            probe = attach_dup_seq(prefix, 0)
            found_drn, found_key = self._ser_normalized(probe)
            matched_prefix = False
            exact_target: bytes | None = None
            while found_drn != 0 and found_key is not None and found_key[:-2] == prefix:
                matched_prefix = True
                if found_drn == int(drn32):
                    exact_target = found_key
                    break
                found_drn, found_key = self.nxt_key()
            if not matched_prefix:
                return DelKeyResult.NOT_FOUND
            if exact_target is None:
                return DelKeyResult.DRN_MISMATCH
            target_key = exact_target
        else:
            target_key = normalize_key(raw_key, self.keylen, self.keytyp)

        path = self._descend_path(target_key)
        if not path:
            return DelKeyResult.NOT_FOUND
        leaf, _ = path[-1]
        pos = self._find_insert_pos(leaf.keys, target_key, right=False)
        if pos >= len(leaf.keys) or leaf.keys[pos] != target_key:
            return DelKeyResult.NOT_FOUND
        if leaf.drns[pos] != int(drn32):
            return DelKeyResult.DRN_MISMATCH

        self._mark_mutated()
        leaf.keys.pop(pos)
        leaf.drns.pop(pos)
        self.header.num_keys -= 1

        if len(path) == 1:
            # Leaf is root
            if not leaf.keys:
                self._free_node(leaf)
                self.header.root_node = 0
                self.header.first_leaf = 0
                self.header.last_leaf = 0
            else:
                self._write_node(leaf)
            return DelKeyResult.OK

        if len(leaf.keys) >= self.minkv:
            self._write_node(leaf)
            return DelKeyResult.OK

        self._rebalance_leaf_underflow(path)
        return DelKeyResult.OK

    def _rebalance_leaf_underflow(self, path: list[tuple[BTreeNode, int]]) -> None:
        leaf, _ = path[-1]
        parent, cidx = path[-2]

        # Try borrow from left sibling
        if cidx > 0:
            left = self._read_node(parent.children[cidx - 1])
            if len(left.keys) > self.minkv:
                leaf.keys.insert(0, left.keys.pop())
                leaf.drns.insert(0, left.drns.pop())
                parent.keys[cidx - 1] = leaf.keys[0]
                self._write_node(left)
                self._write_node(leaf)
                self._write_node(parent)
                self.borrows_performed += 1
                return

        # Try borrow from right sibling
        if cidx + 1 < len(parent.children):
            right = self._read_node(parent.children[cidx + 1])
            if len(right.keys) > self.minkv:
                leaf.keys.append(right.keys.pop(0))
                leaf.drns.append(right.drns.pop(0))
                parent.keys[cidx] = right.keys[0]
                self._write_node(leaf)
                self._write_node(right)
                self._write_node(parent)
                self.borrows_performed += 1
                return

        # Merge with left or right sibling
        if cidx > 0:
            left = self._read_node(parent.children[cidx - 1])
            left.keys.extend(leaf.keys)
            left.drns.extend(leaf.drns)
            left.next_leaf = leaf.next_leaf
            if leaf.next_leaf != 0:
                nxt = self._read_node(leaf.next_leaf)
                nxt.prev_leaf = left.node_id
                self._write_node(nxt)
            else:
                self.header.last_leaf = left.node_id
            self._write_node(left)
            self._free_node(leaf)
            parent.keys.pop(cidx - 1)
            parent.children.pop(cidx)
        else:
            right = self._read_node(parent.children[1])
            leaf.keys.extend(right.keys)
            leaf.drns.extend(right.drns)
            leaf.next_leaf = right.next_leaf
            if right.next_leaf != 0:
                nxt = self._read_node(right.next_leaf)
                nxt.prev_leaf = leaf.node_id
                self._write_node(nxt)
            else:
                self.header.last_leaf = leaf.node_id
            self._write_node(leaf)
            self._free_node(right)
            parent.keys.pop(0)
            parent.children.pop(1)

        self.merges_performed += 1
        self._rebalance_internal_up(path[:-1])

    def _rebalance_internal_up(self, ancestors: list[tuple[BTreeNode, int]]) -> None:
        idx = len(ancestors) - 1
        while idx >= 0:
            node, _ = ancestors[idx]
            if idx == 0:
                # Root internal node
                if len(node.keys) == 0:
                    new_root = node.children[0]
                    self._free_node(node)
                    self.header.root_node = new_root
                else:
                    self._write_node(node)
                return

            if len(node.keys) >= self.minkv:
                self._write_node(node)
                return

            parent, cidx = ancestors[idx - 1]
            # Borrow from left internal sibling
            if cidx > 0:
                left = self._read_node(parent.children[cidx - 1])
                if len(left.keys) > self.minkv:
                    node.keys.insert(0, parent.keys[cidx - 1])
                    node.children.insert(0, left.children.pop())
                    parent.keys[cidx - 1] = left.keys.pop()
                    self._write_node(left)
                    self._write_node(node)
                    self._write_node(parent)
                    self.borrows_performed += 1
                    return

            # Borrow from right internal sibling
            if cidx + 1 < len(parent.children):
                right = self._read_node(parent.children[cidx + 1])
                if len(right.keys) > self.minkv:
                    node.keys.append(parent.keys[cidx])
                    node.children.append(right.children.pop(0))
                    parent.keys[cidx] = right.keys.pop(0)
                    self._write_node(node)
                    self._write_node(right)
                    self._write_node(parent)
                    self.borrows_performed += 1
                    return

            # Merge internal node
            if cidx > 0:
                left = self._read_node(parent.children[cidx - 1])
                left.keys.append(parent.keys.pop(cidx - 1))
                left.keys.extend(node.keys)
                left.children.extend(node.children)
                parent.children.pop(cidx)
                self._write_node(left)
                self._free_node(node)
            else:
                right = self._read_node(parent.children[1])
                node.keys.append(parent.keys.pop(0))
                node.keys.extend(right.keys)
                node.children.extend(right.children)
                parent.children.pop(1)
                self._write_node(node)
                self._free_node(right)

            self.merges_performed += 1
            idx -= 1

    # -----------------------------------------------------------------------
    # Flush / Save / Close / Erase / Structural Audit
    # -----------------------------------------------------------------------

    def save(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.BN_IDX_NOT_OPEN, "Index file not open")
        if not self._modified and self.header.dirty_flag == 0:
            return
        self.buffer_pool.flush_file(self.file_tag, self._write_page_direct)
        self.header.dirty_flag = 0
        self._write_header_direct()
        if self.hardened:
            self._save_crc_sidecar()
        if self.wal is not None and self.wal.enabled:
            self.header.wal_lsn = self.wal.checkpoint_truncate()
            self._write_header_direct()
        self._modified = False

    def close(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.BL_IDX_INACTIVE, "Index file already closed")
        self.save()
        self.buffer_pool.invalidate_file(self.file_tag)
        self.buffer_pool.unregister_flusher(self.file_tag)
        self._fh.close()
        self._open = False

    def abort_close_dirty(self) -> None:
        """Simulate abrupt power loss without flushing dirty header/buffers (for crash-recovery tests)."""
        self.buffer_pool.invalidate_file(self.file_tag)
        self.buffer_pool.unregister_flusher(self.file_tag)
        if self._fh and not self._fh.closed:
            self._fh.close()
        self._open = False

    def erase(self) -> None:
        if not self._open:
            raise AccessManagerUserError(AMError.IA_ERAIDX_NOT_OPEN, "Index file not open for ERAIDX")
        self.buffer_pool.invalidate_file(self.file_tag)
        self.buffer_pool.unregister_flusher(self.file_tag)
        if self._fh and not self._fh.closed:
            self._fh.close()
        self._open = False
        if not self.path.exists():
            raise AccessManagerUserError(AMError.IB_ERAIDX_NOT_FOUND, f"Index file missing: {self.path}")
        self.path.unlink()
        if self.crc_path.exists():
            self.crc_path.unlink()

    def verify_invariants(self) -> dict[str, Any]:
        """Exhaustively audit B+ tree structural invariants (height balance, sort order, links, occupancy)."""
        violations: list[str] = []
        if self.header.root_node == 0:
            if self.header.num_keys != 0 or self.header.first_leaf != 0 or self.header.last_leaf != 0:
                violations.append("empty_root_metadata_mismatch")
            return {
                "ok": len(violations) == 0,
                "height": 0,
                "num_keys": 0,
                "num_nodes": self.header.num_nodes,
                "leaf_count": 0,
                "violations": violations,
            }

        leaf_depths: set[int] = set()
        dfs_leaves: list[int] = []
        total_leaf_keys = 0
        visited_nodes: set[int] = set()

        def _walk(nid: int, depth: int, low_bound: bytes | None, high_bound: bytes | None) -> None:
            nonlocal total_leaf_keys
            if nid in visited_nodes:
                violations.append(f"cycle_at_node_{nid}")
                return
            visited_nodes.add(nid)
            node = self._read_node(nid)
            is_root = nid == self.header.root_node

            if len(node.keys) > self.maxkv:
                violations.append(f"node_{nid}_overflow_{len(node.keys)}>{self.maxkv}")
            if not is_root and len(node.keys) < self.minkv:
                violations.append(f"node_{nid}_underflow_{len(node.keys)}<{self.minkv}")

            # Strictly increasing key order inside node
            for i in range(1, len(node.keys)):
                if key_sort_value(node.keys[i - 1], self.keytyp) >= key_sort_value(node.keys[i], self.keytyp):
                    violations.append(f"node_{nid}_unsorted_at_{i}")
            for k in node.keys:
                kv = key_sort_value(k, self.keytyp)
                if low_bound is not None and kv < key_sort_value(low_bound, self.keytyp):
                    violations.append(f"node_{nid}_below_low_bound")
                if high_bound is not None and kv >= key_sort_value(high_bound, self.keytyp):
                    violations.append(f"node_{nid}_above_high_bound")

            if node.kind == NODE_KIND_LEAF:
                leaf_depths.add(depth)
                dfs_leaves.append(nid)
                total_leaf_keys += len(node.keys)
                if len(node.drns) != len(node.keys):
                    violations.append(f"leaf_{nid}_drn_len_mismatch")
            elif node.kind == NODE_KIND_INTERNAL:
                if len(node.children) != len(node.keys) + 1:
                    violations.append(f"internal_{nid}_children_len_mismatch")
                for ci, child_id in enumerate(node.children):
                    lo = low_bound if ci == 0 else node.keys[ci - 1]
                    hi = high_bound if ci == len(node.keys) else node.keys[ci]
                    _walk(child_id, depth + 1, lo, hi)
            else:
                violations.append(f"free_node_{nid}_reachable")

        _walk(self.header.root_node, 1, None, None)

        if len(leaf_depths) != 1:
            violations.append(f"unbalanced_leaf_depths_{sorted(leaf_depths)}")
        if total_leaf_keys != self.header.num_keys:
            violations.append(f"num_keys_mismatch_{total_leaf_keys}!={self.header.num_keys}")

        # Verify doubly-linked leaf chain matches DFS left-to-right leaf order
        fwd: list[int] = []
        cur = self.header.first_leaf
        guard = 0
        while cur != 0 and guard <= self.header.num_nodes + 1:
            fwd.append(cur)
            cur = self._read_node(cur).next_leaf
            guard += 1
        if fwd != dfs_leaves:
            violations.append("forward_leaf_chain_mismatch")

        rev: list[int] = []
        cur = self.header.last_leaf
        guard = 0
        while cur != 0 and guard <= self.header.num_nodes + 1:
            rev.append(cur)
            cur = self._read_node(cur).prev_leaf
            guard += 1
        if list(reversed(rev)) != dfs_leaves:
            violations.append("reverse_leaf_chain_mismatch")

        # Verify free list accounts for all unvisited nodes
        free_nodes: set[int] = set()
        cur = self.header.free_node_head
        guard = 0
        while cur != 0 and guard <= self.header.num_nodes + 1:
            if cur in free_nodes or cur in visited_nodes:
                violations.append(f"free_list_overlap_at_{cur}")
                break
            free_nodes.add(cur)
            cur = self._read_node(cur).prev_leaf
            guard += 1
        if len(visited_nodes) + len(free_nodes) != self.header.num_nodes:
            violations.append(
                f"node_leak_{len(visited_nodes)}+{len(free_nodes)}!={self.header.num_nodes}"
            )

        return {
            "ok": len(violations) == 0,
            "height": next(iter(leaf_depths)) if len(leaf_depths) == 1 else -1,
            "num_keys": self.header.num_keys,
            "num_nodes": self.header.num_nodes,
            "active_nodes": len(visited_nodes),
            "free_nodes": len(free_nodes),
            "leaf_count": len(dfs_leaves),
            "maxkv": self.maxkv,
            "rotations": self.rotations_performed,
            "splits": self.splits_performed,
            "borrows": self.borrows_performed,
            "merges": self.merges_performed,
            "violations": violations,
        }
