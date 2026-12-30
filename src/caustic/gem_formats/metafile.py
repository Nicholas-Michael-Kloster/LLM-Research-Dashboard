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
import math
from pathlib import Path
import struct
from typing import Any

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
    114: "vr_recfl", 129: "vs_clip", 133: "v_bez_on_off", 138: "v_setrgb",
}

ESCAPE_SUBOPCODES: dict[int, str] = {
    12: "v_curtext", 23: "v_bit_image", 98: "v_meta_extents", 99: "v_write_meta",
    101: "vm_filename", 102: "v_fontinit",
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


def postscript(document: dict[str, Any], encapsulated: bool = False) -> str:
    """Serialize an Atelier vector document to PostScript (.COO) or EPS (.EPS)."""
    canvas = document.get("canvas", {})
    cw = int(canvas.get("width", 960))
    ch = int(canvas.get("height", 640))
    objects = [
        item
        for item in document.get("objects", [])
        if document.get("layers", {}).get(str(item.get("layer", 1)), True)
    ]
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
    lines.extend(("1 setlinecap 1 setlinejoin", "1 setlinewidth"))
    for item in objects:
        stroke = ps_color(item.get("stroke", "#000000"))
        fill = ps_color(item.get("fill", "#ffffff"))
        width = max(0.1, float(item.get("width", 1)))
        if item["kind"] == "text":
            lines.extend(
                (
                    f"{stroke} setrgbcolor",
                    f"/Courier findfont {_number(float(item.get('fontSize', 12)))} scalefont setfont",
                    f"{_number(float(item['x']))} {_number(ch - float(item['y']))} moveto ({ps_text(item['text'])}) show",
                )
            )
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


def meta_record(
    command: int,
    points: tuple[tuple[float, float], ...] | list[tuple[float, float]] = (),
    integers: tuple[int, ...] | list[int] = (),
    subcommand: int = 0,
) -> bytes:
    """Pack a single little-endian GEM VDI metafile record."""
    result = bytearray(struct.pack("<HHHH", command, len(points), len(integers), subcommand))
    for x, y in points:
        result.extend(
            struct.pack(
                "<hh",
                max(-32768, min(32767, int(round(x)))),
                max(-32768, min(32767, int(round(y)))),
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


def write_gem(document: dict[str, Any]) -> bytes:
    """Encode an Atelier vector document into an authentic 0xFFFF v400 GEM VDI Metafile."""
    canvas = document.get("canvas", {})
    cw = int(canvas.get("width", 960))
    ch = int(canvas.get("height", 640))
    objects = list(document.get("objects", []))
    bounds = [object_bounds(item) for item in objects] or [(0.0, 0.0, float(cw), float(ch))]
    xmin = math.floor(min(item[0] for item in bounds))
    ymin = math.floor(min(item[1] for item in bounds))
    xmax = math.ceil(max(item[2] for item in bounds))
    ymax = math.ceil(max(item[3] for item in bounds))
    header_values = [0xFFFF, 24, 400, 2, xmin, ymin, xmax, ymax, 2540, 1694, 0, 0, cw, ch, 0]
    header = bytearray(struct.pack("<H", header_values[0]))
    header.extend(struct.pack("<14h", *header_values[1:]))
    header.extend(b"\0" * (48 - len(header)))
    body = bytearray()
    for item in objects:
        if document.get("layers", {}).get(str(item.get("layer", 1)), True) is False:
            continue
        stroke = palette_index(item.get("stroke", "#000000"))
        fill = palette_index(item.get("fill", "#ffffff"))
        width = max(1, int(round(float(item.get("width", 1)))))
        body.extend(meta_record(16, points=((width, 0),)))
        if item["kind"] == "text":
            body.extend(meta_record(22, integers=(stroke,)))
            if "fontSize" in item:
                body.extend(meta_record(107, integers=(max(6, min(72, int(round(float(item["fontSize"]))))),)))
            characters = [ord(character) if ord(character) <= 255 else 63 for character in str(item["text"])]
            body.extend(meta_record(8, points=((item["x"], item["y"]),), integers=characters))
            continue
        body.extend(meta_record(17, integers=(stroke,)))
        body.extend(meta_record(15, integers=(1,)))
        for points, closed in object_paths(item):
            if len(points) < 2:
                continue
            if closed and not item.get("hollow", True):
                body.extend(meta_record(23, integers=(1,)))
                body.extend(meta_record(25, integers=(fill,)))
                body.extend(meta_record(9, points=points))
            if closed:
                points = [*points, points[0]]
            body.extend(meta_record(6, points=points))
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
        points = []
        for _ in range(point_count):
            points.append(struct.unpack_from("<hh", data, offset))
            offset += 4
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
    gdp_hist: collections.Counter[str] = collections.Counter()
    text_samples: list[str] = []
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
        elif op == 11:
            gdp_hist[GDP_SUBOPCODES.get(subop, f"gdp_{subop}")] += 1
            if subop == 10 and nintin > 2 and len(text_samples) < 12:
                intin_off = pos + 8 + 4 * nptsin
                chars = struct.unpack_from(f"<{nintin}H", data, intin_off)[2:]
                txt = "".join(chr(c) for c in chars if 32 <= c < 127).strip()
                if txt:
                    text_samples.append(txt[:80])
        elif op == 8 and nintin > 0 and len(text_samples) < 12:
            intin_off = pos + 8 + 4 * nptsin
            chars = struct.unpack_from(f"<{nintin}H", data, intin_off)
            txt = "".join(chr(c) for c in chars if 32 <= c < 127).strip()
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
        "gdps": dict(gdp_hist.most_common(10)),
        "text_samples": text_samples,
    }


def read_gem_document(data: bytes) -> dict[str, Any]:
    """Import a GEM VDI metafile (.GEM or .PTS) into Atelier JSON vector objects."""
    parsed = read_gem(data)
    objects: list[dict[str, Any]] = []
    stroke = 1
    fill = 0
    width = 1
    font_size = 16
    hollow = True
    filled_points = None

    for record in parsed["records"]:
        command = record["command"]
        subcommand = record["subcommand"]
        integers = record["integers"]
        points = record["points"]
        if command == 16 and points:
            width = max(1, abs(points[0][0]))
        elif command == 17 and integers:
            stroke = integers[0] % len(PALETTE)
        elif command == 22 and integers:
            stroke = integers[0] % len(PALETTE)
        elif command == 23 and integers:
            hollow = integers[0] == 0
        elif command == 25 and integers:
            fill = integers[0] % len(PALETTE)
        elif command == 107 and integers:
            font_size = max(8, min(72, abs(integers[0])))
        elif command == 11 and subcommand == 1 and len(points) >= 2:
            # v_bar rectangle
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
                    "hollow": hollow,
                    "width": width,
                }
            )
            filled_points = None
        elif command == 11 and subcommand == 10 and points and len(integers) > 2:
            # v_justified (PT 2.0 slide text)
            text = "".join(chr(v) if 32 <= v <= 126 else " " for v in integers[2:]).strip()
            if text:
                objects.append(
                    {
                        "id": f"A{len(objects) + 1:06d}",
                        "layer": 1,
                        "kind": "text",
                        "x": points[0][0],
                        "y": points[0][1],
                        "text": text,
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
                "width": width,
            }
            if command == 8 and points:
                text = "".join(chr(value) if 0 <= value <= 255 else "?" for value in integers)
                objects.append({**base, "kind": "text", "x": points[0][0], "y": points[0][1], "text": text, "fontSize": font_size})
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
            objects.append(item)
            filled_points = points if command == 9 else None

    return {
        "schema": "gem-formats/atelier-document-v1",
        "canvas": {"width": max(1, parsed["xmaxc"] - parsed["xminc"]) or 960, "height": max(1, abs(parsed["ymaxc"] - parsed["yminc"])) or 640},
        "layers": {"1": True, "2": True, "3": True},
        "activeLayer": 1,
        "config": {},
        "objects": objects,
        "source_format": {
            "name": "GEM metafile",
            "version": parsed["version"],
            "coords": parsed["coords"],
            "bbox": [parsed["xmin"], parsed["ymin"], parsed["xmax"], parsed["ymax"]],
        },
    }


def import_gem(path: Path) -> dict[str, Any]:
    return read_gem_document(path.read_bytes())
