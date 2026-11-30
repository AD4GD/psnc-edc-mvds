import { Inject, Injectable } from "@angular/core";
import { TokenClaimsService } from "src/modules/app/auth/token-claims.service";
import { CONNECTOR_MANAGEMENT_API } from "src/modules/app/variables";

@Injectable({
  providedIn: 'root',
})
export class ManagementRouteService {
  constructor(
    private readonly tokenClaims: TokenClaimsService,
    @Inject(CONNECTOR_MANAGEMENT_API) private readonly managementApiUrl: string,
  ) {
  }

  public getManagementBaseUrl(): String {
    const participantContextId = this.tokenClaims.getParticipantContextId();
    if (!participantContextId) {
      console.warn('ManagementRouteService: participant_context_id claim is missing from the token.');
      throw new Error('Cannot determine participant context ID from token claims.');
    }

    const base = this.managementApiUrl.replace(/\/$/, '');
    return `${base}/v5beta/participants/${encodeURIComponent(participantContextId)}`;
  }
}
