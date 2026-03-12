"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  GitFork,
  FileCode,
  Network,
  RefreshCw,
  Loader2,
  Lock,
  Globe,
  Archive,
} from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { formatRelativeTime } from "@/lib/utils";
import { api } from "@/lib/api";
import type { Repository } from "@/types";

export default function RepositoryDetailPage() {
  const params = useParams<{ id: string }>();
  const [repo, setRepo] = useState<Repository | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchRepo() {
      try {
        const data = await api.get<Repository>(`/repositories/${params.id}`);
        setRepo(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load repository");
      } finally {
        setLoading(false);
      }
    }
    fetchRepo();
  }, [params.id]);

  if (loading) {
    return (
      <DashboardShell title="Repository Detail" description="Loading...">
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      </DashboardShell>
    );
  }

  if (error || !repo) {
    return (
      <DashboardShell title="Repository Detail" description="Error">
        <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-8 text-center">
          <p className="text-sm text-destructive">{error || "Repository not found"}</p>
        </div>
      </DashboardShell>
    );
  }

  const languageEntries = repo.languages
    ? Object.entries(repo.languages).sort(([, a], [, b]) => b - a)
    : [];
  const totalBytes = languageEntries.reduce((sum, [, bytes]) => sum + bytes, 0);

  return (
    <DashboardShell
      title={repo.fullName}
      description={repo.description || "No description"}
      actions={
        <button className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">
          <RefreshCw className="h-4 w-4" />
          Re-index
        </button>
      }
    >
      {/* Repository meta */}
      <div className="flex items-center gap-3 text-sm text-muted-foreground mb-6">
        {repo.isPrivate ? (
          <span className="flex items-center gap-1"><Lock className="h-3.5 w-3.5" /> Private</span>
        ) : (
          <span className="flex items-center gap-1"><Globe className="h-3.5 w-3.5" /> Public</span>
        )}
        {repo.isArchived && (
          <span className="flex items-center gap-1"><Archive className="h-3.5 w-3.5" /> Archived</span>
        )}
        {repo.language && (
          <span className="rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium">
            {repo.language}
          </span>
        )}
        <span>Branch: <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{repo.defaultBranch}</code></span>
        <span>
          Index: <span className={`font-medium ${repo.indexStatus === "completed" ? "text-green-600" : repo.indexStatus === "queued" ? "text-blue-600" : "text-yellow-600"}`}>{repo.indexStatus}</span>
        </span>
        {repo.lastIndexedAt && (
          <span>Last indexed: {formatRelativeTime(repo.lastIndexedAt)}</span>
        )}
      </div>

      {/* Stats cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <FileCode className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">Languages</p>
          </div>
          {languageEntries.length > 0 ? (
            <div className="mt-3 space-y-2">
              {languageEntries.slice(0, 5).map(([lang, bytes]) => (
                <div key={lang} className="flex items-center justify-between text-sm">
                  <span className="font-medium">{lang}</span>
                  <span className="text-muted-foreground">
                    {totalBytes > 0 ? `${((bytes / totalBytes) * 100).toFixed(1)}%` : "—"}
                  </span>
                </div>
              ))}
              {languageEntries.length > 5 && (
                <p className="text-xs text-muted-foreground">+{languageEntries.length - 5} more</p>
              )}
            </div>
          ) : (
            <div className="mt-3">
              <p className="text-2xl font-bold">{repo.language || "—"}</p>
              <p className="text-xs text-muted-foreground">Primary language</p>
            </div>
          )}
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <GitFork className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">Scores</p>
          </div>
          <div className="mt-3 space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span>Complexity</span>
              <span className="font-bold text-lg">
                {repo.complexityScore !== null ? repo.complexityScore.toFixed(1) : "—"}
              </span>
            </div>
            <div className="flex items-center justify-between text-sm">
              <span>Importance</span>
              <span className="font-bold text-lg">
                {repo.importanceScore !== null ? repo.importanceScore.toFixed(1) : "—"}
              </span>
            </div>
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            {repo.indexStatus === "pending" ? "Index the repo to compute scores" : "Based on code analysis"}
          </p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Network className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">Dependencies</p>
          </div>
          <p className="mt-2 text-2xl font-bold">—</p>
          <p className="text-xs text-muted-foreground">
            Index the repo to map dependencies
          </p>
        </div>
      </div>

      {/* Dependency graph placeholder */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Dependency Graph</h2>
        <div className="mt-4 flex h-96 items-center justify-center rounded-lg border border-border bg-muted/30">
          <div className="text-center text-sm text-muted-foreground">
            <Network className="mx-auto mb-2 h-12 w-12" />
            <p>Dependency graph visualization will render here.</p>
            <p className="mt-1">Index the repository to generate the graph.</p>
          </div>
        </div>
      </div>

      {/* Code entities */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Code Entities</h2>
        <div className="mt-4 rounded-lg border border-border">
          <div className="p-8 text-center text-sm text-muted-foreground">
            No entities indexed yet. Click &quot;Re-index&quot; to scan this repository.
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
