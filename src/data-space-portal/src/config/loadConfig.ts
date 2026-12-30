import type { AppConfig } from "./AppConfig";
import { DEFAULT_BRAND_ID, type BrandConfig } from "./brand";

type Json = Record<string, unknown>;

/** Mock only: the brand chosen in the mock toolbar, stored per browser. */
export const MOCK_BRAND_KEY = "ptf-portal-mock-brand-v1";

function mergeDeep(base: Json, override: Json): Json {
  const out: Json = { ...base };
  for (const [key, value] of Object.entries(override)) {
    const current = out[key];
    const bothObjects =
      value && typeof value === "object" && !Array.isArray(value) &&
      current && typeof current === "object" && !Array.isArray(current);
    out[key] = bothObjects ? mergeDeep(current as Json, value as Json) : value;
  }
  return out;
}

async function loadBrand(selected: { id: string } & Partial<BrandConfig>): Promise<BrandConfig> {
  const response = await fetch(`/brand/${selected.id}/brand.json`, { cache: "no-store" });
  if (!response.ok) {
    console.warn(`Brand '${selected.id}' has no /brand/${selected.id}/brand.json; using app.config.json as is`);
    return { name: "Data Space Portal", logo: "/logo.png", ...selected } as BrandConfig;
  }
  return mergeDeep(await response.json(), selected as Json) as unknown as BrandConfig;
}

function mockBrand(): { id: string } | null {
  try {
    const id = localStorage.getItem(MOCK_BRAND_KEY);
    return id ? { id } : null;
  } catch {
    return null;
  }
}

export async function loadConfig(): Promise<AppConfig> {
  const response = await fetch("/app.config.json", {
    cache: "no-store"
  });

  if (!response.ok) {
    throw new Error("Failed to load app.config.json");
  }

  const config = await response.json();
  const selected = (config.useMocks && mockBrand()) || config.brand || {};
  config.brand = await loadBrand({ ...selected, id: selected.id ?? DEFAULT_BRAND_ID });
  return config;
}
