import * as React from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  BookOpen, CalendarRange, CheckCircle2, CloudSun, Database, Grid3x3, Info, LineChart, ListChecks, Moon, MoreHorizontal, Settings,
  Sprout, Sun, Sunrise, TrendingUp, Wheat, X, XCircle,
} from "lucide-react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Button } from "@/components/ui/button";
import { JobsProvider, PrefsProvider, ToastProvider, usePrefs, useToast } from "@/lib/context";
import { JobPanel } from "@/pages/Jobs";
import { cn } from "@/lib/utils";
import { useStatus } from "@/lib/queries";
import { fmtDate } from "@/lib/format";
import TodayPage from "@/pages/Today";
import DataPage from "@/pages/Data";
import CropsPage from "@/pages/Crops";
import PricesPage from "@/pages/Prices";
import HarvestPage from "@/pages/Harvest";
import ForecastPage from "@/pages/Forecast";
import PlanPage from "@/pages/Plan";
import PlotsPage from "@/pages/Plots";
import WeatherPage from "@/pages/Weather";
import JobsPage from "@/pages/Jobs";
import SettingsPage from "@/pages/Settings";
import HelpPage from "@/pages/Help";

type NavItem = { to: string; label: string; icon: React.ComponentType<{ className?: string }> };
const GROUPS: { name: string; items: NavItem[] }[] = [
  {
    name: "Decide",
    items: [
      { to: "/", label: "Today", icon: Sunrise },
      { to: "/plan", label: "Plan", icon: CalendarRange },
      { to: "/harvest", label: "Harvest window", icon: Wheat },
    ],
  },
  {
    name: "Understand",
    items: [
      { to: "/prices", label: "Prices", icon: LineChart },
      { to: "/forecast", label: "Forecast", icon: TrendingUp },
      { to: "/weather", label: "Weather", icon: CloudSun },
      { to: "/crops", label: "Crops", icon: Sprout },
    ],
  },
  {
    name: "Maintain",
    items: [
      { to: "/data", label: "Data", icon: Database },
      { to: "/jobs", label: "Jobs", icon: ListChecks },
      { to: "/plots", label: "Plots", icon: Grid3x3 },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
  { name: "Help", items: [{ to: "/help", label: "Help and glossary", icon: BookOpen }] },
];
const TABS: NavItem[] = [
  { to: "/", label: "Today", icon: Sunrise },
  { to: "/plan", label: "Plan", icon: CalendarRange },
  { to: "/prices", label: "Prices", icon: LineChart },
];

function UnitSwitch() {
  const { unit, setUnit } = usePrefs();
  return (
    <div className="flex items-center rounded-md border border-input bg-card p-0.5 text-xs" role="radiogroup" aria-label="Price unit">
      {(["quintal", "kg"] as const).map((u) => (
        <button
          key={u}
          role="radio"
          aria-checked={unit === u}
          className={cn("rounded-[5px] px-2 py-1 font-medium", unit === u ? "bg-foreground text-background" : "text-muted-foreground hover:text-foreground")}
          onClick={() => setUnit(u)}
        >
          Rs/{u}
        </button>
      ))}
    </div>
  );
}

function ThemeButton() {
  const { dark, setDark } = usePrefs();
  return (
    <Button variant="ghost" size="icon" onClick={() => setDark(!dark)} aria-label={dark ? "Use light theme" : "Use dark theme"} title={dark ? "Light theme" : "Dark theme"}>
      {dark ? <Sun /> : <Moon />}
    </Button>
  );
}

function SourceChip() {
  const st = useStatus();
  const src = st.data?.data?.data_source;
  if (!src) return null;
  if (src === "synthetic" || src === "mixed")
    return (
      <span className="rounded bg-destructive px-2 py-0.5 text-xs font-bold tracking-wide text-destructive-foreground" title="Every number comes from generated test data, not mandi prices">
        SYNTHETIC<span className="hidden sm:inline"> DATA</span>
      </span>
    );
  if (src === "real") return <span className="text-xs text-muted-foreground">Real mandi prices to {fmtDate(st.data?.data?.latest_date)}</span>;
  return <span className="text-xs text-muted-foreground">No data yet</span>;
}

function TopBar() {
  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur md:px-6">
      <div className="flex items-center gap-2 md:hidden">
        <img src="/favicon.svg" className="h-6 w-6" alt="Karur farm" />
      </div>
      <SourceChip />
      <div className="ml-auto flex items-center gap-1.5">
        <UnitSwitch />
        <ThemeButton />
      </div>
    </header>
  );
}

function NavList({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-4 p-3" aria-label="Pages">
      {GROUPS.map((g) => (
        <div key={g.name}>
          {g.name !== "Help" && <div className="mb-1 px-3 text-xs font-semibold text-muted-foreground">{g.name}</div>}
          <div className="flex flex-col gap-0.5">
            {g.items.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cn(
                    "relative flex items-center gap-2.5 rounded-md px-3 py-1.5 text-[15px] transition-colors",
                    isActive
                      ? "bg-secondary font-semibold text-foreground before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-primary"
                      : "text-muted-foreground hover:bg-accent hover:text-foreground",
                  )
                }
              >
                <Icon className="h-4 w-4" />
                {label}
              </NavLink>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}

function Sidebar() {
  return (
    <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r bg-card md:flex">
      <div className="flex h-12 items-center gap-2.5 border-b px-4">
        <img src="/favicon.svg" className="h-7 w-7" alt="" />
        <div className="leading-tight">
          <div className="text-[15px] font-semibold">Karur farm</div>
          <div className="text-xs text-muted-foreground">30 plots · red soil and clay</div>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto">
        <NavList />
      </div>
      <div className="border-t px-4 py-3 text-xs leading-snug text-muted-foreground">
        10.6467 N, 77.8287 E, SW of Karur. Dates and times in IST.
      </div>
    </aside>
  );
}

/** Phone: bottom tab bar (Today / Plan / Prices / More); More opens every page, grouped. */
function BottomTabs() {
  const [more, setMore] = React.useState(false);
  const loc = useLocation();
  React.useEffect(() => setMore(false), [loc.pathname]);
  const inTabs = TABS.some((t) => (t.to === "/" ? loc.pathname === "/" : loc.pathname.startsWith(t.to)));
  return (
    <>
      <nav className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t bg-card/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden" aria-label="Main">
        {TABS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) => cn("flex flex-col items-center gap-0.5 py-2 text-xs", isActive ? "font-semibold text-primary" : "text-muted-foreground")}
          >
            <Icon className="h-5 w-5" />
            {label}
          </NavLink>
        ))}
        <button
          className={cn("flex flex-col items-center gap-0.5 py-2 text-xs", !inTabs || more ? "font-semibold text-primary" : "text-muted-foreground")}
          onClick={() => setMore(!more)}
          aria-expanded={more}
        >
          <MoreHorizontal className="h-5 w-5" />
          More
        </button>
      </nav>
      {more && (
        <div className="fixed inset-0 z-30 md:hidden" onClick={() => setMore(false)}>
          <div className="absolute inset-0 bg-foreground/30" />
          <div className="absolute inset-x-0 bottom-[56px] max-h-[75vh] overflow-y-auto rounded-t-xl border-t bg-card pb-2" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-4 pt-3">
              <span className="text-sm font-semibold">All pages</span>
              <Button variant="ghost" size="icon" onClick={() => setMore(false)} aria-label="Close">
                <X />
              </Button>
            </div>
            <NavList onNavigate={() => setMore(false)} />
          </div>
        </div>
      )}
    </>
  );
}

function Toaster() {
  const { toasts, dismiss } = useToast();
  return (
    <div className="pointer-events-none fixed bottom-[72px] left-1/2 z-50 flex w-[min(420px,calc(100vw-1.5rem))] -translate-x-1/2 flex-col gap-2 md:bottom-4 md:left-[calc(15rem+1rem)] md:translate-x-0" aria-live="polite">
      {toasts.map((t) => {
        const Icon = t.level === "ok" ? CheckCircle2 : t.level === "error" ? XCircle : Info;
        return (
          <div key={t.id} role="status" className="pointer-events-auto flex items-start gap-3 rounded-lg border bg-popover px-4 py-3 text-sm shadow-lg animate-in fade-in-0 slide-in-from-bottom-2">
            <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", t.level === "ok" ? "text-ok" : t.level === "error" ? "text-destructive" : "text-primary")} />
            <div className="flex-1">
              <div className="font-semibold">{t.title}</div>
              {t.body && <div className="mt-0.5 text-muted-foreground">{t.body}</div>}
            </div>
            <button className="text-muted-foreground hover:text-foreground" onClick={() => dismiss(t.id)} aria-label="Dismiss">
              <X className="h-4 w-4" />
            </button>
          </div>
        );
      })}
    </div>
  );
}

export default function App() {
  const loc = useLocation();
  React.useEffect(() => {
    if (!loc.hash) return window.scrollTo(0, 0);
    // sections load asynchronously: wait for the anchor (e.g. /data#last-refresh) to exist
    let n = 0;
    const t = setInterval(() => {
      const el = document.getElementById(decodeURIComponent(loc.hash.slice(1)));
      if (el || ++n > 30) {
        clearInterval(t);
        el?.scrollIntoView({ block: "start" });
      }
    }, 100);
    return () => clearInterval(t);
  }, [loc.pathname, loc.hash]);
  return (
    <PrefsProvider>
      <TooltipProvider>
        <ToastProvider>
          <JobsProvider>
            <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-card focus:px-3 focus:py-2">
              Skip to content
            </a>
            <Sidebar />
            <div className="md:pl-60">
              <TopBar />
              <main id="main" className="mx-auto max-w-[1360px] px-4 pb-28 pt-5 md:px-8 md:pb-16 md:pt-7">
                <Routes>
                  <Route path="/" element={<TodayPage />} />
                  <Route path="/dashboard" element={<Navigate to="/" replace />} />
                  <Route path="/data" element={<DataPage />} />
                  <Route path="/crops" element={<CropsPage />} />
                  <Route path="/prices" element={<PricesPage />} />
                  <Route path="/harvest" element={<HarvestPage />} />
                  <Route path="/forecast" element={<ForecastPage />} />
                  <Route path="/plan" element={<PlanPage />} />
                  <Route path="/plots" element={<PlotsPage />} />
                  <Route path="/weather" element={<WeatherPage />} />
                  <Route path="/jobs" element={<JobsPage />} />
                  <Route path="/settings" element={<SettingsPage />} />
                  <Route path="/help" element={<HelpPage />} />
                  <Route path="*" element={<div className="py-6">This page does not exist. Use the menu to pick another.</div>} />
                </Routes>
              </main>
            </div>
            <BottomTabs />
            <JobPanel />
            <Toaster />
          </JobsProvider>
        </ToastProvider>
      </TooltipProvider>
    </PrefsProvider>
  );
}
