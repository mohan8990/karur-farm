import * as React from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  BookOpen, CalendarRange, CloudSun, Database, Grid3x3, LayoutDashboard, LineChart, ListChecks, Menu, Moon, Settings,
  Sprout, Sun, TrendingUp, Wheat, X,
} from "lucide-react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Button } from "@/components/ui/button";
import { JobsProvider, PrefsProvider, usePrefs } from "@/lib/context";
import { JobPanel } from "@/pages/Jobs";
import { cn } from "@/lib/utils";
import { useStatus } from "@/lib/queries";
import Dashboard from "@/pages/Dashboard";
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

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/data", label: "Data", icon: Database },
  { to: "/crops", label: "Crops", icon: Sprout },
  { to: "/prices", label: "Prices", icon: LineChart },
  { to: "/harvest", label: "Harvest window", icon: Wheat },
  { to: "/forecast", label: "Forecast", icon: TrendingUp },
  { to: "/plan", label: "Plan", icon: CalendarRange },
  { to: "/plots", label: "Plots", icon: Grid3x3 },
  { to: "/weather", label: "Weather", icon: CloudSun },
  { to: "/jobs", label: "Jobs", icon: ListChecks },
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/help", label: "Help", icon: BookOpen },
];

function TopBar({ onMenu }: { onMenu: () => void }) {
  const { unit, setUnit, dark, setDark } = usePrefs();
  const st = useStatus();
  const src = st.data?.data?.data_source;
  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b bg-background/90 px-4 backdrop-blur">
      <Button variant="ghost" size="icon" className="md:hidden" onClick={onMenu} aria-label="Menu">
        <Menu />
      </Button>
      {src && (src === "synthetic" || src === "mixed") && (
        <span className="rounded bg-[var(--critical)] px-2 py-0.5 text-xs font-bold tracking-wide text-white">SYNTHETIC DATA</span>
      )}
      {src === "real" && <span className="text-xs text-muted-foreground">real data to {st.data?.data?.latest_date}</span>}
      <div className="ml-auto flex items-center gap-2">
        <div className="flex items-center rounded-md border p-0.5 text-xs" role="group" aria-label="Price unit">
          <span className="px-1.5 text-muted-foreground">Prices in</span>
          {(["quintal", "kg"] as const).map((u) => (
            <button key={u} className={cn("rounded px-2 py-1", unit === u ? "bg-secondary font-medium" : "text-muted-foreground")} onClick={() => setUnit(u)}>
              Rs/{u}
            </button>
          ))}
        </div>
        <Button variant="ghost" size="icon" onClick={() => setDark(!dark)} aria-label="Toggle dark mode">
          {dark ? <Sun /> : <Moon />}
        </Button>
      </div>
    </header>
  );
}

function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <aside className={cn("fixed inset-y-0 left-0 z-40 w-56 border-r bg-card transition-transform md:translate-x-0", open ? "translate-x-0" : "-translate-x-full")}>
      <div className="flex h-12 items-center gap-2 border-b px-4">
        <img src="/favicon.svg" className="h-6 w-6" alt="" />
        <div className="leading-tight">
          <div className="text-sm font-semibold">Karur farm</div>
          <div className="text-[10px] text-muted-foreground">crop & price planner</div>
        </div>
        <Button variant="ghost" size="icon" className="ml-auto md:hidden" onClick={onClose} aria-label="Close menu">
          <X />
        </Button>
      </div>
      <nav className="flex flex-col gap-0.5 p-2">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onClose}
            className={({ isActive }) =>
              cn("flex items-center gap-2.5 rounded-md px-3 py-2 text-sm transition-colors", isActive ? "bg-secondary font-medium text-foreground" : "text-muted-foreground hover:bg-accent hover:text-foreground")
            }
          >
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="absolute bottom-0 w-full border-t p-3 text-[11px] leading-snug text-muted-foreground">
        10.6467 N, 77.8287 E · SW of Karur. Dates in IST.
      </div>
    </aside>
  );
}

export default function App() {
  const [menu, setMenu] = React.useState(false);
  const loc = useLocation();
  React.useEffect(() => window.scrollTo(0, 0), [loc.pathname]);
  return (
    <PrefsProvider>
      <TooltipProvider>
        <JobsProvider>
          <Sidebar open={menu} onClose={() => setMenu(false)} />
          <div className="md:pl-56">
            <TopBar onMenu={() => setMenu(true)} />
            <main className="mx-auto max-w-[1400px] p-4 pb-24 md:p-6">
              <Routes>
                <Route path="/" element={<Dashboard />} />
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
                <Route path="*" element={<div className="p-6">Page not found.</div>} />
              </Routes>
            </main>
          </div>
          <JobPanel />
        </JobsProvider>
      </TooltipProvider>
    </PrefsProvider>
  );
}
