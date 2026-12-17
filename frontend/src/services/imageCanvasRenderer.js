/**
 * Client-side canvas rendering utilities for working-copy image enhancement.
 * Never alters original uploaded or IndexedDB-stored evidence files.
 */

/**
 * Applies a 3x3 sharpening convolution kernel to an ImageData buffer.
 */
export function applySharpenToContext(ctx, width, height, amount) {
  if (amount <= 0 || width < 3 || height < 3) return;
  const strength = (amount / 100) * 1.15;
  const srcData = ctx.getImageData(0, 0, width, height);
  const dstData = ctx.createImageData(width, height);
  const src = srcData.data;
  const dst = dstData.data;

  const centerWeight = 1 + 4 * strength;
  const edgeWeight = -strength;

  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const idx = (y * width + x) * 4;
      if (x === 0 || y === 0 || x === width - 1 || y === height - 1) {
        dst[idx] = src[idx];
        dst[idx + 1] = src[idx + 1];
        dst[idx + 2] = src[idx + 2];
        dst[idx + 3] = src[idx + 3];
        continue;
      }

      const up = ((y - 1) * width + x) * 4;
      const down = ((y + 1) * width + x) * 4;
      const left = (y * width + (x - 1)) * 4;
      const right = (y * width + (x + 1)) * 4;

      for (let c = 0; c < 3; c++) {
        const val =
          src[idx + c] * centerWeight +
          (src[up + c] + src[down + c] + src[left + c] + src[right + c]) *
            edgeWeight;
        dst[idx + c] = val < 0 ? 0 : val > 255 ? 255 : val;
      }
      dst[idx + 3] = src[idx + 3];
    }
  }

  ctx.putImageData(dstData, 0, 0);
}

/**
 * Renders an enhanced working copy PNG Blob from a source image URL.
 */
export function renderEnhancedWorkingCopyBlob(imageUrl, enhancements) {
  return new Promise((resolve, reject) => {
    const img = new window.Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth || img.width;
      canvas.height = img.naturalHeight || img.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("Canvas 2D context unavailable."));
        return;
      }

      ctx.filter = `brightness(${enhancements.brightness}%) contrast(${enhancements.contrast}%) grayscale(${enhancements.grayscale}%)`;
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      ctx.filter = "none";

      if (enhancements.sharpness > 0) {
        applySharpenToContext(
          ctx,
          canvas.width,
          canvas.height,
          enhancements.sharpness
        );
      }

      canvas.toBlob((blob) => {
        if (!blob) {
          reject(new Error("Failed to export enhanced working copy."));
          return;
        }
        resolve(blob);
      }, "image/png");
    };
    img.onerror = () => reject(new Error("Failed to load source image."));
    img.src = imageUrl;
  });
}
