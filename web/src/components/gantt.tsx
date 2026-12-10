import * as React from "react";
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { colorMap, CRITICAL, INK2, OTHER } from "@/lib/colors";
import { fmtDate, fmtMonth, num, rs } from "@/lib/format";

const day = (d: string) => new Date(`${d.slice(0, 10)}T00:00:00Z`).getTime();

function useWidth(ref: React.RefObject<HTMLDivElement>) {
  const [w, setW] = React.useState(800);
  React.useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver((e) => setW(e[0].contentRect.width));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

/** Plot x time chart (one row per plot; bars = plantings, hatched = growing, solid = harvest),
 *  coloured by crop: the 8 crops with the most acreage get fixed slots, the rest fold into grey "other". */
export function Gantt({ gantt, plots, mix, labour, cap }: { gantt: any[]; plots?: string[]; mix: any[]; labour?: any[]; cap?: number | null }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const width = useWidth(ref);
  const [hover, setHover] = React.useState<{ x: number; y: number; r: any } | null>(null);
  const top = [...mix].sort((a, b) => b.acres - a.acres).map((m) => m.crop);
  const colorKeys = top.slice(0, 8).sort();
  const colors = colorMap(colorKeys);
  const col = (c: string) => colors[c] ?? OTHER;
  const rows = plots?.length ? plots : Array.from(new Set(gantt.map((g) => g.plot))).sort();
  const t0 = Math.min(...gantt.map((g) => day(g.start)));
  const t1 = Math.max(...gantt.map((g) => day(g.end)));
  const left = 44, rowH = 18, pad = 4, topPad = 22;
  const W = Math.max(300, width) - left - 8;
  const x = (t: number) => left + ((t - t0) / Math.max(1, t1 - t0)) * W;
  const H = topPad + rows.length * rowH + 8;
  const months: number[] = [];
  const d0 = new Date(t0);
  for (let d = Date.UTC(d0.getUTCFullYear(), d0.getUTCMonth() + 1, 1); d <= t1; d = Date.UTC(new Date(d).getUTCFullYear(), new Date(d).getUTCMonth() + 1, 1)) months.push(d);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--chart-ink-2)]">
        {colorKeys.map((c) => (
          <span key={c} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: col(c) }} /> {c}
          </span>
        ))}
        {top.length > 8 && (
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: OTHER }} /> other ({top.slice(8).join(", ")})
          </span>
        )}
        <span className="inline-flex items-center gap-1.5">
          <svg width="14" height="12"><rect width="14" height="12" fill="url(#hatch-legend)" stroke={INK2} strokeWidth="0.5" /><defs><pattern id="hatch-legend" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="4" stroke={INK2} strokeWidth="1.5" /></pattern></defs></svg>
          growing
        </span>
        <span>solid = harvest window</span>
      </div>
      <div ref={ref} className="relative w-full" onMouseLeave={() => setHover(null)}>
        <svg width={Math.max(300, width)} height={H} role="img" aria-label="Planting calendar by plot">
          <defs>
            <pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <rect width="5" height="5" fill="var(--chart-surface)" fillOpacity="0.55" />
              <line x1="0" y1="0" x2="0" y2="5" stroke="var(--chart-surface)" strokeWidth="2" />
            </pattern>
          </defs>
          {months.map((m) => (
            <g key={m}>
              <line x1={x(m)} x2={x(m)} y1={topPad - 4} y2={H - 8} stroke="var(--chart-grid)" />
              <text x={x(m) + 3} y={12} fontSize={10} fill={INK2}>
                {fmtMonth(new Date(m)).replace(" 20", " '")}
              </text>
            </g>
          ))}
          {rows.map((p, i) => (
            <text key={p} x={0} y={topPad + i * rowH + rowH / 2 + 4} fontSize={11} fill={INK2}>
              {p}
            </text>
          ))}
          {gantt.map((g, i) => {
            const r = rows.indexOf(g.plot);
            if (r < 0) return null;
            const x0 = x(day(g.start)), x1 = x(day(g.end));
            const y = topPad + r * rowH + pad / 2;
            const w = Math.max(2, x1 - x0 - 1);
            return (
              <g key={i} onMouseMove={(e) => setHover({ x: e.nativeEvent.offsetX, y: e.nativeEvent.offsetY, r: g })}>
                <rect x={x0} y={y} width={w} height={rowH - pad} rx={3} fill={col(g.crop)} />
                {g.phase === "growing" && <rect x={x0} y={y} width={w} height={rowH - pad} rx={3} fill="url(#hatch)" />}
                {g.phase === "growing" && w > 46 && (
                  <text x={x0 + 4} y={y + rowH - pad - 4} fontSize={10} fill="var(--chart-ink)" style={{ pointerEvents: "none" }}>
                    {g.crop.length * 5.5 < w - 6 ? g.crop : g.crop.slice(0, Math.floor((w - 6) / 5.5))}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
        {hover && (
          <div className="pointer-events-none absolute z-10 rounded-md border bg-popover px-3 py-2 text-xs shadow-md" style={{ left: Math.min(hover.x + 12, width - 220), top: hover.y + 12 }}>
            <div className="font-semibold">{hover.r.plot}: {hover.r.crop}</div>
            <div>{hover.r.phase}: {fmtDate(hover.r.start)} → {fmtDate(hover.r.end)}</div>
            <div>expected margin {rs(hover.r.exp_margin)}</div>
          </div>
        )}
      </div>
      {labour && labour.length > 0 && (
        <div>
          <div className="mb-1 text-xs text-[var(--chart-ink-2)]">Labour load: acres being planted or harvested in the 14 days starting each day{cap ? ` (cap ${cap} acres, red dashed)` : ""}</div>
          <ResponsiveContainer width="100%" height={150}>
            <AreaChart data={labour.map((l) => ({ t: day(l.date), acres: l.acres }))} margin={{ top: 6, right: 8, left: left - 44, bottom: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="t" type="number" scale="time" domain={[t0, t1]} ticks={months} tickFormatter={(t) => fmtMonth(new Date(t))} stroke="var(--chart-axis)" />
              <YAxis width={44} tickFormatter={(v) => num(v, 1)} stroke="var(--chart-axis)" />
              <Tooltip labelFormatter={(t) => fmtDate(new Date(t as number))} formatter={(v: any) => [`${num(v, 2)} acres`, "load"]} />
              <Area dataKey="acres" stroke="var(--s1)" fill="var(--s1)" fillOpacity={0.2} strokeWidth={2} isAnimationActive={false} />
              {cap ? <ReferenceLine y={cap} stroke={CRITICAL} strokeDasharray="5 4" /> : null}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
