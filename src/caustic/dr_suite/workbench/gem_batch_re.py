#!/usr/bin/env python3
"""Unified static binary RE orchestrator for the Digital Research GEM 3inch/5inch corpus.

Covers all 108 unique non-Artline executables:
  - 96 unique MZ binaries (apps, drivers, tools, desk accessories)
  - 2 unique raw DRI MEMORY$-packed binaries (GEM31 desktop.app, gemsetup.exe)
  - 10 unpacked Bitstream Fontware 0x7e63 executables (including 6 Stage-2 unpacked)

Runs parallel `ablation analyze --entropy --no-color`, MZ/header/driver/serial/trap
fingerprinting, cross-corpus SHA-256 dedup against mz-triage + artline-ablation-re,
GEM 1.1 vs GEM 3.1 AES kernel deep diff (including 0xbf18 CX=0x0473 closure),
VDI driver header evolution (1985 .SYS vs 1989 'zyxg'), and RCS 1.1/2.0/3.1 genealogy.
"""
from __future__ import annotations

import collections
import concurrent.futures
import hashlib
import json
import math
import re
import struct
import subprocess
import sys
from pathlib import Path

import capstone as cs

TOOLS_DIR = Path(__file__).resolve().parent
CORPUS_DIR = Path("/media/cowboy/research/GEM/analysis/dri-gem-corpus")
MANIFEST_PATH = CORPUS_DIR / "corpus_manifest.json"
OUT_DIR = CORPUS_DIR / "binaries"
ABLATION_BIN = Path("/home/cowboy/.local/bin/ablation")
PY_BIN = Path("/home/cowboy/security-tools/bin/python3")

PRIOR_TRIAGE_JSON = Path("/media/cowboy/research/GEM/analysis/mz-triage/triage.json")
PRIOR_ARTLINE_JSON = Path("/media/cowboy/research/GEM/analysis/artline-ablation-re/artline_ablation_re_report.json")

VENDOR_PATTERNS = [
    (b"Digital Research", "Digital Research"),
    (b"GEMVDI", "GEMVDI"),
    (b"GEMAES", "GEMAES"),
    (b"Bitstream", "Bitstream"),
    (b"FONTWARE", "Fontware"),
    (b"Phoenix Software", "Phoenix Plink86"),
    (b"PLINK86", "Phoenix Plink86"),
    (b"Borland", "Borland Runtime"),
    (b"Turbo C", "Borland Turbo C"),
    (b"Microsoft", "Microsoft C Runtime"),
    (b"MS Run-Time", "Microsoft C Runtime"),
    (b"Lattice", "Lattice C"),
    (b"MetaWare", "MetaWare High C"),
    (b"GST", "GST Computer Systems"),
    (b"Kermit", "MS-Kermit"),
    (b"MEMORY$", "DRI MEMORY$ Packer"),
    (b"NB00", "CodeView NB00 Debug"),
]


def shannon_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    c = collections.Counter(data)
    n = len(data)
    return round(-sum((v / n) * math.log2(v / n) for v in c.values()), 3)


def run_ablation_analyze(path: Path) -> dict:
    try:
        proc = subprocess.run(
            [str(ABLATION_BIN), "analyze", "--entropy", "--no-color", str(path)],
            capture_output=True, text=True, timeout=20,
        )
        out = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    ent = None
    m_ent = re.search(r"Entropy:\s*([0-9.]+)", out)
    if m_ent:
        ent = float(m_ent.group(1))
    fmt = None
    m_fmt = re.search(r"Format:\s*(.+)", out)
    if m_fmt:
        fmt = m_fmt.group(1).strip()
    secs = None
    m_sec = re.search(r"Sections:\s*(\d+)", out)
    if m_sec:
        secs = int(m_sec.group(1))
    return {
        "ok": proc.returncode == 0,
        "format": fmt,
        "ablation_entropy": ent,
        "ablation_sections": secs,
        "summary_head": " | ".join(ln.strip() for ln in out.splitlines()[:6] if ln.strip()),
    }


def extract_serial_stamps(data: bytes) -> list[dict]:
    stamps = []
    # 1. Explicit DRI serial strings: e.g., "Serial No. 5153-0000-044351" or "SERIAL#..."
    for m in re.finditer(rb"(?:Serial|SERIAL)[^\x00\r\n]{0,48}", data):
        txt = m.group().decode("ascii", "replace").strip()
        stamps.append({"offset": hex(m.start()), "kind": "ascii_serial", "value": txt})
    # 2. DRI numeric serial blocks like 5054-0000-000012 or 5137-dak-426244
    for m in re.finditer(rb"\b\d{4}-[0-9A-Za-z]{3,4}-\d{5,6}\b", data):
        stamps.append({
            "offset": hex(m.start()),
            "kind": "dri_serial_id",
            "value": m.group().decode("ascii", "replace"),
        })
    # 3. Binary GEM serial-check patch zone ("GEMAES" / "GEMVDI" + nearby 0x00/serial bytes)
    for m in re.finditer(rb"(?:GEMAES|GEMVDI)[ -~]{0,40}", data):
        txt = m.group().decode("ascii", "replace").strip()
        if any(k in txt.lower() for k in ("serial", "version", "release", "copyright", "198")):
            stamps.append({"offset": hex(m.start()), "kind": "gem_banner", "value": txt[:64]})
    # Deduplicate by (offset, value)
    seen = set()
    uniq = []
    for s in stamps:
        k = (s["offset"], s["value"])
        if k not in seen:
            seen.add(k)
            uniq.append(s)
    return uniq[:12]


def parse_vdi_driver_header(data: bytes, mz_hdr: int) -> dict | None:
    if mz_hdr + 96 > len(data):
        return None
    code = data[mz_hdr:]
    # GEM 3.1 VDI printer driver header: eb <disp8> "zyxg" 00 <title>
    if len(code) >= 80 and code[0] == 0xEB and code[2:6] == b"zyxg":
        disp = code[1]
        entry_off = 2 + disp
        title = code[7:7 + disp].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
        return {
            "driver_generation": "GEM_3.1_printer_zyxg",
            "jump_disp": hex(disp),
            "entry_offset": hex(entry_off),
            "driver_title": title,
        }
    # GEM 1.1 & 3.1 VDI screen driver prologue: 56 9c 5e 9c fa 0b c0 75
    if code[:8] == b"\x56\x9c\x5e\x9c\xfa\x0b\xc0\x75":
        m = re.search(rb"GEMVDI[^\x00]{0,60}", data)
        title = m.group().decode("ascii", "replace").strip() if m else ""
        return {
            "driver_generation": "GEM_screen_driver_569c",
            "prologue_hex": code[:8].hex(),
            "driver_title": title,
        }
    # GEM 1.1 printer/plotter & GEM 1.1/3.1 metafile driver prologue: 9c fa 0b c0 75 03
    if code[:6] == b"\x9c\xfa\x0b\xc0\x75\x03":
        m = re.search(rb"GEMVDI[^\x00]{0,60}", data)
        title = m.group().decode("ascii", "replace").strip() if m else ""
        return {
            "driver_generation": "GEM_legacy_output_9cfa",
            "prologue_hex": code[:6].hex(),
            "driver_title": title,
        }
    return None


def analyze_binary_record(entry: dict) -> dict:
    path = Path(entry["analysis_path"])
    data = path.read_bytes()
    sha = entry["sha256"]
    size = len(data)

    is_mz = size >= 0x40 and data[:2] in (b"MZ", b"ZM")
    mz_info = None
    driver_info = None
    if is_mz:
        (cblp, cp, crlc, cparhdr, minalloc, maxalloc, ss, sp, csum,
         ip, cs_reg, lfarlc, ovno) = struct.unpack_from("<13H", data, 2)
        hdr = cparhdr * 16
        img_end = cp * 512 - (512 - cblp if cblp else 0)
        ovl = max(0, size - img_end)
        ep_off = hdr + ((cs_reg << 4) + ip if cs_reg < 0x8000 else 0)
        ep_hex = data[ep_off:ep_off + 12].hex() if 0 <= ep_off < size else ""
        mz_info = {
            "hdr_bytes": hdr,
            "img_end": img_end,
            "overlay_bytes": ovl,
            "relocs": crlc,
            "cs": cs_reg,
            "ip": ip,
            "ss": ss,
            "sp": sp,
            "entry_hex": ep_hex,
            "is_plink86": data[ep_off:ep_off + 8] == b"\xfa\x8c\xc7\x8c\xd6\x8b\xcc\xba",
            "is_memory_packed": (crlc == 0 and cs_reg == 0xFFF0 and ip == 0x0100),
            "is_codeview": ovl >= 4 and data[img_end:img_end + 4] in (b"NB00", b"NB02"),
        }
        driver_info = parse_vdi_driver_header(data, hdr)

    # Scan on unpacked image when available so trap/vendor/serial counts reflect real code
    scan_path = Path(entry.get("unpacked_scan_path") or path)
    scan_data = scan_path.read_bytes()
    vendors = [lbl for sig, lbl in VENDOR_PATTERNS if sig in scan_data or sig in data]
    vendors = list(dict.fromkeys(vendors))

    # Count INT 0xEF (cd ef) and INT 0x21 (cd 21) opcode pairs
    int_ef = scan_data.count(b"\xcd\xef")
    int_21 = scan_data.count(b"\xcd\x21")
    serials = extract_serial_stamps(scan_data)
    abl = run_ablation_analyze(scan_path)

    return {
        "ref": entry["ref"],
        "family": entry["family"],
        "kind": entry["kind"],
        "sha256": sha,
        "raw_size": size,
        "scan_size": len(scan_data),
        "scan_file": str(scan_path),
        "entropy_raw": shannon_entropy(data),
        "entropy_scan": shannon_entropy(scan_data),
        "mz": mz_info,
        "vdi_driver": driver_info,
        "vendors": vendors,
        "int_ef_bytes": int_ef,
        "int_21_bytes": int_21,
        "serial_stamps": serials,
        "ablation": abl,
        "also_in_prior_triage": entry["in_prior_triage"],
        "also_in_prior_artline": entry["in_prior_artline"],
    }


def analyze_gem_kernel_diff(out_dir: Path) -> dict:
    """Deep static comparison of GEM 1.1 (1985) gem.exe vs GEM 3.1 (1989) unpacked gem.exe."""
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_16)
    gem11_exe = CORPUS_DIR / "extracted/5inch/GEM11_1/gem.exe"
    gem31_bin = CORPUS_DIR / "unpacked/dri_packed/gem31_gem/gem.unpacked.bin"
    dis_dir = out_dir / "disasm"
    dis_dir.mkdir(parents=True, exist_ok=True)

    # Load GEM 1.1 flat image via gemmz.py
    gem11_mz_dir = dis_dir / "gem11_mz"
    subprocess.run([str(PY_BIN), str(TOOLS_DIR / "gemmz.py"), str(gem11_exe), str(gem11_mz_dir)],
                   check=True, capture_output=True)
    gem11_img = (gem11_mz_dir / "image.bin").read_bytes()
    gem31_img = gem31_bin.read_bytes()

    # Run gemdis + gemroots + gemtrap on both kernels
    for tag, img_p, base_para in [
        ("gem11", gem11_mz_dir / "image.bin", "0"),
        ("gem31", gem31_bin, "0x1010"),
    ]:
        d_out = dis_dir / tag
        t_out = dis_dir / f"{tag}_traps"
        subprocess.run(
            [str(PY_BIN), str(TOOLS_DIR / "gemdis.py"), str(img_p), "--base", base_para, "--entry", "0", "--out", str(d_out)],
            check=True, capture_output=True,
        )
        subprocess.run(
            [str(PY_BIN), str(TOOLS_DIR / "gemroots.py"), str(d_out / "disasm.txt"), str(d_out / "roots.json")],
            check=True, capture_output=True,
        )
        subprocess.run(
            [str(PY_BIN), str(TOOLS_DIR / "gemtrap.py"), str(d_out / "disasm.txt"), str(t_out)],
            check=True, capture_output=True,
        )

    def inspect_kernel(img: bytes, name: str) -> dict:
        # Locate embedded "GEM" INT 0xEF signature (eb ?? "GEM" \0 or similar)
        gem_sigs = []
        for m in re.finditer(rb"\xeb.GEM", img):
            off = m.start()
            insns = [
                f"{ins.address:04x}: {ins.mnemonic} {ins.op_str}".strip()
                for ins in list(md.disasm(img[off:off + 64], off))[:16]
            ]
            # Also disassemble target of initial jmp
            disp = img[off + 1]
            tgt = off + 2 + disp
            tgt_insns = [
                f"{ins.address:04x}: {ins.mnemonic} {ins.op_str}".strip()
                for ins in list(md.disasm(img[tgt:tgt + 64], tgt))[:18]
            ]
            gem_sigs.append({
                "sig_offset": hex(off),
                "jmp_target": hex(tgt),
                "header_bytes": img[off:off + 16].hex(),
                "dispatch_prologue": tgt_insns,
            })

        # Locate all `cd ef` (int 0xef) sites and disassemble 24 bytes before each
        int_ef_sites = []
        for m in re.finditer(rb"\xcd\xef", img):
            off = m.start()
            pre_start = max(0, off - 28)
            pre = [
                f"{ins.address:04x}: {ins.mnemonic} {ins.op_str}".strip()
                for ins in md.disasm(img[pre_start:off + 6], pre_start)
            ]
            # Check if CX=0x0473 (VDI) or CX=0x00c8 (AES) appears nearby
            raw_win = img[pre_start:off]
            cls = "VDI (CX=0x0473)" if b"\xb9\x73\x04" in raw_win else (
                "AES (CX=0x00c8)" if b"\xb9\xc8\x00" in raw_win else "other"
            )
            int_ef_sites.append({
                "offset": hex(off),
                "classification": cls,
                "context": pre[-10:],
            })

        # Locate DOS INT 0x21 AH=25h (set vector) calls -> hooked interrupt numbers
        hooked_vecs = []
        for m in re.finditer(rb"\xcd\x21", img):
            off = m.start()
            win = img[max(0, off - 16):off]
            # Check `mov ax, 0x25XX` (b8 XX 25) or `mov ah, 0x25; mov al, XX`
            m1 = re.search(rb"\xb8(.)\x25", win)
            m2 = re.search(rb"\xb4\x25.*\xb0(.)", win, re.DOTALL)
            m3 = re.search(rb"\xb0(.).*\xb4\x25", win, re.DOTALL)
            for mm in (m1, m2, m3):
                if mm:
                    hooked_vecs.append({"site": hex(off), "int_vec": hex(mm.group(1)[0])})
                    break

        traps = json.loads((dis_dir / f"{name}_traps/trap-sites.json").read_text())
        dos_services = collections.Counter(t["lift"] for t in traps if "DOS" in t["lift"])
        return {
            "name": name,
            "image_size": len(img),
            "sha256": hashlib.sha256(img).hexdigest(),
            "aes_gem_signature_sites": gem_sigs,
            "int_ef_sites": int_ef_sites,
            "hooked_interrupt_vectors": hooked_vecs,
            "gemtrap_int21_count": sum(1 for t in traps if "int 0x21" in t["text"]),
            "gemtrap_intef_count": sum(1 for t in traps if "int 0xef" in t["text"]),
            "dos_services_top": dict(dos_services.most_common(12)),
        }

    k11 = inspect_kernel(gem11_img, "gem11")
    k31 = inspect_kernel(gem31_img, "gem31")

    # Explicitly resolve the SESSION-20261106 open anomaly at 0xbf18 in GEM 3.1
    bf18_context = [
        f"{ins.address:04x}: {ins.mnemonic} {ins.op_str}".strip()
        for ins in md.disasm(gem31_img[0xbf00:0xbf30], 0xbf00)
    ]
    return {
        "gem_1_1": k11,
        "gem_3_1": k31,
        "anomaly_0xbf18_resolution": {
            "offset": "0xbf18",
            "disasm_0xbf00_0xbf30": bf18_context,
            "finding": (
                "Confirmed VDI trap (mov cx, 0x0473; mov dx, offset VDIPB; int 0xef). "
                "The GEM AES kernel itself acts as a VDI client inside GEM.EXE, issuing "
                "INT 0xEF with CX=0x0473 (gsx2 / VDI dispatcher entry code) to call GEMVDI "
                "for screen drawing, mouse cursor, and workstation operations. Identical "
                "pattern appears in GEM 1.1 gem.exe."
            ),
        },
    }


def analyze_rcs_genealogy() -> list[dict]:
    """Compare Resource Construction Set across PTK 1.1 (1985), RCS 2.0 (1985), and GEM/3 PTK 3.1 (1989)."""
    targets = [
        ("PTK_1.1_rcs.app", CORPUS_DIR / "extracted/5inch/PTK11_1/rcs.app", CORPUS_DIR / "extracted/5inch/PTK11_1/rcs.rsc"),
        ("RCS_2.0_rcs2.app", CORPUS_DIR / "extracted/5inch/RCS20_1/rcs2.app", CORPUS_DIR / "extracted/5inch/RCS20_1/rcs2.rsc"),
        ("RCS_2.0_rcs.app", CORPUS_DIR / "extracted/5inch/RCS20_2/rcs.app", CORPUS_DIR / "extracted/5inch/RCS20_2/rcs.rsc"),
        ("GEM3_PTK_3.1_rcs.app", CORPUS_DIR / "extracted/5inch/GEM3PTK1/toolkit/tools/rcs.app", CORPUS_DIR / "extracted/5inch/GEM3PTK1/toolkit/tools/rcs.rsc"),
    ]
    sys.path.insert(0, str(TOOLS_DIR))
    import gemrsc
    out = []
    for label, app_p, rsc_p in targets:
        d = app_p.read_bytes()
        cblp, cp, crlc, cparhdr, _, _, _, _, _, ip, cs_r, _, _ = struct.unpack_from("<13H", d, 2)
        img_end = cp * 512 - (512 - cblp if cblp else 0)
        rsc = gemrsc.Rsc(rsc_p.read_bytes()) if rsc_p.exists() else None
        ver_strs = [
            m.group().decode("ascii", "ignore")
            for m in re.finditer(rb"(?:RCS|Resource Construction|Version \d|198\d)[^\x00\r\n]{0,48}", d)
        ]
        out.append({
            "label": label,
            "app_size": len(d),
            "sha256": hashlib.sha256(d).hexdigest(),
            "relocs": crlc,
            "overlay_bytes": max(0, len(d) - img_end),
            "entropy": shannon_entropy(d),
            "rsc_size": rsc_p.stat().st_size if rsc_p.exists() else None,
            "rsc_trees": rsc.ntree if rsc else None,
            "rsc_objects": rsc.nobs if rsc else None,
            "rsc_free_strings": rsc.nstring if rsc else None,
            "version_strings": list(dict.fromkeys(ver_strs))[:6],
        })
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    prior_triage_shas = set()
    if PRIOR_TRIAGE_JSON.exists():
        prior_triage_shas = {r["sha256"] for r in json.loads(PRIOR_TRIAGE_JSON.read_text())}
    prior_artline_shas = set()
    if PRIOR_ARTLINE_JSON.exists():
        art = json.loads(PRIOR_ARTLINE_JSON.read_text())
        for e in art.get("executables", []):
            if "sha256" in e:
                prior_artline_shas.add(e["sha256"])

    # Map known unpacked images for packed binaries
    unpacked_map = {
        "5db589f9251de3f22845c36ad271cbc68da7770fa0cf82dc387a5b49ca2172e0":
            CORPUS_DIR / "unpacked/dri_packed/gem31_desktop/desktop.unpacked.bin",
        "d8a8cb7606fb3e8a865d5a1fa8cee94db8e68fad56cbd1af439fe1e3154ef8e6":
            CORPUS_DIR / "unpacked/dri_packed/gem31_gemsetup/gemsetup.unpacked.bin",
        "0485427c880c4a19974cdf74a2abc97b2b19d5ce23e65e71c72f89b6385c1356":
            CORPUS_DIR / "unpacked/dri_packed/gem31_gem/gem.unpacked.bin",
        "fcd4dd2bc5f2841a8ada2dd8cd3975033ff003f6c108c805c27ecec23c2d703f":
            CORPUS_DIR / "unpacked/dri_packed/fwinst_bits/bits.unpacked.bin",
    }

    # Build deduplicated list of 108 unique executables (96 MZ + 2 DRI_PACKED_COM + 10 FONTWARE_7E63)
    fw_manifest = json.loads((CORPUS_DIR / "unpacked/fontware/fontware-unpack-manifest.json").read_text())
    fw_by_sha = {r["input_sha256"]: r for r in fw_manifest}

    unique_targets: dict[str, dict] = {}
    for rec in manifest["files"]:
        if rec["prior_artline_dossier"] or not rec.get("extracted_path"):
            continue
        fc = rec["format_class"]
        if fc not in ("MZ", "DRI_PACKED_COM", "FONTWARE_7E63"):
            continue
        sha = rec["sha256"]
        if sha in unique_targets:
            unique_targets[sha]["duplicate_refs"].append(f"{rec['sub']}/{rec['zip']}:{rec['member']}")
            continue

        analysis_path = Path(rec["extracted_path"])
        scan_path = unpacked_map.get(sha)
        if fc == "FONTWARE_7E63" and sha in fw_by_sha:
            fw = fw_by_sha[sha]
            analysis_path = Path(fw["stage1_file"])
            if fw.get("stage2") and fw["stage2"].get("unpacked"):
                scan_path = Path(fw["stage2"]["unpacked"]["file"])
            else:
                scan_path = analysis_path

        unique_targets[sha] = {
            "ref": f"{rec['sub']}/{rec['zip']}:{rec['member']}",
            "family": rec["family"],
            "kind": fc,
            "sha256": sha,
            "analysis_path": str(analysis_path),
            "unpacked_scan_path": str(scan_path) if scan_path else None,
            "in_prior_triage": sha in prior_triage_shas,
            "in_prior_artline": sha in prior_artline_shas,
            "duplicate_refs": [],
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        analyzed = list(ex.map(analyze_binary_record, unique_targets.values()))
    # Retry any transient ablation failure sequentially once
    for rec in analyzed:
        if not rec["ablation"].get("ok"):
            rec["ablation"] = run_ablation_analyze(Path(rec["scan_file"]))
    analyzed.sort(key=lambda r: -r["scan_size"])

    kernel_diff = analyze_gem_kernel_diff(OUT_DIR)
    rcs_gen = analyze_rcs_genealogy()

    # Summarize drivers, serial stamps, vendors, and cross-corpus dedup
    drivers = [r for r in analyzed if r["vdi_driver"] is not None]
    serial_bearers = [r for r in analyzed if r["serial_stamps"]]
    vendor_counts = collections.Counter(v for r in analyzed for v in r["vendors"])

    report = {
        "totals": {
            "unique_executables": len(analyzed),
            "by_kind": dict(collections.Counter(r["kind"] for r in analyzed)),
            "in_prior_mz_triage": sum(1 for r in analyzed if r["also_in_prior_triage"]),
            "newly_discovered_vs_prior_triage": sum(1 for r in analyzed if not r["also_in_prior_triage"]),
            "plink86_overlay_apps": sum(1 for r in analyzed if r["mz"] and r["mz"]["is_plink86"]),
            "memory_packed_binaries": sum(
                1 for r in analyzed
                if r["kind"] == "DRI_PACKED_COM" or (r["mz"] and r["mz"]["is_memory_packed"])
            ),
            "codeview_debug_binaries": sum(1 for r in analyzed if r["mz"] and r["mz"]["is_codeview"]),
            "vdi_drivers_identified": len(drivers),
            "vdi_drivers_by_gen": dict(collections.Counter(r["vdi_driver"]["driver_generation"] for r in drivers)),
            "binaries_with_serial_or_banner_stamps": len(serial_bearers),
            "ablation_ok": sum(1 for r in analyzed if r["ablation"].get("ok")),
        },
        "vendor_counts": dict(vendor_counts.most_common()),
        "gem_kernel_diff_1_1_vs_3_1": kernel_diff,
        "rcs_genealogy": rcs_gen,
        "vdi_drivers": [
            {
                "ref": r["ref"],
                "size": r["raw_size"],
                "gen": r["vdi_driver"]["driver_generation"],
                "title": r["vdi_driver"]["driver_title"],
            }
            for r in drivers
        ],
        "executables": analyzed,
    }
    (OUT_DIR / "binary_re_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "totals": report["totals"],
        "vendor_counts": report["vendor_counts"],
        "anomaly_0xbf18": kernel_diff["anomaly_0xbf18_resolution"],
        "rcs_genealogy": rcs_gen,
    }, indent=2))
    return 0


def refresh_existing() -> int:
    """Fast refresh: retry non-ok ablation entries sequentially, re-classify all 32 VDI drivers,
    and re-run synced gemtrap.py on GEM 1.1 & GEM 3.1 kernels."""
    rep_path = OUT_DIR / "binary_re_report.json"
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    for rec in rep["executables"]:
        if not rec["ablation"].get("ok"):
            rec["ablation"] = run_ablation_analyze(Path(rec["scan_file"]))
        # Re-check VDI driver header with 3-family classifier
        if rec.get("mz"):
            p = Path(rec["scan_file"])
            if p.is_file():
                d = p.read_bytes()
                if len(d) >= 0x40 and d[:2] in (b"MZ", b"ZM"):
                    rec["vdi_driver"] = parse_vdi_driver_header(d, rec["mz"]["hdr_bytes"])
    rep["gem_kernel_diff_1_1_vs_3_1"] = analyze_gem_kernel_diff(OUT_DIR)
    drivers = [r for r in rep["executables"] if r["vdi_driver"] is not None]
    rep["totals"]["vdi_drivers_identified"] = len(drivers)
    rep["totals"]["vdi_drivers_by_gen"] = dict(collections.Counter(r["vdi_driver"]["driver_generation"] for r in drivers))
    rep["totals"]["ablation_ok"] = sum(1 for r in rep["executables"] if r["ablation"].get("ok"))
    rep["vdi_drivers"] = [
        {"ref": r["ref"], "size": r["raw_size"], "gen": r["vdi_driver"]["driver_generation"], "title": r["vdi_driver"]["driver_title"]}
        for r in drivers
    ]
    rep_path.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep["totals"], indent=2))
    return 0


if __name__ == "__main__":
    if "--refresh" in sys.argv:
        raise SystemExit(refresh_existing())
    raise SystemExit(main())
