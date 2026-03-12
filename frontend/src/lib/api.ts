import type {
  SetupStatusResponse,
  AuthTokenResponse,
  GitProvider,
  AvailableProvider,
  ProviderOrg,
  Policy,
  Repository,
} from "@/types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface ApiError {
  error: string;
  message: string;
  details?: unknown;
}

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private getHeaders(): HeadersInit {
    const headers: HeadersInit = {
      "Content-Type": "application/json",
    };

    if (typeof window !== "undefined") {
      const token = localStorage.getItem("access_token");
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }
    }

    return headers;
  }

  private async handleResponse<T>(response: Response): Promise<T> {
    if (!response.ok) {
      const error: ApiError = await response.json().catch(() => ({
        error: "unknown_error",
        message: response.statusText,
      }));

      if (response.status === 401) {
        if (typeof window !== "undefined") {
          localStorage.removeItem("access_token");
          localStorage.removeItem("refresh_token");
          localStorage.removeItem("user");
          window.location.href = "/auth/login";
        }
      }

      throw new Error(error.message || "An error occurred");
    }

    // 204 No Content — nothing to parse
    if (response.status === 204) {
      return undefined as T;
    }

    return response.json();
  }

  async get<T>(path: string, params?: Record<string, string>): Promise<T> {
    const url = new URL(`${this.baseUrl}${path}`);
    if (params) {
      Object.entries(params).forEach(([key, value]) =>
        url.searchParams.set(key, value)
      );
    }

    const response = await fetch(url.toString(), {
      method: "GET",
      headers: this.getHeaders(),
    });

    return this.handleResponse<T>(response);
  }

  async post<T>(path: string, body?: unknown): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: "POST",
      headers: this.getHeaders(),
      body: body ? JSON.stringify(body) : undefined,
    });

    return this.handleResponse<T>(response);
  }

  async put<T>(path: string, body?: unknown): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: "PUT",
      headers: this.getHeaders(),
      body: body ? JSON.stringify(body) : undefined,
    });

    return this.handleResponse<T>(response);
  }

  async delete<T>(path: string): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: "DELETE",
      headers: this.getHeaders(),
    });

    return this.handleResponse<T>(response);
  }

  // ---- Auth endpoints ----

  async setupStatus(): Promise<SetupStatusResponse> {
    return this.get<SetupStatusResponse>("/auth/setup-status");
  }

  async setup(data: {
    username: string;
    email: string;
    password: string;
    orgName: string;
    orgDescription?: string;
  }): Promise<{ message: string }> {
    return this.post<{ message: string }>("/auth/setup", data);
  }

  async login(
    email: string,
    password: string
  ): Promise<AuthTokenResponse> {
    return this.post<AuthTokenResponse>("/auth/login", { email, password });
  }

  async verifyEmail(token: string): Promise<{ message: string }> {
    return this.get<{ message: string }>("/auth/verify", { token });
  }

  async resendVerification(
    email: string
  ): Promise<{ message: string }> {
    return this.post<{ message: string }>("/auth/resend-verification", {
      email,
    });
  }

  async getMe(): Promise<{
    id: string;
    username: string;
    email: string;
    avatar_url: string;
    is_admin: boolean;
    organizations: { id: string; name: string; description: string }[];
  }> {
    return this.get("/auth/me");
  }

  // ---- Git Provider endpoints ----

  async getAvailableProviders(): Promise<AvailableProvider[]> {
    const res = await this.get<{ providers: AvailableProvider[] }>("/git-providers/available");
    return res.providers;
  }

  async getGitProviders(orgId: string): Promise<GitProvider[]> {
    return this.get<GitProvider[]>(
      `/organizations/${orgId}/git-providers`
    );
  }

  /** Creates provider record and returns OAuth authorize URL */
  async installProvider(orgId: string, providerType: string): Promise<{ authorize_url?: string; provider_id: string; already_installed?: boolean }> {
    return this.post<{ authorize_url?: string; provider_id: string; already_installed?: boolean }>(
      `/organizations/${orgId}/git-providers/install/${providerType}`
    );
  }

  async getProviderOrgs(providerId: string): Promise<{ orgs: ProviderOrg[]; provider_id: string; provider_type: string }> {
    return this.get<{ orgs: ProviderOrg[]; provider_id: string; provider_type: string }>(
      `/git-providers/${providerId}/orgs`
    );
  }

  async syncProviderRepos(providerId: string, orgName: string): Promise<{ message: string; synced_count: number; pr_count: number }> {
    return this.post<{ message: string; synced_count: number; pr_count: number }>(
      `/git-providers/${providerId}/sync?org_name=${encodeURIComponent(orgName)}`
    );
  }

  async deleteGitProvider(id: string): Promise<{ message: string }> {
    return this.delete<{ message: string }>(`/git-providers/${id}`);
  }

  // ---- Policy endpoints ----

  async getPolicies(orgId: string, params?: Record<string, string>): Promise<Policy[]> {
    return this.get<Policy[]>(`/organizations/${orgId}/policies`, params);
  }

  async createPolicy(orgId: string, data: Omit<Policy, "id">): Promise<Policy> {
    return this.post<Policy>(`/organizations/${orgId}/policies`, data);
  }

  async updatePolicy(policyId: string, data: Partial<Policy>): Promise<Policy> {
    return this.put<Policy>(`/policies/${policyId}`, data);
  }

  async deletePolicy(policyId: string): Promise<void> {
    return this.delete<void>(`/policies/${policyId}`);
  }

  // ---- Repository endpoints ----

  async getRepositories(orgId: string): Promise<{ items: Repository[]; total: number }> {
    return this.get<{ items: Repository[]; total: number }>(`/organizations/${orgId}/repositories`, { per_page: "100" });
  }
}

export const api = new ApiClient(API_BASE_URL);
