#!/usr/bin/env python3
"""Static unpacker for self-extracting DRI GEM .APP/.EXE load modules.

Emulates the 16-bit real-mode self-relocating/decompressing loader with
Unicorn, services the DOS INT 21h calls the loader uses, and stops at the
final patched far jump into the decompressed image. Dumps the unpacked
image plus a JSON report (entry CS:IP, sizes, sha256).

Supports both raw COM-style packed DRI modules (e.g., GEM/3 DESKTOP.APP,
GEMSETUP.EXE) and MZ-wrapped 0xfff0:0x100 packed modules (e.g., GEM.EXE,
Bitstream BITS.EXE).

No unpacked code is executed beyond the loader itself; execution stops
exactly at the far jump into the payload.
"""
import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_INTR, UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_CS, UC_X86_REG_IP, UC_X86_REG_DS, UC_X86_REG_ES,
    UC_X86_REG_SS, UC_X86_REG_SP, UC_X86_REG_AX, UC_X86_REG_BX,
    UC_X86_REG_CX, UC_X86_REG_DX, UC_X86_REG_FLAGS,
)

PSP_SEG = 0x1000
IMG_SEG = PSP_SEG + 0x10
RAM_SIZE = 0x200000  # 2 MiB


def unpack_file(src: Path, outdir: Path, entry_ip: int | None = None,
                force_mz: bool = False, max_dump: int = 0x80000,
                max_insns: int = 50_000_000) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()

    is_mz = force_mz or (len(raw) >= 0x40 and raw[:2] == b"MZ")
    mz_meta = None
    if is_mz:
        (cblp, cp, crlc, cparhdr, minalloc, maxalloc, ss, sp, csum,
         ip, cs_reg, lfarlc, ovno) = struct.unpack_from("<13H", raw, 2)
        hdr = cparhdr * 16
        filesize = cp * 512 - (512 - cblp if cblp else 0)
        data = raw[hdr:filesize]
        init_cs = (IMG_SEG + cs_reg) & 0xFFFF
        init_ip = ip if entry_ip is None else entry_ip
        init_ss = (IMG_SEG + ss) & 0xFFFF if ss or sp else 0x9000
        init_sp = sp if (ss or sp) else 0xFFFE
        mz_meta = {
            "hdr_bytes": hdr,
            "mz_img_bytes": filesize - hdr,
            "overlay_bytes": max(0, len(raw) - filesize),
            "mz_cs": cs_reg,
            "mz_ip": ip,
            "mz_ss": ss,
            "mz_sp": sp,
            "relocs": crlc,
        }
    else:
        data = raw
        init_cs = PSP_SEG
        init_ip = 0x100 if entry_ip is None else entry_ip
        init_ss = 0x9000
        init_sp = 0xFFFE

    uc = Uc(UC_ARCH_X86, UC_MODE_16)
    uc.mem_map(0, RAM_SIZE)
    uc.mem_write(PSP_SEG * 16, b"\xcd\x20" + bytes(0xFE))  # PSP, int20 at 0
    # DOS MCB/PSP top-of-memory word at PSP+2 = 0x9FFF
    uc.mem_write(PSP_SEG * 16 + 2, struct.pack("<H", 0x9FFF))
    uc.mem_write(IMG_SEG * 16, data)
    uc.reg_write(UC_X86_REG_CS, init_cs)
    uc.reg_write(UC_X86_REG_IP, init_ip)
    uc.reg_write(UC_X86_REG_DS, PSP_SEG)
    uc.reg_write(UC_X86_REG_ES, PSP_SEG)
    uc.reg_write(UC_X86_REG_SS, init_ss)
    uc.reg_write(UC_X86_REG_SP, init_sp)

    log = {"int21": [], "prints": []}
    final_jmp = {"hit": False, "addr": None}
    next_alloc_para = 0x8000

    def on_intr(uc_, intno, _ud):
        nonlocal next_alloc_para
        if intno != 0x21:
            return
        ax = uc_.reg_read(UC_X86_REG_AX)
        ah = ax >> 8
        al = ax & 0xFF
        dx = uc_.reg_read(UC_X86_REG_DX)
        ds = uc_.reg_read(UC_X86_REG_DS)
        entry = {"ah": ah, "al": al, "dx": dx, "ds": ds}
        if ah == 0x09:
            buf = bytearray()
            addr = ds * 16 + dx
            for i in range(512):
                b = uc_.mem_read(addr + i, 1)[0]
                if b == 0x24:
                    break
                buf.append(b)
            entry["text"] = buf.decode("ascii", "replace")
            log["prints"].append(entry["text"])
        elif ah == 0x30:
            # DOS 3.30
            uc_.reg_write(UC_X86_REG_AX, 0x1E03)
            uc_.reg_write(UC_X86_REG_BX, 0x0000)
            uc_.reg_write(UC_X86_REG_CX, 0x0000)
        elif ah == 0x25:
            uc_.mem_write(al * 4, struct.pack("<HH", dx, ds))
        elif ah == 0x35:
            off, seg = struct.unpack("<HH", bytes(uc_.mem_read(al * 4, 4)))
            uc_.reg_write(UC_X86_REG_BX, off)
            uc_.reg_write(UC_X86_REG_ES, seg)
        elif ah == 0x48:
            paras = uc_.reg_read(UC_X86_REG_BX)
            uc_.reg_write(UC_X86_REG_AX, next_alloc_para)
            next_alloc_para += paras + 1
            entry["alloc_para"] = uc_.reg_read(UC_X86_REG_AX)
        elif ah == 0x4A:
            entry["bx"] = uc_.reg_read(UC_X86_REG_BX)
            entry["es"] = uc_.reg_read(UC_X86_REG_ES)
        elif ah == 0x4C:
            uc_.emu_stop()
        log["int21"].append(entry)
        uc_.reg_write(UC_X86_REG_FLAGS, uc_.reg_read(UC_X86_REG_FLAGS) & ~1)

    def on_code(uc_, address, _size, _ud):
        b = bytes(uc_.mem_read(address, 6))
        if b[0] == 0xEA:
            ip, cs = struct.unpack_from("<HH", b, 1)
            final_jmp["hit"] = True
            final_jmp["addr"] = address
            final_jmp["target"] = {"cs": cs, "ip": ip}
            uc_.emu_stop()

    uc.hook_add(UC_HOOK_INTR, on_intr)
    uc.hook_add(UC_HOOK_CODE, on_code)

    start_addr = init_cs * 16 + init_ip
    t0 = time.time()
    uc.emu_start(start_addr, RAM_SIZE - 16, count=max_insns)
    elapsed = time.time() - t0

    result = {
        "input": str(src),
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "input_size": len(raw),
        "mode": "mz" if is_mz else "raw",
        "mz": mz_meta,
        "init_cs": init_cs,
        "init_ip": init_ip,
        "final_far_jmp": final_jmp,
        "emu_seconds": round(elapsed, 3),
        "log": log,
    }
    if final_jmp["hit"]:
        cs = final_jmp["target"]["cs"]
        ip = final_jmp["target"]["ip"]
        base = IMG_SEG * 16 if cs >= IMG_SEG else cs * 16
        dump_len = min(max_dump, RAM_SIZE - base)
        dump = bytes(uc.mem_read(base, dump_len))
        end = len(dump)
        while end > 0 and dump[end - 1] == 0:
            end -= 1
        dump = dump[:end]
        outbin = outdir / (src.stem + ".unpacked.bin")
        outbin.write_bytes(dump)
        result["unpacked"] = {
            "file": str(outbin),
            "size": len(dump),
            "load_base_para": base // 16,
            "entry_cs": cs,
            "entry_ip": ip,
            "entry_offset_in_dump": (cs * 16 + ip) - base,
            "final_ss": uc.reg_read(UC_X86_REG_SS),
            "final_sp": uc.reg_read(UC_X86_REG_SP),
            "final_ds": uc.reg_read(UC_X86_REG_DS),
            "sha256": hashlib.sha256(dump).hexdigest(),
        }
    (outdir / "unpack-report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Static Unicorn unpacker for DRI GEM packed binaries.")
    ap.add_argument("src", type=Path)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("entry_ip", nargs="?", default=None)
    ap.add_argument("--mz", action="store_true", help="Force MZ header parsing.")
    ap.add_argument("--max-dump", type=lambda x: int(x, 0), default=0x80000)
    args = ap.parse_args()

    entry_ip = int(args.entry_ip, 0) if args.entry_ip is not None else None
    result = unpack_file(args.src, args.outdir, entry_ip=entry_ip,
                         force_mz=args.mz, max_dump=args.max_dump)
    print(json.dumps(result, indent=2)[:2000])
    return 0 if result["final_far_jmp"]["hit"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
