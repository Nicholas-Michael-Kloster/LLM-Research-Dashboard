"""Headless Qt6 (QT_QPA_PLATFORM=offscreen) parity tests for GEM Models & Security Tools."""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from caustic.events import CausticSession
from caustic.isotope_fusion_studio import (
    LabPartnerRegistry,
    export_cgem_recipe,
    load_cgem_recipe,
)
from caustic.lauren_brain_merger import quantize_q8_0_array
from caustic.qt_app import GemQtWindow, QtWidgets
from caustic.qt_lab_partners_ui import (
    QtCreateModelsWidget,
    QtLabPartnersWidget,
    QtSecurityToolsWidget,
    _QtHfPublishDialog,
)

_QAPP = None


def _ensure_qapp():
    global _QAPP
    if _QAPP is None:
        _QAPP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["gem-qt-test"])
    return _QAPP


def _write_tiny_q8(path: Path, seed: int = 1) -> Path:
    rng = np.random.default_rng(seed)
    w_mat = rng.normal(0.0, 0.2, size=(8, 32)).astype(np.float32)
    w_norm = rng.uniform(0.9, 1.1, size=(32,)).astype(np.float32)
    raw_mat = quantize_q8_0_array(w_mat)
    raw_norm = w_norm.tobytes()

    def _ps(s: str) -> bytes:
        b = s.encode("utf-8")
        return struct.pack("<Q", len(b)) + b

    kvs = [
        ("general.architecture", 8, _ps("llama")),
        ("general.alignment", 4, struct.pack("<I", 32)),
        ("tokenizer.chat_template", 8, _ps("{% for m in messages %}{{ m.content }}{% endfor %}")),
    ]
    align_up = lambda v: ((v + 31) // 32) * 32
    hdr = bytearray(b"GGUF")
    hdr.extend(struct.pack("<IQQ", 3, 2, len(kvs)))
    for k, vt, vb in kvs:
        hdr.extend(_ps(k))
        hdr.extend(struct.pack("<I", vt))
        hdr.extend(vb)
    hdr.extend(_ps("blk.0.attn_q.weight"))
    hdr.extend(struct.pack("<I", 2))
    hdr.extend(struct.pack("<QQ", 32, 8))
    hdr.extend(struct.pack("<IQ", 8, 0))
    hdr.extend(_ps("blk.0.attn_norm.weight"))
    hdr.extend(struct.pack("<I", 1))
    hdr.extend(struct.pack("<Q", 32))
    hdr.extend(struct.pack("<IQ", 0, align_up(len(raw_mat))))
    hdr.extend(b"\x00" * (align_up(len(hdr)) - len(hdr)))

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        fh.write(hdr)
        fh.write(raw_mat)
        fh.write(b"\x00" * (align_up(len(raw_mat)) - len(raw_mat)))
        fh.write(raw_norm)
    return path


def test_qt_modules_hygiene_zero_em_dashes_and_no_personal_paths() -> None:
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for name in ("qt_app.py", "qt_lab_partners_ui.py"):
        txt = (src_dir / name).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash in {name}"
        assert "/home/cowboy" not in txt, f"Hardcoded personal path in {name}"


def test_qt_create_models_sliders_recipes_and_f14(tmp_path: Path) -> None:
    _ensure_qapp()
    reg = LabPartnerRegistry(tmp_path / "reg.json")
    w = QtCreateModelsWidget(registry=reg)
    g1 = _write_tiny_q8(tmp_path / "iso_a.gguf", seed=1)
    g2 = _write_tiny_q8(tmp_path / "iso_b.gguf", seed=2)

    w.add_local_isotope({"name": g1.name, "path": str(g1), "size_gb": 0.01, "architecture": "llama", "tensor_count": 2})
    w.add_local_isotope({"name": g2.name, "path": str(g2), "size_gb": 0.01, "architecture": "llama", "tensor_count": 2})
    w.set_wizard_stage(2)
    w.chk_manual_w.setChecked(True)

    # Adjust slider and verify exact normalized sum == 1.0
    keys = [x["key"] for x in w._selected_isotopes]
    w._manual_sliders[keys[0]][0].setValue(75)
    w._manual_sliders[keys[1]][0].setValue(25)
    rec = w.collect_recipe()
    assert rec["use_manual_weights"] is True
    assert abs(sum(rec["manual_weights"].values()) - 1.0) < 1e-6
    assert rec["manual_weights"][keys[0]] == 0.75

    # Roundtrip .cgem.json
    rf = tmp_path / "qt_test.cgem.json"
    export_cgem_recipe(rec, rf)
    loaded = load_cgem_recipe(rf)
    assert loaded["sha384_valid"] is True
    w.apply_loaded_recipe(loaded["recipe"])
    assert w.ent_name.text() == rec["name"]

    # Mixed-F16 LoRA F14 proof
    f14 = w.run_f14_proof()
    assert f14["f14_erasure_detected"] is True
    assert f14["f16_cos_retention"] > 0.99
    w.close()


def test_qt_lab_partners_pairing_and_hf_dry_run(tmp_path: Path) -> None:
    _ensure_qapp()
    reg = LabPartnerRegistry(tmp_path / "reg.json")
    reg.upsert_partner({
        "partner_id": "alpha-llama",
        "name": "Alpha Llama",
        "role_label": "Reviewer",
        "architecture": "llama",
        "vendor_family": "llama",
        "ollama_tag": "alpha-llama:latest",
        "promoted_to_latest": True,
        "applied_weights": {"a.gguf": 0.5, "b.gguf": 0.5},
    })
    reg.upsert_partner({
        "partner_id": "beta-gemma",
        "name": "Beta Gemma",
        "role_label": "Math Partner",
        "architecture": "gemma3",
        "vendor_family": "gemma3",
        "ollama_tag": "beta-gemma:latest",
        "promoted_to_latest": True,
        "applied_weights": {"c.gguf": 0.6, "d.gguf": 0.4},
    })

    paired: list[tuple[str, str]] = []
    lp = QtLabPartnersWidget(
        registry=reg,
        auto_import_existing=False,
        on_pair_duo=lambda t, p: paired.append((t, p)),
    )
    assert lp.tbl_partners.rowCount() == 2
    res = lp.pair_cross_family_duo()
    assert res["ok"] is True
    assert res["gamma_id_independent"] is True
    assert len(paired) == 1

    # Dry-run HF publish dialog preview
    dlg = _QtHfPublishDialog(reg.get_partner("alpha-llama"), reg)
    dlg.ent_repo.setText("Frontal-Lobe/alpha-llama-gem")
    prev = dlg.refresh_preview()
    assert prev["ok"] is True
    assert prev["dry_run"] is True
    assert "Nuclide Research |||" in dlg.txt_preview.toPlainText()
    dlg.close()
    lp.close()


def test_qt_security_tools_and_main_window_parity(tmp_path: Path) -> None:
    _ensure_qapp()
    sec = QtSecurityToolsWidget()
    f14 = sec.run_f14()
    assert f14["f16_cos_retention"] > 0.99
    env = sec.run_fuse_env()
    assert "weights_root" in env
    cfg = sec.refresh_mcp_config()
    assert "mcpServers" in cfg
    parsed_txt = json.loads(sec.txt_mcp_cfg.toPlainText())
    assert "gem-mcp" in parsed_txt["mcpServers"]
    sec.close()

    sess = CausticSession(session_dir=tmp_path / "qt_sess")
    win = GemQtWindow(session=sess, cwd=str(tmp_path))
    tab_names = [win.right_tabs.tabText(i) for i in range(win.right_tabs.count())]
    assert "Models" in tab_names
    assert "Security" in tab_names
    for mode in ("catalog", "create", "partners"):
        win.set_models_mode(mode)
    win.close()
