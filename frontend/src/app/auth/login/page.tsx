"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Code2,
  Loader2,
  AlertCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import {
  setAccessToken,
  setRefreshToken,
  setStoredUser,
  setCurrentOrgId,
  setCurrentOrgName,
  setStoredEmail,
} from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showResendLink, setShowResendLink] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setShowResendLink(false);

    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      setError("Please enter your email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }

    setLoading(true);

    try {
      const response = await api.login(trimmedEmail, password);

      setAccessToken(response.accessToken);
      if (response.refreshToken) {
        setRefreshToken(response.refreshToken);
      }
      if (response.user) {
        setStoredUser({
          id: response.user.id,
          username: response.user.username,
          email: response.user.email,
          avatarUrl: response.user.avatarUrl || "",
        });
      }

      // Fetch user info to get org ID
      try {
        const me = await api.getMe();
        if (me.organizations && me.organizations.length > 0) {
          const org = me.organizations[0];
          setCurrentOrgId(org.id);
          setCurrentOrgName(org.name);

          // Check if git providers are connected
          try {
            const providers = await api.getGitProviders(org.id);
            if (providers.length === 0) {
              router.push("/dashboard/connect");
              return;
            }
          } catch {
            // Non-critical
          }
        }
      } catch {
        // Non-critical
      }

      router.push("/dashboard");
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Login failed. Please try again.";

      if (
        message.toLowerCase().includes("not verified") ||
        message.toLowerCase().includes("verify")
      ) {
        setShowResendLink(true);
        setStoredEmail(trimmedEmail);
      }

      setError(message);
      setLoading(false);
    }
  }

  function handleResendVerification() {
    setStoredEmail(email.trim());
    router.push("/auth/verify");
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <main className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <div className="mx-auto w-full max-w-sm">
          {/* Logo */}
          <div className="mb-8 text-center">
            <Code2 className="mx-auto h-10 w-10 text-primary" />
            <h1 className="mt-3 text-2xl font-bold tracking-tight">
              Sign in to CodeBud
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Enter your credentials to continue
            </p>
          </div>

          {/* Login form */}
          <div className="rounded-lg border border-border bg-card p-6 shadow-sm">
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label
                  htmlFor="email"
                  className="block text-sm font-medium text-foreground"
                >
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    if (error) {
                      setError(null);
                      setShowResendLink(false);
                    }
                  }}
                  placeholder="admin@example.com"
                  disabled={loading}
                  autoComplete="email"
                  className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                />
              </div>

              <div>
                <label
                  htmlFor="password"
                  className="block text-sm font-medium text-foreground"
                >
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    if (error) {
                      setError(null);
                      setShowResendLink(false);
                    }
                  }}
                  placeholder="Enter your password"
                  disabled={loading}
                  autoComplete="current-password"
                  className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                />
              </div>

              {error && (
                <div className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-left text-sm text-destructive">
                  <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <div>
                    <span>{error}</span>
                    {showResendLink && (
                      <button
                        type="button"
                        onClick={handleResendVerification}
                        className="mt-1 block text-sm font-medium underline hover:no-underline"
                      >
                        Resend verification email
                      </button>
                    )}
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-md bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Signing in...
                  </>
                ) : (
                  "Sign In"
                )}
              </button>
            </form>

            <div className="mt-4 text-center">
              <span className="text-xs text-muted-foreground">
                Forgot your password?{" "}
                <span className="cursor-default text-muted-foreground/60">
                  Contact your administrator
                </span>
              </span>
            </div>
          </div>

          <p className="mt-4 text-center text-xs text-muted-foreground">
            Don&apos;t have an account?{" "}
            <Link
              href="/setup"
              className="font-medium text-primary hover:underline"
            >
              Set up CodeBud
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
