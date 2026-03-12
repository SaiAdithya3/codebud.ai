"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { getCurrentOrgId } from "@/lib/auth";
import type { PullRequest, ReviewStatus } from "@/types";

interface UsePullRequestsOptions {
  page?: number;
  pageSize?: number;
  state?: "open" | "closed" | "merged";
  reviewStatus?: ReviewStatus;
  repositoryId?: string;
  search?: string;
}

interface UsePullRequestsReturn {
  pullRequests: PullRequest[];
  total: number;
  totalPages: number;
  page: number;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

interface PaginatedResponse {
  items: PullRequest[];
  total: number;
  page: number;
  perPage: number;
  totalPages: number;
}

export function usePullRequests(
  options: UsePullRequestsOptions = {}
): UsePullRequestsReturn {
  const { page = 1, pageSize = 20, state, reviewStatus, repositoryId, search } =
    options;
  const [pullRequests, setPullRequests] = useState<PullRequest[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [currentPage, setCurrentPage] = useState(page);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchPullRequests = useCallback(async () => {
    const orgId = getCurrentOrgId();
    if (!orgId) {
      setError("No organization selected");
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const params: Record<string, string> = {
        page: String(page),
        per_page: String(pageSize),
      };
      if (state) params.status = state;
      if (repositoryId) params.repo_id = repositoryId;

      const response = await api.get<PaginatedResponse>(
        `/organizations/${orgId}/pull-requests`,
        params
      );

      setPullRequests(response.items || []);
      setTotal(response.total || 0);
      setTotalPages(response.totalPages || 1);
      setCurrentPage(response.page || page);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to fetch pull requests"
      );
      setPullRequests([]);
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize, state, reviewStatus, repositoryId, search]);

  useEffect(() => {
    fetchPullRequests();
  }, [fetchPullRequests]);

  return {
    pullRequests,
    total,
    totalPages,
    page: currentPage,
    isLoading,
    error,
    refetch: fetchPullRequests,
  };
}
