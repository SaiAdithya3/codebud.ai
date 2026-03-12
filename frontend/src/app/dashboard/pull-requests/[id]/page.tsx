"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import {
  GitPullRequest,
  Shield,
  Code2,
  Brain,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Loader2,
  FileCode,
  Plus,
  Minus,
} from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { cn, formatRelativeTime } from "@/lib/utils";
import { api } from "@/lib/api";
import type { PullRequest } from "@/types";

const statusColors: Record<string, string> = {
  open: "bg-green-100 text-green-800",
  closed: "bg-red-100 text-red-800",
  merged: "bg-purple-100 text-purple-800",
};

const reviewStatusColors: Record<string, string> = {
  pending: "bg-yellow-100 text-yellow-800",
  in_progress: "bg-blue-100 text-blue-800",
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

const agentIcons: Record<string, React.ElementType> = {
  context: Brain,
  security: Shield,
  quality: Code2,
  logic: Brain,
  dependency: GitPullRequest,
  policy: AlertTriangle,
  suggestion: CheckCircle2,
};

export default function PullRequestDetailPage() {
  const params = useParams<{ id: string }>();
  const [pr, setPr] = useState<PullRequest | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchPR() {
      try {
        let data = await api.get<PullRequest>(`/pull-requests/${params.id}`);
        // Auto-refresh from provider if diff stats are missing
        if (!data.diffStats) {
          try {
            data = await api.post<PullRequest>(`/pull-requests/${params.id}/refresh`);
          } catch {
            // Use existing data if refresh fails
          }
        }
        setPr(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load PR");
      } finally {
        setLoading(false);
      }
    }
    fetchPR();
  }, [params.id]);

  if (loading) {
    return (
      <DashboardShell title="Pull Request Review" description="Loading...">
        <div className="flex items-center justify-center py-20">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      </DashboardShell>
    );
  }

  if (error || !pr) {
    return (
      <DashboardShell title="Pull Request Review" description="Error">
        <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-8 text-center">
          <p className="text-sm text-destructive">{error || "PR not found"}</p>
        </div>
      </DashboardShell>
    );
  }

  const additions = pr.diffStats?.additions ?? 0;
  const deletions = pr.diffStats?.deletions ?? 0;
  const filesChanged = pr.diffStats?.files_changed ?? 0;

  return (
    <DashboardShell
      title="Pull Request Review"
      description={`${pr.sourceBranch} → ${pr.targetBranch}`}
      actions={
        <button className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">
          <RefreshCw className="h-4 w-4" />
          Run Review
        </button>
      }
    >
      {/* PR Info */}
      <div className="rounded-lg border border-border p-6">
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2">
              <GitPullRequest className="h-5 w-5 text-muted-foreground" />
              <h2 className="text-xl font-semibold">{pr.title}</h2>
              <span className="text-sm text-muted-foreground">#{pr.giteaNumber}</span>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{pr.sourceBranch}</code>
              {" "}&rarr;{" "}
              <code className="rounded bg-muted px-1.5 py-0.5 text-xs">{pr.targetBranch}</code>
            </p>
            {pr.description && (
              <p className="mt-3 text-sm text-muted-foreground">{pr.description}</p>
            )}
          </div>
          <div className="flex gap-2">
            <span className={cn("rounded-full px-3 py-1 text-xs font-medium", statusColors[pr.status] || "bg-gray-100 text-gray-800")}>
              {pr.status}
            </span>
            <span className={cn("rounded-full px-3 py-1 text-xs font-medium", reviewStatusColors[pr.reviewStatus] || "bg-gray-100 text-gray-800")}>
              {pr.reviewStatus}
            </span>
          </div>
        </div>

        {/* Diff stats */}
        <div className="mt-4 flex items-center gap-6 text-sm">
          <div className="flex items-center gap-1.5 text-green-600">
            <Plus className="h-3.5 w-3.5" />
            <span className="font-medium">{additions}</span>
            <span className="text-muted-foreground">additions</span>
          </div>
          <div className="flex items-center gap-1.5 text-red-600">
            <Minus className="h-3.5 w-3.5" />
            <span className="font-medium">{deletions}</span>
            <span className="text-muted-foreground">deletions</span>
          </div>
          <div className="flex items-center gap-1.5 text-muted-foreground">
            <FileCode className="h-3.5 w-3.5" />
            <span className="font-medium">{filesChanged}</span>
            <span>files changed</span>
          </div>
          <div className="ml-auto text-xs text-muted-foreground">
            by <span className="font-medium text-foreground">{pr.author}</span>
            {" "}&middot;{" "}
            {formatRelativeTime(pr.createdAt)}
          </div>
        </div>
      </div>

      {/* Overall Score */}
      <div className="mt-6 rounded-lg border border-border p-6">
        <h3 className="font-semibold">Overall Review Score</h3>
        <div className="mt-4 flex items-center gap-4">
          <div className="flex h-20 w-20 items-center justify-center rounded-full border-4 border-muted">
            <span className="text-2xl font-bold text-muted-foreground">
              --
            </span>
          </div>
          <div>
            <p className="text-sm text-muted-foreground">
              {pr.reviewStatus === "pending"
                ? "No review has been run yet. Click \"Run Review\" to trigger an AI-powered analysis."
                : pr.reviewStatus === "in_progress"
                ? "Review is currently in progress..."
                : pr.reviewStatus === "completed"
                ? "Review completed."
                : "Review failed. Try running again."}
            </p>
          </div>
        </div>
      </div>

      {/* Agent Results */}
      <div className="mt-6">
        <h3 className="text-lg font-semibold">Agent Results</h3>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(agentIcons).map(([agent, Icon]) => (
            <div
              key={agent}
              className="rounded-lg border border-border p-4"
            >
              <div className="flex items-center gap-2">
                <Icon className="h-5 w-5 text-muted-foreground" />
                <h4 className="font-medium capitalize">{agent}</h4>
              </div>
              <div className="mt-3">
                <p className={cn("text-2xl font-bold text-muted-foreground")}>
                  --
                </p>
                <p className="text-xs text-muted-foreground">
                  Awaiting review
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Blast Radius */}
      <div className="mt-6">
        <h3 className="text-lg font-semibold">Blast Radius</h3>
        <div className="mt-4 flex h-64 items-center justify-center rounded-lg border border-border bg-muted/30">
          <p className="text-sm text-muted-foreground">
            Blast radius visualization will render after review is complete.
          </p>
        </div>
      </div>

      {/* Findings */}
      <div className="mt-6">
        <h3 className="text-lg font-semibold">Findings & Suggestions</h3>
        <div className="mt-4 rounded-lg border border-border">
          <div className="p-8 text-center text-sm text-muted-foreground">
            No findings yet. Run a review to see detailed analysis.
          </div>
        </div>
      </div>
    </DashboardShell>
  );
}
