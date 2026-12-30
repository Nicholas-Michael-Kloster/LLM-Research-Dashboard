"""Comprehensive unit & integration tests for Layers 3C-10 Zero-Text LCB 8b/6b Wire Stack."""
from __future__ import annotations

from pathlib import Path
import pytest

from caustic.gem_lcb_full_stack import (
    LcbToolCircuitBreaker,
    build_merkle_wire_ledger,
    collect_silicon_and_formal_proofs,
    couple_lcb_wire_to_ebpf_lease,
    render_vdi_wire_oscilloscope,
    run_acoustic_wire_modem,
    run_ber_chaos_sweep,
    run_quorum9_sister_voter,
    run_tool_circuit_breaker_audit,
    run_universal_sensor_bus,
)


def test_layer6_quorum9_mono_veto_and_two_step_recovery() -> None:
    res = run_quorum9_sister_voter(quorum_k=5, push_bar0=False)
    assert res["ok"] is True
    assert res["step_count"] == 8
    # Step 4: Mono (lane 3) vetoes -> FAIL_CLOSED (0x00, ACK E)
    assert res["steps"][4]["mono_veto"] is True
    assert res["steps"][4]["quorum_state"] == "FAIL_CLOSED"
    assert res["steps"][4]["quorum_cap_mask"] == "0x00"
    assert res["steps"][4]["quorum_star_ack"] == "E"
    # Step 5: 1st BCR keeps quorum ESCALATED (Mono still recovering!)
    assert res["steps"][5]["quorum_state"] == "ESCALATED"
    assert res["steps"][5]["quorum_cap_mask"] == "0x01"
    # Step 6: 2nd BCR restores ACTIVE (0x03)
    assert res["steps"][6]["quorum_state"] == "ACTIVE"
    assert res["steps"][6]["quorum_cap_mask"] == "0x03"
    # Step 7: Single-bit flip on lane 7 (Flora) forces FAIL_CLOSED
    assert res["steps"][7]["wire_err_count"] == 1
    assert res["steps"][7]["quorum_state"] == "FAIL_CLOSED"


def test_layer5_acoustic_bfsk_modem_clean_awgn_and_fault(tmp_path: Path) -> None:
    wav_file = tmp_path / "lcb_test.wav"
    clean = run_acoustic_wire_modem(snr_db=None, write_wav_path=wav_file)
    assert clean["ok"] is True
    assert clean["frames_exact_recovered"] == 5
    assert wav_file.is_file() and clean["wav_bytes"] > 35000

    noisy = run_acoustic_wire_modem(snr_db=10.0)
    assert noisy["frames_exact_recovered"] == 5

    faulted = run_acoustic_wire_modem(snr_db=20.0, corrupt_frame_idx=1)
    assert faulted["frames"][1]["err_mask"] != 0
    assert faulted["frames"][1]["next_state"] == "FAIL_CLOSED"
    assert faulted["frames"][1]["cap_mask"] == "0x00"


def test_layer3e_ebpf_lease_coupling_and_2x_bcr_recovery(tmp_path: Path) -> None:
    lp = tmp_path / "ebpf_policy_lease.json"
    res = couple_lcb_wire_to_ebpf_lease(
        "0x00",
        wire_state="FAIL_CLOSED",
        wire_star_ack="E",
        restore_via_2x_bcr=True,
        lease_path=lp,
    )
    assert res["ok"] is True
    assert res["gcc_host_shim_syntax_ok"] is True
    assert lp.is_file()
    assert res["transitions"][0]["ebpf_lease_label"] == "FAIL_CLOSED_WIRE_VETO"
    assert res["transitions"][0]["enrolled_cgroup_bprm_decision"] == "DENY (-EPERM)"
    assert res["transitions"][1]["ebpf_lease_label"] == "ESCALATED_READ_ONLY"
    assert res["transitions"][2]["ebpf_lease_label"] == "ACTIVE"
    assert res["transitions"][2]["enrolled_cgroup_bprm_decision"] == "ALLOW (0)"


def test_layer8_tool_circuit_breaker_and_constitutional_locks() -> None:
    res = run_tool_circuit_breaker_audit()
    assert res["ok"] is True
    assert res["allowed_count"] == 3
    assert res["denied_count"] == 5
    # Constitutional actions are ALWAYS denied even in ACTIVE (0x03)
    brk = LcbToolCircuitBreaker()
    brk.feed_wire_frame(0x1E, 0xA5)
    for forbidden in ("clinical_prescribe", "auto_flash_firmware", "flight_actuate", "exfiltrate_network"):
        d = brk.authorize_tool(forbidden)
        assert d["allowed"] is False
        assert d["decision"] == "DENY_CONSTITUTIONAL_INVARIANT"


def test_layer9_native_vdi_oscilloscope_merkle_and_ber_sweep(tmp_path: Path) -> None:
    png_out = tmp_path / "scope.png"
    res = render_vdi_wire_oscilloscope(out_png_path=png_out)
    assert res["ok"] is True
    assert png_out.is_file() and res["png_bytes"] > 1000
    assert res["svg_bytes"] > 500
    assert res["merkle_ledger"]["tamper_1bit_detected"] is True
    assert all(r["single_bit_catch_rate"] == 1.0 for r in res["ber_chaos_sweep"])

    # Direct Merkle & BER helper checks
    m = build_merkle_wire_ledger(["01020304" * 10, "aabbccdd" * 10])
    assert m["slot_count"] == 2 and m["tamper_1bit_detected"] is True
    ber = run_ber_chaos_sweep([(0x1E, 0xA5), (0x63, 0x71)], ber_levels=(0.01, 0.05), trials_per_ber=60)
    assert all(r["single_bit_catch_rate"] == 1.0 for r in ber)


def test_layer10_universal_sensor_bus_all_three_domains() -> None:
    res = run_universal_sensor_bus()
    assert res["ok"] is True
    re_d = res["domains"]["binary_re_vault_14"]
    assert re_d["packed_entropy"]["shannon_bits"] > re_d["clean_elf"]["shannon_bits"]
    assert re_d["clean_elf"]["gate_state"] == "ACTIVE"
    assert re_d["packed_entropy"]["gate_state"] == "ESCALATED"

    vis_d = res["domains"]["vision_blind_guess_vault_13"]
    assert vis_d["final_consensus_state"] == "FAIL_CLOSED"
    assert vis_d["overconfident_caught_steps"] >= 1

    pro_d = res["domains"]["preclinical_protein_vault_16"]
    assert pro_d["advisory_only"] is True
    assert pro_d["wet_lab_validation_required"] is True
    assert pro_d["final_consensus_state"] == "ESCALATED"
    assert pro_d["overconfident_caught_steps"] >= 1


def test_layer3c_silicon_matrix_host_65536() -> None:
    sil = collect_silicon_and_formal_proofs()
    assert sil["ok"] is True
    assert sil["x86_64_c99"]["digest_hex"] == "0x780111AF"
    assert sil["cross_arch_digest_match"] is True


def test_gap1_acoustic_sliding_window_sync_arbitrary_offset() -> None:
    from caustic.gem_lcb_full_stack import run_acoustic_open_air_sync

    res = run_acoustic_open_air_sync(0x1E, 0xA5, lead_silence_samples=1337, snr_db=10.0)
    assert res["ok"] is True
    assert res["rx_hex"] == "1E A5"
    assert res["offset_error_samples"] <= 2
    assert res["next_state"] == "ACTIVE"
    assert res["star_ack"] == "A"


def test_gap3_mac_2bit_weight4_silent_alias_100pct_caught() -> None:
    from caustic.gem_lcb_full_stack import run_2bit_mac_alias_proof

    res = run_2bit_mac_alias_proof()
    assert res["ok"] is True
    assert res["total_weight4_2bit_flips"] == 1088
    assert res["silent_weight4_aliases"] == 1056
    assert res["caught_fail_closed"] == 1088
    assert res["k0_k3_xor_0x12_control_alias_caught"] is True


def test_gap6_standalone_gem_lcb_gate_cli_exit_codes() -> None:
    import subprocess

    r_ok = subprocess.run(["/home/cowboy/bin/gem-lcb-gate", "--frame", "1E", "A5", "--tool", "write_file", "--json"], capture_output=True, text=True)
    assert r_ok.returncode == 0
    r_esc = subprocess.run(["/home/cowboy/bin/gem-lcb-gate", "--frame", "6A", "A5", "--tool", "write_file", "--json"], capture_output=True, text=True)
    assert r_esc.returncode == 2
    r_fc = subprocess.run(["/home/cowboy/bin/gem-lcb-gate", "--frame", "6A", "65", "--tool", "read_file", "--json"], capture_output=True, text=True)
    assert r_fc.returncode == 3
    r_con = subprocess.run(["/home/cowboy/bin/gem-lcb-gate", "--frame", "1E", "A5", "--tool", "clinical_prescribe", "--json"], capture_output=True, text=True)
    assert r_con.returncode == 4


def test_layer5_bell202_1200baud_c99_burst_clean_awgn_fault_and_sync(tmp_path: Path) -> None:
    from caustic.gem_lcb_full_stack import run_bell202_burst_modem, run_bell202_open_air_sync

    wav_file = tmp_path / "lcb_bell202.wav"
    clean = run_bell202_burst_modem(snr_db=None, write_wav_path=wav_file, include_wav_data_uri=True)
    assert clean["ok"] is True
    assert clean["sample_rate_hz"] == 48000
    assert clean["baud_rate"] == 1200
    assert clean["mark_hz"] == 1200 and clean["space_hz"] == 2200
    assert clean["frames_exact_recovered"] == 5
    assert clean["carrier_sync_error_samples"] <= 2
    assert wav_file.is_file() and clean["wav_bytes"] > 10000
    assert clean["wav_data_uri"].startswith("data:audio/wav;base64,")

    noisy = run_bell202_burst_modem(snr_db=14.0)
    assert noisy["frames_exact_recovered"] == 5

    faulted = run_bell202_burst_modem(snr_db=18.0, corrupt_frame_idx=1)
    assert faulted["frames"][1]["err_mask"] != 0
    assert faulted["frames"][1]["next_state"] == "FAIL_CLOSED"
    assert faulted["frames"][1]["cap_mask"] == "0x00"

    synced = run_bell202_open_air_sync(0x1E, 0xA5, lead_silence_samples=1777, lead_mark_bits=12, snr_db=12.0)
    assert synced["ok"] is True
    assert synced["rx_hex"] == "1E A5"
    assert synced["offset_error_samples"] <= 2
    assert synced["next_state"] == "ACTIVE"
    assert synced["star_ack"] == "A"


def test_bell202_ax25_hdlc_nrzi_bitstuffing_awgn_and_chime(tmp_path: Path) -> None:
    from caustic.bell202_burst import (
        demodulate_bell202_ax25,
        encode_bell202_ax25_burst,
        synthesize_bell202_chime,
        wav_bytes_to_pcm,
    )

    # Stress-test HDLC zero-bit stuffing with consecutive 1s and embedded 0x7E byte
    stress_payload = b"\xff\xff\x7eNUCLIDE|||BELL202\xff\x7e"
    wav_out = tmp_path / "ax25_stress.wav"
    res = encode_bell202_ax25_burst(stress_payload, snr_db=12.0, write_wav_path=wav_out)
    assert res["ok"] is True
    assert res["loopback_verified"] is True
    pcm, sr = wav_bytes_to_pcm(wav_out.read_bytes())
    dec = demodulate_bell202_ax25(pcm, sample_rate=sr)
    assert dec["ok"] is True
    assert dec["frames"][0]["payload_hex"] == stress_payload.hex()
    assert dec["frames"][0]["fcs_ok"] is True

    chime_wav = tmp_path / "chime_commit.wav"
    ch = synthesize_bell202_chime("commit", out_wav=chime_wav, play=False)
    assert ch["ok"] is True
    assert chime_wav.is_file()
    assert ch["played"] is False
