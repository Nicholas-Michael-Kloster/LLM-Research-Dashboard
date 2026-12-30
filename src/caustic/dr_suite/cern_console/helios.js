"use strict";

const HELIOS_PT_CONSTANT = 0.299792458;
const HELIOS_FRAME_BYTES = 16;
const HELIOS_DESCRIPTOR_RECORDS = 16;
const HELIOS_LAYERS = [
  { name: "Pixel 1", subsystem: "Pixel", radius_m: 0.05 },
  { name: "Pixel 2", subsystem: "Pixel", radius_m: 0.12 },
  { name: "Strip 1", subsystem: "Strips", radius_m: 0.30 },
  { name: "Strip 2", subsystem: "Strips", radius_m: 0.55 },
  { name: "Strip 3", subsystem: "Strips", radius_m: 0.85 },
  { name: "EM calorimeter", subsystem: "EM", radius_m: 1.35 },
  { name: "Hadronic calorimeter", subsystem: "HAD", radius_m: 2.00 },
  { name: "Muon spectrometer", subsystem: "Muon", radius_m: 2.80 },
];
const HELIOS_PARTICLE_TYPES = [
  { type: "photon", charge: 0, mass_gev: 0.0, stop_radius_m: 1.35 },
  { type: "electron", charge: -1, mass_gev: 0.000511, stop_radius_m: 1.35 },
  { type: "muon", charge: -1, mass_gev: 0.105658, stop_radius_m: 2.80 },
  { type: "pion", charge: 1, mass_gev: 0.139570, stop_radius_m: 2.00 },
  { type: "proton", charge: 1, mass_gev: 0.938272, stop_radius_m: 2.00 },
  { type: "photon", charge: 0, mass_gev: 0.0, stop_radius_m: 1.35 },
];
const HELIOS_BLUEPRINTS = [
  "01-documentation/docs/tim/TIM3C_Clock_Flow.pdf",
  "01-documentation/docs/FELIX_Phase2_firmware_specs.pdf",
  "01-documentation/docs/ITk_Strips_Readout_20120508.ppt",
  "06-hardware-and-mechanical/asic/abc130/ABC130_DRIVER_SCH_13-09-09.pdf",
  "03-hdl-and-source/source/wupper/documentation/wupper.pdf",
  "03-hdl-and-source/source/wupper/documentation/figures/Endless_DMA_diagram.pdf",
];
const HELIOS_ASSUMPTIONS = [
  "Final-state particles are sampled independently; this is not a quantum-field-theory collision or parton-shower model.",
  "Crossing labels use nominal 25 ns spacing and do not model RF cavities, beam dynamics, collective effects, or machine latency.",
  "Charged tracks use constant transverse momentum in a uniform axial magnetic field; energy loss and multiple scattering are absent.",
  "MERIDIAN uses our cylindrical layers and stopping rules, not ATLAS engineering geometry or calibrated detector responses.",
  "ADC values and channel numbers are synthetic and uncalibrated.",
  "FLINT frames and descriptors are logical records, not binary-compatible FELIX, Wupper, or ATLAS data formats.",
  "Backpressure is deterministic. Deferred records remain visible in the exported event but are not re-queued by the runtime.",
];
const HELIOS_PARTICLE_COLORS = { photon: "#ffd166", electron: "#58d6ff", muon: "#ff70c6", pion: "#6ff78e", proton: "#ff9b62" };

function heliosDefaultConfig() {
  return { seed: 20261106, beam_energy_gev: 6800.0, bunches: 4, field_t: 2.0, beta_star_m: 0.6, channels: 24, buffer_kib: 64, muon_pt_threshold_gev: 10.0, sum_pt_threshold_gev: 80.0 };
}

function heliosValidateConfig(config = {}) {
  const merged = { ...heliosDefaultConfig(), ...config };
  const rules = {
    seed: [0, 0xFFFFFFFF], beam_energy_gev: [1, 14000], bunches: [1, 2800], field_t: [0.1, 8.0],
    beta_star_m: [0.05, 20.0], channels: [1, 24], buffer_kib: [0.001, 1024 * 1024],
    muon_pt_threshold_gev: [0.01, 10000], sum_pt_threshold_gev: [0.01, 100000],
  };
  for (const [name, [minimum, maximum]] of Object.entries(rules)) {
    const value = merged[name];
    if (typeof value !== "number" || !Number.isFinite(value) || value < minimum || value > maximum) throw new Error(`${name} must be between ${minimum} and ${maximum}`);
  }
  for (const name of ["seed", "bunches", "channels"]) {
    if (!Number.isInteger(merged[name])) throw new Error(`${name} must be an integer`);
  }
  return merged;
}

function heliosMixSeed(seed, crossing) {
  return (seed ^ Math.imul(crossing + 1, 0x9E3779B9)) >>> 0;
}

class HeliosRandom {
  constructor(seed) { this.state = seed >>> 0; }
  random() {
    this.state = (this.state + 0x6D2B79F5) >>> 0;
    let value = this.state;
    value = Math.imul(value ^ (value >>> 15), value | 1) >>> 0;
    value = (value ^ (value + Math.imul(value ^ (value >>> 7), value | 61))) >>> 0;
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296.0;
  }
}

function heliosRound(value) {
  return Math.round(value * 1000000) / 1000000;
}

function heliosTrackPoint(particle, distance) {
  const phi = particle.phi;
  if (particle.charge === 0) return [distance * Math.cos(phi), distance * Math.sin(phi)];
  const radius = particle.radius;
  const charge = particle.charge;
  const centerX = charge * radius * Math.sin(phi);
  const centerY = -charge * radius * Math.cos(phi);
  const startAngle = Math.atan2(-centerY, -centerX);
  const angle = startAngle - charge * distance / radius;
  return [centerX + radius * Math.cos(angle), centerY + radius * Math.sin(angle)];
}

function heliosInterpolate(particle, first, second, firstDistance, secondDistance, radius) {
  const firstRadius = Math.hypot(...first);
  const secondRadius = Math.hypot(...second);
  const denominator = secondRadius - firstRadius;
  let fraction = Math.abs(denominator) < 1e-15 ? 0 : (radius - firstRadius) / denominator;
  fraction = Math.max(0, Math.min(1, fraction));
  return heliosTrackPoint(particle, firstDistance + (secondDistance - firstDistance) * fraction);
}

function heliosBuildTrack(particle, particleIndex) {
  const stopRadius = particle.stop_radius_m;
  const maximumDistance = particle.charge === 0 ? stopRadius : (particle.radius < 2.0 ? 4.0 * Math.PI * particle.radius : 4.0);
  const steps = 512;
  let previous = [0, 0];
  let previousDistance = 0;
  const hits = [];
  const path = [[0, 0]];
  const seen = new Set();
  for (let step = 1; step <= steps; step += 1) {
    const distance = maximumDistance * step / steps;
    const point = heliosTrackPoint(particle, distance);
    const previousRadius = Math.hypot(...previous);
    const currentRadius = Math.hypot(...point);
    HELIOS_LAYERS.forEach((layer, layerIndex) => {
      const radius = layer.radius_m;
      if (seen.has(layerIndex) || radius > stopRadius) return;
      if ((previousRadius <= radius && radius <= currentRadius) || (currentRadius <= radius && radius <= previousRadius)) {
        const [x, y] = heliosInterpolate(particle, previous, point, previousDistance, distance, radius);
        const sector = Math.floor((((Math.atan2(y, x) + 2 * Math.PI) % (2 * Math.PI)) / (2 * Math.PI)) * 256) & 0xFF;
        const adc = Math.floor((particle.pt * 1000.0 / (1.0 + layerIndex * 0.125) + particleIndex * 17) % 65536);
        const channel = (layerIndex * 8192 + sector * 16 + particleIndex) & 0xFFFF;
        hits.push({ layer: layer.name, subsystem: layer.subsystem, radius_m: radius, x_m: heliosRound(x), y_m: heliosRound(y), sector, channel, adc });
        seen.add(layerIndex);
      }
    });
    if ((previousRadius <= stopRadius && stopRadius <= currentRadius) || (currentRadius <= stopRadius && stopRadius <= previousRadius)) {
      const stopPoint = heliosInterpolate(particle, previous, point, previousDistance, distance, stopRadius);
      path.push([heliosRound(stopPoint[0]), heliosRound(stopPoint[1])]);
      break;
    }
    if (step % 8 === 0 || step === steps) path.push([heliosRound(point[0]), heliosRound(point[1])]);
    previous = point;
    previousDistance = distance;
  }
  return { hits, path };
}

function heliosBuildReadout(particles, config, crossing, triggerAccepted, queueBefore = 0) {
  const capacity = Math.floor(config.buffer_kib * 1024);
  const frames = [];
  if (triggerAccepted) {
    particles.forEach((particle, particleIndex) => {
      particle.hits.forEach(hit => {
        frames.push({ sequence: frames.length, crossing, link: hit.channel % config.channels, channel: hit.channel, adc: hit.adc, subsystem: hit.subsystem, layer: hit.layer, particle: particleIndex });
      });
    });
  }
  frames.sort((a, b) => a.link - b.link || a.sequence - b.sequence);
  const descriptors = [];
  const activeLinks = [...new Set(frames.map(frame => frame.link))].sort((a, b) => a - b);
  activeLinks.forEach(link => {
    const linkFrames = frames.filter(frame => frame.link === link);
    for (let start = 0; start < linkFrames.length; start += HELIOS_DESCRIPTOR_RECORDS) {
      const chunk = linkFrames.slice(start, start + HELIOS_DESCRIPTOR_RECORDS);
      descriptors.push({ descriptor: descriptors.length, link, records: chunk.length, length_bytes: chunk.length * HELIOS_FRAME_BYTES, first_sequence: chunk[0].sequence, last_sequence: chunk[chunk.length - 1].sequence, eof: start + HELIOS_DESCRIPTOR_RECORDS >= linkFrames.length, admitted: false, offset_bytes: null });
    }
  });
  let admittedBytes = 0;
  let acceptedRecords = 0;
  let blocked = false;
  descriptors.forEach(descriptor => {
    if (!blocked && queueBefore + admittedBytes + descriptor.length_bytes <= capacity) {
      descriptor.admitted = true;
      descriptor.offset_bytes = queueBefore + admittedBytes;
      admittedBytes += descriptor.length_bytes;
      acceptedRecords += descriptor.records;
    } else blocked = true;
  });
  let activeMask = 0;
  activeLinks.forEach(link => { activeMask |= 1 << link; });
  const deferredRecords = frames.length - acceptedRecords;
  return {
    name: "FLINT", trigger_accepted: triggerAccepted, channels: config.channels, word_bytes: HELIOS_FRAME_BYTES,
    descriptor_max_records: HELIOS_DESCRIPTOR_RECORDS, frame_count: frames.length, frames,
    descriptor_count: descriptors.length, descriptors, active_links: activeLinks, accepted_records: acceptedRecords,
    deferred_records: deferredRecords, deferred_payload_retained_in_event: true, queue_before_bytes: queueBefore,
    buffer_after_bytes: queueBefore + admittedBytes, buffer_capacity_bytes: capacity, backpressure: deferredRecords > 0,
    virtual_registers: {
      TRIG_ACCEPT: Number(triggerAccepted), LINK_ACTIVE_LO: activeMask & 0xFFFFFFFF,
      LINK_ACTIVE_HI: Math.floor(activeMask / 0x100000000) & 0xFFFFFFFF, DMA_DESCR: descriptors.length,
      DMA_BACKPRESSURE: Number(deferredRecords > 0), BUFFER_USED: queueBefore + admittedBytes,
    },
  };
}

function heliosGenerateEvent(config = {}, crossing = 0, queueBefore = 0) {
  const merged = heliosValidateConfig(config);
  if (!Number.isInteger(crossing) || crossing < 0) throw new Error("crossing must be a nonnegative integer");
  if (!Number.isInteger(queueBefore) || queueBefore < 0 || queueBefore > Math.floor(merged.buffer_kib * 1024)) throw new Error("queueBefore must be within the FLINT buffer capacity");
  const random = new HeliosRandom(heliosMixSeed(merged.seed, crossing));
  const particles = [];
  const rawKinematics = [];
  const particleCount = 4 + Math.floor(random.random() * 5.0);
  for (let index = 0; index < particleCount; index += 1) {
    const definition = { ...HELIOS_PARTICLE_TYPES[Math.floor(random.random() * HELIOS_PARTICLE_TYPES.length)] };
    if (["muon", "pion"].includes(definition.type)) definition.charge = random.random() >= 0.5 ? 1 : -1;
    const pt = 0.5 + 119.5 * random.random() ** 2;
    const eta = -2.5 + 5.0 * random.random();
    const phi = 2.0 * Math.PI * random.random();
    const energy = Math.sqrt((pt * Math.cosh(eta)) ** 2 + definition.mass_gev ** 2);
    const theta = 2.0 * Math.atan(Math.exp(-eta));
    const radius = definition.charge === 0 ? null : pt / (HELIOS_PT_CONSTANT * merged.field_t);
    const track = heliosBuildTrack({ charge: definition.charge, phi, pt, radius, stop_radius_m: definition.stop_radius_m }, index);
    particles.push({
      id: `P${String(index).padStart(2, "0")}`, type: definition.type, charge: definition.charge, mass_gev: definition.mass_gev,
      pt_gev: heliosRound(pt), eta: heliosRound(eta), phi_rad: heliosRound(phi), theta_rad: heliosRound(theta),
      energy_gev: heliosRound(energy), transverse_radius_m: radius === null ? null : heliosRound(radius),
      stop_radius_m: definition.stop_radius_m, path: track.path, hits: track.hits,
    });
    rawKinematics.push({ type: definition.type, pt, phi });
  }
  const scalarPt = rawKinematics.reduce((sum, item) => sum + item.pt, 0);
  const balanceX = rawKinematics.reduce((sum, item) => sum + item.pt * Math.cos(item.phi), 0);
  const balanceY = rawKinematics.reduce((sum, item) => sum + item.pt * Math.sin(item.phi), 0);
  const vectorBalance = Math.hypot(balanceX, balanceY);
  const reasons = [];
  if (rawKinematics.some(item => item.type === "muon" && item.pt >= merged.muon_pt_threshold_gev)) reasons.push("MUON_PT");
  if (rawKinematics.some(item => ["photon", "electron"].includes(item.type) && item.pt >= 30.0)) reasons.push("EM_PT");
  if (scalarPt >= merged.sum_pt_threshold_gev) reasons.push("SUM_PT");
  const hitsByLayer = Object.fromEntries(HELIOS_LAYERS.map(layer => [layer.name, 0]));
  particles.forEach(particle => particle.hits.forEach(hit => { hitsByLayer[hit.layer] += 1; }));
  const readout = heliosBuildReadout(particles, merged, crossing, reasons.length > 0, queueBefore);
  return {
    schema: "cern-gem-console/helios-event-v1", nature: "Synthetic HELIOS/MERIDIAN/FLINT event; not CERN operational data",
    event_id: `HEL-${merged.seed.toString(16).toUpperCase().padStart(8, "0")}-${String(crossing).padStart(6, "0")}`,
    seed: merged.seed, random_seed: heliosMixSeed(merged.seed, crossing), crossing, crossing_time_ns: crossing * 25,
    machine: { name: "HELIOS", beam_energy_gev: merged.beam_energy_gev, sqrt_s_gev: 2.0 * merged.beam_energy_gev, bunches_per_beam: merged.bunches, beta_star_m: merged.beta_star_m },
    detector: {
      name: "MERIDIAN", field_t: merged.field_t, particle_count: particleCount,
      hit_count: particles.reduce((sum, particle) => sum + particle.hits.length, 0), hits_by_layer: hitsByLayer,
      scalar_pt_gev: heliosRound(scalarPt), vector_pt_balance_gev: heliosRound(vectorBalance),
    },
    trigger: { accepted: reasons.length > 0, reasons, muon_pt_threshold_gev: merged.muon_pt_threshold_gev, em_pt_threshold_gev: 30.0, sum_pt_threshold_gev: merged.sum_pt_threshold_gev },
    particles, readout, blueprint_references: [...HELIOS_BLUEPRINTS], assumptions: [...HELIOS_ASSUMPTIONS],
  };
}

function heliosCanonicalJSON(value) {
  if (Array.isArray(value)) return `[${value.map(heliosCanonicalJSON).join(",")}]`;
  if (value && typeof value === "object") return `{${Object.keys(value).sort().map(key => `${JSON.stringify(key)}:${heliosCanonicalJSON(value[key])}`).join(",")}}`;
  return JSON.stringify(value);
}

const heliosState = {
  machine: { phase: "EMPTY", energy: 0, crossing: 0, queue: 0 },
  config: heliosDefaultConfig(), events: [], selected: -1, archived: 0,
};
let acceleratorScope;
let detectorScope;
let flintScope;

function heliosNotify(message) {
  if (window.CernConsole?.showToast) window.CernConsole.showToast(message);
}

function heliosReadConfig() {
  const config = {
    seed: Number($("#helios-seed").value), beam_energy_gev: Number($("#helios-energy").value),
    bunches: Number($("#helios-bunches").value), field_t: Number($("#meridian-field").value),
    beta_star_m: Number($("#helios-beta").value), channels: Number($("#flint-channels").value),
    buffer_kib: Number($("#flint-buffer").value), muon_pt_threshold_gev: Number($("#meridian-muon-trigger").value),
    sum_pt_threshold_gev: Number($("#meridian-sumpt-trigger").value),
  };
  return heliosValidateConfig(config);
}

function heliosSetPhase(phase) {
  const allowed = {
    inject: ["EMPTY"], ramp: ["INJECTED"], stabilize: ["RAMPED"], dump: ["INJECTED", "RAMPED", "STABLE"],
  };
  const machine = heliosState.machine;
  if (phase === "inject" && allowed.inject.includes(machine.phase)) { machine.phase = "INJECTED"; machine.energy = 450; }
  else if (phase === "ramp" && allowed.ramp.includes(machine.phase)) {
    heliosState.config = heliosReadConfig(); machine.phase = "RAMPED"; machine.energy = heliosState.config.beam_energy_gev;
  } else if (phase === "stabilize" && allowed.stabilize.includes(machine.phase)) machine.phase = "STABLE";
  else if (phase === "dump" && allowed.dump.includes(machine.phase)) { machine.phase = "EMPTY"; machine.energy = 0; machine.queue = 0; }
  else { heliosNotify(`HELIOS cannot ${phase} from ${machine.phase}. Follow Inject → Ramp → Stabilize.`); return false; }
  heliosRenderMachine();
  return true;
}

function heliosReset() {
  heliosState.config = heliosReadConfig();
  heliosState.machine = { phase: "EMPTY", energy: 0, crossing: 0, queue: 0 };
  heliosState.events = [];
  heliosState.selected = -1;
  heliosState.archived = 0;
  heliosRenderAll();
}

function heliosCollide() {
  if (heliosState.machine.phase !== "STABLE") {
    heliosNotify("HELIOS needs stable beams first: Inject → Ramp → Stabilize.");
    return null;
  }
  try {
    const machine = heliosState.machine;
    const config = { ...heliosReadConfig(), beam_energy_gev: machine.energy };
    heliosState.config = config;
    const event = heliosGenerateEvent(config, machine.crossing, machine.queue);
    machine.crossing += 1;
    machine.queue = event.readout.buffer_after_bytes;
    heliosState.events.push(event);
    if (heliosState.events.length > 100) { heliosState.events.shift(); heliosState.archived += 1; }
    heliosState.selected = heliosState.events.length - 1;
    heliosRenderAll();
    heliosSonify(event);
    return event;
  } catch (error) { heliosNotify(error.message); return null; }
}

function heliosRun(count) {
  let generated = 0;
  for (let index = 0; index < count; index += 1) {
    const event = heliosCollide();
    if (!event) break;
    generated += 1;
    if (event.readout.backpressure) {
      heliosNotify("FLINT is applying backpressure. Drain the virtual host buffer before the next run.");
      break;
    }
  }
  return generated;
}

function heliosDrain() {
  const before = heliosState.machine.queue;
  heliosState.machine.queue = Math.max(0, before - 8192);
  heliosRenderAll();
  heliosNotify(`Virtual host drained ${before - heliosState.machine.queue} bytes; deferred event records remain in their JSON evidence.`);
}

function heliosCurrentEvent() {
  return heliosState.events[heliosState.selected] || null;
}

function heliosRenderMachine() {
  const machine = heliosState.machine;
  $("#helios-phase").textContent = machine.phase;
  $("#helios-phase").className = `machine-phase ${machine.phase.toLowerCase()}`;
  $("#helios-beam-energy").textContent = `${machine.energy.toLocaleString()} GeV per beam`;
  $("#helios-crossing-count").textContent = `${machine.crossing} generated crossings`;
  $("#helios-queue").textContent = `${machine.queue.toLocaleString()} / ${(heliosState.config.buffer_kib * 1024).toLocaleString()} bytes`;
  $("#machine-inject").disabled = machine.phase !== "EMPTY";
  $("#machine-ramp").disabled = machine.phase !== "INJECTED";
  $("#machine-stabilize").disabled = machine.phase !== "RAMPED";
  $("#machine-dump").disabled = machine.phase === "EMPTY";
  $("#helios-collide").disabled = machine.phase !== "STABLE";
  $("#helios-run-ten").disabled = machine.phase !== "STABLE";
  $("#flint-drain").disabled = machine.queue === 0;
  acceleratorScope?.draw(machine, heliosState.config);
}

function heliosRenderEvent() {
  const event = heliosCurrentEvent();
  detectorScope?.draw(event);
  flintScope?.draw(event);
  const inspector = $("#helios-inspector");
  inspector.replaceChildren();
  if (!event) {
    $("#helios-event-title").textContent = "No collision generated";
    $("#helios-event-metrics").innerHTML = "";
    $("#helios-event-table").innerHTML = "";
    $("#flint-registers").innerHTML = "";
    const paragraph = document.createElement("p");
    paragraph.textContent = "Inject and stabilize the beams, then generate a crossing. Our detector and readout will appear here.";
    inspector.append(paragraph);
    $("#helios-export").disabled = true;
    $("#helios-add-capsule").disabled = true;
    return;
  }
  $("#helios-export").disabled = false;
  $("#helios-add-capsule").disabled = false;
  $("#helios-event-title").textContent = `${event.event_id} · ${event.crossing_time_ns} ns nominal`;
  const metrics = [
    [event.detector.particle_count, "particles"], [event.detector.hit_count, "MERIDIAN hits"],
    [`${event.detector.scalar_pt_gev.toFixed(2)} GeV`, "scalar pT"], [event.trigger.reasons.join(" + ") || "REJECT", "trigger"],
    [event.readout.frame_count, "FLINT frames"], [event.readout.descriptor_count, "DMA descriptors"],
    [event.readout.deferred_records, "deferred records"], [`${Math.round(event.machine.sqrt_s_gev).toLocaleString()} GeV`, "virtual √s"],
  ];
  $("#helios-event-metrics").innerHTML = metrics.map(([value, label]) => `<div class="lab-metric"><strong>${window.CernConsole.escapeHTML(String(value))}</strong><span>${window.CernConsole.escapeHTML(label)}</span></div>`).join("");
  const rows = event.readout.descriptors.map(descriptor => `<tr class="${descriptor.admitted ? "admitted" : "deferred"}"><td>${descriptor.descriptor}</td><td>Link ${descriptor.link}</td><td>${descriptor.records}</td><td>${descriptor.length_bytes}</td><td>${descriptor.offset_bytes === null ? "deferred" : descriptor.offset_bytes}</td><td>${descriptor.eof ? "EOF" : ""}</td></tr>`).join("");
  $("#helios-event-table").innerHTML = rows || `<tr><td colspan="6">Trigger rejected; no FLINT frames were emitted for this event.</td></tr>`;
  $("#flint-registers").innerHTML = Object.entries(event.readout.virtual_registers).map(([name, value]) => `<div><span>${name}</span><strong>${typeof value === "number" && name.includes("LINK") ? `0x${(value >>> 0).toString(16).toUpperCase().padStart(8, "0")}` : value}</strong></div>`).join("");
  const summary = document.createElement("div");
  summary.innerHTML = `<p><strong>${window.CernConsole.escapeHTML(event.nature)}</strong></p><p>${event.particles.map(particle => `${particle.id} ${particle.type} pT=${particle.pt_gev} GeV, ${particle.hits.length} hits`).join("<br>")}</p><h3>Model assumptions</h3><ul>${event.assumptions.map(item => `<li>${window.CernConsole.escapeHTML(item)}</li>`).join("")}</ul>`;
  inspector.append(summary);
}

function heliosRenderJournal() {
  $("#helios-journal-count").textContent = `${heliosState.events.length} retained events${heliosState.archived ? ` · ${heliosState.archived} earlier events released from browser memory` : ""}`;
  $("#helios-journal").innerHTML = heliosState.events.map((event, index) => `<tr tabindex="0" data-helios-event="${index}" class="${index === heliosState.selected ? "selected" : ""}"><td>${event.event_id}</td><td>${event.detector.particle_count}</td><td>${event.detector.hit_count}</td><td>${event.detector.scalar_pt_gev.toFixed(1)}</td><td>${event.trigger.accepted ? event.trigger.reasons.join("+") : "REJECT"}</td><td>${event.readout.backpressure ? "BUSY" : "OK"}</td></tr>`).join("");
  $$('[data-helios-event]').forEach(row => {
    const select = () => { heliosState.selected = Number(row.dataset.heliosEvent); heliosRenderAll(); };
    row.addEventListener("click", select);
    row.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } });
  });
}

function heliosRenderAll() {
  heliosRenderMachine();
  heliosRenderEvent();
  heliosRenderJournal();
}

class HeliosAcceleratorScope {
  constructor(canvas) { this.vdi = new VDIWorkstation(canvas); this.canvas = canvas; }
  draw(machine, config) {
    const v = this.vdi;
    v.v_clrwk("#071822");
    v.v_gtext(18, 25, "HELIOS / VIRTUAL COLLIDER", "#b9edff", "bold 15px monospace");
    const centerX = 160, centerY = 165;
    [105, 76].forEach((radius, index) => {
      const points = [];
      for (let step = 0; step <= 100; step += 1) points.push([centerX + radius * Math.cos(step / 100 * 2 * Math.PI), centerY + radius * Math.sin(step / 100 * 2 * Math.PI)]);
      v.v_pline(points, index ? "#805c36" : "#285e78", 5);
    });
    const visibleBunches = Math.min(config.bunches, 24);
    [105, 76].forEach((radius, ring) => {
      for (let index = 0; index < visibleBunches; index += 1) {
        const direction = ring ? -1 : 1;
        const angle = direction * (index / visibleBunches * 2 * Math.PI + machine.crossing * 0.035);
        const x = centerX + radius * Math.cos(angle), y = centerY + radius * Math.sin(angle);
        if (machine.phase !== "EMPTY") v.v_bar(x - 3, y - 3, 6, 6, ring ? "#ffc857" : "#54dcff");
      }
    });
    v.v_gtext(centerX, centerY - 6, machine.phase, "#ffffff", "bold 17px monospace", "center");
    v.v_gtext(centerX, centerY + 18, `${machine.energy} GeV`, "#b9edff", "13px monospace", "center");
    v.v_gtext(310, 70, `Beam target: ${config.beam_energy_gev} GeV`, "#d8edf5", "13px monospace");
    v.v_gtext(310, 100, `Bunches per beam: ${config.bunches}`, "#d8edf5", "13px monospace");
    v.v_gtext(310, 130, `β*: ${config.beta_star_m} m`, "#d8edf5", "13px monospace");
    v.v_gtext(310, 160, `Nominal crossing: 25 ns`, "#d8edf5", "13px monospace");
    v.v_gtext(310, 190, `Generated: ${machine.crossing}`, "#d8edf5", "13px monospace");
    v.v_gtext(310, 230, "Injection: 450 GeV", "#ffc857", "12px monospace");
    v.v_gtext(310, 254, "No beam-dynamics or RF model", "#ff9da8", "12px monospace");
  }
}

class MeridianDetectorScope {
  constructor(canvas) { this.vdi = new VDIWorkstation(canvas); this.canvas = canvas; }
  draw(event) {
    const v = this.vdi;
    const center = this.canvas.width / 2;
    const scale = (center - 34) / 3.0;
    v.v_clrwk("#08130f");
    v.v_gtext(16, 23, event ? `MERIDIAN / ${event.event_id}` : "MERIDIAN / OUR DETECTOR", "#caffd7", "bold 14px monospace");
    const colors = { Pixel: "#9b7bff", Strips: "#55c6ff", EM: "#ffd166", HAD: "#ff9b62", Muon: "#ff70c6" };
    HELIOS_LAYERS.forEach(layer => {
      const points = [];
      for (let step = 0; step <= 100; step += 1) points.push([center + layer.radius_m * scale * Math.cos(step / 100 * 2 * Math.PI), center + layer.radius_m * scale * Math.sin(step / 100 * 2 * Math.PI)]);
      v.v_pline(points, colors[layer.subsystem], layer.subsystem === "Pixel" ? 2 : 1);
    });
    for (let sector = 0; sector < 12; sector += 1) {
      const angle = sector / 12 * 2 * Math.PI;
      v.v_pline([[center, center], [center + 2.9 * scale * Math.cos(angle), center + 2.9 * scale * Math.sin(angle)]], "#183527", 1);
    }
    if (event) {
      event.particles.forEach(particle => {
        const color = HELIOS_PARTICLE_COLORS[particle.type];
        const points = particle.path.map(([x, y]) => [center + x * scale, center - y * scale]);
        v.v_pline(points, color, 2);
        particle.hits.forEach(hit => {
          const x = center + hit.x_m * scale, y = center - hit.y_m * scale;
          v.v_bar(x - 3, y - 3, 6, 6, color, "#ffffff");
        });
      });
    } else v.v_gtext(center, center, "Awaiting stable beams", "#789582", "15px monospace", "center");
    v.v_bar(center - 3, center - 3, 6, 6, "#ffffff");
    const legend = [["Pixel/Strips", "#55c6ff"], ["EM", "#ffd166"], ["HAD", "#ff9b62"], ["Muon", "#ff70c6"]];
    legend.forEach(([label, color], index) => { v.v_bar(14, 42 + index * 22, 10, 10, color); v.v_gtext(30, 52 + index * 22, label, "#d9eee0", "11px monospace"); });
  }
}

class FlintReadoutScope {
  constructor(canvas) { this.vdi = new VDIWorkstation(canvas); this.canvas = canvas; }
  draw(event) {
    const v = this.vdi;
    v.v_clrwk("#101322");
    v.v_gtext(15, 22, "FLINT / 24-LINK LOGICAL READOUT", "#d8dcff", "bold 14px monospace");
    if (!event) { v.v_gtext(this.canvas.width / 2, 115, "No event on the readout", "#777eaa", "15px monospace", "center"); return; }
    const readout = event.readout;
    const channels = readout.channels;
    const width = (this.canvas.width - 40) / channels;
    const maxFrames = Math.max(1, ...Array.from({ length: channels }, (_, link) => readout.frames.filter(frame => frame.link === link).length));
    for (let link = 0; link < channels; link += 1) {
      const frames = readout.frames.filter(frame => frame.link === link).length;
      const height = frames / maxFrames * 90;
      const x = 20 + link * width;
      const linkDescriptors = readout.descriptors.filter(descriptor => descriptor.link === link);
      const deferred = linkDescriptors.some(descriptor => !descriptor.admitted);
      v.v_bar(x + 2, 155 - height, Math.max(3, width - 5), height, deferred ? "#ff6577" : "#58d6ff");
      if (link % Math.max(1, Math.floor(channels / 12)) === 0) v.v_gtext(x + width / 2, 174, String(link), "#b5bce8", "10px monospace", "center");
    }
    v.v_gtext(20, 202, `${readout.accepted_records} admitted · ${readout.deferred_records} deferred · buffer ${readout.buffer_after_bytes}/${readout.buffer_capacity_bytes} B`, readout.backpressure ? "#ff9da8" : "#9ee8ff", "12px monospace");
  }
}

function heliosRenderBlueprints() {
  const catalog = window.CernConsole.state.catalog;
  const descriptions = {
    "TIM3C_Clock_Flow.pdf": ["TIM3C clock flow", "Timing evidence for HELIOS crossing labels."],
    "FELIX_Phase2_firmware_specs.pdf": ["FELIX Phase-II", "Readout architecture inspiration for FLINT."],
    "ITk_Strips_Readout_20120508.ppt": ["ITk Strip readout", "Detector and link context for MERIDIAN."],
    "ABC130_DRIVER_SCH_13-09-09.pdf": ["ABC130 schematic", "Chip-level front-end reference, not a MERIDIAN circuit proof."],
    "documentation/wupper.pdf": ["Wupper DMA", "Descriptor and host-path concepts for FLINT."],
    "Endless_DMA_diagram.pdf": ["Endless DMA diagram", "Buffer-flow reference for our backpressure model."],
  };
  $("#helios-blueprints").innerHTML = HELIOS_BLUEPRINTS.map(path => {
    const documentRecord = catalog.documents.find(item => item.document === path);
    if (!documentRecord) return "";
    const entry = catalog.entries.find(item => item.id === documentRecord.entry_id);
    const [title, description] = descriptions[Object.keys(descriptions).find(key => path.endsWith(key))] || [entry.name, "CERN reference blueprint"];
    return `<button class="blueprint-card" data-blueprint="${entry.id}"><img src="/preview/${entry.id}" loading="lazy" alt="Reference preview: ${window.CernConsole.escapeHTML(title)}"><span><strong>${window.CernConsole.escapeHTML(title)}</strong><small>${window.CernConsole.escapeHTML(description)}</small><em>${escapeHTML(documentRecord.label)}</em></span></button>`;
  }).join("");
  $$('[data-blueprint]').forEach(button => button.addEventListener("click", () => window.CernConsole.showEvidence(button.dataset.blueprint)));
}

function heliosSonify(event) {
  const audio = window.CernConsole.state.audio;
  if (!audio.enabled || !audio.context) return;
  const context = audio.context;
  const base = 160 + event.detector.particle_count * 18;
  const notes = event.readout.backpressure ? [base, base * 0.75] : [base, base * 1.25, base * 1.5];
  notes.forEach((frequency, index) => {
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const now = context.currentTime + index * 0.075;
    oscillator.type = event.readout.backpressure ? "sawtooth" : "triangle";
    oscillator.frequency.setValueAtTime(frequency, now);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(0.025, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
    oscillator.connect(gain); gain.connect(context.destination);
    oscillator.start(now); oscillator.stop(now + 0.13);
    oscillator.onended = () => { oscillator.disconnect(); gain.disconnect(); };
  });
}

function initializeHelios() {
  if (!document.querySelector("#window-helios")) return;
  acceleratorScope = new HeliosAcceleratorScope($("#helios-accelerator-canvas"));
  detectorScope = new MeridianDetectorScope($("#meridian-detector-canvas"));
  flintScope = new FlintReadoutScope($("#flint-readout-canvas"));
  $("#machine-inject").addEventListener("click", () => heliosSetPhase("inject"));
  $("#machine-ramp").addEventListener("click", () => heliosSetPhase("ramp"));
  $("#machine-stabilize").addEventListener("click", () => heliosSetPhase("stabilize"));
  $("#machine-dump").addEventListener("click", () => heliosSetPhase("dump"));
  $("#machine-reset").addEventListener("click", heliosReset);
  $("#helios-collide").addEventListener("click", heliosCollide);
  $("#helios-run-ten").addEventListener("click", () => heliosRun(10));
  $("#helios-clear-events").addEventListener("click", () => { heliosState.events = []; heliosState.selected = -1; heliosState.archived = 0; heliosRenderAll(); });
  $("#flint-drain").addEventListener("click", heliosDrain);
  $("#helios-export").addEventListener("click", () => {
    const event = heliosCurrentEvent();
    if (event) window.CernConsole.downloadJSON(event, `${event.event_id}.json`);
  });
  $("#helios-add-capsule").addEventListener("click", () => {
    const event = heliosCurrentEvent();
    if (event) window.CernConsole.addVirtualEvent(event);
  });
  $$('[data-helios-config]').forEach(input => input.addEventListener("change", () => {
    try { heliosState.config = heliosReadConfig(); heliosRenderMachine(); }
    catch (error) { heliosNotify(error.message); }
  }));
  heliosRenderBlueprints();
  heliosRenderAll();
}

window.HeliosLab = {
  initialize: initializeHelios, state: heliosState, generateEvent: heliosGenerateEvent, defaultConfig: heliosDefaultConfig,
  validateConfig: heliosValidateConfig, canonicalJSON: heliosCanonicalJSON, mixSeed: heliosMixSeed,
  collide: heliosCollide, setPhase: heliosSetPhase, reset: heliosReset, drain: heliosDrain,
  layers: HELIOS_LAYERS, constants: { PT_CONSTANT: HELIOS_PT_CONSTANT, FRAME_BYTES: HELIOS_FRAME_BYTES, DESCRIPTOR_RECORDS: HELIOS_DESCRIPTOR_RECORDS },
};
