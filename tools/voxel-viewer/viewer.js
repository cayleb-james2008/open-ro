// three.js preview/grading viewer for open-ro model.vox.json files.
// One BufferGeometry, one draw call: a quad per exposed voxel face, vertex colours =
// palette * Blender FACE_TONE * classic per-vertex voxel AO (mirrors voxel_forge.atlas_mesh:
// _corner_ao + AO_LEVELS). Glow voxels (voxel[10]) get the raw palette colour.
// Model axes: x right, y back (front is -y), z up. Three axes: X=x, Y=z, Z=-y,
// so the model's front faces +Z and a camera at +Z sees the front view, matching
// voxel_forge cmd_render (yaw 0 front, 90 side with the front to picture-left, 180 back).
import * as THREE from 'three';

const FACE_TONE = { pz: 1.04, nz: 0.80, px: 0.96, nx: 0.96, py: 0.98, ny: 1.0 };
const AO_LEVELS = [1.0, 0.92, 0.85, 0.78];
const AXES = { px: [0, 1], nx: [0, -1], py: [1, 1], ny: [1, -1], pz: [2, 1], nz: [2, -1] };
const OFF = { px: [1, 0, 0], nx: [-1, 0, 0], py: [0, 1, 0], ny: [0, -1, 0], pz: [0, 0, 1], nz: [0, 0, -1] };
const DIR3 = { px: [1, 0, 0], nx: [-1, 0, 0], py: [0, 0, -1], ny: [0, 0, 1], pz: [0, 1, 0], nz: [0, -1, 0] };

const params = new URLSearchParams(location.search);
const SIZE = Math.max(64, parseInt(params.get('size') || '480', 10) || 480);
const _mp = params.get('model');
const modelURL = !_mp ? '/model.json'
  : (_mp.startsWith('/model.json') || /^https?:/.test(_mp)) ? _mp
  : '/model.json?path=' + encodeURIComponent(_mp);
const infoEl = document.getElementById('info');
const errEl = document.getElementById('err');

function fail(msg) {
  errEl.style.display = 'block';
  errEl.textContent = msg;
  console.error(msg);
}

// ---- geometry -------------------------------------------------------------
function buildGeometry(model) {
  const W = model.size[0], D = model.size[1], H = model.size[2];
  const pal = model.palette;
  const faceOrder = model.faces || ['px', 'nx', 'py', 'ny', 'pz', 'nz'];
  const occ = new Set();
  const key = (x, y, z) => (x * 512 + y) * 512 + z;
  for (const v of model.voxels) occ.add(key(v[0], v[1], v[2]));
  const solid = (x, y, z) => occ.has(key(x, y, z));

  // _corner_ao from voxel_forge.py, for voxel p, direction d: levels at the
  // (u0,v0),(u1,v0),(u0,v1),(u1,v1) corners of the face.
  function cornerAO(p, d) {
    const ax = AXES[d][0], s = AXES[d][1];
    const b = (ax + 1) % 3, c = (ax + 2) % 3;
    const k = p[ax] + s, u = p[b], v = p[c];
    const at = (du, dv) => {
      const q = [0, 0, 0];
      q[ax] = k; q[b] = u + du; q[c] = v + dv;
      return solid(q[0], q[1], q[2]);
    };
    const out = [];
    for (const dv of [-1, 1]) for (const du of [-1, 1]) {
      const s1 = at(du, 0), s2 = at(0, dv), cr = at(du, dv);
      out.push((s1 && s2) ? 3 : (s1 ? 1 : 0) + (s2 ? 1 : 0) + (cr ? 1 : 0));
    }
    return out; // [(u0,v0),(u1,v0),(u0,v1),(u1,v1)]
  }

  const pos = [], col = [], nor = [];
  let faceCount = 0;
  const to3 = (m) => [m[0] - W / 2, m[2] - H / 2, -m[1] + D / 2];

  for (const v of model.voxels) {
    const p = [v[0], v[1], v[2]];
    const glow = v.length > 10 && !!v[10];
    for (let di = 0; di < faceOrder.length; di++) {
      const d = faceOrder[di];
      const o = OFF[d];
      if (solid(p[0] + o[0], p[1] + o[1], p[2] + o[2])) continue; // interior face: skip (any part)
      const ci = v[4 + di];
      const rgb = pal[ci];
      if (!rgb) continue;
      const ax = AXES[d][0], s = AXES[d][1];
      const b = (ax + 1) % 3, c = (ax + 2) % 3;
      const plane = p[ax] + (s > 0 ? 1 : 0);
      const u = p[b], w = p[c];
      // corners in (u,w) order: (u0,w0),(u1,w0),(u1,w1),(u0,w1)
      const corners = [];
      for (const [uu, ww] of [[u, w], [u + 1, w], [u + 1, w + 1], [u, w + 1]]) {
        const m = [0, 0, 0];
        m[ax] = plane; m[b] = uu; m[c] = ww;
        corners.push(to3(m));
      }
      // AO per corner, aligned with the corner list above (see cornerAO order)
      const ao = cornerAO(p, d);
      const aoByCorner = [AO_LEVELS[ao[0]], AO_LEVELS[ao[1]], AO_LEVELS[ao[3]], AO_LEVELS[ao[2]]];
      let cols = aoByCorner.map((f) => {
        if (glow) return [rgb[0] / 255, rgb[1] / 255, rgb[2] / 255];
        const k = FACE_TONE[d] * f;
        return [Math.min(1, rgb[0] / 255 * k), Math.min(1, rgb[1] / 255 * k), Math.min(1, rgb[2] / 255 * k)];
      });
      // winding: ensure the normal points along the face direction; flip the
      // corner list and its colours together so AO stays with its corner
      const e1 = sub(corners[1], corners[0]), e2 = sub(corners[3], corners[0]);
      const n = cross(e1, e2);
      const dn = DIR3[d];
      let travelledAO = aoByCorner.slice();
      if (n[0] * dn[0] + n[1] * dn[1] + n[2] * dn[2] < 0) {
        corners.reverse(); cols.reverse(); travelledAO.reverse();
      }
      // diagonal flip for AO interpolation (classic voxel-AO quad flip)
      const a = travelledAO;
      const tris = (a[0] + a[2] >= a[1] + a[3]) ? [0, 1, 2, 0, 2, 3] : [1, 2, 3, 1, 3, 0];
      for (const i of tris) {
        pos.push(corners[i][0], corners[i][1], corners[i][2]);
        col.push(cols[i][0], cols[i][1], cols[i][2]);
        nor.push(dn[0], dn[1], dn[2]);
      }
      faceCount++;
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.userData = { faceCount: faceCount, W: W, D: D, H: H };
  return g;
}
function sub(a, b2) { return [a[0] - b2[0], a[1] - b2[1], a[2] - b2[2]]; }
function cross(a, b2) { return [a[1] * b2[2] - a[2] * b2[1], a[2] * b2[0] - a[0] * b2[2], a[0] * b2[1] - a[1] * b2[0]]; }

// ---- scene ----------------------------------------------------------------
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
// Colours are baked in display space: palette byte/255 x FACE_TONE x AO,
// written straight to the framebuffer (LinearSRGB output = no conversion),
// so front faces show the sheet's own palette colours exactly -- the same
// values the reference sheet views are made from. (Blender additionally
// lights these with a sun + world; see README for the measured difference.)
renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
// Background matches the Blender renders' corner pixel (228,230,232).
renderer.setClearColor(new THREE.Color(228 / 255, 230 / 255, 233 / 255), 1);
document.getElementById('app').appendChild(renderer.domElement);

const scene = new THREE.Scene();
const orthoCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 20000);
const perspCam = new THREE.PerspectiveCamera(70, 1, 0.1, 20000);
let mesh = null;
let modelInfo = null;

// view state: mode 'ortho'|'persp'|'sheet', yaw/pitch in degrees (Blender convention)
const state = { view: params.get('view') || 'front', mode: 'ortho', yaw: 0, pitch: 0, distVox: 0, fov: 70, extentScale: 1, animate: false };

function studsToVox(studs) { return modelInfo ? studs * modelInfo.H / 6 : studs; } // 6-stud character

function applyView(name, opts) {
  opts = opts || {};
  state.view = name;
  state.extentScale = 1;
  const angle = ('angle' in opts) ? opts.angle : (params.get('angle') !== null && name === 'turntable' ? parseFloat(params.get('angle')) : null);
  state.animate = false;
  switch (name) {
    case 'front': state.mode = 'ortho'; state.yaw = 0; state.pitch = 0; break;
    case 'side': state.mode = 'ortho'; state.yaw = 90; state.pitch = 0; break;
    case 'back': state.mode = 'ortho'; state.yaw = 180; state.pitch = 0; break;
    case 'iso': state.mode = 'ortho'; state.yaw = 35; state.pitch = 15; break;
    case 'turntable':
      state.mode = 'ortho'; state.pitch = 12;
      state.yaw = (angle !== null && !isNaN(angle)) ? angle : 0;
      state.animate = (angle === null && !params.has('still'));
      break;
    case 'game': case 'game20':
      state.mode = 'persp'; state.yaw = 25; state.pitch = 10; state.fov = 70; state.distVox = studsToVox(20); break;
    case 'scope': case 'game60':
      state.mode = 'persp'; state.yaw = 25; state.pitch = 10; state.fov = 26.3; state.distVox = studsToVox(60); break;
    case 'phone':
      state.mode = 'persp'; state.yaw = 25; state.pitch = 10; state.fov = 70; state.distVox = studsToVox(20); break;
    case 'sheet': state.mode = 'sheet'; break;
    default:
      state.mode = 'ortho'; state.yaw = parseFloat(name) || 0; state.pitch = 0; break;
  }
  if (opts.yaw !== undefined) state.yaw = opts.yaw;
  if (opts.pitch !== undefined) state.pitch = opts.pitch;
  resize();
  draw();
  document.querySelectorAll('#bar button').forEach((b) => b.classList.toggle('on', b.dataset.view === name));
}

function placeCamera(cam, yawDeg, pitchDeg, dist, aspect) {
  const yaw = yawDeg * Math.PI / 180, pitch = pitchDeg * Math.PI / 180;
  // Blender shoot(): offset (sin yaw x cos pitch, -cos yaw x cos pitch, sin pitch) in
  // model axes; converted to three (X=x, Y=z, Z=-y).
  cam.position.set(dist * Math.sin(yaw) * Math.cos(pitch), dist * Math.sin(pitch), dist * Math.cos(yaw) * Math.cos(pitch));
  cam.up.set(0, 1, 0);
  cam.lookAt(0, 0, 0);
  if (cam.isOrthographicCamera) {
    const halfH = modelInfo.H * 1.25 / 2 * state.extentScale;
    cam.left = -halfH * aspect; cam.right = halfH * aspect;
    cam.top = halfH; cam.bottom = -halfH;
    cam.near = 0.1; cam.far = dist * 4 + modelInfo.H * 4;
    cam.updateProjectionMatrix();
  } else {
    cam.fov = state.fov; cam.aspect = aspect;
    cam.near = Math.max(0.1, dist / 100); cam.far = dist * 6 + modelInfo.H * 4;
    cam.updateProjectionMatrix();
  }
  return cam;
}

function canvasSize() {
  if (state.view === 'sheet') return [SIZE * 3, SIZE];
  if (state.view === 'phone') return [window.innerWidth, window.innerHeight];
  return [SIZE, SIZE];
}

function resize() {
  if (!modelInfo) return;
  const s = canvasSize();
  renderer.setSize(s[0], s[1], false);
  renderer.domElement.style.width = '100vw';
  renderer.domElement.style.height = '100vh';
  renderer.domElement.style.objectFit = 'contain';
}

function draw() {
  if (!mesh || !modelInfo) return;
  const s = canvasSize();
  renderer.setScissorTest(false);
  renderer.setViewport(0, 0, s[0], s[1]);
  if (state.mode === 'sheet') {
    renderer.setScissorTest(true);
    const views = [[0, 0], [1, 90], [2, 180]]; // x-index, yaw: front, side, back
    for (const v of views) {
      renderer.setViewport(v[0] * SIZE, 0, SIZE, SIZE);
      renderer.setScissor(v[0] * SIZE, 0, SIZE, SIZE);
      placeCamera(orthoCam, v[1], 0, modelInfo.H * 4, 1);
      renderer.render(scene, orthoCam);
    }
    renderer.setScissorTest(false);
  } else if (state.mode === 'persp') {
    placeCamera(perspCam, state.yaw, state.pitch, state.distVox, s[0] / s[1]);
    renderer.render(scene, perspCam);
  } else {
    placeCamera(orthoCam, state.yaw, state.pitch, modelInfo.H * 4, s[0] / s[1]);
    renderer.render(scene, orthoCam);
  }
  const calls = renderer.info.render.calls;
  const tris = renderer.info.render.triangles;
  infoEl.textContent = modelInfo.label + '  ' + modelInfo.W + 'x' + modelInfo.D + 'x' + modelInfo.H +
    ' voxels=' + modelInfo.voxels + ' faces=' + modelInfo.faces + ' tris=' + tris + ' calls=' + calls + ' view=' + state.view;
  window.__voxInfo = { label: modelInfo.label, calls: calls, triangles: tris, faces: modelInfo.faces, voxels: modelInfo.voxels, view: state.view };
}

// ---- interaction ----------------------------------------------------------
let lastT = performance.now();
function loop(now) {
  requestAnimationFrame(loop);
  const dt = Math.min(100, now - lastT); lastT = now;
  if (state.animate && state.mode === 'ortho') { state.yaw = (state.yaw + dt * 0.03) % 360; draw(); }
}
requestAnimationFrame(loop);

let drag = null;
renderer.domElement.addEventListener('pointerdown', (e) => { drag = [e.clientX, e.clientY]; state.animate = false; });
window.addEventListener('pointermove', (e) => {
  if (!drag) return;
  const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
  drag = [e.clientX, e.clientY];
  if (state.mode === 'sheet') return;
  state.yaw += dx * 0.3;
  state.pitch = Math.max(-85, Math.min(85, state.pitch + dy * 0.3));
  draw();
});
window.addEventListener('pointerup', () => { drag = null; });
renderer.domElement.addEventListener('wheel', (e) => {
  e.preventDefault();
  if (state.mode === 'sheet') return;
  if (state.mode === 'persp') state.distVox = Math.max(modelInfo.H * 0.5, state.distVox * (e.deltaY > 0 ? 1.15 : 0.87));
  else state.extentScale = Math.max(0.15, Math.min(4, state.extentScale * (e.deltaY > 0 ? 1.15 : 0.87)));
  draw();
}, { passive: false });
window.addEventListener('resize', () => { if (state.view === 'phone') { resize(); draw(); } });

const bar = document.getElementById('bar');
for (const name of ['front', 'side', 'back', 'turntable', 'game', 'scope', 'phone', 'sheet']) {
  const b = document.createElement('button');
  b.textContent = name; b.dataset.view = name;
  b.addEventListener('click', () => {
    const u = new URL(location.href);
    u.searchParams.set('view', name); u.searchParams.delete('angle');
    history.replaceState(null, '', u);
    applyView(name, { angle: null });
  });
  bar.appendChild(b);
}

// ---- load -----------------------------------------------------------------
window.__voxReadyAt = null;
window.__vox = {
  ready: null,
  setView: (name, opts) => { applyView(name, opts || {}); return window.__voxInfo; },
  draw: draw,
  canvasPNG: () => renderer.domElement.toDataURL('image/png'),
  info: () => window.__voxInfo || null,
};
window.__vox.ready = (async () => {
  const t0 = performance.now();
  const resp = await fetch(modelURL);
  if (!resp.ok) throw new Error('model fetch failed: HTTP ' + resp.status + ' ' + modelURL);
  const model = await resp.json();
  const tFetch = performance.now();
  const geo = buildGeometry(model);
  const mat = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.FrontSide });
  mesh = new THREE.Mesh(geo, mat);
  scene.add(mesh);
  modelInfo = {
    label: modelURL.split('/').pop(), W: geo.userData.W, D: geo.userData.D, H: geo.userData.H,
    voxels: model.voxels.length, faces: geo.userData.faceCount,
  };
  applyView(state.view, {});
  window.__voxReadyAt = performance.now();
  window.__voxLoadMs = { fetchMs: tFetch - t0, buildMs: window.__voxReadyAt - tFetch, totalMs: window.__voxReadyAt - t0 };
  console.log('VOX_READY ' + JSON.stringify(window.__voxLoadMs) + ' ' + JSON.stringify(window.__voxInfo));
  return window.__voxInfo;
})().catch((e) => { fail('voxel-viewer: ' + e.message + ' (serve this folder, e.g. npm run serve -- --model /path/to/model.vox.json)'); throw e; });