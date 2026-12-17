import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, Dna, ShieldAlert } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { listCases } from "../services/caseService";
import { listEvidence } from "../services/evidenceService";
import { DNA_SAMPLE_TYPES, createDnaRecord } from "../services/dnaService";
import { isValidUuid } from "../utils/uuid";

export default function RegisterDnaPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const rawCaseId = searchParams.get("caseId") || "";
  const rawEvidenceId = searchParams.get("evidenceId") || "";
  const initialCaseId = isValidUuid(rawCaseId) ? rawCaseId : "";
  const initialEvidenceId = isValidUuid(rawEvidenceId) ? rawEvidenceId : "";

  const [cases, setCases] = useState([]);
  const [evidenceList, setEvidenceList] = useState([]);
  const [caseId, setCaseId] = useState(initialCaseId);
  const [evidenceId, setEvidenceId] = useState(initialEvidenceId);
  const [sampleType, setSampleType] = useState("Blood");
  const [collectionLocation, setCollectionLocation] = useState("");
  const [collectionDatetime, setCollectionDatetime] = useState(() =>
    new Date().toISOString().slice(0, 16)
  );
  const [collectedBy, setCollectedBy] = useState(
    user?.full_name || user?.official_email || ""
  );
  const [laboratoryName, setLaboratoryName] = useState("");
  const [laboratoryRefNumber, setLaboratoryRefNumber] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    listCases({ page: 1, pageSize: 100 })
      .then((res) => setCases(res?.items || []))
      .catch(() => setCases([]));
  }, []);

  useEffect(() => {
    if (!caseId) {
      Promise.resolve().then(() => setEvidenceList([]));
      return;
    }
    listEvidence({ caseId, page: 1, pageSize: 100 })
      .then((res) => setEvidenceList(res?.items || []))
      .catch(() => setEvidenceList([]));
  }, [caseId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    if (!caseId) {
      setError("Please select an authorized case.");
      return;
    }
    if (
      !collectionLocation.trim() ||
      !collectedBy.trim() ||
      !laboratoryName.trim() ||
      !description.trim()
    ) {
      setError(
        "Collection location, collector, laboratory name, and description are required."
      );
      return;
    }

    setSubmitting(true);
    try {
      const created = await createDnaRecord({
        caseId,
        evidenceId: evidenceId || null,
        sampleType,
        collectionLocation: collectionLocation.trim(),
        collectionDatetime: new Date(collectionDatetime).toISOString(),
        collectedBy: collectedBy.trim(),
        laboratoryName: laboratoryName.trim(),
        laboratoryRefNumber: laboratoryRefNumber.trim() || null,
        description: description.trim(),
      });
      navigate(`/dna-records/${created.id}`);
    } catch (err) {
      setError(err?.message || "Failed to register DNA record.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Link
        to="/dna-records"
        className="inline-flex items-center gap-1.5 text-xs text-[#00C8E8] hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        <span>Back to DNA Records</span>
      </Link>

      <div className="rounded-xl border border-[rgba(0,200,232,0.3)] bg-[#0B1018] px-4 py-3 flex items-start gap-2.5 text-xs text-[#D8E2EA]">
        <ShieldAlert className="h-4 w-4 text-[#00C8E8] shrink-0 mt-0.5" />
        <p>
          Biological sample records are persisted in PostgreSQL via FastAPI and
          linked by case UUID.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 space-y-4"
      >
        <div className="flex items-center gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
          <Dna className="h-5 w-5 text-[#00C8E8]" />
          <h1 className="text-base font-semibold text-[#D8E2EA]">
            Register Biological DNA Sample Record
          </h1>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Case *
            </label>
            <select
              value={caseId}
              onChange={(e) => {
                setCaseId(e.target.value);
                setEvidenceId("");
              }}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                Select case...
              </option>
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-[#0B1018]">
                  {c.caseCode} — {c.title}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Linked Evidence (Optional)
            </label>
            <select
              value={evidenceId}
              onChange={(e) => setEvidenceId(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              <option value="" className="bg-[#0B1018]">
                None
              </option>
              {evidenceList.map((ev) => (
                <option key={ev.id} value={ev.id} className="bg-[#0B1018]">
                  {ev.evidenceCode} — {ev.originalFilename}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Sample Type *
            </label>
            <select
              value={sampleType}
              onChange={(e) => setSampleType(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            >
              {DNA_SAMPLE_TYPES.map((t) => (
                <option key={t} value={t} className="bg-[#0B1018]">
                  {t}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Collection Date/Time *
            </label>
            <input
              type="datetime-local"
              value={collectionDatetime}
              onChange={(e) => setCollectionDatetime(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            />
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Collection Location *
            </label>
            <input
              type="text"
              value={collectionLocation}
              onChange={(e) => setCollectionLocation(e.target.value)}
              placeholder="e.g., Entry door handle swab"
              className="te-input w-full px-3 py-2 text-xs"
            />
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Collected By *
            </label>
            <input
              type="text"
              value={collectedBy}
              onChange={(e) => setCollectedBy(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            />
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Laboratory Name *
            </label>
            <input
              type="text"
              value={laboratoryName}
              onChange={(e) => setLaboratoryName(e.target.value)}
              placeholder="e.g., State Forensic Science Laboratory"
              className="te-input w-full px-3 py-2 text-xs"
            />
          </div>

          <div className="space-y-1">
            <label className="block text-xs font-medium text-[#D8E2EA]">
              Laboratory Reference # (Optional)
            </label>
            <input
              type="text"
              value={laboratoryRefNumber}
              onChange={(e) => setLaboratoryRefNumber(e.target.value)}
              className="te-input w-full px-3 py-2 text-xs"
            />
          </div>
        </div>

        <div className="space-y-1">
          <label className="block text-xs font-medium text-[#D8E2EA]">
            Sample Description *
          </label>
          <textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe biological sample condition, swabbing method, and chain notes..."
            className="te-input w-full px-3 py-2 text-xs"
          />
        </div>

        {error && (
          <p role="alert" className="text-xs text-red-400">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="te-btn-primary w-full py-2.5 text-xs font-semibold cursor-pointer disabled:opacity-50"
        >
          {submitting ? "Registering DNA Sample..." : "Register DNA Sample"}
        </button>
      </form>
    </div>
  );
}
