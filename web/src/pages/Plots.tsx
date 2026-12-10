import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Save, Trash2, Undo2 } from "lucide-react";
import { api } from "@/lib/api";
import { cropColors, OTHER } from "@/lib/colors";
import { shortName, useCropMeta } from "@/lib/queries";
import { CropLegend } from "@/components/gantt";
import { fmtDate, num } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Banner, Field, PageHeader, Q, Section } from "@/components/common";
import { cn } from "@/lib/utils";

type Row = { id: string; acres: number | string; soil: string; water_source: string; notes: string };

function validate(rows: Row[], soils: string[], ws: string[]): string[] {
  const e: string[] = [];
  const ids = rows.map((r) => String(r.id).trim());
  if (ids.some((x) => !x)) e.push("every plot needs an id");
  const dup = ids.filter((x, i) => x && ids.indexOf(x) !== i);
  if (dup.length) e.push(`duplicate id(s): ${Array.from(new Set(dup)).join(", ")}`);
  if (rows.some((r) => !(Number(r.acres) > 0))) e.push("acres must be a positive number");
  const bad = rows.filter((r) => !soils.includes(r.soil)).map((r) => r.id);
  if (bad.length) e.push(`soil must be one of ${soils.join(", ")} (plots ${bad.join(", ")})`);
  const badW = rows.filter((r) => r.water_source && !ws.includes(r.water_source)).map((r) => r.id);
  if (badW.length) e.push(`unknown water source on ${badW.join(", ")}`);
  return e;
}

const SOIL_COLOR: Record<string, string> = { red: "var(--soil-red)", clay: "var(--soil-clay)" };

export default function PlotsPage() {
  const meta = useCropMeta();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["plots"], queryFn: () => api.get("/api/plots") });
  const [rows, setRows] = React.useState<Row[] | null>(null);
  const [colorBy, setColorBy] = React.useState<"soil" | "crop">("soil");
  const [msg, setMsg] = React.useState<{ level: "ok" | "warn"; text: string } | null>(null);
  React.useEffect(() => {
    if (q.data && rows === null) setRows(q.data.plots.map((p: any) => ({ ...p, water_source: p.water_source || "", notes: p.notes || "" })));
  }, [q.data]);
  return (
    <div className="space-y-5">
      <PageHeader
        title="Plots"
        purpose="The field layout the planner assigns crops to: each plot's size, soil and water source (config/plots.yaml). The current layout is a PLACEHOLDER (30 plots of 0.3 acre, 22 red / 8 clay) - replace it with the real one. Clay plots only get crops that tolerate clay; water sources are recorded for a future water-budget model."
      />
      <Q q={q}>
        {(d: any) => {
          if (!rows) return null;
          const ws = Object.keys(d.water_sources);
          const errs = validate(rows, d.soils, ws);
          const crops = Array.from(new Set(Object.values(d.assigned).map((a: any) => a.current ?? a.next).filter(Boolean))).sort() as string[];
          const cmap = cropColors(crops);
          const upd = (i: number, k: keyof Row, v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)));
          const save = async () => {
            try {
              const r = await api.put("/api/plots", { plots: rows.map((x) => ({ ...x, acres: Number(x.acres) })) });
              setMsg({ level: "ok", text: `Saved ${r.saved} plots to config/plots.yaml. Re-run the optimiser (Plan page) to use the new layout.` });
              qc.invalidateQueries({ queryKey: ["plots"] });
              qc.invalidateQueries({ queryKey: ["plan"] });
            } catch (e: any) {
              setMsg({ level: "warn", text: e.message });
            }
          };
          const total = rows.reduce((s, r) => s + (Number(r.acres) || 0), 0);
          return (
            <div className="grid gap-5 [&>*]:min-w-0 xl:grid-cols-[1.4fr_1fr]">
              <Section
                title={`${rows.length} plots, ${num(total, 2)} acres`}
                help="Edit in place; add or delete rows. Saving keeps the file's header comment and water_sources; comments between plot lines are not kept."
                actions={
                  <>
                    <Button size="sm" variant="outline" onClick={() => setRows([...rows, { id: `P${String(rows.length + 1).padStart(2, "0")}`, acres: 0.3, soil: "red", water_source: ws[0] ?? "", notes: "" }])}>
                      <Plus /> Add plot
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => { setRows(null); setMsg(null); q.refetch(); }}>
                      <Undo2 /> Discard
                    </Button>
                  </>
                }
              >
                <div className="max-h-[560px] overflow-auto">
                  <table className="tabular w-full text-sm">
                    <thead className="sticky top-0 bg-card">
                      <tr className="text-left text-xs text-muted-foreground">
                        <th className="p-1">id</th>
                        <th className="p-1">acres</th>
                        <th className="p-1">soil</th>
                        <th className="p-1">water source</th>
                        <th className="p-1">notes</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => (
                        <tr key={i} className="border-t">
                          <td className="p-1"><Input className="h-8 w-20" value={r.id} onChange={(e) => upd(i, "id", e.target.value)} /></td>
                          <td className="p-1"><Input className="h-8 w-20" type="number" step={0.05} min={0.01} value={r.acres} onChange={(e) => upd(i, "acres", e.target.value)} /></td>
                          <td className="p-1">
                            <NativeSelect className="h-8 w-24" value={r.soil} onChange={(e) => upd(i, "soil", e.target.value)}>
                              {d.soils.map((s: string) => <option key={s}>{s}</option>)}
                            </NativeSelect>
                          </td>
                          <td className="p-1">
                            <NativeSelect className="h-8 w-36" value={r.water_source} onChange={(e) => upd(i, "water_source", e.target.value)}>
                              <option value="">–</option>
                              {ws.map((w) => <option key={w}>{w}</option>)}
                            </NativeSelect>
                          </td>
                          <td className="p-1"><Input className="h-8" value={r.notes} onChange={(e) => upd(i, "notes", e.target.value)} /></td>
                          <td className="p-1">
                            <Button size="icon" variant="ghost" className="h-8 w-8" aria-label={`delete ${r.id}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                              <Trash2 />
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {errs.length > 0 && <Banner level="warn" className="mt-3">{errs.join("; ")}</Banner>}
                <Button className="mt-3" onClick={save} disabled={errs.length > 0}>
                  <Save /> Save plots.yaml
                </Button>
                {msg && <Banner level={msg.level} className="mt-3">{msg.text}</Banner>}
              </Section>
              <div className="space-y-5">
                <Section
                  title="Farm map (schematic)"
                  help="A placeholder grid - plot squares in id order, sized by acres. It is not a survey map; real geometry can come later."
                  actions={
                    <NativeSelect className="h-8 w-40" value={colorBy} onChange={(e) => setColorBy(e.target.value as any)}>
                      <option value="soil">colour by soil</option>
                      <option value="crop">colour by planned crop</option>
                    </NativeSelect>
                  }
                >
                  <div className="grid grid-cols-6 gap-1.5">
                    {rows.map((r) => {
                      const a = d.assigned[r.id];
                      const crop = a?.current ?? a?.next;
                      const bySoil = colorBy === "soil";
                      const s = Math.max(0.6, Math.min(1.4, Math.sqrt((Number(r.acres) || 0.3) / 0.3)));
                      return (
                        <div
                          key={r.id}
                          className={cn(
                            "flex aspect-square flex-col items-center justify-center rounded border text-[11px]",
                            bySoil ? "border-transparent text-white" : "bg-card text-foreground",
                            !crop && !bySoil && "border-dashed text-muted-foreground",
                          )}
                          style={{
                            background: bySoil ? SOIL_COLOR[r.soil] ?? OTHER : undefined,
                            boxShadow: !bySoil && crop ? `inset 0 5px 0 ${cmap[crop]}` : undefined,
                            transform: `scale(${s})`,
                            transformOrigin: "center",
                          }}
                          title={`${r.id}: ${r.acres} acres, ${r.soil}, ${r.water_source || "no water source"}${crop ? `; ${a.current ? "now" : "next"}: ${crop}` : ""}${a?.next_plant ? ` from ${fmtDate(a.next_plant)}` : ""}`}
                        >
                          <span className="font-semibold">{r.id}</span>
                          {colorBy === "crop" && crop && <span className="max-w-full truncate px-0.5">{shortName(meta[crop]?.name, crop)}</span>}
                        </div>
                      );
                    })}
                  </div>
                  <div className="mt-3 flex flex-wrap gap-3 text-xs text-muted-foreground">
                    {colorBy === "soil"
                      ? Object.entries(SOIL_COLOR).map(([k, v]) => <span key={k} className="inline-flex items-center gap-1"><span className="h-3 w-3 rounded-sm" style={{ background: v }} />{k}</span>)
                      : <CropLegend crops={crops} colors={cmap} />}
                  </div>
                  {colorBy === "crop" && <p className="mt-2 text-xs text-muted-foreground">The crop growing today, or the next one planned, from the current plan.</p>}
                </Section>
                <Section title="Water sources" help="From config/plots.yaml (edit the file to change pumps). Not yet used by the optimiser.">
                  <ul className="space-y-1 text-sm">
                    {Object.entries(d.water_sources).map(([k, v]: any) => (
                      <li key={k}>
                        <b>{k}</b>: {v.type}, {v.pump_hp} HP pump - {rows.filter((r) => r.water_source === k).length} plots
                      </li>
                    ))}
                  </ul>
                </Section>
              </div>
            </div>
          );
        }}
      </Q>
    </div>
  );
}
