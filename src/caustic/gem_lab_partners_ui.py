"""Native GTK3 UI for GEM Models -> Create Models (Isotope Fusion / CGEM) & Lab Partners.

Provides two calm, theme-neutral Presentation Team '87 views integrated directly
into GEM's Models tab alongside the Model Rack Catalog:
  1. Create Models (CGEM Wizard): 5-stage guided Isotope Fusion workflow
     (Role & Recipe -> Pick & Range-Probe -> Audition & CGEM Knobs ->
      Streaming Karcher SLERP -> Disjoint Held-Out Graduation & Gate).
  2. Lab Partners Workbench: responsive partner cards, cross-family diversity
     meter (gamma_ID = 0), 1-click Cross-Family Duo pairing into GEM Target &
     Reference Peer slots, partner evolution (Gen N -> Gen N+1), SHA-384
     receipt inspection with audited override sign-off, existing-staff import,
     and a sequential zero-swap Multi-Partner Desk Bench.

Theme-neutral GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
Frontier AI Lab terminology strictly enforced (GEM, Reference Peer, Cross-Family
Independence, Overconfident Error). Functional framing only (`sentience_claimed=False`).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import threading
from typing import Any, Callable, Mapping, Optional

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .f16_lora_studio import (
    LORA_STARTER_DATASETS,
    export_starter_jsonl,
    inspect_lora_environment,
    run_f16_lora_pipeline,
    run_synthetic_f14_proof,
    validate_lora_jsonl,
)
from .isotope_fusion_studio import (
    ARCHETYPE_BY_ID,
    ISOTOPE_FUSION_NAME,
    ISOTOPE_FUSION_TECHNICAL_NAME,
    LAB_PARTNER_ARCHETYPES,
    SUPPORTED_BACKBONES,
    LabPartnerRegistry,
    ask_lab_partners_bench,
    build_preregistration,
    check_fusion_disk_budget,
    compare_gguf_header_specs,
    discover_local_q8_isotopes,
    download_hf_gguf_isotope,
    export_cgem_recipe,
    extract_task_keywords,
    get_lab_partners_weights_root,
    import_existing_fused_staff,
    inspect_fusion_environment,
    inspect_gguf_header_summary,
    load_cgem_recipe,
    normalize_manual_weights,
    normalize_task_entry,
    probe_remote_gguf_header,
    publish_partner_to_huggingface,
    run_isotope_fusion_pipeline,
    search_hf_q8_isotopes,
    set_lab_partners_weights_root,
    slugify_partner_id,
    vet_and_check_isotopes,
)

LAB_PARTNERS_CSS: str = """
.gem-iso-banner {
    padding: 10px 12px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.36);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.11), alpha(#EC4899, 0.08));
}
.gem-iso-card {
    padding: 10px 12px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-iso-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.052);
}
.gem-iso-card-blue {
    border-left: 3px solid #60A5FA;
}
.gem-iso-card-pink {
    border-left: 3px solid #F472B6;
}
.gem-iso-card-neutral {
    border-left: 3px solid alpha(@theme_fg_color, 0.42);
}
.gem-iso-step-btn {
    padding: 5px 8px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 600;
}
.gem-iso-step-btn-active {
    border-color: alpha(#60A5FA, 0.78);
    background: alpha(#3B82F6, 0.20);
    color: #60A5FA;
}
.gem-iso-pill {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-iso-pill-blue {
    border-color: alpha(#60A5FA, 0.65);
    color: #60A5FA;
}
.gem-iso-pill-pink {
    border-color: alpha(#EC4899, 0.65);
    color: #F472B6;
}
.gem-iso-pill-ok {
    border-color: alpha(#34D399, 0.65);
    color: #34D399;
}
.gem-iso-mono {
    font-family: monospace;
    font-size: 11px;
}
.gem-iso-title {
    font-weight: 700;
    font-size: 13px;
}
.gem-iso-sub {
    font-size: 11px;
    opacity: 0.80;
}
.gem-iso-action {
    padding: 4px 9px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.20);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 600;
}
.gem-iso-action-primary {
    border-color: alpha(#60A5FA, 0.78);
    background: alpha(#3B82F6, 0.20);
    color: #60A5FA;
}
.gem-iso-action-pink {
    border-color: alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.16);
    color: #F472B6;
}
"""

_CSS_INSTALLED = False

_STAGE_DESCRIPTIONS: dict[str, str] = {
    "stage1": "Stage 1 of 5 · Pick a Lab Partner preset or customize your model recipe.",
    "stage2": "Stage 2 of 5 · Select >= 2 same-backbone Q8_0 isotopes and run Stage 0/1 checks.",
    "stage3": "Stage 3 of 5 · Tune CGEM weighting knobs and seal your SHA-384 pre-registration.",
    "stage4": "Stage 4 of 5 · Stream Q8_0 Karcher SLERP (< 250 MB RAM) and quantize to Q4_K_M.",
    "stage5": "Stage 5 of 5 · Inspect paired McNemar held-out graduation stats and promotion gate.",
}


def install_lab_partners_css() -> None:
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    try:
        screen = Gdk.Screen.get_default()
        if screen is None:
            return
        prov = Gtk.CssProvider()
        prov.load_from_data(LAB_PARTNERS_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            prov,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )
        _CSS_INSTALLED = True
    except Exception:
        pass


def _pill(text: str, variant: str = "") -> Gtk.Label:
    lbl = Gtk.Label(label=text)
    ctx = lbl.get_style_context()
    ctx.add_class("gem-iso-pill")
    if variant == "blue":
        ctx.add_class("gem-iso-pill-blue")
    elif variant == "pink":
        ctx.add_class("gem-iso-pill-pink")
    elif variant == "ok":
        ctx.add_class("gem-iso-pill-ok")
    return lbl


def _action_btn(label: str, tip: str, cb: Callable[[], None], *, variant: str = "") -> Gtk.Button:
    btn = Gtk.Button(label=label)
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    btn.set_tooltip_text(tip)
    ctx = btn.get_style_context()
    ctx.add_class("gem-iso-action")
    if variant == "primary":
        ctx.add_class("gem-iso-action-primary")
    elif variant == "pink":
        ctx.add_class("gem-iso-action-pink")
    btn.connect("clicked", lambda *_: cb())
    return btn


def _format_dna_strip(weights: Mapping[str, Any]) -> str:
    items = [(str(k), float(v)) for k, v in (weights or {}).items()]
    active = [(k, w) for k, w in items if w > 1e-6]
    pruned = sum(1 for _k, w in items if w <= 1e-6)
    active.sort(key=lambda x: x[1], reverse=True)
    if not active:
        return "No isotope weights recorded"
    parts = [f"{int(round(w * 100))}%" for _k, w in active]
    suffix = f" ({pruned} pruned)" if pruned else ""
    return f"DNA: [{'|'.join(parts)}] · {len(active)} iso{suffix}"


class GemIsotopeFusionStudioView:
    """Hosts both the 5-stage Create Models (CGEM) wizard and the Lab Partners workbench."""

    def __init__(
        self,
        *,
        registry: Optional[LabPartnerRegistry] = None,
        auto_import_existing: bool = True,
        on_models_changed: Optional[Callable[[], None]] = None,
        on_set_target: Optional[Callable[[str], None]] = None,
        on_toggle_peer: Optional[Callable[[str], None]] = None,
        on_pair_duo: Optional[Callable[[str, str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_switch_models_mode: Optional[Callable[[str], None]] = None,
    ) -> None:
        install_lab_partners_css()
        self.registry = registry or LabPartnerRegistry()
        self.on_models_changed = on_models_changed
        self.on_set_target = on_set_target
        self.on_toggle_peer = on_toggle_peer
        self.on_pair_duo = on_pair_duo
        self.on_status = on_status
        self.on_switch_models_mode = on_switch_models_mode

        if auto_import_existing and not self.registry.list_partners():
            try:
                import_existing_fused_staff(self.registry)
            except Exception:
                pass

        # Wizard state
        self._selected_archetype_id: str = "skeptical_reviewer"
        self._generation: int = 1
        self._selected_isotopes: list[dict[str, Any]] = []
        self._anchor_header_spec: Optional[dict[str, Any]] = None
        self._locked_prereg: Optional[dict[str, Any]] = None
        self._last_build_report: Optional[dict[str, Any]] = None
        self._fusion_cancel: Optional[threading.Event] = None
        self._fusion_running: bool = False
        self._bench_selected_ids: set[str] = set()
        self._hf_search_rows: list[dict[str, Any]] = []
        self._local_q8_rows: list[dict[str, Any]] = []
        self._stage2_pool_paths: list[str] = []
        self._probed_remote_sizes: dict[str, int] = {}
        self._updating_pool_combo: bool = False
        self._fusion_env: dict[str, Any] = {}
        self._lora_running: bool = False
        self._lora_cancel: Optional[threading.Event] = None
        self._lora_starter_keys: list[str] = list(LORA_STARTER_DATASETS.keys())
        self._custom_audition_tasks: list[dict[str, Any]] = []
        self._custom_heldout_tasks: list[dict[str, Any]] = []
        self._manual_weights_raw: dict[str, float] = {}
        self._manual_weight_scales: dict[str, tuple[Gtk.Scale, Gtk.Label]] = {}
        self._updating_weight_sliders: bool = False

        self.create_widget = self._build_create_models_view()
        self.partners_widget = self._build_lab_partners_view()

        # Apply initial archetype defaults cleanly
        self._apply_archetype("skeptical_reviewer")
        self._refresh_storage_env()
        self.refresh_partners()

    def _emit_status(self, msg: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(msg)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # VIEW 1: CREATE MODELS (ISOTOPE FUSION / CGEM + MIXED-F16 LORA)
    # ------------------------------------------------------------------

    def _build_create_models_view(self) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.set_border_width(2)

        # 2-way Create Models engine switcher (Isotope Fusion vs Mixed-F16 LoRA)
        eng_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        eng_bar.set_homogeneous(True)
        self._engine_buttons: dict[str, Gtk.Button] = {}
        for ekey, elabel, etip in (
            ("fusion", "Isotope Fusion (CGEM)", "Multi-isotope streaming Karcher SLERP weight fusion with SHA-384 gates"),
            ("lora", "LoRA Fine-Tune (Mixed-F16)", "Counterexample F14 fix: patch or train rank-r LoRA at exact F16 precision (> 0.999 cos)"),
        ):
            eb = Gtk.Button(label=elabel)
            eb.set_relief(Gtk.ReliefStyle.NONE)
            eb.set_can_focus(False)
            eb.set_tooltip_text(etip)
            eb.get_style_context().add_class("gem-iso-step-btn")
            eb.connect("clicked", lambda *_a, k=ekey: self.set_create_engine(k))
            self._engine_buttons[ekey] = eb
            eng_bar.pack_start(eb, True, True, 0)
        outer.pack_start(eng_bar, False, False, 0)

        self.create_engine_stack = Gtk.Stack()
        self.create_engine_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.create_engine_stack.set_transition_duration(120)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        # Compact responsive header banner (never overflows narrow 620px split panes)
        banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        banner.get_style_context().add_class("gem-iso-banner")
        brow1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label=f"Create Models · {ISOTOPE_FUSION_NAME} (CGEM)", xalign=0)
        title.get_style_context().add_class("gem-iso-title")
        title.set_ellipsize(Pango.EllipsizeMode.END)
        brow1.pack_start(title, True, True, 0)
        brow1.pack_end(_pill("0 NaN GUARD", "blue"), False, False, 0)
        brow1.pack_end(_pill("ADVISORY", ""), False, False, 0)
        banner.pack_start(brow1, False, False, 0)
        sub = Gtk.Label(
            label=f"{ISOTOPE_FUSION_TECHNICAL_NAME} · Streaming Q8_0 Karcher SLERP (< 250 MB RAM) + SHA-384 Gates",
            xalign=0,
        )
        sub.get_style_context().add_class("gem-iso-sub")
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        banner.pack_start(sub, False, False, 0)
        root.pack_start(banner, False, False, 0)

        # Compact 5-stage stepper bar (fits all 5 stages cleanly inside ~600px)
        step_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        step_bar.set_homogeneous(True)
        self._step_buttons: dict[str, Gtk.Button] = {}
        self._stage_order = [
            ("stage1", "1 Recipe"),
            ("stage2", "2 Isotopes"),
            ("stage3", "3 Knobs"),
            ("stage4", "4 Fuse"),
            ("stage5", "5 Gate"),
        ]
        for key, label in self._stage_order:
            b = Gtk.Button(label=label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-iso-step-btn")
            b.connect("clicked", lambda *_a, k=key: self.set_wizard_stage(k))
            self._step_buttons[key] = b
            step_bar.pack_start(b, True, True, 0)
        root.pack_start(step_bar, False, False, 0)

        self.wizard_stack = Gtk.Stack()
        self.wizard_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.wizard_stack.set_transition_duration(120)

        self.wizard_stack.add_named(self._wrap_scroll(self._build_stage1_recipe()), "stage1")
        self.wizard_stack.add_named(self._wrap_scroll(self._build_stage2_isotopes()), "stage2")
        self.wizard_stack.add_named(self._wrap_scroll(self._build_stage3_knobs()), "stage3")
        self.wizard_stack.add_named(self._wrap_scroll(self._build_stage4_fuse()), "stage4")
        self.wizard_stack.add_named(self._wrap_scroll(self._build_stage5_graduate()), "stage5")

        root.pack_start(self.wizard_stack, True, True, 0)

        # Wizard bottom navigation bar (guaranteed fit at 600px+)
        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._wiz_prev_btn = _action_btn("<- Prev", "Return to previous stage", self._wizard_prev)
        self._wiz_next_btn = _action_btn("Next ->", "Advance to next stage", self._wizard_next, variant="primary")
        self._wiz_status_lbl = Gtk.Label(label=_STAGE_DESCRIPTIONS["stage1"], xalign=0)
        self._wiz_status_lbl.get_style_context().add_class("gem-iso-sub")
        self._wiz_status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._wiz_status_lbl.set_width_chars(10)
        nav.pack_start(self._wiz_prev_btn, False, False, 0)
        nav.pack_start(self._wiz_status_lbl, True, True, 0)
        nav.pack_end(self._wiz_next_btn, False, False, 0)
        root.pack_start(nav, False, False, 0)

        self.set_wizard_stage("stage1")

        self.create_engine_stack.add_named(root, "fusion")
        self.create_engine_stack.add_named(self._wrap_scroll(self._build_lora_studio_view()), "lora")
        outer.pack_start(self.create_engine_stack, True, True, 0)
        self.set_create_engine("fusion")
        return outer

    def set_create_engine(self, engine: str) -> None:
        key = "lora" if engine == "lora" else "fusion"
        self.create_engine_stack.set_visible_child_name(key)
        for k, btn in self._engine_buttons.items():
            ctx = btn.get_style_context()
            if k == key:
                ctx.add_class("gem-iso-step-btn-active")
            else:
                ctx.remove_class("gem-iso-step-btn-active")
        if key == "lora":
            self._refresh_lora_env()

    def _build_lora_studio_view(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        # Banner
        banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        banner.get_style_context().add_class("gem-iso-banner")
        r1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        t = Gtk.Label(label="Mixed-Precision Q4_0 + F16 LoRA Studio", xalign=0)
        t.get_style_context().add_class("gem-iso-title")
        t.set_ellipsize(Pango.EllipsizeMode.END)
        r1.pack_start(t, True, True, 0)
        r1.pack_end(_pill("F14 FIX · COS > 0.999", "pink"), False, False, 0)
        r1.pack_end(_pill("PURE NUMPY", "blue"), False, False, 0)
        banner.pack_start(r1, False, False, 0)
        self._lbl_lora_env = Gtk.Label(
            label="Counterexample F14 fix: keeps untouched tensors in Q4_0/Q8_0 while upgrading patched LoRA layers to F16.",
            xalign=0,
        )
        self._lbl_lora_env.get_style_context().add_class("gem-iso-sub")
        self._lbl_lora_env.set_line_wrap(True)
        self._lbl_lora_env.set_xalign(0)
        banner.pack_start(self._lbl_lora_env, False, False, 0)
        box.pack_start(banner, False, False, 0)

        # Inputs card
        in_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        in_card.get_style_context().add_class("gem-iso-card")
        in_card.get_style_context().add_class("gem-iso-card-blue")

        grid = Gtk.Grid(column_spacing=8, row_spacing=5)
        self._cmb_lora_mode = Gtk.ComboBoxText()
        self._cmb_lora_mode.append_text("Patch .lora.npz Adapter (Pure NumPy, 0 PyTorch)")
        self._cmb_lora_mode.append_text("Train LoRA from JSONL -> Mixed-F16 (PyTorch)")
        self._cmb_lora_mode.set_active(0)
        for cell in self._cmb_lora_mode.get_cells():
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        self._cmb_lora_mode.connect("changed", lambda *_: self._sync_lora_mode_rows())

        self._ent_lora_name = Gtk.Entry(text="Calibration LoRA Specialist")
        self._ent_lora_name.set_width_chars(10)
        self._ent_lora_tag = Gtk.Entry(text="gem-lora-calibration")
        self._ent_lora_tag.set_width_chars(10)

        base_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._ent_lora_base = Gtk.Entry(placeholder_text="/path/to/base-Q4_0-or-Q8_0.gguf")
        self._ent_lora_base.set_width_chars(10)
        base_row.pack_start(self._ent_lora_base, True, True, 0)
        base_row.pack_end(_action_btn("Pick GGUF", "Select base Q4_0 / Q8_0 / F16 GGUF", self._on_pick_lora_base), False, False, 0)

        npz_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._ent_lora_npz = Gtk.Entry(placeholder_text="/path/to/adapter.lora.npz")
        self._ent_lora_npz.set_width_chars(10)
        npz_row.pack_start(self._ent_lora_npz, True, True, 0)
        npz_row.pack_end(_action_btn("Pick NPZ", "Select LoRA .npz (<tensor>__A / __B)", self._on_pick_lora_npz), False, False, 0)

        ds_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._ent_lora_jsonl = Gtk.Entry(placeholder_text="/path/to/domain_pairs.jsonl")
        self._ent_lora_jsonl.set_width_chars(10)
        ds_row.pack_start(self._ent_lora_jsonl, True, True, 0)
        ds_row.pack_end(_action_btn("Validate", "Check JSONL format, hygiene, and SHA-384", self._on_validate_lora_jsonl), False, False, 0)
        ds_row.pack_end(_action_btn("Starter", "Export clean-room starter JSONL into scratch", self._on_export_starter_jsonl), False, False, 0)
        ds_row.pack_end(_action_btn("Pick", "Pick domain .jsonl dataset", self._on_pick_lora_jsonl), False, False, 0)

        self._ent_lora_hf_base = Gtk.Entry(placeholder_text="HF PyTorch model ID (for JSONL train mode)")
        self._ent_lora_hf_base.set_width_chars(10)

        self._lora_npz_row = npz_row
        self._lora_ds_row = ds_row
        for r, (lab, w) in enumerate((
            ("Workflow Mode:", self._cmb_lora_mode),
            ("Partner Name:", self._ent_lora_name),
            ("Ollama Prefix:", self._ent_lora_tag),
            ("Base GGUF:", base_row),
            ("Adapter (.npz):", npz_row),
            ("JSONL Dataset:", ds_row),
            ("HF Base ID:", self._ent_lora_hf_base),
        )):
            l = Gtk.Label(label=lab, xalign=0)
            l.get_style_context().add_class("gem-iso-sub")
            w.set_hexpand(True)
            grid.attach(l, 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
        in_card.pack_start(grid, False, False, 0)

        self._lbl_lora_ds_status = Gtk.Label(label="Ready: patch an existing `.lora.npz` immediately or load a clean-room starter JSONL.", xalign=0)
        self._lbl_lora_ds_status.get_style_context().add_class("gem-iso-sub")
        self._lbl_lora_ds_status.set_line_wrap(True)
        self._lbl_lora_ds_status.set_xalign(0)
        in_card.pack_start(self._lbl_lora_ds_status, False, False, 0)
        box.pack_start(in_card, False, False, 0)

        # Compact 3+2 LoRA hyperparameters card
        hp_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hp_card.get_style_context().add_class("gem-iso-card")
        hp_grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        self._spn_lora_rank = Gtk.SpinButton.new_with_range(2, 64, 2)
        self._spn_lora_rank.set_value(8)
        self._spn_lora_rank.set_width_chars(3)
        self._spn_lora_alpha = Gtk.SpinButton.new_with_range(1.0, 128.0, 2.0)
        self._spn_lora_alpha.set_digits(1)
        self._spn_lora_alpha.set_value(16.0)
        self._spn_lora_alpha.set_width_chars(4)
        self._spn_lora_epochs = Gtk.SpinButton.new_with_range(1, 12, 1)
        self._spn_lora_epochs.set_value(2)
        self._spn_lora_epochs.set_width_chars(3)
        self._spn_lora_layers = Gtk.SpinButton.new_with_range(1, 16, 1)
        self._spn_lora_layers.set_value(4)
        self._spn_lora_layers.set_width_chars(3)
        self._spn_lora_lr = Gtk.SpinButton.new_with_range(0.5, 20.0, 0.5)
        self._spn_lora_lr.set_digits(1)
        self._spn_lora_lr.set_value(3.0)
        self._spn_lora_lr.set_width_chars(4)
        for idx, (lab, spn) in enumerate((
            ("Rank r", self._spn_lora_rank),
            ("Alpha", self._spn_lora_alpha),
            ("Epochs", self._spn_lora_epochs),
            ("Last Layers", self._spn_lora_layers),
            ("LR (x1e-4)", self._spn_lora_lr),
        )):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l = Gtk.Label(label=lab, xalign=0)
            l.get_style_context().add_class("gem-iso-sub")
            col.pack_start(l, False, False, 0)
            col.pack_start(spn, False, False, 0)
            col.set_hexpand(True)
            hp_grid.attach(col, idx % 3, idx // 3, 1, 1)
        hp_card.pack_start(hp_grid, False, False, 0)

        chk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._chk_lora_export_gguf = Gtk.CheckButton(label="Export standalone F16 GGUF adapter")
        self._chk_lora_export_gguf.set_active(True)
        self._chk_lora_graduate = Gtk.CheckButton(label="Graduate to Lab Partners bench")
        self._chk_lora_graduate.set_active(True)
        chk_row.pack_start(self._chk_lora_export_gguf, False, False, 0)
        chk_row.pack_start(self._chk_lora_graduate, False, False, 0)
        hp_card.pack_start(chk_row, False, False, 0)
        box.pack_start(hp_card, False, False, 0)

        # Action & F14 Proof card
        run_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        run_card.get_style_context().add_class("gem-iso-card")
        run_card.get_style_context().add_class("gem-iso-card-pink")

        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act.pack_start(
            _action_btn("Run F14 Retention Proof", "Prove Counterexample F14 live: Q4_0 collapse vs Mixed-F16 cosine > 0.999", self._on_run_f14_proof),
            False, False, 0,
        )
        self._btn_run_lora = _action_btn(
            "Build Mixed-F16 Model",
            "Run supply-chain vet, disk guard, F14 retention audit, Mixed-F16 GGUF patch, and Lab Partner registration",
            self._on_start_lora_run,
            variant="primary",
        )
        self._btn_cancel_lora = _action_btn("Cancel", "Abort active Mixed-F16 LoRA run", self._on_cancel_lora_run, variant="pink")
        self._btn_cancel_lora.set_sensitive(False)
        act.pack_start(self._btn_run_lora, False, False, 0)
        act.pack_start(self._btn_cancel_lora, False, False, 0)
        run_card.pack_start(act, False, False, 0)

        self._lora_progress = Gtk.ProgressBar(show_text=True)
        self._lora_progress.set_text("Idle")
        run_card.pack_start(self._lora_progress, False, False, 0)

        self._txt_lora_log = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self._txt_lora_log.get_style_context().add_class("gem-iso-mono")
        sc_ll = Gtk.ScrolledWindow()
        sc_ll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc_ll.set_min_content_width(0)
        sc_ll.set_min_content_height(150)
        sc_ll.add(self._txt_lora_log)
        run_card.pack_start(sc_ll, True, True, 0)
        box.pack_start(run_card, True, True, 0)

        self._sync_lora_mode_rows()
        return box

    def _refresh_lora_env(self) -> None:
        env = inspect_lora_environment()
        train_state = "PyTorch READY" if env["train_mode_ready"] else "Pure-NumPy patch READY (install torch+transformers for training)"
        disk_state = f"{env['free_gb']:.2f} GB free" + (" (LOW DISK)" if env["low_disk_warning"] else "")
        self._lbl_lora_env.set_text(f"Pool: {env['weights_root']} ({disk_state}) | {train_state}")

    def _sync_lora_mode_rows(self) -> None:
        is_train = self._cmb_lora_mode.get_active() == 1
        self._ent_lora_npz.set_sensitive(not is_train)
        self._ent_lora_jsonl.set_sensitive(is_train)
        self._ent_lora_hf_base.set_sensitive(is_train)

    def _append_lora_log(self, line: str) -> bool:
        buf = self._txt_lora_log.get_buffer()
        buf.insert(buf.get_end_iter(), line + "\n")
        return False

    def _pick_file_into(self, title: str, pattern: str, entry: Gtk.Entry) -> None:
        dlg = Gtk.FileChooserDialog(title=title, action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name(pattern)
        flt.add_pattern(pattern)
        dlg.add_filter(flt)
        resp = dlg.run()
        fname = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and fname:
            entry.set_text(fname)

    def _on_pick_lora_base(self) -> None:
        self._pick_file_into("Select Base Q4_0 / Q8_0 / F16 GGUF", "*.gguf", self._ent_lora_base)

    def _on_pick_lora_npz(self) -> None:
        self._pick_file_into("Select LoRA Adapter (.npz)", "*.npz", self._ent_lora_npz)

    def _on_pick_lora_jsonl(self) -> None:
        self._pick_file_into("Select Domain Training JSONL", "*.jsonl", self._ent_lora_jsonl)

    def _on_export_starter_jsonl(self) -> None:
        dst = get_lab_partners_weights_root().parent / "starter_calibration_lora.jsonl"
        try:
            res = export_starter_jsonl("calibration_engineering", dst)
            self._ent_lora_jsonl.set_text(str(dst))
            self._lbl_lora_ds_status.set_text(
                f"Starter JSONL written ({res['pair_count']} pairs · SHA-384 {res['dataset_sha384'][:16]}...)"
            )
        except Exception as exc:
            self._lbl_lora_ds_status.set_text(f"Starter export error: {exc}")

    def _on_validate_lora_jsonl(self) -> None:
        path = self._ent_lora_jsonl.get_text().strip()
        if not path:
            self._lbl_lora_ds_status.set_text("Enter or pick a .jsonl dataset path first.")
            return
        res = validate_lora_jsonl(path)
        if res.get("ok"):
            self._lbl_lora_ds_status.set_text(
                f"VALID JSONL · {res['pair_count']} pairs · ~{res['est_tokens_per_pair']} tok/pair · "
                f"em_dashes={res['em_dash_rows']} · SHA-384 {res['dataset_sha384'][:16]}..."
            )
        else:
            self._lbl_lora_ds_status.set_text(f"INVALID JSONL: {'; '.join(res.get('errors') or [res.get('error', '')])}")

    def _on_run_f14_proof(self) -> None:
        res = run_synthetic_f14_proof()
        self._txt_lora_log.get_buffer().set_text("")
        self._append_lora_log(
            f"[F14 PROOF] shape={res['shape']} dw_rms={res['dw_rms']:.6f} | "
            f"Q4_0 cos={res['q4_0_cos_retention']:.4f} (erasure={res['f14_erasure_detected']}) vs "
            f"Mixed-F16 cos={res['f16_cos_retention']:.6f} | SHA-384 {res['receipt_sha384'][:16]}..."
        )
        self._emit_status(
            f"F14 proof: Q4_0 cos={res['q4_0_cos_retention']:.3f} vs Mixed-F16 cos={res['f16_cos_retention']:.4f}"
        )

    def _on_start_lora_run(self) -> None:
        if self._lora_running:
            return
        base_gguf = self._ent_lora_base.get_text().strip()
        if not base_gguf:
            self._append_lora_log("[ERROR] Select a Base GGUF file first.")
            return
        is_train = self._cmb_lora_mode.get_active() == 1
        npz_path = "" if is_train else self._ent_lora_npz.get_text().strip()
        ds_path = self._ent_lora_jsonl.get_text().strip() if is_train else ""
        hf_id = self._ent_lora_hf_base.get_text().strip() if is_train else ""
        if not is_train and not npz_path:
            self._append_lora_log("[ERROR] Select a .lora.npz adapter file (or switch to JSONL Train mode).")
            return
        if is_train and (not ds_path or not hf_id):
            self._append_lora_log("[ERROR] Provide both a JSONL dataset and HF PyTorch Base ID for Train mode.")
            return

        self._lora_running = True
        self._lora_cancel = threading.Event()
        self._btn_run_lora.set_sensitive(False)
        self._btn_cancel_lora.set_sensitive(True)
        self._txt_lora_log.get_buffer().set_text("")
        self._lora_progress.set_fraction(0.03)
        self._lora_progress.set_text("Starting Mixed-F16 LoRA...")

        kwargs = dict(
            name=self._ent_lora_name.get_text().strip() or "Mixed-F16 Partner",
            base_gguf=base_gguf,
            npz_path=npz_path or None,
            dataset_jsonl=ds_path or None,
            hf_model_id=hf_id,
            ollama_base_name=self._ent_lora_tag.get_text().strip(),
            rank=int(self._spn_lora_rank.get_value()),
            alpha=float(self._spn_lora_alpha.get_value()),
            epochs=int(self._spn_lora_epochs.get_value()),
            lr=float(self._spn_lora_lr.get_value()) * 1e-4,
            n_last_layers=int(self._spn_lora_layers.get_value()),
            export_standalone_adapter=bool(self._chk_lora_export_gguf.get_active()),
            register_partner=bool(self._chk_lora_graduate.get_active()),
            registry_path=self.registry.path,
            cancel_event=self._lora_cancel,
        )

        def on_prog(ev: dict[str, Any]) -> None:
            frac = max(0.0, min(1.0, float(ev.get("fraction") or 0.0)))
            msg = str(ev.get("message") or ev.get("stage") or "")
            GLib.idle_add(self._lora_progress.set_fraction, frac)
            GLib.idle_add(self._lora_progress.set_text, msg[:64])
            if msg:
                GLib.idle_add(self._append_lora_log, f"[{ev.get('stage', '')}] {msg}")

        def work() -> None:
            try:
                rep = run_f16_lora_pipeline(**kwargs, on_progress=on_prog)
                GLib.idle_add(self._on_lora_finished, rep, "")
            except Exception as exc:
                GLib.idle_add(self._on_lora_finished, None, str(exc))

        threading.Thread(target=work, daemon=True).start()

    def _on_cancel_lora_run(self) -> None:
        if self._lora_cancel is not None:
            self._lora_cancel.set()
            self._append_lora_log("[CANCEL] Cancellation requested...")

    def _on_lora_finished(self, report: Optional[dict[str, Any]], err: str) -> bool:
        self._lora_running = False
        self._btn_run_lora.set_sensitive(True)
        self._btn_cancel_lora.set_sensitive(False)
        if err:
            self._lora_progress.set_text("Failed")
            self._append_lora_log(f"[ERROR] {err}")
            return False
        if not report or not report.get("ok"):
            self._lora_progress.set_text("Cancelled")
            self._append_lora_log("[INFO] Mixed-F16 LoRA run cancelled.")
            return False
        self._lora_progress.set_fraction(1.0)
        self._lora_progress.set_text("Complete")
        f14 = report.get("f14_audit") or {}
        pr = report.get("patch_receipt") or {}
        self._append_lora_log(
            f"[DONE] {report['active_tag']} | patched={pr.get('patched_tensors')}t | "
            f"Q4_0 cos={f14.get('mean_q4_0_cos_retention')} -> F16 cos={pr.get('mean_f16_cos_retention')} | "
            f"SHA-384 {str(report.get('receipt_sha384') or '')[:16]}..."
        )
        self.refresh_partners()
        if self.on_models_changed is not None:
            try:
                self.on_models_changed()
            except Exception:
                pass
        return False

    def _wrap_scroll(self, child: Gtk.Widget) -> Gtk.ScrolledWindow:
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_shadow_type(Gtk.ShadowType.NONE)
        sc.set_min_content_width(0)
        sc.add(child)
        return sc

    def set_wizard_stage(self, stage_key: str) -> None:
        self.wizard_stack.set_visible_child_name(stage_key)
        for k, btn in self._step_buttons.items():
            ctx = btn.get_style_context()
            if k == stage_key:
                ctx.add_class("gem-iso-step-btn-active")
            else:
                ctx.remove_class("gem-iso-step-btn-active")
        idx = next((i for i, (k, _l) in enumerate(self._stage_order) if k == stage_key), 0)
        self._wiz_prev_btn.set_sensitive(idx > 0)
        self._wiz_next_btn.set_sensitive(idx < len(self._stage_order) - 1)
        self._wiz_status_lbl.set_text(_STAGE_DESCRIPTIONS.get(stage_key, ""))
        if stage_key == "stage3":
            self._rebuild_manual_weight_sliders()
            self._render_tasks_editor()
        if stage_key == "stage4":
            self._refresh_stage4_summary()
        if stage_key == "stage5":
            self._refresh_stage5_view()

    def _wizard_prev(self) -> None:
        cur = self.wizard_stack.get_visible_child_name() or "stage1"
        keys = [k for k, _ in self._stage_order]
        i = keys.index(cur) if cur in keys else 0
        if i > 0:
            self.set_wizard_stage(keys[i - 1])

    def _wizard_next(self) -> None:
        cur = self.wizard_stack.get_visible_child_name() or "stage1"
        keys = [k for k, _ in self._stage_order]
        i = keys.index(cur) if cur in keys else 0
        if i + 1 < len(keys):
            self.set_wizard_stage(keys[i + 1])

    def _build_stage1_recipe(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top_card.get_style_context().add_class("gem-iso-card")
        top_card.get_style_context().add_class("gem-iso-card-blue")

        row_kind = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl_k = Gtk.Label(label="Mode:", xalign=0)
        lbl_k.get_style_context().add_class("gem-iso-title")
        self._chk_is_partner = Gtk.CheckButton(label="Add to Lab Partners Bench")
        self._chk_is_partner.set_tooltip_text("Register as a functional cross-family Lab Partner on the Lab Partners bench")
        self._chk_is_partner.set_active(True)
        row_kind.pack_start(lbl_k, False, False, 0)
        row_kind.pack_start(self._chk_is_partner, True, True, 0)
        top_card.pack_start(row_kind, False, False, 0)

        lbl_a = Gtk.Label(label="Starter Archetype Presets (1-click fills prompt, rubric, and CGEM defaults):", xalign=0)
        lbl_a.get_style_context().add_class("gem-iso-sub")
        lbl_a.set_ellipsize(Pango.EllipsizeMode.END)
        top_card.pack_start(lbl_a, False, False, 0)

        # 2-column responsive archetype grid (zero right-edge clipping at 600px)
        arch_flow = Gtk.FlowBox()
        arch_flow.set_max_children_per_line(2)
        arch_flow.set_min_children_per_line(1)
        arch_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        arch_flow.set_homogeneous(True)
        arch_flow.set_column_spacing(6)
        arch_flow.set_row_spacing(6)
        self._archetype_buttons: dict[str, Gtk.Button] = {}
        for arch in LAB_PARTNER_ARCHETYPES:
            aid = arch["id"]
            b = Gtk.Button()
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-iso-step-btn")
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            t1 = Gtk.Label(label=arch["name"], xalign=0)
            t1.get_style_context().add_class("gem-iso-title")
            t1.set_ellipsize(Pango.EllipsizeMode.END)
            t1.set_width_chars(8)
            t2 = Gtk.Label(label=arch["role_label"], xalign=0)
            t2.get_style_context().add_class("gem-iso-sub")
            t2.set_ellipsize(Pango.EllipsizeMode.END)
            t2.set_width_chars(8)
            inner.pack_start(t1, False, False, 0)
            inner.pack_start(t2, False, False, 0)
            b.add(inner)
            b.connect("clicked", lambda *_a, k=aid: self._apply_archetype(k))
            self._archetype_buttons[aid] = b
            arch_flow.add(b)
        top_card.pack_start(arch_flow, False, False, 0)
        box.pack_start(top_card, False, False, 0)

        # Identity & Runtime fields
        form_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        form_card.get_style_context().add_class("gem-iso-card")
        grid = Gtk.Grid(column_spacing=8, row_spacing=5)

        self._ent_name = Gtk.Entry()
        self._ent_name.set_width_chars(10)
        self._ent_name.set_placeholder_text("e.g. Elena Vance or gem-reviewer")
        self._ent_name.connect("changed", self._on_name_changed)
        self._ent_role = Gtk.Entry()
        self._ent_role.set_width_chars(10)
        self._ent_role.set_placeholder_text("e.g. Adversarial Reviewer & Fact Auditor")
        self._ent_motto = Gtk.Entry()
        self._ent_motto.set_width_chars(10)
        self._ent_motto.set_placeholder_text("Short operating rule for this partner")
        self._ent_ollama_base = Gtk.Entry()
        self._ent_ollama_base.set_width_chars(10)
        self._ent_ollama_base.set_placeholder_text("gem-partner-elena")

        self._cmb_backbone = Gtk.ComboBoxText()
        self._backbone_keys = list(SUPPORTED_BACKBONES.keys())
        for bk in self._backbone_keys:
            self._cmb_backbone.append_text(SUPPORTED_BACKBONES[bk]["label"])
        self._cmb_backbone.set_active(0)
        self._cmb_backbone.connect("changed", self._on_backbone_changed)

        self._ent_mmproj = Gtk.Entry()
        self._ent_mmproj.set_width_chars(10)
        self._ent_mmproj.set_placeholder_text("Optional BF16 mmproj .gguf path for native vision")

        for r, (lab, w) in enumerate((
            ("Partner Name:", self._ent_name),
            ("Role / Focus:", self._ent_role),
            ("Desk Motto:", self._ent_motto),
            ("Ollama Prefix:", self._ent_ollama_base),
            ("Backbone:", self._cmb_backbone),
            ("Vision mmproj:", self._ent_mmproj),
        )):
            l = Gtk.Label(label=lab, xalign=0)
            l.get_style_context().add_class("gem-iso-sub")
            w.set_hexpand(True)
            grid.attach(l, 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
        form_card.pack_start(grid, False, False, 0)

        # Runtime parameters grid (compact 3+2 layout so min_width stays <= 420px)
        rt_grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        self._spn_temp = Gtk.SpinButton.new_with_range(0.0, 1.5, 0.05)
        self._spn_temp.set_digits(2)
        self._spn_temp.set_width_chars(4)
        self._spn_top_p = Gtk.SpinButton.new_with_range(0.1, 1.0, 0.05)
        self._spn_top_p.set_digits(2)
        self._spn_top_p.set_width_chars(4)
        self._spn_top_k = Gtk.SpinButton.new_with_range(1, 200, 5)
        self._spn_top_k.set_width_chars(3)
        self._spn_repeat = Gtk.SpinButton.new_with_range(1.0, 1.5, 0.01)
        self._spn_repeat.set_digits(2)
        self._spn_repeat.set_width_chars(4)
        self._spn_ctx = Gtk.SpinButton.new_with_range(1024, 16384, 512)
        self._spn_ctx.set_width_chars(5)
        for idx, (lab, spn) in enumerate((
            ("Temp", self._spn_temp),
            ("Top-P", self._spn_top_p),
            ("Top-K", self._spn_top_k),
            ("Repeat", self._spn_repeat),
            ("Ctx", self._spn_ctx),
        )):
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l = Gtk.Label(label=lab, xalign=0)
            l.get_style_context().add_class("gem-iso-sub")
            col.pack_start(l, False, False, 0)
            col.pack_start(spn, False, False, 0)
            col.set_hexpand(True)
            rt_grid.attach(col, idx % 3, idx // 3, 1, 1)
        form_card.pack_start(rt_grid, False, False, 0)

        # System Prompt
        sys_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_sys = Gtk.Label(label="System Craft Prompt (keep concise and positive):", xalign=0)
        l_sys.get_style_context().add_class("gem-iso-sub")
        l_sys.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_prompt_words = Gtk.Label(label="0 words", xalign=1)
        self._lbl_prompt_words.get_style_context().add_class("gem-iso-sub")
        sys_hdr.pack_start(l_sys, True, True, 0)
        sys_hdr.pack_end(self._lbl_prompt_words, False, False, 0)
        form_card.pack_start(sys_hdr, False, False, 0)

        self._txt_sys_prompt = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self._txt_sys_prompt.get_buffer().connect("changed", self._update_prompt_word_count)
        sc_sys = Gtk.ScrolledWindow()
        sc_sys.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc_sys.set_min_content_width(0)
        sc_sys.set_min_content_height(78)
        sc_sys.add(self._txt_sys_prompt)
        form_card.pack_start(sc_sys, False, False, 0)

        box.pack_start(form_card, False, False, 0)
        return box

    def _build_stage2_isotopes(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        # Storage Pool & Quantizer Pre-Flight Strip (prevents ENOSPC before pulling multi-GB Q8_0s)
        pool_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        pool_card.get_style_context().add_class("gem-iso-card")
        pool_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pl_title = Gtk.Label(label="Weights Storage Pool & Quantizer", xalign=0)
        pl_title.get_style_context().add_class("gem-iso-title")
        pl_title.set_ellipsize(Pango.EllipsizeMode.END)
        pool_hdr.pack_start(pl_title, True, True, 0)
        self._pill_disk_health = _pill("Checking disk...", "blue")
        self._pill_quant_health = _pill("Quantizer...", "")
        pool_hdr.pack_end(self._pill_quant_health, False, False, 0)
        pool_hdr.pack_end(self._pill_disk_health, False, False, 0)
        pool_card.pack_start(pool_hdr, False, False, 0)

        pool_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._cmb_storage_pool = Gtk.ComboBoxText()
        self._cmb_storage_pool.set_hexpand(True)
        for cell in self._cmb_storage_pool.get_cells():
            if isinstance(cell, Gtk.CellRendererText):
                cell.set_property("ellipsize", Pango.EllipsizeMode.MIDDLE)
        self._cmb_storage_pool.connect("changed", self._on_storage_pool_selected)
        pool_row.pack_start(self._cmb_storage_pool, True, True, 0)
        pool_row.pack_end(_action_btn("Refresh", "Re-scan free disk space and llama-quantize binary", self._refresh_storage_env), False, False, 0)
        pool_row.pack_end(_action_btn("Browse", "Pick a custom writable weights directory on any drive", self._on_browse_storage_pool), False, False, 0)
        pool_card.pack_start(pool_row, False, False, 0)

        self._lbl_pool_advisory = Gtk.Label(label="", xalign=0)
        self._lbl_pool_advisory.get_style_context().add_class("gem-iso-sub")
        self._lbl_pool_advisory.set_line_wrap(True)
        self._lbl_pool_advisory.set_xalign(0)
        pool_card.pack_start(self._lbl_pool_advisory, False, False, 0)
        box.pack_start(pool_card, False, False, 0)

        # Discovery controls split onto 2 crisp rows so buttons never clip
        ctrl = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ctrl.get_style_context().add_class("gem-iso-card")
        ctrl.get_style_context().add_class("gem-iso-card-blue")

        row_hf = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._ent_hf_iso_query = Gtk.SearchEntry(placeholder_text="Search HF Q8_0 GGUF isotopes...")
        self._ent_hf_iso_query.set_width_chars(10)
        row_hf.pack_start(self._ent_hf_iso_query, True, True, 0)
        row_hf.pack_end(_action_btn("Search HF", "Find Q8_0 fine-tunes on Hugging Face Hub", self._on_search_hf_isotopes, variant="primary"), False, False, 0)
        ctrl.pack_start(row_hf, False, False, 0)

        row_src = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row_src.pack_start(_action_btn("Scan Local Q8_0", "Discover local Q8_0 / F16 GGUF checkpoints offline", self._on_scan_local_isotopes), False, False, 0)
        row_src.pack_start(_action_btn("+ Pick File", "Pick a local .gguf isotope from disk", self._on_pick_local_gguf), False, False, 0)
        ctrl.pack_start(row_src, False, False, 0)

        self._lbl_stage2_status = Gtk.Label(
            label="Pick >= 2 same-backbone Q8_0/F16/F32 isotopes. Stage 0 HTTP-Range probe rejects shape mismatches before downloading.",
            xalign=0,
        )
        self._lbl_stage2_status.get_style_context().add_class("gem-iso-sub")
        self._lbl_stage2_status.set_line_wrap(True)
        self._lbl_stage2_status.set_xalign(0)
        ctrl.pack_start(self._lbl_stage2_status, False, False, 0)

        self._discovery_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ctrl.pack_start(self._discovery_box, False, False, 0)
        box.pack_start(ctrl, False, False, 0)

        # Selected Isotopes Basket
        basket = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        basket.get_style_context().add_class("gem-iso-card")
        bt = Gtk.Label(label="Selected Isotopes Basket (First isotope = KV Header Donor):", xalign=0)
        bt.get_style_context().add_class("gem-iso-title")
        bt.set_ellipsize(Pango.EllipsizeMode.END)
        basket.pack_start(bt, False, False, 0)

        bh = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bh.pack_start(_action_btn("Verify Stage 1 Vet + Parity", "Run Layer-1 static supply-chain vet and exact tensor parity across all selected isotopes", self._on_verify_stage1, variant="primary"), False, False, 0)
        bh.pack_start(_action_btn("Clear", "Clear selected isotopes", self._clear_isotopes), False, False, 0)
        basket.pack_start(bh, False, False, 0)

        self._basket_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        basket.pack_start(self._basket_list, False, False, 0)

        self._lbl_stage1_verdict = Gtk.Label(label="Add at least 2 same-backbone isotopes to verify parity.", xalign=0)
        self._lbl_stage1_verdict.get_style_context().add_class("gem-iso-mono")
        self._lbl_stage1_verdict.set_line_wrap(True)
        self._lbl_stage1_verdict.set_xalign(0)
        basket.pack_start(self._lbl_stage1_verdict, False, False, 0)
        box.pack_start(basket, False, False, 0)

        return box

    def _build_stage3_knobs(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        knobs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        knobs.get_style_context().add_class("gem-iso-card")
        knobs.get_style_context().add_class("gem-iso-card-blue")
        kt = Gtk.Label(label="CGEM Optical Weighting & Streaming Karcher SLERP Knobs", xalign=0)
        kt.get_style_context().add_class("gem-iso-title")
        kt.set_ellipsize(Pango.EllipsizeMode.END)
        knobs.pack_start(kt, False, False, 0)

        grid = Gtk.Grid(column_spacing=8, row_spacing=5)
        self._cmb_formula = Gtk.ComboBoxText()
        self._cmb_formula.append_text("standard (Score + Phi_4 + Pass Rate)")
        self._cmb_formula.append_text("creative (Score + Phi_4 + Swellmark R100)")
        self._cmb_formula.set_active(0)

        self._spn_tau = Gtk.SpinButton.new_with_range(0.02, 0.40, 0.01)
        self._spn_tau.set_digits(2)
        self._spn_tau.set_value(0.12)

        self._spn_tpow = Gtk.SpinButton.new_with_range(0.5, 6.0, 0.25)
        self._spn_tpow.set_digits(2)
        self._spn_tpow.set_value(2.50)

        self._spn_floor = Gtk.SpinButton.new_with_range(0.0, 95.0, 2.5)
        self._spn_floor.set_digits(1)
        self._spn_floor.set_value(65.0)

        self._spn_cap = Gtk.SpinButton.new_with_range(0.25, 1.0, 0.05)
        self._spn_cap.set_digits(2)
        self._spn_cap.set_value(0.55)

        self._spn_karcher = Gtk.SpinButton.new_with_range(1, 8, 1)
        self._spn_karcher.set_value(3)

        self._cmb_quant = Gtk.ComboBoxText()
        for q in ("Q4_K_M", "Q8_0 (skip re-quantize)"):
            self._cmb_quant.append_text(q)
        self._cmb_quant.set_active(0)

        for r, (lab, w) in enumerate((
            ("Utility Formula:", self._cmb_formula),
            ("Optics tau:", self._spn_tau),
            ("Exponent (U^p):", self._spn_tpow),
            ("Prune Floor (w=0):", self._spn_floor),
            ("Max Single Share:", self._spn_cap),
            ("Karcher Iters:", self._spn_karcher),
            ("Runtime Quant:", self._cmb_quant),
        )):
            l = Gtk.Label(label=lab, xalign=0)
            l.get_style_context().add_class("gem-iso-sub")
            w.set_hexpand(True)
            grid.attach(l, 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
        knobs.pack_start(grid, False, False, 0)

        self._chk_skip_tournament = Gtk.CheckButton(
            label="Fast Offline Fusion (equal weights, skip tournament)"
        )
        self._chk_skip_tournament.set_active(False)
        knobs.pack_start(self._chk_skip_tournament, False, False, 0)

        lock_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lock_row.pack_start(
            _action_btn("Lock Pre-Registration", "Seal tasks, thresholds, and promotion gates with SHA-384", self._on_lock_prereg, variant="primary"),
            False, False, 0,
        )
        self._lbl_prereg_sha = Gtk.Label(label="Not yet locked", xalign=0)
        self._lbl_prereg_sha.get_style_context().add_class("gem-iso-mono")
        self._lbl_prereg_sha.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_prereg_sha.set_width_chars(8)
        lock_row.pack_start(self._lbl_prereg_sha, True, True, 0)
        knobs.pack_start(lock_row, False, False, 0)

        recipe_io_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        recipe_io_row.pack_start(
            _action_btn("Export .cgem.json", "Save portable SHA-384 CGEM recipe (zero personal paths)", self._on_export_recipe_clicked),
            False, False, 0,
        )
        recipe_io_row.pack_start(
            _action_btn("Import .cgem.json", "Load a saved portable .cgem.json recipe into this wizard", self._on_import_recipe_clicked),
            False, False, 0,
        )
        self._lbl_recipe_io_status = Gtk.Label(label="Portable recipe ready", xalign=0)
        self._lbl_recipe_io_status.get_style_context().add_class("gem-iso-sub")
        self._lbl_recipe_io_status.set_ellipsize(Pango.EllipsizeMode.END)
        self._lbl_recipe_io_status.set_width_chars(8)
        recipe_io_row.pack_start(self._lbl_recipe_io_status, True, True, 0)
        knobs.pack_start(recipe_io_row, False, False, 0)
        box.pack_start(knobs, False, False, 0)

        # Interactive Normalized Per-Isotope Weight Sliders card
        slider_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        slider_card.get_style_context().add_class("gem-iso-card")
        sh = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._chk_use_manual_weights = Gtk.CheckButton(label="Manual Per-Isotope Weight Sliders")
        self._chk_use_manual_weights.set_tooltip_text(
            "Override tournament-derived weights with exact normalized per-isotope slider shares summing to 100%"
        )
        self._chk_use_manual_weights.set_active(False)
        self._chk_use_manual_weights.connect("toggled", self._on_manual_weights_toggled)
        sh.pack_start(self._chk_use_manual_weights, True, True, 0)
        self._btn_equalize_weights = _action_btn("Equalize", "Set all selected isotopes to equal weight", self._on_equalize_manual_weights)
        self._btn_equalize_weights.set_sensitive(False)
        sh.pack_end(self._btn_equalize_weights, False, False, 0)
        self._lbl_manual_sum = _pill("AUTO CGEM", "blue")
        sh.pack_end(self._lbl_manual_sum, False, False, 0)
        slider_card.pack_start(sh, False, False, 0)

        self._manual_sliders_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        slider_card.pack_start(self._manual_sliders_box, False, False, 0)
        box.pack_start(slider_card, False, False, 0)

        # Expandable Custom Audition & Disjoint Held-Out Task Editor
        rubric_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        rubric_card.get_style_context().add_class("gem-iso-card")
        rt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        rt = Gtk.Label(label="Audition & Held-Out Task Editor", xalign=0)
        rt.get_style_context().add_class("gem-iso-title")
        rt.set_ellipsize(Pango.EllipsizeMode.END)
        rt_row.pack_start(rt, True, True, 0)
        rt_row.pack_end(
            _action_btn("Reset", "Restore default tasks for the active archetype preset", self._on_reset_tasks_defaults),
            False, False, 0,
        )
        rt_row.pack_end(
            _action_btn("+ Add Task", "Add a custom audition or disjoint held-out exam task", lambda: self._open_task_editor_dialog("audition", None), variant="primary"),
            False, False, 0,
        )
        rubric_card.pack_start(rt_row, False, False, 0)

        self._lbl_tasks_preview = Gtk.Label(label="", xalign=0)
        self._lbl_tasks_preview.get_style_context().add_class("gem-iso-sub")
        self._lbl_tasks_preview.set_ellipsize(Pango.EllipsizeMode.END)
        rubric_card.pack_start(self._lbl_tasks_preview, False, False, 0)

        self._tasks_editor_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        rubric_card.pack_start(self._tasks_editor_box, False, False, 0)
        box.pack_start(rubric_card, False, False, 0)

        return box

    def _build_stage4_fuse(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        summary.get_style_context().add_class("gem-iso-card")
        summary.get_style_context().add_class("gem-iso-card-pink")
        st = Gtk.Label(label="Execute Streaming Isotope Fusion (CGEM)", xalign=0)
        st.get_style_context().add_class("gem-iso-title")
        summary.pack_start(st, False, False, 0)

        self._lbl_stage4_summary = Gtk.Label(label="", xalign=0)
        self._lbl_stage4_summary.get_style_context().add_class("gem-iso-mono")
        self._lbl_stage4_summary.set_line_wrap(True)
        self._lbl_stage4_summary.set_xalign(0)
        summary.pack_start(self._lbl_stage4_summary, False, False, 0)

        self._stage4_preflight_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._lbl_stage4_preflight = Gtk.Label(label="", xalign=0)
        self._lbl_stage4_preflight.get_style_context().add_class("gem-iso-sub")
        self._lbl_stage4_preflight.set_line_wrap(True)
        self._lbl_stage4_preflight.set_xalign(0)
        self._stage4_preflight_row.pack_start(self._lbl_stage4_preflight, True, True, 0)
        self._btn_use_rec_pool = _action_btn(
            "Use Recommended Pool",
            "Switch Lab Partners storage pool to the highest-free-space writable volume",
            self._on_use_recommended_pool,
            variant="pink",
        )
        self._btn_use_rec_pool.set_no_show_all(True)
        self._stage4_preflight_row.pack_end(self._btn_use_rec_pool, False, False, 0)
        summary.pack_start(self._stage4_preflight_row, False, False, 0)

        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._btn_run_fusion = _action_btn("Start Isotope Fusion", "Run Stages 1-5 on background thread (< 250 MB RAM streaming SLERP)", self._on_start_fusion, variant="primary")
        self._btn_cancel_fusion = _action_btn("Cancel", "Abort active fusion run", self._on_cancel_fusion, variant="pink")
        self._btn_cancel_fusion.set_sensitive(False)
        act.pack_start(self._btn_run_fusion, False, False, 0)
        act.pack_start(self._btn_cancel_fusion, False, False, 0)
        summary.pack_start(act, False, False, 0)

        self._fuse_progress = Gtk.ProgressBar(show_text=True)
        self._fuse_progress.set_text("Idle")
        summary.pack_start(self._fuse_progress, False, False, 0)

        self._txt_fuse_log = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self._txt_fuse_log.get_style_context().add_class("gem-iso-mono")
        sc_log = Gtk.ScrolledWindow()
        sc_log.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc_log.set_min_content_width(0)
        sc_log.set_min_content_height(190)
        sc_log.add(self._txt_fuse_log)
        summary.pack_start(sc_log, True, True, 0)

        box.pack_start(summary, True, True, 0)
        return box

    def _build_stage5_graduate(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(2)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.get_style_context().add_class("gem-iso-card")
        card.get_style_context().add_class("gem-iso-card-blue")
        t = Gtk.Label(label="Stage 5: Disjoint Held-Out Graduation & Promotion Gate", xalign=0)
        t.get_style_context().add_class("gem-iso-title")
        t.set_ellipsize(Pango.EllipsizeMode.END)
        card.pack_start(t, False, False, 0)

        self._lbl_stage5_report = Gtk.Label(label="Run Stage 4 Isotope Fusion to view the paired McNemar graduation report and SHA-384 receipt.", xalign=0)
        self._lbl_stage5_report.get_style_context().add_class("gem-iso-mono")
        self._lbl_stage5_report.set_line_wrap(True)
        self._lbl_stage5_report.set_xalign(0)
        card.pack_start(self._lbl_stage5_report, False, False, 0)

        self._stage5_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        card.pack_start(self._stage5_actions, False, False, 0)
        box.pack_start(card, False, False, 0)
        return box

    # ------------------------------------------------------------------
    # VIEW 2: LAB PARTNERS WORKBENCH
    # ------------------------------------------------------------------

    def _build_lab_partners_view(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_border_width(2)

        # Cross-Family Diversity Banner (stacked rows so 0 buttons ever clip in split pane)
        banner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        banner.get_style_context().add_class("gem-iso-banner")

        t1 = Gtk.Label(label="Lab Partners Bench · Cross-Family Open-Weight Team", xalign=0)
        t1.get_style_context().add_class("gem-iso-title")
        t1.set_ellipsize(Pango.EllipsizeMode.END)
        banner.pack_start(t1, False, False, 0)

        self._lbl_diversity = Gtk.Label(label="Loading cross-family bench diversity...", xalign=0)
        self._lbl_diversity.get_style_context().add_class("gem-iso-sub")
        self._lbl_diversity.set_ellipsize(Pango.EllipsizeMode.END)
        banner.pack_start(self._lbl_diversity, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_row.pack_start(_action_btn("+ New Partner", "Open the 5-stage Isotope Fusion wizard for a new Lab Partner", self._on_new_partner_clicked, variant="primary"), False, False, 0)
        btn_row.pack_start(_action_btn("Pair Cross-Family Duo", "Auto-assign two different-lineage Lab Partners as GEM Target and Reference Peer (gamma_ID=0)", self._on_pair_cross_family_duo, variant="pink"), False, False, 0)
        btn_row.pack_start(_action_btn("Self-Play", "Zero-label cross-family self-play harvest (gamma_ID=0) generating verified Gen N+1 JSONL exemplars", self._on_run_cross_family_selfplay), False, False, 0)
        btn_row.pack_start(_action_btn("Import Crew", "Read-only import of existing fused Isotope Fusion staff from disk", self._on_import_existing_crew), False, False, 0)
        banner.pack_start(btn_row, False, False, 0)

        self._diversity_pills_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        banner.pack_start(self._diversity_pills_box, False, False, 0)
        root.pack_start(banner, False, False, 0)

        # Compact filter bar (fits inside 600px cleanly)
        filt = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._ent_partner_search = Gtk.SearchEntry(placeholder_text="Filter partners...")
        self._ent_partner_search.set_width_chars(8)
        self._ent_partner_search.connect("search-changed", lambda *_: self.refresh_partners())
        filt.pack_start(self._ent_partner_search, True, True, 0)

        self._cmb_partner_family = Gtk.ComboBoxText()
        for f in ("All Families", "qwen", "gemma3", "gemma2", "llama"):
            self._cmb_partner_family.append_text(f)
        self._cmb_partner_family.set_active(0)
        self._cmb_partner_family.connect("changed", lambda *_: self.refresh_partners())
        filt.pack_start(self._cmb_partner_family, False, False, 0)

        self._cmb_partner_status = Gtk.ComboBoxText()
        for st in ("All", "Promoted", "Held"):
            self._cmb_partner_status.append_text(st)
        self._cmb_partner_status.set_active(0)
        self._cmb_partner_status.connect("changed", lambda *_: self.refresh_partners())
        filt.pack_start(self._cmb_partner_status, False, False, 0)
        root.pack_start(filt, False, False, 0)

        # Responsive Lab Partner cards list (1 col in split-pane, 2 cols when wide)
        self._partners_flow = Gtk.FlowBox()
        self._partners_flow.set_valign(Gtk.Align.START)
        self._partners_flow.set_max_children_per_line(2)
        self._partners_flow.set_min_children_per_line(1)
        self._partners_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._partners_flow.set_homogeneous(True)
        self._partners_flow.set_column_spacing(8)
        self._partners_flow.set_row_spacing(8)
        self._partners_flow.set_border_width(2)
        sc_cards = Gtk.ScrolledWindow()
        sc_cards.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc_cards.set_shadow_type(Gtk.ShadowType.NONE)
        sc_cards.set_min_content_width(0)
        sc_cards.add(self._partners_flow)
        root.pack_start(sc_cards, True, True, 0)

        # Collapsible Quick Cross-Family Desk Bench
        exp = Gtk.Expander(label="Quick Cross-Family Desk Bench (Ask 1-4 Selected Lab Partners)")
        exp.set_expanded(False)
        bench_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        bench_box.get_style_context().add_class("gem-iso-card")

        b_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._ent_bench_prompt = Gtk.Entry()
        self._ent_bench_prompt.set_width_chars(10)
        self._ent_bench_prompt.set_placeholder_text("Ask selected Lab Partners to critique, verify math, or compare...")
        b_row.pack_start(self._ent_bench_prompt, True, True, 0)
        self._btn_bench_ask = _action_btn("Ask", "Run sequentially across checked Lab Partners with live GEM optics (zero swap)", self._on_ask_selected_partners, variant="primary")
        b_row.pack_start(self._btn_bench_ask, False, False, 0)
        bench_box.pack_start(b_row, False, False, 0)

        self._lbl_bench_independence = Gtk.Label(label="Check 'Bench' on 2+ partners from different vendor families for gamma_ID=0 independent review.", xalign=0)
        self._lbl_bench_independence.get_style_context().add_class("gem-iso-sub")
        self._lbl_bench_independence.set_line_wrap(True)
        self._lbl_bench_independence.set_xalign(0)
        bench_box.pack_start(self._lbl_bench_independence, False, False, 0)

        self._txt_bench_out = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self._txt_bench_out.get_style_context().add_class("gem-iso-mono")
        sc_bo = Gtk.ScrolledWindow()
        sc_bo.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc_bo.set_min_content_width(0)
        sc_bo.set_min_content_height(120)
        sc_bo.add(self._txt_bench_out)
        bench_box.pack_start(sc_bo, False, False, 0)

        exp.add(bench_box)
        root.pack_start(exp, False, False, 0)
        return root

    # ------------------------------------------------------------------
    # WIZARD LOGIC & HANDLERS
    # ------------------------------------------------------------------

    def _apply_archetype(self, archetype_id: str) -> None:
        arch = ARCHETYPE_BY_ID.get(archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        self._selected_archetype_id = arch["id"]
        for aid, btn in self._archetype_buttons.items():
            ctx = btn.get_style_context()
            if aid == self._selected_archetype_id:
                ctx.add_class("gem-iso-step-btn-active")
            else:
                ctx.remove_class("gem-iso-step-btn-active")

        self._ent_name.set_text(arch["name"])
        self._ent_role.set_text(arch["role_label"])
        self._ent_motto.set_text(arch["desk_motto"])
        self._ent_ollama_base.set_text(f"gem-partner-{slugify_partner_id(arch['name'])}")

        rec_bk = arch.get("recommended_backbone", "llama32_3b")
        if rec_bk in self._backbone_keys:
            self._cmb_backbone.set_active(self._backbone_keys.index(rec_bk))

        rt = arch["runtime"]
        self._spn_temp.set_value(float(rt.get("temperature", 0.40)))
        self._spn_top_p.set_value(float(rt.get("top_p", 0.90)))
        self._spn_top_k.set_value(int(rt.get("top_k", 40)))
        self._spn_repeat.set_value(float(rt.get("repeat_penalty", 1.07)))
        self._spn_ctx.set_value(int(rt.get("num_ctx", 2048)))
        self._txt_sys_prompt.get_buffer().set_text(arch["system_prompt"])

        cg = arch["cgem"]
        self._cmb_formula.set_active(1 if arch.get("formula_mode") == "creative" else 0)
        self._spn_tau.set_value(float(cg.get("tau", 0.12)))
        self._spn_tpow.set_value(float(cg.get("temperature_power", 2.5)))
        self._spn_floor.set_value(float(cg.get("min_score_floor", 65.0)))
        self._spn_cap.set_value(float(cg.get("max_single_share", 0.55)))
        self._spn_karcher.set_value(int(cg.get("karcher_iters", 3)))

        self._custom_audition_tasks = copy.deepcopy(list(arch.get("audition_tasks") or []))
        self._custom_heldout_tasks = copy.deepcopy(list(arch.get("heldout_tasks") or []))
        self._refresh_tasks_preview()
        self._render_tasks_editor()
        self._rebuild_manual_weight_sliders()
        self._locked_prereg = None
        self._lbl_prereg_sha.set_text("Not yet locked")

    def _on_name_changed(self, _entry: Gtk.Entry) -> None:
        slug = slugify_partner_id(self._ent_name.get_text())
        if not self._ent_ollama_base.has_focus():
            self._ent_ollama_base.set_text(f"gem-partner-{slug}")

    def _on_backbone_changed(self, _cmb: Gtk.ComboBoxText) -> None:
        idx = self._cmb_backbone.get_active()
        if 0 <= idx < len(self._backbone_keys):
            bk = SUPPORTED_BACKBONES[self._backbone_keys[idx]]
            self._ent_hf_iso_query.set_text(bk.get("hf_search_hint", "Q8_0 GGUF"))

    def _update_prompt_word_count(self, buf: Gtk.TextBuffer) -> None:
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        words = len(txt.split())
        warn = " (long for 2B-4B)" if words > 240 else ""
        self._lbl_prompt_words.set_text(f"{words}w{warn}")

    def _refresh_tasks_preview(self) -> None:
        aud = self._custom_audition_tasks
        ho = self._custom_heldout_tasks
        self._lbl_tasks_preview.set_text(
            f"Audition: {len(aud)} task(s) (derives CGEM weights) · Disjoint Held-Out: {len(ho)} unseen task(s) (Stage 5 McNemar gate)"
        )

    def _render_tasks_editor(self) -> None:
        self._refresh_tasks_preview()
        self._clear_box(self._tasks_editor_box)
        if not self._custom_audition_tasks and not self._custom_heldout_tasks:
            lbl = Gtk.Label(label="No tasks configured. Click '+ Add Task' or 'Reset' to restore defaults.", xalign=0)
            lbl.get_style_context().add_class("gem-iso-sub")
            self._tasks_editor_box.pack_start(lbl, False, False, 0)
            self._tasks_editor_box.show_all()
            return

        for split, tag, variant, items in (
            ("audition", "AUD", "blue", self._custom_audition_tasks),
            ("heldout", "HO", "pink", self._custom_heldout_tasks),
        ):
            for idx, task in enumerate(items):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
                row.pack_start(_pill(tag, variant), False, False, 0)
                t_lbl = Gtk.Label(label=f"{task.get('title') or task.get('id')}", xalign=0)
                t_lbl.get_style_context().add_class("gem-iso-mono")
                t_lbl.set_ellipsize(Pango.EllipsizeMode.END)
                t_lbl.set_width_chars(10)
                t_lbl.set_tooltip_text(str(task.get("prompt") or "")[:300])
                row.pack_start(t_lbl, True, True, 0)
                row.pack_end(
                    _action_btn("x", "Remove task", lambda s=split, i=idx: self._delete_custom_task(s, i)),
                    False, False, 0,
                )
                row.pack_end(
                    _action_btn("Edit", "Edit task prompt, keywords, and word bounds", lambda s=split, i=idx: self._open_task_editor_dialog(s, i)),
                    False, False, 0,
                )
                self._tasks_editor_box.pack_start(row, False, False, 0)
        self._tasks_editor_box.show_all()

    def _delete_custom_task(self, split: str, idx: int) -> None:
        target = self._custom_audition_tasks if split == "audition" else self._custom_heldout_tasks
        if 0 <= idx < len(target):
            target.pop(idx)
            self._locked_prereg = None
            self._lbl_prereg_sha.set_text("Modified (re-lock)")
            self._render_tasks_editor()

    def _on_reset_tasks_defaults(self) -> None:
        arch = ARCHETYPE_BY_ID.get(self._selected_archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        self._custom_audition_tasks = copy.deepcopy(list(arch.get("audition_tasks") or []))
        self._custom_heldout_tasks = copy.deepcopy(list(arch.get("heldout_tasks") or []))
        self._locked_prereg = None
        self._lbl_prereg_sha.set_text("Reset (re-lock)")
        self._render_tasks_editor()

    def _open_task_editor_dialog(self, split: str, idx: Optional[int]) -> None:
        existing: dict[str, Any] = {}
        if idx is not None:
            src = self._custom_audition_tasks if split == "audition" else self._custom_heldout_tasks
            if 0 <= idx < len(src):
                existing = dict(src[idx])

        dlg = Gtk.Dialog(title="Edit Custom Task" if idx is not None else "Add Custom Audition / Held-Out Task")
        dlg.set_default_size(520, 380)
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Save Task", Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)

        grid = Gtk.Grid(column_spacing=8, row_spacing=6)
        cmb_split = Gtk.ComboBoxText()
        cmb_split.append_text("Audition (derives CGEM isotope weights)")
        cmb_split.append_text("Disjoint Held-Out (Stage 5 McNemar gate)")
        cmb_split.set_active(0 if split == "audition" else 1)

        ent_title = Gtk.Entry()
        ent_title.set_placeholder_text("Short task title, e.g. Exact McNemar Denominator Check")
        ent_title.set_text(str(existing.get("title") or ""))

        ent_kw = Gtk.Entry()
        ent_kw.set_placeholder_text("Comma-separated required terms, e.g. denominator, p=1.0, evidence")
        ent_kw.set_text(extract_task_keywords(existing) if existing else "")

        spn_min = Gtk.SpinButton.new_with_range(5, 500, 5)
        spn_min.set_value(int(existing.get("min_words", 15)))
        spn_max = Gtk.SpinButton.new_with_range(20, 1200, 10)
        spn_max.set_value(int(existing.get("max_words", 220)))
        chk_ast = Gtk.CheckButton(label="Run Python AST + runtime metrics verifier on code block")
        chk_ast.set_active(bool(existing.get("check_python_ast", False)))

        for r, (lab, w) in enumerate((
            ("Split:", cmb_split),
            ("Title:", ent_title),
            ("Required Keywords:", ent_kw),
            ("Min Words:", spn_min),
            ("Max Words:", spn_max),
        )):
            l = Gtk.Label(label=lab, xalign=0)
            w.set_hexpand(True)
            grid.attach(l, 0, r, 1, 1)
            grid.attach(w, 1, r, 1, 1)
        area.pack_start(grid, False, False, 0)
        area.pack_start(chk_ast, False, False, 0)

        area.pack_start(Gtk.Label(label="Prompt:", xalign=0), False, False, 0)
        tv = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR)
        tv.get_buffer().set_text(str(existing.get("prompt") or ""))
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(110)
        sc.add(tv)
        area.pack_start(sc, True, True, 0)
        dlg.show_all()

        resp = dlg.run()
        buf = tv.get_buffer()
        prompt_txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        new_split = "audition" if cmb_split.get_active() == 0 else "heldout"
        title_txt = ent_title.get_text().strip()
        kw_txt = ent_kw.get_text().strip()
        min_w = int(spn_min.get_value())
        max_w = int(spn_max.get_value())
        ast_flag = bool(chk_ast.get_active())
        dlg.destroy()

        if resp != Gtk.ResponseType.OK or not title_txt or not prompt_txt:
            return

        payload: dict[str, Any] = {
            "id": str(existing.get("id") or ""),
            "title": title_txt,
            "prompt": prompt_txt,
            "min_words": min_w,
            "max_words": max_w,
            "check_python_ast": ast_flag,
        }
        if kw_txt:
            payload["required_keywords"] = kw_txt
        elif existing.get("required_groups"):
            payload["required_groups"] = existing["required_groups"]

        target_list = self._custom_audition_tasks if new_split == "audition" else self._custom_heldout_tasks
        norm = normalize_task_entry(
            payload,
            default_prefix="aud" if new_split == "audition" else "ho",
            index=len(target_list) + 1,
        )
        if idx is not None:
            orig_list = self._custom_audition_tasks if split == "audition" else self._custom_heldout_tasks
            if split == new_split and 0 <= idx < len(orig_list):
                orig_list[idx] = norm
            else:
                if 0 <= idx < len(orig_list):
                    orig_list.pop(idx)
                target_list.append(norm)
        else:
            target_list.append(norm)

        self._locked_prereg = None
        self._lbl_prereg_sha.set_text("Modified (re-lock)")
        self._render_tasks_editor()

    # --- Interactive Normalized Per-Isotope Weight Sliders ---

    def _get_normalized_manual_weights(self) -> dict[str, float]:
        keys = [x["key"] for x in self._selected_isotopes]
        if not keys:
            return {}
        raw = {k: max(0.0, float(self._manual_weights_raw.get(k, 100.0 / len(keys)))) for k in keys}
        if sum(raw.values()) <= 0.0:
            raw = {k: 1.0 for k in keys}
        return normalize_manual_weights(raw, keys=keys)["weights"]

    def _rebuild_manual_weight_sliders(self) -> None:
        self._clear_box(self._manual_sliders_box)
        self._manual_weight_scales.clear()
        keys = [x["key"] for x in self._selected_isotopes]
        active = bool(self._chk_use_manual_weights.get_active())
        self._btn_equalize_weights.set_sensitive(active and len(keys) >= 2)

        if len(keys) < 2:
            msg = "Select >= 2 isotopes in Stage 2 to enable live per-isotope weight sliders."
            lbl = Gtk.Label(label=msg, xalign=0)
            lbl.get_style_context().add_class("gem-iso-sub")
            self._manual_sliders_box.pack_start(lbl, False, False, 0)
            self._lbl_manual_sum.set_text("AUTO CGEM" if not active else "NEED 2+")
            self._manual_sliders_box.show_all()
            return

        # Preserve existing weights for surviving keys, seed newcomers fairly
        default_val = 100.0 / len(keys)
        self._manual_weights_raw = {
            k: float(self._manual_weights_raw.get(k, default_val)) for k in keys
        }
        norm = self._get_normalized_manual_weights()

        self._updating_weight_sliders = True
        try:
            for iso in self._selected_isotopes:
                k = iso["key"]
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                lbl_k = Gtk.Label(label=iso["name"], xalign=0)
                lbl_k.get_style_context().add_class("gem-iso-mono")
                lbl_k.set_ellipsize(Pango.EllipsizeMode.END)
                lbl_k.set_width_chars(10)
                lbl_k.set_max_width_chars(18)

                scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
                scale.set_draw_value(False)
                scale.set_hexpand(True)
                scale.set_value(round(self._manual_weights_raw[k], 1))
                scale.set_sensitive(active)
                scale.connect("value-changed", lambda sc, key=k: self._on_weight_slider_changed(key, sc.get_value()))

                pct_lbl = Gtk.Label(label=f"{norm[k] * 100.0:5.1f}%", xalign=1)
                pct_lbl.get_style_context().add_class("gem-iso-mono")
                pct_lbl.set_width_chars(6)

                row.pack_start(lbl_k, False, False, 0)
                row.pack_start(scale, True, True, 0)
                row.pack_end(pct_lbl, False, False, 0)
                self._manual_sliders_box.pack_start(row, False, False, 0)
                self._manual_weight_scales[k] = (scale, pct_lbl)
        finally:
            self._updating_weight_sliders = False

        self._refresh_manual_weight_readouts()
        self._manual_sliders_box.show_all()

    def _refresh_manual_weight_readouts(self) -> None:
        active = bool(self._chk_use_manual_weights.get_active())
        if not self._selected_isotopes:
            self._lbl_manual_sum.set_text("AUTO CGEM")
            return
        norm = self._get_normalized_manual_weights()
        for k, (_sc, pct_lbl) in self._manual_weight_scales.items():
            pct_lbl.set_text(f"{norm.get(k, 0.0) * 100.0:5.1f}%")
        if active:
            self._lbl_manual_sum.set_text(f"SUM {sum(norm.values()) * 100.0:.1f}%")
        else:
            self._lbl_manual_sum.set_text("AUTO CGEM")

    def _on_manual_weights_toggled(self, chk: Gtk.CheckButton) -> None:
        active = bool(chk.get_active())
        self._btn_equalize_weights.set_sensitive(active and len(self._selected_isotopes) >= 2)
        for _k, (sc, _lbl) in self._manual_weight_scales.items():
            sc.set_sensitive(active)
        self._refresh_manual_weight_readouts()

    def _on_weight_slider_changed(self, key: str, value: float) -> None:
        if self._updating_weight_sliders:
            return
        self._manual_weights_raw[key] = max(0.0, float(value))
        self._refresh_manual_weight_readouts()

    def _on_equalize_manual_weights(self) -> None:
        keys = [x["key"] for x in self._selected_isotopes]
        if not keys:
            return
        eq = round(100.0 / len(keys), 1)
        self._updating_weight_sliders = True
        try:
            for k in keys:
                self._manual_weights_raw[k] = eq
                if k in self._manual_weight_scales:
                    self._manual_weight_scales[k][0].set_value(eq)
        finally:
            self._updating_weight_sliders = False
        self._refresh_manual_weight_readouts()

    # --- Portable .cgem.json Recipe Export / Import ---

    def _on_export_recipe_clicked(self) -> None:
        recipe = self._collect_recipe()
        dlg = Gtk.FileChooserDialog(
            title="Export Portable CGEM Recipe (.cgem.json)",
            action=Gtk.FileChooserAction.SAVE,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
        dlg.set_do_overwrite_confirmation(True)
        dlg.set_current_name(f"{recipe['partner_id']}.cgem.json")
        resp = dlg.run()
        fname = dlg.get_filename()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK or not fname:
            return
        try:
            out = export_cgem_recipe(recipe, fname)
            self._lbl_recipe_io_status.set_text(f"Exported ({out['recipe_sha384'][:14]}...)")
            self._emit_status(f"Exported portable recipe to {out['path']}")
        except Exception as exc:
            self._lbl_recipe_io_status.set_text(f"Export error: {exc}")

    def _on_import_recipe_clicked(self) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Import Portable CGEM Recipe (.cgem.json)",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("CGEM Recipes (*.cgem.json, *.json)")
        flt.add_pattern("*.cgem.json")
        flt.add_pattern("*.json")
        dlg.add_filter(flt)
        resp = dlg.run()
        fname = dlg.get_filename()
        dlg.destroy()
        if resp != Gtk.ResponseType.OK or not fname:
            return
        try:
            loaded = load_cgem_recipe(fname)
            self.apply_loaded_recipe(loaded["recipe"])
            sha_ok = "SHA-384 OK" if loaded["sha384_valid"] else "EDITED"
            self._lbl_recipe_io_status.set_text(f"Imported ({sha_ok})")
            self._emit_status(f"Imported CGEM recipe '{loaded['recipe']['name']}' ({sha_ok})")
        except Exception as exc:
            self._lbl_recipe_io_status.set_text(f"Import error: {exc}")

    def apply_loaded_recipe(self, recipe: Mapping[str, Any]) -> None:
        """Apply a loaded `.cgem.json` recipe cleanly across Stages 1-3."""
        aid = str(recipe.get("archetype_id") or "custom_blank")
        if aid in ARCHETYPE_BY_ID:
            self._selected_archetype_id = aid
            for k, btn in self._archetype_buttons.items():
                ctx = btn.get_style_context()
                if k == aid:
                    ctx.add_class("gem-iso-step-btn-active")
                else:
                    ctx.remove_class("gem-iso-step-btn-active")

        self._generation = max(1, int(recipe.get("generation") or 1))
        self._chk_is_partner.set_active(bool(recipe.get("is_lab_partner", True)))
        self._ent_name.set_text(str(recipe.get("name") or ""))
        self._ent_role.set_text(str(recipe.get("role_label") or ""))
        self._ent_motto.set_text(str(recipe.get("desk_motto") or ""))
        if recipe.get("ollama_base_name"):
            self._ent_ollama_base.set_text(str(recipe["ollama_base_name"]))

        bk = str(recipe.get("backbone_id") or "custom")
        if bk in self._backbone_keys:
            self._cmb_backbone.set_active(self._backbone_keys.index(bk))
        if recipe.get("system_prompt") is not None:
            self._txt_sys_prompt.get_buffer().set_text(str(recipe["system_prompt"]))

        rt = dict(recipe.get("runtime") or {})
        if rt:
            self._spn_temp.set_value(float(rt.get("temperature", 0.40)))
            self._spn_top_p.set_value(float(rt.get("top_p", 0.90)))
            self._spn_top_k.set_value(int(rt.get("top_k", 40)))
            self._spn_repeat.set_value(float(rt.get("repeat_penalty", 1.07)))
            self._spn_ctx.set_value(int(rt.get("num_ctx", 2048)))

        cg = dict(recipe.get("cgem") or {})
        self._cmb_formula.set_active(1 if recipe.get("formula_mode") == "creative" else 0)
        if cg:
            self._spn_tau.set_value(float(cg.get("tau", 0.12)))
            self._spn_tpow.set_value(float(cg.get("temperature_power", 2.5)))
            self._spn_floor.set_value(float(cg.get("min_score_floor", 65.0)))
            self._spn_cap.set_value(float(cg.get("max_single_share", 0.55)))
            self._spn_karcher.set_value(int(cg.get("karcher_iters", 3)))
            self._cmb_quant.set_active(1 if str(cg.get("quant_type", "Q4_K_M")).upper() == "Q8_0" else 0)

        if recipe.get("audition_tasks") is not None:
            self._custom_audition_tasks = copy.deepcopy(list(recipe["audition_tasks"]))
        if recipe.get("heldout_tasks") is not None:
            self._custom_heldout_tasks = copy.deepcopy(list(recipe["heldout_tasks"]))

        use_mw = bool(recipe.get("use_manual_weights", False))
        self._chk_use_manual_weights.set_active(use_mw)
        raw_mw = recipe.get("manual_weights")
        if isinstance(raw_mw, Mapping) and raw_mw:
            self._manual_weights_raw = {str(k): round(float(v) * 100.0, 2) for k, v in raw_mw.items()}

        self._render_tasks_editor()
        self._rebuild_manual_weight_sliders()
        self._locked_prereg = None
        self._lbl_prereg_sha.set_text("Imported (lock before run)")

    def _collect_recipe(self) -> dict[str, Any]:
        arch = ARCHETYPE_BY_ID.get(self._selected_archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        buf = self._txt_sys_prompt.get_buffer()
        sys_txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False).strip()
        bk_idx = max(0, self._cmb_backbone.get_active())
        bk_id = self._backbone_keys[bk_idx] if bk_idx < len(self._backbone_keys) else "custom"
        quant_sel = "Q4_K_M" if self._cmb_quant.get_active() == 0 else "Q8_0"
        name = self._ent_name.get_text().strip() or arch["name"]
        use_mw = bool(self._chk_use_manual_weights.get_active()) and len(self._selected_isotopes) >= 2
        mw_dict = self._get_normalized_manual_weights() if use_mw else {}
        return {
            "partner_id": slugify_partner_id(name),
            "name": name,
            "role_label": self._ent_role.get_text().strip() or arch["role_label"],
            "desk_motto": self._ent_motto.get_text().strip() or arch["desk_motto"],
            "is_lab_partner": bool(self._chk_is_partner.get_active()),
            "archetype_id": self._selected_archetype_id,
            "backbone_id": bk_id,
            "generation": self._generation,
            "ollama_base_name": self._ent_ollama_base.get_text().strip() or f"gem-partner-{slugify_partner_id(name)}",
            "formula_mode": "creative" if self._cmb_formula.get_active() == 1 else "standard",
            "system_prompt": sys_txt,
            "mmproj_path": self._ent_mmproj.get_text().strip(),
            "isotopes": list(self._selected_isotopes),
            "use_manual_weights": use_mw,
            "manual_weights": mw_dict,
            "cgem": {
                "tau": round(self._spn_tau.get_value(), 2),
                "temperature_power": round(self._spn_tpow.get_value(), 2),
                "min_score_floor": round(self._spn_floor.get_value(), 1),
                "max_single_share": round(self._spn_cap.get_value(), 2),
                "karcher_iters": int(self._spn_karcher.get_value()),
                "dot_threshold": 0.9995,
                "stream_row_chunk": 2048,
                "quant_type": quant_sel,
            },
            "runtime": {
                "temperature": round(self._spn_temp.get_value(), 2),
                "top_p": round(self._spn_top_p.get_value(), 2),
                "top_k": int(self._spn_top_k.get_value()),
                "repeat_penalty": round(self._spn_repeat.get_value(), 2),
                "num_ctx": int(self._spn_ctx.get_value()),
            },
            "audition_tasks": copy.deepcopy(self._custom_audition_tasks),
            "heldout_tasks": copy.deepcopy(self._custom_heldout_tasks),
        }

    # --- Storage Pool & Quantizer Pre-Flight Helpers ---

    def _refresh_storage_env(self) -> None:
        env = inspect_fusion_environment()
        self._fusion_env = env
        pools = list(env.get("storage_pools") or [])
        q = dict(env.get("llama_quantize") or {})

        self._updating_pool_combo = True
        try:
            self._cmb_storage_pool.remove_all()
            self._stage2_pool_paths = []
            active_idx = 0
            for idx, pool in enumerate(pools):
                tag = "LOW DISK" if pool["low_disk"] else ("REC" if pool["recommended"] else "OK")
                self._cmb_storage_pool.append_text(
                    f"{pool['label']} ({pool['free_gb']:.2f} GB free · {tag})"
                )
                self._stage2_pool_paths.append(str(pool["path"]))
                if pool.get("is_active"):
                    active_idx = idx
            if self._stage2_pool_paths:
                self._cmb_storage_pool.set_active(active_idx)
                self._cmb_storage_pool.set_tooltip_text(f"Active weights pool: {env.get('weights_root', '')}")
        finally:
            self._updating_pool_combo = False

        # Update health pills
        free_gb = float(env.get("active_free_gb") or 0.0)
        self._pill_disk_health.set_text(f"{free_gb:.2f} GB free" + (" (LOW)" if env.get("low_disk_warning") else ""))
        dctx = self._pill_disk_health.get_style_context()
        for cls in ("gem-iso-pill-blue", "gem-iso-pill-pink", "gem-iso-pill-ok"):
            dctx.remove_class(cls)
        dctx.add_class("gem-iso-pill-pink" if env.get("low_disk_warning") else "gem-iso-pill-ok")

        self._pill_quant_health.set_text("llama-quantize OK" if q.get("found") else "Q8_0 only")
        qctx = self._pill_quant_health.get_style_context()
        for cls in ("gem-iso-pill-blue", "gem-iso-pill-pink", "gem-iso-pill-ok"):
            qctx.remove_class(cls)
        qctx.add_class("gem-iso-pill-ok" if q.get("found") else "gem-iso-pill-blue")

        adv_parts: list[str] = [f"Pool: {env.get('weights_root', '')}"]
        if env.get("advisory"):
            adv_parts.append(str(env["advisory"]))
        if not q.get("found"):
            adv_parts.append(f"Quantizer: {q.get('install_hint', '')}")
        else:
            adv_parts.append(f"Quantizer: {Path(str(q.get('path'))).name} ({q.get('source')})")
        self._lbl_pool_advisory.set_text(" | ".join(adv_parts))

        if self.wizard_stack.get_visible_child_name() == "stage4":
            self._refresh_stage4_summary()

    def _on_storage_pool_selected(self, _cmb: Gtk.ComboBoxText) -> None:
        if self._updating_pool_combo:
            return
        idx = self._cmb_storage_pool.get_active()
        if 0 <= idx < len(self._stage2_pool_paths):
            target = self._stage2_pool_paths[idx]
            try:
                set_lab_partners_weights_root(target)
                self._refresh_storage_env()
                self._emit_status(f"Lab Partners storage pool set to {target}")
            except Exception as exc:
                self._lbl_pool_advisory.set_text(f"Could not switch storage pool: {exc}")

    def _on_browse_storage_pool(self) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Choose Writable Storage Pool for Fused Models & Lab Partners",
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        resp = dlg.run()
        folder = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and folder:
            try:
                set_lab_partners_weights_root(folder)
                self._refresh_storage_env()
                self._emit_status(f"Lab Partners storage pool set to {folder}")
            except Exception as exc:
                self._lbl_pool_advisory.set_text(f"Selected folder not writable: {exc}")

    def _on_use_recommended_pool(self) -> None:
        rec = (self._fusion_env or {}).get("recommended_pool")
        if rec and rec.get("path"):
            try:
                set_lab_partners_weights_root(str(rec["path"]))
                self._refresh_storage_env()
                self._refresh_stage4_summary()
                self._emit_status(f"Switched Lab Partners storage pool to {rec['path']}")
            except Exception as exc:
                self._lbl_stage4_preflight.set_text(f"Failed to switch pool: {exc}")

    # --- Stage 2 Isotope Discovery & Probing ---

    def _clear_box(self, box: Gtk.Container) -> None:
        for ch in list(box.get_children()):
            box.remove(ch)

    def _on_scan_local_isotopes(self) -> None:
        self._lbl_stage2_status.set_text("Scanning local Q8_0 / F16 GGUFs and BF16 mmproj projectors...")

        def work() -> None:
            rows = discover_local_q8_isotopes()
            GLib.idle_add(self._render_local_discovery, rows)

        threading.Thread(target=work, daemon=True).start()

    def _render_local_discovery(self, rows: list[dict[str, Any]]) -> bool:
        self._local_q8_rows = rows
        self._clear_box(self._discovery_box)
        if not rows:
            self._lbl_stage2_status.set_text("No local Q8_0/F16 GGUF files found. Search Hugging Face Q8_0 or pick a file.")
            return False

        bk_idx = max(0, self._cmb_backbone.get_active())
        bk_arch = SUPPORTED_BACKBONES[self._backbone_keys[bk_idx]].get("arch", "")
        shown = [r for r in rows if r["is_mmproj"] or (not bk_arch) or r["architecture"] == bk_arch]
        shown = (shown or rows)[:10]

        self._lbl_stage2_status.set_text(
            f"Found {len(rows)} local GGUF file(s) (showing {len(shown)} for '{bk_arch or 'all'}')."
        )
        for r in shown:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            if r["is_mmproj"]:
                row.pack_start(
                    _action_btn("Use Vision", "Attach this BF16 mmproj projector", lambda p=r["path"]: self._ent_mmproj.set_text(p)),
                    False, False, 0,
                )
            elif r["mergeable"]:
                row.pack_start(
                    _action_btn("+ Add", "Add local isotope to fusion basket", lambda item=r: self._add_local_isotope(item), variant="primary"),
                    False, False, 0,
                )
            tag = "MMPROJ" if r["is_mmproj"] else f"{r['architecture'] or '?'} · {r['tensor_count']}t"
            lbl = Gtk.Label(label=f"{r['name']} ({r['size_gb']:.2f} GB · {tag})", xalign=0)
            lbl.get_style_context().add_class("gem-iso-mono")
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_width_chars(10)
            row.pack_start(lbl, True, True, 0)
            self._discovery_box.pack_start(row, False, False, 0)
        self._discovery_box.show_all()
        return False

    def _on_search_hf_isotopes(self) -> None:
        q = self._ent_hf_iso_query.get_text().strip()
        if not q:
            return
        self._lbl_stage2_status.set_text(f"Searching Hugging Face Hub for '{q}'...")

        def work() -> None:
            try:
                rows = search_hf_q8_isotopes(q, limit=10)
            except Exception as exc:
                GLib.idle_add(self._lbl_stage2_status.set_text, f"HF search failed: {exc}")
                return
            GLib.idle_add(self._render_hf_discovery, rows)

        threading.Thread(target=work, daemon=True).start()

    def _render_hf_discovery(self, rows: list[dict[str, Any]]) -> bool:
        self._hf_search_rows = rows
        self._clear_box(self._discovery_box)
        if not rows:
            self._lbl_stage2_status.set_text("No Q8_0/F16 GGUF repositories matched that query.")
            return False
        self._lbl_stage2_status.set_text(f"Found {len(rows)} HF repo(s) with Q8_0/F16 GGUFs. Run 'Probe' before pulling.")
        for r in rows[:8]:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            status_lbl = Gtk.Label(label="", xalign=1)
            status_lbl.get_style_context().add_class("gem-iso-sub")
            row.pack_start(
                _action_btn("Probe", "Stage 0 HTTP-Range GGUF header check without downloading weights", lambda item=r, sl=status_lbl: self._probe_hf_isotope(item, sl)),
                False, False, 0,
            )
            row.pack_start(
                _action_btn("Pull", "Download Q8_0 GGUF into lab_partners storage and add to basket", lambda item=r, sl=status_lbl: self._pull_hf_isotope(item, sl), variant="primary"),
                False, False, 0,
            )
            lbl = Gtk.Label(label=f"{r['repo_id']} ({r['filename']})", xalign=0)
            lbl.get_style_context().add_class("gem-iso-mono")
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_width_chars(10)
            row.pack_start(lbl, True, True, 0)
            row.pack_end(status_lbl, False, False, 0)
            self._discovery_box.pack_start(row, False, False, 0)
        self._discovery_box.show_all()
        return False

    def _probe_hf_isotope(self, item: Mapping[str, Any], status_lbl: Gtk.Label) -> None:
        status_lbl.set_text("Probing...")

        def work() -> None:
            spec = probe_remote_gguf_header(str(item["repo_id"]), str(item["filename"]))
            if not spec.get("ok"):
                GLib.idle_add(status_lbl.set_text, f"ERR: {spec.get('error', '')[:30]}")
                return
            r_bytes = int(spec.get("remote_total_bytes") or 0)
            if r_bytes > 0:
                self._probed_remote_sizes[f"{item['repo_id']}::{item['filename']}"] = r_bytes
            if self._anchor_header_spec is not None:
                cmp = compare_gguf_header_specs(self._anchor_header_spec, spec)
                msg = f"MATCH ({cmp['shared_tensors']}t)" if cmp["compatible"] else f"REJECT: {cmp['reason'][:28]}"
            else:
                msg = f"OK ({spec['architecture']}, {spec['tensor_count']}t)"
            GLib.idle_add(status_lbl.set_text, msg)

        threading.Thread(target=work, daemon=True).start()

    def _pull_hf_isotope(self, item: Mapping[str, Any], status_lbl: Gtk.Label) -> None:
        status_lbl.set_text("Pulling...")
        pid = slugify_partner_id(self._ent_name.get_text() or "partner")
        dest_dir = get_lab_partners_weights_root() / pid / "isotopes"

        def work() -> None:
            exp_bytes = self._probed_remote_sizes.get(f"{item['repo_id']}::{item['filename']}", 0)
            res = download_hf_gguf_isotope(
                str(item["repo_id"]),
                str(item["filename"]),
                dest_dir,
                expected_bytes=exp_bytes,
                on_progress=lambda p: GLib.idle_add(status_lbl.set_text, f"{int(p.get('fraction', 0) * 100)}%"),
            )
            if not res.get("ok"):
                if res.get("disk_insufficient"):
                    GLib.idle_add(status_lbl.set_text, "LOW DISK")
                    GLib.idle_add(self._lbl_stage2_status.set_text, str(res.get("error") or "Insufficient disk space"))
                else:
                    GLib.idle_add(status_lbl.set_text, f"Fail: {str(res.get('error') or '')[:24]}")
                return
            path = Path(res["path"])
            try:
                summ = inspect_gguf_header_summary(path)
                GLib.idle_add(self._add_local_isotope, {
                    "name": path.name,
                    "path": str(path),
                    "size_gb": round(path.stat().st_size / 1e9, 2),
                    "architecture": summ.get("architecture", ""),
                    "tensor_count": summ.get("tensor_count", 0),
                    "hf_repo": str(item["repo_id"]),
                })
                GLib.idle_add(status_lbl.set_text, "Added")
            except Exception as exc:
                GLib.idle_add(status_lbl.set_text, f"Err: {str(exc)[:24]}")

        threading.Thread(target=work, daemon=True).start()

    def _on_pick_local_gguf(self) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Select Local Q8_0 / F16 / F32 GGUF Isotope",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("GGUF checkpoints (*.gguf)")
        flt.add_pattern("*.gguf")
        dlg.add_filter(flt)
        resp = dlg.run()
        fname = dlg.get_filename()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and fname:
            p = Path(fname)
            try:
                summ = inspect_gguf_header_summary(p)
                self._add_local_isotope({
                    "name": p.name,
                    "path": str(p),
                    "size_gb": round(p.stat().st_size / 1e9, 2),
                    "architecture": summ.get("architecture", ""),
                    "tensor_count": summ.get("tensor_count", 0),
                })
            except Exception as exc:
                self._lbl_stage2_status.set_text(f"Invalid GGUF: {exc}")

    def _add_local_isotope(self, item: Mapping[str, Any]) -> None:
        path = str(item.get("path") or "")
        if not path or any(x["path"] == path for x in self._selected_isotopes):
            return
        key = slugify_partner_id(Path(path).stem).replace("-", "_")[:28]
        self._selected_isotopes.append({
            "key": key,
            "name": str(item.get("name") or Path(path).name),
            "path": path,
            "size_gb": float(item.get("size_gb") or 0.0),
            "architecture": str(item.get("architecture") or ""),
            "tensor_count": int(item.get("tensor_count") or 0),
            "hf_repo": str(item.get("hf_repo") or ""),
        })
        if len(self._selected_isotopes) == 1:
            try:
                self._anchor_header_spec = inspect_gguf_header_summary(path)
            except Exception:
                self._anchor_header_spec = None
        self._render_basket()

    def _remove_isotope(self, path: str) -> None:
        self._selected_isotopes = [x for x in self._selected_isotopes if x["path"] != path]
        if self._selected_isotopes:
            try:
                self._anchor_header_spec = inspect_gguf_header_summary(self._selected_isotopes[0]["path"])
            except Exception:
                self._anchor_header_spec = None
        else:
            self._anchor_header_spec = None
        self._render_basket()

    def _clear_isotopes(self) -> None:
        self._selected_isotopes.clear()
        self._anchor_header_spec = None
        self._render_basket()

    def _render_basket(self) -> None:
        self._clear_box(self._basket_list)
        if not self._selected_isotopes:
            lbl = Gtk.Label(label="Basket is empty. Scan local Q8_0 checkpoints or search Hugging Face above.", xalign=0)
            lbl.get_style_context().add_class("gem-iso-sub")
            self._basket_list.pack_start(lbl, False, False, 0)
            self._basket_list.show_all()
            return
        for idx, iso in enumerate(self._selected_isotopes):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            badge = _pill("ANCHOR", "blue") if idx == 0 else _pill(f"#{idx + 1}", "")
            row.pack_start(badge, False, False, 0)
            lbl = Gtk.Label(
                label=f"{iso['name']} ({iso['size_gb']:.2f} GB · {iso['architecture']} · {iso['tensor_count']}t)",
                xalign=0,
            )
            lbl.get_style_context().add_class("gem-iso-mono")
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_width_chars(10)
            row.pack_start(lbl, True, True, 0)
            row.pack_end(_action_btn("x", "Remove isotope from basket", lambda p=iso["path"]: self._remove_isotope(p)), False, False, 0)
            self._basket_list.pack_start(row, False, False, 0)
        self._basket_list.show_all()
        self._rebuild_manual_weight_sliders()

    def _on_verify_stage1(self) -> None:
        if len(self._selected_isotopes) < 2:
            self._lbl_stage1_verdict.set_text("Need at least 2 isotopes before running Stage 1 verification.")
            return
        self._lbl_stage1_verdict.set_text("Running Layer-1 static supply-chain vet & multi-GGUF tensor parity...")
        paths = [x["path"] for x in self._selected_isotopes]

        def work() -> None:
            try:
                res = vet_and_check_isotopes(paths)
                tc = res["tensor_compatibility"]
                if res["ok"]:
                    msg = (
                        f"STAGE 1 PASS · {tc['n_isotopes']} isotopes · arch={tc['arch']} · "
                        f"{tc['shared_tensors']} shared tensors · 0 critical findings · "
                        f"SHA-384 {res['receipt_sha384'][:16]}..."
                    )
                else:
                    msg = (
                        f"STAGE 1 BLOCKED · criticals={res['total_criticals']} · "
                        f"compatible={tc.get('compatible')}"
                    )
            except Exception as exc:
                msg = f"STAGE 1 ERROR: {exc}"
            GLib.idle_add(self._lbl_stage1_verdict.set_text, msg)

        threading.Thread(target=work, daemon=True).start()

    # --- Stage 3, 4, 5 Handlers ---

    def _on_lock_prereg(self) -> None:
        recipe = self._collect_recipe()
        self._locked_prereg = build_preregistration(recipe)
        sha = self._locked_prereg["preregistration_sha384"]
        self._lbl_prereg_sha.set_text(f"LOCKED SHA-384: {sha[:24]}...")
        self._emit_status(f"Locked CGEM pre-registration ({sha[:16]}...)")

    def _refresh_stage4_summary(self) -> None:
        r = self._collect_recipe()
        cg = r["cgem"]
        rt = r["runtime"]
        env = inspect_fusion_environment()
        self._fusion_env = env
        q_info = dict(env.get("llama_quantize") or {})
        skip_q = self._cmb_quant.get_active() == 1
        will_quant = (not skip_q) and (str(cg["quant_type"]).upper() != "Q8_0") and bool(q_info.get("found"))
        wroot = get_lab_partners_weights_root()
        pdir = wroot / r["partner_id"]
        iso_paths = [x["path"] for x in r["isotopes"] if x.get("path")]
        budget = check_fusion_disk_budget(
            pdir,
            isotope_paths=iso_paths,
            quant_type=str(cg["quant_type"]),
            skip_quantize=(not will_quant),
        )
        if r.get("use_manual_weights") and r.get("manual_weights"):
            mw_str = ", ".join(f"{k}={v * 100:.1f}%" for k, v in r["manual_weights"].items())
            mode = f"Manual Per-Isotope Slider Weights ({mw_str})"
        elif self._chk_skip_tournament.get_active():
            mode = "Fast Offline Equal-Weight Fusion"
        else:
            mode = f"Full 5-Stage Live Optical Tournament ({len(r['audition_tasks'])} aud / {len(r['heldout_tasks'])} held-out)"
        q_str = f"ready ({q_info.get('source')})" if q_info.get("found") else "missing (will keep Q8_0)"
        lines = [
            f"Partner / Model : {r['name']} ({r['role_label']}) · Gen {r['generation']}",
            f"Ollama Tag Base : {r['ollama_base_name']} (:q8, :v{r['generation']}, :latest)",
            f"Weights Storage : {pdir} ({budget['free_gb']:.2f} GB free / need {budget['required_gb']:.2f} GB)",
            f"Quantizer (Q4)  : {q_str}",
            f"Isotopes ({len(r['isotopes'])})    : " + (", ".join(x["name"] for x in r["isotopes"]) or "NONE SELECTED"),
            f"Execution Mode  : {mode}",
            f"CGEM Settings   : formula={r['formula_mode']}, tau={cg['tau']}, U^{cg['temperature_power']}, floor={cg['min_score_floor']}, cap={cg['max_single_share']}, karcher_iters={cg['karcher_iters']}, quant={cg['quant_type']}",
            f"Runtime Params  : temp={rt['temperature']}, top_p={rt['top_p']}, top_k={rt['top_k']}, repeat_penalty={rt['repeat_penalty']}, num_ctx={rt['num_ctx']}",
            f"Pre-Reg Lock    : {(self._locked_prereg or {}).get('preregistration_sha384', 'will auto-seal at Stage 2')[:24]}",
        ]
        self._lbl_stage4_summary.set_text("\n".join(lines))
        self._lbl_stage4_preflight.set_text(str(budget.get("remediation") or ""))
        rec = env.get("recommended_pool")
        show_switch = (not budget["ok"]) and bool(rec and rec.get("path") != str(wroot))
        self._btn_use_rec_pool.set_visible(show_switch)
        if not self._fusion_running:
            self._btn_run_fusion.set_sensitive(bool(budget["ok"]) or len(iso_paths) < 2)

    def _append_fuse_log(self, line: str) -> bool:
        buf = self._txt_fuse_log.get_buffer()
        buf.insert(buf.get_end_iter(), line + "\n")
        return False

    def _on_start_fusion(self) -> None:
        if self._fusion_running:
            return
        recipe = self._collect_recipe()
        if len(recipe["isotopes"]) < 2:
            self._append_fuse_log("[ERROR] Select at least 2 compatible local Q8_0/F16/F32 isotopes in Stage 2 first.")
            return
        self._fusion_running = True
        self._fusion_cancel = threading.Event()
        self._btn_run_fusion.set_sensitive(False)
        self._btn_cancel_fusion.set_sensitive(True)
        self._txt_fuse_log.get_buffer().set_text("")
        self._fuse_progress.set_fraction(0.02)
        self._fuse_progress.set_text("Starting Isotope Fusion...")

        skip_tourn = bool(self._chk_skip_tournament.get_active())
        skip_q = self._cmb_quant.get_active() == 1
        manual_w_list = (
            [float(recipe["manual_weights"][x["key"]]) for x in recipe["isotopes"]]
            if recipe.get("use_manual_weights") and recipe.get("manual_weights")
            else None
        )

        def on_prog(ev: dict[str, Any]) -> None:
            frac = max(0.0, min(1.0, float(ev.get("fraction") or 0.0)))
            msg = str(ev.get("message") or ev.get("stage") or "")
            GLib.idle_add(self._fuse_progress.set_fraction, frac)
            GLib.idle_add(self._fuse_progress.set_text, msg[:64])
            if msg:
                GLib.idle_add(self._append_fuse_log, f"[{ev.get('stage', '')}] {msg}")

        def work() -> None:
            try:
                report = run_isotope_fusion_pipeline(
                    recipe,
                    skip_tournament=skip_tourn,
                    manual_weights=manual_w_list,
                    skip_quantize=skip_q,
                    on_progress=on_prog,
                    cancel_event=self._fusion_cancel,
                )
                GLib.idle_add(self._on_fusion_finished, report, "")
            except Exception as exc:
                GLib.idle_add(self._on_fusion_finished, None, str(exc))

        threading.Thread(target=work, daemon=True).start()

    def _on_cancel_fusion(self) -> None:
        if self._fusion_cancel is not None:
            self._fusion_cancel.set()
            self._append_fuse_log("[CANCEL] Cancellation requested...")

    def _on_fusion_finished(self, report: Optional[dict[str, Any]], err: str) -> bool:
        self._fusion_running = False
        self._btn_run_fusion.set_sensitive(True)
        self._btn_cancel_fusion.set_sensitive(False)
        if err or not report or not report.get("ok"):
            self._fuse_progress.set_text("Stopped / Error")
            self._append_fuse_log(f"[FAILED] {err or report}")
            return False

        self._last_build_report = report
        rec = self.registry.register_from_build_report(report)
        self._fuse_progress.set_fraction(1.0)
        self._fuse_progress.set_text(f"Complete ({report.get('active_tag')})")
        self._append_fuse_log(f"[DONE] Registered {rec['name']} ({rec['ollama_tag']}) SHA-384={rec['receipt_sha384'][:16]}...")
        self.refresh_partners()
        if self.on_models_changed is not None:
            self.on_models_changed()
        self.set_wizard_stage("stage5")
        return False

    def _refresh_stage5_view(self) -> None:
        self._clear_box(self._stage5_actions)
        rep = self._last_build_report
        if not rep:
            return
        mr = rep.get("merge_receipt") or {}
        gate = rep.get("promotion_gate") or {}
        mc = gate.get("mcnemar") or {}
        status = "PROMOTED TO :latest" if rep.get("promoted_to_latest") else f"HELD AT {rep.get('ollama_v')} (reasons: {', '.join(gate.get('hold_reasons') or ['manual review'])})"
        lines = [
            f"Partner         : {rep['name']} (Gen {rep['generation']}, arch={rep['architecture']})",
            f"Status          : {status}",
            f"Active Tag      : {rep['active_tag']}  (Q8 master: {rep['ollama_q8']})",
            f"Merge Geometry  : {mr.get('method')} · {mr.get('merged_tensors')}/{mr.get('total_tensors')} tensors · NaN={mr.get('nan_count')} Inf={mr.get('inf_count')} · RMS ratio={mr.get('mean_rms_ratio')}",
            f"Applied Weights : {rep.get('applied_weights')}",
            f"Held-Out Exam   : Pre={gate.get('pre_mean_score')} -> Post={gate.get('post_mean_score')} (delta={gate.get('delta_score')}) | McNemar b01={mc.get('b01_post_wins')} b10={mc.get('b10_pre_wins')} p={mc.get('mcnemar_exact_p')}",
            f"Gate Checks     : {gate.get('gate_checks')}",
            f"Receipt SHA-384 : {rep.get('receipt_sha384', '')}",
        ]
        self._lbl_stage5_report.set_text("\n".join(lines))

        spec = f"ollama/{rep['active_tag']}"
        self._stage5_actions.pack_start(
            _action_btn("Lab Partners", "View your new partner on the Lab Partners bench", lambda: self._switch_mode("partners"), variant="primary"),
            False, False, 0,
        )
        if self.on_set_target is not None:
            self._stage5_actions.pack_start(
                _action_btn("Target", f"Set {spec} as GEM primary target", lambda s=spec: self.on_set_target(s)),
                False, False, 0,
            )
        if self.on_toggle_peer is not None:
            self._stage5_actions.pack_start(
                _action_btn("Peer", f"Toggle {spec} as cross-family reference peer", lambda s=spec: self.on_toggle_peer(s)),
                False, False, 0,
            )
        if not rep.get("promoted_to_latest"):
            self._stage5_actions.pack_start(
                _action_btn("Approve :latest", "Audited manual sign-off to promote held candidate to :latest", lambda pid=rep["partner_id"]: self._prompt_override_promote(pid), variant="pink"),
                False, False, 0,
            )
        self._stage5_actions.show_all()

    # ------------------------------------------------------------------
    # LAB PARTNERS WORKBENCH LOGIC
    # ------------------------------------------------------------------

    def _switch_mode(self, mode: str) -> None:
        if self.on_switch_models_mode is not None:
            self.on_switch_models_mode(mode)

    def _on_new_partner_clicked(self) -> None:
        self._generation = 1
        self._chk_is_partner.set_active(True)
        self.set_wizard_stage("stage1")
        self._switch_mode("create")

    def _on_import_existing_crew(self) -> None:
        res = import_existing_fused_staff(self.registry)
        self.refresh_partners()
        self._emit_status(
            f"Imported {res['imported_count']} fused staff partner(s) ({res['diversity']['vendor_lineage_count']} vendor lineages)."
        )

    def _on_pair_cross_family_duo(self) -> None:
        preferred = next(iter(self._bench_selected_ids), None)
        pair = self.registry.suggest_cross_family_pair(preferred_target_id=preferred)
        if not pair.get("ok"):
            self._emit_status(str(pair.get("error") or "Cross-family pairing unavailable."))
            return
        t_spec = pair["target_spec"]
        p_spec = pair["peer_spec"]
        if self.on_pair_duo is not None:
            self.on_pair_duo(t_spec, p_spec)
        else:
            if self.on_set_target is not None:
                self.on_set_target(t_spec)
            if self.on_toggle_peer is not None:
                self.on_toggle_peer(p_spec)
        self._emit_status(
            f"Paired Cross-Family Duo (gamma_ID=0): Target={pair['target']['name']} ({pair['target_lineage']}) "
            f"+ Reference Peer={pair['peer']['name']} ({pair['peer_lineage']})."
        )

    def _on_run_cross_family_selfplay(self) -> None:
        from .bandpass_selfplay import run_cross_family_selfplay_round

        preferred = next(iter(self._bench_selected_ids), None)
        pair = self.registry.suggest_cross_family_pair(preferred_target_id=preferred)
        if not pair.get("ok"):
            self._emit_status(str(pair.get("error") or "Need 2 distinct-lineage Lab Partners for gamma_ID=0 self-play."))
            return
        pa = pair["target"]["partner_id"]
        pb = pair["peer"]["partner_id"]
        self._txt_bench_out.get_buffer().set_text(
            f"[SELF-PLAY] Starting gamma_ID=0 round: {pair['target']['name']} ({pair['target_lineage']}) "
            f"<-> {pair['peer']['name']} ({pair['peer_lineage']})...\n"
        )
        self._emit_status(f"Running cross-family self-play ({pa} <-> {pb})...")

        def on_prog(ev: dict[str, Any]) -> None:
            msg = str(ev.get("message") or "")
            if msg:
                GLib.idle_add(self._append_bench_text, f"[{ev.get('stage', '')}] {msg}\n")

        def work() -> None:
            try:
                res = run_cross_family_selfplay_round(
                    pa,
                    pb,
                    registry=self.registry,
                    on_progress=on_prog,
                )
                GLib.idle_add(
                    self._append_bench_text,
                    f"\n[DONE] Harvested {res['harvested_count']}/{res['n_prompts']} verified exemplars "
                    f"(repaired={res['cross_family_repaired_wins']}) -> {res['dataset_jsonl']}\n"
                    f"Receipt SHA-384: {res['receipt_sha384'][:24]}...\n",
                )
                GLib.idle_add(
                    self._emit_status,
                    f"Self-play harvested {res['harvested_count']}/{res['n_prompts']} exemplars -> {Path(res['dataset_jsonl']).name}",
                )
            except Exception as exc:
                GLib.idle_add(self._append_bench_text, f"\n[ERROR] {exc}\n")

        threading.Thread(target=work, daemon=True).start()

    def _on_evolve_partner(self, partner: Mapping[str, Any]) -> None:
        aid = str(partner.get("archetype_id") or "custom_blank")
        if aid in ARCHETYPE_BY_ID:
            self._apply_archetype(aid)
        self._generation = int(partner.get("generation") or 1) + 1
        self._ent_name.set_text(str(partner.get("name") or ""))
        self._ent_role.set_text(str(partner.get("role_label") or ""))
        self._ent_motto.set_text(str(partner.get("desk_motto") or ""))
        base = str(partner.get("ollama_latest") or partner.get("ollama_tag") or "").split(":", 1)[0]
        if base:
            self._ent_ollama_base.set_text(base)
        self.set_wizard_stage("stage2")
        self._switch_mode("create")
        self._emit_status(f"Evolving {partner.get('name')} -> Gen {self._generation}. Add new same-backbone isotopes in Stage 2.")

    def _prompt_override_promote(self, partner_id: str) -> None:
        dlg = Gtk.Dialog(title="Audited Promotion Override (:latest)")
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, "Promote :latest", Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        area.add(Gtk.Label(label="Enter a 1-line audit note explaining why this held candidate is cleared for :latest:", xalign=0))
        ent = Gtk.Entry()
        ent.set_placeholder_text("e.g. Verified lexical false positive on negated 'not sentient' sentence.")
        area.add(ent)
        dlg.show_all()
        resp = dlg.run()
        note = ent.get_text().strip()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK:
            out = self.registry.approve_override_promotion(partner_id, reason=note or "Manual audited sign-off")
            if out.get("ok"):
                self.refresh_partners()
                if self.on_models_changed is not None:
                    self.on_models_changed()
                self._emit_status(f"Promoted {partner_id} to :latest with audited override receipt.")
            else:
                self._emit_status(f"Promotion failed: {out.get('error')}")

    def _show_receipt_popover(self, anchor: Gtk.Widget, partner: Mapping[str, Any]) -> None:
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(10)
        lines = [
            f"{partner.get('name')} · Gen {partner.get('generation', 1)} ({partner.get('architecture')})",
            f"Active Tag : {partner.get('ollama_tag')}  |  Q8: {partner.get('ollama_q8')}",
            f"Merge      : {partner.get('merge_method')} · {partner.get('merged_tensors')} tensors · NaN={partner.get('nan_count', 0)} · RMS={partner.get('mean_rms_ratio', 1.0)}",
            f"Weights    : {json.dumps(partner.get('applied_weights') or {})}",
            f"Runtime    : {json.dumps(partner.get('runtime_params') or {})}",
            f"Hold Notes : {', '.join(partner.get('hold_reasons') or []) or 'None (Promoted)'}",
            f"SHA-384    : {str(partner.get('receipt_sha384') or 'n/a')[:36]}...",
            f"Report     : {partner.get('report_path') or 'n/a'}",
        ]
        hf_pub = partner.get("hf_published") or {}
        if hf_pub.get("repo_url"):
            lines.append(f"HF Hub     : {hf_pub['repo_url']} ({hf_pub.get('published_utc', '')})")
        tv = Gtk.Label(label="\n".join(lines), xalign=0)
        tv.get_style_context().add_class("gem-iso-mono")
        tv.set_selectable(True)
        tv.set_line_wrap(True)
        tv.set_max_width_chars(56)
        box.pack_start(tv, False, False, 0)

        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act_row.pack_start(
            _action_btn(
                "Publish to Hugging Face",
                "Dry-run sanitized model card + .cgem.json preview before uploading to Hugging Face Hub",
                lambda item=dict(partner), p=pop: (p.popdown(), self._open_hf_publish_dialog(item)),
                variant="primary",
            ),
            False, False, 0,
        )
        if not partner.get("promoted_to_latest"):
            act_row.pack_start(
                _action_btn("Approve & Promote :latest", "Audited sign-off to promote held candidate", lambda pid=partner["partner_id"], p=pop: (p.popdown(), self._prompt_override_promote(pid)), variant="pink"),
                False, False, 0,
            )
        box.pack_start(act_row, False, False, 0)
        box.show_all()
        pop.add(box)
        pop.popup()

    def _open_hf_publish_dialog(self, partner: Mapping[str, Any]) -> None:
        pid = str(partner.get("partner_id") or "")
        default_owner = "your-hf-handle"
        try:
            from .gem_huggingface_app import get_hf_link_status
            st = get_hf_link_status()
            uname = str((st.get("hf_profile") or {}).get("username") or "").strip()
            if uname:
                default_owner = uname
        except Exception:
            pass
        prev_repo = str((partner.get("hf_published") or {}).get("repo_id") or "")
        init_repo = prev_repo or f"{default_owner}/{pid}-gem"

        dlg = Gtk.Dialog(title=f"Publish {partner.get('name', pid)} to Hugging Face (Dry-Run Preview)")
        dlg.set_default_size(620, 500)
        dlg.add_buttons(Gtk.STOCK_CLOSE, Gtk.ResponseType.CLOSE)
        area = dlg.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)

        form = Gtk.Grid(column_spacing=8, row_spacing=5)
        ent_repo = Gtk.Entry()
        ent_repo.set_text(init_repo)
        ent_repo.set_hexpand(True)
        ent_lic = Gtk.Entry()
        ent_lic.set_text("apache-2.0")
        chk_priv = Gtk.CheckButton(label="Private repository")
        chk_gguf = Gtk.CheckButton(label="Include local GGUF weights file (multi-GB upload)")
        form.attach(Gtk.Label(label="HF Repo ID:", xalign=0), 0, 0, 1, 1)
        form.attach(ent_repo, 1, 0, 1, 1)
        form.attach(Gtk.Label(label="License:", xalign=0), 0, 1, 1, 1)
        form.attach(ent_lic, 1, 1, 1, 1)
        area.pack_start(form, False, False, 0)

        opt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        opt_row.pack_start(chk_priv, False, False, 0)
        opt_row.pack_start(chk_gguf, False, False, 0)
        area.pack_start(opt_row, False, False, 0)

        lbl_status = Gtk.Label(label="Running dry-run hygiene & manifest check...", xalign=0)
        lbl_status.get_style_context().add_class("gem-iso-mono")
        lbl_status.set_line_wrap(True)
        area.pack_start(lbl_status, False, False, 0)

        tv_card = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        tv_card.get_style_context().add_class("gem-iso-mono")
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(240)
        sc.add(tv_card)
        area.pack_start(sc, True, True, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_upload = Gtk.Button(label="Confirm & Upload to HF")
        btn_upload.get_style_context().add_class("gem-iso-action")
        btn_upload.get_style_context().add_class("gem-iso-action-pink")
        btn_upload.set_sensitive(False)

        def run_preview(*_a: Any) -> None:
            rid = ent_repo.get_text().strip()
            res = publish_partner_to_huggingface(
                pid,
                rid,
                registry=self.registry,
                dry_run=True,
                private=bool(chk_priv.get_active()),
                include_gguf=bool(chk_gguf.get_active()),
                license_id=ent_lic.get_text().strip() or "apache-2.0",
            )
            tv_card.get_buffer().set_text(str(res.get("model_card_markdown") or res.get("error") or ""))
            if not res.get("ok"):
                lbl_status.set_text(f"BLOCKED: {res.get('error')}")
                btn_upload.set_sensitive(False)
                return
            files_desc = ", ".join(f"{f['path_in_repo']} ({f['size_bytes']} B)" for f in res.get("files") or [])
            tok_txt = f"Token READY ({res.get('token_masked')})" if res.get("token_available") else "No HF token (link in HF Hub to upload)"
            lbl_status.set_text(f"DRY-RUN CLEAN | {tok_txt} | Staged: {files_desc}")
            btn_upload.set_sensitive(bool(res.get("token_available")))

        def run_upload(*_a: Any) -> None:
            rid = ent_repo.get_text().strip()
            btn_upload.set_sensitive(False)
            lbl_status.set_text(f"Uploading sanitized card & recipe to https://huggingface.co/{rid} ...")

            def work() -> None:
                res = publish_partner_to_huggingface(
                    pid,
                    rid,
                    registry=self.registry,
                    dry_run=False,
                    private=bool(chk_priv.get_active()),
                    include_gguf=bool(chk_gguf.get_active()),
                    license_id=ent_lic.get_text().strip() or "apache-2.0",
                )
                def finish() -> bool:
                    if res.get("ok"):
                        lbl_status.set_text(f"PUBLISHED: {res.get('repo_url')} (card SHA-384 {str(res.get('card_sha384'))[:14]}...)")
                        self.refresh_partners()
                        self._emit_status(f"Published {partner.get('name', pid)} to {res.get('repo_url')}")
                    else:
                        lbl_status.set_text(f"UPLOAD FAILED: {res.get('error')}")
                        btn_upload.set_sensitive(True)
                    return False
                GLib.idle_add(finish)

            threading.Thread(target=work, daemon=True).start()

        btn_prev = _action_btn("Refresh Dry-Run Preview", "Re-scan PII/em-dash hygiene and regenerate model card preview", run_preview, variant="primary")
        btn_upload.connect("clicked", run_upload)
        btn_row.pack_start(btn_prev, False, False, 0)
        btn_row.pack_end(btn_upload, False, False, 0)
        area.pack_start(btn_row, False, False, 0)

        dlg.show_all()
        run_preview()
        dlg.run()
        dlg.destroy()

    def refresh_partners(self) -> None:
        div = self.registry.compute_bench_diversity()
        self._lbl_diversity.set_text(
            f"{div['total_partners']} Lab Partners · {div['vendor_lineage_count']} vendor lineages "
            f"({'Cross-Family Ready (gamma_ID=0)' if div['cross_family_ready'] else 'Add 2nd backbone'}) · "
            f"{div['promoted_count']} promoted · {div['vision_count']} vision"
        )
        self._clear_box(self._diversity_pills_box)
        for fam, cnt in sorted(div["family_counts"].items()):
            self._diversity_pills_box.pack_start(_pill(f"{fam.upper()}: {cnt}", "blue"), False, False, 0)
        if div["held_count"]:
            self._diversity_pills_box.pack_start(_pill(f"HELD: {div['held_count']}", "pink"), False, False, 0)
        self._diversity_pills_box.show_all()

        q = self._ent_partner_search.get_text().strip().lower()
        fam_sel = (self._cmb_partner_family.get_active_text() or "All Families").lower()
        st_idx = self._cmb_partner_status.get_active()

        partners = self.registry.list_partners()
        filtered: list[dict[str, Any]] = []
        for p in partners:
            if fam_sel != "all families" and str(p.get("vendor_family") or "").lower() != fam_sel:
                continue
            if st_idx == 1 and not p.get("promoted_to_latest"):
                continue
            if st_idx == 2 and p.get("promoted_to_latest"):
                continue
            if q:
                blob = " ".join([
                    str(p.get("name") or ""),
                    str(p.get("role_label") or ""),
                    str(p.get("department") or ""),
                    str(p.get("desk_motto") or ""),
                    str(p.get("vendor_family") or ""),
                    str(p.get("ollama_tag") or ""),
                ]).lower()
                if q not in blob:
                    continue
            filtered.append(p)

        self._clear_box(self._partners_flow)
        if not filtered:
            empty = Gtk.Label(
                label="No Lab Partners match this filter. Click '+ New Partner' or 'Import Crew'.",
                xalign=0,
            )
            empty.get_style_context().add_class("gem-iso-sub")
            self._partners_flow.add(empty)
            self._partners_flow.show_all()
            return

        for p in filtered:
            self._partners_flow.add(self._build_partner_card(p))
        self._partners_flow.show_all()

    def _build_partner_card(self, p: Mapping[str, Any]) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        ctx = card.get_style_context()
        ctx.add_class("gem-iso-card")
        ctx.add_class("gem-iso-card-blue" if p.get("promoted_to_latest") else "gem-iso-card-pink")

        # Row 1: Name + Compact Pills
        r1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        name_lbl = Gtk.Label(label=str(p.get("name") or p.get("partner_id")), xalign=0)
        name_lbl.get_style_context().add_class("gem-iso-title")
        name_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        name_lbl.set_width_chars(8)
        r1.pack_start(name_lbl, True, True, 0)

        fam = str(p.get("vendor_family") or p.get("architecture") or "?").upper()
        r1.pack_end(_pill(fam, "blue"), False, False, 0)
        if p.get("vision_attached"):
            r1.pack_end(_pill("VIS", ""), False, False, 0)
        if p.get("promoted_to_latest"):
            r1.pack_end(_pill("PROMOTED", "ok"), False, False, 0)
        else:
            r1.pack_end(_pill("HELD", "pink"), False, False, 0)
        card.pack_start(r1, False, False, 0)

        # Row 2: Role + Gen + Tag
        r2 = Gtk.Label(
            label=f"{p.get('role_label') or 'Lab Partner'} · Gen {p.get('generation', 1)} · {p.get('ollama_tag')}",
            xalign=0,
        )
        r2.get_style_context().add_class("gem-iso-sub")
        r2.set_ellipsize(Pango.EllipsizeMode.END)
        r2.set_width_chars(10)
        card.pack_start(r2, False, False, 0)

        # Row 3: Desk motto (ellipsized cleanly to 1-2 lines, never widening container)
        motto = str(p.get("desk_motto") or "").strip()
        if motto:
            r3 = Gtk.Label(label=motto, xalign=0)
            r3.get_style_context().add_class("gem-iso-sub")
            r3.set_ellipsize(Pango.EllipsizeMode.END)
            r3.set_width_chars(10)
            card.pack_start(r3, False, False, 0)

        # Row 4: Isotope DNA + Verified Metrics
        score = float(p.get("heldout_mean_score") or 0.0)
        phi4 = float(p.get("mean_phi4") or 0.0)
        metrics_parts = [_format_dna_strip(p.get("applied_weights") or {})]
        if score > 0:
            metrics_parts.append(f"Score {score:.1f}")
        if phi4 > 0:
            metrics_parts.append(f"Phi4 {phi4:.3f}")
        metrics_parts.append(f"{int(p.get('merged_tensors') or 0)}t · 0 NaN")
        r4 = Gtk.Label(label=" · ".join(metrics_parts), xalign=0)
        r4.get_style_context().add_class("gem-iso-mono")
        r4.set_ellipsize(Pango.EllipsizeMode.END)
        r4.set_width_chars(10)
        card.pack_start(r4, False, False, 0)

        # Row 5: Bench Checkbox + Compact Action Buttons (always fits cleanly inside 600px)
        r5 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        pid = str(p["partner_id"])
        spec = f"ollama/{p.get('ollama_tag')}"
        chk = Gtk.CheckButton(label="Bench")
        chk.set_active(pid in self._bench_selected_ids)
        chk.set_tooltip_text("Include in Quick Cross-Family Desk Bench")
        chk.connect("toggled", lambda b, k=pid: self._on_bench_check_toggled(k, b.get_active()))
        r5.pack_start(chk, False, False, 0)

        rec_btn = _action_btn(
            "Receipt",
            "Inspect SHA-384 receipt, weights, and promotion gate",
            lambda: None,
        )
        rec_btn.connect("clicked", lambda b, item=dict(p): self._show_receipt_popover(b, item))
        r5.pack_end(rec_btn, False, False, 0)

        r5.pack_end(
            _action_btn("Evolve", f"Create Gen {int(p.get('generation', 1)) + 1} via Isotope Fusion", lambda item=dict(p): self._on_evolve_partner(item)),
            False, False, 0,
        )
        if self.on_toggle_peer is not None:
            r5.pack_end(
                _action_btn("Peer", f"Toggle {spec} as GEM Reference Peer", lambda s=spec: self.on_toggle_peer(s)),
                False, False, 0,
            )
        if self.on_set_target is not None:
            r5.pack_end(
                _action_btn("Target", f"Set {spec} as GEM primary Target", lambda s=spec: self.on_set_target(s), variant="primary"),
                False, False, 0,
            )
        card.pack_start(r5, False, False, 0)
        return card

    def _on_bench_check_toggled(self, partner_id: str, active: bool) -> None:
        if active:
            self._bench_selected_ids.add(partner_id)
        else:
            self._bench_selected_ids.discard(partner_id)
        sel = [self.registry.get_partner(k) for k in self._bench_selected_ids]
        sel = [p for p in sel if p is not None]
        lineages = {str(p.get("lineage_group") or p.get("vendor_family")) for p in sel}
        if len(sel) >= 2 and len(lineages) >= 2:
            self._lbl_bench_independence.set_text(
                f"CROSS-FAMILY INDEPENDENT (gamma_ID=0): {len(sel)} partners across {len(lineages)} lineages ({', '.join(sorted(lineages))})."
            )
        elif len(sel) >= 2:
            self._lbl_bench_independence.set_text(
                f"SAME-FAMILY WARNING: {len(sel)} selected partners share lineage '{next(iter(lineages))}'. Pick a second vendor family for independent critique."
            )
        else:
            self._lbl_bench_independence.set_text(f"{len(sel)} partner(s) selected for Desk Bench.")

    def _on_ask_selected_partners(self) -> None:
        prompt = self._ent_bench_prompt.get_text().strip()
        if not prompt:
            return
        ids = sorted(self._bench_selected_ids)[:4]
        if not ids:
            self._txt_bench_out.get_buffer().set_text("Check 'Bench' on 1 to 4 Lab Partners first.")
            return
        self._btn_bench_ask.set_sensitive(False)
        self._txt_bench_out.get_buffer().set_text(f"Querying {len(ids)} Lab Partner(s) sequentially (zero-swap)...\n")

        def on_one(entry: dict[str, Any]) -> None:
            opt = entry.get("optics") or {}
            hdr = (
                f"\n=== {entry['name']} [{entry['vendor_family']} · {entry['ollama_tag']}] "
                f"Phi4={opt.get('mean_phi4', 0):.3f} A_tau={opt.get('mean_a_tau', 0):.2f} ({entry['elapsed_s']}s) ===\n"
            )
            GLib.idle_add(self._append_bench_text, hdr + entry["response"].strip() + "\n")

        def work() -> None:
            try:
                res = ask_lab_partners_bench(ids, prompt, registry=self.registry, on_partner_done=on_one)
                tag = "CROSS-FAMILY INDEPENDENT (gamma_ID=0)" if res["cross_family_independent"] else "SINGLE-LINEAGE RUN"
                GLib.idle_add(self._append_bench_text, f"\n[{tag}] SHA-384={res['receipt_sha384'][:16]}...\n")
            except Exception as exc:
                GLib.idle_add(self._append_bench_text, f"\n[ERROR] {exc}\n")
            finally:
                GLib.idle_add(self._btn_bench_ask.set_sensitive, True)

        threading.Thread(target=work, daemon=True).start()

    def _append_bench_text(self, chunk: str) -> bool:
        buf = self._txt_bench_out.get_buffer()
        buf.insert(buf.get_end_iter(), chunk)
        return False
