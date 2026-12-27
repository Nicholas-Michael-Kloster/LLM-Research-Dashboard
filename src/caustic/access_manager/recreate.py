"""Authentic Digital Research Access Manager Section 5 RECREATE Crash-Recovery Utility.

Implements the exact Recreate Parameter File format (Table 5-1, Fig. 5-1, Fig. 5-2) and
two-phase recovery algorithm (Sections 5.2 and 5.3):
  1. Data File Recreation:
     - Checks integrity via OPNDAT; skips healthy data files unless `force=True`.
     - For corrupt files, opens via OPRDAT, scans all records from BEG.REC% (0 => auto
       first_usable_drn), detects deleted records via byte 0 == 0xFF, relinks the LIFO
       free-record stack in place, and rewrites a sealed header.
  2. Index File Recreation:
     - Triggered whenever the companion data file was modified/corrupt, or the index fails
       integrity/is empty (or `force=True`).
     - Erases via OPRIDX + ERAIDX, creates fresh via OPNIDX, scans active data records,
       concatenates NO.KEY.PARTS% 1-based byte slices, converts all-blank keys to null
       when BLANK.KEY.TO.NULL$ == 'Y', sorts extracted keys in memory batches (Section 5.3),
       and inserts them via SETDAT + ADDKEY before sealing with CLSIDX.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .constants import (
    AMError,
    DELETED_RECORD_FLAG,
    KeyType,
    constitutional_metadata,
)
from .engine import AccessManager
from .keys import key_sort_value, normalize_key


@dataclass
class KeyPartSpec:
    beg_byte: int  # 1-based byte offset in data record (Manual p. 5-2)
    length: int


@dataclass
class IndexFileSpec:
    idxname: str
    keylen: int
    keytyp: int
    dupkey: int
    blank_key_to_null: bool
    key_parts: list[KeyPartSpec] = field(default_factory=list)


@dataclass
class DataFileSpec:
    filname: str
    reclen: int
    beg_rec: int
    indexes: list[IndexFileSpec] = field(default_factory=list)


@dataclass
class RecreateSpec:
    nnsec: int
    data_files: list[DataFileSpec] = field(default_factory=list)


def parse_recreate_param_text(text: str) -> RecreateSpec:
    """Parse an authentic Section 5 comma-delimited Recreate Parameter File."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        raise ValueError("Empty Recreate Parameter File")

    pos = 0
    hdr_parts = [p.strip() for p in lines[pos].split(",")]
    if len(hdr_parts) != 2:
        raise ValueError(f"Header record must be 'NO.DATA.FILES,NNSEC', got: {lines[pos]!r}")
    no_data_files = int(hdr_parts[0])
    nnsec = int(hdr_parts[1])
    if no_data_files < 1 or nnsec < 1:
        raise ValueError(f"Illegal header values: NO.DATA.FILES={no_data_files}, NNSEC={nnsec}")
    pos += 1

    data_specs: list[DataFileSpec] = []
    for _di in range(no_data_files):
        if pos >= len(lines):
            raise ValueError("Unexpected EOF while reading Data File Record")
        dp = [p.strip() for p in lines[pos].split(",")]
        if len(dp) != 4:
            raise ValueError(f"Data File Record must have 4 fields, got: {lines[pos]!r}")
        filname = dp[0]
        reclen = int(dp[1])
        no_idx = int(dp[2])
        beg_rec = int(dp[3])
        pos += 1

        idx_specs: list[IndexFileSpec] = []
        for _ii in range(no_idx):
            if pos >= len(lines):
                raise ValueError(f"Unexpected EOF while reading Index File Record for {filname}")
            ip = [p.strip() for p in lines[pos].split(",")]
            if len(ip) != 6:
                raise ValueError(f"Index File Record must have 6 fields, got: {lines[pos]!r}")
            idxname = ip[0]
            keylen = int(ip[1])
            keytyp = int(ip[2])
            dupkey = int(ip[3])
            no_parts = int(ip[4])
            blank_to_null = ip[5].upper().startswith("Y")
            pos += 1

            parts: list[KeyPartSpec] = []
            for _pi in range(no_parts):
                if pos >= len(lines):
                    raise ValueError(f"Unexpected EOF while reading Key Part Record for {idxname}")
                kp = [p.strip() for p in lines[pos].split(",")]
                if len(kp) != 2:
                    raise ValueError(f"Key Part Record must have 2 fields, got: {lines[pos]!r}")
                beg_byte = int(kp[0])
                part_len = int(kp[1])
                if beg_byte < 1 or part_len < 1:
                    raise ValueError(f"Illegal Key Part ({beg_byte}, {part_len}) for {idxname}")
                parts.append(KeyPartSpec(beg_byte=beg_byte, length=part_len))
                pos += 1

            idx_specs.append(
                IndexFileSpec(
                    idxname=idxname,
                    keylen=keylen,
                    keytyp=keytyp,
                    dupkey=dupkey,
                    blank_key_to_null=blank_to_null,
                    key_parts=parts,
                )
            )
        data_specs.append(DataFileSpec(filname=filname, reclen=reclen, beg_rec=beg_rec, indexes=idx_specs))

    return RecreateSpec(nnsec=nnsec, data_files=data_specs)


def parse_recreate_param_file(path: Path | str) -> RecreateSpec:
    return parse_recreate_param_text(Path(path).read_text(encoding="utf-8"))


def format_recreate_param_text(spec: RecreateSpec) -> str:
    """Serialize a RecreateSpec back into an authentic comma-delimited parameter file."""
    out: list[str] = [f"{len(spec.data_files)},{spec.nnsec}"]
    for d in spec.data_files:
        out.append(f"{d.filname},{d.reclen},{len(d.indexes)},{d.beg_rec}")
        for idx in d.indexes:
            bn = "Y" if idx.blank_key_to_null else "N"
            out.append(f"{idx.idxname},{idx.keylen},{idx.keytyp},{idx.dupkey},{len(idx.key_parts)},{bn}")
            for kp in idx.key_parts:
                out.append(f"{kp.beg_byte},{kp.length}")
    return "\n".join(out) + "\n"


def _extract_composite_key(record: bytes, idx_spec: IndexFileSpec) -> bytes | None:
    chunks = bytearray()
    for kp in idx_spec.key_parts:
        start = kp.beg_byte - 1
        end = start + kp.length
        chunks.extend(record[start:end])
    raw = bytes(chunks)
    if idx_spec.blank_key_to_null and raw and all(b == 0x20 for b in raw):
        return None
    if not raw:
        return None
    return raw


class RecreateEngine:
    """Runs authentic Section 5 data + index recreation using 8 buffers / 1 data / 1 index."""

    def __init__(self, base_dir: Path | str, *, hardened: bool = True, batch_size: int = 2048) -> None:
        self.base_dir = Path(base_dir)
        self.hardened = bool(hardened)
        self.batch_size = max(16, int(batch_size))

    def run(self, spec_or_path: RecreateSpec | Path | str, *, force: bool = False) -> dict[str, Any]:
        spec = (
            spec_or_path
            if isinstance(spec_or_path, RecreateSpec)
            else parse_recreate_param_file(spec_or_path)
        )
        data_reports: list[dict[str, Any]] = []
        index_reports: list[dict[str, Any]] = []

        # Programmer's Guide Section 2.4: NBUFS=8, NKEYS=1, NDATF=1 (4,600B buffer when NNSEC=4)
        with AccessManager(self.base_dir, hardened=self.hardened, wal_enabled=False) as am:
            am.intusr(0, 1, 0)
            rc = am.setup(8, 1, spec.nnsec, 1)
            if rc != 0:
                return {"ok": False, "error": f"SETUP failed with code {rc}", "constitutional": constitutional_metadata()}

            for dspec in spec.data_files:
                data_rebuilt = False
                # Step 5.2: check data file integrity
                fno = am.opndat(0, 0, dspec.filname, dspec.reclen)
                err = am.errcod()
                if err == 0 and not force:
                    df = am.get_data_handle(fno)
                    assert df is not None
                    start_drn = dspec.beg_rec if dspec.beg_rec > 0 else df.first_usable_drn
                    total_recs = df.get_dfs()
                    active_recs = df.get_dfu()
                    data_reports.append(
                        {
                            "filname": dspec.filname,
                            "rebuilt": False,
                            "total_records": total_recs,
                            "active_records": active_recs,
                            "deleted_records": max(0, total_recs - (start_drn - 1) - active_recs),
                        }
                    )
                else:
                    if fno >= 0 and err == 0:
                        am.clsdat(fno)
                    fno = am.oprdat(0, 0, dspec.filname, dspec.reclen)
                    if am.errcod() not in (0, int(AMError.CE_DAT_READ_EOF_OR_NO_HDR)):
                        return {
                            "ok": False,
                            "error": f"OPRDAT failed on {dspec.filname}: {am.errcod()}",
                            "constitutional": constitutional_metadata(),
                        }
                    df = am.get_data_handle(fno)
                    assert df is not None
                    stats = df.rebuild_free_stack_in_place(beg_rec=dspec.beg_rec)
                    data_rebuilt = True
                    start_drn = stats["start_drn"]
                    total_recs = stats["total_records"]
                    data_reports.append({"filname": dspec.filname, "rebuilt": True, **stats})

                # Step 5.3: check and rebuild each companion index
                for ispec in dspec.indexes:
                    need_rebuild = data_rebuilt or force
                    if not need_rebuild:
                        kno = am.opnidx(0, ispec.idxname, ispec.keylen, ispec.keytyp, ispec.dupkey)
                        ierr = am.errcod()
                        if ierr != 0:
                            need_rebuild = True
                        else:
                            lo = am.nokeys(kno)
                            n_keys = am.drn32(lo)
                            am.clsidx(kno)
                            if n_keys == 0:
                                need_rebuild = True

                    if not need_rebuild:
                        index_reports.append({"idxname": ispec.idxname, "rebuilt": False, "keys_inserted": 0})
                        continue

                    # Erase corrupted/stale index via OPRIDX + ERAIDX, then reopen clean via OPNIDX
                    kno = am.opridx(0, ispec.idxname, ispec.keylen, ispec.keytyp, ispec.dupkey)
                    if kno >= 0:
                        am.eraidx(kno)
                    kno = am.opnidx(0, ispec.idxname, ispec.keylen, ispec.keytyp, ispec.dupkey)
                    if am.errcod() != 0:
                        return {
                            "ok": False,
                            "error": f"OPNIDX failed recreating {ispec.idxname}: {am.errcod()}",
                            "constitutional": constitutional_metadata(),
                        }

                    df = am.get_data_handle(fno)
                    assert df is not None
                    keys_inserted = 0
                    skipped_deleted = 0
                    skipped_null = 0
                    batch: list[tuple[bytes, int]] = []

                    def _flush_batch() -> None:
                        nonlocal keys_inserted
                        if not batch:
                            return
                        # Section 5.3 buffered sort optimization before ADDKEY
                        if ispec.dupkey == 0:
                            batch.sort(
                                key=lambda item: (
                                    key_sort_value(
                                        normalize_key(item[0], ispec.keylen, ispec.keytyp),
                                        ispec.keytyp,
                                    ),
                                    item[1],
                                )
                            )
                        else:
                            # Preserve data-file order within duplicate prefixes per Section 5.1 p. 5-3
                            batch.sort(key=lambda item: (item[0], item[1]))
                        for kbytes, drn32 in batch:
                            am.setdat((drn32 >> 16) & 0xFFFF)
                            rc_add = am.addkey(kno, fno, 0, kbytes, drn32 & 0xFFFF)
                            if rc_add in (0, 1):
                                keys_inserted += 1
                        batch.clear()

                    for drn32 in range(start_drn, total_recs + 1):
                        rec_bytes = df.read_dat(drn32, verify_crc=False)
                        if rec_bytes[0] == DELETED_RECORD_FLAG:
                            skipped_deleted += 1
                            continue
                        extracted = _extract_composite_key(rec_bytes, ispec)
                        if extracted is None:
                            skipped_null += 1
                            continue
                        batch.append((extracted, drn32))
                        if len(batch) >= self.batch_size:
                            _flush_batch()
                    _flush_batch()

                    am.clsidx(kno)
                    index_reports.append(
                        {
                            "idxname": ispec.idxname,
                            "rebuilt": True,
                            "keys_inserted": keys_inserted,
                            "skipped_deleted": skipped_deleted,
                            "skipped_null": skipped_null,
                        }
                    )

                am.clsdat(fno)

        return {
            "ok": True,
            "nnsec": spec.nnsec,
            "data_files": data_reports,
            "index_files": index_reports,
            "constitutional": constitutional_metadata(),
        }
