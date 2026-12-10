import * as React from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Banner, DataTable, Field, PageHeader, Q, RunJobButton, Section } from "@/components/common";

function ForecastSettings({ s }: { s: any }) {
  const qc = useQueryClient();
  const [f, setF] = React.useState(s.forecast);
  const [msg, setMsg] = React.useState<{ level: "ok" | "warn"; text: string } | null>(null);
  const errs: string[] = [];
  if (!(f.margin >= 0 && f.margin <= 0.5)) errs.push("margin must be between 0 and 0.5");
  if (!(Number.isInteger(f.min_origins) && f.min_origins >= 1 && f.min_origins <= 240)) errs.push("min origins must be a whole number 1-240");
  if (!f.horizons.length) errs.push("pick at least one horizon");
  const save = async () => {
    try {
      await api.put("/api/config/forecast", f);
      setMsg({ level: "ok", text: "Saved config/forecast.yaml (comments kept). Re-run the backtest for it to take effect." });
      qc.invalidateQueries({ queryKey: ["config"] });
    } catch (e: any) {
      setMsg({ level: "warn", text: e.message });
    }
  };
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Use weather features" help="Add rain/temperature/ET0 anomalies, the last NE and SW monsoon and the IMD seasonal outlook to the learned models' inputs. The backtest always scores the other setting too, so you can see on the Forecast page whether it helped.">
          <div className="flex h-9 items-center gap-2">
            <Switch checked={f.use_weather} onCheckedChange={(v) => setF({ ...f, use_weather: v })} />
            <span className="text-sm">{f.use_weather ? "on" : "off"}</span>
          </div>
        </Field>
        <Field label="Margin to beat seasonal-naive" help="A learned model (GBM, ridge) is used for a crop and horizon only if its pinball loss is at least this much lower than 'same month last year'. 0.05 = 5%. Higher = more conservative (fewer learned models trusted).">
          <Input type="number" step={0.01} min={0} max={0.5} value={f.margin} onChange={(e) => setF({ ...f, margin: Number(e.target.value) })} />
        </Field>
        <Field label="Minimum test months (origins)" help="... over at least this many backtest months. With fewer, a model's apparent win could be luck, so it is not trusted.">
          <Input type="number" step={1} min={1} max={240} value={f.min_origins} onChange={(e) => setF({ ...f, min_origins: Math.round(Number(e.target.value)) })} />
        </Field>
        <Field label="Horizons scored (months ahead)" help="Which horizons the backtest tests. Untested horizons always use climatology. Crop durations run 1-9 months, so all nine is the default.">
          <div className="flex flex-wrap gap-3 pt-1">
            {Array.from({ length: 9 }, (_, i) => i + 1).map((h) => (
              <label key={h} className="flex items-center gap-1 text-sm">
                <Checkbox checked={f.horizons.includes(h)} onCheckedChange={(v) => setF({ ...f, horizons: v ? [...f.horizons, h].sort((a: number, b: number) => a - b) : f.horizons.filter((x: number) => x !== h) })} />
                {h}
              </label>
            ))}
          </div>
        </Field>
      </div>
      {errs.length > 0 && <Banner level="warn">{errs.join("; ")}</Banner>}
      <div className="flex flex-wrap gap-2">
        <Button onClick={save} disabled={errs.length > 0}>
          <Save /> Save forecast.yaml
        </Button>
        <RunJobButton variant="outline" command="backtest" label="Re-run backtest now" />
      </div>
      {msg && <Banner level={msg.level}>{msg.text}</Banner>}
      <details>
        <summary className="cursor-pointer text-sm text-muted-foreground">config/forecast.yaml as on disk</summary>
        <pre className="mt-2 rounded-md bg-muted p-3 text-xs">{s.forecast_yaml}</pre>
      </details>
    </div>
  );
}

function Defaults({ s }: { s: any }) {
  const qc = useQueryClient();
  const keys = Object.keys(s.defaults_help);
  const [v, setV] = React.useState<Record<string, string>>(Object.fromEntries(keys.map((k) => [k, String(s.defaults[k] ?? "")])));
  const [note, setNote] = React.useState("");
  const [msg, setMsg] = React.useState<{ level: "ok" | "warn"; text: string } | null>(null);
  const errs = keys.filter((k) => {
    const x = Number(v[k]);
    return !(Number.isFinite(x) && x >= s.defaults_help[k].min && x <= s.defaults_help[k].max);
  });
  const save = async () => {
    const values = Object.fromEntries(keys.filter((k) => String(s.defaults[k]) !== v[k]).map((k) => [k, Number(v[k])]));
    if (!Object.keys(values).length) return setMsg({ level: "warn", text: "Nothing changed." });
    try {
      const r = await api.put("/api/config/defaults", { values, note });
      setMsg({ level: "ok", text: `Saved ${r.changes.length} change(s) to crops.yaml defaults. Re-run the plan to use them.` });
      qc.invalidateQueries({ queryKey: ["config"] });
    } catch (e: any) {
      setMsg({ level: "warn", text: e.message });
    }
  };
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {keys.map((k) => (
          <Field key={k} label={`${s.defaults_help[k].label} (${s.defaults_help[k].min}–${s.defaults_help[k].max})`} help={s.defaults_help[k].help}>
            <Input type="number" step="any" value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} className={errs.includes(k) ? "border-destructive" : ""} />
          </Field>
        ))}
        <Field label="Yield noise" help="Year-to-year yield variation (CV, default 0.15) is a setting of each optimiser run, not of the catalog: set it on the Plan page.">
          <div className="flex h-9 items-center text-sm text-muted-foreground">per run, Plan page (default {s.simulate_defaults.yield_cv})</div>
        </Field>
        <Field label="Irrigation (catalog default)" help="flood today; switch to drip in config/crops.yaml when the drip system is in. The Harvest page can compare both.">
          <div className="flex h-9 items-center text-sm">{s.defaults.irrigation}</div>
        </Field>
      </div>
      <Field label="Note for the change log" help="Why you changed it.">
        <Input value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      {errs.length > 0 && <Banner level="warn">Out of range: {errs.map((k) => s.defaults_help[k].label).join(", ")}</Banner>}
      <Button onClick={save} disabled={errs.length > 0}>
        <Save /> Save defaults
      </Button>
      {msg && <Banner level={msg.level}>{msg.text}</Banner>}
      {s.changes.length > 0 && (
        <DataTable
          rows={s.changes}
          cols={[
            { key: "at", label: "when", render: (r: any) => fmtDateTime(r.at) },
            { key: "field", label: "field" },
            { key: "old", label: "old", align: "right" },
            { key: "new", label: "new", align: "right" },
            { key: "note", label: "note" },
          ]}
        />
      )}
    </div>
  );
}

export default function SettingsPage() {
  const q = useQuery({ queryKey: ["config"], queryFn: () => api.get("/api/config") });
  return (
    <div className="space-y-5">
      <PageHeader
        title="Settings"
        purpose="The few knobs that change how much the model trusts itself: whether weather features are used and how strict the forecast selection rule is (config/forecast.yaml), and the catalog-wide economics such as the farm-gate factor (the `defaults:` block of config/crops.yaml). Every save edits the file in place, keeps its comments, and validates the result first."
      />
      <Q q={q}>
        {(s: any) => (
          <>
            <Section title="Forecast selection (config/forecast.yaml)" help="Read by `farm backtest` and `farm refresh`. The CLI flags --margin/--min-origins/--no-weather still override them for one run.">
              <ForecastSettings s={s} key={JSON.stringify(s.forecast)} />
            </Section>
            <Section title="Catalog defaults (config/crops.yaml → defaults)" help="Apply to every crop unless the crop overrides them.">
              <Defaults s={s} key={JSON.stringify(s.defaults)} />
            </Section>
          </>
        )}
      </Q>
    </div>
  );
}
