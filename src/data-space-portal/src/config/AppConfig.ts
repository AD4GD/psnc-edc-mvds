import type { BrandConfig } from "./brand";

export interface AppConfig {
  apiBaseUrl: string;
  isProduction: boolean;
  keycloakUrl: string;
  keycloakRealm: string;
  keycloakClientId: string;
  // Resolved by loadConfig: /brand/<id>/brand.json merged with the block in app.config.json.
  brand?: BrandConfig;
}
