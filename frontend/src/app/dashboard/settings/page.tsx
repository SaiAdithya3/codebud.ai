"use client";

import { Settings, Key, Globe, Bot } from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";

export default function SettingsPage() {
  return (
    <DashboardShell
      title="Settings"
      description="Configure your organization and AI review settings."
    >
      <div className="max-w-3xl space-y-8">
        {/* Organization settings */}
        <section className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Globe className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">Organization</h2>
          </div>
          <div className="mt-4 space-y-4">
            <div>
              <label className="block text-sm font-medium">
                Organization Name
              </label>
              <input
                type="text"
                placeholder="Your org name"
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div>
              <label className="block text-sm font-medium">Gitea URL</label>
              <input
                type="url"
                placeholder="https://gitea.example.com"
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
          </div>
        </section>

        {/* AI Provider config */}
        <section className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">AI Providers</h2>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            Configure which AI models to use for code reviews.
          </p>
          <div className="mt-4 space-y-4">
            <div>
              <label className="block text-sm font-medium">
                Primary Provider
              </label>
              <select className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm">
                <option>Claude (Anthropic)</option>
                <option>GPT-4 (OpenAI)</option>
                <option>Gemini (Google)</option>
                <option>Mistral</option>
                <option>Groq</option>
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium">
                Fallback Provider
              </label>
              <select className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm">
                <option>None</option>
                <option>Claude (Anthropic)</option>
                <option>GPT-4 (OpenAI)</option>
                <option>Gemini (Google)</option>
                <option>Mistral</option>
                <option>Groq</option>
              </select>
            </div>
          </div>
        </section>

        {/* API Keys */}
        <section className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Key className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">API Keys</h2>
          </div>
          <p className="mt-2 text-sm text-muted-foreground">
            API keys are stored securely and never exposed in the UI.
          </p>
          <div className="mt-4 space-y-4">
            {["Anthropic", "OpenAI", "Google AI", "Mistral", "Groq"].map(
              (provider) => (
                <div key={provider}>
                  <label className="block text-sm font-medium">
                    {provider} API Key
                  </label>
                  <input
                    type="password"
                    placeholder="sk-..."
                    className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  />
                </div>
              )
            )}
          </div>
        </section>

        {/* Webhook settings */}
        <section className="rounded-lg border border-border p-6">
          <div className="flex items-center gap-2">
            <Settings className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">Webhook Configuration</h2>
          </div>
          <div className="mt-4">
            <label className="block text-sm font-medium">Webhook Secret</label>
            <input
              type="password"
              placeholder="your-webhook-secret"
              className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            />
            <p className="mt-2 text-xs text-muted-foreground">
              Used to verify incoming webhook payloads from Gitea.
            </p>
          </div>
        </section>

        {/* Save button */}
        <div className="flex justify-end">
          <button className="rounded-md bg-primary px-6 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">
            Save Settings
          </button>
        </div>
      </div>
    </DashboardShell>
  );
}
