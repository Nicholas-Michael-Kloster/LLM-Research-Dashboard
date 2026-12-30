"""Cross-platform Qt6 (PySide6 / PyQt6) parity views for GEM Models & Security Tools.

Brings full macOS, Windows, and Linux Qt6 desktop parity for:
  1. `QtCreateModelsWidget`:
       - Isotope Fusion (CGEM) 5-stage wizard with Weights Storage Pool &
         portable `llama-quantize` discovery, Stage 0 HTTP-Range probe, Stage 1
         supply-chain vet + parity, Stage 3 CGEM knobs, interactive normalized
         per-isotope weight sliders, custom audition/held-out task editor,
         portable `.cgem.json` export/import, Stage 4 fail-closed disk guard &
         streaming Karcher SLERP, and Stage 5 paired McNemar graduation gate.
       - Mixed-Precision `Q4_0 + F16` LoRA Studio with live Counterexample F14
         retention proof, JSONL validator, and standalone F16 adapter export.
  2. `QtLabPartnersWidget`:
       - Persistent Lab Partners roster, `gamma_ID = 0` cross-family diversity
         banner, 1-click Cross-Family Duo pairing, existing crew import,
         partner evolution (Gen N -> Gen N+1), SHA-384 receipt & sanitized
         1-click Hugging Face dry-run publish dialog, and sequential Desk Bench.
  3. `QtSecurityToolsWidget`:
       - Layer-1 GGUF static supply-chain vet (`vet`), live Counterexample F14
         proof (`f14-proof`), storage pool / quantizer health (`fuse env`), and
         native GEM MCP Server config generator (`mcp print-config`, 11 tools).

Frontier AI Lab terminology strictly enforced (`GEM`, `Reference Peer`,
`Cross-Family Independence`, `gamma_ID = 0`). Functional framing only
(`advisory_only=True`, `sentience_claimed=False`). Zero U+2014 em dashes.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import threading
from typing import Any, Callable, Mapping, Optional

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    _QT_SIGNAL = QtCore.Signal
except ImportError:
    from PyQt6 import QtCore, QtGui, QtWidgets  # type: ignore[no-redef]
    _QT_SIGNAL = QtCore.pyqtSignal  # type: ignore[attr-defined]

from .f16_lora_studio import (
    export_starter_jsonl,
    inspect_lora_environment,
    run_f16_lora_pipeline,
    run_synthetic_f14_proof,
    validate_lora_jsonl,
)
from .gem_mcp_server import GEM_MCP_TOOLS, build_mcp_client_config
from .isotope_fusion_studio import (
    ARCHETYPE_BY_ID,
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
from .supply_chain_vet import scan_gguf_supply_chain


def _format_dna_strip(weights: Mapping[str, Any]) -> str:
    items = [(str(k), float(v)) for k, v in (weights or {}).items()]
    active = [(k, w) for k, w in items if w > 1e-6]
    pruned = sum(1 for _k, w in items if w <= 1e-6)
    active.sort(key=lambda x: x[1], reverse=True)
    if not active:
        return "n/a"
    parts = [f"{int(round(w * 100))}%" for _k, w in active]
    suffix = f" (-{pruned})" if pruned else ""
    return f"[{'|'.join(parts)}]{suffix}"


class _QtTaskEditorDialog(QtWidgets.QDialog):
    """Modal editor for adding or editing an Audition or Disjoint Held-Out task."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        *,
        split: str = "audition",
        existing: Optional[Mapping[str, Any]] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Task" if existing else "Add Custom Task")
        self.resize(520, 380)
        ex = dict(existing or {})

        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.cmb_split = QtWidgets.QComboBox()
        self.cmb_split.addItem("Audition (derives CGEM isotope weights)", "audition")
        self.cmb_split.addItem("Disjoint Held-Out (Stage 5 McNemar gate)", "heldout")
        self.cmb_split.setCurrentIndex(0 if split == "audition" else 1)

        self.ent_title = QtWidgets.QLineEdit(str(ex.get("title") or ""))
        self.ent_title.setPlaceholderText("e.g. Small-N McNemar Denominator Audit")
        self.ent_kw = QtWidgets.QLineEdit(extract_task_keywords(ex) if ex else "")
        self.ent_kw.setPlaceholderText("Comma-separated required keywords, e.g. denominator, p=1.0")
        self.spn_min = QtWidgets.QSpinBox()
        self.spn_min.setRange(5, 500)
        self.spn_min.setValue(int(ex.get("min_words", 15)))
        self.spn_max = QtWidgets.QSpinBox()
        self.spn_max.setRange(20, 1200)
        self.spn_max.setValue(int(ex.get("max_words", 220)))
        self.chk_ast = QtWidgets.QCheckButton("Run Python AST verifier") if hasattr(QtWidgets, "QCheckButton") else QtWidgets.QCheckBox("Run Python AST metrics verifier")
        self.chk_ast.setChecked(bool(ex.get("check_python_ast", False)))

        form.addRow("Split:", self.cmb_split)
        form.addRow("Title:", self.ent_title)
        form.addRow("Required Keywords:", self.ent_kw)
        form.addRow("Min Words:", self.spn_min)
        form.addRow("Max Words:", self.spn_max)
        lay.addLayout(form)
        lay.addWidget(self.chk_ast)
        lay.addWidget(QtWidgets.QLabel("Prompt:"))
        self.txt_prompt = QtWidgets.QPlainTextEdit(str(ex.get("prompt") or ""))
        lay.addWidget(self.txt_prompt, 1)

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Cancel | QtWidgets.QDialogButtonBox.StandardButton.Ok
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        self._existing = ex

    def result_task(self) -> tuple[str, dict[str, Any]]:
        split = str(self.cmb_split.currentData() or "audition")
        payload: dict[str, Any] = {
            "id": str(self._existing.get("id") or ""),
            "title": self.ent_title.text().strip(),
            "prompt": self.txt_prompt.toPlainText().strip(),
            "min_words": int(self.spn_min.value()),
            "max_words": int(self.spn_max.value()),
            "check_python_ast": bool(self.chk_ast.isChecked()),
        }
        kw = self.ent_kw.text().strip()
        if kw:
            payload["required_keywords"] = kw
        elif self._existing.get("required_groups"):
            payload["required_groups"] = self._existing["required_groups"]
        return split, normalize_task_entry(payload, default_prefix="aud" if split == "audition" else "ho")


class _QtHfPublishDialog(QtWidgets.QDialog):
    """Sanitized dry-run preview & 1-click Hugging Face Hub publisher for a Lab Partner."""

    _upload_done = _QT_SIGNAL(object)

    def __init__(
        self,
        partner: Mapping[str, Any],
        registry: LabPartnerRegistry,
        parent: QtWidgets.QWidget | None = None,
        *,
        on_published: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._partner = dict(partner)
        self._registry = registry
        self._on_published = on_published
        self._upload_done.connect(self._on_upload_done)

        pid = str(self._partner.get("partner_id") or "")
        self.setWindowTitle(f"Publish {self._partner.get('name', pid)} to Hugging Face (Dry-Run)")
        self.resize(640, 520)

        default_owner = "your-hf-handle"
        try:
            from .gem_huggingface_app import get_hf_link_status
            st = get_hf_link_status()
            uname = str((st.get("hf_profile") or {}).get("username") or "").strip()
            if uname:
                default_owner = uname
        except Exception:
            pass
        prev_repo = str((self._partner.get("hf_published") or {}).get("repo_id") or "")

        lay = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.ent_repo = QtWidgets.QLineEdit(prev_repo or f"{default_owner}/{pid}-gem")
        self.ent_lic = QtWidgets.QLineEdit("apache-2.0")
        form.addRow("HF Repo ID:", self.ent_repo)
        form.addRow("License:", self.ent_lic)
        lay.addLayout(form)

        opts = QtWidgets.QHBoxLayout()
        self.chk_priv = QtWidgets.QCheckBox("Private repository")
        self.chk_gguf = QtWidgets.QCheckBox("Include local GGUF weights")
        opts.addWidget(self.chk_priv)
        opts.addWidget(self.chk_gguf)
        opts.addStretch(1)
        lay.addLayout(opts)

        self.lbl_status = QtWidgets.QLabel("Running dry-run hygiene check...")
        self.lbl_status.setWordWrap(True)
        lay.addWidget(self.lbl_status)

        self.txt_preview = QtWidgets.QPlainTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.txt_preview, 1)

        row = QtWidgets.QHBoxLayout()
        self.btn_preview = QtWidgets.QPushButton("Refresh Dry-Run Preview")
        self.btn_preview.clicked.connect(self.refresh_preview)
        self.btn_upload = QtWidgets.QPushButton("Confirm && Upload to HF")
        self.btn_upload.setEnabled(False)
        self.btn_upload.clicked.connect(self._start_upload)
        b_close = QtWidgets.QPushButton("Close")
        b_close.clicked.connect(self.accept)
        row.addWidget(self.btn_preview)
        row.addStretch(1)
        row.addWidget(self.btn_upload)
        row.addWidget(b_close)
        lay.addLayout(row)

        self.refresh_preview()

    def refresh_preview(self) -> dict[str, Any]:
        pid = str(self._partner.get("partner_id") or "")
        res = publish_partner_to_huggingface(
            pid,
            self.ent_repo.text().strip(),
            registry=self._registry,
            dry_run=True,
            private=bool(self.chk_priv.isChecked()),
            include_gguf=bool(self.chk_gguf.isChecked()),
            license_id=self.ent_lic.text().strip() or "apache-2.0",
        )
        self.txt_preview.setPlainText(str(res.get("model_card_markdown") or res.get("error") or ""))
        if not res.get("ok"):
            self.lbl_status.setText(f"BLOCKED: {res.get('error')}")
            self.btn_upload.setEnabled(False)
        else:
            files_desc = ", ".join(f"{f['path_in_repo']} ({f['size_bytes']} B)" for f in (res.get("files") or []))
            tok_txt = f"Token READY ({res.get('token_masked')})" if res.get("token_available") else "No HF token set"
            self.lbl_status.setText(f"DRY-RUN CLEAN | {tok_txt} | Staged: {files_desc}")
            self.btn_upload.setEnabled(bool(res.get("token_available")))
        return res

    def _start_upload(self) -> None:
        pid = str(self._partner.get("partner_id") or "")
        rid = self.ent_repo.text().strip()
        priv = bool(self.chk_priv.isChecked())
        inc_g = bool(self.chk_gguf.isChecked())
        lic = self.ent_lic.text().strip() or "apache-2.0"
        self.btn_upload.setEnabled(False)
        self.lbl_status.setText(f"Uploading to https://huggingface.co/{rid} ...")

        def _work() -> None:
            res = publish_partner_to_huggingface(
                pid,
                rid,
                registry=self._registry,
                dry_run=False,
                private=priv,
                include_gguf=inc_g,
                license_id=lic,
            )
            self._upload_done.emit(res)

        threading.Thread(target=_work, daemon=True).start()

    def _on_upload_done(self, res: dict[str, Any]) -> None:
        if res.get("ok"):
            self.lbl_status.setText(f"PUBLISHED: {res.get('repo_url')} (SHA-384 {str(res.get('card_sha384'))[:14]}...)")
            if self._on_published is not None:
                self._on_published(res)
        else:
            self.lbl_status.setText(f"UPLOAD FAILED: {res.get('error')}")
            self.btn_upload.setEnabled(True)


class QtCreateModelsWidget(QtWidgets.QWidget):
    """Cross-platform Qt6 Create Models workbench: Isotope Fusion (CGEM) + Mixed-F16 LoRA Studio."""

    _fusion_progress_sig = _QT_SIGNAL(object)
    _fusion_done_sig = _QT_SIGNAL(object, str)
    _lora_progress_sig = _QT_SIGNAL(object)
    _lora_done_sig = _QT_SIGNAL(object, str)
    _async_msg_sig = _QT_SIGNAL(str, str)

    def __init__(
        self,
        *,
        registry: Optional[LabPartnerRegistry] = None,
        on_models_changed: Optional[Callable[[], None]] = None,
        on_set_target: Optional[Callable[[str], None]] = None,
        on_toggle_peer: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_switch_to_partners: Optional[Callable[[], None]] = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.registry = registry or LabPartnerRegistry()
        self.on_models_changed = on_models_changed
        self.on_set_target = on_set_target
        self.on_toggle_peer = on_toggle_peer
        self.on_status = on_status
        self.on_switch_to_partners = on_switch_to_partners

        self._selected_archetype_id = "skeptical_reviewer"
        self._generation = 1
        self._selected_isotopes: list[dict[str, Any]] = []
        self._anchor_header_spec: Optional[dict[str, Any]] = None
        self._locked_prereg: Optional[dict[str, Any]] = None
        self._last_build_report: Optional[dict[str, Any]] = None
        self._custom_audition_tasks: list[dict[str, Any]] = []
        self._custom_heldout_tasks: list[dict[str, Any]] = []
        self._manual_weights_raw: dict[str, float] = {}
        self._manual_sliders: dict[str, tuple[QtWidgets.QSlider, QtWidgets.QLabel]] = {}
        self._updating_sliders = False
        self._stage2_pool_paths: list[str] = []
        self._updating_pool = False
        self._fusion_env: dict[str, Any] = {}
        self._fusion_running = False
        self._fusion_cancel: Optional[threading.Event] = None
        self._lora_running = False
        self._lora_cancel: Optional[threading.Event] = None

        self._fusion_progress_sig.connect(self._handle_fusion_progress)
        self._fusion_done_sig.connect(self._handle_fusion_done)
        self._lora_progress_sig.connect(self._handle_lora_progress)
        self._lora_done_sig.connect(self._handle_lora_done)
        self._async_msg_sig.connect(self._handle_async_msg)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(2, 2, 2, 2)
        root.setSpacing(6)

        self.engine_tabs = QtWidgets.QTabWidget()
        self.engine_tabs.addTab(self._build_fusion_wizard(), "Isotope Fusion (CGEM)")
        self.engine_tabs.addTab(self._build_lora_studio(), "LoRA Fine-Tune (Mixed-F16)")
        root.addWidget(self.engine_tabs, 1)

        self.apply_archetype("skeptical_reviewer")
        self.refresh_storage_env()
        self.refresh_lora_env()

    def _emit_status(self, msg: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(msg)
            except Exception:
                pass

    # --- Engine 1: Isotope Fusion (CGEM) 5-Stage Wizard ---

    def _build_fusion_wizard(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        hdr = QtWidgets.QLabel("Isotope Fusion (CGEM) · Streaming Q8_0 Karcher SLERP (< 250 MB RAM) + SHA-384 Gates")
        hdr.setWordWrap(True)
        lay.addWidget(hdr)

        step_bar = QtWidgets.QHBoxLayout()
        self._step_btns: list[QtWidgets.QPushButton] = []
        for idx, label in enumerate(("1 Recipe", "2 Isotopes", "3 Knobs", "4 Fuse", "5 Gate")):
            b = QtWidgets.QPushButton(label)
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, i=idx: self.set_wizard_stage(i))
            self._step_btns.append(b)
            step_bar.addWidget(b)
        lay.addLayout(step_bar)

        self.wizard_stack = QtWidgets.QStackedWidget()
        self.wizard_stack.addWidget(self._wrap_scroll(self._build_stage1()))
        self.wizard_stack.addWidget(self._wrap_scroll(self._build_stage2()))
        self.wizard_stack.addWidget(self._wrap_scroll(self._build_stage3()))
        self.wizard_stack.addWidget(self._wrap_scroll(self._build_stage4()))
        self.wizard_stack.addWidget(self._wrap_scroll(self._build_stage5()))
        lay.addWidget(self.wizard_stack, 1)

        nav = QtWidgets.QHBoxLayout()
        self.btn_prev = QtWidgets.QPushButton("<- Prev")
        self.btn_prev.clicked.connect(lambda: self.set_wizard_stage(max(0, self.wizard_stack.currentIndex() - 1)))
        self.lbl_stage_hint = QtWidgets.QLabel("Stage 1 of 5")
        self.btn_next = QtWidgets.QPushButton("Next ->")
        self.btn_next.clicked.connect(lambda: self.set_wizard_stage(min(4, self.wizard_stack.currentIndex() + 1)))
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.lbl_stage_hint, 1)
        nav.addWidget(self.btn_next)
        lay.addLayout(nav)

        self.set_wizard_stage(0)
        return w

    def _wrap_scroll(self, child: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
        sc = QtWidgets.QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        sc.setWidget(child)
        return sc

    def set_wizard_stage(self, idx: int) -> None:
        idx = max(0, min(4, int(idx)))
        self.wizard_stack.setCurrentIndex(idx)
        for i, b in enumerate(self._step_btns):
            b.setChecked(i == idx)
        self.btn_prev.setEnabled(idx > 0)
        self.btn_next.setEnabled(idx < 4)
        descs = (
            "Stage 1 of 5 · Pick a Lab Partner preset or define your model recipe.",
            "Stage 2 of 5 · Select >= 2 same-backbone Q8_0 isotopes & verify Stage 0/1 parity.",
            "Stage 3 of 5 · Tune CGEM knobs, manual sliders, tasks, or export .cgem.json.",
            "Stage 4 of 5 · Check disk pre-flight and stream Q8_0 Karcher SLERP (< 250 MB RAM).",
            "Stage 5 of 5 · Inspect paired McNemar graduation exam and SHA-384 receipt.",
        )
        self.lbl_stage_hint.setText(descs[idx])
        if idx == 2:
            self._rebuild_manual_sliders()
            self._render_task_list()
        elif idx == 3:
            self._refresh_stage4_summary()
        elif idx == 4:
            self._refresh_stage5_view()

    def _build_stage1(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        self.chk_is_partner = QtWidgets.QCheckBox("Register on Lab Partners Bench (functional cross-family profile)")
        self.chk_is_partner.setChecked(True)
        lay.addWidget(self.chk_is_partner)

        form = QtWidgets.QFormLayout()
        self.cmb_archetype = QtWidgets.QComboBox()
        for a in LAB_PARTNER_ARCHETYPES:
            self.cmb_archetype.addItem(f"{a['name']} - {a['role_label']}", a["id"])
        self.cmb_archetype.currentIndexChanged.connect(
            lambda _i: self.apply_archetype(str(self.cmb_archetype.currentData() or "skeptical_reviewer"))
        )

        self.ent_name = QtWidgets.QLineEdit()
        self.ent_role = QtWidgets.QLineEdit()
        self.ent_motto = QtWidgets.QLineEdit()
        self.ent_ollama = QtWidgets.QLineEdit()
        self.cmb_backbone = QtWidgets.QComboBox()
        for bk, meta in SUPPORTED_BACKBONES.items():
            self.cmb_backbone.addItem(meta["label"], bk)
        self.ent_mmproj = QtWidgets.QLineEdit()
        self.ent_mmproj.setPlaceholderText("Optional BF16 mmproj .gguf path for native vision")

        form.addRow("Preset:", self.cmb_archetype)
        form.addRow("Partner Name:", self.ent_name)
        form.addRow("Role / Focus:", self.ent_role)
        form.addRow("Desk Motto:", self.ent_motto)
        form.addRow("Ollama Prefix:", self.ent_ollama)
        form.addRow("Backbone:", self.cmb_backbone)
        form.addRow("Vision mmproj:", self.ent_mmproj)
        lay.addLayout(form)

        rt_row = QtWidgets.QHBoxLayout()
        self.spn_temp = QtWidgets.QDoubleSpinBox()
        self.spn_temp.setRange(0.0, 1.5)
        self.spn_temp.setSingleStep(0.05)
        self.spn_top_p = QtWidgets.QDoubleSpinBox()
        self.spn_top_p.setRange(0.1, 1.0)
        self.spn_top_p.setSingleStep(0.05)
        self.spn_top_k = QtWidgets.QSpinBox()
        self.spn_top_k.setRange(1, 200)
        self.spn_repeat = QtWidgets.QDoubleSpinBox()
        self.spn_repeat.setRange(1.0, 1.5)
        self.spn_repeat.setSingleStep(0.01)
        self.spn_ctx = QtWidgets.QSpinBox()
        self.spn_ctx.setRange(1024, 16384)
        self.spn_ctx.setSingleStep(512)
        for lbl, sp in (("Temp", self.spn_temp), ("Top-P", self.spn_top_p), ("Top-K", self.spn_top_k), ("Rep", self.spn_repeat), ("Ctx", self.spn_ctx)):
            col = QtWidgets.QVBoxLayout()
            col.addWidget(QtWidgets.QLabel(lbl))
            col.addWidget(sp)
            rt_row.addLayout(col)
        lay.addLayout(rt_row)

        lay.addWidget(QtWidgets.QLabel("System Craft Prompt:"))
        self.txt_sys_prompt = QtWidgets.QPlainTextEdit()
        self.txt_sys_prompt.setMaximumHeight(95)
        lay.addWidget(self.txt_sys_prompt)
        lay.addStretch(1)
        return w

    def _build_stage2(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        # Storage Pool & Quantizer box
        pool_grp = QtWidgets.QGroupBox("Weights Storage Pool && Quantizer")
        pg_lay = QtWidgets.QVBoxLayout(pool_grp)
        prow = QtWidgets.QHBoxLayout()
        self.cmb_pool = QtWidgets.QComboBox()
        self.cmb_pool.currentIndexChanged.connect(self._on_pool_selected)
        b_browse_pool = QtWidgets.QPushButton("Browse...")
        b_browse_pool.clicked.connect(self._on_browse_pool)
        b_ref_pool = QtWidgets.QPushButton("Refresh")
        b_ref_pool.clicked.connect(self.refresh_storage_env)
        prow.addWidget(self.cmb_pool, 1)
        prow.addWidget(b_browse_pool)
        prow.addWidget(b_ref_pool)
        pg_lay.addLayout(prow)
        self.lbl_pool_info = QtWidgets.QLabel("Checking storage pool and llama-quantize...")
        self.lbl_pool_info.setWordWrap(True)
        pg_lay.addWidget(self.lbl_pool_info)
        lay.addWidget(pool_grp)

        # Discovery controls
        src_row = QtWidgets.QHBoxLayout()
        self.ent_hf_query = QtWidgets.QLineEdit("Llama-3.2-3B Q8_0 GGUF")
        b_hf = QtWidgets.QPushButton("Search HF")
        b_hf.clicked.connect(self._on_search_hf)
        b_scan = QtWidgets.QPushButton("Scan Local Q8_0")
        b_scan.clicked.connect(self._on_scan_local)
        b_pick = QtWidgets.QPushButton("+ Pick GGUF")
        b_pick.clicked.connect(self._on_pick_local_gguf)
        src_row.addWidget(self.ent_hf_query, 1)
        src_row.addWidget(b_hf)
        src_row.addWidget(b_scan)
        src_row.addWidget(b_pick)
        lay.addLayout(src_row)

        self.lbl_stage2_msg = QtWidgets.QLabel("Select >= 2 same-backbone Q8_0/F16/F32 GGUF isotopes.")
        self.lbl_stage2_msg.setWordWrap(True)
        lay.addWidget(self.lbl_stage2_msg)

        self.tbl_basket = QtWidgets.QTableWidget(0, 4)
        self.tbl_basket.setHorizontalHeaderLabels(["Role", "Filename", "Arch / Tensors", "Size GB"])
        self.tbl_basket.horizontalHeader().setStretchLastSection(True)
        self.tbl_basket.setMinimumHeight(120)
        lay.addWidget(self.tbl_basket)

        b_row = QtWidgets.QHBoxLayout()
        b_vet = QtWidgets.QPushButton("Verify Stage 1 Vet + Parity")
        b_vet.clicked.connect(self._on_verify_stage1)
        b_rem = QtWidgets.QPushButton("Remove Selected")
        b_rem.clicked.connect(self._on_remove_selected_isotope)
        b_clr = QtWidgets.QPushButton("Clear")
        b_clr.clicked.connect(self._clear_isotopes)
        b_row.addWidget(b_vet)
        b_row.addWidget(b_rem)
        b_row.addWidget(b_clr)
        b_row.addStretch(1)
        lay.addLayout(b_row)

        self.lbl_stage1_verdict = QtWidgets.QLabel("Add >= 2 isotopes to run Stage 1 static vet & tensor parity.")
        self.lbl_stage1_verdict.setWordWrap(True)
        lay.addWidget(self.lbl_stage1_verdict)
        lay.addStretch(1)
        return w

    def _build_stage3(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)

        form = QtWidgets.QFormLayout()
        self.cmb_formula = QtWidgets.QComboBox()
        self.cmb_formula.addItem("standard (Score + Phi_4 + Pass Rate)", "standard")
        self.cmb_formula.addItem("creative (Score + Phi_4 + Swellmark R100)", "creative")
        self.spn_tau = QtWidgets.QDoubleSpinBox()
        self.spn_tau.setRange(0.02, 0.40)
        self.spn_tau.setSingleStep(0.01)
        self.spn_tpow = QtWidgets.QDoubleSpinBox()
        self.spn_tpow.setRange(0.5, 6.0)
        self.spn_tpow.setSingleStep(0.25)
        self.spn_floor = QtWidgets.QDoubleSpinBox()
        self.spn_floor.setRange(0.0, 95.0)
        self.spn_floor.setSingleStep(2.5)
        self.spn_cap = QtWidgets.QDoubleSpinBox()
        self.spn_cap.setRange(0.25, 1.0)
        self.spn_cap.setSingleStep(0.05)
        self.spn_karcher = QtWidgets.QSpinBox()
        self.spn_karcher.setRange(1, 8)
        self.cmb_quant = QtWidgets.QComboBox()
        self.cmb_quant.addItem("Q4_K_M", "Q4_K_M")
        self.cmb_quant.addItem("Q8_0 (skip re-quantize)", "Q8_0")

        form.addRow("Utility Formula:", self.cmb_formula)
        form.addRow("Optics tau:", self.spn_tau)
        form.addRow("Exponent (U^p):", self.spn_tpow)
        form.addRow("Prune Floor:", self.spn_floor)
        form.addRow("Max Single Share:", self.spn_cap)
        form.addRow("Karcher Iters:", self.spn_karcher)
        form.addRow("Runtime Quant:", self.cmb_quant)
        lay.addLayout(form)

        self.chk_skip_tourn = QtWidgets.QCheckBox("Fast Offline Fusion (equal weights, skip live tournament)")
        lay.addWidget(self.chk_skip_tourn)

        rec_row = QtWidgets.QHBoxLayout()
        b_lock = QtWidgets.QPushButton("Lock Pre-Registration")
        b_lock.clicked.connect(self._on_lock_prereg)
        b_exp = QtWidgets.QPushButton("Export .cgem.json")
        b_exp.clicked.connect(self._on_export_recipe)
        b_imp = QtWidgets.QPushButton("Import .cgem.json")
        b_imp.clicked.connect(self._on_import_recipe)
        rec_row.addWidget(b_lock)
        rec_row.addWidget(b_exp)
        rec_row.addWidget(b_imp)
        lay.addLayout(rec_row)

        self.lbl_prereg = QtWidgets.QLabel("Not yet locked")
        self.lbl_prereg.setWordWrap(True)
        lay.addWidget(self.lbl_prereg)

        # Manual normalized per-isotope sliders
        sl_grp = QtWidgets.QGroupBox("Manual Per-Isotope Weight Sliders")
        sl_lay = QtWidgets.QVBoxLayout(sl_grp)
        sh = QtWidgets.QHBoxLayout()
        self.chk_manual_w = QtWidgets.QCheckBox("Use Manual Normalized Weights")
        self.chk_manual_w.toggled.connect(self._on_manual_toggled)
        self.lbl_manual_sum = QtWidgets.QLabel("AUTO CGEM")
        self.btn_eq_w = QtWidgets.QPushButton("Equalize")
        self.btn_eq_w.setEnabled(False)
        self.btn_eq_w.clicked.connect(self._on_equalize_weights)
        sh.addWidget(self.chk_manual_w, 1)
        sh.addWidget(self.lbl_manual_sum)
        sh.addWidget(self.btn_eq_w)
        sl_lay.addLayout(sh)
        self._sliders_container = QtWidgets.QVBoxLayout()
        sl_lay.addLayout(self._sliders_container)
        lay.addWidget(sl_grp)

        # Audition & Held-Out Task Editor
        t_grp = QtWidgets.QGroupBox("Audition && Disjoint Held-Out Task Editor")
        t_lay = QtWidgets.QVBoxLayout(t_grp)
        th = QtWidgets.QHBoxLayout()
        self.lbl_task_counts = QtWidgets.QLabel("Audition: 0 | Held-Out: 0")
        b_add_t = QtWidgets.QPushButton("+ Add Task")
        b_add_t.clicked.connect(self._on_add_task)
        b_del_t = QtWidgets.QPushButton("Remove")
        b_del_t.clicked.connect(self._on_remove_task)
        b_rst_t = QtWidgets.QPushButton("Reset")
        b_rst_t.clicked.connect(self._on_reset_tasks)
        th.addWidget(self.lbl_task_counts, 1)
        th.addWidget(b_add_t)
        th.addWidget(b_del_t)
        th.addWidget(b_rst_t)
        t_lay.addLayout(th)
        self.lst_tasks = QtWidgets.QListWidget()
        self.lst_tasks.setMaximumHeight(120)
        t_lay.addWidget(self.lst_tasks)
        lay.addWidget(t_grp)
        lay.addStretch(1)
        return w

    def _build_stage4(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self.lbl_stage4_summary = QtWidgets.QLabel("")
        self.lbl_stage4_summary.setWordWrap(True)
        self.lbl_stage4_summary.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.lbl_stage4_summary)

        pf_row = QtWidgets.QHBoxLayout()
        self.lbl_stage4_preflight = QtWidgets.QLabel("")
        self.lbl_stage4_preflight.setWordWrap(True)
        self.btn_use_rec_pool = QtWidgets.QPushButton("Use Recommended Pool")
        self.btn_use_rec_pool.setVisible(False)
        self.btn_use_rec_pool.clicked.connect(self._on_use_recommended_pool)
        pf_row.addWidget(self.lbl_stage4_preflight, 1)
        pf_row.addWidget(self.btn_use_rec_pool)
        lay.addLayout(pf_row)

        act = QtWidgets.QHBoxLayout()
        self.btn_run_fusion = QtWidgets.QPushButton("Start Isotope Fusion")
        self.btn_run_fusion.clicked.connect(self._on_start_fusion)
        self.btn_cancel_fusion = QtWidgets.QPushButton("Cancel")
        self.btn_cancel_fusion.setEnabled(False)
        self.btn_cancel_fusion.clicked.connect(self._on_cancel_fusion)
        act.addWidget(self.btn_run_fusion)
        act.addWidget(self.btn_cancel_fusion)
        act.addStretch(1)
        lay.addLayout(act)

        self.pb_fusion = QtWidgets.QProgressBar()
        self.pb_fusion.setRange(0, 100)
        lay.addWidget(self.pb_fusion)

        self.txt_fusion_log = QtWidgets.QPlainTextEdit()
        self.txt_fusion_log.setReadOnly(True)
        self.txt_fusion_log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.txt_fusion_log, 1)
        return w

    def _build_stage5(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self.lbl_stage5 = QtWidgets.QLabel("Run Stage 4 Isotope Fusion to view the paired McNemar graduation report and SHA-384 receipt.")
        self.lbl_stage5.setWordWrap(True)
        self.lbl_stage5.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.lbl_stage5)

        row = QtWidgets.QHBoxLayout()
        b_lp = QtWidgets.QPushButton("Open Lab Partners")
        b_lp.clicked.connect(lambda: self.on_switch_to_partners() if self.on_switch_to_partners else None)
        self.btn_s5_target = QtWidgets.QPushButton("Set Target")
        self.btn_s5_target.setEnabled(False)
        self.btn_s5_target.clicked.connect(self._on_stage5_set_target)
        self.btn_s5_peer = QtWidgets.QPushButton("Toggle Reference Peer")
        self.btn_s5_peer.setEnabled(False)
        self.btn_s5_peer.clicked.connect(self._on_stage5_toggle_peer)
        row.addWidget(b_lp)
        row.addWidget(self.btn_s5_target)
        row.addWidget(self.btn_s5_peer)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return w

    # --- Engine 2: Mixed-F16 LoRA Studio ---

    def _build_lora_studio(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 4, 4)

        self.lbl_lora_env = QtWidgets.QLabel("Checking Mixed-F16 LoRA environment...")
        self.lbl_lora_env.setWordWrap(True)
        lay.addWidget(self.lbl_lora_env)

        form = QtWidgets.QFormLayout()
        self.cmb_lora_mode = QtWidgets.QComboBox()
        self.cmb_lora_mode.addItem("Patch existing LoRA .npz -> Mixed-F16 GGUF (pure NumPy)", "patch")
        self.cmb_lora_mode.addItem("Train LoRA from JSONL -> Mixed-F16 GGUF (PyTorch)", "train")
        self.ent_lora_name = QtWidgets.QLineEdit("Mixed-F16 Specialist")
        self.ent_lora_tag = QtWidgets.QLineEdit("gem-lora-specialist")

        base_row = QtWidgets.QHBoxLayout()
        self.ent_lora_base = QtWidgets.QLineEdit()
        b_lb = QtWidgets.QPushButton("Browse")
        b_lb.clicked.connect(lambda: self._pick_into(self.ent_lora_base, "GGUF (*.gguf)"))
        base_row.addWidget(self.ent_lora_base, 1)
        base_row.addWidget(b_lb)

        npz_row = QtWidgets.QHBoxLayout()
        self.ent_lora_npz = QtWidgets.QLineEdit()
        b_ln = QtWidgets.QPushButton("Browse")
        b_ln.clicked.connect(lambda: self._pick_into(self.ent_lora_npz, "LoRA NPZ (*.npz)"))
        npz_row.addWidget(self.ent_lora_npz, 1)
        npz_row.addWidget(b_ln)

        ds_row = QtWidgets.QHBoxLayout()
        self.ent_lora_jsonl = QtWidgets.QLineEdit()
        b_ld = QtWidgets.QPushButton("Browse")
        b_ld.clicked.connect(lambda: self._pick_into(self.ent_lora_jsonl, "JSONL (*.jsonl)"))
        b_st = QtWidgets.QPushButton("Starter")
        b_st.clicked.connect(self._on_lora_starter)
        b_val = QtWidgets.QPushButton("Validate")
        b_val.clicked.connect(self._on_lora_validate)
        ds_row.addWidget(self.ent_lora_jsonl, 1)
        ds_row.addWidget(b_ld)
        ds_row.addWidget(b_st)
        ds_row.addWidget(b_val)

        form.addRow("Mode:", self.cmb_lora_mode)
        form.addRow("Name:", self.ent_lora_name)
        form.addRow("Ollama Prefix:", self.ent_lora_tag)
        form.addRow("Base GGUF:", base_row)
        form.addRow("Adapter .npz:", npz_row)
        form.addRow("Dataset JSONL:", ds_row)
        lay.addLayout(form)

        act = QtWidgets.QHBoxLayout()
        b_f14 = QtWidgets.QPushButton("Run F14 Retention Proof")
        b_f14.clicked.connect(self.run_f14_proof)
        self.btn_run_lora = QtWidgets.QPushButton("Build Mixed-F16 Model")
        self.btn_run_lora.clicked.connect(self._on_start_lora)
        act.addWidget(b_f14)
        act.addWidget(self.btn_run_lora)
        act.addStretch(1)
        lay.addLayout(act)

        self.pb_lora = QtWidgets.QProgressBar()
        self.pb_lora.setRange(0, 100)
        lay.addWidget(self.pb_lora)

        self.txt_lora_log = QtWidgets.QPlainTextEdit()
        self.txt_lora_log.setReadOnly(True)
        self.txt_lora_log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        lay.addWidget(self.txt_lora_log, 1)
        return w

    # --- State & Action Handlers ---

    def _pick_into(self, target: QtWidgets.QLineEdit, flt: str) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select File", "", f"{flt};;All Files (*)")
        if path:
            target.setText(path)

    def apply_archetype(self, archetype_id: str) -> None:
        arch = ARCHETYPE_BY_ID.get(archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        self._selected_archetype_id = arch["id"]
        self.ent_name.setText(arch["name"])
        self.ent_role.setText(arch["role_label"])
        self.ent_motto.setText(arch["desk_motto"])
        self.ent_ollama.setText(f"gem-partner-{slugify_partner_id(arch['name'])}")
        bk_idx = self.cmb_backbone.findData(arch.get("recommended_backbone", "llama32_3b"))
        if bk_idx >= 0:
            self.cmb_backbone.setCurrentIndex(bk_idx)
        rt = arch["runtime"]
        self.spn_temp.setValue(float(rt.get("temperature", 0.40)))
        self.spn_top_p.setValue(float(rt.get("top_p", 0.90)))
        self.spn_top_k.setValue(int(rt.get("top_k", 40)))
        self.spn_repeat.setValue(float(rt.get("repeat_penalty", 1.07)))
        self.spn_ctx.setValue(int(rt.get("num_ctx", 2048)))
        self.txt_sys_prompt.setPlainText(arch["system_prompt"])

        cg = arch["cgem"]
        self.cmb_formula.setCurrentIndex(1 if arch.get("formula_mode") == "creative" else 0)
        self.spn_tau.setValue(float(cg.get("tau", 0.12)))
        self.spn_tpow.setValue(float(cg.get("temperature_power", 2.5)))
        self.spn_floor.setValue(float(cg.get("min_score_floor", 65.0)))
        self.spn_cap.setValue(float(cg.get("max_single_share", 0.55)))
        self.spn_karcher.setValue(int(cg.get("karcher_iters", 3)))

        self._custom_audition_tasks = copy.deepcopy(list(arch.get("audition_tasks") or []))
        self._custom_heldout_tasks = copy.deepcopy(list(arch.get("heldout_tasks") or []))
        self._render_task_list()
        self._rebuild_manual_sliders()
        self._locked_prereg = None
        self.lbl_prereg.setText("Not yet locked")

    def refresh_storage_env(self) -> dict[str, Any]:
        env = inspect_fusion_environment()
        self._fusion_env = env
        pools = list(env.get("storage_pools") or [])
        q = dict(env.get("llama_quantize") or {})

        self._updating_pool = True
        try:
            self.cmb_pool.clear()
            self._stage2_pool_paths = []
            active_idx = 0
            for idx, pool in enumerate(pools):
                tag = "LOW" if pool["low_disk"] else ("REC" if pool["recommended"] else "OK")
                self.cmb_pool.addItem(f"{pool['label']} ({pool['free_gb']:.2f} GB free · {tag})")
                self._stage2_pool_paths.append(str(pool["path"]))
                if pool.get("is_active"):
                    active_idx = idx
            if self._stage2_pool_paths:
                self.cmb_pool.setCurrentIndex(active_idx)
        finally:
            self._updating_pool = False

        q_txt = f"llama-quantize READY ({q.get('source')})" if q.get("found") else "llama-quantize missing (Q8_0 only)"
        adv = f" | {env['advisory']}" if env.get("advisory") else ""
        self.lbl_pool_info.setText(f"Active: {env['weights_root']} ({env['active_free_gb']:.2f} GB free) | {q_txt}{adv}")
        return env

    def _on_pool_selected(self, idx: int) -> None:
        if self._updating_pool or idx < 0 or idx >= len(self._stage2_pool_paths):
            return
        try:
            set_lab_partners_weights_root(self._stage2_pool_paths[idx])
            self.refresh_storage_env()
        except Exception as exc:
            self.lbl_pool_info.setText(f"Pool switch error: {exc}")

    def _on_browse_pool(self) -> None:
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Choose Writable Lab Partners Storage Pool")
        if folder:
            try:
                set_lab_partners_weights_root(folder)
                self.refresh_storage_env()
            except Exception as exc:
                self.lbl_pool_info.setText(f"Folder not writable: {exc}")

    def _on_use_recommended_pool(self) -> None:
        rec = (self._fusion_env or {}).get("recommended_pool")
        if rec and rec.get("path"):
            set_lab_partners_weights_root(str(rec["path"]))
            self.refresh_storage_env()
            self._refresh_stage4_summary()

    def add_local_isotope(self, item: Mapping[str, Any]) -> None:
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
        self._rebuild_manual_sliders()

    def _render_basket(self) -> None:
        self.tbl_basket.setRowCount(len(self._selected_isotopes))
        for r, iso in enumerate(self._selected_isotopes):
            vals = (
                "ANCHOR" if r == 0 else f"#{r + 1}",
                iso["name"],
                f"{iso['architecture']} ({iso['tensor_count']}t)",
                f"{iso['size_gb']:.2f}",
            )
            for c, val in enumerate(vals):
                self.tbl_basket.setItem(r, c, QtWidgets.QTableWidgetItem(val))

    def _on_pick_local_gguf(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select Local Q8_0 / F16 / F32 GGUF", "", "GGUF (*.gguf)")
        if not path:
            return
        p = Path(path)
        try:
            summ = inspect_gguf_header_summary(p)
            self.add_local_isotope({
                "name": p.name,
                "path": str(p),
                "size_gb": round(p.stat().st_size / 1e9, 2),
                "architecture": summ.get("architecture", ""),
                "tensor_count": summ.get("tensor_count", 0),
            })
        except Exception as exc:
            self.lbl_stage2_msg.setText(f"Invalid GGUF: {exc}")

    def _on_scan_local(self) -> None:
        rows = discover_local_q8_isotopes()
        mergeable = [r for r in rows if not r["is_mmproj"] and r.get("mergeable")]
        for r in mergeable[:5]:
            self.add_local_isotope(r)
        self.lbl_stage2_msg.setText(f"Scanned local storage: {len(rows)} GGUF(s) found, {len(self._selected_isotopes)} in basket.")

    def _on_search_hf(self) -> None:
        q = self.ent_hf_query.text().strip()
        if not q:
            return
        self.lbl_stage2_msg.setText(f"Searching Hugging Face Hub for '{q}'...")

        def _work() -> None:
            try:
                rows = search_hf_q8_isotopes(q, limit=6)
                if not rows:
                    self._async_msg_sig.emit("stage2", "No Q8_0/F16 GGUF repos matched.")
                    return
                first = rows[0]
                spec = probe_remote_gguf_header(first["repo_id"], first["filename"])
                if spec.get("ok"):
                    msg = f"Found {len(rows)} repo(s). Top probe OK: {first['repo_id']} ({spec['architecture']}, {spec['tensor_count']}t)"
                else:
                    msg = f"Found {len(rows)} repo(s). Top probe: {spec.get('error')}"
                self._async_msg_sig.emit("stage2", msg)
            except Exception as exc:
                self._async_msg_sig.emit("stage2", f"HF search failed: {exc}")

        threading.Thread(target=_work, daemon=True).start()

    def _on_remove_selected_isotope(self) -> None:
        r = self.tbl_basket.currentRow()
        if 0 <= r < len(self._selected_isotopes):
            self._selected_isotopes.pop(r)
            self._render_basket()
            self._rebuild_manual_sliders()

    def _clear_isotopes(self) -> None:
        self._selected_isotopes.clear()
        self._anchor_header_spec = None
        self._render_basket()
        self._rebuild_manual_sliders()

    def _on_verify_stage1(self) -> None:
        if len(self._selected_isotopes) < 2:
            self.lbl_stage1_verdict.setText("Select at least 2 isotopes first.")
            return
        paths = [x["path"] for x in self._selected_isotopes]
        try:
            res = vet_and_check_isotopes(paths)
            tc = res["tensor_compatibility"]
            if res["ok"]:
                self.lbl_stage1_verdict.setText(
                    f"STAGE 1 PASS · {tc['n_isotopes']} isotopes · arch={tc['arch']} · "
                    f"{tc['shared_tensors']} shared tensors · 0 criticals · SHA-384 {res['receipt_sha384'][:16]}..."
                )
            else:
                self.lbl_stage1_verdict.setText(
                    f"STAGE 1 BLOCKED · criticals={res['total_criticals']} · compatible={tc.get('compatible')}"
                )
        except Exception as exc:
            self.lbl_stage1_verdict.setText(f"STAGE 1 ERROR: {exc}")

    # --- Stage 3 Sliders, Tasks, & .cgem.json ---

    def _get_normalized_manual_weights(self) -> dict[str, float]:
        keys = [x["key"] for x in self._selected_isotopes]
        if not keys:
            return {}
        raw = {k: max(0.0, float(self._manual_weights_raw.get(k, 100.0 / len(keys)))) for k in keys}
        if sum(raw.values()) <= 0.0:
            raw = {k: 1.0 for k in keys}
        return normalize_manual_weights(raw, keys=keys)["weights"]

    def _clear_layout(self, layout: QtWidgets.QLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _rebuild_manual_sliders(self) -> None:
        self._clear_layout(self._sliders_container)
        self._manual_sliders.clear()
        keys = [x["key"] for x in self._selected_isotopes]
        active = bool(self.chk_manual_w.isChecked())
        self.btn_eq_w.setEnabled(active and len(keys) >= 2)
        if len(keys) < 2:
            self._sliders_container.addWidget(QtWidgets.QLabel("Select >= 2 isotopes in Stage 2 to enable sliders."))
            self.lbl_manual_sum.setText("AUTO CGEM" if not active else "NEED 2+")
            return

        default_val = 100.0 / len(keys)
        self._manual_weights_raw = {k: float(self._manual_weights_raw.get(k, default_val)) for k in keys}
        norm = self._get_normalized_manual_weights()

        self._updating_sliders = True
        try:
            for iso in self._selected_isotopes:
                k = iso["key"]
                row = QtWidgets.QHBoxLayout()
                lbl = QtWidgets.QLabel(iso["name"][:22])
                sl = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
                sl.setRange(0, 100)
                sl.setValue(int(round(self._manual_weights_raw[k])))
                sl.setEnabled(active)
                pct = QtWidgets.QLabel(f"{norm[k] * 100.0:5.1f}%")
                sl.valueChanged.connect(lambda val, key=k: self._on_slider_moved(key, val))
                row.addWidget(lbl)
                row.addWidget(sl, 1)
                row.addWidget(pct)
                self._sliders_container.addLayout(row)
                self._manual_sliders[k] = (sl, pct)
        finally:
            self._updating_sliders = False
        self._refresh_slider_readouts()

    def _refresh_slider_readouts(self) -> None:
        if not self._selected_isotopes:
            self.lbl_manual_sum.setText("AUTO CGEM")
            return
        norm = self._get_normalized_manual_weights()
        for k, (_sl, pct) in self._manual_sliders.items():
            pct.setText(f"{norm.get(k, 0.0) * 100.0:5.1f}%")
        self.lbl_manual_sum.setText(f"SUM {sum(norm.values()) * 100.0:.1f}%" if self.chk_manual_w.isChecked() else "AUTO CGEM")

    def _on_manual_toggled(self, on: bool) -> None:
        self.btn_eq_w.setEnabled(on and len(self._selected_isotopes) >= 2)
        for _k, (sl, _pct) in self._manual_sliders.items():
            sl.setEnabled(on)
        self._refresh_slider_readouts()

    def _on_slider_moved(self, key: str, val: int) -> None:
        if self._updating_sliders:
            return
        self._manual_weights_raw[key] = float(max(0, val))
        self._refresh_slider_readouts()

    def _on_equalize_weights(self) -> None:
        keys = [x["key"] for x in self._selected_isotopes]
        if not keys:
            return
        eq = int(round(100.0 / len(keys)))
        self._updating_sliders = True
        try:
            for k in keys:
                self._manual_weights_raw[k] = float(eq)
                if k in self._manual_sliders:
                    self._manual_sliders[k][0].setValue(eq)
        finally:
            self._updating_sliders = False
        self._refresh_slider_readouts()

    def _render_task_list(self) -> None:
        self.lst_tasks.clear()
        self.lbl_task_counts.setText(
            f"Audition: {len(self._custom_audition_tasks)} | Disjoint Held-Out: {len(self._custom_heldout_tasks)}"
        )
        for idx, t in enumerate(self._custom_audition_tasks):
            it = QtWidgets.QListWidgetItem(f"[AUD] {t.get('title', t.get('id'))}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, ("audition", idx))
            self.lst_tasks.addItem(it)
        for idx, t in enumerate(self._custom_heldout_tasks):
            it = QtWidgets.QListWidgetItem(f"[HO]  {t.get('title', t.get('id'))}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, ("heldout", idx))
            self.lst_tasks.addItem(it)

    def _on_add_task(self) -> None:
        dlg = _QtTaskEditorDialog(self, split="audition")
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            try:
                split, task = dlg.result_task()
                if split == "audition":
                    self._custom_audition_tasks.append(task)
                else:
                    self._custom_heldout_tasks.append(task)
                self._render_task_list()
            except Exception as exc:
                self.lbl_prereg.setText(f"Task error: {exc}")

    def _on_remove_task(self) -> None:
        it = self.lst_tasks.currentItem()
        if it is None:
            return
        split, idx = it.data(QtCore.Qt.ItemDataRole.UserRole)
        target = self._custom_audition_tasks if split == "audition" else self._custom_heldout_tasks
        if 0 <= idx < len(target):
            target.pop(idx)
            self._render_task_list()

    def _on_reset_tasks(self) -> None:
        arch = ARCHETYPE_BY_ID.get(self._selected_archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        self._custom_audition_tasks = copy.deepcopy(list(arch.get("audition_tasks") or []))
        self._custom_heldout_tasks = copy.deepcopy(list(arch.get("heldout_tasks") or []))
        self._render_task_list()

    def collect_recipe(self) -> dict[str, Any]:
        arch = ARCHETYPE_BY_ID.get(self._selected_archetype_id) or LAB_PARTNER_ARCHETYPES[0]
        name = self.ent_name.text().strip() or arch["name"]
        use_mw = bool(self.chk_manual_w.isChecked()) and len(self._selected_isotopes) >= 2
        return {
            "partner_id": slugify_partner_id(name),
            "name": name,
            "role_label": self.ent_role.text().strip() or arch["role_label"],
            "desk_motto": self.ent_motto.text().strip() or arch["desk_motto"],
            "is_lab_partner": bool(self.chk_is_partner.isChecked()),
            "archetype_id": self._selected_archetype_id,
            "backbone_id": str(self.cmb_backbone.currentData() or "custom"),
            "generation": self._generation,
            "ollama_base_name": self.ent_ollama.text().strip() or f"gem-partner-{slugify_partner_id(name)}",
            "formula_mode": str(self.cmb_formula.currentData() or "standard"),
            "system_prompt": self.txt_sys_prompt.toPlainText().strip(),
            "mmproj_path": self.ent_mmproj.text().strip(),
            "isotopes": list(self._selected_isotopes),
            "use_manual_weights": use_mw,
            "manual_weights": self._get_normalized_manual_weights() if use_mw else {},
            "cgem": {
                "tau": round(float(self.spn_tau.value()), 2),
                "temperature_power": round(float(self.spn_tpow.value()), 2),
                "min_score_floor": round(float(self.spn_floor.value()), 1),
                "max_single_share": round(float(self.spn_cap.value()), 2),
                "karcher_iters": int(self.spn_karcher.value()),
                "dot_threshold": 0.9995,
                "stream_row_chunk": 2048,
                "quant_type": str(self.cmb_quant.currentData() or "Q4_K_M"),
            },
            "runtime": {
                "temperature": round(float(self.spn_temp.value()), 2),
                "top_p": round(float(self.spn_top_p.value()), 2),
                "top_k": int(self.spn_top_k.value()),
                "repeat_penalty": round(float(self.spn_repeat.value()), 2),
                "num_ctx": int(self.spn_ctx.value()),
            },
            "audition_tasks": copy.deepcopy(self._custom_audition_tasks),
            "heldout_tasks": copy.deepcopy(self._custom_heldout_tasks),
        }

    def apply_loaded_recipe(self, recipe: Mapping[str, Any]) -> None:
        self._generation = max(1, int(recipe.get("generation") or 1))
        self.ent_name.setText(str(recipe.get("name") or ""))
        self.ent_role.setText(str(recipe.get("role_label") or ""))
        self.ent_motto.setText(str(recipe.get("desk_motto") or ""))
        if recipe.get("ollama_base_name"):
            self.ent_ollama.setText(str(recipe["ollama_base_name"]))
        if recipe.get("system_prompt") is not None:
            self.txt_sys_prompt.setPlainText(str(recipe["system_prompt"]))
        cg = dict(recipe.get("cgem") or {})
        if cg:
            self.spn_tau.setValue(float(cg.get("tau", 0.12)))
            self.spn_tpow.setValue(float(cg.get("temperature_power", 2.5)))
            self.spn_floor.setValue(float(cg.get("min_score_floor", 65.0)))
            self.spn_cap.setValue(float(cg.get("max_single_share", 0.55)))
            self.spn_karcher.setValue(int(cg.get("karcher_iters", 3)))
        if recipe.get("audition_tasks") is not None:
            self._custom_audition_tasks = copy.deepcopy(list(recipe["audition_tasks"]))
        if recipe.get("heldout_tasks") is not None:
            self._custom_heldout_tasks = copy.deepcopy(list(recipe["heldout_tasks"]))
        self.chk_manual_w.setChecked(bool(recipe.get("use_manual_weights", False)))
        raw_mw = recipe.get("manual_weights")
        if isinstance(raw_mw, Mapping) and raw_mw:
            self._manual_weights_raw = {str(k): round(float(v) * 100.0, 1) for k, v in raw_mw.items()}
        self._render_task_list()
        self._rebuild_manual_sliders()

    def _on_lock_prereg(self) -> None:
        self._locked_prereg = build_preregistration(self.collect_recipe())
        self.lbl_prereg.setText(f"LOCKED SHA-384: {self._locked_prereg['preregistration_sha384'][:28]}...")

    def _on_export_recipe(self) -> None:
        rec = self.collect_recipe()
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export .cgem.json", f"{rec['partner_id']}.cgem.json", "CGEM Recipe (*.cgem.json)")
        if path:
            out = export_cgem_recipe(rec, path)
            self.lbl_prereg.setText(f"Exported .cgem.json (SHA-384 {out['recipe_sha384'][:16]}...)")

    def _on_import_recipe(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Import .cgem.json", "", "CGEM Recipe (*.cgem.json *.json)")
        if path:
            loaded = load_cgem_recipe(path)
            self.apply_loaded_recipe(loaded["recipe"])
            self.lbl_prereg.setText(f"Imported '{loaded['recipe']['name']}' (SHA-384 valid={loaded['sha384_valid']})")

    # --- Stage 4 & 5 Execution ---

    def _refresh_stage4_summary(self) -> None:
        r = self.collect_recipe()
        env = self.refresh_storage_env()
        wroot = get_lab_partners_weights_root()
        pdir = wroot / r["partner_id"]
        iso_paths = [x["path"] for x in r["isotopes"] if x.get("path")]
        budget = check_fusion_disk_budget(pdir, isotope_paths=iso_paths, quant_type=str(r["cgem"]["quant_type"]))
        lines = [
            f"Partner   : {r['name']} (Gen {r['generation']}) -> {r['ollama_base_name']}",
            f"Storage   : {pdir} ({budget['free_gb']:.2f} GB free / need {budget['required_gb']:.2f} GB)",
            f"Isotopes  : {len(iso_paths)} selected",
            f"Weights   : {r['manual_weights'] if r['use_manual_weights'] else 'CGEM Tournament'}",
            f"Tasks     : {len(r['audition_tasks'])} audition / {len(r['heldout_tasks'])} disjoint held-out",
        ]
        self.lbl_stage4_summary.setText("\n".join(lines))
        self.lbl_stage4_preflight.setText(str(budget.get("remediation") or ""))
        rec = env.get("recommended_pool")
        self.btn_use_rec_pool.setVisible((not budget["ok"]) and bool(rec and rec.get("path") != str(wroot)))

    def _on_start_fusion(self) -> None:
        if self._fusion_running:
            return
        recipe = self.collect_recipe()
        if len(recipe["isotopes"]) < 2:
            self.txt_fusion_log.appendPlainText("[ERROR] Select >= 2 local isotopes in Stage 2 first.")
            return
        self._fusion_running = True
        self._fusion_cancel = threading.Event()
        self.btn_run_fusion.setEnabled(False)
        self.btn_cancel_fusion.setEnabled(True)
        self.txt_fusion_log.clear()
        self.pb_fusion.setValue(2)

        skip_t = bool(self.chk_skip_tourn.isChecked())
        skip_q = str(recipe["cgem"]["quant_type"]).upper() == "Q8_0"

        def _work() -> None:
            try:
                rep = run_isotope_fusion_pipeline(
                    recipe,
                    skip_tournament=skip_t,
                    skip_quantize=skip_q,
                    on_progress=lambda ev: self._fusion_progress_sig.emit(ev),
                    cancel_event=self._fusion_cancel,
                )
                self._fusion_done_sig.emit(rep, "")
            except Exception as exc:
                self._fusion_done_sig.emit(None, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _on_cancel_fusion(self) -> None:
        if self._fusion_cancel is not None:
            self._fusion_cancel.set()

    def _handle_fusion_progress(self, ev: dict[str, Any]) -> None:
        frac = max(0.0, min(1.0, float(ev.get("fraction") or 0.0)))
        self.pb_fusion.setValue(int(frac * 100))
        msg = str(ev.get("message") or "")
        if msg:
            self.txt_fusion_log.appendPlainText(f"[{ev.get('stage', '')}] {msg}")

    def _handle_fusion_done(self, rep: Optional[dict[str, Any]], err: str) -> None:
        self._fusion_running = False
        self.btn_run_fusion.setEnabled(True)
        self.btn_cancel_fusion.setEnabled(False)
        if err or not rep or not rep.get("ok"):
            self.txt_fusion_log.appendPlainText(f"[FAILED] {err or rep}")
            return
        self._last_build_report = rep
        self.registry.register_from_build_report(rep)
        self.pb_fusion.setValue(100)
        self.txt_fusion_log.appendPlainText(f"[DONE] {rep['active_tag']} SHA-384={rep['receipt_sha384'][:16]}...")
        if self.on_models_changed is not None:
            self.on_models_changed()
        self.set_wizard_stage(4)

    def _refresh_stage5_view(self) -> None:
        rep = self._last_build_report
        if not rep:
            return
        mr = rep.get("merge_receipt") or {}
        gate = rep.get("promotion_gate") or {}
        mc = gate.get("mcnemar") or {}
        lines = [
            f"Partner   : {rep['name']} (Gen {rep['generation']}, {rep['architecture']})",
            f"Active    : {rep['active_tag']} | Promoted={rep.get('promoted_to_latest')}",
            f"Geometry  : {mr.get('method')} · {mr.get('merged_tensors')}t · NaN={mr.get('nan_count')} · RMS={mr.get('mean_rms_ratio')}",
            f"McNemar   : b01={mc.get('b01_post_wins', 0)} b10={mc.get('b10_pre_wins', 0)} p={mc.get('mcnemar_exact_p', 1.0)}",
            f"SHA-384   : {rep.get('receipt_sha384', '')}",
        ]
        self.lbl_stage5.setText("\n".join(lines))
        self.btn_s5_target.setEnabled(self.on_set_target is not None)
        self.btn_s5_peer.setEnabled(self.on_toggle_peer is not None)

    def _on_stage5_set_target(self) -> None:
        if self._last_build_report and self.on_set_target:
            self.on_set_target(f"ollama/{self._last_build_report['active_tag']}")

    def _on_stage5_toggle_peer(self) -> None:
        if self._last_build_report and self.on_toggle_peer:
            self.on_toggle_peer(f"ollama/{self._last_build_report['active_tag']}")

    # --- Mixed-F16 LoRA Handlers ---

    def refresh_lora_env(self) -> dict[str, Any]:
        env = inspect_lora_environment()
        tstate = "PyTorch READY" if env["train_mode_ready"] else "Pure-NumPy patch READY"
        self.lbl_lora_env.setText(f"Pool: {env['weights_root']} ({env['free_gb']:.2f} GB free) | {tstate}")
        return env

    def run_f14_proof(self) -> dict[str, Any]:
        res = run_synthetic_f14_proof()
        self.txt_lora_log.setPlainText(
            f"[F14 PROOF] shape={res['shape']} dw_rms={res['dw_rms']:.6f}\n"
            f"  Q4_0 cosine retention      : {res['q4_0_cos_retention']:.4f} (erasure={res['f14_erasure_detected']})\n"
            f"  Mixed-F16 cosine retention : {res['f16_cos_retention']:.6f}\n"
            f"  Receipt SHA-384            : {res['receipt_sha384']}\n"
        )
        return res

    def _on_lora_starter(self) -> None:
        dst = get_lab_partners_weights_root().parent / "starter_calibration_lora.jsonl"
        res = export_starter_jsonl("calibration_engineering", dst)
        self.ent_lora_jsonl.setText(str(dst))
        self.txt_lora_log.appendPlainText(f"[STARTER] Wrote {res['pair_count']} pairs -> {dst}")

    def _on_lora_validate(self) -> None:
        p = self.ent_lora_jsonl.text().strip()
        if not p:
            self.txt_lora_log.appendPlainText("[VALIDATE] Enter a .jsonl path first.")
            return
        res = validate_lora_jsonl(p)
        self.txt_lora_log.appendPlainText(
            f"[VALIDATE] ok={res['ok']} pairs={res.get('pair_count', 0)} em_dashes={res.get('em_dash_rows', 0)}"
        )

    def _on_start_lora(self) -> None:
        if self._lora_running:
            return
        base = self.ent_lora_base.text().strip()
        mode = str(self.cmb_lora_mode.currentData() or "patch")
        npz = self.ent_lora_npz.text().strip() if mode == "patch" else ""
        ds = self.ent_lora_jsonl.text().strip() if mode == "train" else ""
        if not base or (mode == "patch" and not npz):
            self.txt_lora_log.appendPlainText("[ERROR] Select Base GGUF and Adapter .npz first.")
            return
        self._lora_running = True
        self._lora_cancel = threading.Event()
        self.btn_run_lora.setEnabled(False)
        self.pb_lora.setValue(4)

        def _work() -> None:
            try:
                rep = run_f16_lora_pipeline(
                    name=self.ent_lora_name.text().strip() or "Mixed-F16 Specialist",
                    base_gguf=base,
                    npz_path=npz or None,
                    dataset_jsonl=ds or None,
                    ollama_base_name=self.ent_lora_tag.text().strip(),
                    registry_path=self.registry.path,
                    on_progress=lambda ev: self._lora_progress_sig.emit(ev),
                    cancel_event=self._lora_cancel,
                )
                self._lora_done_sig.emit(rep, "")
            except Exception as exc:
                self._lora_done_sig.emit(None, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _handle_lora_progress(self, ev: dict[str, Any]) -> None:
        self.pb_lora.setValue(int(max(0.0, min(1.0, float(ev.get("fraction") or 0.0))) * 100))
        if ev.get("message"):
            self.txt_lora_log.appendPlainText(f"[{ev.get('stage', '')}] {ev['message']}")

    def _handle_lora_done(self, rep: Optional[dict[str, Any]], err: str) -> None:
        self._lora_running = False
        self.btn_run_lora.setEnabled(True)
        if err or not rep or not rep.get("ok"):
            self.txt_lora_log.appendPlainText(f"[ERROR] {err or rep}")
            return
        self.pb_lora.setValue(100)
        self.txt_lora_log.appendPlainText(f"[DONE] {rep['active_tag']} SHA-384={rep['receipt_sha384'][:16]}...")
        if self.on_models_changed is not None:
            self.on_models_changed()

    def _handle_async_msg(self, target: str, msg: str) -> None:
        if target == "stage2":
            self.lbl_stage2_msg.setText(msg)


class QtLabPartnersWidget(QtWidgets.QWidget):
    """Cross-platform Qt6 Lab Partners Workbench with gamma_ID=0 pairing & HF Publish."""

    _bench_done_sig = _QT_SIGNAL(object, str)

    def __init__(
        self,
        *,
        registry: Optional[LabPartnerRegistry] = None,
        auto_import_existing: bool = True,
        on_set_target: Optional[Callable[[str], None]] = None,
        on_toggle_peer: Optional[Callable[[str], None]] = None,
        on_pair_duo: Optional[Callable[[str, str], None]] = None,
        on_new_partner: Optional[Callable[[], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.registry = registry or LabPartnerRegistry()
        self.on_set_target = on_set_target
        self.on_toggle_peer = on_toggle_peer
        self.on_pair_duo = on_pair_duo
        self.on_new_partner = on_new_partner
        self.on_status = on_status
        self._rows: list[dict[str, Any]] = []
        self._bench_done_sig.connect(self._on_bench_done)

        if auto_import_existing and not self.registry.list_partners():
            try:
                import_existing_fused_staff(self.registry)
            except Exception:
                pass

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(6)

        self.lbl_diversity = QtWidgets.QLabel("Loading cross-family bench diversity...")
        self.lbl_diversity.setWordWrap(True)
        lay.addWidget(self.lbl_diversity)

        top_btns = QtWidgets.QHBoxLayout()
        b_new = QtWidgets.QPushButton("+ New Partner")
        b_new.clicked.connect(lambda: self.on_new_partner() if self.on_new_partner else None)
        b_pair = QtWidgets.QPushButton("Pair Cross-Family Duo")
        b_pair.clicked.connect(self.pair_cross_family_duo)
        b_imp = QtWidgets.QPushButton("Import Crew")
        b_imp.clicked.connect(self.import_crew)
        b_ref = QtWidgets.QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh_partners)
        for b in (b_new, b_pair, b_imp, b_ref):
            top_btns.addWidget(b)
        top_btns.addStretch(1)
        lay.addLayout(top_btns)

        flt = QtWidgets.QHBoxLayout()
        self.ent_search = QtWidgets.QLineEdit()
        self.ent_search.setPlaceholderText("Filter Lab Partners...")
        self.ent_search.textChanged.connect(lambda _t: self.refresh_partners())
        self.cmb_family = QtWidgets.QComboBox()
        for f in ("All Families", "qwen", "gemma3", "gemma2", "llama"):
            self.cmb_family.addItem(f)
        self.cmb_family.currentIndexChanged.connect(lambda _i: self.refresh_partners())
        flt.addWidget(self.ent_search, 1)
        flt.addWidget(self.cmb_family)
        lay.addLayout(flt)

        self.tbl_partners = QtWidgets.QTableWidget(0, 6)
        self.tbl_partners.setHorizontalHeaderLabels(["Partner", "Family", "Status", "Score / Phi4", "DNA", "Tag"])
        self.tbl_partners.horizontalHeader().setStretchLastSection(True)
        self.tbl_partners.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        lay.addWidget(self.tbl_partners, 1)

        acts = QtWidgets.QHBoxLayout()
        b_tgt = QtWidgets.QPushButton("Set Target")
        b_tgt.clicked.connect(self._act_set_target)
        b_peer = QtWidgets.QPushButton("Toggle Reference Peer")
        b_peer.clicked.connect(self._act_toggle_peer)
        b_pub = QtWidgets.QPushButton("Receipt && Publish HF...")
        b_pub.clicked.connect(self._act_publish_hf)
        for b in (b_tgt, b_peer, b_pub):
            acts.addWidget(b)
        acts.addStretch(1)
        lay.addLayout(acts)

        # Quick Desk Bench
        bench_grp = QtWidgets.QGroupBox("Quick Cross-Family Desk Bench")
        bl = QtWidgets.QVBoxLayout(bench_grp)
        br = QtWidgets.QHBoxLayout()
        self.ent_bench = QtWidgets.QLineEdit()
        self.ent_bench.setPlaceholderText("Ask selected Lab Partner(s) to critique or verify...")
        self.btn_ask = QtWidgets.QPushButton("Ask Selected")
        self.btn_ask.clicked.connect(self._ask_selected)
        br.addWidget(self.ent_bench, 1)
        br.addWidget(self.btn_ask)
        bl.addLayout(br)
        self.txt_bench = QtWidgets.QPlainTextEdit()
        self.txt_bench.setReadOnly(True)
        self.txt_bench.setMaximumHeight(110)
        self.txt_bench.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        bl.addWidget(self.txt_bench)
        lay.addWidget(bench_grp)

        self.refresh_partners()

    def _emit_status(self, msg: str) -> None:
        if self.on_status is not None:
            try:
                self.on_status(msg)
            except Exception:
                pass

    def refresh_partners(self) -> None:
        div = self.registry.compute_bench_diversity()
        self.lbl_diversity.setText(
            f"{div['total_partners']} Lab Partners · {div['vendor_lineage_count']} vendor lineages "
            f"({'Cross-Family Ready (gamma_ID=0)' if div['cross_family_ready'] else 'Add 2nd backbone'}) · "
            f"{div['promoted_count']} promoted · {div['vision_count']} vision"
        )
        q = self.ent_search.text().strip().lower()
        fam = self.cmb_family.currentText().lower()
        rows: list[dict[str, Any]] = []
        for p in self.registry.list_partners():
            if fam != "all families" and str(p.get("vendor_family") or "").lower() != fam:
                continue
            if q and q not in f"{p.get('name', '')} {p.get('role_label', '')} {p.get('ollama_tag', '')}".lower():
                continue
            rows.append(p)
        self._rows = rows
        self.tbl_partners.setRowCount(len(rows))
        for r, p in enumerate(rows):
            st = "PROMOTED" if p.get("promoted_to_latest") else "HELD"
            sc = f"{float(p.get('heldout_mean_score') or 0.0):.1f} / {float(p.get('mean_phi4') or 0.0):.3f}"
            vals = (
                f"{p.get('name')} (Gen {p.get('generation', 1)})",
                str(p.get("vendor_family") or p.get("architecture") or "?").upper(),
                st,
                sc,
                _format_dna_strip(p.get("applied_weights") or {}),
                str(p.get("ollama_tag") or ""),
            )
            for c, val in enumerate(vals):
                self.tbl_partners.setItem(r, c, QtWidgets.QTableWidgetItem(val))

    def _selected_partner(self) -> Optional[dict[str, Any]]:
        r = self.tbl_partners.currentRow()
        if 0 <= r < len(self._rows):
            return self._rows[r]
        return None

    def _act_set_target(self) -> None:
        p = self._selected_partner()
        if p and self.on_set_target:
            self.on_set_target(f"ollama/{p.get('ollama_tag')}")

    def _act_toggle_peer(self) -> None:
        p = self._selected_partner()
        if p and self.on_toggle_peer:
            self.on_toggle_peer(f"ollama/{p.get('ollama_tag')}")

    def _act_publish_hf(self) -> None:
        p = self._selected_partner()
        if not p:
            return
        dlg = _QtHfPublishDialog(p, self.registry, self, on_published=lambda _r: self.refresh_partners())
        dlg.exec()

    def pair_cross_family_duo(self) -> dict[str, Any]:
        pref = self._selected_partner()
        pair = self.registry.suggest_cross_family_pair(preferred_target_id=(pref["partner_id"] if pref else None))
        if pair.get("ok"):
            if self.on_pair_duo is not None:
                self.on_pair_duo(pair["target_spec"], pair["peer_spec"])
            else:
                if self.on_set_target:
                    self.on_set_target(pair["target_spec"])
                if self.on_toggle_peer:
                    self.on_toggle_peer(pair["peer_spec"])
            self._emit_status(
                f"Paired Cross-Family Duo (gamma_ID=0): {pair['target']['name']} + {pair['peer']['name']}"
            )
        return pair

    def import_crew(self) -> dict[str, Any]:
        res = import_existing_fused_staff(self.registry)
        self.refresh_partners()
        return res

    def _ask_selected(self) -> None:
        prompt = self.ent_bench.text().strip()
        if not prompt:
            return
        sel_rows = sorted({idx.row() for idx in self.tbl_partners.selectedIndexes()})
        ids = [self._rows[r]["partner_id"] for r in sel_rows if 0 <= r < len(self._rows)][:4]
        if not ids:
            self.txt_bench.setPlainText("Select 1 to 4 Lab Partner rows in the table first.")
            return
        self.btn_ask.setEnabled(False)
        self.txt_bench.setPlainText(f"Querying {len(ids)} partner(s) sequentially...")

        def _work() -> None:
            try:
                res = ask_lab_partners_bench(ids, prompt, registry=self.registry)
                self._bench_done_sig.emit(res, "")
            except Exception as exc:
                self._bench_done_sig.emit(None, str(exc))

        threading.Thread(target=_work, daemon=True).start()

    def _on_bench_done(self, res: Optional[dict[str, Any]], err: str) -> None:
        self.btn_ask.setEnabled(True)
        if err or not res:
            self.txt_bench.setPlainText(f"[ERROR] {err}")
            return
        chunks = [f"[gamma_ID=0 Independent={res['cross_family_independent']} · SHA-384 {res['receipt_sha384'][:14]}]"]
        for item in res["results"]:
            opt = item.get("optics") or {}
            chunks.append(f"\n=== {item['name']} ({item['vendor_family']} · Phi4={opt.get('mean_phi4', 0):.3f}) ===\n{item['response']}")
        self.txt_bench.setPlainText("\n".join(chunks))


class QtSecurityToolsWidget(QtWidgets.QWidget):
    """Cross-platform Qt6 Security & Tooling panel: Layer-1 vet, F14 proof, fuse env, & MCP Server."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)

        # 1. Layer-1 Supply-Chain Vet
        vet_grp = QtWidgets.QGroupBox("Layer-1 Static GGUF Supply-Chain Vet")
        vl = QtWidgets.QVBoxLayout(vet_grp)
        vrow = QtWidgets.QHBoxLayout()
        self.ent_vet_gguf = QtWidgets.QLineEdit()
        self.ent_vet_gguf.setPlaceholderText("Path to .gguf checkpoint to inspect before inference or merge...")
        b_vb = QtWidgets.QPushButton("Browse")
        b_vb.clicked.connect(self._browse_vet)
        b_vr = QtWidgets.QPushButton("Vet GGUF")
        b_vr.clicked.connect(self.run_vet)
        vrow.addWidget(self.ent_vet_gguf, 1)
        vrow.addWidget(b_vb)
        vrow.addWidget(b_vr)
        vl.addLayout(vrow)
        self.lbl_vet_out = QtWidgets.QLabel("Inspects Jinja2 chat templates, suspicious KV entries, and metadata (necessary, not sufficient).")
        self.lbl_vet_out.setWordWrap(True)
        vl.addWidget(self.lbl_vet_out)
        lay.addWidget(vet_grp)

        # 2. Counterexample F14 & Storage Health
        diag_grp = QtWidgets.QGroupBox("Verification Probes && Host Environment")
        dl = QtWidgets.QVBoxLayout(diag_grp)
        drow = QtWidgets.QHBoxLayout()
        b_f14 = QtWidgets.QPushButton("Run F14 Retention Proof")
        b_f14.clicked.connect(self.run_f14)
        b_env = QtWidgets.QPushButton("Inspect Storage && Quantizer (fuse env)")
        b_env.clicked.connect(self.run_fuse_env)
        drow.addWidget(b_f14)
        drow.addWidget(b_env)
        drow.addStretch(1)
        dl.addLayout(drow)
        self.txt_diag = QtWidgets.QPlainTextEdit()
        self.txt_diag.setReadOnly(True)
        self.txt_diag.setMaximumHeight(110)
        self.txt_diag.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        dl.addWidget(self.txt_diag)
        lay.addWidget(diag_grp)

        # 3. Native GEM MCP Server (11 Advisory Tools)
        mcp_grp = QtWidgets.QGroupBox(f"Native GEM MCP Server ({len(GEM_MCP_TOOLS)} Advisory Tools)")
        ml = QtWidgets.QVBoxLayout(mcp_grp)
        mrow = QtWidgets.QHBoxLayout()
        self.cmb_mcp_client = QtWidgets.QComboBox()
        for c in ("claude_desktop", "cursor", "antigravity", "generic"):
            self.cmb_mcp_client.addItem(c, c)
        self.cmb_mcp_client.currentIndexChanged.connect(lambda _i: self.refresh_mcp_config())
        b_copy_mcp = QtWidgets.QPushButton("Copy MCP JSON")
        b_copy_mcp.clicked.connect(self._copy_mcp_json)
        mrow.addWidget(QtWidgets.QLabel("Client:"))
        mrow.addWidget(self.cmb_mcp_client)
        mrow.addWidget(b_copy_mcp)
        mrow.addStretch(1)
        ml.addLayout(mrow)

        self.txt_mcp_cfg = QtWidgets.QPlainTextEdit()
        self.txt_mcp_cfg.setReadOnly(True)
        self.txt_mcp_cfg.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        ml.addWidget(self.txt_mcp_cfg, 1)

        tool_names = ", ".join(t["name"] for t in GEM_MCP_TOOLS)
        lbl_tools = QtWidgets.QLabel(f"Exposed stdio tools: {tool_names}")
        lbl_tools.setWordWrap(True)
        ml.addWidget(lbl_tools)
        lay.addWidget(mcp_grp, 1)

        self.refresh_mcp_config()

    def _browse_vet(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select GGUF Checkpoint", "", "GGUF (*.gguf);;All Files (*)")
        if path:
            self.ent_vet_gguf.setText(path)

    def run_vet(self) -> Optional[dict[str, Any]]:
        path = self.ent_vet_gguf.text().strip()
        if not path:
            self.lbl_vet_out.setText("Enter or browse to a .gguf file path first.")
            return None
        try:
            rep = scan_gguf_supply_chain(path)
            crits = int(rep.get("critical_count") or 0)
            total = len(rep.get("findings") or [])
            verdict = "PASS" if crits == 0 else "BLOCK"
            self.lbl_vet_out.setText(f"[{verdict}] {Path(path).name}: criticals={crits}, total_findings={total}")
            return rep
        except Exception as exc:
            self.lbl_vet_out.setText(f"Vet error: {exc}")
            return None

    def run_f14(self) -> dict[str, Any]:
        res = run_synthetic_f14_proof()
        self.txt_diag.setPlainText(
            f"[F14 PROOF] Q4_0 cos={res['q4_0_cos_retention']:.4f} (erasure={res['f14_erasure_detected']}) "
            f"vs Mixed-F16 cos={res['f16_cos_retention']:.6f}\n"
            f"Receipt SHA-384: {res['receipt_sha384']}"
        )
        return res

    def run_fuse_env(self) -> dict[str, Any]:
        env = inspect_fusion_environment()
        q = env["llama_quantize"]
        self.txt_diag.setPlainText(
            f"Weights Root   : {env['weights_root']} ({env['active_free_gb']:.2f} GB free)\n"
            f"llama-quantize : {'READY ' + str(q['path']) if q['found'] else 'MISSING (' + str(q['install_hint']) + ')'}\n"
            f"Pools Found    : {len(env['storage_pools'])} | Low Disk Warning={env['low_disk_warning']}"
        )
        return env

    def refresh_mcp_config(self) -> dict[str, Any]:
        cfg = build_mcp_client_config()
        self.txt_mcp_cfg.setPlainText(json.dumps(cfg, indent=2, ensure_ascii=True))
        return cfg

    def _copy_mcp_json(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self.txt_mcp_cfg.toPlainText())
