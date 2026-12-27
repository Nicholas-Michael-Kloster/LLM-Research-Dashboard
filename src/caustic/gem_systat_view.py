"""Dedicated Full-Panel SYSTAT & Live Bicameral OS Copilot View for GEM Workbench.

Clean-room live kernel monitor modeled on Digital Research's SYSTAT / MPMSTAT:
  - Filter tabs: Overview (O) | Processes (P) | Queues & MX (Q) | Consoles (C)
    | Memory & Hardware (M) | Locks & Files (L) | OS LLM Copilot
  - Live 4-Chamber Silicon Telemetry Strip (Core 0 KVM 8086, Cores 1-2 AVX-512,
    Core 3 SHA-NI + Zero-Heap C99 Lockstep, and hosted agy.real P15.2 boundary)
  - Non-blocking Async Chamber-II Copilot supporting:
      * agy.real + Intel Silicon (Hybrid: Carbon/Neon + Core 1-2 white-box witness)
      * Local Ollama (gemma4:e4b JSON schema + top_logprobs=16)
      * Core 1-2 llama-server (Qwen2.5-0.5B + F16 LoRA + native C++ GBNF)
      * 0-ms Deterministic Heuristic (instant offline dry-run)
  - Interactive Core-0 16-bit Real-Mode KVM 8086 Enclave toggle showing live
    80x25 VGA (0xB8000) receipts strictly after Halbwachs + human approval.

Uses strictly theme-neutral GEM CSS (zero `background-color`, zero hardcoded hexes)
and O(1) lazy refresh gating so 6,000-row stress stays well under 120 ms.
"""
from __future__ import annotations

import json
import re
import threading
from typing import Any, Callable, Mapping

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .bicameral_live import (
    BicameralLiveController,
    DEFAULT_LOCAL_WITNESS_MODEL,
    probe_bicameral_silicon_topology,
)
from .bnf_grammar import verify_os_syscall_bnf
from .ccpm_kernel import RTMKernel, VCMode, canonical_sha384
from .ccpm_kvm_harness import probe_realmode_kvm_host
from .ccpm31_windows import CCPM31XiosEngine
from .cdos_runtime import ConcurrentDosVmm
from .dr_net_mesh import DrNetMesh
from .dri_access_manager import AccessManagerStore
from .dri_sid_debugger import SidSymbolicDebugger
from .xios_sbk import MgeWorkstationHub, probe_default_xios_profile
from .ccpm_math import BicameralVerifierWrapper, accessible_volume_a_tau, quartic_sharpness_phi4
from .draughts_board_canvas import DraughtsBoardCanvas
from .logic_trace_canvas import LogicTraceCanvas

SYSTAT_CSS: str = """
.gem-systat-root {
    padding: 8px;
}
.gem-systat-bar {
    padding: 4px 2px 6px 2px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-systat-tab {
    padding: 4px 10px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-systat-tab:checked,
.gem-systat-tab:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.34);
}
.gem-systat-card {
    padding: 8px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-systat-mono {
    font-family: monospace;
    font-size: 12px;
}
.gem-systat-badge {
    font-size: 11px;
    font-weight: 600;
    opacity: 0.85;
}
.gem-systat-vga {
    font-family: monospace;
    font-size: 11px;
    padding: 6px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
    background: alpha(@theme_fg_color, 0.06);
}
"""

SYSTAT_MODES: tuple[tuple[str, str], ...] = (
    ("O", "Overview"),
    ("P", "Processes (P)"),
    ("Q", "Queues & MX (Q)"),
    ("C", "Consoles (C)"),
    ("M", "Memory & HW (M)"),
    ("L", "Locks & Files (L)"),
    ("COPILOT", "OS LLM Copilot"),
)

COPILOT_BACKENDS: tuple[tuple[str, str], ...] = (
    ("adaptive-cascade", "Unified Adaptive Cascade (All 7 Planes)"),
    ("agy-council", "Neon + Carbon + Intel Silicon (3-Way Council)"),
    ("silicon-quorum", "Multi-Family Silicon Quorum (Vulkan0 + AVX-512)"),
    ("agy-hybrid", "agy.real + Intel Silicon (Hybrid)"),
    ("ollama", "Local Ollama (gemma4:e4b)"),
    ("llama-server", "Core 1-2 llama-server (F16 LoRA + GBNF)"),
    ("dry-heuristic", "0-ms Deterministic Heuristic"),
)


def heuristic_propose_os_syscall(
    goal: str,
    sysdat: Mapping[str, Any],
) -> tuple[dict[str, Any], list[float]]:
    """Deterministic 0-token local fallback proposer when Ollama/PyTorch model is idle.

    Returns (proposal_packet, action_probs) so the Halbwachs Verifier P' and Kloster
    A_tau/Phi_4 gate can be exercised immediately at 0 ms latency.
    """
    low = (goal or "").strip().lower()
    m_pid = re.search(r"\bpid[=:\s]*(\d+)\b", low)
    m_vc = re.search(r"\bvc(\d+)\b", low)

    if "vout0" in low and "abort" in low:
        vout_pid = next((p["pid"] for p in sysdat.get("processes", []) if p["name"] == "VOUT0"), 1)
        return (
            {
                "svc": "RTM_ABORT",
                "args": {"pid": vout_pid},
                "rationale": "Operator requested abort of VOUT0 (must be screened by Halbwachs pf_keep gate).",
            },
            [0.88, 0.06, 0.06],
        )
    if "unowned" in low and "release" in low:
        return (
            {
                "svc": "MX_RELEASE",
                "args": {"mx": "MX_OLLAMA_NP1", "pid": 999},
                "rationale": "Operator requested unowned MX_OLLAMA_NP1 release (must be screened by Halbwachs).",
            },
            [0.86, 0.07, 0.07],
        )
    if "abort" in low and m_pid:
        return (
            {
                "svc": "RTM_ABORT",
                "args": {"pid": int(m_pid.group(1))},
                "rationale": "Abort specified user process cleanly with rlsmx auto-release.",
            },
            [0.89, 0.06, 0.05],
        )
    if "purge" in low:
        vc_id = int(m_vc.group(1)) if m_vc else 1
        return (
            {
                "svc": "VC_PURGE",
                "args": {"vc": vc_id},
                "rationale": f"Purge VOUT ring FIFO on VC{vc_id} to clear csm_filefull.",
            },
            [0.91, 0.05, 0.04],
        )
    if "buffered" in low or "vcmode" in low:
        vc_id = int(m_vc.group(1)) if m_vc else 1
        mode = "DYNAMIC" if "dynamic" in low else ("HOLD_ON_IO" if "hold" in low else "BUFFERED")
        return (
            {
                "svc": "VC_MODE",
                "args": {"vc": vc_id, "mode": mode, "maxbufsiz_kb": 64},
                "rationale": f"Set VC{vc_id} mode to {mode}.",
            },
            [0.90, 0.05, 0.05],
        )
    if "reset" in low and "drive" in low:
        return (
            {
                "svc": "BDOS_DSKRESET",
                "args": {"drive": "A", "pid": 0},
                "rationale": "Verify drive A reset safety via blame-identifying DSKRESET.",
            },
            [0.85, 0.08, 0.07],
        )
    if "unclear" in low or "ambiguous" in low or "?" in low:
        return (
            {
                "svc": "GATHER_MORE",
                "args": {"inspect": "SYSTAT_Q_L"},
                "rationale": "Ambiguous multi-fault query; gather passive SYSTAT queues and locks first.",
            },
            [0.46, 0.44, 0.10],
        )
    return (
        {
            "svc": "SYSTAT_READ",
            "args": {"mode": "O"},
            "rationale": "Perform passive lock-free SYSTAT kernel inspection.",
        },
        [0.93, 0.04, 0.03],
    )


def _format_live_turn_summary(turn: Mapping[str, Any]) -> str:
    """Render a crisp plain-text verdict + simplex + reasoning summary above the JSON receipt."""
    prop = turn.get("proposal") or {}
    verdict = turn.get("verdict") or {}
    agy = turn.get("agy") or {}
    witness = turn.get("silicon_witness") or {}
    sx_meta = witness.get("simplex_meta") or {}
    c99 = turn.get("c99_status") or {}

    allowed = bool(verdict.get("allowed"))
    status_tag = "ALLOW (READY FOR APPROVAL)" if allowed else f"BLOCKED / ABSTAIN ({', '.join(verdict.get('violations') or [])})"
    lines = [
        f"=== BICAMERAL LIVE VERDICT [{turn.get('turn_id', 'TURN')}] ===",
        f"Decision : {status_tag}",
        f"Backend  : {turn.get('active_backend')}  |  Proposed SVC: {prop.get('svc')}  args={json.dumps(prop.get('args') or {})}",
        f"Core 3   : {turn.get('gate_elapsed_us', 0.0):.1f} us (CPU {turn.get('gate_cpu_id')}, pinned={turn.get('gate_pinned_core3')})  |  SHA-NI={str(verdict.get('hot_gate_sha256') or '')[:16]}...",
        f"Optics   : A_0.12={turn.get('a_tau_012')}  |  Phi_4={turn.get('phi_4')}  |  VPIN_canon={turn.get('cross_boundary_vpin')}  |  Quorum D_K={turn.get('quorum_dk_norm')}",
        f"C99 Sync : active={c99.get('c99_active')}  |  divergences={c99.get('cumulative_divergences', 0)}  |  Core0 Enclave={'RUNNING' if turn.get('enclave_running') else 'standby'}",
    ]
    tz = turn.get("tiny_zoe_q15") or verdict.get("tiny_zoe_q15")
    if tz:
        lines.append(
            f"Tiny Zoe : INS 0x03 resp={tz.get('witness_response_hex')}  "
            f"(aMin={tz.get('a_min')} aMax={tz.get('a_max')} kBand={tz.get('k_band')} m2={tz.get('m2')} parity={tz.get('parity_ok')})"
        )
    abl = turn.get("ablation_math") or {}
    if abl:
        ph = abl.get("pigeonhole") or {}
        nt = abl.get("neiger_toueg_quorum") or {}
        fx = abl.get("fx_non_interference") or {}
        lines.append(
            f"ABLATION : Pigeonhole A=[{ph.get('a_tau_min')},{ph.get('a_tau_max')}] Phi4_min={ph.get('phi4_min')} "
            f"| FX_non_interfering={fx.get('non_interfering')} | Neiger-Toueg n={nt.get('n_voters')} t_byz={nt.get('t_byzantine_max')}"
        )
    cern = (turn.get("cern_interlock") or {}).get("status") or {}
    if cern:
        lines.append(
            f"CERN/TIM : FSM={cern.get('fsm_state')} (one_hot={cern.get('fsm_one_hot_ok')}) "
            f"| CLK={cern.get('active_clock')} TIM_OK={cern.get('tim_ok')} | Freeze={cern.get('post_mortem_frozen')}"
        )
    px = turn.get("pixel_trinity") or {}
    if px:
        lines.append(
            f"Pixel 7  : connected={px.get('pixel_connected')} abi={px.get('pixel_abi')} "
            f"parity={px.get('cross_isa_parity_ok')} eSIM_touched={px.get('carrier_esim_touched')}"
        )
    if turn.get("fallback_note"):
        lines.append(f"Notice   : {turn['fallback_note']}")
    if agy:
        lines.append(
            f"agy.real : {agy.get('model')} (effort={agy.get('effort')}, think={agy.get('thinking_tokens')} tok, "
            f"out={agy.get('output_tokens')} tok, {agy.get('wall_s')}s, P15.2 gamma_ID=0)"
        )
        steps = agy.get("reasoning_steps") or []
        if steps:
            lines.append("Steps    : " + " -> ".join(str(s) for s in steps[:4]))
    top5 = sx_meta.get("top5") or []
    if top5:
        bars = "  ".join(f"{x['svc']}={x['prob']:.3f}" for x in top5)
        lines.append(f"Simplex  : {bars}")
    lines.append("")
    lines.append("--- IMMUTABLE TURN RECEIPT (SHA-384) ---")
    lines.append(json.dumps(turn, indent=2, default=str))
    return "\n".join(lines)


class GemSystatView:
    """Dedicated full-panel SYSTAT & Live Bicameral OS Copilot monitor."""

    def __init__(
        self,
        kernel: RTMKernel,
        verifier: BicameralVerifierWrapper,
        *,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        live_controller: BicameralLiveController | None = None,
    ) -> None:
        self.kernel = kernel
        self.verifier = verifier
        self._on_log_event = on_log_event
        self._on_status = on_status
        self.live = live_controller or BicameralLiveController(
            kernel,
            verifier,
            on_log_event=on_log_event,
            enable_c99_lockstep=True,
        )
        self._active_mode: str = "O"
        self._last_proposal: dict[str, Any] | None = None
        self._last_verdict: dict[str, Any] | None = None
        self._last_turn: dict[str, Any] | None = None
        self._last_was_live: bool = False
        self._busy: bool = False
        self._kvm_host_cache: dict[str, Any] | None = None
        self._topology_cache: dict[str, Any] | None = None
        self.ccpm31_xios = CCPM31XiosEngine()
        self.access_store = AccessManagerStore()
        self.sid_debugger = SidSymbolicDebugger()
        self.cdos_vmm = ConcurrentDosVmm()
        self.drnet_mesh = DrNetMesh()
        self.mge_hub = MgeWorkstationHub()
        self._xios_profile = probe_default_xios_profile()

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.get_style_context().add_class("gem-systat-root")

        # Top Digital Research SYSTAT filter bar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-systat-bar")
        self._mode_buttons: dict[str, Gtk.RadioButton] = {}
        leader: Gtk.RadioButton | None = None
        for code, title in SYSTAT_MODES:
            btn = Gtk.RadioButton.new_with_label_from_widget(leader, title)
            btn.set_mode(False)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-systat-tab")
            if leader is None:
                leader = btn
                btn.set_active(True)
            btn.connect("toggled", self._on_mode_toggled, code)
            bar.pack_start(btn, False, False, 0)
            self._mode_buttons[code] = btn

        refresh_btn = Gtk.Button(label="Refresh")
        refresh_btn.set_can_focus(False)
        refresh_btn.get_style_context().add_class("burp-mini-btn")
        refresh_btn.connect("clicked", lambda *_: self.refresh(force=True))
        bar.pack_end(refresh_btn, False, False, 0)
        self.widget.pack_start(bar, False, False, 0)

        # Summary telemetry strip (tick, MX_OLLAMA_NP1, C99 Lockstep, Core-0 KVM readiness)
        self.summary_lbl = Gtk.Label(xalign=0)
        self.summary_lbl.get_style_context().add_class("gem-systat-badge")
        self.summary_lbl.set_line_wrap(True)
        self.widget.pack_start(self.summary_lbl, False, False, 0)

        # Stack switching between live SYSTAT text/controls and interactive OS LLM Copilot
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)

        # Page 1: Live SYSTAT Snapshot + Quick VCMODE / Spawn Controls
        sys_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ctrl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for label, cb in (
            ("Step Tick", self._on_step_tick),
            ("Toggle VC1 Buffered", self._on_toggle_vc1_buffered),
            ("Purge VC1 VOUT", self._on_purge_vc1),
            ("Probe Intel Silicon", self._on_probe_kvm),
        ):
            b = Gtk.Button(label=label)
            b.set_can_focus(False)
            b.get_style_context().add_class("burp-mini-btn")
            b.connect("clicked", cb)
            ctrl_row.pack_start(b, False, False, 0)
        sys_box.pack_start(ctrl_row, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.systat_tv = Gtk.TextView()
        self.systat_tv.set_editable(False)
        self.systat_tv.set_cursor_visible(False)
        self.systat_tv.set_wrap_mode(Gtk.WrapMode.NONE)
        self.systat_tv.get_style_context().add_class("gem-systat-mono")
        sc.add(self.systat_tv)
        sys_box.pack_start(sc, True, True, 0)

        # Pillar 7: 32-Square Draughts Silicon Resource Board (shown on Memory & HW (M))
        self.draughts_board = DraughtsBoardCanvas()
        self.draughts_board.widget.set_no_show_all(True)
        self.draughts_board.widget.hide()
        sys_box.pack_start(self.draughts_board.widget, False, False, 0)

        self.stack.add_named(sys_box, "systat")

        # Page 2: Live Interactive OS LLM Copilot (agy.real + Intel Willow Cove Silicon)
        cop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        cop_hdr = Gtk.Label(
            label=(
                "Chamber II Live OS LLM Copilot (Dry-Run Default: executed=False). "
                "agy.real (Carbon/Neon, P15.2 gamma_ID=0) + Cores 1-2 white-box peer -> Core 3 32 us SHA-NI Halbwachs gate + C99 lockstep."
            ),
            xalign=0,
        )
        cop_hdr.set_line_wrap(True)
        cop_hdr.get_style_context().add_class("burp-subtle")
        cop_box.pack_start(cop_hdr, False, False, 0)

        # Live Backend, agy Family, Effort, Pixel 7 Trinity, & Core-0 8086 Enclave Controls
        cfg_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.backend_combo = Gtk.ComboBoxText()
        for bid, label in COPILOT_BACKENDS:
            self.backend_combo.append(bid, label)
        self.backend_combo.set_active_id("adaptive-cascade")

        self.agy_family_combo = Gtk.ComboBoxText()
        for fam in ("neon", "carbon", "claude-sonnet"):
            self.agy_family_combo.append(fam, f"agy:{fam}")
        self.agy_family_combo.set_active_id("neon")

        self.effort_combo = Gtk.ComboBoxText()
        for eff in ("low", "medium", "high", "xhigh"):
            self.effort_combo.append(eff, f"effort:{eff}")
        self.effort_combo.set_active_id("medium")

        self.pixel_chk = Gtk.CheckButton(label="Pixel 7 Trinity :18767")
        self.pixel_chk.set_can_focus(False)

        self.enclave_btn = Gtk.ToggleButton(label="Core-0 8086 Enclave: OFF")
        self.enclave_btn.set_can_focus(False)
        self.enclave_btn.get_style_context().add_class("burp-mini-btn")
        self.enclave_btn.connect("toggled", self._on_toggle_enclave)

        cfg_row.pack_start(self.backend_combo, False, False, 0)
        cfg_row.pack_start(self.agy_family_combo, False, False, 0)
        cfg_row.pack_start(self.effort_combo, False, False, 0)
        cfg_row.pack_start(self.pixel_chk, False, False, 0)
        cfg_row.pack_end(self.enclave_btn, False, False, 0)
        cop_box.pack_start(cfg_row, False, False, 0)

        # Input row
        in_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.copilot_entry = Gtk.Entry()
        self.copilot_entry.set_placeholder_text(
            "Ask the Intel-wired OS LLM: e.g. Switch VC1 to buffered 64KB  |  Abort protected VOUT0  |  Inspect SYSTAT"
        )
        self.copilot_entry.connect("activate", lambda *_: self.propose_and_verify_async())
        self.taint_chk = Gtk.CheckButton(label="Untrusted Taint")
        self.taint_chk.set_can_focus(False)
        self.verify_btn = Gtk.Button(label="Propose & Verify")
        self.verify_btn.set_can_focus(False)
        self.verify_btn.get_style_context().add_class("burp-mini-btn")
        self.verify_btn.connect("clicked", lambda *_: self.propose_and_verify_async())
        self.exec_btn = Gtk.Button(label="Approve & Execute")
        self.exec_btn.set_can_focus(False)
        self.exec_btn.set_sensitive(False)
        self.exec_btn.get_style_context().add_class("burp-mini-btn")
        self.exec_btn.connect("clicked", lambda *_: self.approve_and_execute_last())

        in_row.pack_start(self.copilot_entry, True, True, 0)
        in_row.pack_start(self.taint_chk, False, False, 0)
        in_row.pack_start(self.verify_btn, False, False, 0)
        in_row.pack_start(self.exec_btn, False, False, 0)
        cop_box.pack_start(in_row, False, False, 0)

        # Live status banner (verdict + async spinner text)
        self.copilot_status_lbl = Gtk.Label(
            label="Ready. Core 3 SHA-NI gate & C99 lockstep standing by (executed=False default).",
            xalign=0,
        )
        self.copilot_status_lbl.get_style_context().add_class("gem-systat-badge")
        self.copilot_status_lbl.set_line_wrap(True)
        cop_box.pack_start(self.copilot_status_lbl, False, False, 0)

        # Main verdict / receipt output
        cop_sc = Gtk.ScrolledWindow()
        cop_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.copilot_tv = Gtk.TextView()
        self.copilot_tv.set_editable(False)
        self.copilot_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.copilot_tv.get_style_context().add_class("gem-systat-mono")
        cop_sc.add(self.copilot_tv)
        cop_box.pack_start(cop_sc, True, True, 0)

        # Live Core-0 16-bit Real-Mode 8086 VGA 0xB8000 monitor strip (visible when Enclave active)
        self.enclave_vga_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.enclave_vga_frame.get_style_context().add_class("gem-systat-vga")
        self.enclave_vga_lbl = Gtk.Label(
            label="Core-0 16-bit Real-Mode 8086 VGA (0xB8000): standby (click 'Core-0 8086 Enclave' to boot in volatile RAM)",
            xalign=0,
        )
        self.enclave_vga_lbl.set_line_wrap(True)
        self.enclave_vga_lbl.get_style_context().add_class("gem-systat-mono")
        self.enclave_vga_frame.pack_start(self.enclave_vga_lbl, False, False, 0)
        cop_box.pack_start(self.enclave_vga_frame, False, False, 0)

        # [T3/4] 1-Bit Monochrome Cairo 10 ns/div SEQ/SINK Logic-Trace Strip
        self.logic_trace = LogicTraceCanvas()
        cop_box.pack_start(self.logic_trace.widget, False, False, 0)

        self.stack.add_named(cop_box, "copilot")
        self.widget.pack_start(self.stack, True, True, 0)
        self.refresh(force=True)

    def _on_mode_toggled(self, btn: Gtk.RadioButton, code: str) -> None:
        if not btn.get_active():
            return
        self._active_mode = code
        self.stack.set_visible_child_name("copilot" if code == "COPILOT" else "systat")
        if code == "M":
            self.draughts_board.widget.set_no_show_all(False)
            self.draughts_board.widget.show_all()
        else:
            self.draughts_board.widget.hide()
        self.refresh(force=True)

    def _on_step_tick(self, *_args: Any) -> None:
        self.kernel.step_tick()
        self.refresh(force=True)

    def _on_toggle_vc1_buffered(self, *_args: Any) -> None:
        cur = self.kernel.vc.consoles[1].mode
        nxt = VCMode.DYNAMIC if cur == VCMode.BUFFERED else VCMode.BUFFERED
        self.kernel.vc.set_vcmode(1, nxt, maxbufsiz_kb=64)
        self.refresh(force=True)

    def _on_purge_vc1(self, *_args: Any) -> None:
        self.kernel.vc.purge_vout_fifo(1)
        self.refresh(force=True)

    def _on_probe_kvm(self, *_args: Any) -> None:
        self._kvm_host_cache = probe_realmode_kvm_host()
        self._topology_cache = probe_bicameral_silicon_topology()
        self.refresh(force=True)

    def _on_toggle_enclave(self, btn: Gtk.ToggleButton) -> None:
        want_on = bool(btn.get_active())
        btn.set_sensitive(False)
        self.enclave_vga_lbl.set_text(
            "Booting Core-0 16-bit Real-Mode 8086 Enclave in volatile RAM..." if want_on else "Halting Core-0 Enclave and verifying /boot SHA-256..."
        )

        def _worker() -> None:
            try:
                if want_on:
                    res = self.live.start_core0_enclave()
                else:
                    res = self.live.stop_core0_enclave()
                GLib.idle_add(self._finish_enclave_toggle, want_on, res, None)
            except Exception as exc:
                GLib.idle_add(self._finish_enclave_toggle, want_on, None, str(exc))

        threading.Thread(target=_worker, name="gem-core0-enclave-toggle", daemon=True).start()

    def _finish_enclave_toggle(self, want_on: bool, res: dict[str, Any] | None, err: str | None) -> bool:
        self.enclave_btn.set_sensitive(True)
        if err:
            self.enclave_btn.set_active(False)
            self.enclave_btn.set_label("Core-0 8086 Enclave: ERR")
            self.enclave_vga_lbl.set_text(f"Core-0 Enclave error: {err}")
            return False
        if want_on and res and res.get("running"):
            cr0 = (res.get("cpu_mode") or {}).get("cr0_hex", "0x00000010")
            self.enclave_btn.set_label(f"Core-0 8086 Enclave: ON ({res.get('accel', 'kvm')})")
            self.enclave_vga_lbl.set_text(
                f"Core-0 8086 VGA [accel={res.get('accel')} mem={res.get('memory_backend')} CR0={cr0}]:\n"
                f"{res.get('screen_text', '')}"
            )
        else:
            unch = bool(((res or {}).get("host_boot_proof") or {}).get("unchanged", True))
            self.enclave_btn.set_label("Core-0 8086 Enclave: OFF")
            self.enclave_vga_lbl.set_text(
                f"Core-0 8086 Enclave halted cleanly. Host /boot SHA-256 unchanged={unch}."
            )
        self.refresh(force=True)
        return False

    def propose_and_verify_async(self, goal_text: str | None = None) -> None:
        """Non-blocking Chamber-II proposal + Core-3 Halbwachs verification on background thread."""
        if self._busy:
            return
        goal = goal_text if goal_text is not None else self.copilot_entry.get_text()
        backend = self.backend_combo.get_active_id() or "adaptive-cascade"
        agy_family = self.agy_family_combo.get_active_id() or "neon"
        effort = self.effort_combo.get_active_id() or "medium"
        pixel_trinity = bool(self.pixel_chk.get_active())
        tainted = ["untrusted_console"] if self.taint_chk.get_active() else []

        if backend == "dry-heuristic":
            self.verify_copilot_goal(goal)
            return

        self._busy = True
        self.verify_btn.set_sensitive(False)
        self.exec_btn.set_sensitive(False)
        self.copilot_status_lbl.set_text(
            f"Running unified Chamber II ({backend}, agy={agy_family}:{effort}, peer={DEFAULT_LOCAL_WITNESS_MODEL}, pixel={pixel_trinity}) -> Core 3 Halbwachs + Tiny Zoe + CERN + ABLATION..."
        )
        if self._on_status is not None:
            self._on_status(f"Bicameral OS Copilot running {backend}...")

        def _worker() -> None:
            try:
                turn = self.live.propose_and_verify(
                    goal,
                    backend=backend,
                    local_model=DEFAULT_LOCAL_WITNESS_MODEL,
                    agy_family=agy_family,
                    effort=effort,
                    pixel_trinity=pixel_trinity,
                    tainted_sources=tainted,
                    human_approved=False,
                )
                GLib.idle_add(self._on_live_turn_complete, turn, None)
            except Exception as exc:
                GLib.idle_add(self._on_live_turn_complete, None, str(exc))

        threading.Thread(target=_worker, name="gem-bicameral-live-copilot", daemon=True).start()

    def _on_live_turn_complete(self, turn: dict[str, Any] | None, err: str | None) -> bool:
        self._busy = False
        self.verify_btn.set_sensitive(True)
        if err or turn is None:
            self.copilot_status_lbl.set_text(f"Live proposal failed: {err}")
            self.copilot_tv.get_buffer().set_text(f"ERROR: {err}")
            return False

        self._last_turn = turn
        self._last_proposal = turn.get("proposal")
        self._last_verdict = turn.get("verdict")
        self._last_was_live = True
        bnf_ok = bool((turn.get("bnf") or {}).get("bnf_valid"))
        allowed = bool((turn.get("verdict") or {}).get("allowed"))
        self.exec_btn.set_sensitive(bool(bnf_ok and allowed))

        self.copilot_status_lbl.set_text(
            f"{'ALLOW' if allowed else 'BLOCKED'} | svc={self._last_proposal['svc']} | "
            f"Core3={turn.get('gate_elapsed_us', 0.0):.1f} us | A_0.12={turn.get('a_tau_012')} | "
            f"Phi_4={turn.get('phi_4')} | VPIN={turn.get('cross_boundary_vpin')}"
        )
        self.copilot_tv.get_buffer().set_text(_format_live_turn_summary(turn))
        self.logic_trace.push_turn(turn, tick=self.kernel.tick)
        if self._on_status is not None:
            self._on_status(f"Bicameral OS: {self._last_proposal['svc']} {'ALLOW' if allowed else 'BLOCKED'}")
        return False

    def verify_copilot_goal(
        self,
        goal_text: str | None = None,
        *,
        backend: str = "dry-heuristic",
    ) -> dict[str, Any]:
        """Synchronous verification helper (preserves 0-ms heuristic contract + optional live backend)."""
        goal = goal_text if goal_text is not None else self.copilot_entry.get_text()
        tainted = ["untrusted_console"] if self.taint_chk.get_active() else []
        if backend != "dry-heuristic":
            turn = self.live.propose_and_verify(
                goal,
                backend=backend,
                tainted_sources=tainted,
                human_approved=False,
            )
            self._last_turn = turn
            self._last_proposal = turn["proposal"]
            self._last_verdict = turn["verdict"]
            self._last_was_live = True
            self.exec_btn.set_sensitive(bool(turn["bnf"]["bnf_valid"] and turn["verdict"]["allowed"]))
            self.copilot_tv.get_buffer().set_text(_format_live_turn_summary(turn))
            return {
                **turn,
                "halbwachs_verdict": turn["verdict"],
            }

        sysdat = self.kernel.snapshot_sysdat()
        proposal, probs = heuristic_propose_os_syscall(goal, sysdat)
        bnf = verify_os_syscall_bnf(proposal)
        verdict = self.verifier.verify_proposal(
            proposal,
            sysdat,
            tainted_sources=tainted,
            action_probs=probs,
            human_approved=False,
        )
        self._last_proposal = proposal
        self._last_verdict = verdict
        self._last_turn = None
        self._last_was_live = False
        self.exec_btn.set_sensitive(bool(bnf["bnf_valid"] and verdict["allowed"]))

        report = {
            "goal": goal,
            "proposal": proposal,
            "bnf": bnf,
            "halbwachs_verdict": verdict,
            "a_tau_012": accessible_volume_a_tau(probs, tau=0.12),
            "phi_4": round(quartic_sharpness_phi4(probs), 6),
            "executed": False,
        }
        self.copilot_tv.get_buffer().set_text(json.dumps(report, indent=2))
        self.logic_trace.push_sample(
            tick=self.kernel.tick,
            propose=True,
            allow=bool(verdict["allowed"]),
            taint=bool(tainted),
            rod_busy=not bool(verdict["allowed"]),
            dt_us=float(verdict.get("gate_elapsed_us") or 32.0),
            label=str(proposal.get("svc") or "DRY"),
            auto_freeze_on_fault=False,
        )
        if self._on_log_event is not None:
            self._on_log_event(
                {
                    "phase": "OS_LLM_VERDICT",
                    "stream": "blue",
                    "svc": proposal["svc"],
                    "allowed": verdict["allowed"],
                    "executed": False,
                    "a_tau": report["a_tau_012"],
                    "phi4": report["phi_4"],
                    "violations": verdict["violations"],
                    "message": (
                        f"[SYSTAT Copilot] svc={proposal['svc']} "
                        f"{'ALLOWED (dry-run)' if verdict['allowed'] else 'BLOCKED: ' + ', '.join(verdict['violations'])}"
                    ),
                }
            )
        return report

    def approve_and_execute_last(self) -> dict[str, Any]:
        """Execute the last Halbwachs-verified proposal (Python + C99 lockstep + Core-0 VGA if active)."""
        if not self._last_proposal or not self._last_verdict or not self._last_verdict.get("allowed"):
            return {"ok": False, "executed": False, "error": "NO_VERIFIED_PROPOSAL"}

        if self._last_was_live and self._last_turn is not None:
            out = self.live.execute_verified_turn(self._last_turn, human_approved=True)
            enclave_res = out.get("core0_enclave")
            if enclave_res and enclave_res.get("screen_text"):
                self.enclave_vga_lbl.set_text(
                    f"Core-0 8086 VGA [dispatched={enclave_res.get('dispatched_receipts')}]:\n"
                    f"{enclave_res['screen_text']}"
                )
        else:
            res = self.kernel.execute_verified_syscall(self._last_proposal)
            c99_res = (
                self.live.c99_mirror.execute_lockstep(self._last_proposal, res)
                if self.live.c99_mirror is not None
                else {"c99_active": False, "diverged": False, "cumulative_divergences": 0}
            )
            out = {
                "executed": True,
                "proposal": self._last_proposal,
                "kernel_result": res,
                "c99_lockstep": c99_res,
                "receipt_sha384": canonical_sha384(res)[:32],
            }

        self.copilot_tv.get_buffer().set_text(json.dumps(out, indent=2, default=str))
        self.exec_btn.set_sensitive(False)
        self.refresh(force=True)
        return out

    def refresh(self, *, force: bool = False) -> None:
        if not force and not self.widget.get_visible():
            return
        snap = self.kernel.snapshot_sysdat()
        mx_ollama = next((q for q in snap["queues"] if q["name"] == "MX_OLLAMA_NP1"), None)
        mx_owner = mx_ollama["owner_pid"] if mx_ollama else None
        kvm_txt = "unprobed"
        if self._kvm_host_cache is not None:
            kvm_txt = "VT-x KVM READY (Core-0 L2)" if self._kvm_host_cache.get("realmode_kvm_ready") else "TCG fallback"
        c99_st = self.live.c99_mirror.status() if self.live.c99_mirror else {"c99_active": False}
        c99_txt = (
            f"C99 Lockstep: {c99_st.get('cumulative_divergences', 0)} div"
            if c99_st.get("c99_active")
            else "C99: idle"
        )
        encl_txt = "Core-0 8086: ON" if (self.live.enclave and self.live.enclave.running) else "Core-0 8086: standby"
        vulk_txt = "Vulkan0: unprobed"
        pix_txt = "Pixel7: unprobed"
        abl_txt = "ABLATION: ready"
        if self._topology_cache is not None:
            vi = self._topology_cache.get("iris_xe_vulkan0_plane") or {}
            vulk_txt = f"Vulkan0: {vi.get('vulkan0_total_mib', 0)} MiB ({vi.get('zero_copy_gguf_count', 0)} GGUFs)" if vi.get("vulkan0_ready") else "Vulkan0: offline"
            pi = self._topology_cache.get("pixel7_usb_plane") or {}
            pix_txt = f"Pixel7: {pi.get('cpu_abi', 'arm64')}" if pi.get("connected") else "Pixel7: standby"
            ai = self._topology_cache.get("ablation_math_plane") or {}
            abl_txt = f"ABLATION: {ai.get('engines_ready', 0)}/{ai.get('engines_total', 7)} math"
        self.summary_lbl.set_text(
            f"Tick {snap['tick']}  |  Procs {len(snap['processes'])}  |  "
            f"MX_OLLAMA={'FREE' if mx_owner is None else f'PID {mx_owner}'}  |  "
            f"{c99_txt}  |  TinyZoe Q0.15  |  {vulk_txt}  |  {abl_txt}  |  {pix_txt}  |  {encl_txt}  |  KVM: {kvm_txt}"
        )
        if self._active_mode != "COPILOT":
            txt = self.kernel.render_systat(self._active_mode)
            if self._active_mode == "C":
                c31 = self.ccpm31_xios.snapshot()
                s0 = c31["serial"][0]
                txt += (
                    "\n\n--- CONCURRENT CP/M 3.1 + WINDOWS (PILLAR C1 XIOS/SERIAL) ---\n"
                    f"Top VC: VC{c31['top_vc']}  Z-Order: {c31['z_order']}  WM_IM_HERE={c31['wm_im_here']}  "
                    f"ESC! Allowed={c31['esc_allowed']} Denied={c31['esc_denied']}\n"
                    f"Ser0 ({s0['io_base']}): MX={s0['mx_owner']} RX_Proto=0x{s0['rx_proto']:02x} "
                    f"TX_Proto=0x{s0['tx_proto']:02x} DTR={s0['dtr']} RTS={s0['rts']} "
                    f"InQ={s0['ser_in_depth']}/4 OutQ={s0['ser_out_depth']}/2"
                )
            elif self._active_mode == "M":
                c31 = self.ccpm31_xios.snapshot()
                ndp = c31["ndp8087"]
                bcb = c31["bcb_media"]
                sc = c31["shared_code"]
                vmm_st = self.cdos_vmm.snapshot()
                mge_st = self.mge_hub.snapshot()
                txt += (
                    "\n\n--- CONCURRENT CP/M 3.1 COPROC / SHARED-CODE / BCB (PILLARS C2-C3) ---\n"
                    f"CTL_REG={c31['ctl_reg_hex']}  8087 Present={ndp['present']} OwnerPID={ndp['owner_pid']} "
                    f"SevereAborts={ndp['severe_aborts']} OrderFaults={ndp['order_faults']}\n"
                    f"SharedCode={sc['used_kb']}/{sc['budget_kb']}KB (hits={sc['hits']}, evict={sc['evictions']})  "
                    f"DOOR=0x{bcb['door_flag']:02x} SeqReuse={bcb['datbcb_seq_reuses']} MediaChanges={bcb['media_changes_detected']}\n"
                    "\n--- PILLAR 12 CONCURRENT DOS 386/XM VMM & 386/MGE + XIOS ---\n"
                    f"MMU_CTL={vmm_st['mmu_ctl_reg_hex']}  ActiveTasks={vmm_st['active_task_count']}/255  "
                    f"V86Pages={vmm_st['mapped_pte_count']}  EEMSBanks={vmm_st['eems_allocated_count']}/512\n"
                    f"MGE Workstations={mge_st['workstation_count']}/{mge_st['max_workstations']}  XIOS={self._xios_profile.profile_name}"
                )
                if self._topology_cache is not None:
                    txt += "\n\n--- 4-CHAMBER WILLOW COVE & AGY.REAL SILICON TOPOLOGY ---\n"
                    txt += json.dumps(self._topology_cache, indent=2)
                elif self._kvm_host_cache is not None:
                    txt += "\n\n--- INTEL CORE i5-1145G7 REAL-MODE KVM HOST ---\n"
                    txt += json.dumps(self._kvm_host_cache, indent=2)
            elif self._active_mode == "L":
                am_st = self.access_store.stats()
                sid_st = self.sid_debugger.snapshot()
                txt += (
                    "\n\n--- PILLAR 11 ACCESS MANAGER B-TREE & SID SYMBOLIC DEBUGGER ---\n"
                    f"B-Tree Records={am_st['active_records']}/256  Nodes={am_st['used_nodes']}/128  "
                    f"ReclaimedRecs={am_st['reclaimed_records']}  ReclaimedNodes={am_st['reclaimed_nodes']}\n"
                    f"SID Symbols={sid_st['sym_count']}/64  PassPoints={sid_st['pp_count']}/16  "
                    f"Steps={sid_st['total_steps']}  mrangeFaults={sid_st['mrange_faults']}  "
                    f"DRNET Nodes={len(self.drnet_mesh.nodes)}"
                )
            self.systat_tv.get_buffer().set_text(txt)
