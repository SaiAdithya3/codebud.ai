"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  GitFork,
  GitPullRequest,
  ScrollText,
  Shield,
  BarChart3,
  Settings,
  Code2,
  GitBranch,
  Users,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { getCurrentOrgName } from "@/lib/auth";

const navigation = [
  { name: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { name: "Repositories", href: "/dashboard/repositories", icon: GitFork },
  {
    name: "Pull Requests",
    href: "/dashboard/pull-requests",
    icon: GitPullRequest,
  },
  { name: "Policies", href: "/dashboard/policies", icon: ScrollText },
  { name: "Security", href: "/dashboard/security", icon: Shield },
  { name: "Analytics", href: "/dashboard/analytics", icon: BarChart3 },
  { name: "Settings", href: "/dashboard/settings", icon: Settings },
  { name: "Git Providers", href: "/dashboard/connect", icon: GitBranch },
];

export function Sidebar() {
  const pathname = usePathname();
  const [orgName, setOrgName] = useState<string | null>(null);

  useEffect(() => {
    setOrgName(getCurrentOrgName());
  }, []);

  return (
    <aside className="flex h-full w-64 flex-col border-r border-border bg-card">
      {/* Logo */}
      <div className="flex h-16 items-center gap-2 border-b border-border px-6">
        <Code2 className="h-6 w-6 text-primary" />
        <span className="text-lg font-bold">CodeBud</span>
      </div>

      {/* Current org */}
      {orgName && (
        <div className="border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary/10">
              <Users className="h-4 w-4 text-primary" />
            </div>
            <span className="truncate text-sm font-medium">{orgName}</span>
          </div>
        </div>
      )}

      {/* Navigation */}
      <nav className="flex-1 space-y-1 px-3 py-4">
        {navigation.map((item) => {
          const isActive =
            pathname === item.href ||
            (item.href !== "/dashboard" && pathname.startsWith(item.href));

          return (
            <Link
              key={item.name}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
              )}
            >
              <item.icon className="h-4 w-4" />
              {item.name}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="border-t border-border px-3 py-3">
        <p className="px-3 text-xs text-muted-foreground">
          CodeBud v0.1.0
        </p>
      </div>
    </aside>
  );
}
