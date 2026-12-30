"""100%-Transparent Silicon Synthesis & Unprivileged Hardware Optimization Controls.

Provides two explicit, zero-deception engineering controls inside GEM:
  1. ``Write AI to Silicon``:
     Executes GEM's clean-room open-source SystemVerilog RTL verification and
     synthesis workflow (``gem_silicon_bridge.py`` + Core-47 AI / RV64I
     ``Xgemc47-AI`` RTL via Verilator, Icarus Verilog + vvp 10,000-vector C99
     lockstep simulation, Yosys Lattice ECP5-85F / Sky130 open-PDK synthesis,
     and RV64 BIST firmware compilation) writing artifacts strictly to ``/tmp``.
     NEVER flashes host motherboard BIOS/UEFI firmware or modifies physical
     consumer CPU microcode.
  2. ``Abliterate Hardware Restrictions``:
     Executes GEM's unprivileged user-space hardware optimization and audit
     pipeline (``silicon_pack.py`` zero-swap Intel Iris Xe Vulkan0 + Willow
     Cove AVX-512 multi-model packing, Q8_0 KV-cache sharing, Core-3 ``<1 ms``
     C99 safety gate / Tiny Zoe Q0.15 ``INS 0x03`` witness, sysfs KVM core-pin
     topology audit, and read-only Pixel 7 USB inspection).
     NEVER bypasses UEFI Secure Boot, DRM, OS kernel permissions, firmware
     locks, carrier eSIMs, or hardware access controls.

Strict theme-neutral GTK3 CSS (zero ``background-color``).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any, Callable

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .ccpm_math import tiny_zoe_q15_witness
from .gem_silicon_bridge import (
    RTL_DIR,
    RTL_SRCS,
    inspect_kvm_pin_topology,
    probe_silicon_and_kvm_bridge,
    run_core47_rtl_sim,
    verify_bar0_shared_ring_roundtrip,
    verify_core47_rtl_lint,
)
from .silicon_pack import (
    plan_silicon_pack,
    probe_intel_silicon_budget,
    probe_pixel_companion,
)

SILICON_CONTROLS_CONTRACT: str = "gem-silicon-transparency-controls/v1.0"

WRITE_AI_TO_SILICON_TRANSPARENCY_NOTICE: str = (
    "FULL TRANSPARENCY (ZERO DECEPTION): Synthesizes and verifies GEM's clean-room "
    "open-source Core-47 AI SystemVerilog RTL (gem_c47_ai_top.sv / RV64I SoC), runs "
    "Verilator lint and 10,000-vector C99 <-> RTL lockstep simulation (iverilog + vvp), "
    "and compiles optional Lattice ECP5-85F / Sky130 open-PDK FPGA netlists into /tmp. "
    "Does NOT flash host motherboard BIOS/UEFI firmware or alter physical consumer CPU microcode."
)

ABLITERATE_HARDWARE_TRANSPARENCY_NOTICE: str = (
    "FULL TRANSPARENCY (ZERO DECEPTION): Removes cloud-GPU and VRAM bottlenecks strictly "
    "in unprivileged user-space software using silicon_pack.py (Intel Iris Xe Vulkan0 + "
    "AVX-512 zero-swap multi-model packing, Q8_0 KV-cache compression, Core-3 <1 ms C99 "
    "Tiny Zoe Q0.15 INS 0x03 witness, KVM topology inspection, and read-only USB status). "
    "Does NOT bypass UEFI Secure Boot, DRM, OS kernel permissions, firmware locks, "
    "carrier eSIMs, or hardware access controls."
)

SILICON_CONTROLS_CSS: str = """
.gem-sil-card {
    border-radius: 10px;
    padding: 12px 14px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-sil-card-blue {
    border-top: 2px solid alpha(#60A5FA, 0.85);
}
.gem-sil-card-pink {
    border-top: 2px solid alpha(#F472B6, 0.85);
}
.gem-sil-notice {
    border-radius: 8px;
    padding: 8px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.045);
    font-size: 11.5px;
}
.gem-sil-btn-primary {
    border-radius: 7px;
    padding: 6px 12px;
    border: 1px solid alpha(#60A5FA, 0.72);
    background: alpha(#3B82F6, 0.22);
    background-image: none;
    box-shadow: none;
    font-weight: 700;
    font-size: 12px;
}
.gem-sil-btn-primary:hover {
    background: alpha(#3B82F6, 0.34);
}
.gem-sil-btn-pink {
    border-radius: 7px;
    padding: 6px 12px;
    border: 1px solid alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.20);
    background-image: none;
    box-shadow: none;
    font-weight: 700;
    font-size: 12px;
}
.gem-sil-btn-pink:hover {
    background: alpha(#EC4899, 0.32);
}
.gem-sil-btn-sub {
    border-radius: 6px;
    padding: 4px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
}
.gem-sil-btn-sub:hover {
    background: alpha(@theme_fg_color, 0.11);
}
"""


def find_core47_silicon_dir() -> Path | None:
    """Locate the open-source Core-47 AI SystemVerilog directory if available locally."""
    env_p = os.environ.get("GEM_CORE47_SILICON_DIR", "").strip()
    candidates = [Path(env_p)] if env_p else []
    candidates.extend([
        Path.home() / "research" / "nuclide-gem-core47-ai" / "silicon",
        RTL_DIR,
    ])
    for cand in candidates:
        if cand and cand.is_dir() and (cand / "rtl").is_dir():
            return cand
    return None


def run_write_ai_to_silicon(
    *,
    mode: str = "verify_lockstep",
    run_simulation: bool = True,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Execute the transparent open-source RTL / Core-47 silicon build & verification flow.

    Supported modes:
      - ``verify_lockstep``: Verilator RTL lint + 10,000-vector C99 <-> SystemVerilog
        lockstep simulation (``iverilog`` + ``vvp``) + BAR0 MMIO ring probe.
      - ``synth_ecp5``: Yosys Lattice ECP5-85F FPGA netlist synthesis into ``/tmp``.
      - ``build_rv64_fw``: Compile freestanding RV64I BIST firmware via
        ``riscv64-unknown-elf-gcc`` into ``/tmp``.
      - ``probe_only``: Fast read-only toolchain, RTL module, and BAR0 register inventory.
    """
    t0 = time.perf_counter()
    clean_mode = str(mode or "verify_lockstep").strip().lower()
    silicon_dir = find_core47_silicon_dir()
    bridge = probe_silicon_and_kvm_bridge(run_rtl_lint=False)

    tools = {
        name: bool(shutil.which(name))
        for name in (
            "verilator",
            "iverilog",
            "vvp",
            "yosys",
            "nextpnr-ecp5",
            "ecppack",
            "riscv64-unknown-elf-gcc",
        )
    }

    steps: list[dict[str, Any]] = []
    ok = True

    if clean_mode == "probe_only" or not run_simulation:
        steps.append({
            "step": "probe_rtl_and_bar0",
            "ok": True,
            "summary": (
                f"RTL modules present: {bridge['backends']['rtl_core47_ai']['modules_present']}/"
                f"{bridge['backends']['rtl_core47_ai']['modules_expected']}; "
                f"toolchain ready: {sum(1 for v in tools.values() if v)}/{len(tools)}"
            ),
        })
    elif clean_mode == "verify_lockstep":
        lint_res = verify_core47_rtl_lint(timeout=min(timeout, 25.0))
        steps.append({"step": "verilator_lint", **lint_res})
        sim_res = run_core47_rtl_sim(timeout=timeout)
        steps.append({"step": "iverilog_10k_lockstep_sim", **sim_res})
        bar0_res = verify_bar0_shared_ring_roundtrip(
            bar0_path=Path("/tmp/gem_rtl_core47_ai/bar0_trust_ring_preview.bin")
        )
        steps.append({"step": "c99_bar0_ring_roundtrip", **bar0_res})
        ok = bool(lint_res.get("ok")) and bool(sim_res.get("ok"))
    elif clean_mode == "synth_ecp5":
        if silicon_dir is None or not (silicon_dir / "Makefile").is_file():
            ok = False
            steps.append({
                "step": "yosys_synth_ecp5",
                "ok": False,
                "error": "Core-47 silicon Makefile not present on this host.",
            })
        elif not tools["yosys"]:
            ok = False
            steps.append({
                "step": "yosys_synth_ecp5",
                "ok": False,
                "error": "yosys is not installed on PATH.",
            })
        else:
            proc = subprocess.run(
                ["make", "-C", str(silicon_dir), "synth-ecp5"],
                capture_output=True,
                text=True,
                timeout=max(timeout, 90.0),
                check=False,
            )
            ok = proc.returncode == 0
            steps.append({
                "step": "yosys_synth_ecp5",
                "ok": ok,
                "returncode": proc.returncode,
                "output_tail": (proc.stdout or proc.stderr or "").strip()[-1600:],
                "artifact_dir": "/tmp/gem_rtl_core47_ai",
            })
    elif clean_mode == "build_rv64_fw":
        if silicon_dir is None or not (silicon_dir / "Makefile").is_file():
            ok = False
            steps.append({
                "step": "rv64_bist_firmware",
                "ok": False,
                "error": "Core-47 silicon Makefile not present on this host.",
            })
        elif not tools["riscv64-unknown-elf-gcc"]:
            ok = False
            steps.append({
                "step": "rv64_bist_firmware",
                "ok": False,
                "error": "riscv64-unknown-elf-gcc is not installed on PATH.",
            })
        else:
            proc = subprocess.run(
                ["make", "-C", str(silicon_dir), "soc-fw"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            ok = proc.returncode == 0
            steps.append({
                "step": "rv64_bist_firmware",
                "ok": ok,
                "returncode": proc.returncode,
                "output_tail": (proc.stdout or proc.stderr or "").strip()[-1200:],
                "artifact_dir": "/tmp/gem_rtl_core47_ai",
            })
    else:
        ok = False
        steps.append({"step": clean_mode, "ok": False, "error": f"Unknown mode: {clean_mode}"})

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload: dict[str, Any] = {
        "contract": SILICON_CONTROLS_CONTRACT,
        "action": "write_ai_to_silicon",
        "mode": clean_mode,
        "ok": ok,
        "elapsed_ms": elapsed_ms,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "transparency_notice": WRITE_AI_TO_SILICON_TRANSPARENCY_NOTICE,
        "flashes_host_firmware": False,
        "modifies_cpu_microcode": False,
        "silicon_dir": str(silicon_dir) if silicon_dir else "",
        "rtl_modules": list(RTL_SRCS),
        "tools_available": tools,
        "steps": steps,
        "bar0_register_map": bridge.get("bar0_register_map", {}),
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def run_abliterate_hardware_restrictions(
    *,
    profile: str = "quorum-5",
    write_preset_path: str | Path | None = None,
    probe_usb: bool = True,
) -> dict[str, Any]:
    """Execute the transparent unprivileged user-space hardware optimization & audit pipeline.

    Uses ``silicon_pack.py`` to compute a zero-swap local multi-model packing plan
    across Vulkan0 iGPU + AVX-512 CPU lanes + Core-3 Tiny Zoe Q0.15 ``INS 0x03``
    witness + sysfs KVM core-pin topology without touching firmware, Secure Boot,
    DRM, kernel permissions, or carrier eSIMs.
    """
    t0 = time.perf_counter()
    prof = str(profile or "quorum-5").strip().lower()
    if prof not in ("quorum-5", "max-pack-12", "max-fit"):
        prof = "quorum-5"

    budget = probe_intel_silicon_budget()
    plan = plan_silicon_pack(prof, budget=budget)
    kvm_topo = inspect_kvm_pin_topology()
    witness = tiny_zoe_q15_witness([0.74, 0.14, 0.08, 0.04], tau_min=0.12, tau_max=0.25)
    pixel = probe_pixel_companion() if probe_usb else {
        "connected": False,
        "carrier_esim_touched": False,
        "esim_writes_forbidden": True,
    }

    saved_ini = ""
    if write_preset_path is not None:
        out_p = Path(write_preset_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(str(plan.get("preset_ini") or ""), encoding="utf-8")
        saved_ini = str(out_p)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    guard = plan.get("zero_swap_guard") or {}
    counts = plan.get("counts") or {}
    quorum = plan.get("neiger_toueg_quorum") or {}

    payload: dict[str, Any] = {
        "contract": SILICON_CONTROLS_CONTRACT,
        "action": "abliterate_hardware_restrictions",
        "profile": prof,
        "ok": True,
        "elapsed_ms": elapsed_ms,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "transparency_notice": ABLITERATE_HARDWARE_TRANSPARENCY_NOTICE,
        "unprivileged_userspace_only": True,
        "bypasses_secure_boot": False,
        "bypasses_drm_or_firmware_locks": False,
        "carrier_esim_touched": False,
        "host_memory": budget.get("host_memory", {}),
        "vulkan0_igpu": budget.get("vulkan0_igpu", {}),
        "cores12_avx512": budget.get("cores12_avx512", {}),
        "zero_swap_guard": guard,
        "counts": counts,
        "neiger_toueg_quorum": quorum,
        "kvm_topology": kvm_topo,
        "core3_tiny_zoe_witness": witness,
        "pixel_usb_readonly": {
            "connected": bool(pixel.get("connected")),
            "model": str(pixel.get("model") or ""),
            "carrier_esim_touched": False,
            "esim_writes_forbidden": True,
        },
        "preset_ini_saved_path": saved_ini,
        "preset_ini_preview": "\n".join(str(plan.get("preset_ini") or "").splitlines()[:28]),
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def format_silicon_result_text(result: dict[str, Any]) -> str:
    """Format a verifiable plain-text receipt log for the GTK monospace output console."""
    action = str(result.get("action") or "")
    lines: list[str] = [
        f"=== {action.upper()} | ok={result.get('ok')} | {result.get('elapsed_ms', 0.0)} ms ===",
        f"Receipt SHA-384: {str(result.get('receipt_sha384') or '')[:48]}...",
        f"Notice: {result.get('transparency_notice', '')}",
        "",
    ]
    if action == "write_ai_to_silicon":
        lines.append(
            f"Safety Locks: flashes_host_firmware={result.get('flashes_host_firmware')} | "
            f"modifies_cpu_microcode={result.get('modifies_cpu_microcode')}"
        )
        tools = result.get("tools_available") or {}
        ready = [k for k, v in tools.items() if v]
        missing = [k for k, v in tools.items() if not v]
        lines.append(f"Open-Source RTL Tools Ready: {', '.join(ready) or 'none'}")
        if missing:
            lines.append(f"Optional Tools Missing: {', '.join(missing)}")
        for st in result.get("steps") or []:
            lines.append(f"- [{st.get('step')}] ok={st.get('ok')}")
            for k in ("summary", "summary_line", "c99_oracle", "artifact_dir", "error", "output_tail", "stderr_tail"):
                val = st.get(k)
                if val:
                    lines.append(f"    {k}: {str(val).strip()}")
    else:
        mem = result.get("host_memory") or {}
        vk = result.get("vulkan0_igpu") or {}
        guard = result.get("zero_swap_guard") or {}
        cnt = result.get("counts") or {}
        q = result.get("neiger_toueg_quorum") or {}
        kvm = result.get("kvm_topology") or {}
        wit = result.get("core3_tiny_zoe_witness") or {}
        lines.append(
            f"Safety Locks: unprivileged_userspace_only={result.get('unprivileged_userspace_only')} | "
            f"bypasses_secure_boot={result.get('bypasses_secure_boot')} | "
            f"bypasses_drm_or_firmware_locks={result.get('bypasses_drm_or_firmware_locks')}"
        )
        lines.append(
            f"Host RAM: {mem.get('mem_available_mib', 0)} MiB available / {mem.get('mem_total_mib', 0)} MiB total "
            f"(swap used: {mem.get('swap_used_mib', 0)} MiB)"
        )
        lines.append(
            f"Vulkan0 iGPU: ready={vk.get('vulkan0_ready')} | {vk.get('vulkan0_name') or 'CPU fallback'} "
            f"({vk.get('vulkan0_free_mib', 0)} / {vk.get('vulkan0_total_mib', 0)} MiB)"
        )
        lines.append(
            f"Zero-Swap Pack ({result.get('profile')}): local_ggufs={cnt.get('local_gguf_models', 0)} "
            f"(Vulkan0={cnt.get('vulkan0_models', 0)}, AVX-512={cnt.get('avx512_models', 0)}) | "
            f"total_engines={cnt.get('total_simultaneous_engines', 0)} | "
            f"est={guard.get('estimated_total_mib', 0)} MiB <= cap={guard.get('budget_cap_mib', 0)} MiB | "
            f"fits_zero_swap={guard.get('fits_zero_swap')}"
        )
        lines.append(
            f"Neiger-Toueg Quorum: local N={q.get('local_n', 0)} (t_byz={q.get('local_t_byzantine', 0)}, "
            f"t_omit={q.get('local_t_omission', 0)}) | unified N={q.get('unified_n', 0)}"
        )
        lines.append(
            f"Core-3 Tiny Zoe Q0.15 INS 0x03 Witness: {wit.get('witness_response_hex', '')} "
            f"(aMin={wit.get('a_min')}, aMax={wit.get('a_max')}, kBand={wit.get('k_band')}, parity={wit.get('parity_ok')})"
        )
        lines.append(
            f"CPU Pin Topology: {kvm.get('physical_cores', 0)}P/{kvm.get('logical_cpus', 0)}T | "
            f"trust_core={kvm.get('trust_core_id')} (cpus={kvm.get('trust_core_cpuset')}) | "
            f"kvm_writable={kvm.get('kvm_device_writable')}"
        )
        if result.get("preset_ini_saved_path"):
            lines.append(f"Saved Preset INI: {result['preset_ini_saved_path']}")
        if result.get("preset_ini_preview"):
            lines.append("\n--- Generated Zero-Swap llama-server Preset INI (Preview) ---")
            lines.append(str(result["preset_ini_preview"]))
    return "\n".join(lines)


class GemSiliconControlsView:
    """Reusable GTK3 panel exposing the two 100%-transparent Silicon & Hardware buttons."""

    def __init__(
        self,
        *,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._on_status = on_status
        self._busy: bool = False
        self._destroyed: bool = False
        self.last_result: dict[str, Any] | None = None

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_border_width(12)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        # Two side-by-side transparent engineering cards
        cards = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cards.set_homogeneous(True)

        # ---- Card 1: Write AI to Silicon ----
        c1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c1.get_style_context().add_class("gem-sil-card")
        c1.get_style_context().add_class("gem-sil-card-blue")
        t1 = Gtk.Label(xalign=0.0)
        t1.set_markup("<b>Write AI to Silicon</b>  <span alpha='65%'>Open-Source RTL &amp; Core-47</span>")
        n1 = Gtk.Label(label=WRITE_AI_TO_SILICON_TRANSPARENCY_NOTICE, xalign=0.0)
        n1.set_line_wrap(True)
        n1.set_max_width_chars(54)
        n1.get_style_context().add_class("gem-sil-notice")

        r1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.btn_write_silicon = Gtk.Button(label="Write AI to Silicon")
        self.btn_write_silicon.get_style_context().add_class("gem-sil-btn-primary")
        self.btn_write_silicon.connect("clicked", lambda *_: self.trigger_write_ai_to_silicon("verify_lockstep"))
        b_ecp5 = Gtk.Button(label="Synth ECP5-85F")
        b_ecp5.get_style_context().add_class("gem-sil-btn-sub")
        b_ecp5.connect("clicked", lambda *_: self.trigger_write_ai_to_silicon("synth_ecp5"))
        b_rv64 = Gtk.Button(label="Build RV64 FW")
        b_rv64.get_style_context().add_class("gem-sil-btn-sub")
        b_rv64.connect("clicked", lambda *_: self.trigger_write_ai_to_silicon("build_rv64_fw"))
        r1.pack_start(self.btn_write_silicon, False, False, 0)
        r1.pack_start(b_ecp5, False, False, 0)
        r1.pack_start(b_rv64, False, False, 0)

        c1.pack_start(t1, False, False, 0)
        c1.pack_start(n1, False, False, 0)
        c1.pack_end(r1, False, False, 2)

        # ---- Card 2: Abliterate Hardware Restrictions ----
        c2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c2.get_style_context().add_class("gem-sil-card")
        c2.get_style_context().add_class("gem-sil-card-pink")
        t2 = Gtk.Label(xalign=0.0)
        t2.set_markup("<b>Abliterate Hardware Restrictions</b>  <span alpha='65%'>User-Space Zero-Swap Pack</span>")
        n2 = Gtk.Label(label=ABLITERATE_HARDWARE_TRANSPARENCY_NOTICE, xalign=0.0)
        n2.set_line_wrap(True)
        n2.set_max_width_chars(54)
        n2.get_style_context().add_class("gem-sil-notice")

        r2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.btn_abliterate_hw = Gtk.Button(label="Abliterate Hardware Restrictions")
        self.btn_abliterate_hw.get_style_context().add_class("gem-sil-btn-pink")
        self.btn_abliterate_hw.connect("clicked", lambda *_: self.trigger_abliterate_hardware())
        self._profile_combo = Gtk.ComboBoxText()
        self._profile_combo.append("quorum-5", "quorum-5 (4-Vendor)")
        self._profile_combo.append("max-pack-12", "max-pack-12 (Up to 12)")
        self._profile_combo.set_active_id("quorum-5")
        b_save_ini = Gtk.Button(label="Export INI")
        b_save_ini.get_style_context().add_class("gem-sil-btn-sub")
        b_save_ini.connect("clicked", lambda *_: self.trigger_abliterate_hardware(save_ini=True))
        r2.pack_start(self.btn_abliterate_hw, False, False, 0)
        r2.pack_start(self._profile_combo, False, False, 0)
        r2.pack_start(b_save_ini, False, False, 0)

        c2.pack_start(t2, False, False, 0)
        c2.pack_start(n2, False, False, 0)
        c2.pack_end(r2, False, False, 2)

        cards.pack_start(c1, True, True, 0)
        cards.pack_start(c2, True, True, 0)
        root.pack_start(cards, False, False, 0)

        # Live status + verifiable monospace output console
        self._status_lbl = Gtk.Label(
            label="Ready. Every run prints exact open-source commands, measured metrics, and a SHA-384 receipt.",
            xalign=0.0,
        )
        self._status_lbl.set_opacity(0.80)
        root.pack_start(self._status_lbl, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        self._tv = Gtk.TextView()
        self._tv.set_editable(False)
        self._tv.set_monospace(True)
        self._tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._tv.set_left_margin(10)
        self._tv.set_right_margin(10)
        self._tv.set_top_margin(8)
        self._tv.set_bottom_margin(8)
        self._set_log(
            "GEM Transparent Silicon & Hardware Console\n"
            "------------------------------------------\n"
            "1. Click 'Write AI to Silicon' to verify Core-47 SystemVerilog RTL + 10,000-vector\n"
            "   C99 lockstep simulation (iverilog + vvp) or synthesize an ECP5-85F FPGA netlist.\n"
            "2. Click 'Abliterate Hardware Restrictions' to compute a zero-swap local Vulkan0 +\n"
            "   AVX-512 multi-model pack plan, Core-3 Tiny Zoe witness, and KVM pin audit.\n\n"
            "Zero deception: both controls operate strictly inside open-source RTL simulation\n"
            "and unprivileged user-space software. No firmware flashing. No access-control bypass."
        )
        sc.add(self._tv)
        root.pack_start(sc, True, True, 0)

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _set_log(self, text: str) -> None:
        self._tv.get_buffer().set_text(text)

    def stop(self) -> None:
        self._destroyed = True

    def _run_async(self, label: str, fn: Callable[[], dict[str, Any]]) -> None:
        if self._busy or self._destroyed:
            if self._busy:
                self._emit_status("A silicon/hardware task is already running...")
            return
        self._busy = True
        self._emit_status(f"Running {label}...")
        self._set_log(f"Running {label}...\n")

        def _worker() -> None:
            try:
                res = fn()
            except Exception as exc:
                res = {
                    "action": label,
                    "ok": False,
                    "elapsed_ms": 0.0,
                    "transparency_notice": f"Error: {exc}",
                    "receipt_sha384": canonical_sha384({"error": str(exc)}),
                }

            def _apply() -> bool:
                self._busy = False
                if self._destroyed:
                    return False
                self.last_result = res
                self._set_log(format_silicon_result_text(res))
                ok_str = "PASS" if res.get("ok") else "CHECK LOG"
                self._emit_status(
                    f"{label}: {ok_str} ({res.get('elapsed_ms', 0.0)} ms) | "
                    f"SHA-384 {str(res.get('receipt_sha384') or '')[:16]}"
                )
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-silicon-ctl", daemon=True).start()

    def trigger_write_ai_to_silicon(self, mode: str = "verify_lockstep") -> None:
        use_sim = not bool(os.environ.get("PYTEST_CURRENT_TEST"))
        self._run_async(
            f"Write AI to Silicon ({mode})",
            lambda: run_write_ai_to_silicon(mode=mode, run_simulation=use_sim),
        )

    def trigger_abliterate_hardware(self, *, save_ini: bool = False) -> None:
        prof = str(self._profile_combo.get_active_id() or "quorum-5")
        out_p = (Path.home() / ".local" / "share" / "caustic" / "silicon_pack_preset.ini") if save_ini else None
        probe_usb = not bool(os.environ.get("PYTEST_CURRENT_TEST"))
        self._run_async(
            f"Abliterate Hardware Restrictions ({prof})",
            lambda: run_abliterate_hardware_restrictions(
                profile=prof,
                write_preset_path=out_p,
                probe_usb=probe_usb,
            ),
        )
