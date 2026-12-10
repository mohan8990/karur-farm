import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertTriangle, Info } from "lucide-react";
import { api } from "@/lib/api";
import { CRITICAL, ET0, HEAT, INK, INK2, RAIN, WARNING } from "@/lib/colors";
import { fmtDate, fmtDateTime, fmtMonth, num, pct } from "@/lib/format";
import { Banner, DataTable, EmptyState, HowToRead, PageHeader, Q, RunJobButton, Section, Stat } from "@/components/common";

const RULES = (r: any) => [
  { rule: "heavy_rain", text: `≥ ${r.heavy_rain_mm_3d} mm of rain in the next 3 days → hold transplanting/sowing and spraying.` },
  { rule: "dry_spell", text: `≥ ${r.dry_spell_days} consecutive dry days (< ${r.dry_day_mm} mm) with ET0 above ${r.dry_spell_et0} mm/day → irrigation likely needed.` },
  { rule: "heat", text: `Max temperature ≥ ${r.heat_tmax} °C → heat stress for tomato/chilli flowering.` },
  { rule: "wind", text: `Max wind ≥ ${r.spray_wind_kmh} km/h → spray drift; spray early or another day.` },
];

const short = (d: string) => fmtDate(d, { year: undefined });

export default function WeatherPage() {
  const q = useQuery({ queryKey: ["weather"], queryFn: () => api.get("/api/weather"), staleTime: 10 * 60_000 });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Weather"
        purpose="The next 16 days at the farm with a few simple field rules (rain, dry spells, heat, wind), and how this season's rain compares with normal. History is ERA5 reanalysis via Open-Meteo (~25 km grid, ~5 days behind); the forecast is fetched when the page opens and cached for 3 hours. Weather enters the price models only as backtested features - see the Forecast page for whether it helped."
        actions={<RunJobButton variant="outline" command="ingest" args={{ source: "weather" }} label="Update weather history" />}
      />
      <Q q={q} what="Loading weather">
        {(d: any) => (
          <>
            <Section
              title="Next 16 days"
              description={`Point ${d.point.lat.toFixed(4)} N, ${d.point.lon.toFixed(4)} E. ${d.forecast_meta?.fetched_at ? `Fetched ${fmtDateTime(d.forecast_meta.fetched_at)}${d.forecast_meta.from_cache ? " (cached)" : ""}.` : ""}`}
              help="Open-Meteo best-match forecast models. Rain bars show the expected amount; the tooltip adds the probability."
            >
              {d.forecast.length === 0 ? (
                <Banner level="warn" title="No forecast available">
                  Open-Meteo could not be reached and nothing is cached yet ({d.forecast_meta?.error}). The page works offline once one forecast has been fetched.
                </Banner>
              ) : (
                <>
                  {d.forecast_meta?.stale && <Banner level="warn" className="mb-3">Offline: showing the cached forecast from {fmtDateTime(d.forecast_meta.fetched_at)}.</Banner>}
                  <div className="grid gap-4 [&>*]:min-w-0 lg:grid-cols-2">
                    <div>
                      <div className="mb-1 text-xs text-[var(--chart-ink-2)]">Rain and ET0 (mm/day)</div>
                      <ResponsiveContainer width="100%" height={240}>
                        <ComposedChart data={d.forecast} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                          <CartesianGrid vertical={false} />
                          <XAxis dataKey="date" tickFormatter={short} stroke="var(--chart-axis)" minTickGap={16} />
                          <YAxis width={36} stroke="var(--chart-axis)" />
                          <Tooltip labelFormatter={(x) => fmtDate(x)} formatter={(v: any, n: any, p: any) => (n === "rain" ? [`${num(v, 1)} mm (${num(p.payload.rain_prob)}% chance)`, n] : [`${num(v, 1)} mm`, n])} />
                          <Legend />
                          <Bar dataKey="rain_mm" name="rain" fill={RAIN} radius={[4, 4, 0, 0]} isAnimationActive={false} />
                          <Line dataKey="et0" name="ET0 (water demand)" stroke={ET0} strokeWidth={2} dot={false} isAnimationActive={false} />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                    <div>
                      <div className="mb-1 text-xs text-[var(--chart-ink-2)]">Temperature (°C)</div>
                      <ResponsiveContainer width="100%" height={240}>
                        <LineChart data={d.forecast} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                          <CartesianGrid vertical={false} />
                          <XAxis dataKey="date" tickFormatter={short} stroke="var(--chart-axis)" minTickGap={16} />
                          <YAxis width={36} domain={["dataMin - 2", "dataMax + 2"]} stroke="var(--chart-axis)" />
                          <Tooltip labelFormatter={(x) => fmtDate(x)} formatter={(v: any) => `${num(v, 1)} °C`} />
                          <Legend />
                          <Line dataKey="tmax" name="max" stroke={HEAT} strokeWidth={2} dot={false} isAnimationActive={false} />
                          <Line dataKey="tmin" name="min" stroke={RAIN} strokeWidth={2} dot={false} isAnimationActive={false} />
                          <ReferenceLine y={d.rules.heat_tmax} stroke={CRITICAL} strokeDasharray="5 4" label={{ value: `${d.rules.heat_tmax} °C heat rule`, fill: CRITICAL, fontSize: 11, position: "insideTopRight" }} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </>
              )}
            </Section>
            <Section title="Field advisory (simple rules, not agronomic advice)" help="Rules of thumb applied to the forecast. Thresholds live in farm/ui/helpers.py (ADVISORY_RULES).">
              <div className="grid gap-3 md:grid-cols-2">
                {d.advisory.length === 0 && <p className="text-sm text-muted-foreground">No forecast, so no advisory.</p>}
                {d.advisory.map((a: any, i: number) => (
                  <div key={i} className={`flex gap-3 rounded-lg border p-3 text-sm ${a.level === "warning" ? "border-warn/60 bg-warn/10" : "bg-muted/40"}`}>
                    {a.level === "warning" ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn-foreground" /> : <Info className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />}
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{a.level} · {a.rule}</div>
                      {a.message}
                      {RULES(d.rules).find((r) => r.rule === a.rule) && <div className="mt-1 text-xs text-muted-foreground">Rule: {RULES(d.rules).find((r) => r.rule === a.rule)!.text}</div>}
                    </div>
                  </div>
                ))}
              </div>
              <details className="mt-3 text-sm">
                <summary className="cursor-pointer text-muted-foreground">All rules</summary>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">
                  {RULES(d.rules).map((r) => <li key={r.rule}>{r.text}</li>)}
                </ul>
              </details>
              {d.forecast.length > 0 && (
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-muted-foreground">Forecast table</summary>
                  <DataTable rows={d.forecast} cols={Object.keys(d.forecast[0]).map((k) => ({ key: k, label: k, align: k === "date" ? "left" : "right", render: k === "date" ? (r: any) => fmtDate(r.date, { weekday: "short", year: undefined }) : undefined }))} />
                </details>
              )}
            </Section>
            {d.history_source === "synthetic" && <Banner level="critical" title="SYNTHETIC weather history">Generated by `farm dev-synth`. Run the weather ingest for the real ERA5 record.</Banner>}
            {d.rain_vs_normal.length === 0 ? (
              <EmptyState title="No weather history on disk." action={{ command: "ingest", args: { source: "weather" }, label: "Fetch weather history (~35 requests)" }}>
                The Open-Meteo archive is free and needs about 35 requests the first time.
              </EmptyState>
            ) : (
              <>
                <p className="text-sm">{d.season_line}</p>
                <div className="grid grid-cols-3 gap-3">
                  {(() => {
                    const tot = d.rain_vs_normal.reduce((s: number, r: any) => s + (r.rain_mm || 0), 0);
                    const nrm = d.rain_vs_normal.reduce((s: number, r: any) => s + (r.normal_mm || 0), 0);
                    return (
                      <>
                        <Stat label="Rain, last 90 days" value={`${num(tot)} mm`} />
                        <Stat label="Normal (1991-2020)" value={`${num(nrm)} mm`} help="The monthly 1991-2020 average spread evenly over each month's days." />
                        <Stat label="Deficit / surplus" value={`${tot - nrm >= 0 ? "+" : ""}${num(tot - nrm)} mm`} sub={nrm ? `${tot / nrm - 1 >= 0 ? "+" : ""}${pct(tot / nrm - 1)}` : undefined} tone={tot < nrm * 0.75 ? "bad" : undefined} />
                      </>
                    );
                  })()}
                </div>
                <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
                  <Section title="Cumulative rain vs normal, last 90 days" description={`${fmtDate(d.rain_vs_normal[0].date)} – ${fmtDate(d.rain_vs_normal[d.rain_vs_normal.length - 1].date)} (last day with data)`}>
                    <ResponsiveContainer width="100%" height={240}>
                      <LineChart data={d.rain_vs_normal} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                        <CartesianGrid vertical={false} />
                        <XAxis dataKey="date" tickFormatter={short} stroke="var(--chart-axis)" minTickGap={30} />
                        <YAxis width={44} stroke="var(--chart-axis)" />
                        <Tooltip labelFormatter={(x) => fmtDate(x)} formatter={(v: any) => `${num(v)} mm`} />
                        <Legend />
                        <Line dataKey="cum_rain" name="actual" stroke={RAIN} strokeWidth={2} dot={false} isAnimationActive={false} />
                        <Line dataKey="cum_normal" name="normal" stroke={INK} strokeDasharray="5 4" strokeWidth={2} dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </Section>
                  <Section title="Daily rain, last 90 days (mm)">
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={d.rain_vs_normal} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                        <CartesianGrid vertical={false} />
                        <XAxis dataKey="date" tickFormatter={short} stroke="var(--chart-axis)" minTickGap={30} />
                        <YAxis width={36} stroke="var(--chart-axis)" />
                        <Tooltip labelFormatter={(x) => fmtDate(x)} formatter={(v: any) => `${num(v, 1)} mm`} />
                        <Bar dataKey="rain_mm" name="rain" fill={RAIN} radius={[2, 2, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </Section>
                </div>
                <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
                  <Section title="Season-to-date anomalies" help="Rain in each recent season (NE monsoon Oct-Dec, winter Jan-Feb, summer Mar-May, SW monsoon Jun-Sep) against the normal for the same days. The NE monsoon matters most here.">
                    <DataTable
                      rows={d.seasons}
                      cols={[
                        { key: "season", label: "season" },
                        { key: "start", label: "from", render: (r: any) => fmtDate(r.start) },
                        { key: "end", label: "to", render: (r: any) => fmtDate(r.end) },
                        { key: "rain_mm", label: "rain mm", align: "right", render: (r: any) => num(r.rain_mm) },
                        { key: "normal_mm", label: "normal mm", align: "right", render: (r: any) => num(r.normal_mm) },
                        { key: "pct", label: "vs normal", align: "right", render: (r: any) => <span className={r.pct < -0.25 ? "font-semibold text-destructive" : ""}>{r.pct >= 0 ? "+" : ""}{pct(r.pct)}</span> },
                      ]}
                    />
                  </Section>
                  <Section title="Monthly rain anomaly, last 24 months" help="log((rain + 1) / (normal + 1)): 0 = normal, +0.4 ≈ 50% above, −0.4 ≈ 33% below. Blue above normal, red below.">
                    <ResponsiveContainer width="100%" height={240}>
                      <BarChart data={d.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                        <CartesianGrid vertical={false} />
                        <XAxis dataKey="month" tickFormatter={(m) => fmtMonth(m)} stroke="var(--chart-axis)" minTickGap={24} />
                        <YAxis width={40} tickFormatter={(v) => v.toFixed(1)} stroke="var(--chart-axis)" />
                        <Tooltip labelFormatter={(m) => fmtMonth(m)} formatter={(v: any, _n: any, p: any) => [`${v.toFixed(2)} (rain ${num(p.payload.rain_mm)} mm)`, "anomaly"]} />
                        <ReferenceLine y={0} stroke={INK2} />
                        <Bar dataKey="rain_anom" radius={[2, 2, 0, 0]} isAnimationActive={false}>
                          {d.monthly.map((m: any, i: number) => <Cell key={i} fill={m.rain_anom >= 0 ? RAIN : WARNING} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </Section>
                </div>
              </>
            )}
            <HowToRead>
              <p>ET0 is how much water a well-watered field loses per day to sun and wind. When ET0 beats rain for days on end, the soil dries and crops need irrigation: roughly ET0 × crop coefficient − rain.</p>
              <p>The NE monsoon (Oct–Dec) brings most of this zone's rain. A weak one hits vegetable supply in Jan–May; the backtest checks whether that shows up in prices.</p>
            </HowToRead>
          </>
        )}
      </Q>
    </div>
  );
}
