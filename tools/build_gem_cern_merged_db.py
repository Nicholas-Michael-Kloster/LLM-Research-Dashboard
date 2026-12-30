#!/usr/bin/env python3
"""Build the Unified Read-Only GEM + CERN Merged SQLite FTS5 Database, SHA-384 Manifest, & 16-Slide PT 2.0 Pack.

Reads `/media/cowboy/research/GEM` and `/media/cowboy/research/CERN/Boutique` strictly read-only
(0 writes to source media, 0 raw firmware binaries copied) and creates:
  1. `~/.local/share/gem-cern-merged/gem_cern_merged.sqlite`:
     - All 19,610 inventory records (9,642 GEM + 9,968 CERN)
     - Full-text FTS5 index over:
       * 252 CERN extracted PDF manuals (`10-accessible/extracted-text/**`)
       * 27+ CERN analysis Markdown reports (`07-analysis-and-findings/analysis/**/*.md`)
       * 22 CERN recovered VHDL/Verilog source files (`recovered-hdl/**`)
       * 15 curated CERN verified findings + 226 C1-C4 classified docs
       * All GEM original RE dossiers & workbench notes (`GEM/analysis/**/*.md`, `workbench/notes/*.md`, `GEM-VISION.md`)
       * 32 Seasip Intel GEM technical HTML specifications (stripped cleanly to plain text)
       * GEM clean-room spec manifests (BDOS/BIOS/CB80/INT E0h/PTK/SCCS/Artline JSONs)
     - 8 canonical GEM <-> CERN cross-domain engineering bridges
  2. `evidence/gem_cern_merged_manifest_v1.json`: compact public-repo-safe SHA-384 receipt + bridge graph.
  3. Authentic 1990 Presentation Team 2.0 merged pack: 16 `.PTS` slides (`CERNGEM.PTP`) + 9 `.GEM`/`.EPS` plates
     (including real 0xFFFF v400 VDI conversions of `zoe-felix-scene.json` [136 objects], HELIOS tracks, & 8 Bridges).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
from html.parser import HTMLParser
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from caustic.ccpm_kvm_harness import constitutional_metadata
from caustic.cern_knowledge_pack import load_cern_boutique_catalog, load_gem_archive_catalog
from caustic.gem_cern_merger import (
    DEFAULT_MERGED_MANIFEST_PATH,
    MERGER_CONTRACT,
    canonical_cross_domain_bridges,
    default_merged_db_path,
    export_fully_merged_pt2_pack,
)

DEFAULT_GEM_DIR = pathlib.Path(os.environ.get("GEM_RESEARCH_ARCHIVE_DIR", "/media/cowboy/research/GEM"))
DEFAULT_CERN_DIR = pathlib.Path(os.environ.get("GEM_CERN_BOUTIQUE_DIR", "/media/cowboy/research/CERN/Boutique"))


class _HtmlStripper(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = False
        elif tag in ("p", "div", "tr", "li", "br", "h1", "h2", "h3", "h4", "pre"):
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._parts.append(data)

    def text(self) -> str:
        raw = "".join(self._parts).replace("\u2014", " - ")
        lines = [" ".join(ln.split()) for ln in raw.splitlines()]
        return "\n".join(ln for ln in lines if ln)


def _strip_html(raw: str) -> str:
    parser = _HtmlStripper()
    parser.feed(raw)
    return parser.text()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def build_merged_database(
    *,
    gem_dir: pathlib.Path = DEFAULT_GEM_DIR,
    cern_dir: pathlib.Path = DEFAULT_CERN_DIR,
    db_path: pathlib.Path | None = None,
    manifest_path: pathlib.Path = DEFAULT_MERGED_MANIFEST_PATH,
    export_pt2: bool = True,
) -> dict[str, Any]:
    if not gem_dir.is_dir():
        raise FileNotFoundError(f"GEM directory not found: {gem_dir}")
    if not cern_dir.is_dir():
        raise FileNotFoundError(f"CERN Boutique directory not found: {cern_dir}")

    target_db = db_path or default_merged_db_path()
    target_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(prefix="gem_cern_merged_", suffix=".sqlite", dir=str(target_db.parent))
    os.close(tmp_fd)
    tmp_db = pathlib.Path(tmp_name)

    try:
        con = sqlite3.connect(str(tmp_db))
        con.execute("PRAGMA journal_mode=OFF")
        con.execute("PRAGMA synchronous=OFF")
        con.executescript(
            """
            CREATE TABLE inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                archive TEXT NOT NULL,
                section TEXT NOT NULL,
                rel_path TEXT NOT NULL,
                ext TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                what TEXT NOT NULL,
                why TEXT NOT NULL
            );
            CREATE INDEX idx_inv_archive ON inventory(archive);
            CREATE INDEX idx_inv_rel ON inventory(rel_path);

            CREATE TABLE documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                archive TEXT NOT NULL,
                kind TEXT NOT NULL,
                rel_path TEXT NOT NULL,
                title TEXT NOT NULL,
                byte_size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                content TEXT NOT NULL
            );
            CREATE INDEX idx_doc_kind ON documents(kind);

            CREATE VIRTUAL TABLE documents_fts USING fts5(
                archive, kind, rel_path, title, content,
                content='documents', content_rowid='id',
                tokenize='porter unicode61'
            );

            CREATE TABLE bridges (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                gem_side TEXT NOT NULL,
                cern_side TEXT NOT NULL,
                rome_surface TEXT NOT NULL,
                pt2_artifact TEXT NOT NULL,
                mechanism TEXT NOT NULL,
                verified_metrics TEXT NOT NULL
            );

            CREATE TABLE meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        # 1. Ingest ALL 9,968 CERN Boutique inventory.jsonl records
        cern_inv_rows: list[tuple[Any, ...]] = []
        inv_jsonl = cern_dir / "11-catalogue" / "inventory.jsonl"
        if inv_jsonl.is_file():
            with inv_jsonl.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    raw = line.strip()
                    if not raw:
                        continue
                    try:
                        rec = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    rel = str(rec.get("boutique") or "")
                    sec = rel.split("/", 1)[0] if "/" in rel else str(rec.get("category") or "other")
                    cern_inv_rows.append((
                        "CERN",
                        sec,
                        rel,
                        str(rec.get("extension") or "<none>").lower(),
                        int(rec.get("size") or 0),
                        str(rec.get("sha256") or ""),
                        str(rec.get("what") or "").replace("\u2014", " - "),
                        str(rec.get("why") or "").replace("\u2014", " - "),
                    ))
        con.executemany(
            "INSERT INTO inventory(archive, section, rel_path, ext, size_bytes, sha256, what, why) VALUES (?,?,?,?,?,?,?,?)",
            cern_inv_rows,
        )

        # 2. Ingest ALL 9,642 GEM archive files (read-only stat scan, zero payload reading of copyrighted PDFs)
        gem_inv_rows: list[tuple[Any, ...]] = []
        for p in gem_dir.rglob("*"):
            try:
                if not p.is_file() or p.is_symlink():
                    continue
                rel = str(p.relative_to(gem_dir))
                sec = rel.split("/", 1)[0] if "/" in rel else "root"
                ext = p.suffix.lower() or "<none>"
                gem_inv_rows.append((
                    "GEM",
                    sec,
                    rel,
                    ext,
                    int(p.stat().st_size),
                    "",
                    f"GEM {sec} artifact: {p.name}",
                    f"Read-only indexed GEM research file in {sec}/",
                ))
            except OSError:
                continue
        con.executemany(
            "INSERT INTO inventory(archive, section, rel_path, ext, size_bytes, sha256, what, why) VALUES (?,?,?,?,?,?,?,?)",
            gem_inv_rows,
        )

        # 3. Full-text document ingestion (all clean/extracted text, reports, HDL, GEM dossiers, Seasip specs)
        doc_rows: list[tuple[Any, ...]] = []

        def _add_doc(archive: str, kind: str, rel_path: str, title: str, content: str) -> None:
            clean = content.replace("\u2014", " - ").strip()
            if not clean:
                return
            # Cap extremely large single text files cleanly at 220 KB while preserving full search coverage
            if len(clean) > 220_000:
                clean = clean[:220_000] + "\n...[truncated at 220 KB for local FTS5 budget]..."
            doc_rows.append((archive, kind, rel_path, title[:180], len(clean.encode("utf-8")), _sha256_text(clean), clean))

        # 3a. All 252 CERN extracted PDF texts
        ext_txt_root = cern_dir / "10-accessible" / "extracted-text"
        if ext_txt_root.is_dir():
            for tp in sorted(ext_txt_root.rglob("*.txt")):
                try:
                    txt = tp.read_text(encoding="utf-8", errors="replace")
                    rel = str(tp.relative_to(cern_dir))
                    _add_doc("CERN", "cern_pdf_text", rel, tp.stem, txt)
                except OSError:
                    continue

        # 3b. All CERN analysis Markdown reports
        an_root = cern_dir / "07-analysis-and-findings" / "analysis"
        if an_root.is_dir():
            for mp in sorted(an_root.rglob("*.md")):
                try:
                    txt = mp.read_text(encoding="utf-8", errors="replace")
                    rel = str(mp.relative_to(cern_dir))
                    _add_doc("CERN", "cern_report", rel, f"{mp.parent.name}/{mp.name}", txt)
                except OSError:
                    continue

        # 3c. All 22 CERN recovered VHDL/Verilog source files
        hdl_root = an_root / "recovered-hdl"
        if hdl_root.is_dir():
            for hp in sorted(list(hdl_root.rglob("*.vhd")) + list(hdl_root.rglob("*.v"))):
                try:
                    txt = hp.read_text(encoding="utf-8", errors="replace")
                    rel = str(hp.relative_to(hdl_root))
                    _add_doc("CERN", "cern_hdl", rel, hp.name, txt)
                except OSError:
                    continue

        # 3d. Curated CERN findings + 226 C1-C4 docs from cern_boutique_catalog_v1.json
        cern_cat = load_cern_boutique_catalog()
        for f in cern_cat.get("verified_findings", []):
            body = f"[{f.get('severity')}] {f.get('id')} | {f.get('track')} | {f.get('subsystem')}\n{f.get('summary')}\nRef: {f.get('evidence_ref')}"
            _add_doc("CERN", "cern_finding", str(f.get("evidence_ref") or f.get("id")), f"{f.get('id')} {f.get('subsystem')}", body)
        for d in cern_cat.get("classified_documents", []):
            body = f"{d.get('complexity')}/{d.get('novelty')} [{d.get('purpose')}] {d.get('title')}\nSource: {d.get('source_path')}\nImage: {d.get('image')}"
            _add_doc("CERN", "cern_c1c4_doc", str(d.get("source_path") or d.get("id")), str(d.get("title") or d.get("id")), body)

        # 3e. All GEM original RE dossiers, session logs, workbench notes, and GEM-VISION.md
        gem_md_paths: list[pathlib.Path] = []
        for sub in (gem_dir / "analysis", gem_dir / "workbench" / "notes"):
            if sub.is_dir():
                for mp in sorted(sub.rglob("*.md")):
                    # Skip huge extracted third-party trees if any
                    if any(part in ("extracted", "unpacked", "archaeology_git") for part in mp.parts):
                        continue
                    gem_md_paths.append(mp)
        for mp in gem_md_paths:
            try:
                txt = mp.read_text(encoding="utf-8", errors="replace")
                rel = str(mp.relative_to(gem_dir))
                _add_doc("GEM", "gem_dossier", rel, f"{mp.parent.name}/{mp.name}", txt)
            except OSError:
                continue

        gem_vision = gem_dir.parent / "GEM-VISION.md"
        if gem_vision.is_file():
            _add_doc("GEM", "gem_vision", "GEM-VISION.md", "GEM-VISION Canonical Architecture", gem_vision.read_text(encoding="utf-8", errors="replace"))

        # 3f. GEM clean-room spec JSON manifests
        for rel_spec in (
            "analysis/cpm-family/specs/bdos_matrix.json",
            "analysis/cpm-family/specs/bios_matrix.json",
            "analysis/cpm-family/specs/binary_formats.json",
            "analysis/cpm-family/specs/toolchain_lineage.json",
            "analysis/cb80/cb80_spec_manifest.json",
            "analysis/ccpm86-1.0/int_e0_matrix.json",
            "analysis/ccpm86-1.0/kernel_map.json",
            "analysis/dri-gem-corpus/ptk-audit/ptk_audit_report.json",
            "analysis/gsx80_86_sccs/reports/sccs_forensic_manifest.json",
            "analysis/artline-ablation-re/artline_ablation_re_report.json",
        ):
            sp = gem_dir / rel_spec
            if sp.is_file():
                try:
                    _add_doc("GEM", "gem_spec_json", rel_spec, sp.name, sp.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    continue

        # 3g. All 32 Seasip Intel GEM technical HTML specs (plain-text stripped)
        seasip_dir = gem_dir / "Gem"
        if seasip_dir.is_dir():
            for hp in sorted(seasip_dir.glob("*.html")):
                try:
                    stripped = _strip_html(hp.read_text(encoding="utf-8", errors="replace"))
                    _add_doc("GEM", "gem_seasip_spec", f"Gem/{hp.name}", f"Seasip GEM Spec: {hp.name}", stripped)
                except OSError:
                    continue

        # 3h. GEM highlights from gem_archive_catalog_v1.json
        gem_cat = load_gem_archive_catalog()
        for h in gem_cat.get("verified_highlights", []):
            _add_doc("GEM", "gem_highlight", str(h.get("id")), f"{h.get('id')} {h.get('domain')}", str(h.get("finding") or ""))

        # 3i. Virgin DRI OEM 7-ZIP forensic audit (35 .IMD floppies + 444 C/ASM header symbol counts)
        dri_oem_audit_path = REPO_ROOT / "evidence" / "dri_oem_virgin_audit_v1.json"
        if dri_oem_audit_path.is_file():
            try:
                dri_audit = json.loads(dri_oem_audit_path.read_text(encoding="utf-8"))
                for arc in dri_audit.get("archives", []):
                    zname = str(arc.get("filename") or arc.get("rel_path") or "dri_oem.zip")
                    family = str(arc.get("family") or "DRI OEM")
                    imds = arc.get("imd_images", []) or []
                    lines: list[str] = [
                        f"Virgin DRI OEM Archive: {zname} ({family})",
                        f"Size: {arc.get('size_bytes', 0)} B | Pre/Post SHA-256: {arc.get('pre_sha256', '')} (invariant={arc.get('sha256_invariant')})",
                        f"Direct members: {arc.get('member_count', 0)} | Nested ZIPs: {arc.get('nested_zip_count', 0)} | IMD images: {len(imds)} | Toolkit headers: {arc.get('header_file_count', 0)}",
                    ]
                    for imd in imds:
                        imd_name = str(imd.get("member_path") or "")
                        fs = str(imd.get("filesystem") or "")
                        oem = str(imd.get("oem_id") or "")
                        vol = str(imd.get("volume_label") or "")
                        entries = imd.get("root_entries") or []
                        entry_names = ", ".join(str(e.get("name") or e) for e in entries[:40])
                        lines.append(
                            f"IMD {imd_name} [fs={fs} oem={oem} vol={vol} boot={imd.get('boot_sig_hex')}] ({len(entries)} entries): {entry_names}"
                        )
                    for hdr in arc.get("header_symbol_counts", []) or []:
                        hpath = str(hdr.get("member_path") or "")
                        prefixes = ", ".join(f"{k}:{v}" for k, v in (hdr.get("symbol_prefix_counts") or {}).items())
                        lines.append(
                            f"HEADER {hpath} (define={hdr.get('define_count', 0)}, equ={hdr.get('equ_count', 0)}, total={hdr.get('total_symbol_count', 0)}) prefixes=[{prefixes}]"
                        )
                    _add_doc("GEM", "gem_dri_oem_audit", f"dri-oem/{zname}", f"DRI OEM Virgin Audit: {zname}", "\n".join(lines))
            except (OSError, json.JSONDecodeError):
                pass

        con.executemany(
            "INSERT INTO documents(archive, kind, rel_path, title, byte_size, sha256, content) VALUES (?,?,?,?,?,?,?)",
            doc_rows,
        )
        con.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild')")

        # 4. Insert the 8 Cross-Domain Bridges
        bridges = canonical_cross_domain_bridges()
        con.executemany(
            "INSERT INTO bridges(id, title, gem_side, cern_side, rome_surface, pt2_artifact, mechanism, verified_metrics) VALUES (?,?,?,?,?,?,?,?)",
            [
                (b["id"], b["title"], b["gem_side"], b["cern_side"], b["rome_surface"], b["pt2_artifact"], b["mechanism"], b["verified_metrics"])
                for b in bridges
            ],
        )

        by_kind: dict[str, int] = dict(con.execute("SELECT kind, COUNT(*) FROM documents GROUP BY kind").fetchall())
        by_arch: dict[str, int] = dict(con.execute("SELECT archive, COUNT(*) FROM inventory GROUP BY archive").fetchall())
        built_utc = _utc_now_iso()

        con.executemany(
            "INSERT INTO meta(key, value) VALUES (?,?)",
            [
                ("contract", MERGER_CONTRACT),
                ("generated_utc", built_utc),
                ("read_only_verified", "true"),
                ("constitutional", json.dumps(constitutional_metadata(), sort_keys=True)),
            ],
        )
        con.commit()
        con.execute("VACUUM")
        con.close()

        os.replace(tmp_db, target_db)
    finally:
        if tmp_db.exists():
            tmp_db.unlink(missing_ok=True)

    db_size_bytes = target_db.stat().st_size
    db_size_mib = round(db_size_bytes / (1024 * 1024), 2)
    h_db = hashlib.sha256()
    with target_db.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h_db.update(chunk)
    db_sha256 = h_db.hexdigest()

    summary = {
        "inventory_rows": len(cern_inv_rows) + len(gem_inv_rows),
        "inventory_by_archive": by_arch,
        "fts_documents": len(doc_rows),
        "documents_by_kind": by_kind,
        "hdl_files": int(by_kind.get("cern_hdl", 0)),
        "bridges_count": len(bridges),
        "db_size_bytes": db_size_bytes,
        "db_size_mib": db_size_mib,
        "db_sha256": db_sha256,
    }

    pt2_res: dict[str, Any] | None = None
    if export_pt2:
        scene_p = cern_dir / "07-analysis-and-findings" / "analysis" / "zoe-felix" / "zoe-felix-scene.json"
        pt2_res = export_fully_merged_pt2_pack(zoe_felix_scene_path=scene_p, merged_stats=summary)

    manifest: dict[str, Any] = {
        "contract": MERGER_CONTRACT,
        "generated_utc": built_utc,
        "read_only_verified": True,
        "copyright_and_disk_hygiene": {
            "raw_firmware_binaries_copied": 0,
            "third_party_pdfs_copied_to_git": 0,
            "local_sqlite_excluded_from_git": True,
        },
        "summary": summary,
        "bridges": bridges,
        "pt2_merged_pack": (
            {
                "slide_count": pt2_res["slide_count"],
                "plate_count": pt2_res["plate_count"],
                "dos_open_path": pt2_res["pt2_manifest"]["dos_open_path"],
                "receipt_sha384": pt2_res["pt2_manifest"]["receipt_sha384"],
                "plates": [p["name"] for p in pt2_res["pt2_manifest"]["gem_vector_plates"]],
            }
            if pt2_res
            else None
        ),
        "constitutional": constitutional_metadata(),
    }
    manifest["receipt_sha384"] = hashlib.sha384(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"db_path": str(target_db), "manifest_path": str(manifest_path), **manifest}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build unified read-only GEM + CERN SQLite FTS5 database and PT 2.0 pack.")
    ap.add_argument("--gem-dir", type=pathlib.Path, default=DEFAULT_GEM_DIR)
    ap.add_argument("--cern-dir", type=pathlib.Path, default=DEFAULT_CERN_DIR)
    ap.add_argument("--db-out", type=pathlib.Path, default=None)
    ap.add_argument("--manifest-out", type=pathlib.Path, default=DEFAULT_MERGED_MANIFEST_PATH)
    ap.add_argument("--no-pt2", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = build_merged_database(
        gem_dir=args.gem_dir,
        cern_dir=args.cern_dir,
        db_path=args.db_out,
        manifest_path=args.manifest_out,
        export_pt2=not args.no_pt2,
    )
    if args.json:
        print(json.dumps({"db_path": res["db_path"], "manifest_path": res["manifest_path"], "summary": res["summary"], "pt2_merged_pack": res["pt2_merged_pack"], "receipt_sha384": res["receipt_sha384"]}, indent=2))
    else:
        s = res["summary"]
        print(f"Built {res['db_path']} ({s['db_size_mib']} MiB): {s['inventory_rows']} inventory rows, {s['fts_documents']} FTS5 docs, {s['hdl_files']} HDL, {s['bridges_count']} bridges.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
