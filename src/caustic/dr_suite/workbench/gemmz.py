#!/usr/bin/env python3
"""gemmz: DOS MZ executable loader for the GEM workbench.

Parses the MZ header, applies the relocation table with load paragraph 0
(so stored segment values equal image paragraphs), and emits a flat
loaded image plus a JSON map (entry CS:IP, SS:SP, minalloc, reloc count).

Usage: gemmz.py FILE.EXE OUTDIR
Then:  gemdis.py OUTDIR/image.bin --base 0 --entry IP --entry-seg CS
"""
import hashlib, json, struct, sys
from pathlib import Path


def main():
    src = Path(sys.argv[1])
    outdir = Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    d = src.read_bytes()
    if d[:2] != b"MZ":
        raise SystemExit("not MZ")
    (cblp, cp, crlc, cparhdr, minalloc, maxalloc, ss, sp, csum,
     ip, cs, lfarlc, ovno) = struct.unpack_from("<13H", d, 2)
    hdr = cparhdr * 16
    filesize = cp * 512 - (512 - cblp if cblp else 0)
    img = bytearray(d[hdr:filesize])
    img += bytes(minalloc * 16)  # zero-initialized tail (bss/stack area)

    relocs = []
    for i in range(crlc):
        off, seg = struct.unpack_from("<HH", d, lfarlc + i * 4)
        pos = seg * 16 + off
        if pos + 2 <= len(img):
            old = struct.unpack_from("<H", img, pos)[0]
            # load paragraph 0: runtime = stored + 0 (identity)
            relocs.append({"at": pos, "stored_para": old})

    meta = {
        "input": str(src),
        "input_sha256": hashlib.sha256(d).hexdigest(),
        "image_size": len(img),
        "entry_cs": cs, "entry_ip": ip, "entry_ss": ss, "entry_sp": sp,
        "minalloc_para": minalloc, "maxalloc_para": maxalloc,
        "reloc_count": crlc, "overlay": ovno,
        "image_sha256": hashlib.sha256(bytes(img)).hexdigest(),
    }
    (outdir / "image.bin").write_bytes(bytes(img))
    (outdir / "mz-map.json").write_text(json.dumps(
        {**meta, "relocations": relocs}, indent=1))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
