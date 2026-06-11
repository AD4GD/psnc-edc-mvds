/**
 * Asset management service targeting the v5beta multi-tenant API.
 *
 * Endpoint pattern: /v5beta/participants/{participantContextId}/assets[/...]
 *
 * The participant context ID is read from the `participant_context_id` claim
 * of the current access token via TokenClaimsService.
 *
 * Auth headers are added by AuthHttpInterceptor.
 */
import { Inject, Injectable } from '@angular/core';
import { HttpClient, HttpContext, HttpResponse, HttpEvent } from '@angular/common/http';
import { Observable, throwError } from 'rxjs';
import { map } from 'rxjs/operators';
import { AssetInput, Asset, IdResponse, QuerySpec } from '../model';
import { TokenClaimsService } from '../../app/auth/token-claims.service';
import { CONNECTOR_MANAGEMENT_API } from '../../app/variables';

@Injectable({
  providedIn: 'root',
})
export class AssetService {
  constructor(
    private readonly http: HttpClient,
    private readonly tokenClaims: TokenClaimsService,
    @Inject(CONNECTOR_MANAGEMENT_API) private readonly managementApiUrl: string,
  ) {}

  // ── Overloads kept for backward-compat with callers that pass observe param ──

  public createAsset(assetInput: AssetInput, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<IdResponse>;
  public createAsset(assetInput: AssetInput, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<IdResponse>>;
  public createAsset(assetInput: AssetInput, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<IdResponse>>;
  public createAsset(assetInput: AssetInput): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<IdResponse>(`${base}`, this.toJsonLdAssetInput(assetInput));
  }

  public getAsset(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<Asset>;
  public getAsset(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<Asset>>;
  public getAsset(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<Asset>>;
  public getAsset(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling getAsset.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.get<any>(`${base}/${encodeURIComponent(id)}`).pipe(
      map(item => this.toAssetInstance(item))
    );
  }

  public removeAsset(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<any>;
  public removeAsset(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<any>>;
  public removeAsset(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<any>>;
  public removeAsset(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling removeAsset.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.delete(`${base}/${encodeURIComponent(id)}`);
  }

  public requestAssets(querySpec?: QuerySpec, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<Array<Asset>>;
  public requestAssets(querySpec?: QuerySpec, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<Array<Asset>>>;
  public requestAssets(querySpec?: QuerySpec, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<Array<Asset>>>;
  public requestAssets(querySpec?: QuerySpec): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<any[]>(`${base}/request`, this.toJsonLdQuerySpec(querySpec)).pipe(
      map(items => items.map(item => this.toAssetInstance(item)))
    );
  }

  // ────────────────────────────────────────────────────────────────────────────

  /**
   * Wraps an AssetInput with the JSON-LD @context and @type required by the v5beta API.
   */
  private toJsonLdAssetInput(assetInput: AssetInput): Record<string, any> {
    return {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'Asset',
      ...assetInput,
    };
  }

  /**
   * Adapts a compacted JSON-LD asset response (v5beta) into a shape compatible
   * with the existing template, which calls .optionalValue(prefix, name).
   *
   * The v5beta API returns plain keys ("name", "contenttype", etc.) instead of
   * the expanded JSON-LD namespace keys the old EDC client library used.
   * We attach a simple optionalValue() shim that ignores the prefix and reads
   * the plain key directly.
   */
  private toAssetInstance(raw: any): any {
    const withAccessor = (obj: Record<string, any>) => ({
      ...obj,
      optionalValue: (_prefix: string, name: string) => obj?.[name] ?? null,
    });
    return {
      ...raw,
      id: raw['@id'] ?? raw['id'],
      properties: withAccessor(raw['properties'] ?? {}),
      dataAddress: withAccessor(raw['dataAddress'] ?? {}),
    };
  }

  /**
   * Converts a plain QuerySpec into the JSON-LD format required by the v5beta management API.
   *
   * The v5beta API requires:
   *   {
   *     "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
   *     "@type": "QuerySpec",
   *     "offset": 0,
   *     "limit": 50,
   *     ...
   *   }
   */
  private toJsonLdQuerySpec(querySpec?: QuerySpec): Record<string, any> {
    const body: Record<string, any> = {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'QuerySpec',
      'offset': querySpec?.offset ?? 0,
      'limit': querySpec?.limit ?? 50,
    };
    if (querySpec?.sortOrder) {
      body['sortOrder'] = querySpec.sortOrder;
    }
    if (querySpec?.sortField) {
      body['sortField'] = querySpec.sortField;
    }
    if (querySpec?.filterExpression?.length) {
      body['filterExpression'] = querySpec.filterExpression;
    }
    return body;
  }

  /**
   * Builds the base URL for the current participant:
   *   <managementApiUrl>/v5beta/participants/<participantContextId>/assets
   */
  private participantBase(): string | null {
    const participantContextId = this.tokenClaims.getParticipantContextId();
    if (!participantContextId) {
      console.warn('AssetService: participant_context_id claim is missing from the token.');
      return null;
    }
    const base = this.managementApiUrl.replace(/\/$/, '');
    return `${base}/v5beta/participants/${encodeURIComponent(participantContextId)}/assets`;
  }

  private missingParticipant(): Observable<never> {
    return throwError(() => new Error('Cannot perform asset operation: participant_context_id claim is missing from the access token.'));
  }
}

