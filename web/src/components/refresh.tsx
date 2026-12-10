import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { api, qs } from "@/lib/api";
import { fmtDate, fmtDateTime, num } from "@/lib/format";
import { Banner, DataTable, Help, Loading, RunJobButton, Section, StatusBadge } from "@/components/common";

export const STEP_HELP: Record<string, string> = {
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


/** reports/refresh_status.json as a table: each pipeline step, its time and its note. */
export function LastRefresh({ s }: { s: any }) {
  return (
    <Section
      title="Last refresh"
      help="reports/refresh_status.json: each step of the pipeline, how long it took and whether it worked."
      description={
        s.refresh
          ? `${fmtDateTime(s.refresh.started_at)} to ${fmtDateTime(s.refresh.finished_at)} (${num(s.refresh.seconds, 0)} s), ${s.refresh.ok ? "every step worked" : "FAILED"}`
          : "No refresh has been run yet."
      }
      actions={<RefreshButtons size="sm" />}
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
        <p className="text-sm text-muted-foreground">Run a refresh to build every model and report in order.</p>
      )}
    </Section>
  );
}
