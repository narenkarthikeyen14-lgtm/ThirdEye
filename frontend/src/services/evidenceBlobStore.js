/**
 * IndexedDB Binary File Storage Layer for ThirdEye Evidence Prototype.
 *
 * Stores original uploaded File/Blob objects byte-for-byte in IndexedDB.
 * IMPORTANT: Browser IndexedDB is a local development prototype store only,
 * NOT a secure forensic vault or permanent archival system.
 * Designed as an isolated layer to be replaced by FastAPI + object storage later.
 */

const DB_NAME = "thirdeye_evidence_vault_demo";
const DB_VERSION = 1;
const STORE_NAME = "evidence_files";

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
        db.createObjectStore(STORE_NAME, { keyPath: "id" });
      }
    };

    request.onsuccess = () => resolve(request.result);
    request.onerror = () =>
      reject(request.error || new Error("Failed to open IndexedDB."));
  });
}

/**
 * Stores the exact unmodified original File/Blob keyed by Evidence ID.
 */
export async function saveEvidenceFile(evidenceId, file) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);

    store.put({
      id: evidenceId,
      blob: file,
      originalFilename: file.name,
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
      reject(tx.error || new Error("Failed to store evidence file."));
    };
  });
}

/**
 * Retrieves the stored unmodified original Blob record for an Evidence ID.
 */
export async function getEvidenceFile(evidenceId) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const store = tx.objectStore(STORE_NAME);
    const request = store.get(evidenceId);

    request.onsuccess = () => {
      db.close();
      resolve(request.result || null);
    };
    request.onerror = () => {
      db.close();
      reject(request.error || new Error("Failed to read evidence file."));
    };
  });
}

/**
 * Deletes the stored binary file from IndexedDB.
 */
export async function deleteEvidenceFile(evidenceId) {
  const db = await openDatabase();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    store.delete(evidenceId);

    tx.oncomplete = () => {
      db.close();
      resolve();
    };
    tx.onerror = () => {
      db.close();
      reject(tx.error || new Error("Failed to delete evidence file."));
    };
  });
}
