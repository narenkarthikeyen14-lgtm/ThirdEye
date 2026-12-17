import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, Info, Layers } from "lucide-react";

const ACTION_CONTEXT = {
  register: {
    title: "Register New Case",
    detail:
      "Case intake and FIR/agency reference registration will connect to the FastAPI backend in an upcoming phase.",
  },
  upload: {
    title: "Upload Forensic Evidence",
    detail:
      "Chunked evidence ingestion, EXIF extraction, and SHA-256 chain-of-custody hashing are scheduled for the next milestone.",
  },
  generate: {
    title: "Generate Forensic Report",
    detail:
      "Structured PDF dossier compilation and mandatory investigator sign-off workflows are planned for a future milestone.",
  },
};

/**
 * Clean coming-soon state for sidebar modules not yet implemented.
 */
export default function ModuleComingSoonPage({ moduleItem }) {
  const [searchParams] = useSearchParams();
  const actionKey = searchParams.get("action");
  const actionNotice = actionKey ? ACTION_CONTEXT[actionKey] : null;
  const Icon = moduleItem.icon || Layers;

  return (
    <div className="mx-auto max-w-2xl py-6 sm:py-10">
      <section className="rounded-xl border border-[rgba(110,150,180,0.2)] bg-[#0D141E] p-6 sm:p-8 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl border border-[rgba(0,200,232,0.35)] bg-[#101D2B] text-[#00C8E8]">
          <Icon className="h-7 w-7" />
        </div>

        <div className="mt-4 inline-flex items-center gap-2 rounded border border-[rgba(0,200,232,0.3)] bg-[#101D2B] px-2.5 py-1">
          <span className="font-mono-tech text-[10px] uppercase tracking-wider text-[#00C8E8]">
            MODULE PREVIEW // COMING SOON
          </span>
        </div>

        <h2 className="mt-4 text-xl sm:text-2xl font-semibold text-[#D8E2EA]">
          {moduleItem.label}
        </h2>
        <p className="mt-2 text-sm text-[#8293A5] leading-relaxed">
          {moduleItem.description}
        </p>

        {actionNotice && (
          <div
            role="status"
            className="mt-5 flex items-start gap-3 rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#101D2B] p-4 text-left text-xs"
          >
            <Info className="h-4 w-4 shrink-0 text-[#00C8E8] mt-0.5" />
            <div>
              <p className="font-semibold text-[#D8E2EA]">
                {actionNotice.title} — Coming Soon
              </p>
              <p className="mt-1 text-[#8293A5] leading-relaxed">
                {actionNotice.detail} No data was saved or modified.
              </p>
            </div>
          </div>
        )}

        <div className="mt-6 rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] px-4 py-3 text-xs text-[#8293A5]">
          This workspace module is intentionally stubbed during frontend UI
          development. Backend APIs and Deep Learning pipelines are not
          connected yet.
        </div>

        <div className="mt-6 flex justify-center">
          <Link
            to="/dashboard"
            className="te-btn-primary inline-flex items-center gap-2 px-4 py-2 text-xs sm:text-sm font-semibold"
          >
            <ArrowLeft className="h-4 w-4" />
            <span>Back to Investigation Dashboard</span>
          </Link>
        </div>
      </section>
    </div>
  );
}
