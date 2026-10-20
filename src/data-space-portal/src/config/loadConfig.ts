import type { AppConfig } from "./AppConfig";
import type { BrandConfig } from "./brand";

type Json = Record<string, unknown>;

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
    return selected as BrandConfig;
  }
  return mergeDeep(await response.json(), selected as Json) as unknown as BrandConfig;
}

export async function loadConfig(): Promise<AppConfig> {
  const response = await fetch("/app.config.json", {
    cache: "no-store"
  });

  if (!response.ok) {
    throw new Error("Failed to load app.config.json");
  }

  const config = await response.json();
  if (config.brand?.id) {
    config.brand = await loadBrand(config.brand);
  }
  return config;
}
