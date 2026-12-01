import { useCallback, useEffect, useState, type RefObject } from "react";

export type AutoCropRect = {
  x: number;
  y: number;
  w: number;
  h: number;
};

const FULL_FRAME: AutoCropRect = { x: 0, y: 0, w: 1, h: 1 };

/**
 * Sample a loaded same-origin preview image onto a small offscreen canvas and
 * detect its non-black bounding box so empty Xvfb backdrops are trimmed cleanly.
 */
export function useAutoCropFrame(
  imgRef: RefObject<HTMLImageElement | null>,
  active: boolean,
  triggerKey?: string | number | null,
) {
  const [crop, setCrop] = useState<AutoCropRect>(FULL_FRAME);
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });

  const sample = useCallback(() => {
    const img = imgRef.current;
    if (!active || !img || !img.complete || img.naturalWidth <= 0 || img.naturalHeight <= 0) {
      return;
    }
    const nw = img.naturalWidth;
    const nh = img.naturalHeight;
    setNaturalSize((prev) => (prev.w === nw && prev.h === nh ? prev : { w: nw, h: nh }));

    const sw = 160;
    const sh = Math.max(40, Math.round((nh / nw) * sw));
    try {
      const canvas = document.createElement("canvas");
      canvas.width = sw;
      canvas.height = sh;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      if (!ctx) return;
      ctx.drawImage(img, 0, 0, sw, sh);
      const { data } = ctx.getImageData(0, 0, sw, sh);

      const isLit = (idx: number) => data[idx] > 14 || data[idx + 1] > 14 || data[idx + 2] > 14;

      let minY = sh;
      let maxY = -1;
      for (let y = 0; y < sh; y++) {
        let count = 0;
        const rowOff = y * sw * 4;
        for (let x = 0; x < sw; x++) {
          if (isLit(rowOff + x * 4)) {
            count++;
            if (count >= 2) break;
          }
        }
        if (count >= 2) {
          if (y < minY) minY = y;
          maxY = y;
        }
      }

      if (maxY < minY) {
        setCrop((prev) => (prev.w === 1 && prev.h === 1 ? prev : FULL_FRAME));
        return;
      }

      let minX = sw;
      let maxX = -1;
      for (let x = 0; x < sw; x++) {
        let count = 0;
        for (let y = minY; y <= maxY; y++) {
          if (isLit((y * sw + x) * 4)) {
            count++;
            if (count >= 2) break;
          }
        }
        if (count >= 2) {
          if (x < minX) minX = x;
          maxX = x;
        }
      }

      if (maxX < minX) {
        setCrop((prev) => (prev.w === 1 && prev.h === 1 ? prev : FULL_FRAME));
        return;
      }

      const rawW = (maxX - minX + 1) / sw;
      const rawH = (maxY - minY + 1) / sh;
      if (rawW < 0.15 || rawH < 0.15 || rawW * rawH < 0.02) {
        setCrop((prev) => (prev.w === 1 && prev.h === 1 ? prev : FULL_FRAME));
        return;
      }

      const margin = 0.015;
      const nx = Math.max(0, minX / sw - margin);
      const ny = Math.max(0, minY / sh - margin);
      const nx2 = Math.min(1, (maxX + 1) / sw + margin);
      const ny2 = Math.min(1, (maxY + 1) / sh + margin);
      const next: AutoCropRect = {
        x: Number(nx.toFixed(4)),
        y: Number(ny.toFixed(4)),
        w: Number(Math.max(0.15, nx2 - nx).toFixed(4)),
        h: Number(Math.max(0.15, ny2 - ny).toFixed(4)),
      };

      setCrop((prev) => {
        if (
          Math.abs(prev.x - next.x) <= 0.015 &&
          Math.abs(prev.y - next.y) <= 0.015 &&
          Math.abs(prev.w - next.w) <= 0.015 &&
          Math.abs(prev.h - next.h) <= 0.015
        ) {
          return prev;
        }
        return next;
      });
    } catch {
      /* ignore cross-origin or incomplete image draw errors */
    }
  }, [active, imgRef]);

  useEffect(() => {
    if (!active) {
      setCrop(FULL_FRAME);
      setNaturalSize({ w: 0, h: 0 });
      return;
    }
    sample();
    const timer = window.setInterval(sample, 450);
    return () => window.clearInterval(timer);
  }, [active, triggerKey, sample]);

  return { crop, naturalSize, sample };
}
