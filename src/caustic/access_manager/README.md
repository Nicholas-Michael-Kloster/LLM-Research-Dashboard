# Pillar 11: Digital Research Access Manager (`caustic.access_manager`)

`caustic.access_manager` implements a clean-room, standard-library pure-Python Digital Research Access Manager (March 1983) storage and indexing engine inside `LLM-Research-Dashboard` (GEM OS). It provides all 37 canonical Access Manager functions, a height-balanced B+ tree with local sibling rotation, fixed-record `0xFF` free-list storage, MP/M II non-blocking logical file/record locking, authentic Section 5 `RECREATE` crash recovery, CRC32C/SHA-384 WAL durability, and direct bridges into GEM sessions, Zoe grounded context, `RTMKernel`, and the Pillar 10 FlexOS `DriverManager`.

## Architecture

```
+-------------------------------------------------------------------+
| 37-Function Access Manager API (engine.py: single + multiuser)    |
+-------------------+-------------------------+---------------------+
| B+ Tree (.IDX)    | Fixed-Record (.DAT)     | MP/M II Lock Table  |
| local rotation,   | 128B sealed header,     | SETLOK 0..4,        |
| leaf links,       | DRN_0 = floor((128+R-1) | FRELOK 0..7,        |
| DUPKEY=1, KEYTYP1 | /R)+1, 0xFF free stack  | LOKCOD 0..2, atomic |
+-------------------+-------------------------+---------------------+
| Shared LRU Node Pool + Castagnoli CRC32C + SHA-384 Redo WAL       |
+-------------------------------------------------------------------+
| Bridges: SessionAccessManagerStore | RTMKernel AM80 | FlexOS am0: |
+-------------------------------------------------------------------+
```

## Module Layout

| File | Responsibility |
| :--- | :--- |
| `constants.py` | Table 1-2 design limits, all 65 Table 4-1 error codes (`21/AE`..`209/MA`), exact `MAXKV`, `DRN_0`, and buffer sizing formulas. |
| `keys.py` | Alphanumeric space-padding, little-endian signed two's complement keys (`KEYTYP=1`), big-endian unsigned codecs, `DUPKEY=1` 2-byte sequence suffixing, and `KeyBuffer` (`IDXVAL$` `35/BC` checks). |
| `wal_buffer.py` | Pure-Python Castagnoli CRC32C (`0x82F63B78`), SHA-384 seals, shared LRU index buffer pool (`NBUFS >= 3`), and hash-chained physical redo `.amwal` WAL with `os.fsync()`. |
| `btree.py` | Height-balanced B+ tree index file (`.IDX`) with doubly-linked leaves, local left/right sibling rotation before split, sibling borrow/merge on delete, and structural invariant auditor. |
| `datafile.py` | Fixed-length data file (`.DAT`) with 128-byte sealed header, `0xFF` deleted-record LIFO stack (`NEWREC`/`RETREC`), and Section 5.2 in-place free-list reconstruction. |
| `locking.py` | Non-blocking MP/M II logical file/record lock manager (`SETLOK`, `FRELOK`, `LOKCOD`, sole-holder upgrades, atomic `RETREC` release, mutual-exclusion auditor). |
| `engine.py` | Complete 37-function API (`INTUSR`..`WRTDAT`) across `AccessManager` (single-user), `AccessManagerServer` (`AM80.PRL`), and `AccessManagerClient` (`AMQ8*.IRL`). |
| `recreate.py` | Section 5 `RECREATE` parameter-file parser (`Table 5-1`) and two-phase buffered-sort crash-recovery engine. |
| `gem_bridge.py` | `SessionAccessManagerStore` (drop-in companion to `SessionSQLiteStore`), `AccessManagerKernelService` (`RTMKernel` `AM80x.RSP` queues), `build_access_manager_driver` (FlexOS `am0:` 10-verb `DriverHeader`), and CLI inspect/self-test helpers. |

## Environment Variables & CLI Commands

Set `CAUSTIC_STORAGE_BACKEND` to control GEM session indexing in `CausticSession`:
- `sqlite` (default): `SessionSQLiteStore` only.
- `access_manager`: `SessionAccessManagerStore` only (pure B+ tree, zero SQLite).
- `dual`: both stores updated in lockstep for live parity auditing and Zoe context telemetry.

CLI commands via `gem-dashboard access-manager`:

```bash
# Run deterministic 37-function, locking, kernel, FlexOS, and session parity self-test
gem-dashboard access-manager selftest --json

# Inspect .DAT, .IDX, .amwal files or a session am_store directory
gem-dashboard access-manager inspect /path/to/am_store --json

# Rebuild corrupted data and index files from a Section 5 Recreate Parameter File
gem-dashboard access-manager recreate /path/to/recreate.prm --dir /path/to/data --json

# Sync a GEM session into SessionAccessManagerStore and verify parity against SQLite
gem-dashboard access-manager session-sync --session <session_id> --verify-parity --json
```

## Verification & Formal Proofs

```bash
# Unit, crash-injection, multiuser concurrency, and 10,000-op differential fuzz tests
PYTHONPATH=src python3 -m pytest tests/test_access_manager.py tests/test_access_manager_fuzz.py -v

# Zero-residual SymPy + exhaustive Halbwachs finite-state proofs (P19.1..P19.4)
PYTHONPATH=src python3 proofs/verify_access_manager_invariants_v1.py
```

## Constitutional Framing

Open computational systems research and local ledger indexing tooling only (`advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`).
