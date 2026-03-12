// ---- User & Auth ----

export interface User {
  id: string;
  username: string;
  email: string;
  avatarUrl: string;
  giteaId: number;
  isAdmin: boolean;
  isVerified: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface AuthTokenResponse {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
  user: User;
}

export interface SetupStatusResponse {
  isSetup: boolean;
  orgName: string | null;
}

export interface SetupRequest {
  username: string;
  email: string;
  password: string;
  orgName: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  accessToken: string;
  refreshToken: string;
  tokenType: string;
  expiresIn: number;
}

// ---- Git Provider ----

export interface GitProvider {
  id: string;
  orgId: string;
  providerType: "gitea" | "github";
  displayName: string;
  baseUrl: string;
  isActive: boolean;
  installationStatus: "pending" | "installed" | "error";
  lastSyncedAt: string | null;
  createdAt: string;
}

export interface AvailableProvider {
  provider_type: "gitea" | "github";
  display_name: string;
  base_url: string;
}

export interface ProviderOrg {
  id: number;
  name: string;
  description: string;
  avatar_url: string;
  type: "user" | "organization";
}

// ---- Organization ----

export interface Organization {
  id: string;
  name: string;
  displayName: string;
  description: string;
  avatarUrl: string;
  giteaId: number;
  memberCount: number;
  createdAt: string;
  updatedAt: string;
}

export interface OrgSyncResponse {
  status: string;
  message: string;
  repositoriesFound: number;
}

// ---- Repository ----

export interface Repository {
  id: string;
  orgId: string;
  giteaId: number | null;
  name: string;
  fullName: string;
  description: string | null;
  defaultBranch: string;
  language: string | null;
  languages: Record<string, number> | null;
  isPrivate: boolean;
  isArchived: boolean;
  complexityScore: number | null;
  importanceScore: number | null;
  indexStatus: string;
  lastIndexedAt: string | null;
  createdAt: string;
  updatedAt: string;
}

// ---- Code Entity (functions, classes, modules) ----

export interface CodeEntity {
  id: string;
  repositoryId: string;
  filePath: string;
  name: string;
  entityType: "function" | "class" | "module" | "method";
  startLine: number;
  endLine: number;
  signature: string | null;
  docstring: string | null;
  complexity: number | null;
}

// ---- Dependency ----

export interface Dependency {
  id: string;
  sourceEntityId: string;
  targetEntityId: string;
  dependencyType: "imports" | "calls" | "inherits" | "uses";
  weight: number;
}

// ---- Pull Request ----

export interface PullRequest {
  id: string;
  repoId: string;
  giteaNumber: number;
  title: string;
  description: string | null;
  author: string;
  sourceBranch: string;
  targetBranch: string;
  status: "open" | "closed" | "merged";
  diffStats: {
    additions: number;
    deletions: number;
    files_changed: number;
  } | null;
  complexityScore: number | null;
  riskScore: number | null;
  reviewStatus: ReviewStatus;
  createdAt: string;
  updatedAt: string;
}

export type ReviewStatus =
  | "pending"
  | "in_progress"
  | "completed"
  | "failed";

// ---- Review ----

export interface Review {
  id: string;
  pullRequestId: string;
  status: ReviewStatus;
  overallScore: number | null;
  summary: string | null;
  agentResults: AgentResult[];
  blastRadius: BlastRadiusResult | null;
  createdAt: string;
  completedAt: string | null;
}

export interface AgentResult {
  agentType: AgentType;
  score: number;
  findings: Finding[];
  suggestions: Suggestion[];
  executionTimeMs: number;
}

export type AgentType =
  | "context"
  | "security"
  | "quality"
  | "logic"
  | "dependency"
  | "policy"
  | "suggestion";

export interface Finding {
  severity: "critical" | "warning" | "info";
  category: string;
  message: string;
  filePath: string | null;
  startLine: number | null;
  endLine: number | null;
  snippet: string | null;
}

export interface Suggestion {
  type: "refactor" | "fix" | "improvement" | "style";
  message: string;
  filePath: string | null;
  startLine: number | null;
  endLine: number | null;
  suggestedCode: string | null;
}

// ---- Blast Radius ----

export interface BlastRadiusResult {
  directlyAffected: AffectedEntity[];
  indirectlyAffected: AffectedEntity[];
  riskScore: number;
  summary: string;
}

export interface AffectedEntity {
  entityId: string;
  entityName: string;
  filePath: string;
  impactType: "direct" | "transitive";
  distance: number;
}

// ---- Policy ----

export interface Policy {
  id: string;
  orgId: string;
  repoId: string | null;
  scope: "organization" | "repository";
  name: string;
  description: string | null;
  rules: Record<string, string[]> | null;
  isActive: boolean;
  severity: "warning" | "error" | "critical";
}

// ---- Dashboard / Analytics ----

export interface DashboardStats {
  totalRepositories: number;
  totalPullRequests: number;
  pendingReviews: number;
  avgReviewScore: number;
  securityIssues: number;
  recentActivity: ActivityItem[];
}

export interface ActivityItem {
  id: string;
  type: "review_completed" | "pr_opened" | "repo_indexed" | "policy_violation";
  message: string;
  timestamp: string;
  metadata: Record<string, unknown>;
}

// ---- Webhook ----

export interface WebhookPayload {
  action: string;
  repository: {
    id: number;
    name: string;
    fullName: string;
  };
  pullRequest?: {
    id: number;
    number: number;
    title: string;
    state: string;
  };
  sender: {
    login: string;
  };
}

// ---- Paginated Response ----

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}
