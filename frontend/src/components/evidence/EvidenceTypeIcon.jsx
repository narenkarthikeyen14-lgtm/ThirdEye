import { FileAudio, FileText, Image, Video } from "lucide-react";

/**
 * Renders the appropriate Lucide icon for a ThirdEye evidence category.
 */
export default function EvidenceTypeIcon({
  evidenceType,
  className = "h-3.5 w-3.5",
}) {
  switch (evidenceType) {
    case "Image":
      return <Image className={className} />;
    case "Video":
      return <Video className={className} />;
    case "Audio":
      return <FileAudio className={className} />;
    case "Document":
    default:
      return <FileText className={className} />;
  }
}
