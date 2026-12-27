"""Comprehensive unit & integration tests for Pillar 11 (Digital Research Access Manager)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import pytest

from caustic.access_manager import (
    AMError,
    AccessManager,
    AccessManagerKernelService,
    AccessManagerServer,
    AccessManagerUserError,
    AccessManagerWAL,
    AddKeyResult,
    CANONICAL_37_FUNCTIONS,
    DLockCode,
    DelKeyResult,
    KeyBuffer,
    KeyType,
    LokCod,
    RecreateEngine,
    SessionAccessManagerStore,
    UpdPtrResult,
    build_access_manager_driver,
    compute_first_usable_drn,
    compute_index_size_bounds,
    compute_max_keys_per_node,
    compute_multiuser_buffer_bytes,
    compute_single_user_buffer_bytes,
    crc32c,
    decode_signed_int_key,
    decode_unsigned_int_key,
    encode_signed_int_key,
    encode_unsigned_int_key,
    inspect_access_manager_path,
    parse_recreate_param_text,
    run_access_manager_selftest,
    verify_sqlite_access_manager_parity,
)
from caustic.ccpm_kernel import RTMKernel
from caustic.events import CausticSession
from caustic.flexos_drivers import A_NODESCT, DriverManager, DriverRequestBlock
from caustic.storage import SessionSQLiteStore
from caustic.zoe_bridge import build_grounded_session_context


def test_crc32c_rfc3720_and_dri_formulas() -> None:
    assert crc32c(b"123456789") == 0xE3069283
    assert compute_max_keys_per_node(4, 10) == 34
    assert compute_first_usable_drn(4) == 33
    assert compute_first_usable_drn(32) == 5
    assert compute_first_usable_drn(128) == 2
    assert compute_single_user_buffer_bytes(3, 1, 6, 4) == 3560
    assert compute_single_user_buffer_bytes(1, 1, 8, 4) == 4600
    assert compute_multiuser_buffer_bytes(20, 4) == 13784
    b10k = compute_index_size_bounds(10000, 4, 10)
    assert b10k["min_bytes"] == 156672
    assert b10k["max_bytes"] == 320512


def test_all_37_functions_and_table_4_1_error_codes(tmp_path: Path) -> None:
    # Enforce single-user buffer limit check (209/MA)
    with AccessManager(tmp_path, max_buffer_bytes=3560) as am:
        for fn in CANONICAL_37_FUNCTIONS:
            assert hasattr(am, fn)
            assert hasattr(am, fn.lower())

        # Calling before INTUSR yields 154/IJ (index) or 184/KH (data)
        assert am.OPNDAT(0, 0, "A.DAT", 32) == -1
        assert am.ERRCOD() == int(AMError.KH_NO_INTUSR_DAT)
        assert am.OPNIDX(0, "A.IDX", 8, 0, 0) == -1
        assert am.ERRCOD() == int(AMError.IJ_NO_INTUSR_IDX)

        # ERROPT=0 raises AccessManagerUserError; ERROPT=1 traps in ERRCOD
        am.INTUSR(0, 0, 0)
        with pytest.raises(AccessManagerUserError) as exc_info:
            am.SETUP(2, 1, 4, 1)  # NBUFS < 3 => 209/MA
        assert exc_info.value.code == AMError.MA_BAD_SETUP

        am.INTUSR(0, 1, 0)
        assert am.SETUP(20, 3, 4, 1) == int(AMError.MA_BAD_SETUP)  # Exceeds 3560B buffer
        assert am.SETUP(6, 3, 4, 1) == 0
        assert am.ERRCOD() == 0

        # Invalid filenames, wildcards, keylen > 48, keylen too long for NNSEC
        assert am.OPNDAT(0, 0, "", 32) == -1 and am.ERRCOD() == int(AMError.CM_BAD_FILNAME)
        assert am.OPNDAT(0, 0, "BAD?.DAT", 32) == -1 and am.ERRCOD() == int(AMError.GI_DAT_WILDCARD)
        assert am.OPNIDX(0, "", 8, 0, 0) == -1 and am.ERRCOD() == int(AMError.AO_BAD_IDXNAME)
        assert am.OPNIDX(0, "BAD?.IDX", 8, 0, 0) == -1 and am.ERRCOD() == int(AMError.EK_IDX_WILDCARD)
        assert am.OPNIDX(0, "BIG.IDX", 49, 0, 0) == -1 and am.ERRCOD() == int(AMError.BB_KEYLEN_GT_48)
        assert am.OPNDAT(99, 0, "X.DAT", 32) == -1 and am.ERRCOD() == int(AMError.CL_FILE_OUT_OF_RANGE)
        assert am.OPNIDX(99, "X.IDX", 8, 0, 0) == -1 and am.ERRCOD() == int(AMError.AN_KEY_OUT_OF_RANGE)

        # Open valid data + index with CP/M drive prefix & password
        fno = am.OPNDAT(-1, 0, "E:PARTS.DAT;SECRET", 32)
        assert fno == 0 and am.ERRCOD() == 0
        # Slot already in use (63/CO)
        assert am.OPNDAT(0, 0, "OTHER.DAT", 32) == -1 and am.ERRCOD() == int(AMError.CO_FILE_IN_USE)

        kno = am.OPNIDX(-1, "B:PARTS.IDX;SCRAMBLE", 10, 0, 0)
        assert kno == 0 and am.ERRCOD() == 0
        assert am.OPNIDX(0, "OTHER.IDX", 10, 0, 0) == -1 and am.ERRCOD() == int(AMError.BA_KEY_IN_USE)

        # GETDFS / GETDFU initial state for RECLEN=32 (4 header records reserved, DRN_0=5)
        assert am.GETDFS(fno) == 4 and am.DATVAL() == 0
        assert am.GETDFU(fno) == 0
        drn1 = am.NEWREC(fno, 0)
        assert drn1 == 5
        assert am.GETDFS(fno) == 5 and am.GETDFU(fno) == 1

        # Zero DRN in ADDKEY => 36/BD; null key => no-op returning 1
        assert am.ADDKEY(kno, fno, 0, "ALPHA", 0) == 0 and am.ERRCOD() == int(AMError.BD_ZERO_DRN)
        assert am.ADDKEY(kno, fno, 0, "", drn1) == int(AddKeyResult.OK) and am.NOKEYS(kno) == 0
        assert am.DELKEY(kno, fno, 0, "", drn1) == int(DelKeyResult.OK)

        # IDXVAL$ too short => 35/BC; aliasing KEYVAL$ and IDXVAL$ => 153/II
        short_buf = KeyBuffer(4)
        assert am.ADDKEY(kno, fno, 0, "ALPHA", drn1) == 1
        assert am.FRSKEY(kno, fno, 0, short_buf) == 0 and am.ERRCOD() == int(AMError.BC_IDXVAL_TOO_SHORT)
        aliased = bytearray(b"ALPHA     ")
        assert am.SERKEY(kno, fno, 0, aliased, aliased) == 0 and am.ERRCOD() == int(AMError.II_IDX_BAD_PARAM)

        # Illegal DLOCK => 147/IC (index) and 177/KA (data)
        assert am.ADDKEY(kno, fno, 9, "BETA", drn1) == 0 and am.ERRCOD() == int(AMError.IC_IDX_BAD_DLOCK)
        assert am.NEWREC(fno, 9) == 0 and am.ERRCOD() == int(AMError.KA_DAT_BAD_DLOCK)

        # READAT / WRTDAT / RETREC / NEWREC reclamation
        payload = b" P001 WIDGET".ljust(32, b" ")
        assert am.WRTDAT(fno, drn1, payload) == 0
        out_buf = bytearray(32)
        assert am.READAT(fno, drn1, out_buf) == 0 and bytes(out_buf) == payload
        assert am.READAT(fno, 0, out_buf) == int(AMError.CD_DRN_ZERO_OR_EOF)

        assert am.RETREC(fno, 0, drn1) == 0
        assert am.GETDFU(fno) == 0
        drn_reused = am.NEWREC(fno, 0)
        assert drn_reused == drn1 and am.GETDFU(fno) == 1

        # SAVDAT / SAVIDX / NMNODS / CLSDAT / CLSIDX
        assert am.NMNODS(kno) >= 1
        assert am.SAVDAT(fno) == 0 and am.SAVIDX(kno) == 0
        assert am.CLSDAT(fno) == 0 and am.CLSIDX(kno) == 0
        # Double close => 74/DJ and 44/BL
        assert am.CLSDAT(fno) == int(AMError.DJ_DAT_INACTIVE)
        assert am.CLSIDX(kno) == int(AMError.BL_IDX_INACTIVE)

        # Password enforcement (119/GG and 89/EI)
        assert am.OPNDAT(-1, 0, "E:PARTS.DAT;WRONG", 32) == -1 and am.ERRCOD() == int(AMError.GG_DAT_BAD_PASSWORD)
        assert am.OPNIDX(-1, "B:PARTS.IDX;WRONG", 10, 0, 0) == -1 and am.ERRCOD() == int(AMError.EI_IDX_BAD_PASSWORD)
        fno2 = am.OPNDAT(-1, 0, "E:PARTS.DAT;SECRET", 32)
        kno2 = am.OPNIDX(-1, "B:PARTS.IDX;SCRAMBLE", 10, 0, 0)
        assert fno2 == 0 and kno2 == 0
        assert am.ERADAT(fno2, 0) == 0
        assert am.ERAIDX(kno2) == 0

    # NNSEC=1 with KEYLEN=40 => (128-10)//44 = 2 < 4 => 39/BG
    with AccessManager(tmp_path / "bg") as am_bg:
        am_bg.INTUSR(0, 1, 0)
        assert am_bg.SETUP(3, 1, 1, 1) == 0
        assert am_bg.OPNIDX(0, "TIGHT.IDX", 40, 0, 0) == -1
        assert am_bg.ERRCOD() == int(AMError.BG_KEYLEN_TOO_LONG_FOR_NNSEC)


def test_signed_numeric_keys_and_32bit_setdat_datval_segmented(tmp_path: Path) -> None:
    with AccessManager(tmp_path) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(6, 2, 4, 2) == 0
        k_sig = am.OPNIDX(0, "SIGNED.IDX", 4, KeyType.SIGNED_INT, 0)
        k_uns = am.OPNIDX(1, "UNSIG.IDX", 4, KeyType.ALPHANUMERIC, 0)

        values = [-50000, -1, 0, 1, 42, 70000, -999999, 123456]
        for idx_i, val in enumerate(values, start=1):
            # Segmented 32-bit DRN: segment = idx_i, local_drn = 10000 + idx_i
            seg_no = idx_i + 2
            local_drn = 10000 + idx_i
            am.SETDAT(seg_no)
            assert am.ADDKEY(k_sig, 0, 0, encode_signed_int_key(val, 4), local_drn) == 1
            if val >= 0:
                am.SETDAT(seg_no)
                assert am.ADDKEY(k_uns, 0, 0, encode_unsigned_int_key(val, 4), local_drn) == 1

        # Scan signed index in ascending order via FRSKEY + NXTKEY
        kb = KeyBuffer(4)
        got_vals: list[int] = []
        lo = am.FRSKEY(k_sig, 0, 0, kb)
        while lo != 0 or am.DATVAL() != 0:
            got_vals.append(decode_signed_int_key(kb.as_bytes(4)))
            assert am.DATVAL() >= 3  # High-order segment preserved
            lo = am.NXTKEY(k_sig, 0, 0, kb)
        assert got_vals == sorted(values)

        # Reverse scan via LASKEY + PRVKEY
        rev_vals: list[int] = []
        lo = am.LASKEY(k_sig, 0, 0, kb)
        while lo != 0 or am.DATVAL() != 0:
            rev_vals.append(decode_signed_int_key(kb.as_bytes(4)))
            lo = am.PRVKEY(k_sig, 0, 0, kb)
        assert rev_vals == sorted(values, reverse=True)

        # Verify unsigned decode round-trip
        lo = am.FRSKEY(k_uns, 0, 0, kb)
        assert decode_unsigned_int_key(kb.as_bytes(4)) == 0
        am.CLSIDX(k_sig)
        am.CLSIDX(k_uns)


def test_duplicate_keys_manual_listing_3_2_and_sequence_reuse(tmp_path: Path) -> None:
    """Port of Reference Manual Listing 3-2 (SERKEY with 0x0000 tie-breaker) + tail reuse + 0xFFFF warning."""
    with AccessManager(tmp_path) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(6, 2, 4, 1) == 0
        fno = am.OPNDAT(0, 0, "CUST.DAT", 64)
        kno = am.OPNIDX(0, "CUST.IDX", 11, KeyType.ALPHANUMERIC, 1)

        drns: list[int] = []
        for i in range(5):
            d = am.NEWREC(fno, 0)
            drns.append(d)
            rec = f" SMITH     #{i}".encode("ascii").ljust(64, b" ")
            assert am.WRTDAT(fno, d, rec) == 0
            assert am.ADDKEY(kno, fno, 0, "SMITH", d) == int(AddKeyResult.OK)

        # Listing 3-2 pattern: pad prefix to 9B + \x00\x00 so SERKEY never skips seq < 0x2020
        entry = KeyBuffer(11)
        target = b"SMITH    " + b"\x00\x00"
        found: list[int] = []
        drn = am.SERKEY(kno, fno, 0, target, entry)
        while drn != 0 and entry.as_bytes(9) == b"SMITH    ":
            found.append(drn)
            drn = am.NXTKEY(kno, fno, 0, entry)
        assert found == drns  # Exact entry order preserved

        # Delete middle duplicate (DRN mismatch => 2, exact DRN => 1)
        assert am.DELKEY(kno, fno, 0, "SMITH", 9999) == int(DelKeyResult.DRN_MISMATCH)
        assert am.DELKEY(kno, fno, 0, "SMITH", drns[4]) == int(DelKeyResult.OK)

        # Re-adding immediately reuses sequence #4 (BEFKEY on prefix + 0xFFFF confirms)
        d_new = am.NEWREC(fno, 0)
        assert am.ADDKEY(kno, fno, 0, "SMITH", d_new) == int(AddKeyResult.OK)
        kb = KeyBuffer(11)
        assert am.BEFKEY(kno, fno, 0, b"SMITH    \xff\xff", kb) == d_new
        assert int.from_bytes(kb.as_bytes(11)[-2:], "big") == 4

        # Simulate sequence 0xFFFF exhaustion warning (ADDKEY returns 0, next rejects with 2)
        idx_h = am.get_index_handle(kno)
        assert idx_h is not None
        # Directly place 0xFFFE entry to verify 0xFFFF boundary without 65k inserts
        idx_h.header.dupkey = 0
        assert idx_h.add_key(b"EDGE     \xff\xfe", 101) == AddKeyResult.OK
        idx_h.header.dupkey = 1
        assert am.ADDKEY(kno, fno, 0, "EDGE", 102) == int(AddKeyResult.DUP_SEQ_EXHAUSTED)
        assert am.ADDKEY(kno, fno, 0, "EDGE", 103) == int(AddKeyResult.DUPLICATE_EXISTS)
        assert idx_h.verify_invariants()["ok"]


def test_listing_3_1_sorted_rewrite_with_aftkey_and_updptr(tmp_path: Path) -> None:
    """Port of Reference Manual Listing 3-1 (FRSKEY + AFTKEY + UPDPTR sorted data rewrite)."""
    with AccessManager(tmp_path) as am:
        am.INTUSR(0, 1, 0)
        assert am.SETUP(6, 1, 4, 2) == 0
        old_f = am.OPNDAT(-1, 0, "UNSORT.DAT", 32)
        new_f = am.OPNDAT(-1, 0, "SORTED.DAT", 32)
        k = am.OPNIDX(-1, "ITEMS.IDX", 8, 0, 0)

        names = ["ZEBRA", "ALPHA", "MANGO", "DELTA", "OMEGA", "BRAVO"]
        for nm in names:
            d = am.NEWREC(old_f, 0)
            am.WRTDAT(old_f, d, f" {nm}".encode("ascii").ljust(32, b" "))
            assert am.ADDKEY(k, old_f, 0, nm, d) == 1

        idx_entry = KeyBuffer(8)
        io_buf = bytearray(32)
        drn = am.FRSKEY(k, old_f, 0, idx_entry)
        while drn != 0:
            assert am.READAT(old_f, drn, io_buf) == 0
            s_drn = am.NEWREC(new_f, 0)
            assert am.WRTDAT(new_f, s_drn, io_buf) == 0
            assert am.UPDPTR(k, new_f, 0, idx_entry.as_bytes(8), s_drn) == int(UpdPtrResult.OK)
            target = idx_entry.as_bytes(8)
            drn = am.AFTKEY(k, old_f, 0, target, idx_entry)

        # Verify new_f is physically ordered alphabetically and index pointers match
        physical_order: list[str] = []
        for drn_p in range(compute_first_usable_drn(32), am.GETDFS(new_f) + 1):
            assert am.READAT(new_f, drn_p, io_buf) == 0
            physical_order.append(bytes(io_buf[1:8]).decode("ascii").strip())
        assert physical_order == sorted(names)
        assert am.GETKEY(k, new_f, 0, "ALPHA") == compute_first_usable_drn(32)


def test_multiuser_locking_upgrades_frelok_and_concurrent_threads(tmp_path: Path) -> None:
    with AccessManagerServer(tmp_path, max_users=8, nbufs=20) as srv:
        c0 = srv.connect()
        c1 = srv.connect()
        c2 = srv.connect()
        assert c0.INTUSR(-1, 1, 3) == 0
        assert c1.INTUSR(-1, 1, 3) == 1
        assert c2.INTUSR(7, 1, 3) == 7
        # Out-of-range PROGID => 161/JA
        c_bad = srv.connect()
        assert c_bad.INTUSR(99, 1, 3) == -1 and c_bad.ERRCOD() == int(AMError.JA_PROGID_OUT_OF_RANGE)

        # Shared file open across c0, c1
        f0 = c0.OPNDAT(-1, DLockCode.SHARED_FILE, "SHARED.DAT", 48)
        f1 = c1.OPNDAT(-1, DLockCode.SHARED_FILE, "SHARED.DAT", 48)
        assert f0 == f1 and c0.LOKCOD() == 0 and c1.LOKCOD() == 0

        # c2 requesting EXCL_FILE fails with LOKCOD=1 (other users hold shared file lock)
        f2 = c2.OPNDAT(-1, DLockCode.EXCL_FILE, "SHARED.DAT", 48)
        assert f2 == f0 and c2.LOKCOD() == int(LokCod.RECORD_CONFLICT)

        k0 = c0.OPNIDX(-1, "SHARED.IDX", 10, 0, 0)
        k1 = c1.OPNIDX(-1, "SHARED.IDX", 10, 0, 0)
        assert k0 == k1

        # Shared record locks coexist; upgrade fails while contested, succeeds once uncontested
        drn = c0.NEWREC(f0, DLockCode.EXCL_REC)
        assert c0.ADDKEY(k0, f0, DLockCode.EXCL_REC, "REC-01", drn) == 1
        assert c0.WRTDAT(f0, drn, b" DATA01".ljust(48, b" ")) == 0
        # c1 searching with EXCL_REC gets DRN & IDXVAL$ populated even though LOKCOD=1 (Manual p. 1-12)
        kb = KeyBuffer(10)
        got_drn = c1.SERKEY(k1, f1, DLockCode.EXCL_REC, "REC-01", kb)
        assert got_drn == drn and kb.as_str(6) == "REC-01" and c1.LOKCOD() == int(LokCod.RECORD_CONFLICT)

        # Release c0 excl_rec, both take shared_rec, upgrade blocked until c1 releases
        assert c0.FRELOK(f0, DLockCode.EXCL_REC, drn) == 0
        assert c0.SETLOK(f0, DLockCode.SHARED_REC, drn) == 0
        assert c1.SETLOK(f1, DLockCode.SHARED_REC, drn) == 0
        assert c0.SETLOK(f0, DLockCode.EXCL_REC, drn) == int(LokCod.RECORD_CONFLICT)
        assert c1.FRELOK(f1, DLockCode.FREE_ANY_REC, drn) == 0
        assert c0.SETLOK(f0, DLockCode.EXCL_REC, drn) == 0

        # Atomic RETREC unlocks automatically
        assert c0.DELKEY(k0, f0, DLockCode.EXCL_REC, "REC-01", drn) == 1
        assert c0.RETREC(f0, DLockCode.EXCL_REC, drn) == 0
        # Calling FRELOK now sees no lock held (LOKCOD=1)
        assert c0.FRELOK(f0, DLockCode.FREE_ANY_REC, drn) == int(LokCod.RECORD_CONFLICT)

        # Reference-counted CLSDAT: c0 closing leaves file usable by c1
        assert c0.FRELOK(f0, DLockCode.FREE_ALL_GE_FILE, 0) == 0
        assert c0.CLSDAT(f0) == 0
        assert c1.GETDFS(f1) >= compute_first_usable_drn(48)

        # Concurrent 8-thread stress test on shared server
        c1.FRELOK(f1, DLockCode.FREE_ALL_GE_FILE, 0)
        c1.CLSDAT(f1)
        c0.CLSIDX(k0)
        c1.CLSIDX(k1)
        c0.disconnect()
        c1.disconnect()
        c2.disconnect()

        errors: list[str] = []

        def _worker(idx_w: int) -> None:
            cli = srv.connect()
            pid = cli.INTUSR(-1, 1, 3)
            if pid < 0:
                errors.append(f"w{idx_w}_init")
                return
            fd = cli.OPNDAT(-1, DLockCode.SHARED_FILE, "CONC.DAT", 32)
            kd = cli.OPNIDX(-1, "CONC.IDX", 12, 0, 0)
            for j in range(25):
                r = cli.NEWREC(fd, DLockCode.EXCL_REC)
                if cli.LOKCOD() != 0:
                    errors.append(f"w{idx_w}_newrec_lock")
                key_s = f"W{idx_w:02d}K{j:04d}"
                cli.WRTDAT(fd, r, f" {key_s}".encode("ascii").ljust(32, b" "))
                rc = cli.ADDKEY(kd, fd, DLockCode.EXCL_REC, key_s, r)
                if rc != 1:
                    errors.append(f"w{idx_w}_add_{rc}")
                cli.FRELOK(fd, DLockCode.EXCL_REC, r)
            cli.FRELOK(fd, DLockCode.FREE_ALL_GE_FILE, 0)
            cli.CLSDAT(fd)
            cli.CLSIDX(kd)
            cli.disconnect()

        threads = [threading.Thread(target=_worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert srv.verify_lock_invariants()["ok"]

        # Verify all 200 concurrent keys persisted cleanly
        chk = srv.connect()
        chk.INTUSR(-1, 1, 3)
        kc = chk.OPNIDX(-1, "CONC.IDX", 12, 0, 0)
        assert chk.NOKEYS(kc) == 200
        assert chk.get_index_handle(kc).verify_invariants()["ok"]  # type: ignore[union-attr]


def test_crash_injection_wal_crc32c_and_section5_recreate(tmp_path: Path) -> None:
    # 1. Non-WAL dirty crash triggers 70/DF and 40/BH, then Section 5 RECREATE heals completely
    d1 = tmp_path / "recreate_case"
    am = AccessManager(d1, hardened=True, wal_enabled=False)
    am.INTUSR(0, 1, 0)
    assert am.SETUP(8, 3, 4, 2) == 0
    f_cust = am.OPNDAT(0, 0, "CUSTOMER.DAT", 100)
    k_name = am.OPNIDX(0, "NAME.IDX", 10, 0, 1)
    k_numb = am.OPNIDX(1, "NUMB.IDX", 4, 0, 0)

    active_ids: list[str] = []
    rec_map: dict[int, tuple[int, bytes, bytes]] = {}
    for i in range(1, 21):
        drn = am.NEWREC(f_cust, 0)
        buf = bytearray(b" " * 100)
        buf[0] = 0x00  # active delete-flag byte
        cid = f"{i:04d}".encode("ascii")
        nm = f"USER{i % 5:02d}  ".encode("ascii")[:8]
        buf[1:5] = cid  # 1-based byte 2, len 4
        buf[21:29] = nm  # 1-based byte 22, len 8
        am.WRTDAT(f_cust, drn, buf)
        am.ADDKEY(k_numb, f_cust, 0, cid, drn)
        am.ADDKEY(k_name, f_cust, 0, nm, drn)
        rec_map[i] = (drn, cid, nm)

    # Delete record 7 AFTER inserts so NEWREC does not immediately reclaim it
    deleted_drn, cid7, nm7 = rec_map[7]
    am.DELKEY(k_numb, f_cust, 0, cid7, deleted_drn)
    am.DELKEY(k_name, f_cust, 0, nm7, deleted_drn)
    am.RETREC(f_cust, 0, deleted_drn)
    active_ids = [f"{i:04d}" for i in range(1, 21) if i != 7]

    # Simulate sudden power loss without CLSDAT/CLSIDX
    am.get_data_handle(f_cust).abort_close_dirty()  # type: ignore[union-attr]
    am.get_index_handle(k_name).abort_close_dirty()  # type: ignore[union-attr]
    am.get_index_handle(k_numb).abort_close_dirty()  # type: ignore[union-attr]

    # Verify OPNDAT rejects with 70/DF and OPNIDX rejects with 40/BH
    with AccessManager(d1, hardened=True, wal_enabled=False) as am2:
        am2.INTUSR(0, 1, 0)
        am2.SETUP(6, 2, 4, 1)
        assert am2.OPNDAT(0, 0, "CUSTOMER.DAT", 100) == -1 and am2.ERRCOD() == int(AMError.DF_DAT_CORRUPT)
        assert am2.OPNIDX(0, "NUMB.IDX", 4, 0, 0) == -1 and am2.ERRCOD() == int(AMError.BH_IDX_CORRUPT)

    # Run Section 5 RECREATE using authentic Table 2-1 parameter format
    prm_text = "\n".join(
        [
            "1,4",
            "CUSTOMER.DAT,100,2,0",
            "NAME.IDX,10,0,1,1,Y",
            "22,8",
            "NUMB.IDX,4,0,0,1,N",
            "2,4",
        ]
    )
    spec = parse_recreate_param_text(prm_text)
    rep = RecreateEngine(d1, hardened=True).run(spec)
    assert rep["ok"] is True
    assert rep["data_files"][0]["rebuilt"] is True
    assert rep["data_files"][0]["active_records"] == 19
    assert rep["data_files"][0]["deleted_records"] == 1

    # Reopen cleanly and verify every surviving key + reclaimed deleted DRN
    with AccessManager(d1, hardened=True, wal_enabled=False) as am3:
        am3.INTUSR(0, 1, 0)
        am3.SETUP(6, 2, 4, 1)
        fc = am3.OPNDAT(0, 0, "CUSTOMER.DAT", 100)
        kn = am3.OPNIDX(0, "NUMB.IDX", 4, 0, 0)
        km = am3.OPNIDX(1, "NAME.IDX", 10, 0, 1)
        assert am3.ERRCOD() == 0
        assert am3.NOKEYS(kn) == 19 and am3.NOKEYS(km) == 19
        assert am3.GETDFU(fc) == 19
        assert am3.NEWREC(fc, 0) == deleted_drn  # Rebuilt free stack reclaims record 7 first!
        for cid in active_ids:
            assert am3.GETKEY(kn, fc, 0, cid) != 0

    # 2. CRC32C bit-flip tamper detection on index page & SHA-384 header tamper
    d2 = tmp_path / "tamper_case"
    with AccessManager(d2, hardened=True, wal_enabled=True) as am_t:
        am_t.INTUSR(0, 1, 0)
        am_t.SETUP(4, 1, 4, 1)
        kt = am_t.OPNIDX(0, "SEAL.IDX", 8, 0, 0)
        for i in range(1, 30):
            am_t.ADDKEY(kt, 0, 0, f"K{i:06d}", i)
        am_t.CLSIDX(kt)

    idx_path = d2 / "SEAL.IDX"
    raw = bytearray(idx_path.read_bytes())
    raw[520] ^= 0xFF  # Flip one byte inside node page 1
    idx_path.write_bytes(raw)
    with AccessManager(d2, hardened=True, wal_enabled=False) as am_t2:
        am_t2.INTUSR(0, 1, 0)
        am_t2.SETUP(4, 1, 4, 1)
        kt2 = am_t2.OPNIDX(0, "SEAL.IDX", 8, 0, 0)
        assert am_t2.GETKEY(kt2, 0, 0, "K000001") == 0
        assert am_t2.ERRCOD() == int(AMError.BH_IDX_CORRUPT)

    # 3. WAL torn-tail recovery
    wpath = tmp_path / "torn.amwal"
    wal = AccessManagerWAL(wpath, enabled=True)
    wal.write_batch_atomic([(7, 1, b"VALID_PAGE_DATA!")], do_fsync=True)
    with wpath.open("ab") as fh:
        fh.write(b"AMWL\xde\xad")
    applied: dict[tuple[int, int], bytes] = {}
    wrep = wal.recover(lambda ft, pno, pay: applied.__setitem__((ft, pno), pay))
    assert wrep.replayed_txs == 1 and wrep.truncated_bytes == 6
    assert applied == {(7, 1): b"VALID_PAGE_DATA!"}


def test_gem_session_dual_mode_zoe_kernel_flexos_and_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Dual-mode CausticSession: SQLite + AccessManager in lockstep
    monkeypatch.setenv("CAUSTIC_STORAGE_BACKEND", "dual")
    sess_dir = tmp_path / "sess_dual"
    sess = CausticSession(session_dir=sess_dir)
    for i in range(1, 16):
        sess.append(
            {
                "phase": "TURN_SEALED" if i % 3 == 0 else "ZOE_OBSERVE",
                "turn_id": i // 3,
                "model": "gemma4:e4b",
                "a_tau": 1 if i % 2 else 2,
                "phi4": 0.91,
                "message": f"event-{i}",
            }
        )
    sess.toggle_bookmark(3, "interesting turn")
    sess.toggle_bookmark(9, "verified point")

    assert sess.am_store is not None
    parity = verify_sqlite_access_manager_parity(sess.store, sess.am_store)
    assert parity["ok"] is True and parity["total_events"] == 15

    # Zoe grounded context includes Access Manager telemetry
    ctx = build_grounded_session_context(sess)
    assert "access_manager" in ctx
    assert ctx["access_manager"]["integrity_ok"] is True
    assert ctx["access_manager"]["total_keys"] == 15
    assert ctx["access_manager"]["bookmarks_count"] == 2
    sess.close()

    # Pure access_manager backend (zero SQLite)
    monkeypatch.setenv("CAUSTIC_STORAGE_BACKEND", "access_manager")
    sess_am = CausticSession(session_dir=tmp_path / "sess_am_only")
    assert isinstance(sess_am.store, SessionAccessManagerStore)
    sess_am.append({"phase": "AM_INDEX_OP", "model": "qwen3.5:4b", "message": "pure am"})
    rows, total = sess_am.query_window(phases=["AM_INDEX_OP"])
    assert total == 1 and rows[0]["message"] == "pure am"
    bak = sess_am.checkpoint_backup(max_backups=2)
    assert bak["ok"] is True
    sess_am.close()

    # Inspect directory via helper
    insp = inspect_access_manager_path(sess_dir / "am_store")
    assert insp["ok"] is True and len(insp["files"]) >= 5

    # RTMKernel + FlexOS am0: 10-verb driver
    with AccessManagerServer(tmp_path / "kernel_srv", max_users=4) as srv:
        k = RTMKernel()
        ksvc = AccessManagerKernelService(k, srv, rsp_users=4)
        cli_proc = k.spawn_process("AM80_CLI0", console=0)
        qres = ksvc.dispatch_queued_op(cli_proc.pid, 0, "STATUS", {})
        assert qres["ok"] is True and qres["locks_ok"] is True
        assert "AM80_IN" in ksvc.snapshot()["queues"]

        dm = DriverManager()
        dh = build_access_manager_driver(srv)
        assert dm.s_install("am0:", "STORAGE_AM80", dh)["ok"] is True
        for verb in ("subdrv", "select", "flush", "get", "set"):
            assert dm.dispatch("am0:", verb)["ok"] is True
        peek = dm.dispatch("am0:", "read", DriverRequestBlock(flags=A_NODESCT))
        assert peek["ok"] is True and peek["peek"] is True
        assert dm.dispatch("am0:", "special", DriverRequestBlock(payload={"cmd": "VERIFY"}))["ok"] is True

    # Deterministic CLI selftest
    st = run_access_manager_selftest()
    assert st["ok"] is True and st["functions_verified"] == 37
    assert st["constitutional"]["advisory_only"] is True
