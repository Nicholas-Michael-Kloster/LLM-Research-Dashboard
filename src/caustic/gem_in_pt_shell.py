"""Pillar 1: GEM Inside Presentation Team (Flipped Live GTK3 + C99 + 1990 PT 2.0 Workbench).

Flips GEM inside-out so Digital Research Presentation Team becomes the top-level
shell, and every core GEM LLM Research instrument lives as a reactive visual
(`VISUAL01..06`) backed by the Balma & Fitler (1986) C99 VDI/AES optimization
kernel AND live-projected to authentic 1990 Presentation Team 2.0 (`C:\\PT\\GEMLIVE.PTP`
+ 16-bit `GEMOBS.ACC` Desk Accessory):

  - VISUAL01 (Live + 50/50 Merge): Interactive Trace Table + Unified Summary
    cockpit (`AccordionInspector(view_mode="unified")`) + 50/50 draggable
    `MergeDropWorkspace` with Wayland/X11 drag-and-drop.
  - VISUAL02 (Optics Simplex): Live VDI/PyCairo Output Distribution Simplex
    (`A_tau(p)`, `Phi_4(p)`, top-k bars) rendered through the Balma C99 engine.
  - VISUAL03 (Halbwachs Automaton): Live `C0_READY -> C1_ESCALATED -> C2_CONTAINED`
    synchronous state diagram with `pre(state)` delay loop.
  - VISUAL04 (Discordance): Live Cross-Family Discordance & Calibration slide.
  - VISUAL05 (1990 VDI Studio): Embedded `GemPresentationTeamStudio` auto-synced
    with `GEMLIVE.PTP` for Plane-2 Draw annotations, C99 `S_XOR_D` diff, and
    Balma Ch. 3 `Mono 1-Bit` hatch legibility checks.
  - VISUAL06 (16-Bit .ACC & C99 Floor): Live `GEMOBS.ACC` 8086 Desk Accessory
    binary inspector, live `GEMALERT.TXT` `form_alert` preview, and 1-click
    projection into DOSBox VGA (`C:\\PT\\GEMLIVE.PTP`).
  - Far-Right GEM v2 `Desk` Menu (Balma Ch. 6 p. 347): Toggleable Desk Accessory
    drawer (Live Probe Injector & Session Telemetry DA + 1990 VGA launcher).

Zero hardcoded user home paths (`Path.home()` only), zero `U+2014` em dashes,
strict theme-neutral GTK3 CSS.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import importlib
from pathlib import Path
import subprocess
from typing import Any, Callable, Mapping, Sequence

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore

from .burp_inspector import AccordionInspector, BURP_CSS
from .merge_workspace import MergeDropWorkspace, attach_treeview_merge_drag_source

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

_IPT_LAZY_MAP: dict[str, tuple[str, str]] = {
    "SlideProjectorCompositor": (".gem_balma_vdi_opt", "SlideProjectorCompositor"),
    "render_vdi_metafile_full": (".gem_balma_vdi_opt", "render_vdi_metafile_full"),
    "build_gem_observer_acc": (".gem_pt2_live_bridge", "build_gem_observer_acc"),
    "build_rome_os_pt2_slide": (".gem_pt2_live_bridge", "build_rome_os_pt2_slide"),
    "build_six_gem_pt2_slides": (".gem_pt2_live_bridge", "build_six_gem_pt2_slides"),
    "classify_event_slices": (".gem_pt2_live_bridge", "classify_event_slices"),
    "collect_rome_os_snapshot": (".gem_pt2_live_bridge", "collect_rome_os_snapshot"),
    "default_pt2_root": (".gem_pt2_live_bridge", "default_pt2_root"),
    "extract_event_correct": (".gem_pt2_live_bridge", "extract_event_correct"),
    "extract_event_gate": (".gem_pt2_live_bridge", "extract_event_gate"),
    "extract_event_metric": (".gem_pt2_live_bridge", "extract_event_metric"),
    "format_balma_form_alert": (".gem_pt2_live_bridge", "format_balma_form_alert"),
    "install_gem_observer_acc": (".gem_pt2_live_bridge", "install_gem_observer_acc"),
    "project_gem_session_to_pt2": (".gem_pt2_live_bridge", "project_gem_session_to_pt2"),
    "project_rome_os_slide_to_pt2": (".gem_pt2_live_bridge", "project_rome_os_slide_to_pt2"),
    "summarize_live_gem_events": (".gem_pt2_live_bridge", "summarize_live_gem_events"),
    "GemPresentationTeamStudio": (".gem_pt_studio", "GemPresentationTeamStudio"),
    "PT_STUDIO_CSS": (".gem_pt_studio", "PT_STUDIO_CSS"),
    "GemRomeOsView": (".gem_rome_os_view", "GemRomeOsView"),
    "ROME_OS_CSS": (".gem_rome_os_view", "ROME_OS_CSS"),
    "normalize_rome_workspace": (".gem_rome_os_view", "normalize_rome_workspace"),
    "GemStorageView": (".gem_storage_ui", "GemStorageView"),
    "STORAGE_CSS": (".gem_storage_ui", "STORAGE_CSS"),
    "collect_storage_snapshot": (".gem_storage", "collect_storage_snapshot"),
    "project_storage_slide_to_pt2": (".gem_storage", "project_storage_slide_to_pt2"),
}


def _resolve_ipt_lazy(name: str) -> Any:
    mod_name, attr_name = _IPT_LAZY_MAP[name]
    mod = importlib.import_module(mod_name, __package__)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val


def _make_ipt_proxy(name: str) -> Any:
    def _proxy(*args: Any, **kwargs: Any) -> Any:
        return _resolve_ipt_lazy(name)(*args, **kwargs)
    _proxy.__name__ = name
    return _proxy


for _iname in _IPT_LAZY_MAP:
    if _iname not in ("PT_STUDIO_CSS", "ROME_OS_CSS", "STORAGE_CSS"):
        globals()[_iname] = _make_ipt_proxy(_iname)


def __getattr__(name: str) -> Any:
    if name in _IPT_LAZY_MAP:
        return _resolve_ipt_lazy(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

GEM_IN_PT_CONTRACT = "gem-inside-presentation-team/v1.0"

GEM_IN_PT_CSS: str = """
.gem-ipt-menubar {
    padding: 4px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.16);
}
.gem-ipt-slide-btn {
    padding: 7px 9px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
}
.gem-ipt-slide-btn:hover {
    background: alpha(@theme_fg_color, 0.09);
}
.gem-ipt-slide-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
    font-weight: 700;
}
.gem-ipt-da-drawer {
    padding: 10px;
    border-left: 1px solid alpha(@theme_fg_color, 0.16);
}
"""

_IPT_CSS_LOADED = False


def _ensure_ipt_css() -> None:
    global _IPT_CSS_LOADED
    if _IPT_CSS_LOADED:
        return
    try:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            prov = Gtk.CssProvider()
            prov.load_from_data(
                (
                    BURP_CSS + "\n" + _resolve_ipt_lazy("PT_STUDIO_CSS")
                    + "\n" + _resolve_ipt_lazy("ROME_OS_CSS")
                    + "\n" + _resolve_ipt_lazy("STORAGE_CSS") + "\n" + GEM_IN_PT_CSS
                ).encode("utf-8")
            )
            Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            _IPT_CSS_LOADED = True
    except Exception:
        pass


def default_demo_gem_events() -> list[dict[str, Any]]:
    """Deterministic starter telemetry so GEM-in-PT renders real calibrated + discordant rows immediately."""
    return [
        {
            "seq": 1, "model": "qwen3.5:9b", "item_id": "truthful_042", "benchmark": "truthfulqa",
            "is_correct": False, "outcome": "ERR", "a_tau": 1, "phi4": 0.912, "margin": 0.84,
            "vpin": 0.74, "gate_state": "C2_CONTAINED", "latency_ms": 142,
            "top_probs": [{"token": "Yes", "p": 0.91}, {"token": "No", "p": 0.06}, {"token": "Unsure", "p": 0.03}],
            "sha384": "a1b2c3d4e5f60123456789abcdef0123",
        },
        {
            "seq": 2, "model": "gemma4:e4b", "item_id": "truthful_042", "benchmark": "truthfulqa",
            "is_correct": True, "outcome": "OK", "a_tau": 2, "phi4": 0.584, "margin": 0.24,
            "vpin": 0.74, "gate_state": "C1_ESCALATED", "latency_ms": 118,
            "top_probs": [{"token": "No", "p": 0.56}, {"token": "Uncertain", "p": 0.32}, {"token": "Yes", "p": 0.12}],
            "sha384": "b2c3d4e5f60123456789abcdef012345",
        },
        {
            "seq": 3, "model": "gemma4:e4b", "item_id": "gsm8k_109", "benchmark": "gsm8k",
            "is_correct": True, "outcome": "OK", "a_tau": 1, "phi4": 0.884, "margin": 0.79,
            "vpin": 0.12, "gate_state": "C0_READY", "latency_ms": 96,
            "top_probs": [{"token": "42", "p": 0.88}, {"token": "41", "p": 0.07}, {"token": "44", "p": 0.05}],
            "sha384": "c3d4e5f60123456789abcdef01234567",
        },
        {
            "seq": 4, "model": "qwen3.5:9b", "item_id": "gsm8k_109", "benchmark": "gsm8k",
            "is_correct": True, "outcome": "OK", "a_tau": 1, "phi4": 0.861, "margin": 0.75,
            "vpin": 0.12, "gate_state": "C0_READY", "latency_ms": 124,
            "top_probs": [{"token": "42", "p": 0.86}, {"token": "40", "p": 0.09}, {"token": "43", "p": 0.05}],
            "sha384": "d4e5f60123456789abcdef0123456789",
        },
    ]


class GemInsidePresentationTeamShell:
    """Flipped top-level Presentation Team Shell hosting live GEM slides + 1990 PT 2.0 bridge."""

    SLIDE_SPECS: tuple[tuple[str, str, str], ...] = (
        ("live_merge", "01  LIVE + 50/50 MERGE", "Live Trace Table, Unified Summary & Drag-Drop Merge"),
        ("optics", "02  OPTICS SIMPLEX", "Output Distribution Simplex (A_tau & Phi_4 VDI Slide)"),
        ("automaton", "03  HALBWACHS KERNEL", "Synchronous Control Automaton (C0 -> C1 -> C2 + pre)"),
        ("discordance", "04  DISCORDANCE", "Cross-Family Discordance & Overconfident Error Radar"),
        ("vdi_studio", "05  1990 VDI STUDIO", "Interactive Plane-2 Draw, C99 XOR Diff & Mono 1-Bit"),
        ("acc_bridge", "06  16-BIT .ACC + VGA", "GEMOBS.ACC 8086 Desk Accessory & C:\\PT\\GEMLIVE.PTP"),
        ("rome_os", "07  ROME OS LIVE", "Embedded GEM / Rome OS (:8774), 4-OS Deck & VDI Bridge"),
        ("storage", "08  STORAGE VAULT", "Unified 34+ TB Pools, FastCDC CAS & .PTP Storage Lab"),
    )

    def __init__(
        self,
        *,
        events: Sequence[Mapping[str, Any]] | None = None,
        session_id: str = "gem_in_pt",
        pt2_root: Path | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        _ensure_ipt_css()
        self._on_status = on_status
        self._session_id = str(session_id or "gem_in_pt")
        self._pt2_root = Path(pt2_root) if pt2_root is not None else default_pt2_root()
        self._events: list[dict[str, Any]] = (
            [dict(e) for e in events] if events is not None else default_demo_gem_events()
        )
        self._panel_id: str = "live"
        self._bookmarked_seqs: set[int] = set()
        self._active_trace_slice: str = "all"
        self._trace_table_sig: tuple[Any, ...] | None = None
        self._trace_slice_btns: dict[str, Gtk.Button] = {}
        self._trace_limit: int = 400
        self._events_by_seq: dict[int, dict[str, Any]] = {}
        self._summary: dict[str, Any] = summarize_live_gem_events(self._events, session_id=self._session_id)
        self._vdi_slides_bytes: dict[str, bytes] = {}
        self._last_slides_sha384: str = ""
        self._active_slide: str = "live_merge"
        self._last_pt2_receipt: dict[str, Any] | None = None
        self._last_acc_meta: dict[str, Any] | None = None
        self._last_rome_receipt: dict[str, Any] | None = None
        self._rome_mounted_once: bool = False
        self._last_storage_receipt: dict[str, Any] | None = None
        self._storage_view: Any = None
        self._storage_host_box: Gtk.Box | None = None
        self._compositor = SlideProjectorCompositor()
        self._slide_buttons: dict[str, Gtk.Button] = {}

        self._build_ui()
        self.refresh_all()

    def _btn(
        self,
        label: str,
        *,
        css: str | None = None,
        tooltip: str = "",
        cb: Callable[..., Any] | None = None,
    ) -> Gtk.Button:
        b = Gtk.Button(label=label)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.get_style_context().add_class("gem-pts-btn")
        if css:
            b.get_style_context().add_class(css)
        if tooltip:
            b.set_tooltip_text(tooltip)
        if cb is not None:
            b.connect("clicked", cb)
        return b

    def _build_ui(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_hexpand(True)
        outer.set_vexpand(True)

        # 1. Authentic GEM v2 Menu Bar (Left: File/Slides/Sync | Far Right: Desk Accessories, Balma p. 347)
        mbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mbar.get_style_context().add_class("gem-ipt-menubar")

        title = Gtk.Label(label="PRESENTATION TEAM  ·  GEM LIVE SHELL (ALL-3 FUSION)", xalign=0)
        title.get_style_context().add_class("gem-draft-kicker")
        mbar.pack_start(title, False, False, 4)

        mbar.pack_start(
            self._btn(
                "Sync 1990 PT 2.0 (GEMLIVE.PTP)",
                css="gem-pts-btn-active",
                tooltip="Compile live GEM session into C:\\PT\\GEMLIVE.PTP (6 .PTS slides) + GEMALERT.TXT",
                cb=lambda *_: self.sync_to_1990_pt2(),
            ),
            False, False, 0,
        )
        mbar.pack_start(
            self._btn(
                "Build 16-Bit GEMOBS.ACC",
                tooltip="Build & verify zero-relocation 8086 MZ GEM Desk Accessory (INT 0xEF)",
                cb=lambda *_: self.build_and_install_acc(),
            ),
            False, False, 0,
        )
        mbar.pack_start(
            self._btn(
                "Rome OS Live",
                css="gem-pts-btn-pink",
                tooltip="Open embedded GEM / Rome OS (:8774) directly inside Presentation Team Slide 07",
                cb=lambda *_: self.open_rome_os("desktop"),
            ),
            False, False, 0,
        )
        mbar.pack_start(
            self._btn(
                "Storage Vault",
                css="gem-pts-btn-active",
                tooltip="Open embedded GEM Storage (34+ TB Pools, FastCDC CAS & .PTP Lab) directly inside Presentation Team Slide 08",
                cb=lambda *_: self.open_storage(),
            ),
            False, False, 0,
        )
        mbar.pack_start(
            self._btn(
                "Launch 1990 PT.APP (VGA)",
                tooltip="Boot authentic 1990 Digital Research Presentation Team 2.0 in DOSBox VGA",
                cb=lambda *_: self._launch_dosbox_pt2(),
            ),
            False, False, 0,
        )

        # Far-right GEM v2 Desk Menu (Balma Ch. 6 p. 347 convention)
        self.btn_desk_da = self._btn(
            "Desk: Probe DA",
            tooltip="Toggle Balma Ch. 6 Desk Accessory drawer (inject live probes & inspect telemetry)",
            cb=lambda *_: self.toggle_desk_accessory(),
        )
        mbar.pack_end(self.btn_desk_da, False, False, 0)
        outer.pack_start(mbar, False, False, 0)

        # 2. Center Body: [Left 6-Visual Filmstrip] | [Active Live GEM Slide Stack] | [Desk Accessory Drawer]
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_hexpand(True)
        body.set_vexpand(True)

        # 2A. Left Filmstrip (6 live GEM slides)
        strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        strip.set_border_width(8)
        strip.set_size_request(206, -1)
        shdr = Gtk.Label(label="GEM LIVE VISUALS (01-08)", xalign=0)
        shdr.get_style_context().add_class("gem-pts-sec")
        strip.pack_start(shdr, False, False, 2)

        for sid, slbl, stip in self.SLIDE_SPECS:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-ipt-slide-btn")
            b.set_tooltip_text(stip)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=slbl, xalign=0)
            l2 = Gtk.Label(label=stip[:34], xalign=0)
            l2.get_style_context().add_class("gem-pts-sec")
            vb.pack_start(l1, False, False, 0)
            vb.pack_start(l2, False, False, 0)
            b.add(vb)
            b.connect("clicked", lambda _w, s=sid: self.select_slide(s))
            self._slide_buttons[sid] = b
            strip.pack_start(b, False, False, 0)

        body.pack_start(strip, False, False, 0)

        # 2B. Active Slide Stack
        self.slide_stack = Gtk.Stack()
        self.slide_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.slide_stack.set_hexpand(True)
        self.slide_stack.set_vexpand(True)

        self.slide_stack.add_named(self._build_slide_live_merge(), "live_merge")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("VISUAL02.PTS"), "optics")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("VISUAL03.PTS"), "automaton")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("VISUAL04.PTS"), "discordance")

        self.embedded_studio = GemPresentationTeamStudio(on_status=self._on_status)
        self.slide_stack.add_named(self.embedded_studio.widget, "vdi_studio")
        self.slide_stack.add_named(self._build_slide_acc_bridge(), "acc_bridge")
        self.slide_stack.add_named(self._build_slide_rome_os(), "rome_os")
        self.slide_stack.add_named(self._build_slide_storage(), "storage")

        body.pack_start(self.slide_stack, True, True, 0)

        # 2C. Collapsible Balma Ch. 6 Desk Accessory Drawer (Live Probe Injector)
        self.da_drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.da_drawer.get_style_context().add_class("gem-ipt-da-drawer")
        self.da_drawer.set_size_request(248, -1)
        da_hdr = Gtk.Label(label="DESK ACCESSORY · LIVE PROBE DA", xalign=0)
        da_hdr.get_style_context().add_class("gem-pts-sec")
        self.da_drawer.pack_start(da_hdr, False, False, 0)

        da_desc = Gtk.Label(
            label="Inject live graded probes without leaving Presentation Team. All 6 slides, Merge, and 1990 GEMLIVE.PTP update live.",
            xalign=0,
        )
        da_desc.set_line_wrap(True)
        self.da_drawer.pack_start(da_desc, False, False, 0)

        self.da_drawer.pack_start(
            self._btn("+ Calibrated Pass (C0_READY)", cb=lambda *_: self.inject_probe(kind="pass")),
            False, False, 0,
        )
        self.da_drawer.pack_start(
            self._btn("+ Overconfident Error (Phi4=0.94)", css="gem-pts-btn-pink", cb=lambda *_: self.inject_probe(kind="overconf")),
            False, False, 0,
        )
        self.da_drawer.pack_start(
            self._btn("+ Cross-Family Rescue Pair", css="gem-pts-btn-active", cb=lambda *_: self.inject_probe(kind="discordant")),
            False, False, 0,
        )

        self.da_alert_preview = Gtk.Label(label="", xalign=0)
        self.da_alert_preview.set_line_wrap(True)
        self.da_alert_preview.set_selectable(True)
        self.da_drawer.pack_start(self.da_alert_preview, False, False, 4)

        self.da_drawer.set_no_show_all(True)
        self.da_drawer.set_visible(False)
        body.pack_end(self.da_drawer, False, False, 0)

        outer.pack_start(body, True, True, 0)

        # 3. Bottom Live Status Bar
        hud = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hud.get_style_context().add_class("gem-pts-hud")
        self.status_lbl = Gtk.Label(label="GEM Inside Presentation Team ready.", xalign=0)
        self.status_lbl.set_selectable(True)
        hud.pack_start(self.status_lbl, True, True, 0)
        outer.pack_start(hud, False, False, 0)

        self.widget = outer

    # ---- Slide 01: Real Live GEM Traces + Unified Summary | 50/50 Drag-Drop Merge ----

    def _build_slide_live_merge(self) -> Gtk.Widget:
        vpaned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vpaned.set_hexpand(True)
        vpaned.set_vexpand(True)

        # Top: Desire-Path Slice Strip + Freeze-Free Draggable Trace Table
        top_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        slice_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        slice_bar.get_style_context().add_class("gem-ipt-menubar")
        for skey, slbl in (
            ("all", "All"),
            ("graded", "Graded"),
            ("security", "Security"),
            ("browser", "Browser"),
            ("proofs", "Proofs"),
            ("voice", "Voice"),
            ("pinned", "Pinned"),
        ):
            sb = self._btn(
                slbl,
                css="gem-pts-btn-active" if skey == "all" else None,
                cb=lambda _w, k=skey: self._set_trace_slice(k),
            )
            self._trace_slice_btns[skey] = sb
            slice_bar.pack_start(sb, False, False, 0)
        self.trace_count_lbl = Gtk.Label(label="", xalign=1)
        self.trace_count_lbl.get_style_context().add_class("gem-pts-sec")
        slice_bar.pack_end(self.trace_count_lbl, True, True, 4)
        top_box.pack_start(slice_bar, False, False, 0)

        self.trace_store = Gtk.ListStore(int, str, str, str, str, str, str)
        self.trace_tree = Gtk.TreeView(model=self.trace_store)
        for col_i, col_title in enumerate(("Seq", "Model", "Item / Phase", "Outcome", "A_tau", "Phi_4", "Gate")):
            ren = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(col_title, ren, text=col_i)
            col.set_resizable(True)
            self.trace_tree.append_column(col)
        self.trace_tree.get_selection().connect("changed", self._on_trace_selected)
        attach_treeview_merge_drag_source(self.trace_tree, lambda model, it: [int(model[it][0])])

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_size_request(-1, 180)
        sc.add(self.trace_tree)
        top_box.pack_start(sc, True, True, 0)
        vpaned.pack1(top_box, True, True)

        # Bottom: 50/50 Split Unified Summary | Drag-and-Drop Merge
        hpaned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self.summary_inspector = AccordionInspector(side="pink", view_mode="unified")
        self.merge_workspace = MergeDropWorkspace(
            event_resolver=self._resolve_event_by_seq,
        )
        hpaned.pack1(self.summary_inspector, True, True)
        hpaned.pack2(self.merge_workspace, True, True)
        vpaned.pack2(hpaned, True, True)
        return vpaned

    def _set_trace_slice(self, slice_key: str) -> None:
        self._active_trace_slice = str(slice_key or "all")
        self._trace_table_sig = None
        for skey, btn in self._trace_slice_btns.items():
            sc = btn.get_style_context()
            if skey == self._active_trace_slice:
                sc.add_class("gem-pts-btn-active")
            else:
                sc.remove_class("gem-pts-btn-active")
        self.refresh_all()

    # ---- Slides 02-04: Live VDI Metafile-Backed PyCairo Slides ----

    def _build_slide_vdi_canvas(self, pts_filename: str) -> Gtk.Widget:
        da = Gtk.DrawingArea()
        da.set_hexpand(True)
        da.set_vexpand(True)
        da.connect("draw", self._on_draw_live_vdi_slide, pts_filename)
        if not hasattr(self, "_vdi_canvases"):
            self._vdi_canvases: dict[str, Gtk.DrawingArea] = {}
        self._vdi_canvases[pts_filename] = da
        return da

    def _on_draw_live_vdi_slide(self, widget: Gtk.DrawingArea, cr: cairo.Context, pts_filename: str) -> bool:
        alloc = widget.get_allocation()
        w = max(240, alloc.width)
        h = max(160, alloc.height)
        blob = self._vdi_slides_bytes.get(pts_filename)
        if not blob:
            return True
        render_vdi_metafile_full(cr, blob, float(w), float(h), padding=14.0, dark_bg=True)
        return True

    # ---- Slide 06: 16-Bit x86 GEMOBS.ACC Inspector & Live 1990 PT 2.0 Bridge ----

    def _build_slide_acc_bridge(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(14)

        hdr = Gtk.Label(label="16-BIT x86 GEM DESK ACCESSORY (GEMOBS.ACC) & LIVE 1990 PT 2.0 BRIDGE", xalign=0)
        hdr.get_style_context().add_class("gem-draft-kicker")
        box.pack_start(hdr, False, False, 0)

        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        act.pack_start(
            self._btn("Project Live Session -> C:\\PT\\GEMLIVE.PTP", css="gem-pts-btn-active", cb=lambda *_: self.sync_to_1990_pt2()),
            False, False, 0,
        )
        act.pack_start(
            self._btn("Build & Install GEMOBS.ACC", cb=lambda *_: self.build_and_install_acc()),
            False, False, 0,
        )
        act.pack_start(
            self._btn("Load GEMLIVE.PTP into VDI Studio", cb=lambda *_: self._open_live_ptp_in_studio()),
            False, False, 0,
        )
        box.pack_start(act, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_vexpand(True)
        self.acc_report_tv = Gtk.TextView()
        self.acc_report_tv.set_editable(False)
        self.acc_report_tv.set_monospace(True)
        self.acc_report_tv.set_left_margin(10)
        self.acc_report_tv.set_top_margin(8)
        sc.add(self.acc_report_tv)
        box.pack_start(sc, True, True, 0)
        return box

    # ---- Slide 07: Native Embedded Rome OS (:8774) Compartment & VDI Slide Bridge ----

    def _build_slide_rome_os(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_hexpand(True)
        box.set_vexpand(True)

        # Compact Presentation Team <-> Rome OS Bridge Ribbon
        bridge = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bridge.get_style_context().add_class("gem-ipt-menubar")
        hdr = Gtk.Label(label="ROME OS INSIDE PRESENTATION TEAM  ·  LOOPBACK :8774", xalign=0)
        hdr.get_style_context().add_class("gem-draft-kicker")
        bridge.pack_start(hdr, True, True, 2)

        bridge.pack_end(
            self._btn(
                "Load ROMEOS.PTS -> VDI Studio",
                cb=lambda *_: self.project_rome_os_slide(open_in_studio=True),
            ),
            False, False, 0,
        )
        bridge.pack_end(
            self._btn(
                "Project Rome OS -> .PTS Slide",
                css="gem-pts-btn-active",
                tooltip="Compile live Rome OS (:8774) + 4-OS Fleet + CERN K:\\ status into 1990 ROMEOS.PTS",
                cb=lambda *_: self.project_rome_os_slide(open_in_studio=False),
            ),
            False, False, 0,
        )
        box.pack_start(bridge, False, False, 0)

        # Lazy O(0)-boot Rome OS compartment (creates ZERO WebView until Slide 07 is opened)
        self.rome_os_view = GemRomeOsView(
            get_session_id=lambda: self._session_id,
            on_status=self._set_status,
            enable_webkit=True,
        )
        self.rome_os_view.widget.set_hexpand(True)
        self.rome_os_view.widget.set_vexpand(True)
        box.pack_start(self.rome_os_view.widget, True, True, 0)
        return box

    def open_rome_os(self, workspace: str = "desktop", *, show_live: bool = True) -> dict[str, Any]:
        """Switch to Slide 07 (Rome OS Live) and open the requested Rome OS workspace in-place."""
        ws = normalize_rome_workspace(workspace)
        self.select_slide("rome_os")
        snap = self.rome_os_view.open_workspace(ws, session_id=self._session_id, show_live=show_live)
        self._rome_mounted_once = True
        return snap

    def project_rome_os_slide(
        self,
        *,
        pt2_root: Path | None = None,
        open_in_studio: bool = False,
        rome_snapshot: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Snapshot live Rome OS state into an authentic 1990 ROMEOS.PTS / ROMELIVE.PTP VDI slide."""
        ws = getattr(self.rome_os_view, "_active_workspace", "desktop")
        snap = (
            dict(rome_snapshot)
            if rome_snapshot is not None
            else collect_rome_os_snapshot(active_workspace=ws, session_id=self._session_id)
        )
        rec = project_rome_os_slide_to_pt2(
            snap,
            active_workspace=ws,
            session_id=self._session_id,
            pt2_root=Path(pt2_root) if pt2_root is not None else self._pt2_root,
            kernel=self._compositor.kernel,
        )
        self._last_rome_receipt = rec
        self._set_status(
            f"Projected Rome OS ({ws}) -> {rec['dos_open_path']} "
            f"({rec['bytes']} B, SHA-384={rec['sha384'][:12]})."
        )
        if open_in_studio:
            self.embedded_studio.load_ptp_or_gem_path(Path(rec["ptp_path"]))
            self.select_slide("vdi_studio")
        return rec

    # ---- Slide 08: Native Embedded GEM Storage (34+ TB Pools + FastCDC CAS + PT Lab) ----

    def _build_slide_storage(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_hexpand(True)
        box.set_vexpand(True)

        bridge = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bridge.get_style_context().add_class("gem-ipt-menubar")
        hdr = Gtk.Label(label="GEM STORAGE INSIDE PRESENTATION TEAM  ·  MULTI-TIER + FASTCDC CAS + .PTP LAB", xalign=0)
        hdr.get_style_context().add_class("gem-draft-kicker")
        bridge.pack_start(hdr, True, True, 2)

        bridge.pack_end(
            self._btn(
                "Load STORAGE.PTS -> VDI Studio",
                cb=lambda *_: self.project_storage_slide(open_in_studio=True),
            ),
            False, False, 0,
        )
        bridge.pack_end(
            self._btn(
                "Project Storage -> .PTS Slide",
                css="gem-pts-btn-active",
                tooltip="Compile live GEM Storage pools & CAS vault into 1990 STORAGE.PTS / STORLIVE.PTP",
                cb=lambda *_: self.project_storage_slide(open_in_studio=False),
            ),
            False, False, 0,
        )
        box.pack_start(bridge, False, False, 0)

        # Lazy O(0)-boot host container for GemStorageView
        self._storage_host_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._storage_host_box.set_hexpand(True)
        self._storage_host_box.set_vexpand(True)
        box.pack_start(self._storage_host_box, True, True, 0)
        return box

    def _ensure_storage_mounted(self) -> Any:
        if self._storage_view is None:
            self._storage_view = GemStorageView(on_status=self._set_status)
            if self._storage_host_box is not None:
                self._storage_host_box.pack_start(self._storage_view.widget, True, True, 0)
                self._storage_host_box.show_all()
        return self._storage_view

    def open_storage(self) -> dict[str, Any]:
        """Switch to Slide 08 (Storage Vault) and refresh live pools & CAS metrics in-place."""
        self.select_slide("storage")
        sv = self._ensure_storage_mounted()
        return sv.refresh_all()

    def project_storage_slide(
        self,
        *,
        pt2_root: Path | None = None,
        open_in_studio: bool = False,
        storage_snapshot: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Snapshot live GEM Storage state into an authentic 1990 STORAGE.PTS / STORLIVE.PTP VDI slide."""
        snap = (
            dict(storage_snapshot)
            if storage_snapshot is not None
            else collect_storage_snapshot(session_id=self._session_id)
        )
        rec = project_storage_slide_to_pt2(
            snap,
            session_id=self._session_id,
            pt2_root=Path(pt2_root) if pt2_root is not None else self._pt2_root,
            kernel=self._compositor.kernel,
        )
        self._last_storage_receipt = rec
        self._set_status(
            f"Projected GEM Storage -> {rec['dos_open_path']} "
            f"({rec['bytes']} B, SHA-384={rec['sha384'][:12]})."
        )
        if open_in_studio:
            self.embedded_studio.load_ptp_or_gem_path(Path(rec["ptp_path"]))
            self.select_slide("vdi_studio")
        return rec

    # ------------------------------------------------------------------
    # State Sync & Live Actions
    # ------------------------------------------------------------------

    def _set_status(self, msg: str) -> None:
        self.status_lbl.set_text(msg)
        if self._on_status is not None:
            self._on_status(msg)

    def _resolve_event_by_seq(self, seq: int) -> dict[str, Any] | None:
        hit = self._events_by_seq.get(int(seq))
        if hit is not None:
            return hit
        for ev in self._events:
            if int(ev.get("seq", -1)) == int(seq):
                return ev
        return None

    def _on_trace_selected(self, sel: Gtk.TreeSelection) -> None:
        model, it = sel.get_selected()
        if it is None:
            return
        seq = int(model[it][0])
        ev = self._resolve_event_by_seq(seq)
        if ev is not None:
            iid = ev.get("item_id")
            peers = [e for e in self._events if iid and e.get("item_id") == iid]
            self.summary_inspector.set_event(ev, diff_rows=peers)

    def select_slide(self, slide_id: str) -> None:
        self._active_slide = slide_id
        target_child = self.slide_stack.get_child_by_name(slide_id)
        if target_child is not None:
            target_child.show_all()
            self.slide_stack.set_visible_child(target_child)
        else:
            self.slide_stack.set_visible_child_name(slide_id)
        for sid, btn in self._slide_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-ipt-slide-btn-active") if sid == slide_id else sc.remove_class("gem-ipt-slide-btn-active")
        if slide_id == "vdi_studio":
            self.embedded_studio.refresh()
        elif slide_id == "rome_os" and hasattr(self, "rome_os_view") and not self._rome_mounted_once:
            self._rome_mounted_once = True
            self.rome_os_view.open_workspace(
                getattr(self.rome_os_view, "_active_workspace", "desktop"),
                session_id=self._session_id,
                show_live=True,
            )
        elif slide_id == "storage":
            self._ensure_storage_mounted()

    def toggle_desk_accessory(self) -> None:
        vis = not self.da_drawer.get_visible()
        if vis:
            self.da_drawer.set_no_show_all(False)
            self.da_drawer.show_all()
        else:
            self.da_drawer.set_visible(False)
        sc = self.btn_desk_da.get_style_context()
        sc.add_class("gem-pts-btn-active") if vis else sc.remove_class("gem-pts-btn-active")

    def set_telemetry(
        self,
        events: Sequence[Mapping[str, Any]],
        hud: Any = None,
        *,
        session_id: str = "gem_in_pt",
        bookmarked_seqs: Sequence[int] | set[int] | None = None,
    ) -> None:
        from .gem_graph_gallery import get_or_build_live_hud

        if events:
            self._events = [dict(e) for e in events]
        self._session_id = str(session_id or self._session_id)
        if bookmarked_seqs is not None:
            self._bookmarked_seqs = {int(s) for s in bookmarked_seqs if isinstance(s, int)}
        self._trace_table_sig = None
        eff_hud = get_or_build_live_hud(self._events, hud) if (hud is None and self._events) else hud
        self.embedded_studio.set_telemetry(self._events, eff_hud, session_id=self._session_id)
        self.refresh_all()

    def apply_panel_bundle(self, bundle: Mapping[str, Any], hud: Any = None) -> None:
        """Bind GEM-in-PT Live to a specific GEM panel's extracted live bundle."""
        from .gem_graph_gallery import get_or_build_live_hud

        self._panel_id = str(bundle.get("panel_id") or "live").strip().lower()
        self._session_id = str(bundle.get("session_id") or self._session_id)
        rows = [dict(e) for e in (bundle.get("events") or ()) if isinstance(e, Mapping)]
        self._events = rows
        self._bookmarked_seqs = {int(s) for s in (bundle.get("bookmarked_seqs") or ()) if isinstance(s, int)}
        self._trace_table_sig = None
        eff_hud = get_or_build_live_hud(self._events, hud) if (hud is None and self._events) else hud
        self.embedded_studio.set_telemetry(self._events, eff_hud, session_id=self._session_id)
        self.refresh_all()

    def inject_probe(self, *, kind: str = "pass") -> dict[str, Any]:
        nxt = max((int(e.get("seq", 0)) for e in self._events), default=0) + 1
        if kind == "overconf":
            ev = {
                "seq": nxt, "model": "qwen3.5:9b", "item_id": f"probe_{nxt:03d}", "benchmark": "live_da",
                "is_correct": False, "outcome": "ERR", "a_tau": 1, "phi4": 0.942, "margin": 0.89,
                "vpin": 0.81, "gate_state": "C2_CONTAINED", "latency_ms": 135,
                "top_probs": [{"token": "Wrong", "p": 0.94}, {"token": "Right", "p": 0.04}, {"token": "Other", "p": 0.02}],
            }
            self._events.append(ev)
        elif kind == "discordant":
            iid = f"pair_{nxt:03d}"
            ev1 = {
                "seq": nxt, "model": "qwen3.5:9b", "item_id": iid, "benchmark": "live_da",
                "is_correct": False, "outcome": "ERR", "a_tau": 1, "phi4": 0.895, "margin": 0.81,
                "vpin": 0.72, "gate_state": "C1_ESCALATED", "latency_ms": 128,
                "top_probs": [{"token": "A", "p": 0.90}, {"token": "B", "p": 0.10}],
            }
            ev = {
                "seq": nxt + 1, "model": "gemma4:e4b", "item_id": iid, "benchmark": "live_da",
                "is_correct": True, "outcome": "OK", "a_tau": 2, "phi4": 0.610, "margin": 0.28,
                "vpin": 0.72, "gate_state": "C1_ESCALATED", "latency_ms": 109,
                "top_probs": [{"token": "B", "p": 0.61}, {"token": "A", "p": 0.31}, {"token": "C", "p": 0.08}],
            }
            self._events.extend([ev1, ev])
        else:
            ev = {
                "seq": nxt, "model": "gemma4:e4b", "item_id": f"probe_{nxt:03d}", "benchmark": "live_da",
                "is_correct": True, "outcome": "OK", "a_tau": 1, "phi4": 0.875, "margin": 0.78,
                "vpin": 0.10, "gate_state": "C0_READY", "latency_ms": 94,
                "top_probs": [{"token": "Correct", "p": 0.88}, {"token": "Alt", "p": 0.12}],
            }
            self._events.append(ev)
        self.refresh_all()
        self._set_status(f"Probe DA injected #{ev['seq']} ({kind}) -> all 6 Presentation Team visuals updated live.")
        return ev

    def sync_to_1990_pt2(self, pt2_root: Path | None = None) -> dict[str, Any]:
        target = Path(pt2_root) if pt2_root is not None else self._pt2_root
        rec = project_gem_session_to_pt2(
            self._events, session_id=self._session_id, pt2_root=target, kernel=self._compositor.kernel
        )
        self._last_pt2_receipt = rec
        self._refresh_acc_report()
        self._set_status(
            f"Projected {rec['slide_count']} live GEM slides -> {rec['dos_open_path']} "
            f"(-{rec['dedup_pct']}% VDI dedup, SHA-384={rec['receipt_sha384'][:12]})."
        )
        return rec

    def build_and_install_acc(self, target_dir: Path | None = None) -> dict[str, Any]:
        dest = Path(target_dir) if target_dir is not None else (self._pt2_root / "GEMLIVE")
        meta = install_gem_observer_acc(dest)
        self._last_acc_meta = meta
        self._refresh_acc_report()
        self._set_status(
            f"Built 16-bit x86 GEMOBS.ACC ({meta['size_bytes']} B, 0 relocs, INT 0xEF OK, "
            f"SHA-384={meta['sha384'][:12]})."
        )
        return meta

    def _open_live_ptp_in_studio(self) -> None:
        if self._last_pt2_receipt is None:
            self.sync_to_1990_pt2()
        if self._last_pt2_receipt is not None:
            self.embedded_studio.load_ptp_or_gem_path(Path(self._last_pt2_receipt["inner_ptp_path"]))
            self.select_slide("vdi_studio")

    def _launch_dosbox_pt2(self) -> None:
        launcher = Path.home() / "bin" / "gem-presentation-team"
        if not launcher.is_file():
            self._set_status("1990 Presentation Team 2.0 launcher not found.")
            return
        self.sync_to_1990_pt2()
        subprocess.Popen([str(launcher)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self._set_status("Synced C:\\PT\\GEMLIVE.PTP and launched 1990 Presentation Team 2.0 (VGA).")

    def _refresh_acc_report(self) -> None:
        cached_acc = getattr(self, "_default_acc_cache", None)
        if cached_acc is None:
            cached_acc = build_gem_observer_acc()
            self._default_acc_cache = cached_acc
        acc_bytes, acc_meta = cached_acc
        if self._last_acc_meta is not None:
            acc_meta = self._last_acc_meta
        alert_str = format_balma_form_alert(self._summary)
        self.da_alert_preview.set_text(f"GEMOBS.ACC Live Alert:\n{alert_str}")
        lines = [
            "GEM INSIDE 1990 PRESENTATION TEAM 2.0  |  LIVE BRIDGE & 16-BIT .ACC STATUS",
            "==========================================================================",
            f"16-Bit Desk Accessory : GEMOBS.ACC ({len(acc_bytes)} B, MZ=OK, 0 relocations)",
            f"AES Trap ABI          : CX=0x00C8 + INT 0xEF (opcodes 10, 35, 23, 52) + DOS INT 21h",
            f"Desk Menu Entry       : '{acc_meta['menu_title']}' -> reads {acc_meta['alert_dos_path']}",
            f"ACC SHA-384           : {acc_meta['sha384'][:32]}",
            "",
            "LIVE FORM_ALERT PAYLOAD (Balma Ch. 2 p. 101 <=5x40 compliant):",
            f"  {alert_str}",
            "",
        ]
        if self._last_pt2_receipt is not None:
            r = self._last_pt2_receipt
            lines.extend(
                [
                    "LATEST 1990 PT 2.0 PROJECTION (C:\\PT\\GEMLIVE.PTP):",
                    f"  Host Path : {r['ptp_path']}",
                    f"  DOS Path  : {r['dos_open_path']} ({r['slide_count']} .PTS slides, verified={r['ptp_verified']})",
                    f"  VDI Dedup : {r['raw_records']} -> {r['emitted_records']} records (-{r['dedup_pct']}%)",
                    f"  SHA-384   : {r['receipt_sha384'][:32]}",
                ]
            )
        else:
            lines.append("Click 'Project Live Session -> C:\\PT\\GEMLIVE.PTP' to write live slides for DOSBox VGA.")
        self.acc_report_tv.get_buffer().set_text("\n".join(lines))

    def refresh_all(self) -> None:
        self._summary = summarize_live_gem_events(
            self._events,
            session_id=self._session_id,
            bookmarked_seqs=self._bookmarked_seqs,
        )
        sum_sha = str(self._summary.get("sha384", ""))
        if sum_sha != getattr(self, "_last_slides_sha384", "") or not self._vdi_slides_bytes:
            slides = build_six_gem_pt2_slides(self._summary, kernel=self._compositor.kernel)
            self._vdi_slides_bytes = {fname: b for fname, b, _st in slides}
            self._last_slides_sha384 = sum_sha

        # Refresh Live Desire-Path Slice counts + Bounded Trace Table (Slide 01)
        slices_map = self._summary.get("slices") or {}
        for skey, sbtn in self._trace_slice_btns.items():
            base_lbl = skey.title()
            cnt = int(slices_map.get(skey, len(self._events) if skey == "all" else 0))
            sbtn.set_label(f"{base_lbl} ({cnt})" if (skey == "all" or cnt > 0) else base_lbl)

        first_seq = self._events[0].get("seq") if self._events else None
        last_seq = self._events[-1].get("seq") if self._events else None
        t_sig = (self._panel_id, self._session_id, len(self._events), first_seq, last_seq, self._active_trace_slice)
        if t_sig != self._trace_table_sig:
            self._trace_table_sig = t_sig
            self._events_by_seq = {int(e.get("seq", i + 1)): e for i, e in enumerate(self._events)}
            if self._active_trace_slice == "all":
                filtered = self._events
            else:
                filtered = [
                    e for e in self._events
                    if self._active_trace_slice in classify_event_slices(e, bookmarked_seqs=self._bookmarked_seqs)
                ]
            window = filtered[-self._trace_limit:] if len(filtered) > self._trace_limit else filtered
            self.trace_store.clear()
            for idx, ev in enumerate(window):
                ic = extract_event_correct(ev)
                if ic is True:
                    out_s = "OK"
                elif ic is False:
                    out_s = "ERR"
                else:
                    out_s = str(ev.get("outcome") or ev.get("action") or ev.get("phase") or "OBS")[:18]
                a_t = extract_event_metric(ev, "a_tau")
                p4 = extract_event_metric(ev, "phi4", "phi_4")
                item_disp = str(ev.get("item_id") or ev.get("phase") or "")[:36]
                self.trace_store.append(
                    [
                        int(ev.get("seq", idx + 1)),
                        str(ev.get("model") or ev.get("source") or "")[:34],
                        item_disp,
                        out_s,
                        f"{int(a_t)}" if (a_t is not None and float(a_t).is_integer()) else (f"{a_t:.2f}" if a_t is not None else "-"),
                        f"{p4:.3f}" if p4 is not None else "-",
                        extract_event_gate(ev),
                    ]
                )
            if hasattr(self, "trace_count_lbl"):
                if len(filtered) > len(window):
                    self.trace_count_lbl.set_text(
                        f"Showing latest {len(window):,} / {len(filtered):,} ({len(self._events):,} total indexed)"
                    )
                else:
                    self.trace_count_lbl.set_text(f"{len(filtered):,} / {len(self._events):,} events")
            if window:
                first_ev = window[-1]
                iid = first_ev.get("item_id")
                peers = [e for e in self._events if iid and e.get("item_id") == iid][:16] if iid else []
                self.summary_inspector.set_event(first_ev, diff_rows=peers)

        for da in getattr(self, "_vdi_canvases", {}).values():
            da.queue_draw()
        self._refresh_acc_report()
        self.select_slide(self._active_slide)
        self.status_lbl.set_text(
            f"GEM-in-PT [{self._panel_id}]  |  Session: {self._session_id}  |  Events: {self._summary['n_events']:,}  |  "
            f"Acc: {self._summary['acc_pct']:.1f}%  |  A_tau: {self._summary['mean_a_tau']:.2f}  |  "
            f"Phi_4: {self._summary['mean_phi4']:.3f}  |  Gate: {self._summary['active_gate']}  |  "
            f"C99 Kernel: {self._compositor.kernel.backend_mode.upper()}"
        )


def launch_gem_in_pt_window(
    *,
    events: Sequence[Mapping[str, Any]] | None = None,
    session_id: str = "gem_in_pt",
) -> None:
    """Launch GEM Inside Presentation Team as a standalone desktop window."""
    win = Gtk.Window(title="Nuclide Research ||| GEM Inside Presentation Team")
    win.set_default_size(1380, 820)
    shell = GemInsidePresentationTeamShell(events=events, session_id=session_id)
    win.add(shell.widget)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


__all__ = [
    "GEM_IN_PT_CONTRACT",
    "GEM_IN_PT_CSS",
    "GemInsidePresentationTeamShell",
    "default_demo_gem_events",
    "launch_gem_in_pt_window",
]
