import type { Bbox } from "../api/types";
import type { BrandConfig } from "./brand";

export interface AppConfig {
  apiBaseUrl: string;
  isProduction: boolean;
  keycloakUrl: string;
  keycloakRealm: string;
  keycloakClientId: string;
  /** Serve the mocked Data Space Hub and replace sign-in with a user switcher; absent means false. */
  useMocks?: boolean;
  /** The maps of the catalogue: tile URL template, its attribution (HTML) and the initial view; see README, "Maps". */
  map?: { tiles?: string; attribution?: string; view?: Bbox };
  // Resolved by loadConfig: /brand/<id>/brand.json (default pcss) merged with the block in app.config.json.
  brand: BrandConfig;
}
