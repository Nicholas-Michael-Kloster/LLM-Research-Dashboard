"use strict";

const ATELIER_WIDTH = 960;
const ATELIER_HEIGHT = 640;
const ATELIER_REQUEST = 1;
const ATELIER_SAMPLE = 2;
const ATELIER_PROFILES = {
  mm961: { name: "SummaSketch 961", xTenths: 90, yTenths: 60, maxLpi: 508, swapAxes: true },
  mm1201: { name: "SummaSketch 1201", xTenths: 117, yTenths: 117, maxLpi: 508, swapAxes: false },
  mm1812: { name: "Summa MM1812", xTenths: 180, yTenths: 120, maxLpi: 1016, swapAxes: false },
};

function atelierRect(x0 = 0, y0 = 0, x1 = 1, y1 = 1) {
  const values = [x0, y0, x1, y1];
  if (values.some(value => typeof value !== "number" || !Number.isFinite(value) || value < 0 || value > 1)) throw new Error("Normalized rectangle values must be between 0 and 1");
  if (x1 <= x0 || y1 <= y0) throw new Error("A mapping rectangle must have positive width and height");
  return { x0, y0, x1, y1 };
}

function atelierAxisLines(profileName, xLpi, yLpi) {
  const profile = ATELIER_PROFILES[profileName];
  if (!profile) throw new Error("Unknown tablet profile");
  const x = Math.max(1, Math.min(Math.trunc(xLpi), profile.maxLpi));
  const y = Math.max(1, Math.min(Math.trunc(yLpi), profile.maxLpi));
  const xLines = Math.floor(x * profile.xTenths / 10);
  const yLines = Math.floor(y * profile.yTenths / 10);
  return profile.swapAxes ? [yLines, xLines] : [xLines, yLines];
}

function atelierRound(value) { return Math.round(value * 1000000) / 1000000; }

function atelierMapPoint(x, y, work, screen, options = {}) {
  const width = options.width || ATELIER_WIDTH;
  const height = options.height || ATELIER_HEIGHT;
  const aspect = options.aspect || "stretch";
  const clip = options.clip !== false;
  const w = atelierRect(work.x0, work.y0, work.x1, work.y1);
  const s = atelierRect(screen.x0, screen.y0, screen.x1, screen.y1);
  if (!["stretch", "preserve"].includes(aspect)) throw new Error("Unknown mapping aspect mode");
  let u = (x - w.x0) / (w.x1 - w.x0);
  let v = (y - w.y0) / (w.y1 - w.y0);
  const inside = u >= 0 && u <= 1 && v >= 0 && v <= 1;
  if (clip) { u = Math.max(0, Math.min(1, u)); v = Math.max(0, Math.min(1, v)); }
  let destinationX = s.x0 * width;
  let destinationY = s.y0 * height;
  const destinationWidth = (s.x1 - s.x0) * width;
  const destinationHeight = (s.y1 - s.y0) * height;
  let scaleX = destinationWidth / (w.x1 - w.x0);
  let scaleY = destinationHeight / (w.y1 - w.y0);
  if (aspect === "preserve") {
    const scale = Math.min(scaleX, scaleY);
    const drawnWidth = (w.x1 - w.x0) * scale;
    const drawnHeight = (w.y1 - w.y0) * scale;
    destinationX += (destinationWidth - drawnWidth) / 2;
    destinationY += (destinationHeight - drawnHeight) / 2;
    scaleX = scaleY = scale;
  }
  let mappedX = destinationX + u * (w.x1 - w.x0) * scaleX;
  let mappedY = destinationY + v * (w.y1 - w.y0) * scaleY;
  if (clip) {
    mappedX = Math.max(0, Math.min(width, mappedX));
    mappedY = Math.max(0, Math.min(height, mappedY));
  }
  return { x: atelierRound(mappedX), y: atelierRound(mappedY), u: atelierRound(u), v: atelierRound(v), inside, scale_x: atelierRound(scaleX), scale_y: atelierRound(scaleY) };
}

function atelierSnapPoint(x, y, spacing, tool) {
  if (tool === "sketch" || spacing === 0) return [x, y];
  return [Math.round(x / spacing) * spacing, Math.round(y / spacing) * spacing];
}

function atelierShapeBounds(start, current, control = false, shift = false) {
  let dx = current[0] - start[0];
  let dy = current[1] - start[1];
  if (control) {
    const extent = Math.max(Math.abs(dx), Math.abs(dy));
    dx = dx === 0 ? extent : Math.sign(dx) * extent;
    dy = dy === 0 ? extent : Math.sign(dy) * extent;
  }
  if (shift) return [start[0] - Math.abs(dx), start[1] - Math.abs(dy), 2 * Math.abs(dx), 2 * Math.abs(dy)];
  return [Math.min(start[0], start[0] + dx), Math.min(start[1], start[1] + dy), Math.abs(dx), Math.abs(dy)];
}

function atelierSnapLine(start, current, angleDegrees = 45) {
  const dx = current[0] - start[0], dy = current[1] - start[1];
  const length = Math.hypot(dx, dy);
  if (!length) return current;
  const increment = angleDegrees * Math.PI / 180;
  const angle = Math.round(Math.atan2(dy, dx) / increment) * increment;
  return [start[0] + length * Math.cos(angle), start[1] + length * Math.sin(angle)];
}

function atelierDefaultConfig() {
  return {
    profile: "mm1201", work: atelierRect(), screen: atelierRect(), aspect: "stretch", clip: true,
    grid: 20, snap: false, gridVisible: true, stroke: "#17233b", fill: "#62d9ff", hollow: true,
    width: 3, cornerRadius: 0, fontSize: 26, text: "HELIO", layer: 1, pressure: 0.5,
    pressureEnabled: false, smoothQuill: true, mouseGain: 1, zoom: 100,
  };
}

function atelierInitialState() {
  return {
    schema: "cern-gem-console/atelier-document-v1", objects: [], selected: null, tool: "sketch",
    layers: { 1: true, 2: true, 3: true }, activeLayer: 1, config: atelierDefaultConfig(),
    cursor: { x: 480, y: 320 }, raw: { x: 0.5, y: 0.5 }, buttons: 0, device: "tablet",
    drawing: null, past: [], future: [], nextId: 1, eventSequence: 0, events: [], mode: ATELIER_REQUEST,
    keyboardBuffer: "", keyTarget: "text", modifiers: { control: false, shift: false, alt: false },
    mouse: { x: 260, y: 150 }, mouseDown: false,
  };
}

let atelierState = atelierInitialState();

function atelierChanged(save = false) {
  if (save && typeof window.localStorage !== "undefined") {
    try { window.localStorage.setItem("cern-gem-atelier-v1", JSON.stringify(atelierExportDocument())); }
    catch { /* Persistence is optional; export remains available. */ }
  }
  if (typeof window.dispatchEvent === "function" && typeof window.CustomEvent === "function") window.dispatchEvent(new window.CustomEvent("atelier-render"));
}

function atelierEmit(device, type, detail = {}) {
  const event = {
    schema: "cern-gem-console/atelier-input-v1", sequence: ++atelierState.eventSequence,
    device, type, mode: atelierState.mode === ATELIER_REQUEST ? "REQUEST" : "SAMPLE",
    cursor: { ...atelierState.cursor }, buttons: atelierState.buttons, detail,
  };
  atelierState.events.push(event);
  if (atelierState.events.length > 500) atelierState.events.shift();
  if (typeof window.dispatchEvent === "function" && typeof window.CustomEvent === "function") window.dispatchEvent(new window.CustomEvent("atelier-input", { detail: event }));
  return event;
}

function atelierSnapshot() { return JSON.parse(JSON.stringify(atelierState.objects)); }

function atelierCommit(before) {
  if (!before) return;
  atelierState.past.push(before);
  if (atelierState.past.length > 50) atelierState.past.shift();
  atelierState.future = [];
  atelierChanged(true);
}

function atelierSetTool(tool) {
  if (!["selector", "sketch", "quill", "rectangle", "ellipse", "line", "text"].includes(tool)) throw new Error("Unknown drawing tool");
  if (atelierState.drawing?.kind === "quill" && tool !== "quill") atelierFinishQuill(false);
  atelierState.tool = tool;
  atelierEmit("keyboard", "tool.select", { tool });
  atelierChanged();
}

function atelierMakeObject(kind, start, current, config, points = [], modifiers = {}) {
  const base = {
    id: `A${String(atelierState.nextId).padStart(6, "0")}`, kind, layer: atelierState.activeLayer,
    stroke: config.stroke, fill: config.fill, hollow: config.hollow, width: config.width,
  };
  if (kind === "sketch") return { ...base, points: points.map(point => ({ x: atelierRound(point.x), y: atelierRound(point.y), pressure: point.pressure ?? config.pressure })), pressureEnabled: config.pressureEnabled };
  if (kind === "quill") return { ...base, points: points.map(point => ({ x: atelierRound(point.x), y: atelierRound(point.y) })), closed: modifiers.closed !== false, smooth: config.smoothQuill };
  if (kind === "text") return { ...base, x: atelierRound(start[0]), y: atelierRound(start[1]), text: config.text || "Text", fontSize: config.fontSize };
  if (kind === "line") {
    const end = modifiers.control ? atelierSnapLine(start, current, 45) : current;
    return { ...base, x1: atelierRound(start[0]), y1: atelierRound(start[1]), x2: atelierRound(end[0]), y2: atelierRound(end[1]) };
  }
  const [x, y, width, height] = atelierShapeBounds(start, current, modifiers.control, modifiers.shift);
  return { ...base, x: atelierRound(x), y: atelierRound(y), w: atelierRound(width), h: atelierRound(height), cornerRadius: kind === "rectangle" ? config.cornerRadius : 0 };
}

function atelierObjectBounds(object) {
  if (object.kind === "text") return { x: object.x, y: object.y - object.fontSize, w: object.text.length * object.fontSize * 0.62, h: object.fontSize * 1.25 };
  if (object.kind === "line") return { x: Math.min(object.x1, object.x2) - 5, y: Math.min(object.y1, object.y2) - 5, w: Math.abs(object.x2 - object.x1) + 10, h: Math.abs(object.y2 - object.y1) + 10 };
  if (object.kind === "sketch" || object.kind === "quill") {
    const xs = object.points.map(point => point.x), ys = object.points.map(point => point.y);
    const margin = object.width + 5;
    return { x: Math.min(...xs) - margin, y: Math.min(...ys) - margin, w: Math.max(...xs) - Math.min(...xs) + 2 * margin, h: Math.max(...ys) - Math.min(...ys) + 2 * margin };
  }
  return { x: object.x, y: object.y, w: object.w, h: object.h };
}

function atelierHitTest(point) {
  for (let index = atelierState.objects.length - 1; index >= 0; index -= 1) {
    const object = atelierState.objects[index];
    if (atelierState.layers[object.layer] === false) continue;
    const bounds = atelierObjectBounds(object);
    if (point[0] >= bounds.x - 5 && point[0] <= bounds.x + bounds.w + 5 && point[1] >= bounds.y - 5 && point[1] <= bounds.y + bounds.h + 5) return object;
  }
  return null;
}

function atelierMoveObject(object, dx, dy) {
  for (const key of ["x", "y", "x1", "y1", "x2", "y2"]) if (typeof object[key] === "number") object[key] = atelierRound(object[key] + (key.startsWith("x") ? dx : dy));
  if (object.points) object.points.forEach(point => { point.x = atelierRound(point.x + dx); point.y = atelierRound(point.y + dy); });
}

function atelierPointer(point, phase, options = {}) {
  const state = atelierState;
  const config = state.config;
  state.device = options.device || state.device;
  state.cursor = { x: atelierRound(point[0]), y: atelierRound(point[1]) };
  if (typeof options.pressure === "number") state.config.pressure = options.pressure;
  const modifiers = { control: Boolean(options.control), shift: Boolean(options.shift), alt: Boolean(options.alt) };
  atelierEmit(state.device, `locator.${phase}`, { pressure: options.pressure ?? config.pressure, ...modifiers, inside: options.inside !== false });
  if (options.inside === false && config.clip) { atelierChanged(); return; }
  if (state.tool === "quill" && phase === "down") {
    if (!state.drawing) state.drawing = { kind: "quill", points: [], before: atelierSnapshot() };
    const snapped = atelierSnapPoint(point[0], point[1], config.snap ? config.grid : 0, "quill");
    if (!state.drawing.points.length || Math.hypot(snapped[0] - state.drawing.points.at(-1).x, snapped[1] - state.drawing.points.at(-1).y) > 0.01) state.drawing.points.push({ x: snapped[0], y: snapped[1] });
    atelierChanged(); return;
  }
  if (state.tool === "text" && phase === "down") {
    const object = atelierMakeObject("text", point, point, config);
    state.objects.push(object); state.nextId += 1; state.selected = object.id;
    atelierCommit(state.drawing?.before || atelierSnapshot().slice(0, -1));
    atelierChanged(); return;
  }
  if (state.tool === "selector") {
    if (phase === "down") {
      const selected = atelierHitTest(point);
      state.selected = selected?.id || null;
      if (selected) state.drawing = { kind: "move", start: point, original: JSON.parse(JSON.stringify(selected)), before: atelierSnapshot() };
    } else if (phase === "move" && state.drawing?.kind === "move") {
      const index = state.objects.findIndex(object => object.id === state.drawing.original.id);
      if (index < 0) return;
      let dx = point[0] - state.drawing.start[0], dy = point[1] - state.drawing.start[1];
      if (config.snap) { dx = Math.round(dx / config.grid) * config.grid; dy = Math.round(dy / config.grid) * config.grid; }
      const moved = JSON.parse(JSON.stringify(state.drawing.original));
      atelierMoveObject(moved, dx, dy);
      state.objects[index] = moved;
    } else if (phase === "up" && state.drawing?.kind === "move") {
      const before = state.drawing.before; state.drawing = null; atelierCommit(before);
    }
    atelierChanged(); return;
  }
  if (!["sketch", "rectangle", "ellipse", "line"].includes(state.tool)) return;
  if (phase === "down") {
    const snapped = state.tool === "sketch" ? point : atelierSnapPoint(point[0], point[1], config.snap ? config.grid : 0, state.tool);
    state.drawing = { kind: state.tool, start: snapped, current: snapped, points: [{ x: point[0], y: point[1], pressure: options.pressure ?? config.pressure }], modifiers, before: atelierSnapshot() };
  } else if (phase === "move" && state.drawing && state.drawing.kind === state.tool) {
    const current = state.tool === "sketch" ? point : atelierSnapPoint(point[0], point[1], config.snap ? config.grid : 0, state.tool);
    state.drawing.current = current;
    state.drawing.modifiers = modifiers;
    if (state.tool === "sketch") state.drawing.points.push({ x: point[0], y: point[1], pressure: options.pressure ?? config.pressure });
  } else if (phase === "up" && state.drawing && state.drawing.kind === state.tool) {
    const drawing = state.drawing;
    const object = atelierMakeObject(state.tool, drawing.start, drawing.current, config, drawing.points, modifiers);
    const nonempty = state.tool === "sketch" ? object.points.length > 1 : state.tool === "line" ? Math.hypot(object.x2 - object.x1, object.y2 - object.y1) > 0.01 : object.w > 0.01 && object.h > 0.01;
    if (nonempty) { state.objects.push(object); state.nextId += 1; state.selected = object.id; }
    state.drawing = null;
    atelierCommit(drawing.before);
  }
  atelierChanged();
}

function atelierFinishQuill(closed = true) {
  const drawing = atelierState.drawing;
  if (!drawing || drawing.kind !== "quill") return false;
  if (drawing.points.length >= 2) {
    const object = atelierMakeObject("quill", [0, 0], [0, 0], atelierState.config, drawing.points, { closed });
    atelierState.objects.push(object); atelierState.nextId += 1; atelierState.selected = object.id;
  }
  atelierState.drawing = null;
  atelierCommit(drawing.before);
  return true;
}

function atelierUndo() {
  if (!atelierState.past.length) return false;
  atelierState.future.push(atelierSnapshot());
  atelierState.objects = atelierState.past.pop();
  atelierState.selected = null; atelierState.drawing = null;
  atelierChanged(true); return true;
}

function atelierRedo() {
  if (!atelierState.future.length) return false;
  atelierState.past.push(atelierSnapshot());
  atelierState.objects = atelierState.future.pop();
  atelierState.selected = null; atelierState.drawing = null;
  atelierChanged(true); return true;
}

function atelierDeleteSelected() {
  if (!atelierState.selected) return false;
  const before = atelierSnapshot();
  const index = atelierState.objects.findIndex(object => object.id === atelierState.selected);
  if (index < 0) return false;
  atelierState.objects.splice(index, 1); atelierState.selected = null;
  atelierCommit(before); return true;
}

function atelierKey(key, modifiers = {}, source = "keyboard") {
  const state = atelierState;
  const merged = { control: Boolean(modifiers.control || state.modifiers.control), shift: Boolean(modifiers.shift || state.modifiers.shift), alt: Boolean(modifiers.alt || state.modifiers.alt) };
  atelierEmit(source, "key.down", { key, ...merged, target: state.keyTarget });
  const lower = key.toLowerCase();
  if (merged.control && lower === "z") { atelierUndo(); return; }
  if (merged.control && lower === "y") { atelierRedo(); return; }
  if (merged.control && lower === "s") { atelierEmit(source, "command", { command: "save" }); return; }
  if (key === "F1") { atelierEmit(source, "command", { command: "help" }); return; }
  if (key === "Backspace") {
    if (state.drawing?.kind === "quill") {
      if (state.drawing.points.length > 1) state.drawing.points.pop();
      atelierChanged(); return;
    }
    state.keyboardBuffer = state.keyboardBuffer.slice(0, -1); atelierChanged(); return;
  }
  if (key === "Delete") { atelierDeleteSelected(); return; }
  if (key === "Enter") {
    if (state.drawing?.kind === "quill") { atelierFinishQuill(false); return; }
    const text = state.keyboardBuffer;
    atelierEmit(source, "string.ready", { text });
    if (state.tool === "text" && text) {
      const before = atelierSnapshot();
      const object = atelierMakeObject("text", [state.cursor.x, state.cursor.y], [state.cursor.x, state.cursor.y], { ...state.config, text });
      state.objects.push(object); state.nextId += 1; state.selected = object.id;
      atelierCommit(before);
    }
    state.keyboardBuffer = ""; atelierChanged(); return;
  }
  if (["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(key)) {
    const step = state.config.snap ? state.config.grid : (merged.shift ? 10 : 1);
    const dx = key === "ArrowLeft" ? -step : key === "ArrowRight" ? step : 0;
    const dy = key === "ArrowUp" ? -step : key === "ArrowDown" ? step : 0;
    const point = [Math.max(0, Math.min(ATELIER_WIDTH, state.cursor.x + dx)), Math.max(0, Math.min(ATELIER_HEIGHT, state.cursor.y + dy))];
    atelierPointer(point, "hover", { device: "keyboard" }); return;
  }
  if (state.keyTarget === "tools" && !merged.control && !merged.alt) {
    const tools = { v: "selector", s: "sketch", q: "quill", r: "rectangle", c: "ellipse", l: "line", t: "text" };
    if (tools[lower]) { atelierSetTool(tools[lower]); return; }
    if (lower === "g") { state.config.gridVisible = !state.config.gridVisible; atelierChanged(true); return; }
    if (lower === "u") { atelierUndo(); return; }
  }
  if (key.length === 1) {
    state.keyboardBuffer += merged.shift ? key.toUpperCase() : key.toLowerCase();
    if (state.mode === ATELIER_SAMPLE) atelierEmit(source, "string.sample", { text: state.keyboardBuffer });
    atelierChanged();
  }
}

function atelierVqMouse() { return { ...atelierState.cursor, buttons: atelierState.buttons }; }
function atelierVsmLocator() { return { ...atelierVqMouse(), sampled: atelierState.mode === ATELIER_SAMPLE }; }
function atelierVrqString() { const text = atelierState.keyboardBuffer; atelierState.keyboardBuffer = ""; atelierChanged(); return text; }
function atelierSetMode(mode) { if (![ATELIER_REQUEST, ATELIER_SAMPLE].includes(mode)) throw new Error("Input mode must be REQUEST or SAMPLE"); atelierState.mode = mode; atelierChanged(); }

function atelierDrawPath(context, object) {
  const points = object.points;
  if (!points.length) return;
  context.beginPath(); context.moveTo(points[0].x, points[0].y);
  if (object.kind === "quill" && object.smooth && points.length > 2) {
    for (let index = 1; index < points.length - 1; index += 1) {
      const midpointX = (points[index].x + points[index + 1].x) / 2;
      const midpointY = (points[index].y + points[index + 1].y) / 2;
      context.quadraticCurveTo(points[index].x, points[index].y, midpointX, midpointY);
    }
    context.lineTo(points.at(-1).x, points.at(-1).y);
  } else for (const point of points.slice(1)) context.lineTo(point.x, point.y);
  if (object.closed) context.closePath();
}

function atelierDrawObject(context, object, selected = false) {
  context.save();
  context.strokeStyle = object.stroke || "#17233b";
  context.fillStyle = object.fill || "#62d9ff";
  context.lineWidth = object.width || 3;
  context.lineCap = "round"; context.lineJoin = "round";
  if (object.kind === "rectangle") {
    context.beginPath();
    if (object.cornerRadius > 0 && typeof context.roundRect === "function") context.roundRect(object.x, object.y, object.w, object.h, Math.min(object.cornerRadius, object.w / 2, object.h / 2));
    else context.rect(object.x, object.y, object.w, object.h);
  } else if (object.kind === "ellipse") {
    context.beginPath(); context.ellipse(object.x + object.w / 2, object.y + object.h / 2, object.w / 2, object.h / 2, 0, 0, Math.PI * 2);
  } else if (object.kind === "line") {
    context.beginPath(); context.moveTo(object.x1, object.y1); context.lineTo(object.x2, object.y2);
  } else if (object.kind === "text") {
    context.font = `${object.fontSize}px monospace`; context.textBaseline = "alphabetic";
    if (!object.hollow) { context.strokeText(object.text, object.x, object.y); }
    context.fillStyle = object.stroke; context.fillText(object.text, object.x, object.y);
  } else if (object.kind === "sketch" && object.pressureEnabled) {
    const points = object.points;
    for (let index = 1; index < points.length; index += 1) {
      context.beginPath(); context.moveTo(points[index - 1].x, points[index - 1].y); context.lineTo(points[index].x, points[index].y);
      context.lineWidth = Math.max(0.5, object.width * (0.35 + 1.3 * points[index].pressure)); context.stroke();
    }
  } else if (object.points) atelierDrawPath(context, object);
  if (!["text", "line"].includes(object.kind) && !(object.kind === "sketch" && object.pressureEnabled)) {
    if (!object.hollow && object.kind !== "sketch") context.fill();
    context.stroke();
  } else if (object.kind === "line") context.stroke();
  if (object.kind === "quill") {
    context.fillStyle = object.stroke;
    object.points.forEach(point => { context.beginPath(); context.arc(point.x, point.y, 2.5, 0, Math.PI * 2); context.fill(); });
  }
  if (selected) {
    const bounds = atelierObjectBounds(object);
    context.strokeStyle = "#a40000"; context.lineWidth = 1; context.setLineDash([6, 4]);
    context.strokeRect(bounds.x - 4, bounds.y - 4, bounds.w + 8, bounds.h + 8);
  }
  context.restore();
}

function atelierRender(canvas, exportMode = false) {
  const context = canvas.getContext("2d");
  const state = atelierState;
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = "#ffffff"; context.fillRect(0, 0, canvas.width, canvas.height);
  if (state.config.gridVisible) {
    context.fillStyle = "#c8d1d1";
    for (let x = 0; x <= canvas.width; x += state.config.grid) for (let y = 0; y <= canvas.height; y += state.config.grid) context.fillRect(x, y, 1, 1);
  }
  state.objects.forEach(object => { if (state.layers[object.layer] !== false) atelierDrawObject(context, object, !exportMode && object.id === state.selected); });
  if (state.drawing && ["sketch", "rectangle", "ellipse", "line"].includes(state.drawing.kind)) {
    const drawing = state.drawing;
    const preview = atelierMakeObject(drawing.kind, drawing.start, drawing.current, state.config, drawing.points, drawing.modifiers);
    atelierDrawObject(context, preview);
  }
  if (state.drawing?.kind === "quill") {
    const preview = atelierMakeObject("quill", [0, 0], [0, 0], state.config, state.drawing.points, { closed: false });
    atelierDrawObject(context, preview);
  }
  if (!exportMode) {
    const screen = state.config.screen;
    context.save(); context.strokeStyle = "#008a9a"; context.lineWidth = 1; context.setLineDash([10, 5]);
    context.strokeRect(screen.x0 * canvas.width, screen.y0 * canvas.height, (screen.x1 - screen.x0) * canvas.width, (screen.y1 - screen.y0) * canvas.height); context.restore();
    const cursor = state.cursor;
    context.save(); context.strokeStyle = state.device === "tablet" ? "#a40000" : "#14145f"; context.lineWidth = 1;
    context.beginPath(); context.moveTo(cursor.x - 10, cursor.y); context.lineTo(cursor.x + 10, cursor.y); context.moveTo(cursor.x, cursor.y - 10); context.lineTo(cursor.x, cursor.y + 10); context.stroke();
    context.font = "11px monospace"; context.fillStyle = "#333"; context.fillText(`${state.device.toUpperCase()} ${Math.round(cursor.x)},${Math.round(cursor.y)}`, Math.min(canvas.width - 170, cursor.x + 13), Math.max(14, cursor.y - 12));
    if (!state.objects.length && !state.drawing) {
      context.font = "18px monospace"; context.fillStyle = "#718080"; context.textAlign = "center";
      context.fillText("Choose Sketch, then draw with the virtual tablet or mouse", canvas.width / 2, canvas.height / 2);
      context.textAlign = "left";
    }
  }
}

function atelierExportDocument() {
  return {
    schema: "cern-gem-console/atelier-document-v1", canvas: { width: ATELIER_WIDTH, height: ATELIER_HEIGHT },
    objects: JSON.parse(JSON.stringify(atelierState.objects)), layers: { ...atelierState.layers },
    activeLayer: atelierState.activeLayer, config: JSON.parse(JSON.stringify(atelierState.config)),
    compatibility: "Original Atelier JSON vectors; separate exporters produce specification-based .GEM, .COO, and .EPS",
  };
}

function atelierSVG() {
  const escape = value => String(value).replace(/[&<>"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" })[character]);
  const lines = [`<svg xmlns="http://www.w3.org/2000/svg" width="${ATELIER_WIDTH}" height="${ATELIER_HEIGHT}" viewBox="0 0 ${ATELIER_WIDTH} ${ATELIER_HEIGHT}">`, "<title>Atelier vector drawing</title>", '<rect width="100%" height="100%" fill="white"/>'];
  for (const object of atelierState.objects) {
    if (atelierState.layers[object.layer] === false) continue;
    const stroke = escape(object.stroke), fill = object.hollow ? "none" : escape(object.fill), width = object.width;
    if (object.kind === "rectangle") lines.push(`<rect x="${object.x}" y="${object.y}" width="${object.w}" height="${object.h}" rx="${object.cornerRadius}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`);
    else if (object.kind === "ellipse") lines.push(`<ellipse cx="${object.x + object.w / 2}" cy="${object.y + object.h / 2}" rx="${object.w / 2}" ry="${object.h / 2}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`);
    else if (object.kind === "line") lines.push(`<line x1="${object.x1}" y1="${object.y1}" x2="${object.x2}" y2="${object.y2}" stroke="${stroke}" stroke-width="${width}" stroke-linecap="round"/>`);
    else if (object.kind === "text") lines.push(`<text x="${object.x}" y="${object.y}" fill="${stroke}" font-family="monospace" font-size="${object.fontSize}">${escape(object.text)}</text>`);
    else if (object.kind === "quill") {
      const points = object.points;
      let path = `M ${points[0].x} ${points[0].y}`;
      if (object.smooth && points.length > 2) {
        for (let index = 1; index < points.length - 1; index += 1) path += ` Q ${points[index].x} ${points[index].y} ${(points[index].x + points[index + 1].x) / 2} ${(points[index].y + points[index + 1].y) / 2}`;
        path += ` L ${points.at(-1).x} ${points.at(-1).y}`;
      } else for (const point of points.slice(1)) path += ` L ${point.x} ${point.y}`;
      if (object.closed) path += " Z";
      lines.push(`<path d="${path}" fill="${fill}" stroke="${stroke}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`);
    } else if (object.kind === "sketch") {
      for (let index = 1; index < object.points.length; index += 1) {
        const a = object.points[index - 1], b = object.points[index], segmentWidth = object.pressureEnabled ? Math.max(0.5, width * (0.35 + 1.3 * b.pressure)) : width;
        lines.push(`<path d="M ${a.x} ${a.y} L ${b.x} ${b.y}" fill="none" stroke="${stroke}" stroke-width="${segmentWidth}" stroke-linecap="round"/>`);
      }
    }
  }
  lines.push("</svg>");
  return lines.join("\n") + "\n";
}

function atelierValidateDocument(documentValue) {
  if (!documentValue || documentValue.schema !== "cern-gem-console/atelier-document-v1") throw new Error("Not an Atelier document-v1 file");
  if (!Array.isArray(documentValue.objects) || documentValue.objects.length > 5000) throw new Error("Atelier document contains too many or invalid objects");
  const kinds = new Set(["selector", "sketch", "quill", "rectangle", "ellipse", "line", "text"]);
  const finite = value => typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= 100000;
  const coordinate = value => { if (!finite(value)) throw new Error("Invalid vector coordinate"); return value; };
  for (const object of documentValue.objects) {
    if (!object || !kinds.has(object.kind) || object.kind === "selector") throw new Error("Unsupported vector object");
    for (const key of ["x", "y", "w", "h", "x1", "y1", "x2", "y2", "fontSize"]) if (object[key] !== undefined) coordinate(object[key]);
    for (const key of ["stroke", "fill"]) if (object[key] !== undefined && !/^#[0-9a-fA-F]{6}$/.test(object[key])) throw new Error("Invalid vector color");
    if (object.points) {
      if (!Array.isArray(object.points) || object.points.length > 20000) throw new Error("Invalid point list");
      object.points.forEach(point => { coordinate(point.x); coordinate(point.y); if (point.pressure !== undefined && (!finite(point.pressure) || point.pressure < 0 || point.pressure > 1)) throw new Error("Invalid pressure"); });
    }
    if (object.kind === "text" && (typeof object.text !== "string" || object.text.length > 10000)) throw new Error("Invalid text element");
  }
  const config = { ...atelierDefaultConfig(), ...(documentValue.config || {}) };
  config.work = atelierRect(config.work.x0, config.work.y0, config.work.x1, config.work.y1);
  config.screen = atelierRect(config.screen.x0, config.screen.y0, config.screen.x1, config.screen.y1);
  return { ...documentValue, config, objects: JSON.parse(JSON.stringify(documentValue.objects)) };
}

function atelierLoadDocument(documentValue) {
  const loaded = atelierValidateDocument(documentValue);
  atelierState.objects = loaded.objects;
  atelierState.config = loaded.config;
  atelierState.layers = { 1: true, 2: true, 3: true, ...(loaded.layers || {}) };
  atelierState.activeLayer = loaded.activeLayer || loaded.config.layer || 1;
  atelierState.nextId = Math.max(0, ...loaded.objects.map(object => Number(String(object.id).replace(/\D/g, "")) || 0)) + 1;
  atelierState.selected = null; atelierState.drawing = null; atelierState.past = []; atelierState.future = [];
  atelierChanged(true);
}

function atelierLoadSaved() {
  if (typeof window.localStorage === "undefined") return;
  try {
    const saved = JSON.parse(window.localStorage.getItem("cern-gem-atelier-v1") || "null");
    if (saved) atelierLoadDocument(saved);
  } catch { /* Invalid local documents are ignored rather than executed. */ }
}

window.Atelier = {
  get state() { return atelierState; }, profiles: ATELIER_PROFILES, width: ATELIER_WIDTH, height: ATELIER_HEIGHT,
  REQUEST: ATELIER_REQUEST, SAMPLE: ATELIER_SAMPLE, mapPoint: atelierMapPoint, axisLines: atelierAxisLines,
  snapPoint: atelierSnapPoint, shapeBounds: atelierShapeBounds, snapLine: atelierSnapLine,
  pointer: atelierPointer, setTool: atelierSetTool, finishQuill: atelierFinishQuill, undo: atelierUndo, redo: atelierRedo,
  deleteSelected: atelierDeleteSelected, key: atelierKey, vqMouse: atelierVqMouse, vsmLocator: atelierVsmLocator,
  vrqString: atelierVrqString, setMode: atelierSetMode, render: atelierRender, emit: atelierEmit,
  exportDocument: atelierExportDocument, exportSVG: atelierSVG, validateDocument: atelierValidateDocument,
  loadDocument: atelierLoadDocument, loadSaved: atelierLoadSaved, changed: atelierChanged,
};
