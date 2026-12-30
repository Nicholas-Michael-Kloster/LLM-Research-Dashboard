#!/usr/bin/env python3
"""gemrsc: GEM resource file (.RSC) parser.

Parses the RSCHDR (little-endian on PC GEM), OBJECT trees, TEDINFOs,
free strings, and ICONBLK/BITBLK offsets. Emits JSON plus a readable
tree dump. Struct layouts per the public GEM RSC specification:
  RSCHDR  36 bytes (18 words, last is rssize low word; v1 files)
  OBJECT  24 bytes: next/head/tail, type, flags, state, spec(4), x/y/w/h
  TEDINFO 28 bytes: ptext/tmplt/valid (u32 file offsets), font, fontid,
          just, color, fontsize, thickness, txtlen, tmplen
"""
import json, struct, sys
from pathlib import Path

GTYPES = {20: "G_BOX", 21: "G_TEXT", 22: "G_BOXTEXT", 23: "G_IMAGE",
          24: "G_USERDEF", 25: "G_IBOX", 26: "G_BUTTON", 27: "G_BOXCHAR",
          28: "G_STRING", 29: "G_FTEXT", 30: "G_FBOXTEXT", 31: "G_ICON",
          32: "G_TITLE"}
FLAGS = {0x01: "SELECTABLE", 0x02: "DEFAULT", 0x04: "EXIT",
         0x08: "EDITABLE", 0x10: "RBUTTON", 0x20: "LASTOB",
         0x40: "TOUCHEXIT", 0x80: "HIDETREE", 0x100: "INDIRECT"}
STATES = {0x01: "SELECTED", 0x02: "CROSSED", 0x04: "CHECKED",
          0x08: "DISABLED", 0x10: "OUTLINED", 0x20: "SHADOWED"}


class Rsc:
    def __init__(self, data: bytes):
        self.d = data
        w = struct.unpack_from("<18H", data, 0)
        (self.vrsn, self.off_object, self.off_tedinfo, self.off_iconblk,
         self.off_bitblk, self.off_frstr, self.off_string, self.off_imdata,
         self.off_frimg, self.off_trindex, self.nobs, self.ntree,
         self.nted, self.nib, self.nbb, self.nstring, self.nimages,
         rss_lo) = w
        self.rssize = rss_lo
        self._validate()

    def _validate(self):
        assert self.off_trindex + 4 * self.ntree <= len(self.d), "trindex"
        assert self.off_object + 24 * self.nobs <= len(self.d), "objects"
        assert self.off_tedinfo + 28 * self.nted <= len(self.d), "tedinfo"

    def cstr(self, off):
        if off >= len(self.d):
            return f"<bad off {off:#x}>"
        end = self.d.find(b"\0", off)
        return self.d[off:end if end >= 0 else len(self.d)].decode(
            "ascii", "replace")

    def object(self, i):
        o = self.off_object + 24 * i
        (nxt, head, tail, typ, flags, state) = struct.unpack_from("<6H",
                                                                 self.d, o)
        spec = struct.unpack_from("<I", self.d, o + 12)[0]
        x, y, w, h = struct.unpack_from("<4h", self.d, o + 16)
        t = typ & 0xFF
        obj = {"i": i, "type": GTYPES.get(t, f"type{t}"),
               "ext_type": typ >> 8, "next": nxt, "head": head,
               "tail": tail, "flags": [n for b, n in FLAGS.items()
                                       if flags & b],
               "state": [n for b, n in STATES.items() if state & b],
               "x": x, "y": y, "w": w, "h": h, "spec_raw": spec}
        if t in (26, 28, 32):  # button/string/title
            obj["text"] = self.cstr(spec)
        elif t in (21, 22, 29, 30):
            obj["tedinfo"] = self.tedinfo(spec)
        elif t == 27:
            obj["char"] = chr((spec >> 24) & 0xFF)
        elif t == 31:
            obj["iconblk"] = self.iconblk(spec)
        elif t == 23:
            obj["bitblk"] = self.bitblk(spec)
        return obj

    def iconblk(self, off):
        if off + 34 > len(self.d):
            return {"bad": off}
        pmask, pdata, ptext = struct.unpack_from("<3I", self.d, off)
        (char, xchar, ychar, xicon, yicon, wicon, hicon,
         xtext, ytext, wtext, htext) = struct.unpack_from("<11H", self.d, off + 12)
        return {
            "pmask": pmask, "pdata": pdata, "text": self.cstr(ptext),
            "char": chr(char & 0xFF) if 32 <= (char & 0xFF) < 127 else f"0x{char:04x}",
            "icon_rect": [xicon, yicon, wicon, hicon],
            "text_rect": [xtext, ytext, wtext, htext],
        }

    def bitblk(self, off):
        if off + 14 > len(self.d):
            return {"bad": off}
        pdata, wb, hl, x, y, color = struct.unpack_from("<I5H", self.d, off)
        return {"pdata": pdata, "bytes_per_row": wb, "height": hl,
                "x": x, "y": y, "color": color}

    def tedinfo(self, off):
        if off + 28 > len(self.d):
            return {"bad": off}
        ptext, tmplt, valid = struct.unpack_from("<3I", self.d, off)
        (font, fontid, just, color, fontsize, thickness, txtlen,
         tmplen) = struct.unpack_from("<8H", self.d, off + 12)
        return {"text": self.cstr(ptext), "template": self.cstr(tmplt),
                "validation": self.cstr(valid), "font": font,
                "just": just, "thickness": thickness, "txtlen": txtlen,
                "tmplen": tmplen}

    def trees(self):
        out = []
        for t in range(self.ntree):
            root = struct.unpack_from("<I", self.d,
                                      self.off_trindex + 4 * t)[0]
            # trindex entries are absolute file offsets of root OBJECTs
            idx = (root - self.off_object) // 24
            out.append({"tree": t, "root_index": idx,
                        "objects": self._walk(idx)})
        return out

    def _walk(self, root):
        objs = {}
        def rec(i, depth):
            if i in objs or i < 0 or i >= self.nobs:
                return
            o = self.object(i)
            o["depth"] = depth
            objs[i] = o
            if o["head"] not in (-1, 0xFFFF):
                rec(o["head"], depth + 1)
            if o["next"] not in (-1, 0xFFFF) and o["next"] != root:
                rec(o["next"], depth)
        rec(root, 0)
        return [objs[k] for k in sorted(objs)]

    def free_strings(self):
        out = []
        for i in range(self.nstring):
            off = struct.unpack_from("<I", self.d,
                                     self.off_frstr + 4 * i)[0]
            out.append(self.cstr(off))
        return out


def main():
    src = Path(sys.argv[1])
    outdir = Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    r = Rsc(src.read_bytes())
    trees = r.trees()
    frstr = r.free_strings()
    meta = {"file": str(src), "vrsn": r.vrsn, "ntree": r.ntree,
            "nobs": r.nobs, "nted": r.nted, "nstring": r.nstring,
            "nib": r.nib, "nbb": r.nbb, "rssize": r.rssize,
            "filesize": len(r.d)}
    (outdir / "rsc.json").write_text(json.dumps(
        {"meta": meta, "trees": trees, "free_strings": frstr}, indent=1))
    lines = [f"RSC: {meta}"]
    for t in trees:
        lines.append(f"\nTREE {t['tree']} (root obj {t['root_index']}):")
        for o in t["objects"]:
            extra = o.get("text") or (o.get("tedinfo") or {}).get("text") \
                or o.get("char") or ""
            lines.append(f"  {'  '*o['depth']}[{o['i']:3}] {o['type']:<11}"
                         f" {'|'.join(o['flags']):<28} {extra}")
    lines.append("\nFREE STRINGS:")
    for i, s in enumerate(frstr):
        lines.append(f"  [{i}] {s}")
    (outdir / "rsc.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
