"use client";

import { BarChart3, TrendingUp, Clock, Users } from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";

export default function AnalyticsPage() {
  return (
    <DashboardShell
      title="Analytics"
      description="Engineering metrics and insights across your organization."
    >
      {/* Metric cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">
              Avg Review Score
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">out of 100</p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">
              Avg Review Time
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">seconds</p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">
              PRs Reviewed
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">this month</p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-muted-foreground">
              Active Contributors
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">unique authors</p>
        </div>
      </div>

      {/* Charts */}
      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <div>
          <h2 className="text-lg font-semibold">Review Score Distribution</h2>
          <div className="mt-4 flex h-64 items-center justify-center rounded-lg border border-border bg-muted/30">
            <p className="text-sm text-muted-foreground">
              Score distribution chart will render here.
            </p>
          </div>
        </div>
        <div>
          <h2 className="text-lg font-semibold">PR Volume Over Time</h2>
          <div className="mt-4 flex h-64 items-center justify-center rounded-lg border border-border bg-muted/30">
            <p className="text-sm text-muted-foreground">
              PR volume chart will render here.
            </p>
          </div>
        </div>
      </div>

      {/* Top issues table */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Most Common Findings</h2>
        <div className="mt-4 rounded-lg border border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="px-4 py-3 text-left font-medium text-muted-foreground">
                  Category
                </th>
                <th className="px-4 py-3 text-left font-medium text-muted-foreground">
                  Occurrences
                </th>
                <th className="px-4 py-3 text-left font-medium text-muted-foreground">
                  Severity
                </th>
                <th className="px-4 py-3 text-left font-medium text-muted-foreground">
                  Trend
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td
                  colSpan={4}
                  className="px-4 py-8 text-center text-muted-foreground"
                >
                  No data available yet. Findings will populate after reviews
                  are run.
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </DashboardShell>
  );
}
