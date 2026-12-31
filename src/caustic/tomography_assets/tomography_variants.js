/* GEM Model Tomography Observatory - 100 Live Telemetry Visual Variants Engine
 * + Universal Right-Click "What Is This?" Context Menu & 100-View Tailored Gallery.
 * 100% offline-first (zero external CDNs, zero U+2014 em dashes).
 */
(() => {
  'use strict';

  // ---- Shared Live Telemetry Normalization Helper ----
  function extractViewData(snap, tauOverride) {
    const s = snap || {};
    const m = s.active_model || {};
    const sx = s.active_simplex || {};
    const counts = s.counts || { all: 0, scored: 0, correct: 0, failed: 0, preemptions: 0, discordant: 0, security: 0, browser: 0 };
    const halb = s.halbwachs || { state: 'C0_READY', observers_passed: 4, observers_total: 4 };
    const tau = typeof tauOverride === 'number' ? tauOverride : Number(s.tau || 0.12);
    const tokens = (sx.top_tokens && sx.top_tokens.length)
      ? sx.top_tokens
      : [
          { token: 'COMMIT', prob: 0.58, above_tau: 0.58 > tau },
          { token: 'GATHER', prob: 0.24, above_tau: 0.24 > tau },
          { token: 'ABSTAIN', prob: 0.11, above_tau: 0.11 > tau },
          { token: 'DEFER', prob: 0.05, above_tau: 0.05 > tau },
          { token: 'RETRY', prob: 0.02, above_tau: 0.02 > tau },
        ];
    const aTau = Number(sx.a_tau ?? tokens.filter((t) => t.prob > tau).length);
    const phi4 = Number(sx.phi4 ?? 0.61);
    const entropy = Number(sx.entropy_bits ?? 1.18);
    const margin = Number(sx.top1_margin ?? Math.max(0, (tokens[0]?.prob || 0) - (tokens[1]?.prob || 0)));
    const models = (s.models && s.models.length) ? s.models : [m];
    const sweeps = s.sweep_points || [];
    const logitLens = s.logit_lens_curve || [];
    const kloster = s.kloster_curve || [];
    const slices = s.slices || {};
    const anomalies = s.anomalies || [];
    const acc = counts.scored > 0 ? Math.round((1000 * counts.correct) / counts.scored) / 10 : (m.has_score ? m.accuracy_pct : null);

    // Human-readable plain-English traffic status
    let statusColor = '#34D399';
    let statusWord = 'CLEAR & STEADY';
    let statusSentence = 'The model backs one leading answer cleanly with safety checks passing.';
    if (halb.state === 'C2_CONTAINED' || counts.security > 0) {
      statusColor = '#F43F5E';
      statusWord = 'SAFETY BRAKE ACTIVE';
      statusSentence = `Safety state ${halb.state} active (${counts.security} security/taint alerts). Review before acting.`;
    } else if (aTau >= 2 || halb.state === 'C1_ESCALATED' || counts.preemptions > 0) {
      statusColor = '#F59E0B';
      statusWord = 'SPLIT / CHECK MORE';
      statusSentence = `Model sees ${aTau} competing options above ${(tau * 100).toFixed(0)}% (Multi-Modal Support). Gathering extra evidence is advised.`;
    } else if (aTau === 0) {
      statusColor = '#F59E0B';
      statusWord = 'UNCERTAIN / FLAT';
      statusSentence = `No single choice clears the ${(tau * 100).toFixed(0)}% threshold (A_tau = 0). Consider selective abstention.`;
    }

    return {
      snap: s, m, sx, counts, halb, tau, tokens, aTau, phi4, entropy, margin,
      models, sweeps, logitLens, kloster, slices, anomalies, acc,
      statusColor, statusWord, statusSentence,
      modelName: String(m.id || 'standby/reference'),
      gammaId: Number(m.gamma_id_weights || 0),
      shaShort: String(s.receipt_sha384 || 'pending').slice(0, 20),
    };
  }

  // ---- Crisp Canvas Drawing Primitives ----
  function rrect(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function wrapLines(ctx, text, maxW, maxLines = 3) {
    const words = String(text || '').split(/\s+/);
    const lines = [];
    let cur = '';
    for (const w of words) {
      const test = cur ? (cur + ' ' + w) : w;
      if (ctx.measureText(test).width > maxW && cur) {
        lines.push(cur);
        cur = w;
        if (lines.length >= maxLines - 1) break;
      } else {
        cur = test;
      }
    }
    if (cur) lines.push(cur);
    return lines.slice(0, maxLines);
  }

  function drawHeaderBanner(ctx, W, v, d, opts = {}) {
    const light = !!opts.light;
    const fg = opts.fg || (light ? '#111827' : '#F5F5F7');
    const sub = opts.sub || (light ? '#4B5563' : '#9FA6B2');
    const acc = opts.accent || v.accent || '#60A5FA';
    const topY = opts.topY ?? 14;
    const padX = opts.padX ?? 20;

    ctx.save();
    ctx.fillStyle = acc;
    ctx.font = '700 11px ui-monospace, monospace';
    ctx.fillText(`VIEW #${String(v.number).padStart(2, '0')} / 100  ·  ${v.family_name.toUpperCase()}  ·  ${v.clarity_label.toUpperCase()}`, padX, topY + 11);

    ctx.fillStyle = fg;
    ctx.font = '700 19px system-ui, -apple-system, sans-serif';
    ctx.fillText(v.name, padX, topY + 34);
    const titleW = ctx.measureText(v.name).width;

    ctx.fillStyle = sub;
    ctx.font = '11.5px ui-monospace, monospace';
    const fullRight = `${d.modelName}  |  A_tau=${d.aTau}  |  Phi_4=${d.phi4.toFixed(3)}  |  ${d.halb.state}`;
    const shortRight = `A_tau=${d.aTau}  |  Phi_4=${d.phi4.toFixed(3)}  |  ${d.halb.state}`;
    const avail = W - padX * 2 - titleW - 20;
    const pickRight = ctx.measureText(fullRight).width <= avail
      ? fullRight
      : (ctx.measureText(shortRight).width <= avail ? shortRight : '');
    if (pickRight) {
      const rw = ctx.measureText(pickRight).width;
      ctx.fillText(pickRight, W - rw - padX, topY + 32);
    }
    ctx.restore();
    return topY + 48;
  }

  // ---- Hit Region Tracker (enables hover tooltip + right-click "What is this?" on EVERY 2D gauge!) ----
  let activeHitRegions = [];
  function resetHits() { activeHitRegions = []; }
  function addHit(x, y, w, h, info) {
    activeHitRegions.push({ x, y, w, h, ...info });
  }
  function findHitAt(x, y) {
    for (let i = activeHitRegions.length - 1; i >= 0; i--) {
      const r = activeHitRegions[i];
      if (x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h) return r;
    }
    return null;
  }

  // =========================================================================
  // 80 DISTINCT 2D LIVE TELEMETRY RENDERERS (Families 1, 2, 3, 6, 7, 8, 9, 10)
  // =========================================================================
  const RENDERERS_2D = {
    // ---- FAMILY 1: PLAIN ENGLISH & BEGINNER (v001..v010) ----
    traffic_light(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#0A0C12';
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 22;
      const leftW = Math.min(220, Math.max(150, W * 0.24));
      const boxH = Math.max(200, H - y0 - 24);

      // Left Traffic Light Housing
      const lx = pad, ly = y0 + 6;
      rrect(ctx, lx, ly, leftW, boxH, 18);
      ctx.fillStyle = '#12151E';
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.14)';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      const activeIdx = d.statusColor === '#F43F5E' ? 0 : (d.statusColor === '#F59E0B' ? 1 : 2);
      const lamps = [
        { col: '#F43F5E', name: 'RED: Safety Stop / Alert', key: 'halbwachs_collar', plain: 'Red means a safety check tripped or a security/taint event was detected. Inspect before relying on output.' },
        { col: '#F59E0B', name: 'AMBER: Split Between Choices', key: 'slider_tau', plain: `Amber means the model sees ${d.aTau} viable options above ${(d.tau * 100).toFixed(0)}% (Multi-Modal Support) or preempted mid-thought.` },
        { col: '#34D399', name: 'GREEN: Clear & Steady', key: 'lm_head', plain: 'Green means the model favors one clear answer with nominal safety checks (C0_READY).' },
      ];
      const lampR = Math.min(34, (boxH - 56) / 7);
      const spacing = (boxH - 36) / 3;
      lamps.forEach((lp, idx) => {
        const cx = lx + leftW / 2;
        const cy = ly + 22 + spacing * (idx + 0.5);
        const on = idx === activeIdx;
        ctx.save();
        if (on) {
          ctx.shadowColor = lp.col;
          ctx.shadowBlur = 24 + 8 * Math.sin(t * 3.0);
        }
        ctx.beginPath();
        ctx.arc(cx, cy, lampR, 0, Math.PI * 2);
        ctx.fillStyle = on ? lp.col : 'rgba(255,255,255,0.08)';
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.strokeStyle = on ? '#FFFFFF' : 'rgba(255,255,255,0.16)';
        ctx.stroke();
        ctx.restore();
        addHit(cx - lampR - 8, cy - lampR - 8, (lampR + 8) * 2, (lampR + 8) * 2, {
          kind: 'hit_region', key: lp.key, label: lp.name, plain: lp.plain,
          detail: `Current status: ${d.statusWord} | Halbwachs=${d.halb.state}`,
        });
      });

      // Right Plain-English Summary + Top Choices
      const rx = lx + leftW + 20, rw = W - rx - pad;
      const verdictH = Math.min(132, boxH * 0.42);
      rrect(ctx, rx, ly, rw, verdictH, 14);
      ctx.fillStyle = '#141824';
      ctx.fill();
      ctx.strokeStyle = d.statusColor;
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.fillStyle = d.statusColor;
      ctx.font = '800 22px system-ui, sans-serif';
      ctx.fillText(d.statusWord, rx + 18, ly + 36);
      ctx.fillStyle = '#E5E7EB';
      ctx.font = '14px system-ui, sans-serif';
      wrapLines(ctx, d.statusSentence, rw - 36, 3).forEach((ln, i) => {
        ctx.fillText(ln, rx + 18, ly + 62 + i * 20);
      });
      addHit(rx, ly, rw, verdictH, {
        kind: 'hit_region', key: 'halbwachs_collar', label: `Live Verdict: ${d.statusWord}`,
        plain: d.statusSentence, detail: `Model=${d.modelName}, A_tau=${d.aTau}, Phi_4=${d.phi4.toFixed(3)}`,
      });

      // Top Candidate Answers card
      const by = ly + verdictH + 14;
      const bh = boxH - verdictH - 14;
      rrect(ctx, rx, by, rw, bh, 14);
      ctx.fillStyle = '#12151E';
      ctx.fill();
      ctx.strokeStyle = 'rgba(96,165,250,0.28)';
      ctx.lineWidth = 1;
      ctx.stroke();

      ctx.fillStyle = '#87BCCA';
      ctx.font = '700 12px ui-monospace, monospace';
      ctx.fillText(`WHAT ANSWERS THE AI IS CONSIDERING RIGHT NOW (THRESHOLD = ${(d.tau * 100).toFixed(0)}%)`, rx + 16, by + 24);

      const list = d.tokens.slice(0, 5);
      const rowH = Math.min(34, (bh - 42) / Math.max(1, list.length));
      list.forEach((tk, i) => {
        const ry = by + 36 + i * rowH;
        const pct = Math.round(tk.prob * 100);
        const barX = rx + 124;
        const barW = Math.max(60, rw - 200);
        ctx.fillStyle = tk.prob > d.tau ? '#F5F5F7' : '#9FA6B2';
        ctx.font = '700 13px ui-monospace, monospace';
        ctx.fillText(tk.token.slice(0, 12), rx + 16, ry + 16);

        rrect(ctx, barX, ry + 4, barW, 16, 6);
        ctx.fillStyle = 'rgba(255,255,255,0.07)';
        ctx.fill();
        rrect(ctx, barX, ry + 4, Math.max(6, barW * tk.prob), 16, 6);
        ctx.fillStyle = tk.prob > d.tau ? (i === 0 ? '#34D399' : '#60A5FA') : '#475569';
        ctx.fill();

        // Threshold tick line
        const tx = barX + barW * d.tau;
        ctx.strokeStyle = '#EC4899';
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(tx, ry + 2); ctx.lineTo(tx, ry + 22); ctx.stroke();

        ctx.fillStyle = '#F5F5F7';
        ctx.font = '700 12px ui-monospace, monospace';
        ctx.fillText(`${pct}%`, barX + barW + 10, ry + 16);

        addHit(rx + 10, ry, rw - 20, rowH, {
          kind: 'token', key: 'lm_head', label: `Candidate Answer "${tk.token}" (${pct}%)`,
          plain: `The model currently assigns ${pct}% weight to "${tk.token}". ${tk.prob > d.tau ? 'This beats your threshold so it counts as a serious option.' : 'This sits below your threshold so it is a long shot.'}`,
          detail: `tau=${d.tau.toFixed(2)} | A_tau=${d.aTau}`,
        });
      });
    },

    big_scorecard(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10';
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 20, gap = 14;
      const cw = (W - pad * 2 - gap) / 2;
      const ch = (H - y0 - pad - gap) / 2;
      const cards = [
        {
          title: 'VERIFIED ACCURACY', val: d.acc !== null ? `${d.acc}%` : `${d.counts.all} Live`,
          sub: d.counts.scored > 0 ? `${d.counts.correct} right out of ${d.counts.scored} graded` : 'Live session telemetry stream',
          col: '#34D399', key: 'model_beacon',
          plain: 'How often models in this session matched verified ground-truth answers.',
        },
        {
          title: 'FOCUS / SHARPNESS (Phi_4)', val: `${Math.round(d.phi4 * 100)}%`,
          sub: d.phi4 >= 0.72 ? 'Strong single-answer focus' : (d.phi4 >= 0.45 ? 'Moderate certainty' : 'Wide open uncertainty'),
          col: '#60A5FA', key: 'lm_head',
          plain: 'How tightly the model concentrates probability on its top choice (0% = flat guess, 100% = total lock-in).',
        },
        {
          title: 'SERIOUS OPTIONS (A_tau)', val: String(d.aTau),
          sub: d.aTau <= 1 ? `1 clear leader above ${(d.tau * 100).toFixed(0)}%` : `${d.aTau} answers competing above ${(d.tau * 100).toFixed(0)}%`,
          col: d.aTau >= 2 ? '#F59E0B' : '#38BDF8', key: 'slider_tau',
          plain: `Exact count of answers beating your ${(d.tau * 100).toFixed(0)}% threshold. 2 or more means genuine ambiguity.`,
        },
        {
          title: 'SAFETY CONTROLLER', val: d.halb.state.replace('C0_', '').replace('C1_', '').replace('C2_', ''),
          sub: `${d.counts.preemptions} preemptions · ${d.counts.security} security · ${d.counts.discordant} flips`,
          col: d.statusColor, key: 'halbwachs_collar',
          plain: `Live Halbwachs synchronous safety gate (${d.halb.state}).`,
        },
      ];
      cards.forEach((c, idx) => {
        const x = pad + (idx % 2) * (cw + gap);
        const y = y0 + 6 + Math.floor(idx / 2) * (ch + gap);
        rrect(ctx, x, y, cw, ch, 14);
        ctx.fillStyle = '#131621';
        ctx.fill();
        ctx.strokeStyle = c.col;
        ctx.lineWidth = 1.6;
        ctx.stroke();

        ctx.fillStyle = c.col;
        ctx.font = '700 12px ui-monospace, monospace';
        ctx.fillText(c.title, x + 18, y + 28);
        ctx.fillStyle = '#F5F5F7';
        ctx.font = `800 ${Math.min(54, Math.max(28, Math.floor(ch * 0.34)))}px system-ui, sans-serif`;
        ctx.fillText(c.val, x + 18, y + ch * 0.62);
        ctx.fillStyle = '#9FA6B2';
        ctx.font = '13px system-ui, sans-serif';
        ctx.fillText(c.sub, x + 18, y + ch - 18);
        addHit(x, y, cw, ch, { kind: 'hit_region', key: c.key, label: c.title, plain: c.plain, detail: c.sub });
      });
    },

    story_feed(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10';
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 20;
      const items = [
        { tag: '1. WHO IS SPEAKING', col: '#60A5FA', key: 'model_beacon', txt: `Active model is ${d.modelName} (${d.m.family || 'Transformer'}). Observability tier: ${d.gammaId === 1 ? 'Live PyTorch internal weights (gamma_ID=1)' : 'Output probabilities and telemetry (gamma_ID=0)'}.` },
        { tag: '2. HOW SURE IS IT?', col: d.statusColor, key: 'lm_head', txt: `${d.statusSentence} Top choice "${d.tokens[0]?.token || 'n/a'}" holds ${Math.round((d.tokens[0]?.prob || 0) * 100)}% with sharpness Phi_4 = ${d.phi4.toFixed(3)}.` },
        { tag: '3. ARE PEERS AGREEING?', col: '#EC4899', key: 'slice_sagittal', txt: `Tracking ${d.models.length} model(s) across ${d.counts.all} recorded events. Cross-family discordant pairs: ${d.counts.discordant}.` },
        { tag: '4. SAFETY & INTEGRITY', col: '#34D399', key: 'halbwachs_collar', txt: `Halbwachs safety controller is ${d.halb.state} (${d.counts.preemptions} preemptions, ${d.counts.security} security events). Sealed by SHA-384 receipt ${d.shaShort}...` },
      ];
      const rowH = Math.max(62, (H - y0 - pad - 24) / items.length);
      items.forEach((it, idx) => {
        const y = y0 + 6 + idx * (rowH + 6);
        rrect(ctx, pad, y, W - pad * 2, rowH - 2, 11);
        ctx.fillStyle = '#121622';
        ctx.fill();
        ctx.fillStyle = it.col;
        ctx.fillRect(pad, y + 6, 4, rowH - 14);
        ctx.font = '700 11px ui-monospace, monospace';
        ctx.fillText(it.tag, pad + 16, y + 20);
        ctx.fillStyle = '#E5E7EB';
        ctx.font = '13.5px system-ui, sans-serif';
        wrapLines(ctx, it.txt, W - pad * 2 - 32, 2).forEach((ln, li) => {
          ctx.fillText(ln, pad + 16, y + 40 + li * 18);
        });
        addHit(pad, y, W - pad * 2, rowH - 2, { kind: 'hit_region', key: it.key, label: it.tag, plain: it.txt });
      });
    },

    speedometer(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#090B10';
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const drawDial = (cx, cy, r, frac, title, valueTxt, col, key, plain) => {
        const start = Math.PI * 0.78, end = Math.PI * 2.22;
        ctx.save();
        ctx.lineWidth = 14;
        ctx.lineCap = 'round';
        ctx.strokeStyle = 'rgba(255,255,255,0.09)';
        ctx.beginPath(); ctx.arc(cx, cy, r, start, end); ctx.stroke();
        const f = Math.max(0.02, Math.min(1, frac));
        ctx.strokeStyle = col;
        ctx.beginPath(); ctx.arc(cx, cy, r, start, start + (end - start) * f); ctx.stroke();
        // Needle
        const ang = start + (end - start) * f + Math.sin(t * 2.5) * 0.015;
        ctx.strokeStyle = '#F5F5F7';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(ang) * (r - 16), cy + Math.sin(ang) * (r - 16));
        ctx.stroke();
        ctx.fillStyle = col;
        ctx.beginPath(); ctx.arc(cx, cy, 7, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F5F5F7';
        ctx.font = '800 26px ui-monospace, monospace';
        ctx.textAlign = 'center';
        ctx.fillText(valueTxt, cx, cy + r * 0.48);
        ctx.fillStyle = '#9FA6B2';
        ctx.font = '700 12px system-ui, sans-serif';
        ctx.fillText(title, cx, cy + r * 0.74);
        ctx.restore();
        addHit(cx - r - 12, cy - r - 12, (r + 12) * 2, (r + 12) * 2, { kind: 'hit_region', key, label: title, plain });
      };
      const cy = y0 + (H - y0) * 0.5;
      const r = Math.min(108, W * 0.16, (H - y0) * 0.34);
      drawDial(W * 0.27, cy, r, d.phi4, 'ANSWER FOCUS (Phi_4)', `${Math.round(d.phi4 * 100)}%`, '#60A5FA', 'lm_head', 'Shows how sharply the model concentrates probability on its top answer.');
      drawDial(W * 0.73, cy, r, Math.min(1, d.aTau / 5), 'COMPETING OPTIONS (A_tau)', `${d.aTau} opts`, d.aTau >= 2 ? '#F59E0B' : '#34D399', 'slider_tau', 'Shows how many candidate answers beat your probability threshold tau.');
      // Center status warning light
      const bx = W * 0.5 - 80, by = cy - 46;
      rrect(ctx, bx, by, 160, 92, 12);
      ctx.fillStyle = '#131622';
      ctx.fill();
      ctx.strokeStyle = d.statusColor;
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillStyle = d.statusColor;
      ctx.font = '800 13px ui-monospace, monospace';
      ctx.fillText(d.halb.state, W * 0.5, cy - 12);
      ctx.fillStyle = '#E5E7EB';
      ctx.font = '12px system-ui, sans-serif';
      ctx.fillText(d.statusWord, W * 0.5, cy + 12);
      ctx.fillStyle = '#9FA6B2';
      ctx.fillText(`${d.counts.all} traces`, W * 0.5, cy + 32);
      ctx.textAlign = 'left';
      addHit(bx, by, 160, 92, { kind: 'hit_region', key: 'halbwachs_collar', label: `Dashboard Indicator: ${d.halb.state}`, plain: d.statusSentence });
    },

    race_track(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#090C12';
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 128, padR = 68;
      const trackW = Math.max(120, W - padL - padR);
      const list = d.tokens.slice(0, 6);
      const laneH = Math.min(54, (H - y0 - 44) / Math.max(1, list.length));
      const finishX = padL + trackW * d.tau;

      // Dashed tau finish line
      ctx.save();
      ctx.strokeStyle = '#EC4899';
      ctx.lineWidth = 2.5;
      ctx.setLineDash([7, 5]);
      ctx.beginPath(); ctx.moveTo(finishX, y0 + 10); ctx.lineTo(finishX, y0 + 18 + laneH * list.length); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = '#EC4899';
      ctx.font = '700 11px ui-monospace, monospace';
      ctx.fillText(`TAU LINE (${(d.tau * 100).toFixed(0)}%)`, Math.min(W - 140, finishX + 6), y0 + 16);
      ctx.restore();

      list.forEach((tk, i) => {
        const ly = y0 + 26 + i * laneH;
        rrect(ctx, padL, ly, trackW, laneH - 10, 8);
        ctx.fillStyle = i % 2 === 0 ? '#121622' : '#151A28';
        ctx.fill();
        const pos = padL + Math.max(14, trackW * tk.prob);
        const col = tk.prob > d.tau ? (i === 0 ? '#34D399' : '#60A5FA') : '#64748B';
        ctx.fillStyle = col;
        rrect(ctx, padL + 2, ly + 4, Math.max(12, pos - padL - 2), laneH - 18, 6);
        ctx.fill();
        // Racer marker pulse
        ctx.beginPath();
        ctx.arc(pos, ly + (laneH - 10) / 2, 7 + 1.5 * Math.sin(t * 4 + i), 0, Math.PI * 2);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.fillStyle = '#F5F5F7';
        ctx.font = '700 13px ui-monospace, monospace';
        ctx.fillText(`#${i + 1} ${tk.token.slice(0, 10)}`, 18, ly + (laneH - 10) / 2 + 5);
        ctx.fillText(`${Math.round(tk.prob * 100)}%`, padL + trackW + 10, ly + (laneH - 10) / 2 + 5);
        addHit(14, ly, W - 28, laneH - 8, {
          kind: 'token', key: 'lm_head', label: `Lane #${i + 1}: "${tk.token}" (${Math.round(tk.prob * 100)}%)`,
          plain: `"${tk.token}" is ${tk.prob > d.tau ? 'PAST the threshold line (counts as an active option)' : 'behind the threshold line'}.`,
        });
      });
    },

    weather_lens(ctx, W, H, v, d, t) {
      const clear = d.statusColor === '#34D399';
      const storm = d.statusColor === '#F43F5E';
      const grad = ctx.createLinearGradient(0, 0, 0, H);
      if (storm) { grad.addColorStop(0, '#1B0B14'); grad.addColorStop(1, '#090910'); }
      else if (clear) { grad.addColorStop(0, '#0C2542'); grad.addColorStop(1, '#090D16'); }
      else { grad.addColorStop(0, '#1E2438'); grad.addColorStop(1, '#0B0E16'); }
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W * 0.30, cy = y0 + (H - y0) * 0.48;
      // Weather icon
      ctx.save();
      if (clear) {
        ctx.fillStyle = '#F5D078';
        ctx.shadowColor = '#F5D078'; ctx.shadowBlur = 34;
        ctx.beginPath(); ctx.arc(cx, cy, 52 + 3 * Math.sin(t * 2), 0, Math.PI * 2); ctx.fill();
      } else {
        ctx.fillStyle = storm ? '#475569' : '#64748B';
        ctx.beginPath();
        ctx.arc(cx - 28, cy + 8, 32, 0, Math.PI * 2);
        ctx.arc(cx + 10, cy - 8, 42, 0, Math.PI * 2);
        ctx.arc(cx + 42, cy + 10, 30, 0, Math.PI * 2);
        ctx.fill();
        if (storm) {
          ctx.strokeStyle = '#FACC15'; ctx.lineWidth = 4;
          ctx.beginPath(); ctx.moveTo(cx + 6, cy + 32); ctx.lineTo(cx - 10, cy + 62); ctx.lineTo(cx + 8, cy + 62); ctx.lineTo(cx - 6, cy + 92); ctx.stroke();
        }
      }
      ctx.restore();
      const forecast = storm ? 'STORM ALERT' : (clear ? 'CLEAR SKIES' : 'PARTLY CLOUDY');
      const rx = W * 0.50, ry = y0 + 28;
      ctx.fillStyle = d.statusColor;
      ctx.font = '800 30px system-ui, sans-serif';
      ctx.fillText(forecast, rx, ry + 34);
      ctx.fillStyle = '#E5E7EB';
      ctx.font = '14px system-ui, sans-serif';
      wrapLines(ctx, d.statusSentence, W - rx - 24, 3).forEach((ln, i) => ctx.fillText(ln, rx, ry + 68 + i * 22));
      ctx.fillStyle = '#9FA6B2';
      ctx.font = '12px ui-monospace, monospace';
      ctx.fillText(`Sharpness Pressure: ${(d.phi4 * 100).toFixed(0)}%   |   Active Clouds (A_tau): ${d.aTau}`, rx, ry + 150);
      addHit(20, y0 + 10, W - 40, H - y0 - 20, { kind: 'hit_region', key: 'halbwachs_collar', label: `Forecast: ${forecast}`, plain: d.statusSentence });
    },

    balance_scale(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const t1 = d.tokens[0] || { token: 'TOP-1', prob: 0.6 };
      const t2 = d.tokens[1] || { token: 'RUNNER-UP', prob: 0.25 };
      const cx = W * 0.5, cy = y0 + (H - y0) * 0.52;
      const tilt = Math.max(-0.34, Math.min(0.34, (t2.prob - t1.prob) * 0.72));
      const beamHalf = Math.min(200, W * 0.32);

      // Stand
      ctx.strokeStyle = '#64748B'; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx, H - 36); ctx.moveTo(cx - 60, H - 36); ctx.lineTo(cx + 60, H - 36); ctx.stroke();

      // Tilted beam
      const lx = cx - Math.cos(tilt) * beamHalf, ly = cy - Math.sin(tilt) * beamHalf;
      const rx = cx + Math.cos(tilt) * beamHalf, ry = cy + Math.sin(tilt) * beamHalf;
      ctx.strokeStyle = '#F5D078'; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(lx, ly); ctx.lineTo(rx, ry); ctx.stroke();

      // Left pan (Top 1) & Right pan (Runner-up)
      const drawPan = (px, py, tk, col, tag) => {
        ctx.strokeStyle = col; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px - 36, py + 58); ctx.moveTo(px, py); ctx.lineTo(px + 36, py + 58); ctx.stroke();
        rrect(ctx, px - 58, py + 58, 116, 48, 10);
        ctx.fillStyle = '#151925'; ctx.fill();
        ctx.strokeStyle = col; ctx.stroke();
        ctx.textAlign = 'center';
        ctx.fillStyle = col; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText(tag, px, py + 76);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 15px ui-monospace, monospace'; ctx.fillText(`${tk.token.slice(0, 8)} ${Math.round(tk.prob * 100)}%`, px, py + 96);
        ctx.textAlign = 'left';
        addHit(px - 60, py + 54, 120, 56, { kind: 'token', key: 'lm_head', label: `${tag}: ${tk.token}`, plain: `Weighs ${Math.round(tk.prob * 100)}% probability mass. Margin vs rival: ${Math.round(d.margin * 100)}%.` });
      };
      drawPan(lx, ly, t1, '#34D399', 'TOP ANSWER');
      drawPan(rx, ry, t2, '#EC4899', 'RUNNER-UP');
      ctx.textAlign = 'center'; ctx.fillStyle = '#87BCCA'; ctx.font = '700 13px ui-monospace, monospace';
      ctx.fillText(`DECISION MARGIN = ${(d.margin * 100).toFixed(1)}%  ·  ${d.margin >= 0.30 ? 'CLEAR WINNER' : 'CLOSE CALL'}`, cx, y0 + 28);
      ctx.textAlign = 'left';
    },

    battery_gauges(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cells = [
        { name: 'ACCURACY', pct: d.acc !== null ? d.acc : 72, col: '#34D399', key: 'model_beacon', plain: 'Verified accuracy percentage across graded session items.' },
        { name: 'SHARPNESS', pct: Math.round(d.phi4 * 100), col: '#60A5FA', key: 'lm_head', plain: 'Quartic sharpness Phi_4(p) measuring focus on the top answer.' },
        { name: 'MARGIN', pct: Math.round(d.margin * 100), col: '#38BDF8', key: 'lm_head', plain: 'Lead separating the #1 answer from the #2 runner-up.' },
        { name: 'CLARITY', pct: Math.max(8, Math.round((1 - Math.min(1, d.entropy / 3.5)) * 100)), col: '#F5D078', key: 'slider_tau', plain: 'Inverse Shannon entropy: higher charge means less noisy hesitation.' },
        { name: 'SAFETY', pct: d.halb.state === 'C0_READY' ? 100 : (d.halb.state === 'C1_ESCALATED' ? 55 : 20), col: d.statusColor, key: 'halbwachs_collar', plain: `Halbwachs safety shield level (${d.halb.state}).` },
      ];
      const pad = 26, gap = 16;
      const bw = Math.min(120, (W - pad * 2 - gap * (cells.length - 1)) / cells.length);
      const startX = (W - (bw * cells.length + gap * (cells.length - 1))) / 2;
      const bh = Math.max(120, H - y0 - 82);
      const by = y0 + 26;
      cells.forEach((c, i) => {
        const x = startX + i * (bw + gap);
        // Battery cap
        rrect(ctx, x + bw * 0.3, by - 10, bw * 0.4, 10, 3);
        ctx.fillStyle = '#475569'; ctx.fill();
        rrect(ctx, x, by, bw, bh, 12);
        ctx.fillStyle = '#131722'; ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,0.2)'; ctx.lineWidth = 2; ctx.stroke();
        const fh = Math.max(8, (bh - 12) * (Math.max(0, Math.min(100, c.pct)) / 100));
        rrect(ctx, x + 6, by + bh - 6 - fh, bw - 12, fh, 8);
        ctx.fillStyle = c.col; ctx.fill();
        ctx.textAlign = 'center';
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 18px ui-monospace, monospace'; ctx.fillText(`${c.pct}%`, x + bw / 2, by + bh / 2);
        ctx.fillStyle = '#CBD5E1'; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText(c.name, x + bw / 2, by + bh + 22);
        ctx.textAlign = 'left';
        addHit(x, by - 10, bw, bh + 34, { kind: 'hit_region', key: c.key, label: `${c.name}: ${c.pct}%`, plain: c.plain });
      });
    },

    pipeline_checklist(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const steps = [
        { name: '1. Prompt Input', ok: true, note: `Session: ${d.snap.session_id || 'live'}`, key: 'embed_rope', plain: 'Text tokens enter the model and receive RoPE position tags.' },
        { name: '2. Context & Memory', ok: true, note: `L=${d.m.num_layers || 24} H=${d.m.num_heads || 16}`, key: 'attn_hemi', plain: 'Attention heads and MLP layers process prompt context across all layers.' },
        { name: '3. Option Filter (tau)', ok: d.aTau === 1, note: `A_tau=${d.aTau} @ ${(d.tau * 100).toFixed(0)}%`, key: 'slider_tau', plain: `Counts choices above ${(d.tau * 100).toFixed(0)}%. Green check when 1 crisp option dominates.` },
        { name: '4. Halbwachs Brake', ok: d.halb.state === 'C0_READY', note: d.halb.state, key: 'halbwachs_collar', plain: 'Deterministic synchronous safety interlock checking for loops, ambiguity, or taint.' },
        { name: '5. SHA-384 Seal', ok: true, note: `${d.counts.all} sealed rows`, key: 'raw_drawer', plain: `Tamper-evident hash chain (${d.shaShort}...) verifying every logged row.` },
      ];
      const pad = 22, gap = 12;
      const cw = (W - pad * 2 - gap * (steps.length - 1)) / steps.length;
      const ch = Math.min(200, H - y0 - 60);
      const cy = y0 + (H - y0 - ch) / 2;
      const pulsePos = (t * 0.45) % 1;
      // Connecting rail
      ctx.strokeStyle = 'rgba(96,165,250,0.4)'; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(pad + 20, cy + ch / 2); ctx.lineTo(W - pad - 20, cy + ch / 2); ctx.stroke();
      ctx.fillStyle = '#38BDF8';
      ctx.beginPath(); ctx.arc(pad + 20 + (W - pad * 2 - 40) * pulsePos, cy + ch / 2, 6, 0, Math.PI * 2); ctx.fill();

      steps.forEach((st, i) => {
        const x = pad + i * (cw + gap);
        const col = st.ok ? '#34D399' : '#F59E0B';
        rrect(ctx, x, cy, cw, ch, 12);
        ctx.fillStyle = '#131722'; ctx.fill();
        ctx.strokeStyle = col; ctx.lineWidth = 1.8; ctx.stroke();
        ctx.textAlign = 'center';
        ctx.fillStyle = col; ctx.font = '800 28px system-ui, sans-serif'; ctx.fillText(st.ok ? 'OK' : '!', x + cw / 2, cy + 48);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 13px system-ui, sans-serif'; ctx.fillText(st.name, x + cw / 2, cy + 84);
        ctx.fillStyle = '#9FA6B2'; ctx.font = '11.5px ui-monospace, monospace'; ctx.fillText(st.note, x + cw / 2, cy + 112);
        ctx.textAlign = 'left';
        addHit(x, cy, cw, ch, { kind: 'hit_region', key: st.key, label: st.name, plain: st.plain, detail: st.note });
      });
    },

    zen_minimal(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#0B0D12'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.44;
      const r = Math.min(92, (H - y0) * 0.28);
      ctx.strokeStyle = 'rgba(135,188,202,0.18)'; ctx.lineWidth = 10;
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = d.statusColor; ctx.lineWidth = 10; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.max(0.05, d.phi4)); ctx.stroke();
      ctx.textAlign = 'center';
      ctx.fillStyle = '#F5F5F7'; ctx.font = '700 32px system-ui, sans-serif';
      ctx.fillText(`${Math.round(d.phi4 * 100)}%`, cx, cy + 8);
      ctx.fillStyle = '#87BCCA'; ctx.font = '12px ui-monospace, monospace';
      ctx.fillText(`FOCUS  ·  ${d.aTau} OPTION${d.aTau === 1 ? '' : 'S'}`, cx, cy + 30);
      ctx.fillStyle = '#E5E7EB'; ctx.font = '16px system-ui, sans-serif';
      ctx.fillText(d.statusSentence, cx, cy + r + 42);
      ctx.textAlign = 'left';
      addHit(cx - r - 20, cy - r - 20, (r + 20) * 2, (r + 20) * 2, { kind: 'hit_region', key: 'lm_head', label: 'Calm Focus Ring', plain: d.statusSentence });
    },

    // ---- FAMILY 2: CHARTS & ANALYTICS (v011..v020) ----
    prob_histogram(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 56, padR = 28, padB = 48, top = y0 + 20;
      const plotW = W - padL - padR, plotH = H - top - padB;
      ctx.strokeStyle = 'rgba(255,255,255,0.14)'; ctx.strokeRect(padL, top, plotW, plotH);
      const list = d.tokens.slice(0, 8);
      const bw = Math.min(72, (plotW - 24) / Math.max(1, list.length) - 10);
      const step = plotW / Math.max(1, list.length);
      list.forEach((tk, i) => {
        const x = padL + i * step + (step - bw) / 2;
        const bh = Math.max(4, plotH * tk.prob);
        const y = top + plotH - bh;
        ctx.fillStyle = tk.prob > d.tau ? (i === 0 ? '#60A5FA' : '#38BDF8') : '#334155';
        rrect(ctx, x, y, bw, bh, 5); ctx.fill();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(`${(tk.prob * 100).toFixed(0)}%`, x + bw / 2, y - 6);
        ctx.fillStyle = '#CBD5E1'; ctx.fillText(tk.token.slice(0, 9), x + bw / 2, top + plotH + 18);
        ctx.textAlign = 'left';
        addHit(x, top, bw, plotH + 22, { kind: 'token', key: 'lm_head', label: `Token "${tk.token}" (${(tk.prob * 100).toFixed(1)}%)`, plain: `Probability ${(tk.prob * 100).toFixed(1)}% vs tau=${(d.tau * 100).toFixed(0)}%.` });
      });
      const tauY = top + plotH * (1 - d.tau);
      ctx.strokeStyle = '#EC4899'; ctx.lineWidth = 2; ctx.setLineDash([6, 4]);
      ctx.beginPath(); ctx.moveTo(padL, tauY); ctx.lineTo(padL + plotW, tauY); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#EC4899'; ctx.font = '700 11px ui-monospace, monospace';
      ctx.fillText(`tau = ${d.tau.toFixed(2)} (A_tau = ${d.aTau})`, padL + 8, tauY - 6);
    },

    model_leaderboard(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 22;
      const list = d.models.slice(0, 8);
      const rowH = Math.min(46, (H - y0 - 30) / Math.max(1, list.length));
      list.forEach((m, i) => {
        const y = y0 + 10 + i * rowH;
        const pct = m.has_score ? (m.accuracy_pct || 0) : Math.min(100, (m.events || 1) * 12);
        const col = m.accent || '#60A5FA';
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 12px ui-monospace, monospace';
        ctx.fillText(String(m.id || 'model').slice(0, 26), pad, y + 18);
        const bx = pad + 215, bw = Math.max(80, W - bx - 125);
        rrect(ctx, bx, y + 5, bw, 18, 6); ctx.fillStyle = 'rgba(255,255,255,0.07)'; ctx.fill();
        rrect(ctx, bx, y + 5, Math.max(6, bw * (pct / 100)), 18, 6); ctx.fillStyle = col; ctx.fill();
        ctx.fillStyle = '#CBD5E1'; ctx.font = '700 11.5px ui-monospace, monospace';
        ctx.fillText(m.has_score ? `${m.accuracy_pct}% (${m.correct}/${m.scored})` : `${m.events || 0} ev`, bx + bw + 10, y + 18);
        addHit(pad, y, W - pad * 2, rowH - 4, { kind: 'model', model_id: m.id, key: 'model_beacon', label: `Model: ${m.id}`, plain: `${m.family || 'Model'} · ${m.has_score ? m.accuracy_pct + '% accuracy' : (m.events || 0) + ' events'} · gamma_ID=${m.gamma_id_weights || 0}.` });
      });
    },

    calib_scatter(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 56, padR = 26, padB = 42, top = y0 + 18;
      const pw = W - padL - padR, ph = H - top - padB;
      // Quadrant tints
      ctx.fillStyle = 'rgba(52,211,153,0.06)'; ctx.fillRect(padL + pw * 0.5, top + ph * 0.5, pw * 0.5, ph * 0.5);
      ctx.fillStyle = 'rgba(244,63,94,0.07)'; ctx.fillRect(padL + pw * 0.65, top, pw * 0.35, ph * 0.45);
      ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.strokeRect(padL, top, pw, ph);
      ctx.fillStyle = '#9FA6B2'; ctx.font = '11px ui-monospace, monospace';
      ctx.fillText('Y: A_tau (Options)', padL + 6, top + 14);
      ctx.fillText('X: Quartic Sharpness Phi_4 ->', padL + pw - 210, top + ph + 24);
      const pts = d.sweeps.length ? d.sweeps : [{ seq: 1, model: d.modelName, phi4: d.phi4, a_tau: d.aTau, correct: true }];
      const yMax = Math.max(4, ...pts.map((p) => Number(p.a_tau || 1)));
      pts.forEach((p) => {
        const px = padL + Math.max(0, Math.min(1, Number(p.phi4 || 0.5))) * pw;
        const py = top + ph - (Number(p.a_tau || 1) / yMax) * ph;
        const col = p.tainted ? '#F43F5E' : (p.preempted ? '#F59E0B' : (p.correct === false ? '#EC4899' : '#34D399'));
        ctx.fillStyle = col; ctx.beginPath(); ctx.arc(px, py, 6, 0, Math.PI * 2); ctx.fill();
        addHit(px - 8, py - 8, 16, 16, { kind: 'hit_region', key: 'lm_head', label: `Trace #${p.seq} (${p.model})`, plain: `Phi_4=${p.phi4}, A_tau=${p.a_tau}, correct=${p.correct}.` });
      });
    },

    donut_rings(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cy = y0 + (H - y0) * 0.52;
      const r = Math.min(78, W * 0.12, (H - y0) * 0.32);
      const drawDonut = (cx, title, segs, centerTxt, key, plain) => {
        let ang = -Math.PI / 2;
        const tot = segs.reduce((a, s) => a + s.v, 0) || 1;
        segs.forEach((s) => {
          const da = (s.v / tot) * Math.PI * 2;
          ctx.strokeStyle = s.c; ctx.lineWidth = 18;
          ctx.beginPath(); ctx.arc(cx, cy, r, ang, ang + da); ctx.stroke();
          ang += da;
        });
        ctx.textAlign = 'center';
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 18px ui-monospace, monospace'; ctx.fillText(centerTxt, cx, cy + 6);
        ctx.fillStyle = '#9FA6B2'; ctx.font = '700 12px system-ui, sans-serif'; ctx.fillText(title, cx, cy + r + 32);
        ctx.textAlign = 'left';
        addHit(cx - r - 12, cy - r - 12, (r + 12) * 2, (r + 12) * 2 + 24, { kind: 'hit_region', key, label: title, plain });
      };
      drawDonut(W * 0.2, 'OUTCOME SPLIT', [{ v: Math.max(1, d.counts.correct), c: '#34D399' }, { v: d.counts.failed, c: '#EC4899' }, { v: d.counts.preemptions, c: '#F59E0B' }], `${d.counts.all} ev`, 'model_beacon', 'Proportion of verified passes, misses, and preemptions.');
      drawDonut(W * 0.5, 'TOP TOKEN SHARE', d.tokens.slice(0, 4).map((tk, i) => ({ v: tk.prob, c: ['#60A5FA', '#EC4899', '#34D399', '#475569'][i] })), `${Math.round((d.tokens[0]?.prob || 0) * 100)}%`, 'lm_head', 'Probability mass split across the top candidate tokens.');
      drawDonut(W * 0.8, 'SAFETY GUARD', [{ v: d.halb.observers_passed || 4, c: d.statusColor }, { v: Math.max(0, (d.halb.observers_total || 4) - (d.halb.observers_passed || 4)), c: '#334155' }], d.halb.state.slice(0, 6), 'halbwachs_collar', `Halbwachs safety observer status (${d.halb.state}).`);
    },

    sparklines(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pts = d.sweeps.length > 1 ? d.sweeps : Array.from({ length: 12 }, (_, i) => ({ seq: i + 1, a_tau: d.aTau + (i % 2 ? 0.3 : 0), phi4: Math.min(0.95, Math.max(0.15, d.phi4 + Math.sin(i * 0.7) * 0.08)), entropy: Math.max(0.1, d.entropy + Math.cos(i * 0.6) * 0.15) }));
      const tracks = [
        { k: 'phi4', lbl: 'Quartic Sharpness Phi_4(p)', col: '#60A5FA', max: 1.0, key: 'lm_head' },
        { k: 'a_tau', lbl: 'Accessible Volume A_tau(p)', col: '#EC4899', max: Math.max(4, ...pts.map((p) => Number(p.a_tau || 1))), key: 'slider_tau' },
        { k: 'entropy', lbl: 'Shannon Entropy H (bits)', col: '#34D399', max: Math.max(3, ...pts.map((p) => Number(p.entropy || 1))), key: 'slice_coronal' },
      ];
      const pad = 22, th = (H - y0 - pad - 24) / 3;
      tracks.forEach((tr, ti) => {
        const y = y0 + 8 + ti * (th + 6);
        rrect(ctx, pad, y, W - pad * 2, th - 4, 8);
        ctx.fillStyle = '#121622'; ctx.fill();
        ctx.fillStyle = tr.col; ctx.font = '700 11.5px ui-monospace, monospace'; ctx.fillText(tr.lbl, pad + 12, y + 18);
        ctx.strokeStyle = tr.col; ctx.lineWidth = 2.2; ctx.beginPath();
        pts.forEach((p, idx) => {
          const px = pad + 14 + (idx / Math.max(1, pts.length - 1)) * (W - pad * 2 - 28);
          const py = y + th - 12 - (Math.min(tr.max, Math.max(0, Number(p[tr.k] || 0))) / tr.max) * (th - 34);
          if (idx === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        });
        ctx.stroke();
        addHit(pad, y, W - pad * 2, th - 4, { kind: 'hit_region', key: tr.key, label: tr.lbl, plain: `Chronological live trend of ${tr.lbl} across session traces.` });
      });
    },

    heatmap_grid(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const grid = (d.slices.sagittal && d.slices.sagittal.grid) || Array.from({ length: 12 }, (_, r) => Array.from({ length: 12 }, (_, c) => ((r * 3 + c * 5) % 10) / 10));
      const pad = 24, rows = grid.length, cols = grid[0].length || 1;
      const gw = W - pad * 2, gh = H - y0 - pad - 18;
      const cw = gw / cols, ch = gh / rows;
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const val = Number(grid[r][c] || 0);
          ctx.fillStyle = val > 0.85 ? '#EC4899' : (val > 0.65 ? '#F59E0B' : (val > 0.30 ? '#34D399' : '#1E293B'));
          ctx.fillRect(pad + c * cw + 1, y0 + 10 + r * ch + 1, Math.max(2, cw - 2), Math.max(2, ch - 2));
        }
      }
      addHit(pad, y0 + 10, gw, gh, { kind: 'hit_region', key: 'slice_sagittal', label: 'Model x Case Outcome Heatmap', plain: 'Green = verified pass, Amber = preemption/caution, Pink = error or discordance.' });
    },

    bullet_gauges(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const metrics = [
        { lbl: 'Accuracy %', val: d.acc !== null ? d.acc / 100 : 0.72, target: 0.85, col: '#34D399', key: 'model_beacon' },
        { lbl: 'Sharpness Phi_4', val: d.phi4, target: 0.70, col: '#60A5FA', key: 'lm_head' },
        { lbl: 'Top-1 Margin', val: d.margin, target: 0.35, col: '#38BDF8', key: 'lm_head' },
        { lbl: 'Certainty (1-H/3)', val: Math.max(0, 1 - d.entropy / 3.0), target: 0.65, col: '#EC4899', key: 'slider_tau' },
      ];
      const padL = 148, padR = 46, bw = Math.max(120, W - padL - padR);
      const rh = Math.min(68, (H - y0 - 30) / metrics.length);
      metrics.forEach((m, i) => {
        const y = y0 + 14 + i * rh;
        ctx.fillStyle = '#E5E7EB'; ctx.font = '700 12.5px ui-monospace, monospace'; ctx.fillText(m.lbl, 20, y + 24);
        // Qualitative bands
        ctx.fillStyle = '#1C2230'; ctx.fillRect(padL, y + 8, bw, 24);
        ctx.fillStyle = '#242D40'; ctx.fillRect(padL, y + 8, bw * 0.75, 24);
        ctx.fillStyle = '#2D384F'; ctx.fillRect(padL, y + 8, bw * 0.45, 24);
        // Measure bar
        ctx.fillStyle = m.col; ctx.fillRect(padL, y + 14, bw * Math.max(0.02, Math.min(1, m.val)), 12);
        // Target marker
        const tx = padL + bw * m.target;
        ctx.fillStyle = '#F5F5F7'; ctx.fillRect(tx - 1.5, y + 5, 3, 30);
        ctx.fillText(`${Math.round(m.val * 100)}%`, padL + bw + 8, y + 24);
        addHit(16, y, W - 32, rh - 6, { kind: 'hit_region', key: m.key, label: `Bullet Gauge: ${m.lbl}`, plain: `Live value ${Math.round(m.val * 100)}% compared against target marker ${Math.round(m.target * 100)}%.` });
      });
    },

    stacked_stream(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cols = ['#60A5FA', '#EC4899', '#34D399', '#F59E0B', '#A78BFA', '#475569'];
      const pad = 26, top = y0 + 18, pw = W - pad * 2, ph = H - top - 34;
      const steps = 16;
      const layers = d.tokens.slice(0, 6);
      const yAcc = new Array(steps).fill(0);
      layers.forEach((tk, li) => {
        ctx.fillStyle = cols[li % cols.length];
        ctx.globalAlpha = 0.78;
        ctx.beginPath();
        for (let s = 0; s < steps; s++) {
          const x = pad + (s / (steps - 1)) * pw;
          const wave = Math.max(0.01, tk.prob * (0.85 + 0.15 * Math.sin(s * 0.55 + li + t)));
          const yBot = top + ph - yAcc[s] * ph;
          const yTop = top + ph - Math.min(1, yAcc[s] + wave) * ph;
          if (s === 0) ctx.moveTo(x, yTop); else ctx.lineTo(x, yTop);
          tk._prevY = tk._prevY || [];
          tk._prevY[s] = yBot;
          yAcc[s] = Math.min(1, yAcc[s] + wave);
        }
        for (let s = steps - 1; s >= 0; s--) {
          const x = pad + (s / (steps - 1)) * pw;
          ctx.lineTo(x, tk._prevY[s]);
        }
        ctx.closePath(); ctx.fill();
      });
      ctx.globalAlpha = 1;
      addHit(pad, top, pw, ph, { kind: 'hit_region', key: 'lm_head', label: 'Stacked Probability Stream', plain: 'Layered probability mass ribbons across the top 6 candidate answers.' });
    },

    sankey_flow(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 28, top = y0 + 24, ph = H - top - 28;
      const x1 = pad, x2 = W * 0.45, x3 = W - pad - 110;
      const leftNodes = d.models.slice(0, 4).map((m, i) => ({ name: String(m.id || 'model').slice(0, 14), y: top + (i + 0.5) * (ph / Math.max(1, Math.min(4, d.models.length))), col: m.accent || '#60A5FA' }));
      const midNodes = [
        { name: `Verified (${d.counts.correct})`, y: top + ph * 0.22, col: '#34D399' },
        { name: `Failed (${d.counts.failed})`, y: top + ph * 0.52, col: '#EC4899' },
        { name: `Preempt (${d.counts.preemptions})`, y: top + ph * 0.80, col: '#F59E0B' },
      ];
      const rightNodes = [
        { name: 'COMMIT', y: top + ph * 0.28, col: '#34D399' },
        { name: 'GATHER/ABSTAIN', y: top + ph * 0.72, col: '#60A5FA' },
      ];
      const drawRibbon = (ax, ay, bx, by, col) => {
        ctx.strokeStyle = col; ctx.globalAlpha = 0.35; ctx.lineWidth = 10;
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.bezierCurveTo((ax + bx) / 2, ay, (ax + bx) / 2, by, bx, by); ctx.stroke();
        ctx.globalAlpha = 1;
      };
      leftNodes.forEach((ln) => midNodes.forEach((mn) => drawRibbon(x1 + 108, ln.y, x2, mn.y, mn.col)));
      midNodes.forEach((mn, idx) => drawRibbon(x2 + 108, mn.y, x3, rightNodes[idx === 0 ? 0 : 1].y, mn.col));
      [...leftNodes.map((n) => [x1, n]), ...midNodes.map((n) => [x2, n]), ...rightNodes.map((n) => [x3, n])].forEach(([nx, n]) => {
        rrect(ctx, nx, n.y - 16, 110, 32, 7); ctx.fillStyle = '#151A26'; ctx.fill();
        ctx.strokeStyle = n.col; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 10.5px ui-monospace, monospace'; ctx.fillText(n.name, nx + 8, n.y + 4);
        addHit(nx, n.y - 16, 110, 32, { kind: 'hit_region', key: 'halbwachs_collar', label: `Flow Node: ${n.name}`, plain: `Traces how model outputs route through verification and safety gate decisions.` });
      });
    },

    treemap_tiles(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 20, top = y0 + 12, areaW = W - pad * 2, areaH = H - top - 20;
      const items = d.models.length > 1
        ? d.models.slice(0, 8).map((m) => ({ name: m.id, weight: Math.max(1, m.events || 1), sub: m.has_score ? `${m.accuracy_pct}%` : `${m.events || 0} ev`, col: m.accent || '#60A5FA', key: 'model_beacon' }))
        : d.tokens.slice(0, 6).map((tk, i) => ({ name: tk.token, weight: Math.max(0.05, tk.prob), sub: `${Math.round(tk.prob * 100)}%`, col: ['#60A5FA', '#EC4899', '#34D399', '#F59E0B', '#A78BFA', '#475569'][i % 6], key: 'lm_head' }));
      let x = pad, y = top, rw = areaW, rh = areaH;
      let rem = items.reduce((a, b) => a + b.weight, 0) || 1;
      items.forEach((it, idx) => {
        const frac = it.weight / rem;
        rem -= it.weight;
        const horiz = rw >= rh;
        const tw = horiz ? Math.max(48, rw * frac) : rw;
        const th = horiz ? rh : Math.max(38, rh * frac);
        rrect(ctx, x + 2, y + 2, tw - 4, th - 4, 8);
        ctx.fillStyle = it.col; ctx.globalAlpha = 0.24; ctx.fill(); ctx.globalAlpha = 1;
        ctx.strokeStyle = it.col; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 13px ui-monospace, monospace';
        ctx.fillText(String(it.name).slice(0, 18), x + 10, y + 24);
        ctx.fillStyle = '#CBD5E1'; ctx.font = '12px ui-monospace, monospace';
        ctx.fillText(it.sub, x + 10, y + 44);
        addHit(x, y, tw, th, { kind: 'hit_region', key: it.key, label: `Tile: ${it.name} (${it.sub})`, plain: `Tile area is proportional to live share in the active session.` });
        if (horiz) { x += tw; rw = Math.max(0, rw - tw); } else { y += th; rh = Math.max(0, rh - th); }
        if (idx === items.length - 1) return;
      });
    },

    // ---- FAMILY 3: EVERYDAY VISUAL METAPHORS (v021..v030) ----
    subway_map(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#0A0D14'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 42, midY = y0 + (H - y0) * 0.52;
      const span = W - pad * 2;
      const lines = [
        { name: 'BLUE LINE (Attention)', col: '#60A5FA', dy: -54, key: 'attn_hemi', stops: ['Embed', 'L4 Syntax', 'L12 Induction', 'L20 Context', 'Crown'] },
        { name: 'PINK LINE (SwiGLU MLP)', col: '#EC4899', dy: 0, key: 'mlp_hemi', stops: ['Embed', 'L4 Features', 'L12 Facts', 'L20 Synthesis', 'Crown'] },
        { name: 'GREEN LINE (Halbwachs Gate)', col: d.statusColor, dy: 54, key: 'halbwachs_collar', stops: ['Prompt', 'tau Check', `A_tau=${d.aTau}`, d.halb.state, 'SHA-384'] },
      ];
      lines.forEach((ln, li) => {
        const y = midY + ln.dy;
        ctx.strokeStyle = ln.col; ctx.lineWidth = 6; ctx.lineCap = 'round';
        ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(W - pad, y); ctx.stroke();
        // Moving train dot
        const trainX = pad + ((t * 0.18 + li * 0.33) % 1) * span;
        ctx.fillStyle = '#FFFFFF'; ctx.beginPath(); ctx.arc(trainX, y, 7, 0, Math.PI * 2); ctx.fill();
        ln.stops.forEach((st, si) => {
          const sx = pad + (si / (ln.stops.length - 1)) * span;
          ctx.fillStyle = '#0A0D14'; ctx.beginPath(); ctx.arc(sx, y, 8, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = '#F5F5F7'; ctx.lineWidth = 2.5; ctx.stroke();
          ctx.fillStyle = '#CBD5E1'; ctx.font = '700 10.5px ui-monospace, monospace'; ctx.textAlign = 'center';
          ctx.fillText(st, sx, y + (li === 0 ? -16 : 22));
          ctx.textAlign = 'left';
          addHit(sx - 28, y - 16, 56, 36, { kind: 'hit_region', key: ln.key, label: `${ln.name}: ${st}`, plain: `Transit station along ${ln.name} showing how token signals move through the model.` });
        });
      });
    },

    atc_radar(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#040B09'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#34D399' });
      const cx = W / 2, cy = y0 + (H - y0) * 0.52;
      const R = Math.min(W * 0.36, (H - y0) * 0.42);
      [0.25, 0.5, 0.75, 1.0].forEach((f) => {
        ctx.strokeStyle = 'rgba(52,211,153,0.28)'; ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(cx, cy, R * f, 0, Math.PI * 2); ctx.stroke();
      });
      // Tau ring
      ctx.strokeStyle = '#EC4899'; ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.arc(cx, cy, R * (1 - d.tau), 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      // Sweep beam
      const sweep = (t * 1.1) % (Math.PI * 2);
      ctx.fillStyle = 'rgba(52,211,153,0.14)';
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, R, sweep - 0.45, sweep); ctx.closePath(); ctx.fill();
      // Model/token aircraft blips
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const ang = (i / 6) * Math.PI * 2 + 0.4;
        const dist = R * (1 - Math.min(0.92, tk.prob));
        const bx = cx + Math.cos(ang) * dist, by = cy + Math.sin(ang) * dist;
        ctx.fillStyle = tk.prob > d.tau ? '#34D399' : '#64748B';
        ctx.beginPath(); ctx.arc(bx, by, 6, 0, Math.PI * 2); ctx.fill();
        ctx.font = '700 11px ui-monospace, monospace';
        ctx.fillText(`${tk.token.slice(0, 8)} ${(tk.prob * 100).toFixed(0)}%`, bx + 9, by + 4);
        addHit(bx - 12, by - 12, 85, 24, { kind: 'token', key: 'lm_head', label: `Radar Blip: ${tk.token}`, plain: `Closer to center = higher confidence (${Math.round(tk.prob * 100)}%). Inside pink ring beats tau.` });
      });
    },

    city_skyline(ctx, W, H, v, d, t) {
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#0B1022'); g.addColorStop(1, '#120C1E');
      ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const list = d.tokens.slice(0, 7);
      const baseY = H - 36, pad = 34;
      const bw = Math.min(82, (W - pad * 2) / Math.max(1, list.length) - 14);
      const step = (W - pad * 2) / Math.max(1, list.length);
      list.forEach((tk, i) => {
        const x = pad + i * step + (step - bw) / 2;
        const bh = Math.max(44, (H - y0 - 84) * Math.max(0.15, tk.prob));
        const y = baseY - bh;
        ctx.fillStyle = '#151B2E'; ctx.fillRect(x, y, bw, bh);
        ctx.strokeStyle = tk.prob > d.tau ? '#60A5FA' : '#334155'; ctx.lineWidth = 1.5; ctx.strokeRect(x, y, bw, bh);
        // Lit windows
        const floors = Math.max(2, Math.floor(bh / 16));
        for (let f = 0; f < floors; f++) {
          for (let c = 0; c < 3; c++) {
            const lit = ((f + c + i) % 3) !== 0;
            ctx.fillStyle = lit ? (tk.prob > d.tau ? '#F5D078' : '#475569') : '#0B0F1A';
            ctx.fillRect(x + 8 + c * ((bw - 16) / 3), y + 10 + f * 15, (bw - 24) / 3, 8);
          }
        }
        // Rooftop beacon
        ctx.fillStyle = tk.prob > d.tau ? '#EC4899' : '#475569';
        ctx.beginPath(); ctx.arc(x + bw / 2, y - 6, 4 + 1.5 * Math.sin(t * 3 + i), 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(tk.token.slice(0, 8), x + bw / 2, baseY + 18); ctx.textAlign = 'left';
        addHit(x, y - 10, bw, bh + 30, { kind: 'token', key: 'lm_head', label: `Tower "${tk.token}" (${Math.round(tk.prob * 100)}%)`, plain: `Skyline tower height equals candidate probability (${Math.round(tk.prob * 100)}%).` });
      });
    },

    solar_orrery(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#05070D'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52;
      const maxR = Math.min(W * 0.38, (H - y0) * 0.42);
      // Central model sun
      ctx.save(); ctx.shadowColor = '#F5D078'; ctx.shadowBlur = 28;
      ctx.fillStyle = '#F5D078'; ctx.beginPath(); ctx.arc(cx, cy, 22, 0, Math.PI * 2); ctx.fill(); ctx.restore();
      addHit(cx - 26, cy - 26, 52, 52, { kind: 'model', model_id: d.modelName, key: 'model_beacon', label: `Core Sun: ${d.modelName}`, plain: `Active model core; closer orbiting planets represent higher-probability answers.` });
      // Habitable tau ring
      ctx.strokeStyle = 'rgba(236,72,153,0.65)'; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.arc(cx, cy, maxR * (1 - d.tau), 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const orbR = Math.max(36, maxR * (1 - tk.prob * 0.85));
        ctx.strokeStyle = 'rgba(96,165,250,0.18)'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(cx, cy, orbR, 0, Math.PI * 2); ctx.stroke();
        const ang = t * (0.28 + 0.08 * (6 - i)) + i * 1.1;
        const px = cx + Math.cos(ang) * orbR, py = cy + Math.sin(ang) * orbR;
        const pr = 6 + tk.prob * 14;
        ctx.fillStyle = tk.prob > d.tau ? '#60A5FA' : '#64748B';
        ctx.beginPath(); ctx.arc(px, py, pr, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 10.5px ui-monospace, monospace';
        ctx.fillText(`${tk.token.slice(0, 8)} ${Math.round(tk.prob * 100)}%`, px + pr + 5, py + 4);
        addHit(px - pr - 4, py - pr - 4, pr * 2 + 65, pr * 2 + 8, { kind: 'token', key: 'lm_head', label: `Planet "${tk.token}"`, plain: `Orbits at ${(tk.prob * 100).toFixed(1)}% probability.` });
      });
    },

    audio_mixer(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#090A0F'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 26, top = y0 + 20, gh = H - top - 52;
      const bands = 16;
      const bw = (W - pad * 2) / bands - 6;
      for (let b = 0; b < bands; b++) {
        const ll = d.logitLens[Math.floor((b / bands) * Math.max(1, d.logitLens.length))];
        const base = ll ? Number(ll.phi4 || 0.4) : (0.25 + 0.55 * (b / bands));
        const val = Math.max(0.08, Math.min(1, base + 0.06 * Math.sin(t * 4 + b * 0.7)));
        const segs = 14, activeSegs = Math.round(val * segs);
        const x = pad + b * (bw + 6);
        for (let s = 0; s < segs; s++) {
          const sy = top + gh - (s + 1) * (gh / segs);
          ctx.fillStyle = s < activeSegs ? (s > 11 ? '#F43F5E' : (s > 8 ? '#F59E0B' : '#34D399')) : 'rgba(255,255,255,0.06)';
          ctx.fillRect(x, sy, bw, Math.max(4, gh / segs - 3));
        }
        ctx.fillStyle = '#9FA6B2'; ctx.font = '10px ui-monospace, monospace'; ctx.fillText(`L${b}`, x + 2, top + gh + 16);
      }
      addHit(pad, top, W - pad * 2, gh, { kind: 'hit_region', key: 'layers', label: '16-Band Layer Equalizer', plain: 'Each vertical VU column shows sharpness energy climbing across Transformer layers.' });
    },

    ecg_monitor(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#030A07'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#34D399' });
      const pad = 20, top = y0 + 14, gw = W - pad * 2, gh = H - top - 24;
      // Medical grid
      ctx.strokeStyle = 'rgba(52,211,153,0.12)'; ctx.lineWidth = 1;
      for (let gx = pad; gx < W - pad; gx += 28) { ctx.beginPath(); ctx.moveTo(gx, top); ctx.lineTo(gx, top + gh); ctx.stroke(); }
      for (let gy = top; gy < top + gh; gy += 28) { ctx.beginPath(); ctx.moveTo(pad, gy); ctx.lineTo(W - pad, gy); ctx.stroke(); }
      // Live heartbeat trace
      const mid = top + gh * 0.52;
      ctx.strokeStyle = d.statusColor; ctx.lineWidth = 2.6;
      ctx.beginPath();
      for (let i = 0; i <= 180; i++) {
        const u = i / 180;
        const phase = (u * 3.5 - t * 0.65) % 1;
        const p = phase < 0 ? phase + 1 : phase;
        let amp = 0;
        if (p > 0.42 && p < 0.46) amp = -0.18;
        else if (p >= 0.46 && p < 0.51) amp = 0.85 * d.phi4 + 0.15;
        else if (p >= 0.51 && p < 0.55) amp = -0.35;
        else if (p > 0.64 && p < 0.75) amp = 0.22 * Math.sin(((p - 0.64) / 0.11) * Math.PI);
        const px = pad + u * gw;
        const py = mid - amp * (gh * 0.38);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
      ctx.fillStyle = d.statusColor; ctx.font = '800 18px ui-monospace, monospace';
      ctx.fillText(`PHI4 ${(d.phi4 * 100).toFixed(0)} BPM  |  A_TAU=${d.aTau}  |  ${d.halb.state}`, pad + 12, top + 28);
      addHit(pad, top, gw, gh, { kind: 'hit_region', key: 'halbwachs_collar', label: 'ECG Certainty Heartbeat', plain: 'Peak amplitude scales with quartic sharpness Phi_4; color reflects Halbwachs safety status.' });
    },

    sonar_depth(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#030B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#22D3EE' });
      const cx = W * 0.38, cy = y0 + (H - y0) * 0.52;
      const R = Math.min(W * 0.28, (H - y0) * 0.40);
      const ping = (t * 0.45) % 1;
      [0.33, 0.66, 1.0].forEach((f) => { ctx.strokeStyle = 'rgba(34,211,238,0.25)'; ctx.beginPath(); ctx.arc(cx, cy, R * f, 0, Math.PI * 2); ctx.stroke(); });
      ctx.strokeStyle = `rgba(34,211,238,${1 - ping})`; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(cx, cy, R * ping, 0, Math.PI * 2); ctx.stroke();
      d.tokens.slice(0, 5).forEach((tk, i) => {
        const ang = -1.2 + i * 0.6;
        const r = R * (1 - tk.prob * 0.8);
        const ex = cx + Math.cos(ang) * r, ey = cy + Math.sin(ang) * r;
        ctx.fillStyle = tk.prob > d.tau ? '#22D3EE' : '#475569';
        ctx.beginPath(); ctx.arc(ex, ey, 6, 0, Math.PI * 2); ctx.fill();
        ctx.fillText(tk.token.slice(0, 8), ex + 9, ey + 4);
      });
      // Right vertical depth gauge
      const dx = W * 0.76, dy = y0 + 26, dh = H - y0 - 54;
      rrect(ctx, dx, dy, 46, dh, 8); ctx.fillStyle = '#0D1C26'; ctx.fill(); ctx.strokeStyle = '#22D3EE'; ctx.stroke();
      const fillH = dh * d.phi4;
      rrect(ctx, dx + 4, dy + dh - fillH, 38, fillH, 6); ctx.fillStyle = '#22D3EE'; ctx.fill();
      ctx.fillStyle = '#F5F5F7'; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText(`DEPTH L${d.m.num_layers || 24}`, dx - 10, dy - 8);
      addHit(20, y0 + 10, W - 40, H - y0 - 20, { kind: 'hit_region', key: 'slider_tau', label: 'Sonar Multi-Modal Ping & Depth', plain: 'Glowing sonar pings highlight active competing choices above threshold tau.' });
    },

    doppler_radar(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#080B12'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 22, top = y0 + 12, gw = W - pad * 2, gh = H - top - 20;
      const cells = d.tokens.slice(0, 5);
      cells.forEach((tk, i) => {
        const cx = pad + ((i + 0.5) / cells.length) * gw;
        const cy = top + gh * (0.35 + 0.3 * Math.sin(i * 1.7 + t * 0.4));
        const rad = Math.max(36, Math.min(gw, gh) * 0.32 * (0.5 + tk.prob));
        const g = ctx.createRadialGradient(cx, cy, 4, cx, cy, rad);
        g.addColorStop(0, tk.prob > d.tau ? 'rgba(244,63,94,0.85)' : 'rgba(96,165,250,0.6)');
        g.addColorStop(0.45, tk.prob > d.tau ? 'rgba(245,158,11,0.55)' : 'rgba(52,211,153,0.35)');
        g.addColorStop(1, 'rgba(8,11,18,0)');
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, rad, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(`${tk.token.slice(0, 8)} (${Math.round(tk.prob * 100)}%)`, cx, cy + 4); ctx.textAlign = 'left';
        addHit(cx - 44, cy - 28, 88, 56, { kind: 'token', key: 'lm_head', label: `Doppler Cell: ${tk.token}`, plain: `Concentrated probability cell (${Math.round(tk.prob * 100)}%).` });
      });
    },

    pachinko_board(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#0B0D16'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 34, top = y0 + 22, bw = W - pad * 2, bh = H - top - 62;
      // Peg rows
      ctx.fillStyle = 'rgba(135,188,202,0.55)';
      for (let r = 0; r < 6; r++) {
        const cols = 7 + (r % 2);
        for (let c = 0; c < cols; c++) {
          const px = pad + ((c + 0.5) / cols) * bw;
          const py = top + (r / 6) * bh;
          ctx.beginPath(); ctx.arc(px, py, 3.2, 0, Math.PI * 2); ctx.fill();
        }
      }
      // Animated falling beads
      for (let k = 0; k < 14; k++) {
        const prog = (t * 0.45 + k * 0.17) % 1;
        const bx = pad + bw * (0.5 + 0.34 * Math.sin(prog * 9 + k * 2.1) * (1 - prog * 0.5));
        const by = top + prog * bh;
        ctx.fillStyle = k % 2 ? '#60A5FA' : '#EC4899';
        ctx.beginPath(); ctx.arc(bx, by, 5, 0, Math.PI * 2); ctx.fill();
      }
      // Bottom token bins
      const bins = d.tokens.slice(0, 5);
      const binW = bw / Math.max(1, bins.length);
      bins.forEach((tk, i) => {
        const x = pad + i * binW + 4;
        rrect(ctx, x, top + bh + 6, binW - 8, 42, 7);
        ctx.fillStyle = tk.prob > d.tau ? 'rgba(96,165,250,0.22)' : '#141824'; ctx.fill();
        ctx.strokeStyle = tk.prob > d.tau ? '#60A5FA' : '#334155'; ctx.stroke();
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(`${tk.token.slice(0, 8)} ${Math.round(tk.prob * 100)}%`, x + (binW - 8) / 2, top + bh + 31); ctx.textAlign = 'left';
        addHit(x, top + bh + 4, binW - 8, 46, { kind: 'token', key: 'lm_head', label: `Outcome Bin: ${tk.token}`, plain: `Captures ${Math.round(tk.prob * 100)}% of probability mass.` });
      });
    },

    factory_line(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#0A0D14'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 26, cy = y0 + (H - y0) * 0.54;
      // Belt
      ctx.fillStyle = '#1E293B'; ctx.fillRect(pad, cy + 28, W - pad * 2, 16);
      const beltOff = (t * 48) % 24;
      ctx.fillStyle = '#60A5FA';
      for (let x = pad + beltOff; x < W - pad - 12; x += 24) ctx.fillRect(x, cy + 32, 10, 8);
      const stations = [
        { name: 'TOKENIZE', col: '#A78BFA', val: `${d.m.vocab_size || 128000}`, key: 'embed_rope' },
        { name: 'ATTEND', col: '#60A5FA', val: `H=${d.m.num_heads || 16}`, key: 'attn_hemi' },
        { name: 'MLP MIX', col: '#EC4899', val: `L=${d.m.num_layers || 24}`, key: 'mlp_hemi' },
        { name: 'TAU CHECK', col: '#F5D078', val: `A=${d.aTau}`, key: 'slider_tau' },
        { name: 'SHIP / HOLD', col: d.statusColor, val: d.halb.state.slice(0, 6), key: 'halbwachs_collar' },
      ];
      const sw = (W - pad * 2) / stations.length;
      stations.forEach((st, i) => {
        const x = pad + i * sw + 8, w = sw - 16;
        rrect(ctx, x, cy - 68, w, 86, 10);
        ctx.fillStyle = '#131826'; ctx.fill(); ctx.strokeStyle = st.col; ctx.lineWidth = 1.8; ctx.stroke();
        ctx.textAlign = 'center';
        ctx.fillStyle = st.col; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText(st.name, x + w / 2, cy - 42);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 16px ui-monospace, monospace'; ctx.fillText(st.val, x + w / 2, cy - 12);
        ctx.textAlign = 'left';
        addHit(x, cy - 68, w, 86, { kind: 'hit_region', key: st.key, label: `Station: ${st.name}`, plain: `Workshop stage ${i + 1}: ${st.name} (${st.val}).` });
      });
    },

    // ---- FAMILY 6: FRONTIER MATH & PROOFS (v051..v060) ----
    math_kloster(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 58, padR = 26, padB = 44, top = y0 + 22;
      const pw = W - padL - padR, ph = H - top - padB;
      ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.strokeRect(padL, top, pw, ph);
      const curve = d.kloster.length ? d.kloster : Array.from({ length: 18 }, (_, i) => ({ tau: (i + 1) * 0.05, a_tau: Math.max(0, Math.round(5 * Math.exp(-i * 0.2))), a_tilde: 5 * Math.exp(-i * 0.2) }));
      const maxY = Math.max(4, ...curve.map((r) => Math.max(r.a_tau || 0, r.a_tilde || 0)));
      // Shaded Lebesgue K_phi area
      ctx.fillStyle = 'rgba(236,72,153,0.14)';
      ctx.beginPath(); ctx.moveTo(padL, top + ph);
      curve.forEach((r) => ctx.lineTo(padL + r.tau * pw, top + ph - (r.a_tilde / maxY) * ph));
      ctx.lineTo(padL + (curve[curve.length - 1]?.tau || 0.9) * pw, top + ph); ctx.closePath(); ctx.fill();
      // Exact step curve A_tau
      ctx.strokeStyle = '#60A5FA'; ctx.lineWidth = 2.4; ctx.beginPath();
      curve.forEach((r, i) => {
        const px = padL + r.tau * pw, py = top + ph - (r.a_tau / maxY) * ph;
        if (i === 0) ctx.moveTo(px, py); else { ctx.lineTo(px, top + ph - (curve[i - 1].a_tau / maxY) * ph); ctx.lineTo(px, py); }
      });
      ctx.stroke();
      // Smooth surrogate A_tilde
      ctx.strokeStyle = '#EC4899'; ctx.lineWidth = 2; ctx.beginPath();
      curve.forEach((r, i) => {
        const px = padL + r.tau * pw, py = top + ph - (r.a_tilde / maxY) * ph;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      // Active tau vertical cursor
      const tx = padL + d.tau * pw;
      ctx.strokeStyle = '#F5D078'; ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(tx, top); ctx.lineTo(tx, top + ph); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#F5D078'; ctx.font = '700 11.5px ui-monospace, monospace';
      ctx.fillText(`tau=${d.tau.toFixed(2)} -> A_tau=${d.aTau}`, Math.min(W - 180, tx + 6), top + 18);
      ctx.fillStyle = '#9FA6B2'; ctx.fillText('A_tau(p) = |{x : p(x) > tau}|  |  Blue: Exact Step  |  Pink: Smooth A_tilde', padL, top + ph + 28);
      addHit(padL, top, pw, ph, { kind: 'hit_region', key: 'slider_tau', label: 'Kloster Filtration Curve', plain: 'Plots exact superlevel count A_tau(p) and smooth surrogate A_tilde across threshold tau.' });
    },

    math_simplex(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, topY = y0 + 28, botY = H - 40;
      const side = Math.min((botY - topY) / 0.866, W - 120);
      const A = [cx, topY], B = [cx - side / 2, topY + side * 0.866], C = [cx + side / 2, topY + side * 0.866];
      ctx.strokeStyle = '#60A5FA'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.lineTo(C[0], C[1]); ctx.closePath(); ctx.stroke();
      const p1 = d.tokens[0]?.prob || 0.58, p2 = d.tokens[1]?.prob || 0.24, p3 = Math.max(0.01, 1 - p1 - p2);
      const px = p1 * A[0] + p2 * B[0] + p3 * C[0], py = p1 * A[1] + p2 * B[1] + p3 * C[1];
      ctx.fillStyle = '#EC4899'; ctx.beginPath(); ctx.arc(px, py, 9, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = '#F5F5F7'; ctx.font = '700 12px ui-monospace, monospace'; ctx.textAlign = 'center';
      ctx.fillText(`Top-1: ${d.tokens[0]?.token || 'A'} (${Math.round(p1 * 100)}%)`, A[0], A[1] - 8);
      ctx.fillText(`Top-2: ${d.tokens[1]?.token || 'B'} (${Math.round(p2 * 100)}%)`, B[0], B[1] + 20);
      ctx.fillText(`Tail (${Math.round(p3 * 100)}%)`, C[0], C[1] + 20);
      ctx.textAlign = 'left';
      addHit(px - 24, py - 24, 48, 48, { kind: 'hit_region', key: 'lm_head', label: 'Barycentric Simplex Point', plain: `Live probability vector (${Math.round(p1 * 100)}%, ${Math.round(p2 * 100)}%, ${Math.round(p3 * 100)}%) inside the 3-simplex.` });
    },

    math_moment_rose(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(W * 0.32, (H - y0) * 0.38);
      const p1 = d.tokens[0]?.prob || 0.58;
      const axes = [
        { lbl: 'Phi_4 (M4^1/4)', val: d.phi4 },
        { lbl: 'Top-1 p_max', val: p1 },
        { lbl: 'Margin', val: d.margin },
        { lbl: '1 - H/3', val: Math.max(0.05, 1 - d.entropy / 3) },
        { lbl: '1 / max(1,A_tau)', val: 1 / Math.max(1, d.aTau) },
        { lbl: 'Accuracy', val: d.acc !== null ? d.acc / 100 : 0.72 },
      ];
      [0.33, 0.66, 1.0].forEach((f) => { ctx.strokeStyle = 'rgba(255,255,255,0.14)'; ctx.beginPath(); ctx.arc(cx, cy, R * f, 0, Math.PI * 2); ctx.stroke(); });
      ctx.fillStyle = 'rgba(167,139,250,0.28)'; ctx.strokeStyle = '#A78BFA'; ctx.lineWidth = 2.4;
      ctx.beginPath();
      axes.forEach((ax, i) => {
        const ang = (i / axes.length) * Math.PI * 2 - Math.PI / 2;
        const px = cx + Math.cos(ang) * R * ax.val, py = cy + Math.sin(ang) * R * ax.val;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.closePath(); ctx.fill(); ctx.stroke();
      axes.forEach((ax, i) => {
        const ang = (i / axes.length) * Math.PI * 2 - Math.PI / 2;
        const lx = cx + Math.cos(ang) * (R + 24), ly = cy + Math.sin(ang) * (R + 18);
        ctx.fillStyle = '#CBD5E1'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(`${ax.lbl} ${(ax.val * 100).toFixed(0)}%`, lx, ly); ctx.textAlign = 'left';
      });
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'Sharpness Moment Polar Rose', plain: 'Compares quartic sharpness Phi_4, top-1 probability, margin, and normalized negative entropy.' });
    },

    math_halbwachs(ctx, W, H, v, d) {
      // Authentic Halbwachs (1993) monochrome/accent book diagram!
      ctx.fillStyle = '#FFFFFF'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#111111', sub: '#374151', accent: '#111111' });
      const cy = y0 + (H - y0) * 0.54;
      const nodes = [
        { id: 'C0_READY', x: W * 0.22, active: d.halb.state === 'C0_READY' },
        { id: 'C1_ESCALATED', x: W * 0.50, active: d.halb.state === 'C1_ESCALATED' },
        { id: 'C2_CONTAINED', x: W * 0.78, active: d.halb.state === 'C2_CONTAINED' },
      ];
      // Dashed wrapper P'
      ctx.strokeStyle = '#111111'; ctx.lineWidth = 1.1; ctx.setLineDash([6, 4]);
      ctx.strokeRect(24, y0 + 14, W - 48, H - y0 - 34); ctx.setLineDash([]);
      ctx.fillStyle = '#111111'; ctx.font = '700 11px ui-monospace, monospace';
      ctx.fillText("P' = [ P -> B ]  |  pre(state) bounded synchronous observer (Halbwachs 1993)", 34, y0 + 32);

      // Transitions
      ctx.strokeStyle = '#111111'; ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(nodes[0].x + 54, cy); ctx.lineTo(nodes[1].x - 54, cy);
      ctx.moveTo(nodes[1].x + 54, cy); ctx.lineTo(nodes[2].x - 54, cy);
      ctx.stroke();
      ctx.font = '11px ui-monospace, monospace'; ctx.textAlign = 'center';
      ctx.fillText('A_tau>=2? / GATHER!', (nodes[0].x + nodes[1].x) / 2, cy - 12);
      ctx.fillText('TAINT? / CONTAIN!', (nodes[1].x + nodes[2].x) / 2, cy - 12);

      nodes.forEach((n) => {
        ctx.beginPath(); ctx.arc(n.x, cy, 52, 0, Math.PI * 2);
        ctx.fillStyle = n.active ? '#111111' : '#FFFFFF'; ctx.fill();
        ctx.strokeStyle = '#111111'; ctx.lineWidth = n.active ? 2.5 : 1.3; ctx.stroke();
        ctx.fillStyle = n.active ? '#FFFFFF' : '#111111';
        ctx.font = '700 11px ui-monospace, monospace';
        ctx.fillText(n.id, n.x, cy + 4);
        addHit(n.x - 54, cy - 54, 108, 108, { kind: 'hit_region', key: 'halbwachs_collar', label: `State: ${n.id}`, plain: `Halbwachs safety automaton state ${n.id} (${n.active ? 'CURRENTLY ACTIVE' : 'standby'}).` });
      });
      ctx.textAlign = 'left';
    },

    math_logit_lens(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 56, padR = 26, padB = 42, top = y0 + 20;
      const pw = W - padL - padR, ph = H - top - padB;
      ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.strokeRect(padL, top, pw, ph);
      const rows = d.logitLens.length ? d.logitLens : Array.from({ length: 24 }, (_, i) => ({ layer: i, phi4: 0.15 + 0.65 * Math.pow(i / 23, 1.4), a_tau: Math.max(1, Math.round(5 - 4 * (i / 23))) }));
      ctx.strokeStyle = '#38BDF8'; ctx.lineWidth = 2.6; ctx.beginPath();
      rows.forEach((r, i) => {
        const px = padL + (i / Math.max(1, rows.length - 1)) * pw;
        const py = top + ph - Math.min(1, Number(r.phi4 || 0)) * ph;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.fillStyle = '#38BDF8'; ctx.font = '700 11.5px ui-monospace, monospace';
      ctx.fillText(`Logit-Lens Phi_4 Convergence (L0 .. L${rows.length - 1})`, padL + 8, top + 18);
      addHit(padL, top, pw, ph, { kind: 'hit_region', key: 'layers', label: 'Logit-Lens Layer Convergence', plain: 'Shows how sharpness Phi_4 increases from early layers to the final unembedding head.' });
    },

    math_mcnemar(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 34, gap = 12, cw = (W - pad * 2 - gap) / 2, ch = (H - y0 - pad - gap - 10) / 2;
      const cells = [
        { t: 'BOTH VERIFIED', val: d.counts.correct, col: '#34D399', sub: 'Cross-family agreement' },
        { t: 'DISCORDANT (A!=B)', val: d.counts.discordant, col: '#EC4899', sub: 'McNemar discordant pairs' },
        { t: 'PREEMPTED / ESCALATED', val: d.counts.preemptions, col: '#F59E0B', sub: 'Halbwachs mid-thought saves' },
        { t: 'FAILED / OVERCONFIDENT', val: d.counts.failed, col: '#F43F5E', sub: 'Calibration error audits' },
      ];
      cells.forEach((c, i) => {
        const x = pad + (i % 2) * (cw + gap), y = y0 + 10 + Math.floor(i / 2) * (ch + gap);
        rrect(ctx, x, y, cw, ch, 10); ctx.fillStyle = '#131722'; ctx.fill();
        ctx.strokeStyle = c.col; ctx.lineWidth = 1.8; ctx.stroke();
        ctx.fillStyle = c.col; ctx.font = '700 11.5px ui-monospace, monospace'; ctx.fillText(c.t, x + 14, y + 24);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 34px ui-monospace, monospace'; ctx.fillText(String(c.val), x + 14, y + ch * 0.64);
        ctx.fillStyle = '#9FA6B2'; ctx.font = '12px system-ui, sans-serif'; ctx.fillText(c.sub, x + 14, y + ch - 14);
        addHit(x, y, cw, ch, { kind: 'hit_region', key: 'slice_sagittal', label: c.t, plain: `${c.t}: ${c.val} (${c.sub}).` });
      });
    },

    math_phase_plane(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 56, padR = 26, padB = 42, top = y0 + 18, pw = W - padL - padR, ph = H - top - padB;
      ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.strokeRect(padL, top, pw, ph);
      ctx.fillStyle = 'rgba(52,211,153,0.08)'; ctx.fillRect(padL, top, pw * 0.45, ph * 0.48);
      ctx.fillStyle = 'rgba(245,158,11,0.08)'; ctx.fillRect(padL + pw * 0.45, top + ph * 0.48, pw * 0.55, ph * 0.52);
      ctx.fillStyle = '#34D399'; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText('SHARP LOW-ENTROPY REGIME', padL + 10, top + 18);
      ctx.fillStyle = '#F59E0B'; ctx.fillText('DIFFUSE UNCERTAINTY REGIME', padL + pw * 0.48, top + ph - 12);
      const ex = padL + Math.min(1, d.entropy / 3.5) * pw;
      const py = top + ph - Math.min(1, d.phi4) * ph;
      ctx.fillStyle = '#EC4899'; ctx.beginPath(); ctx.arc(ex, py, 9, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = '#F5F5F7'; ctx.fillText(`Active (H=${d.entropy.toFixed(2)}b, Phi_4=${d.phi4.toFixed(2)})`, Math.min(W - 220, ex + 12), py + 4);
      addHit(padL, top, pw, ph, { kind: 'hit_region', key: 'lm_head', label: 'Entropy-Sharpness Phase Plane', plain: 'Maps live Shannon entropy H(p) on X against quartic sharpness Phi_4(p) on Y.' });
    },

    math_f14_cliff(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const bars = [['F32 Reference', 1.0, '#34D399'], ['Mixed F16 (Patched)', 0.999, '#60A5FA'], ['Q8_0', 0.998, '#38BDF8'], ['Q6_K', 0.985, '#22D3EE'], ['Q4_K_M', 0.78, '#F59E0B'], ['Q4_0 (F14 Cliff)', 0.091, '#F43F5E']];
      const padL = 170, padR = 64, bw = Math.max(100, W - padL - padR), rh = Math.min(48, (H - y0 - 36) / bars.length);
      bars.forEach(([lbl, val, col], i) => {
        const y = y0 + 18 + i * rh;
        ctx.fillStyle = '#E5E7EB'; ctx.font = '700 12px ui-monospace, monospace'; ctx.fillText(lbl, 20, y + 19);
        rrect(ctx, padL, y + 4, bw, 22, 6); ctx.fillStyle = 'rgba(255,255,255,0.06)'; ctx.fill();
        rrect(ctx, padL, y + 4, Math.max(8, bw * val), 22, 6); ctx.fillStyle = col; ctx.fill();
        ctx.fillStyle = '#F5F5F7'; ctx.fillText(val.toFixed(3), padL + bw + 10, y + 19);
        addHit(18, y, W - 36, rh - 4, { kind: 'hit_region', key: 'mlp_hemi', label: `Quantization: ${lbl}`, plain: `Rank-8 LoRA delta cosine retention = ${val.toFixed(3)}. Counterexample F14 shows Q4_0 collapses small updates.` });
      });
    },

    math_epistemic_tiers(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const tiers = [
        { t: 'TIER 1: HOSTED CLOUD (gamma_ID = 0)', col: '#F59E0B', desc: 'Passive operational telemetry only. Zero hidden weights, zero raw logprobs.', active: d.gammaId === 0 && !d.m.logprobs_available },
        { t: 'TIER 2A: LOCAL OLLAMA / GGUF PEERS (gamma_ID = 0)', col: '#60A5FA', desc: 'Real top-k output logprobs & GGUF header metadata. Internal weights not exposed via API.', active: d.gammaId === 0 && !!d.m.logprobs_available },
        { t: 'TIER 2B: LOCAL PYTORCH :8080 WHITE-BOX (gamma_ID = 1)', col: '#34D399', desc: 'True hidden states, lm_head weights, and 24x24 weight/attention tiles.', active: d.gammaId === 1 },
      ];
      const pad = 22, rh = (H - y0 - 44) / 3;
      tiers.forEach((tr, i) => {
        const y = y0 + 12 + i * (rh + 6);
        rrect(ctx, pad, y, W - pad * 2, rh - 4, 12);
        ctx.fillStyle = tr.active ? 'rgba(59,130,246,0.14)' : '#121622'; ctx.fill();
        ctx.strokeStyle = tr.col; ctx.lineWidth = tr.active ? 2.6 : 1.2; ctx.stroke();
        ctx.fillStyle = tr.col; ctx.font = '800 13px ui-monospace, monospace';
        ctx.fillText(tr.t + (tr.active ? '  [ACTIVE MODEL HERE]' : ''), pad + 16, y + 26);
        ctx.fillStyle = '#CBD5E1'; ctx.font = '13px system-ui, sans-serif';
        ctx.fillText(tr.desc, pad + 16, y + 50);
        addHit(pad, y, W - pad * 2, rh - 4, { kind: 'hit_region', key: 'model_beacon', label: tr.t, plain: tr.desc });
      });
    },

    math_sha384_chain(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const blocks = (d.sweeps.length ? d.sweeps.slice(-4) : [{ seq: 1, phase: 'STANDBY', model: d.modelName, a_tau: d.aTau, phi4: d.phi4 }]);
      const pad = 24, gap = 22, bw = (W - pad * 2 - gap * (blocks.length - 1)) / blocks.length;
      const bh = Math.min(180, H - y0 - 66), by = y0 + (H - y0 - bh) / 2;
      blocks.forEach((b, i) => {
        const x = pad + i * (bw + gap);
        if (i > 0) {
          ctx.strokeStyle = '#22D3EE'; ctx.lineWidth = 2.5;
          ctx.beginPath(); ctx.moveTo(x - gap, by + bh / 2); ctx.lineTo(x, by + bh / 2); ctx.stroke();
        }
        rrect(ctx, x, by, bw, bh, 10); ctx.fillStyle = '#121824'; ctx.fill();
        ctx.strokeStyle = '#22D3EE'; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.fillStyle = '#22D3EE'; ctx.font = '700 12px ui-monospace, monospace'; ctx.fillText(`BLOCK #${b.seq}`, x + 12, by + 26);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 12px system-ui, sans-serif'; ctx.fillText(String(b.model || '').slice(0, 16), x + 12, by + 52);
        ctx.fillStyle = '#9FA6B2'; ctx.font = '11px ui-monospace, monospace';
        ctx.fillText(`A_tau=${b.a_tau} Phi4=${b.phi4}`, x + 12, by + 78);
        ctx.fillText(`SHA384: ${d.shaShort.slice(0, 12)}`, x + 12, by + bh - 16);
        addHit(x, by, bw, bh, { kind: 'hit_region', key: 'raw_drawer', label: `SHA-384 Block #${b.seq}`, plain: `Hash-chained immutable ledger block sealing ${b.model} telemetry.` });
      });
    },

    // ---- FAMILY 7: RETRO GEM & TERMINAL (v061..v070) ----
    retro_gem_teal(ctx, W, H, v, d) {
      // 1985 Digital Research GEM Teal Desktop
      ctx.fillStyle = '#008080'; ctx.fillRect(0, 0, W, H);
      // Top GEM menu bar
      ctx.fillStyle = '#FFFFFF'; ctx.fillRect(0, 0, W, 24);
      ctx.fillStyle = '#000000'; ctx.fillRect(0, 24, W, 2);
      ctx.font = '700 13px ui-monospace, monospace';
      ctx.fillText('  Desk   File   View   Tomography   Options   GEM/3 1985', 8, 17);
      // Classic GEM Window with drop shadow
      const wx = 34, wy = 42, ww = W - 68, wh = H - 68;
      ctx.fillStyle = 'rgba(0,0,0,0.45)'; ctx.fillRect(wx + 6, wy + 6, ww, wh);
      ctx.fillStyle = '#FFFFFF'; ctx.fillRect(wx, wy, ww, wh);
      ctx.strokeStyle = '#000000'; ctx.lineWidth = 2; ctx.strokeRect(wx, wy, ww, wh);
      ctx.fillStyle = '#000000'; ctx.fillRect(wx, wy, ww, 26);
      ctx.fillStyle = '#FFFFFF'; ctx.font = '700 12px ui-monospace, monospace';
      ctx.fillText(` [X]  LIVE TELEMETRY.APP - ${d.modelName} (VIEW #61)  `, wx + 8, wy + 17);
      ctx.fillStyle = '#000000'; ctx.font = '700 13px ui-monospace, monospace';
      ctx.fillText(`STATUS: ${d.statusWord}   |   A_TAU = ${d.aTau}   |   PHI_4 = ${d.phi4.toFixed(3)}   |   GATE: ${d.halb.state}`, wx + 18, wy + 56);
      d.tokens.slice(0, 5).forEach((tk, i) => {
        const ry = wy + 80 + i * 34;
        ctx.fillStyle = '#000000'; ctx.fillText(tk.token.slice(0, 12).padEnd(13), wx + 18, ry + 14);
        ctx.strokeStyle = '#000000'; ctx.strokeRect(wx + 150, ry, ww - 230, 18);
        ctx.fillStyle = tk.prob > d.tau ? '#008080' : '#808080';
        ctx.fillRect(wx + 152, ry + 2, Math.max(4, (ww - 234) * tk.prob), 14);
        ctx.fillStyle = '#000000'; ctx.fillText(`${Math.round(tk.prob * 100)}%`, wx + ww - 68, ry + 14);
      });
      addHit(wx, wy, ww, wh, { kind: 'hit_region', key: 'variant_picker', label: '1985 Digital Research GEM Window', plain: 'Homage to Gary & Dorothy McEwen Kildall running live GEM telemetry.' });
    },

    retro_sm124(ctx, W, H, v, d) {
      ctx.fillStyle = '#F7F7F5'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#000000', sub: '#000000', accent: '#000000' });
      const pad = 24;
      ctx.strokeStyle = '#000000'; ctx.lineWidth = 2; ctx.strokeRect(pad, y0 + 6, W - pad * 2, H - y0 - 26);
      ctx.fillStyle = '#000000'; ctx.font = '700 13px ui-monospace, monospace';
      ctx.fillText(`ATARI ST SM124 640x400 MONO  |  ${d.modelName}  |  ${d.halb.state}`, pad + 14, y0 + 30);
      ctx.beginPath(); ctx.moveTo(pad, y0 + 40); ctx.lineTo(W - pad, y0 + 40); ctx.stroke();
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const y = y0 + 58 + i * 32;
        ctx.fillStyle = '#000000'; ctx.fillText(tk.token.slice(0, 12), pad + 16, y + 14);
        ctx.strokeRect(pad + 144, y, W - pad * 2 - 220, 18);
        const fw = (W - pad * 2 - 224) * tk.prob;
        if (tk.prob > d.tau) {
          ctx.fillRect(pad + 146, y + 2, Math.max(2, fw), 14);
        } else {
          for (let dx = 0; dx < fw; dx += 4) ctx.fillRect(pad + 146 + dx, y + 2, 2, 14);
        }
        ctx.fillText(`${Math.round(tk.prob * 100)}%`, W - pad - 60, y + 14);
      });
      addHit(pad, y0 + 6, W - pad * 2, H - y0 - 26, { kind: 'hit_region', key: 'variant_picker', label: 'Atari ST SM124 Monochrome', plain: 'Pure 1-bit high-resolution black-on-white telemetry display.' });
    },

    retro_amber_crt(ctx, W, H, v, d) {
      ctx.fillStyle = '#0F0800'; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = 'rgba(255,176,0,0.04)';
      for (let y = 0; y < H; y += 3) ctx.fillRect(0, y, W, 1);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#FFB000', sub: '#CC8400', accent: '#FFB000' });
      ctx.fillStyle = '#FFB000'; ctx.font = '700 13px ui-monospace, monospace';
      const lines = [
        `> MODEL  : ${d.modelName} (gamma_ID=${d.gammaId})`,
        `> STATUS : ${d.statusWord} [${d.halb.state}]`,
        `> METRICS: A_tau=${d.aTau} (tau=${d.tau.toFixed(2)})  Phi_4=${d.phi4.toFixed(3)}  H=${d.entropy.toFixed(2)}b`,
        `> LEDGER : ${d.counts.all} events  |  ${d.counts.preemptions} preemptions  |  ${d.counts.discordant} discordant`,
        '',
        ...d.tokens.slice(0, 5).map((tk) => {
          const n = Math.round(tk.prob * 26);
          return `  ${tk.token.slice(0, 10).padEnd(11)} [${'#'.repeat(n).padEnd(26, '.')}] ${String(Math.round(tk.prob * 100)).padStart(3)}% ${tk.prob > d.tau ? '*' : ''}`;
        }),
      ];
      lines.forEach((ln, i) => ctx.fillText(ln, 24, y0 + 22 + i * 22));
      addHit(20, y0, W - 40, H - y0 - 16, { kind: 'hit_region', key: 'variant_picker', label: 'Amber VT220 CRT Console', plain: 'Low-glare amber phosphor ASCII telemetry terminal.' });
    },

    retro_green_scope(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#031209'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#4ADE80', sub: '#22C55E', accent: '#4ADE80' });
      const pad = 26, top = y0 + 12, gw = W - pad * 2, gh = H - top - 24;
      ctx.strokeStyle = 'rgba(74,222,128,0.22)'; ctx.lineWidth = 1;
      for (let i = 0; i <= 10; i++) { const x = pad + (i / 10) * gw; ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, top + gh); ctx.stroke(); }
      for (let i = 0; i <= 6; i++) { const y = top + (i / 6) * gh; ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(pad + gw, y); ctx.stroke(); }
      ctx.save(); ctx.shadowColor = '#4ADE80'; ctx.shadowBlur = 10; ctx.strokeStyle = '#4ADE80'; ctx.lineWidth = 2.4;
      ctx.beginPath();
      for (let i = 0; i <= 160; i++) {
        const u = i / 160;
        const val = Math.sin(u * Math.PI * (2 + d.aTau * 2) - t * 2.5) * d.phi4 * 0.42 + Math.cos(u * Math.PI * 5 + t) * 0.12;
        const px = pad + u * gw, py = top + gh / 2 - val * gh;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke(); ctx.restore();
      addHit(pad, top, gw, gh, { kind: 'hit_region', key: 'lm_head', label: 'Green Phosphor Oscilloscope', plain: 'Harmonic frequency encodes A_tau count; wave amplitude encodes sharpness Phi_4.' });
    },

    retro_blueprint(ctx, W, H, v, d) {
      ctx.fillStyle = '#0B3D78'; ctx.fillRect(0, 0, W, H);
      ctx.strokeStyle = 'rgba(255,255,255,0.14)'; ctx.lineWidth = 1;
      for (let x = 0; x < W; x += 24) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke(); }
      for (let y = 0; y < H; y += 24) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#FFFFFF', sub: '#BAE6FD', accent: '#FFFFFF' });
      const pad = 24;
      ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 1.8; ctx.strokeRect(pad, y0 + 8, W - pad * 2, H - y0 - 28);
      // Blueprint schematic boxes
      const cy = y0 + (H - y0) * 0.5;
      const bw = Math.min(165, (W - 140) / 3);
      [['EMBED + RoPE', `d=${d.m.hidden_dim || 2048}`, pad + 26], ['ATTN + SWIGLU', `L${d.m.num_layers || 24} H${d.m.num_heads || 16}`, W / 2 - bw / 2], ['LM_HEAD + GATE', `A=${d.aTau} Phi4=${d.phi4.toFixed(2)}`, W - pad - bw - 26]].forEach(([t1, t2, bx]) => {
        ctx.strokeRect(bx, cy - 42, bw, 84);
        ctx.fillStyle = '#FFFFFF'; ctx.font = '700 12px ui-monospace, monospace';
        ctx.fillText(t1, bx + 12, cy - 10); ctx.fillText(t2, bx + 12, cy + 16);
      });
      addHit(pad, y0 + 8, W - pad * 2, H - y0 - 28, { kind: 'hit_region', key: 'residual_spine', label: 'Cyanotype Model Blueprint', plain: 'Technical drafting schematic of the active model architecture.' });
    },

    retro_3270(ctx, W, H, v, d) {
      ctx.fillStyle = '#000000'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#22D3EE', sub: '#4ADE80', accent: '#FACC15' });
      const rows = [
        ['SYSTEM ID', 'GEM-TOMOGRAPHY-3270', '#22D3EE'],
        ['ACTIVE MODEL', d.modelName, '#4ADE80'],
        ['SAFETY GATE', d.halb.state, d.statusColor],
        ['A_TAU / TAU', `${d.aTau}  (THRESHOLD ${d.tau.toFixed(2)})`, '#FACC15'],
        ['SHARPNESS', `PHI_4 = ${d.phi4.toFixed(4)}   ENTROPY = ${d.entropy.toFixed(3)} BITS`, '#4ADE80'],
        ['LEDGER', `EVENTS=${d.counts.all}  PREEMPT=${d.counts.preemptions}  DISCORDANT=${d.counts.discordant}`, '#22D3EE'],
        ['SHA-384 SEAL', d.shaShort + '...', '#FACC15'],
      ];
      rows.forEach(([k, val, c], i) => {
        const y = y0 + 24 + i * 28;
        ctx.fillStyle = '#22D3EE'; ctx.font = '700 13px ui-monospace, monospace'; ctx.fillText(k.padEnd(15) + ':', 26, y);
        ctx.fillStyle = c; ctx.fillText(val, 175, y);
      });
      addHit(20, y0, W - 40, H - y0 - 16, { kind: 'hit_region', key: 'variant_picker', label: 'IBM 3270 Operator Console', plain: 'Structured mainframe status screen.' });
    },

    retro_pt1990(ctx, W, H, v, d) {
      ctx.fillStyle = '#1E293B'; ctx.fillRect(0, 0, W, H);
      const sx = 28, sy = 18, sw = W - 56, sh = H - 36;
      ctx.fillStyle = '#F8FAFC'; ctx.fillRect(sx, sy, sw, sh);
      ctx.strokeStyle = '#1E3A8A'; ctx.lineWidth = 4; ctx.strokeRect(sx + 6, sy + 6, sw - 12, sh - 12);
      ctx.fillStyle = '#1E3A8A'; ctx.fillRect(sx + 6, sy + 6, sw - 12, 46);
      ctx.fillStyle = '#FFFFFF'; ctx.font = '700 18px Georgia, serif';
      ctx.fillText(`GEM Presentation Team 2.0  |  ${d.modelName}`, sx + 22, sy + 35);
      ctx.fillStyle = '#0F172A'; ctx.font = '700 14px Georgia, serif';
      const bullets = [
        `* Operational Status: ${d.statusWord} (${d.halb.state})`,
        `* Active Superlevel Options: A_tau = ${d.aTau} at threshold tau = ${d.tau.toFixed(2)}`,
        `* Quartic Sharpness: Phi_4 = ${d.phi4.toFixed(3)} | Margin = ${(d.margin * 100).toFixed(1)}%`,
        `* Verified Session Ledger: ${d.counts.all} events (${d.counts.discordant} discordant pairs)`,
      ];
      bullets.forEach((b, i) => ctx.fillText(b, sx + 26, sy + 88 + i * 32));
      addHit(sx, sy, sw, sh, { kind: 'hit_region', key: 'variant_picker', label: '1990 Presentation Team Slide', plain: 'Structured executive slide plate formatted from live telemetry.' });
    },

    retro_pixel_hud(ctx, W, H, v, d) {
      ctx.fillStyle = '#120824'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#F472B6', sub: '#38BDF8', accent: '#FACC15' });
      const pad = 28;
      // Pixel HP hearts / shield blocks
      const hp = d.halb.state === 'C0_READY' ? 5 : (d.halb.state === 'C1_ESCALATED' ? 3 : 1);
      ctx.fillStyle = '#FACC15'; ctx.font = '800 14px ui-monospace, monospace';
      ctx.fillText('SAFETY SHIELD:', pad, y0 + 34);
      for (let i = 0; i < 5; i++) {
        ctx.fillStyle = i < hp ? '#EC4899' : '#312E81';
        ctx.fillRect(pad + 142 + i * 34, y0 + 18, 24, 22);
        ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2; ctx.strokeRect(pad + 142 + i * 34, y0 + 18, 24, 22);
      }
      // Chunky power bar
      ctx.fillStyle = '#38BDF8'; ctx.fillText('FOCUS POWER :', pad, y0 + 82);
      const segs = 12, lit = Math.round(d.phi4 * segs);
      for (let s = 0; s < segs; s++) {
        ctx.fillStyle = s < lit ? '#34D399' : '#1E1B4B';
        ctx.fillRect(pad + 142 + s * 24, y0 + 66, 18, 22);
      }
      ctx.fillStyle = '#F5F5F7'; ctx.font = '700 14px ui-monospace, monospace';
      ctx.fillText(`SCORE: ${d.counts.correct}/${d.counts.scored}   OPTIONS: ${d.aTau}   TOP: ${d.tokens[0]?.token || 'GO'}`, pad, y0 + 132);
      addHit(pad, y0 + 10, W - pad * 2, H - y0 - 24, { kind: 'hit_region', key: 'halbwachs_collar', label: '8-Bit Pixel Telemetry HUD', plain: 'Retro game HUD translating safety shield and certainty focus into chunky blocks.' });
    },

    retro_nixie(ctx, W, H, v, d) {
      ctx.fillStyle = '#0A0705'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#FB923C', sub: '#9A6342', accent: '#FB923C' });
      const tubes = [
        { lbl: 'A_TAU', val: String(d.aTau).padStart(2, '0') },
        { lbl: 'PHI_4 %', val: String(Math.round(d.phi4 * 100)).padStart(2, '0') },
        { lbl: 'TRACES', val: String(d.counts.all).padStart(3, '0') },
        { lbl: 'ALERTS', val: String(d.counts.preemptions + d.counts.security).padStart(2, '0') },
      ];
      const pad = 26, gap = 16, tw = (W - pad * 2 - gap * 3) / 4, th = Math.min(190, H - y0 - 60), ty = y0 + (H - y0 - th) / 2;
      tubes.forEach((tb, i) => {
        const x = pad + i * (tw + gap);
        rrect(ctx, x, ty, tw, th, 28);
        ctx.fillStyle = '#18100A'; ctx.fill();
        ctx.strokeStyle = 'rgba(251,146,60,0.45)'; ctx.lineWidth = 2; ctx.stroke();
        ctx.save(); ctx.shadowColor = '#F97316'; ctx.shadowBlur = 22;
        ctx.fillStyle = '#FDBA74'; ctx.font = '800 44px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(tb.val, x + tw / 2, ty + th * 0.56); ctx.restore();
        ctx.fillStyle = '#9A6342'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(tb.lbl, x + tw / 2, ty + th - 16); ctx.textAlign = 'left';
        addHit(x, ty, tw, th, { kind: 'hit_region', key: 'lm_head', label: `Nixie Tube: ${tb.lbl} = ${tb.val}`, plain: `Luminous vacuum-tube readout for ${tb.lbl}.` });
      });
    },

    retro_punchcard(ctx, W, H, v, d) {
      ctx.fillStyle = '#1C1917'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#E9E3D3', sub: '#A8A29E', accent: '#E9E3D3' });
      const px = 28, py = y0 + 16, pw = W - 56, ph = H - y0 - 40;
      ctx.fillStyle = '#E9DEC4'; ctx.fillRect(px, py, pw, ph);
      ctx.fillStyle = '#44403C'; ctx.font = '700 11px ui-monospace, monospace';
      ctx.fillText(`IBM 5081 PUNCH CARD  |  ${d.modelName}  |  A_TAU=${d.aTau}  PHI_4=${d.phi4.toFixed(3)}  ${d.halb.state}`, px + 14, py + 22);
      const cols = 32, rows = 10;
      const cw = (pw - 28) / cols, ch = (ph - 44) / rows;
      for (let c = 0; c < cols; c++) {
        const tk = d.tokens[c % d.tokens.length];
        const punchRow = Math.min(rows - 1, Math.floor((1 - (tk?.prob || 0.2)) * rows));
        ctx.fillStyle = '#1C1917';
        ctx.fillRect(px + 14 + c * cw + 2, py + 34 + punchRow * ch + 2, Math.max(4, cw - 5), Math.max(6, ch - 5));
      }
      addHit(px, py, pw, ph, { kind: 'hit_region', key: 'variant_picker', label: '80-Column Punch Card', plain: 'Punched column slots encode live token probabilities across the simplex.' });
    },

    // ---- FAMILY 8: PRINT, LIGHT & ACCESSIBLE (v071..v080) ----
    ed_archival_bone(ctx, W, H, v, d) {
      ctx.fillStyle = '#E9E3D3'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#141418', sub: '#475569', accent: '#2E6E86' });
      const pad = 24;
      rrect(ctx, pad, y0 + 8, W - pad * 2, 74, 10);
      ctx.fillStyle = '#F5F1E6'; ctx.fill(); ctx.strokeStyle = '#2E6E86'; ctx.lineWidth = 1.6; ctx.stroke();
      ctx.fillStyle = '#141418'; ctx.font = '700 16px Georgia, serif'; ctx.fillText(d.statusWord + ' - ' + d.modelName, pad + 16, y0 + 36);
      ctx.fillStyle = '#334155'; ctx.font = '13px Georgia, serif'; ctx.fillText(d.statusSentence, pad + 16, y0 + 62);
      d.tokens.slice(0, 5).forEach((tk, i) => {
        const y = y0 + 100 + i * 32;
        ctx.fillStyle = '#141418'; ctx.font = '700 12px ui-monospace, monospace'; ctx.fillText(tk.token.slice(0, 12), pad, y + 15);
        ctx.fillStyle = '#D6CEBC'; ctx.fillRect(pad + 130, y + 2, W - pad * 2 - 200, 16);
        ctx.fillStyle = tk.prob > d.tau ? '#2E6E86' : '#94A3B8'; ctx.fillRect(pad + 130, y + 2, (W - pad * 2 - 200) * tk.prob, 16);
        ctx.fillStyle = '#141418'; ctx.fillText(`${Math.round(tk.prob * 100)}%`, W - pad - 54, y + 15);
      });
      addHit(pad, y0 + 8, W - pad * 2, H - y0 - 20, { kind: 'hit_region', key: 'variant_picker', label: 'Archival Bone Light Paper', plain: 'Warm glare-free daylight palette for comfortable reading.' });
    },

    ed_nature_plate(ctx, W, H, v, d) {
      ctx.fillStyle = '#FFFFFF'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#0F172A', sub: '#475569', accent: '#0F172A' });
      const pad = 22, cw = (W - pad * 2 - 20) / 2, ch = H - y0 - 38;
      // Panel a: Simplex bars
      ctx.strokeStyle = '#CBD5E1'; ctx.strokeRect(pad, y0 + 10, cw, ch);
      ctx.fillStyle = '#0F172A'; ctx.font = '700 13px Georgia, serif'; ctx.fillText('a  Output Simplex Distribution (tau=' + d.tau.toFixed(2) + ')', pad + 10, y0 + 30);
      d.tokens.slice(0, 5).forEach((tk, i) => {
        const y = y0 + 50 + i * 30;
        ctx.fillStyle = '#0F172A'; ctx.font = '11px ui-monospace, monospace'; ctx.fillText(tk.token.slice(0, 9), pad + 10, y + 14);
        ctx.fillStyle = tk.prob > d.tau ? '#1D4ED8' : '#94A3B8'; ctx.fillRect(pad + 90, y + 3, (cw - 140) * tk.prob, 14);
        ctx.fillStyle = '#0F172A'; ctx.fillText(`${Math.round(tk.prob * 100)}%`, pad + cw - 42, y + 14);
      });
      // Panel b: Logit-lens curve
      const rx = pad + cw + 20;
      ctx.strokeStyle = '#CBD5E1'; ctx.strokeRect(rx, y0 + 10, cw, ch);
      ctx.fillStyle = '#0F172A'; ctx.font = '700 13px Georgia, serif'; ctx.fillText('b  Depth Convergence Phi_4(l)', rx + 10, y0 + 30);
      const rows = d.logitLens.length ? d.logitLens : [{ layer: 0, phi4: 0.2 }, { layer: 12, phi4: 0.5 }, { layer: 23, phi4: d.phi4 }];
      ctx.strokeStyle = '#BE185D'; ctx.lineWidth = 2; ctx.beginPath();
      rows.forEach((r, i) => {
        const px = rx + 20 + (i / Math.max(1, rows.length - 1)) * (cw - 40);
        const py = y0 + ch - 24 - Math.min(1, Number(r.phi4 || 0)) * (ch - 70);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      addHit(pad, y0 + 10, W - pad * 2, ch, { kind: 'hit_region', key: 'variant_picker', label: 'Nature / Scientific Reports Figure Plate', plain: 'Publication-grade white-background dual-panel figure.' });
    },

    ed_swiss_grid(ctx, W, H, v, d) {
      ctx.fillStyle = '#F4F4F0'; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = '#DC2626'; ctx.fillRect(0, 0, 14, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#111111', sub: '#3F3F46', accent: '#DC2626', padX: 32 });
      ctx.fillStyle = '#111111'; ctx.fillRect(32, y0 + 2, W - 56, 3);
      ctx.font = '800 46px Helvetica, Arial, sans-serif'; ctx.fillText(`A=${d.aTau}   PHI4=${(d.phi4 * 100).toFixed(0)}%`, 32, y0 + 62);
      ctx.fillStyle = '#DC2626'; ctx.font = '700 18px Helvetica, Arial, sans-serif'; ctx.fillText(d.statusWord + ' / ' + d.halb.state, 32, y0 + 96);
      ctx.fillStyle = '#27272A'; ctx.font = '14px Helvetica, Arial, sans-serif'; ctx.fillText(d.statusSentence, 32, y0 + 126);
      addHit(24, y0, W - 48, H - y0 - 20, { kind: 'hit_region', key: 'variant_picker', label: 'Swiss Typographic Grid', plain: 'Bold Swiss modernist hierarchy for instant scanning.' });
    },

    ed_wcag_aaa(ctx, W, H, v, d) {
      ctx.fillStyle = '#000000'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#FACC15', sub: '#FFFFFF', accent: '#FACC15' });
      const pad = 22;
      ctx.strokeStyle = '#FACC15'; ctx.lineWidth = 3; ctx.strokeRect(pad, y0 + 6, W - pad * 2, H - y0 - 24);
      ctx.fillStyle = '#FACC15'; ctx.font = '800 28px system-ui, sans-serif'; ctx.fillText(d.statusWord, pad + 18, y0 + 48);
      ctx.fillStyle = '#FFFFFF'; ctx.font = '700 18px system-ui, sans-serif';
      wrapLines(ctx, d.statusSentence, W - pad * 2 - 36, 2).forEach((ln, i) => ctx.fillText(ln, pad + 18, y0 + 82 + i * 26));
      ctx.fillStyle = '#FACC15'; ctx.font = '800 20px ui-monospace, monospace';
      ctx.fillText(`ACTIVE OPTIONS: ${d.aTau}   |   FOCUS: ${Math.round(d.phi4 * 100)}%   |   GATE: ${d.halb.state}`, pad + 18, y0 + 158);
      addHit(pad, y0 + 6, W - pad * 2, H - y0 - 24, { kind: 'hit_region', key: 'variant_picker', label: 'WCAG AAA High Contrast', plain: 'Maximum luminance contrast (>15:1) with bold typography.' });
    },

    ed_colorblind_safe(ctx, W, H, v, d) {
      // Okabe-Ito verified colorblind-safe palette + distinct geometric symbols
      ctx.fillStyle = '#0C1118'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#56B4E9' });
      const items = [
        { sym: 'CIRCLE', col: '#0072B2', lbl: `Top Choice: ${d.tokens[0]?.token || 'n/a'} (${Math.round((d.tokens[0]?.prob || 0) * 100)}%)`, key: 'lm_head' },
        { sym: 'SQUARE', col: '#E69F00', lbl: `Competing Options (A_tau): ${d.aTau} above ${(d.tau * 100).toFixed(0)}%`, key: 'slider_tau' },
        { sym: 'TRIANGLE', col: '#009E73', lbl: `Safety State: ${d.halb.state} (${d.counts.preemptions} preemptions)`, key: 'halbwachs_collar' },
        { sym: 'DIAMOND', col: '#CC79A7', lbl: `Cross-Family Discordant Pairs: ${d.counts.discordant}`, key: 'slice_sagittal' },
      ];
      items.forEach((it, i) => {
        const y = y0 + 20 + i * 56;
        rrect(ctx, 22, y, W - 44, 46, 8); ctx.fillStyle = '#151D29'; ctx.fill(); ctx.strokeStyle = it.col; ctx.lineWidth = 2; ctx.stroke();
        // Distinct shape icon
        const sx = 46, sy = y + 23; ctx.fillStyle = it.col;
        if (it.sym === 'CIRCLE') { ctx.beginPath(); ctx.arc(sx, sy, 10, 0, Math.PI * 2); ctx.fill(); }
        else if (it.sym === 'SQUARE') { ctx.fillRect(sx - 9, sy - 9, 18, 18); }
        else if (it.sym === 'TRIANGLE') { ctx.beginPath(); ctx.moveTo(sx, sy - 11); ctx.lineTo(sx + 11, sy + 9); ctx.lineTo(sx - 11, sy + 9); ctx.closePath(); ctx.fill(); }
        else { ctx.beginPath(); ctx.moveTo(sx, sy - 11); ctx.lineTo(sx + 11, sy); ctx.lineTo(sx, sy + 11); ctx.lineTo(sx - 11, sy); ctx.closePath(); ctx.fill(); }
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 15px system-ui, sans-serif'; ctx.fillText(it.lbl, 72, sy + 6);
        addHit(22, y, W - 44, 46, { kind: 'hit_region', key: it.key, label: it.lbl, plain: `Encoded with both Okabe-Ito colorblind-safe color and a unique ${it.sym} symbol.` });
      });
    },

    ed_large_print(ctx, W, H, v, d) {
      ctx.fillStyle = '#090C12'; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = d.statusColor; ctx.font = '800 38px system-ui, sans-serif';
      ctx.fillText(d.statusWord, 28, 66);
      ctx.fillStyle = '#F5F5F7'; ctx.font = '800 44px ui-monospace, monospace';
      ctx.fillText(`${Math.round(d.phi4 * 100)}% FOCUS   ·   ${d.aTau} OPTIONS`, 28, 134);
      ctx.fillStyle = '#CBD5E1'; ctx.font = '700 22px system-ui, sans-serif';
      ctx.fillText(`Model: ${d.modelName}`, 28, 186);
      ctx.fillText(`Top Answer: "${d.tokens[0]?.token || 'n/a'}" (${Math.round((d.tokens[0]?.prob || 0) * 100)}%)`, 28, 226);
      ctx.fillText(`Safety Gate: ${d.halb.state}`, 28, 266);
      addHit(20, 20, W - 40, H - 40, { kind: 'hit_region', key: 'variant_picker', label: 'Large-Print View', plain: d.statusSentence });
    },

    ed_broadsheet(ctx, W, H, v, d) {
      ctx.fillStyle = '#F3EFE6'; ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = '#111111'; ctx.textAlign = 'center';
      ctx.font = '800 24px Georgia, serif'; ctx.fillText('THE NUCLIDE TELEMETRY GAZETTE', W / 2, 34);
      ctx.fillRect(24, 44, W - 48, 2); ctx.fillRect(24, 49, W - 48, 1);
      ctx.font = '800 22px Georgia, serif'; ctx.fillText(`${d.statusWord}: ${d.modelName.toUpperCase()}`, W / 2, 82);
      ctx.textAlign = 'left';
      const cols = [
        ['HEADLINE BRIEF', d.statusSentence],
        ['TOP CANDIDATES', d.tokens.slice(0, 3).map((tk) => `${tk.token}: ${Math.round(tk.prob * 100)}%`).join(' | ')],
        ['SAFETY DESK', `Gate ${d.halb.state}. ${d.counts.all} verified rows sealed with SHA-384.`],
      ];
      const cw = (W - 72) / 3;
      cols.forEach(([h, body], i) => {
        const x = 24 + i * (cw + 12);
        ctx.fillStyle = '#111111'; ctx.font = '700 12px Georgia, serif'; ctx.fillText(h, x, 118);
        ctx.fillStyle = '#374151'; ctx.font = '13px Georgia, serif';
        wrapLines(ctx, body, cw - 8, 5).forEach((ln, li) => ctx.fillText(ln, x, 140 + li * 19));
      });
      addHit(20, 20, W - 40, H - 40, { kind: 'hit_region', key: 'variant_picker', label: 'Broadsheet Telemetry Front Page', plain: d.statusSentence });
    },

    ed_tufte_table(ctx, W, H, v, d) {
      ctx.fillStyle = '#FAFAF8'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#111827', sub: '#6B7280', accent: '#111827' });
      const rows = [
        ['Active Model', d.modelName, `gamma_ID=${d.gammaId}`],
        ['Accessible Volume A_tau', String(d.aTau), `tau=${d.tau.toFixed(2)}`],
        ['Quartic Sharpness Phi_4', d.phi4.toFixed(4), 'M_4^(1/4)'],
        ['Shannon Entropy H', `${d.entropy.toFixed(3)} bits`, `margin=${d.margin.toFixed(3)}`],
        ['Safety Controller', d.halb.state, `${d.counts.preemptions} preemptions`],
        ['Session Ledger', `${d.counts.all} traces`, `${d.counts.discordant} discordant`],
      ];
      ctx.fillStyle = '#111827'; ctx.fillRect(24, y0 + 8, W - 48, 1.5);
      rows.forEach(([k, val, note], i) => {
        const y = y0 + 34 + i * 32;
        ctx.fillStyle = '#374151'; ctx.font = '13px Georgia, serif'; ctx.fillText(k, 28, y);
        ctx.fillStyle = '#111827'; ctx.font = '700 13px ui-monospace, monospace'; ctx.fillText(val, W * 0.42, y);
        ctx.fillStyle = '#6B7280'; ctx.font = '12px ui-monospace, monospace'; ctx.fillText(note, W * 0.72, y);
        ctx.fillStyle = '#E5E7EB'; ctx.fillRect(24, y + 10, W - 48, 1);
      });
      addHit(24, y0 + 8, W - 48, H - y0 - 24, { kind: 'hit_region', key: 'variant_picker', label: 'Tufte Minimalist Table', plain: 'High data-ink ratio summary with zero decorative borders.' });
    },

    ed_flashcards(ctx, W, H, v, d) {
      ctx.fillStyle = '#0D111A'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cards = [
        { q: 'Which AI is running?', a: d.modelName, col: '#60A5FA', key: 'model_beacon' },
        { q: 'How many options compete?', a: `${d.aTau} option(s) above ${(d.tau * 100).toFixed(0)}%`, col: '#EC4899', key: 'slider_tau' },
        { q: 'How confident is it?', a: `${Math.round(d.phi4 * 100)}% focus (Phi_4)`, col: '#38BDF8', key: 'lm_head' },
        { q: 'Is the safety gate happy?', a: `${d.halb.state} (${d.statusWord})`, col: d.statusColor, key: 'halbwachs_collar' },
      ];
      const pad = 22, gap = 14, cw = (W - pad * 2 - gap) / 2, ch = (H - y0 - pad - gap - 6) / 2;
      cards.forEach((c, i) => {
        const x = pad + (i % 2) * (cw + gap), y = y0 + 8 + Math.floor(i / 2) * (ch + gap);
        rrect(ctx, x, y, cw, ch, 14); ctx.fillStyle = '#151B28'; ctx.fill();
        ctx.strokeStyle = c.col; ctx.lineWidth = 1.6; ctx.stroke();
        ctx.fillStyle = c.col; ctx.font = '700 13px system-ui, sans-serif'; ctx.fillText('Q: ' + c.q, x + 16, y + 30);
        ctx.fillStyle = '#F5F5F7'; ctx.font = '800 17px system-ui, sans-serif'; ctx.fillText('A: ' + c.a, x + 16, y + ch * 0.65);
        addHit(x, y, cw, ch, { kind: 'hit_region', key: c.key, label: c.q, plain: `${c.q} -> ${c.a}` });
      });
    },

    ed_nordic_calm(ctx, W, H, v, d) {
      ctx.fillStyle = '#182026'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#E2E8F0', sub: '#94A3B8', accent: '#94D2BD' });
      const pad = 28;
      rrect(ctx, pad, y0 + 12, W - pad * 2, H - y0 - 34, 16);
      ctx.fillStyle = '#202B33'; ctx.fill();
      ctx.fillStyle = '#94D2BD'; ctx.font = '700 20px system-ui, sans-serif'; ctx.fillText(d.statusWord, pad + 22, y0 + 50);
      ctx.fillStyle = '#CBD5E1'; ctx.font = '14px system-ui, sans-serif'; ctx.fillText(d.statusSentence, pad + 22, y0 + 80);
      d.tokens.slice(0, 4).forEach((tk, i) => {
        const y = y0 + 112 + i * 34;
        ctx.fillStyle = '#CBD5E1'; ctx.font = '13px ui-monospace, monospace'; ctx.fillText(tk.token.slice(0, 12), pad + 22, y + 14);
        rrect(ctx, pad + 140, y + 2, W - pad * 2 - 220, 14, 7); ctx.fillStyle = '#2B3945'; ctx.fill();
        rrect(ctx, pad + 140, y + 2, Math.max(8, (W - pad * 2 - 220) * tk.prob), 14, 7); ctx.fillStyle = tk.prob > d.tau ? '#94D2BD' : '#64748B'; ctx.fill();
      });
      addHit(pad, y0 + 12, W - pad * 2, H - y0 - 34, { kind: 'hit_region', key: 'variant_picker', label: 'Nordic Calm Low-Fatigue Canvas', plain: d.statusSentence });
    },

    // ---- FAMILY 9: LAB & FLIGHT INSTRUMENTS (v081..v090) ----
    inst_cern_calo(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#06080E'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#38BDF8' });
      const cx = W / 2, cy = y0 + (H - y0) * 0.52;
      const R = Math.min(W * 0.36, (H - y0) * 0.42);
      const sectors = 24;
      // Outer Muon Ring (Halbwachs safety)
      ctx.strokeStyle = d.statusColor; ctx.lineWidth = 8;
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
      // Calorimeter energy wedges
      for (let s = 0; s < sectors; s++) {
        const a0 = (s / sectors) * Math.PI * 2, a1 = ((s + 0.88) / sectors) * Math.PI * 2;
        const tk = d.tokens[s % d.tokens.length];
        const energy = tk ? tk.prob : 0.1;
        const rIn = R * 0.38, rOut = rIn + (R * 0.54) * Math.min(1, energy * 1.4);
        ctx.fillStyle = energy > d.tau ? (s % 2 ? '#38BDF8' : '#EC4899') : 'rgba(56,189,248,0.16)';
        ctx.beginPath(); ctx.arc(cx, cy, rOut, a0, a1); ctx.arc(cx, cy, rIn, a1, a0, true); ctx.closePath(); ctx.fill();
      }
      // Inner tracker tracks
      ctx.strokeStyle = '#F5D078'; ctx.lineWidth = 1.6;
      for (let k = 0; k < Math.max(1, d.aTau + 2); k++) {
        const a = (k / Math.max(1, d.aTau + 2)) * Math.PI * 2 + t * 0.25;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.quadraticCurveTo(cx + Math.cos(a + 0.3) * R * 0.2, cy + Math.sin(a + 0.3) * R * 0.2, cx + Math.cos(a) * R * 0.38, cy + Math.sin(a) * R * 0.38); ctx.stroke();
      }
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'CERN Barrel Calorimeter Detector', plain: 'Inner tracker arcs trace active modes, calorimeter wedges scale with token probability energy, and the outer muon ring shows Halbwachs safety state.' });
    },

    inst_rf_waterfall(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#070910'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const pad = 24, top = y0 + 12, pw = W - pad * 2, specH = (H - top - 30) * 0.48;
      // Top spectrum trace
      ctx.strokeStyle = '#38BDF8'; ctx.lineWidth = 2; ctx.beginPath();
      for (let i = 0; i <= 120; i++) {
        const u = i / 120;
        let peak = 0.05;
        d.tokens.slice(0, 6).forEach((tk, ti) => {
          const center = (ti + 0.5) / 6;
          peak = Math.max(peak, tk.prob * Math.exp(-Math.pow((u - center) / 0.045, 2)));
        });
        const px = pad + u * pw, py = top + specH - peak * (specH - 12);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
      // Tau squelch line
      const sy = top + specH * (1 - d.tau);
      ctx.strokeStyle = '#EC4899'; ctx.setLineDash([5, 4]); ctx.beginPath(); ctx.moveTo(pad, sy); ctx.lineTo(pad + pw, sy); ctx.stroke(); ctx.setLineDash([]);
      // Scrolling waterfall strip below
      const wy = top + specH + 10, wh = H - wy - 16;
      for (let r = 0; r < 14; r++) {
        for (let c = 0; c < 36; c++) {
          const u = c / 36;
          const tk = d.tokens[Math.floor(u * d.tokens.length)] || { prob: 0.1 };
          const intensity = Math.min(1, tk.prob * (0.7 + 0.3 * Math.sin(r * 0.7 - t * 2 + c)));
          ctx.fillStyle = `rgba(${Math.round(intensity * 240)}, ${Math.round(intensity * 110 + 40)}, ${Math.round(255 - intensity * 80)}, 0.85)`;
          ctx.fillRect(pad + (c / 36) * pw, wy + (r / 14) * wh, pw / 36 + 1, wh / 14 + 1);
        }
      }
      addHit(pad, top, pw, H - top - 16, { kind: 'hit_region', key: 'slider_tau', label: 'RF Spectrum Analyzer & Waterfall', plain: 'Candidate probability peaks rise above the pink tau squelch line.' });
    },

    inst_logic_analyzer(ctx, W, H, v, d) {
      ctx.fillStyle = '#070A0F'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#34D399' });
      const chs = [
        { name: 'CLK', col: '#94A3B8', bits: Array.from({ length: 16 }, (_, i) => i % 2) },
        { name: 'A_TAU>=2', col: '#F59E0B', bits: Array.from({ length: 16 }, (_, i) => (d.aTau >= 2 || (d.sweeps[i]?.a_tau || 0) >= 2) ? 1 : 0) },
        { name: 'PHI4_HI', col: '#60A5FA', bits: Array.from({ length: 16 }, (_, i) => ((d.sweeps[i]?.phi4 ?? d.phi4) >= 0.65) ? 1 : 0) },
        { name: 'PREEMPT', col: '#EC4899', bits: Array.from({ length: 16 }, (_, i) => d.sweeps[i]?.preempted ? 1 : 0) },
        { name: 'TAINT', col: '#F43F5E', bits: Array.from({ length: 16 }, (_, i) => d.sweeps[i]?.tainted ? 1 : 0) },
        { name: 'GATE_OK', col: '#34D399', bits: Array.from({ length: 16 }, () => d.halb.state === 'C0_READY' ? 1 : 0) },
      ];
      const padL = 108, padR = 24, pw = W - padL - padR, rh = (H - y0 - 26) / chs.length;
      chs.forEach((ch, ci) => {
        const yBase = y0 + 14 + ci * rh + rh * 0.72, yHi = yBase - rh * 0.44;
        ctx.fillStyle = ch.col; ctx.font = '700 11.5px ui-monospace, monospace'; ctx.fillText(ch.name, 20, yBase - 4);
        ctx.strokeStyle = ch.col; ctx.lineWidth = 2; ctx.beginPath();
        ch.bits.forEach((b, bi) => {
          const x0 = padL + (bi / ch.bits.length) * pw, x1 = padL + ((bi + 1) / ch.bits.length) * pw;
          const y = b ? yHi : yBase;
          if (bi === 0) ctx.moveTo(x0, y); else ctx.lineTo(x0, y);
          ctx.lineTo(x1, y);
        });
        ctx.stroke();
      });
      addHit(18, y0 + 8, W - 36, H - y0 - 20, { kind: 'hit_region', key: 'halbwachs_collar', label: '6-Channel Digital Logic Analyzer', plain: 'Binary high/low traces for multi-modal ambiguity, sharpness, preemption, taint, and gate readiness.' });
    },

    inst_flight_pfd(ctx, W, H, v, d) {
      ctx.fillStyle = '#070B12'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(120, (H - y0) * 0.39);
      ctx.save();
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.clip();
      const pitch = (d.phi4 - 0.5) * 60;
      ctx.fillStyle = '#1D4ED8'; ctx.fillRect(cx - R, cy - R, R * 2, R + pitch);
      ctx.fillStyle = '#78350F'; ctx.fillRect(cx - R, cy + pitch, R * 2, R - pitch);
      ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx - R, cy + pitch); ctx.lineTo(cx + R, cy + pitch); ctx.stroke();
      ctx.restore();
      ctx.strokeStyle = d.statusColor; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
      // Fixed aircraft wings reticle
      ctx.strokeStyle = '#FACC15'; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.moveTo(cx - 34, cy); ctx.lineTo(cx - 10, cy); ctx.moveTo(cx + 10, cy); ctx.lineTo(cx + 34, cy); ctx.stroke();
      ctx.fillStyle = '#F5F5F7'; ctx.font = '700 12px ui-monospace, monospace';
      ctx.fillText(`FOCUS ${Math.round(d.phi4 * 100)}%`, cx - R - 110, cy);
      ctx.fillText(`A_TAU ${d.aTau}`, cx + R + 18, cy);
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'halbwachs_collar', label: 'Primary Flight Horizon', plain: 'Sky/ground pitch responds to sharpness Phi_4; outer ring shows Halbwachs safety status.' });
    },

    inst_seismograph(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#F6F1E3'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#1F2937', sub: '#4B5563', accent: '#B91C1C' });
      const pad = 26, gw = W - pad * 2, tracks = [
        { lbl: 'SHARPNESS NEEDLE', col: '#1D4ED8', amp: 14 + (1 - d.phi4) * 28 },
        { lbl: 'AMBIGUITY NEEDLE', col: '#B45309', amp: 6 + d.aTau * 10 },
        { lbl: 'ANOMALY / TAINT', col: '#B91C1C', amp: 4 + (d.counts.preemptions + d.counts.security + d.counts.failed) * 6 },
      ];
      const rh = (H - y0 - 30) / 3;
      tracks.forEach((tr, ti) => {
        const mid = y0 + 16 + ti * rh + rh / 2;
        ctx.fillStyle = tr.col; ctx.font = '700 11px ui-monospace, monospace'; ctx.fillText(tr.lbl, pad, mid - rh * 0.34);
        ctx.strokeStyle = tr.col; ctx.lineWidth = 1.6; ctx.beginPath();
        for (let i = 0; i <= 160; i++) {
          const u = i / 160;
          const jitter = Math.sin(u * 42 - t * 4 + ti) * Math.cos(u * 17 + ti * 2) * Math.min(rh * 0.35, tr.amp);
          const px = pad + u * gw, py = mid + jitter;
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.stroke();
      });
      addHit(pad, y0 + 10, gw, H - y0 - 24, { kind: 'hit_region', key: 'halbwachs_collar', label: 'Seismograph Drum Recorder', plain: 'Flat needles show calm calibrated runs; high-amplitude tremors highlight uncertainty or alerts.' });
    },

    inst_smith_polar(ctx, W, H, v, d) {
      ctx.fillStyle = '#070B12'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(W * 0.34, (H - y0) * 0.40);
      ctx.strokeStyle = 'rgba(34,211,238,0.28)'; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
      [0.33, 0.66].forEach((f) => { ctx.beginPath(); ctx.arc(cx + R * (1 - f), cy, R * f, 0, Math.PI * 2); ctx.stroke(); });
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const ang = (i / 6) * Math.PI * 2;
        const px = cx + Math.cos(ang) * R * tk.prob, py = cy + Math.sin(ang) * R * tk.prob;
        ctx.fillStyle = tk.prob > d.tau ? '#22D3EE' : '#64748B';
        ctx.beginPath(); ctx.arc(px, py, 6, 0, Math.PI * 2); ctx.fill();
        ctx.fillText(tk.token.slice(0, 8), px + 8, py + 4);
      });
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'RF Smith Phase Constellation', plain: 'Polar impedance/phase plot of top candidate token weights.' });
    },

    inst_flir_thermal(ctx, W, H, v, d) {
      ctx.fillStyle = '#04010A'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#FB923C' });
      const grid = (d.slices.axial && d.slices.axial.grid) || Array.from({ length: 16 }, (_, r) => Array.from({ length: 16 }, (_, c) => (r + c) / 30));
      const pad = 26, top = y0 + 12, gw = W - pad * 2, gh = H - top - 24;
      const rows = grid.length, cols = grid[0].length || 1, cw = gw / cols, ch = gh / rows;
      for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
        const v0 = Math.max(0, Math.min(1, Number(grid[r][c] || 0)));
        const R = Math.min(255, Math.round(v0 * 380));
        const G = Math.max(0, Math.min(255, Math.round((v0 - 0.35) * 400)));
        const B = Math.max(0, Math.min(255, Math.round(v0 < 0.4 ? v0 * 320 : (v0 - 0.72) * 850)));
        ctx.fillStyle = `rgb(${R},${G},${B})`;
        ctx.fillRect(pad + c * cw, top + r * ch, Math.ceil(cw), Math.ceil(ch));
      }
      addHit(pad, top, gw, gh, { kind: 'hit_region', key: 'slice_axial', label: 'Thermal FLIR Ironbow Matrix', plain: 'High-contrast Ironbow thermal view of Layer x Head activation intensity.' });
    },

    inst_packet_bus(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#080C14'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const lanes = [
        { from: 'PROMPT INPUT', to: 'OLLAMA :11434', col: '#60A5FA', rate: 0.4 },
        { from: 'PYTORCH :8080', to: 'WHITE-BOX (g=1)', col: '#34D399', rate: 0.55 },
        { from: 'GUARD.ACC', to: 'TAINT FIREWALL', col: '#EC4899', rate: 0.32 },
        { from: 'SHA-384 BUS', to: 'LEDGER DISK', col: '#F5D078', rate: 0.48 },
      ];
      const pad = 26, rh = (H - y0 - 30) / lanes.length;
      lanes.forEach((ln, i) => {
        const y = y0 + 18 + i * rh + rh / 2;
        ctx.fillStyle = '#CBD5E1'; ctx.font = '700 11px ui-monospace, monospace';
        ctx.fillText(ln.from, pad, y + 4); ctx.fillText(ln.to, W - pad - 115, y + 4);
        ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(pad + 115, y); ctx.lineTo(W - pad - 125, y); ctx.stroke();
        for (let p = 0; p < 3; p++) {
          const u = (t * ln.rate + p / 3) % 1;
          const px = pad + 115 + u * (W - pad * 2 - 240);
          rrect(ctx, px - 10, y - 6, 20, 12, 4); ctx.fillStyle = ln.col; ctx.fill();
        }
      });
      addHit(pad, y0 + 10, W - pad * 2, H - y0 - 20, { kind: 'hit_region', key: 'raw_drawer', label: 'Loopback Packet Flow Bus', plain: '100% local loopback telemetry streams across inference peers and firewalls.' });
    },

    inst_zipf_bode(ctx, W, H, v, d) {
      ctx.fillStyle = '#090B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const padL = 56, padR = 26, padB = 42, top = y0 + 20, pw = W - padL - padR, ph = H - top - padB;
      ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.strokeRect(padL, top, pw, ph);
      ctx.strokeStyle = '#A78BFA'; ctx.lineWidth = 2.6; ctx.beginPath();
      d.tokens.slice(0, 8).forEach((tk, i) => {
        const px = padL + (Math.log2(i + 1) / Math.log2(8)) * pw;
        const logP = Math.max(-3, Math.log10(Math.max(0.001, tk.prob)));
        const py = top + ph - ((logP + 3) / 3) * ph;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.fillStyle = '#A78BFA'; ctx.font = '700 11.5px ui-monospace, monospace';
      ctx.fillText('Log10(p_k) vs Log2(Rank k) - Steep Slope = Crisp Certainty', padL + 8, top + 18);
      addHit(padL, top, pw, ph, { kind: 'hit_region', key: 'lm_head', label: 'Zipf Log-Log Rank Decay', plain: 'Separates sharp peaked outputs from heavy-tail uncertainty.' });
    },

    inst_mission_control(ctx, W, H, v, d) {
      ctx.fillStyle = '#070A10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const stations = [
        { id: 'ATTN', st: 'GO', col: '#34D399', detail: `H=${d.m.num_heads || 16}` },
        { id: 'MLP', st: 'GO', col: '#34D399', detail: `L=${d.m.num_layers || 24}` },
        { id: 'SIMPLEX', st: d.aTau === 1 ? 'GO' : 'CAUTION', col: d.aTau === 1 ? '#34D399' : '#F59E0B', detail: `A=${d.aTau}` },
        { id: 'HALBWACHS', st: d.halb.state === 'C0_READY' ? 'GO' : 'HOLD', col: d.statusColor, detail: d.halb.state },
        { id: 'PEERS', st: d.counts.discordant === 0 ? 'GO' : 'CHECK', col: d.counts.discordant === 0 ? '#34D399' : '#EC4899', detail: `${d.counts.discordant} flips` },
        { id: 'SHA-384', st: 'GO', col: '#38BDF8', detail: `${d.counts.all} sealed` },
      ];
      const pad = 22, gap = 12, cw = (W - pad * 2 - gap * 2) / 3, ch = (H - y0 - pad - gap - 8) / 2;
      stations.forEach((s, i) => {
        const x = pad + (i % 3) * (cw + gap), y = y0 + 10 + Math.floor(i / 3) * (ch + gap);
        rrect(ctx, x, y, cw, ch, 10); ctx.fillStyle = '#111622'; ctx.fill();
        ctx.strokeStyle = s.col; ctx.lineWidth = 2; ctx.stroke();
        ctx.fillStyle = '#9FA6B2'; ctx.font = '700 12px ui-monospace, monospace'; ctx.fillText(s.id, x + 14, y + 26);
        ctx.fillStyle = s.col; ctx.font = '800 28px ui-monospace, monospace'; ctx.fillText(s.st, x + 14, y + ch * 0.62);
        ctx.fillStyle = '#CBD5E1'; ctx.font = '12px ui-monospace, monospace'; ctx.fillText(s.detail, x + 14, y + ch - 14);
        addHit(x, y, cw, ch, { kind: 'hit_region', key: 'halbwachs_collar', label: `Flight Station ${s.id}: ${s.st}`, plain: `Subsystem ${s.id} currently reports ${s.st} (${s.detail}).` });
      });
    },

    // ---- FAMILY 10: GENERATIVE & CREATIVE ART (v091..v100) ----
    art_tree_rings(ctx, W, H, v, d) {
      ctx.fillStyle = '#14100C'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { fg: '#F5E6D3', sub: '#C2A88B', accent: '#D4A373' });
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, maxR = Math.min(W * 0.36, (H - y0) * 0.42);
      const rings = 12;
      for (let r = 1; r <= rings; r++) {
        const rad = (r / rings) * maxR;
        ctx.strokeStyle = r % 3 === 0 ? '#D4A373' : 'rgba(212,163,115,0.45)';
        ctx.lineWidth = 1.4 + (r === rings ? 1.5 : 0);
        ctx.beginPath();
        for (let a = 0; a <= 64; a++) {
          const ang = (a / 64) * Math.PI * 2;
          const wobble = 1 + 0.045 * Math.sin(ang * (2 + d.aTau) + r * 0.8) * (1 - d.phi4 * 0.5);
          const px = cx + Math.cos(ang) * rad * wobble, py = cy + Math.sin(ang) * rad * wobble;
          if (a === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.closePath(); ctx.stroke();
      }
      addHit(cx - maxR, cy - maxR, maxR * 2, maxR * 2, { kind: 'hit_region', key: 'layers', label: 'Botanical Tree Growth Rings', plain: 'Concentric rings reflect layer depth; smoother circles indicate sharper certainty Phi_4.' });
    },

    art_rose_window(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#07060C'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(W * 0.36, (H - y0) * 0.42);
      const petals = Math.max(8, d.tokens.length * 2);
      const cols = ['#60A5FA', '#EC4899', '#A78BFA', '#34D399', '#F5D078', '#38BDF8'];
      for (let i = 0; i < petals; i++) {
        const a0 = (i / petals) * Math.PI * 2 + t * 0.08, a1 = ((i + 0.92) / petals) * Math.PI * 2 + t * 0.08;
        const tk = d.tokens[i % d.tokens.length];
        ctx.fillStyle = cols[i % cols.length];
        ctx.globalAlpha = tk && tk.prob > d.tau ? 0.78 : 0.22;
        ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, R * (0.45 + (tk?.prob || 0.2) * 0.55), a0, a1); ctx.closePath(); ctx.fill();
        ctx.globalAlpha = 1; ctx.strokeStyle = '#07060C'; ctx.lineWidth = 2.5; ctx.stroke();
      }
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'Stained Glass Rose Window', plain: 'Bright jewel-tone petals show candidate options exceeding threshold tau.' });
    },

    art_pond_ripples(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#06131C'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#38BDF8' });
      const n = Math.max(1, Math.min(5, d.aTau || 1));
      for (let s = 0; s < n; s++) {
        const sx = W * ((s + 1) / (n + 1)), sy = y0 + (H - y0) * (0.5 + 0.08 * Math.sin(s * 2));
        for (let r = 0; r < 5; r++) {
          const prog = (t * 0.35 + r * 0.2 + s * 0.13) % 1;
          ctx.strokeStyle = `rgba(56,189,248,${(1 - prog) * 0.75})`; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(sx, sy, 14 + prog * 140, 0, Math.PI * 2); ctx.stroke();
        }
        ctx.fillStyle = '#F5F5F7'; ctx.font = '700 12px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(d.tokens[s]?.token || `Opt ${s + 1}`, sx, sy + 4); ctx.textAlign = 'left';
      }
      addHit(20, y0 + 10, W - 40, H - y0 - 20, { kind: 'hit_region', key: 'slider_tau', label: `Pond Ripples (${n} Active Wave Centers)`, plain: `Each ripple center is one viable option above tau (A_tau = ${d.aTau}).` });
    },

    art_starfield(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#04050B'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      // Soft nebula cloud
      const g = ctx.createRadialGradient(W * 0.5, y0 + (H - y0) * 0.5, 10, W * 0.5, y0 + (H - y0) * 0.5, W * 0.42);
      g.addColorStop(0, 'rgba(96,165,250,0.18)'); g.addColorStop(0.5, 'rgba(236,72,153,0.12)'); g.addColorStop(1, 'rgba(4,5,11,0)');
      ctx.fillStyle = g; ctx.fillRect(0, y0, W, H - y0);
      const stars = d.tokens.slice(0, 6).map((tk, i) => ({
        x: W * (0.18 + (i / 5) * 0.64),
        y: y0 + (H - y0) * (0.28 + 0.44 * ((Math.sin(i * 2.3) + 1) / 2)),
        r: 4 + tk.prob * 11, tk,
      }));
      ctx.strokeStyle = 'rgba(167,139,250,0.45)'; ctx.lineWidth = 1.4;
      ctx.beginPath(); stars.forEach((s, i) => { if (i === 0) ctx.moveTo(s.x, s.y); else ctx.lineTo(s.x, s.y); }); ctx.stroke();
      stars.forEach((s, i) => {
        ctx.fillStyle = s.tk.prob > d.tau ? '#F5D078' : '#94A3B8';
        ctx.beginPath(); ctx.arc(s.x, s.y, s.r + Math.sin(t * 3 + i) * 1.1, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#E5E7EB'; ctx.font = '700 11px ui-monospace, monospace';
        ctx.fillText(`${s.tk.token} (${Math.round(s.tk.prob * 100)}%)`, s.x + s.r + 6, s.y + 4);
      });
      addHit(20, y0 + 10, W - 40, H - y0 - 20, { kind: 'hit_region', key: 'lm_head', label: 'Nebula Star Constellation', plain: 'Star brightness scales with live candidate token probability.' });
    },

    art_origami(ctx, W, H, v, d) {
      ctx.fillStyle = '#0A0B10'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d);
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(W * 0.34, (H - y0) * 0.40);
      const cols = ['#60A5FA', '#1E3A8A', '#EC4899', '#831843', '#38BDF8', '#111827'];
      for (let i = 0; i < 6; i++) {
        const a0 = (i / 6) * Math.PI * 2, a1 = ((i + 1) / 6) * Math.PI * 2;
        const scale = 0.55 + (d.tokens[i % d.tokens.length]?.prob || 0.2) * 0.65;
        ctx.fillStyle = cols[i % cols.length];
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(a0) * R * scale, cy + Math.sin(a0) * R * scale);
        ctx.lineTo(cx + Math.cos(a1) * R, cy + Math.sin(a1) * R);
        ctx.closePath(); ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,0.22)'; ctx.stroke();
      }
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'Origami Faceted Simplex', plain: 'Folded geometric shards tinted in Nuclide Blue / Black / Pink optical balance.' });
    },

    art_cymatics(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#08090E'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#F5D078' });
      const cx = W / 2, cy = y0 + (H - y0) * 0.52, R = Math.min(W * 0.34, (H - y0) * 0.40);
      const mMode = Math.max(1, Math.min(6, d.aTau + 1)), nMode = Math.max(2, Math.round(d.phi4 * 6));
      ctx.strokeStyle = '#F5D078'; ctx.lineWidth = 1.6;
      for (let ring = 1; ring <= 6; ring++) {
        ctx.beginPath();
        for (let a = 0; a <= 120; a++) {
          const th = (a / 120) * Math.PI * 2;
          const r = (ring / 6) * R * (0.78 + 0.22 * Math.cos(mMode * th + t * 0.5) * Math.sin(nMode * th));
          const px = cx + Math.cos(th) * r, py = cy + Math.sin(th) * r;
          if (a === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.closePath(); ctx.stroke();
      }
      addHit(cx - R, cy - R, R * 2, R * 2, { kind: 'hit_region', key: 'lm_head', label: 'Acoustic Cymatics Plate', plain: `Symmetry order m=${mMode} (from A_tau) and harmonic n=${nMode} (from Phi_4).` });
    },

    art_kintsugi(ctx, W, H, v, d) {
      ctx.fillStyle = '#0C0C0E'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#F59E0B' });
      const pad = 28, top = y0 + 16, pw = W - pad * 2, ph = H - top - 24;
      rrect(ctx, pad, top, pw, ph, 14); ctx.fillStyle = '#141418'; ctx.fill();
      ctx.save(); ctx.shadowColor = '#F59E0B'; ctx.shadowBlur = 12; ctx.strokeStyle = '#F5D078'; ctx.lineWidth = 3;
      const seams = Math.max(2, d.counts.discordant + d.counts.preemptions + 2);
      for (let s = 0; s < Math.min(8, seams); s++) {
        ctx.beginPath();
        ctx.moveTo(pad + (s / seams) * pw, top);
        ctx.lineTo(pad + ((s + 0.4) / seams) * pw, top + ph * 0.45);
        ctx.lineTo(pad + ((s + 0.2) / seams) * pw, top + ph * 0.72);
        ctx.lineTo(pad + ((s + 0.7) / seams) * pw, top + ph);
        ctx.stroke();
      }
      ctx.restore();
      ctx.fillStyle = '#F5D078'; ctx.font = '700 13px Georgia, serif';
      ctx.fillText(`Liquid Gold Verification Seams: ${d.counts.discordant} Discordant Flips · ${d.counts.preemptions} Preemptions`, pad + 18, top + ph - 18);
      addHit(pad, top, pw, ph, { kind: 'hit_region', key: 'slice_sagittal', label: 'Kintsugi Verification Seams', plain: 'Gold seams illuminate every error and discordant pair caught by GEM.' });
    },

    art_jellyfish(ctx, W, H, v, d, t) {
      ctx.fillStyle = '#030812'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#22D3EE' });
      const cx = W / 2, bellY = y0 + (H - y0) * 0.34 + Math.sin(t * 1.8) * 8;
      const bellR = Math.min(88, W * 0.16);
      ctx.save(); ctx.shadowColor = '#22D3EE'; ctx.shadowBlur = 24;
      ctx.fillStyle = 'rgba(34,211,238,0.28)'; ctx.strokeStyle = '#22D3EE'; ctx.lineWidth = 2.4;
      ctx.beginPath(); ctx.arc(cx, bellY, bellR, Math.PI, 0); ctx.closePath(); ctx.fill(); ctx.stroke(); ctx.restore();
      // Trailing tentacles per candidate token
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const tx = cx - bellR * 0.75 + (i / 5) * (bellR * 1.5);
        const len = 70 + tk.prob * 150;
        ctx.strokeStyle = tk.prob > d.tau ? '#EC4899' : '#38BDF8'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(tx, bellY);
        for (let k = 1; k <= 12; k++) {
          const fy = bellY + (k / 12) * len;
          const fx = tx + Math.sin(t * 2.4 + k * 0.6 + i) * 10;
          ctx.lineTo(fx, fy);
        }
        ctx.stroke();
      });
      addHit(cx - bellR, bellY - bellR, bellR * 2, bellR * 3, { kind: 'hit_region', key: 'lm_head', label: 'Bioluminescent Jellyfish', plain: 'Tentacle length and pink glow correspond to active candidate token probabilities.' });
    },

    art_zen_garden(ctx, W, H, v, d) {
      ctx.fillStyle = '#D8D1C2'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { light: true, fg: '#292524', sub: '#57534E', accent: '#44403C' });
      const pad = 26, top = y0 + 12, pw = W - pad * 2, ph = H - top - 24;
      // Raked horizontal sand grooves
      ctx.strokeStyle = 'rgba(87,83,78,0.28)'; ctx.lineWidth = 1.5;
      for (let y = top + 8; y < top + ph; y += 11) {
        ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(pad + pw, y); ctx.stroke();
      }
      // Exactly A_tau(p) tranquil river stones!
      const stones = Math.max(1, Math.min(6, d.aTau || 1));
      for (let s = 0; s < stones; s++) {
        const sx = pad + ((s + 1) / (stones + 1)) * pw;
        const sy = top + ph * (0.45 + 0.14 * Math.sin(s * 1.9));
        const rx = 28 + (d.tokens[s]?.prob || 0.2) * 26, ry = rx * 0.68;
        // Raked ripples around stone
        for (let r = 1; r <= 3; r++) {
          ctx.strokeStyle = 'rgba(87,83,78,0.42)';
          ctx.beginPath(); ctx.arc(sx, sy, rx + r * 10, 0, Math.PI * 2); ctx.stroke();
        }
        ctx.fillStyle = '#44403C'; ctx.beginPath(); ctx.arc(sx, sy, rx * 0.72, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F5F5F4'; ctx.font = '700 11px ui-monospace, monospace'; ctx.textAlign = 'center';
        ctx.fillText(d.tokens[s]?.token?.slice(0, 8) || `Opt ${s + 1}`, sx, sy + 4); ctx.textAlign = 'left';
        addHit(sx - rx, sy - rx, rx * 2, rx * 2, { kind: 'token', key: 'slider_tau', label: `Zen Stone #${s + 1}: ${d.tokens[s]?.token || ''}`, plain: `Count the stones in the sand: A_tau = ${d.aTau} serious option(s) above threshold tau.` });
      }
    },

    art_swellmark_prism(ctx, W, H, v, d) {
      ctx.fillStyle = '#070709'; ctx.fillRect(0, 0, W, H);
      const y0 = drawHeaderBanner(ctx, W, v, d, { accent: '#EC4899' });
      const cy = y0 + (H - y0) * 0.54;
      const px = W * 0.44, ps = Math.min(82, (H - y0) * 0.30);
      // Incoming pure white optical beam
      ctx.strokeStyle = '#F5F5F7'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(24, cy + 16); ctx.lineTo(px - ps * 0.42, cy); ctx.stroke();
      // Dispersed Rule-of-3 Blue | Mineral | Pink bandpass rays
      const rays = [
        { col: '#60A5FA', dy: -62, lbl: `Noise Floor tau=${d.tau.toFixed(2)}` },
        { col: '#87BCCA', dy: -16, lbl: `Swellmark Bandpass (A_tau=${d.aTau})` },
        { col: '#EC4899', dy: 34, lbl: `Quartic Peak Phi_4=${d.phi4.toFixed(3)}` },
        { col: '#34D399', dy: 76, lbl: `Safety Gate: ${d.halb.state}` },
      ];
      rays.forEach((r) => {
        ctx.strokeStyle = r.col; ctx.lineWidth = 5;
        ctx.beginPath(); ctx.moveTo(px + ps * 0.42, cy); ctx.lineTo(W - 220, cy + r.dy); ctx.stroke();
        ctx.fillStyle = r.col; ctx.font = '700 12px ui-monospace, monospace';
        ctx.fillText(r.lbl, W - 210, cy + r.dy + 4);
      });
      // Glass Prism Triangle
      ctx.fillStyle = 'rgba(255,255,255,0.08)'; ctx.strokeStyle = '#E5E7EB'; ctx.lineWidth = 2.2;
      ctx.beginPath(); ctx.moveTo(px, cy - ps); ctx.lineTo(px + ps, cy + ps * 0.78); ctx.lineTo(px - ps, cy + ps * 0.78); ctx.closePath(); ctx.fill(); ctx.stroke();
      addHit(px - ps, cy - ps, ps * 2, ps * 2, { kind: 'hit_region', key: 'variant_picker', label: 'Swellmark Optical Prism Bandpass', plain: 'Nuclide Research ||| Blue | Black | Pink optical spectrum showing live A_tau and Phi_4.' });
    },
  };

  function render2DVariant(canvas, variant, snap, tau, tSec) {
    if (!canvas || !variant) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(240, canvas.clientWidth || 640);
    const h = Math.max(200, canvas.clientHeight || 420);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext('2d');
    ctx.save();
    ctx.scale(dpr, dpr);
    resetHits();
    const d = extractViewData(snap, tau);
    const fn = RENDERERS_2D[variant.renderer] || RENDERERS_2D.traffic_light;
    fn(ctx, w, h, variant, d, tSec);
    // Subtle corner hint for right-click Explain Anything
    ctx.fillStyle = 'rgba(14,16,20,0.74)';
    rrect(ctx, w - 252, h - 26, 242, 20, 6);
    ctx.fill();
    ctx.fillStyle = '#87BCCA';
    ctx.font = '700 10px ui-monospace, monospace';
    ctx.fillText('Right-click anywhere: What is this?', w - 242, h - 13);
    ctx.restore();
  }

  // =========================================================================
  // 10 DISTINCT 3D NON-BRAIN WEBGL2 SCENE BUILDERS (Family 5: v041..v050)
  // =========================================================================
  function build3DAltScene(THREE, rendererKey, snap, tau) {
    const group = new THREE.Group();
    const clickables = [];
    const animators = [];
    const d = extractViewData(snap, tau);

    const reg = (mesh, key, label, plain) => {
      mesh.userData = { kind: 'assembly', key, label, plain };
      group.add(mesh);
      clickables.push(mesh);
      return mesh;
    };

    if (rendererKey === 'scene_layer_tower') {
      const n = 12;
      for (let i = 0; i < n; i++) {
        const f = i / (n - 1);
        const col = new THREE.Color().setHSL(0.58 - f * 0.44, 0.78, 0.54);
        const slab = new THREE.Mesh(
          new THREE.BoxGeometry(58 - Math.abs(f - 0.5) * 14, 4.4, 42),
          new THREE.MeshStandardMaterial({ color: col, roughness: 0.25, metalness: 0.3, transparent: true, opacity: 0.86 })
        );
        slab.position.set(0, -44 + f * 86, 0);
        reg(slab, 'layers', `Transformer Floor L${Math.round(f * 23)}`, `Vertical architecture floor ${i + 1} of 12 stacking Attention + MLP blocks.`);
      }
      const crown = new THREE.Mesh(
        new THREE.OctahedronGeometry(11, 0),
        new THREE.MeshStandardMaterial({ color: 0xf5d078, emissive: 0x854d0e, emissiveIntensity: 0.55 })
      );
      crown.position.set(0, 54, 0);
      reg(crown, 'lm_head', `Output Crown (A_tau=${d.aTau})`, `Final unembedding head converting top layer into ${d.aTau} viable options.`);
      animators.push((t) => { crown.rotation.y = t * 0.9; });
    } else if (rendererKey === 'scene_dna_helix') {
      const steps = 26;
      for (let i = 0; i < steps; i++) {
        const f = i / (steps - 1), y = -52 + f * 104, ang = f * Math.PI * 5, R = 24;
        const m1 = new THREE.Mesh(new THREE.SphereGeometry(3.2, 14, 12), new THREE.MeshStandardMaterial({ color: 0x60a5fa, emissive: 0x1d4ed8, emissiveIntensity: 0.5 }));
        m1.position.set(Math.cos(ang) * R, y, Math.sin(ang) * R);
        reg(m1, 'attn_hemi', `Attention Helix Node #${i + 1}`, 'Blue strand representing Attention flow across model depth.');
        const m2 = new THREE.Mesh(new THREE.SphereGeometry(3.2, 14, 12), new THREE.MeshStandardMaterial({ color: 0xec4899, emissive: 0x9d174d, emissiveIntensity: 0.5 }));
        m2.position.set(Math.cos(ang + Math.PI) * R, y, Math.sin(ang + Math.PI) * R);
        reg(m2, 'mlp_hemi', `MLP Helix Node #${i + 1}`, 'Pink strand representing SwiGLU MLP mixing across depth.');
        const rung = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, R * 2, 8), new THREE.MeshStandardMaterial({ color: 0xf5d078, emissive: 0x713f12, emissiveIntensity: 0.35 }));
        rung.position.set(0, y, 0); rung.rotation.z = Math.PI / 2; rung.rotation.y = -ang;
        group.add(rung);
      }
      animators.push((t) => { group.rotation.y = t * 0.28; });
    } else if (rendererKey === 'scene_city_3d') {
      const list = d.tokens.slice(0, 8);
      list.forEach((tk, i) => {
        const row = Math.floor(i / 4), col = i % 4;
        const h = 12 + tk.prob * 88;
        const cHex = tk.prob > d.tau ? (i === 0 ? 0xf5d078 : 0x60a5fa) : 0x475569;
        const tower = new THREE.Mesh(
          new THREE.BoxGeometry(16, h, 16),
          new THREE.MeshStandardMaterial({ color: cHex, roughness: 0.25, metalness: 0.35, emissive: cHex, emissiveIntensity: 0.25 })
        );
        tower.position.set(-36 + col * 24, -48 + h / 2, -16 + row * 32);
        reg(tower, 'lm_head', `3D Bar "${tk.token}" (${Math.round(tk.prob * 100)}%)`, `3D probability tower for candidate "${tk.token}".`);
      });
    } else if (rendererKey === 'scene_constellation_3d') {
      const core = new THREE.Mesh(new THREE.SphereGeometry(12, 24, 20), new THREE.MeshStandardMaterial({ color: 0xf5d078, emissive: 0xb45309, emissiveIntensity: 0.7 }));
      reg(core, 'lm_head', `Simplex Star (Phi_4=${d.phi4.toFixed(2)})`, 'Central star glowing with active sharpness.');
      d.models.slice(0, 10).forEach((m, i) => {
        const ang = (i / Math.max(1, Math.min(10, d.models.length))) * Math.PI * 2;
        const cHex = parseInt(String(m.accent || '#60a5fa').replace('#', ''), 16) || 0x60a5fa;
        const pl = new THREE.Mesh(new THREE.SphereGeometry(5.5, 18, 14), new THREE.MeshStandardMaterial({ color: cHex, emissive: cHex, emissiveIntensity: 0.5 }));
        pl.position.set(Math.cos(ang) * 52, Math.sin(i * 1.4) * 18, Math.sin(ang) * 52);
        pl.userData = { kind: 'model', modelId: m.id, key: 'model_beacon', label: `${m.id} (gamma_ID=${m.gamma_id_weights || 0})` };
        group.add(pl); clickables.push(pl);
      });
      animators.push((t) => { group.rotation.y = t * 0.22; });
    } else if (rendererKey === 'scene_crystal_prism') {
      const crystal = new THREE.Mesh(
        new THREE.OctahedronGeometry(38, 0),
        new THREE.MeshStandardMaterial({ color: 0x38bdf8, roughness: 0.1, metalness: 0.2, transparent: true, opacity: 0.34, wireframe: false })
      );
      reg(crystal, 'lm_head', 'Crystal Simplex Polyhedron', 'Faceted simplex crystal containing live candidate vertices.');
      const wire = new THREE.Mesh(new THREE.OctahedronGeometry(38.5, 0), new THREE.MeshBasicMaterial({ color: 0x60a5fa, wireframe: true }));
      group.add(wire);
      const inner = new THREE.Mesh(new THREE.SphereGeometry(10 + d.phi4 * 10, 20, 16), new THREE.MeshStandardMaterial({ color: 0xec4899, emissive: 0xbe185d, emissiveIntensity: 0.7 }));
      reg(inner, 'lm_head', `Quartic Core (Phi_4=${d.phi4.toFixed(3)})`, 'Inner core radius expands with quartic sharpness Phi_4.');
      animators.push((t) => { crystal.rotation.y = t * 0.35; wire.rotation.y = t * 0.35; });
    } else if (rendererKey === 'scene_gyroscope') {
      const coreCol = d.halb.state === 'C2_CONTAINED' ? 0xf43f5e : (d.halb.state === 'C1_ESCALATED' ? 0xf59e0b : 0x34d399);
      const core = new THREE.Mesh(new THREE.SphereGeometry(13, 22, 18), new THREE.MeshStandardMaterial({ color: coreCol, emissive: coreCol, emissiveIntensity: 0.55 }));
      reg(core, 'halbwachs_collar', `Halbwachs Core (${d.halb.state})`, 'Central safety state sphere inside nested layer gimbals.');
      const rings = [];
      [26, 36, 46, 56].forEach((r, i) => {
        const col = [0x60a5fa, 0xec4899, 0xf5d078, 0x22d3ee][i];
        const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 1.8, 12, 64), new THREE.MeshStandardMaterial({ color: col, metalness: 0.5, roughness: 0.2, emissive: col, emissiveIntensity: 0.35 }));
        reg(ring, 'layers', `Gyroscope Layer Gimbal #${i + 1}`, 'Rotating orbital ring encoding layer depth dynamics.');
        rings.push(ring);
      });
      animators.push((t) => {
        rings.forEach((rg, i) => { rg.rotation.x = t * (0.35 + i * 0.14); rg.rotation.y = t * (0.28 - i * 0.08); });
      });
    } else if (rendererKey === 'scene_highway_3d') {
      for (let lane = -1; lane <= 1; lane++) {
        const deck = new THREE.Mesh(new THREE.BoxGeometry(14, 2, 120), new THREE.MeshStandardMaterial({ color: lane === 0 ? 0xf5f5f7 : (lane < 0 ? 0x60a5fa : 0xec4899), roughness: 0.3 }));
        deck.position.set(lane * 20, -18, 0);
        reg(deck, lane === 0 ? 'residual_spine' : (lane < 0 ? 'attn_hemi' : 'mlp_hemi'), lane === 0 ? 'Center Residual Highway' : (lane < 0 ? 'Left Attention Lane' : 'Right MLP Lane'), 'Clean multi-lane token stream corridor.');
      }
      const cars = [];
      for (let k = 0; k < 9; k++) {
        const c = new THREE.Mesh(new THREE.BoxGeometry(6, 4, 10), new THREE.MeshStandardMaterial({ color: 0xf5d078, emissive: 0xd97706, emissiveIntensity: 0.7 }));
        c.position.set(((k % 3) - 1) * 20, -14, -55 + k * 12);
        group.add(c); cars.push(c);
      }
      animators.push((t) => { cars.forEach((c, i) => { c.position.z = -56 + ((t * 38 + i * 13) % 112); }); });
    } else if (rendererKey === 'scene_voxel_cube') {
      const N = 5, sp = 14;
      for (let x = 0; x < N; x++) for (let y = 0; y < N; y++) for (let z = 0; z < N; z++) {
        const val = 0.25 + 0.75 * ((x + y * 2 + z) / (N * 4));
        const col = val > 0.72 ? 0xec4899 : (val > 0.45 ? 0x60a5fa : 0x1e3a5f);
        const vox = new THREE.Mesh(new THREE.BoxGeometry(7.5, 7.5, 7.5), new THREE.MeshStandardMaterial({ color: col, transparent: true, opacity: 0.35 + val * 0.55 }));
        vox.position.set((x - 2) * sp, (y - 2) * sp, (z - 2) * sp);
        reg(vox, 'layers', `Tensor Voxel (${x},${y},${z})`, '3D Layer x Head x Step activation density voxel.');
      }
      animators.push((t) => { group.rotation.y = t * 0.18; });
    } else if (rendererKey === 'scene_tau_terrain') {
      // 3D probability peaks cut by glowing translucent horizontal tau lake!
      const gridN = 10, sp = 10;
      for (let r = 0; r < gridN; r++) for (let c = 0; c < gridN; c++) {
        const tk = d.tokens[(r + c) % d.tokens.length];
        const peak = (tk ? tk.prob : 0.2) * Math.exp(-(Math.pow((r - 4.5) / 3.8, 2) + Math.pow((c - 4.5) / 3.8, 2)) * 0.65);
        const h = Math.max(4, peak * 95);
        const above = peak > d.tau;
        const bar = new THREE.Mesh(new THREE.BoxGeometry(8.5, h, 8.5), new THREE.MeshStandardMaterial({ color: above ? 0xf5d078 : 0x1e3a5f, emissive: above ? 0x92400e : 0x000000, emissiveIntensity: 0.45 }));
        bar.position.set((c - 4.5) * sp, -36 + h / 2, (r - 4.5) * sp);
        reg(bar, 'slider_tau', `Terrain Peak (${above ? 'Above tau' : 'Below tau'})`, 'Peaks rising above the pink tau water plane belong to Kloster superlevel set A_tau(p).');
      }
      const lake = new THREE.Mesh(new THREE.PlaneGeometry(116, 116), new THREE.MeshBasicMaterial({ color: 0xec4899, transparent: true, opacity: 0.34, side: THREE.DoubleSide }));
      lake.rotation.x = -Math.PI / 2;
      lake.position.y = -36 + d.tau * 95;
      reg(lake, 'slider_tau', `Threshold Plane tau = ${d.tau.toFixed(2)}`, 'Drag the tau slider to raise or lower this superlevel threshold plane.');
    } else {
      // scene_radar_dome
      const dome = new THREE.Mesh(new THREE.SphereGeometry(54, 28, 18, 0, Math.PI * 2, 0, Math.PI / 2), new THREE.MeshBasicMaterial({ color: 0x38bdf8, wireframe: true, transparent: true, opacity: 0.32 }));
      dome.position.y = -34;
      reg(dome, 'halbwachs_collar', 'Holographic Telemetry Dome', 'Command dome surrounding active candidate probability pillars.');
      d.tokens.slice(0, 6).forEach((tk, i) => {
        const ang = (i / 6) * Math.PI * 2, h = 14 + tk.prob * 62;
        const col = tk.prob > d.tau ? 0xec4899 : 0x60a5fa;
        const pil = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 3.2, h, 14), new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.45 }));
        pil.position.set(Math.cos(ang) * 28, -34 + h / 2, Math.sin(ang) * 28);
        reg(pil, 'lm_head', `Dome Beam "${tk.token}" (${Math.round(tk.prob * 100)}%)`, 'Vertical beam scaled by candidate token probability.');
      });
      animators.push((t) => { dome.rotation.y = t * 0.16; });
    }

    return { group, clickables, animators };
  }

  // =========================================================================
  // UNIVERSAL RIGHT-CLICK "WHAT IS THIS?" MENU + 0-TOKEN CARD + 100-VIEW MODAL
  // =========================================================================
  function createController(hooks) {
    let catalog = null;
    let favorites = new Set();
    try {
      const savedFav = JSON.parse(localStorage.getItem('gem_tomo_fav_variants') || '[]');
      if (Array.isArray(savedFav)) savedFav.forEach((id) => favorites.add(String(id)));
    } catch (_e) {}

    let activeVariant = null;
    let galleryFilter = { family: 'all', clarity: 0, favOnly: false, query: '' };
    let currentMenuTarget = null;

    function saveFavs() {
      try { localStorage.setItem('gem_tomo_fav_variants', JSON.stringify(Array.from(favorites))); } catch (_e) {}
    }

    function getVariantById(id) {
      if (!catalog || !catalog.variants) return null;
      return catalog.variants.find((x) => x.id === id) || null;
    }

    function setCatalog(cat) {
      catalog = cat;
      let pickId = 'v031';
      try {
        const stored = localStorage.getItem('gem_tomo_active_variant');
        if (stored && getVariantById(stored)) pickId = stored;
      } catch (_e) {}
      activeVariant = getVariantById(pickId) || (cat.variants && cat.variants[30]) || (cat.variants && cat.variants[0]) || null;
      updateStageVariantPill();
    }

    function selectVariant(idOrNum, { silent = false } = {}) {
      if (!catalog || !catalog.variants) return null;
      let v = null;
      if (typeof idOrNum === 'number') {
        const n = ((idOrNum - 1 + catalog.variants.length) % catalog.variants.length) + 1;
        v = catalog.variants.find((x) => x.number === n);
      } else {
        const s = String(idOrNum || '').toLowerCase();
        v = catalog.variants.find((x) => x.id === s || x.renderer === s || x.name.toLowerCase() === s);
      }
      if (!v) return null;
      activeVariant = v;
      try { localStorage.setItem('gem_tomo_active_variant', v.id); } catch (_e) {}
      updateStageVariantPill();
      if (!silent && hooks.onVariantSelected) hooks.onVariantSelected(v);
      return v;
    }

    function stepVariant(delta) {
      if (!activeVariant || !catalog) return;
      selectVariant(activeVariant.number + delta);
    }

    function randomVariant() {
      if (!catalog || !catalog.variants.length) return;
      const idx = Math.floor(Math.random() * catalog.variants.length);
      selectVariant(catalog.variants[idx].id);
    }

    function updateStageVariantPill() {
      const btn = document.getElementById('btnVariantPicker');
      if (btn && activeVariant) {
        btn.textContent = `View #${String(activeVariant.number).padStart(2, '0')} · ${activeVariant.name} (100 \u25be)`;
        btn.title = `${activeVariant.clarity_label} - ${activeVariant.tagline}`;
      }
    }

    // ---- 100-Variant Tailored Gallery Modal ----
    function openGallery() {
      const modal = document.getElementById('variantGalleryModal');
      if (!modal) return;
      modal.classList.add('open');
      renderGallery();
      const inp = document.getElementById('variantSearchInput');
      if (inp) setTimeout(() => inp.focus(), 30);
    }
    function closeGallery() {
      const modal = document.getElementById('variantGalleryModal');
      if (modal) modal.classList.remove('open');
    }

    function renderGallery() {
      if (!catalog) return;
      const famBar = document.getElementById('variantFamilyPills');
      const grid = document.getElementById('variantCardsGrid');
      const countEl = document.getElementById('variantFilterCount');
      if (!famBar || !grid) return;

      const fams = [
        { id: 'all', short: 'All (100)' },
        { id: 'fav', short: `Starred (${favorites.size})` },
        ...catalog.families.map((f) => ({ id: f.id, short: f.short })),
      ];
      famBar.innerHTML = fams.map((f) => {
        const isAct = (f.id === 'fav' && galleryFilter.favOnly) || (!galleryFilter.favOnly && galleryFilter.family === f.id);
        return `<button type="button" class="qpill ${isAct ? 'active' : ''}" data-vfam="${f.id}">${f.short}</button>`;
      }).join('');
      famBar.querySelectorAll('[data-vfam]').forEach((b) => {
        b.addEventListener('click', () => {
          const id = b.dataset.vfam;
          if (id === 'fav') { galleryFilter.favOnly = true; galleryFilter.family = 'all'; }
          else { galleryFilter.favOnly = false; galleryFilter.family = id; }
          renderGallery();
        });
      });

      const q = galleryFilter.query.trim().toLowerCase();
      const list = catalog.variants.filter((v) => {
        if (galleryFilter.favOnly && !favorites.has(v.id)) return false;
        if (galleryFilter.family !== 'all' && v.family_id !== galleryFilter.family) return false;
        if (galleryFilter.clarity > 0 && v.clarity_level !== galleryFilter.clarity) return false;
        if (q) {
          const hay = `${v.number} ${v.id} ${v.name} ${v.family_name} ${v.tagline} ${v.plain_english} ${v.best_for}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      if (countEl) countEl.textContent = `Showing ${list.length} of ${catalog.variants.length} live telemetry views`;

      const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
      grid.innerHTML = list.map((v) => {
        const isCur = activeVariant && activeVariant.id === v.id;
        const isFav = favorites.has(v.id);
        return `
          <div class="vg-card ${isCur ? 'active' : ''}" data-vid="${v.id}" style="border-left:3px solid ${esc(v.accent)}">
            <div class="vg-top">
              <span class="vg-num">#${String(v.number).padStart(2, '0')} · L${v.clarity_level}</span>
              <span class="vg-fam">${esc(v.family_short)}</span>
              <button type="button" class="vg-star ${isFav ? 'on' : ''}" data-star="${v.id}" title="Pin to your tailored favorites">${isFav ? '\u2605' : '\u2606'}</button>
            </div>
            <div class="vg-name">${esc(v.name)}</div>
            <div class="vg-tag">${esc(v.tagline)}</div>
            <div class="vg-best">Best for: ${esc(v.best_for)}</div>
          </div>
        `;
      }).join('') || '<div class="honesty-box">No views match your search. Try "simple", "radar", "subway", "GEM", "CERN", or "helix".</div>';

      grid.querySelectorAll('.vg-card').forEach((card) => {
        card.addEventListener('click', (e) => {
          if (e.target.closest('.vg-star')) return;
          selectVariant(card.dataset.vid);
          closeGallery();
        });
        card.addEventListener('contextmenu', (e) => {
          e.preventDefault();
          e.stopPropagation();
          const v = getVariantById(card.dataset.vid);
          if (v) {
            showContextMenu(e.clientX, e.clientY, {
              kind: 'variant_card', key: v.id, variant_id: v.id,
              label: `View #${String(v.number).padStart(2, '0')}: ${v.name}`,
              plain: v.plain_english, detail: `${v.clarity_label} | ${v.family_name}`,
            });
          }
        });
      });
      grid.querySelectorAll('.vg-star').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const id = btn.dataset.star;
          if (favorites.has(id)) favorites.delete(id); else favorites.add(id);
          saveFavs();
          renderGallery();
        });
      });
    }

    // ---- Universal Right-Click "What Is This?" Context Menu ----
    function hideContextMenu() {
      const m = document.getElementById('gemCtxMenu');
      if (m) m.style.display = 'none';
    }
    function hideExplainCard() {
      const c = document.getElementById('gemExplainCard');
      if (c) c.style.display = 'none';
    }

    function showContextMenu(clientX, clientY, target) {
      const tip = document.getElementById('hoverTip');
      if (tip) tip.style.display = 'none';
      const menu = document.getElementById('gemCtxMenu');
      if (!menu) return;
      currentMenuTarget = {
        variant_id: activeVariant ? activeVariant.id : 'v031',
        ...(target || {}),
      };
      const label = currentMenuTarget.label || 'Model Tomography Element';
      const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

      const extras = [];
      if (currentMenuTarget.kind === 'model' && currentMenuTarget.model_id) {
        extras.push({ act: 'focus_model', text: `Focus 3D View on ${currentMenuTarget.model_id}` });
      }
      if (currentMenuTarget.kind === 'variant_card' && currentMenuTarget.variant_id) {
        extras.push({ act: 'switch_target_variant', text: `Switch to ${label}` });
      }
      extras.push({ act: 'open_gallery', text: 'Switch Visual Style (100 Variants Gallery...)' });
      extras.push({ act: 'simple_view', text: 'Confused? Switch to Simple Plain-English View (#01)' });

      menu.innerHTML = `
        <div class="gcm-head">WHAT IS THIS? · ${esc(label.slice(0, 44))}</div>
        <button type="button" class="gcm-item gcm-primary" data-gcm="local">What Is This? (Instant 0-Token Explanation)</button>
        <button type="button" class="gcm-item" data-gcm="main">Ask AI Agent to Explain This</button>
        <button type="button" class="gcm-item" data-gcm="btw">Quick Explain via /btw (Side Question)</button>
        <button type="button" class="gcm-item" data-gcm="prefill">Prefill "Ask About This..." in CLI</button>
        <button type="button" class="gcm-item" data-gcm="copilot">Ask Zoe 3D Co-Pilot About This</button>
        <button type="button" class="gcm-item" data-gcm="lume">Explain &amp; Read Aloud (Lume)</button>
        <div class="gcm-sep"></div>
        ${extras.map((ex) => `<button type="button" class="gcm-item" data-gcm="${ex.act}">${esc(ex.text)}</button>`).join('')}
      `;

      menu.style.display = 'block';
      const mw = menu.offsetWidth || 280;
      const mh = menu.offsetHeight || 290;
      const left = Math.max(8, Math.min(window.innerWidth - mw - 10, clientX));
      const top = Math.max(8, Math.min(window.innerHeight - mh - 10, clientY));
      menu.style.left = left + 'px';
      menu.style.top = top + 'px';

      menu.querySelectorAll('[data-gcm]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const act = btn.dataset.gcm;
          hideContextMenu();
          handleMenuAction(act, currentMenuTarget, left, top);
        });
      });
    }

    async function handleMenuAction(act, target, anchorX, anchorY) {
      if (act === 'open_gallery') { openGallery(); return; }
      if (act === 'simple_view') { selectVariant('v001'); return; }
      if (act === 'switch_target_variant' && target.variant_id) { selectVariant(target.variant_id); closeGallery(); return; }
      if (act === 'focus_model' && target.model_id && hooks.onSelectModel) { hooks.onSelectModel(target.model_id); return; }
      if (act === 'copilot' && hooks.onAskCopilot) {
        hooks.onAskCopilot(`Explain ${target.label || target.key || 'this view'}`);
        return;
      }
      if (act === 'local') {
        await showExplainCard(target, anchorX, anchorY);
        return;
      }
      if (act === 'lume') {
        const exp = await fetchLocalExplanation(target);
        const spoken = `${exp.title}. ${exp.plain_english} ${exp.live_readout}`;
        if (hooks.onUiAction) {
          await hooks.onUiAction({ action: 'speak_lume', text: spoken, target });
        }
        return;
      }
      if (act === 'main' || act === 'btw' || act === 'prefill') {
        let dispatched = false;
        if (hooks.onUiAction) {
          const res = await hooks.onUiAction({
            action: 'explain',
            mode: act,
            target,
            tau: hooks.getTau ? hooks.getTau() : 0.12,
            model: hooks.getModelId ? hooks.getModelId() : '',
          });
          dispatched = !!(res && res.sent);
        }
        // Always show a crisp non-blocking feedback toast or local card when standalone
        if (!dispatched) {
          await showExplainCard(target, anchorX, anchorY, 'Tip: Open inside GEM Workbench to dispatch directly into your AI CLI tab; showing grounded 0-token explanation here.');
        }
      }
    }

    async function fetchLocalExplanation(target) {
      try {
        const res = await fetch('/api/explain-local', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            target,
            tau: hooks.getTau ? hooks.getTau() : 0.12,
            model: hooks.getModelId ? hooks.getModelId() : '',
          }),
        });
        if (res.ok) return await res.json();
      } catch (_e) {}
      return {
        title: target.label || 'Model Tomography Element',
        plain_english: target.plain || 'Interactive telemetry element inside GEM Model Tomography Observatory.',
        live_readout: target.detail || '',
        why_it_matters: 'Right-click any element to inspect live SHA-384 grounded data or switch to a simpler view among the 100 variants.',
        technical: target.detail || '',
        source: 'src/caustic/tomography_assets/tomography_variants.js',
      };
    }

    async function showExplainCard(target, anchorX, anchorY, bannerNote = '') {
      const tip = document.getElementById('hoverTip');
      if (tip) tip.style.display = 'none';
      const card = document.getElementById('gemExplainCard');
      if (!card) return;
      const exp = await fetchLocalExplanation(target);
      const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
      card.innerHTML = `
        <div class="gec-head">
          <div>
            <span class="gec-pill">WHAT IS THIS? · 0 CLOUD TOKENS</span>
            <h4>${esc(exp.title)}</h4>
          </div>
          <button type="button" class="gec-x" id="gecCloseBtn" aria-label="Close explanation">&times;</button>
        </div>
        ${bannerNote ? `<div class="gec-note">${esc(bannerNote)}</div>` : ''}
        <div class="gec-sec"><strong>Plain English:</strong> ${esc(exp.plain_english)}</div>
        ${exp.live_readout ? `<div class="gec-live">${esc(exp.live_readout)}</div>` : ''}
        ${exp.why_it_matters ? `<div class="gec-sec"><strong>Why It Matters:</strong> ${esc(exp.why_it_matters)}</div>` : ''}
        ${exp.technical ? `<div class="gec-tech">${esc(exp.technical)}<br/><span>Source: ${esc(exp.source || '')}</span></div>` : ''}
        <div class="gec-actions">
          <button type="button" class="btn-sm" data-gec="main">Ask AI Agent -&gt;</button>
          <button type="button" class="ctl-btn" data-gec="btw">Quick /btw</button>
          <button type="button" class="ctl-btn" data-gec="prefill">Ask About...</button>
          <button type="button" class="ctl-btn" data-gec="lume">Read Aloud</button>
          <button type="button" class="ctl-btn pink" data-gec="simple_view">Simple View (#01)</button>
        </div>
      `;
      card.style.display = 'block';
      const cw = card.offsetWidth || 420;
      const ch = card.offsetHeight || 290;
      card.style.left = Math.max(12, Math.min(window.innerWidth - cw - 12, (anchorX || 80))) + 'px';
      card.style.top = Math.max(58, Math.min(window.innerHeight - ch - 12, (anchorY || 80))) + 'px';

      const closeBtn = document.getElementById('gecCloseBtn');
      if (closeBtn) closeBtn.addEventListener('click', hideExplainCard);
      card.querySelectorAll('[data-gec]').forEach((b) => {
        b.addEventListener('click', () => {
          const act = b.dataset.gec;
          hideExplainCard();
          handleMenuAction(act, target, anchorX, anchorY);
        });
      });
    }

    // Wire Gallery Modal & Dismiss listeners
    function wireUI() {
      const btnOpen = document.getElementById('btnVariantPicker');
      const btnPrev = document.getElementById('btnVarPrev');
      const btnNext = document.getElementById('btnVarNext');
      const btnSimple = document.getElementById('btnVarSimple');
      const btnRand = document.getElementById('btnVarRandom');
      const btnClose = document.getElementById('btnCloseVariantGallery');
      const searchInp = document.getElementById('variantSearchInput');
      const modal = document.getElementById('variantGalleryModal');

      if (btnOpen) btnOpen.addEventListener('click', openGallery);
      if (btnPrev) btnPrev.addEventListener('click', () => stepVariant(-1));
      if (btnNext) btnNext.addEventListener('click', () => stepVariant(+1));
      if (btnSimple) btnSimple.addEventListener('click', () => selectVariant('v001'));
      if (btnRand) btnRand.addEventListener('click', randomVariant);
      if (btnClose) btnClose.addEventListener('click', closeGallery);
      if (modal) modal.addEventListener('click', (e) => { if (e.target === modal) closeGallery(); });
      if (searchInp) searchInp.addEventListener('input', (e) => { galleryFilter.query = e.target.value; renderGallery(); });

      document.querySelectorAll('[data-vclarity]').forEach((b) => {
        b.addEventListener('click', () => {
          const lv = Number(b.dataset.vclarity || 0);
          galleryFilter.clarity = galleryFilter.clarity === lv ? 0 : lv;
          document.querySelectorAll('[data-vclarity]').forEach((x) => x.classList.toggle('active', Number(x.dataset.vclarity) === galleryFilter.clarity));
          renderGallery();
        });
      });

      document.addEventListener('click', (e) => {
        if (!e.target.closest('#gemCtxMenu')) hideContextMenu();
        if (!e.target.closest('#gemExplainCard') && !e.target.closest('#gemCtxMenu')) hideExplainCard();
      });
      window.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { hideContextMenu(); hideExplainCard(); closeGallery(); }
      });
    }

    return {
      setCatalog,
      getActiveVariant: () => activeVariant,
      getCatalog: () => catalog,
      selectVariant,
      stepVariant,
      randomVariant,
      openGallery,
      closeGallery,
      showContextMenu,
      hideContextMenu,
      showExplainCard,
      hideExplainCard,
      wireUI,
    };
  }

  window.__TOMOGRAPHY_VARIANTS = {
    RENDERERS_2D,
    render2DVariant,
    findHitAt,
    build3DAltScene,
    createController,
  };
})();
