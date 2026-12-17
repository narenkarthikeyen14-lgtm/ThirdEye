import { useState } from "react";
import {
  AlertTriangle,
  Clock,
  ListChecks,
  Pencil,
  Plus,
  Trash2,
} from "lucide-react";
import {
  VIDEO_EVENT_CATEGORIES,
  VIDEO_REVIEW_STATUSES,
  formatVideoTimestamp,
} from "../../services/videoIntelligenceService";

function getEventStatusClass(status) {
  switch (status) {
    case "Reviewed":
      return "border-[#00C8E8]/55 bg-[#00C8E8]/12 text-[#00C8E8]";
    case "Under Review":
      return "border-[#267BFF]/50 bg-[#267BFF]/15 text-[#7CB2FF]";
    case "Pending Review":
    default:
      return "border-amber-500/40 bg-amber-950/30 text-amber-300";
  }
}

/**
 * Dedicated CCTV Event Timeline supporting manual event creation, editing,
 * confirmation-gated deletion, comments, frame linkage, and review status updates.
 */
export default function VideoEventTimeline({
  events = [],
  frames = [],
  currentTime = 0,
  onAddEvent,
  onUpdateEvent,
  onDeleteEvent,
  onSeekTo,
}) {
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [timestampSec, setTimestampSec] = useState("0");
  const [category, setCategory] = useState(VIDEO_EVENT_CATEGORIES[0]);
  const [description, setDescription] = useState("");
  const [frameId, setFrameId] = useState("");
  const [comments, setComments] = useState("");
  const [reviewStatus, setReviewStatus] = useState("Pending Review");
  const [formError, setFormError] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const openCreateForm = () => {
    setEditingId(null);
    setTimestampSec(currentTime.toFixed(2));
    setCategory(VIDEO_EVENT_CATEGORIES[0]);
    setDescription("");
    setFrameId(frames[0]?.id || "");
    setComments("");
    setReviewStatus("Pending Review");
    setFormError("");
    setFormOpen(true);
  };

  const openEditForm = (evt) => {
    setEditingId(evt.id);
    setTimestampSec(String(evt.timestamp ?? 0));
    setCategory(evt.category || VIDEO_EVENT_CATEGORIES[0]);
    setDescription(evt.description || "");
    setFrameId(evt.frameId || "");
    setComments(evt.comments || "");
    setReviewStatus(evt.reviewStatus || "Pending Review");
    setFormError("");
    setFormOpen(true);
  };

  const handleSave = (e) => {
    e.preventDefault();
    const parsedTime = Number(timestampSec);
    if (Number.isNaN(parsedTime) || parsedTime < 0) {
      setFormError("Enter a valid timestamp in seconds (>= 0).");
      return;
    }
    if (!description.trim()) {
      setFormError("Event description is required.");
      return;
    }

    const payload = {
      timestamp: parsedTime,
      timestampFormatted: formatVideoTimestamp(parsedTime),
      category,
      description: description.trim(),
      frameId,
      comments: comments.trim(),
      reviewStatus,
    };

    if (editingId) {
      onUpdateEvent(editingId, payload);
    } else {
      onAddEvent({
        ...payload,
        id: `evt-${Date.now()}`,
        source: "MANUAL",
      });
    }

    setFormOpen(false);
    setEditingId(null);
  };

  return (
    <section
      aria-label="CCTV Event Timeline"
      className="rounded-xl border border-[rgba(110,150,180,0.18)] bg-[#0D141E] p-4 sm:p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[rgba(110,150,180,0.14)] pb-3">
        <div className="flex items-center gap-2">
          <ListChecks className="h-4 w-4 text-[#00C8E8]" />
          <h2 className="text-sm font-semibold uppercase tracking-wider text-[#D8E2EA]">
            Event Timeline
          </h2>
          <span className="font-mono-tech rounded border border-[rgba(0,200,232,0.35)] bg-[#101D2B] px-2 py-0.5 text-[10px] text-[#00C8E8]">
            {events.length} {events.length === 1 ? "EVENT" : "EVENTS"}
          </span>
        </div>

        <button
          type="button"
          onClick={openCreateForm}
          className="te-btn-primary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Add Event</span>
        </button>
      </div>

      {/* Add / Edit Event Form */}
      {formOpen && (
        <form
          onSubmit={handleSave}
          className="rounded-lg border border-[rgba(0,200,232,0.35)] bg-[#0B1018] p-4 space-y-3"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold text-[#D8E2EA]">
              {editingId ? "Edit Timeline Event" : "Add Manual Timeline Event"}
            </h3>
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="text-xs text-[#8293A5] hover:text-[#D8E2EA] cursor-pointer"
            >
              Cancel
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="space-y-1">
              <label
                htmlFor="evt-timestamp"
                className="block text-[11px] text-[#8293A5]"
              >
                Timestamp (sec)
              </label>
              <input
                id="evt-timestamp"
                type="number"
                step="0.01"
                min="0"
                value={timestampSec}
                onChange={(e) => setTimestampSec(e.target.value)}
                className="te-input w-full px-2.5 py-1.5 text-xs"
              />
            </div>

            <div className="space-y-1">
              <label
                htmlFor="evt-category"
                className="block text-[11px] text-[#8293A5]"
              >
                Category
              </label>
              <select
                id="evt-category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="te-input w-full px-2.5 py-1.5 text-xs cursor-pointer"
              >
                {VIDEO_EVENT_CATEGORIES.map((cat) => (
                  <option key={cat} value={cat} className="bg-[#0B1018]">
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="evt-frame"
                className="block text-[11px] text-[#8293A5]"
              >
                Associated Frame
              </label>
              <select
                id="evt-frame"
                value={frameId}
                onChange={(e) => setFrameId(e.target.value)}
                className="te-input w-full px-2.5 py-1.5 text-xs cursor-pointer"
              >
                <option value="" className="bg-[#0B1018]">
                  None
                </option>
                {frames.map((f) => (
                  <option key={f.id} value={f.id} className="bg-[#0B1018]">
                    {f.id} ({f.timestampFormatted})
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label
                htmlFor="evt-status"
                className="block text-[11px] text-[#8293A5]"
              >
                Review Status
              </label>
              <select
                id="evt-status"
                value={reviewStatus}
                onChange={(e) => setReviewStatus(e.target.value)}
                className="te-input w-full px-2.5 py-1.5 text-xs cursor-pointer"
              >
                {VIDEO_REVIEW_STATUSES.map((st) => (
                  <option key={st} value={st} className="bg-[#0B1018]">
                    {st}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1">
              <label
                htmlFor="evt-description"
                className="block text-[11px] text-[#8293A5]"
              >
                Event Description
              </label>
              <input
                id="evt-description"
                type="text"
                placeholder="Describe observed activity..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="te-input w-full px-3 py-1.5 text-xs"
              />
            </div>
            <div className="space-y-1">
              <label
                htmlFor="evt-comments"
                className="block text-[11px] text-[#8293A5]"
              >
                Investigator Comments
              </label>
              <input
                id="evt-comments"
                type="text"
                placeholder="Optional verification notes..."
                value={comments}
                onChange={(e) => setComments(e.target.value)}
                className="te-input w-full px-3 py-1.5 text-xs"
              />
            </div>
          </div>

          {formError && (
            <p role="alert" className="text-xs text-red-400">
              {formError}
            </p>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              className="te-btn-primary px-4 py-1.5 text-xs font-semibold cursor-pointer"
            >
              {editingId ? "Save Event Changes" : "Save Event"}
            </button>
          </div>
        </form>
      )}

      {/* Event List */}
      {events.length === 0 ? (
        <div className="rounded-lg border border-[rgba(110,150,180,0.14)] bg-[#0B1018] p-6 text-center">
          <p className="text-xs font-medium text-[#D8E2EA]">
            No timeline events logged yet
          </p>
          <p className="mt-1 text-[11px] text-[#8293A5]">
            Click &ldquo;Add Event&rdquo; to annotate timestamps manually or
            import simulated demo cues from Activity Analysis.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {events.map((evt) => (
            <div
              key={evt.id}
              className="rounded-lg border border-[rgba(110,150,180,0.16)] bg-[#0B1018] p-3.5 text-xs space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onSeekTo(evt.timestamp)}
                    className="inline-flex items-center gap-1 font-mono-tech rounded border border-[rgba(0,200,232,0.4)] bg-[#101D2B] px-2 py-0.5 text-[11px] text-[#00C8E8] hover:border-[#00C8E8] cursor-pointer"
                  >
                    <Clock className="h-3 w-3" />
                    <span>{evt.timestampFormatted}</span>
                  </button>

                  <span className="rounded border border-[rgba(110,150,180,0.28)] bg-[#0D141E] px-2 py-0.5 text-[11px] font-medium text-[#D8E2EA]">
                    {evt.category}
                  </span>

                  <span
                    className={`font-mono-tech rounded border px-1.5 py-0.5 text-[10px] uppercase ${
                      evt.source === "SIMULATED_AI"
                        ? "border-amber-500/40 bg-amber-950/25 text-amber-300"
                        : "border-[#267BFF]/45 bg-[#267BFF]/15 text-[#7CB2FF]"
                    }`}
                  >
                    {evt.source === "SIMULATED_AI" ? "SIMULATED AI" : "MANUAL"}
                  </span>

                  {evt.frameId && (
                    <span className="font-mono-tech text-[10px] text-[#8293A5]">
                      Frame: {evt.frameId}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-1.5">
                  <select
                    value={evt.reviewStatus}
                    onChange={(e) =>
                      onUpdateEvent(evt.id, { reviewStatus: e.target.value })
                    }
                    aria-label={`Review status for event ${evt.id}`}
                    className={`rounded border px-2 py-0.5 text-[11px] font-medium bg-[#0D141E] cursor-pointer ${getEventStatusClass(
                      evt.reviewStatus
                    )}`}
                  >
                    {VIDEO_REVIEW_STATUSES.map((st) => (
                      <option key={st} value={st} className="bg-[#0B1018]">
                        {st}
                      </option>
                    ))}
                  </select>

                  <button
                    type="button"
                    onClick={() => openEditForm(evt)}
                    aria-label={`Edit event ${evt.id}`}
                    className="rounded border border-[rgba(110,150,180,0.2)] bg-[#0D141E] p-1 text-[#8293A5] hover:text-[#00C8E8] cursor-pointer"
                  >
                    <Pencil className="h-3 w-3" />
                  </button>

                  <button
                    type="button"
                    onClick={() => setConfirmDeleteId(evt.id)}
                    aria-label={`Delete event ${evt.id}`}
                    className="rounded border border-[rgba(110,150,180,0.2)] bg-[#0D141E] p-1 text-[#8293A5] hover:text-red-400 cursor-pointer"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>

              <p className="text-[#D8E2EA] leading-relaxed">
                {evt.description}
              </p>

              {evt.comments && (
                <p className="text-[11px] text-[#8293A5]">
                  Comment: {evt.comments}
                </p>
              )}

              {confirmDeleteId === evt.id && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-red-500/40 bg-red-950/25 px-3 py-2 text-[11px] text-red-200">
                  <span className="inline-flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 text-red-400" />
                    Confirm removal of this timeline event?
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(null)}
                      className="rounded border border-[rgba(110,150,180,0.3)] px-2 py-0.5 text-[#D8E2EA] cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        onDeleteEvent(evt.id);
                        setConfirmDeleteId(null);
                      }}
                      className="rounded bg-red-600 px-2.5 py-0.5 font-semibold text-white cursor-pointer"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
