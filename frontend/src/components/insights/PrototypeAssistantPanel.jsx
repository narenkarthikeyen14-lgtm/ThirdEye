import { useState } from "react";
import { Link } from "react-router-dom";
import { Cpu, Send, ShieldAlert } from "lucide-react";
import { askPrototypeCaseAssistant } from "../../services/caseInsightsService";

const QUICK_PROMPTS = [
  "Summarize this case.",
  "What evidence has been collected?",
  "Which examination records are pending?",
  "What information is missing?",
  "Which investigation tasks are overdue?",
  "What evidence relationships are awaiting review?",
];

/**
 * Transparent Rule-Based Prototype Case Assistant Panel.
 * Reads stored local records for the selected case only and refuses
 * unsupported, predictive, or suspect/guilt queries honestly.
 */
export default function PrototypeAssistantPanel({ caseId }) {
  const [questionInput, setQuestionInput] = useState("");
  const [messagesByCase, setMessagesByCase] = useState({});

  const messages = messagesByCase[caseId] || [];

  const submitQuestion = (textToAsk) => {
    const q = textToAsk.trim();
    if (!q || !caseId) return;

    const response = askPrototypeCaseAssistant(caseId, q);
    const askedAtLabel = response.askedAt
      ? new Date(response.askedAt).toLocaleTimeString()
      : "Just now";

    setMessagesByCase((prev) => {
      const prevList = prev[caseId] || [];
      const entry = {
        id: `qa-${caseId}-${prevList.length + 1}`,
        question: q,
        response,
        askedAtLabel,
      };
      return {
        ...prev,
        [caseId]: [entry, ...prevList],
      };
    });
    setQuestionInput("");
  };

  return (
    <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-5 shadow-panel space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-3">
        <div className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-[#00C8E8]" />
          <h2 className="text-sm font-semibold text-[#D8E2EA]">
            Prototype Case Assistant — Rule-Based
          </h2>
        </div>
        <span className="rounded border border-[#267BFF]/40 bg-[#101D2B] px-2 py-0.5 font-mono text-[10px] text-[#7CB2FF]">
          No External LLM Connected · FastAPI Ready
        </span>
      </div>

      <div className="flex items-start gap-2 rounded border border-amber-400/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
        <span>
          Answers are generated deterministically from stored records for Case{" "}
          <strong className="font-mono">{caseId}</strong>. Questions about
          suspect identity, guilt, or unsupported facts return an explicit
          limitation statement rather than fabricated text.
        </span>
      </div>

      {/* Quick Prompts */}
      <div>
        <p className="mb-2 font-mono text-[10px] uppercase tracking-wider text-[#8293A5]">
          Suggested Queries
        </p>
        <div className="flex flex-wrap gap-2">
          {QUICK_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => submitQuestion(prompt)}
              className="rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-2.5 py-1.5 text-[11px] text-[#D8E2EA] transition hover:border-[#00C8E8]/50 hover:text-[#00C8E8]"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>

      {/* Question Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submitQuestion(questionInput);
        }}
        className="flex flex-wrap gap-2"
      >
        <input
          type="text"
          aria-label="Ask Prototype Case Assistant"
          value={questionInput}
          onChange={(e) => setQuestionInput(e.target.value)}
          placeholder={`Ask about ${caseId} evidence, pending exams, missing fields, overdue tasks...`}
          className="flex-1 min-w-[220px] rounded-md border border-[#6E96B4]/25 bg-[#0B1018] px-3 py-2 text-xs text-[#D8E2EA] placeholder:text-[#8293A5]/65 focus:border-[#00C8E8] focus:outline-none"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-md bg-[#00C8E8] px-4 py-2 text-xs font-semibold text-[#050608] transition hover:bg-[#33D6F0]"
        >
          <Send className="h-3.5 w-3.5" />
          Ask Assistant
        </button>
      </form>

      {/* Response Feed */}
      <div className="space-y-3 pt-1">
        {messages.length === 0 ? (
          <div className="rounded-md border border-dashed border-[#6E96B4]/20 bg-[#0B1018] p-6 text-center text-xs text-[#8293A5]">
            Select a suggested query above or enter a question to inspect stored
            records for {caseId}.
          </div>
        ) : (
          messages.map((item) => (
            <article
              key={item.id}
              className="rounded-md border border-[#6E96B4]/20 bg-[#0B1018] p-4 text-xs space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6E96B4]/15 pb-2">
                <p className="font-semibold text-[#00C8E8]">
                  Q: {item.question}
                </p>
                <span className="font-mono text-[10px] text-[#8293A5]">
                  {item.askedAtLabel}
                </span>
              </div>

              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold text-[#D8E2EA]">
                    {item.response.title}
                  </h3>
                  <span
                    className={`rounded border px-1.5 py-0.5 font-mono text-[9px] ${
                      item.response.answeredFromData
                        ? "border-[#00C8E8]/40 bg-[#00C8E8]/10 text-[#00C8E8]"
                        : "border-amber-400/40 bg-amber-950/25 text-amber-200"
                    }`}
                  >
                    {item.response.answeredFromData
                      ? "Stored Record Query"
                      : "Limitation / Scope Notice"}
                  </span>
                </div>
                <p className="mt-1.5 leading-relaxed text-[#D8E2EA]">
                  {item.response.summary}
                </p>
              </div>

              {item.response.bulletPoints?.length > 0 && (
                <ul className="space-y-1 pl-4 list-disc text-[11px] text-[#D8E2EA]/90">
                  {item.response.bulletPoints.map((pt, i) => (
                    <li key={i}>{pt}</li>
                  ))}
                </ul>
              )}

              {item.response.supportingRecords?.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <span className="font-mono text-[10px] text-[#8293A5]">
                    Supporting Records:
                  </span>
                  {item.response.supportingRecords.map((sr, i) => (
                    <Link
                      key={`${item.id}-sr-${i}`}
                      to={sr.route}
                      className="rounded border border-[#267BFF]/35 bg-[#101D2B] px-2 py-0.5 font-mono text-[10px] text-[#7CB2FF] hover:border-[#00C8E8]/55 hover:text-[#00C8E8]"
                    >
                      {sr.id} ({sr.module})
                    </Link>
                  ))}
                </div>
              )}

              <p className="font-mono text-[10px] text-[#8293A5]">
                {item.response.disclaimer}
              </p>
            </article>
          ))
        )}
      </div>
    </div>
  );
}
