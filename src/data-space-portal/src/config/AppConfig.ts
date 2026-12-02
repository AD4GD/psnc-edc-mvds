import type { BrandConfig } from "./brand";

export interface AppConfig {
  apiBaseUrl: string;
  isProduction: boolean;
  keycloakUrl: string;
  keycloakRealm: string;
  keycloakClientId: string;
  /** Serve the mocked Data Space Hub and replace sign-in with a user switcher; absent means false. */
  useMocks?: boolean;
  // Resolved by loadConfig: /brand/<id>/brand.json (default pcss) merged with the block in app.config.json.
  brand: BrandConfig;
}
