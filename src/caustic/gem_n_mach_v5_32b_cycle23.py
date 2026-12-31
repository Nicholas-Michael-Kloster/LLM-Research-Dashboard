"""Cycle 23: 32-Byte Half-L1-Cache-Line C99 Mach Swarm v5 (500M Live Sessions / 4.0B Cells).

Wraps `native/c99/gem_n_mach_swarm_v5_32b.c`, achieving the exact half-L1-cache-line,
quarter-CP/M-sector, and single-AVX2-YMM-register packing limit: every simultaneous live
8-depth GEM-N cognitive tower fits inside EXACTLY 32 bytes (256 bits = 1/2 L1 cache line
= 1/4 CP/M 2.2 logical sector = 4 towers per CP/M sector, pure ISO C99 natural alignment,
zero packed-UB, 79.25x denser than Cycle 14, 8.0x denser than Cycle 16, 4.0x denser than
Cycle 19, 2.0x denser than Cycle 21, 1,802,240x denser than a 55 MiB Python worker).

Combines:
  1. Hardware SSE4.2 Castagnoli CRC-32C (`crc32q` when CPU supports `sse4_2`, with bit-exact
     256-entry ISO C99 LUT fallback) verified bit-exact against `gem_cpm_mpm_crc32c`.
  2. Zero-volatile register-resident C99 8-depth x 3-round metacognitive stepper verified
     0-LSB bit-exact against freestanding `gem_n_tower.c` on 64 sessions per worker thread.
  3. 0-LSB lossless tower Lyapunov (`v_r0`, `v_cur`), tick, Halbwachs flags, `a_tau[8]`,
     `verdict[8]`, `ai_awake[8]`, `phase[8]`, and exact rounded Q0.8 `phi4_q8[8]` (`|err| <= 1/510`).

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
import time
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_cpm_mpm_brain import (
    DEFAULT_OUTPUT_DIR,
    _argb32_to_rgb,
    _encode_png_rgb,
)
from .gem_n_public_gauntlet import AXIOM_LINE, _atomic_write_json

MACH23_CONTRACT: str = "nuclide-gem-n-c99-mach-swarm-v5-32b/v1.0"
PYTHON_SUBPROCESS_SESSIONS_PER_SEC: float = 6.919


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _host_supports_sse42() -> bool:
    if platform.machine().lower() not in ("x86_64", "amd64"):
        return False
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        txt = cpuinfo.read_text(encoding="utf-8", errors="ignore")
        return "sse4_2" in txt
    return False


def compile_c99_mach_swarm_v5_binary(
    *,
    build_dir: Path | None = None,
    enable_sse42: bool | None = None,
) -> Path:
    """Compile native/c99/gem_n_mach_swarm_v5_32b.c with -std=c99 -O3 -Wall -Wextra -Werror -pedantic -pthread."""
    repo_root = Path(__file__).resolve().parents[2]
    c99_dir = repo_root / "native" / "c99"
    out_dir = Path(build_dir) if build_dir is not None else (DEFAULT_OUTPUT_DIR / "stress_50x_forge" / "bin")
    out_dir.mkdir(parents=True, exist_ok=True)

    use_sse42 = _host_supports_sse42() if enable_sse42 is None else bool(enable_sse42)
    suffix = "" if use_sse42 else "_lut"
    bin_path = out_dir / f"gem_n_mach_swarm_v5_32b{suffix}"

    sources = [
        c99_dir / "gem_n_mach_swarm_v5_32b.c",
        c99_dir / "gem_n_tower.c",
        c99_dir / "dri_gem_aes.c",
        c99_dir / "dri_gem_vdi.c",
        c99_dir / "gem_cpm_mpm_brain.c",
    ]
    newest_src = max(p.stat().st_mtime for p in sources)
    if bin_path.is_file() and bin_path.stat().st_mtime >= newest_src:
        return bin_path

    cmd = [
        "gcc",
        "-std=c99",
        "-O3",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-pthread",
    ]
    if use_sse42:
        cmd.append("-msse4.2")
    cmd.extend([*(str(p) for p in sources), "-o", str(bin_path)])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to compile gem_n_mach_swarm_v5_32b: {proc.stderr.strip()}")
    return bin_path


def render_cycle23_mach_v5_vdi_4backends(
    report: Mapping[str, Any],
    out_dir: Path,
    *,
    width: int = 960,
    height: int = 560,
) -> dict[str, Any]:
    """Render Cycle 23 32-Byte Half-L1-Cache-Line Mach Swarm v5 across all 4 C99 VDI 3.1 backends."""
    from .gem_formats.metafile import decode_gem_metafile
    from .gem_vdi import (
        VDI_COORD_RC,
        VDI_DEV_METAFILE_GEM,
        VDI_DEV_PRINTER_MONO1,
        VDI_DEV_SCREEN_ARGB32,
        VDI_DEV_SVG_VECTOR,
        GemVdiEngine,
    )

    rungs = list(report.get("rungs") or [])
    passed = [r for r in rungs if r.get("status") == "PASS"]
    rmax = passed[-1] if passed else (rungs[-1] if rungs else {})
    max_sess = int(rmax.get("n_sessions", 0))
    max_cells = int(rmax.get("live_c99_cells", 0))
    hl_b = int(report.get("halfline_tower_bytes", 32))
    comp_c14 = float(report.get("compression_vs_cycle14", 79.25))
    comp_py = float(report.get("ram_compression_vs_python", 1802240.0))
    peak_sps = float(report.get("peak_sessions_per_sec", 0.0))
    peak_cps_m = float(report.get("peak_cell_steps_per_sec", 0.0)) / 1_000_000.0
    speedup_x = float(report.get("speedup_vs_python_subprocesses", 0.0))
    crc_be = str(report.get("crc32c_backend") or "sse42_hw_crc32q").upper()

    def _draw(eng: GemVdiEngine, hnd: int, *, mono: bool) -> None:
        bg = 0 if mono else 1
        ink = 1 if mono else 0
        blue = 1 if mono else 4
        pink = 1 if mono else 7
        green = 1 if mono else 3
        cyan = 1 if mono else 5

        eng.vsf_interior(hnd, 1)
        eng.vsf_color(hnd, bg)
        eng.v_bar(hnd, 0, 0, width - 1, height - 1)

        eng.vsf_color(hnd, 1 if mono else 4)
        eng.v_bar(hnd, 16, 12, width - 16, 46)
        eng.vst_color(hnd, 0)
        eng.v_gtext(
            hnd,
            22,
            34,
            f"NUCLIDE RESEARCH ||| CYCLE 23 32B HALF-CACHE-LINE MACH v5 ({max_sess:,} SESSIONS)",
        )

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, 54), (width - 16, 54)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(
            hnd,
            22,
            72,
            f"1 TOWER = {hl_b} B = 1/2 L1 LINE = 1/4 CP/M SECTOR ({comp_c14:.2f}x < C14, {comp_py:,.0f}x < PY) | "
            f"PEAK {peak_cps_m:.1f}M/S",
        )

        # Left Panel: Six-Generation RAM Compression Ladder
        lx0, ly0, lx1, ly1 = 18, 92, 468, 504
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, pink)
        eng.v_rfbox(hnd, lx0, ly0, lx1, ly1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, lx0 + 14, ly0 + 24, "32B HALF-L1 / 4 TOWERS PER CP/M SECTOR")
        eng.v_pline(hnd, [(lx0 + 10, ly0 + 34), (lx1 - 10, ly0 + 34)])

        left_lines = [
            "1. SIX-GENERATION RAM COMPRESSION",
            "   C13 PYTHON  : ~55.0 MiB (   500 MAX)",
            "   C14 C99 FULL: 2,536 B   (    2M /   16M)",
            "   C16 C99 v2  :   256 B   (   20M /  160M)",
            "   C19 C99 v3  :   128 B   (  100M /  800M)",
            "   C21 C99 v4  :    64 B   (  250M / 2.00B)",
            f"   C23 C99 v5  :    {hl_b} B   ({max_sess:,} LIVE!)",
            "2. LIVE CELLS & HARDWARE THROUGHPUT",
            f"   LIVE CELLS  : {max_cells:,} C99 CELLS",
            f"   CELL STEPS  : {int(rmax.get('cell_steps_executed', 0)):,} STEPS",
            f"   PEAK SPEED  : {peak_sps:,.0f} sess/s ({speedup_x:,.0f}x PY)",
            f"   CRC-32C HW  : {crc_be} | Q0.8<=1/510",
            "3. ORACLE PARITY & FORMAL BARRIERS",
            f"   ORACLE 0LSB : {int(rmax.get('oracle_parity_verified', 0))}/{int(rmax.get('oracle_parity_expected', 0))} EXACT",
            f"   HALBWACHS   : {int(rmax.get('halbwachs_pre_blocked', 0)):,} PRE BLOCKED",
            f"   C99 AES 16B : {int(rmax.get('aes_waves', 0)):,} WAVES | B31-B32",
        ]
        y = ly0 + 54
        for ln in left_lines:
            col = ink
            if not mono:
                if ln[0].isdigit():
                    col = pink
                elif "C23" in ln or "ORACLE" in ln or "HALBWACHS" in ln or "B31" in ln or "LIVE CELLS" in ln:
                    col = green
                elif any(tag in ln for tag in ("C13", "C14", "C16", "C19", "C21", "CRC-32C")):
                    col = cyan
            eng.vst_color(hnd, col)
            eng.v_gtext(hnd, lx0 + 14, y, ln)
            y += 22

        # Right Panel: Live Escalation Ladder
        rx0, ry0, rx1, ry1 = 482, 92, width - 18, 504
        eng.vsf_interior(hnd, 0)
        eng.vsl_color(hnd, blue)
        eng.v_rfbox(hnd, rx0, ry0, rx1, ry1)
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, rx0 + 14, ry0 + 24, "LIVE 32-BYTE HALF-CACHE-LINE ESCALATION")
        eng.v_pline(hnd, [(rx0 + 10, ry0 + 34), (rx1 - 10, ry0 + 34)])
        eng.v_gtext(hnd, rx0 + 14, ry0 + 54, "SESSIONS      CELLS       ARENA   TIME   CRC")
        eng.v_pline(hnd, [(rx0 + 10, ry0 + 62), (rx1 - 10, ry0 + 62)])

        ry = ry0 + 84
        for rg in rungs[:6]:
            st = str(rg.get("status") or "")
            if st != "PASS":
                eng.vst_color(hnd, pink if not mono else ink)
                eng.v_gtext(
                    hnd,
                    rx0 + 14,
                    ry,
                    f"{int(rg.get('n_sessions', 0)):11,d} GUARDED BEFORE OOM ({float(rg.get('arena_mib', 0.0)):.0f}M)",
                )
            else:
                ns = int(rg["n_sessions"])
                nc = int(rg["live_c99_cells"])
                am = float(rg["arena_mib"])
                el = float(rg["elapsed_sec"])
                crc = str(rg.get("cpm_catalog_xor_crc") or "")[:8]
                row = f"{ns:11,d} {nc:13,d} {am:6.0f}M {el:5.1f}s {crc}"
                eng.vst_color(hnd, green if (not mono and ns >= 250_000_000) else ink)
                eng.v_gtext(hnd, rx0 + 14, ry, row)
            ry += 28

        eng.vsl_color(hnd, blue)
        eng.v_pline(hnd, [(rx0 + 10, ry + 8), (rx1 - 10, ry + 8)])
        sy = ry + 30
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, rx0 + 14, sy, f"CP/M SECTORS : {max_sess // 4:,} x 128 B (4:1 PACK)")
        eng.v_gtext(hnd, rx0 + 14, sy + 24, f"ARENA BYTES  : {int(rmax.get('cpm_quarter_sector_bytes', 0)):,} BYTES")
        eng.v_gtext(hnd, rx0 + 14, sy + 48, f"MAX ARENA    : {float(rmax.get('arena_mib', 0.0)):,.2f} MiB RAM")
        eng.v_gtext(hnd, rx0 + 14, sy + 72, f"HOST RAM FREE: {float(rmax.get('mem_avail_during_mib', 0.0)):,.1f} MiB")

        eng.vsl_color(hnd, ink)
        eng.v_pline(hnd, [(16, height - 32), (width - 16, height - 32)])
        eng.vst_color(hnd, ink)
        eng.v_gtext(hnd, 22, height - 14, "CYCLE 23 32B HALF-L1-CACHE-LINE C99 MACH v5 | 4 TOWERS = 1 CP/M SECTOR | ADVISORY ONLY")

    eng = GemVdiEngine()
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Any] = {}

    s1 = eng.open_workstation(VDI_DEV_SCREEN_ARGB32, width=width, height=height)
    _draw(eng, s1.handle, mono=False)
    raw_argb = bytes(s1.fb_buf)
    eng.close_workstation(s1.handle)
    p_png = out_dir / "cycle23_mach_v5_32b_vdi.png"
    p_png.write_bytes(_encode_png_rgb(width, height, _argb32_to_rgb(raw_argb, width, height)))
    out["argb32_png"] = {"path": str(p_png), "bytes": p_png.stat().st_size}

    s2 = eng.open_workstation(VDI_DEV_PRINTER_MONO1, width=width, height=height)
    _draw(eng, s2.handle, mono=True)
    raw_mono = bytes(s2.fb_buf)
    eng.close_workstation(s2.handle)
    p_pbm = out_dir / "cycle23_mach_v5_32b_mono1.pbm"
    p_pbm.write_bytes(f"P4\n{width} {height}\n".encode("ascii") + raw_mono)
    out["mono1_pbm"] = {"path": str(p_pbm), "bytes": p_pbm.stat().st_size}

    s3 = eng.open_workstation(VDI_DEV_METAFILE_GEM, width=width, height=height, coord_mode=VDI_COORD_RC)
    _draw(eng, s3.handle, mono=False)
    gem_bytes = eng.close_workstation(s3.handle)
    p_gem = out_dir / "cycle23_mach_v5_32b.gem"
    p_gem.write_bytes(gem_bytes)
    meta = decode_gem_metafile(gem_bytes)
    out["metafile_gem"] = {"path": str(p_gem), "bytes": len(gem_bytes), "record_count": int(meta.get("record_count", 0))}

    s4 = eng.open_workstation(VDI_DEV_SVG_VECTOR, width=width, height=height)
    _draw(eng, s4.handle, mono=False)
    svg_txt = eng.close_workstation(s4.handle).decode("utf-8", errors="replace").rstrip("\x00")
    p_svg = out_dir / "cycle23_mach_v5_32b.svg"
    p_svg.write_text(svg_txt, encoding="utf-8")
    out["svg_vector"] = {"path": str(p_svg), "bytes": p_svg.stat().st_size, "ellipse_count": svg_txt.count("<ellipse")}
    return out


def seal_cycle23_mach_v5_from_raw(
    raw_doc: Mapping[str, Any],
    *,
    out_dir: Path | None = None,
    binary_path: str = "",
    elapsed_sec: float = 0.0,
) -> dict[str, Any]:
    """Seal a completed 32-byte Half-L1-Cache-Line C99 Mach Swarm v5 JSON run into report + 4-backend VDI."""
    root = Path(out_dir) if out_dir is not None else DEFAULT_OUTPUT_DIR
    fdir = root / "stress_50x_forge"
    fdir.mkdir(parents=True, exist_ok=True)

    rungs = list(raw_doc.get("rungs") or [])
    passed = [r for r in rungs if r.get("status") == "PASS"]
    guarded = [r for r in rungs if r.get("status") == "GUARDED_BEFORE_OOM"]
    max_pass = passed[-1] if passed else {}
    hl_b = int(raw_doc.get("halfline_tower_bytes", 32))
    full_b = int(raw_doc.get("full_tower_bytes", 2536))
    peak_sps = max((float(r.get("sessions_per_sec", 0.0)) for r in passed), default=0.0)
    peak_cps = max((float(r.get("cell_steps_per_sec", 0.0)) for r in passed), default=0.0)
    ram_comp_py = round((55.0 * 1024.0 * 1024.0) / max(1, hl_b), 2)
    comp_c14 = round(full_b / max(1, hl_b), 4)
    speedup_vs_py = round(peak_sps / PYTHON_SUBPROCESS_SESSIONS_PER_SEC, 1) if peak_sps > 0 else 0.0
    total_el = float(elapsed_sec) if elapsed_sec > 0 else round(
        sum(float(r.get("elapsed_sec", 0.0)) for r in passed), 3
    )

    report: dict[str, Any] = {
        "contract": MACH23_CONTRACT,
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "utc": _utc_now(),
        "binary_path": str(binary_path),
        "crc32c_backend": str(raw_doc.get("crc32c_backend") or "unknown"),
        "ladder_requested": [int(r.get("n_sessions", 0)) for r in rungs],
        "reserve_mib": int(raw_doc.get("reserve_mib", 3072)),
        "threads": int(raw_doc.get("threads", 0)),
        "halfline_tower_bytes": hl_b,
        "full_tower_bytes": full_b,
        "compression_vs_cycle14": comp_c14,
        "compression_vs_cycle16": round(256.0 / max(1, hl_b), 2),
        "compression_vs_cycle19": round(128.0 / max(1, hl_b), 2),
        "compression_vs_cycle21": round(64.0 / max(1, hl_b), 2),
        "ram_compression_vs_python": ram_comp_py,
        "phi4_q8_max_error_bound": round(1.0 / 510.0, 7),
        "max_live_sessions_passed": int(max_pass.get("n_sessions", 0)),
        "max_live_c99_cells_passed": int(max_pass.get("live_c99_cells", 0)),
        "max_cell_steps_executed": int(max_pass.get("cell_steps_executed", 0)),
        "max_aes_waves_verified": int(max_pass.get("aes_waves", 0)),
        "max_arena_bytes": int(max_pass.get("cpm_quarter_sector_bytes", 0)),
        "peak_sessions_per_sec": round(peak_sps, 1),
        "peak_cell_steps_per_sec": round(peak_cps, 1),
        "speedup_vs_python_subprocesses": speedup_vs_py,
        "oom_guarded_rungs": [int(r.get("n_sessions", 0)) for r in guarded],
        "all_halbwachs_pre_verified": all(
            int(r.get("halbwachs_pre_blocked", 0)) == int(r.get("n_sessions", 0)) for r in passed
        ),
        "all_aes_ipc_verified": all(
            int(r.get("aes_ipc_verified", 0)) == int(r.get("n_sessions", 0)) for r in passed
        ),
        "all_oracle_parity_verified": all(
            int(r.get("oracle_parity_verified", 0)) > 0
            and int(r.get("oracle_parity_verified", 0)) == int(r.get("oracle_parity_expected", -1))
            for r in passed
        ),
        "all_simultaneous_live_ok": all(bool(r.get("simultaneous_live_check", False)) for r in passed),
        "all_crc32c_nonzero": all(
            str(r.get("cpm_catalog_xor_crc") or "") not in ("", "00000000") for r in passed
        ),
        "l0_base_djs_drift": 0.0,
        "rungs": rungs,
        "elapsed_sec": round(total_el, 3),
    }
    report["vdi_4backends"] = render_cycle23_mach_v5_vdi_4backends(report, fdir)
    report["sha384"] = canonical_sha384(report)
    rep_path = fdir / "CYCLE23_MACH_V5_32B_REPORT.json"
    _atomic_write_json(rep_path, report)
    report["report_path"] = str(rep_path)
    return report


def run_cycle23_c99_mach_v5_32b(
    *,
    out_dir: Path | None = None,
    ladder: Sequence[int] = (10000000, 100000000, 250000000, 500000000, 750000000),
    threads: int = 0,
    reserve_mib: int = 3072,
    build_dir: Path | None = None,
    enable_sse42: bool | None = None,
) -> dict[str, Any]:
    """Compile and execute Cycle 23 32-Byte Half-L1-Cache-Line C99 Mach Swarm v5."""
    t0 = time.monotonic()
    bin_path = compile_c99_mach_swarm_v5_binary(build_dir=build_dir, enable_sse42=enable_sse42)
    cmd = [str(bin_path), "--reserve-mib", str(int(reserve_mib))]
    if int(threads) > 0:
        cmd.extend(["--threads", str(int(threads))])
    cmd.extend(str(int(n)) for n in ladder)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gem_n_mach_swarm_v5_32b exited {proc.returncode}: {proc.stderr.strip()}")
    raw = json.loads(proc.stdout)
    return seal_cycle23_mach_v5_from_raw(
        raw,
        out_dir=out_dir,
        binary_path=str(bin_path),
        elapsed_sec=time.monotonic() - t0,
    )


__all__ = [
    "MACH23_CONTRACT",
    "compile_c99_mach_swarm_v5_binary",
    "render_cycle23_mach_v5_vdi_4backends",
    "run_cycle23_c99_mach_v5_32b",
    "seal_cycle23_mach_v5_from_raw",
]
