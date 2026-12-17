import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import CaseForm from "../components/cases/CaseForm";
import { createCase, getCaseById, updateCase } from "../services/caseService";

/**
 * Page wrapper for creating a new case (/cases/new) or editing an existing
 * case (/cases/:caseId/edit).
 */
export default function CaseFormPage({ mode = "create" }) {
  const { caseId } = useParams();
  const navigate = useNavigate();

  const isEdit = mode === "edit";
  const [existingCase, setExistingCase] = useState(null);
  const [loading, setLoading] = useState(isEdit);
  const [loadError, setLoadError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");

  useEffect(() => {
    if (!isEdit || !caseId) {
      return;
    }

    let active = true;
    Promise.resolve()
      .then(() => {
        if (active) {
          setLoading(true);
          setLoadError("");
        }
        return getCaseById(caseId);
      })
      .then((record) => {
        if (active) setExistingCase(record);
      })
      .catch((err) => {
        if (active) {
          setLoadError(err?.message || "Failed to load case record.");
          setExistingCase(null);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [caseId, isEdit]);

  if (isEdit && loading) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center text-xs font-mono-tech uppercase tracking-wider text-[#00C8E8]">
        Loading Case Record...
      </div>
    );
  }

  if (isEdit && (!existingCase || loadError)) {
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-6 text-center">
        <h2 className="text-lg font-semibold text-[#D8E2EA]">
          {loadError ? "Unable to Load Case Record" : "Case Record Not Found"}
        </h2>
        <p className="mt-1.5 text-xs text-[#8293A5]">
          {loadError || `No accessible case matches ID (${caseId}).`}
        </p>
        <Link
          to="/cases"
          className="te-btn-primary mt-5 inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          <span>Return to Case Management</span>
        </Link>
      </div>
    );
  }

  const handleSave = async (values) => {
    if (submitting) return;
    setSubmitting(true);
    setSubmitError("");

    try {
      if (isEdit) {
        const updated = await updateCase(caseId, values);
        navigate(`/cases/${updated.id}`, {
          state: {
            feedback: `Case ${updated.caseCode} updated successfully.`,
          },
        });
        return;
      }

      const created = await createCase(values);
      navigate(`/cases/${created.id}`, {
        state: {
          feedback: `Case ${created.caseCode} registered successfully.`,
        },
      });
    } catch (err) {
      setSubmitError(err?.message || "Failed to save case.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = () => {
    if (isEdit && caseId) {
      navigate(`/cases/${caseId}`);
    } else {
      navigate("/cases");
    }
  };

  const displayCode = existingCase?.caseCode || caseId;

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link
            to={isEdit ? `/cases/${caseId}` : "/cases"}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[#00C8E8] hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>{isEdit ? `Back to ${displayCode}` : "Back to All Cases"}</span>
          </Link>
          <h2 className="mt-1.5 text-xl font-semibold text-[#D8E2EA]">
            {isEdit ? `Edit Case ${displayCode}` : "Register New Case"}
          </h2>
          <p className="mt-0.5 text-xs text-[#8293A5]">
            {isEdit
              ? "Update case metadata, priority, lead investigator, or investigation status. Changes are audit-logged."
              : "Complete all required fields to register a new investigation case with an automatic Case ID."}
          </p>
        </div>
      </div>

      <CaseForm
        key={existingCase?.id || mode}
        mode={mode}
        initialCase={existingCase}
        onSave={handleSave}
        onCancel={handleCancel}
        submitting={submitting}
        submitError={submitError}
      />
    </div>
  );
}
