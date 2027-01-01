"""GEM-N VTG v5.0 Authentic F-35 Gen-III HMDS + 4D Spacetime Light-Cone HUD Renderer.

Pure PyCairo vector HUD overlay designed to MIL-STD-1787 / F-35 Gen-III Helmet-Mounted
Display System (HMDS) optical conventions:
  - Collimated emerald-phosphor (#24FF8A) primary symbology with crisp dark drop-contrast
    so every line remains readable over bright accretion disks, nebulae, or sunlit clouds
  - Waterline boresight, roll-stabilized Flight Path Marker (FPM / velocity vector),
    MIL-STD-1787 pitch ladder (solid climb bars, dashed dive rungs with horizon bend),
    AoA E-bracket & energy acceleration carat
  - Left Airspeed / Orbital Speed / Relativistic beta (v/c) tape + live 3-axis G-meter
    (+Gz, G-MAX, Gx, Gy) & physiological G-LOC / 9G limiter annunciators
  - Right Altitude / Radar Altimeter (RADALT) / r/R_s / Cosmic Distance tape + V/S cue
    + STOVL vector-nozzle & landing gear status
  - Top Heading Compass Tape + 4D Spacetime Dual-Clock Bar (Ship Proper Clock tau vs
    Earth Coordinate Clock t, total dilation d_tau/dt, Cosmic Epoch Gyr, Redshift z,
    Minkowski/Kerr causal class ds^2)
  - 3D Projected Conic Orbital Flight Path ribbon (Keplerian ellipse/hyperbola spline,
    AP/PE beacons, PROGRADE/RETROGRADE/NORMAL/TARGET nav cues, Hohmann delta-V card)
  - 360-deg DAS (Distributed Aperture System) see-through target & cosmic landmark cues
  - Live Bottom-Left 4D Minkowski Light-Cone & Worldline MFD showing live 45-deg light cone,
    tilted ship worldline, and causal light-cone inversion across black hole horizons

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from typing import Any, Mapping


def draw_f35_hmds_hud(
    cr: Any,
    w: int,
    h: int,
    *,
    cam_mode: int,
    state: Mapping[str, Any],
    gpu_info: Mapping[str, Any],
    spacetime_info: Mapping[str, Any] | None = None,
    turbulence_info: Mapping[str, Any] | None = None,
    black_hole_info: Mapping[str, Any] | None = None,
    landing_info: Mapping[str, Any] | None = None,
    universe_info: Mapping[str, Any] | None = None,
    universe_beacons: list[Mapping[str, Any]] | None = None,
    station_info: Mapping[str, Any] | None = None,
    hangout_info: Mapping[str, Any] | None = None,
    hangout_tags: list[Mapping[str, Any]] | None = None,
    comms_info: Mapping[str, Any] | None = None,
    copilot_info: Mapping[str, Any] | None = None,
    fleet_info: Mapping[str, Any] | None = None,
    tactical_info: Mapping[str, Any] | None = None,
    tactical_overlay: Mapping[str, Any] | None = None,
    unified_info: Mapping[str, Any] | None = None,
    vr_info: Mapping[str, Any] | None = None,
    dogfight_info: Mapping[str, Any] | None = None,
    dogfight_overlay: Mapping[str, Any] | None = None,
    nasa_info: Mapping[str, Any] | None = None,
    docking_info: Mapping[str, Any] | None = None,
    formation_info: Mapping[str, Any] | None = None,
    porkchop_info: Mapping[str, Any] | None = None,
    mp_info: Mapping[str, Any] | None = None,
    mp_tags: list[Mapping[str, Any]] | None = None,
    canyon_info: Mapping[str, Any] | None = None,
    minimal_hud: bool = False,
    phone_info: Mapping[str, Any] | None = None,
    phone_qr_matrix: list[list[bool]] | None = None,
    show_phone_qr: bool = False,
    solar_info: Mapping[str, Any] | None = None,
    solar_markers: Mapping[str, Any] | None = None,
    flight_path_info: Mapping[str, Any] | None = None,
    show_flight_path: bool = True,
    f35_chase_view: bool = True,
    audio_on: bool = False,
    hud_theme: str = "obsidian",
    sr71_info: Mapping[str, Any] | None = None,
    sixdof_info: Mapping[str, Any] | None = None,
    open_world_info: Mapping[str, Any] | None = None,
) -> None:
    """Render Obsidian Optical Studio or MIL-STD F-35 Gen-III HMDS + 4D Spacetime HUD via PyCairo."""
    if w < 360 or h < 220:
        return

    import cairo

    cr.save()
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    flt_pre = dict(fleet_info or {})
    sr71_d = dict(sr71_info or {})
    sixdof_d = dict(sixdof_info or {})
    ow_d = dict(open_world_info or {})
    is_sr71 = bool(sr71_info) or str(flt_pre.get("id") or "").strip().lower() == "sr71" or str(flt_pre.get("short_name") or "").strip().lower() in ("sr-71", "sr-71a", "sr71")
    is_obsidian = True if is_sr71 else (str(hud_theme or "obsidian").strip().lower() != "f35")

    # Palette: Nuclide Research ||| Obsidian Optical Studio (default) vs Classic MIL-STD F-35 Emerald
    if is_obsidian:
        HMDS   = (0.945, 0.957, 0.976)  # #F1F4F9 Crisp Optical Silver-White primary symbology
        HMDS_D = (0.557, 0.588, 0.643)  # #8E96A4 Muted Studio Slate
        CYAN   = (0.376, 0.647, 0.980)  # #60A5FA Nuclide Optical Blue
        AMBER  = (0.992, 0.839, 0.388)  # #FDD663 Measured Gold Caution
        ROSE   = (0.957, 0.447, 0.714)  # #F472B6 Nuclide Optical Pink
        SAGE   = (0.506, 0.788, 0.584)  # #81C995 Verified Live Status Green
        FROST  = (1.000, 1.000, 1.000)  # #FFFFFF Pure Studio White
        GLASS  = (0.043, 0.043, 0.051) if is_sr71 else (0.039, 0.051, 0.078)  # #0B0B0D Obsidian Optical Studio
        GLASS_INSET = (0.063, 0.067, 0.090) if is_sr71 else (0.059, 0.075, 0.118)  # #101117 Inset Dark Panel
        RIM_COL = (1.000, 1.000, 1.000)
        RIM_ALPHA = 0.15
        SANS_FONT = "Noto Sans"
        MONO_FONT = "JetBrainsMono Nerd Font"
    else:
        HMDS   = (0.141, 1.000, 0.541)  # #24FF8A Emerald HMDS phosphor
        HMDS_D = (0.060, 0.620, 0.340)  # Dimmer phosphor for secondary ticks
        CYAN   = (0.220, 0.800, 0.990)  # #38CCFD Orbital / Spacetime / Prograde
        AMBER  = (1.000, 0.760, 0.160)  # #FFC229 Caution / Locked Target / Hohmann
        ROSE   = (1.000, 0.340, 0.440)  # #FF5770 Master Warning / G-LOC / Singularity
        SAGE   = (0.141, 1.000, 0.541)
        FROST  = (0.920, 0.985, 0.955)  # Crisp phosphor-tinted white
        GLASS  = (0.018, 0.045, 0.042)  # Low-glare translucent dark visor backing
        GLASS_INSET = (0.012, 0.032, 0.032)
        RIM_COL = HMDS
        RIM_ALPHA = 0.48
        SANS_FONT = "monospace"
        MONO_FONT = "monospace"

    TRIAD_BLUE = (0.231, 0.510, 0.965)  # #3B82F6
    TRIAD_WHITE = (0.898, 0.906, 0.922) # #E5E7EB
    TRIAD_PINK = (0.925, 0.282, 0.600)  # #EC4899

    st = dict(spacetime_info or {})
    tb = dict(turbulence_info or {})
    bh = dict(black_hole_info or {})
    ld = dict(landing_info or {})
    un = dict(universe_info or {})
    stn = dict(station_info or {})
    hng = dict(hangout_info or {})
    cm = dict(comms_info or {})
    cop = dict(copilot_info or {})
    flt = dict(fleet_info or {})
    tac = dict(tactical_info or {})
    tov = dict(tactical_overlay or {})
    so = dict(solar_info or {})
    fp = dict(flight_path_info or {})
    sm = dict(solar_markers or {})

    is_mig41 = False if is_sr71 else bool(flt.get("is_mig41", False))
    is_russian_hud = False if is_sr71 else (str(flt.get("hud_profile") or "western") == "russian_pak_dp")
    helmet_visor_on = bool(flt.get("helmet_visor_on", False))
    ac_short = str(flt.get("short_name") or ("SR-71A" if is_sr71 else "F-35X"))
    ac_name = str(flt.get("name") or ("Lockheed SR-71A Blackbird" if is_sr71 else "F-35X Void Lightning"))
    ac_gen = str(flt.get("generation") or ("Mach 3.2 Recon" if is_sr71 else "Gen 5+"))
    ac_helmet = str(flt.get("helmet_code") or ("S1030 PRESSURE SUIT" if is_sr71 else "GEN-III HMDS"))

    # Russian PAK-DP / MiG-41 signature HUD accent override (emerald-cyan-amber hypersonic interceptor optics)
    if is_russian_hud and is_obsidian:
        HMDS = (0.196, 0.965, 0.620) if is_mig41 else (0.280, 0.945, 0.680)
        CYAN = (0.220, 0.851, 1.000)
        AMBER = (1.000, 0.682, 0.180)

    cx = w * 0.5
    cy = h * 0.5

    # Active mode kinematics
    if cam_mode == 10 and ld:
        pitch = float(ld.get("pitch", 0.0))
        roll = float(ld.get("roll", 0.0))
        yaw = float(ld.get("yaw", 0.0))
    elif cam_mode == 11 and un:
        pitch = float(un.get("cam_pitch", 0.0))
        roll = float(un.get("cam_roll", 0.0))
        yaw = float(un.get("cam_yaw", 0.0))
    elif cam_mode == 9 and bh:
        pitch = float(bh.get("orbit_el", 0.2))
        roll = float(tb.get("buffet_roll", 0.0)) * 4.0
        yaw = float(bh.get("orbit_az", 0.0))
    elif cam_mode == 12 and stn:
        pitch = float(stn.get("orbit_el", 0.14))
        roll = float(tb.get("buffet_roll", 0.0)) * 2.0
        yaw = float(stn.get("orbit_az", 0.0))
    else:
        pitch = float(state.get("pitch", 0.0))
        roll = float(state.get("roll", 0.0))
        yaw = float(state.get("yaw", 0.0))

    # Subtle live space-turbulence visor inertia jitter
    j_x = float(tb.get("buffet_yaw", 0.0)) * 220.0
    j_y = float(tb.get("buffet_pitch", 0.0)) * 220.0
    hdg_deg = (math.degrees(yaw) % 360.0 + 360.0) % 360.0

    font_state: list[Any] = [None, -1.0, None]

    def _rounded_rect(x: float, y: float, rw: float, rh: float, r: float = 10.0) -> None:
        r = min(r, rw * 0.5, rh * 0.5)
        cr.new_sub_path()
        cr.arc(x + rw - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + rw - r, y + rh - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + rh - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def _draw_obsidian_panel(
        x: float,
        y: float,
        rw: float,
        rh: float,
        r: float = 11.0,
        alpha: float = 0.80,
        triad_top: bool = False,
        accent_border: tuple[float, float, float] | None = None,
        border_alpha: float | None = None,
    ) -> None:
        _rounded_rect(x, y, rw, rh, r)
        cr.set_source_rgba(GLASS[0], GLASS[1], GLASS[2], alpha)
        cr.fill_preserve()
        if is_obsidian and triad_top:
            cr.save()
            cr.clip()
            grad = cairo.LinearGradient(x, y, x + rw, y)
            grad.add_color_stop_rgba(0.00, 0.114, 0.306, 0.847, 0.96)
            grad.add_color_stop_rgba(0.28, 0.376, 0.647, 0.980, 0.96)
            grad.add_color_stop_rgba(0.50, 0.898, 0.906, 0.922, 0.62)
            grad.add_color_stop_rgba(0.72, 0.957, 0.447, 0.714, 0.96)
            grad.add_color_stop_rgba(1.00, 0.925, 0.282, 0.600, 0.96)
            cr.set_source(grad)
            cr.rectangle(x, y, rw, 2.2)
            cr.fill()
            cr.restore()
            _rounded_rect(x, y, rw, rh, r)
        bc = accent_border if accent_border is not None else RIM_COL
        ba = border_alpha if border_alpha is not None else RIM_ALPHA
        cr.set_source_rgba(bc[0], bc[1], bc[2], ba)
        cr.set_line_width(1.0 if is_obsidian else 1.15)
        cr.stroke()

    def _draw_triad_rule(x: float, y: float, seg_w: float = 14.0, gap: float = 4.0) -> None:
        if not is_obsidian:
            return
        for idx, tc in enumerate((TRIAD_BLUE, TRIAD_WHITE, TRIAD_PINK)):
            cr.set_source_rgba(tc[0], tc[1], tc[2], 0.92)
            cr.rectangle(x + idx * (seg_w + gap), y, seg_w, 2.0)
            cr.fill()

    def _txt(
        x: float,
        y: float,
        text: str,
        size: float = 11.5,
        col: tuple[float, float, float] = HMDS,
        alpha: float = 0.96,
        bold: bool = False,
        align: str = "left",
        sans: bool = False,
    ) -> None:
        fam = (SANS_FONT if sans else MONO_FONT) if is_obsidian else "monospace"
        if font_state[0] is not bold or font_state[2] != fam:
            cr.select_font_face(
                fam,
                cairo.FONT_SLANT_NORMAL,
                cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
            )
            font_state[0] = bold
            font_state[2] = fam
        if font_state[1] != size:
            cr.set_font_size(size)
            font_state[1] = size
        tx = x
        if align != "left":
            ext = cr.text_extents(text)
            tx = x - (ext.width * 0.5 if align == "center" else ext.width)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.72 * alpha)
        cr.move_to(tx + 0.8, y + 0.9)
        cr.show_text(text)
        cr.set_source_rgba(col[0], col[1], col[2], alpha)
        cr.move_to(tx, y)
        cr.show_text(text)
        cr.new_path()

    def _stroke_glow(col: tuple[float, float, float], lw: float = 1.6, alpha: float = 0.95) -> None:
        cr.set_source_rgba(0.008, 0.012, 0.022, 0.56 * alpha)
        cr.set_line_width(lw + 1.6)
        cr.stroke_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], alpha)
        cr.set_line_width(lw)
        cr.stroke()

    def _draw_comms_feed(x0: float, y0: float, box_w: float) -> float:
        if not cm:
            return y0
        msgs = list(cm.get("messages") or [])[-4:]
        rec = bool(cm.get("mic_recording"))
        trans = bool(cm.get("mic_transcribing"))
        think = bool(cm.get("ai_thinking"))
        spk = str(cm.get("speaking_companion") or "")
        vlvl = float(cm.get("voice_level", 0.0))
        tts_on = bool(cm.get("voice_tts_enabled", True))
        ch_name = str(cm.get("channel_name") or "Antigravity")
        ch_cs = str(cm.get("channel_callsign") or "AG-2").upper()

        rendered_rows: list[tuple[tuple[float, float, float], list[str]]] = []
        max_chars = max(30, int((box_w - 28.0) / 5.5))
        for m in msgs:
            cs = str(m.get("callsign") or "MSG")[:8]
            via = str(m.get("via") or "text")
            tag = f"{cs}{'*' if via == 'voice' else ('@' if via == 'phone' else '')}"
            rgb_raw = m.get("accent_rgb") or [0.376, 0.647, 0.980]
            col_m = (float(rgb_raw[0]), float(rgb_raw[1]), float(rgb_raw[2]))
            if is_obsidian and cs == "LEAD-1":
                col_m = FROST
            words = str(m.get("text") or "").split()
            lines: list[str] = []
            cur = f"{tag} · "
            for w_tok in words:
                if len(cur) + len(w_tok) + 1 <= max_chars:
                    cur = (cur + " " + w_tok) if cur.strip() else (cur + w_tok)
                else:
                    lines.append(cur.strip())
                    cur = "  " + w_tok
                    if len(lines) >= 2:
                        break
            if len(lines) < 2 and cur.strip():
                lines.append(cur.strip())
            if len(lines) == 2 and len(words) > 12 and not lines[1].endswith((".", "!", "?")):
                lines[1] = lines[1][: max_chars - 3].rstrip() + "..."
            rendered_rows.append((col_m, lines))

        total_lines = sum(len(r[1]) for r in rendered_rows)
        box_h = 34.0 + max(1, total_lines) * 13.6 + 10.0
        border_c = ROSE if rec else (CYAN if spk else RIM_COL)
        _draw_obsidian_panel(
            x0,
            y0,
            box_w,
            box_h,
            r=12.0,
            alpha=0.82 if is_obsidian else 0.74,
            triad_top=True,
            accent_border=border_c,
            border_alpha=0.62 if (rec or spk) else (0.15 if is_obsidian else 0.44),
        )

        _txt(x0 + 12.0, y0 + 19.0, f"Comms · {ch_name} ({ch_cs})" if is_obsidian else f"COMMS · {ch_name.upper()} ({ch_cs})", 9.0, FROST if is_obsidian else CYAN, 0.98, bold=True, sans=True)
        if rec:
            badge = f"REC {float(cm.get('mic_seconds', 0.0)):.1f}s · Y TO SEND"
            b_col = ROSE
        elif trans:
            badge = "WHISPER ASR..."
            b_col = AMBER
        elif spk:
            badge = f"SPEAKING · {spk.upper()}"
            b_col = CYAN if is_obsidian else HMDS
        elif think:
            badge = "COMPOSING..."
            b_col = AMBER
        else:
            badge = f"VOICE {'ON' if tts_on else 'MUTE'} · Y MIC"
            b_col = SAGE if tts_on else HMDS_D
        _txt(x0 + box_w - 12.0, y0 + 18.5, badge, 7.8, b_col, 0.96, bold=True, align="right")

        if rec or spk:
            bx = x0 + box_w - 148.0
            for bi in range(5):
                amp = 3.0 + 7.5 * abs(math.sin(float(state.get("sim_time", 0.0)) * 9.0 + bi * 1.15)) * max(0.35, vlvl)
                cr.set_source_rgba(b_col[0], b_col[1], b_col[2], 0.92)
                cr.rectangle(bx + bi * 4.2, y0 + 18.0 - amp, 2.4, amp)
                cr.fill()

        # Subtle header divider
        if is_obsidian:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
            cr.set_line_width(1.0)
            cr.move_to(x0 + 10.0, y0 + 25.5)
            cr.line_to(x0 + box_w - 10.0, y0 + 25.5)
            cr.stroke()

        yy = y0 + 38.0
        for col_m, lines in rendered_rows:
            for li, ln in enumerate(lines):
                _txt(x0 + 12.0, yy, ln, 8.2, col_m if li == 0 else (0.80, 0.83, 0.88), 0.96 if li == 0 else 0.88, bold=(li == 0))
                yy += 13.4
        return y0 + box_h

    def _draw_open_world_card(x0: float, y0: float, box_w: float, *, max_y_bottom: float) -> float:
        if not ow_d:
            return y0
        box_h = 132.0
        if y0 + box_h > max_y_bottom:
            return y0
        ab = dict(ow_d.get("active_body") or {})
        col_d = dict(ow_d.get("active_colony") or ow_d.get("colony") or {})
        ls = dict(col_d.get("life_support") or ow_d.get("life_support") or {})
        eva_d = dict(ow_d.get("eva") or {}) if isinstance(ow_d.get("eva"), Mapping) else {}

        b_name = str(ab.get("name") or ow_d.get("body_name") or "Earth KEDW")[:26]
        g_s = float(ab.get("g_surf_m_s2") or ow_d.get("g_surf_m_s2") or 9.80665)
        tmp_k = float(ab.get("temp_k") or ow_d.get("temp_k") or 288.15)
        atmo = str(ab.get("atmo_desc") or ow_d.get("atmo_desc") or "N2/O2")[:18]

        tier = str(col_d.get("tier") or ow_d.get("colony_tier") or "UNCLAIMED").upper()
        hab = float(col_d.get("habitability_score") or ow_d.get("habitability_score") or 0.0)
        pop_cap = int(col_d.get("population_cap") or ow_d.get("population_cap") or 0)
        o2_m = float(ls.get("o2_margin", 0.0))
        pwr_m = float(ls.get("power_margin_kw", 0.0))
        h2o_m = float(ls.get("water_margin_l", 0.0))
        rad_p = float(ls.get("rad_shield_pct", 0.0))
        on_foot = bool(eva_d.get("on_foot", ow_d.get("on_foot", cam_mode == 13)))
        n_foot = int(ow_d.get("on_foot_count", 0))
        n_flt = int(ow_d.get("in_flight_count", 0))
        n_col = int(ow_d.get("colony_count", 0))
        cue_s = str(
            ow_d.get("eva_cue")
            or ow_d.get("action_cue")
            or (f"[E] BOARD {ac_short}" if on_foot else f"[E] DISEMBARK {ac_short}")
        )[:34]

        t_col = SAGE if tier in ("HABITAT CITY", "STARPORT", "INTERSTELLAR CAPITAL") else (CYAN if tier != "UNCLAIMED" else HMDS_D)
        _draw_obsidian_panel(x0, y0, box_w, box_h, r=11.0, alpha=0.84, triad_top=True, accent_border=CYAN if on_foot else RIM_COL, border_alpha=0.52 if on_foot else 0.22)
        _txt(x0 + 12.0, y0 + 17.0, "GALACTIC DIRECTORY · OPEN WORLD", 7.8, CYAN, 0.98, bold=True, sans=True)
        _txt(x0 + box_w - 12.0, y0 + 17.0, f"{n_col} COL", 7.2, AMBER, 0.94, bold=True, align="right")
        _txt(x0 + 12.0, y0 + 34.0, f"{b_name} · {g_s:.2f}m/s2 · {tmp_k:.0f}K", 8.2, FROST, 0.98, bold=True)
        _txt(x0 + 12.0, y0 + 49.0, f"ATMO : {atmo} · PILOTS {n_foot} EVA / {n_flt} FLT", 7.2, HMDS, 0.92)
        _txt(x0 + 12.0, y0 + 64.0, f"COLONY: {tier} · HAB {hab:.0f}% · POP {pop_cap}", 7.3, t_col, 0.96, bold=True)

        # Compact 4-bar life-support strip (O2 / PWR / H2O / RAD)
        bars = (
            ("O2", max(0.0, min(1.0, (o2_m + 10.0) / 50.0)), CYAN),
            ("PWR", max(0.0, min(1.0, (pwr_m + 20.0) / 140.0)), AMBER),
            ("H2O", max(0.0, min(1.0, (h2o_m + 10.0) / 60.0)), SAGE),
            ("RAD", max(0.0, min(1.0, rad_p / 100.0)), ROSE),
        )
        bw = (box_w - 36.0) / 4.0
        by = y0 + 73.0
        for bi, (blbl, bfrac, bcol) in enumerate(bars):
            bx = x0 + 12.0 + bi * (bw + 4.0)
            _txt(bx, by + 8.0, blbl, 6.4, bcol, 0.92, bold=True)
            cr.set_source_rgba(0.12, 0.15, 0.22, 0.90)
            cr.rectangle(bx, by + 11.0, bw, 4.0)
            cr.fill()
            cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.94)
            cr.rectangle(bx, by + 11.0, bw * bfrac, 4.0)
            cr.fill()

        _txt(x0 + 12.0, y0 + 105.0, cue_s, 7.6, ROSE if on_foot else CYAN, 0.98, bold=True)
        _txt(x0 + 12.0, y0 + 121.0, "/goto <body|star> · /colonize · /meet · /exit", 6.8, HMDS_D, 0.88)
        return y0 + box_h

    # ==================================================================
    # MODE 13 SPECIALIZED IMMERSIVE WALKABLE HANGOUT VISOR OVERLAY
    # ==================================================================
    if cam_mode == 13 and hng:
        sname = str(hng.get("site_name") or "TRAPPIST-1 e · Twilight Observatory Promenade")
        persp = "3P Camera" if hng.get("third_person", True) else "1P Visor"
        em_s = str(hng.get("emote") or "idle").capitalize()
        top_txt = f"{sname}   ·   {float(hng.get('g_earth', 0.93)):.2f}g   ·   {persp}   ·   {em_s}"
        top_w = min(w - 40.0, max(520.0, len(top_txt) * 6.4 + 44.0))
        top_x = cx - top_w * 0.5
        _draw_obsidian_panel(top_x, 14.0, top_w, 36.0, r=18.0, alpha=0.80, triad_top=True)
        _txt(cx, 35.5, top_txt, 9.6, FROST, 0.98, bold=True, align="center", sans=True)

        # Anti-overlap layout for 3D floating companion / ship / lounge tags
        tag_items: list[dict[str, Any]] = []
        for tg in list(hangout_tags or []):
            sx = float(tg.get("sx", -100.0))
            sy = float(tg.get("sy", -100.0))
            if sx < 44.0 or sx > w - 44.0 or sy < 62.0 or sy > h - 86.0:
                continue
            lbl = str(tg.get("label") or "")
            if lbl == "F-35X VOID LIGHTNING" and flt:
                lbl = ac_name.upper()
            sub = str(tg.get("sublabel") or "")
            pill_w = max(118.0, max(len(lbl), len(sub)) * 6.5 + 28.0)
            tag_items.append({
                "tg": tg,
                "ax": sx,
                "ay": sy,
                "px": sx,
                "py": sy - 40.0,
                "pw": pill_w,
                "ph": 32.0,
            })
        tag_items.sort(key=lambda it: it["px"])
        for _pass in range(6):
            for i in range(len(tag_items) - 1):
                a = tag_items[i]
                b = tag_items[i + 1]
                min_dx = (a["pw"] + b["pw"]) * 0.5 + 14.0
                if abs(a["py"] - b["py"]) < 38.0 and (b["px"] - a["px"]) < min_dx:
                    push = (min_dx - (b["px"] - a["px"])) * 0.52
                    a["px"] = max(a["pw"] * 0.5 + 18.0, a["px"] - push)
                    b["px"] = min(w - b["pw"] * 0.5 - 18.0, b["px"] + push)

        for it in tag_items:
            tg = it["tg"]
            sx, sy = it["px"], it["py"]
            ax, ay = it["ax"], it["ay"]
            pill_w, pill_h = it["pw"], it["ph"]
            acc = tg.get("accent_rgb") or [0.376, 0.647, 0.980]
            tcol = (float(acc[0]), float(acc[1]), float(acc[2]))
            lbl = str(tg.get("label") or "")
            if lbl == "F-35X VOID LIGHTNING" and flt:
                lbl = ac_name.upper()
            sub = str(tg.get("sublabel") or "")
            is_spk = bool(tg.get("speaking"))
            px = sx - pill_w * 0.5
            py = sy

            # Sleek thin vertical optical anchor stem down to 3D head position
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.72 if is_spk else 0.36)
            cr.set_line_width(1.1)
            cr.move_to(sx, py + pill_h)
            cr.line_to(ax, ay + 2.0)
            cr.stroke()
            cr.new_sub_path()
            cr.arc(ax, ay + 2.0, 2.3, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.92)
            cr.fill()

            _draw_obsidian_panel(
                px,
                py,
                pill_w,
                pill_h,
                r=10.0,
                alpha=0.84 if is_spk else 0.70,
                triad_top=is_spk,
                accent_border=tcol if is_spk else RIM_COL,
                border_alpha=0.86 if is_spk else (0.18 if is_obsidian else 0.55),
            )
            _txt(sx, py + 13.5, lbl, 8.6, tcol if is_spk else FROST, 0.98, bold=True, align="center", sans=True)
            _txt(sx, py + 26.0, sub, 7.6, CYAN if is_spk else HMDS_D, 0.95, bold=is_spk, align="center")

        _draw_comms_feed(18.0, 62.0, min(392.0, w * 0.33))
        if ow_d and w >= 720:
            ow_w13 = min(334.0, max(256.0, w * 0.24))
            _draw_open_world_card(w - ow_w13 - 18.0, 62.0, ow_w13, max_y_bottom=h - 102.0)

        prompt = str(hng.get("interact_prompt") or "WASD Walk  ·  Space Jump  ·  E Interact  ·  Tab GEM-N Studio")
        max_pr_w = max(240.0, w - 650.0) if w >= 980 else max(220.0, w - 340.0)
        pr_w = min(max_pr_w, max(280.0, len(prompt) * 5.6 + 38.0))
        pr_x = (cx - pr_w * 0.5) if w >= 980 else 18.0
        _draw_obsidian_panel(pr_x, h - 50.0, pr_w, 30.0, r=15.0, alpha=0.82, triad_top=False, accent_border=CYAN if "[E]" in prompt else RIM_COL, border_alpha=0.45 if "[E]" in prompt else 0.16)
        _txt(pr_x + pr_w * 0.5, h - 31.5, prompt[: int(max(24, (pr_w - 24) / 5.7))], 8.5, FROST, 0.98, bold=True, align="center", sans=True)

        fbo_w = int(gpu_info.get("draw_w") or gpu_info.get("fbo_w", w))
        fbo_h = int(gpu_info.get("draw_h") or gpu_info.get("fbo_h", h))
        fps = float(gpu_info.get("fps", 0.0))
        ms = float(gpu_info.get("frame_ms", 0.0))
        cw = 292.0
        ch = 78.0
        bx_r = w - cw - 18.0
        by_r = h - ch - 14.0
        _draw_obsidian_panel(bx_r, by_r, cw, ch, r=12.0, alpha=0.80, triad_top=True)
        _txt(bx_r + 12.0, by_r + 20.0, "Nuclide Research", 9.0, FROST, 0.98, bold=True, sans=True)
        _txt(bx_r + 113.0, by_r + 20.0, "|", 9.2, TRIAD_BLUE, 0.98, bold=True)
        _txt(bx_r + 119.0, by_r + 20.0, "|", 9.2, TRIAD_WHITE, 0.98, bold=True)
        _txt(bx_r + 125.0, by_r + 20.0, "|", 9.2, TRIAD_PINK, 0.98, bold=True)
        _txt(bx_r + cw - 12.0, by_r + 20.0, "VTG v7.0", 8.2, HMDS_D, 0.92, bold=True, align="right")
        _txt(bx_r + 12.0, by_r + 38.0, f"HDR32F {fbo_w}x{fbo_h}  ·  {fps:04.1f} FPS ({ms:04.1f}ms)", 8.3, CYAN, 0.96, bold=True)
        _txt(bx_r + 12.0, by_r + 54.0, f"FLEET: {ac_short} ({ac_gen}) · F9/F10 Jet · Tab Studio", 7.6, HMDS_D, 0.92)
        _txt(bx_r + 12.0, by_r + 68.0, f"Enter Chat · Y Voice · F Board {ac_short}", 7.6, FROST, 0.94, bold=True)

        cr.restore()
        return

    # ------------------------------------------------------------------
    # 1. 3D Projected Conic Orbital Flight Path Ribbon (Solar Travel Mode 8)
    # ------------------------------------------------------------------
    if cam_mode == 8 and show_flight_path and fp:
        segs = list(fp.get("segments") or [])
        for seg in segs:
            if len(seg) < 2:
                continue
            cr.move_to(float(seg[0][0]), float(seg[0][1]))
            for px_p, py_p in seg[1:]:
                cr.line_to(float(px_p), float(py_p))
            _stroke_glow(CYAN, lw=1.65, alpha=0.72)

        # Apoapsis (AP) and Periapsis (PE) diamond beacons
        for tag, key_xy, alt_k, col_b in (
            ("PE", "pe_2d", "periapsis_alt_km", HMDS),
            ("AP", "ap_2d", "apoapsis_alt_km", AMBER),
        ):
            pt = fp.get(key_xy)
            if pt is not None:
                bx, by = float(pt[0]), float(pt[1])
                if 50.0 < bx < w - 50.0 and 78.0 < by < h - 185.0:
                    cr.move_to(bx, by - 7.0)
                    cr.line_to(bx + 7.0, by)
                    cr.line_to(bx, by + 7.0)
                    cr.line_to(bx - 7.0, by)
                    cr.close_path()
                    _stroke_glow(col_b, lw=1.4, alpha=0.92)
                    alt_v = float(fp.get(alt_k, 0.0))
                    alt_s = f"{alt_v / 1e6:.2f}M" if abs(alt_v) >= 1e5 else f"{alt_v:,.0f}km"
                    _txt(bx + 10.0, by + 3.5, f"{tag} {alt_s}", 8.5, col_b, 0.94, bold=True)

        # Prograde (circle + 3 wings) & Retrograde (circle + X) orbital flight-director markers
        pro = fp.get("prograde_2d")
        if pro is not None and bool(pro[2]):
            px_d, py_d = float(pro[0]), float(pro[1])
            if 65.0 < px_d < w - 65.0 and 82.0 < py_d < h - 185.0:
                cr.new_sub_path()
                cr.arc(px_d, py_d, 7.0, 0.0, 2.0 * math.pi)
                cr.move_to(px_d - 13.0, py_d)
                cr.line_to(px_d - 7.0, py_d)
                cr.move_to(px_d + 7.0, py_d)
                cr.line_to(px_d + 13.0, py_d)
                cr.move_to(px_d, py_d - 12.0)
                cr.line_to(px_d, py_d - 7.0)
                _stroke_glow(HMDS, lw=1.5, alpha=0.90)
                _txt(px_d + 15.0, py_d + 3.5, "PRO", 8.0, HMDS, 0.92, bold=True)

        ret = fp.get("retrograde_2d")
        if ret is not None and bool(ret[2]):
            rx_d, ry_d = float(ret[0]), float(ret[1])
            if 65.0 < rx_d < w - 65.0 and 82.0 < ry_d < h - 185.0:
                cr.new_sub_path()
                cr.arc(rx_d, ry_d, 6.5, 0.0, 2.0 * math.pi)
                cr.move_to(rx_d - 5.0, ry_d - 5.0)
                cr.line_to(rx_d + 5.0, ry_d + 5.0)
                cr.move_to(rx_d + 5.0, ry_d - 5.0)
                cr.line_to(rx_d - 5.0, ry_d + 5.0)
                _stroke_glow(AMBER, lw=1.3, alpha=0.82)
                _txt(rx_d + 11.0, ry_d + 3.5, "RET", 8.0, AMBER, 0.88, bold=True)

    # ------------------------------------------------------------------
    # 2. 360-Deg DAS Target & Cosmic Landmark Diamond Cues
    # ------------------------------------------------------------------
    if cam_mode == 8 and sm:
        placed_s: list[tuple[float, float]] = []
        for bm in list(sm.get("bodies") or []):
            bx_s, by_s = float(bm["x"]), float(bm["y"])
            if not (55.0 < bx_s < (w - 55.0) and 82.0 < by_s < (h - 185.0)):
                continue
            is_tgt = bool(bm.get("is_target"))
            ang_d = float(bm.get("ang_deg", 0.0))
            bcol = AMBER if is_tgt else HMDS
            if ang_d < 8.0 or is_tgt:
                # Authentic F-35 TD-Box (Target Designator Diamond / Box)
                r_box = 11.0 if is_tgt else 6.0
                cr.move_to(bx_s, by_s - r_box)
                cr.line_to(bx_s + r_box, by_s)
                cr.line_to(bx_s, by_s + r_box)
                cr.line_to(bx_s - r_box, by_s)
                cr.close_path()
                _stroke_glow(bcol, lw=1.6 if is_tgt else 1.1, alpha=0.92 if is_tgt else 0.58)
            d_km = float(bm.get("dist_km", 0.0))
            d_au = float(bm.get("dist_au", 0.0))
            dist_s = f"{d_au:.2f}AU" if d_au >= 0.05 else (f"{d_km / 1e6:.2f}Mkm" if d_km >= 1e5 else f"{d_km:,.0f}km")
            lbl = f"{str(bm['name']).upper()} {dist_s}"
            lx = bx_s + (16.0 if ang_d < 8.0 else 0.0)
            ly = max(88.0, min(h - 196.0, by_s - (min(h * 0.22, ang_d * 4.2) if ang_d >= 8.0 else 0.0)))
            for ox, oy in placed_s:
                if abs(lx - ox) < 115.0 and abs(ly - oy) < 16.0:
                    ly = oy + 16.0
            placed_s.append((lx, ly))
            _txt(lx, ly + 3.0, lbl, 8.6 if is_tgt else 7.8, bcol, 0.94 if is_tgt else 0.72, bold=is_tgt)

    if cam_mode == 11 and universe_beacons:
        placed_u: list[tuple[float, float]] = []
        for lm in list(universe_beacons):
            bx_u, by_u = float(lm["x"]), float(lm["y"])
            if not (55.0 < bx_u < (w - 55.0) and 84.0 < by_u < (h - 188.0)):
                continue
            sel = bool(lm.get("selected"))
            front = bool(lm.get("front", True))
            col_u = AMBER if sel else (HMDS if front else HMDS_D)
            sz = 10.0 if sel else 5.5
            if front:
                cr.move_to(bx_u, by_u - sz)
                cr.line_to(bx_u + sz, by_u)
                cr.line_to(bx_u, by_u + sz)
                cr.line_to(bx_u - sz, by_u)
                cr.close_path()
                _stroke_glow(col_u, lw=1.6 if sel else 1.0, alpha=0.95 if sel else 0.60)
            else:
                # DAS see-through dashed triangle at edge
                cr.set_dash([3.0, 2.0])
                cr.move_to(bx_u - 5.0, by_u + 5.0)
                cr.line_to(bx_u, by_u - 6.0)
                cr.line_to(bx_u + 5.0, by_u + 5.0)
                cr.close_path()
                _stroke_glow(col_u, lw=1.1, alpha=0.58)
                cr.set_dash([])
            if sel or (front and len(placed_u) < 7):
                d_ly = float(lm.get("dist_ly", 0.0))
                ds = f"{d_ly / 1e9:.1f}Gly" if d_ly >= 1e9 else (f"{d_ly / 1e6:.1f}Mly" if d_ly >= 1e6 else (f"{d_ly / 1e3:.1f}kly" if d_ly >= 1e3 else f"{d_ly:.1f}ly"))
                lbl = f"{str(lm['name']).upper()} · {ds}"
                lx = max(170.0, min(w - 280.0, bx_u + 13.0))
                ly = max(92.0, min(h - 196.0, by_u))
                for ox, oy in placed_u:
                    if abs(lx - ox) < 165.0 and abs(ly - oy) < 15.0:
                        ly = oy + 15.0
                placed_u.append((lx, ly))
                _txt(lx, ly + 3.0, lbl, 8.6 if sel else 7.8, col_u, 0.96 if sel else 0.72, bold=sel)

    # ------------------------------------------------------------------
    # 0. Panoramic Next-Gen AR Helmet Visor Frame (ZSh-10X PAK-DP / HMDS / Scorpion)
    # ------------------------------------------------------------------
    if cam_mode != 13 and (helmet_visor_on or not f35_chase_view):
        # Sculpted obsidian-titanium visor brow & lower cheek seal with anti-radiation optical edge sheen
        brow_h = max(24.0, h * 0.044)
        cheek_w = max(26.0, w * 0.032)
        cr.save()
        # Top helmet brow silhouette
        cr.move_to(0.0, 0.0)
        cr.line_to(w, 0.0)
        cr.line_to(w, brow_h * 1.45)
        cr.curve_to(w * 0.72, brow_h * 0.42, w * 0.28, brow_h * 0.42, 0.0, brow_h * 1.45)
        cr.close_path()
        grad_brow = cairo.LinearGradient(0.0, 0.0, 0.0, brow_h * 1.6)
        grad_brow.add_color_stop_rgba(0.0, 0.015, 0.020, 0.030, 0.94)
        grad_brow.add_color_stop_rgba(1.0, 0.025, 0.034, 0.052, 0.72)
        cr.set_source(grad_brow)
        cr.fill()
        # Luminous optical visor edge seal along the brow
        cr.move_to(0.0, brow_h * 1.45)
        cr.curve_to(w * 0.28, brow_h * 0.42, w * 0.72, brow_h * 0.42, w, brow_h * 1.45)
        visor_rim = (0.196, 0.965, 0.620) if is_russian_hud else CYAN
        cr.set_source_rgba(visor_rim[0], visor_rim[1], visor_rim[2], 0.42)
        cr.set_line_width(1.6)
        cr.stroke()

        # Lateral helmet temple cheek seals (subtle curved peripheral armor)
        for side_s in (-1.0, 1.0):
            ex = 0.0 if side_s < 0 else float(w)
            in_x = cheek_w if side_s < 0 else (w - cheek_w)
            cr.move_to(ex, brow_h * 1.3)
            cr.curve_to(in_x, h * 0.34, in_x, h * 0.66, ex, h - 18.0)
            cr.line_to(ex, h)
            cr.line_to(ex, brow_h * 1.3)
            cr.close_path()
            cr.set_source_rgba(0.014, 0.018, 0.028, 0.78)
            cr.fill()
            # Inner optical collimation arc (dual-eye AR waveguide cue)
            arc_x = (w * 0.145) if side_s < 0 else (w * 0.855)
            arc_r = min(w, h) * 0.38
            cr.new_sub_path()
            if side_s < 0:
                cr.arc(arc_x + arc_r * 0.72, cy, arc_r, math.pi * 0.78, math.pi * 1.22)
            else:
                cr.arc(arc_x - arc_r * 0.72, cy, arc_r, -math.pi * 0.22, math.pi * 0.22)
            cr.set_source_rgba(visor_rim[0], visor_rim[1], visor_rim[2], 0.22)
            cr.set_line_width(1.2)
            cr.stroke()

        # Subtle ZSh-10X / HMDS corner calibration cross-marks & off-boresight helmet lock cue
        for cx_m, cy_m in ((w * 0.10, h * 0.16), (w * 0.90, h * 0.16), (w * 0.10, h * 0.78), (w * 0.90, h * 0.78)):
            cr.set_source_rgba(visor_rim[0], visor_rim[1], visor_rim[2], 0.35)
            cr.set_line_width(1.0)
            cr.move_to(cx_m - 7.0, cy_m)
            cr.line_to(cx_m + 7.0, cy_m)
            cr.move_to(cx_m, cy_m - 7.0)
            cr.line_to(cx_m, cy_m + 7.0)
            cr.stroke()

        # Top-right compact Helmet AR Status Badge
        hv_w = 248.0
        hv_x = w - hv_w - 18.0
        hv_y = 14.0
        _draw_obsidian_panel(hv_x, hv_y, hv_w, 46.0, r=10.0, alpha=0.80, triad_top=not is_russian_hud, accent_border=visor_rim, border_alpha=0.55)
        h_title = f"ЗШ-10Х · {ac_helmet}" if is_mig41 else f"{ac_helmet} · {ac_gen}"
        _txt(hv_x + 12.0, hv_y + 18.0, h_title, 9.0, visor_rim, 0.98, bold=True)
        skin_k = float(sr71_d.get("nose_temp_k") or flt.get("skin_temp_k", 285.0))
        rcs_db = float(flt.get("rcs_dbsm", -20.0))
        p_tag = "PLASMA STEALTH ON" if flt.get("plasma_stealth_on") else f"MAX M{float(flt.get('max_mach', 3.2 if is_sr71 else 2.8)):.1f}"
        _txt(hv_x + 12.0, hv_y + 35.0, f"T_SKIN {skin_k:04.0f}K · RCS {rcs_db:+.1f}dB · {p_tag}", 7.9, AMBER if skin_k > 750.0 else FROST, 0.92, bold=True)

        # Shchel-Next / HMDS 90-deg Off-Boresight Helmet Target Lock Box (projects primary Zaslon-X / AESA track!)
        # Suppressed when SR-71A unarmed recon, Palantir 3D Geometric Fusion, or Live 3D Dogfight overlay is active!
        r_tracks = list(flt.get("radar_tracks") or [])
        if r_tracks and not is_sr71 and not (tac and tac.get("overlay_on")) and not (dogfight_info and dogfight_info.get("active")):
            t0 = r_tracks[0]
            taz = float(t0.get("az_deg", -14.0))
            tx_p = max(160.0, min(w - 160.0, cx + taz * (w * 0.0085)))
            ty_p = max(130.0, min(h - 210.0, cy - h * 0.14 + math.sin(taz * 0.15) * 18.0))
            tcol = AMBER if is_mig41 else ROSE
            # Segmented corner target lock brackets
            br = 15.0
            for dx_b in (-1.0, 1.0):
                for dy_b in (-1.0, 1.0):
                    cr.move_to(tx_p + dx_b * br, ty_p + dy_b * (br - 6.0))
                    cr.line_to(tx_p + dx_b * br, ty_p + dy_b * br)
                    cr.line_to(tx_p + dx_b * (br - 6.0), ty_p + dy_b * br)
            _stroke_glow(tcol, lw=1.5, alpha=0.92)
            # Dashed helmet sight cue line from boresight to target
            cr.set_dash([4.0, 4.0])
            cr.move_to(cx + (tx_p - cx) * 0.18, cy + (ty_p - cy) * 0.18)
            cr.line_to(tx_p - (tx_p - cx) * 0.12, ty_p - (ty_p - cy) * 0.12)
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.45)
            cr.set_line_width(1.0)
            cr.stroke()
            cr.set_dash([])
            lock_lbl = f"ЗАХВАТ {t0.get('id', 'HGV-01')} · {float(t0.get('range_km', 220.0)):.0f}km · {t0.get('weapon_rec', 'R-37M')}" if is_mig41 else f"LOCK {t0.get('id', 'HGV-01')} · {float(t0.get('range_km', 180.0)):.0f}km"
            _txt(tx_p + 20.0, ty_p - 4.0, lock_lbl, 8.2, tcol, 0.96, bold=True)
            _txt(tx_p + 20.0, ty_p + 9.0, f"ALT {float(t0.get('alt_km', 48.0)):.0f}km · Vc M{float(t0.get('vc_mach', 6.4)):.1f}", 7.6, FROST, 0.88)
        cr.restore()

    # ------------------------------------------------------------------
    # 0B. Palantir-Style Multi-Domain 3D Geometric Sensor-Fusion & Accuracy Layer
    #     (Suppressed on unarmed SR-71A, during minimal_hud, or live 3D Dogfight!)
    # ------------------------------------------------------------------
    if cam_mode != 13 and not minimal_hud and not is_sr71 and not (dogfight_info and dogfight_info.get("active")) and tac and tac.get("overlay_on") and tov:
        p_tracks = list(tov.get("tracks") or [])
        p_shots = list(tov.get("shots") or [])
        anchors = dict(tov.get("sensor_anchors") or {})

        # 0B-1. Threat-Corridor Delaunay/Convex Geometric Mesh connecting tracked entities
        if len(p_tracks) >= 3:
            cr.save()
            cr.set_dash([4.0, 5.0])
            cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.22)
            cr.set_line_width(0.95)
            for ti in range(len(p_tracks)):
                t_a = p_tracks[ti]
                t_b = p_tracks[(ti + 1) % len(p_tracks)]
                cr.move_to(float(t_a["sx"]), float(t_a["sy"]))
                cr.line_to(float(t_b["sx"]), float(t_b["sy"]))
            cr.stroke()
            cr.set_dash([])
            cr.restore()

        # 0B-2. Multi-Domain Sensor Triangulation Rays + Rotated 95% Covariance Error Ellipses!
        for tk in p_tracks:
            sx = float(tk["sx"])
            sy = float(tk["sy"])
            rx_p = float(tk["rx_px"])
            ry_p = float(tk["ry_px"])
            th = float(tk["theta_rad"])
            is_sel = bool(tk.get("selected"))
            zone = str(tk.get("zone") or "IN_WEZ")
            tcol = (AMBER if zone == "IN_NEZ" else CYAN) if is_sel else HMDS_D

            # Sensor-to-target triangulation link lines for primary locked entity
            if is_sel and anchors:
                cr.save()
                cr.set_dash([3.0, 4.0])
                for s_name, (ax, ay) in anchors.items():
                    lcol = ROSE if "SBIRS" in s_name else (CYAN if "MADL" in s_name else HMDS)
                    cr.set_source_rgba(lcol[0], lcol[1], lcol[2], 0.30)
                    cr.set_line_width(0.95)
                    cr.move_to(float(ax), float(ay))
                    cr.line_to(sx, sy)
                    cr.stroke()
                    # Crisp node anchor tag on perimeter
                    _txt(float(ax), float(ay) - 5.0, s_name, 7.0, lcol, 0.78, bold=True, align="center")
                cr.set_dash([])
                cr.restore()

            # Rotated 95% Covariance Error Ellipse (exact eigenvector orientation theta!)
            cr.save()
            cr.translate(sx, sy)
            cr.rotate(th)
            cr.save()
            cr.scale(rx_p, ry_p)
            cr.new_sub_path()
            cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
            cr.restore()
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.14 if is_sel else 0.06)
            cr.fill_preserve()
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.88 if is_sel else 0.42)
            cr.set_line_width(1.45 if is_sel else 0.95)
            cr.stroke()
            # Principal eigenvector major/minor axis crosshairs
            cr.set_source_rgba(tcol[0], tcol[1], tcol[2], 0.52 if is_sel else 0.25)
            cr.set_line_width(0.8)
            cr.move_to(-rx_p, 0.0)
            cr.line_to(rx_p, 0.0)
            cr.move_to(0.0, -ry_p)
            cr.line_to(0.0, ry_p)
            cr.stroke()
            cr.restore()

            # Target centroid diamond & geometric accuracy tag
            cr.move_to(sx, sy - 4.5)
            cr.line_to(sx + 4.5, sy)
            cr.line_to(sx, sy + 4.5)
            cr.line_to(sx - 4.5, sy)
            cr.close_path()
            _stroke_glow(tcol, lw=1.3 if is_sel else 0.9, alpha=0.96 if is_sel else 0.58)
            if is_sel:
                _txt(
                    sx + rx_p + 8.0,
                    sy - 6.0,
                    f"{tk['id']} · {tk['domain']} · {float(tk['range_km']):.0f}km · {zone}",
                    8.1,
                    tcol,
                    0.98,
                    bold=True,
                )
                _txt(
                    sx + rx_p + 8.0,
                    sy + 7.0,
                    f"CEP {float(tk['cep_50_m']):.1f}m · {float(tk['fusion_gain']):.1f}x FUSED · Pk {float(tk['pk_pct']):.0f}% · {tk['kill_chain']}",
                    7.4,
                    FROST,
                    0.92,
                )
            else:
                _txt(sx + rx_p + 5.0, sy + 3.0, f"{tk['id']} {float(tk['range_km']):.0f}km", 7.1, tcol, 0.72)

        # 0B-3. Live 3D Augmented Proportional Navigation (APN) Simulated Interceptor Splines!
        for sh in p_shots:
            pts = list(sh.get("points") or [])
            if len(pts) >= 2:
                sc = sh.get("color_rgb") or [0.38, 0.76, 1.0]
                scol = (float(sc[0]), float(sc[1]), float(sc[2]))
                cr.move_to(float(pts[0][0]), float(pts[0][1]))
                for px_s, py_s in pts[1:]:
                    cr.line_to(float(px_s), float(py_s))
                _stroke_glow(scol, lw=2.2, alpha=0.95)
                hx, hy = float(pts[-1][0]), float(pts[-1][1])
                cr.new_sub_path()
                cr.arc(hx, hy, 4.2, 0.0, 2.0 * math.pi)
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
                cr.fill()
                _txt(
                    max(380.0, min(w - 360.0, hx + 9.0)),
                    max(108.0, min(h - 190.0, hy - 4.0)),
                    f"APN {str(sh['weapon_name']).split('(')[0].strip()} · {float(sh['g_cmd']):.1f}G · ZEM {float(sh['zem_m']):.1f}m",
                    7.8,
                    scol,
                    0.98,
                    bold=True,
                )

        # 0B-4. Palantir-Style Geometric Fusion, Accuracy & Boeing / Lockheed FBW Card (Upper-Right, Non-Overlapping!)
        pg_w = 342.0
        pg_h = 128.0
        pg_x = w - pg_w - 18.0
        pg_y = 66.0 if (helmet_visor_on or not f35_chase_view) else 14.0
        _draw_obsidian_panel(pg_x, pg_y, pg_w, pg_h, r=11.0, alpha=0.80, triad_top=True)
        sel_t = dict(tac.get("selected_track") or {})
        sel_wez = dict(sel_t.get("wez") or {})
        fbw_s = dict(tac.get("fbw") or {})
        b_fbw = dict(fbw_s.get("boeing") or {})
        ext_fbw = dict(fbw_s.get("extended") or {})
        is_b_law = bool(fbw_s.get("is_boeing_law", False))
        is_ext_law = bool(fbw_s.get("is_extended_law", False))
        sb_s = dict(tac.get("space_benchmarks") or {})
        if is_b_law:
            hdr_card = "BOEING PFC CONTROLS · PALANTIR GEO-FUSION"
        elif is_ext_law:
            hdr_card = "SKUNK WORKS / NAVY / STOL · GEO-FUSION"
        else:
            hdr_card = "PALANTIR GEO-FUSION · LOCKHEED TP-1538"
        _txt(pg_x + 12.0, pg_y + 18.0, hdr_card, 8.3, CYAN, 0.98, bold=True, sans=True)
        kc_act = str(sel_t.get("kill_chain") or "TRACK")
        _txt(pg_x + 12.0, pg_y + 34.0, f"F2T2EA : FIND->FIX->TRACK->TARGET->[{kc_act}]", 7.6, AMBER if kc_act in ("TARGET", "ENGAGE") else HMDS, 0.96, bold=True)
        _txt(
            pg_x + 12.0,
            pg_y + 49.0,
            f"MESH   : {int(tac.get('sensor_nodes_active', 5))} NODES · GAIN {float(sel_t.get('fusion_gain', 1.0)):.1f}x · A_t={int(tac.get('metacog_a_tau', 1))} P4={float(tac.get('metacog_phi4', 0.9)):.2f}",
            7.6,
            FROST,
            0.94,
        )
        _txt(
            pg_x + 12.0,
            pg_y + 64.0,
            f"WEAP   : {str(tac.get('weapon_name', 'AIM-260')).split('(')[0].strip()[:14]} · {str(sel_wez.get('zone', 'IN_WEZ'))} · CEP {float(sel_wez.get('cep_m', 1.8)):.1f}m · Pk {float(sel_wez.get('pk_pct', 90.0)):.0f}%",
            7.6,
            SAGE if sel_wez.get("zone") == "IN_NEZ" else AMBER,
            0.96,
            bold=True,
        )
        if is_b_law:
            lm = str(fbw_s.get("law_mode") or "boeing_cstar_u")
            if lm == "boeing_cstar_u":
                b_tag = "BAP35!" if b_fbw.get("bap_active") else f"TC+{float(b_fbw.get('turn_comp_nz_g', 0.0)):.2f}g"
                gla_s = f"GLA-{float(b_fbw.get('gla_reduction_pct', 0.0)):.0f}%" if b_fbw.get("gla_active") else f"PFC {int(b_fbw.get('pfc_channels_healthy', 3))}/3"
                fbw_line = f"BOEING : C*U {float(b_fbw.get('c_star_u', 0.0)):+.2f} · {b_tag} · {gla_s}"
            elif lm == "boeing_plm_magic_carpet":
                fbw_line = f"BOEING : PLM CARRIER · dGam {float(b_fbw.get('plm_gamma_cmd_deg_s', 0.0)):+.1f}\u00b0/s · DLC"
            elif lm == "boeing_ifcs_adaptive":
                fbw_line = f"BOEING : IFCS ADAPTIVE K={float(b_fbw.get('ifcs_adaptive_gain', 1.0)):.2f} · AoA {float(fbw_s.get('alpha_deg', 2.4)):.1f}\u00b0"
            else:
                fbw_line = f"BOEING : {str(b_fbw.get('pfc_mode', 'DIRECT'))} MODE · PFC {int(b_fbw.get('pfc_channels_healthy', 1))}/3 · AoA {float(fbw_s.get('alpha_deg', 2.4)):.1f}\u00b0"
            _txt(pg_x + 12.0, pg_y + 79.0, fbw_line, 7.5, AMBER if b_fbw.get("bap_active") else CYAN, 0.96, bold=bool(b_fbw.get("bap_active")))
            _txt(
                pg_x + 12.0,
                pg_y + 94.0,
                "BOEING : NASA CR-2144 · X-37B 908d · X-51A M5.1 · SLS 4xRS-25",
                7.1,
                HMDS_D,
                0.90,
            )
        elif is_ext_law:
            lm_e = str(fbw_s.get("law_mode") or "skunkworks_f117_quad_fbw")
            if lm_e == "navy_f14_cadc_sweep":
                dlc_s = "DLC ON" if ext_fbw.get("f14_dlc_active") else "CADC AUTO"
                ext_line = f"NAVY   : F-14D SWEEP {float(ext_fbw.get('f14_sweep_deg', 20.0)):.1f}\u00b0 · {dlc_s} · IFLOLS {float(ext_fbw.get('iflols_ball_deg', 0.0)):+.1f}\u00b0"
            elif lm_e == "skunkworks_f117_quad_fbw":
                ext_line = f"SKUNK  : QUAD-FBW · U-2 +{float(ext_fbw.get('u2_coffin_margin_kt', 18.0)):.0f}kt · X-59 {float(ext_fbw.get('x59_pldb', 75.0)):.0f}PLdB"
            elif lm_e == "navy_f35c_dfp_carrier":
                dfp_s = "GLIDE LOCK" if ext_fbw.get("dfp_glideslope_locked") else "PATH CMD"
                ext_line = f"NAVY   : DFP {dfp_s} · EMALS {float(ext_fbw.get('emals_launch_g', 2.94)):.1f}g · BALL {float(ext_fbw.get('iflols_ball_deg', 0.0)):+.1f}\u00b0"
            elif lm_e == "navy_v22_tiltrotor_afcs":
                ext_line = f"NAVY   : V-22 NACELLE {float(ext_fbw.get('v22_nacelle_deg', 45.0)):.0f}\u00b0 · {str(ext_fbw.get('v22_phase', 'CONV'))[:11]} · AoA {float(fbw_s.get('alpha_deg', 2.8)):.1f}\u00b0"
            elif lm_e == "boeing_ah64_fmc_rotorcraft":
                ext_line = f"BOEING : AH-64E FMC ROTOR · LONGBOW MMW · AoA {float(fbw_s.get('alpha_deg', 1.5)):.1f}\u00b0"
            else:
                ebf_s = f"EBF -{float(ext_fbw.get('c17_speed_reduction_pct', 0.0)):.1f}% V_APP" if ext_fbw.get("c17_ebf_active") else "EBF CRUISE"
                ext_line = f"BOEING : C-17A {ebf_s} · AoA {float(fbw_s.get('alpha_deg', 2.4)):.1f}\u00b0"
            _txt(pg_x + 12.0, pg_y + 79.0, ext_line, 7.5, CYAN, 0.96, bold=True)
            _txt(
                pg_x + 12.0,
                pg_y + 94.0,
                "COMP   : 110 AIRCRAFT · 61 BOEING · 31 SKUNK · 37 NAVY (PUBLIC)",
                7.0,
                HMDS_D,
                0.90,
            )
        else:
            spike_s = f" · SPIKE {float(fbw_s.get('inlet_spike_in', 0.0)):.1f}\"" if float(fbw_s.get("inlet_spike_in", 0.0)) > 0.1 else f" · ARI {float(fbw_s.get('ari_yaw_cmd', 0.0)):+.2f}"
            _txt(
                pg_x + 12.0,
                pg_y + 79.0,
                f"FBW    : {str(fbw_s.get('law_label', 'CAS-9G'))[:16]} · AoA {float(fbw_s.get('alpha_deg', 2.4)):.1f}\u00b0{spike_s}",
                7.5,
                CYAN,
                0.94,
            )
            _txt(
                pg_x + 12.0,
                pg_y + 94.0,
                f"SPACE  : ORION {float(sb_s.get('orion_km', 432210.0)):,.0f}km · JUNO {float(sb_s.get('juno_perijove_km', 4200.0)):,.0f}km · OSIRIS {float(sb_s.get('osiris_sample_g', 121.6)):.1f}g",
                7.1,
                HMDS_D,
                0.90,
            )
        last_eng = tac.get("last_engagement")
        if last_eng:
            _txt(
                pg_x + 12.0,
                pg_y + 110.0,
                f"RESULT : {last_eng['result']} {last_eng['target_id']} · MISS {float(last_eng['terminal_miss_m']):.2f}m (CEP {float(last_eng['pred_cep_m']):.1f}m)",
                7.6,
                SAGE if last_eng["result"] != "MISS" else ROSE,
                0.98,
                bold=True,
            )
        else:
            _txt(pg_x + 12.0, pg_y + 110.0, "KEYS   : F1:FBW · F2:WEAP · F3:FIRE APN · L:GEO · SIM ONLY", 7.1, HMDS_D, 0.88)

    # ------------------------------------------------------------------
    # 3. Top Heading Tape + 4D Spacetime Dual-Clock Ribbon (Obsidian Optical Studio)
    # ------------------------------------------------------------------
    tape_w = min(460.0, w * 0.36)
    tape_x = cx - tape_w * 0.5
    tape_y = 10.0
    _draw_obsidian_panel(tape_x, tape_y, tape_w, 30.0, r=10.0, alpha=0.72 if is_obsidian else 0.56, triad_top=True)

    cr.save()
    cr.rectangle(tape_x + 6.0, tape_y, tape_w - 12.0, 30.0)
    cr.clip()
    px_per_deg = tape_w / 70.0
    start_deg = int(math.floor(hdg_deg - 38))
    card = {0: "N", 45: "NE", 90: "E", 135: "SE", 180: "S", 225: "SW", 270: "W", 315: "NW"}
    for d in range(start_deg, start_deg + 78):
        if d % 5 != 0:
            continue
        nd = d % 360
        x = cx + (d - hdg_deg) * px_per_deg
        major = (nd % 15 == 0)
        cr.set_source_rgba(*HMDS, 0.85 if major else 0.36)
        cr.set_line_width(1.2 if major else 0.85)
        cr.move_to(x, tape_y + 30.0)
        cr.line_to(x, tape_y + (21.0 if major else 25.0))
        cr.stroke()
        if nd in card:
            _txt(x, tape_y + 15.5, card[nd], 10.0, FROST if is_obsidian else HMDS, 0.98, bold=True, align="center", sans=True)
        elif nd % 30 == 0:
            _txt(x, tape_y + 15.5, f"{nd:03d}", 9.2, HMDS_D if is_obsidian else HMDS, 0.86, align="center")
    cr.restore()

    # Heading caret box
    _draw_obsidian_panel(cx - 28.0, tape_y + 22.0, 56.0, 17.0, r=6.0, alpha=0.94, accent_border=CYAN if is_obsidian else HMDS, border_alpha=0.72)
    _txt(cx, tape_y + 34.0, f"{int(round(hdg_deg)) % 360:03d}\u00b0", 10.2, FROST if is_obsidian else HMDS, 1.0, bold=True, align="center")

    # 4D Spacetime Dual-Clock & Causal Invariant Ribbon right beneath heading tape
    st_w = min(780.0, w * 0.72)
    st_x = cx - st_w * 0.5
    st_y = tape_y + 43.0
    inv_hor = bool(st.get("horizon_inverted", False))
    st_bdr = ROSE if inv_hor else (AMBER if st.get("time_warp_active") else RIM_COL)
    _draw_obsidian_panel(st_x, st_y, st_w, 22.0, r=11.0, alpha=0.78, accent_border=st_bdr, border_alpha=0.68 if inv_hor else (0.16 if is_obsidian else 0.60))

    ship_tau = float(st.get("ship_proper_s", 0.0))
    earth_t = float(st.get("earth_coord_s", 0.0))
    dil = float(st.get("total_dilation", 1.0))
    age_gyr = float(st.get("cosmic_age_gyr", 13.8035))
    z_cos = float(st.get("redshift_z", 0.0))
    causal = str(st.get("causal_class") or "TIMELIKE")
    view_tag = "ZSh-10X AR" if (is_mig41 and (helmet_visor_on or not f35_chase_view)) else ("3D CHASE" if f35_chase_view else "VISOR")
    if earth_t >= 3600.0:
        t_earth_s = f"{earth_t / 3600.0:.1f}hr"
    else:
        t_earth_s = f"{earth_t:06.1f}s"
    if is_mig41:
        st_line = (
            f"МиГ-41 ПАК ДП · {ac_gen} [{view_tag}]  ·  M {float(flt.get('effective_mach', 4.3)):.2f}  ·  "
            f"{str(flt.get('propulsion_stage', 'PULSE-DETONATION'))}  ·  T {float(flt.get('skin_temp_k', 980.0)):.0f}K  ·  ds\u00b2 {causal}"
        )
    else:
        st_line = (
            f"{ac_short} {ac_gen} [{view_tag}]  ·  \u03c4 {ship_tau:06.1f}s   t {t_earth_s}   "
            f"d\u03c4/dt {dil:.4f}  ·  EPOCH {age_gyr:.3f} Gyr (z={z_cos:+.2f})  ·  ds\u00b2 {causal}"
        )
    _txt(cx, st_y + 14.5, st_line, 8.9, ROSE if inv_hor else (FROST if is_obsidian else HMDS), 0.96, bold=True, align="center")

    # Live Co-Pilot Comms Radio Ribbon (when Wing-2 / 9-Sister Co-Pilot active!)
    cp_bottom_y = st_y + 22.0
    if cop.get("enabled") and cop.get("callout"):
        cp_rgb = cop.get("accent_rgb") or [0.376, 0.647, 0.980]
        cp_col = (float(cp_rgb[0]), float(cp_rgb[1]), float(cp_rgb[2]))
        cp_msg = f"WING-2 · {str(cop.get('name', 'Antigravity'))} ({str(cop.get('callsign', 'AG-2'))}): {str(cop.get('callout', ''))}"
        cp_w = min(w - 60.0, max(440.0, len(cp_msg) * 5.65 + 32.0))
        cp_x = cx - cp_w * 0.5
        cp_y = st_y + 26.0
        _draw_obsidian_panel(cp_x, cp_y, cp_w, 22.0, r=11.0, alpha=0.76, accent_border=cp_col, border_alpha=0.45)
        _txt(cx, cp_y + 14.5, cp_msg, 8.6, FROST if is_obsidian else cp_col, 0.96, bold=False, align="center", sans=True)
        cp_bottom_y = cp_y + 22.0

    # ------------------------------------------------------------------
    # 4. Center Collimated Pitch Ladder, Waterline, FPM & AoA E-Bracket
    # ------------------------------------------------------------------
    ladder_r = min(w, h) * 0.21
    fpm_x = cx + j_x + max(-48.0, min(48.0, math.sin(roll) * 24.0))
    fpm_y = cy + j_y + max(-42.0, min(42.0, -pitch * 26.0))

    # Crisp Pitch Ladder (clipped to circular optical aperture around center so planets/black-holes shine!)
    cr.save()
    cr.new_sub_path()
    cr.arc(cx, cy, ladder_r, 0.0, 2.0 * math.pi)
    cr.clip()
    cr.translate(cx + j_x, cy + j_y)
    cr.rotate(-roll)
    px_per_pitch_deg = ladder_r / 24.0
    pitch_deg = math.degrees(pitch)
    for deg in range(-40, 45, 5):
        dy = (pitch_deg - deg) * px_per_pitch_deg
        if abs(dy) > ladder_r + 12.0:
            continue
        if deg == 0:
            # Artificial Horizon Line (clean gap in center)
            cr.move_to(-ladder_r * 0.88, dy)
            cr.line_to(-32.0, dy)
            cr.move_to(32.0, dy)
            cr.line_to(ladder_r * 0.88, dy)
            _stroke_glow(HMDS, lw=1.6, alpha=0.82)
        else:
            half = 48.0 if (deg % 10 == 0) else 30.0
            tick = 7.0 if deg > 0 else -7.0
            if deg < 0:
                cr.set_dash([6.0, 4.0])
            cr.move_to(-half, dy)
            cr.line_to(-22.0, dy)
            cr.line_to(-22.0, dy + tick)
            cr.move_to(22.0, dy + tick)
            cr.line_to(22.0, dy)
            cr.line_to(half, dy)
            _stroke_glow(HMDS, lw=1.25, alpha=0.68)
            cr.set_dash([])
            if deg % 10 == 0:
                lbl_d = f"{abs(deg):02d}"
                _txt(-half - 6.0, dy + 3.5, lbl_d, 8.6, HMDS, 0.82, align="right")
                _txt(half + 6.0, dy + 3.5, lbl_d, 8.6, HMDS, 0.82, align="left")
    cr.restore()

    # Fixed Boresight Waterline (-v-) at center
    cr.move_to(cx - 16.0, cy)
    cr.line_to(cx - 6.0, cy)
    cr.line_to(cx - 3.0, cy + 4.0)
    cr.line_to(cx, cy)
    cr.line_to(cx + 3.0, cy + 4.0)
    cr.line_to(cx + 6.0, cy)
    cr.line_to(cx + 16.0, cy)
    _stroke_glow(HMDS, lw=1.5, alpha=0.85)

    # Flight Path Marker (FPM / Velocity Vector: circle + wings + tail fin)
    cr.new_sub_path()
    cr.arc(fpm_x, fpm_y, 7.5, 0.0, 2.0 * math.pi)
    cr.move_to(fpm_x - 18.0, fpm_y)
    cr.line_to(fpm_x - 7.5, fpm_y)
    cr.move_to(fpm_x + 7.5, fpm_y)
    cr.line_to(fpm_x + 18.0, fpm_y)
    cr.move_to(fpm_x, fpm_y - 14.0)
    cr.line_to(fpm_x, fpm_y - 7.5)
    _stroke_glow(HMDS, lw=1.7, alpha=0.96)

    # AoA E-Bracket (left of FPM) & Energy Acceleration Carat '>'
    eb_x = fpm_x - 28.0
    cr.move_to(eb_x + 6.0, fpm_y - 10.0)
    cr.line_to(eb_x, fpm_y - 10.0)
    cr.line_to(eb_x, fpm_y + 10.0)
    cr.line_to(eb_x + 6.0, fpm_y + 10.0)
    cr.move_to(eb_x, fpm_y)
    cr.line_to(eb_x + 5.0, fpm_y)
    _stroke_glow(HMDS, lw=1.25, alpha=0.85)
    # Energy carat shifts vertically with throttle/acceleration
    gx_a = float(tb.get("gx", 0.0))
    ec_y = fpm_y - max(-14.0, min(14.0, gx_a * 2.6))
    cr.move_to(eb_x - 10.0, ec_y - 4.0)
    cr.line_to(eb_x - 4.0, ec_y)
    cr.line_to(eb_x - 10.0, ec_y + 4.0)
    _stroke_glow(CYAN if gx_a > 0.4 else HMDS, lw=1.35, alpha=0.90)

    # ------------------------------------------------------------------
    # 5. Left Speed / Beta Tape + Live 3-Axis G-Meter & Turbulence
    # ------------------------------------------------------------------
    lt_w = 106.0
    lt_h = 212.0
    lt_x = max(18.0, cx - ladder_r - 174.0)
    lt_y = cy - lt_h * 0.5
    _draw_obsidian_panel(lt_x, lt_y, lt_w, lt_h, r=11.0, alpha=0.72 if is_obsidian else 0.58)

    beta_c = float(st.get("beta_c", 0.0))
    gamma_l = float(st.get("gamma_lorentz", 1.0))
    if cam_mode == 10 and ld:
        spd_hdr = "SPD M/S"
        spd_val = float(ld.get("speed_ms", 0.0))
        spd_str = f"{spd_val:05.1f}"
        sub_spd = f"NOZ {float(ld.get('nozzle_angle_deg', 90.0)):02.0f}\u00b0"
    elif cam_mode == 9 and bh:
        spd_hdr = "VEL v/c"
        spd_val = float(bh.get("beta_orb", 0.3))
        spd_str = f"{spd_val:.3f}c"
        sub_spd = f"\u03b3 {gamma_l:.2f}"
    elif cam_mode == 11 and un:
        spd_hdr = "WARP v/c"
        spd_val = float(un.get("warp_speed_c", 0.28))
        spd_str = f"{spd_val:.3f}c"
        sub_spd = f"\u03b3 {gamma_l:.2f}"
    elif cam_mode == 12 and stn:
        spd_hdr = "ORB KM/S"
        spd_str = f"{float(stn.get('v_orb_kms', 7.66)):04.2f}"
        sub_spd = f"RING {float(stn.get('ring_rpm', 1.92)):.2f}RPM"
    elif cam_mode == 8 and so:
        spd_hdr = "VEL KM/S"
        s_vel = float(so.get("speed_kms", 0.0))
        spd_str = f"{beta_c:.3f}c" if beta_c >= 0.01 else f"{s_vel:,.1f}"
        sub_spd = f"V_O {float(so.get('v_orb_kms', 0.0)):.1f}"
    else:
        spd_hdr = "MACH / KCAS" if is_mig41 else "KCAS"
        m_live = float(flt.get("effective_mach", float(state.get("mach", 1.1))))
        kcas_live = float(state.get("speed_km_s", 0.38)) * 1943.84
        if sixdof_d and str(sixdof_d.get("physics_mode", "")).strip().lower() in ("real_6dof", "real", "6dof"):
            m_live = float(sixdof_d.get("mach", m_live))
            if "kias" in sixdof_d or "keas" in sixdof_d or "ktas" in sixdof_d:
                kcas_live = float(sixdof_d.get("kias", sixdof_d.get("keas", sixdof_d.get("ktas", kcas_live))))
        spd_str = f"M {m_live:04.2f}" if is_mig41 else f"{kcas_live:04.0f}"
        sub_spd = f"T {float(flt.get('skin_temp_k', 285.0)):04.0f}K" if is_mig41 else f"M {m_live:04.2f}"

    _txt(lt_x + 8.0, lt_y + 15.0, spd_hdr, 9.2, HMDS, 0.96, bold=True)
    for i in range(-3, 4):
        yy = cy + i * 22.0
        if lt_y + 24.0 < yy < lt_y + 140.0:
            cr.set_source_rgba(*HMDS, 0.50)
            cr.set_line_width(1.0)
            cr.move_to(lt_x + lt_w - 14.0, yy)
            cr.line_to(lt_x + lt_w - 3.0, yy)
            cr.stroke()
    _draw_obsidian_panel(lt_x + 6.0, cy - 13.0, lt_w - 12.0, 26.0, r=6.0, alpha=0.94, accent_border=CYAN if is_obsidian else HMDS, border_alpha=0.75)
    _txt(lt_x + lt_w * 0.50, cy + 4.5, spd_str, 11.8, FROST, 1.0, bold=True, align="center")

    gz = float(tb.get("gz", 1.0))
    gmax = float(tb.get("g_peak_pos", 1.0))
    turb_i = float(tb.get("turb_intensity", 0.0)) * 100.0
    g_col = ROSE if (gz > 6.5 or gz < -2.0) else (AMBER if gz > 4.8 else HMDS)
    _txt(lt_x + 8.0, lt_y + 158.0, sub_spd, 9.0, CYAN, 0.95, bold=True)
    _txt(lt_x + 8.0, lt_y + 174.0, f"G  {gz:+04.1f}  PK {gmax:03.1f}", 9.0, g_col, 0.98, bold=True)
    _txt(lt_x + 8.0, lt_y + 190.0, f"Gx {gx_a:+04.1f}  Gy {float(tb.get('gy', 0.0)):+04.1f}", 8.4, HMDS, 0.88)
    _txt(lt_x + 8.0, lt_y + 205.0, f"TURB {turb_i:02.0f}%", 8.6, AMBER if turb_i > 52.0 else HMDS_D, 0.94, bold=True)

    # ------------------------------------------------------------------
    # 6. Right Altitude / RADALT / r/Rs / Cosmic Distance Tape
    # ------------------------------------------------------------------
    rt_w = 116.0
    rt_h = 212.0
    rt_x = min(w - rt_w - 18.0, cx + ladder_r + 68.0)
    rt_y = cy - rt_h * 0.5
    _draw_obsidian_panel(rt_x, rt_y, rt_w, rt_h, r=11.0, alpha=0.72 if is_obsidian else 0.58)

    if cam_mode == 10 and ld:
        alt_hdr = "RADALT M"
        alt_str = f"{float(ld.get('alt_m', 0.0)):05.1f}"
        r_l1 = f"V/S {float(ld.get('vy_ms', 0.0)):+05.1f}m/s"
        r_l2 = f"PAD {float(ld.get('pad_dist_m', 0.0)):04.0f}m"
        r_l3 = f"GEAR {'DN' if ld.get('gear_deployed') else 'UP'} · {float(ld.get('fuel_frac', 1.0))*100:.0f}%"
    elif cam_mode == 9 and bh:
        alt_hdr = "DIST r/Rs"
        alt_str = f"{float(bh.get('r_over_rs', 5.0)):04.2f}Rs"
        r_l1 = f"a*  {float(bh.get('spin_a_star', 0.9)):.4f}"
        r_l2 = f"ISCO {float(bh.get('r_isco_rs', 1.5)):.2f}Rs"
        r_l3 = f"TID {float(bh.get('tidal_g', 0.0)):.1e}g"
    elif cam_mode == 11 and un:
        alt_hdr = "DIST"
        alt_str = str(un.get("dist_str") or "2.54 Mly")
        r_l1 = f"SCALE {int(un.get('scale_id', 5))}/8"
        r_l2 = f"z = {float(un.get('redshift', 0.0)):.4f}"
        r_l3 = f"DISC {int(un.get('discovered_count', 1))}/{int(un.get('total_landmarks', 17))}"
    elif cam_mode == 12 and stn:
        alt_hdr = "DOCK M"
        alt_str = f"{float(stn.get('dist_m', 138.0)):05.1f}m"
        r_l1 = f"ALIGN {float(stn.get('align_pct', 100.0)):03.0f}%"
        r_l2 = f"GRAV {float(stn.get('artificial_g', 0.90)):.2f}g"
        r_l3 = f"POP {int(stn.get('residents', 12480)):,}"
    elif cam_mode == 8 and so:
        alt_hdr = "SOI ALT"
        a_km = float(so.get("dominant_alt_km", 0.0))
        alt_str = f"{a_km / 1e6:.2f}M" if a_km >= 1e6 else f"{a_km:,.0f}km"
        r_l1 = f"GRAV {float(so.get('local_grav_g', 0.0)):.3f}g"
        r_l2 = f"ORB {str(fp.get('orbit_type') or 'KEPLER')[:10]}"
        r_l3 = f"e={float(fp.get('e', 0.0)):.3f} i={float(fp.get('inc_deg', 0.0)):.0f}\u00b0"
    else:
        alt_hdr = "ALT KM"
        alt_str = f"{float(state.get('pos_y', 1.8)):05.2f}"
        r_l1 = f"AGL {float(state.get('agl_km', 1.2)):04.2f}km"
        r_l2 = f"VSI {float(state.get('vsi_fpm', 0.0)):+05.0f}"
        r_l3 = f"A_t={int(state.get('a_tau', 1))} P4={float(state.get('phi4', 0.91)):.2f}"

    _txt(rt_x + 8.0, rt_y + 15.0, alt_hdr, 9.2, HMDS, 0.96, bold=True)
    for i in range(-3, 4):
        yy = cy + i * 22.0
        if rt_y + 24.0 < yy < rt_y + 140.0:
            cr.set_source_rgba(*HMDS, 0.50)
            cr.set_line_width(1.0)
            cr.move_to(rt_x + 3.0, yy)
            cr.line_to(rt_x + 14.0, yy)
            cr.stroke()
    _draw_obsidian_panel(rt_x + 6.0, cy - 13.0, rt_w - 12.0, 26.0, r=6.0, alpha=0.94, accent_border=ROSE if (is_obsidian and inv_hor) else (CYAN if is_obsidian else HMDS), border_alpha=0.75)
    _txt(rt_x + rt_w * 0.50, cy + 4.5, alt_str, 11.4, FROST, 1.0, bold=True, align="center")

    _txt(rt_x + 8.0, rt_y + 158.0, r_l1, 8.8, CYAN, 0.95, bold=True)
    _txt(rt_x + 8.0, rt_y + 175.0, r_l2, 8.8, HMDS, 0.94)
    _txt(rt_x + 8.0, rt_y + 192.0, r_l3, 8.5, AMBER if ("UP" in r_l3 or inv_hor) else HMDS, 0.94, bold=True)

    # 6B. Dynamic Launch Zone (WEZ / DLZ) Vertical Kinematic Scale directly right of Altitude Tape!
    # Suppressed on the unarmed SR-71A Blackbird (0 air-to-air missiles).
    if cam_mode != 13 and not is_sr71 and tac and tac.get("overlay_on") and tac.get("selected_track"):
        wez_b = dict((tac.get("selected_track") or {}).get("wez") or {})
        dlz_x = rt_x + rt_w + 10.0
        dlz_y = rt_y + 22.0
        dlz_h = 152.0
        dlz_w = 12.0
        if dlz_x + 62.0 < w - 18.0:
            cr.set_source_rgba(GLASS[0], GLASS[1], GLASS[2], 0.78)
            cr.rectangle(dlz_x, dlz_y, dlz_w, dlz_h)
            cr.fill()
            # R_NEZ glowing zone (bottom -> nez_norm) & R_max outer zone (nez_norm -> 1.0)
            nez_f = max(0.08, min(0.95, float(wez_b.get("nez_norm", 0.45))))
            nez_h = dlz_h * nez_f
            cr.set_source_rgba(AMBER[0], AMBER[1], AMBER[2], 0.45)
            cr.rectangle(dlz_x + 1.0, dlz_y, dlz_w - 2.0, dlz_h - nez_h)
            cr.fill()
            cr.set_source_rgba(SAGE[0], SAGE[1], SAGE[2], 0.78)
            cr.rectangle(dlz_x + 1.0, dlz_y + dlz_h - nez_h, dlz_w - 2.0, nez_h)
            cr.fill()
            cr.set_source_rgba(HMDS[0], HMDS[1], HMDS[2], 0.75)
            cr.set_line_width(1.0)
            cr.rectangle(dlz_x, dlz_y, dlz_w, dlz_h)
            cr.stroke()
            # Moving Target Range Caret along DLZ
            r_frac = max(0.0, min(1.0, float(wez_b.get("dlz_norm", 0.5))))
            cy_t = dlz_y + dlz_h * (1.0 - r_frac)
            cr.move_to(dlz_x + dlz_w + 2.0, cy_t)
            cr.line_to(dlz_x + dlz_w + 9.0, cy_t - 4.5)
            cr.line_to(dlz_x + dlz_w + 9.0, cy_t + 4.5)
            cr.close_path()
            cr.set_source_rgba(FROST[0], FROST[1], FROST[2], 0.98)
            cr.fill()
            _txt(dlz_x + 6.0, dlz_y - 5.0, "WEZ", 7.4, CYAN, 0.95, bold=True, align="center")
            _txt(dlz_x + dlz_w + 12.0, cy_t + 3.0, f"{float(wez_b.get('target_range_km', 0.0)):.0f}km", 7.4, FROST, 0.96, bold=True)
            _txt(dlz_x + dlz_w + 12.0, dlz_y + dlz_h - nez_h + 3.0, "NEZ", 7.0, SAGE, 0.92, bold=True)
            _txt(dlz_x + 6.0, dlz_y + dlz_h + 12.0, f"TTI {float(wez_b.get('tti_s', 0.0)):.0f}s", 7.2, AMBER, 0.92, bold=True, align="center")

    # ------------------------------------------------------------------
    # 7. Master Warning Annunciators (G-LOC / 9G LIMIT / SINGULARITY / TOUCHDOWN)
    # ------------------------------------------------------------------
    warn_txt = ""
    warn_col = ROSE
    if tb.get("gloc_warning"):
        warn_txt = "!! PHYSIOLOGICAL G-LOC WARNING · REDUCE G-LOAD !!"
        warn_col = ROSE
    elif cam_mode == 9 and bh.get("regime") == "INTERIOR_SINGULARITY":
        tau_s = float(bh.get("tau_to_singularity_s", 0.0))
        warn_txt = f"!! EVENT HORIZON CROSSED · SPACE-TIME SWAPPED · \u03c4_SING {tau_s:.4f}s (K: RESET) !!"
        warn_col = ROSE
    elif cam_mode == 9 and bh.get("regime") == "PHOTON_SPHERE":
        warn_txt = "PHOTON SPHERE (r = 1.5 Rs) · EXTREME GRAVITATIONAL TIME DILATION"
        warn_col = AMBER
    elif cam_mode == 10 and ld.get("phase") == "TOUCHDOWN":
        warn_txt = f"TOUCHDOWN: {ld.get('touchdown_grade', 'NOMINAL')} ({ld.get('touchdown_vs_ms', 0.0):.2f} m/s) · SHIFT/R: LIFTOFF"
        warn_col = HMDS if "PERFECT" in str(ld.get("touchdown_grade")) or "NOMINAL" in str(ld.get("touchdown_grade")) else AMBER
    elif tb.get("g_limiter_active"):
        warn_txt = "F-35X 9.0G STRUCTURAL LIMITER ACTIVE"
        warn_col = AMBER

    if warn_txt:
        ww = min(640.0, len(warn_txt) * 6.8 + 26.0)
        wx = cx - ww * 0.5
        wy = cp_bottom_y + 6.0
        _rounded_rect(wx, wy, ww, 22.0, 5.0)
        cr.set_source_rgba(0.14 if warn_col == ROSE else 0.03, 0.03, 0.04, 0.86)
        cr.fill_preserve()
        cr.set_source_rgba(*warn_col, 0.95)
        cr.set_line_width(1.4)
        cr.stroke()
        _txt(cx, wy + 15.0, warn_txt, 9.8, warn_col, 1.0, bold=True, align="center")

    # ------------------------------------------------------------------
    # 8. Bottom-Left MFD: Live 4D Minkowski Light-Cone & Mode Science Panel
    # ------------------------------------------------------------------
    mfd_h = 152.0
    bl_w = 408.0
    bl_x = 18.0
    bl_y = h - mfd_h - 14.0
    _draw_obsidian_panel(bl_x, bl_y, bl_w, mfd_h, r=12.0, alpha=0.82 if is_obsidian else 0.78, triad_top=True)

    # 8A. Left Inset: 4D Minkowski / Eddington-Finkelstein Light-Cone Diagram (ct vs r)
    lc_x, lc_y, lc_w, lc_h = bl_x + 12.0, bl_y + 28.0, 112.0, 110.0
    _rounded_rect(lc_x, lc_y, lc_w, lc_h, 8.0)
    cr.set_source_rgba(GLASS_INSET[0], GLASS_INSET[1], GLASS_INSET[2], 0.92)
    cr.fill_preserve()
    cr.set_source_rgba(RIM_COL[0], RIM_COL[1], RIM_COL[2], 0.14 if is_obsidian else 0.50)
    cr.set_line_width(0.9)
    cr.stroke()

    ox = lc_x + lc_w * 0.5
    oy = lc_y + lc_h * 0.82
    tilt_rad = math.radians(float(st.get("light_cone_tilt_deg", 0.0)))
    # Spatial r axis & Time ct axis
    cr.set_source_rgba(*HMDS_D, 0.45)
    cr.set_line_width(0.8)
    cr.move_to(lc_x + 8.0, oy)
    cr.line_to(lc_x + lc_w - 8.0, oy)
    cr.move_to(ox, lc_y + lc_h - 8.0)
    cr.line_to(ox, lc_y + 10.0)
    cr.stroke()

    # Future Light Cone rays (tilting toward radial singularity as gravity rises!)
    cone_len = 66.0
    ang_l = -math.pi * 0.5 - (math.pi * 0.25) - tilt_rad * 0.52
    ang_r = -math.pi * 0.5 + (math.pi * 0.25) - tilt_rad * 0.82
    cr.set_source_rgba(*(ROSE if inv_hor else AMBER), 0.85)
    cr.set_line_width(1.3)
    cr.move_to(ox, oy)
    cr.line_to(ox + math.cos(ang_l) * cone_len, oy + math.sin(ang_l) * cone_len)
    cr.move_to(ox, oy)
    cr.line_to(ox + math.cos(ang_r) * cone_len, oy + math.sin(ang_r) * cone_len)
    cr.stroke()

    # Live Ship 4D Worldline Ribbon inside the light cone
    wl = list(st.get("worldline") or [])
    if len(wl) >= 2:
        cr.set_source_rgba(*CYAN, 0.96)
        cr.set_line_width(1.7)
        for idx, (wr, wct, _wd) in enumerate(wl):
            wx_p = ox + float(wr) * 44.0
            wy_p = oy - float(wct) * 74.0
            if idx == 0:
                cr.move_to(wx_p, wy_p)
            else:
                cr.line_to(wx_p, wy_p)
        cr.stroke()
    _txt(ox + 3.0, lc_y + 14.0, "ct", 8.2, CYAN, 0.95, bold=True)
    _txt(lc_x + lc_w - 14.0, oy - 3.0, "r", 8.2, HMDS, 0.92, bold=True)
    _txt(lc_x + 5.0, lc_y + lc_h - 4.0, f"CONE {float(st.get('light_cone_tilt_deg', 0.0)):02.0f}\u00b0", 7.6, ROSE if inv_hor else AMBER, 0.92, bold=True)

    # 8B. Right Side of Bottom-Left MFD: Active Science / Astrophysics Readout
    tx = bl_x + 134.0
    if cam_mode == 9 and bh:
        _txt(bl_x + 12.0, bl_y + 17.0, f"GR SINGULARITY · {str(bh.get('name', 'SGR A*')).upper()}", 9.6, AMBER, 0.98, bold=True)
        _txt(tx, bl_y + 37.0, f"MASS : {float(bh.get('mass_msun', 0.0)):.3e} M_sun", 9.0, FROST, 0.96, bold=True)
        _txt(tx, bl_y + 53.0, f"R_s  : {float(bh.get('rs_km', 0.0)):.3e} km  (a*={float(bh.get('spin_a_star', 0.0)):.4f})", 8.7, CYAN, 0.94)
        _txt(tx, bl_y + 69.0, f"r_ph : {float(bh.get('r_photon_rs', 1.5)):.2f}Rs  b_sh:{float(bh.get('b_crit_shadow_rs', 2.60)):.2f}Rs", 8.7, HMDS, 0.94)
        _txt(tx, bl_y + 85.0, f"ZAMO : {float(bh.get('omega_zamo', 0.0)):.4f} c/rg  z_g={float(bh.get('z_grav', 0.0)):.3f}", 8.7, FROST, 0.92)
        _txt(tx, bl_y + 101.0, f"TIDAL: {float(bh.get('tidal_g', 0.0)):.2e} g/18m  K={float(bh.get('kretschmann_norm', 0.0)):.1e}", 8.5, ROSE if inv_hor else AMBER, 0.95)
        _txt(tx, bl_y + 118.0, f"REGIME: {bh.get('regime', 'ORBIT')} · 34/34 SYMPY", 8.7, ROSE if inv_hor else HMDS, 0.98, bold=True)
        _txt(tx, bl_y + 136.0, f"SRC: {str(bh.get('catalog', 'EHT'))[:34]}", 8.0, CYAN, 0.86)
    elif cam_mode == 10 and ld:
        _txt(bl_x + 12.0, bl_y + 17.0, f"STOVL LANDING · {str(ld.get('body_name', 'MARS')).upper()}", 9.6, HMDS, 0.98, bold=True)
        lz_lbl = str(ld.get("site_name", "Jezero"))
        if "Antigravity" in lz_lbl:
            lz_lbl = "Antigravity Observatory"
        _txt(tx, bl_y + 37.0, f"LZ   : {lz_lbl[:28]}", 8.9, FROST, 0.96, bold=True)
        _txt(tx, bl_y + 53.0, f"GRAV : {float(ld.get('g_surf_m_s2', 3.72)):.3f} m/s\u00b2 ({float(ld.get('g_surf_earth', 0.38)):.2f}g)", 8.7, CYAN, 0.94)
        _txt(tx, bl_y + 69.0, f"ATMO : {float(ld.get('rho_kg_m3', 0.0)):.4f} kg/m\u00b3  GLIDE:{float(ld.get('glide_deg', 0.0)):.1f}\u00b0", 8.7, HMDS, 0.94)
        _txt(tx, bl_y + 85.0, f"NOZ  : {float(ld.get('nozzle_angle_deg', 90.0)):.0f}\u00b0 STOVL  THR:{float(ld.get('throttle', 0.0))*100:.0f}%", 8.7, AMBER, 0.95)
        _txt(tx, bl_y + 101.0, f"PHASE: {ld.get('phase', 'APPROACH')}  PMP u*:{float(ld.get('pmp_u_mag_ms2', 0.0)):.1f}m/s\u00b2", 8.6, HMDS, 0.96, bold=True)
        _txt(tx, bl_y + 118.0, f"PAD  : X={float(ld.get('x_m', 0.0)):+05.1f}m  ZEM:{float(ld.get('pmp_zem_m', 0.0)):05.1f}m", 8.6, FROST, 0.90)
        _txt(tx, bl_y + 136.0, "KEYS: N:WORLD · G:GEAR · R:LIFTOFF/RESET", 8.0, CYAN, 0.88)
    elif cam_mode == 11 and un:
        _txt(bl_x + 12.0, bl_y + 17.0, f"4D UNIVERSE · SCALE {int(un.get('scale_id', 5))}/8", 9.6, CYAN, 0.98, bold=True)
        u_nm = str(un.get("name", "M31"))
        if "Last-Scattering Surface" in u_nm:
            u_nm = "Planck 2018 CMB Surface"
        _txt(tx, bl_y + 37.0, f"OBJ  : {u_nm[:32]}", 9.0, FROST, 0.98, bold=True)
        _txt(tx, bl_y + 53.0, f"TYPE : {str(un.get('category', ''))[:30]}", 8.6, HMDS, 0.94)
        _txt(tx, bl_y + 69.0, f"DIST : {un.get('dist_str', '')}  z={float(un.get('redshift', 0.0)):.4f}", 8.7, CYAN, 0.95, bold=True)
        _txt(tx, bl_y + 85.0, f"LOOK : {float(un.get('lookback_gyr', 0.0)):.4f} Gyr  T_CMB={float(st.get('cmb_temp_k', 2.73)):.1f}K", 8.6, AMBER, 0.94)
        _txt(tx, bl_y + 101.0, f"EPOCH: {str(st.get('epoch_label', 'Present'))[:30]}", 8.6, HMDS, 0.94)
        _txt(tx, bl_y + 118.0, f"LOG  : {int(un.get('discovered_count', 1))}/{int(un.get('total_landmarks', 17))} VERIFIED LANDMARKS", 8.6, HMDS, 0.96, bold=True)
        _txt(tx, bl_y + 136.0, f"CAT  : {str(un.get('catalog', 'OpenNGC'))[:32]}", 8.0, CYAN, 0.86)
    elif cam_mode == 12 and stn:
        _txt(bl_x + 12.0, bl_y + 17.0, "ORBITAL STATION · COLONIZE THE STARZ", 9.4, CYAN, 0.98, bold=True)
        _txt(tx, bl_y + 37.0, f"HUB  : {str(stn.get('station_name', 'Aetherion Ring'))[:29]}", 8.9, FROST, 0.98, bold=True)
        _txt(tx, bl_y + 53.0, f"ORBIT: {str(stn.get('host_name', 'Earth LEO'))[:29]}", 8.7, CYAN, 0.95)
        _txt(tx, bl_y + 69.0, f"RING : R={float(stn.get('ring_radius_m', 240.0)):.0f}m · {float(stn.get('ring_rpm', 1.92)):.2f}RPM ({float(stn.get('artificial_g', 0.90)):.2f}g)", 8.6, HMDS, 0.95)
        _txt(tx, bl_y + 85.0, f"BAY  : {str(stn.get('dock_bay', 'BAY-01'))[:29]}", 8.6, AMBER, 0.95, bold=True)
        _txt(tx, bl_y + 101.0, f"J2   : \u03a9'={float(stn.get('j2_raan_dot_deg_day', -4.9)):+.2f}\u00b0/d · SSO {float(stn.get('j2_inc_sso_deg', 97.1)):.1f}\u00b0", 8.5, HMDS, 0.95)
        _txt(tx, bl_y + 118.0, f"STATE: {stn.get('phase', 'APPROACH')} · ALIGN {float(stn.get('align_pct', 100.0)):.0f}%", 8.6, FROST, 0.94, bold=True)
        _txt(tx, bl_y + 136.0, "KEYS: N:NEXT ORBIT · ':CO-PILOT · WASD:DOCK", 8.0, CYAN, 0.88)
    else:
        _txt(bl_x + 12.0, bl_y + 17.0, "4D SPACETIME + CONIC FLIGHT PATH", 9.5, HMDS, 0.98, bold=True)
        _txt(tx, bl_y + 37.0, f"ORBIT: {fp.get('orbit_type', 'KEPLERIAN')}  e={float(fp.get('e', 0.0)):.4f}", 8.9, FROST, 0.96, bold=True)
        _txt(tx, bl_y + 53.0, f"a={float(fp.get('a_km', 0.0)):,.0f}km  i={float(fp.get('inc_deg', 0.0)):.1f}\u00b0", 8.7, CYAN, 0.94)
        hoh = fp.get("hohmann") or {}
        if hoh:
            _txt(tx, bl_y + 69.0, f"HOHMANN \u0394v: {float(hoh.get('dv_total_kms', 0.0)):.2f}km/s ({float(hoh.get('tof_days', 0.0)):.0f}d)", 8.7, AMBER, 0.95, bold=True)
        else:
            _txt(tx, bl_y + 69.0, f"PERIOD: {float(fp.get('period_min', 0.0)):.1f} min", 8.7, HMDS, 0.94)
        _txt(tx, bl_y + 85.0, f"TURB : {str(tb.get('turb_source', 'MHD'))[:24]}", 8.6, HMDS, 0.92)
        _txt(tx, bl_y + 101.0, f"EPOCH: {str(st.get('epoch_label', 'Present'))[:28]}", 8.6, CYAN, 0.92)
        _txt(tx, bl_y + 118.0, f"DOPPL: {float(st.get('doppler_ahead', 1.0)):.3f}x  L/L0:{float(st.get('length_contraction', 1.0)):.3f}", 8.5, FROST, 0.90)
        _txt(tx, bl_y + 136.0, "KEYS: ,/. TIME-EPOCH · P:PATH · V:3D CHASE", 8.0, HMDS_D, 0.92)

    # ------------------------------------------------------------------
    # 9. Bottom-Right MFD: Active Fleet Fighter Systems, Live Zaslon-X / AESA Radar Scope & GPU
    # ------------------------------------------------------------------
    br_w = 408.0 if flt else 372.0
    br_x = w - br_w - 18.0
    br_y = h - mfd_h - 14.0
    _draw_obsidian_panel(br_x, br_y, br_w, mfd_h, r=12.0, alpha=0.82 if is_obsidian else 0.78, triad_top=True)

    fbo_w = int(gpu_info.get("draw_w") or gpu_info.get("fbo_w", w))
    fbo_h = int(gpu_info.get("draw_h") or gpu_info.get("fbo_h", h))
    fps = float(gpu_info.get("fps", 0.0))
    ms = float(gpu_info.get("frame_ms", 0.0))
    aud_s = "AUDIO ON" if audio_on else "MUTED"

    # Left text column inside Bottom-Right MFD + Right Live Phased-Array Radar Scope!
    if flt:
        rad_w = 104.0
        rad_h = 108.0
        rad_x = br_x + br_w - rad_w - 10.0
        rad_y = br_y + 28.0
        _rounded_rect(rad_x, rad_y, rad_w, rad_h, 8.0)
        cr.set_source_rgba(GLASS_INSET[0], GLASS_INSET[1], GLASS_INSET[2], 0.94)
        cr.fill_preserve()
        cr.set_source_rgba(HMDS[0], HMDS[1], HMDS[2], 0.34)
        cr.set_line_width(0.9)
        cr.stroke()

        # Radar Range Rings (200 / 400 / 600 km for Zaslon-X!) + Live Azimuth Sweep Beam
        rcx = rad_x + rad_w * 0.5
        rcy = rad_y + rad_h - 12.0
        r_rad = rad_w * 0.45
        for frac in (0.35, 0.68, 1.0):
            cr.new_sub_path()
            cr.arc(rcx, rcy, r_rad * frac, -math.pi * 0.85, -math.pi * 0.15)
            cr.set_source_rgba(HMDS[0], HMDS[1], HMDS[2], 0.28)
            cr.set_line_width(0.7)
            cr.stroke()
        sw_rad = math.radians(float(flt.get("radar_sweep_deg", 0.0))) - math.pi * 0.5
        cr.set_source_rgba(HMDS[0], HMDS[1], HMDS[2], 0.82)
        cr.set_line_width(1.3)
        cr.move_to(rcx, rcy)
        cr.line_to(rcx + math.cos(sw_rad) * r_rad, rcy + math.sin(sw_rad) * r_rad)
        cr.stroke()
        r_max_km = max(100.0, float(flt.get("radar_range_km", 400.0)))
        for tk in list(flt.get("radar_tracks") or []):
            t_ang = math.radians(float(tk.get("az_deg", 0.0))) - math.pi * 0.5
            t_dist = min(0.96, max(0.16, float(tk.get("range_km", 200.0)) / r_max_km))
            bx_r = rcx + math.cos(t_ang) * r_rad * t_dist
            by_r = rcy + math.sin(t_ang) * r_rad * t_dist
            bcol = AMBER if tk.get("locked") else CYAN
            cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.96)
            cr.rectangle(bx_r - 2.3, by_r - 2.3, 4.6, 4.6)
            cr.fill()
        _txt(rad_x + 5.0, rad_y + 11.0, "ANS RECON" if is_sr71 else ("ZASLON-X" if is_mig41 else "AESA"), 7.0 if is_sr71 else 7.2, CYAN if is_sr71 else HMDS, 0.92, bold=True)
        _txt(rad_x + rad_w - 5.0, rad_y + 11.0, f"{r_max_km:.0f}km", 7.2, CYAN, 0.92, align="right")
        _txt(rad_x + rad_w * 0.5, rad_y + rad_h - 3.0, "UNARMED HABU" if is_sr71 else str(flt.get("selected_weapon") or "R-37M")[:15], 6.8 if is_sr71 else 7.1, ROSE if is_sr71 else AMBER, 0.94, bold=True, align="center")

    hdr_full = f"{ac_name.upper()} · {ac_gen.upper()} · VTG v13.0" if is_sr71 else f"{ac_name.upper()} · {ac_gen.upper()} · VTG v10.0"
    hdr_ac = hdr_full if len(hdr_full) <= 44 else f"{ac_name.upper()[:31]} · VTG v{'13' if is_sr71 else '10'}.0"
    _txt(br_x + 12.0, br_y + 19.0, hdr_ac, 9.1, FROST if is_obsidian else HMDS, 0.98, bold=True, sans=True)
    _txt(br_x + 12.0, br_y + 38.0, f"HDR32F : {fbo_w}x{fbo_h} · {fps:04.1f} FPS ({ms:04.1f}ms)", 8.7, CYAN, 0.98, bold=True)
    if flt:
        drv_str = str(flt.get("propulsion_stage") or ("2x J58 TURBORAMJET" if is_sr71 else "TURBOFAN")).replace("PULSE-DETONATION HYPERSONIC", "PULSE-DET HYPERSONIC")[:24]
        _txt(br_x + 12.0, br_y + 54.0, f"DRIVE  : {drv_str}", 8.3, AMBER if is_mig41 else (CYAN if is_sr71 else FROST), 0.95, bold=True)
        _txt(br_x + 12.0, br_y + 70.0, f"CREW   : {ac_helmet} · MAX {float(flt.get('max_g', 3.0 if is_sr71 else 9.0)):.1f}G" if is_sr71 else f"HELMET : {ac_helmet} ({'ON' if helmet_visor_on else 'OFF'}) · MAX {float(flt.get('max_g', 9.0)):.1f}G", 8.2, HMDS, 0.94)
        _txt(br_x + 12.0, br_y + 86.0, f"ENVEL  : M{float(flt.get('max_mach', 3.2 if is_sr71 else 2.8)):.1f} · CEIL {float(flt.get('ceiling_km', 25.9 if is_sr71 else 65.0)):.1f}km · {aud_s}", 8.1, CYAN, 0.92)
        t_sk_br = float(sr71_d.get("nose_temp_k") or flt.get("skin_temp_k", 285.0))
        _txt(br_x + 12.0, br_y + 102.0, f"LOAD   : Gz {gz:+04.1f} · T_SKIN {t_sk_br:.0f}K · RCS {float(flt.get('rcs_dbsm', -20.0)):+.0f}dB", 8.1, g_col, 0.95, bold=True)
        _txt(br_x + 12.0, br_y + 118.0, "KEYS   : CTRL+R:6DOF · SH+D:CHUTE · SH+K:KEDW" if is_sr71 else "FLEET  : F9/F10:JET · J/F4:HELMET · V:CHASE · H:HUD", 7.6 if is_sr71 else 7.8, HMDS_D, 0.92)
    else:
        _txt(br_x + 12.0, br_y + 55.0, f"AIRFRAME: {'3D CHASE (V)' if f35_chase_view else 'CANOPY VISOR (V)'} · {aud_s}", 8.6, FROST, 0.92)
        _txt(br_x + 12.0, br_y + 72.0, f"LOAD/GLC: Gz {gz:+04.1f} · GREY {float(tb.get('greyout_level', 0.0))*100:02.0f}% · RED {float(tb.get('redout_level', 0.0))*100:02.0f}%", 8.5, g_col, 0.96, bold=True)
        _txt(br_x + 12.0, br_y + 89.0, f"SPACETIME: c\u00b7t={float(st.get('ct_distance_ls', 0.0)):06.1f} ls · dr={float(st.get('spatial_distance_ls', 0.0)):06.2f} ls", 8.4, CYAN, 0.92)
        _txt(br_x + 12.0, br_y + 106.0, "MODES   : 9:SOLAR · 0:BH · -:LAND · =:UNI · \\:STN", 8.0, HMDS_D, 0.94)
        _txt(br_x + 12.0, br_y + 122.0, "CONTROLS: WASD/DRAG · ,/. TIME · ':COPILOT · I:DIVE", 8.0, HMDS_D, 0.92)
    if is_obsidian:
        _txt(br_x + 12.0, br_y + 140.0, "Nuclide Research", 8.4, FROST, 0.96, bold=True, sans=True)
        _txt(br_x + 106.0, br_y + 140.0, "|", 8.8, TRIAD_BLUE, 0.98, bold=True)
        _txt(br_x + 112.0, br_y + 140.0, "|", 8.8, TRIAD_WHITE, 0.98, bold=True)
        _txt(br_x + 118.0, br_y + 140.0, "|", 8.8, TRIAD_PINK, 0.98, bold=True)
        _txt(br_x + 130.0, br_y + 140.0, "· ADVISORY NON-CLINICAL", 7.8, HMDS_D, 0.88)
    else:
        _txt(br_x + 12.0, br_y + 139.0, "Nuclide Research ||| · ADVISORY NON-CLINICAL", 8.3, HMDS, 0.92, bold=True)

    # Live VTG v9.2 All-Female Valkyrie Wing Air-to-Air Dogfight HUD Overlay (Suppressed on unarmed SR-71A!)
    df_inf = dict(dogfight_info or {})
    df_ov = dict(dogfight_overlay or {})
    if cam_mode != 13 and not is_sr71 and df_inf.get("active"):
        # 1. Glowing 3D Cannon Tracer Streaks & Fox-2/Bandit Missile Trails
        for tx0, ty0, tx1, ty1 in list(df_ov.get("tracers") or []):
            cr.move_to(float(tx0), float(ty0))
            cr.line_to(float(tx1), float(ty1))
            _stroke_glow(AMBER, lw=2.2, alpha=0.95)
        for ms_d in list(df_ov.get("missiles") or []):
            pts_m = list(ms_d.get("pts") or [])
            if len(pts_m) >= 2:
                mcol = CYAN if ms_d.get("friendly") else ROSE
                cr.move_to(float(pts_m[0][0]), float(pts_m[0][1]))
                for mx_p, my_p in pts_m[1:]:
                    cr.line_to(float(mx_p), float(my_p))
                _stroke_glow(mcol, lw=2.0, alpha=0.92)

        # 2. Live 3D Enemy Bandit Target Boxes + LCOS Ballistic Lead Pipper!
        for bd in list(df_ov.get("bandits") or []):
            bx_d = float(bd["sx"])
            by_d = float(bd["sy"])
            is_lk = bool(bd.get("locked"))
            in_gun = bool(bd.get("in_gun_wez"))
            bcol = AMBER if is_lk else ROSE
            sz = 14.0 if is_lk else 10.0
            cr.save()
            cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.94)
            cr.set_line_width(1.6 if is_lk else 1.1)
            cr.rectangle(bx_d - sz, by_d - sz, sz * 2.0, sz * 2.0)
            cr.stroke()
            # Bandit structural HP bar directly above diamond
            hp_f = max(0.0, min(1.0, float(bd.get("hp", 100.0)) / 100.0))
            cr.set_source_rgba(0.10, 0.14, 0.22, 0.85)
            cr.rectangle(bx_d - sz, by_d - sz - 6.0, sz * 2.0, 3.5)
            cr.fill()
            cr.set_source_rgba(SAGE[0] if hp_f > 0.5 else ROSE[0], SAGE[1] if hp_f > 0.5 else ROSE[1], SAGE[2] if hp_f > 0.5 else ROSE[2], 0.95)
            cr.rectangle(bx_d - sz, by_d - sz - 6.0, sz * 2.0 * hp_f, 3.5)
            cr.fill()
            _txt(bx_d + sz + 6.0, by_d - 4.0, f"{bd['callsign']} · {bd['aircraft_label']} · {float(bd['range_m']):.0f}m", 8.0, bcol, 0.98, bold=True)
            _txt(bx_d + sz + 6.0, by_d + 8.0, f"{bd['pilot_name']} · {bd['bfm_state']}", 7.1, FROST, 0.88)
            # Exact LCOS Predictive Gun Lead Pipper (sharpened by Kloster Precision Intuition!)
            pip = bd.get("pipper_xy")
            if is_lk and pip is not None:
                px_l, py_l = float(pip[0]), float(pip[1])
                pcol = HMDS if in_gun else CYAN
                cr.set_dash([3.0, 3.0])
                cr.set_source_rgba(pcol[0], pcol[1], pcol[2], 0.65)
                cr.set_line_width(1.0)
                cr.move_to(bx_d, by_d)
                cr.line_to(px_l, py_l)
                cr.stroke()
                cr.set_dash([])
                cr.new_sub_path()
                cr.arc(px_l, py_l, 9.5, 0.0, 2.0 * math.pi)
                _stroke_glow(pcol, lw=1.6, alpha=0.95)
                _txt(px_l + 12.0, py_l + 3.0, "GUNS LEAD" if in_gun else "LEAD", 7.2, pcol, 0.95, bold=True)
            cr.restore()

        # 3. Obsidian Valkyrie Wing All-Female Dogfight Scoreboard + Boyd P_s & Kloster Intuition Card
        df_w = 342.0
        df_h = 104.0
        df_x = 18.0
        df_y = h - mfd_h - df_h - 24.0
        _draw_obsidian_panel(df_x, df_y, df_w, df_h, r=11.0, alpha=0.84, triad_top=True, accent_border=ROSE if df_inf.get("incoming_missile") else CYAN, border_alpha=0.68)
        pil_d = dict(df_inf.get("pilot") or {})
        em_d = dict(df_inf.get("boyd_em") or {})
        int_d = dict(df_inf.get("intuition") or {})
        _txt(df_x + 12.0, df_y + 18.0, f"VALKYRIE WING · {pil_d.get('rank', 'Cmdr.')} {pil_d.get('name', 'Astrid Lindholm')} ({pil_d.get('callsign', 'VALKYRIE-1')})", 8.0, ROSE, 0.98, bold=True)
        _txt(df_x + 12.0, df_y + 34.0, f"WAVE {int(df_inf.get('wave', 1))} · KILLS {int(df_inf.get('kills', 0))} · BANDITS {int(df_inf.get('alive_bandits', 0))} · HP {float(df_inf.get('player_hp', 100.0)):.0f}%", 8.0, FROST, 0.96, bold=True)
        _txt(df_x + 12.0, df_y + 50.0, f"BOYD Ps {float(em_d.get('p_s_ms', 0.0)):+.1f}m/s · Vc {float(em_d.get('v_corner_kt', 420.0)):.0f}kt · GUNS {int(df_inf.get('gun_ammo', 940))} · FOX2 {int(df_inf.get('fox2_ammo', 8))} · FLR {int(df_inf.get('flare_ammo', 60))}", 7.3, CYAN, 0.94)
        _txt(df_x + 12.0, df_y + 66.0, f"INTUITION [A_t={int(int_d.get('a_tau', 1))} P4={float(int_d.get('phi4', 0.94)):.2f}]: {str(int_d.get('recommended_bfm', 'GUNS'))}", 7.7, HMDS, 0.96, bold=True)
        _txt(df_x + 12.0, df_y + 82.0, str(int_d.get("cue") or "F:GUNS · F3:FOX-2 · X:FLARES · F12:TOGGLE")[:52], 7.4, AMBER if df_inf.get("incoming_missile") else FROST, 0.94)
        kb = str(df_inf.get("kill_banner") or "")
        if kb:
            _txt(df_x + 12.0, df_y + 96.0, kb[:52], 7.6, SAGE, 0.98, bold=True)
        else:
            _txt(df_x + 12.0, df_y + 96.0, "KEYS: F:20mm GUNS · F3:FOX-2 · X:FLARES · F12:DOGFIGHT", 7.0, HMDS_D, 0.88)

        # Flashing Incoming Missile Warning (MAW) Banner!
        if df_inf.get("incoming_missile"):
            maw = "!! MISSILE INBOUND · BREAK 9G & POP FLARES [X] !!"
            mw = 430.0
            _draw_obsidian_panel(cx - mw * 0.5, 102.0, mw, 26.0, r=13.0, alpha=0.90, accent_border=ROSE, border_alpha=0.95)
            _txt(cx, 119.0, maw, 9.6, ROSE, 1.0, bold=True, align="center")

    # Live Phone 3D VR Headset Telemetry Sync Pill + Off-Boresight Gaze Reticle (Upper-Left)
    vri = dict(vr_info or {})
    if vri.get("active") or vri.get("vr_active"):
        vr_is_3d = bool(vri.get("sbs_3d", True))
        vr_y = float(vri.get("head_yaw_deg", 0.0))
        vr_p = float(vri.get("head_pitch_deg", 0.0))
        vr_r = float(vri.get("head_roll_deg", 0.0))
        vr_ipd = float(vri.get("ipd_mm", 64.0))
        vr_lock = str(vri.get("hms_lock_id") or "")
        vp_w = 322.0
        vp_h = 50.0
        vp_x = 18.0
        vp_y = 48.0
        vr_col = (0.196, 0.965, 0.620) if vr_is_3d else CYAN
        _draw_obsidian_panel(vp_x, vp_y, vp_w, vp_h, r=10.0, alpha=0.84, triad_top=True, accent_border=vr_col, border_alpha=0.68)
        v_hdr = f"PHONE VR HEADSET SYNC · {'3D SBS' if vr_is_3d else 'MONO HUD'} · IPD {vr_ipd:.0f}mm"
        _txt(vp_x + 11.0, vp_y + 18.0, v_hdr, 8.3, vr_col, 0.98, bold=True)
        v_sub = f"HEAD Y:{vr_y:+05.1f}\u00b0 P:{vr_p:+05.1f}\u00b0 R:{vr_r:+05.1f}\u00b0" + (f" · HMS {vr_lock}" if vr_lock else " · 34/34 SYMPY")
        _txt(vp_x + 11.0, vp_y + 36.0, v_sub, 8.0, AMBER if vr_lock else FROST, 0.96, bold=True)

        # Off-Boresight VR Headset Gaze Reticle Diamond projected on Desktop Canopy!
        gx_vr = max(140.0, min(w - 140.0, cx + vr_y * (w * 0.0085)))
        gy_vr = max(108.0, min(h - 190.0, cy - vr_p * (h * 0.0140)))
        cr.save()
        cr.set_source_rgba(vr_col[0], vr_col[1], vr_col[2], 0.92)
        cr.set_line_width(1.4)
        cr.move_to(gx_vr, gy_vr - 11.0)
        cr.line_to(gx_vr + 11.0, gy_vr)
        cr.line_to(gx_vr, gy_vr + 11.0)
        cr.line_to(gx_vr - 11.0, gy_vr)
        cr.close_path()
        cr.stroke()
        _txt(gx_vr + 14.0, gy_vr + 3.0, f"VR GAZE ({vr_y:+.0f}\u00b0,{vr_p:+.0f}\u00b0)", 7.6, vr_col, 0.94, bold=True)
        cr.restore()

    # Obsidian Scannable Phone QR + 3D VR Headset Pairing Card (when toggled via Phone QR or --vr-hud)
    if show_phone_qr and phone_qr_matrix:
        n_mod = len(phone_qr_matrix)
        if n_mod > 0:
            qr_px = 148.0
            card_w = 210.0
            card_h = 228.0
            card_x = 18.0
            card_y = 108.0 if (vri.get("active") or vri.get("vr_active")) else 58.0
            _draw_obsidian_panel(card_x, card_y, card_w, card_h, r=12.0, alpha=0.92, triad_top=True, accent_border=CYAN, border_alpha=0.72)
            _txt(card_x + card_w * 0.5, card_y + 18.0, "PHONE MiG-41 3D VR & PAD", 8.5, CYAN, 0.98, bold=True, align="center")
            qx0 = card_x + (card_w - qr_px) * 0.5
            qy0 = card_y + 26.0
            cr.set_source_rgba(0.98, 0.99, 1.0, 0.98)
            cr.rectangle(qx0 - 4.0, qy0 - 4.0, qr_px + 8.0, qr_px + 8.0)
            cr.fill()
            cell = qr_px / float(n_mod)
            cr.set_source_rgba(0.03, 0.05, 0.09, 1.0)
            for rr_i, row in enumerate(phone_qr_matrix):
                for cc_i, dark in enumerate(row):
                    if dark:
                        cr.rectangle(qx0 + cc_i * cell, qy0 + rr_i * cell, cell + 0.25, cell + 0.25)
            cr.fill()
            p_inf = dict(phone_info or {})
            _txt(card_x + card_w * 0.5, qy0 + qr_px + 18.0, str(p_inf.get("short_host") or "LAN :8795"), 8.0, FROST, 0.96, bold=True, align="center")
            _txt(card_x + card_w * 0.5, qy0 + qr_px + 32.0, "TAP [3D VR HEADSET] OR /vr/", 7.2, HMDS, 0.94, bold=True, align="center")
            _txt(card_x + card_w * 0.5, qy0 + qr_px + 44.0, f"LINKED: {int(p_inf.get('connected_phones', 0))} · CARDBOARD SBS", 7.0, HMDS_D, 0.90, align="center")

    # Live In-Game Voice & Text Comms Feed (Upper-Left, Non-Overlapping across all flight modes!)
    comms_bottom_y = 0.0
    if cm and (cm.get("mic_recording") or cm.get("speaking_companion") or int(cm.get("total_messages", 0)) >= 2):
        comms_bottom_y = _draw_comms_feed(18.0, 344.0 if (show_phone_qr and phone_qr_matrix) else 108.0, min(355.0, w * 0.28))

    # ------------------------------------------------------------------
    # SR-71A "Habu" Cockpit / RSO Stratospheric HUD Panel (Upper-Right, Zero Overlap!)
    # ------------------------------------------------------------------
    def _extract_pilot_physiology() -> dict[str, Any]:
        for src_d in (sr71_d, sixdof_d, flt, cop, df_inf):
            if not src_d:
                continue
            nested = src_d.get("pilot_physiology") or src_d.get("physiology")
            if isinstance(nested, Mapping) and nested:
                return dict(nested)
        phys_keys = ("reflex_ms", "agsm_breath_hold_s", "icarus_grit", "endurance_pct", "endurance_stamina", "accuracy_score", "accuracy_pct", "surgical_accuracy", "g_loc_margin", "pressure_suit", "suit")
        collected: dict[str, Any] = {}
        for src_d in (sr71_d, sixdof_d, flt, tb, cop):
            for pk in phys_keys:
                if pk in src_d and src_d[pk] is not None and pk not in collected:
                    collected[pk] = src_d[pk]
        return collected

    phys_d = _extract_pilot_physiology()
    sr_panel_bottom_y = 0.0
    if is_sr71 and cam_mode != 13 and not minimal_hud:
        sr_w = min(356.0, max(284.0, w - (rt_x + rt_w) - 26.0))
        sr_x = w - sr_w - 18.0
        sr_y = 66.0 if (helmet_visor_on or not f35_chase_view) else 14.0
        sr_fs = 7.3 if sr_w >= 316.0 else 6.8

        # J58 Inlet Spike, Margin & Unstart / DAFIC State
        l_spk = float(sr71_d.get("spike_left_in", sr71_d.get("left_spike_in", sr71_d.get("l_spike_in", flt.get("inlet_spike_in", 0.0)))))
        r_spk = float(sr71_d.get("spike_right_in", sr71_d.get("right_spike_in", sr71_d.get("r_spike_in", l_spk))))
        marg_l = float(sr71_d.get("shock_margin_left", sr71_d.get("normal_shock_margin", sr71_d.get("shock_margin", 0.14))))
        marg_r = float(sr71_d.get("shock_margin_right", marg_l))
        marg_pct = min(marg_l, marg_r) * (100.0 if abs(min(marg_l, marg_r)) <= 1.5 else 1.0)
        unstart_on = bool(sr71_d.get("unstart_active", False))
        dafic_on = bool(sr71_d.get("dafic_restarting", False))
        raw_inlet = str(sr71_d.get("inlet_status") or sr71_d.get("unstart_status") or sr71_d.get("dafic_state") or "").strip().upper()
        if raw_inlet:
            inlet_badge = raw_inlet
        elif unstart_on:
            u_side = str(sr71_d.get("unstart_side") or "L").upper()
            inlet_badge = f"UNSTART {u_side}"
        elif dafic_on:
            inlet_badge = "DAFIC RESTART"
        else:
            inlet_badge = "SHOCK LOCKED"
        inlet_col = ROSE if ("UNSTART" in inlet_badge) else (AMBER if ("DAFIC" in inlet_badge) else SAGE)

        # Forward Bypass & Tertiary Doors
        fwd_byp = float(sr71_d.get("forward_bypass_pct", sr71_d.get("fwd_bypass_pct", 18.0)))
        tert_val = sr71_d.get("tertiary_doors_open", sr71_d.get("tertiary_doors", False))
        if isinstance(tert_val, str):
            tert_str = tert_val.strip().upper()
        else:
            tert_str = "OPEN" if bool(tert_val) else "CLOSED"

        # CIT vs 427 C redline
        cit_c = float(sr71_d.get("cit_c", sr71_d.get("cit_deg_c", 240.0)))
        cit_red = float(sr71_d.get("cit_redline_c", 427.0))
        cit_col = ROSE if cit_c >= cit_red else (AMBER if cit_c >= cit_red - 35.0 else CYAN)

        # Skin Temp & Thermal Elongation
        nose_k = float(sr71_d.get("nose_temp_k", flt.get("skin_temp_k", 590.0)))
        nose_c = float(sr71_d.get("nose_temp_c", nose_k - 273.15))
        chine_k = float(sr71_d.get("chine_temp_k", max(220.0, nose_k * 0.91)))
        stretch_in = float(sr71_d.get("thermal_stretch_in", sr71_d.get("thermal_elongation_in", sr71_d.get("elongation_in", 0.0))))

        # TEB Shots & Emerald Flash
        teb_l = int(sr71_d.get("teb_shots_left", sr71_d.get("teb_left", 16)))
        teb_r = int(sr71_d.get("teb_shots_right", sr71_d.get("teb_right", 16)))
        teb_max = int(sr71_d.get("teb_max", 16))
        teb_flash = bool(sr71_d.get("teb_flash", sr71_d.get("teb_flash_active", False))) or float(sr71_d.get("teb_flash_level", 0.0)) > 0.05

        # JP-7 Fuel & CG % MAC
        jp7_lb = float(sr71_d.get("jp7_fuel_lb", sr71_d.get("fuel_lb", 72000.0)))
        jp7_pct = float(sr71_d.get("jp7_fuel_pct", sr71_d.get("fuel_pct", (jp7_lb / 80000.0) * 100.0)))
        cg_mac = float(sr71_d.get("cg_mac_pct", sr71_d.get("cg_pct_mac", sr71_d.get("cg_mac", 24.1))))

        # ANS Star-Lock
        ans_star = str(sr71_d.get("ans_star", sr71_d.get("ans_star_lock", sr71_d.get("star_lock", "SIRIUS")))).upper()
        ans_cep = float(sr71_d.get("ans_cep_m", sr71_d.get("cep_m", 64.0)))
        ans_locked = bool(sr71_d.get("ans_locked", True))

        # USA Female Crew Callsigns & Radio Callout
        plt_cs = str(sr71_d.get("crew_pilot_callsign", "HABU-1")).upper()
        rso_cs = str(sr71_d.get("crew_rso_callsign", "ASTRO-1")).upper()
        crew_ctry = str(sr71_d.get("crew_country", "USA")).upper()
        callout_txt = str(sr71_d.get("crew_callout") or sr71_d.get("radio_callout") or "").strip()

        has_phys_sr = bool(phys_d)
        has_callout = bool(callout_txt)
        sr_h = 194.0 + (28.0 if has_phys_sr else 0.0) + (15.0 if has_callout else 0.0)
        # Ensure zero overlap with bottom-right MFD
        if sr_y + sr_h > br_y - 8.0:
            sr_h = max(180.0, br_y - sr_y - 8.0)

        sr_border = ROSE if (unstart_on or cit_c >= cit_red) else (SAGE if teb_flash else CYAN)
        _draw_obsidian_panel(
            sr_x,
            sr_y,
            sr_w,
            sr_h,
            r=11.0,
            alpha=0.86,
            triad_top=True,
            accent_border=sr_border,
            border_alpha=0.78 if unstart_on else 0.45,
        )

        _txt(sr_x + 12.0, sr_y + 18.0, "SR-71A HABU · STRATOSPHERIC RSO", 8.2 if sr_w >= 316.0 else 7.5, CYAN, 0.98, bold=True, sans=True)
        _txt(sr_x + sr_w - 12.0, sr_y + 18.0, f"{crew_ctry} · {plt_cs}/{rso_cs}", 7.4, ROSE, 0.98, bold=True, align="right")

        yy = sr_y + 34.0
        _txt(sr_x + 12.0, yy, f"SPIKE : L {l_spk:04.1f}\"  R {r_spk:04.1f}\" (0-26 in)", sr_fs, FROST, 0.96, bold=True)
        yy += 14.5
        _txt(sr_x + 12.0, yy, f"SHOCK : MARG {marg_pct:+05.1f}% · [{inlet_badge}]", sr_fs, inlet_col, 0.98, bold=True)
        yy += 14.5
        _txt(sr_x + 12.0, yy, f"BYPASS: FWD {fwd_byp:03.0f}% · TERTIARY {tert_str}", sr_fs, HMDS, 0.94)
        yy += 14.5
        # CIT + Redline Bar (427 C)
        _txt(sr_x + 12.0, yy, f"CIT   : {cit_c:03.0f} C / {cit_red:.0f} C REDLINE", sr_fs, cit_col, 0.98, bold=True)
        bar_x0 = sr_x + 12.0
        bar_w0 = sr_w - 24.0
        bar_y0 = yy + 4.5
        cr.set_source_rgba(0.14, 0.16, 0.22, 0.92)
        cr.rectangle(bar_x0, bar_y0, bar_w0, 4.5)
        cr.fill()
        cit_frac = max(0.0, min(1.0, cit_c / 460.0))
        cr.set_source_rgba(cit_col[0], cit_col[1], cit_col[2], 0.96)
        cr.rectangle(bar_x0, bar_y0, bar_w0 * cit_frac, 4.5)
        cr.fill()
        red_x = bar_x0 + bar_w0 * min(1.0, cit_red / 460.0)
        cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.98)
        cr.rectangle(red_x - 1.0, bar_y0 - 2.0, 2.0, 8.5)
        cr.fill()
        yy += 19.5

        _txt(sr_x + 12.0, yy, f"SKIN  : NOSE {nose_k:03.0f}K ({nose_c:03.0f}C) · CHINE {chine_k:03.0f}K", sr_fs, AMBER if nose_k >= 750.0 else FROST, 0.95)
        yy += 14.5
        _txt(sr_x + 12.0, yy, f"THERM : STRETCH +{stretch_in:04.2f} in · EPS 0.85 TI-BETA", sr_fs, CYAN, 0.94)
        yy += 14.5
        teb_tag = "TEB FLASH!" if teb_flash else "READY"
        teb_col = SAGE if teb_flash else (AMBER if min(teb_l, teb_r) <= 3 else HMDS)
        _txt(sr_x + 12.0, yy, f"TEB   : L {teb_l:02d}/{teb_max} | R {teb_r:02d}/{teb_max} · {teb_tag}", sr_fs, teb_col, 0.98, bold=teb_flash)
        yy += 14.5
        _txt(sr_x + 12.0, yy, f"JP-7  : {jp7_lb:,.0f} lb ({jp7_pct:02.0f}%) · CG {cg_mac:04.1f}% MAC", sr_fs, FROST, 0.94)
        yy += 14.5
        ans_tag = f"LOCK (CEP {ans_cep:.0f}m)" if ans_locked else "ACQUIRING"
        _txt(sr_x + 12.0, yy, f"ANS   : {ans_star} {ans_tag}", sr_fs, SAGE if (ans_locked and ans_cep < 90.0) else AMBER, 0.96, bold=True)
        yy += 14.5

        if has_phys_sr and yy + 24.0 < sr_y + sr_h - 14.0:
            rfx_ms = float(phys_d.get("reflex_ms", 118.0))
            agsm_s = float(phys_d.get("agsm_breath_hold_s", 180.0))
            _end_raw = phys_d.get("endurance_pct")
            if _end_raw is None:
                _st = float(phys_d.get("endurance_stamina", 0.992))
                end_pct = _st * 100.0 if _st <= 1.5 else _st
            else:
                end_pct = float(_end_raw)
            _acc_raw = phys_d.get("accuracy_pct", phys_d.get("accuracy_score"))
            if _acc_raw is None:
                _sa = float(phys_d.get("surgical_accuracy", 0.991))
                acc_pct = _sa * 100.0 if _sa <= 1.5 else _sa
            else:
                acc_pct = float(_acc_raw)
            suit_s = str(phys_d.get("pressure_suit") or str(phys_d.get("suit") or "S1030").split()[0]).upper()
            _txt(sr_x + 12.0, yy, f"GRIT  : REFLEX {rfx_ms:.0f}ms · AGSM {agsm_s:.0f}s · {suit_s}", sr_fs - 0.3, ROSE, 0.96, bold=True)
            yy += 13.5
            _txt(sr_x + 12.0, yy, f"USA   : END {end_pct:.1f}% · ACC {acc_pct:.1f}% · ICARUS GRIT", sr_fs - 0.3, CYAN, 0.94)
            yy += 13.5

        if has_callout and yy + 10.0 < sr_y + sr_h - 12.0:
            max_c_len = max(32, int((sr_w - 24.0) / 4.4))
            c_disp = callout_txt if len(callout_txt) <= max_c_len else (callout_txt[: max_c_len - 3].rstrip() + "...")
            _txt(sr_x + 12.0, yy, c_disp, sr_fs - 0.3, FROST, 0.94, bold=True)

        _txt(sr_x + 12.0, sr_y + sr_h - 7.0, "UNARMED RECON · 0 MISSILES · SIM ONLY", 6.7, HMDS_D, 0.88)
        sr_panel_bottom_y = sr_y + sr_h

    # ------------------------------------------------------------------
    # Real 6-DOF Aerodynamics & Edwards AFB KEDW 22L/04R ILS Panel (Left Side)
    # ------------------------------------------------------------------
    sd_panel_bottom_y = 0.0
    if sixdof_d and cam_mode != 13 and not minimal_hud:
        sd_w = min(338.0, max(262.0, lt_x - 28.0))
        sd_x = 18.0
        sd_y = 108.0 if (vri.get("active") or vri.get("vr_active")) else max(84.0, cp_bottom_y + 8.0)
        if show_phone_qr and phone_qr_matrix:
            qr_bottom = (108.0 if (vri.get("active") or vri.get("vr_active")) else 58.0) + 236.0
            sd_y = max(sd_y, qr_bottom)
        if comms_bottom_y > 0.0:
            sd_y = max(sd_y, comms_bottom_y + 10.0)

        sd_fs = 7.2 if sd_w >= 304.0 else 6.7
        has_phys_sd = bool(phys_d) and not is_sr71
        sd_h = 164.0 + (26.0 if has_phys_sd else 0.0)
        _has_form_left = bool(formation_info and formation_info.get("active") and not minimal_hud and w >= 960 and not (dogfight_info and dogfight_info.get("active")))
        _has_mp_left = bool(mp_info and not minimal_hud and w >= 960 and not (dogfight_info and dogfight_info.get("active")))
        _left_bottom_lim = bl_y - 8.0 - (54.0 if _has_form_left else 0.0) - (54.0 if _has_mp_left else 0.0)
        if sd_y + sd_h > _left_bottom_lim:
            sd_y = max(54.0, _left_bottom_lim - sd_h)

        mode_raw = str(sixdof_d.get("physics_mode") or sixdof_d.get("mode") or "real_6dof").strip().lower()
        is_real_6dof = mode_raw in ("real_6dof", "real", "6dof", "true", "1")
        mode_badge = "REAL 6-DOF" if is_real_6dof else "ARCADE"
        mode_col = CYAN if is_real_6dof else AMBER

        _draw_obsidian_panel(
            sd_x,
            sd_y,
            sd_w,
            sd_h,
            r=11.0,
            alpha=0.84,
            triad_top=True,
            accent_border=mode_col,
            border_alpha=0.55,
        )
        _txt(sd_x + 11.0, sd_y + 17.0, "6-DOF FLIGHT VECTOR & KEDW", 8.0 if sd_w >= 304.0 else 7.3, FROST, 0.98, bold=True, sans=True)
        # Mode pill badge on top right of panel
        _draw_obsidian_panel(sd_x + sd_w - 86.0, sd_y + 6.0, 76.0, 16.0, r=5.0, alpha=0.92, accent_border=mode_col, border_alpha=0.82)
        _txt(sd_x + sd_w - 48.0, sd_y + 17.0, mode_badge, 7.0, mode_col, 0.98, bold=True, align="center")

        aoa_d = float(sixdof_d.get("alpha_deg", sixdof_d.get("aoa_deg", 0.0)))
        beta_d = float(sixdof_d.get("beta_deg", 0.0))
        gamma_d = float(sixdof_d.get("gamma_deg", 0.0))
        keas = float(sixdof_d.get("keas", 0.0))
        kias = float(sixdof_d.get("kias", keas))
        ktas = float(sixdof_d.get("ktas", keas))
        mach_6 = float(sixdof_d.get("mach", float(state.get("mach", 0.0))))
        stall_m = float(sixdof_d.get("stall_margin_kt", 0.0))
        coffin_m = float(sixdof_d.get("coffin_margin_mach", sixdof_d.get("coffin_corner_margin_mach", 0.35)))
        gear_on = bool(sixdof_d.get("gear_deployed", float(sixdof_d.get("gear_frac", 0.0)) > 0.5))
        gear_s = str(sixdof_d.get("gear_state") or ("DN" if gear_on else "UP")).upper()
        chute_on = bool(sixdof_d.get("chute_deployed", float(sixdof_d.get("chute_frac", 0.0)) > 0.1))
        chute_s = str(sixdof_d.get("chute_state") or ("DEPLOYED" if chute_on else "STOWED")).upper()

        yy_s = sd_y + 33.0
        _txt(sd_x + 11.0, yy_s, f"ATT : AoA {aoa_d:+04.1f}\u00b0  BETA {beta_d:+04.1f}\u00b0  GAM {gamma_d:+04.1f}\u00b0", sd_fs, FROST, 0.96, bold=True)
        yy_s += 14.0
        _txt(sd_x + 11.0, yy_s, f"SPD : KEAS {keas:03.0f} · KIAS {kias:03.0f} · KTAS {ktas:04.0f} · M{mach_6:04.2f}", sd_fs, CYAN, 0.95)
        yy_s += 14.0
        env_col = ROSE if (stall_m < 15.0 or coffin_m < 0.08) else (AMBER if (stall_m < 35.0 or coffin_m < 0.15) else SAGE)
        _txt(sd_x + 11.0, yy_s, f"MARG: STALL {stall_m:+.0f}kt · COFFIN {coffin_m:+.2f}M", sd_fs, env_col, 0.96, bold=True)
        yy_s += 14.0
        _txt(sd_x + 11.0, yy_s, f"CFG : GEAR {gear_s} · CHUTE {chute_s}", sd_fs, AMBER if chute_on else HMDS, 0.94, bold=chute_on)
        yy_s += 14.0

        if has_phys_sd:
            rfx_ms = float(phys_d.get("reflex_ms", 118.0))
            agsm_s = float(phys_d.get("agsm_breath_hold_s", 180.0))
            _end_raw = phys_d.get("endurance_pct")
            if _end_raw is None:
                _st = float(phys_d.get("endurance_stamina", 0.992))
                end_pct = _st * 100.0 if _st <= 1.5 else _st
            else:
                end_pct = float(_end_raw)
            _acc_raw = phys_d.get("accuracy_pct", phys_d.get("accuracy_score"))
            if _acc_raw is None:
                _sa = float(phys_d.get("surgical_accuracy", 0.991))
                acc_pct = _sa * 100.0 if _sa <= 1.5 else _sa
            else:
                acc_pct = float(_acc_raw)
            _txt(sd_x + 11.0, yy_s, f"USA : REFLEX {rfx_ms:.0f}ms · AGSM {agsm_s:.0f}s · ICARUS GRIT", sd_fs - 0.3, ROSE, 0.96, bold=True)
            yy_s += 13.0
            _txt(sd_x + 11.0, yy_s, f"PERF: END {end_pct:.1f}% · SURGICAL ACC {acc_pct:.1f}%", sd_fs - 0.3, CYAN, 0.92)
            yy_s += 13.0

        # Edwards AFB KEDW 22L/04R ILS Glideslope/Localizer Needles & Runway Readout
        ils_y = yy_s + 2.0
        ils_h = max(56.0, sd_y + sd_h - ils_y - 10.0)
        _rounded_rect(sd_x + 9.0, ils_y, sd_w - 18.0, ils_h, 7.0)
        cr.set_source_rgba(GLASS_INSET[0], GLASS_INSET[1], GLASS_INSET[2], 0.94)
        cr.fill_preserve()
        cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.30)
        cr.set_line_width(0.9)
        cr.stroke()

        rwy_id = str(sixdof_d.get("kedw_runway", "22L/04R")).upper()
        rwy_elev = int(round(float(sixdof_d.get("kedw_elev_ft", 2311.0))))
        if "kedw_dist_nm" in sixdof_d:
            dist_s = f"{float(sixdof_d['kedw_dist_nm']):.1f} NM"
        elif "kedw_dist_km" in sixdof_d:
            dist_s = f"{float(sixdof_d['kedw_dist_km']):.1f} km"
        elif "runway_dist_m" in sixdof_d:
            dm = float(sixdof_d["runway_dist_m"])
            dist_s = f"{dm / 1852.0:.1f} NM" if dm >= 1852.0 else f"{dm:.0f} m"
        else:
            dist_s = "0.0 NM"
        loc_dots = max(-2.0, min(2.0, float(sixdof_d.get("loc_dev_dots", sixdof_d.get("ils_loc_dots", 0.0)))))
        gs_dots = max(-2.0, min(2.0, float(sixdof_d.get("gs_dev_dots", sixdof_d.get("ils_gs_dots", 0.0)))))

        # Left text side of KEDW ILS inset
        _txt(sd_x + 17.0, ils_y + 15.0, f"KEDW {rwy_id} · {rwy_elev:,} ft MSL", sd_fs, FROST, 0.98, bold=True)
        _txt(sd_x + 17.0, ils_y + 30.0, f"RWY DIST : {dist_s}", sd_fs, CYAN, 0.96, bold=True)
        _txt(sd_x + 17.0, ils_y + 44.0, f"LOC {loc_dots:+.1f}d · GS {gs_dots:+.1f}d", sd_fs - 0.2, SAGE if (abs(loc_dots) < 0.5 and abs(gs_dots) < 0.5) else AMBER, 0.94, bold=True)

        # Right miniature ILS Localizer/Glideslope Needle Crosshair Box
        ib_s = min(46.0, ils_h - 10.0)
        ib_x = sd_x + sd_w - 18.0 - ib_s
        ib_y = ils_y + (ils_h - ib_s) * 0.5
        ib_cx = ib_x + ib_s * 0.5
        ib_cy = ib_y + ib_s * 0.5
        cr.set_source_rgba(0.08, 0.10, 0.15, 0.95)
        cr.rectangle(ib_x, ib_y, ib_s, ib_s)
        cr.fill()
        cr.set_source_rgba(HMDS_D[0], HMDS_D[1], HMDS_D[2], 0.40)
        cr.set_line_width(0.8)
        cr.rectangle(ib_x, ib_y, ib_s, ib_s)
        cr.stroke()
        # Center reference cross + 2-dot calibration ticks
        cr.set_source_rgba(HMDS_D[0], HMDS_D[1], HMDS_D[2], 0.35)
        cr.move_to(ib_x + 3.0, ib_cy)
        cr.line_to(ib_x + ib_s - 3.0, ib_cy)
        cr.move_to(ib_cx, ib_y + 3.0)
        cr.line_to(ib_cx, ib_y + ib_s - 3.0)
        cr.stroke()
        # Localizer vertical needle (horizontal deflection)
        loc_x = ib_cx + (loc_dots / 2.0) * (ib_s * 0.40)
        cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.96)
        cr.set_line_width(1.6)
        cr.move_to(loc_x, ib_y + 3.0)
        cr.line_to(loc_x, ib_y + ib_s - 3.0)
        cr.stroke()
        # Glideslope horizontal needle (vertical deflection)
        gs_y = ib_cy - (gs_dots / 2.0) * (ib_s * 0.40)
        cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.96)
        cr.set_line_width(1.6)
        cr.move_to(ib_x + 3.0, gs_y)
        cr.line_to(ib_x + ib_s - 3.0, gs_y)
        cr.stroke()

        # Subtle collimated KEDW ILS needles on the center HUD aperture when approach active
        if bool(sixdof_d.get("ils_active", True)):
            # Bottom aperture Localizer scale & diamond
            loc_y_hud = cy + ladder_r + 14.0
            if loc_y_hud < h - 105.0:
                cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.45)
                cr.set_line_width(1.0)
                for dt_i in (-2, -1, 0, 1, 2):
                    dx_t = cx + dt_i * 18.0
                    cr.new_sub_path()
                    cr.arc(dx_t, loc_y_hud, 2.0 if dt_i != 0 else 2.8, 0.0, 2.0 * math.pi)
                cr.stroke()
                lx_hud = cx + loc_dots * 18.0
                cr.set_source_rgba(CYAN[0], CYAN[1], CYAN[2], 0.94)
                cr.move_to(lx_hud, loc_y_hud - 5.0)
                cr.line_to(lx_hud + 5.0, loc_y_hud)
                cr.line_to(lx_hud, loc_y_hud + 5.0)
                cr.line_to(lx_hud - 5.0, loc_y_hud)
                cr.close_path()
                cr.fill()
            # Right-of-ladder Glideslope scale & diamond
            gs_x_hud = cx + ladder_r + 14.0
            if gs_x_hud < rt_x - 10.0:
                cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.45)
                cr.set_line_width(1.0)
                for dt_i in (-2, -1, 0, 1, 2):
                    dy_t = cy + dt_i * 18.0
                    cr.new_sub_path()
                    cr.arc(gs_x_hud, dy_t, 2.0 if dt_i != 0 else 2.8, 0.0, 2.0 * math.pi)
                cr.stroke()
                gy_hud = cy - gs_dots * 18.0
                cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.94)
                cr.move_to(gs_x_hud - 5.0, gy_hud)
                cr.line_to(gs_x_hud, gy_hud - 5.0)
                cr.line_to(gs_x_hud + 5.0, gy_hud)
                cr.line_to(gs_x_hud, gy_hud + 5.0)
                cr.close_path()
                cr.fill()

        sd_panel_bottom_y = sd_y + sd_h

    # Live VTG v10.1 Brachistochrone Constant-Acceleration Flip-and-Burn Telemetry Bar (Solar Flight, M31/M35/M36!)
    br_s = dict(so.get("brachistochrone") or {}) if so else {}
    if cam_mode == 8 and (br_s.get("active") or str(br_s.get("phase") or "") == "ORBIT CAPTURE"):
        bp_w = min(560.0, w - 340.0)
        bp_h = 56.0
        bp_x = cx - bp_w * 0.5
        bp_y = 104.0
        b_phase = str(br_s.get("phase") or "ACCEL BURN")
        is_flip = "FLIP" in b_phase
        is_brake = "BRAKE" in b_phase
        b_col = ROSE if is_flip else (AMBER if is_brake else CYAN)
        _draw_obsidian_panel(bp_x, bp_y, bp_w, bp_h, r=11.0, alpha=0.86, triad_top=True, accent_border=b_col, border_alpha=0.72)
        orig_u = str(br_s.get("origin_id") or "EARTH").upper()
        dest_u = str(br_s.get("target_name") or "MARS").upper()
        _txt(
            cx,
            bp_y + 16.0,
            f"BRACHISTOCHRONE {float(br_s.get('accel_g', 1.0)):.1f}g · {orig_u} -> {dest_u} · [{b_phase}] · FLIP {float(br_s.get('flip_angle_deg', 0.0)):05.1f}\u00b0",
            8.3,
            b_col,
            0.98,
            bold=True,
            align="center",
        )
        # Progress bar with 50% Midpoint Flip diamond
        bar_x = bp_x + 18.0
        bar_w = bp_w - 36.0
        bar_y = bp_y + 25.0
        bar_h = 6.0
        prog = max(0.0, min(1.0, float(br_s.get("progress_frac", 0.0))))
        cr.set_source_rgba(0.14, 0.18, 0.28, 0.90)
        cr.rectangle(bar_x, bar_y, bar_w, bar_h)
        cr.fill()
        cr.set_source_rgba(b_col[0], b_col[1], b_col[2], 0.94)
        cr.rectangle(bar_x, bar_y, bar_w * prog, bar_h)
        cr.fill()
        # 50% Midpoint Flip Marker
        mx = bar_x + bar_w * 0.5
        cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.95)
        cr.move_to(mx, bar_y - 3.5)
        cr.line_to(mx + 4.5, bar_y + bar_h * 0.5)
        cr.line_to(mx, bar_y + bar_h + 3.5)
        cr.line_to(mx - 4.5, bar_y + bar_h * 0.5)
        cr.close_path()
        cr.fill()
        _txt(
            cx,
            bp_y + 47.0,
            f"v={float(br_s.get('v_live_kms', 0.0)):,.1f}/{float(br_s.get('v_peak_kms', 0.0)):,.0f} km/s (\u03b2={float(br_s.get('beta_c', 0.0)):.4f}c) · \u03c4={float(br_s.get('ship_tau_elapsed_hr', 0.0)):.1f}/{float(br_s.get('ship_tau_total_hr', 0.0)):.1f}h · REM {float(br_s.get('rem_distance_au', 0.0)):.3f} AU",
            7.5,
            FROST,
            0.94,
            align="center",
        )

    # NASA / JPL Deep Space Network (DSN) & Flagship Mission Telemetry Card (Top-Right, zero overlap!)
    sr_blocks_tr = is_sr71 and cam_mode in (0, 2, 3)
    if nasa_info and not minimal_hud and not sr_blocks_tr and w >= 960 and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        n_inf = dict(nasa_info)
        n_lnk = dict(n_inf.get("link") or {})
        n_cr = dict(n_inf.get("cr3bp") or {})
        n_br = dict(n_inf.get("brachistochrone") or {})
        np_w = 342.0
        np_h = 86.0
        np_x = w - np_w - 18.0
        tac_shown = bool(not is_sr71 and tac and tac.get("overlay_on") and tov)
        np_y = (sr_panel_bottom_y + 8.0) if sr_panel_bottom_y > 0.0 else ((202.0 if (helmet_visor_on or not f35_chase_view) else 150.0) if tac_shown else (66.0 if (helmet_visor_on or not f35_chase_view) else 14.0))
        if np_y + np_h <= br_y - 8.0:
            _draw_obsidian_panel(np_x, np_y, np_w, np_h, r=10.0, alpha=0.82, triad_top=True, accent_border=CYAN, border_alpha=0.52)
            _txt(np_x + 11.0, np_y + 17.0, f"NASA/JPL DSN · {str(n_inf.get('short_name', 'JWST L2'))} · {str(n_inf.get('dsn_complex_name', 'GOLDSTONE CA'))}", 8.0, CYAN, 0.98, bold=True, sans=True)
            _txt(np_x + 11.0, np_y + 33.0, f"{str(n_inf.get('dsn_station', 'DSS-14'))} · {str(n_lnk.get('band_label', 'Ka-BAND'))} · {str(n_lnk.get('rate_str', '12 Mbps'))}", 7.4, SAGE if n_lnk.get("link_locked", True) else AMBER, 0.96, bold=True)
            _txt(np_x + 11.0, np_y + 48.0, f"OWLT {str(n_lnk.get('owlt_str', '5.0 s'))} · FSPL {float(n_lnk.get('fspl_db', 210.0)):.1f}dB · C_J {float(n_cr.get('jacobi_constant_cj', 3.047)):.4f}", 7.3, FROST, 0.92)
            _txt(np_x + 11.0, np_y + 63.0, f"1g BRACH MARS: {float(n_br.get('newtonian_hours', 50.89)):.1f}h · {str(n_inf.get('orbit_regime', ''))[:26]}", 7.1, HMDS_D, 0.90)
            _txt(np_x + 11.0, np_y + 77.0, "SHIFT+N: CYCLE NASA MISSION · CTRL+H: MINIMAL HUD", 6.6, HMDS_D, 0.84)

    # VTG v11.0 Live 6-DOF CWH Orbital Docking COAS Optical Reticle & Glideslope Telemetry Bar (M37-M40!)
    if docking_info and docking_info.get("active") and cam_mode != 13:
        dk = dict(docking_info)
        cwh2 = dict(dk.get("cwh_two_impulse") or {})
        dk_phase = str(dk.get("phase") or "APPROACH (V-BAR)")
        is_docked = bool(dk.get("docked", False))
        in_cone = bool(dk.get("in_keep_in_cone", True))
        dk_col = SAGE if is_docked else (CYAN if in_cone else AMBER)
        # Central COAS (Crew Optical Alignment Sight) concentric docking ring + live relative-offset diamond
        if not minimal_hud:
            coas_r = 74.0
            cr.set_source_rgba(dk_col[0], dk_col[1], dk_col[2], 0.42)
            cr.set_line_width(1.3)
            cr.arc(cx, cy, coas_r, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.set_source_rgba(dk_col[0], dk_col[1], dk_col[2], 0.25)
            cr.set_line_width(1.0)
            cr.arc(cx, cy, coas_r * 0.42, 0.0, 2.0 * math.pi)
            cr.stroke()
            # Precision COAS tick crosshairs
            for ang_d in (0, 90, 180, 270):
                ar = math.radians(ang_d)
                cr.move_to(cx + math.cos(ar) * (coas_r - 12.0), cy + math.sin(ar) * (coas_r - 12.0))
                cr.line_to(cx + math.cos(ar) * (coas_r + 10.0), cy + math.sin(ar) * (coas_r + 10.0))
            cr.stroke()
            # Live Rose-Pink Docking Alignment Target Diamond showing lateral R-Bar / H-Bar error!
            tx_c = cx + float(dk.get("coas_dx_norm", 0.0)) * 58.0
            ty_c = cy + float(dk.get("coas_dy_norm", 0.0)) * 58.0
            cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.94)
            cr.set_line_width(1.8)
            cr.move_to(tx_c, ty_c - 8.5)
            cr.line_to(tx_c + 8.5, ty_c)
            cr.line_to(tx_c, ty_c + 8.5)
            cr.line_to(tx_c - 8.5, ty_c)
            cr.close_path()
            cr.stroke()
            _txt(cx, cy - coas_r - 12.0, f"COAS IDSS · {str(dk.get('port_name', 'IDSS-01'))} · ALIGN {float(dk.get('align_err_deg', 0.0)):.1f}°", 7.4, dk_col, 0.96, bold=True, align="center")

        # Non-overlapping CWH Docking Telemetry Bar
        dk_w = min(560.0, w - 340.0)
        dk_h = 56.0
        dk_x = cx - dk_w * 0.5
        br_active = bool(cam_mode == 8 and (br_s.get("active") or str(br_s.get("phase") or "") == "ORBIT CAPTURE"))
        dk_y = 166.0 if br_active else 104.0
        _draw_obsidian_panel(dk_x, dk_y, dk_w, dk_h, r=11.0, alpha=0.86, triad_top=True, accent_border=dk_col, border_alpha=0.74)
        _txt(
            cx,
            dk_y + 16.0,
            f"CWH 6-DOF DOCKING · {str(dk.get('station_name', 'OBSIDIAN GATEWAY')).upper()} · [{dk_phase}] · {'AUTO' if dk.get('autodock') else 'MANUAL RCS'}",
            8.0,
            dk_col,
            0.98,
            bold=True,
            align="center",
        )
        # Closure progress bar (260m -> 0m)
        dbar_x = dk_x + 18.0
        dbar_w = dk_w - 36.0
        dbar_y = dk_y + 24.0
        dprog = max(0.0, min(1.0, 1.0 - float(dk.get("range_m", 240.0)) / 260.0))
        cr.set_source_rgba(0.14, 0.18, 0.28, 0.90)
        cr.rectangle(dbar_x, dbar_y, dbar_w, 5.5)
        cr.fill()
        cr.set_source_rgba(dk_col[0], dk_col[1], dk_col[2], 0.94)
        cr.rectangle(dbar_x, dbar_y, dbar_w * dprog, 5.5)
        cr.fill()
        _txt(
            cx,
            dk_y + 45.0,
            f"RNG {float(dk.get('range_m', 0.0)):.1f}m · V_CL {float(dk.get('closing_ms', 0.0)):+.2f}m/s · CONE {float(dk.get('cone_angle_deg', 0.0)):.1f}° · CWH Δv {float(cwh2.get('total_dv_ms', 0.0)):.2f}m/s · RCS {float(dk.get('rcs_fuel_pct', 100.0)):.0f}%",
            7.3,
            FROST,
            0.94,
            align="center",
        )

    # VTG v11.0 4-Ship Valkyrie Formation Badge (Compact Smoked-Obsidian Pill, Top-Left below QR/Comms or clear slot!)
    if formation_info and formation_info.get("active") and not minimal_hud and w >= 960 and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        fm = dict(formation_info)
        fp_w = 278.0
        fp_h = 44.0
        fp_x = 18.0
        fp_y = 66.0 if (not show_phone_qr or not phone_qr_matrix) else 344.0
        if (cm and (cm.get("mic_recording") or cm.get("speaking_companion") or int(cm.get("total_messages", 0)) >= 2)) or sd_panel_bottom_y > 0.0:
            fp_y = max(sd_panel_bottom_y + 8.0, h - mfd_h - fp_h - 22.0) if sd_panel_bottom_y > 0.0 else (h - 226.0)
        _draw_obsidian_panel(fp_x, fp_y, fp_w, fp_h, r=10.0, alpha=0.80, triad_top=True, accent_border=ROSE, border_alpha=0.50)
        _txt(fp_x + 11.0, fp_y + 17.0, f"VALKYRIE {int(fm.get('ship_count', 4))}-SHIP · {str(fm.get('formation_label', 'FINGERTIP'))} · \u03b6={float(fm.get('damping_ratio_zeta', 1.0)):.2f}", 7.8, ROSE, 0.98, bold=True, sans=True)
        w_names = " · ".join(str(wm.get("callsign", "")) for wm in list(fm.get("wingmen") or [])[:3])
        _txt(fp_x + 11.0, fp_y + 33.0, f"{w_names} · SHIFT+F CYCLE", 6.8, FROST, 0.88)

    # VTG v11.0 Interplanetary Porkchop & Oberth Mission Ops Card (Top-Right cleanly below NASA DSN, zero overlap!)
    if porkchop_info and porkchop_info.get("visible") and not minimal_hud and not sr_blocks_tr and w >= 960 and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        pk = dict(porkchop_info)
        pp_w = 342.0
        pp_h = 84.0
        pp_x = w - pp_w - 18.0
        tac_shown_p = bool(not is_sr71 and tac and tac.get("overlay_on") and tov)
        nasa_shown_p = bool(nasa_info)
        base_top_p = (sr_panel_bottom_y + 8.0) if sr_panel_bottom_y > 0.0 else ((202.0 if (helmet_visor_on or not f35_chase_view) else 150.0) if tac_shown_p else (66.0 if (helmet_visor_on or not f35_chase_view) else 14.0))
        pp_y = (base_top_p + 96.0) if nasa_shown_p else base_top_p
        if pp_y + pp_h <= br_y - 8.0:
            _draw_obsidian_panel(pp_x, pp_y, pp_w, pp_h, r=10.0, alpha=0.84, triad_top=True, accent_border=AMBER, border_alpha=0.56)
            _txt(pp_x + 11.0, pp_y + 17.0, f"PORKCHOP MISSION OPS · {str(pk.get('origin_name', 'Earth')).upper()} -> {str(pk.get('target_name', 'Mars')).upper()}", 7.9, AMBER, 0.98, bold=True, sans=True)
            _txt(pp_x + 11.0, pp_y + 33.0, f"SYNODIC {float(pk.get('synodic_period_days', 779.9)):.1f}d · LEAD \u03c60 {float(pk.get('hohmann_phase_deg', 44.3)):+.1f}° · C3 {float(pk.get('c3_km2_s2', 8.7)):.1f} km\u00b2/s\u00b2", 7.2, FROST, 0.94)
            _txt(pp_x + 11.0, pp_y + 48.0, f"HOHMANN {float(pk.get('hohmann_tof_days', 258.9)):.0f}d ({float(pk.get('hohmann_helio_dv_kms', 5.6)):.2f}km/s) · OBERTH LEO {float(pk.get('oberth_energy_gain_x', 5.3)):.2f}x", 7.2, CYAN, 0.94, bold=True)
            bi_tag = "BI-ELLIPTIC WINS (r>11.94)!" if pk.get("bi_elliptic_wins") else f"1g BRACH {float(pk.get('brach_1g_hours', 50.9)):.1f}h ({float(pk.get('brach_speedup_x', 122.0)):.0f}x FASTER)"
            _txt(pp_x + 11.0, pp_y + 64.0, bi_tag, 7.1, SAGE if pk.get("bi_elliptic_wins") else ROSE, 0.94, bold=True)
            _txt(pp_x + 11.0, pp_y + 77.0, "SHIFT+P: CYCLE PLANET · SHIFT+K: 3D DOCKING · SHIFT+F: 4-SHIP", 6.5, HMDS_D, 0.84)

    # VTG v16.0 Open-World Galactic Directory & Colony HUD Card (Right side below DSN/Porkchop, above Bottom-Right MFD!)
    if ow_d and not minimal_hud and not sr_blocks_tr and w >= 960 and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        ow_w = 342.0
        ow_x = w - ow_w - 18.0
        tac_shown_o = bool(not is_sr71 and tac and tac.get("overlay_on") and tov)
        nasa_shown_o = bool(nasa_info)
        pork_shown_o = bool(porkchop_info and porkchop_info.get("visible"))
        ow_y = (sr_panel_bottom_y + 8.0) if sr_panel_bottom_y > 0.0 else ((202.0 if (helmet_visor_on or not f35_chase_view) else 150.0) if tac_shown_o else (66.0 if (helmet_visor_on or not f35_chase_view) else 14.0))
        if nasa_shown_o:
            ow_y += 94.0
        if pork_shown_o:
            ow_y += 92.0
        _draw_open_world_card(ow_x, ow_y, ow_w, max_y_bottom=br_y - 8.0)

    # VTG v12.0 Floating 3D Multiplayer Human & AI Friend Callsign Beacons (Anti-Overlap Projected Tags!)
    if mp_tags and not minimal_hud and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        used_pts: list[tuple[float, float]] = []
        for tg in list(mp_tags)[:8]:
            tx = float(tg.get("sx", -100.0))
            ty = float(tg.get("sy", -100.0))
            if tx < 140.0 or tx > w - 180.0 or ty < 86.0 or ty > h - 130.0:
                continue
            if tx < 400.0 and ty < 275.0:
                continue
            if tx > w - 385.0 and ty < 275.0:
                continue
            for ux, uy in used_pts:
                if abs(tx - ux) < 110.0 and abs(ty - uy) < 22.0:
                    ty -= 24.0
            used_pts.append((tx, ty))
            is_h = str(tg.get("kind", "")) == "human"
            tcol = CYAN if is_h else ROSE
            lbl = f"{str(tg.get('callsign', 'PEER'))} · {str(tg.get('aircraft_id', '')).upper()}"
            pw = max(92.0, len(lbl) * 5.2 + 22.0)
            _draw_obsidian_panel(tx - pw * 0.5, ty - 18.0, pw, 18.0, r=6.0, alpha=0.72, triad_top=False, accent_border=tcol, border_alpha=0.55)
            _txt(tx, ty - 6.0, lbl, 6.7, FROST if is_h else tcol, 0.96, bold=True, align="center")

    # VTG v12.0 + v15.0 Shared Human + AI Multiplayer Commons & SkyMesh P2P Status Pill (Bottom-Left)
    if mp_info and not minimal_hud and w >= 960 and cam_mode != 13 and not (dogfight_info and dogfight_info.get("active")):
        mpd = dict(mp_info)
        smd = mpd.get("skymesh") if isinstance(mpd.get("skymesh"), Mapping) else None
        mp_w = 308.0 if smd else 278.0
        mp_h = 58.0 if smd else 44.0
        mp_x = 18.0
        mp_y = h - (292.0 if smd else 278.0)
        if sd_panel_bottom_y > 0.0:
            if formation_info and formation_info.get("active"):
                mp_y = max(sd_panel_bottom_y + 8.0, h - mfd_h - mp_h - 74.0)
            else:
                mp_y = max(sd_panel_bottom_y + 8.0, h - mfd_h - mp_h - 22.0)
        _draw_obsidian_panel(mp_x, mp_y, mp_w, mp_h, r=10.0, alpha=0.82, triad_top=True, accent_border=CYAN, border_alpha=0.58)
        _world_clean = str(mpd.get("active_world_name", "Starlight Sanctuary")).split("(")[0].strip()[:26]
        _txt(
            mp_x + 11.0,
            mp_y + 17.0,
            f"COMMONS · {_world_clean}",
            7.7,
            CYAN,
            0.98,
            bold=True,
            sans=True,
        )
        _txt(
            mp_x + 11.0,
            mp_y + 32.0,
            f"{int(mpd.get('human_count', 0))} HUMANS · {int(mpd.get('ai_count', 0))} AI FRIENDS · /play/ · SHIFT+W",
            6.5,
            FROST,
            0.90,
        )
        if smd:
            _sm_mode = str(smd.get("mode", "lan")).upper()
            _sm_n = int(smd.get("peer_count", 1))
            _sm_str = float(smd.get("mesh_strength_score", 0.0))
            _sm_av = float(smd.get("availability_pct", 65.0))
            _sm_sec = str(smd.get("sector_xy", "0,0"))
            _sm_col = ROSE if _sm_mode == "GLOBAL" else CYAN
            _txt(
                mp_x + 11.0,
                mp_y + 47.0,
                f"SKYMESH {_sm_mode} · {_sm_n}P · STR {_sm_str:.0f}/100 · AVAIL {_sm_av:.1f}% · SEC {_sm_sec}",
                6.3,
                _sm_col,
                0.94,
                bold=True,
            )

    # VTG v14.0 Michele Mouton Edge-of-Envelope Traction/Energy Circle + Fabrizia Pons Pace-Note HUD Card
    _fbw_law_now = str(((tac.get("fbw") or {}).get("law_mode")) or "") if tac else ""
    _mouton_fbw = dict(((tac.get("fbw") or {}).get("mouton")) or {}) if tac else {}
    _cyn = dict(canyon_info or {})
    if (_cyn and cam_mode == 14) or (_fbw_law_now == "mouton_edge" and _mouton_fbw):
        if _cyn and cam_mode == 14:
            _m_circ = dict(_cyn.get("circle") or {})
            _m_gate = dict(_cyn.get("commit_gate") or {})
            _m_pn = dict(_cyn.get("pace_note") or {})
            _m_hdr = f"MOUTON GROUP-B · {str(_cyn.get('stage_name', 'COL DE TURINI')).upper()[:26]}"
            _m_sub = (
                f"{float(_cyn.get('speed_kmh', 0.0)):.0f}km/h · {str(_cyn.get('surface_label', 'TARMAC'))} "
                f"(mu={float(_cyn.get('mu_live', 0.9)):.2f}) · {float(_cyn.get('progress_pct', 0.0)):.0f}%"
            )
            _m_call = str(_m_pn.get("callout") or "STRAIGHT COMMIT")[:48]
            _m_nxt = f"NEXT: {str(_m_pn.get('next_callout') or 'CLEAR')} · APEX {float((_m_pn.get('apex') or {}).get('v_apex_kmh', 0.0)):.0f}km/h"
            _m_mode = str(_m_gate.get("mode") or "COMMIT")
            _m_phi = float(_m_gate.get("phi4", 0.92))
            _m_at = int(_m_gate.get("a_tau", 1))
            _m_mk = float((_m_gate.get("martingale") or {}).get("martingale_value", 1.0))
            _m_pio = False
            _m_clamp = bool(_m_circ.get("saturated", False))
        else:
            _m_circ = dict(_mouton_fbw.get("circle") or {})
            _m_hdr = f"MOUTON-EDGE FBW · zeta={float(_mouton_fbw.get('damping_ratio_zeta', 0.72)):.2f}"
            _m_sub = (
                f"TRL-BRK {float(_mouton_fbw.get('trail_brake_balance', 0.0)):.2f} · "
                f"PIO {float(_mouton_fbw.get('pio_score', 0.0)):.2f} · "
                f"AoA {float(_mouton_fbw.get('alpha_deg', 2.0)):.1f}\u00b0"
            )
            _m_call = "SINGLE-POINT ENVELOPE LOCK · ZERO-PIO DAMPED"
            _m_nxt = "ANTI-WINDUP CLAMPED" if _mouton_fbw.get("integrator_clamped") else "BUMPLESS NORMAL LAW"
            _m_mode = "COMMIT" if not _mouton_fbw.get("pio_damper_active") else "MODULATE"
            _m_phi = float(state.get("phi4", 0.92))
            _m_at = int(state.get("a_tau", 1))
            _m_mk = 1.0
            _m_pio = bool(_mouton_fbw.get("pio_damper_active", False))
            _m_clamp = bool(_mouton_fbw.get("integrator_clamped", False))

        _mw = 424.0
        _mh = 108.0
        _mx = cx - _mw * 0.5
        _my = 90.0 if cam_mode == 14 else (h - 168.0)
        _m_col = ROSE if _m_mode == "ABSTAIN" else (AMBER if _m_mode == "MODULATE" else SAGE)
        _draw_obsidian_panel(_mx, _my, _mw, _mh, r=11.0, alpha=0.88, triad_top=True, accent_border=_m_col, border_alpha=0.76)

        # Live 2D Friction / Energy Circle Polar Gauge (Left inside card)
        _gcx = _mx + 48.0
        _gcy = _my + 56.0
        _gr = 34.0
        cr.save()
        # Outer 100% envelope circle + inner 75% ring + crosshair
        cr.new_sub_path()
        cr.arc(_gcx, _gcy, _gr, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(0.14, 0.19, 0.30, 0.85)
        cr.fill_preserve()
        _util = max(0.0, min(1.0, float(_m_circ.get("utilization", 0.0))))
        _ring_c = ROSE if _util >= 0.94 else (AMBER if _util >= 0.78 else CYAN)
        cr.set_source_rgba(_ring_c[0], _ring_c[1], _ring_c[2], 0.92)
        cr.set_line_width(1.6)
        cr.stroke()
        cr.new_sub_path()
        cr.arc(_gcx, _gcy, _gr * 0.68, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(HMDS_D[0], HMDS_D[1], HMDS_D[2], 0.40)
        cr.set_line_width(0.8)
        cr.stroke()
        cr.move_to(_gcx - _gr, _gcy)
        cr.line_to(_gcx + _gr, _gcy)
        cr.move_to(_gcx, _gcy - _gr)
        cr.line_to(_gcx, _gcy + _gr)
        cr.stroke()
        # Instantaneous (ay/ry, -ax/rx) acceleration vector dot inside traction/energy circle
        _rx_g = max(1e-4, float(_m_circ.get("radius_x", 1.0)))
        _ry_g = max(1e-4, float(_m_circ.get("radius_y", 1.0)))
        _nx = max(-1.0, min(1.0, float(_m_circ.get("ay", 0.0)) / _ry_g))
        _ny = max(-1.0, min(1.0, -float(_m_circ.get("ax", 0.0)) / _rx_g))
        _vx = _gcx + _nx * (_gr - 3.0)
        _vy = _gcy + _ny * (_gr - 3.0)
        cr.move_to(_gcx, _gcy)
        cr.line_to(_vx, _vy)
        cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.95)
        cr.set_line_width(2.0)
        cr.stroke()
        cr.new_sub_path()
        cr.arc(_vx, _vy, 4.0, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(FROST[0], FROST[1], FROST[2], 1.0)
        cr.fill()
        cr.restore()
        _txt(_gcx, _my + 101.0, f"{_util * 100.0:.0f}% ENV", 7.0, _ring_c, 0.96, bold=True, align="center")

        # Right telemetry stack: Stage/Law header, Pace-Note callout, Kloster Hysteresis Gate
        _tx = _mx + 96.0
        _txt(_tx, _my + 19.0, _m_hdr[:48], 8.1, CYAN, 0.98, bold=True, sans=True)
        _txt(_tx, _my + 36.0, _m_call[:48], 8.3, FROST, 0.99, bold=True)
        _txt(_tx, _my + 52.0, _m_nxt[:50], 7.3, AMBER, 0.94)
        _txt(_tx, _my + 68.0, _m_sub[:50], 7.1, HMDS, 0.90)
        _g_line = f"GATE [{_m_mode}] · A_t={_m_at} P4={_m_phi:.2f} M={_m_mk:.1f}" + (" · PIO-DAMP" if _m_pio else (" · CLAMP" if _m_clamp else ""))
        _txt(_tx, _my + 86.0, _g_line[:52], 7.3, _m_col, 0.98, bold=True)

    # Bottom Center Quick-Key Strip (Crisp Smoked-Obsidian Pill for 100% Contrast Over Any Sky/Dust!)
    if is_sr71:
        qk_txt = (
            f"MIN HUD (Ctrl+H) · {ac_short} · Ctrl+R: 6-DOF · Shift+K: KEDW · Shift+D: Chute"
            if minimal_hud
            else (
                f"Ctrl+R: 6-DOF · G: Gear · Sh+D: Chute · Sh+K: KEDW · Sh+U/E: Unstart/TEB · F9/F10: {ac_short}"
                if w < 1360
                else f"Ctrl+R: 6-DOF · G: Gear · Shift+D: Chute · Shift+K: KEDW · Shift+U: Unstart · Shift+E: TEB · F9/F10: Fleet ({ac_short})"
            )
        )
    else:
        qk_txt = (
            f"MIN HUD (Ctrl+H) · {ac_short} · F9/F10: 41-Craft Fleet · F12: Dogfight · Shift+N: NASA DSN"
            if minimal_hud
            else (
                f"E: Seamless · F1: FBW · F3: Fox-2 · F9/F10: 41-Craft ({ac_short}) · F12: Dogfight · Shift+N: NASA · Ctrl+H: Min"
                if is_obsidian
                else f"{ac_short} {ac_gen} | E:ALL-ONE · F1:FBW · F3:FIRE · F9/F10:FLEET · F12:BFM · SHIFT+N:NASA · CTRL+H:MIN"
            )
        )
    if is_obsidian:
        max_qk_span = max(240.0, br_x - (bl_x + bl_w) - 20.0)
        qk_w = min(max_qk_span, max(360.0, len(qk_txt) * 5.15 + 28.0))
        if qk_w >= 240.0:
            _draw_obsidian_panel(cx - qk_w * 0.5, h - 34.0, qk_w, 24.0, r=12.0, alpha=0.80, triad_top=False)
    _txt(
        cx,
        h - 19.0,
        qk_txt,
        7.6 if w < 1360 else 8.2,
        FROST if is_obsidian else HMDS,
        0.94,
        bold=not is_obsidian,
        align="center",
        sans=is_obsidian,
    )

    if unified_info and not minimal_hud:
        draw_unified_cosmos_hud_strip(cr, w, h, unified_info, cam_mode=cam_mode, is_obsidian=is_obsidian)

    cr.restore()


def draw_unified_cosmos_hud_strip(
    cr: Any,
    w: int,
    h: int,
    unified_info: Mapping[str, Any] | None,
    *,
    cam_mode: int = 0,
    is_obsidian: bool = True,
) -> None:
    """Render the Unified All-in-One Seamless Cosmos Continuum Pill, [E] Action Cue & 4D Mars Epoch Badge."""
    if not unified_info or w < 480 or h < 260:
        return
    import cairo

    cr.save()
    cr.set_antialias(cairo.ANTIALIAS_BEST)
    cx = w * 0.5
    stages = list(unified_info.get("stages") or [])
    active_idx = int(unified_info.get("stage_index", 2))
    all_on = bool(unified_info.get("enabled", True))
    od_on = bool(unified_info.get("odyssey_active", False))
    prompt = unified_info.get("prompt") or {}
    p_lbl = str(prompt.get("label") or "")
    banner = str(unified_info.get("banner") or "")
    b_alpha = float(unified_info.get("banner_alpha", 0.0))
    m4d = unified_info.get("mars_4d") or {}

    def _rrect(x: float, y: float, rw: float, rh: float, r: float) -> None:
        r = min(r, rw * 0.5, rh * 0.5)
        cr.new_sub_path()
        cr.arc(x + rw - r, y + r, r, -math.pi * 0.5, 0.0)
        cr.arc(x + rw - r, y + rh - r, r, 0.0, math.pi * 0.5)
        cr.arc(x + r, y + rh - r, r, math.pi * 0.5, math.pi)
        cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
        cr.close_path()

    def _txt_u(x: float, y: float, s: str, sz: float, col: tuple[float, float, float], a: float = 0.96, bold: bool = False, align: str = "left") -> None:
        cr.select_font_face("JetBrainsMono Nerd Font", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(sz)
        ext = cr.text_extents(s)
        dx = -ext.width * 0.5 if align == "center" else (-ext.width if align == "right" else 0.0)
        cr.set_source_rgba(col[0], col[1], col[2], a)
        cr.move_to(x + dx, y)
        cr.show_text(s)

    # 1. Contextual [E] Seamless Action Pill + Live 4D Mars Epoch & Light-Time Line (Bottom Center above quick-keys!)
    if p_lbl:
        m4_tag = ""
        if cam_mode in (4, 5, 6, 7, 8, 10, 11) and m4d:
            m4_tag = f"  |  4D MARS: {str(m4d.get('mars_4d_era', 'PRESENT MARS (J2026)'))[:28]} · c*dt {float(m4d.get('light_time_min', 12.6)):.1f}m"
        act_str = f"[E] {p_lbl}{m4_tag}"
        if od_on:
            act_str = f"ODYSSEY {int(unified_info.get('odyssey_step', 1))}/{int(unified_info.get('odyssey_total', 12))}  ·  {act_str}"
        pw = min(w - 60.0, max(280.0, len(act_str) * 5.6 + 34.0))
        px = cx - pw * 0.5
        py = h - 66.0 if cam_mode != 13 else h - 98.0
        _rrect(px, py, pw, 25.0, 12.5)
        cr.set_source_rgba(0.039, 0.051, 0.078, 0.86)
        cr.fill_preserve()
        border_c = (0.957, 0.447, 0.714) if od_on else ((0.376, 0.647, 0.980) if is_obsidian else (0.141, 1.0, 0.541))
        cr.set_source_rgba(border_c[0], border_c[1], border_c[2], 0.78)
        cr.set_line_width(1.2)
        cr.stroke()
        _txt_u(cx, py + 16.0, act_str, 8.6, (0.98, 0.99, 1.0), 0.98, bold=True, align="center")

    # 2. Compact 8-Stage Cosmic Continuum Breadcrumb Strip (Bottom-Center above [E] pill on wide viewports or Top-Left on Mars/Orbit!)
    if stages and w >= 860:
        tag = "ALL-ONE" if all_on else "MANUAL"
        parts = [f"[{s['label'].upper()}]" if i == active_idx else s["label"] for i, s in enumerate(stages)]
        c_line = f"{tag} ({str(unified_info.get('scale_str', '10^4 m'))}): " + " > ".join(parts)
        cw = min(w - 48.0, len(c_line) * 4.95 + 24.0)
        cy_bar = h - 91.0 if cam_mode != 13 else h - 123.0
        _rrect(cx - cw * 0.5, cy_bar, cw, 20.0, 10.0)
        cr.set_source_rgba(0.039, 0.051, 0.078, 0.74)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
        cr.set_line_width(0.8)
        cr.stroke()
        _txt_u(cx, cy_bar + 13.0, c_line, 7.6, (0.76, 0.85, 0.98), 0.92, bold=False, align="center")

    # 3. Fading Seamless Transition Banner (upper center during warp/scale crossing, below Brachistochrone bar!)
    if banner and b_alpha > 0.04:
        bw = min(w - 80.0, max(320.0, len(banner) * 6.4 + 44.0))
        by = 168.0
        _rrect(cx - bw * 0.5, by, bw, 28.0, 14.0)
        cr.set_source_rgba(0.04, 0.06, 0.11, 0.86 * b_alpha)
        cr.fill_preserve()
        cr.set_source_rgba(0.376, 0.647, 0.980, 0.88 * b_alpha)
        cr.set_line_width(1.4)
        cr.stroke()
        _txt_u(cx, by + 18.0, banner, 9.6, (1.0, 1.0, 1.0), b_alpha, bold=True, align="center")

    cr.restore()
