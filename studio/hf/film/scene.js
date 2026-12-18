// The hyperframes look of the zoom-out ladder. It decides nothing: every position, size, number, colour and moment
// comes from window.LADDER, the per-frame state studio.ladder.Painter.state worked out (studio/hf.py wrote it).
// Each frame is a pure function of its state, so frames may be drawn in any order (the hf-seek protocol).
import * as THREE from "./lib/three.module.js";

const L = window.LADDER, M = L.meta, FR = L.frames;
const W = M.W, H = M.H, AX = M.AX, AY = M.AY, FPS = M.fps;
const smooth = (x, a, b) => { const u = Math.min(1, Math.max(0, (x - a) / (b - a))); return u * u * (3 - 2 * u); };
const rand = (() => { let s = 20261214 >>> 0; return () => { s |= 0; s = (s + 0x6D2B79F5) | 0; let r = Math.imul(s ^ (s >>> 15), 1 | s); r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r; return ((r ^ (r >>> 14)) >>> 0) / 4294967296; }; })();
const v3 = (c) => new THREE.Vector3(c[0] / 255, c[1] / 255, c[2] / 255);

// ---- the picture: sky, stars, the galaxy and the bodies, in WebGL -----------------------------------------------
const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true, alpha: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.setClearColor(0x121216, 1);
const scene = new THREE.Scene(), cam = new THREE.Camera();
const QUAD = new THREE.PlaneGeometry(2, 2);
let order = 0;
const add = (o) => { o.frustumCulled = false; o.renderOrder = order++; scene.add(o); return o; };
const PX = `vec4 px(vec2 p) { return vec4(p.x / ${W}.0 * 2.0 - 1.0, 1.0 - p.y / ${H}.0 * 2.0, 0.0, 1.0); }`;      // screen pixels, y down
const layer = (m) => Object.assign(m, { transparent: true, depthTest: false, depthWrite: false });
const premultiplied = (m) => Object.assign(layer(m), { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
  blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor });

// a faint glow around the point the view pulls back from
add(new THREE.Mesh(QUAD, layer(new THREE.ShaderMaterial({
  vertexShader: `void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }`,
  fragmentShader: `void main() {
    vec2 q = (vec2(gl_FragCoord.x, ${H}.0 - gl_FragCoord.y) - vec2(${AX}.0, ${AY}.0)) / vec2(900.0, 1100.0);
    float g = clamp(1.0 - length(q), 0.0, 1.0); g *= g;
    gl_FragColor = vec4(vec3(0.045, 0.07, 0.15) * g + vec3(0.068, 0.072, 0.086), 1.0); }`,
}))));

const STREAK = `
  varying float vB; varying float vStretch; varying vec2 vDir; varying vec3 vTint;
  void main() {
    vec2 q = gl_PointCoord * 2.0 - 1.0;                 // screen coordinates, y down, like vDir
    float along = dot(q, vDir), across = dot(q, vec2(-vDir.y, vDir.x));
    float s = 1.0 + 2.5 * vStretch;                     // a streak along the direction of travel while zooming
    float r2 = along * along + across * across * s * s;
    float g = exp(-r2 * 7.0) + 0.32 * exp(-r2 * 1.45);
    gl_FragColor = vec4(vTint * g * vB, 1.0); }`;

// near stars: they drift toward the centre as the view pulls back, deeper ones faster; one that reaches it comes back
// in from beyond the corners. They dim (state sky.dim) once the far star field takes over.
const N_NEAR = 1500, R_LO = Math.log(30), R_RANGE = Math.log(2300 / 30);
const nearPos = new Float32Array(N_NEAR * 3), nearA = new Float32Array(N_NEAR * 3), nearC = new Float32Array(N_NEAR * 3);
for (let i = 0; i < N_NEAR; i++) {
  nearPos[i * 3] = rand() * 6.283185; nearPos[i * 3 + 1] = R_LO + rand() * R_RANGE;      // angle, log-radius from the centre
  nearA[i * 3] = Math.pow(rand(), 2.4); nearA[i * 3 + 1] = 0.15 + 0.85 * rand(); nearA[i * 3 + 2] = rand() * 6.283;      // brightness, depth, twinkle
  const bv = rand();      // stellar B-V temperature tint (cool blue-white to warm amber)
  nearC[i * 3] = 0.74 + 0.26 * bv; nearC[i * 3 + 1] = 0.84 + 0.14 * (1.0 - Math.abs(bv - 0.5)); nearC[i * 3 + 2] = 1.0 - 0.36 * bv;
}
const nearGeo = new THREE.BufferGeometry();
nearGeo.setAttribute("position", new THREE.BufferAttribute(nearPos, 3));
nearGeo.setAttribute("a", new THREE.BufferAttribute(nearA, 3));
nearGeo.setAttribute("aTint", new THREE.BufferAttribute(nearC, 3));
const nearMat = layer(new THREE.ShaderMaterial({
  blending: THREE.AdditiveBlending, uniforms: { uT: { value: 0 }, uZoom: { value: 0 }, uStretch: { value: 0 }, uDim: { value: 1 } },
  vertexShader: `
    attribute vec3 a; attribute vec3 aTint; uniform float uT; uniform float uZoom; uniform float uStretch; uniform float uDim;
    varying float vB; varying float vStretch; varying vec2 vDir; varying vec3 vTint;
    ${PX}
    void main() {
      float lr = mod(position.y - uZoom * a.y * 0.55 - ${R_LO.toFixed(4)}, ${R_RANGE.toFixed(4)}) + ${R_LO.toFixed(4)};
      float r = exp(lr);
      vDir = vec2(cos(position.x), sin(position.x));
      vStretch = uStretch * a.y;
      vTint = aTint;
      vB = (0.25 + 0.95 * a.x * (0.75 + 0.25 * sin(uT * 2.0 + a.z))) * smoothstep(170.0, 560.0, r) * uDim;
      gl_Position = px(vec2(${AX}.0, ${AY}.0) + vDir * r);
      gl_PointSize = (2.0 + 9.0 * a.x) * (0.55 + 0.45 * smoothstep(60.0, 900.0, r)) * (1.0 + 2.5 * vStretch);
    }`,
  fragmentShader: STREAK,
}));
add(new THREE.Points(nearGeo, nearMat));

// the far star field: the same stars, at the same true distances from the last body, that the painter draws
const fieldGeo = new THREE.BufferGeometry();
fieldGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(M.field.flat()), 3));      // log10 km, angle, brightness
const fieldMat = layer(new THREE.ShaderMaterial({
  blending: THREE.AdditiveBlending, uniforms: { uLogP: { value: 0 }, uOrg: { value: new THREE.Vector2() }, uOn: { value: 0 }, uStretch: { value: 0 } },
  vertexShader: `
    uniform float uLogP; uniform vec2 uOrg; uniform float uOn; uniform float uStretch;
    varying float vB; varying float vStretch; varying vec2 vDir; varying vec3 vTint;
    ${PX}
    void main() {
      float r = pow(10.0, position.x + uLogP);            // pixels from the last body
      float a = clamp((r - 5.0) / 22.0, 0.0, 1.0) * clamp((1500.0 - r) / 400.0, 0.0, 1.0) * uOn;
      vDir = vec2(cos(position.y), sin(position.y));
      vStretch = uStretch;
      float bv = fract(position.z * 7.13 + position.y);
      vTint = mix(vec3(0.76, 0.88, 1.0), vec3(1.0, 0.86, 0.68), bv);
      vB = a * (0.3 + 0.7 * position.z);
      gl_Position = a > 0.002 ? px(uOrg + vDir * r) : vec4(2.0, 2.0, 2.0, 1.0);
      gl_PointSize = (2.5 + 6.0 * position.z) * (1.0 + 2.5 * vStretch);
    }`,
  fragmentShader: STREAK,
}));
add(new THREE.Points(fieldGeo, fieldMat));

const SPREAD_BY_KIND = { black_hole: 2.8, ringed: 2.35, pulsar: 2.0 };
const spreadFor = (kind) => SPREAD_BY_KIND[kind] || 1.65;
const QUAD_VERT = (spread) => `
  uniform vec2 uC; uniform float uR; uniform float uLoom; uniform vec2 uShake; varying vec2 vQ;
  ${PX}
  void main() {
    vQ = position.xy * ${spread.toFixed(2)};
    vec2 p = uC + vec2(vQ.x, -vQ.y) * uR;
    vec2 org = vec2(${AX}.0, ${AY}.0);
    p = org + (p - org) * uLoom + uShake;
    gl_Position = px(p);
  }`;
const NOISE = `
  float hash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  float vnoise(vec3 x) { vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
  float fbm(vec3 p) { float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++) { s += a * vnoise(p); p *= 2.03; a *= 0.5; } return s; }
  vec3 turn(vec3 v, float tilt, float spin) {            // from the camera's view to the body's own axes
    float c = cos(tilt), s = sin(tilt); v = vec3(c * v.x + s * v.y, -s * v.x + c * v.y, v.z);
    c = cos(spin); s = sin(spin); return vec3(c * v.x - s * v.z, v.y, s * v.x + c * v.z); }
  float lit(vec3 n) { return (0.30 + 0.78 * pow(max(dot(n, normalize(vec3(-0.55, 0.35, 0.76))), 0.0), 0.85)) * (0.55 + 0.45 * pow(max(n.z, 0.0), 0.45)); }`;
// how each kind of body looks: returns vec4(premultiplied_rgb, alpha) in object space vQ (radius 1.0 = body scale, SPREAD = 1.65)
const SURFACE = {
  // a NASA photo is one face of the body: laid on the sphere as seen from the camera, with light at the limb
  photo: `uniform sampler2D uMap; uniform float uFill;
    vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      vec3 c = texture2D(uMap, n.xy * (0.486 * uFill) + 0.5).rgb;
      float rim = pow(1.0 - n.z, 2.6);
      vec3 col = mix(c * (1.0 - 0.35 * rim) + uRim * rim * 0.6, uDot, 1.0 - smoothstep(2.5, 7.0, uR));
      float glow = r > 1.0 ? exp(-(r - 1.0) * 18.0) * smoothstep(1.65, 1.35, r) : 0.0;
      return vec4(col * inside + uRim * glow * haloBoost * (1.0 - inside), inside);
    }`,
  // an illustration: sheared jet streams curled around an oval anticyclone + multi-band turbulence (astrum-inspired)
  banded: `vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      vec3 p = turn(n, 0.054, 0.9 + uT * 0.16);
      float lat = asin(clamp(p.y, -1.0, 1.0)), lon = atan(p.z, p.x);
      vec2 jUv = vec2(lon / 3.14159, lat / 1.5708);
      vec2 eye = (jUv - vec2(-0.28, -0.356)) * vec2(4.55, 9.9);
      float dEye = length(eye), aCurl = 2.8 * exp(-0.71 * dEye * dEye);
      float cc = cos(aCurl), ss = sin(aCurl);
      vec2 curl = vec2(cc * eye.x - ss * eye.y, ss * eye.x + cc * eye.y);
      vec2 flow = curl / vec2(4.55, 9.9) + vec2(-0.28, -0.356);
      float broad = fbm(vec3(flow * vec2(3.0, 12.0), 1.7)) - 0.5;
      float detail = fbm(vec3(flow * vec2(8.0, 36.0) + broad * 1.4, 3.1)) - 0.5;
      float y = flow.y + 0.06 * broad + 0.03 * detail;
      float s = sin(y * 22.0) * 0.5 + 0.5, s2 = sin(y * 54.0 + 1.3 + broad * 4.0) * 0.5 + 0.5;
      vec3 c = mix(mix(uLight, uDark, 0.5), uLight, smoothstep(0.22, 0.78, s));
      c = mix(c, uDark * 0.85, 0.55 * smoothstep(0.55, 0.95, s2) * (1.0 - s));
      c = mix(c, mix(uLight, vec3(1.0), 0.45), 0.25 * smoothstep(0.8, 1.0, s)) * (0.92 + 0.24 * fbm(p * vec3(7.0, 26.0, 7.0)));
      float rStorm = dEye + detail * 0.14;
      c = mix(c, mix(uDark * 0.82, vec3(0.98, 0.58, 0.30), 0.45 + 0.25 * sin(rStorm * 16.0)), 0.82 * exp(-rStorm * rStorm * 1.15));
      vec3 bodyCol = c * lit(n) + uRim * pow(1.0 - n.z, 3.0) * (0.24 + 0.12 * uHigh);
      vec3 col = mix(bodyCol, uDot, 1.0 - smoothstep(2.5, 7.0, uR));
      float glow = r > 1.0 ? exp(-(r - 1.0) * 18.0) * smoothstep(1.65, 1.35, r) : 0.0;
      return vec4(col * inside + uRim * glow * haloBoost * (1.0 - inside), inside);
    }`,
  // an illustration: a mottled sphere that turns
  plain: `vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      vec3 p = turn(n, 0.12, 0.4 + uT * 0.12);
      float m = fbm(p * 3.2 + 1.7) * 0.65 + fbm(p * 11.0) * 0.35;
      vec3 bodyCol = mix(uDark, uLight, smoothstep(0.25, 0.75, m)) * lit(n) + uRim * pow(1.0 - n.z, 3.0) * 0.18;
      vec3 col = mix(bodyCol, uDot, 1.0 - smoothstep(2.5, 7.0, uR));
      float glow = r > 1.0 ? exp(-(r - 1.0) * 18.0) * smoothstep(1.65, 1.35, r) : 0.0;
      return vec4(col * inside + uRim * glow * haloBoost * (1.0 - inside), inside);
    }`,
  // Schwarzschild null-geodesic black hole raytracer + relativistic Doppler^3 accretion disk (explainer-video MIT)
  black_hole: `
    float bhSq(float x) { return x * x; }
    mat2 bhTurn(float a) { float s = sin(a), c = cos(a); return mat2(c, s, -s, c); }
    float bhHash(vec2 p) {
      vec3 v = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
      v += dot(v, v.yzx + 33.33);
      return fract((v.x + v.y) * v.z);
    }
    float bhNoise(vec2 p) {
      vec2 i = floor(p), f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(bhHash(i), bhHash(i + vec2(1.0, 0.0)), f.x),
                 mix(bhHash(i + vec2(0.0, 1.0)), bhHash(i + vec2(1.0, 1.0)), f.x), f.y);
    }
    vec2 bhSlope(vec2 s) { return vec2(s.y, 1.5 * s.x * s.x - s.x); }
    vec4 bhDisk(float invR, vec2 node, float angularMomentum, float yaw, float glare) {
      float rRs = 1.0 / max(0.001, invR);
      float edge = smoothstep(3.0, 3.28, rRs) * (1.0 - smoothstep(6.2, 10.6, rRs));
      if (edge <= 0.0) return vec4(0.0);
      float omega = 0.707107 * invR * sqrt(max(0.0, invR));
      float beta = angularMomentum * omega;
      float doppler = sqrt(max(1e-4, 1.0 - 0.5 / max(0.05, rRs - 1.0))) / max(0.18, 1.0 - clamp(beta, -0.78, 0.78));
      vec2 orbit = bhTurn(yaw - uT * omega * 3.8 + 2.0 * log(max(1.0, rRs))) * node;
      float z = log(max(1.0, rRs)) * 28.0;
      float warp = bhNoise(orbit * 3.0 + z * 0.34);
      float eddy = bhNoise(orbit * 5.0 - z * 0.49 + warp * 2.0);
      z += 1.22 * warp + 0.52 * eddy;
      float flow = bhNoise(orbit * 6.0 + z);
      float grain = bhNoise(orbit * 18.0 + z * 3.5);
      float ripple = 0.5 + 0.5 * sin(z * 3.2 + flow * 2.6 + grain + uMid * 1.4);
      float structure = 0.27 + 0.66 * flow + 0.34 * grain + 0.34 * ripple + 0.16 * bhNoise(orbit * 37.0 + z * 7.0);
      structure *= (0.82 + 0.46 * eddy) * (1.0 + 0.14 * uMid);
      float intensity = edge * pow(max(3.15 / rRs, 1e-4), 2.27) * pow(max(structure, 1e-4), 2.25);
      float shift = smoothstep(-0.31, 0.32, beta + 0.08 * glare);
      vec3 warm = mix(mix(vec3(0.76, 0.14, 0.18), uRim * 0.75, 0.20), vec3(1.34, 0.64, 0.18), smoothstep(0.06, 0.74, intensity));
      vec3 cool = mix(vec3(0.95, 0.48, 0.16), vec3(1.15, 0.94, 0.76), smoothstep(0.08, 0.78, intensity));
      cool = mix(cool, vec3(0.45, 0.78, 1.15), smoothstep(0.18, 0.55, shift) * 0.45);
      vec3 color = mix(warm, cool, shift);
      color = mix(color, vec3(1.0, 0.94, 0.84), 0.45 * exp(-bhSq((rRs - 3.32) * 2.6)));
      color += vec3(0.18, 0.22, 0.28) * smoothstep(0.65, 1.65, intensity);
      float emission = intensity * doppler * doppler * doppler;
      return vec4(color * emission * mix(1.65, 0.88, shift), edge * 0.94);
    }
    vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      float tiny = 1.0 - smoothstep(8.0, 18.0, uR);
      if (uR < 8.0) return vec4(uDot * inside, inside);
      float bhScale = 0.44;
      vec2 scr = vec2(q.x, -q.y) / bhScale;
      float roll = -0.24 + 0.045 * sin(uT * 0.23);
      vec2 bq = bhTurn(roll) * scr;
      float rho = max(1e-5, length(bq));
      vec2 axis = bq / rho;
      float pitch = -0.19 + 0.055 * sin(uT * 0.37);
      float yaw = uT * 0.16;
      float s = sin(pitch), c = cos(pitch);
      vec3 radial = vec3(0.0, s, c);
      vec3 tangent = vec3(axis.x, c * axis.y, -s * axis.y);
      float distanceRs = 11.2;
      float bc = 2.59807621;
      float u0 = 1.0 / distanceRs;
      float sinCrit = bc * u0 * sqrt(max(1e-5, 1.0 - u0));
      float tanView = rho * sinCrit / sqrt(max(1e-5, 1.0 - sinCrit * sinCrit));
      vec2 state = vec2(u0, u0 * sqrt(max(1e-5, 1.0 - u0)) / max(1e-5, tanView));
      float angMom = inversesqrt(max(1e-6, bhSq(state.y) + bhSq(u0) * (1.0 - u0)));
      float nodeAngle = atan(-s, tangent.y);
      if (nodeAngle < 0.0) nodeAngle += 3.14159265;
      vec3 crossing = radial * cos(nodeAngle) + tangent * sin(nodeAngle);
      vec2 node = crossing.xz;
      vec3 hits = vec3(0.0);
      int count = 0;
      float captured = 0.0;
      const float h = 0.14;
      float angle = 0.0;
      for (int i = 0; i < 72; ++i) {
        vec2 k1 = bhSlope(state);
        vec2 k2 = bhSlope(state + 0.5 * h * k1);
        vec2 k3 = bhSlope(state + 0.5 * h * k2);
        vec2 k4 = bhSlope(state + h * k3);
        vec2 nextState = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4);
        if (angle + h >= nodeAngle) {
          float f = (nodeAngle - angle) / h;
          float u = mix(state.x, nextState.x, f) - 0.5 * h * h * f * (1.0 - f) * k2.y;
          if (count == 0) hits.x = u;
          else if (count == 1) hits.y = u;
          else hits.z = u;
          count++;
          nodeAngle += 3.14159265;
          if (count == 3) break;
        }
        if (nextState.x >= 1.0) { captured = 1.0; break; }
        if (nextState.x <= 0.0) break;
        angle += h;
        state = nextState;
      }
      float glare = 0.28 + 0.45 * uSubHit + 0.35 * uBass + 0.15 * uVoiceEnergy;
      vec3 light = vec3(0.0);
      float trans = 1.0;
      float foreground = 1.0;
      for (int j = 0; j < 3; ++j) {
        if (j >= count) break;
        float hu = (j == 0) ? hits.x : ((j == 1) ? hits.y : hits.z);
        vec4 plasma = bhDisk(hu, node, angMom * c * axis.x, yaw, glare);
        light += trans * plasma.rgb;
        trans *= 1.0 - plasma.a;
        if (j == 0) foreground = trans;
        node = -node;
      }
      // Critical-curve optical halation photon ring + gravitational corona halo
      float d = abs(rho - 1.0);
      float rimScale = max(uR * bhScale, 14.0);
      vec3 tint = mix(vec3(1.0, 0.36, 0.09), vec3(0.55, 0.80, 1.0), smoothstep(-0.76, 0.72, axis.x) * 0.55);
      float rim = exp(-bhSq(d * rimScale / 2.2)) + 0.26 * exp(-d * rimScale * 0.088);
      light += mix(tint, vec3(1.0), 0.76) * rim * (1.38 + glare) * (0.08 + 0.92 * foreground);
      light += tint * (0.11 + 0.14 * glare) * exp(-d * 5.2) * (0.24 + 0.76 * foreground);
      float edgeFade = smoothstep(2.74, 1.95, r);
      vec3 rgb = (1.0 - exp(-light * 1.15)) * edgeFade;
      float lumA = clamp(max(max(rgb.r, rgb.g), rgb.b) * 1.65, 0.0, 1.0) * edgeFade;
      float alpha = max(captured * (1.0 - smoothstep(0.95, 1.05, rho)), lumA);
      vec3 finCol = mix(rgb, uDot * inside, tiny);
      float finA = mix(alpha, inside, tiny);
      return vec4(finCol, finA);
    }`,
  // superdense white-cyan pulsar core with rotating twin polar beams and sapphire magnetosphere
  pulsar: `vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      float tiny = 1.0 - smoothstep(2.5, 9.0, uR);
      float coreR = 0.45;
      float aa = 1.8 / max(uR, 1.0);
      float core = 1.0 - smoothstep(coreR - aa, coreR + aa, r);
      float atmo = exp(-pow(max(r - coreR * 0.92, 0.0) / 0.19, 2.0)) * (0.85 + 0.28 * uVoiceEnergy + 0.22 * uHigh);
      float theta = 0.48 + 0.22 * sin(uT * 2.8);
      vec2 bp = vec2(cos(theta) * q.x - sin(theta) * q.y, sin(theta) * q.x + cos(theta) * q.y);
      float coneW = 0.055 + 0.22 * abs(bp.y);
      float beam = exp(-pow(bp.x / coneW, 2.0)) * smoothstep(0.32, 0.48, abs(bp.y)) * exp(-max(abs(bp.y) - 0.50, 0.0) * 1.55) * smoothstep(1.95, 1.45, r);
      float coreTex = 0.82 + 0.18 * fbm(vec3(q * 6.0, uT * 1.6));
      vec3 coreCol = mix(vec3(0.45, 0.88, 1.0), vec3(0.95, 0.99, 1.0), coreTex) * core;
      vec3 beamCol = vec3(0.32, 0.84, 1.0) * (beam * 1.15 + atmo * 0.95) + vec3(0.85, 0.98, 1.0) * pow(beam, 2.0) * 0.6;
      vec3 rgb = coreCol + beamCol * (1.0 - core * 0.35);
      float a = clamp(max(core, max(beam * 0.95, atmo * 0.78)), 0.0, 1.0);
      vec3 finCol = mix(rgb, uDot * inside, tiny);
      float finA = mix(a, inside, tiny);
      return vec4(finCol, finA);
    }`,
  // convective burning star + solar corona
  star: `vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      float tiny = 1.0 - smoothstep(2.5, 9.0, uR);
      vec3 p = turn(n, 0.08, uT * 0.08);
      float g1 = fbm(p * 6.5 + vec3(0.0, uT * 0.15, 0.0));
      float g2 = fbm(p * 18.0 - vec3(uT * 0.2, 0.0, 0.0));
      float hot = smoothstep(0.35, 0.82, g1 * 0.7 + g2 * 0.3);
      vec3 bodyCol = mix(uDark, uLight, hot) * (0.75 + 0.35 * n.z) + uRim * pow(1.0 - n.z, 2.2) * (0.45 + 0.18 * uHigh);
      float corona = r > 0.98 ? exp(-(r - 0.98) * 5.2) * smoothstep(1.62, 1.25, r) * (0.65 + 0.22 * uVoiceEnergy + 0.18 * uHigh) : 0.0;
      vec3 rgb = mix(bodyCol * inside + uRim * corona * (1.0 - inside), uDot * inside, tiny);
      float a = mix(clamp(max(inside, corona * 0.85), 0.0, 1.0), inside, tiny);
      return vec4(rgb, a);
    }`,
  // C/B/A optical-depth Saturnian rings with Cassini + Encke divisions & mutual shadows (astrum-inspired)
  ringed: `float ringTau(float rr) {
      float a = 0.31 * smoothstep(0.74, 0.88, rr) + 0.68 * smoothstep(0.95, 0.98, rr);
      a *= 1.0 - smoothstep(1.42, 1.45, rr);
      a += 0.76 * smoothstep(1.52, 1.56, rr) * (1.0 - smoothstep(1.94, 1.98, rr));
      a *= 1.0 - 0.82 * exp(-pow((rr - 1.86) / 0.014, 2.0));
      return a * (0.94 + 0.05 * sin(88.0 * rr) + 0.03 * cos(210.0 * rr));
    }
    vec4 surface(vec2 q, vec3 n, float r, float inside, float haloBoost) {
      float tiny = 1.0 - smoothstep(2.5, 9.0, uR);
      float bodyR = 0.62;
      float aa = 1.8 / max(uR, 1.0);
      float bMask = 1.0 - smoothstep(bodyR - aa, bodyR + aa, r);
      vec2 qb = q / bodyR;
      vec3 nb = r < bodyR ? vec3(qb, sqrt(max(0.0, 1.0 - dot(qb, qb)))) : vec3(q / max(r, 1e-4), 0.0);
      vec3 pb = turn(nb, 0.08, 0.5 + uT * 0.12);
      float lat = asin(clamp(pb.y, -1.0, 1.0));
      float bands = 0.5 + 0.5 * sin(lat * 16.0 + 0.25 * fbm(pb * 8.0));
      float shadowOnBody = (r < bodyR) ? (1.0 - 0.45 * exp(-pow((lat + 0.12) / 0.14, 2.0)) * smoothstep(-0.3, 0.5, nb.x)) : 1.0;
      vec3 bCol = mix(uDark, uLight, smoothstep(0.25, 0.75, bands)) * lit(nb) * shadowOnBody + uRim * pow(1.0 - nb.z, 3.0) * 0.22;
      float ca = cos(-0.24), sa = sin(-0.24);
      vec2 rq = vec2(ca * q.x - sa * q.y, (sa * q.x + ca * q.y) * 3.1);
      float rr = length(rq);
      float tau = ringTau(rr);
      float rOcc = (rq.y > 0.0) ? (1.0 - bMask) : 1.0;
      float planetShadow = (rq.y > 0.0 && rq.x > 0.15) ? smoothstep(0.42, 0.68, abs(rq.x - 0.42)) : 1.0;
      float rAlpha = clamp(tau * rOcc * 0.92 * smoothstep(2.30, 2.02, r), 0.0, 1.0);
      vec3 rCol = mix(uDark * 0.85, mix(uLight, vec3(0.95, 0.90, 0.80), 0.35), tau) * (0.22 + 0.78 * planetShadow);
      vec3 rgb = (rq.y <= 0.0 && rAlpha > 0.01) ? mix(bCol * bMask, rCol, rAlpha) : (bCol * bMask + rCol * rAlpha * (1.0 - bMask));
      float a = clamp(max(bMask, rAlpha), 0.0, 1.0);
      vec3 finCol = mix(rgb, uDot * inside, tiny);
      float finA = mix(a, inside, tiny);
      return vec4(finCol, finA);
    }`,
};
const bodyMaterial = (b, tex) => premultiplied(new THREE.ShaderMaterial({
  uniforms: { uC: { value: new THREE.Vector2() }, uR: { value: 1 }, uA: { value: 1 }, uT: { value: 0 }, uHalo: { value: 0 },
              uLoom: { value: 1 }, uShake: { value: new THREE.Vector2() },
              uVoiceEnergy: { value: 0 }, uSubHit: { value: 0 }, uBass: { value: 0 }, uMid: { value: 0 }, uHigh: { value: 0 },
              uDot: { value: v3(b.dot) }, uRim: { value: v3(b.rim) }, uLight: { value: v3(b.light) }, uDark: { value: v3(b.dark) },
              uMap: { value: tex || null }, uFill: { value: b.fill } },
  vertexShader: QUAD_VERT(spreadFor(b.kind)),
  fragmentShader: `
    varying vec2 vQ; uniform float uR; uniform float uA; uniform float uT; uniform float uHalo;
    uniform float uVoiceEnergy; uniform float uSubHit; uniform float uBass; uniform float uMid; uniform float uHigh;
    uniform vec3 uDot; uniform vec3 uRim; uniform vec3 uLight; uniform vec3 uDark;
    ${NOISE}
    ${SURFACE[b.kind]}
    void main() {
      float r = length(vQ), aa = 1.5 / max(uR, 1.0);
      float inside = 1.0 - smoothstep(1.0 - aa, 1.0 + 0.3 * aa, r);
      vec3 n = r < 1.0 ? vec3(vQ, sqrt(1.0 - r * r)) : vec3(vQ / max(r, 1e-4), 0.0);
      float haloBoost = uHalo * (1.0 + 0.14 * uVoiceEnergy + 0.25 * uSubHit);
      vec4 res = surface(vQ, n, r, inside, haloBoost);
      gl_FragColor = res * uA; }`,
}));

let galaxy = null;
const bodies = {};
function build(tex) {
  if (M.galaxy) {
    galaxy = add(new THREE.Mesh(QUAD, premultiplied(new THREE.ShaderMaterial({
      uniforms: { uC: { value: new THREE.Vector2() }, uR: { value: 1 }, uA: { value: 0 },
                  uLoom: { value: 1 }, uShake: { value: new THREE.Vector2() }, uMap: { value: tex[M.galaxy.tex] } },
      vertexShader: QUAD_VERT(1.0),
      fragmentShader: `varying vec2 vQ; uniform sampler2D uMap; uniform float uA;
        void main() { vec4 t = texture2D(uMap, vQ * 0.5 + 0.5);
          vec3 c = t.rgb * t.a + vec3(1.0, 0.9, 0.75) * exp(-dot(vQ, vQ) * 60.0) * 0.30;      // the core glows
          gl_FragColor = vec4(c * uA, t.a * uA); }`,
    }))));
  }
  for (const b of M.bodies) bodies[b.id] = add(new THREE.Mesh(QUAD, bodyMaterial(b, b.tex ? tex[b.tex] : null)));
}

// ---- drawing steps: lines, ovals, boxes, dots and text, exactly as the state lists them -------------------------
const FONT = { big: '"Ladder Black"', label: '"Ladder Bold"' };
const SIL = {};                                   // silhouette name -> its loaded SVG image (meta.silhouettes)
const INSET = {};                                 // rung id -> its story picture (meta.insets)
const silCv = document.createElement("canvas"); silCv.width = W; silCv.height = H;
const silCtx = silCv.getContext("2d");
const rgba = (c) => `rgba(${c[0]},${c[1]},${c[2]},${(c[3] / 255).toFixed(4)})`;
function drawOps(ctx, ops, boxes = null, layerName = "") {
  for (const o of ops) {
    ctx.save();
    if (o.op === "text") {
      ctx.font = `${o.size}px ${FONT[o.font]}`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.globalAlpha = o.a / 255;
      if (boxes && o.a > 20) {
        const w = ctx.measureText(o.s).width;
        boxes.push({ text: o.s, layer: layerName, x0: o.xy[0] - w * 0.5, y0: o.xy[1] - o.size * 0.55, x1: o.xy[0] + w * 0.5, y1: o.xy[1] + o.size * 0.55 });
      }
      if (o.stroke) { ctx.lineJoin = "round"; ctx.lineWidth = o.stroke * 2; ctx.strokeStyle = "#000"; ctx.strokeText(o.s, o.xy[0], o.xy[1]); }
      if (o.glow) { ctx.shadowColor = `rgba(${o.rgb[0]},${Math.round(o.rgb[1] * 0.85)},${o.rgb[2]},${(0.35 + 0.6 * o.glow).toFixed(3)})`; ctx.shadowBlur = 16 + 56 * o.glow; }
      ctx.fillStyle = `rgb(${o.rgb[0]},${o.rgb[1]},${o.rgb[2]})`; ctx.fillText(o.s, o.xy[0], o.xy[1]);
    } else if (o.op === "oval") {
      const [x0, y0, x1, y1] = o.box, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, rx = (x1 - x0) / 2, ry = (y1 - y0) / 2;
      const glowOf = o.fill || o.line;
      if (o.glow) { ctx.shadowColor = `rgba(${glowOf[0]},${glowOf[1]},${glowOf[2]},${(glowOf[3] / 255 * 0.9).toFixed(3)})`; ctx.shadowBlur = 30 * o.glow; }
      if (o.fill) { ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, 0, 0, 6.283186); ctx.fillStyle = rgba(o.fill); ctx.fill(); }
      if (o.line && rx > o.w / 2 && ry > o.w / 2) { ctx.beginPath(); ctx.ellipse(cx, cy, rx - o.w / 2, ry - o.w / 2, 0, 0, 6.283186); ctx.lineWidth = o.w; ctx.strokeStyle = rgba(o.line); ctx.stroke(); }
    } else if (o.op === "line") {
      if (o.glow) { ctx.shadowColor = rgba(o.rgba); ctx.shadowBlur = 22 * o.glow; }
      ctx.beginPath(); ctx.moveTo(o.xy[0], o.xy[1]); ctx.lineTo(o.xy[2], o.xy[3]); ctx.lineWidth = o.w; ctx.strokeStyle = rgba(o.rgba); ctx.stroke();
    } else if (o.op === "rrect") {
      const [x0, y0, x1, y1] = o.box;
      if (o.glow) { ctx.shadowColor = `rgba(${o.fill[0]},${o.fill[1]},${o.fill[2]},${(o.fill[3] / 255 * 0.9).toFixed(3)})`; ctx.shadowBlur = 34 * o.glow; }
      if (o.fill) { ctx.beginPath(); ctx.roundRect(x0, y0, x1 - x0, y1 - y0, o.r); ctx.fillStyle = rgba(o.fill); ctx.fill(); }
      if (o.line) { const h = o.w / 2; ctx.shadowBlur = 0; ctx.beginPath(); ctx.roundRect(x0 + h, y0 + h, x1 - x0 - o.w, y1 - y0 - o.w, Math.max(0, o.r - h)); ctx.lineWidth = o.w; ctx.strokeStyle = rgba(o.line); ctx.stroke(); }
    } else if (o.op === "dots") {
      ctx.beginPath();
      for (let i = 0; i < o.n; i++) { const x = o.xy[0] + M.fill_pts[i][0] * o.r, y = o.xy[1] + M.fill_pts[i][1] * o.r; ctx.moveTo(x + 3.0, y); ctx.arc(x, y, 3.0, 0, 6.283186); }
      ctx.lineWidth = 2.2; ctx.strokeStyle = "rgba(0,0,0,0.75)"; ctx.stroke();
      ctx.fillStyle = rgba(o.rgba); ctx.fill();
    } else if (o.op === "map" && o.pts) {  // a real galaxy map (Mpc from us at o.c), drawn nearest first up to o.n
      const P = M.maps[o.pts];
      if (!P) throw new Error("galaxy map not in meta: " + o.pts);
      for (let i = 0; i < o.n; i++) {
        const [mx, my, onWall] = P[i], x = o.c[0] + mx * o.ppm, y = o.c[1] + my * o.ppm;
        if (x < -4 || x > W + 4 || y < -4 || y > H + 4) continue;
        const lit = onWall ? (o.lit || 0) : 0;
        ctx.fillStyle = lit > 0 ? `rgb(${Math.round(200 + 55 * lit)},${Math.round(225 - 15 * lit)},${Math.round(255 - 175 * lit)})` : "rgb(200,225,255)";
        ctx.globalAlpha = (o.a / 255) * Math.min(1, 0.7 + 0.3 * lit); ctx.beginPath(); ctx.arc(x, y, 2.6 + 0.6 * lit, 0, 6.283186); ctx.fill();
      }
    } else if (o.op === "map") {          // a structure's story (ladder v2): galaxies as dots, the wall is where they crowd
      const n = Math.round(M.map_pts.length * o.shown), L = o.len;
      for (let i = 0; i < n; i++) {
        const [u, v, b, onWall] = M.map_pts[i], x = o.c[0] + u * L, y = o.c[1] + v * L;
        if ((onWall && !o.wall) || x < -4 || x > W + 4 || y < -4 || y > H + 4) continue;
        const lit = onWall ? (o.lit || 0) : 0;      // the wall's galaxies turn gold and grow as the voice names the wall
        ctx.fillStyle = lit > 0 ? `rgb(${Math.round(200 + 55 * lit)},${Math.round(225 - 15 * lit)},${Math.round(255 - 175 * lit)})` : "rgb(200,225,255)";
        ctx.globalAlpha = (o.a / 255) * Math.min(1, 0.45 + 0.55 * b + 0.4 * lit); ctx.beginPath(); ctx.arc(x, y, 3.2 + 2.6 * b + 2.4 * lit, 0, 6.283186); ctx.fill();
      }
    } else if (o.op === "img") {          // a giant's story picture (ladder v2 inset): fitted whole in its box, framed
      const [x0, y0, x1, y1] = o.box, img = INSET[o.name];
      if (!img) throw new Error("inset not loaded: " + o.name);
      const k = Math.min((x1 - x0) / img.naturalWidth, (y1 - y0) / img.naturalHeight);
      const w = img.naturalWidth * k, h = img.naturalHeight * k, x = (x0 + x1 - w) / 2, y = (y0 + y1 - h) / 2;
      ctx.globalAlpha = o.a / 255; ctx.fillStyle = "#000"; ctx.fillRect(x - 6, y - 6, w + 12, h + 12);
      ctx.drawImage(img, x, y, w, h); ctx.lineWidth = 3; ctx.strokeStyle = "rgba(255,255,255,0.85)"; ctx.strokeRect(x - 1.5, y - 1.5, w + 3, h + 3);
    } else if (o.op === "sil") {          // a silhouette (ladder v2): its SVG drawn into the box, tinted one colour
      const [x0, y0, x1, y1] = o.box, img = SIL[o.name];
      if (!img) throw new Error("silhouette not loaded: " + o.name);
      silCtx.clearRect(0, 0, W, H); silCtx.globalCompositeOperation = "source-over";
      silCtx.drawImage(img, x0, y0, x1 - x0, y1 - y0);
      silCtx.globalCompositeOperation = "source-in"; silCtx.fillStyle = rgba(o.rgba); silCtx.fillRect(0, 0, W, H);
      ctx.drawImage(silCv, 0, 0);
    } else throw new Error("unknown drawing step " + o.op);
    ctx.restore();
  }
}

const $ = (id) => document.getElementById(id);
const marks = $("marks").getContext("2d"), hud = $("hud").getContext("2d");
const pic = $("pic"), flashEl = $("flash"), whiteEl = $("white");

let lastTextBoxes = [];
window.__LADDER_READCHECK__ = () => lastTextBoxes;

function renderAt(time) {
  const fi = Math.max(0, Math.min(FR.length - 1, Math.floor(time * FPS + 1e-3)));
  const st = FR[fi];
  const lw = Math.log10(st.view[0]);
  const [dx, dy] = st.shake;
  const loom = st.fx.ring ? 0.025 * st.fx.ring.a : 0;
  const sc = 1 + (dx || dy ? 2 * Math.max(Math.abs(dx), Math.abs(dy)) / W : 0) + loom;
  const env = M.audio_env || {};
  const vEnergy = env.voice_energy && env.voice_energy[fi] ? env.voice_energy[fi] : 0;
  const subHit = env.sub_hit && env.sub_hit[fi] ? env.sub_hit[fi] : 0;
  const vBass = env.bass && env.bass[fi] ? env.bass[fi] : 0;
  const vMid = env.mid && env.mid[fi] ? env.mid[fi] : 0;
  const vHigh = env.high && env.high[fi] ? env.high[fi] : 0;

  nearMat.uniforms.uT.value = st.t; nearMat.uniforms.uDim.value = st.sky.dim / 0.67;
  nearMat.uniforms.uZoom.value = lw - M.lw0; nearMat.uniforms.uStretch.value = Math.min(1.6, st.fx.speed * 0.9);
  fieldMat.uniforms.uLogP.value = Math.log10(W) - lw; fieldMat.uniforms.uOrg.value.set(st.org[0], st.org[1]);
  fieldMat.uniforms.uOn.value = st.sky.field; fieldMat.uniforms.uStretch.value = Math.min(1.6, st.fx.speed * 0.9);
  if (galaxy) {
    galaxy.visible = !!st.galaxy;
    if (st.galaxy) {
      const u = galaxy.material.uniforms;
      u.uC.value.set(st.galaxy.xy[0], st.galaxy.xy[1]); u.uR.value = st.galaxy.d / 2; u.uA.value = st.galaxy.a;
      u.uLoom.value = sc; u.uShake.value.set(dx, dy);
    }
  }
  for (const id in bodies) bodies[id].visible = false;
  for (const b of st.bodies) {
    const m = bodies[b.id], r = Math.max(b.d / 2, 1.6), reach = r * spreadFor(M.byId[b.id].kind) * sc;
    if (b.a <= 0.01 || b.xy[0] + reach < 0 || b.xy[0] - reach > W || b.xy[1] + reach < 0 || b.xy[1] - reach > H) continue;
    const u = m.material.uniforms;
    m.visible = true; u.uC.value.set(b.xy[0], b.xy[1]); u.uR.value = r; u.uA.value = b.a; u.uT.value = st.t;
    u.uLoom.value = sc; u.uShake.value.set(dx, dy); u.uVoiceEnergy.value = vEnergy; u.uSubHit.value = subHit;
    u.uBass.value = vBass; u.uMid.value = vMid; u.uHigh.value = vHigh;
    u.uHalo.value = M.byId[b.id].halo * smooth(b.d, 6, 60);
  }
  renderer.render(scene, cam);

  // what the state draws under the bodies is hidden where a body stands; then the hit's ring of light; then the rest
  const boxes = [];
  marks.clearRect(0, 0, W, H);
  marks.save();
  if (dx || dy || sc !== 1) {
    marks.translate(AX + dx, AY + dy);
    marks.scale(sc, sc);
    marks.translate(-AX, -AY);
  }
  drawOps(marks, st.under);
  marks.save(); marks.globalCompositeOperation = "destination-out";
  for (const b of st.bodies) if (b.a > 0.01 && b.d < 6000) {
    const maskR = M.byId[b.id].kind === "black_hole" ? Math.max(b.d / 2 * 0.44, 1.6) : Math.max(b.d / 2, 1.6);
    marks.globalAlpha = b.a; marks.beginPath(); marks.arc(b.xy[0], b.xy[1], maskR, 0, 6.283186); marks.fill();
  }
  marks.restore();
  if (st.fx.ring) {
    const g = st.fx.ring;
    marks.save(); marks.globalAlpha = g.a; marks.lineWidth = 6; marks.strokeStyle = "rgba(255,214,90,0.9)";
    marks.shadowColor = "rgba(255,190,60,0.9)"; marks.shadowBlur = 40;
    marks.beginPath(); marks.arc(g.xy[0], g.xy[1], g.d / 2, 0, 6.283186); marks.stroke();
    // Dorsal-stream inner concentric expansion halo on dark space
    marks.globalAlpha = g.a * 0.75; marks.lineWidth = 3; marks.strokeStyle = "rgba(0,229,255,0.65)";
    marks.shadowColor = "rgba(0,229,255,0.6)"; marks.shadowBlur = 18;
    marks.beginPath(); marks.arc(g.xy[0], g.xy[1], (g.d / 2) * 0.78, 0, 6.283186); marks.stroke();
    marks.restore();
  }
  drawOps(marks, st.over, boxes, "over");
  marks.restore();

  pic.style.transformOrigin = `${AX}px ${AY}px`;
  flashEl.style.opacity = st.flash ? (st.flash * 0.65).toFixed(3) : 0;
  hud.clearRect(0, 0, W, H);
  drawOps(hud, st.hud, boxes, "hud");
  lastTextBoxes = boxes;
  whiteEl.style.opacity = st.white;
}

// heavy setup (pictures, fonts, shader compiles) is announced, so the renderer waits for it before the first frame
M.byId = Object.fromEntries(M.bodies.map((b) => [b.id, b]));
const files = [...new Set([...M.bodies.map((b) => b.tex), M.galaxy && M.galaxy.tex].filter(Boolean))];
const loader = new THREE.TextureLoader();
window.__hf = window.__hf || {};
window.__hf.buildReady = window.__hf.buildReady || {};
let ready = false;
window.__hf.buildReady["ladder"] = Promise.all([
  Promise.all(files.map((f) => loader.loadAsync(f).then((t) => { t.colorSpace = THREE.NoColorSpace; t.anisotropy = 8; return [f, t]; }))),
  document.fonts.load('40px "Ladder Black"'), document.fonts.load('40px "Ladder Bold"'),
  Promise.all(Object.entries(M.silhouettes || {}).map(([name, f]) => new Promise((ok, bad) => {
    const im = new Image(); im.onload = () => { SIL[name] = im; ok(); };
    im.onerror = () => bad(new Error("silhouette failed to load: " + f)); im.src = f;
  }))),
  Promise.all(Object.entries(M.insets || {}).map(([id, f]) => new Promise((ok, bad) => {
    const im = new Image(); im.onload = () => { INSET[id] = im; ok(); };
    im.onerror = () => bad(new Error("inset failed to load: " + f)); im.src = f;
  }))),
]).then(async ([loaded, fBig, fLbl]) => {
  if (!fBig.length || !fLbl.length) throw new Error("ladder fonts failed to load");
  build(Object.fromEntries(loaded));
  await renderer.compileAsync(scene, cam);
  ready = true;
  renderAt(0);
  // the film's clock: one paused timeline as long as the film, registered last (the renderer waits for it)
  const tl = gsap.timeline({ paused: true });
  tl.to({}, { duration: FR.length / FPS, ease: "none" }, 0);
  window.__timelines = window.__timelines || {};
  window.__timelines["root"] = tl;
});
window.addEventListener("hf-seek", (e) => { if (ready) renderAt(e.detail.time); });
