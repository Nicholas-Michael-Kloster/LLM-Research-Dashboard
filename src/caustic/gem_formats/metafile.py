"""Clean-room Digital Research GEM VDI Metafile (.GEM/.PTS/.SYM/.COL) and PostScript (.COO/.EPS) codecs.

Unifies:
  - Detailed GEM VDI metafile header/record inspection (`decode_gem_metafile`)
  - Lossless Atelier/VDI vector encoding and round-trip importing (`write_gem`, `read_gem`,
    `read_gem_document`, `postscript`)
  - Presentation Team 2.0 VDI v400 RC records (`v_bar` 11/1, `v_justified` 11/10,
    `v_bez_off` 11/13, `vs_color` 14, `v_write_meta` 5/99)

All operations are pure Python stdlib and strictly advisory/clean-room.
"""
from __future__ import annotations

import collections
from functools import lru_cache
import math
from pathlib import Path
import struct
from typing import Any

from .artline_charsets import (
    ARTLINE_CHARSET_INTERNATIONAL,
    ARTLINE_CHARSET_SYMBOL,
    ARTLINE_CHARSET_WOMBATS,
    ARTLINE_DIALECT_VENTURA_PT2,
    charset_for_font_id,
    decode_artline_bytes,
    encode_artline_text,
    split_unicode_to_vdi_runs,
)

PALETTE: tuple[str, ...] = (
    "#ffffff", "#000000", "#ff0000", "#00ff00", "#0000ff", "#00ffff", "#ffff00", "#ff00ff",
    "#808080", "#800000", "#008000", "#000080", "#008080", "#808000", "#800080", "#c0c0c0",
)

VDI_META_OPCODES: dict[int, str] = {
    1: "v_opnwk", 2: "v_clswk", 3: "v_clrwk", 4: "v_updwk", 5: "v_escape",
    6: "v_pline", 7: "v_pmarker", 8: "v_gtext", 9: "v_fillarea", 10: "v_cellarray",
    11: "v_gdp", 12: "vst_height", 13: "vst_rotation", 14: "vs_color",
    15: "vsl_type", 16: "vsl_width", 17: "vsl_color", 18: "vsm_type",
    19: "vsm_height", 20: "vsm_color", 21: "vst_font", 22: "vst_color",
    23: "vsf_interior", 24: "vsf_style", 25: "vsf_color", 26: "vq_color",
    32: "vswr_mode", 39: "vst_alignment", 104: "vsf_perimeter", 106: "vst_effects",
    107: "vst_point", 108: "vsl_ends", 112: "vsf_udpat", 113: "vsl_udsty",
    114: "vr_recfl", 119: "vst_load_fonts", 120: "vst_unload_fonts",
    129: "vs_clip", 133: "v_bez_on_off", 138: "v_setrgb",
}

# Canonical 40 metafile-allowed VDI functions (Balma & Fitler 1986, Appendix F)
APPENDIX_F_METAFILE_FUNCTIONS: tuple[str, ...] = (
    "v_opnwk", "v_clswk", "v_clrwk", "vm_filename", "vm_pagesize", "vm_coords",
    "vs_clip", "vswr_mode", "v_pline", "v_pmarker", "v_gtext", "v_fillarea",
    "vr_recfl", "v_bar", "v_arc", "v_pieslice", "v_circle", "v_ellipse",
    "v_ellarc", "v_ellpie", "v_rbox", "v_rfbox", "v_justified",
    "vsf_color", "vsf_interior", "vsf_perimeter", "vsf_style",
    "vsl_color", "vsl_ends", "vsl_type", "vsl_width",
    "vsm_color", "vsm_height", "vsm_type",
    "vst_alignment", "vst_color", "vst_effects", "vst_font",
    "vst_height", "vst_point", "vst_load_fonts", "vst_unload_fonts",
)

ESCAPE_SUBOPCODES: dict[int, str] = {
    12: "v_curtext", 23: "v_bit_image", 24: "vq_scan", 27: "v_orient",
    28: "v_copies", 29: "v_tray", 32: "v_ps_halftone",
    98: "v_meta_extents", 99: "v_write_meta",
    100: "vm_filename", 101: "vm_filename", 102: "vs_bkcolor",
    0x4844: "v_setrgbi", 0x4845: "v_topbot",
}

GEM_START_GROUP: int = 10
GEM_END_GROUP: int = 11
GEM_NDC_MAX_SAFE: int = 32766  # Avoid signed 16-bit 32767+1 = -32768 wrap in GEM Output <= 3.11

WRITE_META_SUBOPCODES: dict[int, str] = {
    0: "vm_pagesize",
    1: "vm_coords",
    10: "vm_start_group",
    11: "vm_end_group",
    32: "v_bez_qual",
    49: "vm_no_line",
    50: "vm_shadow_on",
    51: "vm_shadow_off",
    80: "vm_compound_area_start",
    81: "vm_compound_area_end",
}

GDP_SUBOPCODES: dict[int, str] = {
    1: "v_bar", 2: "v_arc", 3: "v_pieslice", 4: "v_circle", 5: "v_ellipse",
    6: "v_ellarc", 7: "v_ellpie", 8: "v_rbox", 9: "v_rfbox", 10: "v_justified",
    13: "v_bez_ctrl",
}


def rgb(color: str) -> tuple[int, int, int]:
    if not isinstance(color, str) or len(color) != 7 or not color.startswith("#"):
        raise ValueError(f"Invalid RGB color {color!r}")
    return (
        int(color[1:3], 16),
        int(color[3:5], 16),
        int(color[5:7], 16),
    )


@lru_cache(maxsize=256)
def palette_index(color: str) -> int:
    red, green, blue = rgb(color)
    distances = []
    for index, candidate in enumerate(PALETTE):
        r, g, b = rgb(candidate)
        distances.append(((red - r) ** 2 + (green - g) ** 2 + (blue - b) ** 2, index))
    return min(distances)[1]


def _number(value: float) -> str:
    if abs(value) < 0.0005:
        value = 0.0
    return f"{value:.3f}".rstrip("0").rstrip(".")


def ps_color(color: str) -> str:
    return " ".join(_number(channel / 255.0) for channel in rgb(color))


def ps_text(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )


def rounded_rectangle(object_value: dict[str, Any]) -> list[tuple[float, float]]:
    x, y, w, h = object_value["x"], object_value["y"], object_value["w"], object_value["h"]
    radius = min(object_value.get("cornerRadius", 0), w / 2, h / 2)
    if radius <= 0:
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    points: list[tuple[float, float]] = []
    corners = (
        (x + w - radius, y + radius, -90),
        (x + w - radius, y + h - radius, 0),
        (x + radius, y + h - radius, 90),
        (x + radius, y + radius, 180),
    )
    for cx, cy, start in corners:
        for step in range(9):
            angle = math.radians(start + step * 90 / 8)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def ellipse_points(object_value: dict[str, Any]) -> list[tuple[float, float]]:
    cx = object_value["x"] + object_value["w"] / 2
    cy = object_value["y"] + object_value["h"] / 2
    return [
        (
            cx + object_value["w"] / 2 * math.cos(step * 2 * math.pi / 64),
            cy + object_value["h"] / 2 * math.sin(step * 2 * math.pi / 64),
        )
        for step in range(64)
    ]


def quill_points(object_value: dict[str, Any]) -> list[tuple[float, float]]:
    anchors = [(point["x"], point["y"]) for point in object_value["points"]]
    if not object_value.get("smooth") or len(anchors) < 3:
        return anchors
    result = [anchors[0]]
    for index in range(1, len(anchors) - 1):
        control = anchors[index]
        endpoint = (
            (anchors[index][0] + anchors[index + 1][0]) / 2,
            (anchors[index][1] + anchors[index + 1][1]) / 2,
        )
        start = result[-1]
        for step in range(1, 9):
            t = step / 8
            result.append(
                (
                    (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + t * t * endpoint[0],
                    (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + t * t * endpoint[1],
                )
            )
    result.append(anchors[-1])
    return result


def object_paths(object_value: dict[str, Any]) -> list[tuple[list[tuple[float, float]], bool]]:
    kind = object_value["kind"]
    if kind == "rectangle":
        return [(rounded_rectangle(object_value), True)]
    if kind == "ellipse":
        return [(ellipse_points(object_value), True)]
    if kind == "line":
        return [([(object_value["x1"], object_value["y1"]), (object_value["x2"], object_value["y2"])], False)]
    if kind == "quill":
        return [(quill_points(object_value), bool(object_value.get("closed")))]
    if kind == "sketch":
        return [([(point["x"], point["y"]) for point in object_value["points"]], False)]
    return []


def _ps_escape_bytes(raw: bytes) -> str:
    """Format raw GEM single-byte codes as Clean7Bit PostScript string literals."""
    parts: list[str] = []
    for b in raw:
        if b in (40, 41, 92):  # '(', ')', '\\'
            parts.append("\\" + chr(b))
        elif 32 <= b <= 126:
            parts.append(chr(b))
        else:
            parts.append(f"\\{b:03o}")
    return "".join(parts)


_PS_GEMENVEC_PROLOGUE: tuple[str, ...] = (
    "/gemenvec [",
    "  8#200 /Ccedilla 8#201 /udieresis 8#202 /eacute 8#203 /acircumflex",
    "  8#204 /adieresis 8#205 /agrave 8#206 /aring 8#207 /ccedilla",
    "  8#210 /ecircumflex 8#211 /edieresis 8#212 /egrave 8#213 /idieresis",
    "  8#214 /icircumflex 8#215 /igrave 8#216 /Adieresis 8#217 /Aring",
    "  8#220 /Eacute 8#221 /ae 8#222 /AE 8#223 /ocircumflex 8#224 /odieresis",
    "  8#225 /ograve 8#226 /ucircumflex 8#227 /ugrave 8#230 /ydieresis",
    "  8#231 /Odieresis 8#232 /Udieresis 8#233 /oslash 8#234 /sterling",
    "  8#235 /Oslash 8#236 /currency 8#237 /florin 8#240 /aacute 8#241 /iacute",
    "  8#242 /oacute 8#243 /uacute 8#244 /ntilde 8#245 /Ntilde",
    "  8#246 /ordfeminine 8#247 /ordmasculine 8#250 /questiondown",
    "  8#251 /quotedblleft 8#252 /quotedblright 8#253 /guilsinglleft",
    "  8#254 /guilsinglright 8#255 /exclamdown 8#256 /guillemotleft",
    "  8#257 /guillemotright 8#260 /atilde 8#261 /otilde 8#262 /yen",
    "  8#263 /cent 8#264 /oe 8#265 /OE 8#266 /Agrave 8#267 /Atilde",
    "  8#270 /Otilde 8#271 /section 8#272 /daggerdbl 8#273 /dagger",
    "  8#274 /paragraph 8#275 /copyright 8#276 /registered 8#277 /trademark",
    "  8#300 /quotedblbase 8#301 /ellipsis 8#302 /perthousand 8#303 /bullet",
    "  8#304 /endash 8#305 /emdash 8#306 /ring 8#307 /Aacute",
    "  8#310 /Acircumflex 8#311 /Egrave 8#312 /Ecircumflex 8#313 /Edieresis",
    "  8#314 /Igrave 8#315 /Iacute 8#316 /Icircumflex 8#317 /Idieresis",
    "  8#320 /Ograve 8#321 /Oacute 8#322 /Ocircumflex 8#323 /Scaron",
    "  8#324 /scaron 8#325 /Ugrave 8#326 /Uacute 8#327 /Ucircumflex",
    "  8#330 /Ydieresis 8#331 /germandbls 8#341 /germandbls",
    "] def",
    "/gemreencode { findfont dup length dict begin { 1 index /FID ne { def } { pop pop } ifelse } forall",
    "  /Encoding Encoding 256 array copy def 0 exch { dup type /nametype eq { Encoding 2 index 2 index put pop 1 add } { exch pop } ifelse } forall pop",
    "  currentdict end definefont pop } bind def",
    "/Courier-GEM gemenvec /Courier gemreencode",
)


def postscript(document: dict[str, Any], encapsulated: bool = False) -> str:
    """Serialize an Atelier vector document to PostScript (.COO) or EPS (.EPS) with GEM /gemenvec, Symbol & ZapfDingbats."""
    canvas = document.get("canvas", {})
    cw = int(canvas.get("width", 960))
    ch = int(canvas.get("height", 640))
    objects = [
        item
        for item in document.get("objects", [])
        if document.get("layers", {}).get(str(item.get("layer", 1)), True)
    ]
    needs_gemenvec = any(
        item.get("kind") == "text"
        and any(ord(c) >= 128 for c in str(item.get("text", "")))
        for item in objects
    )
    lines = [
        "%!PS-Adobe-3.0" + (" EPSF-3.0" if encapsulated else ""),
        "%%Creator: Nuclide Research ||| GEM Formats Studio",
        f"%%Title: {ps_text(document.get('title', 'GEM Vector Plate'))}",
        "%%DocumentData: Clean7Bit",
        "%%LanguageLevel: 2",
        "%%Pages: 1",
        f"%%BoundingBox: 0 0 {cw} {ch}",
        f"%%HiResBoundingBox: 0 0 {cw} {ch}",
        "%%EndComments",
        "%%Page: 1 1",
    ]
    if not encapsulated:
        lines.append(f"<< /PageSize [{cw} {ch}] >> setpagedevice")
    if needs_gemenvec:
        lines.extend(_PS_GEMENVEC_PROLOGUE)
    lines.extend(("1 setlinecap 1 setlinejoin", "1 setlinewidth"))
    for item in objects:
        stroke = ps_color(item.get("stroke", "#000000"))
        fill = ps_color(item.get("fill", "#ffffff"))
        width = max(0.1, float(item.get("width", 1)))
        if item["kind"] == "text":
            fs = float(item.get("fontSize", 12))
            base_fid = int(item.get("textFont", 1))
            runs = split_unicode_to_vdi_runs(
                str(item["text"]),
                base_font_id=base_fid,
                dialect=ARTLINE_DIALECT_VENTURA_PT2,
                allow_em_dash=False,
                errors="replace",
            )
            lines.append(f"{stroke} setrgbcolor")
            lines.append(f"{_number(float(item['x']))} {_number(ch - float(item['y']))} moveto")
            if not runs:
                lines.append(f"/Courier findfont {_number(fs)} scalefont setfont () show")
            else:
                for run in runs:
                    if run.charset == ARTLINE_CHARSET_SYMBOL:
                        ps_font = "/Symbol"
                    elif run.charset == ARTLINE_CHARSET_WOMBATS:
                        ps_font = "/ZapfDingbats"
                    else:
                        ps_font = "/Courier-GEM" if (needs_gemenvec and any(b >= 128 for b in run.raw_bytes)) else "/Courier"
                    lines.append(f"{ps_font} findfont {_number(fs)} scalefont setfont ({_ps_escape_bytes(run.raw_bytes)}) show")
            continue
        for points, closed in object_paths(item):
            if len(points) < 2:
                continue
            commands = ["newpath", f"{_number(points[0][0])} {_number(ch - points[0][1])} moveto"]
            commands.extend(f"{_number(x)} {_number(ch - y)} lineto" for x, y in points[1:])
            if closed:
                commands.append("closepath")
            commands.extend((f"{stroke} setrgbcolor", f"{_number(width)} setlinewidth"))
            if closed and not item.get("hollow", True):
                commands.extend((f"gsave {fill} setrgbcolor fill grestore", "stroke"))
            else:
                commands.append("stroke")
            lines.extend(commands)
    lines.extend(("showpage", "%%Trailer", "%%EOF"))
    return "\n".join(lines) + "\n"


def clamp_ndc_coord(value: float | int, *, allow_negative: bool = False) -> int:
    """Clamp coordinate to GEM Output <= 3.11 safe upper bound 32766 (prevents 32767+1 = -32768 wrap)."""
    lo = -32767 if allow_negative else 0
    return max(lo, min(GEM_NDC_MAX_SAFE, int(round(value))))


def compute_metafile_aspect_scale(
    pwidth_01mm: float,
    pheight_01mm: float,
    src_w: float,
    src_h: float,
    dst_pw_um: float,
    dst_ph_um: float,
) -> dict[str, float]:
    """Compute physical-aspect-preserving metafile-to-device scaling from 0.1 mm page & micron pixels.

    Converts metafile page size (0.1 mm = 100 um) through destination workstation pixel dimensions
    (work_out[3] = dst_pw_um, work_out[4] = dst_ph_um) so circles and squares maintain true 1:1
    physical aspect ratio across non-square-pixel devices (CGA, EGA, dot-matrix, ST med-res).
    """
    pw01 = float(pwidth_01mm)
    ph01 = float(pheight_01mm)
    sw = float(src_w)
    sh = float(src_h)
    dpw = float(dst_pw_um)
    dph = float(dst_ph_um)
    if min(pw01, ph01, sw, sh, dpw, dph) <= 0.0:
        raise ValueError("All metafile physical page, source span, and pixel micron dimensions must be > 0")
    page_w_um = pw01 * 100.0
    page_h_um = ph01 * 100.0
    dst_w_px = page_w_um / dpw
    dst_h_px = page_h_um / dph
    scale_x = dst_w_px / sw
    scale_y = dst_h_px / sh
    return {
        "page_w_um": page_w_um,
        "page_h_um": page_h_um,
        "dst_w_px": dst_w_px,
        "dst_h_px": dst_h_px,
        "scale_x": scale_x,
        "scale_y": scale_y,
        "pixel_aspect": dpw / dph,
        "page_aspect": page_w_um / page_h_um,
        "scale_ratio_y_over_x": scale_y / scale_x,
    }


def meta_record(
    command: int,
    points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    integers: tuple[int, ...] | list[int] = (),
    subcommand: int = 0,
    *,
    ndc_safe: bool = True,
) -> bytes:
    """Pack a single little-endian GEM VDI metafile record (default 32766 NDC safe ceiling)."""
    hi = GEM_NDC_MAX_SAFE if ndc_safe else 32767
    result = bytearray(struct.pack("<HHHH", command, len(points), len(integers), subcommand))
    for x, y in points:
        result.extend(
            struct.pack(
                "<hh",
                max(-32768, min(hi, int(round(x)))),
                max(-32768, min(hi, int(round(y)))),
            )
        )
    for value in integers:
        result.extend(struct.pack("<h", max(-32768, min(32767, int(value)))))
    return bytes(result)


def object_bounds(object_value: dict[str, Any]) -> tuple[float, float, float, float]:
    if object_value["kind"] == "text":
        fs = float(object_value.get("fontSize", 12))
        return (
            float(object_value["x"]),
            float(object_value["y"]) - fs,
            float(object_value["x"]) + len(str(object_value["text"])) * fs * 0.62,
            float(object_value["y"]) + fs * 0.25,
        )
    points: list[tuple[float, float]] = []
    for path, _closed in object_paths(object_value):
        points.extend(path)
    if not points:
        return 0.0, 0.0, 0.0, 0.0
    xs, ys = zip(*points)
    return float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))


def vm_pagesize_record(width_mm10: int, height_mm10: int) -> bytes:
    """Pack VDI Escape 5/99 sub-opcode 0: vm_pagesize (Balma & Fitler Ch 6 CTRLMETA.C)."""
    return meta_record(5, integers=(0, int(width_mm10), int(height_mm10)), subcommand=99)


def vm_coords_record(llx: int, lly: int, urx: int, ury: int) -> bytes:
    """Pack VDI Escape 5/99 sub-opcode 1: vm_coords (Balma & Fitler Ch 6 CTRLMETA.C)."""
    return meta_record(5, integers=(1, int(llx), int(lly), int(urx), int(ury)), subcommand=99)


def v_meta_extents_record(xmin: int, ymin: int, xmax: int, ymax: int) -> bytes:
    """Pack VDI Escape 5/98: v_meta_extents."""
    return meta_record(5, points=((float(xmin), float(ymin)), (float(xmax), float(ymax))), subcommand=98)


def vm_filename_record(filename: str) -> bytes:
    """Pack VDI Escape 5/100: vm_filename."""
    chars = [ord(c) & 0x7F for c in str(filename)]
    return meta_record(5, integers=chars, subcommand=100)


def vm_group_record(begin: bool = True, group_id: int = 0) -> bytes:
    """Pack Appendix C VDI Escape 5/99 canonical sub-opcodes 10 (GEM_START_GROUP) / 11 (GEM_END_GROUP)."""
    sub_op = GEM_START_GROUP if begin else GEM_END_GROUP
    gid = int(group_id)
    if gid != 0:
        return meta_record(5, integers=(sub_op, gid), subcommand=99)
    return meta_record(5, integers=(sub_op,), subcommand=99)


def vm_no_line_record(enabled: bool = True) -> bytes:
    """Pack Appendix C VDI Escape 5/99 sub-opcode 49: No-Line Stroke Suppression."""
    return meta_record(5, integers=(49, 1 if enabled else 0), subcommand=99)


def vm_shadow_record(enabled: bool = True, dx: int = 4, dy: int = 4) -> bytes:
    """Pack Appendix C VDI Escape 5/99 sub-opcodes 50/51: Non-Destructive Shadow On/Off."""
    if enabled:
        return meta_record(5, integers=(50, int(dx), int(dy)), subcommand=99)
    return meta_record(5, integers=(51,), subcommand=99)


def vm_compound_area_record(begin: bool = True) -> bytes:
    """Pack Appendix C VDI Escape 5/99 sub-opcodes 80/81: Start/End Compound Draw Area."""
    return meta_record(5, integers=(80 if begin else 81,), subcommand=99)


def write_gem(
    document: dict[str, Any],
    *,
    enforce_output_app_scale: bool = True,
    emit_native_gdps: bool = True,
) -> bytes:
    """Encode an Atelier vector document into an authentic 0xFFFF v400 GEM VDI Metafile.

    Follows Balma & Fitler (1986) Chapter 6 & Appendix F:
      - World coordinate extent strictly exceeds page size in 0.1 mm (xpage=2540, ypage=1694)
        via CTRLMETA.C 10x scaling when needed so OUTPUT.APP never loses precision or crashes.
      - Emits explicit 5/99 vm_pagesize + vm_coords records and native VDI GDPs
        (v_bar, v_rbox/v_rfbox, v_circle, v_ellipse, v_pmarker) rather than tessellated polylines.
    """
    canvas = document.get("canvas", {})
    cw = max(1, int(canvas.get("width", 960)))
    ch = max(1, int(canvas.get("height", 640)))
    xpage = max(100, int(canvas.get("pageWidthMm10", 2540)))
    ypage = max(100, int(canvas.get("pageHeightMm10", 1694)))

    # Balma & Fitler Ch 6 p. 371: world coordinate span must exceed page size in 0.1 mm
    scale = 1
    if enforce_output_app_scale and (cw <= xpage or ch <= ypage):
        max_dim = max(cw, ch)
        # Choose largest integer factor up to 10 that fits inside signed 16-bit [-32768..32767]
        needed = max(math.ceil((xpage + 1) / cw), math.ceil((ypage + 1) / ch), 4)
        cap = max(1, 32000 // max_dim)
        scale = min(max(needed, 1), cap, 10)

    def sx(val: float) -> float:
        return float(val) * scale

    def sy(val: float) -> float:
        return float(val) * scale

    cw_m = min(GEM_NDC_MAX_SAFE, cw * scale)
    ch_m = min(GEM_NDC_MAX_SAFE, ch * scale)
    objects = list(document.get("objects", []))
    bounds = [object_bounds(item) for item in objects] or [(0.0, 0.0, float(cw), float(ch))]
    xmin = max(-32768, min(GEM_NDC_MAX_SAFE, math.floor(min(item[0] for item in bounds) * scale)))
    ymin = max(-32768, min(GEM_NDC_MAX_SAFE, math.floor(min(item[1] for item in bounds) * scale)))
    xmax = max(-32768, min(GEM_NDC_MAX_SAFE, math.ceil(max(item[2] for item in bounds) * scale)))
    ymax = max(-32768, min(GEM_NDC_MAX_SAFE, math.ceil(max(item[3] for item in bounds) * scale)))
    header_values = [0xFFFF, 24, 400, 2, xmin, ymin, xmax, ymax, xpage, ypage, 0, ch_m, cw_m, 0, 0]
    header = bytearray(struct.pack("<H", header_values[0]))
    header.extend(struct.pack("<14h", *header_values[1:]))
    header.extend(b"\0" * (48 - len(header)))
    body = bytearray()
    # Emit explicit Ch 6 CTRLMETA.C page-size & RC world-coord records
    body.extend(vm_pagesize_record(xpage, ypage))
    body.extend(vm_coords_record(0, ch_m, cw_m, 0))

    clip_rect = document.get("clipRect")
    if isinstance(clip_rect, (list, tuple)) and len(clip_rect) == 4:
        body.extend(
            meta_record(
                129,
                points=((sx(clip_rect[0]), sy(clip_rect[1])), (sx(clip_rect[2]), sy(clip_rect[3]))),
                integers=(1,),
            )
        )

    # Balma & Fitler Ch 3 Virtual Workstation modal attribute deduplication
    vdi_state: dict[str, Any] = {}

    def _emit_if_changed(key: str, val: Any, rec_bytes: bytes) -> None:
        if vdi_state.get(key) != val:
            vdi_state[key] = val
            body.extend(rec_bytes)

    for item in objects:
        if document.get("layers", {}).get(str(item.get("layer", 1)), True) is False:
            continue
        stroke = palette_index(item.get("stroke", "#000000"))
        fill = palette_index(item.get("fill", "#ffffff"))
        width = max(1, int(round(float(item.get("width", 1)) * max(1, scale // 2))))
        if "writingMode" in item:
            wm = int(item["writingMode"])
            _emit_if_changed("wmode", wm, meta_record(32, integers=(wm,)))

        kind = item["kind"]
        if kind == "text":
            _emit_if_changed("tcol", stroke, meta_record(22, integers=(stroke,)))
            base_tf = int(item.get("textFont", vdi_state.get("tfont", 1)))
            if "textFont" in item:
                _emit_if_changed("tfont", base_tf, meta_record(21, integers=(base_tf,)))
            if "textEffects" in item:
                te = int(item["textEffects"])
                _emit_if_changed("teff", te, meta_record(106, integers=(te,)))
            if "textAlign" in item and isinstance(item["textAlign"], (list, tuple)) and len(item["textAlign"]) >= 2:
                ta = (int(item["textAlign"][0]), int(item["textAlign"][1]))
                _emit_if_changed("talign", ta, meta_record(39, integers=ta))
            fs_val = float(item.get("fontSize", 12))
            if "fontSize" in item:
                tpt = max(6, min(72, int(round(fs_val))))
                _emit_if_changed("tpt", tpt, meta_record(107, integers=(tpt,)))
            raw_override = item.get("rawBytes")
            if isinstance(raw_override, (bytes, bytearray)):
                characters = list(raw_override)
                body.extend(meta_record(8, points=((sx(item["x"]), sy(item["y"])),), integers=characters))
            else:
                runs = split_unicode_to_vdi_runs(
                    str(item["text"]),
                    base_font_id=base_tf,
                    dialect=ARTLINE_DIALECT_VENTURA_PT2,
                    allow_em_dash=False,
                    errors="replace",
                )
                if not runs:
                    continue
                x_cur = float(item["x"])
                y_cur = float(item["y"])
                for run in runs:
                    if len(runs) > 1 or run.font_id != base_tf:
                        _emit_if_changed("tfont", run.font_id, meta_record(21, integers=(run.font_id,)))
                    body.extend(meta_record(8, points=((sx(x_cur), sy(y_cur)),), integers=list(run.raw_bytes)))
                    x_cur += len(run.raw_bytes) * fs_val * 0.62
            continue

        if kind == "marker":
            m_pts = [(sx(p["x"]), sy(p["y"])) for p in item.get("points", [])]
            if not m_pts and "x" in item and "y" in item:
                m_pts = [(sx(item["x"]), sy(item["y"]))]
            if m_pts:
                mt = int(item.get("markerType", 3))
                mh = max(1, int(round(float(item.get("markerHeight", 6)) * scale)))
                _emit_if_changed("mtype", mt, meta_record(18, integers=(mt,)))
                _emit_if_changed("mht", mh, meta_record(19, points=((0, mh),)))
                _emit_if_changed("mcol", stroke, meta_record(20, integers=(stroke,)))
                body.extend(meta_record(7, points=m_pts))
            continue

        _emit_if_changed("lwidth", width, meta_record(16, points=((width, 0),)))
        if "lineEnds" in item and isinstance(item["lineEnds"], (list, tuple)) and len(item["lineEnds"]) >= 2:
            le = (int(item["lineEnds"][0]), int(item["lineEnds"][1]))
            _emit_if_changed("lends", le, meta_record(108, integers=le))
        ltype = int(item.get("lineType", 1))
        _emit_if_changed("lcol", stroke, meta_record(17, integers=(stroke,)))
        _emit_if_changed("ltype", ltype, meta_record(15, integers=(ltype,)))

        hollow = bool(item.get("hollow", True))
        fill_interior = int(item.get("fillInterior", 0 if hollow else 1))
        fill_style = int(item.get("fillStyle", 1))
        if not hollow and fill_interior == 0:
            fill_interior = 1
        _emit_if_changed("fint", fill_interior, meta_record(23, integers=(fill_interior,)))
        if fill_interior in (2, 3):
            _emit_if_changed("fstyle", fill_style, meta_record(24, integers=(fill_style,)))
        if fill_interior > 0:
            _emit_if_changed("fcol", fill, meta_record(25, integers=(fill,)))
            _emit_if_changed("fperim", 1, meta_record(104, integers=(1,)))

        if emit_native_gdps and kind == "rectangle":
            x0, y0 = sx(item["x"]), sy(item["y"])
            x1, y1 = sx(item["x"] + item["w"]), sy(item["y"] + item["h"])
            corner_r = float(item.get("cornerRadius", 0.0))
            if corner_r > 0.0:
                sub = 8 if hollow else 9  # v_rbox / v_rfbox
                body.extend(meta_record(11, points=((x0, y0), (x1, y1)), subcommand=sub))
            elif not hollow:
                # Balma & Fitler Ch 6 p. 372: prefer v_bar (11/1) over vr_recfl in metafiles
                body.extend(meta_record(11, points=((x0, y0), (x1, y1)), subcommand=1))
            else:
                body.extend(meta_record(6, points=((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))))
            continue

        if emit_native_gdps and kind == "ellipse":
            rx = max(1.0, abs(float(item["w"])) * 0.5)
            ry = max(1.0, abs(float(item["h"])) * 0.5)
            cx = sx(float(item["x"]) + rx)
            cy = sy(float(item["y"]) + ry)
            if abs(rx - ry) < 1e-3:
                # Canonical GEM VDI v_circle (11/4): 3 points (xc, yc), (0, 0), (r, 0)
                body.extend(meta_record(11, points=((cx, cy), (0.0, 0.0), (sx(rx), 0.0)), subcommand=4))
            else:
                body.extend(meta_record(11, points=((cx, cy), (sx(rx), sy(ry))), subcommand=5))  # v_ellipse
            continue

        if emit_native_gdps and kind == "arc":
            rx = max(1.0, abs(float(item.get("w", 40.0))) * 0.5)
            ry = max(1.0, abs(float(item.get("h", 40.0))) * 0.5)
            cx = sx(float(item["x"]) + rx)
            cy = sy(float(item["y"]) + ry)
            beg = int(round(float(item.get("startAngleDeg", 0.0)) * 10.0))
            end = int(round(float(item.get("endAngleDeg", 180.0)) * 10.0))
            is_circular = abs(rx - ry) < 1e-3
            if is_circular:
                sub = 3 if item.get("pie") else 2  # v_pieslice (3) or v_arc (2)
                # Canonical GEM VDI v_arc / v_pieslice (11/2, 11/3): 4 points (xc, yc), (0, 0), (0, 0), (r, 0)
                body.extend(
                    meta_record(
                        11,
                        points=((cx, cy), (0.0, 0.0), (0.0, 0.0), (sx(rx), 0.0)),
                        integers=(beg, end),
                        subcommand=sub,
                    )
                )
            else:
                sub = 7 if item.get("pie") else 6  # v_ellpie (7) or v_ellarc (6)
                body.extend(meta_record(11, points=((cx, cy), (sx(rx), sy(ry))), integers=(beg, end), subcommand=sub))
            continue

        for points, closed in object_paths(item):
            if len(points) < 2:
                continue
            scaled_pts = [(sx(px), sy(py)) for px, py in points]
            if closed and not hollow:
                body.extend(meta_record(9, points=scaled_pts))
            if closed:
                scaled_pts = [*scaled_pts, scaled_pts[0]]
            body.extend(meta_record(6, points=scaled_pts))

    if isinstance(clip_rect, (list, tuple)) and len(clip_rect) == 4:
        body.extend(meta_record(129, points=((0, 0), (cw_m, ch_m)), integers=(0,)))
    body.extend(struct.pack("<H", 0xFFFF))
    return bytes(header + body)


def read_gem(data: bytes) -> dict[str, Any]:
    """Strictly parse a 0xFFFF GEM VDI Metafile (including PT 2.0 .PTS slides)."""
    if len(data) < 26:
        raise ValueError("GEM file is too short")
    magic, length, version, coords = struct.unpack_from("<HHHH", data)
    if magic != 0xFFFF or length < 12 or len(data) < length * 2 + 2:
        raise ValueError("Invalid GEM metafile header")
    names = ("xmin", "ymin", "xmax", "ymax", "xpage", "ypage", "xminc", "yminc", "xmaxc", "ymaxc", "flags")
    avail_words = min(len(names), max(0, length - 4))
    values = list(struct.unpack_from(f"<{avail_words}h", data, 8))
    while len(values) < len(names):
        values.append(0)
    records: list[dict[str, Any]] = []
    offset = length * 2
    while True:
        if offset + 2 > len(data):
            raise ValueError("GEM file has no terminator")
        command = struct.unpack_from("<H", data, offset)[0]
        if command == 0xFFFF:
            offset += 2
            break
        if offset + 8 > len(data):
            raise ValueError("Truncated GEM record")
        command, point_count, integer_count, subcommand = struct.unpack_from("<HHHH", data, offset)
        offset += 8
        if point_count:
            flat_pts = struct.unpack_from(f"<{2 * point_count}h", data, offset)
            points = [(flat_pts[i], flat_pts[i + 1]) for i in range(0, 2 * point_count, 2)]
            offset += 4 * point_count
        else:
            points = []
        integers = list(struct.unpack_from(f"<{integer_count}h", data, offset)) if integer_count else []
        offset += integer_count * 2
        if offset > len(data):
            raise ValueError("GEM record exceeds file length")
        records.append({"command": command, "points": points, "integers": integers, "subcommand": subcommand})
    return {
        "version": version,
        "coords": coords,
        "header_words": length,
        "trailing_bytes": max(0, len(data) - offset),
        **dict(zip(names, values)),
        "records": records,
    }


def decode_gem_metafile(data: bytes) -> dict[str, Any]:
    """Produce a rich forensic summary of any historical .GEM/.PTS/.SYM/.COL VDI metafile."""
    if len(data) < 24:
        raise ValueError(f"truncated GEM metafile ({len(data)} B < 24 B)")
    sig, hwords = struct.unpack_from("<HH", data, 0)
    if sig != 0xFFFF:
        raise ValueError(f"invalid GEM metafile signature {sig:#06x} (expected 0xffff)")
    if hwords < 12 or hwords * 2 > len(data):
        raise ValueError(f"invalid GEM metafile header word count {hwords}")

    hdr_u = struct.unpack_from(f"<{hwords}H", data, 0)
    hdr_s = struct.unpack_from(f"<{hwords}h", data, 0)
    version = hdr_u[2]
    ndc_flag = hdr_u[3]
    bbox = list(hdr_s[4:8]) if hwords >= 8 else []
    page_mm10 = list(hdr_u[8:10]) if hwords >= 10 else []
    coord_sys = list(hdr_s[10:14]) if hwords >= 14 else []
    bit_image_flag = hdr_u[14] if hwords >= 15 else 0

    pos = hwords * 2
    rec_count = 0
    op_hist: collections.Counter[str] = collections.Counter()
    esc_hist: collections.Counter[str] = collections.Counter()
    wm_hist: collections.Counter[str] = collections.Counter()
    gdp_hist: collections.Counter[str] = collections.Counter()
    text_samples: list[str] = []
    meta_filenames: list[str] = []
    meta_extents_list: list[list[int]] = []
    cur_font_id = 1
    eof_marker = False
    truncated = False

    while pos + 2 <= len(data):
        op = struct.unpack_from("<H", data, pos)[0]
        if op == 0xFFFF:
            eof_marker = True
            pos += 2
            break
        if pos + 8 > len(data):
            truncated = True
            break
        op, nptsin, nintin, subop = struct.unpack_from("<4H", data, pos)
        payload_bytes = (2 * nptsin + nintin) * 2
        next_pos = pos + 8 + payload_bytes
        if next_pos > len(data):
            truncated = True
            break
        op_name = VDI_META_OPCODES.get(op, f"op_{op}")
        op_hist[op_name] += 1
        if op == 5:
            esc_hist[ESCAPE_SUBOPCODES.get(subop, f"esc_{subop}")] += 1
            if subop == 98 and nptsin >= 2:
                pts_ext = struct.unpack_from("<4h", data, pos + 8)
                meta_extents_list.append(list(pts_ext))
            elif subop == 99 and nintin >= 1:
                intin_off = pos + 8 + 4 * nptsin
                wm_sub = struct.unpack_from("<h", data, intin_off)[0]
                wm_hist[WRITE_META_SUBOPCODES.get(wm_sub, f"wm_{wm_sub}")] += 1
            elif subop in (100, 101) and nintin >= 1:
                intin_off = pos + 8 + 4 * nptsin
                chars = struct.unpack_from(f"<{nintin}H", data, intin_off)
                fname = "".join(chr(c & 0x7F) for c in chars if 32 <= (c & 0x7F) < 127).strip()
                if fname:
                    meta_filenames.append(fname)
        elif op == 21 and nintin >= 1:
            intin_off = pos + 8 + 4 * nptsin
            cur_font_id = int(struct.unpack_from("<h", data, intin_off)[0])
        elif op == 11:
            gdp_hist[GDP_SUBOPCODES.get(subop, f"gdp_{subop}")] += 1
            if subop == 10 and nintin > 2 and len(text_samples) < 12:
                intin_off = pos + 8 + 4 * nptsin
                chars = struct.unpack_from(f"<{nintin}H", data, intin_off)[2:]
                raw_b = bytes(c & 0xFF for c in chars if 0 <= (c & 0xFF) <= 255)
                txt = decode_artline_bytes(
                    raw_b,
                    charset=charset_for_font_id(cur_font_id),
                    dialect=ARTLINE_DIALECT_VENTURA_PT2,
                    errors="ignore",
                ).strip()
                if txt:
                    text_samples.append(txt[:80])
        elif op == 8 and nintin > 0 and len(text_samples) < 12:
            intin_off = pos + 8 + 4 * nptsin
            chars = struct.unpack_from(f"<{nintin}H", data, intin_off)
            raw_b = bytes(c & 0xFF for c in chars if 0 <= (c & 0xFF) <= 255)
            txt = decode_artline_bytes(
                raw_b,
                charset=charset_for_font_id(cur_font_id),
                dialect=ARTLINE_DIALECT_VENTURA_PT2,
                errors="ignore",
            ).strip()
            if txt:
                text_samples.append(txt[:80])
        rec_count += 1
        pos = next_pos

    return {
        "format": "GEM_METAFILE",
        "size": len(data),
        "header_words": hwords,
        "version": version,
        "coord_mode": "NDC" if ndc_flag == 0 else ("RC" if ndc_flag == 2 else f"mode_{ndc_flag}"),
        "ndc_flag": ndc_flag,
        "bbox": bbox,
        "page_mm_tenths": page_mm10,
        "coord_system": coord_sys,
        "bit_image_flag": bit_image_flag,
        "record_count": rec_count,
        "eof_marker": eof_marker,
        "truncated": truncated,
        "trailing_bytes": max(0, len(data) - pos),
        "top_opcodes": dict(op_hist.most_common(12)),
        "escapes": dict(esc_hist.most_common(10)),
        "write_meta_subops": dict(wm_hist.most_common(12)),
        "meta_filenames": meta_filenames,
        "meta_extents": meta_extents_list,
        "gdps": dict(gdp_hist.most_common(10)),
        "text_samples": text_samples,
    }


def read_gem_document(data: bytes) -> dict[str, Any]:
    """Import a GEM VDI metafile (.GEM or .PTS) into Atelier JSON vector objects (all 10 GDPs + markers)."""
    parsed = read_gem(data)
    objects: list[dict[str, Any]] = []
    stroke = 1
    fill = 0
    width = 1
    line_type = 1
    font_size = 16
    text_font = 1
    hollow = True
    fill_interior = 0
    fill_style = 1
    marker_type = 3
    marker_height = 6
    marker_color = 1
    filled_points = None
    group_stack: list[int] = []
    no_line = False
    shadow_state: dict[str, int] | None = None
    compound_area_depth = 0
    meta_filenames: list[str] = []
    meta_extents: list[int] | None = None

    def _tag_scene(obj: dict[str, Any]) -> dict[str, Any]:
        if group_stack:
            obj["groupId"] = group_stack[-1]
        if no_line:
            obj["noLine"] = True
        if shadow_state is not None:
            obj["shadow"] = dict(shadow_state)
        if compound_area_depth > 0:
            obj["compoundArea"] = compound_area_depth
        return obj

    for record in parsed["records"]:
        command = record["command"]
        subcommand = record["subcommand"]
        integers = record["integers"]
        points = record["points"]
        if command == 5:
            if subcommand == 98 and len(points) >= 2:
                meta_extents = [points[0][0], points[0][1], points[1][0], points[1][1]]
            elif subcommand in (100, 101) and integers:
                fname = "".join(chr(v & 0x7F) for v in integers if 32 <= (v & 0x7F) < 127).strip()
                if fname:
                    meta_filenames.append(fname)
            elif subcommand == 99 and integers:
                wm_op = int(integers[0])
                if wm_op == GEM_START_GROUP:  # Canonical GEM_START_GROUP (10) + legacy (10, 1/0, gid)
                    if len(integers) >= 3 and int(integers[1]) in (0, 1):
                        flag = int(integers[1])
                        if flag > 0:
                            group_stack.append(int(integers[2]))
                        elif group_stack:
                            group_stack.pop()
                    elif len(integers) == 2 and int(integers[1]) == 0 and group_stack:
                        group_stack.pop()
                    else:
                        gid = int(integers[1]) if (len(integers) >= 2 and int(integers[1]) > 0) else (len(group_stack) + 1)
                        group_stack.append(gid)
                elif wm_op == GEM_END_GROUP:  # Canonical GEM_END_GROUP (11)
                    if group_stack:
                        group_stack.pop()
                elif wm_op == 49:  # No-Line
                    no_line = bool(integers[1]) if len(integers) >= 2 else True
                elif wm_op == 50:  # Shadow On
                    dx = int(integers[1]) if len(integers) >= 2 else 4
                    dy = int(integers[2]) if len(integers) >= 3 else 4
                    shadow_state = {"dx": dx, "dy": dy}
                elif wm_op == 51:  # Shadow Off
                    shadow_state = None
                elif wm_op == 80:  # Start Compound Area
                    compound_area_depth += 1
                elif wm_op == 81:  # End Compound Area
                    compound_area_depth = max(0, compound_area_depth - 1)
            continue
        if command == 15 and integers:
            line_type = int(integers[0])
        elif command == 16 and points:
            width = max(1, abs(points[0][0]))
        elif command == 17 and integers:
            stroke = integers[0] % len(PALETTE)
        elif command == 18 and integers:
            marker_type = int(integers[0])
        elif command == 19 and points:
            marker_height = max(1, abs(points[0][1]))
        elif command == 20 and integers:
            marker_color = integers[0] % len(PALETTE)
        elif command == 21 and integers:
            text_font = int(integers[0])
        elif command == 22 and integers:
            stroke = integers[0] % len(PALETTE)
        elif command == 23 and integers:
            fill_interior = int(integers[0])
            hollow = fill_interior == 0
        elif command == 24 and integers:
            fill_style = int(integers[0])
        elif command == 25 and integers:
            fill = integers[0] % len(PALETTE)
        elif command == 107 and integers:
            font_size = max(8, min(72, abs(integers[0])))
        elif command == 7 and points:
            # v_pmarker
            objects.append(
                {
                    "id": f"A{len(objects) + 1:06d}",
                    "layer": 1,
                    "kind": "marker",
                    "points": [{"x": x, "y": y} for x, y in points],
                    "markerType": marker_type,
                    "markerHeight": marker_height,
                    "stroke": PALETTE[marker_color],
                    "fill": PALETTE[fill],
                    "hollow": True,
                    "width": width,
                }
            )
            filled_points = None
        elif command == 114 and len(points) >= 2:
            # vr_recfl
            x0, y0 = points[0]
            x1, y1 = points[1]
            objects.append(
                {
                    "id": f"A{len(objects) + 1:06d}",
                    "layer": 1,
                    "kind": "rectangle",
                    "x": min(x0, x1),
                    "y": min(y0, y1),
                    "w": abs(x1 - x0),
                    "h": abs(y1 - y0),
                    "stroke": PALETTE[stroke],
                    "fill": PALETTE[fill],
                    "hollow": False,
                    "fillInterior": max(1, fill_interior),
                    "fillStyle": fill_style,
                    "width": width,
                }
            )
            filled_points = None
        elif command == 11 and points:
            if subcommand in (1, 8, 9) and len(points) >= 2:
                # v_bar (1), v_rbox (8), v_rfbox (9)
                x0, y0 = points[0]
                x1, y1 = points[1]
                w_box, h_box = abs(x1 - x0), abs(y1 - y0)
                is_round = subcommand in (8, 9)
                is_hollow = True if subcommand == 8 else (False if subcommand == 9 else hollow)
                objects.append(
                    _tag_scene({
                        "id": f"A{len(objects) + 1:06d}",
                        "layer": 1,
                        "kind": "rectangle",
                        "x": min(x0, x1),
                        "y": min(y0, y1),
                        "w": w_box,
                        "h": h_box,
                        "cornerRadius": round(min(w_box, h_box) * 0.14, 2) if is_round else 0,
                        "stroke": PALETTE[stroke],
                        "fill": PALETTE[fill],
                        "hollow": is_hollow,
                        "fillInterior": fill_interior,
                        "fillStyle": fill_style,
                        "width": width,
                    })
                )
            elif subcommand == 4 and len(points) >= 2:
                # v_circle: canonical 3-point [(xc,yc),(0,0),(r,0)] and legacy 2-point [(xc,yc),(r,0)]
                cx, cy = points[0]
                rad = max(1, abs(points[2][0])) if len(points) >= 3 else max(1, abs(points[1][0]))
                objects.append(
                    _tag_scene({
                        "id": f"A{len(objects) + 1:06d}",
                        "layer": 1,
                        "kind": "ellipse",
                        "x": cx - rad,
                        "y": cy - rad,
                        "w": rad * 2,
                        "h": rad * 2,
                        "stroke": PALETTE[stroke],
                        "fill": PALETTE[fill],
                        "hollow": hollow,
                        "fillInterior": fill_interior,
                        "fillStyle": fill_style,
                        "width": width,
                    })
                )
            elif subcommand == 5 and len(points) >= 2:
                # v_ellipse
                cx, cy = points[0]
                rx, ry = max(1, abs(points[1][0])), max(1, abs(points[1][1]))
                objects.append(
                    _tag_scene({
                        "id": f"A{len(objects) + 1:06d}",
                        "layer": 1,
                        "kind": "ellipse",
                        "x": cx - rx,
                        "y": cy - ry,
                        "w": rx * 2,
                        "h": ry * 2,
                        "stroke": PALETTE[stroke],
                        "fill": PALETTE[fill],
                        "hollow": hollow,
                        "fillInterior": fill_interior,
                        "fillStyle": fill_style,
                        "width": width,
                    })
                )
            elif subcommand in (2, 3, 6, 7) and len(points) >= 2:
                # v_arc (2), v_pieslice (3): canonical 4-point [(xc,yc),(0,0),(0,0),(r,0)] + legacy 2/3-point
                # v_ellarc (6), v_ellpie (7): 2-point [(xc,yc),(rx,ry)]
                cx, cy = points[0]
                if subcommand in (2, 3):
                    if len(points) >= 4:
                        rx = ry = max(1, abs(points[3][0]))
                    elif len(points) == 3:
                        rx = ry = max(1, abs(points[2][0]))
                    else:
                        rx = ry = max(1, abs(points[1][0]))
                else:
                    rx, ry = max(1, abs(points[1][0])), max(1, abs(points[1][1]))
                beg_deg = float(integers[0]) / 10.0 if len(integers) >= 1 else 0.0
                end_deg = float(integers[1]) / 10.0 if len(integers) >= 2 else 180.0
                objects.append(
                    _tag_scene({
                        "id": f"A{len(objects) + 1:06d}",
                        "layer": 1,
                        "kind": "arc",
                        "x": cx - rx,
                        "y": cy - ry,
                        "w": rx * 2,
                        "h": ry * 2,
                        "startAngleDeg": beg_deg,
                        "endAngleDeg": end_deg,
                        "pie": subcommand in (3, 7),
                        "stroke": PALETTE[stroke],
                        "fill": PALETTE[fill],
                        "hollow": hollow if subcommand in (3, 7) else True,
                        "width": width,
                    })
                )
            elif subcommand == 10 and len(integers) > 2:
                # v_justified (PT 2.0 slide text)
                cs_name = charset_for_font_id(text_font)
                raw_b = bytes(v & 0xFF for v in integers[2:])
                text = decode_artline_bytes(
                    raw_b, charset=cs_name, dialect=ARTLINE_DIALECT_VENTURA_PT2, errors="replace"
                ).strip()
                if text:
                    objects.append(
                        {
                            "id": f"A{len(objects) + 1:06d}",
                            "layer": 1,
                            "kind": "text",
                            "x": points[0][0],
                            "y": points[0][1],
                            "text": text,
                            "textFont": text_font,
                            "charset": cs_name,
                            "stroke": PALETTE[stroke],
                            "fill": PALETTE[fill],
                            "hollow": True,
                            "width": width,
                            "fontSize": font_size,
                        }
                    )
            filled_points = None
        elif command in (6, 8, 9):
            if command == 6 and filled_points is not None:
                if points[:-1] == filled_points:
                    filled_points = None
                    continue
                filled_points = None
            object_id = f"A{len(objects) + 1:06d}"
            base = {
                "id": object_id,
                "layer": 1,
                "stroke": PALETTE[stroke],
                "fill": PALETTE[fill],
                "hollow": hollow,
                "lineType": line_type,
                "width": width,
            }
            if command == 8 and points:
                cs_name = charset_for_font_id(text_font)
                raw_b = bytes(value & 0xFF for value in integers)
                text = decode_artline_bytes(
                    raw_b, charset=cs_name, dialect=ARTLINE_DIALECT_VENTURA_PT2, errors="replace"
                )
                objects.append({
                    **base,
                    "kind": "text",
                    "x": points[0][0],
                    "y": points[0][1],
                    "text": text,
                    "textFont": text_font,
                    "charset": cs_name,
                    "fontSize": font_size,
                })
                filled_points = None
                continue
            if len(points) < 2:
                continue
            closed = points[0] == points[-1] or command == 9
            kind = "line" if len(points) == 2 and not closed else ("quill" if closed else "sketch")
            item: dict[str, Any] = {**base, "kind": kind}
            if kind == "line":
                item.update({"x1": points[0][0], "y1": points[0][1], "x2": points[1][0], "y2": points[1][1]})
            else:
                item.update({"points": [{"x": x, "y": y} for x, y in points], "closed": closed, "smooth": False})
                if command == 9:
                    item["hollow"] = False
            objects.append(_tag_scene(item))
            filled_points = points if command == 9 else None

    return {
        "schema": "gem-formats/atelier-document-v1",
        "canvas": {"width": max(1, abs(parsed["xmaxc"] - parsed["xminc"])) or 960, "height": max(1, abs(parsed["ymaxc"] - parsed["yminc"])) or 640},
        "layers": {"1": True, "2": True, "3": True},
        "activeLayer": 1,
        "config": {},
        "objects": objects,
        "source_format": {
            "name": "GEM metafile",
            "version": parsed["version"],
            "coords": parsed["coords"],
            "bbox": [parsed["xmin"], parsed["ymin"], parsed["xmax"], parsed["ymax"]],
            "page_mm_tenths": [parsed["xpage"], parsed["ypage"]],
            "coord_system": [parsed["xminc"], parsed["yminc"], parsed["xmaxc"], parsed["ymaxc"]],
            "meta_extents": meta_extents,
            "meta_filenames": meta_filenames,
        },
    }


def spatial_scene_to_gem_metafile(scene_graph: dict[str, Any]) -> bytes:
    """Walk a GEM Spatial Scene Graph (S_SCENE) into a device-independent .GEM VDI Metafile.

    Implements Balma & Fitler (1986) Ch 6 p. 372: because AES objc_draw cannot emit
    directly into a metafile, the shell walks its object hierarchy into VDI primitives.
    """
    objects: list[dict[str, Any]] = []
    # Top masthead plate
    objects.append({
        "id": "M_HDR", "layer": 1, "kind": "rectangle",
        "x": 24, "y": 20, "w": 912, "h": 44, "cornerRadius": 6,
        "stroke": "#0000ff", "fill": "#000000", "hollow": False, "width": 2,
    })
    session_id = str(scene_graph.get("session_id") or "standby")
    active_page = str(scene_graph.get("active_page") or "canvas")
    objects.append({
        "id": "M_TITLE", "layer": 1, "kind": "text",
        "x": 42, "y": 48, "text": f"Nuclide Research ||| GEM Spatial Scene [{active_page}] ({session_id})",
        "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 14,
    })

    zones = list(scene_graph.get("zones") or [])
    col_w = 290
    gap = 20
    for z_idx, zone in enumerate(zones[:3]):
        zx = 24 + z_idx * (col_w + gap)
        zy = 84
        stroke = "#0000ff" if z_idx == 0 else ("#000000" if z_idx == 1 else "#ff00ff")
        objects.append({
            "id": f"Z_{z_idx}", "layer": 1, "kind": "rectangle",
            "x": zx, "y": zy, "w": col_w, "h": 380, "cornerRadius": 8,
            "stroke": stroke, "fill": "#ffffff", "hollow": True, "width": 2,
        })
        objects.append({
            "id": f"ZT_{z_idx}", "layer": 1, "kind": "text",
            "x": zx + 16, "y": zy + 28,
            "text": str(zone.get("title") or zone.get("id") or f"Zone {z_idx}").upper(),
            "stroke": stroke, "fill": stroke, "fontSize": 13,
        })
        for a_idx, app in enumerate(list(zone.get("apps") or [])[:6]):
            ay = zy + 48 + a_idx * 50
            objects.append({
                "id": f"A_{z_idx}_{a_idx}", "layer": 1, "kind": "rectangle",
                "x": zx + 14, "y": ay, "w": col_w - 28, "h": 38, "cornerRadius": 4,
                "stroke": stroke, "fill": "#c0c0c0", "hollow": False,
                "fillInterior": 2, "fillStyle": 4, "width": 1,
            })
            objects.append({
                "id": f"AL_{z_idx}_{a_idx}", "layer": 1, "kind": "text",
                "x": zx + 26, "y": ay + 24,
                "text": str(app.get("label") or app.get("id") or ""),
                "stroke": "#000000", "fill": "#000000", "fontSize": 11,
            })

    # Bottom 7-slot Enterprise Dock
    dock = list(scene_graph.get("dock") or [])
    if dock:
        dw = min(912, len(dock) * 118 + 24)
        dx0 = (960 - dw) // 2
        objects.append({
            "id": "DOCK_BAR", "layer": 1, "kind": "rectangle",
            "x": dx0, "y": 496, "w": dw, "h": 68, "cornerRadius": 10,
            "stroke": "#0000ff", "fill": "#000000", "hollow": True, "width": 2,
        })
        for d_idx, item in enumerate(dock[:7]):
            ix = dx0 + 16 + d_idx * 118
            objects.append({
                "id": f"DOCK_{d_idx}", "layer": 1, "kind": "text",
                "x": ix + 8, "y": 536,
                "text": str(item.get("label") or item.get("id") or "")[:12],
                "stroke": "#000000", "fill": "#000000", "fontSize": 11,
            })

    return write_gem({
        "title": f"GEM Spatial Scene ({active_page})",
        "canvas": {"width": 960, "height": 600},
        "layers": {"1": True},
        "objects": objects,
    })


def import_gem(path: Path) -> dict[str, Any]:
    return read_gem_document(path.read_bytes())


# ---------------------------------------------------------------------------
# .OUT Compound-Document (<ESC><ESC>GEM,x,y,w,h,PATH) & OUTPUT.APP .LIS Queue
# ---------------------------------------------------------------------------


def parse_gem_out_document(data: str | bytes) -> dict[str, Any]:
    """Parse a GEM `.OUT` compound-document stream containing `<ESC><ESC>GEM,x,y,w,h,PATH` directives.

    Accepts both raw binary `\\x1b\\x1bGEM,x,y,w,h,PATH` and literal `<ESC><ESC>GEM,x,y,w,h,PATH`.
    """
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    blocks: list[dict[str, Any]] = []
    embeds: list[dict[str, Any]] = []
    for line_no, raw_ln in enumerate(text.splitlines(), start=1):
        stripped = raw_ln.strip()
        prefix = None
        if stripped.startswith("\x1b\x1bGEM,"):
            prefix = "\x1b\x1bGEM,"
        elif stripped.upper().startswith("<ESC><ESC>GEM,"):
            prefix = stripped[:14]
        if prefix is not None:
            rest = stripped[len(prefix):]
            parts = [p.strip() for p in rest.split(",")]
            if len(parts) < 5:
                raise ValueError(f"Line {line_no}: malformed .OUT GEM embed directive (expected x,y,w,h,PATH)")
            embed = {
                "kind": "gem_embed",
                "line_no": line_no,
                "x": float(parts[0]),
                "y": float(parts[1]),
                "w": float(parts[2]),
                "h": float(parts[3]),
                "path": parts[4],
                "options": parts[5:],
            }
            blocks.append(embed)
            embeds.append(embed)
        else:
            blocks.append({"kind": "text", "line_no": line_no, "text": raw_ln})
    return {
        "format": "GEM_OUT_COMPOUND",
        "block_count": len(blocks),
        "embed_count": len(embeds),
        "embeds": embeds,
        "blocks": blocks,
    }


def serialize_gem_out_document(blocks: list[dict[str, Any]], *, binary_esc: bool = True) -> bytes:
    """Serialize structured text + GEM embed blocks into a GEM `.OUT` compound document."""
    esc = "\x1b\x1b" if binary_esc else "<ESC><ESC>"
    lines: list[str] = []
    for blk in blocks:
        if blk.get("kind") == "gem_embed":
            x = _number(float(blk.get("x", 0.0)))
            y = _number(float(blk.get("y", 0.0)))
            w = _number(float(blk.get("w", 100.0)))
            h = _number(float(blk.get("h", 100.0)))
            path = str(blk.get("path", "")).strip()
            opts = [str(o).strip() for o in (blk.get("options") or ()) if str(o).strip()]
            tail = ("," + ",".join(opts)) if opts else ""
            lines.append(f"{esc}GEM,{x},{y},{w},{h},{path}{tail}")
        else:
            lines.append(str(blk.get("text", "")))
    return ("\r\n".join(lines) + "\r\n").encode("ascii", "replace")


OUTPUT_LIS_MAX_ENTRIES = 36


def parse_output_lis(data: str | bytes) -> dict[str, Any]:
    """Parse an authentic GEM `OUTPUT.APP` batch queue `.LIS` file (strictly 1..36 entries)."""
    text = data.decode("ascii", "replace") if isinstance(data, (bytes, bytearray)) else str(data)
    entries: list[dict[str, Any]] = []
    options: dict[str, str] = {}
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith(";"):
            continue
        if ln.startswith("#") and "=" in ln:
            k, v = ln[1:].split("=", 1)
            options[k.strip().upper()] = v.strip()
            continue
        # Each entry line: PATH[,copies[,pause_flag[,device]]]
        parts = [p.strip() for p in ln.split(",") if p.strip() != ""]
        if not parts:
            continue
        path = parts[0]
        copies = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 1
        pause = (parts[2].upper() in ("1", "Y", "YES", "PAUSE")) if len(parts) >= 3 else False
        device = parts[3] if len(parts) >= 4 else options.get("DEVICE", "PRINTER")
        entries.append({
            "index": len(entries) + 1,
            "path": path,
            "copies": max(1, copies),
            "pause": pause,
            "device": device,
        })
    if not (1 <= len(entries) <= OUTPUT_LIS_MAX_ENTRIES):
        raise ValueError(
            f"OUTPUT.APP .LIS queue must contain 1..{OUTPUT_LIS_MAX_ENTRIES} entries (got {len(entries)})"
        )
    return {
        "format": "GEM_OUTPUT_LIS",
        "entry_count": len(entries),
        "max_entries": OUTPUT_LIS_MAX_ENTRIES,
        "options": options,
        "entries": entries,
    }


def serialize_output_lis(
    entries: list[dict[str, Any] | str],
    *,
    options: dict[str, Any] | None = None,
) -> str:
    """Serialize 1..36 file entries into an authentic GEM `OUTPUT.APP` `.LIS` batch queue."""
    if not (1 <= len(entries) <= OUTPUT_LIS_MAX_ENTRIES):
        raise ValueError(
            f"OUTPUT.APP .LIS queue requires 1..{OUTPUT_LIS_MAX_ENTRIES} entries (got {len(entries)})"
        )
    lines: list[str] = ["; GEM OUTPUT.APP Batch Queue (.LIS)"]
    for k, v in (options or {}).items():
        lines.append(f"#{str(k).strip().upper()}={str(v).strip()}")
    for item in entries:
        if isinstance(item, str):
            lines.append(item.strip())
        else:
            p = str(item["path"]).strip()
            copies = max(1, int(item.get("copies", 1)))
            pause = "1" if item.get("pause") else "0"
            dev = str(item.get("device") or "").strip()
            if dev:
                lines.append(f"{p},{copies},{pause},{dev}")
            elif copies != 1 or item.get("pause"):
                lines.append(f"{p},{copies},{pause}")
            else:
                lines.append(p)
    return "\r\n".join(lines) + "\r\n"
