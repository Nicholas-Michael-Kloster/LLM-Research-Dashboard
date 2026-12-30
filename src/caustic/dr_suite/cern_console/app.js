"use strict";

const $ = selector => document.querySelector(selector);
const $$ = selector => Array.from(document.querySelectorAll(selector));
const state = {
  catalog: null,
  opened: new Set(["overview"]),
  activeWindow: "overview",
  zIndex: 10,
  library: { filtered: [], page: 0, perPage: 40, selected: null },
  firmware: { filtered: [], selected: null },
  protocol: { scenario: "lcb-nominal", records: [], current: -1, timer: null },
  capsule: { entries: [], notes: "", replay: null, virtual: [] },
  dialogEntry: null,
  audio: { enabled: false, context: null },
  toastTimer: null,
};
const scope = new ObservationScope($("#signal-scope"));

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function formatNumber(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function formatBytes(value) {
  if (!Number.isFinite(value)) return "—";
  if (value < 1024) return `${value} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let scaled = value;
  let unit = "B";
  for (const next of units) {
    if (scaled < 1024) break;
    scaled /= 1024;
    unit = next;
  }
  return `${scaled >= 10 ? scaled.toFixed(1) : scaled.toFixed(2)} ${unit}`;
}

function showToast(message) {
  clearTimeout(state.toastTimer);
  const toast = $("#toast");
  toast.textContent = message;
  toast.hidden = false;
  state.toastTimer = setTimeout(() => { toast.hidden = true; }, 4200);
}

function downloadJSON(value, filename) {
  const blob = new Blob([`${JSON.stringify(value, null, 2)}\n`], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function addOption(select, value, label) {
  select.add(new Option(label, value));
}

function openWindow(name) {
  const target = $(`#window-${name}`);
  if (!target) return;
  if (window.matchMedia("(max-width: 800px)").matches) {
    $$(".window").forEach(windowElement => { if (windowElement !== target) windowElement.hidden = true; });
  }
  target.hidden = false;
  state.opened.add(name);
  state.activeWindow = name;
  state.zIndex += 1;
  target.style.zIndex = String(state.zIndex);
  $$(".window").forEach(windowElement => windowElement.classList.toggle("active", windowElement === target));
  renderTaskbar();
}

function closeWindow(target, minimize = false) {
  target.hidden = true;
  target.classList.remove("active");
  if (!minimize) state.opened.delete(target.dataset.name);
  const visible = $$(".window").filter(windowElement => !windowElement.hidden);
  if (visible.length) openWindow(visible[visible.length - 1].dataset.name);
  else {
    state.activeWindow = null;
    renderTaskbar();
  }
}

function renderTaskbar() {
  const container = $("#task-buttons");
  container.replaceChildren();
  for (const name of state.opened) {
    const windowElement = $(`#window-${name}`);
    const button = document.createElement("button");
    button.textContent = windowElement.querySelector("h1").textContent.replace("CERN / ", "");
    button.dataset.task = name;
    button.classList.toggle("active", state.activeWindow === name && !windowElement.hidden);
    button.addEventListener("click", () => {
      if (!windowElement.hidden && state.activeWindow === name) closeWindow(windowElement, true);
      else openWindow(name);
    });
    container.append(button);
  }
}

function initializeWindows() {
  $$('[data-window]').forEach(button => button.addEventListener("click", () => openWindow(button.dataset.window)));
  $$(".window").forEach(windowElement => {
    windowElement.addEventListener("pointerdown", () => {
      if (state.activeWindow !== windowElement.dataset.name) openWindow(windowElement.dataset.name);
    });
    windowElement.querySelector("[data-minimize]").addEventListener("click", () => closeWindow(windowElement, true));
    windowElement.querySelector("[data-close]").addEventListener("click", () => closeWindow(windowElement));
    windowElement.querySelector("[data-maximize]").addEventListener("click", () => windowElement.classList.toggle("maximized"));
    const bar = windowElement.querySelector(".title-bar");
    bar.addEventListener("pointerdown", event => {
      if (event.target.closest("button") || window.matchMedia("(max-width: 800px)").matches || windowElement.classList.contains("maximized")) return;
      const desktop = $("#desktop").getBoundingClientRect();
      const rectangle = windowElement.getBoundingClientRect();
      const offsetX = event.clientX - rectangle.left;
      const offsetY = event.clientY - rectangle.top;
      bar.setPointerCapture(event.pointerId);
      const move = moveEvent => {
        const left = Math.max(0, Math.min(desktop.width - 100, moveEvent.clientX - desktop.left - offsetX));
        const top = Math.max(0, Math.min(desktop.height - 40, moveEvent.clientY - desktop.top - offsetY));
        windowElement.style.left = `${left}px`;
        windowElement.style.top = `${top}px`;
      };
      const up = () => {
        bar.removeEventListener("pointermove", move);
        bar.removeEventListener("pointerup", up);
        bar.removeEventListener("pointercancel", up);
      };
      bar.addEventListener("pointermove", move);
      bar.addEventListener("pointerup", up);
      bar.addEventListener("pointercancel", up);
    });
  });
  document.addEventListener("keydown", event => {
    if (event.altKey && /^[1-8]$/.test(event.key)) {
      event.preventDefault();
      openWindow(["overview", "library", "documents", "protocol", "firmware", "research", "helios", "atelier"][Number(event.key) - 1]);
    }
  });
  renderTaskbar();
}

function renderOverview() {
  const stats = state.catalog.stats;
  $("#build-id").textContent = state.catalog.build_id;
  $("#source-state").textContent = "source and preview indexes verified";
  const metrics = [
    [stats.entries, "catalogue entries"],
    [stats.documents, "document previews"],
    [stats.felix_builds, "FELIX build groups"],
    [stats.felix_artifacts, "FELIX artifacts"],
    [formatBytes(stats.bytes), "original corpus bytes"],
  ];
  $("#overview-metrics").innerHTML = metrics.map(([value, label]) => `<div class="metric"><strong>${escapeHTML(typeof value === "number" ? formatNumber(value) : value)}</strong><span>${escapeHTML(label)}</span></div>`).join("");
  const descriptions = {
    1: "Orientation, vocabulary, general references, and entry points.",
    2: "Bounded ASICs, firmware blocks, hardware references, and components.",
    3: "Interacting protocols, timing, HDL, host software, and validation.",
    4: "End-to-end detector, FPGA, DMA, host, and evidence relationships.",
  };
  $("#complexity-grid").innerHTML = [1, 2, 3, 4].map(level => `<button class="complexity-card" data-complexity="${level}"><span class="level">C${level}</span><span class="card-content"><strong>${escapeHTML(state.catalog.complexity_names[level])}</strong><small>${escapeHTML(descriptions[level])}</small><span class="count">${formatNumber(stats.complexity[level] || 0)} entries · open catalogue →</span></span></button>`).join("");
  $$("[data-complexity]").forEach(button => button.addEventListener("click", () => {
    openLibrary({ complexity: button.dataset.complexity });
  }));
  $("#footer-status").textContent = `${formatNumber(stats.entries)} entries · build ${state.catalog.build_id}`;
}

function populateFilters() {
  const stats = state.catalog.stats;
  Object.entries(stats.purpose).forEach(([purpose, count]) => {
    addOption($("#purpose-filter"), purpose, `${purpose} (${formatNumber(count)})`);
  });
  Object.entries(stats.topics).forEach(([topic, count]) => {
    addOption($("#topic-filter"), topic, `${topic} (${formatNumber(count)})`);
  });
  Object.entries(stats.category).forEach(([category, count]) => {
    addOption($("#category-filter"), category, `${category} (${formatNumber(count)})`);
  });
  [...new Set(state.catalog.documents.map(document => document.purpose))].sort().forEach(purpose => {
    addOption($("#document-purpose"), purpose, purpose);
  });
  [...new Set(state.catalog.felix.builds.map(build => build.channels))].sort((a, b) => a - b).forEach(channels => {
    addOption($("#channel-filter"), String(channels), `${channels} channels`);
  });
  [...new Set(state.catalog.felix.builds.map(build => build.card))].sort().forEach(card => addOption($("#card-filter"), card, card));
}

function openLibrary(options = {}) {
  $("#library-search").value = options.query ?? $("#library-search").value;
  if (options.complexity !== undefined) $("#complexity-filter").value = options.complexity;
  if (options.topic !== undefined) $("#topic-filter").value = options.topic;
  openWindow("library");
  applyLibraryFilters();
}

function applyLibraryFilters() {
  const query = $("#library-search").value.trim().toLocaleLowerCase();
  const complexity = $("#complexity-filter").value;
  const novelty = $("#novelty-filter").value;
  const purpose = $("#purpose-filter").value;
  const topic = $("#topic-filter").value;
  const category = $("#category-filter").value;
  const sort = $("#sort-order").value;
  state.library.filtered = state.catalog.entries.filter(entry => {
    if (complexity && entry.complexity !== Number(complexity)) return false;
    if (novelty && entry.novelty !== Number(novelty)) return false;
    if (purpose && entry.purpose !== purpose) return false;
    if (topic && !entry.topics.includes(topic)) return false;
    if (category && entry.category_name !== category) return false;
    if (!query) return true;
    return `${entry.path} ${entry.original} ${entry.what} ${entry.why} ${entry.sha256 || ""} ${entry.topics.join(" ")}`.toLocaleLowerCase().includes(query);
  });
  const sorters = {
    path: (a, b) => a.path.localeCompare(b.path),
    complexity: (a, b) => a.complexity - b.complexity || a.path.localeCompare(b.path),
    "size-desc": (a, b) => b.bytes - a.bytes || a.path.localeCompare(b.path),
    novelty: (a, b) => b.novelty - a.novelty || a.path.localeCompare(b.path),
  };
  state.library.filtered.sort(sorters[sort]);
  state.library.page = 0;
  renderLibrary();
}

function renderLibrary() {
  const library = state.library;
  const pages = Math.max(1, Math.ceil(library.filtered.length / library.perPage));
  library.page = Math.min(library.page, pages - 1);
  const start = library.page * library.perPage;
  const pageEntries = library.filtered.slice(start, start + library.perPage);
  $("#library-count").textContent = `${formatNumber(library.filtered.length)} of ${formatNumber(state.catalog.entries.length)} entries`;
  $("#library-page-label").textContent = library.filtered.length ? `Showing ${start + 1}–${start + pageEntries.length}; page ${library.page + 1} of ${pages}` : "No matching entries";
  $("#library-rows").innerHTML = pageEntries.map(entry => `<tr tabindex="0" data-entry="${entry.id}" class="${library.selected === entry.id ? "selected" : ""}" aria-label="Inspect ${escapeHTML(entry.name)}"><td><span class="artifact-name">${escapeHTML(entry.name)}</span><span class="artifact-path">${escapeHTML(entry.path)}</span></td><td><span class="cn-badge">C${entry.complexity}</span></td><td>N${entry.novelty}</td><td><span class="purpose-badge ${entry.color.toLocaleLowerCase()}">${escapeHTML(entry.purpose)}</span></td><td>${escapeHTML(entry.extension || entry.kind)}</td><td>${formatNumber(entry.bytes)}</td></tr>`).join("");
  $$("#library-rows tr").forEach(row => {
    const select = () => selectEntry(row.dataset.entry);
    row.addEventListener("click", select);
    row.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
    });
  });
  $("#page-prev").disabled = library.page === 0;
  $("#page-next").disabled = library.page >= pages - 1;
}

function metadataRows(entry, full = true) {
  const rows = [
    ["Evidence ID", entry.id],
    ["Original path", entry.original],
    ["Boutique path", entry.path],
    ["Original section", entry.category_name],
    ["Kind / format", `${entry.kind} / ${entry.extension || "—"}`],
    ["Bytes", formatNumber(entry.bytes)],
    ["SHA-256", entry.sha256 || `symlink → ${entry.target || "target recorded in inventory"}`],
    ["Complexity", `C${entry.complexity} · ${entry.complexity_name}`],
    ["Novelty", `N${entry.novelty} · ${entry.novelty_name}`],
    ["Color / purpose", `${entry.color} · ${entry.purpose}`],
  ];
  if (full) rows.push(["Classification origin", entry.classification_origin]);
  return rows.map(([term, value]) => `<dt>${escapeHTML(term)}</dt><dd>${escapeHTML(value)}</dd>`).join("");
}

function selectEntry(id) {
  const entry = state.catalog.entries.find(item => item.id === id);
  if (!entry) return;
  state.library.selected = id;
  renderLibrary();
  const detail = $("#entry-detail");
  const sourceActions = entry.readable_file ? `<a class="button" href="/source/${entry.id}" target="_blank" rel="noopener">Open original</a><a class="button" href="/source/${entry.id}?download=1">Download</a>` : `<span class="field-help">Directory symlink; its target is preserved in the evidence record.</span>`;
  detail.innerHTML = `<p class="eyebrow">${escapeHTML(entry.id)} · ${escapeHTML(entry.color)}</p><h2>${escapeHTML(entry.name)}</h2><dl class="metadata">${metadataRows(entry)}</dl><h3>What this is</h3><p>${escapeHTML(entry.what)}</p><h3>Why it matters in the corpus</h3><p>${escapeHTML(entry.why)}</p><ul class="tag-list">${entry.topics.map(topic => `<li>${escapeHTML(topic)}</li>`).join("")}</ul><div class="detail-actions">${sourceActions}${entry.has_preview ? '<button data-detail-preview>Open preview</button>' : ""}<button data-detail-capsule>Add to capsule</button></div>`;
  detail.querySelector("[data-detail-capsule]").addEventListener("click", () => addToCapsule(id));
  detail.querySelector("[data-detail-preview]")?.addEventListener("click", () => showEvidence(id));
}

function showEvidence(id) {
  const entry = state.catalog.entries.find(item => item.id === id);
  if (!entry) return;
  const documentRecord = state.catalog.documents.find(item => item.entry_id === id);
  state.dialogEntry = id;
  $("#dialog-title").textContent = entry.name;
  $("#dialog-metadata").innerHTML = metadataRows(entry);
  $("#dialog-description").textContent = `${entry.what} ${entry.why}`;
  const image = $("#dialog-preview");
  image.hidden = !documentRecord;
  if (documentRecord) {
    image.alt = `First-page preview of ${entry.name}`;
    image.src = `/preview/${id}`;
    image.onerror = () => { image.hidden = true; showToast("The preview could not be loaded; the original evidence link remains available."); };
  } else {
    image.removeAttribute("src");
    image.alt = "";
  }
  $("#dialog-source").href = `/source/${id}`;
  $("#dialog-download").href = `/source/${id}?download=1`;
  $("#evidence-dialog").showModal();
}

function renderDocuments(resetPage = true) {
  const query = $("#document-search").value.trim().toLocaleLowerCase();
  const complexity = $("#document-complexity").value;
  const purpose = $("#document-purpose").value;
  const filtered = state.catalog.documents.filter(document => {
    if (complexity && document.complexity !== Number(complexity)) return false;
    if (purpose && document.purpose !== purpose) return false;
    return !query || `${document.title} ${document.document} ${document.what} ${document.why} ${document.purpose}`.toLocaleLowerCase().includes(query);
  });
  const perPage = 24;
  const pages = Math.max(1, Math.ceil(filtered.length / perPage));
  state.documentPage = resetPage ? 0 : Math.min(state.documentPage || 0, pages - 1);
  const documents = filtered.slice(state.documentPage * perPage, (state.documentPage + 1) * perPage);
  $("#document-count").textContent = `${formatNumber(filtered.length)} of ${formatNumber(state.catalog.documents.length)} documents · page ${state.documentPage + 1} of ${pages}`;
  $("#document-grid").innerHTML = documents.map(document => `<button class="document-card" data-document="${document.entry_id}" aria-label="Open ${escapeHTML(document.title)}, C${document.complexity} N${document.novelty}"><img src="/preview/${document.entry_id}" loading="lazy" width="400" height="300" alt="First page of ${escapeHTML(document.title)}"><span class="document-copy"><small class="${document.color.toLocaleLowerCase()}">${escapeHTML(document.label)}</small><strong>${escapeHTML(document.title)}</strong><small>${escapeHTML(document.format)} · ${escapeHTML(document.purpose)}</small><small class="doc-path">${escapeHTML(document.document)}</small></span></button>`).join("");
  $$("[data-document]").forEach(button => button.addEventListener("click", () => showEvidence(button.dataset.document)));
  $("#document-page-prev").disabled = state.documentPage === 0;
  $("#document-page-next").disabled = state.documentPage >= pages - 1;
  $("#document-page-prev").onclick = () => { state.documentPage -= 1; renderDocuments(false); };
  $("#document-page-next").onclick = () => { state.documentPage += 1; renderDocuments(false); };
}

function parseHexByte(text, label = "symbol") {
  const cleaned = text.trim().replace(/^0x/i, "");
  if (!/^[0-9a-fA-F]{1,2}$/.test(cleaned)) throw new Error(`${label} “${text}” is not an 8-bit hexadecimal value`);
  return parseInt(cleaned, 16);
}

function lcbSymbol(raw) {
  const hex = raw.toString(16).toUpperCase().padStart(2, "0");
  const dataEntry = Object.entries(state.catalog.protocols.lcb.data).find(([, encoded]) => Number.parseInt(encoded, 16) === raw);
  if (dataEntry) {
    const value = Number(dataEntry[0]);
    return { raw, hex, kind: "data", value, label: `D${String(value).padStart(2, "0")}`, error: false };
  }
  const controlEntry = Object.entries(state.catalog.protocols.lcb.control).find(([, encoded]) => Number.parseInt(encoded, 16) === raw);
  if (controlEntry) {
    const control = Number(controlEntry[0].slice(1));
    return { raw, hex, kind: "control", control, value: null, label: `K${control}`, error: false };
  }
  return { raw, hex, kind: "invalid", value: null, label: "INVALID", error: true };
}

function decodeLcbFrame(first, second, hccID = 5, asic = "ABC") {
  const left = lcbSymbol(first);
  const right = lcbSymbol(second);
  const result = { protocol: "LCB 8b/6b", asic, hcc_id: hccID, symbols: [left, right], status: "observation", events: [], errors: [], tag: null, bcr: false, l0a_map: 0, logical_model: true };
  if (left.error || right.error) {
    result.status = "decode-error";
    result.errors = [left, right].filter(symbol => symbol.error).map(symbol => `Invalid symbol ${symbol.hex}`);
    return result;
  }
  if (left.kind === "control") {
    if ([0, 1].includes(left.control)) {
      const controls = state.catalog.protocols.lcb.control;
      if (new Set([left.hex, right.hex]).size === 2 && [left.hex, right.hex].every(hex => [controls.K0, controls.K1].includes(hex))) {
        result.status = "idle";
        result.events.push({ type: "idle", label: "K0/K1 idle frame" });
      } else {
        result.status = "control";
        result.events.push({ type: "control", label: `${left.label} followed by ${right.label}` });
      }
      return result;
    }
    if (right.kind !== "data") {
      result.status = "frame-error";
      result.errors.push(`${left.label} requires a data symbol in the frame position`);
      return result;
    }
    const value = right.value;
    if (left.control === 2) {
      const destination = asic === "HCC" ? value & 31 : null;
      const accepted = asic === "ABC" ? !(value & 32) : destination === hccID || destination === 31;
      result.status = accepted ? "command-start" : "command-ignored";
      result.command = { accepted, destination, broadcast: destination === 31, ignore_field: Boolean(value & 32) };
      result.events.push({ type: "command", label: `${asic} command ${accepted ? "accepted" : "ignored"}`, accepted });
      return result;
    }
    result.status = "fast-command";
    result.fast_command = { data: value & 15, bunch_counter: (value >> 4) & 3, command_done: (value & 15) === 1 };
    result.events.push({ type: "fast-command", label: `Fast command ${(value & 15).toString(16).toUpperCase()}` });
    return result;
  }
  const value = left.value;
  result.bcr = Boolean(value & 32);
  result.l0a_map = (value >> 1) & 15;
  if (right.kind === "data") result.tag = ((value & 1) << 6) | right.value;
  else result.errors.push("Tag low bits require a data symbol; the tag is not marked valid");
  if (result.bcr) result.events.push({ type: "bcr", label: "Bunch-counter reset" });
  if (result.l0a_map) result.events.push({ type: "l0a", label: `L0A map ${result.l0a_map.toString(2).padStart(4, "0")}`, map: result.l0a_map, tag: result.tag });
  if ((value >> 1) === 0) {
    result.status = "register-command";
    result.events.push({ type: "register-command", label: "Command/register field", value });
  } else if (!result.events.length) {
    result.status = result.tag === null ? "data" : "tag";
    result.events.push({ type: "tag", label: `Tag field ${result.tag}` });
  } else result.status = "timing";
  return result;
}

function decodeStarStream(values) {
  let count = 0;
  let mode = null;
  let identifier = 0;
  return values.map((raw, index) => {
    const hex = raw.toString(16).toUpperCase();
    const definition = state.catalog.protocols.star.symbols[hex];
    const symbol = definition ? { raw, hex, ...definition, error: false } : { raw, hex, kind: "invalid", label: "INVALID", data: null, error: true };
    const record = { index, protocol: "STAR/Flink", symbol, mode, l0id: identifier, valid: false, bcr: false, ls: false, idle: false, error: symbol.error };
    if (symbol.kind === "idle") record.idle = true;
    else if (["bcr", "bcr_ls"].includes(symbol.kind)) { record.bcr = true; record.ls = symbol.kind === "bcr_ls"; }
    else if (symbol.kind === "ls") record.ls = true;
    else if (["pr", "lp"].includes(symbol.kind)) { mode = symbol.kind.toUpperCase(); count = 0; record.mode = mode; }
    else if (symbol.kind === "data") {
      const data = symbol.data;
      if (count === 0) identifier = (identifier & 63) | ((data & 3) << 6);
      else if (count === 1) identifier = (identifier & 199) | (data << 3);
      else if (count === 2) { identifier = (identifier & 248) | data; record.valid = mode !== null; }
      count = (count + 1) & 3;
    }
    record.mode = mode;
    record.l0id = identifier;
    record.symbol_count = count;
    return record;
  });
}

function parseProtocolInput() {
  const text = $("#stream-input").value.trim();
  const scenarioID = $("#scenario-select").value;
  const scenario = state.catalog.scenarios[scenarioID];
  const protocol = scenario ? scenario.protocol : (state.protocol.importedProtocol || "LCB");
  if (protocol === "LCB") {
    if (!text) throw new Error("Enter at least one LCB symbol pair");
    const lines = text.split(/\r?\n/).map(line => line.trim()).filter(line => line && !line.startsWith("#"));
    if (lines.length > 4096) throw new Error("A replay is limited to 4,096 LCB pairs");
    const pairs = lines.map((line, index) => {
      const fields = line.split(/[\s,]+/).filter(Boolean);
      if (fields.length !== 2) throw new Error(`LCB line ${index + 1} must contain exactly two symbols`);
      return [parseHexByte(fields[0], `line ${index + 1} symbol 0`), parseHexByte(fields[1], `line ${index + 1} frame`)];
    });
    const hccID = Number($("#hcc-id").value);
    if (!Number.isInteger(hccID) || hccID < 0 || hccID > 30) throw new Error("HCC ID must be an integer from 0 through 30");
    return { protocol, definition: { pairs: pairs.map(pair => pair.map(value => value.toString(16).toUpperCase().padStart(2, "0"))), asic: $("#asic-select").value, hcc_id: hccID }, records: pairs.map((pair, index) => ({ index, ...decodeLcbFrame(pair[0], pair[1], hccID, $("#asic-select").value) })) };
  }
  const fields = text.split(/[\s,]+/).filter(Boolean);
  if (!fields.length) throw new Error("Enter at least one STAR/Flink nibble");
  if (fields.length > 16384) throw new Error("A replay is limited to 16,384 STAR/Flink symbols");
  const values = fields.map(field => {
    const cleaned = field.replace(/^0x/i, "");
    if (!/^[0-9a-fA-F]$/.test(cleaned)) throw new Error(`STAR/Flink symbol “${field}” is not one hexadecimal nibble`);
    return parseInt(cleaned, 16);
  });
  return { protocol, definition: { symbols: values.map(value => value.toString(16).toUpperCase()) }, records: decodeStarStream(values) };
}

function stopPlayback() {
  clearTimeout(state.protocol.timer);
  state.protocol.timer = null;
  $("#replay-play").textContent = "Play";
}

function decodeStream() {
  stopPlayback();
  try {
    const result = parseProtocolInput();
    state.protocol.records = result.records;
    state.protocol.current = -1;
    state.protocol.definition = result.definition;
    state.protocol.activeProtocol = result.protocol;
    const errors = result.records.filter(record => record.errors?.length || record.error).length;
    if (errors) $("#stream-input").setAttribute("aria-invalid", "true");
    else $("#stream-input").removeAttribute("aria-invalid");
    const errorDetail = result.records.length === 1 ? result.records.flatMap(record => record.errors || (record.error ? [`Invalid symbol ${record.symbol.hex}`] : [])).join("; ") : "";
    $("#protocol-summary").textContent = `${result.records.length} logical observations · ${errors} deliberate or detected error observations${errorDetail ? ` · ${errorDetail}` : ""}`;
    renderProtocolEvents();
    setProtocolCurrent(-1);
    return true;
  } catch (error) {
    $("#stream-input").setAttribute("aria-invalid", "true");
    $("#protocol-summary").textContent = error.message;
    showToast(error.message);
    return false;
  }
}

function setCustomProtocol(protocol = null) {
  $("#scenario-select").value = "custom";
  state.protocol.importedProtocol = protocol;
}

function loadScenario(id) {
  stopPlayback();
  const scenario = state.catalog.scenarios[id];
  if (!scenario) return;
  state.protocol.scenario = id;
  state.protocol.importedProtocol = scenario.protocol;
  $("#asic-select").value = scenario.asic || "ABC";
  $("#hcc-id").value = scenario.hcc_id ?? 5;
  $("#stream-input").value = scenario.protocol === "LCB" ? scenario.pairs.map(pair => pair.join(" ")).join("\n") : scenario.symbols.join(" ");
  decodeStream();
}

function protocolFields(record) {
  if (record.protocol.startsWith("LCB")) {
    const fields = [];
    if (record.tag !== null) fields.push(`tag=${record.tag}`);
    if (record.l0a_map) fields.push(`L0A=${record.l0a_map.toString(2).padStart(4, "0")}`);
    if (record.bcr) fields.push("BCR=1");
    if (record.command) fields.push(`accepted=${record.command.accepted}`);
    if (record.fast_command) fields.push(`K3=${record.fast_command.data.toString(16).toUpperCase()} BC=${record.fast_command.bunch_counter}`);
    fields.push(...record.errors);
    return fields.join(" · ") || "—";
  }
  const fields = [`L0ID=${record.l0id}`, `count=${record.symbol_count}`];
  if (record.valid) fields.push(`valid=${record.mode}`);
  if (record.bcr) fields.push("BCR=1");
  if (record.ls) fields.push("LS=1");
  if (record.error) fields.push("invalid nibble");
  return fields.join(" · ");
}

function renderProtocolEvents() {
  $("#protocol-events").innerHTML = state.protocol.records.map((record, index) => {
    const lcb = record.protocol.startsWith("LCB");
    const symbols = lcb ? record.symbols.map(symbol => `${symbol.hex}:${symbol.label}`).join(" → ") : `${record.symbol.hex}:${record.symbol.label}`;
    const observation = lcb ? (record.events.map(event => event.label).join("; ") || record.status) : (record.valid ? `${record.mode} L0ID valid` : record.symbol.label);
    return `<tr tabindex="0" data-observation="${index}"><td>${index}</td><td>${escapeHTML(symbols)}</td><td>${escapeHTML(observation)}</td><td>${escapeHTML(protocolFields(record))}</td></tr>`;
  }).join("");
  $$("#protocol-events tr").forEach(row => {
    const select = () => { stopPlayback(); setProtocolCurrent(Number(row.dataset.observation), true); };
    row.addEventListener("click", select);
    row.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } });
  });
}

function setProtocolCurrent(index, audible = false) {
  const records = state.protocol.records;
  state.protocol.current = index;
  $$("#protocol-events tr").forEach(row => row.classList.toggle("selected", Number(row.dataset.observation) === index));
  const record = records[index];
  const inspector = $("#protocol-inspector");
  inspector.replaceChildren();
  if (record) {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(record, null, 2);
    inspector.append(pre);
    $("#replay-position").textContent = `Observation ${index + 1} of ${records.length}`;
    if (audible) sonify(record, index);
  } else {
    const paragraph = document.createElement("p");
    paragraph.textContent = records.length ? "Select an observation or use Play / Step to inspect its decoded fields." : "Decode a stream, then step through its observations.";
    inspector.append(paragraph);
    $("#replay-position").textContent = `${records.length ? "Ready" : "Stopped"} at observation 0`;
  }
  scope.draw(records, index, state.protocol.activeProtocol || "LCB");
}

function stepProtocol(audible = true) {
  if (!state.protocol.records.length) return false;
  const next = state.protocol.current + 1;
  if (next >= state.protocol.records.length) { stopPlayback(); return false; }
  setProtocolCurrent(next, audible);
  return true;
}

function playProtocol() {
  if (state.protocol.timer) { stopPlayback(); return; }
  if (!state.protocol.records.length) return;
  if (state.protocol.current >= state.protocol.records.length - 1) setProtocolCurrent(-1);
  $("#replay-play").textContent = "Pause";
  const advance = () => {
    if (!stepProtocol(true)) { stopPlayback(); return; }
    state.protocol.timer = setTimeout(advance, Number($("#replay-speed").value));
  };
  advance();
}

function replayDefinition() {
  const parsed = parseProtocolInput();
  return {
    schema: "cern-gem-console/replay-v1",
    catalog_build_id: state.catalog.build_id,
    protocol: parsed.protocol,
    nature: "Synthetic logical replay; not a detector capture or cycle-accurate simulation",
    ...parsed.definition,
  };
}

async function enableAudio(enabled) {
  if (enabled && !state.audio.context) {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) { showToast("Web Audio is not available in this browser."); return; }
    state.audio.context = new AudioContextClass();
  }
  if (state.audio.context) {
    if (enabled) await state.audio.context.resume();
    else await state.audio.context.suspend();
  }
  state.audio.enabled = enabled;
  $("#audio-toggle").textContent = enabled ? "Sound on" : "Sound off";
  $("#audio-toggle").setAttribute("aria-pressed", String(enabled));
  showToast(enabled ? "Evidence sonification enabled; this is not live detector audio." : "Evidence sonification muted.");
}

function sonify(record, index) {
  if (!state.audio.enabled || !state.audio.context) return;
  const context = state.audio.context;
  const isError = Boolean(record.error || record.errors?.length);
  let frequency = 260;
  let type = "sine";
  if (record.protocol.startsWith("LCB")) {
    if (record.tag !== null) frequency = 390 + (record.tag % 16) * 20;
    if (record.command) frequency = record.command.accepted ? 520 : 170;
    if (record.fast_command) frequency = 600 + record.fast_command.data * 24;
    if (record.bcr) { frequency = 220; type = "square"; }
  } else {
    if (record.valid) frequency = 400 + record.l0id * 1.5;
    else if (["pr", "lp"].includes(record.symbol.kind)) frequency = record.symbol.kind === "pr" ? 460 : 360;
    else if (record.symbol.kind === "data") frequency = 300 + record.symbol.data * 30;
  }
  if (isError) { frequency = 105; type = "sawtooth"; }
  const oscillator = context.createOscillator();
  const gain = context.createGain();
  const panner = context.createStereoPanner ? context.createStereoPanner() : null;
  const now = context.currentTime;
  oscillator.type = type;
  oscillator.frequency.setValueAtTime(frequency, now);
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(0.035, now + 0.012);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
  oscillator.connect(gain);
  if (panner) {
    panner.pan.setValueAtTime(index % 2 ? 0.35 : -0.35, now);
    gain.connect(panner);
    panner.connect(context.destination);
  } else gain.connect(context.destination);
  oscillator.start(now);
  oscillator.stop(now + 0.13);
  oscillator.onended = () => { oscillator.disconnect(); gain.disconnect(); panner?.disconnect(); };
}

function saveCapsule() {
  try { localStorage.setItem("cern-gem-capsule-v1", JSON.stringify(state.capsule)); }
  catch { /* Storage is optional; export remains available. */ }
}

function loadCapsule() {
  try {
    const saved = JSON.parse(localStorage.getItem("cern-gem-capsule-v1") || "null");
    if (saved && Array.isArray(saved.entries)) {
      state.capsule.entries = saved.entries.filter(id => typeof id === "string").slice(0, 500);
      state.capsule.notes = typeof saved.notes === "string" ? saved.notes.slice(0, 100000) : "";
      state.capsule.replay = saved.replay || null;
      state.capsule.virtual = Array.isArray(saved.virtual) ? saved.virtual.filter(event => event?.schema === "cern-gem-console/helios-event-v1" && typeof event.event_id === "string").slice(-20) : [];
    }
  } catch { /* Ignore invalid local-only state rather than executing it. */ }
  $("#capsule-notes").value = state.capsule.notes;
  updateCapsuleCount();
}

function addToCapsule(id) {
  if (!state.catalog.entries.some(entry => entry.id === id)) return;
  if (!state.capsule.entries.includes(id)) state.capsule.entries.push(id);
  saveCapsule();
  updateCapsuleCount();
  showToast(`${id} added to the evidence capsule.`);
}

function addVirtualEvent(event) {
  if (event?.schema !== "cern-gem-console/helios-event-v1" || typeof event.event_id !== "string") {
    showToast("Only validated HELIOS event records can be added to the capsule.");
    return;
  }
  const copy = JSON.parse(JSON.stringify(event));
  if (!state.capsule.virtual.some(item => JSON.stringify(item) === JSON.stringify(copy))) {
    state.capsule.virtual.push(copy);
    if (state.capsule.virtual.length > 20) state.capsule.virtual.shift();
  }
  saveCapsule();
  updateCapsuleCount();
  showToast(`${event.event_id} added to the evidence capsule as a synthetic event.`);
}

function updateCapsuleCount() {
  $("#capsule-count").textContent = String(state.capsule.entries.length + (state.capsule.replay ? 1 : 0) + state.capsule.virtual.length);
}

function renderCapsule() {
  $("#capsule-notes").value = state.capsule.notes;
  const items = state.capsule.entries.map(id => {
    const entry = state.catalog.entries.find(item => item.id === id);
    return entry ? `<div class="capsule-item"><div><strong>${escapeHTML(entry.id)} · ${escapeHTML(entry.name)}</strong><small>${escapeHTML(entry.path)}</small></div><button data-remove-entry="${entry.id}">Remove</button></div>` : "";
  });
  if (state.capsule.replay) items.push(`<div class="capsule-item"><div><strong>Logical protocol replay</strong><small>${escapeHTML(state.capsule.replay.definition.protocol)} · ${state.capsule.replay.records.length} observations · synthetic</small></div><button data-remove-replay>Remove</button></div>`);
  state.capsule.virtual.forEach((event, index) => items.push(`<div class="capsule-item"><div><strong>${escapeHTML(event.event_id)} · HELIOS / MERIDIAN / FLINT</strong><small>${event.detector.particle_count} particles · ${event.detector.hit_count} hits · ${event.readout.frame_count} frames · synthetic</small></div><button data-remove-virtual="${index}">Remove</button></div>`));
  $("#capsule-items").innerHTML = items.join("") || "<p>No evidence, replay, or virtual event has been added yet.</p>";
  $$('[data-remove-entry]').forEach(button => button.addEventListener("click", () => {
    state.capsule.entries = state.capsule.entries.filter(id => id !== button.dataset.removeEntry);
    saveCapsule(); updateCapsuleCount(); renderCapsule();
  }));
  $("[data-remove-replay]")?.addEventListener("click", () => {
    state.capsule.replay = null; saveCapsule(); updateCapsuleCount(); renderCapsule();
  });
  $$('[data-remove-virtual]').forEach(button => button.addEventListener("click", () => {
    state.capsule.virtual.splice(Number(button.dataset.removeVirtual), 1);
    saveCapsule(); updateCapsuleCount(); renderCapsule();
  }));
}

function exportCapsule() {
  const evidence = state.capsule.entries.map(id => state.catalog.entries.find(entry => entry.id === id)).filter(Boolean);
  const capsule = {
    schema: "cern-gem-console/capsule-v1",
    catalog_build_id: state.catalog.build_id,
    evidence,
    replay: state.capsule.replay,
    virtual_events: state.capsule.virtual,
    notes: $("#capsule-notes").value,
    boundaries: state.catalog.boundaries,
    hardware_access: false,
    executed_actions: [],
  };
  downloadJSON(capsule, `cern-gem-capsule-${state.catalog.build_id}.json`);
  showToast(`Exported ${evidence.length} evidence records, ${state.capsule.virtual.length} virtual events${state.capsule.replay ? ", and one logical replay" : ""}.`);
}

function addReplayToCapsule() {
  try {
    const definition = replayDefinition();
    state.capsule.replay = { definition, records: state.protocol.records };
    saveCapsule(); updateCapsuleCount();
    showToast("Current logical replay and decoded observations added to the capsule.");
  } catch (error) { showToast(error.message); }
}

function renderFirmware() {
  const query = $("#firmware-search").value.trim().toLocaleLowerCase();
  const channels = $("#channel-filter").value;
  const card = $("#card-filter").value;
  state.firmware.filtered = state.catalog.felix.builds.filter(build => {
    if (channels && build.channels !== Number(channels)) return false;
    if (card && build.card !== card) return false;
    return !query || `${build.card} ${build.target} ${build.clock} ${build.branch} ${build.release} ${build.build} ${build.date}`.toLocaleLowerCase().includes(query);
  });
  $("#firmware-count").textContent = `${formatNumber(state.firmware.filtered.length)} of ${formatNumber(state.catalog.felix.builds.length)} builds`;
  $("#firmware-artifact-count").textContent = `${formatNumber(state.firmware.filtered.reduce((total, build) => total + build.artifacts.length, 0))} artifacts in this view`;
  $("#firmware-rows").innerHTML = state.firmware.filtered.map(build => `<tr tabindex="0" data-build="${build.id}" class="${state.firmware.selected === build.id ? "selected" : ""}"><td><strong>#${build.build}</strong><span class="artifact-path">${escapeHTML(build.branch)}</span></td><td>${escapeHTML(build.card)}<span class="artifact-path">${escapeHTML(build.target)}</span></td><td>${build.channels}</td><td>${escapeHTML(build.clock)}</td><td>${escapeHTML(build.release)}</td><td>20${escapeHTML(build.date.slice(0, 2))}-${escapeHTML(build.date.slice(2, 4))}-${escapeHTML(build.date.slice(4, 6))}</td><td>${build.artifacts.length} · ${build.variants.length} timestamp${build.variants.length === 1 ? "" : "s"}</td></tr>`).join("");
  $$("#firmware-rows tr").forEach(row => {
    const select = () => selectBuild(row.dataset.build);
    row.addEventListener("click", select);
    row.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } });
  });
}

function selectBuild(id) {
  const build = state.catalog.felix.builds.find(item => item.id === id);
  if (!build) return;
  state.firmware.selected = id;
  renderFirmware();
  $("#build-detail").innerHTML = `<p class="eyebrow">${escapeHTML(build.id)}</p><h2>${escapeHTML(build.card)} · build ${build.build}</h2><dl class="metadata"><dt>Target</dt><dd>${escapeHTML(build.target)}</dd><dt>Channels / clock</dt><dd>${build.channels} / ${escapeHTML(build.clock)}</dd><dt>Release</dt><dd>${escapeHTML(build.release)}</dd><dt>Branch</dt><dd>${escapeHTML(build.branch)}</dd><dt>Build date</dt><dd>20${escapeHTML(build.date.slice(0, 2))}-${escapeHTML(build.date.slice(2, 4))}-${escapeHTML(build.date.slice(4, 6))}</dd><dt>Timestamp variants</dt><dd>${build.variants.map(escapeHTML).join(", ")}</dd></dl><h3>${build.artifacts.length} original artifacts</h3>${build.artifacts.map(artifact => `<section class="artifact-record"><strong>${escapeHTML(artifact.extension)} · ${escapeHTML(artifact.time)}</strong><p>${formatNumber(artifact.bytes)} bytes</p><small>${escapeHTML(artifact.name)}</small><div class="detail-actions"><a class="button" href="/source/${artifact.entry_id}" target="_blank" rel="noopener">Evidence</a><a class="button" href="/source/${artifact.entry_id}?download=1">Download</a><button data-artifact-capsule="${artifact.entry_id}">Add to capsule</button></div></section>`).join("")}`;
  $$('[data-artifact-capsule]').forEach(button => button.addEventListener("click", () => addToCapsule(button.dataset.artifactCapsule)));
}

function renderResearch() {
  $("#bridge-grid").innerHTML = state.catalog.bridges.map((bridge, index) => `<article class="bridge-card"><span class="cn-badge">C${bridge.complexity}</span><h3>${escapeHTML(bridge.title)}</h3><span class="status">${escapeHTML(bridge.status)}</span><p>${escapeHTML(bridge.text)}</p><ul class="tag-list">${bridge.parts.map(part => `<li>${escapeHTML(part)}</li>`).join("")}</ul><button data-bridge="${index}">Open related evidence</button></article>`).join("");
  $$('[data-bridge]').forEach(button => button.addEventListener("click", () => {
    const bridge = state.catalog.bridges[Number(button.dataset.bridge)];
    if (bridge.query === "simulation") openWindow("protocol");
    else openLibrary({ query: bridge.query });
  }));
}

function openProtocolSource(protocol) {
  const relative = protocol === "LCB" ? "05-simulation-and-test/sims/lcb/downlink/lcb_decoder_vhdContentFrame0.htm" : "05-simulation-and-test/sims/star_flink/readout130/star_flink_decoder_vhdContentFrame0.htm";
  const entry = state.catalog.entries.find(item => item.path === relative);
  if (entry) window.open(`/source/${entry.id}`, "_blank", "noopener");
  else showToast("The protocol source was not found in this catalogue build.");
}

async function importReplay(file) {
  if (file.size > 1024 * 1024) { showToast("Replay files are limited to 1 MiB."); return; }
  try {
    const replay = JSON.parse(await file.text());
    if (replay.schema !== "cern-gem-console/replay-v1" || !["LCB", "STAR"].includes(replay.protocol)) throw new Error("Not a CERN GEM replay-v1 document");
    if (replay.protocol === "LCB") {
      if (!Array.isArray(replay.pairs) || !replay.pairs.length || replay.pairs.length > 4096) throw new Error("Replay must contain 1–4,096 LCB pairs");
      $("#stream-input").value = replay.pairs.map(pair => {
        if (!Array.isArray(pair) || pair.length !== 2) throw new Error("Each LCB pair must contain two symbols");
        return pair.map(value => parseHexByte(String(value)).toString(16).toUpperCase().padStart(2, "0")).join(" ");
      }).join("\n");
      $("#asic-select").value = replay.asic === "HCC" ? "HCC" : "ABC";
      $("#hcc-id").value = replay.hcc_id ?? 5;
    } else {
      if (!Array.isArray(replay.symbols) || !replay.symbols.length || replay.symbols.length > 16384) throw new Error("Replay must contain 1–16,384 STAR/Flink symbols");
      $("#stream-input").value = replay.symbols.join(" ");
    }
    setCustomProtocol(replay.protocol);
    openWindow("protocol");
    if (decodeStream()) showToast(replay.catalog_build_id === state.catalog.build_id ? "Replay imported and decoded." : `Replay decoded; it was created for catalogue ${replay.catalog_build_id || "unknown"}, not this build.`);
  } catch (error) { showToast(`Replay import failed: ${error.message}`); }
}

function bindActions() {
  ["#library-search", "#complexity-filter", "#novelty-filter", "#purpose-filter", "#topic-filter", "#category-filter", "#sort-order"].forEach(selector => {
    $(selector).addEventListener(selector === "#library-search" ? "input" : "change", applyLibraryFilters);
  });
  $("#clear-filters").addEventListener("click", () => {
    ["#library-search", "#complexity-filter", "#novelty-filter", "#purpose-filter", "#topic-filter", "#category-filter"].forEach(selector => { $(selector).value = ""; });
    $("#sort-order").value = "path"; applyLibraryFilters();
  });
  $("#page-prev").addEventListener("click", () => { state.library.page -= 1; renderLibrary(); });
  $("#page-next").addEventListener("click", () => { state.library.page += 1; renderLibrary(); });
  $("#global-search").addEventListener("keydown", event => { if (event.key === "Enter") openLibrary({ query: event.target.value }); });
  $$('[data-query]').forEach(button => button.addEventListener("click", () => openLibrary({ query: button.dataset.query })));
  ["#document-search", "#document-complexity", "#document-purpose"].forEach(selector => $(selector).addEventListener(selector === "#document-search" ? "input" : "change", renderDocuments));
  $("#document-clear").addEventListener("click", () => { ["#document-search", "#document-complexity", "#document-purpose"].forEach(selector => { $(selector).value = ""; }); renderDocuments(); });
  $$('[data-dialog-close]').forEach(button => button.addEventListener("click", () => $("#evidence-dialog").close()));
  $("#dialog-add").addEventListener("click", () => { if (state.dialogEntry) addToCapsule(state.dialogEntry); });
  $("#scenario-select").addEventListener("change", event => { if (event.target.value !== "custom") loadScenario(event.target.value); });
  $("#stream-input").addEventListener("input", () => setCustomProtocol(state.protocol.activeProtocol));
  $("#asic-select").addEventListener("change", decodeStream);
  $("#hcc-id").addEventListener("change", decodeStream);
  $("#decode-stream").addEventListener("click", decodeStream);
  $("#decode-pair").addEventListener("click", () => {
    try {
      const first = parseHexByte($("#lcb-first").value, "Symbol 0");
      const second = parseHexByte($("#lcb-second").value, "Frame");
      setCustomProtocol("LCB");
      $("#stream-input").value = `${first.toString(16).toUpperCase().padStart(2, "0")} ${second.toString(16).toUpperCase().padStart(2, "0")}`;
      decodeStream();
    } catch (error) { showToast(error.message); }
  });
  $("#replay-play").addEventListener("click", playProtocol);
  $("#replay-step").addEventListener("click", () => { stopPlayback(); stepProtocol(true); });
  $("#replay-reset").addEventListener("click", () => { stopPlayback(); setProtocolCurrent(-1); });
  $("#export-replay").addEventListener("click", () => {
    try { downloadJSON(replayDefinition(), `cern-gem-replay-${state.catalog.build_id}.json`); }
    catch (error) { showToast(error.message); }
  });
  $("#import-replay").addEventListener("click", () => { $("#replay-file").value = ""; $("#replay-file").click(); });
  $("#replay-file").addEventListener("change", event => { if (event.target.files[0]) importReplay(event.target.files[0]); });
  $("#audio-toggle").addEventListener("click", () => enableAudio(!state.audio.enabled));
  $("#add-replay-capsule").addEventListener("click", addReplayToCapsule);
  $("#open-lcb-source").addEventListener("click", () => openProtocolSource("LCB"));
  $("#open-star-source").addEventListener("click", () => openProtocolSource("STAR"));
  ["#firmware-search", "#channel-filter", "#card-filter"].forEach(selector => $(selector).addEventListener(selector === "#firmware-search" ? "input" : "change", renderFirmware));
  $("#firmware-clear").addEventListener("click", () => { ["#firmware-search", "#channel-filter", "#card-filter"].forEach(selector => { $(selector).value = ""; }); renderFirmware(); });
  $("#capsule-button").addEventListener("click", () => { renderCapsule(); $("#capsule-dialog").showModal(); });
  $$('[data-capsule-close]').forEach(button => button.addEventListener("click", () => $("#capsule-dialog").close()));
  $("#capsule-notes").addEventListener("input", event => { state.capsule.notes = event.target.value; saveCapsule(); });
  $("#capsule-export").addEventListener("click", exportCapsule);
  $("#export-capsule").addEventListener("click", exportCapsule);
  $("#capsule-clear").addEventListener("click", () => { state.capsule = { entries: [], notes: "", replay: null, virtual: [] }; saveCapsule(); updateCapsuleCount(); renderCapsule(); });
  $('[data-action="about"]').addEventListener("click", () => $("#about-dialog").showModal());
  $$('[data-about-close]').forEach(button => button.addEventListener("click", () => $("#about-dialog").close()));
}

async function initialize() {
  window.CernConsole = { state, decodeLcbFrame, decodeStarStream, openWindow, openLibrary, escapeHTML, showToast, downloadJSON, showEvidence, addVirtualEvent };
  initializeWindows();
  loadCapsule();
  scope.draw([], -1, "LCB");
  try {
    const response = await fetch("/data/catalog.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`Catalogue request returned HTTP ${response.status}`);
    const catalog = await response.json();
    if (catalog.schema !== "cern-gem-console/catalog-v1" || !Array.isArray(catalog.entries)) throw new Error("Unsupported catalogue schema");
    state.catalog = catalog;
    renderOverview();
    populateFilters();
    applyLibraryFilters();
    renderDocuments();
    renderFirmware();
    renderResearch();
    Object.entries(catalog.scenarios).forEach(([id, scenario]) => addOption($("#scenario-select"), id, scenario.title));
    addOption($("#scenario-select"), "custom", "Custom / imported stream");
    $("#about-boundaries").innerHTML = catalog.boundaries.map(boundary => `<li>${escapeHTML(boundary)}</li>`).join("");
    const lcbMap = Object.entries(catalog.protocols.lcb.data).map(([value, encoded]) => `<span>${encoded} → D${String(value).padStart(2, "0")}</span>`).join("") + Object.entries(catalog.protocols.lcb.control).map(([label, encoded]) => `<span>${encoded} → ${label}</span>`).join("");
    $("#lcb-reference").innerHTML = lcbMap;
    $("#star-reference").innerHTML = Object.entries(catalog.protocols.star.symbols).map(([encoded, symbol]) => `<span>${encoded} → ${escapeHTML(symbol.label)}</span>`).join("") + "<span>0 / F → INVALID</span>";
    bindActions();
    loadScenario("lcb-nominal");
    window.HeliosLab?.initialize();
    window.AtelierUI?.initialize();
    const openDestination = () => {
      const destination = window.location.hash.slice(1);
      if (["helios", "atelier"].includes(destination)) openWindow(destination);
    };
    openDestination();
    window.addEventListener("hashchange", openDestination);
    $("#source-state").textContent = "catalogue ready · read-only";
  } catch (error) {
    $("#source-state").textContent = "catalogue unavailable";
    $("#footer-status").textContent = "Startup failed";
    const box = document.createElement("div");
    box.className = "error-box";
    box.innerHTML = `<h2>Console data could not be loaded</h2><p>${escapeHTML(error.message)}</p><p>Start the local server with <code>python3 run.py</code> from <code>/media/cowboy/research/GEM/cern-console</code>. Do not open index.html through another origin.</p>`;
    $("#window-overview .window-body").replaceChildren(box);
    showToast(error.message);
  }
}

window.addEventListener("DOMContentLoaded", initialize);
