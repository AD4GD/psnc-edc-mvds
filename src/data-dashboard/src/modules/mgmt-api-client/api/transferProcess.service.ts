/**
 * Transfer Process service targeting the v5beta multi-tenant API.
 *
 * Endpoint pattern: /v5beta/participants/{participantContextId}/transferprocesses[/...]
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
import { TransferProcessState, TransferProcess, TransferProcessInput, QuerySpec, IdResponse } from '../model';
import { TokenClaimsService } from '../../app/auth/token-claims.service';
import { CONNECTOR_MANAGEMENT_API } from '../../app/variables';

@Injectable({
  providedIn: 'root',
})
export class TransferProcessService {
  constructor(
    private readonly http: HttpClient,
    private readonly tokenClaims: TokenClaimsService,
    @Inject(CONNECTOR_MANAGEMENT_API) private readonly managementApiUrl: string,
  ) {}

  // ── Overloads kept for backward-compat with callers that pass observe param ──

  public cancelTransferProcess(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<any>;
  public cancelTransferProcess(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<any>>;
  public cancelTransferProcess(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<any>>;
  public cancelTransferProcess(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling cancelTransferProcess.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post(`${base}/${encodeURIComponent(id)}/terminate`, {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'TerminateTransfer',
      reason: 'Call by DataDashboard.',
    });
  }

  public deprovisionTransferProcess(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<any>;
  public deprovisionTransferProcess(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<any>>;
  public deprovisionTransferProcess(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<any>>;
  public deprovisionTransferProcess(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling deprovisionTransferProcess.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post(`${base}/${encodeURIComponent(id)}/deprovision`, null);
  }

  public getTransferProcess(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<TransferProcess>;
  public getTransferProcess(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<TransferProcess>>;
  public getTransferProcess(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<TransferProcess>>;
  public getTransferProcess(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling getTransferProcess.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.get<any>(`${base}/${encodeURIComponent(id)}`).pipe(
      map(item => this.toTransferProcessInstance(item))
    );
  }

  public getTransferProcessState(id: string, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<TransferProcessState>;
  public getTransferProcessState(id: string, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<TransferProcessState>>;
  public getTransferProcessState(id: string, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<TransferProcessState>>;
  public getTransferProcessState(id: string): Observable<any> {
    if (!id) throw new Error('Required parameter id was null or undefined when calling getTransferProcessState.');
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.get<TransferProcessState>(`${base}/${encodeURIComponent(id)}/state`);
  }

  public initiateTransfer(transferRequestInput: TransferProcessInput, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<IdResponse>;
  public initiateTransfer(transferRequestInput: TransferProcessInput, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<IdResponse>>;
  public initiateTransfer(transferRequestInput: TransferProcessInput, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<IdResponse>>;
  public initiateTransfer(transferRequestInput: TransferProcessInput): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<any>(`${base}`, this.toJsonLdTransferRequest(transferRequestInput)).pipe(
      map(response => ({
        ...response,
        id: response['@id'] ?? response['id'],
      }))
    );
  }

  public queryAllTransferProcesses(querySpec?: QuerySpec, observe?: 'body', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<Array<TransferProcess>>;
  public queryAllTransferProcesses(querySpec?: QuerySpec, observe?: 'response', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpResponse<Array<TransferProcess>>>;
  public queryAllTransferProcesses(querySpec?: QuerySpec, observe?: 'events', reportProgress?: boolean, options?: { httpHeaderAccept?: string; context?: HttpContext }): Observable<HttpEvent<Array<TransferProcess>>>;
  public queryAllTransferProcesses(querySpec?: QuerySpec): Observable<any> {
    const base = this.participantBase();
    if (!base) return this.missingParticipant();
    return this.http.post<any[]>(`${base}/request`, this.toJsonLdQuerySpec(querySpec)).pipe(
      map(items => items.map(item => this.toTransferProcessInstance(item)))
    );
  }

  // ────────────────────────────────────────────────────────────────────────────

  /**
   * Normalizes a v5beta JSON-LD transfer process response into a shape
   * compatible with the existing templates and components.
   *
   * The v5beta API returns compacted JSON-LD (plain keys like "state",
   * "contractId", etc.) plus "@id" for the resource ID.
   * We surface `id` from `@id` and attach a `mandatoryValue()` shim so that
   * template calls like `item.mandatoryValue('edc', 'stateTimestamp')` work.
   */
  private toTransferProcessInstance(raw: any): any {
    const id = raw['@id'] ?? raw['id'];
    const withAccessor = (obj: Record<string, any>) => ({
      ...obj,
      mandatoryValue: (prefix: string, name: string) =>
        obj?.[`${prefix}:${name}`] ?? obj?.[name] ?? null,
    });
    return {
      ...raw,
      id,
      '@id': id,
      state: raw['state'] ?? null,
      contractId: raw['contractId'] ?? null,
      assetId: raw['assetId'] ?? null,
      connectorId: raw['connectorId'] ?? raw['counterPartyId'] ?? null,
      mandatoryValue: (prefix: string, name: string) =>
        raw?.[`${prefix}:${name}`] ?? raw?.[name] ?? null,
      dataDestination: raw['dataDestination']
        ? withAccessor(raw['dataDestination'])
        : undefined,
    };
  }

  /**
   * Wraps a TransferProcessInput with the JSON-LD @context and @type required
   * by the v5beta API. If the caller already embedded @context (i.e. built the
   * payload explicitly), it is passed through unchanged.
   */
  private toJsonLdTransferRequest(input: TransferProcessInput | Record<string, any>): Record<string, any> {
    if ((input as any)['@context']) {
      return input as Record<string, any>;
    }
    return {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'TransferRequest',
      ...(input as Record<string, any>),
    };
  }

  /**
   * Converts a plain QuerySpec into the JSON-LD format required by the v5beta API.
   */
  private toJsonLdQuerySpec(querySpec?: QuerySpec): Record<string, any> {
    const body: Record<string, any> = {
      '@context': ['https://w3id.org/edc/connector/management/v2'],
      '@type': 'QuerySpec',
      offset: querySpec?.offset ?? 0,
      limit: querySpec?.limit ?? 50,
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
   *   <managementApiUrl>/v5beta/participants/<participantContextId>/transferprocesses
   */
  private participantBase(): string | null {
    const participantContextId = this.tokenClaims.getParticipantContextId();
    if (!participantContextId) {
      console.warn('TransferProcessService: participant_context_id claim is missing from the token.');
      return null;
    }
    const base = this.managementApiUrl.replace(/\/$/, '');
    return `${base}/v5beta/participants/${encodeURIComponent(participantContextId)}/transferprocesses`;
  }

  private missingParticipant(): Observable<never> {
    return throwError(() => new Error('Cannot perform transfer process operation: participant_context_id claim is missing from the access token.'));
  }
}
