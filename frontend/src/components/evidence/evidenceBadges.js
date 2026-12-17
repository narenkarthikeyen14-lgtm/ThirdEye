import { FileAudio, FileText, Image, Video } from "lucide-react";

/**
 * Shared badge styling and icon mapping for ThirdEye Evidence Management.
 * Uses only the approved dark cybersecurity palette (cyan, digital blue,
 * amber alerts, and neutral slate — zero purple or green).
 */

export function getEvidenceTypeIcon(evidenceType) {
  switch (evidenceType) {
    case "Image":
      return Image;
    case "Video":
      return Video;
    case "Audio":
      return FileAudio;
    case "Document":
    default:
      return FileText;
  }
}

export function getEvidenceTypeBadgeClass(evidenceType) {
  switch (evidenceType) {
    case "Image":
      return "border-[#00C8E8]/40 bg-[#00C8E8]/10 text-[#00C8E8]";
    case "Video":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Audio":
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
    case "Document":
    default:
      return "border-[rgba(110,150,180,0.35)] bg-[#101D2B] text-[#D8E2EA]";
  }
}

export function getEvidenceStatusBadgeClass(status) {
  switch (status) {
    case "Registered":
      return "border-[#00C8E8]/45 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Under Review":
      return "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Verified":
      return "border-[#00C8E8]/60 bg-[#101D2B] text-[#D8E2EA]";
    case "Archived":
    default:
      return "border-[rgba(110,150,180,0.3)] bg-[#101D2B] text-[#8293A5]";
  }
}
