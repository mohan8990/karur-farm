import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { api, qs } from "./api";

export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => api.get("/api/status") });
export const useCrops = () => useQuery({ queryKey: ["crops"], queryFn: () => api.get("/api/crops"), staleTime: 60_000 });
export const useAttention = () => useQuery({ queryKey: ["attention"], queryFn: () => api.get("/api/attention") });
export const useRecommend = (p: { months: number; max_ploss: number | null; irrigation: string }) =>
  useQuery({
    queryKey: ["recommend", p.months, p.max_ploss, p.irrigation],
    queryFn: () => api.get(`/api/recommend${qs({ months: p.months, max_ploss: p.max_ploss ?? undefined, irrigation: p.irrigation })}`),
    placeholderData: (prev) => prev,
    staleTime: 60_000,
  });

export type CropMeta = { crop: string; name: string; tamil: string; tier: string; category: string; label: string };

/** {crop key: catalog row}; empty until /api/crops loads. */
export function useCropMeta(): Record<string, CropMeta> {
  const q = useCrops();
  return React.useMemo(() => Object.fromEntries(((q.data?.crops ?? []) as CropMeta[]).map((c) => [c.crop, c])), [q.data]);
}

/** "Small onion (aggregatum)" -> "Small onion". */
export const shortName = (name: string | undefined, fallback = ""): string => (name ? name.split(" (")[0].split(" / ")[0] : fallback.replace(/_/g, " "));

/** {crop, label, hint} options for the crop pickers, from the catalog. */
export function cropOptions(crops: any[] | undefined, filter?: (c: any) => boolean) {
  return (crops ?? [])
    .filter((c) => (filter ? filter(c) : true))
    .map((c) => ({ crop: c.crop, label: c.label as string, hint: c.price_source !== "agmarknet" ? `(${c.price_source})` : undefined }))
    .sort((a, b) => a.label.localeCompare(b.label));
}
