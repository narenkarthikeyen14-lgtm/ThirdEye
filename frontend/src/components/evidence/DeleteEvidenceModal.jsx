import { AlertCircle, AlertTriangle, Trash2, X } from "lucide-react";

/**
 * Confirmation modal for audited archival (soft-deletion) of an evidence record.
 */
export default function DeleteEvidenceModal({
  evidenceRecord,
  onConfirm,
  onCancel,
  deleting = false,
  error = "",
}) {
  if (!evidenceRecord) return null;

  const displayCode = evidenceRecord.evidenceCode || evidenceRecord.id;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="delete-evidence-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 px-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-md rounded-xl border border-[rgba(110,150,180,0.26)] bg-[#0D141E] p-5 sm:p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-red-500/40 bg-red-950/35 text-red-400">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="delete-evidence-title"
                className="text-base font-semibold text-[#D8E2EA]"
              >
                Archive Evidence Record
              </h2>
              <p className="font-mono-tech text-xs text-[#00C8E8]">
                {displayCode}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={deleting}
            onClick={onCancel}
            aria-label="Close archive confirmation"
            className="rounded-md p-1.5 text-[#8293A5] hover:bg-[#101D2B] hover:text-[#D8E2EA] disabled:opacity-50"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 space-y-2 text-xs text-[#8293A5] leading-relaxed">
          <p>
            Are you sure you want to archive (soft-delete){" "}
            <span className="font-medium text-[#D8E2EA]">
              {evidenceRecord.evidenceName}
            </span>{" "}
            ({evidenceRecord.originalFilename})?
          </p>
          <p className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] px-3 py-2 text-[11px]">
            The original binary in the evidence vault and append-only custody
            trail are preserved. Evidence ID{" "}
            <span className="font-mono-tech text-[#00C8E8]">
              {displayCode}
            </span>{" "}
            will never be reused.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-3 flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-950/35 px-3 py-2 text-xs text-red-300"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-400 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            disabled={deleting}
            onClick={onCancel}
            className="rounded-lg border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-4 py-2 text-xs font-medium text-[#D8E2EA] transition-colors hover:border-[rgba(110,150,180,0.4)] hover:bg-[#101D2B] cursor-pointer disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={onConfirm}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-red-500/50 bg-red-600/85 px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-red-600 cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>{deleting ? "Archiving..." : "Archive Evidence"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
