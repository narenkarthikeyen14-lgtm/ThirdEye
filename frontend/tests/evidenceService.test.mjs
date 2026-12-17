import { afterEach, beforeEach, describe, it } from "node:test";
import assert from "node:assert/strict";

// Provide minimal browser globals before importing apiClient / evidenceService
const sessionStore = new Map();
globalThis.sessionStorage = {
  getItem: (k) => (sessionStore.has(k) ? sessionStore.get(k) : null),
  setItem: (k, v) => sessionStore.set(k, String(v)),
  removeItem: (k) => sessionStore.delete(k),
  clear: () => sessionStore.clear(),
};
globalThis.window = { sessionStorage: globalThis.sessionStorage };

const { setAccessToken, setRefreshToken, clearAuthTokens } = await import(
  "../src/services/apiClient.js"
);
const {
  MAX_EVIDENCE_UPLOAD_BYTES,
  archiveEvidence,
  downloadEvidence,
  getEvidenceById,
  getEvidenceCustodyHistory,
  listEvidence,
  mapEvidenceUpdatePayload,
  updateEvidence,
  uploadEvidence,
  validateEvidenceInput,
  verifyEvidenceIntegrity,
} = await import("../src/services/evidenceService.js");

const VALID_CASE_UUID = "11111111-1111-4111-8111-111111111111";
const VALID_EVD_UUID = "22222222-2222-4222-8222-222222222222";
const SAMPLE_HASH = "a".repeat(64);

function makeJsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("evidenceService", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    sessionStore.clear();
    clearAuthTokens();
    setAccessToken("test-access-token");
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    clearAuthTokens();
  });

  it("validates UUID caseId and 100 MiB file size limit", () => {
    const fakeFile = new File(["hello"], "sample.txt", { type: "text/plain" });
    const badCaseErrors = validateEvidenceInput({
      file: fakeFile,
      evidenceName: "Note",
      caseId: "TE-2026-0001",
      description: "Valid description",
      collectionLocation: "Room A",
      collectionDateTime: "2026-12-16T10:00",
    });
    assert.ok(badCaseErrors.caseId);

    const oversizedErrors = validateEvidenceInput({
      file: { name: "huge.mp4", size: MAX_EVIDENCE_UPLOAD_BYTES + 1 },
      evidenceName: "Huge video",
      caseId: VALID_CASE_UUID,
      description: "Valid description",
      collectionLocation: "Room A",
      collectionDateTime: "2026-12-16T10:00",
    });
    assert.ok(oversizedErrors.file);

    const okErrors = validateEvidenceInput({
      file: fakeFile,
      evidenceName: "Note",
      caseId: VALID_CASE_UUID,
      description: "Valid description",
      collectionLocation: "Room A",
      collectionDateTime: "2026-12-16T10:00",
    });
    assert.deepEqual(okErrors, {});
  });

  it("lists evidence with backend query parameters and maps pagination", async () => {
    let capturedUrl = "";
    let capturedAuth = "";
    globalThis.fetch = async (url, init) => {
      capturedUrl = url;
      capturedAuth = init.headers.Authorization;
      return makeJsonResponse({
        items: [
          {
            id: VALID_EVD_UUID,
            evidence_code: "TE-EVD-0001",
            case_id: VALID_CASE_UUID,
            evidence_name: "CCTV Clip",
            original_filename: "clip.mp4",
            file_extension: "mp4",
            mime_type: "video/mp4",
            evidence_type: "Video",
            description: "Gate camera",
            collection_location: "North Gate",
            collection_datetime: "2026-12-16T09:00:00Z",
            uploaded_by_id: "33333333-3333-4333-8333-333333333333",
            uploaded_by: {
              id: "33333333-3333-4333-8333-333333333333",
              investigator_code: "TE-ADM-001",
              full_name: "Admin User",
              department: "Forensics",
            },
            file_size_bytes: 2048,
            sha256_hash: SAMPLE_HASH,
            storage_backend: "local_vault",
            status: "Uploaded",
            uploaded_at: "2026-12-16T09:05:00Z",
            created_at: "2026-12-16T09:05:00Z",
            updated_at: "2026-12-16T09:05:00Z",
          },
        ],
        total: 25,
        page: 2,
        page_size: 10,
        total_pages: 3,
      });
    };

    const res = await listEvidence({
      page: 2,
      pageSize: 10,
      caseId: VALID_CASE_UUID,
      evidenceType: "Video",
      status: "Uploaded",
      search: "clip",
    });

    assert.equal(capturedAuth, "Bearer test-access-token");
    assert.ok(capturedUrl.includes("/evidence?"));
    assert.ok(capturedUrl.includes("page=2"));
    assert.ok(capturedUrl.includes("page_size=10"));
    assert.ok(capturedUrl.includes(`case_id=${VALID_CASE_UUID}`));
    assert.ok(capturedUrl.includes("evidence_type=Video"));
    assert.ok(capturedUrl.includes("status=Uploaded"));
    assert.ok(capturedUrl.includes("search=clip"));

    assert.equal(res.total, 25);
    assert.equal(res.totalPages, 3);
    assert.equal(res.items.length, 1);
    assert.equal(res.items[0].id, VALID_EVD_UUID);
    assert.equal(res.items[0].evidenceCode, "TE-EVD-0001");
    assert.equal(res.items[0].uploadedBy, "Admin User");
  });

  it("uploads multipart FormData without manual Content-Type and preserves duplicateWarning", async () => {
    let capturedInit = null;
    globalThis.fetch = async (_url, init) => {
      capturedInit = init;
      return makeJsonResponse(
        {
          id: VALID_EVD_UUID,
          evidence_code: "TE-EVD-0002",
          case_id: VALID_CASE_UUID,
          evidence_name: "Scene Photo",
          original_filename: "scene.jpg",
          file_extension: "jpg",
          mime_type: "image/jpeg",
          evidence_type: "Image",
          description: "Front entrance",
          collection_location: "Lobby",
          collection_datetime: "2026-12-16T10:00:00Z",
          file_size_bytes: 512,
          sha256_hash: SAMPLE_HASH,
          storage_backend: "local_vault",
          status: "Uploaded",
          uploaded_at: "2026-12-16T10:01:00Z",
          duplicate_warning: "Identical SHA-256 found in accessible record TE-EVD-0001.",
        },
        201
      );
    };

    const file = new File(["jpegbytes"], "scene.jpg", { type: "image/jpeg" });
    const created = await uploadEvidence({
      file,
      caseId: VALID_CASE_UUID,
      evidenceName: "Scene Photo",
      description: "Front entrance",
      collectionLocation: "Lobby",
      collectionDateTime: "2026-12-16T10:00",
    });

    assert.equal(capturedInit.method, "POST");
    assert.ok(capturedInit.body instanceof FormData);
    assert.equal(capturedInit.headers["Content-Type"], undefined);
    assert.equal(capturedInit.body.get("case_id"), VALID_CASE_UUID);
    assert.equal(capturedInit.body.get("evidence_name"), "Scene Photo");
    assert.equal(created.evidenceCode, "TE-EVD-0002");
    assert.match(created.duplicateWarning, /TE-EVD-0001/);
  });

  it("sends only allowlisted editable fields in updateEvidence", async () => {
    const payload = mapEvidenceUpdatePayload({
      evidenceName: "Updated Name",
      description: "Updated Desc",
      collectionLocation: "Vault B",
      status: "Verified",
      sha256: "deadbeef",
      fileSize: 999,
      evidenceCode: "TE-EVD-9999",
      caseId: "should-not-send",
    });

    assert.deepEqual(payload, {
      evidence_name: "Updated Name",
      description: "Updated Desc",
      collection_location: "Vault B",
      status: "Verified",
    });

    let sentBody = null;
    globalThis.fetch = async (_url, init) => {
      sentBody = JSON.parse(init.body);
      return makeJsonResponse({
        id: VALID_EVD_UUID,
        evidence_code: "TE-EVD-0001",
        case_id: VALID_CASE_UUID,
        evidence_name: "Updated Name",
        original_filename: "scene.jpg",
        file_extension: "jpg",
        mime_type: "image/jpeg",
        evidence_type: "Image",
        description: "Updated Desc",
        collection_location: "Vault B",
        collection_datetime: "2026-12-16T10:00:00Z",
        file_size_bytes: 512,
        sha256_hash: SAMPLE_HASH,
        status: "Verified",
      });
    };

    const updated = await updateEvidence(VALID_EVD_UUID, {
      evidenceName: "Updated Name",
      sha256: "should-be-ignored",
    });
    assert.deepEqual(sentBody, { evidence_name: "Updated Name" });
    assert.equal(updated.status, "Verified");
  });

  it("fetches detail, custody history, integrity verification, download blob, and archive", async () => {
    globalThis.fetch = async (url, init) => {
      if (url.endsWith(`/evidence/${VALID_EVD_UUID}`) && (!init.method || init.method === "GET")) {
        return makeJsonResponse({
          id: VALID_EVD_UUID,
          evidence_code: "TE-EVD-0001",
          case_id: VALID_CASE_UUID,
          evidence_name: "Log",
          original_filename: "log.txt",
          file_extension: "txt",
          mime_type: "text/plain",
          evidence_type: "Document",
          description: "Server log",
          collection_location: "Rack 2",
          collection_datetime: "2026-12-16T10:00:00Z",
          file_size_bytes: 128,
          sha256_hash: SAMPLE_HASH,
          status: "Uploaded",
          custody_events: [
            {
              id: "evt-1",
              evidence_id: VALID_EVD_UUID,
              event_type: "UPLOADED",
              description: "Initial upload",
              actor_id: "33333333-3333-4333-8333-333333333333",
              actor: {
                id: "33333333-3333-4333-8333-333333333333",
                investigator_code: "TE-ADM-001",
                full_name: "Admin User",
                department: "Forensics",
              },
              occurred_at: "2026-12-16T10:01:00Z",
            },
          ],
        });
      }
      if (url.includes("/custody")) {
        return makeJsonResponse({
          evidence_id: VALID_EVD_UUID,
          items: [
            {
              id: "evt-2",
              evidence_id: VALID_EVD_UUID,
              event_type: "VERIFIED",
              description: "Integrity verified",
              actor_id: "33333333-3333-4333-8333-333333333333",
              actor: {
                id: "33333333-3333-4333-8333-333333333333",
                investigator_code: "TE-ADM-001",
                full_name: "Admin User",
                department: "Forensics",
              },
              occurred_at: "2026-12-16T10:05:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 50,
          total_pages: 1,
        });
      }
      if (url.endsWith("/verify")) {
        return makeJsonResponse({
          evidence_id: VALID_EVD_UUID,
          evidence_code: "TE-EVD-0001",
          integrity_status: "MISMATCH",
          expected_sha256: SAMPLE_HASH,
          computed_sha256: "b".repeat(64),
          expected_size_bytes: 128,
          computed_size_bytes: 129,
          verified_at: "2026-12-16T10:05:00Z",
          custody_event_id: "evt-2",
        });
      }
      if (url.endsWith("/download")) {
        return new Response("raw-bytes", {
          status: 200,
          headers: {
            "Content-Type": "text/plain",
            "Content-Disposition": 'attachment; filename="log.txt"',
          },
        });
      }
      if (init.method === "DELETE") {
        return makeJsonResponse({
          id: VALID_EVD_UUID,
          evidence_code: "TE-EVD-0001",
          status: "Archived",
          deleted_at: "2026-12-16T10:10:00Z",
          deleted_by_id: "33333333-3333-4333-8333-333333333333",
        });
      }
      return makeJsonResponse({ detail: "Not found" }, 404);
    };

    const detail = await getEvidenceById(VALID_EVD_UUID);
    assert.equal(detail.custodyEvents.length, 1);
    assert.equal(detail.custodyEvents[0].eventType, "UPLOADED");

    const custody = await getEvidenceCustodyHistory(VALID_EVD_UUID);
    assert.equal(custody.items[0].actor.fullName, "Admin User");

    const verify = await verifyEvidenceIntegrity(VALID_EVD_UUID);
    assert.equal(verify.integrityStatus, "MISMATCH");

    const dl = await downloadEvidence(VALID_EVD_UUID, "fallback.txt");
    assert.equal(dl.filename, "log.txt");
    assert.equal(await dl.blob.text(), "raw-bytes");

    const archived = await archiveEvidence(VALID_EVD_UUID);
    assert.equal(archived.status, "Archived");
  });

  it("handles 401 refresh-and-retry, 403, 413, and network errors cleanly", async () => {
    setRefreshToken("test-refresh-token");
    let callCount = 0;
    globalThis.fetch = async (url) => {
      callCount += 1;
      if (url.endsWith("/auth/refresh")) {
        return makeJsonResponse({
          access_token: "new-access-token",
          refresh_token: "new-refresh-token",
        });
      }
      if (callCount === 1) {
        return makeJsonResponse({ detail: "Token expired" }, 401);
      }
      return makeJsonResponse({
        id: VALID_EVD_UUID,
        evidence_code: "TE-EVD-0001",
        case_id: VALID_CASE_UUID,
        evidence_name: "Recovered",
        original_filename: "r.txt",
        file_extension: "txt",
        mime_type: "text/plain",
        evidence_type: "Document",
        description: "Desc",
        collection_location: "Lab",
        collection_datetime: "2026-12-16T10:00:00Z",
        file_size_bytes: 10,
        sha256_hash: SAMPLE_HASH,
        status: "Uploaded",
      });
    };

    const recovered = await getEvidenceById(VALID_EVD_UUID);
    assert.equal(recovered.evidenceName, "Recovered");

    globalThis.fetch = async () => makeJsonResponse({ detail: "Forbidden" }, 403);
    await assert.rejects(() => getEvidenceById(VALID_EVD_UUID), (err) => err.status === 403);

    globalThis.fetch = async () => makeJsonResponse({ detail: "Payload too large" }, 413);
    await assert.rejects(
      () =>
        uploadEvidence({
          file: new File(["x"], "a.txt", { type: "text/plain" }),
          caseId: VALID_CASE_UUID,
          evidenceName: "A",
          description: "D",
          collectionLocation: "L",
          collectionDateTime: "2026-12-16T10:00",
        }),
      (err) => err.status === 413
    );

    globalThis.fetch = async () => {
      throw new TypeError("Failed to fetch");
    };
    await assert.rejects(
      () => listEvidence(),
      (err) => err.isNetworkError === true
    );
  });
});
