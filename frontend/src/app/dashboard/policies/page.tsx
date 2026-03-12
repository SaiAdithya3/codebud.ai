"use client";

import { useEffect, useState, useCallback } from "react";
import {
  ScrollText,
  Plus,
  Pencil,
  Trash2,
  X,
  Building2,
  GitBranch,
  Shield,
  AlertTriangle,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Check,
} from "lucide-react";
import { DashboardShell } from "@/components/layout/dashboard-shell";
import { api } from "@/lib/api";
import { getCurrentOrgId } from "@/lib/auth";
import type { Policy, Repository } from "@/types";

type PolicyFormData = {
  scope: "organization" | "repository";
  repoId: string | null;
  name: string;
  description: string;
  severity: "warning" | "error" | "critical";
  isActive: boolean;
  rules: {
    must: string[];
    must_not: string[];
    prefer: string[];
  };
};

const emptyForm: PolicyFormData = {
  scope: "organization",
  repoId: null,
  name: "",
  description: "",
  severity: "warning",
  isActive: true,
  rules: { must: [], must_not: [], prefer: [] },
};

const severityConfig = {
  warning: { label: "Warning", icon: AlertTriangle, color: "text-yellow-500", bg: "bg-yellow-500/10" },
  error: { label: "Error", icon: AlertCircle, color: "text-orange-500", bg: "bg-orange-500/10" },
  critical: { label: "Critical", icon: Shield, color: "text-red-500", bg: "bg-red-500/10" },
};

export default function PoliciesPage() {
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [repos, setRepos] = useState<Repository[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<PolicyFormData>({ ...emptyForm });
  const [ruleInput, setRuleInput] = useState({ must: "", must_not: "", prefer: "" });
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const orgId = getCurrentOrgId();

  const fetchPolicies = useCallback(async () => {
    if (!orgId) return;
    setIsLoading(true);
    try {
      const [policyData, repoData] = await Promise.all([
        api.getPolicies(orgId),
        api.getRepositories(orgId),
      ]);
      setPolicies(policyData);
      setRepos(repoData.items || []);
    } catch (err) {
      console.error("Failed to fetch policies:", err);
    } finally {
      setIsLoading(false);
    }
  }, [orgId]);

  useEffect(() => {
    fetchPolicies();
  }, [fetchPolicies]);

  const openCreateForm = () => {
    setForm({ ...emptyForm });
    setEditingId(null);
    setShowForm(true);
  };

  const openEditForm = (policy: Policy) => {
    const rules = policy.rules || {};
    setForm({
      scope: policy.scope,
      repoId: policy.repoId,
      name: policy.name,
      description: policy.description || "",
      severity: policy.severity,
      isActive: policy.isActive,
      rules: {
        must: (rules as Record<string, string[]>).must || [],
        must_not: (rules as Record<string, string[]>).must_not || [],
        prefer: (rules as Record<string, string[]>).prefer || [],
      },
    });
    setEditingId(policy.id);
    setShowForm(true);
  };

  const handleSave = async () => {
    if (!orgId || !form.name.trim()) return;
    setSaving(true);

    const payload = {
      scope: form.scope,
      repoId: form.scope === "repository" ? form.repoId : null,
      name: form.name.trim(),
      description: form.description.trim() || null,
      severity: form.severity,
      isActive: form.isActive,
      rules: {
        must: form.rules.must.filter(Boolean),
        must_not: form.rules.must_not.filter(Boolean),
        prefer: form.rules.prefer.filter(Boolean),
      },
    };

    try {
      if (editingId) {
        await api.updatePolicy(editingId, payload);
      } else {
        await api.createPolicy(orgId, payload as unknown as Omit<Policy, "id">);
      }
      setShowForm(false);
      setEditingId(null);
      await fetchPolicies();
    } catch (err) {
      console.error("Failed to save policy:", err);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (policyId: string) => {
    if (!confirm("Delete this policy? This cannot be undone.")) return;
    try {
      await api.deletePolicy(policyId);
      await fetchPolicies();
    } catch (err) {
      console.error("Failed to delete policy:", err);
    }
  };

  const addRule = (type: "must" | "must_not" | "prefer") => {
    const value = ruleInput[type].trim();
    if (!value) return;
    setForm((prev) => ({
      ...prev,
      rules: { ...prev.rules, [type]: [...prev.rules[type], value] },
    }));
    setRuleInput((prev) => ({ ...prev, [type]: "" }));
  };

  const removeRule = (type: "must" | "must_not" | "prefer", index: number) => {
    setForm((prev) => ({
      ...prev,
      rules: {
        ...prev.rules,
        [type]: prev.rules[type].filter((_, i) => i !== index),
      },
    }));
  };

  const getRepoName = (repoId: string | null) => {
    if (!repoId) return null;
    return repos.find((r) => r.id === repoId)?.name || repoId;
  };

  const orgPolicies = policies.filter((p) => p.scope === "organization");
  const repoPolicies = policies.filter((p) => p.scope === "repository");

  return (
    <DashboardShell
      title="Policies"
      description="Define coding standards and review rules. Policies are enforced during every AI review."
      actions={
        <button
          onClick={openCreateForm}
          className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
        >
          <Plus className="h-4 w-4" />
          Create Policy
        </button>
      }
    >
      {/* Create/Edit Modal */}
      {showForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="mx-4 w-full max-w-2xl rounded-lg border border-border bg-background p-6 shadow-xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-lg font-semibold">
                {editingId ? "Edit Policy" : "Create Policy"}
              </h2>
              <button onClick={() => setShowForm(false)} className="text-muted-foreground hover:text-foreground">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-4">
              {/* Name */}
              <div>
                <label className="block text-sm font-medium mb-1">Policy Name</label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g. No hardcoded secrets"
                  className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>

              {/* Description */}
              <div>
                <label className="block text-sm font-medium mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder="Describe what this policy enforces..."
                  rows={2}
                  className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>

              {/* Scope & Severity */}
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">Scope</label>
                  <select
                    value={form.scope}
                    onChange={(e) => setForm({ ...form, scope: e.target.value as "organization" | "repository" })}
                    className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                  >
                    <option value="organization">Organization-wide</option>
                    <option value="repository">Specific Repository</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Severity</label>
                  <select
                    value={form.severity}
                    onChange={(e) => setForm({ ...form, severity: e.target.value as "warning" | "error" | "critical" })}
                    className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                  >
                    <option value="warning">Warning</option>
                    <option value="error">Error</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
              </div>

              {/* Repo selector */}
              {form.scope === "repository" && (
                <div>
                  <label className="block text-sm font-medium mb-1">Repository</label>
                  <select
                    value={form.repoId || ""}
                    onChange={(e) => setForm({ ...form, repoId: e.target.value || null })}
                    className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                  >
                    <option value="">Select a repository...</option>
                    {repos.map((r) => (
                      <option key={r.id} value={r.id}>{r.name}</option>
                    ))}
                  </select>
                </div>
              )}

              {/* Rules */}
              {(["must", "must_not", "prefer"] as const).map((type) => {
                const labels = {
                  must: { title: "MUST", desc: "Code MUST follow these rules (violations are flagged)", color: "text-red-400" },
                  must_not: { title: "MUST NOT", desc: "Code MUST NOT do these things", color: "text-orange-400" },
                  prefer: { title: "PREFER", desc: "Code SHOULD follow these (soft recommendations)", color: "text-blue-400" },
                };
                const cfg = labels[type];
                return (
                  <div key={type}>
                    <label className="block text-sm font-medium mb-1">
                      <span className={cfg.color}>{cfg.title}</span>
                      <span className="text-muted-foreground font-normal ml-2">{cfg.desc}</span>
                    </label>
                    <div className="space-y-2">
                      {form.rules[type].map((rule, i) => (
                        <div key={i} className="flex items-center gap-2">
                          <span className="flex-1 rounded border border-border px-3 py-1.5 text-sm bg-muted/30">{rule}</span>
                          <button onClick={() => removeRule(type, i)} className="text-muted-foreground hover:text-red-500">
                            <X className="h-4 w-4" />
                          </button>
                        </div>
                      ))}
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={ruleInput[type]}
                          onChange={(e) => setRuleInput({ ...ruleInput, [type]: e.target.value })}
                          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addRule(type))}
                          placeholder={`Add a ${cfg.title.toLowerCase()} rule...`}
                          className="flex-1 rounded-md border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                        />
                        <button
                          onClick={() => addRule(type)}
                          className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted"
                        >
                          Add
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}

              {/* Active toggle */}
              <div className="flex items-center gap-3 pt-2">
                <button
                  onClick={() => setForm({ ...form, isActive: !form.isActive })}
                  className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                    form.isActive ? "bg-primary" : "bg-muted"
                  }`}
                >
                  <span
                    className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                      form.isActive ? "translate-x-6" : "translate-x-1"
                    }`}
                  />
                </button>
                <span className="text-sm">{form.isActive ? "Active" : "Inactive"}</span>
              </div>
            </div>

            {/* Actions */}
            <div className="mt-6 flex justify-end gap-3">
              <button
                onClick={() => setShowForm(false)}
                className="rounded-md border border-border px-4 py-2 text-sm hover:bg-muted"
              >
                Cancel
              </button>
              <button
                onClick={handleSave}
                disabled={saving || !form.name.trim()}
                className="flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                {saving ? "Saving..." : editingId ? "Update Policy" : "Create Policy"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Loading state */}
      {isLoading ? (
        <div className="rounded-lg border border-border p-12 text-center">
          <p className="text-muted-foreground">Loading policies...</p>
        </div>
      ) : policies.length === 0 ? (
        /* Empty state */
        <div className="rounded-lg border border-border p-12 text-center">
          <ScrollText className="mx-auto h-12 w-12 text-muted-foreground" />
          <h3 className="mt-4 font-semibold">No policies configured</h3>
          <p className="mt-2 text-sm text-muted-foreground">
            Create policies to enforce coding standards, security requirements,
            and review rules. Policies are checked during every AI review.
          </p>
          <button
            onClick={openCreateForm}
            className="mt-4 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
          >
            Create Your First Policy
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Organization Policies */}
          {orgPolicies.length > 0 && (
            <div>
              <div className="flex items-center gap-2 mb-3">
                <Building2 className="h-4 w-4 text-muted-foreground" />
                <h3 className="font-semibold text-sm uppercase tracking-wide text-muted-foreground">
                  Organization Policies
                </h3>
                <span className="text-xs text-muted-foreground">({orgPolicies.length})</span>
              </div>
              <div className="space-y-2">
                {orgPolicies.map((policy) => (
                  <PolicyCard
                    key={policy.id}
                    policy={policy}
                    expanded={expandedId === policy.id}
                    onToggle={() => setExpandedId(expandedId === policy.id ? null : policy.id)}
                    onEdit={() => openEditForm(policy)}
                    onDelete={() => handleDelete(policy.id)}
                    repoName={null}
                  />
                ))}
              </div>
            </div>
          )}

          {/* Repository Policies */}
          {repoPolicies.length > 0 && (
            <div>
              <div className="flex items-center gap-2 mb-3">
                <GitBranch className="h-4 w-4 text-muted-foreground" />
                <h3 className="font-semibold text-sm uppercase tracking-wide text-muted-foreground">
                  Repository Policies
                </h3>
                <span className="text-xs text-muted-foreground">({repoPolicies.length})</span>
              </div>
              <div className="space-y-2">
                {repoPolicies.map((policy) => (
                  <PolicyCard
                    key={policy.id}
                    policy={policy}
                    expanded={expandedId === policy.id}
                    onToggle={() => setExpandedId(expandedId === policy.id ? null : policy.id)}
                    onEdit={() => openEditForm(policy)}
                    onDelete={() => handleDelete(policy.id)}
                    repoName={getRepoName(policy.repoId)}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Info cards */}
      <div className="mt-8 grid gap-4 sm:grid-cols-3">
        <div className="rounded-lg border border-border p-6">
          <h4 className="font-semibold">MUST Rules</h4>
          <p className="mt-2 text-sm text-muted-foreground">
            Hard requirements. Violations are flagged as findings in every review.
          </p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <h4 className="font-semibold">MUST NOT Rules</h4>
          <p className="mt-2 text-sm text-muted-foreground">
            Prohibited patterns. Flag code that does things it shouldn&apos;t.
          </p>
        </div>
        <div className="rounded-lg border border-border p-6">
          <h4 className="font-semibold">PREFER Rules</h4>
          <p className="mt-2 text-sm text-muted-foreground">
            Soft recommendations. Suggest improvements without hard-blocking.
          </p>
        </div>
      </div>
    </DashboardShell>
  );
}

function PolicyCard({
  policy,
  expanded,
  onToggle,
  onEdit,
  onDelete,
  repoName,
}: {
  policy: Policy;
  expanded: boolean;
  onToggle: () => void;
  onEdit: () => void;
  onDelete: () => void;
  repoName: string | null;
}) {
  const sev = severityConfig[policy.severity] || severityConfig.warning;
  const SevIcon = sev.icon;
  const rules = (policy.rules || {}) as Record<string, string[]>;
  const totalRules =
    (rules.must?.length || 0) + (rules.must_not?.length || 0) + (rules.prefer?.length || 0);

  return (
    <div className="rounded-lg border border-border bg-card">
      <div
        className="flex items-center gap-3 px-4 py-3 cursor-pointer hover:bg-muted/30"
        onClick={onToggle}
      >
        <div className={`rounded-full p-1.5 ${sev.bg}`}>
          <SevIcon className={`h-4 w-4 ${sev.color}`} />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <span className="font-medium truncate">{policy.name}</span>
            {!policy.isActive && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-muted text-muted-foreground">
                Inactive
              </span>
            )}
            {repoName && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-500">
                {repoName}
              </span>
            )}
          </div>
          {policy.description && (
            <p className="text-sm text-muted-foreground truncate mt-0.5">{policy.description}</p>
          )}
        </div>
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span>{totalRules} rules</span>
          <span className={`text-xs px-1.5 py-0.5 rounded ${sev.bg} ${sev.color}`}>
            {sev.label}
          </span>
          {expanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </div>
      </div>

      {expanded && (
        <div className="border-t border-border px-4 py-3">
          {(["must", "must_not", "prefer"] as const).map((type) => {
            const items = rules[type] || [];
            if (items.length === 0) return null;
            const labels = {
              must: { title: "MUST", color: "text-red-400" },
              must_not: { title: "MUST NOT", color: "text-orange-400" },
              prefer: { title: "PREFER", color: "text-blue-400" },
            };
            const cfg = labels[type];
            return (
              <div key={type} className="mb-3 last:mb-0">
                <h5 className={`text-xs font-semibold ${cfg.color} mb-1`}>{cfg.title}</h5>
                <ul className="space-y-1">
                  {items.map((rule, i) => (
                    <li key={i} className="flex items-start gap-2 text-sm">
                      <Check className="h-4 w-4 text-muted-foreground mt-0.5 shrink-0" />
                      <span>{rule}</span>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}

          <div className="flex justify-end gap-2 mt-4 pt-3 border-t border-border">
            <button
              onClick={(e) => { e.stopPropagation(); onEdit(); }}
              className="flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted"
            >
              <Pencil className="h-3.5 w-3.5" /> Edit
            </button>
            <button
              onClick={(e) => { e.stopPropagation(); onDelete(); }}
              className="flex items-center gap-1.5 rounded-md border border-red-500/30 px-3 py-1.5 text-sm text-red-500 hover:bg-red-500/10"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
