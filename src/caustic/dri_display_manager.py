"""Pillar 11B: Clean-Room Digital Research Display Manager (Declarative `.gemform.json` Forms).

Separates screen layouts, field attributes, provenance tags, and input validation
from application logic so identical form specifications render consistently across:
  1. Device-independent 80x25 ANSI terminal buffers (`render_ansi`)
  2. Pillar 10 3-plane FlexOS VFRAME consoles (`render_to_vframe` via `vframe_alter`
     with `PCP_CHAR | PCP_ATTR | PCP_EXT` preserving `taint_tag` & `field_name`)
  3. Theme-neutral GTK3 desktop widgets (`build_gtk_form_widget`, lazy/headless-safe)

Includes SHA-384 tamper-evident `.gemform.json` serialization and 4 built-in catalog
forms (`SYSTAT_FILTER_FORM`, `ACCESS_QUERY_FORM`, `CDOS_XIOS_PROFILE_FORM`,
`SID_PASSPOINT_FORM`).

Constitutional invariants enforced: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import json
import math
import pathlib
from dataclasses import dataclass
from enum import IntFlag
from typing import Any, Callable, Mapping

from .ccpm_kernel import (
    PCP_ATTR,
    PCP_CHAR,
    PCP_EXT,
    VirtualConsoleManager,
    canonical_sha384,
    constitutional_metadata,
)

DISPLAY_MANAGER_CONTRACT = "gem-dri-display-manager/v1.0"

# Strictly theme-neutral CSS (zero hardcoded surface hexes, zero background-color)
DISPLAY_MANAGER_CSS: str = """
.gem-form-root {
    padding: 8px 10px;
}
.gem-form-title {
    font-weight: 600;
    font-size: 13px;
    padding-bottom: 4px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.16);
}
.gem-form-row {
    padding: 2px 0px;
}
.gem-form-label {
    font-size: 12px;
    opacity: 0.88;
}
.gem-form-entry {
    font-family: monospace;
    font-size: 12px;
    border-radius: 5px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
    padding: 3px 6px;
}
.gem-form-status {
    font-family: monospace;
    font-size: 11px;
    opacity: 0.85;
}
.gem-form-submit {
    padding: 4px 12px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.24);
    background: alpha(@theme_fg_color, 0.08);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
"""


class FieldAttr(IntFlag):
    """Digital Research Display Manager field presentation & validation flags."""

    NORMAL = 0x00
    BLINK = 0x01
    INVERSE = 0x02
    UNDERLINE = 0x04
    HALF_INTENSITY = 0x08
    READONLY = 0x10
    REQUIRED = 0x20


def _field_attr_to_vframe_byte(attr: FieldAttr) -> int:
    """Map FieldAttr flags to a classic 8-bit MDA/VGA attribute byte."""
    byte = 0x07
    if attr & FieldAttr.INVERSE:
        byte = 0x70
    elif attr & FieldAttr.UNDERLINE:
        byte = 0x01
    elif attr & FieldAttr.HALF_INTENSITY:
        byte = 0x08
    if attr & FieldAttr.BLINK:
        byte |= 0x80
    return byte & 0xFF


def _field_attr_to_sgr(attr: FieldAttr) -> str:
    codes: list[str] = []
    if attr & FieldAttr.BLINK:
        codes.append("5")
    if attr & FieldAttr.INVERSE:
        codes.append("7")
    if attr & FieldAttr.UNDERLINE:
        codes.append("4")
    if attr & FieldAttr.HALF_INTENSITY:
        codes.append("2")
    return f"\x1b[{';'.join(codes)}m" if codes else ""


@dataclass(frozen=True)
class ScreenField:
    """Declarative field specification inside a Display Manager form."""

    name: str
    label: str
    row: int
    col: int
    width: int
    field_type: str = "str"  # str | int | float | bool | choice | hex
    attr: FieldAttr = FieldAttr.NORMAL
    default: Any = ""
    min_val: float | None = None
    max_val: float | None = None
    choices: tuple[str, ...] = ()
    taint_tag: str = "CLEAN"
    help_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "row": int(self.row),
            "col": int(self.col),
            "width": int(self.width),
            "field_type": self.field_type,
            "attr": int(self.attr),
            "default": self.default,
            "min_val": self.min_val,
            "max_val": self.max_val,
            "choices": list(self.choices),
            "taint_tag": self.taint_tag,
            "help_text": self.help_text,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ScreenField":
        return cls(
            name=str(data["name"]),
            label=str(data.get("label", data["name"])),
            row=int(data["row"]),
            col=int(data["col"]),
            width=max(1, int(data["width"])),
            field_type=str(data.get("field_type", "str")),
            attr=FieldAttr(int(data.get("attr", 0))),
            default=data.get("default", ""),
            min_val=data.get("min_val"),
            max_val=data.get("max_val"),
            choices=tuple(str(c) for c in data.get("choices", ())),
            taint_tag=str(data.get("taint_tag", "CLEAN")),
            help_text=str(data.get("help_text", "")),
        )


@dataclass(frozen=True)
class ScreenForm:
    """Declarative 80x25 Display Manager screen definition (`.gemform.json`)."""

    form_id: str
    title: str
    fields: tuple[ScreenField, ...] = ()
    rows: int = 25
    cols: int = 80
    description: str = ""
    schema_version: str = "gemform/v1.0"

    def _canonical_body(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "form_id": self.form_id,
            "title": self.title,
            "description": self.description,
            "rows": int(self.rows),
            "cols": int(self.cols),
            "fields": [f.to_dict() for f in self.fields],
            "constitutional": constitutional_metadata(),
        }

    def sha384_seal(self) -> str:
        return canonical_sha384(self._canonical_body())

    def to_dict(self) -> dict[str, Any]:
        body = self._canonical_body()
        body["sha384"] = canonical_sha384(body)
        return body

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, verify_seal: bool = True) -> "ScreenForm":
        form = cls(
            form_id=str(data["form_id"]),
            title=str(data["title"]),
            fields=tuple(ScreenField.from_dict(f) for f in data.get("fields", ())),
            rows=int(data.get("rows", 25)),
            cols=int(data.get("cols", 80)),
            description=str(data.get("description", "")),
            schema_version=str(data.get("schema_version", "gemform/v1.0")),
        )
        if verify_seal and "sha384" in data:
            expected = form.sha384_seal()
            if str(data["sha384"]) != expected:
                raise ValueError(f"GEMFORM_SHA384_MISMATCH: expected {expected}, got {data['sha384']}")
        return form

    def save_json(self, path: pathlib.Path | str) -> str:
        p = pathlib.Path(path)
        payload = self.to_dict()
        p.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return str(payload["sha384"])

    @classmethod
    def load_json(cls, path: pathlib.Path | str, *, verify_seal: bool = True) -> "ScreenForm":
        p = pathlib.Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(data, verify_seal=verify_seal)

    def validate(self, values: Mapping[str, Any] | None) -> dict[str, Any]:
        """Deterministically validate types, required flags, readonly locks, and bounds."""
        provided = dict(values or {})
        errors: list[dict[str, Any]] = []
        normalized: dict[str, Any] = {}

        for fld in self.fields:
            has_input = fld.name in provided
            raw_val = provided[fld.name] if has_input else fld.default

            if fld.attr & FieldAttr.READONLY:
                if has_input and str(raw_val) != str(fld.default):
                    errors.append(
                        {
                            "field": fld.name,
                            "code": "READONLY_FIELD",
                            "message": f"Field '{fld.name}' is read-only",
                        }
                    )
                    continue
                normalized[fld.name] = fld.default
                continue

            is_empty = raw_val is None or (isinstance(raw_val, str) and raw_val.strip() == "")
            if is_empty:
                if fld.attr & FieldAttr.REQUIRED:
                    errors.append(
                        {
                            "field": fld.name,
                            "code": "REQUIRED_MISSING",
                            "message": f"Field '{fld.name}' is required",
                        }
                    )
                else:
                    normalized[fld.name] = fld.default
                continue

            ft = fld.field_type.lower()
            if ft == "int":
                if isinstance(raw_val, bool):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": "Expected integer, got bool"})
                    continue
                try:
                    iv = int(raw_val)
                except (TypeError, ValueError):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": f"Invalid integer: {raw_val!r}"})
                    continue
                if fld.min_val is not None and iv < fld.min_val:
                    errors.append({"field": fld.name, "code": "BELOW_MIN", "message": f"{iv} < min {fld.min_val}"})
                    continue
                if fld.max_val is not None and iv > fld.max_val:
                    errors.append({"field": fld.name, "code": "ABOVE_MAX", "message": f"{iv} > max {fld.max_val}"})
                    continue
                normalized[fld.name] = iv
            elif ft == "hex":
                if isinstance(raw_val, bool):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": "Expected hex integer"})
                    continue
                try:
                    hv = int(raw_val, 16) if isinstance(raw_val, str) else int(raw_val)
                except (TypeError, ValueError):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": f"Invalid hex value: {raw_val!r}"})
                    continue
                if fld.min_val is not None and hv < fld.min_val:
                    errors.append({"field": fld.name, "code": "BELOW_MIN", "message": f"{hex(hv)} < min {fld.min_val}"})
                    continue
                if fld.max_val is not None and hv > fld.max_val:
                    errors.append({"field": fld.name, "code": "ABOVE_MAX", "message": f"{hex(hv)} > max {fld.max_val}"})
                    continue
                normalized[fld.name] = hv
            elif ft == "float":
                if isinstance(raw_val, bool):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": "Expected float, got bool"})
                    continue
                try:
                    fv = float(raw_val)
                except (TypeError, ValueError):
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": f"Invalid float: {raw_val!r}"})
                    continue
                if not math.isfinite(fv):
                    errors.append({"field": fld.name, "code": "NON_FINITE", "message": "Float must be finite"})
                    continue
                if fld.min_val is not None and fv < fld.min_val:
                    errors.append({"field": fld.name, "code": "BELOW_MIN", "message": f"{fv} < min {fld.min_val}"})
                    continue
                if fld.max_val is not None and fv > fld.max_val:
                    errors.append({"field": fld.name, "code": "ABOVE_MAX", "message": f"{fv} > max {fld.max_val}"})
                    continue
                normalized[fld.name] = fv
            elif ft == "bool":
                if isinstance(raw_val, bool):
                    bv = raw_val
                elif isinstance(raw_val, str) and raw_val.strip().lower() in ("true", "1", "yes", "on"):
                    bv = True
                elif isinstance(raw_val, str) and raw_val.strip().lower() in ("false", "0", "no", "off"):
                    bv = False
                elif isinstance(raw_val, int) and raw_val in (0, 1):
                    bv = bool(raw_val)
                else:
                    errors.append({"field": fld.name, "code": "TYPE_ERROR", "message": f"Invalid bool: {raw_val!r}"})
                    continue
                normalized[fld.name] = bv
            elif ft == "choice":
                sv = str(raw_val).strip()
                if fld.choices and sv not in fld.choices:
                    errors.append(
                        {
                            "field": fld.name,
                            "code": "INVALID_CHOICE",
                            "message": f"{sv!r} not in {list(fld.choices)}",
                        }
                    )
                    continue
                normalized[fld.name] = sv
            else:
                sv = str(raw_val)
                if len(sv) > fld.width:
                    errors.append(
                        {
                            "field": fld.name,
                            "code": "WIDTH_EXCEEDED",
                            "message": f"Length {len(sv)} exceeds width {fld.width}",
                        }
                    )
                    continue
                if fld.min_val is not None and len(sv) < int(fld.min_val):
                    errors.append({"field": fld.name, "code": "BELOW_MIN", "message": f"Length < {int(fld.min_val)}"})
                    continue
                if fld.max_val is not None and len(sv) > int(fld.max_val):
                    errors.append({"field": fld.name, "code": "ABOVE_MAX", "message": f"Length > {int(fld.max_val)}"})
                    continue
                normalized[fld.name] = sv

        return {
            "contract": DISPLAY_MANAGER_CONTRACT,
            "form_id": self.form_id,
            "ok": len(errors) == 0,
            "errors": errors,
            "normalized": normalized,
            "constitutional": constitutional_metadata(),
        }

    def render_ansi(self, values: Mapping[str, Any] | None = None, *, sgr: bool = False) -> str:
        """Render a deterministic 80x25 device-independent screen buffer string."""
        vals = dict(values or {})
        rows = max(5, int(self.rows))
        cols = max(20, int(self.cols))
        grid: list[list[str]] = [[" "] * cols for _ in range(rows)]
        sgr_spans: dict[int, list[tuple[int, int, str]]] = {}

        def _put(r: int, c: int, text: str) -> None:
            if not (0 <= r < rows):
                return
            for i, ch in enumerate(text):
                cc = c + i
                if 0 <= cc < cols:
                    grid[r][cc] = ch

        # Top/bottom borders and side chrome
        border = "+" + "-" * (cols - 2) + "+"
        _put(0, 0, border)
        _put(rows - 2, 0, border)
        for r in range(1, rows - 2):
            grid[r][0] = "|"
            grid[r][cols - 1] = "|"

        # Header title row
        hdr = f" {self.title} [{self.form_id}] "[: cols - 4]
        _put(1, 2, hdr)
        _put(2, 1, "-" * (cols - 2))

        # Render declarative fields
        for fld in self.fields:
            label_txt = f"{fld.label}: "
            val_raw = vals.get(fld.name, fld.default)
            val_txt = ("" if val_raw is None else str(val_raw))[: fld.width].ljust(fld.width)
            _put(fld.row, fld.col, label_txt)
            vcol = fld.col + len(label_txt)
            _put(fld.row, vcol, "[" + val_txt + "]")
            if sgr:
                code = _field_attr_to_sgr(fld.attr)
                if code:
                    sgr_spans.setdefault(fld.row, []).append((vcol + 1, vcol + 1 + fld.width, code))

        # Status bar on row 24 (rows - 1)
        footer = f"F1=HELP  F10=SUBMIT  ESC=CANCEL  FORM={self.form_id}  ADVISORY=ONLY"[:cols].ljust(cols)
        _put(rows - 1, 0, footer)

        lines: list[str] = []
        for r in range(rows):
            line = "".join(grid[r])
            if sgr and r in sgr_spans:
                # Apply SGR wrappers from right to left so column indices remain exact
                for start_c, end_c, code in sorted(sgr_spans[r], key=lambda t: t[0], reverse=True):
                    sc = max(0, min(cols, start_c))
                    ec = max(sc, min(cols, end_c))
                    line = line[:sc] + code + line[sc:ec] + "\x1b[0m" + line[ec:]
            lines.append(line)
        return "\n".join(lines)

    def render_to_vframe(
        self,
        vc: VirtualConsoleManager,
        console_id: int,
        values: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Write literal labels and field values into FlexOS 3-plane VFRAME with PCP_EXT provenance."""
        vals = dict(values or {})
        plane_mask = PCP_CHAR | PCP_ATTR | PCP_EXT
        cells_written = 0

        # Title chrome row
        hdr = f"{self.title} [{self.form_id}]"[: self.cols - 2]
        res_hdr = vc.vframe_alter(
            console_id,
            0,
            1,
            text=hdr,
            attr=0x70,
            ext_meta={
                "form_id": self.form_id,
                "field_name": "__title__",
                "role": "chrome",
                "taint_tag": "CLEAN",
            },
            plane_mask=plane_mask,
        )
        cells_written += int(res_hdr["cells_updated"])

        for fld in self.fields:
            label_txt = f"{fld.label}: "
            val_raw = vals.get(fld.name, fld.default)
            val_txt = ("" if val_raw is None else str(val_raw))[: fld.width].ljust(fld.width)

            res_lbl = vc.vframe_alter(
                console_id,
                fld.row,
                fld.col,
                text=label_txt,
                attr=0x07,
                ext_meta={
                    "form_id": self.form_id,
                    "field_name": fld.name,
                    "role": "label",
                    "taint_tag": fld.taint_tag,
                    "field_attr": int(fld.attr),
                },
                plane_mask=plane_mask,
            )
            cells_written += int(res_lbl["cells_updated"])

            res_val = vc.vframe_alter(
                console_id,
                fld.row,
                fld.col + len(label_txt),
                text=val_txt,
                attr=_field_attr_to_vframe_byte(fld.attr),
                ext_meta={
                    "form_id": self.form_id,
                    "field_name": fld.name,
                    "role": "value",
                    "taint_tag": fld.taint_tag,
                    "field_attr": int(fld.attr),
                    "field_type": fld.field_type,
                },
                plane_mask=plane_mask,
            )
            cells_written += int(res_val["cells_updated"])

        return {
            "contract": DISPLAY_MANAGER_CONTRACT,
            "ok": True,
            "form_id": self.form_id,
            "console_id": int(console_id),
            "cells_written": cells_written,
            "fields_rendered": len(self.fields),
            "plane_mask": plane_mask,
            "constitutional": constitutional_metadata(),
        }


def build_gtk_form_widget(
    form: ScreenForm,
    values: Mapping[str, Any] | None = None,
    on_submit: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Build a theme-neutral GTK3 widget for `ScreenForm` (gracefully returns None headless)."""
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # type: ignore
    except Exception:
        return None

    ok_display, _ = Gtk.init_check([])
    if not ok_display:
        return None

    initial = dict(values or {})
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    root.get_style_context().add_class("gem-form-root")

    title_lbl = Gtk.Label(label=f"{form.title} ({form.form_id})")
    title_lbl.set_xalign(0.0)
    title_lbl.get_style_context().add_class("gem-form-title")
    root.pack_start(title_lbl, False, False, 0)

    grid = Gtk.Grid(column_spacing=8, row_spacing=5)
    root.pack_start(grid, False, False, 0)

    field_widgets: dict[str, Any] = {}

    for row_idx, fld in enumerate(form.fields):
        lbl = Gtk.Label(label=f"{fld.label}{' *' if (fld.attr & FieldAttr.REQUIRED) else ''}:")
        lbl.set_xalign(0.0)
        lbl.get_style_context().add_class("gem-form-label")
        grid.attach(lbl, 0, row_idx, 1, 1)

        cur_val = initial.get(fld.name, fld.default)
        ft = fld.field_type.lower()
        if ft == "bool":
            w = Gtk.CheckButton()
            w.set_active(bool(cur_val))
            if fld.attr & FieldAttr.READONLY:
                w.set_sensitive(False)
        elif ft == "choice" and fld.choices:
            w = Gtk.ComboBoxText()
            active_i = 0
            for idx_c, ch in enumerate(fld.choices):
                w.append_text(ch)
                if str(cur_val) == ch:
                    active_i = idx_c
            w.set_active(active_i)
            if fld.attr & FieldAttr.READONLY:
                w.set_sensitive(False)
        else:
            w = Gtk.Entry()
            w.set_max_length(fld.width)
            w.set_text("" if cur_val is None else str(cur_val))
            w.get_style_context().add_class("gem-form-entry")
            if fld.attr & FieldAttr.READONLY:
                w.set_editable(False)
                w.set_sensitive(False)
        if fld.help_text:
            w.set_tooltip_text(fld.help_text)
        grid.attach(w, 1, row_idx, 1, 1)
        field_widgets[fld.name] = w

    status_lbl = Gtk.Label(label="Ready")
    status_lbl.set_xalign(0.0)
    status_lbl.get_style_context().add_class("gem-form-status")

    def _collect_values() -> dict[str, Any]:
        out: dict[str, Any] = {}
        for fld in form.fields:
            w = field_widgets[fld.name]
            ft = fld.field_type.lower()
            if ft == "bool":
                out[fld.name] = bool(w.get_active())
            elif ft == "choice" and fld.choices:
                out[fld.name] = w.get_active_text() or ""
            else:
                out[fld.name] = w.get_text()
        return out

    def _submit(_btn: Any = None) -> dict[str, Any]:
        res = form.validate(_collect_values())
        if res["ok"]:
            status_lbl.set_text(f"OK ({len(res['normalized'])} fields validated)")
        else:
            first_err = res["errors"][0]
            status_lbl.set_text(f"ERR [{first_err['field']}]: {first_err['code']}")
        if on_submit is not None:
            on_submit(res)
        return res

    submit_btn = Gtk.Button(label="Validate & Apply")
    submit_btn.get_style_context().add_class("gem-form-submit")
    submit_btn.connect("clicked", _submit)

    footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    footer.pack_start(submit_btn, False, False, 0)
    footer.pack_start(status_lbl, True, True, 0)
    root.pack_start(footer, False, False, 4)

    # Expose deterministic programmatic hooks for tests & controller wiring
    root.form = form  # type: ignore[attr-defined]
    root.field_widgets = field_widgets  # type: ignore[attr-defined]
    root.status_label = status_lbl  # type: ignore[attr-defined]
    root.collect_values = _collect_values  # type: ignore[attr-defined]
    root.submit_form = _submit  # type: ignore[attr-defined]
    return root


# ---------------------------------------------------------------------------
# Built-in Digital Research Display Manager Form Catalog (4 Canonical Forms)
# ---------------------------------------------------------------------------

SYSTAT_FILTER_FORM = ScreenForm(
    form_id="SYSTAT_FILTER_FORM",
    title="SYSTAT Process & Console Filter",
    description="Filter live Bicameral OS SYSTAT snapshot rows by mode, priority band, and console.",
    fields=(
        ScreenField(
            name="mode",
            label="View Mode",
            row=4,
            col=4,
            width=12,
            field_type="choice",
            attr=FieldAttr.REQUIRED | FieldAttr.INVERSE,
            default="O",
            choices=("O", "P", "Q", "C", "M", "L"),
            taint_tag="KERNEL_SYSDAT",
            help_text="SYSTAT display tab (Overview, Processes, Queues, Consoles, Memory, Locks)",
        ),
        ScreenField(
            name="min_prio",
            label="Min Priority",
            row=6,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.NORMAL,
            default=0,
            min_val=0,
            max_val=255,
            taint_tag="KERNEL_SYSDAT",
        ),
        ScreenField(
            name="max_prio",
            label="Max Priority",
            row=8,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.NORMAL,
            default=255,
            min_val=0,
            max_val=255,
            taint_tag="KERNEL_SYSDAT",
        ),
        ScreenField(
            name="console_id",
            label="Virtual Console",
            row=10,
            col=4,
            width=4,
            field_type="int",
            attr=FieldAttr.NORMAL,
            default=0,
            min_val=0,
            max_val=15,
            taint_tag="VC_VFRAME",
        ),
        ScreenField(
            name="only_blocked",
            label="Only Blocked",
            row=12,
            col=4,
            width=5,
            field_type="bool",
            attr=FieldAttr.NORMAL,
            default=False,
            taint_tag="KERNEL_SYSDAT",
        ),
        ScreenField(
            name="policy",
            label="Safety Gate",
            row=14,
            col=4,
            width=16,
            field_type="str",
            attr=FieldAttr.READONLY | FieldAttr.HALF_INTENSITY,
            default="HALBWACHS_LOCK",
            taint_tag="CONSTITUTIONAL",
        ),
    ),
)

ACCESS_QUERY_FORM = ScreenForm(
    form_id="ACCESS_QUERY_FORM",
    title="Access Manager B-Tree Query",
    description="Execute bounded ordered range scans and lock-aware queries on AccessManagerStore.",
    fields=(
        ScreenField(
            name="index_id",
            label="Index ID (0..3)",
            row=4,
            col=4,
            width=4,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=0,
            min_val=0,
            max_val=3,
            taint_tag="BTREE_INDEX",
        ),
        ScreenField(
            name="min_key",
            label="Lower Key Bound",
            row=6,
            col=4,
            width=31,
            field_type="str",
            attr=FieldAttr.UNDERLINE,
            default="",
            taint_tag="BTREE_QUERY",
        ),
        ScreenField(
            name="max_key",
            label="Upper Key Bound",
            row=8,
            col=4,
            width=31,
            field_type="str",
            attr=FieldAttr.UNDERLINE,
            default="",
            taint_tag="BTREE_QUERY",
        ),
        ScreenField(
            name="descending",
            label="Descending Order",
            row=10,
            col=4,
            width=5,
            field_type="bool",
            attr=FieldAttr.NORMAL,
            default=False,
            taint_tag="BTREE_QUERY",
        ),
        ScreenField(
            name="max_results",
            label="Max Records",
            row=12,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=64,
            min_val=1,
            max_val=256,
            taint_tag="BTREE_QUERY",
        ),
        ScreenField(
            name="caller_pid",
            label="Caller PID",
            row=14,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=1,
            min_val=0,
            max_val=65535,
            taint_tag="PROC_IDENTITY",
        ),
    ),
)

CDOS_XIOS_PROFILE_FORM = ScreenForm(
    form_id="CDOS_XIOS_PROFILE_FORM",
    title="Concurrent DOS / XIOS Hardware Profile",
    description="Configure V86 task ceiling, EEMS bank pool, MGE workstations, and OS personality.",
    fields=(
        ScreenField(
            name="personality",
            label="Personality",
            row=4,
            col=4,
            width=12,
            field_type="choice",
            attr=FieldAttr.REQUIRED | FieldAttr.INVERSE,
            default="NATIVE",
            choices=("NATIVE", "DOS_V86", "MGE_GFX"),
            taint_tag="CDOS_MMU",
        ),
        ScreenField(
            name="max_v86_tasks",
            label="Max V86 Tasks",
            row=6,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=16,
            min_val=1,
            max_val=255,
            taint_tag="CDOS_MMU",
        ),
        ScreenField(
            name="eems_banks",
            label="EEMS 16KB Banks",
            row=8,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=64,
            min_val=4,
            max_val=512,
            taint_tag="CDOS_EEMS",
        ),
        ScreenField(
            name="mge_workstations",
            label="MGE Workstations",
            row=10,
            col=4,
            width=4,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=2,
            min_val=1,
            max_val=5,
            taint_tag="CDOS_MGE",
        ),
        ScreenField(
            name="v86_enabled",
            label="Enable V86 Mode",
            row=12,
            col=4,
            width=5,
            field_type="bool",
            attr=FieldAttr.NORMAL,
            default=True,
            taint_tag="CDOS_MMU",
        ),
        ScreenField(
            name="abi_version",
            label="Kernel ABI",
            row=14,
            col=4,
            width=12,
            field_type="str",
            attr=FieldAttr.READONLY | FieldAttr.HALF_INTENSITY,
            default="1.1.0",
            taint_tag="CONSTITUTIONAL",
        ),
    ),
)

SID_PASSPOINT_FORM = ScreenForm(
    form_id="SID_PASSPOINT_FORM",
    title="SID Symbolic Pass-Point Configuration",
    description="Set a symbolic breakpoint or conditional pass-point guarded by Pillar 8 mrange().",
    fields=(
        ScreenField(
            name="addr_expr",
            label="Address / Symbol",
            row=4,
            col=4,
            width=28,
            field_type="str",
            attr=FieldAttr.REQUIRED | FieldAttr.UNDERLINE,
            default="ENTRY+0x00",
            taint_tag="SID_EXPR",
        ),
        ScreenField(
            name="pass_count",
            label="Pass Count",
            row=6,
            col=4,
            width=6,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=1,
            min_val=1,
            max_val=65535,
            taint_tag="SID_PP",
        ),
        ScreenField(
            name="pred_op",
            label="Predicate Op",
            row=8,
            col=4,
            width=8,
            field_type="choice",
            attr=FieldAttr.REQUIRED,
            default="NONE",
            choices=("NONE", "EQ", "NE", "LT", "GT"),
            taint_tag="SID_PP",
        ),
        ScreenField(
            name="pred_reg",
            label="Register (0..7)",
            row=10,
            col=4,
            width=4,
            field_type="int",
            attr=FieldAttr.REQUIRED,
            default=0,
            min_val=0,
            max_val=7,
            taint_tag="SID_REG",
        ),
        ScreenField(
            name="pred_val",
            label="Predicate Value",
            row=12,
            col=4,
            width=18,
            field_type="hex",
            attr=FieldAttr.NORMAL,
            default="0x0",
            min_val=0,
            taint_tag="SID_PP",
        ),
        ScreenField(
            name="caller_ring",
            label="Protection Ring",
            row=14,
            col=4,
            width=4,
            field_type="choice",
            attr=FieldAttr.REQUIRED,
            default="PL3",
            choices=("PL0", "PL3"),
            taint_tag="FLEXOS_RING",
        ),
    ),
)

BUILTIN_DISPLAY_FORMS: dict[str, ScreenForm] = {
    "SYSTAT_FILTER_FORM": SYSTAT_FILTER_FORM,
    "ACCESS_QUERY_FORM": ACCESS_QUERY_FORM,
    "CDOS_XIOS_PROFILE_FORM": CDOS_XIOS_PROFILE_FORM,
    "SID_PASSPOINT_FORM": SID_PASSPOINT_FORM,
}
