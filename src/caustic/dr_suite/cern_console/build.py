#!/usr/bin/env python3
"""Build compact, deterministic CERN console indexes without changing the corpus."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import html
import json
import os
from pathlib import Path
import re

from protocols import LCB_CONTROL_TO_8B, LCB_DATA_TO_8B, STAR_SYMBOLS, demonstrations

APP_ROOT = Path(__file__).resolve().parent
DEFAULT_CERN = Path("/media/cowboy/research/CERN/Boutique")
GALLERY = Path("10-accessible/galleries/document-images")
FELIX = Path("02-firmware/fw/felix")

COMPLEXITY_NAMES = {
    1: "foundational",
    2: "subsystem",
    3: "integrated",
    4: "cross-domain",
}
NOVELTY_NAMES = {
    1: "established-reference",
    2: "specialized-advance",
    3: "platform-integration",
    4: "exploratory-research",
}
PURPOSE_COLORS = {
    "clock-timing": "Amber",
    "detector-readout": "Cyan",
    "pcie-dma": "Cyan",
    "detector-asic": "Violet",
    "firmware-logic": "Green",
    "validation": "Blue",
    "analysis-evidence": "Rose",
    "hardware-design": "Slate",
    "reference-guide": "Slate",
}
CATEGORY_NAMES = {
    "01-documentation": "Documentation",
    "02-firmware": "Firmware",
    "03-hdl-and-source": "HDL and source",
    "04-software": "Software",
    "05-simulation-and-test": "Simulation and test",
    "06-hardware-and-mechanical": "Hardware and mechanical",
    "07-analysis-and-findings": "Analysis and findings",
    "08-data-and-captures": "Data and captures",
    "09-strips-reference": "Strips reference",
}
TOPIC_RULES = (
    ("FELIX", ("felix", "flx712", "flx182", "flx155")),
    ("TIM", ("/tim/", "tim3", "ttcrx", "ttcrq", "fftv")),
    ("LCB", ("/lcb/", "lcb_", "lcbts")),
    ("STAR/Flink", ("star_flink", "flink")),
    ("Wupper", ("wupper",)),
    ("Register maps", ("regmap", "register map", "registers-")),
    ("ftools", ("ftools",)),
    ("TTC", ("/ttc", "ttc_", "ttcr")),
    ("ABC/HCC", ("abc130", "abcn", "/abc/", "hcc", "abc_star")),
    ("SCT/Pixel", ("/sct", "sct_", "pixel", "/rod", "rodc", "boc")),
    ("ALICE", ("alice",)),
    ("ITk", ("itk",)),
    ("DMA/PCIe", ("pcie", "pci express", "dma", "xdma")),
    ("Simulation", ("testbench", "/sims/", "simulation", "_tb", "fftv_results")),
    ("Documentation", ("documentation", "/docs/", "edms")),
)

FELIX_PATTERN = re.compile(
    r"^(?P<card>FLX\d+)_(?P<target>[^_]+)_(?P<channels>\d+)CH_"
    r"(?P<clock>[^_]+)_GIT_(?P<branch>.+)_rm-(?P<release>\d+\.\d+)_"
    r"(?P<build>\d+)_(?P<date>\d{6})_(?P<time>\d{4}|\d{2}_\d{2})"
    r"(?:-\d+)?(?:_debug_nets)?\.(?P<extension>bit|mcs|pdi|tar\.gz|ltx)$"
)


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def atomic_json(path: Path, value: object, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(
            value,
            stream,
            ensure_ascii=False,
            sort_keys=True,
            indent=2 if pretty else None,
            separators=None if pretty else (",", ":"),
        )
        stream.write("\n")
    os.replace(temporary, path)


def contained(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"Inventory path escapes CERN root: {relative}")
    return candidate


def topics_for(path: str, what: str, why: str) -> list[str]:
    haystack = f"{path} {what} {why}".lower()
    padded = f"/{haystack}"
    topics = [name for name, needles in TOPIC_RULES if any(needle in padded for needle in needles)]
    return topics or ["General reference"]


def heuristic_classification(path: str, category: str, extension: str, topics: list[str]) -> dict:
    lower = path.lower()
    if any(term in lower for term in ("zoe-felix", "felix_phase", "hsio", "end-to-end", "reverse-engineer")):
        complexity = 4
    elif "FELIX" in topics and any(term in lower for term in ("spec", "system", "phase2", "firmware", "driver")):
        complexity = 4
    elif any(topic in topics for topic in ("LCB", "STAR/Flink", "TIM", "Wupper", "Register maps", "ftools", "TTC", "SCT/Pixel", "DMA/PCIe")):
        complexity = 3
    elif category in {"02-firmware", "03-hdl-and-source", "04-software", "05-simulation-and-test", "06-hardware-and-mechanical"}:
        complexity = 2
    else:
        complexity = 1

    if category == "07-analysis-and-findings" and any(term in lower for term in ("zoe", "reverse", "re-", "experiment")):
        novelty = 4
    elif any(topic in topics for topic in ("FELIX", "Wupper", "Register maps", "ITk")) or "phase2" in lower:
        novelty = 3
    elif any(topic in topics for topic in ("LCB", "STAR/Flink", "TIM", "ABC/HCC", "SCT/Pixel", "TTC")):
        novelty = 2
    else:
        novelty = 1

    if any(topic in topics for topic in ("FELIX", "Wupper", "DMA/PCIe")):
        purpose = "pcie-dma" if any(topic in topics for topic in ("Wupper", "DMA/PCIe")) else "detector-readout"
    elif any(topic in topics for topic in ("LCB", "STAR/Flink", "ABC/HCC")):
        purpose = "detector-asic"
    elif any(topic in topics for topic in ("TIM", "TTC")) or any(term in lower for term in ("clock", "timing", "trigger", "busy", "jitter", "latency")):
        purpose = "clock-timing"
    elif "Simulation" in topics or extension in {".do", ".tcl"}:
        purpose = "validation"
    elif category == "07-analysis-and-findings":
        purpose = "analysis-evidence"
    elif category in {"02-firmware", "03-hdl-and-source", "04-software"} or extension in {".vhd", ".vhdl", ".v", ".c", ".h", ".cpp", ".py", ".yaml"}:
        purpose = "firmware-logic"
    elif category == "06-hardware-and-mechanical":
        purpose = "hardware-design"
    else:
        purpose = "reference-guide"
    return {
        "complexity": complexity,
        "complexity_name": COMPLEXITY_NAMES[complexity],
        "novelty": novelty,
        "novelty_name": NOVELTY_NAMES[novelty],
        "color": PURPOSE_COLORS[purpose],
        "purpose": purpose,
        "classification_origin": "deterministic path and metadata heuristic",
    }


def document_classification(document: dict) -> dict:
    return {
        "complexity": document["complexity"],
        "complexity_name": document["complexity_name"],
        "novelty": document["novelty"],
        "novelty_name": document["novelty_name"],
        "color": document["color"],
        "purpose": document["purpose"],
        "classification_origin": "document-gallery heuristic",
    }


def verify_hdl(root: Path) -> list[dict]:
    from html.parser import HTMLParser

    class TextExtractor(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.parts = []

        def handle_data(self, data: str) -> None:
            self.parts.append(data)

    sources = [
        "05-simulation-and-test/sims/lcb/downlink/lcb_decoder_vhdContentFrame0.htm",
        "05-simulation-and-test/sims/lcb/downlink/lcb_pkg_globals_vhdContentFrame0.htm",
        "05-simulation-and-test/sims/star_flink/readout130/pkg_star_flink_vhdContentFrame0.htm",
        "05-simulation-and-test/sims/star_flink/readout130/star_flink_decoder_vhdContentFrame0.htm",
    ]
    texts = {}
    metadata = []
    for relative in sources:
        path = contained(root, relative)
        raw = path.read_text(encoding="utf-8", errors="replace")
        extractor = TextExtractor()
        extractor.feed(raw)
        texts[relative] = "".join(extractor.parts)
        metadata.append({"path": relative, "sha256": digest(path)})
    decoder = texts[sources[0]]
    for value, encoded in enumerate(LCB_DATA_TO_8B):
        expected = f'when "{encoded:08b}" => dec_6b <= "{value:06b}";'
        if expected not in decoder:
            raise ValueError(f"LCB source does not contain expected mapping: {expected}")
    for control, encoded in enumerate(LCB_CONTROL_TO_8B):
        expected = f'when "{encoded:08b}" => dec_k({control}) <= \'1\';'
        if expected not in decoder:
            raise ValueError(f"LCB source does not contain expected control mapping: {expected}")
    star_package = texts[sources[2]]
    for encoded, (label, _kind, _data) in STAR_SYMBOLS.items():
        constant = {"IDLE": "sIDLE", "BCR": "sBCR", "BCRLS": "sBCRLS"}.get(label, "s" + label)
        if not re.search(rf"constant\s+{constant}\s*:.*x\"{encoded:x}\"", star_package, re.IGNORECASE):
            raise ValueError(f"STAR/Flink mapping differs from source for {label}")
    return metadata


def parse_felix(root: Path, entry_by_path: dict[str, str]) -> tuple[list[dict], list[dict]]:
    groups: dict[tuple, dict] = {}
    unrecognized = []
    directory = contained(root, str(FELIX))
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if not path.is_file():
            continue
        relative = path.resolve().relative_to(root).as_posix()
        entry_id = entry_by_path.get(relative)
        if entry_id is None:
            raise ValueError(f"FELIX artifact is absent from inventory: {relative}")
        match = FELIX_PATTERN.match(path.name)
        if not match:
            unrecognized.append({"entry_id": entry_id, "name": path.name, "path": relative})
            continue
        fields = match.groupdict()
        identity_fields = ("card", "target", "channels", "clock", "branch", "release", "build", "date")
        key = tuple(fields[name] for name in identity_fields)
        group = groups.setdefault(key, {
            "id": "F" + hashlib.sha256("\0".join(key).encode()).hexdigest()[:12],
            **{name: fields[name] for name in identity_fields},
            "channels": int(fields["channels"]),
            "build": int(fields["build"]),
            "variants": [],
            "artifacts": [],
        })
        group["artifacts"].append({
            "entry_id": entry_id,
            "name": path.name,
            "path": relative,
            "extension": fields["extension"],
            "time": fields["time"],
            "bytes": path.stat().st_size,
        })
        timestamp = f"{fields['date']}-{fields['time']}"
        if timestamp not in group["variants"]:
            group["variants"].append(timestamp)
    builds = sorted(groups.values(), key=lambda item: (item["date"], item["card"], item["target"], item["channels"], item["build"], item["branch"]))
    for group in builds:
        group["artifacts"].sort(key=lambda item: (item["time"], item["extension"], item["name"]))
        group["variants"].sort()
    return builds, unrecognized


def bridges() -> list[dict]:
    return [
        {
            "title": "Protocol observation ladder",
            "status": "working logical models",
            "complexity": 3,
            "parts": ["LCB", "STAR/Flink", "ABC/HCC"],
            "query": "LCB",
            "text": "Decode LCB symbols and assemble STAR/Flink identifiers independently. A common observation record exposes differences; it does not translate one wire protocol into the other.",
        },
        {
            "title": "Timing-aware readout study",
            "status": "research proposal",
            "complexity": 4,
            "parts": ["TIM", "FELIX", "Wupper", "Register maps"],
            "query": "TIM",
            "text": "Relate timing evidence to FELIX transport and Wupper DMA descriptors. Measurements, simulations, and assumptions must remain separate evidence types.",
        },
        {
            "title": "Guarded register observability",
            "status": "source map; no hardware calls",
            "complexity": 3,
            "parts": ["ftools", "Register maps", "Wupper"],
            "query": "ftools",
            "text": "Navigate register meanings beside the tools that access them. Observation and control remain distinct; this console executes neither and never writes registers.",
        },
        {
            "title": "One observation, several senses",
            "status": "working replay, export, and optional audio",
            "complexity": 4,
            "parts": ["Protocol models", "GEM VDI-style scope", "Evidence capsules"],
            "query": "simulation",
            "text": "The same logical events drive the scope, text journal, JSON capsule, and optional Web Audio tones. Sonification is an accessible representation, not detector sound or a health alarm.",
        },
        {
            "title": "Cross-experiment design review",
            "status": "research proposal",
            "complexity": 4,
            "parts": ["ALICE", "ATLAS", "SCT/Pixel"],
            "query": "ALICE",
            "text": "Compare command dispatch, reset behavior, and evidence boundaries without transferring a conclusion from one experiment or deployment to another.",
        },
        {
            "title": "Complexity-directed curriculum",
            "status": "working navigation",
            "complexity": 1,
            "parts": ["C1 foundations", "C2 subsystems", "C3 integrated chains", "C4 cross-domain research"],
            "query": "",
            "text": "Move from reference material to components, interacting mechanisms, and end-to-end research. Every level retains the same complete inventory and original evidence links.",
        },
    ]


def build(cern_root: Path, output: Path) -> dict:
    root = cern_root.expanduser().resolve()
    inventory_path = root / "11-catalogue/inventory.jsonl"
    gallery_path = root / GALLERY / "index.json"
    if not inventory_path.is_file() or not gallery_path.is_file():
        raise FileNotFoundError("Expected Boutique inventory.jsonl and document-images/index.json under the CERN root")

    gallery = json.loads(gallery_path.read_text(encoding="utf-8"))
    documents_by_path = {item["document"]: item for item in gallery["files"]}
    entries = []
    entry_by_path = {}
    with inventory_path.open(encoding="utf-8") as stream:
        for index, line in enumerate(stream, 1):
            row = json.loads(line)
            relative = row["boutique"]
            source = contained(root, relative)
            if row["kind"] == "file" and not source.is_file():
                raise FileNotFoundError(f"Missing corpus file: {relative}")
            if row["kind"] == "symlink" and not source.exists():
                raise FileNotFoundError(f"Missing corpus symlink target: {relative}")
            topics = topics_for(relative, row["what"], row["why"])
            document = documents_by_path.get(relative)
            classification = document_classification(document) if document else heuristic_classification(relative, row["category"], row["extension"], topics)
            entry_id = f"E{index:05d}"
            entry = {
                "id": entry_id,
                "path": relative,
                "original": row["original"],
                "name": Path(relative).name,
                "category": row["category"],
                "category_name": CATEGORY_NAMES[row["category"]],
                "extension": row["extension"],
                "kind": row["kind"],
                "readable_file": source.is_file(),
                "target": row.get("target"),
                "bytes": row["size"],
                "sha256": row.get("sha256"),
                "what": row["what"],
                "why": row["why"],
                "topics": topics,
                **classification,
                "has_preview": document is not None,
            }
            entries.append(entry)
            entry_by_path[relative] = entry_id

    documents = []
    for item in gallery["files"]:
        entry_id = entry_by_path.get(item["document"])
        if entry_id is None:
            raise ValueError(f"Preview document is absent from inventory: {item['document']}")
        preview_relative = (GALLERY / item["image"]).as_posix()
        preview_path = contained(root, preview_relative)
        actual_digest = digest(preview_path)
        if actual_digest != item["preview_sha256"]:
            raise ValueError(f"Preview digest mismatch: {preview_relative}")
        documents.append({
            "entry_id": entry_id,
            "title": Path(item["document"]).stem.replace("_", " "),
            "document": item["document"],
            "document_sha256": item["document_sha256"],
            "format": item["format"],
            "preview": preview_relative,
            "preview_sha256": item["preview_sha256"],
            "label": item["label"],
            "what": item["what"],
            "why": item["why"],
            **document_classification(item),
        })

    felix_builds, unrecognized = parse_felix(root, entry_by_path)
    protocol_sources = verify_hdl(root)
    protocol_data = {
        "lcb": {
            "data": {str(value): f"{encoded:02X}" for value, encoded in enumerate(LCB_DATA_TO_8B)},
            "control": {f"K{index}": f"{encoded:02X}" for index, encoded in enumerate(LCB_CONTROL_TO_8B)},
            "source": protocol_sources[0],
            "package": protocol_sources[1],
        },
        "star": {
            "symbols": {f"{encoded:X}": {"label": label, "kind": kind, "data": data} for encoded, (label, kind, data) in STAR_SYMBOLS.items()},
            "package": protocol_sources[2],
            "source": protocol_sources[3],
        },
    }
    source_digests = {
        "inventory": digest(inventory_path),
        "gallery": digest(gallery_path),
        "protocols": {item["path"]: item["sha256"] for item in protocol_sources},
    }
    build_identity = hashlib.sha256(json.dumps(source_digests, sort_keys=True).encode()).hexdigest()[:16]
    stats = {
        "entries": len(entries),
        "files": sum(item["kind"] == "file" for item in entries),
        "symlinks": sum(item["kind"] == "symlink" for item in entries),
        "bytes": sum(item["bytes"] for item in entries if item["kind"] == "file"),
        "documents": len(documents),
        "felix_builds": len(felix_builds),
        "felix_artifacts": sum(len(item["artifacts"]) for item in felix_builds),
        "felix_unrecognized": len(unrecognized),
        "complexity": dict(sorted(Counter(item["complexity"] for item in entries).items())),
        "document_complexity": gallery["distribution"]["complexity"],
        "novelty": dict(sorted(Counter(item["novelty"] for item in entries).items())),
        "purpose": dict(sorted(Counter(item["purpose"] for item in entries).items())),
        "category": dict(sorted(Counter(item["category_name"] for item in entries).items())),
        "topics": dict(sorted(Counter(topic for item in entries for topic in item["topics"]).items())),
    }
    catalog = {
        "schema": "cern-gem-console/catalog-v1",
        "build_id": build_identity,
        "title": "CERN GEM Console",
        "complexity_names": {str(key): value for key, value in COMPLEXITY_NAMES.items()},
        "novelty_names": {str(key): value for key, value in NOVELTY_NAMES.items()},
        "purpose_colors": PURPOSE_COLORS,
        "category_names": CATEGORY_NAMES,
        "stats": stats,
        "entries": entries,
        "documents": documents,
        "felix": {"builds": felix_builds, "unrecognized": unrecognized},
        "protocols": protocol_data,
        "scenarios": demonstrations(),
        "bridges": bridges(),
        "boundaries": [
            "Complexity and novelty are navigation heuristics, not quality, readiness, or health scores.",
            "Document classifications supplied by the gallery are preserved; other entries use explicit path/metadata heuristics.",
            "Previews are first-page images, not complete-document interpretations.",
            "Protocol demonstrations are logical models, not cycle-accurate simulations or detector captures.",
            "No hardware access, register writes, firmware flashing, driver loading, or autonomous actions are implemented.",
        ],
    }
    runtime = {
        "schema": "cern-gem-console/runtime-v1",
        "build_id": build_identity,
        "cern_root": str(root),
        "source_digests": source_digests,
        "catalog_sha256": None,
    }
    output.mkdir(parents=True, exist_ok=True)
    catalog_path = output / "catalog.json"
    atomic_json(catalog_path, catalog)
    runtime["catalog_sha256"] = digest(catalog_path)
    atomic_json(output / "runtime.json", runtime, pretty=True)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cern-root", type=Path, default=DEFAULT_CERN)
    parser.add_argument("--output", type=Path, default=APP_ROOT / "data")
    args = parser.parse_args()
    catalog = build(args.cern_root, args.output)
    stats = catalog["stats"]
    print(f"Built CERN GEM catalog {catalog['build_id']} at {args.output.resolve()}")
    print(f"{stats['entries']} entries; {stats['documents']} previews; {stats['felix_builds']} FELIX builds; {stats['felix_artifacts']} FELIX artifacts")
    print("Complexity:", stats["complexity"])


if __name__ == "__main__":
    main()
