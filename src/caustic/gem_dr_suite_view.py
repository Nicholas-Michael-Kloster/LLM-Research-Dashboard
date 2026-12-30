"""Native Digital Research GEM Suite, Artline 2.0 Formulas, Workbench & Source Browser.

Unifies all Digital Research GEM book programs (Artline 2.0, Draw Plus, Graph,
WordChart, Presentation Team, Desktop Publisher, Scan, 1st Word Plus, GEM VDI,
SID Debug, SYSTAT/FlexOS, GEM Rome OS), all 21 authentic Digital Research pixel
icons, clean-room source code (`workbench`, `gemseal`, `artline_formulas`,
`flexos`, `cern_console`), and local on-device Books/Models index inside GEM.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Any, Callable

from .dr_suite import (
    ARTLINE_FORMULAS_DIR,
    CERN_CONSOLE_DIR,
    DR_SUITE_ROOT,
    FLEXOS_DIR,
    GEMSEAL_DIR,
    WORKBENCH_DIR,
    list_bundled_source_files,
)
from .gem_icon_packs import DR_ICON_CATALOG, DR_ICON_GROUP_BY_SLUG, DR_ICON_GROUPS, render_packed_app_icon

DR_SUITE_CONTRACT: str = "gem-dr-suite/v1.0"

DR_SUITE_CSS: str = """
.gem-dr-toolbar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-dr-card {
    border-radius: 10px;
    padding: 12px 14px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-dr-card:hover {
    border-color: alpha(#60a5fa, 0.55);
    background: alpha(#60a5fa, 0.08);
}
.gem-dr-btn {
    border-radius: 6px;
    padding: 4px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-dr-btn:hover {
    border-color: alpha(#60a5fa, 0.65);
    background: alpha(#60a5fa, 0.14);
}
.gem-dr-code {
    font-family: monospace;
    font-size: 11px;
}
"""

CLASSIC_BOOK_PROGRAMS: tuple[tuple[str, str, str, str], ...] = (
    ("artline", "Artline 2.0", "Cubic Beziers, .AF4/.SYF outlines & verified Artline 2.0 formulas", "blue"),
    ("draw", "GEM Draw Plus", "Structured diagrams, grid snap & .GEM metafiles", "blue"),
    ("graphs", "GEM Graph", "10-type PyCairo chart gallery & Litho Hatch '87", "blue"),
    ("wordchart", "GEM WordChart", "Executive briefs, outlines & PDF export", "blue"),
    ("presentation_team", "Creative Intelligence", "Full customization studio (formerly Presentation Team), VDI+AES & .PTP/.PTS decks", "pink"),
    ("publisher", "Desktop Publisher", "Multi-column page layout & Fontware styling", "blue"),
    ("scan", "GEM Scan", "1-bit halftone & grayscale bitmap acquisition", "blue"),
    ("first_word", "1st Word Plus", "Structured technical writing & lint studio", "blue"),
    ("vdi", "GEM VDI 3.1", "Freestanding C99 VDI 3.1 engine & GDOS fonts", "blue"),
    ("sid_debug", "SID Debugger", "Symbolic Instruction Debugger & passpoint trace", "pink"),
    ("systat", "SYSTAT / FlexOS", "CP/M, MP/M, FlexOS & Bicameral OS kernel monitor", "blue"),
    ("action:gemz_os", "GEM Rome OS", "Unified 4-OS desktop & FreeGEM runtime (:8774)", "pink"),
    ("cern_hci", "CERN HCI & Console", "Detector console, HELIOS & Atelier tools", "pink"),
    ("terminal", "Terminal", "Native multi-tab Linux VTE shell wired to $GEM_SESSION", "blue"),
    ("zoe", "Zoe", "Creative Intelligence, 9 Sisters & Talk (:8770)", "pink"),
    ("lume", "Lume", "C++20/CUDA Voice Studio & 5-Band EQ", "pink"),
)


def _discover_local_gem_archive_root() -> Path | None:
    env_dir = os.environ.get("GEM_ARCHIVE_DIR", "").strip()
    candidates = [Path(env_dir)] if env_dir else []
    candidates.extend([
        Path.home() / "Music" / "GEM",
        Path("/media") / os.environ.get("USER", "user") / "research" / "GEM",
    ])
    for cand in candidates:
        if cand and cand.is_dir():
            return cand
    return None


def load_artline_formulas() -> list[dict[str, Any]]:
    fp = ARTLINE_FORMULAS_DIR / "artline_2.0_formulas.json"
    if not fp.is_file():
        return []
    try:
        raw = json.loads(fp.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key in ("formulas", "entries", "items"):
                if isinstance(raw.get(key), list):
                    return list(raw[key])
        elif isinstance(raw, list):
            return list(raw)
    except Exception:
        return []
    return []


class GemDrSuiteView:
    """Native GTK3 Digital Research GEM Suite, Formulas, Source Browser & Icon Gallery."""

    def __init__(
        self,
        *,
        on_activate_app: Callable[[str], None] | None = None,
        on_set_app_look: Callable[[str, str | None], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._on_activate_app = on_activate_app
        self._on_set_app_look = on_set_app_look
        self._on_status = on_status
        self._formulas: list[dict[str, Any]] = load_artline_formulas()
        self._source_files: list[Path] = list_bundled_source_files()
        self._destroyed: bool = False
        self._silicon_controls: Any = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        # Header strip
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tbar.get_style_context().add_class("gem-dr-toolbar")
        title = Gtk.Label(xalign=0.0)
        title.set_markup(
            f"<b>Digital Research GEM Suite</b>  <span alpha='65%'>{len(CLASSIC_BOOK_PROGRAMS)} Programs · "
            f"{len(self._formulas)} Artline Formulas · {len(self._source_files)} Source Files · {len(DR_ICON_CATALOG)} Icons</span>"
        )
        tbar.pack_start(title, True, True, 4)

        b_art = Gtk.Button(label="Open Artline 2.0")
        b_art.get_style_context().add_class("gem-dr-btn")
        b_art.connect("clicked", lambda *_: self._launch("artline"))
        tbar.pack_end(b_art, False, False, 0)
        root.pack_start(tbar, False, False, 0)

        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.notebook.append_page(self._build_programs_tab(), Gtk.Label(label="Programs"))
        self.notebook.append_page(self._build_artline_formulas_tab(), Gtk.Label(label="Artline Formulas"))
        self.notebook.append_page(self._build_source_browser_tab(), Gtk.Label(label="Source & Workbench"))
        self.notebook.append_page(self._build_icons_tab(), Gtk.Label(label="DR Icons"))
        self.notebook.append_page(self._build_local_archive_tab(), Gtk.Label(label="Books & Local Models"))
        self.notebook.append_page(self._build_silicon_controls_tab(), Gtk.Label(label="Silicon & Hardware"))
        root.pack_start(self.notebook, True, True, 0)

    def stop(self) -> None:
        self._destroyed = True
        if self._silicon_controls is not None and hasattr(self._silicon_controls, "stop"):
            try:
                self._silicon_controls.stop()
            except Exception:
                pass

    def _emit_status(self, msg: str) -> None:
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _launch(self, app_id: str) -> None:
        if self._on_activate_app is not None:
            self._on_activate_app(app_id)

    def _build_silicon_controls_tab(self) -> Any:
        from .gem_silicon_controls import GemSiliconControlsView

        self._silicon_controls = GemSiliconControlsView(on_status=self._on_status)
        return self._silicon_controls.widget

    def _build_programs_tab(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(4)
        flow.set_min_children_per_line(2)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)
        flow.set_border_width(12)

        for app_id, label, desc, accent in CLASSIC_BOOK_PROGRAMS:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.get_style_context().add_class("gem-dr-card")
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            surf = render_packed_app_icon(app_id, accent, size=40, scale=2)
            img = Gtk.Image.new_from_surface(surf)
            box.pack_start(img, False, False, 0)
            txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(xalign=0.0)
            l1.set_markup(f"<b>{self._GLib.markup_escape_text(label)}</b>")
            l2 = Gtk.Label(label=desc, xalign=0.0)
            l2.set_line_wrap(True)
            l2.set_max_width_chars(28)
            l2.set_opacity(0.75)
            txt.pack_start(l1, False, False, 0)
            txt.pack_start(l2, False, False, 0)
            box.pack_start(txt, True, True, 0)
            btn.add(box)
            btn.connect("clicked", lambda _b, aid=app_id: self._launch(aid))
            flow.add(btn)

        sc.add(flow)
        return sc

    def _build_artline_formulas_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(10)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        entry = Gtk.SearchEntry(placeholder_text="Search Artline 2.0 formulas (Bezier, kerning, blend, transform)...")
        bar.pack_start(entry, True, True, 0)

        verify_lbl = Gtk.Label(label=f"{len(self._formulas)} formulas loaded", xalign=1.0)
        verify_lbl.set_opacity(0.78)
        bar.pack_start(verify_lbl, False, False, 4)

        b_ver = Gtk.Button(label="Run SymPy Verifier")
        b_ver.get_style_context().add_class("gem-dr-btn")

        def _run_verifier(_b: Any) -> None:
            verify_lbl.set_text("Running SymPy verification...")

            def _work() -> None:
                script = ARTLINE_FORMULAS_DIR / "verify_artline_formulas.py"
                try:
                    res = subprocess.run(
                        [sys.executable, str(script)],
                        capture_output=True,
                        text=True,
                        timeout=45,
                    )
                    ok = res.returncode == 0
                    line = (res.stdout.strip().splitlines() or ["Done"])[-1][:90]
                    msg = f"PASS: {line}" if ok else f"FAIL ({res.returncode}): {line}"
                except Exception as exc:
                    msg = f"Verifier error: {exc}"
                def _apply_verify() -> bool:
                    if self._destroyed:
                        return False
                    verify_lbl.set_text(msg)
                    self._emit_status(msg)
                    return False

                self._GLib.idle_add(_apply_verify)

            threading.Thread(target=_work, daemon=True).start()

        b_ver.connect("clicked", _run_verifier)
        bar.pack_end(b_ver, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.get_style_context().add_class("gem-dr-code")
        buf = tv.get_buffer()

        def _render_formulas(q: str = "") -> None:
            ql = q.strip().lower()
            lines: list[str] = []
            shown = 0
            for idx, item in enumerate(self._formulas, 1):
                blob = json.dumps(item, ensure_ascii=False)
                if ql and ql not in blob.lower():
                    continue
                fid = item.get("id") or item.get("formula_id") or f"F{idx:03d}"
                name = item.get("name") or item.get("title") or item.get("topic") or "Formula"
                expr = item.get("latex") or item.get("expression") or item.get("formula") or ""
                src = item.get("manual") or item.get("source") or ""
                lines.append(f"[{fid}] {name}\n  {expr}\n  {src}\n")
                shown += 1
                if shown >= 150:
                    break
            if not lines:
                lines.append("No matching Artline 2.0 formulas found.")
            buf.set_text("\n".join(lines))

        _render_formulas()
        entry.connect("search-changed", lambda e: _render_formulas(e.get_text()))
        sc.add(tv)
        outer.pack_start(sc, True, True, 0)
        return outer

    def _build_source_browser_tab(self) -> Any:
        Gtk = self._Gtk
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(280)

        left_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left_box.set_border_width(8)
        f_entry = Gtk.SearchEntry(placeholder_text="Filter bundled source files...")
        left_box.pack_start(f_entry, False, False, 0)

        sc_l = Gtk.ScrolledWindow()
        sc_l.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        lb = Gtk.ListBox()
        sc_l.add(lb)
        left_box.pack_start(sc_l, True, True, 0)

        right_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        right_box.set_border_width(8)
        path_lbl = Gtk.Label(label="Select a bundled source module to inspect.", xalign=0.0)
        path_lbl.set_opacity(0.80)
        right_box.pack_start(path_lbl, False, False, 0)

        sc_r = Gtk.ScrolledWindow()
        sc_r.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        code_tv = Gtk.TextView()
        code_tv.set_editable(False)
        code_tv.get_style_context().add_class("gem-dr-code")
        code_buf = code_tv.get_buffer()
        sc_r.add(code_tv)
        right_box.pack_start(sc_r, True, True, 0)

        row_map: dict[Any, Path] = {}

        def _populate(q: str = "") -> None:
            for ch in list(lb.get_children()):
                lb.remove(ch)
            row_map.clear()
            ql = q.strip().lower()
            for fp in self._source_files:
                rel = str(fp.relative_to(DR_SUITE_ROOT))
                if ql and ql not in rel.lower():
                    continue
                row = Gtk.ListBoxRow()
                lbl = Gtk.Label(label=rel, xalign=0.0)
                lbl.set_margin_start(6)
                lbl.set_margin_top(4)
                lbl.set_margin_bottom(4)
                row.add(lbl)
                lb.add(row)
                row_map[row] = fp
            lb.show_all()

        def _on_sel(_lb: Any, row: Any) -> None:
            if row is None or row not in row_map:
                return
            fp = row_map[row]
            rel = str(fp.relative_to(DR_SUITE_ROOT))
            path_lbl.set_text(f"caustic/dr_suite/{rel} ({fp.stat().st_size:,} bytes)")
            try:
                txt = fp.read_text(encoding="utf-8", errors="replace")
                if len(txt) > 120_000:
                    txt = txt[:120_000] + "\n... [truncated preview]"
                code_buf.set_text(txt)
            except Exception as exc:
                code_buf.set_text(f"Error reading file: {exc}")

        lb.connect("row-selected", _on_sel)
        f_entry.connect("search-changed", lambda e: _populate(e.get_text()))
        _populate()
        if lb.get_children():
            lb.select_row(lb.get_children()[0])

        paned.pack1(left_box, False, False)
        paned.pack2(right_box, True, False)
        return paned

    def _build_icons_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        hdr = Gtk.Label(
            label=(
                f"All {len(DR_ICON_CATALOG)} authentic GPL Digital Research, GEM/3.1, FreeGEM, OpenGEM, "
                "Atari/EmuTOS & Nuclide icons are available as per-app icons (right-click any app -> App Look...)."
            ),
            xalign=0.0,
        )
        hdr.set_line_wrap(True)
        hdr.set_opacity(0.82)
        outer.pack_start(hdr, False, False, 0)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        s_entry = Gtk.SearchEntry()
        s_entry.set_placeholder_text("Filter DR icons (draw, paint, artline, atari, printer, trash...)")
        ctrl.pack_start(s_entry, True, True, 0)

        grp_combo = Gtk.ComboBoxText()
        for grp in DR_ICON_GROUPS:
            grp_combo.append(grp, grp)
        grp_combo.set_active_id("All")
        ctrl.pack_start(grp_combo, False, False, 0)

        cnt_lbl = Gtk.Label(label=f"{len(DR_ICON_CATALOG)} / {len(DR_ICON_CATALOG)}")
        cnt_lbl.set_opacity(0.72)
        ctrl.pack_start(cnt_lbl, False, False, 4)
        outer.pack_start(ctrl, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        flow = Gtk.FlowBox()
        flow.set_valign(Gtk.Align.START)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(6)
        flow.set_min_children_per_line(3)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)

        child_meta: dict[Any, tuple[str, str, str]] = {}
        for slug, label, _path in DR_ICON_CATALOG:
            grp = DR_ICON_GROUP_BY_SLUG.get(slug, "DRI")
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("gem-dr-card")
            surf = render_packed_app_icon("dr_suite", "blue", size=52, scale=2, app_looks={"dr_suite": f"dr:{slug}"})
            img = Gtk.Image.new_from_surface(surf)
            lbl = Gtk.Label(label=label)
            lbl.set_ellipsize(3)
            lbl.set_opacity(0.88)
            sub_lbl = Gtk.Label(label=grp)
            sub_lbl.set_opacity(0.55)
            card.pack_start(img, False, False, 0)
            card.pack_start(lbl, False, False, 0)
            card.pack_start(sub_lbl, False, False, 0)
            fbc = Gtk.FlowBoxChild()
            fbc.add(card)
            flow.add(fbc)
            child_meta[fbc] = (slug.lower(), label.lower(), grp)

        def _filter_fn(child: Any) -> bool:
            slug_l, lbl_l, grp = child_meta.get(child, ("", "", ""))
            sel_grp = grp_combo.get_active_id() or "All"
            if sel_grp != "All" and grp != sel_grp:
                return False
            q = (s_entry.get_text() or "").strip().lower()
            if q and q not in slug_l and q not in lbl_l and q not in grp.lower():
                return False
            return True

        def _refresh_filter(*_a: Any) -> None:
            flow.invalidate_filter()
            shown = sum(1 for c in child_meta if _filter_fn(c))
            cnt_lbl.set_text(f"{shown} / {len(DR_ICON_CATALOG)}")

        flow.set_filter_func(_filter_fn)
        s_entry.connect("search-changed", _refresh_filter)
        grp_combo.connect("changed", _refresh_filter)

        sc.add(flow)
        outer.pack_start(sc, True, True, 0)
        return outer

    def _build_local_archive_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        root_dir = _discover_local_gem_archive_root()
        hdr = Gtk.Label(
            label=(
                f"Local Digital Research Books, FlexOS Lab & Local LLM Archive: {root_dir}"
                if root_dir is not None
                else "Set GEM_ARCHIVE_DIR to browse local Digital Research books, manuals, and GGUF models."
            ),
            xalign=0.0,
        )
        hdr.set_line_wrap(True)
        outer.pack_start(hdr, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.NONE)

        if root_dir is not None:
            sections = (
                ("Books", root_dir / "Books", (".pdf",)),
                ("DigitalResearch", root_dir / "DigitalResearch", (".pdf", ".zip")),
                ("Gem HTML Specs", root_dir / "Gem", (".html",)),
                ("Local Zoe LLM Models", root_dir / "zoe-local-llm" / "models", (".gguf", ".task")),
            )
            for sec_name, sec_dir, exts in sections:
                if not sec_dir.is_dir():
                    continue
                try:
                    files = sorted(p for p in sec_dir.rglob("*") if p.is_file() and p.suffix.lower() in exts)
                except Exception:
                    files = []
                for fp in files[:80]:
                    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    row.set_border_width(4)
                    rel = str(fp.relative_to(root_dir))
                    lbl = Gtk.Label(label=f"[{sec_name}] {rel}", xalign=0.0)
                    lbl.set_ellipsize(3)
                    row.pack_start(lbl, True, True, 0)
                    if fp.suffix.lower() in (".pdf", ".html"):
                        b_open = Gtk.Button(label="Open")
                        b_open.get_style_context().add_class("gem-dr-btn")

                        def _open_archive_file(_b: Any, target: str = str(fp)) -> None:
                            if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
                                self._emit_status(f"Test guard: skipped opening {Path(target).name}")
                                return
                            opener = shutil.which("xdg-open")
                            if not opener:
                                self._emit_status("xdg-open not available on PATH.")
                                return
                            try:
                                subprocess.Popen(
                                    [opener, target],
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL,
                                    start_new_session=True,
                                )
                            except Exception as exc:
                                self._emit_status(f"Could not open file: {exc}")

                        b_open.connect("clicked", _open_archive_file)
                        row.pack_end(b_open, False, False, 0)
                    lb.add(row)
        sc.add(lb)
        outer.pack_start(sc, True, True, 0)
        return outer

    def refresh(self) -> None:
        pass
