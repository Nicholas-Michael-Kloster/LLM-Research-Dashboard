"""Interactive Obsidian Workbenches & Real Signed .gemss.zip SpeedStart Bundles for GEM App Store.

Provides:
  1. Real SHA-384 .gemss.zip SpeedStart Bundle builder & verifier (`build_expansion_bundles`)
     for any/all of the 101 GEM App Store expansion applications.
  2. Loopback-only, token-authenticated, strict-CSP Obsidian Optical Studio Workbench Host
     (`GemStoreWorkbenchServer`) delivering rich interactive UIs for all 100 expansion apps
     with dedicated interactive tool consoles for the top 10 flagship power tools:
       - kanban_rail (persistent 3-lane Kanban board)
       - omnicalc_rpn (live RPN scientific calculator)
       - colorprism (live WCAG 2.1 contrast ratio lab)
       - pipewire_patchbay (live PipeWire/PulseAudio node inspector)
       - gpu_thermal_dyno (live host CPU/RAM/GPU thermal monitor)
       - statsgate (exact two-sided McNemar test calculator)
       - nuclide_chart (interactive isotope & decay explorer)
       - hexlens (live Hex / ASCII / Base64 binary inspector)
       - sqlite_studio_gem (live read-only SQLite schema & query runner)
       - markdown_press (split-pane Markdown to safe HTML previewer)
     plus universal runner & SpeedStart .gemss.zip export for all 100 apps.

Constitutional & hygiene invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False, zero U+2014 em dashes.
"""
from __future__ import annotations

import argparse
import base64
import html
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.parse
from typing import Any, Sequence
import webbrowser

from .gem_app_store_registry import DEFAULT_STORE_ROOT, STORE_CATEGORIES, atomic_write_json
from .gem_store_apps_100 import (
    STORE_EXPANSION_APPS,
    STORE_EXPANSION_BY_ID,
    _NUCLIDE_SAMPLE_DB,
    compute_hashes,
    eval_rpn,
    mcnemar_exact_pvalue,
    run_store_app,
    wcag_contrast_ratio,
)
from .speedstart_bundle import (
    CONSTITUTIONAL_FLAGS,
    build_speedstart_bundle,
    file_sha384,
    verify_speedstart_bundle,
)

WORKBENCH_CONTRACT: str = "gem-store-workbenches/v1.0"

TOP_WORKBENCH_IDS: tuple[str, ...] = (
    "kanban_rail",
    "omnicalc_rpn",
    "colorprism",
    "pipewire_patchbay",
    "gpu_thermal_dyno",
    "statsgate",
    "nuclide_chart",
    "hexlens",
    "sqlite_studio_gem",
    "markdown_press",
)

_STRICT_CSP = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "form-action 'none'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)


def build_expansion_bundles(
    output_dir: Path | str,
    *,
    app_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Build and cryptographically verify real SHA-384 .gemss.zip SpeedStart bundles."""
    out_root = Path(output_dir).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    targets = (
        [STORE_EXPANSION_BY_ID[aid] for aid in app_ids if aid in STORE_EXPANSION_BY_ID]
        if app_ids
        else list(STORE_EXPANSION_APPS)
    )
    receipts: list[dict[str, Any]] = []
    stage_root = out_root / ".bundle_stage"
    stage_root.mkdir(parents=True, exist_ok=True)
    try:
        for spec in targets:
            app_stage = stage_root / spec.app_id
            app_stage.mkdir(parents=True, exist_ok=True)
            main_py = app_stage / "main.py"
            spec_json = app_stage / "app_spec.json"
            readme_md = app_stage / "README.md"

            if spec.app_id == "open_reality":
                runner_line = "from caustic.gem_open_reality import main as _run"
                invoke_line = "raise SystemExit(_run(sys.argv[1:]))"
            else:
                runner_line = "from caustic.gem_store_apps_100 import run_store_app"
                invoke_line = f"print(json.dumps(run_store_app({spec.app_id!r}, sys.argv[1:]), indent=2))"

            main_py.write_text(
                f'"""GEM SpeedStart Bundle Entrypoint: {spec.title}."""\n'
                f"import json, sys\n{runner_line}\n\n"
                f"if __name__ == '__main__':\n    {invoke_line}\n",
                encoding="utf-8",
            )
            spec_json.write_text(
                json.dumps(
                    {
                        "app_id": spec.app_id,
                        "title": spec.title,
                        "version": spec.version,
                        "category": spec.category,
                        "description": spec.description,
                        "tool_kind": spec.tool_kind,
                        "constitutional": dict(CONSTITUTIONAL_FLAGS),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            readme_md.write_text(
                f"# {spec.title}\n\n{spec.description}\n\nCategory: {spec.category}\n",
                encoding="utf-8",
            )
            bundle_path = out_root / f"{spec.app_id}-{spec.version}.gemss.zip"
            build_speedstart_bundle(
                bundle_path,
                {
                    "app_id": spec.app_id,
                    "title": spec.title,
                    "version": spec.version,
                    "category": spec.category,
                    "entrypoint": "main.py",
                    "capabilities": ["sandbox_read", "canvas_render"],
                },
                {
                    "main.py": main_py,
                    "app_spec.json": spec_json,
                    "README.md": readme_md,
                },
            )
            ver = verify_speedstart_bundle(bundle_path)
            if not ver.get("ok"):
                raise RuntimeError(f"SpeedStart bundle failed verification for {spec.app_id}: {ver.get('errors')}")
            receipts.append({
                "app_id": spec.app_id,
                "title": spec.title,
                "bundle_path": str(bundle_path),
                "bytes": int(bundle_path.stat().st_size),
                "sha384": file_sha384(bundle_path),
                "verified": True,
            })
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)
    return {
        "ok": True,
        "contract": WORKBENCH_CONTRACT,
        "count": len(receipts),
        "output_dir": str(out_root),
        "bundles": receipts,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def _kanban_path(store_root: Path) -> Path:
    return store_root / "app-data" / "kanban_rail" / "board.json"


def _load_kanban(store_root: Path) -> dict[str, Any]:
    p = _kanban_path(store_root)
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("cards"), list):
                return data
        except Exception:
            pass
    return {
        "columns": ["Backlog", "In Progress", "Done"],
        "cards": [
            {"id": "c1", "title": "Merge Open Reality into Cosmos", "lane": "Done", "tag": "cosmos"},
            {"id": "c2", "title": "Verify 100 GEM Store Workbenches", "lane": "In Progress", "tag": "store"},
            {"id": "c3", "title": "Run BetterConnect Broadcast DSP check", "lane": "Backlog", "tag": "studio"},
        ],
    }


def _safe_markdown_to_html(md_text: str) -> str:
    """Deterministic zero-CDN Markdown subset renderer (HTML-escaped, zero script injection)."""
    lines = str(md_text or "").splitlines()
    out: list[str] = []
    in_list = False
    for raw in lines[:200]:
        esc = html.escape(raw.replace("\u2014", "-"))
        stripped = esc.strip()
        if not stripped:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if stripped.startswith("### "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h4>{stripped[4:]}</h4>")
        elif stripped.startswith("## "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h3>{stripped[3:]}</h3>")
        elif stripped.startswith("# "):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<h2>{stripped[2:]}</h2>")
        elif stripped.startswith("- ") or stripped.startswith("* "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{stripped[2:]}</li>")
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            bolded = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", stripped)
            coded = re.sub(r"`([^`]+)`", r"<code>\1</code>", bolded)
            out.append(f"<p>{coded}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out) or "<p>Start typing Markdown to preview...</p>"


def _probe_pipewire_nodes() -> dict[str, Any]:
    sources: list[dict[str, str]] = []
    sinks: list[dict[str, str]] = []
    try:
        out = subprocess.check_output(["pactl", "list", "short", "sources"], text=True, timeout=2.0)
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                sources.append({"id": parts[0].strip(), "name": parts[1].strip(), "state": parts[-1].strip()})
    except Exception:
        pass
    try:
        out = subprocess.check_output(["pactl", "list", "short", "sinks"], text=True, timeout=2.0)
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2:
                sinks.append({"id": parts[0].strip(), "name": parts[1].strip(), "state": parts[-1].strip()})
    except Exception:
        pass
    return {"sources": sources[:20], "sinks": sinks[:20]}


def _probe_gpu_thermal() -> dict[str, Any]:
    load1, load5, load15 = os.getloadavg() if hasattr(os, "getloadavg") else (0.0, 0.0, 0.0)
    mem_total_mb = 0
    mem_avail_mb = 0
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                mem_total_mb = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                mem_avail_mb = int(line.split()[1]) // 1024
    except Exception:
        pass
    temps: list[dict[str, Any]] = []
    tz_root = Path("/sys/class/thermal")
    if tz_root.is_dir():
        for zone in sorted(tz_root.glob("thermal_zone*"))[:8]:
            try:
                t_raw = int((zone / "temp").read_text(encoding="utf-8").strip())
                ztype = (zone / "type").read_text(encoding="utf-8").strip() if (zone / "type").is_file() else zone.name
                temps.append({"zone": ztype, "temp_c": round(t_raw / 1000.0, 1)})
            except Exception:
                continue
    return {
        "cpu_count": os.cpu_count() or 1,
        "load_1m": round(load1, 2),
        "load_5m": round(load5, 2),
        "load_15m": round(load15, 2),
        "mem_total_mb": mem_total_mb,
        "mem_avail_mb": mem_avail_mb,
        "mem_used_pct": round(((mem_total_mb - mem_avail_mb) / max(1, mem_total_mb)) * 100.0, 1) if mem_total_mb else 0.0,
        "thermals": temps,
    }


def _run_sqlite_readonly(sql: str) -> dict[str, Any]:
    q = str(sql or "SELECT name, category, accent FROM gem_apps LIMIT 12;").strip()
    if not q.lower().startswith(("select", "pragma", "with")):
        return {"ok": False, "error": "Read-only SQLite Workbench permits SELECT / WITH / PRAGMA queries only."}
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE TABLE gem_apps (app_id TEXT, name TEXT, category TEXT, accent TEXT)")
        con.executemany(
            "INSERT INTO gem_apps VALUES (?, ?, ?, ?)",
            [(s.app_id, s.title, s.category, s.accent) for s in STORE_EXPANSION_APPS],
        )
        cur = con.execute(q)
        cols = [d[0] for d in (cur.description or [])]
        rows = [list(r) for r in cur.fetchmany(60)]
        return {"ok": True, "columns": cols, "rows": rows, "row_count": len(rows)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        con.close()


def execute_workbench_action(
    app_id: str,
    payload: dict[str, Any],
    *,
    store_root: Path = DEFAULT_STORE_ROOT,
) -> dict[str, Any]:
    """Execute an interactive action for any of the 100 GEM Store expansion workbenches."""
    aid = str(app_id or "").strip().lower()
    if aid not in STORE_EXPANSION_BY_ID:
        return {"ok": False, "error": f"Unknown app_id: {aid}"}

    if aid == "kanban_rail":
        board = _load_kanban(store_root)
        op = str(payload.get("op") or "get").lower()
        if op == "add":
            title = str(payload.get("title") or "").strip()[:100]
            lane = str(payload.get("lane") or "Backlog")
            if lane not in board["columns"]:
                lane = "Backlog"
            if title:
                board["cards"].append({"id": f"c_{secrets.token_hex(3)}", "title": title, "lane": lane, "tag": "local"})
                atomic_write_json(_kanban_path(store_root), board)
        elif op == "move":
            cid = str(payload.get("id") or "")
            lane = str(payload.get("lane") or "Done")
            if lane in board["columns"]:
                for card in board["cards"]:
                    if card["id"] == cid:
                        card["lane"] = lane
                atomic_write_json(_kanban_path(store_root), board)
        elif op == "delete":
            cid = str(payload.get("id") or "")
            board["cards"] = [c for c in board["cards"] if c["id"] != cid]
            atomic_write_json(_kanban_path(store_root), board)
        return {"ok": True, "app_id": aid, "board": board}

    if aid == "omnicalc_rpn":
        expr = str(payload.get("expr") or "3 4 + 2 *")
        try:
            val = eval_rpn(expr)
            return {"ok": True, "app_id": aid, "expr": expr, "result": round(val, 10)}
        except Exception as exc:
            return {"ok": False, "app_id": aid, "error": str(exc)}

    if aid == "colorprism":
        fg = str(payload.get("fg") or "#F8FAFC")
        bg = str(payload.get("bg") or "#0A0E17")
        try:
            return {"ok": True, "app_id": aid, "contrast": wcag_contrast_ratio(fg, bg)}
        except Exception as exc:
            return {"ok": False, "app_id": aid, "error": str(exc)}

    if aid == "pipewire_patchbay":
        return {"ok": True, "app_id": aid, "patchbay": _probe_pipewire_nodes()}

    if aid == "gpu_thermal_dyno":
        return {"ok": True, "app_id": aid, "dyno": _probe_gpu_thermal()}

    if aid == "statsgate":
        b_c = int(payload.get("b", 14))
        c_c = int(payload.get("c", 2))
        return {"ok": True, "app_id": aid, "mcnemar": mcnemar_exact_pvalue(b_c, c_c)}

    if aid == "nuclide_chart":
        q = str(payload.get("query") or "").strip().lower()
        hits = [
            {"symbol": sym, **meta}
            for sym, meta in _NUCLIDE_SAMPLE_DB.items()
            if not q or q in sym.lower() or q in str(meta["decay"]).lower()
        ]
        return {"ok": True, "app_id": aid, "nuclides": hits}

    if aid == "hexlens":
        text = str(payload.get("text") or "Nuclide Research |||")
        raw = text.encode("utf-8")
        hex_str = " ".join(f"{b:02X}" for b in raw[:256])
        b64 = base64.b64encode(raw).decode("ascii")
        return {
            "ok": True,
            "app_id": aid,
            "bytes": len(raw),
            "hex": hex_str,
            "base64": b64,
            "hashes": compute_hashes(text),
        }

    if aid == "sqlite_studio_gem":
        return {"app_id": aid, **_run_sqlite_readonly(str(payload.get("sql") or ""))}

    if aid == "markdown_press":
        md = str(payload.get("markdown") or "# Nuclide Memo\n\n- Zero-CDN strict CSP\n- Local-first compilation")
        return {"ok": True, "app_id": aid, "html": _safe_markdown_to_html(md), "chars": len(md)}

    # Universal runner for all remaining 90+ Store expansion apps
    args_list = payload.get("args")
    if isinstance(args_list, str):
        args_list = args_list.split()
    elif not isinstance(args_list, list):
        args_list = []
    return run_store_app(aid, [str(x) for x in args_list], store_root=store_root)


_WB_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GEM App Store Workbenches &middot; Nuclide Research |||</title>
  <link rel="stylesheet" href="/wb.css">
</head>
<body>
  <header class="wb-head">
    <div class="wb-brand">
      <span class="wb-title">GEM App Store Workbenches</span>
      <span class="wb-sub">100 Local-First Obsidian Apps &middot; SHA-384 .gemss.zip Bundles &middot; Nuclide Research <span class="tb">|</span><span class="tw">|</span><span class="tp">|</span></span>
    </div>
    <div class="wb-pills">
      <span class="pill pill-b" id="pill-total">101 Expansion Apps</span>
      <span class="pill pill-p">Zero-CDN &middot; Strict CSP</span>
    </div>
  </header>

  <main class="wb-layout">
    <aside class="wb-rail">
      <input id="wb-search" class="inp" type="text" placeholder="Filter 100 apps (kanban, rpn, sql, sha384...)" aria-label="Search workbenches">
      <div class="wb-cat-strip" id="wb-cats"></div>
      <div class="wb-app-list" id="wb-list"></div>
    </aside>

    <section class="wb-stage">
      <div class="card wb-hero">
        <div class="wb-hero-row">
          <div>
            <h2 id="cur-title">Kanban Rail</h2>
            <p id="cur-desc" class="muted"></p>
          </div>
          <div class="wb-actions">
            <span class="pill pill-b" id="cur-cat">Productivity</span>
            <button id="btn-export-bundle" class="btn btn-p" type="button">Seal .gemss.zip</button>
          </div>
        </div>
        <div id="bundle-receipt" class="receipt hidden"></div>
      </div>

      <div class="card wb-pane" id="pane-host"></div>
    </section>
  </main>
  <script src="/wb.js"></script>
</body>
</html>
"""

_WB_CSS = """
:root { --bg: #03050A; --surf: #0A0E17; --well: #060911; --ink: #F8FAFC; --muted: #94A3B8; --b: rgba(255,255,255,0.11); --blue: #38BDF8; --pink: #F472B6; --ok: #81C995; }
* { box-sizing: border-box; }
.hidden { display: none !important; }
html, body { margin: 0; padding: 0; min-height: 100%; background: var(--bg); color: var(--ink); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 13.5px; }
.wb-head { position: relative; display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; padding: 12px 20px; border-bottom: 1px solid var(--b); background: rgba(6,9,17,0.94); }
.wb-head::before { content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px; background: linear-gradient(90deg, #1D4ED8, #60A5FA, #E5E7EB, #F472B6, #EC4899); }
.wb-title { font-weight: 700; font-size: 1.08rem; margin-right: 10px; }
.wb-sub { color: var(--muted); font-size: 0.82rem; }
.tb { color: #60A5FA; } .tw { color: #FFF; } .tp { color: #F472B6; }
.wb-pills { display: flex; gap: 8px; flex-wrap: wrap; }
.pill { font-family: ui-monospace, monospace; font-size: 0.72rem; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--b); background: var(--surf); }
.pill-b { border-color: rgba(56,189,248,0.45); color: var(--blue); }
.pill-p { border-color: rgba(244,114,182,0.45); color: var(--pink); }
.wb-layout { display: grid; grid-template-columns: 310px minmax(0, 1fr); gap: 16px; padding: 16px 20px; max-width: 1560px; margin: 0 auto; }
.wb-rail, .wb-stage { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.card { background: var(--surf); border: 1px solid var(--b); border-radius: 14px; padding: 14px 16px; }
.wb-hero-row { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
h2, h3 { margin: 0 0 6px; }
.muted { color: var(--muted); margin: 0; font-size: 0.83rem; }
.inp, textarea { width: 100%; padding: 8px 11px; border-radius: 10px; border: 1px solid var(--b); background: var(--well); color: var(--ink); font-size: 0.82rem; font-family: inherit; }
.mono-pre { background: var(--well); border: 1px solid var(--b); border-radius: 10px; padding: 10px 12px; font-family: ui-monospace, monospace; font-size: 0.75rem; white-space: pre-wrap; word-break: break-word; overflow-x: auto; max-height: 360px; }
.wb-cat-strip { display: flex; gap: 5px; flex-wrap: wrap; }
.cat-btn { padding: 5px 9px; border-radius: 999px; border: 1px solid var(--b); background: var(--well); color: var(--muted); font-size: 0.70rem; cursor: pointer; }
.cat-btn.active { border-color: var(--blue); color: #FFF; background: rgba(37,99,235,0.22); }
.wb-app-list { display: flex; flex-direction: column; gap: 5px; max-height: 620px; overflow-y: auto; }
.app-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 10px; border: 1px solid var(--b); background: var(--well); color: var(--ink); text-align: left; cursor: pointer; }
.app-row.active { border-color: var(--pink); background: rgba(236,72,153,0.14); }
.app-row-cat { font-family: ui-monospace, monospace; font-size: 0.65rem; color: var(--muted); }
.wb-actions { display: flex; gap: 8px; align-items: center; }
.btn { padding: 8px 13px; border-radius: 10px; border: 1px solid var(--b); background: var(--well); color: var(--ink); font-weight: 600; font-size: 0.78rem; cursor: pointer; white-space: nowrap; }
.btn-b { background: linear-gradient(180deg, #3B82F6, #1D4ED8); border-color: rgba(147,197,253,0.5); color: #FFF; }
.btn-p { background: linear-gradient(180deg, #EC4899, #BE185D); border-color: rgba(249,168,212,0.5); color: #FFF; }
.row { display: flex; gap: 8px; align-items: center; margin-bottom: 10px; }
.kanban-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.lane { background: var(--well); border: 1px solid var(--b); border-radius: 12px; padding: 10px; min-height: 200px; }
.k-card { background: var(--surf); border: 1px solid var(--b); border-radius: 9px; padding: 8px; margin-top: 7px; font-size: 0.80rem; }
.k-acts { display: flex; gap: 5px; margin-top: 6px; }
.receipt { margin-top: 10px; padding: 8px 11px; border-radius: 9px; background: rgba(129,201,149,0.12); border: 1px solid rgba(129,201,149,0.4); font-family: ui-monospace, monospace; font-size: 0.73rem; color: var(--ok); }
.split-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.preview-box { background: var(--well); border: 1px solid var(--b); border-radius: 10px; padding: 12px; min-height: 180px; }
.data-tbl { width: 100%; border-collapse: collapse; font-family: ui-monospace, monospace; font-size: 0.76rem; }
.data-tbl th, .data-tbl td { border-bottom: 1px solid var(--b); padding: 6px 8px; text-align: left; }
@media (max-width: 960px) { .wb-layout { grid-template-columns: 1fr; } .kanban-grid, .split-2 { grid-template-columns: 1fr; } }
"""

_WB_JS = """
(function () {
  "use strict";
  const qs = new URLSearchParams(window.location.search);
  const token = qs.get("t") || "";
  let apps = [];
  let activeCat = "All";
  let activeId = qs.get("app") || "kanban_rail";
  const $ = (id) => document.getElementById(id);

  async function api(path, body) {
    const res = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: { "Content-Type": "application/json", "X-WB-Token": token },
      body: body ? JSON.stringify(body) : undefined,
    });
    return res.json();
  }

  function renderList() {
    const q = ($("wb-search").value || "").trim().toLowerCase();
    const list = $("wb-list");
    list.textContent = "";
    const filtered = apps.filter((a) => {
      if (activeCat !== "All" && a.category !== activeCat) return false;
      if (!q) return true;
      return a.title.toLowerCase().includes(q) || a.app_id.includes(q) || a.description.toLowerCase().includes(q);
    });
    filtered.forEach((a) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "app-row" + (a.app_id === activeId ? " active" : "");
      const t = document.createElement("span");
      t.textContent = a.title;
      const c = document.createElement("span");
      c.className = "app-row-cat";
      c.textContent = a.is_flagship_wb ? "STUDIO" : a.category.split(" ")[0];
      b.append(t, c);
      b.addEventListener("click", () => selectApp(a.app_id));
      list.appendChild(b);
    });
  }

  async function selectApp(aid) {
    activeId = aid;
    const spec = apps.find((a) => a.app_id === aid) || apps[0];
    if (!spec) return;
    $("cur-title").textContent = spec.title;
    $("cur-desc").textContent = spec.description;
    $("cur-cat").textContent = spec.category;
    $("bundle-receipt").classList.add("hidden");
    renderList();
    await renderWorkbench(spec);
  }

  async function renderWorkbench(spec) {
    const host = $("pane-host");
    host.textContent = "";

    if (spec.app_id === "kanban_rail") {
      const row = document.createElement("div"); row.className = "row";
      const inp = document.createElement("input"); inp.className = "inp"; inp.placeholder = "New task title...";
      const add = document.createElement("button"); add.type = "button"; add.className = "btn btn-b"; add.textContent = "Add Card";
      const grid = document.createElement("div"); grid.className = "kanban-grid";
      const drawBoard = (b) => {
        grid.textContent = "";
        (b.columns || []).forEach((col) => {
          const lane = document.createElement("div"); lane.className = "lane";
          const h = document.createElement("h3"); h.textContent = col; lane.appendChild(h);
          (b.cards || []).filter((c) => c.lane === col).forEach((c) => {
            const card = document.createElement("div"); card.className = "k-card";
            card.textContent = c.title;
            const acts = document.createElement("div"); acts.className = "k-acts";
            const nxt = col === "Backlog" ? "In Progress" : (col === "In Progress" ? "Done" : "Backlog");
            const mb = document.createElement("button"); mb.type = "button"; mb.className = "btn"; mb.textContent = `-> ${nxt}`;
            mb.addEventListener("click", async () => { const r = await api("/api/run/kanban_rail", { op: "move", id: c.id, lane: nxt }); drawBoard(r.board); });
            const db = document.createElement("button"); db.type = "button"; db.className = "btn"; db.textContent = "Del";
            db.addEventListener("click", async () => { const r = await api("/api/run/kanban_rail", { op: "delete", id: c.id }); drawBoard(r.board); });
            acts.append(mb, db); card.appendChild(acts); lane.appendChild(card);
          });
          grid.appendChild(lane);
        });
      };
      add.addEventListener("click", async () => {
        if (!inp.value.trim()) return;
        const r = await api("/api/run/kanban_rail", { op: "add", title: inp.value.trim(), lane: "Backlog" });
        inp.value = ""; drawBoard(r.board);
      });
      row.append(inp, add); host.append(row, grid);
      const init = await api("/api/run/kanban_rail", { op: "get" });
      drawBoard(init.board);
      return;
    }

    if (spec.app_id === "omnicalc_rpn") {
      const row = document.createElement("div"); row.className = "row";
      const inp = document.createElement("input"); inp.className = "inp"; inp.value = "3 4 + 2 * pi *";
      const go = document.createElement("button"); go.type = "button"; go.className = "btn btn-b"; go.textContent = "Evaluate RPN";
      const pre = document.createElement("pre"); pre.className = "mono-pre";
      const run = async () => { const r = await api("/api/run/omnicalc_rpn", { expr: inp.value }); pre.textContent = JSON.stringify(r, null, 2); };
      go.addEventListener("click", run);
      row.append(inp, go); host.append(row, pre); run(); return;
    }

    if (spec.app_id === "colorprism") {
      const row = document.createElement("div"); row.className = "row";
      const fg = document.createElement("input"); fg.className = "inp"; fg.value = "#F8FAFC";
      const bg = document.createElement("input"); bg.className = "inp"; bg.value = "#0A0E17";
      const go = document.createElement("button"); go.type = "button"; go.className = "btn btn-b"; go.textContent = "Check WCAG";
      const pre = document.createElement("pre"); pre.className = "mono-pre";
      const run = async () => { const r = await api("/api/run/colorprism", { fg: fg.value, bg: bg.value }); pre.textContent = JSON.stringify(r, null, 2); };
      go.addEventListener("click", run);
      row.append(fg, bg, go); host.append(row, pre); run(); return;
    }

    if (spec.app_id === "statsgate") {
      const row = document.createElement("div"); row.className = "row";
      const bIn = document.createElement("input"); bIn.className = "inp"; bIn.value = "18";
      const cIn = document.createElement("input"); cIn.className = "inp"; cIn.value = "2";
      const go = document.createElement("button"); go.type = "button"; go.className = "btn btn-b"; go.textContent = "McNemar Exact p";
      const pre = document.createElement("pre"); pre.className = "mono-pre";
      const run = async () => { const r = await api("/api/run/statsgate", { b: Number(bIn.value), c: Number(cIn.value) }); pre.textContent = JSON.stringify(r, null, 2); };
      go.addEventListener("click", run);
      row.append(bIn, cIn, go); host.append(row, pre); run(); return;
    }

    if (spec.app_id === "markdown_press") {
      const split = document.createElement("div"); split.className = "split-2";
      const ta = document.createElement("textarea"); ta.rows = 10; ta.value = "# Nuclide Research |||\\n\\n- **Cosmos** Unified 3D Open Reality\\n- 100 local GEM Store apps with `SHA-384` bundles";
      const prev = document.createElement("div"); prev.className = "preview-box";
      const renderMd = async () => {
        const r = await api("/api/run/markdown_press", { markdown: ta.value });
        prev.innerHTML = r.html || "";
      };
      ta.addEventListener("input", renderMd);
      split.append(ta, prev); host.appendChild(split); renderMd(); return;
    }

    if (spec.app_id === "sqlite_studio_gem") {
      const row = document.createElement("div"); row.className = "row";
      const inp = document.createElement("input"); inp.className = "inp"; inp.value = "SELECT category, COUNT(*) AS apps FROM gem_apps GROUP BY category ORDER BY apps DESC;";
      const go = document.createElement("button"); go.type = "button"; go.className = "btn btn-b"; go.textContent = "Run SQL";
      const pre = document.createElement("pre"); pre.className = "mono-pre";
      const run = async () => { const r = await api("/api/run/sqlite_studio_gem", { sql: inp.value }); pre.textContent = JSON.stringify(r, null, 2); };
      go.addEventListener("click", run);
      row.append(inp, go); host.append(row, pre); run(); return;
    }

    // Universal interactive runner (covers hexlens, nuclide_chart, pipewire_patchbay, gpu_thermal_dyno, and all 90+ apps)
    const row = document.createElement("div"); row.className = "row";
    const inp = document.createElement("input"); inp.className = "inp";
    inp.placeholder = spec.app_id === "hexlens" ? "Text to inspect in Hex/Base64/SHA-384..." : "Optional arguments or query...";
    const go = document.createElement("button"); go.type = "button"; go.className = "btn btn-b"; go.textContent = "Run Locally";
    const pre = document.createElement("pre"); pre.className = "mono-pre";
    const run = async () => {
      const body = spec.app_id === "hexlens" ? { text: inp.value || "Nuclide Research |||" }
                 : spec.app_id === "nuclide_chart" ? { query: inp.value }
                 : { args: inp.value };
      const r = await api(`/api/run/${encodeURIComponent(spec.app_id)}`, body);
      pre.textContent = JSON.stringify(r, null, 2);
    };
    go.addEventListener("click", run);
    row.append(inp, go); host.append(row, pre); run();
  }

  $("btn-export-bundle").addEventListener("click", async () => {
    const r = await api("/api/bundle", { app_id: activeId });
    const rec = $("bundle-receipt");
    rec.classList.remove("hidden");
    if (r.ok && r.bundles && r.bundles[0]) {
      const b = r.bundles[0];
      rec.textContent = `VERIFIED .gemss.zip (${b.bytes} B) · SHA-384: ${b.sha384.slice(0, 32)}... · ${b.bundle_path}`;
    } else {
      rec.textContent = r.error || "Bundle export failed";
    }
  });

  $("wb-search").addEventListener("input", renderList);

  async function init() {
    const res = await api("/api/apps");
    apps = res.apps || [];
    $("pill-total").textContent = `${apps.length} Expansion Apps`;
    const cats = ["All", ...(res.categories || [])];
    const cs = $("wb-cats"); cs.textContent = "";
    cats.forEach((c) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "cat-btn" + (c === activeCat ? " active" : "");
      b.textContent = c;
      b.addEventListener("click", () => {
        activeCat = c;
        cs.querySelectorAll(".cat-btn").forEach((x) => x.classList.toggle("active", x.textContent === c));
        renderList();
      });
      cs.appendChild(b);
    });
    selectApp(activeId);
  }
  init();
})();
"""


class GemStoreWorkbenchServer:
    """Loopback-only authenticated strict-CSP Workbench Host for all 100+ GEM Store Apps."""

    def __init__(self, *, store_root: Path = DEFAULT_STORE_ROOT, port: int = 0) -> None:
        self.store_root = Path(store_root)
        self.token = secrets.token_urlsafe(20)
        self.port = int(port)
        self._httpd: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def start(self) -> str:
        srv_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                return

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Security-Policy", _STRICT_CSP)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _auth(self, parsed: urllib.parse.ParseResult) -> bool:
                qs = urllib.parse.parse_qs(parsed.query)
                t = self.headers.get("X-WB-Token") or (qs.get("t", [""])[0])
                return secrets.compare_digest(str(t), srv_ref.token)

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon")
                    return
                if parsed.path == "/wb.css":
                    self._send(200, _WB_CSS.encode("utf-8"), "text/css; charset=utf-8")
                    return
                if parsed.path == "/wb.js":
                    self._send(200, _WB_JS.encode("utf-8"), "application/javascript; charset=utf-8")
                    return
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                if parsed.path in ("/", "/index.html"):
                    self._send(200, _WB_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if parsed.path == "/api/apps":
                    payload = {
                        "ok": True,
                        "categories": list(STORE_CATEGORIES),
                        "top_workbenches": list(TOP_WORKBENCH_IDS),
                        "apps": [
                            {
                                "app_id": s.app_id,
                                "title": s.title,
                                "category": s.category,
                                "description": s.description,
                                "tool_kind": s.tool_kind,
                                "is_flagship_wb": s.app_id in TOP_WORKBENCH_IDS,
                            }
                            for s in STORE_EXPANSION_APPS
                        ],
                    }
                    self._send(200, json.dumps(payload).encode("utf-8"), "application/json")
                    return
                self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if not self._auth(parsed):
                    self._send(403, b'{"ok":false,"error":"unauthorized"}', "application/json")
                    return
                clen = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(min(clen, 65536)) if clen > 0 else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send(400, b'{"ok":false,"error":"bad_json"}', "application/json")
                    return
                if parsed.path.startswith("/api/run/"):
                    aid = urllib.parse.unquote(parsed.path.split("/api/run/", 1)[1])
                    out = execute_workbench_action(aid, data, store_root=srv_ref.store_root)
                    self._send(200, json.dumps(out).encode("utf-8"), "application/json")
                    return
                if parsed.path == "/api/bundle":
                    aid = str(data.get("app_id") or "")
                    if aid not in STORE_EXPANSION_BY_ID:
                        self._send(400, b'{"ok":false,"error":"unknown_app"}', "application/json")
                        return
                    out = build_expansion_bundles(srv_ref.store_root / "bundles", app_ids=[aid])
                    self._send(200, json.dumps(out).encode("utf-8"), "application/json")
                    return
                self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")

        self._httpd = http.server.ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gem-store-workbenches", description="GEM App Store Interactive Workbenches & .gemss.zip Bundles")
    sub = parser.add_subparsers(dest="cmd")
    p_launch = sub.add_parser("launch", help="Start interactive Obsidian Workbench host")
    p_launch.add_argument("app_id", nargs="?", default="kanban_rail")
    p_launch.add_argument("--no-browser", action="store_true")
    p_launch.add_argument("--port", type=int, default=0)
    p_bnd = sub.add_parser("build-bundles", help="Build & SHA-384 verify .gemss.zip bundles")
    p_bnd.add_argument("--out", default=str(DEFAULT_STORE_ROOT / "bundles"))
    p_bnd.add_argument("--apps", nargs="*", default=None)

    ns = parser.parse_args(argv)
    if ns.cmd == "build-bundles":
        rep = build_expansion_bundles(ns.out, app_ids=ns.apps or None)
        print(json.dumps(rep, indent=2))
        return 0
    srv = GemStoreWorkbenchServer(port=getattr(ns, "port", 0))
    url = srv.start()
    aid = getattr(ns, "app_id", "kanban_rail")
    full_url = f"{url}&app={urllib.parse.quote(aid)}"
    print(json.dumps({"ok": True, "url": full_url, "app_id": aid}, indent=2), flush=True)
    if not getattr(ns, "no_browser", False):
        try:
            webbrowser.open(full_url)
        except Exception:
            pass
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        srv.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
