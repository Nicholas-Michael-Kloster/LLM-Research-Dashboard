#!/usr/bin/env python3
"""Decoders for Digital Research GEM application data and configuration formats.

Covers:
  - GEM Graph 1.0: .GRF ('+070' chart header), .MAP (vector map polygons), .WKS (Lotus 1-2-3)
  - GEM WordChart 1.0: .WCH (offset table + slide text/style records)
  - GEM Desktop Publisher 2.0: .WID (font width tables), .GWD (document), .STL (stylesheet),
    .ASC ('@tag =' markup), fontlist.dat, publishr.msg (indexed binary message table)
  - GEM 1st Word Plus 2.0: .DOC/.FAX/.LET/.MEM (0x1F ruler/format streams), GST-CFG: printer cfg
  - GEM Desktop / GDOS / Printer: .INF/.CPM (#E/#W), .ATM (hex escape map), .CNF, .PRE,
    assign.sys, default.opt ('!!!!OPTIONS')
"""
from __future__ import annotations

import collections
import re
import struct
from pathlib import Path


def decode_grf(data: bytes) -> dict:
    if len(data) < 16:
        raise ValueError(f"truncated .GRF ({len(data)} B)")
    sig = data[:4].decode("ascii", "replace")
    hdr_words = struct.unpack_from("<6H", data, 4)
    strings = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[ -~]{3,60}", data[16:])
    ]
    return {
        "format": "GEM_GRAPH_GRF",
        "size": len(data),
        "version_tag": sig,
        "header_words": list(hdr_words),
        "label_count": len(strings),
        "sample_labels": strings[:12],
    }


def decode_map(data: bytes) -> dict:
    if len(data) < 24:
        raise ValueError(f"truncated .MAP ({len(data)} B)")
    w = struct.unpack_from("<8H", data, 0)
    # Extract region/country labels embedded in the map file
    names = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[A-Z][A-Za-z .\-]{2,32}", data)
    ]
    uniq_names = list(dict.fromkeys(names))
    return {
        "format": "GEM_GRAPH_MAP",
        "size": len(data),
        "header_words": list(w),
        "region_label_count": len(uniq_names),
        "sample_regions": uniq_names[:16],
    }


def decode_wks(data: bytes) -> dict:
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
        payload = data[pos + 4:pos + 4 + rlen]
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


def decode_wch(data: bytes) -> dict:
    if len(data) < 16:
        raise ValueError(f"truncated .WCH ({len(data)} B)")
    # WordChart begins with u16 directory/offset words
    w = struct.unpack_from("<8H", data, 0)
    strings = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[ -~]{4,80}", data)
    ]
    return {
        "format": "GEM_WORDCHART_WCH",
        "size": len(data),
        "header_words": list(w),
        "text_run_count": len(strings),
        "sample_text": strings[:12],
    }


def decode_wid(data: bytes) -> dict:
    if len(data) < 64:
        raise ValueError(f"truncated .WID ({len(data)} B)")
    hdr = struct.unpack_from("<8H", data, 0)
    # Extract device/typeface names inside width table
    names = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[A-Za-z][A-Za-z0-9 \-_/]{3,32}", data)
    ]
    uniq = list(dict.fromkeys(names))
    return {
        "format": "GEM_DTP_WID",
        "size": len(data),
        "header_words": list(hdr),
        "declared_size_field": struct.unpack_from("<I", data, 4)[0],
        "table_names": uniq[:16],
    }


def decode_gwd_or_stl(data: bytes, fmt_name: str) -> dict:
    if len(data) < 16:
        raise ValueError(f"truncated {fmt_name} ({len(data)} B)")
    sig_lo, sig_hi, payload_len = struct.unpack_from("<HHI", data, 0)
    if sig_lo != 0x0004 or sig_hi != 0x0101:
        raise ValueError(f"unexpected {fmt_name} signature {sig_lo:#06x} {sig_hi:#06x}")
    strings = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[ -~]{4,64}", data[8:])
    ]
    return {
        "format": fmt_name,
        "size": len(data),
        "signature": f"{sig_lo:04x}:{sig_hi:04x}",
        "declared_body_bytes": payload_len,
        "matches_size_minus_8": (payload_len == len(data) - 8),
        "embedded_strings": strings[:12],
    }


def decode_1stword(data: bytes) -> dict:
    if not data or data[0] != 0x1F:
        raise ValueError("not a GEM 1st Word Plus document (expected 0x1F ruler prefix)")
    # Count 0x1F ruler/format lines and 0x1B/0x1E attribute escapes
    lines = data.split(b"\r\n")
    rulers = [ln[1:].decode("ascii", "replace") for ln in lines if ln.startswith(b"\x1f")]
    esc_count = data.count(b"\x1b")
    soft_spaces = data.count(b"\x1e")
    plain_lines = [
        re.sub(r"[\x00-\x1f]", "", ln.decode("ascii", "replace")).strip()
        for ln in lines if not ln.startswith(b"\x1f")
    ]
    plain_lines = [ln for ln in plain_lines if ln]
    return {
        "format": "GEM_1STWORD_DOC",
        "size": len(data),
        "ruler_count": len(rulers),
        "first_ruler": rulers[0][:64] if rulers else "",
        "esc_attribute_codes": esc_count,
        "soft_space_codes": soft_spaces,
        "text_line_count": len(plain_lines),
        "sample_lines": plain_lines[:6],
    }


def decode_desktop_inf(data: bytes) -> dict:
    text = data.decode("ascii", "replace")
    tags = collections.Counter()
    windows = 0
    apps = []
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


def decode_atm(data: bytes) -> dict:
    text = data.decode("ascii", "replace")
    entries = []
    for ln in text.splitlines():
        parts = ln.strip().split()
        if len(parts) >= 2:
            entries.append((parts[0], parts[1]))
    return {
        "format": "GEM_PRINTER_ATM",
        "size": len(data),
        "mapping_count": len(entries),
        "sample_mappings": entries[:8],
    }


def decode_postscript_pre(data: bytes) -> dict:
    text = data.decode("ascii", "replace")
    comments = [ln.strip() for ln in text.splitlines() if ln.startswith("%")][:10]
    return {
        "format": "POSTSCRIPT_PRE",
        "size": len(data),
        "line_count": len(text.splitlines()),
        "header_comments": comments,
    }


def decode_publishr_msg(data: bytes) -> dict:
    if len(data) < 4:
        raise ValueError("truncated publishr.msg")
    first_off = struct.unpack_from("<H", data, 0)[0]
    count = first_off // 2
    offs = list(struct.unpack_from(f"<{count}H", data, 0))
    msgs = []
    for i, o in enumerate(offs):
        end = offs[i + 1] if i + 1 < len(offs) else len(data)
        if o < len(data):
            txt = data[o:end].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
            msgs.append(txt)
    return {
        "format": "GEM_PUBLISHR_MSG",
        "size": len(data),
        "message_count": count,
        "sample_messages": msgs[:10],
    }


def decode_misc_config(data: bytes, fmt_name: str) -> dict:
    text = data.decode("ascii", "replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return {
        "format": fmt_name,
        "size": len(data),
        "line_count": len(lines),
        "sample_lines": lines[:10],
    }
