"""Logical protocol models transcribed from the CERN LCB and STAR/Flink HDL."""

from __future__ import annotations

from typing import Iterable

LCB_DATA_TO_8B = (
    0x59, 0x71, 0x72, 0xC3, 0x65, 0xC5, 0xC6, 0x87,
    0x69, 0xC9, 0xCA, 0x8B, 0xCC, 0x8D, 0x8E, 0x4B,
    0x53, 0xD1, 0xD2, 0x93, 0xD4, 0x95, 0x96, 0x17,
    0xD8, 0x99, 0x9A, 0x1B, 0x9C, 0x1D, 0x1E, 0x5C,
    0x63, 0xE1, 0xE2, 0xA3, 0xE4, 0xA5, 0xA6, 0x27,
    0xE8, 0xA9, 0xAA, 0x2B, 0xAC, 0x2D, 0x2E, 0x6C,
    0x74, 0xB1, 0xB2, 0x33, 0xB4, 0x35, 0x36, 0x56,
    0xB8, 0x39, 0x3A, 0x5A, 0x3C, 0x4D, 0x4E, 0x66,
)
LCB_CONTROL_TO_8B = (0x47, 0x55, 0x78, 0x6A)
LCB_8B_TO_DATA = {value: index for index, value in enumerate(LCB_DATA_TO_8B)}
LCB_8B_TO_CONTROL = {value: index for index, value in enumerate(LCB_CONTROL_TO_8B)}

STAR_SYMBOLS = {
    0x1: ("IDLE", "idle", None),
    0x2: ("BCR", "bcr", None),
    0x3: ("LS", "ls", None),
    0x4: ("BCRLS", "bcr_ls", None),
    0x5: ("PR", "pr", None),
    0x6: ("LP", "lp", None),
    0x7: ("DATA7", "data", 7),
    0x8: ("DATA0", "data", 0),
    0x9: ("DATA1", "data", 1),
    0xA: ("DATA2", "data", 2),
    0xB: ("DATA3", "data", 3),
    0xC: ("DATA4", "data", 4),
    0xD: ("DATA5", "data", 5),
    0xE: ("DATA6", "data", 6),
}

LCB_SOURCE = "sims/lcb/downlink/lcb_decoder.vhd"
STAR_SOURCE = "sims/star_flink/readout130/star_flink_decoder.vhd"


def _integer(value: int | str, maximum: int, label: str) -> int:
    if isinstance(value, str):
        text = value.strip().replace("_", "")
        try:
            result = int(text, 16 if text.lower().startswith("0x") else 16)
        except ValueError as exc:
            raise ValueError(f"{label} must be hexadecimal") from exc
    elif isinstance(value, int) and not isinstance(value, bool):
        result = value
    else:
        raise TypeError(f"{label} must be an integer or hexadecimal string")
    if not 0 <= result <= maximum:
        raise ValueError(f"{label} must be between 0 and {maximum}")
    return result


def lcb_byte(value: int | str) -> int:
    return _integer(value, 0xFF, "LCB symbol")


def star_nibble(value: int | str) -> int:
    return _integer(value, 0x0F, "STAR/Flink symbol")


def decode_lcb_symbol(value: int | str) -> dict:
    raw = lcb_byte(value)
    if raw in LCB_8B_TO_DATA:
        data = LCB_8B_TO_DATA[raw]
        return {
            "raw": raw,
            "hex": f"{raw:02X}",
            "kind": "data",
            "value": data,
            "label": f"D{data:02d}",
            "error": False,
        }
    if raw in LCB_8B_TO_CONTROL:
        control = LCB_8B_TO_CONTROL[raw]
        return {
            "raw": raw,
            "hex": f"{raw:02X}",
            "kind": "control",
            "control": control,
            "value": None,
            "label": f"K{control}",
            "error": False,
        }
    return {
        "raw": raw,
        "hex": f"{raw:02X}",
        "kind": "invalid",
        "value": None,
        "label": "INVALID",
        "error": True,
    }


def encode_lcb(value: int, control: bool = False) -> int:
    maximum = 3 if control else 63
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= maximum:
        raise ValueError(f"LCB value must be between 0 and {maximum}")
    table = LCB_CONTROL_TO_8B if control else LCB_DATA_TO_8B
    return table[value]


def decode_lcb_frame(first: int | str, second: int | str, hcc_id: int = 5, asic: str = "ABC") -> dict:
    if not 0 <= hcc_id <= 30:
        raise ValueError("hcc_id must be between 0 and 30; 31 is the broadcast address")
    asic = asic.upper()
    if asic not in {"ABC", "HCC"}:
        raise ValueError("asic must be ABC or HCC")
    left = decode_lcb_symbol(first)
    right = decode_lcb_symbol(second)
    result = {
        "protocol": "LCB 8b/6b",
        "asic": asic,
        "hcc_id": hcc_id,
        "symbols": [left, right],
        "status": "observation",
        "events": [],
        "errors": [],
        "tag": None,
        "bcr": False,
        "l0a_map": 0,
        "logical_model": True,
    }
    if left["error"] or right["error"]:
        result["status"] = "decode-error"
        result["errors"] = [f"Invalid symbol {item['hex']}" for item in (left, right) if item["error"]]
        return result
    if left["kind"] == "control":
        control = left["control"]
        if control in (0, 1):
            if {left["raw"], right["raw"]} == {LCB_CONTROL_TO_8B[0], LCB_CONTROL_TO_8B[1]}:
                result["status"] = "idle"
                result["events"].append({"type": "idle", "label": "K0/K1 idle frame"})
            else:
                result["status"] = "control"
                result["events"].append({"type": "control", "label": f"{left['label']} followed by {right['label']}"})
            return result
        if right["kind"] != "data":
            result["status"] = "frame-error"
            result["errors"].append(f"{left['label']} requires a data symbol in the frame position")
            return result
        value = right["value"]
        if control == 2:
            if asic == "ABC":
                accepted = not bool(value & 0x20)
                destination = None
            else:
                destination = value & 0x1F
                accepted = destination in (hcc_id, 31)
            result["status"] = "command-start" if accepted else "command-ignored"
            result["command"] = {
                "accepted": accepted,
                "destination": destination,
                "broadcast": destination == 31 if destination is not None else False,
                "ignore_field": bool(value & 0x20),
            }
            result["events"].append({
                "type": "command",
                "label": f"{asic} command {'accepted' if accepted else 'ignored'}",
                "accepted": accepted,
            })
            return result
        result["status"] = "fast-command"
        result["fast_command"] = {
            "data": value & 0x0F,
            "bunch_counter": (value >> 4) & 0x03,
            "command_done": (value & 0x0F) == 1,
        }
        result["events"].append({"type": "fast-command", "label": f"Fast command {value & 0x0F:X}"})
        return result

    value = left["value"]
    result["bcr"] = bool(value & 0x20)
    result["l0a_map"] = (value >> 1) & 0x0F
    if right["kind"] == "data":
        result["tag"] = ((value & 1) << 6) | right["value"]
    else:
        result["errors"].append("Tag low bits require a data symbol; the tag is not marked valid")
    if result["bcr"]:
        result["events"].append({"type": "bcr", "label": "Bunch-counter reset"})
    if result["l0a_map"]:
        result["events"].append({
            "type": "l0a",
            "label": f"L0A map {result['l0a_map']:04b}",
            "map": result["l0a_map"],
            "tag": result["tag"],
        })
    if (value >> 1) == 0:
        result["status"] = "register-command"
        result["events"].append({
            "type": "register-command",
            "label": "Command/register field",
            "value": value,
        })
    elif not result["events"]:
        result["status"] = "tag" if result["tag"] is not None else "data"
        result["events"].append({"type": "tag", "label": f"Tag field {result['tag']}"})
    else:
        result["status"] = "timing"
    return result


def decode_lcb_stream(pairs: Iterable[tuple[int | str, int | str]], hcc_id: int = 5, asic: str = "ABC") -> list[dict]:
    return [
        {"index": index, **decode_lcb_frame(first, second, hcc_id=hcc_id, asic=asic)}
        for index, (first, second) in enumerate(pairs)
    ]


def decode_star_symbol(value: int | str) -> dict:
    raw = star_nibble(value)
    if raw not in STAR_SYMBOLS:
        return {
            "raw": raw,
            "hex": f"{raw:X}",
            "kind": "invalid",
            "label": "INVALID",
            "data": None,
            "error": True,
        }
    label, kind, data = STAR_SYMBOLS[raw]
    return {"raw": raw, "hex": f"{raw:X}", "kind": kind, "label": label, "data": data, "error": False}


def encode_star_data(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 7:
        raise ValueError("STAR/Flink data must be between 0 and 7")
    return 0x7 if value == 7 else 0x8 + value


def encode_star_l0id(identifier: int, mode: str = "PR") -> list[int]:
    if not isinstance(identifier, int) or isinstance(identifier, bool) or not 0 <= identifier <= 0xFF:
        raise ValueError("L0ID must be between 0 and 255")
    mode = mode.upper()
    if mode not in {"PR", "LP"}:
        raise ValueError("mode must be PR or LP")
    prefix = 0x5 if mode == "PR" else 0x6
    return [
        prefix,
        encode_star_data((identifier >> 6) & 0x03),
        encode_star_data((identifier >> 3) & 0x07),
        encode_star_data(identifier & 0x07),
    ]


def decode_star_stream(values: Iterable[int | str]) -> list[dict]:
    count = 0
    mode = None
    identifier = 0
    records = []
    for index, value in enumerate(values):
        symbol = decode_star_symbol(value)
        record = {
            "index": index,
            "protocol": "STAR/Flink",
            "symbol": symbol,
            "mode": mode,
            "l0id": identifier,
            "valid": False,
            "bcr": False,
            "ls": False,
            "idle": False,
            "error": symbol["error"],
        }
        kind = symbol["kind"]
        if kind == "invalid":
            pass
        elif kind == "idle":
            record["idle"] = True
        elif kind in {"bcr", "bcr_ls"}:
            record["bcr"] = True
            record["ls"] = kind == "bcr_ls"
        elif kind == "ls":
            record["ls"] = True
        elif kind in {"pr", "lp"}:
            mode = kind.upper()
            count = 0
            record["mode"] = mode
        elif kind == "data":
            data = symbol["data"]
            if count == 0:
                identifier = (identifier & 0x3F) | ((data & 0x03) << 6)
            elif count == 1:
                identifier = (identifier & 0xC7) | (data << 3)
            elif count == 2:
                identifier = (identifier & 0xF8) | data
                record["valid"] = mode is not None
            count = (count + 1) & 0x03
        record["mode"] = mode
        record["l0id"] = identifier
        record["symbol_count"] = count
        records.append(record)
    return records


def demonstrations() -> dict:
    nominal_pairs = [
        (encode_lcb(0, True), encode_lcb(1, True)),
        (encode_lcb(0x02), encode_lcb(0x2A)),
        (encode_lcb(0x21), encode_lcb(0x15)),
        (encode_lcb(2, True), encode_lcb(0x05)),
        (encode_lcb(3, True), encode_lcb(0x04)),
        (encode_lcb(0x04), encode_lcb(0x2B)),
    ]
    recovery_pairs = [
        (encode_lcb(0x02), encode_lcb(0x11)),
        (0x00, encode_lcb(0x12)),
        (0xFF, 0x00),
        (encode_lcb(2, True), encode_lcb(0x20)),
        (encode_lcb(0, True), encode_lcb(1, True)),
        (encode_lcb(0x06), encode_lcb(0x13)),
    ]
    star_identifier = [0x1, 0x2, *encode_star_l0id(0xA5, "PR"), 0x1, 0x0, 0x1, *encode_star_l0id(0x5A, "LP")]
    return {
        "lcb-nominal": {
            "title": "LCB timing and command observation",
            "protocol": "LCB",
            "nature": "Synthetic HDL-derived demonstration; not a detector capture",
            "pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in nominal_pairs],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "lcb-recovery": {
            "title": "LCB invalid-symbol and ignored-command study",
            "protocol": "LCB",
            "nature": "Synthetic fault injection; errors are deliberate, not hardware measurements",
            "pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in recovery_pairs],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "star-identifiers": {
            "title": "STAR/Flink PR and LP identifier assembly",
            "protocol": "STAR",
            "nature": "Synthetic HDL-derived demonstration with one deliberate invalid nibble",
            "symbols": [f"{value:X}" for value in star_identifier],
        },
    }
