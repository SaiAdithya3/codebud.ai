"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  GitFork, Search, RefreshCw, Network, List,
  Bot, CheckCircle2, XCircle, Loader2, Play,
} from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { RepoDependencyGraph } from "@/components/repo-dependency-graph";
import { Pagination } from "@/components/ui/pagination";
import { useRepositories } from "@/hooks/use-repositories";
import { useDependencyGraph } from "@/hooks/use-dependency-graph";
import { formatRelativeTime } from "@/lib/utils";

type ViewMode = "list" | "graph";

export default function RepositoriesPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [viewMode, setViewMode] = useState<ViewMode>("list");

  const { repositories, total, totalPages, isLoading, refetch } = useRepositories({
    page,
    pageSize: 20,
    search: search || undefined,
  });

  const {
    graphData,
    isLoading: graphLoading,
    isAnalyzing,
    error: graphError,
    fetchGraph,
    analyzeAndFetch,
    analysisStatus,
  } = useDependencyGraph();

  useEffect(() => {
    if (viewMode === "graph" && !graphData && !graphLoading) {
      fetchGraph();
    }
  }, [viewMode, graphData, graphLoading, fetchGraph]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    setSearch(searchInput);
    setPage(1);
  }

  return (
    <DashboardShell
      title="Repositories"
      description={`Manage and explore indexed repositories.${total > 0 ? ` (${total} total)` : ""}`}
      actions={
        <div className="flex items-center gap-2">
          <div className="flex rounded-md border border-input">
            <button
              onClick={() => setViewMode("list")}
              className={`flex items-center gap-1.5 rounded-l-md px-3 py-2 text-sm ${
                viewMode === "list"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-accent"
              }`}
            >
              <List className="h-4 w-4" />
              List
            </button>
            <button
              onClick={() => setViewMode("graph")}
              className={`flex items-center gap-1.5 rounded-r-md px-3 py-2 text-sm ${
                viewMode === "graph"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-accent"
              }`}
            >
              <Network className="h-4 w-4" />
              Dependency Graph
            </button>
          </div>

          <button
            onClick={refetch}
            className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
          >
            <RefreshCw className="h-4 w-4" />
            Sync Repos
          </button>
        </div>
      }
    >
      {viewMode === "list" ? (
        <>
          <form onSubmit={handleSearch} className="mb-6 flex items-center gap-4">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search repositories..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                className="w-full rounded-md border border-input bg-background py-2 pl-9 pr-4 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            {search && (
              <button
                type="button"
                onClick={() => { setSearch(""); setSearchInput(""); setPage(1); }}
                className="text-sm text-muted-foreground hover:text-foreground"
              >
                Clear
              </button>
            )}
          </form>

          {isLoading ? (
            <div className="py-12 text-center text-sm text-muted-foreground">
              Loading repositories...
            </div>
          ) : repositories.length === 0 ? (
            <div className="rounded-lg border border-border p-12 text-center">
              <GitFork className="mx-auto h-12 w-12 text-muted-foreground" />
              <h3 className="mt-4 font-semibold">No repositories found</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                {search
                  ? "Try a different search term."
                  : "Sync your organization to import repositories."}
              </p>
            </div>
          ) : (
            <>
              <div className="space-y-3">
                {repositories.map((repo) => (
                  <Link
                    key={repo.id}
                    href={`/dashboard/repositories/${repo.id}`}
                    className="block rounded-lg border border-border p-4 transition-colors hover:bg-accent"
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <h3 className="font-semibold">{repo.fullName}</h3>
                        <p className="mt-1 text-sm text-muted-foreground">
                          {repo.description || "No description"}
                        </p>
                      </div>
                      <div className="text-right text-sm text-muted-foreground">
                        {repo.language && (
                          <span className="inline-block rounded-full bg-secondary px-2 py-0.5 text-xs">
                            {repo.language}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="mt-3 flex items-center gap-4 text-xs text-muted-foreground">
                      <span>
                        Indexed:{" "}
                        {repo.lastIndexedAt
                          ? formatRelativeTime(repo.lastIndexedAt)
                          : "Never"}
                      </span>
                      {repo.complexityScore != null && (
                        <span>Complexity: {repo.complexityScore.toFixed(1)}</span>
                      )}
                      {repo.importanceScore != null && (
                        <span>Importance: {repo.importanceScore.toFixed(1)}</span>
                      )}
                    </div>
                  </Link>
                ))}
              </div>

              <Pagination
                page={page}
                totalPages={totalPages}
                total={total}
                onPageChange={setPage}
              />
            </>
          )}
        </>
      ) : (
        <div className="space-y-4">
          {/* Bot Status Panel — always visible in graph mode */}
          <BotStatusPanel
            status={analysisStatus}
            isAnalyzing={isAnalyzing}
            onAnalyze={analyzeAndFetch}
          />

          {graphError && (
            <div className="rounded-lg border border-red-500/20 bg-red-500/10 px-4 py-3 text-sm text-red-400">
              {graphError}
            </div>
          )}

          <RepoDependencyGraph
            data={graphData}
            isLoading={graphLoading}
          />
        </div>
      )}
    </DashboardShell>
  );
}


/* ── Bot Status Panel ─────────────────────────────────────────────── */

interface AnalysisStatusData {
  status: string;
  startedAt: string | null;
  completedAt: string | null;
  currentStep: string | null;
  steps: string[];
  progress: { current: number; total: number };
  result: { repos_analyzed: number; dependencies_found: number } | null;
  error: string | null;
}

function BotStatusPanel({
  status,
  isAnalyzing,
  onAnalyze,
}: {
  status: AnalysisStatusData | null;
  isAnalyzing: boolean;
  onAnalyze: () => void;
}) {
  const isIdle = !status || status.status === "idle";
  const isRunning = status?.status === "running" || isAnalyzing;
  const isCompleted = status?.status === "completed";
  const isFailed = status?.status === "failed";

  const progressPct = status?.progress?.total
    ? Math.round((status.progress.current / status.progress.total) * 100)
    : 0;

  const borderColor = isRunning
    ? "border-blue-500/30"
    : isCompleted
    ? "border-green-500/30"
    : isFailed
    ? "border-red-500/30"
    : "border-border";

  const bgColor = isRunning
    ? "bg-blue-500/5"
    : isCompleted
    ? "bg-green-500/5"
    : isFailed
    ? "bg-red-500/5"
    : "bg-card";

  return (
    <div className={`rounded-lg border ${borderColor} ${bgColor} p-4`}>
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          {isRunning && <Loader2 className="h-5 w-5 animate-spin text-blue-500" />}
          {isCompleted && <CheckCircle2 className="h-5 w-5 text-green-500" />}
          {isFailed && <XCircle className="h-5 w-5 text-red-500" />}
          {isIdle && <Bot className="h-5 w-5 text-muted-foreground" />}

          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold">Dependency Agent</span>
          </div>

          <span
            className={`rounded-full px-2 py-0.5 text-xs font-medium ${
              isRunning
                ? "bg-blue-500/15 text-blue-600"
                : isCompleted
                ? "bg-green-500/15 text-green-600"
                : isFailed
                ? "bg-red-500/15 text-red-600"
                : "bg-muted text-muted-foreground"
            }`}
          >
            {isRunning ? "RUNNING" : isCompleted ? "COMPLETED" : isFailed ? "FAILED" : "IDLE"}
          </span>
        </div>

        <div className="flex items-center gap-3">
          {status?.progress?.total ? (
            <span className="text-xs text-muted-foreground">
              {status.progress.current}/{status.progress.total} repos ({progressPct}%)
            </span>
          ) : null}

          <button
            onClick={onAnalyze}
            disabled={isRunning}
            className="flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {isRunning ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Analyzing...
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                {isCompleted ? "Re-analyze" : "Run Analysis"}
              </>
            )}
          </button>
        </div>
      </div>

      {/* Idle state description */}
      {isIdle && (
        <p className="mt-2 text-xs text-muted-foreground">
          Click &quot;Run Analysis&quot; to scan all repositories with IntentGraph and detect inter-repo dependencies using AI.
        </p>
      )}

      {/* Progress bar */}
      {isRunning && status?.progress?.total ? (
        <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-blue-500/10">
          <div
            className="h-full rounded-full bg-blue-500 transition-all duration-500"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      ) : null}

      {/* Current step */}
      {isRunning && status?.currentStep && (
        <div className="mt-2 flex items-center gap-2 text-sm text-muted-foreground">
          <span className="animate-pulse text-blue-400">{">"}</span>
          <span className="truncate">{status.currentStep}</span>
        </div>
      )}

      {/* Result summary */}
      {isCompleted && status?.result && (
        <div className="mt-3 flex items-center gap-4 text-sm">
          <span className="text-muted-foreground">
            Scanned{" "}
            <span className="font-medium text-foreground">
              {status.result.repos_analyzed}
            </span>{" "}
            repos
          </span>
          <span className="text-muted-foreground">
            Found{" "}
            <span className="font-medium text-foreground">
              {status.result.dependencies_found}
            </span>{" "}
            inter-repo dependencies
          </span>
        </div>
      )}

      {/* Error */}
      {isFailed && status?.error && (
        <div className="mt-2 text-sm text-red-500">{status.error}</div>
      )}

      {/* Step log (collapsible) */}
      {status?.steps && status.steps.length > 0 && (
        <details className="mt-3" open={isRunning}>
          <summary className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground">
            Agent log ({status.steps.length} steps)
          </summary>
          <div className="mt-2 max-h-48 space-y-0.5 overflow-y-auto rounded-md bg-black/5 p-3 font-mono text-xs text-muted-foreground">
            {status.steps.map((step, i) => (
              <div key={i} className="flex items-start gap-2">
                <span className="shrink-0 select-none text-muted-foreground/50">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <span>{step}</span>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
