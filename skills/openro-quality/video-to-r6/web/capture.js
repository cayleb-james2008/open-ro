// Built-in video motion capture with MediaPipe Pose Landmarker (runs fully in the browser).
const MP_VER = "0.10.14";
const MP_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MP_VER}`;
const MODELS = {
  lite: "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
  full: "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task",
  heavy: "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task",
};
const BONES = [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24], [23, 25], [25, 27], [24, 26], [26, 28], [27, 31], [28, 32], [7, 8], [0, 7], [0, 8]];

let vision = null; const cache = {};
async function getLandmarker(kind) {
  if (cache[kind]) return cache[kind];
  if (!vision) vision = await import(`${MP_URL}/vision_bundle.mjs`);
  const fileset = await vision.FilesetResolver.forVisionTasks(`${MP_URL}/wasm`);
  const make = (delegate) => vision.PoseLandmarker.createFromOptions(fileset, {
    baseOptions: { modelAssetPath: MODELS[kind], delegate }, runningMode: "VIDEO", numPoses: 1,
    minPoseDetectionConfidence: 0.5, minPosePresenceConfidence: 0.5, minTrackingConfidence: 0.5,
  });
  try { cache[kind] = await make("GPU"); } catch (e) { console.warn("GPU delegate failed, using CPU", e); cache[kind] = await make("CPU"); }
  return cache[kind];
}

function seek(video, t) {
  return new Promise((res) => {
    const done = () => { video.removeEventListener("seeked", done); res(); };
    video.addEventListener("seeked", done);
    video.currentTime = t;
  });
}

/**
 * Analyse a video file. Returns {frames:[{world,image,aspect}|null], fps, duration, url}.
 * onProgress(fraction, frameIndex, total), preview canvas for live skeleton overlay, signal {cancelled}.
 */
let lastTs = 0; // MediaPipe VIDEO mode needs strictly increasing timestamps across ALL videos analysed in this page

export async function captureVideo(file, { model = "full", fps = 30, start = 0, end = null, url = null, onProgress, canvas, signal = {} } = {}) {
  url = url || URL.createObjectURL(file);
  const video = document.createElement("video");
  video.muted = true; video.playsInline = true; video.preload = "auto"; video.src = url;
  await new Promise((res, rej) => { video.onloadeddata = res; video.onerror = () => rej(new Error("This video format can't be decoded by the browser. Try MP4 (H.264) or WebM.")); });
  const fullDuration = video.duration;
  if (!isFinite(fullDuration) || fullDuration <= 0) throw new Error("Could not read the video length.");
  start = Math.max(0, Math.min(fullDuration - 0.05, start || 0));
  const stop = Math.min(fullDuration, end ?? fullDuration);
  const duration = Math.max(0.05, stop - start);
  onProgress?.(0, 0, 0, "Loading pose model…");
  const lm = await getLandmarker(model);
  const total = Math.max(2, Math.floor(duration * fps));
  const aspect = video.videoWidth / video.videoHeight;
  const ctx = canvas?.getContext("2d");
  if (canvas) { canvas.width = 320; canvas.height = Math.round(320 / aspect); }
  const frames = []; let found = 0;
  for (let i = 0; i < total; i++) {
    if (signal.cancelled) throw new Error("cancelled");
    await seek(video, Math.min(fullDuration - 0.001, start + i / fps));
    lastTs = Math.max(lastTs + 1, Math.round(performance.now()));
    const r = lm.detectForVideo(video, lastTs);
    const ok = r.worldLandmarks?.length && r.landmarks?.length;
    frames.push(ok ? { world: r.worldLandmarks[0].map((p) => ({ x: p.x, y: p.y, z: p.z })), image: r.landmarks[0].map((p) => ({ x: p.x, y: p.y, z: p.z, visibility: p.visibility })), aspect } : null);
    if (ok) found++;
    if (ctx && (i % 2 === 0 || i === total - 1)) {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      if (ok) {
        const P = r.landmarks[0]; ctx.lineWidth = 3; ctx.strokeStyle = "#ffb000"; ctx.fillStyle = "#fff";
        for (const [a, b] of BONES) { ctx.beginPath(); ctx.moveTo(P[a].x * canvas.width, P[a].y * canvas.height); ctx.lineTo(P[b].x * canvas.width, P[b].y * canvas.height); ctx.stroke(); }
      }
    }
    onProgress?.((i + 1) / total, i + 1, total);
  }
  if (found < total * 0.2) throw new Error(`A person was found in only ${found} of ${total} frames. Use a video where the whole body is visible.`);
  return { frames, fps, duration, url, start };
}
