/**
 * Cryptographic integrity helpers using the browser Web Crypto API.
 * Reads the original File/Blob bytes without modifying them.
 */

/**
 * Computes the SHA-256 hex digest of an unmodified File or Blob.
 * Note: A matching SHA-256 hash verifies identical byte content only;
 * it does not establish authenticity or lawful collection.
 */
export async function computeFileSha256(fileOrBlob) {
  if (!fileOrBlob || typeof fileOrBlob.arrayBuffer !== "function") {
    throw new Error("Invalid file or binary blob provided for hashing.");
  }

  if (!window.crypto?.subtle) {
    throw new Error(
      "Web Crypto API (SubtleCrypto) is unavailable in this browser context."
    );
  }

  const buffer = await fileOrBlob.arrayBuffer();
  const digestBuffer = await window.crypto.subtle.digest("SHA-256", buffer);
  const hashArray = Array.from(new Uint8Array(digestBuffer));
  return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
}

/**
 * Formats byte lengths into human-readable units.
 */
export function formatFileSize(bytes) {
  if (typeof bytes !== "number" || Number.isNaN(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(value >= 100 ? 0 : value >= 10 ? 1 : 2)} ${units[idx]}`;
}
