import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Dna,
  Download,
  FileText,
  History,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { canPerformWriteAction } from "../utils/permissions";
import { formatFileSize } from "../services/evidenceHash";
import {
  DNA_PROFILE_TYPES,
  DNA_REPORT_STATUSES,
  createDnaProfile,
  deleteDnaRecord,
  downloadDnaLabReportBlob,
  getDnaRecordById,
  listDnaComparisons,
  updateDnaRecord,
  uploadDnaLabReport,
} from "../services/dnaService";
import {
  getDnaSampleBadgeClass,
  getDnaStatusBadgeClass,
} from "../components/dna/dnaBadges";
import { formatDateTime } from "../components/cases/caseBadges";

export default function DnaDetailsPage() {
  const { recordId } = useParams();
  const navigate = useNavigate();
  const { user, hasPermission } = useAuth();
  const canWrite = canPerformWriteAction(user, hasPermission, "biometrics:dna");

  const [record, setRecord] = useState(null);
  const [comparisons, setComparisons] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [reportStatus, setReportStatus] = useState("");
  const [savingStatus, setSavingStatus] = useState(false);

  // Lab report upload state
  const [reportTitle, setReportTitle] = useState("");
  const [labName, setLabName] = useState("");
  const [labRef, setLabRef] = useState("");
  const [reportFile, setReportFile] = useState(null);
  const [uploadingReport, setUploadingReport] = useState(false);

  // Profile summary creation state (lab_report_id is nullable)
  const [selectedLabReportId, setSelectedLabReportId] = useState("");
  const [profileLabel, setProfileLabel] = useState("");
  const [profileType, setProfileType] = useState("Autosomal STR");
  const [examinerSummary, setExaminerSummary] = useState("");
  const [creatingProfile, setCreatingProfile] = useState(false);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [detail, compRes] = await Promise.all([
        getDnaRecordById(recordId),
        listDnaComparisons(recordId).catch(() => ({ items: [] })),
      ]);
      setRecord(detail);
      setReportStatus(detail.reportStatus);
      setLabName(detail.laboratoryName || "");
      setComparisons(compRes.items || []);
    } catch (err) {
      setError(err?.message || "Failed to load DNA record.");
    } finally {
      setLoading(false);
    }
  }, [recordId]);

  useEffect(() => {
    Promise.resolve().then(() => loadDetail());
  }, [loadDetail]);

  const handleUpdateStatus = async (e) => {
    e.preventDefault();
    if (!canWrite || !record) return;
    setSavingStatus(true);
    setError("");
    try {
      await updateDnaRecord(record.id, { reportStatus });
      await loadDetail();
      setNotice("DNA record status updated.");
    } catch (err) {
      setError(err?.message || "Failed to update DNA status.");
    } finally {
      setSavingStatus(false);
    }
  };

  const handleUploadLabReport = async (e) => {
    e.preventDefault();
    if (!canWrite || !record) return;
    if (!reportTitle.trim() || !labName.trim() || !reportFile) {
      setError("Report title, laboratory name, and PDF file are required.");
      return;
    }
    if (!reportFile.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF laboratory reports are accepted.");
      return;
    }
    setUploadingReport(true);
    setError("");
    setNotice("");
    try {
      await uploadDnaLabReport(record.id, {
        reportTitle: reportTitle.trim(),
        laboratoryName: labName.trim(),
        laboratoryRefNumber: labRef.trim() || null,
        file: reportFile,
      });
      setReportTitle("");
      setLabRef("");
      setReportFile(null);
      await loadDetail();
      setNotice("DNA laboratory report uploaded to vault.");
    } catch (err) {
      setError(err?.message || "Failed to upload DNA laboratory report.");
    } finally {
      setUploadingReport(false);
    }
  };

  const handleDownloadLabReport = async (rep) => {
    try {
      const { blob, filename } = await downloadDnaLabReportBlob(rep.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename || rep.originalFilename || "dna-lab-report.pdf";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err?.message || "Failed to download laboratory report.");
    }
  };

  const handleCreateProfile = async (e) => {
    e.preventDefault();
    if (!canWrite || !record) return;
    if (!profileLabel.trim() || !examinerSummary.trim()) {
      setError("Profile label and examiner summary are required.");
      return;
    }
    setCreatingProfile(true);
    setError("");
    setNotice("");
    try {
      await createDnaProfile(record.id, {
        labReportId: selectedLabReportId || null,
        profileLabel: profileLabel.trim(),
        profileType,
        examinerSummary: examinerSummary.trim(),
      });
      setProfileLabel("");
      setExaminerSummary("");
      setSelectedLabReportId("");
      await loadDetail();
      setNotice("DNA profile summary added.");
    } catch (err) {
      setError(err?.message || "Failed to create DNA profile summary.");
    } finally {
      setCreatingProfile(false);
    }
  };

  const handleDelete = async () => {
    if (!canWrite || !record) return;
    try {
      await deleteDnaRecord(record.id);
      navigate("/dna-records");
    } catch (err) {
      setError(err?.message || "Failed to archive DNA record.");
    }
  };

  if (loading) {
    return (
      <div className="p-8 text-center text-xs text-[#00C8E8]">
        Loading DNA sample record...
      </div>
    );
  }

  if (!record) {
    return (
      <div className="p-8 text-center space-y-3">
        <p className="text-sm text-red-400">{error || "DNA record not found."}</p>
        <Link to="/dna-records" className="text-xs text-[#00C8E8] hover:underline">
          ← Back to DNA Records
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/dna-records"
          className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Back to DNA Records</span>
        </Link>
        <div className="flex items-center gap-2">
          <Link
            to={`/dna-records/compare?caseId=${record.caseId}`}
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
          Profile summaries store examiner-authored text only (no raw STR
          vectors). Manual comparisons require qualified forensic review.
        </p>
      </div>

      {error && <p className="text-xs text-red-400">{error}</p>}
      {notice && <p className="text-xs text-[#00C8E8]">{notice}</p>}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-7 space-y-5">
          {/* Metadata */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
              <div className="flex items-center gap-2">
                <Dna className="h-5 w-5 text-[#00C8E8]" />
                <h1 className="font-mono-tech text-base font-semibold text-[#00C8E8]">
                  {record.recordCode}
                </h1>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`rounded border px-2 py-0.5 text-[10px] ${getDnaSampleBadgeClass(
                    record.sampleType
                  )}`}
                >
                  {record.sampleType}
                </span>
                <span
                  className={`rounded border px-2 py-0.5 text-[10px] ${getDnaStatusBadgeClass(
                    record.reportStatus
                  )}`}
                >
                  {record.reportStatus}
                </span>
              </div>
            </div>

            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <dt className="text-[#8293A5]">Laboratory</dt>
                <dd className="text-[#D8E2EA]">{record.laboratoryName}</dd>
              </div>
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
            </dl>
            <p className="text-xs text-[#D8E2EA]">{record.description}</p>
          </section>

          {/* Lab Reports */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Laboratory PDF Reports ({record.labReports.length})
            </h2>
            {record.labReports.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No laboratory reports uploaded yet.
              </p>
            ) : (
              <div className="space-y-2">
                {record.labReports.map((rep) => (
                  <div
                    key={rep.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div className="space-y-0.5">
                      <p className="flex items-center gap-1.5 font-medium text-[#D8E2EA]">
                        <FileText className="h-3.5 w-3.5 text-[#00C8E8]" />
                        <span>{rep.reportTitle}</span>
                      </p>
                      <p className="text-[11px] text-[#8293A5]">
                        {rep.laboratoryName} • {rep.originalFilename} (
                        {formatFileSize(rep.fileSizeBytes)})
                      </p>
                      <p className="font-mono-tech text-[10px] text-[#5B6D80]">
                        SHA-256: {rep.sha256Hash.slice(0, 18)}...
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleDownloadLabReport(rep)}
                      className="inline-flex items-center gap-1 rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2.5 py-1 text-[11px] text-[#00C8E8] cursor-pointer"
                    >
                      <Download className="h-3.5 w-3.5" />
                      <span>Download PDF</span>
                    </button>
                  </div>
                ))}
              </div>
            )}

            {canWrite && (
              <form
                onSubmit={handleUploadLabReport}
                className="border-t border-[rgba(110,150,180,0.14)] pt-4 space-y-3"
              >
                <p className="text-xs font-medium text-[#D8E2EA]">
                  Upload New Laboratory Report (PDF)
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    type="text"
                    value={reportTitle}
                    onChange={(e) => setReportTitle(e.target.value)}
                    placeholder="Report Title *"
                    className="te-input px-3 py-2 text-xs"
                  />
                  <input
                    type="text"
                    value={labName}
                    onChange={(e) => setLabName(e.target.value)}
                    placeholder="Laboratory Name *"
                    className="te-input px-3 py-2 text-xs"
                  />
                  <input
                    type="text"
                    value={labRef}
                    onChange={(e) => setLabRef(e.target.value)}
                    placeholder="Lab Ref # (optional)"
                    className="te-input px-3 py-2 text-xs"
                  />
                  <label className="flex items-center gap-2 text-xs text-[#8293A5]">
                    <Upload className="h-3.5 w-3.5 text-[#00C8E8]" />
                    <input
                      type="file"
                      accept=".pdf"
                      onChange={(e) => setReportFile(e.target.files?.[0] || null)}
                      className="text-[11px]"
                    />
                  </label>
                </div>
                <button
                  type="submit"
                  disabled={uploadingReport}
                  className="te-btn-primary px-4 py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  {uploadingReport ? "Uploading..." : "Upload Lab Report PDF"}
                </button>
              </form>
            )}
          </section>
        </div>

        <div className="xl:col-span-5 space-y-5">
          {/* Status */}
          <form
            onSubmit={handleUpdateStatus}
            className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3"
          >
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              Report Workflow Status
            </h2>
            <select
              value={reportStatus}
              disabled={!canWrite}
              onChange={(e) => setReportStatus(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {DNA_REPORT_STATUSES.map((s) => (
                <option key={s} value={s} className="bg-[#0B1018]">
                  {s}
                </option>
              ))}
            </select>
            {canWrite && (
              <button
                type="submit"
                disabled={savingStatus}
                className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {savingStatus ? "Updating..." : "Update Status"}
              </button>
            )}
          </form>

          {/* Profiles */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              DNA Profile Summaries ({record.profiles.length})
            </h2>
            {record.profiles.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No profile summaries recorded yet.
              </p>
            ) : (
              <div className="space-y-2">
                {record.profiles.map((p) => (
                  <div
                    key={p.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#D8E2EA]">
                        {p.profileLabel}
                      </span>
                      <span className="font-mono-tech text-[10px] text-[#00C8E8]">
                        {p.profileType}
                      </span>
                    </div>
                    <p className="text-[#8293A5]">{p.examinerSummary}</p>
                    <p className="text-[10px] text-[#5B6D80]">
                      {p.labReportId ? "Linked to Lab Report" : "No Lab Report Linked"} •{" "}
                      {p.reviewStatus}
                    </p>
                  </div>
                ))}
              </div>
            )}

            {canWrite && (
              <form
                onSubmit={handleCreateProfile}
                className="border-t border-[rgba(110,150,180,0.14)] pt-3 space-y-2.5"
              >
                <p className="text-xs font-medium text-[#D8E2EA]">
                  Add Profile Summary
                </p>
                <input
                  type="text"
                  value={profileLabel}
                  onChange={(e) => setProfileLabel(e.target.value)}
                  placeholder="Profile Label (e.g., Sample-A Autosomal) *"
                  className="te-input w-full px-3 py-2 text-xs"
                />
                <select
                  value={profileType}
                  onChange={(e) => setProfileType(e.target.value)}
                  className="te-input w-full px-3 py-2 text-xs"
                >
                  {DNA_PROFILE_TYPES.map((t) => (
                    <option key={t} value={t} className="bg-[#0B1018]">
                      {t}
                    </option>
                  ))}
                </select>
                <select
                  value={selectedLabReportId}
                  onChange={(e) => setSelectedLabReportId(e.target.value)}
                  className="te-input w-full px-3 py-2 text-xs"
                >
                  <option value="" className="bg-[#0B1018]">
                    Lab Report (Optional)
                  </option>
                  {record.labReports.map((rep) => (
                    <option key={rep.id} value={rep.id} className="bg-[#0B1018]">
                      {rep.reportTitle}
                    </option>
                  ))}
                </select>
                <textarea
                  rows={2}
                  value={examinerSummary}
                  onChange={(e) => setExaminerSummary(e.target.value)}
                  placeholder="Examiner summary (no raw STR vectors) *"
                  className="te-input w-full px-3 py-2 text-xs"
                />
                <button
                  type="submit"
                  disabled={creatingProfile}
                  className="te-btn-primary w-full py-2 text-xs font-semibold cursor-pointer disabled:opacity-50"
                >
                  {creatingProfile ? "Adding..." : "Add Profile Summary"}
                </button>
              </form>
            )}
          </section>

          {/* Manual Comparison History */}
          <section className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 space-y-3">
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
              <History className="h-4 w-4 text-[#00C8E8]" />
              <span>Manual Comparison History ({comparisons.length})</span>
            </h2>
            {comparisons.length === 0 ? (
              <p className="text-xs text-[#8293A5]">
                No manual comparisons recorded yet.
              </p>
            ) : (
              <div className="space-y-2">
                {comparisons.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] ${getDnaStatusBadgeClass(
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
