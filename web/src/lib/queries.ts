import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => api.get("/api/status") });
export const useCrops = () => useQuery({ queryKey: ["crops"], queryFn: () => api.get("/api/crops"), staleTime: 60_000 });

/** {crop, label, hint} options for the crop pickers, from the catalog. */
export function cropOptions(crops: any[] | undefined, filter?: (c: any) => boolean) {
  return (crops ?? [])
    .filter((c) => (filter ? filter(c) : true))
    .map((c) => ({ crop: c.crop, label: c.label as string, hint: c.price_source !== "agmarknet" ? `(${c.price_source})` : undefined }))
    .sort((a, b) => a.label.localeCompare(b.label));
}
