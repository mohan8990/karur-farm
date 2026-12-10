// Categorical slots in fixed order (dataviz reference palette, validated light + dark).
// Colour follows the entity: callers pass a stable, sorted key list so a filter never repaints survivors.
export const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"];
export const OTHER = "var(--other)";
export const INK = "var(--chart-ink)";
export const INK2 = "var(--chart-ink-2)";
export const CRITICAL = "var(--critical)";
export const GOOD = "var(--good)";

/** Map up to 8 keys to slots; the rest fold into OTHER. */
export function colorMap(keys: string[]): Record<string, string> {
  const m: Record<string, string> = {};
  keys.forEach((k, i) => (m[k] = i < SERIES.length ? SERIES[i] : OTHER));
  return m;
}
