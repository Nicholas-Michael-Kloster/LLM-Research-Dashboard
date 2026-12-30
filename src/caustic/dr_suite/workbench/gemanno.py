#!/usr/bin/env python3
"""gemanno: annotate gemdis listings with data-segment string labels.

Small-model GEM images keep DS fixed at DGROUP; the loader-patched crt0
constant gives us the DGROUP delta. This pass resolves every absolute
dataref and immediate that lands on a printable C string and appends it
as a comment. Segment values are treated as constant DGROUP/CS (valid
for small-model targets like DESKTOP.APP; large-model targets need the
planned full segment dataflow pass).

Usage: gemanno.py IMAGE disasm.txt datarefs.json OUT.txt [dgroup_delta]
"""
import json, re, sys
from pathlib import Path


def cstr(img, off, maxlen=64):
    if off < 0 or off >= len(img):
        return None
    end = off
    while end < len(img) and end - off < maxlen and 32 <= img[end] < 127:
        end += 1
    if end - off >= 3 and end < len(img) and img[end] == 0:
        return img[off:end].decode("ascii")
    return None


def main():
    img = Path(sys.argv[1]).read_bytes()
    delta = int(sys.argv[5], 0) if len(sys.argv) > 5 else 0
    refs = json.loads(Path(sys.argv[3]).read_text())
    labels = {}
    for r in refs:
        v = int(r["val"], 16)
        for off in (v, v + delta):
            s = cstr(img, off)
            if not s and 0 <= off < len(img) - 2:
                # initialized pointer table: word here may be a DS-relative
                # near pointer to the actual string
                w = int.from_bytes(img[off:off + 2], "little")
                s2 = cstr(img, w + delta)
                if s2:
                    s = "->" + s2
            if s:
                labels.setdefault(int(r["src"], 16), s)
                break
    out = []
    n = 0
    for ln in Path(sys.argv[2]).read_text().splitlines():
        m = re.match(r"^([0-9a-f]{6})  ", ln)
        if m and int(m.group(1), 16) in labels:
            ln += f'    ; "{labels[int(m.group(1), 16)]}"'
            n += 1
        out.append(ln)
    Path(sys.argv[4]).write_text("\n".join(out) + "\n")
    print(json.dumps({"annotated": n}))


if __name__ == "__main__":
    main()
