import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, qs } from "@/lib/api";
import { usePrefs } from "@/lib/context";
import { CRITICAL, cropColor, INK, INK2 } from "@/lib/colors";
import { fmtDate, fmtMonth, num, pct, priceIn, priceLabel } from "@/lib/format";
import { NativeSelect } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Switch } from "@/components/ui/switch";
import { Banner, DataTable, EmptyState, Field, Help, HowToRead, PageHeader, Q, RunJobButton, Section } from "@/components/common";
import { CropPicker } from "@/components/crop-picker";
import { cn } from "@/lib/utils";

const MODEL_HELP: Record<string, string> = {
  climatology: "The long-run typical price for that calendar month. Always available; the fallback.",
  seasonal_naive: "Same month last year, scaled by the recent change. The benchmark a learned model must beat.",
  gbm_quantile: "Gradient-boosted trees fitted on lags, seasonality, arrivals and (optionally) weather; predicts q10/q50/q90 directly.",
  ridge: "A regularised linear model on the same features, with quantiles from its past errors.",
};

const ts = (d: string) => new Date(`${d.slice(0, 10)}T00:00:00Z`).getTime();

function FanChart({ d, unit }: { d: any; unit: "quintal" | "kg" }) {
  const rows: any[] = [];
  d.history.forEach((h: any) => rows.push({ t: ts(h.month), hist: priceIn(h.price, unit) }));
  if (d.fan.length) {
    const p0 = priceIn(d.fan[0].price_at_origin, unit);
    rows.push({ t: ts(d.fan[0].origin), band: [p0, p0], q50: p0, hist: rows.find((r) => r.t === ts(d.fan[0].origin))?.hist });
    d.fan.forEach((f: any) => rows.push({ t: ts(f.target_month), band: [priceIn(f.q10, unit), priceIn(f.q90, unit)], q50: priceIn(f.q50, unit), model: f.model, label: f.label }));
  }
  const merged: Record<number, any> = {};
  rows.forEach((r) => (merged[r.t] = { ...(merged[r.t] || {}), ...r }));
  const data = Object.values(merged).sort((a: any, b: any) => a.t - b.t);
  const today = Date.now();
  return (
    <ResponsiveContainer width="100%" height={380}>
      <ComposedChart data={data} margin={{ top: 12, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", (max: number) => Math.max(max, today)]} tickFormatter={(t) => fmtMonth(new Date(t))} stroke="var(--chart-axis)" />
        <YAxis tickFormatter={(v) => num(v)} width={64} stroke="var(--chart-axis)" label={{ value: priceLabel(unit), angle: -90, position: "insideLeft", fill: INK2, fontSize: 11 }} />
        <Tooltip
          labelFormatter={(t) => fmtMonth(new Date(t as number))}
          formatter={(v: any, n: any, p: any) => {
            if (n === "q10–q90") return [`${num(v[0])} – ${num(v[1])}`, n];
            return [num(v), n === "median (q50)" && p.payload.model ? `${n} · ${p.payload.model}` : n];
          }}
        />
        <Legend />
        <Area dataKey="band" name="q10–q90" stroke="none" fill={cropColor(d.crop)} fillOpacity={0.2} isAnimationActive={false} />
        <Line dataKey="hist" name="history (monthly modal)" stroke={INK} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
        <Line dataKey="q50" name="median (q50)" stroke={cropColor(d.crop)} strokeWidth={2} strokeDasharray="6 4" dot={{ r: 3 }} isAnimationActive={false} />
        <ReferenceLine x={today} stroke={CRITICAL} strokeDasharray="3 3" label={{ value: "today", fill: CRITICAL, fontSize: 11, position: "insideTopLeft" }} />
        {d.floor && <ReferenceLine y={priceIn(d.floor, unit) ?? undefined} stroke={INK2} strokeDasharray="5 4" label={{ value: "price floor", fill: INK2, fontSize: 11, position: "insideBottomRight" }} />}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

const METRICS = [
  { key: "skill", label: "skill", help: "1 − model pinball loss / seasonal-naive pinball loss. > 0 = better than 'same month last year'. Higher is better.", fmt: (v: number) => v.toFixed(2), good: (v: number) => v > 0.05 },
  { key: "mape_pct", label: "MAPE %", help: "Mean absolute % error of the median forecast. 20 = typically 20% off. Lower is better.", fmt: (v: number) => v.toFixed(1), good: () => false },
  { key: "coverage", label: "coverage", help: "Share of actual prices that fell inside the q10–q90 range. Target 0.80; well below = over-confident.", fmt: (v: number) => v.toFixed(2), good: (v: number) => Math.abs(v - 0.8) <= 0.08 },
  { key: "n_origins", label: "n origins", help: "How many past months this was tested from. Fewer than the rule's minimum = not trusted.", fmt: (v: number) => String(v), good: () => false },
];

function BacktestGrid({ rows, metric, maxH }: { rows: any[]; metric: (typeof METRICS)[number]; maxH: number }) {
  const models = ["climatology", "seasonal_naive", "gbm_quantile", "ridge"].filter((m) => rows.some((r) => r.model === m));
  const hs = Array.from({ length: maxH }, (_, i) => i + 1);
  return (
    <div className="overflow-auto">
      <table className="tabular w-full text-sm">
        <thead>
          <tr className="border-b">
            <th className="p-2 text-left text-xs font-medium text-muted-foreground">model</th>
            {hs.map((h) => (
              <th key={h} className="p-2 text-right text-xs font-medium text-muted-foreground">h{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m} className="border-b">
              <td className="p-2">
                <span className="inline-flex items-center gap-1 font-mono text-xs">
                  {m}
                  <Help>{MODEL_HELP[m]}</Help>
                </span>
              </td>
              {hs.map((h) => {
                const r = rows.find((x) => x.model === m && x.horizon === h);
                const v = r?.[metric.key];
                return (
                  <td key={h} className={cn("p-2 text-right", r?.chosen && "bg-ok/15 font-semibold ring-1 ring-inset ring-ok/50")} title={r?.chosen ? "chosen for this horizon" : undefined}>
                    {v === null || v === undefined ? "–" : metric.fmt(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-xs text-muted-foreground">Green outlined cell = the model the selection rule picked for that horizon.</p>
    </div>
  );
}

function WeatherGrid({ rows, maxH }: { rows: any[]; maxH: number }) {
  if (!rows.length) return <p className="text-sm text-muted-foreground">No weather comparison (no weather data on disk, or the backtest ran with --no-compare).</p>;
  const keys = Array.from(new Set(rows.map((r) => `${r.commodity}|${r.model}`))).sort((a, b) => (a.startsWith("ALL") ? 1 : 0) - (b.startsWith("ALL") ? 1 : 0) || a.localeCompare(b));
  const hs = Array.from({ length: maxH }, (_, i) => i + 1);
  return (
    <div className="overflow-auto">
      <table className="tabular w-full text-sm">
        <thead>
          <tr className="border-b text-xs text-muted-foreground">
            <th className="p-2 text-left font-medium">commodity · model</th>
            {hs.map((h) => <th key={h} className="p-2 text-right font-medium">h{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {keys.map((k) => {
            const [c, m] = k.split("|");
            return (
              <tr key={k} className="border-b">
                <td className="p-2"><span className="font-medium">{c === "ALL" ? "all crops" : c}</span> <span className="font-mono text-xs text-muted-foreground">{m}</span></td>
                {hs.map((h) => {
                  const r = rows.find((x) => x.commodity === c && x.model === m && x.horizon === h);
                  if (!r) return <td key={h} className="p-2 text-right text-muted-foreground">–</td>;
                  return (
                    <td key={h} className={cn("p-2 text-right", r.change <= -0.02 && "bg-ok/15 font-semibold")} title={`with weather ${num(r.pinball_weather, 4)}, without ${num(r.pinball_no_weather, 4)}, n=${r.n}`}>
                      {r.change > 0 ? "+" : ""}{pct(r.change, 1)}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-1 text-xs text-muted-foreground">Cell = change in pinball loss when the weather features are added (negative = better; green = at least 2% better). Hover for the raw losses.</p>
    </div>
  );
}

export default function ForecastPage() {
  const { unit } = usePrefs();
  const [sp, setSp] = useSearchParams();
  const crop = sp.get("crop") || undefined;
  const scope = sp.get("scope") || undefined;
  const [pooled, setPooled] = React.useState(true);
  const [metric, setMetric] = React.useState("skill");
  const q = useQuery({ queryKey: ["forecast", crop, scope], queryFn: () => api.get(`/api/forecast${qs({ crop, scope })}`), placeholderData: (p) => p });
  const actions = (
    <>
      <RunJobButton command="backtest" label="Re-run backtest" variant="outline" confirm={{ title: "Re-run the backtest", body: <p>Rolling-origin backtest of all four models for every crop, then automatic model selection (rules from Settings). About a minute on the synthetic data, longer on real data. Rewrites reports/forecast_backtest.*, forecast_selection.json and the weather comparison. Run the forecast afterwards.</p> }} />
      <RunJobButton command="backtest" args={{ use_weather: false }} label="Backtest without weather" variant="outline" confirm={{ title: "Backtest without the weather features", body: <p>Same as above but the models are selected WITHOUT the rain/temperature/monsoon features (like `farm backtest --no-weather`). The other set is still scored for the comparison table.</p> }} />
      <RunJobButton command="forecast" label="Re-run forecast" />
    </>
  );
  return (
    <div className="space-y-5">
      <PageHeader
        title="Forecast"
        purpose="Monthly price forecasts 1–9 months ahead of the last month with data, as a range (q10–q90) rather than one number, and the evidence for trusting them: every model was tested on past data, and a learned model is used only where it beat the simple 'same month last year' rule by a margin. Read the staleness line first - it says whether any of this reaches the months you would plant in."
        actions={actions}
      />
      <Q q={q} what="Loading forecast">
        {(d: any) =>
          !d.has_forecast ? (
            <EmptyState title="No forecast yet." action={{ command: "backtest", label: "Run backtest first" }} extra={<RunJobButton command="forecast" variant="outline" label="Then run forecast" />}>
              The backtest decides which model to trust per crop and horizon; the forecast then uses those choices. Without a backtest every horizon uses climatology.
            </EmptyState>
          ) : (
            <>
              <Banner level={d.beyond ? "critical" : "warn"} title={`Staleness: data ends ${d.origin} (${d.lag_months} months before today, ${fmtDate(d.today)})`}>
                Forecasts were tested 1–{d.max_h} months past the origin, i.e. up to {d.tested_until}.{" "}
                {d.beyond
                  ? `Every month after today is beyond that: ${d.crop_status}. The plan therefore uses the historical distribution only. Upload recent Agmarknet CSVs (Data page) to move the origin forward.`
                  : "Months after today within that range can use the forecast."}
              </Banner>
              {d.synthetic && <Banner level="critical" title="SYNTHETIC DATA">The backtest and forecast illustrate the method only.</Banner>}
              <div className="grid gap-3 md:grid-cols-[2fr_1fr]">
                <Field label="Crop (mandi-priced)" help="Only crops with a daily mandi series have forecasts.">
                  <CropPicker options={d.crops} value={d.crop ? [d.crop] : []} onChange={(v) => setSp({ crop: v[0] }, { replace: true })} />
                </Field>
                <Field label="Scope" help="local = the basket of nearby markets the planner uses; district:<name> = one district; state:TN = the whole state.">
                  <NativeSelect value={d.scope ?? ""} onChange={(e) => setSp({ crop: d.crop, scope: e.target.value }, { replace: true })}>
                    {(d.scopes ?? []).map((s: string) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
              </div>
              <Section title={`History and forecast from ${d.origin}`} help="Black: monthly modal price (last 3 years). Blue dashed: forecast median; shaded: the q10–q90 range (80% of outcomes should fall inside if the model is calibrated). Red dotted: today.">
                <FanChart d={d} unit={unit} />
                {d.verdict && (
                  <p className="mt-2 text-sm">
                    <b>Verdict ({d.commodity}):</b> {d.verdict}
                  </p>
                )}
              </Section>
              <div className="grid gap-5 [&>*]:min-w-0 xl:grid-cols-2">
                <Section title="Forecast table (from the origin)" help="What the backtest measured: 1–9 months after the last month with data. Many of these months are already in the past (CEDA has not published them yet).">
                  <DataTable
                    rows={d.fan}
                    cols={[
                      { key: "horizon", label: "h" },
                      { key: "target_month", label: "month", render: (r: any) => fmtMonth(r.target_month) },
                      { key: "model", label: "model", render: (r: any) => <span className="font-mono text-xs">{r.model}</span> },
                      { key: "q10", label: "q10", align: "right", render: (r: any) => num(priceIn(r.q10, unit)) },
                      { key: "q50", label: "q50", align: "right", render: (r: any) => num(priceIn(r.q50, unit)) },
                      { key: "q90", label: "q90", align: "right", render: (r: any) => num(priceIn(r.q90, unit)) },
                      { key: "label", label: "note", render: (r: any) => <span className="text-xs text-muted-foreground">{r.label}</span> },
                    ]}
                  />
                </Section>
                <Section title="The next 9 months from today" help="Effective horizon = data lag + months ahead. Beyond the tested 9 months only climatology is used, and labelled so.">
                  <DataTable
                    rows={d.from_today ?? []}
                    cols={[
                      { key: "target_month", label: "month", render: (r: any) => fmtMonth(r.target_month) },
                      { key: "horizon", label: "effective h", align: "right" },
                      { key: "model", label: "model", render: (r: any) => <span className="font-mono text-xs">{r.model}</span> },
                      { key: "q10", label: "q10", align: "right", render: (r: any) => num(priceIn(r.q10, unit)) },
                      { key: "q50", label: "q50", align: "right", render: (r: any) => num(priceIn(r.q50, unit)) },
                      { key: "q90", label: "q90", align: "right", render: (r: any) => num(priceIn(r.q90, unit)) },
                      { key: "label", label: "note", render: (r: any) => <span className="text-xs text-muted-foreground">{r.label}</span> },
                    ]}
                  />
                </Section>
              </div>
              <Section
                title="Backtest: how good was each model, per horizon?"
                help="Rolling-origin backtest: stand at each past month, forecast with only what was known then, compare with what happened."
                description={
                  d.rules
                    ? `Selection rule: a learned model (GBM or ridge) is used for a horizon only if its pinball loss beats seasonal-naive by at least ${pct(d.rules.margin)} over at least ${d.rules.min_origins} test months, and beats the better baseline; with under ${d.rules.min_history_months} months of history the crop uses climatology. Scored on ${d.rules.metric}. ${d.folds} folds, run ${d.selection_generated ?? "?"}.`
                    : "No backtest yet."
                }
                actions={
                  <label className="flex items-center gap-2 text-xs">
                    <Switch checked={pooled} onCheckedChange={setPooled} /> pooled over scopes
                    <Help>The selection is made on the pooled numbers (all scopes together). Switch off to see the selected scope alone.</Help>
                  </label>
                }
              >
                {(pooled ? d.backtest_pooled : d.backtest_scope)?.length ? (
                  <Tabs value={metric} onValueChange={setMetric}>
                    <TabsList>
                      {METRICS.map((m) => (
                        <TabsTrigger key={m.key} value={m.key}>
                          {m.label}
                        </TabsTrigger>
                      ))}
                    </TabsList>
                    {METRICS.map((m) => (
                      <TabsContent key={m.key} value={m.key}>
                        <p className="mb-2 text-xs text-muted-foreground">{m.help}</p>
                        <BacktestGrid rows={pooled ? d.backtest_pooled : d.backtest_scope} metric={m} maxH={d.max_h} />
                      </TabsContent>
                    ))}
                  </Tabs>
                ) : (
                  <p className="text-sm text-muted-foreground">No backtest rows for this crop/scope (too little history, or the backtest has not run).</p>
                )}
              </Section>
              <Section title="Selection evidence per horizon" help="Exactly what the rule decided and why (reports/forecast_selection.json).">
                <DataTable
                  rows={d.choices ?? []}
                  cols={[
                    { key: "horizon", label: "h" },
                    { key: "model", label: "chosen", render: (r: any) => <Badge variant={["gbm_quantile", "ridge"].includes(r.model) ? "ok" : "secondary"}>{r.model}</Badge> },
                    { key: "reason", label: "reason", render: (r: any) => <span className="text-xs">{r.reason}</span> },
                    {
                      key: "ev",
                      label: "skill (gbm / ridge)",
                      align: "right",
                      render: (r: any) => `${r.evidence?.gbm_quantile ? num(r.evidence.gbm_quantile.skill, 2) : "–"} / ${r.evidence?.ridge ? num(r.evidence.ridge.skill, 2) : "–"}`,
                    },
                  ]}
                />
              </Section>
              <Section
                title="Did the weather features help?"
                help="The learned models were fitted with and without the weather block (rain/temperature/ET0 anomalies, last NE and SW monsoon, IMD outlook) on the same rows. change = with / without − 1: negative means weather reduced the loss."
                description={d.weather ? `Weather data: ${d.weather.source}; selection used weather features: ${d.weather.features_used_for_selection ? "yes" : "no"}.` : undefined}
              >
                {d.weather?.verdict && <p className="mb-3 text-sm">{d.weather.verdict}</p>}
                <WeatherGrid rows={(d.weather_comparison ?? []).filter((r: any) => r.slice === "all")} maxH={d.max_h} />
                {d.weather?.headline?.length > 0 && (
                  <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                    {d.weather.headline.map((h: string, i: number) => (
                      <li key={i}>{h}</li>
                    ))}
                  </ul>
                )}
              </Section>
              <HowToRead defaultOpen>
                <p><b>The range matters more than the line.</b> q10–q90 is where 8 of 10 outcomes should land. If the coverage tab shows 0.6, the range was too narrow in the past: widen it in your head.</p>
                <p><b>Skill above 0 means "better than last year's price for the same month".</b> A learned model is only used where it beat that by the margin over enough test months; otherwise the simple baseline is used. That is deliberate: a model that won by luck in a few months would mislead the plan.</p>
                <p><b>Staleness decides everything.</b> The models are tested 1–9 months past the last data month. With CEDA's ~13-month lag, the months you can still plant for are further out than that, so the planner ignores the forecast and uses the historical harvest-window prices instead. Loading recent Agmarknet exports fixes that.</p>
                <p>Full detail: Help → accuracy.md.</p>
              </HowToRead>
            </>
          )
        }
      </Q>
    </div>
  );
}
