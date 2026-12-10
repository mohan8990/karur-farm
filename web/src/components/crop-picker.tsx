import * as React from "react";
import { Check, ChevronsUpDown, X } from "lucide-react";
import { cn } from "@/lib/utils";

export type CropOption = { crop: string; label: string; hint?: string };

/** Searchable crop picker: type English, Tamil, the key or any alias (e.g. "senganthal", "nel"). */
export function CropPicker({ options, value, onChange, multiple = false, placeholder = "Pick a crop", className, max = 8 }: {
  options: CropOption[]; value: string[]; onChange: (v: string[]) => void; multiple?: boolean; placeholder?: string; className?: string; max?: number;
}) {
  const [open, setOpen] = React.useState(false);
  const [text, setText] = React.useState("");
  const ref = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    const h = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);
  const t = text.trim().toLowerCase();
  const hits = t
    ? options.filter((o) => o.label.toLowerCase().includes(t) || o.label.toLowerCase().replace(/ /g, "").includes(t.replace(/ /g, "")))
    : options;
  const byKey = Object.fromEntries(options.map((o) => [o.crop, o]));
  const toggle = (k: string) => {
    if (!multiple) {
      onChange([k]);
      setOpen(false);
      setText("");
      return;
    }
    if (value.includes(k)) onChange(value.filter((x) => x !== k));
    else if (value.length < max) onChange([...value, k]);
  };
  return (
    <div ref={ref} className={cn("relative", className)}>
      <div
        className="flex min-h-9 w-full cursor-text flex-wrap items-center gap-1 rounded-md border border-input bg-card px-2 py-1 text-sm shadow-sm focus-within:ring-1 focus-within:ring-ring"
        onClick={() => setOpen(true)}
      >
        {multiple &&
          value.map((k) => (
            <span key={k} className="inline-flex items-center gap-1 rounded bg-secondary px-1.5 py-0.5 text-xs">
              {byKey[k]?.label.split(" / ")[0] ?? k}
              <button aria-label={`remove ${k}`} onClick={(e) => { e.stopPropagation(); toggle(k); }}>
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        <input
          className="min-w-[8rem] flex-1 bg-transparent outline-none placeholder:text-muted-foreground"
          placeholder={!multiple && value[0] ? byKey[value[0]]?.label.split(" · ")[0] ?? value[0] : placeholder}
          value={text}
          onChange={(e) => { setText(e.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && hits[0]) toggle(hits[0].crop);
            if (e.key === "Escape") setOpen(false);
          }}
          aria-label={placeholder}
        />
        <ChevronsUpDown className="h-4 w-4 shrink-0 text-muted-foreground" />
      </div>
      {open && (
        <div className="absolute z-40 mt-1 max-h-72 w-full overflow-auto rounded-md border bg-popover p-1 text-sm shadow-lg">
          {hits.length === 0 && <div className="p-2 text-muted-foreground">No crop matches "{text}".</div>}
          {hits.map((o) => (
            <button
              key={o.crop}
              className={cn("flex w-full items-start gap-2 rounded px-2 py-1.5 text-left hover:bg-accent", value.includes(o.crop) && "bg-accent/60")}
              onClick={() => toggle(o.crop)}
            >
              <Check className={cn("mt-0.5 h-3.5 w-3.5 shrink-0", value.includes(o.crop) ? "opacity-100" : "opacity-0")} />
              <span>
                {o.label}
                {o.hint && <span className="ml-1 text-xs text-muted-foreground">{o.hint}</span>}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
