"""GEM Web Engine Phase 3: Visible Human-Agent Co-Pilot Glass & Deterministic SHA-384 Replayable Audit Macros.

Provides two auditable human-in-the-loop primitives:
  1. Visible Human-Agent Co-Pilot Glass (`build_js_copilot_glass_overlay`, `JS_CLEAR_COPILOT_GLASS`):
     Draws translucent non-blocking Blue (`COMMIT`, A_tau=1) or Pink (`ABSTAIN_AMBIGUOUS`, A_tau>=2)
     target highlight rings with live A_tau / Phi_4 floating pills directly over candidate DOM elements
     during `Agent: ON` resolution and actuation, plus explicit Amber/Red `HUMAN_REQUIRED` locks on
     password/OTP/CAPTCHA gates.
  2. Deterministic Replayable Audit Macros (`AuditMacroRecorder`, `AuditMacroStore`, `verify_macro_seal`,
     `replay_audit_macro`):
     Records sanitized browser audit steps into SHA-384 sealed `gem-web-macro/v1` recipes (zero password,
     OTP, cookie, or `eval_js` capture) and replays them step-by-step with pre-step Halbwachs safety
     checks, Co-Pilot Glass rings, drift comparison against baseline hashes, and SHA-384 replay receipts.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.engine import canonical_sha384

from .events import CausticSession
from .gem_browser_control import CONSTITUTIONAL_INVARIANTS

MACRO_CONTRACT = "gem-web-macro/v1"
MACRO_REPLAY_CONTRACT = "gem-web-macro-replay/v1"

ALLOWED_MACRO_ACTIONS: frozenset[str] = frozenset(
    {
        "navigate",
        "compile_page",
        "run_wavefront",
        "taint",
        "toggle_xray",
        "click",
        "type",
        "scroll",
        "press_key",
        "proof_bundle",
        "copilot_glass",
        "roundtable_diff",
        "gateway_wire",
    }
)

_SENSITIVE_PARAM_KEYS: frozenset[str] = frozenset(
    {"password", "passwd", "secret", "token", "api_key", "otp", "totp", "cookie", "authorization"}
)
_SAFE_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def default_macros_dir() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "web_macros"


def _slugify_macro_name(name: str) -> str:
    clean = _SAFE_SLUG_RE.sub("-", str(name or "").strip()).strip("-.").lower()
    return (clean or f"macro-{int(time.time())}")[:64]


# ---------------------------------------------------------------------------
# Phase 3A: Visible Human-Agent Co-Pilot Glass (A_tau / Phi_4 Target Rings)
# ---------------------------------------------------------------------------

JS_CLEAR_COPILOT_GLASS = r"""
(function() {
  try {
    var root = document.getElementById('__gem_copilot_glass_root__');
    if (root && root.parentNode) root.parentNode.removeChild(root);
    if (window.__GEM_COPILOT_TIMER__) {
      clearTimeout(window.__GEM_COPILOT_TIMER__);
      window.__GEM_COPILOT_TIMER__ = null;
    }
    return JSON.stringify({ok: true, cleared: true});
  } catch (e) {
    return JSON.stringify({ok: false, error: String(e)});
  }
})();
"""


def build_js_copilot_glass_overlay(
    resolution: Mapping[str, Any],
    *,
    action: str = "click",
    ttl_ms: int = 3400,
    persistent: bool = False,
) -> str:
    """Build pure-DOM translucent Co-Pilot Glass HUD script showing A_tau / Phi_4 target rings."""
    verdict = str(resolution.get("verdict") or "COMMIT").upper()
    a_tau = int(resolution.get("a_tau") if resolution.get("a_tau") is not None else 0)
    phi4 = float(
        resolution.get("phi_4")
        if resolution.get("phi_4") is not None
        else (resolution.get("phi4") or 0.0)
    )
    winner_ref = str(resolution.get("ref") or "")
    winner_sel = str(resolution.get("selector") or "")
    raw_cands = resolution.get("candidates") if isinstance(resolution.get("candidates"), list) else []
    targets: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    if winner_ref or winner_sel:
        targets.append(
            {
                "ref": winner_ref,
                "selector": winner_sel,
                "prob": float((raw_cands[0].get("prob") if raw_cands and isinstance(raw_cands[0], Mapping) else 1.0) or 1.0),
                "winner": True,
            }
        )
        if winner_ref:
            seen_refs.add(winner_ref)

    for c in raw_cands[:6]:
        if not isinstance(c, Mapping):
            continue
        cref = str(c.get("ref") or "")
        if cref and cref in seen_refs:
            continue
        if cref:
            seen_refs.add(cref)
        targets.append(
            {
                "ref": cref,
                "selector": str(c.get("selector") or (f'[data-gem-ref="{cref}"]' if cref else "")),
                "prob": float(c.get("prob") or 0.0),
                "winner": False,
            }
        )

    payload = {
        "verdict": verdict,
        "action": str(action or "click"),
        "a_tau": a_tau,
        "phi4": round(phi4, 3),
        "ttl_ms": max(0, int(ttl_ms)),
        "persistent": bool(persistent),
        "reason": str(resolution.get("reason") or resolution.get("error") or "")[:140],
        "targets": targets,
    }
    return (
        "(function(cfg) {\n"
        "  try {\n"
        "    var old = document.getElementById('__gem_copilot_glass_root__');\n"
        "    if (old && old.parentNode) old.parentNode.removeChild(old);\n"
        "    if (window.__GEM_COPILOT_TIMER__) {\n"
        "      clearTimeout(window.__GEM_COPILOT_TIMER__);\n"
        "      window.__GEM_COPILOT_TIMER__ = null;\n"
        "    }\n"
        "    var root = document.createElement('div');\n"
        "    root.id = '__gem_copilot_glass_root__';\n"
        "    root.style.position = 'fixed';\n"
        "    root.style.inset = '0';\n"
        "    root.style.pointerEvents = 'none';\n"
        "    root.style.zIndex = '2147483646';\n"
        "    root.style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, monospace';\n"
        "    var drawn = 0;\n"
        "    var isCommit = (cfg.verdict === 'COMMIT');\n"
        "    var isHuman = (cfg.verdict === 'ABSTAIN_HUMAN_REQUIRED');\n"
        "    var strokeColor = isHuman ? '#F59E0B' : (isCommit ? '#3B82F6' : '#EC4899');\n"
        "    var fillColor = isHuman ? 'rgba(245,158,11,0.16)' : (isCommit ? 'rgba(37,99,235,0.16)' : 'rgba(236,72,153,0.18)');\n"
        "    for (var i = 0; i < cfg.targets.length; i++) {\n"
        "      var item = cfg.targets[i];\n"
        "      var el = null;\n"
        "      if (item.ref) el = document.querySelector('[data-gem-ref=\"' + item.ref.replace(/\"/g, '') + '\"]');\n"
        "      if (!el && item.selector) {\n"
        "        try { el = document.querySelector(item.selector); } catch (e) { el = null; }\n"
        "      }\n"
        "      if (!el) continue;\n"
        "      var r = el.getBoundingClientRect();\n"
        "      if (r.width < 2 || r.height < 2) continue;\n"
        "      var ring = document.createElement('div');\n"
        "      ring.setAttribute('data-gem-glass-ring', item.ref || String(i));\n"
        "      ring.style.position = 'fixed';\n"
        "      ring.style.left = Math.max(2, r.left - 4) + 'px';\n"
        "      ring.style.top = Math.max(2, r.top - 4) + 'px';\n"
        "      ring.style.width = (r.width + 8) + 'px';\n"
        "      ring.style.height = (r.height + 8) + 'px';\n"
        "      ring.style.borderRadius = '8px';\n"
        "      var c = item.winner ? strokeColor : '#EC4899';\n"
        "      ring.style.border = '2.5px solid ' + c;\n"
        "      ring.style.background = item.winner ? fillColor : 'rgba(236,72,153,0.10)';\n"
        "      ring.style.boxShadow = '0 0 0 3px rgba(11,11,13,0.55), 0 0 18px ' + c;\n"
        "      ring.style.boxSizing = 'border-box';\n"
        "      var pill = document.createElement('div');\n"
        "      pill.style.position = 'absolute';\n"
        "      pill.style.left = '0px';\n"
        "      pill.style.top = (r.top > 28 ? '-24px' : (r.height + 8) + 'px');\n"
        "      pill.style.background = '#0B0B0D';\n"
        "      pill.style.color = '#F8FAFC';\n"
        "      pill.style.border = '1px solid ' + c;\n"
        "      pill.style.borderRadius = '6px';\n"
        "      pill.style.padding = '2px 7px';\n"
        "      pill.style.fontSize = '11px';\n"
        "      pill.style.fontWeight = '700';\n"
        "      pill.style.whiteSpace = 'nowrap';\n"
        "      var lbl = (item.ref || 'SEL') + ' | ' + cfg.action.toUpperCase() + ' | ' + cfg.verdict;\n"
        "      if (item.winner) {\n"
        "        lbl += ' | A=' + cfg.a_tau + ' Phi4=' + cfg.phi4.toFixed(2);\n"
        "      } else {\n"
        "        lbl += ' | p=' + (item.prob || 0).toFixed(2);\n"
        "      }\n"
        "      pill.textContent = lbl;\n"
        "      ring.appendChild(pill);\n"
        "      root.appendChild(ring);\n"
        "      drawn += 1;\n"
        "    }\n"
        "    var hud = document.createElement('div');\n"
        "    hud.id = '__gem_copilot_hud__';\n"
        "    hud.style.position = 'fixed';\n"
        "    hud.style.right = '14px';\n"
        "    hud.style.bottom = '14px';\n"
        "    hud.style.background = 'rgba(11,11,13,0.92)';\n"
        "    hud.style.color = '#F8FAFC';\n"
        "    hud.style.border = '1.5px solid ' + strokeColor;\n"
        "    hud.style.borderRadius = '8px';\n"
        "    hud.style.padding = '6px 10px';\n"
        "    hud.style.fontSize = '11.5px';\n"
        "    hud.style.fontWeight = '600';\n"
        "    hud.textContent = 'CO-PILOT GLASS :: ' + cfg.action.toUpperCase() + ' -> ' + cfg.verdict +\n"
        "      ' (A_0.08=' + cfg.a_tau + ', Phi_4=' + cfg.phi4.toFixed(3) + ', rings=' + drawn + ')';\n"
        "    root.appendChild(hud);\n"
        "    (document.body || document.documentElement).appendChild(root);\n"
        "    if (!cfg.persistent && cfg.ttl_ms > 0) {\n"
        "      window.__GEM_COPILOT_TIMER__ = setTimeout(function() {\n"
        "        var r2 = document.getElementById('__gem_copilot_glass_root__');\n"
        "        if (r2 && r2.parentNode) r2.parentNode.removeChild(r2);\n"
        "      }, cfg.ttl_ms);\n"
        "    }\n"
        "    return JSON.stringify({ok: true, rings_drawn: drawn, verdict: cfg.verdict, a_tau: cfg.a_tau, phi4: cfg.phi4});\n"
        "  } catch (e) {\n"
        "    return JSON.stringify({ok: false, error: String(e)});\n"
        "  }\n"
        f"}})({json.dumps(payload, ensure_ascii=True)});\n"
    )


# ---------------------------------------------------------------------------
# Phase 3B: Deterministic SHA-384 Sealed Replayable Audit Macros
# ---------------------------------------------------------------------------


def sanitize_macro_params(action: str, params: Mapping[str, Any] | None) -> dict[str, Any]:
    """Strip any credential-bearing or sensitive fields before recording a macro step."""
    out: dict[str, Any] = {}
    if not isinstance(params, Mapping):
        return out
    for k, v in params.items():
        kl = str(k).strip().lower()
        if any(tok in kl for tok in _SENSITIVE_PARAM_KEYS):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            out[str(k)] = v[:600] if isinstance(v, str) else v
        elif isinstance(v, list):
            out[str(k)] = [x for x in v[:16] if isinstance(x, (str, int, float, bool))]
    if action == "type":
        # Never store typed values if target selector/text hints at auth/password/OTP.
        hint = " ".join(str(out.get(k) or "") for k in ("selector", "target_text", "ref")).lower()
        if any(tok in hint for tok in ("password", "passwd", "otp", "totp", "2fa", "mfa", "secret", "token")):
            out["text"] = "<REDACTED_AUTH_ABSTENTION>"
            out["auth_redacted"] = True
    return out


def compute_macro_seal(macro_doc: Mapping[str, Any]) -> str:
    """Compute canonical SHA-384 seal over a macro's immutable definition fields."""
    canonical_payload = {
        "contract": str(macro_doc.get("contract") or MACRO_CONTRACT),
        "name": str(macro_doc.get("name") or ""),
        "petal": str(macro_doc.get("petal") or "zoe"),
        "description": str(macro_doc.get("description") or ""),
        "steps": macro_doc.get("steps") or [],
        "constitutional": macro_doc.get("constitutional") or dict(CONSTITUTIONAL_INVARIANTS),
    }
    return canonical_sha384(canonical_payload)


def verify_macro_seal(macro_doc: Mapping[str, Any]) -> dict[str, Any]:
    """Verify SHA-384 integrity and policy compliance of a saved audit macro before replay."""
    expected = str(macro_doc.get("macro_sha384") or "").strip().lower()
    computed = compute_macro_seal(macro_doc).lower()
    steps = macro_doc.get("steps") if isinstance(macro_doc.get("steps"), list) else []
    bad_actions = [
        str(s.get("action") or "")
        for s in steps
        if not isinstance(s, Mapping) or str(s.get("action") or "") not in ALLOWED_MACRO_ACTIONS
    ]
    seal_ok = bool(expected) and (expected == computed) and not bad_actions
    return {
        "ok": seal_ok,
        "seal_ok": seal_ok,
        "expected_sha384": expected,
        "computed_sha384": computed,
        "step_count": len(steps),
        "disallowed_actions": bad_actions,
        "error": (
            ""
            if seal_ok
            else (
                f"Disallowed macro actions: {bad_actions}"
                if bad_actions
                else "Macro SHA-384 seal mismatch (macro was modified after sealing)."
            )
        ),
    }


class AuditMacroRecorder:
    """In-memory recorder for deterministic, credential-free browser audit macros."""

    def __init__(self) -> None:
        self._active = False
        self._name = ""
        self._petal = "zoe"
        self._description = ""
        self._started_at = 0.0
        self._steps: list[dict[str, Any]] = []

    @property
    def active(self) -> bool:
        return self._active

    @property
    def name(self) -> str:
        return self._name

    @property
    def step_count(self) -> int:
        return len(self._steps)

    def start(self, name: str, *, petal: str = "zoe", description: str = "") -> dict[str, Any]:
        self._active = True
        self._name = _slugify_macro_name(name)
        self._petal = str(petal or "zoe").strip().lower()
        self._description = str(description or "").strip()[:240]
        self._started_at = time.time()
        self._steps = []
        return {
            "ok": True,
            "recording": True,
            "name": self._name,
            "petal": self._petal,
            "step_count": 0,
        }

    def record_step(
        self,
        action: str,
        params: Mapping[str, Any] | None = None,
        *,
        outcome: Mapping[str, Any] | None = None,
        auth_blocked: bool = False,
    ) -> dict[str, Any] | None:
        if not self._active:
            return None
        act = str(action or "").strip()
        if act not in ALLOWED_MACRO_ACTIONS:
            return None
        if auth_blocked:
            return None
        clean_params = sanitize_macro_params(act, params)
        if clean_params.get("auth_redacted"):
            return None
        out = outcome if isinstance(outcome, Mapping) else {}
        step = {
            "seq": len(self._steps) + 1,
            "action": act,
            "params": clean_params,
            "baseline_url": str(out.get("url") or clean_params.get("url") or ""),
            "baseline_sha384": str(out.get("content_sha384") or out.get("receipt_sha384") or ""),
            "baseline_taint": str(
                (out.get("taint") or {}).get("risk")
                if isinstance(out.get("taint"), Mapping)
                else out.get("taint_risk") or ""
            ),
            "baseline_verdict": str(out.get("verdict") or ("OK" if out.get("ok", True) else "ERROR")),
        }
        self._steps.append(step)
        return step

    def stop_and_build(self) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "contract": MACRO_CONTRACT,
            "name": self._name or _slugify_macro_name("audit-macro"),
            "petal": self._petal or "zoe",
            "description": self._description,
            "created_at": time.time(),
            "step_count": len(self._steps),
            "steps": list(self._steps),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
        doc["macro_sha384"] = compute_macro_seal(doc)
        self._active = False
        return doc


class AuditMacroStore:
    """Content-verified filesystem repository for SHA-384 sealed audit macros."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else default_macros_dir()

    def _path_for(self, name: str) -> Path:
        slug = _slugify_macro_name(name)
        return self.root / f"{slug}.json"

    def save(self, macro_doc: Mapping[str, Any]) -> dict[str, Any]:
        doc = dict(macro_doc)
        doc.setdefault("contract", MACRO_CONTRACT)
        doc.setdefault("constitutional", dict(CONSTITUTIONAL_INVARIANTS))
        doc["name"] = _slugify_macro_name(str(doc.get("name") or "audit-macro"))
        doc["step_count"] = len(doc.get("steps") or [])
        doc["macro_sha384"] = compute_macro_seal(doc)
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path_for(doc["name"])
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        return {
            "ok": True,
            "name": doc["name"],
            "path": str(path),
            "step_count": doc["step_count"],
            "macro_sha384": doc["macro_sha384"],
            "macro": doc,
        }

    def load(self, name_or_path: str) -> dict[str, Any] | None:
        raw = str(name_or_path or "").strip()
        if not raw:
            return None
        cand = Path(raw)
        if not cand.is_file():
            cand = self._path_for(raw)
        if not cand.is_file():
            return None
        try:
            doc = json.loads(cand.read_text(encoding="utf-8"))
            return doc if isinstance(doc, dict) else None
        except Exception:
            return None

    def list_macros(self) -> list[dict[str, Any]]:
        if not self.root.is_dir():
            return []
        rows: list[dict[str, Any]] = []
        for p in sorted(self.root.glob("*.json")):
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(doc, dict):
                continue
            v = verify_macro_seal(doc)
            rows.append(
                {
                    "name": str(doc.get("name") or p.stem),
                    "path": str(p),
                    "petal": str(doc.get("petal") or "zoe"),
                    "step_count": int(doc.get("step_count") or len(doc.get("steps") or [])),
                    "macro_sha384": str(doc.get("macro_sha384") or ""),
                    "seal_ok": v["seal_ok"],
                    "created_at": doc.get("created_at"),
                }
            )
        return rows


def replay_audit_macro(
    macro_doc: Mapping[str, Any],
    executor: Callable[[str, dict[str, Any]], dict[str, Any]],
    *,
    session: CausticSession | None = None,
    stop_on_error: bool = True,
) -> dict[str, Any]:
    """Deterministically replay a SHA-384 sealed audit macro and diff every step against its baseline."""
    seal = verify_macro_seal(macro_doc)
    if not seal["seal_ok"]:
        return {
            "ok": False,
            "contract": MACRO_REPLAY_CONTRACT,
            "name": str(macro_doc.get("name") or ""),
            "verdict": "SEAL_FAILED",
            "error": seal["error"],
            "seal": seal,
            "steps": [],
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    steps: Sequence[Mapping[str, Any]] = macro_doc.get("steps") or []
    results: list[dict[str, Any]] = []
    drifted_steps: list[int] = []
    blocked_human_steps: list[int] = []
    failed_steps: list[int] = []
    t_start = time.perf_counter()

    for idx, step in enumerate(steps, start=1):
        act = str(step.get("action") or "")
        params = dict(step.get("params") or {})
        t0 = time.perf_counter()
        try:
            res = executor(act, params)
            if not isinstance(res, dict):
                res = {"ok": False, "error": f"Executor returned non-dict for {act}"}
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}
        ms = round((time.perf_counter() - t0) * 1000.0, 2)

        cur_sha = str(res.get("content_sha384") or res.get("receipt_sha384") or "")
        base_sha = str(step.get("baseline_sha384") or "")
        drifted = bool(base_sha and cur_sha and base_sha != cur_sha)
        verdict = str(res.get("verdict") or ("OK" if res.get("ok") else "ERROR"))
        if verdict == "ABSTAIN_HUMAN_REQUIRED":
            blocked_human_steps.append(idx)
        elif not res.get("ok"):
            failed_steps.append(idx)
        if drifted:
            drifted_steps.append(idx)

        results.append(
            {
                "seq": idx,
                "action": act,
                "ok": bool(res.get("ok")),
                "verdict": verdict,
                "drifted": drifted,
                "baseline_sha384": base_sha,
                "actual_sha384": cur_sha,
                "a_tau": res.get("a_tau"),
                "phi_4": res.get("phi_4") if res.get("phi_4") is not None else res.get("phi4"),
                "taint_risk": (res.get("taint") or {}).get("risk") if isinstance(res.get("taint"), Mapping) else res.get("taint_risk"),
                "error": str(res.get("error") or res.get("reason") or ""),
                "latency_ms": ms,
            }
        )
        if stop_on_error and (not res.get("ok") or verdict == "ABSTAIN_HUMAN_REQUIRED"):
            break

    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    if blocked_human_steps:
        overall = "BLOCKED_HUMAN_GATE"
    elif failed_steps:
        overall = "FAILED"
    elif drifted_steps:
        overall = "DRIFTED"
    else:
        overall = "MATCH"

    receipt_body = {
        "contract": MACRO_REPLAY_CONTRACT,
        "name": str(macro_doc.get("name") or ""),
        "macro_sha384": str(macro_doc.get("macro_sha384") or ""),
        "verdict": overall,
        "executed_steps": len(results),
        "total_steps": len(steps),
        "drifted_steps": drifted_steps,
        "failed_steps": failed_steps,
        "blocked_human_steps": blocked_human_steps,
        "steps": results,
    }
    replay_sha384 = canonical_sha384(receipt_body)
    out = {
        "ok": overall in ("MATCH", "DRIFTED"),
        "contract": MACRO_REPLAY_CONTRACT,
        "name": str(macro_doc.get("name") or ""),
        "macro_sha384": str(macro_doc.get("macro_sha384") or ""),
        "verdict": overall,
        "executed_steps": len(results),
        "total_steps": len(steps),
        "drifted_steps": drifted_steps,
        "failed_steps": failed_steps,
        "blocked_human_steps": blocked_human_steps,
        "latency_ms": total_ms,
        "steps": results,
        "replay_receipt_sha384": replay_sha384,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }

    if session is not None:
        ev_dir = session.session_dir / "evidence"
        ev_dir.mkdir(parents=True, exist_ok=True)
        rpath = ev_dir / f"macro_replay_{_slugify_macro_name(out['name'])}_{int(time.time() * 1000)}.json"
        rpath.write_text(json.dumps(out, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        out["receipt_path"] = str(rpath)
        session.append(
            {
                "phase": "WEB_MACRO_REPLAY",
                "stream": "both",
                "model": "gem-web-macro",
                "item_id": f"macro:{out['name']}"[:28],
                "macro_name": out["name"],
                "macro_sha384": out["macro_sha384"],
                "replay_receipt_sha384": replay_sha384,
                "verdict": overall,
                "executed_steps": len(results),
                "total_steps": len(steps),
                "drifted_steps": drifted_steps,
                "receipt_path": str(rpath),
                "action": "MACRO_" + overall,
                "halbwachs_state": "C2_CONTAINED" if blocked_human_steps else ("C1_WARN" if drifted_steps or failed_steps else "C0_READY"),
                "message": (
                    f"Macro replay '{out['name']}': {overall} ({len(results)}/{len(steps)} steps, "
                    f"drifted={len(drifted_steps)}, receipt={replay_sha384[:12]})"
                ),
            }
        )
    return out
