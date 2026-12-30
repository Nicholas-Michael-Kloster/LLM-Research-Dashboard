r"""Antigravity Agent-Navigable GEM + Presentation Team Shared GTK3 + C99 Shell.

Provides a shared live desktop viewport where an AI agent (`gem-agent-pt` CLI or
AF_UNIX JSON-RPC) navigates an 8-slide Digital Research GEM + Presentation Team
cockpit in real time while the human watches and can click/drag alongside it:

  - Top GEM v2 Menu Bar: live Agent Step badge, active AES `node_key` reticle
    readout, `Sync AGYLIVE.PTP`, `XOR Diff`, `Mono 1-Bit`, `Undo pre(state)`,
    and far-right Balma Ch. 6 `Desk: Agent DA`.
  - Left 8-Visual Filmstrip (`248px`, zero text clipping):
      01 AES OBJECT MAP     02 TRACE + 50/50 MERGE
      03 OPTICS SIMPLEX     04 HALBWACHS KERNEL
      05 DISCORDANCE MATRIX 06 AGENT VDI CANVAS
      07 IDEA VAULT & OMR   08 1990 PT2 + .ACC
  - Center Shared Stage: live C99 VDI vector canvases + Plane-2 Agent Callout
    overlays (boxes, arrows, badges, corner reticles) + live 50/50 Merge cockpit.
  - Right `Desk: Agent DA` Drawer: live Agent Focus, narration note, probe
    controls, C99 `S_XOR_D` visual diff readout, and SHA-384 Halbwachs step tape.
  - Self-Vision `snapshot` verb: renders exact `1280x720` PNG + runs C99
    `vro_cpyfm_surfaces(ROP_S_XOR_D)` pixel diff against previous frame (~5.5 ms).

Zero hardcoded user paths (`Path.home()` only), zero `U+2014` em dashes.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import importlib
import math
from pathlib import Path
import subprocess
import threading
import time
from typing import Any, Callable, Mapping, Sequence

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # type: ignore

from .burp_inspector import AccordionInspector, BURP_CSS
from .gem_agent_pt_lab import default_export_dir
from .gem_agent_pt_protocol import (
    AGENT_GEM_PT_CONTRACT,
    AGENT_SLIDE_SPECS,
    AgentGemPtKernel,
    AgentPtRpcServer,
    OS_CHECKED,
    OS_FOCUSED,
    OS_SELECTED,
    SLIDE_IDS,
    build_custom_agent_vdi_slide,
    default_snapshot_dir,
    default_socket_path,
)
from .merge_workspace import MERGE_CSS, MergeDropWorkspace, attach_treeview_merge_drag_source

ROP_S_XOR_D: int = 6
CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

_AGPT_LAZY_MAP: dict[str, tuple[str, str]] = {
    "render_vdi_metafile_full": (".gem_balma_vdi_opt", "render_vdi_metafile_full"),
    "build_gem_observer_acc": (".gem_pt2_live_bridge", "build_gem_observer_acc"),
    "classify_event_slices": (".gem_pt2_live_bridge", "classify_event_slices"),
    "collect_rome_os_snapshot": (".gem_pt2_live_bridge", "collect_rome_os_snapshot"),
    "extract_event_correct": (".gem_pt2_live_bridge", "extract_event_correct"),
    "extract_event_gate": (".gem_pt2_live_bridge", "extract_event_gate"),
    "extract_event_metric": (".gem_pt2_live_bridge", "extract_event_metric"),
    "format_balma_form_alert": (".gem_pt2_live_bridge", "format_balma_form_alert"),
    "project_rome_os_slide_to_pt2": (".gem_pt2_live_bridge", "project_rome_os_slide_to_pt2"),
    "PT_STUDIO_CSS": (".gem_pt_studio", "PT_STUDIO_CSS"),
    "GemRomeOsView": (".gem_rome_os_view", "GemRomeOsView"),
    "ROME_OS_CSS": (".gem_rome_os_view", "ROME_OS_CSS"),
    "GemStorageView": (".gem_storage_ui", "GemStorageView"),
    "STORAGE_CSS": (".gem_storage_ui", "STORAGE_CSS"),
    "collect_storage_snapshot": (".gem_storage", "collect_storage_snapshot"),
    "project_storage_slide_to_pt2": (".gem_storage", "project_storage_slide_to_pt2"),
}


def _resolve_agpt_lazy(name: str) -> Any:
    mod_name, attr_name = _AGPT_LAZY_MAP[name]
    mod = importlib.import_module(mod_name, __package__)
    val = getattr(mod, attr_name)
    globals()[name] = val
    return val


def _make_agpt_proxy(name: str) -> Any:
    def _proxy(*args: Any, **kwargs: Any) -> Any:
        return _resolve_agpt_lazy(name)(*args, **kwargs)
    _proxy.__name__ = name
    return _proxy


for _aname in _AGPT_LAZY_MAP:
    if _aname not in ("PT_STUDIO_CSS", "ROME_OS_CSS", "STORAGE_CSS"):
        globals()[_aname] = _make_agpt_proxy(_aname)


def __getattr__(name: str) -> Any:
    if name in _AGPT_LAZY_MAP:
        return _resolve_agpt_lazy(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

AGENT_GEM_PT_CSS: str = """
.gem-agpt-root {
    background-color: #0b0b0d;
    color: #e5e7eb;
}
.gem-agpt-menubar {
    background-color: #121318;
    padding: 6px 10px;
    border-bottom: 1px solid #262936;
}
.gem-agpt-title {
    color: #f8fafc;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 0.4px;
}
.gem-agpt-focus-pill {
    background-color: rgba(236, 72, 153, 0.16);
    border: 1px solid #ec4899;
    border-radius: 6px;
    padding: 3px 9px;
    color: #fbcfe8;
    font-family: monospace;
    font-size: 11px;
    font-weight: 700;
}
.gem-agpt-step-pill {
    background-color: rgba(59, 130, 246, 0.16);
    border: 1px solid #3b82f6;
    border-radius: 6px;
    padding: 3px 8px;
    color: #bfdbfe;
    font-family: monospace;
    font-size: 11px;
    font-weight: 700;
}
.gem-agpt-rail {
    background-color: #101116;
    border-right: 1px solid #232634;
    padding: 8px;
}
.gem-agpt-slide-btn {
    padding: 5px 10px;
    border-radius: 7px;
    border: 1px solid #262936;
    background-color: #161822;
    background-image: none;
    box-shadow: none;
    color: #e5e7eb;
}
.gem-agpt-slide-btn:hover {
    background-color: #1f2332;
    border-color: #3b82f6;
}
.gem-agpt-slide-btn-active {
    border-color: #3b82f6;
    background-color: rgba(59, 130, 246, 0.22);
    color: #ffffff;
    font-weight: 700;
}
.gem-agpt-slide-sub {
    color: #94a3b8;
    font-size: 10px;
}
.gem-agpt-da-drawer {
    background-color: #101116;
    border-left: 1px solid #232634;
    padding: 10px;
}
.gem-agpt-note-card {
    background-color: #161925;
    border: 1px solid #ec4899;
    border-radius: 7px;
    padding: 8px;
    color: #f8fafc;
    font-size: 11px;
}
.gem-agpt-xor-card {
    background-color: #151923;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 7px;
    color: #93c5fd;
    font-family: monospace;
    font-size: 10px;
}
.gem-agpt-status {
    background-color: #121318;
    border-top: 1px solid #262936;
    padding: 5px 10px;
    color: #94a3b8;
    font-family: monospace;
    font-size: 11px;
}
"""

_AGPT_CSS_LOADED = False


def _ensure_agpt_css() -> None:
    global _AGPT_CSS_LOADED
    if _AGPT_CSS_LOADED:
        return
    try:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            prov = Gtk.CssProvider()
            full_css = "\n".join([
                BURP_CSS,
                MERGE_CSS,
                _resolve_agpt_lazy("PT_STUDIO_CSS"),
                _resolve_agpt_lazy("ROME_OS_CSS"),
                _resolve_agpt_lazy("STORAGE_CSS"),
                AGENT_GEM_PT_CSS,
            ])
            prov.load_from_data(full_css.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            _AGPT_CSS_LOADED = True
    except Exception:
        pass


def _color_rgb(name: str) -> tuple[float, float, float]:
    table = {
        "pink": (0.93, 0.28, 0.60),
        "blue": (0.23, 0.51, 0.96),
        "cyan": (0.13, 0.83, 0.93),
        "gold": (0.96, 0.72, 0.14),
        "green": (0.20, 0.83, 0.60),
        "white": (0.96, 0.97, 0.99),
    }
    return table.get(str(name or "").lower(), (0.93, 0.28, 0.60))


def draw_plane2_agent_annotations(
    cr: cairo.Context,
    w: int,
    h: int,
    annotations: Sequence[Mapping[str, Any]],
    *,
    focus_key: str = "",
    slide_id: str = "",
) -> None:
    """Render crisp Plane-2 Agent Callout boxes, arrows, badges, and corner reticles."""
    if not annotations:
        return
    for idx, ann in enumerate(annotations):
        kind = str(ann.get("kind", "box")).lower()
        r, g, b = _color_rgb(str(ann.get("color", "pink")))
        x = float(ann.get("x", 0.18)) * w
        y = float(ann.get("y", 0.28)) * h
        bw = float(ann.get("w", 0.24)) * w
        bh = float(ann.get("h", 0.14)) * h
        lbl = str(ann.get("label", "Agent Callout"))
        is_focused = focus_key == f"ann:{slide_id}:{idx}"

        cr.save()
        cr.new_path()
        if kind == "arrow":
            x2 = float(ann.get("x2", min(0.92, float(ann.get("x", 0.18)) + 0.18))) * w
            y2 = float(ann.get("y2", max(0.08, float(ann.get("y", 0.28)) - 0.10))) * h
            cr.set_source_rgba(r, g, b, 0.96)
            cr.set_line_width(3.0 if is_focused else 2.4)
            cr.move_to(x, y)
            cr.line_to(x2, y2)
            cr.stroke()
            # Vector arrowhead
            ang = math.atan2(y2 - y, x2 - x)
            head = 12.0
            cr.new_path()
            cr.move_to(x2, y2)
            cr.line_to(x2 - head * math.cos(ang - 0.42), y2 - head * math.sin(ang - 0.42))
            cr.line_to(x2 - head * math.cos(ang + 0.42), y2 - head * math.sin(ang + 0.42))
            cr.close_path()
            cr.fill()
            # Pill label near origin
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(max(11.0, h * 0.019))
            ext = cr.text_extents(lbl)
            px = max(6.0, min(w - ext.width - 18.0, x + 6.0))
            py = max(22.0, y - 8.0)
            cr.set_source_rgba(0.06, 0.07, 0.10, 0.88)
            cr.rectangle(px - 5, py - ext.height - 4, ext.width + 12, ext.height + 8)
            cr.fill()
            cr.set_source_rgba(r, g, b, 0.98)
            cr.rectangle(px - 5, py - ext.height - 4, ext.width + 12, ext.height + 8)
            cr.set_line_width(1.2)
            cr.stroke()
            cr.set_source_rgba(0.98, 0.98, 1.0, 1.0)
            cr.move_to(px, py)
            cr.show_text(lbl)
        elif kind == "badge":
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(max(11.0, h * 0.020))
            ext = cr.text_extents(lbl)
            pw = ext.width + 18.0
            ph = ext.height + 12.0
            px = max(6.0, min(w - pw - 6.0, x))
            py = max(6.0, min(h - ph - 6.0, y))
            cr.set_source_rgba(r, g, b, 0.92)
            cr.rectangle(px, py, pw, ph)
            cr.fill()
            if is_focused:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
                cr.set_line_width(2.0)
                cr.rectangle(px - 2, py - 2, pw + 4, ph + 4)
                cr.stroke()
            cr.set_source_rgba(0.99, 0.99, 1.0, 1.0)
            cr.move_to(px + 9.0, py + ph - 6.0)
            cr.show_text(lbl)
        else:
            # Highlight box + GEM corner reticle ticks + header tag
            cr.set_source_rgba(r, g, b, 0.14)
            cr.rectangle(x, y, bw, bh)
            cr.fill()
            cr.set_source_rgba(r, g, b, 0.95)
            cr.set_line_width(2.6 if is_focused else 2.0)
            cr.rectangle(x, y, bw, bh)
            cr.stroke()
            # Authentic GEM corner reticle ticks
            tk = 10.0
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.95)
            cr.set_line_width(2.0)
            for cx, cy, dx, dy in [
                (x, y, tk, tk),
                (x + bw, y, -tk, tk),
                (x, y + bh, tk, -tk),
                (x + bw, y + bh, -tk, -tk),
            ]:
                cr.new_path()
                cr.move_to(cx, cy + dy)
                cr.line_to(cx, cy)
                cr.line_to(cx + dx, cy)
                cr.stroke()
            # Tag banner on top edge
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(max(11.0, h * 0.019))
            ext = cr.text_extents(lbl)
            tw = ext.width + 14.0
            th = ext.height + 8.0
            ty = max(4.0, y - th)
            cr.set_source_rgba(r, g, b, 0.95)
            cr.rectangle(x, ty, tw, th)
            cr.fill()
            cr.set_source_rgba(1.0, 1.0, 1.0, 1.0)
            cr.move_to(x + 7.0, ty + th - 4.0)
            cr.show_text(lbl)
        cr.restore()


class AgentGemPtShell:
    """Shared GTK3 + C99 viewport driven by both the AI agent (AF_UNIX RPC) and the user."""

    def __init__(
        self,
        *,
        kernel: AgentGemPtKernel | None = None,
        session_id: str = "antigravity_gem_pt",
        events: Sequence[Mapping[str, Any]] | None = None,
        pt2_root: Path | None = None,
        vault_path: Path | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        _ensure_agpt_css()
        self._on_status = on_status
        self.kernel = kernel or AgentGemPtKernel(
            session_id=session_id,
            events=events,
            pt2_root=pt2_root,
            vault_path=vault_path,
        )
        self._vdi_cache: dict[str, bytes] = {}
        self._slide_buttons: dict[str, Gtk.Button] = {}
        self._slide_sub_labels: dict[str, Gtk.Label] = {}
        self._vdi_canvases: dict[str, Gtk.DrawingArea] = {}
        self._prev_snap_surface: cairo.ImageSurface | None = None
        self._last_xor_surface: cairo.ImageSurface | None = None
        self._syncing_ui: bool = False
        self._rpc_server: AgentPtRpcServer | None = None
        self._tour_timer_id: int | None = None
        self._rome_synced_key: tuple[str, str, str] | None = None
        self._active_trace_slice: str = "all"
        self._trace_table_sig: tuple[Any, ...] | None = None
        self._trace_slice_btns: dict[str, Gtk.Button] = {}
        self._trace_limit: int = 400
        self._events_by_seq: dict[int, dict[str, Any]] = {}

        self._build_ui()
        self.refresh_ui()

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
        outer.get_style_context().add_class("gem-agpt-root")
        outer.set_hexpand(True)
        outer.set_vexpand(True)

        # 1. Top GEM v2 Menu Bar
        mbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mbar.get_style_context().add_class("gem-agpt-menubar")

        title = Gtk.Label(label="ANTIGRAVITY  ·  GEM + PRESENTATION TEAM NAVIGATOR", xalign=0)
        title.get_style_context().add_class("gem-agpt-title")
        mbar.pack_start(title, False, False, 4)

        self.step_pill = Gtk.Label(label="STEP t=0", xalign=0.5)
        self.step_pill.get_style_context().add_class("gem-agpt-step-pill")
        mbar.pack_start(self.step_pill, False, False, 2)

        self.focus_pill = Gtk.Label(label="FOCUS: slide:object_map", xalign=0.5)
        self.focus_pill.get_style_context().add_class("gem-agpt-focus-pill")
        self.focus_pill.set_ellipsize(Pango.EllipsizeMode.END)
        self.focus_pill.set_max_width_chars(28)
        mbar.pack_start(self.focus_pill, False, False, 2)

        mbar.pack_start(
            self._btn(
                "Sync AGYLIVE.PTP",
                css="gem-pts-btn-active",
                tooltip="Compile all 8 Agent GEM+PT slides -> C:\\PT\\AGYLIVE.PTP + AGYOBS.ACC",
                cb=lambda *_: self.execute_verb("export_pt2", {}),
            ),
            False,
            False,
            0,
        )
        self.btn_xor = self._btn(
            "XOR Diff",
            tooltip="Toggle C99 S_XOR_D pixel diff overlay against previous snapshot",
            cb=lambda *_: self.execute_verb("xor_overlay", {}),
        )
        mbar.pack_start(self.btn_xor, False, False, 0)

        self.btn_mono = self._btn(
            "Mono 1-Bit",
            tooltip="Toggle Balma Ch. 3 monochrome 1-bit hatch legibility check",
            cb=lambda *_: self.execute_verb("mono", {}),
        )
        mbar.pack_start(self.btn_mono, False, False, 0)

        mbar.pack_start(
            self._btn(
                "Undo pre(state)",
                tooltip="Revert one synchronous Halbwachs step via pre(state)",
                cb=lambda *_: self.execute_verb("undo", {}),
            ),
            False,
            False,
            0,
        )

        # Far-Right GEM v2 Desk Menu (Balma Ch. 6 p. 347)
        self.btn_aes_vdi = self._btn(
            "VDI+AES Window",
            tooltip="Open Antigravity's own C99 AES + VDI 3.1 Presentation Team window (AF_UNIX 0o600 RPC)",
            cb=lambda *_: self._open_antigravity_aes_vdi_window(),
        )
        mbar.pack_end(self.btn_aes_vdi, False, False, 0)

        self.btn_desk_da = self._btn(
            "Desk: Agent DA",
            css="gem-pts-btn-pink",
            tooltip="Toggle right-hand Agent Navigator Desk Accessory drawer",
            cb=lambda *_: self.execute_verb("desk_da", {}),
        )
        mbar.pack_end(self.btn_desk_da, False, False, 0)
        outer.pack_start(mbar, False, False, 0)

        # 2. Main Body: [Left 8-Slide Filmstrip] | [Center Stage Stack] | [Right Desk: Agent DA]
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_hexpand(True)
        body.set_vexpand(True)

        # 2A. Left Filmstrip (248px, ellipsized cleanly so zero text clips)
        strip_scroll = Gtk.ScrolledWindow()
        strip_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        strip_scroll.set_size_request(248, -1)
        strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        strip.get_style_context().add_class("gem-agpt-rail")

        shdr = Gtk.Label(label="AGENT VISUALS (01-10)", xalign=0)
        shdr.get_style_context().add_class("gem-pts-sec")
        strip.pack_start(shdr, False, False, 2)

        for sid, slbl, stip in AGENT_SLIDE_SPECS:
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-agpt-slide-btn")
            b.set_tooltip_text(stip)
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=slbl, xalign=0)
            l1.set_ellipsize(Pango.EllipsizeMode.END)
            l2 = Gtk.Label(label=stip, xalign=0)
            l2.get_style_context().add_class("gem-agpt-slide-sub")
            l2.set_ellipsize(Pango.EllipsizeMode.END)
            vb.pack_start(l1, False, False, 0)
            vb.pack_start(l2, False, False, 0)
            b.add(vb)
            b.connect("clicked", lambda _w, s=sid: self.execute_verb("goto", {"slide": s}))
            self._slide_buttons[sid] = b
            self._slide_sub_labels[sid] = l2
            strip.pack_start(b, False, False, 0)

        strip_scroll.add(strip)
        body.pack_start(strip_scroll, False, False, 0)

        # 2B. Center Stage Stack
        self.slide_stack = Gtk.Stack()
        self.slide_stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.slide_stack.set_hexpand(True)
        self.slide_stack.set_vexpand(True)

        self.slide_stack.add_named(self._build_slide_object_map(), "object_map")
        self.slide_stack.add_named(self._build_slide_trace_merge(), "trace_merge")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("optics"), "optics")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("automaton"), "automaton")
        self.slide_stack.add_named(self._build_slide_vdi_canvas("discordance"), "discordance")
        self.slide_stack.add_named(self._build_slide_agent_deck(), "agent_deck")
        self.slide_stack.add_named(self._build_slide_idea_vault(), "idea_vault")
        self.slide_stack.add_named(self._build_slide_pt2_bridge(), "pt2_bridge")
        self.slide_stack.add_named(self._build_slide_lab_bench(), "lab_bench")
        self.slide_stack.add_named(self._build_slide_rome_os(), "rome_os")
        self.slide_stack.add_named(self._build_slide_storage(), "storage")

        body.pack_start(self.slide_stack, True, True, 0)

        # 2C. Right Balma Ch. 6 Desk Accessory Drawer (Agent Console + Halbwachs Tape)
        self.da_drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.da_drawer.get_style_context().add_class("gem-agpt-da-drawer")
        self.da_drawer.set_size_request(296, -1)

        da_hdr = Gtk.Label(label="DESK ACCESSORY  ·  AGENT NAVIGATOR DA", xalign=0)
        da_hdr.get_style_context().add_class("gem-pts-sec")
        self.da_drawer.pack_start(da_hdr, False, False, 0)

        self.da_note_lbl = Gtk.Label(label=self.kernel.agent_note, xalign=0)
        self.da_note_lbl.set_line_wrap(True)
        self.da_note_lbl.set_max_width_chars(34)
        self.da_note_lbl.get_style_context().add_class("gem-agpt-note-card")
        self.da_drawer.pack_start(self.da_note_lbl, False, False, 0)

        self.da_xor_lbl = Gtk.Label(label="C99 S_XOR_D Self-Check: awaiting snapshot", xalign=0)
        self.da_xor_lbl.set_line_wrap(True)
        self.da_xor_lbl.get_style_context().add_class("gem-agpt-xor-card")
        self.da_drawer.pack_start(self.da_xor_lbl, False, False, 0)

        probe_hdr = Gtk.Label(label="LIVE TELEMETRY & PROBES", xalign=0)
        probe_hdr.get_style_context().add_class("gem-pts-sec")
        self.da_drawer.pack_start(probe_hdr, False, False, 0)

        self.da_drawer.pack_start(
            self._btn("+ Calibrated Pass (C0_READY)", cb=lambda *_: self.execute_verb("probe", {"kind": "pass"})),
            False,
            False,
            0,
        )
        self.da_drawer.pack_start(
            self._btn(
                "+ Overconfident Error (C2)",
                css="gem-pts-btn-pink",
                cb=lambda *_: self.execute_verb("probe", {"kind": "overconf"}),
            ),
            False,
            False,
            0,
        )
        self.da_drawer.pack_start(
            self._btn("+ Multi-Modal Ambiguity (C1)", cb=lambda *_: self.execute_verb("probe", {"kind": "ambiguous"})),
            False,
            False,
            0,
        )

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act_row.pack_start(
            self._btn("Snapshot", css="gem-pts-btn-active", cb=lambda *_: self.execute_verb("snapshot", {})),
            True,
            True,
            0,
        )
        act_row.pack_start(
            self._btn("Clear Ann", cb=lambda *_: self.execute_verb("clear_annotations", {})),
            True,
            True,
            0,
        )
        self.da_drawer.pack_start(act_row, False, False, 0)

        desk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        desk_row.pack_start(
            self._btn("Save Desk", cb=lambda *_: self.execute_verb("save_desk", {})),
            True,
            True,
            0,
        )
        desk_row.pack_start(
            self._btn("Export PDF", cb=lambda *_: self.execute_verb("export_pdf", {})),
            True,
            True,
            0,
        )
        desk_row.pack_start(
            self._btn("Tour", css="gem-pts-btn-pink", cb=lambda *_: self.execute_verb("tour", {})),
            True,
            True,
            0,
        )
        self.da_drawer.pack_start(desk_row, False, False, 0)

        tape_hdr = Gtk.Label(label="HALBWACHS STEP TAPE (SHA-384)", xalign=0)
        tape_hdr.get_style_context().add_class("gem-pts-sec")
        self.da_drawer.pack_start(tape_hdr, False, False, 0)

        tape_sw = Gtk.ScrolledWindow()
        tape_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        tape_sw.set_vexpand(True)
        self.tape_tv = Gtk.TextView()
        self.tape_tv.set_editable(False)
        self.tape_tv.set_monospace(True)
        self.tape_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tape_sw.add(self.tape_tv)
        self.da_drawer.pack_start(tape_sw, True, True, 0)

        body.pack_end(self.da_drawer, False, False, 0)
        outer.pack_start(body, True, True, 0)

        # 3. Bottom Status Bar
        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-agpt-status")
        self.status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        outer.pack_start(self.status_lbl, False, False, 0)

        self.widget = outer

    # ---- Slide Builders ----

    def _build_slide_rome_os(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_hexpand(True)
        box.set_vexpand(True)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-agpt-menubar")
        hdr = Gtk.Label(label="ROME OS COMPARTMENT  ·  LOOPBACK :8774 INSIDE PRESENTATION TEAM", xalign=0)
        hdr.get_style_context().add_class("gem-agpt-title")
        bar.pack_start(hdr, True, True, 2)

        bar.pack_end(
            self._btn(
                "Add Rome OS -> Storyboard",
                css="gem-pts-btn-pink",
                tooltip="Inject live Rome OS status brief into Slide 06 Agent Storyboard",
                cb=lambda *_: self._inject_rome_storyboard_slide(),
            ),
            False,
            False,
            0,
        )
        bar.pack_end(
            self._btn(
                "Project Rome OS -> .PTS",
                css="gem-pts-btn-active",
                tooltip="Compile live Rome OS (:8774) + 4-OS Fleet + CERN K:\\ status into 1990 ROMEOS.PTS",
                cb=lambda *_: self._project_rome_os_pts(),
            ),
            False,
            False,
            0,
        )
        box.pack_start(bar, False, False, 0)

        self.rome_os_view = GemRomeOsView(
            get_session_id=lambda: self.kernel.session_id,
            on_status=lambda m: self.status_lbl.set_text(m),
            enable_webkit=True,
        )
        self.rome_os_view.widget.set_hexpand(True)
        self.rome_os_view.widget.set_vexpand(True)
        box.pack_start(self.rome_os_view.widget, True, True, 0)
        return box

    def _build_slide_storage(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_hexpand(True)
        box.set_vexpand(True)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-agpt-menubar")
        hdr = Gtk.Label(label="GEM STORAGE VAULT  ·  34+ TB POOLS + FASTCDC CAS + .PTP LAB", xalign=0)
        hdr.get_style_context().add_class("gem-agpt-title")
        bar.pack_start(hdr, True, True, 2)

        bar.pack_end(
            self._btn(
                "Add Storage -> Storyboard",
                css="gem-pts-btn-pink",
                tooltip="Inject live GEM Storage pool & CAS metrics into Slide 06 Agent Storyboard",
                cb=lambda *_: self._inject_storage_storyboard_slide(),
            ),
            False, False, 0,
        )
        bar.pack_end(
            self._btn(
                "Project Storage -> .PTS",
                css="gem-pts-btn-active",
                tooltip="Compile live GEM Storage pools & CAS vault into 1990 STORAGE.PTS / STORLIVE.PTP",
                cb=lambda *_: self._project_storage_pts(),
            ),
            False, False, 0,
        )
        box.pack_start(bar, False, False, 0)

        self._storage_view_agpt = GemStorageView(on_status=lambda m: self.status_lbl.set_text(m))
        self._storage_view_agpt.widget.set_hexpand(True)
        self._storage_view_agpt.widget.set_vexpand(True)
        box.pack_start(self._storage_view_agpt.widget, True, True, 0)
        return box

    def _project_storage_pts(self) -> dict[str, Any]:
        rec = project_storage_slide_to_pt2(
            session_id=self.kernel.session_id,
            pt2_root=self.kernel.pt2_root,
            kernel=self.kernel.vdi_kernel,
        )
        self.kernel.agent_note = (
            f"Projected GEM Storage -> {rec['dos_open_path']} "
            f"({rec['bytes']} B, SHA-384={rec['sha384'][:12]})."
        )
        self.refresh_ui()
        return rec

    def _inject_storage_storyboard_slide(self) -> dict[str, Any]:
        snap = collect_storage_snapshot(session_id=self.kernel.session_id)
        pools = snap["pools"]
        vault = snap["vault"]
        return self.execute_verb(
            "deck_add",
            {
                "layout": "brief",
                "kicker": "GEM STORAGE INSIDE PRESENTATION TEAM  |  MULTI-TIER + FASTCDC",
                "title": f"UNIFIED POOL ({pools['persistent_free_human']} FREE)",
                "subtitle": f"Total {pools['persistent_total_human']} | NVMe {pools['nvme_free_human']} free | Cold {pools['recommended_cold_drive']}",
                "bullets": [
                    f"Persistent Capacity: {pools['persistent_total_human']} total, {pools['persistent_free_human']} free across mounted tiers.",
                    f"Hot NVMe Pressure: {pools['nvme_used_pct']:.1f}% used ({pools['nvme_free_human']} free) -> safe SHA-384 stub offload ready.",
                    f"FastCDC CAS Vault: {vault['object_count']} objects, {vault['total_multiplier']:.2f}x total gain (C99 freestanding kernel).",
                    f"Snapshot SHA-384: {snap['sha384'][:24]} (advisory_only=True).",
                ],
                "note": "Added live GEM Storage pool brief to Agent Storyboard.",
            },
        )

    def _project_rome_os_pts(self) -> dict[str, Any]:
        ws = getattr(self.rome_os_view, "_active_workspace", self.kernel.rome_workspace)
        rec = project_rome_os_slide_to_pt2(
            active_workspace=ws,
            session_id=self.kernel.session_id,
            pt2_root=self.kernel.pt2_root,
            kernel=self.kernel.vdi_kernel,
        )
        self.kernel.agent_note = (
            f"Projected Rome OS ({ws}) -> {rec['dos_open_path']} "
            f"({rec['bytes']} B, SHA-384={rec['sha384'][:12]})."
        )
        self.refresh_ui()
        return rec

    def _inject_rome_storyboard_slide(self) -> dict[str, Any]:
        ws = getattr(self.rome_os_view, "_active_workspace", self.kernel.rome_workspace)
        snap = collect_rome_os_snapshot(active_workspace=ws, session_id=self.kernel.session_id, timeout_sec=0.3)
        return self.execute_verb(
            "deck_add",
            {
                "layout": "brief",
                "kicker": "ROME OS INSIDE PRESENTATION TEAM  |  LOOPBACK :8774",
                "title": f"ROME OS COMPARTMENT ({ws.upper()})",
                "subtitle": f"{snap['base_url']} ({'ONLINE' if snap['rome_online'] else 'STANDBY'}) | 4-OS {snap['os_builds_ready']}/{snap['os_builds_total']} ready",
                "bullets": [
                    f"Active Rome OS Workspace: {ws} synced with session {snap['session_id']}.",
                    "Lazy O(0)-boot WebKit2GTK viewport with strict Sister Mono loopback firewall.",
                    f"CERN+GEM K:\\CERN_PT2 digest: {snap['gem_files']:,} GEM / {snap['cern_records']:,} CERN records.",
                    f"Snapshot SHA-384: {snap['sha384'][:24]} (advisory_only=True).",
                ],
                "note": f"Added live Rome OS ({ws}) brief to Agent Storyboard.",
            },
        )

    def _make_vdi_drawing_area(self, slide_id: str) -> Gtk.DrawingArea:
        da = Gtk.DrawingArea()
        da.set_hexpand(True)
        da.set_vexpand(True)
        da.set_size_request(560, 340)
        da.connect("draw", self._on_draw_vdi_slide, slide_id)
        self._vdi_canvases[slide_id] = da
        return da

    def _build_slide_object_map(self) -> Gtk.Widget:
        vp = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vp.set_position(460)
        vp.pack1(self._make_vdi_drawing_area("object_map"), True, False)

        # Interactive AES OBJECT Table
        self.obj_store = Gtk.ListStore(int, int, str, str, str, str, str)
        self.obj_tree = Gtk.TreeView(model=self.obj_store)
        self.obj_tree.set_headers_visible(True)
        for col_idx, cname in enumerate(["ob_id", "parent", "type", "state", "node_key", "GRECT", "label"]):
            r = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(cname, r, text=col_idx)
            col.set_resizable(True)
            self.obj_tree.append_column(col)
        self.obj_tree.get_selection().connect("changed", self._on_obj_row_clicked)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.obj_tree)
        vp.pack2(sw, True, False)
        return vp

    def _build_slide_trace_merge(self) -> Gtk.Widget:
        vpaned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vpaned.set_position(276)

        # Top: Desire-Path Slice Strip + Freeze-Free Bounded Live Trace Table
        top_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        slice_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        slice_bar.get_style_context().add_class("gem-agpt-menubar")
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
        self.trace_count_lbl.get_style_context().add_class("gem-agpt-slide-sub")
        slice_bar.pack_end(self.trace_count_lbl, True, True, 4)
        top_box.pack_start(slice_bar, False, False, 0)

        self.trace_store = Gtk.ListStore(int, str, str, str, str, str, str)
        self.trace_tree = Gtk.TreeView(model=self.trace_store)
        self.trace_tree.set_headers_visible(True)
        for col_idx, cname in enumerate(["Seq", "Model", "Item / Phase", "Outcome", "A_tau", "Phi_4", "Gate"]):
            r = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(cname, r, text=col_idx)
            col.set_resizable(True)
            self.trace_tree.append_column(col)
        self.trace_tree.get_selection().connect("changed", self._on_trace_row_selected)
        attach_treeview_merge_drag_source(self.trace_tree, lambda model, it: [int(model[it][0])])
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.trace_tree)
        top_box.pack_start(sw, True, True, 0)
        vpaned.pack1(top_box, True, False)

        # Bottom: Unified Summary | 50/50 Draggable Merge Split
        hpaned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        hpaned.set_position(450)
        self.summary_inspector = AccordionInspector(view_mode="unified")
        hpaned.pack1(self.summary_inspector, True, True)

        self.merge_workspace = MergeDropWorkspace(
            event_resolver=self._resolve_event_by_seq,
            on_count_changed=self._on_user_merge_changed,
        )
        hpaned.pack2(self.merge_workspace, True, True)
        vpaned.pack2(hpaned, True, False)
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
        self.refresh_ui()

    def _build_slide_vdi_canvas(self, slide_id: str) -> Gtk.Widget:
        return self._make_vdi_drawing_area(slide_id)

    def _build_slide_agent_deck(self) -> Gtk.Widget:
        vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        vb.pack_start(self._make_vdi_drawing_area("agent_deck"), True, True, 0)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_border_width(6)
        bar.pack_start(
            self._btn("< Prev", cb=lambda *_: self.execute_verb("deck_goto", {"index": "prev"})),
            False,
            False,
            0,
        )
        self.deck_pos_lbl = Gtk.Label(label="Storyboard D1 / 1  [brief]", xalign=0.5)
        self.deck_pos_lbl.get_style_context().add_class("gem-agpt-step-pill")
        bar.pack_start(self.deck_pos_lbl, False, False, 4)
        bar.pack_start(
            self._btn("Next >", cb=lambda *_: self.execute_verb("deck_goto", {"index": "next"})),
            False,
            False,
            0,
        )
        self.deck_title_lbl = Gtk.Label(label="", xalign=0)
        self.deck_title_lbl.get_style_context().add_class("gem-agpt-slide-sub")
        self.deck_title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        bar.pack_start(self.deck_title_lbl, True, True, 6)
        bar.pack_end(
            self._btn("Clear Ann", cb=lambda *_: self.execute_verb("clear_annotations", {"slide": "agent_deck"})),
            False,
            False,
            0,
        )
        bar.pack_end(
            self._btn("Export PDF", css="gem-pts-btn-active", cb=lambda *_: self.execute_verb("export_pdf", {})),
            False,
            False,
            0,
        )
        vb.pack_start(bar, False, False, 0)
        return vb

    def _build_slide_lab_bench(self) -> Gtk.Widget:
        vp = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vp.set_position(470)
        vp.pack1(self._make_vdi_drawing_area("lab_bench"), True, False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ctrl.pack_start(
            self._btn(
                "Probe: Bandpass (A_tau=2)",
                css="gem-pts-btn-active",
                cb=lambda *_: self.execute_verb(
                    "kloster_probe",
                    {"probs": [{"token": "OptA", "p": 0.62}, {"token": "OptB", "p": 0.24}, {"token": "OptC", "p": 0.10}, {"token": "OptD", "p": 0.04}], "tau": 0.12, "label": "bandpass_split"},
                ),
            ),
            False,
            False,
            0,
        )
        ctrl.pack_start(
            self._btn(
                "Probe: High Sharpness (Phi4>=0.9)",
                css="gem-pts-btn-pink",
                cb=lambda *_: self.execute_verb(
                    "kloster_probe",
                    {"probs": [{"token": "Yes", "p": 0.93}, {"token": "No", "p": 0.05}, {"token": "Unsure", "p": 0.02}], "tau": 0.12, "label": "sharp_peak"},
                ),
            ),
            False,
            False,
            0,
        )
        ctrl.pack_start(
            self._btn(
                "Probe: Flat Abstain (A_tau=0)",
                cb=lambda *_: self.execute_verb(
                    "kloster_probe",
                    {"probs": [0.10] * 10, "tau": 0.12, "label": "flat_abstain"},
                ),
            ),
            False,
            False,
            0,
        )
        ctrl.pack_end(
            self._btn("Refresh Repo Radar", cb=lambda *_: self.execute_verb("repo_radar", {})),
            False,
            False,
            0,
        )
        box.pack_start(ctrl, False, False, 0)

        self.lab_bench_tv = Gtk.TextView()
        self.lab_bench_tv.set_editable(False)
        self.lab_bench_tv.set_monospace(True)
        self.lab_bench_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.lab_bench_tv)
        box.pack_start(sw, True, True, 0)
        vp.pack2(box, True, False)
        return vp

    def _build_slide_idea_vault(self) -> Gtk.Widget:
        vp = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vp.set_position(450)
        vp.pack1(self._make_vdi_drawing_area("idea_vault"), True, False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(6)
        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ctrl.pack_start(
            self._btn("Refresh Vault (0 tok)", cb=lambda *_: self.execute_verb("vault_refresh", {})),
            False,
            False,
            0,
        )
        ctrl.pack_start(
            self._btn(
                "Project Selected Idea -> Slide 06",
                css="gem-pts-btn-active",
                cb=lambda *_: self._project_selected_vault_row(),
            ),
            False,
            False,
            0,
        )
        box.pack_start(ctrl, False, False, 0)

        self.vault_store = Gtk.ListStore(int, str, str, str, str, str)
        self.vault_tree = Gtk.TreeView(model=self.vault_store)
        for col_idx, cname in enumerate(["ID", "Status", "Prio", "Sister", "Title", "Linked OMR"]):
            r = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(cname, r, text=col_idx)
            col.set_resizable(True)
            self.vault_tree.append_column(col)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.vault_tree)
        box.pack_start(sw, True, True, 0)
        vp.pack2(box, True, False)
        return vp

    def _build_slide_pt2_bridge(self) -> Gtk.Widget:
        vp = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vp.set_position(390)
        vp.pack1(self._make_vdi_drawing_area("pt2_bridge"), True, False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act.pack_start(
            self._btn(
                "Compile 8 Slides -> C:\\PT\\AGYLIVE.PTP + AGYOBS.ACC",
                css="gem-pts-btn-active",
                cb=lambda *_: self.execute_verb("export_pt2", {}),
            ),
            False,
            False,
            0,
        )
        act.pack_start(
            self._btn(
                "Launch 1990 PT.APP (VGA)",
                css="gem-pts-btn-pink",
                cb=lambda *_: self._launch_dosbox_pt2(),
            ),
            False,
            False,
            0,
        )
        box.pack_start(act, False, False, 0)

        self.pt2_report_tv = Gtk.TextView()
        self.pt2_report_tv.set_editable(False)
        self.pt2_report_tv.set_monospace(True)
        self.pt2_report_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.pt2_report_tv)
        box.pack_start(sw, True, True, 0)
        vp.pack2(box, True, False)
        return vp

    # ---- Cairo Rendering & C99 S_XOR_D Self-Vision ----

    def _render_slide_into_context(
        self,
        cr: cairo.Context,
        w: int,
        h: int,
        slide_id: str,
        *,
        include_hud: bool = False,
    ) -> None:
        cr.save()
        cr.set_source_rgb(0.043, 0.047, 0.063)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        top_offset = 34 if include_hud else 0
        avail_h = max(120, h - top_offset)
        vdi_bytes = self._vdi_cache.get(slide_id)
        if not vdi_bytes:
            vdi_bytes = self.kernel.vdi_bytes_for_slide(slide_id)
            self._vdi_cache[slide_id] = vdi_bytes

        # Aspect-locked 4:3 VDI stage
        aspect = 4.0 / 3.0
        if w / float(avail_h) > aspect:
            dh = avail_h
            dw = int(round(dh * aspect))
        else:
            dw = w
            dh = int(round(dw / aspect))
        ox = (w - dw) // 2
        oy = top_offset + (avail_h - dh) // 2

        slide_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(64, dw), max(48, dh))
        scr = cairo.Context(slide_surf)
        render_vdi_metafile_full(
            scr,
            vdi_bytes,
            max(64, dw),
            max(48, dh),
            mono_pattern_mode=self.kernel.mono_mode,
        )
        draw_plane2_agent_annotations(
            scr,
            max(64, dw),
            max(48, dh),
            self.kernel.annotations.get(slide_id, []),
            focus_key=self.kernel.focus_key,
            slide_id=slide_id,
        )

        # Plane-1 S_ONLY copy blit
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(slide_surf, ox, oy)
        cr.rectangle(ox, oy, dw, dh)
        cr.fill()
        cr.set_operator(cairo.OPERATOR_OVER)

        # Optional C99 S_XOR_D visual diff overlay
        if self.kernel.xor_overlay and self._last_xor_surface is not None:
            cr.save()
            sx = dw / float(self._last_xor_surface.get_width())
            sy = dh / float(self._last_xor_surface.get_height())
            cr.translate(ox, oy)
            cr.scale(sx, sy)
            cr.set_source_surface(self._last_xor_surface, 0, 0)
            cr.paint_with_alpha(0.55)
            cr.restore()

        # Subtle glowing frame if this canvas is currently focused
        if self.kernel.focus_key == f"canvas:{slide_id}" or self.kernel.focus_key == f"slide:{slide_id}":
            cr.set_source_rgba(0.93, 0.28, 0.60, 0.72)
            cr.set_line_width(2.0)
            cr.rectangle(ox + 1, oy + 1, dw - 2, dh - 2)
            cr.stroke()

        if include_hud:
            cr.set_source_rgb(0.07, 0.08, 0.11)
            cr.rectangle(0, 0, w, top_offset)
            cr.fill()
            cr.set_source_rgb(0.23, 0.51, 0.96)
            cr.rectangle(0, top_offset - 2, w, 2)
            cr.fill()
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(13.0)
            cr.set_source_rgb(0.95, 0.97, 1.0)
            s_idx = SLIDE_IDS.index(slide_id) + 1 if slide_id in SLIDE_IDS else 1
            hud = (
                f"ANTIGRAVITY GEM+PT  |  SLIDE {s_idx:02d}/{len(SLIDE_IDS):02d} ({slide_id})  |  "
                f"FOCUS: {self.kernel.focus_key}  |  STEP t={len(self.kernel.step_tape)}  |  "
                f"NOTE: {self.kernel.agent_note[:54]}"
            )
            cr.move_to(12, 22)
            cr.show_text(hud)
        cr.restore()

    def _on_draw_vdi_slide(self, widget: Gtk.DrawingArea, cr: cairo.Context, slide_id: str) -> bool:
        alloc = widget.get_allocation()
        w = max(64, alloc.width)
        h = max(48, alloc.height)
        self._render_slide_into_context(cr, w, h, slide_id, include_hud=False)
        return False

    def capture_snapshot(self, out_path: Path | None = None, *, width: int = 1280, height: int = 720) -> dict[str, Any]:
        """Render active slide at 1280x720 + run C99 S_XOR_D pixel diff against previous snapshot."""
        t0 = time.perf_counter()
        slide_id = self.kernel.active_slide
        curr = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        cr = cairo.Context(curr)
        self._render_slide_into_context(cr, width, height, slide_id, include_hud=True)
        curr.flush()

        snap_dir = default_snapshot_dir()
        target = Path(out_path) if out_path is not None else (snap_dir / f"step_{len(self.kernel.step_tape):03d}_{slide_id}.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        curr.write_to_png(str(target))
        png_bytes = target.read_bytes()

        xor_diff: dict[str, Any]
        if self._prev_snap_surface is not None and (
            self._prev_snap_surface.get_width() == width and self._prev_snap_surface.get_height() == height
        ):
            diff_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            dcr = cairo.Context(diff_surf)
            dcr.set_operator(cairo.OPERATOR_SOURCE)
            dcr.set_source_surface(curr, 0, 0)
            dcr.paint()
            diff_surf.flush()
            tx0 = time.perf_counter()
            changed_px = self.kernel.vdi_kernel.vro_cpyfm_surfaces(ROP_S_XOR_D, self._prev_snap_surface, diff_surf)
            xor_ms = round((time.perf_counter() - tx0) * 1000.0, 3)
            self._last_xor_surface = diff_surf
            total_px = width * height
            xor_diff = {
                "has_previous": True,
                "changed_pixels": int(changed_px),
                "total_pixels": total_px,
                "changed_pct": round(100.0 * changed_px / max(1, total_px), 3),
                "xor_ms": xor_ms,
                "backend": self.kernel.vdi_kernel.backend_mode,
            }
        else:
            xor_diff = {
                "has_previous": False,
                "changed_pixels": width * height,
                "total_pixels": width * height,
                "changed_pct": 100.0,
                "xor_ms": 0.0,
                "backend": self.kernel.vdi_kernel.backend_mode,
            }

        self._prev_snap_surface = curr
        self.kernel.last_xor_diff = xor_diff
        total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.da_xor_lbl.set_text(
            f"C99 S_XOR_D ({xor_diff['backend'].upper()}):\n"
            f"Changed: {xor_diff['changed_pixels']:,} px ({xor_diff['changed_pct']:.2f}%)\n"
            f"Diff time: {xor_diff['xor_ms']:.2f} ms | Snap: {target.name}"
        )
        return {
            "ok": True,
            "verb": "snapshot",
            "png_path": str(target),
            "width": width,
            "height": height,
            "bytes": len(png_bytes),
            "sha384": hashlib.sha384(png_bytes).hexdigest(),
            "active_slide": slide_id,
            "focus_key": self.kernel.focus_key,
            "xor_diff": xor_diff,
            "render_ms": total_ms,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    # ---- User & Agent Event Handlers ----

    def _resolve_event_by_seq(self, seq: int) -> dict[str, Any] | None:
        return next((e for e in self.kernel.events if int(e.get("seq", -1)) == int(seq)), None)

    def _on_trace_row_selected(self, selection: Gtk.TreeSelection) -> None:
        if self._syncing_ui:
            return
        model, it = selection.get_selected()
        if it is None:
            return
        seq = int(model[it][0])
        if seq != self.kernel.selected_seq:
            self.execute_verb("select", {"seq": seq})

    def _on_obj_row_clicked(self, selection: Gtk.TreeSelection) -> None:
        if self._syncing_ui:
            return
        model, it = selection.get_selected()
        if it is None:
            return
        node_key = str(model[it][4])
        if node_key and node_key != self.kernel.focus_key:
            self.execute_verb("focus", {"target": node_key})

    def _on_user_merge_changed(self, _count: int) -> None:
        if self._syncing_ui:
            return
        self.kernel.merged_seqs = list(self.merge_workspace.staged_seqs)
        self.refresh_ui()

    def _project_selected_vault_row(self) -> None:
        model, it = self.vault_tree.get_selection().get_selected()
        if it is not None:
            vid = int(model[it][0])
        elif self.kernel.vault_items:
            vid = int(self.kernel.vault_items[self.kernel.vault_focus_idx]["id"])
        else:
            return
        self.execute_verb("vault_project", {"idea_id": vid})

    def _launch_dosbox_pt2(self) -> None:
        launcher = Path.home() / "bin" / "gem-presentation-team"
        if not launcher.is_file():
            self.execute_verb("note", {"text": "1990 PT 2.0 launcher not found at ~/bin/gem-presentation-team."})
            return
        self.execute_verb("export_pt2", {})
        subprocess.Popen([str(launcher)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.execute_verb("note", {"text": "Exported C:\\PT\\AGYLIVE.PTP and launched 1990 PT.APP (VGA)."})

    def export_storyboard_pdf(
        self,
        out_path: Path | None = None,
        *,
        mode: str = "deck",
        width: int = 960,
        height: int = 540,
    ) -> dict[str, Any]:
        """Render the multi-slide Agent Storyboard (or all 9+ navigator slides) to crisp vector PDF."""
        target = (
            Path(out_path)
            if out_path is not None
            else (default_export_dir() / f"antigravity_gem_pt_{int(time.time())}.pdf")
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        surf = cairo.PDFSurface(str(target), width, height)
        cr = cairo.Context(surf)
        pages = 0

        if str(mode or "deck").lower() == "all":
            all_slides = self.kernel.build_all_vdi_slides(include_annotations=False, expand_storyboard=True)
            for idx, (_fname, vbytes, _st) in enumerate(all_slides):
                cr.save()
                cr.set_source_rgb(0.043, 0.047, 0.063)
                cr.rectangle(0, 0, width, height)
                cr.fill()
                dw = int(round(height * (4.0 / 3.0)))
                ox = (width - dw) // 2
                cr.translate(ox, 0)
                render_vdi_metafile_full(cr, vbytes, dw, height, mono_pattern_mode=self.kernel.mono_mode)
                if idx < len(SLIDE_IDS):
                    draw_plane2_agent_annotations(
                        cr,
                        dw,
                        height,
                        self.kernel.annotations.get(SLIDE_IDS[idx], []),
                        slide_id=SLIDE_IDS[idx],
                    )
                cr.restore()
                cr.show_page()
                pages += 1
        else:
            for didx, dspec in enumerate(self.kernel.deck):
                vbytes, _st = build_custom_agent_vdi_slide(
                    dspec,
                    annotations=(),
                    page_tag=f"D{didx + 1}/{len(self.kernel.deck)}",
                    kernel=self.kernel.vdi_kernel,
                )
                cr.save()
                cr.set_source_rgb(0.043, 0.047, 0.063)
                cr.rectangle(0, 0, width, height)
                cr.fill()
                dw = int(round(height * (4.0 / 3.0)))
                ox = (width - dw) // 2
                cr.translate(ox, 0)
                render_vdi_metafile_full(cr, vbytes, dw, height, mono_pattern_mode=self.kernel.mono_mode)
                if didx == self.kernel.deck_index:
                    draw_plane2_agent_annotations(
                        cr,
                        dw,
                        height,
                        self.kernel.annotations.get("agent_deck", []),
                        slide_id="agent_deck",
                    )
                cr.restore()
                cr.show_page()
                pages += 1

        surf.finish()
        raw = target.read_bytes()
        sha = hashlib.sha384(raw).hexdigest()
        step = self.kernel._record_step(
            "export_pdf",
            {"path": str(target), "pages": pages, "mode": mode},
            f"Exported {pages}-page vector PDF -> {target.name}",
        )
        self.refresh_ui()
        return {
            "ok": True,
            "verb": "export_pdf",
            "pdf_path": str(target),
            "pages": pages,
            "bytes": len(raw),
            "sha384": sha,
            "step": step,
            "constitutional": dict(CONSTITUTIONAL_FLAGS),
        }

    def start_guided_tour(
        self,
        steps: Sequence[Mapping[str, Any]] | None = None,
        *,
        delay_ms: int = 1350,
    ) -> dict[str, Any]:
        """Animate a live timed walkthrough across slides via GLib.timeout_add."""
        if self._tour_timer_id is not None:
            try:
                GLib.source_remove(self._tour_timer_id)
            except Exception:
                pass
            self._tour_timer_id = None

        if steps:
            queue = [dict(s) for s in steps if isinstance(s, Mapping)][:24]
        else:
            queue = [
                {"verb": "goto", "params": {"slide": "object_map", "note": "Tour 1/5: Balma Ch. 2 flat AES OBJECT tree"}},
                {"verb": "goto", "params": {"slide": "trace_merge", "note": "Tour 2/5: Unified Summary + 50/50 Merge"}},
                {"verb": "goto", "params": {"slide": "optics", "note": "Tour 3/5: Output Distribution Simplex + Plane-2 callouts"}},
                {"verb": "deck_goto", "params": {"index": 1, "note": "Tour 4/5: Multi-slide Agent VDI Storyboard"}},
                {"verb": "goto", "params": {"slide": "lab_bench", "note": "Tour 5/5: 0-Token Kloster Math & Read-Only Repo Radar"}},
            ]

        if Gtk.main_level() <= 0:
            # Headless / unit-test execution: step synchronously
            executed = 0
            for item in queue:
                self.execute_verb(str(item.get("verb", "state")), dict(item.get("params") or {}))
                executed += 1
            return {"ok": True, "verb": "tour", "mode": "sync", "steps_executed": executed}

        idx_holder = {"i": 0}

        def _tick() -> bool:
            i = idx_holder["i"]
            if i >= len(queue):
                self._tour_timer_id = None
                return False
            item = queue[i]
            idx_holder["i"] = i + 1
            self.execute_verb(str(item.get("verb", "state")), dict(item.get("params") or {}))
            if idx_holder["i"] >= len(queue):
                self._tour_timer_id = None
                return False
            return True

        # Execute step 0 immediately and schedule remaining steps
        _tick()
        if idx_holder["i"] < len(queue):
            self._tour_timer_id = GLib.timeout_add(max(250, min(10000, int(delay_ms))), _tick)
        return {"ok": True, "verb": "tour", "mode": "live_animated", "total_steps": len(queue), "delay_ms": int(delay_ms)}

    # ---- Central Dispatch & UI Sync ----

    def execute_verb(self, verb: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Run any allowlisted agent verb on the main UI thread and refresh the viewport."""
        v = str(verb or "").strip().lower()
        p = dict(params or {})
        if v == "snapshot":
            out = Path(p["out_path"]) if p.get("out_path") else None
            self._rebuild_vdi_cache()
            return self.capture_snapshot(out)
        if v == "export_pdf":
            out = Path(p["out_path"]) if p.get("out_path") else None
            return self.export_storyboard_pdf(out, mode=str(p.get("mode", "deck")))
        if v == "tour":
            return self.start_guided_tour(p.get("steps"), delay_ms=int(p.get("delay_ms", 1350)))
        res = self.kernel.dispatch(v, p)
        self.refresh_ui()
        return res

    def handle_rpc_from_thread(self, verb: str, params: Mapping[str, Any]) -> dict[str, Any]:
        """Thread-safe bridge from AgentPtRpcServer worker thread into GTK3 main loop."""
        if Gtk.main_level() <= 0:
            return self.execute_verb(verb, params)
        done = threading.Event()
        holder: dict[str, Any] = {}

        def _run_on_main() -> bool:
            try:
                holder["resp"] = self.execute_verb(verb, params)
            except Exception as exc:
                holder["resp"] = {"ok": False, "error": str(exc)}
            finally:
                done.set()
            return False

        GLib.idle_add(_run_on_main)
        if not done.wait(timeout=7.5):
            return {"ok": False, "error": "GTK main thread RPC dispatch timed out"}
        return holder.get("resp", {"ok": False, "error": "Empty dispatch result"})

    def _vdi_state_signature(self) -> tuple[Any, ...]:
        k = self.kernel
        sb = getattr(k, "storyboard_slides", None)
        if sb is None:
            sb = getattr(k, "storyboard", getattr(k, "storyboard_deck", ()))
        return (
            len(getattr(k, "step_tape", ())),
            getattr(k, "active_slide", ""),
            bool(getattr(k, "mono_mode", False)),
            bool(getattr(k, "xor_overlay", False)),
            getattr(k, "active_model", ""),
            len(sb) if hasattr(sb, "__len__") else 0,
            getattr(k, "selected_storyboard_idx", getattr(k, "storyboard_index", 0)),
        )

    def _rebuild_vdi_cache(self, *, force: bool = False) -> None:
        sig = self._vdi_state_signature()
        if not force and getattr(self, "_vdi_cache_sig", None) == sig and self._vdi_cache:
            return
        slides = self.kernel.build_all_vdi_slides(include_annotations=False, expand_storyboard=False)
        core_ids = [sid for sid in SLIDE_IDS if sid != "rome_os"]
        for sid, (_fname, vbytes, _st) in zip(core_ids, slides):
            self._vdi_cache[sid] = vbytes
        if self.kernel.active_slide == "rome_os":
            self._vdi_cache["rome_os"] = self.kernel.vdi_bytes_for_slide("rome_os")
        self._vdi_cache_sig = sig

    def refresh_ui(self) -> None:
        """Synchronize all GTK3 views, canvases, AES OBJECT tree, Merge pane, and DA drawer."""
        self._syncing_ui = True
        try:
            self._rebuild_vdi_cache()
            k = self.kernel
            summ = k.summary()

            # Top bar badges & toggles
            self.step_pill.set_text(f"STEP t={len(k.step_tape)}")
            self.focus_pill.set_text(f"FOCUS: {k.focus_key}")
            for btn, active in [(self.btn_xor, k.xor_overlay), (self.btn_mono, k.mono_mode), (self.btn_desk_da, k.desk_da_open)]:
                sc = btn.get_style_context()
                if active:
                    sc.add_class("gem-pts-btn-active")
                else:
                    sc.remove_class("gem-pts-btn-active")

            # Left filmstrip active highlight + annotation counts
            for sid, _slbl, stip in AGENT_SLIDE_SPECS:
                b = self._slide_buttons[sid]
                sc = b.get_style_context()
                if sid == k.active_slide:
                    sc.add_class("gem-agpt-slide-btn-active")
                else:
                    sc.remove_class("gem-agpt-slide-btn-active")
                ann_n = len(k.annotations.get(sid, []))
                self._slide_sub_labels[sid].set_text(f"[{ann_n} ann] {stip}" if ann_n else stip)

            # Active stage slide (ensure child is realized/visible even if switched prior to window show_all)
            target_child = self.slide_stack.get_child_by_name(k.active_slide)
            if target_child is not None:
                target_child.show_all()
                self.slide_stack.set_visible_child(target_child)
            else:
                self.slide_stack.set_visible_child_name(k.active_slide)
            if k.active_slide == "rome_os" and hasattr(self, "rome_os_view"):
                rkey = (k.rome_workspace, k.rome_view_mode, k.session_id)
                if self._rome_synced_key != rkey:
                    self._rome_synced_key = rkey
                    self.rome_os_view.open_workspace(
                        k.rome_workspace,
                        session_id=k.session_id,
                        show_live=(k.rome_view_mode == "live"),
                    )

            # Desk Accessory Drawer visibility + content
            if k.desk_da_open:
                self.da_drawer.set_no_show_all(False)
                self.da_drawer.show_all()
            else:
                self.da_drawer.hide()

            self.da_note_lbl.set_text(k.agent_note)
            tape_lines = []
            for entry in k.step_tape[-18:]:
                tape_lines.append(
                    f"t={entry['t']:03d} [{entry['verb']}] {entry['summary']}\n"
                    f"      sha384={entry['step_hash'][:14]}.."
                )
            self.tape_tv.get_buffer().set_text("\n".join(tape_lines))

            # Slide 01: AES OBJECT Table
            self.obj_store.clear()
            type_map = {20: "G_BOX", 21: "G_TEXT", 22: "G_BOXTEXT", 24: "G_USERDEF", 25: "G_IBOX", 26: "G_BUTTON", 28: "G_STRING"}
            for node in k.object_tree():
                st = int(node["ob_state"])
                st_flags = "".join(
                    c for bit, c in [(OS_FOCUSED, "F"), (OS_SELECTED, "S"), (OS_CHECKED, "C")] if st & bit
                ) or "-"
                grect = f"({node['ob_x']},{node['ob_y']} {node['ob_w']}x{node['ob_h']})"
                self.obj_store.append(
                    [
                        int(node["ob_id"]),
                        int(node["parent_id"]),
                        type_map.get(int(node["ob_type"]), str(node["ob_type"])),
                        st_flags,
                        str(node["node_key"]),
                        grect,
                        str(node["label"]),
                    ]
                )

            # Slide 02: Freeze-Free Bounded Trace Table + Desire-Path Slices + 50/50 Merge
            slices_map = summ.get("slices") or {}
            for skey, sbtn in self._trace_slice_btns.items():
                base_lbl = skey.title()
                cnt = int(slices_map.get(skey, len(k.events) if skey == "all" else 0))
                sbtn.set_label(f"{base_lbl} ({cnt})" if (skey == "all" or cnt > 0) else base_lbl)

            first_seq = k.events[0].get("seq") if k.events else None
            last_seq = k.events[-1].get("seq") if k.events else None
            t_sig = (k.panel_id, k.session_id, len(k.events), first_seq, last_seq, self._active_trace_slice)
            if t_sig != self._trace_table_sig:
                self._trace_table_sig = t_sig
                self._events_by_seq = {int(e.get("seq", i + 1)): e for i, e in enumerate(k.events)}
                if self._active_trace_slice == "all":
                    filtered = k.events
                else:
                    filtered = [
                        e for e in k.events
                        if self._active_trace_slice in classify_event_slices(e, bookmarked_seqs=k.bookmarked_seqs)
                    ]
                window = filtered[-self._trace_limit:] if len(filtered) > self._trace_limit else filtered
                self.trace_store.clear()
                sel_path: Gtk.TreePath | None = None
                for idx, ev in enumerate(window):
                    seq = int(ev.get("seq", idx + 1))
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
                            seq,
                            str(ev.get("model") or ev.get("source") or "")[:34],
                            item_disp,
                            out_s,
                            f"{int(a_t)}" if (a_t is not None and float(a_t).is_integer()) else (f"{a_t:.2f}" if a_t is not None else "-"),
                            f"{p4:.3f}" if p4 is not None else "-",
                            extract_event_gate(ev),
                        ]
                    )
                    if seq == k.selected_seq:
                        sel_path = Gtk.TreePath.new_from_indices([idx])
                if sel_path is not None:
                    self.trace_tree.get_selection().select_path(sel_path)
                if hasattr(self, "trace_count_lbl"):
                    if len(filtered) > len(window):
                        self.trace_count_lbl.set_text(
                            f"Showing latest {len(window):,} / {len(filtered):,} ({len(k.events):,} total indexed)"
                        )
                    else:
                        self.trace_count_lbl.set_text(f"{len(filtered):,} / {len(k.events):,} events")

            sel_ev = self._events_by_seq.get(int(k.selected_seq)) or (k.events[-1] if k.events else None)
            if sel_ev is not None:
                iid = sel_ev.get("item_id")
                peers = [e for e in k.events if iid and e.get("item_id") == iid][:16] if iid else []
                self.summary_inspector.set_event(sel_ev, diff_rows=peers)

            # Keep MergeDropWorkspace in lockstep with kernel.merged_seqs
            if list(self.merge_workspace.staged_seqs) != list(k.merged_seqs):
                self.merge_workspace.clear()
                if k.merged_seqs:
                    self.merge_workspace.add_seqs(k.merged_seqs)

            # Slide 06: Storyboard bar metadata
            cur_spec = k.custom_slide
            self.deck_pos_lbl.set_text(
                f"Storyboard D{k.deck_index + 1} / {len(k.deck)}  [{cur_spec.get('layout', 'brief')}]"
            )
            self.deck_title_lbl.set_text(str(cur_spec.get("title", "")))

            # Slide 07: Idea Vault table
            self.vault_store.clear()
            for item in k.vault_items:
                self.vault_store.append(
                    [
                        int(item["id"]),
                        str(item["status"]),
                        f"P{item['priority']}",
                        str(item["sister"]),
                        str(item["title"]),
                        ", ".join(item.get("linked_entries", [])),
                    ]
                )

            # Slide 09: Live Lab Bench textual readout
            kp = k.last_kloster_probe
            rr = k.repo_radar
            lab_lines = [
                f"KLOSTER PROBE [{kp['label']}] (tau={kp['tau']}, tau_max={kp['tau_max']}):",
                f"  A_tau={kp['a_tau']}  |  Phi_4={kp['phi4']:.4f}  |  M2^1/2={kp['m2_sqrt']:.4f}  |  H={kp['shannon_bits']:.4f} bits",
                f"  Top1={kp['top1_prob']:.4f}  |  Margin={kp['top1_margin']:.4f}  |  Gate={kp['decision_gate']} ({kp['gate_state']})  |  OverconfRisk={kp['overconf_risk']}",
                f"  SHA-384: {kp['sha384'][:36]}  |  History probes: {len(k.kloster_history)}",
                "",
                f"REPO RADAR [{rr.get('repo_name', '?')}] (read-only):",
                f"  Branch={rr.get('branch', '?')}  |  HEAD={rr.get('head_short', '?')}  |  Mod={rr.get('modified_count', 0)}  |  Untracked={rr.get('untracked_count', 0)}  |  SHA384SUMS={rr.get('sha384_entries', 0)}",
            ]
            self.lab_bench_tv.get_buffer().set_text("\n".join(lab_lines))

            # Slide 08: 1990 PT 2.0 + AGYOBS.ACC Report
            acc_bytes, acc_meta = build_gem_observer_acc(
                menu_title="  Agy GEM Nav",
                alert_dos_path="C:\\PT\\AGYLIVE\\AGYALERT.TXT",
            )
            if k.last_acc_meta is not None:
                acc_meta = k.last_acc_meta
            alert_str = format_balma_form_alert(summ)
            rep_lines = [
                "ANTIGRAVITY AGENT GEM+PT  |  1990 PRESENTATION TEAM 2.0 + 16-BIT .ACC",
                "======================================================================",
                f"Contract       : {AGENT_GEM_PT_CONTRACT}",
                f"16-Bit .ACC    : AGYOBS.ACC ({len(acc_bytes)} B, MZ=OK, 0 relocs, INT 0xEF)",
                f"Desk Entry     : '{acc_meta['menu_title']}' -> {acc_meta['alert_dos_path']}",
                f"ACC SHA-384    : {acc_meta['sha384'][:32]}",
                "",
                "LIVE BALMA form_alert PAYLOAD (<=5x40):",
                f"  {alert_str}",
                "",
            ]
            if k.last_pt2_receipt is not None:
                r = k.last_pt2_receipt
                rep_lines.extend(
                    [
                        "LATEST 1990 PT 2.0 EXPORT (8 SLIDES):",
                        f"  DOS Path     : {r['dos_open_path']} (verified={r['ptp_verified']})",
                        f"  Host Path    : {r['ptp_path']}",
                        f"  VDI Dedup    : {r['raw_records']} -> {r['emitted_records']} ops (-{r['dedup_pct']}%)",
                        f"  Receipt Hash : {r['receipt_sha384'][:32]}",
                    ]
                )
            else:
                rep_lines.append("Run `gem-agent-pt export-pt2` or click 'Sync AGYLIVE.PTP' to compile 8 slides.")
            self.pt2_report_tv.get_buffer().set_text("\n".join(rep_lines))

            # Queue redraw on all VDI canvases
            for da in self._vdi_canvases.values():
                da.queue_draw()

            sock_str = str(self._rpc_server.socket_path) if self._rpc_server else "local-inproc"
            status_txt = (
                f"Antigravity GEM+PT  |  Slide: {k.active_slide}  |  Focus: {k.focus_key}  |  "
                f"Events: {summ['n_events']}  |  Acc: {summ['acc_pct']:.1f}%  |  "
                f"Merged: {k.merged_seqs}  |  C99: {k.vdi_kernel.backend_mode.upper()}  |  RPC: {sock_str}"
            )
            self.status_lbl.set_text(status_txt)
            if self._on_status is not None:
                self._on_status(status_txt)
        finally:
            self._syncing_ui = False

    def set_telemetry(
        self,
        events: Sequence[Mapping[str, Any]],
        _hud: Any = None,
        *,
        session_id: str = "antigravity_gem_pt",
        bookmarked_seqs: Sequence[int] | set[int] | None = None,
    ) -> None:
        """Accept live GEM session telemetry updates without disturbing the storyboard deck."""
        rows = [dict(e) for e in (events or []) if isinstance(e, Mapping)]
        if rows:
            self.kernel.events = rows
            self.kernel.session_id = str(session_id or self.kernel.session_id)
            if bookmarked_seqs is not None:
                self.kernel.bookmarked_seqs = {int(s) for s in bookmarked_seqs if isinstance(s, int)}
            self.kernel._summary_cache_sig = None
            if not any(int(e.get("seq", -1)) == self.kernel.selected_seq for e in rows[-200:]):
                self.kernel.selected_seq = int(rows[-1].get("seq", 1))
            self._trace_table_sig = None
            self.refresh_ui()

    def apply_panel_bundle(
        self,
        bundle: Mapping[str, Any],
        *,
        preserve_user_deck: bool = False,
        switch_to_default_slide: bool = False,
    ) -> None:
        """Bind Antigravity Space to a specific GEM panel's extracted live bundle."""
        self.kernel.apply_panel_bundle(
            bundle,
            preserve_user_deck=preserve_user_deck,
            switch_to_default_slide=switch_to_default_slide,
        )
        self._trace_table_sig = None
        self.refresh_ui()

    def _open_antigravity_aes_vdi_window(self) -> Any:
        from .gem_aes_vdi_wm import open_aes_vdi_presentation_window
        from .gem_panel_pt import extract_panel_pt_bundle

        existing = getattr(self, "_agy_aes_vdi_win", None)
        if existing is not None and existing.get_visible():
            try:
                existing.present()
                return existing
            except Exception:
                pass
        bundle = extract_panel_pt_bundle(
            "antigravity",
            events=list(self.kernel.events),
            session_id=str(self.kernel.session_id or "antigravity"),
        )
        win = open_aes_vdi_presentation_window(
            app_id="antigravity",
            bundle=bundle,
            start_rpc=True,
            on_status=self._on_status,
        )
        self._agy_aes_vdi_win = win
        return win

    def start_rpc_server(self, socket_path: Path | None = None) -> Path:
        if self._rpc_server is None:
            self._rpc_server = AgentPtRpcServer(self.handle_rpc_from_thread, socket_path=socket_path)
            path = self._rpc_server.start()
            self.refresh_ui()
            return path
        return self._rpc_server.socket_path

    def stop_rpc_server(self) -> None:
        if self._rpc_server is not None:
            self._rpc_server.stop()
            self._rpc_server = None


def launch_agent_gem_pt_window(
    *,
    session_id: str = "antigravity_gem_pt",
    socket_path: Path | None = None,
    events: Sequence[Mapping[str, Any]] | None = None,
    auto_load_desk: bool = False,
) -> None:
    """Launch the live shared Antigravity GEM+PT Navigator desktop window + AF_UNIX RPC server."""
    win = Gtk.Window(title="Nuclide Research ||| Antigravity GEM+PT Navigator v2.0")
    win.set_default_size(1440, 860)
    shell = AgentGemPtShell(session_id=session_id, events=events)
    if auto_load_desk:
        shell.execute_verb("load_desk", {})
    spath = shell.start_rpc_server(socket_path=socket_path or default_socket_path())
    win.add(shell.widget)

    def _on_destroy(*_args: Any) -> None:
        shell.stop_rpc_server()
        Gtk.main_quit()

    win.connect("destroy", _on_destroy)
    win.show_all()
    if not shell.kernel.desk_da_open:
        shell.da_drawer.hide()
    print(f"[gem-agent-pt] Ready on AF_UNIX socket: {spath}", flush=True)
    Gtk.main()


__all__ = [
    "AGENT_GEM_PT_CSS",
    "AgentGemPtShell",
    "draw_plane2_agent_annotations",
    "launch_agent_gem_pt_window",
]
