"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Code2,
  GitPullRequest,
  Shield,
  BarChart3,
  Loader2,
} from "lucide-react";
import { api } from "@/lib/api";

export default function LandingPage() {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [showWelcome, setShowWelcome] = useState(false);

  useEffect(() => {
    async function checkSetup() {
      try {
        const status = await api.setupStatus();
        if (!status.isSetup) {
          setShowWelcome(true);
          setLoading(false);
          return;
        }
        router.push("/dashboard");
      } catch {
        setShowWelcome(true);
        setLoading(false);
      }
    }
    checkSetup();
  }, [router]);

  if (loading && !showWelcome) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <main className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <div className="mx-auto w-full max-w-md text-center">
          {/* Logo and title */}
          <div className="mb-8">
            <Code2 className="mx-auto h-14 w-14 text-primary" />
            <h1 className="mt-4 text-3xl font-bold tracking-tight">
              Welcome to CodeBud
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              AI-Powered Code Intelligence &amp; PR Review
            </p>
          </div>

          {/* Get Started card */}
          <div className="rounded-lg border border-border bg-card p-6 shadow-sm">
            <p className="mb-4 text-sm text-muted-foreground">
              Set up your organization and admin account to get started with
              intelligent code reviews, security scanning, and engineering
              analytics.
            </p>
            <button
              onClick={() => router.push("/setup")}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
            >
              Get Started
            </button>
          </div>
        </div>

        {/* Feature highlights */}
        <div className="mx-auto mt-16 grid max-w-3xl grid-cols-2 gap-4 px-4 sm:grid-cols-4">
          <div className="rounded-md border border-border p-4 text-center">
            <GitPullRequest className="mx-auto mb-2 h-5 w-5 text-primary" />
            <h3 className="text-xs font-semibold">Smart PR Reviews</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Context-aware multi-agent AI reviews
            </p>
          </div>
          <div className="rounded-md border border-border p-4 text-center">
            <Code2 className="mx-auto mb-2 h-5 w-5 text-primary" />
            <h3 className="text-xs font-semibold">Code Indexing</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Deep AST-based codebase analysis
            </p>
          </div>
          <div className="rounded-md border border-border p-4 text-center">
            <Shield className="mx-auto mb-2 h-5 w-5 text-primary" />
            <h3 className="text-xs font-semibold">Security Scanning</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Catch vulnerabilities before shipping
            </p>
          </div>
          <div className="rounded-md border border-border p-4 text-center">
            <BarChart3 className="mx-auto mb-2 h-5 w-5 text-primary" />
            <h3 className="text-xs font-semibold">Analytics</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Engineering metrics and insights
            </p>
          </div>
        </div>
      </main>

      <footer className="border-t border-border px-6 py-4 text-center text-xs text-muted-foreground">
        CodeBud &mdash; AI Code Intelligence Platform
      </footer>
    </div>
  );
}
