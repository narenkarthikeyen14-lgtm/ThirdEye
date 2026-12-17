import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  FileCheck2,
  Lock,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { listCases } from "../services/caseService";
import { useAuth } from "../context/AuthContext";
import { computeFileSha256, formatFileSize } from "../services/evidenceHash";
import {
  EVIDENCE_TYPES,
  MAX_EVIDENCE_UPLOAD_BYTES,
  inferEvidenceType,
  isSupportedEvidenceFile,
  previewNextEvidenceId,
  uploadEvidence,
  validateEvidenceInput,
} from "../services/evidenceService";

const ACCEPTED_EXTENSIONS =
  ".jpg,.jpeg,.png,.webp,.mp4,.mov,.avi,.pdf,.docx,.txt,.mp3,.wav";

/**
 * Forensic evidence upload page with extension and 100 MiB size validation,
 * live image preview, client-side SHA-256 preview, and authenticated multipart
 * upload to the backend Evidence Vault.
 */
export default function UploadEvidencePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const preselectedCaseId = searchParams.get("caseId") || "";
  const { user } = useAuth();

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(true);
  const [casesError, setCasesError] = useState("");
  const [casesReloadTick, setCasesReloadTick] = useState(0);

  const defaultUploader =
    user?.fullName ||
    user?.full_name ||
    user?.email ||
    user?.investigatorCode ||
    "Authenticated Investigator";

  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [sha256, setSha256] = useState("");
  const [hashing, setHashing] = useState(false);

  const [evidenceName, setEvidenceName] = useState("");
  const [evidenceType, setEvidenceType] = useState("Image");
  const [caseId, setCaseId] = useState("");
  const [description, setDescription] = useState("");
  const [collectionLocation, setCollectionLocation] = useState("");
  const [collectionDateTime, setCollectionDateTime] = useState(() =>
    new Date().toISOString().slice(0, 16)
  );

  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [saving, setSaving] = useState(false);

  const nextEvidenceId = previewNextEvidenceId();

  useEffect(() => {
    let active = true;

    Promise.resolve()
      .then(() => {
        if (!active) return null;
        setCasesLoading(true);
        setCasesError("");
        return listCases({ page: 1, pageSize: 100 });
      })
      .then((res) => {
        if (!active || !res) return;
        const items = Array.isArray(res.items) ? res.items : [];
        setCases(items);
        setCaseId((prev) => {
          if (prev && items.some((c) => c.id === prev)) return prev;
          const matched = items.find(
            (c) => c.id === preselectedCaseId || c.caseCode === preselectedCaseId
          );
          return matched ? matched.id : items[0]?.id || "";
        });
      })
      .catch((err) => {
        if (!active) return;
        setCasesError(
          err?.message || "Failed to load accessible cases from the backend."
        );
      })
      .finally(() => {
        if (active) setCasesLoading(false);
      });

    return () => {
      active = false;
    };
  }, [preselectedCaseId, casesReloadTick]);

  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  const clearSelectedFile = () => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setSelectedFile(null);
    setPreviewUrl("");
    setSha256("");
    setHashing(false);
  };

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    clearSelectedFile();
    setSubmitError("");

    if (!isSupportedEvidenceFile(file)) {
      setErrors((prev) => ({
        ...prev,
        file: "Unsupported file type. Allowed: JPG, JPEG, PNG, WEBP, MP4, MOV, AVI, PDF, DOCX, TXT, MP3, WAV.",
      }));
      return;
    }

    if (file.size <= 0) {
      setErrors((prev) => ({
        ...prev,
        file: "Evidence file cannot be empty.",
      }));
      return;
    }

    if (file.size > MAX_EVIDENCE_UPLOAD_BYTES) {
      setErrors((prev) => ({
        ...prev,
        file: "Evidence file exceeds the 100 MiB (104,857,600 bytes) upload limit.",
      }));
      return;
    }

    const suggestedType = inferEvidenceType(file.name);
    setSelectedFile(file);
    setEvidenceType(suggestedType);
    const autoFilledName = !evidenceName.trim();
    if (autoFilledName) {
      const baseName = file.name.replace(/\.[^.]+$/, "");
      setEvidenceName(baseName);
    }

    setErrors((prev) => ({
      ...prev,
      file: undefined,
      ...(autoFilledName ? { evidenceName: undefined } : {}),
    }));

    if (suggestedType === "Image") {
      setPreviewUrl(URL.createObjectURL(file));
    }

    setHashing(true);
    try {
      const digest = await computeFileSha256(file);
      setSha256(digest);
    } catch (err) {
      setSubmitError(err.message || "Failed to calculate SHA-256 digest.");
    } finally {
      setHashing(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving || hashing) return;
    setSubmitError("");

    const payload = {
      file: selectedFile,
      evidenceName,
      evidenceType,
      caseId,
      description,
      collectionLocation,
      collectionDateTime,
    };

    const validationErrors = validateEvidenceInput(payload);
    setErrors(validationErrors);
    if (Object.keys(validationErrors).length > 0) {
      return;
    }

    setSaving(true);
    try {
      const created = await uploadEvidence({
        file: selectedFile,
        caseId,
        evidenceName: evidenceName.trim(),
        description: description.trim(),
        collectionLocation: collectionLocation.trim(),
        collectionDateTime,
      });

      const codeLabel = created.evidenceCode || created.id;
      navigate(`/evidence/${created.id}`, {
        state: {
          feedback: `Evidence ${codeLabel} uploaded and sealed in the forensic vault.`,
          duplicateWarning: created.duplicateWarning || null,
        },
      });
    } catch (err) {
      const status = err?.status;
      if (status === 413) {
        setSubmitError(
          err.message ||
            "Evidence file exceeds the 100 MiB backend upload limit."
        );
      } else if (status === 403) {
        setSubmitError(
          err.message ||
            "You do not have permission to upload evidence to the selected case."
        );
      } else {
        setSubmitError(
          err?.message || "Failed to upload evidence file to the backend vault."
        );
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div>
        <Link
          to="/evidence"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#00C8E8] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to Evidence Repository</span>
        </Link>
        <h2 className="mt-1.5 text-xl font-semibold text-[#D8E2EA]">
          Upload Forensic Evidence
        </h2>
        <p className="mt-0.5 text-xs text-[#8293A5]">
          Original files are streamed byte-for-byte to the centralized Evidence
          Vault, sealed with server-side SHA-256, and logged in chain of custody.
        </p>
      </div>

      {/* Forensic vault notice */}
      <div className="flex items-start gap-2.5 rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0D141E] px-4 py-3 text-xs text-[#8293A5]">
        <ShieldAlert className="h-4 w-4 shrink-0 text-[#00C8E8] mt-0.5" />
        <p>
          <span className="font-semibold text-[#D8E2EA]">
            Centralized Evidence Vault:
          </span>{" "}
          Originals are preserved unchanged (max 100 MiB per upload). Client-side
          SHA-256 is shown as a pre-upload preview; the backend computes the
          authoritative SHA-256 digest while streaming into vault storage.
        </p>
      </div>

      {casesLoading ? (
        <div className="rounded-xl border border-[rgba(110,150,180,0.2)] bg-[#0D141E] p-6 text-center text-xs text-[#8293A5]">
          Loading accessible cases...
        </div>
      ) : casesError ? (
        <div
          role="alert"
          className="rounded-xl border border-red-500/40 bg-red-950/30 p-6 text-center space-y-3"
        >
          <p className="text-sm font-semibold text-red-300">
            Unable to Load Accessible Cases
          </p>
          <p className="text-xs text-red-200/80">{casesError}</p>
          <button
            type="button"
            onClick={() => setCasesReloadTick((n) => n + 1)}
            className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      ) : cases.length === 0 ? (
        <div className="rounded-xl border border-[rgba(110,150,180,0.2)] bg-[#0D141E] p-6 text-center">
          <p className="text-sm font-semibold text-[#D8E2EA]">
            No Registered Cases Available
          </p>
          <p className="mt-1 text-xs text-[#8293A5]">
            Evidence must be associated with an existing Case ID. Register a
            case first before uploading evidence.
          </p>
          <Link
            to="/cases/new"
            className="te-btn-primary mt-4 inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold"
          >
            <span>Register New Case</span>
          </Link>
        </div>
      ) : (
        <form
          onSubmit={handleSubmit}
          noValidate
          className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 sm:p-6 space-y-6"
        >
          {/* Auto-generated Evidence ID strip */}
          <div className="flex flex-col gap-2 rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <span className="flex items-center gap-1.5 text-xs font-medium text-[#8293A5]">
                <Lock className="h-3.5 w-3.5 text-[#00C8E8]" />
                <span>Automatic Evidence ID (Assigned on Save)</span>
              </span>
              <p className="font-mono-tech mt-1 text-base font-semibold text-[#00C8E8]">
                {nextEvidenceId}
              </p>
            </div>
            <span className="font-mono-tech self-start sm:self-center rounded border border-[rgba(110,150,180,0.22)] bg-[#101D2B] px-2.5 py-1 text-[10px] uppercase tracking-wider text-[#8293A5]">
              IMMUTABLE SEQUENCE // NON-EDITABLE
            </span>
          </div>

          {/* Evidence File Picker & Preview */}
          <div className="space-y-2">
            <label
              htmlFor="evidence-file-input"
              className="block text-xs font-medium text-[#D8E2EA]"
            >
              Evidence File <span className="text-[#00C8E8]">*</span>
            </label>

            {!selectedFile ? (
              <label
                htmlFor="evidence-file-input"
                className={`flex flex-col items-center justify-center rounded-xl border border-dashed px-4 py-8 text-center transition-colors cursor-pointer ${
                  errors.file
                    ? "border-red-500/65 bg-red-950/10"
                    : "border-[rgba(110,150,180,0.32)] bg-[#0B1018] hover:border-[#00C8E8]/60 hover:bg-[#101D2B]/60"
                }`}
              >
                <Upload className="h-7 w-7 text-[#00C8E8]" />
                <p className="mt-2.5 text-xs sm:text-sm font-medium text-[#D8E2EA]">
                  Select an original evidence file from your workstation
                </p>
                <p className="mt-1 font-mono-tech text-[11px] text-[#8293A5]">
                  Images (JPG, JPEG, PNG, WEBP) • Video (MP4, MOV, AVI) • Docs
                  (PDF, DOCX, TXT) • Audio (MP3, WAV)
                </p>
                <input
                  id="evidence-file-input"
                  type="file"
                  accept={ACCEPTED_EXTENSIONS}
                  onChange={handleFileChange}
                  className="sr-only"
                />
              </label>
            ) : (
              <div className="rounded-xl border border-[rgba(0,200,232,0.35)] bg-[#0B1018] p-4 space-y-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#101D2B] text-[#00C8E8]">
                      <FileCheck2 className="h-5 w-5" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#D8E2EA]">
                        {selectedFile.name}
                      </p>
                      <p className="font-mono-tech text-xs text-[#8293A5]">
                        Size: {formatFileSize(selectedFile.size)} (
                        {selectedFile.size.toLocaleString()} bytes)
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={clearSelectedFile}
                    className="inline-flex items-center gap-1.5 self-start sm:self-center rounded-lg border border-red-500/40 bg-red-950/30 px-3 py-1.5 text-xs font-medium text-red-300 hover:bg-red-950/50 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Remove File</span>
                  </button>
                </div>

                {/* Live SHA-256 Digest */}
                <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0D141E] px-3.5 py-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[#8293A5]">
                      Original File SHA-256 Digest:
                    </span>
                    {!hashing && sha256 && (
                      <span className="inline-flex items-center gap-1 font-mono-tech text-[10px] text-[#00C8E8]">
                        <CheckCircle2 className="h-3 w-3" />
                        HASH COMPUTED
                      </span>
                    )}
                  </div>
                  <p className="font-mono-tech mt-1 break-all text-[11px] text-[#00C8E8]">
                    {hashing
                      ? "Computing SHA-256 hash of unmodified bytes..."
                      : sha256 || "Pending"}
                  </p>
                </div>

                {/* Safe Image Upload Preview */}
                {previewUrl && (
                  <div className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#050608] p-3">
                    <p className="font-mono-tech mb-2 text-[10px] uppercase tracking-wider text-[#8293A5]">
                      Read-Only Image Preview
                    </p>
                    <img
                      src={previewUrl}
                      alt="Selected evidence preview"
                      className="max-h-64 w-auto mx-auto rounded border border-[rgba(110,150,180,0.18)] object-contain"
                    />
                  </div>
                )}
              </div>
            )}

            {errors.file && (
              <p
                role="alert"
                className="flex items-center gap-1.5 text-xs text-red-400"
              >
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                <span>{errors.file}</span>
              </p>
            )}
          </div>

          {/* Metadata Form Grid */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {/* Evidence Name */}
            <div className="space-y-1.5">
              <label
                htmlFor="evidence-name"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Evidence Name <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="evidence-name"
                type="text"
                placeholder="e.g., Gate 2 CCTV Frame Capture"
                value={evidenceName}
                onChange={(e) => {
                  setEvidenceName(e.target.value);
                  setErrors((prev) => ({ ...prev, evidenceName: undefined }));
                }}
                aria-invalid={Boolean(errors.evidenceName)}
                className="te-input w-full px-3.5 py-2.5 text-sm"
              />
              {errors.evidenceName && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.evidenceName}</span>
                </p>
              )}
            </div>

            {/* Evidence Type */}
            <div className="space-y-1.5">
              <label
                htmlFor="evidence-type"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Evidence Type <span className="text-[#00C8E8]">*</span>
              </label>
              <select
                id="evidence-type"
                value={evidenceType}
                onChange={(e) => setEvidenceType(e.target.value)}
                aria-invalid={Boolean(errors.evidenceType)}
                className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer"
              >
                {EVIDENCE_TYPES.map((type) => (
                  <option key={type} value={type} className="bg-[#0B1018]">
                    {type}
                  </option>
                ))}
              </select>
              {errors.evidenceType && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.evidenceType}</span>
                </p>
              )}
            </div>

            {/* Associated Case ID */}
            <div className="space-y-1.5">
              <label
                htmlFor="associated-case-id"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Associated Case ID <span className="text-[#00C8E8]">*</span>
              </label>
              <select
                id="associated-case-id"
                value={caseId}
                onChange={(e) => {
                  setCaseId(e.target.value);
                  setErrors((prev) => ({ ...prev, caseId: undefined }));
                }}
                aria-invalid={Boolean(errors.caseId)}
                className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer"
              >
                <option value="" className="bg-[#0B1018]">
                  Select a registered Case...
                </option>
                {cases.map((c) => (
                  <option key={c.id} value={c.id} className="bg-[#0B1018]">
                    {c.caseCode || c.id} — {c.title}
                  </option>
                ))}
              </select>
              {errors.caseId && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.caseId}</span>
                </p>
              )}
            </div>

            {/* Uploaded By */}
            <div className="space-y-1.5">
              <label
                htmlFor="uploaded-by"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Uploaded By <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="uploaded-by"
                type="text"
                value={defaultUploader}
                readOnly
                className="te-input w-full px-3.5 py-2.5 text-sm opacity-80 cursor-not-allowed"
              />
            </div>

            {/* Collection Location */}
            <div className="space-y-1.5">
              <label
                htmlFor="collection-location"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Collection Location <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="collection-location"
                type="text"
                placeholder="e.g., Security Control Room, Terminal 2"
                value={collectionLocation}
                onChange={(e) => {
                  setCollectionLocation(e.target.value);
                  setErrors((prev) => ({
                    ...prev,
                    collectionLocation: undefined,
                  }));
                }}
                aria-invalid={Boolean(errors.collectionLocation)}
                className="te-input w-full px-3.5 py-2.5 text-sm"
              />
              {errors.collectionLocation && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.collectionLocation}</span>
                </p>
              )}
            </div>

            {/* Collection Date and Time */}
            <div className="space-y-1.5">
              <label
                htmlFor="collection-datetime"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Collection Date and Time{" "}
                <span className="text-[#00C8E8]">*</span>
              </label>
              <input
                id="collection-datetime"
                type="datetime-local"
                value={collectionDateTime}
                onChange={(e) => {
                  setCollectionDateTime(e.target.value);
                  setErrors((prev) => ({
                    ...prev,
                    collectionDateTime: undefined,
                  }));
                }}
                aria-invalid={Boolean(errors.collectionDateTime)}
                className="te-input w-full px-3.5 py-2.5 text-sm"
              />
              {errors.collectionDateTime && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.collectionDateTime}</span>
                </p>
              )}
            </div>

            {/* Evidence Description */}
            <div className="md:col-span-2 space-y-1.5">
              <label
                htmlFor="evidence-description"
                className="block text-xs font-medium text-[#D8E2EA]"
              >
                Evidence Description <span className="text-[#00C8E8]">*</span>
              </label>
              <textarea
                id="evidence-description"
                rows={3}
                placeholder="Describe source device, acquisition method, and relevance to the investigation..."
                value={description}
                onChange={(e) => {
                  setDescription(e.target.value);
                  setErrors((prev) => ({ ...prev, description: undefined }));
                }}
                aria-invalid={Boolean(errors.description)}
                className="te-input w-full px-3.5 py-2.5 text-sm leading-relaxed"
              />
              {errors.description && (
                <p
                  role="alert"
                  className="flex items-center gap-1.5 text-xs text-red-400"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{errors.description}</span>
                </p>
              )}
            </div>
          </div>

          {submitError && (
            <p
              role="alert"
              className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-950/30 px-3.5 py-2.5 text-xs text-red-300"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{submitError}</span>
            </p>
          )}

          {/* Actions */}
          <div className="flex flex-col-reverse gap-3 border-t border-[rgba(110,150,180,0.14)] pt-5 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-[11px] text-[#8293A5]">
              Matching SHA-256 proves identical byte content, not authenticity
              or lawful collection.
            </p>
            <div className="flex flex-col-reverse gap-2.5 sm:flex-row sm:shrink-0">
              <Link
                to="/evidence"
                className="inline-flex items-center justify-center rounded-lg border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-4 py-2 text-xs sm:text-sm font-medium text-[#D8E2EA] hover:bg-[#101D2B]"
              >
                Cancel
              </Link>
              <button
                type="submit"
                disabled={saving || hashing}
                className="te-btn-primary inline-flex items-center justify-center gap-2 px-5 py-2 text-xs sm:text-sm font-semibold disabled:opacity-60 cursor-pointer"
              >
                <Upload className="h-4 w-4" />
                <span>
                  {saving ? "Saving Evidence..." : "Save Evidence"}
                </span>
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}
