/**
 * Policy Definition service targeting the v5beta multi-tenant API.
 *
 * Endpoint pattern: /v5beta/participants/{participantContextId}/policydefinitions[/...]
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
import { PolicyDefinition, PolicyDefinitionInput, IdResponse, QuerySpec } from '../model';
import { TokenClaimsService } from '../../app/auth/token-claims.service';
import { CONNECTOR_MANAGEMENT_API } from '../../app/variables';

@Injectable({
  providedIn: 'root',
})
export class PolicyService {
  constructor(
    private readonly http: HttpClient,
    private readonly tokenClaims: TokenClaimsService,
    @Inject(CONNECTOR_MANAGEMENT_API) private readonly managementApiUrl: string,
  ) {}

  // ── Overloads kept for backward-compat ───────────────────────────────────────

  public createPolicy(input: PolicyDefinitionInput, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<IdResponse>;
  public createPolicy(input: PolicyDefinitionInput, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<IdResponse>>;
  public createPolicy(input: PolicyDefinitionInput, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<IdResponse>>;
  public createPolicy(input: PolicyDefinitionInput): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<IdResponse>(`${base}`, this.toJsonLdPolicyInput(input));
  }

  public deletePolicy(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<any>;
  public deletePolicy(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<any>>;
  public deletePolicy(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<any>>;
  public deletePolicy(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling deletePolicy.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.delete(`${base}/${encodeURIComponent(id)}`);
  }

  public getPolicy(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<PolicyDefinition>;
  public getPolicy(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<PolicyDefinition>>;
  public getPolicy(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<PolicyDefinition>>;
  public getPolicy(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling getPolicy.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.get<any>(`${base}/${encodeURIComponent(id)}`).pipe(
      map(item => this.toPolicyInstance(item))
    );
  }

  public queryAllPolicies(querySpec?: QuerySpec, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<Array<PolicyDefinition>>;
  public queryAllPolicies(querySpec?: QuerySpec, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<Array<PolicyDefinition>>>;
  public queryAllPolicies(querySpec?: QuerySpec, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<Array<PolicyDefinition>>>;
  public queryAllPolicies(querySpec?: QuerySpec): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<any[]>(`${base}/request`, this.toJsonLdQuerySpec(querySpec)).pipe(
      map(items => items.map(item => this.toPolicyInstance(item)))
    );
  }

  // ─────────────────────────────────────────────────────────────────────────────

  /**
   * Wraps a PolicyDefinitionInput with the JSON-LD @context and @type required
   * by the v5beta API.
   *
   * The dialog returns { '@id': string, policy: Policy } where `policy` already
   * carries its own `@type` and `@context` (ODRL).
   *
   * The v5beta API rejects empty arrays for permission/prohibition/obligation
   * with a 400 ValidationFailure, so we strip any empty arrays before sending.
   */
  private toJsonLdPolicyInput(input: PolicyDefinitionInput): Record<string, any> {
    const policy = { ...(input as any).policy };
    // Remove rule arrays that are empty — API requires at least 1 item if present
    for (const key of ['permission', 'prohibition', 'obligation'] as const) {
      if (Array.isArray(policy[key]) && policy[key].length === 0) {
        delete policy[key];
      }
    }
    return {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'PolicyDefinition',
      ...(input as any),
      policy,
    };
  }

  /**
   * Adapts a compacted JSON-LD PolicyDefinition response (v5beta) into a shape
   * compatible with the existing template.
   *
   * The v5beta API returns plain keys. The `policy` sub-object uses ODRL terms
   * (singular: `permission`, `prohibition`, `obligation`). The template binds to
   * plural forms (`permissions`, `prohibitions`, `obligations`) so we alias them.
   */
  private toPolicyInstance(raw: any): any {
    const rawPolicy = raw['policy'] ?? {};
    const policy = {
      ...rawPolicy,
      // ODRL uses singular; template expects plural
      permissions:  rawPolicy['permissions']  ?? rawPolicy['permission']  ?? [],
      prohibitions: rawPolicy['prohibitions'] ?? rawPolicy['prohibition'] ?? [],
      obligations:  rawPolicy['obligations']  ?? rawPolicy['obligation']  ?? [],
      assigner:     rawPolicy['assigner']     ?? rawPolicy['odrl:assigner']  ?? null,
      assignee:     rawPolicy['assignee']     ?? rawPolicy['odrl:assignee']  ?? null,
    };
    return {
      ...raw,
      id:     raw['@id'] ?? raw['id'],
      '@id':  raw['@id'] ?? raw['id'],
      policy,
    };
  }

  /**
   * Converts a plain QuerySpec into the JSON-LD format required by the v5beta API.
   */
  private toJsonLdQuerySpec(querySpec?: QuerySpec): Record<string, any> {
    const body: Record<string, any> = {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'QuerySpec',
      'offset': querySpec?.offset ?? 0,
      'limit':  querySpec?.limit  ?? 50,
    };
    if (querySpec?.sortOrder)  body['sortOrder']  = querySpec.sortOrder;
    if (querySpec?.sortField)  body['sortField']  = querySpec.sortField;
    if (querySpec?.filterExpression?.length) body['filterExpression'] = querySpec.filterExpression;
    return body;
  }

  /**
   * Builds the base URL for the current participant:
   *   <managementApiUrl>/v5beta/participants/<participantContextId>/policydefinitions
   */
  private participantBase(): string | null {
    const participantContextId = this.tokenClaims.getParticipantContextId();
    if (!participantContextId) {
      console.warn('PolicyService: no participant_context_id in token — cannot build API URL');
      return null;
    }
    return `${this.managementApiUrl}/v5beta/participants/${encodeURIComponent(participantContextId)}/policydefinitions`;
  }

  private missingParticipant(): Observable<never> {
    return throwError(() => new Error('No participant context ID available in token'));
  }
}
