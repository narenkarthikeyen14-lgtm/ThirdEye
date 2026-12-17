import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  ListChecks,
  Network,
  ShieldAlert,
} from "lucide-react";
import { getCorrelationStatusBadgeClass } from "../correlation/correlationBadges";
import { getTaskPriorityBadgeClass } from "../tasks/taskBadges";

/**
 * Displays the 10-part Intelligent Case Summary, Cross-Evidence Intelligence
 * summary, and Suggested Investigation Actions.
 */
export default function CaseSummaryGrid({ insights }) {
  if (!insights) return null;

  const {
    caseSummary,
    correlationSummary,
    unresolvedCorrelations,
    missingTimelineInfo,
    suggestedActions,
  } = insights;

  return (
    <div className="space-y-6">
      {/* 10-Section Case Summary */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Intelligent Case Summary (Rule-Based Prototype)
          </h2>
          <span className="font-mono text-[10px] text-[#8293A5]">
            Facts traced to stored records · Missing data explicitly flagged
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
          {caseSummary.map((sec) => (
            <article
              key={sec.key}
              className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 text-xs shadow-panel"
            >
              <div className="flex items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-2">
                <h3 className="font-semibold text-[#00C8E8]">{sec.title}</h3>
                <span className="rounded border border-[#6E96B4]/25 bg-[#0B1018] px-2 py-0.5 font-mono text-[10px] text-[#8293A5]">
                  {sec.origin}
                </span>
              </div>
              <p className="mt-2.5 leading-relaxed text-[#D8E2EA]">
                {sec.content}
              </p>
              {sec.missing && (
                <div className="mt-2.5 flex items-start gap-1.5 rounded border border-amber-400/35 bg-amber-950/25 px-2.5 py-1.5 text-[11px] text-amber-200">
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
                  <span>{sec.missing}</span>
                </div>
              )}
            </article>
          ))}
        </div>
      </section>

      {/* Cross-Evidence Intelligence Summary */}
      <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
          <div className="flex items-center gap-2">
            <Network className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold text-[#D8E2EA]">
              Cross-Evidence Intelligence (From Evidence Correlation Engine)
            </h2>
          </div>
          <Link
            to={`/correlation?caseId=${insights.caseRecord.id}`}
            className="inline-flex items-center gap-1 rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:bg-[#00C8E8]/20"
          >
            Open Correlation Engine
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="mt-3 flex items-start gap-2 rounded border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-300" />
          <span>
            Displays existing metadata correlations only. Does NOT invent
            relationships, fingerprint matches, DNA matches, or suspect
            identities.
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="space-y-2 text-xs">
            <h3 className="font-mono text-[11px] uppercase tracking-wider text-[#8293A5]">
              Unresolved Relationships ({unresolvedCorrelations.length} of{" "}
              {correlationSummary.potentialRelationships})
            </h3>
            {unresolvedCorrelations.length === 0 ? (
              <p className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-[#8293A5]">
                No unresolved evidence relationships pending review.
              </p>
            ) : (
              <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                {unresolvedCorrelations.slice(0, 6).map((rel) => (
                  <div
                    key={rel.id}
                    className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-[#00C8E8]">
                        {rel.id} · {rel.sourceRecordId} ↔ {rel.targetRecordId}
                      </span>
                      <span
                        className={`inline-flex rounded border px-1.5 py-0.5 text-[10px] font-medium ${getCorrelationStatusBadgeClass(
                          rel.reviewStatus
                        )}`}
                      >
                        {rel.reviewStatus}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#D8E2EA]">
                      {rel.category} — {rel.supportingMetadata}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-2 text-xs">
            <h3 className="font-mono text-[11px] uppercase tracking-wider text-[#8293A5]">
              Missing Supporting Information ({missingTimelineInfo.length})
            </h3>
            {missingTimelineInfo.length === 0 ? (
              <p className="rounded border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-[#8293A5]">
                No missing timeline metadata or missing lab report gaps flagged.
              </p>
            ) : (
              <ul className="space-y-1.5 rounded border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-[11px] text-amber-200/90">
                {missingTimelineInfo.map((info, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-300" />
                    <span>{info}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      {/* Suggested Investigation Actions */}
      <section className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
          <div className="flex items-center gap-2">
            <ListChecks className="h-4 w-4 text-[#00C8E8]" />
            <h2 className="text-sm font-semibold text-[#D8E2EA]">
              Suggested Investigation Actions ({suggestedActions.length})
            </h2>
          </div>
          <span className="font-mono text-[10px] text-[#8293A5]">
            Advisory only — investigator initiates all actions manually
          </span>
        </div>

        {suggestedActions.length === 0 ? (
          <div className="mt-4 flex items-center gap-2 rounded border border-[#00C8E8]/35 bg-[#0B1018] p-4 text-xs text-[#00C8E8]">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>
              No immediate workflow gaps or pending actions detected for Case{" "}
              {insights.caseRecord.id}.
            </span>
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
            {suggestedActions.map((act) => (
              <div
                key={act.id}
                className="flex flex-col justify-between rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3.5 text-xs"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-[#7CB2FF]">
                      {act.caseId} · {act.relatedRecordId}
                    </span>
                    <span
                      className={`inline-flex rounded border px-2 py-0.5 text-[10px] font-medium ${getTaskPriorityBadgeClass(
                        act.priority
                      )}`}
                    >
                      {act.priority} Priority
                    </span>
                  </div>
                  <h3 className="mt-1.5 font-semibold text-[#D8E2EA]">
                    {act.title}
                  </h3>
                  <p className="mt-1 text-[11px] text-[#8293A5]">
                    {act.reason}
                  </p>
                </div>

                <div className="mt-3 flex justify-end border-t border-[#6E96B4]/10 pt-2.5">
                  <Link
                    to={act.route}
                    className="inline-flex items-center gap-1 rounded border border-[#00C8E8]/40 bg-[#00C8E8]/10 px-2.5 py-1 text-[11px] font-medium text-[#00C8E8] hover:bg-[#00C8E8]/20"
                  >
                    {act.actionLabel}
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
