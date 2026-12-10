import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import type { PriceUnit } from "./format";

/* ---------------------------------------------------------------- price unit + theme */
type Prefs = { unit: PriceUnit; setUnit: (u: PriceUnit) => void; dark: boolean; setDark: (d: boolean) => void };
const PrefsCtx = React.createContext<Prefs>({ unit: "quintal", setUnit: () => {}, dark: false, setDark: () => {} });

export function PrefsProvider({ children }: { children: React.ReactNode }) {
  const [unit, setUnitS] = React.useState<PriceUnit>(() => (localStorage.getItem("unit") as PriceUnit) || "quintal");
  const [dark, setDarkS] = React.useState<boolean>(() => document.documentElement.classList.contains("dark"));
  const setUnit = (u: PriceUnit) => {
    localStorage.setItem("unit", u);
    setUnitS(u);
  };
  const setDark = (d: boolean) => {
    localStorage.setItem("theme", d ? "dark" : "light");
    document.documentElement.classList.toggle("dark", d);
    setDarkS(d);
  };
  return <PrefsCtx.Provider value={{ unit, setUnit, dark, setDark }}>{children}</PrefsCtx.Provider>;
}
export const usePrefs = () => React.useContext(PrefsCtx);

/* ---------------------------------------------------------------- toasts */
export type Toast = { id: number; title: string; body?: string; level?: "ok" | "error" | "info" };
type ToastCtxT = { toasts: Toast[]; toast: (t: Omit<Toast, "id">) => void; dismiss: (id: number) => void };
const ToastCtx = React.createContext<ToastCtxT>({ toasts: [], toast: () => {}, dismiss: () => {} });
let toastSeq = 0;
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = React.useState<Toast[]>([]);
  const dismiss = React.useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), []);
  const toast = React.useCallback(
    (t: Omit<Toast, "id">) => {
      const id = ++toastSeq;
      setToasts((x) => [...x.slice(-2), { ...t, id }]);
      setTimeout(() => dismiss(id), t.level === "error" ? 12000 : 6000);
    },
    [dismiss],
  );
  return <ToastCtx.Provider value={{ toasts, toast, dismiss }}>{children}</ToastCtx.Provider>;
}
export const useToast = () => React.useContext(ToastCtx);

/** Plain-language name of a job command, for toasts. */
export function jobName(command: string, args?: any): string {
  if (command === "refresh") return args?.skip_ingest ? "Re-model" : args?.profile === "full" ? "Full refresh" : "Update (quick refresh)";
  const names: Record<string, string> = {
    ingest: "Price ingest", "build-db": "Database rebuild", seasonality: "Seasonality", backtest: "Backtest",
    forecast: "Forecast", "harvest-dist": "Harvest distributions", simulate: "Optimiser", report: "Report", "dev-synth": "Synthetic data",
  };
  return names[command] ?? command;
}

/* ---------------------------------------------------------------- jobs */
export type JobSummary = {
  id: string;
  command: string;
  args: any;
  status: "queued" | "running" | "ok" | "error" | "cancelled";
  started_at?: string;
  finished_at?: string;
  seconds?: number;
  error?: string;
  result?: any;
  n_lines?: number;
};

type JobsCtxT = {
  /** start a job; resolves to the job or throws ApiError (409 = busy). */
  start: (command: string, args?: any) => Promise<JobSummary>;
  watching: string | null;
  setWatching: (id: string | null) => void;
  lastFinished: JobSummary | null;
};
const JobsCtx = React.createContext<JobsCtxT>(null as any);

export function JobsProvider({ children }: { children: React.ReactNode }) {
  const qc = useQueryClient();
  const { toast } = useToast();
  const [watching, setWatching] = React.useState<string | null>(null);
  const [lastFinished, setLastFinished] = React.useState<JobSummary | null>(null);

  // poll the running job id so the floating panel also appears for jobs started elsewhere
  React.useEffect(() => {
    let stop = false;
    let prevRunning: string | null = null;
    const tick = async () => {
      try {
        const j = await api.get("/api/jobs");
        if (stop) return;
        if (j.running && j.running !== prevRunning) setWatching(j.running);
        if (!j.running && prevRunning) {
          const done = await api.get(`/api/jobs/${prevRunning}?tail=0`);
          setLastFinished(done);
          const nm = jobName(done.command, done.args);
          if (done.status === "ok") toast({ level: "ok", title: `${nm} finished`, body: done.seconds ? `in ${Math.round(done.seconds)} s. Every page now shows the new results.` : undefined });
          else if (done.status === "cancelled") toast({ level: "info", title: `${nm} cancelled`, body: "The cache stays consistent; run it again to resume." });
          else toast({ level: "error", title: `${nm} failed`, body: done.error ?? "Open Jobs for the log." });
          qc.invalidateQueries();
        }
        prevRunning = j.running;
      } catch {
        /* server restarting: try again */
      }
      if (!stop) setTimeout(tick, 2000);
    };
    tick();
    return () => {
      stop = true;
    };
  }, [qc, toast]);

  const start = async (command: string, args: any = {}) => {
    const j = await api.post("/api/jobs", { command, args });
    setWatching(j.id);
    toast({ level: "info", title: `${jobName(command, args)} started`, body: "It runs in the background; you can keep using the app." });
    qc.invalidateQueries({ queryKey: ["jobs"] });
    return j as JobSummary;
  };
  return <JobsCtx.Provider value={{ start, watching, setWatching, lastFinished }}>{children}</JobsCtx.Provider>;
}
export const useJobs = () => React.useContext(JobsCtx);
export { ApiError };
