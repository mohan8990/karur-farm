import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Upload } from "lucide-react";
import { api, qs } from "@/lib/api";
import { useJobs } from "@/lib/context";
import { useStatus } from "@/lib/queries";
import { bytes, fmtDate, num } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Banner, DataTable, EmptyState, Field, HowToRead, Loading, PageHeader, Q, RunJobButton, Section } from "@/components/common";
import { DataBanner, LastRefresh } from "@/components/refresh";
import { cancelJob } from "./Jobs";

function CoverageMatrix({ cov }: { cov: any }) {
  const [filter, setFilter] = React.useState("");
  const districts: string[] = React.useMemo(() => Array.from(new Set<string>(cov.rows.map((r: any) => r.district))).sort(), [cov]);
  const byC: Record<string, Record<string, any>> = {};
  cov.rows.forEach((r: any) => ((byC[r.commodity] ??= {})[r.district] = r));
  const comms = Object.keys(byC)
    .sort()
    .filter((c) => !filter || c.includes(filter.toLowerCase()) || (cov.crops_by_commodity[c] || []).join(" ").includes(filter.toLowerCase()));
  const maxRows = Math.max(1, ...cov.rows.map((r: any) => r.rows));
  return (
    <div className="space-y-2">
      <Input className="max-w-xs" placeholder="Filter commodity or crop..." value={filter} onChange={(e) => setFilter(e.target.value)} />
      <div className="max-h-[520px] overflow-auto rounded-md border">
        <table className="tabular w-full text-xs">
          <thead className="sticky top-0 z-10 bg-card">
            <tr>
              <th className="sticky left-0 bg-card p-2 text-left font-medium text-muted-foreground">commodity (crops)</th>
              {districts.map((d) => (
                <th key={d} className="whitespace-nowrap p-2 text-left font-medium text-muted-foreground">{d}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {comms.map((c) => (
              <tr key={c} className="border-t">
                <td className="sticky left-0 bg-card p-2 font-medium">
                  {c}
                  <div className="text-[10px] font-normal text-muted-foreground">{(cov.crops_by_commodity[c] || []).join(", ")}</div>
                </td>
                {districts.map((d) => {
                  const r = byC[c][d];
                  if (!r) return <td key={d} className="p-2 text-muted-foreground">–</td>;
                  const a = 0.08 + 0.5 * (r.rows / maxRows);
                  return (
                    <td key={d} className="whitespace-nowrap p-2" style={{ background: `color-mix(in srgb, hsl(var(--primary)) ${Math.round(a * 100)}%, transparent)` }} title={`${r.markets} market(s); sources ${r.sources}; arrivals on ${r.arrivals_rows} rows`}>
                      <div>{r.first?.slice(0, 7)} → {r.last?.slice(0, 7)}</div>
                      <div className="text-[10px] text-muted-foreground">{num(r.rows)} rows</div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted-foreground">Cell = first → last month with a price, and the number of daily rows; darker = more rows. Hover a cell for markets, sources and arrivals.</p>
    </div>
  );
}

function IngestControls() {
  const { start, watching } = useJobs();
  const [profile, setProfile] = React.useState<"quick" | "full">("quick");
  const [workers, setWorkers] = React.useState(4);
  const [rate, setRate] = React.useState(6);
  const [full, setFull] = React.useState(false);
  const [weather, setWeather] = React.useState(true);
  const [rebuild, setRebuild] = React.useState(true);
  const [err, setErr] = React.useState<string | null>(null);
  const plan = useQuery({
    queryKey: ["ingest-plan", profile, workers, rate, full],
    queryFn: () => api.get(`/api/ingest/plan${qs({ profile, workers, rate, full_refetch: full })}`),
  });
  const running = useQuery({ queryKey: ["jobs"], queryFn: () => api.get("/api/jobs"), refetchInterval: 2000 });
  const runningId = running.data?.running as string | null;
  const go = async (source: "ceda" | "weather") => {
    setErr(null);
    try {
      await start("ingest", { source, profile, workers, rate, full_refetch: full, weather_ingest: weather, rebuild });
    } catch (e: any) {
      setErr(e.status === 409 ? `Another job is running (${e.body?.running_command}). Wait for it or cancel it.` : e.message);
    }
  };
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Profile" help="Quick = 5 core districts (Karur, Dindigul, Tiruppur, Tiruchirappalli, Coimbatore), tier A/B crops, prices only, plus the monthly state history. Full = all 13 districts, arrivals and extra series (~17,500 requests the first time).">
          <NativeSelect value={profile} onChange={(e) => setProfile(e.target.value as any)}>
            <option value="quick">quick</option>
            <option value="full">full</option>
          </NativeSelect>
        </Field>
        <Field label="Workers" help="Parallel requests in flight. More workers only hide network latency; they cannot exceed the rate limit.">
          <Input type="number" min={1} max={16} value={workers} onChange={(e) => setWorkers(Math.max(1, Math.min(16, +e.target.value || 1)))} />
        </Field>
        <Field
          label="Rate (requests/second)"
          help="Hard ceiling on what CEDA sees, shared by all workers. CEDA is a free academic service run by Ashoka University: going easy keeps it available and avoids being blocked (HTTP 429). If you see 429 or 5xx errors, lower it to 2."
        >
          <Input type="number" min={0.5} max={20} step={0.5} value={rate} onChange={(e) => setRate(Math.max(0.5, Math.min(20, +e.target.value || 1)))} />
        </Field>
        <div className="flex flex-col gap-2 pt-5 text-sm">
          <label className="flex items-center gap-2">
            <Checkbox checked={full} onCheckedChange={(v) => setFull(!!v)} /> Ignore cache (refetch everything)
          </label>
          <label className="flex items-center gap-2">
            <Checkbox checked={weather} onCheckedChange={(v) => setWeather(!!v)} /> Also weather history
          </label>
          <label className="flex items-center gap-2">
            <Checkbox checked={rebuild} onCheckedChange={(v) => setRebuild(!!v)} /> Rebuild database after
          </label>
        </div>
      </div>
      <div className="rounded-md bg-muted/50 p-3 text-sm">
        {plan.isLoading ? (
          <Loading what="Dry run" />
        ) : plan.error ? (
          <span className="text-destructive">{(plan.error as Error).message}</span>
        ) : (
          <>
            Dry run (no network): <b>{num(plan.data.to_fetch)}</b> of {num(plan.data.requests)} requests need fetching; ETA <b>~{plan.data.eta_minutes} min</b> (a serial
            run would take ~{plan.data.eta_minutes_serial} min) to <span className="font-mono text-xs">{plan.data.base_url}</span>. Weather: {plan.data.weather?.to_fetch ?? "?"} of{" "}
            {plan.data.weather?.requests ?? "?"} Open-Meteo chunks.
          </>
        )}
      </div>
      {err && <Banner level="warn">{err}</Banner>}
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => go("ceda")} disabled={!!runningId}>
          Start CEDA ingest
        </Button>
        <Button variant="outline" onClick={() => go("weather")} disabled={!!runningId}>
          Weather history only
        </Button>
        {runningId && (
          <Button variant="destructive" onClick={() => cancelJob(runningId)}>
            <Ban /> Cancel running job
          </Button>
        )}
      </div>
      {runningId && !watching && <p className="text-xs text-muted-foreground">A job is running; its log is on the Jobs page.</p>}
    </div>
  );
}

function UploadBox() {
  const qc = useQueryClient();
  const { setWatching } = useJobs();
  const [file, setFile] = React.useState<File | null>(null);
  const [state, setState] = React.useState("TN");
  const [format, setFormat] = React.useState("auto");
  const [unit, setUnit] = React.useState("tonnes");
  const [rebuild, setRebuild] = React.useState(true);
  const [busy, setBusy] = React.useState(false);
  const [res, setRes] = React.useState<any>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const uploads = useQuery({ queryKey: ["uploads"], queryFn: () => api.get("/api/uploads") });
  const send = async () => {
    if (!file) return;
    setBusy(true);
    setErr(null);
    setRes(null);
    const f = new FormData();
    f.append("file", file);
    f.append("state", state);
    f.append("format", format);
    f.append("arrivals_unit", unit);
    f.append("rebuild", String(rebuild));
    try {
      const r = await api.upload("/api/upload-csv", f);
      setRes(r);
      if (r.build_job) setWatching(r.build_job);
      qc.invalidateQueries({ queryKey: ["uploads"] });
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2" id="upload">
      <div className="space-y-2 text-sm leading-relaxed">
        <p className="font-medium">How to export from Agmarknet 2.0</p>
        <ol className="list-decimal space-y-1 pl-5 text-muted-foreground">
          <li>Open agmarknet.gov.in → <b>Reports</b> → the <b>price and arrivals</b> report ("Commodity-wise, Market-wise daily").</li>
          <li>Pick the commodity, State = Tamil Nadu, the district (or all), and a date range covering the months CEDA does not have yet (from the latest date shown on Today to today).</li>
          <li>Solve the image <b>captcha</b> (this app never tries to bypass it) and submit.</li>
          <li>Export to CSV or Excel. The <b>.xls</b> export is often an HTML table in disguise - that is fine, upload it as is.</li>
          <li>Keep the <b>Variety</b> column: for onion it separates small (sambar) onion from big onion, which CEDA cannot.</li>
          <li>Upload here with State = TN (the export has no State column). Per-market rows from exports replace CEDA's district averages for the same day.</li>
        </ol>
      </div>
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <Field label="File (.csv / .xls / .xlsx)" className="col-span-2" help="Saved to data/raw/agmarknet/uploads/, then imported exactly like `farm ingest --from-csv <file>`.">
            <Input type="file" accept=".csv,.xls,.xlsx,.html,.htm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <Field label="State" help="Stamped on rows that lack a State column (Agmarknet exports never have one).">
            <Input value={state} onChange={(e) => setState(e.target.value.toUpperCase())} />
          </Field>
          <Field label="Format" help="auto detects Agmarknet exports vs CEDA extracts from the column names.">
            <NativeSelect value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="auto">auto</option>
              <option value="agmarknet">agmarknet</option>
              <option value="ceda">ceda</option>
            </NativeSelect>
          </Field>
          <Field label="Arrivals unit" help="Agmarknet reports arrivals in tonnes; some extracts use quintals (divided by 10 on import).">
            <NativeSelect value={unit} onChange={(e) => setUnit(e.target.value)}>
              <option value="tonnes">tonnes</option>
              <option value="quintals">quintals</option>
            </NativeSelect>
          </Field>
          <label className="flex items-center gap-2 pt-6 text-sm">
            <Checkbox checked={rebuild} onCheckedChange={(v) => setRebuild(!!v)} /> Rebuild database after
          </label>
        </div>
        <Button onClick={send} disabled={!file || busy}>
          <Upload /> {busy ? "Importing..." : "Upload and import"}
        </Button>
        {err && <Banner level="warn">{err}</Banner>}
        {res && (
          <Banner level={res.unmapped?.length ? "warn" : "ok"} title={`Imported ${num(res.rows)} rows`}>
            {fmtDate(res.first)} to {fmtDate(res.last)}; commodities {res.commodities.join(", ") || "none"}; {res.markets} markets.
            {res.unmapped?.length > 0 && <div>Not used by any crop (check config/agmarknet_ids.yaml labels): {res.unmapped.join(", ")}</div>}
            {res.varieties?.length > 0 && <div>Varieties: {res.varieties.join(", ")}</div>}
            {res.build_job && <div>Rebuilding the database (job {res.build_job}).</div>}
            {res.build_busy && <div>Another job is running, so the database was not rebuilt; run build-db when it finishes.</div>}
          </Banner>
        )}
        <Q q={uploads}>
          {(u: any) =>
            u.uploads.length ? (
              <DataTable
                rows={u.uploads}
                cols={[
                  { key: "file", label: "imported file" },
                  { key: "rows", label: "rows", align: "right" },
                  { key: "first", label: "from", render: (r: any) => fmtDate(r.first) },
                  { key: "last", label: "to", render: (r: any) => fmtDate(r.last) },
                  { key: "commodities", label: "commodities" },
                ]}
              />
            ) : (
              <p className="text-xs text-muted-foreground">No uploads yet.</p>
            )
          }
        </Q>
      </div>
    </div>
  );
}

export default function DataPage() {
  const st = useStatus();
  const cov = useQuery({ queryKey: ["coverage"], queryFn: () => api.get("/api/coverage") });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Data"
        purpose="What prices are in the database, where they came from and how far they reach; how to fetch more (CEDA mirror, politely), how to fill the most recent months by hand from Agmarknet 2.0 exports, and how the last refresh went. Every model downstream is only as current as this page."
      />
      <Q q={st}>{(s: any) => <DataBanner s={s} />}</Q>
      <HowToRead title="Why the archive lags about 13 months" defaultOpen={false}>
        <p>
          The CEDA mirror (Ashoka University) republishes the government's Agmarknet data with an open API, but it is updated in batches: on 9 Dec 2026 its newest date was 30 Oct 2025. Agmarknet 2.0 itself
          has the recent months but puts every report behind an image captcha, so this app will not scrape it. The fix is manual: export the missing months (instructions below) and upload them. The forecast page
          shows what the lag costs: with a 13-month-old origin, every planting month from today is beyond the 9 months the models were tested on, so the plan uses history alone.
        </p>
      </HowToRead>
      <Section title="Coverage: commodity × district" help="Each cell: first and last month with a price and the number of daily rows in data/karur.duckdb.">
        <Q q={cov}>
          {(c: any) =>
            c.rows.length ? (
              <CoverageMatrix cov={c} />
            ) : (
              <EmptyState title="The database is empty." action={{ command: "dev-synth", label: "Generate synthetic data" }}>
                Generate synthetic data to try everything offline, or start a CEDA ingest below.
              </EmptyState>
            )
          }
        </Q>
      </Section>
      <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
        <Section title="Sources" help="Rows per source in the database. synthetic = fake dev data; ceda = the CEDA mirror; agmarknet_export = your uploads. build-db (auto) drops synthetic rows once any real data exists.">
          <Q q={cov}>
            {(c: any) => (
              <>
                <DataTable
                  rows={c.by_source}
                  cols={[
                    { key: "source", label: "source", render: (r: any) => <span className={r.source === "synthetic" ? "font-semibold text-destructive" : ""}>{r.source}</span> },
                    { key: "rows", label: "rows", align: "right" },
                    { key: "first", label: "from", render: (r: any) => fmtDate(r.first) },
                    { key: "last", label: "to", render: (r: any) => fmtDate(r.last) },
                    { key: "commodities", label: "commodities", align: "right" },
                    { key: "districts", label: "districts", align: "right" },
                  ]}
                />
                {c.monthly.length > 0 && <p className="mt-2 text-xs text-muted-foreground">Plus {c.monthly.length} state-level monthly series (long history).</p>}
                <div className="mt-3">
                  <RunJobButton size="sm" variant="outline" command="build-db" label="Rebuild database" />
                </div>
              </>
            )}
          </Q>
        </Section>
        <Section title="Caches and files on disk" help="Raw caches make re-runs cheap and resumable; deleting them forces a refetch.">
          <Q q={st}>
            {(s: any) => (
              <>
                <DataTable
                  rows={s.caches}
                  cols={[
                    { key: "label", label: "what", render: (r: any) => <span title={r.what}>{r.label}</span> },
                    { key: "path", label: "path", render: (r: any) => <span className="font-mono text-[11px]">{r.path}</span> },
                    { key: "files", label: "files", align: "right" },
                    { key: "bytes", label: "size", align: "right", render: (r: any) => bytes(r.bytes) },
                  ]}
                />
                {s.last_ingest && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    Last CEDA ingest: {num(s.last_ingest.requests)} requests in scope, {num(s.last_ingest.stats?.fetched)} fetched, {num(s.last_ingest.stats?.failed)} failed
                    {s.last_ingest.interrupted ? " - INTERRUPTED (re-run to resume)" : ""}.
                  </p>
                )}
              </>
            )}
          </Q>
        </Section>
      </div>
      <Section
        title="Fetch from the CEDA mirror"
        help="Same code as `farm ingest` with the refresh profiles: cached chunks are reused, recent ones re-fetched, Ctrl-C/Cancel is safe."
        description="Needs network access to agmarknet.ceda.ashoka.edu.in. The request count below is a dry run against the local cache."
      >
        <IngestControls />
      </Section>
      <Section title="Upload Agmarknet 2.0 exports" help="Fills the months CEDA does not have yet. Same importer as `farm ingest --from-csv`.">
        <UploadBox />
      </Section>
      <div id="last-refresh" className="scroll-mt-16">
        <Q q={st}>{(s: any) => <LastRefresh s={s} />}</Q>
      </div>
    </div>
  );
}
