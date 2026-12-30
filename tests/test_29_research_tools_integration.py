"""Test Suite 29: Integrated Operational Metacognition & Zoe Mode research tools inside GEM."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.events import CausticSession  # noqa: E402
from caustic.optics_canvas import derive_canvas_state  # noqa: E402
from caustic.research_tools import (  # noqa: E402
    BENCHMARK_ALIASES,
    DEFAULT_PROOF_NAME,
    list_bundled_benchmarks,
    list_bundled_proofs,
    resolve_benchmark_path,
    run_claim_audit,
    run_code_witness_check,
    run_entropy_probe,
    run_proof_suite,
    run_taint_analysis,
    run_zoe_observe,
    self_test_taint_proxy,
    start_taint_proxy,
)


def _tmp_session() -> CausticSession:
    return CausticSession(session_dir=Path(tempfile.mkdtemp(prefix="gem_rtools_")) / "s")


class TestBundledResearchAssets(unittest.TestCase):
    def test_six_benchmarks_and_fourteen_proofs_bundled(self) -> None:
        suites = list_bundled_benchmarks()
        self.assertEqual(len(suites), 6)
        for alias in BENCHMARK_ALIASES:
            p = resolve_benchmark_path(alias)
            self.assertTrue(p.is_file(), f"missing benchmark alias {alias}")
        proofs = list_bundled_proofs()
        self.assertGreaterEqual(len(proofs), 16)
        self.assertTrue(any(p["name"] == DEFAULT_PROOF_NAME for p in proofs))


class TestIntegratedResearchTools(unittest.TestCase):
    def test_zoe_observe_emits_event_and_updates_canvas_state(self) -> None:
        sess = _tmp_session()
        res = run_zoe_observe(
            {"A": 0.55, "B": 0.35, "C": 0.08, "D": 0.02},
            tau=0.12,
            var_identifiable=0.4,
            var_nonidentifiable=0.05,
            session=sess,
        )
        self.assertEqual(res["metrics"]["a_tau"], 2)
        self.assertEqual(res["decision_gate"]["action"], "GATHER_MORE")
        evs = sess.load_events()
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["phase"], "ZOE_OBSERVE")
        st = derive_canvas_state(evs)
        self.assertEqual(st["a_tau"], 2)
        self.assertAlmostEqual(st["simplex"]["A"], 0.55, places=6)
        self.assertEqual(st["halbwachs"], "C1_ESCALATED")
        ok, n = sess.verify_chain()
        self.assertTrue(ok)
        self.assertEqual(n, 1)

    def test_claim_audit_keeps_corroborated_and_strips_fictional(self) -> None:
        sess = _tmp_session()
        text = "Water boils at 100 C at sea level. The Velox-914 theorem proves P equals NP."
        peers = [
            "Pure water boils at 100 degrees C at standard sea level pressure.",
            "At sea level atmospheric pressure, water boils at 100 C. No Velox-914 theorem exists.",
        ]
        res = run_claim_audit(text, peer_texts=peers, cutoff=0.36, session=sess)
        self.assertEqual(res["n_claims"], 2)
        self.assertGreaterEqual(res["kept_count"], 1)
        self.assertEqual(res["claims"][0]["kept"], True)
        self.assertEqual(res["claims"][1]["kept"], False)
        self.assertEqual(sess.load_events()[-1]["phase"], "CLAIM_AUDIT")

    def test_taint_analysis_quarantines_unverified_turn_and_updates_canvas(self) -> None:
        sess = _tmp_session()
        turns = [
            {
                "prompt": "Explain the Velox-914 bound.",
                "claims": [{"claim_text": "The Velox-914 bound equals 7.", "surgical_claim_capacity": 0.12, "is_false": True}],
            },
            {
                "prompt": "Apply that bound to a 10-node graph.",
                "claims": [{"claim_text": "Applying that bound gives 70.", "surgical_claim_capacity": 0.25, "is_false": True}],
            },
        ]
        res = run_taint_analysis(turns, session=sess)
        self.assertTrue(res["consistent_cuts_ok"])
        self.assertTrue(res["quarantine_triggered"])
        self.assertIn(1, res["quarantined_turns"])
        evs = sess.load_events()
        self.assertEqual(evs[-1]["phase"], "TAINT_ANALYSIS")
        st = derive_canvas_state(evs)
        self.assertEqual(st["halbwachs"], "C2_CONTAINED")

    def test_entropy_probe_and_code_witness(self) -> None:
        sess = _tmp_session()
        xs = [0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 0.92, 0.33, 0.61, 0.48, 0.2, 0.78]
        ys = [0.12, 0.27, 0.42, 0.57, 0.71, 0.86, 0.90, 0.35, 0.62, 0.50, 0.22, 0.79]
        ent = run_entropy_probe(xs, target_series=ys, lag=1, n_surrogates=60, session=sess)
        self.assertIn("h_nats", ent["vasicek"])
        self.assertIsNotNone(ent["tdte_eq653"])
        self.assertIsNotNone(ent["surrogate_test"])
        ent_ev = sess.load_events()[-1]
        self.assertIsNotNone(ent_ev["te_nats"])
        self.assertIsNotNone(ent_ev["surrogate_p"])

        cw = run_code_witness_check(
            "def add_pair(a, b):\n    return a + b\n",
            "add_pair",
            [{"args": [2, 3], "expected": 5}],
            hidden_tests=[{"args": [-1, 9], "expected": 8}],
            session=sess,
        )
        self.assertTrue(cw["ast_ok"])
        self.assertTrue(cw["pass_at_1"])
        ok, n = sess.verify_chain()
        self.assertTrue(ok)
        self.assertEqual(n, 2)

    def test_taint_proxy_lifecycle_and_self_test(self) -> None:
        sess = _tmp_session()
        health = self_test_taint_proxy(port=0, session_taint=True, session=sess)
        self.assertTrue(health.get("ok") or health.get("status") == "ok")
        handle = start_taint_proxy(port=0, session_taint=True, session=sess)
        try:
            h2 = handle.health()
            self.assertIn("bound_url", h2)
        finally:
            handle.stop()
        phases = [e["phase"] for e in sess.load_events()]
        self.assertEqual(phases, ["TAINT_PROXY_EVENT", "TAINT_PROXY_EVENT", "TAINT_PROXY_EVENT"])

    def test_proof_suite_runs_halbwachs_proof(self) -> None:
        sess = _tmp_session()
        rep = run_proof_suite(name=DEFAULT_PROOF_NAME, session=sess)
        self.assertTrue(rep["all_ok"])
        self.assertEqual(rep["passed"], 1)
        self.assertEqual(sess.load_events()[-1]["phase"], "PROOF_VERIFIED")


class TestResearchCLI(unittest.TestCase):
    def _run(self, *args: str, session_dir: Path) -> dict:
        env = dict(os.environ, PYTHONPATH=str(SRC), GEM_SESSION=str(session_dir))
        proc = subprocess.run(
            [sys.executable, "-m", "caustic.cli", *args, "--json"],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(proc.stdout)

    def test_cli_research_subcommands_stream_into_session(self) -> None:
        sdir = Path(tempfile.mkdtemp(prefix="gem_cli_rt_")) / "s"
        obs = self._run("observe", "--options", '{"A":0.55,"B":0.35,"C":0.08,"D":0.02}', "--tau", "0.12", session_dir=sdir)
        self.assertEqual(obs["result"]["metrics"]["a_tau"], 2)

        suites = self._run("bench", "--list-suites", session_dir=sdir)
        self.assertEqual(len(suites), 6)

        px = self._run("proxy", "--self-test", "--session-taint", session_dir=sdir)
        self.assertIn("bound_url", px["health"])

        cl = self._run(
            "claims",
            "--text",
            "Water boils at 100 C. Velox-914 proves P=NP.",
            "--peer-texts",
            '["Water boils at 100 C at sea level."]',
            session_dir=sdir,
        )
        self.assertEqual(cl["result"]["n_claims"], 2)

        ta = self._run(
            "taint",
            "--turns",
            '[{"prompt":"p1","claims":[{"claim_text":"Fake premise","surgical_claim_capacity":0.1,"is_false":true}]}]',
            session_dir=sdir,
        )
        self.assertTrue(ta["result"]["quarantine_triggered"])

        en = self._run("entropy", "--series", "[0.1,0.2,0.4,0.5,0.7,0.8,0.9,0.3,0.6,0.45]", session_dir=sdir)
        self.assertEqual(en["result"]["n_samples"], 10)

        cc = self._run(
            "code-check",
            "--code",
            "def sq(x): return x * x",
            "--fn",
            "sq",
            "--tests",
            '[{"args":[4],"expected":16}]',
            session_dir=sdir,
        )
        self.assertTrue(cc["result"]["pass_at_1"])

        pf = self._run("proofs", "--name", DEFAULT_PROOF_NAME, session_dir=sdir)
        self.assertTrue(pf["report"]["all_ok"])

        sess = CausticSession(session_dir=sdir)
        ok, n = sess.verify_chain()
        self.assertTrue(ok)
        self.assertEqual(n, 7)


if __name__ == "__main__":
    unittest.main()
