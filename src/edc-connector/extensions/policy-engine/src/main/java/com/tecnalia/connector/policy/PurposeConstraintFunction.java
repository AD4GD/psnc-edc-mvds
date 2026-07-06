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
 * Evaluates the purpose constraint against the consumer's Verifiable Credentials.
 * <p>
 * Under DCP (EDC v0.17.0) the {@code purpose} claim is carried inside the presented
 * {@code MembershipCredential} instead of being a flat claim on the {@code ParticipantAgent}
 * (as it was with the old DAPS/Keycloak model).
 */
public class PurposeConstraintFunction extends AbstractCredentialEvaluationFunction {

    private static final String MEMBERSHIP_CREDENTIAL_TYPE = "MembershipCredential";
    private static final String PURPOSE_CLAIM = "purpose";

    private final Monitor monitor;

    public PurposeConstraintFunction(Monitor monitor) {
        this.monitor = monitor;
    }

    // Registered with ContractNegotiationPolicyContext (a ParticipantAgentPolicyContext)
    public boolean evaluate(Operator operator, Object rightValue, Permission rule, ParticipantAgentPolicyContext context) {
        var participantAgent = context.participantAgent();
        if (participantAgent == null) {
            context.reportProblem("PURPOSE Policy: no ParticipantAgent found on context");
            return false;
        }

        var credentialResult = getCredentialList(participantAgent);
        if (credentialResult.failed()) {
            context.reportProblem("PURPOSE Policy: " + credentialResult.getFailureDetail());
            return false;
        }

        var purpose = credentialResult.getContent().stream()
                .filter(vc -> vc.getType().stream().anyMatch(t -> t.endsWith(MEMBERSHIP_CREDENTIAL_TYPE)))
                .flatMap(vc -> vc.getCredentialSubject().stream())
                .map(cs -> cs.getClaim(MVD_NAMESPACE, PURPOSE_CLAIM))
                .filter(Objects::nonNull)
                .findFirst()
                .orElse(null);

        monitor.debug(format("PURPOSE Policy consumer ID = %s", participantAgent.getIdentity()));
        monitor.debug(format("PURPOSE Policy purpose (from VC) = %s", purpose));
        monitor.info(format("Evaluating constraint: purpose %s %s", operator, rightValue));

        return switch (operator) {
            case EQ  -> Objects.equals(purpose, rightValue);
            case NEQ -> !Objects.equals(purpose, rightValue);
            case IN  -> (rightValue instanceof Collection<?> c) && c.contains(purpose);
            default  -> false;
        };
    }
}
