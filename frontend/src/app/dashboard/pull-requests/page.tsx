"use client";

import { useState } from "react";
import Link from "next/link";
import { GitPullRequest, Search, Filter } from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { Pagination } from "@/components/ui/pagination";
import { usePullRequests } from "@/hooks/use-pull-requests";
import { formatRelativeTime, cn } from "@/lib/utils";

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

const stateOptions = [
  { value: "", label: "All States" },
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
  { value: "merged", label: "Merged" },
] as const;

export default function PullRequestsPage() {
  const [page, setPage] = useState(1);
  const [stateFilter, setStateFilter] = useState<"open" | "closed" | "merged" | "">("");
  const { pullRequests, total, totalPages, isLoading } = usePullRequests({
    page,
    pageSize: 20,
    state: stateFilter || undefined,
  });

  return (
    <DashboardShell
      title="Pull Requests"
      description={`AI-powered code review center.${total > 0 ? ` (${total} total)` : ""}`}
    >
      {/* Filters */}
      <div className="mb-6 flex items-center gap-4">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            placeholder="Search pull requests..."
            className="w-full rounded-md border border-input bg-background py-2 pl-9 pr-4 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
        <select
          value={stateFilter}
          onChange={(e) => {
            setStateFilter(e.target.value as typeof stateFilter);
            setPage(1);
          }}
          className="rounded-md border border-input bg-background px-3 py-2 text-sm"
        >
          {stateOptions.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* PR list */}
      {isLoading ? (
        <div className="py-12 text-center text-sm text-muted-foreground">
          Loading pull requests...
        </div>
      ) : pullRequests.length === 0 ? (
        <div className="rounded-lg border border-border p-12 text-center">
          <GitPullRequest className="mx-auto h-12 w-12 text-muted-foreground" />
          <h3 className="mt-4 font-semibold">No pull requests found</h3>
          <p className="mt-2 text-sm text-muted-foreground">
            Pull requests from your connected repositories will appear here.
          </p>
        </div>
      ) : (
        <>
          <div className="space-y-3">
            {pullRequests.map((pr) => (
              <Link
                key={pr.id}
                href={`/dashboard/pull-requests/${pr.id}`}
                className="block rounded-lg border border-border p-4 transition-colors hover:bg-accent"
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <GitPullRequest className="h-4 w-4 text-muted-foreground" />
                      <h3 className="font-semibold">{pr.title}</h3>
                      <span className="text-sm text-muted-foreground">
                        #{pr.giteaNumber}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {pr.sourceBranch} &rarr; {pr.targetBranch}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-xs font-medium",
                        statusColors[pr.status] || "bg-gray-100 text-gray-800"
                      )}
                    >
                      {pr.status}
                    </span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-xs font-medium",
                        reviewStatusColors[pr.reviewStatus] ||
                          "bg-gray-100 text-gray-800"
                      )}
                    >
                      {pr.reviewStatus}
                    </span>
                  </div>
                </div>
                <div className="mt-3 flex items-center gap-4 text-xs text-muted-foreground">
                  <span>by {pr.author}</span>
                  <span>
                    +{pr.diffStats?.additions ?? 0} -{pr.diffStats?.deletions ?? 0}
                  </span>
                  <span>{pr.diffStats?.files_changed ?? 0} files</span>
                  <span>{formatRelativeTime(pr.createdAt)}</span>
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
    </DashboardShell>
  );
}
