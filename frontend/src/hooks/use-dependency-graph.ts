"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { getCurrentOrgId } from "@/lib/auth";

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

interface RepoGraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface AnalysisStatus {
  status: "idle" | "running" | "completed" | "failed";
  startedAt: string | null;
  completedAt: string | null;
  currentStep: string | null;
  steps: string[];
  progress: { current: number; total: number };
  result: { repos_analyzed: number; dependencies_found: number } | null;
  error: string | null;
}

interface UseDependencyGraphReturn {
  graphData: RepoGraphData | null;
  isLoading: boolean;
  isAnalyzing: boolean;
  error: string | null;
  fetchGraph: () => Promise<void>;
  analyzeAndFetch: () => Promise<void>;
  analysisStatus: AnalysisStatus | null;
}

const POLL_INTERVAL = 2000;

export function useDependencyGraph(): UseDependencyGraphReturn {
  const [graphData, setGraphData] = useState<RepoGraphData | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysisStatus, setAnalysisStatus] = useState<AnalysisStatus | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const mountedRef = useRef(true);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const fetchGraph = useCallback(async () => {
    const orgId = getCurrentOrgId();
    if (!orgId) {
      setError("No organization selected");
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const data = await api.get<RepoGraphData>(
        `/organizations/${orgId}/repo-dependency-graph`
      );
      if (mountedRef.current) setGraphData(data);
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "Failed to fetch dependency graph");
      }
    } finally {
      if (mountedRef.current) setIsLoading(false);
    }
  }, []);

  const fetchStatus = useCallback(async (): Promise<AnalysisStatus | null> => {
    const orgId = getCurrentOrgId();
    if (!orgId) return null;

    try {
      const status = await api.get<AnalysisStatus>(
        `/organizations/${orgId}/analysis-status`
      );
      if (mountedRef.current) {
        setAnalysisStatus(status);
      }
      return status;
    } catch {
      return null;
    }
  }, []);

  const pollStatus = useCallback(async () => {
    const status = await fetchStatus();
    if (!status || !mountedRef.current) return;

    if (status.status === "completed") {
      setIsAnalyzing(false);
      stopPolling();
      await fetchGraph();
    } else if (status.status === "failed") {
      setIsAnalyzing(false);
      setError(status.error || "Analysis failed");
      stopPolling();
    }
  }, [fetchStatus, fetchGraph, stopPolling]);

  const startPolling = useCallback(() => {
    stopPolling();
    pollRef.current = setInterval(pollStatus, POLL_INTERVAL);
    // Also poll immediately
    pollStatus();
  }, [pollStatus, stopPolling]);

  const analyzeAndFetch = useCallback(async () => {
    const orgId = getCurrentOrgId();
    if (!orgId) {
      setError("No organization selected");
      return;
    }

    setIsAnalyzing(true);
    setError(null);

    try {
      const res = await api.post<{ message: string; status?: AnalysisStatus }>(
        `/organizations/${orgId}/analyze-dependencies`
      );
      // Update status from the response if available
      if (res.status) {
        setAnalysisStatus(res.status);
      }
      // Start polling
      startPolling();
    } catch (err) {
      setIsAnalyzing(false);
      setError(err instanceof Error ? err.message : "Failed to start analysis");
    }
  }, [startPolling]);

  // On mount: check if analysis is already running
  useEffect(() => {
    mountedRef.current = true;

    fetchStatus().then((status) => {
      if (status?.status === "running") {
        setIsAnalyzing(true);
        startPolling();
      }
    });

    return () => {
      mountedRef.current = false;
      stopPolling();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    graphData,
    isLoading,
    isAnalyzing,
    error,
    fetchGraph,
    analyzeAndFetch,
    analysisStatus,
  };
}
