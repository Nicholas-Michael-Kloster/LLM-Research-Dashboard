#!/usr/bin/env python3
"""Deterministic HELIOS collider, MERIDIAN detector, and FLINT readout models."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

PT_CONSTANT = 0.299792458
FRAME_BYTES = 16
DESCRIPTOR_RECORDS = 16
LAYERS = (
    {"name": "Pixel 1", "subsystem": "Pixel", "radius_m": 0.05},
    {"name": "Pixel 2", "subsystem": "Pixel", "radius_m": 0.12},
    {"name": "Strip 1", "subsystem": "Strips", "radius_m": 0.30},
    {"name": "Strip 2", "subsystem": "Strips", "radius_m": 0.55},
    {"name": "Strip 3", "subsystem": "Strips", "radius_m": 0.85},
    {"name": "EM calorimeter", "subsystem": "EM", "radius_m": 1.35},
    {"name": "Hadronic calorimeter", "subsystem": "HAD", "radius_m": 2.00},
    {"name": "Muon spectrometer", "subsystem": "Muon", "radius_m": 2.80},
)
PARTICLE_TYPES = (
    {"type": "photon", "charge": 0, "mass_gev": 0.0, "stop_radius_m": 1.35},
    {"type": "electron", "charge": -1, "mass_gev": 0.000511, "stop_radius_m": 1.35},
    {"type": "muon", "charge": -1, "mass_gev": 0.105658, "stop_radius_m": 2.80},
    {"type": "pion", "charge": 1, "mass_gev": 0.139570, "stop_radius_m": 2.00},
    {"type": "proton", "charge": 1, "mass_gev": 0.938272, "stop_radius_m": 2.00},
    {"type": "photon", "charge": 0, "mass_gev": 0.0, "stop_radius_m": 1.35},
)
BLUEPRINTS = (
    "01-documentation/docs/tim/TIM3C_Clock_Flow.pdf",
    "01-documentation/docs/FELIX_Phase2_firmware_specs.pdf",
    "01-documentation/docs/ITk_Strips_Readout_20120508.ppt",
    "06-hardware-and-mechanical/asic/abc130/ABC130_DRIVER_SCH_13-09-09.pdf",
    "03-hdl-and-source/source/wupper/documentation/wupper.pdf",
    "03-hdl-and-source/source/wupper/documentation/figures/Endless_DMA_diagram.pdf",
)
ASSUMPTIONS = (
    "Final-state particles are sampled independently; this is not a quantum-field-theory collision or parton-shower model.",
    "Crossing labels use nominal 25 ns spacing and do not model RF cavities, beam dynamics, collective effects, or machine latency.",
    "Charged tracks use constant transverse momentum in a uniform axial magnetic field; energy loss and multiple scattering are absent.",
    "MERIDIAN uses our cylindrical layers and stopping rules, not ATLAS engineering geometry or calibrated detector responses.",
    "ADC values and channel numbers are synthetic and uncalibrated.",
    "FLINT frames and descriptors are logical records, not binary-compatible FELIX, Wupper, or ATLAS data formats.",
    "Backpressure is deterministic. Deferred records remain visible in the exported event but are not re-queued by the runtime.",
)


def default_config() -> dict:
    return {
        "seed": 20261106,
        "beam_energy_gev": 6800.0,
        "bunches": 4,
        "field_t": 2.0,
        "beta_star_m": 0.6,
        "channels": 24,
        "buffer_kib": 64,
        "muon_pt_threshold_gev": 10.0,
        "sum_pt_threshold_gev": 80.0,
    }


def validate_config(config: dict) -> dict:
    merged = {**default_config(), **config}
    rules = {
        "seed": (0, 0xFFFFFFFF),
        "beam_energy_gev": (1, 14000),
        "bunches": (1, 2800),
        "field_t": (0.1, 8.0),
        "beta_star_m": (0.05, 20.0),
        "channels": (1, 24),
        "buffer_kib": (0.001, 1024 * 1024),
        "muon_pt_threshold_gev": (0.01, 10000),
        "sum_pt_threshold_gev": (0.01, 100000),
    }
    for name, (minimum, maximum) in rules.items():
        value = merged[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
    for name in ("seed", "bunches", "channels"):
        if not float(merged[name]).is_integer():
            raise ValueError(f"{name} must be an integer")
        merged[name] = int(merged[name])
    return merged


def mix_seed(seed: int, crossing: int) -> int:
    return (seed ^ (((crossing + 1) * 0x9E3779B9) & 0xFFFFFFFF)) & 0xFFFFFFFF


class Mulberry32:
    def __init__(self, seed: int):
        self.state = seed & 0xFFFFFFFF

    def random(self) -> float:
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        value = self.state
        value = ((value ^ (value >> 15)) * (value | 1)) & 0xFFFFFFFF
        value = (value ^ (value + (((value ^ (value >> 7)) * (value | 61)) & 0xFFFFFFFF))) & 0xFFFFFFFF
        return ((value ^ (value >> 14)) & 0xFFFFFFFF) / 4294967296.0


def track_point(particle: dict, distance: float) -> tuple[float, float]:
    phi = particle["phi"]
    if particle["charge"] == 0:
        return distance * math.cos(phi), distance * math.sin(phi)
    radius = particle["radius"]
    charge = particle["charge"]
    center_x = charge * radius * math.sin(phi)
    center_y = -charge * radius * math.cos(phi)
    start_angle = math.atan2(-center_y, -center_x)
    angle = start_angle - charge * distance / radius
    return center_x + radius * math.cos(angle), center_y + radius * math.sin(angle)


def interpolate_point(particle: dict, first: tuple[float, float], second: tuple[float, float], first_distance: float, second_distance: float, radius: float) -> tuple[float, float]:
    first_radius = math.hypot(*first)
    second_radius = math.hypot(*second)
    denominator = second_radius - first_radius
    fraction = 0.0 if abs(denominator) < 1e-15 else (radius - first_radius) / denominator
    fraction = max(0.0, min(1.0, fraction))
    distance = first_distance + (second_distance - first_distance) * fraction
    return track_point(particle, distance)


def build_track(particle: dict, particle_index: int) -> tuple[list[dict], list[list[float]]]:
    stop_radius = particle["stop_radius_m"]
    if particle["charge"] == 0:
        maximum_distance = stop_radius
    else:
        radius = particle["radius"]
        maximum_distance = 4.0 * math.pi * radius if radius < 2.0 else 4.0
    steps = 512
    previous = (0.0, 0.0)
    previous_distance = 0.0
    hits = []
    path = [[0.0, 0.0]]
    seen = set()
    for step in range(1, steps + 1):
        distance = maximum_distance * step / steps
        point = track_point(particle, distance)
        previous_radius = math.hypot(*previous)
        current_radius = math.hypot(*point)
        for layer_index, layer in enumerate(LAYERS):
            radius = layer["radius_m"]
            if layer_index in seen or radius > stop_radius:
                continue
            if (previous_radius <= radius <= current_radius) or (current_radius <= radius <= previous_radius):
                hit_point = interpolate_point(particle, previous, point, previous_distance, distance, radius)
                x, y = hit_point
                sector = int(((math.atan2(y, x) + 2.0 * math.pi) % (2.0 * math.pi)) / (2.0 * math.pi) * 256) & 0xFF
                adc = int((particle["pt"] * 1000.0 / (1.0 + layer_index * 0.125) + particle_index * 17) % 65536)
                channel = (layer_index * 8192 + sector * 16 + particle_index) & 0xFFFF
                hits.append({
                    "layer": layer["name"],
                    "subsystem": layer["subsystem"],
                    "radius_m": radius,
                    "x_m": round(x, 6),
                    "y_m": round(y, 6),
                    "sector": sector,
                    "channel": channel,
                    "adc": adc,
                })
                seen.add(layer_index)
        if (previous_radius <= stop_radius <= current_radius) or (current_radius <= stop_radius <= previous_radius):
            stop_point = interpolate_point(particle, previous, point, previous_distance, distance, stop_radius)
            path.append([round(stop_point[0], 6), round(stop_point[1], 6)])
            break
        if step % 8 == 0 or step == steps:
            path.append([round(point[0], 6), round(point[1], 6)])
        previous = point
        previous_distance = distance
    return hits, path


def build_readout(particles: list[dict], config: dict, crossing: int, trigger_accepted: bool, queue_before: int = 0) -> dict:
    capacity = int(config["buffer_kib"] * 1024)
    frames = []
    if trigger_accepted:
        for particle_index, particle in enumerate(particles):
            for hit in particle["hits"]:
                frames.append({
                    "sequence": len(frames),
                    "crossing": crossing,
                    "link": hit["channel"] % config["channels"],
                    "channel": hit["channel"],
                    "adc": hit["adc"],
                    "subsystem": hit["subsystem"],
                    "layer": hit["layer"],
                    "particle": particle_index,
                })
    frames.sort(key=lambda frame: (frame["link"], frame["sequence"]))
    descriptors = []
    active_links = sorted({frame["link"] for frame in frames})
    for link in active_links:
        link_frames = [frame for frame in frames if frame["link"] == link]
        for start in range(0, len(link_frames), DESCRIPTOR_RECORDS):
            chunk = link_frames[start:start + DESCRIPTOR_RECORDS]
            descriptors.append({
                "descriptor": len(descriptors),
                "link": link,
                "records": len(chunk),
                "length_bytes": len(chunk) * FRAME_BYTES,
                "first_sequence": chunk[0]["sequence"],
                "last_sequence": chunk[-1]["sequence"],
                "eof": start + DESCRIPTOR_RECORDS >= len(link_frames),
                "admitted": False,
                "offset_bytes": None,
            })
    admitted_bytes = 0
    accepted_records = 0
    blocked = False
    for descriptor in descriptors:
        if not blocked and queue_before + admitted_bytes + descriptor["length_bytes"] <= capacity:
            descriptor["admitted"] = True
            descriptor["offset_bytes"] = queue_before + admitted_bytes
            admitted_bytes += descriptor["length_bytes"]
            accepted_records += descriptor["records"]
        else:
            blocked = True
    deferred_records = len(frames) - accepted_records
    active_mask = 0
    for link in active_links:
        active_mask |= 1 << link
    return {
        "name": "FLINT",
        "trigger_accepted": trigger_accepted,
        "channels": config["channels"],
        "word_bytes": FRAME_BYTES,
        "descriptor_max_records": DESCRIPTOR_RECORDS,
        "frame_count": len(frames),
        "frames": frames,
        "descriptor_count": len(descriptors),
        "descriptors": descriptors,
        "active_links": active_links,
        "accepted_records": accepted_records,
        "deferred_records": deferred_records,
        "deferred_payload_retained_in_event": True,
        "queue_before_bytes": queue_before,
        "buffer_after_bytes": queue_before + admitted_bytes,
        "buffer_capacity_bytes": capacity,
        "backpressure": deferred_records > 0,
        "virtual_registers": {
            "TRIG_ACCEPT": int(trigger_accepted),
            "LINK_ACTIVE_LO": active_mask & 0xFFFFFFFF,
            "LINK_ACTIVE_HI": (active_mask >> 32) & 0xFFFFFFFF,
            "DMA_DESCR": len(descriptors),
            "DMA_BACKPRESSURE": int(deferred_records > 0),
            "BUFFER_USED": queue_before + admitted_bytes,
        },
    }


def generate_event(config: dict | None = None, crossing: int = 0, queue_before: int = 0) -> dict:
    config = validate_config(config or {})
    if isinstance(crossing, bool) or not isinstance(crossing, int) or crossing < 0:
        raise ValueError("crossing must be a nonnegative integer")
    if isinstance(queue_before, bool) or not isinstance(queue_before, int) or not 0 <= queue_before <= int(config["buffer_kib"] * 1024):
        raise ValueError("queue_before must be within the FLINT buffer capacity")
    random = Mulberry32(mix_seed(config["seed"], crossing))
    particles = []
    raw_kinematics = []
    particle_count = 4 + int(random.random() * 5.0)
    for index in range(particle_count):
        definition = dict(PARTICLE_TYPES[int(random.random() * len(PARTICLE_TYPES))])
        if definition["type"] in {"muon", "pion"}:
            definition["charge"] = 1 if random.random() >= 0.5 else -1
        pt = 0.5 + 119.5 * random.random() ** 2
        eta = -2.5 + 5.0 * random.random()
        phi = 2.0 * math.pi * random.random()
        energy = math.sqrt((pt * math.cosh(eta)) ** 2 + definition["mass_gev"] ** 2)
        theta = 2.0 * math.atan(math.exp(-eta))
        radius = None if definition["charge"] == 0 else pt / (PT_CONSTANT * config["field_t"])
        internal = {
            "charge": definition["charge"],
            "phi": phi,
            "pt": pt,
            "radius": radius,
            "stop_radius_m": definition["stop_radius_m"],
        }
        hits, path = build_track(internal, index)
        particle = {
            "id": f"P{index:02d}",
            "type": definition["type"],
            "charge": definition["charge"],
            "mass_gev": definition["mass_gev"],
            "pt_gev": round(pt, 6),
            "eta": round(eta, 6),
            "phi_rad": round(phi, 6),
            "theta_rad": round(theta, 6),
            "energy_gev": round(energy, 6),
            "transverse_radius_m": None if radius is None else round(radius, 6),
            "stop_radius_m": definition["stop_radius_m"],
            "path": path,
            "hits": hits,
        }
        particles.append(particle)
        raw_kinematics.append((definition["type"], pt, phi))
    scalar_pt = sum(item[1] for item in raw_kinematics)
    balance_x = sum(item[1] * math.cos(item[2]) for item in raw_kinematics)
    balance_y = sum(item[1] * math.sin(item[2]) for item in raw_kinematics)
    vector_balance = math.hypot(balance_x, balance_y)
    reasons = []
    if any(item[0] == "muon" and item[1] >= config["muon_pt_threshold_gev"] for item in raw_kinematics):
        reasons.append("MUON_PT")
    if any(item[0] in {"photon", "electron"} and item[1] >= 30.0 for item in raw_kinematics):
        reasons.append("EM_PT")
    if scalar_pt >= config["sum_pt_threshold_gev"]:
        reasons.append("SUM_PT")
    hits_by_layer = {layer["name"]: 0 for layer in LAYERS}
    for particle in particles:
        for hit in particle["hits"]:
            hits_by_layer[hit["layer"]] += 1
    readout = build_readout(particles, config, crossing, bool(reasons), queue_before)
    return {
        "schema": "cern-gem-console/helios-event-v1",
        "nature": "Synthetic HELIOS/MERIDIAN/FLINT event; not CERN operational data",
        "event_id": f"HEL-{config['seed']:08X}-{crossing:06d}",
        "seed": config["seed"],
        "random_seed": mix_seed(config["seed"], crossing),
        "crossing": crossing,
        "crossing_time_ns": crossing * 25,
        "machine": {
            "name": "HELIOS",
            "beam_energy_gev": config["beam_energy_gev"],
            "sqrt_s_gev": 2.0 * config["beam_energy_gev"],
            "bunches_per_beam": config["bunches"],
            "beta_star_m": config["beta_star_m"],
        },
        "detector": {
            "name": "MERIDIAN",
            "field_t": config["field_t"],
            "particle_count": particle_count,
            "hit_count": sum(len(particle["hits"]) for particle in particles),
            "hits_by_layer": hits_by_layer,
            "scalar_pt_gev": round(scalar_pt, 6),
            "vector_pt_balance_gev": round(vector_balance, 6),
        },
        "trigger": {
            "accepted": bool(reasons),
            "reasons": reasons,
            "muon_pt_threshold_gev": config["muon_pt_threshold_gev"],
            "em_pt_threshold_gev": 30.0,
            "sum_pt_threshold_gev": config["sum_pt_threshold_gev"],
        },
        "particles": particles,
        "readout": readout,
        "blueprint_references": list(BLUEPRINTS),
        "assumptions": list(ASSUMPTIONS),
    }


def event_digest(event: dict) -> str:
    payload = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def reference_events() -> dict:
    config = default_config()
    first = generate_event(config, 0, 0)
    second = generate_event(config, 1, first["readout"]["buffer_after_bytes"])
    constrained = dict(config, buffer_kib=0.25)
    backpressure = generate_event(constrained, 0, 0)
    return {
        "schema": "cern-gem-console/helios-reference-v1",
        "config": config,
        "events": [
            {"sha256": event_digest(first), "event": first},
            {"sha256": event_digest(second), "event": second},
        ],
        "backpressure": {"sha256": event_digest(backpressure), "event": backpressure},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--crossing", type=int, default=0)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    if args.output:
        value = reference_events()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Wrote HELIOS reference events to {args.output}")
    else:
        config = default_config()
        if args.seed is not None:
            config["seed"] = args.seed
        event = generate_event(config, args.crossing)
        print(json.dumps({"sha256": event_digest(event), "event": event}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
