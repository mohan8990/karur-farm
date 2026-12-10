import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { useCrops } from "@/lib/queries";
import { fmtDateTime, fmtPrice, num, rs } from "@/lib/format";
import { usePrefs } from "@/lib/context";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Banner, DataTable, Field, Help, LinkText, PageHeader, Q, Section } from "@/components/common";

const FILTERS: { key: string; label: string; help: string }[] = [
  { key: "tier", label: "Tier", help: "A = regional specialty with a proven local buyer; B = suits the farm, ordinary market; C = marginal (see the reason)." },
  { key: "category", label: "Category", help: "Crop family (vegetable, pulse, flower ...)." },
  { key: "price_source", label: "Price source", help: "agmarknet = daily mandi prices; manual_annual = a few hand-collected yearly prices (gloriosa, sugarcane); scenario = placeholder price scenarios." },
  { key: "multi_year", label: "Multi-year", help: "Crops that hold the plot for more than one season (excluded from the plan unless you allow them)." },
  { key: "water", label: "Water", help: "Relative water need." },
  { key: "labour", label: "Labour", help: "Relative labour need (picking, pollination, staking)." },
];

function CropDetail({ crop, onClose }: { crop: string; onClose: () => void }) {
  const qc = useQueryClient();
  const { unit } = usePrefs();
  const q = useQuery({ queryKey: ["crop", crop], queryFn: () => api.get(`/api/crops/${crop}`) });
  const [vals, setVals] = React.useState<Record<string, string>>({});
  const [note, setNote] = React.useState("");
  const [msg, setMsg] = React.useState<{ level: "ok" | "warn"; text: string } | null>(null);
  React.useEffect(() => {
    if (q.data) setVals(Object.fromEntries(q.data.editable.map((f: any) => [f.path.join("."), String(f.value)])));
  }, [q.data]);
  const save = async () => {
    const edits = q.data.editable
      .filter((f: any) => String(f.value) !== vals[f.path.join(".")])
      .map((f: any) => ({ path: f.path, value: Number(vals[f.path.join(".")]) }));
    if (!edits.length) return setMsg({ level: "warn", text: "Nothing changed." });
    if (edits.some((e: any) => !Number.isFinite(e.value))) return setMsg({ level: "warn", text: "Every value must be a number." });
    try {
      const r = await api.put(`/api/crops/${crop}`, { edits, note });
      setMsg({ level: "ok", text: `Saved ${r.changes.length} change(s) to config/crops.yaml (comments kept). Re-run the plan to use them.` });
      setNote("");
      qc.invalidateQueries({ queryKey: ["crop", crop] });
      qc.invalidateQueries({ queryKey: ["crops"] });
    } catch (e: any) {
      setMsg({ level: "warn", text: e.message });
    }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent side="right">
        <Q q={q}>
          {(d: any) => (
            <>
              <DialogHeader>
                <DialogTitle>
                  {d.name} <span className="font-normal text-muted-foreground">{d.tamil}</span>
                </DialogTitle>
                <DialogDescription>
                  <Badge variant="secondary">tier {d.tier}</Badge> <span className="ml-1">{d.tier_reason}</span>
                </DialogDescription>
              </DialogHeader>
              <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
                <div className="rounded-md border p-2">
                  <div className="text-xs text-muted-foreground">Breakeven (flood)<Help className="ml-1">The modal price at which revenue covers the cost of an acre.</Help></div>
                  <div className="font-semibold">{fmtPrice(d.breakeven.flood, unit, d.unit)}</div>
                </div>
                <div className="rounded-md border p-2">
                  <div className="text-xs text-muted-foreground">Cost / acre{d.multi_year ? " / yr" : ""}</div>
                  <div className="font-semibold">{rs(d.total_cost_per_acre)}</div>
                  {d.establishment_cost !== null && <div className="text-xs text-muted-foreground">+ {rs(d.establishment_cost)} establishment</div>}
                </div>
                <div className="rounded-md border p-2">
                  <div className="text-xs text-muted-foreground">Yield / acre (flood, drip)</div>
                  <div className="font-semibold">
                    {num(d.yield_units.flood, 1)} / {num(d.yield_units.drip, 1)} {d.unit_kind === "count" ? "nos" : "q"}
                  </div>
                </div>
              </div>
              <div className="flex gap-3 text-sm">
                <LinkText to={`/harvest?crop=${crop}`}>Harvest window</LinkText>
                <LinkText to={`/prices?crops=${crop}`}>Prices</LinkText>
                {d.price_source === "agmarknet" && <LinkText to={`/forecast?crop=${crop}`}>Forecast</LinkText>}
              </div>
              <Section title="Sourced vs placeholder" help="A field is a PLACEHOLDER (an order-of-magnitude guess) unless the crop's `sources:` map names a URL for it. Replace placeholders with your own records first.">
                <DataTable
                  rows={d.sources}
                  rowClassName={(r: any) => (r.status === "PLACEHOLDER" ? "bg-warn/10" : undefined)}
                  cols={[
                    { key: "field", label: "field" },
                    { key: "status", label: "status", render: (r: any) => <Badge variant={r.status === "PLACEHOLDER" ? "warn" : "ok"}>{r.status}</Badge> },
                    {
                      key: "source",
                      label: "source",
                      render: (r: any) =>
                        r.source?.startsWith("http") ? (
                          <a href={r.source} target="_blank" rel="noreferrer" className="break-all text-xs text-primary underline">
                            {r.source.replace(/^https?:\/\//, "").slice(0, 60)}
                          </a>
                        ) : (
                          <span className="text-xs">{r.source}</span>
                        ),
                    },
                  ]}
                />
              </Section>
              <Section title="Edit cost and yield" help="Writes the numbers into config/crops.yaml in place: comments, anchors and every other line stay as they are, the file is re-validated before it is replaced, and each change is logged with your note.">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {d.editable.map((f: any) => (
                    <Field key={f.path.join(".")} label={f.label} help={f.group === "yield" ? "Per acre per harvest (per year for multi-year crops), in the unit of the field name." : f.group === "cost" ? "Rupees per acre per planting (recurring = per year)." : "Share of the mandi price you receive."}>
                      <Input type="number" step="any" min={0} value={vals[f.path.join(".")] ?? ""} onChange={(e) => setVals({ ...vals, [f.path.join(".")]: e.target.value })} />
                    </Field>
                  ))}
                </div>
                <Field label="Note for the change log" className="mt-3" help="Why you changed it (e.g. 'Oddanchatram seed shop quote, Dec 2026').">
                  <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="source of the new numbers" />
                </Field>
                <Button className="mt-3" onClick={save}>
                  <Save /> Save to crops.yaml
                </Button>
                {msg && <Banner className="mt-3" level={msg.level}>{msg.text}</Banner>}
                {d.changes.length > 0 && (
                  <div className="mt-3">
                    <div className="mb-1 text-xs font-medium text-muted-foreground">Change log</div>
                    <DataTable
                      rows={d.changes}
                      cols={[
                        { key: "at", label: "when", render: (r: any) => fmtDateTime(r.at) },
                        { key: "field", label: "field" },
                        { key: "old", label: "old", align: "right" },
                        { key: "new", label: "new", align: "right" },
                        { key: "note", label: "note" },
                      ]}
                    />
                  </div>
                )}
              </Section>
              <Section title="Full crops.yaml entry">
                <pre className="max-h-96 overflow-auto rounded-md bg-muted p-3 text-xs">{d.yaml}</pre>
              </Section>
            </>
          )}
        </Q>
      </DialogContent>
    </Dialog>
  );
}

export default function CropsPage() {
  const q = useCrops();
  const [text, setText] = React.useState("");
  const [f, setF] = React.useState<Record<string, string>>({});
  const [sp, setSp] = useSearchParams();
  const sel = sp.get("crop");
  const setSel = (c: string | null) => {
    const n = new URLSearchParams(sp);
    c ? n.set("crop", c) : n.delete("crop");
    setSp(n, { replace: true });
  };
  return (
    <div className="space-y-5">
      <PageHeader
        title="Crops"
        purpose="The 62 crops that can realistically be grown here, with the agronomy and economics the planner uses. Search by English, Tamil, the key or any local name. Open a crop to see which numbers are sourced and which are placeholders, and to correct its cost and yield."
      />
      <Q q={q}>
        {(d: any) => {
          const opts = (k: string) => Array.from(new Set(d.crops.map((c: any) => String(c[k])))).sort() as string[];
          const t = text.trim().toLowerCase();
          const rows = d.crops.filter(
            (c: any) =>
              (!t || c.label.toLowerCase().includes(t) || c.label.toLowerCase().replace(/ /g, "").includes(t.replace(/ /g, ""))) &&
              Object.entries(f).every(([k, v]) => !v || String(c[k]) === v),
          );
          return (
            <>
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-7">
                <Field label="Search" className="sm:col-span-3 lg:col-span-1" help="Matches English and Tamil names, the key and aliases: try 'senganthal', 'nel', 'chinna vengayam'.">
                  <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="name, Tamil, alias..." />
                </Field>
                {FILTERS.map((x) => (
                  <Field key={x.key} label={x.label} help={x.help}>
                    <NativeSelect value={f[x.key] ?? ""} onChange={(e) => setF({ ...f, [x.key]: e.target.value })}>
                      <option value="">all</option>
                      {opts(x.key).map((o) => (
                        <option key={o} value={o}>
                          {o}
                        </option>
                      ))}
                    </NativeSelect>
                  </Field>
                ))}
              </div>
              <Section title={`${rows.length} of ${d.crops.length} crops`} description="Click a row for the full entry, sources and the editor. Columns sort on click.">
                <DataTable
                  rows={rows}
                  maxRows={100}
                  onRowClick={(r: any) => setSel(r.crop)}
                  cols={[
                    {
                      key: "name",
                      label: "crop",
                      render: (r: any) => (
                        <div>
                          <div className="font-medium">{r.name}</div>
                          <div className="text-xs text-muted-foreground">
                            {r.tamil} · {r.crop}
                            {r.aliases && ` · ${r.aliases}`}
                          </div>
                        </div>
                      ),
                    },
                    { key: "tier", label: "tier", help: FILTERS[0].help, render: (r: any) => <span title={r.tier_reason}>{r.tier}</span> },
                    { key: "category", label: "category" },
                    { key: "multi_year", label: "multi-yr" },
                    { key: "price_source", label: "price source", help: FILTERS[2].help },
                    { key: "duration", label: "duration", sortValue: (r: any) => r.duration_days },
                    { key: "soil", label: "soil" },
                    { key: "water", label: "water" },
                    { key: "labour", label: "labour" },
                    { key: "market_channel", label: "market channel", render: (r: any) => <span className="text-xs">{r.market_channel}</span> },
                    {
                      key: "placeholders",
                      label: "placeholders",
                      align: "right",
                      help: "Model fields without a cited source.",
                      render: (r: any) => (r.placeholders ? <Badge variant="warn">{r.placeholders}</Badge> : <Badge variant="ok">0</Badge>),
                    },
                  ]}
                />
              </Section>
            </>
          );
        }}
      </Q>
      {sel && <CropDetail crop={sel} onClose={() => setSel(null)} />}
    </div>
  );
}
