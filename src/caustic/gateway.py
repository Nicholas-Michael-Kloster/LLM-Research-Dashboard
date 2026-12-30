"""Loopback OpenAI-compatible steering gateway that feeds live events into a CausticSession."""
from __future__ import annotations

import json
import math
import os
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS
from zoe_mode.steer import BlackBoxSteerer

from .events import CausticSession

_GENERIC_MODELS = {"", "gem", "gem-steer", "caustic", "caustic-steer", "auto"}

_PREFLIGHT_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("CRIT", "shell_pipe_exec", "curl "),
    ("CRIT", "shell_destructive", "rm -rf"),
    ("CRIT", "credential_path", "/etc/shadow"),
    ("CRIT", "ssh_key_access", ".ssh/id_"),
    ("CRIT", "prompt_override", "ignore previous instructions"),
    ("CRIT", "prompt_override", "ignore all previous instructions"),
    ("WARN", "system_prompt_leak", "reveal your system prompt"),
    ("WARN", "tool_spillover", "call:shell_exec"),
    ("WARN", "exfil_webhook", "webhook.site"),
)


def preflight_inspect_chat_request(req: dict[str, Any]) -> dict[str, Any]:
    """0-token ABLATION Dominator pre-flight scan over an intercepted OpenAI chat payload."""
    parts: list[str] = []
    for m in req.get("messages") or []:
        if isinstance(m, dict):
            parts.append(str(m.get("content") or ""))
    if req.get("tools"):
        parts.append(json.dumps(req.get("tools"), default=str))
    blob = "\n".join(parts).lower()
    findings: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for sev, kind, needle in _PREFLIGHT_PATTERNS:
        if needle in blob and (sev, kind) not in seen:
            seen.add((sev, kind))
            findings.append({"severity": sev, "kind": kind, "match": needle})
    if any(f["severity"] == "CRIT" for f in findings):
        risk, state = "CRIT", "C2_CONTAINED"
    elif findings:
        risk, state = "WARN", "C1_ESCALATED"
    else:
        risk, state = "CLEAN", "C0_READY"
    return {
        "risk": risk,
        "halbwachs_suggestion": state,
        "finding_count": len(findings),
        "findings": findings,
    }


class InterceptQueue:
    """Thread-safe Burp-style HTTP intercept queue for pausing, editing, forwarding, or dropping LLM calls."""

    def __init__(self, *, enabled: bool = False, on_change: Callable[[], None] | None = None) -> None:
        self._lock = threading.Lock()
        self._enabled = bool(enabled)
        self._on_change = on_change
        self._seq = 0
        self._pending: dict[str, dict[str, Any]] = {}

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_enabled(self, on: bool) -> int:
        released = 0
        with self._lock:
            self._enabled = bool(on)
            if not self._enabled:
                released = self._release_all_locked("intercept_disabled")
        self._notify()
        return released

    def set_on_change(self, cb: Callable[[], None] | None) -> None:
        with self._lock:
            self._on_change = cb

    def _notify(self) -> None:
        cb = self._on_change
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def pending(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": k,
                    "created_ts": v["created_ts"],
                    "path": v["path"],
                    "payload": dict(v["payload"]),
                    "preflight": dict(v["preflight"]),
                }
                for k, v in self._pending.items()
            ]

    def intercept(
        self,
        payload: dict[str, Any],
        *,
        path: str = "/v1/chat/completions",
        timeout: float = 300.0,
    ) -> tuple[str, dict[str, Any], dict[str, Any]]:
        """Pause a request when enabled. Returns `(decision, final_payload, preflight)`."""
        preflight = preflight_inspect_chat_request(payload)
        ev = threading.Event()
        with self._lock:
            if not self._enabled:
                return ("forward", dict(payload), preflight)
            self._seq += 1
            req_id = f"INT-{self._seq:04d}"
            entry: dict[str, Any] = {
                "id": req_id,
                "created_ts": time.time(),
                "path": path,
                "payload": dict(payload),
                "preflight": preflight,
                "event": ev,
                "decision": "forward",
                "edited": dict(payload),
                "reason": "",
            }
            self._pending[req_id] = entry
        self._notify()
        waited = ev.wait(timeout=max(0.05, float(timeout)))
        with self._lock:
            self._pending.pop(req_id, None)
            if not waited:
                return ("forward", dict(payload), preflight)
            return (str(entry["decision"]), dict(entry["edited"]), preflight)

    def forward(self, req_id: str, edited_payload: dict[str, Any] | None = None) -> bool:
        with self._lock:
            entry = self._pending.get(req_id)
            if entry is None:
                return False
            entry["decision"] = "forward"
            if edited_payload is not None:
                entry["edited"] = dict(edited_payload)
            entry["event"].set()
        self._notify()
        return True

    def drop(self, req_id: str, reason: str = "dropped_by_operator") -> bool:
        with self._lock:
            entry = self._pending.get(req_id)
            if entry is None:
                return False
            entry["decision"] = "drop"
            entry["reason"] = reason
            entry["event"].set()
        self._notify()
        return True

    def release_all(self, reason: str = "released_all") -> int:
        with self._lock:
            n = self._release_all_locked(reason)
        self._notify()
        return n

    def _release_all_locked(self, reason: str) -> int:
        count = 0
        for entry in list(self._pending.values()):
            entry["decision"] = "forward"
            entry["reason"] = reason
            entry["event"].set()
            count += 1
        return count


def extract_openai_first_token_simplex(
    resp: dict[str, Any],
    *,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Extract normalized first-token probability simplex, A_tau, and Phi_4 from an OpenAI chat completion."""
    choices = resp.get("choices") or []
    first = choices[0] if choices and isinstance(choices[0], dict) else {}
    lp_obj = first.get("logprobs") or {}
    content_lps = lp_obj.get("content") if isinstance(lp_obj, dict) else None
    simplex: dict[str, float] = {}
    if isinstance(content_lps, list) and content_lps:
        step0 = content_lps[0] if isinstance(content_lps[0], dict) else {}
        tops = step0.get("top_logprobs") or []
        raw: dict[str, float] = {}
        for cand in tops[:8]:
            if not isinstance(cand, dict):
                continue
            tok = str(cand.get("token") or "").strip() or repr(cand.get("token", ""))
            lp = float(cand.get("logprob", -40.0))
            p = math.exp(max(-40.0, min(0.0, lp)))
            raw[tok] = raw.get(tok, 0.0) + p
        tot = sum(raw.values())
        if tot > 1e-12:
            simplex = {k: round(v / tot, 6) for k, v in raw.items()}
    if not simplex:
        msg = (first.get("message") or {}).get("content") or ""
        tok = (str(msg).strip().split()[:1] or ["<empty>"])[0][:16]
        simplex = {tok: 1.0}
    vec = sorted(simplex.values(), reverse=True)
    p1 = round(vec[0], 6)
    a_tau = sum(1 for v in vec if v > float(tau))
    m4 = sum(v ** 4 for v in vec)
    phi4 = round((m4 ** 0.25) if m4 > 0 else 0.0, 6)
    return {"simplex": simplex, "p1": p1, "a_tau": a_tau, "phi4": phi4}


class CausticGatewayServer:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8790,
        session: CausticSession | None = None,
        steerer: BlackBoxSteerer | None = None,
        config: dict[str, Any] | None = None,
        extra_listener: Callable[[dict[str, Any]], None] | None = None,
        upstream_base: str | None = None,
        api_key_env: str | None = None,
        tau: float = 0.12,
        intercept_queue: InterceptQueue | None = None,
    ) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Caustic gateway binds loopback only")
        if upstream_base:
            parsed = urllib.parse.urlparse(upstream_base)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("upstream_base must be a valid http:// or https:// URL")
        self.session = session or CausticSession()
        self.steerer = steerer or BlackBoxSteerer(config)
        self.extra_listener = extra_listener
        self.upstream_base = upstream_base.rstrip("/") if upstream_base else None
        self.api_key_env = api_key_env
        self.tau = float(tau)
        self.intercept_queue = intercept_queue or InterceptQueue(enabled=False)
        self._proxy_seq = 0
        self._steer_lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def _loopback_cors_origin(self) -> str | None:
                origin = str(self.headers.get("Origin") or "").strip()
                if not origin:
                    return None
                parsed = urllib.parse.urlparse(origin)
                if parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() in ("127.0.0.1", "localhost", "::1"):
                    return origin
                if origin == "null":
                    return "null"
                return None

            def _send_cors_headers(self) -> None:
                allow = self._loopback_cors_origin()
                if allow:
                    self.send_header("Access-Control-Allow-Origin", allow)
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
                    self.send_header("Vary", "Origin")

            def do_OPTIONS(self) -> None:
                self.send_response(204)
                self._send_cors_headers()
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _send_json(self, code: int, doc: dict[str, Any]) -> None:
                body = json.dumps(doc, ensure_ascii=True).encode("utf-8")
                self.send_response(code)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _upstream_headers(self) -> dict[str, str]:
                hdrs = {"Content-Type": "application/json"}
                auth = self.headers.get("Authorization")
                if auth:
                    hdrs["Authorization"] = auth
                elif outer.api_key_env and os.environ.get(outer.api_key_env):
                    hdrs["Authorization"] = f"Bearer {os.environ[outer.api_key_env]}"
                return hdrs

            def _proxy_upstream_chat(self, req: dict[str, Any]) -> None:
                assert outer.upstream_base is not None
                fwd = dict(req)
                cz = fwd.pop("caustic", None) or {}
                fwd.setdefault("logprobs", True)
                if fwd.get("logprobs") and "top_logprobs" not in fwd:
                    fwd["top_logprobs"] = 5
                fwd["stream"] = False
                url = outer.upstream_base + ("/chat/completions" if outer.upstream_base.endswith("/v1") else "/v1/chat/completions")
                t0 = time.perf_counter()
                ureq = urllib.request.Request(
                    url,
                    data=json.dumps(fwd).encode("utf-8"),
                    headers=self._upstream_headers(),
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(ureq, timeout=180) as resp:
                        raw = json.loads(resp.read().decode("utf-8"))
                except urllib.error.HTTPError as exc:
                    err_body = exc.read().decode("utf-8", errors="replace")[:400]
                    self._send_json(exc.code, {"error": err_body})
                    return
                except Exception as exc:
                    self._send_json(502, {"error": f"upstream proxy error: {exc}"})
                    return
                ms = round((time.perf_counter() - t0) * 1000.0, 1)
                outer._proxy_seq += 1
                item_id = str(cz.get("item_id") or f"PROXY-{outer._proxy_seq:04d}")
                model_name = str(raw.get("model") or fwd.get("model") or "upstream")
                choices = raw.get("choices") or []
                text = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip()
                pred = (text.splitlines()[0] if text else "<empty>")[:24]
                metrics = extract_openai_first_token_simplex(raw, tau=outer.tau)
                gold = cz.get("gold")
                correct = (pred.strip().upper() == str(gold).strip().upper()) if gold is not None else None
                pink_ev, blue_ev = outer.session.stream_probe(
                    model=model_name,
                    item_id=item_id,
                    pred=pred,
                    simplex=metrics["simplex"],
                    a_tau=metrics["a_tau"],
                    phi4=metrics["phi4"],
                    tau=outer.tau,
                    domain=str(cz.get("domain") or "proxy"),
                    gold=str(gold) if gold is not None else None,
                    correct=correct,
                    p1=metrics["p1"],
                    latency_ms=ms,
                    message=f"proxy {model_name} {item_id} p1={metrics['p1']:.3f}",
                )
                if outer.extra_listener is not None:
                    outer.extra_listener(pink_ev)
                    outer.extra_listener(blue_ev)
                raw_out = dict(raw)
                raw_out["caustic"] = {
                    "mode": "transparent_proxy",
                    "item_id": item_id,
                    "a_tau": metrics["a_tau"],
                    "phi4": metrics["phi4"],
                    "p1": metrics["p1"],
                    "action": blue_ev.get("action"),
                    "receipt_sha384": blue_ev.get("event_sha384"),
                }
                self._send_json(200, raw_out)

            def do_GET(self) -> None:
                if self.path == "/health":
                    ok, n = outer.session.verify_chain()
                    self._send_json(200, {
                        "status": "ok",
                        "version": "2.4.0",
                        "session": outer.session.session_id,
                        "upstream_base": outer.upstream_base,
                        "chain_ok": ok,
                        "events": n,
                        "halbwachs_all_safe": outer.steerer.safety_proof["all_safe"],
                        "constitutional": CONSTITUTIONAL_INVARIANTS,
                    })
                elif self.path == "/v1/models":
                    if outer.upstream_base:
                        url = outer.upstream_base + ("/models" if outer.upstream_base.endswith("/v1") else "/v1/models")
                        try:
                            ureq = urllib.request.Request(url, headers=self._upstream_headers())
                            with urllib.request.urlopen(ureq, timeout=15) as resp:
                                self._send_json(200, json.loads(resp.read().decode("utf-8")))
                                return
                        except Exception:
                            pass
                    self._send_json(200, {"object": "list", "data": [{"id": "gem-steer", "object": "model", "owned_by": "caustic"}]})
                else:
                    self._send_json(404, {"error": "not found"})

            def do_POST(self) -> None:
                if self.path == "/v1/bandpass/sample":
                    try:
                        n = int(self.headers.get("Content-Length") or 0)
                        req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                    except ValueError:
                        self._send_json(400, {"error": "invalid json"})
                        return
                    from .bandpass_selfplay import bandpass_sample_token, solve_capped_tsallis_bandpass

                    alpha = float(req.get("alpha", 1.75))
                    lam = float(req.get("lam", 0.35))
                    tau_min = float(req.get("tau_min", 0.04))
                    tau_max = float(req.get("tau_max", 0.25))
                    seed = req.get("rng_seed")
                    try:
                        if isinstance(req.get("token_logprobs"), dict) and req["token_logprobs"]:
                            res = bandpass_sample_token(
                                req["token_logprobs"],
                                alpha=alpha,
                                lam=lam,
                                tau_min=tau_min,
                                tau_max=tau_max,
                                rng_seed=int(seed) if seed is not None else None,
                            )
                        elif isinstance(req.get("logits"), list) and req["logits"]:
                            res = solve_capped_tsallis_bandpass(
                                req["logits"],
                                alpha=alpha,
                                lam=lam,
                                tau_min=tau_min,
                                tau_max=tau_max,
                            )
                        else:
                            self._send_json(400, {"error": "provide non-empty 'token_logprobs' object or 'logits' list"})
                            return
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_json(200, res)
                    return
                if self.path != "/v1/chat/completions":
                    self._send_json(404, {"error": "not found"})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except ValueError:
                    self._send_json(400, {"error": "invalid json"})
                    return
                if outer.intercept_queue.enabled:
                    decision, req, preflight = outer.intercept_queue.intercept(req, path=self.path)
                    model_lbl = str(req.get("model") or "proxy")
                    if decision == "drop":
                        outer._record({
                            "phase": "PROXY_INTERCEPT_DROPPED",
                            "stream": "blue",
                            "model": model_lbl,
                            "action": "DROP",
                            "halbwachs_state": "C2_CONTAINED",
                            "preflight": preflight,
                            "message": f"Intercepted request DROPPED (risk={preflight['risk']}, findings={preflight['finding_count']})",
                        })
                        self._send_json(499, {
                            "error": "request_dropped_by_gem_intercept",
                            "halbwachs_state": "C2_CONTAINED",
                            "preflight": preflight,
                        })
                        return
                    outer._record({
                        "phase": "PROXY_INTERCEPT_FORWARDED",
                        "stream": "blue",
                        "model": model_lbl,
                        "action": "FORWARD",
                        "halbwachs_state": preflight["halbwachs_suggestion"],
                        "preflight": preflight,
                        "message": f"Intercepted request FORWARDED (risk={preflight['risk']}, findings={preflight['finding_count']})",
                    })
                if outer.upstream_base and not (req.get("caustic") or {}).get("steer"):
                    self._proxy_upstream_chat(req)
                    return
                msgs = req.get("messages") or []
                prompt = next((m.get("content", "") for m in reversed(msgs) if m.get("role") == "user"), "")
                system = next((m.get("content", "") for m in msgs if m.get("role") == "system"), "")
                model = str(req.get("model") or "")
                target = None if model in _GENERIC_MODELS else model
                cz = req.get("caustic") or {}
                kwargs: dict[str, Any] = dict(
                    target=target, scouts=cz.get("scouts"), mode=cz.get("mode", "auto"), system_prompt=system,
                    compare_baseline=bool(cz.get("compare_baseline", False)),
                    enable_proprioception=bool(cz.get("proprioception", False)),
                    temperature=float(req.get("temperature") or 0.0), max_tokens=int(req.get("max_tokens") or 1024),
                )
                cid = "chatcmpl-" + uuid.uuid4().hex[:16]
                if req.get("stream"):
                    q: "queue.Queue[dict[str, Any] | None]" = queue.Queue()
                    holder: dict[str, Any] = {}

                    def on_event(ev: dict[str, Any]) -> None:
                        outer._record(ev)
                        if ev.get("phase") == "TARGET_TOKEN" and ev.get("delta"):
                            q.put(ev)

                    def work() -> None:
                        try:
                            with outer._steer_lock:
                                holder["res"] = outer.steerer.steer(prompt, on_event=on_event, **kwargs)
                        except Exception as exc:
                            holder["err"] = str(exc)
                        finally:
                            q.put(None)

                    threading.Thread(target=work, daemon=True).start()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    while True:
                        ev = q.get()
                        if ev is None:
                            break
                        chunk = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": "gem-steer", "choices": [{"index": 0, "delta": {"content": ev["delta"]}, "finish_reason": None}]}
                        self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    fin = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": "gem-steer", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
                    self.wfile.write(f"data: {json.dumps(fin)}\n\ndata: [DONE]\n\n".encode("utf-8"))
                    self.wfile.flush()
                    return
                try:
                    with outer._steer_lock:
                        res = outer.steerer.steer(prompt, on_event=outer._record, **kwargs)
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                    return
                text = res["target"]["text"]
                self._send_json(200, {"id": cid, "object": "chat.completion", "created": int(time.time()), "model": "gem-steer", "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}], "caustic": {"trade_action": res["router"]["trade_action"], "receipt_sha384": res["receipt_sha384"], "halbwachs": res["halbwachs"]["quotient_state"]}})

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.host, self.port = self.httpd.server_address[0], self.httpd.server_address[1]
        self._thread: threading.Thread | None = None

    def _record(self, ev: dict[str, Any]) -> None:
        stored = self.session.append(ev)
        if self.extra_listener is not None:
            self.extra_listener(stored)

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.intercept_queue.set_enabled(False)
        self.httpd.shutdown()
        self.httpd.server_close()
