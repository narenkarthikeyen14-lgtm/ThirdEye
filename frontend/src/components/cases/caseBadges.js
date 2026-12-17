/**
 * Shared badge styling and timestamp formatters for ThirdEye Case Management.
 * Uses only the approved dark cybersecurity palette (cyan, digital blue,
 * amber/red alerts, and neutral slate — no purple or green).
 */

export function getPriorityBadgeClass(priority) {
  switch (priority) {
    case "Critical":
      return "border-red-500/40 bg-red-950/35 text-red-300";
    case "High":
      return "border-amber-500/40 bg-amber-950/35 text-amber-300";
    case "Medium":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Low":
    default:
      return "border-[rgba(110,150,180,0.3)] bg-[#101D2B] text-[#8293A5]";
  }
}

export function getStatusBadgeClass(status) {
  switch (status) {
    case "Open":
      return "border-[#00C8E8]/45 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Under Investigation":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Pending Review":
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
    case "Closed":
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#D8E2EA]";
    default:
      return "border-[rgba(110,150,180,0.28)] bg-[#101D2B] text-[#8293A5]";
  }
}

export function formatShortDate(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatDateTime(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
