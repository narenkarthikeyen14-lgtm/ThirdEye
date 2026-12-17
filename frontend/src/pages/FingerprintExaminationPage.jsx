import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Download,
  FileText,
  Fingerprint,
  History,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import {
  FINGERPRINT_STATUSES,
  deleteFingerprint,
  downloadFingerprintDocumentBlob,
  downloadFingerprintImageBlob,
  getFingerprintById,
  isSupportedFingerprintDoc,
  isSupportedFingerprintImage,
  listFingerprintComparisons,
  updateFingerprint,
  uploadFingerprintDocument,
  uploadFingerprintImage,
} from "../services/fingerprintService";
import {
  getFingerprintCategoryBadgeClass,
  getFingerprintStatusBadgeClass,
} from "../components/fingerprint/fingerprintBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function FingerprintExaminationPage() {
  const { recordId } = useParams();
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const canWrite = canPerformWriteAction(
    user,
    hasPermission,
    "biometrics:fingerprint"
  );

  const imgUrlRef = useRef("");
  const [record, setRecord] = useState(null);
  const [comparisons, setComparisons] = useState([]);
  const [imagePreviewUrl, setImagePreviewUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [status, setStatus] = useState("");
  const [notesText, setNotesText] = useState("");
  const [saving, setSaving] = useState(false);

  const replaceImgUrl = useCallback((nextUrl) => {
    if (imgUrlRef.current) URL.revokeObjectURL(imgUrlRef.current);
    imgUrlRef.current = nextUrl;
    setImagePreviewUrl(nextUrl);
  }, []);

  useEffect(() => {
    return () => {
      if (imgUrlRef.current) URL.revokeObjectURL(imgUrlRef.current);
    };
  }, []);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [detail, compRes] = await Promise.all([
        getFingerprintById(recordId),
        listFingerprintComparisons(recordId).catch(() => ({ items: [] })),
      ]);
      setRecord(detail);
      setStatus(detail.status);
      setNotesText(detail.examinationNotesJson?.notes || "");
      setComparisons(compRes.items || detail.comparisons || []);

      if (detail.hasImage) {
        try {
          const { blob } = await downloadFingerprintImageBlob(detail.id);
          replaceImgUrl(URL.createObjectURL(blob));
        } catch {
          replaceImgUrl("");
        }
      } else {
        replaceImgUrl("");
      }
    } catch (err) {
      setError(err?.message || "Failed to load fingerprint record.");
    } finally {
      setLoading(false);
    }
  }, [recordId, replaceImgUrl]);

  useEffect(() => {
    Promise.resolve().then(() => loadDetail());
  }, [loadDetail]);

  const handleSaveMetadata = async (e) => {
    e.preventDefault();
    if (!canWrite || !record) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await updateFingerprint(record.id, {
        status,
        examinationNotesJson: { notes: notesText },
      });
      await loadDetail();
      setNotice("Examination metadata updated.");
    } catch (err) {
      setError(err?.message || "Failed to update examination notes.");
    } finally {
      setSaving(false);
    }
  };

  const handleUploadImage = async (file) => {
    if (!file || !canWrite || !record) return;
    if (!isSupportedFingerprintImage(file)) {
      setError("Unsupported fingerprint image format.");
      return;
    }
    setError("");
    try {
      await uploadFingerprintImage(record.id, file);
      await loadDetail();
      setNotice("Fingerprint image uploaded to vault.");
    } catch (err) {
      setError(err?.message || "Failed to upload fingerprint image.");
    }
  };

  const handleUploadDocument = async (file) => {
    if (!file || !canWrite || !record) return;
    if (!isSupportedFingerprintDoc(file)) {
      setError("Unsupported supporting document format.");
      return;
    }
    setError("");
    try {
      await uploadFingerprintDocument(record.id, file);
      await loadDetail();
      setNotice("Supporting document uploaded to vault.");
    } catch (err) {
      setError(err?.message || "Failed to upload supporting document.");
    }
  };

  const handleDownloadBlob = async (kind) => {
    if (!record) return;
    try {
      const { blob, filename } =
        kind === "image"
          ? await downloadFingerprintImageBlob(record.id)
          : await downloadFingerprintDocumentBlob(record.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        filename || `${record.recordCode}-${kind}.${kind === "image" ? "png" : "pdf"}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err?.message || `Failed to download ${kind}.`);
    }
  };

  const handleDelete = async () => {
    if (!canWrite || !record) return;
    try {
      await deleteFingerprint(record.id);
      navigate("/fingerprints");
    } catch (err) {
      setError(err?.message || "Failed to archive fingerprint record.");
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-xs text-[#00C8E8]">
        Loading fingerprint examination record...
      </div>
    );
  }

  if (!record) {
    return (
      <div className="p-8 text-center space-y-3">
        <p className="text-sm text-red-400">
          {error || "Fingerprint record not found."}
        </p>
        <Link to="/fingerprints" className="text-xs text-[#00C8E8] hover:underline">
          ← Back to Fingerprint Records
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/fingerprints"
          className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Fingerprint Records</span>
        </Link>
        <div className="flex items-center gap-2">
          <Link
            to={`/fingerprints/compare?caseId=${record.caseId}&recordAId=${record.id}`}
            className="rounded-lg border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-3 py-1.5 text-xs text-[#00C8E8]"
          >
            Manual Comparison
          </Link>
          {canWrite && (
            <button
              type="button"
              onClick={handleDelete}
              className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-1.5 text-xs text-red-300 cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Archive</span>
            </button>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          Manual forensic examination only. Outcomes represent human examiner
          assessments and require qualified forensic review.
        </p>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-7 space-y-5">
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Fingerprint className="h-5 w-5 text-[#00C8E8]" />
                <h1 className="font-mono-tech text-base font-semibold text-[#00C8E8]">
                  {record.recordCode}
                </h1>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`rounded border px-2 py-0.5 text-[10px] ${getFingerprintCategoryBadgeClass(
                    record.category
                  )}`}
                >
                  {record.category}
                </span>
                <span
                  className={`rounded border px-2 py-0.5 text-[10px] ${getFingerprintStatusBadgeClass(
                    record.status
                  )}`}
                >
                  {record.status}
                </span>
              </div>
            </div>

            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <dt className="text-[#8293A5]">Collection Location</dt>
                <dd className="text-[#D8E2EA]">{record.collectionLocation}</dd>
              </div>
              <div>
                <dt className="text-[#8293A5]">Collected By</dt>
                <dd className="text-[#D8E2EA]">{record.collectedBy}</dd>
              </div>
              <div>
                <dt className="text-[#8293A5]">Collection Timestamp</dt>
                <dd className="text-[#D8E2EA]">
                  {formatDateTime(record.collectionDatetime)}
                </dd>
              </div>
              <div>
                <dt className="text-[#8293A5]">Case ID</dt>
                <dd className="font-mono-tech text-[11px] text-[#D8E2EA]">
                  {record.caseId}
                </dd>
              </div>
            </dl>
            <p className="text-xs text-[#D8E2EA] leading-relaxed">
              {record.description}
            </p>
          </section>

          {/* Image & Supporting Document */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Fingerprint Media &amp; Supporting Document
            </h2>

            {imagePreviewUrl ? (
              <div className="space-y-2">
                <img
                  src={imagePreviewUrl}
                  alt={record.recordCode}
                  className="max-h-80 rounded-lg border border-[rgba(110,150,180,0.2)] object-contain bg-[#050608] mx-auto"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-mono-tech text-[10px] text-[#8293A5]">
                    Image SHA-256: {record.imageSha256?.slice(0, 20)}...
                  </span>
                  <button
                    type="button"
                    onClick={() => handleDownloadBlob("image")}
                    className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] cursor-pointer"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download Image</span>
                  </button>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[#8293A5]">
                No fingerprint image uploaded yet.
              </p>
            )}

            {canWrite && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-[rgba(110,150,180,0.14)]">
                <label className="flex items-center gap-2 text-xs text-[#D8E2EA] cursor-pointer">
                  <Upload className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Upload Fingerprint Image:</span>
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp,.bmp,.tiff"
                    onChange={(e) => handleUploadImage(e.target.files?.[0])}
                    className="text-[11px] text-[#8293A5]"
                  />
                </label>
                <label className="flex items-center gap-2 text-xs text-[#D8E2EA] cursor-pointer">
                  <Upload className="h-3.5 w-3.5 text-[#00C8E8]" />
                  <span>Upload Supporting Doc:</span>
                  <input
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png,.txt"
                    onChange={(e) => handleUploadDocument(e.target.files?.[0])}
                    className="text-[11px] text-[#8293A5]"
                  />
                </label>
              </div>
            )}

            {record.hasSupportingDoc && (
              <div className="flex items-center justify-between rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs">
                <span className="flex items-center gap-2 text-[#D8E2EA]">
                  <FileText className="h-4 w-4 text-[#00C8E8]" />
                  <span>
                    Supporting Document (SHA-256:{" "}
                    {record.supportingDocSha256?.slice(0, 16)}...)
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => handleDownloadBlob("document")}
                  className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] px-2.5 py-1 text-[11px] text-[#00C8E8] cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Download</span>
                </button>
              </div>
            )}
          </section>
        </div>

        <div className="xl:col-span-5 space-y-5">
          <form
            onSubmit={handleSaveMetadata}
            className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4"
          >
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Examiner Notes &amp; Status
            </h2>
            <div className="space-y-1">
              <label className="block text-xs font-medium text-[#D8E2EA]">
                Examination Status
              </label>
              <select
                value={status}
                disabled={!canWrite}
                onChange={(e) => setStatus(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              >
                {FINGERPRINT_STATUSES.map((s) => (
                  <option key={s} value={s} className="bg-[#0B1018]">
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-1">
              <label className="block text-xs font-medium text-[#D8E2EA]">
                Examiner Notes
              </label>
              <textarea
                rows={4}
                disabled={!canWrite}
                value={notesText}
                onChange={(e) => setNotesText(e.target.value)}
                className="te-input w-full px-3 py-2 text-xs"
              />
            </div>
            {canWrite ? (
              <button
                type="submit"
                disabled={saving}
                className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {saving ? "Saving..." : "Save Examination Notes"}
              </button>
            ) : (
              <p className="text-xs text-amber-300">
                Read-only access: Restricted Reviewer cannot modify records.
              </p>
            )}
          </form>

          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              <History className="h-4 w-4 text-[#00C8E8]" />
              <span>Manual Comparison History ({comparisons.length})</span>
            </h2>
            {comparisons.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No manual comparisons recorded for this print yet.
              </p>
            ) : (
              <div className="space-y-2.5 max-h-72 overflow-y-auto">
                {comparisons.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] ${getFingerprintStatusBadgeClass(
                          c.reviewStatus
                        )}`}
                      >
                        {c.comparisonOutcome}
                      </span>
                      <span className="text-[10px] text-[#8293A5]">
                        {c.reviewStatus}
                      </span>
                    </div>
                    <p className="text-[#D8E2EA]">{c.observations}</p>
                    <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                      {formatDateTime(c.comparedAt)}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
