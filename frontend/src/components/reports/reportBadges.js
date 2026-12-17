/**
 * Badge style helpers for Investigation Report statuses.
 * Uses ThirdEye's cyan, digital blue, amber, red, and slate palette only.
 */

export function getReportStatusBadgeClass(status) {
  switch (status) {
    case "Approved":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/15 text-[#00C8E8]";
    case "Under Review":
      return "border-[#267BFF]/45 bg-[#101D2B] text-[#7CB2FF]";
    case "Changes Requested":
      return "border-amber-400/45 bg-amber-950/30 text-amber-200";
    case "Archived":
      return "border-[#6E96B4]/30 bg-[#050608] text-[#8293A5]";
    case "Draft":
    default:
      return "border-[#6E96B4]/35 bg-[#0B1018] text-[#D8E2EA]";
  }
}
