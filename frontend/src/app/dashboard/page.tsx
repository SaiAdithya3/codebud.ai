"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  GitFork,
  GitPullRequest,
  AlertTriangle,
  TrendingUp,
  Loader2,
} from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { api } from "@/lib/api";
import { getCurrentOrgId } from "@/lib/auth";
import { formatRelativeTime } from "@/lib/utils";
import type { DashboardStats, ActivityItem } from "@/types";

function StatCard({
  label,
  value,
  icon: Icon,
  trend,
  loading,
}: {
  label: string;
  value: string;
  icon: React.ElementType;
  trend?: string;
  loading?: boolean;
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-6">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-muted-foreground">{label}</p>
        <Icon className="h-5 w-5 text-muted-foreground" />
      </div>
      {loading ? (
        <div className="mt-2 h-9 w-16 animate-pulse rounded bg-muted" />
      ) : (
        <p className="mt-2 text-3xl font-bold">{value}</p>
      )}
      {loading ? (
        <div className="mt-2 h-3 w-24 animate-pulse rounded bg-muted" />
      ) : (
        trend && (
          <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
            <TrendingUp className="h-3 w-3" />
            {trend}
          </p>
        )
      )}
    </div>
  );
}

function ActivityRow({ item }: { item: ActivityItem }) {
  const typeLabels: Record<string, string> = {
    review_completed: "Review",
    pr_opened: "PR Opened",
    repo_indexed: "Indexed",
    policy_violation: "Violation",
  };

  const typeColors: Record<string, string> = {
    review_completed: "bg-primary/10 text-primary",
    pr_opened: "bg-blue-500/10 text-blue-600",
    repo_indexed: "bg-green-500/10 text-green-600",
    policy_violation: "bg-destructive/10 text-destructive",
  };

  return (
    <div className="flex items-center gap-3 border-b border-border px-4 py-3 last:border-b-0">
      <span
        className={`rounded-full px-2 py-0.5 text-xs font-medium ${
          typeColors[item.type] || "bg-muted text-muted-foreground"
        }`}
      >
        {typeLabels[item.type] || item.type}
      </span>
      <span className="flex-1 truncate text-sm">{item.message}</span>
      <span className="flex-shrink-0 text-xs text-muted-foreground">
        {formatRelativeTime(item.timestamp)}
      </span>
    </div>
  );
}

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function fetchStats() {
      const orgId = getCurrentOrgId();
      if (!orgId) {
        setLoading(false);
        return;
      }

      try {
        const data = await api.get<DashboardStats>(
          `/organizations/${orgId}/dashboard`
        );
        setStats(data);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load dashboard data."
        );
      } finally {
        setLoading(false);
      }
    }

    fetchStats();
  }, []);

  return (
    <DashboardShell
      title="Dashboard"
      description="Overview of your organization's code intelligence."
    >
      {/* Banner if no git providers connected */}
      {!loading && !error && stats && stats.totalRepositories === 0 && (
        <div className="mb-4 flex items-center justify-between rounded-lg border border-primary/30 bg-primary/5 px-4 py-3">
          <p className="text-sm text-foreground">
            Install a version control provider to get started with code
            intelligence and PR reviews.
          </p>
          <Link
            href="/dashboard/connect"
            className="ml-4 flex-shrink-0 rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground hover:bg-primary/90"
          >
            Install Provider
          </Link>
        </div>
      )}

      {error && (
        <div className="mb-4 rounded-md border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {/* Stats grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Repositories"
          value={stats ? String(stats.totalRepositories) : "0"}
          icon={GitFork}
          loading={loading}
        />
        <StatCard
          label="Open PRs"
          value={stats ? String(stats.totalPullRequests) : "0"}
          icon={GitPullRequest}
          loading={loading}
        />
        <StatCard
          label="Pending Reviews"
          value={stats ? String(stats.pendingReviews) : "0"}
          icon={AlertTriangle}
          loading={loading}
        />
        <StatCard
          label="Avg Review Score"
          value={
            stats && stats.avgReviewScore > 0
              ? `${stats.avgReviewScore.toFixed(1)}/10`
              : "N/A"
          }
          icon={TrendingUp}
          loading={loading}
        />
      </div>

      {/* Recent activity */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Recent Activity</h2>
        <div className="mt-4 rounded-lg border border-border">
          {loading ? (
            <div className="space-y-0">
              {[1, 2, 3].map((i) => (
                <div
                  key={i}
                  className="flex items-center gap-3 border-b border-border px-4 py-3 last:border-b-0"
                >
                  <div className="h-5 w-16 animate-pulse rounded-full bg-muted" />
                  <div className="h-4 flex-1 animate-pulse rounded bg-muted" />
                  <div className="h-3 w-12 animate-pulse rounded bg-muted" />
                </div>
              ))}
            </div>
          ) : stats && stats.recentActivity && stats.recentActivity.length > 0 ? (
            stats.recentActivity.map((item) => (
              <ActivityRow key={item.id} item={item} />
            ))
          ) : (
            <div className="p-8 text-center text-sm text-muted-foreground">
              No activity yet. Open a PR in your Gitea repos to see AI reviews
              here.
            </div>
          )}
        </div>
      </div>

      {/* Quick actions */}
      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Link
          href="/dashboard/repositories"
          className="rounded-lg border border-border p-6 transition-colors hover:border-primary/50 hover:bg-accent"
        >
          <h3 className="font-semibold">Index a Repository</h3>
          <p className="mt-2 text-sm text-muted-foreground">
            Start building code intelligence for your repos.
          </p>
        </Link>
        <Link
          href="/dashboard/policies"
          className="rounded-lg border border-border p-6 transition-colors hover:border-primary/50 hover:bg-accent"
        >
          <h3 className="font-semibold">Configure Policies</h3>
          <p className="mt-2 text-sm text-muted-foreground">
            Set up review rules and quality gates.
          </p>
        </Link>
        <Link
          href="/dashboard/settings"
          className="rounded-lg border border-border p-6 transition-colors hover:border-primary/50 hover:bg-accent"
        >
          <h3 className="font-semibold">Set Up Webhooks</h3>
          <p className="mt-2 text-sm text-muted-foreground">
            Automatically review PRs when they are opened.
          </p>
        </Link>
      </div>
    </DashboardShell>
  );
}
