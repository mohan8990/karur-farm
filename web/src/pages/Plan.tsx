import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useJobs } from "@/lib/context";
import { fmtDate, fmtDateTime, num, pct, rs, rsShort } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Banner, CropCell, DataTable, EmptyState, Field, HowToRead, PageHeader, Q, Section, Stat, SyntheticNote } from "@/components/common";
import { Gantt } from "@/components/gantt";
import { cropColors } from "@/lib/colors";

function Metrics({ m }: { m: any }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <Stat label="Expected margin" value={rsShort(m.expected_margin)} help="Average total margin of the calendar over every simulated year (each draw replays one historical year for every planting, plus yield noise)." sub={rs(m.expected_margin)} />
      <Stat label="p10 margin" value={rsShort(m.p10_margin)} help="1-in-10 bad year for the whole farm." tone={m.p10_margin < 0 ? "bad" : undefined} sub={`p90 ${rsShort(m.p90_margin)}`} />
      <Stat label="P(loss)" value={pct(m.prob_loss, 1)} help="Share of simulated years with a negative total margin." />
      <Stat label="Max drawdown (mean)" value={rsShort(m.max_drawdown_mean)} help="Deepest cumulative cash hole before harvest income arrives, averaged over draws: the working capital to keep aside." sub={m.n_plantings !== undefined ? `${m.n_plantings} plantings, ${num(m.planted_acres, 1)} acre-plantings` : undefined} />
    </div>
  );
}

type Form = Record<string, any>;
const DEFAULTS: Form = {
  start: "", horizon_days: 365, max_share: 0.4, labour_cap: 3.0, min_gap_days: 14, max_plots_per_batch: 2, include_multi_year: false,
  max_multi_year_share: 0.2, risk_aversion: 0.5, min_p10: 0, restarts: 30, draws: 4000, yield_cv: 0.15, seed: 7, method: "blend", save: true, label: "",
};

function Constraints({ params }: { params: any }) {
  const { start } = useJobs();
  const [f, setF] = React.useState<Form>(DEFAULTS);
  const [err, setErr] = React.useState<string | null>(null);
  React.useEffect(() => {
    if (!params) return;
    setF((x) => ({
      ...x,
      start: params.start?.slice(0, 10) ?? "", horizon_days: params.horizon_days ?? 365, max_share: params.max_share ?? 0.4, labour_cap: params.labour_cap_acres ?? 3,
      min_gap_days: params.min_gap_days ?? 14, max_plots_per_batch: params.max_plots_per_batch ?? 2, include_multi_year: !!params.include_multi_year,
      max_multi_year_share: params.max_multi_year_share ?? 0.2, risk_aversion: params.risk_aversion ?? 0.5, min_p10: params.min_p10 ?? 0,
      restarts: params.restarts ?? 30, draws: params.n_draws ?? 4000, yield_cv: params.yield_cv ?? 0.15, seed: params.seed ?? 7, method: params.price_method ?? "blend",
    }));
  }, [params]);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.type === "number" ? Number(e.target.value) : e.target.value });
  const run = async () => {
    setErr(null);
    try {
      await start("simulate", f);
    } catch (e: any) {
      setErr(e.status === 409 ? `Another job is running (${e.body?.running_command}).` : e.message);
    }
  };
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Horizon start" help="First day a planting may happen. Default: the 1st of next month.">
          <Input type="date" value={f.start} onChange={set("start")} />
        </Field>
        <Field label="Horizon (days)" help="How far ahead the calendar plans. 365 = one year.">
          <Input type="number" min={90} max={730} value={f.horizon_days} onChange={set("horizon_days")} />
        </Field>
        <Field label={`Max share per crop: ${pct(f.max_share)}`} help="No crop may take more than this share of the land-time. Lower = more diversified (less exposed to one crop's bad year), usually a lower expected margin.">
          <input type="range" min={0.05} max={1} step={0.05} value={f.max_share} onChange={set("max_share")} className="accent-[hsl(var(--primary))]" />
        </Field>
        <Field label="Labour cap (acres / 14 days)" help="At most this many acres may be planted or harvested in any 14-day window - roughly how much your crew can handle. Picking crops count over their whole picking span.">
          <Input type="number" min={0.3} max={30} step={0.3} value={f.labour_cap} onChange={set("labour_cap")} />
        </Field>
        <Field label="Stagger: min days between same-crop plantings" help="Same-crop plantings must be at least this far apart, so their harvests hit different price windows. This is the main risk lever.">
          <Input type="number" min={0} max={120} step={7} value={f.min_gap_days} onChange={set("min_gap_days")} />
        </Field>
        <Field label="Plots of one crop per planting date" help="How many plots may get the same crop on the same day.">
          <Input type="number" min={1} max={10} value={f.max_plots_per_batch} onChange={set("max_plots_per_batch")} />
        </Field>
        <Field label={`Risk aversion: ${f.risk_aversion}`} help="0 = rank options by average margin only. 1 = rank by the bad-year (p10) margin. In between trades average profit for a better bad year.">
          <input type="range" min={0} max={1} step={0.1} value={f.risk_aversion} onChange={set("risk_aversion")} className="accent-[hsl(var(--primary))]" />
        </Field>
        <Field label="Min p10 margin (Rs)" help="Among the restarts, prefer plans whose 1-in-10 bad year is at least this. 0 = never lose money in a bad year if possible.">
          <Input type="number" step={10000} value={f.min_p10} onChange={set("min_p10")} />
        </Field>
        <Field label="Multi-year crops" help="Allow crops that hold a plot for years (jasmine, gloriosa, coconut, banana...). Off by default: they lock land and capital.">
          <div className="flex h-9 items-center gap-2">
            <Switch checked={f.include_multi_year} onCheckedChange={(v) => setF({ ...f, include_multi_year: v })} />
            <span className="text-sm">{f.include_multi_year ? "allowed" : "excluded"}</span>
          </div>
        </Field>
        <Field label={`Multi-year cap: ${pct(f.max_multi_year_share)} of acreage`} help="When allowed, multi-year crops may take at most this share of the acreage.">
          <input type="range" min={0} max={1} step={0.05} value={f.max_multi_year_share} disabled={!f.include_multi_year} onChange={set("max_multi_year_share")} className="accent-[hsl(var(--primary))]" />
        </Field>
        <Field label="Price method" help="empirical = history only; blend = 50/50 with the backtested forecast where it is within the tested horizon; forecast = forecast only (same fallback).">
          <NativeSelect value={f.method} onChange={set("method")}>
            <option value="blend">blend</option>
            <option value="empirical">empirical</option>
            <option value="forecast">forecast</option>
          </NativeSelect>
        </Field>
        <Field label="Restarts" help="The optimiser is greedy; it re-runs this many times with random tie-breaks and keeps the best. More = slower, slightly better.">
          <Input type="number" min={1} max={200} value={f.restarts} onChange={set("restarts")} />
        </Field>
        <Field label="Draws" help="Simulated years used to score each plan (bootstrap over history + yield noise).">
          <Input type="number" min={100} max={20000} step={500} value={f.draws} onChange={set("draws")} />
        </Field>
        <Field label="Yield noise (CV)" help="Random year-to-year yield variation per planting: 0.15 = typically ±15%.">
          <Input type="number" min={0} max={1} step={0.05} value={f.yield_cv} onChange={set("yield_cv")} />
        </Field>
        <Field label="Seed" help="Random seed: the same seed and inputs give the same plan.">
          <Input type="number" min={0} value={f.seed} onChange={set("seed")} />
        </Field>
        <Field label="Run label" help="Optional name shown in the comparison.">
          <Input value={f.label} onChange={set("label")} placeholder="e.g. cap 0.3, no tomato" />
        </Field>
      </div>
      <div className="flex flex-wrap items-center gap-4">
        <Button onClick={run}>Run optimiser</Button>
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={f.save} onCheckedChange={(v) => setF({ ...f, save: v })} /> make it the current plan
        </label>
        <Button variant="ghost" size="sm" onClick={() => setF({ ...DEFAULTS, start: f.start })}>
          Reset to CLI defaults
        </Button>
      </div>
      {err && <Banner level="warn">{err}</Banner>}
    </div>
  );
}

function ScoreUpload() {
  const [res, setRes] = React.useState<any>(null);
  const [err, setErr] = React.useState<string[] | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [method, setMethod] = React.useState("empirical");
  const send = async (file: File) => {
    setBusy(true);
    setErr(null);
    setRes(null);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("method", method);
    try {
      setRes(await api.upload("/api/plan/score", fd));
    } catch (e: any) {
      setErr(e.body?.errors ?? [e.message]);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        A CSV with columns <code>plot,crop,plant</code> (YYYY-MM-DD), like config/example_calendar.csv or the "--calendar CSV" download above. It is bootstrapped exactly like the optimiser's plans
        (`farm simulate --calendar`); any crop is allowed, including multi-year ones.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Calendar CSV">
          <Input type="file" accept=".csv" disabled={busy} onChange={(e) => e.target.files?.[0] && send(e.target.files[0])} />
        </Field>
        <Field label="Price method" help="empirical is what the CLI uses for --calendar.">
          <NativeSelect value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="empirical">empirical</option>
            <option value="blend">blend</option>
          </NativeSelect>
        </Field>
        {busy && <span className="text-sm text-muted-foreground">Scoring...</span>}
      </div>
      {err && <Banner level="warn" title="The calendar has problems">{err.map((e, i) => <div key={i}>{e}</div>)}</Banner>}
      {res && (
        <div className="space-y-4">
          <Metrics m={res.metrics} />
          <Gantt gantt={res.gantt} mix={res.mix} labour={res.labour} />
          <DataTable rows={res.table} cols={planColsFor(cropColors([...res.mix].sort((a: any, b: any) => b.acres - a.acres).map((m: any) => m.crop)))} />
        </div>
      )}
    </div>
  );
}

const planColsFor = (colors?: Record<string, string>) => [
  { key: "plot", label: "plot" },
  { key: "soil", label: "soil" },
  { key: "crop", label: "crop", render: (r: any) => <CropCell crop={r.crop} color={colors?.[r.crop]} /> },
  { key: "planting_date", label: "plant", render: (r: any) => fmtDate(r.planting_date) },
  { key: "harvest_window", label: "harvest window" },
  { key: "exp_margin_rs", label: "expected margin", align: "right" as const, render: (r: any) => rs(r.exp_margin_rs) },
  { key: "p10_margin_rs", label: "p10 margin", align: "right" as const, render: (r: any) => <span className={r.p10_margin_rs < 0 ? "text-destructive" : ""}>{rs(r.p10_margin_rs)}</span> },
];

const mixColors = (mix: any[]) => cropColors([...mix].sort((a, b) => b.acres - a.acres).map((m) => m.crop));

function Compare() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["plan-compare"], queryFn: () => api.get("/api/plan/compare") });
  return (
    <Q q={q}>
      {(d: any) => {
        if (d.runs.length < 2)
          return <p className="text-sm text-muted-foreground">Run the optimiser at least twice from this page (any constraints) to compare runs side by side. {d.runs.length === 1 && "One run so far."}</p>;
        const [a, b] = d.runs;
        const keys: [string, string, (v: any) => string][] = [
          ["expected_margin", "Expected margin", rs], ["p10_margin", "p10 margin", rs], ["p90_margin", "p90 margin", rs], ["prob_loss", "P(loss)", (v) => pct(v, 1)],
          ["max_drawdown_mean", "Max drawdown", rs], ["n_plantings", "Plantings", (v) => num(v)], ["planted_acres", "Acre-plantings", (v) => num(v, 1)],
        ];
        const pk: [string, string][] = [["max_share", "max share"], ["labour_cap_acres", "labour cap"], ["min_gap_days", "stagger days"], ["risk_aversion", "risk aversion"], ["include_multi_year", "multi-year"], ["price_method", "method"], ["restarts", "restarts"], ["start", "start"]];
        const crops = Array.from(new Set([...a.mix, ...b.mix].map((m: any) => m.crop))).sort();
        const acres = (r: any, c: string) => r.mix.find((m: any) => m.crop === c)?.acres ?? 0;
        return (
          <div className="space-y-4">
            <table className="tabular w-full text-sm">
              <thead>
                <tr className="border-b text-xs text-muted-foreground">
                  <th className="p-2 text-left font-medium"></th>
                  {[b, a].map((r: any) => (
                    <th key={r.id} className="p-2 text-right font-medium">
                      {r.label || r.id} {r.saved_as_current && <Badge variant="ok">current</Badge>}
                      <div className="font-normal">{fmtDateTime(r.created_at)}</div>
                    </th>
                  ))}
                  <th className="p-2 text-right font-medium">newer − older</th>
                </tr>
              </thead>
              <tbody>
                {keys.map(([k, l, f]) => (
                  <tr key={k} className="border-b">
                    <td className="p-2">{l}</td>
                    <td className="p-2 text-right">{f(b.metrics[k])}</td>
                    <td className="p-2 text-right">{f(a.metrics[k])}</td>
                    <td className="p-2 text-right">{typeof a.metrics[k] === "number" ? f(a.metrics[k] - b.metrics[k]) : ""}</td>
                  </tr>
                ))}
                {pk.map(([k, l]) => (
                  <tr key={k} className="border-b text-muted-foreground">
                    <td className="p-2">{l}</td>
                    <td className="p-2 text-right">{String(b.params?.[k] ?? "–")}</td>
                    <td className="p-2 text-right">{String(a.params?.[k] ?? "–")}</td>
                    <td className="p-2 text-right">{String(b.params?.[k]) !== String(a.params?.[k]) ? "changed" : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <details>
              <summary className="cursor-pointer text-sm font-medium">Crop mix (acre-plantings) in both runs</summary>
              <DataTable
                rows={crops.map((c) => ({ crop: c, older: acres(b, c), newer: acres(a, c) }))}
                cols={[
                  { key: "crop", label: "crop" },
                  { key: "older", label: "older", align: "right", render: (r: any) => num(r.older, 1) },
                  { key: "newer", label: "newer", align: "right", render: (r: any) => num(r.newer, 1) },
                ]}
              />
            </details>
            <div className="flex flex-wrap gap-2">
              {[a, b].filter((r: any) => !r.saved_as_current).map((r: any) => (
                <Button key={r.id} variant="outline" size="sm" onClick={async () => { await api.post(`/api/plan/runs/${r.id}/promote`); qc.invalidateQueries(); }}>
                  Make "{r.label || r.id}" the current plan
                </Button>
              ))}
            </div>
          </div>
        );
      }}
    </Q>
  );
}

export default function PlanPage() {
  const q = useQuery({ queryKey: ["plan"], queryFn: () => api.get("/api/plan") });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Plan"
        purpose="The planting calendar: which crop goes on which plot and when over the next 12 months, chosen to maximise expected margin while keeping a bad year survivable. Change the constraints below and re-run; compare runs; or upload your own calendar to see how it would have fared against every past year."
        actions={
          <>
            <Button variant="outline" asChild>
              <a href="/api/plan/download?kind=plan"><Download /> Plan CSV</a>
            </Button>
            <Button variant="outline" asChild>
              <a href="/api/plan/download?kind=calendar"><Download /> --calendar CSV</a>
            </Button>
          </>
        }
      />
      <Q q={q} what="Loading the plan">
        {(d: any) => (
          <>
            <SyntheticNote synthetic={d.synthetic} />
            {!d.rows.length ? (
              <EmptyState title="No plan yet." action={{ command: "simulate", label: "Run the optimiser with defaults" }}>
                The optimiser needs prices in the database (Data page). With defaults it plans 12 months from the 1st of next month.
              </EmptyState>
            ) : (
              <>
                <Section title="Current plan" description={`reports/plan.csv, generated ${fmtDateTime(d.generated)}; horizon ${fmtDate(d.start)} + ${d.horizon_days} days; method ${d.metrics.price_method}.`}>
                  <Metrics m={d.metrics} />
                  {d.forecast_usage && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      Forecast used by {d.forecast_usage.options_using_forecast} of {d.forecast_usage.options_checked} mandi-priced options
                      {d.forecast_usage.options_using_forecast === 0 && " (all beyond the tested horizon or climatology chosen: history only)"}.
                    </p>
                  )}
                </Section>
                <Section title="Calendar by plot" help="Each row is a plot; each bar a planting. Hatched = growing, solid = harvest window. Hover for dates and margin.">
                  <Gantt gantt={d.gantt} plots={d.plots.map((p: any) => p.id)} mix={d.mix} labour={d.labour} cap={d.labour_cap} />
                </Section>
                <div className="grid gap-5 [&>*]:min-w-0 xl:grid-cols-[2fr_1fr]">
                  <Section title={`Plantings (${d.table.length})`} description="Click a column to sort.">
                    <div className="max-h-[520px] overflow-auto [&_td]:whitespace-nowrap">
                      <DataTable rows={d.table} cols={planColsFor(mixColors(d.mix))} maxRows={400} />
                    </div>
                  </Section>
                  <Section title="Crop mix" help="Acre-plantings and expected margin per crop in this plan.">
                    <DataTable
                      rows={d.mix}
                      cols={[
                        { key: "crop", label: "crop", render: (r: any) => <CropCell crop={r.crop} color={mixColors(d.mix)[r.crop]} /> },
                        { key: "plantings", label: "plantings", align: "right" },
                        { key: "acres", label: "acres", align: "right", render: (r: any) => num(r.acres, 1) },
                        { key: "exp_margin", label: "exp. margin", align: "right", render: (r: any) => rsShort(r.exp_margin) },
                      ]}
                    />
                  </Section>
                </div>
              </>
            )}
            <Section title="Re-run the optimiser" help="Same as `farm simulate` with these flags. Runs as a background job; every run is kept in reports/plan_runs/ for comparison." description="The defaults are the current plan's settings.">
              <Constraints params={d.params} />
            </Section>
            <Section title="Compare the last two runs" help="The two most recent optimiser runs from this app, side by side: outcomes, then the settings that differ.">
              <Compare />
            </Section>
            <Section title="Score your own calendar" help="Upload a plan to bootstrap it against history - e.g. what you actually planted last year, or a neighbour's rotation.">
              <ScoreUpload />
            </Section>
            <HowToRead>
              <p>The optimiser is greedy: whichever plot frees up first picks the crop and planting week with the best risk-adjusted margin per day it occupies, subject to soil, planting months, the crop share cap, the stagger and the labour cap. It repeats with random tie-breaks (restarts) and keeps the best plan.</p>
              <p>Each simulated year replays one historical year's prices for every planting at once (so crops that crash together still crash together), plus random yield noise. Expected margin, p10 and P(loss) are over those simulated years.</p>
              <p>Not modelled: water per well, pests, your own harvest moving the local price, and discounting of multi-year cash flows.</p>
            </HowToRead>
          </>
        )}
      </Q>
    </div>
  );
}
