import * as React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowUpRight, CheckCircle2, CloudRain, Info, OctagonAlert } from "lucide-react";
import { api } from "@/lib/api";
import { useAttention, useCropMeta, useRecommend, useStatus } from "@/lib/queries";
import { cropColor, cropColors, RAIN } from "@/lib/colors";
import { fmtDate, fmtDateTime, MONTHS, num, pct, rs, TZ } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { CropChip, EmptyState, ErrorBox, Help, LinkText, Money, RunJobButton, Segmented, Skeleton } from "@/components/common";
import { RefreshPlan } from "@/components/refresh";
import { Gantt } from "@/components/gantt";

/* ------------------------------------------------------------------ layout helpers */

function Block({ title, help, aside, children, className, id }: {
  title: React.ReactNode; help?: React.ReactNode; aside?: React.ReactNode; children: React.ReactNode; className?: string; id?: string;
}) {
  return (
    <section id={id} className={cn("min-w-0 scroll-mt-16", className)} aria-labelledby={id ? `${id}-h` : undefined}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <h2 id={id ? `${id}-h` : undefined} className="flex items-center gap-1.5 text-xl font-semibold tracking-[-0.01em]">
          {title}
          {help && <Help>{help}</Help>}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

const todayLong = () =>
  new Date().toLocaleDateString("en-IN", { timeZone: TZ, weekday: "long", day: "numeric", month: "long", year: "numeric" });

const addDays = (iso: string, n: number) => {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
};

/** "1–22 Jan" for a planting window (both dates in one month), else "28 Jan – 4 Feb". */
function windowText(a: string, b: string) {
  const da = new Date(`${a}T00:00:00Z`), db = new Date(`${b}T00:00:00Z`);
  if (a === b) return `${da.getUTCDate()} ${MONTHS[da.getUTCMonth()]}`;
  if (da.getUTCMonth() === db.getUTCMonth()) return `${da.getUTCDate()}–${db.getUTCDate()} ${MONTHS[da.getUTCMonth()]}`;
  return `${da.getUTCDate()} ${MONTHS[da.getUTCMonth()]} – ${db.getUTCDate()} ${MONTHS[db.getUTCMonth()]}`;
}
function monthSpan(a: string, b: string) {
  const ma = MONTHS[Number(a.slice(5, 7)) - 1], mb = MONTHS[Number(b.slice(5, 7)) - 1];
  return a.slice(0, 7) === b.slice(0, 7) ? ma : `${ma}–${mb}`;
}

/* ------------------------------------------------------------------ 1. freshness strip */

function UpdateButton({ update }: { update: any }) {
  if (!update) return <Skeleton className="h-9 w-28" />;
  const quick = update.mode === "quick";
  return (
    <RunJobButton
      command={update.command}
      args={update.args}
      label="Update"
      confirm={{
        title: quick ? "Update: fetch new prices, then re-model" : "Update: re-model the data on disk",
        body: (
          <>
            <p className="rounded-md bg-muted px-3 py-2">
              <b>Why this one:</b> {update.why}.
            </p>
            <RefreshPlan profile="quick" skipIngest={!quick} />
          </>
        ),
        confirmLabel: quick ? "Fetch and re-model" : "Re-model",
      }}
    />
  );
}

function Freshness() {
  const st = useStatus();
  const att = useAttention();
  if (st.error) return <ErrorBox error={st.error} retry={() => st.refetch()} />;
  const s = st.data;
  const src = s?.data?.data_source;
  const synthetic = src === "synthetic" || src === "mixed";
  const stale = s?.staleness_days;
  const r = s?.refresh;
  const failed = r && !r.ok ? r.steps?.find((x: any) => x.status === "error")?.step : null;
  return (
    <div
      className={cn(
        "flex flex-col gap-3 rounded-lg border px-4 py-3 md:flex-row md:items-center md:gap-6",
        synthetic ? "border-destructive/40 bg-destructive/5" : "bg-card",
      )}
      aria-label="Data freshness"
    >
      {!s ? (
        <div className="flex flex-1 gap-4">
          <Skeleton className="h-5 w-28" />
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-5 w-56" />
        </div>
      ) : (
        <dl className="grid flex-1 grid-cols-2 gap-x-6 gap-y-2 text-sm md:flex md:flex-wrap md:items-center">
          <div className="col-span-2 flex items-center gap-2 md:col-span-1">
            <dt className="sr-only">Data source</dt>
            <dd>
              {synthetic ? (
                <span className="inline-flex items-center gap-1.5 rounded bg-destructive px-2 py-0.5 text-xs font-bold tracking-wide text-destructive-foreground">
                  <OctagonAlert className="h-3.5 w-3.5" /> SYNTHETIC DATA
                </span>
              ) : src === "real" ? (
                <span className="inline-flex items-center gap-1.5 font-semibold text-ok">
                  <CheckCircle2 className="h-4 w-4" /> Real mandi prices
                </span>
              ) : (
                <span className="font-semibold text-warn-foreground">No price data yet</span>
              )}
            </dd>
          </div>
          {s.data.latest_date && (
            <div>
              <dt className="text-xs text-muted-foreground">Newest price</dt>
              <dd className="num font-semibold">
                {fmtDate(s.data.latest_date)}{" "}
                <span className={cn("font-normal", stale > 450 ? "text-destructive" : stale > 60 ? "text-warn-foreground" : "text-muted-foreground")}>
                  ({num(stale)} days old)
                </span>
              </dd>
            </div>
          )}
          <div className="col-span-2 md:col-span-1">
            <dt className="text-xs text-muted-foreground">Last refresh</dt>
            <dd className="num">
              {r ? (
                <>
                  {fmtDateTime(r.finished_at)}:{" "}
                  {r.ok ? (
                    <span>every step worked in {num(r.seconds)} s</span>
                  ) : (
                    <Link to="/data#last-refresh" className="font-semibold text-destructive underline-offset-4 hover:underline">
                      failed at {failed ?? "a step"}
                    </Link>
                  )}
                </>
              ) : (
                <span className="text-muted-foreground">never run</span>
              )}
            </dd>
          </div>
        </dl>
      )}
      <div className="flex items-center gap-3 md:ml-auto">
        {att.data?.update && (
          <span className="hidden max-w-[22ch] text-xs leading-snug text-muted-foreground xl:block">
            {att.data.update.mode === "quick" ? "Fetches new prices first" : "Re-models what is on disk"}
          </span>
        )}
        <UpdateButton update={att.data?.update} />
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ 2. what to plant next */

/** Plant window (hatched) and harvest (solid) on a month ruler, same marks as the Plan Gantt. */
function MiniTimeline({ o, color }: { o: any; color: string }) {
  const t = (d: string) => new Date(`${d}T00:00:00Z`).getTime();
  const start = new Date(`${o.window_from.slice(0, 8)}01T00:00:00Z`).getTime();
  const endD = new Date(`${o.harvest_to}T00:00:00Z`);
  const end = Date.UTC(endD.getUTCFullYear(), endD.getUTCMonth() + 1, 1);
  const span = end - start;
  const X = (v: number) => ((v - start) / span) * 100;
  const months: number[] = [];
  for (let d = start; d < end; ) {
    months.push(d);
    const x = new Date(d);
    d = Date.UTC(x.getUTCFullYear(), x.getUTCMonth() + 1, 1);
  }
  const step = months.length > 8 ? 2 : 1;
  return (
    <div aria-hidden className="mt-2">
      <div className="relative h-2.5 rounded-sm bg-muted">
        <div
          className="absolute inset-y-0 rounded-sm"
          style={{
            left: `${X(t(o.window_from))}%`,
            width: `${Math.max(1, X(t(o.harvest_from)) - X(t(o.window_from)))}%`,
            background: `repeating-linear-gradient(135deg, ${color} 0 2px, transparent 2px 5px)`,
          }}
        />
        <div className="absolute inset-y-0 rounded-sm" style={{ left: `${X(t(o.harvest_from))}%`, width: `${Math.max(1.5, X(t(o.harvest_to)) - X(t(o.harvest_from)))}%`, background: color }} />
      </div>
      <div className="relative mt-0.5 h-3.5 text-[10.5px] text-muted-foreground">
        {months.map((m, i) =>
          i % step === 0 ? (
            <span key={m} className="absolute" style={{ left: `${X(m)}%` }}>
              {MONTHS[new Date(m).getUTCMonth()]}
            </span>
          ) : null,
        )}
      </div>
    </div>
  );
}

function OptionCard({ o, rank, soil, color }: { o: any; rank: number; soil: string; color: string }) {
  const meta = useCropMeta();
  const tamil = o.tamil ?? meta[o.crop]?.tamil;
  return (
    <li className="group relative rounded-lg border bg-card p-3.5 transition-colors hover:border-input md:p-4">
      <div className="flex items-start gap-3">
        <span className="num mt-0.5 w-5 shrink-0 text-sm font-semibold text-muted-foreground" aria-label={`Rank ${rank}`}>
          {rank}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
            <div className="min-w-0">
              <CropChip crop={o.crop} name={o.name} tamil={tamil} color={color} size="md" className="font-semibold" />
              <div className="mt-0.5 text-sm text-muted-foreground">
                Plant {windowText(o.window_from, o.window_to)}{o.window_from !== o.window_to ? ` (best ${windowText(o.plant, o.plant)})` : ""}, harvest {monthSpan(o.harvest_from, o.harvest_to)}
              </div>
            </div>
            <div className="sm:text-right">
              <div className="num text-lg font-semibold leading-tight">
                <Money v={o.exp_margin_per_plot} /> <span className="text-sm font-normal text-muted-foreground">per plot</span>
              </div>
              <div className="num text-xs text-muted-foreground">{rs(o.exp_margin_per_acre)} per acre, expected</div>
            </div>
          </div>
          <MiniTimeline o={o} color={color} />
          <p className="mt-1.5 text-sm leading-snug">{o.reason[0].toUpperCase() + o.reason.slice(1)}.</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
            <span className="num">
              <span className="text-muted-foreground">Bad year (p10) </span>
              <span className={cn("font-semibold", o.p10_per_plot < 0 && "text-destructive")}>{rs(o.p10_per_plot)}</span>
              <span className="text-muted-foreground"> per plot</span>
            </span>
            <span className="num">
              <span className="text-muted-foreground">Chance of loss </span>
              <span className={cn("font-semibold", o.prob_loss > 0.2 && "text-destructive")}>{o.prob_loss === null ? "–" : pct(o.prob_loss)}</span>
            </span>
            <Tooltip delayDuration={150}>
              <TooltipTrigger asChild>
                <button type="button" className="rounded border border-input px-1.5 py-0.5 text-muted-foreground hover:text-foreground">
                  {o.method}
                </button>
              </TooltipTrigger>
              <TooltipContent>Price model: {o.method_detail}.</TooltipContent>
            </Tooltip>
            {o.placeholder_costs && (
              <Link
                to={`/crops?crop=${o.crop}`}
                className="inline-flex items-center gap-1 rounded bg-warn/15 px-1.5 py-0.5 font-medium text-warn-foreground hover:underline"
                title="The cost per acre is an order-of-magnitude guess, not a sourced figure. Click to enter your own."
              >
                <AlertTriangle className="h-3 w-3" /> placeholder costs
              </Link>
            )}
            <Link
              to={`/harvest?crop=${o.crop}&plant=${o.plant}`}
              className="ml-auto inline-flex items-center gap-0.5 font-medium text-primary underline-offset-4 hover:underline"
              aria-label={`Evidence for ${o.name} planted ${o.plant} on ${soil} soil`}
            >
              Evidence <ArrowUpRight className="h-3 w-3" />
            </Link>
          </div>
        </div>
      </div>
    </li>
  );
}

const PLOSS: { value: number; label: string; hint: string }[] = [
  { value: 0.1, label: "≤ 10%", hint: "Only crops that lost money in at most 1 year in 10" },
  { value: 0.3, label: "≤ 30%", hint: "Drop crops that lost money in more than 3 years in 10" },
  { value: 1, label: "any", hint: "No downside filter: rank by expected margin only" },
];

function SoilLane({ soil, s, month, onLoosen, colors }: { soil: "red" | "clay"; s: any; month: string; onLoosen?: () => void; colors: Record<string, string> }) {
  const label = soil === "red" ? "Red soil" : "Clay";
  return (
    <div>
      <div className="mb-2 flex items-baseline gap-2">
        <span className={cn("inline-block h-2.5 w-2.5 self-center rounded-full", soil === "red" ? "bg-soil-red" : "bg-soil-clay")} aria-hidden />
        <h3 className="text-base font-semibold">{label}</h3>
        <span className="num text-sm text-muted-foreground">
          {s.n_plots} plots of {num(s.plot_acres, 1)} acre
        </span>
        <span className="num ml-auto text-xs text-muted-foreground">
          {s.considered} crops fit{s.filtered_out ? `, ${s.filtered_out} too risky` : ""}
        </span>
      </div>
      {s.options.length ? (
        <ol className="space-y-2.5">
          {s.options.map((o: any, i: number) => (
            <OptionCard key={o.crop} o={o} rank={i + 1} soil={soil} color={colors[o.crop] ?? cropColor(o.crop)} />
          ))}
        </ol>
      ) : (
        <div className="rounded-lg border border-dashed border-input bg-muted/40 p-4 text-sm">
          {s.considered ? (
            <>
              No crop for {label.toLowerCase()} in {month} passes the downside filter.{" "}
              {onLoosen && (
                <button className="font-medium text-primary underline-offset-4 hover:underline" onClick={onLoosen}>
                  Show all {s.considered}
                </button>
              )}
            </>
          ) : (
            <>No enabled crop can be planted on {label.toLowerCase()} in {month}.</>
          )}
        </div>
      )}
    </div>
  );
}

function PlantNextSkeleton() {
  return (
    <div className="grid gap-6 [&>*]:min-w-0 lg:grid-cols-2">
      {[0, 1].map((k) => (
        <div key={k} className="space-y-2.5">
          <Skeleton className="h-5 w-40" />
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      ))}
      <span className="sr-only" role="status">Ranking crops for the next three months...</span>
    </div>
  );
}

type Choice = { maxPloss: number; setMaxPloss: (v: number) => void; irr: string; setIrr: (v: string) => void; mi: number; setMi: (v: number) => void };

function useChoice(): Choice {
  const [maxPloss, setMaxPloss] = React.useState<number>(() => Number(localStorage.getItem("maxPloss") ?? 0.3));
  const [irr, setIrr] = React.useState<string>(() => localStorage.getItem("irrigation") ?? "flood");
  const [mi, setMi] = React.useState(0);
  return { maxPloss, setMaxPloss, irr, setIrr, mi, setMi };
}

const recParams = (c: Choice) => ({ months: 3, max_ploss: c.maxPloss >= 1 ? null : c.maxPloss, irrigation: c.irr });

/** One crop -> colour map for the whole Today page: the plant-next cards of the selected
 *  month first (in rank order), then the plan's crops by acreage. */
function useTodayColors(c: Choice): Record<string, string> {
  const rec = useRecommend(recParams(c));
  const plan = useQuery({ queryKey: ["plan"], queryFn: () => api.get("/api/plan") });
  return React.useMemo(() => {
    const order: string[] = [];
    // crops on the 90-day plan strip first (a handful), then the cards in rank order
    const today = new Date().toISOString().slice(0, 10), to = addDays(today, 90);
    const inView = new Set((plan.data?.gantt ?? []).filter((g: any) => g.end.slice(0, 10) >= today && g.start.slice(0, 10) <= to).map((g: any) => g.crop));
    [...(plan.data?.mix ?? [])].sort((a: any, b: any) => b.acres - a.acres).forEach((m: any) => inView.has(m.crop) && order.push(m.crop));
    const months = rec.data?.months ?? [];
    const cur = months[Math.min(c.mi, Math.max(0, months.length - 1))];
    if (cur) {
      const r = cur.soils.red.options, k = cur.soils.clay.options;
      for (let i = 0; i < Math.max(r.length, k.length); i++) [r[i], k[i]].forEach((o: any) => o && order.push(o.crop));
    }
    return cropColors(order);
  }, [rec.data, plan.data, c.mi]);
}

function PlantNext({ choice, colors }: { choice: Choice; colors: Record<string, string> }) {
  const { maxPloss, setMaxPloss, irr, setIrr, mi, setMi } = choice;
  const q = useRecommend(recParams(choice));
  const setP = (v: number) => {
    localStorage.setItem("maxPloss", String(v));
    setMaxPloss(v);
  };
  const setI = (v: string) => {
    localStorage.setItem("irrigation", v);
    setIrr(v);
  };
  const d = q.data;
  const months = d?.months ?? [];
  const cur = months[Math.min(mi, Math.max(0, months.length - 1))];
  return (
    <Block
      id="plant-next"
      title="What should I plant next?"
      help="For each of the next three planting months: every enabled crop that can go in that soil, scored like the optimiser scores a planting (the harvest-window price in every past year, blended with the tested forecast where it applies, times yield, minus cost). Ranked by expected margin; the filter drops crops that lost money too often."
      aside={
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            Chance of loss
            <Segmented label="Maximum chance of loss" value={maxPloss} onChange={setP} options={PLOSS} size="sm" />
          </label>
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            Water
            <Segmented label="Irrigation" value={irr} onChange={setI} options={[{ value: "flood", label: "flood" }, { value: "drip", label: "drip" }]} size="sm" />
          </label>
        </div>
      }
    >
      {q.error ? (
        <ErrorBox error={q.error} retry={() => q.refetch()} />
      ) : !d ? (
        <PlantNextSkeleton />
      ) : !d.has_db ? (
        <EmptyState title="No prices to rank crops with yet." action={{ command: "dev-synth", label: "Generate synthetic data" }}>
          Generate synthetic data to see how this works offline, or fetch real prices on the Data page.
        </EmptyState>
      ) : (
        <div className={cn("space-y-4 transition-opacity", q.isFetching && "opacity-60")}>
          <div className="flex flex-wrap items-center gap-3">
            <div role="tablist" aria-label="Planting month" className="flex gap-1 border-b">
              {months.map((m: any, i: number) => {
                const top = m.soils.red.options[0] ?? m.soils.clay.options[0];
                const on = i === mi;
                return (
                  <button
                    key={m.month}
                    role="tab"
                    aria-selected={on}
                    onClick={() => setMi(i)}
                    className={cn(
                      "-mb-px border-b-2 px-3 pb-2 pt-1 text-left transition-colors",
                      on ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground",
                    )}
                  >
                    <div className="text-base font-semibold">{m.label}</div>
                    {top && <div className="text-xs">top pick: {top.name.split(" (")[0].split(" / ")[0]}</div>}
                  </button>
                );
              })}
            </div>
            {d.synthetic && (
              <span className="inline-flex items-center gap-1.5 text-sm font-medium text-destructive">
                <OctagonAlert className="h-4 w-4" /> Ranked on synthetic prices: a demonstration, not advice.
              </span>
            )}
          </div>
          {cur && (
            <div className="grid gap-6 [&>*]:min-w-0 lg:grid-cols-2" role="tabpanel">
              <SoilLane colors={colors} soil="red" s={cur.soils.red} month={cur.label} onLoosen={maxPloss < 1 ? () => setP(1) : undefined} />
              <SoilLane colors={colors} soil="clay" s={cur.soils.clay} month={cur.label} onLoosen={maxPloss < 1 ? () => setP(1) : undefined} />
            </div>
          )}
          <p className="text-xs text-muted-foreground">
            Margins are per planting after a {pct(0.85)} farm-gate factor, {irr} irrigation. The planting window is every week within 10% of the best
            week. {d.forecast_origin ? `Forecast origin ${d.forecast_origin}.` : "No forecast loaded: history only."} Computed in {num(d.cached, 1)} s.
          </p>
        </div>
      )}
    </Block>
  );
}

/* ------------------------------------------------------------------ 3. current plan in brief */

function PlanBrief({ colors }: { colors: Record<string, string> }) {
  const q = useQuery({ queryKey: ["plan"], queryFn: () => api.get("/api/plan") });
  const st = useStatus();
  const today = st.data?.today ?? new Date().toISOString().slice(0, 10);
  const to = addDays(today, 90);
  return (
    <Block id="plan-brief" title="The plan, next 90 days" aside={<LinkText to="/plan">Open the full plan</LinkText>}>
      {q.error ? (
        <ErrorBox error={q.error} retry={() => q.refetch()} />
      ) : !q.data ? (
        <Skeleton className="h-64" />
      ) : !q.data.rows.length ? (
        <EmptyState title="No planting plan yet." action={{ command: "simulate", label: "Run the optimiser" }}>
          The optimiser assigns crops to all 30 plots for the next 12 months and simulates the margin against every past year.
        </EmptyState>
      ) : (
        <PlanBriefBody d={q.data} today={today} to={to} colors={colors} />
      )}
    </Block>
  );
}

function PlanBriefBody({ d, today, to, colors }: { d: any; today: string; to: string; colors: Record<string, string> }) {
  const meta = useCropMeta();
  const m = d.metrics;
  const soon = d.rows.filter((r: any) => r.plant.slice(0, 10) >= today && r.plant.slice(0, 10) <= to);
  const byDate: Record<string, any[]> = {};
  soon.forEach((r: any) => (byDate[r.plant.slice(0, 10)] ??= []).push(r));
  const dates = Object.keys(byDate).sort().slice(0, 5);
  return (
    <div className="rounded-lg border bg-card">
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-t-lg border-b bg-border md:grid-cols-4">
        {[
          { label: "Expected margin, 12 months", v: <Money v={m.expected_margin} />, help: "Average total margin of the whole calendar over every simulated year." },
          { label: "Bad year (p10)", v: <Money v={m.p10_margin} className={m.p10_margin < 0 ? "text-destructive" : ""} />, help: "1-in-10 bad year for the whole farm." },
          { label: "Chance of a loss", v: pct(m.prob_loss, 1), help: "Share of simulated years with a negative total margin." },
          { label: "Cash to keep aside", v: <Money v={m.max_drawdown_mean} />, help: "Average deepest cash hole before harvest income arrives (max drawdown)." },
        ].map((x, i) => (
          <div key={i} className="bg-card px-4 py-3">
            <div className="flex items-center gap-1 text-xs text-muted-foreground">
              {x.label}
              <Help>{x.help}</Help>
            </div>
            <div className="num mt-0.5 text-xl font-semibold tracking-tight">{x.v}</div>
          </div>
        ))}
      </div>
      <div className="grid gap-6 p-4 lg:grid-cols-[minmax(0,1fr)_300px] md:p-5">
        <div className="min-w-0">
          <Gantt gantt={d.gantt} mix={d.mix} plots={d.plots?.map((p: any) => p.id)} from={today} to={to} rowH={13} compact colors={colors} />
        </div>
        <div>
          <h3 className="mb-2 text-sm font-semibold">Coming plantings</h3>
          {dates.length ? (
            <ol className="space-y-2.5">
              {dates.map((dt) => {
                const crops = Array.from(new Set(byDate[dt].map((r) => r.crop)));
                return (
                  <li key={dt} className="text-sm">
                    <div className="num font-semibold">{fmtDate(dt, { year: undefined, weekday: "short" })}</div>
                    {crops.map((c) => (
                      <div key={c} className="flex items-baseline gap-2">
                        <CropChip crop={c} name={meta[c]?.name} tamil={meta[c]?.tamil} color={colors[c] ?? cropColor(c)} className="text-sm" hideTamil />
                        <span className="num text-xs text-muted-foreground">
                          {byDate[dt].filter((r) => r.crop === c).map((r) => r.plot).join(", ")}
                        </span>
                      </div>
                    ))}
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="text-sm text-muted-foreground">Nothing to plant in the next 90 days. The plan starts {fmtDate(d.start)}.</p>
          )}
          <p className="mt-3 text-xs text-muted-foreground">
            {m.n_plantings} plantings from {fmtDate(d.start)}, price method {m.price_method}.
          </p>
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ 4. needs your attention */

const CONFIRMS: Record<string, (a: any) => { title: string; body: React.ReactNode; confirmLabel?: string }> = {
  "ingest-quick": () => ({ title: "Quick CEDA ingest", body: <RefreshPlan profile="quick" />, confirmLabel: "Start ingest" }),
  update: (a) => ({ title: "Update", body: <RefreshPlan profile="quick" skipIngest={!!a.args?.skip_ingest} />, confirmLabel: "Start" }),
};

function Attention() {
  const q = useAttention();
  return (
    <Block id="attention" title="Needs your attention">
      {q.error ? (
        <ErrorBox error={q.error} retry={() => q.refetch()} />
      ) : !q.data ? (
        <div className="space-y-2">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : !q.data.items.length ? (
        <div className="flex items-center gap-3 rounded-lg border bg-card p-4 text-sm">
          <CheckCircle2 className="h-5 w-5 text-ok" /> Nothing needs your attention: real data, no failed jobs, no weather warning.
        </div>
      ) : (
        <ul className="divide-y rounded-lg border bg-card">
          {q.data.items.map((it: any) => {
            const Icon = it.level === "critical" ? OctagonAlert : it.level === "warn" ? AlertTriangle : Info;
            return (
              <li key={it.key} className="flex gap-3 p-4">
                <Icon className={cn("mt-0.5 h-5 w-5 shrink-0", it.level === "critical" ? "text-destructive" : it.level === "warn" ? "text-warn-foreground" : "text-muted-foreground")} />
                <div className="min-w-0 flex-1">
                  <div className="font-semibold leading-snug">{it.title}</div>
                  <p className="mt-0.5 text-sm leading-snug text-muted-foreground">{it.detail}</p>
                  {(it.action || it.link) && (
                    <div className="mt-2.5 flex flex-wrap items-center gap-3">
                      {it.action && (
                        <RunJobButton
                          size="sm"
                          variant={it.level === "critical" ? "default" : "outline"}
                          command={it.action.command}
                          args={it.action.args}
                          label={it.action.label}
                          confirm={it.action.confirm ? CONFIRMS[it.action.confirm]?.(it.action) : undefined}
                        />
                      )}
                      {it.link && <LinkText to={it.link.to}>{it.link.label}</LinkText>}
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Block>
  );
}

/* ------------------------------------------------------------------ 5. weather now */

function WeatherNow() {
  const q = useQuery({ queryKey: ["weather"], queryFn: () => api.get("/api/weather"), staleTime: 10 * 60_000 });
  const d = q.data;
  const days = (d?.forecast ?? []).slice(0, 7);
  const maxRain = Math.max(10, ...days.map((x: any) => x.rain_mm ?? 0));
  const s = d?.season;
  return (
    <Block id="weather-now" title="Weather at the farm" aside={<LinkText to="/weather">Weather page</LinkText>}>
      {q.error ? (
        <ErrorBox error={q.error} retry={() => q.refetch()} />
      ) : !d ? (
        <Skeleton className="h-48" />
      ) : (
        <div className="rounded-lg border bg-card p-4">
          {days.length ? (
            <>
              <div className="scroll-x">
                <ol className="grid min-w-[420px] grid-cols-7 gap-1 text-center">
                  {days.map((x: any) => {
                    const dt = new Date(`${x.date.slice(0, 10)}T00:00:00+05:30`);
                    return (
                      <li key={x.date} className="rounded-md px-1 py-2">
                        <div className="text-xs font-semibold">{dt.toLocaleDateString("en-IN", { timeZone: TZ, weekday: "short" })}</div>
                        <div className="num text-[11px] text-muted-foreground">{dt.toLocaleDateString("en-IN", { timeZone: TZ, day: "numeric", month: "short" })}</div>
                        <div className="num mt-1.5 text-sm font-semibold">{num(x.tmax)}°</div>
                        <div className="num text-xs text-muted-foreground">{num(x.tmin)}°</div>
                        <div className="mx-auto mt-2 flex h-10 w-3 items-end rounded-sm bg-muted" title={`${num(x.rain_mm, 1)} mm rain`}>
                          <div className="w-full rounded-sm" style={{ height: `${Math.min(100, ((x.rain_mm ?? 0) / maxRain) * 100)}%`, background: RAIN }} />
                        </div>
                        <div className="num mt-1 text-[11px]">{num(x.rain_mm, x.rain_mm > 0 && x.rain_mm < 10 ? 1 : 0)} mm</div>
                      </li>
                    );
                  })}
                </ol>
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                Open-Meteo forecast{d.forecast_meta?.fetched_at ? `, fetched ${fmtDateTime(d.forecast_meta.fetched_at)}` : ""}
                {d.forecast_meta?.stale ? " (offline: last cached copy)" : ""}. Temperatures in °C, rain in mm per day.
              </p>
            </>
          ) : (
            <div className="flex items-start gap-3 text-sm">
              <CloudRain className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" />
              <div>
                <div className="font-medium">No 7-day forecast: Open-Meteo could not be reached and nothing is cached.</div>
                <div className="text-muted-foreground">It loads by itself when the computer is online; the Weather page retries every 10 minutes.</div>
              </div>
            </div>
          )}
          <div className="mt-4 border-t pt-3">
            {s ? (
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="text-sm text-muted-foreground">{s.season}, to {fmtDate(s.end, { year: undefined })}</span>
                <span className="num text-xl font-semibold">{num(s.rain_mm)} mm</span>
                <span className="num text-sm text-muted-foreground">vs {num(s.normal_mm)} mm normal</span>
                <span className={cn("num text-sm font-semibold", s.pct < -0.2 ? "text-warn-foreground" : s.pct > 0.2 ? "text-ok" : "text-foreground")}>
                  {s.pct >= 0 ? "+" : "−"}
                  {Math.abs(Math.round(s.pct * 100))}% {s.pct >= 0 ? "above" : "below"} normal
                </span>
                {d.history_source === "synthetic" && <Badge variant="critical">synthetic weather</Badge>}
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">{d.season_line}</p>
            )}
          </div>
        </div>
      )}
    </Block>
  );
}

/* ------------------------------------------------------------------ page */

export default function TodayPage() {
  const choice = useChoice();
  const colors = useTodayColors(choice);
  return (
    <div className="space-y-9">
      <div>
        <div className="mb-4 flex flex-wrap items-baseline gap-x-3">
          <h1 className="text-2xl font-semibold tracking-[-0.01em] md:text-3xl">Today</h1>
          <span className="text-sm text-muted-foreground">{todayLong()}</span>
        </div>
        <Freshness />
      </div>
      <PlantNext choice={choice} colors={colors} />
      <PlanBrief colors={colors} />
      <div className="grid gap-9 [&>*]:min-w-0 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <Attention />
        <WeatherNow />
      </div>
    </div>
  );
}

