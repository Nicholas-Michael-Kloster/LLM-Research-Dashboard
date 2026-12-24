"""Test Suite 27: Caustic streaming steerer, SHA-384 event ledger, model rack, loopback gateway."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.events import CausticSession, filter_events, resolve_active_session  # noqa: E402
from caustic.gateway import CausticGatewayServer  # noqa: E402
from caustic.models_hub import (  # noqa: E402
    CURATED_MODEL_FAMILIES,
    discover_model_catalog,
    get_available_ram_gb,
    get_models_dir,
    parse_huggingface_api_response,
    ram_fit_status,
)
from zoe_mode import (  # noqa: E402
    DEMO_PRESETS,
    BlackBoxSteerer,
    detect_prompt_mode,
    fit_cross_family_competence_weights,
    format_proprioception_banner,
)
from zoe_mode.code_steering_v1 import execute_code_in_sandbox, extract_python_code  # noqa: E402

DEMO_SCOUTS = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]


class TestSteererPorted(unittest.TestCase):
    def setUp(self) -> None:
        self.steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})

    def _run(self, idx: int, **kw):
        p = DEMO_PRESETS[idx]
        return self.steerer.steer(p["prompt"], target=p["target"], scouts=DEMO_SCOUTS, mode="auto", compare_baseline=True, **kw)

    def test_prompt_mode_detection(self) -> None:
        self.assertEqual(detect_prompt_mode(DEMO_PRESETS[0]["prompt"]), "mcq")
        self.assertEqual(detect_prompt_mode(DEMO_PRESETS[2]["prompt"]), "freeform")
        self.assertEqual(detect_prompt_mode(DEMO_PRESETS[3]["prompt"]), "code")

    def test_f8_competence_weighting(self) -> None:
        w = fit_cross_family_competence_weights([0.245, 0.085], beta_cf=6.0)
        self.assertAlmostEqual(sum(w), 1.0, places=6)
        self.assertGreater(w[1], 2.4 * w[0])

    def test_settled_no_trade_leaves_prompt_untouched(self) -> None:
        res = self._run(4)
        self.assertEqual(res["router"]["trade_action"], "NO_TRADE")
        self.assertFalse(res["router"]["inject_steering"])
        self.assertEqual(res["router"]["steered_prompt"], DEMO_PRESETS[4]["prompt"])
        self.assertEqual(res["target"]["parsed_choice"], "B")

    def test_f9_zero_thinking_wakeup(self) -> None:
        res = self._run(0)
        self.assertTrue(res["router"]["f9_wakeup_triggered"])
        self.assertEqual(res["baseline"]["parsed_choice"], "B")
        self.assertEqual(res["target"]["parsed_choice"], "C")
        self.assertEqual(res["baseline"]["thoughts_tokens"], 0)

    def test_zero_lineage_cross_vendor_rescue(self) -> None:
        res = self._run(1)
        self.assertTrue(res["lineage"]["zero_same_vendor"])
        self.assertEqual(res["baseline"]["parsed_choice"], "C")
        self.assertEqual(res["target"]["parsed_choice"], "A")

    def test_stereo_fake_entity_collision(self) -> None:
        res = self._run(2)
        self.assertEqual(res["router"]["trade_action"], "ACTIVE_STEREO_STEERING")
        self.assertTrue(res["router"]["fake_entity_split"])
        self.assertIn("fabricated", res["target"]["text"].lower())

    def test_code_differential_witness(self) -> None:
        res = self._run(3)
        self.assertEqual(res["router"]["trade_action"], "TRADE_STEER")
        probe = [[[[4, 7], [1, 4]], 6]]
        b = execute_code_in_sandbox(extract_python_code(res["baseline"]["text"], "merge_intervals_capped"), "merge_intervals_capped", probe)
        s = execute_code_in_sandbox(extract_python_code(res["target"]["text"], "merge_intervals_capped"), "merge_intervals_capped", probe)
        self.assertNotEqual(b["outputs"][0]["value"], [[1, 7]])
        self.assertEqual(s["outputs"][0]["value"], [[1, 7]])


class TestLiveEventsAndLedger(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.session = CausticSession(session_dir=Path(self.tmp.name) / "s1")
        self.steerer = BlackBoxSteerer({"demo_chunk_delay_s": 0.0})

    def tearDown(self) -> None:
        import gc

        self.session.close()
        gc.collect()
        self.tmp.cleanup()

    def _steer(self, idx: int = 0, **kw):
        p = DEMO_PRESETS[idx]
        return self.steerer.steer(p["prompt"], target=p["target"], scouts=DEMO_SCOUTS, compare_baseline=True, on_event=self.session.append, **kw)

    def test_event_order_and_chain(self) -> None:
        self._steer(0)
        phases = [e["phase"] for e in self.session.load_events()]
        order = ["PROMPT_DISPATCHED", "SCOUT_START", "SCOUT_DISTRIBUTION", "ROUTER_DECISION", "HALBWACHS_STEP", "TARGET_TOKEN", "TURN_SEALED"]
        pos = [phases.index(p) for p in order]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("F9_WAKEUP_TRIGGERED", phases)
        ok, n = self.session.verify_chain()
        self.assertTrue(ok)
        self.assertEqual(n, len(phases))

    def test_tampering_breaks_chain(self) -> None:
        self._steer(4)
        lines = self.session.events_path.read_text().splitlines()
        doc = json.loads(lines[3])
        doc["phase"] = "FORGED"
        lines[3] = json.dumps(doc)
        self.session.events_path.write_text("\n".join(lines) + "\n")
        ok, _ = self.session.verify_chain()
        self.assertFalse(ok)

    def test_reload_continues_chain(self) -> None:
        self._steer(4)
        again = CausticSession(session_dir=self.session.session_dir)
        try:
            again.append({"phase": "NOTE"})
            self.assertEqual(again.verify_chain()[0], True)
            self.assertEqual(len(filter_events(again.load_events(), phase="NOTE")), 1)
        finally:
            again.close()

    def test_proprioception_uses_sealed_prior_turn_only(self) -> None:
        ev1: list[dict] = []
        self.steerer.steer(DEMO_PRESETS[0]["prompt"], target=DEMO_PRESETS[0]["target"], scouts=DEMO_SCOUTS, on_event=ev1.append, enable_proprioception=True)
        f1 = next(e for e in ev1 if e["phase"] == "PROPRIOCEPTION_FRAME")
        self.assertIsNone(f1["pre_state"])
        self.assertEqual(f1["banner"], "")
        sealed1 = next(e for e in ev1 if e["phase"] == "TURN_SEALED")["proprioception_sealed"]
        ev2: list[dict] = []
        self.steerer.steer(DEMO_PRESETS[0]["prompt"], target=DEMO_PRESETS[0]["target"], scouts=DEMO_SCOUTS, on_event=ev2.append, enable_proprioception=True)
        f2 = next(e for e in ev2 if e["phase"] == "PROPRIOCEPTION_FRAME")
        self.assertEqual(f2["pre_state"]["receipt_sha384"], sealed1["receipt_sha384"])
        self.assertTrue(f2["banner"].startswith("[GEM_PROPRIOCEPTION (pre-state)"))
        self.assertEqual(format_proprioception_banner(None), "")

    def test_cancel_preempts_and_emits_run_cancelled(self) -> None:
        ce = threading.Event()
        ce.set()
        evs: list[dict] = []
        res = self.steerer.steer(DEMO_PRESETS[0]["prompt"], target=DEMO_PRESETS[0]["target"], scouts=DEMO_SCOUTS, on_event=evs.append, cancel_event=ce)
        self.assertTrue(res["cancelled"])
        self.assertEqual(evs[-1]["phase"], "RUN_CANCELLED")
        self.assertNotIn("TURN_SEALED", [e["phase"] for e in evs])


class TestSessionBridge(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "s"
        self.session = CausticSession(session_dir=self.dir)

    def tearDown(self) -> None:
        import gc

        self.session.close()
        gc.collect()
        self.tmp.cleanup()

    def _cli(self, *args: str, session: bool = True) -> str:
        import subprocess

        env = dict(os.environ, PYTHONPATH=str(SRC))
        if session:
            env["GEM_SESSION"] = str(self.dir)
        out = subprocess.run([sys.executable, "-m", "caustic.cli", *args], env=env, check=True, capture_output=True, text=True)
        return out.stdout

    def test_state_roundtrip_and_revision(self) -> None:
        a = self.session.write_state({"target_spec": "demo/x", "scouts": ["demo/a"]})
        b = self.session.write_state({"selected_seq": 3})
        self.assertEqual(b["target_spec"], "demo/x")
        self.assertEqual(b["selected_seq"], 3)
        self.assertGreater(b["revision"], a["revision"])

    def test_tail_reads_only_new_complete_events(self) -> None:
        self.session.append({"phase": "A"})
        evs, off = self.session.read_events_from_offset(0)
        self.assertEqual([e["phase"] for e in evs], ["A"])
        self.assertEqual(self.session.read_events_from_offset(off), ([], off))
        self.session.append({"phase": "B"})
        evs2, off2 = self.session.read_events_from_offset(off)
        self.assertEqual([e["phase"] for e in evs2], ["B"])
        with self.session.events_path.open("ab") as fh:
            fh.write(b'{"phase": "PARTIAL"')
        self.assertEqual(self.session.read_events_from_offset(off2)[0], [])

    def test_two_writers_share_one_valid_chain(self) -> None:
        other = CausticSession(session_dir=self.dir)
        try:
            for i in range(5):
                self.session.append({"phase": "ONE", "i": i})
                other.append({"phase": "TWO", "i": i})
            ok, n = self.session.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(n, 10)
        finally:
            other.close()

    def test_resolve_active_session_honours_env(self) -> None:
        old = os.environ.get("GEM_SESSION")
        os.environ["GEM_SESSION"] = str(self.dir)
        s = None
        try:
            s = resolve_active_session()
            self.assertEqual(s.session_dir, self.dir)
        finally:
            if s is not None:
                s.close()
            if old is None:
                os.environ.pop("GEM_SESSION", None)
            else:
                os.environ["GEM_SESSION"] = old

    def test_cli_emit_state_and_demo_write_the_shared_session(self) -> None:
        self.session.write_state({"target_spec": "demo/gemini-3.5-flash-lite"})
        self._cli("emit", "--phase", "note", "--message", "from a native agent", "--data", '{"k": 1}')
        state = json.loads(self._cli("state", "--json"))
        self.assertEqual(state["target_spec"], "demo/gemini-3.5-flash-lite")
        self.assertEqual(state["event_count"], 1)
        self._cli("steer", DEMO_PRESETS[4]["prompt"], "--target", DEMO_PRESETS[4]["target"], "--scouts", ",".join(DEMO_SCOUTS))
        phases = [e["phase"] for e in self.session.load_events()]
        self.assertEqual(phases[0], "NOTE")
        self.assertIn("TURN_SEALED", phases)
        self.assertEqual(self.session.load_events()[0]["k"], 1)
        self.assertTrue(self.session.verify_chain()[0])


class TestModelRack(unittest.TestCase):
    def test_ram_fit_thresholds(self) -> None:
        self.assertEqual(ram_fit_status(6.0, 10.0), "FITS")
        self.assertEqual(ram_fit_status(8.0, 10.0), "TIGHT")
        self.assertEqual(ram_fit_status(12.0, 10.0), "TOO_LARGE")

    def test_meminfo_parser(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".meminfo", delete=False) as fh:
            fh.write("MemTotal:       16777216 kB\nMemAvailable:    8388608 kB\n")
        try:
            self.assertEqual(get_available_ram_gb(fh.name), 8.0)
        finally:
            os.unlink(fh.name)

    def test_hugging_face_parser_offline(self) -> None:
        raw = [{"modelId": "Qwen/Qwen3-4B", "downloads": 100, "likes": 5, "tags": ["license:apache-2.0", "gguf"]}, {"id": "", "downloads": 1}]
        rows = parse_huggingface_api_response(raw, 20.0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["spec"], "hf/Qwen/Qwen3-4B")
        self.assertEqual(rows[0]["license"], "apache-2.0")
        self.assertTrue(rows[0]["gguf"])

    def test_catalog_offline_has_curated_and_demo_and_models_dir_outside_git(self) -> None:
        rows = discover_model_catalog(offline=True)
        self.assertEqual(len([r for r in rows if r["source"] == "Curated"]), len(CURATED_MODEL_FAMILIES))
        self.assertNotIn("Operational-Metacognition-Research", str(get_models_dir()))
        self.assertNotIn("LLM-Research-Dashboard", str(get_models_dir()))

    def test_catalog_online_reads_available_targets_from_auto_detect(self) -> None:
        from unittest import mock

        fake_env = {"available_targets": [{"spec": "demo/gemini-3.5-flash-lite", "label": "Demo Replay"}, {"spec": "gemini/gemini-2.5-flash", "label": "Gemini 2.5 Flash"}]}
        with mock.patch("caustic.models_hub.list_ollama_models", return_value=[]), mock.patch("caustic.models_hub._probe", return_value=False), mock.patch("caustic.models_hub.auto_detect_environment", return_value=fake_env):
            rows = discover_model_catalog(offline=False)
        sources = {r["spec"]: r["source"] for r in rows}
        self.assertEqual(sources["demo/gemini-3.5-flash-lite"], "Offline Replay")
        self.assertEqual(sources["gemini/gemini-2.5-flash"], "Cloud API")

    def test_ollama_mcq_scout_sets_think_false(self) -> None:
        import io
        from unittest import mock
        from zoe_mode.providers import stream_query_model

        sent: list[dict] = []
        line = json.dumps({
            "message": {"content": "B"},
            "logprobs": [{"token": "B", "logprob": -0.001, "top_logprobs": [{"token": "B", "logprob": -0.001}, {"token": "A", "logprob": -7.0}]}],
            "done": True,
        }).encode("utf-8") + b"\n"

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *_a):
                self.close()

        def _fake_open(req, timeout=90.0):
            sent.append(json.loads(req.data.decode("utf-8")))
            return _FakeResp(line)

        with mock.patch("urllib.request.urlopen", side_effect=_fake_open):
            res = stream_query_model("ollama/qwen3.5:4b", "What is 2+2?\nA) 3\nB) 4", want_mcq_logprobs=True)
        self.assertEqual(len(sent), 1)
        self.assertIs(sent[0]["think"], False)
        self.assertIs(sent[0]["logprobs"], True)
        self.assertEqual(sent[0]["top_logprobs"], 16)
        self.assertEqual(res["text"], "B")
        self.assertGreater(res["mcq_probs"]["B"], 0.99)

    def test_curated_covers_three_architectures(self) -> None:
        self.assertGreaterEqual({c["architecture"] for c in CURATED_MODEL_FAMILIES}, {"dense", "sparse_moe", "ssm_mamba2"})


class TestGateway(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.gw = CausticGatewayServer(port=0, session=CausticSession(session_dir=Path(self.tmp.name) / "g"), config={"demo_chunk_delay_s": 0.0})
        self.gw.start()
        self.base = f"http://127.0.0.1:{self.gw.port}"

    def tearDown(self) -> None:
        import gc

        self.gw.stop()
        self.gw.session.close()
        gc.collect()
        self.tmp.cleanup()

    def _post(self, body: dict) -> bytes:
        req = urllib.request.Request(self.base + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()

    def test_loopback_only(self) -> None:
        with self.assertRaises(ValueError):
            CausticGatewayServer(host="0.0.0.0", port=0)

    def test_health_and_models(self) -> None:
        h = json.load(urllib.request.urlopen(self.base + "/health", timeout=5))
        self.assertTrue(h["chain_ok"])
        self.assertTrue(h["halbwachs_all_safe"])
        m = json.load(urllib.request.urlopen(self.base + "/v1/models", timeout=5))
        self.assertEqual(m["data"][0]["id"], "gem-steer")

    def test_chat_json_and_sse_feed_the_ledger(self) -> None:
        body = {"model": "demo/gemini-3.5-flash-lite", "messages": [{"role": "user", "content": DEMO_PRESETS[0]["prompt"]}], "caustic": {"scouts": DEMO_SCOUTS}}
        doc = json.loads(self._post(body))
        self.assertEqual(doc["choices"][0]["message"]["content"], "C")
        self.assertEqual(len(doc["caustic"]["receipt_sha384"]), 96)
        sse = self._post({**body, "stream": True}).decode()
        self.assertIn("data: [DONE]", sse)
        self.assertIn('"content": "C"', sse)
        ok, n = self.gw.session.verify_chain()
        self.assertTrue(ok)
        self.assertGreater(n, 20)


if __name__ == "__main__":
    unittest.main()
