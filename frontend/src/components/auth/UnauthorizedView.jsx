import { Link } from "react-router-dom";
import { ShieldAlert, ArrowLeft } from "lucide-react";

/**
 * Consistent unauthorized-access view rendered when an authenticated user
 * lacks the RBAC permission or write capability for a route.
 */
export default function UnauthorizedView({ requiredPermission = null, readOnlyBlocked = false }) {
  return (
    <div className="mx-auto max-w-xl py-12">
      <div className="rounded-xl border border-[#EF4444]/35 bg-[#0B1018] p-8 text-center shadow-[0_0_30px_rgba(239,68,68,0.08)]">
        <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full border border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <p className="font-mono-tech text-[11px] uppercase tracking-[0.18em] text-[#EF4444]">
          HTTP 403 // ACCESS RESTRICTED
        </p>
        <h2 className="mt-2 text-xl font-semibold text-[#D8E2EA]">
          Insufficient Permissions
        </h2>
        <p className="mt-2 text-sm text-[#8293A5] leading-relaxed">
          {readOnlyBlocked
            ? "Your account is currently in Restricted Reviewer (read-only) mode and cannot open write or creation workflows."
            : "Your current role does not grant permission to access this forensic module."}
        </p>
        {requiredPermission && (
          <p className="mt-3 inline-block rounded border border-[rgba(110,150,180,0.2)] bg-[#050608] px-2.5 py-1 font-mono-tech text-[11px] text-[#00C8E8]">
            Required: {requiredPermission}
          </p>
        )}
        <div className="mt-6">
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-4 py-2 text-xs font-medium text-[#D8E2EA] transition-colors hover:border-[#00C8E8] hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5 text-[#00C8E8]" />
            Return to Dashboard
          </Link>
        </div>
      </div>
    </div>
  );
}
