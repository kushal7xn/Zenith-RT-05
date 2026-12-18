"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Store, ShieldAlert, ListChecks, UserCheck, Users,
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  TrendingUp,
  UserRound,
  X,
} from "lucide-react";
import { useTheme } from "@/components/theme-provider";
import { getBrowserSession, signOut as signOutSession, PROFILE_CHANGED_EVENT, readProfile } from "@/lib/auth";
import { dashboardCache } from "@/lib/api/read-cache";
import { apiFetch } from "@/lib/api/client";

const navigation = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard },
  { label: "Store Intelligence", href: "/dashboard/stores", icon: Store },
  { label: "Critical Issues", href: "/dashboard/critical-issues", icon: ShieldAlert },
  { label: "Analytics", href: "/dashboard/analytics", icon: BarChart3 },
  { label: "Top 5 Issues", href: "/dashboard/top-issues", icon: AlertTriangle },
  { label: "Emerging Issues", href: "/dashboard/emerging-issues", icon: TrendingUp },
  { label: "Feedback Explorer", href: "/dashboard/feedback", icon: ClipboardList },
  { label: "Reports & Evidence", href: "/dashboard/reports", icon: FileText },
  { label: "Verification", href: "/dashboard/verification", icon: ShieldAlert },
  { label: "Team Approvals", href: "/dashboard/team", icon: Users },
  { label: "Manager Approvals", href: "/owner", icon: UserCheck },
  { label: "Action Center", href: "/dashboard/actions", icon: ListChecks },
  { label: "Profile", href: "/dashboard/profile", icon: UserRound },
];

const pageNames = Object.fromEntries(navigation.map(({href,label})=>[href,label]));

// Start independent queries together, including on keyboard navigation.
const resources:Record<string,string[]> = {
  "/dashboard":["overview","breakdown","feedback?actionable=1&limit=1","feedback?severity=critical&limit=3"],
  "/dashboard/analytics":["overview","breakdown"],
  "/dashboard/stores":["stores","breakdown","emerging"],
  "/dashboard/emerging-issues":["emerging","breakdown"],
  "/dashboard/top-issues":["breakdown"],
  "/dashboard/reports":["breakdown","emerging"],
  "/dashboard/actions":["actions"],
  "/dashboard/feedback":["stores","taxonomy","weeks","feedback?limit=20"],
  "/dashboard/critical-issues":["feedback?severity=critical&limit=20"],
};
function preload(href:string){
  for(const path of resources[href]??[]) void apiFetch("/api/v1/"+path).catch(()=>{});
}

function StorePulseMark() {
  return (
    <Link href="/" aria-label="StorePulse home" className="flex items-center gap-gutter-sm overflow-hidden rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-light-primary text-light-on-primary shadow-md shadow-electric-blue/25 dark:bg-dark-primary dark:text-dark-on-primary">
        <Activity size={19} />
      </span>
      <span className="font-headline text-title-lg tracking-tight text-light-on-surface dark:text-dark-on-surface">StorePulse</span>
    </Link>
  );
}

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [authorized, setAuthorized] = useState<boolean | null>(null);
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [signOutOpen, setSignOutOpen] = useState(false);
  const [profile, setProfile] = useState(() => readProfile());

  useEffect(() => {
    let active = true;
    getBrowserSession().then(async ({ session }) => {
      if (!active) return;
      setAuthorized(Boolean(session));
      if (!session) {
        router.replace("/login");
        return;
      }
      try {
        const profileResponse = await apiFetch<{
          full_name: string | null;
          email: string | null;
          role: string;
        }>("/api/v1/profile");
        if (active) {
          setProfile({
            name: profileResponse.full_name ?? "",
            email: profileResponse.email ?? "",
            role: profileResponse.role,
          });
        }
      } catch {
        // Preserve the shell when the profile service is temporarily unavailable.
      }
    }).catch(() => {
      if (!active) return;
      setAuthorized(false);
      router.replace("/login");
    });
    return () => {
      active = false;
    };
  }, [router]);

  useEffect(() => {
    const updateProfile = () => setProfile(readProfile());
    window.addEventListener(PROFILE_CHANGED_EVENT, updateProfile);
    return () => window.removeEventListener(PROFILE_CHANGED_EVENT, updateProfile);
  }, []);

  useEffect(()=>{
    if (authorized) preload(pathname);
  },[authorized,pathname]);

  const displayName = profile.name || profile.email || "Account";
  const initials = profile.name.trim().split(/\s+/).map((part) => part[0]).join("").slice(0, 2).toUpperCase() || "SP";

  async function signOut() {
    dashboardCache.reset();
    await signOutSession();
    window.location.replace(profile.role === "admin" ? "/login/owner" : "/login");
  }

  if (!authorized) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-light-surface font-body text-body-md text-light-on-surface-variant dark:bg-dark-surface dark:text-dark-on-surface-variant" role="status">
        <span className="mr-3 inline-block h-5 w-5 animate-spin rounded-full border-2 border-light-outline border-t-light-primary dark:border-dark-outline dark:border-t-cyan" />
        Checking your session…
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-light-surface text-light-on-surface dark:bg-dark-surface dark:text-dark-on-surface">
      {mobileOpen && <button className="fixed inset-0 z-40 bg-primary-navy/55 lg:hidden" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}

      <aside className={`fixed inset-y-0 left-0 z-50 flex h-screen overflow-y-auto shrink-0 flex-col justify-between border-r border-light-outline bg-light-surface-container transition-[width,transform] dark:border-dark-outline dark:bg-dark-surface-container-low lg:sticky lg:top-0 lg:z-30 lg:translate-x-0 ${collapsed ? "w-[76px]" : "w-[260px]"} ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}>
        <div className="flex flex-col gap-gutter-lg p-gutter-md">
          <div className="flex items-center justify-between gap-gutter-sm px-2 pt-1">
            {!collapsed && <StorePulseMark />}
            {collapsed && <Link href="/" aria-label="StorePulse home" className="flex h-9 w-9 items-center justify-center rounded-full bg-light-primary text-light-on-primary dark:bg-dark-primary dark:text-dark-on-primary"><Activity size={19} /></Link>}
            <button type="button" onClick={() => setCollapsed((value) => !value)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-full border border-light-outline text-light-on-surface-variant hover:text-light-primary dark:border-dark-outline dark:text-dark-on-surface-variant dark:hover:text-cyan lg:flex">
              {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
            </button>
            <button type="button" onClick={() => setMobileOpen(false)} aria-label="Close navigation" className="flex h-8 w-8 items-center justify-center rounded-full border border-light-outline text-light-on-surface-variant dark:border-dark-outline dark:text-dark-on-surface-variant lg:hidden"><X size={17} /></button>
          </div>

          {!collapsed && <p className="px-3 font-mono text-mono-sm uppercase tracking-wider text-light-on-surface-variant dark:text-dark-on-surface-variant">Workspace</p>}
          <nav aria-label="Dashboard navigation" className="flex flex-col gap-1">
            {navigation.filter(item => {
              if (item.href === "/owner") return profile.role === "admin";
              if (item.href === "/dashboard/team" || item.href === "/dashboard/verification") return profile.role === "manager";
              return true;
            }).map(({ label, href, icon: Icon }) => {
              const active = href === "/dashboard" ? pathname === href : pathname.startsWith(href);
              return (
                <Link
                  key={href}
                  onMouseEnter={()=>preload(href)} onFocus={()=>preload(href)}
                  href={href}
                  onClick={() => setMobileOpen(false)}
                  aria-current={active ? "page" : undefined}
                  title={collapsed ? label : undefined}
                  className={`flex items-center gap-gutter-md rounded-md border px-3 py-2.5 font-body text-label-lg transition-colors ${active ? "border-electric-blue/30 bg-light-primary-container text-light-on-primary-container dark:bg-dark-primary-container dark:text-dark-on-primary-container" : "border-transparent text-light-on-surface-variant hover:bg-light-surface-container-low hover:text-light-on-surface dark:text-dark-on-surface-variant dark:hover:bg-dark-surface-container dark:hover:text-dark-on-surface"} ${collapsed ? "justify-center" : ""}`}
                >
                  <Icon size={19} strokeWidth={1.9} className={`shrink-0 ${active ? "text-light-primary dark:text-cyan" : ""}`} />
                  {!collapsed && <span className="whitespace-nowrap">{label}</span>}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex flex-col gap-gutter-sm p-gutter-md">
          {!collapsed && (
            <div className="flex items-center gap-gutter-sm rounded-md border border-light-outline/70 bg-light-surface-container-low p-3 dark:border-dark-outline/70 dark:bg-dark-surface-container">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-light-surface-container-high text-light-on-surface-variant dark:bg-dark-surface-container-high dark:text-dark-on-surface-variant"><Activity size={16} /></span>
              <div className="min-w-0">              <strong className="block font-body text-label-sm">Data source</strong><span className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">FastAPI + Supabase</span></div>
            </div>
          )}
          <button type="button" onClick={() => setSignOutOpen(true)} title={collapsed ? "Sign out" : undefined} className={`flex items-center gap-gutter-md rounded-md px-3 py-2.5 font-body text-label-lg text-light-on-surface-variant hover:bg-critical/10 hover:text-critical dark:text-dark-on-surface-variant ${collapsed ? "justify-center" : ""}`}>
            <LogOut size={18} /><span className={collapsed ? "sr-only" : ""}>Sign Out</span>
          </button>
          <button type="button" onClick={() => setCollapsed((value) => !value)} className={`flex items-center gap-gutter-sm rounded-md px-3 py-2 font-body text-label-sm text-light-on-surface-variant hover:bg-light-surface-container-low dark:text-dark-on-surface-variant dark:hover:bg-dark-surface-container ${collapsed ? "justify-center" : ""}`} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {collapsed ? <ChevronRight size={16} /> : <><ChevronLeft size={16} /><span>Collapse menu</span></>}
          </button>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex min-h-[72px] items-center justify-between gap-gutter-md border-b border-light-outline bg-light-surface/90 px-gutter-md backdrop-blur-xl dark:border-dark-outline dark:bg-dark-surface/90 md:px-gutter-xl">
          <div className="flex min-w-0 items-center gap-gutter-md">
            <button type="button" onClick={() => setMobileOpen(true)} aria-label="Open navigation" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-light-outline dark:border-dark-outline lg:hidden"><Menu size={19} /></button>
            <div className="hidden sm:block"><StorePulseMark /></div>
            <span className="hidden h-7 border-l border-light-outline dark:border-dark-outline sm:block" />
            <h1 className="truncate font-headline text-title-lg">{pageNames[pathname] ?? "Overview"}</h1>
          </div>
          <div className="flex shrink-0 items-center gap-gutter-sm">
            <form role="search" className="hidden items-center gap-gutter-sm rounded-full border border-light-outline bg-light-surface-container-low px-3 py-2 dark:border-dark-outline dark:bg-dark-surface-container-low md:flex">
              <Search size={16} className="text-light-on-surface-variant dark:text-dark-on-surface-variant" />
              <input aria-label="Search feedback" placeholder="Search feedback" maxLength={200}
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  event.preventDefault();
                  const term = event.currentTarget.value.trim();
                  router.push(term ? `/dashboard/feedback?search=${encodeURIComponent(term)}` : "/dashboard/feedback");
                }} className="w-36 bg-transparent font-body text-label-sm text-light-on-surface outline-none placeholder:text-light-on-surface-variant/70 disabled:cursor-not-allowed disabled:opacity-70 dark:text-dark-on-surface dark:placeholder:text-dark-on-surface-variant/70 lg:w-48" />
            </form>

            <button type="button" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} className="flex h-10 w-10 items-center justify-center rounded-full border border-light-outline bg-light-surface-container-low hover:border-cyan dark:border-dark-outline dark:bg-dark-surface-container-high">
              {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            </button>

            <div className="relative">
              <button type="button" aria-label="Notifications" aria-expanded={notificationsOpen} onClick={() => { setNotificationsOpen((value) => !value); setUserMenuOpen(false); }} className="relative flex h-10 w-10 items-center justify-center rounded-full border border-light-outline bg-light-surface-container-low dark:border-dark-outline dark:bg-dark-surface-container-high">
                <Bell size={18} />
              </button>
              {notificationsOpen && <div className="absolute right-0 top-12 z-30 w-72 rounded-lg border border-light-outline bg-light-surface-container p-gutter-md shadow-xl dark:border-dark-outline dark:bg-dark-surface-container">
                <strong className="font-headline text-title-md">Notifications</strong>
                <p className="mt-2 font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">Review flagged incidents and escalations in the live queue.</p>
                <Link href="/dashboard/top-issues" onClick={() => setNotificationsOpen(false)} className="mt-3 flex items-center gap-2 rounded-md p-2 font-body text-label-sm hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"><AlertTriangle size={15} className="text-critical" />View prioritized issues</Link>
              </div>}
            </div>

            <div className="relative">
              <button type="button" aria-expanded={userMenuOpen} onClick={() => { setUserMenuOpen((value) => !value); setNotificationsOpen(false); }} className="flex items-center gap-gutter-sm rounded-full border border-light-outline bg-light-surface-container-low py-1 pl-1 pr-2 dark:border-dark-outline dark:bg-dark-surface-container-high">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-light-primary-container font-mono text-mono-sm text-light-primary dark:bg-dark-primary-container dark:text-cyan">{initials}</span>
                <span className="hidden max-w-28 truncate font-body text-label-sm sm:inline">{displayName}</span><ChevronDown size={14} />
              </button>
              {userMenuOpen && <div className="absolute right-0 top-12 z-30 w-56 rounded-lg border border-light-outline bg-light-surface-container p-2 shadow-xl dark:border-dark-outline dark:bg-dark-surface-container">
                <div className="border-b border-light-outline px-2 pb-2 dark:border-dark-outline"><strong className="block truncate font-body text-label-lg">{displayName}</strong><small className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">{profile.role === "admin" ? "Company Owner" : profile.role || "Workspace account"}</small></div>
                <Link href="/dashboard/profile" onClick={() => setUserMenuOpen(false)} className="mt-1 flex items-center gap-2 rounded-md p-2 font-body text-label-sm hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container-high"><Settings size={15} />Profile settings</Link>
                <button type="button" onClick={() => { setUserMenuOpen(false); setSignOutOpen(true); }} className="flex w-full items-center gap-2 rounded-md p-2 text-left font-body text-label-sm text-critical hover:bg-critical/10"><LogOut size={15} />Sign out</button>
              </div>}
            </div>
          </div>
        </header>
        <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-gutter-xl p-gutter-md md:p-gutter-xl">{children}</div>
      </div>

      {signOutOpen && <div className="fixed inset-0 z-[70] flex items-center justify-center bg-primary-navy/60 p-gutter-md" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSignOutOpen(false); }}>
        <section className="w-full max-w-sm rounded-lg border border-light-outline bg-light-surface-container p-gutter-lg shadow-2xl dark:border-dark-outline dark:bg-dark-surface-container" role="dialog" aria-modal="true" aria-labelledby="signout-title">
          <div className="mb-gutter-md flex h-10 w-10 items-center justify-center rounded-full bg-critical/10 text-critical"><LogOut size={19} /></div>
          <h2 id="signout-title" className="font-headline text-title-lg">Sign out of StorePulse?</h2>
          <p className="mt-2 font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">Your local demo session will be cleared and you’ll return to the home page.</p>
          <div className="mt-gutter-lg flex justify-end gap-gutter-sm">
            <button type="button" onClick={() => setSignOutOpen(false)} className="rounded-full border border-light-outline px-gutter-md py-2 font-body text-label-lg dark:border-dark-outline">Stay here</button>
            <button type="button" onClick={signOut} className="rounded-full bg-critical px-gutter-md py-2 font-body text-label-lg text-white">Sign out</button>
          </div>
        </section>
      </div>}
    </div>
  );
}

