"use strict";

class VDIWorkstation {
  constructor(canvas) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.clipStack = [];
  }

  v_clrwk(color = "#101810") {
    this.context.save();
    this.context.setTransform(1, 0, 0, 1, 0, 0);
    this.context.fillStyle = color;
    this.context.fillRect(0, 0, this.canvas.width, this.canvas.height);
    this.context.restore();
  }

  vs_clip(enabled, rectangle = null) {
    this.context.restore();
    this.context.save();
    if (enabled && rectangle) {
      const [x, y, width, height] = rectangle;
      this.context.beginPath();
      this.context.rect(x, y, width, height);
      this.context.clip();
    }
  }

  v_pline(points, color = "#62ff70", width = 2) {
    if (!points.length) return;
    const context = this.context;
    context.beginPath();
    context.moveTo(points[0][0], points[0][1]);
    for (const [x, y] of points.slice(1)) context.lineTo(x, y);
    context.strokeStyle = color;
    context.lineWidth = width;
    context.lineJoin = "miter";
    context.stroke();
  }

  v_fillarea(points, fill, stroke = null) {
    if (!points.length) return;
    const context = this.context;
    context.beginPath();
    context.moveTo(points[0][0], points[0][1]);
    for (const [x, y] of points.slice(1)) context.lineTo(x, y);
    context.closePath();
    context.fillStyle = fill;
    context.fill();
    if (stroke) {
      context.strokeStyle = stroke;
      context.lineWidth = 1;
      context.stroke();
    }
  }

  v_bar(x, y, width, height, fill, stroke = null) {
    this.v_fillarea([[x, y], [x + width, y], [x + width, y + height], [x, y + height]], fill, stroke);
  }

  v_gtext(x, y, text, color = "#fff", font = "12px monospace", align = "left") {
    const context = this.context;
    context.fillStyle = color;
    context.font = font;
    context.textAlign = align;
    context.textBaseline = "alphabetic";
    context.fillText(String(text), x, y);
  }
}

class ObservationScope {
  constructor(canvas) {
    this.vdi = new VDIWorkstation(canvas);
    this.canvas = canvas;
  }

  draw(records, current = -1, protocol = "LCB") {
    const v = this.vdi;
    const width = this.canvas.width;
    const height = this.canvas.height;
    v.v_clrwk();
    v.v_gtext(18, 24, `${protocol} LOGICAL OBSERVATION / SYNTHETIC REPLAY`, "#d7ffd7", "bold 14px monospace");
    v.v_gtext(width - 18, 24, "NO HARDWARE CLOCK", "#ffb1b1", "12px monospace", "right");
    const left = 115;
    const right = width - 24;
    const top = 58;
    const rowGap = 57;
    const rows = protocol === "LCB" ? ["L0A / TAG", "BCR", "COMMAND", "ERROR"] : ["DATA / L0ID", "BCR / LS", "PR / LP", "ERROR"];
    const usable = Math.max(1, right - left);
    const count = Math.max(1, records.length);
    const step = usable / count;
    rows.forEach((label, index) => {
      const y = top + index * rowGap;
      v.v_gtext(16, y + 5, label, "#d7ffd7", "12px monospace");
      v.v_pline([[left, y + 18], [right, y + 18]], "#315238", 1);
      for (let tick = 0; tick <= count; tick += 1) {
        const x = left + tick * step;
        v.v_pline([[x, y + 14], [x, y + 21]], "#315238", 1);
      }
    });
    records.forEach((record, index) => {
      const x = left + index * step + 2;
      const w = Math.max(2, step - 4);
      const event = protocol === "LCB" ? this.lcbState(record) : this.starState(record);
      const values = [event.primary, event.secondary, event.command, event.error];
      const colors = ["#65ff78", "#f7bd54", "#72d5ff", "#ff5e6c"];
      values.forEach((active, row) => {
        if (!active) return;
        const y = top + row * rowGap;
        v.v_bar(x, y - 10, w, 23, colors[row]);
        if (w > 20) v.v_gtext(x + w / 2, y + 5, event.labels[row] || "1", "#101810", "bold 10px monospace", "center");
      });
      if (index % Math.max(1, Math.ceil(count / 12)) === 0) {
        v.v_gtext(x + w / 2, height - 15, String(index), "#9bb69f", "10px monospace", "center");
      }
    });
    if (current >= 0 && current < records.length) {
      const x = left + current * step + step / 2;
      v.v_pline([[x, 40], [x, height - 28]], "#ffffff", 2);
      v.v_fillarea([[x - 6, 38], [x + 6, 38], [x, 47]], "#ffffff");
    }
    if (!records.length) v.v_gtext(width / 2, height / 2, "Decode a stream to populate the scope", "#9bb69f", "16px monospace", "center");
  }

  lcbState(record) {
    const types = new Set((record.events || []).map(event => event.type));
    const tag = record.tag === null || record.tag === undefined ? "" : `${record.tag}`;
    return {
      primary: types.has("l0a") || types.has("tag") || types.has("register-command"),
      secondary: Boolean(record.bcr),
      command: types.has("command") || types.has("fast-command") || types.has("register-command"),
      error: Boolean(record.errors && record.errors.length),
      labels: [types.has("l0a") ? tag : "DATA", record.bcr ? "BCR" : "", record.status.startsWith("command") ? "CMD" : "K3", "ERR"],
    };
  }

  starState(record) {
    const symbol = record.symbol || {};
    return {
      primary: symbol.kind === "data" || record.valid,
      secondary: Boolean(record.bcr || record.ls),
      command: symbol.kind === "pr" || symbol.kind === "lp",
      error: Boolean(record.error),
      labels: [record.valid ? `${record.l0id}` : (symbol.data === null || symbol.data === undefined ? "D" : `${symbol.data}`), record.bcr ? "BCR" : "LS", symbol.label || "MODE", "ERR"],
    };
  }
}

window.VDIWorkstation = VDIWorkstation;
window.ObservationScope = ObservationScope;
