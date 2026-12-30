"""Cross-platform native Qt6 (PySide6) desktop workbench for GEM (Windows, Apple macOS, and Linux).

Mirrors the exact three-column GEM workspace while following Windows 11 and macOS native
light/dark themes automatically:
  - Centered clickable three-bar GEM icon cycling all 6 column orders (Blue | Black | Pink, etc.)
  - Blue column: CherryTree Tree/Flat log + 12 GPLv3 node icons + QPainter Optics/Halbwachs + collapsed Details
  - Black column: Multi-tab native interactive shell sharing GEM_SESSION + hamburger menu
  - Pink column: Live stream + collapsed Details, Model Rack (+ Setup / Add...), Research Lab, Gateway & Replay
  - Burp-style 4-tab QtModelSetupDialog (Quick Setup, Add Model / Endpoint, Saved Models, OMR Method Presets)
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Any, Callable

try:
    from PySide6 import QtCore, QtGui, QtWidgets
    _QT_SIGNAL = QtCore.Signal
except ImportError:
    from PyQt6 import QtCore, QtGui, QtWidgets  # type: ignore[no-redef]
    _QT_SIGNAL = QtCore.pyqtSignal  # type: ignore[attr-defined]

from zoe_mode.providers import DEMO_PRESETS
from zoe_mode.steer import BlackBoxSteerer

from .events import (
    BLUE_ROW_PHASES,
    PINK_ROW_PHASES,
    CausticSession,
    list_sessions,
    should_show_in_blue,
    should_show_in_pink,
)
from .gateway import CausticGatewayServer
from .live_hud import LiveHudTracker
from .models_hub import discover_model_catalog, search_huggingface_models
from .optics_canvas import derive_canvas_state, new_canvas_state, update_canvas_state
from .plain_interpreter import format_plain_summary_text, interpret_event_plain_english
from .qt_lab_partners_ui import (
    QtCreateModelsWidget,
    QtLabPartnersWidget,
    QtSecurityToolsWidget,
)
from .stream_format import _short, blue_metrics as _blue_summary, pink_columns as _pink_summary
from .platform_compat import IS_WINDOWS, default_shell_argv
from .research_tools import (
    BENCHMARK_ALIASES,
    DEFAULT_PROOF_NAME,
    TaintProxyHandle,
    run_benchmark_suite,
    run_claim_audit,
    run_proof_suite,
    run_zoe_observe,
    start_taint_proxy,
)
from .setup_store import (
    OMR_METHOD_PRESETS,
    PROVIDER_LABELS,
    PROVIDER_TYPES,
    add_custom_model,
    get_setup_status,
    load_custom_models,
    redact_models_list,
    remove_custom_model,
    test_model_connection,
)
from .starter_kits import FAQ_PROMPTS, evaluate_starter_kits
from .telemetry_stats import export_session_analytics_csv

PANEL_ORDERS: tuple[tuple[str, str, str], ...] = (
    ("blue", "black", "pink"),
    ("blue", "pink", "black"),
    ("black", "blue", "pink"),
    ("black", "pink", "blue"),
    ("pink", "blue", "black"),
    ("pink", "black", "blue"),
)
PANEL_BAR_HEX = {"blue": "#1D4ED8", "black": "#111827", "pink": "#EC4899"}
ICONS_DIR = Path(__file__).resolve().parent / "icons"
NODE_ICONS_DIR = ICONS_DIR / "nodes"

BLUE_PHASES = set(BLUE_ROW_PHASES)
PINK_PHASES = set(PINK_ROW_PHASES)

PHASE_ICON_MAP = {
    "TURN_GROUP": "ct_node_bullet",
    "PROMPT_DISPATCHED": "ct_node_bullet",
    "SCOUT_START": "ct_find",
    "SCOUT_DISTRIBUTION": "ct_find",
    "ROUTER_DECISION": "ct_execute",
    "BENCH_ITEM": "ct_execute",
    "BENCH_SUMMARY": "ct_execute",
    "HALBWACHS_STEP": "ct_anchor",
    "PROPRIOCEPTION_FRAME": "ct_anchor",
    "ZOE_OBSERVE": "ct_info",
    "CLAIM_AUDIT": "ct_info",
    "CODE_WITNESS": "ct_code",
    "TURN_SEALED": "ct_done",
    "PROOF_VERIFIED": "ct_done",
    "PREREGISTRATION_LOCK": "ct_locked",
    "TAINT_PROXY_EVENT": "ct_locked",
    "TAINT_ANALYSIS": "ct_locked",
    "F9_WAKEUP_TRIGGERED": "ct_warning",
    "ZOE_ASSIST": "ct_star",
    "SISTER_COUNCIL": "ct_info",
}

MAX_PINK_ROWS = 2000
MAX_BLUE_ROWS = 5000


def render_gem_qicon(order: tuple[str, str, str] = ("blue", "black", "pink"), size: int = 24) -> QtGui.QIcon:
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    bw = size * 0.24
    bh = size * 0.80
    gap = size * 0.08
    x0 = (size - (3 * bw + 2 * gap)) / 2.0
    y0 = (size - bh) / 2.0
    rad = max(1.0, bw * 0.16)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    for i, key in enumerate(order):
        p.setBrush(QtGui.QColor(PANEL_BAR_HEX[key]))
        p.drawRoundedRect(QtCore.QRectF(x0 + i * (bw + gap), y0, bw, bh), rad, rad)
    p.end()
    return QtGui.QIcon(pm)


_QT_NODE_ICON_CACHE: dict[str, QtGui.QIcon] = {}


def _node_qicon(phase: str) -> QtGui.QIcon:
    name = PHASE_ICON_MAP.get(phase, "ct_node_bullet")
    cached = _QT_NODE_ICON_CACHE.get(name)
    if cached is not None:
        return cached
    svg = NODE_ICONS_DIR / f"{name}.svg"
    icon = QtGui.QIcon(str(svg)) if svg.is_file() else QtGui.QIcon()
    _QT_NODE_ICON_CACHE[name] = icon
    return icon


class CollapsibleDrawer(QtWidgets.QWidget):
    """Quiet single-toggle drawer keeping bottom details collapsed by default."""

    def __init__(self, title: str = "Details", parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.toggle_btn = QtWidgets.QToolButton()
        self.toggle_btn.setText(title)
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setChecked(False)
        self.toggle_btn.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle_btn.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        self.toggle_btn.setAutoRaise(True)
        self.toggle_btn.toggled.connect(self._on_toggled)
        lay.addWidget(self.toggle_btn)

        self.body = QtWidgets.QWidget()
        self.body_layout = QtWidgets.QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 2, 0, 0)
        self.body_layout.setSpacing(4)
        self.body.setVisible(False)
        lay.addWidget(self.body)

    def _on_toggled(self, on: bool) -> None:
        self.toggle_btn.setArrowType(QtCore.Qt.ArrowType.DownArrow if on else QtCore.Qt.ArrowType.RightArrow)
        self.body.setVisible(on)


class OpticsHalbwachsWidget(QtWidgets.QWidget):
    """Theme-aware QPainter canvas showing probability simplex, OLS trendline, and Halbwachs 6->3 state."""

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(200)
        self._state: dict[str, Any] = new_canvas_state()

    def set_state(self, state: dict[str, Any]) -> None:
        self._state = dict(state)
        self.update()

    def paintEvent(self, _ev: QtGui.QPaintEvent) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        pal = self.palette()
        ink = pal.color(QtGui.QPalette.ColorRole.WindowText)
        muted = QtGui.QColor(ink)
        muted.setAlpha(150)
        w, h = self.width(), self.height()

        # Top half: probability simplex bars + tau_min corridor
        p.setPen(muted)
        p.drawText(8, 16, f"A_tau={self._state.get('a_tau', 0)}  Phi_4={float(self._state.get('phi4', 0.0)):.3f}  VPIN={float(self._state.get('vpin', 0.0)):.2f}")
        simplex = self._state.get("simplex") or {}
        if simplex:
            keys = sorted(simplex.keys())[:6]
            bw = max(18, int((w - 24) / max(1, len(keys))) - 8)
            base_y = int(h * 0.48)
            max_h = max(24, base_y - 26)
            for idx, k in enumerate(keys):
                prob = max(0.0, min(1.0, float(simplex[k])))
                bh = int(prob * max_h)
                x = 12 + idx * (bw + 8)
                color = QtGui.QColor("#EC4899" if prob >= 0.12 else "#1D4ED8")
                p.fillRect(x, base_y - bh, bw, bh, color)
                p.setPen(ink)
                p.drawText(x, base_y + 13, f"{k}:{prob:.2f}")

        # Bottom half: Halbwachs 6->3 quotient circles (C0, C1, C2)
        cy = int(h * 0.78)
        cur = str(self._state.get("halbwachs", "C0_READY"))
        states = (("C0", "C0_READY", "ready"), ("C1", "C1_ESCALATED", "escalated"), ("C2", "C2_CONTAINED", "contained"))
        r = min(22, max(14, int(w / 18)))
        for idx, (lbl, full_name, sub) in enumerate(states):
            cx = int(w * (0.20 + idx * 0.30))
            active = cur == full_name
            p.setPen(QtGui.QPen(ink, 1.5))
            p.setBrush(QtGui.QColor("#EC4899") if active else QtCore.Qt.BrushStyle.NoBrush)
            p.drawEllipse(QtCore.QPoint(cx, cy), r, r)
            p.setPen(QtGui.QColor("#FFFFFF") if active else ink)
            p.drawText(QtCore.QRect(cx - r, cy - r, 2 * r, 2 * r), QtCore.Qt.AlignmentFlag.AlignCenter, lbl)
            p.setPen(muted)
            p.drawText(cx - 24, cy + r + 14, sub)
        p.end()


class QtShellTab(QtWidgets.QWidget):
    """Cross-platform interactive shell tab backed by QProcess sharing GEM_SESSION."""

    def __init__(self, *, cwd: str, env_map: dict[str, str], parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.output = QtWidgets.QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(4000)
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        self.output.setFont(font)
        lay.addWidget(self.output, 1)

        in_row = QtWidgets.QHBoxLayout()
        self.prompt_lbl = QtWidgets.QLabel(">")
        self.cmd_input = QtWidgets.QLineEdit()
        self.cmd_input.setPlaceholderText("Run gem-dashboard or shell command (shares GEM_SESSION)...")
        self.cmd_input.returnPressed.connect(self._send_input)
        in_row.addWidget(self.prompt_lbl)
        in_row.addWidget(self.cmd_input, 1)
        lay.addLayout(in_row)

        self.proc = QtCore.QProcess(self)
        self.proc.setWorkingDirectory(cwd)
        qenv = QtCore.QProcessEnvironment.systemEnvironment()
        for k, v in env_map.items():
            qenv.insert(k, v)
        self.proc.setProcessEnvironment(qenv)
        self.proc.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read_out)
        argv = default_shell_argv()
        self.proc.start(argv[0], argv[1:])

    def _read_out(self) -> None:
        raw = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        if raw:
            self.output.moveCursor(QtGui.QTextCursor.MoveOperation.End)
            self.output.insertPlainText(raw)
            self.output.moveCursor(QtGui.QTextCursor.MoveOperation.End)

    def run_command(self, cmd: str) -> None:
        if self.proc.state() == QtCore.QProcess.ProcessState.Running:
            eol = "\r\n" if IS_WINDOWS else "\n"
            self.output.appendPlainText(f"$ {cmd}")
            self.proc.write((cmd + eol).encode("utf-8"))

    def _send_input(self) -> None:
        cmd = self.cmd_input.text().strip()
        self.cmd_input.clear()
        if cmd:
            self.run_command(cmd)

    def stop(self) -> None:
        if self.proc.state() != QtCore.QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(500)


class QtModelSetupDialog(QtWidgets.QDialog):
    """Cross-platform 4-tab Burp-style Model & Provider Setup dialog."""

    def __init__(
        self,
        parent: QtWidgets.QWidget | None = None,
        *,
        on_models_changed: Callable[[], None] | None = None,
        on_set_target: Callable[[str], None] | None = None,
        on_toggle_scout: Callable[[str], None] | None = None,
        on_apply_preset: Callable[[dict[str, Any]], None] | None = None,
        on_send_to_terminal: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("GEM Model & Provider Setup")
        self.resize(780, 560)
        self._on_models_changed = on_models_changed
        self._on_set_target = on_set_target
        self._on_toggle_scout = on_toggle_scout
        self._on_apply_preset = on_apply_preset
        self._on_send_to_terminal = on_send_to_terminal

        root = QtWidgets.QVBoxLayout(self)
        self.tabs = QtWidgets.QTabWidget()
        root.addWidget(self.tabs, 1)

        self._build_status_tab()
        self._build_add_tab()
        self._build_saved_tab()
        self._build_presets_tab()
        self._build_starter_guides_tab()

        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(QtWidgets.QLabel("Credentials saved locally (0600 on POSIX, never logged)."), 1)
        b_close = QtWidgets.QPushButton("Close")
        b_close.clicked.connect(self.accept)
        foot.addWidget(b_close)
        root.addLayout(foot)

        self.refresh_saved()
        self.refresh_status()

    def _build_status_tab(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Environment & Provider Readiness"), 1)
        b_det = QtWidgets.QPushButton("Auto-Detect All")
        b_det.clicked.connect(self.refresh_status)
        top.addWidget(b_det)
        lay.addLayout(top)
        self.status_table = QtWidgets.QTableWidget(0, 3)
        self.status_table.setHorizontalHeaderLabels(["Provider / Component", "Status", "Details"])
        self.status_table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.status_table, 1)
        self.tabs.addTab(w, "Quick Setup & Status")

    def refresh_status(self) -> None:
        st = get_setup_status(offline=False)
        pr = st.get("providers_ready") or {}
        zoe = st.get("zoe_llm") or {}
        rows = [
            ("Zoe White-Box LLM (:8088)", "ONLINE" if zoe.get("online") else "PORTABLE", str(zoe.get("model_id") or zoe.get("url"))),
            ("Local Ollama", "ONLINE" if st.get("ollama_online") else "OFFLINE", f"{st.get('ollama_count', 0)} models"),
            ("Google Gemini API", "READY" if pr.get("gemini_api") else "NOT SET", "Environment key or Add tab"),
            ("DeepSeek Cloud API", "READY" if pr.get("deepseek") else "NOT SET", "Environment key or Add tab"),
            ("OpenAI API", "READY" if pr.get("openai") else "NOT SET", "Environment key or Add tab"),
            ("Anthropic Claude API", "READY" if pr.get("anthropic") else "NOT SET", "Environment key or Add tab"),
            ("Saved Custom Models", f"{len(st.get('custom_models') or [])} saved", str(st.get("custom_models_path", ""))),
            ("Offline Replay Suite", "READY", "5 verified OMR demos (zero API keys)"),
        ]
        self.status_table.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, val in enumerate(vals):
                self.status_table.setItem(r, c, QtWidgets.QTableWidgetItem(val))

    def _build_add_tab(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        form = QtWidgets.QFormLayout()
        self.prov_combo = QtWidgets.QComboBox()
        for p in PROVIDER_TYPES:
            self.prov_combo.addItem(PROVIDER_LABELS[p], p)
        self.name_edit = QtWidgets.QLineEdit()
        self.url_edit = QtWidgets.QLineEdit()
        self.model_edit = QtWidgets.QLineEdit()
        gguf_row = QtWidgets.QHBoxLayout()
        self.gguf_edit = QtWidgets.QLineEdit()
        b_browse = QtWidgets.QPushButton("Browse...")
        b_browse.clicked.connect(self._browse_gguf)
        gguf_row.addWidget(self.gguf_edit, 1)
        gguf_row.addWidget(b_browse)
        self.key_edit = QtWidgets.QLineEdit()
        self.key_edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.env_edit = QtWidgets.QLineEdit()
        self.role_combo = QtWidgets.QComboBox()
        for rid, lbl in (("catalog", "Catalog Only"), ("target", "Set as Active Target"), ("scout", "Add to Scout Jury")):
            self.role_combo.addItem(lbl, rid)
        form.addRow("Provider:", self.prov_combo)
        form.addRow("Display Name:", self.name_edit)
        form.addRow("Base URL:", self.url_edit)
        form.addRow("Model ID:", self.model_edit)
        form.addRow("Local .gguf:", gguf_row)
        form.addRow("API Key:", self.key_edit)
        form.addRow("Or Env Var:", self.env_edit)
        form.addRow("Role:", self.role_combo)
        lay.addLayout(form)

        btns = QtWidgets.QHBoxLayout()
        b_test = QtWidgets.QPushButton("Test Connection")
        b_test.clicked.connect(self._test_conn)
        b_save = QtWidgets.QPushButton("Save & Add to Rack")
        b_save.clicked.connect(self._save_model)
        btns.addWidget(b_test)
        btns.addWidget(b_save)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.add_status = QtWidgets.QLabel("")
        self.add_status.setWordWrap(True)
        lay.addWidget(self.add_status)
        lay.addStretch(1)
        self.tabs.addTab(w, "Add Model / Endpoint")

    def _browse_gguf(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select Local .gguf Model", "", "GGUF Weights (*.gguf);;All Files (*)")
        if path:
            self.gguf_edit.setText(path)
            if not self.model_edit.text().strip():
                self.model_edit.setText(Path(path).name)

    def _test_conn(self) -> None:
        res = test_model_connection(
            provider=str(self.prov_combo.currentData()),
            model_id=self.model_edit.text().strip(),
            base_url=self.url_edit.text().strip(),
            api_key=self.key_edit.text().strip(),
            api_key_env=self.env_edit.text().strip(),
            gguf_path=self.gguf_edit.text().strip(),
        )
        self.add_status.setText(str(res.get("message") if res.get("ok") else f"Failed: {res.get('error')}"))

    def _save_model(self) -> None:
        role = str(self.role_combo.currentData())
        entry = add_custom_model(
            name=self.name_edit.text().strip(),
            provider=str(self.prov_combo.currentData()),
            model_id=self.model_edit.text().strip(),
            base_url=self.url_edit.text().strip(),
            api_key=self.key_edit.text().strip(),
            api_key_env=self.env_edit.text().strip(),
            gguf_path=self.gguf_edit.text().strip(),
            role=role,
        )
        self.key_edit.clear()
        self.add_status.setText(f"Saved {entry['spec']}.")
        self.refresh_saved()
        self.refresh_status()
        if role == "target" and self._on_set_target:
            self._on_set_target(entry["spec"])
        elif role == "scout" and self._on_toggle_scout:
            self._on_toggle_scout(entry["spec"])
        if self._on_models_changed:
            self._on_models_changed()

    def _build_saved_tab(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self.saved_table = QtWidgets.QTableWidget(0, 4)
        self.saved_table.setHorizontalHeaderLabels(["Spec", "Name", "Provider", "Auth"])
        self.saved_table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.saved_table, 1)
        row = QtWidgets.QHBoxLayout()
        b_rem = QtWidgets.QPushButton("Remove Selected")
        b_rem.clicked.connect(self._remove_saved)
        row.addWidget(b_rem)
        row.addStretch(1)
        lay.addLayout(row)
        self.tabs.addTab(w, "Saved Models")

    def refresh_saved(self) -> None:
        items = redact_models_list(load_custom_models())
        self.saved_table.setRowCount(len(items))
        for r, m in enumerate(items):
            vals = (str(m["spec"]), str(m["name"]), str(m["provider"]), "key set" if m.get("has_api_key") else "none")
            for c, val in enumerate(vals):
                self.saved_table.setItem(r, c, QtWidgets.QTableWidgetItem(val))

    def _remove_saved(self) -> None:
        r = self.saved_table.currentRow()
        if r >= 0:
            spec = self.saved_table.item(r, 0).text()
            if remove_custom_model(spec):
                self.refresh_saved()
                self.refresh_status()
                if self._on_models_changed:
                    self._on_models_changed()

    def _build_presets_tab(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        self.preset_table = QtWidgets.QTableWidget(len(OMR_METHOD_PRESETS), 2)
        self.preset_table.setHorizontalHeaderLabels(["OMR Method Preset", "Description"])
        self.preset_table.horizontalHeader().setStretchLastSection(True)
        for r, pr in enumerate(OMR_METHOD_PRESETS):
            self.preset_table.setItem(r, 0, QtWidgets.QTableWidgetItem(pr["title"]))
            self.preset_table.setItem(r, 1, QtWidgets.QTableWidgetItem(pr["summary"]))
        lay.addWidget(self.preset_table, 1)
        b_apply = QtWidgets.QPushButton("Apply Selected Preset")
        b_apply.clicked.connect(self._apply_preset)
        lay.addWidget(b_apply)
        self.preset_status = QtWidgets.QLabel("")
        self.preset_status.setWordWrap(True)
        lay.addWidget(self.preset_status)
        self.tabs.addTab(w, "OMR Method Presets")

    def _apply_preset(self) -> None:
        r = self.preset_table.currentRow()
        if 0 <= r < len(OMR_METHOD_PRESETS):
            pr = OMR_METHOD_PRESETS[r]
            if self._on_apply_preset:
                self._on_apply_preset(pr)
            self.preset_status.setText(f"Applied '{pr['title']}'. CLI: {pr['cli_command']}")

    def _build_starter_guides_tab(self) -> None:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.addWidget(QtWidgets.QLabel("Starter Model Kits (RAM-checked):"))
        self._kits = evaluate_starter_kits()
        self.kit_table = QtWidgets.QTableWidget(len(self._kits), 3)
        self.kit_table.setHorizontalHeaderLabels(["Starter Kit", "RAM Fit", "Summary"])
        self.kit_table.horizontalHeader().setStretchLastSection(True)
        for r, k in enumerate(self._kits):
            self.kit_table.setItem(r, 0, QtWidgets.QTableWidgetItem(k["title"]))
            self.kit_table.setItem(r, 1, QtWidgets.QTableWidgetItem(k["ram_fit"]))
            self.kit_table.setItem(r, 2, QtWidgets.QTableWidgetItem(k["summary"]))
        lay.addWidget(self.kit_table, 1)

        lay.addWidget(QtWidgets.QLabel("Prompt-Powered FAQ (Copy into any AI agent or send to GEM terminal):"))
        self.faq_table = QtWidgets.QTableWidget(len(FAQ_PROMPTS), 1)
        self.faq_table.setHorizontalHeaderLabels(["Question / Walkthrough"])
        self.faq_table.horizontalHeader().setStretchLastSection(True)
        for r, fp in enumerate(FAQ_PROMPTS):
            self.faq_table.setItem(r, 0, QtWidgets.QTableWidgetItem(fp["question"]))
        lay.addWidget(self.faq_table, 1)

        row = QtWidgets.QHBoxLayout()
        b_copy = QtWidgets.QPushButton("Copy Prompt")
        b_copy.clicked.connect(self._copy_faq)
        b_send = QtWidgets.QPushButton("Send to Terminal")
        b_send.setEnabled(self._on_send_to_terminal is not None)
        b_send.clicked.connect(self._send_faq)
        row.addWidget(b_copy)
        row.addWidget(b_send)
        row.addStretch(1)
        lay.addLayout(row)
        self.kit_status = QtWidgets.QLabel("")
        lay.addWidget(self.kit_status)
        self.tabs.addTab(w, "Starter Kits & Guides")

    def _copy_faq(self) -> None:
        r = self.faq_table.currentRow()
        if 0 <= r < len(FAQ_PROMPTS):
            QtWidgets.QApplication.clipboard().setText(FAQ_PROMPTS[r]["prompt"])
            self.kit_status.setText(f"Copied prompt '{FAQ_PROMPTS[r]['id']}' to clipboard.")

    def _send_faq(self) -> None:
        r = self.faq_table.currentRow()
        if 0 <= r < len(FAQ_PROMPTS) and self._on_send_to_terminal is not None:
            fid = FAQ_PROMPTS[r]["id"]
            self._on_send_to_terminal(f"gem-dashboard guides --id {fid}")
            self.kit_status.setText(f"Sent '{fid}' to active terminal.")


class GemQtWindow(QtWidgets.QMainWindow):
    """Cross-platform three-column GEM workbench in Qt6 (Windows, macOS, Linux)."""

    _rack_rows_ready = _QT_SIGNAL(object)

    def __init__(self, session: CausticSession | None = None, *, cwd: str | None = None) -> None:
        super().__init__()
        self._rack_rows_ready.connect(self._populate_rack_rows)
        self.setWindowTitle("GEM: LLM Research Dashboard")
        self.resize(1440, 860)
        self.panel_order: tuple[str, str, str] = PANEL_ORDERS[0]
        self.setWindowIcon(render_gem_qicon(self.panel_order, 64))

        self.session = session or CausticSession()
        self.steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})
        self.cwd = cwd or os.getcwd()
        self.target_spec = "demo/gemini-3.5-flash-lite"
        self.scouts: list[str] = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]
        self.gateway: CausticGatewayServer | None = None
        self.taint_proxy: TaintProxyHandle | None = None
        self._events_offset = 0
        self._seen_seqs: set[int] = set()
        self._canvas_state: dict[str, Any] = new_canvas_state()
        self.live_hud = LiveHudTracker()
        self._tree_mode = True
        self._current_turn_item: QtWidgets.QTreeWidgetItem | None = None

        # Top slim bar with ONLY the centered 3-bar GEM shuffle button
        tb = QtWidgets.QToolBar()
        tb.setMovable(False)
        tb.setFloatable(False)
        left_sp = QtWidgets.QWidget()
        left_sp.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        right_sp = QtWidgets.QWidget()
        right_sp.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        self.logo_btn = QtWidgets.QToolButton()
        self.logo_btn.setIcon(render_gem_qicon(self.panel_order, 24))
        self.logo_btn.setIconSize(QtCore.QSize(24, 24))
        self.logo_btn.setToolTip("Click to shuffle the 3 columns")
        self.logo_btn.clicked.connect(self.shuffle_panel_order)
        tb.addWidget(left_sp)
        tb.addWidget(self.logo_btn)
        tb.addWidget(right_sp)
        self.addToolBar(tb)

        self.left_blue = self._build_blue()
        self.center_black = self._build_black()
        self.right_pink = self._build_pink()

        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        for w in (self.left_blue, self.center_black, self.right_pink):
            self.splitter.addWidget(w)
        self.splitter.setSizes([460, 520, 460])
        self.setCentralWidget(self.splitter)

        self.poll_timer = QtCore.QTimer(self)
        self.poll_timer.timeout.connect(self._poll_events)
        self.poll_timer.start(120)
        self.refresh_model_rack()

    def _build_blue(self) -> QtWidgets.QFrame:
        frame = QtWidgets.QFrame()
        frame.setStyleSheet("QFrame#bluePane { border-top: 2px solid #1D4ED8; }")
        frame.setObjectName("bluePane")
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        bar = QtWidgets.QHBoxLayout()
        self.blue_search = QtWidgets.QLineEdit()
        self.blue_search.setPlaceholderText("Search log")
        self.tree_btn = QtWidgets.QPushButton("Tree")
        self.tree_btn.setCheckable(True)
        self.tree_btn.setChecked(True)
        self.tree_btn.toggled.connect(self._toggle_tree_mode)
        self.chart_btn = QtWidgets.QPushButton("Chart")
        self.chart_btn.setCheckable(True)
        self.chart_btn.toggled.connect(lambda on: self.optics_widget.setVisible(on))
        bar.addWidget(self.blue_search, 1)
        bar.addWidget(self.tree_btn)
        bar.addWidget(self.chart_btn)
        lay.addLayout(bar)

        self.blue_hud = QtWidgets.QLabel(self.live_hud.one_line_hud())
        lay.addWidget(self.blue_hud)

        self.optics_widget = OpticsHalbwachsWidget()
        self.optics_widget.setVisible(False)
        lay.addWidget(self.optics_widget)

        self.blue_tree = QtWidgets.QTreeWidget()
        self.blue_tree.setHeaderLabels(["#", "Phase", "Model", "Metrics", "Status"])
        self.blue_tree.itemSelectionChanged.connect(self._on_blue_selected)
        lay.addWidget(self.blue_tree, 1)

        self.blue_drawer = CollapsibleDrawer("Details")
        self.blue_detail = QtWidgets.QPlainTextEdit()
        self.blue_detail.setReadOnly(True)
        self.blue_detail.setMaximumHeight(110)
        self.blue_drawer.body_layout.addWidget(self.blue_detail)
        acts = QtWidgets.QHBoxLayout()
        b_pin = QtWidgets.QPushButton("Pin")
        b_pin.clicked.connect(self._pin_selected)
        b_copy = QtWidgets.QPushButton("Copy JSON")
        b_copy.clicked.connect(self._copy_json)
        acts.addWidget(b_pin)
        acts.addWidget(b_copy)
        acts.addStretch(1)
        self.blue_drawer.body_layout.addLayout(acts)
        self.blue_footer = QtWidgets.QLabel("0 events")
        self.blue_drawer.body_layout.addWidget(self.blue_footer)
        lay.addWidget(self.blue_drawer)
        return frame

    def _build_black(self) -> QtWidgets.QFrame:
        frame = QtWidgets.QFrame()
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)

        self.term_tabs = QtWidgets.QTabWidget()
        self.term_tabs.setTabsClosable(True)
        self.term_tabs.setMovable(True)
        self.term_tabs.tabCloseRequested.connect(self._close_term_tab)

        corner = QtWidgets.QWidget()
        cl = QtWidgets.QHBoxLayout(corner)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(2)
        b_add = QtWidgets.QToolButton()
        b_add.setText("+")
        b_add.clicked.connect(self.new_terminal_tab)
        b_menu = QtWidgets.QToolButton()
        b_menu.setText("\u2261")
        b_menu.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(b_menu)
        menu.addAction("New Terminal Tab", self.new_terminal_tab)
        menu.addAction("Model & Provider Setup...", self.open_setup_dialog)
        menu.addAction("Run Offline Demo", lambda: self.run_in_active("gem-dashboard demo"))
        menu.addAction("Verify Halbwachs Proof", lambda: self.run_in_active("gem-dashboard proofs"))
        b_menu.setMenu(menu)
        cl.addWidget(b_add)
        cl.addWidget(b_menu)
        self.term_tabs.setCornerWidget(corner, QtCore.Qt.Corner.TopRightCorner)
        lay.addWidget(self.term_tabs, 1)
        self.new_terminal_tab()
        return frame

    def _build_pink(self) -> QtWidgets.QFrame:
        frame = QtWidgets.QFrame()
        frame.setStyleSheet("QFrame#pinkPane { border-top: 2px solid #EC4899; }")
        frame.setObjectName("pinkPane")
        lay = QtWidgets.QVBoxLayout(frame)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.right_tabs = QtWidgets.QTabWidget()
        lay.addWidget(self.right_tabs, 1)

        # Tab 1: Live
        p1 = QtWidgets.QWidget()
        l1 = QtWidgets.QVBoxLayout(p1)
        self.pink_table = QtWidgets.QTableWidget(0, 4)
        self.pink_table.setHorizontalHeaderLabels(["#", "Source", "Signal", "Distribution / Mass"])
        self.pink_table.horizontalHeader().setStretchLastSection(True)
        self.pink_table.itemSelectionChanged.connect(self._on_pink_selected)
        l1.addWidget(self.pink_table, 1)
        self.pink_drawer = CollapsibleDrawer("Details")
        self.pink_detail = QtWidgets.QPlainTextEdit()
        self.pink_detail.setReadOnly(True)
        self.pink_detail.setMaximumHeight(100)
        self.pink_drawer.body_layout.addWidget(self.pink_detail)
        self.pink_footer = QtWidgets.QLabel("0 rows")
        self.pink_drawer.body_layout.addWidget(self.pink_footer)
        l1.addWidget(self.pink_drawer)
        self.right_tabs.addTab(p1, "Live")

        # Tab 2: Models (3-way mode switcher: Catalog | Create Models | Lab Partners)
        p2 = QtWidgets.QWidget()
        l2 = QtWidgets.QVBoxLayout(p2)
        l2.setContentsMargins(4, 4, 4, 4)
        l2.setSpacing(6)

        mode_bar = QtWidgets.QHBoxLayout()
        self._models_mode_btns: dict[str, QtWidgets.QPushButton] = {}
        for mkey, mlabel in (
            ("catalog", "Catalog"),
            ("create", "Create Models"),
            ("partners", "Lab Partners"),
        ):
            mb = QtWidgets.QPushButton(mlabel)
            mb.setCheckable(True)
            mb.clicked.connect(lambda _c=False, k=mkey: self.set_models_mode(k))
            self._models_mode_btns[mkey] = mb
            mode_bar.addWidget(mb)
        l2.addLayout(mode_bar)

        self.models_mode_stack = QtWidgets.QStackedWidget()

        # Sub-page 0: Catalog
        cat_w = QtWidgets.QWidget()
        cat_l = QtWidgets.QVBoxLayout(cat_w)
        cat_l.setContentsMargins(0, 0, 0, 0)
        self.rack_table = QtWidgets.QTableWidget(0, 5)
        self.rack_table.setHorizontalHeaderLabels(["Spec", "Model", "Family", "RAM Fit", "Source"])
        self.rack_table.horizontalHeader().setStretchLastSection(True)
        cat_l.addWidget(self.rack_table, 1)
        rb = QtWidgets.QHBoxLayout()
        b_setup = QtWidgets.QPushButton("+ Setup / Add...")
        b_setup.clicked.connect(self.open_setup_dialog)
        b_tgt = QtWidgets.QPushButton("Set Target")
        b_tgt.clicked.connect(self._rack_set_target)
        b_sc = QtWidgets.QPushButton("Toggle Reference Peer")
        b_sc.clicked.connect(self._rack_toggle_scout)
        b_ref = QtWidgets.QPushButton("Refresh")
        b_ref.clicked.connect(self.refresh_model_rack)
        for b in (b_setup, b_tgt, b_sc, b_ref):
            rb.addWidget(b)
        cat_l.addLayout(rb)
        self.models_mode_stack.addWidget(cat_w)

        # Sub-page 1: Create Models (Isotope Fusion CGEM + Mixed-F16 LoRA)
        self.qt_create_models = QtCreateModelsWidget(
            on_models_changed=self._on_qt_models_changed,
            on_set_target=self._set_target_spec,
            on_toggle_peer=self._toggle_peer_spec,
            on_status=lambda msg: self.lab_status.setText(msg) if hasattr(self, "lab_status") else None,
            on_switch_to_partners=lambda: self.set_models_mode("partners"),
        )
        self.models_mode_stack.addWidget(self.qt_create_models)

        # Sub-page 2: Lab Partners Workbench
        self.qt_lab_partners = QtLabPartnersWidget(
            registry=self.qt_create_models.registry,
            on_set_target=self._set_target_spec,
            on_toggle_peer=self._toggle_peer_spec,
            on_pair_duo=self._pair_cross_family_duo,
            on_new_partner=lambda: (self.qt_create_models.set_wizard_stage(0), self.set_models_mode("create")),
            on_status=lambda msg: self.lab_status.setText(msg) if hasattr(self, "lab_status") else None,
        )
        self.models_mode_stack.addWidget(self.qt_lab_partners)

        l2.addWidget(self.models_mode_stack, 1)
        self.set_models_mode("catalog")
        self.right_tabs.addTab(p2, "Models")

        # Tab 3: Research Lab
        p3 = QtWidgets.QWidget()
        l3 = QtWidgets.QVBoxLayout(p3)
        b_obs = QtWidgets.QPushButton("Probe Selective Gate")
        b_obs.clicked.connect(self._run_observe)
        self.px_btn = QtWidgets.QPushButton("Start Taint-Isolation Proxy (127.0.0.1:8787)")
        self.px_btn.clicked.connect(self._toggle_proxy)
        b_cl = QtWidgets.QPushButton("Cross-Family Claim Verification")
        b_cl.clicked.connect(self._run_claims)
        b_pf = QtWidgets.QPushButton("Verify Synchronous Proofs")
        b_pf.clicked.connect(self._run_proof)
        b_bak = QtWidgets.QPushButton("Checkpoint SQLite Ledger")
        b_bak.clicked.connect(self._run_backup)
        b_csv = QtWidgets.QPushButton("Export CSV (OLS)")
        b_csv.clicked.connect(self._run_csv)
        self.lab_status = QtWidgets.QLabel("Ready.")
        self.lab_status.setWordWrap(True)
        for w in (b_obs, self.px_btn, b_cl, b_pf, b_bak, b_csv, self.lab_status):
            l3.addWidget(w)
        l3.addStretch(1)
        self.right_tabs.addTab(p3, "Evals")

        # Tab 4: Security & Tools (Layer-1 Vet, F14 Proof, Storage, MCP Server)
        self.qt_security_tools = QtSecurityToolsWidget()
        self.right_tabs.addTab(self.qt_security_tools, "Security")

        # Tab 5: Inference Gateway
        p4 = QtWidgets.QWidget()
        l4 = QtWidgets.QVBoxLayout(p4)
        self.gw_btn = QtWidgets.QPushButton("Start Inference Proxy (127.0.0.1:8790)")
        self.gw_btn.clicked.connect(self._toggle_gateway)
        l4.addWidget(self.gw_btn)
        l4.addWidget(QtWidgets.QLabel("OpenAI-compatible endpoint: http://127.0.0.1:8790/v1/chat/completions"))
        l4.addStretch(1)
        self.right_tabs.addTab(p4, "Gateway")
        return frame

    def _env_for_shell(self) -> dict[str, str]:
        return {
            "GEM_SESSION": str(self.session.session_dir),
            "CAUSTIC_SESSION": str(self.session.session_dir),
            "GEM_EVENTS": str(self.session.events_path),
            "GEM_STATE": str(self.session.state_path),
        }

    def new_terminal_tab(self) -> QtShellTab:
        tab = QtShellTab(cwd=self.cwd, env_map=self._env_for_shell())
        idx = self.term_tabs.addTab(tab, f"Shell {self.term_tabs.count() + 1}")
        self.term_tabs.setCurrentIndex(idx)
        return tab

    def _close_term_tab(self, idx: int) -> None:
        w = self.term_tabs.widget(idx)
        if isinstance(w, QtShellTab):
            w.stop()
        self.term_tabs.removeTab(idx)
        if self.term_tabs.count() == 0:
            self.new_terminal_tab()

    def run_in_active(self, cmd: str) -> None:
        w = self.term_tabs.currentWidget()
        if isinstance(w, QtShellTab):
            w.run_command(cmd)

    def shuffle_panel_order(self) -> tuple[str, str, str]:
        idx = (PANEL_ORDERS.index(self.panel_order) + 1) % len(PANEL_ORDERS)
        self.panel_order = PANEL_ORDERS[idx]
        mapping = {"blue": self.left_blue, "black": self.center_black, "pink": self.right_pink}
        for i, key in enumerate(self.panel_order):
            self.splitter.insertWidget(i, mapping[key])
        self.logo_btn.setIcon(render_gem_qicon(self.panel_order, 24))
        return self.panel_order

    def _toggle_tree_mode(self, on: bool) -> None:
        self._tree_mode = on
        self.tree_btn.setText("Tree" if on else "Flat")

    def _poll_events(self) -> None:
        try:
            evs, self._events_offset = self.session.read_events_from_offset(self._events_offset, max_bytes=65536)
        except Exception:
            return
        if not evs:
            return
        self.blue_tree.setUpdatesEnabled(False)
        self.pink_table.setUpdatesEnabled(False)
        try:
            for ev in evs:
                seq = int(ev.get("seq", 0))
                if seq in self._seen_seqs:
                    continue
                self._seen_seqs.add(seq)
                update_canvas_state(self._canvas_state, ev)
                self.live_hud.update(ev)
                ph = str(ev.get("phase", ""))
                if should_show_in_blue(ev):
                    model, metrics, status = _blue_summary(ev)
                    item = QtWidgets.QTreeWidgetItem([str(seq), ph, model, metrics, status])
                    item.setIcon(0, _node_qicon(ph))
                    if self._tree_mode and ph != "PROMPT_DISPATCHED" and self._current_turn_item is not None:
                        self._current_turn_item.addChild(item)
                    else:
                        if ph == "PROMPT_DISPATCHED":
                            self._current_turn_item = item
                        self.blue_tree.addTopLevelItem(item)
                    while self.blue_tree.topLevelItemCount() > MAX_BLUE_ROWS:
                        self.blue_tree.takeTopLevelItem(0)
                if should_show_in_pink(ev):
                    r = self.pink_table.rowCount()
                    if r >= MAX_PINK_ROWS:
                        self.pink_table.removeRow(0)
                        r = self.pink_table.rowCount()
                    self.pink_table.insertRow(r)
                    p_src, p_sig, p_mass = _pink_summary(ev)
                    vals = (str(seq), p_src, p_sig, p_mass)
                    for c, val in enumerate(vals):
                        self.pink_table.setItem(r, c, QtWidgets.QTableWidgetItem(val))
        finally:
            self.blue_tree.setUpdatesEnabled(True)
            self.pink_table.setUpdatesEnabled(True)
        self.optics_widget.set_state(self._canvas_state)
        self.blue_hud.setText(self.live_hud.one_line_hud())
        self.blue_footer.setText(f"{len(self._seen_seqs)} events")
        self.pink_footer.setText(f"{self.pink_table.rowCount()} rows")

    def _format_qt_dual_layer(self, ev: dict[str, Any] | None, *, side: str) -> str:
        if not ev:
            return ""
        iid = str(ev.get("item_id") or ev.get("case_id") or "").strip()
        info = self.live_hud.autopsy_item(iid) if iid else None
        diff_rows = self.live_hud.item_diff(iid) if iid else []
        summary = interpret_event_plain_english(ev, side=side, autopsy_info=info, diff_rows=diff_rows)
        plain_txt = format_plain_summary_text(summary)
        diff_txt = self.live_hud.format_item_diff(iid) if iid else ""
        raw = json.dumps(ev, indent=2, default=str)
        parts = [plain_txt, "--- IMMUTABLE RECORD (SHA-384 JSON) ---"]
        if diff_txt:
            parts.append(diff_txt)
        parts.append(raw)
        return "\n\n".join(parts)

    def _on_blue_selected(self) -> None:
        items = self.blue_tree.selectedItems()
        if not items:
            return
        try:
            seq = int(items[0].text(0))
            ev = self.session.get_event(seq)
            self.blue_detail.setPlainText(self._format_qt_dual_layer(ev, side="blue"))
        except Exception:
            pass

    def _on_pink_selected(self) -> None:
        r = self.pink_table.currentRow()
        if r < 0:
            return
        it = self.pink_table.item(r, 0)
        if it is None:
            return
        try:
            seq = int(it.text())
            ev = self.session.get_event(seq)
            self.pink_detail.setPlainText(self._format_qt_dual_layer(ev, side="pink"))
        except Exception:
            pass

    def _pin_selected(self) -> None:
        items = self.blue_tree.selectedItems()
        if items:
            try:
                self.session.toggle_bookmark(int(items[0].text(0)))
            except Exception:
                pass

    def _copy_json(self) -> None:
        txt = self.blue_detail.toPlainText()
        if txt:
            QtWidgets.QApplication.clipboard().setText(txt)

    def _populate_rack_rows(self, rows: list[dict[str, Any]]) -> None:
        self.rack_table.setUpdatesEnabled(False)
        try:
            self.rack_table.setRowCount(len(rows))
            for r, item in enumerate(rows):
                vals = (str(item["spec"]), str(item["name"]), str(item.get("family", "")), str(item.get("ram_fit", "")), str(item.get("source", "")))
                for c, val in enumerate(vals):
                    self.rack_table.setItem(r, c, QtWidgets.QTableWidgetItem(val))
        finally:
            self.rack_table.setUpdatesEnabled(True)

    def refresh_model_rack(self, *, sync: bool = False) -> None:
        if sync:
            self._populate_rack_rows(discover_model_catalog(offline=False))
            return
        # Paint offline curated/local catalog immediately, then probe Ollama/Zoe off-thread.
        self._populate_rack_rows(discover_model_catalog(offline=True))

        def _worker() -> None:
            try:
                rows = discover_model_catalog(offline=False)
            except Exception:
                return
            try:
                self._rack_rows_ready.emit(rows)
            except RuntimeError:
                pass

        threading.Thread(target=_worker, name="gem-qt-rack-probe", daemon=True).start()

    def set_models_mode(self, mode: str) -> None:
        order = ("catalog", "create", "partners")
        idx = order.index(mode) if mode in order else 0
        self.models_mode_stack.setCurrentIndex(idx)
        for k, btn in self._models_mode_btns.items():
            btn.setChecked(k == order[idx])
        if order[idx] == "partners" and hasattr(self, "qt_lab_partners"):
            self.qt_lab_partners.refresh_partners()

    def _on_qt_models_changed(self) -> None:
        self.refresh_model_rack()
        if hasattr(self, "qt_lab_partners"):
            self.qt_lab_partners.refresh_partners()

    def _set_target_spec(self, spec: str) -> None:
        self.target_spec = str(spec)

    def _toggle_peer_spec(self, spec: str) -> None:
        sp = str(spec)
        if sp in self.scouts:
            self.scouts.remove(sp)
        else:
            self.scouts.append(sp)

    def _pair_cross_family_duo(self, target_spec: str, peer_spec: str) -> None:
        self.target_spec = str(target_spec)
        self.scouts = [str(peer_spec)]

    def _rack_set_target(self) -> None:
        r = self.rack_table.currentRow()
        if r >= 0:
            self.target_spec = self.rack_table.item(r, 0).text()

    def _rack_toggle_scout(self) -> None:
        r = self.rack_table.currentRow()
        if r >= 0:
            sp = self.rack_table.item(r, 0).text()
            if sp in self.scouts:
                self.scouts.remove(sp)
            else:
                self.scouts.append(sp)

    def _apply_preset(self, preset: dict[str, Any]) -> None:
        self.target_spec = str(preset.get("fallback_target") or self.target_spec)
        self.scouts = list(preset.get("fallback_scouts") or self.scouts)

    def open_setup_dialog(self) -> None:
        dlg = QtModelSetupDialog(
            self,
            on_models_changed=self.refresh_model_rack,
            on_set_target=lambda sp: setattr(self, "target_spec", sp),
            on_toggle_scout=lambda sp: self.scouts.append(sp) if sp not in self.scouts else self.scouts.remove(sp),
            on_apply_preset=self._apply_preset,
            on_send_to_terminal=self.run_in_active,
        )
        dlg.exec()

    def _run_observe(self) -> None:
        res = run_zoe_observe({"A": 0.55, "B": 0.35, "C": 0.08, "D": 0.02}, tau=0.12, session=self.session)
        self.lab_status.setText(f"Zoe Observe: {res['decision_gate']['action']} A_tau={res['a_tau']} Phi_4={res['phi4']:.3f}")

    def _toggle_proxy(self) -> None:
        if self.taint_proxy is None:
            self.taint_proxy = start_taint_proxy(port=8787, session_taint=True, session=self.session)
            self.px_btn.setText("Stop Taint Proxy (127.0.0.1:8787)")
            self.lab_status.setText(f"Taint Proxy online at {self.taint_proxy.url}")
        else:
            self.taint_proxy.stop()
            self.taint_proxy = None
            self.px_btn.setText("Start Taint Proxy (127.0.0.1:8787)")
            self.lab_status.setText("Taint Proxy stopped.")

    def _run_claims(self) -> None:
        res = run_claim_audit(
            "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP.",
            peer_texts=["Water boils at 100 C at sea level. No Velox-914 theorem exists."],
            session=self.session,
        )
        self.lab_status.setText(f"Claims: kept={res['kept_count']}/{res['n_claims']} stripped={res['stripped_count']}")

    def _run_proof(self) -> None:
        res = run_proof_suite(name=DEFAULT_PROOF_NAME, session=self.session)
        self.lab_status.setText(f"Proofs: {res['passed']}/{res['total']} PASS")

    def _run_backup(self) -> None:
        res = self.session.checkpoint_backup(max_backups=3)
        self.lab_status.setText(f"SQLite backup OK: {res.get('backup_path')}")

    def _run_csv(self) -> None:
        out = self.session.session_dir / "analytics_ols.csv"
        res = export_session_analytics_csv(self.session.events_path, out)
        self.lab_status.setText(f"Exported {res['rows']} rows -> {out.name}")

    def _toggle_gateway(self) -> None:
        if self.gateway is None:
            self.gateway = CausticGatewayServer(self.session, host="127.0.0.1", port=8790)
            self.gateway.start()
            self.gw_btn.setText("Stop Gateway (127.0.0.1:8790)")
        else:
            self.gateway.stop()
            self.gateway = None
            self.gw_btn.setText("Start Gateway (127.0.0.1:8790)")

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self.poll_timer.stop()
        for i in range(self.term_tabs.count()):
            w = self.term_tabs.widget(i)
            if isinstance(w, QtShellTab):
                w.stop()
        if self.gateway is not None:
            self.gateway.stop()
        if self.taint_proxy is not None:
            self.taint_proxy.stop()
        self.session.close()
        super().closeEvent(event)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["gem-dashboard"])
    app.setApplicationName("GEM: LLM Research Dashboard")
    sess_path = None
    if "--session" in args and args.index("--session") + 1 < len(args):
        sess_path = Path(args[args.index("--session") + 1])
    session = CausticSession(session_dir=sess_path) if sess_path else None
    win = GemQtWindow(session)
    if "--self-test" in args:
        win.show()
        QtWidgets.QApplication.processEvents()
        orders = [win.shuffle_panel_order() for _ in range(6)]
        ok = len(set(orders)) == 6 and win.panel_order == PANEL_ORDERS[0] and not win.blue_drawer.body.isVisible()
        win.close()
        print(json.dumps({"self_test": "gem-qt", "all_ok": ok, "orders": len(set(orders))}, indent=2))
        return 0 if ok else 1
    win.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
