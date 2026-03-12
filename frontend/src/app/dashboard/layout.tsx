"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import {
  isAuthenticated,
  setStoredUser,
  setCurrentOrgId,
  setCurrentOrgName,
} from "@/lib/auth";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    async function ensureUser() {
      if (isAuthenticated()) {
        setChecking(false);
        return;
      }
      try {
        const me = await api.getMe();
        setStoredUser({
          id: me.id,
          username: me.username,
          email: me.email ?? "",
          avatarUrl: me.avatar_url ?? "",
        });
        if (me.organizations?.length) {
          setCurrentOrgId(me.organizations[0].id);
          setCurrentOrgName(me.organizations[0].name ?? "");
        }
        setChecking(false);
      } catch {
        router.push("/auth/login");
      }
    }
    ensureUser();
  }, [router]);

  if (checking) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  // Connect page gets the full dashboard layout (with sidebar)
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
