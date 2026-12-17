/**
 * Badge style helpers for Investigation Task & Timeline Management.
 * Uses only ThirdEye's cyan, digital blue, slate, amber, and red accents.
 */

export function getTaskPriorityBadgeClass(priority) {
  switch (priority) {
    case "Critical":
      return "border-red-400/45 bg-red-950/35 text-red-300";
    case "High":
      return "border-amber-400/40 bg-amber-950/30 text-amber-300";
    case "Medium":
      return "border-[#267BFF]/45 bg-[#101D2B] text-[#7CB2FF]";
    case "Low":
    default:
      return "border-[#6E96B4]/30 bg-[#0B1018] text-[#8293A5]";
  }
}

export function getTaskStatusBadgeClass(status) {
  switch (status) {
    case "Completed":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/15 text-[#00C8E8]";
    case "In Progress":
      return "border-[#267BFF]/45 bg-[#101D2B] text-[#7CB2FF]";
    case "Under Review":
      return "border-amber-400/40 bg-amber-950/30 text-amber-200";
    case "On Hold":
      return "border-red-400/35 bg-red-950/25 text-red-200";
    case "Not Started":
    default:
      return "border-[#6E96B4]/30 bg-[#0B1018] text-[#D8E2EA]";
  }
}

export function getTimelineOriginBadgeClass(originType) {
  if (originType === "MANUAL") {
    return "border-amber-400/40 bg-amber-950/25 text-amber-200";
  }
  return "border-[#00C8E8]/40 bg-[#00C8E8]/10 text-[#00C8E8]";
}
