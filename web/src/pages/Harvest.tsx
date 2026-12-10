import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { RotateCcw } from "lucide-react";
import { api, qs } from "@/lib/api";
import { usePrefs } from "@/lib/context";
import { cropOptions, useCrops } from "@/lib/queries";
import { CRITICAL, cropColor, INK, INK2 } from "@/lib/colors";
import { fmtDate, fmtPrice, MONTHS, num, pct, priceIn, priceLabel, rs } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Banner, DataTable, Field, HowToRead, PageHeader, Q, Section, Stat, SyntheticNote } from "@/components/common";
import { CropPicker } from "@/components/crop-picker";

function useDebounced<T>(v: T, ms = 400): T {
  const [d, setD] = React.useState(v);
  React.useEffect(() => {
    const t = setTimeout(() => setD(v), ms);
    return () => clearTimeout(t);
  }, [v, ms]);
  return d;
}

function nextPlantDate(months: number[]): string {
  const now = new Date();
  const m = [...months].sort((a, b) => a - b);
  const cur = now.getMonth() + 1;
  const nm = m.find((x) => x > cur) ?? m[0];
  const y = now.getFullYear() + (nm <= cur ? 1 : 0);
  return `${y}-${String(nm).padStart(2, "0")}-01`;
}

export default function HarvestPage() {
  const { unit } = usePrefs();
  const crops = useCrops();
  const [sp, setSp] = useSearchParams();
  const crop = sp.get("crop") || "small_onion";
  const meta = crops.data?.crops.find((c: any) => c.crop === crop);
  const [plant, setPlant] = React.useState<string>("");
  const [irr, setIrr] = React.useState("flood");
  const [method, setMethod] = React.useState("blend");
  const [yieldO, setYieldO] = React.useState<string>("");
  const [costO, setCostO] = React.useState<string>("");
  React.useEffect(() => {
    const p0 = sp.get("plant");
    if (meta) setPlant(p0 && /^\d{4}-\d{2}-\d{2}/.test(p0) ? p0.slice(0, 10) : nextPlantDate(meta.planting_months));
    setYieldO("");
    setCostO("");
  }, [crop, meta?.crop]);
  const y = useDebounced(yieldO);
  const c = useDebounced(costO);
  const q = useQuery({
    queryKey: ["harvest", crop, plant, irr, method, y, c],
    queryFn: () => api.get(`/api/harvest${qs({ crop, plant, irrigation: irr, method, yield: y, cost: c })}`),
    enabled: !!plant,
    placeholderData: (p) => p,
  });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Harvest window"
        purpose="For one crop and planting date: when would it be harvested, and what did that harvest window pay in each past year? That spread of prices - not a single forecast - is the planner's evidence. With your yield and cost it becomes a range of margins per acre and per plot, including how often you would have lost money."
      />
      <div className="grid gap-3 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <Field label="Crop" help="Type any name, Tamil or alias.">
          <CropPicker options={cropOptions(crops.data?.crops)} value={[crop]} onChange={(v) => setSp({ crop: v[0] }, { replace: true })} />
        </Field>
        <Field label="Planting date" help="The harvest window is planting date + crop duration (minus the picking span for multi-picking crops), padded by 10 days each side." hint={meta && `Allowed months: ${meta.planting_months.map((m: number) => MONTHS[m - 1]).join(", ")}`}>
          <Input type="date" value={plant} onChange={(e) => setPlant(e.target.value)} />
        </Field>
        <Field label="Irrigation" help="Changes the yield (drip yields are mostly PLACEHOLDERS) and so the margin and breakeven.">
          <NativeSelect value={irr} onChange={(e) => setIrr(e.target.value)}>
            <option value="flood">flood (today)</option>
            <option value="drip">drip (planned)</option>
          </NativeSelect>
        </Field>
        <Field label="Price method" help="empirical = history only. forecast = the backtested forecast. blend (default) = 50/50. The forecast is only used where the harvest month is within the 9 tested months of the data's last month AND a model beat the baselines; otherwise it falls back to history and says so below.">
          <NativeSelect value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="blend">blend</option>
            <option value="empirical">empirical</option>
            <option value="forecast">forecast</option>
          </NativeSelect>
        </Field>
      </div>
      <Q q={q} what="Computing the distribution">
        {(d: any) => (
          <>
            <SyntheticNote synthetic={d.synthetic} />
            {!d.month_ok && <Banner level="warn">{MONTHS[new Date(d.plant).getMonth()]} is not one of this crop's planting months ({d.planting_months.map((m: number) => MONTHS[m - 1]).join(", ")}). The numbers are shown anyway; the planner would never pick it.</Banner>}
            <Section title="Your numbers (this page only)" help="Override yield and cost to see how sensitive the margin is. Nothing is saved; to change the catalog use the Crops page.">
              <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
                <Field label={`Yield (${d.defaults.yield_unit}/acre${d.multi_year ? "/yr" : ""}, ${irr})`} help="Default from config/crops.yaml (TNAU potentials are upper bounds).">
                  <Input type="number" min={0} step="any" placeholder={num(d.defaults.yield_units, 1)} value={yieldO} onChange={(e) => setYieldO(e.target.value)} />
                </Field>
                <Field label={d.multi_year ? "Recurring cost (Rs/acre/yr)" : "Cost (Rs/acre per planting)"} help="Every cash and labour cost of growing one acre once.">
                  <Input type="number" min={0} step={1000} placeholder={num(d.defaults.cost)} value={costO} onChange={(e) => setCostO(e.target.value)} />
                </Field>
                <Button variant="outline" className="self-end" onClick={() => { setYieldO(""); setCostO(""); }}>
                  <RotateCcw /> Defaults
                </Button>
              </div>
              {d.defaults.establishment_cost !== null && <p className="mt-2 text-xs text-muted-foreground">Establishment cost {rs(d.defaults.establishment_cost)}/acre (not overridable here).</p>}
            </Section>
            <div className="rounded-lg border bg-muted/40 px-4 py-3 text-sm">
              <b>Which model produced this:</b> <code className="rounded bg-card px-1.5 py-0.5 text-xs">{d.dist.price_model}</code> (method requested: {d.method}). Harvest window{" "}
              <b>{d.dist.harvest_from} – {d.dist.harvest_to}</b>, {d.dist.n_years} past years, price source {d.price_source}; farm-gate = modal × {d.farmgate_discount}.
              {d.dist.price_floor !== null && (
                <div className="mt-1">
                  Price floor <b>{fmtPrice(d.dist.price_floor, unit, d.unit)}</b> (MSP/FRP): {d.dist.n_floored} historical year(s) lifted to it.
                </div>
              )}
              {d.dist.price_model.startsWith("blend") || d.dist.price_model.startsWith("forecast") ? (
                <div className="mt-1 text-muted-foreground">The p10/median/p90 include the forecast; the per-year bars are history.</div>
              ) : null}
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="p10 price" value={fmtPrice(d.dist.p10, unit, d.unit)} help="1-in-10 bad harvest window." />
              <Stat label="Median price" value={fmtPrice(d.dist.median, unit, d.unit)} />
              <Stat label="p90 price" value={fmtPrice(d.dist.p90, unit, d.unit)} help="1-in-10 good harvest window." />
              <Stat label="Breakeven price" value={fmtPrice(d.breakeven, unit, d.unit)} help="Modal price at which revenue = cost for an acre with your yield and cost." sub={`${pct(d.dist.frac_below_breakeven)} of years below it`} />
              <Stat label={`Expected margin / acre ${d.multi_year ? "/ yr" : ""}`} value={rs(d.expected_margin)} tone={d.expected_margin < 0 ? "bad" : undefined} />
              <Stat label={`Per ${d.plot_acres}-acre plot`} value={rs(d.per_plot)} help="Expected margin for one typical plot (config/plots.yaml: ~0.3 acre)." />
              <Stat label="p10 margin / acre" value={rs(d.p10_margin)} tone={d.p10_margin < 0 ? "bad" : undefined} />
              <Stat label="P(loss)" value={pct(d.prob_loss)} help="Share of past years (or scenario weight) where this planting lost money." />
            </div>
            <div className="grid gap-5 [&>*]:min-w-0 lg:grid-cols-2">
              <Section title="Distribution of harvest-window prices" help="How many past years fell in each price band. Lines: p10 / median / p90 of the distribution and the breakeven (red).">
                {d.histogram.length ? (
                  <ResponsiveContainer width="100%" height={300}>
                    <BarChart data={d.histogram.map((b: any) => ({ ...b, mid: priceIn(b.mid, unit, d.unit), share: b.weight }))} margin={{ top: 24, right: 16, left: 0, bottom: 4 }} barCategoryGap={2}>
                      <CartesianGrid vertical={false} />
                      <XAxis dataKey="mid" type="number" domain={["dataMin", "dataMax"]} padding={{ left: 24, right: 24 }} tickFormatter={(v) => num(v)} stroke="var(--chart-axis)" label={{ value: priceLabel(unit, d.unit), position: "insideBottom", offset: -2, fill: INK2, fontSize: 11 }} />
                      <YAxis tickFormatter={(v) => pct(v)} width={44} stroke="var(--chart-axis)" />
                      <Tooltip formatter={(v: any, _n: any, p: any) => [`${pct(v)} of years (${p.payload.labels.join(", ")})`, `${num(priceIn(p.payload.from, unit, d.unit))} – ${num(priceIn(p.payload.to, unit, d.unit))}`]} labelFormatter={() => ""} />
                      <Bar dataKey="share" fill={cropColor(crop)} radius={[4, 4, 0, 0]} barSize={Math.max(8, 300 / d.histogram.length)} isAnimationActive={false} />
                      {[["p10", d.dist.p10], ["median", d.dist.median], ["p90", d.dist.p90]].map(([n, v]) => (
                        <ReferenceLine key={n as string} x={priceIn(v as number, unit, d.unit) ?? undefined} stroke={INK} strokeDasharray="4 3" label={{ value: n as string, position: "top", fill: INK, fontSize: 11 }} />
                      ))}
                      <ReferenceLine x={priceIn(d.breakeven, unit, d.unit) ?? undefined} stroke={CRITICAL} strokeWidth={2} label={{ value: "breakeven", position: "insideBottomRight", fill: CRITICAL, fontSize: 11 }} />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p className="text-sm text-muted-foreground">Too few distinct prices for a histogram ({d.yearly.length} value(s)); see the table.</p>
                )}
              </Section>
              <Section title="Harvest price by year (the evidence)" help="The median modal price in this harvest window in each past year (or each scenario). Red = below breakeven.">
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={d.yearly.map((r: any) => ({ ...r, p: priceIn(r.harvest_price, unit, d.unit) }))} margin={{ top: 16, right: 16, left: 0, bottom: 4 }}>
                    <CartesianGrid vertical={false} />
                    <XAxis dataKey="year_or_scenario" stroke="var(--chart-axis)" />
                    <YAxis tickFormatter={(v) => num(v)} width={56} stroke="var(--chart-axis)" />
                    <Tooltip formatter={(v: any, _n: any, p: any) => [`${num(v, unit === "kg" ? 1 : 0)} ${priceLabel(unit, d.unit)}; margin ${rs(p.payload.margin_per_acre)}/acre`, p.payload.year_or_scenario]} labelFormatter={() => ""} />
                    <Bar dataKey="p" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                      {d.yearly.map((r: any, i: number) => (
                        <Cell key={i} fill={r.below_breakeven ? CRITICAL : cropColor(crop)} />
                      ))}
                    </Bar>
                    <ReferenceLine y={priceIn(d.breakeven, unit, d.unit) ?? undefined} stroke={CRITICAL} strokeDasharray="5 4" label={{ value: "breakeven", position: "insideTopRight", fill: CRITICAL, fontSize: 11 }} />
                  </BarChart>
                </ResponsiveContainer>
              </Section>
            </div>
            <Section title="Per-year table" description={`Planting ${fmtDate(d.plant)}; margins use your yield and cost.`}>
              <DataTable
                rows={d.yearly}
                cols={[
                  { key: "year_or_scenario", label: "year / scenario" },
                  { key: "harvest_price", label: `harvest price (${priceLabel(unit, d.unit)})`, align: "right", render: (r: any) => num(priceIn(r.harvest_price, unit, d.unit), unit === "kg" ? 1 : 0) },
                  { key: "weight", label: "weight", align: "right", help: "Probability weight (equal for history; scenario probability otherwise)." },
                  { key: "margin_per_acre", label: "margin / acre", align: "right", render: (r: any) => <span className={r.margin_per_acre < 0 ? "text-destructive" : ""}>{rs(r.margin_per_acre)}</span> },
                  { key: "margin_per_plot", label: "margin / plot", align: "right", render: (r: any) => rs(r.margin_per_plot) },
                  { key: "below_breakeven", label: "below breakeven", render: (r: any) => (r.below_breakeven ? "yes" : "") },
                ]}
              />
            </Section>
            <HowToRead>
              <p>Each bar on the right is one past year: what the local mandis paid (median modal price) during the days this planting would have been harvested. The left chart groups those years into price bands.</p>
              <p>Margin per acre = yield × price × farm-gate factor − cost. With ten-odd years of history, one or two bad years move P(loss) a lot: treat it as "about 1 in 3", not as 33.3%.</p>
              <p>The planner does this for every crop and planting week, then staggers plantings so harvests land in different windows.</p>
            </HowToRead>
          </>
        )}
      </Q>
    </div>
  );
}
