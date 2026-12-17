import { useEffect, useState } from "react";
import { AlertCircle, Lock, Save, X } from "lucide-react";
import {
  ALL_CASE_STATUSES,
  CASE_CATEGORIES,
  CASE_PRIORITIES,
  INITIAL_CASE_STATUSES,
  getEligibleInvestigators,
  previewNextCaseId,
  validateCaseInput,
} from "../../services/caseService";

function getInitialValues(initialCase) {
  if (initialCase) {
    return {
      title: initialCase.title || "",
      category: initialCase.category || CASE_CATEGORIES[2],
      incidentDate: initialCase.incidentDate || "",
      incidentTime: initialCase.incidentTime || "",
      incidentLocation: initialCase.incidentLocation || "",
      district: initialCase.district || "",
      state: initialCase.state || "Karnataka",
      description: initialCase.description || "",
      leadInvestigatorId: initialCase.leadInvestigatorId || "",
      priority: initialCase.priority || "Medium",
      status: initialCase.status || "Open",
    };
  }

  return {
    title: "",
    category: "Cybercrime",
    incidentDate: new Date().toISOString().slice(0, 10),
    incidentTime: "",
    incidentLocation: "",
    district: "",
    state: "Karnataka",
    description: "",
    leadInvestigatorId: "",
    priority: "Medium",
    status: "Open",
  };
}

/**
 * Reusable validated form for registering a new case or editing an existing case.
 * Case ID is strictly read-only and allocated by PostgreSQL seq_case_code.
 */
export default function CaseForm({
  mode = "create",
  initialCase = null,
  onSave,
  onCancel,
  submitting = false,
  submitError = "",
}) {
  const [values, setValues] = useState(() => getInitialValues(initialCase));
  const [errors, setErrors] = useState({});
  const [submitted, setSubmitted] = useState(false);

  const [investigators, setInvestigators] = useState([]);
  const [investigatorsLoading, setInvestigatorsLoading] = useState(true);
  const [investigatorsError, setInvestigatorsError] = useState("");

  useEffect(() => {
    let active = true;

    getEligibleInvestigators({ eligibleForLead: true })
      .then((list) => {
        if (!active) return;
        const currentLead = initialCase?.leadInvestigator;
        const merged =
          currentLead && !list.some((item) => item.id === currentLead.id)
            ? [currentLead, ...list]
            : list;
        setInvestigators(merged);
        setInvestigatorsError("");
      })
      .catch((err) => {
        if (!active) return;
        setInvestigatorsError(
          err?.message || "Unable to load eligible lead investigators."
        );
        if (initialCase?.leadInvestigator) {
          setInvestigators([initialCase.leadInvestigator]);
        }
      })
      .finally(() => {
        if (active) setInvestigatorsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [initialCase]);

  const isEdit = mode === "edit";
  const displayCaseId = isEdit
    ? initialCase?.caseCode || initialCase?.id
    : previewNextCaseId();
  const statusChoices = isEdit ? ALL_CASE_STATUSES : INITIAL_CASE_STATUSES;

  const handleChange = (field) => (e) => {
    const nextValues = { ...values, [field]: e.target.value };
    setValues(nextValues);

    if (submitted) {
      setErrors(validateCaseInput(nextValues));
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitted(true);

    const validationErrors = validateCaseInput(values);
    setErrors(validationErrors);
    if (Object.keys(validationErrors).length > 0) {
      return;
    }

    onSave(values);
  };

  return (
    <form
      onSubmit={handleSubmit}
      noValidate
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-5 sm:p-6 space-y-6"
    >
      {/* Read-only Auto-generated Case ID strip */}
      <div className="flex flex-col gap-3 rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#0B1018] p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <label
            htmlFor="case-id-readonly"
            className="flex items-center gap-1.5 text-xs font-medium text-[#8293A5]"
          >
            <Lock className="h-3.5 w-3.5 text-[#00C8E8]" />
            <span>
              {isEdit
                ? "Immutable Case Identifier"
                : "Automatic Case ID (Assigned on Save)"}
            </span>
          </label>
          <input
            id="case-id-readonly"
            type="text"
            readOnly
            disabled
            value={displayCaseId || ""}
            className="font-mono-tech mt-1 w-full bg-transparent text-base font-semibold text-[#00C8E8] focus:outline-none cursor-not-allowed"
          />
        </div>
        <span className="font-mono-tech self-start sm:self-center rounded border border-[rgba(110,150,180,0.22)] bg-[#101D2B] px-2.5 py-1 text-[10px] uppercase tracking-wider text-[#8293A5]">
          SERVER SEQUENCE // NON-EDITABLE ID
        </span>
      </div>

      {submitError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-950/35 px-3.5 py-2.5 text-xs text-red-300"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-400 mt-0.5" />
          <span>{submitError}</span>
        </div>
      )}

      {/* Primary Case Metadata */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {/* 1. Case Title */}
        <div className="md:col-span-2 space-y-1.5">
          <label
            htmlFor="case-title"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Case Title <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="case-title"
            type="text"
            placeholder="e.g., Commercial CCTV Footage Integrity Investigation"
            value={values.title}
            onChange={handleChange("title")}
            aria-invalid={Boolean(errors.title)}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
          {errors.title && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.title}</span>
            </p>
          )}
        </div>

        {/* 2. Case Category */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-category"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Case Category <span className="text-[#00C8E8]">*</span>
          </label>
          <select
            id="case-category"
            value={values.category}
            onChange={handleChange("category")}
            aria-invalid={Boolean(errors.category)}
            className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer"
          >
            {CASE_CATEGORIES.map((category) => (
              <option key={category} value={category} className="bg-[#0B1018]">
                {category}
              </option>
            ))}
          </select>
          {errors.category && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.category}</span>
            </p>
          )}
        </div>

        {/* 3. Lead Investigator (Backend UUID Selector) */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-lead-investigator"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Lead Investigator <span className="text-[#00C8E8]">*</span>
          </label>
          <select
            id="case-lead-investigator"
            value={values.leadInvestigatorId}
            onChange={handleChange("leadInvestigatorId")}
            disabled={investigatorsLoading && investigators.length === 0}
            aria-invalid={Boolean(errors.leadInvestigatorId)}
            className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer disabled:opacity-60"
          >
            <option value="" className="bg-[#0B1018]">
              {investigatorsLoading
                ? "Loading eligible investigators..."
                : "Select lead investigator"}
            </option>
            {investigators.map((inv) => (
              <option key={inv.id} value={inv.id} className="bg-[#0B1018]">
                {inv.fullName} ({inv.investigatorCode} · {inv.department})
              </option>
            ))}
          </select>
          {investigatorsError && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-amber-300">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{investigatorsError}</span>
            </p>
          )}
          {errors.leadInvestigatorId && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.leadInvestigatorId}</span>
            </p>
          )}
        </div>

        {/* 4. Incident Date */}
        <div className="space-y-1.5">
          <label
            htmlFor="incident-date"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Incident Date <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="incident-date"
            type="date"
            value={values.incidentDate}
            onChange={handleChange("incidentDate")}
            aria-invalid={Boolean(errors.incidentDate)}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
          {errors.incidentDate && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.incidentDate}</span>
            </p>
          )}
        </div>

        {/* 5. Incident Time (optional) */}
        <div className="space-y-1.5">
          <label
            htmlFor="incident-time"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Incident Time{" "}
            <span className="text-[#8293A5] font-normal">(optional)</span>
          </label>
          <input
            id="incident-time"
            type="time"
            value={values.incidentTime}
            onChange={handleChange("incidentTime")}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
        </div>

        {/* 6. Incident Location */}
        <div className="md:col-span-2 space-y-1.5">
          <label
            htmlFor="incident-location"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Incident Location <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="incident-location"
            type="text"
            placeholder="Street address, landmark, or facility"
            value={values.incidentLocation}
            onChange={handleChange("incidentLocation")}
            aria-invalid={Boolean(errors.incidentLocation)}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
          {errors.incidentLocation && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.incidentLocation}</span>
            </p>
          )}
        </div>

        {/* 7. District */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-district"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            District <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="case-district"
            type="text"
            placeholder="e.g., Bengaluru Urban"
            value={values.district}
            onChange={handleChange("district")}
            aria-invalid={Boolean(errors.district)}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
          {errors.district && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.district}</span>
            </p>
          )}
        </div>

        {/* 8. State */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-state"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            State <span className="text-[#00C8E8]">*</span>
          </label>
          <input
            id="case-state"
            type="text"
            value={values.state}
            onChange={handleChange("state")}
            aria-invalid={Boolean(errors.state)}
            className="te-input w-full px-3.5 py-2.5 text-sm"
          />
          {errors.state && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.state}</span>
            </p>
          )}
        </div>

        {/* 9. Priority */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-priority"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Priority <span className="text-[#00C8E8]">*</span>
          </label>
          <select
            id="case-priority"
            value={values.priority}
            onChange={handleChange("priority")}
            aria-invalid={Boolean(errors.priority)}
            className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer"
          >
            {CASE_PRIORITIES.map((priority) => (
              <option key={priority} value={priority} className="bg-[#0B1018]">
                {priority}
              </option>
            ))}
          </select>
          {errors.priority && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.priority}</span>
            </p>
          )}
        </div>

        {/* 10. Status */}
        <div className="space-y-1.5">
          <label
            htmlFor="case-status"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            {isEdit ? "Status" : "Initial Status"}{" "}
            <span className="text-[#00C8E8]">*</span>
          </label>
          <select
            id="case-status"
            value={values.status}
            onChange={handleChange("status")}
            aria-invalid={Boolean(errors.status)}
            className="te-input w-full px-3.5 py-2.5 text-sm cursor-pointer"
          >
            {statusChoices.map((status) => (
              <option key={status} value={status} className="bg-[#0B1018]">
                {status}
              </option>
            ))}
          </select>
          {errors.status && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.status}</span>
            </p>
          )}
        </div>

        {/* 11. Detailed Case Description */}
        <div className="md:col-span-2 space-y-1.5">
          <label
            htmlFor="case-description"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Detailed Case Description <span className="text-[#00C8E8]">*</span>
          </label>
          <textarea
            id="case-description"
            rows={4}
            placeholder="Summarize incident circumstances, suspected digital/physical evidence, and forensic objectives..."
            value={values.description}
            onChange={handleChange("description")}
            aria-invalid={Boolean(errors.description)}
            className="te-input w-full px-3.5 py-2.5 text-sm leading-relaxed"
          />
          {errors.description && (
            <p role="alert" className="flex items-center gap-1.5 text-xs text-red-400">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.description}</span>
            </p>
          )}
        </div>
      </div>

      {/* Form Actions */}
      <div className="flex flex-col-reverse gap-3 border-t border-[rgba(110,150,180,0.14)] pt-5 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-[11px] text-[#8293A5]">
          Changes are persisted to PostgreSQL and recorded in the immutable
          forensic audit log.
        </p>

        <div className="flex flex-col-reverse gap-2.5 sm:flex-row sm:shrink-0">
          <button
            type="button"
            disabled={submitting}
            onClick={onCancel}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[rgba(110,150,180,0.22)] bg-[#0B1018] px-4 py-2 text-xs sm:text-sm font-medium text-[#D8E2EA] transition-colors hover:border-[rgba(110,150,180,0.4)] hover:bg-[#101D2B] cursor-pointer disabled:opacity-50"
          >
            <X className="h-4 w-4" />
            <span>Cancel</span>
          </button>

          <button
            type="submit"
            disabled={submitting}
            className="te-btn-primary inline-flex items-center justify-center gap-2 px-5 py-2 text-xs sm:text-sm font-semibold cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
          >
            <Save className="h-4 w-4" />
            <span>{submitting ? "Saving Case..." : "Save Case"}</span>
          </button>
        </div>
      </div>
    </form>
  );
}
