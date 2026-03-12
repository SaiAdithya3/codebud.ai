"use client";

import { useEffect, useState, useRef } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  GitBranch,
  Loader2,
  CheckCircle2,
  ArrowRight,
  Zap,
  Github,
  RefreshCw,
  Building2,
  FileCode,
  GitPullRequest,
} from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface SyncStatus {
  status: "idle" | "syncing" | "done";
  org_count: number;
  repo_count: number;
  pr_count: number;
  orgs: Array<{ name: string; sync_status?: string; sync_repos_total?: number }>;
}

export default function ConnectPage() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [installUrl, setInstallUrl] = useState<string>("");
  const [phase, setPhase] = useState<"connect" | "waiting" | "syncing" | "done">("connect");
  const [syncStatus, setSyncStatus] = useState<SyncStatus | null>(null);
  const [prevRepoCount, setPrevRepoCount] = useState(0);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const stableCountRef = useRef(0);

  // Fetch install URL on mount
  useEffect(() => {
    fetch(`${API_BASE}/github/install-url`)
      .then((r) => r.json())
      .then((d) => setInstallUrl(d.url))
      .catch(() => {});
  }, []);

  // Check if coming back from GitHub install
  useEffect(() => {
    const githubInstalled = searchParams.get("github_installed");
    const setupAction = searchParams.get("setup_action");
    if (githubInstalled === "true" || setupAction === "install") {
      // Clear query params
      const url = new URL(window.location.href);
      url.searchParams.delete("github_installed");
      url.searchParams.delete("setup_action");
      url.searchParams.delete("installation_id");
      window.history.replaceState({}, "", url.toString());
      startPolling();
    }
  }, [searchParams]);

  // Also check if there are already repos (app was installed previously)
  useEffect(() => {
    fetch(`${API_BASE}/github/sync-status`)
      .then((r) => r.json())
      .then((data: SyncStatus) => {
        if (data.repo_count > 0 || data.status === "done") {
          setSyncStatus(data);
          setPhase("done");
        } else if (data.status === "syncing") {
          setSyncStatus(data);
          startPolling();
        }
      })
      .catch(() => {});
  }, []);

  function startPolling() {
    setPhase("waiting");
    stableCountRef.current = 0;

    if (pollRef.current) clearInterval(pollRef.current);

    pollRef.current = setInterval(async () => {
      try {
        const resp = await fetch(`${API_BASE}/github/sync-status`);
        const data: SyncStatus = await resp.json();
        setSyncStatus(data);

        if (data.repo_count > 0) {
          setPhase("syncing");
        }

        // Detect done: status is done OR repo count has been stable for 3 polls
        if (data.status === "done") {
          clearInterval(pollRef.current!);
          setPhase("done");
          return;
        }

        if (data.repo_count > 0 && data.repo_count === prevRepoCount) {
          stableCountRef.current += 1;
          if (stableCountRef.current >= 3) {
            clearInterval(pollRef.current!);
            setPhase("done");
          }
        } else {
          stableCountRef.current = 0;
          setPrevRepoCount(data.repo_count);
        }
      } catch {
        // keep polling
      }
    }, 2000);
  }

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  function handleConnect() {
    if (!installUrl) return;
    window.location.href = installUrl;
  }

  // --- Phase: Done ---
  if (phase === "done" && syncStatus) {
    return (
      <div className="mx-auto max-w-lg px-6 py-16 text-center">
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-green-500/10">
          <CheckCircle2 className="h-8 w-8 text-green-600" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">All set!</h1>
        <p className="mt-2 text-muted-foreground">
          GitHub connected. CodeBud will automatically review new PRs.
        </p>

        <div className="mt-8 grid grid-cols-3 gap-4">
          <div className="rounded-xl border border-border bg-card p-4 text-center">
            <Building2 className="mx-auto mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-2xl font-bold">{syncStatus.org_count}</p>
            <p className="text-xs text-muted-foreground">Organizations</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4 text-center">
            <FileCode className="mx-auto mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-2xl font-bold">{syncStatus.repo_count}</p>
            <p className="text-xs text-muted-foreground">Repositories</p>
          </div>
          <div className="rounded-xl border border-border bg-card p-4 text-center">
            <GitPullRequest className="mx-auto mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-2xl font-bold">{syncStatus.pr_count}</p>
            <p className="text-xs text-muted-foreground">Open PRs</p>
          </div>
        </div>

        <div className="mt-8 flex items-center justify-center gap-3">
          <button
            onClick={handleConnect}
            className="flex items-center gap-2 rounded-lg border border-border px-4 py-2.5 text-sm font-medium hover:bg-accent transition-colors"
          >
            <RefreshCw className="h-4 w-4" />
            Connect More
          </button>
          <button
            onClick={() => router.push("/dashboard")}
            className="flex items-center gap-2 rounded-lg bg-primary px-6 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            Go to Dashboard
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>
    );
  }

  // --- Phase: Waiting / Syncing ---
  if (phase === "waiting" || phase === "syncing") {
    return (
      <div className="mx-auto max-w-lg px-6 py-16 text-center">
        <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-full bg-primary/10">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">
          {phase === "waiting" ? "Waiting for GitHub..." : "Syncing your repos"}
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          {phase === "waiting"
            ? "Complete the GitHub App installation to continue."
            : "Importing repositories and pull requests. This just takes a moment."}
        </p>

        {syncStatus && syncStatus.repo_count > 0 && (
          <div className="mt-8 space-y-3">
            <div className="flex items-center justify-between rounded-lg border border-border bg-card px-4 py-3 text-sm">
              <span className="text-muted-foreground">Repositories imported</span>
              <span className="font-semibold tabular-nums">{syncStatus.repo_count}</span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border bg-card px-4 py-3 text-sm">
              <span className="text-muted-foreground">Open PRs found</span>
              <span className="font-semibold tabular-nums">{syncStatus.pr_count}</span>
            </div>
            {syncStatus.orgs.map((org) => (
              <div key={org.name} className="flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-3 text-sm">
                <Building2 className="h-4 w-4 text-muted-foreground" />
                <span className="flex-1 text-left font-medium">{org.name}</span>
                {org.sync_status === "syncing" && <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />}
                {org.sync_status === "done" && <CheckCircle2 className="h-3.5 w-3.5 text-green-500" />}
              </div>
            ))}
          </div>
        )}

        <button
          onClick={() => router.push("/dashboard")}
          className="mt-8 text-sm text-muted-foreground hover:text-foreground transition-colors"
        >
          Skip — go to dashboard
        </button>
      </div>
    );
  }

  // --- Phase: Connect ---
  return (
    <div className="mx-auto max-w-lg px-6 py-16">
      <div className="text-center mb-10">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
          <Github className="h-7 w-7 text-primary" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">Connect GitHub</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Install the CodeBud GitHub App on your org to get started.
          We&apos;ll automatically review every PR.
        </p>
      </div>

      <div className="rounded-xl border border-border bg-card p-6 space-y-4">
        <div className="space-y-3 text-sm">
          {[
            { icon: Zap, label: "Instant PR reviews", desc: "AI reviews posted the moment a PR opens" },
            { icon: GitBranch, label: "All repos synced", desc: "Every repo in your org, automatically" },
            { icon: GitPullRequest, label: "Inline suggestions", desc: "Committable code fixes right in the diff" },
          ].map(({ icon: Icon, label, desc }) => (
            <div key={label} className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary/10">
                <Icon className="h-4 w-4 text-primary" />
              </div>
              <div>
                <p className="font-medium">{label}</p>
                <p className="text-muted-foreground text-xs">{desc}</p>
              </div>
            </div>
          ))}
        </div>

        <button
          onClick={handleConnect}
          disabled={!installUrl}
          className="w-full flex items-center justify-center gap-2 rounded-lg bg-primary py-3 text-sm font-semibold text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
        >
          <Github className="h-4 w-4" />
          Install GitHub App
        </button>

        <p className="text-center text-xs text-muted-foreground">
          You&apos;ll be redirected to GitHub to authorize access.
        </p>
      </div>

      <div className="mt-8 text-center">
        <button
          onClick={() => startPolling()}
          className="text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          Already installed? Check sync status
        </button>
      </div>
    </div>
  );
}
