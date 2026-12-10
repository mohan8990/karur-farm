import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Circle, CloudRain } from "lucide-react";
import { api, qs } from "@/lib/api";
import { useStatus } from "@/lib/queries";
import { fmtDate, fmtDateTime, num, pct, rsShort } from "@/lib/format";
import { Banner, DataTable, Help, Loading, LinkText, PageHeader, Q, RunJobButton, Section, Stat, StatusBadge } from "@/components/common";

const STEP_HELP: Record<string, string> = {
  ingest: "Fetch new prices from the CEDA mirror (cached; only missing or recent chunks) and the weather history.",
  "build-db": "Combine every Parquet file into data/karur.duckdb (real data replaces synthetic automatically).",
  seasonality: "Typical price by calendar month for every crop.",
  backtest: "Test the forecast models on past data and pick, per crop and horizon, the one that earned trust.",
  forecast: "Forecast 1-9 months from the last month with data, using the backtest's choices.",
  "harvest-dist": "For every crop and planting month: the harvest-window price in each past year.",
  simulate: "Optimise the planting calendar and simulate its margin against every past year.",
  report: "Write reports/latest.md.",
};

/** What a refresh will do; the ingest request count comes from a dry run (no network). */
export function RefreshPlan({ profile, skipIngest }: { profile: "quick" | "full"; skipIngest?: boolean }) {
  const q = useQuery({
    queryKey: ["ingest-plan", profile],
    queryFn: () => api.get(`/api/ingest/plan${qs({ profile })}`),
    enabled: !skipIngest,
  });
  return (
    <div className="space-y-2">
      {skipIngest ? (
        <p><b>No network.</b> Re-models the data already on disk: build-db, seasonality, backtest (~1 min), forecast, harvest-dist, simulate, report.</p>
      ) : q.isLoading ? (
        <Loading what="Counting requests (dry run, no network)" />
      ) : q.error ? (
        <p className="text-destructive">Could not plan the ingest: {String((q.error as Error).message)}</p>
      ) : (
        <>
          <p>
            <b>{num(q.data.to_fetch)}</b> CEDA requests to fetch (of {num(q.data.requests)} in the {profile} profile; the rest are cached), ETA{" "}
            <b>~{q.data.eta_minutes} min</b> with {q.data.workers} workers at ≤ {q.data.rate} req/s, plus {q.data.weather?.to_fetch ?? "?"} weather requests.
          </p>
          <p className="text-muted-foreground">
            {profile === "quick"
              ? "Quick = daily prices for Karur, Dindigul, Tiruppur, Tiruchirappalli and Coimbatore, tier A/B crops, Nashik onion, and the state-level monthly history."
              : "Full = 13 districts, arrivals, supplementary series. It is large: be polite to a free academic service."}
          </p>
        </>
      )}
      <p>
        <b>What changes:</b> data/parquet/ (new rows), data/karur.duckdb, and every file in reports/ (forecast, harvest distributions, the current plan, latest.md, refresh_status.json).
        Needs network access to agmarknet.ceda.ashoka.edu.in; without it the ingest fails fast and the rest re-models the data on disk.
      </p>
    </div>
  );
}

export function RefreshButtons({ size = "default" }: { size?: "default" | "sm" }) {
  return (
    <div className="flex flex-wrap gap-2">
      <RunJobButton
        size={size}
        command="refresh"
        args={{ profile: "quick" }}
        label="Refresh (quick)"
        confirm={{ title: "Refresh with the quick ingest", body: <RefreshPlan profile="quick" />, confirmLabel: "Start quick refresh" }}
      />
      <RunJobButton
        size={size}
        variant="outline"
        command="refresh"
        args={{ profile: "full" }}
        label="Refresh (full)"
        confirm={{ title: "Refresh with the FULL ingest", body: <RefreshPlan profile="full" />, confirmLabel: "Start full refresh" }}
      />
      <RunJobButton
        size={size}
        variant="outline"
        command="refresh"
        args={{ skip_ingest: true }}
        label="Re-model only (skip ingest)"
        confirm={{ title: "Refresh without fetching", body: <RefreshPlan profile="quick" skipIngest />, confirmLabel: "Start" }}
      />
    </div>
  );
}

export function DataBanner({ s }: { s: any }) {
  const src = s.data.data_source;
  if (src === "none") return <Banner level="warn" title="No database yet">Generate synthetic data to try the app offline, or run a quick ingest for real prices (checklist below).</Banner>;
  if (src === "synthetic" || src === "mixed")
    return (
      <Banner level="critical" title="SYNTHETIC DATA">
        {s.banner.text} Database: {num(s.data.rows)} rows, {fmtDate(s.data.earliest_date)} to {fmtDate(s.data.latest_date)}.
      </Banner>
    );
  return (
    <Banner level={s.staleness_days > 450 ? "warn" : "ok"} title={`Real mandi data to ${fmtDate(s.data.latest_date)}`}>
      {num(s.data.rows)} daily rows{s.data.rows_monthly ? ` + ${num(s.data.rows_monthly)} monthly rows` : ""}. The newest price is <b>{s.staleness_days} days</b> old.{" "}
      {s.staleness_days > 60 && "CEDA lags about 13 months; upload recent Agmarknet exports on the Data page to close the gap."}
    </Banner>
  );
}

export default function Dashboard() {
  const q = useStatus();
  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        purpose="Where things stand: what data the model is running on and how old it is, what to do next, how the last refresh went, and the headline numbers of the current planting plan. Refresh rebuilds everything in order (the same code as `farm refresh`)."
        actions={<RefreshButtons />}
      />
      <Q q={q} what="Reading status">
        {(s: any) => (
          <>
            <DataBanner s={s} />
            <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
              <Section title="First-run checklist" help="The order that gets you from an empty folder to a plan you can trust. Done steps are ticked from what is on disk.">
                <ol className="space-y-3">
                  {s.checklist.map((c: any) => (
                    <li key={c.key} className="flex gap-3">
                      {c.done ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-ok" /> : <Circle className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" />}
                      <div className="flex-1">
                        <div className={c.done ? "text-muted-foreground" : "font-medium"}>{c.label}</div>
                        <div className="text-xs text-muted-foreground">{c.detail}</div>
                        {!c.done && c.action && (
                          <div className="mt-1.5">
                            <RunJobButton
                              size="sm"
                              variant="outline"
                              command={c.action.command}
                              args={c.action.args}
                              label={c.action.label}
                              confirm={c.action.confirm === "ingest-quick" ? { title: "Quick CEDA ingest", body: <RefreshPlan profile="quick" /> } : undefined}
                            />
                          </div>
                        )}
                        {!c.done && c.link && (
                          <div className="mt-1 text-sm">
                            <LinkText to={c.link}>Go to the upload box</LinkText>
                          </div>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </Section>
              <div className="space-y-5">
                <Section
                  title="Current plan"
                  help="From reports/plan.csv and plan_summary.json: the optimised calendar, bootstrapped against every historical year."
                  actions={<LinkText to="/plan">Open plan</LinkText>}
                >
                  {s.plan.metrics?.expected_margin === undefined ? (
                    <div className="text-sm text-muted-foreground">No plan yet. Run the optimiser on the Plan page or a refresh.</div>
                  ) : (
                    <>
                      <div className="grid grid-cols-2 gap-3">
                        <Stat label="Expected margin" value={rsShort(s.plan.metrics.expected_margin)} help="Average total margin (revenue minus cost) of the whole calendar over all simulated years." sub="12-month horizon" />
                        <Stat label="p10 margin" value={rsShort(s.plan.metrics.p10_margin)} help="A 1-in-10 bad year: 90% of simulated years did better than this." tone={s.plan.metrics.p10_margin < 0 ? "bad" : undefined} />
                        <Stat label="P(loss)" value={pct(s.plan.metrics.prob_loss, 1)} help="Share of simulated years where the total margin was below zero." />
                        <Stat label="Max drawdown" value={rsShort(s.plan.metrics.max_drawdown_mean)} help="Average deepest cash hole during the season (spend before harvest income). Working capital you need." />
                      </div>
                      <div className="mt-2 text-xs text-muted-foreground">
                        {s.plan.metrics.n_plantings} plantings from {fmtDate(s.plan.params?.start)}, price method {s.plan.metrics.price_method}.
                      </div>
                    </>
                  )}
                </Section>
                <Section title="Rain this season" help="Season-to-date rain at the farm point compared with the 1991-2020 normal for the same days.">
                  <div className="flex gap-3 text-sm">
                    <CloudRain className="mt-0.5 h-5 w-5 shrink-0 text-[var(--s1)]" />
                    <div>
                      {s.season?.line}
                      <div className="mt-1">
                        <LinkText to="/weather">Weather page</LinkText>
                      </div>
                    </div>
                  </div>
                </Section>
              </div>
            </div>
            <Section
              title="Last refresh"
              help="reports/refresh_status.json: each step of the pipeline, how long it took and whether it worked."
              description={
                s.refresh
                  ? `${fmtDateTime(s.refresh.started_at)} → ${fmtDateTime(s.refresh.finished_at)} (${num(s.refresh.seconds, 0)} s), ${s.refresh.ok ? "OK" : "FAILED"}`
                  : "No refresh has been run yet."
              }
            >
              {s.refresh ? (
                <>
                  <DataTable
                    rows={s.refresh.steps}
                    cols={[
                      { key: "step", label: "step", render: (r: any) => <span className="inline-flex items-center gap-1">{r.step}<Help>{STEP_HELP[r.step]}</Help></span> },
                      { key: "status", label: "status", render: (r: any) => <StatusBadge status={r.status} /> },
                      { key: "seconds", label: "seconds", align: "right", render: (r: any) => num(r.seconds, 1) },
                      { key: "finished_at", label: "finished", render: (r: any) => fmtDateTime(r.finished_at) },
                      { key: "note", label: "note", render: (r: any) => <span className="text-xs text-muted-foreground">{r.error || r.reason || ""}</span> },
                    ]}
                  />
                  {s.refresh.warnings?.length > 0 && (
                    <div className="mt-3 space-y-2">
                      {s.refresh.warnings.map((w: string, i: number) => (
                        <Banner key={i} level={w.startsWith("SYNTHETIC") ? "critical" : "warn"}>{w}</Banner>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <RefreshButtons size="sm" />
              )}
            </Section>
          </>
        )}
      </Q>
    </div>
  );
}
