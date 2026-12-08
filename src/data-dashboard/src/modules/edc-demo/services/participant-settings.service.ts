import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { defer, Observable, of, throwError } from 'rxjs';
import { catchError, map, shareReplay, tap } from 'rxjs/operators';
import { ManagementRouteService } from 'src/modules/management-api-client/common/managementRoute.service';
import { catalogsOf, FederatedCatalog, ParticipantSettings } from '../models/federated-catalogs';

/** The participant settings of the connector and the Federated Catalog chosen in this browser. */
@Injectable({
  providedIn: 'root'
})
export class ParticipantSettingsService {
  private static readonly SELECTED_CATALOG_KEY = 'edc-dashboard.federated-catalog';

  private catalogs?: Observable<FederatedCatalog[]>;
  private identity?: Observable<string | undefined>;
  private identityUrl?: string;
  private catalogsUrl?: string;
  private selection?: string;

  constructor(
    private readonly httpClient: HttpClient,
    private readonly managementRouteService: ManagementRouteService,
  ) { }

  getSettings(): Observable<ParticipantSettings> {
    return this.httpClient.get<ParticipantSettings>(this.settingsUrl()).pipe(tap(settings => this.remember(settings)));
  }

  /** Applies all changes or none; a null value removes a setting. */
  updateSettings(changes: Record<string, unknown>): Observable<ParticipantSettings> {
    return this.httpClient.patch<ParticipantSettings>(this.settingsUrl(), changes).pipe(tap(settings => this.remember(settings)));
  }

  /** A secret setting's stored value; the view only says whether it is set. */
  secret(key: string): Observable<string> {
    return this.httpClient.get<{ value: string }>(`${this.settingsUrl()}/${encodeURIComponent(key)}/secret`).pipe(map(answer => answer.value));
  }

  /** The configured catalogs: one request per participant context, refreshed whenever the settings are read or changed. */
  federatedCatalogs(): Observable<FederatedCatalog[]> {
    return defer(() => {
      const url = this.settingsUrl();
      if (!this.catalogs || this.catalogsUrl !== url) {
        this.catalogsUrl = url;
        this.catalogs = this.httpClient.get<ParticipantSettings>(url).pipe(
          map(catalogsOf),
          catchError(error => {
            this.catalogs = undefined;
            return throwError(() => error);
          }),
          shareReplay(1),
        );
      }
      return this.catalogs;
    });
  }

  /** This participant's DID, undefined when the connector cannot tell; one request per participant context. */
  participantId(): Observable<string | undefined> {
    return defer(() => {
      const url = `${this.managementRouteService.getManagementBaseUrl()}/identity`;
      if (!this.identity || this.identityUrl !== url) {
        this.identityUrl = url;
        this.identity = this.httpClient.get<{ participantId: string }>(url).pipe(
          map(identity => identity.participantId),
          catchError(() => of(undefined)),
          shareReplay(1),
        );
      }
      return this.identity;
    });
  }

  /** Starts loading the catalog list in the background, so the Catalog Browser does not wait for it. */
  prefetch(): void {
    this.federatedCatalogs().subscribe({ error: () => undefined });
  }

  /** The remembered catalog if it still exists, the first one otherwise. */
  selectedCatalog(catalogs: FederatedCatalog[]): string | undefined {
    const remembered = this.readSelection();
    return catalogs.some(c => c.name === remembered) ? remembered : catalogs[0]?.name;
  }

  selectCatalog(name: string): void {
    try {
      localStorage.setItem(ParticipantSettingsService.SELECTED_CATALOG_KEY, name);
    } catch {
      // storage unavailable (private mode, blocked site data): the choice lasts until reload only
    }
    this.selection = name;
  }

  private readSelection(): string | undefined {
    try {
      return this.selection ?? localStorage.getItem(ParticipantSettingsService.SELECTED_CATALOG_KEY) ?? undefined;
    } catch {
      return this.selection;
    }
  }

  private remember(settings: ParticipantSettings): void {
    this.catalogsUrl = this.settingsUrl();
    this.catalogs = of(catalogsOf(settings));
  }

  private settingsUrl(): string {
    return `${this.managementRouteService.getManagementBaseUrl()}/settings`;
  }
}
