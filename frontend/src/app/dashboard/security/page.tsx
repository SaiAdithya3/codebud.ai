"use client";

import { Shield, AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";

export default function SecurityPage() {
  return (
    <DashboardShell
      title="Security"
      description="Security overview and vulnerability tracking."
    >
      {/* Security summary cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <XCircle className="h-5 w-5 text-destructive" />
            <p className="text-sm font-medium text-muted-foreground">
              Critical
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">issues found</p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-yellow-500" />
            <p className="text-sm font-medium text-muted-foreground">
              Warnings
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">across all repos</p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-green-500" />
            <p className="text-sm font-medium text-muted-foreground">
              Resolved
            </p>
          </div>
          <p className="mt-2 text-3xl font-bold">--</p>
          <p className="text-xs text-muted-foreground">this month</p>
        </div>
      </div>

      {/* Vulnerability list */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Recent Vulnerabilities</h2>
        <div className="mt-4 rounded-lg border border-border">
          <div className="p-8 text-center text-sm text-muted-foreground">
            <Shield className="mx-auto mb-2 h-12 w-12" />
            <p>No security issues detected.</p>
            <p className="mt-1">
              Security findings from AI reviews will appear here.
            </p>
          </div>
        </div>
      </div>

      {/* Security trends */}
      <div className="mt-8">
        <h2 className="text-lg font-semibold">Security Trends</h2>
        <div className="mt-4 flex h-64 items-center justify-center rounded-lg border border-border bg-muted/30">
          <p className="text-sm text-muted-foreground">
            Security trend chart will render here.
          </p>
        </div>
      </div>
    </DashboardShell>
  );
}
