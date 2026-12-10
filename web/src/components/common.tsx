import * as React from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, Info, Loader2, Play, XCircle } from "lucide-react";
import { Button, type ButtonProps } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { ApiError, useJobs } from "@/lib/context";
import { Label } from "@/components/ui/label";

/* ------------------------------------------------------------------ help + fields */

/** The (i) icon with a plain-language explanation. */
export function Help({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <Tooltip delayDuration={150}>
      <TooltipTrigger asChild>
        <button type="button" className={cn("inline-flex align-middle text-muted-foreground hover:text-foreground", className)} aria-label="What is this?">
          <Info className="h-3.5 w-3.5" />
        </button>
      </TooltipTrigger>
      <TooltipContent>{children}</TooltipContent>
    </Tooltip>
  );
}

/** A control with its short label and a help tooltip. */
export function Field({ label, help, children, className, hint }: { label: React.ReactNode; help?: React.ReactNode; children: React.ReactNode; className?: string; hint?: React.ReactNode }) {
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <Label className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
        {label}
        {help && <Help>{help}</Help>}
      </Label>
      {children}
      {hint && <p className="text-[11px] leading-snug text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function PageHeader({ title, purpose, actions }: { title: string; purpose: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-5 flex flex-col gap-3 border-b pb-4 md:flex-row md:items-start md:justify-between">
      <div className="max-w-3xl">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{purpose}</p>
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Section({ title, help, description, children, actions, className }: {
  title: React.ReactNode; help?: React.ReactNode; description?: React.ReactNode; children: React.ReactNode; actions?: React.ReactNode; className?: string;
}) {
  return (
    <Card className={className}>
      <CardHeader className="flex-row items-start justify-between gap-2 space-y-0">
        <div>
          <CardTitle className="flex items-center gap-1.5">
            {title}
            {help && <Help>{help}</Help>}
          </CardTitle>
          {description && <CardDescription className="mt-1">{description}</CardDescription>}
        </div>
        {actions && <div className="flex shrink-0 gap-2">{actions}</div>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

/* ------------------------------------------------------------------ states */

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <div className="flex items-center gap-2 p-6 text-sm text-muted-foreground">
      <Loader2 className="h-4 w-4 animate-spin" /> {what}...
    </div>
  );
}

export function ErrorBox({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm">
      <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" />
      <div className="flex-1">
        <div className="font-medium">Could not load this</div>
        <div className="mt-1 break-words text-muted-foreground">{msg}</div>
        {error instanceof ApiError && error.status === 0 && <div className="mt-1">Is `farm serve` running?</div>}
      </div>
      {retry && (
        <Button size="sm" variant="outline" onClick={retry}>
          Retry
        </Button>
      )}
    </div>
  );
}

/** Wrap a query: loading, error, then children. */
export function Q<T>({ q, children, what }: { q: { isLoading: boolean; error: unknown; data?: T; refetch: () => void }; children: (d: T) => React.ReactNode; what?: string }) {
  if (q.isLoading) return <Loading what={what} />;
  if (q.error) return <ErrorBox error={q.error} retry={() => q.refetch()} />;
  if (q.data === undefined) return <Loading what={what} />;
  return <>{children(q.data)}</>;
}

export type JobAction = { command: string; args?: any; label: string; confirm?: ConfirmSpec };
export type ConfirmSpec = { title: string; body: React.ReactNode; confirmLabel?: string };

export function EmptyState({ title, children, action, extra }: { title: string; children?: React.ReactNode; action?: JobAction; extra?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed bg-muted/30 p-6">
      <div className="font-medium">{title}</div>
      {children && <div className="max-w-2xl text-sm text-muted-foreground">{children}</div>}
      <div className="flex flex-wrap gap-2">
        {action && <RunJobButton {...action} />}
        {extra}
      </div>
    </div>
  );
}

export function Banner({ level, title, children, className }: { level: "critical" | "warn" | "ok" | "info"; title?: React.ReactNode; children?: React.ReactNode; className?: string }) {
  const styles = {
    critical: "bg-[var(--critical)] text-white border-transparent",
    warn: "bg-warn/15 border-warn/50 text-foreground",
    ok: "bg-ok/10 border-ok/40 text-foreground",
    info: "bg-muted/60 border-border text-foreground",
  }[level];
  const Icon = level === "ok" ? CheckCircle2 : level === "info" ? Info : AlertTriangle;
  return (
    <div className={cn("flex items-start gap-3 rounded-lg border px-4 py-3 text-sm", styles, className)} role={level === "critical" ? "alert" : undefined}>
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", level === "warn" && "text-[#b26a00] dark:text-warn", level === "ok" && "text-ok")} />
      <div className="flex-1 leading-relaxed">
        {title && <div className="font-semibold">{title}</div>}
        {children}
      </div>
    </div>
  );
}

export function SyntheticNote({ synthetic }: { synthetic?: boolean | null }) {
  if (!synthetic) return null;
  return (
    <Banner level="critical" title="SYNTHETIC DATA" className="mb-4">
      These numbers come from `farm dev-synth`, not real mandi prices. They show how the method works; do not plant from them.
    </Banner>
  );
}

export function Stat({ label, value, sub, help, tone }: { label: React.ReactNode; value: React.ReactNode; sub?: React.ReactNode; help?: React.ReactNode; tone?: "bad" | "good" }) {
  return (
    <div className="rounded-lg border bg-card p-3">
      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
        {label}
        {help && <Help>{help}</Help>}
      </div>
      <div className={cn("mt-1 text-xl font-semibold", tone === "bad" && "text-[var(--critical)]")}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ jobs */

/** Button that starts a background job, after a confirm dialog when ``confirm`` is given. */
export function RunJobButton({ command, args, label, confirm, onStarted, ...btn }: JobAction & { onStarted?: (id: string) => void } & Omit<ButtonProps, "onClick">) {
  const { start, setWatching } = useJobs();
  const [open, setOpen] = React.useState(false);
  const [err, setErr] = React.useState<React.ReactNode>(null);
  const [busy, setBusy] = React.useState(false);
  const go = async () => {
    setBusy(true);
    setErr(null);
    try {
      const j = await start(command, args);
      setOpen(false);
      onStarted?.(j.id);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        const id = e.body?.running_job;
        setErr(
          <span>
            Another job is already running ({e.body?.running_command}). Only one runs at a time because they all write the same database.{" "}
            <button className="underline" onClick={() => { setWatching(id); setOpen(false); }}>Show it</button>
          </span>,
        );
        if (!confirm) setOpen(true);
      } else {
        setErr(e instanceof Error ? e.message : String(e));
        if (!confirm) setOpen(true);
      }
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Button {...btn} disabled={busy || btn.disabled} onClick={() => (confirm ? setOpen(true) : go())}>
        {busy ? <Loader2 className="animate-spin" /> : <Play />}
        {label}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{confirm?.title ?? label}</DialogTitle>
            <DialogDescription asChild>
              <div className="space-y-2 text-sm text-foreground">{confirm?.body}</div>
            </DialogDescription>
          </DialogHeader>
          {err && <Banner level="warn">{err}</Banner>}
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>
              Close
            </Button>
            {confirm && (
              <Button onClick={go} disabled={busy}>
                {busy ? <Loader2 className="animate-spin" /> : <Play />}
                {confirm.confirmLabel ?? "Start"}
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    ok: "bg-ok/15 text-[#006c10] dark:text-[#53c556]",
    running: "bg-[var(--s1)]/15 text-[var(--s1)]",
    queued: "bg-muted text-muted-foreground",
    error: "bg-destructive/15 text-destructive",
    cancelled: "bg-warn/20 text-[#8a5a00] dark:text-warn",
    skipped: "bg-muted text-muted-foreground",
    partial: "bg-warn/20 text-[#8a5a00] dark:text-warn",
  };
  const Icon = status === "ok" ? CheckCircle2 : status === "running" ? Loader2 : status === "error" ? XCircle : status === "cancelled" ? AlertTriangle : Info;
  return (
    <span className={cn("inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium", map[status] ?? "bg-muted")}>
      <Icon className={cn("h-3 w-3", status === "running" && "animate-spin")} />
      {status}
    </span>
  );
}

/** Live log of a job, streamed over SSE from /api/jobs/{id}/logs. */
export function JobLog({ jobId, className, onDone }: { jobId: string; className?: string; onDone?: (summary: any) => void }) {
  const [lines, setLines] = React.useState<string[]>([]);
  const [done, setDone] = React.useState<any>(null);
  const box = React.useRef<HTMLPreElement>(null);
  const doneRef = React.useRef(onDone);
  doneRef.current = onDone;
  React.useEffect(() => {
    setLines([]);
    setDone(null);
    const es = new EventSource(`/api/jobs/${jobId}/logs`);
    es.addEventListener("line", (e) => {
      const d = JSON.parse((e as MessageEvent).data);
      setLines((l) => (d.i < l.length ? l : [...l, d.line]));
    });
    es.addEventListener("done", (e) => {
      const d = JSON.parse((e as MessageEvent).data);
      setDone(d);
      doneRef.current?.(d);
      es.close();
    });
    es.onerror = () => {
      /* EventSource reconnects by itself; the server replays from the start, we dedupe by index */
    };
    return () => es.close();
  }, [jobId]);
  React.useEffect(() => {
    const el = box.current;
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 80) el.scrollTop = el.scrollHeight;
  }, [lines]);
  return (
    <div className={className}>
      <pre ref={box} className="max-h-80 min-h-[6rem] overflow-auto rounded-md bg-[#111] p-3 font-mono text-[11.5px] leading-relaxed text-[#ddd]">
        {lines.length ? lines.join("\n") : "waiting for output..."}
      </pre>
      {done && (
        <div className="mt-2 flex items-center gap-2 text-sm">
          <StatusBadge status={done.status} /> finished in {done.seconds?.toFixed?.(1)}s {done.error && <span className="text-muted-foreground">- {done.error}</span>}
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ tables */

export type Col<T = any> = {
  key: string;
  label: React.ReactNode;
  help?: React.ReactNode;
  align?: "right" | "left" | "center";
  render?: (row: T) => React.ReactNode;
  sortValue?: (row: T) => any;
  className?: string;
};

export function DataTable<T = any>({ cols, rows, maxRows = 500, onRowClick, rowClassName, empty = "No rows.", initialSort }: {
  cols: Col<T>[]; rows: T[]; maxRows?: number; onRowClick?: (r: T) => void; rowClassName?: (r: T) => string | undefined; empty?: React.ReactNode;
  initialSort?: { key: string; desc?: boolean };
}) {
  const [sort, setSort] = React.useState<{ key: string; desc?: boolean } | null>(initialSort ?? null);
  const sorted = React.useMemo(() => {
    if (!sort) return rows;
    const c = cols.find((x) => x.key === sort.key);
    const val = (r: any) => (c?.sortValue ? c.sortValue(r) : r[sort.key]);
    return [...rows].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va === vb) return 0;
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      const r = va < vb ? -1 : 1;
      return sort.desc ? -r : r;
    });
  }, [rows, sort, cols]);
  if (!rows.length) return <div className="p-3 text-sm text-muted-foreground">{empty}</div>;
  return (
    <>
      <Table>
        <THead>
          <TR className="hover:bg-transparent">
            {cols.map((c) => (
              <TH key={c.key} className={cn(c.align === "right" && "text-right", "cursor-pointer select-none")} onClick={() => setSort((s) => ({ key: c.key, desc: s?.key === c.key ? !s.desc : false }))}>
                <span className="inline-flex items-center gap-1">
                  {c.label}
                  {c.help && <Help>{c.help}</Help>}
                  {sort?.key === c.key && (sort.desc ? <ChevronDown className="h-3 w-3" /> : <ChevronUp className="h-3 w-3" />)}
                </span>
              </TH>
            ))}
          </TR>
        </THead>
        <TBody>
          {sorted.slice(0, maxRows).map((r, i) => (
            <TR key={i} onClick={onRowClick ? () => onRowClick(r) : undefined} className={cn(onRowClick && "cursor-pointer", rowClassName?.(r))}>
              {cols.map((c) => (
                <TD key={c.key} className={cn(c.align === "right" && "text-right", c.className)}>
                  {c.render ? c.render(r) : c.key === "year" ? String((r as any)[c.key] ?? "") : fmtCell((r as any)[c.key])}
                </TD>
              ))}
            </TR>
          ))}
        </TBody>
      </Table>
      {rows.length > maxRows && <div className="p-2 text-xs text-muted-foreground">Showing {maxRows} of {rows.length} rows.</div>}
    </>
  );
}

function fmtCell(v: any): React.ReactNode {
  if (v === null || v === undefined) return <span className="text-muted-foreground">–</span>;
  if (typeof v === "boolean") return v ? "yes" : "";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-IN") : v.toLocaleString("en-IN", { maximumFractionDigits: 3 });
  if (Array.isArray(v)) return v.join(", ");
  return String(v);
}

export function LinkText({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <Link to={to} className="font-medium text-primary underline-offset-4 hover:underline">
      {children}
    </Link>
  );
}

/** "How to read this" collapsible panel. */
export function HowToRead({ children, title = "How to read this", defaultOpen = false }: { children: React.ReactNode; title?: string; defaultOpen?: boolean }) {
  const [open, setOpen] = React.useState(defaultOpen);
  return (
    <div className="rounded-lg border bg-muted/30">
      <button className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm font-medium" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="flex items-center gap-2">
          <Info className="h-4 w-4 text-muted-foreground" />
          {title}
        </span>
        {open ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
      </button>
      {open && <div className="space-y-2 px-4 pb-4 text-sm leading-relaxed text-muted-foreground">{children}</div>}
    </div>
  );
}
