#!/usr/bin/env python3
"""Static decoder for Bitstream Fontware 0x7e63 12-bit LZW compressed executables.

Format specification (recovered statically from FWINST.ZIP / FONTW_1..2.ZIP):
  Offset 0..1 : u16 signature = 0x637e (bytes 7e 63, ASCII '~c')
  Offset 2..5 : u32 uncompressed_length (little-endian)
  Offset 6..  : 12-bit little-endian packed LZW code stream
                Every 3 bytes hold two 12-bit codes:
                  code0 = b0 | ((b1 & 0x0F) << 8)
                  code1 = (b1 >> 4) | (b2 << 4)
                Dictionary initializes 0..255 = single bytes,
                clear_code = 256, first new code = 257, max = 4095.

Optionally chains Stage 2 unpacking via unpack_gemapp.py when the decompressed
payload is itself a MEMORY$-packed real-mode executable (raw 9c55568ccd83c510
or MZ with CS:IP=0xfff0:0x100 and relocs=0).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unpack_gemapp

SIGNATURE = b"\x7e\x63"
CLEAR_CODE = 256
FIRST_CODE = 257
MAX_CODES = 4096
MEMORY_STUB = b"\x9c\x55\x56\x8c\xcd\x83\xc5\x10"


def decompress_7e63(data: bytes) -> tuple[bytes, dict]:
    if len(data) < 6 or data[:2] != SIGNATURE:
        raise ValueError("not a Bitstream 0x7e63 stream")
    expected_len = struct.unpack_from("<I", data, 2)[0]
    stream = data[6:]

    codes: list[int] = []
    i = 0
    n = len(stream)
    while i + 1 < n:
        b0 = stream[i]
        b1 = stream[i + 1]
        codes.append(b0 | ((b1 & 0x0F) << 8))
        if i + 2 < n:
            b2 = stream[i + 2]
            codes.append((b1 >> 4) | (b2 << 4))
            i += 3
        else:
            break

    table: dict[int, bytes] = {k: bytes([k]) for k in range(256)}
    next_code = FIRST_CODE
    out = bytearray()
    prev: bytes | None = None
    clear_hits = 0
    used_codes = 0

    for idx, code in enumerate(codes):
        used_codes = idx + 1
        if code == CLEAR_CODE:
            table = {k: bytes([k]) for k in range(256)}
            next_code = FIRST_CODE
            prev = None
            clear_hits += 1
            continue
        if code in table:
            entry = table[code]
        elif code == next_code and prev is not None:
            entry = prev + prev[:1]
        else:
            raise ValueError(
                f"invalid LZW code {code:#x} at code index {idx} "
                f"(next_code={next_code:#x}, out_len={len(out)}/{expected_len})"
            )
        out.extend(entry)
        if prev is not None and next_code < MAX_CODES:
            table[next_code] = prev + entry[:1]
            next_code += 1
        prev = entry
        if len(out) >= expected_len:
            break

    if len(out) != expected_len:
        raise ValueError(f"length mismatch: decoded {len(out)} != header {expected_len}")

    meta = {
        "compressed_size": len(data),
        "declared_uncompressed_size": expected_len,
        "decoded_size": len(out),
        "codes_total": len(codes),
        "codes_used": used_codes,
        "clear_resets": clear_hits,
    }
    return bytes(out), meta


def is_stage2_packed(payload: bytes) -> tuple[bool, str]:
    if len(payload) >= 16 and payload[:8] == MEMORY_STUB:
        return True, "raw_memory_stub"
    if len(payload) >= 0x40 and payload[:2] == b"MZ":
        cblp, cp, crlc, cparhdr, _, _, _, _, _, ip, cs_reg, _, _ = struct.unpack_from("<13H", payload, 2)
        hdr = cparhdr * 16
        if crlc == 0 and cs_reg == 0xFFF0 and ip == 0x0100 and payload[hdr:hdr + 8] == MEMORY_STUB:
            return True, "mz_fff0_memory_stub"
    return False, "unpacked_mz" if payload[:2] == b"MZ" else "other"


def unpack_fontware_file(src: Path, outdir: Path, chain_stage2: bool = True) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    stage1_bytes, lzw_meta = decompress_7e63(raw)
    stage1_path = outdir / src.name
    stage1_path.write_bytes(stage1_bytes)

    s2_needed, s2_kind = is_stage2_packed(stage1_bytes)
    report: dict = {
        "input": str(src),
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "lzw12": lzw_meta,
        "stage1_file": str(stage1_path),
        "stage1_sha256": hashlib.sha256(stage1_bytes).hexdigest(),
        "stage1_header_hex": stage1_bytes[:16].hex(),
        "stage2_kind": s2_kind,
        "stage2": None,
    }

    if chain_stage2 and s2_needed:
        s2_dir = outdir / f"{src.stem}_stage2"
        s2_res = unpack_gemapp.unpack_file(stage1_path, s2_dir)
        report["stage2"] = {
            "hit": s2_res["final_far_jmp"]["hit"],
            "unpacked": s2_res.get("unpacked"),
        }

    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="Unpack Bitstream Fontware 0x7e63 executables.")
    ap.add_argument("inputs", nargs="+", type=Path, help="Input .exe file(s) or directory.")
    ap.add_argument("--out", required=True, type=Path, help="Output directory.")
    ap.add_argument("--no-stage2", action="store_true", help="Skip Stage 2 MEMORY$ unpacking.")
    args = ap.parse_args()

    targets: list[Path] = []
    for p in args.inputs:
        if p.is_dir():
            for f in sorted(p.glob("*.exe")) + sorted(p.glob("*.EXE")):
                if f.read_bytes()[:2] == SIGNATURE:
                    targets.append(f)
        else:
            targets.append(p)

    results = []
    for t in targets:
        res = unpack_fontware_file(t, args.out, chain_stage2=not args.no_stage2)
        results.append(res)
        s2 = res["stage2"]
        s2_str = f" -> stage2={s2['unpacked']['size']}B" if (s2 and s2.get("unpacked")) else ""
        print(f"  {t.name:14s} {res['lzw12']['compressed_size']:6d}B -> "
              f"{res['lzw12']['decoded_size']:6d}B ({res['stage2_kind']}){s2_str}")

    manifest_path = args.out / "fontware-unpack-manifest.json"
    manifest_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Unpacked {len(results)} Bitstream 0x7e63 files -> {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
