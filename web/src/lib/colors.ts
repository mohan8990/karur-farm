// Chart colours. The eight categorical slots are validated (dataviz validate_palette.js) in
// this order for light and dark: rose, turmeric, blue, leaf, violet, orange, teal, tomato.
export const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"];
export const OTHER = "var(--other)";
export const INK = "var(--chart-ink)";
export const INK2 = "var(--chart-ink-2)";
export const CRITICAL = "var(--critical)";
export const GOOD = "var(--good)";
export const WARNING = "var(--warning)";
/** Semantic weather colours (single-series charts). */
export const RAIN = "var(--s3)";
export const HEAT = "var(--s8)";
export const ET0 = "var(--s7)";
export const ACCENT = "hsl(var(--primary))";

/** Map up to 8 keys to slots in order; the rest fold into OTHER (non-crop series). */
export function colorMap(keys: string[]): Record<string, string> {
  const m: Record<string, string> = {};
  keys.forEach((k, i) => (m[k] = i < SERIES.length ? SERIES[i] : OTHER));
  return m;
}

/* ------------------------------------------------------------------ crop colours
 * One colour per crop, everywhere (Prices, Harvest, Plan, Plots, legends):
 *  - the nine tier-A crops have hand-picked slots (onion skin rose, turmeric yellow, ...);
 *  - every other crop hashes its key onto a slot.
 * Within one chart two crops never share a colour: crops are placed in priority order
 * (tier A first, then the caller's order), each takes its own slot if free, else the next
 * free slot in palette order; a 9th+ crop folds into OTHER and relies on its text label. */
const TIER_A_SLOT: Record<string, number> = {
  // Chosen so the pairs most often compared stay far apart (OKLab normal-vision dE, light / dark):
  // small onion vs tomato 32 / 25, small onion vs brinjal 18 / 16, brinjal vs tomato 21 / 13.
  small_onion: 4, // violet: sambar onion skin
  brinjal: 0, // rose-purple
  turmeric: 1, // turmeric yellow
  chewing_tobacco: 2, // blue
  moringa_annual: 3, // leaf green
  moringa_ratoon: 3,
  tomato: 5, // orange-red
  coconut: 6, // teal
  gloriosa: 7, // red: the flame lily
};

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

/** The crop's own palette slot (0-7). */
export function cropSlot(crop: string): number {
  return TIER_A_SLOT[crop] ?? hash(crop) % SERIES.length;
}

/** The crop's own colour (single-crop views: Harvest, Forecast, a card's chip). */
export function cropColor(crop: string): string {
  return SERIES[cropSlot(crop)];
}

/** Distinct colours for the crops shown together in one chart. ``priority`` is the caller's
 *  order of importance (e.g. acreage); tier-A crops go first so they keep their colour. */
export function cropColors(priority: string[]): Record<string, string> {
  const uniq = Array.from(new Set(priority));
  const ordered = [...uniq.filter((c) => c in TIER_A_SLOT), ...uniq.filter((c) => !(c in TIER_A_SLOT))];
  const used = new Set<number>();
  const out: Record<string, string> = {};
  for (const c of ordered) {
    const want = cropSlot(c);
    let slot = -1;
    for (let i = 0; i < SERIES.length; i++) {
      const s = (want + i) % SERIES.length;
      if (!used.has(s)) {
        slot = s;
        break;
      }
    }
    if (slot < 0) out[c] = OTHER;
    else {
      used.add(slot);
      out[c] = SERIES[slot];
    }
  }
  return out;
}

/** Line dash per district (crop colour + dash = commodity x district). */
export const DASHES = ["", "6 4", "2 3", "10 3 2 3", "1 5"];
