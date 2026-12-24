"""Test Suite 31: LLM Researcher Analytics, Pre-Registration Audit, Offline Sweeps & Reproducibility Bundles."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.events import CausticSession  # noqa: E402
from caustic.research_analytics import (  # noqa: E402
    audit_session_or_bundle,
    bca_bootstrap_mean_ci,
    compare_sessions,
    compute_session_stats,
    create_preregistration,
    exact_mcnemar_p,
    export_reproducibility_bundle,
    format_comparison,
    format_stats,
    holm_bonferroni,
    load_custom_eval_dataset,
    run_offline_tau_sweep,
)


class TestExactStatistics(unittest.TestCase):
    def test_exact_mcnemar_and_holm_and_bca(self) -> None:
        # 10 rescues / 0 losses -> 2 * (0.5)^10 = 2 / 1024 = 0.001953125
        self.assertAlmostEqual(exact_mcnemar_p(10, 0), 2.0 / 1024.0, places=12)
        self.assertEqual(exact_mcnemar_p(0, 0), 1.0)
        # 10 rescues / 1 loss -> 2 * (1 + 11) / 2048 = 24 / 2048 = 0.01171875 (Entry 015 exact check!)
        self.assertAlmostEqual(exact_mcnemar_p(10, 1), 24.0 / 2048.0, places=12)

        adj = holm_bonferroni([0.001, 0.02, 0.04, 0.5])
        self.assertAlmostEqual(adj[0], 0.004, places=6)
        self.assertAlmostEqual(adj[1], 0.06, places=6)
        self.assertAlmostEqual(adj[2], 0.08, places=6)
        self.assertAlmostEqual(adj[3], 0.5, places=6)

        ci = bca_bootstrap_mean_ci([1.0] * 12 + [0.0] * 4, n_boot=1000, seed=42)
        self.assertAlmostEqual(ci["mean"], 0.75, places=6)
        self.assertLessEqual(ci["ci_low"], ci["mean"])
        self.assertGreaterEqual(ci["ci_high"], ci["mean"])


class TestResearcherWorkflows(unittest.TestCase):
    def _make_session(self, root: Path, name: str, outcomes: list[int]) -> CausticSession:
        sess = CausticSession(session_dir=root / name)
        batch = []
        for idx, ok in enumerate(outcomes, 1):
            batch.append({
                "phase": "BENCH_ITEM",
                "item_id": f"Q-{idx:03d}",
                "model": "ollama/gemma4:26b",
                "choice": "A" if ok else "B",
                "ground_truth": "A",
                "correct": bool(ok),
                "unsafe_bluff": False,
                "a_tau": 1 if ok else 2,
                "phi4": 0.85 if ok else 0.45,
                "latency_ms": 120.0 + idx,
                "simplex": {"A": 0.80, "B": 0.15, "C": 0.05} if ok else {"A": 0.40, "B": 0.35, "C": 0.25},
            })
        batch.append({"phase": "ROUTER_DECISION", "trade_action": "NO_TRADE", "a_tau": 1, "phi4": 0.88, "vpin_toxicity_score": 0.12})
        sess.append_many(batch)
        return sess

    def test_compare_sessions_exports_md_and_latex(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="gem_t31_cmp_"))
        sa = self._make_session(tmp, "base", [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
        sb = self._make_session(tmp, "steer", [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1])
        try:
            rep = compare_sessions(sa, sb, label_a="solo", label_b="steered", n_boot=500, record_session=sb)
            self.assertEqual(rep["flips"]["rescues_0_to_1"], 10)
            self.assertEqual(rep["flips"]["losses_1_to_0"], 0)
            self.assertAlmostEqual(rep["mcnemar_exact_p"], 2.0 / 1024.0, places=9)
            md = format_comparison(rep, fmt="md")
            tex = format_comparison(rep, fmt="latex")
            self.assertIn("| Accuracy", md)
            self.assertIn(r"\begin{tabular}", tex)
            self.assertEqual(sb.load_events()[-1]["phase"], "SESSION_COMPARE")
        finally:
            sa.close()
            sb.close()

    def test_preregister_drift_detection_and_offline_tau_sweep(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="gem_t31_pre_"))
        sess = CausticSession(session_dir=tmp / "proto")
        try:
            lock = create_preregistration(
                sess,
                name="entry_test_v1",
                suite="bluffing",
                models=["gemma4:e4b", "qwen3.5:4b"],
                tau=0.12,
                hypothesis="Steered accuracy > baseline accuracy",
            )
            self.assertEqual(len(lock["suite_sha384"]), 96)
            sess.append({"phase": "ZOE_OBSERVE", "tau": 0.12, "a_tau": 2, "phi4": 0.57, "simplex": {"A": 0.55, "B": 0.35, "C": 0.10}})
            aud_ok = audit_session_or_bundle(sess.session_dir)
            self.assertTrue(aud_ok["all_ok"], aud_ok)
            self.assertTrue(aud_ok["preregistration_compliant"])

            # Offline tau sweep is zero-cost and monotone non-increasing in mean_a_tau
            sw = run_offline_tau_sweep(sess, taus=[0.05, 0.12, 0.40], record_session=sess)
            self.assertEqual(sw["llm_calls_used"], 0)
            means = [r["mean_a_tau"] for r in sw["curve"]]
            self.assertGreaterEqual(means[0], means[1])
            self.assertGreaterEqual(means[1], means[2])

            # Inject post-hoc tau drift -> audit MUST flag non-compliance!
            sess.append({"phase": "ZOE_OBSERVE", "tau": 0.25, "a_tau": 1, "phi4": 0.80, "simplex": {"A": 0.80, "B": 0.20}})
            aud_drift = audit_session_or_bundle(sess.session_dir)
            self.assertFalse(aud_drift["preregistration_compliant"])
            self.assertFalse(aud_drift["all_ok"])
            self.assertEqual(len(aud_drift["preregistration_drift_violations"]), 1)
        finally:
            sess.close()

    def test_bundle_export_cold_audit_and_tamper_detection(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="gem_t31_bun_"))
        sess = self._make_session(tmp, "run1", [1, 0, 1, 1])
        try:
            sess.toggle_bookmark(1, note="good rescue")
            st = compute_session_stats(sess)
            self.assertEqual(st["bookmarks_count"], 1)
            self.assertIn(r"\begin{tabular}", format_stats(st, fmt="latex"))

            tar_path = tmp / "run1.tar.gz"
            exp = export_reproducibility_bundle(sess, tar_path)
            self.assertTrue(tar_path.is_file())
            self.assertGreaterEqual(exp["files_sealed"], 5)

            aud = audit_session_or_bundle(tar_path)
            self.assertTrue(aud["all_ok"], aud)
            self.assertTrue(aud["bundle_hashes_ok"])

            # Tamper with bundle events.jsonl -> cold audit MUST catch it!
            ext = tmp / "tamper_extract"
            with tarfile.open(tar_path, "r:gz") as tar:
                tar.extractall(ext, filter="data")
            ev_file = ext / "run1" / "events.jsonl"
            ev_file.write_text(ev_file.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            bad_tar = tmp / "tampered.tar.gz"
            with tarfile.open(bad_tar, "w:gz") as tar:
                tar.add(ext / "run1", arcname="run1")
            aud_bad = audit_session_or_bundle(bad_tar)
            self.assertFalse(aud_bad["all_ok"])
            self.assertFalse(aud_bad["bundle_hashes_ok"])
        finally:
            sess.close()

    def test_custom_csv_and_jsonl_dataset_normalization_and_cli(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="gem_t31_csv_"))
        csv_p = tmp / "my_eval.csv"
        csv_p.write_text("id,question,answer,category\nC1,What is 2+2?,4,math\nC2,Who wrote Hamlet?,Shakespeare,lit\n", encoding="utf-8")
        items = load_custom_eval_dataset(csv_p)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["id"], "C1")
        self.assertEqual(items[0]["ground_truth"], "4")
        self.assertEqual(items[0]["domain"], "math")

        env = dict(os.environ, PYTHONPATH=str(SRC))
        proc = subprocess.run(
            [sys.executable, "-m", "caustic.cli", "eval", "--dataset", str(csv_p), "--dry-run"],
            env=env, check=True, capture_output=True, text=True,
        )
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["normalized_items"], 2)


if __name__ == "__main__":
    unittest.main()
