"""Pillar 11A: Clean-Room Digital Research Access Manager B-Tree + C99 Lockstep Twin.

Provides:
  1. Exact ABI constants mirrored from `native/c99/dri_kernel_abi.h`
  2. Zero-reorg pure-Python lockstep twin `AccessManagerStore` matching
     `native/c99/dri_access_btree.{h,c}`:
     - Static pool geometry (128 nodes, 256 records, 4 ordered indexes, order t=4)
     - O(1) free-list space reclamation on delete
     - Composite `(key, rec_id)` total ordering with deterministic duplicates
     - Ascending & descending range scans with duplicate-safe branch pruning
     - Multi-process shared/exclusive record locking (`DRI_ERR_BTREE_LOCKED`)
     - Structural invariant audit (`verify_invariants`)
  3. GEM session trace multi-index builder `index_gem_traces(store, rows)`
  4. `verify_access_btree_c99_lockstep(ops=1000, seed=20261227)` compiling
     `dri_access_btree.c` via `cc`/`gcc` into a temp `.so` and asserting 0 divergences.

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import ctypes
import pathlib
import random
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .ccpm_kernel import constitutional_metadata

ACCESS_MANAGER_CONTRACT = "gem-dri-access-manager/v1.0"

# Exact ABI constants (mirrored from dri_abi.yaml -> dri_kernel_abi.h)
DRI_OK = 0
DRI_ERR_INVALID = -1

DRI_BTREE_ORDER = 4
DRI_BTREE_MAX_KEYS = 7
DRI_BTREE_MAX_CHILDREN = 8
DRI_BTREE_MAX_NODES = 128
DRI_BTREE_MAX_RECORDS = 256
DRI_BTREE_MAX_INDEXES = 4
DRI_BTREE_KEY_LEN = 32

DRI_ERR_BTREE_FULL = -27
DRI_ERR_BTREE_NOT_FOUND = -28
DRI_ERR_BTREE_LOCKED = -29
DRI_ERR_BTREE_DUP_LIMIT = -30

DRI_BTLOCK_NONE_VAL = 0
DRI_BTLOCK_SHARED_VAL = 1
DRI_BTLOCK_EXCLUSIVE_VAL = 2
DRI_AM_MAX_SHARED_PIDS = 8


def _norm_key(key: str | bytes | None) -> bytes:
    if key is None:
        return b"\x00" * DRI_BTREE_KEY_LEN
    raw = key.encode("utf-8", errors="replace") if isinstance(key, str) else bytes(key)
    nul = raw.find(b"\x00")
    if nul >= 0:
        raw = raw[:nul]
    raw = raw[: DRI_BTREE_KEY_LEN - 1]
    return raw.ljust(DRI_BTREE_KEY_LEN, b"\x00")


def _key_to_str(raw: bytes) -> str:
    nul = raw.find(b"\x00")
    trimmed = raw[:nul] if nul >= 0 else raw
    return trimmed.decode("utf-8", errors="replace")


@dataclass
class _PyBtEntry:
    key: bytes = b"\x00" * DRI_BTREE_KEY_LEN
    rec_id: int = 0

    def sort_tuple(self) -> tuple[bytes, int]:
        return (self.key, self.rec_id)


@dataclass
class _PyBtNode:
    active: bool = False
    is_leaf: bool = True
    num_keys: int = 0
    next_free: int = -1
    children: list[int] = field(default_factory=lambda: [-1] * DRI_BTREE_MAX_CHILDREN)
    entries: list[_PyBtEntry] = field(default_factory=lambda: [_PyBtEntry() for _ in range(DRI_BTREE_MAX_KEYS)])


@dataclass
class _PyAmRecord:
    active: bool = False
    lock_mode: int = DRI_BTLOCK_NONE_VAL
    shared_pids: list[int] = field(default_factory=list)
    lock_owner_pid: int = 0
    next_free: int = -1
    payload_val: int = 0
    aux_tag: int = 0
    keys: list[bytes] = field(
        default_factory=lambda: [b"\x00" * DRI_BTREE_KEY_LEN for _ in range(DRI_BTREE_MAX_INDEXES)]
    )


class AccessManagerStore:
    """Pure-Python exact lockstep twin of C99 `dri_access_btree.{h,c}`."""

    def __init__(self, num_indexes: int = 4) -> None:
        if num_indexes <= 0 or num_indexes > DRI_BTREE_MAX_INDEXES:
            raise ValueError(f"num_indexes must be in 1..{DRI_BTREE_MAX_INDEXES}, got {num_indexes}")
        self.num_indexes: int = int(num_indexes)
        self.roots: list[int] = [-1] * DRI_BTREE_MAX_INDEXES
        self.dup_limits: list[int] = [0] * DRI_BTREE_MAX_INDEXES
        self.nodes: list[_PyBtNode] = [_PyBtNode() for _ in range(DRI_BTREE_MAX_NODES)]
        for i in range(DRI_BTREE_MAX_NODES):
            self.nodes[i].next_free = i + 1 if i + 1 < DRI_BTREE_MAX_NODES else -1
        self.free_node_head: int = 0
        self.free_node_count: int = DRI_BTREE_MAX_NODES

        self.records: list[_PyAmRecord] = [_PyAmRecord() for _ in range(DRI_BTREE_MAX_RECORDS)]
        for i in range(DRI_BTREE_MAX_RECORDS):
            self.records[i].next_free = i + 1 if i + 1 < DRI_BTREE_MAX_RECORDS else -1
        self.free_rec_head: int = 0
        self.free_rec_count: int = DRI_BTREE_MAX_RECORDS

        self.active_records: int = 0
        self.reclaimed_records: int = 0
        self.reclaimed_nodes: int = 0
        self.total_inserts: int = 0
        self.total_deletes: int = 0
        self.lock_conflicts: int = 0
        # Optional Python-side trace metadata map (keyed by rec_id)
        self.trace_rows: dict[int, dict[str, Any]] = {}

    def set_dup_limit(self, index_id: int, max_dups: int) -> int:
        if index_id < 0 or index_id >= self.num_indexes or max_dups < 0:
            return DRI_ERR_INVALID
        self.dup_limits[index_id] = int(max_dups) & 0xFFFF
        return DRI_OK

    def _node_alloc(self, is_leaf: bool) -> int:
        if self.free_node_head < 0:
            return -1
        nid = self.free_node_head
        n = self.nodes[nid]
        self.free_node_head = n.next_free
        self.free_node_count -= 1
        n.active = True
        n.is_leaf = bool(is_leaf)
        n.num_keys = 0
        n.next_free = -1
        n.children = [-1] * DRI_BTREE_MAX_CHILDREN
        n.entries = [_PyBtEntry() for _ in range(DRI_BTREE_MAX_KEYS)]
        return nid

    def _node_free(self, nid: int) -> None:
        n = self.nodes[nid]
        n.active = False
        n.is_leaf = True
        n.num_keys = 0
        n.children = [-1] * DRI_BTREE_MAX_CHILDREN
        n.entries = [_PyBtEntry() for _ in range(DRI_BTREE_MAX_KEYS)]
        n.next_free = self.free_node_head
        self.free_node_head = nid
        self.free_node_count += 1
        self.reclaimed_nodes += 1

    def _rec_alloc(self) -> int:
        if self.free_rec_head < 0:
            return -1
        rid = self.free_rec_head
        r = self.records[rid]
        self.free_rec_head = r.next_free
        self.free_rec_count -= 1
        r.active = True
        r.lock_mode = DRI_BTLOCK_NONE_VAL
        r.shared_pids = []
        r.lock_owner_pid = 0
        r.next_free = -1
        r.payload_val = 0
        r.aux_tag = 0
        r.keys = [b"\x00" * DRI_BTREE_KEY_LEN for _ in range(DRI_BTREE_MAX_INDEXES)]
        self.active_records += 1
        return rid

    def _rec_free(self, rid: int) -> None:
        r = self.records[rid]
        r.active = False
        r.lock_mode = DRI_BTLOCK_NONE_VAL
        r.shared_pids = []
        r.lock_owner_pid = 0
        r.payload_val = 0
        r.aux_tag = 0
        r.keys = [b"\x00" * DRI_BTREE_KEY_LEN for _ in range(DRI_BTREE_MAX_INDEXES)]
        r.next_free = self.free_rec_head
        self.free_rec_head = rid
        self.free_rec_count += 1
        self.active_records -= 1
        self.reclaimed_records += 1
        self.trace_rows.pop(rid, None)

    def _predict_nodes_for_index(self, idx: int, entry: _PyBtEntry) -> int:
        cur = self.roots[idx]
        if cur < 0:
            return 1
        needed = 0
        et = entry.sort_tuple()
        if self.nodes[cur].num_keys == DRI_BTREE_MAX_KEYS:
            needed += 2
            if et < self.nodes[cur].entries[DRI_BTREE_ORDER - 1].sort_tuple():
                lo, hi = 0, DRI_BTREE_ORDER - 1
            else:
                lo, hi = DRI_BTREE_ORDER, DRI_BTREE_MAX_KEYS
        else:
            lo, hi = 0, self.nodes[cur].num_keys

        while not self.nodes[cur].is_leaf:
            k = lo
            while k < hi and et > self.nodes[cur].entries[k].sort_tuple():
                k += 1
            child = self.nodes[cur].children[k]
            if self.nodes[child].num_keys == DRI_BTREE_MAX_KEYS:
                needed += 1
                if et < self.nodes[child].entries[DRI_BTREE_ORDER - 1].sort_tuple():
                    lo, hi = 0, DRI_BTREE_ORDER - 1
                else:
                    lo, hi = DRI_BTREE_ORDER, DRI_BTREE_MAX_KEYS
                cur = child
            else:
                cur = child
                lo, hi = 0, self.nodes[cur].num_keys
        return needed

    def _count_key_in_node(self, nid: int, key: bytes) -> int:
        if nid < 0:
            return 0
        n = self.nodes[nid]
        cnt = 0
        for i in range(n.num_keys + 1):
            if not n.is_leaf:
                skip = False
                if i < n.num_keys and n.entries[i].key < key:
                    skip = True
                if i > 0 and n.entries[i - 1].key > key:
                    skip = True
                if not skip:
                    cnt += self._count_key_in_node(n.children[i], key)
            if i < n.num_keys:
                ek = n.entries[i].key
                if ek == key:
                    cnt += 1
                elif ek > key:
                    break
        return cnt

    def _split_child(self, parent_id: int, child_pos: int) -> None:
        parent = self.nodes[parent_id]
        y_id = parent.children[child_pos]
        y = self.nodes[y_id]
        z_id = self._node_alloc(y.is_leaf)
        z = self.nodes[z_id]
        t = DRI_BTREE_ORDER

        z.num_keys = t - 1
        for j in range(t - 1):
            e = y.entries[j + t]
            z.entries[j] = _PyBtEntry(e.key, e.rec_id)
        if not y.is_leaf:
            for j in range(t):
                z.children[j] = y.children[j + t]
                y.children[j + t] = -1
        y.num_keys = t - 1

        for j in range(parent.num_keys, child_pos, -1):
            parent.children[j + 1] = parent.children[j]
        parent.children[child_pos + 1] = z_id

        for j in range(parent.num_keys, child_pos, -1):
            e = parent.entries[j - 1]
            parent.entries[j] = _PyBtEntry(e.key, e.rec_id)
        med = y.entries[t - 1]
        parent.entries[child_pos] = _PyBtEntry(med.key, med.rec_id)
        parent.num_keys += 1

    def _insert_nonfull(self, nid: int, entry: _PyBtEntry) -> None:
        cur_id = nid
        et = entry.sort_tuple()
        while True:
            x = self.nodes[cur_id]
            i = x.num_keys - 1
            if x.is_leaf:
                while i >= 0 and et < x.entries[i].sort_tuple():
                    prev = x.entries[i]
                    x.entries[i + 1] = _PyBtEntry(prev.key, prev.rec_id)
                    i -= 1
                x.entries[i + 1] = _PyBtEntry(entry.key, entry.rec_id)
                x.num_keys += 1
                return
            while i >= 0 and et < x.entries[i].sort_tuple():
                i -= 1
            child_pos = i + 1
            if self.nodes[x.children[child_pos]].num_keys == DRI_BTREE_MAX_KEYS:
                self._split_child(cur_id, child_pos)
                if et > x.entries[child_pos].sort_tuple():
                    child_pos += 1
            cur_id = x.children[child_pos]

    def _btree_insert(self, idx: int, entry: _PyBtEntry) -> None:
        r_id = self.roots[idx]
        if r_id < 0:
            nr = self._node_alloc(True)
            self.nodes[nr].entries[0] = _PyBtEntry(entry.key, entry.rec_id)
            self.nodes[nr].num_keys = 1
            self.roots[idx] = nr
            return
        if self.nodes[r_id].num_keys == DRI_BTREE_MAX_KEYS:
            new_root = self._node_alloc(False)
            self.roots[idx] = new_root
            self.nodes[new_root].children[0] = r_id
            self._split_child(new_root, 0)
            self._insert_nonfull(new_root, entry)
        else:
            self._insert_nonfull(r_id, entry)

    def insert(
        self,
        keys: Sequence[str | bytes],
        payload_val: int = 0,
        aux_tag: int = 0,
    ) -> tuple[int, int]:
        if len(keys) != self.num_indexes:
            return DRI_ERR_INVALID, -1
        if self.free_rec_head < 0:
            return DRI_ERR_BTREE_FULL, -1

        norm_keys = [_norm_key(k) for k in keys]
        for idx in range(self.num_indexes):
            lim = self.dup_limits[idx]
            if lim > 0 and self._count_key_in_node(self.roots[idx], norm_keys[idx]) >= lim:
                return DRI_ERR_BTREE_DUP_LIMIT, -1

        cand_rid = self.free_rec_head
        needed = 0
        for idx in range(self.num_indexes):
            needed += self._predict_nodes_for_index(idx, _PyBtEntry(norm_keys[idx], cand_rid))
        if needed > self.free_node_count:
            return DRI_ERR_BTREE_FULL, -1

        rid = self._rec_alloc()
        rec = self.records[rid]
        rec.payload_val = int(payload_val) & 0xFFFFFFFFFFFFFFFF
        rec.aux_tag = int(aux_tag) & 0xFFFFFFFFFFFFFFFF
        for idx in range(self.num_indexes):
            rec.keys[idx] = norm_keys[idx]
            self._btree_insert(idx, _PyBtEntry(norm_keys[idx], rid))
        self.total_inserts += 1
        return DRI_OK, rid

    def _scan_node_asc(
        self,
        nid: int,
        min_key: bytes | None,
        max_key: bytes | None,
        out: list[int],
        max_out: int,
    ) -> None:
        if nid < 0 or len(out) >= max_out:
            return
        n = self.nodes[nid]
        for i in range(n.num_keys + 1):
            if len(out) >= max_out:
                break
            if not n.is_leaf:
                skip = False
                if min_key is not None and i < n.num_keys and n.entries[i].key < min_key:
                    skip = True
                if max_key is not None and i > 0 and n.entries[i - 1].key > max_key:
                    skip = True
                if not skip:
                    self._scan_node_asc(n.children[i], min_key, max_key, out, max_out)
            if i < n.num_keys and len(out) < max_out:
                ek = n.entries[i].key
                ge_min = min_key is None or ek >= min_key
                le_max = max_key is None or ek <= max_key
                if ge_min and le_max:
                    out.append(n.entries[i].rec_id)
                elif max_key is not None and not le_max:
                    break

    def _scan_node_desc(
        self,
        nid: int,
        min_key: bytes | None,
        max_key: bytes | None,
        out: list[int],
        max_out: int,
    ) -> None:
        if nid < 0 or len(out) >= max_out:
            return
        n = self.nodes[nid]
        for i in range(n.num_keys, -1, -1):
            if len(out) >= max_out:
                break
            if not n.is_leaf:
                skip = False
                if min_key is not None and i < n.num_keys and n.entries[i].key < min_key:
                    skip = True
                if max_key is not None and i > 0 and n.entries[i - 1].key > max_key:
                    skip = True
                if not skip:
                    self._scan_node_desc(n.children[i], min_key, max_key, out, max_out)
            if i > 0 and len(out) < max_out:
                ek = n.entries[i - 1].key
                ge_min = min_key is None or ek >= min_key
                le_max = max_key is None or ek <= max_key
                if ge_min and le_max:
                    out.append(n.entries[i - 1].rec_id)
                elif min_key is not None and not ge_min:
                    break

    def range_scan(
        self,
        index_id: int,
        min_key: str | bytes | None = None,
        max_key: str | bytes | None = None,
        *,
        descending: bool = False,
        max_out: int = DRI_BTREE_MAX_RECORDS,
    ) -> tuple[int, list[int]]:
        if index_id < 0 or index_id >= self.num_indexes or max_out < 0:
            return DRI_ERR_INVALID, []
        lo = _norm_key(min_key) if min_key is not None else None
        hi = _norm_key(max_key) if max_key is not None else None
        if lo is not None and hi is not None and lo > hi:
            return DRI_OK, []
        if self.roots[index_id] < 0 or max_out == 0:
            return DRI_OK, []
        out: list[int] = []
        if descending:
            self._scan_node_desc(self.roots[index_id], lo, hi, out, int(max_out))
        else:
            self._scan_node_asc(self.roots[index_id], lo, hi, out, int(max_out))
        return DRI_OK, out

    def search(
        self,
        index_id: int,
        key: str | bytes,
        *,
        max_out: int = DRI_BTREE_MAX_RECORDS,
    ) -> tuple[int, list[int]]:
        if index_id < 0 or index_id >= self.num_indexes or key is None:
            return DRI_ERR_INVALID, []
        rc, out = self.range_scan(index_id, key, key, descending=False, max_out=max_out)
        if rc != DRI_OK:
            return rc, []
        if not out:
            return DRI_ERR_BTREE_NOT_FOUND, []
        return DRI_OK, out

    def lock_record(self, rec_id: int, pid: int, lock_mode: int) -> int:
        if rec_id < 0 or rec_id >= DRI_BTREE_MAX_RECORDS:
            return DRI_ERR_BTREE_NOT_FOUND
        if lock_mode not in (DRI_BTLOCK_SHARED_VAL, DRI_BTLOCK_EXCLUSIVE_VAL):
            return DRI_ERR_INVALID
        r = self.records[rec_id]
        if not r.active:
            return DRI_ERR_BTREE_NOT_FOUND
        pid_u = int(pid) & 0xFFFFFFFF

        if r.lock_mode == DRI_BTLOCK_NONE_VAL:
            if lock_mode == DRI_BTLOCK_SHARED_VAL:
                r.lock_mode = DRI_BTLOCK_SHARED_VAL
                r.shared_pids = [pid_u]
                r.lock_owner_pid = 0
            else:
                r.lock_mode = DRI_BTLOCK_EXCLUSIVE_VAL
                r.lock_owner_pid = pid_u
                r.shared_pids = []
            return DRI_OK

        if r.lock_mode == DRI_BTLOCK_SHARED_VAL:
            if lock_mode == DRI_BTLOCK_SHARED_VAL:
                if pid_u in r.shared_pids:
                    return DRI_OK
                if len(r.shared_pids) < DRI_AM_MAX_SHARED_PIDS:
                    r.shared_pids.append(pid_u)
                    return DRI_OK
                self.lock_conflicts += 1
                return DRI_ERR_BTREE_LOCKED
            if len(r.shared_pids) == 1 and r.shared_pids[0] == pid_u:
                r.lock_mode = DRI_BTLOCK_EXCLUSIVE_VAL
                r.lock_owner_pid = pid_u
                r.shared_pids = []
                return DRI_OK
            self.lock_conflicts += 1
            return DRI_ERR_BTREE_LOCKED

        if r.lock_owner_pid == pid_u:
            return DRI_OK
        self.lock_conflicts += 1
        return DRI_ERR_BTREE_LOCKED

    def unlock_record(self, rec_id: int, pid: int) -> int:
        if rec_id < 0 or rec_id >= DRI_BTREE_MAX_RECORDS:
            return DRI_ERR_BTREE_NOT_FOUND
        r = self.records[rec_id]
        if not r.active:
            return DRI_ERR_BTREE_NOT_FOUND
        pid_u = int(pid) & 0xFFFFFFFF

        if r.lock_mode == DRI_BTLOCK_NONE_VAL:
            return DRI_OK
        if r.lock_mode == DRI_BTLOCK_EXCLUSIVE_VAL:
            if r.lock_owner_pid != pid_u:
                self.lock_conflicts += 1
                return DRI_ERR_BTREE_LOCKED
            r.lock_mode = DRI_BTLOCK_NONE_VAL
            r.lock_owner_pid = 0
            return DRI_OK
        if pid_u in r.shared_pids:
            r.shared_pids.remove(pid_u)
            if not r.shared_pids:
                r.lock_mode = DRI_BTLOCK_NONE_VAL
            return DRI_OK
        self.lock_conflicts += 1
        return DRI_ERR_BTREE_LOCKED

    def _get_predecessor(self, nid: int) -> _PyBtEntry:
        cur = self.nodes[nid]
        while not cur.is_leaf:
            cur = self.nodes[cur.children[cur.num_keys]]
        e = cur.entries[cur.num_keys - 1]
        return _PyBtEntry(e.key, e.rec_id)

    def _get_successor(self, nid: int) -> _PyBtEntry:
        cur = self.nodes[nid]
        while not cur.is_leaf:
            cur = self.nodes[cur.children[0]]
        e = cur.entries[0]
        return _PyBtEntry(e.key, e.rec_id)

    def _merge_children(self, parent_id: int, idx: int) -> None:
        parent = self.nodes[parent_id]
        left_id = parent.children[idx]
        right_id = parent.children[idx + 1]
        left = self.nodes[left_id]
        right = self.nodes[right_id]
        base = left.num_keys

        pe = parent.entries[idx]
        left.entries[base] = _PyBtEntry(pe.key, pe.rec_id)
        for j in range(right.num_keys):
            re_ = right.entries[j]
            left.entries[base + 1 + j] = _PyBtEntry(re_.key, re_.rec_id)
        if not left.is_leaf:
            for j in range(right.num_keys + 1):
                left.children[base + 1 + j] = right.children[j]
        left.num_keys = base + 1 + right.num_keys

        for j in range(idx, parent.num_keys - 1):
            nxt = parent.entries[j + 1]
            parent.entries[j] = _PyBtEntry(nxt.key, nxt.rec_id)
        for j in range(idx + 1, parent.num_keys):
            parent.children[j] = parent.children[j + 1]
        parent.children[parent.num_keys] = -1
        parent.num_keys -= 1

        self._node_free(right_id)

    def _borrow_from_prev(self, parent_id: int, idx: int) -> None:
        parent = self.nodes[parent_id]
        child = self.nodes[parent.children[idx]]
        sib = self.nodes[parent.children[idx - 1]]

        for j in range(child.num_keys - 1, -1, -1):
            e = child.entries[j]
            child.entries[j + 1] = _PyBtEntry(e.key, e.rec_id)
        if not child.is_leaf:
            for j in range(child.num_keys, -1, -1):
                child.children[j + 1] = child.children[j]
            child.children[0] = sib.children[sib.num_keys]
            sib.children[sib.num_keys] = -1
        pe = parent.entries[idx - 1]
        child.entries[0] = _PyBtEntry(pe.key, pe.rec_id)
        se = sib.entries[sib.num_keys - 1]
        parent.entries[idx - 1] = _PyBtEntry(se.key, se.rec_id)
        child.num_keys += 1
        sib.num_keys -= 1

    def _borrow_from_next(self, parent_id: int, idx: int) -> None:
        parent = self.nodes[parent_id]
        child = self.nodes[parent.children[idx]]
        sib = self.nodes[parent.children[idx + 1]]

        pe = parent.entries[idx]
        child.entries[child.num_keys] = _PyBtEntry(pe.key, pe.rec_id)
        if not child.is_leaf:
            child.children[child.num_keys + 1] = sib.children[0]
        se = sib.entries[0]
        parent.entries[idx] = _PyBtEntry(se.key, se.rec_id)

        for j in range(1, sib.num_keys):
            e = sib.entries[j]
            sib.entries[j - 1] = _PyBtEntry(e.key, e.rec_id)
        if not sib.is_leaf:
            for j in range(1, sib.num_keys + 1):
                sib.children[j - 1] = sib.children[j]
            sib.children[sib.num_keys] = -1
        child.num_keys += 1
        sib.num_keys -= 1

    def _delete_from_node(self, nid: int, target: _PyBtEntry) -> None:
        x = self.nodes[nid]
        t = DRI_BTREE_ORDER
        tt = target.sort_tuple()
        i = 0
        while i < x.num_keys and tt > x.entries[i].sort_tuple():
            i += 1

        if i < x.num_keys and tt == x.entries[i].sort_tuple():
            if x.is_leaf:
                for j in range(i, x.num_keys - 1):
                    nxt = x.entries[j + 1]
                    x.entries[j] = _PyBtEntry(nxt.key, nxt.rec_id)
                x.num_keys -= 1
                return
            if self.nodes[x.children[i]].num_keys >= t:
                pred = self._get_predecessor(x.children[i])
                x.entries[i] = _PyBtEntry(pred.key, pred.rec_id)
                self._delete_from_node(x.children[i], pred)
            elif self.nodes[x.children[i + 1]].num_keys >= t:
                succ = self._get_successor(x.children[i + 1])
                x.entries[i] = _PyBtEntry(succ.key, succ.rec_id)
                self._delete_from_node(x.children[i + 1], succ)
            else:
                merged_id = x.children[i]
                self._merge_children(nid, i)
                self._delete_from_node(merged_id, target)
            return

        if x.is_leaf:
            return

        descend_pos = i
        child_id = x.children[descend_pos]
        if self.nodes[child_id].num_keys == t - 1:
            if descend_pos > 0 and self.nodes[x.children[descend_pos - 1]].num_keys >= t:
                self._borrow_from_prev(nid, descend_pos)
            elif descend_pos < x.num_keys and self.nodes[x.children[descend_pos + 1]].num_keys >= t:
                self._borrow_from_next(nid, descend_pos)
            else:
                if descend_pos < x.num_keys:
                    self._merge_children(nid, descend_pos)
                else:
                    descend_pos -= 1
                    self._merge_children(nid, descend_pos)
        self._delete_from_node(x.children[descend_pos], target)

    def _btree_delete(self, idx: int, target: _PyBtEntry) -> None:
        root_id = self.roots[idx]
        if root_id < 0:
            return
        self._delete_from_node(root_id, target)
        if self.nodes[root_id].num_keys == 0:
            if self.nodes[root_id].is_leaf:
                self.roots[idx] = -1
                self._node_free(root_id)
            else:
                new_root = self.nodes[root_id].children[0]
                self.roots[idx] = new_root
                self._node_free(root_id)

    def delete(self, rec_id: int, caller_pid: int = 0) -> int:
        if rec_id < 0 or rec_id >= DRI_BTREE_MAX_RECORDS:
            return DRI_ERR_BTREE_NOT_FOUND
        r = self.records[rec_id]
        if not r.active:
            return DRI_ERR_BTREE_NOT_FOUND
        pid_u = int(caller_pid) & 0xFFFFFFFF

        if r.lock_mode == DRI_BTLOCK_EXCLUSIVE_VAL and r.lock_owner_pid != pid_u:
            self.lock_conflicts += 1
            return DRI_ERR_BTREE_LOCKED
        if r.lock_mode == DRI_BTLOCK_SHARED_VAL:
            if len(r.shared_pids) > 1 or (len(r.shared_pids) == 1 and r.shared_pids[0] != pid_u):
                self.lock_conflicts += 1
                return DRI_ERR_BTREE_LOCKED

        saved_keys = list(r.keys[: self.num_indexes])
        for idx in range(self.num_indexes):
            self._btree_delete(idx, _PyBtEntry(saved_keys[idx], rec_id))
        self._rec_free(rec_id)
        self.total_deletes += 1
        return DRI_OK

    def get_record(self, rec_id: int) -> dict[str, Any] | None:
        if rec_id < 0 or rec_id >= DRI_BTREE_MAX_RECORDS:
            return None
        r = self.records[rec_id]
        if not r.active:
            return None
        return {
            "rec_id": rec_id,
            "payload_val": r.payload_val,
            "aux_tag": r.aux_tag,
            "lock_mode": r.lock_mode,
            "lock_owner_pid": r.lock_owner_pid,
            "shared_pids": list(r.shared_pids),
            "keys": [_key_to_str(r.keys[i]) for i in range(self.num_indexes)],
            "trace_row": self.trace_rows.get(rec_id),
        }

    def verify_invariants(self) -> int:
        visited_nodes: set[int] = set()
        seen_free_nodes: set[int] = set()
        cur = self.free_node_head
        while cur >= 0:
            if cur >= DRI_BTREE_MAX_NODES or cur in seen_free_nodes or self.nodes[cur].active:
                return DRI_ERR_INVALID
            seen_free_nodes.add(cur)
            cur = self.nodes[cur].next_free
        if len(seen_free_nodes) != self.free_node_count:
            return DRI_ERR_INVALID

        seen_free_recs: set[int] = set()
        cur = self.free_rec_head
        while cur >= 0:
            if cur >= DRI_BTREE_MAX_RECORDS or cur in seen_free_recs or self.records[cur].active:
                return DRI_ERR_INVALID
            seen_free_recs.add(cur)
            cur = self.records[cur].next_free
        if len(seen_free_recs) != self.free_rec_count:
            return DRI_ERR_INVALID
        active_recs = sum(1 for r in self.records if r.active)
        if active_recs != self.active_records or active_recs + len(seen_free_recs) != DRI_BTREE_MAX_RECORDS:
            return DRI_ERR_INVALID

        for idx in range(self.num_indexes):
            expected_depth: list[int] = [-1]
            entries_seen: list[int] = [0]

            def _walk(nid: int, is_root: bool, depth: int, lo: tuple[bytes, int] | None, hi: tuple[bytes, int] | None) -> bool:
                if nid < 0 or nid >= DRI_BTREE_MAX_NODES or nid in visited_nodes:
                    return False
                n = self.nodes[nid]
                if not n.active or n.num_keys > DRI_BTREE_MAX_KEYS:
                    return False
                if is_root and n.num_keys < 1:
                    return False
                if not is_root and n.num_keys < DRI_BTREE_ORDER - 1:
                    return False
                visited_nodes.add(nid)
                for i in range(n.num_keys):
                    e = n.entries[i]
                    if e.rec_id < 0 or e.rec_id >= DRI_BTREE_MAX_RECORDS:
                        return False
                    r = self.records[e.rec_id]
                    if not r.active or r.keys[idx] != e.key:
                        return False
                    et = e.sort_tuple()
                    if lo is not None and et <= lo:
                        return False
                    if hi is not None and et >= hi:
                        return False
                    if i > 0 and n.entries[i - 1].sort_tuple() >= et:
                        return False
                    entries_seen[0] += 1
                if n.is_leaf:
                    if expected_depth[0] < 0:
                        expected_depth[0] = depth
                    elif expected_depth[0] != depth:
                        return False
                    return True
                for i in range(n.num_keys + 1):
                    c_lo = lo if i == 0 else n.entries[i - 1].sort_tuple()
                    c_hi = hi if i == n.num_keys else n.entries[i].sort_tuple()
                    if not _walk(n.children[i], False, depth + 1, c_lo, c_hi):
                        return False
                return True

            if self.roots[idx] >= 0:
                if not _walk(self.roots[idx], True, 0, None, None):
                    return DRI_ERR_INVALID
            if entries_seen[0] != self.active_records:
                return DRI_ERR_INVALID

        if len(visited_nodes) + self.free_node_count != DRI_BTREE_MAX_NODES:
            return DRI_ERR_INVALID
        return DRI_OK

    def _tree_height(self, root_id: int) -> int:
        h = 0
        cur = root_id
        while cur >= 0:
            h += 1
            if self.nodes[cur].is_leaf:
                break
            cur = self.nodes[cur].children[0]
        return h

    def stats(self) -> dict[str, Any]:
        return {
            "contract": ACCESS_MANAGER_CONTRACT,
            "num_indexes": self.num_indexes,
            "active_records": self.active_records,
            "free_records": self.free_rec_count,
            "used_nodes": DRI_BTREE_MAX_NODES - self.free_node_count,
            "free_nodes": self.free_node_count,
            "reclaimed_records": self.reclaimed_records,
            "reclaimed_nodes": self.reclaimed_nodes,
            "total_inserts": self.total_inserts,
            "total_deletes": self.total_deletes,
            "lock_conflicts": self.lock_conflicts,
            "heights": [self._tree_height(self.roots[i]) for i in range(self.num_indexes)],
            "constitutional": constitutional_metadata(),
        }


def index_gem_traces(
    store: AccessManagerStore,
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Index GEM session trace rows across up to 4 ordered B-Tree keys.

    Key layout:
      - Index 0: `phase` (e.g., HALBWACHS_STEP, PROPRIOCEPTION_FRAME, ROUTER_DECISION)
      - Index 1: `model` / `stream` / `session_id`
      - Index 2: sortable geometry key `a{A_tau:03d}_p{round(Phi_4*1000):04d}`
      - Index 3: zero-padded sequence `seq` (`000000000042`)
    """
    rec_ids: list[int] = []
    skipped_full = 0
    for idx, row in enumerate(rows):
        metrics = row.get("metrics") if isinstance(row.get("metrics"), Mapping) else {}
        phase = str(row.get("phase") or "UNKNOWN")[: DRI_BTREE_KEY_LEN - 1]
        model = str(row.get("model") or row.get("stream") or row.get("session_id") or "default")[
            : DRI_BTREE_KEY_LEN - 1
        ]
        raw_a_tau = row.get("a_tau", metrics.get("a_tau", 0))
        raw_phi4 = row.get("phi4", row.get("phi_4", metrics.get("phi4", metrics.get("phi_4", 0.0))))
        try:
            a_tau_int = max(0, min(999, int(raw_a_tau or 0)))
        except (TypeError, ValueError):
            a_tau_int = 0
        try:
            phi4_f = float(raw_phi4 or 0.0)
        except (TypeError, ValueError):
            phi4_f = 0.0
        phi4_milli = max(0, min(9999, int(round(phi4_f * 1000.0))))
        geom_key = f"a{a_tau_int:03d}_p{phi4_milli:04d}"
        try:
            seq_num = max(0, int(row.get("seq", idx)))
        except (TypeError, ValueError):
            seq_num = idx
        seq_key = f"{seq_num:012d}"

        all_keys = [phase, model, geom_key, seq_key][: store.num_indexes]
        rc, rid = store.insert(
            all_keys,
            payload_val=seq_num,
            aux_tag=max(0, int(round(phi4_f * 1_000_000.0))),
        )
        if rc == DRI_OK:
            store.trace_rows[rid] = dict(row)
            rec_ids.append(rid)
        else:
            skipped_full += 1

    return {
        "contract": ACCESS_MANAGER_CONTRACT,
        "indexed": len(rec_ids),
        "skipped_full": skipped_full,
        "rec_ids": rec_ids,
        "invariants_ok": store.verify_invariants() == DRI_OK,
        "stats": store.stats(),
        "constitutional": constitutional_metadata(),
    }


def _find_native_c99_dir() -> pathlib.Path:
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    local_dir = repo_root / "native" / "c99"
    if (local_dir / "dri_access_btree.c").is_file():
        return local_dir
    raise FileNotFoundError("dri_access_btree.c not found in native/c99")


class _CStats(ctypes.Structure):
    _fields_ = [
        ("num_indexes", ctypes.c_uint32),
        ("active_records", ctypes.c_uint32),
        ("free_records", ctypes.c_uint32),
        ("used_nodes", ctypes.c_uint32),
        ("free_nodes", ctypes.c_uint32),
        ("reclaimed_records", ctypes.c_uint32),
        ("reclaimed_nodes", ctypes.c_uint32),
        ("total_inserts", ctypes.c_uint32),
        ("total_deletes", ctypes.c_uint32),
        ("lock_conflicts", ctypes.c_uint32),
        ("heights", ctypes.c_uint32 * DRI_BTREE_MAX_INDEXES),
    ]


def verify_access_btree_c99_lockstep(*, ops: int = 1000, seed: int = 20261227) -> dict[str, Any]:
    """Compile C99 `dri_access_btree.c` and run randomized lockstep against `AccessManagerStore`."""
    c99_dir = _find_native_c99_dir()
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return {"ok": False, "error": "C compiler not found", "divergences": 1}

    with tempfile.TemporaryDirectory(prefix="gem_access_btree_lockstep_") as td:
        so_path = pathlib.Path(td) / "libdri_access_btree.so"
        wrapper_c = pathlib.Path(td) / "btree_wrap.c"
        wrapper_c.write_text(
            '#include "dri_access_btree.h"\n'
            "size_t wrap_sizeof_store(void) { return sizeof(dri_am_store_t); }\n",
            encoding="utf-8",
        )
        cmd = [
            cc,
            "-O2",
            "-std=c99",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-fPIC",
            "-shared",
            f"-I{c99_dir}",
            str(wrapper_c),
            str(c99_dir / "dri_access_btree.c"),
            "-o",
            str(so_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(str(so_path))

        lib.wrap_sizeof_store.restype = ctypes.c_size_t
        store_sz = int(lib.wrap_sizeof_store())
        c_buf = ctypes.create_string_buffer(store_sz)
        c_ptr = ctypes.cast(c_buf, ctypes.c_void_p)

        lib.dri_am_init.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.dri_am_init.restype = ctypes.c_int32
        lib.dri_am_set_dup_limit.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint16]
        lib.dri_am_set_dup_limit.restype = ctypes.c_int32
        lib.dri_am_insert.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_char_p),
            ctypes.c_uint32,
            ctypes.c_uint64,
            ctypes.c_uint64,
            ctypes.POINTER(ctypes.c_uint16),
        ]
        lib.dri_am_insert.restype = ctypes.c_int32
        lib.dri_am_search.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_am_search.restype = ctypes.c_int32
        lib.dri_am_range_scan.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_char_p,
            ctypes.c_char_p,
            ctypes.c_uint8,
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.dri_am_range_scan.restype = ctypes.c_int32
        lib.dri_am_lock_record.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint8]
        lib.dri_am_lock_record.restype = ctypes.c_int32
        lib.dri_am_unlock_record.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint32]
        lib.dri_am_unlock_record.restype = ctypes.c_int32
        lib.dri_am_delete.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint32]
        lib.dri_am_delete.restype = ctypes.c_int32
        lib.dri_am_verify_invariants.argtypes = [ctypes.c_void_p]
        lib.dri_am_verify_invariants.restype = ctypes.c_int32
        lib.dri_am_stats.argtypes = [ctypes.c_void_p, ctypes.POINTER(_CStats)]
        lib.dri_am_stats.restype = ctypes.c_int32

        num_indexes = 3
        assert int(lib.dri_am_init(c_ptr, num_indexes)) == DRI_OK
        py = AccessManagerStore(num_indexes=num_indexes)
        rng = random.Random(seed)
        divergences = 0
        key_pool = [f"k_{i:02d}" for i in range(24)]
        out_arr = (ctypes.c_uint16 * DRI_BTREE_MAX_RECORDS)()

        for step in range(ops):
            # Bias slightly toward inserts early so trees grow multi-level, then mix deletes/scans/locks
            active_ids = [i for i, r in enumerate(py.records) if r.active]
            roll = rng.randrange(100)
            if roll < 34 or (len(active_ids) < 6 and roll < 70):
                # INSERT
                ks = [
                    rng.choice(key_pool),
                    f"m_{rng.randrange(18):02d}",
                    f"t_{rng.randrange(50):03d}",
                ]
                c_keys = (ctypes.c_char_p * num_indexes)(*[k.encode("utf-8") for k in ks])
                c_rid = ctypes.c_uint16(0)
                c_rc = int(lib.dri_am_insert(c_ptr, c_keys, num_indexes, step, step * 7, ctypes.byref(c_rid)))
                py_rc, py_rid = py.insert(ks, payload_val=step, aux_tag=step * 7)
                if c_rc != py_rc or (c_rc == DRI_OK and c_rid.value != py_rid):
                    divergences += 1
            elif roll < 50:
                # SEARCH
                idx = rng.randrange(num_indexes)
                k = rng.choice(key_pool) if idx == 0 else (f"m_{rng.randrange(18):02d}" if idx == 1 else f"t_{rng.randrange(50):03d}")
                c_cnt = ctypes.c_uint32(0)
                c_rc = int(lib.dri_am_search(c_ptr, idx, k.encode("utf-8"), out_arr, DRI_BTREE_MAX_RECORDS, ctypes.byref(c_cnt)))
                py_rc, py_ids = py.search(idx, k)
                c_ids = [out_arr[i] for i in range(c_cnt.value)]
                if c_rc != py_rc or c_ids != py_ids:
                    divergences += 1
            elif roll < 66:
                # RANGE SCAN (asc or desc)
                idx = rng.randrange(num_indexes)
                desc = rng.choice([0, 1])
                lo = rng.choice(key_pool) if (idx == 0 and rng.random() < 0.7) else None
                hi = rng.choice(key_pool) if (idx == 0 and rng.random() < 0.7) else None
                if lo and hi and lo > hi and rng.random() < 0.8:
                    lo, hi = hi, lo
                c_cnt = ctypes.c_uint32(0)
                c_rc = int(
                    lib.dri_am_range_scan(
                        c_ptr,
                        idx,
                        lo.encode("utf-8") if lo is not None else None,
                        hi.encode("utf-8") if hi is not None else None,
                        desc,
                        out_arr,
                        DRI_BTREE_MAX_RECORDS,
                        ctypes.byref(c_cnt),
                    )
                )
                py_rc, py_ids = py.range_scan(idx, lo, hi, descending=bool(desc))
                c_ids = [out_arr[i] for i in range(c_cnt.value)]
                if c_rc != py_rc or c_ids != py_ids:
                    divergences += 1
            elif roll < 77:
                # LOCK
                rid = rng.choice(active_ids) if active_ids else rng.randrange(10)
                pid = rng.randrange(1, 5)
                mode = rng.choice([DRI_BTLOCK_SHARED_VAL, DRI_BTLOCK_EXCLUSIVE_VAL])
                c_rc = int(lib.dri_am_lock_record(c_ptr, rid, pid, mode))
                py_rc = py.lock_record(rid, pid, mode)
                if c_rc != py_rc:
                    divergences += 1
            elif roll < 86:
                # UNLOCK
                rid = rng.choice(active_ids) if active_ids else rng.randrange(10)
                pid = rng.randrange(1, 5)
                c_rc = int(lib.dri_am_unlock_record(c_ptr, rid, pid))
                py_rc = py.unlock_record(rid, pid)
                if c_rc != py_rc:
                    divergences += 1
            else:
                # DELETE
                rid = rng.choice(active_ids) if active_ids else rng.randrange(10)
                pid = rng.randrange(1, 5)
                c_rc = int(lib.dri_am_delete(c_ptr, rid, pid))
                py_rc = py.delete(rid, pid)
                if c_rc != py_rc:
                    divergences += 1

            # Verify full B-Tree structural invariants & exact stats parity on EVERY step
            if int(lib.dri_am_verify_invariants(c_ptr)) != DRI_OK or py.verify_invariants() != DRI_OK:
                divergences += 1

            c_st = _CStats()
            lib.dri_am_stats(c_ptr, ctypes.byref(c_st))
            py_st = py.stats()
            if (
                c_st.active_records != py_st["active_records"]
                or c_st.free_records != py_st["free_records"]
                or c_st.used_nodes != py_st["used_nodes"]
                or c_st.free_nodes != py_st["free_nodes"]
                or c_st.reclaimed_records != py_st["reclaimed_records"]
                or c_st.reclaimed_nodes != py_st["reclaimed_nodes"]
                or c_st.lock_conflicts != py_st["lock_conflicts"]
                or [c_st.heights[i] for i in range(num_indexes)] != py_st["heights"]
            ):
                divergences += 1

        final_stats = py.stats()
        return {
            "contract": ACCESS_MANAGER_CONTRACT,
            "ok": divergences == 0,
            "ops_tested": ops,
            "seed": seed,
            "divergences": divergences,
            "c99_store_bytes": store_sz,
            "stats": final_stats,
            "constitutional": constitutional_metadata(),
        }
