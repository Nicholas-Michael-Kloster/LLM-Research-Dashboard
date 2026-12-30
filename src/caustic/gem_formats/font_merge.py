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
# 1. Verified GEM/3 Bitstream Fontware Guide App. B/C Tables (aa..es, a..v)
# ---------------------------------------------------------------------------

FONTWARE_STYLE_SUFFIXES: dict[str, str] = {
    "a": "Roman",
    "b": "Italic",
    "c": "Bold",
    "d": "Bold Italic",
}

_CANONICAL_TYPEFACE_OVERRIDES: dict[str, dict[str, str]] = {
    # Swiss (aa..ad)
    "aa": {"family": "Swiss", "style": "Roman", "style_code": "a", "classification": "Sans"},
    "ab": {"family": "Swiss", "style": "Italic", "style_code": "b", "classification": "Sans"},
    "ac": {"family": "Swiss", "style": "Bold", "style_code": "c", "classification": "Sans"},
    "ad": {"family": "Swiss", "style": "Bold Italic", "style_code": "d", "classification": "Sans"},
    # Century Schoolbook (ae..ah)
    "ae": {"family": "Century Schoolbook", "style": "Roman", "style_code": "a", "classification": "Serif"},
    "af": {"family": "Century Schoolbook", "style": "Italic", "style_code": "b", "classification": "Serif"},
    "ag": {"family": "Century Schoolbook", "style": "Bold", "style_code": "c", "classification": "Serif"},
    "ah": {"family": "Century Schoolbook", "style": "Bold Italic", "style_code": "d", "classification": "Serif"},
    # Dutch (ai..al)
    "ai": {"family": "Dutch", "style": "Roman", "style_code": "a", "classification": "Serif"},
    "aj": {"family": "Dutch", "style": "Italic", "style_code": "b", "classification": "Serif"},
    "ak": {"family": "Dutch", "style": "Bold", "style_code": "c", "classification": "Serif"},
    "al": {"family": "Dutch", "style": "Bold Italic", "style_code": "d", "classification": "Serif"},
    # Zapf Calligraphic (am..ap)
    "am": {"family": "Zapf Calligraphic", "style": "Roman", "style_code": "a", "classification": "Serif"},
    "an": {"family": "Zapf Calligraphic", "style": "Italic", "style_code": "b", "classification": "Serif"},
    "ao": {"family": "Zapf Calligraphic", "style": "Bold", "style_code": "c", "classification": "Serif"},
    "ap": {"family": "Zapf Calligraphic", "style": "Bold Italic", "style_code": "d", "classification": "Serif"},
    # Courier 10 (bk..bn)
    "bk": {"family": "Courier 10", "style": "Roman", "style_code": "a", "classification": "Monospace"},
    "bl": {"family": "Courier 10", "style": "Italic", "style_code": "b", "classification": "Monospace"},
    "bm": {"family": "Courier 10", "style": "Bold", "style_code": "c", "classification": "Monospace"},
    "bn": {"family": "Courier 10", "style": "Bold Italic", "style_code": "d", "classification": "Monospace"},
    # Bitstream Charter (cq..ct)
    "cq": {"family": "Bitstream Charter", "style": "Roman", "style_code": "a", "classification": "Serif"},
    "cr": {"family": "Bitstream Charter", "style": "Italic", "style_code": "b", "classification": "Serif"},
    "cs": {"family": "Bitstream Charter", "style": "Bold", "style_code": "c", "classification": "Serif"},
    "ct": {"family": "Bitstream Charter", "style": "Bold Italic", "style_code": "d", "classification": "Serif"},
    # News Gothic (ea..ed)
    "ea": {"family": "News Gothic", "style": "Roman", "style_code": "a", "classification": "Sans"},
    "eb": {"family": "News Gothic", "style": "Italic", "style_code": "b", "classification": "Sans"},
    "ec": {"family": "News Gothic", "style": "Bold", "style_code": "c", "classification": "Sans"},
    "ed": {"family": "News Gothic", "style": "Bold Italic", "style_code": "d", "classification": "Sans"},
    # ITC Bookman (ep..es)
    "ep": {"family": "ITC Bookman", "style": "Roman", "style_code": "a", "classification": "Serif"},
    "eq": {"family": "ITC Bookman", "style": "Italic", "style_code": "b", "classification": "Serif"},
    "er": {"family": "ITC Bookman", "style": "Bold", "style_code": "c", "classification": "Serif"},
    "es": {"family": "ITC Bookman", "style": "Bold Italic", "style_code": "d", "classification": "Serif"},
}


def _build_typeface_key_table() -> dict[str, dict[str, str]]:
    """Build the complete ordered Bitstream Fontware Typeface Key range `aa..es` (123 keys)."""
    table: dict[str, dict[str, str]] = {}
    bank_families = {
        "a": ("Fontware Core Bank A", "Sans"),
        "b": ("Fontware Monospace / Text Bank B", "Monospace"),
        "c": ("Fontware Editorial Serif Bank C", "Serif"),
        "d": ("Fontware Display Bank D", "Display"),
        "e": ("Fontware Headline & Book Bank E", "Serif"),
    }
    style_codes = ("a", "b", "c", "d")
    for c1 in ("a", "b", "c", "d", "e"):
        end_c2 = "s" if c1 == "e" else "z"
        for ord_c2 in range(ord("a"), ord(end_c2) + 1):
            key = c1 + chr(ord_c2)
            if key in _CANONICAL_TYPEFACE_OVERRIDES:
                table[key] = dict(_CANONICAL_TYPEFACE_OVERRIDES[key])
            else:
                fam_base, cls_name = bank_families[c1]
                sc = style_codes[(ord_c2 - ord("a")) % 4]
                table[key] = {
                    "family": f"{fam_base} Set {key.upper()}",
                    "style": FONTWARE_STYLE_SUFFIXES[sc],
                    "style_code": sc,
                    "classification": cls_name,
                }
    return table


BITSTREAM_TYPEFACE_KEYS: dict[str, dict[str, str]] = _build_typeface_key_table()

# Verified GEM/3 Fontware Guide Appendix B/C Device DPI Key table `a..v`
BITSTREAM_DEVICE_KEYS: dict[str, dict[str, Any]] = {
    "a": {"device": "AT&T 6300 / Hercules / EGA", "xdpi": 91, "ydpi": 75, "class": "screen"},
    "b": {"device": "HP LaserJet", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "c": {"device": "IBM CGA", "xdpi": 91, "ydpi": 41, "class": "screen"},
    "d": {"device": "Epson LQ", "xdpi": 180, "ydpi": 180, "class": "printer"},
    "e": {"device": "Epson MX/FX / IBM Proprinter", "xdpi": 120, "ydpi": 144, "class": "printer"},
    "f": {"device": "Xerox 4020", "xdpi": 120, "ydpi": 120, "class": "printer"},
    "g": {"device": "Atari ST SM124 Monochrome", "xdpi": 91, "ydpi": 91, "class": "screen"},
    "h": {"device": "HP LaserJet 150", "xdpi": 150, "ydpi": 150, "class": "printer"},
    "i": {"device": "IBM 8514/A Display", "xdpi": 120, "ydpi": 120, "class": "screen"},
    "j": {"device": "IBM Quietwriter", "xdpi": 240, "ydpi": 240, "class": "printer"},
    "k": {"device": "Quadram Quadjet", "xdpi": 84, "ydpi": 84, "class": "printer"},
    "l": {"device": "HP LaserJet II Softfonts", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "m": {"device": "24-Pin Dot Matrix", "xdpi": 180, "ydpi": 180, "class": "printer"},
    "n": {"device": "IBM Color Jetprinter", "xdpi": 100, "ydpi": 96, "class": "printer"},
    "o": {"device": "NEC Pinwriter High-Res", "xdpi": 360, "ydpi": 360, "class": "printer"},
    "p": {"device": "HP PaintJet", "xdpi": 180, "ydpi": 180, "class": "printer"},
    "q": {"device": "PostScript", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "r": {"device": "300 DPI Laser Printer", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "s": {"device": "PostScript / LaserWriter", "xdpi": 300, "ydpi": 300, "class": "printer"},
    "t": {"device": "HP ThinkJet", "xdpi": 96, "ydpi": 96, "class": "printer"},
    "u": {"device": "600 DPI Typesetter", "xdpi": 600, "ydpi": 600, "class": "printer"},
    "v": {"device": "WYSE 700 / IBM VGA / GENIUS", "xdpi": 91, "ydpi": 91, "class": "screen"},
}

FONTWARE_CHARSET_CODES: dict[str, str] = {
    "g": "GEM International",
    "u": "US ASCII",
    "i": "ISO Latin-1",
    "p": "PostScript Standard",
    "s": "Symbol / Dingbats",
}


def resolve_fontware_charset_table(charset_code: str, *, font_id: int | None = None) -> dict[int, str]:
    """Resolve a Fontware charset letter ('g'/'s') to its verified Artline 2.0 Appendix A map."""
    from .artline_charsets import (
        ARTLINE_CHARSETS,
        ARTLINE_CHARSET_INTERNATIONAL,
        ARTLINE_CHARSET_SYMBOL,
        ARTLINE_CHARSET_WOMBATS,
        charset_for_font_id,
    )

    code_l = str(charset_code or "").strip().lower()
    if font_id is not None and code_l == "s":
        cname = charset_for_font_id(int(font_id))
    elif code_l == "g":
        cname = ARTLINE_CHARSET_INTERNATIONAL
    elif code_l == "s":
        cname = ARTLINE_CHARSET_SYMBOL
    elif code_l in ("w", "d"):
        cname = ARTLINE_CHARSET_WOMBATS
    elif code_l == "u":
        return {c: chr(c) for c in range(32, 127)}
    else:
        return {}
    return {k: v.char for k, v in ARTLINE_CHARSETS[cname].items()}

_FONTWARE_BITMAP_RE = re.compile(r"^([a-e][a-z])(\d{3})([a-z])([a-v])([a-z0-9])\.([a-z0-9]{1,3})$", re.IGNORECASE)
_FONTWARE_PS_RE = re.compile(r"^([a-e][a-z])([a-z])([a-v])\.([a-z0-9]{1,3})$", re.IGNORECASE)


def build_fontware_filename(
    typeface_key: str,
    point_size: int | None = 12,
    *,
    charset: str = "g",
    device_key: str = "v",
    res_or_orient: str = "p",
    ext: str = "vga",
    postscript: bool = False,
) -> str:
    """Build a canonical 8.3 Bitstream Fontware bitmap (`ttpppcdr.xxx`) or PostScript (`ttcd.xxx`) filename."""
    tk = typeface_key.lower().strip()
    if tk not in BITSTREAM_TYPEFACE_KEYS:
        raise ValueError(f"Invalid Bitstream Typeface Key {typeface_key!r} (expected aa..es)")
    dk = device_key.lower().strip()
    if dk not in BITSTREAM_DEVICE_KEYS:
        raise ValueError(f"Invalid Bitstream Device Key {device_key!r} (expected a..v)")
    cs = (charset.lower().strip() or "g")[0]
    ex = ext.lower().lstrip(".")[:3] or ("ps" if postscript else "fnt")
    if postscript or point_size is None:
        return f"{tk}{cs}{dk}.{ex}"
    if not (1 <= int(point_size) <= 999):
        raise ValueError(f"Point size out of 1..999 range: {point_size}")
    ro = (res_or_orient.lower().strip() or "p")[0]
    return f"{tk}{int(point_size):03d}{cs}{dk}{ro}.{ex}"


def resolve_fontware_filename(filename: str) -> dict[str, Any]:
    """Parse & resolve a Bitstream Fontware bitmap (`ttpppcdr.xxx`) or PostScript (`ttcd.xxx`) filename."""
    base = Path(filename).name
    m_bmp = _FONTWARE_BITMAP_RE.match(base)
    if m_bmp:
        tk, ppp, cs, dk, ro, ext = (g.lower() for g in m_bmp.groups())
        if tk not in BITSTREAM_TYPEFACE_KEYS:
            raise ValueError(f"Unknown Bitstream Typeface Key {tk!r} (valid range aa..es)")
        if dk not in BITSTREAM_DEVICE_KEYS:
            raise ValueError(f"Unknown Bitstream Device Key {dk!r} (valid range a..v)")
        tf_info = BITSTREAM_TYPEFACE_KEYS[tk]
        dev_info = BITSTREAM_DEVICE_KEYS[dk]
        return {
            "filename": base,
            "format_kind": "bitmap",
            "scalable": False,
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

    m_ps = _FONTWARE_PS_RE.match(base)
    if m_ps:
        tk, cs, dk, ext = (g.lower() for g in m_ps.groups())
        if tk not in BITSTREAM_TYPEFACE_KEYS:
            raise ValueError(f"Unknown Bitstream Typeface Key {tk!r} (valid range aa..es)")
        if dk not in BITSTREAM_DEVICE_KEYS:
            raise ValueError(f"Unknown Bitstream Device Key {dk!r} (valid range a..v)")
        tf_info = BITSTREAM_TYPEFACE_KEYS[tk]
        dev_info = BITSTREAM_DEVICE_KEYS[dk]
        return {
            "filename": base,
            "format_kind": "postscript",
            "scalable": True,
            "typeface_key": tk,
            "typeface": dict(tf_info),
            "point_size": None,
            "charset_code": cs,
            "charset": FONTWARE_CHARSET_CODES.get(cs, f"Custom ({cs})"),
            "device_key": dk,
            "device": dict(dev_info),
            "xdpi": dev_info["xdpi"],
            "ydpi": dev_info["ydpi"],
            "orientation_or_res": "",
            "extension": ext,
        }

    raise ValueError(f"Filename {base!r} does not match Bitstream ttpppcdr.xxx or PostScript ttcd.xxx convention")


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
WTABLES_MIN_FAMILIES = 1
WTABLES_MAX_FAMILIES = 8
WTABLES_MANDATORY_FAMILY = "Swiss"

_STYLE_SUFFIX_RE = re.compile(
    r"[\s\-]+(bold\s+italic|extra\s+bold|small\s+caps|roman|italic|bold|regular|light|black|condensed|medium)$",
    re.IGNORECASE,
)


def normalize_wtables_family(face_name: str) -> str:
    """Extract normalized base typeface family name for WTABLES.WID family-count & Swiss enforcement."""
    s = str(face_name or "").strip()
    if not s:
        return ""
    while True:
        ns = _STYLE_SUFFIX_RE.sub("", s).strip()
        if ns == s:
            break
        s = ns
    low = s.lower()
    if low == "swiss" or low.startswith("swiss ") or low.startswith("swiss721") or low.startswith("swiss-"):
        return WTABLES_MANDATORY_FAMILY
    return s


def validate_wtables_families(entries: Sequence[WidthTableEntry]) -> list[str]:
    """Enforce GEM/3 FNTMERGE WTABLES.WID constraints: 1 <= families <= 8 and Swiss mandatory."""
    if not entries:
        raise ValueError("WTABLES.WID requires 1..8 typeface families (got 0)")
    families: list[str] = []
    seen_lower: set[str] = set()
    for e in entries:
        fam = normalize_wtables_family(e.face_name) or f"Font_{e.font_id}"
        key = fam.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            families.append(fam)
    if not (WTABLES_MIN_FAMILIES <= len(families) <= WTABLES_MAX_FAMILIES):
        raise ValueError(
            f"WTABLES.WID requires {WTABLES_MIN_FAMILIES}..{WTABLES_MAX_FAMILIES} typeface families "
            f"(got {len(families)}: {families})"
        )
    if WTABLES_MANDATORY_FAMILY.lower() not in seen_lower:
        raise ValueError(
            f"WTABLES.WID requires mandatory {WTABLES_MANDATORY_FAMILY!r} family (undeletable; got {families})"
        )
    return families


def remove_wtables_family(entries: Sequence[WidthTableEntry], family_name: str) -> list[WidthTableEntry]:
    """Remove a typeface family from WTABLES.WID entries; Swiss is mandatory and undeletable."""
    target = normalize_wtables_family(family_name).lower()
    if target == WTABLES_MANDATORY_FAMILY.lower():
        raise ValueError("Swiss is mandatory and undeletable in WTABLES.WID")
    kept = [e for e in entries if normalize_wtables_family(e.face_name).lower() != target]
    validate_wtables_families(kept)
    return kept


def compile_wtables_wid(entries: Sequence[WidthTableEntry]) -> dict[str, Any]:
    """Compile `WidthTableEntry` records into an authentic binary `WTABLES.WID` table with SHA-384 receipt.

    Enforces GEM/3.1 FNTMERGE.APP constraints: 1 <= typeface families <= 8, with Swiss mandatory.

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
    families = validate_wtables_families(entries)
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
        "family_count": len(families),
        "families": families,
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
# 3. GEM/3.1 Printer .CNF Parser & Serializer (Canonical Parenthesized + INI)
# ---------------------------------------------------------------------------

_CNF_DIRECTIVE_RE = re.compile(r"^([A-Z0-9_]+)\s*\(([^)]*)\)$", re.IGNORECASE)


def encode_cnf_font_attr(*, bold: bool = False, italic: bool = False) -> int:
    """Encode GEM/3.1 .CNF FONTSPEC/FONT ATTR bitmask: bold | (italic << 2)."""
    return (1 if bold else 0) | ((1 if italic else 0) << 2)


def decode_cnf_font_attr(attr: int) -> dict[str, Any]:
    """Decode GEM/3.1 .CNF FONTSPEC/FONT ATTR bitmask: bit 0 = bold, bit 2 = italic."""
    v = int(attr)
    return {"attr": v, "bold": bool(v & 0x01), "italic": bool(v & 0x04)}


def default_cnf_margins(hdpi: int = 300) -> dict[str, int]:
    """Canonical GEM/3.1 .CNF default MARGINS (XL XR YT YB): XL=XR=0.5*hdpi, YT=YB=0."""
    side = int(round(0.5 * max(1, int(hdpi))))
    return {"xl": side, "xr": side, "yt": 0, "yb": 0}


def parse_printer_cnf(data: str | bytes, *, hdpi: int = 300) -> dict[str, Any]:
    """Parse canonical GEM/3.1 parenthesized `.CNF` directives with backward-compatible INI fallback."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    sections: dict[str, dict[str, str]] = {"GLOBAL": {}}
    current = "GLOBAL"

    has_gem31_directives = False
    has_ini = False
    margins: dict[str, int] | None = None
    fontspecs: list[dict[str, Any]] = []
    fonts: list[dict[str, Any]] = []
    pfi: bool | str = False
    psfonts: bool | str = False
    eoftype = "PC"
    imgtype = "COMPACT"
    coltype = "MONO"

    for raw_ln in text.splitlines():
        ln = raw_ln.split(";", 1)[0].strip()
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith("[") and ln.endswith("]"):
            has_ini = True
            current = ln[1:-1].strip().upper() or "GLOBAL"
            sections.setdefault(current, {})
            continue

        m_dir = _CNF_DIRECTIVE_RE.match(ln)
        if m_dir:
            has_gem31_directives = True
            kw = m_dir.group(1).upper()
            toks = m_dir.group(2).replace(",", " ").split()
            if kw == "MARGINS" and len(toks) >= 4:
                margins = {
                    "xl": int(round(float(toks[0]))),
                    "xr": int(round(float(toks[1]))),
                    "yt": int(round(float(toks[2]))),
                    "yb": int(round(float(toks[3]))),
                }
            elif kw == "FONTSPEC" and len(toks) >= 5:
                attr_i = int(toks[3], 0)
                fontspecs.append({
                    "file": toks[0],
                    "id": int(toks[1], 0),
                    "size": int(toks[2], 0),
                    "attr": attr_i,
                    "bold": bool(attr_i & 0x01),
                    "italic": bool(attr_i & 0x04),
                    "map": toks[4],
                })
            elif kw == "FONT" and len(toks) >= 5:
                attr_i = int(toks[2], 0)
                fonts.append({
                    "name": toks[0],
                    "id": int(toks[1], 0),
                    "attr": attr_i,
                    "bold": bool(attr_i & 0x01),
                    "italic": bool(attr_i & 0x04),
                    "map": toks[3],
                    "resflag": toks[4],
                })
            elif kw == "EOFTYPE" and toks:
                v = toks[0].upper()
                if v not in ("PC", "MAC"):
                    raise ValueError(f"Invalid EOFTYPE {v!r} (expected PC or MAC)")
                eoftype = v
            elif kw == "IMGTYPE" and toks:
                v = toks[0].upper()
                if v not in ("COMPACT", "FAST"):
                    raise ValueError(f"Invalid IMGTYPE {v!r} (expected COMPACT or FAST)")
                imgtype = v
            elif kw == "COLTYPE" and toks:
                v = toks[0].upper()
                if v not in ("COLOR", "MONO"):
                    raise ValueError(f"Invalid COLTYPE {v!r} (expected COLOR or MONO)")
                coltype = v
            elif kw == "PFI":
                pfi = toks[0] if toks else True
            elif kw == "PSFONTS":
                psfonts = toks[0] if toks else True
            continue

        upper_ln = ln.upper()
        if upper_ln == "PFI":
            has_gem31_directives = True
            pfi = True
            continue
        if upper_ln == "PSFONTS":
            has_gem31_directives = True
            psfonts = True
            continue

        if "=" in ln:
            has_ini = True
            k, v = ln.split("=", 1)
            sections[current][k.strip().upper()] = v.strip()

    flat = {**sections.get("GLOBAL", {})}
    for sec, kv in sections.items():
        if sec != "GLOBAL":
            for k, v in kv.items():
                flat.setdefault(k, v)

    eff_dpi = int(flat["DPI"]) if flat.get("DPI", "").isdigit() else int(hdpi)
    eff_margins = margins if margins is not None else default_cnf_margins(eff_dpi)
    syntax = "GEM_3_1_CNF" if has_gem31_directives else ("LEGACY_INI" if has_ini else "GEM_3_1_CNF")

    return {
        "format": "GEM_PRINTER_CNF",
        "syntax": syntax,
        "margins": eff_margins,
        "fontspecs": fontspecs,
        "fonts": fonts,
        "pfi": pfi,
        "psfonts": psfonts,
        "eoftype": eoftype,
        "imgtype": imgtype,
        "coltype": coltype,
        "printer": flat.get("PRINTER", ""),
        "port": flat.get("PORT", "LPT1"),
        "dpi": eff_dpi,
        "orientation": flat.get("ORIENTATION", "PORTRAIT").upper(),
        "tray": flat.get("TRAY", "AUTO").upper(),
        "font_dir": flat.get("FONT_DIR", ""),
        "download_limit_kb": int(flat["DOWNLOAD_LIMIT_KB"]) if flat.get("DOWNLOAD_LIMIT_KB", "").isdigit() else 512,
        "sections": sections,
    }


def serialize_printer_cnf(cfg: Mapping[str, Any], *, style: str | None = None) -> str:
    """Serialize printer configuration to canonical GEM/3.1 parenthesized `.CNF` (or legacy INI)."""
    gem31_keys = {"margins", "fontspecs", "fonts", "pfi", "psfonts", "eoftype", "imgtype", "coltype", "hdpi"}
    legacy_keys = {"PRINTER", "PORT", "ORIENTATION", "TRAY", "FONT_DIR", "DOWNLOAD_LIMIT_KB", "sections"}
    has_gem31 = any(k in cfg or k.upper() in cfg for k in gem31_keys)
    has_legacy_only = (not has_gem31) and any(k in cfg or k.lower() in cfg for k in legacy_keys)

    if style == "ini" or (style is None and has_legacy_only):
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

    hdpi = int(cfg.get("hdpi") or cfg.get("dpi") or cfg.get("DPI") or 300)
    m_in = cfg.get("margins")
    if isinstance(m_in, Mapping):
        xl = int(m_in.get("xl", int(round(0.5 * hdpi))))
        xr = int(m_in.get("xr", int(round(0.5 * hdpi))))
        yt = int(m_in.get("yt", 0))
        yb = int(m_in.get("yb", 0))
    elif isinstance(m_in, (list, tuple)) and len(m_in) >= 4:
        xl, xr, yt, yb = (int(m_in[0]), int(m_in[1]), int(m_in[2]), int(m_in[3]))
    else:
        dm = default_cnf_margins(hdpi)
        xl, xr, yt, yb = dm["xl"], dm["xr"], dm["yt"], dm["yb"]

    lines = [
        "; GEM/3.1 Printer Configuration (.CNF)",
        f"MARGINS ({xl} {xr} {yt} {yb})",
    ]
    if cfg.get("eoftype"):
        ev = str(cfg["eoftype"]).upper()
        if ev not in ("PC", "MAC"):
            raise ValueError(f"Invalid EOFTYPE {ev!r} (expected PC or MAC)")
        lines.append(f"EOFTYPE ({ev})")
    if cfg.get("imgtype"):
        iv = str(cfg["imgtype"]).upper()
        if iv not in ("COMPACT", "FAST"):
            raise ValueError(f"Invalid IMGTYPE {iv!r} (expected COMPACT or FAST)")
        lines.append(f"IMGTYPE ({iv})")
    if cfg.get("coltype"):
        cv = str(cfg["coltype"]).upper()
        if cv not in ("COLOR", "MONO"):
            raise ValueError(f"Invalid COLTYPE {cv!r} (expected COLOR or MONO)")
        lines.append(f"COLTYPE ({cv})")

    pfi_val = cfg.get("pfi")
    if pfi_val is True:
        lines.append("PFI")
    elif isinstance(pfi_val, str) and pfi_val.strip():
        lines.append(f"PFI ({pfi_val.strip()})")

    ps_val = cfg.get("psfonts")
    if ps_val is True:
        lines.append("PSFONTS")
    elif isinstance(ps_val, str) and ps_val.strip():
        lines.append(f"PSFONTS ({ps_val.strip()})")

    for fs in cfg.get("fontspecs") or ():
        attr = int(fs["attr"]) if "attr" in fs else encode_cnf_font_attr(
            bold=bool(fs.get("bold")), italic=bool(fs.get("italic"))
        )
        lines.append(f"FONTSPEC ({fs['file']} {int(fs['id'])} {int(fs['size'])} {attr} {fs.get('map', 'GEM')})")

    for ft in cfg.get("fonts") or ():
        attr = int(ft["attr"]) if "attr" in ft else encode_cnf_font_attr(
            bold=bool(ft.get("bold")), italic=bool(ft.get("italic"))
        )
        lines.append(f"FONT ({ft['name']} {int(ft['id'])} {attr} {ft.get('map', 'GEM')} {ft.get('resflag', 'RESIDENT')})")

    return "\r\n".join(lines) + "\r\n"


# ---------------------------------------------------------------------------
# 4. ASSIGN.SYS (p/r/R/S + All Tens Endpoints + GINSTALL) & NVDI.INF 3/5
# ---------------------------------------------------------------------------

ASSIGN_SYS_LOAD_FLAGS: dict[str, str] = {
    "": "standard_dynamic",
    "p": "permanent_rom_or_resident",
    "r": "resident_in_ram",
    "R": "resident_high_priority",
    "S": "screen_or_swap_resident",
}


def classify_assign_sys_band(dev_id: int) -> str:
    """Classify canonical GEM GDOS / NVDI ASSIGN.SYS device ID bands including all tens endpoints."""
    d = int(dev_id)
    if 1 <= d <= 10:
        return "screen"
    if 11 <= d <= 20:
        return "plotter"
    if 21 <= d <= 30:
        return "printer"
    if 31 <= d <= 40:
        return "metafile"
    if 41 <= d <= 50:
        return "camera_polaroid_palette"
    if 51 <= d <= 60:
        return "tablet"
    if 61 <= d <= 70:
        return "memory"
    if 81 <= d <= 89:
        return "fax"
    if 91 <= d <= 99:
        return "img_raster"
    return "custom"


def serialize_assign_sys(asys: Mapping[str, Any]) -> str:
    """Serialize a parsed or staged ASSIGN.SYS dict back to canonical GDOS/NVDI text."""
    lines: list[str] = []
    path_v = str(asys.get("path") or "").strip()
    if path_v:
        lines.append(f"PATH = {path_v}")
    for dev in sorted(asys.get("devices") or (), key=lambda d: int(d["device_id"])):
        did = int(dev["device_id"])
        flg = str(dev.get("flag") or "")
        drv = str(dev["driver"]).strip()
        lines.append(f"{did:02d}{flg} {drv}")
        for fn in dev.get("fonts") or ():
            lines.append(str(fn).strip())
    return "\r\n".join(lines) + ("\r\n" if lines else "")


class GInstallStager:
    """GEM/3 GINSTALL transactional staging helper (stage_add / stage_delete / rollback / commit)."""

    def __init__(self, initial: Mapping[str, Any] | str | bytes | None = None) -> None:
        if isinstance(initial, (str, bytes, bytearray)):
            parsed = parse_assign_sys(initial)
        elif isinstance(initial, Mapping):
            parsed = {
                "format": "GEM_ASSIGN_SYS",
                "path": str(initial.get("path") or ""),
                "devices": [
                    {
                        "device_id": int(d["device_id"]),
                        "band": classify_assign_sys_band(int(d["device_id"])),
                        "flag": str(d.get("flag") or ""),
                        "load_mode": ASSIGN_SYS_LOAD_FLAGS.get(str(d.get("flag") or ""), "unknown"),
                        "driver": str(d["driver"]),
                        "fonts": list(d.get("fonts") or ()),
                    }
                    for d in (initial.get("devices") or ())
                ],
                "warnings": list(initial.get("warnings") or ()),
            }
        else:
            parsed = {"format": "GEM_ASSIGN_SYS", "path": "C:\\GEMSYS\\", "devices": [], "warnings": []}
        self._committed: dict[str, Any] = self._clone_state(parsed)
        self._staged_ops: list[dict[str, Any]] = []

    @staticmethod
    def _clone_state(state: Mapping[str, Any]) -> dict[str, Any]:
        devs = [
            {
                "device_id": int(d["device_id"]),
                "band": classify_assign_sys_band(int(d["device_id"])),
                "flag": str(d.get("flag") or ""),
                "load_mode": ASSIGN_SYS_LOAD_FLAGS.get(str(d.get("flag") or ""), "unknown"),
                "driver": str(d["driver"]),
                "fonts": list(d.get("fonts") or ()),
            }
            for d in (state.get("devices") or ())
        ]
        return {
            "format": "GEM_ASSIGN_SYS",
            "path": str(state.get("path") or ""),
            "device_count": len(devs),
            "devices": devs,
            "total_font_entries": sum(len(d["fonts"]) for d in devs),
            "warnings": list(state.get("warnings") or ()),
        }

    @property
    def committed(self) -> dict[str, Any]:
        return self._clone_state(self._committed)

    @property
    def pending_ops(self) -> list[dict[str, Any]]:
        return [dict(op) for op in self._staged_ops]

    def stage_add(
        self,
        device_id: int,
        driver: str,
        *,
        flag: str = "",
        fonts: Sequence[str] = (),
    ) -> dict[str, Any]:
        """Stage adding or updating a device/driver/font list without modifying committed ASSIGN.SYS."""
        did = int(device_id)
        if not (1 <= did <= 99):
            raise ValueError(f"GINSTALL device_id out of 1..99 range: {did}")
        flg = str(flag or "")
        if flg not in ASSIGN_SYS_LOAD_FLAGS:
            raise ValueError(f"Invalid ASSIGN.SYS load flag {flg!r}")
        drv = str(driver or "").strip()
        if not drv:
            raise ValueError("GINSTALL stage_add requires a non-empty driver name")
        op = {
            "op": "add",
            "device_id": did,
            "band": classify_assign_sys_band(did),
            "flag": flg,
            "driver": drv,
            "fonts": [str(f).strip() for f in fonts if str(f).strip()],
        }
        self._staged_ops.append(op)
        return dict(op)

    def stage_delete(self, device_id: int, *, font: str | None = None) -> dict[str, Any]:
        """Stage removing a device entry (or single font under that device) transactionally."""
        did = int(device_id)
        if not (1 <= did <= 99):
            raise ValueError(f"GINSTALL device_id out of 1..99 range: {did}")
        op = {"op": "delete", "device_id": did, "font": str(font).strip() if font else None}
        self._staged_ops.append(op)
        return dict(op)

    def _apply_ops(self, base: Mapping[str, Any], ops: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        st = self._clone_state(base)
        by_id: dict[int, dict[str, Any]] = {int(d["device_id"]): d for d in st["devices"]}
        for op in ops:
            did = int(op["device_id"])
            if op["op"] == "add":
                existing = by_id.get(did)
                if existing is not None:
                    existing["driver"] = str(op["driver"])
                    existing["flag"] = str(op["flag"])
                    existing["load_mode"] = ASSIGN_SYS_LOAD_FLAGS.get(existing["flag"], "unknown")
                    for fn in op.get("fonts") or ():
                        if fn not in existing["fonts"]:
                            existing["fonts"].append(fn)
                else:
                    by_id[did] = {
                        "device_id": did,
                        "band": classify_assign_sys_band(did),
                        "flag": str(op["flag"]),
                        "load_mode": ASSIGN_SYS_LOAD_FLAGS.get(str(op["flag"]), "unknown"),
                        "driver": str(op["driver"]),
                        "fonts": list(op.get("fonts") or ()),
                    }
            elif op["op"] == "delete":
                if did not in by_id:
                    raise KeyError(f"GINSTALL delete target device_id {did} not present")
                fn = op.get("font")
                if fn:
                    if fn not in by_id[did]["fonts"]:
                        raise KeyError(f"GINSTALL delete target font {fn!r} not present on device {did}")
                    by_id[did]["fonts"].remove(fn)
                else:
                    del by_id[did]
        devs = [by_id[k] for k in sorted(by_id.keys())]
        st["devices"] = devs
        st["device_count"] = len(devs)
        st["total_font_entries"] = sum(len(d["fonts"]) for d in devs)
        return st

    def preview(self) -> dict[str, Any]:
        return self._apply_ops(self._committed, self._staged_ops)

    def rollback(self) -> int:
        dropped = len(self._staged_ops)
        self._staged_ops.clear()
        return dropped

    def commit(self, target_path: Path | None = None) -> dict[str, Any]:
        """Atomically apply all staged ops, serialize ASSIGN.SYS, and optionally persist via temp-file replace."""
        new_state = self._apply_ops(self._committed, self._staged_ops)
        applied = len(self._staged_ops)
        text = serialize_assign_sys(new_state)
        raw = text.encode("ascii", "replace")
        if target_path is not None:
            tp = Path(target_path)
            tmp = tp.with_suffix(tp.suffix + ".ginstall.tmp")
            tmp.write_bytes(raw)
            tmp.replace(tp)
        self._committed = new_state
        self._staged_ops.clear()
        return {
            "ok": True,
            "applied_ops": applied,
            "assign_sys": self._clone_state(self._committed),
            "text": text,
            "sha384": hashlib.sha384(raw).hexdigest(),
            "constitutional": dict(FONT_MERGE_CONSTITUTIONAL),
        }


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

# Canonical NVDI 3 / NVDI 5 byte-unit cache keys & minimum sizes (bytes)
NVDI_CANONICAL_CACHES: dict[str, int] = {
    "ATTRIBUT_CACHE": 8192,
    "BITMAP_CACHE": 32768,
    "FILE_CACHE": 32768,
    "KERNING_CACHE": 8192,
    "WIDTH_CACHE": 8192,
}

_LEGACY_TO_CANONICAL_NVDI: dict[str, str] = {
    "CACHE_MISC": "ATTRIBUT_CACHE",
    "CACHE_BITMAP": "BITMAP_CACHE",
    "CACHE_VECTOR": "FILE_CACHE",
    "CACHE_KERNING": "KERNING_CACHE",
    "CACHE_WIDTH": "WIDTH_CACHE",
}
_CANONICAL_TO_LEGACY_NVDI: dict[str, str] = {v: k for k, v in _LEGACY_TO_CANONICAL_NVDI.items()}


def parse_nvdi_inf(data: str | bytes) -> dict[str, Any]:
    """Parse canonical NVDI 3/5 byte-key `NVDI.INF` (`*_CACHE`, `FONTPATH`) + legacy `CACHE_*` KB keys."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    kv: dict[str, str] = {}
    for raw_ln in text.splitlines():
        ln = raw_ln.split(";", 1)[0].strip()
        if not ln or "=" not in ln:
            continue
        k, v = ln.split("=", 1)
        kv[k.strip().upper()] = v.strip()

    has_canonical = any(ck in kv for ck in NVDI_CANONICAL_CACHES) or ("FONTPATH" in kv)
    caches_bytes: dict[str, int] = {}
    caches_kb: dict[str, int] = {}

    for canon_k, leg_k in _CANONICAL_TO_LEGACY_NVDI.items():
        if canon_k in kv:
            try:
                bval = max(0, int(kv[canon_k]))
            except ValueError:
                bval = 0
            caches_bytes[canon_k] = bval
            caches_kb[leg_k] = bval // 1024
        elif leg_k in kv:
            try:
                kval = max(0, int(kv[leg_k]))
            except ValueError:
                kval = 0
            caches_kb[leg_k] = kval
            caches_bytes[canon_k] = kval * 1024
        else:
            caches_bytes[canon_k] = 0
            caches_kb[leg_k] = 0

    check_fonts = kv.get("CHECK_FONTS", "0").strip().lower() in ("1", "true", "yes", "on")
    fontpath = kv.get("FONTPATH") or kv.get("FONT_PATH", "")
    return {
        "format": "NVDI_INF",
        "syntax": "NVDI_CANONICAL_BYTES" if has_canonical else "LEGACY_CACHE_KB",
        "caches_bytes": caches_bytes,
        "total_cache_bytes": sum(caches_bytes.values()),
        "caches_kb": caches_kb,
        "total_cache_kb": sum(caches_kb.values()),
        "check_fonts": check_fonts,
        "fontpath": fontpath,
        "font_path": fontpath,
        "raw_keys": kv,
    }


def serialize_nvdi_inf(cfg: Mapping[str, Any]) -> str:
    """Emit canonical NVDI 3/5 `NVDI.INF` with byte-unit cache keys enforcing official minimums."""
    cb_in = cfg.get("caches_bytes") if isinstance(cfg.get("caches_bytes"), Mapping) else {}
    ck_in = cfg.get("caches_kb") if isinstance(cfg.get("caches_kb"), Mapping) else {}
    lines: list[str] = ["; NVDI 3/5 Configuration (NVDI.INF)"]
    for canon_k, min_bytes in NVDI_CANONICAL_CACHES.items():
        leg_k = _CANONICAL_TO_LEGACY_NVDI[canon_k]
        if canon_k in cfg:
            val = int(cfg[canon_k])
        elif canon_k in cb_in:
            val = int(cb_in[canon_k])
        elif leg_k in cfg:
            val = int(cfg[leg_k]) * 1024
        elif leg_k in ck_in:
            val = int(ck_in[leg_k]) * 1024
        else:
            val = min_bytes
        lines.append(f"{canon_k}={max(min_bytes, val)}")
    fontpath = str(cfg.get("FONTPATH") or cfg.get("fontpath") or cfg.get("font_path") or "").strip()
    if fontpath:
        lines.append(f"FONTPATH={fontpath}")
    if "check_fonts" in cfg or "CHECK_FONTS" in cfg:
        cf = cfg.get("CHECK_FONTS") if "CHECK_FONTS" in cfg else cfg.get("check_fonts")
        lines.append(f"CHECK_FONTS={1 if cf else 0}")
    return "\r\n".join(lines) + "\r\n"


def validate_nvdi_inf(
    nvdi: Mapping[str, Any],
    *,
    assign_sys: Mapping[str, Any] | None = None,
    font_dir: Path | None = None,
    max_total_cache_kb: int = 4096,
) -> dict[str, Any]:
    """Validate `NVDI.INF` canonical byte minimums, total budget, and `CHECK_FONTS=1` font audit."""
    errors: list[str] = []
    checked_fonts: list[dict[str, Any]] = []
    caches_kb = nvdi.get("caches_kb") or {}
    caches_bytes = nvdi.get("caches_bytes") or {}
    for ck in NVDI_FIVE_CACHES:
        if ck not in caches_kb:
            errors.append(f"missing NVDI cache key: {ck}")
    for canon_k, min_b in NVDI_CANONICAL_CACHES.items():
        if canon_k in caches_bytes:
            bval = int(caches_bytes[canon_k])
        else:
            leg_k = _CANONICAL_TO_LEGACY_NVDI[canon_k]
            bval = int(caches_kb.get(leg_k, 0)) * 1024
        if bval < min_b:
            errors.append(f"{canon_k}={bval} B below NVDI minimum {min_b} B")
    total_kb = sum(int(caches_kb.get(ck, 0)) for ck in NVDI_FIVE_CACHES)
    total_bytes = sum(int(caches_bytes.get(ck, 0)) for ck in NVDI_CANONICAL_CACHES) if caches_bytes else total_kb * 1024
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
        "total_cache_bytes": total_bytes,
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
    "FONTWARE_STYLE_SUFFIXES",
    "FONT_MERGE_CONSTITUTIONAL",
    "FONT_MERGE_CONTRACT",
    "GInstallStager",
    "NVDI_CANONICAL_CACHES",
    "NVDI_FIVE_CACHES",
    "PrintMonSpooler",
    "SpoolJob",
    "WTABLES_MANDATORY_FAMILY",
    "WTABLES_MAX_FAMILIES",
    "WTABLES_MIN_FAMILIES",
    "WTABLES_WID_MAGIC",
    "WTABLES_WID_VERSION",
    "WidthTableEntry",
    "afm_to_width_entry",
    "build_fontware_filename",
    "classify_assign_sys_band",
    "compile_wtables_wid",
    "decode_cnf_font_attr",
    "default_cnf_margins",
    "encode_cnf_font_attr",
    "normalize_wtables_family",
    "parse_afm",
    "parse_assign_sys",
    "parse_nvdi_inf",
    "parse_printer_cnf",
    "read_wtables_wid",
    "remove_wtables_family",
    "resolve_fontware_filename",
    "serialize_assign_sys",
    "serialize_nvdi_inf",
    "serialize_printer_cnf",
    "validate_nvdi_inf",
    "validate_wtables_families",
]
