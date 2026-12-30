"""Native Microsoft Excel & Spreadsheet App for GEM OS.

Combines three seamless workflows in one window:
  1. Built-in native GTK3 interactive spreadsheet grid with an AST-safe formula
     engine (=SUM, =AVG, =AVERAGE, =MIN, =MAX, =COUNT, cell references, and
     arithmetic), CSV/TSV import & export, and pure-stdlib .xlsx reader.
  2. 1-click launch of Microsoft Excel 365 Web (https://excel.cloud.microsoft/)
     inside GEM's isolated WebKit2GTK Browser.
  3. 1-click open of the current workbook in local LibreOffice Calc (guarded
     under PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH).
"""
from __future__ import annotations

import ast
import csv
import math
import operator
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Callable
import xml.etree.ElementTree as ET
import zipfile

EXCEL_WEB_URL = "https://excel.cloud.microsoft/"

EXCEL_APP_CSS = """
.gem-excel-bar {
    padding: 8px 12px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-excel-fx-lbl {
    font-family: monospace;
    font-weight: 700;
    font-size: 13px;
    padding: 0 6px;
}
.gem-excel-status {
    padding: 5px 12px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.78;
}
"""

_COL_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CELL_REF_RE = re.compile(r"\b([A-Z]{1,3})(\d+)\b", re.IGNORECASE)
_FUNC_RANGE_RE = re.compile(
    r"\b(SUM|AVG|AVERAGE|MIN|MAX|COUNT)\s*\(\s*([A-Z]{1,3}\d+)\s*:\s*([A-Z]{1,3}\d+)\s*\)",
    re.IGNORECASE,
)
_MAX_FORMULA_LEN = 512
_MAX_AST_NODES = 128
_MAX_XLSX_XML_BYTES = 16 * 1024 * 1024


class _FormulaError(Exception):
    """Structured spreadsheet error code (#DIV/0!, #CYCLE!, #OVERFLOW!, #ERR!)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _safe_div(a: float, b: float) -> float:
    if b == 0.0:
        raise _FormulaError("#DIV/0!")
    res = a / b
    if not math.isfinite(res):
        raise _FormulaError("#OVERFLOW!")
    return res


def _safe_pow(a: float, b: float) -> float:
    if not (math.isfinite(a) and math.isfinite(b)):
        raise _FormulaError("#OVERFLOW!")
    if abs(b) > 100.0 or (abs(a) > 1e6 and b > 10.0) or (a == 0.0 and b < 0.0):
        raise _FormulaError("#DIV/0!" if (a == 0.0 and b < 0.0) else "#OVERFLOW!")
    try:
        res = a ** b
    except OverflowError as exc:
        raise _FormulaError("#OVERFLOW!") from exc
    if isinstance(res, complex) or not math.isfinite(res):
        raise _FormulaError("#OVERFLOW!")
    return float(res)


_SAFE_BINOPS: dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: _safe_div,
    ast.Pow: _safe_pow,
}
_SAFE_UNARY: dict[type, Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _safe_eval_arith(expr: str) -> float:
    if len(expr) > _MAX_FORMULA_LEN:
        raise _FormulaError("#ERR!")
    tree = ast.parse(expr, mode="eval")
    if sum(1 for _ in ast.walk(tree)) > _MAX_AST_NODES:
        raise _FormulaError("#ERR!")
    node = tree.body

    def _ev(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            val = float(n.value)
            if not math.isfinite(val):
                raise _FormulaError("#OVERFLOW!")
            return val
        if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_UNARY:
            val = _SAFE_UNARY[type(n.op)](_ev(n.operand))
            if not math.isfinite(val):
                raise _FormulaError("#OVERFLOW!")
            return val
        if isinstance(n, ast.BinOp) and type(n.op) in _SAFE_BINOPS:
            val = _SAFE_BINOPS[type(n.op)](_ev(n.left), _ev(n.right))
            if not math.isfinite(val):
                raise _FormulaError("#OVERFLOW!")
            return val
        raise _FormulaError("#ERR!")

    return _ev(node)


def parse_cell_coord(ref: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", ref.strip().upper())
    if not m:
        return None
    col_s, row_s = m.group(1), m.group(2)
    row_i = int(row_s)
    if row_i < 1:
        return None
    col = 0
    for ch in col_s:
        col = col * 26 + (ord(ch) - ord("A") + 1)
    return row_i - 1, col - 1


def evaluate_formula(
    raw_text: str,
    raw_grid: list[list[str]],
    _depth: int = 0,
    _visiting: frozenset[tuple[int, int]] = frozenset(),
    _origin: tuple[int, int] | None = None,
    _memo: dict[tuple[int, int], str] | None = None,
) -> str:
    """Evaluate a spreadsheet cell value or '=' formula safely without eval().

    When `_memo` is shared across a sheet recalculation pass, diamond formula DAGs
    evaluate in strictly linear O(cells) time rather than exponential O(2^n) time.
    """
    if _origin is not None and _memo is not None and _origin in _memo:
        return _memo[_origin]
    txt = str(raw_text or "").strip()
    if not txt.startswith("="):
        if _origin is not None and _memo is not None:
            _memo[_origin] = txt
        return txt
    if len(txt) > _MAX_FORMULA_LEN:
        if _origin is not None and _memo is not None:
            _memo[_origin] = "#ERR!"
        return "#ERR!"
    if _depth > 64:
        return "#CYCLE!"
    visiting = _visiting | ({_origin} if _origin is not None else frozenset())
    expr = txt[1:].strip()
    if not expr:
        if _origin is not None and _memo is not None:
            _memo[_origin] = ""
        return ""

    def _eval_cell(r: int, c: int) -> str:
        if (r, c) in visiting:
            raise _FormulaError("#CYCLE!")
        if _memo is not None and (r, c) in _memo:
            val = _memo[(r, c)]
            if val.startswith("#") and val.endswith("!"):
                raise _FormulaError(val)
            return val
        if 0 <= r < len(raw_grid) and 0 <= c < len(raw_grid[r]):
            val = evaluate_formula(
                raw_grid[r][c],
                raw_grid,
                _depth=_depth + 1,
                _visiting=visiting,
                _origin=(r, c),
                _memo=_memo,
            )
            if val.startswith("#") and val.endswith("!"):
                raise _FormulaError(val)
            return val
        return ""

    def _num_at(r: int, c: int) -> float:
        val = _eval_cell(r, c)
        if not val:
            return 0.0
        try:
            f = float(val)
            return f if math.isfinite(f) else 0.0
        except Exception:
            return 0.0

    def _repl_range(m: re.Match[str]) -> str:
        fn = m.group(1).upper()
        p1 = parse_cell_coord(m.group(2))
        p2 = parse_cell_coord(m.group(3))
        if not p1 or not p2 or not raw_grid:
            return "0"
        r0 = max(0, min(p1[0], p2[0]))
        r1 = min(len(raw_grid) - 1, max(p1[0], p2[0]))
        if r0 > r1:
            return "0"
        c_min = max(0, min(p1[1], p2[1]))
        c_max = max(p1[1], p2[1])
        vals: list[float] = []
        for rr in range(r0, r1 + 1):
            row_len = len(raw_grid[rr])
            if row_len == 0 or c_min >= row_len:
                continue
            for cc in range(c_min, min(row_len - 1, c_max) + 1):
                v_str = _eval_cell(rr, cc)
                if not v_str:
                    continue
                try:
                    f = float(v_str)
                    if math.isfinite(f):
                        vals.append(f)
                except Exception:
                    pass
        if not vals:
            return "0"
        if fn == "SUM":
            res = sum(vals)
        elif fn in ("AVG", "AVERAGE"):
            res = sum(vals) / len(vals)
        elif fn == "MIN":
            res = min(vals)
        elif fn == "MAX":
            res = max(vals)
        elif fn == "COUNT":
            res = float(len(vals))
        else:
            res = 0.0
        return repr(res)

    def _repl_cell(m: re.Match[str]) -> str:
        coord = parse_cell_coord(m.group(0))
        if not coord:
            return "0"
        return repr(_num_at(coord[0], coord[1]))

    try:
        expr = _FUNC_RANGE_RE.sub(_repl_range, expr)
        expr = _CELL_REF_RE.sub(_repl_cell, expr)
        ans = _safe_eval_arith(expr)
        if not math.isfinite(ans):
            res_str = "#OVERFLOW!"
        elif abs(ans - round(ans)) < 1e-9:
            res_str = str(int(round(ans)))
        else:
            res_str = f"{ans:.4f}".rstrip("0").rstrip(".")
    except _FormulaError as fe:
        res_str = fe.code
    except ZeroDivisionError:
        res_str = "#DIV/0!"
    except OverflowError:
        res_str = "#OVERFLOW!"
    except Exception:
        res_str = "#ERR!"
    if _origin is not None and _memo is not None:
        _memo[_origin] = res_str
    return res_str


def _read_zip_member_bounded(zf: zipfile.ZipFile, member_name: str, *, max_bytes: int = _MAX_XLSX_XML_BYTES) -> bytes:
    """Read a zip entry with a strict decompressed byte ceiling to prevent zip-bomb OOM."""
    chunks: list[bytes] = []
    total = 0
    with zf.open(member_name, "r") as stream:
        while True:
            blk = stream.read(65536)
            if not blk:
                break
            total += len(blk)
            if total > max_bytes:
                raise ValueError(f"XLSX member '{member_name}' exceeds {max_bytes} byte safety cap")
            chunks.append(blk)
    return b"".join(chunks)


def read_xlsx_rows(path: Path, *, max_rows: int = 200, max_cols: int = 26) -> list[list[str]]:
    """Pure-stdlib bounded reader for first worksheet of a .xlsx file."""
    with zipfile.ZipFile(path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(_read_zip_member_bounded(zf, "xl/sharedStrings.xml"))
            for si in root.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    parts = [el.text or "" for el in si.iter() if el.tag.endswith("}t") or el.tag == "t"]
                    shared.append("".join(parts))
        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in zf.namelist():
            sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not sheets:
                return []
            sheet_name = sheets[0]
        sroot = ET.fromstring(_read_zip_member_bounded(zf, sheet_name))
        rows_map: dict[int, dict[int, str]] = {}
        max_r = 0
        max_c = 0
        for cell in sroot.iter():
            if not (cell.tag.endswith("}c") or cell.tag == "c"):
                continue
            ref = cell.attrib.get("r", "")
            coord = parse_cell_coord(ref)
            if not coord:
                continue
            r_idx, c_idx = coord
            if r_idx >= max_rows or c_idx >= max_cols:
                continue
            ctype = cell.attrib.get("t", "")
            val_text = ""
            for child in cell:
                if child.tag.endswith("}v") or child.tag == "v":
                    val_text = child.text or ""
                elif child.tag.endswith("}is") or child.tag == "is":
                    val_text = "".join(el.text or "" for el in child.iter() if el.tag.endswith("}t") or el.tag == "t")
            if ctype == "s" and val_text.isdigit():
                si = int(val_text)
                val_text = shared[si] if 0 <= si < len(shared) else val_text
            rows_map.setdefault(r_idx, {})[c_idx] = val_text
            max_r = max(max_r, r_idx)
            max_c = max(max_c, c_idx)
        out: list[list[str]] = []
        for r in range(max_r + 1):
            row = [rows_map.get(r, {}).get(c, "") for c in range(max_c + 1)]
            out.append(row)
        return out


class GemExcelAppView:
    """Native Microsoft Excel & Spreadsheet App inside GEM OS."""

    def __init__(
        self,
        *,
        on_open_excel_web: Callable[[str], None] | None = None,
        rows: int = 24,
        cols: int = 10,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        self._Gtk = Gtk
        self._on_open_excel_web = on_open_excel_web
        self._cols = max(6, min(26, int(cols)))
        self._rows = max(12, int(rows))
        self.current_file: Path | None = None
        self._active_cell: tuple[int, int] = (0, 0)

        self.raw_grid: list[list[str]] = [["" for _ in range(self._cols)] for _ in range(self._rows)]
        # Starter sample sheet demonstrating live formula engine
        starter = [
            ["Metric", "Run A", "Run B", "Delta"],
            ["Accuracy", "0.91", "0.96", "=C2-B2"],
            ["A_tau Mean", "1.40", "1.08", "=C3-B3"],
            ["Latency ms", "42", "29", "=C4-B4"],
            ["Summary", "=AVG(B2:B4)", "=AVG(C2:C4)", "=SUM(D2:D4)"],
        ]
        for r_i, row_vals in enumerate(starter):
            for c_i, val in enumerate(row_vals):
                self.raw_grid[r_i][c_i] = val

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Top Ribbon Toolbar
        tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tb.get_style_context().add_class("gem-excel-bar")

        title = Gtk.Label(label="Microsoft Excel · Spreadsheet", xalign=0)
        title.get_style_context().add_class("gem-os-app-label")
        tb.pack_start(title, False, False, 4)

        def _btn(lbl: str, cb: Callable[[], None], tip: str = "") -> Any:
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            if tip:
                b.set_tooltip_text(tip)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda *_: cb())
            return b

        tb.pack_start(_btn("Open CSV/XLSX...", self._on_open_dialog), False, False, 0)
        tb.pack_start(_btn("Save CSV...", self._on_save_dialog), False, False, 0)
        tb.pack_start(_btn("+ Row", self.add_row), False, False, 0)
        tb.pack_start(_btn("Clear", self.clear_sheet), False, False, 0)

        tb.pack_end(
            _btn(
                "Open in LibreOffice Calc",
                self.launch_libreoffice_calc,
                "Open spreadsheet in local LibreOffice Calc",
            ),
            False,
            False,
            0,
        )
        tb.pack_end(
            _btn(
                "Microsoft Excel 365 Web",
                self.open_excel_web,
                "Open excel.cloud.microsoft inside GEM isolated Browser",
            ),
            False,
            False,
            0,
        )
        self.widget.pack_start(tb, False, False, 0)

        # Formula Bar
        fx_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        fx_row.set_border_width(6)
        self.cell_badge = Gtk.Label(label="A1")
        self.cell_badge.set_width_chars(5)
        self.cell_badge.get_style_context().add_class("gem-excel-fx-lbl")
        fx_lbl = Gtk.Label(label="fx")
        fx_lbl.get_style_context().add_class("gem-excel-fx-lbl")
        self.formula_entry = Gtk.Entry()
        self.formula_entry.set_placeholder_text("Enter value or formula (e.g. =SUM(B2:B4), =AVG(C2:C4), =C2-B2)")
        self.formula_entry.set_hexpand(True)
        self.formula_entry.connect("activate", self._on_formula_commit)
        fx_row.pack_start(self.cell_badge, False, False, 0)
        fx_row.pack_start(fx_lbl, False, False, 0)
        fx_row.pack_start(self.formula_entry, True, True, 0)
        self.widget.pack_start(fx_row, False, False, 0)

        # Spreadsheet Grid (Row# + A..J)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        col_types = [str] * (self._cols + 1)
        self.store = Gtk.ListStore(*col_types)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_grid_lines(Gtk.TreeViewGridLines.BOTH)

        r_ren = Gtk.CellRendererText()
        r_col = Gtk.TreeViewColumn("#", r_ren, text=0)
        r_col.set_min_width(36)
        self.tree.append_column(r_col)

        for c_idx in range(self._cols):
            ren = Gtk.CellRendererText()
            ren.set_property("editable", True)
            ren.connect("edited", self._on_cell_edited, c_idx)
            col = Gtk.TreeViewColumn(_COL_LETTERS[c_idx], ren, text=c_idx + 1)
            col.set_resizable(True)
            col.set_min_width(96)
            self.tree.append_column(col)

        self.tree.connect("cursor-changed", self._on_cursor_changed)
        sw.add(self.tree)
        self.widget.pack_start(sw, True, True, 0)

        self.status_lbl = Gtk.Label(label="Ready · Double-click any cell to edit or enter =SUM / =AVG / =MIN / =MAX formulas.", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-excel-status")
        self.widget.pack_end(self.status_lbl, False, False, 0)

        self.recalculate()
        self._sync_formula_bar()

    def recalculate(self) -> None:
        self.store.clear()
        memo: dict[tuple[int, int], str] = {}
        for r_idx, row in enumerate(self.raw_grid):
            vals = [str(r_idx + 1)]
            for c_idx in range(self._cols):
                raw = row[c_idx] if c_idx < len(row) else ""
                vals.append(evaluate_formula(raw, self.raw_grid, _origin=(r_idx, c_idx), _memo=memo))
            self.store.append(vals)
        self._last_eval_memo = memo

    def set_cell(self, row: int, col: int, raw_value: str) -> str:
        if row < 0 or row > 2000 or col < 0 or col >= self._cols:
            return ""
        while row >= len(self.raw_grid):
            self.raw_grid.append(["" for _ in range(self._cols)])
        self.raw_grid[row][col] = str(raw_value)
        self.recalculate()
        return getattr(self, "_last_eval_memo", {}).get((row, col), "")

    def _on_cell_edited(self, _ren: Any, path_str: str, new_text: str, col_idx: int) -> None:
        r_idx = int(path_str)
        self._active_cell = (r_idx, col_idx)
        self.set_cell(r_idx, col_idx, new_text)
        self._sync_formula_bar()

    def _on_cursor_changed(self, _tv: Any) -> None:
        path, col = self.tree.get_cursor()
        if path is not None:
            r_idx = path.get_indices()[0]
            c_idx = 0
            if col is not None:
                title = col.get_title()
                if title in _COL_LETTERS:
                    c_idx = _COL_LETTERS.index(title)
            self._active_cell = (r_idx, c_idx)
            self._sync_formula_bar()

    def _sync_formula_bar(self) -> None:
        r_idx, c_idx = self._active_cell
        if not (0 <= c_idx < self._cols):
            c_idx = 0
        self.cell_badge.set_text(f"{_COL_LETTERS[c_idx]}{r_idx + 1}")
        val = (
            self.raw_grid[r_idx][c_idx]
            if (0 <= r_idx < len(self.raw_grid) and 0 <= c_idx < len(self.raw_grid[r_idx]))
            else ""
        )
        self.formula_entry.set_text(val)

    def _on_formula_commit(self, _entry: Any) -> None:
        r_idx, c_idx = self._active_cell
        self.set_cell(r_idx, c_idx, self.formula_entry.get_text())
        self.status_lbl.set_text(f"Updated {_COL_LETTERS[c_idx]}{r_idx + 1}")

    def add_row(self) -> None:
        self.raw_grid.append(["" for _ in range(self._cols)])
        self.recalculate()

    def clear_sheet(self) -> None:
        self.raw_grid = [["" for _ in range(self._cols)] for _ in range(self._rows)]
        self.current_file = None
        self.recalculate()
        self._sync_formula_bar()
        self.status_lbl.set_text("Cleared worksheet.")

    def load_file(self, path: Path) -> bool:
        p = Path(path)
        if not p.is_file():
            self.status_lbl.set_text(f"File not found: {p.name}")
            return False
        ext = p.suffix.lower()
        rows: list[list[str]] = []
        try:
            if ext == ".xlsx":
                rows = read_xlsx_rows(p, max_rows=200, max_cols=self._cols)
            else:
                delim = "\t" if ext == ".tsv" else ","
                with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
                    rows = [list(r) for r in csv.reader(fh, delimiter=delim)][:200]
        except Exception as exc:
            self.status_lbl.set_text(f"Could not read {p.name}: {exc}")
            return False
        target_rows = max(self._rows, len(rows))
        self.raw_grid = [["" for _ in range(self._cols)] for _ in range(target_rows)]
        for r_i, r_vals in enumerate(rows):
            for c_i, val in enumerate(r_vals[: self._cols]):
                self.raw_grid[r_i][c_i] = str(val)
        self.current_file = p
        self.recalculate()
        self._sync_formula_bar()
        self.status_lbl.set_text(f"Loaded {p.name} ({len(rows)} rows)")
        return True

    def save_csv(self, path: Path) -> bool:
        p = Path(path)
        memo: dict[tuple[int, int], str] = {}
        with p.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            for r_idx, row in enumerate(self.raw_grid):
                if any(str(x).strip() for x in row):
                    w.writerow([evaluate_formula(c, self.raw_grid, _origin=(r_idx, c_idx), _memo=memo) for c_idx, c in enumerate(row)])
        self.current_file = p
        self.status_lbl.set_text(f"Saved CSV to {p}")
        return True

    def _on_open_dialog(self) -> None:
        Gtk = self._Gtk
        parent = self.widget.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title="Open Spreadsheet (CSV, TSV, XLSX)",
            parent=parent if isinstance(parent, Gtk.Window) else None,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Spreadsheets (*.csv, *.tsv, *.xlsx)")
        for pat in ("*.csv", "*.tsv", "*.xlsx"):
            flt.add_pattern(pat)
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            fn = dlg.get_filename()
            if fn:
                self.load_file(Path(fn))
        dlg.destroy()

    def _on_save_dialog(self) -> None:
        Gtk = self._Gtk
        parent = self.widget.get_toplevel()
        dlg = Gtk.FileChooserDialog(
            title="Save Spreadsheet as CSV",
            parent=parent if isinstance(parent, Gtk.Window) else None,
            action=Gtk.FileChooserAction.SAVE,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
        dlg.set_current_name("workbook.csv")
        if dlg.run() == Gtk.ResponseType.OK:
            fn = dlg.get_filename()
            if fn:
                self.save_csv(Path(fn))
        dlg.destroy()

    def open_excel_web(self) -> str:
        if _in_test_runner():
            self.status_lbl.set_text("Test guard active: skipped external Excel 365 Web launch.")
            return "test_guarded"
        if self._on_open_excel_web is not None:
            self._on_open_excel_web(EXCEL_WEB_URL)
            self.status_lbl.set_text("Opened Microsoft Excel 365 Web in GEM Browser.")
            return "opened_web"
        return "noop"

    def launch_libreoffice_calc(self) -> str:
        if _in_test_runner():
            self.status_lbl.set_text("Test guard active: skipped external LibreOffice Calc launch.")
            return "test_guarded"
        bin_path = shutil.which("localc") or shutil.which("libreoffice")
        if not bin_path:
            self.status_lbl.set_text("LibreOffice Calc not found on PATH; use built-in sheet or Excel 365 Web.")
            return "missing"
        cmd = [bin_path]
        if Path(bin_path).name == "libreoffice":
            cmd.append("--calc")
        if self.current_file and self.current_file.is_file():
            cmd.append(str(self.current_file))
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.status_lbl.set_text(f"Launched {Path(bin_path).name}")
            return "launched"
        except Exception as exc:
            self.status_lbl.set_text(f"Launch error: {exc}")
            return "error"

    def refresh(self) -> None:
        self.recalculate()
