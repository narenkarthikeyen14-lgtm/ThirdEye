/**
 * Badge helper styles for Evidence Correlation Engine.
 * Strictly adheres to ThirdEye's cyan, digital blue, slate, amber, and red palette
 * (no purple, violet, green, or pink).
 */

export function getCorrelationStatusBadgeClass(status) {
  switch (status) {
    case "Accepted as Relevant":
      return "border-[#00C8E8]/50 bg-[#00C8E8]/15 text-[#00C8E8]";
    case "Under Review":
      return "border-[#267BFF]/45 bg-[#101D2B] text-[#7CB2FF]";
    case "Requires Further Investigation":
      return "border-amber-400/40 bg-amber-950/30 text-amber-200";
    case "Rejected":
      return "border-red-400/45 bg-red-950/30 text-red-300";
    case "Pending Review":
    default:
      return "border-[#6E96B4]/35 bg-[#101D2B] text-[#D8E2EA]";
  }
}

export function getCorrelationCategoryBadgeClass(category) {
  switch (category) {
    case "Matching Evidence ID":
      return "border-[#00C8E8]/40 bg-[#00C8E8]/10 text-[#00C8E8]";
    case "Shared Laboratory Reference":
      return "border-amber-400/35 bg-amber-950/25 text-amber-300";
    case "Similar Collection Location":
    case "Overlapping Time Period":
      return "border-[#267BFF]/40 bg-[#101D2B] text-[#7CB2FF]";
    case "Manual Investigator Link":
    case "Investigator Observation Link":
      return "border-sky-300/35 bg-[#101D2B] text-sky-200";
    case "Shared Case ID":
    default:
      return "border-[#6E96B4]/30 bg-[#0B1018] text-[#8293A5]";
  }
}
