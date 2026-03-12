"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Code2,
  Loader2,
  AlertCircle,
  CheckCircle2,
  ChevronRight,
  ChevronLeft,
} from "lucide-react";
import { api } from "@/lib/api";
import { setStoredEmail } from "@/lib/auth";

interface FormData {
  orgName: string;
  orgDescription: string;
  username: string;
  email: string;
  password: string;
  confirmPassword: string;
}

const initialFormData: FormData = {
  orgName: "",
  orgDescription: "",
  username: "",
  email: "",
  password: "",
  confirmPassword: "",
};

const steps = [
  { label: "Organization", number: 1 },
  { label: "Admin Account", number: 2 },
  { label: "Review", number: 3 },
];

export default function SetupPage() {
  const router = useRouter();
  const [currentStep, setCurrentStep] = useState(1);
  const [formData, setFormData] = useState<FormData>(initialFormData);
  const [loading, setLoading] = useState(false);
  const [checkingStatus, setCheckingStatus] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<keyof FormData, string>>>({});

  useEffect(() => {
    async function checkSetup() {
      try {
        const status = await api.setupStatus();
        if (status.isSetup) {
          router.push("/auth/login");
          return;
        }
      } catch {
        // API unreachable, allow setup
      }
      setCheckingStatus(false);
    }
    checkSetup();
  }, [router]);

  function updateField(field: keyof FormData, value: string) {
    setFormData((prev) => ({ ...prev, [field]: value }));
    if (fieldErrors[field]) {
      setFieldErrors((prev) => {
        const next = { ...prev };
        delete next[field];
        return next;
      });
    }
    if (error) setError(null);
  }

  function validateStep1(): boolean {
    const errors: Partial<Record<keyof FormData, string>> = {};
    if (!formData.orgName.trim()) {
      errors.orgName = "Organization name is required.";
    } else if (formData.orgName.trim().length < 2) {
      errors.orgName = "Organization name must be at least 2 characters.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  function validateStep2(): boolean {
    const errors: Partial<Record<keyof FormData, string>> = {};
    if (!formData.username.trim()) {
      errors.username = "Username is required.";
    } else if (formData.username.trim().length < 3) {
      errors.username = "Username must be at least 3 characters.";
    }
    if (!formData.email.trim()) {
      errors.email = "Email is required.";
    } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(formData.email.trim())) {
      errors.email = "Please enter a valid email address.";
    }
    if (!formData.password) {
      errors.password = "Password is required.";
    } else if (formData.password.length < 8) {
      errors.password = "Password must be at least 8 characters.";
    }
    if (!formData.confirmPassword) {
      errors.confirmPassword = "Please confirm your password.";
    } else if (formData.password !== formData.confirmPassword) {
      errors.confirmPassword = "Passwords do not match.";
    }
    setFieldErrors(errors);
    return Object.keys(errors).length === 0;
  }

  function handleNext() {
    if (currentStep === 1 && validateStep1()) {
      setCurrentStep(2);
    } else if (currentStep === 2 && validateStep2()) {
      setCurrentStep(3);
    }
  }

  function handleBack() {
    setFieldErrors({});
    setError(null);
    setCurrentStep((prev) => Math.max(1, prev - 1));
  }

  async function handleSubmit() {
    setError(null);
    setLoading(true);

    try {
      await api.setup({
        orgName: formData.orgName.trim(),
        orgDescription: formData.orgDescription.trim(),
        username: formData.username.trim(),
        email: formData.email.trim(),
        password: formData.password,
      });

      setStoredEmail(formData.email.trim());
      router.push("/auth/verify");
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Setup failed. Please try again.";
      if (message.toLowerCase().includes("already") || message.toLowerCase().includes("setup")) {
        router.push("/auth/login");
        return;
      }
      setError(message);
    } finally {
      setLoading(false);
    }
  }

  if (checkingStatus) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <main className="flex flex-1 flex-col items-center justify-center px-6 py-16">
        <div className="mx-auto w-full max-w-lg">
          {/* Logo */}
          <div className="mb-8 text-center">
            <Code2 className="mx-auto h-10 w-10 text-primary" />
            <h1 className="mt-3 text-2xl font-bold tracking-tight">
              Set Up CodeBud
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Create your organization and admin account
            </p>
          </div>

          {/* Stepper */}
          <div className="mb-8 flex items-center justify-center gap-2">
            {steps.map((step, idx) => (
              <div key={step.number} className="flex items-center gap-2">
                <div
                  className={`flex h-8 w-8 items-center justify-center rounded-full text-xs font-semibold ${
                    currentStep > step.number
                      ? "bg-primary text-primary-foreground"
                      : currentStep === step.number
                      ? "bg-primary text-primary-foreground"
                      : "bg-muted text-muted-foreground"
                  }`}
                >
                  {currentStep > step.number ? (
                    <CheckCircle2 className="h-4 w-4" />
                  ) : (
                    step.number
                  )}
                </div>
                <span
                  className={`text-xs font-medium ${
                    currentStep >= step.number
                      ? "text-foreground"
                      : "text-muted-foreground"
                  }`}
                >
                  {step.label}
                </span>
                {idx < steps.length - 1 && (
                  <div
                    className={`h-px w-8 ${
                      currentStep > step.number ? "bg-primary" : "bg-border"
                    }`}
                  />
                )}
              </div>
            ))}
          </div>

          {/* Form card */}
          <div className="rounded-lg border border-border bg-card p-6 shadow-sm">
            {error && (
              <div className="mb-4 flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
                <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* Step 1: Organization */}
            {currentStep === 1 && (
              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="orgName"
                    className="block text-sm font-medium text-foreground"
                  >
                    Organization Name <span className="text-destructive">*</span>
                  </label>
                  <input
                    id="orgName"
                    type="text"
                    value={formData.orgName}
                    onChange={(e) => updateField("orgName", e.target.value)}
                    placeholder="My Company"
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                  {fieldErrors.orgName && (
                    <p className="mt-1 text-xs text-destructive">
                      {fieldErrors.orgName}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="orgDescription"
                    className="block text-sm font-medium text-foreground"
                  >
                    Description{" "}
                    <span className="text-muted-foreground">(optional)</span>
                  </label>
                  <textarea
                    id="orgDescription"
                    value={formData.orgDescription}
                    onChange={(e) =>
                      updateField("orgDescription", e.target.value)
                    }
                    placeholder="A brief description of your organization"
                    rows={3}
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                </div>
              </div>
            )}

            {/* Step 2: Admin Account */}
            {currentStep === 2 && (
              <div className="space-y-4">
                <div>
                  <label
                    htmlFor="username"
                    className="block text-sm font-medium text-foreground"
                  >
                    Username <span className="text-destructive">*</span>
                  </label>
                  <input
                    id="username"
                    type="text"
                    value={formData.username}
                    onChange={(e) => updateField("username", e.target.value)}
                    placeholder="admin"
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                  {fieldErrors.username && (
                    <p className="mt-1 text-xs text-destructive">
                      {fieldErrors.username}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="email"
                    className="block text-sm font-medium text-foreground"
                  >
                    Email <span className="text-destructive">*</span>
                  </label>
                  <input
                    id="email"
                    type="email"
                    value={formData.email}
                    onChange={(e) => updateField("email", e.target.value)}
                    placeholder="admin@example.com"
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                  {fieldErrors.email && (
                    <p className="mt-1 text-xs text-destructive">
                      {fieldErrors.email}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="password"
                    className="block text-sm font-medium text-foreground"
                  >
                    Password <span className="text-destructive">*</span>
                  </label>
                  <input
                    id="password"
                    type="password"
                    value={formData.password}
                    onChange={(e) => updateField("password", e.target.value)}
                    placeholder="At least 8 characters"
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                  {fieldErrors.password && (
                    <p className="mt-1 text-xs text-destructive">
                      {fieldErrors.password}
                    </p>
                  )}
                </div>
                <div>
                  <label
                    htmlFor="confirmPassword"
                    className="block text-sm font-medium text-foreground"
                  >
                    Confirm Password <span className="text-destructive">*</span>
                  </label>
                  <input
                    id="confirmPassword"
                    type="password"
                    value={formData.confirmPassword}
                    onChange={(e) =>
                      updateField("confirmPassword", e.target.value)
                    }
                    placeholder="Re-enter your password"
                    className="mt-1.5 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                  {fieldErrors.confirmPassword && (
                    <p className="mt-1 text-xs text-destructive">
                      {fieldErrors.confirmPassword}
                    </p>
                  )}
                </div>
              </div>
            )}

            {/* Step 3: Review */}
            {currentStep === 3 && (
              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-foreground">
                  Review your details
                </h3>
                <div className="space-y-3 rounded-md border border-border bg-muted/30 p-4 text-sm">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Organization</span>
                    <span className="font-medium">{formData.orgName}</span>
                  </div>
                  {formData.orgDescription && (
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Description</span>
                      <span className="max-w-[200px] truncate font-medium">
                        {formData.orgDescription}
                      </span>
                    </div>
                  )}
                  <div className="border-t border-border pt-3" />
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Username</span>
                    <span className="font-medium">{formData.username}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Email</span>
                    <span className="font-medium">{formData.email}</span>
                  </div>
                </div>
              </div>
            )}

            {/* Navigation buttons */}
            <div className="mt-6 flex items-center justify-between">
              {currentStep > 1 ? (
                <button
                  type="button"
                  onClick={handleBack}
                  disabled={loading}
                  className="flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:text-foreground disabled:opacity-50"
                >
                  <ChevronLeft className="h-4 w-4" />
                  Back
                </button>
              ) : (
                <div />
              )}

              {currentStep < 3 ? (
                <button
                  type="button"
                  onClick={handleNext}
                  className="flex items-center gap-1 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleSubmit}
                  disabled={loading}
                  className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {loading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Creating...
                    </>
                  ) : (
                    "Create Organization"
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
