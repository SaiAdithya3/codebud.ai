"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import { getCurrentOrgId } from "@/lib/auth";
import type { Repository } from "@/types";

interface UseRepositoriesOptions {
  page?: number;
  pageSize?: number;
  language?: string;
  search?: string;
}

interface UseRepositoriesReturn {
  repositories: Repository[];
  total: number;
  totalPages: number;
  page: number;
  isLoading: boolean;
  error: string | null;
  refetch: () => void;
}

interface PaginatedResponse {
  items: Repository[];
  total: number;
  page: number;
  perPage: number;
  totalPages: number;
}

export function useRepositories(
  options: UseRepositoriesOptions = {}
): UseRepositoriesReturn {
  const { page = 1, pageSize = 20, language, search } = options;
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(0);
  const [currentPage, setCurrentPage] = useState(page);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchRepositories = useCallback(async () => {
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
      if (language) params.language = language;
      if (search) params.search = search;

      const response = await api.get<PaginatedResponse>(
        `/organizations/${orgId}/repositories`,
        params
      );

      setRepositories(response.items || []);
      setTotal(response.total || 0);
      setTotalPages(response.totalPages || 1);
      setCurrentPage(response.page || page);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch repositories");
      setRepositories([]);
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize, language, search]);

  useEffect(() => {
    fetchRepositories();
  }, [fetchRepositories]);

  return {
    repositories,
    total,
    totalPages,
    page: currentPage,
    isLoading,
    error,
    refetch: fetchRepositories,
  };
}
