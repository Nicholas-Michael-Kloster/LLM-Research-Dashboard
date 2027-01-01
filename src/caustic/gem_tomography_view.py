"""Native GEM Model Tomography Observatory GTK3 Compartment & Loopback Server.

Replaces the flat default Live view with the full interactive WebGL2 Model
Tomography Observatory (in homage to Dorothy McEwen Kildall) paired with a
collapsible Raw Rows Drawer inside GEM's Spatial Shell (`bp_stack` page `"live"`).

Engineered strictly for GEM's GTK3/Wayland main loop:
  - ZERO top-level WebKit2 import and ZERO eager WebKit2.WebView creation at boot
    (prevents Gigacage reservation and Wayland DMA-BUF startup stalls).
  - Strictly loopback-locked (`127.0.0.1`) ephemeral HTTP+JSON server serving
    vendored MIT Three.js and live GEM session telemetry.
  - Strict theme-neutral GTK3 CSS (zero `background-color` rules).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable, Mapping
from urllib.parse import parse_qs, urlparse

from .ccpm_kernel import constitutional_metadata
from .gem_tomography_engine import (
    TOMOGRAPHY_CONTRACT,
    answer_tomography_question,
    build_tomography_snapshot,
    export_tomography_obj,
    get_architecture_atlas,
    inspect_local_gguf_vault,
    probe_whitebox_frame,
)
from .gem_tomography_math import (
    TOMOGRAPHY_MATH_CONTRACT,
    compute_cross_model_diff,
    compute_radon_fbp,
    export_tomography_stl_bytes,
    simulate_counterfactual_knockout,
    verify_sympy_tomography_proofs,
)
from .gem_tomography_variants import (
    explain_tomography_target,
    get_variants_catalog,
)
from .gem_uniform_graphs import (
    TOMOGRAPHY_PLATE_BY_ID,
    TOMOGRAPHY_PLATE_SPECS,
    TOMOGRAPHY_SWEEP_BY_ID,
    UNIFORM_GRAPH_CONTRACT,
    UNIFORM_MATH_BY_ID,
    UNIFORM_MATH_SPECS,
    collect_math_plate,
    collect_tomography_plate,
    collect_tomography_sweep_graph,
    render_uniform_graph_png_bytes,
)

TOMOGRAPHY_VIEW_CONTRACT: str = "gem-model-tomography-gtk3-view/v1.0"
TOMOGRAPHY_ASSETS_DIR: Path = Path(__file__).resolve().parent / "tomography_assets"
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

# Strict theme-neutral GTK3 CSS (zero `background-color`)
TOMOGRAPHY_VIEW_CSS: str = """
.gem-tomo-toolbar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-tomo-pill {
    border-radius: 6px;
    padding: 3px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-tomo-pill:hover {
    border-color: alpha(#60a5fa, 0.62);
    background: alpha(#3b82f6, 0.12);
}
.gem-tomo-pill-pink {
    border-color: alpha(#ec4899, 0.45);
    background: alpha(#ec4899, 0.10);
}
.gem-tomo-pill-pink:hover {
    border-color: alpha(#ec4899, 0.78);
    background: alpha(#ec4899, 0.20);
}
.gem-tomo-card {
    border-radius: 10px;
    padding: 18px 22px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
"""


def is_loopback_tomography_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme.lower() in ("http", "https") and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


class GemTomographyServer:
    """Thread-safe loopback-only HTTP+JSON micro-server for the 3D Tomography Observatory."""

    def __init__(
        self,
        get_live_state: Callable[[], Mapping[str, Any]],
        *,
        on_ui_action: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
        host: str = "127.0.0.1",
        port: int = 0,
    ) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(f"Tomography server is strictly loopback-only (refused {host!r})")
        self._get_live_state = get_live_state
        self._on_ui_action = on_ui_action
        self._host = host
        self._requested_port = int(port)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cached_whitebox: dict[str, Any] | None = None
        self._cached_atlas: dict[str, Any] = get_architecture_atlas()
        self._cached_variants: dict[str, Any] = get_variants_catalog()

    @property
    def port(self) -> int:
        if self._httpd is not None:
            return int(self._httpd.server_address[1])
        return self._requested_port

    @property
    def base_url(self) -> str:
        return f"http://{self._host}:{self.port}"

    def _current_snapshot(
        self,
        *,
        tau: float = 0.12,
        selected_model: str | None = None,
        selected_seq: int | None = None,
    ) -> dict[str, Any]:
        st = dict(self._get_live_state() or {})
        with self._lock:
            wb = dict(self._cached_whitebox) if isinstance(self._cached_whitebox, dict) else None
        seq_pick = selected_seq if (selected_seq is not None and selected_seq > 0) else st.get("selected_seq")
        return build_tomography_snapshot(
            st.get("events") or (),
            live_hud=st.get("live_hud"),
            session_id=str(st.get("session_id") or "live"),
            selected_seq=seq_pick,
            tau=tau,
            selected_model=selected_model,
            whitebox_frame=wb,
            raw_drawer_open=bool(st.get("raw_drawer_open", False)),
        )

    def start(self) -> str:
        with self._lock:
            if self._httpd is not None:
                return self.base_url
            outer = self

            class _Handler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                    return

                def _send_bytes(self, data: bytes, ctype: str, status: int = 200, extra_headers: dict[str, str] | None = None) -> None:
                    self.send_response(status)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    if extra_headers:
                        for k, v in extra_headers.items():
                            self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(data)

                def _send_json(self, obj: Mapping[str, Any], status: int = 200) -> None:
                    body = json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
                    self._send_bytes(body, "application/json; charset=utf-8", status=status)

                def _read_json_body(self) -> dict[str, Any]:
                    try:
                        n = int(self.headers.get("Content-Length") or "0")
                    except ValueError:
                        n = 0
                    if n <= 0 or n > 1_048_576:
                        return {}
                    raw = self.rfile.read(n)
                    try:
                        obj = json.loads(raw.decode("utf-8"))
                        return obj if isinstance(obj, dict) else {}
                    except Exception:
                        return {}

                def do_GET(self) -> None:  # noqa: N802
                    parsed = urlparse(self.path)
                    path = parsed.path
                    qs = parse_qs(parsed.query)

                    if path == "/favicon.ico":
                        self._send_bytes(b"", "image/x-icon", status=204)
                        return

                    if path in ("/", "/index.html"):
                        html_p = TOMOGRAPHY_ASSETS_DIR / "index.html"
                        if html_p.is_file():
                            self._send_bytes(html_p.read_bytes(), "text/html; charset=utf-8")
                        else:
                            self._send_json({"ok": False, "error": "index.html missing"}, status=404)
                        return

                    if path.startswith("/assets/"):
                        fname = Path(path[len("/assets/"):]).name
                        if not fname or fname not in ("three.min.js", "tomography.js", "tomography_variants.js"):
                            self._send_json({"ok": False, "error": "asset not allowed"}, status=404)
                            return
                        asset_p = (TOMOGRAPHY_ASSETS_DIR / fname).resolve()
                        if asset_p.parent != TOMOGRAPHY_ASSETS_DIR.resolve() or not asset_p.is_file():
                            self._send_json({"ok": False, "error": "asset not found"}, status=404)
                            return
                        self._send_bytes(asset_p.read_bytes(), "application/javascript; charset=utf-8")
                        return

                    if path == "/api/health":
                        self._send_json({
                            "ok": True,
                            "contract": TOMOGRAPHY_CONTRACT,
                            "variant_count": int(outer._cached_variants.get("count", 100)),
                            "port": outer.port,
                            "constitutional": constitutional_metadata(),
                        })
                        return

                    if path == "/api/variants":
                        self._send_json(outer._cached_variants)
                        return

                    if path == "/api/snapshot":
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        model = (qs.get("model") or [None])[0]
                        seq_raw = (qs.get("seq") or [None])[0]
                        seq_val = int(seq_raw) if (seq_raw and str(seq_raw).isdigit()) else None
                        self._send_json(outer._current_snapshot(tau=tau, selected_model=model, selected_seq=seq_val))
                        return

                    if path == "/api/atlas":
                        self._send_json(outer._cached_atlas)
                        return

                    if path == "/api/plates":
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        model = (qs.get("model") or [None])[0]
                        seq_raw = (qs.get("seq") or [None])[0]
                        seq_val = int(seq_raw) if (seq_raw and str(seq_raw).isdigit()) else None
                        snap = outer._current_snapshot(tau=tau, selected_model=model, selected_seq=seq_val)
                        items = []
                        for pspec in TOMOGRAPHY_PLATE_SPECS:
                            ds = collect_tomography_plate(pspec.id, snapshot=snap, atlas=outer._cached_atlas)
                            q_parts = [f"tau={tau:.3f}", f"v={ds['receipt_sha384'][:12]}"]
                            if model:
                                from urllib.parse import quote
                                q_parts.append(f"model={quote(model)}")
                            if seq_val is not None:
                                q_parts.append(f"seq={seq_val}")
                            items.append({
                                "id": pspec.id,
                                "category": pspec.category,
                                "title": pspec.title,
                                "headline": ds["title"],
                                "description": pspec.description,
                                "graph_type": pspec.graph_type,
                                "width": pspec.default_width,
                                "height": pspec.default_height,
                                "contract": ds["contract"],
                                "receipt_sha384": ds["receipt_sha384"],
                                "source_provenance": ds["source_provenance"],
                                "image_url": f"/api/plate/{pspec.id}.png?{'&'.join(q_parts)}",
                            })
                        self._send_json({
                            "ok": True,
                            "contract": UNIFORM_GRAPH_CONTRACT,
                            "engine": "gem_graph_gallery",
                            "plates": items,
                            "constitutional": constitutional_metadata(),
                        })
                        return

                    if path.startswith("/api/plate/") and path.endswith(".png"):
                        pid = path[len("/api/plate/"):-len(".png")].strip().lower()
                        if pid not in TOMOGRAPHY_PLATE_BY_ID:
                            self._send_json({"ok": False, "error": f"Unknown plate {pid!r}"}, status=404)
                            return
                        pspec = TOMOGRAPHY_PLATE_BY_ID[pid]
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        model = (qs.get("model") or [None])[0]
                        seq_raw = (qs.get("seq") or [None])[0]
                        seq_val = int(seq_raw) if (seq_raw and str(seq_raw).isdigit()) else None
                        w_req = int((qs.get("w") or [str(pspec.default_width)])[0]) if str((qs.get("w") or [""])[0]).isdigit() else pspec.default_width
                        h_req = int((qs.get("h") or [str(pspec.default_height)])[0]) if str((qs.get("h") or [""])[0]).isdigit() else pspec.default_height
                        w_req = max(480, min(1920, w_req))
                        h_req = max(270, min(1080, h_req))
                        snap = outer._current_snapshot(tau=tau, selected_model=model, selected_seq=seq_val)
                        ds = collect_tomography_plate(pid, snapshot=snap, atlas=outer._cached_atlas)
                        png_bytes, _, sealed = render_uniform_graph_png_bytes(
                            ds,
                            {"graph_type": pspec.graph_type},
                            width=w_req,
                            height=h_req,
                            scale=2,
                        )
                        self._send_bytes(
                            png_bytes,
                            "image/png",
                            extra_headers={
                                "X-Uniform-Graph-Contract": UNIFORM_GRAPH_CONTRACT,
                                "X-Receipt-SHA384": str(sealed.get("receipt_sha384") or ""),
                            },
                        )
                        return

                    if path.startswith("/api/sweeps/") and (path.endswith(".png") or path.endswith(".json")):
                        is_png = path.endswith(".png")
                        cid = path[len("/api/sweeps/"):-4 if is_png else -5].strip().lower()
                        if cid not in TOMOGRAPHY_SWEEP_BY_ID:
                            self._send_json({"ok": False, "error": f"Unknown sweep chart {cid!r}"}, status=404)
                            return
                        sspec = TOMOGRAPHY_SWEEP_BY_ID[cid]
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        model = (qs.get("model") or [None])[0]
                        fk = (qs.get("filter") or ["all"])[0]
                        xk = (qs.get("x_axis") or ["phi4"])[0]
                        w_req = sspec.default_width
                        h_req = sspec.default_height
                        snap = outer._current_snapshot(tau=tau, selected_model=model)
                        ds = collect_tomography_sweep_graph(cid, snapshot=snap, filter_kind=fk, x_axis=xk)
                        png_bytes, hits, sealed = render_uniform_graph_png_bytes(
                            ds,
                            {"graph_type": sspec.graph_type},
                            width=w_req,
                            height=h_req,
                            scale=2,
                        )
                        if is_png:
                            self._send_bytes(
                                png_bytes,
                                "image/png",
                                extra_headers={
                                    "X-Uniform-Graph-Contract": UNIFORM_GRAPH_CONTRACT,
                                    "X-Receipt-SHA384": str(sealed.get("receipt_sha384") or ""),
                                },
                            )
                        else:
                            # Attach source sweep point metadata to scatter point hit regions for click-to-3D
                            sc_pts = list(ds.get("scatter_points") or [])
                            pt_hits = []
                            p_i = 0
                            for h_reg in hits:
                                if h_reg.get("kind") == "point":
                                    src_p = sc_pts[p_i] if p_i < len(sc_pts) else {}
                                    p_i += 1
                                    pt_hits.append({
                                        "cx": h_reg.get("cx", 0.0),
                                        "cy": h_reg.get("cy", 0.0),
                                        "r": h_reg.get("r", 12.0),
                                        "title": h_reg.get("title", ""),
                                        "detail": h_reg.get("detail", ""),
                                        "seq": src_p.get("seq", 0),
                                        "model": src_p.get("model", ""),
                                        "item_id": src_p.get("item_id", ""),
                                        "a_tau": src_p.get("a_tau", 0),
                                        "phi4": src_p.get("phi4", 0.0),
                                        "entropy": src_p.get("entropy", 0.0),
                                        "overconfident": bool(src_p.get("overconfident", False)),
                                    })
                            self._send_json({
                                "ok": True,
                                "contract": UNIFORM_GRAPH_CONTRACT,
                                "receipt_sha384": sealed.get("receipt_sha384", ""),
                                "logical_width": w_req,
                                "logical_height": h_req,
                                "hits": pt_hits,
                            })
                        return

                    if path == "/api/math":
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        alpha = float((qs.get("alpha") or ["0.05"])[0]) if qs.get("alpha") else 0.05
                        st = dict(outer._get_live_state() or {})
                        evs = st.get("events") or ()
                        sid = str(st.get("session_id") or "live")
                        items = []
                        for mspec in UNIFORM_MATH_SPECS:
                            ds = collect_math_plate(mspec.id, events=evs, session_id=sid, tau=tau, alpha=alpha)
                            q_parts = [f"tau={tau:.3f}", f"alpha={alpha:.3f}", f"v={ds['receipt_sha384'][:12]}"]
                            items.append({
                                "id": mspec.id,
                                "category": mspec.category,
                                "title": mspec.title,
                                "headline": ds["title"],
                                "description": mspec.description,
                                "graph_type": mspec.graph_type,
                                "width": mspec.default_width,
                                "height": mspec.default_height,
                                "contract": ds["contract"],
                                "receipt_sha384": ds["receipt_sha384"],
                                "source_provenance": ds["source_provenance"],
                                "math_summary": ds.get("math_summary") or {},
                                "image_url": f"/api/math/{mspec.id}.png?{'&'.join(q_parts)}",
                            })
                        self._send_json({
                            "ok": True,
                            "contract": UNIFORM_GRAPH_CONTRACT,
                            "engine": "gem_graph_gallery",
                            "plates": items,
                            "certificate_url": "/api/math/certificate.json",
                            "constitutional": constitutional_metadata(),
                        })
                        return

                    if path == "/api/math/certificate.json":
                        from .gem_graph_math import build_math_proof_certificate

                        st = dict(outer._get_live_state() or {})
                        evs = st.get("events") or ()
                        sid = str(st.get("session_id") or "live")
                        cert = build_math_proof_certificate(evs, session_id=sid, run_sympy=True)
                        self._send_json({"ok": True, **cert})
                        return

                    if path.startswith("/api/math/") and path.endswith(".png"):
                        mid = path[len("/api/math/"):-len(".png")].strip().lower()
                        if mid not in UNIFORM_MATH_BY_ID:
                            self._send_json({"ok": False, "error": f"Unknown math plate {mid!r}"}, status=404)
                            return
                        mspec = UNIFORM_MATH_BY_ID[mid]
                        tau = float((qs.get("tau") or ["0.12"])[0]) if qs.get("tau") else 0.12
                        alpha = float((qs.get("alpha") or ["0.05"])[0]) if qs.get("alpha") else 0.05
                        w_req = int((qs.get("w") or [str(mspec.default_width)])[0]) if str((qs.get("w") or [""])[0]).isdigit() else mspec.default_width
                        h_req = int((qs.get("h") or [str(mspec.default_height)])[0]) if str((qs.get("h") or [""])[0]).isdigit() else mspec.default_height
                        w_req = max(480, min(1920, w_req))
                        h_req = max(270, min(1080, h_req))
                        st = dict(outer._get_live_state() or {})
                        evs = st.get("events") or ()
                        sid = str(st.get("session_id") or "live")
                        ds = collect_math_plate(mid, events=evs, session_id=sid, tau=tau, alpha=alpha)
                        png_bytes, _, sealed = render_uniform_graph_png_bytes(
                            ds,
                            {"graph_type": mspec.graph_type},
                            width=w_req,
                            height=h_req,
                            scale=2,
                        )
                        self._send_bytes(
                            png_bytes,
                            "image/png",
                            extra_headers={
                                "X-Uniform-Graph-Contract": UNIFORM_GRAPH_CONTRACT,
                                "X-Receipt-SHA384": str(sealed.get("receipt_sha384") or ""),
                            },
                        )
                        return

                    if path == "/api/gguf-vault":
                        self._send_json(inspect_local_gguf_vault(max_files=14))
                        return

                    if path == "/api/tomography/proofs":
                        with outer._lock:
                            cached_p = getattr(outer, "_cached_tomo_proofs", None)
                        if not isinstance(cached_p, dict):
                            cached_p = verify_sympy_tomography_proofs()
                            with outer._lock:
                                outer._cached_tomo_proofs = cached_p  # type: ignore[attr-defined]
                        self._send_json({"ok": True, **cached_p})
                        return

                    if path == "/api/tomography/radon":
                        model = (qs.get("model") or [None])[0]
                        filt = str((qs.get("filter") or ["auto"])[0])
                        angles = int(float((qs.get("angles") or ["24"])[0]))
                        span = float((qs.get("span") or ["180"])[0])
                        snap = outer._current_snapshot(selected_model=model)
                        ax_grid = (snap.get("slices") or {}).get("axial", {}).get("grid") or []
                        gid = int((snap.get("active_model") or {}).get("gamma_id_weights", 0))
                        rad = compute_radon_fbp(ax_grid, n_angles=angles, filter_name=filt, gamma_id_weights=gid, angular_span_deg=span)
                        self._send_json({"ok": True, "radon": rad})
                        return

                    if path == "/api/export/obj":
                        model = (qs.get("model") or [None])[0]
                        snap = outer._current_snapshot(selected_model=model)
                        obj_txt = export_tomography_obj(snap).encode("utf-8")
                        self._send_bytes(
                            obj_txt,
                            "text/plain; charset=utf-8",
                            extra_headers={"Content-Disposition": 'attachment; filename="gem_model_tomography.obj"'},
                        )
                        return

                    if path == "/api/export/stl":
                        model = (qs.get("model") or [None])[0]
                        snap = outer._current_snapshot(selected_model=model)
                        stl_bytes = export_tomography_stl_bytes(snap)
                        self._send_bytes(
                            stl_bytes,
                            "model/stl",
                            extra_headers={"Content-Disposition": 'attachment; filename="gem_model_tomography_v2.stl"'},
                        )
                        return

                    if path == "/api/export/packet.json":
                        model = (qs.get("model") or [None])[0]
                        tau = float((qs.get("tau") or ["0.12"])[0])
                        snap = outer._current_snapshot(tau=tau, selected_model=model)
                        with outer._lock:
                            cached_p = getattr(outer, "_cached_tomo_proofs", None)
                        if not isinstance(cached_p, dict):
                            cached_p = verify_sympy_tomography_proofs()
                            with outer._lock:
                                outer._cached_tomo_proofs = cached_p  # type: ignore[attr-defined]
                        packet = {
                            "ok": True,
                            "contract": TOMOGRAPHY_MATH_CONTRACT,
                            "snapshot": snap,
                            "tomography_proofs_summary": {
                                "proved_count": cached_p.get("proved_count"),
                                "total_count": cached_p.get("total_count"),
                                "total_symbolic_checks": cached_p.get("total_symbolic_checks"),
                                "all_proved": cached_p.get("all_proved"),
                                "sha384": cached_p.get("sha384"),
                            },
                            **constitutional_metadata(),
                        }
                        self._send_json(packet)
                        return

                    self._send_json({"ok": False, "error": f"Unknown endpoint {path}"}, status=int(HTTPStatus.NOT_FOUND))

                def do_POST(self) -> None:  # noqa: N802
                    parsed = urlparse(self.path)
                    path = parsed.path
                    body = self._read_json_body()

                    if path == "/api/ask":
                        tau = float(body.get("tau", 0.12))
                        model = body.get("model")
                        snap = outer._current_snapshot(tau=tau, selected_model=model)
                        with outer._lock:
                            wb = dict(outer._cached_whitebox) if isinstance(outer._cached_whitebox, dict) else None
                        ans = answer_tomography_question(str(body.get("question") or ""), snap, whitebox_frame=wb)
                        self._send_json(ans)
                        return

                    if path == "/api/probe-whitebox":
                        res = probe_whitebox_frame(
                            prompt=str(body.get("prompt") or "2+2="),
                            mode=str(body.get("mode") or "direct"),
                            layer_idx=int(body.get("layer_idx", -1)),
                            tensor_name=str(body.get("tensor_name") or "q_proj"),
                            tau=float(body.get("tau", 0.12)),
                            timeout_s=12.0,
                        )
                        if res.get("ok"):
                            with outer._lock:
                                outer._cached_whitebox = res
                        self._send_json(res)
                        return

                    if path == "/api/explain-local":
                        tau = float(body.get("tau", 0.12))
                        model = body.get("model")
                        seq_val = int(body["seq"]) if str(body.get("seq") or "").isdigit() else None
                        snap = outer._current_snapshot(tau=tau, selected_model=model, selected_seq=seq_val)
                        target = body.get("target") if isinstance(body.get("target"), Mapping) else body
                        self._send_json(explain_tomography_target(target, snapshot=snap))
                        return

                    if path == "/api/tomography/knockout":
                        tau = float(body.get("tau", 0.12))
                        model = body.get("model")
                        snap = outer._current_snapshot(tau=tau, selected_model=model)
                        active_m = snap.get("active_model") or {}
                        ax_grid = (snap.get("slices") or {}).get("axial", {}).get("grid") or []
                        res_ko = simulate_counterfactual_knockout(
                            snap.get("active_simplex") or {},
                            ax_grid,
                            layer_idx=int(body.get("layer_idx", 12)),
                            head_idx=int(body.get("head_idx", 0)),
                            scale=float(body.get("scale", 0.0)),
                            tau=tau,
                            num_layers=int(active_m.get("num_layers", 24)),
                            gamma_id_weights=int(active_m.get("gamma_id_weights", 0)),
                        )
                        self._send_json({"ok": True, "knockout": res_ko})
                        return

                    if path == "/api/tomography/diff":
                        tau = float(body.get("tau", 0.12))
                        ma = str(body.get("model_a") or "").strip() or None
                        mb = str(body.get("model_b") or "").strip() or None
                        snap_a = outer._current_snapshot(tau=tau, selected_model=ma)
                        models_list = list(snap_a.get("models") or [])
                        if not mb and len(models_list) > 1:
                            mb = str(next((m["id"] for m in models_list if m["id"] != snap_a["active_model_id"]), snap_a["active_model_id"]))
                        snap_b = outer._current_snapshot(tau=tau, selected_model=mb)
                        ga = (snap_a.get("slices") or {}).get("axial", {}).get("grid") or []
                        gb = (snap_b.get("slices") or {}).get("axial", {}).get("grid") or []
                        diff = compute_cross_model_diff(
                            snap_a.get("active_model") or {},
                            snap_b.get("active_model") or {},
                            ga,
                            gb,
                            tau=tau,
                        )
                        self._send_json({"ok": True, "diff": diff})
                        return

                    if path == "/api/ui-action":
                        if outer._on_ui_action is not None:
                            try:
                                act_payload = dict(body)
                                if str(act_payload.get("action") or "").strip().lower() == "explain":
                                    tau = float(act_payload.get("tau", 0.12))
                                    model = act_payload.get("model")
                                    seq_val = int(act_payload["seq"]) if str(act_payload.get("seq") or "").isdigit() else None
                                    act_payload["_snapshot"] = outer._current_snapshot(tau=tau, selected_model=model, selected_seq=seq_val)
                                out = dict(outer._on_ui_action(act_payload) or {})
                                out.setdefault("ok", True)
                                self._send_json(out)
                                return
                            except Exception as exc:
                                self._send_json({"ok": False, "error": str(exc)}, status=500)
                                return
                        self._send_json({"ok": True, "handled": False})
                        return

                    self._send_json({"ok": False, "error": f"Unknown endpoint {path}"}, status=int(HTTPStatus.NOT_FOUND))

            self._httpd = ThreadingHTTPServer((self._host, self._requested_port), _Handler)
            self._httpd.daemon_threads = True
            self._thread = threading.Thread(
                target=self._httpd.serve_forever,
                kwargs={"poll_interval": 0.25},
                name="gem-tomography-http",
                daemon=True,
            )
            self._thread.start()
            return self.base_url

    def stop(self) -> None:
        with self._lock:
            srv = self._httpd
            self._httpd = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass


class GemTomographyView:
    """Lazy O(0)-boot GTK3 compartment embedding the WebGL2 Model Tomography Observatory."""

    def __init__(
        self,
        *,
        get_live_state: Callable[[], Mapping[str, Any]],
        on_toggle_raw_drawer: Callable[[], bool] | None = None,
        on_ui_action: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
        on_open_external_url: Callable[[str], Any] | None = None,
        on_status: Callable[[str], Any] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._get_live_state = get_live_state
        self._on_toggle_raw_drawer = on_toggle_raw_drawer
        self._on_open_external_url = on_open_external_url
        self._on_status = on_status

        self.server = GemTomographyServer(
            get_live_state=get_live_state,
            on_ui_action=self._handle_http_ui_action(on_ui_action),
        )
        self._webview: Any = None
        self._mounted: bool = False
        self._raw_drawer_open: bool = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.set_hexpand(True)
        self.widget.set_vexpand(True)

        # Compact theme-neutral top strip with persistent Raw Rows Drawer toggle
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-tomo-toolbar")

        self._title_lbl = Gtk.Label(xalign=0.0)
        self._title_lbl.set_markup(
            "<b>Model Tomography Observatory</b>  "
            "<span alpha='65%'>100 Live Views · Right-Click Anything to Ask 'What Is This?' · Homage to Dorothy McEwen Kildall</span>"
        )
        tbar.pack_start(self._title_lbl, False, False, 4)

        self.raw_drawer_btn = Gtk.Button(label="Raw Rows Drawer (0) \u25be")
        self.raw_drawer_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.raw_drawer_btn.set_can_focus(False)
        self.raw_drawer_btn.get_style_context().add_class("gem-tomo-pill")
        self.raw_drawer_btn.get_style_context().add_class("gem-tomo-pill-pink")
        self.raw_drawer_btn.set_tooltip_text("Expand or collapse the raw inference rows drawer (All / By Model / Preemptions / Browser / Security)")
        self.raw_drawer_btn.connect("clicked", lambda *_: self._toggle_raw_drawer())
        tbar.pack_end(self.raw_drawer_btn, False, False, 0)

        self._popout_btn = Gtk.Button(label="Pop Out")
        self._popout_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._popout_btn.set_can_focus(False)
        self._popout_btn.get_style_context().add_class("gem-tomo-pill")
        self._popout_btn.set_tooltip_text("Open Model Tomography Observatory in GEM Browser")
        self._popout_btn.connect("clicked", lambda *_: self._open_popout())
        tbar.pack_end(self._popout_btn, False, False, 0)

        self._reload_btn = Gtk.Button(label="Reload 3D")
        self._reload_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._reload_btn.set_can_focus(False)
        self._reload_btn.get_style_context().add_class("gem-tomo-pill")
        self._reload_btn.connect("clicked", lambda *_: self.ensure_mounted(force_reload=True))
        tbar.pack_end(self._reload_btn, False, False, 0)

        self._status_lbl = Gtk.Label(label="Standby", xalign=1.0)
        self._status_lbl.set_opacity(0.72)
        tbar.pack_end(self._status_lbl, False, False, 6)

        self.widget.pack_start(tbar, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        self._stack.add_named(self._build_standby_card(), "standby")
        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._stack.add_named(self._web_host, "webgl")
        self._stack.set_visible_child_name("standby")

        self.widget.pack_start(self._stack, True, True, 0)
        self.widget.connect("map", self._on_mapped)

    def _build_standby_card(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_valign(Gtk.Align.CENTER)
        box.set_halign(Gtk.Align.CENTER)
        box.set_border_width(24)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("gem-tomo-card")
        card.set_size_request(560, -1)

        hdr = Gtk.Label(xalign=0.0)
        hdr.set_markup("<big><b>Model Tomography Observatory</b></big>  <span alpha='70%'>WebGL2 3D Neural Internals</span>")
        sub = Gtk.Label(
            label=(
                "Interactive 3D Transformer Manifold with GLSL Fresnel Glass X-Ray, Kloster A_tau(p) superlevel "
                "contours, synchronized 3-plane orthogonal slice strip (Layer x Head, Step x Simplex, Model x Case), "
                "Zoe 3D Co-Pilot, local PyTorch :8080 white-box probing (gamma_ID=1), and GGUF weight vault."
            ),
            xalign=0.0,
        )
        sub.set_line_wrap(True)
        sub.set_max_width_chars(76)
        sub.set_opacity(0.84)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_mount = Gtk.Button(label="Launch 3D Tomography")
        b_mount.get_style_context().add_class("gem-tomo-pill")
        b_mount.connect("clicked", lambda *_: self.ensure_mounted(force_reload=True, allow_in_test=True))
        row.pack_start(b_mount, False, False, 0)

        b_raw = Gtk.Button(label="Open Raw Rows Drawer")
        b_raw.get_style_context().add_class("gem-tomo-pill")
        b_raw.get_style_context().add_class("gem-tomo-pill-pink")
        b_raw.connect("clicked", lambda *_: self._toggle_raw_drawer())
        row.pack_start(b_raw, False, False, 0)

        card.pack_start(hdr, False, False, 0)
        card.pack_start(sub, False, False, 0)
        card.pack_start(row, False, False, 4)
        box.pack_start(card, False, False, 0)
        return box

    def _handle_http_ui_action(
        self,
        downstream: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None,
    ) -> Callable[[Mapping[str, Any]], Mapping[str, Any]]:
        def _handler(payload: Mapping[str, Any]) -> Mapping[str, Any]:
            action = str(payload.get("action") or "").strip().lower()
            if action == "toggle_raw_drawer":
                ev = threading.Event()
                res_box: dict[str, Any] = {"ok": True, "raw_drawer_open": self._raw_drawer_open}

                def _do() -> bool:
                    try:
                        res_box["raw_drawer_open"] = self._toggle_raw_drawer()
                    finally:
                        ev.set()
                    return False

                self._GLib.idle_add(_do)
                ev.wait(timeout=1.5)
                return res_box
            if downstream is not None:
                self._GLib.idle_add(lambda p=dict(payload): (downstream(p), False)[1])
                return {"ok": True, "queued": True}
            return {"ok": True, "handled": False}

        return _handler

    def _toggle_raw_drawer(self) -> bool:
        if self._on_toggle_raw_drawer is not None:
            self._raw_drawer_open = bool(self._on_toggle_raw_drawer())
        else:
            self._raw_drawer_open = not self._raw_drawer_open
        self._update_drawer_button()
        return self._raw_drawer_open

    def _update_drawer_button(self, total_events: int | None = None) -> None:
        n_txt = f" ({total_events})" if total_events is not None else ""
        if self._raw_drawer_open:
            self.raw_drawer_btn.set_label(f"Hide Raw Rows{n_txt} \u25b4")
        else:
            self.raw_drawer_btn.set_label(f"Raw Rows Drawer{n_txt} \u25be")

    def refresh_summary(self, *, total_events: int = 0, model_count: int = 0, raw_drawer_open: bool | None = None) -> None:
        if raw_drawer_open is not None:
            self._raw_drawer_open = bool(raw_drawer_open)
        self._update_drawer_button(total_events=total_events)
        url_tag = f"127.0.0.1:{self.server.port}" if self._mounted else "Lazy Ready"
        self._status_lbl.set_text(f"{total_events} traces · {model_count} models · {url_tag}")

    def _on_mapped(self, *_args: Any) -> None:
        if not self._mounted:
            self.ensure_mounted(force_reload=False, allow_in_test=False)

    def ensure_mounted(self, *, force_reload: bool = False, allow_in_test: bool = False) -> bool:
        """Start the loopback server and lazily mount WebKit2GTK WebGL2 view."""
        url = self.server.start()
        if (os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_WEBKIT") == "1") and not allow_in_test:
            self._status_lbl.set_text(f"API Ready ({url})")
            return False

        if self._webview is None:
            try:
                import gi

                for ver in ("4.1", "4.0"):
                    try:
                        gi.require_version("WebKit2", ver)
                        break
                    except ValueError:
                        continue
                from gi.repository import WebKit2

                wv = WebKit2.WebView()
                settings = wv.get_settings()
                if hasattr(settings, "set_enable_webgl"):
                    settings.set_enable_webgl(True)
                if hasattr(settings, "set_enable_accelerated_2d_canvas"):
                    settings.set_enable_accelerated_2d_canvas(True)
                if hasattr(settings, "set_enable_javascript"):
                    settings.set_enable_javascript(True)
                if hasattr(settings, "set_hardware_acceleration_policy"):
                    try:
                        settings.set_hardware_acceleration_policy(WebKit2.HardwareAccelerationPolicy.ON_DEMAND)
                    except Exception:
                        pass

                def _decide_policy(_view: Any, decision: Any, dec_type: Any) -> bool:
                    if dec_type in (
                        WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                        WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
                    ):
                        try:
                            uri = decision.get_navigation_action().get_request().get_uri()
                        except Exception:
                            uri = ""
                        if uri and not (is_loopback_tomography_url(uri) or uri.startswith(("about:", "blob:", "data:"))):
                            decision.ignore()
                            return True
                    return False

                wv.connect("decide-policy", _decide_policy)
                # Suppress WebKit2 default browser context menu so GEM's right-click "What is this?" menu always leads
                wv.connect("context-menu", lambda *_args: True)
                wv.set_hexpand(True)
                wv.set_vexpand(True)
                self._web_host.pack_start(wv, True, True, 0)
                wv.show()
                self._webview = wv
            except Exception as exc:
                self._status_lbl.set_text(f"WebKit2 unavailable ({exc}); API at {url}")
                return False

        if not self._mounted or force_reload:
            self._webview.load_uri(f"{url}/")
            self._mounted = True
            self._stack.set_visible_child_name("webgl")
            self._status_lbl.set_text(f"Live WebGL2 · {url}")
            if self._on_status is not None:
                try:
                    self._on_status(f"Model Tomography Observatory active at {url}")
                except Exception:
                    pass
        return True

    def _open_popout(self) -> None:
        url = self.server.start()
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            self._status_lbl.set_text(f"Pop-out URL ready: {url}")
            return
        if self._on_open_external_url is not None:
            self._on_open_external_url(f"{url}/")

    def shutdown(self) -> None:
        self.server.stop()
