"use strict";

const ATELIER_PALETTE = ["#ffffff", "#000000", "#ff0000", "#00ff00", "#0000ff", "#00ffff", "#ffff00", "#ff00ff", "#808080", "#800000", "#008000", "#000080", "#008080", "#808000", "#800080", "#c0c0c0"];

function atelierRGB(color) {
  if (typeof color !== "string" || !/^#[0-9a-fA-F]{6}$/.test(color)) throw new Error(`Invalid RGB color ${color}`);
  return [1, 3, 5].map(index => parseInt(color.slice(index, index + 2), 16));
}

function atelierPaletteIndex(color) {
  const [red, green, blue] = atelierRGB(color);
  let best = [Infinity, 0];
  ATELIER_PALETTE.forEach((candidate, index) => {
    const [r, g, b] = atelierRGB(candidate);
    const distance = (red - r) ** 2 + (green - g) ** 2 + (blue - b) ** 2;
    if (distance < best[0]) best = [distance, index];
  });
  return best[1];
}

function atelierFormatNumber(value) {
  if (Math.abs(value) < 0.0005) value = 0;
  return value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
}

function atelierPSColor(color) { return atelierRGB(color).map(channel => atelierFormatNumber(channel / 255)).join(" "); }
function atelierPSText(text) { return String(text).replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)").replace(/\r/g, "\\r").replace(/\n/g, "\\n"); }

function atelierRoundedRectangle(object) {
  const { x, y, w, h } = object;
  const radius = Math.min(object.cornerRadius || 0, w / 2, h / 2);
  if (radius <= 0) return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
  const points = [];
  const corners = [[x + w - radius, y + radius, -90], [x + w - radius, y + h - radius, 0], [x + radius, y + h - radius, 90], [x + radius, y + radius, 180]];
  corners.forEach(([cx, cy, start]) => {
    for (let step = 0; step <= 8; step += 1) {
      const angle = (start + step * 90 / 8) * Math.PI / 180;
      points.push([cx + radius * Math.cos(angle), cy + radius * Math.sin(angle)]);
    }
  });
  return points;
}

function atelierEllipsePoints(object) {
  const cx = object.x + object.w / 2, cy = object.y + object.h / 2;
  return Array.from({ length: 64 }, (_, step) => [cx + object.w / 2 * Math.cos(step * 2 * Math.PI / 64), cy + object.h / 2 * Math.sin(step * 2 * Math.PI / 64)]);
}

function atelierQuillPoints(object) {
  const anchors = object.points.map(point => [point.x, point.y]);
  if (!object.smooth || anchors.length < 3) return anchors;
  const result = [anchors[0]];
  for (let index = 1; index < anchors.length - 1; index += 1) {
    const control = anchors[index];
    const endpoint = [(anchors[index][0] + anchors[index + 1][0]) / 2, (anchors[index][1] + anchors[index + 1][1]) / 2];
    const start = result[result.length - 1];
    for (let step = 1; step <= 8; step += 1) {
      const t = step / 8;
      result.push([(1 - t) ** 2 * start[0] + 2 * (1 - t) * t * control[0] + t * t * endpoint[0], (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * control[1] + t * t * endpoint[1]]);
    }
  }
  result.push(anchors[anchors.length - 1]);
  return result;
}

function atelierObjectPaths(object) {
  if (object.kind === "rectangle") return [[atelierRoundedRectangle(object), true]];
  if (object.kind === "ellipse") return [[atelierEllipsePoints(object), true]];
  if (object.kind === "line") return [[[[object.x1, object.y1], [object.x2, object.y2]], false]];
  if (object.kind === "quill") return [[atelierQuillPoints(object), Boolean(object.closed)]];
  if (object.kind === "sketch") return [[object.points.map(point => [point.x, point.y]), false]];
  return [];
}

function atelierPostScript(documentValue, encapsulated) {
  const objects = documentValue.objects.filter(item => documentValue.layers?.[String(item.layer ?? 1)] !== false);
  const lines = [
    `%!PS-Adobe-3.0${encapsulated ? " EPSF-3.0" : ""}`, "%%Creator: Atelier system formats",
    "%%Title: Atelier vector drawing", "%%DocumentData: Clean7Bit", "%%LanguageLevel: 2", "%%Pages: 1",
    "%%BoundingBox: 0 0 960 640", "%%HiResBoundingBox: 0 0 960 640", "%%EndComments", "%%Page: 1 1",
  ];
  if (!encapsulated) lines.push("<< /PageSize [960 640] >> setpagedevice");
  lines.push("1 setlinecap 1 setlinejoin", "1 setlinewidth");
  objects.forEach(object => {
    const stroke = atelierPSColor(object.stroke || "#000000"), fill = atelierPSColor(object.fill || "#ffffff");
    const width = Math.max(0.1, object.width || 1);
    if (object.kind === "text") {
      lines.push(`${stroke} setrgbcolor`, `/Courier findfont ${atelierFormatNumber(object.fontSize || 12)} scalefont setfont`, `${atelierFormatNumber(object.x)} ${atelierFormatNumber(640 - object.y)} moveto (${atelierPSText(object.text)}) show`);
      return;
    }
    atelierObjectPaths(object).forEach(([points, closed]) => {
      if (points.length < 2) return;
      const commands = ["newpath", `${atelierFormatNumber(points[0][0])} ${atelierFormatNumber(640 - points[0][1])} moveto`];
      points.slice(1).forEach(([x, y]) => commands.push(`${atelierFormatNumber(x)} ${atelierFormatNumber(640 - y)} lineto`));
      if (closed) commands.push("closepath");
      commands.push(`${stroke} setrgbcolor`, `${atelierFormatNumber(width)} setlinewidth`);
      if (closed && !object.hollow) commands.push(`gsave ${fill} setrgbcolor fill grestore`, "stroke");
      else commands.push("stroke");
      lines.push(...commands);
    });
  });
  lines.push("showpage", "%%Trailer", "%%EOF");
  return lines.join("\n") + "\n";
}

function atelierObjectBounds(object) {
  if (object.kind === "text") return [object.x, object.y - (object.fontSize || 12), object.x + object.text.length * (object.fontSize || 12) * 0.62, object.y + (object.fontSize || 12) * 0.25];
  const points = atelierObjectPaths(object).flatMap(([path]) => path);
  if (!points.length) return [0, 0, 0, 0];
  const xs = points.map(point => point[0]), ys = points.map(point => point[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

function atelierMetaRecord(command, points = [], integers = [], subcommand = 0) {
  const bytes = [];
  const u16 = value => { bytes.push(value & 255, (value >> 8) & 255); };
  const i16 = value => { const bounded = Math.max(-32768, Math.min(32767, Math.trunc(value))); u16(bounded < 0 ? 0x10000 + bounded : bounded); };
  [command, points.length, integers.length, subcommand].forEach(u16);
  points.forEach(([x, y]) => { i16(Math.round(x)); i16(Math.round(y)); });
  integers.forEach(i16);
  return bytes;
}

function atelierGemBytes(documentValue) {
  const objects = documentValue.objects || [];
  const bounds = objects.length ? objects.map(atelierObjectBounds) : [[0, 0, 0, 0]];
  const xmin = Math.floor(Math.min(...bounds.map(item => item[0]))), ymin = Math.floor(Math.min(...bounds.map(item => item[1])));
  const xmax = Math.ceil(Math.max(...bounds.map(item => item[2]))), ymax = Math.ceil(Math.max(...bounds.map(item => item[3])));
  const word = value => [value & 255, (value >> 8) & 255];
  const bytes = [255, 255];
  const headerWords = [24, 400, 2, xmin, ymin, xmax, ymax, 0, 0, 0, 0, 960, 640, 0];
  headerWords.forEach(value => bytes.push(...word(value)));
  while (bytes.length < 48) bytes.push(0);
  objects.filter(item => documentValue.layers?.[String(item.layer ?? 1)] !== false).forEach(object => {
    const stroke = atelierPaletteIndex(object.stroke || "#000000"), fill = atelierPaletteIndex(object.fill || "#ffffff");
    const width = Math.max(1, Math.round(object.width || 1));
    bytes.push(...atelierMetaRecord(16, [[width, 0]]));
    if (object.kind === "text") {
      bytes.push(...atelierMetaRecord(22, [], [stroke]));
      const characters = Array.from(object.text).map(character => character.charCodeAt(0) <= 255 ? character.charCodeAt(0) : 63);
      bytes.push(...atelierMetaRecord(8, [[object.x, object.y]], characters));
      return;
    }
    bytes.push(...atelierMetaRecord(17, [], [stroke]), ...atelierMetaRecord(15, [], [1]));
    atelierObjectPaths(object).forEach(([path, closed]) => {
      const points = path.map(point => [...point]);
      if (points.length < 2) return;
      if (closed && !object.hollow) bytes.push(...atelierMetaRecord(23, [], [1]), ...atelierMetaRecord(25, [], [fill]), ...atelierMetaRecord(9, points));
      if (closed) points.push(points[0]);
      bytes.push(...atelierMetaRecord(6, points));
    });
  });
  bytes.push(255, 255);
  return new Uint8Array(bytes);
}

window.AtelierFormats = { gemBytes: atelierGemBytes, postScript: atelierPostScript, paletteIndex: atelierPaletteIndex };

function atelierImportedDocument(objects, source = null) {
  return { schema: "cern-gem-console/atelier-document-v1", canvas: { width: 960, height: 640 }, layers: { 1: true, 2: true, 3: true }, activeLayer: 1, config: {}, objects, source_format: source };
}

function atelierReadGem(data) {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data);
  if (bytes.length < 50) throw new Error("GEM file is too short");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (view.getUint16(0, true) !== 0xFFFF) throw new Error("Invalid GEM magic");
  const length = view.getUint16(2, true);
  const version = view.getUint16(4, true), coords = view.getUint16(6, true);
  if (length < 15 || bytes.length < length * 2 + 2) throw new Error("Invalid GEM header length");
  const objects = [];
  let stroke = 1, fill = 0, width = 1, hollow = true, offset = length * 2, terminated = false, filledPoints = null;
  const nextObject = () => `A${String(objects.length + 1).padStart(6, "0")}`;
  while (offset < bytes.length) {
    const command = view.getUint16(offset, true);
    offset += 2;
    if (command === 0xFFFF) { terminated = true; break; }
    const pointCount = view.getUint16(offset, true), integerCount = view.getUint16(offset + 2, true), subcommand = view.getUint16(offset + 4, true);
    offset += 6;
    const points = [];
    for (let index = 0; index < pointCount; index += 1) {
      points.push([view.getInt16(offset, true), view.getInt16(offset + 2, true)]);
      offset += 4;
    }
    const integers = [];
    for (let index = 0; index < integerCount; index += 1) {
      integers.push(view.getInt16(offset, true)); offset += 2;
    }
    if (offset > bytes.length) throw new Error("GEM record exceeds file length");
    if (command === 16 && points.length) width = Math.max(1, points[0][0]);
    else if ([17, 22].includes(command) && integers.length) stroke = ((integers[0] % 16) + 16) % 16;
    else if (command === 23 && integers.length) hollow = integers[0] === 0;
    else if (command === 25 && integers.length) fill = ((integers[0] % 16) + 16) % 16;
    else if ([6, 8, 9].includes(command)) {
      if (command === 6 && filledPoints) {
        if (JSON.stringify(points.slice(0, -1)) === JSON.stringify(filledPoints)) {
          filledPoints = null;
          continue;
        }
        filledPoints = null;
      }
      const base = { id: nextObject(), layer: 1, stroke: ATELIER_PALETTE[stroke], fill: ATELIER_PALETTE[fill], hollow, width };
      if (command === 8) {
        objects.push({ ...base, kind: "text", x: points[0][0], y: points[0][1], text: integers.map(value => String.fromCharCode(value)).join(""), fontSize: 26 });
        filledPoints = null;
      } else if (points.length >= 2) {
        const closed = command === 9 || (points[0][0] === points.at(-1)[0] && points[0][1] === points.at(-1)[1]);
        const kind = points.length === 2 && !closed ? "line" : (closed ? "quill" : "sketch");
        const object = { ...base, kind };
        if (kind === "line") Object.assign(object, { x1: points[0][0], y1: points[0][1], x2: points[1][0], y2: points[1][1] });
        else Object.assign(object, { points: points.map(([x, y]) => ({ x, y })), closed, smooth: false, hollow: command === 9 ? false : hollow });
        objects.push(object);
        filledPoints = command === 9 ? points : null;
      }
    }
    void subcommand;
  }
  if (!terminated || offset !== bytes.length) throw new Error("Invalid GEM terminator or trailing bytes");
  return atelierImportedDocument(objects, { name: "GEM metafile", version, coords });
}

function atelierPSHex(values) {
  return `#${values.map(value => Math.max(0, Math.min(255, Math.round(Number(value) * 255))).toString(16).padStart(2, "0")).join("")}`;
}

function atelierPSUnescape(text) {
  let result = "";
  for (let index = 0; index < text.length; index += 1) {
    if (text[index] === "\\" && index + 1 < text.length) index += 1;
    result += text[index];
  }
  return result;
}

function atelierReadPostScript(text) {
  const objects = [];
  let stroke = "#000000", fill = "#ffffff", width = 1, fontSize = 12, path = null;
  const finish = () => {
    if (!path || path.points.length < 2) { path = null; return; }
    const kind = path.closed ? "quill" : (path.points.length === 2 ? "line" : "sketch");
    const object = { id: `A${String(objects.length + 1).padStart(6, "0")}`, kind, layer: 1, stroke, fill, hollow: !path.filled, width };
    if (kind === "line") Object.assign(object, { x1: path.points[0][0], y1: path.points[0][1], x2: path.points[1][0], y2: path.points[1][1] });
    else Object.assign(object, { points: path.points.map(([x, y]) => ({ x, y })), closed: path.closed, smooth: false });
    objects.push(object); path = null;
  };
  const lines = String(text).split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("%")) continue;
    if (["1 setlinecap 1 setlinejoin", "1 setlinewidth", "<< /PageSize [960 640] >> setpagedevice", "showpage"].includes(trimmed)) continue;
    if (trimmed === "newpath") { path = null; continue; }
    let match = trimmed.match(/^gsave ([\d.]+) ([\d.]+) ([\d.]+) setrgbcolor fill grestore$/);
    if (match) {
      if (!path) throw new Error("PostScript fill outside a path");
      fill = atelierPSHex(match.slice(1)); path.filled = true; continue;
    }
    match = trimmed.match(/^([\d.]+) ([\d.]+) ([\d.]+) setrgbcolor$/);
    if (match) { stroke = atelierPSHex(match.slice(1)); continue; }
    match = trimmed.match(/^([\d.]+) setlinewidth$/);
    if (match) { width = Number(match[1]); continue; }
    match = trimmed.match(/^\/Courier findfont ([\d.]+) scalefont setfont$/);
    if (match) { fontSize = Number(match[1]); continue; }
    match = trimmed.match(/^(-?[\d.]+) (-?[\d.]+) moveto \((.*)\) show$/);
    if (match) {
      objects.push({ id: `A${String(objects.length + 1).padStart(6, "0")}`, kind: "text", layer: 1, x: Number(match[1]), y: 640 - Number(match[2]), text: atelierPSUnescape(match[3]), fontSize, stroke, fill, hollow: true, width });
      continue;
    }
    match = trimmed.match(/^(-?[\d.]+) (-?[\d.]+) (moveto|lineto)$/);
    if (match) {
      if (match[3] === "moveto") path = { points: [], closed: false, filled: false };
      if (!path) throw new Error(`PostScript ${match[3]} outside a path`);
      path.points.push([Number(match[1]), 640 - Number(match[2])]); continue;
    }
    if (trimmed === "closepath") {
      if (!path) throw new Error("PostScript closepath outside a path");
      path.closed = true; continue;
    }
    if (trimmed === "stroke") { finish(); continue; }
    throw new Error(`Unsupported PostScript operator: ${trimmed}`);
  }
  if (path) finish();
  return atelierImportedDocument(objects, { name: "Atelier PostScript subset", executable: false });
}

window.AtelierFormats.readGem = atelierReadGem;
window.AtelierFormats.readPostScript = atelierReadPostScript;
