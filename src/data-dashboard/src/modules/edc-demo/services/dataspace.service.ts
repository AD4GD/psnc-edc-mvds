import { HttpClient } from '@angular/common/http';
import { Inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { TokenClaimsService } from 'src/modules/app/auth/token-claims.service';
import { CONNECTOR_MANAGEMENT_API } from 'src/modules/app/variables';
import { CredentialClaims } from '../models/credential-claims';
import { DataspaceDescription, DataspaceView } from '../models/dataspace';

/** The data space of the whole connector, the same for all its participants. */
@Injectable({
  providedIn: 'root'
})
export class DataspaceService {
  private readonly url: string;

  constructor(
    private readonly httpClient: HttpClient,
    private readonly tokenClaims: TokenClaimsService,
    @Inject(CONNECTOR_MANAGEMENT_API) managementApiUrl: string,
  ) {
    this.url = `${managementApiUrl.replace(/\/$/, '')}/v5beta/dataspace`;
  }

  /** Only the connector's admin changes it; the connector checks the role itself. */
  canChange(): boolean {
    return ['admin', 'provisioner'].includes(this.tokenClaims.getClaims()?.['role']);
  }

  get(): Observable<DataspaceView> {
    return this.httpClient.get<DataspaceView>(this.url);
  }

  save(description: DataspaceDescription): Observable<DataspaceView> {
    return this.httpClient.put<DataspaceView>(this.url, description);
  }

  /** Back to the connector configuration alone. */
  reset(): Observable<DataspaceView> {
    return this.httpClient.delete<DataspaceView>(this.url);
  }

  /** The claims of the credentials this connector trusts, for building policies. */
  claims(): Observable<CredentialClaims[]> {
    return this.httpClient.get<CredentialClaims[]>(`${this.url}/claims`);
  }

  /** What an address publishes; the connector reads it, nothing is saved. */
  fetch(url: string): Observable<DataspaceDescription> {
    return this.httpClient.post<DataspaceDescription>(`${this.url}/fetch`, { url });
  }
}
