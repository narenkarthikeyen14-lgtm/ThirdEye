/**
 * Shared badge styling for ThirdEye DNA Records & Laboratory Reports.
 * Strictly uses the approved dark cybersecurity palette (cyan, digital blue,
 * amber alerts, and neutral slate — zero purple or green).
 */

export function getDnaSampleBadgeClass(sampleType) {
  switch (sampleType) {
    case "Blood":
      return "border-red-500/40 bg-red-950/30 text-red-300";
    case "Saliva":
      return "border-[#00C8E8]/45 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Hair":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Tissue":
    case "Bone":
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
    default:
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#D8E2EA]";
  }
}

export function getDnaStatusBadgeClass(status) {
  switch (status) {
    case "Reviewed":
      return "border-[#00C8E8]/60 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Report Received":
    case "Under Investigator Review":
    case "Under Review":
      return "border-[#267BFF]/50 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Awaiting Laboratory Results":
    case "Pending Review":
    default:
      return "border-amber-500/45 bg-amber-950/30 text-amber-300";
  }
}
