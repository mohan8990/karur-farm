import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Ban, Maximize2, Minimize2, X } from "lucide-react";
import { api } from "@/lib/api";
import { useJobs } from "@/lib/context";
import { fmtDateTime } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { DataTable, EmptyState, JobLog, PageHeader, Q, RunJobButton, Section, StatusBadge } from "@/components/common";
import { cn } from "@/lib/utils";

const HEAVY_CONFIRM: Record<string, { title: string; body: React.ReactNode }> = {
  refresh: {
    title: "Run a quick refresh?",
    body: <p>Quick CEDA ingest (incremental; needs network) then rebuilds every model and report. The Data page has the full and re-model-only variants with request counts.</p>,
  },
  ingest: { title: "Run a quick CEDA ingest?", body: <p>Fetches only what is not cached (5 core districts, tier A/B crops, prices). The Data page shows the exact request count first.</p> },
  "dev-synth": {
    title: "Generate SYNTHETIC data?",
    body: <p>Writes fake prices and weather into data/parquet/synthetic/ and rebuilds the database. If real data exists, the database keeps using only the real data (build-db "auto").</p>,
  },
};

export async function cancelJob(id: string) {
  return api.post(`/api/jobs/${id}/cancel`);
}

/** Floating panel for the job being watched (bottom right, every page). */
export function JobPanel() {
  const { watching, setWatching } = useJobs();
  const [big, setBig] = React.useState(false);
  const q = useQuery({
    queryKey: ["job", watching],
    queryFn: () => api.get(`/api/jobs/${watching}?tail=0`),
    enabled: !!watching,
    refetchInterval: (qq) => (qq.state.data && !["queued", "running"].includes(qq.state.data.status) ? false : 1500),
  });
  if (!watching) return null;
  const j = q.data;
  const running = j && ["queued", "running"].includes(j.status);
  return (
    <Card className={cn("fixed bottom-[68px] right-3 z-40 w-[min(560px,calc(100vw-1.5rem))] p-3 shadow-xl md:bottom-4 md:right-4", big && "w-[min(900px,calc(100vw-2rem))]")}>
      <div className="mb-2 flex items-center gap-2">
        <span className="text-sm font-semibold">{j?.command ?? "job"}</span>
        {j && <StatusBadge status={j.status} />}
        <span className="truncate text-xs text-muted-foreground">{j?.started_at && `started ${fmtDateTime(j.started_at)}`}</span>
        <div className="ml-auto flex gap-1">
          {running && (
            <Button size="sm" variant="outline" onClick={() => cancelJob(watching)} title="Stop at the next safe point">
              <Ban /> Cancel
            </Button>
          )}
          <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => setBig(!big)} aria-label="Resize">
            {big ? <Minimize2 /> : <Maximize2 />}
          </Button>
          <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => setWatching(null)} aria-label="Hide (the job keeps running)">
            <X />
          </Button>
        </div>
      </div>
      <JobLog jobId={watching} onDone={() => q.refetch()} />
    </Card>
  );
}

export default function JobsPage() {
  const [sp] = useSearchParams();
  const [sel, setSel] = React.useState<string | null>(sp.get("job"));
  const q = useQuery({ queryKey: ["jobs"], queryFn: () => api.get("/api/jobs"), refetchInterval: 2000 });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Jobs"
        purpose="Every long command (ingest, refresh, backtest, forecast, optimiser ...) runs here in the background, one at a time, because they all read and write the same database and reports. Pick a job to see its full log live; Cancel stops it at the next safe point (an ingest finishes its in-flight requests and keeps its cache, so re-running resumes)."
      />
      <Q q={q}>
        {(d: any) => (
          <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-[1fr_1.2fr]">
            <Section title="Recent jobs" description="Kept in memory while the server runs; logs are also written to reports/jobs/<id>.log.">
              {d.jobs.length === 0 ? (
                <EmptyState title="No jobs yet in this session.">Start one below or from any page's buttons.</EmptyState>
              ) : (
                <DataTable
                  rows={d.jobs}
                  onRowClick={(r: any) => setSel(r.id)}
                  rowClassName={(r: any) => (r.id === (sel ?? d.jobs[0]?.id) ? "bg-accent/60" : undefined)}
                  cols={[
                    { key: "command", label: "command" },
                    { key: "status", label: "status", render: (r: any) => <StatusBadge status={r.status} /> },
                    { key: "started_at", label: "started (IST)", render: (r: any) => fmtDateTime(r.started_at) },
                    { key: "seconds", label: "seconds", align: "right", render: (r: any) => r.seconds?.toFixed(1) ?? "…" },
                    {
                      key: "x",
                      label: "",
                      render: (r: any) =>
                        ["queued", "running"].includes(r.status) ? (
                          <Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); cancelJob(r.id); }}>
                            <Ban /> Cancel
                          </Button>
                        ) : null,
                    },
                  ]}
                />
              )}
            </Section>
            <Section title="Log" description={sel ?? d.jobs[0]?.id ? `job ${sel ?? d.jobs[0]?.id}` : "select a job"}>
              {(sel ?? d.jobs[0]?.id) ? <JobLog jobId={(sel ?? d.jobs[0]?.id) as string} /> : <div className="text-sm text-muted-foreground">No job selected.</div>}
            </Section>
            <Section
              className="lg:col-span-2"
              title="Run a command with its defaults"
              description="The same commands as the `farm` CLI. Pages offer the options (profiles, constraints, methods); these buttons use the CLI defaults."
            >
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {Object.entries(d.commands as Record<string, string>).map(([cmd, desc]) => (
                  <div key={cmd} className="flex flex-col gap-2 rounded-lg border p-3">
                    <div className="font-mono text-sm font-semibold">{cmd}</div>
                    <div className="flex-1 text-xs text-muted-foreground">{desc}</div>
                    <div>
                      <RunJobButton
                        size="sm"
                        variant="outline"
                        command={cmd}
                        args={cmd === "ingest" ? { source: "ceda", profile: "quick" } : cmd === "refresh" ? { profile: "quick" } : {}}
                        label={`Run ${cmd}`}
                        confirm={HEAVY_CONFIRM[cmd]}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </Section>
          </div>
        )}
      </Q>
    </div>
  );
}
