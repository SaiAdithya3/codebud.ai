export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

export function setAccessToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("access_token", token);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

export function setRefreshToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("refresh_token", token);
}

export function clearAccessToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("access_token");
}

export function getStoredUser(): { id: string; username: string; email: string; avatarUrl: string } | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("user");
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function setStoredUser(user: { id: string; username: string; email: string; avatarUrl: string }): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("user", JSON.stringify(user));
}

export function getCurrentOrgId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("current_org_id");
}

export function setCurrentOrgId(orgId: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("current_org_id", orgId);
}

export function getCurrentOrgName(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("current_org_name");
}

export function setCurrentOrgName(name: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("current_org_name", name);
}

export function getStoredEmail(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("pending_verification_email");
}

export function setStoredEmail(email: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("pending_verification_email", email);
}

export function isAuthenticated(): boolean {
  return !!getAccessToken() || !!getStoredUser();
}

export function logout(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("current_org_id");
  localStorage.removeItem("current_org_name");
  localStorage.removeItem("user");
  localStorage.removeItem("pending_verification_email");
  window.location.href = "/";
}
