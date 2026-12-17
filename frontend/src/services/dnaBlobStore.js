/**
 * IndexedDB Binary Storage Layer for ThirdEye DNA Records & Lab Reports Prototype.
 *
 * Stores original uploaded supporting documents and PDF laboratory reports
 * byte-for-byte. Local development prototype storage only — NOT a secure
 * genetic database or accredited laboratory archival system.
 */

const DB_NAME = "thirdeye_dna_vault_demo";
const DB_VERSION = 1;
const STORE_NAME = "dna_documents";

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
      reject(request.error || new Error("Failed to open DNA IndexedDB."));
  });
}

export async function saveDnaDocument(key, file) {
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
      reject(tx.error || new Error("Failed to store DNA document."));
    };
  });
}

export async function getDnaDocument(key) {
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
      reject(request.error || new Error("Failed to read DNA document."));
    };
  });
}
