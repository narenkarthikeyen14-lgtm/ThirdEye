import { useEffect, useState } from "react";
import {
  Activity,
  Briefcase,
  ClipboardCheck,
  Clock,
  Cpu,
  Dna,
  FileText,
  Fingerprint,
  HardDrive,
  Network,
  ScanSearch,
  Video,
} from "lucide-react";
import { getCaseDashboardMetrics } from "../../services/caseService";
import { getTotalEvidenceCount } from "../../services/evidenceService";
import { getTotalImageAnalysisCount } from "../../services/imageAnalysisService";
import { getTotalVideoAnalysisCount } from "../../services/videoIntelligenceService";
import { getTotalFingerprintCount } from "../../services/fingerprintService";
import { getTotalDnaCount } from "../../services/dnaService";
import { getGlobalCorrelationMetrics } from "../../services/correlationService";
import { getTaskDashboardMetrics } from "../../services/investigationTaskService";
import { getGlobalInsightsSummary } from "../../services/caseInsightsService";
import { getReportDashboardMetrics } from "../../services/reportService";

/**
 * Overview statistics cards dynamically derived from local demonstration
 * cases, evidence items, image analyses, CCTV video analyses, and fingerprint records.
 */
export default function StatCards() {
  const [metrics, setMetrics] = useState({
    totalCases: 0,
    activeInvestigations: 0,
    pendingReviews: 0,
    closedCases: 0,
    criticalCount: 0,
  });
  const [correlationMetrics, setCorrelationMetrics] = useState({
    totalRelationships: 0,
    pendingReviews: 0,
    verifiedRelationships: 0,
  });
  const [insightsSummary, setInsightsSummary] = useState({
    casesCount: 0,
    reviewedCases: 0,
    totalFindings: 0,
  });
  const [totalAnalyses, setTotalAnalyses] = useState(0);
  const [totalVideoAnalyses, setTotalVideoAnalyses] = useState(0);
  const [totalFingerprints, setTotalFingerprints] = useState(0);
  const [totalDna, setTotalDna] = useState(0);
  const [taskMetrics, setTaskMetrics] = useState({
    totalTasks: 0,
    openTasks: 0,
    inProgressTasks: 0,
    blockedTasks: 0,
    completedTasks: 0,
  });
  const [reportMetrics, setReportMetrics] = useState({
    totalReports: 0,
    draftReports: 0,
    submittedReports: 0,
    approvedReports: 0,
  });
  const [loading, setLoading] = useState(true);
  const [metricsUnavailable, setMetricsUnavailable] = useState(false);

  useEffect(() => {
    let active = true;

    Promise.allSettled([
      getCaseDashboardMetrics(),
      getGlobalCorrelationMetrics(),
      getGlobalInsightsSummary(),
      getTotalImageAnalysisCount(),
      getTotalVideoAnalysisCount(),
      getTotalFingerprintCount(),
      getTotalDnaCount(),
      getTaskDashboardMetrics(""),
      getReportDashboardMetrics(),
    ])
      .then(([caseRes, corrRes, insRes, imgRes, vidRes, fpRes, dnaRes, taskRes, rptRes]) => {
        if (!active) return;

        if (caseRes.status === "fulfilled" && caseRes.value) {
          setMetrics(caseRes.value);
          setMetricsUnavailable(false);
        } else {
          setMetricsUnavailable(true);
        }

        if (corrRes.status === "fulfilled" && corrRes.value) {
          setCorrelationMetrics(corrRes.value);
        }

        if (insRes.status === "fulfilled" && insRes.value) {
          setInsightsSummary(insRes.value);
        }

        if (imgRes.status === "fulfilled" && typeof imgRes.value === "number") {
          setTotalAnalyses(imgRes.value);
        }

        if (vidRes.status === "fulfilled" && typeof vidRes.value === "number") {
          setTotalVideoAnalyses(vidRes.value);
        }

        if (fpRes.status === "fulfilled" && typeof fpRes.value === "number") {
          setTotalFingerprints(fpRes.value);
        }

        if (dnaRes.status === "fulfilled" && typeof dnaRes.value === "number") {
          setTotalDna(dnaRes.value);
        }

        if (taskRes.status === "fulfilled" && taskRes.value) {
          setTaskMetrics(taskRes.value);
        }

        if (rptRes.status === "fulfilled" && rptRes.value) {
          setReportMetrics(rptRes.value);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const totalEvidence = getTotalEvidenceCount();

  const formatMetricValue = (val) => {
    if (metricsUnavailable) return "—";
    if (loading) return "…";
    return String(val);
  };

  const cards = [
    {
      id: "total-cases",
      label: "Total Cases",
      value: formatMetricValue(metrics.totalCases),
      note: metricsUnavailable
        ? "Case metrics unavailable"
        : `${metrics.closedCases} closed`,
      delta: metricsUnavailable
        ? "API unavailable"
        : `${metrics.criticalCount} critical`,
      icon: Briefcase,
    },
    {
      id: "active-investigations",
      label: "Active Investigations",
      value: formatMetricValue(metrics.activeInvestigations),
      note: "Open & Under Investigation",
      delta: metricsUnavailable ? "API unavailable" : "Live PostgreSQL",
      icon: Activity,
    },
    {
      id: "evidence-items",
      label: "Evidence Items",
      value: String(totalEvidence),
      note: "IndexedDB prototype vault",
      delta: "Local prototype",
      icon: HardDrive,
    },
    {
      id: "pending-reviews",
      label: "Pending Reviews",
      value: formatMetricValue(metrics.pendingReviews),
      note: "Cases in Pending Review",
      delta: metricsUnavailable ? "API unavailable" : "Live PostgreSQL",
      icon: Clock,
    },
    {
      id: "image-analyses",
      label: "Image Analyses",
      value: String(totalAnalyses),
      note: "Simulated demo reviews",
      delta: "Working copy only",
      icon: ScanSearch,
    },
    {
      id: "video-analyses",
      label: "Video Analyses",
      value: String(totalVideoAnalyses),
      note: "CCTV intelligence records",
      delta: "Simulated CV demo",
      icon: Video,
    },
    {
      id: "fingerprint-records",
      label: "Fingerprint Records",
      value: String(totalFingerprints),
      note: "Manual examination only",
      delta: "No NAFIS link",
      icon: Fingerprint,
    },
    {
      id: "dna-records",
      label: "DNA Records",
      value: String(totalDna),
      note: "Lab report & profile registry",
      delta: "Lab auth req",
      icon: Dna,
    },
    {
      id: "correlation-links",
      label: "Correlation Reviews",
      value: String(correlationMetrics.pendingReviews),
      note: `${correlationMetrics.totalRelationships} potential · ${correlationMetrics.verifiedRelationships} verified`,
      delta: "Metadata rules",
      icon: Network,
    },
    {
      id: "investigation-tasks",
      label: "Investigation Tasks",
      value: String(taskMetrics.totalTasks),
      note: `${taskMetrics.inProgressTasks} active · ${taskMetrics.completedTasks} done`,
      delta:
        taskMetrics.blockedTasks > 0
          ? `${taskMetrics.blockedTasks} blocked`
          : `${taskMetrics.openTasks} open`,
      icon: ClipboardCheck,
    },
    {
      id: "case-insights",
      label: "Case Completeness Gaps",
      value: String(insightsSummary.totalFindings),
      note: `${insightsSummary.reviewedCases}/${insightsSummary.casesCount} cases reviewed`,
      delta: "Rule-based audit",
      icon: Cpu,
    },
    {
      id: "investigation-reports",
      label: "Investigation Reports",
      value: String(reportMetrics.totalReports),
      note: `${reportMetrics.approvedReports} approved · ${reportMetrics.submittedReports} submitted`,
      delta: `${reportMetrics.draftReports} draft`,
      icon: FileText,
    },
  ];

  return (
    <section aria-label="Dashboard Overview Statistics">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {cards.map((stat) => {
          const Icon = stat.icon;
          return (
            <article
              key={stat.id}
              className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 transition-colors hover:border-[rgba(0,200,232,0.35)]"
            >
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-medium text-[#8293A5]">
                    {stat.label}
                  </p>
                  <p className="mt-2 text-2xl sm:text-[28px] font-semibold tracking-tight text-[#D8E2EA] leading-none">
                    {stat.value}
                  </p>
                </div>

                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-[rgba(0,200,232,0.3)] bg-[#101D2B] text-[#00C8E8]">
                  <Icon className="h-4 w-4" />
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between gap-2 border-t border-[rgba(110,150,180,0.12)] pt-3 text-[11px]">
                <span className="text-[#8293A5]">{stat.note}</span>
                <span className="font-mono-tech text-[#00C8E8]">
                  {stat.delta}
                </span>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
