"use client";

import { useEffect, useState, useCallback, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import {
  Code2,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Mail,
} from "lucide-react";
import { api } from "@/lib/api";
import { getStoredEmail } from "@/lib/auth";

function VerifyContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  const [status, setStatus] = useState<
    "loading" | "verified" | "waiting" | "error"
  >(token ? "loading" : "waiting");
  const [error, setError] = useState<string | null>(null);
  const [resending, setResending] = useState(false);
  const [resendSuccess, setResendSuccess] = useState(false);
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    setEmail(getStoredEmail());
  }, []);

  const verifyToken = useCallback(async () => {
    if (!token) return;
    setStatus("loading");
    setError(null);

    try {
      await api.verifyEmail(token);
      setStatus("verified");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Verification failed. The link may have expired."
      );
      setStatus("error");
    }
  }, [token]);

  useEffect(() => {
    if (token) {
      verifyToken();
    }
  }, [token, verifyToken]);

  async function handleResend() {
    const targetEmail = email;
    if (!targetEmail) {
      setError("No email address found. Please go back to the setup page.");
      return;
    }

    setResending(true);
    setError(null);
    setResendSuccess(false);

    try {
      await api.resendVerification(targetEmail);
      setResendSuccess(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to resend verification email."
      );
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <main className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <div className="mx-auto w-full max-w-md text-center">
          {/* Logo */}
          <div className="mb-8">
            <Code2 className="mx-auto h-10 w-10 text-primary" />
          </div>

          <div className="rounded-lg border border-border bg-card p-6 shadow-sm">
            {/* Loading state - verifying token */}
            {status === "loading" && (
              <div className="space-y-4">
                <Loader2 className="mx-auto h-10 w-10 animate-spin text-primary" />
                <h2 className="text-lg font-semibold">Verifying your email...</h2>
                <p className="text-sm text-muted-foreground">
                  Please wait while we confirm your email address.
                </p>
              </div>
            )}

            {/* Verified state */}
            {status === "verified" && (
              <div className="space-y-4">
                <CheckCircle2 className="mx-auto h-10 w-10 text-green-500" />
                <h2 className="text-lg font-semibold">Email Verified!</h2>
                <p className="text-sm text-muted-foreground">
                  Your email has been successfully verified. You can now log in
                  to your account.
                </p>
                <Link
                  href="/auth/login"
                  className="mt-2 inline-flex items-center justify-center rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
                >
                  Continue to Login
                </Link>
              </div>
            )}

            {/* Waiting state - check inbox */}
            {status === "waiting" && (
              <div className="space-y-4">
                <Mail className="mx-auto h-10 w-10 text-primary" />
                <h2 className="text-lg font-semibold">Check Your Inbox</h2>
                <p className="text-sm text-muted-foreground">
                  {email ? (
                    <>
                      We sent a verification email to{" "}
                      <span className="font-medium text-foreground">
                        {email}
                      </span>
                      . Click the link in the email to verify your account.
                    </>
                  ) : (
                    "We sent a verification email to your address. Click the link in the email to verify your account."
                  )}
                </p>

                {resendSuccess && (
                  <div className="flex items-center justify-center gap-2 rounded-md border border-green-500/30 bg-green-500/5 px-3 py-2 text-sm text-green-600">
                    <CheckCircle2 className="h-4 w-4" />
                    Verification email resent!
                  </div>
                )}

                {error && (
                  <div className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-left text-sm text-destructive">
                    <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                    <span>{error}</span>
                  </div>
                )}

                <div className="pt-2">
                  <p className="mb-2 text-xs text-muted-foreground">
                    Didn&apos;t receive the email?
                  </p>
                  <button
                    onClick={handleResend}
                    disabled={resending}
                    className="inline-flex items-center gap-2 rounded-md border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {resending ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Resending...
                      </>
                    ) : (
                      "Resend Verification Email"
                    )}
                  </button>
                </div>
              </div>
            )}

            {/* Error state */}
            {status === "error" && (
              <div className="space-y-4">
                <AlertCircle className="mx-auto h-10 w-10 text-destructive" />
                <h2 className="text-lg font-semibold">Verification Failed</h2>
                <p className="text-sm text-destructive">
                  {error || "Something went wrong during verification."}
                </p>
                <div className="flex flex-col gap-2">
                  <button
                    onClick={handleResend}
                    disabled={resending}
                    className="inline-flex items-center justify-center gap-2 rounded-md border border-border px-4 py-2 text-sm font-medium text-foreground hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {resending ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Resending...
                      </>
                    ) : (
                      "Resend Verification Email"
                    )}
                  </button>
                  <Link
                    href="/auth/login"
                    className="text-sm text-muted-foreground hover:text-foreground"
                  >
                    Go to Login
                  </Link>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

export default function VerifyPage() {
  return (
    <Suspense
      fallback={
        <div className="flex h-screen items-center justify-center bg-background">
          <Loader2 className="h-8 w-8 animate-spin text-primary" />
        </div>
      }
    >
      <VerifyContent />
    </Suspense>
  );
}
