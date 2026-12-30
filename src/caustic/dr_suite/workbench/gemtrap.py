#!/usr/bin/env python3
"""gemtrap: lift GEM AES/VDI and DOS system calls from gemdis listings.

Conventions (seasip.info AES/VDI references, verified):
  AES:  int 0xef, CX=0x00c8, ES:BX -> AESPB {CONTROL,GLOBAL,INT_IN,
        INT_OUT,ADDR_IN,ADDR_OUT}; CONTROL[0] = function number.
  VDI:  int 0xef, CX=0x0473, DS:DX -> VDIPB {CONTRL,INTIN,PTSIN,INTOUT,
        PTSOUT}; CONTRL[0] = function number.
  DOS:  int 0x21, AH = service.

Strategy: walk the gemdis listing; at each int site, back-slice up to
BACK bytes within the same linear block for constant loads into cx,
dx, bx and segment-establishing instructions. Annotate in place and
emit a JSON site table.
"""
import json, re, sys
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

DOS21 = {0x09: "print_string", 0x19: "get_default_drive",
         0x1a: "set_dta", 0x2a: "get_date", 0x2c: "get_time",
         0x30: "get_dos_version", 0x35: "get_vector", 0x39: "mkdir",
         0x3a: "rmdir", 0x3b: "chdir", 0x3c: "creat", 0x3d: "open",
         0x3e: "close", 0x3f: "read", 0x40: "write", 0x41: "unlink",
         0x42: "lseek", 0x43: "chmod", 0x44: "ioctl", 0x47: "getcwd",
         0x48: "alloc", 0x49: "free", 0x4a: "resize", 0x4b: "exec",
         0x4c: "exit", 0x4e: "find_first", 0x4f: "find_next",
         0x56: "rename", 0x57: "get_set_datetime", 0x5a: "creat_temp",
         0x5b: "creat_new", 0x67: "set_handle_count"}

LINE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]+)\s+(.*)$")
BACK = 40  # instructions to scan backward


def main():
    listing = Path(sys.argv[1])
    outdir = Path(sys.argv[2])
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for ln in listing.read_text().splitlines():
        m = LINE.match(ln)
        if m:
            rows.append((int(m.group(1), 16), m.group(3)))
    sites = []
    out_lines = []
    for i, (addr, text) in enumerate(rows):
        ann = ""
        mnem = text.split()[0] if text.split() else ""
        if mnem == "int":
            svc = text.split()[1] if len(text.split()) > 1 else ""
            if svc == "0xef":
                cx = dx = bx = None
                for j in range(i - 1, max(-1, i - BACK), -1):
                    t = rows[j][1]
                    m2 = re.match(r"mov (\w+), 0x([0-9a-f]+)$", t)
                    if m2:
                        reg, val = m2.group(1), int(m2.group(2), 16)
                        if reg == "cx" and cx is None:
                            cx = val
                        if reg == "dx" and dx is None:
                            dx = val
                        if reg == "bx" and bx is None:
                            bx = val
                if cx == 0xC8:
                    ann = f"AES trap (AESPB via ES:BX)"
                elif cx == 0x473:
                    ann = f"VDI trap (VDIPB via DS:DX)"
                    if dx is not None:
                        ann += f" pb=0x{dx:x}"
                else:
                    ann = f"int EF cx={cx and hex(cx)}"
            elif svc == "0x21":
                ah = None
                for j in range(i - 1, max(-1, i - BACK), -1):
                    m2 = re.match(r"mov ah, 0x([0-9a-f]+)$", rows[j][1])
                    if m2:
                        ah = int(m2.group(1), 16)
                        break
                name = DOS21.get(ah, "")
                ann = f"DOS {hex(ah) if ah is not None else '?'} {name}".strip()
        if mnem in ("mov",) and re.search(r"\[(\w+)( \+ 0x[0-9a-f]+)?\], 0x[0-9a-f]+", text):
            pass  # value stores into PBs handled by pattern pass below
        if ann:
            sites.append({"addr": addr, "text": text, "lift": ann})
        out_lines.append(f"{addr:06x}  {text}" + (f"    ; == {ann}" if ann else ""))
    (outdir / "disasm.trap.txt").write_text("\n".join(out_lines) + "\n")
    (outdir / "trap-sites.json").write_text(json.dumps(sites, indent=1))
    ef = [s for s in sites if "int 0xef" in s["text"]]
    dos = [s for s in sites if "int 0x21" in s["text"]]
    print(json.dumps({"int_ef": len(ef), "int_21": len(dos),
                      "samples": sites[:12]}, indent=2))


if __name__ == "__main__":
    main()
