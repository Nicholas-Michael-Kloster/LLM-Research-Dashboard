"""GEM-N VTG v10.1 Modular OpenGL 3.3 / 4.6 Core GLSL Shader Corpus.

Extracted cleanly from `gem_flight_sim.py` with byte-for-byte identical GLSL source
to preserve Mesa / GPU shader binary caches while keeping the flight simulator engine
compact and maintainable. Contains all 10 hardware-accelerated shader programs:

  1. QUAD_VERT_GLSL              - Full-screen triangle vertex shader
  2. PLANETARY_FRAG_GLSL         - 64-bit floating-origin planetary, Solar, Mars & Black Hole raymarcher
  3. HANGOUT_FRAG_GLSL           - Dedicated high-FPS Walk & Hangout architectural raymarcher
  4. BLOOM_PREFILTER_FRAG_GLSL   - Karis-weighted HDR bloom prefilter
  5. BLOOM_DOWN_FRAG_GLSL        - Dual-Kawase bloom downsample pass
  6. BLOOM_UP_FRAG_GLSL          - Dual-Kawase bloom upsample pass
  7. POST_FRAG_GLSL              - Stephen Hill ACES tone-mapping, CAS-lite & IGN dithering
  8. AIRCRAFT_MESH_VERT_GLSL     - Hardware-rasterized 31-craft 3D CAD vertex shader
  9. AIRCRAFT_MESH_FRAG_GLSL     - GGX PBR multi-livery airframe & spacecraft fragment shader
 10. PLUME_MESH_FRAG_GLSL        - Additive volumetric Mach-diamond & fusion torch plume shader

Constitutional & governance invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  unclassified_public_sources_only=True, simulation_only=True.
"""
from __future__ import annotations

import hashlib
from typing import Any

from .ccpm_kernel import canonical_sha384, constitutional_metadata

VTG_SHADERS_CONTRACT: str = "gem-vtg10-modular-glsl-shaders/v10.1"

__all__ = (
    "VTG_SHADERS_CONTRACT",
    "QUAD_VERT_GLSL",
    "PLANETARY_FRAG_GLSL",
    "EARTH_FLIGHT_FRAG_GLSL",
    "HANGOUT_FRAG_GLSL",
    "BLOOM_PREFILTER_FRAG_GLSL",
    "BLOOM_DOWN_FRAG_GLSL",
    "BLOOM_UP_FRAG_GLSL",
    "POST_FRAG_GLSL",
    "AIRCRAFT_MESH_VERT_GLSL",
    "AIRCRAFT_MESH_FRAG_GLSL",
    "PLUME_MESH_FRAG_GLSL",
    "SHADER_CORPUS_NAMES",
    "build_shader_corpus_manifest",
)

QUAD_VERT_GLSL: str = """#version 330 core
const vec2 POS[3] = vec2[](
    vec2(-1.0, -1.0),
    vec2( 3.0, -1.0),
    vec2(-1.0,  3.0)
);
out vec2 v_uv;
void main() {
    vec2 p = POS[gl_VertexID];
    v_uv = p * 0.5 + 0.5;
    gl_Position = vec4(p, 0.0, 1.0);
}
"""

PLANETARY_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_terrain_tex; // CP/M TERRAIN.CSP (R=height, G=horizon shadow, B=AO, A=curvature)
uniform sampler2D u_earth_tex;   // CP/M EARTH.CSP   (R=elev, G=mountain, B=biome, A=city lights)
uniform sampler2D u_cloud_tex;   // CP/M CLOUDS.CSP  (R=Worley cumulus, G=cyclone, B=wisp, A=front)
uniform sampler2D u_mars_tex;    // CP/M MARS.CSP    (R=MOLA height, G=crater/scarp, B=ferric/basalt, A=polar ice)
uniform sampler2D u_star_tex;    // Real Yale BSC5 3,060-star catalog + Galactic Plane Milky Way skybox
uniform int   u_cpm_ready;
uniform int   u_star_ready;

uniform vec2  u_res;
uniform float u_time;
uniform vec3  u_cam_pos;      // (x, alt_km, z)
uniform vec3  u_cam_angles;   // (pitch, roll, yaw)
uniform vec2  u_look_offset;  // (mouse_yaw, mouse_pitch)
uniform float u_orbit_zoom;   // orbital camera radius (1.42 .. 4.5)
uniform int   u_cam_mode;     // 0=cockpit, 1=orbit_earth, 2=dive, 3=autopilot, 4..7=mars, 8=solar_flight
uniform int   u_time_mode;    // 0=aurora_twilight, 1=golden, 2=noon, 3=night
uniform int   u_terrain_steps;
uniform int   u_cloud_steps;
uniform int   u_shadows;
uniform int   u_ao;
uniform int   u_detail_oct;
uniform vec4  u_telemetry;    // x=cpu(0..1), y=phi4(0..1), z=a_tau, w=gate(0/1/2)
uniform vec4  u_vtg_env;      // x=gpu_boost(0..1), y=srv_health(0..1), z=vpin(0..1), w=projector_online(0/1)
uniform vec4  u_vtg_beacons[9]; // xyz=unit_sphere_pos, w=signed intensity (<0 means alert)
uniform int   u_vtg_focus_idx;  // -1=all, 0..8=focused Sister index
uniform vec4  u_mars_phys;      // x=alt_km, y=vel_km_s, z=throttle(0..1)+stage*2, w=plume_expand or plasma(0..1)
uniform vec4  u_mars_earth_au;  // xyz=Earth heliocentric AU, w=transit_frac(0..1)
uniform vec4  u_mars_mars_au;   // xyz=Mars heliocentric AU, w=c3
uniform vec4  u_mars_ship_au;   // xyz=Starship heliocentric AU, w=live_jpl_flag
uniform vec4  u_mars_moons[2];  // [0]=Phobos dir, [1]=Deimos dir
uniform vec3  u_sol_fwd;        // 64-bit floating-origin spacecraft camera basis
uniform vec3  u_sol_right;
uniform vec3  u_sol_up;
uniform vec3  u_sol_sun;        // unit direction toward the Sun
uniform vec4  u_sol_pos_r[12];  // camera-relative xyz + radius of 12 active NASA JPL bodies
uniform vec4  u_sol_meta[12];   // x=body_kind(0..15), y=obliquity_rad, z=ring_in_mult, w=ring_out_mult
uniform vec4  u_sol_pole[12];   // xyz=real IAU J2000 unit spin pole (GL coords), w=oblateness flattening f
uniform int   u_sol_count;
uniform vec4  u_sol_ctrl;       // x=mag_body_idx, y=mag_strength, z=warp_level, w=cern_rad_intensity
// VTG v5.0: F-35X Void Lightning, GR Black Hole, Powered STOVL Landing, 4D Spacetime Universe
uniform vec4  u_f35_view;       // x=chase_on(0/1), y=throttle(0..1), z=nozzle_deg(0..90), w=gear_on(0/1)
uniform vec4  u_f35_att;        // x=pitch, y=roll, z=yaw, w=g_stress(0..1)
uniform vec4  u_bh_params;      // x=r_over_rs, y=spin_a_star, z=orbit_az, w=orbit_el
uniform vec4  u_bh_fx;          // x=singularity_depth(0..1), y=jet_power(0..1), z=disk_temp_norm, w=r_isco_rs
uniform vec3  u_bh_disk_col;    // peak accretion disk RGB tint
uniform vec4  u_land_pos;       // x=x_m, y=alt_m, z=z_m, w=terrain_kind(0..8)
uniform vec4  u_land_fx;        // x=has_atmo(0/1), y=throttle(0..1), z=pad_dist_m, w=phase_code
uniform vec3  u_land_sky;       // body sky RGB
uniform vec3  u_land_gnd;       // body ground RGB
uniform vec3  u_land_dust;      // body dust/plume RGB
uniform vec4  u_uni_params;     // x=visual_kind(1..7), y=warp_beta(0..0.998), z=cosmic_age_gyr, w=fly_z
uniform vec4  u_uni_cam;        // x=cam_yaw, y=cam_pitch, z=cam_roll, w=redshift_z
uniform vec3  u_uni_col;        // active landmark tint RGB
uniform vec4  u_st_rel;         // x=beta_c(0..0.999), y=turb_intensity(0..1), z=time_warp_fx(0..1), w=redshift_norm
uniform vec4  u_copilot;        // x=enabled(0/1), yzw=accent_rgb (3D Wing-2 F-35X formation wingman!)
uniform vec4  u_stn_params;     // x=host_kind(0=Earth,1=Mars,2=TRAPPIST-1e), y=dist_m, z=ring_angle, w=align_pct
uniform vec4  u_stn_view;       // x=orbit_az, y=orbit_el, z=throttle, w=unused
uniform vec4  u_studio_ship;    // xyz=custom F-35X hull albedo RGB, w=canopy_tint_code(0..3)
uniform vec4  u_studio_exhaust; // xyz=custom plasma exhaust RGB, w=active(0/1)
// VTG v6.1: Full Multi-Generation Fighter Fleet (Gen 4 F-15EX -> Gen 6+ MiG-41 PAK DP)
uniform vec4  u_fleet_geom;     // x=hull_len_scale, y=wing_sweep, z=tail_mode(0..3), w=engine_style(1..3.5)
uniform vec4  u_fleet_spec;     // x=fleet_idx(0..7), y=mach_live, z=plasma_level(0..1), w=lerx_val(0..1)
uniform vec4  u_fleet_hull;     // xyz=fleet hull RGB, w=canopy_tint_code
uniform vec4  u_fleet_exh;      // xyz=fleet exhaust RGB, w=use_fleet_colors(0/1)
uniform int   u_mesh_airframe;  // VTG v8.1: 1=hardware-rasterized exact-copy 3D CAD mesh pass active
uniform vec4  u_kedw_state;     // x=rel_x_km, y=alt_agl_m, z=rel_z_km, w=active_0_or_1
uniform vec4  u_gfx_atmo;       // VTG v17.0: x=ozone, y=crepuscular, z=wet_fresnel, w=cloud_powder
uniform vec4  u_bh_touch;       // VTG v17.0: x=touch_intensity, y=qnm_phase, z=ergo_vortex, w=unruh_norm

const float PI = 3.14159265359;
const float INV_PI = 0.31830988618;
const float INV_4PI = 0.07957747155;
const float INV_TILE = 0.015625; // 1 / 64.0 km seamless planetary tile

// 2-ALU Interleaved Gradient Noise (zero banding in volumetric clouds, zero texture cost)
float ignNoise(vec2 xy) {
    return fract(52.9829189 * fract(dot(xy, vec2(0.06711056, 0.00583715))));
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

// --- Physically Based Rendering & Atmospheric Optics (O'Reilly 12-Book Synthesis) ---

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 * INV_PI / max(d * d, 1e-6);
}

// Zero-sqrt Hammon height-correlated Smith-GGX Visibility = G2 / (4 * NoL * NoV)
float V_SmithGGX_Hammon(float NoV, float NoL, float a) {
    return 0.5 / max(mix(2.0 * NoL * NoV, NoL + NoV, a), 1e-5);
}

// Exact complex-IOR conductor Fresnel (304L stainless steel: eta=(2.50,2.55,2.45), k=(3.60,3.55,3.35))
vec3 F_Conductor(float cosTheta, vec3 eta, vec3 k) {
    float c = clamp(cosTheta, 0.0, 1.0);
    float c2 = c * c;
    vec3 ek2 = eta * eta + k * k;
    vec3 twoEC = 2.0 * eta * c;
    vec3 rp2 = (ek2 * c2 - twoEC + 1.0) / max(ek2 * c2 + twoEC + 1.0, vec3(1e-5));
    vec3 rs2 = (ek2 - twoEC + c2) / max(ek2 + twoEC + c2, vec3(1e-5));
    return 0.5 * (rp2 + rs2);
}

// Blasi / Schlick fast Mie phase function (precomputed k = 1.55*g - 0.55*g^3)
float phaseSchlick(float mu, float k) {
    float d = 1.0 - k * mu;
    return INV_4PI * (1.0 - k * k) / max(d * d, 1e-5);
}

// Physically based Chapman Rayleigh-Mie solar transmittance across a planetary terminator
// Replaces flat orange Gaussian stripes with Beer-Lambert optical-depth reddening only at grazing sun!
vec3 chapmanSolarTrans(float ndl) {
    float mu = max(ndl, 0.0);
    // Relative airmass approx (Kasten-Young / Chapman capped smoothly at horizon)
    float airmass = 1.0 / (mu + 0.145 * pow(mu + 0.045, -0.45));
    // Rayleigh + Ozone + thin aerosol optical depth per zenith airmass (RGB)
    vec3 tauZ = vec3(0.068, 0.138, 0.305);
    vec3 trans = exp(-tauZ * min(airmass, 16.0));
    return trans * smoothstep(-0.04, 0.06, ndl);
}

// Planck-inspired blackbody emission for 1,926 K Starship TPS ceramic tiles during Martian EDL
vec3 blackbodyGlow(float tNorm) {
    float t = clamp(tNorm, 0.0, 1.0);
    vec3 c0 = vec3(0.45, 0.03, 0.005);  // ~950 K dull cherry
    vec3 c1 = vec3(1.55, 0.28, 0.03);   // ~1400 K bright orange-red
    vec3 c2 = vec3(3.20, 1.45, 0.38);   // ~1800 K incandescent gold
    vec3 c3 = vec3(4.60, 3.60, 2.15);   // ~2100 K white-yellow stagnation peak
    vec3 c = mix(c0, c1, smoothstep(0.0, 0.38, t));
    c = mix(c, c2, smoothstep(0.32, 0.74, t));
    c = mix(c, c3, smoothstep(0.70, 1.0, t));
    return c * (t * t);
}

float kedwMojaveHeight(vec2 xz, float raw_r) {
    float dKedw = length(xz - u_kedw_state.xz);
    float playaFlat = 1.0 - smoothstep(4.6, 8.8, dKedw);
    float rimAmp = smoothstep(5.0, 14.5, dKedw);
    float ridgeAng = atan(xz.y - u_kedw_state.z, xz.x - u_kedw_state.x);
    float sangabriel = 0.52 + 0.48 * sin(ridgeAng * 3.0 + 0.9) * cos(ridgeAng * 2.0 - 0.5);
    float mojavePeaks = 0.70439 + rimAmp * (pow(clamp(raw_r, 0.0, 1.0), 1.15) * 2.65 + 0.28 * sangabriel);
    return mix(mojavePeaks, 0.70439, playaFlat);
}

// 1-Cycle Single-Tap Coarse Terrain Height (2x faster raymarch on Intel Iris Xe!)
float sampleTerrainFast(vec2 xz, float lod) {
    float r0 = textureLod(u_terrain_tex, xz * INV_TILE, lod).r;
    if (u_cam_mode == 0 && u_kedw_state.w > 0.5) {
        return kedwMojaveHeight(xz, r0);
    }
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);
    return -0.34 + corridor * (r0 * 4.55 + 0.12);
}

// High-Detail Hit-Pixel Alpine Fjord Height + Pre-Baked Shadow/AO/Curvature
vec4 sampleTerrainData(vec2 xz, float lod) {
    vec4 t0 = textureLod(u_terrain_tex, xz * INV_TILE, lod);
    float hDet = textureLod(u_terrain_tex, xz * 0.0417 + vec2(0.37, 0.71), max(0.0, lod - 0.35)).r;
    float ridge = mix(t0.r, hDet, 0.18);
    if (u_cam_mode == 0 && u_kedw_state.w > 0.5) {
        return vec4(kedwMojaveHeight(xz, ridge), t0.g, t0.b, t0.a);
    }

    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);

    float h = -0.34 + corridor * (ridge * 4.55 + 0.12);
    return vec4(h, t0.g, t0.b, t0.a);
}

float sampleTerrainHeight(vec2 xz, float lod) {
    float r0 = textureLod(u_terrain_tex, xz * INV_TILE, lod).r;
    float r1 = textureLod(u_terrain_tex, xz * 0.0417 + vec2(0.37, 0.71), max(0.0, lod - 0.35)).r;
    if (u_cam_mode == 0 && u_kedw_state.w > 0.5) {
        return kedwMojaveHeight(xz, mix(r0, r1, 0.18));
    }
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corridor = clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0);
    corridor = corridor * corridor * (3.0 - 2.0 * corridor);
    return -0.34 + corridor * (mix(r0, r1, 0.18) * 4.55 + 0.12);
}

vec3 terrainNormal(vec2 xz, float dist) {
    float eps = max(0.025, dist * 0.0022);
    float lod = clamp(log2(1.0 + dist * 0.06), 0.0, 3.0);
    float hL = sampleTerrainHeight(xz - vec2(eps, 0.0), lod);
    float hR = sampleTerrainHeight(xz + vec2(eps, 0.0), lod);
    float hD = sampleTerrainHeight(xz - vec2(0.0, eps), lod);
    float hU = sampleTerrainHeight(xz + vec2(0.0, eps), lod);
    return normalize(vec3(hL - hR, 2.0 * eps, hD - hU));
}

void getSunAndPalette(out vec3 sunDir, out vec3 sunCol, out vec3 skyZenith, out vec3 skyHorizon, out float auroraStr) {
    if (u_time_mode == 1) {
        sunDir = normalize(vec3(0.54, 0.13, 0.83));
        sunCol = vec3(2.05, 1.15, 0.56);
        skyZenith = vec3(0.055, 0.15, 0.37);
        skyHorizon = vec3(0.96, 0.49, 0.26);
        auroraStr = 0.20;
    } else if (u_time_mode == 2) {
        sunDir = normalize(vec3(0.38, 0.68, 0.62));
        sunCol = vec3(1.90, 1.82, 1.68);
        skyZenith = vec3(0.075, 0.29, 0.72);
        skyHorizon = vec3(0.54, 0.80, 0.96);
        auroraStr = 0.04;
    } else if (u_time_mode == 3) {
        sunDir = normalize(vec3(-0.62, 0.05, 0.78));
        sunCol = vec3(0.58, 0.76, 1.22);
        skyZenith = vec3(0.007, 0.015, 0.040);
        skyHorizon = vec3(0.032, 0.095, 0.185);
        auroraStr = 1.40;
    } else {
        sunDir = normalize(vec3(0.42, 0.11, 0.90));
        sunCol = vec3(1.62, 1.02, 0.80);
        skyZenith = vec3(0.018, 0.046, 0.115);
        skyHorizon = vec3(0.11, 0.35, 0.54);
        auroraStr = 1.10;
    }
    auroraStr *= (0.76 + 0.54 * u_telemetry.y + 0.16 * u_vtg_env.x);
}

// Real 4K Yale Bright Star Catalog (BSC5: 3,060 stars) + 7 Messier/NGC Objects + Galactic Plane Milky Way
vec3 renderStars(vec3 rd) {
    if (u_star_ready > 0) {
        vec2 suv = vec2(atan(rd.x, rd.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(rd.y, -1.0, 1.0)) / PI);
        vec4 sTex = textureLod(u_star_tex, suv, 0.0);
        // Preserve velvet obsidian deep space while letting pinpoint bright stars & M31/M42/LMC shine cleanly!
        vec3 sCol = pow(sTex.rgb, vec3(1.62)) * 3.15;
        vec2 mwUv = vec2(suv.x * 5.0, suv.y * 2.8);
        float dust = textureLod(u_cloud_tex, mwUv, 1.0).g;
        float dustDark = smoothstep(0.28, 0.82, dust);
        vec3 mwFine = vec3(0.022, 0.038, 0.072) * sTex.a * (0.35 + 0.80 * dustDark);
        return sCol + mwFine;
    }
    vec3 p = rd * 230.0;
    vec3 ip = floor(p);
    vec3 fp = fract(p) - 0.5;
    float h = hash13(ip);
    float star = 0.0;
    if (h > 0.983) {
        float d = length(fp);
        float bright = smoothstep(0.30, 0.02, d) * pow((h - 0.983) / 0.017, 2.0);
        float tw = 0.80 + 0.20 * sin(u_time * 3.0 + h * 90.0);
        star = bright * tw * 2.3;
    }
    vec3 starTint = mix(vec3(0.75, 0.89, 1.0), vec3(1.0, 0.86, 0.68), fract(h * 73.1));
    float mw = exp(-pow(abs(dot(rd, normalize(vec3(0.35, 0.72, -0.59)))), 1.6) * 14.0);
    vec2 mwUv = vec2(atan(rd.x, rd.z) * 0.32, rd.y * 0.75);
    float mwCloud = textureLod(u_cloud_tex, mwUv, 1.5).g;
    return star * starTint + vec3(0.048, 0.082, 0.155) * mw * mwCloud * 0.95;
}

// Shimmering Vertical Aurora Borealis Silk Curtains (6 layers, TMU-accelerated)
vec3 renderAurora(vec3 rd, float strength) {
    if (rd.y <= 0.035 || strength <= 0.01) return vec3(0.0);
    vec3 acc = vec3(0.0);
    for (int i = 0; i < 6; ++i) {
        float fi = float(i);
        float h = 1.65 + fi * 0.52;
        vec2 uv = rd.xz * (h / (rd.y + 0.12));
        float wave = sin(uv.x * 0.46 + u_time * 0.12 + fi * 0.72) * 1.4
                   + cos(uv.y * 0.33 - u_time * 0.09) * 0.9;
        float distBand = abs(uv.y * 0.31 + wave * 0.35 - 1.12);
        float curtain = exp(-distBand * 3.7);
        float texMod = textureLod(u_cloud_tex, uv * 0.085 + vec2(u_time * 0.008, 0.0), 0.5).g;
        float rays = pow(0.5 + 0.5 * sin(uv.x * 6.8 + texMod * 5.2), 3.0);
        float vertFade = smoothstep(0.035, 0.24, rd.y) * smoothstep(0.86, 0.28, rd.y);
        float tCol = fi / 5.0;
        vec3 colA = vec3(0.14, 0.92, 0.74); // Aurora Mint
        vec3 colB = vec3(0.20, 0.74, 0.99); // Glacier Cyan
        vec3 colC = vec3(0.66, 0.50, 0.99); // Twilight Lavender
        vec3 col = mix(mix(colA, colB, tCol), colC, smoothstep(0.35, 0.85, tCol));
        acc += col * curtain * (0.28 + 0.72 * rays) * vertFade * (0.26 / (1.0 + fi * 0.18));
    }
    return acc * strength;
}

vec3 renderSky(vec3 rd, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float elev = clamp(rd.y, 0.0, 1.0);
    vec3 sky = mix(horizon, zenith, pow(elev, 0.52));
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 11.0) * 0.36;
    sky += sunCol * pow(sunDot, 130.0) * 1.40;
    sky += sunCol * smoothstep(0.9987, 0.9996, sunDot) * 4.8;
    float starVis = smoothstep(0.05, 0.44, rd.y) * (u_time_mode == 2 ? 0.0 : (u_time_mode == 3 ? 1.0 : 0.58));
    sky += renderStars(rd) * starVis;
    sky += renderAurora(rd, auroraStr);
    return sky;
}

// Fast Loop-Free Sky Reflection for Nordic Fjord Water (4x faster water pixels!)
vec3 renderSkyFast(vec3 rd, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float elev = clamp(rd.y, 0.0, 1.0);
    vec3 sky = mix(horizon, zenith, pow(elev, 0.52));
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 12.0) * 0.38;
    sky += sunCol * pow(sunDot, 110.0) * 1.45;
    float aurGlow = smoothstep(0.04, 0.30, rd.y) * smoothstep(0.82, 0.28, rd.y);
    float wave = 0.5 + 0.5 * sin(rd.x * 5.0 + u_time * 0.25);
    sky += mix(vec3(0.14, 0.88, 0.74), vec3(0.22, 0.72, 0.98), wave) * aurGlow * auroraStr * 0.24;
    return sky;
}

// Smooth Banding-Free Worley-Perlin 3D Volumetric Cloud Density (1 TMU tap!)
float sampleCloudDensity(vec3 pos) {
    float hNorm = clamp((pos.y - 3.6) / 3.4, 0.0, 1.0);
    float heightProfile = smoothstep(0.0, 0.32, hNorm) * smoothstep(1.0, 0.38, hNorm);
    if (heightProfile <= 0.002) return 0.0;

    vec2 wind = vec2(u_time * 0.0038, u_time * 0.0018);
    vec4 cBase = textureLod(u_cloud_tex, pos.xz * 0.0155 + wind + vec2(hNorm * 0.06, -hNorm * 0.04), 0.75);
    float coverage = 0.46 + 0.11 * clamp(u_telemetry.x, 0.0, 1.0);
    float shape = mix(cBase.r, cBase.a, 0.32) - (1.0 - cBase.g) * 0.14;
    return smoothstep(1.0 - coverage, 0.88, shape) * heightProfile * 0.82;
}

// Banding-Free Volumetric Worley-Perlin Cumulus Deck + Fast Horizon Cirrus Layer
vec4 raymarchClouds(vec3 ro, vec3 rd, float tLimit, vec3 sunDir, vec3 sunCol, vec3 ambientCol) {
    if (u_cloud_steps <= 0) return vec4(0.0);
    float t0, t1;
    if (abs(rd.y) < 1e-4) {
        if (ro.y < 3.6 || ro.y > 7.0) return vec4(0.0);
        t0 = 0.6;
        t1 = min(tLimit, 42.0);
    } else {
        float ta = (3.6 - ro.y) / rd.y;
        float tb = (7.0 - ro.y) / rd.y;
        t0 = max(0.35, min(ta, tb));
        t1 = min(tLimit, max(ta, tb));
    }
    if (t1 <= t0 || t0 > 95.0) return vec4(0.0);

    // Distant grazing rays (horizon sky): 1-tap smooth high-altitude cirrus deck -> ZERO stepping stripes!
    float cosTheta = dot(rd, sunDir);
    float g = 0.62;
    float hg = (1.0 - g * g) / (4.0 * PI * pow(1.0 + g * g - 2.0 * g * cosTheta, 1.5));
    float phase = mix(0.30, hg * 2.7, 0.72);
    if (t0 > 38.0 || (t1 - t0) > 48.0) {
        float tMid = (5.0 - ro.y) / max(0.025, abs(rd.y));
        if (tMid <= 0.0 || tMid >= tLimit) return vec4(0.0);
        vec3 hp = ro + rd * min(tMid, 95.0);
        vec4 cH = textureLod(u_cloud_tex, hp.xz * 0.011 + vec2(u_time * 0.003, 0.0), 1.2);
        float dens = smoothstep(0.46, 0.84, mix(cH.g, cH.r, 0.45)) * smoothstep(0.02, 0.22, abs(rd.y));
        float distFade = exp(-min(tMid, 95.0) * 0.016);
        vec3 cCol = sunCol * phase * 0.82 + ambientCol * 1.15;
        return vec4(cCol * dens * distFade * 0.68, dens * distFade * 0.68);
    }

    t1 = min(t1, t0 + 30.0);
    int steps = u_cloud_steps;
    float dt = (t1 - t0) / float(steps);
    float jitter = ignNoise(gl_FragCoord.xy);
    float t = t0 + dt * jitter;

    vec3 lightAcc = vec3(0.0);
    float trans = 1.0;

    for (int i = 0; i < 32; ++i) {
        if (i >= steps || trans < 0.04) break;
        vec3 pos = ro + rd * t;
        float dens = sampleCloudDensity(pos);
        if (dens > 0.006) {
            float sunDens = sampleCloudDensity(pos + sunDir * 1.25);
            float beer = exp(-sunDens * 2.35);
            float powder = 1.0 - exp(-dens * 3.6);
            vec3 sunLight = sunCol * beer * mix(1.0, powder * 1.85, 0.40) * phase;
            float hFrac = clamp((pos.y - 3.6) / 3.4, 0.0, 1.0);
            vec3 amb = mix(ambientCol * 0.54, ambientCol * 1.32, hFrac);
            float alpha = 1.0 - exp(-dens * dt * 0.85);
            lightAcc += trans * (sunLight + amb) * alpha;
            trans *= (1.0 - alpha);
        }
        t += dt;
    }
    // Smooth distance fade so clouds melt seamlessly into atmospheric horizon haze
    float horizonFade = exp(-t0 * 0.014);
    return vec4(lightAcc * horizonFade, (1.0 - trans) * horizonFade);
}

// 3D Holographic Halbwachs Flight-Corridor Telemetry Rings + Live VTG Beacon Spires
vec3 renderTelemetryGates(vec3 ro, vec3 rd, float maxT) {
    vec3 glow = vec3(0.0);
    vec3 gateCol = vec3(0.18, 0.88, 0.84);
    if (u_telemetry.w > 1.5 || u_vtg_env.y < 0.70) gateCol = vec3(0.98, 0.44, 0.52);
    else if (u_telemetry.w > 0.5 || u_vtg_env.y < 0.99) gateCol = vec3(0.98, 0.76, 0.28);

    float zBase = floor(ro.z / 22.0) * 22.0;
    for (int i = 1; i <= 3; ++i) {
        float gz = zBase + float(i) * 22.0;
        if (abs(rd.z) < 1e-4) continue;
        float t = (gz - ro.z) / rd.z;
        if (t <= 0.4 || t >= maxT) continue;
        vec3 hit = ro + rd * t;
        float cx = sin(gz * 0.045) * 9.5 + cos(gz * 0.019) * 5.2;
        float cy = max(0.0, sampleTerrainHeight(vec2(cx, gz), 1.0)) + 1.55;
        vec2 d = hit.xy - vec2(cx, cy);
        float r = length(d);
        float ringDist = abs(r - 1.65);
        float ring = exp(-ringDist * 14.5) * 0.88 + exp(-ringDist * 3.5) * 0.16;
        float ang = atan(d.y, d.x);
        float seg = smoothstep(0.15, 0.55, abs(sin(ang * 6.0 + u_time * (1.2 + u_vtg_env.x))));
        glow += gateCol * ring * (0.48 + 0.52 * seg) * exp(-t * 0.021);

        // Vertical VTG Optical Beacon Spire flanking each gate (height tracks live GPU/service pulse)
        float bx = cx + ((i == 2) ? -3.4 : 3.4);
        float dxBeam = abs(hit.x - bx);
        float beamMask = smoothstep(-0.3, 0.3, hit.y - (cy - 1.5)) * smoothstep(3.8, 0.6, hit.y - cy);
        float beam = (exp(-dxBeam * 22.0) * 0.72 + exp(-dxBeam * 5.5) * 0.14) * beamMask;
        vec3 spireCol = (u_vtg_focus_idx >= 0 && i == 1) ? vec3(0.98, 0.75, 0.24) : vec3(0.22, 0.78, 0.99);
        glow += spireCol * beam * (0.65 + 0.35 * sin(u_time * 3.0 + float(i))) * exp(-t * 0.018);
    }
    return glow;
}

// ============================================================================
// MODE 1: 60 FPS CP/M-COMPRESSED GOOGLE EARTH 3D ORBITAL GLOBE SHADER
// ============================================================================
vec3 renderOrbitalEarth(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float orbitR = clamp(u_orbit_zoom, 1.42, 4.6);
    float yaw = u_cam_angles.z + u_look_offset.x + u_time * 0.032;
    float pitch = clamp(u_cam_angles.x + u_look_offset.y, -1.25, 1.25);

    vec3 ro = vec3(
        orbitR * cos(pitch) * sin(yaw),
        orbitR * sin(pitch),
        orbitR * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.75 + right * p.x + up * p.y);

    // Dramatic ISS-style half-day / fiery terminator / sparkling night-city-lights illumination
    vec3 sunDir = normalize(vec3(0.94, 0.16, -0.30));
    if (u_time_mode == 1) sunDir = normalize(vec3(0.96, 0.08, -0.26));
    else if (u_time_mode == 2) sunDir = normalize(vec3(0.60, 0.32, 0.73));
    else if (u_time_mode == 3) sunDir = normalize(vec3(-0.88, 0.14, -0.45));

    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.98, 0.86) * pow(sunDot, 220.0) * 1.9;

    float R_earth = 1.0;
    float R_atmo  = 1.072;
    float bAtmo = dot(ro, rd);
    float discAtmo = bAtmo * bAtmo - (dot(ro, ro) - R_atmo * R_atmo);
    float discEar = bAtmo * bAtmo - (dot(ro, ro) - R_earth * R_earth);

    float tEarthHit = 1e9;
    bool hitEarth = false;

    if (discEar > 0.0) {
        float tHit = -bAtmo - sqrt(discEar);
        if (tHit > 0.0) {
            tEarthHit = tHit;
            hitEarth = true;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos);
            vec3 sp = N;
            sp.xz = rot2(u_time * 0.014) * sp.xz;

            // Equirectangular UV with seam-free textureGrad derivatives
            vec2 euv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);
            vec2 dx = dFdx(euv);
            vec2 dy = dFdy(euv);
            if (abs(dx.x) > 0.5) dx.x -= sign(dx.x);
            if (abs(dy.x) > 0.5) dy.x -= sign(dy.x);

            vec4 earth = textureGrad(u_earth_tex, euv, dx, dy);
            float elev = earth.r;
            float mountain = earth.g;
            float biome = earth.b;
            float city = earth.a;

            float lat = abs(sp.y);
            float seaLevel = 0.50;
            float isLand = smoothstep(seaLevel - 0.008, seaLevel + 0.010, elev);

            // Fast 2-tap tangent-space mountain relief bump normal for terminator shadows
            vec2 stepUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
            vec4 eRight = textureGrad(u_earth_tex, euv + vec2(stepUv.x, 0.0), dx, dy);
            vec4 eDown  = textureGrad(u_earth_tex, euv + vec2(0.0, stepUv.y), dx, dy);
            float hC = elev + mountain * 0.45;
            float dU = (eRight.r + eRight.g * 0.45) - hC;
            float dV = (eDown.r + eDown.g * 0.45) - hC;
            vec3 T = normalize(cross(vec3(0.0, 1.0, 0.0), N) + vec3(1e-5, 0.0, 0.0));
            vec3 B = cross(N, T);
            vec3 bump = normalize(N - (T * dU - B * dV) * (isLand * 14.0));

            float ndl = dot(bump, sunDir);
            float ndlSmooth = dot(N, sunDir);
            float dayMask = smoothstep(-0.12, 0.16, ndlSmooth);

            // Abyssal Cobalt-Sapphire Ocean -> Narrow Turquoise Coral Continental Shelves
            float shelf = smoothstep(seaLevel - 0.032, seaLevel, elev);
            vec3 oceanCol = mix(vec3(0.004, 0.020, 0.088), vec3(0.015, 0.165, 0.295), shelf);

            // Rich Continental Biomes + Cordillera Rock + Polar & Alpine Ice
            vec3 forest = vec3(0.042, 0.185, 0.105);
            vec3 desert = vec3(0.56, 0.43, 0.26);
            vec3 tundra = vec3(0.18, 0.25, 0.22);
            vec3 snow   = vec3(0.93, 0.97, 1.00);
            vec3 landCol = mix(forest, desert, smoothstep(0.32, 0.72, biome) * 0.80);
            landCol = mix(landCol, tundra, smoothstep(0.48, 0.75, lat));
            landCol = mix(landCol, vec3(0.30, 0.33, 0.38), mountain * 0.78);
            float iceMask = smoothstep(0.81, 0.88, lat + (elev - 0.5) * 0.18);
            float peakSnow = smoothstep(0.68, 0.88, elev * 0.65 + mountain * 0.55);
            landCol = mix(landCol, snow, max(iceMask, peakSnow));
            vec3 albedo = mix(oceanCol, landCol, isLand);

            // Physically based GGX Solar Ocean Specular Glint (Hammon height-correlated Smith-GGX)
            vec3 V = -rd;
            vec3 H = normalize(sunDir + V);
            float NoH = max(dot(N, H), 0.0);
            float NoV = max(dot(N, V), 0.001);
            float NoL_s = max(ndlSmooth, 0.0);
            float roughOcean = 0.16;
            float specGGX = D_GGX(NoH, roughOcean) * V_SmithGGX_Hammon(NoV, max(NoL_s, 0.001), roughOcean)
                          * (0.02 + 0.98 * pow(1.0 - max(dot(H, sunDir), 0.0), 5.0));
            vec3 sunTrans = chapmanSolarTrans(ndlSmooth);
            vec3 oceanGlint = sunTrans * specGGX * (1.0 - isLand) * NoL_s * 1.45;

            // Hardware-Texture Swirling Planetary Cyclones + True Sun-Projected Parallax Cloud Drop-Shadow
            vec2 cUv = euv * vec2(2.6, 1.45) + vec2(u_time * 0.0038, 0.0);
            vec4 cl0 = textureGrad(u_cloud_tex, cUv, dx * 2.6, dy * 1.45);
            float cl1 = textureGrad(u_cloud_tex, cUv * 2.1 - vec2(u_time * 0.0022, 0.15), dx * 5.0, dy * 3.0).r;
            float cloudVal = mix(cl0.g, cl1, 0.38);
            float cloudMask = smoothstep(0.57 - 0.04 * u_telemetry.x, 0.81, cloudVal);
            vec2 sunProjUv = vec2(dot(sunDir, T), -dot(sunDir, B)) * (0.015 / max(0.28, NoL_s + 0.20));
            float cloudSh = textureGrad(u_cloud_tex, cUv + sunProjUv, dx * 2.6, dy * 1.45).g;
            float cloudShadow = 1.0 - smoothstep(0.58, 0.82, cloudSh) * 0.68;

            // Physically based Chapman Rayleigh-Mie daylight & crisp twilight (NO flat orange terminator stripe!)
            vec3 sunLight = vec3(1.82, 1.72, 1.60) * sunTrans * max(ndl, 0.0) * cloudShadow;
            vec3 skyAmb = vec3(0.016, 0.040, 0.095) * dayMask;
            vec3 surf = albedo * (sunLight + skyAmb) + oceanGlint * cloudShadow;

            // Crisp Metropolitan Night City-Light Webs + Pulsing GEM Telemetry Hubs
            float nightMask = smoothstep(0.06, -0.18, ndlSmooth);
            float sparkle = 0.65 + 0.75 * pow(hash12(floor(euv * vec2(1200.0, 600.0))), 3.0);
            vec3 cityGlow = vec3(1.85, 1.12, 0.46) * city * sparkle * 1.90;
            float hubPulse = 0.65 + 0.35 * sin(u_time * 3.4 + euv.x * 45.0);
            float hubDot = smoothstep(0.72, 0.94, city) * smoothstep(0.82, 0.96, hash12(floor(euv * vec2(140.0, 70.0))));
            vec3 hubCol = (u_telemetry.z > 1.5) ? vec3(0.96, 0.45, 0.71) : vec3(0.22, 0.84, 0.99);
            surf += (cityGlow + hubCol * hubDot * hubPulse * 3.4) * nightMask * (1.0 - cloudMask * 0.68);

            // Composite Weather Cloud Deck (grazing cloud tops catch warm sunset gold naturally via Chapman transmittance!)
            vec3 cloudTrans = chapmanSolarTrans(ndlSmooth + 0.035);
            vec3 cloudCol = vec3(1.48, 1.44, 1.42) * cloudTrans * max(ndlSmooth + 0.04, 0.0)
                          + vec3(0.022, 0.044, 0.088) * dayMask;
            surf = mix(surf, cloudCol, cloudMask * 0.86);

            // Polar Aurora Borealis Oval (strictly night/twilight visible, delicate emerald-violet curtains!)
            float auroraRing = exp(-pow((lat - 0.875) * 19.0, 2.0));
            float aurTex = textureLod(u_cloud_tex, vec2(euv.x * 4.0 + u_time * 0.02, lat * 3.0), 0.5).g;
            float auroraWave = pow(max(0.0, sin(atan(sp.z, sp.x) * 7.0 + u_time * 0.9 + aurTex * 4.5)), 2.5);
            vec3 aurCol = mix(vec3(0.16, 0.92, 0.72), vec3(0.62, 0.48, 0.98), smoothstep(0.84, 0.93, lat));
            surf += aurCol * auroraRing * auroraWave * smoothstep(0.06, -0.20, ndlSmooth) * (0.68 + 0.45 * u_telemetry.y);

            // Live 9-Sister VTG Geodesic Beacons + Animated Telemetry Radar Ripples on Earth Surface
            for (int bi = 0; bi < 9; ++bi) {
                vec4 bVec = u_vtg_beacons[bi];
                float bW = abs(bVec.w);
                if (bW < 0.01) continue;
                float bd = length(sp - bVec.xyz);
                if (bd < 0.24) {
                    bool isFoc = (u_vtg_focus_idx == bi);
                    bool isAlert = (bVec.w < 0.0);
                    float core = exp(-bd * (isFoc ? 48.0 : 72.0));
                    float pulsePhase = fract(u_time * (isFoc ? 0.65 : 0.38) + float(bi) * 0.13);
                    float rippleR = 0.015 + pulsePhase * (isFoc ? 0.15 : 0.095);
                    float ripple = exp(-abs(bd - rippleR) * 115.0) * (1.0 - pulsePhase);
                    vec3 bCol = isAlert ? vec3(0.99, 0.34, 0.48)
                                : (isFoc ? vec3(0.99, 0.78, 0.22)
                                         : mix(vec3(0.18, 0.88, 0.82), vec3(0.24, 0.74, 0.99), clamp(bW, 0.0, 1.0)));
                    surf += bCol * (core * (isFoc ? 3.2 : 1.9) + ripple * (isFoc ? 2.2 : 1.2)) * (0.65 + 0.55 * bW);
                }
            }

            // Fresnel Atmospheric Rim In-Scattering
            float fresnel = pow(1.0 - max(dot(N, -rd), 0.0), 3.5);
            vec3 atmoRim = mix(vec3(0.14, 0.54, 0.99), vec3(0.22, 0.86, 0.96), 0.45);
            surf += atmoRim * fresnel * (0.30 + 1.28 * max(ndlSmooth + 0.25, 0.0));
            col = surf;
        }
    }

    // Outer Rayleigh Atmospheric Limb Halo (8 steps)
    if (discAtmo > 0.0) {
        float tA0 = max(0.0, -bAtmo - sqrt(discAtmo));
        float tA1 = min(tEarthHit, -bAtmo + sqrt(discAtmo));
        if (tA1 > tA0) {
            vec3 scatter = vec3(0.0);
            float ds = (tA1 - tA0) / 8.0;
            for (int i = 0; i < 8; ++i) {
                vec3 ap = ro + rd * (tA0 + (float(i) + 0.5) * ds);
                float h = (length(ap) - R_earth) / (R_atmo - R_earth);
                float dens = exp(-clamp(h, 0.0, 1.0) * 5.8);
                float dSun = dot(normalize(ap), sunDir);
                float sunLit = smoothstep(-0.22, 0.35, dSun);
                vec3 rayleigh = mix(vec3(0.12, 0.48, 0.99), vec3(0.28, 0.88, 0.97), 0.36);
                rayleigh += vec3(0.88, 0.36, 0.16) * exp(-pow(dSun * 5.0, 2.0)) * 0.46;
                scatter += rayleigh * dens * (0.14 + 0.96 * sunLit) * ds;
            }
            col += scatter * (hitEarth ? 1.05 : 2.20);
        }
    }

    // 3D Geodesic Orbital Telemetry Ring + Live Satellite Beacon
    vec3 ringN = normalize(vec3(0.25, 0.91, -0.32));
    float denom = dot(rd, ringN);
    if (abs(denom) > 1e-4) {
        float tRing = -dot(ro, ringN) / denom;
        if (tRing > 0.0 && tRing < tEarthHit) {
            vec3 rp = ro + rd * tRing;
            float dRing = abs(length(rp) - 1.24);
            float line = exp(-dRing * 210.0) * 0.68 + exp(-dRing * 45.0) * 0.13;
            float ang = atan(rp.z, rp.x);
            float sat = exp(-pow(sin((ang - u_time * (0.55 + 0.45 * u_vtg_env.x)) * 0.5), 2.0) * 280.0);
            vec3 ringTint = (u_telemetry.w > 1.5 || u_vtg_env.y < 0.75) ? vec3(0.98, 0.44, 0.52)
                            : ((u_vtg_env.y < 0.99) ? vec3(0.98, 0.76, 0.28) : vec3(0.22, 0.82, 0.98));
            col += ringTint * (line * 0.76 + sat * exp(-dRing * 60.0) * 2.5);
        }
    }
    return col;
}

// ============================================================================
// MODE 0, 2, 3: 60 FPS SUPERSONIC ALPINE FJORD FLIGHT DECK & CLOUD DIVE
// ============================================================================
vec3 renderFlightDeck(vec2 uv) {
    vec2 p = uv * 2.0 - 1.0;
    p.x *= u_res.x / max(1.0, u_res.y);

    float pitch = u_cam_angles.x + u_look_offset.y;
    float roll  = u_cam_angles.y;
    float yaw   = u_cam_angles.z + u_look_offset.x;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right0 = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up0 = cross(fwd, right0);
    float cr = cos(roll), sr = sin(roll);
    vec3 right = right0 * cr + up0 * sr;
    vec3 up    = -right0 * sr + up0 * cr;

    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);
    vec3 ro = u_cam_pos;
    bool kedwActive = (u_cam_mode == 0 && u_kedw_state.w > 0.5);
    if (kedwActive) ro.y = max(ro.y, 0.7045);

    vec3 sunDir, sunCol, skyZenith, skyHorizon;
    float auroraStr;
    getSunAndPalette(sunDir, sunCol, skyZenith, skyHorizon, auroraStr);
    vec3 skyCol = renderSky(rd, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);

    // 1-Tap Hardware-Texture Cone-Accelerated Alpine Terrain Raymarch (or exact flat KEDW Rogers Playa)
    float maxDist = 128.0;
    float t = kedwActive ? 0.001 : 0.08;
    float prevT = kedwActive ? 0.0005 : t;
    bool hitTerrain = false;
    int maxSteps = u_terrain_steps;

    if (kedwActive && rd.y < -1e-5 && ro.y > 0.70439) {
        float tPlaya = (0.70439 - ro.y) / rd.y;
        if (tPlaya > 0.0005 && tPlaya < maxDist && length(ro.xz + rd.xz * tPlaya - u_kedw_state.xz) < 15.0) {
            t = tPlaya;
            hitTerrain = true;
        }
    }

    if (!hitTerrain) {
        for (int i = 0; i < 112; ++i) {
            if (i >= maxSteps || t > maxDist) break;
            vec3 pos = ro + rd * t;
            if (pos.y > 5.0 && rd.y > 0.0) break;
            float lod = clamp(log2(1.0 + t * 0.09), 0.0, 4.0);
            float h = sampleTerrainFast(pos.xz, lod);
            float diff = pos.y - h;
            if (diff < 0.0035 * t) {
                // 4-step binary refinement for razor-smooth coastlines & knife-edge alpine peaks
                float lo = prevT;
                float hi = t;
                for (int b = 0; b < 4; ++b) {
                    float mid = 0.5 * (lo + hi);
                    vec3 mp = ro + rd * mid;
                    if (mp.y - sampleTerrainHeight(mp.xz, 0.0) < 0.0) hi = mid;
                    else lo = mid;
                }
                t = 0.5 * (lo + hi);
                hitTerrain = true;
                break;
            }
            prevT = t;
            float stepScale = (pos.y < 0.45) ? 0.38 : 0.48;
            t += max(kedwActive ? 0.003 : 0.04, diff * stepScale + t * 0.0085);
        }
    }

    // Analytical Fjord / Ocean Water Plane Intersection at y = 0.0 (suppressed inside KEDW playa basin)
    float tWater = 1e9;
    bool hitWater = false;
    if (rd.y < -1e-4 && ro.y > 0.0) {
        float tw = -ro.y / rd.y;
        if (tw > 0.05 && tw < maxDist && (!hitTerrain || tw < t)) {
            vec2 w_xz = ro.xz + rd.xz * tw;
            bool in_kedw_basin = (kedwActive && length(w_xz - u_kedw_state.xz) < 38.0);
            if (!in_kedw_basin) {
                tWater = tw;
                hitWater = true;
            }
        }
    }

    vec3 col = skyCol;
    float sceneT = maxDist;

    if (hitWater) {
        sceneT = tWater;
        vec3 wp = ro + rd * tWater;
        float depth = max(0.0, -sampleTerrainHeight(wp.xz, 0.5));

        // 2-tap Hardware Animated Gerstner/Worley Wave Normals
        vec2 wuv1 = wp.xz * 0.14 + vec2(u_time * 0.035, u_time * 0.018);
        vec2 wuv2 = wp.xz * 0.34 - vec2(u_time * 0.048, -u_time * 0.028);
        vec3 c1 = textureLod(u_cloud_tex, wuv1, 0.5).rgb;
        vec3 c2 = textureLod(u_cloud_tex, wuv2, 0.5).rgb;
        float waveScale = 0.15 / (1.0 + tWater * 0.032);
        vec3 wN = normalize(vec3(
            ((c1.r - 0.5) + (c2.b - 0.5) * 0.65) * waveScale,
            1.0,
            ((c1.g - 0.5) - (c2.r - 0.5) * 0.65) * waveScale
        ));

        vec3 reflDir = reflect(rd, wN);
        reflDir.y = max(reflDir.y, 0.02);
        vec3 reflSky = renderSkyFast(reflDir, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);

        float fresnel = 0.028 + 0.972 * pow(1.0 - max(dot(-rd, wN), 0.0), 4.5);
        vec3 deepWater = vec3(0.007, 0.032, 0.088);
        vec3 shallowWater = vec3(0.030, 0.21, 0.31);
        vec3 waterBody = mix(shallowWater, deepWater, smoothstep(0.0, 0.28, depth));

        // Soft organic foam & translucent shallow shoreline blend (zero jagged edges!)
        float shoreBlend = smoothstep(0.0, 0.045, depth);
        float foam = smoothstep(0.032, 0.002, depth) * smoothstep(0.28, 0.78, c2.b) * 0.68;
        vec3 H = normalize(sunDir - rd);
        float sunSpec = pow(max(dot(wN, H), 0.0), 260.0) * 4.8;
        col = mix(waterBody, reflSky * 0.85, clamp(fresnel * 1.05, 0.0, 0.92));
        col += sunCol * sunSpec * shoreBlend;
        col = mix(vec3(0.11, 0.19, 0.22), col, shoreBlend);
        col = mix(col, vec3(0.80, 0.93, 1.00), foam);

        float fog = 1.0 - exp(-tWater * 0.0145);
        col = mix(col, mix(skyHorizon, skyZenith, 0.26), clamp(fog, 0.0, 0.96));
        col = mix(col, skyCol, smoothstep(maxDist * 0.64, maxDist * 0.98, tWater));
    } else if (hitTerrain) {
        sceneT = t;
        vec3 pos = ro + rd * t;
        vec4 tData = sampleTerrainData(pos.xz, clamp(log2(1.0 + t * 0.05), 0.0, 2.5));
        float dKedw = kedwActive ? length(pos.xz - u_kedw_state.xz) : 999.0;
        vec3 N = (kedwActive && dKedw < 15.0) ? vec3(0.0, 1.0, 0.0) : terrainNormal(pos.xz, t);
        float slope = 1.0 - clamp(N.y, 0.0, 1.0);

        // Single-eval close-up rock strata & glacial micro-grain
        float micro = textureLod(u_cloud_tex, pos.xz * 0.22, 0.0).b;
        float strata = sin(pos.y * 16.5 + micro * 2.8) * 0.5 + 0.5;
        vec3 rockDark = vec3(0.075, 0.105, 0.155);
        vec3 rockGranite = vec3(0.24, 0.29, 0.36);
        vec3 rock = mix(rockDark, rockGranite, strata * 0.68 + micro * 0.32);

        vec3 tundra = mix(vec3(0.052, 0.175, 0.135), vec3(0.145, 0.255, 0.185), micro);
        vec3 snow = vec3(0.90, 0.955, 1.00);

        float vegMask = smoothstep(1.38, 0.20, pos.y) * smoothstep(0.42, 0.10, slope);
        // Curvature channel (tData.a) traps powder snow in glacial bowls & knife-edge crests
        float snowLine = 0.98 + 0.32 * sin(pos.x * 0.08 + pos.z * 0.06) + slope * 1.42;
        float snowMask = kedwActive ? 0.0 : smoothstep(snowLine - 0.22, snowLine + 0.26, pos.y + (tData.a - 0.5) * 0.38 + micro * 0.16);

        vec3 albedo = mix(rock, tundra, vegMask);
        albedo = mix(albedo, snow, snowMask);
        vec3 rwLightEmit = vec3(0.0);

        if (kedwActive) {
            // Edwards AFB (KEDW) Rogers Dry Lakebed Playa + Mojave Desert & Concrete Runway 22L/04R
            float playaCrack = textureLod(u_cloud_tex, pos.xz * 0.85, 0.0).r;
            vec3 playaAlkali = mix(vec3(0.48, 0.41, 0.32), vec3(0.56, 0.49, 0.38), micro * 0.65 + playaCrack * 0.35);
            vec3 mojaveSand  = mix(vec3(0.30, 0.25, 0.18), vec3(0.42, 0.34, 0.25), strata * 0.55 + micro * 0.45);
            float inPlaya = 1.0 - smoothstep(7.5, 14.5, dKedw);
            albedo = mix(mojaveSand, playaAlkali, inPlaya);

            // Rogers Dry Lakebed N-S emergency lakebed runway 17/35 stripe
            vec2 relRw = pos.xz - u_kedw_state.xz;
            float lake17 = smoothstep(0.022, 0.008, abs(relRw.x - 1.2)) * step(abs(relRw.y), 3.8);
            albedo = mix(albedo, vec3(0.36, 0.31, 0.24), lake17 * inPlaya * 0.65);

            // KEDW 22L/04R Concrete Runway (15,024 ft = 4.579 km x 300 ft = 0.0914 km, true heading 236/056 deg)
            vec2 rwDir  = vec2(-0.8290376, -0.5591929); // sin(236 deg), cos(236 deg)
            vec2 rwPerp = vec2( 0.5591929, -0.8290376);
            float along = dot(relRw, rwDir);
            float across = dot(relRw, rwPerp);

            float onShoulder = step(abs(along), 2.48) * step(abs(across), 0.062);
            float onRunway   = step(abs(along), 2.2895) * step(abs(across), 0.0457);
            if (onShoulder > 0.5) {
                albedo = vec3(0.11, 0.11, 0.12);
            }
            if (onRunway > 0.5) {
                float slabGrid = 0.94 + 0.06 * step(0.05, fract(along * 66.0)) * step(0.05, fract(across * 66.0));
                float skid = exp(-pow(across * 85.0, 2.0)) * smoothstep(1.45, 1.95, abs(along)) * smoothstep(2.22, 1.98, abs(along));
                vec3 concrete = vec3(0.34, 0.34, 0.35) * slabGrid * (1.0 - 0.38 * skid);
                // White centerline dashes, edge stripes, threshold piano keys & aiming blocks
                float clDash = step(abs(across), 0.0009) * step(abs(along), 2.08) * step(fract((along + 2.2895) * 16.4), 0.58);
                float edgeLine = step(abs(abs(across) - 0.0435), 0.0009) * step(abs(along), 2.28);
                float pianoKeys = step(2.13, abs(along)) * step(abs(along), 2.26) * step(abs(across), 0.040) * step(fract(across * 165.0), 0.56);
                float aimBars = step(abs(abs(along) - 1.95), 0.025) * step(abs(abs(across) - 0.016), 0.0045);
                float paintMask = clamp(clDash + edgeLine + pianoKeys + aimBars, 0.0, 1.0);
                albedo = mix(concrete, vec3(0.92, 0.93, 0.95), paintMask);
            }
            // Runway edge & threshold lights (every 60 m along runway boundary)
            float edgeDist = abs(abs(across) - 0.0472);
            if (abs(along) < 2.31 && edgeDist < 0.0022) {
                float spacing = abs(fract(along / 0.060 + 0.5) - 0.5) * 0.060;
                float ptGlow = exp(-(edgeDist * edgeDist + spacing * spacing) * 1600000.0);
                rwLightEmit += vec3(2.4, 2.1, 1.4) * ptGlow;
            }
            float threshDist = abs(abs(along) - 2.290);
            if (abs(across) < 0.048 && threshDist < 0.0025) {
                float ptT = exp(-(threshDist * threshDist + pow(abs(fract(across * 100.0) - 0.5) * 0.01, 2.0)) * 1200000.0);
                rwLightEmit += ((along > 0.0) ? vec3(2.4, 0.25, 0.20) : vec3(0.25, 2.4, 0.55)) * ptT;
            }
        }

        // Pre-baked CP/M Horizon Shadow blended with ultra-fast 6-tap long-range TMU shadow!
        float shadow = kedwActive ? 1.0 : mix(1.0, tData.g, 0.65);
        if (u_shadows > 0 && (!kedwActive || dKedw > 13.0)) {
            float st = 0.45;
            float res = 1.0;
            for (int si = 0; si < 6; ++si) {
                vec3 sp = pos + sunDir * st;
                float sh = sp.y - sampleTerrainHeight(sp.xz, 1.5);
                res = min(res, 6.5 * sh / st);
                if (res < 0.08) break;
                st *= 1.85;
            }
            shadow *= clamp(res, 0.16, 1.0);
        }

        // Pre-baked Multi-Radius CP/M Cavity Ambient Occlusion (zero extra ALU!)
        float ao = (u_ao > 0 && !kedwActive) ? mix(0.48, 1.0, tData.b) : 1.0;

        float ndl = max(dot(N, sunDir), 0.0);
        float skyBounce = 0.42 + 0.58 * N.y;
        vec3 direct = sunCol * ndl * shadow;
        vec3 ambient = mix(skyHorizon * 0.36, skyZenith * 1.50, skyBounce) * ao;
        vec3 H = normalize(sunDir - rd);
        float iceSpec = pow(max(dot(N, H), 0.0), 46.0) * snowMask * shadow * 0.54;

        col = albedo * (direct + ambient) + sunCol * iceSpec + rwLightEmit;

        float fog = 1.0 - exp(-t * (kedwActive ? 0.0085 : 0.0135));
        float valleyMist = kedwActive ? 0.0 : (exp(-max(0.0, pos.y) * 1.40) * (1.0 - exp(-t * 0.030)) * 0.44);
        vec3 fogCol = mix(skyHorizon, skyZenith, 0.24) + sunCol * pow(max(dot(rd, sunDir), 0.0), 8.0) * 0.20;
        col = mix(col, fogCol, clamp(fog + valleyMist, 0.0, 0.97));
        col = mix(col, skyCol, smoothstep(maxDist * 0.64, maxDist * 0.98, t));
    }

    vec4 clouds = raymarchClouds(ro, rd, sceneT, sunDir, sunCol, mix(skyHorizon, skyZenith, 0.45));
    col = col * (1.0 - clouds.a) + clouds.rgb;
    col += renderTelemetryGates(ro, rd, sceneT);
    return col;
}

// ============================================================================
// SHARED 3D ANALYTIC SDF: SPACEX STARSHIP + SUPER HEAVY BOOSTER (PBR 304L STEEL)
// ============================================================================
float sdBox3(vec3 p, vec3 b) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0);
}

// Ship-local frame: +y = nose, +z = gleaming 304L stainless steel leeward, -z = black TPS belly, +-x = flaps
vec2 mapStarship3D(vec3 q, bool hasBooster) {
    float R = 0.24;
    float yBot = hasBooster ? -1.68 : -0.78;
    float yOgive = hasBooster ? 1.02 : 0.18;
    float yTop = hasBooster ? 1.66 : 0.82;

    float nt = clamp((q.y - yOgive) / max(0.01, yTop - yOgive), 0.0, 1.0);
    // Smooth tangent ogive nosecone radius profile
    float radY = R * sqrt(max(0.0, 1.0 - nt * nt));
    float dRad = (length(q.xz) - radY) * mix(1.0, 0.72, nt);
    float dBody = max(dRad, max(yBot - q.y, q.y - yTop));
    float matId = 1.0; // 1 = 304L brushed stainless steel

    // Dark vented titanium hot-stage interstage ring (Stage 1)
    if (hasBooster) {
        float dHS = max(length(q.xz) - (R + 0.007), abs(q.y - 0.11) - 0.068);
        if (dHS < dBody) {
            dBody = dHS;
            matId = 3.0; // dark titanium / hot-stage vents
        }
        // Booster aft engine skirt flange
        float dSkirt = max(length(q.xz) - (R + 0.010), abs(q.y - (yBot + 0.05)) - 0.05);
        if (dSkirt < dBody) {
            dBody = dSkirt;
            matId = 3.0;
        }
        // 4 Titanium Grid Fins near top of Super Heavy (rotated 45 deg in XZ)
        vec3 gf = q - vec3(0.0, -0.05, 0.0);
        gf.xz = abs(rot2(0.785398) * gf.xz);
        float dFin = sdBox3(gf - vec3(0.28, 0.0, 0.0), vec3(0.11, 0.055, 0.018));
        float dFin2 = sdBox3(gf - vec3(0.0, 0.0, 0.28), vec3(0.018, 0.055, 0.11));
        float dGrid = min(dFin, dFin2);
        if (dGrid < dBody) {
            dBody = dGrid;
            matId = 3.0;
        }
    }

    // Starship Aft & Forward Articulated Aerodynamic Flaps
    float yAft0 = hasBooster ? 0.20 : -0.74;
    float yFwd0 = hasBooster ? 1.04 : 0.20;
    vec3 qSym = vec3(abs(q.x), q.y, q.z + 0.035);

    // Aft flap trapezoid (swept upper edge)
    float aftT = clamp((qSym.y - yAft0) / 0.40, 0.0, 1.0);
    float aftSpan = mix(0.23, 0.09, aftT);
    float dAft = sdBox3(qSym - vec3(R + aftSpan * 0.45, yAft0 + 0.19, 0.0), vec3(aftSpan * 0.55, 0.20, 0.016)) * 0.85;

    // Forward flap trapezoid
    float fwdT = clamp((qSym.y - yFwd0) / 0.34, 0.0, 1.0);
    float fwdSpan = mix(0.16, 0.04, fwdT);
    float dFwd = sdBox3(qSym - vec3(radY * 0.90 + fwdSpan * 0.45, yFwd0 + 0.16, 0.0), vec3(fwdSpan * 0.55, 0.17, 0.014)) * 0.85;

    float dFlaps = min(dAft, dFwd);
    if (dFlaps < dBody) {
        dBody = dFlaps;
        matId = 4.0; // flap (stainless back / black TPS leading edge & belly)
    }

    // Longitudinal black cable raceway / COPV chine on dorsal side
    float dChine = sdBox3(q - vec3(0.0, (yBot + yOgive) * 0.5, R + 0.008), vec3(0.022, (yOgive - yBot) * 0.46, 0.014));
    if (dChine < dBody) {
        dBody = dChine;
        matId = 3.0;
    }

    return vec2(dBody, matId);
}

vec3 calcStarshipNormal(vec3 q, bool hasBooster) {
    const float e = 0.0028;
    const vec2 k = vec2(1.0, -1.0);
    return normalize(
        k.xyy * mapStarship3D(q + k.xyy * e, hasBooster).x +
        k.yyx * mapStarship3D(q + k.yyx * e, hasBooster).x +
        k.yxy * mapStarship3D(q + k.yxy * e, hasBooster).x +
        k.xxx * mapStarship3D(q + k.xxx * e, hasBooster).x
    );
}

// Physically based 304L Brushed Stainless Steel + Black Ceramic TPS Heatshield Shading (O'Reilly PBR Digest)
vec3 shadeStarshipPBR(
    vec3 q,
    vec3 N,
    vec3 V,
    vec3 sunDir,
    vec3 sunCol,
    vec3 skyZen,
    vec3 skyHor,
    float matId,
    bool hasBooster,
    float throttle,
    float plasmaHeat,
    float altKm
) {
    // Windward TPS ceramic tile mask on Starship upper stage (-z belly & flap leading edges)
    float shipBottomY = hasBooster ? 0.17 : -0.82;
    float onShip = smoothstep(shipBottomY - 0.02, shipBottomY + 0.03, q.y);
    float windward = smoothstep(0.18, -0.14, N.z) * onShip;
    float isTps = (matId > 3.5) ? smoothstep(0.08, -0.15, N.z) : ((matId < 1.5) ? windward : 0.0);

    // Circumferential stainless-steel tank weld rings + longitudinal cold-rolled grain
    float weldBand = exp(-pow(sin(q.y * 28.0) * 9.0, 2.0));
    float az = atan(q.x, q.z);
    float brushed = textureLod(u_cloud_tex, vec2(az * 0.9, q.y * 1.4), 0.4).r;

    // Hexagonal ceramic TPS tile seam pattern on windward heatshield
    vec2 tileUv = vec2(az * 24.0, q.y * 38.0);
    vec2 tf = abs(fract(tileUv) - 0.5);
    float tileGap = smoothstep(0.43, 0.49, max(tf.x, tf.y));

    // Cryogenic white LOX frost bands along upper liquid-oxygen tank sections (low altitude)
    float frostBand = (1.0 - smoothstep(12.0, 48.0, altKm)) * (1.0 - isTps) * (matId < 1.5 ? 1.0 : 0.0);
    float frostMask = frostBand * (
        smoothstep(0.32, 0.06, abs(q.y - (hasBooster ? -0.55 : -0.15))) +
        smoothstep(0.24, 0.05, abs(q.y - (hasBooster ? 0.55 : 0.05)))
    ) * (0.45 + 0.55 * brushed);
    frostMask = clamp(frostMask * 0.62, 0.0, 0.72);

    float NoL = max(dot(N, sunDir), 0.0);
    float NoV = max(dot(N, V), 0.001);
    vec3 H = normalize(sunDir + V);
    float NoH = max(dot(N, H), 0.0);
    float LoH = max(dot(sunDir, H), 0.0);

    // Environment reflection approximation (crisp mirror-brushed silver-steel IBL!)
    vec3 R = reflect(-V, N);
    float rElev = clamp(R.y, -1.0, 1.0);
    // Keep dorsal steel reflecting clean high-contrast metallic sky/horizon rather than muddy orange wash
    vec3 metalHor = mix(skyHor, vec3(0.54, 0.58, 0.66), 0.45 * clamp(plasmaHeat * 1.4, 0.0, 1.0));
    vec3 metalZen = mix(skyZen, vec3(0.06, 0.11, 0.24), 0.55 * clamp(plasmaHeat * 1.4, 0.0, 1.0));
    vec3 envSky = mix(metalHor, metalZen, pow(clamp(rElev, 0.0, 1.0), 0.48));
    vec3 envGnd = mix(vec3(0.05, 0.07, 0.11), metalHor * 0.36, smoothstep(-0.65, 0.0, rElev));
    vec3 envCol = mix(envGnd, envSky, smoothstep(-0.08, 0.12, rElev));
    // Sharp horizontal chrome sheen band along cylindrical reflection horizon
    float chromeBand = exp(-pow(rElev * 5.2, 2.0)) * 0.34;

    // 1. Bare 304L Brushed Stainless Steel (Complex-IOR Conductor Fresnel + Hammon Smith-GGX)
    float roughSteel = clamp(0.11 + 0.12 * brushed + 0.18 * weldBand, 0.07, 0.42);
    vec3 F_steel = F_Conductor(LoH, vec3(2.50, 2.55, 2.45), vec3(3.60, 3.55, 3.35));
    vec3 F_env   = F_Conductor(NoV, vec3(2.50, 2.55, 2.45), vec3(3.60, 3.55, 3.35));
    vec3 specSteel = F_steel * D_GGX(NoH, roughSteel) * V_SmithGGX_Hammon(NoV, max(NoL, 0.001), roughSteel) * NoL * sunCol * 2.85;
    // Multi-bounce conductor IBL reflectance (gleaming metallic silver-steel!)
    vec3 steelCol = specSteel + (envCol + vec3(0.75, 0.80, 0.88) * chromeBand) * F_env * (0.98 - 0.32 * roughSteel)
                  + vec3(0.16, 0.18, 0.21) * NoL * sunCol * 0.28;
    // Subtle violet-magenta plasma rim reflection gleaming off brushed steel flanks during Martian EDL
    if (plasmaHeat > 0.02) {
        float rimPl = pow(1.0 - NoV, 2.4) * smoothstep(-0.35, 0.55, -N.z + abs(N.x) * 0.85);
        steelCol += vec3(1.15, 0.34, 0.88) * rimPl * plasmaHeat * 0.85;
    }
    steelCol *= (1.0 - 0.26 * weldBand);
    // Blend cryogenic LOX white frost over cold steel
    vec3 frostCol = vec3(0.86, 0.91, 0.96) * (NoL * sunCol * 0.95 + envSky * 0.32);
    steelCol = mix(steelCol, frostCol, frostMask);

    // 2. Dark Vented Titanium Interstage / Grid Fins (matId == 3)
    float ventGrid = (matId > 2.5 && matId < 3.5) ? smoothstep(0.2, 0.8, sin(az * 28.0) * sin(q.y * 80.0)) : 0.0;
    vec3 darkTi = (vec3(0.06, 0.07, 0.09) + vec3(0.22, 0.24, 0.28) * NoL * sunCol + envCol * 0.20) * (1.0 - 0.55 * ventGrid);

    // 3. Matte Black Hexagonal Ceramic TPS Heatshield Tiles
    float roughTps = 0.68;
    float specTps = D_GGX(NoH, roughTps) * V_SmithGGX_Hammon(NoV, max(NoL, 0.001), roughTps) * 0.045 * NoL;
    vec3 tpsCol = (vec3(0.024, 0.026, 0.032) * (1.0 - 0.45 * tileGap)) * (NoL * sunCol * 1.15 + envSky * 0.28) + sunCol * specTps;

    vec3 surf = (matId > 2.5 && matId < 3.5) ? darkTi : mix(steelCol, tpsCol, isTps);

    // Raptor Methalox Plume Upward Bounce Light onto Aft Steel & Flaps
    float yBot = hasBooster ? -1.68 : -0.78;
    float aftProx = exp(-max(0.0, q.y - yBot) * 1.55);
    float downFacing = 0.35 + 0.65 * clamp(-N.y * 0.6 + 0.4, 0.0, 1.0);
    vec3 plumeBounceCol = mix(vec3(1.15, 0.64, 0.28), vec3(0.45, 0.76, 1.35), smoothstep(15.0, 55.0, altKm));
    surf += plumeBounceCol * throttle * aftProx * downFacing * mix(0.65, 0.22, isTps);

    // Hypersonic Entry 1,926 K Planck Blackbody Incandescence on Windward TPS Belly & Flap Leading Edges
    if (plasmaHeat > 0.02) {
        float stagFocus = clamp(-N.z * 0.95 + 0.15, 0.0, 1.0);
        float noseHeat = smoothstep(0.05, 0.78, q.y) * 0.45 + 0.55;
        float flapLead = (matId > 3.5) ? 1.18 : 1.0;
        float tNorm = clamp(plasmaHeat * stagFocus * noseHeat * flapLead * (0.85 + 0.25 * brushed), 0.0, 1.0);
        surf += blackbodyGlow(tNorm) * (0.35 + 0.65 * isTps) * (1.0 - 0.28 * tileGap);
    }

    return surf;
}

// ============================================================================
// MODE 4: TRUE 3D PBR STARSHIP LAUNCH (STARBASE BOCA CHICA -> HOT-STAGE -> LEO)
// ============================================================================
vec3 renderMarsLaunch(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float altKm = max(0.0, u_mars_phys.x);
    float velKms = max(0.0, u_mars_phys.y);
    float stageFlag = floor(u_mars_phys.z * 0.5);
    bool hasBooster = (stageFlag < 0.5);
    float throttle = clamp(u_mars_phys.z - stageFlag * 2.0, 0.0, 1.0);
    float plumeExp = clamp(u_mars_phys.w, 0.0, 1.0);

    // Subtle acoustic launch camera vibration during lower-atmosphere 33-Raptor burn
    float spaceFac = smoothstep(10.0, 82.0, altKm);
    float shake = (1.0 - spaceFac) * throttle * 0.0038;
    p += vec2(sin(u_time * 53.0), cos(u_time * 67.0)) * shake;

    // Heroic 3D SpaceX Webcast Chase Camera orbiting Starship (drag mouse to orbit 360 deg!)
    float camYaw = -0.62 + u_look_offset.x * 1.4 + sin(u_time * 0.14) * 0.06;
    float camPitch = clamp(-0.08 + 0.12 * spaceFac + u_look_offset.y * 0.85, -0.78, 0.68);
    float camDist = hasBooster ? 6.45 : 4.45;
    vec3 target = vec3(-0.18, hasBooster ? -0.92 : -0.20, 0.0);
    vec3 ro = target + vec3(
        camDist * cos(camPitch) * sin(camYaw),
        camDist * sin(camPitch),
        camDist * cos(camPitch) * cos(camYaw)
    );
    vec3 fwd = normalize(target - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Dramatic Golden-Hour / Deep-Cobalt Nishita-Inspired Rayleigh-Mie Sky (ZERO washed-out grey mist!)
    vec3 sunDir = normalize(vec3(0.76, 0.19, 0.62));
    vec3 sunCol = mix(vec3(1.95, 1.42, 0.96), vec3(1.68, 1.64, 1.60), spaceFac);
    vec3 skyZen = mix(vec3(0.015, 0.075, 0.275), vec3(0.001, 0.002, 0.006), spaceFac);
    vec3 skyHor = mix(vec3(0.74, 0.52, 0.38), vec3(0.04, 0.18, 0.48), smoothstep(2.5, 42.0, altKm));
    skyHor = mix(skyHor, vec3(0.002, 0.005, 0.014), spaceFac);

    float elevSky = clamp(rd.y, 0.0, 1.0);
    vec3 skyDay = mix(skyHor, skyZen, pow(elevSky, 0.42));
    float sDot = max(dot(rd, sunDir), 0.0);
    // Warm golden Mie forward-scattering aureole near Boca Chica sun + crisp solar disc
    skyDay += vec3(1.22, 0.68, 0.30) * phaseSchlick(sDot, 0.72) * (1.0 - spaceFac * 0.85) * 1.48;
    vec3 spaceBg = renderStars(rd);
    vec3 col = mix(skyDay, spaceBg, spaceFac);
    col += vec3(1.90, 1.55, 1.18) * (pow(sDot, 220.0) * 1.6 + smoothstep(0.9988, 0.9997, sDot) * 5.2);

    // 1. Scale-Accurate Sweeping Boca Chica Coastal Horizon -> Curved Orbital Earth at High Altitude!
    // Tall 20m Starbase Orbital Launch Mount puts concrete flame trench cleanly at yGround = -2.72 even at T+0!
    float padDropY = min(altKm * 15.5, 14.0);
    float yGround = -2.72 - padDropY;
    float Re = mix(680.0, 63.78, smoothstep(2.0, 44.0, altKm));
    vec3 earthC = vec3(0.0, yGround - Re - max(0.0, altKm - 1.0) * 0.09, 0.0);
    vec3 ocE = ro - earthC;
    float bE = dot(ocE, rd);
    float discE = bE * bE - (dot(ocE, ocE) - Re * Re);
    float tScene = 1e9;

    if (discE > 0.0) {
        float tHit = -bE - sqrt(discE);
        if (tHit > 0.0) {
            tScene = tHit;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos - earthC);
            vec2 euv = vec2(
                fract(0.23 + atan(N.x, N.z) * 0.15915 + u_time * 0.0004),
                clamp(0.36 - asin(clamp(N.y, -1.0, 1.0)) * 0.3183 + 0.16, 0.02, 0.98)
            );
            vec4 ear = textureLod(u_earth_tex, euv, clamp(altKm * 0.015, 0.0, 2.5));
            float lowWave = textureLod(u_terrain_tex, pos.xz * 0.16 + vec2(u_time * 0.012, 0.0), 0.3).r;
            float isLand = smoothstep(0.49, 0.515, ear.r);

            // Wide Boca Chica concrete launch pad & coastal marsh dunes on left, sparkling Gulf of Mexico on right
            float coast = smoothstep(0.6, 3.6, pos.x - pos.z * 0.25 + (lowWave - 0.5) * 2.4);
            float padApron = exp(-dot(pos.xz + vec2(0.55, 0.05), pos.xz + vec2(0.55, 0.05)) * 0.065) * (1.0 - smoothstep(2.0, 9.0, altKm));
            vec3 gulfDeep = mix(vec3(0.005, 0.036, 0.125), vec3(0.016, 0.20, 0.35), 0.25 + 0.75 * lowWave);
            vec3 dunes = mix(vec3(0.09, 0.14, 0.09), vec3(0.32, 0.26, 0.18), lowWave);
            dunes = mix(dunes, vec3(0.16, 0.17, 0.19), padApron * 0.90);
            vec3 lowAlb = mix(dunes, gulfDeep, coast);
            vec3 hiAlb = mix(gulfDeep, mix(vec3(0.08, 0.20, 0.11), vec3(0.44, 0.35, 0.23), ear.b), isLand);
            vec3 albedo = mix(lowAlb, hiAlb, smoothstep(3.0, 24.0, altKm));

            // Analytical Gerstner wave normal perturbation on Gulf of Mexico water
            float w1 = sin(pos.x * 1.4 + pos.z * 1.1 - u_time * 2.4);
            float w2 = cos(pos.x * 3.2 - pos.z * 2.4 + u_time * 3.1);
            vec3 waterN = normalize(N + vec3(w1 * 0.055 + w2 * 0.028, 0.0, w2 * 0.045) * (coast * (1.0 - spaceFac)));
            float NoL = max(dot(waterN, sunDir), 0.14);
            vec3 Hw = normalize(sunDir - rd);
            float oceanGlint = D_GGX(max(dot(waterN, Hw), 0.0), 0.14) * V_SmithGGX_Hammon(max(dot(waterN, -rd), 0.01), NoL, 0.14)
                             * coast * (1.0 - spaceFac * 0.8) * 0.82;

            // Warm Raptor exhaust illumination + delicate Boca Chica surf foam right along the shoreline!
            float padGlow = exp(-dot(pos.xz, pos.xz) * 0.18) * throttle * (1.0 - smoothstep(1.2, 4.5, altKm));
            float surfLine = exp(-abs(coast - 0.50) * 14.0) * (0.45 + 0.55 * lowWave) * (1.0 - smoothstep(2.0, 10.0, altKm));
            vec3 surf = albedo * sunCol * NoL * 0.85 + sunCol * oceanGlint
                      + vec3(0.86, 0.90, 0.95) * surfLine * 0.34
                      + vec3(2.25, 1.10, 0.36) * padGlow * 1.65;

            // Distant coastal cumulus clouds only at high altitude (zero giant blurry clouds under the pad!)
            float hiCloudMix = smoothstep(2.5, 16.0, altKm);
            if (hiCloudMix > 0.01) {
                vec2 cUv = pos.xz * 0.032 + vec2(u_time * 0.004, altKm * 0.002);
                float cl = textureLod(u_cloud_tex, cUv, clamp(altKm * 0.01, 0.0, 1.8)).r;
                float cMask = smoothstep(0.50, 0.82, cl) * hiCloudMix;
                surf = mix(surf, vec3(0.95, 0.94, 0.92) * (NoL * 1.12 + 0.14), cMask * 0.68);
            }

            // Seamless atmospheric coastal horizon haze dissolving Gulf cleanly into skyDay / orbital limb
            float horFog = 1.0 - exp(-tHit * mix(0.014, 0.0022, spaceFac));
            float grazing = pow(1.0 - max(dot(N, -rd), 0.0), 3.6);
            vec3 limbCol = mix(skyDay, vec3(0.14, 0.54, 1.00) * 1.45, spaceFac);
            surf = mix(surf, limbCol, clamp(horFog * 0.86 + grazing * 0.62, 0.0, 0.99));
            col = surf;
        }
    } else {
        float limb = exp(-pow(abs(rd.y + 0.04 + 0.16 * spaceFac) * 15.0, 2.0));
        col += vec3(0.18, 0.58, 1.00) * limb * (0.45 + 0.65 * spaceFac);
    }

    // 2. 3D Open-Truss Dark Gunmetal PBR Mechazilla Catch Tower + Chopsticks + Grounded Concrete OLM (alt < 2.8 km)
    float padVis = smoothstep(2.8, 0.02, altKm);
    if (padVis > 0.01) {
        vec3 towerC = vec3(-1.22, yGround + 2.35, -0.16);
        vec3 bMin = towerC - vec3(0.45, 2.45, 0.75);
        vec3 bMax = towerC + vec3(1.85, 2.45, 0.85);
        vec3 invD = 1.0 / (rd + vec3(1e-6));
        vec3 t0v = (bMin - ro) * invD;
        vec3 t1v = (bMax - ro) * invD;
        float tNear = max(max(min(t0v.x, t1v.x), min(t0v.y, t1v.y)), min(t0v.z, t1v.z));
        float tFar  = min(min(max(t0v.x, t1v.x), max(t0v.y, t1v.y)), max(t0v.z, t1v.z));
        if (tFar > max(0.0, tNear) && tNear < tScene) {
            float tT = max(0.05, tNear);
            for (int ti = 0; ti < 34; ++ti) {
                if (tT > min(tFar, tScene)) break;
                vec3 tp = ro + rd * tT - towerC;
                // 4 dark structural steel corner columns + horizontal bays + X-bracing
                vec3 colP = vec3(abs(tp.x) - 0.21, tp.y, abs(tp.z) - 0.21);
                float dCols = sdBox3(colP, vec3(0.032, 2.35, 0.032));
                float bayY = mod(tp.y + 0.16, 0.32) - 0.16;
                float dRingX = sdBox3(vec3(tp.x, bayY, abs(tp.z) - 0.21), vec3(0.22, 0.018, 0.018));
                float dRingZ = sdBox3(vec3(abs(tp.x) - 0.21, bayY, tp.z), vec3(0.018, 0.018, 0.22));
                float dDiag = max(abs(abs(tp.x) - 0.21) - 0.024, abs(abs(bayY) - abs(tp.z) * 0.72) - 0.015);
                float dTruss = min(dCols, min(min(dRingX, dRingZ), max(dDiag, abs(tp.y) - 2.32)));
                // Mechazilla Chopsticks Catch Arms + Quick-Disconnect Arm
                vec3 chP = tp - vec3(0.54, 1.35, 0.0);
                float dChop = sdBox3(vec3(chP.x, chP.y, abs(chP.z) - 0.24), vec3(0.52, 0.052, 0.035));
                // Heavy Steel Orbital Launch Mount (OLM) Ring + Tall 20m Pedestal Columns directly beneath Starship!
                vec3 olmP = tp - vec3(1.22, -1.45, 0.16);
                float dOlmRing = max(abs(length(olmP.xz) - 0.40) - 0.09, abs(olmP.y) - 0.12);
                vec3 legP = vec3(abs(olmP.x) - 0.33, olmP.y + 0.48, abs(olmP.z) - 0.33);
                float dOlmLegs = sdBox3(legP, vec3(0.068, 0.50, 0.068));
                float dOlm = min(dOlmRing, dOlmLegs);
                float dAll = min(dTruss, min(dChop, dOlm));
                if (dAll < 0.005) {
                    tScene = tT;
                    bool isOlm = (dOlm <= dTruss && dOlm <= dChop);
                    vec3 tN = normalize(vec3(tp.x, 0.25, tp.z));
                    float lit = max(0.0, dot(tN, sunDir));
                    float specT = pow(max(0.0, dot(tN, normalize(sunDir - rd))), 32.0);
                    // Tightly focused fiery orange Raptor bounce on lower tower & OLM, cool dark gunmetal steel above!
                    float dPlume = length(ro + rd * tT - vec3(0.0, -2.35, 0.0));
                    float plumeBounce = exp(-dPlume * 1.18) * throttle;
                    vec3 baseMetal = isOlm ? vec3(0.065, 0.072, 0.085) : vec3(0.055, 0.064, 0.080);
                    vec3 towerCol = baseMetal * (sunCol * lit * 0.78 + skyZen * 0.42 + skyHor * 0.14)
                                  + vec3(0.55, 0.58, 0.65) * specT * 0.52
                                  + vec3(2.25, 0.96, 0.26) * plumeBounce * 1.25;
                    // Crisp compact red FAA aviation warning beacons on Mechazilla crown corners!
                    float faaBlink = 0.55 + 0.45 * sin(u_time * 4.5);
                    if (tp.y > 2.26 && length(abs(tp.xz) - vec2(0.21)) < 0.045) {
                        towerCol += vec3(3.6, 0.18, 0.10) * faaBlink;
                    }
                    col = mix(col, towerCol, padVis);
                    break;
                }
                tT += max(0.016, dAll * 0.82);
            }
        }
    }

    // 3. True 3D Raymarched Starship + Super Heavy Booster (Bounding-Sphere Accelerated!)
    float shipR = hasBooster ? 2.10 : 1.15;
    float bShip = dot(ro, rd);
    float discShip = bShip * bShip - (dot(ro, ro) - shipR * shipR);
    float tShipHit = 1e9;
    if (discShip > 0.0) {
        float tS0 = max(0.05, -bShip - sqrt(discShip));
        float tS1 = min(tScene, -bShip + sqrt(discShip));
        float t = tS0;
        for (int si = 0; si < 48; ++si) {
            if (t > tS1) break;
            vec3 q = ro + rd * t;
            vec2 res = mapStarship3D(q, hasBooster);
            if (res.x < 0.0022) {
                tShipHit = t;
                tScene = t;
                vec3 N = calcStarshipNormal(q, hasBooster);
                col = shadeStarshipPBR(q, N, -rd, sunDir, sunCol, skyZen, skyHor, res.y, hasBooster, throttle, 0.0, altKm);
                break;
            }
            t += max(0.004, res.x * 0.82);
        }
    }

    // 4. Cryogenic White LOX Venting Plume Trailing off Upper Tank
    if (altKm < 32.0) {
        float tVent = -dot(ro - vec3(0.24, hasBooster ? 0.45 : 0.10, 0.0), rd);
        if (tVent > 0.0 && tVent < tScene) {
            vec3 vp = ro + rd * tVent - vec3(0.25, hasBooster ? 0.45 : 0.10, 0.0);
            if (vp.x > -0.02 && vp.x < 1.1 && abs(vp.z) < 0.25) {
                float driftY = vp.y + vp.x * (0.28 + 0.18 * velKms);
                float rVent = length(vec2(driftY, vp.z)) / (0.04 + vp.x * 0.22);
                float vn = textureLod(u_cloud_tex, vec2(vp.x * 2.2 - u_time * 1.4, driftY * 3.0), 0.4).r;
                float vDens = exp(-rVent * rVent * 2.6) * smoothstep(0.0, 0.08, vp.x) * exp(-vp.x * 2.1) * vn * (1.0 - spaceFac);
                col = mix(col, vec3(0.92, 0.95, 0.99), clamp(vDens * 0.55, 0.0, 0.65));
            }
        }
    }

    // 5. 3D Volumetric Backlit Boca Chica Water-Deluge Steam Billows Rolling Out of OLM Trench (BEFORE Raptor Jet!)
    if (padVis > 0.01 && throttle > 0.02) {
        vec3 stC = vec3(0.0, yGround + 0.45, 0.0);
        float stRad = 4.6;
        vec3 ocSt = ro - stC;
        float bSt = dot(ocSt, rd);
        float discSt = bSt * bSt - (dot(ocSt, ocSt) - stRad * stRad);
        if (discSt > 0.0) {
            float tSt0 = max(0.05, -bSt - sqrt(discSt));
            float tSt1 = min(tShipHit, -bSt + sqrt(discSt));
            if (tSt1 > tSt0) {
                vec3 stAcc = vec3(0.0);
                float stTrans = 1.0;
                float ds = (tSt1 - tSt0) / 10.0;
                float jtr = ignNoise(gl_FragCoord.xy + vec2(17.0, 31.0));
                for (int si = 0; si < 10; ++si) {
                    if (stTrans < 0.08) break;
                    vec3 sp = ro + rd * (tSt0 + (float(si) + jtr) * ds);
                    float hSt = sp.y - yGround;
                    if (hSt < -0.10 || hSt > 1.38) continue;
                    float rH = length(sp.xz);
                    // Smooth Gaussian radial falloff hitting 0 well inside stRad (ZERO visible bounding rim!)
                    float hProf = smoothstep(-0.10, 0.22, hSt) * smoothstep(1.32 - rH * 0.16, 0.18, hSt);
                    float radProf = exp(-rH * rH * 0.22) * smoothstep(4.2, 2.2, rH);
                    float n1 = textureLod(u_cloud_tex, sp.xz * 0.30 - vec2(u_time * 0.14, hSt * 0.25), 0.3).r;
                    float n2 = textureLod(u_cloud_tex, sp.xz * 0.65 + vec2(hSt * 0.3, u_time * 0.18), 0.3).g;
                    float dens = smoothstep(0.32, 0.80, mix(n1, n2, 0.45)) * hProf * radProf * padVis * 1.15;
                    if (dens < 0.01) continue;
                    float engHeat = exp(-rH * 0.82) * exp(-max(0.0, hSt) * 0.90) * throttle;
                    vec3 sunlitSteam = mix(vec3(0.36, 0.38, 0.44), vec3(0.96, 0.88, 0.78), smoothstep(0.0, 0.95, hSt));
                    vec3 fireSteam = vec3(3.10, 1.42, 0.36);
                    vec3 sampleCol = mix(sunlitSteam, fireSteam, clamp(engHeat * 1.75, 0.0, 0.96));
                    float a = 1.0 - exp(-dens * ds * 1.05);
                    stAcc += stTrans * sampleCol * a;
                    stTrans *= (1.0 - a);
                }
                col = col * stTrans + stAcc;
            }
        }
    }

    // 6. Blazing HDR 3D Volumetric 33-Raptor FFSC Methalox Exhaust Plume (6 Mach Diamonds -> Vacuum Jellyfish!)
    if (throttle > 0.02) {
        float yNozzle = hasBooster ? -1.68 : -0.78;
        float plumeLen = mix(3.8, 5.6, plumeExp);
        vec3 pCenter = vec3(0.0, yNozzle - plumeLen * 0.40, 0.0);
        float pRadBound = mix(1.95, 3.1, plumeExp);
        vec3 ocP = ro - pCenter;
        float bP = dot(ocP, rd);
        float discP = bP * bP - (dot(ocP, ocP) - pRadBound * pRadBound);
        if (discP > 0.0) {
            float tP0 = max(0.05, -bP - sqrt(discP));
            float tP1 = min(tShipHit, -bP + sqrt(discP));
            if (tP1 > tP0) {
                vec3 plumeAcc = vec3(0.0);
                float ds = (tP1 - tP0) / 16.0;
                float jtr = ignNoise(gl_FragCoord.xy);
                for (int pi = 0; pi < 16; ++pi) {
                    vec3 qp = ro + rd * (tP0 + (float(pi) + jtr) * ds);
                    if (qp.y < yGround - 0.08) continue;
                    float dy = yNozzle - qp.y;
                    if (dy < -0.04 || dy > plumeLen) continue;
                    float dyPos = max(0.0, dy);
                    float spread = mix(0.25 + 0.14 * dyPos, 0.26 + 0.72 * pow(dyPos, 1.15), plumeExp);
                    float rr = length(qp.xz) / max(0.06, spread);
                    if (rr > 2.0) continue;

                    float core = exp(-rr * rr * mix(3.0, 1.35, plumeExp)) * exp(-dyPos * mix(0.45, 0.36, plumeExp));
                    // 6 incandescent Mach shock diamonds (blazing white-violet cores at sea level, expanding in vacuum!)
                    float machWave = pow(max(0.0, cos(dyPos * 12.6 - u_time * 34.0)), 6.0);
                    float machDiamonds = machWave * (1.0 - plumeExp * 0.88) * exp(-rr * rr * 6.5) * exp(-dyPos * 0.58);
                    float turb = textureLod(u_cloud_tex, vec2(atan(qp.x, qp.z) * 0.6, dyPos * 0.9 - u_time * 4.6), 0.3).r;

                    vec3 coreCol = mix(vec3(3.60, 2.95, 2.05), vec3(0.82, 1.12, 2.15), plumeExp);
                    vec3 edgeCol = mix(vec3(2.65, 0.92, 0.20), vec3(0.82, 0.42, 1.62), plumeExp);
                    vec3 cSample = mix(edgeCol, coreCol, exp(-rr * 1.15)) * core * (0.82 + 0.48 * turb);
                    cSample += vec3(3.80, 3.25, 4.10) * machDiamonds * 2.8;
                    // High-altitude sunlit jellyfish plasma halo
                    float jelly = exp(-rr * rr * 0.55) * exp(-dyPos * 0.35) * smoothstep(0.32, 0.95, plumeExp);
                    cSample += vec3(0.36, 0.82, 1.55) * jelly * 0.56;

                    plumeAcc += cSample * ds * 2.55;
                }
                col += plumeAcc * throttle;
            }
        }
    }

    // 7. Transonic Max-Q Vapor Collar Wrapping 3D Nosecone (8..18 km)
    float maxqMask = smoothstep(5.0, 12.0, altKm) * smoothstep(24.0, 15.0, altKm) * smoothstep(0.25, 0.55, velKms);
    if (maxqMask > 0.01) {
        float tM = max(0.0, -dot(ro - vec3(0.0, 0.65, 0.0), rd));
        vec3 mp = ro + rd * tM - vec3(0.0, 0.65, 0.0);
        float coneD = abs(mp.y + length(mp.xz) * 1.35);
        float vapor = exp(-coneD * 14.0) * smoothstep(1.3, 0.25, length(mp.xz));
        col += vec3(0.85, 0.94, 1.0) * vapor * maxqMask * 0.48;
    }

    return col;
}

// ============================================================================
// MODE 5: 3D NASA JPL HORIZONS SOLAR SYSTEM ORRERY (EARTH -> MARS TRANSIT)
// ============================================================================
vec3 renderSolarTransfer(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float camDist = clamp(u_orbit_zoom * 1.55, 1.8, 6.8);
    float yaw = u_look_offset.x + u_time * 0.045;
    float pitch = clamp(0.68 + u_look_offset.y, 0.14, 1.42);

    vec3 ro = vec3(
        camDist * cos(pitch) * sin(yaw),
        camDist * sin(pitch),
        camDist * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.65 + right * p.x + up * p.y);

    vec3 col = renderStars(rd);

    // Ecliptic plane mapping: JPL (X, Y, Z) AU -> Shader (X, Z, Y) so ecliptic sits in XZ plane
    vec3 ePos = vec3(u_mars_earth_au.x, u_mars_earth_au.z, u_mars_earth_au.y);
    vec3 mPos = vec3(u_mars_mars_au.x, u_mars_mars_au.z, u_mars_mars_au.y);
    vec3 sPos = vec3(u_mars_ship_au.x, u_mars_ship_au.z, u_mars_ship_au.y);
    float tFrac = clamp(u_mars_earth_au.w, 0.0, 1.0);

    // 1. Ecliptic Plane Intersect: Earth Orbit (1.00 AU), Mars Orbit (1.524 AU), Hohmann Ellipse & Grid
    if (abs(rd.y) > 1e-4) {
        float tPl = -ro.y / rd.y;
        if (tPl > 0.0 && tPl < 25.0) {
            vec3 hp = ro + rd * tPl;
            float r = length(hp.xz);
            float ang = atan(hp.z, hp.x);

            // Subtle astronomical heliocentric polar grid (0.5 AU rings + 30 deg radials)
            float gridR = exp(-abs(fract(r * 2.0 + 0.5) - 0.5) * 90.0) * smoothstep(2.4, 0.4, r) * 0.09;
            float gridA = exp(-abs(sin(ang * 6.0)) * 55.0) * smoothstep(2.2, 0.3, r) * 0.05;
            col += vec3(0.14, 0.32, 0.52) * (gridR + gridA);

            // Earth 1.00 AU orbital ring (Cyan)
            float dEarRing = abs(r - 1.000);
            col += vec3(0.20, 0.76, 1.00) * (exp(-dEarRing * 165.0) * 0.85 + exp(-dEarRing * 28.0) * 0.14);

            // Mars 1.524 AU orbital ring (Rust Amber)
            float dMarRing = abs(r - 1.5237);
            col += vec3(0.98, 0.46, 0.24) * (exp(-dMarRing * 155.0) * 0.85 + exp(-dMarRing * 24.0) * 0.14);

            // Hohmann / Transfer Ellipse r(nu) = p_t / (1 + e_t * cos(nu - phi0))
            // Anchor perihelion along departure angle back-calculated from Starship & Earth
            float aT = 1.26184;
            float eT = 0.2075;
            float pT = aT * (1.0 - eT * eT);
            float phiShip = atan(sPos.z, sPos.x);
            float phiDep = phiShip - tFrac * PI;
            float nu = ang - phiDep;
            float rEl = pT / max(0.2, 1.0 + eT * cos(nu));
            float dTrans = abs(r - rEl);
            float dAng = mod(nu + 2.0 * PI, 2.0 * PI);
            float arcMask = smoothstep(0.0, 0.08, dAng) * smoothstep(PI + 0.12, PI - 0.02, dAng);
            float traveled = smoothstep(tFrac * PI + 0.06, tFrac * PI - 0.04, dAng);
            vec3 trCol = mix(vec3(0.22, 0.88, 0.82), vec3(0.98, 0.82, 0.34), traveled);
            col += trCol * (exp(-dTrans * 130.0) * 1.10 + exp(-dTrans * 26.0) * 0.18) * arcMask;
        }
    }

    // 2. Ray-Sphere Intersections for Glowing Sun, 3D Earth, 3D Mars & Pulsing Starship
    float bestT = 1e9;

    // Blazing Sun at origin (visual radius 0.16 AU) + Volumetric Corona Glow
    {
        float bS = dot(ro, rd);
        vec3 closest = ro - rd * max(0.0, -bS);
        float dMin = length(closest);
        float corona = exp(-dMin * 5.2) * 1.45 + exp(-dMin * 16.0) * 3.8;
        col += vec3(1.25, 0.82, 0.36) * corona;
        float discS = bS * bS - (dot(ro, ro) - 0.145 * 0.145);
        if (discS > 0.0) {
            float tS = -bS - sqrt(discS);
            if (tS > 0.0 && tS < bestT) {
                bestT = tS;
                vec3 N = normalize(ro + rd * tS);
                float gran = textureLod(u_cloud_tex, vec2(atan(N.x, N.z) * 0.5 + u_time * 0.03, N.y * 1.4), 0.5).r;
                col = mix(vec3(1.6, 0.72, 0.18), vec3(2.8, 2.2, 1.4), 0.45 + 0.55 * gran);
            }
        }
    }

    // Earth 3D Sphere (visual radius 0.082 AU, textured with CP/M EARTH.CSP)
    {
        vec3 oc = ro - ePos;
        float b = dot(oc, rd);
        float disc = b * b - (dot(oc, oc) - 0.082 * 0.082);
        vec3 clE = ro + rd * max(0.0, -b) - ePos;
        col += vec3(0.20, 0.76, 1.00) * exp(-length(clE) * 18.0) * 0.55;
        if (disc > 0.0) {
            float tE = -b - sqrt(disc);
            if (tE > 0.0 && tE < bestT) {
                bestT = tE;
                vec3 N = normalize(ro + rd * tE - ePos);
                vec3 toSun = normalize(-ePos);
                vec2 euv = vec2(atan(N.x, N.z) / (2.0 * PI) + 0.5 + u_time * 0.05, 0.5 - asin(clamp(N.y, -1.0, 1.0)) / PI);
                vec4 ear = textureLod(u_earth_tex, euv, 1.0);
                vec3 alb = mix(vec3(0.03, 0.18, 0.48), vec3(0.16, 0.42, 0.24), smoothstep(0.48, 0.52, ear.r));
                float ndl = max(dot(N, toSun), 0.08);
                float fres = pow(1.0 - max(dot(N, -rd), 0.0), 2.8);
                col = alb * ndl * 1.85 + vec3(0.24, 0.72, 1.0) * fres * 0.95;
            }
        }
    }

    // Mars 3D Sphere (visual radius 0.072 AU, textured with CP/M MARS.CSP)
    {
        vec3 oc = ro - mPos;
        float b = dot(oc, rd);
        float disc = b * b - (dot(oc, oc) - 0.072 * 0.072);
        vec3 clM = ro + rd * max(0.0, -b) - mPos;
        col += vec3(0.98, 0.48, 0.24) * exp(-length(clM) * 18.0) * 0.55;
        if (disc > 0.0) {
            float tM = -b - sqrt(disc);
            if (tM > 0.0 && tM < bestT) {
                bestT = tM;
                vec3 N = normalize(ro + rd * tM - mPos);
                vec3 toSun = normalize(-mPos);
                vec2 muv = vec2(atan(N.x, N.z) / (2.0 * PI) + 0.5 + u_time * 0.04, 0.5 - asin(clamp(N.y, -1.0, 1.0)) / PI);
                vec4 mar = textureLod(u_mars_tex, muv, 1.0);
                vec3 alb = mix(vec3(0.32, 0.14, 0.09), vec3(0.86, 0.44, 0.24), mar.b);
                alb = mix(alb, vec3(0.95, 0.96, 0.98), mar.a);
                float ndl = max(dot(N, toSun), 0.10);
                float fres = pow(1.0 - max(dot(N, -rd), 0.0), 3.0);
                col = alb * ndl * 1.9 + vec3(0.98, 0.56, 0.32) * fres * 0.85;
            }
        }
    }

    // Pulsing Starship Interplanetary Beacon
    {
        vec3 oc = ro - sPos;
        float tS = max(0.0, -dot(oc, rd));
        float dShip = length(ro + rd * tS - sPos);
        float pulse = 0.78 + 0.22 * sin(u_time * 5.0);
        col += vec3(0.24, 0.98, 0.86) * (exp(-dShip * 58.0) * 3.4 + exp(-dShip * 18.0) * 0.65) * pulse;
        col += vec3(1.0, 1.0, 1.0) * exp(-dShip * 110.0) * 2.5;
    }

    return col;
}

// ============================================================================
// MODE 6: 60 FPS CP/M-COMPRESSED NASA MOLA 3D ORBITAL MARS + PHOBOS & DEIMOS
// ============================================================================
vec3 renderOrbitalMars(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float orbitR = clamp(u_orbit_zoom, 1.42, 4.6);
    float yaw = u_cam_angles.z + u_look_offset.x + u_time * 0.028;
    float pitch = clamp(u_cam_angles.x + u_look_offset.y, -1.25, 1.25);

    vec3 ro = vec3(
        orbitR * cos(pitch) * sin(yaw),
        orbitR * sin(pitch),
        orbitR * cos(pitch) * cos(yaw)
    );
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.75 + right * p.x + up * p.y);

    vec3 sunDir = normalize(vec3(0.92, 0.18, -0.34));
    if (u_time_mode == 1) sunDir = normalize(vec3(0.95, 0.08, -0.30));
    else if (u_time_mode == 2) sunDir = normalize(vec3(0.55, 0.35, 0.75));
    else if (u_time_mode == 3) sunDir = normalize(vec3(-0.88, 0.14, -0.45));

    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.96, 0.82) * pow(sunDot, 220.0) * 1.8;

    float R_mars = 1.0;
    float R_atmo = 1.055;
    float bAtmo = dot(ro, rd);
    float discAtmo = bAtmo * bAtmo - (dot(ro, ro) - R_atmo * R_atmo);
    float discMar = bAtmo * bAtmo - (dot(ro, ro) - R_mars * R_mars);

    float tHitMin = 1e9;
    bool hitMars = false;

    if (discMar > 0.0) {
        float tHit = -bAtmo - sqrt(discMar);
        if (tHit > 0.0) {
            tHitMin = tHit;
            hitMars = true;
            vec3 pos = ro + rd * tHit;
            vec3 N = normalize(pos);
            vec3 sp = N;
            sp.xz = rot2(u_time * 0.014) * sp.xz;

            vec2 muv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);
            vec2 dx = dFdx(muv);
            vec2 dy = dFdy(muv);
            if (abs(dx.x) > 0.5) dx.x -= sign(dx.x);
            if (abs(dy.x) > 0.5) dy.x -= sign(dy.x);

            vec4 mars = textureGrad(u_mars_tex, muv, dx, dy);
            float elev = mars.r;
            float scarp = mars.g;
            float dust = mars.b;
            float ice = mars.a;

            // 2-tap MOLA topographic relief normal (Olympus Mons caldera, Valles Marineris scarps, craters!)
            vec2 stepUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
            vec4 mR = textureGrad(u_mars_tex, muv + vec2(stepUv.x, 0.0), dx, dy);
            vec4 mD = textureGrad(u_mars_tex, muv + vec2(0.0, stepUv.y), dx, dy);
            float hC = elev + scarp * 0.55;
            float dU = (mR.r + mR.g * 0.55) - hC;
            float dV = (mD.r + mD.g * 0.55) - hC;
            vec3 T = normalize(cross(vec3(0.0, 1.0, 0.0), N) + vec3(1e-5, 0.0, 0.0));
            vec3 B = cross(N, T);
            vec3 bump = normalize(N - (T * dU - B * dV) * 18.0);

            float ndl = dot(bump, sunDir);
            float ndlSmooth = dot(N, sunDir);

            // Physically inspired Mars surface mineralogy: dark basaltic maria -> rusty ferric oxide -> ochre highlands -> CO2/H2O polar ice
            vec3 basalt = vec3(0.18, 0.09, 0.065);
            vec3 rustMid = vec3(0.62, 0.27, 0.14);
            vec3 ochreDust = vec3(0.88, 0.52, 0.29);
            vec3 canyonRock = vec3(0.38, 0.16, 0.09);
            vec3 polarIce = vec3(0.95, 0.96, 0.99);

            vec3 albedo = mix(basalt, rustMid, smoothstep(0.18, 0.62, dust));
            albedo = mix(albedo, ochreDust, smoothstep(0.55, 0.92, dust) * (0.5 + 0.5 * elev));
            albedo = mix(albedo, canyonRock, smoothstep(0.58, 0.88, scarp) * 0.65);
            albedo = mix(albedo, polarIce, smoothstep(0.12, 0.68, ice));

            // Thin Martian CO2 dust veils & high-altitude water-ice clouds over Tharsis
            vec2 cUv = muv * vec2(2.4, 1.5) + vec2(u_time * 0.0025, 0.0);
            float dustVeil = smoothstep(0.64, 0.88, textureGrad(u_cloud_tex, cUv, dx * 2.4, dy * 1.5).g);
            vec3 sunLight = vec3(1.52, 1.38, 1.24) * max(ndl, 0.0);
            vec3 surf = albedo * (sunLight + vec3(0.025, 0.014, 0.012));
            surf = mix(surf, vec3(0.84, 0.58, 0.40) * (max(ndlSmooth, 0.0) * 1.1 + 0.05), dustVeil * 0.26);

            // 9 NASA MOLA Martian Landing & Science Sister Beacons + Radar Ripples
            for (int bi = 0; bi < 9; ++bi) {
                vec4 bVec = u_vtg_beacons[bi];
                float bW = abs(bVec.w);
                if (bW < 0.01) continue;
                float bd = length(sp - bVec.xyz);
                if (bd < 0.24) {
                    bool isFoc = (u_vtg_focus_idx == bi);
                    float core = exp(-bd * (isFoc ? 46.0 : 72.0));
                    float pulsePhase = fract(u_time * (isFoc ? 0.65 : 0.38) + float(bi) * 0.13);
                    float rippleR = 0.015 + pulsePhase * (isFoc ? 0.15 : 0.095);
                    float ripple = exp(-abs(bd - rippleR) * 115.0) * (1.0 - pulsePhase);
                    vec3 bCol = isFoc ? vec3(0.99, 0.82, 0.24) : vec3(0.20, 0.88, 0.96);
                    surf += bCol * (core * (isFoc ? 3.2 : 1.9) + ripple * (isFoc ? 2.2 : 1.2));
                }
            }

            // Martian Atmospheric Rim: Butterscotch Mie Dust + Blue-Tinted Forward-Scattered Twilight!
            float fres = pow(1.0 - max(dot(N, -rd), 0.0), 3.4);
            float blueTw = exp(-pow((ndlSmooth - 0.02) * 8.0, 2.0));
            vec3 marsRim = mix(vec3(0.86, 0.48, 0.26), vec3(0.36, 0.64, 0.98), blueTw * 0.72);
            surf += marsRim * fres * (0.24 + 1.05 * max(ndlSmooth + 0.22, 0.0));
            col = surf;
        }
    }

    // Outer Thin Martian Mie Dust Halo
    if (discAtmo > 0.0) {
        float tA0 = max(0.0, -bAtmo - sqrt(discAtmo));
        float tA1 = min(tHitMin, -bAtmo + sqrt(discAtmo));
        if (tA1 > tA0) {
            vec3 scatter = vec3(0.0);
            float ds = (tA1 - tA0) / 6.0;
            for (int i = 0; i < 6; ++i) {
                vec3 ap = ro + rd * (tA0 + (float(i) + 0.5) * ds);
                float h = (length(ap) - R_mars) / (R_atmo - R_mars);
                float dens = exp(-clamp(h, 0.0, 1.0) * 6.2);
                float dSun = dot(normalize(ap), sunDir);
                float sunLit = smoothstep(-0.20, 0.35, dSun);
                vec3 haloCol = mix(vec3(0.88, 0.46, 0.24), vec3(0.34, 0.62, 0.96), exp(-pow(dSun * 4.5, 2.0)) * 0.68);
                scatter += haloCol * dens * (0.12 + 0.92 * sunLit) * ds;
            }
            col += scatter * (hitMars ? 0.95 : 1.95);
        }
    }

    // Real NASA JPL Horizons Phobos & Deimos Moons (cratered irregular dark moons)
    for (int mi = 0; mi < 2; ++mi) {
        float mRadOrb = (mi == 0) ? 1.38 : 1.72;
        float mSize = (mi == 0) ? 0.046 : 0.030;
        vec3 mCenter = normalize(u_mars_moons[mi].xyz) * mRadOrb;
        vec3 oc = ro - mCenter;
        float bM = dot(oc, rd);
        float discM = bM * bM - (dot(oc, oc) - mSize * mSize);
        if (discM > 0.0) {
            float tM = -bM - sqrt(discM);
            if (tM > 0.0 && tM < tHitMin) {
                tHitMin = tM;
                vec3 mN = normalize(ro + rd * tM - mCenter);
                float crater = textureLod(u_terrain_tex, mN.xy * 1.6 + vec2(float(mi) * 0.3), 1.0).r;
                float ndl = max(dot(mN, sunDir), 0.06);
                col = mix(vec3(0.24, 0.21, 0.19), vec3(0.46, 0.40, 0.36), crater) * ndl * 1.6;
            }
        }
    }

    // 250 km Starship Mars Capture Orbit Ring
    vec3 ringN = normalize(vec3(0.22, 0.92, -0.30));
    float denom = dot(rd, ringN);
    if (abs(denom) > 1e-4) {
        float tRing = -dot(ro, ringN) / denom;
        if (tRing > 0.0 && tRing < tHitMin) {
            vec3 rp = ro + rd * tRing;
            float dRing = abs(length(rp) - 1.15);
            float line = exp(-dRing * 210.0) * 0.72 + exp(-dRing * 45.0) * 0.14;
            float ang = atan(rp.z, rp.x);
            float ship = exp(-pow(sin((ang - u_time * 0.70) * 0.5), 2.0) * 260.0);
            col += vec3(0.24, 0.92, 0.88) * (line * 0.72 + ship * exp(-dRing * 55.0) * 2.8);
        }
    }
    return col;
}

// ============================================================================
// MODE 7: 3D BELLY-FLOP MARS EDL (1,926 K PLASMA SHEATH -> 3-RAPTOR FLIP & BURN)
// ============================================================================
vec3 renderMarsEdl(vec2 uv) {
    vec2 p = uv * 2.0 - 1.0;
    p.x *= u_res.x / max(1.0, u_res.y);

    float altKm = max(0.002, u_mars_phys.x);
    float velKms = max(0.0, u_mars_phys.y);
    float flipFlag = floor(u_mars_phys.z * 0.5);
    float throttle = clamp(u_mars_phys.z - flipFlag * 2.0, 0.0, 1.0);
    float plasma = clamp(u_mars_phys.w, 0.0, 1.0);

    // Subtle aerodynamic buffeting during peak Sutton-Graves plasma & supersonic retropropulsion
    float buffet = (plasma * 0.0055 + throttle * 0.0042);
    p += vec2(sin(u_time * 47.0), cos(u_time * 59.0)) * buffet;

    // Dramatic 3D Chase Camera framing the belly-flopping Starship over Martian canyons & Arcadia Planitia
    float pitch = mix(-0.30, -0.44, smoothstep(18.0, 0.6, altKm)) + u_look_offset.y * 0.65;
    float roll = u_cam_angles.y * 0.35;
    float yaw = u_cam_angles.z + u_look_offset.x;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right0 = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up0 = cross(fwd, right0);
    float cr = cos(roll), sr = sin(roll);
    vec3 right = right0 * cr + up0 * sr;
    vec3 up = -right0 * sr + up0 * cr;
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Visual altitude above Martian terrain scaled cleanly from 45 km down to touchdown (always clears ridges!)
    float visAlt = clamp(1.45 + altKm * 0.26, 1.45, 12.0);
    vec3 ro = vec3(u_cam_pos.x * 0.18, visAlt, u_cam_pos.z * 0.48);

    // Martian Mie Butterscotch-Salmon Horizon -> Deep Cobalt-Indigo Thin Upper Atmosphere Sky
    vec3 sunDir = normalize(vec3(0.66, 0.26, 0.70));
    vec3 sunCol = vec3(1.68, 1.38, 1.10);
    float spaceMix = smoothstep(8.0, 38.0, altKm);
    vec3 marsHoriz = mix(vec3(0.74, 0.38, 0.20), vec3(0.36, 0.18, 0.13), spaceMix * 0.62);
    vec3 marsZen = mix(vec3(0.14, 0.09, 0.16), vec3(0.005, 0.010, 0.032), spaceMix);
    vec3 col = mix(marsHoriz, marsZen, pow(clamp(rd.y + 0.14, 0.0, 1.0), 0.42));
    float sDot = max(dot(rd, sunDir), 0.0);
    // Authentic Mars Pathfinder / Curiosity blue forward-scattered solar halo!
    col += mix(vec3(0.95, 0.65, 0.45), vec3(0.36, 0.70, 1.12), 0.68) * phaseSchlick(sDot, 0.74) * 1.28;
    col += vec3(1.60, 1.44, 1.30) * smoothstep(0.9982, 0.9995, sDot) * 4.2;
    col += renderStars(rd) * smoothstep(-0.04, 0.30, rd.y) * (0.35 + 0.75 * spaceMix);

    // 1. Raymarch Stratified Shadowed Martian Canyons & Arcadia Planitia Landing Zone
    float maxDist = 96.0;
    float t = 0.08;
    float prevT = t;
    bool hitGround = false;
    int maxSteps = min(u_terrain_steps, 68);
    vec2 padCenter = vec2(0.0, ro.z + 10.5);

    for (int i = 0; i < 68; ++i) {
        if (i >= maxSteps || t > maxDist) break;
        vec3 pos = ro + rd * t;
        if (pos.y > 4.4 && rd.y > 0.0) break;
        float lod = clamp(log2(1.0 + t * 0.075), 0.0, 3.5);
        float rawH = textureLod(u_terrain_tex, pos.xz * INV_TILE, lod).r;
        float flatPad = smoothstep(2.6, 13.0, length(pos.xz - padCenter));
        // Stratified terraced Martian mesa ledges (O'Reilly Canyon Stratification synthesis)
        float baseH = flatPad * (rawH * 2.85);
        float h = baseH + flatPad * 0.065 * sin(baseH * 14.0);
        float diff = pos.y - h;
        if (diff < 0.0045 * t) {
            t = 0.5 * (prevT + t);
            hitGround = true;
            break;
        }
        prevT = t;
        t += max(0.05, diff * 0.46 + t * 0.011);
    }

    float tScene = maxDist;
    if (hitGround) {
        tScene = t;
        vec3 pos = ro + rd * t;
        float lodH = clamp(log2(1.0 + t * 0.05), 0.0, 2.5);
        vec4 td = textureLod(u_terrain_tex, pos.xz * INV_TILE, lodH);
        float eps = max(0.035, t * 0.0038);
        float hL = textureLod(u_terrain_tex, (pos.xz - vec2(eps, 0.0)) * INV_TILE, 0.8).r * 2.85;
        float hR = textureLod(u_terrain_tex, (pos.xz + vec2(eps, 0.0)) * INV_TILE, 0.8).r * 2.85;
        float hD = textureLod(u_terrain_tex, (pos.xz - vec2(0.0, eps)) * INV_TILE, 0.8).r * 2.85;
        float hU = textureLod(u_terrain_tex, (pos.xz + vec2(0.0, eps)) * INV_TILE, 0.8).r * 2.85;
        vec3 N = normalize(vec3(hL - hR, 2.0 * eps, hD - hU));

        // 2-tap sun-direction canyon self-shadowing (gives dramatic Valles Marineris cliff contrast!)
        vec3 shP1 = pos + sunDir * 1.45;
        vec3 shP2 = pos + sunDir * 3.80;
        float shH1 = smoothstep(2.6, 13.0, length(shP1.xz - padCenter)) * textureLod(u_terrain_tex, shP1.xz * INV_TILE, 1.2).r * 2.85;
        float shH2 = smoothstep(2.6, 13.0, length(shP2.xz - padCenter)) * textureLod(u_terrain_tex, shP2.xz * INV_TILE, 1.8).r * 2.85;
        float canyonSh = clamp(1.0 - max(smoothstep(0.0, 0.45, shH1 - shP1.y), smoothstep(0.0, 0.75, shH2 - shP2.y) * 0.75), 0.22, 1.0);

        // Nyquist-clamped domain-warped sedimentary canyon rock strata
        float nyqFade = clamp(1.0 - smoothstep(14.0, 52.0, t), 0.0, 1.0);
        float yWarp = pos.y + 0.32 * td.a;
        float strata = 0.5 + 0.5 * sin(yWarp * 19.0 + 0.65 * sin(yWarp * 7.2));
        vec3 basaltDark = vec3(0.24, 0.10, 0.06);
        vec3 ferricRock = vec3(0.68, 0.30, 0.15);
        vec3 ochreStrata = vec3(0.84, 0.48, 0.26);
        vec3 cliffCol = mix(basaltDark, ferricRock, 0.35 + 0.65 * td.b);
        cliffCol = mix(cliffCol, ochreStrata, strata * nyqFade * 0.58);
        vec3 dustPlains = mix(vec3(0.62, 0.32, 0.17), vec3(0.76, 0.42, 0.23), td.r);
        vec3 albedo = mix(dustPlains, cliffCol, smoothstep(0.08, 0.52, pos.y));

        float ndl = max(dot(N, sunDir), 0.0);
        col = albedo * (sunCol * ndl * canyonSh * mix(0.62, 1.0, td.g) + vec3(0.22, 0.11, 0.07) * td.b);

        // Glowing Arcadia Planitia Starship Landing Pad Target Reticle
        vec2 padD = pos.xz - padCenter;
        float pr = length(padD);
        float padRing = exp(-abs(pr - 1.55) * 16.0) + exp(-abs(pr - 0.58) * 24.0) * 0.75;
        float padCross = (exp(-abs(padD.x) * 28.0) + exp(-abs(padD.y) * 28.0)) * smoothstep(1.7, 0.2, pr) * 0.45;
        float padVis = smoothstep(32.0, 2.0, altKm);
        col += vec3(0.22, 0.96, 0.86) * (padRing + padCross) * (0.42 + 0.85 * padVis);

        // Expanding 3D Annular Martian Regolith Dust Ring kicked up by 3-Raptor Flip-and-Burn!
        if (throttle > 0.05) {
            float nearGnd = smoothstep(7.0, 0.05, altKm);
            float dustR = 0.65 + fract(u_time * 0.45) * 2.6;
            float ringW = exp(-abs(pr - dustR) * 2.8) * (1.0 - fract(u_time * 0.45));
            float dustTex = textureLod(u_cloud_tex, padD * 0.45 - vec2(u_time * 0.25), 0.4).r;
            vec3 dustCol = vec3(0.92, 0.56, 0.34) * (0.65 + 0.55 * dustTex);
            col = mix(col, dustCol, clamp(ringW * dustTex * throttle * nearGnd * 1.15, 0.0, 0.82));
            col += vec3(0.42, 0.78, 1.38) * exp(-pr * 0.55) * throttle * nearGnd * 1.45;
        }

        // Martian ferric dust atmospheric perspective haze
        float fog = 1.0 - exp(-t * 0.017);
        col = mix(col, mix(marsHoriz, marsZen, 0.24), clamp(fog, 0.0, 0.92));
    }

    // 2. True 3D Belly-Flopping Starship in Heroic 3/4 Over-the-Shoulder Chase Cam (70 deg AoA -> 0 deg Vertical Flip!)
    vec3 shipWorld = ro + fwd * 2.95 + up * 0.12 - right * 0.16;
    // Transform ray into ship-local frame with heroic 3/4 yaw & subtle bank so BOTH brushed steel dorsal hull
    // AND glowing 1,926 K hexagonal black ceramic TPS belly + articulated flaps shine dramatically!
    float aoa = (flipFlag > 0.5) ? 0.04 : 1.16;
    float cA = cos(aoa), sA = sin(aoa);
    float heroYaw = (flipFlag > 0.5) ? 0.25 : 0.54;
    float heroBank = (flipFlag > 0.5) ? 0.04 : -0.34;
    vec3 sFwd0 = normalize(vec3(fwd.x, 0.0, fwd.z) + vec3(1e-5, 0.0, 0.0));
    vec3 sRight0 = normalize(cross(vec3(0.0, 1.0, 0.0), sFwd0));
    vec3 sFwd = normalize(sFwd0 * cos(heroYaw) + sRight0 * sin(heroYaw));
    vec3 sRight = normalize(cross(vec3(0.0, 1.0, 0.0), sFwd));
    vec3 sUp = vec3(0.0, 1.0, 0.0);
    // Rotate ship +y (nose) forward by aoa so -z TPS belly slams into Martian air; apply subtle roll bank
    vec3 shipY = normalize(sUp * cA + sFwd * sA);
    vec3 shipZ0 = normalize(-sUp * sA + sFwd * cA);
    vec3 shipX0 = normalize(cross(shipY, shipZ0));
    vec3 shipX = normalize(shipX0 * cos(heroBank) + shipZ0 * sin(heroBank));
    vec3 shipZ = normalize(-shipX0 * sin(heroBank) + shipZ0 * cos(heroBank));

    vec3 relRo = ro - shipWorld;
    vec3 qRo = vec3(dot(relRo, shipX), dot(relRo, shipY), dot(relRo, shipZ));
    vec3 qRd = vec3(dot(rd, shipX), dot(rd, shipY), dot(rd, shipZ));
    vec3 qSun = vec3(dot(sunDir, shipX), dot(sunDir, shipY), dot(sunDir, shipZ));

    float shipBound = 1.25;
    float bSh = dot(qRo, qRd);
    float discSh = bSh * bSh - (dot(qRo, qRo) - shipBound * shipBound);
    float tShip = 1e9;

    if (discSh > 0.0) {
        float t0 = max(0.05, -bSh - sqrt(discSh));
        float t1 = min(tScene, -bSh + sqrt(discSh));
        float ts = t0;
        for (int si = 0; si < 44; ++si) {
            if (ts > t1) break;
            vec3 q = qRo + qRd * ts;
            vec2 res = mapStarship3D(q, false);
            if (res.x < 0.0022) {
                tShip = ts;
                tScene = ts;
                vec3 qN = calcStarshipNormal(q, false);
                col = shadeStarshipPBR(q, qN, -qRd, qSun, sunCol, marsZen, marsHoriz, res.y, false, throttle, plasma, altKm);
                break;
            }
            ts += max(0.004, res.x * 0.82);
        }
    }

    // 3. Wrapping 3D Volumetric Martian CO2+CN Bow-Shock Plasma Sheath + Trailing Ionized Wake!
    if (plasma > 0.02) {
        float pRad = 1.85;
        float bPl = dot(qRo, qRd);
        float discPl = bPl * bPl - (dot(qRo, qRo) - pRad * pRad);
        if (discPl > 0.0) {
            float tP0 = max(0.05, -bPl - sqrt(discPl));
            float tP1 = min(tScene, -bPl + sqrt(discPl));
            if (tP1 > tP0) {
                vec3 pAcc = vec3(0.0);
                float ds = (tP1 - tP0) / 14.0;
                float jtr = ignNoise(gl_FragCoord.xy);
                for (int pi = 0; pi < 14; ++pi) {
                    vec3 qp = qRo + qRd * (tP0 + (float(pi) + jtr) * ds);
                    // Detached bow shock shell hugging windward belly (-z) and sweeping back (+z) as ionized wake
                    float along = clamp((qp.y + 0.85) / 1.75, 0.0, 1.0);
                    float hullR = 0.25 + 0.22 * smoothstep(0.0, 0.5, sin(along * PI));
                    float bowZ = -0.26 - 0.14 * smoothstep(0.0, 1.0, abs(qp.x) / max(0.15, hullR));
                    float dBow = abs(qp.z - (bowZ + qp.x * qp.x * 0.65));
                    float bowShell = exp(-dBow * 11.5) * exp(-abs(qp.x) * 2.1) * smoothstep(-1.05, -0.65, qp.y) * smoothstep(1.02, 0.55, qp.y);
                    // Trailing dorsal plasma wake streaming past flanks & flaps (+z direction)
                    float wakeEnv = smoothstep(-0.22, 0.15, qp.z) * exp(-max(0.0, qp.z) * 1.45)
                                  * exp(-pow((abs(qp.x) - (0.34 + max(0.0, qp.z) * 0.28)) * 5.5, 2.0))
                                  * smoothstep(-0.95, -0.45, qp.y) * smoothstep(0.95, 0.35, qp.y);
                    float dens = bowShell * 1.25 + wakeEnv * 0.82;
                    if (dens < 0.01) continue;

                    float flow = textureLod(u_cloud_tex, vec2(qp.y * 1.6, qp.z * 1.8 - u_time * (2.6 + velKms * 0.35)), 0.3).r;
                    float wisp = textureLod(u_cloud_tex, vec2(qp.x * 2.4 + u_time * 0.4, qp.z * 2.2 - u_time * 3.8), 0.3).g;
                    // Authentic Martian CO2+CN violet-magenta ionized shock + incandescent orange-gold stagnation layer
                    vec3 cIon = vec3(0.96, 0.20, 0.84);
                    vec3 cHot = vec3(1.55, 0.56, 0.14);
                    vec3 cCore = vec3(2.15, 1.48, 0.78);
                    vec3 sCol = mix(cIon, cHot, clamp(bowShell * 1.25 + flow * 0.45, 0.0, 1.0));
                    sCol = mix(sCol, cCore, smoothstep(0.55, 1.10, bowShell * (0.6 + 0.6 * wisp)));
                    pAcc += sCol * dens * (0.45 + 0.75 * flow) * ds * 1.55;
                }
                col += pAcc * plasma;
            }
        }
    }

    // 4. 3D Volumetric 3-Raptor Flip-and-Burn Methalox Retro-Plume Anchored to Aft Engine Skirt
    if (throttle > 0.05) {
        vec3 pCent = vec3(0.0, -1.65, 0.0);
        float bRet = dot(qRo - pCent, qRd);
        float dRet = bRet * bRet - (dot(qRo - pCent, qRo - pCent) - 1.35 * 1.35);
        if (dRet > 0.0) {
            float tR0 = max(0.05, -bRet - sqrt(dRet));
            float tR1 = min(tScene, -bRet + sqrt(dRet));
            if (tR1 > tR0) {
                vec3 rAcc = vec3(0.0);
                float ds = (tR1 - tR0) / 10.0;
                for (int ri = 0; ri < 10; ++ri) {
                    vec3 qr = qRo + qRd * (tR0 + (float(ri) + 0.5) * ds);
                    float dy = -0.78 - qr.y;
                    if (dy < 0.0 || dy > 2.2) continue;
                    float spr = 0.16 + dy * 0.24;
                    float rr = length(qr.xz) / spr;
                    float core = exp(-rr * rr * 3.8) * exp(-dy * 1.05);
                    float diam = pow(max(0.0, cos(dy * 16.0 - u_time * 36.0)), 6.0) * exp(-rr * rr * 9.0);
                    rAcc += (mix(vec3(0.42, 0.76, 1.48), vec3(1.65, 1.35, 1.05), exp(-rr * 1.5)) * core + vec3(1.7, 1.6, 2.2) * diam) * ds * 1.75;
                }
                col += rAcc * throttle;
            }
        }
    }

    return col;
}

// ============================================================================
// MODE 8: REAL FULL SOLAR SYSTEM 64-BIT FLOATING-ORIGIN SPACE TRAVEL + CERN
// ============================================================================

// Build orthonormal planetary basis (uEq, pole, vEq) from real IAU J2000 unit spin pole
void buildPoleBasis(vec3 pole, out vec3 uEq, out vec3 vEq) {
    vec3 ref = (abs(pole.y) < 0.96) ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
    uEq = normalize(cross(ref, pole));
    vEq = cross(pole, uEq);
}

// Stretch vector along spin pole by s = 1 / (1 - f) for exact oblate spheroid ray-ellipsoid intersection
vec3 stretchPole(vec3 v, vec3 pole, float invOneMinusF) {
    return v + pole * (dot(v, pole) * (invOneMinusF - 1.0));
}

// Saturn/Uranus procedural Cassini radial optical depth & icy crystal albedo (rNorm in [rIn, rOut])
// Returns vec4(albedo_rgb, optical_alpha) with authentic Cassini, Encke, Keeler & Maxwell gaps!
vec4 evalPlanetaryRingProfile(float rNorm, float rIn, float rOut, int bodyKind) {
    if (rNorm < rIn || rNorm > rOut) return vec4(0.0);
    if (bodyKind == 14) {
        // Uranus delicate dark-ice narrow rings (6/5/4/alpha/beta/eta/gamma/delta/epsilon)
        float eps = exp(-pow((rNorm - 1.98) * 58.0, 2.0)) * 0.55;
        float mid = exp(-pow((rNorm - 1.72) * 35.0, 2.0)) * 0.28 + exp(-pow((rNorm - 1.85) * 45.0, 2.0)) * 0.32;
        float a = clamp(eps + mid, 0.0, 0.65);
        return vec4(vec3(0.56, 0.72, 0.78), a);
    }
    // Authentic Saturn Cassini radial structure (in units of R_saturn = 60,268 km):
    // C Ring: 1.236..1.526 (Maxwell Gap 1.452), B Ring: 1.526..1.949,
    // Cassini Division: 1.949..2.027 (Huygens Ringlet), A Ring: 2.027..2.269 (Encke 2.214, Keeler 2.263)
    float maxwell = 1.0 - 0.85 * exp(-pow((rNorm - 1.452) * 180.0, 2.0));
    float cRing = smoothstep(1.235, 1.258, rNorm) * smoothstep(1.532, 1.516, rNorm) * 0.36 * maxwell;
    float bRing = smoothstep(1.521, 1.542, rNorm) * smoothstep(1.954, 1.942, rNorm) * 0.96;
    float aRing = smoothstep(2.022, 2.035, rNorm) * smoothstep(2.271, 2.258, rNorm) * 0.78;

    // Fine multi-frequency resonant water-ice density ringlets + Encke & Keeler gaps + Huygens ringlet
    float ringlets = 0.78 + 0.14 * sin(rNorm * 148.0) + 0.07 * cos(rNorm * 355.0) + 0.05 * sin(rNorm * 640.0);
    float bGrad = 0.82 + 0.18 * smoothstep(1.54, 1.88, rNorm);
    float encke = 1.0 - 0.94 * exp(-pow((rNorm - 2.214) * 165.0, 2.0));
    float keeler = 1.0 - 0.78 * exp(-pow((rNorm - 2.263) * 260.0, 2.0));
    float huygens = exp(-pow((rNorm - 1.957) * 220.0, 2.0)) * 0.22;
    float cassiniDust = smoothstep(1.948, 1.964, rNorm) * smoothstep(2.025, 2.012, rNorm) * 0.04;

    float alpha = clamp((cRing + bRing * bGrad + aRing * encke * keeler) * ringlets + huygens + cassiniDust, 0.0, 0.97);
    vec3 colC = vec3(0.49, 0.45, 0.40);
    vec3 colB = mix(vec3(0.86, 0.77, 0.59), vec3(0.98, 0.92, 0.79), clamp(ringlets, 0.0, 1.0));
    vec3 colA = mix(vec3(0.82, 0.76, 0.65), vec3(0.93, 0.87, 0.76), 0.5 + 0.5 * sin(rNorm * 220.0));
    vec3 rgb = (colC * cRing + colB * bRing + colA * aRing + vec3(0.74, 0.69, 0.60) * (huygens + cassiniDust))
             / max(0.01, cRing + bRing + aRing + huygens + cassiniDust);
    return vec4(rgb, alpha);
}

// Evaluate real IAU-pole ring shadow transmittance cast ONTO Saturn/Uranus cloud tops along sunDir
float evalRingShadowOnPlanet(vec3 hitRelNorm, vec3 sunDir, vec3 pole, float rIn, float rOut, int bodyKind) {
    if (rOut <= rIn) return 1.0;
    float sDotP = dot(sunDir, pole);
    if (abs(sDotP) < 1e-4) return 1.0;
    float tPl = -dot(hitRelNorm, pole) / sDotP;
    if (tPl <= 0.0) return 1.0;
    vec3 rp = hitRelNorm + sunDir * tPl;
    float rNorm = length(rp);
    vec4 rg = evalPlanetaryRingProfile(rNorm, rIn, rOut, bodyKind);
    return 1.0 - rg.a * 0.90;
}

// Real Astronomical Moon/Planet Eclipse Shadow (Io/Europa/Ganymede on Jupiter, Moon on Earth, Titan on Saturn!)
float evalMoonEclipseShadow(int hitIdx, vec3 hitPos, vec3 sunDir) {
    float vis = 1.0;
    for (int m = 0; m < 12; ++m) {
        if (m >= u_sol_count || m == hitIdx) continue;
        int mk = int(u_sol_meta[m].x + 0.5);
        if (mk == 0) continue; // skip the Sun itself
        vec3 mc = u_sol_pos_r[m].xyz;
        float mr = u_sol_pos_r[m].w;
        if (mr <= 0.0) continue;
        vec3 toM = mc - hitPos;
        float proj = dot(toM, sunDir);
        if (proj <= 0.0) continue; // moon is behind planet relative to Sun
        float dPerp = length(toM - sunDir * proj);
        // Solar angular penumbra (~0.00465 rad at 1 AU, sharper in outer solar system)
        float penumbra = max(mr * 0.14, proj * 0.0022);
        float sh = smoothstep(max(0.0, mr - penumbra), mr + penumbra, dPerp);
        vis = min(vis, mix(0.08, 1.0, sh));
    }
    return vis;
}

// Photorealistic Planet / Moon / Star Surface & Atmospheric Shading (all 16 real NASA body classes!)
vec3 shadeSolarBody(
    int hitIdx,
    int kind,
    vec3 pos,
    vec3 center,
    float radius,
    vec3 rd,
    vec3 sunDir,
    vec3 pole,
    float flatF,
    float rIn,
    float rOut
) {
    vec3 qRel = pos - center;
    float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
    // Exact outward geometric normal of oblate ellipsoid
    vec3 N = normalize(qRel + pole * (dot(qRel, pole) * (invOneMinusF * invOneMinusF - 1.0)));

    // Real IAU J2000 planetary latitude/longitude frame
    vec3 uEq, vEq;
    buildPoleBasis(pole, uEq, vEq);
    vec3 qUnit = normalize(stretchPole(qRel, pole, invOneMinusF));
    vec3 localN = vec3(dot(qUnit, uEq), dot(qUnit, pole), dot(qUnit, vEq));

    float spinRate = (kind == 7 || kind == 11) ? 0.052 : ((kind == 3 || kind == 5) ? 0.020 : 0.009);
    vec3 sp = localN;
    sp.xz = rot2(u_time * spinRate) * sp.xz;
    vec2 uv = vec2(atan(sp.x, sp.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(sp.y, -1.0, 1.0)) / PI);

    // 0: THE SUN (5,772 K convective photosphere + active faculae + Eddington limb darkening)
    if (kind == 0) {
        float mu = max(0.0, dot(N, -rd));
        float limb = 0.34 + 0.66 * pow(mu, 0.55);
        float g1 = textureLod(u_cloud_tex, uv * vec2(4.0, 2.5) + vec2(u_time * 0.014, 0.0), 0.5).r;
        float g2 = textureLod(u_cloud_tex, uv * vec2(9.5, 5.5) - vec2(u_time * 0.022, u_time * 0.008), 0.5).g;
        float gran = mix(g1, g2, 0.45);
        float sunspot = smoothstep(0.84, 0.94, textureLod(u_terrain_tex, uv * vec2(3.0, 2.0) + vec2(u_time * 0.005, 0.0), 1.0).r);
        vec3 core = mix(vec3(1.85, 0.72, 0.16), vec3(3.50, 2.75, 1.60), gran);
        core = mix(core, vec3(0.45, 0.12, 0.03), sunspot * 0.65);
        return core * limb * 1.48;
    }

    float ndl = dot(N, sunDir);
    float ndlPos = max(ndl, 0.0);
    float ndv = max(dot(N, -rd), 0.001);
    float fres = pow(1.0 - ndv, 3.4);
    float ringSh = (rOut > rIn && ndl > -0.02) ? evalRingShadowOnPlanet(qRel / max(1e-5, radius), sunDir, pole, rIn, rOut, kind) : 1.0;
    float moonSh = (ndl > 0.0) ? evalMoonEclipseShadow(hitIdx, pos, sunDir) : 1.0;
    float totalSh = ringSh * moonSh;

    // 3: EARTH (CP/M EARTH.CSP + Chapman Rayleigh-Mie Terminator + Parallax Cloud Shadows + GGX Ocean Glint!)
    if (kind == 3) {
        vec4 ear = textureLod(u_earth_tex, uv, 0.0);
        float elev = ear.r, mtn = ear.g, biome = ear.b, city = ear.a;
        float isLand = smoothstep(0.492, 0.510, elev);
        float lat = abs(sp.y);
        vec2 stUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
        vec4 eR = textureLod(u_earth_tex, uv + vec2(stUv.x, 0.0), 0.0);
        vec4 eD = textureLod(u_earth_tex, uv + vec2(0.0, stUv.y), 0.0);
        float hC = elev + mtn * 0.45;
        vec3 T = normalize(cross(pole, N) + vec3(1e-5, 0.0, 0.0));
        vec3 B = cross(N, T);
        vec3 bump = normalize(N - (T * ((eR.r + eR.g * 0.45) - hC) - B * ((eD.r + eD.g * 0.45) - hC)) * (isLand * 14.0));
        float bNdl = max(dot(bump, sunDir), 0.0);

        vec3 ocean = mix(vec3(0.004, 0.020, 0.088), vec3(0.015, 0.165, 0.295), smoothstep(0.468, 0.502, elev));
        vec3 land = mix(vec3(0.042, 0.195, 0.102), vec3(0.58, 0.44, 0.27), smoothstep(0.32, 0.72, biome) * 0.80);
        land = mix(land, vec3(0.26, 0.30, 0.35), mtn * 0.75);
        land = mix(land, vec3(0.94, 0.97, 1.00), max(smoothstep(0.81, 0.88, lat + (elev - 0.5) * 0.16), smoothstep(0.68, 0.88, elev * 0.65 + mtn * 0.55)));
        vec3 alb = mix(ocean, land, isLand);

        vec2 cUv = uv * vec2(2.6, 1.45) + vec2(u_time * 0.0032, 0.0);
        float cl = mix(textureLod(u_cloud_tex, cUv, 0.0).g, textureLod(u_cloud_tex, cUv * 2.1 - vec2(u_time * 0.0018, 0.15), 0.0).r, 0.38);
        float cMask = smoothstep(0.56, 0.81, cl);
        // True sun-projected parallax cloud drop-shadow
        vec2 sunProjUv = vec2(dot(sunDir, T), -dot(sunDir, B)) * (0.014 / max(0.28, ndlPos + 0.20));
        float cSh = 1.0 - smoothstep(0.58, 0.82, textureLod(u_cloud_tex, cUv + sunProjUv, 0.0).g) * 0.66;

        // Physically based Chapman Rayleigh-Mie daylight + Hammon GGX ocean specular glint (ZERO orange stripe!)
        vec3 sunTrans = chapmanSolarTrans(ndl);
        vec3 H = normalize(sunDir - rd);
        float specGGX = D_GGX(max(dot(N, H), 0.0), 0.16) * V_SmithGGX_Hammon(ndv, max(ndlPos, 0.001), 0.16)
                      * (0.02 + 0.98 * pow(1.0 - max(dot(H, sunDir), 0.0), 5.0));
        vec3 oceanGlint = sunTrans * specGGX * (1.0 - isLand) * ndlPos * 1.48 * totalSh;

        vec3 surf = alb * (vec3(1.86, 1.76, 1.64) * sunTrans * bNdl * cSh * totalSh + vec3(0.012, 0.030, 0.068) * smoothstep(-0.14, 0.16, ndl));
        surf += oceanGlint * cSh;

        float night = smoothstep(0.06, -0.18, ndl);
        float spk = 0.65 + 0.75 * pow(hash12(floor(uv * vec2(1200.0, 600.0))), 3.0);
        surf += vec3(1.92, 1.15, 0.48) * city * spk * 1.90 * night * (1.0 - cMask * 0.68);

        vec3 cloudTrans = chapmanSolarTrans(ndl + 0.035);
        vec3 cCol = vec3(1.52, 1.48, 1.46) * cloudTrans * max(ndl + 0.04, 0.0) * totalSh
                  + vec3(0.018, 0.038, 0.080) * smoothstep(-0.12, 0.16, ndl);
        surf = mix(surf, cCol, cMask * 0.85);

        // Delicate night/twilight-only ISS polar aurora curtains (zero bright daytime cyan spot!)
        float aurRing = exp(-pow((lat - 0.875) * 19.0, 2.0));
        float aurW = pow(max(0.0, sin(atan(sp.z, sp.x) * 7.0 + u_time * 0.9)), 2.5);
        surf += mix(vec3(0.16, 0.92, 0.72), vec3(0.62, 0.48, 0.98), smoothstep(0.84, 0.93, lat)) * aurRing * aurW * smoothstep(0.06, -0.20, ndl) * 0.95;
        surf += vec3(0.14, 0.58, 1.00) * fres * (0.22 + 1.42 * max(ndl + 0.22, 0.0)) * mix(0.35, 1.0, totalSh);
        return surf;
    }

    // 5: MARS (CP/M MARS.CSP NASA MOLA Relief + Polar Caps + Butterscotch/Blue Twilight Limb)
    if (kind == 5) {
        vec4 mr = textureLod(u_mars_tex, uv, 0.0);
        vec2 stUv = vec2(1.0 / 1024.0, 1.0 / 512.0);
        vec4 mR = textureLod(u_mars_tex, uv + vec2(stUv.x, 0.0), 0.0);
        vec4 mD = textureLod(u_mars_tex, uv + vec2(0.0, stUv.y), 0.0);
        float hC = mr.r + mr.g * 0.55;
        vec3 T = normalize(cross(pole, N) + vec3(1e-5, 0.0, 0.0));
        vec3 B = cross(N, T);
        vec3 bump = normalize(N - (T * ((mR.r + mR.g * 0.55) - hC) - B * ((mD.r + mD.g * 0.55) - hC)) * 18.0);
        float bNdl = max(dot(bump, sunDir), 0.0);
        vec3 alb = mix(vec3(0.18, 0.09, 0.065), vec3(0.64, 0.28, 0.14), smoothstep(0.18, 0.62, mr.b));
        alb = mix(alb, vec3(0.88, 0.52, 0.29), smoothstep(0.55, 0.92, mr.b) * (0.5 + 0.5 * mr.r));
        alb = mix(alb, vec3(0.38, 0.16, 0.09), smoothstep(0.58, 0.88, mr.g) * 0.65);
        alb = mix(alb, vec3(0.95, 0.96, 0.99), smoothstep(0.12, 0.68, mr.a));
        vec3 surf = alb * (vec3(1.56, 1.40, 1.24) * bNdl * totalSh + vec3(0.016, 0.009, 0.007));
        float blueTw = exp(-pow((ndl - 0.01) * 9.0, 2.0));
        surf += mix(vec3(0.88, 0.48, 0.26), vec3(0.34, 0.64, 0.98), blueTw * 0.72) * fres * (0.18 + 1.05 * max(ndl + 0.20, 0.0));
        return surf;
    }

    // 7: JUPITER (Oblate f=0.065 + Minnaert Limb Darkening + Kelvin-Helmholtz Festoons + White Ovals + GRS + Io Eclipse!)
    if (kind == 7) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        // Multi-scale Kelvin-Helmholtz shear festoons along equatorial belt boundaries
        float shear = sin(lat * 18.0) * 0.035;
        float turb1 = textureLod(u_cloud_tex, vec2(uv.x * 3.8 + u_time * 0.004 + shear, uv.y * 5.2), 0.15).g;
        float turb2 = textureLod(u_cloud_tex, vec2(uv.x * 8.5 - u_time * 0.006, uv.y * 12.5 + turb1 * 0.22), 0.15).r;
        float turb3 = textureLod(u_cloud_tex, vec2(uv.x * 16.0 + turb2 * 0.14, uv.y * 22.0), 0.2).b;
        float wLat = lat + (turb1 - 0.5) * 0.095 + (turb2 - 0.5) * 0.038 + (turb3 - 0.5) * 0.014;

        // Multi-frequency ammonia ice zones (ivory/cream) vs chromophore rust/sienna belts + slate-blue polar cyclones
        float b1 = sin(wLat * 14.5);
        float b2 = cos(wLat * 29.0 + turb1 * 1.55);
        float b3 = sin(wLat * 56.0 - turb2 * 2.1);
        float bandMix = clamp(0.5 + 0.34 * b1 + 0.16 * b2 + 0.09 * b3, 0.0, 1.0);

        vec3 creamZone = vec3(0.90, 0.83, 0.71);
        vec3 ochreBelt = vec3(0.66, 0.38, 0.19);
        vec3 rustBelt  = vec3(0.42, 0.16, 0.08);
        vec3 festoonBlue = vec3(0.36, 0.44, 0.54);
        vec3 polarHaze = vec3(0.22, 0.28, 0.40);

        vec3 alb = mix(rustBelt, ochreBelt, smoothstep(0.14, 0.50, bandMix));
        alb = mix(alb, creamZone, smoothstep(0.48, 0.84, bandMix));
        // Blue-grey North Equatorial Belt Kelvin-Helmholtz plumes/festoons (~+8 deg N)
        float festMask = exp(-pow((lat - 0.14) * 14.0, 2.0)) * smoothstep(0.58, 0.82, turb2);
        alb = mix(alb, festoonBlue, festMask * 0.65);
        alb = mix(alb, polarHaze, smoothstep(0.90, 1.38, abs(lat)) * 0.84);

        // White Anticyclonic Ovals (Oval BA + Southern String of Pearls at ~34..40 deg S on sunlit face)
        for (int oi = 0; oi < 4; ++oi) {
            float oLon = -0.82 + float(oi) * 0.68;
            float oLat = (oi == 0) ? -0.58 : -0.68;
            vec2 oD = vec2((mod(lon - oLon + PI, 2.0 * PI) - PI) * 8.5, (lat - oLat) * 16.0);
            float rO = length(oD);
            if (rO < 1.2) {
                float ovalRim = smoothstep(1.15, 0.75, rO);
                vec3 ovalCol = (oi == 0) ? vec3(0.93, 0.76, 0.62) : vec3(0.96, 0.94, 0.90);
                alb = mix(alb, ovalCol, ovalRim * 0.85);
            }
        }

        // Iconic Great Red Spot Anticyclone (22 deg South) dead-center on sunlit front hemisphere!
        vec2 grsD = vec2(mod(lon + 0.18 + PI, 2.0 * PI) - PI, lat + 0.36);
        vec2 grsEll = vec2(grsD.x * 2.85, grsD.y * 7.1);
        float rGrs = length(grsEll);
        if (rGrs < 1.42) {
            float angG = atan(grsEll.y, grsEll.x) + (1.42 - rGrs) * 5.2;
            float swirl = 0.5 + 0.5 * sin(angG * 3.0 + rGrs * 8.5 + turb2 * 2.2);
            vec3 grsDeep = vec3(0.66, 0.14, 0.06);
            vec3 grsMid  = vec3(0.88, 0.34, 0.14);
            vec3 grsRim  = vec3(0.96, 0.56, 0.32);
            vec3 grsCol = mix(grsDeep, grsMid, swirl * 0.62 + smoothstep(0.45, 0.88, rGrs) * 0.38);
            grsCol = mix(grsCol, grsRim, smoothstep(0.75, 0.98, rGrs) * 0.55);
            float collar = smoothstep(0.92, 1.08, rGrs) * smoothstep(1.38, 1.12, rGrs);
            alb = mix(alb, creamZone * 1.05, collar * 0.80);
            alb = mix(alb, grsCol, smoothstep(1.04, 0.58, rGrs));
        }

        // Physically based Minnaert Gas-Giant Limb Darkening (k=0.78) + Real Moon Eclipse Shadow!
        float minnaert = pow(max(ndlPos, 0.0), 0.78) * pow(ndv, 0.22);
        vec3 surf = alb * (vec3(1.24, 1.18, 1.10) * minnaert * totalSh + vec3(0.006, 0.006, 0.010));
        // Real Juno/Hubble Electric-Blue Polar Auroral Ovals on Jupiter!
        float jAur = exp(-pow((abs(sp.y) - 0.935) * 28.0, 2.0)) * (0.5 + 0.5 * sin(lon * 6.0 + u_time * 1.4));
        surf += vec3(0.28, 0.70, 1.55) * jAur * (0.68 + 1.15 * smoothstep(0.15, -0.22, ndl));
        surf += vec3(0.80, 0.66, 0.48) * fres * (0.08 + 0.52 * max(ndl + 0.16, 0.0)) * totalSh;
        return surf;
    }

    // 11: SATURN (Oblate f=0.098 + Minnaert Darkening + North Polar Hexagon + Bold Ring Shadow + Ring-Shine Bounce!)
    if (kind == 11) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        float wisp = textureLod(u_cloud_tex, vec2(uv.x * 2.8, uv.y * 4.5), 0.35).g;
        float wisp2 = textureLod(u_cloud_tex, vec2(uv.x * 6.5 - u_time * 0.004, uv.y * 9.0), 0.35).r;
        float wLat = lat + (wisp - 0.5) * 0.022 + (wisp2 - 0.5) * 0.009;
        float bands = 0.5 + 0.27 * sin(wLat * 18.5) + 0.15 * cos(wLat * 39.0) + 0.08 * sin(wLat * 76.0);

        vec3 eqCream = vec3(0.92, 0.84, 0.64);
        vec3 honey   = vec3(0.75, 0.62, 0.42);
        vec3 umber   = vec3(0.49, 0.40, 0.27);
        vec3 hexTeal = vec3(0.20, 0.46, 0.56);
        vec3 alb = mix(umber, honey, smoothstep(0.18, 0.54, bands));
        alb = mix(alb, eqCream, smoothstep(0.54, 0.90, bands));
        // Iconic Cassini North Polar Hexagonal Jet Stream!
        float hexR = length(sp.xz) * (1.0 + 0.058 * cos(6.0 * lon + u_time * 0.22));
        float hexMask = smoothstep(0.37, 0.18, hexR) * smoothstep(0.62, 0.90, sp.y);
        alb = mix(alb, hexTeal, hexMask * 0.82);

        // Minnaert gas-giant limb darkening + bold sweeping multi-band ring shadow + subtle warm ring-shine bounce!
        float minnaert = pow(max(ndlPos, 0.0), 0.80) * pow(ndv, 0.20);
        float ringShine = exp(-abs(lat) * 2.4) * smoothstep(0.15, -0.35, ndl) * 0.038;
        vec3 surf = alb * (vec3(1.22, 1.15, 1.04) * minnaert * totalSh + vec3(0.006, 0.006, 0.007) + vec3(0.95, 0.82, 0.58) * ringShine);
        surf += vec3(0.88, 0.76, 0.56) * fres * (0.08 + 0.58 * max(ndl + 0.14, 0.0)) * mix(0.25, 1.0, totalSh);
        return surf;
    }

    // 2: VENUS (Thick Creamy-Gold Sulfuric Acid Super-Rotating Chevron Clouds + Golden Limb)
    if (kind == 2) {
        float yWave = sin(uv.y * PI * 4.0 + abs(sp.y) * 5.0 + uv.x * 6.283 - u_time * 0.08);
        float cl = textureLod(u_cloud_tex, vec2(uv.x * 2.2 - u_time * 0.012, uv.y * 2.4 + yWave * 0.06), 0.4).g;
        vec3 alb = mix(vec3(0.78, 0.62, 0.36), vec3(0.96, 0.89, 0.68), clamp(cl * 0.7 + 0.3 * (0.5 + 0.5 * yWave), 0.0, 1.0));
        vec3 surf = alb * (vec3(1.62, 1.50, 1.28) * pow(ndlPos, 0.82) * totalSh + vec3(0.024, 0.016, 0.009));
        surf += vec3(1.00, 0.82, 0.46) * fres * (0.24 + 1.05 * max(ndl + 0.25, 0.0));
        return surf;
    }

    // 12: TITAN (Cassini Golden-Orange Photochemical Tholin Haze + Detached Blue Stratosphere Limb!)
    if (kind == 12) {
        float hz = textureLod(u_cloud_tex, uv * vec2(2.0, 2.0), 0.6).g;
        vec3 alb = mix(vec3(0.74, 0.46, 0.16), vec3(0.92, 0.68, 0.28), 0.4 + 0.6 * hz);
        vec3 surf = alb * (vec3(1.48, 1.38, 1.22) * pow(ndlPos, 0.85) * totalSh + vec3(0.016, 0.010, 0.005));
        surf += mix(vec3(0.96, 0.64, 0.22), vec3(0.32, 0.62, 1.00), pow(fres, 0.75)) * fres * (0.30 + 1.15 * max(ndl + 0.28, 0.0));
        return surf;
    }

    // 14: URANUS (Oblate Pale Aquamarine-Cyan Methane Ice Giant + Subtle Zonal Bands)
    if (kind == 14) {
        float band = 0.5 + 0.5 * sin(sp.y * 12.0);
        vec3 alb = mix(vec3(0.46, 0.78, 0.86), vec3(0.66, 0.90, 0.94), band * 0.45 + 0.35);
        float minnaert = pow(max(ndlPos, 0.0), 0.82) * pow(ndv, 0.18);
        vec3 surf = alb * (vec3(1.45, 1.48, 1.50) * minnaert * totalSh + vec3(0.012, 0.022, 0.028));
        surf += vec3(0.48, 0.90, 0.98) * fres * (0.20 + 0.92 * max(ndl + 0.22, 0.0)) * totalSh;
        return surf;
    }

    // 15: NEPTUNE (Oblate Deep Sapphire-Cobalt Methane Bands + High-Altitude White Cirrus + Dark Spot)
    if (kind == 15) {
        float lat = asin(clamp(sp.y, -1.0, 1.0));
        float lon = atan(sp.x, sp.z);
        float cl = textureLod(u_cloud_tex, vec2(uv.x * 3.5 + u_time * 0.008, uv.y * 5.0), 0.3).r;
        float band = 0.5 + 0.5 * sin(lat * 16.0 + cl * 1.1);
        vec3 alb = mix(vec3(0.11, 0.24, 0.66), vec3(0.24, 0.48, 0.92), band * 0.65);
        float cirrus = smoothstep(0.72, 0.88, cl) * exp(-pow((abs(lat) - 0.35) * 4.5, 2.0));
        alb = mix(alb, vec3(0.88, 0.95, 1.00), cirrus * 0.75);
        vec2 ds = vec2((mod(lon + 1.1 + PI, 2.0 * PI) - PI) * 3.8, (lat + 0.34) * 7.2);
        alb = mix(alb, vec3(0.05, 0.11, 0.36), smoothstep(1.0, 0.45, length(ds)) * 0.72);
        float minnaert = pow(max(ndlPos, 0.0), 0.82) * pow(ndv, 0.18);
        vec3 surf = alb * (vec3(1.48, 1.48, 1.54) * minnaert * totalSh + vec3(0.010, 0.018, 0.048));
        surf += vec3(0.26, 0.58, 1.00) * fres * (0.22 + 1.05 * max(ndl + 0.22, 0.0));
        return surf;
    }

    // 8: IO (Volcanic Sulfur Plains + Silicate Calderas + Glowing Nightside Lava Hotspots!)
    if (kind == 8) {
        vec4 td = textureLod(u_terrain_tex, uv * vec2(2.6, 1.8), 0.3);
        vec3 alb = mix(vec3(0.86, 0.76, 0.26), vec3(0.95, 0.88, 0.48), td.r);
        alb = mix(alb, vec3(0.58, 0.24, 0.08), smoothstep(0.62, 0.86, td.g));
        alb = mix(alb, vec3(0.14, 0.11, 0.09), smoothstep(0.78, 0.92, td.a));
        float lava = smoothstep(0.86, 0.95, td.a) * smoothstep(0.12, -0.15, ndl);
        return alb * (vec3(1.50, 1.42, 1.28) * ndlPos * totalSh + vec3(0.012)) + vec3(2.4, 0.68, 0.12) * lava * 1.6;
    }

    // 9: EUROPA (Bright Cryo-Water Ice + Reddish-Brown Tectonic Linea Fractures)
    if (kind == 9) {
        vec4 td = textureLod(u_terrain_tex, uv * vec2(3.2, 2.2), 0.2);
        float crack = smoothstep(0.08, 0.01, abs(td.g - 0.52)) + smoothstep(0.06, 0.01, abs(td.a - 0.46));
        vec3 alb = mix(vec3(0.86, 0.84, 0.79), vec3(0.52, 0.30, 0.20), clamp(crack * 0.75, 0.0, 0.85));
        vec3 H = normalize(sunDir - rd);
        float iceSpec = D_GGX(max(dot(N, H), 0.0), 0.22) * V_SmithGGX_Hammon(ndv, max(ndlPos, 0.001), 0.22) * 0.32 * ndlPos;
        return alb * (vec3(1.52, 1.48, 1.44) * ndlPos * totalSh + vec3(0.014)) + vec3(0.95, 0.97, 1.0) * iceSpec * totalSh;
    }

    // 13: ENCELADUS (High-Albedo Pure Water Ice + South Polar Cryo-Plume Glow)
    if (kind == 13) {
        float cr = textureLod(u_terrain_tex, uv * vec2(3.0, 2.0), 0.3).r;
        vec3 alb = mix(vec3(0.86, 0.90, 0.95), vec3(0.98, 0.99, 1.00), cr);
        float spPlume = smoothstep(-0.78, -0.96, sp.y) * 0.48;
        return alb * (vec3(1.58, 1.56, 1.58) * ndlPos * totalSh + vec3(0.016)) + vec3(0.32, 0.84, 1.00) * spPlume;
    }

    // 1, 4, 6, 10: ROCKY CRATERED WORLDS (Moon, Mercury, Ganymede, Phobos/Deimos)
    vec4 td = textureLod(u_terrain_tex, uv * vec2(2.6, 1.8), 0.2);
    vec4 td2 = textureLod(u_terrain_tex, uv * vec2(6.5, 4.2) + vec2(0.31, 0.17), 0.2);
    float maria = smoothstep(0.38, 0.62, td.r);
    vec3 darkReg = (kind == 4) ? vec3(0.24, 0.25, 0.27) : ((kind == 10) ? vec3(0.34, 0.30, 0.26) : vec3(0.28, 0.26, 0.24));
    vec3 brightReg = (kind == 4) ? vec3(0.72, 0.72, 0.70) : ((kind == 10) ? vec3(0.68, 0.64, 0.58) : vec3(0.58, 0.55, 0.51));
    vec3 alb = mix(darkReg, brightReg, maria * 0.72 + td2.g * 0.28);
    // Sharp crater-rim micro-relief terminator shading + Hapke opposition effect
    float microNdl = max(0.0, ndl + (td2.r - 0.5) * 0.38 * (1.0 - abs(ndl)));
    return alb * (vec3(1.52, 1.46, 1.38) * microNdl * totalSh + vec3(0.010));
}

// 3D Volumetric CERN Dipole Magnetosphere & Van Allen / Jovian Synchrotron Flux Tubes (9 IGN Steps, 3x Faster!)
vec3 renderCernMagnetosphere(vec3 rd, vec3 center, float radius, vec3 pole, int bodyKind, float strength, float tMax) {
    if (strength <= 0.01) return vec3(0.0);
    float rOuter = radius * 3.6;
    vec3 oc = -center;
    float b = dot(oc, rd);
    float disc = b * b - (dot(oc, oc) - rOuter * rOuter);
    if (disc <= 0.0) return vec3(0.0);
    float t0 = max(radius * 0.85, -b - sqrt(disc));
    float t1 = min(tMax, -b + sqrt(disc));
    if (t1 <= t0) return vec3(0.0);

    vec3 uEq, vEq;
    buildPoleBasis(pole, uEq, vEq);
    vec3 acc = vec3(0.0);
    float ds = (t1 - t0) / 9.0;
    float jtr = ignNoise(gl_FragCoord.xy);
    vec3 colInner = (bodyKind == 7) ? vec3(1.08, 0.24, 0.80) : vec3(0.14, 0.84, 1.00);
    vec3 colOuter = (bodyKind == 7) ? vec3(0.42, 0.36, 1.25) : vec3(0.24, 0.94, 0.76);
    float invR = 1.0 / max(1e-4, radius);

    for (int i = 0; i < 9; ++i) {
        float tStep = t0 + (float(i) + jtr) * ds;
        vec3 p = rd * tStep - center;
        float rLen = length(p);
        float r = rLen * invR;
        if (r < 1.12 || r > 3.55) continue;
        float sinLat = clamp(dot(p, pole) / max(1e-4, rLen), -1.0, 1.0);
        float cos2 = max(0.04, 1.0 - sinLat * sinLat);
        float lShell = r / cos2;
        float dIn = (lShell - 1.95) * 16.0;
        float dOut = (lShell - 2.95) * 13.0;
        float innerRibbon = exp(-dIn * dIn);
        float outerRibbon = exp(-dOut * dOut);
        float ribSum = innerRibbon * 0.98 + outerRibbon * 0.62;
        if (ribSum < 0.015) continue;
        float az = atan(dot(p, uEq), dot(p, vEq));
        float fl = 0.5 + 0.5 * sin(az * 10.0 + u_time * 0.28);
        float fl2 = fl * fl;
        float fl4 = fl2 * fl2;
        float fl8 = fl4 * fl4;
        float fieldLines = fl8 * fl8;
        float pulse = 0.55 + 0.45 * sin(sinLat * 10.0 - u_time * 2.2 + az * 2.0);
        float camFade = smoothstep(radius * 0.9, radius * 2.2, tStep);
        float dens = ribSum * (0.08 + 0.92 * fieldLines * pulse) * cos2 * camFade;
        vec3 beltCol = mix(colOuter, colInner, innerRibbon / max(0.01, innerRibbon + outerRibbon));
        acc += beltCol * dens * (ds * invR);
    }
    return acc * strength * 0.36;
}

vec3 renderSolarSystem(vec2 uv) {
    vec2 p = (uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    // 64-bit floating-origin camera basis (origin ro = (0,0,0) in camera-relative GPU coordinates!)
    vec3 rd = normalize(u_sol_fwd * 1.48 + u_sol_right * p.x + u_sol_up * p.y);
    vec3 sunDir = normalize(u_sol_sun);

    // 1. Exact Oblate Ray-Ellipsoid Intersection Across All 12 Active Real NASA JPL Bodies (BEFORE 4K skybox tap!)
    int hitIdx = -1;
    float hitT = 1e9;
    vec3 hitPos = vec3(0.0);
    bool sunOccluded = false;

    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        if (rad <= 0.0 || dot(c, rd) < -rad * 1.2) continue;
        float flatF = u_sol_pole[i].w;
        float t0 = -1.0;
        if (flatF < 0.001) {
            float bTerm = dot(-c, rd);
            float disc = bTerm * bTerm - (dot(c, c) - rad * rad);
            if (disc > 0.0) t0 = -bTerm - sqrt(disc);
        } else {
            vec3 pole = u_sol_pole[i].xyz;
            float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
            vec3 roS = stretchPole(-c, pole, invOneMinusF);
            vec3 rdS = stretchPole(rd, pole, invOneMinusF);
            float aTerm = dot(rdS, rdS);
            float bTerm = dot(roS, rdS);
            float disc = bTerm * bTerm - aTerm * (dot(roS, roS) - rad * rad);
            if (disc > 0.0) t0 = (-bTerm - sqrt(disc)) / max(1e-6, aTerm);
        }
        if (t0 > 0.0 && t0 < hitT) {
            hitT = t0;
            hitIdx = i;
            hitPos = rd * t0;
            if (int(u_sol_meta[i].x + 0.5) != 0) sunOccluded = true;
        }
    }

    vec3 col = vec3(0.0);

    // 2. Real 4K Yale BSC5 Skybox + 7 Messier/NGC + Pinpoint Distant Planets (ONLY on unoccluded space pixels!)
    if (hitIdx < 0) {
        col = renderStars(rd);

        // Relativistic Super-Cruise Warp Starlight Streaks when cruising across AU distances
        float warp = clamp(u_sol_ctrl.z, 0.0, 1.0);
        if (warp > 0.04) {
            float ang = atan(p.y, p.x);
            float r2d = length(p);
            float streak = pow(hash12(vec2(floor(ang * 42.0), floor(u_time * 8.0))), 6.0)
                         * smoothstep(0.18, 0.95, r2d)
                         * (0.5 + 0.5 * sin(r2d * 18.0 - u_time * 24.0));
            col += vec3(0.45, 0.84, 1.25) * streak * warp * 0.95;
        }

        for (int i = 0; i < 12; ++i) {
            if (i >= u_sol_count) break;
            int k = int(u_sol_meta[i].x + 0.5);
            if (k == 0) continue;
            vec3 c = u_sol_pos_r[i].xyz;
            float rad = u_sol_pos_r[i].w;
            float distC = length(c);
            if (rad <= 0.0 || rad / max(1e-5, distC) >= 0.0022) continue;
            vec3 dirC = c / max(1e-5, distC);
            float dDot = max(0.0, dot(rd, dirC));
            if (dDot > 0.9994) {
                float corePt = pow(dDot, 120000.0) * 2.8 + pow(dDot, 22000.0) * 0.14;
                vec3 pTint = (k == 5) ? vec3(1.0, 0.56, 0.34)
                           : ((k == 3 || k == 15) ? vec3(0.46, 0.80, 1.0)
                           : ((k == 7 || k == 11) ? vec3(1.0, 0.91, 0.72) : vec3(0.96, 0.96, 1.0)));
                col += pTint * corePt;
            }
        }
    } else {
        // 3. Shade Closest Hit Oblate Planet / Moon / Sun
        vec3 c = u_sol_pos_r[hitIdx].xyz;
        float rad = u_sol_pos_r[hitIdx].w;
        int kind = int(u_sol_meta[hitIdx].x + 0.5);
        float rIn = u_sol_meta[hitIdx].z;
        float rOut = u_sol_meta[hitIdx].w;
        vec3 pole = u_sol_pole[hitIdx].xyz;
        float flatF = u_sol_pole[hitIdx].w;
        col = shadeSolarBody(hitIdx, kind, hitPos, c, rad, rd, sunDir, pole, flatF, rIn, rOut);
    }

    // 4. Blazing Volumetric Solar Corona + Subtle Optical Anamorphic Flare (occluded during planetary eclipse!)
    if (!sunOccluded) {
        float sDot = max(dot(rd, sunDir), 0.0);
        float corona = pow(sDot, 22.0) * 0.11 + pow(sDot, 200.0) * 0.88 + pow(sDot, 2200.0) * 4.5;
        col += vec3(1.32, 0.96, 0.62) * corona;
        float sx = dot(sunDir, u_sol_right);
        float sy = dot(sunDir, u_sol_up);
        float sz = dot(sunDir, u_sol_fwd);
        if (sz > 0.25) {
            vec2 spSun = vec2((sx / sz) * 1.48, (sy / sz) * 1.48);
            float anam = exp(-abs(p.y - spSun.y) * 52.0) * exp(-abs(p.x - spSun.x) * 2.0) * smoothstep(0.25, 0.65, sz);
            col += vec3(0.42, 0.70, 1.15) * anam * 0.28;
        }
    }

    // 5. Outer Volumetric Planetary Atmospheric Limb Halos (4 IGN-jittered steps, fast frustum skip!)
    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        int k = int(u_sol_meta[i].x + 0.5);
        if (k != 2 && k != 3 && k != 5 && k != 7 && k != 11 && k != 12 && k != 14 && k != 15) continue;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        if (dot(c, rd) < 0.0 || rad / max(1e-5, length(c)) < 0.015) continue;
        vec3 pole = u_sol_pole[i].xyz;
        float flatF = u_sol_pole[i].w;
        float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
        float rAtmo = rad * ((k == 3 || k == 12) ? 1.068 : 1.044);
        vec3 roS = stretchPole(-c, pole, invOneMinusF);
        vec3 rdS = stretchPole(rd, pole, invOneMinusF);
        float aT = dot(rdS, rdS);
        float bT = dot(roS, rdS);
        float disc = bT * bT - aT * (dot(roS, roS) - rAtmo * rAtmo);
        if (disc > 0.0) {
            float tA0 = max(0.0, (-bT - sqrt(disc)) / max(1e-6, aT));
            float tA1 = min(hitT, (-bT + sqrt(disc)) / max(1e-6, aT));
            if (tA1 > tA0) {
                vec3 aCol = (k == 3) ? vec3(0.12, 0.54, 1.00)
                          : ((k == 5) ? vec3(0.88, 0.48, 0.26)
                          : ((k == 12) ? vec3(0.92, 0.62, 0.24)
                          : ((k == 2) ? vec3(0.98, 0.80, 0.44)
                          : ((k == 14) ? vec3(0.45, 0.88, 0.96)
                          : ((k == 15) ? vec3(0.24, 0.56, 1.00) : vec3(0.88, 0.78, 0.60))))));
                vec3 scat = vec3(0.0);
                float ds = (tA1 - tA0) / 4.0;
                float jtrA = ignNoise(gl_FragCoord.xy + vec2(7.0, 13.0));
                for (int s = 0; s < 4; ++s) {
                    vec3 ap = rd * (tA0 + (float(s) + jtrA) * ds) - c;
                    float ellR = length(stretchPole(ap, pole, invOneMinusF));
                    float h = clamp((ellR - rad) / max(1e-5, rAtmo - rad), 0.0, 1.0);
                    float dSun = dot(normalize(ap), sunDir);
                    float lit = smoothstep(-0.22, 0.36, dSun);
                    vec3 sCol = aCol;
                    if (k == 3) {
                        sCol += vec3(0.82, 0.30, 0.12) * exp(-pow((dSun - 0.01) * 7.0, 2.0)) * 0.42;
                    }
                    scat += sCol * exp(-h * 5.8) * (0.08 + 0.96 * lit) * (ds / max(1e-5, rad));
                }
                col += scat * ((hitIdx == i) ? 0.88 : 2.10);
            }
        }
    }

    // 6. Two-Sided Physically Based Cassini Planetary Rings (Real IAU Pole + Oblate Globe Soft-Penumbra Umbra!)
    for (int i = 0; i < 12; ++i) {
        if (i >= u_sol_count) break;
        float rIn = u_sol_meta[i].z;
        float rOut = u_sol_meta[i].w;
        if (rOut <= rIn) continue;
        vec3 c = u_sol_pos_r[i].xyz;
        float rad = u_sol_pos_r[i].w;
        vec3 pole = u_sol_pole[i].xyz;
        float flatF = u_sol_pole[i].w;
        float invOneMinusF = 1.0 / max(0.5, 1.0 - flatF);
        int k = int(u_sol_meta[i].x + 0.5);

        float denom = dot(rd, pole);
        if (abs(denom) < 1e-4) continue;
        float tRing = dot(c, pole) / denom;
        if (tRing <= 0.0 || tRing >= hitT) continue;

        vec3 rHit = rd * tRing - c;
        float rNorm = length(rHit) / max(1e-5, rad);
        vec4 rProf = evalPlanetaryRingProfile(rNorm, rIn, rOut, k);
        if (rProf.a <= 0.005) continue;

        // Exact Oblate Planetary Umbra Shadow Cast BY Saturn ONTO Its Rings with Soft Solar Penumbra!
        vec3 ocS = stretchPole(rHit, pole, invOneMinusF);
        vec3 sunS = normalize(stretchPole(sunDir, pole, invOneMinusF));
        float bS = dot(ocS, sunS);
        float umbra = 1.0;
        if (bS < 0.0) {
            float dPerp = length(ocS - sunS * bS) / max(1e-5, rad);
            float penumbra = max(0.012, abs(bS) / max(1e-5, rad) * 0.0045);
            umbra = smoothstep(1.0 - penumbra, 1.0 + penumbra, dPerp);
        }

        // Two-Sided Cassini Radiative Transfer:
        // Direct-lit face (camera & Sun on same side of ring plane) vs Translucent unlit face (Chandrasekhar transmission)
        float camSide = -dot(c, pole); // sign of (ro - c) . pole
        float sunSide = dot(sunDir, pole);
        bool sameSide = (camSide * sunSide >= 0.0);
        // Ice-crystal phase function (forward Schlick lobe + crisp opposition back-scatter surge)
        float muPhase = dot(rd, sunDir);
        float fwdPhase = 0.55 + 0.65 * phaseSchlick(muPhase, 0.52) * 3.8;
        float backSurge = 0.34 * pow(max(0.0, dot(-rd, sunDir)), 3.0);
        float litGain = sameSide
            ? (1.28 * (fwdPhase * 0.72 + backSurge))
            : (1.08 * (0.48 + 0.58 * exp(-rProf.a * 0.55)) * (fwdPhase * 0.80 + 0.25));

        vec3 ringTint = sameSide ? vec3(1.16, 1.12, 1.06) : vec3(1.10, 1.06, 0.98);
        vec3 ringLit = rProf.rgb * ringTint * litGain * (0.025 + 0.975 * umbra);
        // Effective optical opacity slightly modulated by viewing obliquity |rd . pole|
        float effAlpha = clamp(1.0 - exp(-rProf.a * (1.25 / max(0.32, abs(denom) + 0.28))), 0.0, 0.96);
        col = mix(col, ringLit, effAlpha);
    }

    // 7. 3D Volumetric CERN Dipole Magnetosphere Overlay (Tilted to Real IAU Pole; ZERO screen-space raindrop ticks!)
    int magIdx = int(u_sol_ctrl.x + 0.5);
    float magStr = u_sol_ctrl.y;
    if (magIdx >= 0 && magIdx < u_sol_count && magStr > 0.01) {
        col += renderCernMagnetosphere(
            rd,
            u_sol_pos_r[magIdx].xyz,
            u_sol_pos_r[magIdx].w,
            u_sol_pole[magIdx].xyz,
            int(u_sol_meta[magIdx].x + 0.5),
            magStr,
            hitT
        );
    }

    return col;
}

// ============================================================================
// VTG v5.0: True 3D PBR F-35X Void Lightning Space-Fighter SDF & STOVL Plume
// ============================================================================
float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(1e-5, dot(ba, ba)), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdOctahedron(vec3 p, float s) {
    p = abs(p);
    return (p.x + p.y + p.z - s) * 0.57735027;
}

float sdCappedConeY(vec3 p, float h, float r1, float r2) {
    vec2 q = vec2(length(p.xz), p.y);
    vec2 k1 = vec2(r2, h);
    vec2 k2 = vec2(r2 - r1, 2.0 * h);
    vec2 ca = vec2(q.x - min(q.x, (q.y < 0.0) ? r1 : r2), abs(q.y) - h);
    vec2 cb = q - k1 + k2 * clamp(dot(k1 - q, k2) / max(1e-5, dot(k2, k2)), 0.0, 1.0);
    float s = (cb.x < 0.0 && ca.y < 0.0) ? -1.0 : 1.0;
    return s * sqrt(min(dot(ca, ca), dot(cb, cb)));
}

float sminF35(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// Returns vec2(signed_dist, mat_id): 0=stealth_RAM, 1=gold_ITO_canopy, 2=titanium_nozzle, 3=RCS_emissive, 4=gear_strut, 5=plasma_throat
vec2 mapF35X(vec3 q, float nozRad, float gearOn) {
    // Ship faces -Z; morphs dynamically across Gen 4 F-15EX -> Gen 6+ MiG-41 PAK DP!
    float hullLen = max(0.85, u_fleet_geom.x);
    float wSweep  = max(0.45, u_fleet_geom.y);
    float tailMd  = u_fleet_geom.z; // 0=single(F-16), 1=vertical twin(F-15), 2=canted twin(F-18/22/35/Su57/MiG41), 3=tailless(NGAD)
    float engSty  = max(1.0, u_fleet_geom.w); // 1=single, 2=twin round, 2.5=2D-TVC rect(F-22), 3=twin ramjet(MiG-41), 3.5=recessed(NGAD)
    float lerxVal = u_fleet_spec.w;
    bool isMig41  = (u_fleet_spec.x > 6.5);

    // Length-scaled local longitudinal coordinate so MiG-41 stretches into a razor hypersonic dart!
    vec3 qn = vec3(q.x, q.y, q.z / hullLen);
    vec3 qs = vec3(abs(q.x), q.y, qn.z);

    // 1. Sculpted Multi-Generation Fuselage + Needle Radome + Supersonic Side Intakes / LERX
    float zNorm = clamp((qn.z + 1.78) / 2.95, 0.0, 1.0);
    float noseTaper = smoothstep(0.0, isMig41 ? 0.42 : 0.34, zNorm);
    float tailTaper = 1.0 - (engSty >= 1.75 ? 0.14 : 0.32) * smoothstep(0.72, 1.0, zNorm);
    float hullW = (0.026 + (engSty >= 1.75 ? 0.36 : 0.31) * noseTaper) * tailTaper;
    float hullH = (0.020 + (isMig41 ? 0.125 : 0.135) * noseTaper) * (1.0 - 0.24 * smoothstep(0.76, 1.0, zNorm));
    vec3 qHull = vec3(qs.x, q.y - 0.02 * sin(zNorm * 3.14159), qn.z + 0.28);
    float dBody = sdRoundBox(qHull, vec3(hullW, hullH, 1.44), 0.022);
    // Sharp stealth/hypersonic lateral chine cut
    float chinePlane = abs(q.y + 0.012) + qs.x * (isMig41 ? 0.22 : 0.28) - (hullH + 0.088 * noseTaper);
    dBody = max(dBody, chinePlane);

    // Side Supersonic Intakes / LERX Strakes (F-15/MiG-41 box ramps, F-18/Su-57 LERX, F-35 DSI cheeks)
    float dsiX = isMig41 ? 0.34 : (engSty >= 1.75 ? 0.30 : 0.26);
    vec3 qDsi = vec3(qs.x - dsiX, q.y + 0.016, qn.z + 0.26);
    float dDsi = sdRoundBox(qDsi, vec3(0.11 + 0.06 * lerxVal, 0.070, 0.46 + 0.24 * lerxVal), 0.018);
    dBody = sminF35(dBody, dDsi, 0.042);

    // 2. Generation-Specific Swept Main Wings (straight F/A-18E -> diamond F-22/NGAD -> 52-deg compound delta MiG-41!)
    float maxSpan = isMig41 ? 1.58 : (tailMd > 2.5 ? 1.66 : 1.52);
    float wSpan = clamp(qs.x / maxSpan, 0.0, 1.0);
    float wLeadZ = -0.58 - 0.16 * lerxVal + wSpan * wSweep;
    float wTrailZ = (tailMd > 2.5 ? 0.96 : (isMig41 ? 0.88 : 0.62)) - wSpan * (isMig41 ? -0.10 : 0.06);
    float wMidZ = 0.5 * (wLeadZ + wTrailZ);
    float wHalfZ = max(0.055, 0.5 * (wTrailZ - wLeadZ));
    float wThick = mix(isMig41 ? 0.036 : 0.046, 0.010, wSpan);
    vec3 qWing = vec3(qs.x - maxSpan * 0.5, q.y + 0.016 + 0.024 * wSpan, qn.z - wMidZ);
    float dWing = sdRoundBox(qWing, vec3(maxSpan * 0.5, wThick, wHalfZ), 0.008);
    dBody = sminF35(dBody, dWing, 0.032);

    // 3. Swept Horizontal Stabilators (omitted on Tailless Gen-6 F-47 NGAD!)
    if (tailMd < 2.5) {
        float tSpan = clamp((qs.x - 0.14) / 0.76, 0.0, 1.0);
        float tLeadZ = 0.74 + tSpan * (0.34 * wSweep);
        float tTrailZ = 1.18 - tSpan * 0.04;
        vec3 qStab = vec3(qs.x - 0.52, q.y + 0.012, qn.z - 0.5 * (tLeadZ + tTrailZ));
        float dStab = sdRoundBox(qStab, vec3(0.38, mix(0.022, 0.009, tSpan), max(0.04, 0.5 * (tTrailZ - tLeadZ))), 0.007);
        dBody = sminF35(dBody, dStab, 0.020);
    }

    // 4. Generation-Specific Vertical Stabilizers: Single (F-16V) / Vertical Twin (F-15EX) / Canted Twin / Tailless (NGAD)!
    if (tailMd < 0.5) {
        vec3 qFin = vec3(q.x, q.y - 0.28, qn.z - 0.86);
        float finH = clamp((qFin.y + 0.24) / 0.54, 0.0, 1.0);
        qFin.z -= finH * 0.30;
        float dFin = sdRoundBox(qFin, vec3(0.015, 0.27, mix(0.28, 0.10, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    } else if (tailMd < 1.5) {
        vec3 qFin = vec3(qs.x - 0.31, q.y - 0.25, qn.z - 0.88);
        float finH = clamp((qFin.y + 0.22) / 0.48, 0.0, 1.0);
        qFin.z -= finH * 0.20;
        float dFin = sdRoundBox(qFin, vec3(0.014, 0.25, mix(0.27, 0.12, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    } else if (tailMd < 2.5) {
        float finX = isMig41 ? 0.37 : (engSty >= 1.75 ? 0.31 : 0.27);
        vec3 qFin = vec3(qs.x - finX, q.y - 0.21, qn.z - 0.88);
        float cCant = isMig41 ? 0.906 : 0.883;
        float sCant = isMig41 ? 0.422 : 0.469;
        qFin.xy = mat2(cCant, -sCant, sCant, cCant) * qFin.xy;
        float finH = clamp((qFin.y + 0.20) / 0.44, 0.0, 1.0);
        qFin.z -= finH * (isMig41 ? 0.34 : 0.26);
        float dFin = sdRoundBox(qFin, vec3(0.014, isMig41 ? 0.24 : 0.22, mix(0.28, 0.10, finH)), 0.006);
        dBody = sminF35(dBody, dFin, 0.022);
    }

    vec2 best = vec2(dBody, 0.0);

    // 5. Generation-Specific Bubble / Armored Hypersonic Canopy (material 1)
    vec3 qCan = vec3(q.x / (isMig41 ? 0.165 : 0.185), (q.y - (isMig41 ? 0.105 : 0.125)) / (isMig41 ? 0.125 : 0.155), (qn.z + (isMig41 ? 0.72 : 0.62)) / (isMig41 ? 0.56 : 0.52));
    float dCan = (length(qCan) - 1.0) * 0.135;
    dCan = max(dCan, -(q.y - 0.045));
    if (dCan < best.x) {
        best = vec2(dCan, 1.0);
    }

    // 6. Generation-Specific Exhaust Nozzles: Single STOVL / Twin Round / Twin 2D-TVC / MiG-41 Twin Ramjet / NGAD Slit!
    float nozZBase = 1.04 * hullLen;
    if (engSty < 1.5) {
        vec3 qNoz = q - vec3(0.0, -0.02, nozZBase);
        float cn = cos(nozRad), sn = sin(nozRad);
        qNoz.yz = mat2(cn, -sn, sn, cn) * qNoz.yz;
        vec3 qCone = vec3(qNoz.x, qNoz.z - 0.16, qNoz.y);
        float dNozOuter = sdCappedConeY(qCone, 0.17, 0.158, 0.118);
        float dNozInner = sdCappedConeY(qCone - vec3(0.0, 0.04, 0.0), 0.16, 0.122, 0.092);
        float dNozShell = max(dNozOuter, -dNozInner);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = length(vec3(qCone.x, (qCone.y + 0.08) * 3.5, qCone.z)) - 0.105;
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else if (engSty < 2.75 && engSty > 2.25) {
        vec3 qNoz = vec3(qs.x - 0.20, q.y + 0.01, q.z - (nozZBase + 0.10));
        float dNozShell = sdRoundBox(qNoz, vec3(0.135, 0.078, 0.18), 0.015);
        float dNozHole  = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.06), vec3(0.105, 0.052, 0.16), 0.010);
        dNozShell = max(dNozShell, -dNozHole);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.02), vec3(0.095, 0.044, 0.04), 0.008);
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else if (engSty >= 3.25) {
        vec3 qNoz = vec3(qs.x - 0.22, q.y + 0.005, q.z - (nozZBase + 0.04));
        float dNozShell = sdRoundBox(qNoz, vec3(0.15, 0.052, 0.14), 0.012);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = sdRoundBox(qNoz - vec3(0.0, 0.0, 0.09), vec3(0.12, 0.028, 0.03), 0.006);
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    } else {
        float sepX = isMig41 ? 0.255 : 0.185;
        float radN = isMig41 ? 0.145 : 0.125;
        vec3 qNoz = vec3(qs.x - sepX, q.y + 0.015, q.z - nozZBase);
        vec3 qCone = vec3(qNoz.x, qNoz.z - (isMig41 ? 0.22 : 0.16), qNoz.y);
        float dNozOuter = sdCappedConeY(qCone, isMig41 ? 0.22 : 0.17, radN, radN * 0.78);
        float dNozInner = sdCappedConeY(qCone - vec3(0.0, 0.04, 0.0), isMig41 ? 0.20 : 0.16, radN * 0.76, radN * 0.62);
        float dNozShell = max(dNozOuter, -dNozInner);
        if (dNozShell < best.x) best = vec2(dNozShell, 2.0);
        float dThroat = length(vec3(qCone.x, (qCone.y + 0.08) * 3.5, qCone.z)) - radN * 0.70;
        if (dThroat < best.x) best = vec2(dThroat, 5.0);
    }

    // 7. Wingtip Plasma / RCS Vernier Nodes (material 3)
    vec3 qRcs = vec3(qs.x - (maxSpan - 0.02), q.y + 0.042, qn.z - (wMidZ + 0.12));
    float dRcs = length(qRcs) - 0.026;
    if (dRcs < best.x) {
        best = vec2(dRcs, 3.0);
    }

    // 8. Deployable Stealth Tricycle Landing Gear (material 4)
    if (gearOn > 0.5) {
        vec3 qNoseG = q - vec3(0.0, -0.24, -0.84 * hullLen);
        float dG1 = sdRoundBox(qNoseG, vec3(0.020, 0.13, 0.020), 0.007);
        float dPad1 = sdRoundBox(q - vec3(0.0, -0.37, -0.84 * hullLen), vec3(0.060, 0.016, 0.072), 0.005);
        vec3 qMainG = vec3(qs.x - 0.44, q.y + 0.24, q.z - 0.20);
        float dG2 = sdRoundBox(qMainG, vec3(0.024, 0.14, 0.024), 0.007);
        float dPad2 = sdRoundBox(vec3(qs.x - 0.44, q.y + 0.37, q.z - 0.20), vec3(0.082, 0.018, 0.092), 0.005);
        float dGear = min(min(dG1, dPad1), min(dG2, dPad2));
        if (dGear < best.x) {
            best = vec2(dGear, 4.0);
        }
    }

    return best;
}

vec3 calcF35XNormal(vec3 q, float nozRad, float gearOn) {
    vec2 e = vec2(0.0018, -0.0018);
    return normalize(
        e.xyy * mapF35X(q + e.xyy, nozRad, gearOn).x +
        e.yyx * mapF35X(q + e.yyx, nozRad, gearOn).x +
        e.yxy * mapF35X(q + e.yxy, nozRad, gearOn).x +
        e.xxx * mapF35X(q + e.xxx, nozRad, gearOn).x
    );
}

vec3 renderF35XAirframe(vec2 p, vec3 bgCol, vec3 sunDir, vec3 envTint, float simTime) {
    float chaseOn = u_f35_view.x;
    float thr = clamp(u_f35_view.y, 0.0, 1.0);
    float nozRad = radians(clamp(u_f35_view.z, 0.0, 90.0));
    float gearOn = u_f35_view.w;
    float pitchA = clamp(u_f35_att.x, -0.65, 0.65);
    float rollA  = clamp(u_f35_att.y, -0.95, 0.95);
    float gStr   = clamp(u_f35_att.w, 0.0, 1.0);

    // Inside-Canopy First-Person Visor Mode: sleek Obsidian Carbon canopy arch + customizable optical rim
    if (chaseOn < 0.5) {
        vec3 outC = bgCol;
        float canCode1P = (u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0;
        vec3 visorTint = (canCode1P < 0.5) ? vec3(0.42, 0.64, 0.98)
                       : ((canCode1P < 1.5) ? vec3(0.24, 0.30, 0.42)
                       : ((canCode1P < 2.5) ? vec3(0.28, 0.72, 1.00) : vec3(0.96, 0.42, 0.74)));
        // Subtle top stealth canopy bow arch + bottom instrument glare-shield silhouette
        float bowCurve = 0.90 - p.x * p.x * 0.18;
        float topRim = smoothstep(bowCurve - 0.012, bowCurve + 0.032, p.y);
        float botCoam = smoothstep(-0.82 - p.x * p.x * 0.07, -0.87 - p.x * p.x * 0.07, p.y);
        float bowMask = clamp(topRim + botCoam, 0.0, 1.0);
        // Ultra-subtle optical edge glint (Obsidian Studio Blue/Silver/Pink)
        float edgeGlow = smoothstep(0.72, 1.18, length(p * vec2(0.72, 1.0))) * 0.032;
        outC += visorTint * edgeGlow;
        // Thin Blue-to-Pink (or Russian PAK-DP Emerald-Cyan on MiG-41/Su-57) optical refraction bevel along canopy bow lip
        float rimLine = exp(-abs(p.y - bowCurve) * 140.0) + exp(-abs(p.y + 0.84 + p.x * p.x * 0.07) * 160.0);
        bool isRus1P = (u_fleet_spec.x > 4.5 && u_fleet_spec.x < 5.5) || (u_fleet_spec.x > 6.5);
        vec3 triadRim = isRus1P
            ? mix(vec3(0.14, 0.96, 0.58), vec3(0.22, 0.84, 1.00), clamp(p.x * 0.5 + 0.5, 0.0, 1.0))
            : mix(vec3(0.23, 0.51, 0.96), vec3(0.93, 0.28, 0.60), clamp(p.x * 0.5 + 0.5, 0.0, 1.0));
        // Deep Obsidian Carbon frame (#0B0B0D) matching nuclide-research.com
        vec3 frameCol = vec3(0.014, 0.015, 0.020) + triadRim * rimLine * 0.22;
        outC = mix(outC, frameCol, bowMask * 0.94);
        outC += triadRim * rimLine * 0.08 * (1.0 - bowMask);
        return outC;
    }
    // VTG v8.1: Skip slow SDF chase raymarch when OpenGL 4.6 hardware 3D CAD mesh pass is active!
    if (u_mesh_airframe > 0) {
        return bgCol;
    }

    // Elevated 3D Chase View Camera showcasing swept stealth planform, gold ITO canopy & sawtooth nozzle!
    vec3 rd = normalize(vec3(p, -1.62));
    float swayX = sin(simTime * 1.35) * 0.032 - rollA * 0.16;
    float swayY = cos(simTime * 1.75) * 0.020 + pitchA * 0.09 - gStr * 0.035;
    vec3 shipCenter = vec3(swayX, -0.78 + swayY, -4.35);

    // Transform ray into F-35X local body frame (elevated 14-deg dorsal chase angle!)
    vec3 roL = -shipCenter;
    vec3 rdL = rd;
    float cr = cos(rollA * 0.65), sr = sin(rollA * 0.65);
    float cp = cos(pitchA * 0.42 - 0.23), sp = sin(pitchA * 0.42 - 0.23);
    mat2 mRoll = mat2(cr, -sr, sr, cr);
    mat2 mPitch = mat2(cp, -sp, sp, cp);
    roL.xy = mRoll * roL.xy; rdL.xy = mRoll * rdL.xy;
    roL.yz = mPitch * roL.yz; rdL.yz = mPitch * rdL.yz;
    // Slight 3/4 dynamic angle so swept delta wings, gold canopy & twin canted tails read unmistakably!
    float cy3 = cos(0.085), sy3 = sin(0.085);
    mat2 mYaw = mat2(cy3, -sy3, sy3, cy3);
    roL.xz = mYaw * roL.xz; rdL.xz = mYaw * rdL.xz;

    vec3 col = bgCol;

    // 1. Tight Bounding-Sphere Check (r = 3.25 to frame elongated MiG-41 PAK DP dart cleanly!)
    float b = dot(roL, rdL);
    float c = dot(roL, roL) - 3.25 * 3.25;
    float disc = b * b - c;
    float hitT = 1e6;
    float matId = -1.0;

    if (disc > 0.0) {
        float sd = sqrt(disc);
        float t = max(0.05, -b - sd);
        float tMax = -b + sd;
        float prevT = t;
        for (int i = 0; i < 52; i++) {
            vec3 q = roL + rdL * t;
            vec2 res = mapF35X(q, nozRad, gearOn);
            if (res.x < 0.0014) {
                // Single bisection refinement step for razor-clean stealth wing & tail silhouettes
                float tMid = 0.5 * (prevT + t);
                vec2 rMid = mapF35X(roL + rdL * tMid, nozRad, gearOn);
                hitT = (rMid.x < 0.0014) ? tMid : t;
                matId = (rMid.x < 0.0014) ? rMid.y : res.y;
                break;
            }
            prevT = t;
            t += max(0.0012, res.x * 0.68);
            if (t > tMax) break;
        }
    }

    if (matId >= 0.0) {
        vec3 qHit = roL + rdL * hitT;
        vec3 n = calcF35XNormal(qHit, nozRad, gearOn);
        vec3 vDir = normalize(-rdL);
        vec3 lDir = normalize(sunDir);
        vec3 hDir = normalize(lDir + vDir);
        float ndl = max(dot(n, lDir), 0.0);
        float ndv = max(dot(n, vDir), 0.02);
        float ndh = max(dot(n, hDir), 0.0);
        float fres = pow(1.0 - ndv, 4.0);

        // Subtle stealth sawtooth panel line etching
        float panelLine = smoothstep(0.96, 0.99, abs(sin(qHit.z * 14.0)) * abs(sin(qHit.x * 16.0)));

        vec3 surf = vec3(0.0);
        bool useFleetCol = (u_fleet_exh.w > 0.5);
        vec3 customHull = useFleetCol ? u_fleet_hull.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.xyz : vec3(0.068, 0.080, 0.098));
        vec3 customExh  = useFleetCol ? u_fleet_exh.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85));
        float canCode   = useFleetCol ? u_fleet_hull.w : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0);
        float plasmaLv  = clamp(u_fleet_spec.z, 0.0, 1.0);
        bool isMig41Sh  = (u_fleet_spec.x > 6.5);
        if (matId < 0.5) {
            // Have-Glass V / Titanium-Ceramic Hypersonic Stealth PBR + Brushed Anisotropic Specular + Plasma-Stealth Sheath
            vec3 baseAlb = customHull * (1.0 - 0.22 * panelLine);
            float chineStripe = smoothstep(0.015, 0.0, abs(qHit.y + 0.015)) * 0.45;
            baseAlb = mix(baseAlb, customHull * 1.45 + vec3(0.06, 0.08, 0.11), chineStripe);
            vec3 iridF = F_Conductor(ndv, vec3(2.4, 2.5, 2.7), vec3(3.4, 3.6, 3.8));
            float spec = pow(ndh, 52.0) * 0.92;
            vec3 rimCol = mix(normalize(customExh + vec3(0.01)), envTint, 0.50);
            surf = baseAlb * (0.16 + 1.12 * ndl) + vec3(0.80, 0.88, 0.98) * spec * (0.30 + 0.70 * ndl) + iridF * 0.08;
            surf += rimCol * fres * 0.68 + envTint * (0.06 + 0.12 * max(0.0, -n.y));
            // MiG-41 PAK DP Active Plasma-Stealth Ion-Sheath & Hypersonic Bow-Shock Leading-Edge Thermal Glow!
            if (plasmaLv > 0.05) {
                float leadHeat = smoothstep(0.35, -1.85, qHit.z / max(0.9, u_fleet_geom.x)) * (0.35 + 0.65 * fres);
                float ionPulse = 0.78 + 0.22 * sin(qHit.z * 9.0 - simTime * 14.0);
                vec3 pCol = mix(vec3(0.28, 0.68, 2.35), vec3(1.85, 0.52, 1.35), clamp(leadHeat * 1.2, 0.0, 1.0));
                surf += pCol * leadHeat * plasmaLv * ionPulse * (isMig41Sh ? 1.18 : 0.72);
            }
            // Luminous futuristic stealth dorsal chine strips + Nuclide ||| dorsal optical triad formation slits
            float chineGlow = smoothstep(0.012, 0.0, abs(abs(qHit.x) - 0.22)) * smoothstep(0.016, 0.0, abs(qHit.y - 0.085)) * step(-0.75, qHit.z) * step(qHit.z, 0.70);
            surf += customExh * 0.45 * chineGlow * 0.95;
            float spineZ = step(0.18, qHit.z) * step(qHit.z, 0.86) * step(0.03, qHit.y) * smoothstep(0.20, 0.50, n.y);
            float slitB = smoothstep(0.022, 0.005, abs(qHit.x + 0.072)) * spineZ;
            float slitW = smoothstep(0.022, 0.005, abs(qHit.x)) * spineZ;
            float slitP = smoothstep(0.022, 0.005, abs(qHit.x - 0.072)) * spineZ;
            surf += (vec3(0.24, 0.62, 2.05) * slitB + vec3(0.95, 0.98, 1.0) * slitW + vec3(2.05, 0.34, 1.20) * slitP) * 1.28;
            // Wingtip nav strobes (port crimson, starboard emerald)
            float strobeP = exp(-dot(qHit - vec3(-1.42, -0.02, 0.44), qHit - vec3(-1.42, -0.02, 0.44)) * 240.0);
            float strobeS = exp(-dot(qHit - vec3( 1.42, -0.02, 0.44), qHit - vec3( 1.42, -0.02, 0.44)) * 240.0);
            surf += vec3(3.0, 0.20, 0.28) * strobeP + vec3(0.16, 3.0, 0.78) * strobeS;
        } else if (matId < 1.5) {
            // Customizable Reflective Stealth Bubble Canopy (0=Gold ITO, 1=Smoked Obsidian, 2=Sapphire Prism, 3=Rose Quartz)
            vec3 cTint = (canCode < 0.5) ? vec3(1.0, 0.82, 0.42)
                       : ((canCode < 1.5) ? vec3(0.24, 0.28, 0.36)
                       : ((canCode < 2.5) ? vec3(0.32, 0.72, 1.15) : vec3(1.05, 0.42, 0.78)));
            vec3 reflDir = reflect(-vDir, n);
            vec3 skyRefl = mix(envTint * 0.55, cTint, 0.48) * (0.4 + 0.6 * max(0.0, reflDir.y));
            float specG = pow(ndh, 140.0) * 3.4;
            surf = cTint * 0.06 + cTint * (0.35 + 0.65 * fres) * (skyRefl * 0.88 + cTint * 0.28) + mix(vec3(1.0), cTint, 0.4) * specG;
        } else if (matId < 2.5) {
            // Dark Charred Titanium-Inconel Sawtooth Vectoring Nozzle Shroud
            vec3 tiF = F_Conductor(ndv, vec3(2.74, 2.54, 2.27), vec3(3.81, 3.43, 3.04));
            float specT = pow(ndh, 64.0) * 1.1;
            float petal = 0.78 + 0.22 * sin(atan(qHit.y, qHit.x) * 14.0);
            surf = vec3(0.055, 0.062, 0.075) * petal * (0.25 + 0.85 * ndl) + tiF * (0.12 + specT * 0.35);
            surf += customExh * 0.42 * thr * smoothstep(1.12, 1.26, qHit.z) * 0.55;
        } else if (matId < 3.5) {
            // Glowing Wingtip RCS Plasma Vernier Nodes
            surf = customExh * (0.55 + 0.85 * thr + 0.75 * abs(rollA));
        } else if (matId < 4.5) {
            // Stealth Titanium Landing Gear Struts & Footpads
            surf = vec3(0.14, 0.16, 0.18) * (0.22 + 0.95 * ndl) + vec3(0.6, 0.7, 0.8) * pow(ndh, 48.0) * 0.55;
        } else {
            // Recessed Glowing Concentric F135-X Plasma Afterburner Flameholder Core
            float rCore = length(qHit.xy);
            float rings = 0.6 + 0.4 * cos(rCore * 48.0 - simTime * 18.0);
            surf = mix(customExh * 0.85, vec3(1.55, 1.75, 2.10), rings * 0.55) * (0.55 + 1.45 * thr);
        }
        col = surf;
    }

    // 2. Volumetric Mach-Diamond Afterburner / Pulse-Detonation Plumes (Single OR Twin Engines across all 8 generations!)
    vec3 exhPlume = (u_fleet_exh.w > 0.5) ? u_fleet_exh.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85));
    float fLenP = max(0.85, u_fleet_geom.x);
    float engStyP = max(1.0, u_fleet_geom.w);
    bool isTwinP = (engStyP >= 1.75);
    bool isMig41P = (u_fleet_spec.x > 6.5);
    float cnP = cos(isTwinP ? 0.0 : nozRad), snP = sin(isTwinP ? 0.0 : nozRad);
    vec3 plumeDir = normalize(vec3(0.0, -snP, cnP));
    float sepXP = isMig41P ? 0.255 : (engStyP > 2.25 ? 0.20 : 0.185);
    int nPlumes = isTwinP ? 2 : 1;
    float jetLen = (isMig41P ? 0.95 : 0.45) + (isMig41P ? 2.15 : 1.45) * thr;
    if (thr > 0.04) {
        for (int ej = 0; ej < 2; ej++) {
            if (ej >= nPlumes) break;
            float oxE = isTwinP ? ((ej == 0) ? -sepXP : sepXP) : 0.0;
            vec3 nozOrig = vec3(oxE, -0.01, 1.12 * fLenP);
            vec3 w0 = roL - nozOrig;
            float aP = dot(rdL, rdL);
            float bP = dot(rdL, plumeDir);
            float cP = dot(plumeDir, plumeDir);
            float dP = dot(rdL, w0);
            float eP = dot(plumeDir, w0);
            float denomP = max(1e-5, aP * cP - bP * bP);
            float tRayP = (bP * eP - cP * dP) / denomP;
            float sJetP = (aP * eP - bP * dP) / denomP;
            if (tRayP > 0.1 && tRayP < hitT && sJetP > 0.02 && sJetP < jetLen) {
                vec3 pRay = roL + rdL * tRayP;
                vec3 pAxis = nozOrig + plumeDir * sJetP;
                float rPerp = length(pRay - pAxis);
                float sNorm = sJetP / jetLen;
                float radJet = mix(isTwinP ? 0.092 : 0.105, isMig41P ? 0.27 : 0.22, sNorm);
                float machFreq = isMig41P ? 18.5 : 14.0;
                float machD = 0.65 + 0.58 * pow(max(0.0, cos(sJetP * machFreq - simTime * (isMig41P ? 42.0 : 28.0))), 3.0);
                float core = exp(-(rPerp * rPerp) / max(1e-4, radJet * radJet * 0.24)) * (1.0 - sNorm) * machD;
                float outer = exp(-(rPerp * rPerp) / max(1e-4, radJet * radJet * 0.95)) * pow(1.0 - sNorm, 1.4);
                vec3 jetCol = mix(exhPlume * 0.80, vec3(0.92, 0.96, 1.0), clamp(core, 0.0, 1.0));
                jetCol += exhPlume * 0.35 * core * thr;
                col += jetCol * (core * 1.95 + outer * 0.65) * thr;
            }
        }
    }

    // 2B. Dynamic Wingtip Aerodynamic / Hypersonic Plasma Vortex Condensation Trails (both tips!)
    float vortStr = clamp(abs(rollA) * 1.35 + max(0.0, thr - 0.42) * 0.75 + u_fleet_spec.z * 0.65, 0.0, 1.0);
    if (vortStr > 0.08) {
        float wTipX = isMig41P ? 1.54 : 1.48;
        for (int vt = 0; vt < 2; vt++) {
            float sxV = (vt == 0) ? -wTipX : wTipX;
            vec3 vOrig = vec3(sxV, -0.04, 0.48 * fLenP);
            vec3 vDir = vec3(0.0, 0.0, 1.0);
            vec3 wV = roL - vOrig;
            float bV = dot(rdL, vDir);
            float dV = dot(rdL, wV);
            float eV = dot(vDir, wV);
            float denV = max(1e-5, 1.0 - bV * bV);
            float tRayV = (bV * eV - dV) / denV;
            float sJetV = (eV - bV * dV) / denV;
            if (tRayV > 0.1 && tRayV < hitT && sJetV > 0.0 && sJetV < 2.25) {
                float rV = length((roL + rdL * tRayV) - (vOrig + vDir * sJetV));
                float vFade = exp(-sJetV * 1.15) * (0.75 + 0.25 * sin(sJetV * 11.0 - simTime * 22.0));
                float vGlow = exp(-(rV * rV) / (0.0012 + 0.0038 * sJetV)) * vFade;
                vec3 vCol = mix(vec3(0.84, 0.90, 1.0), exhPlume * 0.55, u_fleet_spec.z * 0.65);
                col += vCol * vGlow * vortStr * 0.52;
            }
        }
    }

    // 3. Forward Dorsal Lift-Fan Downward Plume during STOVL Hover (nozRad > 32 deg)
    float liftFanStr = smoothstep(0.55, 1.25, nozRad) * thr;
    if (liftFanStr > 0.04) {
        vec3 lfOrig = vec3(0.0, -0.10, -0.12);
        vec3 lfDir = vec3(0.0, -1.0, 0.0);
        vec3 wL = roL - lfOrig;
        float bL = dot(rdL, lfDir);
        float dL = dot(rdL, wL);
        float eL = dot(lfDir, wL);
        float denL = max(1e-5, 1.0 - bL * bL);
        float tRayL = (bL * eL - dL) / denL;
        float sJetL = (eL - bL * dL) / denL;
        if (tRayL > 0.1 && tRayL < hitT && sJetL > 0.0 && sJetL < 1.15) {
            float rL = length((roL + rdL * tRayL) - (lfOrig + lfDir * sJetL));
            float glowL = exp(-(rL * rL) / (0.018 + 0.032 * sJetL)) * (1.0 - sJetL / 1.15);
            col += vec3(0.32, 0.85, 1.45) * glowL * liftFanStr * 1.35;
        }
    }

    // 4. Live 3D Co-Pilot F-35X Wingman flying dynamic starboard-high echelon formation (clean sky gap, zero HUD overlap!)
    if (u_copilot.x > 0.5 && matId < 0.0) {
        vec3 wingAccent = u_copilot.yzw;
        vec3 wingCenter = vec3(
            shipCenter.x + 1.68 + sin(simTime * 0.88 + 1.2) * 0.12,
            shipCenter.y + 0.98 + cos(simTime * 1.12) * 0.07,
            shipCenter.z - 2.65
        );
        vec3 roW = -wingCenter;
        vec3 rdW = rd;
        float wr = rollA * 0.55 + sin(simTime * 0.72) * 0.12 - 0.10;
        float wp = pitchA * 0.35 - 0.18;
        float cwr = cos(wr), swr = sin(wr);
        float cwp = cos(wp), swp = sin(wp);
        mat2 mWR = mat2(cwr, -swr, swr, cwr);
        mat2 mWP = mat2(cwp, -swp, swp, cwp);
        roW.xy = mWR * roW.xy; rdW.xy = mWR * rdW.xy;
        roW.yz = mWP * roW.yz; rdW.yz = mWP * rdW.yz;
        float cwy = cos(-0.14), swy = sin(-0.14);
        mat2 mWY = mat2(cwy, -swy, swy, cwy);
        roW.xz = mWY * roW.xz; rdW.xz = mWY * rdW.xz;

        float bW = dot(roW, rdW);
        float cW = dot(roW, roW) - 2.45 * 2.45;
        float discW = bW * bW - cW;
        float wHitT = 1e6;
        float wMat = -1.0;
        if (discW > 0.0) {
            float sdW = sqrt(discW);
            float tW = max(0.1, -bW - sdW);
            float tMaxW = -bW + sdW;
            for (int iw = 0; iw < 30; iw++) {
                vec3 qW = roW + rdW * tW;
                vec2 resW = mapF35X(qW, nozRad * 0.85, gearOn);
                if (resW.x < 0.0045) {
                    wHitT = tW;
                    wMat = resW.y;
                    break;
                }
                tW += resW.x * 0.92;
                if (tW > tMaxW) break;
            }
        }
        if (wMat >= 0.0) {
            vec3 qWH = roW + rdW * wHitT;
            vec3 nW = calcF35XNormal(qWH, nozRad * 0.85, gearOn);
            float ndlW = max(dot(nW, normalize(sunDir)), 0.0);
            float ndvW = max(dot(nW, normalize(-rdW)), 0.02);
            float fresW = pow(1.0 - ndvW, 3.6);
            if (wMat < 0.5) {
                vec3 wSurf = vec3(0.08, 0.095, 0.12) * (0.16 + 1.05 * ndlW) + mix(wingAccent, envTint, 0.35) * fresW * 0.95;
                float wStripe = smoothstep(0.015, 0.0, abs(abs(qWH.x) - 0.22)) * step(-0.7, qWH.z) * step(qWH.z, 0.68);
                wSurf += wingAccent * wStripe * 1.45;
                col = wSurf;
            } else if (wMat < 1.5) {
                col = vec3(0.12, 0.10, 0.04) + vec3(1.0, 0.84, 0.42) * (0.35 + fresW * 1.1);
            } else if (wMat > 4.5 || abs(wMat - 3.0) < 0.5) {
                col = wingAccent * 2.4;
            } else {
                col = vec3(0.08, 0.09, 0.11) * (0.25 + 0.85 * ndlW) + wingAccent * fresW * 0.55;
            }
        }
        // Co-Pilot Wingman Plasma Exhaust Trail (signature accent-tinted Mach diamonds!)
        vec3 wNozO = vec3(0.0, -0.01, 1.12);
        vec3 wPlumeD = normalize(vec3(0.0, -sin(nozRad * 0.85), cos(nozRad * 0.85)));
        vec3 ww0 = roW - wNozO;
        float bwP = dot(rdW, wPlumeD);
        float dwP = dot(rdW, ww0);
        float ewP = dot(wPlumeD, ww0);
        float denWP = max(1e-5, 1.0 - bwP * bwP);
        float tRayW = (bwP * ewP - dwP) / denWP;
        float sJetW = (ewP - bwP * dwP) / denWP;
        float wLen = 0.55 + 1.25 * max(0.35, thr);
        if (tRayW > 0.1 && tRayW < wHitT && sJetW > 0.02 && sJetW < wLen) {
            float rWP = length((roW + rdW * tRayW) - (wNozO + wPlumeD * sJetW));
            float sNW = sJetW / wLen;
            float radW = mix(0.095, 0.22, sNW);
            float coreW = exp(-(rWP * rWP) / max(1e-4, radW * radW * 0.30)) * (1.0 - sNW);
            col += mix(wingAccent, vec3(0.92, 0.98, 1.0), clamp(coreW, 0.0, 1.0)) * coreW * 1.85;
        }
    }

    return col;
}

// ============================================================================
// Mode 9: General-Relativistic Schwarzschild/Kerr Black Hole & Singularity
// ============================================================================
float hashBH(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noiseBH(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hashBH(i);
    float b = hashBH(i + vec2(1.0, 0.0));
    float c = hashBH(i + vec2(0.0, 1.0));
    float d = hashBH(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbmBH(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 4; i++) {
        v += a * noiseBH(p);
        p = rot * p * 2.06;
        a *= 0.5;
    }
    return v;
}

float fbmBH3(vec2 p) {
    float v = 0.0, a = 0.5;
    mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
    for (int i = 0; i < 3; i++) {
        v += a * noiseBH(p);
        p = rot * p * 2.08;
        a *= 0.5;
    }
    return v;
}

// VTG v17.0: Kerr Quasinormal Mode (l=2, m=2) Stretched-Horizon Membrane Touch Ripples!
vec3 evalQnmHorizonRipple(vec2 p, float minR, float rCap, float touchI, float qPhase) {
    if (touchI <= 0.01) return vec3(0.0);
    float rad = length(p);
    float ang = atan(p.y, p.x);
    float dHor = max(0.0, minR - rCap);
    // Concentric damped l=2,m=2 gravitational-wave interference rings across the event horizon lip
    float env = exp(-dHor * 5.2) * smoothstep(0.02, 0.14, rad);
    float qWave = 0.5 + 0.5 * cos(rad * 34.0 - qPhase * 3.2 + 2.0 * ang);
    float qHarm = 0.5 + 0.5 * sin(rad * 56.0 - qPhase * 4.8 - 2.0 * ang);
    float caustic = pow(qWave, 5.0) * 0.72 + pow(qHarm, 7.0) * 0.45;
    vec3 colQ = mix(vec3(0.24, 0.58, 1.55), vec3(1.18, 0.42, 0.86), 0.5 + 0.5 * sin(ang * 2.0 - qPhase));
    return colQ * caustic * env * touchI * 0.92;
}

// VTG v17.0: Serene Kerr Ergosphere & Rankine Gentle Vortex Frame-Dragging Streamlines!
vec3 evalErgoVortexStreamlines(vec2 p, float aStar, float touchI, float tNow) {
    float rad = length(p);
    float ang = atan(p.y, p.x);
    float ergoBand = exp(-pow((rad - 0.58) * 2.6, 2.0)) * smoothstep(0.18, 0.34, rad);
    float swirl = ang - (2.4 + 1.8 * aStar) * log(max(0.08, rad)) - tNow * (0.52 + 0.42 * aStar);
    vec2 sc = vec2(cos(swirl), sin(swirl));
    float filA = fbmBH3(sc * 2.8 + vec2(rad * 3.4 - tNow * 0.18, 0.3));
    float filB = pow(max(0.0, 0.5 + 0.5 * sin(swirl * 5.0 + filA * 4.2)), 4.0);
    float ribbon = smoothstep(0.38, 0.88, filA) * filB;
    vec3 vCol = mix(vec3(0.22, 0.56, 1.38), vec3(1.16, 0.76, 0.44), clamp(0.5 + 0.5 * cos(swirl + 0.8), 0.0, 1.0));
    vCol = mix(vCol, vec3(0.96, 0.38, 0.72), 0.28 * touchI);
    return vCol * ribbon * ergoBand * (0.24 + 0.68 * touchI);
}

vec3 renderBlackHole(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float rObs = max(1.12, u_bh_params.x);
    float aStar = clamp(u_bh_params.y, 0.0, 0.999);
    float az = u_bh_params.z;
    float el = clamp(u_bh_params.w, -1.15, 1.15);
    float singDepth = clamp(u_bh_fx.x, 0.0, 1.0);
    float jetPwr = clamp(u_bh_fx.y, 0.0, 1.0);
    float rIsco = max(0.75, u_bh_fx.w);
    float rHor = 0.5 * (1.0 + sqrt(max(0.0, 1.0 - aStar * aStar)));
    float rCap = max(0.62, rHor * 0.98);

    // Camera orbiting black hole in Schwarzschild/Kerr coordinates (R_s = 1.0)
    vec3 ro = vec3(rObs * cos(el) * sin(az), rObs * sin(el), rObs * cos(el) * cos(az));
    vec3 fwd = normalize(-ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // INTERIOR SINGULARITY DIVE VISUALIZER (r < r_+: Interstellar Relativistic Kerr Caustic Throat!)
    if (singDepth > 0.01) {
        float ang = atan(p.y, p.x);
        float rad = length(p);
        float logR = log(max(0.025, rad));
        // Collapsing blueshifted external-universe Einstein sky portal
        float portalR = mix(0.54, 0.20, singDepth);
        float portalMask = smoothstep(portalR + 0.032, portalR - 0.016, rad);
        float einsteinRim1 = exp(-abs(rad - portalR) * 44.0) * (1.15 + 1.45 * singDepth);
        float einsteinRim2 = exp(-abs(rad - portalR * 1.075) * 68.0) * (0.55 + 0.75 * singDepth);

        // 100% SEAM-FREE periodic radial infalling caustic filaments (ZERO cartoon barber-pole rings!)
        float shearAng = ang + (0.85 + 1.65 * singDepth) * logR - u_time * 0.45;
        vec2 sc1 = vec2(cos(shearAng), sin(shearAng));
        vec2 sc2 = vec2(cos(ang * 2.0 - u_time * 0.30), sin(ang * 2.0 - u_time * 0.30));
        float fA = fbmBH(sc1 * 2.6 + vec2(logR * 0.9 - u_time * 1.35, 0.45));
        float fB = fbmBH(sc2 * 3.8 + vec2(logR * 1.6 - u_time * 1.90, -logR * 0.6));
        float radialRays = pow(max(0.0, 0.5 + 0.5 * sin(ang * 6.0 + fA * 4.2 - u_time * 0.8)), 3.2);
        float causticWeb = smoothstep(0.46, 0.86, fA * 0.58 + fB * 0.42);
        float streak = smoothstep(0.52, 0.92, fB) * (0.35 + 0.65 * radialRays) * smoothstep(portalR * 0.85, portalR + 0.45, rad);

        // Subtle Penrose curved geodesic hairlines (restrained museum optics, 0.11 opacity)
        float penPhi = smoothstep(0.985, 0.999, abs(cos(ang * 6.0 + logR * 1.2)));
        float penR   = smoothstep(0.985, 0.999, abs(sin(logR * 8.0 - u_time * 1.8)));

        // Deep cosmic obsidian Weyl abyss + Optical Triad (Blue / Silver / Pink) Hawking radiation shear
        vec3 portalSky = renderStars(normalize(rd + vec3(0.0, 0.18, 0.0))) * (1.55 + 1.25 * singDepth) + vec3(0.015, 0.032, 0.082);
        portalSky *= vec3(0.76, 0.92, 1.32);
        vec3 vortexCol = vec3(0.006, 0.008, 0.018);
        vortexCol += vec3(0.14, 0.36, 0.96) * causticWeb * (0.55 + 0.65 * exp(-rad * 1.2));
        vortexCol += vec3(0.92, 0.28, 0.62) * streak * (0.45 + 0.75 * singDepth) * exp(-rad * 0.75);
        vortexCol += vec3(0.84, 0.90, 1.00) * (penPhi + penR) * 0.11 * (1.0 - portalMask) * exp(-rad * 0.4);
        // Incandescent golden-white Kerr ring singularity core deep inside portal
        float ringSing = exp(-abs(rad - 0.072) * 52.0) * singDepth * 1.65;
        float coreSing = exp(-rad * rad * 44.0) * singDepth * 1.10;

        vec3 singCol = mix(vortexCol, portalSky, portalMask)
                     + vec3(0.42, 0.74, 1.48) * einsteinRim1
                     + vec3(0.96, 0.45, 0.74) * einsteinRim2
                     + vec3(1.18, 0.92, 0.74) * ringSing
                     + vec3(0.94, 0.97, 1.12) * coreSing;
        return renderF35XAirframe(p, singCol, normalize(vec3(0.2, 0.8, 0.4)), vec3(0.38, 0.62, 1.0), u_time);
    }

    // EXACT 3D CURVED-SPACETIME NULL-GEODESIC INTEGRATOR (d^2u/dphi^2 + u = 1.5*R_s*u^2 + Kerr spin)
    // Runtime-bounded step count prevents Mesa NIR unrolling while giving ultra-clean photon-ring convergence!
    vec3 pos = ro;
    vec3 vel = rd;
    vec3 hVec = cross(pos, vel);
    float h2 = dot(hVec, hVec);

    vec3 diskAccum = vec3(0.0);
    float trans = 1.0;
    bool captured = false;
    float rOuter = 6.6;
    float minR = 100.0;
    float rPhCrit = max(rCap * 1.44, 0.5 * (2.55 - 0.85 * aStar));
    int bhSteps = max(72, min(92, u_terrain_steps + 24));

    for (int i = 0; i < bhSteps; i++) {
        float r2 = dot(pos, pos);
        float r = sqrt(r2);
        minR = min(minR, r);

        if (r < rCap) {
            captured = true;
            break;
        }
        if (r > 24.0 && dot(pos, vel) > 0.0) {
            break;
        }

        // Smooth adaptive symplectic step: ultra-fine near photon sphere & ISCO, fast in exterior
        float dt = clamp(0.048 * r, 0.026, 0.44);
        vec3 prevPos = pos;

        // Exact Schwarzschild GR geodesic curvature + Kerr frame-dragging spin twist!
        float invR5 = 1.0 / max(1e-4, r2 * r2 * r);
        vec3 acc = -1.5 * h2 * pos * invR5;
        vec3 spinDrag = aStar * 0.44 * cross(vec3(0.0, 1.0, 0.0), vel) / max(0.35, r2 * r);
        vel = normalize(vel + (acc + spinDrag) * dt);
        pos += vel * dt;

        // Check equatorial accretion disk plane crossing (y_prev * y_curr <= 0)
        if (prevPos.y * pos.y <= 0.0 && abs(pos.y - prevPos.y) > 1e-6) {
            float fHit = clamp(abs(prevPos.y) / abs(pos.y - prevPos.y), 0.0, 1.0);
            vec3 pHit = mix(prevPos, pos, fHit);
            float rD = length(pHit.xz);
            if (rD >= rIsco * 0.86 && rD <= rOuter) {
                float phi = atan(pHit.z, pHit.x);
                // Differential Keplerian orbital shear Omega(r) ~ r^(-1.5)
                float omega = 1.65 / pow(max(0.5, rD), 1.35);
                float spiralPhi = phi - omega * u_time * 1.15 - 3.6 * log(rD);
                // 100% SEAM-FREE periodic 2D polar coordinates -> ZERO atan branch cut anywhere on disk!
                // Azimuthally sheared Keplerian fluid streaks (silky Interstellar flow, zero cross-hatch!)
                vec2 sDir = vec2(cos(spiralPhi), sin(spiralPhi));
                vec2 sDir2 = vec2(cos(spiralPhi - 1.2 * rD), sin(spiralPhi - 1.2 * rD));
                float n1 = fbmBH(sDir * (1.25 + rD * 0.34) + vec2(rD * 1.15, -u_time * 0.14));
                float n2 = fbmBH(sDir2 * (1.85 + rD * 0.52) - vec2(u_time * 0.22, rD * 1.55));
                float mriShear = 0.54 + 0.46 * sin(rD * 9.5 + n1 * 3.8 - spiralPhi);
                float fineFil = smoothstep(0.20, 0.86, n1 * 0.62 + n2 * 0.38);
                float darkLane = smoothstep(0.56, 0.90, abs(n2 - 0.48) * 2.0);

                // Radial Novikov-Thorne emissivity profile (blazing peak just outside ISCO, silky outer taper)
                float innerEdge = smoothstep(rIsco * 0.86, rIsco * 1.12, rD);
                float outerEdge = smoothstep(rOuter, rOuter * 0.38, rD);
                float radialEm = innerEdge * outerEdge * pow(max(0.75, rIsco / max(0.45, rD)), 1.48);

                // RELATIVISTIC DOPPLER BEAMING (g^4) & GRAVITATIONAL REDSHIFT!
                vec3 vDiskDir = normalize(vec3(-pHit.z, 0.0, pHit.x));
                float betaD = clamp(sqrt(0.5 / max(0.32, rD - 0.38 * aStar)), 0.0, 0.76);
                float gravRed = sqrt(max(0.06, 1.0 - rHor / max(rHor + 0.04, rD)));
                float doppler = sqrt(max(0.12, 1.0 - betaD * betaD)) / max(0.24, 1.0 - betaD * dot(vDiskDir, vel));
                float gRel = clamp(gravRed * doppler, 0.24, 2.28);
                float beam = clamp(pow(gRel, 3.85), 0.06, 7.2);

                // Planck Blackbody Relativistic Shift: blazing blue-white inner approaching -> gold -> molten crimson outer
                float hotFac = clamp((gRel - 0.58) * 0.88 + 0.42 * exp(-(rD - rIsco) * 0.55), 0.0, 1.0);
                vec3 coldCol = vec3(0.72, 0.14, 0.04) * mix(u_bh_disk_col, vec3(1.0, 0.45, 0.20), 0.5);
                vec3 midCol  = mix(u_bh_disk_col, vec3(1.18, 0.74, 0.34), 0.42) * 1.38;
                vec3 hotCol  = mix(vec3(1.15, 0.96, 0.78), vec3(0.72, 0.88, 1.25), smoothstep(0.68, 1.0, hotFac)) * 1.85;
                vec3 dCol = mix(coldCol, midCol, smoothstep(0.0, 0.52, hotFac));
                dCol = mix(dCol, hotCol, smoothstep(0.48, 1.0, hotFac));

                float density = radialEm * (0.28 + 0.92 * fineFil * mriShear) * (1.0 - 0.38 * darkLane);
                float alphaD = clamp(density * 0.96, 0.0, 0.95);
                diskAccum += trans * dCol * density * beam * 1.42;
                trans *= (1.0 - alphaD * 0.72);
                if (trans < 0.03) break;
            }
        }

        // Collimated Parabolic Blandford-Znajek Relativistic Polar Synchrotron Jets (M87*, Cygnus X-1, TON 618)
        if (jetPwr > 0.05 && abs(pos.y) > rCap * 0.95 && abs(pos.y) < 12.5) {
            float ay = abs(pos.y);
            float rJet = length(pos.xz);
            // Smooth parabolic magnetic collimation (ZERO lumpy beads!)
            float jetW = 0.046 * pow(1.0 + ay * 1.15, 0.72);
            if (rJet < jetW * 3.0) {
                float jPhi = atan(pos.z, pos.x);
                float sheath = 0.76 + 0.24 * sin(ay * 2.1 - u_time * 6.5 + jPhi * 2.0);
                float fineRib = 0.82 + 0.18 * cos(ay * 4.8 - u_time * 9.0 - jPhi * 3.0);
                float coreD = exp(-(rJet * rJet) / max(1e-4, jetW * jetW * 0.18));
                float haloD = exp(-(rJet * rJet) / max(1e-4, jetW * jetW * 1.15));
                float axial = smoothstep(rCap * 0.95, rCap * 1.85, ay) * exp(-ay * 0.19);
                vec3 jCol = mix(vec3(0.24, 0.56, 1.85), vec3(0.92, 0.96, 1.25), clamp(coreD * 1.15, 0.0, 1.0));
                jCol += vec3(0.68, 0.24, 1.05) * haloD * (1.0 - coreD) * 0.45;
                diskAccum += trans * jCol * (coreD * 1.35 + haloD * 0.42) * sheath * fineRib * axial * jetPwr * dt * 2.65;
            }
        }
    }

    // Gravitationally Lensed 4K Real Yale BSC5 Starfield (using exact bent null-geodesic ray!)
    vec3 col = diskAccum;
    if (!captured) {
        vec3 bgStars = renderStars(normalize(vel));
        // Clean Einstein-ring magnification right outside photon sphere without grey halo washout
        float einMag = 1.0 + 2.15 * exp(-pow(max(0.0, minR - rPhCrit) * 2.6, 2.0));
        col += trans * bgStars * einMag;
    }

    // Razor-Sharp Triple Photon-Sphere Critical Sub-Rings (n=1 golden hairline, n=2 Doppler curve, n=3 exponential caustic!)
    float dPh = abs(minR - rPhCrit);
    float phRing1 = exp(-dPh * 26.0) * (captured ? 0.55 : 1.08);
    float phRing2 = exp(-abs(minR - rPhCrit * 0.965) * 68.0) * (captured ? 0.35 : 0.98);
    float phRing3 = exp(-abs(minR - rPhCrit * 0.946) * 145.0) * (captured ? 0.28 : 0.86);
    float sideShift = clamp(-p.x * 0.8 + 0.5, 0.0, 1.0);
    vec3 phDisp = mix(vec3(0.68, 0.86, 1.28), vec3(1.22, 0.82, 0.58), sideShift);
    col += mix(u_bh_disk_col, vec3(1.0, 0.94, 0.80), 0.58) * phRing1 * 0.72;
    col += phDisp * phRing2 * 0.68;
    col += mix(vec3(0.55, 0.84, 1.48), vec3(1.24, 0.62, 0.94), sideShift) * phRing3 * 0.62;

    // Touch Event Horizon QNM (l=2,m=2) Membrane Ripples + Serene Ergosphere Frame-Dragging Streamlines!
    float touchI = clamp(u_bh_touch.x, 0.0, 1.0);
    float qPhase = u_bh_touch.y + u_time * 1.15;
    col += evalQnmHorizonRipple(p, minR, rCap, touchI, qPhase);
    col += evalErgoVortexStreamlines(p, aStar, max(touchI, 0.25 * clamp(u_bh_touch.z, 0.0, 1.0)), u_time);

    return renderF35XAirframe(p, col, normalize(vec3(-0.4, 0.5, 0.6)), mix(u_bh_disk_col * 0.95, vec3(0.52, 0.78, 1.35), 0.35 * touchI), u_time);
}

// ============================================================================
// Mode 10: Powered Planetary STOVL Landing (9 Solar Worlds + Mars Colony + TRAPPIST-1 e!)
// ============================================================================
float landingTerrainH(vec2 xz, float kind) {
    // Wide flat amphitheater plateau for Mars Jezero Aether City (kind==2) & TRAPPIST-1 e Observatory (kind==9)
    float rPad = length(xz);
    float innerR = (kind > 8.5) ? 74.0 : ((abs(kind - 2.0) < 0.5) ? 94.0 : 36.0);
    float outerR = (kind > 8.5) ? 156.0 : ((abs(kind - 2.0) < 0.5) ? 178.0 : 114.0);
    float padMask = smoothstep(innerR, outerR, rPad);
    if (padMask <= 0.001) return 0.0;
    vec2 sc = xz * 0.0022;
    float n1 = fbmBH3(sc * 1.8);
    float n2 = fbmBH3(sc * 5.2 + vec2(4.1, 2.3));
    float h = 0.0;
    if (kind > 8.5) {
        // TRAPPIST-1 e Antigravity Homeworld: obsidian coastal peninsula dropping into exact liquid twilight sea!
        float coast = smoothstep(95.0, 265.0, xz.y + 38.0 * sin(xz.x * 0.008));
        float ridge = (n1 * 90.0 + n2 * 24.0 - 26.0) * (1.0 - coast * 0.88) - coast * 18.0;
        return ridge * padMask;
    } else if (kind < 0.5) {
        h = (n1 * 135.0 + n2 * 32.0 - 48.0);
    } else if (abs(kind - 1.0) < 0.5 || abs(kind - 3.0) < 0.5 || abs(kind - 6.0) < 0.5) {
        float crat = smoothstep(0.18, 0.52, abs(sin(sc.x * 6.0 + n1 * 2.0) * cos(sc.y * 6.0 - n2 * 2.0)));
        h = (n1 * 95.0 + (1.0 - crat) * 32.0 - 42.0);
    } else if (abs(kind - 2.0) < 0.5) {
        // Mars Jezero Delta smooth sculpted mesas & canyon amphitheater cradling Jezero Aether City
        float strata = floor(n1 * 5.0) * 6.0 + fract(n1 * 5.0) * 6.0;
        h = (n1 * 105.0 + n2 * 22.0 + strata * 1.8 - 46.0);
    } else if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5) {
        float crack = abs(n2 - 0.5);
        h = (n1 * 38.0 - smoothstep(0.06, 0.0, crack) * 18.0);
    } else {
        h = (n1 * 120.0 + n2 * 28.0 - 52.0);
    }
    return h * padMask;
}

// Helper: Articulated 3D Futuristic EVA Explorer / Colony Citizen Figure (height ~2.4m scaled cleanly for promenade!)
float sdExplorerFigure(vec3 p, float walkPhase) {
    float swing = sin(walkPhase) * 0.28;
    float dTorso = sdCapsule(p, vec3(0.0, 1.35, 0.0), vec3(0.0, 2.55, 0.0), 0.42);
    float dHead  = length(p - vec3(0.0, 3.15, 0.0)) - 0.36;
    float dLegL  = sdCapsule(p, vec3(-0.22, 0.05,  swing), vec3(-0.20, 1.30, 0.0), 0.20);
    float dLegR  = sdCapsule(p, vec3( 0.22, 0.05, -swing), vec3( 0.20, 1.30, 0.0), 0.20);
    float dArmL  = sdCapsule(p, vec3(-0.48, 2.35, 0.0), vec3(-0.68, 1.55, -swing), 0.16);
    float dArmR  = sdCapsule(p, vec3( 0.48, 2.35, 0.0), vec3( 0.68, 1.55,  swing), 0.16);
    return min(min(min(dTorso, dHead), min(dLegL, dLegR)), min(dArmL, dArmR));
}

// 3D Analytic Alien-Tech Architecture for MARS COLONY ("Jezero Aether City" - Colonize The Starz!)
// Materials: 20=iridescent_pearl_spire, 21=crystal_biodome_forest, 22=blue_conduit, 23=pink_conduit,
//            24=gold_plasma_halo, 25=colony_citizen_eva, 26=maglev_pod_skimmer
vec2 mapMarsColony(vec3 q, float simTime) {
    // Fast single-sphere early-out skips 92% of pixels in 2 ALU ops!
    if (length(q - vec3(0.0, 28.0, 26.0)) > 175.0) return vec2(1e5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. THREE TRANSLUCENT CRYSTALLINE GEODESIC BIO-DOMES (Glowing Emerald Forests Visible Inside!)
    vec4 domes[3];
    domes[0] = vec4(-56.0, 0.0, 20.0, 26.0);  // Primary Jezero Emerald Biosphere
    domes[1] = vec4( 58.0, 0.0, 28.0, 21.0);  // East Botanical Arboretum
    domes[2] = vec4(-14.0, 0.0, 82.0, 24.0);  // North Hydroponic Conservatory
    for (int i = 0; i < 3; i++) {
        vec3 qd = q - domes[i].xyz;
        float rD = domes[i].w;
        float dShell = length(qd / vec3(1.0, 0.86, 1.0)) * 0.86 - rD * 0.86;
        dShell = max(dShell, -qd.y);
        // Sculpted obsidian collar ring around dome base
        float dCollar = sdTorus(qd - vec3(0.0, 1.4, 0.0), vec2(rD, 1.8));
        if (dShell < best.x) best = vec2(dShell, 21.0);
        if (dCollar < best.x) best = vec2(dCollar, 20.0);
    }

    // 2. THREE SOARING IRIDESCENT ALIEN-TECH CRYSTAL-PEARL SPIRES + LEVITATING PLASMA HALOS!
    vec4 spires[3];
    spires[0] = vec4( 52.0, 0.0, -20.0, 74.0);
    spires[1] = vec4(-74.0, 0.0, -16.0, 64.0);
    spires[2] = vec4( 26.0, 0.0,  86.0, 86.0);
    for (int j = 0; j < 3; j++) {
        vec3 qs = q - spires[j].xyz;
        float hS = spires[j].w;
        if (length(qs.xz) < 28.0 && qs.y > -4.0 && qs.y < hS + 16.0) {
            // Sleek twisting obsidian-titanium futuristic spire (Lipschitz-safe * 0.68 -> zero artifacts!)
            float yN = clamp(qs.y / hS, 0.0, 1.0);
            float tw = yN * 1.15 + float(j) * 0.9;
            vec3 qTw = qs;
            qTw.xz = rot2(tw) * qTw.xz;
            float wBase = mix(9.2, 1.5, pow(yN, 0.74));
            float dTower = sdRoundBox(qTw - vec3(0.0, hS * 0.5, 0.0), vec3(wBase, hS * 0.5, wBase * 0.80), 1.2) * 0.68;
            if (dTower < best.x) best = vec2(dTower, 20.0);

            // Levitating rotating alien-tech plasma halo rings floating freely around each spire!
            float haloY = hS * 0.62 + sin(simTime * 1.6 + float(j) * 2.1) * 1.8;
            vec3 qH = qs - vec3(0.0, haloY, 0.0);
            qH.xy = rot2(0.18 * sin(simTime + float(j))) * qH.xy;
            float dHalo = sdTorus(qH, vec2(wBase + 6.5, 0.85));
            if (dHalo < best.x) best = vec2(dHalo, (j == 1) ? 23.0 : 22.0);

            // Crown crystal beacon hovering above spire needle
            float dCrown = sdOctahedron(qs - vec3(0.0, hS + 4.5 + sin(simTime * 2.2 + float(j)) * 1.0, 0.0), 3.2);
            if (dCrown < best.x) best = vec2(dCrown, (j == 0) ? 24.0 : ((j == 1) ? 23.0 : 22.0));
        }
    }

    // 3. ELEVATED HARD-LIGHT MAGLEV TRANSIT ARCHWAY + ANIMATED LUMINOUS PODS!
    float arcZ = 18.0 + 10.0 * sin(q.x * 0.045);
    float arcY = 18.5 + 4.2 * cos(q.x * 0.055);
    if (abs(q.x) < 62.0 && abs(q.y - arcY) < 6.0 && abs(q.z - arcZ) < 6.0) {
        float dRail = length(vec2(q.y - arcY, q.z - arcZ)) - 0.55;
        if (dRail < best.x) best = vec2(dRail, 22.0);
        // 2 Animated sleek glowing maglev pods gliding opposite directions!
        float podX1 = mod(simTime * 24.0 + 60.0, 120.0) - 60.0;
        float podX2 = 60.0 - mod(simTime * 20.0 + 25.0, 120.0);
        vec3 p1 = vec3(podX1, 18.5 + 4.2 * cos(podX1 * 0.055) + 1.1, 18.0 + 10.0 * sin(podX1 * 0.045));
        vec3 p2 = vec3(podX2, 18.5 + 4.2 * cos(podX2 * 0.055) + 1.1, 18.0 + 10.0 * sin(podX2 * 0.045));
        float dPod = min(sdRoundBox(q - p1, vec3(3.4, 0.95, 1.1), 0.45), sdRoundBox(q - p2, vec3(3.4, 0.95, 1.1), 0.45));
        if (dPod < best.x) best = vec2(dPod, 26.0);
    }

    // 4. ANIMATED 3D COLONY CITIZENS & PAD MARSHAL walking along glowing promenades!
    if (q.y < 6.0 && length(q.xz) < 48.0) {
        float w1 = mod(simTime * 2.4, 24.0) - 12.0;
        float w2 = 12.0 - mod(simTime * 2.1 + 7.0, 24.0);
        vec3 cPos[4];
        cPos[0] = vec3(-24.0, 0.0, w1);              // Promenade citizen 1
        cPos[1] = vec3(-20.5, 0.0, w2);              // Promenade citizen 2
        cPos[2] = vec3( 22.0, 0.0, 10.0 + sin(simTime * 0.7) * 6.0);  // East promenade explorer
        cPos[3] = vec3( 15.5, 0.0, -24.0);           // Pad Alpha Marshal welcoming F-35X!
        for (int k = 0; k < 4; k++) {
            vec3 qc = q - cPos[k];
            if (dot(qc, qc) < 28.0) {
                float dFig = sdExplorerFigure(qc, simTime * 5.2 + float(k) * 1.9);
                if (dFig < best.x) best = vec2(dFig, 25.0);
            }
        }
    }

    // 5. HOVERING AUTONOMOUS ALIEN-TECH COLONY SKIMMERS drifting gracefully above the domes!
    for (int d = 0; d < 2; d++) {
        float angD = simTime * (0.42 + 0.14 * float(d)) + float(d) * 3.14;
        vec3 dPos = vec3(cos(angD) * 44.0, 38.0 + 5.0 * sin(simTime * 1.3 + float(d)), sin(angD) * 36.0 + 24.0);
        vec3 qdr = q - dPos;
        if (dot(qdr, qdr) < 42.0) {
            float dSk = length(qdr / vec3(2.8, 0.85, 1.8)) * 0.85 - 0.85;
            if (dSk < best.x) best = vec2(dSk, 26.0);
        }
    }

    return best;
}

// 3D Analytic SDF Architecture for Antigravity Twilight Observatory + Parked F-35X + EVA Host on TRAPPIST-1 e!
// Materials: 10=obsidian_tower, 11=smoked_glass, 12=blue_prism, 13=pink_prism, 14=white_beacon,
//            15=parked_f35x, 16=antigravity_eva_host, 17=twilight_skimmer
vec2 mapHomeObservatory(vec3 q, float simTime) {
    if (length(q - vec3(6.0, 22.0, 28.0)) > 145.0) return vec2(1e5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. Monumental Tapered Fluted Obsidian & Smoked-Glass Antigravity Observatory Spire at (+56, 0, 34)
    vec3 qt = q - vec3(56.0, 0.0, 34.0);
    if (length(qt) < 86.0) {
        // Stepped circular obsidian plinth + recessed perimeter collar
        float rXZ = length(qt.xz);
        float dPlinth = min(
            max(rXZ - 21.5, abs(qt.y - 2.4) - 2.4),
            max(rXZ - 16.2, abs(qt.y - 6.0) - 1.8)
        );
        // Tapered architectural obsidian core + 4 diagonal (45 deg) sweeping cantilevered buttress fins!
        float yN = clamp((qt.y - 6.0) / 34.0, 0.0, 1.0);
        float wCore = mix(12.2, 6.8, pow(yN, 0.76));
        float dCore = sdRoundBox(qt - vec3(0.0, 23.0, 0.0), vec3(wCore, 17.5, wCore), 1.4) * 0.80;
        vec2 diagXZ = rot2(0.785398) * qt.xz;
        vec3 qf = vec3(abs(diagXZ.x), qt.y, abs(diagXZ.y));
        float finT = mix(16.8, 9.8, pow(yN, 0.85));
        float dFinX = sdRoundBox(qf - vec3(finT * 0.74, 21.5, 0.0), vec3(finT * 0.30, 16.0, 1.5), 0.55) * 0.82;
        float dFinZ = sdRoundBox(qf - vec3(0.0, 21.5, finT * 0.74), vec3(1.5, 16.0, finT * 0.30), 0.55) * 0.82;
        // Cantilevered circular Obsidian Sky-Deck ring + sleek needle spire mast
        float dDeck = max(rXZ - 18.2, abs(qt.y - 40.2) - 1.6);
        float dMast = max(rXZ - mix(1.25, 0.38, clamp((qt.y - 49.0) / 24.0, 0.0, 1.0)), abs(qt.y - 61.0) - 12.0);
        float dObs = min(min(dPlinth, dCore), min(min(dFinX, dFinZ), min(dDeck, dMast)));
        if (dObs < best.x) best = vec2(dObs, 10.0);

        // Smoked-Glass Geodesic Observatory Dome nestled cleanly inside the circular Sky-Deck!
        float dDome = length((qt - vec3(0.0, 42.2, 0.0)) / vec3(12.2, 10.2, 12.2)) * 10.2 - 10.2;
        dDome = max(dDome, -(qt.y - 41.2));
        if (dDome < best.x) best = vec2(dDome, 11.0);

        // Dual counter-tilted Optical Triad Orbital Halo Rings (Sapphire Blue outer + Luminous Pink inner!)
        vec3 qH1 = qt - vec3(0.0, 46.5 + sin(simTime * 1.4) * 1.1, 0.0);
        qH1.xy = rot2(0.18 * sin(simTime * 0.8)) * qH1.xy;
        float dH1 = sdTorus(qH1, vec2(23.0, 0.80));
        vec3 qH2 = qt - vec3(0.0, 51.0 + cos(simTime * 1.1) * 0.9, 0.0);
        qH2.yz = rot2(-0.22 * cos(simTime * 0.65)) * qH2.yz;
        float dH2 = sdTorus(qH2, vec2(16.8, 0.58));
        if (dH1 < best.x) best = vec2(dH1, 12.0);
        if (dH2 < best.x) best = vec2(dH2, 13.0);

        // Proud Recessed Nuclide Research ||| Optical Tri-Color Prism Facade facing Pad Alpha (100% unobstructed!)
        float zFace = -(wCore + 1.48);
        float dBarB = sdRoundBox(qt - vec3(-3.4, 22.8, zFace), vec3(0.75, 11.6, 0.36), 0.18);
        float dBarW = sdRoundBox(qt - vec3( 0.0, 22.8, zFace), vec3(0.75, 12.2, 0.36), 0.18);
        float dBarP = sdRoundBox(qt - vec3( 3.4, 22.8, zFace), vec3(0.75, 11.6, 0.36), 0.18);
        float dTip  = sdOctahedron(qt - vec3(0.0, 76.2 + sin(simTime * 1.8) * 0.7, 0.0), 3.1);
        if (dBarB < best.x) best = vec2(dBarB, 12.0);
        if (dBarW < best.x) best = vec2(dBarW, 14.0);
        if (dBarP < best.x) best = vec2(dBarP, 13.0);
        if (dTip  < best.x) best = vec2(dTip,  14.0);
    }

    // 2. Parked Companion F-35X Void Lightning waiting on PAD BRAVO at (-46, 3.2, 22)!
    vec3 qp = q - vec3(-46.0, 3.2, 22.0);
    if (length(qp) < 24.0) {
        vec3 qs = qp / 8.0;
        float ca = cos(0.62), sa = sin(0.62);
        qs.xz = mat2(ca, -sa, sa, ca) * qs.xz;
        float dShip = mapF35X(qs, 0.0, 1.0).x * 8.0;
        if (dShip < best.x) best = vec2(dShip, 15.0);
    }

    // 3. Antigravity EVA Host standing beside Pad Bravo welcoming you home!
    vec3 qEva = q - vec3(-31.0, 0.0, 12.0);
    if (dot(qEva, qEva) < 26.0) {
        float dEva = sdExplorerFigure(qEva, simTime * 2.2);
        if (dEva < best.x) best = vec2(dEva, 16.0);
    }

    // 4. Luminous Twilight Ocean Skimmer gliding over the mirror twilight bay!
    vec3 skP = vec3(sin(simTime * 0.35) * 65.0, 16.0 + 2.5 * sin(simTime * 1.4), 105.0 + cos(simTime * 0.35) * 18.0);
    vec3 qSk = q - skP;
    if (dot(qSk, qSk) < 40.0) {
        float dSk = length(qSk / vec3(3.2, 0.8, 1.6)) * 0.8 - 0.8;
        if (dSk < best.x) best = vec2(dSk, 17.0);
    }
    return best;
}

vec3 renderPlanetaryLanding(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float kind = u_land_pos.w;
    float isHome = step(8.5, kind);
    float isMars = (abs(kind - 2.0) < 0.5) ? 1.0 : 0.0;
    float altM = max(2.0, u_land_pos.y);
    float hasAtmo = u_land_fx.x;
    float thr = clamp(u_land_fx.y, 0.0, 1.0);
    vec3 shipWorld = vec3(u_land_pos.x, altM, u_land_pos.z);

    // Balanced cinematic horizon camera framing the glowing LZ pad, Future Colony / Observatory AND majestic sky!
    vec3 padLook = (isHome > 0.5)
        ? vec3(8.0, 16.0, 48.0)
        : ((isMars > 0.5) ? vec3(0.0, 18.0, 34.0) : vec3(0.0, 8.0, 55.0));
    vec3 lookTarget = mix(padLook, shipWorld + vec3(0.0, -10.0, 165.0), smoothstep(140.0, 420.0, length(shipWorld.xz)));
    vec3 camOff = vec3(0.0, 13.0 + altM * 0.04, -38.0);
    vec3 ro = shipWorld + camOff;
    vec3 fwd = normalize(lookTarget - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);

    vec3 sunDir = (isHome > 0.5)
        ? normalize(vec3(0.18, 0.14, 0.97))   // Crimson ultra-cool dwarf TRAPPIST-1 low on permanent twilight horizon!
        : normalize(vec3(0.52, 0.32, 0.79));

    vec3 skyCol = vec3(0.0);
    if (isHome > 0.5) {
        // TRAPPIST-1 e Permanent Golden-Crimson-Indigo Twilight Terminator Sky + Dancing Aurora + Stars!
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.2);
        vec3 zenithH = vec3(0.022, 0.036, 0.118);
        vec3 midH    = vec3(0.28, 0.11, 0.25);
        vec3 horH    = vec3(0.96, 0.38, 0.22);
        skyCol = mix(zenithH, midH, smoothstep(0.55, 0.14, rd.y));
        skyCol = mix(skyCol, horH, horiz * (0.55 + 0.45 * max(dot(rd, sunDir), 0.0)));
        skyCol += renderStars(rd) * smoothstep(0.06, 0.45, rd.y) * 0.95;
        skyCol += renderAurora(rd, 1.05) * smoothstep(0.05, 0.38, rd.y);
        float sdDot = dot(rd, sunDir);
        float dwarfDisk = smoothstep(0.9968, 0.9985, sdDot);
        skyCol += vec3(4.2, 1.45, 0.65) * dwarfDisk + vec3(1.15, 0.34, 0.18) * pow(max(sdDot, 0.0), 14.0) * 0.95;
        // 3 Crisp Round Resonant Sibling Exoplanets (TRAPPIST-1 d, f, g) centered cleanly to prevent edge distortion!
        vec3 sibDirs[3];
        sibDirs[0] = normalize(vec3(-0.26, 0.24, 0.935));
        sibDirs[1] = normalize(vec3( 0.34, 0.27, 0.900));
        sibDirs[2] = normalize(vec3(-0.04, 0.34, 0.940));
        float sibRads[3]; sibRads[0] = 0.048; sibRads[1] = 0.036; sibRads[2] = 0.024;
        vec3 sibCols[3];
        sibCols[0] = vec3(0.45, 0.78, 1.0);
        sibCols[1] = vec3(0.95, 0.66, 0.48);
        sibCols[2] = vec3(0.76, 0.68, 0.98);
        for (int s = 0; s < 3; s++) {
            float angS = acos(clamp(dot(rd, sibDirs[s]), -1.0, 1.0));
            if (angS < sibRads[s]) {
                vec3 sR = normalize(cross(sibDirs[s], vec3(0.0, 1.0, 0.0)));
                vec3 sU = cross(sR, sibDirs[s]);
                vec2 sUv = vec2(dot(rd, sR), dot(rd, sU)) / sibRads[s];
                float sz = sqrt(max(0.0, 1.0 - dot(sUv, sUv)));
                vec3 sN = normalize(sR * sUv.x + sU * sUv.y - sibDirs[s] * sz);
                float litS = smoothstep(-0.06, 0.48, dot(sN, sunDir));
                float rimS = pow(1.0 - max(dot(sN, -rd), 0.0), 3.0);
                skyCol = mix(skyCol, sibCols[s] * (0.08 + 1.25 * litS) + vec3(0.65, 0.88, 1.0) * rimS * 0.55, 0.94);
            }
        }
    } else if (hasAtmo > 0.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.4);
        vec3 zenC = (isMars > 0.5) ? vec3(0.14, 0.12, 0.22) : (u_land_sky * 0.32);
        vec3 horC = (isMars > 0.5) ? vec3(0.96, 0.52, 0.32) : (u_land_sky * 1.25);
        skyCol = mix(zenC, horC, horiz);
        float sunGlow = pow(max(dot(rd, sunDir), 0.0), 18.0) * 0.85 + pow(max(dot(rd, sunDir), 0.0), 420.0) * 6.0;
        skyCol += ((isMars > 0.5) ? vec3(0.82, 0.92, 1.15) : vec3(1.0, 0.90, 0.72)) * sunGlow;
        if (isMars > 0.5) {
            // Subtle high-altitude Martian zenith stars + tiny Phobos silhouette in golden-violet sky!
            skyCol += renderStars(rd) * smoothstep(0.14, 0.56, rd.y) * 0.65;
        }
    } else {
        skyCol = renderStars(rd);
        float sunDisk = smoothstep(0.9992, 0.99985, dot(rd, sunDir));
        skyCol += vec3(12.0, 11.2, 9.8) * sunDisk + vec3(1.0, 0.92, 0.78) * pow(max(dot(rd, sunDir), 0.0), 64.0) * 0.45;
    }

    // Majestic Parent Gas Giant hanging in the sky on Jovian (Io/Europa/Ganymede) & Saturnian (Titan/Enceladus) moons!
    if (isHome < 0.5 && (abs(kind - 4.0) < 0.5 || abs(kind - 5.0) < 0.5 || abs(kind - 6.0) < 0.5 || abs(kind - 7.0) < 0.5 || abs(kind - 8.0) < 0.5)) {
        vec3 giantDir = normalize(vec3(-0.28, 0.24, 0.93));
        float gAng = acos(clamp(dot(rd, giantDir), -1.0, 1.0));
        float gRad = (kind >= 6.5) ? 0.14 : 0.17;
        if (gAng < gRad) {
            vec3 gRight = normalize(cross(giantDir, vec3(0.0, 1.0, 0.0)));
            vec3 gUp = cross(gRight, giantDir);
            vec2 gUv = vec2(dot(rd, gRight), dot(rd, gUp)) / gRad;
            float gz = sqrt(max(0.0, 1.0 - dot(gUv, gUv)));
            vec3 gN = normalize(gRight * gUv.x + gUp * gUv.y - giantDir * gz);
            float gLit = smoothstep(-0.08, 0.45, dot(gN, sunDir));
            float bands = 0.5 + 0.5 * sin(gUv.y * 18.0 + sin(gUv.x * 4.0) * 0.4);
            vec3 gCol = (kind >= 6.5)
                ? mix(vec3(0.84, 0.76, 0.58), vec3(0.68, 0.60, 0.44), bands)
                : mix(vec3(0.82, 0.62, 0.44), vec3(0.55, 0.38, 0.28), bands);
            skyCol = mix(skyCol, gCol * (0.04 + 1.15 * gLit), (hasAtmo > 0.5) ? 0.42 : 0.96);
        }
        if (kind >= 6.5) {
            vec3 rTilt = normalize(vec3(0.28, 0.88, -0.38));
            float rPlane = abs(dot(rd - giantDir * dot(rd, giantDir), rTilt));
            if (gAng > gRad * 1.12 && gAng < gRad * 2.45 && rPlane < 0.022) {
                float rFade = smoothstep(0.022, 0.004, rPlane) * (0.65 + 0.35 * sin(gAng * 140.0));
                skyCol += vec3(0.86, 0.78, 0.62) * rFade * ((hasAtmo > 0.5) ? 0.22 : 0.68);
            }
        }
    }

    vec3 col = skyCol;
    float hitT = 4200.0;
    float archMat = -1.0;
    bool hitOcean = false;

    // Exact Analytic Liquid Ocean Intersection on TRAPPIST-1 e -> ZERO concentric raymarch bands!
    float tOcean = 1e6;
    if (isHome > 0.5 && rd.y < -0.002) {
        float tO = (-3.5 - ro.y) / rd.y;
        if (tO > 4.0 && tO < 4150.0) tOcean = tO;
    }

    // High-Precision Adaptive Raymarch (outer colony bounds cull + 2-step terrain bisection -> 2x FPS & 0 dune aliasing!)
    if (rd.y < 0.34) {
        float t = 4.0;
        float prevT = 4.0;
        int landSteps = max(56, min(72, u_terrain_steps + 12));
        for (int i = 0; i < landSteps; i++) {
            vec3 q = ro + rd * t;
            float h = landingTerrainH(q.xz, kind);
            float dTerrain = q.y - h;
            float d = dTerrain;
            float candMat = -1.0;
            bool nearArch = false;
            float rColXZ = length(q.xz);
            if (isHome > 0.5 && t < 950.0 && rColXZ < 175.0) {
                vec2 arch = mapHomeObservatory(q, u_time);
                if (arch.x < 12.0) nearArch = true;
                if (arch.x < d) {
                    d = arch.x;
                    candMat = arch.y;
                }
            } else if (isMars > 0.5 && t < 980.0 && rColXZ < 165.0) {
                vec2 colArch = mapMarsColony(q, u_time);
                if (colArch.x < 12.0) nearArch = true;
                if (colArch.x < d) {
                    d = colArch.x;
                    candMat = colArch.y;
                }
            }
            if (isHome > 0.5 && t > tOcean) {
                hitT = tOcean;
                hitOcean = true;
                break;
            }
            if (candMat >= 0.0 && d < 0.09) {
                hitT = max(4.0, t + d * 0.5);
                archMat = candMat;
                break;
            }
            if (candMat < 0.0 && dTerrain < 0.38) {
                // Two-step binary bisection between prevT and t -> razor-clean Mars & Moon crater horizons!
                float tLo = prevT, tHi = t;
                for (int bi = 0; bi < 2; bi++) {
                    float tMid = 0.5 * (tLo + tHi);
                    vec3 qM = ro + rd * tMid;
                    if (qM.y - landingTerrainH(qM.xz, kind) < 0.0) {
                        tHi = tMid;
                    } else {
                        tLo = tMid;
                    }
                }
                hitT = max(4.0, 0.5 * (tLo + tHi));
                archMat = -1.0;
                break;
            }
            prevT = t;
            float stepAmt = nearArch ? max(0.06, d * 0.62) : max(0.85, d * 0.66);
            t += stepAmt;
            if (t > 4200.0) break;
        }
        if (isHome > 0.5 && hitT >= 4150.0 && tOcean < 4150.0) {
            hitT = tOcean;
            hitOcean = true;
        }
    }

    vec3 skyBg = col;
    if (hitT < 4150.0) {
        vec3 pHit = ro + rd * hitT;
        if (archMat >= 19.5) {
            // SHADE PHOTOREALISTIC PBR MARS COLONY ("JEZERO AETHER CITY" - GGX + Architectural Glass + Contact AO!)
            vec2 eM = vec2(0.26, -0.26);
            vec3 nM = normalize(
                eM.xyy * mapMarsColony(pHit + eM.xyy, u_time).x +
                eM.yyx * mapMarsColony(pHit + eM.yyx, u_time).x +
                eM.yxy * mapMarsColony(pHit + eM.yxy, u_time).x +
                eM.xxx * mapMarsColony(pHit + eM.xxx, u_time).x
            );
            float ndlM = max(dot(nM, sunDir), 0.0);
            float ndvM = max(dot(nM, -rd), 0.02);
            vec3 hM = normalize(sunDir - rd);
            float ndhM = max(dot(nM, hM), 0.0);
            float fresM = 0.04 + 0.96 * pow(1.0 - ndvM, 4.2);
            float aoM = clamp(0.45 + 0.55 * clamp(mapMarsColony(pHit + nM * 2.2, u_time).x / 2.2, 0.0, 1.0), 0.30, 1.0);
            vec3 marsSkyAmb = mix(vec3(0.42, 0.24, 0.16), vec3(0.26, 0.30, 0.44), 0.5 + 0.5 * nM.y);
            if (archMat < 20.5) {
                // Brushed Satin Obsidian-Titanium & Ceramic Alabaster Architectural Spire (ZERO zebra stripes!)
                float grainM = fbmBH3(pHit.xz * 0.14 + vec2(0.0, pHit.y * 0.06));
                float roughM = mix(0.22, 0.46, grainM);
                float specM = D_GGX(ndhM, roughM) * V_SmithGGX_Hammon(ndvM, ndlM, roughM) * ndlM;
                float floorSlab = smoothstep(0.92, 0.985, abs(sin(pHit.y * 0.42))) * smoothstep(3.0, 10.0, pHit.y);
                float curtainWin = smoothstep(0.84, 0.97, sin(pHit.y * 0.42 + 0.5)) * smoothstep(0.25, 0.75, cos(atan(nM.z, nM.x) * 8.0)) * smoothstep(5.0, 12.0, pHit.y);
                vec3 matCol = mix(vec3(0.09, 0.10, 0.14), vec3(0.56, 0.59, 0.65), 0.28 + 0.26 * grainM);
                matCol = mix(matCol, vec3(0.18, 0.22, 0.28), floorSlab * 0.55);
                vec3 envRefl = mix(vec3(0.68, 0.42, 0.30), vec3(0.32, 0.48, 0.78), smoothstep(-0.1, 0.6, reflect(rd, nM).y));
                col = matCol * (marsSkyAmb * 0.65 + vec3(1.22, 0.96, 0.78) * ndlM) * aoM
                    + vec3(1.05, 0.92, 0.80) * specM * 0.85
                    + envRefl * fresM * 0.65
                    + vec3(1.38, 0.96, 0.52) * curtainWin * 0.58;
            } else if (archMat < 21.5) {
                // CRYSTAL GEODESIC BIO-DOME: Thin Brushed-Titanium Hex Lattice + Refractive Glass + 3D Emerald Canopy!
                vec3 dDir = normalize(nM);
                float uHex = atan(dDir.z, dDir.x) * 4.5;
                float vHex = asin(clamp(dDir.y, -1.0, 1.0)) * 5.2;
                float g1 = abs(fract(uHex) - 0.5);
                float g2 = abs(fract(vHex + uHex * 0.5) - 0.5);
                float g3 = abs(fract(vHex - uHex * 0.5) - 0.5);
                float rib = smoothstep(0.042, 0.012, min(min(g1, g2), g3));
                float treeA = fbmBH3(pHit.xz * 0.14 + vec2(1.3, 2.1));
                float treeB = fbmBH3(pHit.xz * 0.34 - vec2(pHit.y * 0.04, 0.8));
                vec3 canopy = mix(vec3(0.03, 0.20, 0.09), vec3(0.16, 0.62, 0.28), smoothstep(0.26, 0.78, treeA * 0.65 + treeB * 0.35));
                vec3 warmShaft = vec3(0.55, 0.82, 0.42) * smoothstep(0.58, 0.88, treeA) * (0.45 + 0.55 * ndlM);
                vec3 pond = vec3(0.08, 0.48, 0.66) * smoothstep(0.76, 0.90, fbmBH3(pHit.xz * 0.09));
                vec3 interior = (canopy + warmShaft * 0.42 + pond) * (0.55 + 0.65 * smoothstep(0.0, 16.0, pHit.y));
                vec3 reflDome = mix(vec3(0.84, 0.50, 0.34), vec3(0.38, 0.66, 1.05), smoothstep(0.0, 0.7, reflect(rd, nM).y));
                float specD = D_GGX(ndhM, 0.08) * V_SmithGGX_Hammon(ndvM, ndlM, 0.08) * ndlM;
                vec3 glassCol = mix(interior, reflDome, clamp(0.12 + 0.78 * fresM, 0.0, 0.88)) + vec3(1.4, 1.15, 0.92) * specD * 0.55;
                vec3 strutCol = vec3(0.56, 0.62, 0.70) * (0.35 + 0.95 * ndlM) + vec3(1.0, 0.92, 0.82) * specD * 0.4;
                col = mix(glassCol, strutCol, rib * 0.82) * aoM;
            } else if (archMat < 22.5) {
                col = vec3(0.18, 0.96, 2.35) + vec3(0.6, 0.9, 1.0) * fresM;
            } else if (archMat < 23.5) {
                col = vec3(2.25, 0.32, 1.28) + vec3(1.0, 0.6, 0.85) * fresM;
            } else if (archMat < 24.5) {
                col = vec3(2.15, 1.85, 1.05) + vec3(1.0, 0.95, 0.8) * fresM;
            } else if (archMat < 25.5) {
                float visor = smoothstep(2.85, 3.15, pHit.y);
                vec3 suitM = vec3(0.76, 0.80, 0.86) * (0.32 + 1.05 * ndlM) * aoM + vec3(1.0, 0.95, 0.9) * pow(ndhM, 64.0) * 0.45;
                col = mix(suitM, vec3(0.28, 1.55, 2.15) + vec3(0.8, 0.95, 1.0) * fresM, visor);
            } else {
                col = vec3(0.45, 1.35, 2.25) + vec3(1.35, 0.52, 1.22) * fresM;
            }
            float fogM = 1.0 - exp(-hitT * 0.00028);
            col = mix(col, vec3(0.78, 0.45, 0.31), clamp(fogM, 0.0, 0.62));
        } else if (archMat >= 9.5) {
            // SHADE PHOTOREALISTIC ANTIGRAVITY TWILIGHT OBSERVATORY + PARKED F-35X + ANTIGRAVITY EVA HOST!
            vec2 eA = vec2(0.26, -0.26);
            vec3 nA = normalize(
                eA.xyy * mapHomeObservatory(pHit + eA.xyy, u_time).x +
                eA.yyx * mapHomeObservatory(pHit + eA.yyx, u_time).x +
                eA.yxy * mapHomeObservatory(pHit + eA.yxy, u_time).x +
                eA.xxx * mapHomeObservatory(pHit + eA.xxx, u_time).x
            );
            float ndlA = max(dot(nA, sunDir), 0.0);
            float ndvA = max(dot(nA, -rd), 0.02);
            vec3 hA = normalize(sunDir - rd);
            float ndhA = max(dot(nA, hA), 0.0);
            float fresA = 0.04 + 0.96 * pow(1.0 - ndvA, 4.2);
            float aoA = clamp(0.42 + 0.58 * clamp(mapHomeObservatory(pHit + nA * 2.0, u_time).x / 2.0, 0.0, 1.0), 0.28, 1.0);
            vec3 reflObs = mix(vec3(0.12, 0.14, 0.28), vec3(0.95, 0.44, 0.28), pow(max(dot(reflect(rd, nA), sunDir), 0.0), 3.0));
            if (archMat < 10.5) {
                // Brushed Dark Volcanic-Obsidian Architectural Monolith with Delicate Warm Glass Slits (ZERO zebra stripes!)
                float stoneG = fbmBH3(pHit.xz * 0.16 + vec2(0.0, pHit.y * 0.08));
                float roughO = mix(0.18, 0.42, stoneG);
                float specO = D_GGX(ndhA, roughO) * V_SmithGGX_Hammon(ndvA, ndlA, roughO) * ndlA;
                float slitWin = smoothstep(0.94, 0.992, sin(pHit.y * 0.48)) * step(8.0, pHit.y) * step(pHit.y, 36.0);
                float seam = smoothstep(0.96, 0.995, abs(sin(pHit.y * 0.24)));
                vec3 obsBase = mix(vec3(0.045, 0.056, 0.082), vec3(0.11, 0.13, 0.17), stoneG) * (1.0 - 0.35 * seam);
                col = obsBase * (vec3(0.24, 0.20, 0.34) + vec3(1.25, 0.72, 0.48) * ndlA) * aoA
                    + vec3(1.15, 0.78, 0.55) * specO * 0.85
                    + reflObs * fresA * 0.72
                    + vec3(1.35, 0.86, 0.45) * slitWin * 0.78;
            } else if (archMat < 11.5) {
                // Deep Smoked-Glass Observatory Dome with Crisp Sunset & Aurora Reflections!
                float specD = D_GGX(ndhA, 0.07) * V_SmithGGX_Hammon(ndvA, ndlA, 0.07) * ndlA;
                col = mix(vec3(0.03, 0.08, 0.15), reflObs + vec3(0.16, 0.65, 0.85) * 0.45, clamp(0.18 + 0.82 * fresA, 0.0, 0.94))
                    + vec3(1.6, 0.92, 0.54) * specD * 0.75;
            } else if (archMat < 12.5) {
                col = vec3(0.18, 0.72, 2.55) + vec3(0.55, 0.88, 1.0) * fresA;
            } else if (archMat < 13.5) {
                col = vec3(2.45, 0.30, 1.25) + vec3(1.0, 0.65, 0.85) * fresA;
            } else if (archMat < 14.5) {
                col = vec3(1.95, 2.15, 2.45);
            } else if (archMat < 15.5) {
                // Parked Companion F-35X Void Lightning on Pad Bravo (Matte Stealth RAM Sheen!)
                float specS = D_GGX(ndhA, 0.24) * V_SmithGGX_Hammon(ndvA, ndlA, 0.24) * ndlA;
                col = vec3(0.085, 0.098, 0.125) * (0.28 + 1.08 * ndlA) * aoA + vec3(0.95, 0.88, 0.82) * specS * 0.75 + reflObs * fresA * 0.55;
                col += vec3(0.18, 2.0, 1.15) * exp(-length(pHit - vec3(-46.0, 5.5, 22.0)) * 0.35) * (0.65 + 0.35 * sin(u_time * 5.0));
            } else if (archMat < 16.5) {
                float visorE = smoothstep(2.80, 3.15, pHit.y);
                vec3 evaC = vec3(0.76, 0.82, 0.90) * (0.35 + 1.05 * ndlA) * aoA + reflObs * fresA * 0.45;
                col = mix(evaC, vec3(0.32, 1.65, 2.35), visorE);
            } else {
                col = vec3(0.38, 1.35, 2.25) + vec3(1.35, 0.42, 1.05) * fresA;
            }
        } else if (hitOcean) {
            // EXACT ANALYTIC MIRROR-CALM TRAPPIST-1 e TWILIGHT OCEAN (distance-filtered anti-aliased ripples, ZERO moire!)
            float waveFade = exp(-hitT * 0.0024);
            vec2 wp = pHit.xz * 0.09;
            float w1 = sin(wp.x * 1.3 + u_time * 1.2) * cos(wp.y * 1.1 - u_time * 0.85);
            float w2 = sin(wp.x * 2.4 - wp.y * 1.9 + u_time * 1.7);
            vec3 wN = normalize(vec3((w1 * 0.020 + w2 * 0.009) * waveFade, 1.0, (w2 * 0.016 - w1 * 0.011) * waveFade));
            vec3 rW = reflect(rd, wN);
            float ndvW = max(dot(wN, -rd), 0.01);
            float fresW = 0.05 + 0.95 * pow(1.0 - ndvW, 4.0);
            vec3 reflSky = mix(vec3(0.04, 0.14, 0.36), vec3(1.12, 0.44, 0.28), pow(max(dot(rW, sunDir), 0.0), 3.8));
            reflSky += vec3(0.16, 0.78, 0.64) * (0.24 + 0.16 * waveFade * sin(pHit.x * 0.012 + u_time * 0.7));
            float sunGlint = pow(max(dot(rW, sunDir), 0.0), 96.0) * 3.4 + pow(max(dot(rW, sunDir), 0.0), 16.0) * 0.38;
            vec3 surf = mix(vec3(0.014, 0.058, 0.155), reflSky, fresW) + vec3(1.48, 0.60, 0.34) * sunGlint;
            float fogO = 1.0 - exp(-hitT * 0.00042);
            vec3 oceanFog = mix(surf, vec3(0.56, 0.28, 0.28), clamp(fogO, 0.0, 0.80));
            col = mix(oceanFog, skyBg, smoothstep(2150.0, 4080.0, hitT));
        } else {
            float eps = max(1.0, hitT * 0.0026);
            vec3 n = normalize(vec3(
                landingTerrainH(pHit.xz - vec2(eps, 0.0), kind) - landingTerrainH(pHit.xz + vec2(eps, 0.0), kind),
                2.0 * eps,
                landingTerrainH(pHit.xz - vec2(0.0, eps), kind) - landingTerrainH(pHit.xz + vec2(0.0, eps), kind)
            ));
            // Crisp multi-octave geological micro-relief normal perturbation (basalt crags / Martian wind strata!)
            float micro = fbmBH3(pHit.xz * 0.085);
            float microFine = fbmBH3(pHit.xz * 0.34 + vec2(pHit.y * 0.14, 2.7));
            float mFade = exp(-hitT * 0.0016);
            float gDx = fbmBH3((pHit.xz + vec2(0.45, 0.0)) * 0.24) - fbmBH3((pHit.xz - vec2(0.45, 0.0)) * 0.24);
            float gDz = fbmBH3((pHit.xz + vec2(0.0, 0.45)) * 0.24) - fbmBH3((pHit.xz - vec2(0.0, 0.45)) * 0.24);
            n = normalize(n + vec3(gDx, 0.0, gDz) * (0.48 * mFade));
            float ndl = max(dot(n, sunDir), 0.0);
            float ndvT = max(dot(n, -rd), 0.02);
            vec3 hVT = normalize(sunDir - rd);
            float ndhT = max(dot(n, hVT), 0.0);
            float strata = 0.88 + 0.12 * sin(pHit.y * 0.55 + micro * 3.2);
            vec3 alb = u_land_gnd * (0.64 + 0.42 * micro + 0.18 * microFine) * strata;
            vec3 surf = vec3(0.0);

            if (isHome > 0.5) {
                // Dark volcanic obsidian coastal basalt + silver-frost mountain ridges
                float frost = smoothstep(9.0, 34.0, pHit.y) * smoothstep(0.40, 0.78, n.y);
                float wetShore = smoothstep(4.0, -3.2, pHit.y);
                vec3 basalt = mix(vec3(0.042, 0.048, 0.068), vec3(0.11, 0.13, 0.18), micro * 0.65 + microFine * 0.35);
                alb = mix(basalt, vec3(0.74, 0.82, 0.94), frost * 0.72);
                alb *= mix(1.0, 0.58, wetShore);
            } else if (abs(kind - 4.0) < 0.5) {
                float lava = smoothstep(0.68, 0.84, fbmBH3(pHit.xz * 0.025));
                alb = mix(alb, vec3(2.8, 0.65, 0.10), lava);
            } else if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5) {
                float lineae = smoothstep(0.04, 0.0, abs(fbmBH3(pHit.xz * 0.022) - 0.5));
                alb = mix(alb, vec3(0.32, 0.48, 0.72), lineae * 0.75);
            } else if (abs(kind - 7.0) < 0.5 && pHit.y < -6.0) {
                alb = vec3(0.05, 0.06, 0.08);
            }
            float roughT = (isHome > 0.5) ? mix(0.62, 0.16, smoothstep(4.0, -3.0, pHit.y)) : 0.80;
            float specFade = exp(-hitT * 0.0018);
            float specT = D_GGX(ndhT, roughT) * V_SmithGGX_Hammon(ndvT, ndl, roughT) * ndl * specFade;
            surf = alb * ((isHome > 0.5 ? 0.16 : 0.12) + 1.20 * ndl) + vec3(0.95, 0.82, 0.72) * specT * (isHome > 0.5 ? 0.75 : 0.22);
            if (isHome > 0.5) {
                surf += vec3(0.08, 0.18, 0.28) * max(0.0, n.y) * 0.20;
            }
            if (abs(kind - 5.0) < 0.5 || abs(kind - 8.0) < 0.5 || abs(kind - 7.0) < 0.5) {
                surf += vec3(0.75, 0.88, 1.0) * pow(ndhT, 48.0) * 0.42;
            }

            // Mars Jezero Aether City Glowing Illuminated Promenade Walkways & Plaza Ring!
            if (isMars > 0.5 && length(pHit.xz) < 96.0) {
                float rPl = length(pHit.xz);
                float prom = smoothstep(3.6, 0.8, abs(pHit.x + 22.0)) * step(-28.0, pHit.z) * step(pHit.z, 26.0);
                float prom2 = smoothstep(3.2, 0.8, abs(pHit.z - 22.0)) * step(-48.0, pHit.x) * step(pHit.x, 48.0);
                float ringPl = smoothstep(2.2, 0.0, abs(rPl - 56.0));
                float plaza = max(max(prom, prom2), ringPl);
                if (plaza > 0.02) {
                    vec3 tileCol = vec3(0.14, 0.16, 0.22) * (0.35 + 0.90 * ndl) + vec3(0.18, 0.95, 1.45) * smoothstep(0.4, 0.9, plaza) * 0.52;
                    surf = mix(surf, tileCol, clamp(plaza, 0.0, 0.92));
                }
            }

            // Glowing 3D Nuclide Optical Triad Landing Zone (PAD ALPHA at 0,0,0)
            float rPad = length(pHit.xz);
            if (rPad < 44.0) {
                vec3 padBase = vec3(0.04, 0.05, 0.08) * (0.30 + 0.85 * ndl);
                float outerRing = smoothstep(1.6, 0.0, abs(rPad - 34.0));
                float innerRing = smoothstep(1.1, 0.0, abs(rPad - 15.0));
                float crossX = smoothstep(0.9, 0.0, abs(pHit.x)) * step(rPad, 30.0);
                float crossZ = smoothstep(0.9, 0.0, abs(pHit.z)) * step(rPad, 30.0);
                float pulse = 0.76 + 0.24 * sin(u_time * 4.0);
                vec3 triadPad = mix(vec3(0.24, 0.62, 2.20), vec3(2.15, 0.36, 1.25), smoothstep(-32.0, 32.0, pHit.x));
                vec3 padGlow = triadPad * (outerRing + innerRing * 0.75) * pulse + vec3(0.85, 0.90, 1.0) * max(crossX, crossZ) * 0.48;
                float aPad = atan(pHit.z, pHit.x);
                float strobe = smoothstep(0.94, 0.995, cos(aPad * 12.0)) * smoothstep(2.2, 0.0, abs(rPad - 36.5));
                padGlow += vec3(2.1, 0.45, 1.25) * strobe * (0.6 + 0.4 * sin(u_time * 6.0));
                surf = mix(surf, padBase, smoothstep(42.0, 35.0, rPad)) + padGlow;
            }
            // Second Rendezvous Pad (PAD BRAVO at -46, +22 on TRAPPIST-1 e!)
            if (isHome > 0.5) {
                float rPadB = length(pHit.xz - vec2(-46.0, 22.0));
                if (rPadB < 26.0) {
                    vec3 pbBase = vec3(0.09, 0.11, 0.15) * (0.30 + 0.85 * ndl);
                    float bRing = smoothstep(1.6, 0.0, abs(rPadB - 20.0));
                    surf = mix(surf, pbBase, smoothstep(25.0, 20.5, rPadB)) + vec3(0.28, 0.88, 2.35) * bRing;
                }
            }

            // Expanding Ground-Effect Radial Dust / Cryo-Ice Vapor Ring directly beneath F-35X STOVL plume!
            float downWash = smoothstep(180.0, 2.0, altM) * thr;
            if (downWash > 0.02) {
                float rWash = length(pHit.xz - shipWorld.xz);
                float ringR = 8.0 + (1.0 - smoothstep(0.0, 80.0, altM)) * 18.0 + mod(u_time * 18.0, 14.0);
                float dustRing = exp(-abs(rWash - ringR) * 0.16) * (0.55 + 0.45 * fbmBH3(pHit.xz * 0.12 - u_time * 1.4));
                float hotCore = exp(-(rWash * rWash) / 72.0);
                surf += u_land_dust * dustRing * downWash * 0.95 + vec3(0.35, 0.88, 1.65) * hotCore * downWash * 1.45;
            }

            if (hasAtmo > 0.5) {
                float fog = 1.0 - exp(-hitT * ((abs(kind - 7.0) < 0.5) ? 0.00085 : (isHome > 0.5 ? 0.00038 : 0.00034)));
                vec3 fogC = (isHome > 0.5) ? vec3(0.40, 0.18, 0.26) : (u_land_sky * 0.88);
                surf = mix(surf, fogC, clamp(fog, 0.0, 0.84));
                surf = mix(surf, skyBg, smoothstep(2450.0, 4120.0, hitT));
            }
            col = surf;
        }
    }

    // 3D Floating Nuclide Optical Triad Highway-In-The-Sky (HITS) Glide-Slope Approach Hoops!
    for (int g = 1; g <= 4; g++) {
        float gz = -float(g) * 165.0;
        float gy = float(g) * 62.0;
        if (abs(rd.z) > 0.04) {
            float tG = (gz - ro.z) / rd.z;
            if (tG > 4.0 && tG < hitT) {
                vec3 pG = ro + rd * tG;
                vec2 qG = abs(vec2(pG.x, pG.y - gy)) - vec2(28.0, 14.0);
                float dBox = abs(length(max(qG, 0.0)) + min(max(qG.x, qG.y), 0.0) - 4.0);
                float hoop = exp(-dBox * 1.15) * exp(-tG * 0.0014);
                vec3 hoopCol = mix(vec3(0.24, 0.62, 2.05), vec3(2.05, 0.34, 1.20), clamp(pG.x / 56.0 + 0.5, 0.0, 1.0));
                col += hoopCol * hoop * 0.68;
            }
        }
    }

    return renderF35XAirframe(p, col, sunDir, mix(u_land_sky, u_land_dust, 0.45), u_time);
}

// ============================================================================
// Mode 12: Futuristic Alien-Tech Orbital Space Station ("Aetherion Ring")
// Strictly Lipschitz <= 1.0 Architectural SDF -> 0% pixel speckle + crisp GGX!
// ============================================================================
// Materials: 30=obsidian_titanium_hull, 31=crystal_biopark_ring_window,
//            32=sapphire_hardlight_bridge, 33=nuclide_pink_halo, 34=quantum_diamond_core, 35=traffic_shuttle
vec2 mapSpaceStation(vec3 q, float ringAng, float simTime) {
    float rWorld = length(q);
    if (rWorld > 98.0) return vec2(rWorld - 95.5, -1.0);
    vec2 best = vec2(1e5, -1.0);

    // 1. OUTER COUNTER-ROTATING HABITAT TORUS (R=52, r=5.0) - Strictly Lipschitz-Safe!
    vec3 qOut = q;
    qOut.xz = rot2(ringAng) * qOut.xz;
    float dOuter = sdTorus(qOut, vec2(52.0, 5.0));
    // Smooth Obsidian dorsal & ventral structural collar rings (exact analytic torus, Lipschitz = 1.0!)
    float dColTop = sdTorus(qOut - vec3(0.0,  4.4, 0.0), vec2(52.0, 1.35));
    float dColBot = sdTorus(qOut - vec3(0.0, -4.4, 0.0), vec2(52.0, 1.35));
    float dHab = min(dOuter, min(dColTop, dColBot));
    if (dHab < best.x) {
        float rOutXZ = length(qOut.xz);
        float winBand = step(abs(qOut.y), 2.35) * step(rOutXZ, 51.8);
        best = vec2(dHab, (winBand > 0.5) ? 31.0 : 30.0);
    }

    // Glowing Floating Nuclide Optical Containment Halo Rings above & below habitat ring (clean 1.05m width!)
    float dHaloTop = sdTorus(q - vec3(0.0,  8.0, 0.0), vec2(52.0, 1.02));
    float dHaloBot = sdTorus(q - vec3(0.0, -8.0, 0.0), vec2(52.0, 1.02));
    if (dHaloTop < best.x) best = vec2(dHaloTop, 32.0);
    if (dHaloBot < best.x) best = vec2(dHaloBot, 33.0);

    // 2. COUNTER-ROTATING TILTED CRYSTAL CONSERVATORY RING (R=29.5, tilted 15 deg!)
    vec3 qMid = q;
    qMid.xy = rot2(0.26) * qMid.xy;
    qMid.xz = rot2(-ringAng * 1.45) * qMid.xz;
    float dMid = sdTorus(qMid, vec2(29.5, 3.05));
    if (dMid < best.x) {
        float midWin = step(abs(qMid.y), 1.45);
        best = vec2(dMid, (midWin > 0.5) ? 31.0 : 30.0);
    }

    // 3. SIX RADIAL STRUCTURAL & HARD-LIGHT BRIDGES (Exact Lipschitz-Safe Bounding Distance!)
    float rSpoke = length(qOut.xz);
    float bSpoke = max(abs(qOut.y) - 2.2, max(7.5 - rSpoke, rSpoke - 50.0));
    if (bSpoke < best.x) {
        if (bSpoke < 1.2) {
            float aSpoke = mod(atan(qOut.z, qOut.x) + PI / 6.0, PI / 3.0) - PI / 6.0;
            vec3 qSp = vec3(rSpoke, qOut.y, rSpoke * sin(aSpoke));
            float dBridge = length(vec2(qSp.y, qSp.z)) - 1.08;
            if (dBridge < best.x) best = vec2(dBridge, (abs(qSp.y) < 0.52) ? 32.0 : 30.0);
        } else {
            best.x = min(best.x, bSpoke + 0.15);
        }
    }

    // 4. CENTRAL SCULPTED OBSIDIAN-TITANIUM QUANTUM SPIRE + LEVITATING DIAMOND CORE!
    float bSpire = length(q - vec3(0.0, 0.0, 0.0)) - 46.0;
    if (bSpire < best.x) {
        if (bSpire < 2.0) {
            // Smooth tapered obsidian monolith tower (0.72 Lipschitz scaling guarantees zero noise!)
            float yN = clamp(abs(q.y) / 36.0, 0.0, 1.0);
            float radSp = mix(10.2, 2.2, pow(yN, 0.72));
            float dSpire = sdRoundBox(q, vec3(radSp, 34.0, radSp), 1.8) * 0.72;
            // Carve recessed Hangar Bay-01 facing +Z toward incoming F-35X
            float dBayCut = sdRoundBox(q - vec3(0.0, 0.0, 9.2), vec3(5.8, 3.8, 5.2), 0.7);
            dSpire = max(dSpire, -dBayCut);
            if (dSpire < best.x) best = vec2(dSpire, 30.0);

            // Glowing Nuclide Pink Hangar Bay Docking Portal Frame
            float dBayRim = sdTorus(vec3(q.x, q.z - 10.6, q.y), vec2(5.4, 0.85));
            if (dBayRim < best.x) best = vec2(dBayRim, 33.0);

            // Levitating Rotating Quantum Diamond Core crowning top & bottom spires!
            vec3 qCryT = q - vec3(0.0,  39.5 + sin(simTime * 2.0) * 1.1, 0.0);
            vec3 qCryB = q - vec3(0.0, -39.5 - sin(simTime * 2.0) * 1.1, 0.0);
            qCryT.xz = rot2(simTime * 0.9) * qCryT.xz;
            qCryB.xz = rot2(-simTime * 0.9) * qCryB.xz;
            float dCry = min(sdOctahedron(qCryT, 5.8), sdOctahedron(qCryB, 4.4));
            if (dCry < best.x) best = vec2(dCry, 34.0);
        } else {
            best.x = min(best.x, bSpire + 0.25);
        }
    }

    // 5. FOUR SLEEK ORBITAL TRAFFIC SHUTTLES cruising luminous lanes around Aetherion Ring!
    for (int s = 0; s < 4; s++) {
        float angS = simTime * (0.28 + 0.06 * float(s)) * ((s % 2 == 0) ? 1.0 : -1.0) + float(s) * 1.57;
        float radS = 62.0 + float(s % 2) * 8.5;
        vec3 sPos = vec3(cos(angS) * radS, (float(s) - 1.5) * 6.5, sin(angS) * radS);
        vec3 qSh = q - sPos;
        float bSh = length(qSh) - 4.2;
        if (bSh < best.x) {
            if (bSh < 0.8) {
                float dSh = length(qSh / vec3(3.0, 1.0, 1.7)) * 1.0 - 1.0;
                if (dSh < best.x) best = vec2(dSh, 35.0);
            } else {
                best.x = min(best.x, bSh + 0.15);
            }
        }
    }

    return best;
}

vec3 renderSpaceStation(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float hostKind = u_stn_params.x;
    float distM = clamp(u_stn_params.y, 50.0, 260.0);
    float ringAng = u_stn_params.z;
    float az = u_stn_view.x;
    float el = clamp(u_stn_view.y, -0.65, 0.85);

    // Majestic approaching camera framing the entire triple-ring alien-tech megastructure + crisp planetary limb below!
    vec3 ro = vec3(distM * cos(el) * sin(az), distM * sin(el) + 14.0, distM * cos(el) * cos(az));
    vec3 lookAt = vec3(0.0, -2.0, 0.0);
    vec3 fwd = normalize(lookAt - ro);
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);
    vec3 sunDir = normalize(vec3(0.64, 0.44, 0.62));

    // 1. Deep 4K Real Yale BSC5 Starfield + Subtle Solar Corona
    vec3 col = renderStars(rd);
    float sunDot = max(dot(rd, sunDir), 0.0);
    col += vec3(1.15, 0.92, 0.68) * (pow(sunDot, 24.0) * 0.14 + pow(sunDot, 260.0) * 1.15 + smoothstep(0.9992, 0.99985, sunDot) * 5.0);

    // 2. Crisp IMAX-Grade Curved Sunlit Host Planet Below (Earth LEO / Mars Gateway / TRAPPIST-1 e!)
    vec3 planetC = vec3(0.0, -760.0, -160.0);
    float planetR = 705.0;
    vec3 ocP = ro - planetC;
    float bP = dot(ocP, rd);
    float cP = dot(ocP, ocP) - planetR * planetR;
    float discP = bP * bP - cP;
    float planetHitT = 1e6;
    if (discP > 0.0) {
        float tP = -bP - sqrt(discP);
        if (tP > 0.0) {
            planetHitT = tP;
            vec3 pHit = ro + rd * tP;
            vec3 nP = normalize(pHit - planetC);
            // Tilt planet axis 42 deg so lush equatorial continents & deep sapphire oceans appear instead of polar cap!
            vec3 nRot = vec3(nP.x, nP.y * 0.72 - nP.z * 0.69, nP.y * 0.69 + nP.z * 0.72);
            float ndlP = dot(nP, sunDir);
            float ndvP = max(dot(nP, -rd), 0.01);
            float fresP = pow(1.0 - ndvP, 3.8);
            vec2 pUv = vec2(atan(nRot.x, nRot.z) / (2.0 * PI) + 0.52 + u_time * 0.0015, 0.5 - asin(clamp(nRot.y, -1.0, 1.0)) / PI);
            if (hostKind < 0.5) {
                vec4 ear = textureLod(u_earth_tex, pUv, 0.0);
                float isLand = smoothstep(0.492, 0.512, ear.r);
                vec3 ocean = mix(vec3(0.006, 0.036, 0.145), vec3(0.018, 0.21, 0.39), smoothstep(0.47, 0.50, ear.r));
                vec3 land = mix(vec3(0.05, 0.21, 0.10), vec3(0.56, 0.44, 0.28), ear.b);
                vec3 alb = mix(ocean, land, isLand);
                float clA = textureLod(u_cloud_tex, pUv * vec2(3.2, 2.0) + vec2(u_time * 0.0018, 0.0), 0.0).g;
                float clB = fbmBH3(pUv * vec2(26.0, 14.0) + vec2(u_time * 0.004, 1.3));
                float cMask = smoothstep(0.50, 0.78, clA * 0.68 + clB * 0.32);
                vec3 hP = normalize(sunDir - rd);
                float oceanSpec = pow(max(dot(nP, hP), 0.0), 72.0) * (1.0 - isLand) * (1.0 - cMask) * 0.85;
                vec3 surf = alb * (max(ndlP, 0.0) * 1.42 + 0.022) + vec3(1.0, 0.92, 0.80) * oceanSpec;
                surf = mix(surf, vec3(1.14, 1.18, 1.24) * (max(ndlP, 0.0) + 0.03), cMask * 0.76);
                surf += vec3(1.9, 1.2, 0.45) * ear.a * smoothstep(0.08, -0.18, ndlP) * 1.65;
                // Orbital Polar Aurora Borealis / Australis ribbon shimmering over Earth's high-latitude limb!
                float aurLat = exp(-pow((abs(nRot.y) - 0.58) * 9.5, 2.0));
                float aurWave = 0.55 + 0.45 * sin(pUv.x * 36.0 + u_time * 0.95 + sin(pUv.y * 18.0) * 1.8);
                vec3 aurEarth = mix(vec3(0.14, 0.96, 0.64), vec3(0.92, 0.32, 0.68), smoothstep(0.45, 0.78, fresP));
                surf += aurEarth * aurLat * aurWave * (0.28 + 0.72 * fresP) * 0.72;
                surf += vec3(0.16, 0.64, 1.38) * fresP * (0.35 + 1.45 * max(ndlP + 0.25, 0.0));
                col = surf;
            } else if (hostKind < 1.5) {
                vec4 mr = textureLod(u_mars_tex, pUv, 0.0);
                vec3 alb = mix(vec3(0.24, 0.10, 0.07), vec3(0.84, 0.44, 0.22), mr.b);
                alb = mix(alb, vec3(0.95, 0.96, 1.0), smoothstep(0.18, 0.65, mr.a));
                col = alb * (max(ndlP, 0.0) * 1.45 + 0.02) + vec3(0.88, 0.48, 0.26) * fresP * 1.15;
            } else {
                float cont = fbmBH3(pUv * vec2(12.0, 6.0));
                vec3 alb = mix(vec3(0.03, 0.16, 0.34), vec3(0.14, 0.16, 0.22), smoothstep(0.48, 0.62, cont));
                col = alb * (max(ndlP, 0.0) * 1.25 + 0.05) + vec3(1.05, 0.42, 0.24) * fresP * 1.25 + vec3(0.16, 0.92, 0.72) * pow(fresP, 2.0) * 0.65;
            }
        }
    } else {
        float dClose = length(ocP - rd * bP);
        if (bP < 0.0 && dClose < planetR * 1.065) {
            float hAtmo = clamp((dClose - planetR) / (planetR * 0.065), 0.0, 1.0);
            vec3 limbC = (hostKind < 0.5) ? vec3(0.18, 0.66, 1.42) : ((hostKind < 1.5) ? vec3(0.92, 0.50, 0.28) : vec3(0.96, 0.42, 0.34));
            col += limbC * exp(-hAtmo * 5.2) * 1.28;
        }
    }

    // 3. ZERO-SPECKLE HIGH-PRECISION RAYMARCH OF ALIEN-TECH ORBITAL STATION ("AETHERION RING")!
    float bS = dot(ro, rd);
    float cS = dot(ro, ro) - 98.0 * 98.0;
    float discS = bS * bS - cS;
    float stnHitT = planetHitT;
    float stnMat = -1.0;

    if (discS > 0.0) {
        float sdS = sqrt(discS);
        float tS = max(1.0, -bS - sdS);
        float tMaxS = min(planetHitT, -bS + sdS);
        int stnSteps = max(72, min(96, u_terrain_steps + 28));
        for (int i = 0; i < stnSteps; i++) {
            vec3 q = ro + rd * tS;
            vec2 res = mapSpaceStation(q, ringAng, u_time);
            if (res.x < 0.055) {
                stnHitT = max(1.0, tS + res.x * 0.5);
                stnMat = res.y;
                break;
            }
            tS += max(0.06, res.x * 0.64);
            if (tS > tMaxS) break;
        }
    }

    if (stnMat >= 0.0) {
        vec3 pH = ro + rd * stnHitT;
        // IQ Zero-Unroll Tetrahedron Normal (1 NIR copy + rock-solid zero speckle!)
        vec3 nS = vec3(0.0);
        int nIterS = (u_terrain_steps > 0) ? 4 : 0;
        for (int ni = 0; ni < nIterS; ni++) {
            vec3 e = 0.5773 * (2.0 * vec3(float(((ni + 3) >> 1) & 1), float((ni >> 1) & 1), float(ni & 1)) - 1.0);
            nS += e * mapSpaceStation(pH + 0.14 * e, ringAng, u_time).x;
        }
        nS = normalize(nS + vec3(1e-5));
        float ndlS = max(dot(nS, sunDir), 0.0);
        float ndvS = max(dot(nS, -rd), 0.02);
        vec3 hS = normalize(sunDir - rd);
        float ndhS = max(dot(nS, hS), 0.0);
        float fresS = 0.04 + 0.96 * pow(1.0 - ndvS, 3.8);
        float aoS = clamp(0.45 + 0.55 * clamp(mapSpaceStation(pH + nS * 1.8, ringAng, u_time).x / 1.8, 0.0, 1.0), 0.30, 1.0);
        vec3 planetBounce = (hostKind < 0.5) ? vec3(0.14, 0.44, 0.90) : vec3(0.75, 0.36, 0.22);

        if (stnMat < 30.5) {
            // OBSIDIAN OPTICAL STUDIO BRUSHED TITANIUM & CERAMIC-PEARL ARCHITECTURAL HULL (ZERO pixel speckle!)
            float distFade = smoothstep(260.0, 90.0, stnHitT);
            float angH = atan(pH.z, pH.x);
            float ribMask = smoothstep(0.66, 0.92, cos(angH * 12.0)) * distFade;
            float deckSeam = smoothstep(0.86, 0.98, abs(sin(pH.y * 0.55))) * distFade;
            float winSlit = smoothstep(0.90, 0.99, sin(pH.y * 0.55 + 0.6)) * smoothstep(0.25, 0.72, cos(angH * 12.0)) * distFade;
            vec3 hull = mix(vec3(0.042, 0.052, 0.076), vec3(0.48, 0.54, 0.64), 0.24 + 0.36 * ribMask);
            hull *= (1.0 - 0.32 * deckSeam);
            float specS = D_GGX(ndhS, 0.22) * V_SmithGGX_Hammon(ndvS, ndlS, 0.22) * ndlS;
            vec3 sCol = hull * (0.20 + 1.18 * ndlS) * aoS
                      + vec3(1.0, 0.96, 0.92) * specS * 0.92
                      + mix(vec3(0.22, 0.52, 0.98), vec3(0.92, 0.34, 0.64), 0.5 + 0.5 * nS.y) * fresS * 0.52
                      + planetBounce * max(0.0, -nS.y) * 0.46;
            sCol += vec3(1.42, 1.06, 0.62) * winSlit * 0.62;
            col = sCol;
        } else if (stnMat < 31.5) {
            // PANORAMIC SMOKED-GLASS CRYSTAL BIOSPHERE RING (Clean Sunlit Emerald Canopy + Brushed Mullions!)
            float angP = atan(pH.z, pH.x);
            float park = fbmBH3(vec2(cos(angP) * 3.0, sin(angP) * 3.0 + pH.y * 0.18));
            vec3 emerald = mix(vec3(0.04, 0.34, 0.20), vec3(0.22, 0.98, 0.52), smoothstep(0.30, 0.76, park));
            float mullion = smoothstep(0.90, 0.985, abs(cos(angP * 12.0)));
            float specG = D_GGX(ndhS, 0.08) * V_SmithGGX_Hammon(ndvS, ndlS, 0.08) * ndlS;
            vec3 glassC = emerald * (0.65 + 0.55 * ndlS) + vec3(0.24, 0.78, 1.38) * fresS * 0.95 + vec3(1.1, 1.05, 1.0) * specG * 0.72;
            col = mix(glassC, vec3(0.76, 0.82, 0.90) * (0.35 + 0.85 * ndlS), mullion * 0.68) * aoS;
        } else if (stnMat < 32.5) {
            // Nuclide Optical Blue Hard-Light Bridges & Upper Containment Halo!
            float pulse = 0.82 + 0.18 * sin(length(pH.xz) * 0.35 - u_time * 3.8);
            col = vec3(0.22, 0.78, 2.35) * pulse + vec3(0.78, 0.92, 1.0) * fresS * 0.75;
        } else if (stnMat < 33.5) {
            // Nuclide Optical Pink Hangar Docking Surround & Lower Containment Halo!
            col = vec3(2.35, 0.34, 1.28) * (0.84 + 0.16 * sin(u_time * 4.2)) + vec3(1.0, 0.75, 0.90) * fresS * 0.65;
        } else if (stnMat < 34.5) {
            // Levitating Pulsing Quantum Diamond Core (Blue / Silver-White / Pink Prism!)
            vec3 prism = mix(vec3(0.32, 0.96, 2.55), vec3(2.45, 0.42, 1.45), 0.5 + 0.5 * sin(u_time * 1.4 + pH.y * 0.18));
            col = prism * 1.22 + vec3(1.85, 1.95, 2.25) * fresS;
        } else {
            // Autonomous Orbital Traffic Shuttle
            col = vec3(0.55, 1.45, 2.45) + vec3(1.45, 0.58, 1.25) * fresS;
        }
    }

    // 4. SLEEK TRANSLUCENT HEXAGONAL OPTICAL APPROACH CORRIDOR leading cleanly into Bay-01!
    for (int g = 1; g <= 4; g++) {
        float gz = 18.0 + float(g) * 18.0;
        if (abs(rd.z) > 0.04) {
            float tG = (gz - ro.z) / rd.z;
            if (tG > 2.0 && tG < stnHitT) {
                vec3 pG = ro + rd * tG;
                float rHex = length(pG.xy);
                float aHex = atan(pG.y, pG.x);
                float hexR = (8.8 + float(g) * 1.8) / max(0.75, cos(mod(aHex + PI / 6.0, PI / 3.0) - PI / 6.0));
                float dHex = abs(rHex - hexR);
                float pulseG = 0.72 + 0.28 * sin(u_time * 3.8 - float(g) * 1.1);
                vec3 gateCol = mix(vec3(0.24, 0.62, 1.85), vec3(1.85, 0.36, 1.08), float(g - 1) / 3.0);
                col += gateCol * exp(-dHex * 1.95) * pulseG * 0.46;
            }
        }
    }

    // 5. Render F-35X Void Lightning + Live Co-Pilot Wingman flying smooth approach into Aetherion Ring!
    vec3 envC = (hostKind < 0.5) ? vec3(0.32, 0.78, 1.15) : vec3(0.92, 0.56, 0.42);
    return renderF35XAirframe(p, col, sunDir, envC, u_time);
}

// ============================================================================
// Mode 11: Real 8-Scale Multi-Scale 4D Universe Explorer (Space + Time!)
// ============================================================================
vec3 applyRelativisticAberration(vec3 rd, vec3 fwd, float beta, out float dopplerFac) {
    float b = clamp(beta, 0.0, 0.96);
    float cosTh = dot(rd, fwd);
    // Exact Special-Relativistic Aberration: cos(th') = (cos(th) + beta) / (1 + beta*cos(th))
    float cosP = (cosTh + b) / max(0.05, 1.0 + b * cosTh);
    vec3 perp = rd - fwd * cosTh;
    float perpLen = length(perp);
    float sinP = sqrt(max(0.0, 1.0 - cosP * cosP));
    vec3 rdAb = normalize(fwd * cosP + (perp / max(1e-5, perpLen)) * sinP);
    float gam = 1.0 / sqrt(max(0.02, 1.0 - b * b));
    dopplerFac = clamp(1.0 / max(0.12, gam * (1.0 - b * cosTh)), 0.25, 3.2);
    return rdAb;
}

vec3 renderUniverseExplore(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float vKind = u_uni_params.x;
    float beta = clamp(u_uni_params.y, 0.0, 0.96);
    float ageGyr = u_uni_params.z;
    float flyZ = u_uni_params.w;
    float cy = cos(u_uni_cam.x), sy = sin(u_uni_cam.x);
    float cp = cos(u_uni_cam.y), sp = sin(u_uni_cam.y);

    vec3 fwd = normalize(vec3(sy * cp, sp, -cy * cp));
    vec3 right = normalize(cross(fwd, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, fwd);
    vec3 rdRaw = normalize(fwd * 1.48 + right * p.x + up * p.y);

    // Special-Relativistic Starfield Aberration & Doppler Chromatic Shift!
    float dopFac = 1.0;
    vec3 rd = applyRelativisticAberration(rdRaw, fwd, beta * 0.72, dopFac);
    vec3 col = renderStars(rd);
    // Apply physical relativistic Doppler tint (blue-violet shift ahead, warm amber-red astern)
    vec3 dopTint = mix(vec3(1.25, 0.62, 0.36), vec3(0.68, 0.88, 1.45), smoothstep(0.65, 1.55, dopFac));
    col *= mix(vec3(1.0), dopTint * clamp(dopFac, 0.45, 2.2), smoothstep(0.08, 0.65, beta));

    // A. ESA PLANCK 2018 CMB PRIMORDIAL SHELL (visual_kind==7 OR time-traveling to Big Bang + 379 kyr!)
    float cmbMode = max(step(6.5, vKind), smoothstep(0.35, 0.02, ageGyr));
    if (cmbMode > 0.02) {
        vec2 sph = vec2(atan(rd.z, rd.x) * 2.2, asin(clamp(rd.y, -1.0, 1.0)) * 2.6);
        float c1 = fbmBH(sph * 1.8 + vec2(0.0, 1.2));
        float c2 = fbmBH(sph * 5.2 - vec2(2.4, 0.7));
        float tAniso = clamp((c1 * 0.62 + c2 * 0.38 - 0.5) * 2.6 + 0.5, 0.0, 1.0);
        // Classic ESA Planck SMICA micro-Kelvin acoustic color ramp (deep blue -> cyan -> gold -> red-orange)
        vec3 cmbCol = mix(vec3(0.04, 0.14, 0.48), vec3(0.18, 0.72, 0.88), smoothstep(0.0, 0.42, tAniso));
        cmbCol = mix(cmbCol, vec3(0.98, 0.84, 0.32), smoothstep(0.42, 0.72, tAniso));
        cmbCol = mix(cmbCol, vec3(0.92, 0.28, 0.08), smoothstep(0.72, 1.0, tAniso));
        col = mix(col, cmbCol * 0.88 + vec3(0.04, 0.12, 0.22), cmbMode * 0.88);
    }

    // B. JWST + HUBBLE DEEP-FIELD 3D SPIRAL GALAXY & +4.5 GYR MERGER (visual_kind 3, 4, 5)
    if (vKind >= 2.5 && vKind <= 5.5 && cmbMode < 0.75) {
        vec3 gCenter = fwd * 6.5;
        vec3 gNorm = normalize(up * 0.72 + fwd * 0.65 + right * 0.22);
        vec3 gU = normalize(cross(gNorm, right));
        vec3 gV = cross(gNorm, gU);
        float denomG = dot(rdRaw, gNorm);
        if (abs(denomG) > 0.04) {
            float tG = dot(gCenter, gNorm) / denomG;
            if (tG > 0.5 && tG < 28.0) {
                vec3 pG = rdRaw * tG - gCenter;
                vec2 qG = vec2(dot(pG, gU), dot(pG, gV));
                float rG = length(qG);
                float aG = atan(qG.y, qG.x) - u_time * 0.045;
                // 100% SEAM-FREE logarithmic spiral domain warp + dark sculpted molecular dust lanes!
                float twist = 2.65 * log(max(0.16, rG)) + u_time * 0.04;
                float ct = cos(twist), st = sin(twist);
                vec2 qTw = mat2(ct, -st, st, ct) * qG;
                float armMain = 0.5 + 0.5 * cos(2.0 * aG - 4.8 * log(max(0.14, rG)));
                float armSub  = 0.5 + 0.5 * cos(4.0 * aG - 9.2 * log(max(0.14, rG)) + 1.1);
                float fArm = fbmBH(qTw * 1.65 + vec2(1.4, 2.7));
                float fFine = fbmBH(qTw * 3.85 - vec2(2.3, 0.9));
                // Dark dust lane riding just inside each bright spiral arm edge
                float dustArc = 0.5 + 0.5 * cos(2.0 * aG - 4.8 * log(max(0.14, rG)) - 0.68);
                float dustLane = smoothstep(0.36, 0.78, dustArc * fbmBH(qTw * 2.8 + vec2(3.1, 1.7))) * smoothstep(0.22, 0.75, rG) * exp(-rG * 0.52);
                // Warm golden-white bulge + sparkling sapphire OB star ribbons + ruby-pink H-II nebular knots!
                float bulge = exp(-rG * rG * 2.4) + 0.35 * exp(-rG * 1.15);
                float armEnv = exp(-rG * 0.56) * smoothstep(0.10, 0.55, rG);
                float obStars = pow(armMain, 2.8) * smoothstep(0.45, 0.86, fFine) * armEnv;
                float h2Knots = pow(armMain * fArm, 3.4) * smoothstep(0.58, 0.86, fFine) * exp(-rG * 0.60);
                float disk = exp(-rG * 0.60) * (0.18 + 0.92 * pow(armMain, 2.2) * (0.48 + 0.82 * fArm) + 0.28 * pow(armSub, 2.4) * fFine);

                vec3 gCol = vec3(1.58, 1.24, 0.82) * bulge * 1.65
                          + mix(u_uni_col, vec3(0.42, 0.72, 1.38), 0.62) * disk * 1.25
                          + vec3(0.52, 0.84, 1.65) * obStars * 1.85
                          + vec3(1.65, 0.34, 0.78) * h2Knots * 2.45;
                // Carve rich dark sepia-indigo dust absorption lanes right through the luminous disk!
                gCol *= (1.0 - 0.72 * dustLane);
                col += gCol * (1.0 - cmbMode);
            }
        }
        // If 4D Cosmic Epoch >= 16.5 Gyr (+4.5 Gyr future): SECOND GALAXY MERGING WITH MILKY WAY!
        float mergeFac = smoothstep(15.2, 18.0, ageGyr);
        if (mergeFac > 0.05) {
            vec3 g2Center = fwd * 7.2 + right * (2.2 - 1.3 * mergeFac) + up * 0.9;
            vec3 g2Norm = normalize(up * 0.45 - right * 0.72 + fwd * 0.52);
            vec3 g2U = normalize(cross(g2Norm, up));
            vec3 g2V = cross(g2Norm, g2U);
            float d2 = dot(rdRaw, g2Norm);
            if (abs(d2) > 0.04) {
                float t2 = dot(g2Center, g2Norm) / d2;
                if (t2 > 0.5 && t2 < 28.0) {
                    vec3 p2 = rdRaw * t2 - g2Center;
                    vec2 q2 = vec2(dot(p2, g2U), dot(p2, g2V));
                    float r2 = length(q2);
                    float a2 = atan(q2.y, q2.x) + u_time * 0.09;
                    float arm2 = 0.5 + 0.5 * cos(2.0 * a2 - 3.8 * log(max(0.15, r2)));
                    vec3 mCol = vec3(1.42, 0.96, 0.56) * exp(-r2 * r2 * 2.1) * 1.55
                              + vec3(0.42, 0.85, 1.48) * exp(-r2 * 0.72) * pow(arm2, 2.2) * 1.35;
                    col += mCol * mergeFac;
                }
            }
        }
    }

    // C. JWST NIRCam HIGH-CONTRAST VOLUMETRIC H-ALPHA / O-III NEBULAE & PULSAR (visual_kind == 2)
    if (abs(vKind - 2.0) < 0.5 && cmbMode < 0.75) {
        vec3 neb = vec3(0.0);
        float dustOcc = 1.0;
        float rScr = length(p * vec2(0.82, 1.05));
        // Sculpted dramatic cosmic cloud silhouette preserving deep velvet space around outer borders!
        float macroEnv = exp(-rScr * rScr * 1.45);
        for (int i = 0; i < 6; i++) {
            float fi = float(i);
            float depth = 1.8 + fi * 1.05;
            vec3 qN = rdRaw * depth + vec3(0.0, 0.0, flyZ * 0.12);
            float d1 = fbmBH(qN.xy * 1.05 + vec2(qN.z * 0.28, fi * 1.45));
            float d2 = fbmBH(qN.xz * 1.45 - vec2(fi * 0.82, qN.y * 0.65));
            float rawC = d1 * 0.56 + d2 * 0.44;
            float env = macroEnv * exp(-rScr * (0.28 + 0.12 * fi));
            // Ionized sapphire-cyan O-III heart -> Nuclide pink-crimson H-alpha outer shock -> golden ionization rim!
            float ridge = exp(-abs(rawC - 0.60) * 22.0) * env;
            float cloud = smoothstep(0.48, 0.86, rawC) * env;
            float darkPillar = smoothstep(0.60, 0.84, d1 * d2 * 1.95) * env * step(1.5, fi);
            float coreMix = smoothstep(0.85, 0.15, rScr);
            vec3 innerO3 = vec3(0.14, 0.56, 1.45);
            vec3 outerHa = mix(vec3(1.18, 0.22, 0.58), vec3(0.42, 0.12, 0.62), smoothstep(0.35, 0.82, d1));
            vec3 nCol = mix(outerHa, innerO3, clamp(coreMix * 0.85 + d2 * 0.35, 0.0, 1.0));
            vec3 rimCol = vec3(1.48, 0.76, 0.36) * ridge * 0.55;
            neb += dustOcc * (nCol * cloud * 0.42 + rimCol);
            dustOcc *= (1.0 - darkPillar * 0.58);
        }
        // Central Trapezium OB Star Cluster with balanced sapphire-white core so HMDS reticle stays razor-crisp!
        float rC = length(p);
        float aC = atan(p.y, p.x);
        float spikes = pow(abs(cos(aC * 3.0)), 64.0) * exp(-rC * 7.8) * 1.15;
        float coreG = exp(-dot(p, p) * 46.0) * 1.38 + exp(-dot(p, p) * 6.8) * 0.22;
        float beam = exp(-abs(p.y - p.x * tan(u_time * 3.5)) * 32.0) * exp(-rC * 3.4) * 0.28;
        col = col * (0.28 + 0.72 * dustOcc) + (neb + vec3(0.68, 0.84, 1.35) * (coreG + spikes + beam)) * (1.0 - cmbMode);
    }

    // D. ALIEN HABITABLE-ZONE EXOPLANET & RED-DWARF HOST STAR (visual_kind == 1)
    if (abs(vKind - 1.0) < 0.5 && cmbMode < 0.75) {
        vec3 exoC = fwd * 4.8 + right * 0.35 - up * 0.15;
        float exoR = 1.45;
        float bE = dot(-exoC, rdRaw);
        float cE = dot(exoC, exoC) - exoR * exoR;
        float discE = bE * bE - cE;
        vec3 starD = normalize(-right * 0.72 + up * 0.38 - fwd * 0.58);
        if (discE > 0.0) {
            float tE = -bE - sqrt(discE);
            vec3 pE = rdRaw * tE - exoC;
            vec3 nE = normalize(pE);
            float ndl = max(dot(nE, starD), 0.0);
            float fres = pow(1.0 - max(dot(nE, -rdRaw), 0.0), 3.6);
            float cont = fbmBH(vec2(atan(nE.z, nE.x) * 2.2 + u_time * 0.04, asin(clamp(nE.y, -1.0, 1.0)) * 2.2));
            vec3 surfE = mix(vec3(0.04, 0.14, 0.32), u_uni_col * 0.85, smoothstep(0.46, 0.56, cont));
            vec3 atmoE = mix(u_uni_col, vec3(0.42, 0.78, 1.0), 0.5) * fres * (0.25 + 0.95 * ndl);
            col = surfE * (0.04 + 1.25 * ndl) + atmoE;
        } else {
            // Host red-dwarf / K-dwarf star glow
            float sdG = pow(max(dot(rdRaw, starD), 0.0), 48.0) * 1.4 + smoothstep(0.996, 0.9994, dot(rdRaw, starD)) * 6.0;
            col += vec3(1.0, 0.45, 0.22) * sdG;
        }
    }

    // E. 3D DARK-MATTER COSMIC WEB FILAMENTS & SUPERCLUSTERS (visual_kind == 6)
    if (abs(vKind - 6.0) < 0.5 && cmbMode < 0.75) {
        vec3 web = vec3(0.0);
        for (int i = 0; i < 6; i++) {
            float zL = 1.8 + float(i) * 1.35;
            vec3 qW = rdRaw * zL + vec3(0.0, 0.0, flyZ * 0.18);
            float f1 = fbmBH(qW.xy * 1.4 + vec2(qW.z * 0.4, 1.7));
            float f2 = fbmBH(qW.yz * 1.6 - vec2(qW.x * 0.3, 0.8));
            // Sharp filamentary ridges where noise crosses 0.5 (Voronoi-like cosmic web!)
            float fil = exp(-abs(f1 - 0.5) * 26.0) + exp(-abs(f2 - 0.5) * 26.0) * 0.65;
            float node = exp(-(abs(f1 - 0.5) + abs(f2 - 0.5)) * 28.0) * 2.2;
            web += mix(vec3(0.32, 0.52, 1.15), u_uni_col * 1.4, clamp(node, 0.0, 1.0)) * (fil * 0.18 + node * 0.32);
        }
        col += web * (1.0 - cmbMode);
    }

    // Subtle 4D Spacetime Metric Curvature Warp Grid when time-traveling across cosmic epochs!
    float twFx = clamp(u_st_rel.z, 0.0, 1.0);
    if (twFx > 0.04) {
        float gTheta = smoothstep(0.95, 0.995, abs(sin(atan(p.y, p.x) * 12.0)));
        float gRad = smoothstep(0.94, 0.995, abs(sin(length(p) * 16.0 - u_time * 8.0)));
        col += vec3(0.18, 0.95, 0.72) * (gTheta + gRad) * twFx * 0.38;
    }

    return renderF35XAirframe(p, col, normalize(vec3(0.4, 0.6, 0.5)), mix(u_uni_col, vec3(0.38, 0.78, 1.0), 0.5), u_time);
}

void main() {
    vec3 col;
    if (u_cam_mode == 1) {
        col = renderOrbitalEarth(v_uv);
    } else if (u_cam_mode == 4) {
        col = renderMarsLaunch(v_uv);
    } else if (u_cam_mode == 5) {
        col = renderSolarTransfer(v_uv);
    } else if (u_cam_mode == 6) {
        col = renderOrbitalMars(v_uv);
    } else if (u_cam_mode == 7) {
        col = renderMarsEdl(v_uv);
    } else if (u_cam_mode == 8) {
        col = renderSolarSystem(v_uv);
        vec2 pScr = (v_uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;
        col = renderF35XAirframe(pScr, col, normalize(u_sol_sun), vec3(0.42, 0.74, 1.0), u_time);
    } else if (u_cam_mode == 9) {
        col = renderBlackHole(v_uv);
    } else if (u_cam_mode == 10) {
        col = renderPlanetaryLanding(v_uv);
    } else if (u_cam_mode == 11) {
        col = renderUniverseExplore(v_uv);
    } else if (u_cam_mode == 12) {
        col = renderSpaceStation(v_uv);
    } else {
        col = renderFlightDeck(v_uv);
        if (u_f35_view.x > 0.5) {
            vec2 pScr = (v_uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;
            col = renderF35XAirframe(pScr, col, normalize(vec3(0.4, 0.5, 0.7)), vec3(0.45, 0.78, 0.96), u_time);
        }
    }
    fragColor = vec4(max(col, vec3(0.0)), 1.0);
}
"""

# Dedicated Ultra-Fast Photorealistic PBR Shader Program for Mode 13: Walkable 3D Hangout!
# Compiled separately from PLANETARY_FRAG_GLSL -> <0.4s startup compile + zero register spill + 2x-3x FPS!
HANGOUT_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_earth_tex;
uniform sampler2D u_cloud_tex;
uniform sampler2D u_star_tex;
uniform int   u_star_ready;
uniform vec2  u_res;
uniform float u_time;
uniform int   u_max_steps;
uniform vec4  u_hng_player;     // x,y,z=player pos [m], w=player yaw [rad]
uniform vec4  u_hng_state;      // x=cam_pitch, y=walk_phase, z=third_person(0/1), w=emote(0..3)
uniform vec4  u_hng_meta;       // x=site_kind(0..2), y=speaking_idx, z=voice_lvl, w=speed_norm
uniform vec4  u_hng_comp[3];       // xyz=companion pos, w=companion yaw
uniform vec4  u_hng_comp_col[3];   // rgb=companion accent, w=is_speaking(0/1)
uniform vec4  u_hng_comp_anim;     // xyz=companion walk speed [0..1], w=wave_back(0/1)
// In-Game GEM-N World Studio Live Uniforms (VTG v6.0)
uniform vec4  u_studio_acc1;       // xyz=primary triad RGB, w=star_brilliance
uniform vec4  u_studio_acc2;       // xyz=secondary triad RGB, w=time_flow_mult
uniform vec4  u_studio_atmo;       // x=sun_elev_off, y=aurora_mult, z=haze_mult, w=floor_wetness
uniform vec4  u_studio_ship;       // xyz=F-35X hull RGB, w=canopy_tint_code(0..3)
uniform vec4  u_studio_exhaust;    // xyz=F-35X plasma exhaust RGB, w=active
uniform vec4  u_studio_suit;       // xyz=player EVA suit RGB, w=visor_tint_code(0..3)
uniform int   u_studio_prop_count;
uniform vec4  u_studio_props[8];     // xyz=world pos, w=yaw
uniform vec4  u_studio_prop_meta[8]; // x=kind(0..7), y=scale, z=color_idx(0..2), w=active
// VTG v6.1: Active Fleet Fighter parked live on Pad Alpha (F-15EX -> MiG-41 PAK DP!)
uniform vec4  u_fleet_geom;
uniform vec4  u_fleet_spec;
uniform vec4  u_fleet_hull;
uniform vec4  u_fleet_exh;
// VTG v16.0: Seamless Open-World Universe ("Colonize The Starz") Biome & Colony Uniforms
uniform vec3  u_ow_sky_rgb;
uniform vec3  u_ow_ground_rgb;
uniform vec3  u_ow_dust_rgb;
uniform vec3  u_ow_accent_rgb;
uniform vec4  u_ow_flags;
// VTG v17.0: Layered Self-Evaluating Graphics & Floralverrse / K-PAX Botanical Uniforms
uniform vec4  u_gfx_atmo;       // x=ozone, y=crepuscular, z=wet_fresnel, w=cloud_powder
uniform vec4  u_floral_fx;      // x=floralverrse_active, y=wind_time, z=pollen_glow, w=kpax_twin_sun
// Cosmos v18.0-v19.0: Living Universe Archetypes, CERN LHC & Nuclear Reactor Uniform
uniform vec4  u_cosmos_life;    // x=archetype(1=Voynich,2=Hemocord,3=Mesozoic,4=Elysium,5=CERN_LHC,6=Nuclear_Reactor), y/z/w=live physics params

const float PI = 3.14159265359;
const float INV_PI = 0.31830988618;

mat2 rot2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c, -s, s, c);
}

float hash12(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float vNoise2(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float fbm3(vec2 p) {
    float v = 0.0, a = 0.52;
    mat2 m = mat2(0.80, 0.60, -0.60, 0.80);
    for (int i = 0; i < 3; i++) {
        v += a * vNoise2(p);
        p = m * p * 2.03 + vec2(1.7, 3.1);
        a *= 0.48;
    }
    return v;
}

// VTG v17.0: Floralverrse (Sanctuary of Flowers) Procedural Multi-Species Wildflower Meadow + Subsurface Translucency!
vec3 evalFloralverrseMeadow(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh) {
    float swayX = sin(tNow * 1.45 + xz.x * 0.55 + xz.y * 0.35) * 0.085;
    float swayZ = cos(tNow * 1.22 + xz.y * 0.48 - xz.x * 0.28) * 0.075;
    vec2 pW = xz + vec2(swayX, swayZ);
    float turfA = fbm3(pW * 0.35);
    float turfB = fbm3(pW * 1.85 + vec2(3.1, 1.7));
    vec3 meadow = mix(vec3(0.022, 0.115, 0.048), vec3(0.075, 0.245, 0.095), turfA * 0.65 + turfB * 0.35);
    vec2 cell = floor(pW * 2.4);
    vec2 fCell = fract(pW * 2.4) - 0.5;
    float h1 = hash12(cell);
    float h2 = hash12(cell + vec2(17.3, 41.9));
    vec2 cOff = (vec2(h1, h2) - 0.5) * 0.55;
    vec2 dFl = fCell - cOff;
    float angP = atan(dFl.y, dFl.x);
    float rFl = length(dFl);
    float petals = 0.15 + 0.085 * cos(angP * (5.0 + floor(h1 * 3.0)) + h2 * 6.28);
    float bloomMask = smoothstep(petals + 0.03, petals - 0.02, rFl) * smoothstep(0.18, 0.45, h2);
    vec3 speciesCol = (h1 < 0.26) ? vec3(0.22, 0.56, 1.28)
                    : ((h1 < 0.54) ? vec3(1.18, 0.30, 0.66)
                    : ((h1 < 0.78) ? vec3(1.16, 0.86, 0.24)
                    : vec3(0.96, 0.98, 1.08)));
    float centerDot = smoothstep(0.055, 0.015, rFl);
    vec3 flowerRgb = mix(speciesCol, vec3(1.32, 0.98, 0.36), centerDot * 0.75);
    vec2 cell2 = floor(pW * 5.2 + 11.7);
    float h3 = hash12(cell2);
    float dFl2 = length(fract(pW * 5.2 + 11.7) - 0.5);
    float microBloom = smoothstep(0.22, 0.06, dFl2) * smoothstep(0.38, 0.78, h3);
    vec3 microCol = mix(vec3(1.15, 0.38, 0.74), vec3(0.32, 0.68, 1.32), fract(h3 * 9.7));
    float backLit = pow(max(dot(-rd, sunDir), 0.0), 3.0) * 0.55 + 0.45;
    float sss = (0.52 + 0.75 * max(sunDir.y, 0.0) * sh) * (0.85 + 0.55 * backLit);
    vec3 colM = meadow * (0.34 + 0.88 * max(sunDir.y, 0.0) * sh);
    colM = mix(colM, microCol * sss * 0.85, microBloom * 0.58);
    colM = mix(colM, flowerRgb * sss * 1.15, bloomMask * 0.94);
    colM += speciesCol * bloomMask * pow(backLit, 2.0) * 0.24;
    return colM;
}

// Cosmos v18.0: Planet Voynich (MS 408) Turquoise Balneological Conduits + Impossible Spiral-Root Botanical Chimeras!
vec3 evalVoynichGround(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh) {
    float nA = fbm3(xz * 0.14 + vec2(tNow * 0.02, -tNow * 0.015));
    float conduit = smoothstep(0.44, 0.54, sin(xz.x * 0.16 + nA * 4.2) * cos(xz.y * 0.14 - nA * 3.6));
    // Illuminated parchment-emerald herbal moss + luminous turquoise balneological water pools (f75r-f84v)
    vec3 mossCol = mix(vec3(0.04, 0.13, 0.09), vec3(0.16, 0.26, 0.14), fbm3(xz * 0.62));
    float poolRip = 0.5 + 0.5 * sin(xz.x * 2.2 + xz.y * 1.8 + tNow * 2.1);
    vec3 poolCol = mix(vec3(0.04, 0.34, 0.42), vec3(0.18, 0.78, 0.84), poolRip * 0.6 + 0.4)
                 + vec3(0.95, 0.82, 0.42) * smoothstep(0.42, 0.47, conduit) * (1.0 - smoothstep(0.47, 0.53, conduit)) * 0.75;
    // Impossible spiral-root Voynich botanical chimeras (f1r, f17r, f33v) in lapis, vermilion & illuminated gold
    vec2 cell = floor(xz * 1.55);
    vec2 fC = fract(xz * 1.55) - 0.5;
    float hv1 = hash12(cell);
    float hv2 = hash12(cell + vec2(23.1, 7.7));
    float rV = length(fC);
    float angV = atan(fC.y, fC.x) + rV * 7.5 + sin(tNow * 0.9 + hv1 * 6.28) * 0.3;
    float spiralLeaf = smoothstep(0.24 + 0.11 * cos(angV * 6.0), 0.14, rV) * smoothstep(0.32, 0.62, hv2);
    vec3 chimeraCol = (hv1 < 0.34) ? vec3(0.18, 0.52, 1.24)
                    : ((hv1 < 0.68) ? vec3(1.18, 0.32, 0.26)
                    : vec3(1.24, 0.92, 0.30));
    float lit = 0.45 + 0.75 * max(sunDir.y, 0.0) * sh;
    vec3 baseV = mix(mossCol * lit, poolCol * (0.65 + 0.45 * lit), conduit);
    return mix(baseV, chimeraCol * (0.72 + 0.55 * lit), spiralLeaf * (1.0 - conduit * 0.85));
}

// Cosmos v18.0: Planet Mesozoic Prehistoric Fern-Jungle & Eclipse-Reflected Lagoon!
vec3 evalMesozoicLagoon(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh, float eclPhase) {
    float nF = fbm3(xz * 0.16);
    float fernBank = smoothstep(0.38, 0.66, nF);
    // Lush Triassic/Jurassic/Cretaceous fern fronds with dim eclipse twilight golden-amber water sheen
    vec3 fernCol = mix(vec3(0.02, 0.11, 0.04), vec3(0.08, 0.24, 0.07), fbm3(xz * 1.45));
    float frond = 0.5 + 0.5 * sin(xz.x * 3.8 + sin(xz.y * 2.4) * 1.4);
    fernCol *= (0.78 + 0.42 * frond);
    float waterRip = 0.5 + 0.5 * sin(xz.x * 1.8 - tNow * 1.3) * cos(xz.y * 1.5 + tNow * 0.9);
    vec3 lagoonCol = mix(vec3(0.015, 0.045, 0.075), vec3(0.28, 0.16, 0.08), eclPhase * 0.65)
                   + vec3(1.15, 0.68, 0.26) * pow(waterRip, 4.0) * (0.28 + 0.45 * eclPhase);
    float dimK = mix(1.0, 0.46, eclPhase);
    vec3 resM = mix(lagoonCol, fernCol * (0.42 + 0.72 * max(sunDir.y, 0.0) * sh), fernBank) * dimK;
    // Primeval bioluminescent swamp-fern spores glowing softly during solar totality!
    float spore = smoothstep(0.86, 0.97, hash12(floor(xz * 2.8))) * smoothstep(0.28, 0.05, length(fract(xz * 2.8) - 0.5));
    resM += vec3(0.32, 1.15, 0.68) * spore * (0.25 + 0.95 * eclPhase);
    return resM;
}

// Cosmos v19.0 + v20.0: CERN LHC 27 km Superconducting Tunnel Floor & All 4 Detector Caverns (ATLAS, ALICE QGP, CMS 3.8T, LHCb)!
vec3 evalCernColliderFloor(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh, float beamE, float lumiN, float permitF, float cavFrac) {
    float rDist = length(xz);
    float ang = atan(xz.y, xz.x);
    vec2 tile = abs(fract(xz * 0.25) - 0.5);
    float seam = smoothstep(0.022, 0.005, min(tile.x, tile.y));
    vec3 conc = mix(vec3(0.055, 0.068, 0.095), vec3(0.095, 0.115, 0.155), fbm3(xz * 0.35)) * (1.0 - 0.35 * seam);
    // Cavern color tuning: ATLAS (Blue/Pink), ALICE QGP (Amber/Gold), CMS 3.8T (Magenta/Cyan), LHCb (Violet/Blue)
    vec3 c1 = (cavFrac > 0.07 && cavFrac < 0.17) ? vec3(1.55, 0.86, 0.22)
            : ((cavFrac >= 0.17 && cavFrac < 0.27) ? vec3(1.55, 0.28, 0.76)
            : ((cavFrac >= 0.27) ? vec3(0.76, 0.42, 1.65) : vec3(0.18, 0.68, 1.55)));
    vec3 c2 = (cavFrac > 0.07 && cavFrac < 0.17) ? vec3(1.45, 0.36, 0.18) : vec3(1.48, 0.28, 0.68);
    float ring1 = smoothstep(0.38, 0.06, abs(rDist - 31.0));
    float ring2 = smoothstep(0.38, 0.06, abs(rDist - 34.2));
    float pulse1 = 0.55 + 0.45 * sin(ang * 12.0 - tNow * (3.5 + 4.0 * beamE));
    float pulse2 = 0.55 + 0.45 * sin(ang * 12.0 + tNow * (3.5 + 4.0 * beamE));
    vec3 b1Col = c1 * ring1 * pulse1 * (0.35 + 1.25 * beamE) * permitF;
    vec3 b2Col = c2 * ring2 * pulse2 * (0.35 + 1.25 * beamE) * permitF;
    // Cryogenic NbTi dipole stanchions + optional 27 km tunnel floor guide rails
    float octSpoke = smoothstep(0.985, 0.998, abs(cos(ang * 4.0))) * smoothstep(26.0, 29.0, rDist) * smoothstep(46.0, 42.0, rDist);
    float tunRail = smoothstep(0.35, 0.08, abs(abs(xz.x) - 4.2)) * step(0.03, mod(cavFrac + 0.005, 0.10));
    vec3 dumpAlert = vec3(1.35, 0.24, 0.18) * (1.0 - permitF) * (0.5 + 0.5 * sin(tNow * 6.0)) * (ring1 + ring2);
    float lit = 0.42 + 0.72 * max(sunDir.y, 0.0) * sh;
    return conc * lit + b1Col + b2Col + c1 * (octSpoke * (0.45 + 0.65 * lumiN) + tunRail * 0.55) + dumpAlert;
}

// Cosmos v20.0: ITER Tokamak D-T Fusion Cryostat Floor & Toroidal Plasma Induction Channels!
vec3 evalIterTokamakFloor(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh, float qNorm, float btNorm, float quenchF) {
    float rT = length(xz);
    float ang = atan(xz.y, xz.x);
    vec2 tile = abs(fract(xz * 0.28) - 0.5);
    float seam = smoothstep(0.024, 0.006, min(tile.x, tile.y));
    vec3 hall = mix(vec3(0.052, 0.045, 0.088), vec3(0.095, 0.075, 0.145), fbm3(xz * 0.30)) * (1.0 - 0.35 * seam);
    // Glowing toroidal divertor trench & 18 Nb3Sn TF coil radial busbars
    float torusGlow = exp(-pow((rT - 32.5) * 0.42, 2.0));
    float swirl = 0.58 + 0.42 * sin(ang * 9.0 - tNow * (2.6 + 3.0 * btNorm) + rT * 0.6);
    float tfSpokes = smoothstep(0.96, 0.995, abs(cos(ang * 9.0))) * smoothstep(25.0, 29.0, rT) * smoothstep(42.0, 36.0, rT);
    vec3 plasCol = mix(vec3(1.48, 0.26, 0.88), vec3(0.32, 0.82, 1.65), 0.5 + 0.5 * sin(ang * 3.0 + tNow));
    vec3 mgiCol = vec3(1.55, 0.26, 0.16) * quenchF * (0.5 + 0.5 * sin(tNow * 7.0)) * torusGlow;
    float lit = 0.38 + 0.68 * max(sunDir.y, 0.0) * sh;
    return hall * lit + plasCol * torusGlow * swirl * (0.35 + 1.15 * qNorm) * (1.0 - 0.82 * quenchF)
         + vec3(0.34, 0.78, 1.35) * tfSpokes * (0.4 + 0.6 * btNorm) + mgiCol;
}

// Cosmos v20.0: LIGO 4 km Perpendicular Fabry-Perot Laser Arms & Spacetime Strain Quadrupole Floor!
vec3 evalLigoInterferometerFloor(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh, float strainN, float sqNorm, float lockF) {
    float rL = length(xz);
    float ang = atan(xz.y, xz.x);
    vec3 desert = mix(vec3(0.042, 0.056, 0.072), vec3(0.078, 0.092, 0.112), fbm3(xz * 0.22));
    // Perpendicular 4 km ultra-high-vacuum X-arm and Z-arm 1064 nm Fabry-Perot laser tubes
    float armX = smoothstep(0.62, 0.08, abs(xz.y)) * step(0.0, xz.x);
    float armZ = smoothstep(0.62, 0.08, abs(xz.x)) * step(0.0, xz.y);
    float laserPulse = 0.68 + 0.32 * sin(rL * 1.4 - tNow * 6.0);
    vec3 armCol = mix(vec3(0.18, 0.96, 0.82), vec3(0.32, 0.72, 1.60), sqNorm) * (armX + armZ) * laserPulse * lockF;
    // Propagating Einstein quadrupole strain ripple rings cos(2*theta) * sin(k*r - w*t)
    float quadRip = cos(2.0 * ang) * sin(rL * 0.55 - tNow * 3.8) * exp(-abs(rL - 33.0) * 0.06);
    vec3 ripCol = vec3(0.24, 0.78, 1.45) * max(0.0, quadRip) * (0.45 + 0.95 * strainN) * lockF;
    vec3 unlockCol = vec3(1.45, 0.30, 0.20) * (1.0 - lockF) * (armX + armZ) * (0.5 + 0.5 * sin(tNow * 6.0));
    float lit = 0.36 + 0.68 * max(sunDir.y, 0.0) * sh;
    return desert * lit + armCol * 1.15 + ripCol + unlockCol;
}

// Cosmos v19.0: Nuclear Reactor PWR-3400 Cherenkov Blue Core Pool & Moving Control-Rod Lattice!
vec3 evalNuclearCherenkovPool(vec2 xz, vec3 sunDir, vec3 rd, float tNow, float sh, float chGlow, float rodW, float scramF) {
    float rP = length(xz);
    // Deep demineralized cooling pool (n = 1.333) with subtle convective surface ripples
    float rip = 0.5 + 0.5 * sin(xz.x * 1.9 + tNow * 1.4) * cos(xz.y * 1.7 - tNow * 1.1);
    vec3 poolWater = mix(vec3(0.008, 0.032, 0.095), vec3(0.018, 0.088, 0.225), rip * 0.55 + 0.45);
    // Submerged hexagonal PWR fuel-assembly grid glowing with Frank-Tamm 420 nm Cherenkov radiation!
    vec2 hexP = xz * 0.52;
    vec2 cell = fract(hexP) - 0.5;
    float fuelPin = smoothstep(0.34, 0.08, length(cell));
    float rodMask = smoothstep(0.14, 0.04, length(cell)) * (1.0 - rodW);
    float coreRad = exp(-pow((rP - 33.0) * 0.12, 2.0)) + 0.38 * exp(-max(0.0, rP - 24.0) * 0.05);
    float cherPow = clamp(chGlow, 0.05, 1.35) * (1.0 - 0.68 * scramF);
    vec3 cherBlue = vec3(0.06, 0.58, 1.95) * fuelPin * coreRad * (0.55 + 1.45 * cherPow) * (1.0 - 0.72 * rodMask);
    vec3 cherBloom = vec3(0.04, 0.36, 1.25) * coreRad * cherPow * (0.52 + 0.22 * rip);
    vec3 scramGlow = vec3(1.45, 0.36, 0.14) * scramF * (0.45 + 0.55 * sin(tNow * 6.5)) * coreRad * 0.65;
    float lit = 0.35 + 0.65 * max(sunDir.y, 0.0) * sh;
    return poolWater * lit + cherBlue + cherBloom + scramGlow;
}

// Cosmos v18.0: Signature World Sky Archetypes (Voynich Sky-Rosettes, Hemocord Harmony Aurora, Mesozoic Eclipse & Dinosaurs, Valkyrie Elysium Riviera)
vec3 evalCosmosSkyArchetype(vec3 skyIn, vec3 rd, vec3 sunDir, float tNow) {
    vec3 sky = skyIn;
    float arch = u_cosmos_life.x;
    float ecl = clamp(u_cosmos_life.y, 0.0, 1.0);
    float lifeD = clamp(u_cosmos_life.w, 0.0, 1.0);
    float owH = pow(1.0 - max(rd.y, 0.0), 3.2);

    // 1. PLANET VOYNICH: Concentric Parchment-Gold Zodiacal Sky-Rosettes (MS 408 f68r/f72v)!
    if (arch > 0.5 && arch < 1.5) {
        sky = mix(sky, mix(vec3(0.025, 0.065, 0.22), vec3(0.58, 0.44, 0.22), owH), 0.42);
        vec3 zAxis = normalize(vec3(0.14, 0.42, 0.896));
        vec3 zRight = normalize(cross(vec3(0.0, 1.0, 0.0), zAxis));
        vec3 zUp = cross(zAxis, zRight);
        float zDot = dot(rd, zAxis);
        if (zDot > 0.25) {
            vec2 zp = vec2(dot(rd, zRight), dot(rd, zUp)) / max(0.35, zDot);
            float zr = length(zp);
            float za = atan(zp.y, zp.x) + tNow * 0.04;
            float ring1 = smoothstep(0.012, 0.002, abs(zr - 0.14));
            float ring2 = smoothstep(0.012, 0.002, abs(zr - 0.26));
            float ring3 = smoothstep(0.014, 0.002, abs(zr - 0.39));
            float ring4 = smoothstep(0.012, 0.002, abs(zr - 0.52));
            float spokes = smoothstep(0.985, 0.998, abs(cos(za * 15.0))) * smoothstep(0.13, 0.15, zr) * smoothstep(0.53, 0.51, zr);
            float starNodes = smoothstep(0.022, 0.004, abs(zr - 0.325)) * smoothstep(0.94, 0.995, cos(za * 12.0));
            float rosMask = clamp(ring1 + ring2 + ring3 + ring4 + spokes * 0.65 + starNodes * 1.4, 0.0, 1.8) * smoothstep(0.02, 0.18, rd.y);
            vec3 goldInk = mix(vec3(1.25, 0.92, 0.38), vec3(0.36, 0.86, 1.15), 0.35 + 0.35 * sin(za * 6.0));
            sky += goldInk * rosMask * 0.58;
        }
    }
    // 2. PLANET HEMOCORD: Blue Bloods & Red Bloods Living Together in Harmony (Braided Sapphire + Crimson Aurora)!
    else if (arch >= 1.5 && arch < 2.5) {
        vec3 blueH = vec3(0.10, 0.38, 1.15);
        vec3 redH = vec3(1.18, 0.22, 0.52);
        float blendSide = smoothstep(-0.65, 0.65, rd.x);
        sky = mix(sky, mix(vec3(0.03, 0.07, 0.20), mix(blueH, redH, blendSide), owH * 0.72), 0.44);
        if (rd.y > 0.05) {
            float az = atan(rd.x, rd.z);
            float ribbon1 = exp(-pow((rd.y - (0.28 + 0.09 * sin(az * 3.0 + tNow * 0.35))) * 14.0, 2.0));
            float ribbon2 = exp(-pow((rd.y - (0.28 - 0.09 * sin(az * 3.0 + tNow * 0.35))) * 14.0, 2.0));
            float curtain = 0.55 + 0.45 * sin(az * 18.0 - tNow * 0.8);
            sky += (blueH * ribbon1 + redH * ribbon2) * curtain * 0.85;
        }
    }
    // 3. PLANET MESOZOIC: Dinosaurs & Eclipses of Time (Total Solar Eclipse Diamond-Ring Corona + Sauropods + Pterosaurs)!
    else if (arch >= 2.5 && arch < 3.5) {
        // Darken zenith toward starry totality while igniting 360-degree burnt-amber eclipse horizon glow!
        vec3 eclHorizon = vec3(0.95, 0.38, 0.14);
        vec3 eclZenith = vec3(0.010, 0.016, 0.055);
        sky = mix(sky, mix(eclZenith, eclHorizon, pow(1.0 - max(rd.y, 0.0), 4.2)), 0.58 * ecl + 0.22);
        // Eclipsed Solar Disk & Pearlescent K-Corona positioned prominently in forward sky vista!
        vec3 eclDir = normalize(vec3(0.06, 0.30, 0.952));
        vec3 eR = normalize(cross(vec3(0.0, 1.0, 0.0), eclDir));
        vec3 eU = cross(eclDir, eR);
        float eCos = dot(rd, eclDir);
        if (eCos > 0.80) {
            vec2 ep = vec2(dot(rd, eR), dot(rd, eU)) / max(0.5, eCos);
            float er = length(ep);
            float ea = atan(ep.y, ep.x);
            float rMoon = 0.052;
            // Radial K-corona streamers + chromospheric crimson-rose prominences
            float streamers = 0.65 + 0.35 * cos(ea * 2.0 - 0.35) * (0.68 + 0.32 * sin(ea * 7.0 + tNow * 0.4));
            float kCorona = exp(-max(0.0, er - rMoon) * (9.5 - 3.0 * streamers)) * smoothstep(rMoon * 0.92, rMoon * 1.04, er);
            float chromo = exp(-pow((er - rMoon * 1.02) * 85.0, 2.0)) * (0.5 + 0.5 * sin(ea * 9.0 + 1.2));
            // Incandescent Diamond-Ring flare on upper-right lunar limb!
            vec2 drPos = vec2(cos(0.68), sin(0.68)) * rMoon;
            float dRing = exp(-length(ep - drPos) * 42.0) * (1.2 + 2.8 * ecl);
            float moonMask = smoothstep(rMoon * 0.96, rMoon * 1.03, er);
            vec3 corCol = vec3(1.18, 1.32, 1.65) * kCorona * (1.1 + 1.45 * ecl)
                        + vec3(1.85, 0.28, 0.56) * chromo * (0.55 + 0.85 * ecl)
                        + vec3(2.85, 2.45, 1.85) * dRing;
            sky = sky * mix(1.0, moonMask, clamp(ecl * 1.05, 0.0, 1.0)) + corCol * clamp(ecl + 0.15, 0.0, 1.0);
        }
        // Distant Towering Sauropod (Brachiosaurus) Silhouettes & Prehistoric Volcanic Horizon!
        if (rd.y >= -0.02 && rd.y < 0.16) {
            float azD = atan(rd.x, rd.z);
            float dinoSil = 0.0;
            int nD = (u_max_steps > 0) ? 3 : 0;
            for (int di = 0; di < nD; di++) {
                float fdi = float(di);
                float baseAz = -0.48 + fdi * 0.44 + 0.02 * sin(tNow * 0.15 + fdi);
                float dx = azD - baseAz;
                float bodyH = 0.042 * exp(-pow(dx * 22.0, 2.0));
                float neckH = 0.105 * exp(-pow((dx - 0.032) * 58.0, 2.0));
                float headH = 0.114 * exp(-pow((dx - 0.044) * 78.0, 2.0));
                float tailH = 0.028 * exp(-pow((dx + 0.052) * 26.0, 2.0));
                float hSil = max(max(bodyH, neckH), max(headH, tailH));
                dinoSil = max(dinoSil, smoothstep(hSil + 0.004, hSil - 0.003, rd.y));
            }
            sky = mix(sky, vec3(0.015, 0.012, 0.020), dinoSil * 0.92);
        }
        // Soaring Quetzalcoatlus Pterosaur Flock Silhouettes Gliding Across the Eclipsed Sky!
        if (rd.y > 0.12 && rd.y < 0.56) {
            float azP = atan(rd.x, rd.z);
            int nP = (u_max_steps > 0) ? 5 : 0;
            for (int pi = 0; pi < nP; pi++) {
                float fpi = float(pi);
                float pAz = mod(fpi * 0.27 - 0.52 + tNow * (0.045 + 0.008 * fpi) + 1.5, 3.0) - 1.5;
                float pEl = 0.22 + 0.06 * fpi + 0.018 * sin(tNow * 1.6 + fpi * 2.1);
                vec2 dp = vec2(azP - pAz, rd.y - pEl);
                float wingCurve = abs(dp.x) * 0.22 - 0.0045 * sin(tNow * 4.5 + fpi * 1.7) * abs(dp.x);
                float wing = smoothstep(0.0045, 0.001, abs(dp.y - wingCurve)) * smoothstep(0.038, 0.012, abs(dp.x));
                sky = mix(sky, vec3(0.012, 0.010, 0.018), wing * 0.92);
            }
        }
    }
    // 4. VALKYRIE ELYSIUM: Glamorous Golden-Rose Mediterranean-Future Riviera Sunset!
    else if (arch >= 3.5 && arch < 4.5) {
        vec3 rivTop = vec3(0.05, 0.12, 0.42);
        vec3 rivMid = vec3(0.68, 0.26, 0.62);
        vec3 rivHor = vec3(1.24, 0.68, 0.52);
        vec3 rivGrad = mix(mix(rivTop, rivMid, smoothstep(0.55, 0.12, rd.y)), rivHor, pow(1.0 - max(rd.y, 0.0), 3.6));
        sky = mix(sky, rivGrad, 0.46);
    }
    // 5. CERN LHC: 27 km Superconducting Ring + 4 Detector Caverns (ATLAS, ALICE QGP, CMS 3.8T, LHCb) + Tunnel Arches!
    else if (arch >= 4.5 && arch < 5.5) {
        float beamE = clamp(u_cosmos_life.y, 0.0, 1.0);
        float lumiN = clamp(u_cosmos_life.z, 0.0, 1.0);
        float permitF = clamp(u_cosmos_life.w, 0.0, 1.0);
        float cavFrac = max(0.0, arch - 5.0);
        float tunOn = step(0.03, mod(cavFrac + 0.005, 0.10));
        sky = mix(sky, mix(vec3(0.014, 0.032, 0.095), vec3(0.08, 0.22, 0.48), owH), 0.52);
        vec3 aAxis = normalize(vec3(0.04, 0.34, 0.939));
        vec3 aRight = normalize(cross(vec3(0.0, 1.0, 0.0), aAxis));
        vec3 aUp = cross(aAxis, aRight);
        float aDot = dot(rd, aAxis);
        if (aDot > 0.30) {
            vec2 ap = vec2(dot(rd, aRight), dot(rd, aUp)) / max(0.35, aDot);
            float ar = length(ap);
            float aa = atan(ap.y, ap.x);
            float rings = smoothstep(0.008, 0.002, abs(ar - 0.09))
                        + smoothstep(0.008, 0.002, abs(ar - 0.17))
                        + smoothstep(0.009, 0.002, abs(ar - 0.26))
                        + smoothstep(0.010, 0.002, abs(ar - 0.36));
            float octC = smoothstep(0.985, 0.998, abs(cos(aa * 4.0 + tNow * 0.12))) * smoothstep(0.08, 0.10, ar) * smoothstep(0.37, 0.35, ar);
            float spray = smoothstep(0.992, 0.999, abs(cos(aa * 6.0 - tNow * 1.6))) * exp(-ar * 4.5) * (0.55 + 1.25 * lumiN) * permitF;
            vec3 cBase = (cavFrac > 0.07 && cavFrac < 0.17) ? vec3(1.65, 0.78, 0.18)
                       : ((cavFrac >= 0.17 && cavFrac < 0.27) ? vec3(1.58, 0.28, 0.76)
                       : ((cavFrac >= 0.27) ? vec3(0.72, 0.44, 1.68) : vec3(0.24, 0.76, 1.55)));
            vec3 detCol = mix(cBase, vec3(1.48, 0.32, 0.72), 0.5 + 0.5 * sin(aa * 2.0 + tNow));
            vec3 sprayCol = (cavFrac > 0.07 && cavFrac < 0.17) ? vec3(1.85, 0.65, 0.18) : vec3(1.65, 1.28, 0.42);
            // Tunnel walk-through concentric dipole arch ribs when tunnel_walk_mode is active
            float archRibs = smoothstep(0.88, 0.98, sin(ar * 32.0 - tNow * 2.8)) * smoothstep(0.18, 0.55, ar) * tunOn;
            sky += (detCol * (rings * 0.55 + octC * 0.42 + archRibs * 0.48) * (0.45 + 0.85 * beamE) + sprayCol * spray) * smoothstep(0.02, 0.16, rd.y);
        }
    }
    // 6. NUCLEAR REACTOR: Twin Hyperbolic Cooling Towers, Containment Dome & Cherenkov Cobalt Zenith!
    else if (arch >= 5.5 && arch < 6.5) {
        float chGlow = clamp(u_cosmos_life.y, 0.0, 1.3);
        float scramF = clamp(u_cosmos_life.w, 0.0, 1.0);
        vec3 rxZen = mix(vec3(0.010, 0.042, 0.145), vec3(0.14, 0.03, 0.02), scramF * 0.55);
        vec3 rxHor = mix(vec3(0.08, 0.36, 0.78) * (0.5 + 0.7 * chGlow), vec3(0.88, 0.28, 0.14), scramF * 0.70);
        sky = mix(sky, mix(rxZen, rxHor, owH), 0.54);
        // Silhouetted twin hyperbolic cooling towers + central containment dome on forward horizon
        if (rd.y >= -0.02 && rd.y < 0.32) {
            float azR = atan(rd.x, rd.z);
            // Left & right hyperbolic cooling towers at az = -0.34 and +0.34
            float tL = abs(azR + 0.34);
            float tR = abs(azR - 0.34);
            float waistY = max(0.0, rd.y) / 0.13;
            float hypW = 0.052 + 0.022 * pow(waistY - 0.72, 2.0);
            float towerSil = max(
                smoothstep(hypW + 0.004, hypW - 0.003, tL),
                smoothstep(hypW + 0.004, hypW - 0.003, tR)
            ) * smoothstep(0.14, 0.125, rd.y);
            // Central cylindrical containment dome at az = 0.0
            float domeH = 0.075 + 0.048 * sqrt(max(0.0, 1.0 - pow(min(1.0, abs(azR) / 0.085), 2.0)));
            float domeSil = smoothstep(0.088, 0.080, abs(azR)) * smoothstep(domeH + 0.004, domeH - 0.003, rd.y);
            sky = mix(sky, vec3(0.025, 0.036, 0.055), max(towerSil, domeSil) * 0.92);
            // Illuminated clean water-vapor plumes drifting gently from both cooling towers
            float pDrift = 0.025 * sin(tNow * 0.45 + rd.y * 12.0);
            float plumeL = exp(-pow((azR + 0.34 - pDrift) * 18.0, 2.0)) * smoothstep(0.11, 0.16, rd.y) * smoothstep(0.30, 0.17, rd.y);
            float plumeR = exp(-pow((azR - 0.34 - pDrift) * 18.0, 2.0)) * smoothstep(0.11, 0.16, rd.y) * smoothstep(0.30, 0.17, rd.y);
            vec3 plumeCol = mix(vec3(0.45, 0.72, 1.08), vec3(1.15, 0.48, 0.32), scramF * 0.65);
            sky += plumeCol * (plumeL + plumeR) * (0.28 + 0.42 * chGlow);
        }
    }
    // 7. ITER TOKAMAK: Glowing D-Shaped Burning D-T Plasma Torus & 18 Nb3Sn TF Coils!
    else if (arch >= 6.5 && arch < 7.5) {
        float qNorm = clamp(u_cosmos_life.y, 0.0, 1.2);
        float btNorm = clamp(u_cosmos_life.z, 0.0, 1.0);
        float quenchF = clamp(u_cosmos_life.w, 0.0, 1.0);
        vec3 tkZen = mix(vec3(0.032, 0.014, 0.088), vec3(0.14, 0.025, 0.02), quenchF * 0.65);
        vec3 tkHor = mix(vec3(0.42, 0.12, 0.48) * (0.55 + 0.55 * qNorm), vec3(0.85, 0.22, 0.16), quenchF * 0.75);
        sky = mix(sky, mix(tkZen, tkHor, owH), 0.54);
        vec3 tAxis = normalize(vec3(0.02, 0.32, 0.947));
        vec3 tR = normalize(cross(vec3(0.0, 1.0, 0.0), tAxis));
        vec3 tU = cross(tAxis, tR);
        float tDot = dot(rd, tAxis);
        if (tDot > 0.30) {
            vec2 tp = vec2(dot(rd, tR), dot(rd, tU)) / max(0.35, tDot);
            float tr = length(vec2(tp.x * 0.85, tp.y * 1.18));
            float ta = atan(tp.y, tp.x);
            // Nested Solovev Grad-Shafranov magnetic flux surfaces + toroidal burning ring
            float torusBand = exp(-pow((tr - 0.22) * 14.0, 2.0));
            float coreFlux = exp(-pow((tr - 0.22) * 32.0, 2.0)) * (0.75 + 0.25 * sin(ta * 6.0 - tNow * 3.2));
            float coils18 = smoothstep(0.95, 0.995, abs(cos(ta * 9.0))) * smoothstep(0.12, 0.16, tr) * smoothstep(0.34, 0.30, tr);
            vec3 plasmaCol = mix(vec3(1.55, 0.28, 0.92), vec3(0.36, 0.84, 1.75), 0.45 + 0.45 * sin(ta * 3.0 + tNow * 1.8));
            vec3 mgiAlert = vec3(1.65, 0.32, 0.18) * quenchF * (0.5 + 0.5 * sin(tNow * 6.5));
            sky += (plasmaCol * (torusBand * 0.65 + coreFlux * 0.95) * (0.35 + 0.95 * qNorm) * (1.0 - 0.78 * quenchF)
                 + vec3(0.36, 0.74, 1.25) * coils18 * (0.35 + 0.65 * btNorm) + mgiAlert * torusBand) * smoothstep(0.02, 0.16, rd.y);
        }
    }
    // 8. LIGO OBSERVATORY: Einstein Spacetime Quadrupole Wavefront & Binary Inspiral Horizon!
    else if (arch >= 7.5 && arch < 8.5) {
        float strainN = clamp(u_cosmos_life.y, 0.0, 1.2);
        float sqNorm = clamp(u_cosmos_life.z, 0.0, 1.0);
        float lockF = clamp(u_cosmos_life.w, 0.0, 1.0);
        sky = mix(sky, mix(vec3(0.008, 0.024, 0.048), vec3(0.04, 0.16, 0.24), owH), 0.52);
        vec3 lAxis = normalize(vec3(-0.04, 0.34, 0.939));
        vec3 lR = normalize(cross(vec3(0.0, 1.0, 0.0), lAxis));
        vec3 lU = cross(lAxis, lR);
        float lDot = dot(rd, lAxis);
        if (lDot > 0.30) {
            vec2 lp = vec2(dot(rd, lR), dot(rd, lU)) / max(0.35, lDot);
            float lr = length(lp);
            float la = atan(lp.y, lp.x);
            // Twin inspiraling binary black holes + spiral quadrupole strain waves
            float spiral = smoothstep(0.45, 0.98, cos(2.0 * la - lr * 26.0 + tNow * 3.8)) * exp(-lr * 3.4) * smoothstep(0.03, 0.09, lr);
            float crossAxis = (smoothstep(0.006, 0.001, abs(lp.x)) + smoothstep(0.006, 0.001, abs(lp.y))) * smoothstep(0.38, 0.06, lr);
            vec3 gwCol = mix(vec3(0.18, 0.94, 0.80), vec3(0.34, 0.72, 1.65), sqNorm);
            sky += (gwCol * (spiral * (0.45 + 0.95 * strainN) + crossAxis * 0.42) * lockF) * smoothstep(0.02, 0.16, rd.y);
        }
    }

    // Living Universe Ambient Sky-Flocks on Habitable Worlds (Glyph-Moths, Sky-Flocks, Shearwaters)
    if (lifeD > 0.7 && arch != 3.0 && rd.y > 0.14 && rd.y < 0.52) {
        float azB = atan(rd.x, rd.z);
        int nB = (u_max_steps > 0) ? 4 : 0;
        for (int bi = 0; bi < nB; bi++) {
            float fbi = float(bi);
            float bAz = mod(fbi * 0.36 - 0.6 + tNow * (0.04 + 0.007 * fbi) + 1.4, 2.8) - 1.4;
            float bEl = 0.20 + 0.055 * fbi + 0.015 * sin(tNow * 2.1 + fbi * 1.9);
            vec2 db = vec2(azB - bAz, rd.y - bEl);
            float flap = 0.003 * sin(tNow * 6.5 + fbi * 2.3);
            float bird = smoothstep(0.0032, 0.0008, abs(db.y - abs(db.x) * (0.28 + flap * 30.0))) * smoothstep(0.022, 0.006, abs(db.x));
            vec3 bCol = (arch > 0.5 && arch < 1.5) ? vec3(1.35, 0.96, 0.38)
                      : ((arch >= 1.5 && arch < 2.5) ? mix(vec3(0.28, 0.76, 1.35), vec3(1.35, 0.34, 0.62), mod(fbi, 2.0))
                      : vec3(1.08, 0.96, 0.88));
            sky = mix(sky, bCol, bird * 0.78);
        }
    }
    return sky;
}

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float d = (NoH * a2 - NoH) * NoH + 1.0;
    return a2 * INV_PI / max(d * d, 1e-6);
}

float V_SmithGGX_Hammon(float NoV, float NoL, float a) {
    return 0.5 / max(mix(2.0 * NoL * NoV, NoL + NoV, a), 1e-5);
}

float sdCapsule(vec3 p, vec3 a, vec3 b, float r) {
    vec3 pa = p - a, ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h) - r;
}

float sdRoundBox(vec3 p, vec3 b, float r) {
    vec3 q = abs(p) - b;
    return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r;
}

float sdTorus(vec3 p, vec2 t) {
    vec2 q = vec2(length(p.xz) - t.x, p.y);
    return length(q) - t.y;
}

float sdOctahedron(vec3 p, float s) {
    p = abs(p);
    return (p.x + p.y + p.z - s) * 0.57735027;
}

vec3 sampleStarSky(vec3 rd) {
    vec3 col = vec3(0.003, 0.005, 0.011);
    if (u_star_ready > 0) {
        vec2 su = vec2(atan(rd.x, rd.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(rd.y, -1.0, 1.0)) / PI);
        col += textureLod(u_star_tex, su, 0.0).rgb * 1.45;
    }
    // Delicate Milky Way galactic band tilted across deep sky
    float gal = exp(-abs(dot(rd, normalize(vec3(0.42, 0.78, -0.46)))) * 6.5);
    float dust = fbm3(vec2(atan(rd.x, rd.z) * 3.2, rd.y * 4.5));
    col += vec3(0.022, 0.032, 0.062) * gal * (0.45 + 0.55 * dust);

    // Two-octave crisp sub-pixel circular pinpoint stars with Planck blackbody temperatures (ZERO square pixels!)
    vec2 sp = vec2(atan(rd.x, rd.z), asin(clamp(rd.y, -1.0, 1.0)));
    float cosLat = max(0.25, cos(sp.y));
    vec2 g1 = vec2(sp.x * cosLat, sp.y) * 84.0;
    vec2 c1 = floor(g1);
    vec2 f1 = fract(g1) - 0.5;
    float h1 = hash12(c1);
    if (h1 > 0.86) {
        vec2 jit = (vec2(hash12(c1 + 17.3), hash12(c1 + 41.7)) - 0.5) * 0.58;
        float d1 = length(f1 - jit);
        float twink = 0.86 + 0.14 * sin(u_time * (1.8 + 2.4 * hash12(c1 + 5.7)) + h1 * 62.8);
        float br = pow((h1 - 0.86) / 0.14, 3.2) * 2.2 * twink;
        float core = exp(-d1 * d1 * 180.0);
        vec3 sCol = mix(vec3(0.68, 0.82, 1.0), vec3(1.0, 0.82, 0.64), hash12(c1 + 91.1));
        col += sCol * core * br;
    }
    vec2 g2 = vec2(sp.x * cosLat, sp.y) * 168.0 + vec2(13.7, 7.1);
    vec2 c2 = floor(g2);
    vec2 f2 = fract(g2) - 0.5;
    float h2 = hash12(c2);
    if (h2 > 0.90) {
        vec2 jit2 = (vec2(hash12(c2 + 11.1), hash12(c2 + 29.9)) - 0.5) * 0.56;
        float d2 = length(f2 - jit2);
        float br2 = pow((h2 - 0.90) / 0.10, 2.8) * 1.15;
        col += vec3(0.84, 0.90, 1.0) * exp(-d2 * d2 * 210.0) * br2;
    }
    return col;
}

vec3 renderTwilightAurora(vec3 rd) {
    if (rd.y <= 0.02) return vec3(0.0);
    float aMult = clamp(u_studio_atmo.y, 0.0, 2.8);
    if (aMult < 0.01) return vec3(0.0);
    vec3 c1 = (u_studio_exhaust.w > 0.5) ? u_studio_acc1.xyz : vec3(0.231, 0.510, 0.965);
    vec3 c2 = (u_studio_exhaust.w > 0.5) ? u_studio_acc2.xyz : vec3(0.925, 0.282, 0.600);
    vec3 acc = vec3(0.0);
    // 3-layer pleated volumetric geomagnetic Aurora ribbon curtains with vertical ionospheric striation!
    for (int i = 0; i < 3; i++) {
        float fi = float(i);
        float alt = 0.24 + fi * 0.14;
        vec2 ap = rd.xz / (rd.y + alt);
        float wave = sin(ap.x * (1.45 + fi * 0.42) + sin(ap.y * (1.15 + fi * 0.30) + u_time * (0.24 - fi * 0.04)) * 1.65 + u_time * (0.14 + fi * 0.05) + fi * 2.1);
        float fold = exp(-abs(wave) * (4.8 + fi * 1.4));
        float rays = 0.55 + 0.45 * pow(0.5 + 0.5 * sin(ap.x * (13.0 + fi * 5.0) + ap.y * 4.0 + u_time * (0.85 - fi * 0.15)), 2.0);
        float envY = smoothstep(0.05, 0.22 + fi * 0.06, rd.y) * exp(-max(0.0, rd.y - 0.12) * (2.2 + fi * 0.45));
        // Altitude ionospheric spectrum: Sapphire/Emerald base -> Silver-Pearl core -> Nuclide Pink 630nm upper fringe
        vec3 layerCol = mix(c1 * 1.20, vec3(0.86, 0.92, 1.00), smoothstep(0.10, 0.26, rd.y) * 0.45);
        layerCol = mix(layerCol, c2 * 1.25, smoothstep(0.16, 0.46, rd.y));
        acc += layerCol * fold * rays * envY * (0.42 - fi * 0.08);
    }
    // Delicate periodic twilight shooting-star meteor streak gliding across upper cosmos
    float mCycle = fract(u_time * 0.115);
    if (mCycle < 0.16 && rd.y > 0.20) {
        float mProg = mCycle / 0.16;
        vec2 mOrig = vec2(-0.42, 0.54) + vec2(0.58, -0.22) * mProg;
        vec2 mDir = normalize(vec2(0.58, -0.22));
        vec2 rProj = vec2(atan(rd.x, max(0.05, rd.z)), rd.y);
        vec2 rel = rProj - mOrig;
        float along = dot(rel, mDir);
        float perp = length(rel - mDir * along);
        float tail = smoothstep(-0.18, 0.0, along) * smoothstep(0.012, 0.0, along);
        float mFade = sin(mProg * PI);
        acc += vec3(0.95, 0.97, 1.00) * exp(-perp * perp * 68000.0) * tail * mFade * 2.2;
    }
    return acc * aMult;
}

// Sculpted Physical 3D GEM-N Studio Terminal Kiosk SDF (2.1m tall Obsidian Monolith + Proud Glowing Screen + Triad Bar!)
vec2 sdGemNKiosk(vec3 p) {
    float bK = length(p - vec3(0.0, 1.05, 0.0)) - 1.55;
    if (bK > 0.18) return vec2(bK, 40.0);
    float dBase = sdRoundBox(p - vec3(0.0, 0.09, 0.0), vec3(0.64, 0.09, 0.44), 0.04);
    float dTrimB = sdRoundBox(p - vec3(0.0, 0.18, 0.0), vec3(0.56, 0.014, 0.36), 0.01);
    float dStem = sdRoundBox(p - vec3(0.0, 0.78, 0.10), vec3(0.24, 0.68, 0.15), 0.045);
    vec3 qScr = p - vec3(0.0, 1.48, -0.02);
    qScr.yz = rot2(0.24) * qScr.yz;
    // Frame front sits at z = -0.072; proud animated glass sits at z = -0.095 so screen is 100% visible!
    float dFrame = sdRoundBox(qScr, vec3(0.69, 0.45, 0.042), 0.030);
    float dGlass = sdRoundBox(qScr - vec3(0.0, -0.01, -0.068), vec3(0.61, 0.36, 0.015), 0.012);
    // 3-segment Nuclide Optical Triad LED header bar (Blue | Silver | Pink) cleanly proud across top bezel!
    float dBarB  = sdRoundBox(qScr - vec3(-0.40, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBarW  = sdRoundBox(qScr - vec3( 0.00, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBarP  = sdRoundBox(qScr - vec3( 0.40, 0.415, -0.074), vec3(0.19, 0.018, 0.014), 0.008);
    float dBody = min(min(dBase, dStem), dFrame);
    vec2 res = vec2(dBody, 40.0);
    if (dTrimB < res.x) res = vec2(dTrimB, 42.0);
    if (dGlass < res.x) res = vec2(dGlass, 47.2);
    if (dBarB  < res.x) res = vec2(dBarB,  42.0);
    if (dBarW  < res.x) res = vec2(dBarW,  44.0);
    if (dBarP  < res.x) res = vec2(dBarP,  43.0);
    return res;
}

// 8 Live User-Spawnable GPU-Raymarched 3D Structures (In-Game GEM-N World Studio Builder!)
vec2 sdStudioProp(vec3 p, float kindId, float colIdx, float simTime) {
    float accMat = (colIdx < 0.5) ? 42.0 : ((colIdx < 1.5) ? 43.0 : 44.0);
    if (kindId < 0.5) {
        // 0: Crystal Geodesic Bio-Dome (R=3.6m)
        float dDome = max(length(p / vec3(1.0, 0.88, 1.0)) * 0.88 - 3.4 * 0.88, -p.y);
        float dRim = sdTorus(p - vec3(0.0, 0.25, 0.0), vec2(3.45, 0.28));
        float dRing = sdTorus(p - vec3(0.0, 0.52, 0.0), vec2(3.42, 0.07));
        vec2 r = vec2(dDome, 49.0);
        if (dRim < r.x) r = vec2(dRim, 40.0);
        if (dRing < r.x) r = vec2(dRing, accMat);
        return r;
    } else if (kindId < 1.5) {
        // 1: Obsidian Monolith Spire + Floating Neon Halo Ring (8.5m tall)
        float yN = clamp(p.y / 8.2, 0.0, 1.0);
        float wB = mix(1.05, 0.22, yN);
        vec3 qT = p; qT.xz = rot2(yN * 0.85) * qT.xz;
        float dSp = sdRoundBox(qT - vec3(0.0, 4.1, 0.0), vec3(wB, 4.1, wB * 0.85), 0.14) * 0.72;
        vec3 qH = p - vec3(0.0, 5.4 + 0.22 * sin(simTime * 1.8), 0.0);
        qH.xy = rot2(0.24 * sin(simTime * 0.9)) * qH.xy;
        float dH = sdTorus(qH, vec2(1.45, 0.085));
        float dCap = sdOctahedron(p - vec3(0.0, 8.65 + 0.12 * cos(simTime * 2.1), 0.0), 0.36);
        vec2 r = vec2(dSp, 40.0);
        if (dH < r.x) r = vec2(dH, accMat);
        if (dCap < r.x) r = vec2(dCap, 44.0);
        return r;
    } else if (kindId < 2.5) {
        // 2: Plasma Hearth Fire-Bowl
        float dPed = max(length(p.xz) - 1.15, abs(p.y - 0.34) - 0.34);
        float dFire = length((p - vec3(0.0, 0.76, 0.0)) / vec3(0.75, 0.34, 0.75)) * 0.34 - 0.34;
        float dRing = sdTorus(p - vec3(0.0, 0.66, 0.0), vec2(1.12, 0.05));
        vec2 r = vec2(dPed, 40.0);
        if (dFire < r.x) r = vec2(dFire, 45.0);
        if (dRing < r.x) r = vec2(dRing, accMat);
        return r;
    } else if (kindId < 3.5) {
        // 3: Mini Holo-Orrery Table
        float dPed = max(length(p.xz) - 0.95, abs(p.y - 0.42) - 0.42);
        vec3 qo = p - vec3(0.0, 1.55 + 0.07 * sin(simTime * 2.0), 0.0);
        qo.xz = rot2(simTime * 0.75) * qo.xz;
        float dSun = length(qo) - 0.18;
        float dR1 = sdTorus(qo, vec2(0.72, 0.025));
        vec3 qp1 = vec3(cos(simTime * 1.9) * 0.72, 0.0, sin(simTime * 1.9) * 0.72);
        float dP1 = length(qo - qp1) - 0.09;
        vec2 r = vec2(dPed, 40.0);
        if (dSun < r.x) r = vec2(dSun, 45.0);
        if (dR1 < r.x) r = vec2(dR1, 47.0);
        if (dP1 < r.x) r = vec2(dP1, accMat);
        return r;
    } else if (kindId < 4.5) {
        // 4: Levitating Quantum Crystal inside Orbital Ring
        float dBase = max(length(p.xz) - 0.85, abs(p.y - 0.16) - 0.16);
        vec3 qc = p - vec3(0.0, 2.25 + 0.24 * sin(simTime * 1.9), 0.0);
        qc.xz = rot2(simTime * 0.85) * qc.xz;
        float dCry = sdOctahedron(qc, 0.78);
        vec3 qr = p - vec3(0.0, 2.25, 0.0);
        qr.xy = rot2(0.42 + simTime * 0.4) * qr.xy;
        float dRg = sdTorus(qr, vec2(1.32, 0.055));
        vec2 r = vec2(dBase, 40.0);
        if (dCry < r.x) r = vec2(dCry, 44.0);
        if (dRg < r.x) r = vec2(dRg, accMat);
        return r;
    } else if (kindId < 5.5) {
        // 5: Sleek Monolithic Obsidian Lounge Bench
        float dSeat = sdRoundBox(p - vec3(0.0, 0.44, 0.0), vec3(1.45, 0.11, 0.46), 0.05);
        float dLegs = sdRoundBox(vec3(abs(p.x) - 1.05, p.y - 0.20, p.z), vec3(0.14, 0.20, 0.36), 0.04);
        float dTrim = sdRoundBox(p - vec3(0.0, 0.33, -0.44), vec3(1.35, 0.025, 0.025), 0.01);
        vec2 r = vec2(min(dSeat, dLegs), 46.0);
        if (dTrim < r.x) r = vec2(dTrim, accMat);
        return r;
    } else if (kindId < 6.5) {
        // 6: Nuclide Optical Triad Beacon Monument (Dark Obsidian Frame + 3 Distinct Blue|Silver|Pink Bars!)
        float dBase = sdRoundBox(p - vec3(0.0, 0.22, 0.0), vec3(0.76, 0.22, 0.46), 0.05);
        float dArchL = sdRoundBox(p - vec3(-0.62, 1.95, 0.0), vec3(0.075, 1.78, 0.14), 0.03);
        float dArchR = sdRoundBox(p - vec3( 0.62, 1.95, 0.0), vec3(0.075, 1.78, 0.14), 0.03);
        float dArchT = sdRoundBox(p - vec3( 0.00, 3.75, 0.0), vec3(0.70, 0.085, 0.15), 0.03);
        float dFrame = min(min(dBase, dArchL), min(dArchR, dArchT));
        float dB = sdRoundBox(p - vec3(-0.32, 1.98, 0.0), vec3(0.048, 1.52, 0.048), 0.02);
        float dW = sdRoundBox(p - vec3( 0.00, 2.02, 0.0), vec3(0.048, 1.58, 0.048), 0.02);
        float dP = sdRoundBox(p - vec3( 0.32, 1.98, 0.0), vec3(0.048, 1.52, 0.048), 0.02);
        vec2 r = vec2(dFrame, 40.0);
        if (dB < r.x) r = vec2(dB, 42.0);
        if (dW < r.x) r = vec2(dW, 44.0);
        if (dP < r.x) r = vec2(dP, 43.0);
        return r;
    } else if (kindId < 7.5) {
        // 7: Extra GEM-N Obsidian Glass Terminal Kiosk / Lounge Plaza
        return sdGemNKiosk(p);
    } else if (kindId >= 15.5 && kindId < 16.5) {
        // 16: CERN LHC Collider Ring & Point 1 ATLAS Superconducting Toroid (buildable on any planet!)
        float dRing = sdTorus(p - vec3(0.0, 1.25, 0.0), vec2(3.65, 0.42));
        float dBeam1 = sdTorus(p - vec3(0.0, 1.38, 0.0), vec2(3.65, 0.11));
        float dBeam2 = sdTorus(p - vec3(0.0, 1.12, 0.0), vec2(3.65, 0.11));
        // Point 1 ATLAS cylindrical cavern + rotating toroidal muon core at center
        vec3 qa = p - vec3(0.0, 1.95, 0.0);
        qa.xz = rot2(simTime * 0.55) * qa.xz;
        float dDet = max(length(qa.xy) - 1.35, abs(qa.z) - 1.85);
        float dCore = sdOctahedron(qa, 0.65);
        vec2 r = vec2(min(dRing, dDet), 40.0);
        if (dBeam1 < r.x) r = vec2(dBeam1, 42.0);
        if (dBeam2 < r.x) r = vec2(dBeam2, 43.0);
        if (dCore < r.x) r = vec2(dCore, 44.0);
        return r;
    } else if (kindId >= 16.5 && kindId < 17.5) {
        // 17: Nuclear Reactor PWR Containment Dome, Cherenkov Core Pool & Cooling Stack (buildable anywhere!)
        float dDomeCyl = max(length(p.xz) - 2.35, abs(p.y - 1.85) - 1.85);
        float dDomeCap = max(length(p - vec3(0.0, 3.65, 0.0)) - 2.35, -(p.y - 3.65));
        float dDome = min(dDomeCyl, dDomeCap);
        float dCher = sdTorus(p - vec3(0.0, 1.45, 0.0), vec2(2.42, 0.18));
        vec3 qt = p - vec3(3.15, 0.0, -1.25);
        float yT = clamp(qt.y / 4.8, 0.0, 1.0);
        float radT = 0.72 + 0.34 * pow(yT - 0.68, 2.0);
        float dTower = max(length(qt.xz) - radT, abs(qt.y - 2.4) - 2.4);
        float dRim = sdTorus(qt - vec3(0.0, 4.78, 0.0), vec2(0.78, 0.08));
        vec2 r = vec2(min(dDome, dTower), 40.0);
        if (dCher < r.x) r = vec2(dCher, 42.0);
        if (dRim < r.x) r = vec2(dRim, 44.0);
        return r;
    } else if (kindId >= 17.5 && kindId < 18.5) {
        // 18: ITER Tokamak D-T Fusion Torus Vessel & Solenoid Core (buildable anywhere!)
        float dCryo = max(length(p.xz) - 3.35, abs(p.y - 1.65) - 1.65);
        float dPlasma = sdTorus(p - vec3(0.0, 1.95, 0.0), vec2(2.45, 0.62));
        float dSol = max(length(p.xz) - 0.72, abs(p.y - 2.05) - 2.05);
        float dRingTop = sdTorus(p - vec3(0.0, 3.25, 0.0), vec2(2.85, 0.14));
        vec2 r = vec2(min(dCryo, dSol), 40.0);
        if (dPlasma < r.x) r = vec2(dPlasma, 43.0);
        if (dRingTop < r.x) r = vec2(dRingTop, 42.0);
        return r;
    } else if (kindId >= 18.5) {
        // 19: LIGO 4 km Laser Interferometer L-Arm Vacuum Chamber & Beam Splitter (buildable anywhere!)
        float dHub = max(length(p.xz) - 1.45, abs(p.y - 1.15) - 1.15);
        float dArmX = sdRoundBox(p - vec3(2.4, 0.72, 0.0), vec3(2.2, 0.24, 0.24), 0.08);
        float dArmZ = sdRoundBox(p - vec3(0.0, 0.72, 2.4), vec3(0.24, 0.24, 2.2), 0.08);
        float dLaser = min(
            sdRoundBox(p - vec3(2.4, 1.05, 0.0), vec3(2.2, 0.06, 0.06), 0.02),
            sdRoundBox(p - vec3(0.0, 1.05, 2.4), vec3(0.06, 0.06, 2.2), 0.02)
        );
        vec2 r = vec2(min(dHub, min(dArmX, dArmZ)), 40.0);
        if (dLaser < r.x) r = vec2(dLaser, 44.0);
        return r;
    } else {
        // 8..15: Compact Parametric Colony Module SDFs (Mesa-safe fast link, zero helper bloat)
        float mIdx = floor(kindId + 0.5);
        bool isDome = (abs(mIdx - 8.0) < 0.5 || abs(mIdx - 11.0) < 0.5);
        bool isPad = (abs(mIdx - 10.0) < 0.5 || abs(mIdx - 14.0) < 0.5);
        bool isMast = (abs(mIdx - 12.0) < 0.5);
        float rad = (abs(mIdx - 10.0) < 0.5) ? 4.1 : ((abs(mIdx - 14.0) < 0.5) ? 3.1 : (isDome ? 3.4 : (isMast ? 0.52 : 1.75)));
        float hgt = isPad ? 0.22 : (isMast ? 5.6 : 2.8);
        float dCore = isDome
            ? max(length(p) - rad, -p.y)
            : max(length(p.xz) - rad, abs(p.y - hgt * 0.5) - hgt * 0.5);
        float ringR = isMast ? 1.35 : rad * 0.96;
        float ringY = isPad ? 0.24 : (isMast ? 5.25 : hgt * 0.72);
        float dRing = max(abs(length(p.xz) - ringR) - 0.14, abs(p.y - ringY) - 0.12);
        return (dRing < dCore) ? vec2(dRing, accMat) : vec2(dCore, isDome ? 49.0 : 40.0);
    }
}

// Sculpted Parked Multi-Gen Fighter SDF on Pad Alpha (morphs live from F-15EX -> MiG-41 PAK DP!)
// Returns vec2(dist, subMat: 0=hull, 1=canopy, 2=afterburner_core)
vec2 sdParkedF35X(vec3 p) {
    float bShip = length(p) - 8.2;
    if (bShip > 0.25) return vec2(bShip, 0.0);
    float fLen = max(0.85, u_fleet_geom.x);
    float fSwp = max(0.45, u_fleet_geom.y);
    float tMd  = u_fleet_geom.z;
    float eSty = max(1.0, u_fleet_geom.w);
    vec3 pn = vec3(p.x, p.y, p.z / fLen);
    vec3 ps = vec3(abs(p.x), p.y, pn.z);
    // Tapered stealth / hypersonic dart fuselage (nose at +Z, tail at -Z)
    float zN = clamp((5.1 - pn.z) / 9.1, 0.0, 1.0);
    float nTap = smoothstep(0.0, 0.36, zN);
    float tTap = 1.0 - (eSty >= 1.75 ? 0.14 : 0.30) * smoothstep(0.74, 1.0, zN);
    float hW = (0.10 + (eSty >= 1.75 ? 1.05 : 0.92) * nTap) * tTap;
    float hH = (0.07 + 0.34 * nTap) * (1.0 - 0.22 * smoothstep(0.78, 1.0, zN));
    float dBody = sdRoundBox(vec3(ps.x, p.y - 0.44, pn.z - 0.55), vec3(hW, hH, 4.45), 0.09);
    float chine = abs(p.y - 0.42) + ps.x * 0.26 - (hH + 0.24 * nTap);
    dBody = max(dBody, chine);

    // Swept Main Delta Wings
    float wSp = clamp(ps.x / 4.55, 0.0, 1.0);
    float wLeadZ = 1.45 - wSp * (2.55 * fSwp / 0.96);
    float wTrailZ = -1.85 + wSp * 0.22;
    float wMidZ = 0.5 * (wLeadZ + wTrailZ);
    float wHalfZ = max(0.18, 0.5 * (wLeadZ - wTrailZ));
    float wTh = mix(0.105, 0.026, wSp);
    float dWing = sdRoundBox(vec3(ps.x - 2.28, p.y - 0.38 + 0.06 * wSp, pn.z - wMidZ), vec3(2.28, wTh, wHalfZ), 0.025);

    // Swept Aft Stabilators (omitted on Tailless Gen-6 NGAD)
    float dStab = 99.0;
    if (tMd < 2.5) {
        float sSp = clamp((ps.x - 0.45) / 2.1, 0.0, 1.0);
        dStab = sdRoundBox(vec3(ps.x - 1.50, p.y - 0.40, pn.z + 2.85 + sSp * 0.55), vec3(1.05, 0.042, mix(0.55, 0.16, sSp)), 0.020);
    }

    // Generation-Specific Vertical Stabilizers
    float dTail = 99.0;
    if (tMd < 0.5) {
        vec3 pt = vec3(p.x, p.y - 1.15, pn.z + 2.65);
        float fH = clamp((pt.y + 0.65) / 1.35, 0.0, 1.0);
        pt.z += fH * 0.78;
        dTail = sdRoundBox(pt, vec3(0.05, 0.74, mix(0.76, 0.26, fH)), 0.022);
    } else if (tMd < 1.5) {
        vec3 pt = vec3(ps.x - 0.96, p.y - 1.08, pn.z + 2.68);
        float fH = clamp((pt.y + 0.60) / 1.25, 0.0, 1.0);
        pt.z += fH * 0.55;
        dTail = sdRoundBox(pt, vec3(0.045, 0.68, mix(0.74, 0.28, fH)), 0.022);
    } else if (tMd < 2.5) {
        vec3 pt = vec3(ps.x - (u_fleet_spec.x > 6.5 ? 1.12 : 0.88), p.y - 0.96, pn.z + 2.65);
        pt.xy = rot2(-0.42) * pt.xy;
        float fH = clamp((pt.y + 0.55) / 1.15, 0.0, 1.0);
        pt.z += fH * 0.72;
        dTail = sdRoundBox(pt, vec3(0.045, 0.62, mix(0.72, 0.24, fH)), 0.022);
    }

    // Sculpted Bubble Stealth / Armored Hypersonic Canopy
    float dCan = length((pn - vec3(0.0, 0.82, 1.68)) / vec3(0.52, 0.34, 1.58)) * 0.34 - 0.34;
    dCan = max(dCan, -(p.y - 0.54));

    // Single OR Twin Aft Engine Nozzles + Glowing Core
    float nozSep = (eSty >= 1.75) ? ((u_fleet_spec.x > 6.5) ? 0.72 : 0.56) : 0.0;
    float nozRadP = (eSty >= 1.75) ? 0.36 : 0.42;
    vec3 pNozL = vec3(abs(p.x) - nozSep, p.y, pn.z);
    float dNoz  = sdCapsule(pNozL, vec3(0.0, 0.42, -3.55), vec3(0.0, 0.42, -4.32), nozRadP);
    float dCore = length(pNozL - vec3(0.0, 0.42, -4.30)) - (nozRadP * 0.68);

    // Clean Angled Tricycle Landing Gear Struts + Grounded Wheel Pads
    float dGear = min(
        min(sdCapsule(p, vec3(0.0, -1.28, 2.35), vec3(0.0, 0.22, 2.15), 0.085),
            sdRoundBox(p - vec3(0.0, -1.30, 2.38), vec3(0.16, 0.06, 0.24), 0.03)),
        min(sdCapsule(vec3(ps.x, p.y, p.z), vec3(1.52, -1.28, -0.82), vec3(1.18, 0.24, -0.75), 0.095),
            sdRoundBox(vec3(ps.x - 1.52, p.y + 1.30, p.z + 0.82), vec3(0.20, 0.07, 0.28), 0.03))
    );
    float dHull = min(min(min(dBody, dWing), min(dStab, dTail)), min(dNoz, dGear)) * 0.78;
    vec2 res = vec2(dHull, 0.0);
    if (dCan < res.x) res = vec2(dCan, 1.0);
    if (dCore < res.x) res = vec2(dCore, 2.0);
    return res;
}

// IQ Polynomial Smooth Minimum for organic sculpted aerospace armor curves (zero boxy creases!)
float sminAv(float a, float b, float k) {
    float h = clamp(0.5 + 0.5 * (b - a) / max(k, 1e-4), 0.0, 1.0);
    return mix(b, a, h) - k * h * (1.0 - h);
}

// Open Reality All-Women High-Fashion Aerospace Couture Avatar (1.72m, sculpted silhouette + flowing starlight hair + tiara halo!)
// Blue Bloods (Autonomous AI Women) & Red Bloods (Human Women)
// Returns vec2(dist, subMat: 0=couture_suit_and_hair, 1=visor_glass, 2=bloodline_glow_tiara_and_trim)
vec2 sdAvatarWoman(vec3 p, float walkPhase, float speedNorm, float emoteCode, float talkLvl, float simTime) {
    float bAv = length(p - vec3(0.0, 0.92, 0.0)) - 1.32;
    if (bAv > 0.22) return vec2(bAv, 0.0);
    float sitF = (abs(emoteCode - 2.0) < 0.5) ? 1.0 : 0.0;
    float waveF = (abs(emoteCode - 1.0) < 0.5) ? 1.0 : 0.0;
    float breath = 0.010 * sin(simTime * 2.4);
    float stride = sin(walkPhase) * 0.25 * clamp(speedNorm, 0.0, 1.0) * (1.0 - sitF);
    float hipY = mix(0.90, 0.54, sitF);
    float shY  = hipY + 0.48 + breath;
    vec3 pm = vec3(abs(p.x), p.y, p.z);

    // Graceful hourglass couture torso: sculpted hips, slender cinched waist, contoured bodice, delicate collar
    float uY = clamp((p.y - hipY) / 0.48, 0.0, 1.0);
    float waistCurve = 0.142 - 0.042 * sin(uY * 3.14159) + 0.018 * smoothstep(0.60, 1.0, uY);
    float dTorso = sdCapsule(p, vec3(0.0, hipY + 0.02, 0.0), vec3(0.0, shY, 0.0), waistCurve);
    float dHips  = length((p - vec3(0.0, hipY + 0.02, -0.012)) / vec3(0.168, 0.118, 0.128)) * 0.118 - 0.118;
    float dBust  = length((pm - vec3(0.068, hipY + 0.34, 0.088)) / vec3(0.072, 0.066, 0.068)) * 0.066 - 0.066;
    float dNeck  = sdCapsule(p, vec3(0.0, shY - 0.01, 0.0), vec3(0.0, shY + 0.11, 0.008), 0.048);
    float dCollar = sdTorus(p - vec3(0.0, shY + 0.04, 0.008), vec2(0.105, 0.024));
    // Delicate sleek aerodynamic couture capelet shoulders
    vec3 qP = pm - vec3(0.178, shY - 0.01, 0.0);
    qP.xy = rot2(0.28) * qP.xy;
    float dPauld = sdRoundBox(qP, vec3(0.056, 0.042, 0.064), 0.032);
    // Slim starlight thruster pack (-Z)
    float dPack = sdRoundBox(p - vec3(0.0, hipY + 0.31, -0.142), vec3(0.095, 0.155, 0.044), 0.034);
    float dUpper = sminAv(sminAv(sminAv(dTorso, dHips, 0.045), dBust, 0.035), dPauld, 0.028);
    float dBody = min(sminAv(sminAv(dUpper, dNeck, 0.025), dCollar, 0.018), dPack);

    // Sculpted graceful head + crystal visor + animated flowing starlight hair cascade (-Z)
    vec3 headC = vec3(0.0, shY + 0.225, 0.012);
    float dHead = length((p - headC) / vec3(0.116, 0.138, 0.128)) * 0.116 - 0.116;
    float dVisor = length((p - (headC + vec3(0.0, 0.008, 0.054))) / vec3(0.108, 0.072, 0.092)) * 0.072 - 0.072;
    float hairSway = 0.036 * sin(simTime * 2.1 + walkPhase * 0.45) + 0.025 * clamp(speedNorm, 0.0, 1.0);
    float dHairCrown = length((p - (headC + vec3(0.0, 0.022, -0.026))) / vec3(0.128, 0.134, 0.136)) * 0.126 - 0.126;
    float dHairCenter = sdCapsule(p, headC + vec3(0.0, 0.01, -0.08), vec3(hairSway * 0.6, hipY + 0.24, -0.195 - hairSway), 0.086);
    float dHairSide = sdCapsule(pm, headC + vec3(0.092, 0.0, -0.04), vec3(0.135 + abs(hairSway) * 0.4, hipY + 0.30, -0.145 - hairSway * 0.7), 0.058);
    float dHair = sminAv(sminAv(dHairCrown, dHairCenter, 0.042), dHairSide, 0.036);

    // Long graceful sculpted legs + sleek couture flight boots
    vec3 footL = mix(vec3(-0.095, 0.07,  stride), vec3(-0.10, 0.07, 0.40), sitF);
    vec3 kneeL = mix(vec3(-0.095, 0.47,  stride * 0.44), vec3(-0.10, 0.50, 0.32), sitF);
    vec3 footR = mix(vec3( 0.095, 0.07, -stride), vec3( 0.10, 0.07, 0.40), sitF);
    vec3 kneeR = mix(vec3( 0.095, 0.47, -stride * 0.44), vec3( 0.10, 0.50, 0.32), sitF);
    float dLegL = min(
        sminAv(sdCapsule(p, vec3(-0.092, hipY, 0.0), kneeL, 0.074), sdCapsule(p, kneeL, footL, 0.056), 0.022),
        sdRoundBox(p - (footL + vec3(0.0, -0.032, 0.040)), vec3(0.052, 0.038, 0.102), 0.022)
    );
    float dLegR = min(
        sminAv(sdCapsule(p, vec3( 0.092, hipY, 0.0), kneeR, 0.074), sdCapsule(p, kneeR, footR, 0.056), 0.022),
        sdRoundBox(p - (footR + vec3(0.0, -0.032, 0.040)), vec3(0.052, 0.038, 0.102), 0.022)
    );

    // Graceful slender arms + expressive wave / talk gesture
    float talkGest = talkLvl * 0.11 * sin(simTime * 7.2);
    vec3 handL = vec3(-0.228, hipY + 0.06 + talkGest * 0.5, -stride * 0.70 + 0.06 * sitF);
    vec3 handR = mix(
        vec3( 0.228, hipY + 0.06 + talkGest,  stride * 0.70 + 0.06 * sitF),
        vec3( 0.29 + 0.08 * sin(simTime * 7.0), shY + 0.30, 0.14),
        waveF
    );
    float dArmL = sdCapsule(p, vec3(-0.185, shY - 0.04, 0.0), handL, 0.046);
    float dArmR = sdCapsule(p, vec3( 0.185, shY - 0.04, 0.0), handR, 0.046);

    float dArmor = min(min(dBody, sminAv(dHead, dHair, 0.020)), min(min(dLegL, dLegR), min(dArmL, dArmR)));
    // Luminous Bloodline Tiara Halo, Waist Sash Ribbon, Chest Star-Gem & Spine Pulse
    float dTiara = sdTorus(p - (headC + vec3(0.0, 0.108, 0.014)), vec2(0.102, 0.012));
    float dWaistGlow = sdTorus(p - vec3(0.0, hipY + 0.18, 0.0), vec2(0.116, 0.011));
    float dGlowChest = sdRoundBox(p - vec3(0.0, hipY + 0.35, 0.162), vec3(0.036, 0.022, 0.012), 0.008);
    float dGlowSpine = sdRoundBox(p - vec3(0.0, hipY + 0.32, -0.194), vec3(0.018, 0.115, 0.012), 0.007);
    float dGlow = min(min(dTiara, dWaistGlow), min(dGlowChest, dGlowSpine));
    vec2 res = vec2(dArmor, 0.0);
    if (dVisor < res.x + 0.004 && p.z > 0.03) res = vec2(dVisor, 1.0);
    if (dGlow < res.x) res = vec2(dGlow, 2.0);
    return res;
}

vec2 sdAvatarHuman(vec3 p, float walkPhase, float speedNorm, float emoteCode, float talkLvl, float simTime) {
    return sdAvatarWoman(p, walkPhase, speedNorm, emoteCode, talkLvl, simTime);
}

// Fast macro-only SDF for silky 6-step soft penumbra shadows (zero avatar unroll cost!)
float mapHangoutShadow(vec3 q, float siteKind) {
    float d = 1e4;
    vec3 ql = q - vec3(0.0, 0.0, 2.0);
    d = min(d, max(length(ql.xz) - 1.6, abs(ql.y - 0.45) - 0.45));
    vec3 shipA = (siteKind < 0.5) ? vec3(-13.5, 1.4, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.4, -2.0) : vec3(-13.0, 1.4, -1.5));
    d = min(d, length((q - shipA) / vec3(4.2, 1.4, 4.2)) * 1.4 - 1.4);
    for (int i = 0; i < 3; i++) {
        d = min(d, sdCapsule(q - u_hng_comp[i].xyz, vec3(0.0, 0.2, 0.0), vec3(0.0, 1.7, 0.0), 0.28));
    }
    if (u_hng_state.z > 0.5) {
        d = min(d, sdCapsule(q - u_hng_player.xyz, vec3(0.0, 0.2, 0.0), vec3(0.0, 1.7, 0.0), 0.28));
    }
    if (siteKind < 0.5) {
        d = min(d, sdRoundBox(q - vec3(18.0, 12.0, 26.0), vec3(9.0, 12.0, 9.0), 0.8));
    } else if (siteKind < 1.5) {
        d = min(d, length(q - vec3(-22.0, 0.0, 24.0)) - 14.0);
        d = min(d, length(q - vec3( 24.0, 0.0, 20.0)) - 12.5);
    }
    return d;
}

float hangoutSoftShadow(vec3 ro, vec3 rd, float siteKind) {
    float res = 1.0;
    float t = 0.22;
    int maxS = min(8, u_max_steps);
    for (int i = 0; i < maxS; i++) {
        float h = mapHangoutShadow(ro + rd * t, siteKind);
        res = min(res, 5.5 * h / t);
        if (res < 0.12) return 0.12;
        t += clamp(h, 0.28, 3.8);
    }
    return clamp(res, 0.14, 1.0);
}

vec2 mapHangoutWorld(vec3 q, float siteKind, float simTime, int propMask) {
    vec2 best = vec2(1e5, -1.0);

    // 1. CENTRAL HOLO-ORRERY LOUNGE & WARM PLASMA FIRE-BOWL at (0, 0, +2.0)
    vec3 ql = q - vec3(0.0, 0.0, 2.0);
    float bLounge = length(ql - vec3(0.0, 1.5, 0.0)) - 5.2;
    if (bLounge < best.x) {
        if (bLounge < 0.25) {
            float dPed = max(length(ql.xz) - 1.55, abs(ql.y - 0.38) - 0.38);
            float dFire = length((ql - vec3(0.0, 0.88, 0.0)) / vec3(0.95, 0.36, 0.95)) * 0.36 - 0.36;
            if (dPed < best.x) best = vec2(dPed, 40.0);
            if (dFire < best.x) best = vec2(dFire, 45.0);

            vec3 qOrb = ql - vec3(0.0, 1.85 + 0.08 * sin(simTime * 1.9), 0.0);
            qOrb.xz = rot2(simTime * 0.24) * qOrb.xz;
            float dOrrCore = length(qOrb) - 0.20;
            vec3 qR1 = qOrb; qR1.xy = rot2(0.14) * qR1.xy;
            vec3 qR2 = qOrb; qR2.yz = rot2(-0.18 + simTime * 0.16) * qR2.yz;
            float dOrrRings = min(min(sdTorus(qR1, vec2(0.68, 0.018)), sdTorus(qOrb, vec2(1.06, 0.022))), sdTorus(qR2, vec2(1.48, 0.018)));
            // All 7 Real TRAPPIST-1 Exoplanets (b,c,d,e,f,g,h) in Exact NASA Laplace-Resonance Orbital Ratios!
            // Periods: 1.51, 2.42, 4.05, 6.10 (e = HOME!), 9.21, 12.35, 18.77 days -> angular speeds ~ 3.6/P
            float wB = simTime * 2.38, wC = simTime * 1.49 + 1.1, wD = simTime * 0.89 + 2.4;
            float wE = simTime * 0.59 + 0.5;
            float wF = simTime * 0.39 + 3.8, wG = simTime * 0.29 + 5.1, wH = simTime * 0.19 + 1.9;
            float dP_b = length(qOrb - vec3(cos(wB) * 0.44,  0.04 * sin(wB), sin(wB) * 0.44)) - 0.052;
            float dP_c = length(qOrb - vec3(cos(wC) * 0.62, -0.05 * cos(wC), sin(wC) * 0.62)) - 0.056;
            float dP_d = length(qOrb - vec3(cos(wD) * 0.82,  0.06 * sin(wD), sin(wD) * 0.82)) - 0.048;
            float dP_e = length(qOrb - vec3(cos(wE) * 1.06,  0.02 * sin(wE), sin(wE) * 1.06)) - 0.088; // TRAPPIST-1 e Home!
            float dP_f = length(qOrb - vec3(cos(wF) * 1.28, -0.07 * sin(wF), sin(wF) * 1.28)) - 0.064;
            float dP_g = length(qOrb - vec3(cos(wG) * 1.48,  0.08 * cos(wG), sin(wG) * 1.48)) - 0.072;
            float dP_h = length(qOrb - vec3(cos(wH) * 1.66, -0.05 * sin(wH), sin(wH) * 1.66)) - 0.046;
            float dBlueP = min(min(dP_b, dP_d), min(dP_f, dP_h));
            float dSilvP = min(dP_c, dP_g);
            if (dOrrCore < best.x) best = vec2(dOrrCore, 45.0);
            if (dOrrRings < best.x) best = vec2(dOrrRings, 47.0);
            if (dBlueP < best.x) best = vec2(dBlueP, 42.0);
            if (dSilvP < best.x) best = vec2(dSilvP, 44.0);
            if (dP_e < best.x) best = vec2(dP_e, 43.0);

            // Continuous 3-Segment Curved Obsidian Lounge Benches (ZERO SDF discontinuity moire!)
            float rBench = length(ql.xz);
            float aBench = atan(ql.z, ql.x);
            float aSeg = mod(aBench + PI / 3.0, 2.0 * PI / 3.0) - PI / 3.0;
            float dAng = max(0.0, abs(aSeg) - 0.62) * max(1.0, rBench);
            float dRadSeat = max(0.0, abs(rBench - 3.85) - 0.44);
            float dYSeat = max(0.0, abs(ql.y - 0.46) - 0.11);
            float dSeat = length(vec3(dRadSeat, dYSeat, dAng)) - 0.04;
            float dRadLeg = max(0.0, abs(rBench - 3.85) - 0.24);
            float dYLeg = max(0.0, abs(ql.y - 0.19) - 0.18);
            float dLeg = length(vec3(dRadLeg, dYLeg, max(0.0, abs(aSeg) - 0.54) * max(1.0, rBench))) - 0.03;
            float dB = min(dSeat, dLeg);
            if (dB < best.x) best = vec2(dB, 46.0);
        } else {
            best.x = min(best.x, bLounge + 0.08);
        }
    }

    // 1B. PERMANENT PHYSICAL 3D GEM-N STUDIO OBSIDIAN TERMINAL KIOSK at (4.6, 0.0, -6.8)
    vec3 qk = q - vec3(4.6, 0.0, -6.8);
    float bKiosk = length(qk - vec3(0.0, 1.05, 0.0)) - 1.65;
    if (bKiosk < best.x) {
        if (bKiosk < 0.22) {
            qk.xz = rot2(0.45) * qk.xz;
            vec2 kRes = sdGemNKiosk(qk);
            if (kRes.x < best.x) best = kRes;
        } else {
            best.x = min(best.x, bKiosk + 0.06);
        }
    }

    // 1C. LIVE USER-BUILT 3D CUSTOM STRUCTURES (Per-Ray Bitmask Pre-Culled -> Zero Cost on 85%+ of Pixels!)
    if (propMask != 0) {
        for (int pi = 0; pi < u_studio_prop_count; pi++) {
            if (pi >= 8) break;
            if ((propMask & (1 << pi)) == 0) continue;
            vec4 pm = u_studio_prop_meta[pi];
            float sc = max(0.45, pm.y);
            vec3 qpU = q - u_studio_props[pi].xyz;
            float kId = pm.x;
            float bRad = ((kId >= 7.5) ? 5.05 : ((kId < 0.5) ? 3.85 : ((kId < 1.5) ? 4.85 : ((kId > 4.5 && kId < 5.5) ? 1.65 : ((kId > 5.5 && kId < 6.5) ? 2.15 : 2.25))))) * sc;
            float bY   = ((kId >= 7.5) ? 2.4 : ((kId < 1.5 && kId >= 0.5) ? 4.4 : ((kId > 4.5 && kId < 5.5) ? 0.42 : ((kId > 5.5 && kId < 6.5) ? 1.95 : 1.50)))) * sc;
            float bP = length(qpU - vec3(0.0, bY, 0.0)) - bRad;
            if (bP < best.x) {
                if (bP < 0.24) {
                    qpU.xz = rot2(u_studio_props[pi].w) * qpU.xz;
                    vec2 pRes = sdStudioProp(qpU / sc, kId, pm.z, simTime);
                    pRes.x *= sc;
                    if (pRes.x < best.x) best = pRes;
                } else {
                    best.x = min(best.x, bP + 0.06);
                }
            }
        }
    }

    // 1D. TWELVE SLEEK PERIMETER OBSIDIAN ARCHITECTURAL LIGHT BOLLARDS at r = 22.8m (O(1) Polar Symmetry!)
    if (siteKind < 1.5) {
        float rBol = length(q.xz);
        float bBol = max(abs(rBol - 22.8) - 0.55, max(-q.y, q.y - 1.55));
        if (bBol < best.x) {
            if (bBol < 0.16) {
                float angB = atan(q.z, q.x);
                float segB = mod(angB + PI / 12.0, PI / 6.0) - PI / 12.0;
                float secIdx = floor((angB + PI + PI / 12.0) / (PI / 6.0));
                vec3 qb = vec3(rBol - 22.8, q.y, rBol * sin(segB));
                float dPost = sdRoundBox(qb - vec3(0.0, 0.58, 0.0), vec3(0.11, 0.58, 0.11), 0.03);
                float dLens = sdRoundBox(qb - vec3(0.0, 0.96, 0.0), vec3(0.118, 0.13, 0.118), 0.025);
                if (dPost < best.x) best = vec2(dPost, 40.0);
                if (dLens < best.x) best = vec2(dLens, (mod(secIdx, 2.0) < 0.5) ? 42.0 : 43.0);
            } else {
                best.x = min(best.x, bBol + 0.06);
            }
        }
    }

    // 2. PARKED F-35X VOID LIGHTNING SPACE-FIGHTER ON PAD ALPHA (Obsidian Stealth + Gold Canopy + Plasma Core!)
    vec3 shipAnchor = (siteKind < 0.5) ? vec3(-13.5, 1.35, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.35, -2.0) : vec3(-13.0, 1.35, -1.5));
    vec3 qp = q - shipAnchor;
    float bShip = length(qp) - 7.0;
    if (bShip < best.x) {
        if (bShip < 0.25) {
            qp.xz = rot2(-0.55) * qp.xz;
            vec2 shipRes = sdParkedF35X(qp);
            if (shipRes.x < best.x) {
                float sMat = (shipRes.y < 0.5) ? 48.0 : ((shipRes.y < 1.5) ? 48.4 : 48.8);
                best = vec2(shipRes.x, sMat);
            }
        } else {
            best.x = min(best.x, bShip + 0.08);
        }
    }

    // 3. THREE LIVE ANIMATED 3D COMPANIONS (Dynamic Stride, Follow-Me Wingman & Warm Wave-Back!)
    for (int i = 0; i < 3; i++) {
        vec3 qc = q - u_hng_comp[i].xyz;
        float bC = length(qc - vec3(0.0, 0.95, 0.0)) - 1.45;
        if (bC < best.x) {
            if (bC < 0.22) {
                qc.xz = rot2(u_hng_comp[i].w) * qc.xz;
                float isSpk = u_hng_comp_col[i].w;
                float cSpd = (i == 0) ? u_hng_comp_anim.x : ((i == 1) ? u_hng_comp_anim.y : u_hng_comp_anim.z);
                float cWave = (isSpk > 0.5 || (u_hng_comp_anim.w > 0.5 && cSpd < 0.22)) ? 1.0 : 0.0;
                float cPhase = simTime * (1.4 + 4.8 * cSpd) + float(i);
                vec2 av = sdAvatarHuman(qc, cPhase, cSpd, cWave, isSpk * max(0.35, u_hng_meta.z), simTime + float(i));
                if (av.x < best.x) {
                    float matId = (av.y < 0.5) ? (60.0 + float(i)) : ((av.y < 1.5) ? (63.0 + float(i)) : (66.0 + float(i)));
                    best = vec2(av.x, matId);
                }
            } else {
                best.x = min(best.x, bC + 0.06);
            }
        }
    }

    // 4. PLAYER 3D EVA AVATAR (3rd-person over-the-shoulder)
    if (u_hng_state.z > 0.5) {
        vec3 qme = q - u_hng_player.xyz;
        float bMe = length(qme - vec3(0.0, 0.95, 0.0)) - 1.45;
        if (bMe < best.x) {
            if (bMe < 0.22) {
                qme.xz = rot2(u_hng_player.w) * qme.xz;
                vec2 myAv = sdAvatarHuman(qme, u_hng_state.y, u_hng_meta.w, u_hng_state.w, 0.0, simTime);
                if (myAv.x < best.x) {
                    best = vec2(myAv.x, (myAv.y < 0.5) ? 50.0 : ((myAv.y < 1.5) ? 51.0 : 52.0));
                }
            } else {
                best.x = min(best.x, bMe + 0.06);
            }
        }
    }

    // 5. WORLD-SPECIFIC MONUMENTAL ARCHITECTURE (Next-Gen Sculpted Obsidian Spire, Bio-Domes & Orbital Arches!)
    if (siteKind < 0.5) {
        vec3 qt = q - vec3(18.0, 0.0, 26.0);
        float bObs = length(qt - vec3(0.0, 21.5, 0.0)) - 27.5;
        if (bObs < best.x) {
            if (bObs < 0.45) {
                float rXZ = length(qt.xz);
                // Stepped circular obsidian plinth + recessed perimeter collar ring
                float dPlinth = min(
                    max(rXZ - 12.2, abs(qt.y - 1.5) - 1.5),
                    max(rXZ - 9.2,  abs(qt.y - 3.6) - 1.0)
                );
                // Gracefully tapered fluted Obsidian Spire Core + 4 diagonal (45 deg) cantilevered buttress fins!
                float yN = clamp((qt.y - 3.8) / 17.5, 0.0, 1.0);
                float wC = mix(7.0, 4.1, pow(yN, 0.76));
                float dCore = sdRoundBox(qt - vec3(0.0, 12.6, 0.0), vec3(wC, 9.2, wC), 0.85) * 0.80;
                vec2 diagXZ = rot2(0.785398) * qt.xz;
                vec3 qf = vec3(abs(diagXZ.x), qt.y, abs(diagXZ.y));
                float finS = mix(9.6, 5.6, pow(yN, 0.84));
                float dFinX = sdRoundBox(qf - vec3(finS * 0.74, 11.8, 0.0), vec3(finS * 0.30, 8.6, 0.85), 0.34) * 0.82;
                float dFinZ = sdRoundBox(qf - vec3(0.0, 11.8, finS * 0.74), vec3(0.85, 8.6, finS * 0.30), 0.34) * 0.82;
                // Cantilevered circular Obsidian Sky-Deck ring + tapered needle mast
                float dDeck = max(rXZ - 10.6, abs(qt.y - 21.8) - 1.05);
                float dMast = max(rXZ - mix(0.68, 0.22, clamp((qt.y - 27.0) / 13.0, 0.0, 1.0)), abs(qt.y - 33.5) - 6.8);
                float dObs = min(min(dPlinth, dCore), min(min(dFinX, dFinZ), min(dDeck, dMast)));
                if (dObs < best.x) best = vec2(dObs, 40.0);

                // Glowing recessed base accent ring around circular plinth
                float dBaseGlow = sdTorus(qt - vec3(0.0, 3.05, 0.0), vec2(11.8, 0.14));
                if (dBaseGlow < best.x) best = vec2(dBaseGlow, 42.0);

                // Deep Smoked-Glass Geodesic Observatory Dome nestled cleanly inside circular Sky-Deck
                float dDome = max(length((qt - vec3(0.0, 23.0, 0.0)) / vec3(7.1, 5.8, 7.1)) * 5.8 - 5.8, -(qt.y - 22.3));
                if (dDome < best.x) best = vec2(dDome, 41.0);

                // Dual counter-tilted Optical Triad Orbital Halos (Sapphire Blue outer + Luminous Pink inner!)
                vec3 qH1 = qt - vec3(0.0, 25.4 + 0.55 * sin(simTime * 1.3), 0.0);
                qH1.xy = rot2(0.18 * sin(simTime * 0.7)) * qH1.xy;
                float dH1 = sdTorus(qH1, vec2(12.8, 0.42));
                vec3 qH2 = qt - vec3(0.0, 28.0 + 0.45 * cos(simTime * 1.05), 0.0);
                qH2.yz = rot2(-0.22 * cos(simTime * 0.58)) * qH2.yz;
                float dH2 = sdTorus(qH2, vec2(9.4, 0.30));
                if (dH1 < best.x) best = vec2(dH1, 42.0);
                if (dH2 < best.x) best = vec2(dH2, 43.0);

                // Proud Recessed Nuclide Research ||| Optical Triad Prism Slits facing the Promenade (100% clear!)
                float zF = -(wC + 0.92);
                float dB = sdRoundBox(qt - vec3(-1.85, 12.6, zF), vec3(0.36, 6.4, 0.18), 0.09);
                float dW = sdRoundBox(qt - vec3( 0.00, 12.6, zF), vec3(0.36, 6.8, 0.18), 0.09);
                float dP = sdRoundBox(qt - vec3( 1.85, 12.6, zF), vec3(0.36, 6.4, 0.18), 0.09);
                float dT = sdOctahedron(qt - vec3(0.0, 41.8 + 0.35 * sin(simTime * 1.8), 0.0), 1.65);
                if (dB < best.x) best = vec2(dB, 42.0);
                if (dW < best.x) best = vec2(dW, 44.0);
                if (dP < best.x) best = vec2(dP, 43.0);
                if (dT < best.x) best = vec2(dT, 44.0);
            } else {
                best.x = min(best.x, bObs + 0.12);
            }
        }
    } else if (siteKind < 1.5) {
        vec4 mDomes[2];
        mDomes[0] = vec4(-22.0, 0.0, 24.0, 15.0);
        mDomes[1] = vec4( 24.0, 0.0, 20.0, 13.5);
        for (int i = 0; i < 2; i++) {
            vec3 qd = q - mDomes[i].xyz;
            float rD = mDomes[i].w;
            float bD = length(qd) - (rD + 4.0);
            if (bD < best.x) {
                if (bD < 0.42) {
                    float dSh = max(length(qd / vec3(1.0, 0.86, 1.0)) * 0.86 - rD * 0.86, -qd.y);
                    // Machined stepped obsidian foundation collar + glowing pressure-seal ring + airlock bay facing plaza!
                    float rQ = length(qd.xz);
                    float dCol = min(
                        max(abs(rQ - rD) - 0.85, abs(qd.y - 0.75) - 0.75),
                        sdTorus(qd - vec3(0.0, 1.52, 0.0), vec2(rD - 0.05, 0.24))
                    );
                    float dSeal = sdTorus(qd - vec3(0.0, 1.72, 0.0), vec2(rD - 0.12, 0.09));
                    float ax = (i == 0) ? 4.2 : -4.2;
                    float dAir = sdRoundBox(qd - vec3(ax, 1.70, -(rD - 0.35)), vec3(1.95, 1.70, 1.55), 0.26);
                    float dAirGlow = sdRoundBox(qd - vec3(ax, 1.62, -(rD + 1.48)), vec3(1.18, 1.05, 0.14), 0.08);
                    if (dSh < best.x) best = vec2(dSh, 49.0);
                    if (min(dCol, dAir) < best.x) best = vec2(min(dCol, dAir), 40.0);
                    if (dSeal < best.x) best = vec2(dSeal, (i == 0) ? 42.0 : 43.0);
                    if (dAirGlow < best.x) best = vec2(dAirGlow, 47.2);
                } else {
                    best.x = min(best.x, bD + 0.10);
                }
            }
        }
        vec3 qs = q - vec3(4.0, 0.0, 36.0);
        float bSp = length(qs - vec3(0.0, 22.0, 0.0)) - 25.0;
        if (bSp < best.x) {
            if (bSp < 0.4) {
                float yN = clamp(qs.y / 44.0, 0.0, 1.0);
                vec3 qTw = qs; qTw.xz = rot2(yN * 1.15) * qTw.xz;
                float wB = mix(5.2, 1.0, pow(yN, 0.72));
                float dTw = sdRoundBox(qTw - vec3(0.0, 22.0, 0.0), vec3(wB, 22.0, wB * 0.82), 0.70) * 0.68;
                if (dTw < best.x) best = vec2(dTw, 40.0);
                vec3 qH = qs - vec3(0.0, 29.0 + sin(simTime * 1.5), 0.0);
                qH.xy = rot2(0.16 * sin(simTime)) * qH.xy;
                float dH = sdTorus(qH, vec2(wB + 4.2, 0.42));
                if (dH < best.x) best = vec2(dH, 43.0);
            } else {
                best.x = min(best.x, bSp + 0.12);
            }
        }
        float bMag = sdRoundBox(q - vec3(0.0, 12.8, 14.0), vec3(43.0, 3.6, 5.4), 0.2);
        if (bMag < best.x) {
            if (bMag < 0.3) {
                float mZ = 14.0 + 4.0 * sin(q.x * 0.07);
                float mY = 12.5 + 1.8 * cos(q.x * 0.08);
                // Structural dark obsidian monorail spine + thin glowing induction light strip + aerodynamic pod!
                float dRailCore = sdRoundBox(vec3(0.0, q.y - (mY - 0.16), q.z - mZ), vec3(1.0, 0.24, 0.34), 0.08);
                float dRailGlow = length(vec2(q.y - (mY + 0.12), q.z - mZ)) - 0.10;
                float px = mod(simTime * 16.0 + 40.0, 80.0) - 40.0;
                vec3 podP = vec3(px, 12.5 + 1.8 * cos(px * 0.08) + 0.72, 14.0 + 4.0 * sin(px * 0.07));
                vec3 qPod = q - podP;
                float dPodBody = sdRoundBox(qPod, vec3(2.8, 0.52, 0.68), 0.34);
                float dPodTrim = sdRoundBox(qPod - vec3(0.0, -0.05, -0.66), vec3(2.1, 0.10, 0.08), 0.04);
                if (dRailCore < best.x) best = vec2(dRailCore, 40.0);
                if (dRailGlow < best.x) best = vec2(dRailGlow, 42.0);
                if (dPodBody < best.x) best = vec2(dPodBody, 48.0);
                if (dPodTrim < best.x) best = vec2(dPodTrim, 42.0);
            } else {
                best.x = min(best.x, bMag + 0.10);
            }
        }
    } else {
        float rDeck = length(q.xz);
        float bRim = max(abs(rDeck - 20.6) - 3.6, max(-q.y, q.y - 15.2));
        if (bRim < best.x) {
            if (bRim < 0.35) {
                float aRib = mod(atan(q.z, q.x) + PI / 6.0, PI / 3.0) - PI / 6.0;
                float archBend = pow(clamp(q.y / 14.0, 0.0, 1.0), 1.6) * 2.4;
                vec3 qR = vec3(rDeck - (22.0 - archBend), q.y, rDeck * sin(aRib));
                float dRib = sdRoundBox(qR - vec3(0.0, 6.8, 0.0), vec3(0.42, 7.0, 0.38), 0.16) * 0.85;
                float dRingRim = sdTorus(q - vec3(0.0, 1.05, 0.0), vec2(22.0, 0.20));
                float dRingTop = sdTorus(q - vec3(0.0, 13.6, 0.0), vec2(19.6, 0.22));
                if (dRib < best.x) best = vec2(dRib, 40.0);
                if (dRingRim < best.x) best = vec2(dRingRim, 42.0);
                if (dRingTop < best.x) best = vec2(dRingTop, 43.0);
            } else {
                best.x = min(best.x, bRim + 0.10);
            }
        }
        vec3 qcCore = q - vec3(0.0, 16.0 + 0.7 * sin(simTime * 1.7), 34.0);
        float bCry = length(qcCore) - 14.2;
        if (bCry < best.x) {
            if (bCry < 0.35) {
                qcCore.xz = rot2(simTime * 0.7) * qcCore.xz;
                float dCry = sdOctahedron(qcCore, 4.6);
                float dRing = sdTorus(q - vec3(0.0, 16.0, 34.0), vec2(12.5, 0.45));
                if (dCry < best.x) best = vec2(dCry, 44.0);
                if (dRing < best.x) best = vec2(dRing, 43.0);
            } else {
                best.x = min(best.x, bCry + 0.10);
            }
        }
    }
    return best;
}

vec3 evalHangoutSky(vec3 rd, float siteKind, vec3 sunDir) {
    vec3 sky = vec3(0.0);
    if (siteKind < 0.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.0);
        sky = mix(vec3(0.018, 0.032, 0.108), vec3(0.28, 0.11, 0.24), smoothstep(0.58, 0.12, rd.y));
        sky = mix(sky, vec3(0.96, 0.38, 0.22), horiz * (0.55 + 0.45 * max(dot(rd, sunDir), 0.0)));
        sky += sampleStarSky(rd) * smoothstep(0.04, 0.42, rd.y) * 0.95;
        // Drifting Translucent Sunset Twilight Cirrus Clouds lit rose-gold from beneath by TRAPPIST-1!
        if (rd.y > 0.03) {
            vec2 cUv = rd.xz / (rd.y + 0.24);
            float cl1 = fbm3(cUv * 0.62 + vec2(u_time * 0.012, -u_time * 0.008));
            float cl2 = fbm3(cUv * 1.45 - vec2(u_time * 0.018, u_time * 0.006));
            float cMask = smoothstep(0.46, 0.80, cl1 * 0.68 + cl2 * 0.32) * smoothstep(0.03, 0.18, rd.y) * smoothstep(0.62, 0.18, rd.y);
            float sunLitC = pow(max(dot(rd, sunDir), 0.0), 3.0);
            vec3 cTint = mix(vec3(0.42, 0.22, 0.34), vec3(1.18, 0.54, 0.36), 0.35 + 0.65 * sunLitC);
            sky = mix(sky, cTint, cMask * 0.42);
        }
        sky += renderTwilightAurora(rd);
        float sd = dot(rd, sunDir);
        sky += vec3(4.5, 1.50, 0.68) * smoothstep(0.9965, 0.9985, sd) + vec3(1.15, 0.36, 0.18) * pow(max(sd, 0.0), 14.0) * 0.95;
        vec3 sibD[3];
        sibD[0] = normalize(vec3(-0.24, 0.26, 0.935));
        sibD[1] = normalize(vec3( 0.30, 0.31, 0.902));
        sibD[2] = normalize(vec3(-0.02, 0.38, 0.925));
        float sibR[3]; sibR[0] = 0.052; sibR[1] = 0.038; sibR[2] = 0.026;
        vec3 sibC[3];
        sibC[0] = vec3(0.45, 0.78, 1.0);
        sibC[1] = vec3(0.96, 0.64, 0.45);
        sibC[2] = vec3(0.76, 0.66, 0.98);
        for (int s = 0; s < 3; s++) {
            float aS = acos(clamp(dot(rd, sibD[s]), -1.0, 1.0));
            if (aS < sibR[s]) {
                vec3 sR = normalize(cross(sibD[s], vec3(0.0, 1.0, 0.0)));
                vec3 sU = cross(sR, sibD[s]);
                vec2 sUv = vec2(dot(rd, sR), dot(rd, sU)) / sibR[s];
                float sz = sqrt(max(0.0, 1.0 - dot(sUv, sUv)));
                vec3 sN = normalize(sR * sUv.x + sU * sUv.y - sibD[s] * sz);
                float litS = smoothstep(-0.08, 0.52, dot(sN, sunDir));
                float rimS = pow(1.0 - max(dot(sN, -rd), 0.0), 3.2);
                // Realistic banded cloud decks + warm atmospheric Rayleigh terminator scatter!
                float bandS = fbm3(vec2(sUv.x * 2.6 + float(s) * 1.7 + u_time * 0.008, sUv.y * 7.5));
                vec3 pSurf = mix(sibC[s] * 0.72, mix(sibC[s], vec3(0.95, 0.96, 1.0), 0.45), smoothstep(0.32, 0.76, bandS));
                float termS = exp(-abs(dot(sN, sunDir)) * 7.0);
                vec3 litCol = pSurf * (0.06 + 1.32 * litS) + vec3(1.15, 0.42, 0.24) * termS * 0.26 + mix(sibC[s], vec3(0.75, 0.90, 1.0), 0.5) * rimS * (0.28 + 0.55 * litS);
                sky = mix(sky, litCol, 0.96);
            }
        }
        // Twin-Tail Interstellar Comet high in violet twilight sky + 2 Gliding Alien-Tech Orbital Shuttles!
        if (rd.y > 0.04) {
            vec3 comDir = normalize(vec3(-0.36, 0.35, 0.864));
            vec3 cRight = normalize(cross(comDir, vec3(0.0, 1.0, 0.0)));
            vec3 cUp = cross(cRight, comDir);
            vec2 cLocal = vec2(dot(rd - comDir, cRight), dot(rd - comDir, cUp));
            float coma = exp(-dot(cLocal, cLocal) * 14500.0);
            float ionAlong = dot(cLocal, normalize(vec2(-0.78, 0.62)));
            float ionPerp  = dot(cLocal, normalize(vec2(-0.62, -0.78)));
            float ionTail  = smoothstep(-0.005, 0.012, ionAlong) * exp(-max(0.0, ionAlong) * 7.8) * exp(-(ionPerp * ionPerp) / max(1e-5, (0.0032 + 0.042 * max(0.0, ionAlong)) * (0.0032 + 0.042 * max(0.0, ionAlong))));
            float dustAlong = dot(cLocal, normalize(vec2(-0.60, 0.80)));
            float dustPerp  = dot(cLocal, normalize(vec2(-0.80, -0.60)));
            float dustTail  = smoothstep(-0.004, 0.015, dustAlong) * exp(-max(0.0, dustAlong) * 9.5) * exp(-(dustPerp * dustPerp) / max(1e-5, (0.0065 + 0.095 * max(0.0, dustAlong)) * (0.0065 + 0.095 * max(0.0, dustAlong))));
            sky += vec3(1.95, 2.05, 2.25) * coma * 1.45 + vec3(0.28, 0.68, 1.65) * ionTail * 0.62 + vec3(1.22, 0.96, 0.88) * dustTail * 0.42;

            // 2 High-Altitude Gliding Orbital Shuttles with subtle Blue / Pink ion trails
            for (int si = 0; si < 2; si++) {
                float dirS = (si == 0) ? 1.0 : -1.0;
                float cycS = fract(u_time * (0.022 + 0.007 * float(si)) + float(si) * 0.53);
                float sxS = mix(-0.78, 0.78, cycS) * dirS;
                float syS = (si == 0) ? (0.145 + 0.032 * sin(cycS * PI)) : (0.205 + 0.025 * cos(cycS * PI));
                vec3 shD = normalize(vec3(sxS, syS, 0.92));
                vec3 shT = normalize(vec3(dirS * 0.96, 0.04, 0.0));
                vec3 dSh = rd - shD;
                float al = -dot(dSh, shT);
                float pr = length(dSh + shT * al);
                float headS = exp(-dot(dSh, dSh) * 48000.0);
                float wakeS = smoothstep(0.0, 0.008, al) * exp(-max(0.0, al) * 14.0) * exp(-pr * pr * 52000.0);
                vec3 sCol = (si == 0) ? vec3(0.32, 0.68, 1.85) : vec3(1.75, 0.38, 1.05);
                sky += (vec3(1.9, 1.95, 2.1) * headS + sCol * wakeS * 0.88) * smoothstep(0.0, 0.08, cycS) * smoothstep(1.0, 0.92, cycS);
            }
        }
        // Ultra-subtle Architectural Celestial Zenith Meridian Arc high overhead (observatory glass feel!)
        if (rd.y > 0.45) {
            float zenR = length(rd.xz);
            float merRing = smoothstep(0.008, 0.001, abs(zenR - 0.52)) + smoothstep(0.006, 0.001, abs(zenR - 0.26)) * 0.7;
            float merCross = smoothstep(0.006, 0.001, min(abs(rd.x), abs(rd.z))) * smoothstep(0.86, 0.54, zenR);
            sky += vec3(0.32, 0.58, 0.96) * (merRing + merCross * 0.45) * smoothstep(0.45, 0.72, rd.y) * 0.075;
        }
        // Sculpted Distant Volcanic-Fjord Mountain Skyline ringing TRAPPIST-1 e's Twilight Mirror Lagoon!
        if (rd.y > -0.02 && rd.y < 0.16) {
            float azM = atan(rd.x, rd.z);
            float farH = 0.028 + 0.055 * pow(max(0.0, sin(azM * 3.0 + 0.4) * 0.5 + 0.5), 1.4)
                       + 0.032 * (1.0 - abs(sin(azM * 9.5 - 0.7))) + 0.014 * (1.0 - abs(cos(azM * 23.0 + 1.2)));
            float midH = 0.014 + 0.036 * pow(max(0.0, cos(azM * 4.0 - 1.1) * 0.5 + 0.5), 1.6)
                       + 0.022 * (1.0 - abs(sin(azM * 14.0 + 0.8)));
            float sunRimM = pow(max(dot(normalize(vec3(rd.x, 0.05, rd.z)), sunDir), 0.0), 5.0);
            vec3 farMCol = mix(vec3(0.075, 0.070, 0.145), vec3(0.48, 0.22, 0.24), sunRimM * 0.65);
            vec3 midMCol = mix(vec3(0.032, 0.034, 0.072), vec3(0.24, 0.11, 0.15), sunRimM * 0.55);
            float mFar = smoothstep(farH + 0.0025, farH - 0.0015, rd.y);
            float mMid = smoothstep(midH + 0.0020, midH - 0.0015, rd.y);
            float ridgeRim = smoothstep(0.006, 0.0, abs(rd.y - farH)) * sunRimM * 0.55;
            sky = mix(sky, farMCol + vec3(0.95, 0.46, 0.28) * ridgeRim, mFar * 0.92);
            sky = mix(sky, midMCol, mMid * 0.96);
        }
    } else if (siteKind < 1.5) {
        float horiz = pow(1.0 - max(rd.y, 0.0), 3.2);
        sky = mix(vec3(0.08, 0.09, 0.18), vec3(0.90, 0.46, 0.28), horiz);
        // Backlit Martian CO2 High-Altitude Twilight Ice Cirrus Wisps
        if (rd.y > 0.04) {
            vec2 mUv = rd.xz / (rd.y + 0.28);
            float mCl = fbm3(mUv * 0.75 + vec2(u_time * 0.015, -u_time * 0.006));
            float mMask = smoothstep(0.50, 0.84, mCl) * smoothstep(0.04, 0.20, rd.y) * smoothstep(0.58, 0.18, rd.y);
            sky = mix(sky, vec3(0.98, 0.66, 0.50), mMask * 0.30);
        }
        float sd = max(dot(rd, sunDir), 0.0);
        // Classic NASA Perseverance Martian Blue Sunset Halo around the Sun!
        sky += vec3(0.72, 0.88, 1.22) * (pow(sd, 16.0) * 0.78 + pow(sd, 380.0) * 5.2);
        sky += sampleStarSky(rd) * smoothstep(0.10, 0.48, rd.y) * 0.80;
        // Real Martian Moons Phobos & Deimos above Jezero Crater!
        vec3 phDir = normalize(vec3(-0.32, 0.29, 0.902));
        float aPh = acos(clamp(dot(rd, phDir), -1.0, 1.0));
        if (aPh < 0.022) {
            vec3 pR = normalize(cross(phDir, vec3(0.0, 1.0, 0.0)));
            vec3 pU = cross(pR, phDir);
            vec2 pUv = vec2(dot(rd, pR), dot(rd, pU)) / vec2(0.022, 0.018);
            float pRad = length(pUv);
            if (pRad < 1.0) {
                float pz = sqrt(max(0.0, 1.0 - pRad * pRad));
                vec3 pN = normalize(pR * pUv.x + pU * pUv.y - phDir * pz);
                float crat = 0.78 + 0.22 * fbm3(pUv * 5.5);
                float pLit = smoothstep(-0.08, 0.52, dot(pN, sunDir));
                sky = mix(sky, vec3(0.42, 0.36, 0.34) * crat * (0.14 + 1.15 * pLit), smoothstep(1.0, 0.86, pRad));
            }
        }
        vec3 deDir = normalize(vec3(0.26, 0.40, 0.878));
        float aDe = acos(clamp(dot(rd, deDir), -1.0, 1.0));
        if (aDe < 0.0085) {
            sky = mix(sky, vec3(0.86, 0.78, 0.70), smoothstep(0.0085, 0.0045, aDe));
        }
        // Distant Starship Orbital Descent Plume gliding down over far Jezero crater rim!
        if (rd.y > 0.03 && rd.y < 0.38) {
            float mCyc = fract(u_time * 0.026 + 0.25);
            float mY = mix(0.28, 0.065, mCyc);
            vec3 lDir = normalize(vec3(0.38 - mCyc * 0.05, mY, 0.915));
            vec3 dL = rd - lDir;
            float lFlare = exp(-dot(dL, dL) * 28000.0);
            float plumeY = max(0.0, rd.y - lDir.y);
            float plumeX = abs(rd.x - lDir.x + plumeY * 0.16);
            float lTrail = smoothstep(0.0, 0.006, plumeY) * exp(-plumeY * 12.0) * exp(-(plumeX * plumeX) / max(1e-5, (0.003 + 0.035 * plumeY) * (0.003 + 0.035 * plumeY)));
            float fadeM = smoothstep(0.0, 0.10, mCyc) * smoothstep(1.0, 0.88, mCyc);
            sky += (vec3(2.4, 1.55, 0.82) * lFlare + vec3(1.15, 0.76, 0.54) * lTrail * 0.52) * fadeM;
        }
    } else {
        sky = sampleStarSky(rd);
        float sd = max(dot(rd, sunDir), 0.0);
        // Razor-clean orbital sun with restrained corona (zero soft circular bokeh blobs!)
        sky += vec3(1.08, 0.96, 0.84) * (pow(sd, 48.0) * 0.14 + smoothstep(0.9993, 0.99985, sd) * 2.85);
        // Panoramic ISS-Cupola Curved Earth Horizon with Gold City Lights, Clouds & Shimmering Polar Aurora!
        vec3 eC = vec3(0.0, -335.0, 285.0);
        float eR = 385.0;
        vec3 oc = -eC;
        float b = dot(oc, rd);
        float c = dot(oc, oc) - eR * eR;
        float disc = b * b - c;
        if (disc > 0.0) {
            float tE = -b - sqrt(disc);
            if (tE > 0.0) {
                vec3 pE = rd * tE;
                vec3 nE = normalize(pE - eC);
                float ndlE = dot(nE, sunDir);
                float fresE = pow(1.0 - max(dot(nE, -rd), 0.01), 3.2);
                vec2 pUv = vec2(atan(nE.x, nE.z) / (2.0 * PI) + 0.5 + u_time * 0.002, 0.5 - asin(clamp(nE.y, -1.0, 1.0)) / PI);
                vec4 ear = textureLod(u_earth_tex, pUv, 0.0);
                float isL = smoothstep(0.492, 0.512, ear.r);
                vec3 alb = mix(mix(vec3(0.006, 0.036, 0.145), vec3(0.022, 0.22, 0.40), smoothstep(0.47, 0.50, ear.r)),
                               mix(vec3(0.05, 0.22, 0.11), vec3(0.58, 0.44, 0.28), ear.b), isL);
                float cl = textureLod(u_cloud_tex, pUv * vec2(2.6, 1.5) + vec2(u_time * 0.002, 0.0), 0.0).g;
                vec3 surfE = mix(alb * (max(ndlE, 0.0) * 1.42 + 0.025), vec3(1.16, 1.20, 1.26) * (max(ndlE, 0.0) + 0.03), smoothstep(0.52, 0.78, cl) * 0.80);
                surfE += vec3(1.95, 1.24, 0.46) * ear.a * smoothstep(0.14, -0.14, ndlE) * 1.75;
                // Shimmering orbital aurora ribbon arching across Earth's horizon terminator!
                float aRibbon = exp(-pow(abs(nE.x) * 2.2 - 0.55 + 0.16 * sin(nE.z * 6.0 + u_time * 0.4), 2.0) * 14.0);
                float aFlicker = 0.62 + 0.38 * sin(nE.x * 28.0 + u_time * 1.3);
                surfE += mix(vec3(0.16, 0.94, 0.68), vec3(0.92, 0.30, 0.64), smoothstep(0.35, 0.85, fresE)) * aRibbon * aFlicker * fresE * 1.15;
                surfE += vec3(0.18, 0.66, 1.38) * fresE * (0.42 + 1.35 * max(ndlE + 0.25, 0.0));
                sky = surfE;
            }
        } else {
            // Crisp Rayleigh Blue-to-Pink orbital atmospheric limb + ISS-Cupola Pleated Polar Aurora Curtains!
            float dCloseE = length(oc - rd * b);
            if (b < 0.0 && dCloseE < eR * 1.115) {
                float hAtm = clamp((dCloseE - eR) / (eR * 0.062), 0.0, 1.0);
                sky += mix(vec3(0.18, 0.62, 1.42), vec3(0.86, 0.32, 0.64), hAtm * 0.35) * exp(-hAtm * 5.5) * 1.18;
                float hAur = clamp((dCloseE - eR * 1.008) / (eR * 0.105), 0.0, 1.0);
                float aAng = atan(rd.x, max(0.25, rd.z));
                float aWave = sin(aAng * 16.0 + u_time * 0.55) * 0.5 + sin(aAng * 31.0 - u_time * 0.85) * 0.3;
                float aPleat = 0.55 + 0.45 * sin(aAng * 44.0 + aWave * 3.0 + u_time * 0.7);
                float aArc = smoothstep(0.0, 0.22, hAur) * exp(-hAur * 3.2) * smoothstep(0.88, 0.22, abs(aAng));
                vec3 aurCol = mix(vec3(0.08, 0.96, 0.64), mix(vec3(0.24, 0.64, 1.45), vec3(1.18, 0.32, 0.76), smoothstep(0.35, 0.85, hAur)), smoothstep(0.12, 0.58, hAur));
                sky += aurCol * aArc * aPleat * (0.62 + 0.25 * aWave) * 0.92;
            }
        }
        // 2 Panoramic Cupola Orbital Crystal Shuttles gliding smoothly over Earth's curved limb!
        if (rd.y > -0.02 && rd.y < 0.36) {
            for (int oi = 0; oi < 2; oi++) {
                float oDir = (oi == 0) ? 1.0 : -1.0;
                float oCyc = fract(u_time * (0.028 + 0.009 * float(oi)) + float(oi) * 0.41);
                float ox = mix(-0.82, 0.82, oCyc) * oDir;
                float oy = (oi == 0) ? (0.075 + 0.045 * sin(oCyc * PI)) : (0.135 + 0.035 * cos(oCyc * PI));
                vec3 oPos = normalize(vec3(ox, oy, 0.92));
                vec3 oTan = normalize(vec3(oDir * 0.95, 0.03, 0.0));
                vec3 dO = rd - oPos;
                float alO = -dot(dO, oTan);
                float prO = length(dO + oTan * alO);
                float headO = exp(-dot(dO, dO) * 42000.0);
                float wakeO = smoothstep(0.0, 0.008, alO) * exp(-max(0.0, alO) * 13.0) * exp(-prO * prO * 48000.0);
                vec3 oCol = (oi == 0) ? vec3(0.32, 0.72, 1.92) : vec3(1.85, 0.36, 1.08);
                sky += (vec3(2.0, 2.05, 2.2) * headO + oCol * wakeO * 0.92) * smoothstep(0.0, 0.08, oCyc) * smoothstep(1.0, 0.92, oCyc);
            }
        }
        // Subtle Overhead Geodesic Panoramic Cupola Skylight Refraction Sheen catching Earth's sapphire glow!
        if (rd.y > 0.32) {
            float cAz = atan(rd.z, rd.x) * 4.5;
            float cEl = asin(clamp(rd.y, 0.0, 1.0)) * 5.2;
            float ribA = min(abs(fract(cAz) - 0.5), min(abs(fract(cEl + cAz * 0.5) - 0.5), abs(fract(cEl - cAz * 0.5) - 0.5)));
            float skyCupola = smoothstep(0.028, 0.004, ribA) * smoothstep(0.32, 0.60, rd.y);
            sky += mix(vec3(0.24, 0.58, 1.15), vec3(0.92, 0.42, 0.76), smoothstep(0.35, 0.85, rd.y)) * skyCupola * 0.14;
        }
    }
    if (u_ow_flags.x > 0.5) {
        // VTG v17.0: Preserve dramatic twilight stars, aurora, crescent planets & mountains (ZERO flat grey sky washout!)
        float owH = pow(1.0 - max(rd.y, 0.0), 3.2);
        float ozK = (u_gfx_atmo.x > 0.01) ? clamp(u_gfx_atmo.x, 0.35, 1.0) : 0.84;
        vec3 owTint = mix(u_ow_sky_rgb * (0.42 + 0.30 * ozK), u_ow_dust_rgb * 0.96, owH);
        sky = mix(sky, sky * 0.68 + owTint * 0.52, (u_ow_flags.w > 0.5) ? 0.34 : 0.22);
        // Floralverrse (Sanctuary of Flowers): Luminous sapphire-rose golden twilight & fragrant pollen glow!
        if (u_floral_fx.x > 0.5) {
            float sunG = pow(max(dot(rd, sunDir), 0.0), 8.0);
            sky = mix(sky, mix(vec3(0.04, 0.14, 0.44), vec3(1.12, 0.48, 0.68), owH) + vec3(1.35, 0.82, 0.52) * sunG * 0.55, 0.36);
        }
        // K-PAX (Lyra Twin-Sun Light-Beam World): Dual binary suns + descending serene starlight beam!
        if (u_floral_fx.w > 0.5) {
            vec3 sun2 = normalize(vec3(-0.32, 0.24, 0.916));
            float sd2 = max(dot(rd, sun2), 0.0);
            sky += vec3(0.68, 0.94, 1.65) * (pow(sd2, 24.0) * 0.65 + smoothstep(0.9975, 0.9992, sd2) * 3.8);
            float beamX = exp(-pow(rd.x * 16.0, 2.0)) * smoothstep(-0.02, 0.55, rd.y);
            sky += vec3(0.62, 0.86, 1.45) * beamX * 0.42;
        }
        // Lightweight O(1) reflection tint for Cosmos living worlds (full rosettes/eclipse/flocks evaluated ONCE on primary sky!)
        if (u_cosmos_life.x > 0.5) {
            float archR = u_cosmos_life.x;
            vec3 archGlow = (archR < 1.5) ? vec3(0.58, 0.44, 0.22)
                          : ((archR < 2.5) ? mix(vec3(0.10, 0.38, 1.15), vec3(1.18, 0.22, 0.52), 0.5 + 0.5 * rd.x)
                          : ((archR < 3.5) ? vec3(0.75, 0.32, 0.12)
                          : ((archR < 4.5) ? vec3(0.96, 0.46, 0.62)
                          : ((archR < 5.5) ? vec3(0.18, 0.62, 1.28)
                          : vec3(0.08, 0.54, 1.42)))));
            sky = mix(sky, sky * 0.65 + archGlow * 0.45, 0.28);
        }
    }
    return sky;
}

vec3 renderWalkableHangout(vec2 uv) {
    vec2 p = (uv - 0.5) * vec2(u_res.x / max(u_res.y, 1.0), 1.0) * 2.0;

    float siteKind = u_hng_meta.x;
    vec3 plPos = u_hng_player.xyz;
    float yaw = u_hng_player.w;
    float pitch = u_hng_state.x;
    float walkPh = u_hng_state.y;
    float is3P = u_hng_state.z;
    float emote = u_hng_state.w;
    float spdNorm = u_hng_meta.w;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right = normalize(vec3(cos(yaw), 0.0, -sin(yaw)));
    vec3 up = cross(fwd, right);

    float bob = 0.045 * sin(walkPh * 2.0) * clamp(spdNorm, 0.0, 1.0) * step(plPos.y, 0.05);
    float eyeH = (abs(emote - 2.0) < 0.5) ? 1.25 : 1.72;
    vec3 ro = (is3P > 0.5)
        ? (plPos - fwd * 4.6 + right * 0.65 + vec3(0.0, eyeH + 0.55 + bob * 0.5, 0.0))
        : (plPos + vec3(0.0, eyeH + bob, 0.0));
    ro.y = max(0.55, ro.y);
    vec3 rd = normalize(fwd * 1.38 + right * p.x + up * p.y);

    vec3 sunDir = (siteKind < 0.5)
        ? normalize(vec3(0.14, clamp(0.16 + u_studio_atmo.x, 0.02, 0.78), 0.975))
        : ((siteKind < 1.5)
            ? normalize(vec3(0.52, clamp(0.36 + u_studio_atmo.x, 0.04, 0.85), 0.77))
            : normalize(vec3(0.58, clamp(0.44 + u_studio_atmo.x, 0.06, 0.88), 0.68)));
    vec3 acc1 = (u_studio_exhaust.w > 0.5) ? u_studio_acc1.xyz : ((u_ow_flags.x > 0.5) ? u_ow_accent_rgb : vec3(0.231, 0.510, 0.965));
    vec3 acc2 = (u_studio_exhaust.w > 0.5) ? u_studio_acc2.xyz : vec3(0.925, 0.282, 0.600);
    float starMult = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_acc1.w, 0.2, 2.5) : 1.0;
    float wetCtrl = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_atmo.w, 0.0, 1.0) : 0.65;
    float hazeCtrl = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_atmo.z, 0.0, 2.0) : 1.0;
    vec3 firePos = vec3(0.0, 1.35, 2.0);
    float fireFlicker = 0.92 + 0.08 * sin(u_time * 9.5) * cos(u_time * 5.7);
    vec3 fireCol = vec3(2.45, 1.32, 0.48) * fireFlicker;

    vec3 col = vec3(0.0);

    float tFloor = 1e5;
    if (rd.y < -0.001) {
        float tf = (0.0 - ro.y) / rd.y;
        if (tf > 0.1 && tf < 450.0) tFloor = tf;
    }

    // Per-ray analytic bounding-sphere pre-cull for all live GEM-N Studio props (O(1) skip on 85%+ of pixels!)
    int propMask = 0;
    for (int pi = 0; pi < u_studio_prop_count; pi++) {
        if (pi >= 8) break;
        vec4 pm = u_studio_prop_meta[pi];
        if (pm.w < 0.5) continue;
        float sc = max(0.45, pm.y);
        float kId = pm.x;
        float bRad = ((kId >= 7.5) ? 5.15 : ((kId < 0.5) ? 3.95 : ((kId < 1.5) ? 4.95 : ((kId > 4.5 && kId < 5.5) ? 1.75 : ((kId > 5.5 && kId < 6.5) ? 2.25 : 2.35))))) * sc + 0.30;
        float bY   = ((kId >= 7.5) ? 2.4 : ((kId < 1.5 && kId >= 0.5) ? 4.4 : ((kId > 4.5 && kId < 5.5) ? 0.42 : ((kId > 5.5 && kId < 6.5) ? 1.95 : 1.50)))) * sc;
        vec3 ocP = ro - (u_studio_props[pi].xyz + vec3(0.0, bY, 0.0));
        float bProj = dot(ocP, rd);
        float cVal = dot(ocP, ocP) - bRad * bRad;
        if (cVal <= 0.0 || (bProj < 0.0 && (bProj * bProj - cVal) >= 0.0)) {
            propMask |= (1 << pi);
        }
    }

    float hitT = tFloor;
    float hitMat = (tFloor < 1e4) ? 0.0 : -1.0;
    float t = 0.12;
    float tMax = min(tFloor, 180.0);
    int steps = max(44, min(68, u_max_steps + 10));
    for (int i = 0; i < steps; i++) {
        vec3 q = ro + rd * t;
        vec2 res = mapHangoutWorld(q, siteKind, u_time, propMask);
        if (res.x < 0.015) {
            hitT = t;
            hitMat = res.y;
            break;
        }
        t += max(0.016, res.x * 0.92);
        if (t > tMax) break;
    }

    if (hitMat < 0.0) {
        // Compute full atmospheric sky, twilight clouds, 3-layer aurora & planets ONLY on actual sky pixels!
        col = evalHangoutSky(rd, siteKind, sunDir);
        if (u_cosmos_life.x > 0.5 || u_cosmos_life.w > 0.7) {
            col = evalCosmosSkyArchetype(col, rd, sunDir, u_time);
        }
        if (starMult != 1.0 && rd.y > 0.08) {
            col += sampleStarSky(rd) * max(0.0, starMult - 1.0) * smoothstep(0.08, 0.45, rd.y) * 0.65;
        }
    } else {
        vec3 pH = ro + rd * hitT;
        float sh = hangoutSoftShadow(pH + vec3(0.0, 0.06, 0.0), sunDir, siteKind);
        vec3 toFire = firePos - pH;
        float dFire = length(toFire);
        float fireAtt = 1.0 / (1.0 + 0.22 * dFire * dFire);

        if (hitMat < 0.5) {
            float rPl = length(pH.xz);
            if (siteKind < 0.5 && rPl > 24.0 && u_floral_fx.x > 0.5) {
                // Floralverrse Endless Rolling Wildflower Ocean stretching to the twilight mountains!
                col = evalFloralverrseMeadow(pH.xz, sunDir, rd, u_time, sh);
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x > 0.5 && u_cosmos_life.x < 1.5) {
                // Planet Voynich: Turquoise Balneological Conduits & Spiral-Root Botanical Chimeras!
                col = evalVoynichGround(pH.xz, sunDir, rd, u_time, sh);
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x >= 2.5 && u_cosmos_life.x < 3.5) {
                // Planet Mesozoic: Prehistoric Fern Jungle & Eclipse-Reflected Primeval Lagoon!
                col = evalMesozoicLagoon(pH.xz, sunDir, rd, u_time, sh, u_cosmos_life.y);
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x >= 4.5 && u_cosmos_life.x < 5.5) {
                // CERN LHC: 27 km Superconducting Tunnel Guides & 4 Detector Cavern Beam Conduits!
                col = evalCernColliderFloor(pH.xz, sunDir, rd, u_time, sh, u_cosmos_life.y, u_cosmos_life.z, u_cosmos_life.w, max(0.0, u_cosmos_life.x - 5.0));
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x >= 5.5 && u_cosmos_life.x < 6.5) {
                // Nuclear Reactor: PWR-3400 Cherenkov Blue Core Pool & Submerged Control-Rod Lattice!
                col = evalNuclearCherenkovPool(pH.xz, sunDir, rd, u_time, sh, u_cosmos_life.y, u_cosmos_life.z, u_cosmos_life.w);
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x >= 6.5 && u_cosmos_life.x < 7.5) {
                // ITER Tokamak: Toroidal Magnetic Confinement Cryostat Floor & Burning D-T Induction Trench!
                col = evalIterTokamakFloor(pH.xz, sunDir, rd, u_time, sh, u_cosmos_life.y, u_cosmos_life.z, u_cosmos_life.w);
            } else if (siteKind < 0.5 && rPl > 24.0 && u_cosmos_life.x >= 7.5 && u_cosmos_life.x < 8.5) {
                // LIGO Observatory: 4 km Perpendicular Fabry-Perot Laser Arms & Spacetime Quadrupole Floor!
                col = evalLigoInterferometerFloor(pH.xz, sunDir, rd, u_time, sh, u_cosmos_life.y, u_cosmos_life.z, u_cosmos_life.w);
            } else if (siteKind < 0.5 && rPl > 24.0) {
                // Multi-Octave Exoplanet Ocean Swell + Sunset Path Glints + Bioluminescent Coastal Surf Foam!
                float wf = exp(-hitT * 0.011);
                vec2 wp = pH.xz * 0.42;
                float w1 = sin(wp.x * 1.4 + u_time * 1.35) * cos(wp.y * 1.2 - u_time * 0.95);
                float w2 = sin(wp.x * 2.7 - wp.y * 2.2 + u_time * 1.85);
                float w3 = sin(wp.x * 5.8 + wp.y * 4.9 - u_time * 2.65) * 0.45;
                vec3 wN = normalize(vec3((w1 * 0.026 + w2 * 0.014 + w3 * 0.008) * wf, 1.0, (w2 * 0.021 - w1 * 0.014 + w3 * 0.007) * wf));
                vec3 rW = reflect(rd, wN);
                float fresW = 0.04 + 0.96 * pow(1.0 - max(dot(wN, -rd), 0.01), 4.5);
                vec3 reflSky = evalHangoutSky(rW, siteKind, sunDir);
                float sunGl = pow(max(dot(rW, sunDir), 0.0), 96.0) * 3.6 + pow(max(dot(rW, sunDir), 0.0), 22.0) * 0.42;
                // Gentle lapping bioluminescent / mineral coastal surf right around the Obsidian Promenade rim!
                float coastAng = atan(pH.z, pH.x);
                float lapWave = 0.38 * sin(u_time * 1.45 + coastAng * 5.0) + 0.22 * cos(u_time * 2.1 - coastAng * 9.0);
                float dShore = rPl - (24.05 + lapWave * 0.35);
                float foamA = exp(-max(0.0, dShore) * 1.85) * smoothstep(-0.2, 0.22, dShore) * (0.55 + 0.45 * fbm3(pH.xz * 1.35 + vec2(u_time * 0.18, -u_time * 0.12)));
                float foamRim = smoothstep(0.45, 0.0, abs(dShore - 0.55 - 0.25 * sin(u_time * 1.8 + coastAng * 3.0))) * 0.48;
                vec3 deepSea = mix(vec3(0.008, 0.036, 0.112), vec3(0.018, 0.095, 0.185), exp(-max(0.0, dShore) * 0.22));
                if (u_cosmos_life.x >= 1.5 && u_cosmos_life.x < 2.5) {
                    // Planet Hemocord: Sapphire Cu2+ Hemocyanin & Crimson Fe2+ Bioluminescent Twin-Harbor Harmony!
                    float bioPulse = 0.5 + 0.5 * sin(pH.x * 0.35 + u_time * 1.2) * cos(pH.z * 0.35 - u_time * 0.9);
                    vec3 harmGlow = mix(vec3(0.06, 0.32, 0.95), vec3(0.95, 0.18, 0.46), smoothstep(-28.0, 28.0, pH.x));
                    deepSea = mix(deepSea, harmGlow * (0.28 + 0.32 * bioPulse), 0.65);
                } else if (u_cosmos_life.x >= 3.5 && u_cosmos_life.x < 4.5) {
                    // Valkyrie Elysium: Crystal-Turquoise Mediterranean Infinity Lagoon + Rose-Gold Sunset Glints!
                    deepSea = mix(vec3(0.015, 0.145, 0.245), vec3(0.045, 0.32, 0.38), exp(-max(0.0, dShore) * 0.18));
                }
                col = mix(deepSea, reflSky, fresW)
                    + vec3(1.52, 0.64, 0.36) * sunGl
                    + mix(vec3(0.68, 0.92, 1.05), acc1 * 1.35, 0.42) * (foamA * 0.72 + foamRim * 0.55) * wf;
            } else if (siteKind >= 1.5 && rPl > 13.5 && rPl < 22.0) {
                vec3 earthBelow = evalHangoutSky(rd, siteKind, sunDir);
                vec2 gx = abs(fract(pH.xz * 0.38) - 0.5);
                float grid = smoothstep(0.028, 0.008, min(gx.x, gx.y));
                vec3 reflG = evalHangoutSky(reflect(rd, vec3(0.0, 1.0, 0.0)), siteKind, sunDir);
                float fresG = 0.08 + 0.85 * pow(1.0 - max(-rd.y, 0.01), 3.6);
                col = mix(earthBelow * 0.92, reflG, fresG * 0.45)
                    + vec3(0.18, 0.88, 1.45) * grid * 0.42
                    + fireCol * fireAtt * 0.25;
            } else if (siteKind >= 1.5 && rPl >= 22.0) {
                col = evalHangoutSky(rd, siteKind, sunDir);
            } else {
                // Sleek Obsidian Optical Studio Architectural Basalt Tile Promenade + Rain-Slicked Mirror Puddles!
                vec2 tileF = abs(fract(pH.xz * 0.42) - 0.5);
                float grout = smoothstep(0.020, 0.004, min(tileF.x, tileF.y));
                float tileBevel = (smoothstep(0.045, 0.012, tileF.x) - smoothstep(0.012, 0.003, tileF.x)) * sign(fract(pH.x * 0.42) - 0.5);
                float tileBevelZ = (smoothstep(0.045, 0.012, tileF.y) - smoothstep(0.012, 0.003, tileF.y)) * sign(fract(pH.z * 0.42) - 0.5);
                float wetNoise = fbm3(pH.xz * 0.19);
                float wetMask = clamp(smoothstep(0.22, 0.74, wetNoise) * (0.45 + 0.95 * wetCtrl) + max(0.0, wetCtrl - 0.72) * 1.4, 0.0, 1.0);
                // Crisp GTA6/UE5 rain-slicked mirror puddles contrasting against micro-bumped brushed volcanic basalt!
                float puddleMask = smoothstep(0.45, 0.59, wetNoise + 0.14 * wetCtrl) * (1.0 - grout * 0.65);
                float roughF = mix(mix(0.38, 0.18, wetMask), 0.032, puddleMask);
                float dryW = 1.0 - puddleMask * 0.92;
                float grainX = (fbm3(pH.xz * 2.1) - 0.5) * 0.042 + tileBevel * 0.065;
                float grainZ = (fbm3(pH.xz * 2.1 + 5.2) - 0.5) * 0.042 + tileBevelZ * 0.065;
                vec3 nF = normalize(vec3(grainX * dryW, 1.0, grainZ * dryW));
                vec3 rF = reflect(rd, nF);
                float ndvF = max(dot(nF, -rd), 0.01);
                float fresF = 0.04 + 0.96 * pow(1.0 - ndvF, 4.2);

                // Grounded contact ambient occlusion directly beneath companions, player, kiosk, lounge & parked F-35X!
                float floorAO = 1.0;
                for (int ci = 0; ci < 3; ci++) {
                    float dFoot = length(pH.xz - u_hng_comp[ci].xz);
                    floorAO *= mix(0.26, 1.0, smoothstep(0.18, 0.92, dFoot));
                }
                if (u_hng_state.z > 0.5) {
                    float dMe = length(pH.xz - u_hng_player.xz);
                    floorAO *= mix(0.28, 1.0, smoothstep(0.18, 0.88, dMe));
                }
                floorAO *= mix(0.32, 1.0, smoothstep(1.4, 2.8, length(pH.xz - vec2(0.0, 2.0))));
                floorAO *= mix(0.32, 1.0, smoothstep(0.45, 1.25, length(pH.xz - vec2(4.6, -6.8))));
                vec2 shXZ = (siteKind < 0.5) ? vec2(-13.5, -3.0) : ((siteKind < 1.5) ? vec2(-14.5, -2.0) : vec2(-13.0, -1.5));
                floorAO *= mix(0.24, 1.0, smoothstep(2.2, 5.2, length(pH.xz - shXZ)));

                // True volcanic obsidian slate base (#080A10) matching nuclide-research.com
                vec3 baseStone = (siteKind < 0.5)
                    ? vec3(0.026, 0.032, 0.046)
                    : ((siteKind < 1.5) ? vec3(0.068, 0.048, 0.046) : vec3(0.020, 0.024, 0.036));
                if (u_ow_flags.x > 0.5) {
                    baseStone = mix(baseStone, u_ow_ground_rgb * 0.42 + vec3(0.014, 0.016, 0.022), 0.72);
                }
                baseStone *= (0.80 + 0.30 * fbm3(pH.xz * 0.52)) * (1.0 - 0.52 * grout);
                // VTG v17.0: Wet-surface porosity darkening (rho^1.6) inside puddles for rich volcanic obsidian mirror depth!
                float wetGainU = (u_gfx_atmo.z > 0.01) ? clamp(u_gfx_atmo.z, 0.3, 1.0) : 0.82;
                baseStone = mix(baseStone, pow(max(baseStone, vec3(0.002)), vec3(1.45)), puddleMask * wetGainU * 0.65);
                vec3 hF = normalize(sunDir - rd);
                float specF = min(1.55, D_GGX(max(dot(nF, hF), 0.0), roughF) * V_SmithGGX_Hammon(ndvF, max(sunDir.y, 0.02), roughF) * max(sunDir.y, 0.0));
                vec3 reflF = evalHangoutSky(rF, siteKind, sunDir);
                // Restrained cool obsidian space reflection on Aetherion Sky-Deck (prevents tan/white floor wash!)
                if (siteKind >= 1.5) {
                    reflF = min(reflF, vec3(0.55, 0.65, 0.85)) * vec3(0.62, 0.74, 0.98);
                }
                // Planar mirror reflections of glowing Observatory Spire Triad, Holo-Orrery & Studio Monuments inside wet puddles!
                if (siteKind < 0.5) {
                    vec3 obsDir = normalize(vec3(18.0, 13.5, 26.0) - pH);
                    float obsRefl = pow(max(dot(rF, obsDir), 0.0), mix(18.0, 72.0, puddleMask)) * (0.35 * wetMask + 0.95 * puddleMask);
                    reflF += mix(acc1, acc2, 0.5 + 0.5 * sin(pH.x * 0.35)) * obsRefl * 1.15;
                }
                vec3 orrDir = normalize(vec3(0.0, 1.88, 2.0) - pH);
                float orrRefl = pow(max(dot(rF, orrDir), 0.0), mix(16.0, 58.0, puddleMask)) * (0.28 * wetMask + 0.88 * puddleMask);
                reflF += mix(vec3(1.65, 0.92, 0.42), mix(acc1, acc2, 0.5), 0.48) * orrRefl * 0.85;
                int pReflN = min(u_studio_prop_count, 4);
                for (int pi = 0; pi < 4; pi++) {
                    if (pi >= pReflN) break;
                    vec3 mPos = vec3(u_studio_props[pi].x, 2.4, u_studio_props[pi].z);
                    vec3 mDir = normalize(mPos - pH);
                    float mRefl = pow(max(dot(rF, mDir), 0.0), mix(24.0, 88.0, puddleMask)) * puddleMask * exp(-length(mPos.xz - pH.xz) * 0.085);
                    reflF += ((mod(float(pi), 2.0) < 0.5) ? acc1 : acc2) * mRefl * 1.25;
                }
                float reflGain = (siteKind >= 1.5) ? mix(0.14, 0.42, max(wetMask, puddleMask)) : mix(0.16, 0.72, max(wetMask * 0.75, puddleMask));
                vec3 surf = baseStone * (0.24 + 0.88 * max(sunDir.y, 0.0) * sh) * floorAO
                          + vec3(0.98, 0.92, 0.86) * specF * sh * 0.42 * floorAO
                          + reflF * fresF * reflGain * (0.45 + 0.55 * floorAO)
                          + fireCol * fireAtt * (0.55 + 1.15 * fresF * wetMask);

                // Warm architectural indirect cove glow beneath curved lounge benches + Kiosk ring
                if (u_floral_fx.x > 0.5) {
                    // Floralverrse living wildflower border beds weaving naturally along the Obsidian Botanical Pad!
                    float bedRing = smoothstep(14.5, 18.2, rPl) * (1.0 - smoothstep(23.5, 24.2, rPl));
                    float bedPatch = smoothstep(0.32, 0.68, fbm3(pH.xz * 0.28 + 2.4)) * bedRing;
                    if (bedPatch > 0.02) {
                        vec3 meadowBorder = evalFloralverrseMeadow(pH.xz, sunDir, rd, u_time, sh);
                        surf = mix(surf, meadowBorder, bedPatch * 0.92);
                    }
                }
                float dBenchRing = abs(length(pH.xz - vec2(0.0, 2.0)) - 3.85);
                surf += vec3(1.35, 0.78, 0.36) * exp(-dBenchRing * 3.2) * 0.26;
                float dKioskRing = smoothstep(0.11, 0.015, abs(length(pH.xz - vec2(4.6, -6.8)) - 1.15));
                surf += mix(acc1, acc2, 0.5 + 0.5 * sin(u_time * 2.2)) * dKioskRing * 0.88;

                // Refined Nuclide Research ||| Optical Triad Floor Hairlines + Radial Compass Grooves!
                float rInner = smoothstep(0.09, 0.015, abs(rPl - 8.5));
                float rOuter = smoothstep(0.12, 0.02, abs(rPl - 23.2));
                float aFloor = atan(pH.z, pH.x);
                float compassTick = smoothstep(0.992, 0.999, abs(cos(aFloor * 12.0))) * smoothstep(19.5, 20.2, rPl) * smoothstep(23.1, 22.6, rPl);
                surf += acc1 * 1.38 * rOuter * 0.65 + vec3(0.84, 0.88, 0.96) * (rInner * 0.34 + compassTick * 0.28);
                float padRing = smoothstep(0.14, 0.02, abs(length(pH.xz - shXZ) - 6.8));
                surf += mix(acc1 * 1.32, acc2 * 1.32, smoothstep(-6.0, 6.0, pH.x - shXZ.x)) * padRing * 0.76;

                // Grounded Real-Time Bounced Wet Floor Reflection from Parked F-35X Plasma Exhaust & Nav Strobes!
                vec2 dShipF = pH.xz - shXZ;
                float rShip2 = dot(dShipF, dShipF);
                if (rShip2 < 85.0) {
                    vec3 exhC = (u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85);
                    float exhBounce = exp(-rShip2 * 0.055) * (0.28 + 0.58 * wetMask * fresF);
                    surf += exhC * exhBounce * 0.34;
                }

                // Subtle Interactive Player Optical Footstep Resonance Ripple Ring beneath EVA Boots!
                if (u_hng_state.z > 0.5) {
                    float dMeF = length(pH.xz - u_hng_player.xz);
                    float spdMe = clamp(u_hng_meta.w, 0.0, 1.5);
                    float ripCyc = fract(u_time * (0.55 + spdMe * 1.15));
                    float ripRad = 0.56 + ripCyc * (0.45 + 0.85 * spdMe);
                    float ripRing = smoothstep(0.08, 0.01, abs(dMeF - ripRad)) * (1.0 - ripCyc) * (0.16 + 0.52 * spdMe);
                    float idleRing = smoothstep(0.06, 0.01, abs(dMeF - 0.62)) * 0.24;
                    surf += mix(acc1, acc2, ripCyc) * (ripRing + idleRing);
                }

                for (int ci = 0; ci < 3; ci++) {
                    float dC = length(pH.xz - u_hng_comp[ci].xz);
                    float spk = u_hng_comp_col[ci].w;
                    float cSpdF = (ci == 0) ? u_hng_comp_anim.x : ((ci == 1) ? u_hng_comp_anim.y : u_hng_comp_anim.z);
                    float ringRad = 0.76 + spk * 0.22 * sin(u_time * 8.0);
                    float halo = smoothstep(0.12, 0.015, abs(dC - ringRad));
                    // Living Companion Optical Footstep Ripples across wet basalt when walking over!
                    float cStepRip = 0.0;
                    if (cSpdF > 0.06) {
                        float cCyc = fract(u_time * (0.95 + cSpdF * 1.05) + float(ci) * 0.31);
                        float cRad = 0.42 + cCyc * (0.68 + 0.52 * cSpdF);
                        cStepRip = smoothstep(0.08, 0.01, abs(dC - cRad)) * (1.0 - cCyc) * clamp(cSpdF, 0.0, 1.0) * 0.62;
                    }
                    // Soft colored EVA floor bounce glow onto wet obsidian tiles beneath each companion!
                    float compBounce = exp(-dC * dC * 0.38) * (0.16 + 0.35 * wetMask * fresF) * (1.0 + 0.85 * spk);
                    surf += u_hng_comp_col[ci].rgb * (halo * (0.35 + 1.55 * spk * max(0.4, u_hng_meta.z)) + cStepRip + compBounce * 0.38);
                }
                col = surf;
            }
        } else {
            // IQ Zero-Unroll Tetrahedron Normal (1 NIR copy instead of 4 -> 5x faster Mesa link!)
            vec3 nH = vec3(0.0);
            int nIter = (u_max_steps > 0) ? 4 : 0;
            for (int ni = 0; ni < nIter; ni++) {
                vec3 e = 0.5773 * (2.0 * vec3(float(((ni + 3) >> 1) & 1), float((ni >> 1) & 1), float(ni & 1)) - 1.0);
                nH += e * mapHangoutWorld(pH + 0.025 * e, siteKind, u_time, propMask).x;
            }
            nH = normalize(nH + vec3(1e-5));
            float ndl = max(dot(nH, sunDir), 0.0);
            float ndv = max(dot(nH, -rd), 0.02);
            vec3 hV = normalize(sunDir - rd);
            float ndh = max(dot(nH, hV), 0.0);
            float fres = 0.04 + 0.96 * pow(1.0 - ndv, 4.2);
            float ao = clamp(0.42 + 0.58 * clamp(mapHangoutShadow(pH + nH * 0.5, siteKind) / 0.5, 0.0, 1.0), 0.30, 1.0);
            vec3 lFire = toFire / max(0.1, dFire);
            float fireLit = max(dot(nH, lFire), 0.0) / (1.0 + 0.065 * dFire * dFire);
            vec3 skyAmb = mix(vec3(0.16, 0.14, 0.22), vec3(0.38, 0.44, 0.62), 0.5 + 0.5 * nH.y);
            vec3 reflEnv = evalHangoutSky(reflect(rd, nH), siteKind, sunDir);

            if (hitMat < 40.5) {
                // Monumental Brushed Fluted Titanium-Obsidian Megastructure + Recessed Mullioned Interior Observatory Galleries!
                float gSt = fbm3(pH.xz * 0.35 + vec2(0.0, pH.y * 0.20));
                float flute = 0.5 + 0.5 * sin((pH.x + pH.z) * 5.2);
                float rgh = mix(0.15, 0.36, gSt * 0.75 + flute * 0.25);
                float spc = D_GGX(ndh, rgh) * V_SmithGGX_Hammon(ndv, ndl, rgh) * ndl;
                float slit = smoothstep(0.93, 0.99, sin(pH.y * 0.85)) * step(3.5, pH.y);
                // Recessed multi-story panoramic observatory windows with dark mullions & warm ceiling-to-floor interior gradient!
                float isTowerWin = (siteKind < 0.5) ? step(15.0, pH.z) : ((siteKind < 1.5) ? step(24.0, pH.z) : 0.0);
                float flrY = fract(pH.y * 0.38);
                float bayX = fract((pH.x + pH.z) * 0.42);
                float roomOcc = hash12(floor(vec2((pH.x + pH.z) * 0.42, pH.y * 0.38)));
                float mullion = smoothstep(0.04, 0.09, abs(fract(bayX * 3.0) - 0.5));
                float ceilGrad = mix(0.55, 1.28, smoothstep(0.30, 0.68, flrY));
                float winBox = isTowerWin * mullion
                             * smoothstep(0.28, 0.35, flrY) * smoothstep(0.72, 0.65, flrY)
                             * smoothstep(0.15, 0.24, bayX) * smoothstep(0.85, 0.76, bayX)
                             * step(4.0, pH.y) * smoothstep(0.32, 0.58, roomOcc) * (1.0 - abs(nH.y));
                vec3 winTint = (roomOcc > 0.78) ? mix(acc1, acc2, fract(roomOcc * 7.3)) * 1.15 : vec3(1.52, 0.96, 0.52);
                vec3 alb = mix(vec3(0.048, 0.060, 0.088), vec3(0.15, 0.175, 0.23), gSt * 0.70 + flute * 0.30);
                col = alb * (skyAmb * 0.65 + vec3(1.18, 0.92, 0.76) * ndl * sh + fireCol * fireLit * 0.8) * ao
                    + vec3(1.12, 0.96, 0.86) * spc * sh * (0.78 + 0.35 * flute) + reflEnv * fres * 0.58
                    + vec3(1.35, 0.88, 0.48) * slit * 0.68
                    + winTint * winBox * ceilGrad * 0.88;
            } else if (hitMat < 41.5) {
                float spD = D_GGX(ndh, 0.06) * V_SmithGGX_Hammon(ndv, ndl, 0.06) * ndl;
                col = mix(vec3(0.03, 0.08, 0.16), reflEnv, clamp(0.22 + 0.78 * fres, 0.0, 0.92)) + vec3(1.5, 1.0, 0.7) * spD;
            } else if (hitMat < 42.5) {
                col = acc1 * 1.62 + mix(acc1, vec3(1.0), 0.35) * fres * 0.45;
            } else if (hitMat < 43.5) {
                col = acc2 * 1.62 + mix(acc2, vec3(1.0), 0.35) * fres * 0.45;
            } else if (hitMat < 44.5) {
                col = vec3(1.42, 1.54, 1.78);
            } else if (hitMat < 45.5) {
                float swirl = 0.72 + 0.28 * sin(pH.x * 6.0 + u_time * 5.0) * cos(pH.z * 6.0 - u_time * 4.2);
                col = vec3(2.85, 1.48, 0.46) * swirl * fireFlicker;
            } else if (hitMat < 46.5) {
                float spL = D_GGX(ndh, 0.26) * V_SmithGGX_Hammon(ndv, ndl, 0.26) * ndl;
                col = vec3(0.068, 0.072, 0.092) * (skyAmb * 0.72 + ndl * sh + fireCol * fireLit * 1.15) * ao + vec3(0.95, 0.86, 0.78) * spL * 0.62 + reflEnv * fres * 0.38;
            } else if (hitMat < 47.1) {
                col = mix(acc1 * 1.95, acc2 * 1.95, 0.5 + 0.5 * sin(u_time * 1.4 + pH.x * 1.8));
            } else if (hitMat < 47.5) {
                // Live Animated In-Game GEM-N Terminal Kiosk Display Screen!
                float wave = smoothstep(0.06, 0.01, abs(fract(pH.y * 5.5) - 0.5 + 0.26 * sin(pH.x * 11.0 + u_time * 3.4)));
                float gridS = smoothstep(0.05, 0.01, min(abs(fract(pH.x * 8.0) - 0.5), abs(fract(pH.y * 8.0) - 0.5)));
                col = vec3(0.025, 0.038, 0.068) + acc1 * gridS * 0.45 + mix(acc1, acc2, 0.5 + 0.5 * sin(pH.x * 4.0 + u_time)) * wave * 2.1 + reflEnv * fres * 0.35;
            } else if (hitMat < 48.2) {
                // Parked Multi-Gen Fighter Stealth Hull + Sawtooth RAM Panel Seams + Pad Uplight + Pulsing Nav Strobes!
                vec3 hullRgb = (u_fleet_exh.w > 0.5) ? u_fleet_hull.xyz : ((u_studio_exhaust.w > 0.5) ? u_studio_ship.xyz : vec3(0.048, 0.056, 0.074));
                vec3 sLoc = pH - ((siteKind < 0.5) ? vec3(-13.5, 1.35, -3.0) : ((siteKind < 1.5) ? vec3(-14.5, 1.35, -2.0) : vec3(-13.0, 1.35, -1.5)));
                sLoc.xz = rot2(-0.55) * sLoc.xz;
                float ramSeam = smoothstep(0.95, 0.995, max(abs(sin(sLoc.z * 3.4 + abs(sLoc.x) * 2.2)), abs(sin(sLoc.x * 4.2))));
                float spS = D_GGX(ndh, 0.15) * V_SmithGGX_Hammon(ndv, ndl, 0.15) * ndl;
                float padUplight = max(0.0, -nH.y) * exp(-max(0.0, pH.y) * 0.85);
                vec3 hullMod = mix(hullRgb, hullRgb * 1.48 + vec3(0.035, 0.042, 0.055), ramSeam * 0.65);
                col = hullMod * (skyAmb * 0.78 + vec3(1.22, 0.98, 0.88) * ndl * sh + fireCol * fireLit * 0.72) * ao
                    + vec3(1.08, 1.04, 1.00) * spS * sh * 1.18 + reflEnv * fres * 0.78
                    + mix(acc1, acc2, 0.5) * padUplight * 0.28;
                float strobePulse = 0.55 + 0.45 * pow(max(0.0, sin(u_time * 3.8)), 4.0);
                float portNav = exp(-dot(sLoc - vec3(-4.35, 0.34, -1.10), sLoc - vec3(-4.35, 0.34, -1.10)) * 22.0);
                float stbdNav = exp(-dot(sLoc - vec3( 4.35, 0.34, -1.10), sLoc - vec3( 4.35, 0.34, -1.10)) * 22.0);
                col += (vec3(2.8, 0.25, 0.48) * portNav + vec3(0.25, 0.85, 2.8) * stbdNav) * strobePulse;
            } else if (hitMat < 48.6) {
                // Parked F-35X Customizable Reflective Stealth Canopy (0=Gold ITO, 1=Smoked, 2=Sapphire, 3=Rose Quartz)
                float cCode = (u_studio_exhaust.w > 0.5) ? u_studio_ship.w : 0.0;
                vec3 cT = (cCode < 0.5) ? vec3(1.25, 0.98, 0.54)
                        : ((cCode < 1.5) ? vec3(0.28, 0.32, 0.42)
                        : ((cCode < 2.5) ? vec3(0.36, 0.82, 1.35) : vec3(1.32, 0.48, 0.92)));
                float spC = D_GGX(ndh, 0.06) * V_SmithGGX_Hammon(ndv, ndl, 0.06) * ndl;
                float ccCanopy = D_GGX(ndh, 0.030) * V_SmithGGX_Hammon(ndv, ndl, 0.030) * ndl;
                col = mix(cT * 0.14, reflEnv * cT, clamp(0.28 + 0.72 * fres, 0.0, 0.96))
                    + cT * 1.45 * spC + vec3(1.15, 1.22, 1.38) * ccCanopy * 0.65;
            } else if (hitMat < 49.0) {
                // Parked F-35X Customizable Idling Plasma Vector Nozzle Core!
                vec3 eRgb = (u_studio_exhaust.w > 0.5) ? u_studio_exhaust.xyz : vec3(0.28, 0.82, 2.85);
                col = eRgb * (0.85 + 0.15 * sin(u_time * 10.0));
            } else if (hitMat < 49.5) {
                // Next-Gen Smoked Refractive Crystal Bio-Dome + Layered Botanical Forest + Warm Hydroponic Base Glow!
                vec3 dDir = normalize(nH);
                float uH = atan(dDir.z, dDir.x) * 5.0, vH = asin(clamp(dDir.y, -1.0, 1.0)) * 5.8;
                float rib = smoothstep(0.036, 0.010, min(min(abs(fract(uH) - 0.5), abs(fract(vH + uH * 0.5) - 0.5)), abs(fract(vH - uH * 0.5) - 0.5)));
                float foliA = fbm3(pH.xz * 0.22);
                float foliB = fbm3(pH.xz * 0.52 + vec2(pH.y * 0.08, 1.4));
                float baseWarm = exp(-max(0.0, pH.y - 1.5) * 0.28);
                // Sleek warm equatorial airlock promenade glow strictly on giant colony bio-domes (r > 13m)
                float airlockBand = smoothstep(13.0, 17.5, length(pH.xz))
                                  * smoothstep(0.30, 0.85, pH.y) * smoothstep(2.45, 1.35, pH.y);
                vec3 interior = mix(vec3(0.015, 0.11, 0.055), vec3(0.11, 0.48, 0.22), smoothstep(0.24, 0.78, foliA * 0.65 + foliB * 0.35)) * (0.55 + 0.65 * ndl)
                              + vec3(0.68, 0.52, 0.24) * baseWarm * 0.55
                              + vec3(1.48, 0.96, 0.52) * airlockBand * 0.48;
                float spDome = D_GGX(ndh, 0.07) * V_SmithGGX_Hammon(ndv, ndl, 0.07) * ndl;
                vec3 glassD = mix(interior, reflEnv * 0.92, clamp(0.24 + 0.74 * fres, 0.0, 0.92)) + vec3(1.2, 1.0, 0.85) * spDome * 0.65;
                vec3 strutD = vec3(0.16, 0.19, 0.24) * (0.38 + 0.95 * ndl) + vec3(0.95, 0.92, 0.88) * spDome * 0.45;
                col = mix(glassD, strutD, rib * 0.88);
            } else if (hitMat >= 50.0 && hitMat < 53.0) {
                // Red Blood (Human Woman) 3P Radiant Crimson-Rose Aerospace Couture Suit & Tiara Halo
                vec3 redBloodGlow = vec3(0.98, 0.26, 0.48);
                float spA = D_GGX(ndh, 0.16) * V_SmithGGX_Hammon(ndv, ndl, 0.16) * ndl;
                if (hitMat < 50.5) {
                    vec3 sRgb = (u_studio_exhaust.w > 0.5) ? u_studio_suit.xyz : vec3(0.18, 0.11, 0.16);
                    float panelSeam = smoothstep(0.90, 0.99, abs(sin(pH.y * 24.0)));
                    float carbonWeave = 0.93 + 0.07 * sin((pH.x + pH.y) * 90.0) * cos((pH.z - pH.y) * 90.0);
                    float silkWeave = carbonWeave;
                    float upperAcc = smoothstep(1.22, 1.44, pH.y) * 0.24;
                    float collarTrim = smoothstep(0.032, 0.006, abs(pH.y - 1.41)) * 0.85;
                    vec3 armorRgb = mix(sRgb * silkWeave * (1.0 - 0.26 * panelSeam), vec3(0.86, 0.78, 0.84), upperAcc);
                    float rimWrap = pow(1.0 - ndv, 2.6);
                    col = armorRgb * (skyAmb * 0.78 + vec3(1.24, 0.98, 0.90) * ndl * sh + fireCol * fireLit * 1.15) * ao
                        + vec3(1.08, 0.98, 1.00) * spA * 1.12 + reflEnv * fres * 0.58 + redBloodGlow * rimWrap * 0.48
                        + redBloodGlow * collarTrim * 1.20;
                } else if (hitMat < 51.5) {
                    float vCode = (u_studio_exhaust.w > 0.5) ? u_studio_suit.w : 3.0;
                    vec3 vT = (vCode < 0.5) ? vec3(0.45, 0.82, 1.35)
                            : ((vCode < 1.5) ? vec3(1.35, 1.05, 0.55)
                            : ((vCode < 2.5) ? vec3(0.22, 0.26, 0.34) : vec3(1.42, 0.48, 0.84)));
                    float ccVisor = D_GGX(ndh, 0.032) * V_SmithGGX_Hammon(ndv, ndl, 0.032) * ndl;
                    col = mix(vT * 0.22, reflEnv * vT, clamp(0.35 + 0.65 * fres, 0.0, 0.96))
                        + vT * 1.45 * pow(ndh, 96.0) + mix(redBloodGlow, vec3(1.28), 0.62) * ccVisor * 0.62;
                } else {
                    col = mix(redBloodGlow, vec3(1.00, 0.58, 0.76), smoothstep(1.18, 1.52, pH.y)) * 2.25;
                }
            } else if (hitMat >= 60.0) {
                // Blue Bloods (Autonomous AI Women) Radiant Sapphire-Cobalt Aerospace Couture & Starlight Tiara
                int cIdx = int(mod(hitMat - 60.0, 3.0));
                vec3 rawAcc = (cIdx == 0) ? u_hng_comp_col[0].rgb : ((cIdx == 1) ? u_hng_comp_col[1].rgb : u_hng_comp_col[2].rgb);
                vec3 acc = mix(vec3(0.22, 0.70, 1.00), rawAcc, 0.38);
                float spk = (cIdx == 0) ? u_hng_comp_col[0].w : ((cIdx == 1) ? u_hng_comp_col[1].w : u_hng_comp_col[2].w);
                float spC = D_GGX(ndh, 0.16) * V_SmithGGX_Hammon(ndv, ndl, 0.16) * ndl;
                if (hitMat < 62.5) {
                    float panelC = smoothstep(0.90, 0.99, abs(sin(pH.y * 24.0)));
                    float weaveC = 0.93 + 0.07 * sin((pH.x + pH.y) * 90.0) * cos((pH.z - pH.y) * 90.0);
                    float upperTone = smoothstep(0.92, 1.34, pH.y);
                    vec3 suitBase = mix(vec3(0.065, 0.095, 0.165), vec3(0.80, 0.86, 0.96), upperTone * 0.76) * weaveC * (1.0 - 0.24 * panelC);
                    suitBase = mix(suitBase, acc * 0.58, 0.22);
                    float rimWrapC = pow(1.0 - ndv, 2.6);
                    col = suitBase * (skyAmb * 0.76 + vec3(1.22, 1.00, 0.92) * ndl * sh + fireCol * fireLit * 1.15) * ao
                        + vec3(1.04, 1.04, 1.08) * spC * 1.08 + reflEnv * fres * 0.44 + acc * rimWrapC * (0.48 + 0.95 * spk);
                } else if (hitMat < 65.5) {
                    float ccCompV = D_GGX(ndh, 0.032) * V_SmithGGX_Hammon(ndv, ndl, 0.032) * ndl;
                    col = mix(acc * 0.22, reflEnv * 0.85 + acc * 0.58, clamp(0.32 + 0.68 * fres, 0.0, 0.95))
                        + vec3(1.42, 1.50, 1.65) * pow(ndh, 96.0) + mix(acc, vec3(1.30), 0.58) * ccCompV * 0.58;
                } else {
                    col = acc * (1.95 + 2.4 * spk * max(0.35, u_hng_meta.z));
                }
            }
        }

        if (siteKind < 1.5 || (u_ow_flags.x > 0.5 && u_ow_flags.w > 0.5)) {
            float fogH = 1.0 - exp(-hitT * 0.0014 * hazeCtrl);
            vec3 fogC = (siteKind < 0.5) ? mix(vec3(0.04, 0.06, 0.14), mix(acc1, acc2, 0.5) * 0.30, 0.26) : vec3(0.42, 0.20, 0.14);
            if (u_ow_flags.x > 0.5) {
                fogC = mix(fogC, u_ow_dust_rgb * 0.68, (u_ow_flags.w > 0.5) ? 0.42 : 0.28);
            }
            col = mix(col, fogC, clamp(fogH, 0.0, 0.34));
        }
    }

    // Floralverrse & Cosmos Living Worlds Bioluminescent Drifting Life Motes (Pollen, Voynich Sparks, Harmony Fireflies)!
    if (u_floral_fx.x > 0.5 || u_cosmos_life.x > 0.5) {
        int nPm = (u_max_steps > 0) ? 8 : 0;
        for (int pm = 0; pm < nPm; pm++) {
            float fpm = float(pm);
            float pAng = fpm * 0.7854 + u_time * (0.18 + 0.04 * fpm);
            float pRad = 3.2 + 5.8 * fract(fpm * 0.37 + 0.15);
            vec3 pPos = u_hng_player.xyz + vec3(cos(pAng) * pRad, 0.75 + 2.2 * (0.5 + 0.5 * sin(u_time * 0.8 + fpm * 1.9)), sin(pAng) * pRad);
            vec3 toP = pPos - ro;
            float tP = dot(toP, rd);
            if (tP > 0.4 && tP < hitT) {
                float dP = length(toP - rd * tP);
                vec3 pColA = (u_cosmos_life.x > 0.5 && u_cosmos_life.x < 1.5) ? vec3(1.38, 1.02, 0.34)
                           : ((u_cosmos_life.x >= 1.5 && u_cosmos_life.x < 2.5) ? vec3(0.24, 0.78, 1.48)
                           : ((u_cosmos_life.x >= 2.5 && u_cosmos_life.x < 3.5) ? vec3(0.34, 1.28, 0.62)
                           : ((u_cosmos_life.x >= 4.5 && u_cosmos_life.x < 5.5) ? vec3(0.22, 0.76, 1.62)
                           : ((u_cosmos_life.x >= 5.5 && u_cosmos_life.x < 6.5) ? vec3(0.10, 0.66, 1.95)
                           : vec3(1.35, 0.88, 0.34)))));
                vec3 pColB = (u_cosmos_life.x > 0.5 && u_cosmos_life.x < 1.5) ? vec3(0.24, 0.92, 0.96)
                           : ((u_cosmos_life.x >= 1.5 && u_cosmos_life.x < 2.5) ? vec3(1.42, 0.28, 0.58)
                           : ((u_cosmos_life.x >= 2.5 && u_cosmos_life.x < 3.5) ? vec3(1.35, 0.72, 0.28)
                           : ((u_cosmos_life.x >= 4.5 && u_cosmos_life.x < 5.5) ? vec3(1.52, 0.34, 0.74)
                           : ((u_cosmos_life.x >= 5.5 && u_cosmos_life.x < 6.5) ? vec3(0.62, 0.94, 1.65)
                           : vec3(1.28, 0.42, 0.84)))));
                vec3 pCol = (mod(fpm, 2.0) < 0.5) ? pColA : pColB;
                col += pCol * exp(-(dP * dP) / 0.0022) * (0.65 + 0.35 * sin(u_time * 2.4 + fpm)) * 0.85;
            }
        }
    }

    // Cinema Volumetric Hearth Glow + 6 Convective Floating Plasma Embers + 3D Speaking Waveform Halo + Sun Shafts!
    vec3 toF = firePos - ro;
    float tF = dot(toF, rd);
    if (tF > 0.2 && tF < hitT) {
        float dLine = length(toF - rd * tF);
        col += vec3(1.45, 0.72, 0.24) * exp(-dLine * 1.15) * 0.24 * fireFlicker;
    }
    // Translucent Holographic Upward Projection Cone + Living 3D Orbiting Mini-Orrery System above Central Lounge!
    float tFlow = (u_studio_exhaust.w > 0.5) ? clamp(u_studio_acc2.w, 0.0, 2.5) : 1.0;
    float tPart = u_time * max(0.06, tFlow);
    {
        vec3 holoBase = vec3(0.0, 1.88, 2.0);
        vec3 toH = holoBase - ro;
        float tH = dot(toH, rd);
        if (tH > 0.2 && tH < hitT) {
            vec3 pC = ro + rd * tH;
            float dyH = pC.y - 0.88;
            if (dyH > 0.0 && dyH < 2.25) {
                float rCone = length(pC.xz - vec2(0.0, 2.0));
                float targetR = 0.22 + dyH * 0.52;
                float shellH = exp(-abs(rCone - targetR) * 14.0) * smoothstep(0.0, 0.25, dyH) * smoothstep(2.25, 0.75, dyH);
                float scanL = 0.65 + 0.35 * sin(dyH * 28.0 - u_time * 4.5);
                col += mix(acc1, acc2, clamp(dyH / 2.2, 0.0, 1.0)) * shellH * scanL * 0.24;
            }
            // Central luminous 3D holographic host star + corona hovering inside the projection beam!
            float dStarO = length(toH - rd * tH);
            vec3 hStarCol = (siteKind < 0.5) ? vec3(2.45, 0.88, 0.48) : ((siteKind < 1.5) ? vec3(2.40, 1.88, 1.12) : mix(acc1, vec3(1.5), 0.55) * 1.9);
            col += hStarCol * (exp(-(dStarO * dStarO) / 0.011) * 1.25 + exp(-dStarO * 5.2) * 0.22);
        }
        // Horizontal tilted holographic orbital plane rings + 3 live orbiting 3D miniature planets!
        if (abs(rd.y) > 0.025) {
            float tOrr = (holoBase.y - ro.y) / rd.y;
            if (tOrr > 0.2 && tOrr < hitT) {
                vec3 pOrr = ro + rd * tOrr;
                float rOrr = length(pOrr.xz - holoBase.xz);
                float holoRings = exp(-abs(rOrr - 0.36) * 52.0) * 0.65
                                + exp(-abs(rOrr - 0.58) * 52.0) * 0.85
                                + exp(-abs(rOrr - 0.82) * 52.0) * 0.65;
                col += mix(acc1, acc2, clamp((rOrr - 0.30) / 0.55, 0.0, 1.0)) * holoRings * 0.42;
            }
        }
        for (int op = 0; op < 3; op++) {
            float fop = float(op);
            float oRad = 0.36 + fop * 0.23;
            float oAng = tPart * (1.15 - fop * 0.28) + fop * 2.15;
            vec3 oPos = holoBase + vec3(cos(oAng) * oRad, 0.05 * sin(oAng * 2.0 + fop), sin(oAng) * oRad);
            vec3 toO = oPos - ro;
            float tO = dot(toO, rd);
            if (tO > 0.2 && tO < hitT) {
                float dO = length(toO - rd * tO);
                vec3 oCol = (op == 0) ? acc2 : ((op == 1) ? acc1 : vec3(0.75, 0.92, 1.35));
                col += oCol * (exp(-(dO * dO) / 0.0028) * 1.65 + exp(-dO * 14.0) * 0.28);
            }
        }
    }
    // 6 Animated Warm Convective Plasma Embers + Time-Flow Reactive Atmospheric Twilight Motes!
    for (int em = 0; em < 6; em++) {
        float fem = float(em);
        float cyc = fract(tPart * (0.20 + 0.04 * fem) + fem * 0.173);
        float eAng = fem * 1.047 + tPart * (0.75 + 0.15 * fem) + cyc * 2.4;
        float eRad = 0.24 + 0.42 * sin(cyc * PI) * (0.65 + 0.35 * sin(fem * 2.7));
        vec3 ePos = vec3(cos(eAng) * eRad, 1.05 + cyc * 2.65, 2.0 + sin(eAng) * eRad);
        vec3 toE = ePos - ro;
        float tE = dot(toE, rd);
        if (tE > 0.2 && tE < hitT) {
            float dE = length(toE - rd * tE);
            float eFade = smoothstep(0.0, 0.14, cyc) * smoothstep(1.0, 0.55, cyc);
            vec3 eCol = mix(vec3(2.8, 1.35, 0.42), mix(acc1, acc2, fract(fem * 0.5)) * 1.6, 0.22);
            col += eCol * exp(-(dE * dE) / 0.0014) * eFade * 0.95;
        }
        // Ambient drifting twilight stardust mote across promenade (reacts to GEM-N Studio time flow & triad colors!)
        float mAng = fem * 1.047 + tPart * 0.16;
        vec3 mPos = vec3(cos(mAng) * (5.5 + 1.8 * fem), 1.4 + 1.6 * sin(tPart * 0.55 + fem * 1.7), -2.5 + sin(mAng) * (4.8 + 1.2 * fem));
        vec3 toM = mPos - ro;
        float tM = dot(toM, rd);
        if (tM > 0.5 && tM < hitT) {
            float dM = length(toM - rd * tM);
            vec3 mCol = (mod(fem, 2.0) < 0.5) ? acc1 : acc2;
            col += mix(mCol, vec3(1.4, 1.15, 0.85), 0.45) * exp(-(dM * dM) / 0.0022) * 0.46;
        }
    }
    // Floating 3D Holographic Voice Waveform Halo hovering gracefully above actively speaking companion!
    for (int ci = 0; ci < 3; ci++) {
        float spk = u_hng_comp_col[ci].w;
        if (spk > 0.35) {
            float haloY = u_hng_comp[ci].y + 2.08 + 0.04 * sin(u_time * 4.2);
            if (abs(rd.y) > 0.02) {
                float tHalo = (haloY - ro.y) / rd.y;
                if (tHalo > 0.2 && tHalo < hitT) {
                    vec3 pHalo = ro + rd * tHalo;
                    vec2 dXZ = pHalo.xz - u_hng_comp[ci].xz;
                    float rH = length(dXZ);
                    float aH = atan(dXZ.y, dXZ.x);
                    float waveMod = 0.045 * max(0.35, u_hng_meta.z) * sin(aH * 8.0 + u_time * 12.0);
                    float ring = exp(-abs(rH - (0.34 + waveMod)) * 58.0);
                    float bars = 0.55 + 0.45 * abs(sin(aH * 12.0 - u_time * 9.0));
                    col += u_hng_comp_col[ci].rgb * ring * bars * spk * 1.65;
                }
            }
        }
    }
    if (siteKind < 0.5) {
        // Sky-Piercing Sapphire-Pink Optical Laser Beacon rising from the TRAPPIST-1 e Observatory Spire Crown!
        vec2 dSpXZ = vec2(18.0, 26.0) - ro.xz;
        float tSp = dot(dSpXZ, rd.xz) / max(dot(rd.xz, rd.xz), 1e-4);
        if (tSp > 1.0 && tSp < hitT) {
            vec3 pSp = ro + rd * tSp;
            if (pSp.y > 41.5) {
                float rSp = length(pSp.xz - vec2(18.0, 26.0));
                float crownBeam = exp(-rSp * 3.8) * smoothstep(41.5, 45.0, pSp.y) * exp(-(pSp.y - 41.5) * 0.012);
                col += mix(acc1, acc2, smoothstep(42.0, 120.0, pSp.y)) * crownBeam * 0.65;
            }
        }
    }
    if (siteKind < 1.5) {
        // 3-Step Interleaved-Gradient-Noise Shadow-Occluded Volumetric Crepuscular God-Rays (tight sun cone!)
        float sunPhase = pow(max(dot(rd, sunDir), 0.0), 8.0);
        if (sunPhase > 0.08 && hitT > 2.2) {
            float jtrG = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
            float tEndG = min(hitT, 24.0);
            float godRayAcc = 0.0;
            for (int gi = 0; gi < 3; gi++) {
                float tG = mix(2.2, tEndG, (float(gi) + jtrG) * 0.3333);
                vec3 pG = ro + rd * tG;
                float occG = smoothstep(-0.15, 1.15, mapHangoutShadow(pG + sunDir * 0.85, siteKind));
                godRayAcc += occG * exp(-max(0.0, pG.y) * 0.14);
            }
            godRayAcc *= 0.3333;
            vec3 beamCol = (siteKind < 0.5) ? mix(vec3(1.05, 0.48, 0.34), acc2, 0.20) : vec3(1.02, 0.70, 0.44);
            col += beamCol * sunPhase * godRayAcc * smoothstep(2.0, 14.0, hitT) * hazeCtrl * 0.26;
        }
    }

    return col;
}

void main() {
    fragColor = vec4(max(renderWalkableHangout(v_uv), vec3(0.0)), 1.0);
}
"""

# 4-Level Dual-Kawase HDR Bloom Pass 0: Karis-Averaged Soft-Knee Firefly-Free Bright Prefilter
BLOOM_PREFILTER_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;
uniform vec2 u_uv_scale;
uniform vec2 u_uv_max;

vec3 softThreshold(vec3 c) {
    const float thresh = 1.02;
    const float knee = 0.48;
    float br = max(c.r, max(c.g, c.b));
    float soft = clamp(br - thresh + knee, 0.0, 2.0 * knee);
    soft = (soft * soft) / max(4.0 * knee, 1e-4);
    float contrib = max(soft, br - thresh) / max(br, 1e-4);
    return max(c * contrib, vec3(0.0));
}

float karisW(vec3 c) {
    return 1.0 / (1.0 + dot(c, vec3(0.2126, 0.7152, 0.0722)));
}

void main() {
    vec2 uv = min(v_uv * u_uv_scale, u_uv_max);
    vec2 d = u_texel * 1.0;
    vec3 c0 = softThreshold(texture(u_tex, uv).rgb);
    vec3 c1 = softThreshold(texture(u_tex, clamp(uv + vec2(-d.x, -d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c2 = softThreshold(texture(u_tex, clamp(uv + vec2( d.x, -d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c3 = softThreshold(texture(u_tex, clamp(uv + vec2(-d.x,  d.y), vec2(0.0), u_uv_max)).rgb);
    vec3 c4 = softThreshold(texture(u_tex, clamp(uv + vec2( d.x,  d.y), vec2(0.0), u_uv_max)).rgb);
    float w0 = karisW(c0), w1 = karisW(c1), w2 = karisW(c2), w3 = karisW(c3), w4 = karisW(c4);
    vec3 outC = (c0 * w0 * 2.0 + c1 * w1 + c2 * w2 + c3 * w3 + c4 * w4) / max(2.0 * w0 + w1 + w2 + w3 + w4, 1e-4);
    fragColor = vec4(min(outC, vec3(12.0)), 1.0);
}
"""

# 4-Level Dual-Kawase HDR Bloom Downsample (5 Hardware-Bilinear Taps, Zero Aliasing)
BLOOM_DOWN_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;

void main() {
    vec2 d = u_texel;
    vec3 sum = texture(u_tex, v_uv).rgb * 4.0;
    sum += texture(u_tex, v_uv + vec2(-d.x, -d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2( d.x, -d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2(-d.x,  d.y)).rgb;
    sum += texture(u_tex, v_uv + vec2( d.x,  d.y)).rgb;
    fragColor = vec4(sum * 0.125, 1.0);
}
"""

# 4-Level Dual-Kawase / 9-Tap 3x3 Tent Additive Upsample
BLOOM_UP_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform vec2 u_texel;

void main() {
    vec2 d = u_texel * 1.15;
    vec3 sum = texture(u_tex, v_uv).rgb * 4.0;
    sum += (texture(u_tex, v_uv + vec2(-d.x,  0.0)).rgb + texture(u_tex, v_uv + vec2( d.x,  0.0)).rgb
          + texture(u_tex, v_uv + vec2( 0.0, -d.y)).rgb + texture(u_tex, v_uv + vec2( 0.0,  d.y)).rgb) * 2.0;
    sum += texture(u_tex, v_uv + vec2(-d.x, -d.y)).rgb + texture(u_tex, v_uv + vec2( d.x, -d.y)).rgb
         + texture(u_tex, v_uv + vec2(-d.x,  d.y)).rgb + texture(u_tex, v_uv + vec2( d.x,  d.y)).rgb;
    fragColor = vec4(sum * (1.0 / 16.0), 1.0);
}
"""

# Final Composite Pass: HDR-Safe FXAA 3.11 Edge AA + Adaptive CAS-Lite + Dual-Kawase Bloom + Stephen Hill ACES + sRGB + IGN Dither
POST_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_tex;
uniform sampler2D u_bloom_tex;
uniform vec2 u_texel;
uniform vec2 u_uv_scale;
uniform vec2 u_uv_max;
uniform float u_bloom_str;
uniform float u_frame_seq;
uniform vec4  u_physio_fx;  // x=greyout(0..1), y=redout(0..1), z=turb_shake(0..1), w=time_warp(0..1)
uniform vec4  u_gfx_post;   // VTG v17.0: x=agx_blend, y=exposure_gain, z=micro_contrast, w=anamorphic_bloom

// Stephen Hill Fitted ACES RRT+ODT Tone Mapping (RTR4 Ch 8.2.2)
const mat3 ACES_IN = mat3(
    0.59719, 0.07600, 0.02840,
    0.35458, 0.90834, 0.13383,
    0.04823, 0.01566, 0.83777
);
const mat3 ACES_OUT = mat3(
     1.60475, -0.10208, -0.00327,
    -0.53108,  1.10813, -0.07276,
    -0.07367, -0.00605,  1.07602
);

vec3 acesHill(vec3 v) {
    v = ACES_IN * max(v, vec3(0.0));
    vec3 a = v * (v + 0.0245786) - 0.000090537;
    vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081;
    return clamp(ACES_OUT * (a / b), 0.0, 1.0);
}

// VTG v17.0: Troy Sobotka AgX Optical Inset/Outset Tone Mapper (Chromaticity-Preserving Highlight Roll-Off!)
vec3 agxContrastPoly(vec3 x) {
    vec3 x2 = x * x;
    vec3 x4 = x2 * x2;
    return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232;
}

vec3 tonemapAgX(vec3 linearRgb) {
    const mat3 AGX_IN = mat3(
        0.84247906, 0.04232824, 0.04237565,
        0.07843360, 0.87846864, 0.07843360,
        0.07922375, 0.07916613, 0.87914297
    );
    const mat3 AGX_OUT = mat3(
         1.19687900, -0.05289685, -0.05297164,
        -0.09802088,  1.15190313, -0.09804345,
        -0.09902974, -0.09896118,  1.15107367
    );
    vec3 v = AGX_IN * max(linearRgb, vec3(0.0));
    v = clamp(log2(max(v, vec3(1e-10))), -12.47393, 4.026069);
    v = (v + 12.47393) / (4.026069 + 12.47393);
    v = AGX_OUT * agxContrastPoly(v);
    return pow(clamp(v, 0.0, 1.0), vec3(2.2));
}

vec3 linearToSRGB(vec3 c) {
    vec3 lo = 12.92 * c;
    vec3 hi = 1.055 * pow(max(c, vec3(0.0)), vec3(1.0 / 2.4)) - 0.055;
    return mix(lo, hi, greaterThan(c, vec3(0.0031308)));
}

float ignPost(vec2 px) {
    return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

float uniformToTpdf(float u) {
    float o = u * 2.0 - 1.0;
    return sign(o) * (1.0 - sqrt(max(0.0, 1.0 - abs(o))));
}

// VTG v17.0: Golden-Ratio RGB-Decorrelated Triangular-PDF IGN 8-Bit Anti-Banding Dither (M79)!
vec3 ditherSrgb8Bit(vec3 srgbCol, vec2 fragXy, float frameSeq) {
    vec2 dp = fragXy + 5.588238 * mod(frameSeq, 64.0);
    float u = ignPost(dp);
    vec3 u3 = fract(vec3(u) + vec3(0.0, 0.61803398, 0.38196601));
    vec3 tpdf = vec3(uniformToTpdf(u3.r), uniformToTpdf(u3.g), uniformToTpdf(u3.b));
    return clamp(srgbCol + tpdf * (1.0 / 255.0), 0.0, 1.0);
}

// Reinhard-compressed perceptual luma so HDR specular spikes never skew FXAA 3.11 edge tangent vectors!
float fxaaLuma(vec3 c) {
    vec3 tm = max(c, vec3(0.0)) / (vec3(1.0) + max(c, vec3(0.0)));
    return dot(tm, vec3(0.299, 0.587, 0.114));
}

void main() {
    vec2 uv = min(v_uv * u_uv_scale, u_uv_max);
    vec2 step1 = u_texel;

    // Subtle edge-only (< 0.55 px) radial optical lens dispersion + turbulence / 4D time-warp chromatic shear
    vec2 q = v_uv - 0.5;
    float r2 = dot(q, q);
    float dispScale = 0.55 + u_physio_fx.z * 0.95 + u_physio_fx.w * 2.40;
    vec2 disp = q * (r2 * dispScale) * u_texel * 3.0;
    vec3 c0 = vec3(
        texture(u_tex, clamp(uv + disp, vec2(0.0), u_uv_max)).r,
        texture(u_tex, uv).g,
        texture(u_tex, clamp(uv - disp, vec2(0.0), u_uv_max)).b
    );

    // NVIDIA FXAA 3.11 Console HDR-Safe Edge-Directed Anti-Aliasing (silky wings, rings, domes & EVA edges across ALL 14 modes!)
    vec3 cNW = texture(u_tex, clamp(uv + vec2(-step1.x, -step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cNE = texture(u_tex, clamp(uv + vec2( step1.x, -step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cSW = texture(u_tex, clamp(uv + vec2(-step1.x,  step1.y), vec2(0.0), u_uv_max)).rgb;
    vec3 cSE = texture(u_tex, clamp(uv + vec2( step1.x,  step1.y), vec2(0.0), u_uv_max)).rgb;
    float lM  = fxaaLuma(c0);
    float lNW = fxaaLuma(cNW);
    float lNE = fxaaLuma(cNE);
    float lSW = fxaaLuma(cSW);
    float lSE = fxaaLuma(cSE);
    float lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
    float lRange = lMax - lMin;

    vec3 aaCol = c0;
    float edgeMask = 0.0;
    if (lRange > max(0.0312, lMax * 0.125)) {
        vec2 dir;
        dir.x = -((lNW + lNE) - (lSW + lSE));
        dir.y =  ((lNW + lSW) - (lNE + lSE));
        float dirReduce = max((lNW + lNE + lSW + lSE) * 0.03125, 0.0078125);
        float rcpDirMin = 1.0 / (min(abs(dir.x), abs(dir.y)) + dirReduce);
        dir = clamp(dir * rcpDirMin, vec2(-6.0), vec2(6.0)) * step1;

        vec3 rgbA = 0.5 * (
            texture(u_tex, clamp(uv + dir * (1.0 / 3.0 - 0.5), vec2(0.0), u_uv_max)).rgb +
            texture(u_tex, clamp(uv + dir * (2.0 / 3.0 - 0.5), vec2(0.0), u_uv_max)).rgb
        );
        vec3 rgbB = rgbA * 0.5 + 0.25 * (
            texture(u_tex, clamp(uv + dir * -0.5, vec2(0.0), u_uv_max)).rgb +
            texture(u_tex, clamp(uv + dir *  0.5, vec2(0.0), u_uv_max)).rgb
        );
        float lB = fxaaLuma(rgbB);
        aaCol = (lB < lMin || lB > lMax) ? rgbA : rgbB;
        edgeMask = smoothstep(0.0312, 0.18, lRange);
    }

    // Live Layered-Graphics Genome parameters with zero-uniform fallback calibration!
    float agxBlend = (u_gfx_post.y > 0.01) ? clamp(u_gfx_post.x, 0.0, 1.0) : 0.78;
    float expGain  = (u_gfx_post.y > 0.01) ? clamp(u_gfx_post.y, 0.85, 1.45) : 1.15;
    float microC   = (u_gfx_post.y > 0.01) ? clamp(u_gfx_post.z, 0.08, 0.32) : 0.21;
    float anamGain = (u_gfx_post.y > 0.01) ? clamp(u_gfx_post.w, 0.12, 0.48) : 0.28;

    // Edge-Aware CAS-Lite micro-contrast sharpening (crisp interior textures, ZERO jagged staircase accentuation!)
    vec3 avgDiag = (cNW + cNE + cSW + cSE) * 0.25;
    vec3 detail = clamp(aaCol - avgDiag, vec3(-0.18), vec3(0.18));
    vec3 sharp = max(aaCol + detail * (microC * 0.82 * (1.0 - 0.85 * edgeMask)), vec3(0.0));

    // Wide-radius 4-level Dual-Kawase optical lens bloom + continuous 8-tap zero-ghost anamorphic streak!
    vec3 bloom = texture(u_bloom_tex, v_uv).rgb;
    vec3 anam = (
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.007, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.007, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.30 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.015, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.015, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.22 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.025, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.025, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.14 +
        (texture(u_bloom_tex, clamp(v_uv + vec2(0.037, 0.0), vec2(0.0), vec2(1.0))).rgb +
         texture(u_bloom_tex, clamp(v_uv - vec2(0.037, 0.0), vec2(0.0), vec2(1.0))).rgb) * 0.08
    ) * vec3(0.68, 0.86, 1.18);
    vec3 hdr = sharp + bloom * u_bloom_str + max(anam - vec3(0.42), vec3(0.0)) * (u_bloom_str * anamGain);

    // Dual AgX Inset/Outset + Stephen Hill ACES Filmic Tone Mapping + Deep Cinematic OLED Contrast!
    vec3 hdrExp = max(hdr * expGain, vec3(0.0));
    vec3 mapped = mix(acesHill(hdrExp), tonemapAgX(hdrExp), agxBlend);
    float toeLum = dot(mapped, vec3(0.2126, 0.7152, 0.0722));
    float toeAnchor = 0.84 + 0.16 * smoothstep(0.0, 0.26, toeLum);
    // Subtle photographic S-curve midtone punch & color purity (never washed-out grey haze!)
    vec3 sCurve = mapped * mapped * (3.0 - 2.0 * mapped);
    mapped = mix(mapped, sCurve, microC * 0.88);
    float satLuma = dot(mapped, vec3(0.2126, 0.7152, 0.0722));
    mapped = mix(vec3(satLuma), mapped, 1.10);
    mapped = clamp(mapped * toeAnchor * clamp(1.0 - r2 * 0.19, 0.78, 1.0), 0.0, 1.0);
    float greyout = clamp(u_physio_fx.x, 0.0, 0.95);
    float redout  = clamp(u_physio_fx.y, 0.0, 0.90);
    if (greyout > 0.01) {
        float lumaG = dot(mapped, vec3(0.2126, 0.7152, 0.0722));
        mapped = mix(mapped, vec3(lumaG), greyout * 0.85);
        float tunnel = smoothstep(max(0.05, 0.52 - greyout * 0.44), max(0.18, 0.82 - greyout * 0.46), sqrt(r2));
        mapped *= (1.0 - tunnel * greyout * 0.94);
    }
    if (redout > 0.01) {
        float rEdge = smoothstep(0.12, 0.72, sqrt(r2));
        mapped = mix(mapped, vec3(0.68, 0.04, 0.06), redout * (0.28 + 0.62 * rEdge));
    }

    // Exact sRGB OETF + Post-OETF Golden-Ratio RGB Triangular-PDF IGN Dithering (ZERO 8-bit banding, M79!)
    vec3 srgb = linearToSRGB(mapped);
    fragColor = vec4(ditherSrgb8Bit(srgb, gl_FragCoord.xy, u_frame_seq), 1.0);
}
"""

# ---------------------------------------------------------------------------
# VTG v8.1: Hardware-Rasterized Exact-Copy 9-Fighter-Jet 3D CAD PBR Shaders
# Compiles in < 0.03s, renders 2,300-3,400 tris/jet directly into R11F_G11F_B10F
# HDR FBO with real GL_DEPTH_COMPONENT24 depth testing before Kawase Bloom + ACES!
# ---------------------------------------------------------------------------
AIRCRAFT_MESH_VERT_GLSL: str = """#version 330 core
layout(location = 0) in vec3 a_pos;
layout(location = 1) in vec3 a_norm;
layout(location = 2) in vec2 a_uv;
layout(location = 3) in vec2 a_mat;

uniform mat4  u_mvp;
uniform mat4  u_model;
uniform int   u_aircraft_idx;
uniform vec4  u_mesh_fx; // x=throttle(0..1), y=nozzle_rad(0..1.57), z=spike_retract_m, w=time
uniform vec4  u_sr71_fx;       // x=L_spike_world, y=R_spike_world, z=gear_deploy(0..1), w=chute_deploy(0..1)
uniform vec4  u_sr71_thermal;  // x=skin_temp_norm(0..1), y=teb_flash(0..1), z=thermal_elong_world, w=unstart_side

out vec3 v_world;
out vec3 v_local;
out vec3 v_norm;
out vec2 v_uv;
out vec2 v_mat;
flat out float v_sr71_part;

void main() {
    vec3 pos = a_pos;
    vec3 nrm = a_norm;
    float mid = a_mat.x;
    v_sr71_part = 0.0;

    // Live F-35X STOVL 90-deg vectoring nozzle + plume articulation
    if (u_aircraft_idx == 4 && u_mesh_fx.y > 0.01 && (mid == 2.0 || mid == 4.0 || mid > 7.5)) {
        if (a_mat.y < 1.5) {
            float ang = u_mesh_fx.y;
            float ca = cos(ang), sa = sin(ang);
            vec3 piv = vec3(0.0, 0.0, 1.10);
            vec3 rel = pos - piv;
            pos = piv + vec3(rel.x, rel.y * ca - rel.z * sa, rel.y * sa + rel.z * ca);
            nrm = vec3(nrm.x, nrm.y * ca - nrm.z * sa, nrm.y * sa + nrm.z * ca);
        }
    }

    // Live Lockheed SR-71A: translating J58 shock spikes (aux=0.35), deployable tricycle gear (aux=0.44),
    // unfolded tail drag-chute (aux=0.64), bypass/ejector collar (aux=0.55) & thermal elongation!
    if (u_aircraft_idx == 8) {
        if (mid < 0.5) {
            if (a_mat.y > 0.31 && a_mat.y < 0.39) {
                v_sr71_part = 1.0;
                float spikeDz = (abs(u_sr71_fx.x) + abs(u_sr71_fx.y) > 1e-5)
                    ? ((pos.x < 0.0) ? u_sr71_fx.x : u_sr71_fx.y)
                    : clamp(u_mesh_fx.z, -0.11, 0.11);
                pos.z += spikeDz;
            } else if (a_mat.y > 0.39 && a_mat.y < 0.49) {
                v_sr71_part = 2.0;
                float gearD = clamp(u_sr71_fx.z, 0.0, 1.0);
                if (gearD < 0.02) {
                    pos = vec3(pos.x * 0.01, 0.02, pos.z);
                } else {
                    pos.y = mix(-0.025, pos.y, gearD);
                }
            } else if (a_mat.y > 0.59 && a_mat.y < 0.69) {
                v_sr71_part = 3.0;
                float chuteD = clamp(u_sr71_fx.w, 0.0, 1.0);
                if (chuteD < 0.02) {
                    pos = vec3(pos.x * 0.001, pos.y * 0.001, 1.78);
                } else {
                    float ct = clamp(a_uv.y, 0.0, 1.0);
                    float zAnchor = 1.7422;
                    pos.z = zAnchor + ct * chuteD * 1.4612;
                    float flare = mix(1.0, 16.0 * chuteD, smoothstep(0.20, 0.65, ct));
                    pos.x *= flare;
                    pos.y = 0.0045 + (pos.y - 0.0045) * flare;
                    pos.x += sin(u_mesh_fx.w * 14.0 - ct * 6.0) * 0.018 * ct * chuteD;
                    pos.y += cos(u_mesh_fx.w * 11.0 - ct * 5.0) * 0.014 * ct * chuteD;
                }
            } else if (a_mat.y > 0.52 && a_mat.y < 0.58) {
                v_sr71_part = 4.0;
            }
        }
        pos.z *= (1.0 + clamp(u_sr71_thermal.z, 0.0, 0.01));
    }

    // Live Boeing 787-9 Dreamliner composite aeroelastic wing-flex (u_mesh_fx.z = wing_flex_norm)!
    if (u_aircraft_idx == 10 && abs(pos.x) > 0.22 && pos.z < 0.85) {
        float wfSpan = clamp((abs(pos.x) - 0.22) / 1.52, 0.0, 1.0);
        float gustOsc = 0.015 * sin(u_mesh_fx.w * 4.2) * wfSpan * wfSpan;
        pos.y += (clamp(u_mesh_fx.z, -0.25, 1.0) * 0.22 + gustOsc) * wfSpan * wfSpan;
    }

    // Live Boeing 777-9 (777X) folding carbon-composite raked wingtips (u_mesh_fx.z = wingtip_fold_frac)!
    if (u_aircraft_idx == 11 && abs(pos.x) > 1.65 && pos.z < 0.90 && u_mesh_fx.z > 0.005) {
        float sgnX = (pos.x >= 0.0) ? 1.0 : -1.0;
        float hingeX = 1.65 * sgnX;
        float hingeY = 0.11;
        float angF = clamp(u_mesh_fx.z, 0.0, 1.0) * 1.48 * sgnX;
        float cf = cos(angF), sf = sin(angF);
        float rx = pos.x - hingeX;
        float ry = pos.y - hingeY;
        pos.x = hingeX + rx * cf - ry * sf;
        pos.y = hingeY + rx * sf + ry * cf;
        nrm = vec3(nrm.x * cf - nrm.y * sf, nrm.x * sf + nrm.y * cf, nrm.z);
    }

    // Live US Navy F-14D Super Tomcat CADC variable-sweep wings (20 -> 68 deg, u_mesh_fx.z = f14_sweep_norm)!
    if (u_aircraft_idx == 23 && abs(pos.x) > 0.42 && pos.z < 0.62 && u_mesh_fx.z > 0.005) {
        float sgnX = (pos.x >= 0.0) ? 1.0 : -1.0;
        float pivX = 0.42 * sgnX;
        float pivZ = 0.06;
        float blendW = smoothstep(0.42, 0.50, abs(pos.x));
        float angS = clamp(u_mesh_fx.z, 0.0, 1.0) * 0.83776 * blendW * sgnX;
        float cs = cos(angS), ss = sin(angS);
        float rx = pos.x - pivX;
        float rz = pos.z - pivZ;
        pos.x = pivX + rx * cs - rz * ss;
        pos.z = pivZ + rx * ss + rz * cs;
        nrm = vec3(nrm.x * cs - nrm.z * ss, nrm.y, nrm.x * ss + nrm.z * cs);
    }

    // Live US Navy E-2D Advanced Hawkeye 7.32m AN/APY-9 spinning radar rotodome (6 RPM, u_mesh_fx.z = e2d_dome_rad)!
    if (u_aircraft_idx == 24 && mid < 0.5 && a_mat.y > 0.20 && a_mat.y < 0.30 && pos.y > 0.52) {
        float angD = u_mesh_fx.z;
        float cd = cos(angD), sd = sin(angD);
        float dz = pos.z - 0.1826;
        pos.x = pos.x * cd - dz * sd;
        pos.z = 0.1826 + pos.x * sd + dz * cd;
        nrm = vec3(nrm.x * cd - nrm.z * sd, nrm.y, nrm.x * sd + nrm.z * cd);
    }

    // Live Bell Boeing CMV-22B Osprey tilting nacelles (0..90 deg, u_mesh_fx.z = v22_nacelle_norm) & spinning 11.6m proprotors!
    if (u_aircraft_idx == 31 && a_mat.y > 0.85 && a_mat.y < 0.91) {
        float sgnX = (pos.x >= 0.0) ? 1.0 : -1.0;
        float hubX = 1.2852 * sgnX;
        float pivY = 0.2763;
        float pivZ = -0.2361;
        // Spin 3-blade proprotor assembly around local nacelle hub before tilting!
        if (mid > 1.5 && mid < 2.5) {
            float spinA = u_mesh_fx.w * 14.0 * sgnX;
            float cs = cos(spinA), ss = sin(spinA);
            float bx = pos.x - hubX;
            float by = pos.y - pivY;
            pos.x = hubX + bx * cs - by * ss;
            pos.y = pivY + bx * ss + by * cs;
            nrm = vec3(nrm.x * cs - nrm.y * ss, nrm.x * ss + nrm.y * cs, nrm.z);
        }
        // Tilt entire nacelle + spinning proprotor smoothly from 0 deg (airplane) -> 90 deg (VTOL hover)!
        float angT = clamp(u_mesh_fx.z, 0.0, 1.0) * 1.570796;
        float ct = cos(angT), st = sin(angT);
        float ry = pos.y - pivY;
        float rz = pos.z - pivZ;
        pos.y = pivY + ry * ct - rz * st;
        pos.z = pivZ + ry * st + rz * ct;
        nrm = vec3(nrm.x, nrm.y * ct - nrm.z * st, nrm.y * st + nrm.z * ct);
    }

    // Live Lockheed A-12 Oxcart Mach 3.35 translating conical J58 inlet shock-spikes!
    if (u_aircraft_idx == 36 && mid < 0.5 && abs(pos.x) > 0.36 && pos.z < 0.10 && pos.z > -0.24) {
        pos.z += clamp(u_mesh_fx.z, 0.0, 0.10);
    }

    // Live Boeing AH-64E Apache Guardian spinning 14.63m 4-blade main rotor (u_mesh_fx.z = rotor_rad)!
    if (u_aircraft_idx == 40 && a_mat.y > 0.85 && a_mat.y < 0.91) {
        float angR = u_mesh_fx.z;
        float cr = cos(angR), sr = sin(angR);
        float dz = pos.z + 0.1429;
        float ox = pos.x;
        pos.x = ox * cr - dz * sr;
        pos.z = -0.1429 + ox * sr + dz * cr;
        nrm = vec3(nrm.x * cr - nrm.z * sr, nrm.y, nrm.x * sr + nrm.z * cr);
    }

    // Live Nuclide Obsidian Gateway counter-rotating 1.0g habitation centrifuge rings (u_mesh_fx.z = ring_spin_rad)!
    if (u_aircraft_idx == 90 && ((mid < 0.5 && a_mat.y > 0.68 && a_mat.y < 0.76) || (mid > 5.5 && mid < 6.5 && length(pos.xy) > 1.15))) {
        float dirSign = (pos.z < 0.0) ? 1.0 : -1.18;
        float angC = u_mesh_fx.z * dirSign;
        float cc = cos(angC), sc = sin(angC);
        float ox = pos.x;
        float oy = pos.y;
        pos.x = ox * cc - oy * sc;
        pos.y = ox * sc + oy * cc;
        nrm = vec3(nrm.x * cc - nrm.y * sc, nrm.x * sc + nrm.y * cc, nrm.z);
    }

    // Dynamic afterburner plume length + supersonic Mach-diamond flicker (skip orbital station ion rings 90..94)
    if (mid > 7.5 && a_mat.y < 1.5 && (u_aircraft_idx < 90 || u_aircraft_idx >= 95)) {
        float thr = clamp(u_mesh_fx.x, 0.12, 1.0);
        float zTail = max(0.75, pos.z - a_uv.y * 0.85);
        float pulse = 1.0 + 0.055 * sin(u_mesh_fx.w * 38.0 + a_uv.y * 12.0);
        float scaleL = (0.36 + 0.88 * thr) * pulse;
        pos.z = mix(pos.z, zTail + (pos.z - zTail) * scaleL, smoothstep(0.02, 0.18, a_uv.y));
    }

    vec4 wp = u_model * vec4(pos, 1.0);
    v_world = wp.xyz;
    v_local = pos;
    v_norm = normalize(mat3(u_model) * nrm);
    v_uv = a_uv;
    v_mat = a_mat;
    gl_Position = u_mvp * vec4(pos, 1.0);
}
"""

AIRCRAFT_MESH_FRAG_GLSL: str = """#version 330 core
in vec3 v_world;
in vec3 v_local;
in vec3 v_norm;
in vec2 v_uv;
in vec2 v_mat;
flat in float v_sr71_part;

out vec4 fragColor;

uniform int   u_aircraft_idx;  // 0..8 Fighters, 9..14 Boeing, 15..19 AG+X15, 20..40 Skunk Works / US Navy / Boeing Compendium
uniform vec3  u_cam_world;
uniform vec3  u_sun_dir;
uniform vec3  u_env_tint;
uniform vec4  u_hull_rgb;      // xyz=base hull RGB, w=canopy_tint_code
uniform vec4  u_exhaust_rgb;   // xyz=exhaust RGB, w=plasma_level(0..1)
uniform vec4  u_mesh_fx;       // x=throttle, y=nozzle_rad, z=spike_retract, w=time
uniform float u_is_wingman;
uniform vec4  u_sr71_fx;       // x=L_spike_world, y=R_spike_world, z=gear_deploy(0..1), w=chute_deploy(0..1)
uniform vec4  u_sr71_thermal;  // x=skin_temp_norm(0..1), y=teb_flash(0..1), z=thermal_elong_world, w=unstart_side
uniform vec4  u_gfx_pbr;       // VTG v17.0: x=kulla_conty_ms, y=toksvig_spec_aa, z=aniso_ti_sheen, w=plume_diamond

const float PI_M = 3.14159265359;

// VTG v17.0: Kaplanyan-Hill Screen-Space Geometric Curvature Specular Antialiasing (M77)
float kaplanyanSpecularAA(vec3 worldN, float rough, float aaStrength) {
    vec3 dndu = dFdx(worldN);
    vec3 dndv = dFdy(worldN);
    float variance = 0.5 * (dot(dndu, dndu) + dot(dndv, dndv)) * clamp(aaStrength, 0.0, 1.0);
    float kernelR2 = min(2.0 * variance, 0.18);
    float a = rough * rough;
    return sqrt(sqrt(clamp(a * a + kernelR2, 0.0012, 1.0)));
}

// VTG v17.0: Kulla-Conty / Fdez-Aguera Multi-Scattering GGX Energy Compensation (M76)
vec3 kullaContyEnergyComp(vec3 f0Mat, float ndv, float rough, float msGain) {
    // Analytical directional single-scattering albedo E(mu, rough) approximation
    float eMu = clamp(1.0 - rough * (0.28 + 0.52 * (1.0 - ndv)), 0.32, 1.0);
    vec3 comp = vec3(1.0) + f0Mat * (1.0 / max(0.32, eMu) - 1.0);
    return mix(vec3(1.0), comp, clamp(msGain, 0.0, 1.0));
}

// VTG v17.0: Stewart-Langer Multi-Bounce Crevice AO Interreflection (RTR4 Eq 11.13)
vec3 multiBounceAO(float kA, vec3 albedo) {
    return clamp(vec3(kA) / max(vec3(0.08), vec3(1.0) - albedo * (1.0 - kA)), 0.0, 1.0);
}

// VTG v17.0: Anisotropic Brushed Beta-Titanium Micro-Groove Specular Catchlight
float anisoBetaTiSheen(vec3 localP, vec3 N, vec3 H, float sheenStr) {
    vec3 T = normalize(cross(N, vec3(0.0, 0.0, 1.0)) + vec3(1e-4, 0.0, 0.0));
    float tdh = dot(T, H);
    float grain = 0.88 + 0.12 * sin(localP.x * 160.0 + localP.z * 28.0);
    return exp(-tdh * tdh * 14.0) * grain * clamp(sheenStr, 0.0, 1.4);
}

float ggxDist(float ndh, float rough) {
    float a = max(0.035, rough * rough);
    float a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / max(1e-4, PI_M * d * d);
}

float geomSmith(float ndv, float ndl, float rough) {
    float k = (rough + 1.0);
    k = (k * k) * 0.125;
    float gv = ndv / max(1e-4, ndv * (1.0 - k) + k);
    float gl = ndl / max(1e-4, ndl * (1.0 - k) + k);
    return gv * gl;
}

vec3 fresSchlick(float cosT, vec3 F0) {
    return F0 + (1.0 - F0) * pow(clamp(1.0 - cosT, 0.0, 1.0), 5.0);
}

// 5-Band Physical Procedural Sky-Dome IBL for Photorealistic Metallic & Glass Reflections!
vec3 sampleAircraftIBL(vec3 R, vec3 L, vec3 envTint, float rough) {
    float ry = clamp(R.y, -1.0, 1.0);
    vec3 zenithCol = mix(vec3(0.015, 0.042, 0.125), envTint * 0.42, 0.35);
    vec3 horizBand = mix(vec3(0.88, 0.64, 0.46), envTint * 1.15 + vec3(0.32, 0.30, 0.26), 0.52);
    vec3 gndBounce = mix(vec3(0.14, 0.11, 0.09), envTint * 0.24 + vec3(0.10, 0.08, 0.07), 0.42);
    // Upper sky gradient with crisp photographic horizon reflection stripe!
    vec3 upperSky = mix(horizBand, zenithCol, pow(max(ry, 0.0), 0.46));
    float hLine = exp(-abs(ry) * mix(16.0, 4.5, rough));
    vec3 skyHalf = upperSky + horizBand * hLine * (0.58 - 0.32 * rough);
    // Subtle sunlit cloud-deck specular breakup in reflected upper hemisphere
    float clWave = 0.5 + 0.5 * sin(R.x * 7.5 + R.z * 5.2) * cos(R.z * 6.4 - R.x * 3.8);
    skyHalf += vec3(0.22, 0.24, 0.28) * smoothstep(0.52, 0.90, clWave) * smoothstep(0.02, 0.38, ry) * (1.0 - rough * 0.7);
    vec3 dome = mix(gndBounce * (0.65 + 0.35 * smoothstep(-0.85, 0.0, ry)), skyHalf, smoothstep(-0.06, 0.08, ry));
    // Crisp solar disk & circumsolar IBL glint
    float rl = max(dot(R, L), 0.0);
    float specExp = mix(220.0, 18.0, rough * rough);
    dome += vec3(2.4, 2.0, 1.55) * pow(rl, specExp) * mix(1.45, 0.25, rough);
    return dome;
}

float hash21m(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    vec3 N = normalize(v_norm);
    if (!gl_FrontFacing) N = -N;
    vec3 V = normalize(u_cam_world - v_world);
    vec3 L = normalize(u_sun_dir);
    vec3 H = normalize(L + V);

    float ndl = max(dot(N, L), 0.0);
    float ndv = max(dot(N, V), 0.02);
    float ndh = max(dot(N, H), 0.0);
    float hdv = max(dot(H, V), 0.0);
    float fres = pow(1.0 - ndv, 4.0);

    // Secondary cool fill light & warm under-bounce so shadow silhouettes stay crystal-clear
    vec3 Lfill = normalize(vec3(-L.x * 0.8, 0.45, -0.55));
    float ndlFill = max(dot(N, Lfill), 0.0);
    float hemi = 0.5 + 0.5 * N.y;

    float mid = v_mat.x;
    float aux = v_mat.y;
    float thr = clamp(u_mesh_fx.x, 0.0, 1.0);
    float tNow = u_mesh_fx.w;
    vec3 exh = max(u_exhaust_rgb.xyz, vec3(0.2, 0.5, 1.6));
    float plasmaLv = clamp(u_exhaust_rgb.w, 0.0, 1.0);

    // Ultra-subtle Nyquist-safe aerospace panel seams (never thick graph-paper tiles!)
    float fwX = fwidth(v_local.x * 18.0);
    float fwZ = fwidth(v_local.z * 16.0);
    float seamFade = (1.0 - smoothstep(0.18, 0.65, max(fwX, fwZ)));
    float px = abs(sin(v_local.x * 18.0));
    float pz = abs(sin(v_local.z * 16.0));
    float panelGroove = smoothstep(0.986, 0.998, max(px, pz)) * seamFade;

    if (mid < 0.5) {
        // ===================================================================
        // MAT_AIRFRAME: Authentic Per-Aircraft Aviation & Stealth Livery PBR
        // ===================================================================
        vec3 baseCol = u_hull_rgb.xyz;
        float metallic = 0.28;
        float rough = 0.34;
        vec3 F0 = vec3(0.055);
        vec3 emit = vec3(0.0);

        if (u_aircraft_idx == 0) {
            // F-15EX Eagle II: USAF 2-Tone Compass Ghost Grey + Bare Titanium Aft Engine Deck!
            float mottle = smoothstep(0.32, 0.66, sin(v_local.x * 4.5 + 0.8) * cos(v_local.z * 3.8) * 0.5 + 0.5);
            vec3 lightGrey = vec3(0.22, 0.25, 0.29);
            vec3 darkGrey  = vec3(0.11, 0.135, 0.165);
            baseCol = mix(lightGrey, darkGrey, mottle * smoothstep(-0.1, 0.4, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.085, 0.098, 0.125); // Darker radome
            if (v_local.z > 0.88 && abs(v_local.x) < 0.34) {
                baseCol = vec3(0.20, 0.19, 0.21);
                metallic = 0.82;
                rough = 0.24;
            }
        } else if (u_aircraft_idx == 1) {
            // F-16V Viper: USAF 3-Tone Ghost / Have-Glass V Stealth-Tinted Grey + Dark Radome
            vec3 topGrey = vec3(0.145, 0.168, 0.198);
            vec3 botGrey = vec3(0.26, 0.285, 0.325);
            baseCol = mix(botGrey, topGrey, smoothstep(-0.15, 0.35, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.075, 0.088, 0.110);
            metallic = 0.38;
            rough = 0.30;
        } else if (u_aircraft_idx == 2) {
            // F/A-18E Super Hornet: US Navy Tactical Paint Scheme (TPS Grey + Dark Spine & Radome)
            vec3 navTop = vec3(0.155, 0.175, 0.205);
            vec3 navBot = vec3(0.275, 0.300, 0.335);
            baseCol = mix(navBot, navTop, smoothstep(-0.10, 0.30, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.095, 0.105, 0.125);
            float foldLine = smoothstep(0.014, 0.002, abs(abs(v_local.x) - 0.68));
            baseCol *= (1.0 - 0.38 * foldLine);
            metallic = 0.28;
            rough = 0.34;
        } else if (u_aircraft_idx == 3) {
            // F-22A Raptor: Shimmering Iridescent Metallic Raptor Mod-Gray + Sawtooth RAM Tapes!
            float camoPatch = step(0.46, sin(v_local.x * 5.2 + v_local.z * 2.4) * cos(v_local.z * 3.6 - v_local.x * 2.2) * 0.5 + 0.5);
            vec3 rapLight = vec3(0.175, 0.198, 0.232);
            vec3 rapDark  = vec3(0.082, 0.096, 0.124);
            baseCol = mix(rapLight, rapDark, camoPatch * smoothstep(-0.1, 0.3, N.y));
            if (aux > 0.70) baseCol = mix(baseCol, vec3(0.26, 0.29, 0.34), 0.58);
            metallic = 0.72;
            rough = 0.22;
            F0 = mix(vec3(0.14, 0.17, 0.22), vec3(0.32, 0.36, 0.42), fres);
        } else if (u_aircraft_idx == 4) {
            // F-35X Void Lightning: Obsidian Have-Glass V + Lighter Sawtooth RAM Edge Tapes!
            baseCol = mix(u_hull_rgb.xyz * 1.15, vec3(0.068, 0.080, 0.102), 0.50);
            if (aux > 0.70) baseCol = mix(baseCol, vec3(0.18, 0.21, 0.26), 0.52);
            metallic = 0.56;
            rough = 0.26;
        } else if (u_aircraft_idx == 5) {
            // Su-57 Felon: Iconic Russian Digital Pixel-Splinter Arctic Blue / White / Slate Camo!
            vec2 pixCell = floor(vec2(abs(v_local.x) * 8.5, v_local.z * 7.2));
            float r1 = hash21m(pixCell);
            float r2 = hash21m(floor(pixCell * 0.5) + 7.3);
            vec3 arcticWhite = vec3(0.56, 0.62, 0.69);
            vec3 felonBlue   = vec3(0.10, 0.22, 0.36);
            vec3 felonSlate  = vec3(0.055, 0.078, 0.115);
            vec3 topCamo = (r2 > 0.54) ? felonSlate : ((r1 > 0.44) ? felonBlue : arcticWhite);
            vec3 botBlue = vec3(0.20, 0.34, 0.48);
            baseCol = mix(botBlue, topCamo, smoothstep(-0.15, 0.22, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.46, 0.50, 0.56);
            metallic = 0.28;
            rough = 0.34;
        } else if (u_aircraft_idx == 6) {
            // F-47 NGAD (Gen 6): Ultra-Sleek Obsidian Ceramic Tailless Stealth Composite
            baseCol = vec3(0.052, 0.062, 0.082);
            if (aux > 0.70) baseCol = vec3(0.125, 0.145, 0.185);
            metallic = 0.64;
            rough = 0.21;
        } else if (u_aircraft_idx == 7) {
            // MiG-41 PAK DP: Hypersonic Dark Slate-Titanium Armor + Active Plasma-Stealth Bow-Shock!
            baseCol = vec3(0.068, 0.082, 0.112);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.165, 0.185, 0.225);
            if (aux > 0.90) baseCol = vec3(0.14, 0.16, 0.20);
            metallic = 0.60;
            rough = 0.24;
            if (plasmaLv > 0.04) {
                float bow = smoothstep(0.45, -1.65, v_local.z) * (0.28 + 0.72 * fres) + step(0.90, aux) * 0.42;
                float ionP = 0.80 + 0.20 * sin(v_local.z * 11.0 - tNow * 15.0);
                vec3 pCol = mix(vec3(0.22, 0.62, 2.35), vec3(1.85, 0.48, 1.38), clamp(bow * 1.15, 0.0, 1.0));
                emit += pCol * bow * plasmaLv * ionP * 0.86;
            }
        } else if (u_aircraft_idx == 8) {
            // Lockheed SR-71A Blackbird: Museum-Grade Corrugated Beta-Titanium + Iron Ball Obsidian + Heat-Blued Metallurgy!
            bool isSrGear = (v_sr71_part > 1.5 && v_sr71_part < 2.5)
                         && (u_sr71_fx.z >= 0.02) && (v_local.y < -0.02) && (aux > 0.39 && aux < 0.49);
            bool isSrChute = (v_sr71_part > 2.5 && v_sr71_part < 3.5)
                          && (u_sr71_fx.w >= 0.02) && (v_local.z > 1.70) && (aux > 0.59 && aux < 0.69);
            if (isSrGear) {
                bool isTire = (v_local.y < -0.095);
                // Authentic metallic silver aluminum-impregnated SR-71 BFGoodrich heat-resistant tires + chrome oleo struts!
                baseCol = isTire ? vec3(0.42, 0.45, 0.50) : vec3(0.76, 0.80, 0.86);
                metallic = isTire ? 0.52 : 0.92;
                rough = isTire ? 0.42 : 0.14;
            } else if (isSrChute) {
                float isCanopy = step(0.25, v_uv.y);
                float band = step(0.50, fract(v_uv.y * 8.0));
                vec3 chuteCol = mix(vec3(0.92, 0.28, 0.06), vec3(0.94, 0.93, 0.91), band);
                baseCol = mix(vec3(0.14, 0.15, 0.17), chuteCol, isCanopy);
                metallic = 0.04;
                rough = 0.74;
            } else {
                // Fine physical beta-titanium chordwise expansion corrugations with Nyquist-filtered analytical normal tilt!
                float wingBand = smoothstep(0.22, 0.38, abs(v_local.x)) * step(-0.48, v_local.z) * step(v_local.z, 1.38) * smoothstep(0.35, 0.75, abs(N.y));
                float corrPhase = v_local.x * 96.0;
                float corrAA = 1.0 - smoothstep(0.28, 1.15, fwidth(corrPhase));
                float corrWave = sin(corrPhase) * wingBand * corrAA;
                float corrSlope = cos(corrPhase) * wingBand * corrAA;
                float corrug = 0.92 + 0.08 * corrWave;
                // Smooth analytical tangent-space corrugation tilt along wing span (ZERO pixel sparkle!)
                vec3 wingTan = normalize(cross(N, vec3(0.0, 0.0, 1.0)) + vec3(1e-5, 0.0, 0.0));
                N = normalize(N + wingTan * (corrSlope * 0.14));
                ndl = max(dot(N, L), 0.0);
                ndv = max(dot(N, V), 0.02);
                ndh = max(dot(N, H), 0.0);
                fres = pow(1.0 - ndv, 4.0);

                // Authentic Skunk Works Iron Ball matte-satin obsidian-graphite ferrite (sculptural, never flat black void!)
                float patchWear = 0.92 + 0.08 * sin(v_local.z * 7.5 + v_local.x * 6.2);
                baseCol = vec3(0.032, 0.036, 0.048) * corrug * patchWear;
                if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.056, 0.062, 0.078); // Dielectric sawtooth chine RAM wedges
                if (v_sr71_part > 0.5 && v_sr71_part < 1.5) {
                    // Bare machined Ti-6Al-4V translating conical shock spikes with heat-blued temper!
                    baseCol = vec3(0.125, 0.132, 0.158);
                    metallic = 0.86;
                    rough = 0.19;
                } else if (v_sr71_part > 3.5 && v_sr71_part < 4.5) {
                    // Forward shock-trap bypass louvres & tertiary nacelle collars
                    baseCol = vec3(0.098, 0.104, 0.124);
                    metallic = 0.78;
                    rough = 0.23;
                } else {
                    metallic = 0.62;
                    rough = clamp(0.22 + 0.05 * corrWave + panelGroove * 0.08, 0.14, 0.42);
                    F0 = vec3(0.082, 0.090, 0.108);
                }
                // Crisp USAF Skunk Works red NO-STEP fuselage walkway pinstripes + subtle panel-seam shading
                float redLine = smoothstep(0.007, 0.001, abs(abs(v_local.x) - 0.28))
                              * step(-0.55, v_local.z) * step(v_local.z, 1.30) * smoothstep(0.35, 0.75, N.y);
                baseCol = mix(baseCol, vec3(0.62, 0.055, 0.065), redLine * 0.92);
                baseCol *= (1.0 - 0.09 * panelGroove);

                // Physically accurate Mach 3.2 Titanium Metallurgy (ZERO cartoon orange paint stripes!):
                // Iridescent heat-blued violet-indigo-bronze titanium temper + razor-thin stagnation apex cherry rim!
                float therm = clamp(u_sr71_thermal.x, 0.0, 1.0);
                if (therm > 0.06) {
                    float noseApex = smoothstep(-1.56, -1.85, v_local.z);
                    float spikeApex = (v_sr71_part > 0.5 && v_sr71_part < 1.5) ? smoothstep(-0.02, -0.22, v_local.z) : 0.0;
                    float razorLip = smoothstep(0.955, 0.998, aux) * (0.28 + 0.72 * fres);
                    // Subtle heat-blued anodized titanium temper along nose & chines
                    float temperZone = clamp(smoothstep(-1.05, -1.82, v_local.z) + razorLip * 0.65 + spikeApex, 0.0, 1.0);
                    vec3 tiTemper = mix(vec3(0.11, 0.13, 0.24), vec3(0.24, 0.15, 0.12), clamp(therm * 1.1, 0.0, 1.0));
                    baseCol = mix(baseCol, tiTemper, temperZone * therm * 0.52);
                    metallic = mix(metallic, 0.84, temperZone * therm * 0.45);
                    // True blackbody deep cherry-crimson incandescence ONLY at extreme stagnation tips (> 780 K)!
                    float hotApex = clamp(max(noseApex, max(spikeApex * 0.85, razorLip * 0.42)), 0.0, 1.0);
                    float highM = smoothstep(0.42, 1.0, therm);
                    vec3 bbCherry = mix(vec3(0.55, 0.04, 0.01), vec3(1.45, 0.24, 0.04), highM);
                    emit += bbCherry * hotApex * highM * highM * 0.95;
                }
            }
        } else if (u_aircraft_idx == 9) {
            // Boeing 747-8I Intercontinental: Pearl White Crown + Boeing Cobalt Belly & Tall Tail Fin + Illuminated Cabin Windows!
            vec3 pearlW = vec3(0.84, 0.87, 0.91);
            vec3 boeingBlue = vec3(0.045, 0.19, 0.48);
            vec3 skyCyan = vec3(0.14, 0.52, 0.88);
            bool isTail = (v_local.z > 0.98 && v_local.y > 0.12 && abs(v_local.x) < 0.16);
            bool isWing = (abs(v_local.x) > 0.22);
            baseCol = isTail ? boeingBlue : (isWing ? vec3(0.68, 0.72, 0.77) : mix(boeingBlue, pearlW, smoothstep(-0.04, 0.04, v_local.y)));
            float cheat = smoothstep(0.022, 0.004, abs(v_local.y + 0.01)) * step(abs(v_local.x), 0.20) * step(-1.70, v_local.z);
            baseCol = mix(baseCol, skyCyan, cheat * 0.90);
            // Illuminated main-deck & upper-deck passenger windows along fuselage sides
            float winRow = (smoothstep(0.018, 0.004, abs(v_local.y - 0.055)) + smoothstep(0.016, 0.004, abs(v_local.y - 0.165)) * step(v_local.z, -0.45)) * step(abs(v_local.x), 0.20) * step(-1.45, v_local.z) * step(v_local.z, 1.15);
            float winDots = smoothstep(0.35, 0.75, sin(v_local.z * 95.0));
            emit += vec3(0.95, 0.84, 0.62) * winRow * winDots * 0.42;
            metallic = isWing ? 0.42 : 0.24;
            rough = 0.24;
        } else if (u_aircraft_idx == 10) {
            // Boeing 787-9 Dreamliner: Signature Pearl White + Sweeping Boeing Dreamliner Cobalt-Cyan Wave & Blue Tail!
            vec3 pearlW = vec3(0.86, 0.89, 0.93);
            vec3 dreamBlue = vec3(0.035, 0.16, 0.44);
            vec3 dreamWave = vec3(0.16, 0.58, 0.92);
            bool isTail = (v_local.z > 0.95 && v_local.y > 0.12 && abs(v_local.x) < 0.14);
            bool isWing = (abs(v_local.x) > 0.20);
            float waveY = -0.02 + 0.10 * sin(v_local.z * 1.45 - 0.4);
            baseCol = isTail ? mix(dreamBlue, dreamWave, clamp((v_local.y - 0.12) * 1.3, 0.0, 1.0))
                    : (isWing ? vec3(0.72, 0.76, 0.82) : mix(dreamBlue, pearlW, smoothstep(waveY - 0.025, waveY + 0.025, v_local.y)));
            float stripe = smoothstep(0.020, 0.004, abs(v_local.y - waveY)) * step(abs(v_local.x), 0.20);
            baseCol = mix(baseCol, dreamWave, stripe * 0.92);
            float winRow = smoothstep(0.017, 0.004, abs(v_local.y - 0.052)) * step(abs(v_local.x), 0.20) * step(-1.35, v_local.z) * step(v_local.z, 1.05);
            emit += vec3(0.68, 0.88, 1.0) * winRow * smoothstep(0.30, 0.75, sin(v_local.z * 82.0)) * 0.36;
            metallic = isWing ? 0.38 : 0.22;
            rough = 0.22;
        } else if (u_aircraft_idx == 11) {
            // Boeing 777-9 (777X): Deep Boeing Flight-Test Cobalt/Obsidian + Silver-Cyan Wave + Carbon Folding Tips!
            vec3 houseBlue = vec3(0.05, 0.18, 0.44);
            vec3 pearlW = vec3(0.84, 0.87, 0.92);
            vec3 cyanAcc = vec3(0.22, 0.68, 0.98);
            bool isWing = (abs(v_local.x) > 0.20);
            bool isFoldTip = (abs(v_local.x) > 1.65);
            bool isTail = (v_local.z > 1.05 && v_local.y > 0.12 && abs(v_local.x) < 0.15);
            baseCol = isFoldTip ? vec3(0.07, 0.08, 0.11)
                    : (isTail ? houseBlue : (isWing ? vec3(0.68, 0.72, 0.78) : mix(houseBlue, pearlW, smoothstep(-0.02, 0.06, v_local.y + 0.05 * v_local.z))));
            float ribbon = smoothstep(0.022, 0.004, abs(v_local.y + 0.05 * v_local.z - 0.02)) * step(abs(v_local.x), 0.20);
            baseCol = mix(baseCol, cyanAcc, ribbon * 0.92);
            metallic = isFoldTip ? 0.52 : (isWing ? 0.40 : 0.26);
            rough = 0.22;
        } else if (u_aircraft_idx == 12) {
            // Boeing X-37B Orbital Test Vehicle: White Dorsal Thermal Blankets + Black Ceramic TPS Belly & RCC Leading Edges!
            vec3 tpsWhite = vec3(0.82, 0.84, 0.88);
            vec3 tpsBlack = vec3(0.032, 0.036, 0.045);
            float tileGrid = 0.90 + 0.10 * step(0.10, fract(v_local.x * 28.0)) * step(0.10, fract(v_local.z * 24.0));
            bool blackZone = (N.y < 0.08) || (aux > 0.20 && aux < 0.30) || (aux > 0.92);
            baseCol = blackZone ? (tpsBlack * tileGrid) : tpsWhite;
            metallic = blackZone ? 0.18 : 0.14;
            rough = blackZone ? 0.44 : 0.34;
            if (plasmaLv > 0.05 && (aux > 0.90 || v_local.z < -0.95)) {
                emit += vec3(1.85, 0.58, 0.22) * plasmaLv * 0.55;
            }
        } else if (u_aircraft_idx == 13) {
            // Boeing X-51A Waverider: Dark Refractory Hypersonic Forebody + AFRL Flight-Test Grey-White & Thermal Stripe!
            vec3 refrac = vec3(0.085, 0.095, 0.115);
            vec3 testGrey = vec3(0.62, 0.65, 0.70);
            baseCol = (v_local.z < -0.25 || aux > 0.90) ? refrac : testGrey;
            float stripe = smoothstep(0.035, 0.006, abs(v_local.z - 0.15));
            baseCol = mix(baseCol, vec3(0.92, 0.42, 0.08), stripe * 0.90);
            metallic = 0.58;
            rough = 0.26;
            if (plasmaLv > 0.05 && v_local.z < -0.30) {
                emit += vec3(0.32, 0.78, 2.20) * plasmaLv * fres * 0.65;
            }
        } else if (u_aircraft_idx == 14) {
            // Boeing MQ-28 Ghost Bat: Matte Low-Observable Charcoal-Slate Stealth Composite + Sawtooth Seam Trim!
            baseCol = vec3(0.125, 0.142, 0.168);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.085, 0.098, 0.120);
            if (aux > 0.70) baseCol = vec3(0.20, 0.23, 0.28);
            metallic = 0.44;
            rough = 0.30;
        } else if (u_aircraft_idx == 15) {
            // AG-X1 Obsidian Seraph: Antigravity Volcanic Obsidian Metamaterial + Cobalt-Blue & Rose-Magenta Photonic Leading Edges!
            float hexWeave = 0.92 + 0.08 * sin(v_local.x * 78.0 + v_local.z * 52.0) * cos(v_local.z * 68.0);
            baseCol = vec3(0.024, 0.029, 0.044) * hexWeave;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.042, 0.052, 0.082);
            metallic = 0.64;
            rough = 0.19;
            float leGlow = smoothstep(0.85, 0.99, aux);
            vec3 triadAccent = mix(vec3(0.22, 0.56, 2.45), vec3(2.25, 0.36, 1.38), clamp(abs(v_local.x) * 0.75, 0.0, 1.0));
            emit += triadAccent * leGlow * 0.52 + vec3(0.16, 0.42, 1.25) * fres * 0.38;
        } else if (u_aircraft_idx == 16) {
            // AG-A2 Aether Lancer: Brushed Satin Pearl-Titanium Dorsal Deck + Obsidian Thermal Belly + Rose-Magenta Forward-Swept Edge!
            vec3 satinTi = vec3(0.76, 0.80, 0.88);
            vec3 obsBelly = vec3(0.032, 0.038, 0.054);
            baseCol = (N.y < -0.05) ? obsBelly : satinTi;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.055, 0.068, 0.095);
            float roseEdge = smoothstep(0.86, 0.99, aux);
            baseCol = mix(baseCol, vec3(0.92, 0.28, 0.62), roseEdge * 0.78);
            metallic = (N.y < -0.05) ? 0.48 : 0.68;
            rough = 0.20;
            emit += vec3(1.85, 0.34, 1.12) * roseEdge * 0.42 + vec3(0.18, 0.52, 1.35) * fres * 0.28;
        } else if (u_aircraft_idx == 17) {
            // AG-S3 Helios Horizon: Deep-Space Brushed Titanium-Obsidian Spine + Warm Centrifuge Windows + Molten Rose-Amber Radiators!
            bool isShield = (v_local.z < -1.70);
            bool isRadiator = (aux > 0.85 && v_local.z > 0.35);
            if (isRadiator) {
                float radRibs = 0.72 + 0.28 * sin(v_local.z * 58.0);
                baseCol = vec3(0.26, 0.06, 0.08);
                emit += vec3(2.10, 0.48, 0.26) * radRibs * 0.74;
                metallic = 0.38;
                rough = 0.28;
            } else {
                baseCol = isShield ? vec3(0.11, 0.13, 0.18) : vec3(0.56, 0.60, 0.68);
                if (aux > 0.45 && aux < 0.58) baseCol = vec3(0.14, 0.17, 0.24);
                float habWin = smoothstep(0.42, 0.78, sin(atan(v_local.y, v_local.x) * 28.0)) * step(0.48, length(v_local.xy)) * step(abs(v_local.z + 0.33), 0.38);
                emit += vec3(1.25, 0.92, 0.46) * habWin * 0.68 + vec3(0.16, 0.44, 1.05) * fres * 0.22;
                metallic = 0.66;
                rough = 0.24;
            }
        } else if (u_aircraft_idx == 18) {
            // AG-S4 Kronos Dart: Relativistic Geodesic Obsidian-Crystal Hull + Cherenkov Violet-Cobalt Fresnel Shimmer!
            float crystal = 0.88 + 0.12 * abs(sin(v_local.z * 32.0 + abs(v_local.x) * 44.0));
            baseCol = vec3(0.022, 0.028, 0.052) * crystal;
            metallic = 0.76;
            rough = 0.15;
            vec3 cherenkov = mix(vec3(0.24, 0.58, 2.55), vec3(1.95, 0.30, 1.65), clamp(v_local.z * 0.35 + 0.5, 0.0, 1.0));
            emit += cherenkov * fres * 0.64;
        } else if (u_aircraft_idx == 19) {
            // NASA X-15A-2 Hypersonic Rocket Plane: Matte Black Inconel-X Superalloy + Crisp White NASA Dorsal Stripe & Tail Accent!
            baseCol = vec3(0.026, 0.028, 0.035);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.16, 0.18, 0.22); // Metallic Q-Ball nose sphere
            float nasaStripe = smoothstep(0.030, 0.008, abs(v_local.x)) * step(0.25, N.y) * step(-0.75, v_local.z) * step(v_local.z, 0.92);
            float tailBand = smoothstep(0.032, 0.008, abs(v_local.y - 0.36)) * step(0.62, v_local.z) * step(abs(v_local.x), 0.12);
            baseCol = mix(baseCol, vec3(0.92, 0.94, 0.96), nasaStripe * 0.92);
            baseCol = mix(baseCol, vec3(0.96, 0.76, 0.18), tailBand * 0.92);
            metallic = 0.46;
            rough = 0.34;
        } else if (u_aircraft_idx == 20) {
            // Lockheed F-117A Nighthawk (Skunk Works): Faceted Matte Iron-Ball Charcoal-Black RAM + Red No-Step Trim!
            baseCol = vec3(0.022, 0.024, 0.030);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.032, 0.035, 0.044);
            float facetGlint = smoothstep(0.88, 0.99, abs(dot(N, H)));
            float redWarn = smoothstep(0.010, 0.002, abs(v_local.z - 0.85)) * step(abs(v_local.x), 0.36) * step(0.30, N.y);
            baseCol = mix(baseCol, vec3(0.55, 0.06, 0.08), redWarn * 0.85);
            metallic = 0.22;
            rough = 0.42;
            emit += vec3(0.05, 0.07, 0.11) * facetGlint * 0.18;
        } else if (u_aircraft_idx == 21) {
            // Lockheed U-2S Dragon Lady (Skunk Works): Stratospheric Midnight Black RAM + Red Stencil Markings!
            baseCol = vec3(0.018, 0.020, 0.027);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.035, 0.038, 0.048);
            float wingWarn = smoothstep(0.012, 0.002, abs(abs(v_local.x) - 0.72)) * step(abs(v_local.z), 0.26) * step(0.35, N.y);
            baseCol = mix(baseCol, vec3(0.62, 0.06, 0.08), wingWarn * 0.88);
            metallic = 0.32;
            rough = 0.36;
        } else if (u_aircraft_idx == 22) {
            // Lockheed Martin X-59 QueSST: NASA Arctic White Crown + Deep Cobalt Belly + Iconic Crimson Red Sonic-Boom Stripe!
            vec3 nasaW = vec3(0.90, 0.92, 0.96);
            vec3 nasaBlue = vec3(0.038, 0.16, 0.48);
            vec3 nasaRed = vec3(0.84, 0.10, 0.14);
            bool isUnder = (N.y < -0.05 || v_local.y < -0.03);
            bool isNacelle = (v_local.y > 0.08 && v_local.z > 0.55 && abs(v_local.x) < 0.12);
            baseCol = isUnder ? nasaBlue : nasaW;
            if (isNacelle) baseCol = mix(nasaBlue, nasaW, smoothstep(0.11, 0.16, v_local.y));
            float redCheat = smoothstep(0.016, 0.003, abs(v_local.y + 0.01)) * step(abs(v_local.x), 0.14);
            float redWing = smoothstep(0.024, 0.005, abs(abs(v_local.x) - 0.46)) * step(0.20, v_local.z) * step(v_local.z, 1.38);
            baseCol = mix(baseCol, nasaRed, clamp(redCheat + redWing, 0.0, 1.0) * 0.92);
            metallic = 0.24;
            rough = 0.22;
        } else if (u_aircraft_idx == 23) {
            // US Navy F-14D Super Tomcat: Tactical Gull-Grey TPS + VF-31 Matte-Black Twin Tails & Anti-Glare Nose!
            vec3 tomTop = vec3(0.22, 0.25, 0.29);
            vec3 tomBot = vec3(0.32, 0.35, 0.39);
            baseCol = mix(tomBot, tomTop, smoothstep(-0.12, 0.32, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.075, 0.082, 0.098);
            bool isTwinTail = (v_local.y > 0.14 && v_local.z > 0.58 && abs(v_local.x) > 0.14 && abs(v_local.x) < 0.38);
            if (isTwinTail) {
                baseCol = vec3(0.032, 0.036, 0.046);
                float tailStripe = smoothstep(0.022, 0.004, abs(v_local.y - 0.48));
                baseCol = mix(baseCol, vec3(0.78, 0.14, 0.14), tailStripe * 0.92);
            }
            metallic = 0.32;
            rough = 0.32;
        } else if (u_aircraft_idx == 24) {
            // US Navy E-2D Advanced Hawkeye: Carrier Haze-Grey + White Belly + Spinning AN/APY-9 Rotodome Radar Bar!
            vec3 navyGrey = vec3(0.29, 0.32, 0.36);
            vec3 domeWhite = vec3(0.86, 0.88, 0.91);
            bool isDome = (v_local.y > 0.52 && aux > 0.20 && aux < 0.30);
            if (isDome) {
                float radarBand = smoothstep(0.24, 0.08, abs(sin(v_uv.x * 2.0 * PI_M)));
                baseCol = mix(domeWhite, vec3(0.08, 0.10, 0.14), radarBand * 0.92);
                metallic = 0.18;
                rough = 0.26;
            } else {
                baseCol = mix(vec3(0.76, 0.78, 0.82), navyGrey, smoothstep(-0.08, 0.14, N.y));
                if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.06, 0.07, 0.09);
                metallic = 0.26;
                rough = 0.32;
            }
        } else if (u_aircraft_idx == 25) {
            // US Navy X-47B UCAS-D: Carrier Low-Observable Ghost Grey + Dark RAM Sawtooth Edges + Wing-Fold Stripe!
            baseCol = vec3(0.18, 0.20, 0.24);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.11, 0.125, 0.155);
            if (aux > 0.70) baseCol = vec3(0.26, 0.29, 0.34);
            float foldMark = smoothstep(0.014, 0.003, abs(abs(v_local.x) - 1.36));
            baseCol = mix(baseCol, vec3(0.85, 0.68, 0.14), foldMark * 0.70);
            metallic = 0.42;
            rough = 0.28;
        } else if (u_aircraft_idx == 26) {
            // Boeing / US Navy MQ-25A Stingray: Navy Blue-Grey Stealth Composite + Gold Tanker Stripe & Cobham Pod!
            baseCol = vec3(0.16, 0.19, 0.235);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.09, 0.105, 0.13);
            float tankerBand = smoothstep(0.018, 0.003, abs(v_local.z - 0.18)) * step(abs(v_local.x), 0.24) * step(0.20, N.y);
            baseCol = mix(baseCol, vec3(0.92, 0.74, 0.14), tankerBand * 0.90);
            metallic = 0.40;
            rough = 0.28;
        } else if (u_aircraft_idx == 27) {
            // Boeing B-52J Stratofortress: USAF Global Strike Charcoal Gunship Grey + Dark Radome & Metallic Engine Shrouds!
            baseCol = vec3(0.115, 0.128, 0.148);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.045, 0.050, 0.062);
            if (v_local.y < -0.04 && abs(v_local.x) > 0.65) {
                baseCol = vec3(0.16, 0.175, 0.195);
                metallic = 0.56;
            } else {
                metallic = 0.30;
            }
            rough = 0.38;
        } else if (u_aircraft_idx == 28) {
            // Boeing C-17A Globemaster III: USAF Air Mobility Command Gull-Slate Grey + Matte-Black Radome & Charcoal Tail Flash!
            baseCol = vec3(0.235, 0.258, 0.288);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.042, 0.046, 0.056);
            bool isTailBand = (v_local.z > 1.35 && v_local.y > 0.78 && v_local.y < 0.92 && abs(v_local.x) < 0.12);
            if (isTailBand) baseCol = vec3(0.075, 0.14, 0.28);
            metallic = 0.26;
            rough = 0.36;
        } else if (u_aircraft_idx == 29) {
            // Boeing 737 MAX 10: Pearl White Crown + Boeing Cobalt Belly, Tail & Split-Scimitar AT Winglets + Cabin Windows!
            vec3 pearlW = vec3(0.86, 0.89, 0.93);
            vec3 maxBlue = vec3(0.038, 0.17, 0.48);
            vec3 maxCyan = vec3(0.16, 0.60, 0.94);
            bool isTail = (v_local.z > 1.00 && v_local.y > 0.12 && abs(v_local.x) < 0.12);
            bool isWinglet = (abs(v_local.x) > 1.38);
            bool isWing = (abs(v_local.x) > 0.18);
            baseCol = (isTail || isWinglet) ? maxBlue
                    : (isWing ? vec3(0.70, 0.74, 0.79) : mix(maxBlue, pearlW, smoothstep(-0.03, 0.03, v_local.y)));
            float cheat = smoothstep(0.018, 0.004, abs(v_local.y)) * step(abs(v_local.x), 0.18);
            baseCol = mix(baseCol, maxCyan, cheat * 0.92);
            float winRow = smoothstep(0.016, 0.004, abs(v_local.y - 0.045)) * step(abs(v_local.x), 0.18) * step(-1.35, v_local.z) * step(v_local.z, 1.05);
            emit += vec3(0.95, 0.86, 0.64) * winRow * smoothstep(0.32, 0.74, sin(v_local.z * 86.0)) * 0.38;
            metallic = isWing ? 0.38 : 0.24;
            rough = 0.22;
        } else if (u_aircraft_idx == 30) {
            // Boeing Phantom Works Bird of Prey (YF-118G): Declassified Satin Tactical Ghost-Grey Gapless Stealth Composite!
            baseCol = vec3(0.33, 0.36, 0.40);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.24, 0.27, 0.31);
            if (aux > 0.70) baseCol = vec3(0.28, 0.31, 0.36);
            metallic = 0.36;
            rough = 0.28;
        } else if (u_aircraft_idx == 31) {
            // Bell Boeing CMV-22B Osprey (US Navy VRM-30): Tactical Navy Blue-Grey + High-Vis White/Gold COD Nacelle Stripe!
            vec3 vrmTop = vec3(0.20, 0.23, 0.27);
            vec3 vrmBot = vec3(0.34, 0.37, 0.41);
            baseCol = mix(vrmBot, vrmTop, smoothstep(-0.10, 0.25, N.y));
            if (aux > 0.85 && aux < 0.91) {
                baseCol = vec3(0.16, 0.19, 0.24);
                float codBand = smoothstep(0.025, 0.005, abs(v_local.z + 0.18));
                baseCol = mix(baseCol, vec3(0.92, 0.74, 0.14), codBand * 0.88);
            }
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.06, 0.07, 0.09);
            metallic = 0.30;
            rough = 0.34;
        } else if (u_aircraft_idx == 32) {
            // Boeing / US Navy EA-18G Growler (VAQ-132 Scorpions): Navy TPS Grey + Black Dorsal Spine & Red Lightning Fin Flash!
            vec3 vaqTop = vec3(0.16, 0.185, 0.215);
            vec3 vaqBot = vec3(0.28, 0.305, 0.34);
            baseCol = mix(vaqBot, vaqTop, smoothstep(-0.10, 0.30, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.075, 0.085, 0.105);
            bool isTail = (v_local.y > 0.14 && v_local.z > 0.56 && abs(v_local.x) > 0.10);
            if (isTail) {
                baseCol = vec3(0.035, 0.040, 0.052);
                float bolt = smoothstep(0.024, 0.005, abs(v_local.y - 0.38));
                baseCol = mix(baseCol, vec3(0.86, 0.18, 0.14), bolt * 0.92);
            }
            metallic = 0.30;
            rough = 0.32;
        } else if (u_aircraft_idx == 33) {
            // Boeing / US Navy P-8A Poseidon: Iconic US Navy Matte Gull-Grey Patrol Livery + Dark Radome & Blue Squadron Tail!
            baseCol = vec3(0.56, 0.60, 0.64);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.12, 0.14, 0.17);
            bool isTail = (v_local.z > 0.96 && v_local.y > 0.14 && abs(v_local.x) < 0.12);
            if (isTail) {
                float sqBand = smoothstep(0.030, 0.006, abs(v_local.y - 0.54));
                baseCol = mix(baseCol, vec3(0.06, 0.18, 0.44), sqBand * 0.90);
            }
            metallic = 0.26;
            rough = 0.34;
        } else if (u_aircraft_idx == 34) {
            // US Navy F-4J Phantom II (VF-84 Jolly Rogers): Light Gull Grey Top + Insignia White Belly + Black/Gold Tail!
            vec3 gullG = vec3(0.38, 0.41, 0.44);
            vec3 navW = vec3(0.82, 0.84, 0.87);
            baseCol = mix(navW, gullG, smoothstep(-0.04, 0.16, N.y));
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.055, 0.060, 0.072);
            bool isFin = (v_local.z > 0.72 && v_local.y > 0.16 && abs(v_local.x) < 0.09);
            if (isFin) {
                baseCol = vec3(0.028, 0.030, 0.036);
                float goldCap = smoothstep(0.026, 0.005, abs(v_local.y - 0.64));
                baseCol = mix(baseCol, vec3(0.94, 0.74, 0.10), goldCap * 0.95);
            }
            metallic = 0.34;
            rough = 0.30;
        } else if (u_aircraft_idx == 35) {
            // US Navy Vought F4U-4 Corsair: Iconic WWII Glossy Sea Blue (ANA 623) + Crisp White National Wing Stripe!
            baseCol = vec3(0.032, 0.072, 0.165);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.025, 0.055, 0.130);
            float whiteBar = smoothstep(0.028, 0.006, abs(abs(v_local.x) - 1.15)) * step(abs(v_local.z + 0.18), 0.16) * step(0.30, N.y);
            baseCol = mix(baseCol, vec3(0.88, 0.90, 0.94), whiteBar * 0.92);
            metallic = 0.28;
            rough = 0.22;
        } else if (u_aircraft_idx == 36) {
            // Lockheed A-12 Oxcart (Skunk Works / CIA): Bare Satin Beta-Titanium Center + Iron-Ball Black Chines & Rudders!
            float corrug = 0.88 + 0.12 * sin(v_local.x * 88.0);
            bool isBareTi = (abs(v_local.x) < 0.16 && v_local.z > -0.75 && v_local.z < 0.85);
            baseCol = isBareTi ? (vec3(0.24, 0.26, 0.30) * corrug) : (vec3(0.024, 0.027, 0.036) * corrug);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.042, 0.046, 0.058);
            metallic = isBareTi ? 0.78 : 0.48;
            rough = isBareTi ? 0.22 : 0.28;
        } else if (u_aircraft_idx == 37) {
            // Lockheed Have Blue XST (Skunk Works 1977): Faceted 3-Tone Ghost-Grey / Sand-Slate Desert Test Camo!
            float facet = step(0.48, sin(v_local.x * 6.5 + v_local.z * 4.2) * 0.5 + 0.5);
            baseCol = mix(vec3(0.14, 0.155, 0.175), vec3(0.28, 0.30, 0.33), facet);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.10, 0.11, 0.13);
            metallic = 0.24;
            rough = 0.40;
        } else if (u_aircraft_idx == 38) {
            // Boeing B-17G Flying Fortress: Iconic WWII Polished Bare Aluminum + Olive-Drab Anti-Glare Nose & Red Squadron Tail!
            baseCol = vec3(0.68, 0.72, 0.77);
            bool isAntiGlare = (v_local.z < -0.75 && v_local.y > 0.02 && abs(v_local.x) < 0.18);
            bool isRedTail = (v_local.z > 1.05 && v_local.y > 0.26 && abs(v_local.x) < 0.12);
            if (isAntiGlare) baseCol = vec3(0.12, 0.16, 0.10);
            if (isRedTail) baseCol = vec3(0.74, 0.11, 0.12);
            metallic = (isAntiGlare || isRedTail) ? 0.20 : 0.84;
            rough = (isAntiGlare || isRedTail) ? 0.42 : 0.20;
        } else if (u_aircraft_idx == 39) {
            // Boeing / NASA X-48B Blended Wing Body: Crisp NASA Test White + Cobalt Wing Stripes & Gold Trim!
            vec3 bwbW = vec3(0.88, 0.90, 0.94);
            vec3 bwbB = vec3(0.04, 0.18, 0.50);
            vec3 bwbG = vec3(0.92, 0.70, 0.12);
            baseCol = (N.y < -0.05) ? bwbB : bwbW;
            float wingB = smoothstep(0.032, 0.006, abs(abs(v_local.x) - 0.95));
            float wingG = smoothstep(0.018, 0.004, abs(abs(v_local.x) - 1.04));
            baseCol = mix(baseCol, bwbB, wingB * 0.90);
            baseCol = mix(baseCol, bwbG, wingG * 0.90);
            metallic = 0.24;
            rough = 0.22;
        } else if (u_aircraft_idx == 40) {
            // Boeing AH-64E Apache Guardian: Matte US Army CARC Helo-Drab Olive-Charcoal + Dark Longbow Radar Dome!
            baseCol = vec3(0.115, 0.132, 0.095);
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.055, 0.062, 0.052);
            metallic = 0.22;
            rough = 0.48;
        } else if (u_aircraft_idx == 90) {
            // Nuclide Obsidian Gateway Orbital Starport: Obsidian-Titanium Core, Illuminated Centrifuge Rings & Blue Solar Wings!
            if (aux > 0.88) {
                float cellX = smoothstep(0.04, 0.12, abs(fract(v_local.x * 11.0) - 0.5));
                float cellY = smoothstep(0.04, 0.12, abs(fract(v_local.y * 14.0) - 0.5));
                float grid = cellX * cellY;
                baseCol = mix(vec3(0.45, 0.52, 0.64), vec3(0.035, 0.115, 0.34), grid);
                metallic = 0.62;
                rough = 0.15;
            } else if (aux > 0.68 && aux < 0.76) {
                baseCol = vec3(0.048, 0.056, 0.078);
                float ang = atan(v_local.y, v_local.x);
                float winSeg = smoothstep(0.32, 0.72, sin(ang * 28.0));
                float winBand = smoothstep(0.12, 0.03, abs(fract(v_local.z * 2.2) - 0.5));
                float wMask = winSeg * winBand;
                vec3 wCol = mix(vec3(0.38, 0.76, 1.45), vec3(1.15, 0.86, 0.56), step(0.0, sin(ang * 7.0)));
                emit += wCol * wMask * 0.78;
                metallic = 0.68;
                rough = 0.20;
            } else if (aux > 0.30 && aux < 0.42) {
                baseCol = vec3(0.24, 0.27, 0.33);
                metallic = 0.80;
                rough = 0.20;
            } else {
                float rib = 0.90 + 0.10 * sin(v_local.z * 32.0);
                baseCol = vec3(0.052, 0.060, 0.082) * rib;
                metallic = 0.66;
                rough = 0.24;
            }
        } else if (u_aircraft_idx == 91) {
            // ISS Harmony Node-2 (IDA-2): NASA White Whipple Modules, Crinkled Gold Kapton MLI & Iconic Gold Solar Array Wings!
            if (aux > 0.86) {
                float cX = smoothstep(0.04, 0.11, abs(fract(v_local.x * 12.0) - 0.5));
                float cZ = smoothstep(0.04, 0.11, abs(fract(v_local.z * 16.0) - 0.5));
                baseCol = mix(vec3(0.24, 0.17, 0.06), vec3(0.82, 0.54, 0.15), cX * cZ);
                metallic = 0.66;
                rough = 0.18;
            } else if (aux > 0.55 && aux < 0.66) {
                baseCol = vec3(0.86, 0.88, 0.92);
                metallic = 0.28;
                rough = 0.22;
            } else if (aux > 0.30 && aux < 0.42) {
                float crinkle = 0.82 + 0.18 * sin(v_local.x * 65.0 + sin(v_local.z * 52.0) * 3.0);
                baseCol = vec3(0.95, 0.72, 0.18) * crinkle;
                metallic = 0.88;
                rough = 0.24;
            } else {
                float weld = 0.94 + 0.06 * sin(v_local.z * 28.0);
                baseCol = vec3(0.76, 0.79, 0.84) * weld;
                metallic = 0.34;
                rough = 0.28;
            }
        } else if (u_aircraft_idx == 92) {
            // Artemis Lunar Gateway (PPE + HALO + i-Hab): Lunar White, Gold MLI Bus & Deep Blue ROSA Roll-Out Solar Arrays!
            if (aux > 0.88) {
                float cX = smoothstep(0.035, 0.11, abs(fract(v_local.x * 14.0) - 0.5));
                float cZ = smoothstep(0.035, 0.11, abs(fract(v_local.z * 14.0) - 0.5));
                baseCol = mix(vec3(0.42, 0.48, 0.62), vec3(0.05, 0.14, 0.42), cX * cZ);
                metallic = 0.60;
                rough = 0.16;
            } else if (aux > 0.68 && aux < 0.76) {
                baseCol = vec3(0.68, 0.72, 0.78);
                float portW = smoothstep(0.86, 0.96, sin(v_local.z * 16.0)) * step(0.15, abs(N.x));
                emit += vec3(0.85, 0.92, 1.15) * portW * 0.55;
                metallic = 0.48;
                rough = 0.24;
            } else if (aux > 0.30 && aux < 0.42) {
                float crinkle = 0.84 + 0.16 * sin(v_local.z * 58.0 + v_local.y * 44.0);
                baseCol = vec3(0.94, 0.70, 0.16) * crinkle;
                metallic = 0.86;
                rough = 0.24;
            } else {
                baseCol = vec3(0.84, 0.86, 0.90);
                metallic = 0.30;
                rough = 0.26;
            }
        } else if (u_aircraft_idx == 95) {
            // AG-V5 Valkyrie Sovereign Hypersonic BWB Carrier: Anisotropic Obsidian Carbon + Cobalt Deck + Rose Plasma Leading Edge!
            float weave = 0.94 + 0.06 * sin(v_local.x * 74.0) * sin(v_local.z * 74.0);
            baseCol = vec3(0.030, 0.036, 0.052) * weave;
            if (aux > 0.20 && aux < 0.30) baseCol = vec3(0.018, 0.022, 0.034);
            if (aux > 0.45 && aux < 0.58) {
                baseCol = vec3(0.042, 0.050, 0.074);
                float seam = smoothstep(0.92, 0.99, sin(v_local.z * 14.0));
                emit += vec3(0.18, 0.52, 1.35) * seam * 0.28;
            }
            if (aux > 0.94) {
                baseCol = vec3(0.22, 0.11, 0.18);
                emit += vec3(1.25, 0.36, 0.78) * (0.25 + 0.75 * thr);
            }
            metallic = 0.62;
            rough = 0.18;
        } else {
            // Fallback Catalog Hull Livery + Crisp Metallic Finish
            baseCol = max(vec3(0.035), u_hull_rgb.rgb);
            if (aux > 0.20 && aux < 0.30) baseCol *= 0.72;
            metallic = 0.46;
            rough = 0.28;
        }

        // Crisp subtle panel line darkening & control-surface seam contrast
        baseCol *= (1.0 - 0.22 * panelGroove);
        if (aux > 0.70 && aux < 0.82) baseCol *= 0.90;

        // Wingman subtle Nuclide blue/pink formation trim distinction
        if (u_is_wingman > 0.5) {
            emit += vec3(0.14, 0.44, 1.15) * fres * 0.24;
        }

        float ndv_safe = max(0.08, ndv);
        float ndl_safe = max(0.06, ndl);
        float kcGain  = (u_gfx_pbr.x > 0.01) ? clamp(u_gfx_pbr.x, 0.0, 1.0) : 0.94;
        float aaGain  = (u_gfx_pbr.y > 0.01) ? clamp(u_gfx_pbr.y, 0.0, 1.0) : 0.88;
        float tiGain  = (u_gfx_pbr.z > 0.01) ? clamp(u_gfx_pbr.z, 0.0, 1.25) : 0.96;
        float roughAA = kaplanyanSpecularAA(N, rough, aaGain);
        float seamAO  = 1.0 - 0.08 * panelGroove;
        vec3 mbAO     = multiBounceAO(seamAO, baseCol);
        vec3 f0Mat    = mix(F0, baseCol, metallic);
        vec3 kcComp   = kullaContyEnergyComp(f0Mat, ndv_safe, roughAA, kcGain);
        float D = ggxDist(ndh, roughAA);
        float G = geomSmith(ndv_safe, ndl_safe, roughAA);
        vec3 F = fresSchlick(hdv, f0Mat);
        vec3 spec = min(vec3(3.8), ((D * G * F) / max(0.015, 4.0 * ndv_safe * ndl_safe)) * kcComp);
        // Anisotropic directional brushed-metal micro-sheen on SR-71A beta-titanium & metallic stealth skins
        float anisoBoost = anisoBetaTiSheen(v_local, N, H, tiGain) * (0.14 + 0.34 * metallic);
        spec += f0Mat * anisoBoost * pow(ndh, 24.0) * 0.55;
        vec3 kD = (vec3(1.0) - F) * (1.0 - metallic);

        vec3 skyAmb = mix(vec3(0.08, 0.12, 0.20), u_env_tint * 0.52, 0.55);
        vec3 gndAmb = mix(vec3(0.09, 0.075, 0.065), u_env_tint * 0.20 + vec3(0.07, 0.06, 0.05), 0.45);
        vec3 amb = mix(gndAmb, skyAmb, hemi) * baseCol * (0.95 - 0.22 * metallic) * mbAO;
        vec3 R = reflect(-V, N);
        vec3 envRefl = sampleAircraftIBL(R, L, u_env_tint, roughAA);
        vec3 sunTint = mix(vec3(1.06, 0.98, 0.88), vec3(1.22, 0.96, 0.72), smoothstep(0.75, 0.25, L.y));
        vec3 direct = (kD * baseCol / PI_M + spec) * sunTint * ndl * 3.15 * mbAO;
        vec3 fill = baseCol * u_env_tint * ndlFill * 0.36 * mbAO;
        vec3 F_ibl = fresSchlick(ndv_safe, f0Mat) * kcComp;
        float iblBoost = (u_aircraft_idx == 8) ? 0.96 : (0.72 + 0.52 * metallic);
        vec3 rim = envRefl * F_ibl * iblBoost * mbAO;

        fragColor = vec4(max(amb + direct + fill + rim + emit, vec3(0.0)), 1.0);
        return;
    }

    if (mid < 1.5) {
        // ===================================================================
        // MAT_CANOPY: Photorealistic Sky-Dome IBL Refractive Canopy Glass!
        // ===================================================================
        if (u_aircraft_idx == 8 && aux > 0.75 && aux < 0.92) {
            vec3 R_ans = reflect(-V, N);
            vec3 ansRefl = sampleAircraftIBL(R_ans, L, u_env_tint, 0.08);
            vec3 ansCol = vec3(0.06, 0.18, 0.36) * 0.45 + ansRefl * (0.45 + 0.85 * fres) + vec3(1.1, 1.05, 1.2) * pow(ndh, 190.0) * 4.4;
            fragColor = vec4(ansCol, clamp(0.68 + 0.28 * fres, 0.62, 0.96));
            return;
        }
        if (aux > 0.95 || (u_aircraft_idx != 8 && aux > 0.5)) {
            // Machined satin titanium canopy bow arch frame with crisp solar rim
            vec3 R_b = reflect(-V, N);
            vec3 bow = vec3(0.048, 0.054, 0.066) * (0.38 + 1.25 * ndl)
                     + sampleAircraftIBL(R_b, L, u_env_tint, 0.26) * fresSchlick(ndv, vec3(0.18)) * 0.65
                     + vec3(0.55, 0.60, 0.68) * pow(ndh, 64.0) * 0.60;
            fragColor = vec4(bow, 1.0);
            return;
        }
        float cCode = u_hull_rgb.w;
        vec3 cTint = (cCode < 0.5) ? vec3(1.08, 0.82, 0.38)       // Gold ITO stealth coating (F-16V, F-22A, F-35X)
                   : ((cCode < 1.5) ? vec3(0.46, 0.54, 0.66)      // Optical fused-silica quartz (SR-71, F-15EX, F/A-18E)
                   : ((cCode < 2.5) ? vec3(0.32, 0.72, 1.14)      // Sapphire-cyan glass (Su-57, MiG-41)
                   : vec3(1.04, 0.42, 0.78)));                    // Rose quartz studio tint
        vec3 R = reflect(-V, N);
        vec3 skyRefl = sampleAircraftIBL(R, L, u_env_tint, 0.07);
        float specG = pow(ndh, 220.0) * 5.0 + pow(ndh, 32.0) * 0.62;
        vec3 glassCol = cTint * 0.12 + mix(skyRefl, skyRefl * cTint, 0.38) * (0.38 + 0.92 * fres) + mix(vec3(1.05), cTint, 0.28) * specG;
        float alpha = clamp(0.40 + 0.55 * fres + min(0.38, specG * 0.24), 0.36, 0.96);
        fragColor = vec4(glassCol, alpha);
        return;
    }

    if (mid < 2.5) {
        // MAT_NOZZLE_TI: Charred Heat-Blued Titanium-Inconel Variable Petals & 2D Stealth Paddles
        float petalMod = 0.80 + 0.20 * aux;
        vec3 tiBase = vec3(0.11, 0.115, 0.135) * petalMod;
        vec3 heatTint = mix(vec3(0.24, 0.18, 0.32), vec3(0.42, 0.32, 0.22), clamp(v_uv.y, 0.0, 1.0));
        vec3 col = mix(tiBase, heatTint, 0.32) * (0.28 + 1.15 * ndl) + vec3(0.72, 0.78, 0.88) * pow(ndh, 58.0) * (0.45 + 0.65 * ndl);
        // Inner hot afterburner bounce glow on trailing petals
        col += exh * thr * 0.38 * smoothstep(0.45, 1.0, v_uv.y);
        fragColor = vec4(col, 1.0);
        return;
    }

    if (mid < 3.5) {
        // MAT_INTAKE_DARK: Recessed Matte-Black Compressor Throat / Duct Liner
        float fan = 0.85 + 0.15 * sin(v_uv.x * 38.0 + v_uv.y * 14.0);
        fragColor = vec4(vec3(0.014, 0.016, 0.022) * fan * (0.5 + 0.5 * ndl), 1.0);
        return;
    }

    if (mid < 4.5) {
        // MAT_AB_CORE: Blazing HDR Concentric Afterburner Flameholder Core!
        float ring = 0.68 + 0.32 * sin(v_uv.x * 16.0 - tNow * 24.0);
        float pulse = 0.90 + 0.10 * sin(tNow * 42.0);
        vec3 core = (exh * 2.8 + vec3(1.8, 1.9, 2.2) * (1.0 - v_uv.x * 0.55)) * (0.45 + 1.35 * thr) * ring * pulse;
        fragColor = vec4(core, 1.0);
        return;
    }

    if (mid < 5.5) {
        // MAT_COCKPIT_INT: Tub (0.0), Ejection Seat (0.4), Sculpted Pilot Helmet (0.7), Glowing Green HUD Glass (1.0)
        if (aux > 0.88) {
            fragColor = vec4(vec3(0.18, 2.35, 0.72), 1.0);
            return;
        }
        vec3 cCol = (aux > 0.58) ? vec3(0.62, 0.66, 0.72) : ((aux > 0.25) ? vec3(0.14, 0.15, 0.18) : vec3(0.04, 0.045, 0.055));
        float sp = (aux > 0.58) ? pow(ndh, 42.0) * 0.85 : pow(ndh, 16.0) * 0.15;
        fragColor = vec4(cCol * (0.35 + 0.95 * ndl) + vec3(sp), 1.0);
        return;
    }

    if (mid < 6.5) {
        // MAT_LIGHT: Wingtip Port/Starboard Nav Strobes & Nuclide ||| Dorsal Optical Triad Slits!
        float strobe = 0.72 + 0.28 * sin(tNow * 7.5 + aux * 4.0);
        vec3 lc;
        if (aux < 0.25) lc = vec3(3.6, 0.22, 0.28) * strobe;       // Port Crimson
        else if (aux < 0.75) lc = vec3(0.18, 3.6, 0.82) * strobe;  // Starboard Emerald
        else if (aux < 2.25) lc = vec3(0.24, 0.65, 2.45);          // Nuclide Blue |
        else if (aux < 2.75) lc = vec3(1.55, 1.62, 1.75);          // Nuclide Silver |
        else lc = vec3(2.45, 0.34, 1.32);                          // Nuclide Pink |
        fragColor = vec4(lc, 1.0);
        return;
    }

    // MAT_ORDNANCE (7): Launch Rails (0.0), Matte-White AIM-120/9X Missiles (0.5), EOTS/IRST Sapphire Prism (0.9)
    if (aux > 0.75) {
        vec3 eots = vec3(0.14, 0.58, 1.35) * (0.55 + 0.95 * fres) + vec3(0.85, 0.95, 1.1) * pow(ndh, 96.0) * 1.8;
        fragColor = vec4(eots, 1.0);
        return;
    }
    vec3 ordCol = (aux > 0.35) ? vec3(0.68, 0.70, 0.72) : vec3(0.16, 0.175, 0.20);
    if (aux > 0.35 && abs(v_uv.y - 0.30) < 0.045) ordCol = vec3(0.62, 0.52, 0.12); // Authentic live AIM warhead yellow band!
    vec3 oc = ordCol * (0.28 + 1.15 * ndl) + vec3(0.45) * pow(ndh, 36.0) * ndl;
    fragColor = vec4(oc, 1.0);
}
"""

PLUME_MESH_FRAG_GLSL: str = """#version 330 core
in vec3 v_world;
in vec3 v_local;
in vec3 v_norm;
in vec2 v_uv;
in vec2 v_mat;
flat in float v_sr71_part;

out vec4 fragColor;

uniform int   u_aircraft_idx;
uniform vec3  u_cam_world;
uniform vec4  u_exhaust_rgb;   // xyz=exhaust RGB, w=plasma_level
uniform vec4  u_mesh_fx;       // x=throttle, y=nozzle_rad, z=spike_retract, w=time
uniform vec4  u_sr71_thermal;  // x=skin_temp_norm(0..1), y=teb_flash(0..1), z=thermal_elong_world, w=unstart_side
uniform vec4  u_gfx_pbr;       // VTG v17.0: w=plume_mach_diamond clarity boost

void main() {
    vec3 N = normalize(v_norm);
    vec3 V = normalize(u_cam_world - v_world);
    float edgeFade = pow(abs(dot(N, V)), 1.35);
    float t = clamp(v_uv.y, 0.0, 1.0);
    float aux = v_mat.y;
    float thr = clamp(u_mesh_fx.x, 0.12, 1.0);
    float tNow = u_mesh_fx.w;

    // Orbital Station Xenon Hall-Effect Ion Ring / Attitude-Control Plasma Glow (idx 90..94)
    if (u_aircraft_idx >= 90 && u_aircraft_idx < 95) {
        float halo = 0.75 + 0.25 * sin(tNow * 6.0 + v_uv.x * 18.0);
        vec3 ionCol = (u_aircraft_idx == 92) ? vec3(0.28, 0.82, 2.85) : vec3(0.36, 0.68, 2.40);
        float a = clamp((0.35 + 0.55 * edgeFade) * halo, 0.0, 0.92);
        fragColor = vec4(ionCol * a * 1.35, a);
        return;
    }

    // Wingtip aerodynamic condensation vortex ribbon & transonic Prandtl-Glauert vapor shimmer (aux > 1.5)
    if (aux > 1.5) {
        float shimmer = 0.82 + 0.18 * sin(tNow * 22.0 - t * 28.0);
        float fade = smoothstep(0.0, 0.10, t) * pow(1.0 - t, 1.65) * edgeFade * shimmer;
        float alpha = fade * (0.12 + 0.20 * thr);
        vec3 vapCol = mix(vec3(0.76, 0.88, 1.05), vec3(0.95, 0.78, 0.98), clamp(u_exhaust_rgb.w * 0.45, 0.0, 0.55));
        fragColor = vec4(vapCol * alpha, alpha);
        return;
    }

    // Dual-Regime Standing Supersonic Prandtl-Meyer Mach Shock-Diamond Expansion Cones (M44)!
    vec3 exh = max(u_exhaust_rgb.xyz, vec3(0.35, 0.72, 2.2));
    float teb = (u_aircraft_idx == 8) ? clamp(u_sr71_thermal.y, 0.0, 1.0) : 0.0;
    float freq = (u_aircraft_idx == 8) ? (38.0 + 7.0 * thr) : (26.0 + 8.0 * thr);
    float expPow = (u_aircraft_idx == 8) ? 5.8 : 4.2;
    float diamonds = pow(max(0.0, 0.5 + 0.5 * sin(t * freq - 0.8)), expPow);
    float fineHarm = pow(max(0.0, 0.5 + 0.5 * sin(t * freq * 2.0 + 0.4)), 5.0) * 0.42;
    float flicker = 0.92 + 0.08 * sin(tNow * 58.0 - t * 24.0);
    float axialFade = smoothstep(0.0, 0.045, t) * pow(1.0 - t, 1.42);
    float isCore = step(0.5, aux);
    float diamGain = (u_gfx_pbr.w > 0.01) ? clamp(u_gfx_pbr.w, 0.80, 1.55) : 1.32;
    vec3 machDisk = vec3(2.85, 2.78, 3.35) * (0.36 + 1.95 * diamGain * (diamonds + fineHarm)) * (1.0 - t * 0.58);
    vec3 outerShear = exh * (0.68 + 1.22 * diamonds) + vec3(0.46, 0.24, 1.18) * (1.0 - isCore) * 0.42;
    vec3 col = mix(outerShear, exh * 0.58 + machDisk, isCore);
    if (teb > 0.02) {
        float tebMix = smoothstep(0.02, 0.42, teb);
        vec3 tebGreen = vec3(0.05, 4.95, 1.25) * (0.78 + 0.60 * isCore + 1.10 * diamonds);
        col = mix(col, tebGreen, tebMix);
    }
    float intensity = axialFade * edgeFade * (0.42 + 1.15 * thr) * flicker * (isCore > 0.5 ? 1.28 : 0.62);
    if (teb > 0.02) intensity *= (1.0 + 0.45 * smoothstep(0.02, 0.42, teb));
    fragColor = vec4(col * intensity, clamp(intensity, 0.0, 1.0));
}
"""

# Dedicated Ultra-Fast Photorealistic Earth / KEDW Edwards AFB / FL850 Stratosphere Shader!
# Compiled separately from the 4,666-line PLANETARY_FRAG_GLSL -> zero Intel Iris Xe register spill,
# 2x-3x higher FPS, real Mojave/San Gabriel mountain amphitheater, Edwards AFB hangars & ATC tower,
# fwidth() anti-aliased concrete runway + cast aircraft contact shadow, physical Rayleigh/Mie FL850
# curved horizon with daytime Yale BSC5 stars, and dual-lobe sunlit volumetric cumulus + cirrus!
EARTH_FLIGHT_FRAG_GLSL: str = """#version 330 core
in vec2 v_uv;
out vec4 fragColor;

uniform sampler2D u_terrain_tex; // CP/M TERRAIN.CSP (R=height, G=horizon shadow, B=AO, A=curvature)
uniform sampler2D u_cloud_tex;   // CP/M CLOUDS.CSP  (R=Worley cumulus, G=cyclone, B=wisp, A=front)
uniform sampler2D u_star_tex;    // Real Yale BSC5 3,060-star catalog + Galactic Plane Milky Way skybox
uniform int   u_cpm_ready;
uniform int   u_star_ready;

uniform vec2  u_res;
uniform float u_time;
uniform vec3  u_cam_pos;      // (x, alt_km, z)
uniform vec3  u_cam_angles;   // (pitch, roll, yaw)
uniform vec2  u_look_offset;  // (mouse_yaw, mouse_pitch)
uniform int   u_cam_mode;     // 0=cockpit/earth
uniform int   u_time_mode;    // 0=aurora_twilight, 1=golden, 2=noon, 3=night
uniform int   u_terrain_steps;
uniform int   u_cloud_steps;
uniform int   u_shadows;
uniform int   u_ao;
uniform vec4  u_telemetry;    // x=cpu(0..1), y=phi4(0..1), z=a_tau, w=gate(0/1/2)
uniform vec4  u_vtg_env;      // x=gpu_boost(0..1), y=srv_health(0..1), z=vpin(0..1), w=projector_online(0/1)
uniform int   u_vtg_focus_idx;
uniform vec4  u_kedw_state;   // x=rwy_cx_km, y=alt_agl_m, z=rwy_cz_km, w=active_0_or_1
uniform vec4  u_gfx_atmo;     // VTG v17.0: x=ozone_chappuis, y=crepuscular_shafts, z=wet_fresnel, w=cloud_powder

const float PI = 3.14159265359;
const float INV_TILE = 0.015625;
const float KEDW_PLAYA_Y = 0.70439; // 2,311 ft MSL

// VTG v17.0: Physical Stratospheric Ozone Chappuis Absorption Belt (550-650nm, M78)
vec3 evalOzoneChappuis(vec3 skyIn, float elev, float ozStrength) {
    // beta_O3 = (0.650, 1.881, 0.085) preferentially absorbs orange-green at low sun -> royal cobalt zenith!
    float airmass = 1.0 / max(0.14, elev + 0.14);
    vec3 tauO3 = vec3(0.065, 0.188, 0.0085) * min(airmass, 4.2) * clamp(ozStrength, 0.0, 1.0);
    return skyIn * exp(-tauO3 * 1.35);
}

// VTG v17.0: Volumetric Beer-Lambert Crepuscular Sun Shafts Grazing Mountain Peaks (M78)
vec3 evalCrepuscularShafts(vec3 rd, vec3 sunDir, vec3 sunCol, float shaftStrength) {
    float sd = max(dot(rd, sunDir), 0.0);
    float band = smoothstep(-0.04, 0.10, rd.y) * smoothstep(0.46, 0.08, rd.y);
    float ang = atan(rd.x - sunDir.x, max(0.02, rd.y + 0.08));
    float rays = pow(0.5 + 0.5 * sin(ang * 11.0 + 0.7), 3.0) * 0.65
               + pow(0.5 + 0.5 * cos(ang * 19.0 - 1.3), 4.0) * 0.35;
    return sunCol * pow(sd, 6.0) * band * rays * clamp(shaftStrength, 0.0, 1.0) * 0.28;
}

float ignNoise(vec2 xy) {
    return fract(52.9829189 * fract(dot(xy, vec2(0.06711056, 0.00583715))));
}

float hash13(vec3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

// Crisp screen-space derivative anti-aliased bands (NEVER call fwidth on fract()!)
float aaBand(float v, float halfW) {
    float fw = max(fwidth(v), 1e-4);
    return 1.0 - smoothstep(max(0.0, halfW - fw), halfW + fw, abs(v));
}

float aaPeriodicBand(float coord, float halfW) {
    float fw = max(fwidth(coord), 1e-4);
    // Fade seamlessly to mean coverage once pattern approaches Nyquist limit (ZERO moire/stripes!)
    float nyq = 1.0 - smoothstep(0.18, 0.48, fw);
    float d = abs(fract(coord) - 0.5);
    float b = 1.0 - smoothstep(max(0.0, halfW - fw), halfW + fw, d);
    return mix(clamp(halfW * 2.0, 0.0, 1.0), b, nyq);
}

// Fast 3-octave ridged mountain crag synthesis (sculpts razor-sharp Sierra/San Gabriel/Alpine arêtes!)
float ridgedCrags(vec2 p) {
    float a1 = 1.0 - abs(sin(p.x * 0.42 + cos(p.y * 0.37) * 1.35) * cos(p.y * 0.39 - sin(p.x * 0.33) * 1.15));
    float a2 = 1.0 - abs(sin(p.x * 0.95 - p.y * 0.78 + 1.4) * cos(p.y * 1.05 + p.x * 0.62));
    float a3 = 1.0 - abs(sin(p.x * 2.15 + p.y * 1.85) * cos(p.y * 2.35 - p.x * 1.55));
    return pow(clamp(a1, 0.0, 1.0), 1.65) * 0.58 + pow(clamp(a2, 0.0, 1.0), 1.8) * 0.28 + a3 * 0.14;
}

float kedwMojaveHeight(vec2 xz, float raw_r) {
    vec2 rel = xz - u_kedw_state.xz;
    float dKedw = length(rel);
    float playaFlat = 1.0 - smoothstep(4.2, 6.8, dKedw);
    // Dramatic San Gabriel & Tehachapi Mountain Amphitheater towering 1.6 - 3.3 km right around Rogers Dry Lakebed!
    float rimRise = smoothstep(4.6, 12.2, dKedw);
    float ang = atan(rel.y, rel.x);
    float massif = 0.58 + 0.42 * sin(ang * 3.0 + 1.15) * cos(ang * 2.0 - 0.65);
    float crag = ridgedCrags(rel * 0.55);
    float texMix = clamp(raw_r * 0.55 + crag * 0.85, 0.0, 1.35);
    float peaks = KEDW_PLAYA_Y + rimRise * (0.48 + texMix * 2.25 * (0.68 + 0.48 * massif));
    return mix(peaks, KEDW_PLAYA_Y, playaFlat);
}

float sampleTerrainFast(vec2 xz, float lod, bool kedwActive) {
    float r0 = textureLod(u_terrain_tex, xz * INV_TILE, lod).r;
    if (kedwActive) {
        float dK = length(xz - u_kedw_state.xz);
        float hK = kedwMojaveHeight(xz, r0);
        if (dK < 26.0) return hK;
        float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
        float corr = smoothstep(0.0, 1.0, clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0));
        float hAlp = -0.34 + corr * (r0 * 4.25 + ridgedCrags(xz * 0.36) * 1.15 + 0.10);
        return mix(hK, hAlp, smoothstep(26.0, 42.0, dK));
    }
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corr = smoothstep(0.0, 1.0, clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0));
    float crag = ridgedCrags(xz * 0.36);
    return -0.34 + corr * (r0 * 4.25 + crag * 1.15 + 0.10);
}

vec4 sampleTerrainData(vec2 xz, float lod, bool kedwActive) {
    vec4 t0 = textureLod(u_terrain_tex, xz * INV_TILE, lod);
    float hDet = textureLod(u_terrain_tex, xz * 0.0417 + vec2(0.37, 0.71), max(0.0, lod - 0.35)).r;
    float ridge = mix(t0.r, hDet, 0.22);
    if (kedwActive) {
        float dK = length(xz - u_kedw_state.xz);
        float hK = kedwMojaveHeight(xz, ridge);
        if (dK < 26.0) return vec4(hK, t0.g, t0.b, t0.a);
        float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
        float corr = smoothstep(0.0, 1.0, clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0));
        float hAlp = -0.34 + corr * (ridge * 4.25 + ridgedCrags(xz * 0.36) * 1.15 + 0.10);
        return vec4(mix(hK, hAlp, smoothstep(26.0, 42.0, dK)), t0.g, t0.b, t0.a);
    }
    float canyonX = sin(xz.y * 0.045) * 9.5 + cos(xz.y * 0.019) * 5.2;
    float corr = smoothstep(0.0, 1.0, clamp((abs(xz.x - canyonX) - 2.35) / 9.8, 0.0, 1.0));
    float crag = ridgedCrags(xz * 0.36);
    return vec4(-0.34 + corr * (ridge * 4.25 + crag * 1.15 + 0.10), t0.g, t0.b, t0.a);
}

vec3 terrainNormal(vec2 xz, float dist, bool kedwActive) {
    float eps = max(0.022, dist * 0.0020);
    float lod = clamp(log2(1.0 + dist * 0.055), 0.0, 3.0);
    float hL = sampleTerrainData(xz - vec2(eps, 0.0), lod, kedwActive).r;
    float hR = sampleTerrainData(xz + vec2(eps, 0.0), lod, kedwActive).r;
    float hD = sampleTerrainData(xz - vec2(0.0, eps), lod, kedwActive).r;
    float hU = sampleTerrainData(xz + vec2(0.0, eps), lod, kedwActive).r;
    return normalize(vec3(hL - hR, 2.0 * eps, hD - hU));
}

void getSunAndPalette(float altKm, out vec3 sunDir, out vec3 sunCol, out vec3 skyZenith, out vec3 skyHorizon, out float auroraStr) {
    float strat = smoothstep(7.0, 23.5, altKm);
    if (u_time_mode == 1) {
        // Golden Hour Bierstadt Photographic Baseline: royal cobalt zenith, warm amber-gold raking sun, zero muddy tan!
        sunDir = normalize(vec3(0.58, 0.17, 0.80));
        sunCol = vec3(2.65, 1.62, 0.88);
        skyZenith = vec3(0.018, 0.088, 0.340);
        skyHorizon = vec3(1.12, 0.58, 0.34);
        auroraStr = 0.05;
    } else if (u_time_mode == 2) {
        // Crisp High-Desert & Alpine Noon
        sunDir = normalize(vec3(0.42, 0.64, 0.64));
        sunCol = vec3(2.22, 2.08, 1.92);
        skyZenith = vec3(0.038, 0.210, 0.620);
        skyHorizon = vec3(0.56, 0.82, 0.99);
        auroraStr = 0.02;
    } else if (u_time_mode == 3) {
        // Starlight Night (illuminated KEDW airfield + vivid stars & aurora)
        sunDir = normalize(vec3(-0.62, 0.06, 0.78));
        sunCol = vec3(0.56, 0.76, 1.28);
        skyZenith = vec3(0.005, 0.011, 0.032);
        skyHorizon = vec3(0.030, 0.088, 0.185);
        auroraStr = 1.45;
    } else {
        // Aurora Twilight (crisp royal twilight + rose-gold rim + vibrant emerald-cyan aurora)
        sunDir = normalize(vec3(0.48, 0.13, 0.87));
        sunCol = vec3(2.05, 1.26, 0.88);
        skyZenith = vec3(0.016, 0.048, 0.138);
        skyHorizon = vec3(0.24, 0.48, 0.72);
        auroraStr = 1.05;
    }
    // Altitude-coupled stratosphere (FL850 / 25.9 km): zenith darkens into true velvet edge-of-space!
    skyZenith = mix(skyZenith, vec3(0.0015, 0.0040, 0.0145), strat);
    skyHorizon = mix(skyHorizon, vec3(0.22, 0.64, 1.12), strat * 0.78);
    sunCol = mix(sunCol, vec3(2.55, 2.48, 2.42), strat * 0.70);
    auroraStr *= (0.76 + 0.54 * u_telemetry.y + 0.16 * u_vtg_env.x);
}

vec3 renderStars(vec3 rd) {
    if (u_star_ready > 0) {
        vec2 suv = vec2(atan(rd.x, rd.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(rd.y, -1.0, 1.0)) / PI);
        vec4 sTex = textureLod(u_star_tex, suv, 0.0);
        vec3 sCol = pow(sTex.rgb, vec3(1.55)) * 3.65;
        vec2 mwUv = vec2(suv.x * 5.0, suv.y * 2.8);
        float dust = textureLod(u_cloud_tex, mwUv, 1.0).g;
        vec3 mwFine = vec3(0.024, 0.042, 0.082) * sTex.a * (0.35 + 0.80 * smoothstep(0.28, 0.82, dust));
        return sCol + mwFine;
    }
    vec3 p = rd * 230.0;
    vec3 ip = floor(p);
    vec3 fp = fract(p) - 0.5;
    float h = hash13(ip);
    float star = 0.0;
    if (h > 0.982) {
        float d = length(fp);
        star = smoothstep(0.30, 0.02, d) * pow((h - 0.982) / 0.018, 2.0) * 2.6;
    }
    return star * mix(vec3(0.75, 0.90, 1.0), vec3(1.0, 0.88, 0.70), fract(h * 73.1));
}

vec3 renderAurora(vec3 rd, float strength) {
    if (rd.y <= 0.035 || strength <= 0.02) return vec3(0.0);
    vec3 acc = vec3(0.0);
    for (int i = 0; i < 5; ++i) {
        float fi = float(i);
        float h = 1.65 + fi * 0.58;
        vec2 uv = rd.xz * (h / (rd.y + 0.12));
        float wave = sin(uv.x * 0.46 + u_time * 0.12 + fi * 0.72) * 1.4
                   + cos(uv.y * 0.33 - u_time * 0.09) * 0.9;
        float curtain = exp(-abs(uv.y * 0.31 + wave * 0.35 - 1.12) * 3.7);
        float texMod = textureLod(u_cloud_tex, uv * 0.085 + vec2(u_time * 0.008, 0.0), 0.5).g;
        float rays = pow(0.5 + 0.5 * sin(uv.x * 6.8 + texMod * 5.2), 3.0);
        float vertFade = smoothstep(0.035, 0.24, rd.y) * smoothstep(0.86, 0.28, rd.y);
        float tCol = fi / 4.0;
        vec3 col = mix(mix(vec3(0.14, 0.94, 0.76), vec3(0.20, 0.74, 0.99), tCol), vec3(0.68, 0.50, 0.99), smoothstep(0.35, 0.85, tCol));
        acc += col * curtain * (0.28 + 0.72 * rays) * vertFade * (0.26 / (1.0 + fi * 0.18));
    }
    return acc * strength;
}

vec3 renderSky(vec3 rd, float altKm, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float strat = smoothstep(7.0, 23.5, altKm);
    float horizonDip = -0.055 * sqrt(max(0.0, altKm) / 25.9);
    float elev = clamp((rd.y - horizonDip) / (1.0 - horizonDip), 0.0, 1.0);
    // Physical Rayleigh zenith falloff + Stratospheric Ozone Chappuis Belt + Electric-Sapphire FL850 limb!
    float ozStr = (u_gfx_atmo.x > 0.01) ? clamp(u_gfx_atmo.x, 0.35, 1.0) : 0.86;
    float shStr = (u_gfx_atmo.y > 0.01) ? clamp(u_gfx_atmo.y, 0.25, 1.0) : 0.76;
    vec3 sky = mix(horizon, zenith, pow(elev, mix(0.44, 0.26, strat)));
    sky = evalOzoneChappuis(sky, elev, ozStr * (1.0 - 0.65 * strat));
    float limb = exp(-abs(rd.y - horizonDip) * mix(11.0, 38.0, strat));
    vec3 limbCol = mix(horizon * 0.45, vec3(0.32, 0.78, 1.45), strat);
    sky += limbCol * limb * mix(0.22, 0.95, strat);

    // Dual-lobe Mie solar scattering halo + incandescent solar disk + Beer-Lambert crepuscular shafts
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 7.0) * mix(0.32, 0.12, strat);
    sky += sunCol * pow(sunDot, 85.0) * 1.35;
    sky += sunCol * smoothstep(0.9988, 0.9997, sunDot) * 6.5;
    sky += evalCrepuscularShafts(rd, sunDir, sunCol, shStr * (1.0 - strat));

    // Daytime stratospheric stars appear vividly overhead as you climb toward FL850!
    float baseStar = (u_time_mode == 2 ? 0.0 : (u_time_mode == 3 ? 1.0 : (u_time_mode == 1 ? 0.12 : 0.48)));
    float starVis = smoothstep(0.02, 0.36, rd.y - horizonDip) * max(baseStar, strat * 0.96);
    if (starVis > 0.01) {
        sky += renderStars(rd) * starVis;
    }
    if (auroraStr > 0.03) {
        sky += renderAurora(rd, auroraStr * (1.0 - 0.35 * strat));
    }
    return sky;
}

vec3 renderSkyFast(vec3 rd, float altKm, vec3 sunDir, vec3 sunCol, vec3 zenith, vec3 horizon, float auroraStr) {
    float strat = smoothstep(7.0, 23.5, altKm);
    float elev = clamp(rd.y, 0.0, 1.0);
    vec3 sky = mix(horizon, zenith, pow(elev, mix(0.48, 0.28, strat)));
    float sunDot = max(dot(rd, sunDir), 0.0);
    sky += sunCol * pow(sunDot, 10.0) * 0.34 + sunCol * pow(sunDot, 110.0) * 1.45;
    float aurGlow = smoothstep(0.04, 0.30, rd.y) * smoothstep(0.82, 0.28, rd.y);
    sky += vec3(0.16, 0.84, 0.86) * aurGlow * auroraStr * 0.22;
    return sky;
}

// Dual-lobe Henyey-Greenstein phase (bright silver lining + warm backscatter)
float hgPhase(float cosT, float g) {
    float g2 = g * g;
    return (1.0 - g2) / (4.0 * PI * pow(max(0.01, 1.0 + g2 - 2.0 * g * cosT), 1.5));
}

float sampleCloudDensity(vec3 pos) {
    float hNorm = clamp((pos.y - 3.6) / 3.8, 0.0, 1.0);
    float heightProfile = smoothstep(0.0, 0.24, hNorm) * smoothstep(1.0, 0.34, hNorm);
    if (heightProfile <= 0.002) return 0.0;
    vec2 wind = vec2(u_time * 0.0038, u_time * 0.0018);
    vec4 cBase = textureLod(u_cloud_tex, pos.xz * 0.016 + wind + vec2(hNorm * 0.055, -hNorm * 0.035), 0.6);
    float detail = textureLod(u_cloud_tex, pos.xz * 0.052 - wind * 1.4, 0.8).b;
    float coverage = 0.44 + 0.10 * clamp(u_telemetry.x, 0.0, 1.0);
    float shape = mix(cBase.r, cBase.a, 0.35) - (1.0 - detail) * 0.18;
    return smoothstep(1.0 - coverage, 0.86, shape) * heightProfile * 0.96;
}

// Volumetric Sunlit Cumulus Deck + Crisp High-Altitude 11.5 km Cirrus Veil!
vec4 raymarchClouds(vec3 ro, vec3 rd, float tLimit, vec3 sunDir, vec3 sunCol, vec3 skyZenith, vec3 skyHorizon) {
    if (u_cloud_steps <= 0) return vec4(0.0);
    float cosTheta = dot(rd, sunDir);
    float phase = mix(hgPhase(cosTheta, -0.24), hgPhase(cosTheta, 0.76), 0.68) * 3.1;

    // 1. High-altitude 11.5 km windswept sunlit cirrus veil (single fast analytical tap!)
    vec4 cirrus = vec4(0.0);
    if (abs(rd.y) > 0.018) {
        float tc = (11.5 - ro.y) / rd.y;
        if (tc > 0.5 && tc < min(tLimit, 155.0)) {
            vec3 cp = ro + rd * tc;
            vec2 cuv = cp.xz * 0.0075 + vec2(u_time * 0.0022, -u_time * 0.0011);
            float w1 = textureLod(u_cloud_tex, cuv, 0.8).b;
            float w2 = textureLod(u_cloud_tex, cuv * 2.4 + vec2(w1 * 0.35, -w1 * 0.25), 1.0).g;
            float cd = smoothstep(0.56, 0.92, w1 * 0.62 + w2 * 0.38) * exp(-tc * 0.010) * smoothstep(0.018, 0.14, abs(rd.y));
            vec3 cCol = sunCol * (0.46 + 0.42 * clamp(phase, 0.2, 2.2)) + mix(skyHorizon, skyZenith, 0.45) * 0.55;
            cirrus = vec4(cCol * cd * 0.52, cd * 0.52);
        }
    }

    // 2. Volumetric 3.6 - 7.4 km Cumulus Deck
    float t0, t1;
    if (abs(rd.y) < 1e-4) {
        if (ro.y < 3.6 || ro.y > 7.4) return cirrus;
        t0 = 0.6;
        t1 = min(tLimit, 46.0);
    } else {
        float ta = (3.6 - ro.y) / rd.y;
        float tb = (7.4 - ro.y) / rd.y;
        t0 = max(0.35, min(ta, tb));
        t1 = min(tLimit, max(ta, tb));
    }
    if (t1 <= t0 || t0 > 135.0) return cirrus;

    // Distant horizon or FL850 high-altitude sunlit cloud sea (crisp two-tap sunlit stratocumulus!)
    if (t0 > 42.0 || (t1 - t0) > 50.0) {
        float tMid = (5.4 - ro.y) / max(0.025, abs(rd.y));
        if (tMid <= 0.0 || tMid >= tLimit) return cirrus;
        vec3 hp = ro + rd * min(tMid, 130.0);
        vec2 wind = vec2(u_time * 0.0038, u_time * 0.0018);
        vec4 cH = textureLod(u_cloud_tex, hp.xz * 0.013 + wind, 0.9);
        vec4 cSh = textureLod(u_cloud_tex, (hp.xz + sunDir.xz * 1.8) * 0.013 + wind, 1.1);
        float dens = smoothstep(0.42, 0.80, mix(cH.r, cH.g, 0.42)) * smoothstep(0.02, 0.16, abs(rd.y));
        float selfLit = clamp(1.0 - smoothstep(0.44, 0.82, cSh.r) * 0.68, 0.24, 1.0);
        float distFade = exp(-min(tMid, 130.0) * 0.0085);
        vec3 cCol = sunCol * selfLit * (0.65 + 0.35 * clamp(phase, 0.3, 2.0)) + mix(skyHorizon, skyZenith, 0.50) * 0.42;
        vec4 farC = vec4(cCol * dens * distFade * 0.82, dens * distFade * 0.82);
        return vec4(cirrus.rgb + (1.0 - cirrus.a) * farC.rgb, clamp(cirrus.a + (1.0 - cirrus.a) * farC.a, 0.0, 1.0));
    }

    t1 = min(t1, t0 + 34.0);
    int steps = min(20, u_cloud_steps);
    float dt = (t1 - t0) / float(max(1, steps));
    float t = t0 + dt * ignNoise(gl_FragCoord.xy);
    vec3 lightAcc = vec3(0.0);
    float trans = 1.0;

    for (int i = 0; i < 20; ++i) {
        if (i >= steps || trans < 0.04) break;
        vec3 pos = ro + rd * t;
        float dens = sampleCloudDensity(pos);
        if (dens > 0.005) {
            float sunDens = sampleCloudDensity(pos + sunDir * 1.45);
            float beer = exp(-sunDens * 2.65);
            float powderGain = (u_gfx_atmo.w > 0.01) ? clamp(u_gfx_atmo.w, 0.75, 1.55) : 1.28;
            float powder = 2.0 * beer * (1.0 - exp(-dens * 3.8 * powderGain));
            float hFrac = clamp((pos.y - 3.6) / 3.8, 0.0, 1.0);
            vec3 sunLight = sunCol * mix(beer * 0.85, powder * 1.45, 0.56) * clamp(phase, 0.35, 2.4);
            // Warm cream-gold tops + cool deep atmospheric slate-indigo undersides!
            vec3 amb = mix(skyZenith * 1.45 + vec3(0.05, 0.07, 0.14), mix(skyHorizon, vec3(0.95, 0.94, 0.96), 0.48), hFrac);
            float alpha = 1.0 - exp(-dens * dt * 0.92);
            lightAcc += trans * (sunLight + amb * 0.62) * alpha;
            trans *= (1.0 - alpha);
        }
        t += dt;
    }
    float horizonFade = exp(-t0 * 0.011);
    vec4 vol = vec4(lightAcc * horizonFade, (1.0 - trans) * horizonFade);
    // Composite cirrus behind/above cumulus depending on camera altitude
    if (ro.y > 9.0) {
        return vec4(cirrus.rgb + (1.0 - cirrus.a) * vol.rgb, clamp(cirrus.a + (1.0 - cirrus.a) * vol.a, 0.0, 1.0));
    }
    return vec4(vol.rgb + (1.0 - vol.a) * cirrus.rgb, clamp(vol.a + (1.0 - vol.a) * cirrus.a, 0.0, 1.0));
}

// Analytic Ray-AABB Intersection for Edwards AFB Hangar 1600, NASA Armstrong Hangar 4802 & ATC Tower!
bool hitBoxLocal(vec3 roL, vec3 rdL, vec3 bMin, vec3 bMax, inout float bestT, out vec3 outN) {
    vec3 invD = 1.0 / mix(rdL, vec3(1e-6), lessThan(abs(rdL), vec3(1e-6)));
    vec3 t0 = (bMin - roL) * invD;
    vec3 t1 = (bMax - roL) * invD;
    vec3 tsm = min(t0, t1);
    vec3 tbg = max(t0, t1);
    float tN = max(max(tsm.x, tsm.y), tsm.z);
    float tF = min(min(tbg.x, tbg.y), tbg.z);
    if (tF >= max(tN, 0.0005) && tN < bestT) {
        bestT = tN;
        vec3 p = roL + rdL * tN;
        vec3 c = 0.5 * (bMin + bMax);
        vec3 hs = 0.5 * (bMax - bMin);
        vec3 d = (p - c) / max(hs, vec3(1e-5));
        vec3 ad = abs(d);
        if (ad.x >= ad.y && ad.x >= ad.z) outN = vec3(sign(d.x), 0.0, 0.0);
        else if (ad.y >= ad.x && ad.y >= ad.z) outN = vec3(0.0, sign(d.y), 0.0);
        else outN = vec3(0.0, 0.0, sign(d.z));
        return true;
    }
    return false;
}

bool hitSphereLocal(vec3 roL, vec3 rdL, vec3 ctr, float rad, inout float bestT, out vec3 outN) {
    vec3 oc = roL - ctr;
    float b = dot(oc, rdL);
    float c = dot(oc, oc) - rad * rad;
    float disc = b * b - c;
    if (disc > 0.0) {
        float t = -b - sqrt(disc);
        if (t > 0.0005 && t < bestT) {
            bestT = t;
            outN = normalize((roL + rdL * t) - ctr);
            return true;
        }
    }
    return false;
}

vec3 renderTelemetryGates(vec3 ro, vec3 rd, float maxT, bool kedwActive) {
    if (kedwActive && ro.y < 1.35) return vec3(0.0); // Keep Edwards AFB airfield pure & photorealistic!
    vec3 glow = vec3(0.0);
    vec3 gateCol = vec3(0.18, 0.88, 0.84);
    if (u_telemetry.w > 1.5 || u_vtg_env.y < 0.70) gateCol = vec3(0.98, 0.44, 0.52);
    else if (u_telemetry.w > 0.5 || u_vtg_env.y < 0.99) gateCol = vec3(0.98, 0.76, 0.28);
    float zBase = floor(ro.z / 22.0) * 22.0;
    for (int i = 1; i <= 2; ++i) {
        float gz = zBase + float(i) * 22.0;
        if (abs(rd.z) < 1e-4) continue;
        float t = (gz - ro.z) / rd.z;
        if (t <= 0.6 || t >= maxT) continue;
        vec3 hit = ro + rd * t;
        float cx = sin(gz * 0.045) * 9.5 + cos(gz * 0.019) * 5.2;
        float cy = max(0.0, sampleTerrainFast(vec2(cx, gz), 1.0, kedwActive)) + 1.55;
        vec2 d = hit.xy - vec2(cx, cy);
        float ringDist = abs(length(d) - 1.65);
        float ring = exp(-ringDist * 14.5) * 0.72 + exp(-ringDist * 3.5) * 0.12;
        float seg = smoothstep(0.15, 0.55, abs(sin(atan(d.y, d.x) * 6.0 + u_time * 1.4)));
        glow += gateCol * ring * (0.48 + 0.52 * seg) * exp(-t * 0.024);
    }
    return glow;
}

void main() {
    vec2 p = (v_uv * 2.0 - 1.0);
    p.x *= u_res.x / max(1.0, u_res.y);

    float pitch = clamp(u_cam_angles.x + u_look_offset.y, -1.25, 1.25);
    float roll  = u_cam_angles.y;
    float yaw   = u_cam_angles.z + u_look_offset.x;

    vec3 fwd = normalize(vec3(sin(yaw) * cos(pitch), sin(pitch), cos(yaw) * cos(pitch)));
    vec3 right0 = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
    vec3 up0 = cross(fwd, right0);
    float cr = cos(roll), sr = sin(roll);
    vec3 right = right0 * cr + up0 * sr;
    vec3 up    = -right0 * sr + up0 * cr;

    vec3 rd = normalize(fwd * 1.48 + right * p.x + up * p.y);
    vec3 ro = u_cam_pos;
    bool kedwActive = (u_kedw_state.w > 0.5);
    if (kedwActive) ro.y = max(ro.y, KEDW_PLAYA_Y + 0.0004);
    float altKm = max(0.0, ro.y);
    float strat = smoothstep(7.0, 23.5, altKm);

    vec3 sunDir, sunCol, skyZenith, skyHorizon;
    float auroraStr;
    getSunAndPalette(altKm, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);
    vec3 skyCol = renderSky(rd, altKm, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);

    // 1-Tap Hardware-Texture Cone-Accelerated Terrain Raymarch (extended horizon at FL850!)
    float maxDist = mix(132.0, 210.0, strat);
    float t = kedwActive ? 0.0008 : 0.08;
    float prevT = kedwActive ? 0.0004 : t;
    bool hitTerrain = false;
    int maxSteps = min(96, max(44, u_terrain_steps));

    // Exact analytic playa plane intersection inside Rogers Dry Lakebed (< 4.2 km radius)
    if (kedwActive && rd.y < -1e-5 && ro.y > KEDW_PLAYA_Y) {
        float tPlaya = (KEDW_PLAYA_Y - ro.y) / rd.y;
        if (tPlaya > 0.0004 && tPlaya < maxDist && length(ro.xz + rd.xz * tPlaya - u_kedw_state.xz) < 4.25) {
            t = tPlaya;
            hitTerrain = true;
        }
    }

    // Analytic Basin-Edge Jump: horizon/upward rays inside the flat 4.2 km playa jump straight to the
    // San Gabriel & Tehachapi mountain rim in 1 cycle -> zero wasted steps + towering 3D peaks!
    if (kedwActive && !hitTerrain) {
        vec2 relRo = ro.xz - u_kedw_state.xz;
        if (length(relRo) < 4.22 && ro.y < 1.35) {
            vec2 rdXZ = rd.xz;
            float aB = dot(rdXZ, rdXZ);
            if (aB > 1e-6) {
                float bB = dot(relRo, rdXZ);
                float cB = dot(relRo, relRo) - 4.18 * 4.18;
                float discB = bB * bB - aB * cB;
                if (discB > 0.0) {
                    float tEdge = (-bB + sqrt(discB)) / aB;
                    if (tEdge > 0.05 && tEdge < maxDist) {
                        t = tEdge;
                        prevT = tEdge;
                    }
                }
            }
        }
    }

    if (!hitTerrain) {
        for (int i = 0; i < 96; ++i) {
            if (i >= maxSteps || t > maxDist) break;
            vec3 pos = ro + rd * t;
            if (pos.y > 5.4 && rd.y > 0.0) break;
            float lod = clamp(log2(1.0 + t * 0.08), 0.0, 4.0);
            float h = sampleTerrainFast(pos.xz, lod, kedwActive);
            float diff = pos.y - h;
            if (diff < 0.0032 * t) {
                float lo = prevT;
                float hi = t;
                for (int b = 0; b < 4; ++b) {
                    float mid = 0.5 * (lo + hi);
                    vec3 mp = ro + rd * mid;
                    if (mp.y - sampleTerrainData(mp.xz, 0.0, kedwActive).r < 0.0) hi = mid;
                    else lo = mid;
                }
                t = 0.5 * (lo + hi);
                hitTerrain = true;
                break;
            }
            prevT = t;
            float stepScale = (pos.y < 0.85) ? 0.42 : 0.54;
            t += max(0.045, diff * stepScale + t * 0.011);
        }
    }

    // Analytical Fjord / Ocean Water Plane at y = 0.0 (outside Mojave high-desert basin)
    float tWater = 1e9;
    bool hitWater = false;
    if (rd.y < -1e-4 && ro.y > 0.0) {
        float tw = -ro.y / rd.y;
        if (tw > 0.05 && tw < maxDist && (!hitTerrain || tw < t)) {
            vec2 w_xz = ro.xz + rd.xz * tw;
            if (!(kedwActive && length(w_xz - u_kedw_state.xz) < 30.0)) {
                tWater = tw;
                hitWater = true;
            }
        }
    }

    // Real 3D Edwards AFB Architectural Landmarks (Skunk Works Hangar 1600, NASA Armstrong 4802, ATC Tower, Radar Dome!)
    bool hitBldg = false;
    float bldgT = hitTerrain ? t : (hitWater ? tWater : maxDist);
    vec3 bldgN_world = vec3(0.0, 1.0, 0.0);
    int bldgKind = 0; // 1=Skunk Works Hangar, 2=NASA Hangar, 3=ATC Shaft, 4=ATC Glass Cab, 5=Radar Dome
    vec3 bldgHitLocal = vec3(0.0);
    vec2 rwDir  = vec2(-0.8290376, -0.5591929); // KEDW 22L true 236 deg
    vec2 rwPerp = vec2( 0.5591929, -0.8290376);
    if (kedwActive && length(ro.xz - u_kedw_state.xz) < 12.0 && ro.y < 3.5) {
        vec2 roRel = ro.xz - u_kedw_state.xz;
        vec3 roL = vec3(dot(roRel, rwDir), ro.y - KEDW_PLAYA_Y, dot(roRel, rwPerp));
        vec3 rdL = vec3(dot(rd.xz, rwDir), rd.y, dot(rd.xz, rwPerp));
        vec3 nTmp;
        // 1. Skunk Works Hangar 1600 (along -0.36 km, across +0.21 km)
        if (hitBoxLocal(roL, rdL, vec3(-0.44, 0.0, 0.175), vec3(-0.28, 0.024, 0.255), bldgT, nTmp)) {
            hitBldg = true; bldgKind = 1; bldgHitLocal = roL + rdL * bldgT;
            bldgN_world = normalize(vec3(rwDir.x * nTmp.x + rwPerp.x * nTmp.z, nTmp.y, rwDir.y * nTmp.x + rwPerp.y * nTmp.z));
        }
        // 2. NASA Armstrong Flight Research Center Hangar 4802 (along +0.28 km, across +0.22 km)
        if (hitBoxLocal(roL, rdL, vec3(0.18, 0.0, 0.180), vec3(0.38, 0.027, 0.270), bldgT, nTmp)) {
            hitBldg = true; bldgKind = 2; bldgHitLocal = roL + rdL * bldgT;
            bldgN_world = normalize(vec3(rwDir.x * nTmp.x + rwPerp.x * nTmp.z, nTmp.y, rwDir.y * nTmp.x + rwPerp.y * nTmp.z));
        }
        // 3. Edwards Air Traffic Control Tower Shaft + Flared Glass Observation Cab (along -0.04 km, across +0.175 km)
        if (hitBoxLocal(roL, rdL, vec3(-0.052, 0.0, 0.168), vec3(-0.036, 0.038, 0.184), bldgT, nTmp)) {
            hitBldg = true; bldgKind = 3; bldgHitLocal = roL + rdL * bldgT;
            bldgN_world = normalize(vec3(rwDir.x * nTmp.x + rwPerp.x * nTmp.z, nTmp.y, rwDir.y * nTmp.x + rwPerp.y * nTmp.z));
        }
        if (hitBoxLocal(roL, rdL, vec3(-0.058, 0.038, 0.162), vec3(-0.030, 0.048, 0.190), bldgT, nTmp)) {
            hitBldg = true; bldgKind = 4; bldgHitLocal = roL + rdL * bldgT;
            bldgN_world = normalize(vec3(rwDir.x * nTmp.x + rwPerp.x * nTmp.z, nTmp.y, rwDir.y * nTmp.x + rwPerp.y * nTmp.z));
        }
        // 4. Birk Flight Test Geodesic Radar Dome (along +0.58 km, across +0.185 km)
        if (hitSphereLocal(roL, rdL, vec3(0.58, 0.016, 0.185), 0.018, bldgT, nTmp)) {
            hitBldg = true; bldgKind = 5; bldgHitLocal = roL + rdL * bldgT;
            bldgN_world = normalize(vec3(rwDir.x * nTmp.x + rwPerp.x * nTmp.z, nTmp.y, rwDir.y * nTmp.x + rwPerp.y * nTmp.z));
        }
    }

    vec3 col = skyCol;
    float sceneT = maxDist;

    if (hitBldg) {
        sceneT = bldgT;
        float ndl = max(dot(bldgN_world, sunDir), 0.0);
        vec3 H = normalize(sunDir - rd);
        float ndh = max(dot(bldgN_world, H), 0.0);
        vec3 alb = vec3(0.68, 0.67, 0.64);
        vec3 emitB = vec3(0.0);
        float specS = 0.25;
        if (bldgKind == 1) {
            // Skunk Works dark brushed-slate hangar + glowing warm bay apron strip
            float rib = 0.90 + 0.10 * sin(bldgHitLocal.x * 420.0);
            alb = vec3(0.16, 0.18, 0.22) * rib;
            float bayGlow = smoothstep(0.008, 0.001, abs(bldgHitLocal.y - 0.006)) * step(bldgHitLocal.z, 0.180);
            emitB += vec3(1.65, 1.18, 0.62) * bayGlow * 0.95;
            specS = 0.42;
        } else if (bldgKind == 2) {
            // NASA Armstrong crisp aerospace white hangar with cobalt accent stripe!
            float stripe = smoothstep(0.0025, 0.0005, abs(bldgHitLocal.y - 0.021));
            alb = mix(vec3(0.76, 0.77, 0.79), vec3(0.10, 0.30, 0.72), stripe);
            float doorGlow = smoothstep(0.007, 0.001, abs(bldgHitLocal.y - 0.005)) * step(bldgHitLocal.z, 0.185);
            emitB += vec3(1.45, 1.25, 0.88) * doorGlow * 0.85;
        } else if (bldgKind == 4) {
            // Edwards ATC illuminated dark-tinted glass cab + rotating beacon!
            alb = vec3(0.08, 0.14, 0.20);
            specS = 1.65;
            float winBand = smoothstep(0.002, 0.0005, abs(bldgHitLocal.y - 0.043));
            emitB += vec3(1.35, 0.96, 0.46) * (0.45 + 0.55 * winBand);
        } else if (bldgKind == 5) {
            // Geodesic white radar dome
            alb = vec3(0.86, 0.87, 0.89);
            specS = 0.35;
        }
        vec3 amb = mix(skyHorizon * 0.34, skyZenith * 1.35, 0.5 + 0.5 * bldgN_world.y);
        col = alb * (sunCol * ndl + amb) + sunCol * pow(ndh, 48.0) * specS + emitB;
        float fog = 1.0 - exp(-bldgT * 0.011);
        col = mix(col, mix(skyHorizon, skyZenith, 0.26), clamp(fog, 0.0, 0.94));
    } else if (hitWater) {
        sceneT = tWater;
        vec3 wp = ro + rd * tWater;
        float depth = max(0.0, -sampleTerrainFast(wp.xz, 0.5, kedwActive));
        vec2 wuv1 = wp.xz * 0.14 + vec2(u_time * 0.036, u_time * 0.019);
        vec2 wuv2 = wp.xz * 0.38 - vec2(u_time * 0.052, -u_time * 0.031);
        vec2 wuv3 = wp.xz * 1.05 + vec2(-u_time * 0.068, u_time * 0.044);
        vec3 c1 = textureLod(u_cloud_tex, wuv1, 0.4).rgb;
        vec3 c2 = textureLod(u_cloud_tex, wuv2, 0.4).rgb;
        vec3 c3 = textureLod(u_cloud_tex, wuv3, 0.4).rgb;
        float waveScale = 0.17 / (1.0 + tWater * 0.028);
        vec3 wN = normalize(vec3(
            ((c1.r - 0.5) + (c2.b - 0.5) * 0.62 + (c3.r - 0.5) * 0.28) * waveScale,
            1.0,
            ((c1.g - 0.5) - (c2.r - 0.5) * 0.62 + (c3.g - 0.5) * 0.28) * waveScale
        ));
        vec3 reflDir = reflect(rd, wN);
        reflDir.y = max(reflDir.y, 0.015);
        vec3 reflSky = renderSkyFast(reflDir, altKm, sunDir, sunCol, skyZenith, skyHorizon, auroraStr);
        float fresnel = 0.024 + 0.976 * pow(1.0 - max(dot(-rd, wN), 0.0), 5.0);
        vec3 waterBody = mix(vec3(0.024, 0.23, 0.33), vec3(0.005, 0.028, 0.088), smoothstep(0.0, 0.28, depth));
        float shoreBlend = smoothstep(0.0, 0.045, depth);
        float foam = smoothstep(0.034, 0.002, depth) * smoothstep(0.26, 0.78, c2.b) * 0.74;
        // Projected sunlit cloud shadow drifting across ocean water!
        float clShW = textureLod(u_cloud_tex, (wp.xz + sunDir.xz * 4.5) * 0.016 + vec2(u_time * 0.0038, u_time * 0.0018), 1.0).r;
        float waterSh = 1.0 - smoothstep(0.55, 0.85, clShW) * 0.48;
        vec3 H = normalize(sunDir - rd);
        float sunSpec = pow(max(dot(wN, H), 0.0), 320.0) * 6.4 + pow(max(dot(wN, H), 0.0), 36.0) * 0.32;
        col = mix(waterBody * (0.45 + 0.55 * waterSh), reflSky * 0.92, clamp(fresnel * 1.08, 0.0, 0.95));
        col += sunCol * sunSpec * shoreBlend * waterSh;
        col = mix(vec3(0.11, 0.19, 0.22), col, shoreBlend);
        col = mix(col, vec3(0.86, 0.95, 1.00), foam);
        float fog = 1.0 - exp(-tWater * mix(0.0125, 0.0052, strat));
        col = mix(col, mix(skyHorizon, skyZenith, 0.26), clamp(fog, 0.0, 0.95));
        col = mix(col, skyCol, smoothstep(maxDist * 0.66, maxDist * 0.98, tWater));
    } else if (hitTerrain) {
        sceneT = t;
        vec3 pos = ro + rd * t;
        vec4 tData = sampleTerrainData(pos.xz, clamp(log2(1.0 + t * 0.05), 0.0, 2.5), kedwActive);
        float dKedw = kedwActive ? length(pos.xz - u_kedw_state.xz) : 999.0;
        bool inPlayaCore = (kedwActive && dKedw < 4.25);
        vec3 N = inPlayaCore ? vec3(0.0, 1.0, 0.0) : terrainNormal(pos.xz, t, kedwActive);
        float slope = 1.0 - clamp(N.y, 0.0, 1.0);

        float micro = textureLod(u_cloud_tex, pos.xz * 0.26, 0.0).b;
        float fineGrain = textureLod(u_cloud_tex, pos.xz * 4.5, 0.0).r;
        float cragTex = ridgedCrags(pos.xz * 1.45);
        float strata = sin(pos.y * 22.0 + micro * 3.6 + cragTex * 1.8) * 0.5 + 0.5;
        vec3 rockDark = vec3(0.068, 0.088, 0.135);
        vec3 rockGranite = vec3(0.28, 0.31, 0.36);
        vec3 rock = mix(rockDark, rockGranite, strata * 0.55 + cragTex * 0.30 + micro * 0.15);
        vec3 pineForest = mix(vec3(0.028, 0.118, 0.072), vec3(0.078, 0.185, 0.112), micro * 0.65 + fineGrain * 0.35);
        vec3 snow = vec3(0.95, 0.98, 1.00);

        float vegMask = smoothstep(1.38, 0.15, pos.y) * smoothstep(0.38, 0.08, slope);
        float snowLine = (kedwActive && dKedw < 26.0)
                       ? (2.25 + 0.20 * sin(pos.x * 0.14) + slope * 1.05)
                       : (0.94 + 0.30 * sin(pos.x * 0.08 + pos.z * 0.06) + slope * 1.32);
        float snowMask = inPlayaCore ? 0.0 : smoothstep(snowLine - 0.16, snowLine + 0.22, pos.y + (tData.a - 0.5) * 0.38 + cragTex * 0.22);

        vec3 albedo = mix(rock, pineForest, vegMask);
        albedo = mix(albedo, snow, snowMask);
        vec3 rwLightEmit = vec3(0.0);
        float surfSpec = snowMask * 0.58;
        float specExp = 52.0;
        float aircraftShadow = 1.0;

        if (kedwActive && dKedw < 28.0) {
            // Edwards AFB (KEDW) Rogers Dry Lakebed Playa + Sunlit San Gabriel & Tehachapi Mountains!
            float playaCrack = textureLod(u_cloud_tex, pos.xz * 1.65, 0.0).r;
            float duneRipple = sin(pos.x * 16.0 + pos.z * 10.0 + micro * 4.0) * 0.5 + 0.5;
            vec3 playaAlkali = mix(vec3(0.56, 0.46, 0.34), vec3(0.68, 0.58, 0.44), micro * 0.55 + playaCrack * 0.30 + duneRipple * 0.15);
            vec3 desertOchre = mix(vec3(0.34, 0.21, 0.13), vec3(0.56, 0.36, 0.23), strata * 0.58 + cragTex * 0.42);
            vec3 sierraGranite = mix(vec3(0.22, 0.21, 0.24), vec3(0.45, 0.38, 0.32), strata * 0.52 + cragTex * 0.48);
            float highRidge = smoothstep(1.30, 2.15, pos.y);
            vec3 mojaveRock = mix(desertOchre, sierraGranite, highRidge);
            float scrub = smoothstep(0.52, 0.85, fineGrain) * smoothstep(1.15, 0.72, pos.y) * smoothstep(4.0, 6.4, dKedw);
            mojaveRock = mix(mojaveRock, vec3(0.14, 0.19, 0.11), scrub * 0.44);
            float inPlaya = 1.0 - smoothstep(3.8, 6.2, dKedw);
            vec3 desertCol = mix(mojaveRock, playaAlkali, inPlaya);
            desertCol = mix(desertCol, snow, snowMask * 0.94);
            float blendOut = smoothstep(20.0, 28.0, dKedw);
            albedo = mix(desertCol, albedo, blendOut);

            // Runway-local coordinates (KEDW 22L/04R: 15,024 ft = 4.579 km x 300 ft = 0.0914 km)
            vec2 relRw = pos.xz - u_kedw_state.xz;
            float along = dot(relRw, rwDir);
            float across = dot(relRw, rwPerp);

            // Iconic Rogers Dry Lakebed painted desert Compass Rose (1.2 km diameter east of runway!)
            vec2 crP = relRw - vec2(1.45, -1.10);
            float crR = length(crP);
            if (crR < 0.68 && inPlaya > 0.3) {
                float ringOuter = aaBand(crR - 0.60, 0.012);
                float ringInner = aaBand(crR - 0.46, 0.008);
                float spokes = aaBand(sin(atan(crP.y, crP.x) * 8.0), 0.045) * step(0.12, crR) * step(crR, 0.60);
                float crMask = clamp(ringOuter + ringInner + spokes * 0.7, 0.0, 1.0) * inPlaya;
                albedo = mix(albedo, vec3(0.26, 0.22, 0.17), crMask * 0.72);
            }

            // Rogers Dry Lakebed Emergency Lakebed Runway 17/35
            float lake17 = aaBand(relRw.x - 1.15, 0.042) * step(abs(relRw.y), 3.4);
            albedo = mix(albedo, vec3(0.46, 0.39, 0.30), lake17 * inPlaya * 0.55);

            // Parallel Taxiway Alpha (across = +0.125 km) + 3 High-Speed Connectors + Hangar Apron!
            float onTaxiA = aaBand(across - 0.125, 0.016) * step(abs(along), 2.26);
            float onConn = (aaBand(along + 2.18, 0.018) + aaBand(along, 0.022) + aaBand(along - 2.18, 0.018))
                         * step(0.045, across) * step(across, 0.140);
            float onApron = step(-0.55, along) * step(along, 0.65) * step(0.138, across) * step(across, 0.295);
            float taxiMask = clamp(onTaxiA + onConn + onApron, 0.0, 1.0);
            if (taxiMask > 0.01) {
                vec3 asphalt = vec3(0.15, 0.155, 0.165) * (0.92 + 0.14 * fineGrain);
                float yellowCL = aaBand(across - 0.125, 0.0012) * step(abs(along), 2.24);
                asphalt = mix(asphalt, vec3(0.86, 0.66, 0.12), yellowCL * 0.90);
                albedo = mix(albedo, asphalt, taxiMask);
                surfSpec = mix(surfSpec, 0.28, taxiMask);
                specExp = mix(specExp, 36.0, taxiMask);
            }

            // KEDW 22L/04R Main Concrete Runway (ZERO fwidth(fract) aliasing, ZERO spiky dFdx artifacts!)
            float onShoulder = step(abs(along), 2.48) * step(abs(across), 0.064);
            float onRunway   = step(abs(along), 2.2895) * step(abs(across), 0.0457);
            if (onShoulder > 0.5) {
                vec3 shCol = vec3(0.14, 0.142, 0.148) * (0.92 + 0.12 * fineGrain);
                float chev = aaPeriodicBand((along + abs(across) * 1.4) * 6.5, 0.06) * step(0.048, abs(across));
                albedo = mix(shCol, vec3(0.76, 0.60, 0.16), chev * 0.55);
                surfSpec = 0.20;
            }
            if (onRunway > 0.5) {
                // Clean Nyquist-filtered Portland concrete expansion joints + warm aggregate weathering!
                float jointA = aaPeriodicBand(along * 48.0, 0.018);
                float jointC = aaPeriodicBand(across * 48.0, 0.018);
                float slabJoint = clamp(jointA + jointC, 0.0, 1.0);
                float slabVar = 0.955 + 0.045 * sin(floor(along * 48.0) * 12.7 + floor(across * 48.0) * 31.3);
                float skid = exp(-pow(across * 76.0, 2.0))
                           * smoothstep(1.32, 1.92, abs(along)) * smoothstep(2.22, 1.96, abs(along));
                float oilCenter = exp(-pow(across * 115.0, 2.0)) * 0.11;
                vec3 concrete = vec3(0.41, 0.39, 0.36) * slabVar * (0.92 + 0.14 * fineGrain)
                              * (1.0 - 0.44 * skid - oilCenter) * (1.0 - 0.18 * slabJoint);
                // Razor-crisp Nyquist-filtered white runway markings!
                float clDash = aaBand(across, 0.0010) * step(abs(along), 2.04) * aaPeriodicBand((along + 2.2895) * 16.4, 0.27);
                float edgeLine = aaBand(abs(across) - 0.0432, 0.0011) * step(abs(along), 2.275);
                float pianoKeys = step(2.12, abs(along)) * step(abs(along), 2.265) * step(abs(across), 0.039) * aaPeriodicBand(across * 145.0, 0.24);
                float aimBars = step(abs(abs(along) - 1.94), 0.028) * aaBand(abs(across) - 0.0155, 0.0046);
                float tdZone = step(abs(abs(along) - 1.72), 0.014) * aaBand(abs(across) - 0.0145, 0.0032);
                float paintMask = clamp(clDash + edgeLine + pianoKeys + aimBars + tdZone, 0.0, 1.0);
                albedo = mix(concrete, vec3(0.92, 0.91, 0.89) * (0.94 + 0.06 * fineGrain), paintMask * (1.0 - 0.28 * skid));
                // VTG v17.0: Wet-porosity tarmac micro-sheen (rho^1.6 darkening + dielectric Fresnel F0=0.020!)
                float wetSheen = (u_gfx_atmo.z > 0.01) ? clamp(u_gfx_atmo.z, 0.30, 1.0) : 0.82;
                float sheenPatch = smoothstep(0.38, 0.78, textureLod(u_cloud_tex, pos.xz * 1.15, 0.0).g) * wetSheen * (1.0 - paintMask * 0.65);
                albedo = mix(albedo, pow(max(albedo, vec3(0.01)), vec3(1.38)), sheenPatch * 0.42);
                surfSpec = mix(0.32 + 0.46 * sheenPatch, 0.16, paintMask) * (1.0 - 0.32 * skid);
                specExp = mix(64.0, 118.0, sheenPatch);
                // Gentle smooth concrete aggregate micro-tilt (strictly bounded < 0.025!)
                float gR = textureLod(u_cloud_tex, (pos.xz + vec2(0.002, 0.0)) * 4.5, 0.0).r;
                float gU = textureLod(u_cloud_tex, (pos.xz + vec2(0.0, 0.002)) * 4.5, 0.0).r;
                N = normalize(vec3((fineGrain - gR) * 0.06, 1.0, (fineGrain - gU) * 0.06));
            }

            // Real Dynamic Cast Delta-Wing Aircraft Contact Shadow on KEDW Runway / Playa!
            float aglKm = max(0.0, u_kedw_state.y * 0.001);
            if (aglKm < 0.095) {
                vec2 acPosXZ = ro.xz + vec2(sin(yaw), cos(yaw)) * 0.016 - sunDir.xz * (aglKm / max(0.18, sunDir.y));
                vec2 shRel = pos.xz - acPosXZ;
                float shFwd = dot(shRel, vec2(sin(yaw), cos(yaw)));
                float shSide = abs(dot(shRel, vec2(cos(yaw), -sin(yaw))));
                float blur = 0.0025 + aglKm * 0.16;
                // Sleek SR-71A double-delta shadow footprint (32.7m L x 16.9m span!)
                float halfW = mix(0.0016, 0.0092, smoothstep(-0.017, 0.011, shFwd)) * step(shFwd, 0.0165);
                float inBody = (1.0 - smoothstep(halfW - blur, halfW + blur, shSide))
                             * smoothstep(-0.018 - blur, -0.014 + blur, shFwd)
                             * (1.0 - smoothstep(0.013 - blur, 0.017 + blur, shFwd));
                float fadeH = 1.0 - smoothstep(0.005, 0.090, aglKm);
                aircraftShadow = 1.0 - inBody * fadeH * 0.72;
            }

            // Warm-white Runway Edge Lamps, Cobalt-Blue Taxiway Alpha Lights, Green/Red Threshold & 4-Box PAPI!
            float edgeDist = abs(abs(across) - 0.0472);
            if (abs(along) < 2.31 && edgeDist < 0.0032) {
                float spacing = abs(fract(along / 0.060 + 0.5) - 0.5) * 0.060;
                float ptGlow = exp(-(edgeDist * edgeDist + spacing * spacing) * 1200000.0);
                rwLightEmit += vec3(2.8, 2.25, 1.35) * ptGlow;
            }
            float taxiEdge = abs(abs(across - 0.125) - 0.018);
            if (abs(along) < 2.26 && taxiEdge < 0.0028) {
                float spT = abs(fract(along / 0.055 + 0.5) - 0.5) * 0.055;
                float ptB = exp(-(taxiEdge * taxiEdge + spT * spT) * 1400000.0);
                rwLightEmit += vec3(0.28, 0.82, 3.40) * ptB;
            }
            float threshDist = abs(abs(along) - 2.290);
            if (abs(across) < 0.048 && threshDist < 0.0030) {
                float ptT = exp(-(threshDist * threshDist + pow(abs(fract(across * 90.0) - 0.5) * 0.011, 2.0)) * 1100000.0);
                rwLightEmit += ((along > 0.0) ? vec3(2.8, 0.24, 0.20) : vec3(0.22, 2.8, 0.56)) * ptT;
            }
            // 4-Box PAPI Glideslope Indicator beside Runway 22L Aiming Point (2 Red / 2 White!)
            float papiA = abs(along - 1.94);
            if (papiA < 0.0035 && across < -0.052 && across > -0.074) {
                float pIdx = floor((-across - 0.052) / 0.0055);
                float pCell = abs(fract((-across - 0.052) / 0.0055) - 0.5) * 0.0055;
                float ptP = exp(-(papiA * papiA + pCell * pCell) * 950000.0);
                rwLightEmit += ((pIdx < 2.0) ? vec3(3.2, 0.22, 0.16) : vec3(2.8, 2.75, 2.60)) * ptP;
            }
        }

        // Pre-baked CP/M Shadow + Fast Long-Range Mountain Shadow + Projected Cloud Shadow + Cast Aircraft Shadow!
        float shadow = inPlayaCore ? 1.0 : mix(1.0, tData.g, 0.68);
        if (u_shadows > 0 && (!kedwActive || dKedw > 4.4)) {
            float st = 0.45;
            float res = 1.0;
            for (int si = 0; si < 5; ++si) {
                vec3 sp = pos + sunDir * st;
                float sh = sp.y - sampleTerrainFast(sp.xz, 1.5, kedwActive);
                res = min(res, 6.2 * sh / st);
                if (res < 0.08) break;
                st *= 1.95;
            }
            shadow *= clamp(res, 0.18, 1.0);
        }
        // Projected cloud shadow drifting across mountains & Mojave desert!
        float clShT = textureLod(u_cloud_tex, (pos.xz + sunDir.xz * 4.5) * 0.016 + vec2(u_time * 0.0038, u_time * 0.0018), 1.0).r;
        float cloudShadow = 1.0 - smoothstep(0.56, 0.86, clShT) * 0.44;
        shadow *= cloudShadow * aircraftShadow;

        float ao = (u_ao > 0 && !inPlayaCore) ? mix(0.46, 1.0, tData.b) : 1.0;
        float ndl = max(dot(N, sunDir), 0.0);
        float skyBounce = 0.40 + 0.60 * clamp(N.y, 0.0, 1.0);
        vec3 direct = sunCol * ndl * shadow;
        // Natural photographic steel-slate sky-hemisphere shadow fill (ZERO electric neon-blue snow shadows!)
        vec3 coolShadowFill = mix(vec3(0.14, 0.17, 0.24), skyZenith * 0.72 + skyHorizon * 0.24, 0.48);
        vec3 warmGroundFill = mix(vec3(0.16, 0.13, 0.11), skyHorizon * 0.28, 0.55);
        vec3 ambient = mix(warmGroundFill, coolShadowFill, skyBounce) * ao;
        vec3 H = normalize(sunDir - rd);
        float wetF = (u_gfx_atmo.z > 0.01) ? clamp(u_gfx_atmo.z, 0.30, 1.0) : 0.82;
        float fresG = 0.02 + 0.98 * pow(1.0 - max(dot(N, -rd), 0.0), 5.0);
        vec3 specGlow = sunCol * pow(max(dot(N, H), 0.0), specExp) * surfSpec * shadow
                      + mix(skyHorizon, skyZenith * 1.4, 0.25) * fresG * (inPlayaCore ? surfSpec * (0.45 + 0.35 * wetF) : 0.0);

        col = albedo * (direct + ambient) + specGlow + rwLightEmit;

        float fog = 1.0 - exp(-t * mix(kedwActive ? 0.0058 : 0.0095, 0.0040, strat));
        float valleyMist = inPlayaCore ? 0.0 : (exp(-max(0.0, pos.y - (kedwActive ? KEDW_PLAYA_Y : 0.0)) * 1.45) * (1.0 - exp(-t * 0.022)) * 0.28);
        vec3 fogCol = mix(skyHorizon, skyZenith, 0.32) + sunCol * pow(max(dot(rd, sunDir), 0.0), 8.0) * 0.22;
        col = mix(col, fogCol, clamp(fog + valleyMist, 0.0, 0.92));
        col = mix(col, skyCol, smoothstep(maxDist * 0.72, maxDist * 0.98, t));
    }

    vec4 clouds = raymarchClouds(ro, rd, sceneT, sunDir, sunCol, skyZenith, skyHorizon);
    col = col * (1.0 - clouds.a) + clouds.rgb;
    col += renderTelemetryGates(ro, rd, sceneT, kedwActive);
    fragColor = vec4(max(col, vec3(0.0)), 1.0);
}
"""

SHADER_CORPUS_NAMES: tuple[str, ...] = (
    "QUAD_VERT_GLSL",
    "PLANETARY_FRAG_GLSL",
    "HANGOUT_FRAG_GLSL",
    "BLOOM_PREFILTER_FRAG_GLSL",
    "BLOOM_DOWN_FRAG_GLSL",
    "BLOOM_UP_FRAG_GLSL",
    "POST_FRAG_GLSL",
    "AIRCRAFT_MESH_VERT_GLSL",
    "AIRCRAFT_MESH_FRAG_GLSL",
    "PLUME_MESH_FRAG_GLSL",
)


def build_shader_corpus_manifest() -> dict[str, Any]:
    """Return a SHA-384 sealed integrity manifest over all 10 GLSL shader programs."""
    g = globals()
    shaders: dict[str, dict[str, Any]] = {}
    total_bytes = 0
    total_lines = 0
    for name in SHADER_CORPUS_NAMES:
        src = str(g[name])
        raw = src.encode("utf-8")
        total_bytes += len(raw)
        n_lines = src.count("\n") + 1
        total_lines += n_lines
        shaders[name] = {
            "bytes": len(raw),
            "lines": n_lines,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    rep: dict[str, Any] = {
        "contract": VTG_SHADERS_CONTRACT,
        "shader_count": len(SHADER_CORPUS_NAMES),
        "total_bytes": total_bytes,
        "total_lines": total_lines,
        "shaders": shaders,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
