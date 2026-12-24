"""Loopback OpenAI-compatible steering gateway that feeds live events into a CausticSession."""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS
from zoe_mode.steer import BlackBoxSteerer

from .events import CausticSession

_GENERIC_MODELS = {"", "gem", "gem-steer", "caustic", "caustic-steer", "auto"}


class CausticGatewayServer:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8790,
        session: CausticSession | None = None,
        steerer: BlackBoxSteerer | None = None,
        config: dict[str, Any] | None = None,
        extra_listener: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("Caustic gateway binds loopback only")
        self.session = session or CausticSession()
        self.steerer = steerer or BlackBoxSteerer(config)
        self.extra_listener = extra_listener
        self._steer_lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def _send_json(self, code: int, doc: dict[str, Any]) -> None:
                body = json.dumps(doc, ensure_ascii=True).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                if self.path == "/health":
                    ok, n = outer.session.verify_chain()
                    self._send_json(200, {"status": "ok", "version": "1.0.0", "session": outer.session.session_id, "chain_ok": ok, "events": n, "halbwachs_all_safe": outer.steerer.safety_proof["all_safe"], "constitutional": CONSTITUTIONAL_INVARIANTS})
                elif self.path == "/v1/models":
                    self._send_json(200, {"object": "list", "data": [{"id": "gem-steer", "object": "model", "owned_by": "caustic"}]})
                else:
                    self._send_json(404, {"error": "not found"})

            def do_POST(self) -> None:
                if self.path != "/v1/chat/completions":
                    self._send_json(404, {"error": "not found"})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except ValueError:
                    self._send_json(400, {"error": "invalid json"})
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
        self.httpd.shutdown()
        self.httpd.server_close()
