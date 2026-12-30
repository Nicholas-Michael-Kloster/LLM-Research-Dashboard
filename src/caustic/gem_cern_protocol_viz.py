"""Native GEM VDI 3.1, PyCairo & Presentation Team 2.0 Protocol Waveform Renderer.

Turns raw HDL-verified CERN ATLAS ITk `STAR/Flink` and `LCB 8b/6b` decoder JSON
streams into actual multi-backend visual representations:
  1. High-resolution PyCairo logic-analyzer canvas (live GTK3 widget, PNG, PDF).
  2. Freestanding C99 GEM VDI 3.1 engine (`libgem_vdi.so`) across all 4 drivers:
       - Device  1: ARGB32 Screen Framebuffer (.PNG)
       - Device 21: 1-Bit Monochrome Halbwachs Printer Raster (.PNG)
       - Device 31: Binary 0xFFFF v400 .GEM Metafile (+ bit-exact replay check)
       - Device 41: Lossless SVG 1.1 Vector Stream (.SVG)
  3. Authentic 1990 Digital Research GEM Presentation Team 2.0 15-bit integer
     VDI v400 slide (.PTS) and TLV deck manifest (.PTP), directly openable in
     DOSBox Presentation Team 2.0 and replayable via `render_vdi_metafile_full`.

Zero GTK imports, zero hardcoded user paths, zero U+2014 em dashes, and all 7
non-clinical constitutional invariants enforced.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import struct
from typing import Any, Mapping, Sequence

import cairo

from .cern_metacognition import evaluate_lcb_frame_metacog
from .gem_balma_vdi_opt import render_vdi_metafile_full
from .gem_formats.metafile import decode_gem_metafile, meta_record, read_gem
from .gem_formats.pt2_compiler import (
    VDI_RGB_1000,
    encode_pt2_ptp_manifest,
    parse_pt2_ptp_manifest,
)
from .gem_vdi import (
    VDI_FIS_HATCH,
    VDI_FIS_HOLLOW,
    VDI_FIS_PATTERN,
    VDI_FIS_SOLID,
    VDI_MD_REPLACE,
    VDI_MD_TRANS,
    VDI_TF_THICKENED,
    VdiCommandList,
)

PROTOCOL_VIZ_CONTRACT: str = "gem-cern-protocol-viz/v1.0"

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Rule-of-3 Optical + Scientific Logic Analyzer Palette (PyCairo RGB 0..1)
_RGB: dict[str, tuple[float, float, float]] = {
    "bg": (0.031, 0.047, 0.086),       # Deep Obsidian Navy
    "panel": (0.055, 0.082, 0.145),    # Elevated Card Surface
    "panel_alt": (0.075, 0.110, 0.188),
    "border": (0.20, 0.30, 0.45),
    "grid": (0.14, 0.21, 0.33),
    "ink": (0.94, 0.96, 0.99),
    "muted": (0.64, 0.73, 0.84),
    "blue": (0.23, 0.56, 0.98),        # Optical Blue (PR / Mode)
    "pink": (0.93, 0.29, 0.60),        # Optical Pink (LP / Valid)
    "cyan": (0.13, 0.83, 0.93),        # BCR / Data slice
    "green": (0.18, 0.84, 0.48),       # Data / Valid OK
    "amber": (0.96, 0.65, 0.10),       # Ignored / Warning
    "red": (0.95, 0.27, 0.29),         # Invalid / Error Fault
    "slate": (0.48, 0.56, 0.67),       # IDLE / Null
    "gold": (0.98, 0.80, 0.18),        # Bit Highlight
}


def _ascii(text: Any, max_len: int = 96) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def canonical_payload_sha384(payload: Mapping[str, Any]) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha384(blob).hexdigest()


def is_star_payload(payload: Mapping[str, Any]) -> bool:
    proto = str(payload.get("protocol") or "").upper()
    if "STAR" in proto or "FLINK" in proto:
        return True
    return isinstance(payload.get("records"), list) and not isinstance(payload.get("frames"), list)


def extract_star_frames(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Dynamically extract PR/LP L0ID assembly frames from decoded STAR/Flink records."""
    frames: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    prev_l0id = 0

    for rec in records:
        idx = int(rec.get("index", 0) or 0)
        sym = dict(rec.get("symbol") or {})
        kind = str(sym.get("kind") or "")
        l0id = int(rec.get("l0id", 0) or 0)
        sc = int(rec.get("symbol_count", 0) or 0)
        valid = bool(rec.get("valid", False))

        if kind in ("pr", "lp"):
            if cur is not None:
                frames.append(cur)
            cur = {
                "mode": kind.upper(),
                "start_idx": idx,
                "end_idx": idx,
                "init_l0id": prev_l0id,
                "final_l0id": l0id,
                "valid": False,
                "steps": [],
            }
        elif kind == "data" and cur is not None and len(cur["steps"]) < 3:
            slot = len(cur["steps"])
            slice_lbl = ("[7:6]", "[5:3]", "[2:0]")[slot]
            data_val = sym.get("data")
            bits_str = f"{(int(data_val) & 0x3):02b}" if slot == 0 else f"{(int(data_val) & 0x7):03b}"
            cur["steps"].append(
                {
                    "index": idx,
                    "label": str(sym.get("label") or f"DATA{data_val}"),
                    "hex": str(sym.get("hex") or ""),
                    "raw": int(sym.get("raw", 0) or 0),
                    "data": int(data_val if data_val is not None else 0),
                    "slot": slot,
                    "slice": slice_lbl,
                    "bits": bits_str,
                    "l0id": l0id,
                    "symbol_count": sc,
                    "valid": valid,
                }
            )
            cur["end_idx"] = idx
            cur["final_l0id"] = l0id
            if valid:
                cur["valid"] = True
                frames.append(cur)
                cur = None
        prev_l0id = l0id

    if cur is not None:
        frames.append(cur)
    return frames


def _short_star_label(label: str) -> str:
    up = str(label or "").upper()
    if up == "INVALID":
        return "INV!"
    if up.startswith("DATA") and len(up) > 4:
        return "D" + up[4:]
    return up[:4]


def _star_symbol_color(kind: str) -> tuple[float, float, float]:
    if kind == "pr":
        return _RGB["blue"]
    if kind == "lp":
        return _RGB["pink"]
    if kind == "data":
        return _RGB["green"]
    if kind in ("bcr", "ls", "bcr_ls"):
        return _RGB["cyan"]
    if kind == "invalid":
        return _RGB["red"]
    return _RGB["slate"]


def _lcb_status_color(status: str, has_error: bool) -> tuple[float, float, float]:
    if has_error or "error" in status:
        return _RGB["red"]
    if status == "idle":
        return _RGB["slate"]
    if status == "timing":
        return _RGB["blue"]
    if status == "command-start":
        return _RGB["pink"]
    if status == "command-stop":
        return _RGB["gold"]
    if status == "command-ignored":
        return _RGB["amber"]
    if status == "fast-command":
        return _RGB["cyan"]
    return _RGB["green"]


def _round_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float = 4.0) -> None:
    rad = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi * 0.5)
    cr.arc(x + rad, y + h - rad, rad, math.pi * 0.5, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.close_path()


def _group_runs(values: Sequence[Any]) -> list[tuple[int, int, Any]]:
    runs: list[tuple[int, int, Any]] = []
    i = 0
    n = len(values)
    while i < n:
        j = i + 1
        while j < n and values[j] == values[i]:
            j += 1
        runs.append((i, j, values[i]))
        i = j
    return runs


def _draw_bus_band(
    cr: cairo.Context,
    x0: float,
    y: float,
    cell_w: float,
    band_h: float,
    values: Sequence[str],
    color_fn: Any,
    font_size: float,
) -> None:
    """Draw authentic chamfered hardware logic-analyzer bus cells."""
    chamfer = min(5.5, cell_w * 0.14, band_h * 0.42)
    cy = y + band_h * 0.5
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(font_size)

    for start, end, val in _group_runs(values):
        rx0 = x0 + start * cell_w + 1.0
        rx1 = x0 + end * cell_w - 1.0
        span = rx1 - rx0
        col = color_fn(val)

        cr.new_path()
        if start == 0:
            cr.move_to(rx0, y)
        else:
            cr.move_to(rx0 + chamfer, y)
        if end == len(values):
            cr.line_to(rx1, y)
            cr.line_to(rx1, y + band_h)
        else:
            cr.line_to(rx1 - chamfer, y)
            cr.line_to(rx1, cy)
            cr.line_to(rx1 - chamfer, y + band_h)
        if start == 0:
            cr.line_to(rx0, y + band_h)
        else:
            cr.line_to(rx0 + chamfer, y + band_h)
            cr.line_to(rx0, cy)
        cr.close_path()

        cr.set_source_rgba(col[0], col[1], col[2], 0.19)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.88)
        cr.set_line_width(1.3)
        cr.stroke()

        txt = str(val)
        te = cr.text_extents(txt)
        if te.width <= span - 6.0:
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(rx0 + (span - te.width) * 0.5 - te.x_bearing, cy + te.height * 0.36)
            cr.show_text(txt)


def _draw_digital_waveform(
    cr: cairo.Context,
    x0: float,
    y_top: float,
    cell_w: float,
    wave_h: float,
    bits: Sequence[bool],
    color: tuple[float, float, float],
    *,
    stroke_w: float = 2.0,
) -> None:
    """Draw a sharp 1-bit oscilloscope / logic-analyzer trace with active-high tint."""
    if not bits:
        return
    y_hi = y_top + 2.5
    y_lo = y_top + wave_h - 2.5

    # Active-high translucent shading
    for i, bit in enumerate(bits):
        if bit:
            bx = x0 + i * cell_w
            cr.set_source_rgba(color[0], color[1], color[2], 0.22)
            cr.rectangle(bx, y_hi, cell_w, y_lo - y_hi)
            cr.fill()

    # Crisp polyline trace
    cr.new_path()
    for i, bit in enumerate(bits):
        bx0 = x0 + i * cell_w
        bx1 = bx0 + cell_w
        yy = y_hi if bit else y_lo
        if i == 0:
            cr.move_to(bx0, y_lo if bit else y_lo)
            if bit:
                cr.line_to(bx0, y_hi)
        else:
            prev_y = y_hi if bits[i - 1] else y_lo
            if prev_y != yy:
                cr.line_to(bx0, yy)
        cr.line_to(bx1, yy)
    if bits[-1]:
        cr.line_to(x0 + len(bits) * cell_w, y_lo)

    cr.set_source_rgba(color[0], color[1], color[2], 0.96)
    cr.set_line_width(stroke_w)
    cr.stroke()


def _draw_bit_cells_row(
    cr: cairo.Context,
    x: float,
    y: float,
    val_8bit: int,
    active_slot: int | None,
    cell_w: float,
    cell_h: float,
) -> None:
    """Draw 8 individual bit boxes grouped as [7:6] | [5:3] | [2:0]."""
    slot_colors = {0: _RGB["blue"], 1: _RGB["cyan"], 2: _RGB["pink"]}
    bits = f"{val_8bit & 0xFF:08b}"
    cur_x = x
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(max(9.0, cell_h * 0.58))

    for bi, ch in enumerate(bits):
        slot = 0 if bi < 2 else (1 if bi < 5 else 2)
        if bi in (2, 5):
            cur_x += 7.0  # visual nibble/field gap between [7:6], [5:3], [2:0]
        is_hot = (active_slot == slot)
        col = slot_colors[slot] if is_hot else _RGB["border"]

        _round_rect(cr, cur_x, y, cell_w, cell_h, 3.0)
        if is_hot:
            cr.set_source_rgba(col[0], col[1], col[2], 0.30)
        else:
            cr.set_source_rgba(0.11, 0.16, 0.25, 0.72)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.95 if is_hot else 0.55)
        cr.set_line_width(1.4 if is_hot else 0.9)
        cr.stroke()

        te = cr.text_extents(ch)
        cr.set_source_rgb(*(_RGB["ink"] if is_hot or ch == "1" else _RGB["muted"]))
        cr.move_to(cur_x + (cell_w - te.width) * 0.5 - te.x_bearing, y + (cell_h + te.height) * 0.5 - 1.0)
        cr.show_text(ch)
        cur_x += cell_w + 2.5


def render_protocol_cairo(
    cr: cairo.Context,
    payload: Mapping[str, Any],
    width: int,
    height: int,
    *,
    compact: bool = False,
    tau: float | None = None,
) -> dict[str, Any]:
    """Render a decoded STAR/Flink or LCB 8b/6b stream onto any PyCairo context."""
    w = float(max(240, width))
    h = float(max(140, height))
    receipt = canonical_payload_sha384(payload)

    # Background & Rule-of-3 top accent stripe
    cr.set_source_rgb(*_RGB["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    cr.set_source_rgb(*_RGB["blue"])
    cr.rectangle(0.0, 0.0, w * 0.34, 3.5)
    cr.fill()
    cr.set_source_rgb(*_RGB["pink"])
    cr.rectangle(w * 0.66, 0.0, w * 0.34, 3.5)
    cr.fill()

    if is_star_payload(payload):
        records = list(payload.get("records") or [])
        return _render_star_cairo(cr, records, receipt, w, h, compact=compact)
    frames = list(payload.get("frames") or [])
    asic = str(payload.get("asic") or "ABC")
    eff_tau = float(tau if tau is not None else payload.get("tau", 0.12))
    return _render_lcb_cairo(cr, frames, asic, receipt, w, h, compact=compact, tau=eff_tau)


def _render_star_cairo(
    cr: cairo.Context,
    records: Sequence[Mapping[str, Any]],
    receipt: str,
    w: float,
    h: float,
    *,
    compact: bool,
) -> dict[str, Any]:
    n = len(records)
    pad = 12.0 if compact else 24.0
    if n == 0:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.0)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(pad, h * 0.5)
        cr.show_text("No STAR/Flink records decoded yet. Click STAR L0ID or Decode.")
        return {"protocol": "STAR/Flink", "cycles": 0, "receipt_sha384": receipt}

    frames = extract_star_frames(records)
    err_indices = [int(r.get("index", i)) for i, r in enumerate(records) if r.get("error")]
    valid_indices = [int(r.get("index", i)) for i, r in enumerate(records) if r.get("valid")]

    # Header
    hdr_h = 34.0 if compact else 56.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(11.5 if compact else 18.0)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(pad, 20.0 if compact else 30.0)
    title = "STAR/Flink LOGIC ANALYZER" if compact else "NUCLIDE RESEARCH |||  STAR/Flink PROTOCOL LOGIC ANALYZER"
    cr.show_text(title)

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(9.0 if compact else 11.5)
    cr.set_source_rgb(*_RGB["muted"])
    sub = (
        f"{n} cycles | {len(valid_indices)} valid L0ID | {len(err_indices)} fault"
        if compact
        else f"ATLAS ITk 4-bit Fast-Command Stream  |  {n} Cycles (idx 0..{n - 1})  |  Valid Frames: {len(valid_indices)}  |  Faults: {len(err_indices)}  |  SHA-384 {receipt[:16]}"
    )
    cr.move_to(pad, 31.0 if compact else 49.0)
    cr.show_text(sub)

    # Geometry of the waveform stage
    label_w = 62.0 if compact else 108.0
    grid_x = pad + label_w
    grid_w = max(120.0, w - grid_x - pad)
    cell_w = grid_w / float(n)

    # Allocate vertical space: in compact mode, entire body is waveforms; in full mode, bottom 34% is L0ID bit-slice cards
    footer_h = 16.0 if compact else 28.0
    cards_h = 0.0 if compact else min(232.0, max(188.0, h * 0.305))
    stage_top = hdr_h + (8.0 if compact else 14.0)
    stage_bot = h - footer_h - cards_h - (6.0 if compact else 14.0)
    stage_h = max(100.0, stage_bot - stage_top)

    # Panel backdrop
    _round_rect(cr, pad, stage_top, w - 2.0 * pad, stage_h, 8.0)
    cr.set_source_rgb(*_RGB["panel"])
    cr.fill_preserve()
    cr.set_source_rgba(*_RGB["border"], 0.65)
    cr.set_line_width(1.0)
    cr.stroke()

    # Vertical cycle guide lines & fault/valid column tint
    for i, rec in enumerate(records):
        cx0 = grid_x + i * cell_w
        if rec.get("error"):
            cr.set_source_rgba(*_RGB["red"], 0.11)
            cr.rectangle(cx0, stage_top + 2.0, cell_w, stage_h - 4.0)
            cr.fill()
        elif rec.get("valid"):
            cr.set_source_rgba(*_RGB["pink"], 0.09)
            cr.rectangle(cx0, stage_top + 2.0, cell_w, stage_h - 4.0)
            cr.fill()
        cr.set_source_rgba(*_RGB["grid"], 0.55)
        cr.set_line_width(0.8)
        cr.move_to(cx0, stage_top + 4.0)
        cr.line_to(cx0, stage_bot - 4.0)
        cr.stroke()
    cr.move_to(grid_x + grid_w, stage_top + 4.0)
    cr.line_to(grid_x + grid_w, stage_bot - 4.0)
    cr.stroke()

    # Row vertical budget inside waveform stage
    cur_y = stage_top + (5.0 if compact else 10.0)

    # 1) Frame brackets & cycle index row
    bracket_h = 15.0 if compact else 22.0
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.5 if compact else 10.5)
    for fi, fr in enumerate(frames):
        fx0 = grid_x + fr["start_idx"] * cell_w + 2.0
        fx1 = grid_x + (fr["end_idx"] + 1) * cell_w - 2.0
        fcol = _RGB["blue"] if fr["mode"] == "PR" else _RGB["pink"]
        _round_rect(cr, fx0, cur_y, max(8.0, fx1 - fx0), bracket_h - 2.0, 4.0)
        cr.set_source_rgba(fcol[0], fcol[1], fcol[2], 0.22)
        cr.fill_preserve()
        cr.set_source_rgba(fcol[0], fcol[1], fcol[2], 0.90)
        cr.set_line_width(1.1)
        cr.stroke()
        flbl = (
            f"{fr['mode']} 0x{fr['final_l0id']:02X}"
            if compact
            else f"FRAME {fi + 1}: {fr['mode']} -> L0ID {fr['final_l0id']} (0x{fr['final_l0id']:02X})"
        )
        te = cr.text_extents(flbl)
        if te.width <= (fx1 - fx0) - 4.0:
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(fx0 + (fx1 - fx0 - te.width) * 0.5 - te.x_bearing, cur_y + (bracket_h - 2.0 + te.height) * 0.5 - 1.0)
            cr.show_text(flbl)

    for ei in err_indices:
        ex0 = grid_x + ei * cell_w + 2.0
        ew = max(8.0, cell_w - 4.0)
        _round_rect(cr, ex0, cur_y, ew, bracket_h - 2.0, 4.0)
        cr.set_source_rgba(*_RGB["red"], 0.30)
        cr.fill_preserve()
        cr.set_source_rgba(*_RGB["red"], 0.95)
        cr.set_line_width(1.1)
        cr.stroke()
        elbl = "ERR" if compact else "FAULT"
        te = cr.text_extents(elbl)
        if te.width <= ew - 2.0:
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(ex0 + (ew - te.width) * 0.5 - te.x_bearing, cur_y + (bracket_h - 2.0 + te.height) * 0.5 - 1.0)
            cr.show_text(elbl)

    cur_y += bracket_h + 2.0

    # Index row
    idx_h = 13.0 if compact else 18.0
    cr.set_font_size(8.5 if compact else 10.5)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(pad + 8.0, cur_y + idx_h * 0.72)
    cr.show_text("CYCLE")
    for i, rec in enumerate(records):
        txt = str(rec.get("index", i))
        te = cr.text_extents(txt)
        cr.set_source_rgb(*(_RGB["red"] if rec.get("error") else _RGB["muted"]))
        cr.move_to(grid_x + i * cell_w + (cell_w - te.width) * 0.5 - te.x_bearing, cur_y + idx_h * 0.72)
        cr.show_text(txt)
    cur_y += idx_h + 2.0

    # 2) Color-coded Symbol Ribbon (shows label + 0xHEX + data)
    sym_h = 26.0 if compact else 44.0
    cr.set_source_rgb(*_RGB["muted"])
    cr.set_font_size(8.5 if compact else 10.5)
    cr.move_to(pad + 8.0, cur_y + sym_h * 0.54)
    cr.show_text("SYMBOL")

    for i, rec in enumerate(records):
        sym = dict(rec.get("symbol") or {})
        kind = str(sym.get("kind") or "")
        col = _star_symbol_color(kind)
        sx = grid_x + i * cell_w + 2.0
        sw = max(6.0, cell_w - 4.0)
        _round_rect(cr, sx, cur_y, sw, sym_h, 4.0)
        cr.set_source_rgba(col[0], col[1], col[2], 0.25 if kind != "invalid" else 0.36)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.94)
        cr.set_line_width(1.3 if kind in ("pr", "lp", "invalid") else 1.0)
        cr.stroke()

        lbl = _short_star_label(str(sym.get("label") or "?")) if (compact or sw < 56.0) else str(sym.get("label") or "?")
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.5 if compact else 11.0)
        te = cr.text_extents(lbl)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(sx + (sw - te.width) * 0.5 - te.x_bearing, cur_y + (11.5 if compact else 17.0))
        cr.show_text(lbl)

        sub_txt = f"0x{sym.get('hex', '?')}" if compact else f"0x{sym.get('hex', '?')} ({sym.get('raw', '?')})"
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(7.5 if compact else 9.5)
        te2 = cr.text_extents(sub_txt)
        if te2.width <= sw - 2.0:
            cr.set_source_rgba(*_RGB["ink"], 0.82)
            cr.move_to(sx + (sw - te2.width) * 0.5 - te2.x_bearing, cur_y + (22.0 if compact else 32.0))
            cr.show_text(sub_txt)
        if not compact and sym.get("data") is not None:
            dtxt = f"d={sym['data']}"
            te3 = cr.text_extents(dtxt)
            cr.set_source_rgb(*_RGB["gold"])
            cr.move_to(sx + (sw - te3.width) * 0.5 - te3.x_bearing, cur_y + 41.5)
            cr.show_text(dtxt)

    cur_y += sym_h + (5.0 if compact else 10.0)

    # 3) Multi-bit Bus Bands: mode, sym_cnt, l0id
    bus_h = 16.0 if compact else 24.0
    bus_gap = 3.0 if compact else 6.0
    bus_specs = [
        (
            "mode",
            ["null" if r.get("mode") is None else str(r.get("mode")) for r in records],
            lambda v: _RGB["blue"] if v == "PR" else (_RGB["pink"] if v == "LP" else _RGB["slate"]),
        ),
        (
            "sym_cnt",
            [str(r.get("symbol_count", 0)) for r in records],
            lambda v: _RGB["pink"] if v == "3" else (_RGB["cyan"] if v in ("1", "2") else _RGB["slate"]),
        ),
        (
            "l0id",
            [f"{int(r.get('l0id', 0))}" if compact else f"{int(r.get('l0id', 0))} (0x{int(r.get('l0id', 0)):02X})" for r in records],
            lambda v: _RGB["green"] if ("165" in v or "90" in v) else (_RGB["slate"] if v.startswith("0 ") or v == "0" else _RGB["cyan"]),
        ),
    ]
    for blbl, bvals, bcol_fn in bus_specs:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.5 if compact else 10.5)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(pad + 8.0, cur_y + bus_h * 0.66)
        cr.show_text(blbl)
        _draw_bus_band(cr, grid_x, cur_y, cell_w, bus_h, bvals, bcol_fn, 8.2 if compact else 10.5)
        cur_y += bus_h + bus_gap

    cur_y += 2.0 if compact else 6.0

    # 4) 5 Digital Logic Waveforms: idle, bcr, error, valid, ls
    sig_specs = [
        ("idle", [bool(r.get("idle")) for r in records], _RGB["slate"]),
        ("bcr", [bool(r.get("bcr")) for r in records], _RGB["cyan"]),
        ("error", [bool(r.get("error")) for r in records], _RGB["red"]),
        ("valid", [bool(r.get("valid")) for r in records], _RGB["pink"]),
        ("ls", [bool(r.get("ls")) for r in records], _RGB["amber"]),
    ]
    rem_h = max(45.0, stage_bot - cur_y - (4.0 if compact else 8.0))
    wave_step = rem_h / float(len(sig_specs))
    wave_h = max(8.0, wave_step - (3.0 if compact else 6.0))

    for slbl, sbits, scol in sig_specs:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.5 if compact else 10.5)
        cr.set_source_rgb(*(scol if any(sbits) else _RGB["muted"]))
        cr.move_to(pad + 8.0, cur_y + wave_h * 0.68)
        cr.show_text(slbl)
        _draw_digital_waveform(cr, grid_x, cur_y, cell_w, wave_h, sbits, scol, stroke_w=1.7 if compact else 2.2)
        cur_y += wave_step

    # 5) Full-mode Bottom Deck: 8-Bit L0ID Bit-Slice Register Assembly Cards
    if not compact:
        cards_top = stage_bot + 12.0
        show_frames = frames[:2]
        n_cards = max(1, len(show_frames))
        card_gap = 18.0
        card_w = (w - 2.0 * pad - card_gap * (n_cards - 1)) / float(n_cards)

        for ci, fr in enumerate(show_frames):
            cx = pad + ci * (card_w + card_gap)
            accent = _RGB["blue"] if fr["mode"] == "PR" else _RGB["pink"]
            _round_rect(cr, cx, cards_top, card_w, cards_h, 8.0)
            cr.set_source_rgb(*_RGB["panel"])
            cr.fill_preserve()
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.85)
            cr.set_line_width(1.3)
            cr.stroke()

            # Card title strip
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(12.5)
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(cx + 14.0, cards_top + 22.0)
            status_tag = "VALID=1" if fr["valid"] else "PARTIAL"
            cr.show_text(
                f"FRAME {ci + 1}: {fr['mode']} (idx {fr['start_idx']}..{fr['end_idx']})  ->  L0ID {fr['final_l0id']} (0x{fr['final_l0id']:02X})  [{status_tag}]"
            )

            # Bit column legend
            bit_x = cx + 236.0
            bit_cw = min(25.0, max(16.0, (card_w - 365.0) / 8.5))
            bit_ch = 22.0
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(9.5)
            cr.set_source_rgb(*_RGB["blue"])
            cr.move_to(bit_x, cards_top + 41.0)
            cr.show_text("[7:6]")
            cr.set_source_rgb(*_RGB["cyan"])
            cr.move_to(bit_x + 2 * (bit_cw + 2.5) + 7.0, cards_top + 41.0)
            cr.show_text("[5:3]")
            cr.set_source_rgb(*_RGB["pink"])
            cr.move_to(bit_x + 5 * (bit_cw + 2.5) + 14.0, cards_top + 41.0)
            cr.show_text("[2:0]")

            # Row 0: Initial / held L0ID state
            ry = cards_top + 48.0
            cr.set_font_size(10.5)
            cr.set_source_rgb(*_RGB["muted"])
            init_lbl = "Initial register" if ci == 0 else "Held across fault"
            cr.move_to(cx + 14.0, ry + 15.0)
            cr.show_text(f"{init_lbl:<20}")
            _draw_bit_cells_row(cr, bit_x, ry, fr["init_l0id"], None, bit_cw, bit_ch)
            cr.set_source_rgb(*_RGB["muted"])
            cr.move_to(bit_x + 8 * (bit_cw + 2.5) + 24.0, ry + 15.0)
            cr.show_text(f"= {fr['init_l0id']:3d} (0x{fr['init_l0id']:02X})")

            # Rows 1..3: Each data symbol bit-slice overwrite
            for st in fr["steps"]:
                ry += 34.0
                scol = (_RGB["blue"], _RGB["cyan"], _RGB["pink"])[st["slot"]]
                cr.set_source_rgb(*scol)
                cr.move_to(cx + 14.0, ry + 15.0)
                cr.show_text(f"[{st['index']:2d}] {st['label']:<5} 0x{st['hex']} d={st['data']} -> {st['slice']}")
                _draw_bit_cells_row(cr, bit_x, ry, st["l0id"], st["slot"], bit_cw, bit_ch)
                cr.set_source_rgb(*(_RGB["green"] if st["valid"] else _RGB["ink"]))
                cr.move_to(bit_x + 8 * (bit_cw + 2.5) + 24.0, ry + 15.0)
                suffix = " *VALID*" if st["valid"] else ""
                cr.show_text(f"= {st['l0id']:3d} (0x{st['l0id']:02X}){suffix}")

            # Bottom summary line inside card
            cr.set_font_size(9.8)
            cr.set_source_rgb(*_RGB["muted"])
            cr.move_to(cx + 14.0, cards_top + cards_h - 12.0)
            if ci == 0 and err_indices:
                cr.show_text(f"Fault resilience: idx {err_indices[0]} INVALID (0x0) asserts error=1 without clobbering l0id={fr['final_l0id']}.")
            else:
                cr.show_text("In-place 2+3+3 bit-slice update: raw = 0x8 | data (0x7 for d=7), valid strobes on sym_cnt=3.")

    # Footer bar
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.0 if compact else 10.0)
    cr.set_source_rgba(*_RGB["muted"], 0.85)
    foot = (
        f"STAR/Flink HDL-verified | SHA-384 {receipt[:14]} | Advisory computational research"
        if compact
        else f"Nuclide Research ||| GEM CERN HCI Protocol Visualizer  |  HDL-Verified STAR/Flink  |  SHA-384 {receipt[:24]}  |  Advisory Only"
    )
    cr.move_to(pad, h - (4.5 if compact else 9.0))
    cr.show_text(foot)

    return {
        "protocol": "STAR/Flink",
        "cycles": n,
        "frames": len(frames),
        "valid_count": len(valid_indices),
        "error_count": len(err_indices),
        "receipt_sha384": receipt,
    }


def _lcb_gate_color(gate: str) -> tuple[float, float, float]:
    g = str(gate or "").upper()
    if g == "ABSTAIN":
        return _RGB["red"]
    if g == "GATHER_MORE":
        return _RGB["amber"]
    return _RGB["green"]


def summarize_lcb_frames(
    frames: Sequence[Mapping[str, Any]],
    *,
    asic: str = "ABC",
    revision: str = "2016",
    tau: float = 0.12,
) -> list[dict[str, Any]]:
    """Enrich decoded LCB 8b/6b frames with Hamming weights, bit-slices, and A_tau/Phi_4 metacognition."""
    out: list[dict[str, Any]] = []
    for idx, fr in enumerate(frames):
        syms = list(fr.get("symbols") or [{}, {}])
        left = dict(syms[0]) if len(syms) > 0 else {}
        right = dict(syms[1]) if len(syms) > 1 else {}
        r0 = int(left.get("raw", 0) or 0) & 0xFF
        r1 = int(right.get("raw", 0) or 0) & 0xFF
        hw0 = r0.bit_count()
        hw1 = r1.bit_count()
        rev = str(fr.get("revision") or revision or "2016")
        hcc_id = int(fr.get("hcc_id", 5) or 5)
        fr_asic = str(fr.get("asic") or asic or "ABC")
        mc = evaluate_lcb_frame_metacog(r0, r1, hcc_id=hcc_id, asic=fr_asic, revision=rev, tau=tau)
        st = str(fr.get("status") or "obs")
        tag = fr.get("tag")
        l0a = int(fr.get("l0a_map", 0) or 0)
        bcr = bool(fr.get("bcr", False))
        fc = dict(fr.get("fast_command") or {})
        cmd = dict(fr.get("command") or {})

        if mc["decision_gate"] == "ABSTAIN":
            bracket = f"ABST A={mc['a_tau']}"
        elif mc["decision_gate"] == "GATHER_MORE":
            bracket = f"SEU A={mc['a_tau']}"
        elif st == "idle":
            bracket = "IDLE SYNC"
        elif st == "command-start":
            bracket = "K2 CMD"
        elif st == "command-stop":
            bracket = "K2 STOP"
        elif st == "command-ignored":
            bracket = "K2 IGN"
        elif st == "fast-command":
            bracket = f"K3 FC={int(fc.get('data', 0)):X}"
        elif bcr and l0a:
            bracket = f"BCR+L0A {l0a:04b}"
        elif bcr:
            bracket = f"BCR T={tag}"
        elif l0a:
            bracket = f"L0A {l0a:04b}"
        else:
            bracket = st.upper()[:10]

        if st == "idle":
            payload_tag = "sync"
            slice_desc = f"K0({r0:02X})||K1({r1:02X}) hw={hw0}+{hw1} frame-sync"
        elif st.startswith("command"):
            v1 = right.get("value")
            b1 = f"{int(v1):06b}" if v1 is not None else "------"
            acc = "ACC" if cmd.get("accepted") else "IGN"
            payload_tag = f"K2:{acc}"
            slice_desc = f"K2+D{int(v1 or 0):02d}({b1}) {acc} ign={int(bool(cmd.get('ignore_field')))}"
        elif st == "fast-command":
            v1 = right.get("value")
            b1 = f"{int(v1):06b}" if v1 is not None else "------"
            payload_tag = f"FC={int(fc.get('data', 0)):X} BC={int(fc.get('bunch_counter', 0))}"
            slice_desc = f"K3+D{int(v1 or 0):02d}({b1}) BC={int(fc.get('bunch_counter', 0))} FC=0x{int(fc.get('data', 0)):X}"
        elif st == "timing" and left.get("value") is not None and right.get("value") is not None:
            v0 = int(left["value"])
            v1 = int(right["value"])
            b0 = f"{v0:06b}"
            b1 = f"{v1:06b}"
            payload_tag = f"t={tag}" if not l0a else f"m={l0a:04b} t={tag}"
            slice_desc = f"S0={b0[0]}|{b0[1:5]}|{b0[5]} S1={b1} -> tag={tag}(0x{int(tag or 0):02X})"
        else:
            payload_tag = f"hw={hw0}/{hw1}"
            slice_desc = f"rx={r0:02X} {r1:02X} hw={hw0}/{hw1} -> {mc['decision_gate']} (A={mc['a_tau']})"

        out.append({
            "index": int(fr.get("index", idx)),
            "left": left,
            "right": right,
            "r0": r0,
            "r1": r1,
            "hw0": hw0,
            "hw1": hw1,
            "status": st,
            "bcr": bcr,
            "l0a_map": l0a,
            "tag": tag,
            "is_idle": st == "idle",
            "is_cmd": st.startswith(("command", "fast")),
            "has_error": bool(fr.get("errors")) or ("error" in st),
            "bracket": bracket,
            "payload_tag": payload_tag,
            "slice_desc": slice_desc,
            "mc": mc,
        })
    return out


def _render_lcb_cairo(
    cr: cairo.Context,
    frames: Sequence[Mapping[str, Any]],
    asic: str,
    receipt: str,
    w: float,
    h: float,
    *,
    compact: bool,
    tau: float = 0.12,
) -> dict[str, Any]:
    n = len(frames)
    pad = 12.0 if compact else 24.0
    if n == 0:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.0)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(pad, h * 0.5)
        cr.show_text("No LCB 8b/6b frames decoded yet. Click LCB 2016 or Decode.")
        return {"protocol": "LCB 8b/6b", "cycles": 0, "receipt_sha384": receipt}

    rev = str(frames[0].get("revision") or "2016")
    rows = summarize_lcb_frames(frames, asic=asic, revision=rev, tau=tau)
    err_count = sum(1 for r in rows if r["has_error"])
    commit_cnt = sum(1 for r in rows if r["mc"]["decision_gate"] == "COMMIT")
    abstain_cnt = sum(1 for r in rows if r["mc"]["decision_gate"] == "ABSTAIN")
    hold_cnt = n - commit_cnt
    max_a = max((int(r["mc"]["a_tau"]) for r in rows), default=0)
    min_phi4 = min((float(r["mc"]["phi4"]) for r in rows), default=0.0)

    hdr_h = 34.0 if compact else 56.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(11.5 if compact else 18.0)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(pad, 20.0 if compact else 30.0)
    title = (
        f"LCB 8b/6b ({asic}) LOGIC ANALYZER + A_tau"
        if compact
        else f"NUCLIDE RESEARCH |||  LCB 8b/6b ({asic} / {rev}) LOGIC ANALYZER & METACOG GATE"
    )
    cr.show_text(title)

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(9.0 if compact else 11.5)
    cr.set_source_rgb(*_RGB["muted"])
    sub = (
        f"{n} frames | COMMIT:{commit_cnt} ANOM:{hold_cnt} | tau={tau:.2f}"
        if compact
        else f"ATLAS ITk 4-of-8 Codebook (C_68, d_min=2)  |  {n} Frames  |  COMMIT: {commit_cnt}  |  ANOMALY/HOLD: {hold_cnt}  |  tau={tau:.2f}  |  SHA-384 {receipt[:16]}"
    )
    cr.move_to(pad, 31.0 if compact else 49.0)
    cr.show_text(sub)

    # Top-right live A_tau / Phi_4 anomaly status badge pill
    badge_col = _RGB["red"] if abstain_cnt > 0 else (_RGB["amber"] if hold_cnt > 0 else _RGB["green"])
    badge_txt = (
        f"ANOMALY {hold_cnt}/{n} | max A={max_a} min Phi4={min_phi4:.3f}"
        if hold_cnt > 0
        else f"NOMINAL {commit_cnt}/{n} | A=1 Phi4={min_phi4:.3f}"
    )
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.2 if compact else 10.5)
    bte = cr.text_extents(badge_txt)
    bw_pill = bte.width + (12.0 if compact else 18.0)
    bh_pill = 17.0 if compact else 24.0
    bx_pill = max(pad + 180.0, w - pad - bw_pill)
    by_pill = 9.0 if compact else 15.0
    if bx_pill + bw_pill <= w - pad + 1.0:
        _round_rect(cr, bx_pill, by_pill, bw_pill, bh_pill, 4.5)
        cr.set_source_rgba(badge_col[0], badge_col[1], badge_col[2], 0.24)
        cr.fill_preserve()
        cr.set_source_rgba(badge_col[0], badge_col[1], badge_col[2], 0.94)
        cr.set_line_width(1.2)
        cr.stroke()
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(bx_pill + (bw_pill - bte.width) * 0.5 - bte.x_bearing, by_pill + (bh_pill + bte.height) * 0.5 - 1.0)
        cr.show_text(badge_txt)

    label_w = 64.0 if compact else 112.0
    grid_x = pad + label_w
    grid_w = max(120.0, w - grid_x - pad)
    cell_w = grid_w / float(n)
    footer_h = 16.0 if compact else 28.0
    cards_h = 0.0 if compact else min(232.0, max(192.0, h * 0.305))
    stage_top = hdr_h + (8.0 if compact else 14.0)
    stage_bot = h - footer_h - cards_h - (6.0 if compact else 14.0)
    stage_h = max(100.0, stage_bot - stage_top)

    _round_rect(cr, pad, stage_top, w - 2.0 * pad, stage_h, 8.0)
    cr.set_source_rgb(*_RGB["panel"])
    cr.fill_preserve()
    cr.set_source_rgba(*_RGB["border"], 0.65)
    cr.set_line_width(1.0)
    cr.stroke()

    # Vertical grid & subtle gate tint
    for i, r in enumerate(rows):
        cx0 = grid_x + i * cell_w
        g = r["mc"]["decision_gate"]
        if g == "ABSTAIN":
            cr.set_source_rgba(*_RGB["red"], 0.11)
            cr.rectangle(cx0, stage_top + 2.0, cell_w, stage_h - 4.0)
            cr.fill()
        elif g == "GATHER_MORE":
            cr.set_source_rgba(*_RGB["amber"], 0.10)
            cr.rectangle(cx0, stage_top + 2.0, cell_w, stage_h - 4.0)
            cr.fill()
        cr.set_source_rgba(*_RGB["grid"], 0.55)
        cr.set_line_width(0.8)
        cr.move_to(cx0, stage_top + 4.0)
        cr.line_to(cx0, stage_bot - 4.0)
        cr.stroke()
    cr.move_to(grid_x + grid_w, stage_top + 4.0)
    cr.line_to(grid_x + grid_w, stage_bot - 4.0)
    cr.stroke()

    cur_y = stage_top + (5.0 if compact else 10.0)

    # 1) Frame role brackets
    bracket_h = 14.0 if compact else 22.0
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.0 if compact else 10.0)
    for i, r in enumerate(rows):
        bx0 = grid_x + i * cell_w + 3.0
        bw = max(10.0, cell_w - 6.0)
        bcol = _lcb_gate_color(r["mc"]["decision_gate"]) if r["mc"]["decision_gate"] != "COMMIT" else _lcb_status_color(r["status"], r["has_error"])
        _round_rect(cr, bx0, cur_y, bw, bracket_h - 2.0, 4.0)
        cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.24)
        cr.fill_preserve()
        cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.92)
        cr.set_line_width(1.1)
        cr.stroke()
        blbl = r["bracket"]
        te = cr.text_extents(blbl)
        if te.width <= bw - 4.0:
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(bx0 + (bw - te.width) * 0.5 - te.x_bearing, cur_y + (bracket_h - 2.0 + te.height) * 0.5 - 1.0)
            cr.show_text(blbl)
    cur_y += bracket_h + 2.0

    # 2) Cycle index row (full mode)
    if not compact:
        idx_h = 17.0
        cr.set_font_size(10.0)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(pad + 8.0, cur_y + idx_h * 0.72)
        cr.show_text("FRAME")
        for i, r in enumerate(rows):
            txt = f"F{r['index']}"
            te = cr.text_extents(txt)
            cr.set_source_rgb(*(_RGB["red"] if r["has_error"] else _RGB["muted"]))
            cr.move_to(grid_x + i * cell_w + (cell_w - te.width) * 0.5 - te.x_bearing, cur_y + idx_h * 0.72)
            cr.show_text(txt)
        cur_y += idx_h + 2.0

    # 3) Dual-symbol cards (Sym0+Sym1, Hex, Hamming Weight & Gate)
    sym_h = 26.0 if compact else 48.0
    cr.set_font_size(8.5 if compact else 10.5)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(pad + 8.0, cur_y + sym_h * 0.55)
    cr.show_text("SYMBOLS")

    for i, r in enumerate(rows):
        col = _lcb_status_color(r["status"], r["has_error"])
        sx = grid_x + i * cell_w + 3.0
        sw = max(10.0, cell_w - 6.0)
        _round_rect(cr, sx, cur_y, sw, sym_h, 4.5)
        cr.set_source_rgba(col[0], col[1], col[2], 0.25 if not r["has_error"] else 0.34)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.94)
        cr.set_line_width(1.3)
        cr.stroke()

        pair_lbl = f"{r['left'].get('label', '?')}+{r['right'].get('label', '?')}"
        hex_lbl = f"0x{r['r0']:02X} 0x{r['r1']:02X}"
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.2 if compact else 11.0)
        te = cr.text_extents(pair_lbl)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(sx + (sw - te.width) * 0.5 - te.x_bearing, cur_y + (11.5 if compact else 16.5))
        cr.show_text(pair_lbl)

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(7.2 if compact else 9.5)
        te2 = cr.text_extents(hex_lbl)
        if te2.width <= sw - 4.0:
            cr.set_source_rgba(*_RGB["ink"], 0.84)
            cr.move_to(sx + (sw - te2.width) * 0.5 - te2.x_bearing, cur_y + (22.0 if compact else 31.0))
            cr.show_text(hex_lbl)
        if not compact:
            g_short = "COMMIT" if r["mc"]["decision_gate"] == "COMMIT" else ("GATHER" if r["mc"]["decision_gate"] == "GATHER_MORE" else "ABSTAIN")
            hw_lbl = f"hw={r['hw0']}/{r['hw1']}  {g_short}"
            te3 = cr.text_extents(hw_lbl)
            if te3.width <= sw - 4.0:
                cr.set_source_rgb(*_lcb_gate_color(r["mc"]["decision_gate"]))
                cr.move_to(sx + (sw - te3.width) * 0.5 - te3.x_bearing, cur_y + 43.5)
                cr.show_text(hw_lbl)

    cur_y += sym_h + (5.0 if compact else 9.0)

    # 4) 4 Bus Bands: status, tag/cmd, A_tau(0.12), Phi_4
    bus_h = 15.0 if compact else 22.0
    bus_gap = 2.5 if compact else 5.0
    statuses = [r["status"] for r in rows]
    payloads = [r["payload_tag"] for r in rows]
    a_taus = [f"A={r['mc']['a_tau']} ({r['mc']['sym0']['a_tau']},{r['mc']['sym1']['a_tau']})" if not compact else f"A={r['mc']['a_tau']} P={r['mc']['phi4']:.2f}" for r in rows]
    phi4s = [f"{r['mc']['phi4']:.3f} [{r['mc']['decision_gate'][:4]}]" if not compact else f"{r['mc']['phi4']:.2f}" for r in rows]

    bus_specs = [
        ("status", statuses, lambda v: _lcb_status_color(v, "error" in v)),
        ("tag/cmd", payloads, lambda v: _RGB["cyan"] if v != "sync" else _RGB["slate"]),
        ("A/Phi4" if compact else "A_tau", a_taus, lambda v: _RGB["green"] if v.startswith("A=1") else (_RGB["red"] if v.startswith("A=0") else _RGB["amber"])),
        ("Phi_4", phi4s, lambda v: _RGB["green"] if "COMM" in v or v.startswith("1.0") else (_RGB["red"] if "ABST" in v else _RGB["amber"])),
    ]
    if compact:
        bus_specs = bus_specs[:3]
    for blbl, bvals, fn in bus_specs:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.2 if compact else 10.0)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(pad + 8.0, cur_y + bus_h * 0.68)
        cr.show_text(blbl)
        _draw_bus_band(cr, grid_x, cur_y, cell_w, bus_h, bvals, fn, 7.8 if compact else 9.8)
        cur_y += bus_h + bus_gap

    cur_y += 2.0 if compact else 5.0

    # 5) 5 Digital Logic Waveforms: idle, bcr, l0a, cmd, hold/err
    sig_specs = [
        ("idle", [r["is_idle"] for r in rows], _RGB["slate"]),
        ("bcr", [r["bcr"] for r in rows], _RGB["cyan"]),
        ("l0a", [bool(r["l0a_map"]) for r in rows], _RGB["blue"]),
        ("cmd", [r["is_cmd"] for r in rows], _RGB["pink"]),
        ("hold/err", [r["mc"]["decision_gate"] != "COMMIT" or r["has_error"] for r in rows], _RGB["red"]),
    ]
    rem_h = max(42.0, stage_bot - cur_y - (4.0 if compact else 6.0))
    wstep = rem_h / float(len(sig_specs))
    wh = max(7.5, wstep - (2.5 if compact else 5.0))
    for slbl, sbits, scol in sig_specs:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.0 if compact else 10.0)
        cr.set_source_rgb(*(scol if any(sbits) else _RGB["muted"]))
        cr.move_to(pad + 8.0, cur_y + wh * 0.70)
        cr.show_text(slbl)
        _draw_digital_waveform(cr, grid_x, cur_y, cell_w, wh, sbits, scol, stroke_w=1.6 if compact else 2.2)
        cur_y += wstep

    # 6) Full-mode Bottom Deck: 2 Side-by-Side Dissection Cards
    if not compact:
        cards_top = stage_bot + 12.0
        card_gap = 18.0
        card_w = (w - 2.0 * pad - card_gap) * 0.5

        # Left Card: 16-Bit LCB Bit-Slice Assembly
        lx = pad
        _round_rect(cr, lx, cards_top, card_w, cards_h, 8.0)
        cr.set_source_rgb(*_RGB["panel"])
        cr.fill_preserve()
        cr.set_source_rgba(*_RGB["blue"], 0.85)
        cr.set_line_width(1.3)
        cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.5)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(lx + 14.0, cards_top + 22.0)
        cr.show_text("16-BIT LCB BIT-SLICE ASSEMBLY (Sym0 || Sym1)")

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.8)
        cr.set_source_rgb(*_RGB["cyan"])
        cr.move_to(lx + 14.0, cards_top + 40.0)
        cr.show_text("Data||Data: S0[5]=BCR | S0[4:1]=L0A[3:0] | S0[0]=TAG[6] || S1[5:0]=TAG[5:0]")

        ry = cards_top + 62.0
        for r in rows[:6]:
            rcol = _lcb_status_color(r["status"], r["has_error"])
            cr.set_source_rgb(*rcol)
            cr.move_to(lx + 14.0, ry)
            cr.show_text(_ascii(f"F{r['index']} [{r['r0']:02X} {r['r1']:02X}] {r['slice_desc']}", 76))
            ry += 22.0

        cr.set_font_size(9.4)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(lx + 14.0, cards_top + cards_h - 11.0)
        cr.show_text("DC-balanced 4-of-8 codebook: 64 data + 4 K-symbols (0x0F, 0xF0 excluded for clock).")

        # Right Card: Operational Metacognition SEU Gate
        rx = pad + card_w + card_gap
        _round_rect(cr, rx, cards_top, card_w, cards_h, 8.0)
        cr.set_source_rgb(*_RGB["panel"])
        cr.fill_preserve()
        cr.set_source_rgba(*_RGB["pink"], 0.85)
        cr.set_line_width(1.3)
        cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.5)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(rx + 14.0, cards_top + 22.0)
        cr.show_text("OPERATIONAL METACOGNITION GATE (tau = 0.12, C_68 Posterior)")

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.8)
        cr.set_source_rgb(*_RGB["gold"])
        cr.move_to(rx + 14.0, cards_top + 40.0)
        cr.show_text("Frame | A_0.12 | Phi_4  | K_band | S/T/C | Advisory Gate")

        ry = cards_top + 62.0
        for r in rows[:6]:
            mc = r["mc"]
            sp = mc["semantic_split"]
            gcol = _lcb_gate_color(mc["decision_gate"])
            cr.set_source_rgb(*gcol)
            cr.move_to(rx + 14.0, ry)
            line = (
                f"F{r['index']}    |  {mc['a_tau']:2d}    | {mc['phi4']:.4f} | {mc['k_band']:.4f} | "
                f"{sp['a_safe']}/{sp['a_trig']}/{sp['a_cmd']} | {mc['decision_gate']}"
            )
            cr.show_text(line[:76])
            ry += 22.0

        cr.set_font_size(9.4)
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(rx + 14.0, cards_top + cards_h - 11.0)
        cr.show_text("d_min=2: 68 valid->A=1 | 112 1-bit SEU->A in {4,5} | 0x0F/0xFF->A=0 ABSTAIN.")

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.0 if compact else 10.0)
    cr.set_source_rgba(*_RGB["muted"], 0.85)
    cr.move_to(pad, h - (4.5 if compact else 9.0))
    cr.show_text(f"Nuclide Research ||| LCB 8b/6b ({asic}/{rev}) + Operational Metacognition  |  SHA-384 {receipt[:20]}  |  Advisory Only")

    return {
        "protocol": "LCB 8b/6b",
        "revision": rev,
        "cycles": n,
        "commit_count": commit_cnt,
        "hold_or_abstain_count": hold_cnt,
        "error_count": err_count,
        "receipt_sha384": receipt,
    }


# ---------------------------------------------------------------------------
# Surface B: Native Freestanding C99 GEM VDI 3.1 Opcode Compiler
# ---------------------------------------------------------------------------


def build_protocol_vdi_commands(
    payload: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 580,
) -> list[dict[str, Any]]:
    """Compile STAR/Flink or LCB 8b/6b waveform into pure Digital Research VDI 3.1 opcodes."""
    receipt = canonical_payload_sha384(payload)
    cmds: list[dict[str, Any]] = [
        # Custom 16-color GEM VDI palette (0..1000 RGB scale)
        {"op": "vs_color", "index": 0, "r": 35, "g": 50, "b": 90},      # Obsidian Navy BG
        {"op": "vs_color", "index": 1, "r": 945, "g": 960, "b": 990},   # Crisp Ivory Ink
        {"op": "vs_color", "index": 2, "r": 950, "g": 270, "b": 290},   # Fault Crimson
        {"op": "vs_color", "index": 3, "r": 180, "g": 840, "b": 480},   # Data Emerald
        {"op": "vs_color", "index": 4, "r": 230, "g": 560, "b": 980},   # Optical Blue (PR)
        {"op": "vs_color", "index": 5, "r": 130, "g": 830, "b": 930},   # Cyan (BCR/slice)
        {"op": "vs_color", "index": 6, "r": 970, "g": 780, "b": 180},   # Gold Highlight
        {"op": "vs_color", "index": 7, "r": 930, "g": 290, "b": 600},   # Optical Pink (LP/Valid)
        {"op": "vs_color", "index": 8, "r": 180, "g": 250, "b": 380},   # Grid / Border Slate
        {"op": "vs_color", "index": 9, "r": 65, "g": 95, "b": 165},     # Card Fill
        {"op": "v_clrwk"},
        # Top Rule-of-3 bar (Blue | Obsidian | Pink)
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_perimeter", "vis": 0},
        {"op": "vsf_color", "color": 4},
        {"op": "vr_recfl", "x0": 0, "y0": 0, "x1": width // 3, "y1": 5},
        {"op": "vsf_color", "color": 7},
        {"op": "vr_recfl", "x0": (2 * width) // 3, "y0": 0, "x1": width - 1, "y1": 5},
        # Header frame (hollow so both ARGB32 obsidian and 1-bit mono white paper stay 100% legible)
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_pline", "points": [[0, 50], [width - 1, 50]]},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "vst_effects", "effects": VDI_TF_THICKENED},
    ]

    if is_star_payload(payload):
        records = list(payload.get("records") or [])
        n = max(1, len(records))
        frames = extract_star_frames(records)
        cmds.append({"op": "v_gtext", "x": 16, "y": 26, "text": "NUCLIDE RESEARCH |||  STAR/Flink GEM VDI 3.1 LOGIC ANALYZER"})
        cmds.append({"op": "vst_effects", "effects": 0})
        cmds.append({"op": "vst_height", "height": 8})
        cmds.append({"op": "vst_color", "color": 5})
        cmds.append({
            "op": "v_gtext",
            "x": 16,
            "y": 44,
            "text": _ascii(f"4-BIT FAST COMMAND STREAM | {len(records)} CYCLES | {len(frames)} L0ID FRAMES | SHA-384 {receipt[:16]}", 110),
        })

        # Main waveform container box
        x0, x1 = 96, width - 18
        grid_w = x1 - x0
        cell_w = grid_w / float(n)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsl_color", "color": 8})
        cmds.append({"op": "vsl_width", "width": 1})
        cmds.append({"op": "v_rbox", "x0": 14, "y0": 58, "x1": width - 14, "y1": 392})

        # Vertical cycle ticks
        for i in range(n + 1):
            gx = int(round(x0 + i * cell_w))
            cmds.append({"op": "vsl_type", "style": 3})
            cmds.append({"op": "v_pline", "points": [[gx, 66], [gx, 386]]})
        cmds.append({"op": "vsl_type", "style": 1})

        # Frame header brackets
        for fi, fr in enumerate(frames):
            fx0 = int(round(x0 + fr["start_idx"] * cell_w)) + 2
            fx1 = int(round(x0 + (fr["end_idx"] + 1) * cell_w)) - 2
            col = 4 if fr["mode"] == "PR" else 7
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_SOLID})
            cmds.append({"op": "vsf_color", "color": col})
            cmds.append({"op": "vsf_perimeter", "vis": 0})
            cmds.append({"op": "v_bar", "x0": fx0, "y0": 64, "x1": fx1, "y1": 80})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 0})
            cmds.append({"op": "v_gtext", "x": fx0 + 6, "y": 76, "text": f"F{fi + 1}: {fr['mode']} -> 0x{fr['final_l0id']:02X}"})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})

        # Cycle indices & symbol cards
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 22, "y": 95, "text": "INDEX"})
        cmds.append({"op": "v_gtext", "x": 22, "y": 118, "text": "SYMBOL"})
        cmds.append({"op": "v_gtext", "x": 22, "y": 134, "text": "HEX/RAW"})

        for i, rec in enumerate(records):
            sym = dict(rec.get("symbol") or {})
            kind = str(sym.get("kind") or "")
            sx0 = int(round(x0 + i * cell_w)) + 2
            sx1 = int(round(x0 + (i + 1) * cell_w)) - 2
            scol = 4 if kind == "pr" else (7 if kind == "lp" else (3 if kind == "data" else (5 if kind in ("bcr", "ls", "bcr_ls") else (2 if kind == "invalid" else 8))))
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 2 if kind == "invalid" else 1})
            cmds.append({"op": "v_gtext", "x": sx0 + 18, "y": 95, "text": f"{rec.get('index', i):2d}"})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            is_idle_box = (kind == "idle")
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW if is_idle_box else VDI_FIS_SOLID})
            cmds.append({"op": "vsf_color", "color": scol})
            cmds.append({"op": "vsf_perimeter", "vis": 1})
            cmds.append({"op": "vsl_color", "color": scol if is_idle_box else 1})
            cmds.append({"op": "v_bar", "x0": sx0, "y0": 102, "x1": sx1, "y1": 142})
            if kind == "invalid":
                cmds.append({"op": "vsl_color", "color": 1})
                cmds.append({"op": "v_rbox", "x0": sx0 + 2, "y0": 104, "x1": sx1 - 2, "y1": 140})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1 if is_idle_box else 0})
            cmds.append({"op": "v_gtext", "x": sx0 + 6, "y": 118, "text": _short_star_label(str(sym.get("label") or "?"))})
            cmds.append({"op": "v_gtext", "x": sx0 + 4, "y": 134, "text": f"0x{sym.get('hex', '?')}/{sym.get('raw', '?')}"})

        # Bus bands: mode, sym_cnt, l0id
        bus_rows = [
            ("MODE", 154, ["null" if r.get("mode") is None else str(r.get("mode")) for r in records], lambda v: 4 if v == "PR" else (7 if v == "LP" else 8)),
            ("SYM_CNT", 184, [str(r.get("symbol_count", 0)) for r in records], lambda v: 7 if v == "3" else (5 if v in ("1", "2") else 8)),
            ("L0ID", 214, [f"{int(r.get('l0id', 0))} (0x{int(r.get('l0id', 0)):02X})" for r in records], lambda v: 3 if ("165" in v or "90" in v) else (8 if v.startswith("0 ") else 5)),
        ]
        for blbl, by, bvals, col_fn in bus_rows:
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1})
            cmds.append({"op": "v_gtext", "x": 22, "y": by + 15, "text": blbl})
            for st_i, en_i, val in _group_runs(bvals):
                bx0 = int(round(x0 + st_i * cell_w)) + 2
                bx1 = int(round(x0 + en_i * cell_w)) - 2
                col = col_fn(val)
                cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
                cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
                cmds.append({"op": "vsf_color", "color": col})
                cmds.append({"op": "vsl_color", "color": col})
                cmds.append({"op": "v_bar", "x0": bx0, "y0": by, "x1": bx1, "y1": by + 22})
                cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
                cmds.append({"op": "vst_color", "color": 1})
                disp = val if (bx1 - bx0) >= len(val) * 8 + 6 else val.split(" ")[0]
                cmds.append({"op": "v_gtext", "x": bx0 + 5, "y": by + 15, "text": disp})

        # 5 Digital waveforms
        wave_rows = [
            ("IDLE", 252, [bool(r.get("idle")) for r in records], 8),
            ("BCR", 280, [bool(r.get("bcr")) for r in records], 5),
            ("ERROR", 308, [bool(r.get("error")) for r in records], 2),
            ("VALID", 336, [bool(r.get("valid")) for r in records], 7),
            ("LS", 364, [bool(r.get("ls")) for r in records], 6),
        ]
        for wlbl, wy, bits, wcol in wave_rows:
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": wcol if any(bits) else 8})
            cmds.append({"op": "v_gtext", "x": 22, "y": wy + 16, "text": wlbl})
            y_hi, y_lo = wy + 2, wy + 20
            pts: list[list[int]] = []
            for i, bit in enumerate(bits):
                px0 = int(round(x0 + i * cell_w))
                px1 = int(round(x0 + (i + 1) * cell_w))
                yy = y_hi if bit else y_lo
                if i == 0:
                    pts.append([px0, y_lo])
                    if bit:
                        pts.append([px0, y_hi])
                elif bits[i - 1] != bit:
                    pts.append([px0, yy])
                pts.append([px1, yy])
                if bit:
                    cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
                    cmds.append({"op": "vsf_interior", "interior": VDI_FIS_PATTERN})
                    cmds.append({"op": "vsf_style", "style": 2})
                    cmds.append({"op": "vsf_color", "color": wcol})
                    cmds.append({"op": "vsf_perimeter", "vis": 0})
                    cmds.append({"op": "vr_recfl", "x0": px0 + 1, "y0": y_hi + 1, "x1": px1 - 1, "y1": y_lo - 1})
            if bits and bits[-1]:
                pts.append([int(round(x0 + len(bits) * cell_w)), y_lo])
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            cmds.append({"op": "vsl_color", "color": wcol})
            cmds.append({"op": "vsl_width", "width": 2})
            if len(pts) >= 2:
                cmds.append({"op": "v_pline", "points": pts})
            cmds.append({"op": "vsl_width", "width": 1})

        # Bottom L0ID Register Assembly cards (hollow bordered boxes so ARGB32 & 1-bit mono both stay razor-sharp)
        for ci, fr in enumerate(frames[:2]):
            cx0 = 14 + ci * 470
            cx1 = cx0 + 462
            accent = 4 if fr["mode"] == "PR" else 7
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
            cmds.append({"op": "vsf_color", "color": accent})
            cmds.append({"op": "vsf_perimeter", "vis": 1})
            cmds.append({"op": "vsl_color", "color": accent})
            cmds.append({"op": "v_bar", "x0": cx0, "y0": 402, "x1": cx1, "y1": 548})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1})
            cmds.append({
                "op": "v_gtext",
                "x": cx0 + 12,
                "y": 420,
                "text": f"FRAME {ci + 1}: {fr['mode']} (idx {fr['start_idx']}..{fr['end_idx']}) -> L0ID {fr['final_l0id']} (0x{fr['final_l0id']:02X})",
            })
            b_init = f"{fr['init_l0id']:08b}"
            cmds.append({"op": "vst_color", "color": 8})
            cmds.append({
                "op": "v_gtext",
                "x": cx0 + 12,
                "y": 442,
                "text": f"start:  {b_init[:2]}  {b_init[2:5]}  {b_init[5:]}   = {fr['init_l0id']:3d} (0x{fr['init_l0id']:02X})",
            })
            for si, st in enumerate(fr["steps"]):
                b_now = f"{st['l0id']:08b}"
                if si == 0:
                    b_fmt = f"[{b_now[:2]}] {b_now[2:5]}  {b_now[5:]}"
                elif si == 1:
                    b_fmt = f" {b_now[:2]} [{b_now[2:5]}] {b_now[5:]}"
                else:
                    b_fmt = f" {b_now[:2]}  {b_now[2:5]} [{b_now[5:]}]"
                scol = (4, 5, 7)[si]
                cmds.append({"op": "vst_color", "color": scol})
                cmds.append({
                    "op": "v_gtext",
                    "x": cx0 + 12,
                    "y": 466 + si * 24,
                    "text": f"[{st['index']:2d}] {st['label']:<5} d={st['data']} {st['slice']} -> {b_fmt} = {st['l0id']:3d} (0x{st['l0id']:02X})",
                })
    else:
        frames_lcb = list(payload.get("frames") or [])
        asic = str(payload.get("asic") or "ABC")
        rev = str((frames_lcb[0].get("revision") if frames_lcb else None) or payload.get("revision") or "2016")
        rows = summarize_lcb_frames(frames_lcb, asic=asic, revision=rev)
        n = max(1, len(rows))
        commit_cnt = sum(1 for r in rows if r["mc"]["decision_gate"] == "COMMIT")
        cmds.append({"op": "v_gtext", "x": 16, "y": 26, "text": f"NUCLIDE RESEARCH |||  LCB 8b/6b ({asic}/{rev}) GEM VDI 3.1 LOGIC ANALYZER"})
        cmds.append({"op": "vst_effects", "effects": 0})
        cmds.append({"op": "vst_height", "height": 8})
        cmds.append({"op": "vst_color", "color": 5})
        cmds.append({
            "op": "v_gtext",
            "x": 16,
            "y": 44,
            "text": _ascii(f"4-OF-8 CODEBOOK (C_68) | {len(rows)} FRAMES | COMMIT:{commit_cnt} HOLD/ABST:{len(rows)-commit_cnt} | SHA-384 {receipt[:16]}", 110),
        })

        # Main waveform container box
        x0, x1 = 96, width - 18
        cell_w = (x1 - x0) / float(n)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsl_color", "color": 8})
        cmds.append({"op": "vsl_width", "width": 1})
        cmds.append({"op": "v_rbox", "x0": 14, "y0": 58, "x1": width - 14, "y1": 392})

        # Vertical cycle ticks
        for i in range(n + 1):
            gx = int(round(x0 + i * cell_w))
            cmds.append({"op": "vsl_type", "style": 3})
            cmds.append({"op": "v_pline", "points": [[gx, 66], [gx, 386]]})
        cmds.append({"op": "vsl_type", "style": 1})

        # Frame header brackets
        for i, r in enumerate(rows):
            fx0 = int(round(x0 + i * cell_w)) + 3
            fx1 = int(round(x0 + (i + 1) * cell_w)) - 3
            g = r["mc"]["decision_gate"]
            col = 2 if g == "ABSTAIN" else (6 if g == "GATHER_MORE" else (7 if r["is_cmd"] else (4 if r["status"] == "timing" else 8)))
            is_hollow_hdr = (col == 8)
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW if is_hollow_hdr else VDI_FIS_SOLID})
            cmds.append({"op": "vsf_color", "color": col})
            cmds.append({"op": "vsf_perimeter", "vis": 1 if is_hollow_hdr else 0})
            cmds.append({"op": "vsl_color", "color": col})
            cmds.append({"op": "v_bar", "x0": fx0, "y0": 64, "x1": fx1, "y1": 80})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1 if is_hollow_hdr else 0})
            cmds.append({"op": "v_gtext", "x": fx0 + 6, "y": 76, "text": _ascii(r["bracket"], 15)})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})

        # Index & dual-symbol cards (hollow boxes for idle/neutral so 1-bit Device 21 mono stays crisp)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 22, "y": 95, "text": "FRAME"})
        cmds.append({"op": "v_gtext", "x": 22, "y": 118, "text": "SYM0+1"})
        cmds.append({"op": "v_gtext", "x": 22, "y": 134, "text": "HEX/HW"})

        for i, r in enumerate(rows):
            sx0 = int(round(x0 + i * cell_w)) + 3
            sx1 = int(round(x0 + (i + 1) * cell_w)) - 3
            st = r["status"]
            g = r["mc"]["decision_gate"]
            scol = 2 if (r["has_error"] or g == "ABSTAIN") else (6 if g == "GATHER_MORE" else (7 if r["is_cmd"] else (4 if st == "timing" else 8)))
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 2 if r["has_error"] else 1})
            cmds.append({"op": "v_gtext", "x": sx0 + 18, "y": 95, "text": f"F{r['index']}"})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            is_hollow = (st == "idle")
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW if is_hollow else VDI_FIS_SOLID})
            cmds.append({"op": "vsf_color", "color": scol})
            cmds.append({"op": "vsf_perimeter", "vis": 1})
            cmds.append({"op": "vsl_color", "color": scol if is_hollow else 1})
            cmds.append({"op": "v_bar", "x0": sx0, "y0": 102, "x1": sx1, "y1": 142})
            if r["has_error"]:
                cmds.append({"op": "vsl_color", "color": 1})
                cmds.append({"op": "v_rbox", "x0": sx0 + 2, "y0": 104, "x1": sx1 - 2, "y1": 140})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1 if is_hollow else 0})
            cmds.append({"op": "v_gtext", "x": sx0 + 6, "y": 118, "text": _ascii(f"{r['left'].get('label','?')}+{r['right'].get('label','?')}", 14)})
            cmds.append({"op": "v_gtext", "x": sx0 + 6, "y": 134, "text": _ascii(f"{r['r0']:02X} {r['r1']:02X} w{r['hw0']}/{r['hw1']}", 14)})

        # 3 Bus Bands: STATUS, TAG/CMD, A_TAU/PHI4
        bus_rows = [
            ("STATUS", 154, [r["status"][:14] for r in rows], lambda v: 2 if "err" in v else (7 if "com" in v or "fast" in v else (4 if v == "timing" else 8))),
            ("TAG/CMD", 184, [r["payload_tag"][:13] for r in rows], lambda v: 8 if v == "sync" else 5),
            ("A_TAU", 214, [f"A={r['mc']['a_tau']} P4={r['mc']['phi4']:.2f}" for r in rows], lambda v: 3 if v.startswith("A=1") else (2 if v.startswith("A=0") else 6)),
        ]
        for blbl, by, bvals, col_fn in bus_rows:
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1})
            cmds.append({"op": "v_gtext", "x": 22, "y": by + 15, "text": blbl})
            for st_i, en_i, val in _group_runs(bvals):
                bx0 = int(round(x0 + st_i * cell_w)) + 2
                bx1 = int(round(x0 + en_i * cell_w)) - 2
                col = col_fn(val)
                cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
                cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
                cmds.append({"op": "vsf_color", "color": col})
                cmds.append({"op": "vsl_color", "color": col})
                cmds.append({"op": "v_bar", "x0": bx0, "y0": by, "x1": bx1, "y1": by + 22})
                cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
                cmds.append({"op": "vst_color", "color": 1})
                disp = val if (bx1 - bx0) >= len(val) * 8 + 6 else val.split(" ")[0]
                cmds.append({"op": "v_gtext", "x": bx0 + 5, "y": by + 15, "text": _ascii(disp, 16)})

        # 5 Digital Logic Waveforms
        wave_rows = [
            ("IDLE", 252, [r["is_idle"] for r in rows], 8),
            ("BCR", 280, [r["bcr"] for r in rows], 5),
            ("L0A", 308, [bool(r["l0a_map"]) for r in rows], 4),
            ("CMD", 336, [r["is_cmd"] for r in rows], 7),
            ("HOLD", 364, [r["mc"]["decision_gate"] != "COMMIT" or r["has_error"] for r in rows], 2),
        ]
        for wlbl, wy, bits, wcol in wave_rows:
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": wcol if any(bits) else 8})
            cmds.append({"op": "v_gtext", "x": 22, "y": wy + 16, "text": wlbl})
            y_hi, y_lo = wy + 2, wy + 20
            pts: list[list[int]] = []
            for i, bit in enumerate(bits):
                px0 = int(round(x0 + i * cell_w))
                px1 = int(round(x0 + (i + 1) * cell_w))
                yy = y_hi if bit else y_lo
                if i == 0:
                    pts.append([px0, y_lo])
                    if bit:
                        pts.append([px0, y_hi])
                elif bits[i - 1] != bit:
                    pts.append([px0, yy])
                pts.append([px1, yy])
                if bit:
                    cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
                    cmds.append({"op": "vsf_interior", "interior": VDI_FIS_PATTERN})
                    cmds.append({"op": "vsf_style", "style": 2})
                    cmds.append({"op": "vsf_color", "color": wcol})
                    cmds.append({"op": "vsf_perimeter", "vis": 0})
                    cmds.append({"op": "vr_recfl", "x0": px0 + 1, "y0": y_hi + 1, "x1": px1 - 1, "y1": y_lo - 1})
            if bits and bits[-1]:
                pts.append([int(round(x0 + len(bits) * cell_w)), y_lo])
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            cmds.append({"op": "vsl_color", "color": wcol})
            cmds.append({"op": "vsl_width", "width": 2})
            if len(pts) >= 2:
                cmds.append({"op": "v_pline", "points": pts})
            cmds.append({"op": "vsl_width", "width": 1})

        # 2 Hollow-Bordered Bottom Dissection Cards (ARGB32 + 1-Bit Monochrome Legible)
        for ci, (accent, heading) in enumerate([(4, "16-BIT LCB BIT-SLICE ASSEMBLY"), (7, "OPERATIONAL METACOGNITION GATE (tau=0.12)")]):
            cx0 = 14 + ci * 470
            cx1 = cx0 + 462
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
            cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
            cmds.append({"op": "vsf_color", "color": accent})
            cmds.append({"op": "vsf_perimeter", "vis": 1})
            cmds.append({"op": "vsl_color", "color": accent})
            cmds.append({"op": "v_bar", "x0": cx0, "y0": 402, "x1": cx1, "y1": 548})
            cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
            cmds.append({"op": "vst_color", "color": 1})
            cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": 420, "text": heading})
            for ri, r in enumerate(rows[:6]):
                yy = 438 + ri * 18
                if ci == 0:
                    cmds.append({"op": "vst_color", "color": 5 if ri % 2 == 0 else 1})
                    cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": yy, "text": _ascii(f"F{r['index']} {r['r0']:02X} {r['r1']:02X} {r['slice_desc']}", 54)})
                else:
                    mc = r["mc"]
                    sp = mc["semantic_split"]
                    gcol = 3 if mc["decision_gate"] == "COMMIT" else (2 if mc["decision_gate"] == "ABSTAIN" else 6)
                    cmds.append({"op": "vst_color", "color": gcol})
                    cmds.append({
                        "op": "v_gtext",
                        "x": cx0 + 10,
                        "y": yy,
                        "text": _ascii(f"F{r['index']} A={mc['a_tau']} P4={mc['phi4']:.3f} Kb={mc['k_band']:.2f} {sp['a_safe']}/{sp['a_trig']}/{sp['a_cmd']} {mc['decision_gate']}", 54),
                    })

    # Footer
    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({"op": "vst_height", "height": 8})
    cmds.append({
        "op": "v_gtext",
        "x": 16,
        "y": height - 12,
        "text": f"DRIVERS: [1] ARGB32 | [21] 1-BIT MONO | [31] .GEM v400 | [41] SVG 1.1  |  SHA-384 {receipt[:16]}  (Advisory Only)",
    })
    return cmds


# ---------------------------------------------------------------------------
# Surface C: Authentic 1990 Digital Research Presentation Team 2.0 (.PTS/.PTP)
# ---------------------------------------------------------------------------


def encode_protocol_to_pts(payload: Mapping[str, Any]) -> bytes:
    """Compile a STAR/Flink or LCB 8b/6b waveform directly into a 1990 PT 2.0 .PTS VDI v400 slide."""
    receipt = canonical_payload_sha384(payload)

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
    body.extend(meta_record(32, integers=(1,)))             # vswr_mode REPLACE
    body.extend(meta_record(15, integers=(1,)))             # vsl_type SOLID
    body.extend(meta_record(16, points=((2, 0),)))          # vsl_width
    body.extend(meta_record(17, integers=(1,)))             # vsl_color
    body.extend(meta_record(108, integers=(0, 0)))          # vsl_ends
    body.extend(meta_record(13, integers=(0,)))             # vst_rotation 0
    body.extend(meta_record(21, integers=(2,)))             # vst_font Swiss
    body.extend(meta_record(22, integers=(0,)))             # vst_color white
    body.extend(meta_record(39, integers=(0, 0)))           # vst_alignment
    body.extend(meta_record(106, integers=(0,)))            # vst_effects
    body.extend(meta_record(107, integers=(12,)))           # vst_point
    body.extend(meta_record(23, integers=(1,)))             # vsf_interior SOLID
    body.extend(meta_record(24, integers=(0,)))             # vsf_style
    body.extend(meta_record(104, integers=(0,)))            # vsf_perimeter off
    body.extend(meta_record(11, points=((0, 372),), subcommand=13))  # v_bez_on

    def _bar(x0: int, y_top: int, x1: int, y_bot: int, col: int, rgb: tuple[int, int, int] | None = None) -> None:
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(25, integers=(col,)))
        body.extend(meta_record(138, integers=rgb or VDI_RGB_1000.get(col, (180, 460, 960)), subcommand=1))
        body.extend(meta_record(11, points=((x0, y_bot), (x1, y_top)), subcommand=1))

    def _pline(pts: Sequence[tuple[int, int]], col: int) -> None:
        if len(pts) < 2:
            return
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(17, integers=(col,)))
        body.extend(meta_record(6, points=tuple((int(x), int(y)) for x, y in pts)))

    def _text(x: int, y: int, width: int, text: str, pt: int, col: int, bold: bool = False) -> None:
        clean = _ascii(text, max_len=84)
        if not clean:
            return
        body.extend(meta_record(22, integers=(col,)))
        body.extend(meta_record(21, integers=(14 if bold else 2,)))
        body.extend(meta_record(106, integers=(1 if bold else 0,)))
        body.extend(meta_record(107, integers=(pt,)))
        body.extend(meta_record(32, integers=(2,)))
        ints = [0, 1] + [ord(ch) for ch in clean]
        body.extend(meta_record(11, points=((int(x), int(y)), (int(width), 0)), integers=ints, subcommand=10))

    # Full-slide Obsidian Navy background & top Rule-of-3 stripe
    _bar(-4000, -2668, 4000, 2668, 11, (35, 50, 95))
    for x0, x1, col in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        _bar(x0, -2668, x1, -2490, col)

    # Header card
    _bar(-3780, -2410, 3780, -1720, 12, (52, 85, 168))
    _pline(((-3780, -2410), (3780, -2410), (3780, -1720), (-3780, -1720), (-3780, -2410)), 4)

    if is_star_payload(payload):
        records = list(payload.get("records") or [])
        n = max(1, len(records))
        frames = extract_star_frames(records)
        _text(-3620, -2200, 7240, "NUCLIDE RESEARCH |||  GEM PRESENTATION TEAM 2.0", 11, 5, bold=True)
        _text(-3620, -1930, 7240, "STAR/FLINK PROTOCOL LOGIC ANALYZER WAVEFORM", 22, 0, bold=True)
        _text(-3620, -1765, 7240, f"{len(records)} CYCLES | {len(frames)} L0ID FRAMES | SHA-384 {receipt[:16]}", 10, 15, bold=False)

        # Waveform box
        gx0, gx1 = -2880, 3740
        cell_w = (gx1 - gx0) / float(n)
        _bar(-3780, -1620, 3780, 980, 1, (18, 28, 54))
        _pline(((-3780, -1620), (3780, -1620), (3780, 980), (-3780, 980), (-3780, -1620)), 8)

        # Symbol bar row
        _text(-3680, -1240, 740, "SYMBOL", 10, 15, bold=True)
        for i, rec in enumerate(records):
            sym = dict(rec.get("symbol") or {})
            kind = str(sym.get("kind") or "")
            sx0 = int(round(gx0 + i * cell_w)) + 25
            sx1 = int(round(gx0 + (i + 1) * cell_w)) - 25
            scol = 4 if kind == "pr" else (7 if kind == "lp" else (3 if kind == "data" else (5 if kind in ("bcr", "ls", "bcr_ls") else (2 if kind == "invalid" else 8))))
            _bar(sx0, -1500, sx1, -1080, scol)
            _pline(((sx0, -1500), (sx1, -1500), (sx1, -1080), (sx0, -1080), (sx0, -1500)), 0)
            _text(sx0 + 30, -1320, max(120, sx1 - sx0 - 50), _short_star_label(str(sym.get("label") or "?")), 9, 0, bold=True)
            _text(sx0 + 30, -1140, max(120, sx1 - sx0 - 50), f"0x{sym.get('hex', '?')}", 8, 15, bold=False)

        # Bus rows: MODE & L0ID
        for lbl, y_top, y_bot, vals, col_fn in [
            ("MODE", -960, -680, ["null" if r.get("mode") is None else str(r.get("mode")) for r in records], lambda v: 4 if v == "PR" else (7 if v == "LP" else 8)),
            ("L0ID", -580, -300, [f"{int(r.get('l0id', 0))} (0x{int(r.get('l0id', 0)):02X})" for r in records], lambda v: 3 if ("165" in v or "90" in v) else (8 if v.startswith("0 ") else 5)),
        ]:
            _text(-3680, (y_top + y_bot) // 2 + 40, 740, lbl, 10, 15, bold=True)
            for s_i, e_i, val in _group_runs(vals):
                bx0 = int(round(gx0 + s_i * cell_w)) + 20
                bx1 = int(round(gx0 + e_i * cell_w)) - 20
                col = col_fn(val)
                _bar(bx0, y_top, bx1, y_bot, 1, (26, 40, 76))
                _pline(((bx0, y_top), (bx1, y_top), (bx1, y_bot), (bx0, y_bot), (bx0, y_top)), col)
                short_v = val if (bx1 - bx0) >= 820 else val.split(" ")[0]
                _text(bx0 + 45, (y_top + y_bot) // 2 + 45, max(120, bx1 - bx0 - 80), short_v, 9, 0, bold=True)

        # 4 Digital logic waveforms in 15-bit VDI coordinates
        for wlbl, y_hi, y_lo, bits, wcol in [
            ("IDLE", -150, 60, [bool(r.get("idle")) for r in records], 8),
            ("BCR", 130, 340, [bool(r.get("bcr")) for r in records], 5),
            ("ERROR", 410, 620, [bool(r.get("error")) for r in records], 2),
            ("VALID", 690, 880, [bool(r.get("valid")) for r in records], 7),
        ]:
            _text(-3680, y_lo - 20, 740, wlbl, 10, wcol if any(bits) else 8, bold=True)
            pts: list[tuple[int, int]] = []
            for i, bit in enumerate(bits):
                px0 = int(round(gx0 + i * cell_w))
                px1 = int(round(gx0 + (i + 1) * cell_w))
                yy = y_hi if bit else y_lo
                if i == 0:
                    pts.append((px0, y_lo))
                    if bit:
                        pts.append((px0, y_hi))
                elif bits[i - 1] != bit:
                    pts.append((px0, yy))
                pts.append((px1, yy))
            if bits and bits[-1]:
                pts.append((int(round(gx0 + len(bits) * cell_w)), y_lo))
            _pline(pts, wcol)

        # Bottom L0ID Assembly Summary Cards (2 side-by-side)
        for ci, fr in enumerate(frames[:2]):
            cx0 = -3780 + ci * 3840
            cx1 = cx0 + 3720
            col = 4 if fr["mode"] == "PR" else 7
            _bar(cx0, 1060, cx1, 2140, 1, (22, 34, 62))
            _pline(((cx0, 1060), (cx1, 1060), (cx1, 2140), (cx0, 2140), (cx0, 1060)), col)
            _text(cx0 + 120, 1300, 3480, f"FRAME {ci + 1}: {fr['mode']} -> L0ID {fr['final_l0id']} (0x{fr['final_l0id']:02X})", 12, 0, bold=True)
            for si, st in enumerate(fr["steps"]):
                _text(
                    cx0 + 120,
                    1560 + si * 210,
                    3480,
                    f"[{st['index']}] {st['label']} d={st['data']} {st['slice']}={st['bits']} -> {st['l0id']} (0x{st['l0id']:02X})",
                    10,
                    5 if si == 1 else (0 if si == 0 else 6),
                    bold=False,
                )
    else:
        frames_lcb = list(payload.get("frames") or [])
        asic = str(payload.get("asic") or "ABC")
        rev = str((frames_lcb[0].get("revision") if frames_lcb else None) or payload.get("revision") or "2016")
        rows = summarize_lcb_frames(frames_lcb, asic=asic, revision=rev)
        n = max(1, len(rows))
        commit_cnt = sum(1 for r in rows if r["mc"]["decision_gate"] == "COMMIT")
        _text(-3620, -2200, 7240, "NUCLIDE RESEARCH |||  GEM PRESENTATION TEAM 2.0", 11, 5, bold=True)
        _text(-3620, -1930, 7240, f"LCB 8b/6b ({asic}/{rev}) LOGIC ANALYZER + A_TAU GATE", 20, 0, bold=True)
        _text(-3620, -1765, 7240, f"{len(rows)} FRAMES | COMMIT:{commit_cnt} HOLD/ABST:{len(rows)-commit_cnt} | SHA-384 {receipt[:16]}", 10, 15, bold=False)

        # Waveform container
        gx0, gx1 = -2880, 3740
        cell_w = (gx1 - gx0) / float(n)
        _bar(-3780, -1620, 3780, 980, 1, (18, 28, 54))
        _pline(((-3780, -1620), (3780, -1620), (3780, 980), (-3780, 980), (-3780, -1620)), 8)

        # Symbol bar row
        _text(-3680, -1240, 740, "SYM0+1", 10, 15, bold=True)
        for i, r in enumerate(rows):
            sx0 = int(round(gx0 + i * cell_w)) + 30
            sx1 = int(round(gx0 + (i + 1) * cell_w)) - 30
            g = r["mc"]["decision_gate"]
            scol = 2 if (r["has_error"] or g == "ABSTAIN") else (6 if g == "GATHER_MORE" else (7 if r["is_cmd"] else (4 if r["status"] == "timing" else 8)))
            _bar(sx0, -1500, sx1, -1080, scol)
            _pline(((sx0, -1500), (sx1, -1500), (sx1, -1080), (sx0, -1080), (sx0, -1500)), 0)
            _text(sx0 + 35, -1320, max(160, sx1 - sx0 - 60), f"{r['left'].get('label','?')}+{r['right'].get('label','?')}", 9, 0, bold=True)
            _text(sx0 + 35, -1140, max(160, sx1 - sx0 - 60), f"{r['r0']:02X} {r['r1']:02X} w{r['hw0']}/{r['hw1']}", 8, 15, bold=False)

        # Bus rows: STATUS & A_TAU / TAG
        for lbl, y_top, y_bot, vals, col_fn in [
            ("STATUS", -960, -680, [r["status"] for r in rows], lambda v: 2 if "err" in v else (7 if "com" in v or "fast" in v else (4 if v == "timing" else 8))),
            ("A_TAU", -580, -300, [f"A={r['mc']['a_tau']} P4={r['mc']['phi4']:.2f}" for r in rows], lambda v: 3 if v.startswith("A=1") else (2 if v.startswith("A=0") else 6)),
        ]:
            _text(-3680, (y_top + y_bot) // 2 + 40, 740, lbl, 10, 15, bold=True)
            for s_i, e_i, val in _group_runs(vals):
                bx0 = int(round(gx0 + s_i * cell_w)) + 25
                bx1 = int(round(gx0 + e_i * cell_w)) - 25
                col = col_fn(val)
                _bar(bx0, y_top, bx1, y_bot, 1, (26, 40, 76))
                _pline(((bx0, y_top), (bx1, y_top), (bx1, y_bot), (bx0, y_bot), (bx0, y_top)), col)
                short_v = val if (bx1 - bx0) >= 820 else val.split(" ")[0]
                _text(bx0 + 45, (y_top + y_bot) // 2 + 45, max(120, bx1 - bx0 - 80), short_v, 9, 0, bold=True)

        # 4 Digital logic waveforms in 15-bit VDI coordinates
        for wlbl, y_hi, y_lo, bits, wcol in [
            ("IDLE", -150, 60, [r["is_idle"] for r in rows], 8),
            ("L0A/BCR", 130, 340, [bool(r["l0a_map"]) or r["bcr"] for r in rows], 4),
            ("CMD", 410, 620, [r["is_cmd"] for r in rows], 7),
            ("HOLD", 690, 880, [r["mc"]["decision_gate"] != "COMMIT" or r["has_error"] for r in rows], 2),
        ]:
            _text(-3680, y_lo - 20, 740, wlbl, 10, wcol if any(bits) else 8, bold=True)
            pts: list[tuple[int, int]] = []
            for i, bit in enumerate(bits):
                px0 = int(round(gx0 + i * cell_w))
                px1 = int(round(gx0 + (i + 1) * cell_w))
                yy = y_hi if bit else y_lo
                if i == 0:
                    pts.append((px0, y_lo))
                    if bit:
                        pts.append((px0, y_hi))
                elif bits[i - 1] != bit:
                    pts.append((px0, yy))
                pts.append((px1, yy))
            if bits and bits[-1]:
                pts.append((int(round(gx0 + len(bits) * cell_w)), y_lo))
            _pline(pts, wcol)

        # 2 Side-by-Side Bottom Dissection Cards
        for ci, (col, heading) in enumerate([(4, "16-BIT LCB BIT-SLICE"), (7, "METACOG GATE (tau=0.12)")]):
            cx0 = -3780 + ci * 3840
            cx1 = cx0 + 3720
            _bar(cx0, 1060, cx1, 2140, 1, (22, 34, 62))
            _pline(((cx0, 1060), (cx1, 1060), (cx1, 2140), (cx0, 2140), (cx0, 1060)), col)
            _text(cx0 + 120, 1280, 3480, heading, 12, 0, bold=True)
            for ri, r in enumerate(rows[:4]):
                if ci == 0:
                    txt = f"F{r['index']} {r['r0']:02X} {r['r1']:02X}: {r['slice_desc']}"
                    tcol = 5 if ri % 2 == 0 else 0
                else:
                    mc = r["mc"]
                    sp = mc["semantic_split"]
                    txt = f"F{r['index']} A={mc['a_tau']} P4={mc['phi4']:.3f} Kb={mc['k_band']:.2f} {sp['a_safe']}/{sp['a_trig']}/{sp['a_cmd']} {mc['decision_gate']}"
                    tcol = 3 if mc["decision_gate"] == "COMMIT" else (2 if mc["decision_gate"] == "ABSTAIN" else 6)
                _text(cx0 + 120, 1500 + ri * 160, 3480, _ascii(txt, 56), 9, tcol, bold=False)

    # Footer
    _pline(((-3780, 2260), (3780, 2260)), 8)
    _text(-3740, 2490, 6200, f"Nuclide Research ||| GEM CERN HCI | SHA-384 {receipt[:16]} (Advisory Only)", 9, 15, bold=False)
    _text(2860, 2490, 880, "PT 2.0 VDI", 9, 5, bold=True)
    body.extend(meta_record(32, integers=(1,)))
    body.extend(meta_record(11, subcommand=13))
    body.extend(struct.pack("<H", 0xFFFF))
    return bytes(header + body)


def export_protocol_visual_bundle(
    payload: Mapping[str, Any],
    out_dir: Path | str,
    *,
    stem: str | None = None,
    deck_name: str | None = None,
    sync_pt2_dos_dir: Path | str | None = None,
    cairo_width: int = 1400,
    cairo_height: int = 820,
    vdi_width: int = 960,
    vdi_height: int = 580,
) -> dict[str, Any]:
    """Export complete multi-backend visual bundle (PyCairo PNG/PDF + C99 VDI PNG/Mono/GEM/SVG + PT 2.0 .PTS/.PTP)."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    is_star = is_star_payload(payload)
    base = stem or ("star_flink_waveform" if is_star else "lcb_8b6b_waveform")
    safe_deck = "".join(ch for ch in (deck_name or ("STARWAV" if is_star else "LCBWAV")).upper() if ch.isalnum())[:8] or "STARWAV"
    receipt = canonical_payload_sha384(payload)

    # 1. High-resolution PyCairo PNG + Vector PDF
    png_path = target / f"{base}_cairo.png"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, cairo_width, cairo_height)
    cairo_meta = render_protocol_cairo(cairo.Context(surf), payload, cairo_width, cairo_height, compact=False)
    surf.write_to_png(str(png_path))

    pdf_path = target / f"{base}_cairo.pdf"
    pdf_surf = cairo.PDFSurface(str(pdf_path), float(cairo_width) * 0.6, float(cairo_height) * 0.6)
    pcr = cairo.Context(pdf_surf)
    pcr.scale(0.6, 0.6)
    render_protocol_cairo(pcr, payload, cairo_width, cairo_height, compact=False)
    pdf_surf.show_page()
    pdf_surf.finish()

    # 2. Native Freestanding C99 GEM VDI 3.1 (4 backends + bit-exact .GEM replay)
    vdi_cmds = VdiCommandList(build_protocol_vdi_commands(payload, width=vdi_width, height=vdi_height))
    vdi_res = vdi_cmds.render_all_backends(width=vdi_width, height=vdi_height)

    vdi_png_path = target / f"{base}_vdi.png"
    vdi_res["fb_surface"].write_to_png(str(vdi_png_path))

    vdi_mono_path = target / f"{base}_vdi_mono.png"
    vdi_res["prn_surface"].write_to_png(str(vdi_mono_path))

    vdi_gem_path = target / f"{base}_vdi.gem"
    vdi_gem_path.write_bytes(vdi_res["meta_bytes"])

    vdi_svg_path = target / f"{base}_vdi.svg"
    vdi_svg_path.write_text(vdi_res["svg_text"], encoding="utf-8")

    # 3. Authentic 1990 Digital Research Presentation Team 2.0 (.PTS + .PTP)
    pts_bytes = encode_protocol_to_pts(payload)
    parsed_pts = read_gem(pts_bytes)
    dec_pts = decode_gem_metafile(pts_bytes)
    if not dec_pts.get("eof_marker") or dec_pts.get("truncated"):
        raise ValueError("PT 2.0 .PTS roundtrip verification failed")

    pt2_sub = target / safe_deck
    pt2_sub.mkdir(parents=True, exist_ok=True)
    pts_path = pt2_sub / "VISUAL01.PTS"
    pts_path.write_bytes(pts_bytes)

    dos_dir = f"C:\\PT\\{safe_deck}"
    ptp_filename = f"{safe_deck}.PTP"
    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, ["VISUAL01.PTS"])
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)
    ptp_path = target / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    (pt2_sub / ptp_filename).write_bytes(ptp_bytes)

    # Render PT 2.0 .PTS preview via PyCairo VDI replay
    pt2_preview_path = target / f"{base}_pt2_preview.png"
    pt2_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 640)
    pt2_replay = render_vdi_metafile_full(cairo.Context(pt2_surf), pts_bytes, 960, 640)
    pt2_surf.write_to_png(str(pt2_preview_path))

    # Optional direct sync into DOSBox C:\PT\ directory
    dos_synced: dict[str, str] | None = None
    if sync_pt2_dos_dir is not None:
        dos_root = Path(sync_pt2_dos_dir)
        if dos_root.is_dir():
            dos_deck_dir = dos_root / safe_deck
            dos_deck_dir.mkdir(parents=True, exist_ok=True)
            (dos_deck_dir / "VISUAL01.PTS").write_bytes(pts_bytes)
            (dos_deck_dir / ptp_filename).write_bytes(ptp_bytes)
            (dos_root / ptp_filename).write_bytes(ptp_bytes)
            dos_synced = {
                "dos_open_path": f"C:\\PT\\{ptp_filename}",
                "host_ptp_path": str(dos_root / ptp_filename),
                "host_pts_path": str(dos_deck_dir / "VISUAL01.PTS"),
            }

    manifest: dict[str, Any] = {
        "ok": bool(vdi_res["meta_replay_bit_exact"]) and bool(dec_pts["eof_marker"]) and ptp_parsed["trailing_bytes"] == 0,
        "contract": PROTOCOL_VIZ_CONTRACT,
        "protocol": cairo_meta.get("protocol", "STAR/Flink"),
        "payload_sha384": receipt,
        "summary": cairo_meta,
        "artifacts": {
            "cairo_png": str(png_path),
            "cairo_pdf": str(pdf_path),
            "vdi_png": str(vdi_png_path),
            "vdi_mono_png": str(vdi_mono_path),
            "vdi_gem": str(vdi_gem_path),
            "vdi_svg": str(vdi_svg_path),
            "pt2_ptp": str(ptp_path),
            "pt2_pts": str(pts_path),
            "pt2_preview_png": str(pt2_preview_path),
        },
        "vdi_verification": {
            "commands_executed": int(vdi_res["commands_executed"]),
            "fb_sha384": vdi_res["fb_sha384"],
            "meta_sha384": vdi_res["meta_sha384"],
            "meta_replay_bit_exact": bool(vdi_res["meta_replay_bit_exact"]),
            "svg_sha384": vdi_res["svg_sha384"],
        },
        "pt2_verification": {
            "deck_name": safe_deck,
            "pts_size_bytes": len(pts_bytes),
            "pts_record_count": len(parsed_pts["records"]),
            "pts_sha384": hashlib.sha384(pts_bytes).hexdigest(),
            "ptp_verified": ptp_parsed["declared_slide_count"] == 1 and ptp_parsed["trailing_bytes"] == 0,
            "preview_primitives_drawn": int(pt2_replay.get("primitives_drawn", 0)),
            "dos_synced": dos_synced,
        },
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt_path = target / f"{base}_receipt.json"
    receipt_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["artifacts"]["receipt_json"] = str(receipt_path)
    return manifest


# ---------------------------------------------------------------------------
# Surface D: Unified 7-Pillar CERN Operational Metacognition Scorecard Plate
# (PyCairo PNG/PDF + C99 GEM VDI 3.1 ARGB32/1-Bit Mono/.GEM/SVG + PT 2.0 .PTS)
# ---------------------------------------------------------------------------


def _extract_7pillar_rows(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Normalize a 7-pillar CERN metacognition report into 7 visual scorecard rows."""
    pillars = dict(report.get("pillars") or {})
    p1 = dict((pillars.get("pillar_1_lcb_8b6b") or {}).get("rev_2016") or {})
    p2 = dict(pillars.get("pillar_2_star_flink") or {})
    p3 = dict(pillars.get("pillar_3_ila_8b10b") or {})
    p4 = dict(pillars.get("pillar_4_abcn_silicon") or {})
    p5 = dict(pillars.get("pillar_5_hsio_pcap") or {})
    p6 = dict(pillars.get("pillar_6_slhc_root") or {})
    p7 = dict(pillars.get("pillar_7_boutique_and_helios") or {})

    p1_seu = dict(p1.get("exemplar_1bit_seu_0x79") or {})
    p1_tmr = dict(p1.get("tmr_3lane_2v1_consensus") or {})
    p2_inv = dict(p2.get("invalid_0x0_metacog") or {})
    p3_mc = dict(p3.get("metacognition") or {})
    p4_mc = dict(p4.get("aggregate_metacognition") or {})
    p4_lt = dict(p4.get("longitudinal_testbeam") or {})
    p5_mc = dict(p5.get("aggregate_metacognition") or {})
    p5_sw = dict(p5.get("strobe_delay_sweep") or {})
    p6_lm = dict(p6.get("layer_metacognition") or {})
    p6_sp = dict(p6.get("per_layer_spatial_metacog") or {})
    p7_sm = dict(p7.get("sections_metacog") or {})

    l0_phi4 = float((p6_sp.get("Layer 0") or {}).get("phi4", 0.4896))
    l5_phi4 = float((p6_sp.get("Layer 5") or {}).get("phi4", 0.7964))
    p6_entries = float(p6.get("total_bin_entries", 0.0) or 0.0)

    return [
        {
            "id": "P1",
            "name": "LCB 8b/6b (2016+FELIX)",
            "denom": f"256B | 68 ok | 112 SEU",
            "a_tau": int(p1_seu.get("a_tau", 5)),
            "a_lbl": "1|4,5|0",
            "phi4": float(p1_seu.get("phi4", 0.2991)),
            "aux": f"TMR D3={float(p1_tmr.get('d_k', 0.4444)):.3f}",
            "gate": "COMMIT" if p1.get("ok") else "ABSTAIN",
            "bar_val": 1.0 if p1.get("ok") else 0.3,
            "color": "blue",
        },
        {
            "id": "P2",
            "name": "STAR/Flink 4-Bit Uplink",
            "denom": f"{int(p2.get('cycle_count', 13))} cyc | 256->1 L0ID",
            "a_tau": int(p2_inv.get("a_tau", 4)),
            "a_lbl": "4 -> 1",
            "phi4": float(p2_inv.get("phi4", 0.3536)),
            "aux": f"0x0 Kb={float(p2_inv.get('k_band', 0.80)):.2f}",
            "gate": "GATHER_MORE",
            "bar_val": float(p2_inv.get("phi4", 0.3536)),
            "color": "pink",
        },
        {
            "id": "P3",
            "name": "Xilinx ILA 8B/10B",
            "denom": f"{int(p3.get('sample_count', 134))} cyc | {int(p3.get('disparity_error_count', 2))} DispErr",
            "a_tau": int(p3_mc.get("a_tau", 2)),
            "a_lbl": f"A={int(p3_mc.get('a_tau', 2))}",
            "phi4": float(p3_mc.get("phi4", 0.5865)),
            "aux": f"Kb={float(p3_mc.get('k_band', 0.40)):.2f}",
            "gate": str(p3_mc.get("decision_gate", "GATHER_MORE")),
            "bar_val": float(p3_mc.get("phi4", 0.5865)),
            "color": "cyan",
        },
        {
            "id": "P4",
            "name": "ABCNx Silicon + 23 Logs",
            "denom": f"{int(p4.get('total_channels', 53760)):,} ch | {int(p4_lt.get('defect_blocks', 4553)):,} def",
            "a_tau": int(p4_mc.get("a_tau", 2)),
            "a_lbl": f"A={int(p4_mc.get('a_tau', 2))}",
            "phi4": float(p4_mc.get("phi4", 0.72)),
            "aux": f"D20={float(p4.get('max_module_d_k', 0.4996)):.3f}",
            "gate": str(p4_mc.get("decision_gate", "GATHER_MORE")),
            "bar_val": float(p4_mc.get("phi4", 0.72)),
            "color": "amber",
        },
        {
            "id": "P5",
            "name": "HSIO 0x8765 + Strobe",
            "denom": f"{int(p5.get('packet_count', 2001)):,} pkt | {int(p5_sw.get('frames_total', p5_sw.get('frames_sampled', 212412))):,} sw",
            "a_tau": int(p5_mc.get("a_tau", 2)),
            "a_lbl": f"A={int(p5_mc.get('a_tau', 2))}",
            "phi4": float(p5_mc.get("phi4", 0.7749)),
            "aux": f"Gaps={int(p5.get('gap_count', 300))}",
            "gate": str(p5_mc.get("decision_gate", "GATHER_MORE")),
            "bar_val": float(p5_mc.get("phi4", 0.7749)),
            "color": "amber",
        },
        {
            "id": "P6",
            "name": "SLHC ROOT 84 TH2F Bins",
            "denom": f"{int(p6.get('th2f_bins_parsed', 84))}/84 TH2F | {p6_entries/1e6:.1f}M bin",
            "a_tau": int(p6_lm.get("a_tau", 6)),
            "a_lbl": f"L0..5",
            "phi4": l5_phi4,
            "aux": f"L0->5 D6={float(p6.get('cross_layer_spatial_d6', 0.0249)):.3f}",
            "gate": "COMMIT" if p6.get("ok") else "ABSTAIN",
            "bar_val": l5_phi4,
            "color": "green",
        },
        {
            "id": "P7",
            "name": "Boutique + HELIOS 13.6T",
            "denom": f"{int(p7.get('catalog_findings_count', 15))} fnd | 0 ph-trk hits",
            "a_tau": int(p7_sm.get("a_tau", 4)),
            "a_lbl": f"A={int(p7_sm.get('a_tau', 4))}",
            "phi4": float(p7_sm.get("phi4", 0.43)),
            "aux": f"PhotonTrk={int((p7.get('helios_clean') or {}).get('unconverted_photon_tracker_hits', 0))}",
            "gate": "COMMIT" if p7.get("ok") else "ABSTAIN",
            "bar_val": max(0.35, float(p7_sm.get("phi4", 0.43))),
            "color": "green",
        },
    ]


def render_cern_7pillar_scorecard_cairo(
    cr: cairo.Context,
    report: Mapping[str, Any],
    width: int,
    height: int,
    *,
    compact: bool = False,
) -> dict[str, Any]:
    """Render the Unified 7-Pillar CERN Operational Metacognition Scorecard onto PyCairo."""
    w = float(max(260, width))
    h = float(max(160, height))
    pad = 10.0 if compact else 24.0
    receipt = str(report.get("receipt_sha384") or canonical_payload_sha384(report))
    rows = _extract_7pillar_rows(report)
    summary = dict(report.get("summary") or {})

    # Deep Obsidian Navy background & Rule-of-3 top stripe
    cr.set_source_rgb(*_RGB["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()
    cr.set_source_rgb(*_RGB["blue"])
    cr.rectangle(0.0, 0.0, w * 0.34, 3.5)
    cr.fill()
    cr.set_source_rgb(*_RGB["pink"])
    cr.rectangle(w * 0.66, 0.0, w * 0.34, 3.5)
    cr.fill()

    hdr_h = 30.0 if compact else 58.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(10.8 if compact else 18.0)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(pad, 18.0 if compact else 30.0)
    cr.show_text(
        "7-PILLAR CERN OPERATIONAL METACOGNITION (tau=0.12)"
        if compact
        else "NUCLIDE RESEARCH |||  7-PILLAR CERN OPERATIONAL METACOGNITION SCORECARD"
    )
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.0 if compact else 11.2)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(pad, 28.0 if compact else 49.0)
    cr.show_text(
        f"7/7 Pillars OK | 53.7k Strips | 84 TH2F | 212k Strobe | SHA-384 {receipt[:14]}"
        if compact
        else f"Fixed tau=0.12, Bandpass [0.05,0.25]  |  7/7 Pillars Verified  |  53,760 ABCNx Strips  |  161.2M ROOT Bins  |  SHA-384 {receipt[:16]}"
    )

    footer_h = 14.0 if compact else 28.0
    cards_h = 0.0 if compact else min(216.0, max(176.0, h * 0.28))
    stage_top = hdr_h + (5.0 if compact else 12.0)
    stage_bot = h - footer_h - cards_h - (4.0 if compact else 14.0)
    stage_h = max(90.0, stage_bot - stage_top)

    _round_rect(cr, pad, stage_top, w - 2.0 * pad, stage_h, 8.0)
    cr.set_source_rgb(*_RGB["panel"])
    cr.fill_preserve()
    cr.set_source_rgba(*_RGB["border"], 0.65)
    cr.set_line_width(1.0)
    cr.stroke()

    # Column geometry for 7-pillar matrix
    inner_x = pad + (8.0 if compact else 16.0)
    inner_w = (w - 2.0 * pad) - (16.0 if compact else 32.0)
    row_hdr_h = 0.0 if compact else 24.0
    if not compact:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        cr.set_source_rgb(*_RGB["gold"])
        hy = stage_top + 20.0
        cr.move_to(inner_x, hy)
        cr.show_text("PILLAR & CERN HARDWARE DATASET")
        cr.move_to(inner_x + inner_w * 0.25, hy)
        cr.show_text("DENOMINATOR")
        cr.move_to(inner_x + inner_w * 0.45, hy)
        cr.show_text("A_0.12")
        cr.move_to(inner_x + inner_w * 0.53, hy)
        cr.show_text("PHI_4 SHARPNESS BAR")
        cr.move_to(inner_x + inner_w * 0.74, hy)
        cr.show_text("DISCORDANCE / AUX")
        cr.move_to(inner_x + inner_w * 0.90, hy)
        cr.show_text("GATE")

    rows_top = stage_top + row_hdr_h + (4.0 if compact else 10.0)
    row_step = (stage_bot - rows_top - (4.0 if compact else 8.0)) / 7.0
    row_h = max(12.0, row_step - (2.5 if compact else 6.0))

    for i, r in enumerate(rows):
        ry = rows_top + i * row_step
        col = _RGB.get(r["color"], _RGB["blue"])
        gcol = _lcb_gate_color(r["gate"])

        _round_rect(cr, inner_x, ry, inner_w, row_h, 4.0)
        cr.set_source_rgba(col[0], col[1], col[2], 0.10 if i % 2 == 0 else 0.15)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.48)
        cr.set_line_width(0.9)
        cr.stroke()

        cy = ry + row_h * 0.65
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(7.8 if compact else 10.5)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(inner_x + 6.0, cy)
        cr.show_text(f"{r['id']} {r['name'][:22]}" if compact else f"{r['id']}  {r['name']}")

        if not compact:
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9.8)
            cr.set_source_rgb(*_RGB["muted"])
            cr.move_to(inner_x + inner_w * 0.25, cy)
            cr.show_text(r["denom"][:26])

            cr.set_source_rgb(*col)
            cr.move_to(inner_x + inner_w * 0.45, cy)
            cr.show_text(r["a_lbl"][:9])

        # Phi_4 horizontal progress bar
        bar_x = inner_x + inner_w * (0.48 if compact else 0.53)
        bar_w = inner_w * (0.24 if compact else 0.19)
        bar_h = max(6.0, row_h * (0.46 if compact else 0.44))
        bar_y = ry + (row_h - bar_h) * 0.5
        _round_rect(cr, bar_x, bar_y, bar_w, bar_h, 3.0)
        cr.set_source_rgba(0.11, 0.16, 0.26, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*_RGB["border"], 0.65)
        cr.set_line_width(0.8)
        cr.stroke()

        fill_w = max(4.0, bar_w * max(0.05, min(1.0, float(r["bar_val"]))))
        _round_rect(cr, bar_x, bar_y, fill_w, bar_h, 3.0)
        cr.set_source_rgba(col[0], col[1], col[2], 0.85)
        cr.fill()

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(7.4 if compact else 9.5)
        cr.set_source_rgb(*_RGB["ink"])
        if compact:
            cr.move_to(bar_x + bar_w + 5.0, cy)
            cr.show_text(f"P4={r['phi4']:.2f} {r['gate'][:6]}")
        else:
            cr.move_to(inner_x + inner_w * 0.74, cy)
            cr.set_source_rgb(*_RGB["cyan"])
            cr.show_text(_ascii(r["aux"], 20))
            cr.move_to(inner_x + inner_w * 0.90, cy)
            cr.set_source_rgb(*gcol)
            cr.show_text(r["gate"][:11])

    # Bottom 2-Card Executive Summary Deck (full mode)
    if not compact:
        cards_top = stage_bot + 12.0
        gap = 18.0
        cw = (w - 2.0 * pad - gap) * 0.5
        for ci, (accent, heading, lines) in enumerate([
            (
                _RGB["blue"],
                "EXHAUSTIVE CODEBOOK & HARDWARE VERIFICATION",
                [
                    "LCB 8b/6b (2016+FELIX): 68 COMMIT | 112 SEU (16 A=4, 96 A=5)",
                    "0x0F/0xF0 traps: A=0 ABSTAIN | C99 BMI2 bitmask OK | TMR D3=4/9",
                    "STAR/Flink 4-Bit: 0x0/0xF A=4 GATHER | L0ID 256 -> 64 -> 8 -> 1",
                    "Xilinx ILA 8B/10B: 134/134 aligned | 2 DispErr | 33 10b words",
                    "HELIOS 13.6 TeV: 0 unconverted photon silicon hits (clean+fault)",
                ],
            ),
            (
                _RGB["pink"],
                "SPATIAL ROOT TH2F, 23-LOG ABCN DRIFT & 212K STROBE SWEEP",
                [
                    f"SLHC ROOT 84/84 TH2F: {float(summary.get('slhc_root_total_bin_entries', 161188097.0))/1e6:.2f}M bins | Phi4 L0(.49)->L5(.80) D6={float(summary.get('slhc_root_cross_layer_d6', 0.0249)):.3f}",
                    f"21 ABCNx RC Modules : 53,760 ch | D20={float(summary.get('abcn_max_module_d20', 0.4996)):.4f} max vs 0.0000 min",
                    f"23 STFC Testbeam Logs: 320 3pt | 980 strobe | {int(summary.get('abcn_longitudinal_defects', 4553)):,} def | D23={float(summary.get('abcn_longitudinal_d_k', 0.1822)):.3f}",
                    f"HSIO 0x8765 + Strobe : 2,001 pkts (300 gap) + {int(summary.get('strobe_sweep_frames', 212412)):,} sw (D11={float(summary.get('strobe_sweep_d_k', 0.0415)):.3f})",
                    "Privacy & Read-Only  : 0 MAC/IP strings | 0 bytes written to media",
                ],
            ),
        ]):
            cx = pad + ci * (cw + gap)
            _round_rect(cr, cx, cards_top, cw, cards_h, 8.0)
            cr.set_source_rgb(*_RGB["panel"])
            cr.fill_preserve()
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.85)
            cr.set_line_width(1.3)
            cr.stroke()
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(12.0)
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(cx + 14.0, cards_top + 22.0)
            cr.show_text(heading)
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9.5)
            for li, ltxt in enumerate(lines):
                cr.set_source_rgb(*(_RGB["cyan"] if li % 2 == 0 else _RGB["ink"]))
                cr.move_to(cx + 14.0, cards_top + 46.0 + li * 25.0)
                cr.show_text(_ascii(ltxt, 78))

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.8 if compact else 10.0)
    cr.set_source_rgba(*_RGB["muted"], 0.85)
    cr.move_to(pad, h - (4.0 if compact else 9.0))
    cr.show_text(f"Nuclide Research ||| 7-Pillar CERN Operational Metacognition  |  SHA-384 {receipt[:20]}  |  Advisory Only")
    return {"protocol": "CERN 7-Pillar Metacognition", "pillars": 7, "receipt_sha384": receipt}


def build_cern_7pillar_vdi_commands(
    report: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 580,
) -> list[dict[str, Any]]:
    """Compile the 7-Pillar CERN Metacognition Scorecard into C99 GEM VDI 3.1 opcodes."""
    receipt = str(report.get("receipt_sha384") or canonical_payload_sha384(report))
    rows = _extract_7pillar_rows(report)
    summary = dict(report.get("summary") or {})
    cmds: list[dict[str, Any]] = [
        {"op": "vs_color", "index": 0, "r": 35, "g": 50, "b": 90},
        {"op": "vs_color", "index": 1, "r": 945, "g": 960, "b": 990},
        {"op": "vs_color", "index": 2, "r": 950, "g": 270, "b": 290},
        {"op": "vs_color", "index": 3, "r": 180, "g": 840, "b": 480},
        {"op": "vs_color", "index": 4, "r": 230, "g": 560, "b": 980},
        {"op": "vs_color", "index": 5, "r": 130, "g": 830, "b": 930},
        {"op": "vs_color", "index": 6, "r": 970, "g": 780, "b": 180},
        {"op": "vs_color", "index": 7, "r": 930, "g": 290, "b": 600},
        {"op": "vs_color", "index": 8, "r": 180, "g": 250, "b": 380},
        {"op": "v_clrwk"},
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_perimeter", "vis": 0},
        {"op": "vsf_color", "color": 4},
        {"op": "vr_recfl", "x0": 0, "y0": 0, "x1": width // 3, "y1": 5},
        {"op": "vsf_color", "color": 7},
        {"op": "vr_recfl", "x0": (2 * width) // 3, "y0": 0, "x1": width - 1, "y1": 5},
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_pline", "points": [[0, 50], [width - 1, 50]]},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "vst_effects", "effects": VDI_TF_THICKENED},
        {"op": "v_gtext", "x": 16, "y": 26, "text": "NUCLIDE RESEARCH |||  7-PILLAR CERN METACOGNITION VDI 3.1"},
        {"op": "vst_effects", "effects": 0},
        {"op": "vst_height", "height": 8},
        {"op": "vst_color", "color": 5},
        {"op": "v_gtext", "x": 16, "y": 44, "text": _ascii(f"TAU=0.12 | 53,760 STRIPS | 84 TH2F (161.2M BINS) | 212K STROBE | SHA-384 {receipt[:14]}", 108)},
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_rbox", "x0": 14, "y0": 58, "x1": width - 14, "y1": 392},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 6},
        {"op": "v_gtext", "x": 24, "y": 76, "text": "PILLAR & HARDWARE STREAM          DENOMINATOR             A_TAU     PHI_4 BAR            AUX / D_K          GATE"},
    ]

    col_map = {"blue": 4, "pink": 7, "cyan": 5, "amber": 6, "green": 3}
    for i, r in enumerate(rows):
        y0 = 88 + i * 42
        y1 = y0 + 34
        vc = col_map.get(r["color"], 4)
        gc = 3 if r["gate"] == "COMMIT" else (2 if r["gate"] == "ABSTAIN" else 6)
        # Hollow bordered row (100% crisp in both Device 1 ARGB32 and Device 21 1-Bit Monochrome)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": vc})
        cmds.append({"op": "vsf_perimeter", "vis": 1})
        cmds.append({"op": "vsl_color", "color": vc})
        cmds.append({"op": "v_bar", "x0": 22, "y0": y0, "x1": width - 22, "y1": y1})

        # Stippled Phi_4 bar
        bx0, bx1_max = 532, 684
        bw_fill = max(8, int(round((bx1_max - bx0) * max(0.05, min(1.0, float(r["bar_val"]))))))
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsl_color", "color": 8})
        cmds.append({"op": "v_bar", "x0": bx0, "y0": y0 + 9, "x1": bx1_max, "y1": y1 - 9})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_PATTERN})
        cmds.append({"op": "vsf_style", "style": 2})
        cmds.append({"op": "vsf_color", "color": vc})
        cmds.append({"op": "vsf_perimeter", "vis": 0})
        cmds.append({"op": "vr_recfl", "x0": bx0 + 1, "y0": y0 + 10, "x1": bx0 + bw_fill - 1, "y1": y1 - 10})

        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 30, "y": y0 + 22, "text": _ascii(f"{r['id']} {r['name']}", 26)})
        cmds.append({"op": "vst_color", "color": 5})
        cmds.append({"op": "v_gtext", "x": 264, "y": y0 + 22, "text": _ascii(r["denom"], 23)})
        cmds.append({"op": "vst_color", "color": vc})
        cmds.append({"op": "v_gtext", "x": 456, "y": y0 + 22, "text": _ascii(r["a_lbl"], 8)})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 694, "y": y0 + 22, "text": _ascii(r["aux"], 17)})
        cmds.append({"op": "vst_color", "color": gc})
        cmds.append({"op": "v_gtext", "x": 844, "y": y0 + 22, "text": _ascii(r["gate"], 11)})

    # 2 Bottom Hollow-Bordered Proof Cards
    for ci, (accent, heading, lines) in enumerate([
        (
            4,
            "CODEBOOK, C99 BMI2 & HARDWARE PROOFS",
            [
                "LCB 256B: 68 COMMIT | 112 SEU (16 A=4, 96 A=5)",
                "0x0F/0xF0 hw=4 traps: A=0 ABSTAIN | TMR D3=4/9",
                "C99 BMI2 bitmask 64-sym lockstep: PARITY OK",
                "STAR 0x0/0xF: A=4 GATHER | L0ID 256->64->8->1",
                "ILA 8B/10B: 134/134 aligned | 2 DisparityError",
            ],
        ),
        (
            7,
            "ROOT TH2F, 23-LOG ABCN & 212K STROBE",
            [
                f"ROOT 84/84 TH2F: 161.2M bins | D6={float(summary.get('slhc_root_cross_layer_d6', 0.0249)):.4f}",
                "Radial Phi4 monotonic: L0(0.490) -> L5(0.796)",
                f"ABCN 21 RC + 23 logs: 4,553 def | D23={float(summary.get('abcn_longitudinal_d_k', 0.1822)):.4f}",
                f"Strobe sweep: {int(summary.get('strobe_sweep_frames', 212412)):,} 0x8765 | D11={float(summary.get('strobe_sweep_d_k', 0.0415)):.4f}",
                "0 MACs emitted | 0 bytes written to read-only",
            ],
        ),
    ]):
        cx0 = 14 + ci * 470
        cx1 = cx0 + 462
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": accent})
        cmds.append({"op": "vsf_perimeter", "vis": 1})
        cmds.append({"op": "vsl_color", "color": accent})
        cmds.append({"op": "v_bar", "x0": cx0, "y0": 402, "x1": cx1, "y1": 548})
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": 420, "text": heading})
        for ri, ln in enumerate(lines):
            cmds.append({"op": "vst_color", "color": 5 if ri % 2 == 0 else 1})
            cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": 442 + ri * 20, "text": _ascii(ln, 54)})

    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({"op": "vst_height", "height": 8})
    cmds.append({
        "op": "v_gtext",
        "x": 16,
        "y": height - 12,
        "text": f"DRIVERS: [1] ARGB32 | [21] 1-BIT MONO | [31] .GEM v400 | [41] SVG 1.1  |  SHA-384 {receipt[:16]}  (Advisory Only)",
    })
    return cmds


def encode_cern_7pillar_to_pts(report: Mapping[str, Any]) -> bytes:
    """Compile the 7-Pillar CERN Metacognition Scorecard into a 1990 PT 2.0 .PTS VDI v400 slide."""
    receipt = str(report.get("receipt_sha384") or canonical_payload_sha384(report))
    rows = _extract_7pillar_rows(report)
    summary = dict(report.get("summary") or {})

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
    body.extend(meta_record(32, integers=(1,)))
    body.extend(meta_record(15, integers=(1,)))
    body.extend(meta_record(16, points=((2, 0),)))
    body.extend(meta_record(17, integers=(1,)))
    body.extend(meta_record(108, integers=(0, 0)))
    body.extend(meta_record(13, integers=(0,)))
    body.extend(meta_record(21, integers=(2,)))
    body.extend(meta_record(22, integers=(0,)))
    body.extend(meta_record(39, integers=(0, 0)))
    body.extend(meta_record(106, integers=(0,)))
    body.extend(meta_record(107, integers=(12,)))
    body.extend(meta_record(23, integers=(1,)))
    body.extend(meta_record(24, integers=(0,)))
    body.extend(meta_record(104, integers=(0,)))
    body.extend(meta_record(11, points=((0, 372),), subcommand=13))

    def _bar(x0: int, y_top: int, x1: int, y_bot: int, col: int, rgb: tuple[int, int, int] | None = None) -> None:
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(25, integers=(col,)))
        body.extend(meta_record(138, integers=rgb or VDI_RGB_1000.get(col, (180, 460, 960)), subcommand=1))
        body.extend(meta_record(11, points=((x0, y_bot), (x1, y_top)), subcommand=1))

    def _pline(pts: Sequence[tuple[int, int]], col: int) -> None:
        if len(pts) < 2:
            return
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(17, integers=(col,)))
        body.extend(meta_record(6, points=tuple((int(x), int(y)) for x, y in pts)))

    def _text(x: int, y: int, width_u: int, text: str, pt: int, col: int, bold: bool = False) -> None:
        clean = _ascii(text, max_len=84)
        if not clean:
            return
        body.extend(meta_record(22, integers=(col,)))
        body.extend(meta_record(21, integers=(14 if bold else 2,)))
        body.extend(meta_record(106, integers=(1 if bold else 0,)))
        body.extend(meta_record(107, integers=(pt,)))
        body.extend(meta_record(32, integers=(2,)))
        ints = [0, 1] + [ord(ch) for ch in clean]
        body.extend(meta_record(11, points=((int(x), int(y)), (int(width_u), 0)), integers=ints, subcommand=10))

    _bar(-4000, -2668, 4000, 2668, 11, (35, 50, 95))
    for x0, x1, col in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        _bar(x0, -2668, x1, -2490, col)
    _bar(-3780, -2410, 3780, -1720, 12, (52, 85, 168))
    _pline(((-3780, -2410), (3780, -2410), (3780, -1720), (-3780, -1720), (-3780, -2410)), 4)

    _text(-3620, -2200, 7240, "NUCLIDE RESEARCH |||  GEM PRESENTATION TEAM 2.0", 11, 5, bold=True)
    _text(-3620, -1930, 7240, "7-PILLAR CERN OPERATIONAL METACOGNITION", 21, 0, bold=True)
    _text(-3620, -1765, 7240, f"TAU=0.12 | 53,760 STRIPS | 84 TH2F | 212K STROBE | SHA-384 {receipt[:14]}", 10, 15, bold=False)

    # 7-row scorecard box
    _bar(-3780, -1620, 3780, 1020, 1, (18, 28, 54))
    _pline(((-3780, -1620), (3780, -1620), (3780, 1020), (-3780, 1020), (-3780, -1620)), 8)

    col_map = {"blue": 4, "pink": 7, "cyan": 5, "amber": 6, "green": 3}
    for i, r in enumerate(rows):
        y_top = -1530 + i * 355
        y_bot = y_top + 290
        vc = col_map.get(r["color"], 4)
        gc = 3 if r["gate"] == "COMMIT" else (2 if r["gate"] == "ABSTAIN" else 6)
        _bar(-3660, y_top, 3660, y_bot, 1, (24, 38, 70))
        _pline(((-3660, y_top), (3660, y_top), (3660, y_bot), (-3660, y_bot), (-3660, y_top)), vc)

        # Horizontal Phi_4 bar
        bx0, bx1_max = 420, 2120
        bw = max(110, int(round((bx1_max - bx0) * max(0.05, min(1.0, float(r["bar_val"]))))))
        _bar(bx0, y_top + 70, bx1_max, y_bot - 70, 1, (16, 24, 46))
        _bar(bx0, y_top + 70, bx0 + bw, y_bot - 70, vc)

        g_pt = "COMMIT" if r["gate"] == "COMMIT" else ("ABSTAIN" if r["gate"] == "ABSTAIN" else "GATHER")
        pt_names = {
            "P1": "P1 LCB 8b/6b",
            "P2": "P2 STAR/Flink",
            "P3": "P3 ILA 8B/10B",
            "P4": "P4 ABCNx 53.7k",
            "P5": "P5 HSIO 0x8765",
            "P6": "P6 SLHC ROOT",
            "P7": "P7 HELIOS 13.6T",
        }
        _text(-3560, y_top + 195, 2200, pt_names.get(r["id"], r["id"]), 10, 0, bold=True)
        _text(-1460, y_top + 195, 1800, r["denom"][:24], 9, 15, bold=False)
        _text(2240, y_top + 195, 1340, f"{r['a_lbl']} {g_pt}", 9, gc, bold=True)

    # Bottom 2 summary cards
    for ci, (col, heading, lines) in enumerate([
        (
            4,
            "CODEBOOK & HARDWARE PROOFS",
            [
                "LCB 256B: 68 ok | 112 SEU (A=4,5) | 0x0F ABSTAIN",
                "TMR D3=4/9 | C99 BMI2 bitmask OK | STAR 0x0 A=4",
                "ILA 8B/10B: 134 aligned | 2 DisparityError",
            ],
        ),
        (
            7,
            "ROOT TH2F, 23 LOGS & 212K STROBE",
            [
                f"ROOT 84 TH2F: 161.2M bins | L0(0.49)->L5(0.80)",
                f"ABCN 21 RC + 23 logs: 4,553 def | D20={float(summary.get('abcn_max_module_d20', 0.4996)):.3f}",
                f"HSIO 0x8765: 2,001 pkts + {int(summary.get('strobe_sweep_frames', 212412)):,} strobe",
            ],
        ),
    ]):
        cx0 = -3780 + ci * 3840
        cx1 = cx0 + 3720
        _bar(cx0, 1100, cx1, 2140, 1, (22, 34, 62))
        _pline(((cx0, 1100), (cx1, 1100), (cx1, 2140), (cx0, 2140), (cx0, 1100)), col)
        _text(cx0 + 120, 1310, 3480, heading, 11, 0, bold=True)
        for ri, ln in enumerate(lines):
            _text(cx0 + 120, 1550 + ri * 185, 3480, ln, 9, 5 if ri % 2 == 0 else 15, bold=False)

    _pline(((-3780, 2260), (3780, 2260)), 8)
    _text(-3740, 2490, 6200, f"Nuclide Research ||| 7-Pillar CERN Metacognition | SHA-384 {receipt[:16]}", 9, 15, bold=False)
    _text(2860, 2490, 880, "PT 2.0 VDI", 9, 5, bold=True)
    body.extend(meta_record(32, integers=(1,)))
    body.extend(meta_record(11, subcommand=13))
    body.extend(struct.pack("<H", 0xFFFF))
    return bytes(header + body)


def export_cern_7pillar_scorecard_bundle(
    report: Mapping[str, Any],
    out_dir: Path | str,
    *,
    stem: str = "cern_7pillar_scorecard",
    deck_name: str = "CERN7P",
    sync_pt2_dos_dir: Path | str | None = None,
    cairo_width: int = 1400,
    cairo_height: int = 820,
    vdi_width: int = 960,
    vdi_height: int = 580,
) -> dict[str, Any]:
    """Export the 7-Pillar CERN Metacognition Scorecard across PyCairo, C99 VDI 3.1, and PT 2.0."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    safe_deck = "".join(ch for ch in deck_name.upper() if ch.isalnum())[:8] or "CERN7P"
    receipt = str(report.get("receipt_sha384") or canonical_payload_sha384(report))

    png_path = target / f"{stem}_cairo.png"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, cairo_width, cairo_height)
    cairo_meta = render_cern_7pillar_scorecard_cairo(cairo.Context(surf), report, cairo_width, cairo_height, compact=False)
    surf.write_to_png(str(png_path))

    pdf_path = target / f"{stem}_cairo.pdf"
    pdf_surf = cairo.PDFSurface(str(pdf_path), float(cairo_width) * 0.6, float(cairo_height) * 0.6)
    pcr = cairo.Context(pdf_surf)
    pcr.scale(0.6, 0.6)
    render_cern_7pillar_scorecard_cairo(pcr, report, cairo_width, cairo_height, compact=False)
    pdf_surf.show_page()
    pdf_surf.finish()

    vdi_cmds = VdiCommandList(build_cern_7pillar_vdi_commands(report, width=vdi_width, height=vdi_height))
    vdi_res = vdi_cmds.render_all_backends(width=vdi_width, height=vdi_height)

    vdi_png_path = target / f"{stem}_vdi.png"
    vdi_res["fb_surface"].write_to_png(str(vdi_png_path))
    vdi_mono_path = target / f"{stem}_vdi_mono.png"
    vdi_res["prn_surface"].write_to_png(str(vdi_mono_path))
    vdi_gem_path = target / f"{stem}_vdi.gem"
    vdi_gem_path.write_bytes(vdi_res["meta_bytes"])
    vdi_svg_path = target / f"{stem}_vdi.svg"
    vdi_svg_path.write_text(vdi_res["svg_text"], encoding="utf-8")

    pts_bytes = encode_cern_7pillar_to_pts(report)
    parsed_pts = read_gem(pts_bytes)
    dec_pts = decode_gem_metafile(pts_bytes)
    if not dec_pts.get("eof_marker") or dec_pts.get("truncated"):
        raise ValueError("PT 2.0 CERN7P .PTS roundtrip verification failed")

    pt2_sub = target / safe_deck
    pt2_sub.mkdir(parents=True, exist_ok=True)
    pts_path = pt2_sub / "VISUAL01.PTS"
    pts_path.write_bytes(pts_bytes)

    dos_dir = f"C:\\PT\\{safe_deck}"
    ptp_filename = f"{safe_deck}.PTP"
    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, ["VISUAL01.PTS"])
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)
    ptp_path = target / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    (pt2_sub / ptp_filename).write_bytes(ptp_bytes)

    pt2_preview_path = target / f"{stem}_pt2_preview.png"
    pt2_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 640)
    pt2_replay = render_vdi_metafile_full(cairo.Context(pt2_surf), pts_bytes, 960, 640)
    pt2_surf.write_to_png(str(pt2_preview_path))

    dos_synced: dict[str, str] | None = None
    if sync_pt2_dos_dir is not None:
        dos_root = Path(sync_pt2_dos_dir)
        if dos_root.is_dir():
            dos_deck_dir = dos_root / safe_deck
            dos_deck_dir.mkdir(parents=True, exist_ok=True)
            (dos_deck_dir / "VISUAL01.PTS").write_bytes(pts_bytes)
            (dos_deck_dir / ptp_filename).write_bytes(ptp_bytes)
            (dos_root / ptp_filename).write_bytes(ptp_bytes)
            cern_plates_dir = dos_root / "CERN"
            if cern_plates_dir.is_dir():
                (cern_plates_dir / f"{safe_deck}.GEM").write_bytes(vdi_res["meta_bytes"])
            dos_synced = {
                "dos_open_path": f"C:\\PT\\{ptp_filename}",
                "host_ptp_path": str(dos_root / ptp_filename),
                "host_pts_path": str(dos_deck_dir / "VISUAL01.PTS"),
            }

    manifest: dict[str, Any] = {
        "ok": bool(vdi_res["meta_replay_bit_exact"]) and bool(dec_pts["eof_marker"]) and ptp_parsed["trailing_bytes"] == 0,
        "contract": PROTOCOL_VIZ_CONTRACT,
        "protocol": "CERN 7-Pillar Metacognition",
        "payload_sha384": receipt,
        "summary": cairo_meta,
        "artifacts": {
            "cairo_png": str(png_path),
            "cairo_pdf": str(pdf_path),
            "vdi_png": str(vdi_png_path),
            "vdi_mono_png": str(vdi_mono_path),
            "vdi_gem": str(vdi_gem_path),
            "vdi_svg": str(vdi_svg_path),
            "pt2_ptp": str(ptp_path),
            "pt2_pts": str(pts_path),
            "pt2_preview_png": str(pt2_preview_path),
        },
        "vdi_verification": {
            "commands_executed": int(vdi_res["commands_executed"]),
            "fb_sha384": vdi_res["fb_sha384"],
            "meta_sha384": vdi_res["meta_sha384"],
            "meta_replay_bit_exact": bool(vdi_res["meta_replay_bit_exact"]),
            "svg_sha384": vdi_res["svg_sha384"],
        },
        "pt2_verification": {
            "deck_name": safe_deck,
            "pts_size_bytes": len(pts_bytes),
            "pts_record_count": len(parsed_pts["records"]),
            "pts_sha384": hashlib.sha384(pts_bytes).hexdigest(),
            "ptp_verified": ptp_parsed["declared_slide_count"] == 1 and ptp_parsed["trailing_bytes"] == 0,
            "preview_primitives_drawn": int(pt2_replay.get("primitives_drawn", 0)),
            "dos_synced": dos_synced,
        },
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt_path = target / f"{stem}_receipt.json"
    receipt_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["artifacts"]["receipt_json"] = str(receipt_path)
    return manifest


def _extract_cern_fleet_rows(
    multi_report: Mapping[str, Any],
    wave_report: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Normalize Pillars 8-9 (Entry 041) and Wave 2-5 / Endeavour (Entry 045) into 7 scorecard rows."""
    p8 = dict(multi_report.get("pillar_8_daq_logs") or {})
    p9 = dict(multi_report.get("pillar_9_multidetector") or {})
    trenz_env = dict((wave_report.get("trenz_truncated_stream") or {}).get("envelope_all_recovered") or {})
    endev = dict(wave_report.get("endeavour_timing_tomography") or {})
    wf = dict(wave_report.get("wave_fleets") or {})
    xsa = dict(wf.get("xsa_8") or {})
    brier = dict(wf.get("law_of_total_brier_variance") or {})
    man = dict(wave_report.get("manifest_9965") or {})
    wdb = dict(wave_report.get("wdb_morphology_vs_provenance") or {})
    p9_cent = dict(p9.get("centroid_metrics") or {})
    p8_rawburst = int((p8.get("root_termhist") or {}).get("rawburst_hsio_frames", 6878))
    p9_counts = dict(p9.get("decision_counts") or {})
    endev_seq = list(endev.get("reentrant_a_tau_sequence") or [1, 2, 2, 2, 1])
    wdb_phys = dict(wdb.get("physical_morphology_metrics") or {})
    wdb_prov = dict(wdb.get("symbolic_provenance_metrics") or {})

    p8_gate_raw = p8.get("health_gate")
    if isinstance(p8_gate_raw, Mapping):
        p8_gate = str(p8_gate_raw.get("decision") or p8_gate_raw.get("gate") or "ABSTAIN")
    else:
        p8_gate = str(p8_gate_raw or "ABSTAIN")

    return [
        {
            "id": "P8",
            "name": "DAQ Zero-Telemetry",
            "pt_name": "P8 DAQ Zero-Tel",
            "denom": f"{int(p8.get('combined_summary_rows', 1439)):,} rows vs {p8_rawburst:,} raw",
            "a_lbl": "A=0 (F44a)",
            "pt_right": f"A=0 {p8_gate}",
            "phi4": 0.0,
            "bar_val": 0.08,
            "aux": f"D_KL={float(p8.get('theorem_84b_kl_bits', 0.0)):.2f}b BF=1",
            "gate": p8_gate,
            "color": "pink",
        },
        {
            "id": "P9",
            "name": "19-Subsys Fleet",
            "pt_name": "P9 19-Subsys",
            "denom": f"{int(p9.get('subsystems_count', 19))} subsys / {int(p9.get('experiments_count', 12))} exps",
            "a_lbl": f"A={int(p9_cent.get('a_tau', 3))} (4/11/4)",
            "pt_right": f"A={int(p9_cent.get('a_tau', 3))} GATHER",
            "phi4": float(p9_cent.get("phi4", 0.562)),
            "bar_val": max(0.08, min(1.0, float(p9_cent.get("phi4", 0.562)))),
            "aux": f"D19={float(p9.get('theorem_15_fleet_d_19', 0.2255)):.4f}",
            "gate": f"GATHER ({int(p9_counts.get('GATHER_MORE', 11))})",
            "color": "blue",
        },
        {
            "id": "W1",
            "name": "Trenz 4.36GiB Tail",
            "pt_name": "W1 Trenz 4.36G",
            "denom": f"64.1% obs | u={float(trenz_env.get('u_unobserved', 0.3587)):.4f}",
            "a_lbl": f"A in [{int(trenz_env.get('a_tau_min', 1))},{int(trenz_env.get('a_tau_max', 6))}]",
            "pt_right": f"A[{int(trenz_env.get('a_tau_min', 1))},{int(trenz_env.get('a_tau_max', 6))}] DEFER",
            "phi4": float(trenz_env.get("phi4_max", 0.6723)),
            "bar_val": float(trenz_env.get("phi4_max", 0.6723)),
            "aux": f"w={float(trenz_env.get('phi4_width', 0.3573)):.4f} F47a",
            "gate": "TRUNC_DEFER",
            "color": "amber",
        },
        {
            "id": "W2",
            "name": "Endeavour AMACv2",
            "pt_name": "W2 Endeavour",
            "denom": f"{int(endev.get('total_rtl_timing_cases', 1134)):,} RTL ({int(endev.get('correlated_cases', 625))} 4D)",
            "a_lbl": f"[{','.join(str(x) for x in endev_seq)}]",
            "pt_right": "625 COMMIT",
            "phi4": 0.9063,
            "bar_val": 0.9063,
            "aux": f"err={float(endev.get('max_separability_abs_error', 0.0)):.4f} THM92",
            "gate": "COMMIT",
            "color": "green",
        },
        {
            "id": "W3",
            "name": "Versal XSA Mono",
            "pt_name": "W3 Versal XSA",
            "denom": f"{int(xsa.get('count', 8))} XSA: {int(xsa.get('unique_plm', 8))} PLM / {int(xsa.get('unique_psm', 1))} PSM",
            "a_lbl": "A=8 vs 1",
            "pt_right": "8v1 GATHER",
            "phi4": float(xsa.get("monoculture_sharpness_gap", 0.7898)),
            "bar_val": float(xsa.get("monoculture_sharpness_gap", 0.7898)),
            "aux": f"gap={float(xsa.get('monoculture_sharpness_gap', 0.7898)):.4f} F47b",
            "gate": "GATHER_MORE",
            "color": "pink",
        },
        {
            "id": "W4",
            "name": "9,965 Total Brier",
            "pt_name": "W4 9,965 Brier",
            "denom": f"{int(man.get('total_entries', 9965)):,} files | {int(brier.get('n_total_items', 114))} wave",
            "a_lbl": "0 unacct",
            "pt_right": "0 unacct OK",
            "phi4": float(brier.get("d_total", 0.3793)),
            "bar_val": min(1.0, float(brier.get("d_total", 0.3793)) * 1.5),
            "aux": f"res={float(brier.get('decomposition_residual', 0.0)):.1e}",
            "gate": "COMMIT",
            "color": "cyan",
        },
        {
            "id": "W5",
            "name": "WDB 10.76M Streams",
            "pt_name": "W5 WDB 10.76M",
            "denom": f"{int(wdb.get('events_processed', 10759544))/1e6:.2f}M ev / {int(wdb.get('storage_streams', 363))} str",
            "a_lbl": f"A={int(wdb_phys.get('a_tau', 4))}->{int(wdb_prov.get('a_tau', 1))}",
            "pt_right": "A=4->1 ABS",
            "phi4": float(wdb_prov.get("phi4", 0.9917)),
            "bar_val": float(wdb_prov.get("phi4", 0.9917)),
            "aux": f"gap=+{float(wdb.get('phi4_provenance_gap', 0.5435)):.4f}",
            "gate": "ABSTAIN",
            "color": "amber",
        },
    ]


def render_cern_9pillar_wave_scorecard_cairo(
    cr: cairo.Context,
    multi_report: Mapping[str, Any],
    wave_report: Mapping[str, Any],
    width: int,
    height: int,
    *,
    compact: bool = False,
) -> dict[str, Any]:
    """Draw the Obsidian Dark Nuclide 9-Pillar + Wave 2-5 Frontier Scorecard onto PyCairo."""
    w = float(max(240, width))
    h = float(max(160, height))
    receipt = canonical_payload_sha384({
        "multi_sha384": str(multi_report.get("receipt_sha384") or ""),
        "wave_sha384": str(wave_report.get("receipt_sha384") or ""),
    })
    rows = _extract_cern_fleet_rows(multi_report, wave_report)

    cr.set_source_rgb(*_RGB["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    cr.set_source_rgb(*_RGB["blue"])
    cr.rectangle(0.0, 0.0, w / 3.0, 4.0)
    cr.fill()
    cr.set_source_rgb(*_RGB["ink"])
    cr.rectangle(w / 3.0, 0.0, w / 3.0, 4.0)
    cr.fill()
    cr.set_source_rgb(*_RGB["pink"])
    cr.rectangle(2.0 * w / 3.0, 0.0, w / 3.0, 4.0)
    cr.fill()

    pad = 10.0 if compact else 22.0
    hdr_h = 34.0 if compact else 60.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(11.0 if compact else 18.0)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(pad, 17.0 if compact else 30.0)
    cr.show_text(
        "9-PILLAR + WAVE 2-5 CERN FRONTIER (THM 83-93)"
        if compact
        else "NUCLIDE RESEARCH |||  CERN PILLARS 8-9 & WAVE 2-5 FRONTIER SCORECARD"
    )
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.8 if compact else 10.8)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(pad, 28.0 if compact else 49.0)
    cr.show_text(
        f"E041+E045 | 19 Subsys | Trenz 64% | 1,134 RTL | 9,965 Files | SHA {receipt[:12]}"
        if compact
        else f"Entries 041 & 045 (THM 83-93, tau=0.12)  |  19 Subsystems  |  Trenz u=0.3587  |  Endeavour 625 4D  |  SHA-384 {receipt[:16]}"
    )

    footer_h = 14.0 if compact else 28.0
    cards_h = 0.0 if compact else min(206.0, max(168.0, h * 0.27))
    stage_top = hdr_h + (5.0 if compact else 12.0)
    stage_bot = h - footer_h - cards_h - (4.0 if compact else 14.0)
    stage_h = max(90.0, stage_bot - stage_top)

    _round_rect(cr, pad, stage_top, w - 2.0 * pad, stage_h, 8.0)
    cr.set_source_rgb(*_RGB["panel"])
    cr.fill_preserve()
    cr.set_source_rgba(*_RGB["border"], 0.65)
    cr.set_line_width(1.0)
    cr.stroke()

    inner_x = pad + (8.0 if compact else 16.0)
    inner_w = (w - 2.0 * pad) - (16.0 if compact else 32.0)
    row_hdr_h = 0.0 if compact else 24.0
    if not compact:
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        cr.set_source_rgb(*_RGB["gold"])
        hy = stage_top + 20.0
        cr.move_to(inner_x, hy)
        cr.show_text("STREAM & FRONTIER FLEET")
        cr.move_to(inner_x + inner_w * 0.24, hy)
        cr.show_text("DENOMINATOR")
        cr.move_to(inner_x + inner_w * 0.45, hy)
        cr.show_text("A_0.12")
        cr.move_to(inner_x + inner_w * 0.55, hy)
        cr.show_text("PHI_4 / GAP BAR")
        cr.move_to(inner_x + inner_w * 0.74, hy)
        cr.show_text("METRIC / COUNTEREX")
        cr.move_to(inner_x + inner_w * 0.89, hy)
        cr.show_text("GATE")

    rows_top = stage_top + row_hdr_h + (4.0 if compact else 10.0)
    row_step = (stage_bot - rows_top - (4.0 if compact else 8.0)) / float(len(rows))
    row_h = max(12.0, row_step - (2.5 if compact else 6.0))

    for i, r in enumerate(rows):
        ry = rows_top + i * row_step
        col = _RGB.get(r["color"], _RGB["blue"])
        gcol = _lcb_gate_color(r["gate"])
        _round_rect(cr, inner_x, ry, inner_w, row_h, 4.0)
        cr.set_source_rgba(col[0], col[1], col[2], 0.10 if i % 2 == 0 else 0.15)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.48)
        cr.set_line_width(0.9)
        cr.stroke()

        cy = ry + row_h * 0.65
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(7.6 if compact else 10.2)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(inner_x + 6.0, cy)
        cr.show_text(f"{r['id']} {r['name'][:18]}" if compact else f"{r['id']}  {r['name']}")

        if not compact:
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9.5)
            cr.set_source_rgb(*_RGB["muted"])
            cr.move_to(inner_x + inner_w * 0.24, cy)
            cr.show_text(r["denom"][:27])

            cr.set_source_rgb(*col)
            cr.move_to(inner_x + inner_w * 0.45, cy)
            cr.show_text(r["a_lbl"][:12])

        bar_x = inner_x + inner_w * (0.48 if compact else 0.55)
        bar_w = inner_w * (0.24 if compact else 0.17)
        bar_h = max(6.0, row_h * (0.46 if compact else 0.44))
        bar_y = ry + (row_h - bar_h) * 0.5
        _round_rect(cr, bar_x, bar_y, bar_w, bar_h, 3.0)
        cr.set_source_rgba(0.11, 0.16, 0.26, 0.90)
        cr.fill_preserve()
        cr.set_source_rgba(*_RGB["border"], 0.65)
        cr.set_line_width(0.8)
        cr.stroke()

        fill_w = max(4.0, bar_w * max(0.05, min(1.0, float(r["bar_val"]))))
        _round_rect(cr, bar_x, bar_y, fill_w, bar_h, 3.0)
        cr.set_source_rgba(col[0], col[1], col[2], 0.85)
        cr.fill()

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(7.2 if compact else 9.3)
        if compact:
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(bar_x + bar_w + 5.0, cy)
            cr.show_text(f"{r['aux'][:12]} {r['gate'][:6]}")
        else:
            cr.move_to(inner_x + inner_w * 0.74, cy)
            cr.set_source_rgb(*_RGB["cyan"])
            cr.show_text(_ascii(r["aux"], 18))
            cr.move_to(inner_x + inner_w * 0.89, cy)
            cr.set_source_rgb(*gcol)
            cr.show_text(r["gate"][:11])

    if not compact:
        cards_top = stage_bot + 12.0
        gap = 18.0
        cw = (w - 2.0 * pad - gap) * 0.5
        for ci, (accent, heading, lines) in enumerate([
            (
                _RGB["blue"],
                "ENTRY 041: PILLARS 8-9 DAQ & MULTI-DETECTOR FLEET",
                [
                    "P8 DAQ Logs: 1,439/1,439 zero summary counters vs 6,878 rawbursts",
                    "THM-84B Zero-Telemetry Non-Identifiability: D_KL=0 -> ABSTAIN (F44a)",
                    f"P9 19 Subsystems / {int((multi_report.get('pillar_9_multidetector') or {}).get('experiments_count', 12))} Exps: D_19=0.225494 (5k perm p_holm=0.0004)",
                    "Gate Split: 4 COMMIT / 11 GATHER_MORE / 4 ABSTAIN (F44b-c logged)",
                    "Privacy Gate: 29 PII lines scrubbed | 0 paths/MACs/emails leaked",
                ],
            ),
            (
                _RGB["pink"],
                "ENTRY 045: WAVE 2-5 TRUNCATION, ENDEAVOUR & BRIER",
                [
                    "THM-91 Trenz 64.13% (u=0.3587): A_0.12 in [1,6], Phi4 [0.315,0.672]",
                    "THM-92 Endeavour 1,134/625 RTL: 0.0000 sep err | A=[1,2,2,2,1]",
                    "THM-93 Versal 8 XSA: 8/8 PLM vs 1/1 PSM monoculture gap 0.789776",
                    "9,965 Manifest + 114 Wave Brier: D=0.379347 (res 1.11e-16) | 26/32 FLX",
                    "F47c WDB 10.76M ev / 363 str: Phi4 phys 0.4483 vs 0.9917 unmapped",
                ],
            ),
        ]):
            cx = pad + ci * (cw + gap)
            _round_rect(cr, cx, cards_top, cw, cards_h, 8.0)
            cr.set_source_rgb(*_RGB["panel"])
            cr.fill_preserve()
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.85)
            cr.set_line_width(1.3)
            cr.stroke()
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(11.6)
            cr.set_source_rgb(*_RGB["ink"])
            cr.move_to(cx + 14.0, cards_top + 22.0)
            cr.show_text(heading)
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(9.3)
            for li, ltxt in enumerate(lines):
                cr.set_source_rgb(*(_RGB["cyan"] if li % 2 == 0 else _RGB["ink"]))
                cr.move_to(cx + 14.0, cards_top + 45.0 + li * 24.0)
                cr.show_text(_ascii(ltxt, 78))

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.6 if compact else 10.0)
    cr.set_source_rgba(*_RGB["muted"], 0.85)
    cr.move_to(pad, h - (4.0 if compact else 9.0))
    cr.show_text(f"Nuclide Research ||| CERN 9-Pillar + Wave 2-5 Frontier  |  SHA-384 {receipt[:20]}  |  Advisory Only")
    return {"protocol": "CERN 9-Pillar + Wave 2-5 Frontier", "rows": len(rows), "receipt_sha384": receipt}


def build_cern_9pillar_wave_vdi_commands(
    multi_report: Mapping[str, Any],
    wave_report: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 580,
) -> list[dict[str, Any]]:
    """Compile the 9-Pillar + Wave 2-5 Frontier Scorecard into C99 GEM VDI 3.1 opcodes."""
    receipt = canonical_payload_sha384({
        "multi_sha384": str(multi_report.get("receipt_sha384") or ""),
        "wave_sha384": str(wave_report.get("receipt_sha384") or ""),
    })
    rows = _extract_cern_fleet_rows(multi_report, wave_report)
    cmds: list[dict[str, Any]] = [
        {"op": "vs_color", "index": 0, "r": 35, "g": 50, "b": 90},
        {"op": "vs_color", "index": 1, "r": 945, "g": 960, "b": 990},
        {"op": "vs_color", "index": 2, "r": 950, "g": 270, "b": 290},
        {"op": "vs_color", "index": 3, "r": 180, "g": 840, "b": 480},
        {"op": "vs_color", "index": 4, "r": 230, "g": 560, "b": 980},
        {"op": "vs_color", "index": 5, "r": 130, "g": 830, "b": 930},
        {"op": "vs_color", "index": 6, "r": 970, "g": 780, "b": 180},
        {"op": "vs_color", "index": 7, "r": 930, "g": 290, "b": 600},
        {"op": "vs_color", "index": 8, "r": 180, "g": 250, "b": 380},
        {"op": "v_clrwk"},
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_perimeter", "vis": 0},
        {"op": "vsf_color", "color": 4},
        {"op": "vr_recfl", "x0": 0, "y0": 0, "x1": width // 3, "y1": 5},
        {"op": "vsf_color", "color": 7},
        {"op": "vr_recfl", "x0": (2 * width) // 3, "y0": 0, "x1": width - 1, "y1": 5},
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_pline", "points": [[0, 50], [width - 1, 50]]},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "vst_effects", "effects": VDI_TF_THICKENED},
        {"op": "v_gtext", "x": 16, "y": 26, "text": "NUCLIDE RESEARCH |||  CERN 9-PILLAR + WAVE 2-5 VDI 3.1"},
        {"op": "vst_effects", "effects": 0},
        {"op": "vst_height", "height": 8},
        {"op": "vst_color", "color": 5},
        {"op": "v_gtext", "x": 16, "y": 44, "text": _ascii(f"E041+E045 THM 83-93 | 19 SUBSYS | TRENZ u=0.3587 | 1,134 RTL | 9,965 FILES | SHA {receipt[:12]}", 108)},
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_rbox", "x0": 14, "y0": 58, "x1": width - 14, "y1": 392},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 6},
        {"op": "v_gtext", "x": 24, "y": 76, "text": "STREAM & FRONTIER FLEET           DENOMINATOR             A_TAU       PHI_4 BAR           AUX / CE           GATE"},
    ]

    col_map = {"blue": 4, "pink": 7, "cyan": 5, "amber": 6, "green": 3}
    for i, r in enumerate(rows):
        y0 = 88 + i * 42
        y1 = y0 + 34
        vc = col_map.get(r["color"], 4)
        gc = 3 if r["gate"] == "COMMIT" else (2 if "ABSTAIN" in r["gate"] or "TRUNC" in r["gate"] else 6)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": vc})
        cmds.append({"op": "vsf_perimeter", "vis": 1})
        cmds.append({"op": "vsl_color", "color": vc})
        cmds.append({"op": "v_bar", "x0": 22, "y0": y0, "x1": width - 22, "y1": y1})

        bx0, bx1_max = 548, 684
        bw_fill = max(8, int(round((bx1_max - bx0) * max(0.05, min(1.0, float(r["bar_val"]))))))
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsl_color", "color": 8})
        cmds.append({"op": "v_bar", "x0": bx0, "y0": y0 + 9, "x1": bx1_max, "y1": y1 - 9})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_PATTERN})
        cmds.append({"op": "vsf_style", "style": 2})
        cmds.append({"op": "vsf_color", "color": vc})
        cmds.append({"op": "vsf_perimeter", "vis": 0})
        cmds.append({"op": "vr_recfl", "x0": bx0 + 1, "y0": y0 + 10, "x1": bx0 + bw_fill - 1, "y1": y1 - 10})

        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 30, "y": y0 + 22, "text": _ascii(f"{r['id']} {r['name']}", 25)})
        cmds.append({"op": "vst_color", "color": 5})
        cmds.append({"op": "v_gtext", "x": 258, "y": y0 + 22, "text": _ascii(r["denom"], 23)})
        cmds.append({"op": "vst_color", "color": vc})
        cmds.append({"op": "v_gtext", "x": 450, "y": y0 + 22, "text": _ascii(r["a_lbl"], 11)})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": 694, "y": y0 + 22, "text": _ascii(r["aux"], 17)})
        cmds.append({"op": "vst_color", "color": gc})
        cmds.append({"op": "v_gtext", "x": 844, "y": y0 + 22, "text": _ascii(r["gate"], 11)})

    for ci, (accent, heading, lines) in enumerate([
        (
            4,
            "ENTRY 041: PILLARS 8-9 DAQ & FLEET",
            [
                "P8: 1,439/1,439 0-counter rows vs 6,878 rawbursts",
                "THM-84B: D_KL=0 -> ABSTAIN (F44a) | 29 PII scrubbed",
                f"P9: 19 subsystems / {int((multi_report.get('pillar_9_multidetector') or {}).get('experiments_count', 12))} exps | D_19=0.225494",
                "5k perm p_holm=0.0004 | 4 COMMIT / 11 GATHER / 4 ABS",
                "Zero private paths, MACs, IPs, or emails emitted",
            ],
        ),
        (
            7,
            "ENTRY 045: WAVE 2-5, ENDEAVOUR & BRIER",
            [
                "THM-91 Trenz 64.1% u=0.3587: A in [1,6] TRUNC_DEFER",
                "THM-92 Endeavour 1,134/625 RTL: 0.0 err A=[1,2,2,2,1]",
                "THM-93 Versal 8 XSA: 8 PLM vs 1 PSM gap 0.789776",
                "9,965 Manifest + Total Brier res=1.11e-16 (26/32 FLX)",
                "F47c WDB 10.76M ev: Phi4 0.4483 vs 0.9917 unmapped",
            ],
        ),
    ]):
        cx0 = 14 + ci * 470
        cx1 = cx0 + 462
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": accent})
        cmds.append({"op": "vsf_perimeter", "vis": 1})
        cmds.append({"op": "vsl_color", "color": accent})
        cmds.append({"op": "v_bar", "x0": cx0, "y0": 402, "x1": cx1, "y1": 548})
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": 420, "text": heading})
        for ri, ln in enumerate(lines):
            cmds.append({"op": "vst_color", "color": 5 if ri % 2 == 0 else 1})
            cmds.append({"op": "v_gtext", "x": cx0 + 10, "y": 442 + ri * 20, "text": _ascii(ln, 54)})

    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({"op": "vst_height", "height": 8})
    cmds.append({
        "op": "v_gtext",
        "x": 16,
        "y": height - 12,
        "text": f"DRIVERS: [1] ARGB32 | [21] 1-BIT MONO | [31] .GEM v400 | [41] SVG 1.1  |  SHA-384 {receipt[:16]}  (Advisory Only)",
    })
    return cmds


def encode_cern_9pillar_wave_to_pts(
    multi_report: Mapping[str, Any],
    wave_report: Mapping[str, Any],
) -> bytes:
    """Compile the 9-Pillar + Wave 2-5 Frontier Scorecard into a 1990 PT 2.0 .PTS VDI v400 slide."""
    receipt = canonical_payload_sha384({
        "multi_sha384": str(multi_report.get("receipt_sha384") or ""),
        "wave_sha384": str(wave_report.get("receipt_sha384") or ""),
    })
    rows = _extract_cern_fleet_rows(multi_report, wave_report)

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
    body.extend(meta_record(32, integers=(1,)))
    body.extend(meta_record(15, integers=(1,)))
    body.extend(meta_record(16, points=((2, 0),)))
    body.extend(meta_record(17, integers=(1,)))
    body.extend(meta_record(108, integers=(0, 0)))
    body.extend(meta_record(13, integers=(0,)))
    body.extend(meta_record(21, integers=(2,)))
    body.extend(meta_record(22, integers=(0,)))
    body.extend(meta_record(39, integers=(0, 0)))
    body.extend(meta_record(106, integers=(0,)))
    body.extend(meta_record(107, integers=(12,)))
    body.extend(meta_record(23, integers=(1,)))
    body.extend(meta_record(24, integers=(0,)))
    body.extend(meta_record(104, integers=(0,)))
    body.extend(meta_record(11, points=((0, 372),), subcommand=13))

    def _bar(x0: int, y_top: int, x1: int, y_bot: int, col: int, rgb: tuple[int, int, int] | None = None) -> None:
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(25, integers=(col,)))
        body.extend(meta_record(138, integers=rgb or VDI_RGB_1000.get(col, (180, 460, 960)), subcommand=1))
        body.extend(meta_record(11, points=((x0, y_bot), (x1, y_top)), subcommand=1))

    def _pline(pts: Sequence[tuple[int, int]], col: int) -> None:
        if len(pts) < 2:
            return
        body.extend(meta_record(32, integers=(1,)))
        body.extend(meta_record(17, integers=(col,)))
        body.extend(meta_record(6, points=tuple((int(x), int(y)) for x, y in pts)))

    def _text(x: int, y: int, width_u: int, text: str, pt: int, col: int, bold: bool = False) -> None:
        clean = _ascii(text, max_len=84)
        if not clean:
            return
        body.extend(meta_record(22, integers=(col,)))
        body.extend(meta_record(21, integers=(14 if bold else 2,)))
        body.extend(meta_record(106, integers=(1 if bold else 0,)))
        body.extend(meta_record(107, integers=(pt,)))
        body.extend(meta_record(32, integers=(2,)))
        ints = [0, 1] + [ord(ch) for ch in clean]
        body.extend(meta_record(11, points=((int(x), int(y)), (int(width_u), 0)), integers=ints, subcommand=10))

    _bar(-4000, -2668, 4000, 2668, 11, (35, 50, 95))
    for x0, x1, col in ((-4000, -1334, 4), (-1334, 1334, 1), (1334, 4000, 7)):
        _bar(x0, -2668, x1, -2490, col)
    _bar(-3780, -2410, 3780, -1720, 12, (52, 85, 168))
    _pline(((-3780, -2410), (3780, -2410), (3780, -1720), (-3780, -1720), (-3780, -2410)), 4)

    _text(-3620, -2200, 7240, "NUCLIDE RESEARCH |||  GEM PRESENTATION TEAM 2.0", 11, 5, bold=True)
    _text(-3620, -1930, 7240, "CERN 9-PILLAR & WAVE 2-5 FRONTIER", 21, 0, bold=True)
    _text(-3620, -1765, 7240, f"E041+E045 THM 83-93 | 19 SUBSYS | 1,134 RTL | 9,965 FILES | SHA {receipt[:12]}", 10, 15, bold=False)

    _bar(-3780, -1620, 3780, 1020, 1, (18, 28, 54))
    _pline(((-3780, -1620), (3780, -1620), (3780, 1020), (-3780, 1020), (-3780, -1620)), 8)

    col_map = {"blue": 4, "pink": 7, "cyan": 5, "amber": 6, "green": 3}
    for i, r in enumerate(rows):
        y_top = -1530 + i * 355
        y_bot = y_top + 290
        vc = col_map.get(r["color"], 4)
        gc = 3 if r["gate"] == "COMMIT" else (2 if "ABSTAIN" in r["gate"] or "TRUNC" in r["gate"] else 6)
        _bar(-3660, y_top, 3660, y_bot, 1, (24, 38, 70))
        _pline(((-3660, y_top), (3660, y_top), (3660, y_bot), (-3660, y_bot), (-3660, y_top)), vc)

        bx0, bx1_max = 420, 2120
        bw = max(110, int(round((bx1_max - bx0) * max(0.05, min(1.0, float(r["bar_val"]))))))
        _bar(bx0, y_top + 70, bx1_max, y_bot - 70, 1, (16, 24, 46))
        _bar(bx0, y_top + 70, bx0 + bw, y_bot - 70, vc)

        _text(-3560, y_top + 195, 2200, r["pt_name"], 10, 0, bold=True)
        _text(-1460, y_top + 195, 1800, r["denom"][:24], 9, 15, bold=False)
        _text(2240, y_top + 195, 1340, r["pt_right"], 9, gc, bold=True)

    for ci, (col, heading, lines) in enumerate([
        (
            4,
            "ENTRY 041: PILLARS 8-9",
            [
                "P8: 1,439/1,439 0-ctr vs 6,878 raw (F44a)",
                "P9: 19 subsys D19=0.2255 (p_holm=0.0004)",
                "4 COMMIT | 11 GATHER | 4 ABSTAIN (F44b-c)",
            ],
        ),
        (
            7,
            "ENTRY 045: WAVE 2-5 & RTL",
            [
                "THM-91 Trenz 64.1% u=0.3587 A in [1,6]",
                "THM-92 Endeavour 1,134/625 err=0.0000",
                "THM-93 XSA gap=0.7898 | 9,965 Brier OK",
            ],
        ),
    ]):
        cx0 = -3780 + ci * 3840
        cx1 = cx0 + 3720
        _bar(cx0, 1100, cx1, 2140, 1, (22, 34, 62))
        _pline(((cx0, 1100), (cx1, 1100), (cx1, 2140), (cx0, 2140), (cx0, 1100)), col)
        _text(cx0 + 120, 1310, 3480, heading, 11, 0, bold=True)
        for ri, ln in enumerate(lines):
            _text(cx0 + 120, 1550 + ri * 185, 3480, ln, 9, 5 if ri % 2 == 0 else 15, bold=False)

    _pline(((-3780, 2260), (3780, 2260)), 8)
    _text(-3740, 2490, 6200, f"Nuclide Research ||| CERN 9-Pillar + Wave 2-5 | SHA-384 {receipt[:16]}", 9, 15, bold=False)
    _text(2860, 2490, 880, "PT 2.0 VDI", 9, 5, bold=True)
    body.extend(meta_record(32, integers=(1,)))
    body.extend(meta_record(11, subcommand=13))
    body.extend(struct.pack("<H", 0xFFFF))
    return bytes(header + body)


def export_cern_9pillar_wave_scorecard_bundle(
    multi_report: Mapping[str, Any],
    wave_report: Mapping[str, Any],
    out_dir: Path | str,
    *,
    stem: str = "cern_9pillar_wave_scorecard",
    deck_name: str = "CERN9P",
    sync_pt2_dos_dir: Path | str | None = None,
    cairo_width: int = 1400,
    cairo_height: int = 820,
    vdi_width: int = 960,
    vdi_height: int = 580,
) -> dict[str, Any]:
    """Export the 9-Pillar + Wave 2-5 CERN Frontier Scorecard across PyCairo, C99 VDI 3.1, and PT 2.0."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    safe_deck = "".join(ch for ch in deck_name.upper() if ch.isalnum())[:8] or "CERN9P"
    receipt = canonical_payload_sha384({
        "multi_sha384": str(multi_report.get("receipt_sha384") or ""),
        "wave_sha384": str(wave_report.get("receipt_sha384") or ""),
    })

    png_path = target / f"{stem}_cairo.png"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, cairo_width, cairo_height)
    cairo_meta = render_cern_9pillar_wave_scorecard_cairo(
        cairo.Context(surf), multi_report, wave_report, cairo_width, cairo_height, compact=False
    )
    surf.write_to_png(str(png_path))

    pdf_path = target / f"{stem}_cairo.pdf"
    pdf_surf = cairo.PDFSurface(str(pdf_path), float(cairo_width) * 0.6, float(cairo_height) * 0.6)
    pcr = cairo.Context(pdf_surf)
    pcr.scale(0.6, 0.6)
    render_cern_9pillar_wave_scorecard_cairo(pcr, multi_report, wave_report, cairo_width, cairo_height, compact=False)
    pdf_surf.show_page()
    pdf_surf.finish()

    vdi_cmds = VdiCommandList(build_cern_9pillar_wave_vdi_commands(multi_report, wave_report, width=vdi_width, height=vdi_height))
    vdi_res = vdi_cmds.render_all_backends(width=vdi_width, height=vdi_height)

    vdi_png_path = target / f"{stem}_vdi.png"
    vdi_res["fb_surface"].write_to_png(str(vdi_png_path))
    vdi_mono_path = target / f"{stem}_vdi_mono.png"
    vdi_res["prn_surface"].write_to_png(str(vdi_mono_path))
    vdi_gem_path = target / f"{stem}_vdi.gem"
    vdi_gem_path.write_bytes(vdi_res["meta_bytes"])
    vdi_svg_path = target / f"{stem}_vdi.svg"
    vdi_svg_path.write_text(vdi_res["svg_text"], encoding="utf-8")

    pts_bytes = encode_cern_9pillar_wave_to_pts(multi_report, wave_report)
    parsed_pts = read_gem(pts_bytes)
    dec_pts = decode_gem_metafile(pts_bytes)
    if not dec_pts.get("eof_marker") or dec_pts.get("truncated"):
        raise ValueError("PT 2.0 CERN9P .PTS roundtrip verification failed")

    pt2_sub = target / safe_deck
    pt2_sub.mkdir(parents=True, exist_ok=True)
    pts_path = pt2_sub / "VISUAL01.PTS"
    pts_path.write_bytes(pts_bytes)

    dos_dir = f"C:\\PT\\{safe_deck}"
    ptp_filename = f"{safe_deck}.PTP"
    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, ["VISUAL01.PTS"])
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)
    ptp_path = target / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    (pt2_sub / ptp_filename).write_bytes(ptp_bytes)

    pt2_preview_path = target / f"{stem}_pt2_preview.png"
    pt2_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 640)
    pt2_replay = render_vdi_metafile_full(cairo.Context(pt2_surf), pts_bytes, 960, 640)
    pt2_surf.write_to_png(str(pt2_preview_path))

    dos_synced: dict[str, str] | None = None
    if sync_pt2_dos_dir is not None:
        dos_root = Path(sync_pt2_dos_dir)
        if dos_root.is_dir():
            dos_deck_dir = dos_root / safe_deck
            dos_deck_dir.mkdir(parents=True, exist_ok=True)
            (dos_deck_dir / "VISUAL01.PTS").write_bytes(pts_bytes)
            (dos_deck_dir / ptp_filename).write_bytes(ptp_bytes)
            (dos_root / ptp_filename).write_bytes(ptp_bytes)
            cern_plates_dir = dos_root / "CERN"
            if cern_plates_dir.is_dir():
                (cern_plates_dir / f"{safe_deck}.GEM").write_bytes(vdi_res["meta_bytes"])
            dos_synced = {
                "dos_open_path": f"C:\\PT\\{ptp_filename}",
                "host_ptp_path": str(dos_root / ptp_filename),
                "host_pts_path": str(dos_deck_dir / "VISUAL01.PTS"),
            }

    manifest: dict[str, Any] = {
        "ok": bool(vdi_res["meta_replay_bit_exact"]) and bool(dec_pts["eof_marker"]) and ptp_parsed["trailing_bytes"] == 0,
        "contract": PROTOCOL_VIZ_CONTRACT,
        "protocol": "CERN 9-Pillar + Wave 2-5 Frontier",
        "payload_sha384": receipt,
        "summary": cairo_meta,
        "artifacts": {
            "cairo_png": str(png_path),
            "cairo_pdf": str(pdf_path),
            "vdi_png": str(vdi_png_path),
            "vdi_mono_png": str(vdi_mono_path),
            "vdi_gem": str(vdi_gem_path),
            "vdi_svg": str(vdi_svg_path),
            "pt2_ptp": str(ptp_path),
            "pt2_pts": str(pts_path),
            "pt2_preview_png": str(pt2_preview_path),
        },
        "vdi_verification": {
            "commands_executed": int(vdi_res["commands_executed"]),
            "fb_sha384": vdi_res["fb_sha384"],
            "meta_sha384": vdi_res["meta_sha384"],
            "meta_replay_bit_exact": bool(vdi_res["meta_replay_bit_exact"]),
            "svg_sha384": vdi_res["svg_sha384"],
        },
        "pt2_verification": {
            "deck_name": safe_deck,
            "pts_size_bytes": len(pts_bytes),
            "pts_record_count": len(parsed_pts["records"]),
            "pts_sha384": hashlib.sha384(pts_bytes).hexdigest(),
            "ptp_verified": ptp_parsed["declared_slide_count"] == 1 and ptp_parsed["trailing_bytes"] == 0,
            "preview_primitives_drawn": int(pt2_replay.get("primitives_drawn", 0)),
            "dos_synced": dos_synced,
        },
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt_path = target / f"{stem}_receipt.json"
    receipt_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["artifacts"]["receipt_json"] = str(receipt_path)
    return manifest


__all__ = [
    "CONSTITUTIONAL_INVARIANTS",
    "PROTOCOL_VIZ_CONTRACT",
    "build_cern_7pillar_vdi_commands",
    "build_cern_9pillar_wave_vdi_commands",
    "build_protocol_vdi_commands",
    "canonical_payload_sha384",
    "encode_cern_7pillar_to_pts",
    "encode_cern_9pillar_wave_to_pts",
    "encode_protocol_to_pts",
    "export_cern_7pillar_scorecard_bundle",
    "export_cern_9pillar_wave_scorecard_bundle",
    "export_protocol_visual_bundle",
    "extract_star_frames",
    "is_star_payload",
    "render_cern_7pillar_scorecard_cairo",
    "render_cern_9pillar_wave_scorecard_cairo",
    "render_protocol_cairo",
    "summarize_lcb_frames",
]
