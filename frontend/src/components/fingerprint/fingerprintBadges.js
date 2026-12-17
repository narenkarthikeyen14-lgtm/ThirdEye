/**
 * Shared badge styling for ThirdEye Fingerprint Records & Analysis.
 * Uses only the approved dark cybersecurity palette (no purple or green).
 */

export function getFingerprintCategoryBadgeClass(category) {
  switch (category) {
    case "Latent":
      return "border-[#00C8E8]/45 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Patent":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Plastic":
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
    case "Rolled":
    default:
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#D8E2EA]";
  }
}

export function getFingerprintStatusBadgeClass(status) {
  switch (status) {
    case "Reviewed":
      return "border-[#00C8E8]/60 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Under Examination":
      return "border-[#267BFF]/50 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Awaiting Review":
      return "border-amber-500/45 bg-amber-950/30 text-amber-300";
    case "Pending Examination":
    default:
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#8293A5]";
  }
}
