"use client";

import { useEffect, useMemo } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  MarkerType,
  Handle,
  Position,
  useNodesState,
  useEdgesState,
  type Node,
  type Edge,
  type NodeProps,
  BackgroundVariant,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

// ── Types ──────────────────────────────────────────────────────────────

interface GraphNode {
  id: string;
  name: string;
  fullName: string;
  language: string | null;
  description: string | null;
}

interface GraphEdge {
  id: string;
  sourceRepoId: string;
  targetRepoId: string;
  dependencyType: string;
  evidence: Record<string, string> | null;
  description: string | null;
  confidence: number;
}

export interface RepoGraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

// ── Constants ──────────────────────────────────────────────────────────

const LANGUAGE_COLORS: Record<string, string> = {
  Python: "#3572A5",
  TypeScript: "#3178c6",
  JavaScript: "#f1e05a",
  Go: "#00ADD8",
  Rust: "#dea584",
  Java: "#b07219",
  Ruby: "#701516",
  PHP: "#4F5D95",
  "C#": "#178600",
  Swift: "#F05138",
  Kotlin: "#A97BFF",
  C: "#555555",
  "C++": "#f34b7d",
};

const DEP_COLORS: Record<string, string> = {
  api_consumer: "#3b82f6",
  package: "#8b5cf6",
  env_config: "#f59e0b",
  docker: "#06b6d4",
  shared_db: "#ef4444",
  shared_schema: "#10b981",
  unknown: "#94a3b8",
};

const DEP_LABELS: Record<string, string> = {
  api_consumer: "API",
  package: "Package",
  env_config: "Env",
  docker: "Docker",
  shared_db: "DB",
  shared_schema: "Schema",
  unknown: "Link",
};

const DEP_LABELS_FULL: Record<string, string> = {
  api_consumer: "API Consumer",
  package: "Package",
  env_config: "Env / Config",
  docker: "Docker",
  shared_db: "Shared DB",
  shared_schema: "Shared Schema",
  unknown: "Unknown",
};

// ── Custom Node ────────────────────────────────────────────────────────

type RepoNodeData = {
  label: string;
  fullName: string;
  language: string | null;
  description: string | null;
  edgeCount: number;
};

function RepoNode({ data }: NodeProps<Node<RepoNodeData>>) {
  const langColor = LANGUAGE_COLORS[data.language || ""] || "#94a3b8";

  return (
    <div className="group relative">
      <Handle type="target" position={Position.Top} className="!bg-transparent !border-0 !w-3 !h-3" />
      <Handle type="source" position={Position.Bottom} className="!bg-transparent !border-0 !w-3 !h-3" />
      <Handle type="target" position={Position.Left} className="!bg-transparent !border-0 !w-3 !h-3" />
      <Handle type="source" position={Position.Right} className="!bg-transparent !border-0 !w-3 !h-3" />

      <div
        className="rounded-xl border-2 bg-white px-4 py-3 shadow-sm transition-shadow hover:shadow-md"
        style={{ borderColor: langColor }}
      >
        {/* Language dot + name */}
        <div className="flex items-center gap-2">
          <span
            className="h-2.5 w-2.5 shrink-0 rounded-full"
            style={{ backgroundColor: langColor }}
          />
          <span className="text-sm font-semibold text-gray-900">
            {data.label}
          </span>
        </div>

        {/* Description */}
        {data.description && (
          <p className="mt-1 max-w-[180px] truncate text-[11px] text-gray-400">
            {data.description}
          </p>
        )}

        {/* Footer: language + connections */}
        <div className="mt-1.5 flex items-center gap-2 text-[10px] text-gray-400">
          {data.language && (
            <span
              className="rounded-full px-1.5 py-px font-medium"
              style={{
                backgroundColor: langColor + "15",
                color: langColor,
              }}
            >
              {data.language}
            </span>
          )}
          {data.edgeCount > 0 && (
            <span>{data.edgeCount} link{data.edgeCount !== 1 ? "s" : ""}</span>
          )}
        </div>
      </div>
    </div>
  );
}

const nodeTypes = { repo: RepoNode };

// ── Layout helpers ─────────────────────────────────────────────────────

/**
 * Simple force-directed layout computed once.
 * Arranges nodes in a circle then applies a few iterations of repulsion + attraction.
 */
function computeLayout(
  graphNodes: GraphNode[],
  graphEdges: GraphEdge[],
): { x: number; y: number; id: string }[] {
  const n = graphNodes.length;
  if (n === 0) return [];

  // Start in circle
  const cx = 400;
  const cy = 300;
  const radius = Math.max(200, n * 50);
  const positions = graphNodes.map((node, i) => {
    const angle = (2 * Math.PI * i) / n - Math.PI / 2;
    return {
      id: node.id,
      x: cx + radius * Math.cos(angle),
      y: cy + radius * Math.sin(angle),
      vx: 0,
      vy: 0,
    };
  });

  const posMap = new Map(positions.map((p) => [p.id, p]));

  // Run 200 iterations of force simulation
  for (let iter = 0; iter < 200; iter++) {
    const alpha = 1 - iter / 200;

    for (const p of positions) {
      // Center gravity
      p.vx += (cx - p.x) * 0.0003;
      p.vy += (cy - p.y) * 0.0003;

      // Repulsion
      for (const q of positions) {
        if (q.id === p.id) continue;
        const dx = p.x - q.x;
        const dy = p.y - q.y;
        const dist = Math.sqrt(dx * dx + dy * dy) || 1;
        const force = 20000 / (dist * dist);
        p.vx += (dx / dist) * force * alpha;
        p.vy += (dy / dist) * force * alpha;
      }
    }

    // Edge attraction
    for (const edge of graphEdges) {
      const s = posMap.get(edge.sourceRepoId);
      const t = posMap.get(edge.targetRepoId);
      if (!s || !t) continue;
      const dx = t.x - s.x;
      const dy = t.y - s.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const force = (dist - 250) * 0.002 * alpha;
      s.vx += (dx / dist) * force;
      s.vy += (dy / dist) * force;
      t.vx -= (dx / dist) * force;
      t.vy -= (dy / dist) * force;
    }

    // Apply
    for (const p of positions) {
      p.vx *= 0.8;
      p.vy *= 0.8;
      p.x += p.vx;
      p.y += p.vy;
    }
  }

  return positions.map((p) => ({ id: p.id, x: p.x, y: p.y }));
}

// ── Main Component ─────────────────────────────────────────────────────

export function RepoDependencyGraph({
  data,
  isLoading,
}: {
  data: RepoGraphData | null;
  isLoading: boolean;
}) {
  // Count edges per node
  const edgeCounts = useMemo(() => {
    if (!data) return new Map<string, number>();
    const counts = new Map<string, number>();
    for (const e of data.edges) {
      counts.set(e.sourceRepoId, (counts.get(e.sourceRepoId) || 0) + 1);
      counts.set(e.targetRepoId, (counts.get(e.targetRepoId) || 0) + 1);
    }
    return counts;
  }, [data]);

  // Convert to ReactFlow nodes & edges
  const { initialNodes, initialEdges } = useMemo(() => {
    if (!data || data.nodes.length === 0) {
      return { initialNodes: [] as Node[], initialEdges: [] as Edge[] };
    }

    const layout = computeLayout(data.nodes, data.edges);
    const posMap = new Map(layout.map((p) => [p.id, { x: p.x, y: p.y }]));

    const rfNodes: Node[] = data.nodes.map((n) => ({
      id: n.id,
      type: "repo",
      position: posMap.get(n.id) || { x: 0, y: 0 },
      data: {
        label: n.name,
        fullName: n.fullName,
        language: n.language,
        description: n.description,
        edgeCount: edgeCounts.get(n.id) || 0,
      } satisfies RepoNodeData,
    }));

    const rfEdges: Edge[] = data.edges.map((e) => {
      const color = DEP_COLORS[e.dependencyType] || DEP_COLORS.unknown;
      return {
        id: e.id,
        // Arrow points FROM provider TO consumer (dependency flows toward consumer)
        source: e.targetRepoId,
        target: e.sourceRepoId,
        type: "default",
        animated: e.dependencyType === "api_consumer",
        label: DEP_LABELS[e.dependencyType] || e.dependencyType,
        labelStyle: { fontSize: 10, fontWeight: 500, fill: color },
        labelBgStyle: { fill: "#ffffff", fillOpacity: 0.9 },
        labelBgPadding: [6, 3] as [number, number],
        labelBgBorderRadius: 4,
        style: { stroke: color, strokeWidth: 1.5 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color,
          width: 16,
          height: 16,
        },
        data: {
          description: e.description,
          confidence: e.confidence,
          dependencyType: e.dependencyType,
        },
      };
    });

    return { initialNodes: rfNodes, initialEdges: rfEdges };
  }, [data, edgeCounts]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  // Update when data changes
  useEffect(() => {
    setNodes(initialNodes);
    setEdges(initialEdges);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  if (isLoading) {
    return (
      <div className="flex h-[560px] items-center justify-center rounded-lg border border-border bg-white">
        <div className="flex flex-col items-center gap-3">
          <div className="h-8 w-8 animate-spin rounded-full border-2 border-blue-500 border-t-transparent" />
          <span className="text-sm text-gray-500">Analyzing dependencies...</span>
        </div>
      </div>
    );
  }

  if (!data || data.nodes.length === 0) {
    return (
      <div className="flex h-[560px] items-center justify-center rounded-lg border border-border bg-white">
        <div className="text-center">
          <svg
            className="mx-auto h-10 w-10 text-gray-300"
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.5}
          >
            <circle cx="12" cy="5" r="2" />
            <circle cx="5" cy="19" r="2" />
            <circle cx="19" cy="19" r="2" />
            <path d="M12 7v4M7.5 17.5 11 13M16.5 17.5 13 13" />
          </svg>
          <p className="mt-3 text-sm text-gray-500">
            No dependency data yet. Click &quot;Analyze Dependencies&quot; to scan your repos.
          </p>
        </div>
      </div>
    );
  }

  const depTypes = [...new Set(data.edges.map((e) => e.dependencyType))];

  return (
    <div className="space-y-4">
      {/* React Flow graph */}
      <div className="h-[560px] overflow-hidden rounded-lg border border-border bg-white">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          minZoom={0.3}
          maxZoom={2}
          proOptions={{ hideAttribution: true }}
        >
          <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#e5e7eb" />
          <Controls
            showInteractive={false}
            className="!border-gray-200 !bg-white !shadow-sm [&>button]:!border-gray-200 [&>button]:!bg-white [&>button:hover]:!bg-gray-50"
          />
          <MiniMap
            nodeColor={(node) => {
              const lang = (node.data as RepoNodeData)?.language;
              return LANGUAGE_COLORS[lang || ""] || "#94a3b8";
            }}
            maskColor="rgba(0,0,0,0.05)"
            className="!border-gray-200 !bg-white/80 !shadow-sm"
          />
        </ReactFlow>
      </div>

      {/* Legend */}
      {depTypes.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-border bg-card px-4 py-2.5 text-xs">
          <span className="font-medium text-muted-foreground">Edge types:</span>
          {depTypes.map((type) => (
            <span key={type} className="flex items-center gap-1.5 text-gray-600">
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: DEP_COLORS[type] || DEP_COLORS.unknown }}
              />
              {DEP_LABELS_FULL[type] || type}
            </span>
          ))}
        </div>
      )}

      {/* Dependency table */}
      {data.edges.length > 0 && (
        <div className="overflow-hidden rounded-lg border border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/50 text-left text-xs font-medium text-muted-foreground">
                <th className="px-4 py-2.5">Provider</th>
                <th className="px-4 py-2.5" />
                <th className="px-4 py-2.5">Consumer</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Why</th>
                <th className="px-4 py-2.5 text-right">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {data.edges.map((edge) => {
                const src = data.nodes.find((n) => n.id === edge.sourceRepoId);
                const tgt = data.nodes.find((n) => n.id === edge.targetRepoId);
                const color = DEP_COLORS[edge.dependencyType] || "#94a3b8";
                return (
                  <tr key={edge.id} className="hover:bg-muted/30">
                    <td className="px-4 py-2.5 font-medium">{tgt?.name || "?"}</td>
                    <td className="px-1 text-muted-foreground">&rarr;</td>
                    <td className="px-4 py-2.5 font-medium">{src?.name || "?"}</td>
                    <td className="px-4 py-2.5">
                      <span
                        className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium"
                        style={{
                          backgroundColor: color + "15",
                          color,
                        }}
                      >
                        {DEP_LABELS_FULL[edge.dependencyType] || edge.dependencyType}
                      </span>
                    </td>
                    <td className="max-w-[260px] truncate px-4 py-2.5 text-muted-foreground">
                      {edge.description || "-"}
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      <span className="tabular-nums text-muted-foreground">
                        {Math.round(edge.confidence * 100)}%
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
