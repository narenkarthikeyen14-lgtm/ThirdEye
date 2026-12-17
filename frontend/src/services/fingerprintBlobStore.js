/**
 * IndexedDB Binary File Storage Layer for ThirdEye Fingerprint Prototype.
 *
 * Stores original fingerprint images and optional supporting PDFs byte-for-byte.
 * IMPORTANT: Local development prototype storage only — NOT a secure biometric
 * repository or authorized government database.
 */

const DB_NAME = "thirdeye_fingerprint_vault_demo";
const DB_VERSION = 1;
const STORE_NAME = "fingerprint_files";

function openDatabase() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) {
      reject(new Error("IndexedDB is not supported in this browser."));
      return;
    }
    const request = window.indexedDB.open(DB_NAME, DB_VERSION);
    request.onupgradeneeded = (event) => {
      const db = event.target.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: "key" });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () =>
      reject(request.error || new Error("Failed to open Fingerprint IndexedDB."));
  });
}

export async function saveFingerprintFile(key, file) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    store.put({
      key,
      blob: file,
      filename: file.name,
      mimeType: file.type || "application/octet-stream",
      size: file.size,
      storedAt: new Date().toISOString(),
    });
    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      db.close();
      reject(tx.error || new Error("Failed to store fingerprint file."));
    };
  });
}

export async function getFingerprintFile(key) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const store = tx.objectStore(STORE_NAME);
    const request = store.get(key);
    request.onsuccess = () => {
      db.close();
      resolve(request.result || null);
    };
    request.onerror = () => {
      db.close();
      reject(request.error || new Error("Failed to load fingerprint file."));
    };
  });
}
