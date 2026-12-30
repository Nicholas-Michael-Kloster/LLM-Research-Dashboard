"""Clean-room decoders for Bitstream Fontware, Artline CCP, GEM App formats, 16-bit RE primitives, and PTK ABI.

Covers:
  - Bitstream Fontware 1.0/1.2: .BCO, .BEZ (XOR 0x5A), .CSD, .TDF/.DDF/.FDF, and 0x7e63 12-bit LZW unpacker
  - CCP Software GmbH / DRI Artline 1.0/2.0: .SYF (CCPA002), .AFF/.AF4, .NRF (CCPRSC001), .TLS (CCPTK001)
  - GEM Graph (.GRF, .MAP, Lotus .WKS), GEM WordChart (.WCH), GEM DTP 2.0 (.WID, .GWD, .STL, publishr.msg),
    GEM 1st Word Plus (.DOC 0x1F rulers), GEM Desktop/GDOS (.INF, .ATM, .PRE)
  - Static 16-bit RE inspectors: DRI MEMORY$ detector, Phoenix Plink86 / Plink86-Plus overlay parser,
    Microsoft CodeView NB00/NB02 symbol parser
  - Ground-truth PTK 1.1 (66 AES / 117 VDI) vs PTK 3.1 (75 AES / 139 VDI) opcode & ABI tables
"""
from __future__ import annotations

import collections
import re
import struct
from typing import Any

# ---------------------------------------------------------------------------
# Official DRI PTK 1.1 (1985) vs GEM/3 PTK 3.1 (1989) Ground-Truth ABI Tables
# ---------------------------------------------------------------------------

AES_OPCODES: dict[int, str] = {
    10: "appl_init", 11: "appl_read", 12: "appl_write", 13: "appl_find",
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
    130: "xgrf_stepcalc", 131: "xgrf_2box",
}

VDI_OPCODES: dict[int, str] = {
    1: "v_opnwk", 2: "v_clswk", 3: "v_clrwk", 4: "v_updwk",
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
    133: "vs_grayoverride", 134: "v_pat_rotate", 138: "v_setrgb",
}

PTK_11_VS_31_ABI: dict[str, Any] = {
    "ptk_1_1_1985": {"aes_functions": 66, "vdi_functions": 117},
    "ptk_3_1_1989": {"aes_functions": 75, "vdi_functions": 139},
    "post_apple_settlement_removed_aes": [
        {"opcode": 73, "name": "graf_growbox"},
        {"opcode": 74, "name": "graf_shrinkbox"},
    ],
    "post_apple_settlement_added_aes": [
        {"opcode": 130, "name": "xgrf_stepcalc"},
        {"opcode": 131, "name": "xgrf_2box"},
    ],
    "gem_exe_int_ef_dispatch": {
        "aes_cx": "0x00c8",
        "vdi_cx": "0x0473",
        "gsx2_internal_stub": "GEM.EXE 0xbf18 CX=0x0473 internal AES-to-VDI client stub",
    },
    "vdi_driver_taxonomy_32": {
        "screen_569c": 18,
        "legacy_output_metafile_9cfa": 6,
        "gem31_printers_zyxg": 8,
    },
}

# ---------------------------------------------------------------------------
# Bitstream Fontware 1.0/1.2 Formats & 0x7e63 12-bit LZW Decompressor
# ---------------------------------------------------------------------------

LZW_7E63_SIGNATURE = b"\x7e\x63"
LZW_CLEAR_CODE = 256
LZW_FIRST_CODE = 257
LZW_MAX_CODES = 4096
DRI_MEMORY_STUB = b"\x9c\x55\x56\x8c\xcd\x83\xc5\x10"
PLINK_PROLOGUE = b"\xfa\x8c\xc7\x8c\xd6\x8b\xcc\xba"


def decompress_7e63(data: bytes) -> tuple[bytes, dict[str, Any]]:
    """Decompress a Bitstream Fontware 0x7e63 ('~c') 12-bit little-endian LZW stream."""
    if len(data) < 6 or data[:2] != LZW_7E63_SIGNATURE:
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
    next_code = LZW_FIRST_CODE
    out = bytearray()
    prev: bytes | None = None
    clear_hits = 0
    used_codes = 0

    for idx, code in enumerate(codes):
        used_codes = idx + 1
        if code == LZW_CLEAR_CODE:
            table = {k: bytes([k]) for k in range(256)}
            next_code = LZW_FIRST_CODE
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
        if prev is not None and next_code < LZW_MAX_CODES:
            table[next_code] = prev + entry[:1]
            next_code += 1
        prev = entry
        if len(out) >= expected_len:
            break

    if len(out) != expected_len:
        raise ValueError(f"length mismatch: decoded {len(out)} != header {expected_len}")

    return bytes(out), {
        "compressed_size": len(data),
        "declared_uncompressed_size": expected_len,
        "decoded_size": len(out),
        "codes_total": len(codes),
        "codes_used": used_codes,
        "clear_resets": clear_hits,
    }


def is_stage2_memory_packed(payload: bytes) -> tuple[bool, str]:
    """Detect DRI MEMORY$ real-mode self-extracting executables without executing them."""
    if len(payload) >= 16 and payload[:8] == DRI_MEMORY_STUB:
        return True, "raw_memory_stub"
    if len(payload) >= 0x40 and payload[:2] == b"MZ":
        cblp, cp, crlc, cparhdr, _, _, _, _, _, ip, cs_reg, _, _ = struct.unpack_from("<13H", payload, 2)
        hdr = cparhdr * 16
        if crlc == 0 and cs_reg == 0xFFF0 and ip == 0x0100 and payload[hdr : hdr + 8] == DRI_MEMORY_STUB:
            return True, "mz_fff0_memory_stub"
    return False, "unpacked_mz" if payload[:2] == b"MZ" else "other"


def decode_bco(data: bytes) -> dict[str, Any]:
    if len(data) < 256 or data[:2] != b"F1":
        raise ValueError("not a Bitstream .BCO file (expected 'F1' signature)")
    hdr_words, ver_flag, rec_hdr = struct.unpack_from("<3H", data, 2)
    fmt_ver = data[8:16].decode("ascii", "replace").strip("\x00 ")
    head = data[:512]
    font_id = data[16:20].decode("ascii", "replace").strip("\x00 ")
    strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{4,80}", head)]
    f2_off = data.find(b"F2", 16)
    char_dir_off = data.find(b"\x00\x00", 256)
    return {
        "format": "BITSTREAM_BCO",
        "size": len(data),
        "signature": "F1",
        "header_words_raw": [hdr_words, ver_flag, rec_hdr],
        "format_version": fmt_ver,
        "font_id_code": font_id,
        "typeface_name": strings[1] if len(strings) > 1 else (strings[0] if strings else ""),
        "header_strings": strings[:8],
        "has_f2_marker": f2_off != -1,
        "f2_offset": f2_off if f2_off != -1 else None,
        "first_nul_pair_after_256": char_dir_off if char_dir_off != -1 else None,
    }


def decode_bez(data: bytes) -> dict[str, Any]:
    if len(data) < 32:
        raise ValueError(f"truncated .BEZ file ({len(data)} B)")
    hdr_word = struct.unpack_from("<H", data, 0)[0]
    best_key = None
    best_ascii = ""
    for key in range(256):
        dec = bytes(b ^ key for b in data[2:82])
        printable = sum(1 for b in dec if 32 <= b < 127 or b in (0, 10, 13))
        if printable >= 60 and (b"Bitstream" in dec or b"0648" in dec or b"Transitional" in dec or b"C2." in dec):
            best_key = key
            best_ascii = "".join(chr(b) if 32 <= b < 127 else "." for b in dec)
            break
    if best_key is None:
        dec5a = bytes(b ^ 0x5A for b in data[2:128])
        best_key = 0x5A
        best_ascii = "".join(chr(b) if 32 <= b < 127 else "." for b in dec5a)
    return {
        "format": "BITSTREAM_BEZ",
        "size": len(data),
        "header_word": hdr_word,
        "xor_key_hex": f"0x{best_key:02x}",
        "decoded_header_preview": best_ascii[:100],
    }


def decode_csd(data: bytes) -> dict[str, Any]:
    if len(data) < 64 or data[:4] != b"$CSD":
        raise ValueError("not a Bitstream $CSD file")
    desc = data[4:68].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    mapping_bytes = max(0, len(data) - 68)
    slot_count = mapping_bytes // 2
    slots = struct.unpack_from(f"<{slot_count}H", data, 68) if slot_count > 0 else ()
    mapped = sum(1 for v in slots if v not in (0, 0xFFFF))
    return {
        "format": "BITSTREAM_CSD",
        "size": len(data),
        "description": desc,
        "header_bytes": 68,
        "slot_count": slot_count,
        "mapped_glyphs": mapped,
        "sample_first_10_ids": list(slots[:10]),
    }


def decode_kv_descriptor(data: bytes, fmt_name: str) -> dict[str, Any]:
    text = data.decode("ascii", "replace")
    kv: dict[str, str] = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(";")]
    for ln in lines:
        if "=" in ln:
            k, v = ln.split("=", 1)
            kv[k.strip().lower()] = v.strip()
    return {"format": fmt_name, "size": len(data), "line_count": len(lines), "keys": kv}


# ---------------------------------------------------------------------------
# Artline 1.0 / 2.0 CCP Software GmbH Proprietary Format Headers
# ---------------------------------------------------------------------------

def decode_artline_ccp(data: bytes) -> dict[str, Any]:
    """Decode Artline CCP headers: .SYF (CCPA002), .NRF (CCPRSC001), .TLS (CCPTK001), .AFF/.AF4."""
    if len(data) < 8:
        raise ValueError(f"truncated Artline CCP artifact ({len(data)} B)")
    if data[:8] == b"CCPA002\x00":
        strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{4,48}", data[8:512])]
        return {"format": "ARTLINE_SYF", "signature": "CCPA002", "size": len(data), "sample_strings": strings[:10]}
    if data[:10] == b"CCPRSC001\x00":
        return {"format": "ARTLINE_NRF", "signature": "CCPRSC001", "size": len(data)}
    if data[:8] in (b"CCPTK001", b"CCPICN00"):
        return {"format": "ARTLINE_TLS", "signature": data[:8].decode("ascii"), "size": len(data)}
    ver = struct.unpack_from("<H", data, 0)[0]
    if ver in (0x0003, 0x0004):
        strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{4,48}", data[:256])]
        return {
            "format": "ARTLINE_AF4" if ver == 0x0004 else "ARTLINE_AFF",
            "version_word": f"0x{ver:04x}",
            "size": len(data),
            "sample_strings": strings[:8],
        }
    raise ValueError("unrecognized Artline CCP signature")


# ---------------------------------------------------------------------------
# GEM Application & Config Formats
# ---------------------------------------------------------------------------

def decode_grf(data: bytes) -> dict[str, Any]:
    if len(data) < 16:
        raise ValueError(f"truncated .GRF ({len(data)} B)")
    sig = data[:4].decode("ascii", "replace")
    hdr_words = struct.unpack_from("<6H", data, 4)
    strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{3,60}", data[16:])]
    return {
        "format": "GEM_GRAPH_GRF",
        "size": len(data),
        "version_tag": sig,
        "header_words": list(hdr_words),
        "label_count": len(strings),
        "sample_labels": strings[:12],
    }


def decode_map(data: bytes) -> dict[str, Any]:
    if len(data) < 24:
        raise ValueError(f"truncated .MAP ({len(data)} B)")
    w = struct.unpack_from("<8H", data, 0)
    names = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[A-Z][A-Za-z .\-]{2,32}", data)]
    uniq_names = list(dict.fromkeys(names))
    return {
        "format": "GEM_GRAPH_MAP",
        "size": len(data),
        "header_words": list(w),
        "region_label_count": len(uniq_names),
        "sample_regions": uniq_names[:16],
    }


def decode_wks(data: bytes) -> dict[str, Any]:
    if len(data) < 6:
        raise ValueError(f"truncated .WKS ({len(data)} B)")
    pos = 0
    rec_types: collections.Counter[int] = collections.Counter()
    total_recs = 0
    bof_ver = None
    eof_seen = False
    while pos + 4 <= len(data):
        rtype, rlen = struct.unpack_from("<HH", data, pos)
        if pos + 4 + rlen > len(data):
            break
        payload = data[pos + 4 : pos + 4 + rlen]
        if rtype == 0x0000 and rlen >= 2:
            bof_ver = struct.unpack_from("<H", payload, 0)[0]
        rec_types[rtype] += 1
        total_recs += 1
        pos += 4 + rlen
        if rtype == 0x0001:
            eof_seen = True
            break
    if bof_ver is None:
        raise ValueError("missing Lotus 1-2-3 BOF record (0x0000)")
    return {
        "format": "LOTUS_WKS",
        "size": len(data),
        "bof_version": f"0x{bof_ver:04x}",
        "record_count": total_recs,
        "eof_seen": eof_seen,
        "record_type_counts": {f"0x{k:04x}": v for k, v in rec_types.most_common(12)},
    }


def decode_wch(data: bytes) -> dict[str, Any]:
    if len(data) < 16:
        raise ValueError(f"truncated .WCH ({len(data)} B)")
    w = struct.unpack_from("<8H", data, 0)
    strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{4,80}", data)]
    return {
        "format": "GEM_WORDCHART_WCH",
        "size": len(data),
        "header_words": list(w),
        "text_run_count": len(strings),
        "sample_text": strings[:12],
    }


def decode_wid(data: bytes) -> dict[str, Any]:
    if len(data) < 64:
        raise ValueError(f"truncated .WID ({len(data)} B)")
    hdr = struct.unpack_from("<8H", data, 0)
    names = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[A-Za-z][A-Za-z0-9 \-_/]{3,32}", data)]
    return {
        "format": "GEM_DTP_WID",
        "size": len(data),
        "header_words": list(hdr),
        "declared_size_field": struct.unpack_from("<I", data, 4)[0],
        "table_names": list(dict.fromkeys(names))[:16],
    }


def decode_gwd_or_stl(data: bytes, fmt_name: str) -> dict[str, Any]:
    if len(data) < 16:
        raise ValueError(f"truncated {fmt_name} ({len(data)} B)")
    sig_lo, sig_hi, payload_len = struct.unpack_from("<HHI", data, 0)
    if sig_lo != 0x0004 or sig_hi != 0x0101:
        raise ValueError(f"unexpected {fmt_name} signature {sig_lo:#06x} {sig_hi:#06x}")
    strings = [m.group().decode("ascii", "ignore").strip() for m in re.finditer(rb"[ -~]{4,64}", data[8:])]
    return {
        "format": fmt_name,
        "size": len(data),
        "signature": f"{sig_lo:04x}:{sig_hi:04x}",
        "declared_body_bytes": payload_len,
        "matches_size_minus_8": (payload_len == len(data) - 8),
        "embedded_strings": strings[:12],
    }


def decode_1stword(data: bytes) -> dict[str, Any]:
    if not data or data[0] != 0x1F:
        raise ValueError("not a GEM 1st Word Plus document (expected 0x1F ruler prefix)")
    lines = data.split(b"\r\n")
    rulers = [ln[1:].decode("ascii", "replace") for ln in lines if ln.startswith(b"\x1f")]
    plain_lines = [
        re.sub(r"[\x00-\x1f]", "", ln.decode("ascii", "replace")).strip()
        for ln in lines
        if not ln.startswith(b"\x1f")
    ]
    plain_lines = [ln for ln in plain_lines if ln]
    return {
        "format": "GEM_1STWORD_DOC",
        "size": len(data),
        "ruler_count": len(rulers),
        "first_ruler": rulers[0][:64] if rulers else "",
        "esc_attribute_codes": data.count(b"\x1b"),
        "soft_space_codes": data.count(b"\x1e"),
        "text_line_count": len(plain_lines),
        "sample_lines": plain_lines[:6],
    }


def decode_desktop_inf(data: bytes) -> dict[str, Any]:
    text = data.decode("ascii", "replace")
    tags: collections.Counter[str] = collections.Counter()
    windows = 0
    apps: list[str] = []
    for ln in text.splitlines():
        if ln.startswith("#") and len(ln) >= 2:
            tags[ln[:2]] += 1
            if ln.startswith("#W"):
                windows += 1
            elif ln.startswith(("#G", "#F", "#P", "#Y")):
                apps.append(ln.strip()[:64])
    return {
        "format": "GEM_DESKTOP_INF",
        "size": len(data),
        "tag_counts": dict(tags),
        "window_entries": windows,
        "registered_apps": apps[:12],
    }


def decode_atm(data: bytes) -> dict[str, Any]:
    text = data.decode("ascii", "replace")
    entries = []
    for ln in text.splitlines():
        parts = ln.strip().split()
        if len(parts) >= 2:
            entries.append((parts[0], parts[1]))
    return {"format": "GEM_PRINTER_ATM", "size": len(data), "mapping_count": len(entries), "sample_mappings": entries[:8]}


def decode_postscript_pre(data: bytes) -> dict[str, Any]:
    text = data.decode("ascii", "replace")
    comments = [ln.strip() for ln in text.splitlines() if ln.startswith("%")][:10]
    return {"format": "POSTSCRIPT_PRE", "size": len(data), "line_count": len(text.splitlines()), "header_comments": comments}


def decode_publishr_msg(data: bytes) -> dict[str, Any]:
    if len(data) < 4:
        raise ValueError("truncated publishr.msg")
    first_off = struct.unpack_from("<H", data, 0)[0]
    count = first_off // 2
    offs = list(struct.unpack_from(f"<{count}H", data, 0))
    msgs = []
    for i, o in enumerate(offs):
        end = offs[i + 1] if i + 1 < len(offs) else len(data)
        if o < len(data):
            msgs.append(data[o:end].split(b"\x00", 1)[0].decode("ascii", "replace").strip())
    return {"format": "GEM_PUBLISHR_MSG", "size": len(data), "message_count": count, "sample_messages": msgs[:10]}


# ---------------------------------------------------------------------------
# Phoenix Plink86 / Plink86-Plus & CodeView NB00 Static Overlay Parsers
# ---------------------------------------------------------------------------

def _cstr(buf: bytes, off: int, maxlen: int = 64) -> str:
    if off < 0 or off >= len(buf):
        return ""
    end = buf.find(b"\x00", off, min(len(buf), off + maxlen))
    if end == -1:
        end = min(len(buf), off + maxlen)
    return buf[off:end].decode("ascii", "replace")


def parse_plink86(data: bytes) -> dict[str, Any] | None:
    """Statically parse Phoenix Plink86 / Plink86-Plus overlay tables from 16-bit MZ executables."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    (
        cblp, cp, crlc, cparhdr, _minalloc, _maxalloc, _ss, _sp, _csum,
        ip, cs_reg, _lfarlc, _ovno,
    ) = struct.unpack_from("<13H", data, 2)
    hdr = cparhdr * 16
    img_end = cp * 512 - (512 - cblp if cblp else 0)
    if len(data) <= img_end:
        return None
    ep = hdr + (cs_reg << 4) + ip
    if data[ep : ep + 8] != PLINK_PROLOGUE:
        return None

    ctl_seg = struct.unpack_from("<H", data, ep + 8)[0]
    ctl_off = hdr + (ctl_seg << 4)
    if ctl_off + 24 > len(data):
        return None

    w0, w1, w2 = struct.unpack_from("<3H", data, ctl_off)
    if w1 == 0x0000 and w2 > w0:
        variant, hdr_len, max_end_seg = "Plink86-Plus", 6, w2
    else:
        variant, hdr_len, max_end_seg = "Plink86", 4, w1

    entries: list[dict[str, Any]] = []
    pos = ctl_off + hdr_len
    idx = 0
    while pos + 2 <= len(data):
        first_word = struct.unpack_from("<H", data, pos)[0]
        if first_word == 0xFFFF or pos + 16 > len(data):
            break
        (
            flags_parent, reloc_count, load_start, load_end,
            fname_off, file_para_lo, file_para_hi, para_len,
        ) = struct.unpack_from("<8H", data, pos)
        file_para = file_para_lo | (file_para_hi << 16)
        file_off = file_para << 4
        byte_len = para_len << 4
        reloc_bytes = reloc_count * 4
        expected_paras = (load_end - load_start) & 0xFFFF
        fname = _cstr(data, ctl_off + fname_off)
        payload_off = file_off
        if reloc_count > 0 and file_off + byte_len <= len(data):
            reloc_padded = ((reloc_bytes + 15) // 16) * 16
            if file_off + reloc_padded + byte_len <= len(data):
                payload_off = file_off + reloc_padded
        entries.append(
            {
                "index": idx,
                "resident_flag": bool(flags_parent & 0x4000),
                "parent_area": flags_parent & 0x3FFF,
                "reloc_count": reloc_count,
                "load_start_seg": load_start,
                "load_end_seg": load_end,
                "para_len": para_len,
                "para_len_matches_span": (expected_paras == para_len),
                "byte_len": byte_len,
                "overlay_file": fname,
                "file_off": file_off,
                "payload_off": payload_off,
            }
        )
        pos += 16
        idx += 1

    return {
        "kind": variant,
        "file_size": len(data),
        "mz_hdr_bytes": hdr,
        "root_img_end": img_end,
        "root_size": img_end - hdr,
        "overlay_region_bytes": len(data) - img_end,
        "ctl_seg": ctl_seg,
        "ovl_mgr_seg": w0,
        "max_end_seg": max_end_seg,
        "overlay_count": len(entries),
        "overlays": entries,
    }


def parse_codeview_overlay(data: bytes) -> dict[str, Any] | None:
    """Detect and inspect Microsoft CodeView NB00/NB02/NB04/NB05 debug overlays."""
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    cblp, cp, _, cparhdr = struct.unpack_from("<4H", data, 2)
    img_end = cp * 512 - (512 - cblp if cblp else 0)
    if len(data) <= img_end + 8:
        return None
    ovl = data[img_end:]
    sig = ovl[:4]
    if sig not in (b"NB00", b"NB02", b"NB04", b"NB05"):
        return None
    mods = sorted(
        set(m.group().decode("ascii", "ignore") for m in re.finditer(rb"[A-Za-z0-9_]{2,20}\.(?:OBJ|C|ASM|LIB)", ovl))
    )
    return {
        "kind": f"CodeView_{sig.decode('ascii')}",
        "file_size": len(data),
        "mz_hdr_bytes": cparhdr * 16,
        "root_img_end": img_end,
        "overlay_region_bytes": len(ovl),
        "signature": sig.decode("ascii"),
        "modules_referenced": mods,
    }
