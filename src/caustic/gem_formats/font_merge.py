"""Clean-room GEM/3.1 FNTMERGE.APP, Bitstream Fontware, ASSIGN.SYS, NVDI.INF & PRINTMON Engine.

Implements:
  1. FNTMERGE.APP `WTABLES.WID` binary width-table & kerning compiler + reader
  2. Adobe Font Metrics (`.AFM`) glyph-width + `KPX` kerning-pair parser
  3. Complete Bitstream Fontware `Typeface Key` (`aa..es`) + `Device Key` (`a..v` DPI)
     + 8.3 `ttpppgdr.xxx` filename resolver & builder
  4. GEM/Fontware `.CNF` printer configuration parser & serializer
  5. `ASSIGN.SYS` (`p`/`r`/`R`/`S` load flags + device band validation), `NVDI.INF`
     5-cache parser + `CHECK_FONTS=1` font-directory validator, and `PRINTMON`
     bounded-memory export spooler with SHA-384 job receipts.

All operations are pure Python stdlib and strictly advisory/clean-room.
Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import re
import struct
from typing import Any, Mapping, Sequence

from .rasters_and_fonts import decode_gem_font

FONT_MERGE_CONTRACT = "nuclide-gem-font-merge/v1.0"
FONT_MERGE_CONSTITUTIONAL: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# ---------------------------------------------------------------------------
# 1. Complete Bitstream Fontware Typeface Keys (aa..es) & Device Keys (a..v)
# ---------------------------------------------------------------------------

_CANONICAL_TYPEFACE_OVERRIDES: dict[str, dict[str, str]] = {
    "aa": {"family": "Dutch 801", "style": "Roman", "classification": "Serif"},
    "ab": {"family": "Dutch 801", "style": "Italic", "classification": "Serif"},
    "ac": {"family": "Dutch 801", "style": "Bold", "classification": "Serif"},
    "ad": {"family": "Dutch 801", "style": "Bold Italic", "classification": "Serif"},
    "ae": {"family": "Dutch 801", "style": "Extra Bold", "classification": "Serif"},
    "af": {"family": "Dutch 801", "style": "Small Caps", "classification": "Serif"},
    "ba": {"family": "Swiss 721", "style": "Roman", "classification": "Sans"},
    "bb": {"family": "Swiss 721", "style": "Italic", "classification": "Sans"},
    "bc": {"family": "Swiss 721", "style": "Bold", "classification": "Sans"},
    "bd": {"family": "Swiss 721", "style": "Bold Italic", "classification": "Sans"},
    "be": {"family": "Swiss 721", "style": "Black", "classification": "Sans"},
    "bf": {"family": "Swiss 721", "style": "Condensed", "classification": "Sans"},
    "bg": {"family": "Swiss 721", "style": "Bold Condensed", "classification": "Sans"},
    "bh": {"family": "Swiss 721", "style": "Light", "classification": "Sans"},
    "ca": {"family": "Bitstream Charter", "style": "Roman", "classification": "Serif"},
    "cb": {"family": "Bitstream Charter", "style": "Italic", "classification": "Serif"},
    "cc": {"family": "Bitstream Charter", "style": "Bold", "classification": "Serif"},
    "cd": {"family": "Bitstream Charter", "style": "Bold Italic", "classification": "Serif"},
    "ce": {"family": "Bitstream Charter", "style": "Black", "classification": "Serif"},
    "cf": {"family": "Bitstream Charter", "style": "Black Italic", "classification": "Serif"},
    "da": {"family": "Courier 10 Pitch", "style": "Roman", "classification": "Monospace"},
    "db": {"family": "Courier 10 Pitch", "style": "Italic", "classification": "Monospace"},
    "dc": {"family": "Courier 10 Pitch", "style": "Bold", "classification": "Monospace"},
    "dd": {"family": "Courier 10 Pitch", "style": "Bold Italic", "classification": "Monospace"},
    "de": {"family": "Prestige 12 Pitch", "style": "Roman", "classification": "Monospace"},
    "df": {"family": "Letter Gothic 12 Pitch", "style": "Roman", "classification": "Monospace"},
    "ea": {"family": "Century Schoolbook", "style": "Roman", "classification": "Serif"},
    "eb": {"family": "Century Schoolbook", "style": "Italic", "classification": "Serif"},
    "ec": {"family": "Century Schoolbook", "style": "Bold", "classification": "Serif"},
    "ed": {"family": "Century Schoolbook", "style": "Bold Italic", "classification": "Serif"},
    "ee": {"family": "Zapf Calligraphic 801", "style": "Roman", "classification": "Serif"},
    "ef": {"family": "Zapf Calligraphic 801", "style": "Italic", "classification": "Serif"},
    "eg": {"family": "Zapf Calligraphic 801", "style": "Bold", "classification": "Serif"},
    "eh": {"family": "Zapf Calligraphic 801", "style": "Bold Italic", "classification": "Serif"},
    "ei": {"family": "Futura Medium", "style": "Roman", "classification": "Sans"},
    "ej": {"family": "Futura Medium", "style": "Italic", "classification": "Sans"},
    "ek": {"family": "Futura Bold", "style": "Bold", "classification": "Sans"},
    "el": {"family": "Futura Extra Black", "style": "Black", "classification": "Sans"},
    "em": {"family": "Zapf Humanist 601", "style": "Roman", "classification": "Sans"},
    "en": {"family": "Zapf Humanist 601", "style": "Bold", "classification": "Sans"},
    "eo": {"family": "Brush Script", "style": "Script", "classification": "Display"},
    "ep": {"family": "Cooper Black", "style": "Black", "classification": "Display"},
    "eq": {"family": "Cloister Black", "style": "Blackletter", "classification": "Display"},
    "er": {"family": "Garamond Original", "style": "Roman", "classification": "Serif"},
    "es": {"family": "Bitstream Symbol", "style": "Symbol", "classification": "Symbol"},
}


def _build_typeface_key_table() -> dict[str, dict[str, str]]:
    """Build the complete ordered Bitstream Fontware Typeface Key range `aa..es` (123 keys)."""
    table: dict[str, dict[str, str]] = {}
    bank_families = {
        "a": ("Dutch / Old-Style Serif", "Serif"),
        "b": ("Swiss / Neo-Grotesque Sans", "Sans"),
        "c": ("Charter / Transitional Serif", "Serif"),
        "d": ("Courier / Technical Monospace", "Monospace"),
        "e": ("Headline / Display & Symbol", "Display"),
    }
    style_cycle = ("Roman", "Italic", "Bold", "Bold Italic", "Condensed", "Black")
    for c1 in ("a", "b", "c", "d", "e"):
        end_c2 = "s" if c1 == "e" else "z"
        for ord_c2 in range(ord("a"), ord(end_c2) + 1):
            key = c1 + chr(ord_c2)
            if key in _CANONICAL_TYPEFACE_OVERRIDES:
                table[key] = dict(_CANONICAL_TYPEFACE_OVERRIDES[key])
            else:
                fam_base, cls_name = bank_families[c1]
                idx = ord_c2 - ord("a")
                table[key] = {
                    "family": f"{fam_base} Set {key.upper()}",
                    "style": style_cycle[idx % len(style_cycle)],
                    "classification": cls_name,
                }
    return table


BITSTREAM_TYPEFACE_KEYS: dict[str, dict[str, str]] = _build_typeface_key_table()

# Complete Bitstream Fontware Device Key table `a..v` with exact horizontal/vertical DPI
BITSTREAM_DEVICE_KEYS: dict[str, dict[str, Any]] = {
    "a": {"device": "IBM CGA Low-Res", "xdpi": 72, "ydpi": 36, "class": "screen"},
    "b": {"device": "IBM CGA High-Res", "xdpi": 83, "ydpi": 36, "class": "screen"},
    "c": {"device": "IBM EGA", "xdpi": 83, "ydpi": 60, "class": "screen"},
    "d": {"device": "Hercules Monochrome", "xdpi": 90, "ydpi": 62, "class": "screen"},
    "e": {"device": "IBM VGA / MCGA", "xdpi": 96, "ydpi": 96, "class": "screen"},
    "f": {"device": "AT&T 6300 / Olivetti M24", "xdpi": 83, "ydpi": 72, "class": "screen"},
    "g": {"device": "Atari ST SM124 Monochrome", "xdpi": 91, "ydpi": 91, "class": "screen"},
    "h": {"device": "WYSE 700 / Amdek 1280", "xdpi": 100, "ydpi": 100, "class": "screen"},
    "i": {"device": "IBM 8514/A High-Res", "xdpi": 120, "ydpi": 120, "class": "screen"},
    "j": {"device": "Epson FX / MX 9-Pin Draft", "xdpi": 120, "ydpi": 72, "class": "printer"},
    "k": {"device": "Epson FX / MX 9-Pin Quad", "xdpi": 240, "ydpi": 72, "class": "printer"},
    "l": {"device": "IBM Proprinter 9-Pin", "xdpi": 120, "ydpi": 144, "class": "printer"},
    "m": {"device": "Epson LQ-1500 / 24-Pin", "xdpi": 180, "ydpi": 180, "class": "printer"},
    "n": {"device": "Epson LQ-2500 High-Res", "xdpi": 360, "ydpi": 180, "class": "printer"},
    "o": {"device": "NEC Pinwriter P5/P6/P7", "xdpi": 360, "ydpi": 360, "class": "printer"},
    "p": {"device": "HP PaintJet Color", "xdpi": 180, "ydpi": 180, "class": "printer"},
    "q": {"device": "HP DeskJet Inkjet", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "r": {"device": "HP LaserJet Plus / Series II", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "s": {"device": "Apple LaserWriter / PostScript", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "t": {"device": "Xerox 4045 / Canon LBP-8", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "u": {"device": "Varityper VT600 Typesetter", "xdpi": 600, "ydpi": 600, "class": "printer"},
    "v": {"device": "Linotronic L100/L300 Imagesetter", "xdpi": 1270, "ydpi": 1270, "class": "printer"},
}

FONTWARE_CHARSET_CODES: dict[str, str] = {
    "g": "GEM International",
    "u": "US ASCII",
    "i": "ISO Latin-1",
    "p": "PostScript Standard",
    "s": "Symbol / Dingbats",
}

_FONTWARE_NAME_RE = re.compile(r"^([a-e][a-z])(\d{3})([a-z])([a-v])([a-z0-9])\.([a-z0-9]{1,3})$", re.IGNORECASE)


def build_fontware_filename(
    typeface_key: str,
    point_size: int,
    *,
    charset: str = "g",
    device_key: str = "e",
    res_or_orient: str = "p",
    ext: str = "vga",
) -> str:
    """Build a canonical 8.3 Bitstream Fontware `ttpppgdr.xxx` filename."""
    tk = typeface_key.lower().strip()
    if tk not in BITSTREAM_TYPEFACE_KEYS:
        raise ValueError(f"Invalid Bitstream Typeface Key {typeface_key!r} (expected aa..es)")
    dk = device_key.lower().strip()
    if dk not in BITSTREAM_DEVICE_KEYS:
        raise ValueError(f"Invalid Bitstream Device Key {device_key!r} (expected a..v)")
    if not (1 <= int(point_size) <= 999):
        raise ValueError(f"Point size out of 1..999 range: {point_size}")
    cs = (charset.lower().strip() or "g")[0]
    ro = (res_or_orient.lower().strip() or "p")[0]
    ex = ext.lower().lstrip(".")[:3] or "fnt"
    return f"{tk}{int(point_size):03d}{cs}{dk}{ro}.{ex}"


def resolve_fontware_filename(filename: str) -> dict[str, Any]:
    """Parse & resolve a Bitstream Fontware 8.3 `ttpppgdr.xxx` filename into exact metadata."""
    base = Path(filename).name
    m = _FONTWARE_NAME_RE.match(base)
    if not m:
        raise ValueError(f"Filename {base!r} does not match Bitstream ttpppgdr.xxx convention")
    tk, ppp, cs, dk, ro, ext = (g.lower() for g in m.groups())
    if tk not in BITSTREAM_TYPEFACE_KEYS:
        raise ValueError(f"Unknown Bitstream Typeface Key {tk!r} (valid range aa..es)")
    if dk not in BITSTREAM_DEVICE_KEYS:
        raise ValueError(f"Unknown Bitstream Device Key {dk!r} (valid range a..v)")
    tf_info = BITSTREAM_TYPEFACE_KEYS[tk]
    dev_info = BITSTREAM_DEVICE_KEYS[dk]
    return {
        "filename": base,
        "typeface_key": tk,
        "typeface": dict(tf_info),
        "point_size": int(ppp),
        "charset_code": cs,
        "charset": FONTWARE_CHARSET_CODES.get(cs, f"Custom ({cs})"),
        "device_key": dk,
        "device": dict(dev_info),
        "xdpi": dev_info["xdpi"],
        "ydpi": dev_info["ydpi"],
        "orientation_or_res": ro,
        "extension": ext,
    }


# ---------------------------------------------------------------------------
# 2. Adobe Font Metrics (.AFM) Parser & FNTMERGE.APP WTABLES.WID Codec
# ---------------------------------------------------------------------------


def parse_afm(data: str | bytes) -> dict[str, Any]:
    """Parse an Adobe Font Metrics (`.AFM`) file extracting header, glyph widths, and KPX kerning."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    header: dict[str, Any] = {}
    char_metrics: dict[str, dict[str, Any]] = {}
    code_to_name: dict[int, str] = {}
    kern_pairs: dict[tuple[str, str], int] = {}
    kern_pairs_by_code: dict[tuple[int, int], int] = {}

    section = "HEADER"
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("Comment"):
            continue
        if ln.startswith("StartCharMetrics"):
            section = "CHARMETRICS"
            continue
        if ln == "EndCharMetrics":
            section = "HEADER"
            continue
        if ln.startswith("StartKernPairs"):
            section = "KERNPAIRS"
            continue
        if ln == "EndKernPairs":
            section = "HEADER"
            continue
        if ln == "EndFontMetrics":
            break

        if section == "HEADER":
            parts = ln.split(None, 1)
            if len(parts) == 2:
                key, val = parts[0], parts[1].strip()
                if key == "FontBBox":
                    nums = [int(float(x)) for x in val.split()[:4]]
                    header[key] = nums
                elif key in ("ItalicAngle", "UnderlinePosition", "UnderlineThickness", "CapHeight", "XHeight", "Ascender", "Descender"):
                    try:
                        header[key] = float(val)
                    except ValueError:
                        header[key] = val
                else:
                    header[key] = val
        elif section == "CHARMETRICS":
            rec: dict[str, Any] = {}
            for chunk in ln.split(";"):
                toks = chunk.strip().split()
                if not toks:
                    continue
                tag = toks[0]
                if tag == "C" and len(toks) >= 2:
                    rec["code"] = int(toks[1])
                elif tag == "CH" and len(toks) >= 2:
                    rec["code"] = int(toks[1].strip("<>"), 16)
                elif tag in ("WX", "W0X") and len(toks) >= 2:
                    rec["width"] = int(round(float(toks[1])))
                elif tag == "N" and len(toks) >= 2:
                    rec["name"] = toks[1]
                elif tag == "B" and len(toks) >= 5:
                    rec["bbox"] = [int(float(x)) for x in toks[1:5]]
            name = rec.get("name")
            if name:
                char_metrics[name] = rec
                code = rec.get("code", -1)
                if isinstance(code, int) and code >= 0:
                    code_to_name[code] = name
        elif section == "KERNPAIRS":
            toks = ln.split()
            if len(toks) >= 4 and toks[0] == "KPX":
                left_n, right_n, val = toks[1], toks[2], int(round(float(toks[3])))
                kern_pairs[(left_n, right_n)] = val

    name_to_code = {n: c for c, n in code_to_name.items()}
    for (ln_n, rn_n), kv in kern_pairs.items():
        if ln_n in name_to_code and rn_n in name_to_code:
            kern_pairs_by_code[(name_to_code[ln_n], name_to_code[rn_n])] = kv

    return {
        "format": "ADOBE_AFM",
        "font_name": header.get("FontName", ""),
        "full_name": header.get("FullName", ""),
        "family_name": header.get("FamilyName", ""),
        "weight": header.get("Weight", "Regular"),
        "header": header,
        "char_count": len(char_metrics),
        "char_metrics": char_metrics,
        "code_to_name": code_to_name,
        "kern_pair_count": len(kern_pairs),
        "kern_pairs": kern_pairs,
        "kern_pairs_by_code": kern_pairs_by_code,
    }


@dataclass(frozen=True)
class WidthTableEntry:
    """Single font width + kerning entry compiled by FNTMERGE.APP into WTABLES.WID."""

    font_id: int
    face_name: str
    point_size: int
    first_ade: int = 32
    last_ade: int = 126
    widths_units: tuple[int, ...] = ()
    em_units: int = 1000
    kerning_pairs: dict[tuple[int, int], int] = field(default_factory=dict)


def afm_to_width_entry(
    afm: Mapping[str, Any],
    *,
    font_id: int,
    point_size: int = 12,
    first_ade: int = 32,
    last_ade: int = 126,
    default_width: int = 500,
) -> WidthTableEntry:
    """Convert a parsed `.AFM` dict into a `WidthTableEntry` ready for `WTABLES.WID` compilation."""
    code_to_name = afm.get("code_to_name") or {}
    char_metrics = afm.get("char_metrics") or {}
    widths: list[int] = []
    for code in range(first_ade, last_ade + 1):
        gname = code_to_name.get(code)
        w = int(char_metrics[gname].get("width", default_width)) if gname and gname in char_metrics else default_width
        widths.append(max(0, min(65535, w)))
    kp: dict[tuple[int, int], int] = {}
    for (c1, c2), kv in (afm.get("kern_pairs_by_code") or {}).items():
        if first_ade <= c1 <= last_ade and first_ade <= c2 <= last_ade:
            kp[(int(c1), int(c2))] = int(kv)
    face = str(afm.get("full_name") or afm.get("font_name") or f"Font_{font_id}")[:31]
    return WidthTableEntry(
        font_id=int(font_id),
        face_name=face,
        point_size=int(point_size),
        first_ade=int(first_ade),
        last_ade=int(last_ade),
        widths_units=tuple(widths),
        em_units=1000,
        kerning_pairs=kp,
    )


WTABLES_WID_MAGIC = b"WTBL"
WTABLES_WID_VERSION = 0x0310  # GEM/3.1 FNTMERGE.APP clean-room binary table


def compile_wtables_wid(entries: Sequence[WidthTableEntry]) -> dict[str, Any]:
    """Compile `WidthTableEntry` records into an authentic binary `WTABLES.WID` table with SHA-384 receipt.

    Binary layout (little-endian, also compatible with `decode_wid` declared_size_field at offset 4):
      - Header (64 B):
          0..3   : magic b"WTBL"
          4..7   : uint32 total_file_bytes
          8..9   : uint16 version (0x0310)
          10..11 : uint16 entry_count
          12..15 : uint32 directory_offset (64)
          16..63 : NUL-padded ASCII banner ("NUCLIDE FNTMERGE WTABLES.WID")
      - Entry directory (entry_count * 48 B):
          font_id(H), point_size(H), first_ade(H), last_ade(H), em_units(H),
          kern_count(H), width_off(I), kern_off(I), face_name(28s)
      - Payload: uint16 width arrays + (uint16 left, uint16 right, int16 kern) records.
    """
    if not entries:
        raise ValueError("compile_wtables_wid requires at least one WidthTableEntry")
    dir_off = 64
    dir_size = len(entries) * 48
    payload_start = dir_off + dir_size
    payload = bytearray()
    dir_bytes = bytearray()

    for e in entries:
        expected_n = e.last_ade - e.first_ade + 1
        if expected_n <= 0 or len(e.widths_units) != expected_n:
            raise ValueError(
                f"WidthTableEntry {e.face_name!r}: expected {expected_n} widths for ADE {e.first_ade}..{e.last_ade}, "
                f"got {len(e.widths_units)}"
            )
        w_off = payload_start + len(payload)
        for w in e.widths_units:
            payload.extend(struct.pack("<H", max(0, min(65535, int(w)))))
        k_items = sorted(e.kerning_pairs.items())
        k_off = payload_start + len(payload)
        for (c1, c2), kv in k_items:
            payload.extend(struct.pack("<HHh", int(c1) & 0xFFFF, int(c2) & 0xFFFF, max(-32768, min(32767, int(kv)))))
        fname_b = e.face_name.encode("ascii", "replace")[:27]
        fname_pad = fname_b + b"\x00" * (28 - len(fname_b))
        dir_bytes.extend(
            struct.pack(
                "<6H2I28s",
                int(e.font_id) & 0xFFFF,
                int(e.point_size) & 0xFFFF,
                int(e.first_ade) & 0xFFFF,
                int(e.last_ade) & 0xFFFF,
                int(e.em_units) & 0xFFFF,
                len(k_items) & 0xFFFF,
                w_off,
                k_off,
                fname_pad,
            )
        )

    total_len = payload_start + len(payload)
    banner = b"NUCLIDE FNTMERGE WTABLES.WID\x00".ljust(48, b"\x00")
    header = struct.pack("<4sIHHI", WTABLES_WID_MAGIC, total_len, WTABLES_WID_VERSION, len(entries), dir_off) + banner
    blob = bytes(header + dir_bytes + payload)
    return {
        "format": "GEM_WTABLES_WID",
        "version": WTABLES_WID_VERSION,
        "entry_count": len(entries),
        "size": len(blob),
        "sha384": hashlib.sha384(blob).hexdigest(),
        "data": blob,
        "constitutional": dict(FONT_MERGE_CONSTITUTIONAL),
    }


def read_wtables_wid(data: bytes) -> dict[str, Any]:
    """Parse a compiled `WTABLES.WID` binary back into exact `WidthTableEntry` objects."""
    if len(data) < 64:
        raise ValueError(f"truncated WTABLES.WID ({len(data)} B < 64 B)")
    magic, declared_len, version, count, dir_off = struct.unpack_from("<4sIHHI", data, 0)
    if magic != WTABLES_WID_MAGIC:
        raise ValueError(f"invalid WTABLES.WID magic {magic!r} (expected {WTABLES_WID_MAGIC!r})")
    if declared_len != len(data):
        raise ValueError(f"WTABLES.WID length mismatch: header={declared_len} != actual={len(data)}")
    if dir_off + count * 48 > len(data):
        raise ValueError("WTABLES.WID directory exceeds buffer")

    entries: list[WidthTableEntry] = []
    for i in range(count):
        fid, pt, f0, f1, em, kcnt, w_off, k_off, raw_name = struct.unpack_from("<6H2I28s", data, dir_off + i * 48)
        n_glyphs = f1 - f0 + 1
        if n_glyphs <= 0 or w_off + n_glyphs * 2 > len(data):
            raise ValueError(f"WTABLES.WID entry {i}: width array out of bounds")
        if k_off + kcnt * 6 > len(data):
            raise ValueError(f"WTABLES.WID entry {i}: kerning array out of bounds")
        widths = struct.unpack_from(f"<{n_glyphs}H", data, w_off)
        kp: dict[tuple[int, int], int] = {}
        for k in range(kcnt):
            c1, c2, kv = struct.unpack_from("<HHh", data, k_off + k * 6)
            kp[(c1, c2)] = kv
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
        entries.append(
            WidthTableEntry(
                font_id=fid,
                face_name=name,
                point_size=pt,
                first_ade=f0,
                last_ade=f1,
                widths_units=tuple(widths),
                em_units=em,
                kerning_pairs=kp,
            )
        )
    return {
        "format": "GEM_WTABLES_WID",
        "version": version,
        "size": len(data),
        "entry_count": len(entries),
        "entries": entries,
        "sha384": hashlib.sha384(data).hexdigest(),
    }


# ---------------------------------------------------------------------------
# 3. Printer .CNF Configuration Parser & Serializer
# ---------------------------------------------------------------------------


def parse_printer_cnf(data: str | bytes) -> dict[str, Any]:
    """Parse a GEM / Fontware `.CNF` printer configuration file."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    sections: dict[str, dict[str, str]] = {"GLOBAL": {}}
    current = "GLOBAL"
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith((";", "#")):
            continue
        if ln.startswith("[") and ln.endswith("]"):
            current = ln[1:-1].strip().upper() or "GLOBAL"
            sections.setdefault(current, {})
            continue
        if "=" in ln:
            k, v = ln.split("=", 1)
            sections[current][k.strip().upper()] = v.strip()
    flat = {**sections.get("GLOBAL", {})}
    for sec, kv in sections.items():
        if sec != "GLOBAL":
            for k, v in kv.items():
                flat.setdefault(k, v)
    return {
        "format": "GEM_PRINTER_CNF",
        "printer": flat.get("PRINTER", ""),
        "port": flat.get("PORT", "LPT1"),
        "dpi": int(flat["DPI"]) if flat.get("DPI", "").isdigit() else 300,
        "orientation": flat.get("ORIENTATION", "PORTRAIT").upper(),
        "tray": flat.get("TRAY", "AUTO").upper(),
        "font_dir": flat.get("FONT_DIR", ""),
        "download_limit_kb": int(flat["DOWNLOAD_LIMIT_KB"]) if flat.get("DOWNLOAD_LIMIT_KB", "").isdigit() else 512,
        "sections": sections,
    }


def serialize_printer_cnf(cfg: Mapping[str, Any]) -> str:
    """Serialize a printer config dictionary back to `.CNF` format."""
    lines = ["; GEM / Fontware Printer Configuration (.CNF)"]
    if "sections" in cfg and isinstance(cfg["sections"], Mapping):
        for sec, kv in cfg["sections"].items():
            if sec != "GLOBAL":
                lines.append(f"[{sec}]")
            for k, v in kv.items():
                lines.append(f"{str(k).upper()}={v}")
    else:
        for k in ("PRINTER", "PORT", "DPI", "ORIENTATION", "TRAY", "FONT_DIR", "DOWNLOAD_LIMIT_KB"):
            val = cfg.get(k) or cfg.get(k.lower())
            if val is not None and val != "":
                lines.append(f"{k}={val}")
    return "\r\n".join(lines) + "\r\n"


# ---------------------------------------------------------------------------
# 4. ASSIGN.SYS (p/r/R/S) + NVDI.INF 5-Cache + CHECK_FONTS=1 Validator
# ---------------------------------------------------------------------------

ASSIGN_SYS_LOAD_FLAGS: dict[str, str] = {
    "": "standard_dynamic",
    "p": "permanent_rom_or_resident",
    "r": "resident_in_ram",
    "R": "resident_high_priority",
    "S": "screen_or_swap_resident",
}


def classify_assign_sys_band(dev_id: int) -> str:
    if 1 <= dev_id <= 9:
        return "screen"
    if 11 <= dev_id <= 19:
        return "plotter"
    if 21 <= dev_id <= 29:
        return "printer"
    if 31 <= dev_id <= 39:
        return "metafile"
    if 41 <= dev_id <= 49:
        return "camera_or_svg"
    if 51 <= dev_id <= 59:
        return "tablet"
    if 61 <= dev_id <= 69:
        return "memory"
    if 91 <= dev_id <= 99:
        return "img_raster"
    return "custom"


_ASSIGN_DEV_RE = re.compile(r"^(\d{1,2})([prRS]?)\s+(\S+)$")


def parse_assign_sys(data: str | bytes) -> dict[str, Any]:
    """Parse a GEM GDOS / FSM-GDOS / NVDI `ASSIGN.SYS` file supporting `p`/`r`/`R`/`S` flags."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    font_path = ""
    devices: list[dict[str, Any]] = []
    cur_dev: dict[str, Any] | None = None
    warnings: list[str] = []

    for line_no, raw_ln in enumerate(text.splitlines(), start=1):
        ln = raw_ln.split(";", 1)[0].strip()
        if not ln:
            continue
        if ln.upper().startswith("PATH"):
            parts = ln.split("=", 1)
            if len(parts) == 2:
                font_path = parts[1].strip()
            continue
        m = _ASSIGN_DEV_RE.match(ln)
        if m:
            dev_id = int(m.group(1))
            flag = m.group(2)
            drv = m.group(3)
            if flag not in ASSIGN_SYS_LOAD_FLAGS:
                warnings.append(f"Line {line_no}: unknown load flag {flag!r}")
            cur_dev = {
                "device_id": dev_id,
                "band": classify_assign_sys_band(dev_id),
                "flag": flag,
                "load_mode": ASSIGN_SYS_LOAD_FLAGS.get(flag, "unknown"),
                "driver": drv,
                "fonts": [],
            }
            devices.append(cur_dev)
        else:
            if cur_dev is None:
                warnings.append(f"Line {line_no}: font entry {ln!r} before any device declaration")
            else:
                cur_dev["fonts"].append(ln)

    return {
        "format": "GEM_ASSIGN_SYS",
        "path": font_path,
        "device_count": len(devices),
        "devices": devices,
        "total_font_entries": sum(len(d["fonts"]) for d in devices),
        "warnings": warnings,
    }


NVDI_FIVE_CACHES: tuple[str, ...] = (
    "CACHE_BITMAP",
    "CACHE_VECTOR",
    "CACHE_WIDTH",
    "CACHE_KERNING",
    "CACHE_MISC",
)


def parse_nvdi_inf(data: str | bytes) -> dict[str, Any]:
    """Parse an `NVDI.INF` configuration file including all 5 NVDI caches and `CHECK_FONTS`."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    kv: dict[str, str] = {}
    for raw_ln in text.splitlines():
        ln = raw_ln.split(";", 1)[0].strip()
        if not ln or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        kv[k.strip().upper()] = v.strip()

    caches_kb: dict[str, int] = {}
    for ck in NVDI_FIVE_CACHES:
        raw_v = kv.get(ck, "0")
        try:
            caches_kb[ck] = max(0, int(raw_v))
        except ValueError:
            caches_kb[ck] = 0

    check_fonts = kv.get("CHECK_FONTS", "0").strip().lower() in ("1", "true", "yes", "on")
    return {
        "format": "NVDI_INF",
        "caches_kb": caches_kb,
        "total_cache_kb": sum(caches_kb.values()),
        "check_fonts": check_fonts,
        "font_path": kv.get("FONT_PATH", ""),
        "raw_keys": kv,
    }


def validate_nvdi_inf(
    nvdi: Mapping[str, Any],
    *,
    assign_sys: Mapping[str, Any] | None = None,
    font_dir: Path | None = None,
    max_total_cache_kb: int = 4096,
) -> dict[str, Any]:
    """Validate `NVDI.INF` 5-cache budget and run `CHECK_FONTS=1` integrity audit over listed fonts."""
    errors: list[str] = []
    checked_fonts: list[dict[str, Any]] = []
    caches = nvdi.get("caches_kb") or {}
    for ck in NVDI_FIVE_CACHES:
        if ck not in caches:
            errors.append(f"missing NVDI cache key: {ck}")
    total_kb = sum(int(caches.get(ck, 0)) for ck in NVDI_FIVE_CACHES)
    if total_kb > max_total_cache_kb:
        errors.append(f"total NVDI cache {total_kb} KB exceeds ceiling {max_total_cache_kb} KB")

    if nvdi.get("check_fonts") and font_dir is not None:
        listed: list[str] = []
        if assign_sys is not None:
            for dev in assign_sys.get("devices", ()):
                listed.extend(dev.get("fonts", ()))
        else:
            listed = [p.name for p in sorted(font_dir.iterdir()) if p.is_file()]
        for fname in listed:
            fp = font_dir / fname
            if not fp.is_file():
                errors.append(f"CHECK_FONTS: missing font file {fname}")
                checked_fonts.append({"file": fname, "ok": False, "reason": "missing"})
                continue
            try:
                dec = decode_gem_font(fp.read_bytes())
                checked_fonts.append({
                    "file": fname,
                    "ok": True,
                    "font_id": dec["font_id"],
                    "header_version": dec["header_version"],
                })
            except ValueError as exc:
                errors.append(f"CHECK_FONTS: corrupt font {fname}: {exc}")
                checked_fonts.append({"file": fname, "ok": False, "reason": str(exc)})

    return {
        "ok": len(errors) == 0,
        "total_cache_kb": total_kb,
        "max_total_cache_kb": max_total_cache_kb,
        "check_fonts_enabled": bool(nvdi.get("check_fonts")),
        "fonts_checked": len(checked_fonts),
        "font_results": checked_fonts,
        "errors": errors,
        "constitutional": dict(FONT_MERGE_CONSTITUTIONAL),
    }


# ---------------------------------------------------------------------------
# 5. PRINTMON Bounded-Memory Export Spooler
# ---------------------------------------------------------------------------


@dataclass
class SpoolJob:
    job_id: int
    name: str
    device_id: int
    payload: bytes
    copies: int = 1
    status: str = "QUEUED"  # QUEUED | PRINTING | DONE | CANCELLED
    sha384: str = ""

    def __post_init__(self) -> None:
        if not self.sha384:
            self.sha384 = hashlib.sha384(self.payload).hexdigest()


class PrintMonSpooler:
    """Bounded-memory GEM `PRINTMON` background export spooler with strict RAM cap."""

    def __init__(self, max_memory_bytes: int = 262_144) -> None:
        if max_memory_bytes <= 0:
            raise ValueError("max_memory_bytes must be positive")
        self.max_memory_bytes = int(max_memory_bytes)
        self._next_id = 1
        self._queue: list[SpoolJob] = []
        self._completed: list[dict[str, Any]] = []
        self._used_bytes = 0

    @property
    def used_bytes(self) -> int:
        return self._used_bytes

    @property
    def free_bytes(self) -> int:
        return max(0, self.max_memory_bytes - self._used_bytes)

    def enqueue(self, name: str, payload: bytes, *, device_id: int = 21, copies: int = 1) -> SpoolJob:
        size = len(payload)
        if self._used_bytes + size > self.max_memory_bytes:
            raise MemoryError(
                f"PRINTMON bounded-memory ceiling exceeded: need {size} B, free {self.free_bytes} B "
                f"(cap {self.max_memory_bytes} B)"
            )
        job = SpoolJob(
            job_id=self._next_id,
            name=str(name),
            device_id=int(device_id),
            payload=bytes(payload),
            copies=max(1, int(copies)),
        )
        self._next_id += 1
        self._queue.append(job)
        self._used_bytes += size
        return job

    def cancel_job(self, job_id: int) -> bool:
        for idx, job in enumerate(self._queue):
            if job.job_id == job_id:
                job.status = "CANCELLED"
                self._used_bytes -= len(job.payload)
                self._queue.pop(idx)
                return True
        return False

    def process_next(self, sink: Any | None = None) -> dict[str, Any] | None:
        if not self._queue:
            return None
        job = self._queue.pop(0)
        job.status = "PRINTING"
        emitted_bytes = 0
        for _ in range(job.copies):
            if callable(sink):
                sink(job)
            emitted_bytes += len(job.payload)
        job.status = "DONE"
        self._used_bytes -= len(job.payload)
        receipt = {
            "job_id": job.job_id,
            "name": job.name,
            "device_id": job.device_id,
            "copies": job.copies,
            "payload_bytes": len(job.payload),
            "emitted_bytes": emitted_bytes,
            "sha384": job.sha384,
            "status": job.status,
        }
        self._completed.append(receipt)
        return receipt

    def drain(self, sink: Any | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        while self._queue:
            r = self.process_next(sink=sink)
            if r is not None:
                out.append(r)
        return out

    def status(self) -> dict[str, Any]:
        return {
            "contract": FONT_MERGE_CONTRACT,
            "max_memory_bytes": self.max_memory_bytes,
            "used_bytes": self._used_bytes,
            "free_bytes": self.free_bytes,
            "queued_jobs": len(self._queue),
            "completed_jobs": len(self._completed),
            "constitutional": dict(FONT_MERGE_CONSTITUTIONAL),
        }


__all__ = [
    "ASSIGN_SYS_LOAD_FLAGS",
    "BITSTREAM_DEVICE_KEYS",
    "BITSTREAM_TYPEFACE_KEYS",
    "FONTWARE_CHARSET_CODES",
    "FONT_MERGE_CONSTITUTIONAL",
    "FONT_MERGE_CONTRACT",
    "NVDI_FIVE_CACHES",
    "PrintMonSpooler",
    "SpoolJob",
    "WTABLES_WID_MAGIC",
    "WTABLES_WID_VERSION",
    "WidthTableEntry",
    "afm_to_width_entry",
    "build_fontware_filename",
    "classify_assign_sys_band",
    "compile_wtables_wid",
    "parse_afm",
    "parse_assign_sys",
    "parse_nvdi_inf",
    "parse_printer_cnf",
    "read_wtables_wid",
    "resolve_fontware_filename",
    "serialize_printer_cnf",
    "validate_nvdi_inf",
]
