// Number, money, unit and date formatting. Dates are shown in IST (Asia/Kolkata).
export const TZ = "Asia/Kolkata";

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

export function num(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v);
}

/** Rupees, Indian grouping (12,34,567). */
export function rs(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return `Rs ${inr.format(Math.round(v))}`;
}

/** Rupees in lakh for big totals (Rs 53.0 L). */
export function rsShort(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  const a = Math.abs(v);
  if (a >= 1e7) return `Rs ${(v / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `Rs ${(v / 1e5).toFixed(1)} L`;
  return rs(v);
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return `${(v * 100).toFixed(digits)}%`;
}

export function bytes(b: number): string {
  if (!b) return "0 B";
  const u = ["B", "KB", "MB", "GB"];
  const i = Math.min(u.length - 1, Math.floor(Math.log(b) / Math.log(1024)));
  return `${(b / 1024 ** i).toFixed(i ? 1 : 0)} ${u[i]}`;
}

function toDate(d: string | Date): Date {
  if (d instanceof Date) return d;
  // a bare YYYY-MM-DD is a calendar date: anchor it at IST midnight
  return /^\d{4}-\d{2}-\d{2}$/.test(d) ? new Date(`${d}T00:00:00+05:30`) : new Date(d);
}

export function fmtDate(d: string | Date | null | undefined, opts: Intl.DateTimeFormatOptions = {}): string {
  if (!d) return "–";
  const x = toDate(d);
  if (isNaN(x.getTime())) return String(d);
  return x.toLocaleDateString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", year: "numeric", ...opts });
}

export function fmtMonth(d: string | Date | null | undefined): string {
  return fmtDate(d, { day: undefined, month: "short", year: "numeric" });
}

export function fmtDateTime(d: string | null | undefined): string {
  if (!d) return "–";
  // backend timestamps are local server time without zone; the server runs on the owner's machine
  const x = new Date(d);
  if (isNaN(x.getTime())) return d;
  return x.toLocaleString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) + " IST";
}

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Price unit handling: the model works in Rs/quintal; the UI can show Rs/kg (1 quintal = 100 kg). */
export type PriceUnit = "quintal" | "kg";
export function priceIn(v: number | null | undefined, unit: PriceUnit, nativeUnit = "Rs/quintal"): number | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  if (nativeUnit !== "Rs/quintal") return v;
  return unit === "kg" ? v / 100 : v;
}
export function priceLabel(unit: PriceUnit, nativeUnit = "Rs/quintal"): string {
  if (nativeUnit !== "Rs/quintal") return nativeUnit;
  return unit === "kg" ? "Rs/kg" : "Rs/quintal";
}
export function fmtPrice(v: number | null | undefined, unit: PriceUnit, nativeUnit = "Rs/quintal"): string {
  const x = priceIn(v, unit, nativeUnit);
  if (x === null) return "–";
  const digits = nativeUnit === "Rs/quintal" && unit === "kg" ? 1 : 0;
  return `${num(x, digits)} ${priceLabel(unit, nativeUnit)}`;
}
