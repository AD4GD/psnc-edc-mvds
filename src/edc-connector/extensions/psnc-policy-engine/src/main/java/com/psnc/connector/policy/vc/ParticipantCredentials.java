package com.psnc.connector.policy.vc;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.spi.result.Result;

import java.util.List;

/**
 * Reads the Verifiable Credentials that the DCP identity layer attaches to the {@link ParticipantAgent}
 * under the {@value #VC_CLAIM} claim. The credentials have already been signature-, trust- and
 * validity-checked by the identity layer before they reach the policy engine, so constraint functions
 * only need to evaluate their business predicate on the claims.
 */
public final class ParticipantCredentials {

    public static final String VC_CLAIM = "vc";

    private ParticipantCredentials() {
    }

    public static Result<List<VerifiableCredential>> credentialsOf(ParticipantAgent agent) {
        if (agent == null) {
            return Result.failure("No ParticipantAgent present on the policy context");
        }
        var claim = agent.getClaims().get(VC_CLAIM);
        if (claim == null) {
            return Result.failure("ParticipantAgent does not carry a '%s' claim".formatted(VC_CLAIM));
        }
        if (!(claim instanceof List<?> list)) {
            return Result.failure("The '%s' claim must be a %s but was %s"
                    .formatted(VC_CLAIM, List.class.getName(), claim.getClass().getName()));
        }
        var credentials = list.stream()
                .filter(VerifiableCredential.class::isInstance)
                .map(VerifiableCredential.class::cast)
                .toList();
        if (credentials.isEmpty()) {
            return Result.failure("The '%s' claim does not contain any VerifiableCredentials".formatted(VC_CLAIM));
        }
        return Result.success(credentials);
    }
}
