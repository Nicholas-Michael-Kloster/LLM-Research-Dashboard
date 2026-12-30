"use strict";

function atelierModifiers(event) {
  const latches = Atelier.state.modifiers;
  return { control: Boolean(event.ctrlKey || latches.control), shift: Boolean(event.shiftKey || latches.shift), alt: Boolean(event.altKey || latches.alt) };
}

function atelierPressure(event) {
  return event.pressure > 0 ? event.pressure : Atelier.state.config.pressure;
}

function atelierDownload(content, type, filename) {
  const blob = content instanceof Blob ? content : new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url; anchor.download = filename; document.body.append(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function atelierExportJSON() {
  window.CernConsole.downloadJSON(Atelier.exportDocument(), "atelier-drawing.json");
}

function atelierRenderTablet() {
  const canvas = $("#atelier-tablet-canvas");
  if (!canvas) return;
  const context = canvas.getContext("2d");
  const state = Atelier.state, config = state.config, work = config.work;
  context.fillStyle = "#d7d7cf"; context.fillRect(0, 0, canvas.width, canvas.height);
  context.strokeStyle = "#a4a99f"; context.lineWidth = 1;
  for (let x = 20; x < canvas.width; x += 20) { context.beginPath(); context.moveTo(x, 35); context.lineTo(x, canvas.height - 20); context.stroke(); }
  for (let y = 40; y < canvas.height; y += 20) { context.beginPath(); context.moveTo(20, y); context.lineTo(canvas.width - 20, y); context.stroke(); }
  context.fillStyle = "#333"; context.font = "12px monospace";
  context.fillText(`${ATELIER_PROFILE_NAME(config.profile)} / UPPER-LEFT ORIGIN`, 20, 20);
  const x = work.x0 * canvas.width, y = work.y0 * canvas.height;
  const width = (work.x1 - work.x0) * canvas.width, height = (work.y1 - work.y0) * canvas.height;
  context.fillStyle = "#62d9ff30"; context.fillRect(x, y, width, height);
  context.strokeStyle = "#007e8a"; context.lineWidth = 2; context.setLineDash([7, 4]); context.strokeRect(x, y, width, height); context.setLineDash([]);
  context.fillStyle = "#006773"; context.fillText("WORK AREA", Math.min(canvas.width - 100, x + 6), Math.max(50, y + 18));
  const rawX = state.raw.x * canvas.width, rawY = state.raw.y * canvas.height;
  context.strokeStyle = "#a40000"; context.lineWidth = 1.5;
  context.beginPath(); context.moveTo(rawX - 10, rawY); context.lineTo(rawX + 10, rawY); context.moveTo(rawX, rawY - 10); context.lineTo(rawX, rawY + 10); context.stroke();
  context.fillStyle = "#a40000"; context.fillText(`${state.raw.x.toFixed(3)}, ${state.raw.y.toFixed(3)}`, Math.min(canvas.width - 120, rawX + 12), Math.max(52, rawY - 10));
  const profile = Atelier.profiles[config.profile];
  context.fillStyle = "#444"; context.font = "11px monospace";
  context.fillText(`${profile.xTenths / 10} × ${profile.yTenths / 10} in · ${profile.maxLpi} LPI max${profile.swapAxes ? " · X/Y swapped" : ""}`, 20, canvas.height - 8);
}

function ATELIER_PROFILE_NAME(name) {
  return Atelier.profiles[name]?.name.toUpperCase() || "VIRTUAL TABLET";
}

function atelierRenderMouse() {
  const canvas = $("#atelier-mouse-canvas");
  if (!canvas) return;
  const context = canvas.getContext("2d"), state = Atelier.state;
  context.fillStyle = "#101b28"; context.fillRect(0, 0, canvas.width, canvas.height);
  context.strokeStyle = "#28445c";
  for (let x = 0; x < canvas.width; x += 40) { context.beginPath(); context.moveTo(x, 0); context.lineTo(x, canvas.height); context.stroke(); }
  for (let y = 0; y < canvas.height; y += 40) { context.beginPath(); context.moveTo(0, y); context.lineTo(canvas.width, y); context.stroke(); }
  context.font = "13px monospace"; context.fillStyle = "#b9edff"; context.fillText("RELATIVE MOUSE / MOVE INSIDE THIS PAD", 18, 24);
  const { x, y } = state.mouse;
  context.strokeStyle = "#fff"; context.lineWidth = 2;
  context.beginPath(); context.moveTo(x, y); context.lineTo(x, y + 18); context.lineTo(x + 5, y + 13); context.lineTo(x + 10, y + 21); context.lineTo(x + 13, y + 18); context.lineTo(x + 8, y + 11); context.lineTo(x + 14, y + 8); context.closePath(); context.stroke();
  context.fillStyle = state.buttons & 1 ? "#62ff70" : "#6b7c8c"; context.fillRect(18, canvas.height - 35, 14, 14);
  context.fillStyle = "#d4e2ef"; context.fillText(state.buttons & 1 ? "LEFT DOWN / DRAGGING" : "LEFT UP · wheel adjusts zoom", 42, canvas.height - 23);
}

function atelierRenderEvents() {
  const events = Atelier.state.events.slice(-9).reverse();
  $("#atelier-event-rows").innerHTML = events.map(event => `<tr><td>${event.sequence}</td><td>${window.CernConsole.escapeHTML(event.device)}</td><td>${window.CernConsole.escapeHTML(event.type)}</td><td>${Math.round(event.cursor.x)},${Math.round(event.cursor.y)}</td><td>${window.CernConsole.escapeHTML(event.mode)}</td></tr>`).join("");
}

function atelierRefresh() {
  if (!$("#atelier-canvas")) return;
  const state = Atelier.state;
  Atelier.render($("#atelier-canvas"));
  atelierRenderTablet(); atelierRenderMouse(); atelierRenderEvents();
  $$("[data-atelier-tool]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.atelierTool === state.tool)));
  $("#atelier-undo").disabled = !state.past.length;
  $("#atelier-redo").disabled = !state.future.length;
  $("#atelier-delete").disabled = !state.selected;
  $("#atelier-finish-quill").disabled = state.drawing?.kind !== "quill";
  $("#atelier-close-quill").disabled = state.drawing?.kind !== "quill";
  $("#atelier-key-buffer").value = state.keyboardBuffer;
  $("#atelier-object-count").textContent = `${state.objects.length} vector elements · ${state.selected || "no selection"}`;
  $("#atelier-coordinate-status").textContent = `RAW ${state.raw.x.toFixed(3)},${state.raw.y.toFixed(3)} · SCREEN ${state.cursor.x.toFixed(1)},${state.cursor.y.toFixed(1)} · ${state.device.toUpperCase()} · ${state.mode === Atelier.REQUEST ? "REQUEST" : "SAMPLE"}`;
  $("#atelier-mapping-readout").textContent = `WORK ${atelierPercentRect(state.config.work)} → SCREEN ${atelierPercentRect(state.config.screen)} · ${state.config.aspect === "preserve" ? "aspect preserved" : "independent X/Y scaling"}`;
  $("#atelier-zoom-label").textContent = `${state.config.zoom}%`;
  $("#atelier-canvas").style.width = `${state.config.zoom}%`;
  $$("[data-modifier]").forEach(button => button.setAttribute("aria-pressed", String(state.modifiers[button.dataset.modifier])));
  const fields = {
    "atelier-stroke": state.config.stroke, "atelier-fill": state.config.fill, "atelier-width": state.config.width,
    "atelier-corner-radius": state.config.cornerRadius, "atelier-font-size": state.config.fontSize,
    "atelier-pressure": state.config.pressure, "atelier-grid-size": state.config.grid,
    "atelier-mouse-gain": state.config.mouseGain, "atelier-tablet-profile": state.config.profile,
    "atelier-aspect": state.config.aspect, "atelier-key-target": state.keyTarget,
  };
  for (const [id, value] of Object.entries(fields)) {
    const input = document.getElementById(id);
    if (input && document.activeElement !== input) input.value = value;
  }
  ["hollow", "pressureEnabled", "snap", "gridVisible", "clip"].forEach(key => {
    const input = document.getElementById(`atelier-${key.replace(/[A-Z]/g, letter => "-" + letter.toLowerCase())}`);
    if (input) input.checked = Boolean(state.config[key]);
  });
  $("#atelier-smooth-quill").checked = state.config.smoothQuill;
  $("#atelier-mode").value = String(state.mode);
  $("#atelier-layer").value = String(state.activeLayer);
  [1, 2, 3].forEach(layer => { $(`#atelier-layer-${layer}`).checked = state.layers[layer] !== false; });
  ["x0", "y0", "x1", "y1"].forEach(key => {
    ["work", "screen"].forEach(area => {
      const input = document.getElementById(`atelier-${area}-${key}`);
      if (input && document.activeElement !== input) input.value = Math.round(state.config[area][key] * 1000) / 10;
    });
  });
}

function atelierPercentRect(rectangle) {
  return `${(rectangle.x0 * 100).toFixed(0)},${(rectangle.y0 * 100).toFixed(0)} → ${(rectangle.x1 * 100).toFixed(0)},${(rectangle.y1 * 100).toFixed(0)}%`;
}

function atelierTabletPoint(event) {
  const rectangle = event.currentTarget.getBoundingClientRect();
  const raw = { x: (event.clientX - rectangle.left) / rectangle.width, y: (event.clientY - rectangle.top) / rectangle.height };
  Atelier.state.raw = raw;
  const mapped = Atelier.mapPoint(raw.x, raw.y, Atelier.state.config.work, Atelier.state.config.screen, { aspect: Atelier.state.config.aspect, clip: Atelier.state.config.clip });
  return { point: [mapped.x, mapped.y], inside: mapped.inside };
}

function atelierScreenPoint(event) {
  const canvas = $("#atelier-canvas"), rectangle = canvas.getBoundingClientRect();
  return [(event.clientX - rectangle.left) / rectangle.width * canvas.width, (event.clientY - rectangle.top) / rectangle.height * canvas.height];
}

function atelierBindPointerSurface(selector, mapper, device) {
  const surface = $(selector);
  let down = false;
  let quillAnchorCount = -1;
  const send = (event, phase) => {
    const mapped = mapper(event);
    const point = mapped.point || mapped;
    Atelier.pointer(point, phase, { ...atelierModifiers(event), pressure: atelierPressure(event), device, inside: mapped.inside });
  };
  surface.addEventListener("pointerdown", event => {
    if (event.button !== 0 || Atelier.state.tool === "quill") return;
    event.preventDefault(); down = true; Atelier.state.buttons |= 1;
    surface.setPointerCapture(event.pointerId); send(event, "down");
  });
  surface.addEventListener("pointermove", event => {
    if (device === "tablet") {
      const mapped = mapper(event); Atelier.state.raw = mapped.raw || Atelier.state.raw;
    }
    send(event, down ? "move" : "hover");
  });
  const release = event => {
    if (!down) return;
    event.preventDefault(); down = false; Atelier.state.buttons &= ~1; send(event, "up");
  };
  surface.addEventListener("pointerup", release);
  surface.addEventListener("pointercancel", release);
  surface.addEventListener("click", event => {
    if (Atelier.state.tool !== "quill" || event.detail !== 1) return;
    quillAnchorCount = Atelier.state.drawing?.points.length || 0;
    send(event, "down");
  });
  surface.addEventListener("dblclick", event => {
    event.preventDefault();
    if (Atelier.state.drawing?.kind === "quill" && Atelier.state.drawing.points.length === quillAnchorCount + 1) Atelier.state.drawing.points.pop();
    Atelier.finishQuill(true);
  });
  surface.addEventListener("contextmenu", event => event.preventDefault());
}

function atelierBindMouse() {
  const surface = $("#atelier-mouse-canvas");
  let last = null;
  const locate = event => {
    const rectangle = surface.getBoundingClientRect();
    Atelier.state.mouse = { x: Math.max(0, Math.min(surface.width, event.clientX - rectangle.left)), y: Math.max(0, Math.min(surface.height, event.clientY - rectangle.top)) };
  };
  surface.addEventListener("pointerdown", event => {
    if (event.button !== 0 || Atelier.state.tool === "quill") return;
    event.preventDefault(); locate(event); last = { x: event.clientX, y: event.clientY };
    Atelier.state.mouse.quillAnchorCount = Atelier.state.drawing?.points.length || 0;
    Atelier.state.mouseDown = true; Atelier.state.buttons |= 1;
    surface.setPointerCapture(event.pointerId);
    Atelier.pointer([Atelier.state.cursor.x, Atelier.state.cursor.y], "down", { ...atelierModifiers(event), device: "mouse" });
  });
  surface.addEventListener("pointermove", event => {
    locate(event);
    if (last) {
      const gain = Atelier.state.config.mouseGain;
      const next = [Math.max(0, Math.min(Atelier.width, Atelier.state.cursor.x + (event.clientX - last.x) * gain)), Math.max(0, Math.min(Atelier.height, Atelier.state.cursor.y + (event.clientY - last.y) * gain))];
      Atelier.pointer(next, Atelier.state.mouseDown ? "move" : "hover", { ...atelierModifiers(event), device: "mouse" });
      last = { x: event.clientX, y: event.clientY };
    } else Atelier.changed();
  });
  surface.addEventListener("pointerenter", event => { if (!Atelier.state.mouseDown) last = { x: event.clientX, y: event.clientY }; });
  surface.addEventListener("pointerleave", () => { if (!Atelier.state.mouseDown) last = null; });
  const release = event => {
    if (!Atelier.state.mouseDown) return;
    locate(event); last = null; Atelier.state.mouseDown = false; Atelier.state.buttons &= ~1;
    Atelier.pointer([Atelier.state.cursor.x, Atelier.state.cursor.y], "up", { ...atelierModifiers(event), device: "mouse" });
  };
  surface.addEventListener("pointerup", release);
  surface.addEventListener("pointercancel", release);
  surface.addEventListener("click", event => {
    if (Atelier.state.tool !== "quill" || event.detail !== 1) return;
    Atelier.state.mouse.quillAnchorCount = Atelier.state.drawing?.points.length || 0;
    Atelier.pointer([Atelier.state.cursor.x, Atelier.state.cursor.y], "down", { ...atelierModifiers(event), device: "mouse" });
  });
  surface.addEventListener("dblclick", () => {
    if (Atelier.state.drawing?.kind === "quill" && Atelier.state.drawing.points.length === Atelier.state.mouse.quillAnchorCount + 1) Atelier.state.drawing.points.pop();
    Atelier.finishQuill(true);
  });
  surface.addEventListener("wheel", event => {
    event.preventDefault();
    Atelier.state.config.zoom = Math.max(25, Math.min(400, Atelier.state.config.zoom + (event.deltaY > 0 ? -10 : 10)));
    Atelier.emit("mouse", "wheel", { zoom: Atelier.state.config.zoom }); Atelier.changed(true);
  }, { passive: false });
  surface.addEventListener("contextmenu", event => event.preventDefault());
}

function atelierBuildKeyboard() {
  const rows = [
    ["Esc", "F1", "F2", "F3", "F4", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "Backspace"],
    ["Tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "[", "]", "Enter"],
    ["Caps", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "'", "Delete"],
    ["Shift", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "ArrowUp"],
    ["Control", "Alt", "Space", "ArrowLeft", "ArrowDown", "ArrowRight"],
  ];
  const aliases = { Caps: "CapsLock", Space: " ", Control: "Control" };
  const container = $("#atelier-keyboard");
  rows.forEach(keys => {
    const row = document.createElement("div"); row.className = "key-row";
    keys.forEach(label => {
      const button = document.createElement("button");
      const key = aliases[label] || label;
      button.textContent = label === "Space" ? "Space" : label;
      button.dataset.key = key;
      if (["Shift", "Control", "Alt"].includes(label)) {
        button.dataset.modifier = label.toLowerCase();
        button.setAttribute("aria-pressed", "false");
      }
      if (["Backspace", "Enter", "Delete", "Space"].includes(label)) button.classList.add("key-wide");
      if (label === "Space") button.classList.add("key-space");
      button.addEventListener("click", () => {
        if (button.dataset.modifier) {
          const modifier = button.dataset.modifier;
          Atelier.state.modifiers[modifier] = !Atelier.state.modifiers[modifier];
          Atelier.emit("keyboard", "modifier", { modifier, active: Atelier.state.modifiers[modifier] });
          Atelier.changed();
        } else Atelier.key(key, {}, "keyboard");
      });
      row.append(button);
    });
    container.append(row);
  });
}

function atelierBindConfig() {
  const bind = (id, key, parser = value => value, eventName = "change") => {
    $(id).addEventListener(eventName, event => {
      try {
        Atelier.state.config[key] = parser(event.target.type === "checkbox" ? event.target.checked : event.target.value);
        Atelier.changed(true);
      } catch (error) { window.CernConsole.showToast(error.message); atelierRefresh(); }
    });
  };
  bind("#atelier-stroke", "stroke"); bind("#atelier-fill", "fill"); bind("#atelier-hollow", "hollow");
  bind("#atelier-width", "width", Number); bind("#atelier-corner-radius", "cornerRadius", Number);
  bind("#atelier-font-size", "fontSize", Number); bind("#atelier-pressure", "pressure", Number);
  bind("#atelier-pressure-enabled", "pressureEnabled"); bind("#atelier-smooth-quill", "smoothQuill");
  bind("#atelier-grid-size", "grid", value => Math.max(1, Math.min(200, Number(value))));
  bind("#atelier-snap", "snap"); bind("#atelier-grid-visible", "gridVisible"); bind("#atelier-clip", "clip");
  bind("#atelier-aspect", "aspect"); bind("#atelier-tablet-profile", "profile");
  bind("#atelier-mouse-gain", "mouseGain", Number);
  $("#atelier-text-content").addEventListener("input", event => { Atelier.state.config.text = event.target.value; Atelier.changed(true); });
  $("#atelier-mode").addEventListener("change", event => Atelier.setMode(Number(event.target.value)));
  $("#atelier-key-target").addEventListener("change", event => { Atelier.state.keyTarget = event.target.value; Atelier.changed(); });
  $("#atelier-layer").addEventListener("change", event => {
    Atelier.state.activeLayer = Number(event.target.value); Atelier.state.config.layer = Atelier.state.activeLayer; Atelier.changed(true);
  });
  [1, 2, 3].forEach(layer => $(`#atelier-layer-${layer}`).addEventListener("change", event => { Atelier.state.layers[layer] = event.target.checked; Atelier.changed(true); }));
  ["x0", "y0", "x1", "y1"].forEach(key => {
    ["work", "screen"].forEach(area => {
      $(`#atelier-${area}-${key}`).addEventListener("change", event => {
        const previous = { ...Atelier.state.config[area] };
        try {
          const next = { ...previous, [key]: Number(event.target.value) / 100 };
          const mapped = Atelier.mapPoint(0.5, 0.5, Atelier.state.config.work, Atelier.state.config.screen, { aspect: Atelier.state.config.aspect });
          if (area === "work") Atelier.state.config.work = next; else Atelier.state.config.screen = next;
          Atelier.mapPoint(mapped.x / Atelier.width, mapped.y / Atelier.height, Atelier.state.config.work, Atelier.state.config.screen, { aspect: Atelier.state.config.aspect });
          Atelier.changed(true);
        } catch (error) {
          Atelier.state.config[area] = previous; event.target.value = previous[key] * 100;
          window.CernConsole.showToast(error.message);
        }
      });
    });
  });
  $("#atelier-mapping-preset").addEventListener("change", event => {
    const state = Atelier.state;
    const presets = {
      full: { work: [0, 0, 1, 1], screen: [0, 0, 1, 1] },
      center: { work: [0.25, 0.25, 0.75, 0.75], screen: [0, 0, 1, 1] },
      left: { work: [0, 0, 0.5, 1], screen: [0, 0, 1, 1] },
      right: { work: [0, 0, 1, 1], screen: [0.5, 0, 1, 1] },
      quadrant: { work: [0.5, 0.5, 1, 1], screen: [0.5, 0.5, 1, 1] },
    };
    const preset = presets[event.target.value];
    if (preset) {
      state.config.work = { x0: preset.work[0], y0: preset.work[1], x1: preset.work[2], y1: preset.work[3] };
      state.config.screen = { x0: preset.screen[0], y0: preset.screen[1], x1: preset.screen[2], y1: preset.screen[3] };
      Atelier.changed(true);
    }
  });
}

function atelierBindActions() {
  $$('[data-atelier-tool]').forEach(button => button.addEventListener("click", () => Atelier.setTool(button.dataset.atelierTool)));
  $("#atelier-undo").addEventListener("click", Atelier.undo);
  $("#atelier-redo").addEventListener("click", Atelier.redo);
  $("#atelier-delete").addEventListener("click", Atelier.deleteSelected);
  $("#atelier-finish-quill").addEventListener("click", () => Atelier.finishQuill(false));
  $("#atelier-close-quill").addEventListener("click", () => Atelier.finishQuill(true));
  $("#atelier-new").addEventListener("click", () => {
    const before = JSON.parse(JSON.stringify(Atelier.state.objects));
    Atelier.state.objects = []; Atelier.state.selected = null; Atelier.state.drawing = null;
    Atelier.state.past.push(before); Atelier.state.future = []; Atelier.changed(true);
  });
  $("#atelier-export-json").addEventListener("click", atelierExportJSON);
  $("#atelier-export-svg").addEventListener("click", () => atelierDownload(Atelier.exportSVG(), "image/svg+xml", "atelier-drawing.svg"));
  $("#atelier-export-gem").addEventListener("click", () => atelierDownload(AtelierFormats.gemBytes(Atelier.exportDocument()), "application/x-gem", "atelier-drawing.gem"));
  $("#atelier-export-coo").addEventListener("click", () => atelierDownload(AtelierFormats.postScript(Atelier.exportDocument(), false), "application/postscript", "atelier-drawing.coo"));
  $("#atelier-export-eps").addEventListener("click", () => atelierDownload(AtelierFormats.postScript(Atelier.exportDocument(), true), "application/postscript", "atelier-drawing.eps"));
  $("#atelier-export-png").addEventListener("click", () => {
    const canvas = $("#atelier-canvas"); Atelier.render(canvas, true);
    canvas.toBlob(blob => { if (blob) atelierDownload(blob, "image/png", "atelier-drawing.png"); Atelier.render(canvas); }, "image/png");
  });
  $("#atelier-export-events").addEventListener("click", () => window.CernConsole.downloadJSON({ schema: "cern-gem-console/atelier-events-v1", events: Atelier.state.events }, "atelier-input-events.json"));
  $("#atelier-import").addEventListener("click", () => { $("#atelier-import-file").value = ""; $("#atelier-import-file").click(); });
  $("#atelier-import-file").addEventListener("change", async event => {
    const file = event.target.files[0];
    if (!file) return;
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error("Atelier imports are limited to 5 MiB");
      const name = file.name.toLocaleLowerCase();
      const bytes = new Uint8Array(await file.arrayBuffer());
      const text = new TextDecoder().decode(bytes);
      let documentValue;
      if (name.endsWith(".gem") || (bytes[0] === 0xFF && bytes[1] === 0xFF)) documentValue = AtelierFormats.readGem(bytes);
      else if (name.endsWith(".coo") || name.endsWith(".eps") || text.trimStart().startsWith("%!PS-Adobe")) documentValue = AtelierFormats.readPostScript(text);
      else documentValue = JSON.parse(text);
      Atelier.loadDocument(documentValue); window.CernConsole.showToast("Atelier drawing imported.");
    } catch (error) { window.CernConsole.showToast(`Import failed: ${error.message}`); }
  });
  $$('[data-input-tab]').forEach(button => button.addEventListener("click", () => {
    $$('[data-input-tab]').forEach(tab => tab.setAttribute("aria-selected", String(tab === button)));
    $$('[data-input-panel]').forEach(panel => { panel.hidden = panel.dataset.inputPanel !== button.dataset.inputTab; });
  }));
  document.addEventListener("keydown", event => {
    if (window.CernConsole.state.activeWindow !== "atelier" || event.altKey || event.target.closest("input,textarea,select,button,a,[contenteditable]")) return;
    const keys = ["Backspace", "Delete", "Enter", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "F1", " ", "Tab"];
    if (event.key.length === 1 || keys.includes(event.key) || ((event.ctrlKey || Atelier.state.modifiers.control) && ["z", "y", "s"].includes(event.key.toLowerCase()))) {
      event.preventDefault(); Atelier.key(event.key, atelierModifiers(event), "physical-keyboard");
    }
  });
  window.addEventListener("atelier-input", event => {
    if (event.detail.type !== "command") return;
    if (event.detail.detail.command === "save") atelierExportJSON();
    if (event.detail.detail.command === "help") {
      $("#atelier-references").open = true;
      $("#atelier-references").scrollIntoView({ block: "nearest" });
    }
  });
}

function initializeAtelier() {
  if (!$("#window-atelier")) return;
  Atelier.loadSaved();
  atelierBuildKeyboard();
  atelierBindPointerSurface("#atelier-tablet-canvas", atelierTabletPoint, "tablet");
  atelierBindPointerSurface("#atelier-canvas", atelierScreenPoint, "screen-mouse");
  atelierBindMouse();
  atelierBindConfig();
  atelierBindActions();
  window.addEventListener("atelier-render", atelierRefresh);
  atelierRefresh();
}

window.AtelierUI = { initialize: initializeAtelier, refresh: atelierRefresh };
