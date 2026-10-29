import {HttpClient} from '@angular/common/http';
import {Injectable} from '@angular/core';
import { LocationStrategy } from '@angular/common';
import { AuthConfig } from 'angular-oauth2-oidc';
import { BrandConfig } from './brand';

export interface AppConfig {
  managementApiUrl: string;
  catalogUrl: string;
  storageAccount: string;
  storageExplorerLinkTemplate: string;
  theme: string;
  backendUrl?: string;
  // present if oauth2.0 is used
  oauthIssuer?: string;
  oauthClientId?: string;
  // present if api key is required by backend, and
  // the website is protected by reverse-proxy with OAuth handling
  edcApiKey?: string;
  // connector identifier for this dashboard instance (e.g., 'consumer', 'provider')
  connectorId?: string;
  // if true -> use management api v5, if not use v3/v4
  isVirtualConnector?: boolean;
  // data space branding, see brand.ts
  brand?: Partial<BrandConfig> & { id: string };
}

function mergeDeep<T>(base: T, override: Partial<T> | undefined): T {
  if (!override) {
    return base;
  }
  const out: any = Array.isArray(base) ? [...base] : { ...base };
  for (const [key, value] of Object.entries(override)) {
    const current = out[key];
    out[key] = value && typeof value === 'object' && !Array.isArray(value) && current && typeof current === 'object'
      ? mergeDeep(current, value as any)
      : value;
  }
  return out;
}

@Injectable({
  providedIn: 'root'
})
export class AppConfigService {
  config?: AppConfig;
  authConfig?: AuthConfig;
  brand?: BrandConfig;

  constructor(
    private http: HttpClient,
    private locationStrategy: LocationStrategy,
  ) {}

  loadConfig(): Promise<void> {
    let appConfigUrl = this.locationStrategy.prepareExternalUrl('assets/config/app.config.json');

    return this.http
      .get<AppConfig>(appConfigUrl)
      .toPromise()
      .then(async data => {
        this.config = data;
        await this.loadBrand(data?.brand);
        if (data?.oauthIssuer !== undefined && data?.oauthClientId !== undefined) {
          let requireHttps = false;
          if (data.oauthIssuer.includes("https")) {
            requireHttps = true;
          }

          // no offline_access: since Keycloak 26.1 a login requesting it leaves no SSO session, so a new tab must log in again
          let scopes = 'openid profile email';
          
          if (data.isVirtualConnector) {
            scopes += ' management-api:read management-api:write';
          }

          this.authConfig = {
            issuer: data.oauthIssuer,
            clientId: data.oauthClientId,
            redirectUri: window.location.origin,
            responseType: 'code',
            scope: scopes,
            showDebugInformation: true,
            sessionChecksEnabled: false,
            strictDiscoveryDocumentValidation: false, 
            requireHttps: requireHttps,
            useSilentRefresh: false,
            timeoutFactor: 0.75,
            clearHashAfterLogin: true,
            preserveRequestedRoute: true,
          };
        }
      });
  }

  private async loadBrand(selected: AppConfig['brand']): Promise<void> {
    if (!selected?.id) {
      return;
    }
    const url = this.locationStrategy.prepareExternalUrl(`assets/brand/${selected.id}/brand.json`);
    try {
      const defaults = await this.http.get<BrandConfig>(url).toPromise();
      this.brand = mergeDeep(defaults as BrandConfig, selected);
    } catch (err) {
      console.warn(`Brand '${selected.id}' has no ${url}; using the app.config.json block as is`, err);
      this.brand = selected as BrandConfig;
    }
  }

  getBrand(): BrandConfig | undefined {
    return this.brand;
  }

  getConfig(): AppConfig | undefined {
    return this.config;
  }

  getOAuthConfig(): AuthConfig | undefined {
    return this.authConfig;
  }

  isOAuthConfigured() {
    return this.getOAuthConfig() !== undefined;
  }
}
