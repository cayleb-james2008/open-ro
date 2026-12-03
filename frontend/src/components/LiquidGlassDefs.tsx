import { useEffect, useState } from "react";

type FilterMode = "clear" | "sheet";

type CachedOptics = {
  dispUrl: string;
  specUrl: string;
  sR: number;
  sG: number;
  sB: number;
};

type FilterSpec = CachedOptics & {
  id: string;
  mode: FilterMode;
  w: number;
  h: number;
};

const CLEAR_SELECTOR = [
  "[data-handoff-relay]",
  "[data-proposal-card]",
  "[data-clarify-card]",
  "[data-chat-tool-request]",
  "[data-approval-gate]",
  "[data-user-bubble]",
  "[data-glass-pill]",
  "[data-starter-row] button",
  "[data-prompt-chips] button",
  "[data-autonomy-trigger]",
  '[data-chat-composer] button[aria-label="Attach reference or file"]',
  '[data-chat-composer] button[aria-label="Undo"]',
  '[data-top-chrome] [role="group"] > button[data-checked]',
].join(", ");

const SHEET_SELECTOR = '[data-chat-composer] form, [data-autonomy-dialog], [data-mention-popover], [role="dialog"]';

const opticsCache = new Map<string, CachedOptics>();

function roundedBoxSdf(x: number, y: number, hw: number, hh: number, r: number): number {
  const qx = Math.abs(x) - hw + r;
  const qy = Math.abs(y) - hh + r;
  return Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - r;
}

/**
 * Generates a true Snell's Law convex-squircle refraction displacement map (IOR 1.50)
 * and a subtle fixed top-left Fresnel rim highlight for a specific pixel geometry (w x h, r).
 * The flat interior receives neutral (128, 128) = zero distortion (crystal clear).
 */
function buildSnellOptics(key: string, w: number, h: number, radius: number): CachedOptics | null {
  const hit = opticsCache.get(key);
  if (hit) return hit;
  if (typeof document === "undefined") return null;

  const dispCanvas = document.createElement("canvas");
  dispCanvas.width = w;
  dispCanvas.height = h;
  const dCtx = dispCanvas.getContext("2d");

  const specCanvas = document.createElement("canvas");
  specCanvas.width = w;
  specCanvas.height = h;
  const sCtx = specCanvas.getContext("2d");

  if (!dCtx || !sCtx) return null;

  const dImg = dCtx.createImageData(w, h);
  const sImg = sCtx.createImageData(w, h);
  const dd = dImg.data;
  const sd = sImg.data;

  const hw = w / 2;
  const hh = h / 2;
  const r = Math.min(Math.max(4, radius), hw - 1, hh - 1);
  const bevel = Math.max(10, Math.min(26, Math.round(Math.min(w, h) * 0.24)));
  const ior = 1.5;

  const vecX = new Float32Array(w * h);
  const vecY = new Float32Array(w * h);
  let maxMag = 0.0001;

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const px = x - hw + 0.5;
      const py = y - hh + 0.5;
      const dist = roundedBoxSdf(px, py, hw, hh, r);
      const idx = y * w + x;

      if (dist <= 0 && dist > -bevel) {
        const u = Math.min(0.985, Math.max(0, 1 - -dist / bevel));
        const slope = Math.pow(u, 3) / Math.pow(1 - Math.pow(u, 4), 0.75);
        const inc = Math.atan(slope);
        const sinRef = Math.min(0.99, Math.sin(inc) / ior);
        const ref = Math.asin(sinRef);
        const dev = Math.tan(inc - ref) * bevel * 1.15;

        const gx = roundedBoxSdf(px + 1, py, hw, hh, r) - roundedBoxSdf(px - 1, py, hw, hh, r);
        const gy = roundedBoxSdf(px, py + 1, hw, hh, r) - roundedBoxSdf(px, py - 1, hw, hh, r);
        const gl = Math.hypot(gx, gy) || 1;
        const nx = gx / gl;
        const ny = gy / gl;

        vecX[idx] = -nx * dev;
        vecY[idx] = -ny * dev;
        const mag = Math.hypot(vecX[idx], vecY[idx]);
        if (mag > maxMag) maxMag = mag;

        // Fixed directional top-left Fresnel rim + crisp lower-right counter-glint
        const rim = Math.pow(u, 4.5);
        const topDot = Math.max(0, -(nx * 0.72 + ny * 0.69));
        const bottomDot = Math.max(0, nx * 0.72 + ny * 0.69) * 0.42;
        const spec = Math.min(1, rim * (0.22 + topDot * 0.92 + bottomDot));
        const pi = idx * 4;
        sd[pi] = 255;
        sd[pi + 1] = 255;
        sd[pi + 2] = 255;
        sd[pi + 3] = Math.round(spec * 150);
      }
    }
  }

  for (let i = 0; i < w * h; i++) {
    const pi = i * 4;
    dd[pi] = Math.max(0, Math.min(255, Math.round(128 + (vecX[i] / maxMag) * 127)));
    dd[pi + 1] = Math.max(0, Math.min(255, Math.round(128 + (vecY[i] / maxMag) * 127)));
    dd[pi + 2] = 128;
    dd[pi + 3] = 255;
  }

  dCtx.putImageData(dImg, 0, 0);
  sCtx.putImageData(sImg, 0, 0);

  const scale = Math.min(42, Math.max(12, Math.round(maxMag * 1.35)));
  const spec: CachedOptics = {
    dispUrl: dispCanvas.toDataURL(),
    specUrl: specCanvas.toDataURL(),
    sR: Math.round(scale * 1.12),
    sG: scale,
    sB: Math.round(scale * 0.88),
  };
  opticsCache.set(key, spec);
  return spec;
}

function OpticalGlassFilter({ spec }: { spec: FilterSpec }) {
  const baseIn = spec.mode === "sheet" ? "BLURRED" : "SourceGraphic";
  return (
    <filter
      id={spec.id}
      x="0"
      y="0"
      width={spec.w}
      height={spec.h}
      filterUnits="userSpaceOnUse"
      colorInterpolationFilters="sRGB"
    >
      {spec.mode === "sheet" && (
        <feGaussianBlur in="SourceGraphic" stdDeviation="2.5" result="BLURRED" />
      )}
      <feImage href={spec.dispUrl} x="0" y="0" width={spec.w} height={spec.h} preserveAspectRatio="none" result="MAP" />
      <feDisplacementMap in={baseIn} in2="MAP" scale={spec.sR} xChannelSelector="R" yChannelSelector="G" result="DR" />
      <feColorMatrix in="DR" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="R" />
      <feDisplacementMap in={baseIn} in2="MAP" scale={spec.sG} xChannelSelector="R" yChannelSelector="G" result="DG" />
      <feColorMatrix in="DG" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="G" />
      <feDisplacementMap in={baseIn} in2="MAP" scale={spec.sB} xChannelSelector="R" yChannelSelector="G" result="DB" />
      <feColorMatrix in="DB" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="B" />
      <feBlend in="R" in2="G" mode="screen" result="RG" />
      <feBlend in="RG" in2="B" mode="screen" result="RGB" />
      <feImage href={spec.specUrl} x="0" y="0" width={spec.w} height={spec.h} preserveAspectRatio="none" result="SPEC" />
      <feComposite in="SPEC" in2="RGB" operator="over" />
    </filter>
  );
}

/**
 * Mounts dynamic per-geometry userSpaceOnUse SVG Snell refraction filters when Liquid Glass is active.
 */
export function LiquidGlassDefs({ active }: { active: boolean }) {
  const [filters, setFilters] = useState<FilterSpec[]>([]);

  useEffect(() => {
    const clearAllInlineFilters = () => {
      for (const el of document.querySelectorAll<HTMLElement>(`${CLEAR_SELECTOR}, ${SHEET_SELECTOR}`)) {
        if (el.style.getPropertyValue("--lg-filter")) {
          el.style.removeProperty("--lg-filter");
        }
      }
    };

    if (!active) {
      clearAllInlineFilters();
      setFilters([]);
      return;
    }

    let raf = 0;
    let lastSignature = "";
    const observed = new Set<Element>();

    const measureAndSync = () => {
      raf = 0;
      const nextMap = new Map<string, FilterSpec>();

      const assign = (el: HTMLElement, mode: FilterMode) => {
        const rect = el.getBoundingClientRect();
        if (rect.width < 24 || rect.height < 24 || rect.width > 920 || rect.height > 720) {
          if (el.style.getPropertyValue("--lg-filter")) el.style.removeProperty("--lg-filter");
          return;
        }
        const w = Math.max(24, Math.round(rect.width / 8) * 8);
        const h = Math.max(24, Math.round(rect.height / 8) * 8);
        const cs = getComputedStyle(el);
        const rawRadius = parseFloat(cs.borderTopLeftRadius) || 12;
        const r = Math.min(Math.round(rawRadius / 4) * 4, Math.floor(Math.min(w, h) / 2));

        const id = `openro-lg-${mode}-${w}x${h}-r${r}`;
        const urlVal = `url(#${id})`;
        if (el.style.getPropertyValue("--lg-filter") !== urlVal) {
          el.style.setProperty("--lg-filter", urlVal);
        }
        if (!nextMap.has(id)) {
          const opt = buildSnellOptics(`openro-${w}x${h}-r${r}`, w, h, r);
          if (opt) nextMap.set(id, { id, mode, w, h, ...opt });
        }
      };

      const clearEls = document.querySelectorAll<HTMLElement>(CLEAR_SELECTOR);
      for (const el of clearEls) {
        if (el.matches(SHEET_SELECTOR)) continue;
        assign(el, "clear");
        if (!observed.has(el)) {
          ro.observe(el);
          observed.add(el);
        }
      }

      const sheetEls = document.querySelectorAll<HTMLElement>(SHEET_SELECTOR);
      for (const el of sheetEls) {
        assign(el, "sheet");
        if (!observed.has(el)) {
          ro.observe(el);
          observed.add(el);
        }
      }

      const sig = Array.from(nextMap.keys()).sort().join("|");
      if (sig !== lastSignature) {
        lastSignature = sig;
        setFilters(Array.from(nextMap.values()));
      }
    };

    const schedule = () => {
      if (!raf) raf = window.requestAnimationFrame(measureAndSync);
    };

    const ro = new ResizeObserver(schedule);
    const mo = new MutationObserver(schedule);
    mo.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class", "data-state", "data-checked", "data-surface", "data-autonomy-dialog", "hidden"],
    });
    window.addEventListener("resize", schedule, { passive: true });
    schedule();

    return () => {
      if (raf) window.cancelAnimationFrame(raf);
      ro.disconnect();
      mo.disconnect();
      window.removeEventListener("resize", schedule);
      clearAllInlineFilters();
    };
  }, [active]);

  if (!active) return null;

  return (
    <svg
      aria-hidden="true"
      data-liquid-glass-defs
      className="pointer-events-none fixed left-0 top-0 size-0 overflow-hidden"
    >
      <defs>
        {filters.map((spec) => (
          <OpticalGlassFilter key={spec.id} spec={spec} />
        ))}
      </defs>
    </svg>
  );
}
