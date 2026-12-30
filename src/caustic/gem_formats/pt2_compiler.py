"""Authentic 1990 Digital Research GEM Presentation Team 2.0 (.PTP TLV + .PTS VDI v400) Compiler & Parser.

Byte-verified against authentic 1990 `SAMPLES/sample01.ptp/sample01.ptp` and `visual01.pts..visual11.pts`:
  - `.PTP` Manifest: Little-endian TLV stream (`u8 type, u16 len, payload`):
      0x00: b'PRESENTATION TEAM VERSION 2.0\\0' + <HHHH (2, slide_count, active_slide, 0)
      0x03: DOS path to .PTP (NUL-terminated)
      0x06: master background filename (b'VISUAL00.PTS\\0')
      0x05: template directory (b'C:\\\\PT\\\\PTAPP\\\\TEMPLATE\\\\\\0')
      0x08: 16-byte page extents (<HHhhhhHH = 15, 4, -8000, 5336, 8000, -5336, 2540, 1694)
      0x09: default graph file (b'GRAPH01.GRF\\0')
      0x02: (repeated per slide) NUL-terminated DOS path to VISUALxx.PTS + 2-byte slide flags
  - `.PTS` Slide: Standard GEM VDI v400 RC metafile (`0xFFFF`, 24-word header):
      extents: [-4000, -2668, 4000, 2668] (X left->right, Y top=-2668 -> bottom=+2668)
      page:    2540 x 1694 tenths of mm (landscape 10" x 6.67")
      text:    GDP v_justified (cmd=11, sub=10, pts=[(x,y),(w,0)], ints=[0, 1, *ascii])
      shapes:  v_bar (11/1), v_fillarea (9), v_pline (6), v_setrgb (138), v_bez_off (11/13)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import struct
from typing import Any, Sequence

from .artline_charsets import (
    ARTLINE_DIALECT_VENTURA_PT2,
    ARTLINE_WOMBATS_BINARY_FONT_ID,
    sanitize_gem_prose,
    split_unicode_to_vdi_runs,
)
from .metafile import decode_gem_metafile, meta_record, postscript, read_gem, write_gem
from .rasters_and_fonts import decode_gem_img, render_bar_chart_img

PT2_HEADER_SIGNATURE = b"PRESENTATION TEAM VERSION 2.0\x00"
PT2_DEFAULT_EXTENTS_16B = struct.pack("<HHhhhhHH", 15, 4, -8000, 5336, 8000, -5336, 2540, 1694)

# Classic 16-color GEM VDI index palette + RGB (0..1000 scale for cmd=138 v_setrgb)
VDI_RGB_1000: dict[int, tuple[int, int, int]] = {
    0: (1000, 1000, 1000),  # white
    1: (0, 0, 0),           # black
    2: (900, 150, 350),     # Nuclide Pink/Crimson accent
    3: (150, 750, 450),     # emerald
    4: (180, 460, 960),     # Nuclide Blue accent
    5: (0, 820, 920),       # cyan
    6: (980, 760, 100),     # amber/gold
    7: (920, 280, 600),     # magenta/pink
    8: (420, 450, 520),     # slate
    9: (680, 120, 250),     # dark crimson
    10: (100, 520, 320),    # dark green
    11: (45, 70, 140),      # obsidian navy background
    12: (55, 95, 195),      # deep blue band
    13: (600, 520, 120),    # muted gold
    14: (480, 160, 520),    # violet
    15: (820, 850, 900),    # silver
}


@dataclass(frozen=True)
class Pt2BarChartItem:
    label: str
    value: float
    display_value: str
    color_idx: int = 4


@dataclass(frozen=True)
class Pt2SlideSpec:
    slide_id: str
    kicker: str
    title: str
    subtitle: str
    bullets: tuple[str, ...] = ()
    metrics: tuple[tuple[str, str], ...] = ()
    bars: tuple[Pt2BarChartItem, ...] = ()
    accent_color: int = 4
    bg_color: int = 11
    footer: str = "Nuclide Research ||| GEM + CERN + Rome OS + PT 2.0 (Advisory Only)"


def _clean_pt2_text(text: str, max_len: int = 84) -> str:
    """Clean text for PT 2.0 slides while preserving GEM International, Symbol (128) & Wombats (129)."""
    raw = sanitize_gem_prose(str(text), allow_em_dash=False)
    cleaned = " ".join(raw.split())
    return cleaned[:max_len]


def _ascii_clean(text: str, max_len: int = 84) -> str:
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text))
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len]


def _tlv(tag: int, payload: bytes) -> bytes:
    return struct.pack("<BH", tag, len(payload)) + payload


def encode_pt2_pts_slide(slide: Pt2SlideSpec, *, dedup_attrs: bool = True) -> bytes:
    """Compile one `Pt2SlideSpec` into an authentic 1990 PT 2.0 `.PTS` VDI v400 RC metafile."""
    # Exact 24-word (48-byte) PT 2.0 header matching SAMPLES/sample01.ptp/visual01.pts
    header_words = [
        0xFFFF, 24, 400, 2,
        -4000, -2668, 4000, 2668,
        2540, 1694,
        -4000, 2668, 4000, -2668,
        0,
    ]
    header = bytearray(struct.pack("<H", header_words[0]))
    header.extend(struct.pack("<14h", *header_words[1:]))
    header.extend(b"\x00" * (48 - len(header)))

    body = bytearray()
    # VDI attribute preamble
    body.extend(meta_record(32, integers=(1,)))             # vswr_mode REPLACE
    body.extend(meta_record(15, integers=(1,)))             # vsl_type SOLID
    body.extend(meta_record(16, points=((2, 0),)))          # vsl_width
    body.extend(meta_record(17, integers=(1,)))             # vsl_color
    body.extend(meta_record(108, integers=(0, 0)))          # vsl_ends
    body.extend(meta_record(13, integers=(0,)))             # vst_rotation 0
    body.extend(meta_record(21, integers=(2,)))             # vst_font Swiss
    body.extend(meta_record(22, integers=(0,)))             # vst_color white
    body.extend(meta_record(39, integers=(0, 0)))           # vst_alignment left/baseline
    body.extend(meta_record(106, integers=(0,)))            # vst_effects normal
    body.extend(meta_record(107, integers=(14,)))           # vst_point 14
    body.extend(meta_record(23, integers=(1,)))             # vsf_interior SOLID
    body.extend(meta_record(24, integers=(0,)))             # vsf_style
    body.extend(meta_record(104, integers=(0,)))            # vsf_perimeter off
    body.extend(meta_record(11, points=((0, 372),), subcommand=13))  # v_bez_on

    # Modal Virtual Workstation state tracker (Balma & Fitler Ch 3: zero redundant VDI attrs)
    st: dict[str, Any] = {
        "wmode": 1, "lcol": 1, "fcol": None, "frgb": None, "fint": 1,
        "tcol": 0, "tfont": 2, "teff": 0, "tpt": 14,
    }

    def _set_wmode(mode: int) -> None:
        if (not dedup_attrs) or st["wmode"] != mode:
            st["wmode"] = mode
            body.extend(meta_record(32, integers=(mode,)))

    def _emit_bar(x0: int, y0: int, x1: int, y1: int, col: int, rgb: tuple[int, int, int]) -> None:
        _set_wmode(1)
        if (not dedup_attrs) or st["fcol"] != col:
            st["fcol"] = col
            body.extend(meta_record(25, integers=(col,)))
        if (not dedup_attrs) or st["frgb"] != rgb:
            st["frgb"] = rgb
            body.extend(meta_record(138, integers=rgb, subcommand=1))
        body.extend(meta_record(11, points=((x0, y0), (x1, y1)), subcommand=1))

    def _emit_pline(pts: tuple[tuple[int, int], ...], col: int) -> None:
        _set_wmode(1)
        if (not dedup_attrs) or st["lcol"] != col:
            st["lcol"] = col
            body.extend(meta_record(17, integers=(col,)))
        body.extend(meta_record(6, points=pts))

    # Full-slide background fill bar (matches visual01.pts rec#20..26)
    bg_rgb = VDI_RGB_1000.get(slide.bg_color, (45, 70, 140))
    _emit_bar(-4000, 2668, 4000, -2668, slide.bg_color, bg_rgb)

    # Top optical Rule-of-3 bar (Blue | Obsidian | Pink)
    for x0, x1, col in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        _emit_bar(x0, -2480, x1, -2668, col, VDI_RGB_1000[col])

    # Header card panel
    _emit_bar(-3760, -1420, 3760, -2380, 12, VDI_RGB_1000[12])
    _emit_pline(((-3760, -2380), (3760, -2380), (3760, -1420), (-3760, -1420), (-3760, -2380)), slide.accent_color)

    def _emit_justified(x: int, y: int, width: int, text: str, pt: int, color_idx: int, bold: bool = False) -> None:
        clean = _clean_pt2_text(text, max_len=88)
        if not clean:
            return
        font_id = 14 if bold else 2
        eff = 1 if bold else 0
        runs = split_unicode_to_vdi_runs(
            clean,
            base_font_id=font_id,
            dialect=ARTLINE_DIALECT_VENTURA_PT2,
            wombat_font_id=ARTLINE_WOMBATS_BINARY_FONT_ID,
            allow_em_dash=False,
            errors="replace",
        )
        if not runs:
            return
        if (not dedup_attrs) or st["tcol"] != color_idx:
            st["tcol"] = color_idx
            body.extend(meta_record(22, integers=(color_idx,)))
        if (not dedup_attrs) or st["teff"] != eff:
            st["teff"] = eff
            body.extend(meta_record(106, integers=(eff,)))
        if (not dedup_attrs) or st["tpt"] != pt:
            st["tpt"] = pt
            body.extend(meta_record(107, integers=(pt,)))
        if len(runs) == 1:
            run = runs[0]
            if (not dedup_attrs) or st["tfont"] != run.font_id:
                st["tfont"] = run.font_id
                body.extend(meta_record(21, integers=(run.font_id,)))
            _set_wmode(2)  # transparent text mode; restored lazily only before opaque draws
            ints = [0, 1] + list(run.raw_bytes)
            body.extend(meta_record(11, points=((x, y), (width, 0)), integers=ints, subcommand=10))
        else:
            total_b = max(1, sum(len(r.raw_bytes) for r in runs))
            x_cur = x
            rem_w = width
            for r_idx, run in enumerate(runs):
                if (not dedup_attrs) or st["tfont"] != run.font_id:
                    st["tfont"] = run.font_id
                    body.extend(meta_record(21, integers=(run.font_id,)))
                _set_wmode(2)
                if r_idx == len(runs) - 1:
                    seg_w = max(80, rem_w)
                else:
                    seg_w = max(80, int(round(width * len(run.raw_bytes) / total_b)))
                    rem_w = max(80, rem_w - seg_w)
                ints = [0, 1] + list(run.raw_bytes)
                body.extend(meta_record(11, points=((x_cur, y), (seg_w, 0)), integers=ints, subcommand=10))
                x_cur += seg_w
        if not dedup_attrs:
            _set_wmode(1)

    # Kicker, Title, Subtitle
    _emit_justified(-3560, -2140, 7120, slide.kicker.upper(), pt=12, color_idx=5, bold=True)
    _emit_justified(-3560, -1820, 7120, slide.title, pt=28, color_idx=0, bold=True)
    _emit_justified(-3560, -1530, 7120, slide.subtitle, pt=13, color_idx=15, bold=False)

    # Metric callout cards (up to 4 across a horizontal row)
    body_top = -1240
    if slide.metrics:
        cards = slide.metrics[:4]
        gap = 140
        total_w = 7520
        card_w = (total_w - gap * (len(cards) - 1)) // len(cards)
        for idx, (k_lbl, v_lbl) in enumerate(cards):
            cx0 = -3760 + idx * (card_w + gap)
            cx1 = cx0 + card_w
            cy_top, cy_bot = -1260, -640
            _emit_bar(cx0, cy_bot, cx1, cy_top, 1, (22, 34, 62))
            accent = 4 if idx % 2 == 0 else 7
            _emit_pline(((cx0, cy_top), (cx1, cy_top), (cx1, cy_bot), (cx0, cy_bot), (cx0, cy_top)), accent)
            _emit_justified(cx0 + 110, cy_top + 220, card_w - 220, k_lbl, pt=10, color_idx=15, bold=False)
            _emit_justified(cx0 + 110, cy_top + 490, card_w - 220, v_lbl, pt=18, color_idx=0 if idx % 2 == 0 else 6, bold=True)
        body_top = -460

    # Bullets (left column if bars exist, else full width)
    has_bars = bool(slide.bars)
    bullet_w = 3700 if has_bars else 7100
    y_cursor = body_top + 180
    for idx, bullet in enumerate(slide.bullets[:7]):
        marker_col = 4 if idx % 2 == 0 else 7
        _emit_bar(-3680, y_cursor - 20, -3560, y_cursor - 140, marker_col, VDI_RGB_1000[marker_col])
        _emit_justified(-3460, y_cursor, bullet_w, bullet, pt=12, color_idx=0, bold=False)
        y_cursor += 350

    # Optional horizontal bar chart panel on the right
    if has_bars:
        bx0, bx1 = 420, 3760
        by_top, by_bot = body_top, 2120
        _emit_bar(bx0, by_bot, bx1, by_top, 1, (18, 28, 52))
        _emit_pline(((bx0, by_top), (bx1, by_top), (bx1, by_bot), (bx0, by_bot), (bx0, by_top)), 5)
        max_v = max((max(0.0, item.value) for item in slide.bars), default=1.0) or 1.0
        bar_y = by_top + 240
        for item in slide.bars[:6]:
            frac = max(0.04, min(1.0, item.value / max_v))
            bar_len = int(2860 * frac)
            _emit_justified(bx0 + 160, bar_y, 2960, f"{item.label}  [{item.display_value}]", pt=10, color_idx=15, bold=False)
            bar_top = bar_y + 70
            bar_bot = bar_y + 210
            _emit_bar(bx0 + 160, bar_bot, bx0 + 160 + bar_len, bar_top, item.color_idx, VDI_RGB_1000.get(item.color_idx, (180, 460, 960)))
            bar_y += 370

    # Footer bar
    _emit_pline(((-3760, 2240), (3760, 2240)), 8)
    _emit_justified(-3720, 2480, 6200, slide.footer, pt=10, color_idx=15, bold=False)
    _emit_justified(2880, 2480, 840, slide.slide_id, pt=10, color_idx=5, bold=True)
    _set_wmode(1)

    # Terminate cleanly (v_bez_off + 0xFFFF EOF)
    body.extend(meta_record(11, subcommand=13))
    body.extend(struct.pack("<H", 0xFFFF))
    return bytes(header + body)


def encode_pt2_ptp_manifest(
    deck_dos_dir: str,
    ptp_filename: str,
    slide_filenames: Sequence[str],
    *,
    template_dos_dir: str = "C:\\PT\\PTAPP\\TEMPLATE\\",
    master_bg_filename: str = "VISUAL00.PTS",
    default_graph_filename: str = "GRAPH01.GRF",
) -> bytes:
    """Build an authentic 1990 Presentation Team 2.0 `.PTP` TLV manifest."""
    if not slide_filenames:
        raise ValueError("at least one .PTS slide is required")
    dos_dir = deck_dos_dir.rstrip("\\")
    out = bytearray()
    hdr_payload = PT2_HEADER_SIGNATURE + struct.pack("<HHHH", 2, len(slide_filenames), 1, 0)
    out.extend(_tlv(0x00, hdr_payload))
    out.extend(_tlv(0x03, f"{dos_dir}\\{ptp_filename}\x00".encode("ascii")))
    out.extend(_tlv(0x06, f"{master_bg_filename}\x00".encode("ascii")))
    out.extend(_tlv(0x05, f"{template_dos_dir}\x00".encode("ascii")))
    out.extend(_tlv(0x08, PT2_DEFAULT_EXTENTS_16B))
    out.extend(_tlv(0x09, f"{default_graph_filename}\x00".encode("ascii")))
    for fname in slide_filenames:
        slide_path = f"{dos_dir}\\{fname}\x00".encode("ascii") + b"\x00\x03"
        out.extend(_tlv(0x02, slide_path))
    return bytes(out)


def parse_pt2_ptp_manifest(data: bytes) -> dict[str, Any]:
    """Parse and verify a 1990 Presentation Team 2.0 `.PTP` TLV manifest."""
    off = 0
    tags: list[dict[str, Any]] = []
    version_str = ""
    declared_count = 0
    active_slide = 0
    deck_dos_path = ""
    template_dir = ""
    master_bg = ""
    slides: list[dict[str, Any]] = []

    while off + 3 <= len(data):
        tag = data[off]
        ln = struct.unpack_from("<H", data, off + 1)[0]
        if off + 3 + ln > len(data):
            raise ValueError(f"truncated .PTP TLV tag 0x{tag:02x} at offset {off}")
        payload = data[off + 3 : off + 3 + ln]
        off += 3 + ln
        tags.append({"tag": f"0x{tag:02x}", "len": ln})
        if tag == 0x00:
            nul = payload.find(b"\x00")
            version_str = payload[:nul].decode("ascii", "replace") if nul >= 0 else ""
            if nul >= 0 and len(payload) >= nul + 9:
                _v, declared_count, active_slide, _rsv = struct.unpack_from("<HHHH", payload, nul + 1)
        elif tag == 0x03:
            deck_dos_path = payload.split(b"\x00", 1)[0].decode("ascii", "replace")
        elif tag == 0x05:
            template_dir = payload.split(b"\x00", 1)[0].decode("ascii", "replace")
        elif tag == 0x06:
            master_bg = payload.split(b"\x00", 1)[0].decode("ascii", "replace")
        elif tag == 0x02:
            nul = payload.find(b"\x00")
            dos_path = payload[:nul].decode("ascii", "replace") if nul >= 0 else ""
            flags_hex = payload[nul + 1 :].hex() if nul >= 0 else ""
            slides.append({"dos_path": dos_path, "filename": dos_path.split("\\")[-1], "flags_hex": flags_hex})

    if not version_str.startswith("PRESENTATION TEAM VERSION 2.0"):
        raise ValueError(f"not a PT 2.0 manifest (got {version_str!r})")
    return {
        "format": "PT2_PTP_MANIFEST",
        "size": len(data),
        "version": version_str,
        "declared_slide_count": declared_count,
        "actual_slide_count": len(slides),
        "active_slide": active_slide,
        "deck_dos_path": deck_dos_path,
        "template_dir": template_dir,
        "master_bg": master_bg,
        "slides": slides,
        "tlv_count": len(tags),
        "trailing_bytes": len(data) - off,
    }


def compile_pt2_deck(
    slides: Sequence[Pt2SlideSpec],
    out_dir: Path,
    *,
    deck_name: str = "CERNGEM",
    subdir_name: str = "CERNDECK",
    dos_parent_dir: str = "C:\\PT",
    also_export_gem_plates_dir: Path | None = None,
) -> dict[str, Any]:
    """Compile a full Presentation Team 2.0 `.PTP` + `VISUAL01..nn.PTS` deck and verify round-trip."""
    safe_name = "".join(ch for ch in deck_name.upper() if ch.isalnum())[:8] or "CERNGEM"
    safe_sub = "".join(ch for ch in subdir_name.upper() if ch.isalnum())[:8] or "CERNDECK"
    deck_dir = out_dir / safe_sub
    deck_dir.mkdir(parents=True, exist_ok=True)
    dos_dir = f"{dos_parent_dir.rstrip(chr(92))}\\{safe_sub}"
    ptp_filename = f"{safe_name}.PTP"

    slide_files: list[str] = []
    slide_receipts: list[dict[str, Any]] = []

    for idx, slide in enumerate(slides, start=1):
        fname = f"VISUAL{idx:02d}.PTS"
        pts_bytes = encode_pt2_pts_slide(slide)
        pts_path = deck_dir / fname
        pts_path.write_bytes(pts_bytes)
        # Round-trip verify with both strict read_gem and forensic decode_gem_metafile
        parsed = read_gem(pts_bytes)
        summary = decode_gem_metafile(pts_bytes)
        if not summary["eof_marker"] or summary["truncated"]:
            raise ValueError(f"round-trip verification failed for {fname}")
        slide_files.append(fname)
        slide_receipts.append(
            {
                "index": idx,
                "slide_id": slide.slide_id,
                "title": slide.title,
                "filename": fname,
                "path": str(pts_path),
                "size_bytes": len(pts_bytes),
                "record_count": len(parsed["records"]),
                "sha256": hashlib.sha256(pts_bytes).hexdigest(),
                "text_samples": summary["text_samples"][:4],
            }
        )

    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, slide_files)
    ptp_path = deck_dir / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)

    # Also copy root-level pointer `<deck>.PTP` right inside `out_dir` (matching PT/SAMPLE01.PTP convention)
    root_ptp = out_dir / ptp_filename
    root_ptp.write_bytes(ptp_bytes)

    gem_plates: list[dict[str, Any]] = []
    if also_export_gem_plates_dir is not None:
        also_export_gem_plates_dir.mkdir(parents=True, exist_ok=True)
        for plate_name, doc in build_cern_architecture_vector_plates().items():
            gbytes = write_gem(doc)
            gpath = also_export_gem_plates_dir / f"{plate_name}.GEM"
            gpath.write_bytes(gbytes)
            epath = also_export_gem_plates_dir / f"{plate_name}.EPS"
            epath.write_text(postscript(doc, encapsulated=True), encoding="utf-8")
            parsed_g = decode_gem_metafile(gbytes)
            gem_plates.append(
                {
                    "name": f"{plate_name}.GEM",
                    "path": str(gpath),
                    "eps_path": str(epath),
                    "size_bytes": len(gbytes),
                    "record_count": parsed_g["record_count"],
                    "sha256": hashlib.sha256(gbytes).hexdigest(),
                }
            )

    manifest = {
        "contract": "gem-pt2-compiled-deck/v1.0",
        "deck_name": safe_name,
        "deck_dir": str(deck_dir),
        "ptp_path": str(ptp_path),
        "root_ptp_path": str(root_ptp),
        "dos_open_path": f"{dos_dir}\\{ptp_filename}",
        "ptp_sha256": hashlib.sha256(ptp_bytes).hexdigest(),
        "slide_count": len(slide_receipts),
        "ptp_verified": ptp_parsed["declared_slide_count"] == len(slide_receipts) and ptp_parsed["trailing_bytes"] == 0,
        "slides": slide_receipts,
        "gem_vector_plates": gem_plates,
    }
    manifest["receipt_sha384"] = hashlib.sha384(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    (deck_dir / "DECK_RECEIPT.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def build_cern_architecture_vector_plates() -> dict[str, dict[str, Any]]:
    """Build 6 clean-room Atelier/VDI vector architecture plates (.GEM + .EPS) for CERN + GEM."""
    def _plate(title: str, subtitle: str, boxes: list[tuple[int, int, int, int, str, str]], lines: list[tuple[int, int, int, int]]) -> dict[str, Any]:
        objs: list[dict[str, Any]] = [
            {"id": "BG", "layer": 1, "kind": "rectangle", "x": 16, "y": 16, "w": 928, "h": 608, "stroke": "#0000ff", "fill": "#000080", "hollow": False, "width": 2},
            {"id": "T1", "layer": 1, "kind": "text", "x": 40, "y": 64, "text": title, "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 22},
            {"id": "T2", "layer": 1, "kind": "text", "x": 40, "y": 98, "text": subtitle, "stroke": "#00ffff", "fill": "#00ffff", "fontSize": 13},
        ]
        for idx, (x, y, w, h, label, col) in enumerate(boxes):
            objs.append({"id": f"B{idx}", "layer": 1, "kind": "rectangle", "x": x, "y": y, "w": w, "h": h, "stroke": col, "fill": "#000000", "hollow": False, "width": 2})
            objs.append({"id": f"L{idx}", "layer": 1, "kind": "text", "x": x + 14, "y": y + h // 2 + 5, "text": label, "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 13})
        for idx, (x1, y1, x2, y2) in enumerate(lines):
            objs.append({"id": f"E{idx}", "layer": 1, "kind": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "stroke": "#ffff00", "fill": "#ffff00", "width": 2})
        return {"schema": "gem-formats/atelier-document-v1", "title": title, "canvas": {"width": 960, "height": 640}, "layers": {"1": True}, "objects": objs}

    return {
        "CERN_5TK": _plate(
            "CERN BOUTIQUE: 5-TRACK HARDWARE ARCHITECTURE",
            "9,968 Verified Files | 100.0% Manifest Reconciliation | 2007 S7-300 -> 2026 4-SLR Versal",
            [
                (48, 150, 260, 110, "T1: Versal VPK180 4-SLR", "#0000ff"),
                (350, 150, 260, 110, "T2: ISOLDE S7-300 + LV", "#ff00ff"),
                (652, 150, 260, 110, "T3: EMP 13-UIO AXI", "#00ffff"),
                (160, 340, 290, 110, "T4: 41 LTX + 1294 BIT", "#00ff00"),
                (510, 340, 290, 110, "T5: HSIO 5740 + Wupper", "#ff0000"),
                (260, 500, 440, 84, "GEM + Rome OS + PT 2.0 Unified Spine", "#ffff00"),
            ],
            [(178, 260, 305, 340), (480, 260, 305, 340), (480, 260, 655, 340), (782, 260, 655, 340), (305, 450, 480, 500), (655, 450, 480, 500)],
        ),
        "FELIX_RD": _plate(
            "ATLAS FELIX / WUPPER DMA READOUT PIPELINE",
            "43 Build Groups (118 Artifacts) | Regmap v5.5: 1,412 Regs / 4,924 Fields | 22 Driver Findings",
            [
                (56, 220, 210, 130, "Front-End E-Links", "#00ffff"),
                (310, 220, 220, 130, "FLX182 / FLX155 FPGA", "#0000ff"),
                (575, 220, 210, 130, "Wupper PCIe DMA", "#ff00ff"),
                (820, 220, 100, 130, "Host RAM", "#00ff00"),
                (190, 430, 580, 96, "Audit: 14 CRITICAL / 6 HIGH / 2 MEDIUM (32 ioctls, 3 mmap)", "#ff0000"),
            ],
            [(266, 285, 310, 285), (530, 285, 575, 285), (785, 285, 820, 285), (680, 350, 480, 430)],
        ),
        "EMP_AXI": _plate(
            "EMP XCZU4EG 13-NODE GENERIC-UIO AXI BUS MAP",
            "0xA0000000..0xA00CFFFF Reconciled: DTBO <-> Vivado 2020.1 .bd <-> IP-XACT/airhdl",
            [
                (64, 170, 250, 110, "AArch64 Linux + libuio", "#0000ff"),
                (360, 170, 250, 110, "13 generic-uio DTBOs", "#00ffff"),
                (656, 170, 250, 110, "AXI-Lite 0xA000..0xA00C", "#ff00ff"),
                (120, 360, 330, 110, "emp_lpgbt_ic_clerk (0x656D7049)", "#00ff00"),
                (510, 360, 330, 110, "ITkS PP2 Endeavour + 3 PL BITs", "#ffff00"),
            ],
            [(314, 225, 360, 225), (610, 225, 656, 225), (780, 280, 285, 360), (780, 280, 675, 360)],
        ),
        "VPK_NOC": _plate(
            "VERSAL VPK180 4-SLR SSI NoC & PLM ARCHITECTURE",
            "xcvp1802-lsvc4072-2MP-e-S | 6.49 MB PDI | 5 CDO v2.0 | 21 SSIT Barriers | 29 Unauth Parts",
            [
                (70, 165, 190, 120, "SLR 0 (PMC+PLM)", "#0000ff"),
                (285, 165, 190, 120, "SLR 1 (IPbus)", "#00ffff"),
                (500, 165, 190, 120, "SLR 2 (NoC)", "#ff00ff"),
                (715, 165, 190, 120, "SLR 3 (VIO Hub)", "#00ff00"),
                (130, 365, 320, 120, "plm.elf 2.70M + psm_fw 496K", "#ffff00"),
                (510, 365, 320, 120, "AXI_DEBUG_HUB_V1 (2 MiB / 40 VIO)", "#ff0000"),
            ],
            [(260, 225, 285, 225), (475, 225, 500, 225), (690, 225, 715, 225), (165, 285, 290, 365), (810, 285, 670, 365)],
        ),
        "TIM_FFTV": _plate(
            "ATLAS SCT TIM FPGA & LCB DOWNLINK LOGIC PROOF",
            "TIM v20 Source Baseline vs v5d Binary (54/54 2s600efg456) | LCB Delayed-K3 Bug Confirmed",
            [
                (64, 180, 260, 120, "DEBUG_CTL reg 78 (0x9c)[12]", "#0000ff"),
                (365, 180, 250, 120, "fv_disable_o -> veto_en", "#00ffff"),
                (655, 180, 250, 120, "RunMode reg_command[12]", "#ff00ff"),
                (110, 380, 740, 120, "LCB Decoder: k3_in_progress NEVER SET (Static HDL Proof)", "#ff0000"),
            ],
            [(324, 240, 365, 240), (655, 240, 615, 240), (490, 300, 480, 380)],
        ),
        "WUP_DMA": _plate(
            "HSIO 5740 RACE & MERIDIAN/FLINT TWIN TELEMETRY",
            "2,001 HSIO v2 Frames (1,851/1,851 CRC-16 OK) | Saved #1741 = Orig #5740 | 212,418 Strobe Frames",
            [
                (60, 175, 260, 125, "ABCN-25 / BCC -> ABC130", "#00ffff"),
                (355, 175, 260, 125, "HSIO v2 FIFO Race (#5740)", "#ff0000"),
                (650, 175, 255, 125, "GMII Byte-Slip (212k)", "#ff00ff"),
                (110, 380, 740, 120, "HELIOS / MERIDIAN 8-Layer Twin + FLINT 24-Link Backpressure", "#00ff00"),
            ],
            [(320, 237, 355, 237), (615, 237, 650, 237), (485, 300, 480, 380)],
        ),
    }


def compile_cern_img_charts(out_dir: Path) -> list[dict[str, Any]]:
    """Compile 3 authentic 4-plane GEM `.IMG` RLE raster metric charts and verify round-trip."""
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        (
            "CERN_SEC.IMG",
            "CERN BOUTIQUE TOP SECTIONS",
            "9,968 FILES | 100% SHA-256 RECONCILED",
            [
                ("03-HDL-SOURCE", 2786, "2786", 4),
                ("07-ANALYSIS", 1881, "1881", 7),
                ("02-FIRMWARE", 1794, "1794", 5),
                ("01-DOCS", 1525, "1525", 3),
                ("06-HARDWARE", 746, "746", 6),
                ("04-SOFTWARE", 684, "684", 2),
            ],
        ),
        (
            "WUP_DMA.IMG",
            "FELIX / WUPPER KERNEL DMA AUDIT",
            "22 STATIC FINDINGS (32 IOCTLS, 3 MMAP)",
            [
                ("CRITICAL", 14, "14", 2),
                ("HIGH", 6, "6", 6),
                ("MEDIUM", 2, "2", 4),
                ("REGS V5.5 /100", 14.1, "1412", 5),
                ("FIELDS /400", 12.3, "4924", 7),
            ],
        ),
        (
            "GEM_ABI.IMG",
            "DRI PTK 1.1 VS PTK 3.1 ABI",
            "OFFICIAL 1985 -> 1989 OPCODE GROWTH",
            [
                ("PTK 1.1 AES", 66, "66", 4),
                ("PTK 3.1 AES", 75, "75", 7),
                ("PTK 1.1 VDI", 117, "117", 5),
                ("PTK 3.1 VDI", 139, "139", 3),
                ("VDI DRIVERS", 32, "32", 6),
                ("GEM FORMATS", 15, "15", 2),
            ],
        ),
    ]
    receipts: list[dict[str, Any]] = []
    for fname, title, sub, bars in specs:
        raw = render_bar_chart_img(title, sub, bars, width=320, height=200, planes=4)
        dec = decode_gem_img(raw)
        if not dec["rle"]["complete"] or dec["rle"]["rle_errors"] != 0:
            raise ValueError(f"IMG RLE round-trip failed for {fname}")
        path = out_dir / fname
        path.write_bytes(raw)
        receipts.append({
            "name": fname,
            "path": str(path),
            "size_bytes": len(raw),
            "dimensions": dec["dimensions"],
            "planes": dec["planes"],
            "rle_complete": dec["rle"]["complete"],
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    return receipts

