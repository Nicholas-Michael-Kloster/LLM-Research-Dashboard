"""Seeded 10,000-op differential fuzz tests for Pillar 11 B+ tree & multiuser lock invariants."""
from __future__ import annotations

import bisect
import random
from pathlib import Path

from caustic.access_manager import (
    AccessManager,
    AddKeyResult,
    DLockCode,
    DelKeyResult,
    KeyBuffer,
    KeyType,
    LogicalLockManager,
    LokCod,
    UpdPtrResult,
    encode_signed_int_key,
)


def test_btree_10000_op_differential_fuzz_alphanumeric_and_rotations(tmp_path: Path) -> None:
    """Fuzz 10,000 randomized insert/delete/update/search ops against a sorted Python oracle.

    Uses tight NNSEC=1, KEYLEN=10 (MAXKV=8, MINKV=4) so local sibling rotations, leaf splits,
    internal splits, sibling borrows, and multi-level merges fire thousands of times.
    """
    rng = random.Random(20261227)
    oracle: dict[bytes, int] = {}
    sorted_keys: list[bytes] = []
    keylen = 10

    def _norm(s: str) -> bytes:
        return s.encode("ascii").ljust(keylen, b" ")[:keylen]

    with AccessManager(tmp_path / "fuzz_alpha", hardened=True, wal_enabled=False) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(6, 1, 1, 1) == 0  # 128-byte nodes => MAXKV=8!
        kno = am.OPNIDX(0, "FUZZ.IDX", keylen, KeyType.ALPHANUMERIC, 0)
        idx_h = am.get_index_handle(kno)
        assert idx_h is not None and idx_h.maxkv == 8
        kb = KeyBuffer(keylen)
        next_drn = 1

        for step in range(10000):
            op = rng.choices(
                ["add", "del", "upd", "get", "ser", "aft", "bef", "frs_las"],
                weights=[36, 26, 8, 8, 6, 6, 6, 4],
                k=1,
            )[0]

            if op == "add":
                raw = f"K{rng.randint(0, 650):05d}"
                nk = _norm(raw)
                drn = next_drn
                next_drn += 1
                rc = am.ADDKEY(kno, 0, 0, raw, drn)
                if nk in oracle:
                    assert rc == int(AddKeyResult.DUPLICATE_EXISTS)
                else:
                    assert rc == int(AddKeyResult.OK)
                    oracle[nk] = drn
                    bisect.insort(sorted_keys, nk)

            elif op == "del":
                if sorted_keys and rng.random() < 0.8:
                    nk = rng.choice(sorted_keys)
                    drn = oracle[nk]
                    if rng.random() < 0.15:
                        # Wrong DRN => return 2, do not delete
                        assert am.DELKEY(kno, 0, 0, nk, drn + 999999) == int(DelKeyResult.DRN_MISMATCH)
                    else:
                        assert am.DELKEY(kno, 0, 0, nk, drn) == int(DelKeyResult.OK)
                        del oracle[nk]
                        pos = bisect.bisect_left(sorted_keys, nk)
                        sorted_keys.pop(pos)
                else:
                    nk = _norm(f"MISS{rng.randint(0, 999):04d}")
                    expected = int(DelKeyResult.OK) if nk in oracle else int(DelKeyResult.NOT_FOUND)
                    drn_arg = oracle.get(nk, 1)
                    assert am.DELKEY(kno, 0, 0, nk, drn_arg) == expected
                    if nk in oracle:
                        del oracle[nk]
                        sorted_keys.pop(bisect.bisect_left(sorted_keys, nk))

            elif op == "upd" and sorted_keys:
                nk = rng.choice(sorted_keys)
                new_drn = next_drn
                next_drn += 1
                assert am.UPDPTR(kno, 0, 0, nk, new_drn) == int(UpdPtrResult.OK)
                oracle[nk] = new_drn

            elif op == "get":
                nk = rng.choice(sorted_keys) if (sorted_keys and rng.random() < 0.7) else _norm(f"K{rng.randint(0, 700):05d}")
                lo = am.GETKEY(kno, 0, 0, nk)
                got = am.drn32(lo)
                assert got == oracle.get(nk, 0)

            elif op == "ser":
                nk = _norm(f"K{rng.randint(0, 700):05d}")
                lo = am.SERKEY(kno, 0, 0, nk, kb)
                got = am.drn32(lo)
                pos = bisect.bisect_left(sorted_keys, nk)
                if pos < len(sorted_keys):
                    ek = sorted_keys[pos]
                    assert got == oracle[ek] and kb.as_bytes(keylen) == ek
                else:
                    assert got == 0 and kb.as_bytes(keylen) == b" " * keylen

            elif op == "aft":
                nk = _norm(f"K{rng.randint(0, 700):05d}")
                lo = am.AFTKEY(kno, 0, 0, nk, kb)
                got = am.drn32(lo)
                pos = bisect.bisect_right(sorted_keys, nk)
                if pos < len(sorted_keys):
                    ek = sorted_keys[pos]
                    assert got == oracle[ek] and kb.as_bytes(keylen) == ek
                else:
                    assert got == 0 and kb.as_bytes(keylen) == b" " * keylen

            elif op == "bef":
                nk = _norm(f"K{rng.randint(0, 700):05d}")
                lo = am.BEFKEY(kno, 0, 0, nk, kb)
                got = am.drn32(lo)
                pos = bisect.bisect_left(sorted_keys, nk) - 1
                if pos >= 0:
                    ek = sorted_keys[pos]
                    assert got == oracle[ek] and kb.as_bytes(keylen) == ek
                else:
                    assert got == 0 and kb.as_bytes(keylen) == b" " * keylen

            elif op == "frs_las":
                lo_f = am.FRSKEY(kno, 0, 0, kb)
                if sorted_keys:
                    assert am.drn32(lo_f) == oracle[sorted_keys[0]] and kb.as_bytes(keylen) == sorted_keys[0]
                    lo_l = am.LASKEY(kno, 0, 0, kb)
                    assert am.drn32(lo_l) == oracle[sorted_keys[-1]] and kb.as_bytes(keylen) == sorted_keys[-1]
                else:
                    assert am.drn32(lo_f) == 0

            # Periodically verify full B+ tree structural invariants
            if step % 250 == 0:
                inv = idx_h.verify_invariants()
                assert inv["ok"], f"Invariant failure at step {step}: {inv['violations']}"
                assert am.drn32(am.NOKEYS(kno)) == len(oracle)

        # Final save, reopen, full forward+reverse leaf scan parity, and structural audit
        final_inv = idx_h.verify_invariants()
        assert final_inv["ok"]
        assert final_inv["rotations"] > 0
        assert final_inv["splits"] > 0
        assert final_inv["merges"] > 0
        assert am.CLSIDX(kno) == 0

    with AccessManager(tmp_path / "fuzz_alpha", hardened=True, wal_enabled=False) as am2:
        am2.INTUSR(0, 1, 0)
        assert am2.SETUP(6, 1, 1, 1) == 0
        kno2 = am2.OPNIDX(0, "FUZZ.IDX", keylen, KeyType.ALPHANUMERIC, 0)
        kb = KeyBuffer(keylen)
        scanned: list[tuple[bytes, int]] = []
        lo = am2.FRSKEY(kno2, 0, 0, kb)
        while am2.drn32(lo) != 0:
            scanned.append((kb.as_bytes(keylen), am2.drn32(lo)))
            lo = am2.NXTKEY(kno2, 0, 0, kb)
        assert scanned == [(k, oracle[k]) for k in sorted_keys]


def test_signed_numeric_btree_2000_op_fuzz(tmp_path: Path) -> None:
    rng = random.Random(198303)
    oracle: dict[int, int] = {}
    with AccessManager(tmp_path / "fuzz_sig", hardened=True, wal_enabled=False) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(4, 1, 1, 1) == 0
        kno = am.OPNIDX(0, "NUM.IDX", 4, KeyType.SIGNED_INT, 0)
        for step in range(2000):
            v = rng.randint(-500, 500)
            enc = encode_signed_int_key(v, 4)
            if rng.random() < 0.65:
                rc = am.ADDKEY(kno, 0, 0, enc, step + 1)
                if v in oracle:
                    assert rc == int(AddKeyResult.DUPLICATE_EXISTS)
                else:
                    assert rc == int(AddKeyResult.OK)
                    oracle[v] = step + 1
            else:
                if v in oracle:
                    assert am.DELKEY(kno, 0, 0, enc, oracle[v]) == int(DelKeyResult.OK)
                    del oracle[v]
                else:
                    assert am.DELKEY(kno, 0, 0, enc, 1) == int(DelKeyResult.NOT_FOUND)
        idx_h = am.get_index_handle(kno)
        assert idx_h is not None and idx_h.verify_invariants()["ok"]
        assert am.drn32(am.NOKEYS(kno)) == len(oracle)


def test_lock_matrix_5000_op_fuzz_zero_mutual_exclusion_violations() -> None:
    rng = random.Random(1983)
    lm = LogicalLockManager()
    for _ in range(5000):
        uid = rng.randint(0, 7)
        fid = rng.randint(0, 3)
        rec = rng.randint(5, 25)
        action = rng.choices(["set", "free", "retrec", "reset"], weights=[55, 30, 10, 5], k=1)[0]
        if action == "set":
            dl = rng.choice([0, 1, 2, 3, 4])
            lm.set_lock(uid, fid, dl, rec if dl in (1, 2) else 0)
        elif action == "free":
            dl = rng.choice([0, 1, 2, 3, 4, 5, 6, 7])
            lm.free_lock(uid, fid, dl, rec if dl in (1, 2, 5) else 0)
        elif action == "retrec":
            if lm.set_lock(uid, fid, DLockCode.EXCL_REC, rec) == LokCod.OK:
                lm.release_record_if_held(uid, fid, rec)
        else:
            lm.release_all_for_user(uid)
        assert lm.verify_invariants()["ok"]


def test_multi_index_shared_lru_3buf_eviction_zero_lost_writes(tmp_path: Path) -> None:
    """Stress 3 simultaneous index files sharing the minimum NBUFS=3 LRU buffer pool."""
    with AccessManager(tmp_path / "shared_lru3", hardened=True, wal_enabled=True) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(3, 3, 1, 1) == 0  # Minimum 3 buffers shared across 3 indexes!
        k0 = am.OPNIDX(0, "IDX0.IDX", 4, KeyType.SIGNED_INT, 0)
        k1 = am.OPNIDX(1, "IDX1.IDX", 10, KeyType.ALPHANUMERIC, 1)
        k2 = am.OPNIDX(2, "IDX2.IDX", 8, KeyType.ALPHANUMERIC, 0)

        for i in range(1, 351):
            assert am.ADDKEY(k0, 0, 0, encode_signed_int_key(i, 4), i) == 1
            assert am.ADDKEY(k1, 0, 0, f"GRP{i % 7:02d}", i) == 1
            assert am.ADDKEY(k2, 0, 0, f"U{i:07d}", i) == 1

        for kid in (k0, k1, k2):
            ih = am.get_index_handle(kid)
            assert ih is not None
            inv = ih.verify_invariants()
            assert inv["ok"], f"Index {kid} failed shared-LRU invariant: {inv}"
            assert inv["num_keys"] == 350

        assert am.telemetry()["buffer_pool"]["evictions"] > 100
        am.CLSIDX(k0)
        am.CLSIDX(k1)
        am.CLSIDX(k2)

    # Reopen cold and verify every single key survived shared-LRU eviction & WAL flush
    with AccessManager(tmp_path / "shared_lru3", hardened=True, wal_enabled=True) as am2:
        am2.INTUSR(0, 1, 0)
        assert am2.SETUP(3, 3, 1, 1) == 0
        k0 = am2.OPNIDX(0, "IDX0.IDX", 4, KeyType.SIGNED_INT, 0)
        k1 = am2.OPNIDX(1, "IDX1.IDX", 10, KeyType.ALPHANUMERIC, 1)
        k2 = am2.OPNIDX(2, "IDX2.IDX", 8, KeyType.ALPHANUMERIC, 0)
        for i in range(1, 351):
            assert am2.GETKEY(k0, 0, 0, encode_signed_int_key(i, 4)) == i
            assert am2.GETKEY(k2, 0, 0, f"U{i:07d}") == i
        for kid in (k0, k1, k2):
            assert am2.get_index_handle(kid).verify_invariants()["ok"]  # type: ignore[union-attr]
