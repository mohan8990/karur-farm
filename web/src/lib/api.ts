// Thin fetch helpers. Every page reads its data from the FastAPI backend (`farm serve`).
export class ApiError extends Error {
  status: number;
  body: any;
  constructor(status: number, message: string, body?: any) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

async function handle(r: Response) {
  const ct = r.headers.get("content-type") || "";
  const body = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const msg = typeof body === "object" ? body?.detail ?? JSON.stringify(body) : body;
    throw new ApiError(r.status, typeof msg === "string" ? msg : JSON.stringify(msg), body);
  }
  return body;
}

export function qs(params: Record<string, any>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v === undefined || v === null || v === "") return;
    p.set(k, Array.isArray(v) ? v.join(",") : String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const api = {
  get: (url: string) => fetch(url).then(handle),
  text: (url: string) => fetch(url).then((r) => (r.ok ? r.text() : handle(r))),
  post: (url: string, body?: any) =>
    fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) }).then(handle),
  put: (url: string, body: any) =>
    fetch(url, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(handle),
  upload: (url: string, form: FormData) => fetch(url, { method: "POST", body: form }).then(handle),
};
