import {
  Briefcase,
  ClipboardCheck,
  Cpu,
  Database,
  Dna,
  FileText,
  Fingerprint,
  LayoutDashboard,
  Network,
  ScanSearch,
  Settings,
  Video,
} from "lucide-react";

export const NAV_ITEMS = [
  {
    id: "dashboard",
    label: "Dashboard",
    path: "/dashboard",
    icon: LayoutDashboard,
    description: "Operational overview, case triage queue, and demo metrics.",
    implemented: true,
  },
  {
    id: "cases",
    label: "Case Management",
    path: "/cases",
    icon: Briefcase,
    description:
      "Full case dossier registry, investigator assignment, and lifecycle tracking.",
    implemented: true,
  },
  {
    id: "evidence",
    label: "Evidence Repository",
    path: "/evidence",
    icon: Database,
    description:
      "Cryptographically hashed media vault with chain-of-custody audit logs.",
    implemented: true,
  },
  {
    id: "image-analysis",
    label: "Image Analysis",
    path: "/image-analysis",
    icon: ScanSearch,
    description:
      "Deep learning forgery inspection, ELA heatmaps, and metadata verification.",
    implemented: true,
  },
  {
    id: "video-intelligence",
    label: "Video Intelligence",
    path: "/video-intelligence",
    icon: Video,
    description:
      "CCTV frame extraction, timeline anomaly detection, and subject tracking.",
    implemented: true,
  },
  {
    id: "fingerprints",
    label: "Fingerprint Records",
    path: "/fingerprints",
    icon: Fingerprint,
    description:
      "Latent ridge comparison workspace for preliminary biometric matching.",
    implemented: true,
  },
  {
    id: "dna-records",
    label: "DNA Records",
    path: "/dna-records",
    icon: Dna,
    description:
      "Biological sample registry, laboratory reports, and manual profile records.",
    implemented: true,
  },
  {
    id: "correlation",
    label: "Evidence Correlation",
    path: "/correlation",
    icon: Network,
    description:
      "Cross-evidence relationship graph, deterministic metadata correlation, and timeline audit.",
    implemented: true,
  },
  {
    id: "investigation-management",
    label: "Investigation Management",
    path: "/investigation-management",
    icon: ClipboardCheck,
    description:
      "Unified investigation timeline, task boards, deadlines, and investigator assignments.",
    implemented: true,
  },
  {
    id: "case-insights",
    label: "AI Case Insights",
    path: "/case-insights",
    icon: Cpu,
    description:
      "Rule-based case summaries, completeness audits, timeline consistency checks, and assistant.",
    implemented: true,
  },
  {
    id: "reports",
    label: "Reports",
    path: "/reports",
    icon: FileText,
    description:
      "Structured investigation report builder, version history, and PDF export.",
    implemented: true,
  },
];

export const DEMO_STATISTICS = [
  {
    id: "total-cases",
    label: "Total Cases",
    value: "148",
    note: "Sample workspace records",
    delta: "+12 demo entries",
  },
  {
    id: "active-investigations",
    label: "Active Investigations",
    value: "34",
    note: "Currently in triage",
    delta: "8 high-priority",
  },
  {
    id: "evidence-items",
    label: "Evidence Items",
    value: "1,284",
    note: "Images, CCTV & biometrics",
    delta: "100% SHA-256 demo",
  },
  {
    id: "pending-reviews",
    label: "Pending Reviews",
    value: "19",
    note: "Awaiting expert sign-off",
    delta: "Human review req.",
  },
];

export const DEMO_CASES = [
  {
    id: "TE-DEMO-2026-0418",
    title: "Highway Toll Plaza CCTV Frame Integrity Check",
    category: "Video Intelligence",
    investigator: "Dr. A. Menon (Demo)",
    priority: "Critical",
    status: "Active",
    lastUpdated: "12 mins ago",
  },
  {
    id: "TE-DEMO-2026-0415",
    title: "Banking Portal Phishing Artifact Image Forensics",
    category: "Image Analysis",
    investigator: "R. Kulkarni (Demo)",
    priority: "High",
    status: "Under Review",
    lastUpdated: "48 mins ago",
  },
  {
    id: "TE-DEMO-2026-0411",
    title: "Warehouse Perimeter Camera Tamper Assessment",
    category: "Video Intelligence",
    investigator: "S. Iyer (Demo)",
    priority: "High",
    status: "Pending Verification",
    lastUpdated: "2 hours ago",
  },
  {
    id: "TE-DEMO-2026-0407",
    title: "Partial Latent Ridge Comparison — Sample Set B",
    category: "Fingerprint Records",
    investigator: "N. Deshmukh (Demo)",
    priority: "Medium",
    status: "Active",
    lastUpdated: "4 hours ago",
  },
  {
    id: "TE-DEMO-2026-0402",
    title: "Synthetic Audio-Visual Deepfake Screening",
    category: "Image Analysis",
    investigator: "K. Nair (Demo)",
    priority: "Critical",
    status: "Pending Verification",
    lastUpdated: "Yesterday, 18:40",
  },
  {
    id: "TE-DEMO-2026-0396",
    title: "Archived Device Dump Metadata Verification",
    category: "Evidence Repository",
    investigator: "P. Sharma (Demo)",
    priority: "Low",
    status: "Completed",
    lastUpdated: "Yesterday, 14:15",
  },
  {
    id: "TE-DEMO-2026-0391",
    title: "Reference Biological Sample Index Cross-Check",
    category: "DNA Records",
    investigator: "Dr. A. Menon (Demo)",
    priority: "Medium",
    status: "Completed",
    lastUpdated: "2 days ago",
  },
];

export const DEMO_ACTIVITIES = [
  {
    id: "act-1",
    type: "case_registered",
    title: "New case registered",
    detail: "Sample record TE-DEMO-2026-0418 created for CCTV frame triage.",
    actor: "Dr. A. Menon (Demo)",
    timestamp: "12 mins ago",
  },
  {
    id: "act-2",
    type: "evidence_uploaded",
    title: "Evidence uploaded",
    detail: "cam04_segment_sample.mp4 indexed with simulated SHA-256 checksum.",
    actor: "R. Kulkarni (Demo)",
    timestamp: "34 mins ago",
  },
  {
    id: "act-3",
    type: "analysis_completed",
    title: "Image analysis completed",
    detail:
      "Preliminary compression anomaly cues generated (requires human expert review).",
    actor: "AI Triage Engine (Demo)",
    timestamp: "1 hour ago",
  },
  {
    id: "act-4",
    type: "status_updated",
    title: "Investigator updated case status",
    detail: "TE-DEMO-2026-0411 moved to Pending Verification.",
    actor: "S. Iyer (Demo)",
    timestamp: "2 hours ago",
  },
  {
    id: "act-5",
    type: "report_generated",
    title: "Report generated",
    detail: "Preliminary draft dossier #DR-DEMO-092 exported for review.",
    actor: "P. Sharma (Demo)",
    timestamp: "Yesterday",
  },
];

export const DEMO_NOTIFICATIONS = [
  {
    id: "notif-1",
    title: "Preliminary AI Analysis Ready (Demo)",
    detail: "TE-DEMO-2026-0415 image triage awaiting investigator verification.",
    time: "18m ago",
  },
  {
    id: "notif-2",
    title: "Pending Expert Sign-Off (Demo)",
    detail: "3 sample cases remain in Pending Verification status.",
    time: "1h ago",
  },
  {
    id: "notif-3",
    title: "Demo Environment Active",
    detail: "No backend or live agency database is connected.",
    time: "Session start",
  },
];
