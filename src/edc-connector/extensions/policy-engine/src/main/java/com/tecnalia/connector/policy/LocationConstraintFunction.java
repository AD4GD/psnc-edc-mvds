package com.tecnalia.connector.policy;

import org.eclipse.edc.demo.dcp.policy.AbstractCredentialEvaluationFunction;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.Collection;
import java.util.Objects;

import static java.lang.String.format;

/**
 * Evaluates the region/location constraint against the consumer's Verifiable Credentials.
 * <p>
 * Under DCP (EDC v0.17.0) the {@code region} claim is no longer a flat entry in the
 * {@link org.eclipse.edc.participant.spi.ParticipantAgent} claims map (as it was with the old
 * DAPS/Keycloak model). It is carried inside the presented {@code MembershipCredential}, so we read it
 * from the credential subject using the shared MVD helper.
 */
public class LocationConstraintFunction extends AbstractCredentialEvaluationFunction {

    private static final String MEMBERSHIP_CREDENTIAL_TYPE = "MembershipCredential";
    private static final String REGION_CLAIM = "region";

    private final Monitor monitor;

    public LocationConstraintFunction(Monitor monitor) {
        this.monitor = monitor;
    }

    // Registered with ContractNegotiationPolicyContext (a ParticipantAgentPolicyContext)
    public boolean evaluate(Operator operator, Object rightValue, Permission permission, ParticipantAgentPolicyContext context) {
        var participantAgent = context.participantAgent();
        if (participantAgent == null) {
            context.reportProblem("LOCATION Policy: no ParticipantAgent found on context");
            return false;
        }

        var credentialResult = getCredentialList(participantAgent);
        if (credentialResult.failed()) {
            context.reportProblem("LOCATION Policy: " + credentialResult.getFailureDetail());
            return false;
        }

        var region = credentialResult.getContent().stream()
                .filter(vc -> vc.getType().stream().anyMatch(t -> t.endsWith(MEMBERSHIP_CREDENTIAL_TYPE)))
                .flatMap(vc -> vc.getCredentialSubject().stream())
                .map(cs -> cs.getClaim(MVD_NAMESPACE, REGION_CLAIM))
                .filter(Objects::nonNull)
                .findFirst()
                .orElse(null);

        monitor.debug(format("LOCATION Policy consumer ID = %s", participantAgent.getIdentity()));
        monitor.debug(format("LOCATION Policy region (from VC) = %s", region));
        monitor.info(format("Evaluating constraint: location %s %s", operator, rightValue));

        return switch (operator) {
            case EQ  -> Objects.equals(region, rightValue);
            case NEQ -> !Objects.equals(region, rightValue);
            case IN  -> (rightValue instanceof Collection<?> c) && c.contains(region);
            default  -> false;
        };
    }
}
