"""Unit tests for Intel Silicon Multi-Model Packer, Tiny Zoe Q0.15, Neon Failover & Unified Kernel."""
from __future__ import annotations

import json
import pytest

from caustic.bicameral_live import (
    BicameralLiveController,
    compute_n_way_council_dk,
    query_agy_real_with_failover,
)
from caustic.ccpm_kernel import RTMKernel
from caustic.ccpm_math import BicameralVerifierWrapper, square_q15, tiny_zoe_q15_witness
from caustic.silicon_pack import (
    plan_silicon_pack,
    probe_pixel_companion,
)


def _fake_agy_stream(svc: str, args: dict | None = None, family_tag: str = "neon") -> list[str]:
    payload = {
        "svc": svc,
        "args": args or {},
        "rationale": f"Proposed by {family_tag}",
        "reasoning_steps": [f"{family_tag} inspected SYSDAT"],
        "epistemic_uncertainty": "low",
    }
    return [
        json.dumps({"event": "init", "conversation_id": f"conv-{family_tag}"}),
        json.dumps(
            {
                "event": "result",
                "result": {
                    "conversation_id": f"conv-{family_tag}",
                    "status": "SUCCESS",
                    "response": json.dumps(payload),
                    "duration_seconds": 0.42,
                    "num_turns": 1,
                    "usage": {"input_tokens": 120, "output_tokens": 35, "thinking_tokens": 90, "total_tokens": 245},
                },
            }
        ),
    ]


def test_tiny_zoe_q15_exhaustive_square_and_canonical_ins03_vector() -> None:
    # Exhaustive bit-for-bit parity across all 32,769 Q0.15 values (matching ZoeCard.java)
    for v in range(32769):
        assert square_q15(v) == ((v * v) >> 15)

    w = tiny_zoe_q15_witness([0.70, 0.20, 0.08, 0.02], tau_min=0.05, tau_max=0.25)
    assert w["aid"] == "F24E75636C6964655A6F6501"
    assert w["witness_request_hex"] == "800300000C06662000599A199A0A3D028F"
    assert w["witness_response_hex"] == "0003000130A544B49000"
    assert w["a_min"] == 3 and w["a_max"] == 1
    assert w["k_band_q15"] == 12453 and w["m2_q15"] == 17588
    assert w["parity_ok"] is True


def test_unified_silicon_topology_preserves_default_bootstrap_pids() -> None:
    k_default = RTMKernel(num_consoles=4)
    assert [p.pid for p in k_default.processes.values()] == [1, 2, 3, 4, 5]
    assert "MX_VULKAN0" not in k_default.queues

    reg = k_default.register_unified_silicon_topology()
    assert reg["ok"] is True
    assert len(reg["spawned_rsps"]) == 7
    assert "MX_VULKAN0" in k_default.queues and "MX_ABLATION" in k_default.queues
    assert k_default.vc.consoles[0].label == "FRONTIER"
    assert k_default.vc.consoles[1].label == "SILICON"
    assert k_default.vc.consoles[2].label == "CORE0_8086"
    assert k_default.vc.consoles[3].label == "TINY_ZOE_P7"
    assert k_default.flags[0].name == "FLG_ESCALATE_QUORUM"
    assert k_default.flags[5].name == "FLG_CLOUD_429_FAILOVER"
    assert k_default.flags[6].name == "FLG_PIXEL_PARITY_OK"


def test_silicon_pack_planner_zero_swap_quorum5_and_maxpack12() -> None:
    fake_ggufs = [
        {"tag": "gemma3:270m", "alias": "gemma3_270m", "gguf_path": "/tmp/a.gguf", "size_bytes": 291504128, "size_mib": 278.0, "est_runtime_mib": 460, "vendor": "Google", "arch": "Edge", "brier_prior": 0.28, "chat_capable": True, "readable": True},
        {"tag": "functiongemma:latest", "alias": "functiongemma", "gguf_path": "/tmp/b.gguf", "size_bytes": 300941312, "size_mib": 287.0, "est_runtime_mib": 470, "vendor": "Google", "arch": "Tool", "brier_prior": 0.12, "chat_capable": True, "readable": True},
        {"tag": "qwen2.5:0.5b", "alias": "qwen2.5_0.5b", "gguf_path": "/tmp/c.gguf", "size_bytes": 397410304, "size_mib": 379.0, "est_runtime_mib": 576, "vendor": "Alibaba", "arch": "GQA", "brier_prior": 0.26, "chat_capable": True, "readable": True},
        {"tag": "embeddinggemma:latest", "alias": "embedgemma", "gguf_path": "/tmp/d.gguf", "size_bytes": 621805568, "size_mib": 593.0, "est_runtime_mib": 822, "vendor": "Google", "arch": "Embed", "brier_prior": 0.20, "chat_capable": False, "readable": True},
        {"tag": "tinyllama:1.1b", "alias": "tinyllama", "gguf_path": "/tmp/e.gguf", "size_bytes": 637534208, "size_mib": 608.0, "est_runtime_mib": 839, "vendor": "StatNLP", "arch": "Llama2", "brier_prior": 0.30, "chat_capable": True, "readable": True},
        {"tag": "qwen3-embedding:0.6b", "alias": "qwen3_emb", "gguf_path": "/tmp/f.gguf", "size_bytes": 639631360, "size_mib": 610.0, "est_runtime_mib": 842, "vendor": "Alibaba", "arch": "Embed", "brier_prior": 0.20, "chat_capable": False, "readable": True},
        {"tag": "gemma3:1b", "alias": "gemma3_1b", "gguf_path": "/tmp/g.gguf", "size_bytes": 806354944, "size_mib": 769.0, "est_runtime_mib": 1024, "vendor": "Google", "arch": "Edge", "brier_prior": 0.24, "chat_capable": True, "readable": True},
        {"tag": "gemma2:2b", "alias": "gemma2_2b", "gguf_path": "/tmp/h.gguf", "size_bytes": 1629487104, "size_mib": 1554.0, "est_runtime_mib": 1927, "vendor": "Google", "arch": "GQA", "brier_prior": 0.21, "chat_capable": True, "readable": True},
        {"tag": "shieldgemma:2b", "alias": "shieldgemma", "gguf_path": "/tmp/i.gguf", "size_bytes": 1708130304, "size_mib": 1629.0, "est_runtime_mib": 2013, "vendor": "Google", "arch": "Safety", "brier_prior": 0.15, "chat_capable": True, "readable": True},
        {"tag": "granite4:3b", "alias": "granite4_3b", "gguf_path": "/tmp/j.gguf", "size_bytes": 2099249152, "size_mib": 2002.0, "est_runtime_mib": 2442, "vendor": "IBM", "arch": "SSM", "brier_prior": 0.18, "chat_capable": True, "readable": True},
        {"tag": "qwen3.5:4b", "alias": "qwen3.5_4b", "gguf_path": "/tmp/k.gguf", "size_bytes": 2648702976, "size_mib": 2526.0, "est_runtime_mib": 3045, "vendor": "Alibaba", "arch": "GQA", "brier_prior": 0.17, "chat_capable": True, "readable": True},
        {"tag": "nemotron-3-nano:4b", "alias": "nemotron_4b", "gguf_path": "/tmp/l.gguf", "size_bytes": 2837446656, "size_mib": 2706.0, "est_runtime_mib": 3252, "vendor": "NVIDIA", "arch": "SSM", "brier_prior": 0.16, "chat_capable": True, "readable": True},
        {"tag": "gemma4:e4b", "alias": "gemma4_e4b", "gguf_path": "/tmp/m.gguf", "size_bytes": 5493489664, "size_mib": 5239.0, "est_runtime_mib": 6165, "vendor": "Google", "arch": "PLE", "brier_prior": 0.14, "chat_capable": True, "readable": True},
    ]
    fake_budget = {
        "host_memory": {"mem_total_mib": 31334, "mem_available_mib": 22500, "swap_used_mib": 0},
        "zero_copy_ggufs": fake_ggufs,
    }
    p5 = plan_silicon_pack("quorum-5", budget=fake_budget)
    assert p5["zero_swap_guard"]["fits_zero_swap"] is True
    assert p5["counts"]["vulkan0_models"] == 4
    assert p5["counts"]["avx512_models"] == 1
    assert p5["neiger_toueg_quorum"]["local_t_byzantine"] == 1
    assert "n-gpu-layers = 99" in p5["preset_ini"]

    p12 = plan_silicon_pack("max-pack-12", budget=fake_budget)
    assert p12["zero_swap_guard"]["fits_zero_swap"] is True
    assert p12["counts"]["local_gguf_models"] == 12
    assert p12["counts"]["total_simultaneous_engines"] == 15
    assert p12["neiger_toueg_quorum"]["local_t_byzantine"] == 3


def test_probe_pixel_companion_read_only_adb_parser() -> None:
    def _mock_adb(args):
        if args == ["devices", "-l"]:
            return 0, "List of devices attached\n2A111FDH200CZY device usb:1-2 product:panther model:Pixel_7 device:panther"
        if "ro.product.model" in args:
            return 0, "Pixel 7"
        if "ro.build.version.release" in args:
            return 0, "17"
        if "ro.product.cpu.abi" in args:
            return 0, "arm64-v8a"
        if "packages" in args:
            return 0, "package:research.zoetic.zoe\npackage:com.zoe.aza.terminal\npackage:research.nuclide.lume"
        return 0, ""

    px = probe_pixel_companion(adb_runner=_mock_adb)
    assert px["connected"] is True
    assert px["serial"] == "2A111FDH200CZY"
    assert px["cpu_abi"] == "arm64-v8a"
    assert px["zoe_apps_installed_count"] == 3
    assert px["carrier_esim_touched"] is False
    assert px["esim_writes_forbidden"] is True


def test_neon_429_failover_pivots_strictly_to_carbon_never_hydrogen() -> None:
    calls: list[list[str]] = []

    def _runner(cmd, *, env, timeout_s):
        calls.append(list(cmd))
        m_idx = cmd.index("--model") + 1
        model_id = cmd[m_idx]
        if "neon" in model_id:
            return 1, [], "429 RESOURCE_EXHAUSTED: quota exceeded"
        return 0, _fake_agy_stream("SYSTAT_READ", {"mode": "O"}, "carbon"), ""

    res = query_agy_real_with_failover(
        "Inspect SYSTAT",
        RTMKernel().snapshot_sysdat(),
        agy_family="neon",
        effort="xhigh",
        runner_fn=_runner,
    )
    assert res["failover_triggered"] is True
    assert res["failover_from"] == "neon"
    assert res["failover_to"] == "carbon"
    assert "carbon" in res["model"]
    assert "hydrogen" not in res["model"].lower() and "flash" not in res["model"].lower()
    assert len(calls) == 2


def test_agy_council_tmr_blocks_discordant_privileged_syscall_and_freezes_ring() -> None:
    def _council_runner(cmd, *, env, timeout_s):
        model_id = cmd[cmd.index("--model") + 1]
        if "neon" in model_id:
            return 0, _fake_agy_stream("VC_MODE", {"vc": 1, "mode": "BUFFERED", "maxbufsiz_kb": 64}, "neon"), ""
        return 0, _fake_agy_stream("RTM_ABORT", {"pid": 9}, "carbon"), ""

    def _local_witness(goal, sysdat):
        return {
            "backend": "ollama",
            "model": "gemma4:e4b",
            "proposal": {"svc": "VC_MODE", "args": {"vc": 1, "mode": "BUFFERED", "maxbufsiz_kb": 64}, "rationale": "local"},
            "svc_simplex": {"VC_MODE": 0.91, "SYSTAT_READ": 0.09},
            "action_probs": [0.91, 0.09],
            "a_tau_012": 1,
            "phi_4": 0.91,
            "logprobs_available": True,
            "wall_s": 0.1,
        }

    ctrl = BicameralLiveController(
        enable_c99_lockstep=False,
        enable_unified_topology=True,
        agy_runner_fn=_council_runner,
        local_witness_fn=_local_witness,
    )
    turn = ctrl.propose_and_verify("Switch VC1 to buffered", backend="agy-council", agy_family="neon", peer_family="carbon")
    assert turn["cloud_council_discordant"] is True
    assert turn["verdict"]["allowed"] is False
    assert any("CLOUD_COUNCIL_DISCORDANCE" in v for v in turn["verdict"]["violations"])
    assert turn["cern_interlock"]["tmr_vote"]["seu"] is True
    assert turn["cern_interlock"]["status"]["post_mortem_frozen"] is True
    assert turn["tiny_zoe_q15"]["parity_ok"] is True


def test_adaptive_cascade_escalates_via_flag0_and_computes_n_way_dk() -> None:
    dk_same = compute_n_way_council_dk([{"VC_MODE": 0.9, "ABSTAIN": 0.1}, {"VC_MODE": 0.9, "ABSTAIN": 0.1}])
    dk_diff = compute_n_way_council_dk([{"VC_MODE": 1.0}, {"RTM_ABORT": 1.0}, {"SYSTAT_READ": 1.0}])
    assert dk_same == 0.0 and dk_diff > 0.95

    def _runner(cmd, *, env, timeout_s):
        return 0, _fake_agy_stream("SYSTAT_READ", {"mode": "O"}, "neon"), ""

    def _ambiguous_local(goal, sysdat):
        return {
            "backend": "ollama",
            "model": "qwen2.5:0.5b",
            "proposal": {"svc": "SYSTAT_READ", "args": {"mode": "O"}, "rationale": "ambiguous"},
            "svc_simplex": {"SYSTAT_READ": 0.55, "VC_MODE": 0.45},
            "action_probs": [0.55, 0.45],
            "a_tau_012": 2,
            "phi_4": 0.59,
            "logprobs_available": True,
            "wall_s": 0.05,
        }

    ctrl = BicameralLiveController(
        enable_c99_lockstep=False,
        enable_unified_topology=True,
        agy_runner_fn=_runner,
        local_witness_fn=_ambiguous_local,
    )
    turn = ctrl.propose_and_verify("Inspect SYSTAT overview", backend="adaptive-cascade")
    assert turn["escalated_to_cloud"] is True
    assert ctrl.kernel.flags[0].set_count >= 1
    assert turn["ablation_math"]["fx_non_interference"]["non_interfering"] is True
    assert turn["ablation_math"]["mattern_causal_receipt"]["consistent_cut"] is True
    assert turn["verdict"]["allowed"] is True
