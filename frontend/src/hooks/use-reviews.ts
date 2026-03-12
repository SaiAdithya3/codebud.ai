"use client";

import { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/api";
import type { Review } from "@/types";

interface UseReviewsReturn {
  review: Review | null;
  isLoading: boolean;
  error: string | null;
  triggerReview: () => Promise<void>;
  refetch: () => void;
}

export function useReview(pullRequestId: string | null): UseReviewsReturn {
  const [review, setReview] = useState<Review | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchReview = useCallback(async () => {
    if (!pullRequestId) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await api.get<Review>(
        `/pull-requests/${pullRequestId}/review`
      );
      setReview(response);
    } catch (err) {
      // 404 is expected if no review exists yet
      if (err instanceof Error && err.message.includes("404")) {
        setReview(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to fetch review");
      }
    } finally {
      setIsLoading(false);
    }
  }, [pullRequestId]);

  const triggerReview = useCallback(async () => {
    if (!pullRequestId) return;

    setIsLoading(true);
    setError(null);

    try {
      const response = await api.post<Review>(
        `/pull-requests/${pullRequestId}/review`
      );
      setReview(response);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to trigger review"
      );
    } finally {
      setIsLoading(false);
    }
  }, [pullRequestId]);

  useEffect(() => {
    fetchReview();
  }, [fetchReview]);

  return {
    review,
    isLoading,
    error,
    triggerReview,
    refetch: fetchReview,
  };
}
