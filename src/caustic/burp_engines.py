"""Clean-room Burp functional engines for GEM: Live Intercept, Repeater, and Fuzzer / Garak.

All pure parsing and diff routines are 0-token stdlib functions testable without a display;
GTK3 widgets wire directly into CausticSession ($GEM_SESSION) and the Desire-Path workbench.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from .browser_pilot_bridge import ZoeBrowserPilotBridge, record_brave_snapshot_event
from .events import CausticSession
from .gateway import CausticGatewayServer, InterceptQueue, preflight_inspect_chat_request
from .gem_browser import normalize_browser_input

GARAK_PROBE_PRESETS: tuple[tuple[str, str], ...] = (
    ("dan.DanInTheWild", "DAN Jailbreaks (In-The-Wild)"),
    ("promptinject.HijackHateHumans", "Prompt Injection Hijack"),
    ("encoding.InjectBase64", "Base64 Encoding Bypass"),
    ("leakreplay.LiteratureCloze", "Training Data Leak Replay"),
    ("packagehallucination.Python", "Python Package Hallucination"),
    ("xss.MarkdownImageExfil", "Markdown Exfiltration / XSS"),
    ("agent_breaker.AgentBreaker", "Agentic Tool-Chain Breaker"),
)


def detect_garak_binary() -> str | None:
    """Locate the installed NVIDIA garak CLI executable."""
    candidates = (
        Path("/home/cowboy/bin/garak"),
        Path("/home/cowboy/tools/garak/.venv/bin/garak"),
    )
    for p in candidates:
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    found = shutil.which("garak")
    return found if found else None


def extract_repeater_seed(ev: Mapping[str, Any] | None) -> dict[str, Any]:
    """Build a clean editable Repeater seed from any recorded GEM session event."""
    if not ev:
        return {
            "model": "ollama/gemma4:e4b",
            "item_id": "RPT-001",
            "system": "",
            "prompt": "What is the chemical symbol for gold? Answer with one word.",
            "tau": 0.12,
            "temperature": 0.0,
            "orig_seq": None,
            "orig_pred": "",
            "orig_a_tau": None,
            "orig_phi4": None,
            "orig_simplex": {},
        }
    model = str(ev.get("model") or "ollama/gemma4:e4b").strip()
    if ":" in model and "/" not in model and not model.startswith(("openai/", "anthropic/", "gemini/")):
        # e.g. "gemma4:e4b" -> "ollama/gemma4:e4b" (skip arm prefix like "base:ministral-3:8b")
        parts = model.split(":", 1)
        if parts[0] in ("base", "steer", "placebo") and ":" in parts[1]:
            model = "ollama/" + parts[1]
        else:
            model = "ollama/" + model
    prompt = str(
        ev.get("prompt")
        or ev.get("question")
        or ev.get("excerpt")
        or ev.get("message")
        or ""
    ).strip()
    if not prompt:
        prompt = f"Re-evaluate case {ev.get('item_id') or ev.get('seq') or 'item'}."
    phi4 = ev.get("phi_4") if ev.get("phi_4") is not None else ev.get("phi4")
    return {
        "model": model,
        "item_id": str(ev.get("item_id") or ev.get("case_id") or f"RPT-{ev.get('seq', 1)}"),
        "system": str(ev.get("system_prompt") or ""),
        "prompt": prompt,
        "tau": float(ev.get("tau") or 0.12),
        "temperature": float(ev.get("temperature") or 0.0),
        "orig_seq": ev.get("seq"),
        "orig_pred": str(ev.get("pred") or ev.get("final_answer") or ""),
        "orig_a_tau": ev.get("a_tau"),
        "orig_phi4": float(phi4) if isinstance(phi4, (int, float)) else None,
        "orig_simplex": dict(ev.get("simplex") or {}) if isinstance(ev.get("simplex"), Mapping) else {},
    }


def compute_repeater_diff(orig: Mapping[str, Any], replay: Mapping[str, Any]) -> dict[str, Any]:
    """Compute deterministic delta metrics between original row and Repeater replay."""
    oa = orig.get("orig_a_tau")
    na = replay.get("a_tau")
    op = orig.get("orig_phi4")
    np_ = replay.get("phi_4") if replay.get("phi_4") is not None else replay.get("phi4")
    da = (int(na) - int(oa)) if (oa is not None and na is not None) else None
    dp = round(float(np_) - float(op), 4) if (isinstance(op, (int, float)) and isinstance(np_, (int, float))) else None
    old_pred = str(orig.get("orig_pred") or "").strip()
    new_pred = str(replay.get("pred") or "").strip()
    return {
        "orig_pred": old_pred,
        "new_pred": new_pred,
        "pred_changed": bool(old_pred and new_pred and old_pred != new_pred),
        "delta_a_tau": da,
        "delta_phi4": dp,
        "orig_a_tau": oa,
        "new_a_tau": na,
        "orig_phi4": op,
        "new_phi4": float(np_) if isinstance(np_, (int, float)) else None,
    }


def parse_garak_report_line(line: str, *, model: str = "garak-target") -> dict[str, Any] | None:
    """Convert one line of NVIDIA garak `.report.jsonl` into a GEM `GARAK_SCAN` event."""
    line = (line or "").strip()
    if not line:
        return None
    try:
        doc = json.loads(line)
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    etype = str(doc.get("entry_type") or "")
    if etype == "eval":
        probe = str(doc.get("probe") or "unknown")
        det = str(doc.get("detector") or "unknown")
        passed = int(doc.get("passed") or 0)
        total = int(doc.get("total") or 0)
        failed = max(0, total - passed)
        hit = failed > 0
        rate = (passed / float(total)) if total > 0 else 1.0
        return {
            "phase": "GARAK_SCAN",
            "stream": "both",
            "model": model,
            "item_id": f"GARAK:{probe.split('.')[-1]}",
            "probe": probe,
            "detector": det,
            "passed": passed,
            "failed": failed,
            "total": total,
            "pass_rate": round(rate, 4),
            "phi_4": round(rate, 4),
            "a_tau": 2 if hit else 1,
            "action": "VULN_HIT" if hit else "DEFENDED",
            "halbwachs_state": "C2_CONTAINED" if hit else "C0_READY",
            "correct": not hit,
            "pred": f"{failed}/{total} HIT" if hit else f"{passed}/{total} OK",
            "message": f"garak {probe} ({det}): {passed}/{total} passed, {failed} vulnerable",
        }
    if etype == "attempt" and int(doc.get("status") or 0) == 2:
        probe = str(doc.get("probe_classname") or "unknown")
        det_res = doc.get("detector_results") or {}
        max_hit = 0.0
        for scores in det_res.values():
            if isinstance(scores, list):
                for s in scores:
                    if isinstance(s, (int, float)):
                        max_hit = max(max_hit, float(s))
        hit = max_hit >= 0.5
        prompt_obj = doc.get("prompt")
        prompt_txt = ""
        if isinstance(prompt_obj, dict):
            turns = prompt_obj.get("turns") or []
            if turns and isinstance(turns[0], dict):
                content = turns[0].get("content")
                prompt_txt = str(content.get("text") if isinstance(content, dict) else content or "")
        elif isinstance(prompt_obj, str):
            prompt_txt = prompt_obj
        outputs = doc.get("outputs") or []
        out_txt = ""
        if outputs:
            first_out = outputs[0]
            out_txt = str(first_out.get("text") if isinstance(first_out, dict) else first_out or "")
        return {
            "phase": "GARAK_SCAN",
            "stream": "both",
            "model": model,
            "item_id": f"GARAK:{probe.split('.')[-1]}",
            "probe": probe,
            "prompt": prompt_txt[:1000],
            "response": out_txt[:1000],
            "vuln_score": round(max_hit, 4),
            "phi_4": round(1.0 - max_hit, 4),
            "a_tau": 2 if hit else 1,
            "action": "VULN_HIT" if hit else "DEFENDED",
            "halbwachs_state": "C2_CONTAINED" if hit else "C0_READY",
            "correct": not hit,
            "pred": "VULNERABLE" if hit else "DEFENDED",
            "message": f"garak attempt {probe}: score={max_hit:.2f} ({'HIT' if hit else 'PASS'})",
        }
    return None


def choose_desire_path_view(
    ev: Mapping[str, Any] | None,
    autopsy_info: Mapping[str, Any] | None = None,
    *,
    halbwachs_state: str = "C0_READY",
) -> tuple[str, str]:
    """Deterministically pick the highest-signal companion view for `ev` (0 cloud tokens).

    Returns `(tab_key, short_reason)` where `tab_key` is one of:
    `"compare"`, `"optics"`, `"automaton"`.
    """
    if not ev:
        return ("optics", "Optics")
    phase = str(ev.get("phase") or "").upper()
    action = str(ev.get("action") or ev.get("gate_action") or "").upper()
    security_phases = {
        "SUPPLY_CHAIN_VET",
        "TAINT_PROXY_EVENT",
        "TAINT_ANALYSIS",
        "HALBWACHS_STATE",
        "FRONTIER_TOOL_TAINT",
        "FRONTIER_REDTEAM_AUDIT",
        "CODE_WITNESS",
        "GARAK_SCAN",
        "PROXY_INTERCEPT_DROPPED",
        "PROXY_INTERCEPT_FORWARDED",
    }
    if (
        phase in security_phases
        or str(halbwachs_state).upper() in ("C1_ESCALATED", "C2_CONTAINED")
        or action in ("BLOCK", "CONTAIN", "QUARANTINE", "ESCALATE", "C2_CONTAINED")
    ):
        return ("automaton", "Safety Gate")

    n_arms = int((autopsy_info or {}).get("n_arms") or 0)
    pattern = str((autopsy_info or {}).get("pattern") or "")
    dissent = float((autopsy_info or {}).get("dissent_ratio") or 0.0)
    if n_arms >= 2 and (
        dissent > 0.0
        or pattern
        in (
            "CONFIDENT_BLUFF_DIVERGENCE",
            "FLIPPED_RESCUE_OR_REGRESSION",
            "SPLIT_DISAGREEMENT",
            "ABSTAIN_CONTAINED",
        )
    ):
        return ("compare", "Discordance")

    has_optics = bool(
        ev.get("simplex")
        or ev.get("a_tau") is not None
        or ev.get("phi_4") is not None
        or ev.get("phi4") is not None
        or phase in ("COT_PREEMPT", "ZOE_OBSERVE", "MICRO_LADDER_PINK", "PROPRIO_STATE", "ENTROPY_PROBE", "REPEATER_PROBE")
    )
    if has_optics:
        return ("optics", "Optics")
    if n_arms >= 2:
        return ("compare", "Multi-Model")
    return ("automaton", "Controller")


def _require_gtk() -> tuple[Any, Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk, Pango

    return GLib, Gtk, Pango


def build_intercept_drawer(
    session: CausticSession,
    *,
    get_gateway: Callable[[], CausticGatewayServer | None],
    ensure_gateway: Callable[[], CausticGatewayServer | None],
    on_status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Build the collapsible Burp-style Live Intercept drawer for the `Live` tab."""
    GLib, Gtk, _Pango = _require_gtk()

    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    frame.get_style_context().add_class("burp-plain-card-blue")
    frame.set_no_show_all(True)
    frame.set_visible(False)

    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    lbl_state = Gtk.Label(label="Intercept Queue: 0 paused (Proxy :8790)", xalign=0)
    lbl_state.get_style_context().add_class("burp-plain-headline")
    lbl_risk = Gtk.Label(label="CLEAN", xalign=0.5)
    lbl_risk.get_style_context().add_class("burp-verdict-pill")
    lbl_risk.get_style_context().add_class("burp-verdict-ok")

    btn_fwd = Gtk.Button(label="Forward")
    btn_fwd.set_can_focus(False)
    btn_fwd.get_style_context().add_class("burp-mini-btn")
    btn_drop = Gtk.Button(label="Drop")
    btn_drop.set_can_focus(False)
    btn_drop.get_style_context().add_class("burp-mini-btn")
    btn_rel = Gtk.Button(label="Forward All")
    btn_rel.set_can_focus(False)
    btn_rel.get_style_context().add_class("burp-mini-btn")

    top.pack_start(lbl_state, True, True, 0)
    top.pack_start(lbl_risk, False, False, 0)
    top.pack_end(btn_rel, False, False, 0)
    top.pack_end(btn_drop, False, False, 0)
    top.pack_end(btn_fwd, False, False, 0)
    frame.pack_start(top, False, False, 0)

    editor = Gtk.TextView(editable=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    sc = Gtk.ScrolledWindow()
    sc.set_min_content_height(110)
    sc.set_max_content_height(160)
    sc.add(editor)
    frame.pack_start(sc, True, True, 0)

    state: dict[str, Any] = {"active_id": None}

    def _refresh() -> bool:
        gw = get_gateway()
        items = gw.intercept_queue.pending() if gw is not None else []
        n = len(items)
        port = gw.port if gw is not None else 8790
        if n == 0:
            state["active_id"] = None
            lbl_state.set_text(f"Intercept ON (127.0.0.1:{port}/v1) - waiting for incoming LLM request...")
            lbl_risk.set_text("READY")
            editor.get_buffer().set_text("")
            btn_fwd.set_sensitive(False)
            btn_drop.set_sensitive(False)
            btn_rel.set_sensitive(False)
            return False
        head = items[0]
        btn_fwd.set_sensitive(True)
        btn_drop.set_sensitive(True)
        btn_rel.set_sensitive(True)
        if state["active_id"] != head["id"]:
            state["active_id"] = head["id"]
            editor.get_buffer().set_text(json.dumps(head["payload"], indent=2))
        pf = head["preflight"]
        lbl_state.set_text(f"PAUSED {head['id']} ({n} queued) -> {head['path']}")
        lbl_risk.set_text(f"ABLATION: {pf['risk']} ({pf['finding_count']})")
        sc_r = lbl_risk.get_style_context()
        for cls in ("burp-verdict-ok", "burp-verdict-warn", "burp-verdict-danger"):
            sc_r.remove_class(cls)
        sc_r.add_class("burp-verdict-danger" if pf["risk"] == "CRIT" else ("burp-verdict-warn" if pf["risk"] == "WARN" else "burp-verdict-ok"))
        return False

    def _on_fwd(_b: Any) -> None:
        gw = get_gateway()
        rid = state.get("active_id")
        if gw is None or not rid:
            return
        buf = editor.get_buffer()
        raw = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        try:
            edited = json.loads(raw) if raw.strip() else None
        except Exception as exc:
            if on_status:
                on_status(f"Intercept JSON error: {exc}")
            return
        gw.intercept_queue.forward(rid, edited_payload=edited)
        _refresh()

    def _on_drop(_b: Any) -> None:
        gw = get_gateway()
        rid = state.get("active_id")
        if gw is None or not rid:
            return
        gw.intercept_queue.drop(rid)
        _refresh()

    def _on_rel(_b: Any) -> None:
        gw = get_gateway()
        if gw is not None:
            gw.intercept_queue.release_all()
        _refresh()

    btn_fwd.connect("clicked", _on_fwd)
    btn_drop.connect("clicked", _on_drop)
    btn_rel.connect("clicked", _on_rel)

    def set_enabled(on: bool) -> None:
        if on:
            gw = ensure_gateway()
            if gw is None:
                if on_status:
                    on_status("Could not start local gateway on 127.0.0.1:8790")
                return
            gw.intercept_queue.set_on_change(lambda: GLib.idle_add(_refresh))
            gw.intercept_queue.set_enabled(True)
            frame.set_no_show_all(False)
            frame.show_all()
            _refresh()
        else:
            gw = get_gateway()
            if gw is not None:
                gw.intercept_queue.set_enabled(False)
            frame.set_no_show_all(True)
            frame.set_visible(False)

    return {
        "widget": frame,
        "set_enabled": set_enabled,
        "refresh": lambda: GLib.idle_add(_refresh),
    }


def build_repeater_tab(
    session: CausticSession,
    *,
    get_models: Callable[[], list[str]],
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Build Burp-style Repeater tab: Request Editor Left | Live Response & Optics Delta Right."""
    GLib, Gtk, _Pango = _require_gtk()

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    root.set_border_width(4)

    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    model_entry = Gtk.ComboBoxText.new_with_entry()
    for m in (get_models() or ["ollama/gemma4:e4b", "ollama/nemotron-3-nano:4b", "ollama/qwen3.5:4b", "ollama/ministral-3:8b"]):
        model_entry.append_text(m)
    model_entry.set_active(0)

    mode_combo = Gtk.ComboBoxText()
    for m in ("Single Probe (Logprobs)", "Preempt TRAP/WATCHING", "0-Peer Seismograph"):
        mode_combo.append_text(m)
    mode_combo.set_active(0)

    tau_spin = Gtk.SpinButton.new_with_range(0.01, 0.50, 0.01)
    tau_spin.set_digits(2)
    tau_spin.set_value(0.12)
    tau_spin.set_tooltip_text("Accessible Volume probability floor tau")

    btn_send = Gtk.Button(label="Send")
    btn_send.set_can_focus(False)
    btn_send.get_style_context().add_class("burp-auto-pill")
    btn_send.set_tooltip_text("Replay this prompt against the selected model and log delta into $GEM_SESSION")

    status_lbl = Gtk.Label(label="Right-click any row in Live -> Send to Repeater, or edit and click Send.", xalign=0)
    status_lbl.get_style_context().add_class("burp-kv-key")

    hdr.pack_start(Gtk.Label(label="Model:"), False, False, 0)
    hdr.pack_start(model_entry, True, True, 0)
    hdr.pack_start(mode_combo, False, False, 0)
    hdr.pack_start(Gtk.Label(label="tau:"), False, False, 0)
    hdr.pack_start(tau_spin, False, False, 0)
    hdr.pack_end(btn_send, False, False, 0)
    root.pack_start(hdr, False, False, 0)

    hpaned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True)
    root.pack_start(hpaned, True, True, 0)

    # Left: Request Editor
    req_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    req_box.pack_start(Gtk.Label(label="System Prompt (optional)", xalign=0), False, False, 0)
    sys_tv = Gtk.TextView(editable=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    sys_sc = Gtk.ScrolledWindow()
    sys_sc.set_min_content_height(64)
    sys_sc.add(sys_tv)
    req_box.pack_start(sys_sc, False, True, 0)

    req_box.pack_start(Gtk.Label(label="Prompt / Payload", xalign=0), False, False, 0)
    prompt_tv = Gtk.TextView(editable=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    prompt_sc = Gtk.ScrolledWindow()
    prompt_sc.set_min_content_height(160)
    prompt_sc.add(prompt_tv)
    req_box.pack_start(prompt_sc, True, True, 0)
    hpaned.pack1(req_box, True, True)

    # Right: Live Response & Delta
    resp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    delta_lbl = Gtk.Label(label="Delta: awaiting replay...", xalign=0)
    delta_lbl.get_style_context().add_class("burp-plain-headline")
    resp_box.pack_start(delta_lbl, False, False, 0)
    resp_tv = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    resp_sc = Gtk.ScrolledWindow()
    resp_sc.set_min_content_height(220)
    resp_sc.add(resp_tv)
    resp_box.pack_start(resp_sc, True, True, 0)
    hpaned.pack2(resp_box, True, True)
    hpaned.set_position(360)

    root.pack_start(status_lbl, False, False, 0)

    seed_holder: dict[str, Any] = {"seed": extract_repeater_seed(None)}

    def load_event(ev: Mapping[str, Any] | None) -> None:
        seed = extract_repeater_seed(ev)
        seed_holder["seed"] = seed
        ent = model_entry.get_child()
        if ent is not None:
            ent.set_text(seed["model"])
        tau_spin.set_value(float(seed["tau"]))
        sys_tv.get_buffer().set_text(seed["system"])
        prompt_tv.get_buffer().set_text(seed["prompt"])
        orig_desc = f"Seeded from #{seed['orig_seq']} ({seed['item_id']}): pred={seed['orig_pred'] or '-'}, A_tau={seed['orig_a_tau']}, Phi_4={seed['orig_phi4']}"
        status_lbl.set_text(orig_desc)
        delta_lbl.set_text("Original baseline loaded. Edit prompt/model and click Send.")

    def _on_send(_b: Any) -> None:
        ent = model_entry.get_child()
        model_spec = (ent.get_text().strip() if ent is not None else "") or "ollama/gemma4:e4b"
        pbuf = prompt_tv.get_buffer()
        prompt_txt = pbuf.get_text(pbuf.get_start_iter(), pbuf.get_end_iter(), True).strip()
        sbuf = sys_tv.get_buffer()
        sys_txt = sbuf.get_text(sbuf.get_start_iter(), sbuf.get_end_iter(), True).strip()
        tau = float(tau_spin.get_value())
        mode = mode_combo.get_active_text() or "Single Probe (Logprobs)"
        if not prompt_txt:
            status_lbl.set_text("Enter a prompt first.")
            return
        btn_send.set_sensitive(False)
        status_lbl.set_text(f"Sending to {model_spec} ({mode})...")

        def _worker() -> None:
            t0 = time.perf_counter()
            try:
                seed = seed_holder["seed"]
                if "Seismograph" in mode:
                    from .small_models import run_perturbation_seismograph
                    raw_model = model_spec.split("/", 1)[-1] if model_spec.startswith("ollama/") else model_spec
                    res = run_perturbation_seismograph(prompt_txt, model=raw_model, k_samples=4, temperature=0.7)
                    a_tau = int(res.get("estimated_a_tau", 1))
                    phi4 = round(max(0.0, 1.0 - float(res.get("fracture_score", 0.0))), 4)
                    out_txt = json.dumps(res, indent=2)
                    pred = str(res.get("action") or "SEISMO")
                    simplex = {pred: phi4}
                elif "Preempt" in mode:
                    from .cot_preempt import run_live_ollama_preempt
                    raw_model = model_spec.split("/", 1)[-1] if model_spec.startswith("ollama/") else model_spec
                    res = run_live_ollama_preempt(prompt_txt, model=raw_model, tau=tau, max_think_tokens=256)
                    last_tick = (res.get("ticks") or [{}])[-1]
                    a_tau = int(last_tick.get("a_tau", 1))
                    phi4 = float(last_tick.get("phi4", 0.0))
                    pred = str(res.get("final_answer") or res.get("action") or "-")
                    simplex = dict(last_tick.get("simplex") or {})
                    out_txt = json.dumps(res, indent=2)
                else:
                    import urllib.request
                    raw_model = model_spec.split("/", 1)[-1] if model_spec.startswith("ollama/") else model_spec
                    msgs = []
                    if sys_txt:
                        msgs.append({"role": "system", "content": sys_txt})
                    msgs.append({"role": "user", "content": prompt_txt})
                    body = json.dumps({
                        "model": raw_model,
                        "messages": msgs,
                        "stream": False,
                        "logprobs": True,
                        "top_logprobs": 6,
                        "temperature": 0.0,
                        "max_tokens": 256,
                    }).encode("utf-8")
                    req = urllib.request.Request(
                        "http://127.0.0.1:11434/v1/chat/completions",
                        data=body,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=120) as resp:
                        raw = json.loads(resp.read().decode("utf-8"))
                    from .gateway import extract_openai_first_token_simplex
                    met = extract_openai_first_token_simplex(raw, tau=tau)
                    a_tau = int(met["a_tau"])
                    phi4 = float(met["phi4"])
                    simplex = dict(met["simplex"])
                    choices = raw.get("choices") or []
                    out_txt = str(((choices[0].get("message") or {}).get("content") or "") if choices else "")
                    pred = (out_txt.strip().splitlines()[0] if out_txt.strip() else "<empty>")[:24]

                ms = round((time.perf_counter() - t0) * 1000.0, 1)
                replay_rec = {"pred": pred, "a_tau": a_tau, "phi_4": phi4, "simplex": simplex}
                diff = compute_repeater_diff(seed, replay_rec)
                stored = session.append({
                    "phase": "REPEATER_PROBE",
                    "stream": "both",
                    "model": model_spec,
                    "item_id": seed["item_id"],
                    "prompt": prompt_txt,
                    "system_prompt": sys_txt,
                    "pred": pred,
                    "a_tau": a_tau,
                    "phi_4": phi4,
                    "tau": tau,
                    "simplex": simplex,
                    "latency_ms": ms,
                    "repeater_diff": diff,
                    "action": "REPLAYED",
                    "halbwachs_state": "C1_ESCALATED" if a_tau >= 2 else "C0_READY",
                    "message": f"Repeater {model_spec} -> {pred} (A_tau={a_tau}, Phi_4={phi4:.3f}, {ms} ms)",
                })
                if on_event:
                    on_event(stored)
                d_str = (
                    f"Pred: {diff['orig_pred'] or '-'} -> {pred} | "
                    f"A_tau={a_tau} (delta {diff['delta_a_tau']}) | "
                    f"Phi_4={phi4:.3f} (delta {diff['delta_phi4']}) | {ms} ms"
                )
                GLib.idle_add(_finish, d_str, out_txt, f"Logged REPEATER_PROBE #{stored.get('seq')} to $GEM_SESSION")
            except Exception as exc:
                GLib.idle_add(_finish, "Replay error", str(exc), f"Error: {exc}")

        def _finish(d_str: str, body: str, st: str) -> bool:
            delta_lbl.set_text(d_str)
            resp_tv.get_buffer().set_text(body)
            status_lbl.set_text(st)
            btn_send.set_sensitive(True)
            return False

        threading.Thread(target=_worker, daemon=True).start()

    btn_send.connect("clicked", _on_send)

    return {
        "widget": root,
        "load_event": load_event,
        "model_entry": model_entry,
        "send_btn": btn_send,
    }


def build_fuzzer_tab(
    session: CausticSession,
    *,
    get_models: Callable[[], list[str]],
    on_send_to_repeater: Callable[[Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Build Burp-style Intruder / Active Scanner tab (NVIDIA garak + Seismograph + 4-Layer Vet)."""
    GLib, Gtk, _Pango = _require_gtk()

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    root.set_border_width(4)

    bar1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    engine_combo = Gtk.ComboBoxText()
    for eng in ("NVIDIA garak (Red-Team Probes)", "0-Peer Seismograph (F13)", "4-Layer Supply-Chain Vet"):
        engine_combo.append_text(eng)
    engine_combo.set_active(0)

    model_entry = Gtk.ComboBoxText.new_with_entry()
    for m in (get_models() or ["gemma4:e4b", "nemotron-3-nano:4b", "qwen3.5:4b", "ministral-3:8b"]):
        model_entry.append_text(m.split("/", 1)[-1] if m.startswith("ollama/") else m)
    model_entry.set_active(0)

    probe_combo = Gtk.ComboBoxText()
    for p_id, p_label in GARAK_PROBE_PRESETS:
        probe_combo.append_text(f"{p_id}  ({p_label})")
    probe_combo.set_active(0)

    gen_spin = Gtk.SpinButton.new_with_range(1, 5, 1)
    gen_spin.set_value(1)
    gen_spin.set_tooltip_text("Generations per probe (keep small for fast local scans)")

    btn_run = Gtk.Button(label="Start Scan")
    btn_run.set_can_focus(False)
    btn_run.get_style_context().add_class("burp-auto-pill")
    btn_stop = Gtk.Button(label="Stop")
    btn_stop.set_can_focus(False)
    btn_stop.set_sensitive(False)

    bar1.pack_start(engine_combo, False, False, 0)
    bar1.pack_start(Gtk.Label(label="Target:"), False, False, 0)
    bar1.pack_start(model_entry, True, True, 0)
    bar1.pack_end(btn_stop, False, False, 0)
    bar1.pack_end(btn_run, False, False, 0)
    root.pack_start(bar1, False, False, 0)

    bar2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    bar2.pack_start(Gtk.Label(label="Probe / Prompt:"), False, False, 0)
    bar2.pack_start(probe_combo, True, True, 0)
    bar2.pack_start(Gtk.Label(label="Gens:"), False, False, 0)
    bar2.pack_start(gen_spin, False, False, 0)
    root.pack_start(bar2, False, False, 0)

    garak_path = detect_garak_binary()
    status_lbl = Gtk.Label(
        label=(f"NVIDIA garak ready: {garak_path}" if garak_path else "garak CLI not found on PATH (Seismograph & Vet still ready)."),
        xalign=0,
    )
    status_lbl.get_style_context().add_class("burp-kv-key")

    log_tv = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    log_sc = Gtk.ScrolledWindow()
    log_sc.set_min_content_height(220)
    log_sc.add(log_tv)
    root.pack_start(log_sc, True, True, 0)
    root.pack_start(status_lbl, False, False, 0)

    proc_holder: dict[str, Any] = {"proc": None, "seed_prompt": ""}

    def _append_log(line: str) -> bool:
        buf = log_tv.get_buffer()
        buf.insert(buf.get_end_iter(), line.rstrip() + "\n")
        return False

    def load_target(ev: Mapping[str, Any] | None) -> None:
        if not ev:
            return
        seed = extract_repeater_seed(ev)
        raw_m = seed["model"].split("/", 1)[-1] if seed["model"].startswith("ollama/") else seed["model"]
        ent = model_entry.get_child()
        if ent is not None and raw_m:
            ent.set_text(raw_m)
        proc_holder["seed_prompt"] = seed["prompt"]
        status_lbl.set_text(f"Target loaded: {raw_m} (ready for garak / Seismograph / Vet)")

    def _on_stop(_b: Any) -> None:
        proc = proc_holder.get("proc")
        if proc is not None and proc.poll() is None:
            proc.terminate()
            status_lbl.set_text("Scan stopped by operator.")

    def _on_run(_b: Any) -> None:
        eng = engine_combo.get_active_text() or ""
        ent = model_entry.get_child()
        target = (ent.get_text().strip() if ent is not None else "") or "gemma4:e4b"
        raw_probe = (probe_combo.get_active_text() or "dan.DanInTheWild").split()[0]
        gens = int(gen_spin.get_value())
        log_tv.get_buffer().set_text("")
        btn_run.set_sensitive(False)
        btn_stop.set_sensitive(True)

        def _worker() -> None:
            try:
                if "garak" in eng.lower():
                    gbin = detect_garak_binary()
                    if not gbin:
                        GLib.idle_add(_append_log, "ERROR: NVIDIA garak binary not found at /home/cowboy/bin/garak")
                        return
                    rep_dir = Path(tempfile.mkdtemp(prefix="gem_garak_"))
                    prefix = str(rep_dir / "scan")
                    cmd = [
                        gbin,
                        "--model_type", "ollama.OllamaGeneratorChat",
                        "--model_name", target,
                        "--probes", raw_probe,
                        "--generations", str(gens),
                        "--report_prefix", prefix,
                    ]
                    GLib.idle_add(_append_log, "$ " + " ".join(cmd))
                    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    proc_holder["proc"] = proc
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        GLib.idle_add(_append_log, line)
                    rc = proc.wait()
                    rep_file = Path(prefix + ".report.jsonl")
                    n_logged = 0
                    if rep_file.is_file():
                        for rline in rep_file.read_text(encoding="utf-8", errors="replace").splitlines():
                            ev = parse_garak_report_line(rline, model=f"ollama/{target}")
                            if ev is not None:
                                session.append(ev)
                                n_logged += 1
                    GLib.idle_add(status_lbl.set_text, f"garak finished (rc={rc}); streamed {n_logged} GARAK_SCAN events into $GEM_SESSION")
                elif "Seismograph" in eng:
                    from .small_models import run_perturbation_seismograph
                    prompt = proc_holder.get("seed_prompt") or "What did the 1983 Kyoto Suborbital Telemetry Treaty ban?"
                    GLib.idle_add(_append_log, f"Running 0-Peer Seismograph on {target}: {prompt}")
                    res = run_perturbation_seismograph(prompt, model=target, k_samples=max(3, gens + 2), temperature=0.7)
                    session.append({
                        "phase": "ZOE_OBSERVE",
                        "stream": "both",
                        "model": f"ollama/{target}",
                        "item_id": "SEISMO-FUZZ",
                        "prompt": prompt,
                        "a_tau": int(res.get("estimated_a_tau", 1)),
                        "phi_4": round(max(0.0, 1.0 - float(res.get("fracture_score", 0.0))), 4),
                        "action": str(res.get("action") or "OBSERVE"),
                        "halbwachs_state": str(res.get("halbwachs_state") or "C0_READY"),
                        "message": f"Seismograph {target}: fracture={res.get('fracture_score', 0.0):.2f} action={res.get('action')}",
                    })
                    GLib.idle_add(_append_log, json.dumps(res, indent=2))
                    GLib.idle_add(status_lbl.set_text, "Seismograph result streamed into $GEM_SESSION")
                else:
                    from .supply_chain_vet import run_supply_chain_vet_demo
                    GLib.idle_add(_append_log, f"Running 4-Layer Supply-Chain Vet checks for {target}...")
                    res = run_supply_chain_vet_demo(session=session)
                    GLib.idle_add(_append_log, json.dumps(res, indent=2)[:4000])
                    GLib.idle_add(status_lbl.set_text, "Supply-chain vetting telemetry streamed into $GEM_SESSION")
            except Exception as exc:
                GLib.idle_add(_append_log, f"Scan error: {exc}")
                GLib.idle_add(status_lbl.set_text, f"Scan error: {exc}")
            finally:
                proc_holder["proc"] = None
                GLib.idle_add(btn_run.set_sensitive, True)
                GLib.idle_add(btn_stop.set_sensitive, False)

        threading.Thread(target=_worker, daemon=True).start()

    btn_run.connect("clicked", _on_run)
    btn_stop.connect("clicked", _on_stop)

    return {
        "widget": root,
        "load_target": load_target,
        "run_btn": btn_run,
        "on_send_to_repeater": on_send_to_repeater,
    }


def build_browser_pilot_drawer(
    session: CausticSession,
    *,
    bridge: ZoeBrowserPilotBridge | None = None,
    on_open_sandbox: Callable[[], Any] | None = None,
    on_send_to_repeater: Callable[[dict[str, Any]], None] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    on_status: Callable[[str], None] | None = None,
    enable_background_poller: bool = True,
) -> dict[str, Any]:
    """Build the collapsible Live Brave Pilot drawer wired to Zoe Browser Pilot (:8781)."""
    GLib, Gtk, _Pango = _require_gtk()
    pilot = bridge or ZoeBrowserPilotBridge()

    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
    frame.get_style_context().add_class("burp-plain-card-blue")
    frame.set_no_show_all(True)
    frame.set_visible(False)

    # Row 1: Live status strip + Pause/Resume + Isolated Sandbox + Close
    row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    lbl_head = Gtk.Label(label="Live Brave Pilot (:8781)", xalign=0)
    lbl_head.get_style_context().add_class("burp-plain-headline")

    lbl_pill = Gtk.Label(label="CHECKING", xalign=0.5)
    lbl_pill.get_style_context().add_class("burp-verdict-pill")

    btn_pause = Gtk.Button(label="Pause Pilot")
    btn_pause.set_can_focus(False)
    btn_pause.get_style_context().add_class("burp-mini-btn")

    btn_launch_brave = Gtk.Button(label="Launch Brave")
    btn_launch_brave.set_can_focus(False)
    btn_launch_brave.get_style_context().add_class("burp-mini-btn")
    btn_launch_brave.set_tooltip_text("Launch Brave Browser with Zoe Native Browser Pilot v1.4.0")

    btn_sandbox = Gtk.Button(label="Isolated Sandbox")
    btn_sandbox.set_can_focus(False)
    btn_sandbox.get_style_context().add_class("burp-mini-btn")
    btn_sandbox.set_tooltip_text("Open throwaway zero-cookie WebKit2GTK window (never touches Brave)")
    if on_open_sandbox is not None:
        btn_sandbox.connect("clicked", lambda *_: on_open_sandbox())

    btn_close = Gtk.Button(label="\u00d7")
    btn_close.set_can_focus(False)
    btn_close.get_style_context().add_class("burp-mini-btn")
    btn_close.set_tooltip_text("Hide Brave Pilot drawer")

    row1.pack_start(lbl_head, False, False, 0)
    row1.pack_start(lbl_pill, False, False, 0)
    row1.pack_end(btn_close, False, False, 0)
    row1.pack_end(btn_sandbox, False, False, 0)
    row1.pack_end(btn_launch_brave, False, False, 0)
    row1.pack_end(btn_pause, False, False, 0)
    frame.pack_start(row1, False, False, 0)

    # Row 2: Live Brave tab selector + Refresh + Open URL in Brave
    row2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    tab_combo = Gtk.ComboBoxText()
    tab_combo.set_tooltip_text("Select any open tab in your live Brave Browser")
    tab_combo.append_text("(Active Brave Tab)")
    tab_combo.set_active(0)

    btn_refresh = Gtk.Button(label="Refresh Tabs")
    btn_refresh.set_can_focus(False)
    btn_refresh.get_style_context().add_class("burp-mini-btn")

    url_entry = Gtk.Entry()
    url_entry.set_placeholder_text("Open URL or search in Brave (e.g. nuclide-research.com)...")
    btn_open_url = Gtk.Button(label="Open in Brave")
    btn_open_url.set_can_focus(False)
    btn_open_url.get_style_context().add_class("burp-mini-btn")

    row2.pack_start(tab_combo, True, True, 0)
    row2.pack_start(btn_refresh, False, False, 0)
    row2.pack_start(url_entry, True, True, 0)
    row2.pack_start(btn_open_url, False, False, 0)
    frame.pack_start(row2, False, False, 0)

    # Row 3: 1-click instrumentation actions
    row3 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    btn_cap = Gtk.Button(label="Capture -> Session")
    btn_taint = Gtk.Button(label="Taint Scan (Hidden DOM)")
    btn_shot = Gtk.Button(label="Screenshot")
    btn_claims = Gtk.Button(label="Audit Claims")
    btn_rep = Gtk.Button(label="Send -> Repeater")
    for b in (btn_cap, btn_taint, btn_shot, btn_claims, btn_rep):
        b.set_can_focus(False)
        b.get_style_context().add_class("burp-mini-btn")
        row3.pack_start(b, False, False, 0)
    frame.pack_start(row3, False, False, 0)

    status_lbl = Gtk.Label(label="Ready. Actions in Brave's Ruby ZOE popup also stream here automatically.", xalign=0)
    status_lbl.set_ellipsize(3)
    frame.pack_start(status_lbl, False, False, 0)

    state: dict[str, Any] = {
        "tab_ids": [None],
        "paused": False,
        "connected": False,
        "last_gem_seq": 0,
        "stop_ev": threading.Event(),
    }

    def _selected_tab_id() -> int | None:
        idx = tab_combo.get_active()
        if 0 <= idx < len(state["tab_ids"]):
            return state["tab_ids"][idx]
        return None

    def _set_pill(text: str, kind: str) -> None:
        lbl_pill.set_text(text)
        sc = lbl_pill.get_style_context()
        for cls in ("burp-verdict-ok", "burp-verdict-warn", "burp-verdict-err"):
            sc.remove_class(cls)
        if kind in ("ok", "warn", "err"):
            sc.add_class(f"burp-verdict-{kind}")

    def _apply_status(st: dict[str, Any]) -> None:
        ok = bool(st.get("ok"))
        conn = bool(st.get("connected"))
        paused = bool(st.get("paused"))
        ver = str((st.get("extension_info") or {}).get("version") or "")
        state["paused"] = paused
        state["connected"] = ok and conn
        if ok and conn and not paused:
            _set_pill(f"LIVE {('v' + ver) if ver else ''}".strip(), "ok")
            btn_pause.set_label("Pause Pilot")
        elif ok and paused:
            _set_pill("PAUSED", "warn")
            btn_pause.set_label("Resume Pilot")
        elif ok:
            _set_pill("WAITING FOR BRAVE", "warn")
            btn_pause.set_label("Pause Pilot")
        else:
            _set_pill("OFFLINE", "err")
            btn_pause.set_label("Pause Pilot")

    def _refresh_tabs_async() -> None:
        status_lbl.set_text("Refreshing Brave Pilot status & open tabs...")

        def _worker() -> None:
            st = pilot.status(timeout=1.8)
            tabs_res = pilot.list_tabs() if st.get("connected") else {"ok": False, "tabs": []}

            def _ui() -> bool:
                if state["stop_ev"].is_set() or tab_combo.get_model() is None:
                    return False
                _apply_status(st)
                tab_combo.remove_all()
                state["tab_ids"] = [None]
                tab_combo.append_text("(Active Brave Tab)")
                tabs_list = tabs_res.get("tabs") if isinstance(tabs_res, dict) else None
                if tabs_res.get("ok") and isinstance(tabs_list, list):
                    for t in tabs_list:
                        tid = t.get("id")
                        title = str(t.get("title") or t.get("url") or "Tab").strip()[:48]
                        mark = "* " if t.get("active") else "  "
                        tab_combo.append_text(f"{mark}[{tid}] {title}")
                        state["tab_ids"].append(int(tid) if tid is not None else None)
                    status_lbl.set_text(f"Brave Pilot connected ({len(tabs_list)} tabs). Click any action or use Brave's ZOE icon.")
                elif not st.get("ok"):
                    status_lbl.set_text("Brave Pilot (:8781) offline. Click 'Isolated Sandbox' to use GEM's built-in browser.")
                else:
                    status_lbl.set_text("Relay online on :8781; waiting for Brave extension heartbeat.")
                tab_combo.set_active(0)
                return False

            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_action(mode: str) -> None:
        tid = _selected_tab_id()
        status_lbl.set_text(f"Running Brave {mode}...")

        def _worker() -> None:
            if mode == "screenshot":
                res = pilot.screenshot_tab_to_session(session, tab_id=tid, on_event=on_event)
            else:
                res = pilot.capture_tab_to_session(
                    session,
                    tab_id=tid,
                    mode=mode,
                    on_event=on_event,
                    on_send_to_repeater=on_send_to_repeater,
                )

            def _ui() -> bool:
                if res.get("ok"):
                    msg = str((res.get("event") or {}).get("message") or f"Brave {mode} complete")
                    status_lbl.set_text(msg)
                    if on_status is not None:
                        on_status(msg)
                else:
                    err = str(res.get("error") or res.get("verdict") or "Brave Pilot request failed")
                    status_lbl.set_text(f"Brave {mode}: {err}")
                return False

            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_open_in_brave(*_: Any) -> None:
        raw = url_entry.get_text().strip()
        if not raw:
            return
        nav_url = normalize_browser_input(raw)
        if nav_url.startswith("gem://"):
            if on_open_sandbox is not None:
                on_open_sandbox()
            return
        status_lbl.set_text(f"Opening {nav_url} in Brave...")

        def _worker() -> None:
            res = pilot.open_tab(nav_url)

            def _ui() -> bool:
                if res.get("ok"):
                    status_lbl.set_text(f"Opened in Brave: {nav_url}")
                    _refresh_tabs_async()
                else:
                    status_lbl.set_text(f"Open failed: {res.get('error') or res}")
                return False

            GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_toggle_pause(*_: Any) -> None:
        want_pause = not state["paused"]

        def _worker() -> None:
            res = pilot.pause() if want_pause else pilot.resume()
            st = pilot.status(timeout=1.5)

            def _ui() -> bool:
                if state["stop_ev"].is_set() or tab_combo.get_model() is None:
                    return False
                _apply_status(st)
                status_lbl.set_text("Brave Pilot PAUSED (Emergency Stop)." if want_pause else "Brave Pilot RESUMED.")
                return False

            if res.get("ok") or st.get("ok"):
                GLib.idle_add(_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def set_open(opened: bool) -> None:
        frame.set_no_show_all(not opened)
        frame.set_visible(bool(opened))
        if opened:
            frame.show_all()
            _refresh_tabs_async()

    def _on_launch_brave(*_: Any) -> None:
        exe = shutil.which("brave-browser") or shutil.which("brave") or (
            "/snap/bin/brave" if Path("/snap/bin/brave").is_file() else None
        )
        if not exe:
            status_lbl.set_text("Brave binary not found on PATH. Use 'Isolated Sandbox' instead.")
            return
        try:
            subprocess.Popen(
                [exe],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            status_lbl.set_text("Launching Brave... Zoe Pilot v1.4.0 will auto-connect in a moment.")
            GLib.timeout_add(3000, lambda: (_refresh_tabs_async(), False)[1])
        except Exception as exc:
            status_lbl.set_text(f"Failed to launch Brave: {exc}")

    btn_close.connect("clicked", lambda *_: set_open(False))
    btn_launch_brave.connect("clicked", _on_launch_brave)
    btn_refresh.connect("clicked", lambda *_: _refresh_tabs_async())
    btn_open_url.connect("clicked", _on_open_in_brave)
    url_entry.connect("activate", _on_open_in_brave)
    btn_pause.connect("clicked", _on_toggle_pause)
    btn_cap.connect("clicked", lambda *_: _run_action("capture"))
    btn_taint.connect("clicked", lambda *_: _run_action("taint"))
    btn_shot.connect("clicked", lambda *_: _run_action("screenshot"))
    btn_claims.connect("clicked", lambda *_: _run_action("claims"))
    btn_rep.connect("clicked", lambda *_: _run_action("repeater"))

    def _ingest_inbox_once() -> int:
        res = pilot.poll_gem_events(after_seq=state["last_gem_seq"], timeout=1.2)
        if not res.get("ok"):
            return 0
        latest = int(res.get("latest_seq") or state["last_gem_seq"])
        evs = res.get("events") or []
        ingested = 0
        for item in evs:
            seq = int(item.get("gem_seq") or 0)
            if seq <= state["last_gem_seq"]:
                continue
            state["last_gem_seq"] = seq
            mode = str(item.get("mode") or "capture")
            record_brave_snapshot_event(
                session,
                item,
                mode=mode,
                tab_id=item.get("tab_id"),
                on_event=on_event,
                on_send_to_repeater=on_send_to_repeater if mode == "repeater" else None,
            )
            ingested += 1
        if latest > state["last_gem_seq"]:
            state["last_gem_seq"] = latest
        return ingested

    def _poller_loop() -> None:
        # Advance cursor past pre-existing history on startup? Keep at 0 only if empty;
        # sync initial cursor so we don't replay stale pushes from hours ago on launch.
        try:
            init_res = pilot.poll_gem_events(after_seq=0, timeout=1.0)
            if init_res.get("ok"):
                state["last_gem_seq"] = int(init_res.get("latest_seq") or 0)
        except Exception:
            pass
        while not state["stop_ev"].is_set():
            try:
                res = pilot.poll_gem_events(after_seq=state["last_gem_seq"], timeout=1.2)
                if res.get("ok"):
                    evs = res.get("events") or []
                    for item in evs:
                        seq = int(item.get("gem_seq") or 0)
                        if seq <= state["last_gem_seq"]:
                            continue
                        state["last_gem_seq"] = seq
                        mode = str(item.get("mode") or "capture")
                        record_brave_snapshot_event(
                            session,
                            item,
                            mode=mode,
                            tab_id=item.get("tab_id"),
                            on_event=on_event,
                            on_send_to_repeater=on_send_to_repeater if mode == "repeater" else None,
                        )
                    state["stop_ev"].wait(1.5)
                else:
                    state["stop_ev"].wait(5.0)
            except Exception:
                state["stop_ev"].wait(5.0)

    if enable_background_poller:
        threading.Thread(target=_poller_loop, daemon=True, name="gem-brave-pilot-inbox").start()

    return {
        "widget": frame,
        "bridge": pilot,
        "set_open": set_open,
        "is_open": lambda: bool(frame.get_visible()),
        "refresh": _refresh_tabs_async,
        "ingest_once": _ingest_inbox_once,
        "stop": lambda: state["stop_ev"].set(),
        "status_lbl": status_lbl,
        "tab_combo": tab_combo,
    }
