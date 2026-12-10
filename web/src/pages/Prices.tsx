import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Area, CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, qs } from "@/lib/api";
import { usePrefs } from "@/lib/context";
import { cropOptions, useCrops } from "@/lib/queries";
import { cropColor, cropColors, CRITICAL, DASHES, INK2, OTHER } from "@/lib/colors";
import { fmtDate, fmtMonth, fmtPrice, MONTHS, num, priceIn, priceLabel } from "@/lib/format";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Banner, DataTable, EmptyState, Field, HowToRead, PageHeader, Q, Section, SyntheticNote } from "@/components/common";
import { CropLegend } from "@/components/gantt";
import { CropPicker } from "@/components/crop-picker";
import { cn } from "@/lib/utils";

/** Series are "commodity @ district": colour = the crop's colour, dash = the district. */
type Enc = { color: (series: string) => string; dash: (series: string) => string; legend: React.ReactNode };
function useEncoding(series: any[], cropOf: Record<string, string>, crops: string[]): Enc {
  return React.useMemo(() => {
    const colors = cropColors(crops);
    const names = Array.from(new Set(series.map((r) => r.series as string)));
    const dists = Array.from(new Set(names.map((n) => n.split(" @ ")[1] ?? ""))).sort();
    const comms = Array.from(new Set(names.map((n) => n.split(" @ ")[0])));
    const shownCrops = crops.filter((c) => comms.some((k) => cropOf[k] === c));
    const color = (n: string) => colors[cropOf[n.split(" @ ")[0]]] ?? OTHER;
    const dash = (n: string) => DASHES[Math.max(0, dists.indexOf(n.split(" @ ")[1] ?? "")) % DASHES.length];
    const legend = (
      <CropLegend
        crops={shownCrops}
        colors={colors}
        extra={
          dists.length > 1 ? (
            <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              {dists.map((d, i) => (
                <span key={d} className="inline-flex items-center gap-1">
                  <svg width="22" height="8" aria-hidden>
                    <line x1="0" y1="4" x2="22" y2="4" stroke="var(--chart-ink-2)" strokeWidth="2" strokeDasharray={DASHES[i % DASHES.length]} />
                  </svg>
                  {d}
                </span>
              ))}
            </span>
          ) : dists[0] ? (
            <span className="text-xs text-muted-foreground">{dists[0]}</span>
          ) : null
        }
      />
    );
    return { color, dash, legend };
  }, [series, cropOf, crops]);
}

function PriceChart({ series, unit, floors, band, enc }: { series: any[]; unit: "quintal" | "kg"; floors: { crop: string; floor: number }[]; band: boolean; enc: Enc }) {
  const names = React.useMemo(() => Array.from(new Set(series.map((r) => r.series as string))).sort(), [series]);
  const data = React.useMemo(() => {
    const byDate: Record<string, any> = {};
    series.forEach((r) => {
      const d = (byDate[r.date] ??= { date: r.date });
      d[r.series] = priceIn(r.modal_price, unit);
      if (r.min_price !== null && r.max_price !== null) d[`${r.series}__band`] = [priceIn(r.min_price, unit), priceIn(r.max_price, unit)];
    });
    return Object.values(byDate).sort((a: any, b: any) => (a.date < b.date ? -1 : 1));
  }, [series, unit]);
  return (
    <div className="space-y-3">
    {enc.legend}
    <ResponsiveContainer width="100%" height={360}>
      <ComposedChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="date" tickFormatter={(d) => fmtMonth(d)} minTickGap={40} stroke="var(--chart-axis)" />
        <YAxis tickFormatter={(v) => num(v)} width={64} stroke="var(--chart-axis)" label={{ value: priceLabel(unit), angle: -90, position: "insideLeft", fill: INK2, fontSize: 11 }} />
        <Tooltip
          labelFormatter={(d) => fmtDate(d)}
          formatter={(v: any, n: any) => (Array.isArray(v) ? [`${num(v[0], 1)} – ${num(v[1], 1)}`, `${String(n).replace("__band", "")} min–max`] : [num(v, unit === "kg" ? 1 : 0), n])}
        />
        {band &&
          names.map((n) => (
            <Area key={`${n}b`} dataKey={`${n}__band`} stroke="none" fill={enc.color(n)} fillOpacity={0.14} legendType="none" isAnimationActive={false} connectNulls />
          ))}
        {names.map((n) => (
          <Line key={n} dataKey={n} stroke={enc.color(n)} strokeDasharray={enc.dash(n)} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
        ))}
        {floors.map((f) => (
          <ReferenceLine key={f.crop} y={priceIn(f.floor, unit) ?? undefined} stroke={INK2} strokeDasharray="5 4" label={{ value: `${f.crop} price floor (MSP)`, fill: INK2, fontSize: 11, position: "insideTopRight" }} />
        ))}
      </ComposedChart>
    </ResponsiveContainer>
    </div>
  );
}

function ArrivalsChart({ series, enc }: { series: any[]; enc: Enc }) {
  const names = Array.from(new Set(series.map((r) => r.series as string))).sort();
  const byDate: Record<string, any> = {};
  series.forEach((r) => r.arrivals_tonnes !== null && ((byDate[r.date] ??= { date: r.date })[r.series] = r.arrivals_tonnes));
  const data = Object.values(byDate).sort((a: any, b: any) => (a.date < b.date ? -1 : 1));
  if (!data.length) return <p className="text-sm text-muted-foreground">No arrivals recorded for this selection (the quick ingest fetches prices only; use the full profile or Agmarknet exports for arrivals).</p>;
  return (
    <div className="space-y-3">
    {enc.legend}
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="date" tickFormatter={(d) => fmtMonth(d)} minTickGap={40} stroke="var(--chart-axis)" />
        <YAxis width={64} tickFormatter={(v) => num(v)} stroke="var(--chart-axis)" label={{ value: "tonnes", angle: -90, position: "insideLeft", fill: INK2, fontSize: 11 }} />
        <Tooltip labelFormatter={(d) => fmtDate(d)} formatter={(v: any) => `${num(v, 1)} t`} />
        {names.map((n) => (
          <Line key={n} dataKey={n} stroke={enc.color(n)} strokeDasharray={enc.dash(n)} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
        ))}
      </LineChart>
    </ResponsiveContainer>
    </div>
  );
}

function SeasonalChart({ rows, cropOf, crops }: { rows: any[]; cropOf: Record<string, string>; crops: string[] }) {
  const names = Array.from(new Set(rows.map((r) => r.commodity as string))).sort();
  const cc = cropColors(crops);
  const colors = Object.fromEntries(names.map((n) => [n, cc[cropOf[n]] ?? OTHER]));
  const shown = crops.filter((c) => names.some((n) => cropOf[n] === c));
  const data = Array.from({ length: 12 }, (_, i) => {
    const d: any = { month: MONTHS[i] };
    rows.filter((r) => r.month === i + 1).forEach((r) => (d[r.commodity] = r.index));
    return d;
  });
  return (
    <div className="space-y-3">
    <CropLegend crops={shown} colors={cc} />
    <ResponsiveContainer width="100%" height={260}>
      <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="month" stroke="var(--chart-axis)" />
        <YAxis domain={["auto", "auto"]} tickFormatter={(v) => v.toFixed(2)} width={48} stroke="var(--chart-axis)" />
        <Tooltip formatter={(v: any) => `${v.toFixed(2)} (${v >= 1 ? "+" : ""}${((v - 1) * 100).toFixed(0)}% vs the year)`} />
        <ReferenceLine y={1} stroke={INK2} strokeDasharray="3 3" />
        {names.map((n) => (
          <Line key={n} dataKey={n} stroke={colors[n]} strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
    </div>
  );
}

function ManualView({ v }: { v: any }) {
  const { unit } = usePrefs();
  const data = v.table.map((r: any) => ({ year: r.year, price: unit === "kg" ? r.price_rs_per_kg : r.price_rs_per_quintal }));
  return (
    <div className="space-y-3">
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="year" stroke="var(--chart-axis)" />
          <YAxis width={64} tickFormatter={(x) => num(x)} stroke="var(--chart-axis)" label={{ value: priceLabel(unit), angle: -90, position: "insideLeft", fill: INK2, fontSize: 11 }} />
          <Tooltip formatter={(x: any) => `${num(x)} ${priceLabel(unit)}`} />
          <Line type="stepAfter" dataKey="price" name={v.name} stroke={cropColor(v.crop)} strokeWidth={2} dot={{ r: 4 }} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
      <DataTable
        rows={v.table}
        cols={[
          { key: "year", label: "year" },
          { key: "price_rs_per_kg", label: "Rs/kg", align: "right", render: (r: any) => num(r.price_rs_per_kg, 0) },
          { key: "price_rs_per_quintal", label: "Rs/quintal", align: "right", render: (r: any) => num(r.price_rs_per_quintal, 0) },
          { key: "source_url", label: "source", render: (r: any) => r.source_url ? <a className="text-xs text-primary underline" href={r.source_url} target="_blank" rel="noreferrer">{r.source_url.split("/")[2]}</a> : "" },
          { key: "note", label: "note", render: (r: any) => <span className="text-xs">{r.note}</span> },
        ]}
      />
    </div>
  );
}

function YoyPivot({ rows, unit }: { rows: any[]; unit: "quintal" | "kg" }) {
  const series = Array.from(new Set(rows.map((r) => r.series))).sort();
  const years = Array.from(new Set(rows.map((r) => r.year))).sort();
  if (!rows.length) return <p className="text-sm text-muted-foreground">No rows.</p>;
  return (
    <div className="max-h-[420px] overflow-auto">
      <table className="tabular w-full text-sm">
        <thead className="sticky top-0 bg-card">
          <tr className="border-b text-xs text-muted-foreground">
            <th className="p-2 text-left font-medium">year</th>
            {series.map((s) => <th key={s} className="p-2 text-right font-medium">{s}</th>)}
          </tr>
        </thead>
        <tbody>
          {years.map((y) => (
            <tr key={y} className="border-b">
              <td className="p-2">{y}</td>
              {series.map((s) => {
                const r = rows.find((x) => x.series === s && x.year === y);
                if (!r) return <td key={s} className="p-2 text-right text-muted-foreground">–</td>;
                return (
                  <td key={s} className="p-2 text-right" title={`${r.days} days with prices`}>
                    {num(priceIn(r.median_modal, unit), unit === "kg" ? 1 : 0)}
                    {r.yoy_pct !== null && <span className={cn("ml-1 text-xs", r.yoy_pct < 0 ? "text-destructive" : "text-muted-foreground")}>{r.yoy_pct > 0 ? "+" : ""}{num(r.yoy_pct, 0)}%</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-xs text-muted-foreground">Median modal price per year ({priceLabel(unit)}) and the change from the year before.</p>
    </div>
  );
}

function MandiSections({ d, sel, unit }: { d: any; sel: string[]; unit: "quintal" | "kg" }) {
  const cropOf = React.useMemo(() => {
    const m: Record<string, string> = {};
    d.views.filter((v: any) => v.kind === "mandi").forEach((v: any) => (m[v.commodity] ??= v.crop));
    return m;
  }, [d.views]);
  const enc = useEncoding(d.series, cropOf, sel);
  return (

              <>
                <Section
                  title={`Modal price: ${d.commodities.join(", ")}`}
                  help="The modal price is the most common price of the day's lots. The shaded band is the day's min–max (shown for up to 4 series). Dashed red = legal price floor (MSP/FRP) where one exists."
                  description={d.series.length ? `${fmtDate(d.series[0].date)} – ${fmtDate(d.series[d.series.length - 1].date)}, ${priceLabel(unit)}` : undefined}
                >
                  {d.series.length ? (
                    <PriceChart
                      enc={enc}
                      series={d.series}
                      unit={unit}
                      band={new Set(d.series.map((r: any) => r.series)).size <= 4}
                      floors={d.views.filter((v: any) => v.kind === "mandi" && v.floor).map((v: any) => ({ crop: v.crop, floor: v.floor }))}
                    />
                  ) : (
                    <p className="text-sm text-muted-foreground">No rows for this selection; widen the dates or tick other districts.</p>
                  )}
                </Section>
                <Section title="Arrivals" help="Tonnes reaching the mandi. Price usually moves against arrivals: gluts push prices down.">
                  <ArrivalsChart series={d.series} enc={enc} />
                </Section>
                <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
                  <Section
                    title="Seasonal index"
                    help="Each month's typical price divided by that year's typical price, median across markets and years. 1.2 = usually 20% above the annual level. From reports/seasonality_index.csv."
                    description="Above 1 = usually dear that month; below 1 = usually cheap. Plant so the harvest lands in dear months - but remember everyone else can read this chart too."
                  >
                    {d.seasonal_index.length ? <SeasonalChart rows={d.seasonal_index} cropOf={cropOf} crops={sel} /> : <p className="text-sm text-muted-foreground">No seasonal index yet: run seasonality (a refresh does it).</p>}
                  </Section>
                  <Section title="Year over year" help="Median modal price per calendar year and the change from the year before. Big swings = a volatile crop (often a cobweb cycle).">
                    <YoyPivot rows={d.yoy} unit={unit} />
                  </Section>
                </div>
              </>
            
  );
}

export default function PricesPage() {
  const { unit } = usePrefs();
  const [sp, setSp] = useSearchParams();
  const crops = useCrops();
  const sel = (sp.get("crops") || "small_onion").split(",").filter(Boolean);
  const freq = sp.get("freq") || "monthly";
  // default to the two districts nearest the farm; the API ignores districts a crop has no rows for
  const districts = (sp.get("districts") ?? "Dindigul,Karur").split(",").filter(Boolean);
  const start = sp.get("start") || "";
  const end = sp.get("end") || "";
  const set = (k: string, v: string) => {
    const n = new URLSearchParams(sp);
    k === "districts" || v ? n.set(k, v) : n.delete(k);
    setSp(n, { replace: true });
  };
  const q = useQuery({
    queryKey: ["prices", sel.join(","), freq, districts.join(","), start, end],
    queryFn: () => api.get(`/api/prices${qs({ crops: sel, freq, districts, start, end })}`),
    placeholderData: (p) => p,
  });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Prices"
        purpose="The raw evidence: what mandis near the farm actually paid, day by day or month by month, with the day's min–max spread and the arrivals that drive it. The seasonal index shows which months are usually dear or cheap; the year-over-year table shows how much one year differs from the next. Crops without a mandi series show their hand-collected annual prices or placeholder scenarios instead."
      />
      <div className="grid gap-3 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <Field label="Crops (up to 8)" help="Type any name: English, Tamil, the key or an alias. Crops that share a mandi series (e.g. small onion and onion) show it once.">
          <CropPicker multiple options={cropOptions(crops.data?.crops)} value={sel} onChange={(v) => set("crops", v.join(","))} placeholder="add a crop" />
        </Field>
        <Field label="Frequency" help="daily = every trading day; monthly = median per month (smoother); long = the state-level monthly history back to 2006 (if ingested).">
          <div className="flex gap-1">
            {["daily", "monthly", "long"].map((f) => (
              <button key={f} className={cn("flex-1 rounded-md border px-2 py-1.5 text-sm", freq === f ? "border-primary bg-secondary font-medium" : "text-muted-foreground")} onClick={() => set("freq", f)} disabled={f === "long" && !q.data?.has_long_history}>
                {f}
              </button>
            ))}
          </div>
        </Field>
        <Field label="From" help="Start of the chart (the YoY table always uses every year).">
          <Input type="date" value={start} onChange={(e) => set("start", e.target.value)} />
        </Field>
        <Field label="To" help="End of the chart.">
          <Input type="date" value={end} onChange={(e) => set("end", e.target.value)} />
        </Field>
      </div>
      <Q q={q} what="Loading prices">
        {(d: any) => (
          <>
            <SyntheticNote synthetic={d.synthetic} />
            {!d.has_db && <EmptyState title="No database yet." action={{ command: "dev-synth", label: "Generate synthetic data" }}>Ingest prices on the Data page, or generate synthetic data to explore offline.</EmptyState>}
            {d.districts.length > 0 && (
              <Field label="Districts" help="District series are the median across that district's markets (CEDA stores one district average per day). Default: Dindigul and Karur, the nearest. None ticked = all districts (busy with many).">
                <div className="flex flex-wrap gap-x-4 gap-y-1.5">
                  {d.districts.map((x: string) => (
                    <label key={x} className="flex items-center gap-1.5 text-sm">
                      <Checkbox checked={districts.includes(x)} onCheckedChange={(c) => set("districts", (c ? [...districts, x] : districts.filter((y) => y !== x)).join(","))} />
                      {x}
                    </label>
                  ))}
                </div>
              </Field>
            )}
            {d.views
              .filter((v: any) => v.kind !== "mandi")
              .map((v: any) => (
                <Section key={v.crop} title={v.name} description={v.note}>
                  {v.kind === "manual" && <ManualView v={v} />}
                  {v.kind === "scenario" && (
                    <>
                      <Banner level="warn" className="mb-3">All scenario prices are PLACEHOLDERS: ask traders before trusting them.</Banner>
                      <DataTable rows={v.table} cols={Object.keys(v.table[0] ?? {}).map((k) => ({ key: k, label: k, align: typeof v.table[0][k] === "number" ? "right" : "left" }))} />
                    </>
                  )}
                  {v.kind === "mandi_no_rows" &&
                    (v.table.length ? (
                      <DataTable rows={v.table} maxRows={24} cols={[{ key: "month", label: "month", render: (r: any) => fmtMonth(r.month) }, { key: "modal_price", label: priceLabel(unit), align: "right", render: (r: any) => num(priceIn(r.modal_price, unit), 1) }]} />
                    ) : (
                      <EmptyState title="No rows yet for this crop's mandi series." action={{ command: "ingest", args: { source: "ceda", profile: "full" }, label: "Run a full ingest", confirm: { title: "Full CEDA ingest", body: <p>Tier C crops are only in the full profile. See the Data page for the request count first.</p> } }} />
                    ))}
                </Section>
              ))}
            {d.commodities.length > 0 && <MandiSections d={d} sel={sel} unit={unit} />}
            <HowToRead>
              <p>Prices are mandi (wholesale market) prices in Rs/quintal; switch to Rs/kg at the top. What you receive at the farm gate is lower (the planner uses 85% by default).</p>
              <p>District series come from the CEDA mirror (a district average) and from your Agmarknet uploads (per market). Synthetic data, when present, is labelled in red.</p>
              <p>CEDA has no onion variety split, so small onion is priced off the mixed onion series until you upload Agmarknet exports with a Small/Sambar variety.</p>
            </HowToRead>
          </>
        )}
      </Q>
    </div>
  );
}
