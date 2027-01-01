/* Model Tomography Observatory - WebGL2 3D Neural Internals & Operational Metacognition
 * Built for GEM (LLM Research Dashboard) in homage to Dorothy McEwen Kildall.
 * 100% offline-first (vendored MIT Three.js r128, zero external network calls).
 */
(() => {
  'use strict';

  // ---- Global State ----
  const state = {
    mode: 'tissue', // tissue | lobe | aal | xray | connectome | continuum | biomech | cad
    opacity: 1.0,
    explode: 0.0,
    tau: 0.12,
    autoOrbit: false,
    clipEnabled: false,
    clipX: 0,
    clipY: 0,
    clipZ: 0,
    cmap: 'obsidian', // obsidian | gray | inv | hot | viridis
    radonShowFbp: false,
    knockoutLayerNorm: -1.0,
    knockoutAmp: 0.0,
    diffMode: 0.0,
    activeCircuit: '',
    quantSim: 'f16',
    followLive: true,
    labels3D: false,
    measureMode: false,
    activeTab: 'tomography3d',
    selectedModelId: '',
    selectedAssembly: 'attn_hemi',
    rawDrawerOpen: false,
    layers: {
      attnHemi: true,
      mlpHemi: true,
      layers: true,
      spine: true,
      kvCache: true,
      ropeBase: true,
      simplexCrown: true,
      interlock: true,
      arcs: true,
      pulses: true,
      constellation: true,
    },
  };

  let snapshot = null;
  let atlasData = null;
  let ggufData = null;
  let capturedSnapshots = [];
  let sweepHitList = [];
  let measurePts = [];
  let tourIdx = -1;
  let selectedSeq = 0;
  let variantsCtrl = null;
  let alt3DGroup = null;
  let alt3DClickables = [];
  let alt3DAnimators = [];
  let currentEngine = '3d_brain'; // 3d_brain | 3d_scene | 2d_canvas

  // ---- Utility Helpers ----
  const $ = (id) => document.getElementById(id);
  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  async function apiGet(path) {
    const res = await fetch(path, { cache: 'no-store' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }
  async function apiPost(path, body) {
    const res = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return res.json();
  }

  // ---- Colormap Evaluator (Obsidian Optical / Gray / Invert / Thermal Hot / Viridis) ----
  function mapColorRGB(v, cmap) {
    const t = Math.max(0, Math.min(1, Number(v) || 0));
    if (cmap === 'obsidian') {
      const stops = [
        [8, 11, 20],
        [24, 58, 138],
        [59, 130, 246],
        [147, 197, 253],
        [244, 114, 182],
        [248, 250, 252],
      ];
      const f = t * (stops.length - 1);
      const i0 = Math.floor(f);
      const i1 = Math.min(stops.length - 1, i0 + 1);
      const u = f - i0;
      return [
        Math.round(stops[i0][0] * (1 - u) + stops[i1][0] * u),
        Math.round(stops[i0][1] * (1 - u) + stops[i1][1] * u),
        Math.round(stops[i0][2] * (1 - u) + stops[i1][2] * u),
      ];
    }
    if (cmap === 'inv') {
      const g = Math.round((1 - t) * 245);
      return [g, Math.round(g * 0.98), Math.min(255, g + 12)];
    }
    if (cmap === 'hot') {
      const r = Math.min(255, Math.round(t * 3.0 * 255));
      const g = Math.max(0, Math.min(255, Math.round((t - 0.33) * 3.0 * 255)));
      const b = Math.max(0, Math.min(255, Math.round((t - 0.68) * 3.2 * 255)));
      return [r, g, b];
    }
    if (cmap === 'viridis') {
      const stops = [
        [68, 1, 84],
        [59, 82, 139],
        [33, 145, 140],
        [94, 201, 98],
        [253, 231, 37],
      ];
      const f = t * (stops.length - 1);
      const i0 = Math.floor(f);
      const i1 = Math.min(stops.length - 1, i0 + 1);
      const u = f - i0;
      return [
        Math.round(stops[i0][0] * (1 - u) + stops[i1][0] * u),
        Math.round(stops[i0][1] * (1 - u) + stops[i1][1] * u),
        Math.round(stops[i0][2] * (1 - u) + stops[i1][2] * u),
      ];
    }
    // Default Obsidian Radiology Blue-Gray
    const r = Math.round(14 + t * 212);
    const g = Math.round(20 + t * 222);
    const b = Math.round(32 + t * 220);
    return [Math.min(255, r), Math.min(255, g), Math.min(255, b)];
  }

  // ---- 3D WebGL2 Scene Setup ----
  const container = $('viewport3d');
  const hasThree = typeof window.THREE !== 'undefined';
  let scene, camera, renderer, rootGroup, groups, clickableMeshes, shellMaterials;
  let pulseParticles = [];
  let circuitGroups = {};
  let simplexGroup = null;
  let constellationGroup = null;
  let interlockMesh = null;
  let frameSag, frameCor, frameAx;
  let caliperGroup = null;
  let reticleMesh = null;

  // Orbit Camera Controller (smooth damped spherical coordinates)
  const camCtrl = {
    yaw: 0.62,
    pitch: 0.24,
    dist: 214,
    targetYaw: 0.62,
    targetPitch: 0.24,
    targetDist: 214,
    pan: new (hasThree ? THREE.Vector3 : Object)(0, 4, 0),
    targetPan: new (hasThree ? THREE.Vector3 : Object)(0, 4, 0),
    dragging: false,
    panning: false,
    lastX: 0,
    lastY: 0,
  };

  const MODE_INDEX = {
    tissue: 0,
    lobe: 1,
    aal: 2,
    xray: 3,
    connectome: 4,
    continuum: 5,
    biomech: 6,
    cad: 7,
  };

  // Custom GLSL Shader for Sculpted Dual-Hemisphere Neural Manifold
  const MANIFOLD_VERT = `
    attribute float aCurv;
    attribute float aLayer;
    attribute float aSignal;
    uniform float uTime;
    uniform float uQuantNoise;
    uniform float uMode;
    varying vec3 vNormalW;
    varying vec3 vWorldPos;
    varying vec3 vViewDir;
    varying float vCurv;
    varying float vLayer;
    varying float vSignal;
    varying vec3 vLocalPos;

    void main() {
      vec3 pos = position;
      // Subtle quantization stair-step ripple in CAD / Q4_0 F14 sim
      if (uQuantNoise > 0.01) {
        float q = sin(pos.y * 0.45 + uTime * 2.2) * cos(pos.z * 0.32) * uQuantNoise * 1.4;
        pos += normal * q;
      }
      // Gentle living pulse in Preemption Lab mode
      if (abs(uMode - 6.0) < 0.5) {
        float wave = sin(aLayer * 14.0 - uTime * 3.6) * 0.55;
        pos += normal * wave;
      }
      vec4 wp = modelMatrix * vec4(pos, 1.0);
      vWorldPos = wp.xyz;
      vLocalPos = pos;
      vNormalW = normalize(mat3(modelMatrix) * normal);
      vViewDir = normalize(cameraPosition - wp.xyz);
      vCurv = aCurv;
      vLayer = aLayer;
      vSignal = aSignal;
      gl_Position = projectionMatrix * viewMatrix * wp;
    }
  `;

  const MANIFOLD_FRAG = `
    uniform float uMode;
    uniform float uOpacity;
    uniform float uTau;
    uniform float uTime;
    uniform float uHemiSign; // -1 = Attention (Left), +1 = MLP (Right)
    uniform float uClipOn;
    uniform vec3 uClipCut;
    uniform float uPreemptIntensity;
    uniform float uQuantNoise;
    uniform float uKnockoutLayer;
    uniform float uKnockoutAmp;
    uniform float uDiffMode;
    varying vec3 vNormalW;
    varying vec3 vWorldPos;
    varying vec3 vViewDir;
    varying float vCurv;
    varying float vLayer;
    varying float vSignal;
    varying vec3 vLocalPos;

    vec3 paletteLayer(float l) {
      vec3 c0 = vec3(0.24, 0.54, 0.96); // Early syntax blue
      vec3 c1 = vec3(0.14, 0.78, 0.74); // Mid induction teal
      vec3 c2 = vec3(0.95, 0.65, 0.24); // Deep reasoning amber
      vec3 c3 = vec3(0.92, 0.32, 0.62); // Output crown pink
      if (l < 0.33) return mix(c0, c1, l / 0.33);
      if (l < 0.66) return mix(c1, c2, (l - 0.33) / 0.33);
      return mix(c2, c3, (l - 0.66) / 0.34);
    }

    void main() {
      if (uClipOn > 0.5) {
        if (vWorldPos.x > uClipCut.x || vWorldPos.z > uClipCut.y || vWorldPos.y > uClipCut.z) {
          discard;
        }
      }

      vec3 N = normalize(vNormalW);
      if (!gl_FrontFacing) N = -N;
      vec3 V = normalize(vViewDir);
      vec3 L1 = normalize(vec3(0.62, 0.75, 0.65));
      vec3 L2 = normalize(vec3(-0.70, 0.35, -0.60));

      float diff1 = max(dot(N, L1), 0.0);
      float diff2 = max(dot(N, L2), 0.0);
      vec3 H1 = normalize(L1 + V);
      float spec = pow(max(dot(N, H1), 0.0), 48.0);
      // T10 Exact Dielectric Schlick Fresnel (Obsidian Glass IOR n2=1.5 -> F0=0.04)
      float ndotv = clamp(abs(dot(N, V)), 0.0, 1.0);
      float fresnel = 0.04 + 0.96 * pow(1.0 - ndotv, 4.2);
      float rimSoft = pow(1.0 - ndotv, 2.2);
      float ao = clamp(0.72 + vCurv * 0.34, 0.42, 1.12);

      vec3 col = vec3(0.5);
      float alpha = uOpacity;

      if (uMode < 0.5) {
        // 0: Obsidian Optical Studio Smoked-Glass Neural Manifold (Blue Attn / Rose MLP / Silver Specular)
        vec3 hemiTint = mix(vec3(0.15, 0.45, 0.96), vec3(0.93, 0.29, 0.60), step(0.0, uHemiSign));
        vec3 hemiBright = mix(vec3(0.38, 0.68, 0.99), vec3(0.96, 0.48, 0.74), step(0.0, uHemiSign));
        vec3 obsidianCore = vec3(0.045, 0.055, 0.095) * ao;
        float ridge = smoothstep(0.08, 0.52, abs(vCurv));
        float strata = smoothstep(0.93, 0.992, abs(sin(vLayer * 44.0)));
        col = obsidianCore
          + hemiTint * (0.22 * diff1 + 0.16 * diff2 + 0.34 * ridge)
          + hemiBright * (1.28 * fresnel + 0.48 * rimSoft)
          + vec3(0.95, 0.97, 1.0) * (spec * 0.72 + strata * 0.12);
        col += hemiBright * strata * 0.22;
        alpha = clamp((0.15 + 0.68 * fresnel + 0.14 * ridge + 0.12 * strata) * max(0.30, uOpacity), 0.10, 0.86);
      } else if (uMode < 1.5) {
        // 1: Layer Atlas
        vec3 lc = paletteLayer(vLayer);
        col = lc * ao * (0.28 + 0.68 * diff1) + vec3(0.38, 0.68, 0.98) * fresnel * 0.55 + vec3(0.98) * spec * 0.38;
      } else if (uMode < 2.5) {
        // 2: Attention Heads Parcellation
        float cell = floor(vLayer * 8.0) * 1.7 + floor((atan(vLocalPos.z, vLocalPos.y) + 3.14159) * 2.4) * 3.1;
        vec3 hc = mix(vec3(0.16, 0.42, 0.92), vec3(0.92, 0.28, 0.60), 0.5 + 0.5 * sin(cell + uHemiSign));
        col = hc * ao * (0.26 + 0.68 * diff1) + vec3(0.96) * spec * 0.42 + vec3(0.55, 0.82, 1.0) * fresnel * 0.36;
      } else if (uMode < 3.5) {
        // 3: Glass X-Ray (Iconic Holographic GLSL Fresnel Rim Glass!)
        float ridge = smoothstep(0.10, 0.50, abs(vCurv));
        vec3 rimCol = mix(vec3(0.24, 0.78, 0.98), vec3(0.94, 0.44, 0.72), step(0.0, uHemiSign));
        col = rimCol * (0.24 + 1.32 * fresnel + 0.32 * ridge) + vec3(0.95, 0.98, 1.0) * spec * 0.68;
        alpha = clamp((0.05 + 0.56 * fresnel + 0.14 * ridge) * max(0.35, uOpacity), 0.04, 0.80);
      } else if (uMode < 4.5) {
        // 4: Circuit Neon (Dark Obsidian Glass letting interior neon circuits blaze)
        col = vec3(0.05, 0.09, 0.18) + mix(vec3(0.22, 0.65, 0.98), vec3(0.94, 0.34, 0.64), step(0.0, uHemiSign)) * fresnel * 0.92;
        alpha = clamp((0.04 + 0.36 * fresnel) * max(0.25, uOpacity), 0.03, 0.50);
      } else if (uMode < 5.5) {
        // 5: Kloster A_tau(p) Live Superlevel-Set Obsidian Optical Contour Shader!
        float field = clamp(vSignal + 0.07 * sin(uTime * 1.1 + vLayer * 6.0), 0.0, 1.0);
        float above = smoothstep(uTau - 0.022, uTau + 0.022, field);
        float boundary = exp(-pow((field - uTau) / 0.018, 2.0));
        vec3 subCol = vec3(0.035, 0.045, 0.085) * ao + vec3(0.14, 0.38, 0.88) * fresnel * 0.85;
        float tNorm = clamp((field - uTau) / max(0.08, 1.0 - uTau), 0.0, 1.0);
        vec3 supCol = mix(vec3(0.16, 0.44, 0.95), vec3(0.93, 0.29, 0.60), pow(tNorm, 0.72));
        supCol = mix(supCol, vec3(0.97, 0.98, 1.0), smoothstep(0.76, 1.0, tNorm));
        col = mix(subCol, supCol * (0.42 + 0.62 * diff1) + vec3(0.96) * spec * 0.45, above);
        col += vec3(0.38, 0.86, 1.0) * boundary * 1.15;
        float iso = smoothstep(0.93, 0.992, abs(sin(field * 46.0)));
        col += vec3(0.96, 0.97, 1.0) * iso * above * 0.32;
        alpha = clamp(mix(0.28 + 0.58 * fresnel, 0.88, above) * max(0.35, uOpacity), 0.14, 0.94);
      } else if (uMode < 6.5) {
        // 6: Preemption & Taint Lab
        float stress = clamp(vLayer * 0.65 + vSignal * 0.45 + uPreemptIntensity * 0.35 + 0.12 * sin(vLayer * 16.0 - uTime * 3.2), 0.0, 1.0);
        vec3 calm = vec3(0.14, 0.46, 0.92);
        vec3 warn = vec3(0.96, 0.62, 0.14);
        vec3 hot  = vec3(0.95, 0.20, 0.54);
        vec3 sc = stress < 0.5 ? mix(calm, warn, stress * 2.0) : mix(warn, hot, (stress - 0.5) * 2.0);
        col = sc * ao * (0.34 + 0.72 * diff1) + hot * fresnel * 0.62 + vec3(1.0) * spec * 0.38;
      } else {
        // 7: Tensor Wireframe / CAD Quantization Grid
        float gx = smoothstep(0.90, 0.98, abs(sin(vLocalPos.x * 0.85)));
        float gy = smoothstep(0.90, 0.98, abs(sin(vLocalPos.y * 0.85)));
        float gz = smoothstep(0.90, 0.98, abs(sin(vLocalPos.z * 0.85)));
        float grid = max(gx, max(gy, gz));
        vec3 wireCol = uQuantNoise > 0.35 ? vec3(0.96, 0.32, 0.58) : vec3(0.28, 0.82, 0.98);
        col = vec3(0.05, 0.08, 0.14) + wireCol * (0.45 * fresnel + 0.95 * grid);
        alpha = clamp(0.16 + 0.75 * grid + 0.35 * fresnel, 0.14, 0.92);
      }

      // Live Surgical Counterfactual Knockout Ablation Band (T5)
      if (uKnockoutAmp > 0.01 && uKnockoutLayer >= 0.0) {
        float band = exp(-pow((vLayer - uKnockoutLayer) / 0.048, 2.0));
        float pulse = 0.72 + 0.28 * sin(uTime * 6.5);
        col = mix(col, vec3(0.98, 0.22, 0.56) * pulse + vec3(1.0, 0.78, 0.35) * 0.35, band * uKnockoutAmp * 0.92);
        alpha = max(alpha, band * uKnockoutAmp * 0.88);
      }
      // Live Cross-Model 3D Diff Tomography Tint (Blue=Model A, Pink=Model B)
      if (uDiffMode > 0.5) {
        float dVal = sin(vLayer * 9.0 + vLocalPos.z * 0.08) * cos(vLocalPos.x * 0.09);
        vec3 diffCol = dVal >= 0.0 ? vec3(0.22, 0.58, 0.98) : vec3(0.95, 0.28, 0.62);
        col = mix(col, diffCol * (0.45 + 0.75 * fresnel) + vec3(0.95) * spec * 0.4, 0.68);
      }

      gl_FragColor = vec4(col, alpha);
    }
  `;

  function createSculptedHemisphere(signX) {
    // High-resolution organic sculpted neural hemisphere with realistic fold topology
    const geo = new THREE.SphereGeometry(1, 88, 60);
    const pos = geo.attributes.position;
    const n = pos.count;
    const curv = new Float32Array(n);
    const layer = new Float32Array(n);
    const signal = new Float32Array(n);

    for (let i = 0; i < n; i++) {
      let x = pos.getX(i);
      let y = pos.getY(i);
      let z = pos.getZ(i);

      // Push into left (-1) or right (+1) hemisphere with crisp medial fissure wall
      const medial = signX * x;
      let hx;
      if (medial < 0) {
        hx = signX * (2.6 + Math.abs(medial) * 3.8);
      } else {
        hx = signX * (2.6 + Math.pow(medial, 0.88) * 34.5);
      }

      // Sculpt anterior-posterior elongation & ventral temporal-lobe fullness
      let hy = y * 36.5 + 4.0;
      let hz = z * 49.0;

      // Temporal belly & frontal taper
      const temporalBulge = Math.exp(-Math.pow((y + 0.35) / 0.42, 2)) * Math.exp(-Math.pow((z - 0.05) / 0.65, 2)) * 5.4;
      hx += signX * temporalBulge * Math.max(0, medial);
      if (y < -0.22 && z < -0.15) {
        hy += 6.0 * Math.abs(y + 0.22); // space for ventral RoPE / cerebellum stem
      }

      // Multi-frequency gyral / tensor-fold relief (gives authentic light/shadow depth!)
      const p1 = Math.sin(hx * 0.22 + hz * 0.16) * Math.cos(hy * 0.21 - hz * 0.13);
      const p2 = Math.sin(hz * 0.29 - hy * 0.19 + signX * 0.7) * Math.cos(hx * 0.26 + hy * 0.17);
      const p3 = Math.cos((hx + hy - hz) * 0.34);
      const fold = 0.52 * p1 + 0.34 * p2 + 0.14 * p3;
      const outerMask = Math.min(1.0, Math.max(0.12, (Math.abs(hx) - 3.5) / 14.0));
      const disp = fold * 1.45 * outerMask;

      const len = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
      hx += (hx / len) * disp;
      hy += (hy / len) * disp;
      hz += (hz / len) * disp;

      pos.setXYZ(i, hx, hy, hz);
      curv[i] = fold;
      const lFrac = Math.max(0, Math.min(1, (hy + 34) / 76));
      layer[i] = lFrac;
      // Rich multimodal probability density field for Kloster A_tau(p) contour mode
      const sField = 0.52
        + 0.28 * Math.sin(hz * 0.075 + hy * 0.065) * Math.cos(hx * 0.09)
        + 0.22 * Math.cos(lFrac * 6.2 - hz * 0.05)
        + 0.12 * fold;
      signal[i] = Math.max(0.02, Math.min(0.99, sField));
    }

    geo.setAttribute('aCurv', new THREE.BufferAttribute(curv, 1));
    geo.setAttribute('aLayer', new THREE.BufferAttribute(layer, 1));
    geo.setAttribute('aSignal', new THREE.BufferAttribute(signal, 1));
    geo.computeVertexNormals();
    return geo;
  }

  function makeTexturedSlicePlane(axis, borderHex) {
    const geo = new THREE.PlaneGeometry(108, 108);
    if (axis === 'ax') geo.rotateX(-Math.PI / 2);
    if (axis === 'sag') geo.rotateY(Math.PI / 2);
    const cvs = document.createElement('canvas');
    cvs.width = 160;
    cvs.height = 160;
    const tex = new THREE.CanvasTexture(cvs);
    tex.minFilter = THREE.LinearFilter;
    tex.magFilter = THREE.LinearFilter;
    const mat = new THREE.MeshBasicMaterial({
      map: tex, transparent: true, opacity: 0.88, side: THREE.DoubleSide, depthWrite: false,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.renderOrder = 6;
    const edges = new THREE.EdgesGeometry(geo);
    const border = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({ color: borderHex, transparent: true, opacity: 0.72 }));
    const g = new THREE.Group();
    g.add(mesh, border);
    g.userData = { cvs, tex, mesh };
    g.visible = false;
    scene.add(g);
    return g;
  }

  function init3DScene() {
    if (!hasThree || !container) return;
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(40, Math.max(1, container.clientWidth) / Math.max(1, container.clientHeight), 1, 1800);
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
    renderer.setClearColor(0x000000, 0);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.16;
    renderer.setSize(Math.max(1, container.clientWidth), Math.max(1, container.clientHeight));
    container.appendChild(renderer.domElement);

    // Subtle stereotaxic polar grid base
    const polar = new THREE.PolarGridHelper(96, 12, 6, 64, 0x223c62, 0x111e33);
    polar.position.y = -58;
    scene.add(polar);

    // Studio 3-point + rim lighting
    scene.add(new THREE.HemisphereLight(0xe4f1ff, 0x22172e, 0.85));
    const key = new THREE.DirectionalLight(0xfff6ea, 1.0);
    key.position.set(160, 210, 180);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x4ea8ff, 0.75);
    rim.position.set(-180, 90, -170);
    scene.add(rim);
    const pinkRim = new THREE.DirectionalLight(0xec4899, 0.38);
    pinkRim.position.set(140, -120, -120);
    scene.add(pinkRim);

    rootGroup = new THREE.Group();
    scene.add(rootGroup);

    groups = {
      attnHemi: new THREE.Group(),
      mlpHemi: new THREE.Group(),
      layers: new THREE.Group(),
      spine: new THREE.Group(),
      kvCache: new THREE.Group(),
      ropeBase: new THREE.Group(),
      simplexCrown: new THREE.Group(),
      interlock: new THREE.Group(),
      arcs: new THREE.Group(),
      pulses: new THREE.Group(),
      constellation: new THREE.Group(),
    };
    const explodeDirs = {
      attnHemi: new THREE.Vector3(-26, 2, 0),
      mlpHemi: new THREE.Vector3(26, 2, 0),
      layers: new THREE.Vector3(0, 6, 0),
      spine: new THREE.Vector3(0, 0, 0),
      kvCache: new THREE.Vector3(0, -6, 12),
      ropeBase: new THREE.Vector3(0, -24, 0),
      simplexCrown: new THREE.Vector3(0, 26, 0),
      interlock: new THREE.Vector3(0, 18, 0),
      arcs: new THREE.Vector3(0, 4, -8),
      pulses: new THREE.Vector3(0, 4, -8),
      constellation: new THREE.Vector3(0, -16, 0),
    };
    Object.keys(groups).forEach((k) => {
      groups[k].userData.explodeVec = explodeDirs[k];
      rootGroup.add(groups[k]);
    });

    clickableMeshes = [];
    shellMaterials = [];

    // 1. Dual Sculpted Hemispheres (Left: Attention, Right: SwiGLU MLP)
    function addShell(parent, signX, key, label) {
      const geo = createSculptedHemisphere(signX);
      const mat = new THREE.ShaderMaterial({
        vertexShader: MANIFOLD_VERT,
        fragmentShader: MANIFOLD_FRAG,
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        uniforms: {
          uMode: { value: 0 },
          uOpacity: { value: 1.0 },
          uTau: { value: state.tau },
          uTime: { value: 0 },
          uHemiSign: { value: signX },
          uClipOn: { value: 0 },
          uClipCut: { value: new THREE.Vector3(64, 64, 64) },
          uPreemptIntensity: { value: 0.2 },
          uQuantNoise: { value: 0.0 },
          uKnockoutLayer: { value: -1.0 },
          uKnockoutAmp: { value: 0.0 },
          uDiffMode: { value: 0.0 },
        },
      });
      shellMaterials.push(mat);
      const mesh = new THREE.Mesh(geo, mat);
      mesh.userData = { kind: 'assembly', key, label };
      parent.add(mesh);
      clickableMeshes.push(mesh);
      return mesh;
    }
    addShell(groups.attnHemi, -1, 'attn_hemi', 'Multi-Head Attention Hemisphere (Q/K/V/O)');
    addShell(groups.mlpHemi, +1, 'mlp_hemi', 'SwiGLU MLP / Feed-Forward Hemisphere (gate/up/down)');

    // 2. Central Residual Stream & RMSNorm Spine
    {
      const spineCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, -48, -4),
        new THREE.Vector3(0, -24, -2),
        new THREE.Vector3(0, 2, 0),
        new THREE.Vector3(0, 28, 2),
        new THREE.Vector3(0, 48, 0),
      ]);
      const spineGeo = new THREE.TubeGeometry(spineCurve, 44, 3.6, 18, false);
      const spineMat = new THREE.MeshStandardMaterial({
        color: 0xf4ece2, roughness: 0.28, metalness: 0.18, emissive: 0x1e3a5f, emissiveIntensity: 0.32,
      });
      const spineMesh = new THREE.Mesh(spineGeo, spineMat);
      spineMesh.userData = { kind: 'assembly', key: 'residual_spine', label: 'Central Residual Stream & RMSNorm Spine' };
      groups.spine.add(spineMesh);
      clickableMeshes.push(spineMesh);

      // Horizontal RMSNorm Bridge Arch (visual homage to Corpus Callosum!)
      const bridgeCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0, 8, -22),
        new THREE.Vector3(0, 20, -6),
        new THREE.Vector3(0, 21, 14),
        new THREE.Vector3(0, 10, 26),
      ]);
      const bridgeGeo = new THREE.TubeGeometry(bridgeCurve, 32, 4.4, 16, false);
      const bridgeMat = new THREE.MeshStandardMaterial({ color: 0xf6efe6, roughness: 0.34, metalness: 0.12 });
      const bridgeMesh = new THREE.Mesh(bridgeGeo, bridgeMat);
      bridgeMesh.scale.set(2.4, 0.72, 1.0);
      bridgeMesh.userData = { kind: 'assembly', key: 'residual_spine', label: 'Cross-Hemisphere Residual Bus (Attn + MLP Merge)' };
      groups.spine.add(bridgeMesh);
      clickableMeshes.push(bridgeMesh);
    }

    // 3. Machined Obsidian-Titanium Transformer Layer Rings + Octahedral Attention Prisms
    {
      const layerCount = 12;
      const cBlue = new THREE.Color(0x2563eb);
      const cSilver = new THREE.Color(0xe2e8f0);
      const cPink = new THREE.Color(0xec4899);
      for (let i = 0; i < layerCount; i++) {
        const f = i / (layerCount - 1);
        const y = -22 + f * 48;
        const rx = 14 + 10 * Math.sin(f * Math.PI);
        const ringGeo = new THREE.TorusGeometry(rx, 0.58, 12, 64);
        const col = f < 0.55 ? cBlue.clone().lerp(cSilver, f / 0.55) : cSilver.clone().lerp(cPink, (f - 0.55) / 0.45);
        const ringMat = new THREE.MeshStandardMaterial({
          color: col, roughness: 0.18, metalness: 0.72, emissive: col, emissiveIntensity: 0.34,
        });
        const ring = new THREE.Mesh(ringGeo, ringMat);
        ring.rotation.x = Math.PI / 2;
        ring.scale.set(0.88, 1.24, 1.0);
        ring.position.set(0, y, 0);
        const lNum = Math.round(f * 23);
        ring.userData = { kind: 'assembly', key: 'layers', label: `Transformer Block Ring L${lNum} (Self-Attn + SwiGLU)` };
        groups.layers.add(ring);
        clickableMeshes.push(ring);

        // Octahedral optical prism clusters along each ring
        if (i % 2 === 0) {
          for (let h = 0; h < 6; h++) {
            const ang = (h / 6) * Math.PI * 2 + f * 0.5;
            const sx = Math.cos(ang) * rx * 0.82;
            const sz = Math.sin(ang) * rx * 1.15;
            const nCol = sx < 0 ? 0x38bdf8 : 0xf472b6;
            const node = new THREE.Mesh(
              new THREE.OctahedronGeometry(2.15, 0),
              new THREE.MeshStandardMaterial({ color: nCol, roughness: 0.14, metalness: 0.65, emissive: nCol, emissiveIntensity: 0.55 })
            );
            node.position.set(sx, y, sz);
            node.userData = {
              kind: 'assembly',
              key: sx < 0 ? 'attn_hemi' : 'mlp_hemi',
              label: sx < 0 ? `Attention Head Prism L${lNum}.H${h}` : `SwiGLU MLP Prism L${lNum}.F${h}`,
            };
            groups.layers.add(node);
            clickableMeshes.push(node);
          }
        }
      }
    }

    // 4. Sapphire KV-Cache Memory Reservoir (curved ventricular arches!)
    {
      const kvMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8, roughness: 0.14, metalness: 0.25, transparent: true, opacity: 0.78,
        emissive: 0x0c4a6e, emissiveIntensity: 0.48,
      });
      for (const s of [-1, 1]) {
        const kvPts = [
          new THREE.Vector3(s * 8, 12, 22),
          new THREE.Vector3(s * 12, 16, 4),
          new THREE.Vector3(s * 14, 8, -18),
          new THREE.Vector3(s * 15, -6, -12),
          new THREE.Vector3(s * 12, -12, 10),
        ];
        const curve = new THREE.CatmullRomCurve3(kvPts);
        const mesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 36, 3.3, 14, false), kvMat);
        mesh.userData = { kind: 'assembly', key: 'kv_cache', label: (s < 0 ? 'Key' : 'Value') + ' Cache Memory Reservoir (past_key_values)' };
        groups.kvCache.add(mesh);
        clickableMeshes.push(mesh);
      }
    }

    // 5. Ventral Token Embedding & RoPE Double-Helix Stem
    {
      const baseCone = new THREE.Mesh(
        new THREE.CylinderGeometry(7.2, 11.5, 22, 24),
        new THREE.MeshStandardMaterial({ color: 0x8b5cf6, roughness: 0.34, metalness: 0.22, emissive: 0x3b1d7a, emissiveIntensity: 0.32 })
      );
      baseCone.position.set(0, -40, -5);
      baseCone.userData = { kind: 'assembly', key: 'embed_rope', label: 'Token Embedding Matrix & Input Bus (embed_tokens)' };
      groups.ropeBase.add(baseCone);
      clickableMeshes.push(baseCone);

      for (let strand = 0; strand < 2; strand++) {
        const pts = [];
        for (let k = 0; k <= 24; k++) {
          const t = k / 24;
          const ang = t * Math.PI * 4 + strand * Math.PI;
          pts.push(new THREE.Vector3(Math.cos(ang) * 11.5, -52 + t * 32, -5 + Math.sin(ang) * 11.5));
        }
        const hCol = strand === 0 ? 0x38bdf8 : 0xf472b6;
        const hMesh = new THREE.Mesh(
          new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 42, 1.15, 10, false),
          new THREE.MeshStandardMaterial({ color: hCol, roughness: 0.24, emissive: hCol, emissiveIntensity: 0.55 })
        );
        hMesh.userData = { kind: 'assembly', key: 'embed_rope', label: 'Rotary Positional Embedding (RoPE) Phase Helix' };
        groups.ropeBase.add(hMesh);
        clickableMeshes.push(hMesh);
      }
    }

    // 6. Dorsal lm_head Crown & Dynamic Simplex Attractor Group
    {
      const crownRing = new THREE.Mesh(
        new THREE.TorusGeometry(19, 1.1, 14, 64),
        new THREE.MeshStandardMaterial({ color: 0xf5d078, roughness: 0.2, metalness: 0.45, emissive: 0x854d0e, emissiveIntensity: 0.4 })
      );
      crownRing.rotation.x = Math.PI / 2;
      crownRing.position.set(0, 44, 0);
      crownRing.userData = { kind: 'assembly', key: 'lm_head', label: 'lm_head Unembedding Crown & Softmax Simplex' };
      groups.simplexCrown.add(crownRing);
      clickableMeshes.push(crownRing);

      simplexGroup = new THREE.Group();
      simplexGroup.position.set(0, 46, 0);
      groups.simplexCrown.add(simplexGroup);
    }

    // 7. Halbwachs Preemption Interlock Collar
    {
      interlockMesh = new THREE.Mesh(
        new THREE.TorusGeometry(27, 1.35, 14, 72),
        new THREE.MeshStandardMaterial({ color: 0x34d399, roughness: 0.2, metalness: 0.4, emissive: 0x065f46, emissiveIntensity: 0.55 })
      );
      interlockMesh.rotation.x = Math.PI / 2;
      interlockMesh.position.set(0, 39, 0);
      interlockMesh.userData = { kind: 'assembly', key: 'halbwachs_collar', label: 'Halbwachs Preemption Interlock Collar (C0 / C1 / C2)' };
      groups.interlock.add(interlockMesh);
      clickableMeshes.push(interlockMesh);
    }

    // 8. Five Functional Neural Circuit Bundles + Animated Pulses
    const circuitSpecs = {
      forward: {
        color: 0x38bdf8,
        paths: [
          [[0, -46, -5], [-16, -18, 12], [-18, 10, 18], [0, 44, 0]],
          [[0, -46, -5], [16, -14, -12], [18, 14, -14], [0, 44, 0]],
          [[0, -46, -5], [0, -8, 6], [0, 20, 4], [0, 44, 0]],
        ],
      },
      induction: {
        color: 0xf5d078,
        paths: [
          [[-18, -10, -24], [-22, 6, 0], [-16, 18, 24], [0, 24, 16]],
          [[-12, -16, 20], [-24, 2, -6], [-14, 22, -22], [12, 24, 8]],
        ],
      },
      preemption: {
        color: 0xf43f5e,
        paths: [
          [[0, 44, 0], [-26, 36, 0], [-20, 14, 18], [0, 39, 0]],
          [[0, 44, 0], [26, 36, 0], [20, 14, -18], [0, 39, 0]],
        ],
      },
      discordance: {
        color: 0xec4899,
        paths: [
          [[-30, -52, 20], [-24, 0, 16], [0, 44, 0], [24, 0, -16], [30, -52, -20]],
          [[-30, -52, -20], [0, 16, 0], [30, -52, 20]],
        ],
      },
      security: {
        color: 0x34d399,
        paths: [
          [[0, -52, 0], [-32, -12, 24], [-28, 28, 16], [0, 39, 0]],
          [[0, -52, 0], [32, -12, -24], [28, 28, -16], [0, 39, 0]],
        ],
      },
    };

    Object.entries(circuitSpecs).forEach(([ckey, cfg]) => {
      const cg = new THREE.Group();
      cfg.paths.forEach((pts) => {
        const curve = new THREE.CatmullRomCurve3(pts.map((p) => new THREE.Vector3(p[0], p[1], p[2])));
        const mat = new THREE.MeshStandardMaterial({
          color: cfg.color, roughness: 0.18, emissive: cfg.color, emissiveIntensity: 0.65, transparent: true, opacity: 0.72,
        });
        const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 44, 1.05, 10, false), mat);
        tube.userData = { kind: 'circuit', key: ckey, label: `Circuit Pathway: ${ckey}` };
        cg.add(tube);

        // 3 animated traveling token-activation pulses per tube
        for (let p = 0; p < 3; p++) {
          const sp = new THREE.Mesh(
            new THREE.SphereGeometry(1.85, 10, 10),
            new THREE.MeshBasicMaterial({ color: 0xffffff })
          );
          groups.pulses.add(sp);
          pulseParticles.push({ mesh: sp, curve, t: p / 3, speed: 0.16 + Math.random() * 0.08, circuit: ckey });
        }
      });
      circuitGroups[ckey] = cg;
      groups.arcs.add(cg);
    });

    // 9. Active Model Orbital Constellation Group
    constellationGroup = new THREE.Group();
    constellationGroup.position.set(0, -54, 0);
    groups.constellation.add(constellationGroup);

    // 10. Live 3D Textured Cutting Planes & Reticle
    frameSag = makeTexturedSlicePlane('sag', 0xf5d078);
    frameCor = makeTexturedSlicePlane('cor', 0x38bdf8);
    frameAx  = makeTexturedSlicePlane('ax',  0x34d399);

    reticleMesh = new THREE.Mesh(
      new THREE.SphereGeometry(2.3, 14, 12),
      new THREE.MeshBasicMaterial({ color: 0xf5d078, wireframe: true })
    );
    reticleMesh.visible = false;
    scene.add(reticleMesh);

    caliperGroup = new THREE.Group();
    scene.add(caliperGroup);

    bindViewportInteractions();
    animate3D();
  }

  function rebuildSimplexAttractors() {
    if (!hasThree || !simplexGroup || !snapshot) return;
    while (simplexGroup.children.length) simplexGroup.remove(simplexGroup.children[0]);
    const toks = (snapshot.active_simplex && snapshot.active_simplex.top_tokens) || [];
    toks.slice(0, 8).forEach((t, idx) => {
      const ang = (idx / Math.max(1, Math.min(8, toks.length))) * Math.PI * 2;
      const rad = idx === 0 ? 0.0 : 12.5 + (idx % 2) * 4.5;
      const size = 2.0 + Math.sqrt(Math.max(0.02, t.prob)) * 5.2;
      const above = t.prob > state.tau;
      const col = above ? (idx === 0 ? 0xf5d078 : 0x38bdf8) : 0x475569;
      const orb = new THREE.Mesh(
        new THREE.SphereGeometry(size, 18, 14),
        new THREE.MeshStandardMaterial({
          color: col, roughness: 0.2, metalness: 0.25, emissive: col, emissiveIntensity: above ? 0.65 : 0.15,
        })
      );
      orb.position.set(Math.cos(ang) * rad, 6 + t.prob * 16, Math.sin(ang) * rad);
      orb.userData = {
        kind: 'token',
        key: 'lm_head',
        label: `Token "${t.token}" · p=${(t.prob * 100).toFixed(1)}% (${above ? '> tau' : '<= tau'})`,
      };
      simplexGroup.add(orb);
    });
  }

  function rebuildModelConstellation() {
    if (!hasThree || !constellationGroup || !snapshot) return;
    // Remove old constellation meshes from clickableMeshes
    clickableMeshes = clickableMeshes.filter((m) => m.userData.kind !== 'model');
    while (constellationGroup.children.length) constellationGroup.remove(constellationGroup.children[0]);

    const models = snapshot.models || [];
    const n = models.length;
    if (!n) return;
    const orbitR = 68;
    models.slice(0, 14).forEach((m, idx) => {
      const ang = (idx / Math.min(14, n)) * Math.PI * 2 - Math.PI / 2;
      const isSel = m.id === snapshot.active_model_id;
      const colHex = parseInt(String(m.accent || '#60a5fa').replace('#', ''), 16) || 0x60a5fa;
      const r = isSel ? 4.4 : 3.2;
      const orb = new THREE.Mesh(
        new THREE.OctahedronGeometry(r, 1),
        new THREE.MeshStandardMaterial({
          color: colHex, roughness: 0.14, metalness: 0.65, emissive: colHex, emissiveIntensity: isSel ? 0.95 : 0.55,
        })
      );
      orb.position.set(Math.cos(ang) * orbitR, isSel ? 4.5 : 2.0, Math.sin(ang) * orbitR);
      const scoreTxt = m.has_score ? `${m.accuracy_pct}% (${m.correct}/${m.scored})` : `${m.events} ev`;
      orb.userData = {
        kind: 'model',
        modelId: m.id,
        label: `${m.id} · ${scoreTxt} · gamma_ID=${m.gamma_id_weights}`,
      };
      constellationGroup.add(orb);
      clickableMeshes.push(orb);

      const halo = new THREE.Mesh(
        new THREE.TorusGeometry(isSel ? 7.2 : 5.0, isSel ? 0.45 : 0.26, 10, 42),
        new THREE.MeshBasicMaterial({ color: isSel ? 0x60a5fa : colHex, transparent: true, opacity: isSel ? 0.92 : 0.48 })
      );
      halo.rotation.x = Math.PI / 2;
      halo.position.copy(orb.position);
      constellationGroup.add(halo);
      if (isSel) {
      }
    });
  }

  function applyShaderAndLayerState() {
    if (!hasThree || !shellMaterials) return;
    const mIdx = MODE_INDEX[state.mode] ?? 0;
    const qNoise = state.quantSim === 'q4_0' ? 0.85 : (state.quantSim === 'q4_k' ? 0.28 : 0.0);
    const preemptAmt = snapshot && snapshot.counts ? Math.min(1.0, (snapshot.counts.preemptions + snapshot.counts.security) / 40.0) : 0.15;

    shellMaterials.forEach((mat) => {
      mat.uniforms.uMode.value = mIdx;
      mat.uniforms.uOpacity.value = state.opacity;
      mat.uniforms.uTau.value = state.tau;
      mat.uniforms.uClipOn.value = state.clipEnabled ? 1.0 : 0.0;
      mat.uniforms.uClipCut.value.set(state.clipX, state.clipY, state.clipZ);
      mat.uniforms.uPreemptIntensity.value = preemptAmt;
      mat.uniforms.uQuantNoise.value = qNoise;
      if (mat.uniforms.uKnockoutLayer) mat.uniforms.uKnockoutLayer.value = state.knockoutLayerNorm;
      if (mat.uniforms.uKnockoutAmp) mat.uniforms.uKnockoutAmp.value = state.knockoutAmp;
      if (mat.uniforms.uDiffMode) mat.uniforms.uDiffMode.value = state.diffMode;
      mat.depthWrite = !(state.mode === 'tissue' || state.mode === 'xray' || state.mode === 'connectome' || state.mode === 'continuum' || state.opacity < 0.85);
    });

    Object.entries(groups).forEach(([k, g]) => {
      g.visible = !!state.layers[k];
      if (g.userData.explodeVec) {
        g.position.copy(g.userData.explodeVec).multiplyScalar(state.explode);
      }
    });

    Object.entries(circuitGroups).forEach(([ckey, cg]) => {
      const highlight = !state.activeCircuit || state.activeCircuit === ckey;
      cg.visible = state.layers.arcs && (highlight || state.mode === 'connectome');
      cg.children.forEach((ch) => {
        if (ch.material) {
          ch.material.opacity = state.activeCircuit === ckey ? 0.96 : (state.activeCircuit ? 0.12 : 0.55);
          ch.material.emissiveIntensity = state.activeCircuit === ckey ? 1.1 : 0.45;
        }
      });
    });

    if (interlockMesh && snapshot && snapshot.halbwachs) {
      const hs = snapshot.halbwachs.state;
      const col = hs === 'C2_CONTAINED' ? 0xf43f5e : (hs === 'C1_ESCALATED' ? 0xf59e0b : 0x34d399);
      interlockMesh.material.color.setHex(col);
      interlockMesh.material.emissive.setHex(col);
    }

    // Update 3D Textured Cutting Planes
    if (frameSag && frameCor && frameAx) {
      frameSag.visible = state.clipEnabled;
      frameCor.visible = state.clipEnabled;
      frameAx.visible = state.clipEnabled;
      frameSag.position.x = state.clipX;
      frameCor.position.z = state.clipY;
      frameAx.position.y = state.clipZ;
      reticleMesh.visible = state.clipEnabled;
      reticleMesh.position.set(state.clipX, state.clipZ, state.clipY);
    }

    // Mode legend overlay
    const leg = $('legendBox');
    if (leg) {
      if (state.mode === 'continuum') {
        leg.style.display = 'block';
        leg.innerHTML = `<div class="leg-t">Kloster Superlevel A_tau(p)</div><div class="leg-bar"></div><div>Sub-threshold (&lt;= ${state.tau.toFixed(2)}) -&gt; Cyan Boundary -&gt; Gold Peak</div>`;
      } else if (state.mode === 'xray') {
        leg.style.display = 'block';
        leg.innerHTML = `<div class="leg-t">GLSL Fresnel Glass X-Ray</div><div>Cyan Rim = Latent Manifold · Blue/Pink = Attn/MLP Heads · Sapphire = KV-Cache · Gold = Simplex</div>`;
      } else if (state.mode === 'biomech') {
        leg.style.display = 'block';
        leg.innerHTML = `<div class="leg-t">Preemption &amp; Taint Stress Field</div><div>Emerald = Nominal · Amber = Escalated · Magenta = Preemption / Taint Hit</div>`;
      } else {
        leg.style.display = 'none';
      }
    }
    const probeBox = $('probeLabBox');
    if (probeBox) {
      probeBox.style.display = (state.mode === 'biomech' || state.mode === 'xray' || state.mode === 'cad') ? 'block' : 'none';
    }
  }

  function setCameraPreset(preset) {
    const map = {
      hero:      { yaw: 0.62, pitch: 0.24, dist: 214, pan: [0, 4, 0] },
      left:      { yaw: -1.55, pitch: 0.08, dist: 204, pan: [0, 4, 0] },
      right:     { yaw: 1.55, pitch: 0.08, dist: 204, pan: [0, 4, 0] },
      sagittal:  { yaw: 1.55, pitch: 0.04, dist: 190, pan: [0, 4, 0] },
      dorsal:    { yaw: 0.0, pitch: 1.38, dist: 205, pan: [0, 12, 0] },
      ventral:   { yaw: 0.0, pitch: -1.18, dist: 208, pan: [0, -16, 0] },
      posterior: { yaw: 3.12, pitch: 0.14, dist: 206, pan: [0, 4, 0] },
      deep:      { yaw: 0.45, pitch: 0.18, dist: 132, pan: [0, 6, 0] },
    };
    const p = map[preset] || map.hero;
    camCtrl.targetYaw = p.yaw;
    camCtrl.targetPitch = p.pitch;
    camCtrl.targetDist = p.dist;
    if (hasThree) camCtrl.targetPan.set(p.pan[0], p.pan[1], p.pan[2]);
    if (preset === 'sagittal') {
      state.clipEnabled = true;
      state.clipX = 0;
      $('chkClip').checked = true;
      $('clipX').value = 0;
      $('lbl-clipX').textContent = '0.0';
      applyShaderAndLayerState();
    }
  }

  function active3DClickables() {
    if (currentEngine === '3d_scene') return alt3DClickables;
    const extra = simplexGroup ? simplexGroup.children : [];
    return clickableMeshes.concat(extra);
  }

  function applyActiveVariant(variant) {
    if (!variant) return;
    currentEngine = variant.engine || '3d_brain';
    const c2d = $('variantCanvas2d');
    const compass = $('compass3d');
    const hudHint = document.querySelector('.hud-hint');
    const hudTl = document.querySelector('.hud-tl');
    const legBox = $('legendBox');
    const callouts = $('calloutLayer');
    const hoverTip = $('hoverTip');
    if (hoverTip) hoverTip.style.display = 'none';

    // Tear down any previous 3D non-brain scene cleanly
    if (alt3DGroup && scene) {
      scene.remove(alt3DGroup);
      alt3DGroup = null;
      alt3DClickables = [];
      alt3DAnimators = [];
    }

    if (currentEngine === '2d_canvas') {
      if (c2d) c2d.style.display = 'block';
      if (renderer && renderer.domElement) renderer.domElement.style.visibility = 'hidden';
      if (compass) compass.style.display = 'none';
      if (hudHint) hudHint.style.display = 'none';
      if (hudTl) hudTl.style.display = 'none';
      if (legBox) legBox.style.display = 'none';
      if (callouts) callouts.style.display = 'none';
      if (window.__TOMOGRAPHY_VARIANTS && c2d) {
        window.__TOMOGRAPHY_VARIANTS.render2DVariant(c2d, variant, snapshot, state.tau, performance.now() * 0.001);
      }
      return;
    }

    // 3D WebGL2 engine (either 3d_brain or 3d_scene)
    if (c2d) c2d.style.display = 'none';
    if (renderer && renderer.domElement) renderer.domElement.style.visibility = 'visible';
    if (compass) compass.style.display = 'block';
    if (hudHint) hudHint.style.display = 'block';
    if (hudTl) hudTl.style.display = 'block';

    if (currentEngine === '3d_scene') {
      if (rootGroup) rootGroup.visible = false;
      if (frameSag) frameSag.visible = false;
      if (frameCor) frameCor.visible = false;
      if (frameAx) frameAx.visible = false;
      if (reticleMesh) reticleMesh.visible = false;
      if (hasThree && scene && window.__TOMOGRAPHY_VARIANTS) {
        const built = window.__TOMOGRAPHY_VARIANTS.build3DAltScene(window.THREE, variant.renderer, snapshot, state.tau);
        alt3DGroup = built.group;
        alt3DClickables = built.clickables || [];
        alt3DAnimators = built.animators || [];
        scene.add(alt3DGroup);
      }
      setCameraPreset('hero');
      return;
    }

    // 3d_brain mode: show sculpted dual-hemisphere neural manifold and apply preset config
    if (rootGroup) rootGroup.visible = true;
    const cfg = variant.config || {};
    if (cfg.shader_mode) setRenderMode(cfg.shader_mode);
    if (typeof cfg.opacity === 'number') {
      state.opacity = cfg.opacity;
      if ($('sliderOpacity')) $('sliderOpacity').value = Math.round(cfg.opacity * 100);
      if ($('lblOpacity')) $('lblOpacity').textContent = Math.round(cfg.opacity * 100) + '%';
    }
    if (typeof cfg.explode === 'number') {
      state.explode = cfg.explode;
      if ($('sliderExplode')) $('sliderExplode').value = Math.round(cfg.explode * 100);
      if ($('lblExplode')) $('lblExplode').textContent = Math.round(cfg.explode * 100) + '%';
    }
    if (typeof cfg.clip === 'boolean') {
      state.clipEnabled = cfg.clip;
      if ($('chkClip')) $('chkClip').checked = cfg.clip;
    }
    if (cfg.preset) setCameraPreset(cfg.preset);
    applyShaderAndLayerState();
  }

  function bindViewportInteractions() {
    const dom = renderer.domElement;
    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();
    const hoverTip = $('hoverTip');

    dom.addEventListener('pointerdown', (e) => {
      dom.setPointerCapture(e.pointerId);
      camCtrl.dragging = true;
      camCtrl.downButton = e.button;
      camCtrl.panning = e.button === 2 || e.shiftKey;
      camCtrl.lastX = e.clientX;
      camCtrl.lastY = e.clientY;
      camCtrl.downX = e.clientX;
      camCtrl.downY = e.clientY;
    });
    dom.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      e.stopPropagation();
    });

    dom.addEventListener('pointermove', (e) => {
      const rect = dom.getBoundingClientRect();
      if (camCtrl.dragging) {
        const dx = e.clientX - camCtrl.lastX;
        const dy = e.clientY - camCtrl.lastY;
        camCtrl.lastX = e.clientX;
        camCtrl.lastY = e.clientY;
        if (camCtrl.panning) {
          camCtrl.targetPan.x -= dx * 0.25;
          camCtrl.targetPan.y += dy * 0.25;
        } else {
          camCtrl.targetYaw -= dx * 0.0085;
          camCtrl.targetPitch = Math.max(-1.45, Math.min(1.45, camCtrl.targetPitch + dy * 0.0085));
        }
        hoverTip.style.display = 'none';
        return;
      }
      mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(mouse, camera);
      const hits = raycaster.intersectObjects(active3DClickables(), false);
      if (hits.length && hits[0].object.userData.label) {
        hoverTip.textContent = hits[0].object.userData.label + '  (Right-click: What is this?)';
        hoverTip.style.left = Math.min(rect.width - 260, e.clientX - rect.left + 14) + 'px';
        hoverTip.style.top = Math.max(8, e.clientY - rect.top - 28) + 'px';
        hoverTip.style.display = 'block';
        dom.style.cursor = 'pointer';
      } else {
        hoverTip.style.display = 'none';
        dom.style.cursor = 'grab';
      }
    });

    dom.addEventListener('pointerup', (e) => {
      const moved = Math.hypot(e.clientX - (camCtrl.downX || 0), e.clientY - (camCtrl.downY || 0));
      const wasRight = camCtrl.downButton === 2 || e.button === 2;
      camCtrl.dragging = false;
      camCtrl.panning = false;
      if (moved < 5) {
        const rect = dom.getBoundingClientRect();
        mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouse, camera);
        const hits = raycaster.intersectObjects(active3DClickables(), false);

        if (wasRight && variantsCtrl) {
          const av = variantsCtrl.getActiveVariant();
          if (hits.length) {
            const ud = hits[0].object.userData || {};
            variantsCtrl.showContextMenu(e.clientX, e.clientY, {
              kind: ud.kind || 'assembly',
              key: ud.key || '',
              model_id: ud.modelId || '',
              label: ud.label || '3D Neural Element',
              plain: ud.plain || '',
              detail: ud.detail || '',
            });
          } else {
            variantsCtrl.showContextMenu(e.clientX, e.clientY, {
              kind: 'stage',
              key: av ? av.id : 'v031',
              variant_id: av ? av.id : 'v031',
              label: av ? `View #${String(av.number).padStart(2, '0')}: ${av.name}` : '3D Model Tomography Stage',
              plain: av ? av.plain_english : '',
            });
          }
          return;
        }

        if (hits.length) {
          const hit = hits[0];
          if (state.measureMode) {
            handleCaliperPoint(hit.point);
          } else if (hit.object.userData.kind === 'model') {
            selectModel(hit.object.userData.modelId);
          } else if (hit.object.userData.key) {
            state.selectedAssembly = hit.object.userData.key;
            renderInspector();
          }
        }
      }
    });

    dom.addEventListener('wheel', (e) => {
      e.preventDefault();
      camCtrl.targetDist = Math.max(72, Math.min(340, camCtrl.targetDist + e.deltaY * 0.16));
    }, { passive: false });

    window.addEventListener('keydown', (e) => {
      if (document.activeElement && ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
      if (e.key === 'r' || e.key === 'R') setCameraPreset('hero');
      if (e.key === 'ArrowLeft' || e.key === 'a') camCtrl.targetYaw -= 0.14;
      if (e.key === 'ArrowRight' || e.key === 'd') camCtrl.targetYaw += 0.14;
      if (e.key === 'ArrowUp' || e.key === 'w') camCtrl.targetPitch = Math.min(1.4, camCtrl.targetPitch + 0.12);
      if (e.key === 'ArrowDown' || e.key === 's') camCtrl.targetPitch = Math.max(-1.4, camCtrl.targetPitch - 0.12);
    });

    window.addEventListener('resize', () => {
      if (currentEngine === '2d_canvas' && $('variantCanvas2d') && variantsCtrl && variantsCtrl.getActiveVariant() && window.__TOMOGRAPHY_VARIANTS) {
        window.__TOMOGRAPHY_VARIANTS.render2DVariant($('variantCanvas2d'), variantsCtrl.getActiveVariant(), snapshot, state.tau, performance.now() * 0.001);
      }
      if (!renderer || !container) return;
      const w = Math.max(1, container.clientWidth);
      const h = Math.max(1, container.clientHeight);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
  }

  function handleCaliperPoint(pt) {
    if (measurePts.length >= 2) {
      measurePts = [];
      while (caliperGroup.children.length) caliperGroup.remove(caliperGroup.children[0]);
    }
    measurePts.push(pt.clone());
    const pin = new THREE.Mesh(new THREE.SphereGeometry(2.0, 12, 12), new THREE.MeshBasicMaterial({ color: 0x38bdf8 }));
    pin.position.copy(pt);
    caliperGroup.add(pin);
    const badge = $('caliperBadge');
    if (measurePts.length === 1) {
      badge.style.display = 'block';
      badge.textContent = `Caliper P1 (${pt.x.toFixed(1)}, ${pt.y.toFixed(1)}, ${pt.z.toFixed(1)}) - click P2`;
    } else {
      const a = measurePts[0], b = measurePts[1];
      const line = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints([a, b]),
        new THREE.LineBasicMaterial({ color: 0xf5d078 })
      );
      caliperGroup.add(line);
      const d = a.distanceTo(b);
      badge.style.display = 'block';
      badge.textContent = `Distance: ${d.toFixed(1)} u  (dX=${(b.x - a.x).toFixed(1)}, dY=${(b.y - a.y).toFixed(1)}, dZ=${(b.z - a.z).toFixed(1)})`;
    }
  }

  function drawCompass() {
    const cvs = $('compass3d');
    if (!cvs || !camera) return;
    const ctx = cvs.getContext('2d');
    ctx.clearRect(0, 0, 72, 72);
    const cx = 36, cy = 36, r = 24;
    ctx.strokeStyle = 'rgba(96,165,250,0.28)';
    ctx.beginPath(); ctx.arc(cx, cy, r + 4, 0, Math.PI * 2); ctx.stroke();

    const axes = [
      { v: new THREE.Vector3(1, 0, 0), lbl: 'M', col: '#EC4899' },
      { v: new THREE.Vector3(-1, 0, 0), lbl: 'A', col: '#60A5FA' },
      { v: new THREE.Vector3(0, 1, 0), lbl: 'S', col: '#F5D078' },
      { v: new THREE.Vector3(0, 0, 1), lbl: 'T', col: '#34D399' },
    ];
    const invQ = camera.quaternion.clone().invert();
    axes.forEach((ax) => {
      const p = ax.v.clone().applyQuaternion(invQ);
      const x = cx + p.x * r;
      const y = cy - p.y * r;
      ctx.strokeStyle = ax.col;
      ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(x, y); ctx.stroke();
      ctx.fillStyle = ax.col;
      ctx.font = '700 10px ui-monospace, monospace';
      ctx.fillText(ax.lbl, x - 3, y + 3);
    });
  }

  function updateCallouts3D() {
    const layer = $('calloutLayer');
    if (!layer || !camera || !container) return;
    if (!state.labels3D) {
      layer.style.display = 'none';
      return;
    }
    layer.style.display = 'block';
    const w = container.clientWidth, h = container.clientHeight;
    const pts = [
      { name: 'Attention Hemisphere', pos: new THREE.Vector3(-24, 6, 12) },
      { name: 'SwiGLU MLP Hemisphere', pos: new THREE.Vector3(24, 6, 12) },
      { name: 'Residual Spine', pos: new THREE.Vector3(0, 14, 0) },
      { name: 'KV-Cache Core', pos: new THREE.Vector3(13, 10, -14) },
      { name: 'RoPE Embed Base', pos: new THREE.Vector3(0, -42, -5) },
      { name: 'lm_head Simplex Crown', pos: new THREE.Vector3(0, 50, 0) },
      { name: 'Halbwachs Collar', pos: new THREE.Vector3(27, 39, 0) },
    ];
    layer.innerHTML = '';
    pts.forEach((item) => {
      const proj = item.pos.clone().project(camera);
      if (proj.z > 1) return;
      const px = (proj.x * 0.5 + 0.5) * w;
      const py = (-proj.y * 0.5 + 0.5) * h;
      if (px < 10 || px > w - 10 || py < 10 || py > h - 10) return;
      const pill = document.createElement('button');
      pill.type = 'button';
      pill.className = 'callout-pill';
      pill.textContent = item.name;
      pill.style.transform = `translate(${Math.round(px)}px, ${Math.round(py)}px)`;
      layer.appendChild(pill);
    });
  }

  let lastFrameTs = 0;
  function animate3D(ts = 0) {
    requestAnimationFrame(animate3D);
    if (document.hidden || state.activeTab !== 'tomography3d' || !renderer) return;
    const dt = Math.min(0.05, (ts - lastFrameTs) / 1000 || 0.016);
    lastFrameTs = ts;

    if (state.autoOrbit && !camCtrl.dragging) {
      camCtrl.targetYaw += dt * 0.36;
    }
    camCtrl.yaw += (camCtrl.targetYaw - camCtrl.yaw) * 0.12;
    camCtrl.pitch += (camCtrl.targetPitch - camCtrl.pitch) * 0.12;
    camCtrl.dist += (camCtrl.targetDist - camCtrl.dist) * 0.12;
    camCtrl.pan.lerp(camCtrl.targetPan, 0.12);

    const cp = Math.cos(camCtrl.pitch);
    camera.position.set(
      camCtrl.pan.x + Math.sin(camCtrl.yaw) * cp * camCtrl.dist,
      camCtrl.pan.y + Math.sin(camCtrl.pitch) * camCtrl.dist,
      camCtrl.pan.z + Math.cos(camCtrl.yaw) * cp * camCtrl.dist
    );
    camera.lookAt(camCtrl.pan);

    const tSec = ts * 0.001;
    if (currentEngine === '2d_canvas') {
      const c2d = $('variantCanvas2d');
      const av = variantsCtrl ? variantsCtrl.getActiveVariant() : null;
      if (c2d && av && window.__TOMOGRAPHY_VARIANTS) {
        window.__TOMOGRAPHY_VARIANTS.render2DVariant(c2d, av, snapshot, state.tau, tSec);
      }
      return;
    }

    shellMaterials.forEach((m) => { m.uniforms.uTime.value = tSec; });

    if (currentEngine === '3d_scene') {
      alt3DAnimators.forEach((fn) => { try { fn(tSec); } catch (_e) {} });
    } else {
      // Animate neural token pulses along active circuit curves
      pulseParticles.forEach((p) => {
        const show = state.layers.pulses && (!state.activeCircuit || state.activeCircuit === p.circuit);
        p.mesh.visible = show;
        if (show) {
          p.t = (p.t + dt * p.speed) % 1.0;
          p.curve.getPointAt(p.t, p.mesh.position);
        }
      });
      if (simplexGroup) simplexGroup.rotation.y = tSec * 0.25;
    }

    renderer.render(scene, camera);
    drawCompass();
    if (state.labels3D && currentEngine === '3d_brain') updateCallouts3D();
  }

  // ---- Synchronized 3-Plane Orthogonal Tomography Slice Renderer ----
  function renderSliceCanvas(canvas, grid, crossU, crossV, tauLineCol) {
    if (!canvas || !grid || !grid.length) return;
    const ctx = canvas.getContext('2d');
    const W = canvas.width, H = canvas.height;
    const rows = grid.length;
    const cols = grid[0].length || 1;
    const cw = W / cols, ch = H / rows;
    ctx.fillStyle = '#040508';
    ctx.fillRect(0, 0, W, H);
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const [cr, cg, cb] = mapColorRGB(grid[r][c], state.cmap);
        ctx.fillStyle = `rgb(${cr},${cg},${cb})`;
        ctx.fillRect(Math.floor(c * cw), Math.floor(r * ch), Math.ceil(cw), Math.ceil(ch));
      }
    }
    // Crosshair reticle
    const cx = Math.round(Math.max(0, Math.min(1, crossU)) * W);
    const cy = Math.round(Math.max(0, Math.min(1, crossV)) * H);
    ctx.strokeStyle = 'rgba(245, 208, 120, 0.85)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, H); ctx.moveTo(0, cy); ctx.lineTo(W, cy); ctx.stroke();

    if (typeof tauLineCol === 'number') {
      const tx = Math.round(tauLineCol * W);
      ctx.strokeStyle = '#EC4899';
      ctx.setLineDash([4, 3]);
      ctx.beginPath(); ctx.moveTo(tx, 0); ctx.lineTo(tx, H); ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  function renderAllSlices() {
    if (!snapshot || !snapshot.slices) return;
    const sl = snapshot.slices;
    const ux = (state.clipX + 64) / 128;
    const uy = (state.clipY + 64) / 128;
    const uz = 1.0 - (state.clipZ + 64) / 128;

    $('lblAxial').textContent = sl.axial.label || 'AXIAL Z: LAYER x HEAD';
    $('lblCoronal').textContent = sl.coronal.label || 'CORONAL Y: STEP x SIMPLEX';
    $('lblSagittal').textContent = sl.sagittal.label || 'SAGITTAL X: MODEL x CASE';

    renderSliceCanvas($('sliceAxial'), sl.axial.grid, ux, uz, null);
    renderSliceCanvas($('sliceCoronal'), sl.coronal.grid, Math.min(0.92, state.tau), uy, Math.min(0.92, state.tau));
    renderSliceCanvas($('sliceSagittal'), sl.sagittal.grid, uy, ux, null);

    // 4th Plane: Live Radon Sinogram / FBP Reconstruction (T1) + Spectral Effective Rank (T2/T8)
    const mv2 = snapshot.math_v2 || null;
    if (mv2 && $('sliceRadon')) {
      const rad = mv2.radon || {};
      const spec = mv2.spectral || {};
      const rGrid = state.radonShowFbp ? rad.reconstruction : rad.sinogram;
      if ($('lblRadon')) {
        $('lblRadon').textContent = state.radonShowFbp
          ? `FBP T1 (${String(rad.filter_name || 'hann').toUpperCase()})`
          : `RADON T1: SINOGRAM (${rad.n_angles || 24} ANG)`;
      }
      if (rGrid && rGrid.length) {
        renderSliceCanvas($('sliceRadon'), rGrid, 0.5, 0.5, null);
      }
      if ($('radonMetaReadout')) {
        $('radonMetaReadout').textContent = `R_eff=${spec.effective_rank ?? '--'} · Fiedler=${spec.fiedler_lambda2 ?? '--'} · PSNR=${rad.psnr_db ?? '--'}dB`;
      }
    }

    // Sync 3D textured cutting planes directly from the rendered 2D canvases
    if (frameAx && frameCor && frameSag) {
      [
        [frameAx, $('sliceAxial')],
        [frameCor, $('sliceCoronal')],
        [frameSag, $('sliceSagittal')],
      ].forEach(([fr, src]) => {
        const c = fr.userData.cvs.getContext('2d');
        c.clearRect(0, 0, 160, 160);
        c.drawImage(src, 0, 0, 160, 160);
        fr.userData.tex.needsUpdate = true;
      });
    }
  }

  // ---- Inspector, HUD, Co-Pilot & All 6 Companion Tabs ----
  function renderHudAndInspector() {
    if (!snapshot) return;
    const m = snapshot.active_model || {};
    const sx = snapshot.active_simplex || {};
    const cnt = snapshot.counts || {};
    const gTxt = m.gamma_id_weights === 1 ? 'gamma_ID=1 (White-Box PyTorch)' : 'gamma_ID=0 (Logprob/Behavioral)';
    const mv2 = snapshot.math_v2 || {};
    const spec2 = mv2.spectral || {};
    const conf2 = mv2.conformal || {};
    $('hudCoord').textContent = `${m.id || 'standby'} · L${m.num_layers || 24} H${m.num_heads || 16} · ${gTxt}`;
    $('hudMeta').textContent = `A_tau=${sx.a_tau ?? 0} · Phi_4=${(sx.phi4 ?? 0).toFixed(3)} · H=${(sx.entropy_bits ?? 0).toFixed(2)}b · R_eff=${spec2.effective_rank ?? '--'} · Gate=${conf2.advisory_gate || 'ANSWER'} · Ev=${cnt.all || 0}`;
    $('tauReadout').textContent = `A_tau=${sx.a_tau ?? 0} (A_tilde=${(sx.a_tilde ?? 0).toFixed(2)}) · Phi_4=${(sx.phi4 ?? 0).toFixed(3)} · Margin=${(sx.top1_margin ?? 0).toFixed(3)}`;

    const rawBtn = $('btnRawDrawer');
    if (rawBtn) {
      rawBtn.textContent = snapshot.raw_drawer_open ? `Hide Raw Rows (${cnt.all || 0})` : `Raw Rows Drawer (${cnt.all || 0})`;
      rawBtn.classList.toggle('active', !!snapshot.raw_drawer_open);
    }

    $('copilotRate').textContent = `${cnt.all || 0} ev · ${(snapshot.models || []).length} models`;
    $('copilotStatus').textContent = `Ready · ${(snapshot.anomalies || []).length} anomalies · ${snapshot.halbwachs ? snapshot.halbwachs.state : 'C0_READY'}`;

    // Populate Anomaly Replay Select
    const aSel = $('anomalyReplaySelect');
    if (aSel) {
      const prev = aSel.value;
      aSel.innerHTML = '<option value="">Replay detected live anomaly...</option>' +
        (snapshot.anomalies || []).slice(-25).reverse().map((a, i) =>
          `<option value="${i}">${esc(a.label)}</option>`
        ).join('');
      if (prev) aSel.value = prev;
    }

    // Quick Model Selector & Pills
    const mSel = $('modelQuickSelect');
    const pills = $('quickModelPills');
    if (mSel && pills) {
      const ms = snapshot.models || [];
      mSel.innerHTML = ms.length
        ? ms.map((x) => `<option value="${esc(x.id)}" ${x.id === snapshot.active_model_id ? 'selected' : ''}>${esc(x.id)} (${x.has_score ? x.accuracy_pct + '%' : x.events + ' ev'})</option>`).join('')
        : '<option value="">Awaiting live models...</option>';
      pills.innerHTML = ms.slice(0, 8).map((x) =>
        `<button type="button" class="qpill ${x.id === snapshot.active_model_id ? 'active' : ''}" data-model="${esc(x.id)}">${esc(x.id.split('/').pop())}</button>`
      ).join('');
      pills.querySelectorAll('.qpill').forEach((b) => {
        b.addEventListener('click', () => selectModel(b.dataset.model));
      });
    }

    renderInspector();
  }

  function renderInspector() {
    const el = $('inspectorBody');
    if (!el || !snapshot) return;
    const m = snapshot.active_model || {};
    const sx = snapshot.active_simplex || {};
    const comp = (atlasData && atlasData.components || []).find((c) => c.id === state.selectedAssembly);
    const isWb = m.gamma_id_weights === 1;

    const toksHtml = (sx.top_tokens || []).slice(0, 6).map((t) => {
      const pct = Math.round(t.prob * 100);
      const barCol = t.above_tau ? 'linear-gradient(90deg, #60A5FA, #EC4899)' : '#475569';
      return `<div class="tok-row"><span>${esc(t.token)}</span><div class="tok-track"><div class="tok-fill" style="width:${Math.max(3, pct)}%;background:${barCol}"></div></div><span>${pct}%</span></div>`;
    }).join('');

    el.innerHTML = `
      <span class="insp-badge ${isWb ? 'wb' : 'bb'}">${isWb ? 'TIER 2 WHITE-BOX (gamma_ID=1)' : esc(m.tier || 'gamma_ID=0')}</span>
      <h3 class="insp-title">${esc(m.id || 'Standby Reference')}</h3>
      <div class="insp-kv"><strong>Family:</strong> ${esc(m.family || '')} · <strong>Quant:</strong> ${esc(m.quant || '')}</div>
      <div class="insp-kv"><strong>Geometry:</strong> <code>L=${m.num_layers}</code> <code>H=${m.num_heads}</code> <code>KV=${m.kv_heads}</code> <code>d=${m.hidden_dim}</code></div>
      <div class="insp-kv"><strong>Session Outcome:</strong> ${m.has_score ? `${m.correct}/${m.scored} (${m.accuracy_pct}%)` : `${m.events || 0} live traces`} · <strong>Preempt:</strong> ${m.preemptions || 0} · <strong>Sec:</strong> ${m.security || 0}</div>
      <div class="insp-kv"><strong>Simplex (tau=${state.tau.toFixed(2)}):</strong> <code>A_tau=${sx.a_tau ?? 0}</code> <code>Phi_4=${(sx.phi4 ?? 0).toFixed(3)}</code> <code>H=${(sx.entropy_bits ?? 0).toFixed(2)}b</code></div>
      ${toksHtml ? `<div class="sec-title" style="margin-top:8px;">Output Probability Simplex</div><div class="tok-bars">${toksHtml}</div>` : ''}
      ${comp ? `<div class="sec-title" style="margin-top:10px;">Focused 3D Assembly</div><div class="insp-kv"><strong>${esc(comp.name)}</strong> (${esc(comp.zone)})<br/><code>${esc(comp.tensor)}</code><br/>${esc(comp.role)}</div>` : ''}
      <div class="insp-kv" style="margin-top:8px;font-size:0.68rem;"><strong>SHA-384:</strong> <code>${esc(String(snapshot.receipt_sha384 || '').slice(0, 24))}...</code></div>
    `;
  }

  function renderSweepsTab() {
    if (!snapshot) return;
    const c = snapshot.counts || {};
    const m = snapshot.active_model || {};
    $('sweepKpiGrid').innerHTML = [
      ['Total Traces', c.all || 0, `${(snapshot.models || []).length} active models`],
      ['Verified Score', c.scored ? `${((100 * c.correct) / c.scored).toFixed(1)}%` : 'Standby', `${c.correct || 0}/${c.scored || 0} correct`],
      ['Preemptions', c.preemptions || 0, snapshot.halbwachs ? snapshot.halbwachs.state : 'C0_READY'],
      ['Discordant Flips', c.discordant || 0, 'McNemar cross-family'],
      ['Security / Taint', c.security || 0, `${c.browser || 0} browser captures`],
      ['Epistemic Tier', `gamma_ID=${m.gamma_id_weights || 0}`, esc(m.tier || '')],
    ].map(([k, v, sub]) => `<div class="kpi-card"><small>${k}</small><strong>${v}</strong><span>${sub}</span></div>`).join('');

    $('sweepSealBox').textContent = `Contract: ${snapshot.contract} | Session: ${snapshot.session_id} | Generated: ${snapshot.generated_at} | SHA-384: ${snapshot.receipt_sha384} | advisory_only=True | clinical_action_authorized=False`;

    // Native Graphs Uniform Sweeps Renderer (zero ad-hoc canvas plots)
    const kind = $('sweepFilterKind').value;
    const xKey = $('sweepXAxis').value;
    const qsBase = `tau=${encodeURIComponent(state.tau.toFixed(3))}&model=${encodeURIComponent(state.selectedModelId || '')}&v=${encodeURIComponent(String(snapshot.receipt_sha384 || '').slice(0, 12))}`;
    const scQuery = `${qsBase}&filter=${encodeURIComponent(kind)}&x_axis=${encodeURIComponent(xKey)}`;

    const scImg = $('sweepScatterImg');
    if (scImg) scImg.src = `/api/sweeps/scatter.png?${scQuery}`;
    const llImg = $('logitLensImg');
    if (llImg) {
      llImg.src = `/api/sweeps/logit_lens.png?${qsBase}`;
      llImg.onclick = () => openLightbox(llImg.src, 'Logit-Lens Depth Convergence (Native Graphs)', 'Layer-by-layer quartic sharpness Phi_4 rendered via GEM Native Graphs.');
    }
    const kcImg = $('klosterCurveImg');
    if (kcImg) {
      kcImg.src = `/api/sweeps/kloster_curve.png?${qsBase}`;
      kcImg.onclick = () => openLightbox(kcImg.src, 'Kloster Superlevel Curve (Native Graphs)', 'Exact A_tau(p) and smooth A_tilde filtration curve rendered via GEM Native Graphs.');
    }

    sweepHitList = [];
    apiGet(`/api/sweeps/scatter.json?${scQuery}`).then((meta) => {
      if (!meta || !meta.ok) return;
      sweepLogicalW = Number(meta.logical_width) || 1160;
      sweepLogicalH = Number(meta.logical_height) || 430;
      sweepHitList = (meta.hits || []).map((h) => ({ px: Number(h.cx) || 0, py: Number(h.cy) || 0, p: h }));
    }).catch(() => {});
  }

  let sweepLogicalW = 1160;
  let sweepLogicalH = 430;
  let lastPlatesKey = '';

  async function renderDiagnosticPlates(force = false) {
    const grid = $('diagnosticPlatesGrid');
    if (!grid) return;
    const key = `${state.tau.toFixed(3)}|${state.selectedModelId || ''}|${(snapshot && snapshot.receipt_sha384) ? String(snapshot.receipt_sha384).slice(0, 12) : 'init'}`;
    if (!force && lastPlatesKey === key && grid.children.length > 0) return;
    lastPlatesKey = key;

    const q = `tau=${encodeURIComponent(state.tau.toFixed(3))}` + (state.selectedModelId ? `&model=${encodeURIComponent(state.selectedModelId)}` : '');
    try {
      const data = await apiGet(`/api/plates?${q}`);
      const plates = (data && data.plates) || [];
      grid.innerHTML = plates.map((p) => `
        <article class="plate-card" data-plate-id="${esc(p.id)}">
          <div class="plate-canvas-wrap" data-plate-zoom="${esc(p.id)}">
            <img src="${esc(p.image_url)}" alt="${esc(p.title)}" loading="eager"/>
          </div>
          <div class="plate-meta">
            <div class="plate-meta-head">
              <span class="pill-cat">${esc(p.category)}</span>
              <span class="pill-sha">Native Graphs · SHA-384 ${esc(String(p.receipt_sha384 || '').slice(0, 10))}</span>
            </div>
            <h3>${esc(p.title)}</h3>
            <p>${esc(p.description)}</p>
            <div class="plate-actions">
              <button type="button" class="btn-sm" data-plate-zoom-btn="${esc(p.id)}">Inspect 2x</button>
              <button type="button" class="btn-sm" data-plate-open-graphs="${esc(p.id)}">Open in Native Graphs -&gt;</button>
              <a class="btn-sm" href="${esc(p.image_url)}" download="gem_plate_${esc(p.id)}.png" style="text-decoration:none;">Save PNG</a>
            </div>
          </div>
        </article>
      `).join('');

      plates.forEach((p) => {
        const zoomFn = () => openLightbox(p.image_url, p.title, `${p.description} (${p.source_provenance})`);
        const wrap = grid.querySelector(`[data-plate-zoom="${p.id}"]`);
        const zbtn = grid.querySelector(`[data-plate-zoom-btn="${p.id}"]`);
        const gbtn = grid.querySelector(`[data-plate-open-graphs="${p.id}"]`);
        if (wrap) wrap.addEventListener('click', zoomFn);
        if (zbtn) zbtn.addEventListener('click', zoomFn);
        if (gbtn) {
          gbtn.addEventListener('click', async () => {
            try {
              await apiPost('/api/ui-action', {
                action: 'open_in_graphs',
                plate_id: p.id,
                tau: state.tau,
                model: state.selectedModelId || '',
              });
            } catch (_e) {}
          });
        }
      });
    } catch (err) {
      grid.innerHTML = `<div class="honesty-box">Native Graphs plate render error: ${esc(err.message)}</div>`;
    }
  }

  let lastMathKey = '';

  async function renderMathTab(force = false) {
    const grid = $('mathPlatesGrid');
    if (!grid) return;
    const key = `${state.tau.toFixed(3)}|${(snapshot && snapshot.receipt_sha384) ? String(snapshot.receipt_sha384).slice(0, 12) : 'init'}`;
    if (!force && lastMathKey === key && grid.children.length > 0) return;
    lastMathKey = key;

    const q = `tau=${encodeURIComponent(state.tau.toFixed(3))}&alpha=0.05`;
    try {
      const ledger = $('tomoProofLedger');
      const banner = $('mathCertBanner');
      const tomoProofs = await apiGet('/api/tomography/proofs').catch(() => null);
      if (ledger && tomoProofs && tomoProofs.proofs) {
        ledger.innerHTML = Object.entries(tomoProofs.proofs).map(([key, pr]) => {
          const tid = key.split('_')[0];
          const resList = Object.entries(pr.residuals || {}).map(([rk, rv]) => `${rk}=${rv}`).join(' · ');
          return `
            <article class="proof-card">
              <div class="pc-head"><span class="pc-id">${esc(tid)}</span><span class="pc-ok">${pr.proved ? 'PROVED · 0 RES' : 'CHECK'}</span></div>
              <div class="pc-name">${esc(pr.name || key)}</div>
              <div class="pc-res">${esc(resList)}</div>
            </article>`;
        }).join('');
        if (banner && tomoProofs.all_proved) {
          banner.innerHTML = `<strong>Tomography SymPy T1-T12:</strong> <code>${tomoProofs.proved_count}/${tomoProofs.total_count} PROVED (${tomoProofs.total_symbolic_checks} checks, 0 res)</code> · <code>SHA-384 ${esc(String(tomoProofs.sha384 || '').slice(0, 16))}</code> · Loading UGM-20 plates...`;
        }
      }
      const [data, cert] = await Promise.all([
        apiGet(`/api/math?${q}`),
        apiGet('/api/math/certificate.json').catch(() => null),
      ]);
      if (banner) {
        const tpTxt = tomoProofs && tomoProofs.all_proved
          ? `Tomography T1-T12: ${tomoProofs.proved_count}/${tomoProofs.total_count} PROVED (${tomoProofs.total_symbolic_checks} checks, 0 res)`
          : 'Tomography T1-T12: pending';
        const sym = (cert && cert.sympy) || {};
        const c99 = (cert && cert.c99_fixed_point_parity) || {};
        const c99Txt = c99.c99_available
          ? `C99 Q0.15/Q16.16: ${c99.parity_ok ? 'PASS' : 'CHECK'}`
          : 'Python-stdlib verified';
        banner.innerHTML = `<strong>Formal Proof Certs:</strong> <code>${esc(tpTxt)}</code> · <code>UGM ${esc(sym.n_proved || 0)}/${esc(sym.n_theorems || 0)}</code> · <code>${esc(c99Txt)}</code> · <code>SHA-384 ${esc(String((tomoProofs && tomoProofs.sha384) || (cert && cert.certificate_sha384) || '').slice(0, 16))}</code>`;
      }
      const plates = (data && data.plates) || [];
      grid.innerHTML = plates.map((p) => `
        <article class="plate-card" data-math-id="${esc(p.id)}">
          <div class="plate-canvas-wrap" data-math-zoom="${esc(p.id)}">
            <img src="${esc(p.image_url)}" alt="${esc(p.title)}" loading="eager"/>
          </div>
          <div class="plate-meta">
            <div class="plate-meta-head">
              <span class="pill-cat">${esc(p.category)}</span>
              <span class="pill-sha">Native Graphs Math · SHA-384 ${esc(String(p.receipt_sha384 || '').slice(0, 10))}</span>
            </div>
            <h3>${esc(p.title)}</h3>
            <p>${esc(p.description)}</p>
            <div class="plate-actions">
              <button type="button" class="btn-sm" data-math-zoom-btn="${esc(p.id)}">Inspect 2x</button>
              <button type="button" class="btn-sm" data-math-open-graphs="${esc(p.id)}">Open in Native Graphs -&gt;</button>
              <a class="btn-sm" href="${esc(p.image_url)}" download="gem_${esc(p.id)}.png" style="text-decoration:none;">Save PNG</a>
            </div>
          </div>
        </article>
      `).join('');

      plates.forEach((p) => {
        const zoomFn = () => openLightbox(p.image_url, p.title, `${p.description} (${p.source_provenance})`);
        const wrap = grid.querySelector(`[data-math-zoom="${p.id}"]`);
        const zbtn = grid.querySelector(`[data-math-zoom-btn="${p.id}"]`);
        const gbtn = grid.querySelector(`[data-math-open-graphs="${p.id}"]`);
        if (wrap) wrap.addEventListener('click', zoomFn);
        if (zbtn) zbtn.addEventListener('click', zoomFn);
        if (gbtn) {
          gbtn.addEventListener('click', async () => {
            try {
              await apiPost('/api/ui-action', {
                action: 'open_in_graphs',
                math_id: p.id,
                tau: state.tau,
                model: state.selectedModelId || '',
              });
            } catch (_e) {}
          });
        }
      });
    } catch (err) {
      grid.innerHTML = `<div class="honesty-box">Native Graphs math plate render error: ${esc(err.message)}</div>`;
    }
  }

  function renderAtlasTab() {
    if (snapshot) {
      $('tblActiveModels').innerHTML = (snapshot.models || []).map((m) => `
        <tr>
          <td><strong>${esc(m.id)}</strong></td>
          <td>${esc(m.family)}<br/><small style="color:var(--muted)">L${m.num_layers} · H${m.num_heads} · d=${m.hidden_dim} · ${esc(m.quant)}</small></td>
          <td><code>gamma_ID=${m.gamma_id_weights}</code><br/><small>${esc(m.tier)}</small></td>
          <td>${m.has_score ? `${m.accuracy_pct}% (${m.correct}/${m.scored})` : `${m.events} traces`}</td>
          <td>${m.preemptions} pre / ${m.security} sec</td>
          <td><code>A_tau=${m.mean_a_tau}</code> · <code>Phi_4=${m.mean_phi4}</code></td>
          <td><button type="button" class="btn-sm" data-fly-model="${esc(m.id)}">Fly to 3D</button></td>
        </tr>
      `).join('') || '<tr><td colspan="7">Awaiting live session models.</td></tr>';
      $('tblActiveModels').querySelectorAll('[data-fly-model]').forEach((b) => {
        b.addEventListener('click', () => {
          switchTab('tomography3d');
          selectModel(b.dataset.flyModel);
        });
      });
    }
    if (!atlasData) return;
    $('tblComponents').innerHTML = (atlasData.components || []).map((c) => `
      <tr>
        <td><strong>${esc(c.name)}</strong></td>
        <td>${esc(c.zone)}</td>
        <td><code>${esc(c.tensor)}</code></td>
        <td>${esc(c.role)}</td>
        <td><button type="button" class="btn-sm" data-fly-comp="${esc(c.id)}" data-fly-preset="${esc(c.preset)}">Fly to 3D</button></td>
      </tr>
    `).join('');
    $('tblComponents').querySelectorAll('[data-fly-comp]').forEach((b) => {
      b.addEventListener('click', () => {
        switchTab('tomography3d');
        state.selectedAssembly = b.dataset.flyComp;
        setCameraPreset(b.dataset.flyPreset);
        renderInspector();
      });
    });
    $('tblEquations').innerHTML = (atlasData.equations || []).map((e) => `
      <tr><td><code>${esc(e.symbol)}</code></td><td><strong>${esc(e.name)}</strong></td><td><code>${esc(e.formula)}</code></td><td>${esc(e.role)}</td></tr>
    `).join('');
    $('tblQuants').innerHTML = (atlasData.quant_formats || []).map((q) => `
      <tr><td><strong>${esc(q.format)}</strong></td><td>${esc(q.bits)}</td><td>${esc(q.block)}</td><td><code>${esc(q.lora_retention)}</code></td><td>${esc(q.notes)}</td></tr>
    `).join('');
    $('tblBib').innerHTML = (atlasData.bibliography || []).map((b) => `
      <tr><td><strong>${esc(b.title)}</strong></td><td>${esc(b.authors)}</td><td>${b.year}</td><td>${esc(b.topic)}</td></tr>
    `).join('');
  }

  function renderReplaysTab() {
    if (!snapshot) return;
    const deck = $('replayDeckGrid');
    const items = (snapshot.anomalies || []).slice(-12).reverse();
    deck.innerHTML = items.length ? items.map((a, idx) => `
      <article class="plate-card"><div class="plate-meta">
        <span class="pill-cat">${esc(a.kind)}</span>
        <h3>${esc(a.label)}</h3>
        <p>Model: ${esc(a.model)} · Case: ${esc(a.item_id)} · A_tau=${a.a_tau} · Phi_4=${a.phi4}</p>
        <div style="margin-top:8px;"><button type="button" class="btn-sm" data-replay-idx="${idx}">Load Replay in 3D -&gt;</button></div>
      </div></article>
    `).join('') : '<div class="honesty-box">No preemption, discordant, or security anomalies in this session yet.</div>';

    deck.querySelectorAll('[data-replay-idx]').forEach((b) => {
      b.addEventListener('click', () => {
        const a = items[Number(b.dataset.replayIdx)];
        if (a) focusAnomalyIn3D(a);
      });
    });

    $('snapCount').textContent = String(capturedSnapshots.length);
    $('snapshotGallery').innerHTML = capturedSnapshots.length ? capturedSnapshots.map((s, i) => `
      <article class="plate-card">
        <div class="plate-canvas-wrap" data-snap-i="${i}"><img src="${s.url}" alt="${esc(s.title)}"/></div>
        <div class="plate-meta"><span class="pill-cat">${esc(s.mode)}</span><h3>${esc(s.title)}</h3><p>${esc(s.ts)}</p></div>
      </article>
    `).join('') : '<div class="honesty-box">Click <strong>Save PNG</strong> on the 3D Tomography viewport to capture high-resolution frames here.</div>';
    $('snapshotGallery').querySelectorAll('[data-snap-i]').forEach((w) => {
      w.addEventListener('click', () => {
        const s = capturedSnapshots[Number(w.dataset.snapI)];
        if (s) openLightbox(s.url, s.title, s.ts);
      });
    });
  }

  async function refreshGgufVault() {
    $('vaultActionNote').textContent = 'Scanning local GGUF model headers (read-only)...';
    try {
      ggufData = await apiGet('/api/gguf-vault');
      const rows = ggufData.models || [];
      $('tblGgufVault').innerHTML = rows.length ? rows.map((r) => r.ok ? `
        <tr>
          <td><strong>${esc(r.name)}</strong></td>
          <td><code>${esc(r.architecture)}</code></td>
          <td>L${r.num_layers} / H${r.num_heads} (KV ${r.kv_heads}) / d=${r.hidden_dim}</td>
          <td>${r.tensor_count} tensors · ${r.size_gb} GB</td>
          <td><code>${esc(Object.entries(r.quant_breakdown || {}).map(([k, v]) => `${k}:${v}`).join(' '))}</code></td>
          <td>${esc(r.f14_lora_risk)}</td>
        </tr>
      ` : `<tr><td>${esc(r.name)}</td><td colspan="5">${esc(r.error)}</td></tr>`).join('') : '<tr><td colspan="6">No local GGUF model blobs detected in standard Ollama/model directories.</td></tr>';
      $('vaultActionNote').textContent = `Scanned ${rows.length} local GGUF files · SHA-384: ${String(ggufData.receipt_sha384 || '').slice(0, 28)}...`;
    } catch (err) {
      $('vaultActionNote').textContent = 'GGUF scan error: ' + err.message;
    }
  }

  // ---- Interactive Actions & Co-Pilot Steering ----
  function switchTab(tabId) {
    state.activeTab = tabId;
    document.querySelectorAll('.tab-btn').forEach((b) => {
      const on = b.dataset.tab === tabId;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === 'panel-' + tabId));
    if (tabId === 'sweeps') renderSweepsTab();
    if (tabId === 'plates') renderDiagnosticPlates();
    if (tabId === 'math') renderMathTab();
    if (tabId === 'atlas') renderAtlasTab();
    if (tabId === 'replays') renderReplaysTab();
    if (tabId === 'vault' && !ggufData) refreshGgufVault();
  }

  function setRenderMode(mode) {
    state.mode = mode;
    document.querySelectorAll('[data-mode]').forEach((b) => b.classList.toggle('active', b.dataset.mode === mode));
    applyShaderAndLayerState();
  }

  async function selectModel(modelId) {
    state.selectedModelId = modelId || '';
    await fetchSnapshot();
    setCameraPreset('hero');
  }

  function focusAnomalyIn3D(a) {
    switchTab('tomography3d');
    state.selectedModelId = a.model || state.selectedModelId;
    if (a.kind === 'preemption') {
      setRenderMode('biomech');
      state.activeCircuit = 'preemption';
      setCameraPreset('dorsal');
    } else if (a.kind === 'discordant') {
      setRenderMode('connectome');
      state.activeCircuit = 'discordance';
      setCameraPreset('hero');
    } else if (a.kind === 'security') {
      setRenderMode('biomech');
      state.activeCircuit = 'security';
      setCameraPreset('hero');
    } else {
      setRenderMode('continuum');
      setCameraPreset('dorsal');
    }
    document.querySelectorAll('[data-circuit]').forEach((b) => b.classList.toggle('active', b.dataset.circuit === state.activeCircuit));
    applyShaderAndLayerState();
    apiPost('/api/ui-action', { action: 'select_seq', seq: a.seq }).catch(() => {});
    fetchSnapshot();
  }

  async function triggerWhiteboxProbe(mode = 'direct') {
    const st = $('wbProbeStatus');
    const vn = $('vaultActionNote');
    if (st) st.textContent = 'Probing loopback PyTorch :8080 (gamma_ID=1)...';
    if (vn) vn.textContent = 'Probing loopback PyTorch :8080 (gamma_ID=1)...';
    try {
      const layerIdx = Number($('wbLayerSlider') ? $('wbLayerSlider').value : 12);
      const tensorName = $('wbTensorSelect') ? $('wbTensorSelect').value : 'q_proj';
      const res = await apiPost('/api/probe-whitebox', {
        prompt: '2+2=',
        mode,
        layer_idx: layerIdx,
        tensor_name: tensorName,
        tau: state.tau,
      });
      if (res.ok) {
        if (st) st.textContent = `gamma_ID=1 OK · L${res.layer_idx} ${res.tensor_name} (${res.compute_ms} ms)`;
        if (vn) vn.textContent = `PyTorch :8080 live probe OK (gamma_ID=1, ${res.model}, L${res.layer_idx} ${res.tensor_name})`;
        setRenderMode('xray');
        await fetchSnapshot();
      } else {
        const msg = res.error || 'PyTorch :8080 unavailable';
        if (st) st.textContent = msg;
        if (vn) vn.textContent = msg;
      }
    } catch (err) {
      if (st) st.textContent = 'Probe error: ' + err.message;
    }
  }

  function appendChatMsg(feedEl, role, text, badge) {
    if (!feedEl) return;
    const div = document.createElement('div');
    div.className = feedEl.id === 'zoeDockFeed' ? ('zoe-dock-msg ' + role) : ('zoe-msg ' + role);
    div.innerHTML = (badge ? `<span class="insp-badge">${esc(badge)}</span><br/>` : '') + esc(text);
    feedEl.appendChild(div);
    feedEl.scrollTop = feedEl.scrollHeight;
  }

  async function askZoe(question, targetFeed) {
    const q = String(question || '').trim();
    if (!q) return;
    appendChatMsg(targetFeed, 'user', q);
    try {
      const res = await apiPost('/api/ask', { question: q, tau: state.tau, model: state.selectedModelId });
      appendChatMsg(targetFeed, 'zoe', res.answer || 'No response.', res.badge);
      const d = res.directives || {};
      if (d.variant_id && variantsCtrl) {
        variantsCtrl.selectVariant(d.variant_id);
      }
      if (d.focus_model) { state.selectedModelId = d.focus_model; await fetchSnapshot(); }
      if (d.mode && !d.variant_id) setRenderMode(d.mode);
      if (typeof d.opacity === 'number') {
        state.opacity = d.opacity;
        $('sliderOpacity').value = Math.round(d.opacity * 100);
        $('lblOpacity').textContent = Math.round(d.opacity * 100) + '%';
      }
      if (typeof d.explode === 'number') {
        state.explode = d.explode;
        $('sliderExplode').value = Math.round(d.explode * 100);
        $('lblExplode').textContent = Math.round(d.explode * 100) + '%';
      }
      if (d.circuit) {
        state.activeCircuit = d.circuit;
        document.querySelectorAll('[data-circuit]').forEach((b) => b.classList.toggle('active', b.dataset.circuit === d.circuit));
      }
      if (d.clip) {
        state.clipEnabled = true;
        $('chkClip').checked = true;
      }
      if (d.quant_sim) {
        state.quantSim = d.quant_sim;
        document.querySelectorAll('[data-quant]').forEach((b) => b.classList.toggle('active', b.dataset.quant === d.quant_sim));
      }
      if (d.preset) setCameraPreset(d.preset);
      if (d.toggle_drawer) apiPost('/api/ui-action', { action: 'toggle_raw_drawer' }).catch(() => {});
      if (d.trigger_probe) triggerWhiteboxProbe('direct');
      applyShaderAndLayerState();
    } catch (err) {
      appendChatMsg(targetFeed, 'zoe', 'Co-Pilot error: ' + err.message);
    }
  }

  function openLightbox(src, title, caption) {
    $('lb-img').src = src;
    $('lb-caption').innerHTML = `<strong>${esc(title)}</strong><br/>${esc(caption || '')}`;
    $('lightbox').classList.add('open');
  }

  // ---- Guided Tour ----
  const TOUR_STOPS = [
    { title: '1/6 Sculpted Residual Manifold', note: 'Dual Attention (left) and SwiGLU MLP (right) hemispheres with live activation shading.', mode: 'tissue', preset: 'hero', explode: 0, opacity: 1 },
    { title: '2/6 GLSL Fresnel Glass X-Ray', note: 'Translucent Fresnel rim shell revealing nested Transformer rings, KV-cache core, and RoPE helix.', mode: 'xray', preset: 'hero', explode: 0.12, opacity: 0.42 },
    { title: '3/6 Kloster A_tau(p) Superlevel Sweep', note: 'Dynamic threshold contour isolating active high-mass modes above tau.', mode: 'continuum', preset: 'dorsal', explode: 0, opacity: 1 },
    { title: '4/6 Exploded Layer Dissection', note: 'Separating Attention, MLP, Residual Spine, KV-Cache, RoPE base, and lm_head Simplex Crown.', mode: 'lobe', preset: 'hero', explode: 0.72, opacity: 1 },
    { title: '5/6 Halbwachs Preemption & Circuits', note: 'Synchronized safety interlock collar and glowing circuit pathways.', mode: 'connectome', preset: 'deep', explode: 0.18, opacity: 0.35 },
    { title: '6/6 Multi-Model Constellation', note: 'Click any orbital beacon around the base to switch the 3D manifold to that live session model.', mode: 'tissue', preset: 'ventral', explode: 0, opacity: 0.85 },
  ];
  function stepTour(idx) {
    tourIdx = idx;
    const banner = $('tourBanner');
    if (tourIdx < 0 || tourIdx >= TOUR_STOPS.length) {
      banner.style.display = 'none';
      tourIdx = -1;
      return;
    }
    const st = TOUR_STOPS[tourIdx];
    $('tourTitle').textContent = st.title;
    $('tourNote').textContent = st.note;
    banner.style.display = 'flex';
    setRenderMode(st.mode);
    state.explode = st.explode;
    state.opacity = st.opacity;
    $('sliderExplode').value = Math.round(st.explode * 100);
    $('lblExplode').textContent = Math.round(st.explode * 100) + '%';
    $('sliderOpacity').value = Math.round(st.opacity * 100);
    $('lblOpacity').textContent = Math.round(st.opacity * 100) + '%';
    setCameraPreset(st.preset);
    applyShaderAndLayerState();
  }

  // ---- Data Fetch & Live Polling ----
  async function fetchSnapshot() {
    try {
      const qs = new URLSearchParams({ tau: state.tau.toFixed(3) });
      if (state.selectedModelId) qs.set('model', state.selectedModelId);
      if (selectedSeq > 0) qs.set('seq', String(selectedSeq));
      snapshot = await apiGet('/api/snapshot?' + qs.toString());
      renderHudAndInspector();
      rebuildSimplexAttractors();
      rebuildModelConstellation();
      renderAllSlices();
      applyShaderAndLayerState();
      if (currentEngine === '3d_scene' && variantsCtrl && variantsCtrl.getActiveVariant()) {
        applyActiveVariant(variantsCtrl.getActiveVariant());
      } else if (currentEngine === '2d_canvas' && variantsCtrl && variantsCtrl.getActiveVariant() && window.__TOMOGRAPHY_VARIANTS) {
        window.__TOMOGRAPHY_VARIANTS.render2DVariant($('variantCanvas2d'), variantsCtrl.getActiveVariant(), snapshot, state.tau, performance.now() * 0.001);
      }
      if (state.activeTab === 'sweeps') renderSweepsTab();
      if (state.activeTab === 'plates') renderDiagnosticPlates();
      if (state.activeTab === 'atlas') renderAtlasTab();
      if (state.activeTab === 'replays') renderReplaysTab();
    } catch (_e) {
      // Quietly tolerate transient loopback restart
    }
  }

  function stepFlowEvent(delta) {
    const pts = (snapshot && snapshot.sweep_points) || [];
    if (!pts.length) return;
    state.followLive = false;
    if ($('btnFlowPause')) { $('btnFlowPause').classList.add('active'); $('btnFlowPause').textContent = 'Resume'; }
    if ($('btnFreezeLive')) $('btnFreezeLive').classList.add('active');
    if ($('btnFollowLive')) $('btnFollowLive').classList.remove('active');
    const seqs = pts.map((p) => Number(p.seq || 0)).filter((x) => x > 0);
    if (!seqs.length) return;
    const idx = seqs.indexOf(selectedSeq);
    const nxt = idx >= 0 ? Math.max(0, Math.min(seqs.length - 1, idx + delta)) : (delta < 0 ? seqs.length - 1 : 0);
    selectedSeq = seqs[nxt];
    apiPost('/api/ui-action', { action: 'select_seq', seq: selectedSeq }).catch(() => {});
    fetchSnapshot();
  }

  function resolveDomExplainTarget(el) {
    const sel = String((window.getSelection && window.getSelection().toString()) || '').trim();
    if (!el) return { kind: 'element', key: '', label: 'Model Tomography Observatory', selected_text: sel };
    const id = el.id || '';
    if (id === 'sliceAxial') return { kind: 'slice', key: 'slice_axial', label: 'Axial Slice (Z): Layer x Head', selected_text: sel };
    if (id === 'sliceCoronal') return { kind: 'slice', key: 'slice_coronal', label: 'Coronal Slice (Y): Step x Simplex', selected_text: sel };
    if (id === 'sliceSagittal') return { kind: 'slice', key: 'slice_sagittal', label: 'Sagittal Slice (X): Model x Case', selected_text: sel };
    if (id === 'sliderTau' || el.closest('#tauBox')) return { kind: 'control', key: 'slider_tau', label: 'Metacognition Threshold Slider (tau)', selected_text: sel };
    if (id === 'btnRawDrawer') return { kind: 'control', key: 'raw_drawer', label: 'Collapsible Raw Rows Drawer', selected_text: sel };
    if (id === 'btnVariantPicker' || id === 'btnVarSimple' || id === 'btnVarRandom' || id === 'btnVarPrev' || id === 'btnVarNext') {
      return { kind: 'control', key: 'variant_picker', label: '100 Visual Telemetry Variants Switcher', selected_text: sel };
    }
    if (el.closest('.copilot-card')) return { kind: 'control', key: 'copilot', label: 'Zoe 3D Telemetry Co-Pilot', selected_text: sel };
    const btn = el.closest('button, label, tr, .kpi-card, .plate-card, .insp-kv');
    const txt = ((btn && btn.textContent) || el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 72);
    return {
      kind: sel ? 'selection' : 'control',
      key: id || (btn && btn.dataset && (btn.dataset.mode || btn.dataset.circuit || btn.dataset.tab)) || '',
      label: sel ? `Selection: "${sel.slice(0, 48)}"` : (txt || 'Model Tomography Control'),
      selected_text: sel,
    };
  }

  function wireUniversalRightClickAnd2D() {
    const c2d = $('variantCanvas2d');
    const hoverTip = $('hoverTip');
    if (c2d && window.__TOMOGRAPHY_VARIANTS) {
      c2d.addEventListener('pointermove', (e) => {
        const r = c2d.getBoundingClientRect();
        const hit = window.__TOMOGRAPHY_VARIANTS.findHitAt(e.clientX - r.left, e.clientY - r.top);
        if (hit && hit.label) {
          hoverTip.textContent = hit.label + '  (Right-click: What is this?)';
          hoverTip.style.left = Math.min(r.width - 260, e.clientX - r.left + 14) + 'px';
          hoverTip.style.top = Math.max(8, e.clientY - r.top - 28) + 'px';
          hoverTip.style.display = 'block';
          c2d.style.cursor = 'pointer';
        } else {
          hoverTip.style.display = 'none';
          c2d.style.cursor = 'default';
        }
      });
      c2d.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (!variantsCtrl) return;
        const r = c2d.getBoundingClientRect();
        const hit = window.__TOMOGRAPHY_VARIANTS.findHitAt(e.clientX - r.left, e.clientY - r.top);
        const av = variantsCtrl.getActiveVariant();
        if (hit) {
          variantsCtrl.showContextMenu(e.clientX, e.clientY, hit);
        } else {
          variantsCtrl.showContextMenu(e.clientX, e.clientY, {
            kind: 'variant',
            key: av ? av.id : 'v001',
            variant_id: av ? av.id : 'v001',
            label: av ? `View #${String(av.number).padStart(2, '0')}: ${av.name}` : 'Live Telemetry View',
            plain: av ? av.plain_english : '',
          });
        }
      });
    }

    // Global right-click across all docks, sliders, slices, inspector, Sweeps, Ask Zoe, Atlas, Vault
    document.addEventListener('contextmenu', (e) => {
      if (e.target && (e.target.closest('#gemCtxMenu') || e.target.closest('.vg-card'))) return;
      if (renderer && e.target === renderer.domElement) return;
      if (c2d && e.target === c2d) return;
      if (!variantsCtrl) return;
      e.preventDefault();
      const target = resolveDomExplainTarget(e.target);
      variantsCtrl.showContextMenu(e.clientX, e.clientY, target);
    });
  }

  function wireControls() {
    document.querySelectorAll('.tab-btn').forEach((b) => b.addEventListener('click', () => switchTab(b.dataset.tab)));
    document.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
      // Selecting a brain shader button switches cleanly back into 3D Brain engine
      if (currentEngine !== '3d_brain' && variantsCtrl) {
        const modeToVid = { tissue: 'v031', xray: 'v032', lobe: 'v033', aal: 'v034', connectome: 'v035', continuum: 'v036', biomech: 'v037', cad: 'v040' };
        variantsCtrl.selectVariant(modeToVid[b.dataset.mode] || 'v031');
      } else {
        setRenderMode(b.dataset.mode);
      }
    }));
    document.querySelectorAll('[data-preset]').forEach((b) => b.addEventListener('click', () => setCameraPreset(b.dataset.preset)));

    if ($('btnFlowPause')) {
      $('btnFlowPause').addEventListener('click', () => {
        state.followLive = !state.followLive;
        $('btnFlowPause').classList.toggle('active', !state.followLive);
        $('btnFlowPause').textContent = state.followLive ? 'Pause' : 'Resume';
        if ($('btnFollowLive')) $('btnFollowLive').classList.toggle('active', state.followLive);
        if ($('btnFreezeLive')) $('btnFreezeLive').classList.toggle('active', !state.followLive);
        if (state.followLive) { selectedSeq = 0; fetchSnapshot(); }
      });
    }
    if ($('btnFlowPrev')) $('btnFlowPrev').addEventListener('click', () => stepFlowEvent(-1));
    if ($('btnFlowNext')) $('btnFlowNext').addEventListener('click', () => stepFlowEvent(+1));
    if ($('btnFlowLatest')) {
      $('btnFlowLatest').addEventListener('click', () => {
        selectedSeq = 0;
        state.followLive = true;
        if ($('btnFlowPause')) { $('btnFlowPause').classList.remove('active'); $('btnFlowPause').textContent = 'Pause'; }
        if ($('btnFollowLive')) $('btnFollowLive').classList.add('active');
        if ($('btnFreezeLive')) $('btnFreezeLive').classList.remove('active');
        fetchSnapshot();
      });
    }

    $('btnAutoOrbit').addEventListener('click', (e) => {
      state.autoOrbit = !state.autoOrbit;
      e.currentTarget.classList.toggle('active', state.autoOrbit);
    });

    $('sliderTau').addEventListener('input', (e) => {
      state.tau = Number(e.target.value) / 100;
      $('lblTau').textContent = state.tau.toFixed(2);
      applyShaderAndLayerState();
      fetchSnapshot();
    });
    $('sliderOpacity').addEventListener('input', (e) => {
      state.opacity = Number(e.target.value) / 100;
      $('lblOpacity').textContent = e.target.value + '%';
      applyShaderAndLayerState();
    });
    $('sliderExplode').addEventListener('input', (e) => {
      state.explode = Number(e.target.value) / 100;
      $('lblExplode').textContent = e.target.value + '%';
      applyShaderAndLayerState();
    });
    $('wbLayerSlider').addEventListener('input', (e) => { $('lblWbLayer').textContent = 'L' + e.target.value; });
    $('btnLabProbeDirect').addEventListener('click', () => triggerWhiteboxProbe('direct'));
    $('btnLabProbeShadow').addEventListener('click', () => triggerWhiteboxProbe('agy_shadow'));
    $('btnProbe8080').addEventListener('click', () => triggerWhiteboxProbe('direct'));
    $('btnVaultProbe8080').addEventListener('click', () => triggerWhiteboxProbe('direct'));

    document.querySelectorAll('[data-circuit]').forEach((b) => {
      b.addEventListener('click', () => {
        state.activeCircuit = state.activeCircuit === b.dataset.circuit ? '' : b.dataset.circuit;
        document.querySelectorAll('[data-circuit]').forEach((x) => x.classList.toggle('active', x.dataset.circuit === state.activeCircuit));
        if (state.activeCircuit && state.mode === 'tissue') setRenderMode('xray');
        applyShaderAndLayerState();
      });
    });

    document.querySelectorAll('[data-quant]').forEach((b) => {
      b.addEventListener('click', () => {
        state.quantSim = b.dataset.quant;
        document.querySelectorAll('[data-quant]').forEach((x) => x.classList.toggle('active', x.dataset.quant === state.quantSim));
        if (state.quantSim === 'q4_0') setRenderMode('cad');
        applyShaderAndLayerState();
      });
    });

    document.querySelectorAll('[data-slice]').forEach((b) => {
      b.addEventListener('click', () => {
        const s = b.dataset.slice;
        if (s === 'reset') {
          state.clipEnabled = false; state.clipX = 0; state.clipY = 0; state.clipZ = 0;
        } else {
          state.clipEnabled = true;
          state.clipX = s === 'sag' ? 0 : 64;
          state.clipY = s === 'cor' ? 0 : 64;
          state.clipZ = s === 'ax' ? 0 : 64;
        }
        $('chkClip').checked = state.clipEnabled;
        $('clipX').value = state.clipX; $('lbl-clipX').textContent = state.clipX.toFixed(1);
        $('clipY').value = state.clipY; $('lbl-clipY').textContent = state.clipY.toFixed(1);
        $('clipZ').value = state.clipZ; $('lbl-clipZ').textContent = state.clipZ.toFixed(1);
        applyShaderAndLayerState();
        renderAllSlices();
      });
    });

    $('chkClip').addEventListener('change', (e) => { state.clipEnabled = e.target.checked; applyShaderAndLayerState(); });
    ['clipX', 'clipY', 'clipZ'].forEach((id) => {
      $(id).addEventListener('input', (e) => {
        state[id] = Number(e.target.value);
        $('lbl-' + id).textContent = state[id].toFixed(1);
        if (!state.clipEnabled) { state.clipEnabled = true; $('chkClip').checked = true; }
        applyShaderAndLayerState();
        renderAllSlices();
      });
    });

    Object.keys(state.layers).forEach((k) => {
      const el = $('chk-' + k);
      if (el) el.addEventListener('change', (e) => { state.layers[k] = e.target.checked; applyShaderAndLayerState(); });
    });

    // Click on 2D orthogonal slices moves 3D cutting plane & reticle
    [
      ['sliceAxial', (u, v) => { state.clipX = Math.round((u - 0.5) * 128); state.clipZ = Math.round((0.5 - v) * 128); }],
      ['sliceCoronal', (u, v) => { state.tau = Math.max(0.02, Math.min(0.90, u)); $('sliderTau').value = Math.round(state.tau * 100); $('lblTau').textContent = state.tau.toFixed(2); state.clipY = Math.round((v - 0.5) * 128); }],
      ['sliceSagittal', (u, v) => { state.clipY = Math.round((u - 0.5) * 128); state.clipX = Math.round((v - 0.5) * 128); }],
    ].forEach(([id, fn]) => {
      $(id).addEventListener('click', (e) => {
        const r = e.currentTarget.getBoundingClientRect();
        fn((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
        state.clipEnabled = true; $('chkClip').checked = true;
        $('clipX').value = state.clipX; $('lbl-clipX').textContent = state.clipX.toFixed(1);
        $('clipY').value = state.clipY; $('lbl-clipY').textContent = state.clipY.toFixed(1);
        $('clipZ').value = state.clipZ; $('lbl-clipZ').textContent = state.clipZ.toFixed(1);
        applyShaderAndLayerState();
        renderAllSlices();
      });
    });

    document.querySelectorAll('[data-cmap]').forEach((b) => {
      b.addEventListener('click', () => {
        state.cmap = b.dataset.cmap;
        document.querySelectorAll('[data-cmap]').forEach((x) => x.classList.toggle('active', x.dataset.cmap === state.cmap));
        renderAllSlices();
      });
    });

    // Viewport Quick Tools
    $('btnTour').addEventListener('click', () => stepTour(tourIdx < 0 ? 0 : -1));
    $('btnTourNext').addEventListener('click', () => stepTour(tourIdx + 1));
    $('btnTourStop').addEventListener('click', () => stepTour(-1));
    $('btnMeasure').addEventListener('click', (e) => {
      state.measureMode = !state.measureMode;
      e.currentTarget.classList.toggle('active', state.measureMode);
      if (!state.measureMode) {
        measurePts = [];
        if (caliperGroup) while (caliperGroup.children.length) caliperGroup.remove(caliperGroup.children[0]);
        $('caliperBadge').style.display = 'none';
      }
    });
    $('btnLabels3D').addEventListener('click', (e) => {
      state.labels3D = !state.labels3D;
      e.currentTarget.classList.toggle('active', state.labels3D);
      updateCallouts3D();
    });
    $('btnToggleStrip').addEventListener('click', (e) => {
      const strip = $('sliceStrip');
      strip.classList.toggle('collapsed');
      e.currentTarget.textContent = strip.classList.contains('collapsed') ? 'Show Slice Strip' : 'Hide Slice Strip';
      window.dispatchEvent(new Event('resize'));
    });

    // Surgical Counterfactual Knockout (T5), Cross-Model 3D Diff (T9), & Radon Sinogram/FBP Toggle (T1)
    if ($('btnToggleRadonView')) {
      $('btnToggleRadonView').addEventListener('click', () => {
        state.radonShowFbp = !state.radonShowFbp;
        renderAllSlices();
      });
    }
    if ($('sliceRadon')) {
      $('sliceRadon').addEventListener('click', () => {
        state.radonShowFbp = !state.radonShowFbp;
        renderAllSlices();
      });
    }
    if ($('koLayerSlider')) {
      $('koLayerSlider').addEventListener('input', (e) => {
        $('lblKoLayer').textContent = `L${e.target.value}`;
      });
    }
    if ($('koHeadSlider')) {
      $('koHeadSlider').addEventListener('input', (e) => {
        $('lblKoHead').textContent = `H${e.target.value} · 0.0x`;
      });
    }
    if ($('btnRunKnockout')) {
      $('btnRunKnockout').addEventListener('click', async () => {
        const lIdx = Number($('koLayerSlider') ? $('koLayerSlider').value : 12);
        const hIdx = Number($('koHeadSlider') ? $('koHeadSlider').value : 0);
        const maxL = (snapshot && snapshot.active_model && snapshot.active_model.num_layers) || 24;
        state.knockoutLayerNorm = Math.max(0, Math.min(1, lIdx / Math.max(1, maxL - 1)));
        state.knockoutAmp = 1.0;
        state.diffMode = 0.0;
        syncUniforms();
        try {
          const res = await apiPost('/api/tomography/knockout', {
            layer_idx: lIdx, head_idx: hIdx, scale: 0.0, tau: state.tau, model: state.selectedModelId || undefined,
          });
          const ko = res.knockout || {};
          $('koReadout').textContent = `L${ko.layer_idx}.H${ko.head_idx}: dA_tau=${ko.delta_a_tau >= 0 ? '+' : ''}${ko.delta_a_tau} · dPhi4=${ko.delta_phi4 >= 0 ? '+' : ''}${ko.delta_phi4} · T5 Cert ${ko.t5_certificate_holds ? 'PASS' : 'FAIL'}${ko.certified_inert ? ' (INERT)' : ''}`;
        } catch (err) {
          $('koReadout').textContent = 'Knockout error: ' + err.message;
        }
      });
    }
    if ($('btnRunModelDiff')) {
      $('btnRunModelDiff').addEventListener('click', async () => {
        state.diffMode = state.diffMode > 0.5 ? 0.0 : 1.0;
        state.knockoutAmp = 0.0;
        syncUniforms();
        try {
          const res = await apiPost('/api/tomography/diff', { tau: state.tau, model_a: state.selectedModelId || undefined });
          const d = res.diff || {};
          $('koReadout').textContent = `Diff ${d.model_a} vs ${d.model_b}: JSD=${d.jsd_bits}b · D_K=${d.kloster_d_k} · FR=${d.fisher_rao_rad}rad · ||dM||=${d.frobenius_norm}`;
        } catch (err) {
          $('koReadout').textContent = 'Diff error: ' + err.message;
        }
      });
    }
    if ($('btnResetIntervention')) {
      $('btnResetIntervention').addEventListener('click', () => {
        state.knockoutLayerNorm = -1.0;
        state.knockoutAmp = 0.0;
        state.diffMode = 0.0;
        syncUniforms();
        $('koReadout').textContent = 'Intervention cleared · Obsidian Glass baseline active';
      });
    }
    $('btnSnapshot').addEventListener('click', () => {
      let url = '';
      const av = variantsCtrl ? variantsCtrl.getActiveVariant() : null;
      if (currentEngine === '2d_canvas' && $('variantCanvas2d')) {
        url = $('variantCanvas2d').toDataURL('image/png');
      } else if (renderer) {
        renderer.render(scene, camera);
        url = renderer.domElement.toDataURL('image/png');
      }
      if (!url) return;
      const modeTag = av ? `${av.id}_${av.renderer}` : state.mode;
      capturedSnapshots.unshift({
        url,
        title: `${(snapshot && snapshot.active_model_id) || 'tomography'} (${av ? av.name : state.mode})`,
        mode: modeTag,
        ts: new Date().toLocaleTimeString(),
      });
      const a = document.createElement('a');
      a.href = url;
      a.download = `gem_tomography_${modeTag}.png`;
      a.click();
    });
    $('btnRawDrawer').addEventListener('click', async () => {
      try {
        const res = await apiPost('/api/ui-action', { action: 'toggle_raw_drawer' });
        if (snapshot) snapshot.raw_drawer_open = !!res.raw_drawer_open;
        renderHudAndInspector();
      } catch (_e) {}
    });

    // Co-Pilot Live Controls & Scanners
    $('btnFollowLive').addEventListener('click', () => {
      state.followLive = true;
      $('btnFollowLive').classList.add('active');
      $('btnFreezeLive').classList.remove('active');
      fetchSnapshot();
    });
    $('btnFreezeLive').addEventListener('click', () => {
      state.followLive = false;
      $('btnFreezeLive').classList.add('active');
      $('btnFollowLive').classList.remove('active');
    });
    document.querySelectorAll('[data-scan]').forEach((b) => {
      b.addEventListener('click', () => {
        const kind = b.dataset.scan;
        const hits = (snapshot && snapshot.anomalies || []).filter((a) => a.kind === kind);
        if (hits.length) {
          focusAnomalyIn3D(hits[hits.length - 1]);
          appendChatMsg($('zoeDockFeed'), 'zoe', `Scanner locked onto ${hits[hits.length - 1].label}.`, `Scan: ${kind}`);
        } else {
          state.activeCircuit = kind === 'preemption' ? 'preemption' : (kind === 'discordant' ? 'discordance' : (kind === 'security' ? 'security' : 'forward'));
          setRenderMode(kind === 'overconfident' ? 'continuum' : 'xray');
          appendChatMsg($('zoeDockFeed'), 'zoe', `0 ${kind} anomalies in current session; armed ${state.activeCircuit} circuit monitor.`, `Scan: ${kind}`);
        }
      });
    });
    $('anomalyReplaySelect').addEventListener('change', (e) => {
      const idx = e.target.value;
      if (idx === '' || !snapshot) return;
      const list = (snapshot.anomalies || []).slice(-25).reverse();
      if (list[Number(idx)]) focusAnomalyIn3D(list[Number(idx)]);
    });

    // Co-Pilot Dock & Full Ask Zoe Forms
    $('zoeDockToggleBtn').addEventListener('click', (e) => {
      const body = $('zoeDockBody');
      const hidden = body.style.display === 'none';
      body.style.display = hidden ? 'block' : 'none';
      e.currentTarget.textContent = hidden ? 'Collapse' : 'Expand';
    });
    $('zoeDockResetBtn').addEventListener('click', () => { $('zoeDockFeed').innerHTML = ''; });
    $('zoeDockForm').addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = $('zoeDockInput');
      askZoe(inp.value, $('zoeDockFeed'));
      inp.value = '';
    });
    document.querySelectorAll('[data-ask]').forEach((b) => b.addEventListener('click', () => askZoe(b.dataset.ask, $('zoeDockFeed'))));
    $('askZoeForm').addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = $('askZoeInput');
      askZoe(inp.value, $('askZoeFeed'));
      inp.value = '';
    });
    document.querySelectorAll('[data-fullask]').forEach((b) => b.addEventListener('click', () => askZoe(b.dataset.fullask, $('askZoeFeed'))));

    $('modelQuickSelect').addEventListener('change', (e) => selectModel(e.target.value));

    // Sweeps interactions (Native Graphs PNG + logical hit-region projection)
    $('sweepFilterKind').addEventListener('change', renderSweepsTab);
    $('sweepXAxis').addEventListener('change', renderSweepsTab);
    $('btnSweepTo3d').addEventListener('click', () => switchTab('tomography3d'));
    if ($('btnOpenGraphsStage')) {
      $('btnOpenGraphsStage').addEventListener('click', async () => {
        try {
          await apiPost('/api/ui-action', {
            action: 'open_in_graphs',
            tau: state.tau,
            model: state.selectedModelId || '',
          });
        } catch (_e) {}
      });
    }
    if ($('btnSweepOpenGraphs')) {
      $('btnSweepOpenGraphs').addEventListener('click', async () => {
        try {
          await apiPost('/api/ui-action', {
            action: 'open_in_graphs',
            sweep_id: 'scatter',
            filter: $('sweepFilterKind').value,
            x_axis: $('sweepXAxis').value,
            tau: state.tau,
            model: state.selectedModelId || '',
          });
        } catch (_e) {}
      });
    }
    document.querySelectorAll('[data-open-sweep]').forEach((b) => {
      b.addEventListener('click', async () => {
        try {
          await apiPost('/api/ui-action', {
            action: 'open_in_graphs',
            sweep_id: b.dataset.openSweep,
            tau: state.tau,
            model: state.selectedModelId || '',
          });
        } catch (_e) {}
      });
    });
    const scImgEl = $('sweepScatterImg');
    if (scImgEl) {
      scImgEl.addEventListener('mousemove', (e) => {
        const r = e.currentTarget.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return;
        const mx = (e.clientX - r.left) * (sweepLogicalW / r.width);
        const my = (e.clientY - r.top) * (sweepLogicalH / r.height);
        const hit = sweepHitList.find((h) => Math.hypot(h.px - mx, h.py - my) < 14);
        if (hit) {
          const p = hit.p;
          $('sweepHoverReadout').textContent = `seq #${p.seq} · ${p.model} · ${p.item_id} · A_tau=${p.a_tau} · Phi_4=${p.phi4} · H=${p.entropy}b · ${p.detail}`;
        }
      });
      scImgEl.addEventListener('click', (e) => {
        const r = e.currentTarget.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return;
        const mx = (e.clientX - r.left) * (sweepLogicalW / r.width);
        const my = (e.clientY - r.top) * (sweepLogicalH / r.height);
        const hit = sweepHitList.find((h) => Math.hypot(h.px - mx, h.py - my) < 16);
        if (hit) {
          focusAnomalyIn3D({
            kind: hit.p.overconfident ? 'overconfident' : 'preemption',
            model: hit.p.model,
            seq: hit.p.seq,
            item_id: hit.p.item_id,
            label: `${hit.p.model} seq #${hit.p.seq}`,
          });
        }
      });
    }

    // Vault & Math actions
    const btnRefreshMath = $('btnRefreshMath');
    if (btnRefreshMath) btnRefreshMath.addEventListener('click', () => renderMathTab(true));
    $('btnRefreshGguf').addEventListener('click', refreshGgufVault);
    $('btnDownloadObj').addEventListener('click', () => {
      const qs = state.selectedModelId ? ('?model=' + encodeURIComponent(state.selectedModelId)) : '';
      window.open('/api/export/obj' + qs, '_blank');
    });
    $('btnDownloadReceipt').addEventListener('click', () => {
      if (!snapshot) return;
      const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = `gem_tomography_receipt_${snapshot.session_id || 'live'}.json`;
      a.click();
    });

    // Global Jump Search
    const gInp = $('globalSearch');
    const gDrop = $('globalResults');
    gInp.addEventListener('input', () => {
      const q = gInp.value.trim().toLowerCase();
      if (!q) { gDrop.style.display = 'none'; return; }
      const hits = [];
      ((snapshot && snapshot.models) || []).forEach((m) => {
        if (m.id.toLowerCase().includes(q) || m.family.toLowerCase().includes(q)) {
          hits.push({ title: m.id, sub: `${m.family} · gamma_ID=${m.gamma_id_weights}`, fn: () => { switchTab('tomography3d'); selectModel(m.id); } });
        }
      });
      ((atlasData && atlasData.components) || []).forEach((c) => {
        if (c.name.toLowerCase().includes(q) || c.tensor.toLowerCase().includes(q)) {
          hits.push({ title: c.name, sub: c.tensor, fn: () => { switchTab('tomography3d'); state.selectedAssembly = c.id; setCameraPreset(c.preset); renderInspector(); } });
        }
      });
      ((atlasData && atlasData.equations) || []).forEach((eq) => {
        if (eq.symbol.toLowerCase().includes(q) || eq.name.toLowerCase().includes(q)) {
          hits.push({ title: `${eq.symbol} - ${eq.name}`, sub: eq.formula, fn: () => { switchTab('tomography3d'); setRenderMode('continuum'); } });
        }
      });
      const vcat = variantsCtrl && variantsCtrl.getCatalog();
      ((vcat && vcat.variants) || []).forEach((v) => {
        if (v.name.toLowerCase().includes(q) || v.family_name.toLowerCase().includes(q) || v.tagline.toLowerCase().includes(q) || String(v.number) === q) {
          hits.push({ title: `View #${String(v.number).padStart(2, '0')}: ${v.name}`, sub: `${v.family_short} · ${v.clarity_label}`, fn: () => { switchTab('tomography3d'); variantsCtrl.selectVariant(v.id); } });
        }
      });
      gDrop.innerHTML = hits.length
        ? hits.slice(0, 10).map((h, i) => `<button type="button" class="g-item" data-gi="${i}"><strong>${esc(h.title)}</strong><span>${esc(h.sub)}</span></button>`).join('')
        : '<div class="g-empty">No matching model, assembly, or equation.</div>';
      gDrop.querySelectorAll('[data-gi]').forEach((b) => b.addEventListener('click', () => {
        hits[Number(b.dataset.gi)].fn();
        gDrop.style.display = 'none';
        gInp.value = '';
      }));
      gDrop.style.display = 'block';
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.gsearch-wrap')) gDrop.style.display = 'none';
    });

    // Lightbox close
    $('lb-close').addEventListener('click', () => $('lightbox').classList.remove('open'));
    $('lightbox').addEventListener('click', (e) => { if (e.target.id === 'lightbox') $('lightbox').classList.remove('open'); });
  }

  // ---- Boot ----
  window.__TOMOGRAPHY_API = {
    setRenderMode,
    setCameraPreset,
    switchTab,
    selectModel,
    fetchSnapshot,
    triggerWhiteboxProbe,
    selectVariant: (id) => variantsCtrl && variantsCtrl.selectVariant(id),
    openVariantGallery: () => variantsCtrl && variantsCtrl.openGallery(),
    getActiveVariant: () => variantsCtrl && variantsCtrl.getActiveVariant(),
    stepFlowEvent,
  };

  async function boot() {
    init3DScene();
    wireControls();
    if (window.__TOMOGRAPHY_VARIANTS) {
      variantsCtrl = window.__TOMOGRAPHY_VARIANTS.createController({
        onVariantSelected: (v) => {
          switchTab('tomography3d');
          applyActiveVariant(v);
        },
        onSelectModel: (mid) => selectModel(mid),
        onAskCopilot: (q) => askZoe(q, $('zoeDockFeed')),
        onUiAction: (payload) => apiPost('/api/ui-action', payload).catch(() => ({ ok: false })),
        getTau: () => state.tau,
        getModelId: () => state.selectedModelId,
      });
      variantsCtrl.wireUI();
    }
    wireUniversalRightClickAnd2D();
    appendChatMsg($('zoeDockFeed'), 'zoe', 'Zoe 3D Tomography Co-Pilot ready with 100 live telemetry views. Right-click anything to ask "What is this?", or say "make it simpler", "subway map", "CERN detector", "3D helix", or "glass x-ray".', 'Live Verifier');
    try { atlasData = await apiGet('/api/atlas'); } catch (_e) { atlasData = null; }
    try {
      const vcat = await apiGet('/api/variants');
      if (variantsCtrl && vcat && vcat.ok) {
        variantsCtrl.setCatalog(vcat);
      }
    } catch (_e) {}
    await fetchSnapshot();
    if (variantsCtrl && variantsCtrl.getActiveVariant()) {
      applyActiveVariant(variantsCtrl.getActiveVariant());
    }
    setInterval(() => {
      if (state.followLive && !document.hidden) fetchSnapshot();
    }, 2200);
  }

  boot();
})();
