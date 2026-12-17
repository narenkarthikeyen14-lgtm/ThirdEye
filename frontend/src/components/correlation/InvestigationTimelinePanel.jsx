import { Link } from "react-router-dom";
import { AlertCircle, CheckSquare, Clock, History } from "lucide-react";

/**
 * Chronological Case Investigation Timeline & Correlation Audit Trail.
 * Explicitly labels exact timestamps vs date-only / missing timestamps.
 */
export default function InvestigationTimelinePanel({
  timelineData,
  auditLog,
}) {
  const { events = [], missingInfo = [], outstandingTasks = [] } =
    timelineData || {};

  return (
    <div className="space-y-5">
      {/* Missing Information & Outstanding Tasks Alerts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-amber-400/30 bg-[#0D141E] p-4">
          <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-2">
            <AlertCircle className="h-4 w-4 text-amber-300" />
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Missing / Incomplete Timeline Data ({missingInfo.length})
            </h3>
          </div>
          {missingInfo.length === 0 ? (
            <p className="mt-3 text-xs text-[#8293A5]">
              All currently registered records in this case contain recorded
              dates.
            </p>
          ) : (
            <ul className="mt-3 space-y-1.5 text-xs text-amber-200/90">
              {missingInfo.map((item, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-300" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4">
          <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-2">
            <CheckSquare className="h-4 w-4 text-[#00C8E8]" />
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Outstanding Investigation Tasks ({outstandingTasks.length})
            </h3>
          </div>
          {outstandingTasks.length === 0 ? (
            <p className="mt-3 text-xs text-[#8293A5]">
              No pending examination or review items flagged across modules.
            </p>
          ) : (
            <ul className="mt-3 space-y-1.5 text-xs text-[#D8E2EA]">
              {outstandingTasks.map((task, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#00C8E8]" />
                  <span>{task}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Main Chronological Timeline */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <div className="xl:col-span-2 rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-[#00C8E8]" />
              <h3 className="text-sm font-semibold text-[#D8E2EA]">
                Chronological Investigation Events ({events.length})
              </h3>
            </div>
            <span className="font-mono text-[10px] text-[#8293A5]">
              Recorded timestamps only — unrecorded times never invented
            </span>
          </div>

          {events.length === 0 ? (
            <p className="mt-4 text-xs text-[#8293A5]">
              No timeline events available for this case.
            </p>
          ) : (
            <ol className="mt-4 space-y-3 border-l border-[#6E96B4]/25 pl-4">
              {events.map((evt) => (
                <li
                  key={evt.id}
                  className="relative rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-3 text-xs"
                >
                  <span
                    aria-hidden="true"
                    className="absolute -left-[21px] top-4 h-2.5 w-2.5 rounded-full border border-[#00C8E8] bg-[#050608]"
                  />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded border border-[#267BFF]/35 bg-[#101D2B] px-2 py-0.5 font-mono text-[10px] text-[#7CB2FF]">
                        {evt.category}
                      </span>
                      <Link
                        to={evt.route}
                        className="font-mono font-semibold text-[#00C8E8] hover:underline"
                      >
                        {evt.recordId}
                      </Link>
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[10px] text-[#8293A5]">
                      {evt.timestampPrecision === "date_only" ? (
                        <span className="rounded border border-amber-400/35 bg-amber-950/25 px-1.5 py-0.5 text-amber-200">
                          Date Only: {evt.timestamp.slice(0, 10)}
                        </span>
                      ) : (
                        <span>
                          {new Date(evt.timestamp).toLocaleString()}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="mt-1.5 text-[#D8E2EA]">{evt.description}</p>
                  <p className="mt-1 font-mono text-[10px] text-[#8293A5]">
                    Responsible User (Demo): {evt.actor}
                  </p>
                </li>
              ))}
            </ol>
          )}
        </div>

        {/* Correlation Engine Audit Log */}
        <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5">
          <div className="flex items-center gap-2 border-b border-[#6E96B4]/15 pb-3">
            <History className="h-4 w-4 text-[#00C8E8]" />
            <h3 className="text-sm font-semibold text-[#D8E2EA]">
              Correlation Audit Log ({auditLog.length})
            </h3>
          </div>

          {auditLog.length === 0 ? (
            <p className="mt-4 text-xs text-[#8293A5]">
              No correlation reviews, manual links, or report exports recorded
              for this case yet.
            </p>
          ) : (
            <div className="mt-3 max-h-[480px] space-y-2.5 overflow-y-auto pr-1">
              {auditLog.map((aud) => (
                <div
                  key={aud.id}
                  className="rounded-md border border-[#6E96B4]/15 bg-[#0B1018] p-2.5 text-[11px]"
                >
                  <div className="flex items-center justify-between gap-2 font-mono text-[10px]">
                    <span className="text-[#00C8E8]">{aud.eventType}</span>
                    <span className="text-[#8293A5]">
                      {new Date(aud.timestamp).toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-1 text-[#D8E2EA]">{aud.description}</p>
                  <p className="mt-1 font-mono text-[10px] text-[#8293A5]">
                    {aud.actor}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
