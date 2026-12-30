#!/usr/bin/env python3
"""gemtrap2: name GEM AES/VDI call sites in a gemdis listing.

AES: callers of the trap stub push a far pointer to a static AESPB whose
CONTROL[0] word (function number) is initialized in the data segment.
VDI: callers store CONTRL[0] into a fixed global VDIPB just before
calling the trap stub.

Inputs: unpacked image, gemdis disasm.txt, edges.json.
DGROUP delta: crt0 loads DS with a paragraph patched by the loader; the
DS-relative offset o maps to file offset o + dgroup_delta.
"""
import json, re, struct, sys
from pathlib import Path

# Authoritative PC GEM 1.1/3.1 AES & VDI opcode tables verified against
# official Digital Research PTK 1.1 (gembind.h/c) & GEM/3 PTK 3.1 (aes.h/aesbind.src/vdibind.src).
AES = {10: "appl_init", 11: "appl_read", 12: "appl_write", 13: "appl_find",
       14: "appl_tplay", 15: "appl_trecord", 16: "appl_bvset", 17: "appl_yield",
       19: "appl_exit",
       20: "evnt_keybd", 21: "evnt_button", 22: "evnt_mouse", 23: "evnt_mesag",
       24: "evnt_timer", 25: "evnt_multi", 26: "evnt_dclick",
       30: "menu_bar", 31: "menu_icheck", 32: "menu_ienable", 33: "menu_tnormal",
       34: "menu_text", 35: "menu_register", 36: "menu_unregister", 37: "menu_click",
       40: "objc_add", 41: "objc_delete", 42: "objc_draw", 43: "objc_find",
       44: "objc_offset", 45: "objc_order", 46: "objc_edit", 47: "objc_change",
       50: "form_do", 51: "form_dial", 52: "form_alert", 53: "form_error",
       54: "form_center", 55: "form_keybd", 56: "form_button",
       70: "graf_rubbox", 71: "graf_dragbox", 72: "graf_mbox",
       73: "graf_growbox", 74: "graf_shrinkbox", 75: "graf_watchbox",
       76: "graf_slidebox", 77: "graf_handle", 78: "graf_mouse", 79: "graf_mkstate",
       80: "scrp_read", 81: "scrp_write", 82: "scrp_clear",
       90: "fsel_input",
       100: "wind_create", 101: "wind_open", 102: "wind_close", 103: "wind_delete",
       104: "wind_get", 105: "wind_set", 106: "wind_find", 107: "wind_update",
       108: "wind_calc",
       110: "rsrc_load", 111: "rsrc_free", 112: "rsrc_gaddr", 113: "rsrc_saddr",
       114: "rsrc_obfix",
       120: "shel_read", 121: "shel_write", 122: "shel_get", 123: "shel_put",
       124: "shel_find", 125: "shel_envrn", 126: "shel_rdef", 127: "shel_wdef",
       130: "xgrf_stepcalc", 131: "xgrf_2box"}

VDI = {1: "v_opnwk", 2: "v_clswk", 3: "v_clrwk", 4: "v_updwk",
       5: "v_escape", 6: "v_pline", 7: "v_pmarker", 8: "v_gtext",
       9: "v_fillarea", 10: "v_cellarray", 11: "v_gdp",
       12: "vst_height", 13: "vst_rotation", 14: "vs_color",
       15: "vsl_type", 16: "vsl_width", 17: "vsl_color",
       18: "vsm_type", 19: "vsm_height", 20: "vsm_color",
       21: "vst_font", 22: "vst_color", 23: "vsf_interior",
       24: "vsf_style", 25: "vsf_color", 26: "vq_color",
       27: "vq_cellarray", 28: "vrq_locator", 29: "vrq_valuator",
       30: "vrq_choice", 31: "vrq_string", 32: "vswr_mode",
       33: "vsin_mode", 35: "vql_attributes", 36: "vqm_attributes",
       37: "vqf_attributes", 38: "vqt_attributes", 39: "vst_alignment",
       100: "v_opnvwk", 101: "v_clsvwk", 102: "vq_extnd",
       103: "v_contourfill", 104: "vsf_perimeter", 105: "v_get_pixel",
       106: "vst_effects", 107: "vst_point", 108: "vsl_ends",
       109: "vro_cpyfm", 110: "vr_trnfm", 111: "vsc_form",
       112: "vsf_udpat", 113: "vsl_udsty", 114: "vr_recfl",
       115: "vqin_mode", 116: "vqt_extent", 117: "vqt_width",
       118: "vex_timv", 119: "vst_load_fonts", 120: "vst_unload_fonts",
       121: "vrt_cpyfm", 122: "v_show_c", 123: "v_hide_c",
       124: "vq_mouse", 125: "vex_butv", 126: "vex_motv",
       127: "vex_curv", 128: "vq_key_s", 129: "vs_clip",
       130: "vqt_name", 131: "vqt_font_info", 132: "vqt_justified",
       133: "vs_grayoverride", 134: "v_pat_rotate"}

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")


def main():
    img_path, listing, edges_p, outdir, dgroup_delta = (
        Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]),
        Path(sys.argv[4]), int(sys.argv[5], 0))
    aes_stub, vdi_stub, vdipb = (int(x, 0) for x in sys.argv[6:9])
    img = img_path.read_bytes()
    outdir.mkdir(parents=True, exist_ok=True)

    rows = []
    for ln in listing.read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3)))
    idx = {a: i for i, (a, _) in enumerate(rows)}
    edges = json.loads(edges_p.read_text())

    def callers_of(target_off):
        pat = f":{target_off:#x}"
        return [int(e["src"], 16) for e in edges
                if e["kind"] == "call" and e["dst"].endswith(pat)]

    named = []
    # AES: back-slice each caller for the last two `push imm` (seg, off)
    for site in callers_of(aes_stub):
        i = idx.get(site)
        if i is None:
            continue
        pushes = []
        for j in range(i, max(-1, i - 12), -1):
            m = re.match(r"push 0x([0-9a-f]+)$", rows[j][1])
            if m:
                pushes.append(int(m.group(1), 16))
            if len(pushes) == 2:
                break
        if len(pushes) < 2:
            named.append({"site": hex(site), "api": "AES", "name": "?pb"})
            continue
        off = pushes[0]  # last push = offset (pushed after segment)
        foff = off + dgroup_delta
        fn = struct.unpack_from("<H", img, foff)[0] \
            if 0 <= foff < len(img) - 1 else None
        named.append({"site": hex(site), "api": "AES", "pb_off": hex(off),
                      "func": fn, "name": AES.get(fn, "?")})
    # VDI: back-slice for `mov word [vdipb], imm`
    for site in callers_of(vdi_stub):
        i = idx.get(site)
        if i is None:
            continue
        fn = None
        for j in range(i, max(-1, i - 20), -1):
            m = re.match(
                rf"mov word \[{vdipb:x}\], 0x([0-9a-f]+)$", rows[j][1])
            if m:
                fn = int(m.group(1), 16)
                break
        named.append({"site": hex(site), "api": "VDI", "func": fn,
                      "name": VDI.get(fn, "?")})

    (outdir / "named-calls.json").write_text(json.dumps(named, indent=1))
    from collections import Counter
    c = Counter(n["name"] for n in named)
    print(json.dumps({"total": len(named), "by_name": dict(c)}, indent=1))


if __name__ == "__main__":
    main()
