#!/usr/bin/env python3
"""Safe read-only extractor, deduplicator, and SHA-256/SHA-384 sealer for
/media/cowboy/research/GEM/DigitalResearch/GEM/{3inch,5inch}.

Extracts the 40 unanalyzed non-Artline ZIP archives into an analysis directory,
cross-references the 11 already-analyzed Artline ZIPs without duplicating
analysis/artline-ablation-re, verifies path-traversal safety, writes
SHA256SUMS.source_zips for source immutability checks, and produces
corpus_manifest.json plus 3inch_vs_5inch_diff.md.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import struct
import zipfile
from pathlib import Path, PurePosixPath

SOURCE_ROOT = Path("/media/cowboy/research/GEM/DigitalResearch/GEM")
DEFAULT_OUT = Path("/media/cowboy/research/GEM/analysis/dri-gem-corpus")
PRIOR_ARTLINE_REPORT = Path(
    "/media/cowboy/research/GEM/analysis/artline-ablation-re/artline_ablation_re_report.json"
)

ARTLINE_ZIPS = frozenset({
    "ARL10_1.ZIP", "ARL10_2.ZIP", "ARL10_3.ZIP",
    "ARLAFF_1.ZIP", "ARLAFF_2.ZIP",
    "ARTL2_1.ZIP", "ARTL2_2.ZIP", "ARTL2_3.ZIP",
    "ARTL2_4.ZIP", "ARTL2_5.ZIP", "ARTL2_S.ZIP",
})


def family_of(sub: str, zname: str) -> str:
    n = zname.upper()
    if n in ARTLINE_ZIPS:
        return "Artline_1_2"
    if n.startswith("GEM11_"):
        return "GEM_1.1"
    if n.startswith("GEM31_"):
        return f"GEM_3.1_{sub}"
    if n.startswith("PTK11_"):
        return "PTK_1.1"
    if n.startswith("GEM3PTK"):
        return "GEM3_PTK_3.1"
    if n.startswith("RCS20_"):
        return "RCS_2.0"
    if n.startswith("DRPLU20"):
        return "Draw_Plus_2.0"
    if n.startswith("DRWART_"):
        return "Draw_Art_Library"
    if n.startswith("DTPUB_"):
        return "Desktop_Publisher_2.0"
    if n.startswith(("FWFONTS", "FWINST", "FONTW")):
        return f"Fontware_{sub}"
    if n.startswith("GEMPAI20"):
        return "GEM_Paint_2.0"
    if n.startswith("GRA10"):
        return "GEM_Graph_1.0"
    if n.startswith("WRDCHA10"):
        return "GEM_WordChart_1.0"
    if n.startswith("GEM1W_"):
        return "GEM_1stWordPlus_2.0"
    return f"Other_{n}"


def safe_relpath(member_name: str) -> PurePosixPath:
    norm = member_name.replace("\\", "/").lstrip("/")
    p = PurePosixPath(norm)
    parts = [part for part in p.parts if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError(f"unsafe archive member path: {member_name!r}")
    return PurePosixPath(*parts)


def classify_bytes(data: bytes, ext: str) -> str:
    if len(data) >= 0x40 and data[:2] in (b"MZ", b"ZM"):
        return "MZ"
    if len(data) >= 16 and data[:8] == b"\x9c\x55\x56\x8c\xcd\x83\xc5\x10":
        return "DRI_PACKED_COM"
    if ext == ".exe" and len(data) >= 6 and data[:2] == b"\x7e\x63":
        return "FONTWARE_7E63"
    if ext == ".pat":
        return "GEM_PAT"
    if len(data) >= 24 and data[:2] == b"\xff\xff":
        hlen = struct.unpack_from("<H", data, 2)[0]
        if 12 <= hlen <= 64:
            return "GEM_METAFILE"
    if ext == ".img" and len(data) >= 16:
        ver, hlen = struct.unpack_from(">HH", data, 0)
        if ver == 1 and 8 <= hlen <= 64:
            return "GEM_IMG"
    if ext in (".fnt", ".vga", ".ega", ".cga", ".elq", ".eps") and len(data) >= 88:
        fid, pts = struct.unpack_from("<HH", data, 0)
        if 1 <= fid <= 512 and 4 <= pts <= 144:
            return "GEM_GDOS_FONT"
    if ext == ".rsc" and len(data) >= 36:
        return "GEM_RSC"
    if ext == ".icn" and len(data) >= 32:
        return "GEM_ICN"
    if ext == ".bco" and data[:2] == b"F1":
        return "BITSTREAM_BCO"
    if ext == ".bez":
        return "BITSTREAM_BEZ"
    if ext == ".csd" and data[:4] == b"$CSD":
        return "BITSTREAM_CSD"
    if ext in (".tdf", ".ddf", ".fdf"):
        return f"BITSTREAM_{ext[1:].upper()}"
    if ext == ".grf":
        return "GEM_GRAPH_GRF"
    if ext == ".map":
        return "GEM_GRAPH_MAP"
    if ext == ".wks":
        return "LOTUS_WKS"
    if ext == ".wch":
        return "GEM_WORDCHART_WCH"
    if ext == ".wid":
        return "GEM_DTP_WID"
    if ext == ".gwd":
        return "GEM_DTP_GWD"
    if ext == ".stl":
        return "GEM_DTP_STL"
    if ext in (".doc", ".fax", ".let", ".mem") and data[:1] == b"\x1f":
        return "GEM_1STWORD_DOC"
    if ext in (".inf", ".cpm") and data[:2] in (b"#E", b"#a", b"#W"):
        return "GEM_DESKTOP_INF"
    if ext == ".atm":
        return "GEM_PRINTER_ATM"
    if ext == ".pre" and (b"%!" in data[:128] or data[:2] == b"%%" or data[:2] == b"% "):
        return "POSTSCRIPT_PRE"
    if data[:8] == b"GST-CFG:":
        return "GST_OUTPUT_CFG"
    if data[:11] == b"!!!!OPTIONS":
        return "GEM_OPTIONS"
    if ext == ".sys" and data[:2].isdigit():
        return "GEM_ASSIGN_SYS"
    if ext in (".c", ".h", ".a86", ".asm", ".src", ".hdr", ".dfn", ".rsh", ".def"):
        return "SOURCE_CODE"
    if ext in (".msc", ".tc", ".hc", ".bat", ".inp", ".cnf", ".ini", ".txt", ".asc", ".me", ".doc"):
        return "TEXT_OR_BUILD"
    if ext in (".lib", ".cmm", ".sep", ".obj"):
        return "COMPILER_LIB"
    return "OTHER"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_3inch_5inch_diff(records: list[dict], out_md: Path) -> dict:
    groups = [
        ("GEM/3 Release 3.1", "GEM_3.1_3inch", "GEM_3.1_5inch"),
        ("Bitstream Fontware 1.0/1.2", "Fontware_3inch", "Fontware_5inch"),
    ]
    lines = [
        "# 3.5-Inch vs 5.25-Inch Distribution Diff (Digital Research GEM Corpus)",
        "",
        "Byte-exact SHA-256 comparison across matching product distributions in `3inch/` and `5inch/`.",
        "",
    ]
    diff_summary = {}
    for title, fam3, fam5 in groups:
        r3 = [r for r in records if r["family"] == fam3]
        r5 = [r for r in records if r["family"] == fam5]
        by_sha3 = collections.defaultdict(list)
        by_sha5 = collections.defaultdict(list)
        by_name3 = {}
        by_name5 = {}
        for r in r3:
            by_sha3[r["sha256"]].append(r)
            by_name3[r["member"].lower()] = r
        for r in r5:
            by_sha5[r["sha256"]].append(r)
            by_name5[r["member"].lower()] = r

        shared_shas = set(by_sha3) & set(by_sha5)
        only3_shas = set(by_sha3) - set(by_sha5)
        only5_shas = set(by_sha5) - set(by_sha3)

        same_name_diff_bytes = []
        only3_names = []
        only5_names = []
        for nm, rec3 in sorted(by_name3.items()):
            rec5 = by_name5.get(nm)
            if rec5 is None:
                only3_names.append((rec3["zip"], rec3["member"], rec3["size"], rec3["sha256"][:12]))
            elif rec3["sha256"] != rec5["sha256"]:
                same_name_diff_bytes.append((
                    nm,
                    f"{rec3['zip']}:{rec3['member']}", rec3["size"], rec3["sha256"][:12],
                    f"{rec5['zip']}:{rec5['member']}", rec5["size"], rec5["sha256"][:12],
                ))
        for nm, rec5 in sorted(by_name5.items()):
            if nm not in by_name3:
                only5_names.append((rec5["zip"], rec5["member"], rec5["size"], rec5["sha256"][:12]))

        diff_summary[title] = {
            "files_3inch": len(r3),
            "files_5inch": len(r5),
            "unique_sha_3inch": len(by_sha3),
            "unique_sha_5inch": len(by_sha5),
            "shared_exact_shas": len(shared_shas),
            "only_3inch_shas": len(only3_shas),
            "only_5inch_shas": len(only5_shas),
            "same_name_diff_bytes": len(same_name_diff_bytes),
            "only_3inch_names": len(only3_names),
            "only_5inch_names": len(only5_names),
        }

        lines += [
            f"## {title}",
            "",
            f"- `3inch`: **{len(r3)}** files (`{len(by_sha3)}` unique SHA-256)",
            f"- `5inch`: **{len(r5)}** files (`{len(by_sha5)}` unique SHA-256)",
            f"- Exact byte-for-byte SHA-256 matches: **{len(shared_shas)}**",
            f"- Same filename with differing bytes: **{len(same_name_diff_bytes)}**",
            f"- Filenames unique to `3inch`: **{len(only3_names)}** | unique to `5inch`: **{len(only5_names)}**",
            "",
        ]
        if same_name_diff_bytes:
            lines += [
                "### Same Filename, Different Bytes",
                "",
                "| Member | 3inch Source | 3inch Size | 3inch SHA256 | 5inch Source | 5inch Size | 5inch SHA256 |",
                "| :--- | :--- | ---: | :--- | :--- | ---: | :--- |",
            ]
            for nm, s3, z3, h3, s5, z5, h5 in same_name_diff_bytes:
                lines.append(f"| `{nm}` | `{s3}` | {z3} | `{h3}` | `{s5}` | {z5} | `{h5}` |")
            lines.append("")
        if only3_names:
            lines += ["### Present Only in `3inch`", ""]
            for z, m, sz, h in only3_names:
                lines.append(f"- `{z}:{m}` ({sz} B, `{h}`)")
            lines.append("")
        if only5_names:
            lines += ["### Present Only in `5inch`", ""]
            for z, m, sz, h in only5_names:
                lines.append(f"- `{z}:{m}` ({sz} B, `{h}`)")
            lines.append("")

    out_md.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return diff_summary


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract and catalog DRI GEM 3inch/5inch corpus.")
    ap.add_argument("--source", type=Path, default=SOURCE_ROOT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    out = args.out
    extracted_root = out / "extracted"
    extracted_root.mkdir(parents=True, exist_ok=True)

    source_sums = []
    records = []
    zip_summaries = []
    sha_to_refs = collections.defaultdict(list)
    format_counts = collections.Counter()
    family_counts = collections.Counter()

    for sub in ("3inch", "5inch"):
        sub_dir = args.source / sub
        for zpath in sorted(sub_dir.glob("*.ZIP")):
            zsha = sha256_file(zpath)
            source_sums.append(f"{zsha}  {zpath}")
            fam = family_of(sub, zpath.name)
            is_artline = zpath.name.upper() in ARTLINE_ZIPS
            z_count = 0
            z_bytes = 0
            with zipfile.ZipFile(zpath, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel = safe_relpath(info.filename)
                    data = zf.read(info)
                    s256 = hashlib.sha256(data).hexdigest()
                    s384 = hashlib.sha384(data).hexdigest()
                    ext = Path(rel.name).suffix.lower() or "<none>"
                    fclass = classify_bytes(data, ext)

                    ext_disk_path = None
                    if not is_artline:
                        dst = extracted_root / sub / zpath.stem / Path(*rel.parts)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        dst.write_bytes(data)
                        ext_disk_path = str(dst)

                    ref = f"{sub}/{zpath.name}:{rel.as_posix()}"
                    rec = {
                        "sub": sub,
                        "zip": zpath.name,
                        "zip_sha256": zsha,
                        "family": fam,
                        "prior_artline_dossier": is_artline,
                        "member": rel.as_posix(),
                        "ext": ext,
                        "size": len(data),
                        "sha256": s256,
                        "sha384": s384,
                        "header_hex": data[:16].hex(),
                        "format_class": fclass,
                        "extracted_path": ext_disk_path,
                    }
                    records.append(rec)
                    sha_to_refs[s256].append(ref)
                    if not is_artline:
                        format_counts[fclass] += 1
                    family_counts[fam] += 1
                    z_count += 1
                    z_bytes += len(data)
            zip_summaries.append({
                "sub": sub,
                "zip": zpath.name,
                "family": fam,
                "prior_artline_dossier": is_artline,
                "zip_size": zpath.stat().st_size,
                "zip_sha256": zsha,
                "member_count": z_count,
                "uncompressed_bytes": z_bytes,
            })

    (out / "SHA256SUMS.source_zips").write_text("\n".join(source_sums) + "\n", encoding="utf-8")
    diff_summary = build_3inch_5inch_diff(records, out / "3inch_vs_5inch_diff.md")

    non_art = [r for r in records if not r["prior_artline_dossier"]]
    non_art_shas = {r["sha256"] for r in non_art}
    cross_3_5 = [
        h for h, refs in sha_to_refs.items()
        if any(x.startswith("3inch/") for x in refs) and any(x.startswith("5inch/") for x in refs)
    ]

    manifest = {
        "source_root": str(args.source),
        "prior_artline_report": str(PRIOR_ARTLINE_REPORT),
        "totals": {
            "source_zips": len(zip_summaries),
            "extracted_zips": sum(1 for z in zip_summaries if not z["prior_artline_dossier"]),
            "skipped_artline_zips": sum(1 for z in zip_summaries if z["prior_artline_dossier"]),
            "total_archived_files": len(records),
            "extracted_non_artline_files": len(non_art),
            "unique_sha256_all": len(sha_to_refs),
            "unique_sha256_non_artline": len(non_art_shas),
            "cross_3inch_5inch_exact_sha256": len(cross_3_5),
        },
        "format_counts_non_artline": dict(format_counts.most_common()),
        "family_counts": dict(sorted(family_counts.items())),
        "diff_3inch_vs_5inch": diff_summary,
        "zips": zip_summaries,
        "files": records,
    }
    (out / "corpus_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest["totals"], indent=2))
    print("FORMAT_COUNTS:", json.dumps(manifest["format_counts_non_artline"], indent=2))
    print("DIFF_SUMMARY:", json.dumps(diff_summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
