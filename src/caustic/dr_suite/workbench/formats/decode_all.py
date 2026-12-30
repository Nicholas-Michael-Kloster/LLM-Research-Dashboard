#!/usr/bin/env python3
"""Batch runner for all 14 Digital Research GEM binary and config format decoders."""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS_DIR))

import gemrsc
from formats import fontware_formats, gem_app_formats, gem_font, gem_img_pat, gem_metafile

DEFAULT_MANIFEST = Path("/media/cowboy/research/GEM/analysis/dri-gem-corpus/corpus_manifest.json")
DEFAULT_OUT = Path("/media/cowboy/research/GEM/analysis/dri-gem-corpus/formats")


def decode_record(rec: dict) -> dict | None:
    path = Path(rec["extracted_path"])
    data = path.read_bytes()
    fc = rec["format_class"]
    name_lo = path.name.lower()

    if fc == "GEM_METAFILE":
        return gem_metafile.decode_gem_metafile(data)
    if fc == "GEM_GDOS_FONT":
        return gem_font.decode_gem_font(data)
    if fc == "GEM_IMG":
        return gem_img_pat.decode_gem_img(data)
    if fc == "GEM_PAT":
        return gem_img_pat.decode_gem_pat(data)
    if fc == "GEM_ICN":
        return gem_img_pat.decode_gem_icn(data)
    if fc == "GEM_RSC":
        r = gemrsc.Rsc(data)
        trees = r.trees()
        frstr = r.free_strings()
        return {
            "format": "GEM_RSC",
            "size": len(data),
            "vrsn": r.vrsn,
            "ntree": r.ntree,
            "nobs": r.nobs,
            "nted": r.nted,
            "nib": r.nib,
            "nbb": r.nbb,
            "nstring": r.nstring,
            "nimages": r.nimages,
            "rssize": r.rssize,
            "sample_free_strings": frstr[:8],
            "iconblk_count": sum(1 for t in trees for o in t["objects"] if "iconblk" in o),
            "bitblk_count": sum(1 for t in trees for o in t["objects"] if "bitblk" in o),
        }
    if fc == "BITSTREAM_BCO":
        return fontware_formats.decode_bco(data)
    if fc == "BITSTREAM_BEZ":
        return fontware_formats.decode_bez(data)
    if fc == "BITSTREAM_CSD":
        return fontware_formats.decode_csd(data)
    if fc in ("BITSTREAM_TDF", "BITSTREAM_DDF", "BITSTREAM_FDF"):
        return fontware_formats.decode_kv_descriptor(data, fc)
    if fc == "GEM_GRAPH_GRF":
        return gem_app_formats.decode_grf(data)
    if fc == "GEM_GRAPH_MAP":
        return gem_app_formats.decode_map(data)
    if fc == "LOTUS_WKS":
        return gem_app_formats.decode_wks(data)
    if fc == "GEM_WORDCHART_WCH":
        return gem_app_formats.decode_wch(data)
    if fc == "GEM_DTP_WID":
        return gem_app_formats.decode_wid(data)
    if fc in ("GEM_DTP_GWD", "GEM_DTP_STL"):
        return gem_app_formats.decode_gwd_or_stl(data, fc)
    if fc == "GEM_1STWORD_DOC":
        return gem_app_formats.decode_1stword(data)
    if fc == "GEM_DESKTOP_INF":
        return gem_app_formats.decode_desktop_inf(data)
    if fc == "GEM_PRINTER_ATM":
        return gem_app_formats.decode_atm(data)
    if fc == "POSTSCRIPT_PRE":
        return gem_app_formats.decode_postscript_pre(data)
    if fc in ("GEM_ASSIGN_SYS", "GST_OUTPUT_CFG", "GEM_OPTIONS"):
        return gem_app_formats.decode_misc_config(data, fc)
    if name_lo == "publishr.msg":
        return gem_app_formats.decode_publishr_msg(data)
    return None


def main() -> int:
    manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    out_dir = DEFAULT_OUT
    out_dir.mkdir(parents=True, exist_ok=True)

    by_format: dict[str, list[dict]] = collections.defaultdict(list)
    errors: list[dict] = []
    seen_sha: set[str] = set()
    total_decoded = 0
    unique_decoded = 0

    for rec in manifest["files"]:
        if rec["prior_artline_dossier"] or not rec.get("extracted_path"):
            continue
        try:
            decoded = decode_record(rec)
        except Exception as exc:
            errors.append({
                "ref": f"{rec['sub']}/{rec['zip']}:{rec['member']}",
                "format_class": rec["format_class"],
                "error": str(exc),
            })
            continue
        if decoded is None:
            continue
        total_decoded += 1
        is_uniq = rec["sha256"] not in seen_sha
        seen_sha.add(rec["sha256"])
        if is_uniq:
            unique_decoded += 1
        entry = {
            "ref": f"{rec['sub']}/{rec['zip']}:{rec['member']}",
            "family": rec["family"],
            "sha256": rec["sha256"],
            "unique_first_seen": is_uniq,
            **decoded,
        }
        by_format[decoded["format"]].append(entry)

    # Write per-format JSON details and overall summary
    summary_counts = {}
    for fmt, items in sorted(by_format.items()):
        (out_dir / f"{fmt.lower()}.json").write_text(json.dumps(items, indent=1), encoding="utf-8")
        summary_counts[fmt] = {
            "total_instances": len(items),
            "unique_sha256": sum(1 for x in items if x["unique_first_seen"]),
        }

    # Aggregate highlights
    metafiles = by_format.get("GEM_METAFILE", [])
    fonts = by_format.get("GEM_GDOS_FONT", [])
    imgs = by_format.get("GEM_IMG", []) + by_format.get("GEM_XIMG", [])
    rscs = by_format.get("GEM_RSC", [])

    highlights = {
        "gem_metafile_versions": dict(collections.Counter(m["version"] for m in metafiles)),
        "gem_metafile_truncated": sum(1 for m in metafiles if m["truncated"]),
        "gem_font_faces": sorted({f["face_name"] for f in fonts}),
        "gem_font_point_sizes": sorted({f["point_size"] for f in fonts}),
        "gem_font_in_bounds": sum(1 for f in fonts if f["char_table_in_bounds"] and f["bitmap_in_bounds"]),
        "gem_img_rle_complete": sum(1 for im in imgs if im["rle"]["complete"]),
        "gem_rsc_total_trees": sum(r["ntree"] for r in rscs if r["unique_first_seen"]),
        "gem_rsc_total_objects": sum(r["nobs"] for r in rscs if r["unique_first_seen"]),
        "gem_rsc_total_iconblks": sum(r["iconblk_count"] for r in rscs if r["unique_first_seen"]),
        "bitstream_bco_faces": sorted({b["typeface_name"] for b in by_format.get("BITSTREAM_BCO", [])}),
        "bitstream_bez_xor_preview": [
            {"ref": b["ref"], "xor": b["xor_key_hex"], "preview": b["decoded_header_preview"][:72]}
            for b in by_format.get("BITSTREAM_BEZ", []) if b["unique_first_seen"]
        ],
    }

    summary = {
        "total_decoded_instances": total_decoded,
        "unique_decoded_sha256": unique_decoded,
        "error_count": len(errors),
        "errors": errors,
        "by_format": summary_counts,
        "highlights": highlights,
    }
    (out_dir / "formats_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
