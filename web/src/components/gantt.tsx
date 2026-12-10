import * as React from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ACCENT, cropColors, CRITICAL, INK2, OTHER } from "@/lib/colors";
import { fmtDate, fmtMonth, num, rs } from "@/lib/format";
import { shortName, useCropMeta } from "@/lib/queries";
import { CropChip } from "@/components/common";

const day = (d: string) => new Date(`${d.slice(0, 10)}T00:00:00Z`).getTime();
const DAY = 86_400_000;

export function useWidth(ref: React.RefObject<HTMLDivElement>, initial = 800) {
  const [w, setW] = React.useState(initial);
  React.useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver((e) => setW(e[0].contentRect.width));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

/** Legend: one chip per crop (English + Tamil), in the chart's colour order. */
export function CropLegend({ crops, colors, extra }: { crops: string[]; colors: Record<string, string>; extra?: React.ReactNode }) {
  const meta = useCropMeta();
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5">
      {crops.map((c) => (
        <CropChip key={c} crop={c} name={meta[c]?.name} tamil={meta[c]?.tamil} color={colors[c] ?? OTHER} />
      ))}
      {extra}
    </div>
  );
}

/** Plot x time chart (one row per plot; bars = plantings, hatched = growing, solid = harvest),
 *  coloured by crop with the stable crop colours (lib/colors). ``from``/``to`` clip the time
 *  axis (Today shows the next 90 days); ``labour`` adds the labour-load chart underneath. */
export function Gantt({ gantt, plots, mix, labour, cap, from, to, rowH = 18, compact = false, colors: given }: {
  gantt: any[]; plots?: string[]; mix: any[]; labour?: any[]; cap?: number | null; from?: string; to?: string; rowH?: number; compact?: boolean;
  /** a page-wide crop -> colour map (Today shares one between the cards and this chart) */
  colors?: Record<string, string>;
}) {
  const ref = React.useRef<HTMLDivElement>(null);
  const width = useWidth(ref);
  const meta = useCropMeta();
  const [hover, setHover] = React.useState<{ x: number; y: number; r: any } | null>(null);
  const t0 = from ? day(from) : Math.min(...gantt.map((g) => day(g.start)));
  const t1 = to ? day(to) : Math.max(...gantt.map((g) => day(g.end)));
  const shown = gantt.filter((g) => day(g.end) >= t0 && day(g.start) <= t1);
  const byAcres = [...mix].sort((a, b) => b.acres - a.acres).map((m) => m.crop as string);
  const inView = Array.from(new Set(shown.map((g) => g.crop as string)));
  const order = [...byAcres.filter((c) => inView.includes(c)), ...inView.filter((c) => !byAcres.includes(c))];
  const colors = given ?? cropColors(order);
  const col = (c: string) => colors[c] ?? OTHER;
  const rows = plots?.length ? plots : Array.from(new Set(gantt.map((g) => g.plot))).sort();
  const minW = compact ? 520 : 640;
  const W0 = Math.max(minW, width);
  const left = 40, pad = 4, topPad = 20;
  const W = W0 - left - 6;
  const x = (t: number) => left + ((Math.min(Math.max(t, t0), t1) - t0) / Math.max(1, t1 - t0)) * W;
  const H = topPad + rows.length * rowH + 6;
  const months: number[] = [];
  const d0 = new Date(t0);
  for (let d = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1); d <= t1; d = Date.UTC(new Date(d).getUTCFullYear(), new Date(d).getUTCMonth() + 1, 1)) months.push(d);
  const labelOf = (c: string) => shortName(meta[c]?.name, c);
  return (
    <div className="space-y-3">
      <CropLegend
        crops={order}
        colors={colors}
        extra={
          <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
            <svg width="16" height="10" aria-hidden>
              <defs>
                <pattern id="hatch-legend" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                  <line x1="0" y1="0" x2="0" y2="4" stroke={INK2} strokeWidth="1.4" />
                </pattern>
              </defs>
              <rect width="16" height="10" rx="2" fill="url(#hatch-legend)" stroke={INK2} strokeWidth="0.6" />
            </svg>
            growing, solid = harvest
          </span>
        }
      />
      <div ref={ref} className="scroll-x relative w-full" onMouseLeave={() => setHover(null)}>
        <svg width={W0} height={H} role="img" aria-label="Planting calendar by plot" className="block">
          <defs>
            <pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="5" height="5" fill="var(--hatch)" />
              <line x1="0" y1="0" x2="0" y2="5" stroke="var(--chart-surface)" strokeWidth="2" />
            </pattern>
          </defs>
          {months.map((m) => (
            <g key={m}>
              <line x1={x(m)} x2={x(m)} y1={topPad - 4} y2={H - 4} stroke="var(--chart-grid)" />
              <text x={x(m) + 3} y={12} fontSize={11} fill={INK2}>
                {fmtMonth(new Date(m)).replace(" 20", " '")}
              </text>
            </g>
          ))}
          {rows.map((p, i) => (
            <text key={p} x={0} y={topPad + i * rowH + rowH / 2 + 4} fontSize={11} fill={INK2} className="tabular">
              {p}
            </text>
          ))}
          {shown.map((g, i) => {
            const r = rows.indexOf(g.plot);
            if (r < 0) return null;
            const x0 = x(day(g.start)), x1 = x(day(g.end) + DAY);
            const y = topPad + r * rowH + pad / 2;
            const w = Math.max(2, x1 - x0 - 2);
            const h = rowH - pad;
            const name = labelOf(g.crop);
            const fits = Math.floor((w - 6) / 6);
            return (
              <g
                key={i}
                onMouseMove={(e) => setHover({ x: e.nativeEvent.offsetX, y: e.nativeEvent.offsetY, r: g })}
                tabIndex={0}
                onFocus={() => setHover({ x: x0, y: y + h, r: g })}
                onBlur={() => setHover(null)}
                aria-label={`${g.plot}: ${name}, ${g.phase} ${fmtDate(g.start)} to ${fmtDate(g.end)}`}
              >
                <rect x={x0} y={y} width={w} height={h} rx={3} fill={col(g.crop)} />
                {g.phase === "growing" && <rect x={x0} y={y} width={w} height={h} rx={3} fill="url(#hatch)" />}
                {g.phase === "growing" && fits >= 4 && (
                  <text x={x0 + 4} y={y + h - 4} fontSize={10.5} fontWeight={600} fill="var(--chart-ink)" style={{ pointerEvents: "none" }}>
                    {name.length <= fits ? name : name.slice(0, fits - 1) + "…"}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        {hover && (
          <div className="pointer-events-none absolute z-10 rounded-md border bg-popover px-3 py-2 text-xs shadow-md" style={{ left: Math.max(0, Math.min(hover.x + 12, width - 230)), top: hover.y + 12 }}>
            <div className="font-semibold">
              {hover.r.plot}: {labelOf(hover.r.crop)} <span lang="ta" className="ta font-normal text-muted-foreground">{meta[hover.r.crop]?.tamil}</span>
            </div>
            <div className="tabular">
              {hover.r.phase}: {fmtDate(hover.r.start)} to {fmtDate(hover.r.end)}
            </div>
            <div className="tabular">expected margin {rs(hover.r.exp_margin)} on this plot</div>
          </div>
        )}
      </div>
      {!compact && labour && labour.length > 0 && (
        <div>
          <div className="mb-1 text-xs text-muted-foreground">
            Labour load: acres being planted or harvested in the 14 days starting each day{cap ? ` (cap ${cap} acres, dashed)` : ""}
          </div>
          <ResponsiveContainer width="100%" height={150}>
            <AreaChart data={labour.map((l) => ({ t: day(l.date), acres: l.acres }))} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="t" type="number" scale="time" domain={[t0, t1]} ticks={months} tickFormatter={(t) => fmtMonth(new Date(t))} stroke="var(--chart-axis)" />
              <YAxis width={44} tickFormatter={(v) => num(v, 1)} stroke="var(--chart-axis)" />
              <Tooltip labelFormatter={(t) => fmtDate(new Date(t as number))} formatter={(v: any) => [`${num(v, 2)} acres`, "load"]} />
              <Area dataKey="acres" stroke={ACCENT} fill={ACCENT} fillOpacity={0.15} strokeWidth={2} isAnimationActive={false} />
              {cap ? <ReferenceLine y={cap} stroke={CRITICAL} strokeDasharray="5 4" /> : null}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
