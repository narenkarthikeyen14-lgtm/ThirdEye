import { useMemo, useRef, useState } from "react";
import { Maximize2, Move, ZoomIn, ZoomOut } from "lucide-react";
import { GRAPH_NODE_CATEGORIES } from "../../services/correlationService";

const NODE_STYLE_BY_TYPE = {
  case: {
    stroke: "#00C8E8",
    fill: "#0B1926",
    accent: "#00C8E8",
    shape: "case",
    legendLabel: "Case Center",
  },
  image_evidence: {
    stroke: "#00C8E8",
    fill: "#0D1622",
    accent: "#00C8E8",
    shape: "square",
    legendLabel: "Image Evidence / Analysis",
  },
  video_evidence: {
    stroke: "#267BFF",
    fill: "#0D1624",
    accent: "#7CB2FF",
    shape: "video",
    legendLabel: "Video Evidence / CCTV",
  },
  fingerprint_evidence: {
    stroke: "#7CB2FF",
    fill: "#0E1725",
    accent: "#7CB2FF",
    shape: "hex",
    legendLabel: "Fingerprint Record",
  },
  dna_evidence: {
    stroke: "#38BDF8",
    fill: "#0B1826",
    accent: "#38BDF8",
    shape: "circle",
    legendLabel: "DNA Record",
  },
  lab_report: {
    stroke: "#F59E0B",
    fill: "#1A140A",
    accent: "#FCD34D",
    shape: "doc",
    legendLabel: "Laboratory Report",
  },
  observation: {
    stroke: "#CBD5E1",
    fill: "#111A24",
    accent: "#E2E8F0",
    shape: "diamond",
    legendLabel: "Investigator Observation",
  },
  document_evidence: {
    stroke: "#6E96B4",
    fill: "#0D141E",
    accent: "#9BAFBD",
    shape: "square",
    legendLabel: "Document / Audio Evidence",
  },
};

function computeDeterministicLayout(nodes, relationships) {
  const positions = new Map();
  const centerX = 460;
  const centerY = 300;

  const caseNode = nodes.find((n) => n.nodeType === "case");
  if (caseNode) {
    positions.set(caseNode.key, { x: centerX, y: centerY });
  }

  const primaryNodes = nodes.filter(
    (n) =>
      n.nodeType !== "case" &&
      n.nodeType !== "lab_report" &&
      n.nodeType !== "observation"
  );
  const secondaryNodes = nodes.filter(
    (n) => n.nodeType === "lab_report" || n.nodeType === "observation"
  );

  // Inner ring for primary evidence & discipline records
  const totalPrimary = Math.max(primaryNodes.length, 1);
  const innerRadius = primaryNodes.length > 8 ? 205 : 180;

  primaryNodes.forEach((node, idx) => {
    const angle = (idx / totalPrimary) * Math.PI * 2 - Math.PI / 2;
    positions.set(node.key, {
      x: centerX + Math.cos(angle) * innerRadius,
      y: centerY + Math.sin(angle) * innerRadius,
    });
  });

  // Outer ring for lab reports and investigator observations placed near their parent node
  const countByParent = new Map();
  secondaryNodes.forEach((node, globalIdx) => {
    const parentPos =
      (node.parentNodeKey && positions.get(node.parentNodeKey)) ||
      (() => {
        const linkedRel = relationships.find(
          (r) => r.sourceKey === node.key || r.targetKey === node.key
        );
        const peerKey =
          linkedRel?.sourceKey === node.key
            ? linkedRel.targetKey
            : linkedRel?.sourceKey;
        return peerKey ? positions.get(peerKey) : null;
      })();

    if (parentPos) {
      const siblingIdx = countByParent.get(node.parentNodeKey || "orphan") || 0;
      countByParent.set(node.parentNodeKey || "orphan", siblingIdx + 1);

      const dx = parentPos.x - centerX;
      const dy = parentPos.y - centerY;
      const baseAngle = Math.atan2(dy, dx);
      const offsetAngle = baseAngle + (siblingIdx - 0.5) * 0.28;
      positions.set(node.key, {
        x: centerX + Math.cos(offsetAngle) * (innerRadius + 95),
        y: centerY + Math.sin(offsetAngle) * (innerRadius + 95),
      });
    } else {
      const fallbackAngle =
        (globalIdx / Math.max(secondaryNodes.length, 1)) * Math.PI * 2;
      positions.set(node.key, {
        x: centerX + Math.cos(fallbackAngle) * (innerRadius + 95),
        y: centerY + Math.sin(fallbackAngle) * (innerRadius + 95),
      });
    }
  });

  return positions;
}

/**
 * Interactive SVG Evidence Relationship Graph with pan, zoom, category filter,
 * node selection, and edge inspection.
 */
export default function EvidenceGraphCanvas({
  nodes,
  relationships,
  categoryFilter,
  onCategoryFilterChange,
  selectedNodeKey,
  onSelectNode,
  selectedRelationshipId,
  onSelectRelationship,
}) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [isDragging, setIsDragging] = useState(false);
  const dragStartRef = useRef({ x: 0, y: 0, panX: 0, panY: 0 });

  const visibleNodes = useMemo(() => {
    if (categoryFilter === "all") return nodes;
    return nodes.filter(
      (n) => n.nodeType === "case" || n.categoryFilter === categoryFilter
    );
  }, [nodes, categoryFilter]);

  const visibleNodeKeys = useMemo(
    () => new Set(visibleNodes.map((n) => n.key)),
    [visibleNodes]
  );

  const visibleRelationships = useMemo(
    () =>
      relationships.filter(
        (rel) =>
          visibleNodeKeys.has(rel.sourceKey) && visibleNodeKeys.has(rel.targetKey)
      ),
    [relationships, visibleNodeKeys]
  );

  const positions = useMemo(
    () => computeDeterministicLayout(visibleNodes, visibleRelationships),
    [visibleNodes, visibleRelationships]
  );

  const handleZoomIn = () => setZoom((z) => Math.min(2.2, +(z + 0.2).toFixed(2)));
  const handleZoomOut = () => setZoom((z) => Math.max(0.5, +(z - 0.2).toFixed(2)));
  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleWheel = (e) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.1 : -0.1;
    setZoom((z) => Math.min(2.2, Math.max(0.5, +(z + delta).toFixed(2))));
  };

  const handlePointerDown = (e) => {
    if (e.target.closest("[data-graph-interactive='true']")) return;
    setIsDragging(true);
    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      panX: pan.x,
      panY: pan.y,
    };
  };

  const handlePointerMove = (e) => {
    if (!isDragging) return;
    setPan({
      x: dragStartRef.current.panX + (e.clientX - dragStartRef.current.x),
      y: dragStartRef.current.panY + (e.clientY - dragStartRef.current.y),
    });
  };

  const handlePointerUp = () => {
    setIsDragging(false);
  };

  const renderNodeGlyph = (node, style, isSelected) => {
    const r = node.nodeType === "case" ? 26 : 19;
    const strokeWidth = isSelected ? 2.6 : 1.5;

    if (style.shape === "case") {
      return (
        <>
          <polygon
            points={`0,${-r} ${r},0 0,${r} ${-r},0`}
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <circle cx="0" cy="0" r="6" fill="#00C8E8" />
        </>
      );
    }
    if (style.shape === "square") {
      return (
        <>
          <rect
            x={-r}
            y={-r}
            width={r * 2}
            height={r * 2}
            rx="5"
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <rect
            x="-6"
            y="-6"
            width="12"
            height="12"
            rx="2"
            fill="none"
            stroke={style.accent}
            strokeWidth="1.5"
          />
        </>
      );
    }
    if (style.shape === "video") {
      return (
        <>
          <rect
            x={-r - 2}
            y={-r + 3}
            width={(r + 2) * 2}
            height={(r - 3) * 2}
            rx="6"
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <polygon points="-4,-5 7,0 -4,5" fill={style.accent} />
        </>
      );
    }
    if (style.shape === "hex") {
      return (
        <>
          <polygon
            points={`0,${-r} ${r * 0.88},${-r * 0.48} ${r * 0.88},${r * 0.48} 0,${r} ${
              -r * 0.88
            },${r * 0.48} ${-r * 0.88},${-r * 0.48}`}
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <circle
            cx="0"
            cy="0"
            r="6.5"
            fill="none"
            stroke={style.accent}
            strokeWidth="1.5"
          />
          <circle cx="0" cy="0" r="2.2" fill={style.accent} />
        </>
      );
    }
    if (style.shape === "doc") {
      return (
        <>
          <rect
            x={-r + 2}
            y={-r}
            width={(r - 2) * 2}
            height={r * 2}
            rx="4"
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <line
            x1="-7"
            y1="-4"
            x2="7"
            y2="-4"
            stroke={style.accent}
            strokeWidth="1.5"
          />
          <line
            x1="-7"
            y1="2"
            x2="7"
            y2="2"
            stroke={style.accent}
            strokeWidth="1.5"
          />
        </>
      );
    }
    if (style.shape === "diamond") {
      return (
        <>
          <polygon
            points={`0,${-r} ${r},0 0,${r} ${-r},0`}
            fill={style.fill}
            stroke={style.stroke}
            strokeWidth={strokeWidth}
          />
          <circle cx="0" cy="0" r="3" fill={style.accent} />
        </>
      );
    }
    return (
      <>
        <circle
          cx="0"
          cy="0"
          r={r}
          fill={style.fill}
          stroke={style.stroke}
          strokeWidth={strokeWidth}
        />
        <circle cx="-4" cy="0" r="2.4" fill={style.accent} />
        <circle cx="4" cy="0" r="2.4" fill={style.accent} />
      </>
    );
  };

  return (
    <div className="rounded-lg border border-[#6E96B4]/20 bg-[#0D141E] p-4 shadow-panel">
      {/* Graph Toolbar & Category Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#6E96B4]/15 pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {GRAPH_NODE_CATEGORIES.map((cat) => {
            const active = categoryFilter === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => onCategoryFilterChange(cat.id)}
                className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition ${
                  active
                    ? "border-[#00C8E8]/55 bg-[#00C8E8]/15 text-[#00C8E8]"
                    : "border-[#6E96B4]/20 bg-[#0B1018] text-[#8293A5] hover:border-[#6E96B4]/40 hover:text-[#D8E2EA]"
                }`}
              >
                {cat.label}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-1.5">
          <span className="mr-1 inline-flex items-center gap-1 font-mono text-[10px] text-[#8293A5]">
            <Move className="h-3 w-3" />
            Drag to pan · {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={handleZoomOut}
            aria-label="Zoom out graph"
            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:border-[#00C8E8]/50 hover:text-[#D8E2EA]"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={handleZoomIn}
            aria-label="Zoom in graph"
            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:border-[#00C8E8]/50 hover:text-[#D8E2EA]"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={handleResetView}
            aria-label="Reset graph zoom and pan"
            className="rounded border border-[#6E96B4]/25 bg-[#0B1018] p-1.5 text-[#8293A5] hover:border-[#00C8E8]/50 hover:text-[#D8E2EA]"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Interactive SVG Viewport */}
      <div
        onWheel={handleWheel}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={handlePointerUp}
        className={`relative mt-3 h-[470px] w-full overflow-hidden rounded-lg border border-[#6E96B4]/15 bg-[#050608] select-none ${
          isDragging ? "cursor-grabbing" : "cursor-grab"
        }`}
      >
        {/* Subtle technical grid */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-20"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(110,150,180,0.12) 1px, transparent 1px), linear-gradient(to bottom, rgba(110,150,180,0.12) 1px, transparent 1px)",
            backgroundSize: "32px 32px",
          }}
        />

        {visibleNodes.length <= 1 ? (
          <div className="relative z-10 flex h-full flex-col items-center justify-center p-6 text-center">
            <p className="text-sm font-medium text-[#D8E2EA]">
              No matching nodes in this category filter
            </p>
            <p className="mt-1 max-w-md text-xs text-[#8293A5]">
              Switch back to &ldquo;All Categories&rdquo; or register Evidence,
              Image, CCTV, Fingerprint, or DNA records under this Case.
            </p>
          </div>
        ) : (
          <svg
            viewBox="-20 -35 960 675"
            className="h-full w-full"
            role="img"
            aria-label="Interactive Evidence Relationship Graph"
          >
            <g
              transform={`translate(${pan.x}, ${pan.y}) translate(460, 300) scale(${zoom}) translate(-460, -300)`}
            >
              {/* Edges */}
              {visibleRelationships.map((rel) => {
                const p1 = positions.get(rel.sourceKey);
                const p2 = positions.get(rel.targetKey);
                if (!p1 || !p2) return null;

                const isSelected = selectedRelationshipId === rel.id;
                const isConnectedToSelectedNode =
                  selectedNodeKey &&
                  (rel.sourceKey === selectedNodeKey ||
                    rel.targetKey === selectedNodeKey);

                const isMetadataSuggestion =
                  rel.category === "Similar Collection Location" ||
                  rel.category === "Overlapping Time Period" ||
                  rel.category === "Shared Laboratory Reference";

                const strokeColor = isSelected
                  ? "#00C8E8"
                  : rel.reviewStatus === "Rejected"
                    ? "#EF4444"
                    : isMetadataSuggestion
                      ? "#F59E0B"
                      : rel.originType === "MANUAL_INVESTIGATOR"
                        ? "#E2E8F0"
                        : "#267BFF";

                const midX = (p1.x + p2.x) / 2;
                const midY = (p1.y + p2.y) / 2;

                return (
                  <g
                    key={rel.id}
                    data-graph-interactive="true"
                    onClick={() => onSelectRelationship(rel.id)}
                    className="cursor-pointer"
                  >
                    <line
                      x1={p1.x}
                      y1={p1.y}
                      x2={p2.x}
                      y2={p2.y}
                      stroke="transparent"
                      strokeWidth="12"
                    />
                    <line
                      x1={p1.x}
                      y1={p1.y}
                      x2={p2.x}
                      y2={p2.y}
                      stroke={strokeColor}
                      strokeOpacity={
                        isSelected || isConnectedToSelectedNode ? 0.95 : 0.42
                      }
                      strokeWidth={isSelected ? 2.8 : 1.5}
                      strokeDasharray={
                        isMetadataSuggestion || rel.reviewStatus === "Rejected"
                          ? "5 4"
                          : undefined
                      }
                    />
                    {isSelected && (
                      <g transform={`translate(${midX}, ${midY})`}>
                        <rect
                          x="-44"
                          y="-10"
                          width="88"
                          height="20"
                          rx="4"
                          fill="#050608"
                          stroke="#00C8E8"
                          strokeWidth="1"
                        />
                        <text
                          x="0"
                          y="3"
                          textAnchor="middle"
                          fill="#00C8E8"
                          fontSize="8.5"
                          fontFamily="monospace"
                        >
                          {rel.id.slice(0, 14)}
                        </text>
                      </g>
                    )}
                  </g>
                );
              })}

              {/* Nodes */}
              {visibleNodes.map((node) => {
                const pos = positions.get(node.key);
                if (!pos) return null;
                const style =
                  NODE_STYLE_BY_TYPE[node.nodeType] ||
                  NODE_STYLE_BY_TYPE.document_evidence;
                const isSelected = selectedNodeKey === node.key;

                return (
                  <g
                    key={node.key}
                    data-graph-interactive="true"
                    transform={`translate(${pos.x}, ${pos.y})`}
                    onClick={() => onSelectNode(node.key)}
                    className="cursor-pointer"
                  >
                    {isSelected && (
                      <circle
                        cx="0"
                        cy="0"
                        r={node.nodeType === "case" ? 34 : 26}
                        fill="none"
                        stroke="#00C8E8"
                        strokeOpacity="0.45"
                        strokeWidth="1.5"
                        strokeDasharray="3 3"
                      />
                    )}
                    {renderNodeGlyph(node, style, isSelected)}
                    <text
                      x="0"
                      y={node.nodeType === "case" ? 40 : 32}
                      textAnchor="middle"
                      fill="#D8E2EA"
                      fontSize="10"
                      fontWeight="600"
                      fontFamily="monospace"
                    >
                      {node.label.length > 16
                        ? `${node.label.slice(0, 15)}…`
                        : node.label}
                    </text>
                  </g>
                );
              })}
            </g>
          </svg>
        )}
      </div>

      {/* Visual Legend */}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-[#6E96B4]/15 pt-3 text-[11px] text-[#8293A5]">
        {Object.entries(NODE_STYLE_BY_TYPE).map(([key, cfg]) => (
          <div key={key} className="flex items-center gap-1.5">
            <span
              className="inline-block h-2.5 w-2.5 rounded-xs border"
              style={{
                borderColor: cfg.stroke,
                backgroundColor: cfg.fill,
              }}
            />
            <span>{cfg.legendLabel}</span>
          </div>
        ))}
        <div className="ml-auto flex items-center gap-3 font-mono text-[10px]">
          <span className="text-[#7CB2FF]">─── Evidence / Case Link</span>
          <span className="text-amber-300">- - - Metadata Correlation</span>
        </div>
      </div>
    </div>
  );
}
