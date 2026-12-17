import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FolderPlus,
  Pencil,
  RefreshCw,
  ShieldAlert,
  UserCheck,
  UserMinus,
  UserPlus,
} from "lucide-react";
import { listAuditLogs } from "../../services/auditService";
import { formatDateTime } from "../cases/caseBadges";

const ACTION_ICONS = {
  CASE_CREATED: FolderPlus,
  CASE_UPDATED: Pencil,
  CASE_SOFT_DELETED: ShieldAlert,
  CASE_ASSIGNMENT_ADDED: UserPlus,
  CASE_ASSIGNMENT_REVOKED: UserMinus,
  AUTH_LOGIN_SUCCESS: UserCheck,
  AUTH_LOGOUT: RefreshCw,
  AUTH_TOKEN_REFRESHED: RefreshCw,
  AUTHZ_PERMISSION_DENIED: ShieldAlert,
  CASE_ACCESS_DENIED: ShieldAlert,
};

function formatAuditSummary(event) {
  const code = event.entityCode || "System";
  const details = event.details || {};

  switch (event.action) {
    case "CASE_CREATED":
      return `Registered case ${code}${details.title ? `: "${details.title}"` : ""}.`;
    case "CASE_UPDATED": {
      const changed = details.changed_fields
        ? Object.keys(details.changed_fields).join(", ")
        : "";
      return changed
        ? `Updated ${code} (${changed}).`
        : `Updated case ${code}.`;
    }
    case "CASE_SOFT_DELETED":
      return `Soft-deleted case ${code}.`;
    case "CASE_ASSIGNMENT_ADDED":
      return `Assigned ${details.investigator_code || "investigator"} as ${details.assignment_role || "member"} on ${code}.`;
    case "CASE_ASSIGNMENT_REVOKED":
      return `Revoked ${details.assignment_role || "member"} assignment (${details.investigator_code || "investigator"}) on ${code}.`;
    case "AUTH_LOGIN_SUCCESS":
      return "Authenticated session started.";
    case "AUTH_LOGOUT":
      return "Authenticated session signed out.";
    case "AUTH_TOKEN_REFRESHED":
      return "Session access token rotated.";
    case "AUTHZ_PERMISSION_DENIED":
    case "CASE_ACCESS_DENIED":
      return `Access denied for ${event.action.toLowerCase().replaceAll("_", " ")}.`;
    default:
      return `${event.action} (${code})`;
  }
}

/**
 * Live investigation and security activity feed backed by GET /api/v1/audit-logs.
 */
export default function ActivityTimeline() {
  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    listAuditLogs({ page: 1, pageSize: 6 })
      .then((res) => {
        if (!active) return;
        setActivities(res.items || []);
        setError("");
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || "Unable to load audit activity.");
        setActivities([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <section
      aria-label="Investigation Activity"
      className="flex flex-col rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3.5">
        <div>
          <h2 className="text-base font-semibold text-[#D8E2EA]">
            Investigation Activity
          </h2>
          <p className="mt-0.5 text-xs text-[#8293A5]">
            Immutable audit events from PostgreSQL
          </p>
        </div>
        <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] uppercase tracking-wider text-[#00C8E8]">
          LIVE AUDIT LOG
        </span>
      </div>

      {loading ? (
        <div className="py-8 text-center font-mono-tech text-xs uppercase tracking-wider text-[#00C8E8]">
          Loading Audit Activity...
        </div>
      ) : error ? (
        <div className="py-8 text-center text-xs text-red-300">{error}</div>
      ) : activities.length > 0 ? (
        <ol className="mt-4 space-y-3.5">
          {activities.map((event, idx) => {
            const Icon = ACTION_ICONS[event.action] || RefreshCw;
            const isLast = idx === activities.length - 1;
            const actorLabel = event.actor
              ? `${event.actor.fullName} · ${event.actor.investigatorCode}`
              : "System";

            return (
              <li key={event.id} className="relative flex gap-3">
                {!isLast && (
                  <span
                    aria-hidden="true"
                    className="absolute left-[15px] top-8 bottom-[-14px] w-px bg-[rgba(110,150,180,0.16)]"
                  />
                )}

                <div className="relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[rgba(0,200,232,0.28)] bg-[#101D2B] text-[#00C8E8]">
                  <Icon className="h-3.5 w-3.5" />
                </div>

                <div className="min-w-0 flex-1 pb-0.5">
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    {event.caseId ? (
                      <Link
                        to={`/cases/${event.caseId}`}
                        className="font-mono-tech text-[11px] font-semibold text-[#00C8E8] hover:underline"
                      >
                        {event.entityCode || event.caseId}
                      </Link>
                    ) : (
                      <span className="font-mono-tech text-[11px] font-semibold text-[#7CB2FF]">
                        {event.entityCode || event.action}
                      </span>
                    )}
                    <span className="font-mono-tech text-[10px] text-[#8293A5]">
                      {formatDateTime(event.occurredAt)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#D8E2EA] leading-relaxed">
                    {formatAuditSummary(event)}
                  </p>
                  <p className="mt-0.5 font-mono-tech text-[10px] text-[#5B6D80] truncate">
                    {actorLabel}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <div className="py-8 text-center text-xs text-[#8293A5]">
          No audit events recorded yet.
        </div>
      )}
    </section>
  );
}
