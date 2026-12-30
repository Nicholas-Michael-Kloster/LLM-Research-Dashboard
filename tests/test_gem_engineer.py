"""Unit & offline integration tests for GEM Engineer (Isotope Fusion / CGEM monomodel)."""
from __future__ import annotations

from pathlib import Path

from caustic.gem_engineer import (
    GEM_ENGINEER_CONTRACT,
    GEM_ENGINEER_DUEL_SUITE,
    GemEngineerEvolutionLedger,
    audit_gem_engineer_output,
    build_gem_engineer_modelfile,
    compute_engineer_isotope_weights,
    gem_engineer_ask,
    gem_engineer_status,
    record_gem_engineer_evolution_event,
    run_gem_engineer_isotope_tournament,
    verify_gem_engineer_python_code,
    verify_gem_engineer_web_ui,
)
from caustic.lauren_brain_merger import ISOTOPE_FUSION_NAME, ISOTOPE_FUSION_TECHNICAL_NAME

_REFERENCE_BOOKMARK_CODE = """```python
from urllib.parse import urlparse


def sanitize_bookmark_url(raw: str):
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        return None
    if not parsed.hostname:
        return None
    return cleaned


def extract_chromium_bookmarks(doc: dict):
    out = []
    seen = set()
    roots = doc.get("roots", {}) if isinstance(doc, dict) else {}

    def _walk(node, folder_name):
        if not isinstance(node, dict):
            return
        ntype = node.get("type")
        if ntype == "url":
            url = sanitize_bookmark_url(node.get("url", ""))
            if url and url not in seen:
                seen.add(url)
                title = str(node.get("name") or "").strip()
                if not title:
                    title = urlparse(url).hostname or url
                out.append({"title": title, "url": url, "folder": folder_name})
        elif ntype == "folder" or isinstance(node.get("children"), list):
            next_folder = str(node.get("name") or folder_name or "Bookmarks").strip()
            for child in node.get("children") or []:
                _walk(child, next_folder)

    for key in ("bookmark_bar", "other", "synced"):
        if key in roots:
            _walk(roots[key], key)
    return out
```"""


def test_python_sandbox_accepts_reference_and_rejects_unsafe_code() -> None:
    ok = verify_gem_engineer_python_code(_REFERENCE_BOOKMARK_CODE)
    assert ok["ast_ok"] is True
    assert ok["exec_ok"] is True
    assert ok["passed_tests"] == 6
    assert ok["violations"] == []

    bad = verify_gem_engineer_python_code("```python\nimport os\ndef sanitize_bookmark_url(x): return x\n```")
    assert bad["ast_ok"] is False
    assert any("forbidden_import:os" in v for v in bad["violations"])


def test_web_ui_csp_gate_enforces_zero_inline_zero_cdn_zero_ellipse() -> None:
    good_html = (
        "<style>.bm-card{background:#14161D;color:#F8F9FA;border:1px solid #60A5FA;}"
        ".bm-btn{min-height:44px;background:#0B0B0D;color:#F472B6;}</style>"
        "<section class='bm-grid'><button class='bm-btn'>Import Bookmarks</button></section>"
    )
    aud = audit_gem_engineer_output(
        good_html,
        mode="web_ui",
        required_groups=GEM_ENGINEER_DUEL_SUITE[4]["required_groups"],
    )
    assert aud["clean"] is True
    assert aud["score"] == 100
    assert aud["ui_check"]["csp_ok"] is True

    bad_ui = verify_gem_engineer_web_ui(
        '<div style="color:red" onclick="x()"><img src="https://cdn.example.com/a.js"><svg><ellipse/></svg></div>'
    )
    assert bad_ui["csp_ok"] is False
    assert set(bad_ui["violations"]) == {
        "csp_inline_style_forbidden",
        "csp_inline_event_forbidden",
        "external_cdn_forbidden",
        "svg_ellipse_forbidden",
    }


def test_audit_blocks_em_dash_slang_and_gem_dashboard_misnaming() -> None:
    bad = audit_gem_engineer_output(
        "GEM Dashboard stops confident bluffing \u2014 revolutionary seamlessly!",
        mode="general",
    )
    assert bad["clean"] is False
    assert "em_dash_forbidden" in bad["violations"]
    assert "gem_dashboard_misnaming" in bad["violations"]
    assert "informal_slang_bluffing" in bad["violations"]
    assert "hype_slop" in bad["violations"]


def test_compute_engineer_isotope_weights_filters_weak_and_caps_share() -> None:
    models = {
        "iso_a": {"mean_score": 96.0, "mean_phi4": 0.91, "pass_rate": 1.0},
        "iso_b": {"mean_score": 92.0, "mean_phi4": 0.88, "pass_rate": 0.83},
        "iso_c": {"mean_score": 88.0, "mean_phi4": 0.85, "pass_rate": 0.83},
        "iso_d": {"mean_score": 40.0, "mean_phi4": 0.60, "pass_rate": 0.0},
    }
    res = compute_engineer_isotope_weights(
        models,
        ["iso_a", "iso_b", "iso_c", "iso_d"],
        min_score_floor=65.0,
        max_single_share=0.40,
    )
    assert res["process_name"] == ISOTOPE_FUSION_NAME
    assert res["technical_name"] == ISOTOPE_FUSION_TECHNICAL_NAME
    assert res["weights"]["iso_d"] == 0.0
    assert "iso_d" in res["excluded"]
    assert res["weights"]["iso_a"] <= 0.4001
    assert abs(sum(res["weights"].values()) - 1.0) < 1e-6


def test_offline_tournament_modelfile_ledger_and_ask_loop(tmp_path: Path) -> None:
    ledger = GemEngineerEvolutionLedger(tmp_path / "ledger.jsonl")
    fake_answers = {
        "gtk_shell": "Canvas stays untouched; present RPC calls win.deiconify() + win.present(); GLib.idle_add marshals UI updates; loop-free pre(state) prevents re-entrancy.",
        "security": "Allowlist Bookmarks JSON only; never read Cookies, Login Data, or Local State; allow http:// and https:// while rejecting javascript: and file:; log SHA-384 receipt in $GEM_SESSION.",
        "code": _REFERENCE_BOOKMARK_CODE,
        "systems": "Validate Host 127.0.0.1 with 403; 0o600 token checked by hmac.compare_digest (401); HTTP 423 PAUSED_BY_HUMAN on MUTATING_ACTIONS while present stays allowed; block document.cookie and localStorage with 403.",
        "web_ui": "<style>.c{background:#0B0B0D;border-color:#14161D;color:#60A5FA}.b{color:#F472B6;min-height:44px}</style><button>Import Bookmarks</button>",
        "kernel": "Core-3 C99 kernel runs 0.385 us p99 across 11 C99 modules with SHA-384 WAL; Halbwachs C0_READY -> C1_ESCALATED -> C2_CONTAINED with pre(state); A_tau(p) and Phi_4 trigger Selective Abstention; Theorem 1 gamma_ID = 0 and measurement != evidence != belief update != action.",
    }

    def _infer(model: str, prompt: str, mode: str) -> dict:
        return {
            "content": fake_answers[mode],
            "elapsed_s": 0.1,
            "optics": {"has_logprobs": True, "mean_phi4": 0.92, "mean_a_tau": 1.05, "mean_entropy_nats": 0.12},
        }

    rep = run_gem_engineer_isotope_tournament(
        ["iso_1", "iso_2"],
        ledger=ledger,
        infer_fn=_infer,
        verbose=False,
    )
    assert rep["contract"] == GEM_ENGINEER_CONTRACT
    assert rep["process_name"] == "Isotope Fusion"
    assert rep["models"]["iso_1"]["pass_count"] == 6
    assert ledger.verify_chain()["valid"] is True

    fake_gguf = tmp_path / "brain.gguf"
    fake_gguf.write_bytes(b"GGUF")
    mf = build_gem_engineer_modelfile(fake_gguf, ledger=ledger, generation=1)
    assert "GEM Engineer Brain Generation: v1 | Process: Isotope Fusion" in mf
    assert "RENDERER qwen3.5" in mf

    hist = record_gem_engineer_evolution_event(
        {"generation": 1, "action": "genesis_isotope_fusion"},
        history_path=tmp_path / "gem_engineer_evolution_history.json",
    )
    assert hist["current_generation"] == 1

    ask_res = gem_engineer_ask(
        "Write bookmark parser",
        mode="code",
        required_groups=GEM_ENGINEER_DUEL_SUITE[2]["required_groups"],
        ledger=ledger,
        infer_fn=lambda _m, _p: {
            "content": _REFERENCE_BOOKMARK_CODE,
            "elapsed_s": 0.1,
            "optics": {"has_logprobs": True, "mean_phi4": 0.94, "mean_a_tau": 1.0},
        },
    )
    assert ask_res["clean"] is True
    assert ask_res["score"] == 100
    assert ask_res["code_check"]["exec_ok"] is True

    st = gem_engineer_status(root=tmp_path)
    assert st["process_name"] == "Isotope Fusion"
    assert st["generation"] == 1
    assert st["constitutional"]["advisory_only"] is True
    assert st["constitutional"]["sentience_claimed"] is False
