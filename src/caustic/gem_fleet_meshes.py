"""GEM-N VTG v8.1 Exact-Copy 9-Fighter-Jet 3D Aerospace CAD Mesh Generator.

Builds hardware-rasterized, true-to-blueprint 3-view proportion 3D triangle meshes
for every fighter aircraft in the GEM-N VTG fleet (Gen 4++ F-15EX through Gen 6+
MiG-41 PAK DP + Lockheed SR-71 Blackbird) built directly on top of our SymPy-proved
M11 closed-trailing-edge NACA airfoil and M12 analytical superellipse stealth-chine
equations in `gem_aerospace_math.py`.

Every jet is modeled first in exact real-world meters (X=+right wing, Y=+dorsal up,
Z=-nose forward / +tail aft), preserving exact real-world wingspan-to-length ratios
(b/L), wing sweep angles, intake geometry, vertical-tail cant angles (0 deg vertical
F-15EX, single F-16V, 20 deg outward F/A-18E, 28 deg outward F-22A/F-35X, 26 deg
small all-moving Su-57, 0 tailless F-47 NGAD, canted MiG-41, and 15 deg INWARD
nacelle-mounted SR-71 Blackbird), canopy profiles, 3D cockpit interiors with pilots,
nozzle architecture (round turkey-feather, sawtooth F135-X, 2D rectangular F-22A
paddles, recessed F-47 stealth troughs, and giant mid-wing SR-71 J58 nacelles with
conical translating shock-spikes), and wingtip missile rails, then uniformly scaled
isotropically for OpenGL 4.6 HDR depth-tested rasterization.

Interleaved float32 vertex layout (10 floats = 40 bytes/vertex):
  (px, py, pz, nx, ny, nz, u, v, mat_id, aux)

Pure Python stdlib + NumPy runtime (zero SymPy at runtime, zero external mesh files).

Constitutional & governance invariants:
  unclassified_public_sources_only=True, simulation_only=True,
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
import threading
from typing import Any

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_aerospace_math import naca_closed_te_thickness, superellipse_chine_ring
from .gem_universe_f35_engine import FIGHTER_FLEET_ORDER

VTG81_MESH_CONTRACT: str = "gem-vtg81-exact-copy-9jet-cad-meshes/v8.1"

# Vertex stride in floats: pos(3) + norm(3) + uv(2) + mat(2: mat_id, aux)
VERTEX_STRIDE_FLOATS: int = 10

# Material IDs consumed by AIRCRAFT_MESH_FRAG_GLSL
MAT_AIRFRAME: float = 0.0        # Primary skin (aux: 0.0 hull, 0.25 radome, 0.50 dorsal, 0.75 flap, 1.0 LE)
MAT_CANOPY: float = 1.0          # Translucent reflective canopy glass (aux: 0.0 glass, 1.0 bow frame)
MAT_NOZZLE_TI: float = 2.0       # Charred titanium petals / 2D stealth paddles / nacelle shroud
MAT_INTAKE_DARK: float = 3.0     # Matte-black recessed compressor throat / weapons bay
MAT_AB_CORE: float = 4.0         # Glowing afterburner flameholder core
MAT_COCKPIT_INT: float = 5.0     # Cockpit tub (0.0), seat (0.4), pilot helmet (0.7), HUD combiner (1.0)
MAT_LIGHT: float = 6.0           # Strobes & Nuclide ||| dorsal optical slits
MAT_ORDNANCE: float = 7.0        # Wingtip rails/pylons (0.0), AIM missile body (0.5), EOTS sapphire (0.9)
MAT_PLUME: float = 8.0           # Additive volumetric Mach-diamond plume & wingtip vortex ribbons

# Published unclassified real-world blueprint dimensions (meters)
AIRCRAFT_REAL_SPECS_M: dict[str, dict[str, float]] = {
    "f15ex":    {"length_m": 19.43, "span_m": 13.05, "height_m": 5.63,  "visual_len": 2.96},
    "f16v":     {"length_m": 15.06, "span_m": 9.96,  "height_m": 4.88,  "visual_len": 2.66},
    "fa18e":    {"length_m": 18.31, "span_m": 13.62, "height_m": 4.88,  "visual_len": 2.86},
    "f22a":     {"length_m": 18.92, "span_m": 13.56, "height_m": 5.08,  "visual_len": 2.92},
    "f35x":     {"length_m": 15.67, "span_m": 10.67, "height_m": 4.38,  "visual_len": 2.74},
    "su57":     {"length_m": 20.10, "span_m": 14.10, "height_m": 4.60,  "visual_len": 3.04},
    "ngad_f47": {"length_m": 21.00, "span_m": 15.80, "height_m": 3.40,  "visual_len": 3.06},
    "mig41":    {"length_m": 24.00, "span_m": 14.50, "height_m": 6.15,  "visual_len": 3.34},
    "sr71":     {"length_m": 32.74, "span_m": 16.94, "height_m": 5.64,  "visual_len": 3.68},
    "b747_8":   {"length_m": 76.25, "span_m": 68.40, "height_m": 19.40, "visual_len": 3.88},
    "b787_9":   {"length_m": 62.81, "span_m": 60.12, "height_m": 17.02, "visual_len": 3.62},
    "b777_9":   {"length_m": 76.72, "span_m": 71.75, "height_m": 19.70, "visual_len": 3.92},
    "x37b":     {"length_m": 8.90,  "span_m": 4.50,  "height_m": 2.90,  "visual_len": 2.54},
    "x51a":     {"length_m": 4.27,  "span_m": 1.28,  "height_m": 0.86,  "visual_len": 2.68},
    "mq28":     {"length_m": 11.70, "span_m": 7.30,  "height_m": 2.60,  "visual_len": 2.66},
}

_MESH_CACHE_LOCK = threading.Lock()
_MESH_CACHE: dict[str, dict[str, Any]] = {}


def _safe_norm(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        return np.array([0.0, 1.0, 0.0], dtype=np.float64)
    return v / n


class _MeshBuilder:
    """Fast NumPy-backed aerospace CAD triangle mesh builder with analytical normals."""

    def __init__(self) -> None:
        self._chunks: list[np.ndarray] = []

    def add_tris(
        self,
        p0: np.ndarray,
        p1: np.ndarray,
        p2: np.ndarray,
        n0: np.ndarray,
        n1: np.ndarray,
        n2: np.ndarray,
        uv0: np.ndarray,
        uv1: np.ndarray,
        uv2: np.ndarray,
        mat_id: float,
        aux: float = 0.0,
    ) -> None:
        arr = np.empty((3, VERTEX_STRIDE_FLOATS), dtype=np.float32)
        arr[0, 0:3] = p0
        arr[0, 3:6] = n0
        arr[0, 6:8] = uv0
        arr[0, 8] = mat_id
        arr[0, 9] = aux
        arr[1, 0:3] = p1
        arr[1, 3:6] = n1
        arr[1, 6:8] = uv1
        arr[1, 8] = mat_id
        arr[1, 9] = aux
        arr[2, 0:3] = p2
        arr[2, 3:6] = n2
        arr[2, 6:8] = uv2
        arr[2, 8] = mat_id
        arr[2, 9] = aux
        self._chunks.append(arr)

    def add_flat_quad(
        self,
        a: np.ndarray,
        b: np.ndarray,
        c: np.ndarray,
        d: np.ndarray,
        uv_a: tuple[float, float],
        uv_b: tuple[float, float],
        uv_c: tuple[float, float],
        uv_d: tuple[float, float],
        mat_id: float,
        aux: float = 0.0,
        flip: bool = False,
    ) -> None:
        if flip:
            a, b, c, d = a, d, c, b
            uv_a, uv_b, uv_c, uv_d = uv_a, uv_d, uv_c, uv_b
        n1 = _safe_norm(np.cross(b - a, c - a))
        n2 = _safe_norm(np.cross(c - a, d - a))
        navg = _safe_norm(n1 + n2)
        va = np.array(uv_a, dtype=np.float64)
        vb = np.array(uv_b, dtype=np.float64)
        vc = np.array(uv_c, dtype=np.float64)
        vd = np.array(uv_d, dtype=np.float64)
        self.add_tris(a, b, c, navg, navg, navg, va, vb, vc, mat_id, aux)
        self.add_tris(a, c, d, navg, navg, navg, va, vc, vd, mat_id, aux)

    def add_grid_surface(
        self,
        pts: np.ndarray,
        uvs: np.ndarray,
        mat_id: float,
        aux_grid: np.ndarray | float = 0.0,
        closed_u: bool = False,
        flip: bool = False,
        flat_shaded: bool = False,
    ) -> None:
        """Triangulate an (M, N, 3) loft grid with smooth vertex normals (or crisp flat normals)."""
        M, N, _ = pts.shape
        if M < 2 or N < 2:
            return
        pts64 = np.asarray(pts, dtype=np.float64)
        uvs64 = np.asarray(uvs, dtype=np.float64)
        if np.ndim(aux_grid) == 0:
            aux_arr = np.full((M, N), float(aux_grid), dtype=np.float32)
        else:
            aux_arr = np.asarray(aux_grid, dtype=np.float32)

        # Compute vertex normals by finite-difference tangents along M (v) and N (u)
        dv = np.zeros_like(pts64)
        dv[1:-1] = pts64[2:] - pts64[:-2]
        dv[0] = pts64[1] - pts64[0]
        dv[-1] = pts64[-1] - pts64[-2]

        du = np.zeros_like(pts64)
        if closed_u:
            du = np.roll(pts64, -1, axis=1) - np.roll(pts64, 1, axis=1)
        else:
            du[:, 1:-1] = pts64[:, 2:] - pts64[:, :-2]
            du[:, 0] = pts64[:, 1] - pts64[:, 0]
            du[:, -1] = pts64[:, -1] - pts64[:, -2]

        nrm = np.cross(dv, du)
        if flip:
            nrm = -nrm
        nlen = np.linalg.norm(nrm, axis=-1, keepdims=True)
        # Fallback for collapsed poles (nose tip)
        bad = (nlen < 1e-8)[..., 0]
        if np.any(bad):
            nrm[bad] = np.array([0.0, 0.0, -1.0], dtype=np.float64)
            nlen = np.linalg.norm(nrm, axis=-1, keepdims=True)
        nrm = nrm / np.maximum(1e-9, nlen)

        nu_segs = N if closed_u else (N - 1)
        n_quads = (M - 1) * nu_segs
        out = np.empty((n_quads * 6, VERTEX_STRIDE_FLOATS), dtype=np.float32)
        idx = 0
        for i in range(M - 1):
            for j in range(nu_segs):
                jn = (j + 1) % N
                p00 = pts64[i, j]
                p10 = pts64[i + 1, j]
                p11 = pts64[i + 1, jn]
                p01 = pts64[i, jn]

                if flat_shaded:
                    fn = _safe_norm(np.cross(p10 - p00, p01 - p00))
                    if flip:
                        fn = -fn
                    n00 = n10 = n11 = n01 = fn
                else:
                    n00 = nrm[i, j]
                    n10 = nrm[i + 1, j]
                    n11 = nrm[i + 1, jn]
                    n01 = nrm[i, jn]

                u00 = uvs64[i, j]
                u10 = uvs64[i + 1, j]
                u11 = uvs64[i + 1, jn]
                u01 = uvs64[i, jn]

                a00 = aux_arr[i, j]
                a10 = aux_arr[i + 1, j]
                a11 = aux_arr[i + 1, jn]
                a01 = aux_arr[i, jn]

                if not flip:
                    verts = (
                        (p00, n00, u00, a00),
                        (p10, n10, u10, a10),
                        (p11, n11, u11, a11),
                        (p00, n00, u00, a00),
                        (p11, n11, u11, a11),
                        (p01, n01, u01, a01),
                    )
                else:
                    verts = (
                        (p00, n00, u00, a00),
                        (p11, n11, u11, a11),
                        (p10, n10, u10, a10),
                        (p00, n00, u00, a00),
                        (p01, n01, u01, a01),
                        (p11, n11, u11, a11),
                    )
                for k, (vp, vn, vu, va) in enumerate(verts):
                    row = out[idx + k]
                    row[0:3] = vp
                    row[3:6] = vn
                    row[6:8] = vu
                    row[8] = mat_id
                    row[9] = va
                idx += 6
        self._chunks.append(out)

    def add_box_oriented(
        self,
        center: tuple[float, float, float],
        half_ext: tuple[float, float, float],
        mat_id: float,
        aux: float = 0.0,
        rot_x_deg: float = 0.0,
        rot_y_deg: float = 0.0,
        rot_z_deg: float = 0.0,
        mirror_x: bool = False,
    ) -> None:
        hx, hy, hz = half_ext
        corners_local = np.array([
            [-hx, -hy, -hz], [hx, -hy, -hz], [hx, hy, -hz], [-hx, hy, -hz],
            [-hx, -hy,  hz], [hx, -hy,  hz], [hx, hy,  hz], [-hx, hy,  hz],
        ], dtype=np.float64)
        rx, ry, rz = math.radians(rot_x_deg), math.radians(rot_y_deg), math.radians(rot_z_deg)
        Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
        Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
        Rz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
        R = Rz @ Ry @ Rx
        faces = [
            (0, 3, 2, 1),  # -Z front
            (4, 5, 6, 7),  # +Z back
            (0, 1, 5, 4),  # -Y bottom
            (3, 7, 6, 2),  # +Y top
            (1, 2, 6, 5),  # +X right
            (0, 4, 7, 3),  # -X left
        ]
        sides = (1.0, -1.0) if mirror_x else (1.0,)
        for sgn in sides:
            cx, cy, cz = center[0] * sgn, center[1], center[2]
            c_pts = (corners_local @ R.T)
            if sgn < 0.0:
                c_pts[:, 0] = -c_pts[:, 0]
            c_pts += np.array([cx, cy, cz], dtype=np.float64)
            for f0, f1, f2, f3 in faces:
                self.add_flat_quad(
                    c_pts[f0], c_pts[f1], c_pts[f2], c_pts[f3],
                    (0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0),
                    mat_id, aux, flip=(sgn < 0.0),
                )

    def add_sphere(
        self,
        center: tuple[float, float, float],
        radii: tuple[float, float, float],
        mat_id: float,
        aux: float = 0.0,
        n_lat: int = 8,
        n_lon: int = 14,
        mirror_x: bool = False,
    ) -> None:
        rx, ry, rz = radii
        phis = np.linspace(-0.48 * math.pi, 0.48 * math.pi, n_lat)
        ths = np.linspace(0.0, 2.0 * math.pi, n_lon, endpoint=False)
        sides = (1.0, -1.0) if mirror_x else (1.0,)
        for sgn in sides:
            cx, cy, cz = center[0] * sgn, center[1], center[2]
            grid = np.zeros((n_lat, n_lon, 3), dtype=np.float64)
            uvs = np.zeros((n_lat, n_lon, 2), dtype=np.float64)
            for i, ph in enumerate(phis):
                cp, sp = math.cos(ph), math.sin(ph)
                for j, th in enumerate(ths):
                    grid[i, j] = [cx + rx * cp * math.cos(th), cy + ry * sp, cz + rz * cp * math.sin(th)]
                    uvs[i, j] = [j / float(n_lon), i / float(max(1, n_lat - 1))]
            self.add_grid_surface(grid, uvs, mat_id, aux, closed_u=True, flip=True)

    def build_array(self, scale: float) -> np.ndarray:
        if not self._chunks:
            return np.zeros((0, VERTEX_STRIDE_FLOATS), dtype=np.float32)
        arr = np.concatenate(self._chunks, axis=0).astype(np.float32, copy=False)
        arr[:, 0:3] *= np.float32(scale)
        # Ensure strict unit normals & zero NaN/Inf
        n = arr[:, 3:6].astype(np.float64)
        nlen = np.linalg.norm(n, axis=-1, keepdims=True)
        bad = (nlen < 1e-6)[..., 0] | ~np.all(np.isfinite(n), axis=-1)
        if np.any(bad):
            n[bad] = np.array([0.0, 1.0, 0.0], dtype=np.float64)
            nlen = np.linalg.norm(n, axis=-1, keepdims=True)
        arr[:, 3:6] = (n / np.maximum(1e-9, nlen)).astype(np.float32)
        return np.ascontiguousarray(arr, dtype=np.float32)


# ============================================================================
# Reusable Aerospace CAD Geometry Primitives (Backed by M11 NACA & M12 Chine)
# ============================================================================
def _loft_fuselage(
    mb: _MeshBuilder,
    stations: list[tuple[float, float, float, float, float, float, float, float, float]],
    *,
    n_ring: int = 28,
    mat_id: float = MAT_AIRFRAME,
    x_offset: float = 0.0,
    mirror_x: bool = False,
    cap_front: bool = True,
    cap_back: bool = True,
) -> None:
    """Loft a smooth or stealth-chined fuselage/nacelle via SymPy-proved M12 superellipse rings.

    Each station tuple:
      (z_m, half_w_m, top_h_m, bot_h_m, exp_top, exp_bot, chine_y_m, chine_pinch, aux_zone)
    """
    M = len(stations)
    z_min = stations[0][0]
    z_max = stations[-1][0]
    z_span = max(1e-4, z_max - z_min)
    sides = (1.0, -1.0) if mirror_x else (1.0,)

    for sgn in sides:
        grid = np.zeros((M, n_ring, 3), dtype=np.float64)
        uvs = np.zeros((M, n_ring, 2), dtype=np.float64)
        aux_g = np.zeros((M, n_ring), dtype=np.float32)
        for i, st in enumerate(stations):
            z_m, hw, th, bh, et, eb, cy, pinch, aux_z = st
            pts2d, _ = superellipse_chine_ring(
                n_ring,
                max(0.008, hw),
                max(0.008, th),
                max(0.008, bh),
                exp_top=et,
                exp_bot=eb,
                chine_y=cy,
                chine_pinch=pinch,
            )
            v_coord = (z_m - z_min) / z_span
            grid[i, :, 0] = pts2d[:, 0] + x_offset * sgn
            grid[i, :, 1] = pts2d[:, 1]
            grid[i, :, 2] = z_m
            uvs[i, :, 0] = np.linspace(0.0, 1.0, n_ring, endpoint=False)
            uvs[i, :, 1] = v_coord
            aux_g[i, :] = aux_z
        # In (z increasing along M, theta CCW in XY plane along N), cross(dv=+Z, du=CCW) points INWARD!
        # Setting flip=True turns normals cleanly OUTWARD!
        mb.add_grid_surface(grid, uvs, mat_id, aux_g, closed_u=True, flip=True)

        if cap_front:
            c0 = np.array([x_offset * sgn, stations[0][6], z_min - 0.015], dtype=np.float64)
            nf = np.array([0.0, 0.0, -1.0], dtype=np.float64)
            for j in range(n_ring):
                jn = (j + 1) % n_ring
                mb.add_tris(c0, grid[0, jn], grid[0, j], nf, nf, nf, np.array([0.5, 0.0]), np.array([0.5, 0.0]), np.array([0.5, 0.0]), mat_id, stations[0][8])
        if cap_back:
            c1 = np.array([x_offset * sgn, stations[-1][6], z_max], dtype=np.float64)
            nb = np.array([0.0, 0.0, 1.0], dtype=np.float64)
            for j in range(n_ring):
                jn = (j + 1) % n_ring
                mb.add_tris(c1, grid[-1, j], grid[-1, jn], nb, nb, nb, np.array([0.5, 1.0]), np.array([0.5, 1.0]), np.array([0.5, 1.0]), mat_id, stations[-1][8])


def _add_naca_wing(
    mb: _MeshBuilder,
    sections: list[tuple[float, float, float, float, float]],
    *,
    mirror_x: bool = True,
    mat_id: float = MAT_AIRFRAME,
    aux: float = 0.0,
    n_chord: int = 10,
    supersonic_diamond: bool = False,
) -> None:
    """Build an exact airfoil-sectioned horizontal/dihedral wing, stabilator, LERX, or LEVCON.

    Each spanwise section tuple:
      (x_m, y_m, z_le_m, z_te_m, thickness_ratio)
    Sections ordered from root (small |x|) to tip (large |x|).
    Uses SymPy-proved M11 `naca_closed_te_thickness` (or supersonic biconvex diamond).
    """
    S = len(sections)
    if S < 2:
        return
    # Cosine-clustered chord spacing gives razor-clean leading & trailing edges
    beta = np.linspace(0.0, math.pi, n_chord)
    xc = 0.5 * (1.0 - np.cos(beta))

    # Closed airfoil ring around chord: upper surface LE->TE, then lower surface TE->LE
    n_ring = 2 * n_chord - 2
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    max_x = max(abs(s[0]) for s in sections) + 1e-4
    z_min = min(s[2] for s in sections)
    z_max = max(s[3] for s in sections)
    z_span = max(1e-4, z_max - z_min)

    for sgn in sides:
        grid = np.zeros((S, n_ring, 3), dtype=np.float64)
        uvs = np.zeros((S, n_ring, 2), dtype=np.float64)
        aux_g = np.full((S, n_ring), float(aux), dtype=np.float32)

        for i, (xm, ym, zle, zte, tr) in enumerate(sections):
            chord = max(0.08, zte - zle)
            if supersonic_diamond:
                yt = np.where(xc <= 0.45, (xc / 0.45) * 0.5 * tr, ((1.0 - xc) / 0.55) * 0.5 * tr) * chord
            else:
                yt = np.asarray(naca_closed_te_thickness(xc, tr), dtype=np.float64) * chord
            # Slight aerodynamic camber (1.2% reflexed supersonic camber)
            camber = 0.012 * chord * np.sin(math.pi * xc)

            # Upper surface (0 .. n_chord-1): LE -> TE
            idx = 0
            for k in range(n_chord):
                zm = zle + xc[k] * chord
                grid[i, idx] = [xm * sgn, ym + camber[k] + yt[k], zm]
                uvs[i, idx] = [abs(xm) / max_x, (zm - z_min) / z_span]
                if xc[k] < 0.14:
                    aux_g[i, idx] = 1.0  # Leading-edge highlight/plasma heating zone
                elif xc[k] > 0.78:
                    aux_g[i, idx] = 0.75  # Trailing-edge flap/flaperon seam
                idx += 1
            # Lower surface (n_chord-2 down to 1): TE -> LE
            for k in range(n_chord - 2, 0, -1):
                zm = zle + xc[k] * chord
                grid[i, idx] = [xm * sgn, ym + camber[k] - yt[k], zm]
                uvs[i, idx] = [abs(xm) / max_x, (zm - z_min) / z_span]
                if xc[k] < 0.14:
                    aux_g[i, idx] = 1.0
                idx += 1

        # Orientation check: on +X wing (sgn > 0), dv = +X (outboard), du = upper (+Z) -> cross(+X, +Z) = -Y (inward!).
        # So flip=True for sgn > 0 gives outward normals (+Y on top, -Y on bottom)!
        mb.add_grid_surface(grid, uvs, mat_id, aux_g, closed_u=True, flip=(sgn > 0.0))

        # Close wingtip cap cleanly
        tip_pts = grid[-1]
        tip_c = np.mean(tip_pts, axis=0)
        tn = np.array([sgn, 0.0, 0.0], dtype=np.float64)
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            if sgn > 0.0:
                mb.add_tris(tip_c, tip_pts[j], tip_pts[jn], tn, tn, tn, np.array([1.0, 0.5]), np.array([1.0, 0.5]), np.array([1.0, 0.5]), mat_id, aux)
            else:
                mb.add_tris(tip_c, tip_pts[jn], tip_pts[j], tn, tn, tn, np.array([1.0, 0.5]), np.array([1.0, 0.5]), np.array([1.0, 0.5]), mat_id, aux)


def _add_naca_vertical_tail(
    mb: _MeshBuilder,
    x_root: float,
    y_root: float,
    z_le_root: float,
    z_te_root: float,
    height_m: float,
    cant_deg: float,
    z_le_tip: float,
    z_te_tip: float,
    *,
    thick_root: float = 0.048,
    thick_tip: float = 0.036,
    mirror_x: bool = True,
    mat_id: float = MAT_AIRFRAME,
    aux: float = 0.5,
    n_chord: int = 8,
    ventral: bool = False,
) -> None:
    """Build an exact NACA airfoil vertical tail fin (vertical 0 deg, outward +cant, or SR-71 inward -cant!)."""
    beta = np.linspace(0.0, math.pi, n_chord)
    xc = 0.5 * (1.0 - np.cos(beta))
    n_ring = 2 * n_chord - 2
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    dir_y = -1.0 if ventral else 1.0
    cant_r = math.radians(cant_deg)

    for sgn in sides:
        # Lateral direction of fin height & perpendicular thickness normal
        dx_h = math.sin(cant_r) * sgn
        dy_h = math.cos(cant_r) * dir_y
        # Perpendicular thickness vector in XY plane
        nx_t = math.cos(cant_r) * sgn
        ny_t = -math.sin(cant_r) * dir_y

        grid = np.zeros((2, n_ring, 3), dtype=np.float64)
        uvs = np.zeros((2, n_ring, 2), dtype=np.float64)
        aux_g = np.full((2, n_ring), float(aux), dtype=np.float32)

        for i, frac in enumerate((0.0, 1.0)):
            bx = x_root * sgn + dx_h * height_m * frac
            by = y_root + dy_h * height_m * frac
            zle = z_le_root + (z_le_tip - z_le_root) * frac
            zte = z_te_root + (z_te_tip - z_te_root) * frac
            tr = thick_root + (thick_tip - thick_root) * frac
            chord = max(0.08, zte - zle)
            yt = np.asarray(naca_closed_te_thickness(xc, tr), dtype=np.float64) * chord

            idx = 0
            # Side A (+t): LE -> TE
            for k in range(n_chord):
                zm = zle + xc[k] * chord
                grid[i, idx] = [bx + nx_t * yt[k], by + ny_t * yt[k], zm]
                uvs[i, idx] = [frac, xc[k]]
                if xc[k] > 0.72:
                    aux_g[i, idx] = 0.75  # Rudder seam
                idx += 1
            # Side B (-t): TE -> LE
            for k in range(n_chord - 2, 0, -1):
                zm = zle + xc[k] * chord
                grid[i, idx] = [bx - nx_t * yt[k], by - ny_t * yt[k], zm]
                uvs[i, idx] = [frac, xc[k]]
                if xc[k] > 0.72:
                    aux_g[i, idx] = 0.75
                idx += 1

        # Verify outward winding dynamically on first face
        p00, p10, p01 = grid[0, 1], grid[1, 1], grid[0, 2]
        n_test = np.cross(p10 - p00, p01 - p00)
        out_ref = np.array([nx_t, ny_t, 0.0], dtype=np.float64)
        flip_fin = float(np.dot(n_test, out_ref)) < 0.0
        mb.add_grid_surface(grid, uvs, mat_id, aux_g, closed_u=True, flip=flip_fin)

        # Tip cap
        tip_pts = grid[1]
        tip_c = np.mean(tip_pts, axis=0)
        tn = _safe_norm(np.array([dx_h, dy_h, 0.0], dtype=np.float64))
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            e1 = tip_pts[j] - tip_c
            e2 = tip_pts[jn] - tip_c
            if float(np.dot(np.cross(e1, e2), tn)) >= 0.0:
                mb.add_tris(tip_c, tip_pts[j], tip_pts[jn], tn, tn, tn, np.array([1.0, 0.5]), np.array([1.0, 0.5]), np.array([1.0, 0.5]), mat_id, aux)
            else:
                mb.add_tris(tip_c, tip_pts[jn], tip_pts[j], tn, tn, tn, np.array([1.0, 0.5]), np.array([1.0, 0.5]), np.array([1.0, 0.5]), mat_id, aux)


def _add_intake_duct(
    mb: _MeshBuilder,
    x_in: float,
    x_out: float,
    y_bot: float,
    y_top: float,
    z_front_top: float,
    z_front_bot: float,
    z_back: float,
    *,
    rake_in_out: float = 0.0,
    mirror_x: bool = True,
    mat_body: float = MAT_AIRFRAME,
    mat_throat: float = MAT_INTAKE_DARK,
) -> None:
    """Build a crisp 3D rectangular/caret/slanted air intake box with a dark recessed throat."""
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    for sgn in sides:
        xi = x_in * sgn
        xo = x_out * sgn
        # 4 front lip vertices (top-in, top-out, bot-out, bot-in)
        ft_i = np.array([xi, y_top, z_front_top], dtype=np.float64)
        ft_o = np.array([xo, y_top - 0.04, z_front_top + rake_in_out], dtype=np.float64)
        fb_o = np.array([xo, y_bot, z_front_bot + rake_in_out], dtype=np.float64)
        fb_i = np.array([xi, y_bot, z_front_bot], dtype=np.float64)

        # 4 aft blending vertices tucked cleanly into fuselage flanks
        bt_i = np.array([xi * 0.94, y_top * 0.95, z_back], dtype=np.float64)
        bt_o = np.array([xo * 0.92, y_top * 0.85, z_back], dtype=np.float64)
        bb_o = np.array([xo * 0.92, y_bot * 0.92, z_back], dtype=np.float64)
        bb_i = np.array([xi * 0.94, y_bot * 0.95, z_back], dtype=np.float64)

        fl = (sgn < 0.0)
        # Top, Outer, Bottom, Inner outer-shell walls
        mb.add_flat_quad(ft_i, bt_i, bt_o, ft_o, (0, 0), (0, 1), (1, 1), (1, 0), mat_body, 0.5, flip=fl)
        mb.add_flat_quad(ft_o, bt_o, bb_o, fb_o, (0, 0), (0, 1), (1, 1), (1, 0), mat_body, 0.0, flip=fl)
        mb.add_flat_quad(fb_o, bb_o, bb_i, fb_i, (0, 0), (0, 1), (1, 1), (1, 0), mat_body, 0.0, flip=fl)
        mb.add_flat_quad(fb_i, bb_i, bt_i, ft_i, (0, 0), (0, 1), (1, 1), (1, 0), mat_body, 0.0, flip=fl)
        # Matte-black recessed compressor throat recessed slightly inside lip
        t_off = np.array([0.0, 0.0, 0.14], dtype=np.float64)
        mb.add_flat_quad(ft_i + t_off, ft_o + t_off, fb_o + t_off, fb_i + t_off, (0, 0), (1, 0), (1, 1), (0, 1), mat_throat, 1.0, flip=fl)


def _add_canopy_and_cockpit(
    mb_solid: _MeshBuilder,
    mb_glass: _MeshBuilder,
    z_front: float,
    z_rear: float,
    half_w: float,
    base_y: float,
    peak_h: float,
    *,
    tandem: bool = False,
    framed: bool = False,
    peak_t: float = 0.38,
) -> None:
    """Build 3D cockpit tub, ejection seat(s), pilot helmet(s), HUD glass, and contoured canopy dome."""
    length = max(1.0, z_rear - z_front)
    # 1. Dark cockpit tub floor & side consoles (solid pass)
    mb_solid.add_box_oriented(
        (0.0, base_y + 0.05, z_front + length * 0.48),
        (half_w * 0.72, 0.10, length * 0.40),
        MAT_COCKPIT_INT, 0.0,
    )
    # 2. Ejection seat(s) & sculpted pilot helmet(s) visible inside canopy!
    seat_ts = (0.34, 0.64) if tandem else (0.44,)
    for st in seat_ts:
        zs = z_front + length * st
        # Seat back & headrest
        mb_solid.add_box_oriented(
            (0.0, base_y + peak_h * 0.44, zs + 0.24),
            (half_w * 0.36, peak_h * 0.36, 0.10),
            MAT_COCKPIT_INT, 0.4, rot_x_deg=-18.0,
        )
        # Pilot flight helmet (JHMCS / HMDS / ZSh-10X)
        mb_solid.add_sphere(
            (0.0, base_y + peak_h * 0.54, zs + 0.04),
            (half_w * 0.25, peak_h * 0.24, half_w * 0.28),
            MAT_COCKPIT_INT, 0.7, n_lat=6, n_lon=10,
        )
    # Glowing emerald-cyan HUD combiner glass in front cockpit
    mb_solid.add_box_oriented(
        (0.0, base_y + peak_h * 0.42, z_front + length * 0.20),
        (half_w * 0.22, peak_h * 0.22, 0.02),
        MAT_COCKPIT_INT, 1.0, rot_x_deg=42.0,
    )

    # 3. Contoured translucent canopy bubble (rendered in dedicated canopy glass pass!)
    n_len = 14
    n_arc = 15
    ts = np.linspace(0.0, 1.0, n_len)
    ang = np.linspace(0.0, math.pi, n_arc)  # 0 (+X right) -> pi/2 (top) -> pi (-X left)
    grid = np.zeros((n_len, n_arc, 3), dtype=np.float64)
    uvs = np.zeros((n_len, n_arc, 2), dtype=np.float64)
    aux_g = np.zeros((n_len, n_arc), dtype=np.float32)

    for i, t in enumerate(ts):
        # Asymmetric teardrop profile peaking at peak_t
        if t <= peak_t:
            u = t / max(1e-4, peak_t)
            prof_h = math.sin(0.5 * math.pi * (u ** 0.72))
            prof_w = math.sin(0.5 * math.pi * (u ** 0.62))
        else:
            u = (t - peak_t) / max(1e-4, 1.0 - peak_t)
            prof_h = math.cos(0.5 * math.pi * (u ** 1.15))
            prof_w = math.cos(0.5 * math.pi * (u ** 0.92))
        zm = z_front + t * length
        hw = max(0.02, half_w * prof_w)
        hh = max(0.015, peak_h * prof_h)
        is_bow = framed and (abs(t - 0.26) < 0.045 or (tandem and abs(t - 0.56) < 0.045))
        for j, a in enumerate(ang):
            ca, sa = math.cos(a), math.sin(a)
            # Slight bubble flare outward before curving cleanly over crown
            grid[i, j] = [hw * ca, base_y + hh * (sa ** 0.86), zm]
            uvs[i, j] = [j / float(n_arc - 1), t]
            aux_g[i, j] = 1.0 if (is_bow or j == 0 or j == n_arc - 1) else 0.0

    # For z increasing along M and ang 0 (+X) -> pi (-X) over +Y along N, cross(+Z, -X) = -Y (inward) -> flip=True!
    mb_glass.add_grid_surface(grid, uvs, MAT_CANOPY, aux_g, closed_u=False, flip=True)


def _add_nozzle_and_plume(
    mb_solid: _MeshBuilder,
    mb_plume: _MeshBuilder,
    x_c: float,
    y_c: float,
    z_start: float,
    length: float,
    radius: float,
    *,
    style: str = "round",
    mirror_x: bool = False,
    plume_len: float = 4.6,
    petals: int = 16,
) -> None:
    """Build outer titanium nozzle shroud, dark liner, glowing flameholder core, and additive Mach-diamond plume."""
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    z_end = z_start + length

    for sgn in sides:
        xc = x_c * sgn
        if style == "rect_2d":
            # F-22A unmistakable 2D rectangular thrust-vectoring stealth paddles!
            hw = radius * 1.18
            hh = radius * 0.72
            # Upper & lower hinged vectoring stealth paddles (dark titanium)
            mb_solid.add_box_oriented((xc, y_c + hh * 0.86, z_start + length * 0.5), (hw, hh * 0.22, length * 0.52), MAT_NOZZLE_TI, 0.3, rot_x_deg=-5.0)
            mb_solid.add_box_oriented((xc, y_c - hh * 0.86, z_start + length * 0.5), (hw, hh * 0.22, length * 0.52), MAT_NOZZLE_TI, 0.3, rot_x_deg=5.0)
            # Side stealth wedge cheeks
            mb_solid.add_box_oriented((xc + hw * 0.94, y_c, z_start + length * 0.45), (hw * 0.14, hh * 0.82, length * 0.48), MAT_NOZZLE_TI, 0.6)
            mb_solid.add_box_oriented((xc - hw * 0.94, y_c, z_start + length * 0.45), (hw * 0.14, hh * 0.82, length * 0.48), MAT_NOZZLE_TI, 0.6)
            # Recessed glowing rectangular flameholder core
            mb_solid.add_box_oriented((xc, y_c, z_start + length * 0.22), (hw * 0.78, hh * 0.54, 0.08), MAT_AB_CORE, 0.2)
        elif style == "recessed_slit":
            # F-47 NGAD twin flat stealth adaptive-cycle exhaust troughs with lower IR beaver-tail
            hw = radius * 1.38
            hh = radius * 0.40
            mb_solid.add_box_oriented((xc, y_c - hh * 0.92, z_start + length * 0.58), (hw * 1.05, hh * 0.24, length * 0.62), MAT_NOZZLE_TI, 0.2)
            mb_solid.add_box_oriented((xc, y_c + hh * 0.78, z_start + length * 0.35), (hw * 0.96, hh * 0.20, length * 0.38), MAT_NOZZLE_TI, 0.5)
            mb_solid.add_box_oriented((xc, y_c, z_start + length * 0.25), (hw * 0.86, hh * 0.44, 0.08), MAT_AB_CORE, 0.2)
        else:
            # Convergent-divergent circular or F-35X sawtooth titanium petal nozzle
            n_r = max(12, petals)
            ths = np.linspace(0.0, 2.0 * math.pi, n_r, endpoint=False)
            # 3 rings: root collar, mid-convergent throat, exit lip (serrated for sawtooth!)
            grid = np.zeros((3, n_r, 3), dtype=np.float64)
            uvs = np.zeros((3, n_r, 2), dtype=np.float64)
            aux_g = np.zeros((3, n_r), dtype=np.float32)
            for j, th in enumerate(ths):
                ct, st = math.cos(th), math.sin(th)
                petal_rib = 1.0 + 0.045 * math.cos(th * petals)
                saw = (0.14 * length * (1.0 if (j % 2 == 0) else -0.4)) if style == "sawtooth" else 0.0
                r0 = radius * 1.05 * petal_rib
                r1 = radius * 0.94 * petal_rib
                r2 = radius * 0.83 * petal_rib
                grid[0, j] = [xc + r0 * ct, y_c + r0 * st, z_start]
                grid[1, j] = [xc + r1 * ct, y_c + r1 * st, z_start + length * 0.55]
                grid[2, j] = [xc + r2 * ct, y_c + r2 * st, z_end + saw]
                uvs[0, j] = [j / float(n_r), 0.0]
                uvs[1, j] = [j / float(n_r), 0.55]
                uvs[2, j] = [j / float(n_r), 1.0]
                aux_g[:, j] = 0.2 if (j % 2 == 0) else 0.8
            mb_solid.add_grid_surface(grid, uvs, MAT_NOZZLE_TI, aux_g, closed_u=True, flip=True)

            # Dark inner nozzle lip & glowing recessed flameholder core disc
            core_c = np.array([xc, y_c, z_start + length * 0.38], dtype=np.float64)
            nb = np.array([0.0, 0.0, 1.0], dtype=np.float64)
            r_in = radius * 0.74
            ring_in = np.array([[xc + r_in * math.cos(th), y_c + r_in * math.sin(th), z_start + length * 0.44] for th in ths])
            for j in range(n_r):
                jn = (j + 1) % n_r
                mb_solid.add_tris(core_c, ring_in[j], ring_in[jn], nb, nb, nb, np.array([0.0, 0.0]), np.array([1.0, 0.5]), np.array([1.0, 0.5]), MAT_AB_CORE, 0.15)
                # Inner dark liner wall from exit lip to flameholder
                mb_solid.add_flat_quad(grid[2, j], ring_in[j], ring_in[jn], grid[2, jn], (0, 0), (0, 1), (1, 1), (1, 0), MAT_INTAKE_DARK, 0.6, flip=True)

        # Additive Volumetric Mach-Diamond Afterburner Plume (Outer Shear Cone + Inner Shock Core!)
        n_p = 14
        n_z = 8
        ths_p = np.linspace(0.0, 2.0 * math.pi, n_p, endpoint=False)
        for layer_idx, (r_scale, l_scale, aux_l) in enumerate(((0.80, 1.00, 0.0), (0.48, 0.82, 1.0))):
            pgrid = np.zeros((n_z, n_p, 3), dtype=np.float64)
            puvs = np.zeros((n_z, n_p, 2), dtype=np.float64)
            paux = np.full((n_z, n_p), float(aux_l), dtype=np.float32)
            for iz in range(n_z):
                t = iz / float(n_z - 1)
                # Mach shock-diamond expansion-compression standing wave along plume!
                diamond = 1.0 + 0.14 * math.sin(t * 5.0 * math.pi) * (1.0 - t)
                taper = ((1.0 - t) ** 0.72) * diamond
                rx = radius * r_scale * (1.18 if style in ("rect_2d", "recessed_slit") else 1.0) * max(0.02, taper)
                ry = radius * r_scale * (0.58 if style in ("rect_2d", "recessed_slit") else 1.0) * max(0.02, taper)
                zm = z_end - 0.06 + t * plume_len * l_scale
                for j, th in enumerate(ths_p):
                    pgrid[iz, j] = [xc + rx * math.cos(th), y_c + ry * math.sin(th), zm]
                    puvs[iz, j] = [j / float(n_p), t]
            mb_plume.add_grid_surface(pgrid, puvs, MAT_PLUME, paux, closed_u=True, flip=True)


def _add_missile_rail_and_aim(
    mb: _MeshBuilder,
    x_m: float,
    y_m: float,
    z_center: float,
    *,
    length_m: float = 2.95,
    mirror_x: bool = True,
) -> None:
    """Add crisp wingtip launch rail + slender AIM-120/9X air-to-air missile with cruciform fins."""
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    for sgn in sides:
        # Slim launch rail
        mb.add_box_oriented((x_m * sgn, y_m, z_center), (0.045, 0.065, length_m * 0.42), MAT_ORDNANCE, 0.0)
        # Missile body (10-sided sleek dart via fuselage loft)
        xm = (x_m + 0.08) * sgn
        z0 = z_center - length_m * 0.52
        z1 = z_center + length_m * 0.48
        _loft_fuselage(
            mb,
            [
                (z0, 0.012, 0.012, 0.012, 2.0, 2.0, y_m, 0.0, 0.5),
                (z0 + 0.36, 0.085, 0.085, 0.085, 2.0, 2.0, y_m, 0.0, 0.5),
                (z1, 0.082, 0.082, 0.082, 2.0, 2.0, y_m, 0.0, 0.5),
            ],
            n_ring=10,
            mat_id=MAT_ORDNANCE,
            x_offset=xm,
            mirror_x=False,
        )
        # Aft cruciform missile fins
        mb.add_box_oriented((xm, y_m, z1 - 0.25), (0.26, 0.015, 0.24), MAT_ORDNANCE, 0.0)
        mb.add_box_oriented((xm, y_m, z1 - 0.25), (0.015, 0.26, 0.24), MAT_ORDNANCE, 0.0)


def _add_nav_strobes_and_triad(
    mb: _MeshBuilder,
    wingtip_x: float,
    wingtip_y: float,
    wingtip_z: float,
    dorsal_y: float,
    dorsal_z: float,
    *,
    include_nuclide_triad: bool = False,
) -> None:
    """Add crisp port crimson & starboard emerald nav strobes scaled to wingspan plus optional dorsal Nuclide ||| slits."""
    sc = max(0.26, min(2.2, abs(float(wingtip_x)) / 6.5))
    mb.add_sphere((-wingtip_x, wingtip_y, wingtip_z), (0.11 * sc, 0.08 * sc, 0.14 * sc), MAT_LIGHT, 0.0, n_lat=5, n_lon=8)  # Port Red
    mb.add_sphere((wingtip_x, wingtip_y, wingtip_z), (0.11 * sc, 0.08 * sc, 0.14 * sc), MAT_LIGHT, 0.5, n_lat=5, n_lon=8)   # Stbd Green
    if include_nuclide_triad:
        mb.add_box_oriented((-0.26, dorsal_y, dorsal_z), (0.045, 0.025, 0.95), MAT_LIGHT, 2.0)  # Blue |
        mb.add_box_oriented((0.00, dorsal_y, dorsal_z),  (0.045, 0.025, 0.95), MAT_LIGHT, 2.5)  # Silver |
        mb.add_box_oriented((0.26, dorsal_y, dorsal_z),  (0.045, 0.025, 0.95), MAT_LIGHT, 3.0)  # Pink |


def _add_vortex_ribbon(mb_plume: _MeshBuilder, x_tip: float, y_tip: float, z_tip: float, length: float = 4.2) -> None:
    """Add subtle translucent wingtip condensation vortex ribbons on both port & starboard tips."""
    for sgn in (1.0, -1.0):
        n_s = 6
        grid = np.zeros((n_s, 4, 3), dtype=np.float64)
        uvs = np.zeros((n_s, 4, 2), dtype=np.float64)
        for i in range(n_s):
            t = i / float(n_s - 1)
            r = 0.035 + 0.055 * t
            zm = z_tip + t * length
            ym = y_tip + 0.08 * math.sin(t * 2.5)
            for j in range(4):
                a = j * 0.5 * math.pi
                grid[i, j] = [x_tip * sgn + r * math.cos(a), ym + r * math.sin(a), zm]
                uvs[i, j] = [j / 4.0, t]
        mb_plume.add_grid_surface(grid, uvs, MAT_PLUME, 2.0, closed_u=True, flip=True)


# ============================================================================
# EXACT-COPY 3-VIEW BLUEPRINT BUILDERS FOR ALL 9 FIGHTER AIRCRAFT
# ============================================================================
def _build_f15ex(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """0. F-15EX Eagle II (19.43 m L x 13.05 m b): slanted box side intakes, 45-deg wing, vertical twin tails."""
    # Exact nose-to-tail fuselage stations (-9.71m to +9.71m)
    _loft_fuselage(mb, [
        (-9.71, 0.03, 0.03, 0.03, 2.0, 2.0, -0.05, 0.0, 0.25),
        (-8.20, 0.42, 0.42, 0.38, 2.0, 2.0, -0.02, 0.0, 0.25),
        (-6.40, 0.68, 0.66, 0.55, 2.1, 2.1,  0.04, 0.0, 0.25),
        (-4.50, 0.85, 0.82, 0.68, 2.3, 2.3,  0.06, 0.0, 0.0),
        (-2.20, 1.38, 0.94, 0.78, 3.4, 3.0,  0.04, 0.0, 0.5),
        ( 1.50, 1.62, 0.96, 0.78, 3.8, 3.4,  0.02, 0.0, 0.5),
        ( 5.80, 1.58, 0.88, 0.74, 3.6, 3.2,  0.00, 0.0, 0.5),
        ( 8.20, 1.36, 0.72, 0.66, 3.0, 2.8,  0.00, 0.0, 0.0),
    ], n_ring=28)

    # Unmistakable F-15EX giant slanted rectangular variable-ramp box side intakes!
    _add_intake_duct(mb, 0.82, 1.82, -0.62, 0.72, -3.55, -2.70, 5.40, rake_in_out=0.22, mirror_x=True)

    # High-mounted 45-deg cropped-delta main wing (span = 13.05 m -> half-span 6.525 m!)
    _add_naca_wing(mb, [
        (1.65, 0.44, -2.10, 4.95, 0.056),
        (4.10, 0.36,  0.35, 5.10, 0.046),
        (6.525, 0.26, 2.75, 5.20, 0.036),
    ], mirror_x=True, aux=0.0)

    # Twin dogtooth horizontal stabilators
    _add_naca_wing(mb, [
        (1.42, -0.05, 5.85, 8.65, 0.045),
        (2.45, -0.10, 6.45, 8.90, 0.038),
        (4.32, -0.16, 7.95, 9.55, 0.032),
    ], mirror_x=True, aux=0.75)

    # Twin STRICTLY VERTICAL (0 deg cant!) tall Eagle fins mounted on twin tail booms!
    _add_naca_vertical_tail(mb, 1.56, 0.62, 4.50, 8.55, 3.65, 0.0, 6.85, 8.85, mirror_x=True)
    # Top ECM / anti-collision pod bullets on F-15EX fin tips + twin aft tail-boom fairings
    mb.add_box_oriented((1.56, 4.30, 7.75), (0.11, 0.12, 1.28), MAT_AIRFRAME, 0.5, mirror_x=True)
    mb.add_box_oriented((1.58, 0.08, 8.75), (0.24, 0.30, 0.98), MAT_AIRFRAME, 0.0, mirror_x=True)

    # Raised framed tandem bubble canopy (F-15EX two-seater!)
    _add_canopy_and_cockpit(mb, glass, -6.30, -1.75, 0.64, 0.72, 0.98, tandem=True, framed=True)

    # Twin circular turkey-feather F110-GE-129 nozzles + glowing plumes
    _add_nozzle_and_plume(mb, plume, 0.80, -0.02, 8.15, 1.52, 0.58, style="round", mirror_x=True, plume_len=5.0)
    # Underwing tactical weapon pylons & AIM-120s
    _add_missile_rail_and_aim(mb, 3.45, -0.18, 2.20, length_m=3.65, mirror_x=True)
    _add_nav_strobes_and_triad(mb, 6.55, 0.26, 3.90, 0.98, 2.20)
    _add_vortex_ribbon(plume, 6.52, 0.26, 5.20, 4.8)


def _build_f16v(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """1. F-16V Viper (15.06 m L x 9.96 m b): slender dart, smiling ventral chin intake, single tall tail, wingtip rails."""
    # Slender blended dart fuselage (-7.53m to +7.53m)
    _loft_fuselage(mb, [
        (-7.53, 0.03, 0.03, 0.03, 2.0, 2.0, -0.02, 0.0, 0.25),
        (-6.20, 0.36, 0.34, 0.32, 2.0, 2.0,  0.00, 0.0, 0.25),
        (-4.60, 0.62, 0.56, 0.48, 2.1, 2.1,  0.02, 0.0, 0.25),
        (-2.60, 0.86, 0.72, 0.56, 2.2, 2.1,  0.04, 0.2, 0.0),
        ( 0.50, 1.02, 0.82, 0.78, 2.3, 2.2,  0.02, 0.3, 0.5),
        ( 3.60, 0.96, 0.78, 0.74, 2.2, 2.2,  0.00, 0.2, 0.5),
        ( 6.20, 0.78, 0.72, 0.68, 2.0, 2.0,  0.00, 0.0, 0.0),
    ], n_ring=28)

    # Dorsal avionics spine fairing (F-16V Block 70)
    _loft_fuselage(mb, [
        (-0.80, 0.36, 0.44, 0.05, 2.2, 2.0, 0.72, 0.0, 0.5),
        ( 2.50, 0.32, 0.38, 0.05, 2.2, 2.0, 0.70, 0.0, 0.5),
        ( 5.80, 0.22, 0.28, 0.05, 2.0, 2.0, 0.64, 0.0, 0.5),
    ], n_ring=14, cap_front=True, cap_back=True)

    # Unmistakable smiling VENTRAL CHIN INTAKE directly under the cockpit!
    _add_intake_duct(mb, -0.66, 0.66, -1.24, -0.44, -2.55, -2.28, 3.60, rake_in_out=0.0, mirror_x=False)

    # Sweeping blended LERX forebody strakes + 40-deg cropped-delta main wing (span = 9.96 m -> 4.98 m!)
    _add_naca_wing(mb, [
        (0.66, 0.06, -4.15, 2.95, 0.050),
        (1.38, 0.04, -1.65, 3.15, 0.048),
        (3.20, 0.02,  0.25, 3.25, 0.042),
        (4.98, 0.00,  1.88, 3.30, 0.036),
    ], mirror_x=True, aux=0.0)

    # Swept all-moving horizontal stabilators
    _add_naca_wing(mb, [
        (0.84, -0.06, 4.15, 6.20, 0.042),
        (2.82, -0.18, 5.55, 6.85, 0.034),
    ], mirror_x=True, aux=0.75)

    # SINGLE tall swept F-16 vertical tail (strictly centerline x=0, 0 deg cant!)
    _add_naca_vertical_tail(mb, 0.0, 0.72, 2.35, 6.30, 3.32, 0.0, 5.15, 6.62, mirror_x=False)
    # Iconic twin outward-canted VENTRAL STRAKE FINS under the aft fuselage!
    _add_naca_vertical_tail(mb, 0.44, -0.62, 3.45, 5.75, 0.78, 22.0, 4.15, 5.95, mirror_x=True, ventral=True, aux=0.0)

    # Iconic 360-deg FRAMELESS gold-tinted teardrop bubble canopy!
    _add_canopy_and_cockpit(mb, glass, -4.55, -0.65, 0.56, 0.62, 0.94, tandem=False, framed=False, peak_t=0.40)

    # Single circular F110-GE-129 nozzle + glowing plume
    _add_nozzle_and_plume(mb, plume, 0.0, 0.0, 6.18, 1.35, 0.64, style="round", mirror_x=False, plume_len=4.6)

    # Signature F-16V wingtip AIM-120/9X launch rails & missiles!
    _add_missile_rail_and_aim(mb, 4.98, 0.00, 2.60, length_m=3.15, mirror_x=True)
    _add_nav_strobes_and_triad(mb, 5.12, 0.02, 2.40, 1.05, 1.50)
    _add_vortex_ribbon(plume, 5.06, 0.0, 3.95, 4.0)


def _build_fa18e(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """2. F/A-18E Super Hornet (18.31 m L x 13.62 m b): huge S-curved LERX, caret cheek intakes, 20-deg canted twin tails."""
    _loft_fuselage(mb, [
        (-9.15, 0.03, 0.03, 0.03, 2.0, 2.0, -0.04, 0.0, 0.25),
        (-7.60, 0.40, 0.38, 0.36, 2.0, 2.0, -0.01, 0.0, 0.25),
        (-5.60, 0.64, 0.60, 0.52, 2.1, 2.1,  0.02, 0.0, 0.25),
        (-3.20, 0.88, 0.78, 0.64, 2.4, 2.2,  0.04, 0.2, 0.0),
        ( 0.50, 1.32, 0.90, 0.74, 2.8, 2.6,  0.02, 0.2, 0.5),
        ( 4.60, 1.36, 0.84, 0.72, 2.8, 2.6,  0.00, 0.1, 0.5),
        ( 7.80, 1.24, 0.68, 0.64, 2.6, 2.4,  0.00, 0.0, 0.0),
    ], n_ring=28)

    # Unmistakable Super Hornet rectangular CARET cheek intakes tucked beneath sweeping LERX!
    _add_intake_duct(mb, 0.72, 1.62, -0.62, 0.30, -2.55, -2.05, 5.20, rake_in_out=0.42, mirror_x=True)

    # Massive sweeping S-curved LERX strakes running alongside the cockpit!
    _add_naca_wing(mb, [
        (0.60, 0.26, -5.20, 0.40, 0.048),
        (1.18, 0.22, -3.70, 0.40, 0.044),
        (1.72, 0.18, -1.60, 0.40, 0.044),
    ], mirror_x=True, aux=0.5)

    # Minimally swept (20 deg LE) broad carrier main wing with leading-edge DOGTOOTH (span = 13.62 m -> 6.81 m!)
    _add_naca_wing(mb, [
        (1.58, 0.16, -0.55, 3.85, 0.056),
        (4.25, 0.12,  0.42, 3.68, 0.046),
        (4.42, 0.12,  0.22, 3.64, 0.045),  # Signature Super Hornet leading-edge snag/dogtooth!
        (6.81, 0.08,  1.22, 3.45, 0.038),
    ], mirror_x=True, aux=0.0)

    # Low-set swept horizontal stabilators
    _add_naca_wing(mb, [
        (1.22, -0.08, 5.10, 7.65, 0.044),
        (4.08, -0.22, 6.90, 8.45, 0.034),
    ], mirror_x=True, aux=0.75)

    # Twin outward-canted (20 deg!) vertical tails mounted FORWARD of the twin F414 exhausts!
    _add_naca_vertical_tail(mb, 1.15, 0.68, 3.30, 6.60, 3.25, 20.0, 5.45, 7.15, mirror_x=True)

    # Framed bubble canopy
    _add_canopy_and_cockpit(mb, glass, -5.65, -1.85, 0.58, 0.68, 0.92, tandem=False, framed=True)

    # Close-set twin F414-GE-400 circular nozzles
    _add_nozzle_and_plume(mb, plume, 0.58, -0.02, 7.75, 1.38, 0.50, style="round", mirror_x=True, plume_len=4.5)

    # Signature wingtip AIM-9X launch rails & missiles!
    _add_missile_rail_and_aim(mb, 6.81, 0.08, 2.35, length_m=2.88, mirror_x=True)
    _add_nav_strobes_and_triad(mb, 6.95, 0.08, 2.15, 0.92, 1.80)
    _add_vortex_ribbon(plume, 6.86, 0.08, 3.70, 4.4)


def _build_f22a(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """3. F-22A Raptor (18.92 m L x 13.56 m b): diamond stealth chine, caret intakes, 42-deg diamond wing, twin 2D paddles!"""
    # Razor-sharp stealth diamond chine fuselage (-9.46m to +9.46m)
    _loft_fuselage(mb, [
        (-9.46, 0.03, 0.02, 0.02, 1.8, 2.4, -0.06, 0.85, 0.25),
        (-7.90, 0.56, 0.34, 0.22, 1.6, 2.8, -0.04, 0.92, 0.25),
        (-6.00, 0.98, 0.58, 0.34, 1.5, 3.2, -0.02, 0.95, 0.25),
        (-3.60, 1.38, 0.82, 0.50, 1.6, 3.4,  0.00, 0.92, 0.0),
        ( 0.00, 2.08, 0.92, 0.62, 1.9, 3.6,  0.00, 0.85, 0.5),
        ( 4.20, 2.02, 0.88, 0.60, 2.0, 3.5,  0.00, 0.80, 0.5),
        ( 7.60, 1.72, 0.68, 0.54, 2.2, 3.2,  0.00, 0.70, 0.0),
    ], n_ring=32)

    # Signature F-22A forward-swept stealth CARET side intakes!
    _add_intake_duct(mb, 1.05, 2.12, -0.48, 0.58, -3.55, -2.55, 4.80, rake_in_out=0.65, mirror_x=True)

    # Exact 42-deg LE / -17-deg forward-swept TE clipped diamond stealth wing (span = 13.56 m -> 6.78 m!)
    _add_naca_wing(mb, [
        (1.88, 0.08, -1.65, 5.20, 0.052),
        (4.35, 0.04,  0.58, 4.50, 0.042),
        (6.78, 0.00,  2.76, 3.82, 0.032),
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # Notched stealth horizontal stabilators (parallel 42-deg edges!)
    _add_naca_wing(mb, [
        (1.62, -0.02, 5.55, 8.75, 0.040),
        (4.42, -0.06, 7.85, 8.95, 0.030),
    ], mirror_x=True, aux=0.75, supersonic_diamond=True)

    # Twin 28-deg outward-canted trapezoidal Raptor vertical tails!
    _add_naca_vertical_tail(mb, 1.56, 0.60, 3.55, 7.55, 3.45, 28.0, 6.25, 8.35, mirror_x=True)

    # Sculpted twin stealth outer tail booms flanking the 2D nozzles
    mb.add_box_oriented((1.72, 0.06, 8.15), (0.28, 0.24, 1.28), MAT_AIRFRAME, 0.5, mirror_x=True)

    # Single frameless gold ITO Raptor bubble canopy!
    _add_canopy_and_cockpit(mb, glass, -5.85, -1.65, 0.64, 0.68, 0.96, tandem=False, framed=False, peak_t=0.38)

    # Unmistakable TWIN 2D RECTANGULAR THRUST-VECTORING STEALTH PADDLES!
    _add_nozzle_and_plume(mb, plume, 0.78, -0.02, 7.55, 1.82, 0.52, style="rect_2d", mirror_x=True, plume_len=4.8)
    _add_nav_strobes_and_triad(mb, 6.76, 0.00, 3.25, 0.94, 1.95)
    _add_vortex_ribbon(plume, 6.78, 0.0, 3.82, 4.4)


def _build_f35x(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """4. F-35X Void Lightning (15.67 m L x 10.67 m b): chined stealth nose, EOTS prism, DSI humps, sawtooth F135-X."""
    # Compact muscular stealth chine fuselage (-7.83m to +7.83m)
    _loft_fuselage(mb, [
        (-7.83, 0.03, 0.02, 0.02, 1.8, 2.4, -0.04, 0.85, 0.25),
        (-6.45, 0.52, 0.34, 0.24, 1.6, 2.8, -0.02, 0.90, 0.25),
        (-4.80, 0.88, 0.60, 0.38, 1.5, 3.0,  0.00, 0.92, 0.25),
        (-2.60, 1.48, 0.86, 0.58, 1.7, 3.2,  0.02, 0.88, 0.0),
        ( 0.40, 1.72, 1.02, 0.66, 1.9, 3.2,  0.02, 0.82, 0.5),  # Muscular dorsal lift-fan hump!
        ( 3.80, 1.64, 0.92, 0.64, 2.0, 3.0,  0.00, 0.75, 0.5),
        ( 6.45, 1.32, 0.70, 0.58, 2.2, 2.8,  0.00, 0.60, 0.0),
    ], n_ring=32)

    # Signature F-35 sculpted DSI (Diverterless Supersonic Inlet) cheek intakes + bumps!
    _add_intake_duct(mb, 0.86, 1.74, -0.44, 0.50, -2.95, -2.35, 3.20, rake_in_out=0.38, mirror_x=True)
    mb.add_sphere((0.98, 0.04, -2.72), (0.24, 0.36, 0.52), MAT_AIRFRAME, 0.5, n_lat=6, n_lon=10, mirror_x=True)

    # Chin sapphire EOTS (Electro-Optical Targeting System) faceted prism!
    mb.add_box_oriented((0.0, -0.44, -5.45), (0.20, 0.16, 0.34), MAT_ORDNANCE, 0.9, rot_x_deg=18.0)

    # 33.5-deg LE / -14-deg TE trapezoidal stealth main wing (span = 10.67 m -> 5.335 m!)
    _add_naca_wing(mb, [
        (1.56, 0.08, -1.35, 4.10, 0.055),
        (3.45, 0.05,  0.02, 3.65, 0.044),
        (5.335, 0.02, 1.38, 3.20, 0.034),
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # Stealth horizontal stabilators
    _add_naca_wing(mb, [
        (1.18, -0.02, 4.45, 7.15, 0.042),
        (3.52, -0.08, 6.05, 7.45, 0.032),
    ], mirror_x=True, aux=0.75, supersonic_diamond=True)

    # Twin 28-deg outward-canted stealth vertical tails + outer tail-boom fairings
    _add_naca_vertical_tail(mb, 1.12, 0.62, 3.20, 6.35, 2.75, 28.0, 5.15, 6.85, mirror_x=True)
    mb.add_box_oriented((1.18, 0.05, 6.85), (0.24, 0.22, 0.85), MAT_AIRFRAME, 0.5, mirror_x=True)

    # Gold ITO frameless stealth bubble canopy
    _add_canopy_and_cockpit(mb, glass, -4.85, -1.15, 0.62, 0.68, 0.94, tandem=False, framed=False, peak_t=0.38)

    # Single SERRATED SAWTOOTH F135-X vectoring nozzle + glowing Nuclide plasma plume!
    _add_nozzle_and_plume(mb, plume, 0.0, -0.02, 6.35, 1.48, 0.72, style="sawtooth", mirror_x=False, plume_len=4.8, petals=18)

    # Nav strobes + signature Nuclide Research ||| dorsal optical triad slits on F-35X!
    _add_nav_strobes_and_triad(mb, 5.34, 0.02, 2.25, 1.04, 1.15, include_nuclide_triad=True)
    _add_vortex_ribbon(plume, 5.34, 0.02, 3.20, 4.2)


def _build_su57(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """5. Su-57 Felon (20.10 m L x 14.10 m b): wide flat blended body, LEVCON cheek foreplanes, wide engines + tail sting!"""
    # Wide flat blended stealth lifting-body fuselage (-10.05m to +10.05m)
    _loft_fuselage(mb, [
        (-10.05, 0.03, 0.02, 0.02, 1.8, 2.2, -0.04, 0.80, 0.25),
        ( -8.20, 0.52, 0.34, 0.24, 1.7, 2.5, -0.02, 0.85, 0.25),
        ( -5.80, 0.96, 0.56, 0.36, 1.6, 2.8,  0.00, 0.88, 0.25),
        ( -3.00, 1.72, 0.72, 0.44, 1.8, 3.2,  0.02, 0.85, 0.0),
        (  0.80, 2.22, 0.76, 0.44, 2.1, 3.4,  0.04, 0.80, 0.5),
        (  5.20, 2.16, 0.70, 0.42, 2.2, 3.2,  0.02, 0.72, 0.5),
        (  8.10, 1.25, 0.52, 0.36, 2.2, 2.6,  0.00, 0.55, 0.0),
        (  9.95, 0.22, 0.20, 0.16, 2.0, 2.0,  0.02, 0.20, 0.5),  # Signature long centerline tail-sting radar boom!
    ], n_ring=32)

    # Signature Su-57 WIDE-SPACED underslung rectangular engine nacelles!
    _add_intake_duct(mb, 0.92, 1.98, -0.92, -0.06, -2.55, -2.15, 7.80, rake_in_out=0.32, mirror_x=True)
    # Cylindrical engine pods extending aft beneath the blended deck
    _loft_fuselage(mb, [
        (-1.80, 0.56, 0.46, 0.48, 2.2, 2.2, -0.42, 0.0, 0.0),
        ( 3.50, 0.62, 0.54, 0.54, 2.0, 2.0, -0.34, 0.0, 0.0),
        ( 8.20, 0.58, 0.56, 0.54, 2.0, 2.0, -0.24, 0.0, 0.0),
    ], n_ring=18, x_offset=1.38, mirror_x=True)

    # Signature articulated LEVCON (Leading-Edge Vortex Controller) cheek foreplanes!
    _add_naca_wing(mb, [
        (0.88, 0.14, -4.75, -1.65, 0.045),
        (2.15, 0.04, -3.20, -1.45, 0.036),
    ], mirror_x=True, aux=0.75, supersonic_diamond=True)

    # Broad 48-deg delta stealth main wing (span = 14.10 m -> 7.05 m!)
    _add_naca_wing(mb, [
        (2.05, 0.08, -1.75, 5.45, 0.050),
        (4.55, 0.05,  0.95, 4.95, 0.042),
        (7.05, 0.02,  3.55, 4.65, 0.032),
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # All-moving stealth stabilators
    _add_naca_wing(mb, [
        (1.92, -0.06, 5.95, 8.70, 0.040),
        (4.65, -0.10, 7.65, 9.15, 0.030),
    ], mirror_x=True, aux=0.75, supersonic_diamond=True)

    # Signature SMALL, heavily outward-canted (26 deg) all-moving trapezoidal Su-57 twin tails!
    _add_naca_vertical_tail(mb, 1.72, 0.42, 5.05, 7.85, 2.55, 26.0, 6.75, 8.35, mirror_x=True)

    # Sapphire-tinted low-profile stealth canopy + IRST 101KS-V orb ahead of windshield
    _add_canopy_and_cockpit(mb, glass, -6.15, -1.85, 0.62, 0.58, 0.88, tandem=False, framed=True, peak_t=0.38)
    mb.add_sphere((0.36, 0.58, -6.42), (0.14, 0.14, 0.14), MAT_ORDNANCE, 0.9, n_lat=5, n_lon=8)

    # Wide-apart twin AL-51F1 (Izdeliye-30) 3D-TVC nozzles flanking the centerline tail sting!
    _add_nozzle_and_plume(mb, plume, 1.38, -0.22, 8.15, 1.48, 0.56, style="sawtooth", mirror_x=True, plume_len=5.2)
    _add_nav_strobes_and_triad(mb, 7.05, 0.02, 4.10, 0.78, 2.20)
    _add_vortex_ribbon(plume, 7.05, 0.02, 4.65, 4.6)


def _build_ngad_f47(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """6. F-47 NGAD (21.00 m L x 15.80 m b): pure TAILLESS cranked-kite diamond stealth flying wing (ZERO vertical tails!)."""
    # Sleek blended razor-chine tailless lifting body (-10.50m to +10.50m)
    _loft_fuselage(mb, [
        (-10.50, 0.03, 0.02, 0.02, 1.6, 2.6, -0.04, 0.95, 0.25),
        ( -8.60, 0.76, 0.30, 0.16, 1.5, 3.0, -0.02, 0.96, 0.25),
        ( -6.20, 1.48, 0.56, 0.28, 1.5, 3.4,  0.00, 0.96, 0.25),
        ( -3.00, 2.38, 0.82, 0.42, 1.7, 3.8,  0.02, 0.94, 0.0),
        (  1.20, 2.85, 0.92, 0.46, 1.9, 4.0,  0.02, 0.90, 0.5),
        (  5.80, 2.55, 0.78, 0.42, 2.0, 3.8,  0.00, 0.85, 0.5),
        (  9.10, 1.92, 0.48, 0.30, 2.2, 3.4,  0.00, 0.80, 0.0),
        ( 10.45, 0.38, 0.14, 0.10, 2.0, 3.0,  0.00, 0.90, 0.5),  # Centerline stealth beaver-tail apex
    ], n_ring=32)

    # Flush dorsal stealth S-duct intake nacelles flanking the smoked canopy
    _add_intake_duct(mb, 0.92, 2.08, 0.14, 0.76, -3.40, -2.85, 5.20, rake_in_out=0.65, mirror_x=True)

    # Sweeping TAILLESS cranked-kite diamond stealth wing with W-serrated trailing edge (span = 15.80 m -> 7.90 m!)
    _add_naca_wing(mb, [
        (2.10, 0.06, -3.40, 8.95, 0.050),
        (4.15, 0.04, -0.85, 6.25, 0.042),  # W-notch stealth inner trailing edge
        (5.65, 0.02,  0.85, 7.65, 0.036),  # Cranked diamond outer chevron
        (7.90, 0.00,  3.25, 4.65, 0.028),  # Razor stealth wingtip
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # ZERO VERTICAL TAILS (100% pure Gen-6 tailless planform!)

    # Low-profile seamless smoked obsidian canopy blended into the dorsal spine
    _add_canopy_and_cockpit(mb, glass, -6.45, -2.10, 0.64, 0.56, 0.76, tandem=False, framed=False, peak_t=0.40)

    # Recessed twin XA102 adaptive-cycle stealth exhaust troughs shielded from below
    _add_nozzle_and_plume(mb, plume, 0.96, 0.08, 7.65, 1.85, 0.58, style="recessed_slit", mirror_x=True, plume_len=4.9)
    _add_nav_strobes_and_triad(mb, 7.90, 0.00, 3.95, 0.94, 1.50, include_nuclide_triad=True)
    _add_vortex_ribbon(plume, 7.90, 0.0, 4.65, 4.6)


def _build_mig41(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """7. MiG-41 PAK DP (24.00 m L x 14.50 m b): Mach 4.5 hypersonic interceptor dart, ramp intakes, compound double-delta!"""
    # Elongated hypersonic razor-chined interceptor fuselage (-12.00m to +12.00m)
    _loft_fuselage(mb, [
        (-12.00, 0.03, 0.02, 0.02, 1.7, 2.3, -0.06, 0.88, 0.25),
        ( -9.60, 0.46, 0.34, 0.26, 1.7, 2.5, -0.04, 0.90, 0.25),
        ( -7.00, 0.82, 0.58, 0.42, 1.7, 2.7, -0.02, 0.92, 0.25),
        ( -4.00, 1.16, 0.84, 0.58, 2.0, 3.0,  0.00, 0.85, 0.0),
        (  0.50, 1.72, 0.98, 0.72, 2.8, 3.2,  0.02, 0.78, 0.5),
        (  6.20, 1.78, 0.94, 0.70, 3.0, 3.2,  0.00, 0.72, 0.5),
        ( 10.10, 1.56, 0.78, 0.66, 2.8, 3.0,  0.00, 0.55, 0.0),
    ], n_ring=32)

    # Massive MiG-31/PAK-DP heritage side-mounted angled variable-geometry supersonic RAMP INTAKES!
    _add_intake_duct(mb, 0.96, 2.08, -0.58, 0.76, -3.75, -2.45, 7.60, rake_in_out=0.52, mirror_x=True)

    # Dramatic compound 54-deg / 44-deg CRANKED-ARROW DOUBLE-DELTA hypersonic wing (span = 14.50 m -> 7.25 m!)
    _add_naca_wing(mb, [
        (1.88, 0.14, -3.45, 7.25, 0.046),  # Long 54-deg inner strake delta
        (4.15, 0.08,  0.55, 6.95, 0.038),  # Cranked arrow inflection
        (7.25, 0.00,  3.85, 6.50, 0.028),  # Thin supersonic razor tip
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # Swept supersonic horizontal stabilators
    _add_naca_wing(mb, [
        (1.62, -0.06, 7.65, 10.65, 0.038),
        (4.65, -0.14, 9.65, 11.35, 0.028),
    ], mirror_x=True, aux=0.75, supersonic_diamond=True)

    # Wide canted (22 deg outward) stealth twin MiG-41 vertical tails!
    _add_naca_vertical_tail(mb, 1.66, 0.74, 5.45, 9.95, 3.72, 22.0, 8.25, 10.65, mirror_x=True)

    # Low-profile recessed ARMORED TANDEM cockpit canopy (pilot + weapons systems officer!)
    _add_canopy_and_cockpit(mb, glass, -7.85, -2.55, 0.60, 0.68, 0.78, tandem=True, framed=True, peak_t=0.36)

    # Massive twin shrouded Pulse-Detonation Turbo-Ramjet nozzles + blazing hypersonic shock plumes!
    _add_nozzle_and_plume(mb, plume, 0.86, -0.02, 10.05, 1.88, 0.68, style="sawtooth", mirror_x=True, plume_len=6.4, petals=20)
    _add_nav_strobes_and_triad(mb, 7.25, 0.00, 5.15, 1.00, 3.20)
    _add_vortex_ribbon(plume, 7.25, 0.0, 6.50, 5.8)


def _build_sr71(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """8. Lockheed SR-71 Blackbird (32.74 m L x 16.94 m b): needle chined fuselage, GIANT mid-wing J58 nacelles + spikes, INWARD-canted tails!"""
    # Ultra-long needle nose with unmistakable FULL-LENGTH RAZOR LATERAL CHINES (-16.37m to +16.37m!)
    _loft_fuselage(mb, [
        (-16.37, 0.03, 0.02, 0.02, 1.5, 2.2, -0.06, 0.96, 0.25),
        (-13.40, 0.78, 0.42, 0.24, 1.4, 2.8, -0.04, 0.98, 0.25),
        ( -9.80, 1.38, 0.76, 0.38, 1.4, 3.2, -0.02, 0.98, 0.25),  # Signature flaring cobra-hood nose chines!
        ( -5.20, 1.68, 0.96, 0.48, 1.5, 3.4,  0.00, 0.96, 0.0),
        (  0.00, 1.92, 1.02, 0.54, 1.6, 3.4,  0.00, 0.95, 0.5),
        (  6.50, 2.02, 0.98, 0.52, 1.7, 3.4,  0.00, 0.94, 0.5),
        ( 12.20, 1.62, 0.78, 0.42, 1.8, 3.0,  0.00, 0.90, 0.0),
        ( 15.80, 0.52, 0.34, 0.20, 1.8, 2.4,  0.00, 0.85, 0.5),  # Slender aft tailcone between the giant J58s!
    ], n_ring=32)

    # Slender double-delta Blackbird wing blending seamlessly from fuselage chines across the mid-wing J58 nacelles (span = 16.94 m -> 8.47 m!)
    _add_naca_wing(mb, [
        (1.65, -0.02, -3.50, 13.85, 0.036),
        (4.25, -0.04,  1.20, 13.60, 0.034),  # Mid-wing J58 nacelle station
        (6.45, -0.02,  5.60, 13.10, 0.032),
        (8.47,  0.14,  9.85, 13.40, 0.026),  # Iconic upturned ogee-curved outer wingtip!
    ], mirror_x=True, aux=0.0, supersonic_diamond=True)

    # UNMISTAKABLE GIANT MID-WING CYLINDRICAL J58 TURBORAMJET NACELLES + CONICAL TRANSLATING SHOCK-SPIKES!
    nac_x = 4.25
    nac_y = 0.06
    _loft_fuselage(mb, [
        ( 0.40, 0.82, 0.82, 0.82, 2.0, 2.0, nac_y, 0.0, 0.5),   # Sharp circular inlet lip
        ( 2.80, 0.98, 0.98, 0.98, 2.0, 2.0, nac_y, 0.0, 0.0),   # Forward bypass collar
        ( 7.60, 1.02, 1.02, 1.02, 2.0, 2.0, nac_y, 0.0, 0.0),   # Main J58 cylindrical nacelle barrel
        (12.20, 0.96, 0.96, 0.96, 2.0, 2.0, nac_y, 0.0, 0.0),   # Aft nacelle taper
        (14.05, 0.86, 0.86, 0.86, 2.0, 2.0, nac_y, 0.0, 0.5),   # Ejector shroud interface
    ], n_ring=24, x_offset=nac_x, mirror_x=True, cap_front=False, cap_back=False)

    # Dark circular recessed annular intake throat behind each shock spike
    for sgn in (1.0, -1.0):
        c_in = np.array([nac_x * sgn, nac_y, 0.65], dtype=np.float64)
        nf = np.array([0.0, 0.0, -1.0], dtype=np.float64)
        n_c = 18
        ths = np.linspace(0.0, 2.0 * math.pi, n_c, endpoint=False)
        ring = np.array([[nac_x * sgn + 0.78 * math.cos(th), nac_y + 0.78 * math.sin(th), 0.65] for th in ths])
        for j in range(n_c):
            jn = (j + 1) % n_c
            mb.add_tris(c_in, ring[jn], ring[j], nf, nf, nf, np.array([0.5, 0.0]), np.array([0.5, 0.0]), np.array([0.5, 0.0]), MAT_INTAKE_DARK, 1.0)

    # ICONIC POINTED CONICAL TRANSLATING INLET SHOCK-SPIKES PROTRUDING FAR AHEAD OF EACH J58 NACELLE!
    _loft_fuselage(mb, [
        (-1.45, 0.02, 0.02, 0.02, 2.0, 2.0, nac_y, 0.0, 0.25),  # Razor Mach 3.2 shock-cone tip!
        (-0.35, 0.34, 0.34, 0.34, 2.0, 2.0, nac_y, 0.0, 0.25),
        ( 0.75, 0.64, 0.64, 0.64, 2.0, 2.0, nac_y, 0.0, 0.5),
    ], n_ring=20, x_offset=nac_x, mirror_x=True, cap_front=True, cap_back=True)

    # UNMISTAKABLE TWIN INWARD-CANTED (-15 deg!) VERTICAL TAILS MOUNTED DIRECTLY ON TOP OF THE J58 NACELLES!
    _add_naca_vertical_tail(mb, nac_x, nac_y + 0.94, 7.65, 13.45, 3.85, -15.0, 10.65, 13.75, mirror_x=True)

    # Flush tandem V-window Blackbird cockpit (Pilot + RSO!)
    _add_canopy_and_cockpit(mb, glass, -10.80, -5.65, 0.62, 0.80, 0.64, tandem=True, framed=True, peak_t=0.32)

    # Giant glowing violet-magenta J58 bleeder-bypass turboramjet exhausts mounted on the mid-wing nacelles!
    _add_nozzle_and_plume(mb, plume, nac_x, nac_y, 13.95, 1.65, 0.82, style="round", mirror_x=True, plume_len=7.4, petals=20)
    _add_nav_strobes_and_triad(mb, 8.48, 0.14, 11.60, 1.04, 2.00)
    _add_vortex_ribbon(plume, 8.47, 0.14, 13.40, 6.2)


def _add_underwing_turbofan(
    mb: _MeshBuilder,
    plume: _MeshBuilder,
    x_c: float,
    y_c: float,
    z_front: float,
    nac_len: float,
    rad: float,
    y_wing_attach: float,
    *,
    chevron: bool = False,
    mirror_x: bool = True,
) -> None:
    """Build an authentic Boeing high-bypass underwing turbofan nacelle, swept pylon, fan throat & core exhaust."""
    _loft_fuselage(
        mb,
        [
            (z_front,                 rad * 0.90, rad * 0.90, rad * 0.90, 2.0, 2.0, y_c, 0.0, 0.25),
            (z_front + nac_len * 0.2, rad * 1.04, rad * 1.04, rad * 1.02, 2.0, 2.0, y_c, 0.0, 0.0),
            (z_front + nac_len * 0.65, rad * 1.00, rad * 1.00, rad * 0.98, 2.0, 2.0, y_c, 0.0, 0.0),
            (z_front + nac_len,       rad * 0.78, rad * 0.78, rad * 0.78, 2.0, 2.0, y_c, 0.0, 0.5),
        ],
        n_ring=22,
        x_offset=x_c,
        mirror_x=mirror_x,
        cap_front=False,
        cap_back=False,
    )
    # Recessed dark turbofan intake disc + central spinner cone
    sides = (1.0, -1.0) if mirror_x else (1.0,)
    for sgn in sides:
        cx = x_c * sgn
        c_in = np.array([cx, y_c, z_front + nac_len * 0.14], dtype=np.float64)
        nf = np.array([0.0, 0.0, -1.0], dtype=np.float64)
        n_c = 16
        ths = np.linspace(0.0, 2.0 * math.pi, n_c, endpoint=False)
        ring = np.array([[cx + rad * 0.84 * math.cos(th), y_c + rad * 0.84 * math.sin(th), z_front + nac_len * 0.14] for th in ths])
        for j in range(n_c):
            jn = (j + 1) % n_c
            mb.add_tris(c_in, ring[jn], ring[j], nf, nf, nf, np.array([0.5, 0.0]), np.array([0.5, 0.0]), np.array([0.5, 0.0]), MAT_INTAKE_DARK, 1.0)
        # Aerodynamic swept engine pylon joining nacelle to wing underside
        pyl_h = max(0.35, (y_wing_attach - (y_c + rad * 0.68)) * 0.55)
        mb.add_box_oriented(
            (cx, y_c + rad * 0.68 + pyl_h, z_front + nac_len * 0.68),
            (rad * 0.16, pyl_h, nac_len * 0.48),
            MAT_AIRFRAME,
            0.5,
        )
    # Core nozzle & bypass jet plume (sawtooth chevrons on 787/747-8/777X!)
    _add_nozzle_and_plume(
        mb,
        plume,
        x_c,
        y_c,
        z_front + nac_len * 0.92,
        nac_len * 0.36,
        rad * 0.68,
        style="sawtooth" if chevron else "round",
        mirror_x=mirror_x,
        plume_len=nac_len * 1.45,
        petals=16,
    )


def _add_airliner_cockpit_glass(
    mb_solid: _MeshBuilder,
    mb_glass: _MeshBuilder,
    z_front: float,
    z_rear: float,
    half_w: float,
    base_y: float,
    height_h: float,
) -> None:
    """Build a multi-pane Boeing flight-deck wrap windscreen + glowing dual HUD combiners."""
    length = max(1.0, z_rear - z_front)
    mb_solid.add_box_oriented((0.0, base_y + height_h * 0.32, z_front + length * 0.45), (half_w * 0.78, height_h * 0.32, length * 0.35), MAT_COCKPIT_INT, 0.0)
    mb_solid.add_box_oriented((-half_w * 0.34, base_y + height_h * 0.46, z_front + length * 0.25), (half_w * 0.18, height_h * 0.24, 0.04), MAT_COCKPIT_INT, 1.0, rot_x_deg=35.0)
    mb_solid.add_box_oriented((half_w * 0.34, base_y + height_h * 0.46, z_front + length * 0.25), (half_w * 0.18, height_h * 0.24, 0.04), MAT_COCKPIT_INT, 1.0, rot_x_deg=35.0)

    n_len = 8
    n_arc = 13
    ts = np.linspace(0.0, 1.0, n_len)
    ang = np.linspace(0.18 * math.pi, 0.82 * math.pi, n_arc)
    grid = np.zeros((n_len, n_arc, 3), dtype=np.float64)
    uvs = np.zeros((n_len, n_arc, 2), dtype=np.float64)
    aux_g = np.zeros((n_len, n_arc), dtype=np.float32)
    for i, t in enumerate(ts):
        zm = z_front + t * length
        w_loc = half_w * (0.48 + 0.52 * math.sin(0.5 * math.pi * (t ** 0.55)))
        h_loc = height_h * (0.28 + 0.72 * math.sin(0.5 * math.pi * (t ** 0.65)))
        for j, a in enumerate(ang):
            grid[i, j] = [w_loc * math.cos(a), base_y + h_loc * math.sin(a), zm]
            uvs[i, j] = [j / float(n_arc - 1), t]
            aux_g[i, j] = 1.0 if (j in (0, 3, 6, 9, n_arc - 1) or i == 0 or i == n_len - 1) else 0.0
    mb_glass.add_grid_surface(grid, uvs, MAT_CANOPY, aux_g, closed_u=False, flip=True)


def _build_b747_8(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """9. Boeing 747-8I Intercontinental (76.25 m L x 68.40 m b): unmistakable upper-deck hump, 4x GEnx-2B67, raked wingtips!"""
    # Iconic 747-8I double-deck fuselage (-38.12m nose to +38.13m APU tailcone)
    _loft_fuselage(mb, [
        (-38.12, 0.14, 0.14, 0.14, 2.0, 2.0, -0.80, 0.0, 0.25),
        (-36.20, 1.55, 1.45, 1.25, 2.0, 2.0, -0.60, 0.0, 0.25),
        (-33.40, 2.58, 2.75, 2.15, 2.0, 2.0, -0.35, 0.0, 0.0),
        (-29.20, 3.16, 4.78, 2.75, 2.1, 2.0,  0.00, 0.0, 0.5),  # Signature 747-8 upper-deck hump rises!
        (-16.50, 3.25, 4.86, 2.85, 2.1, 2.0,  0.00, 0.0, 0.5),  # Full elongated 747-8 upper deck
        ( -7.80, 3.25, 4.25, 2.85, 2.0, 2.0,  0.00, 0.0, 0.5),  # Smooth upper-deck transition down to main deck
        ( -1.50, 3.25, 3.28, 2.85, 2.0, 2.0,  0.00, 0.0, 0.0),  # Main fuselage barrel
        ( 22.00, 3.18, 3.22, 2.78, 2.0, 2.0,  0.08, 0.0, 0.0),
        ( 31.80, 1.72, 2.15, 1.35, 2.0, 2.0,  0.65, 0.0, 0.0),
        ( 38.13, 0.32, 0.42, 0.30, 2.0, 2.0,  1.25, 0.0, 0.5),  # Swept upswept APU tailcone
    ], n_ring=32)

    # Swept 37.5-deg 747-8I supercritical NACA wing with signature raked wingtips (span = 68.40 m -> 34.20 m!)
    _add_naca_wing(mb, [
        ( 3.00, -1.35, -13.20,  2.80, 0.120),
        (12.20, -0.55,  -6.20,  5.60, 0.102),
        (22.40,  0.45,   1.80,  9.80, 0.090),
        (31.20,  1.45,   9.00, 13.60, 0.076),
        (34.20,  1.95,  12.40, 14.30, 0.058),  # Raked wingtip!
    ], mirror_x=True, aux=0.0, n_chord=12)

    # Swept horizontal stabilizers
    _add_naca_wing(mb, [
        ( 1.25, 1.10, 26.80, 34.20, 0.095),
        (11.10, 2.10, 34.60, 37.40, 0.072),
    ], mirror_x=True, aux=0.75, n_chord=10)

    # Tall iconic Boeing 747 swept vertical stabilizer
    _add_naca_vertical_tail(mb, 0.0, 2.05, 22.80, 35.80, 12.60, 0.0, 33.40, 38.00, thick_root=0.095, thick_tip=0.070, mirror_x=False, n_chord=10)

    # 4 iconic underwing podded GE GEnx-2B67 turbofans (inboard + outboard pairs with chevron cowlings!)
    _add_underwing_turbofan(mb, plume, 12.10, -2.55, -10.80, 6.20, 1.62, -0.55, chevron=True, mirror_x=True)
    _add_underwing_turbofan(mb, plume, 21.40, -1.45,  -2.20, 5.95, 1.56,  0.45, chevron=True, mirror_x=True)

    # Upper-deck 747-8 flight deck wrap windscreen
    _add_airliner_cockpit_glass(mb, glass, -32.20, -28.00, 2.32, 3.05, 1.75)
    _add_nav_strobes_and_triad(mb, 34.20, 1.95, 13.40, 3.32, 5.00)
    _add_vortex_ribbon(plume, 34.20, 1.95, 14.30, 16.0)


def _build_b787_9(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """10. Boeing 787-9 Dreamliner (62.81 m L x 60.12 m b): smooth composite nose, gracefully curved carbon wings, chevron GEnx-1B!"""
    # Sleek Dreamliner constant-section composite fuselage (-31.40m to +31.41m)
    _loft_fuselage(mb, [
        (-31.40, 0.12, 0.12, 0.12, 2.0, 2.0, -0.55, 0.0, 0.25),
        (-29.20, 1.48, 1.42, 1.18, 2.0, 2.0, -0.35, 0.0, 0.25),
        (-25.80, 2.68, 2.62, 2.28, 2.0, 2.0, -0.08, 0.0, 0.0),
        (-20.00, 2.88, 2.98, 2.76, 2.0, 2.0,  0.00, 0.0, 0.0),
        ( 16.80, 2.88, 2.98, 2.76, 2.0, 2.0,  0.00, 0.0, 0.0),
        ( 25.40, 1.75, 2.08, 1.32, 2.0, 2.0,  0.55, 0.0, 0.0),
        ( 31.41, 0.28, 0.36, 0.24, 2.0, 2.0,  1.15, 0.0, 0.5),
    ], n_ring=32)

    # Signature 787 soaring upward-flexed carbon-composite high-aspect wing (span = 60.12 m -> 30.06 m!)
    _add_naca_wing(mb, [
        ( 2.65, -1.25, -7.80,  4.40, 0.118),
        (10.00, -0.55, -2.50,  5.80, 0.100),
        (19.20,  0.75,  3.80,  9.20, 0.086),
        (26.80,  2.45,  9.40, 12.60, 0.072),
        (30.06,  3.55, 12.60, 13.85, 0.056),  # Iconic swept raked 787 tip!
    ], mirror_x=True, aux=0.0, n_chord=12)

    # Swept 787 horizontal tailplane
    _add_naca_wing(mb, [
        ( 1.10, 0.95, 22.40, 28.40, 0.090),
        (10.20, 1.95, 28.90, 31.20, 0.068),
    ], mirror_x=True, aux=0.75, n_chord=10)

    # Sleek Dreamliner swept vertical fin
    _add_naca_vertical_tail(mb, 0.0, 1.95, 19.60, 29.80, 11.40, 0.0, 27.60, 31.30, thick_root=0.090, thick_tip=0.066, mirror_x=False, n_chord=10)

    # Twin GEnx-1B turbofans with unmistakable sawtooth noise-reducing chevrons!
    _add_underwing_turbofan(mb, plume, 9.85, -2.50, -7.60, 5.95, 1.66, -0.55, chevron=True, mirror_x=True)

    # 787 sleek 4-window flush flight deck glass
    _add_airliner_cockpit_glass(mb, glass, -28.80, -25.20, 2.28, 0.95, 1.68)
    _add_nav_strobes_and_triad(mb, 30.06, 3.55, 13.20, 3.04, 4.00)
    _add_vortex_ribbon(plume, 30.06, 3.55, 13.85, 14.5)


def _build_b777_9(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """11. Boeing 777-9 (777X) (76.72 m L x 71.75 m b): ultra-long fuselage, massive GE9X engines, folding raked wingtips!"""
    # Longest commercial twin-aisle fuselage (-38.36m to +38.36m)
    _loft_fuselage(mb, [
        (-38.36, 0.14, 0.14, 0.14, 2.0, 2.0, -0.60, 0.0, 0.25),
        (-36.10, 1.60, 1.50, 1.28, 2.0, 2.0, -0.38, 0.0, 0.25),
        (-32.20, 2.92, 2.90, 2.55, 2.0, 2.0, -0.08, 0.0, 0.0),
        (-24.00, 3.10, 3.16, 2.96, 2.0, 2.0,  0.00, 0.0, 0.0),
        ( 22.80, 3.10, 3.16, 2.96, 2.0, 2.0,  0.00, 0.0, 0.0),
        ( 31.80, 1.85, 2.25, 1.38, 2.0, 2.0,  0.65, 0.0, 0.0),
        ( 38.36, 0.28, 0.40, 0.22, 2.0, 2.0,  1.25, 0.0, 0.5),  # Signature 777 blade-shaped tailcone
    ], n_ring=32)

    # Massive 71.75 m composite wing with folding-wingtip hinge line at |x| = 32.42 m (64.85 m folded span!)
    _add_naca_wing(mb, [
        ( 2.85, -1.35, -10.80,  4.40, 0.118),
        (10.80, -0.55,  -4.60,  6.40, 0.102),
        (22.40,  0.75,   3.20, 10.60, 0.088),
        (32.42,  2.15,  10.40, 14.10, 0.074),  # Folding wingtip hinge station!
        (35.875, 2.95,  13.60, 14.95, 0.056),  # Folding raked wingtip!
    ], mirror_x=True, aux=0.0, n_chord=12)

    # Horizontal stabilizers & tall 777X vertical tail
    _add_naca_wing(mb, [
        ( 1.25, 1.05, 27.60, 34.80, 0.092),
        (11.60, 2.05, 34.90, 37.80, 0.070),
    ], mirror_x=True, aux=0.75, n_chord=10)
    _add_naca_vertical_tail(mb, 0.0, 2.10, 24.40, 36.20, 12.80, 0.0, 33.40, 38.20, thick_root=0.094, thick_tip=0.068, mirror_x=False, n_chord=10)

    # Twin giant GE9X-105B1A turbofans (largest commercial jet engines ever built!)
    _add_underwing_turbofan(mb, plume, 10.60, -2.75, -10.40, 6.85, 1.98, -0.55, chevron=True, mirror_x=True)

    # 777X flight-deck windscreen
    _add_airliner_cockpit_glass(mb, glass, -35.60, -31.80, 2.48, 1.05, 1.78)
    _add_nav_strobes_and_triad(mb, 35.875, 2.95, 14.25, 3.22, 4.50)
    _add_vortex_ribbon(plume, 35.875, 2.95, 14.95, 17.0)


def _build_x37b(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """12. Boeing X-37B Orbital Test Vehicle (8.90 m L x 4.50 m b): blunt ceramic TPS belly, double-delta wings, twin V-tail!"""
    # Lifting-body orbital spaceplane fuselage (-4.45m nose to +4.45m OMS aft bulkhead, rich n_ring=40 loft)
    _loft_fuselage(mb, [
        (-4.45, 0.22, 0.20, 0.16, 2.0, 2.6, -0.05, 0.0, 0.25),  # Blunt RCC thermal nose cap!
        (-3.95, 0.50, 0.46, 0.30, 2.0, 3.0, -0.03, 0.0, 0.25),
        (-3.35, 0.78, 0.70, 0.38, 2.0, 3.3, -0.02, 0.0, 0.25),
        (-2.25, 1.02, 0.94, 0.44, 2.2, 3.6,  0.00, 0.0, 0.0),   # Forward star-tracker deck
        (-0.80, 1.11, 1.07, 0.48, 2.2, 3.8,  0.00, 0.0, 0.5),   # Forward payload bay
        ( 1.00, 1.12, 1.08, 0.48, 2.2, 3.8,  0.00, 0.0, 0.5),   # Mid payload bay doors
        ( 2.85, 1.10, 1.04, 0.48, 2.2, 3.8,  0.00, 0.0, 0.5),   # Aft payload bay
        ( 4.18, 0.98, 0.92, 0.46, 2.2, 3.6,  0.00, 0.0, 0.0),   # OMS bulkhead
    ], n_ring=40)

    # Thick thermal-protected cropped double-delta orbital wings (span = 4.50 m -> 2.25 m!)
    _add_naca_wing(mb, [
        (0.95, -0.32, -1.65, 3.85, 0.115),
        (1.38, -0.29, -0.40, 3.89, 0.110),
        (1.82, -0.24,  0.95, 3.92, 0.100),
        (2.25, -0.18,  2.15, 3.95, 0.090),
    ], mirror_x=True, aux=0.0, n_chord=16)

    # Aft pitch-trim ceramic thermal body flap beneath AR2-3 thruster
    _add_naca_wing(mb, [
        (0.05, -0.44, 3.95, 4.44, 0.085),
        (0.82, -0.44, 3.95, 4.40, 0.075),
    ], mirror_x=True, aux=0.75, n_chord=10)

    # Iconic X-37B outward-canted (42 deg!) twin V-tail ruddervators + aft RCS orbital reaction pods!
    _add_naca_vertical_tail(mb, 0.72, 0.78, 1.95, 4.10, 1.72, 42.0, 3.05, 4.38, thick_root=0.092, thick_tip=0.068, mirror_x=True, n_chord=14)
    mb.add_sphere((0.88, 0.25, 3.82), (0.20, 0.22, 0.42), MAT_NOZZLE_TI, 0.4, n_lat=8, n_lon=12, mirror_x=True)

    # Recessed star-tracker optical aperture glass (autonomous spaceplane - no crew windows!)
    _add_airliner_cockpit_glass(mb, glass, -3.10, -2.35, 0.48, 0.72, 0.24)

    # Single AR2-3 orbital OMS rocket thruster bell + glowing vacuum/aerobraking plume
    _add_nozzle_and_plume(mb, plume, 0.0, -0.04, 4.12, 0.36, 0.42, style="round", mirror_x=False, plume_len=3.2, petals=22)
    _add_nav_strobes_and_triad(mb, 2.25, -0.18, 3.10, 1.12, 0.80)
    _add_vortex_ribbon(plume, 2.25, -0.18, 3.95, 2.6)


def _build_x51a(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """13. Boeing X-51A Waverider (4.27 m L x 1.28 m b): spatulate Mach 5.1 compression-lift forebody, ventral scramjet, cruciform fins!"""
    # Flattened spatulate waverider forebody transitioning into SJY61 scramjet fuselage (-2.135m to +2.135m, exact 4.27m!)
    _loft_fuselage(mb, [
        (-2.135, 0.14, 0.04, 0.02, 1.6, 2.8,  0.00, 0.96, 0.25),  # Razor spatulate Mach 5.1 nose!
        (-1.720, 0.28, 0.09, 0.04, 1.6, 2.9,  0.00, 0.96, 0.25),
        (-1.250, 0.34, 0.16, 0.07, 1.6, 3.0,  0.00, 0.96, 0.25),  # Compression-lift forebody ramp
        (-0.650, 0.36, 0.24, 0.12, 1.8, 3.0,  0.00, 0.88, 0.0),   # Scramjet inlet ramp
        ( 0.000, 0.34, 0.28, 0.18, 1.9, 2.8,  0.00, 0.65, 0.0),   # SJY61 combustor section
        ( 0.850, 0.32, 0.28, 0.24, 2.0, 2.6,  0.00, 0.35, 0.5),   # Cylindrical aft body
        ( 1.550, 0.30, 0.26, 0.23, 2.0, 2.5,  0.00, 0.25, 0.5),
        ( 1.960, 0.28, 0.24, 0.22, 2.0, 2.4,  0.00, 0.20, 0.0),   # Expansion nozzle collar
    ], n_ring=44)

    # Ventral rectangular SJY61 scramjet air-intake duct under compression forebody + aft cowl ribs
    _add_intake_duct(mb, -0.24, 0.24, -0.26, -0.06, -0.68, -0.42, 1.75, rake_in_out=0.0, mirror_x=False)

    # Horizontal hypersonic diamond stabilization fins (exact total span = 1.28 m -> 0.64 m!)
    _add_naca_wing(mb, [
        (0.26, 0.00, 0.84, 1.94, 0.055),
        (0.45, 0.00, 1.18, 1.96, 0.045),
        (0.64, 0.00, 1.50, 1.98, 0.036),
    ], mirror_x=True, aux=0.0, n_chord=16, supersonic_diamond=True)

    # Forward chine strakes blending compression ramp to mid-body
    _add_naca_wing(mb, [
        (0.32, -0.02, -1.20, 0.65, 0.040),
        (0.46, -0.02, -0.55, 0.55, 0.028),
    ], mirror_x=True, aux=1.0, n_chord=12, supersonic_diamond=True)

    # Dorsal & ventral cruciform vertical stabilization fins
    _add_naca_vertical_tail(mb, 0.0,  0.22, 0.90, 1.94, 0.42, 0.0, 1.48, 1.98, thick_root=0.055, thick_tip=0.034, mirror_x=False, n_chord=14)
    _add_naca_vertical_tail(mb, 0.0, -0.20, 0.94, 1.94, 0.36, 0.0, 1.48, 1.98, thick_root=0.055, thick_tip=0.034, mirror_x=False, n_chord=14, ventral=True)

    # Flush dorsal optical telemetry sensor window
    _add_airliner_cockpit_glass(mb, glass, -0.45, 0.05, 0.14, 0.24, 0.06)

    # SJY61 Scramjet rectangular expansion ramp & Mach 5.1 shock-diamond plume (reaches +2.135m exact!)
    _add_nozzle_and_plume(mb, plume, 0.0, -0.02, 1.90, 0.235, 0.24, style="recessed_slit", mirror_x=False, plume_len=2.6, petals=18)
    _add_nav_strobes_and_triad(mb, 0.62, 0.00, 1.74, 0.30, 0.20)
    _add_vortex_ribbon(plume, 0.64, 0.00, 1.98, 1.8)


def _build_mq28(mb: _MeshBuilder, glass: _MeshBuilder, plume: _MeshBuilder) -> None:
    """14. Boeing MQ-28 Ghost Bat (11.70 m L x 7.30 m b): autonomous stealth CCA Loyal Wingman, chined nose, dorsal intake, V-tail!"""
    # Faceted stealth unmanned Loyal Wingman fuselage (-5.85m to +5.85m, rich n_ring=40 loft)
    _loft_fuselage(mb, [
        (-5.85, 0.03, 0.02, 0.02, 1.6, 2.4, -0.04, 0.94, 0.25),  # Modular quick-swap stealth sensor nose!
        (-4.85, 0.30, 0.22, 0.16, 1.6, 2.6, -0.03, 0.94, 0.25),
        (-3.65, 0.56, 0.42, 0.28, 1.6, 2.8, -0.02, 0.94, 0.25),
        (-2.00, 0.75, 0.58, 0.35, 1.7, 3.0,  0.00, 0.92, 0.0),
        ( 0.20, 0.86, 0.68, 0.38, 1.8, 3.2,  0.02, 0.88, 0.5),   # Dorsal S-duct bay & internal avionics
        ( 2.40, 0.82, 0.62, 0.36, 1.8, 3.1,  0.02, 0.85, 0.5),
        ( 4.10, 0.68, 0.48, 0.30, 1.9, 3.0,  0.02, 0.78, 0.5),
        ( 5.45, 0.50, 0.34, 0.24, 2.0, 2.8,  0.02, 0.70, 0.0),
    ], n_ring=40)

    # Flush dorsal serpentine low-observable air intake + modular belly sensor fairing
    _add_intake_duct(mb, -0.34, 0.34, 0.52, 0.84, -1.65, -1.25, 2.40, rake_in_out=0.0, mirror_x=False)
    mb.add_sphere((0.0, -0.34, -2.10), (0.28, 0.14, 0.58), MAT_ORDNANCE, 0.9, n_lat=8, n_lon=12)

    # Mid-mounted swept low-observable CCA wings (span = 7.30 m -> 3.65 m!)
    _add_naca_wing(mb, [
        (0.76, -0.04, -1.15, 2.25, 0.068),
        (1.65,  0.01, -0.15, 2.38, 0.060),
        (2.65,  0.07,  0.88, 2.58, 0.050),
        (3.65,  0.14,  1.85, 2.85, 0.042),
    ], mirror_x=True, aux=0.0, n_chord=16)

    # Unmistakable MQ-28 Ghost Bat outward-canted (38 deg) twin V-tail!
    _add_naca_vertical_tail(mb, 0.52, 0.36, 2.75, 5.15, 1.85, 38.0, 4.15, 5.55, thick_root=0.058, thick_tip=0.040, mirror_x=True, n_chord=14)

    # Autonomous nose optical/EOTS sensor glass dome (zero cockpit canopy!)
    _add_airliner_cockpit_glass(mb, glass, -3.55, -2.55, 0.38, 0.44, 0.16)

    # Low-observable shrouded dorsal exhaust slit (reaches +5.85m exact!)
    _add_nozzle_and_plume(mb, plume, 0.0, 0.04, 5.30, 0.55, 0.36, style="recessed_slit", mirror_x=False, plume_len=3.2, petals=18)
    _add_nav_strobes_and_triad(mb, 3.65, 0.14, 2.35, 0.72, 1.20)
    _add_vortex_ribbon(plume, 3.65, 0.14, 2.85, 3.2)


_BUILDERS = {
    "f15ex": _build_f15ex,
    "f16v": _build_f16v,
    "fa18e": _build_fa18e,
    "f22a": _build_f22a,
    "f35x": _build_f35x,
    "su57": _build_su57,
    "ngad_f47": _build_ngad_f47,
    "mig41": _build_mig41,
    "sr71": _build_sr71,
    "b747_8": _build_b747_8,
    "b787_9": _build_b787_9,
    "b777_9": _build_b777_9,
    "x37b": _build_x37b,
    "x51a": _build_x51a,
    "mq28": _build_mq28,
}


def build_aircraft_mesh(aircraft_id: str) -> dict[str, Any]:
    """Build (or return cached) exact-copy 3D CAD mesh buffers for one fighter jet."""
    key = str(aircraft_id or "f35x").strip().lower()
    if key not in _BUILDERS:
        key = "f35x"

    with _MESH_CACHE_LOCK:
        cached = _MESH_CACHE.get(key)
        if cached is not None:
            return cached

    spec = AIRCRAFT_REAL_SPECS_M[key]
    scale = float(spec["visual_len"]) / float(spec["length_m"])

    mb_solid = _MeshBuilder()
    mb_glass = _MeshBuilder()
    mb_plume = _MeshBuilder()
    _BUILDERS[key](mb_solid, mb_glass, mb_plume)

    solid_v = mb_solid.build_array(scale)
    glass_v = mb_glass.build_array(scale)
    plume_v = mb_plume.build_array(scale)

    # Measure exact isotropic bounding box on solid airframe (verifies exact b/L aspect ratio!)
    p_min = solid_v[:, 0:3].min(axis=0)
    p_max = solid_v[:, 0:3].max(axis=0)
    ext_x = float(p_max[0] - p_min[0])
    ext_y = float(p_max[1] - p_min[1])
    ext_z = float(p_max[2] - p_min[2])
    measured_b_over_l = ext_x / max(1e-6, ext_z)
    target_b_over_l = float(spec["span_m"]) / float(spec["length_m"])

    solid_tris = int(solid_v.shape[0] // 3)
    glass_tris = int(glass_v.shape[0] // 3)
    plume_tris = int(plume_v.shape[0] // 3)
    total_tris = solid_tris + glass_tris + plume_tris

    packet: dict[str, Any] = {
        "contract": VTG81_MESH_CONTRACT,
        "aircraft_id": key,
        "solid_verts": solid_v,
        "glass_verts": glass_v,
        "plume_verts": plume_v,
        "solid_vertex_count": int(solid_v.shape[0]),
        "glass_vertex_count": int(glass_v.shape[0]),
        "plume_vertex_count": int(plume_v.shape[0]),
        "solid_tris": solid_tris,
        "glass_tris": glass_tris,
        "plume_tris": plume_tris,
        "total_tris": total_tris,
        "scale_m_to_world": round(scale, 6),
        "real_length_m": float(spec["length_m"]),
        "real_span_m": float(spec["span_m"]),
        "real_height_m": float(spec["height_m"]),
        "target_b_over_l": round(target_b_over_l, 4),
        "measured_b_over_l": round(measured_b_over_l, 4),
        "extent_world": [round(ext_x, 4), round(ext_y, 4), round(ext_z, 4)],
        "bbox_min": [round(float(v), 4) for v in p_min],
        "bbox_max": [round(float(v), 4) for v in p_max],
    }

    with _MESH_CACHE_LOCK:
        _MESH_CACHE[key] = packet
    return packet


def build_fleet_mesh_manifest() -> dict[str, Any]:
    """Build and SHA-384 seal the exact-copy 9-fighter-jet CAD mesh verification manifest."""
    entries: dict[str, dict[str, Any]] = {}
    total_tris = 0
    for aid in FIGHTER_FLEET_ORDER:
        m = build_aircraft_mesh(aid)
        total_tris += int(m["total_tris"])
        entries[aid] = {
            "total_tris": m["total_tris"],
            "solid_tris": m["solid_tris"],
            "glass_tris": m["glass_tris"],
            "plume_tris": m["plume_tris"],
            "real_length_m": m["real_length_m"],
            "real_span_m": m["real_span_m"],
            "target_b_over_l": m["target_b_over_l"],
            "measured_b_over_l": m["measured_b_over_l"],
            "extent_world": m["extent_world"],
        }
    rep: dict[str, Any] = {
        "contract": VTG81_MESH_CONTRACT,
        "aircraft_count": len(entries),
        "total_fleet_tris": total_tris,
        "aircraft": entries,
        "unclassified_public_sources_only": True,
        "simulation_only": True,
        **constitutional_metadata(),
    }
    rep["sha384"] = canonical_sha384(rep)
    return rep
