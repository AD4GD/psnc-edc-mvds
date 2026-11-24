package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.CredentialProfile;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.result.Result;

/**
 * A policy concept the dataspace profile cannot evaluate. Binding it keeps stored policies fail-closed, and
 * {@link #validate} rejects new ones with a readable message instead of the generic unbound-key error.
 */
public class UnavailableConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private final String concept;
    private final CredentialProfile profile;

    public UnavailableConstraintFunction(String concept, CredentialProfile profile) {
        this.concept = concept;
        this.profile = profile;
    }

    @Override
    public boolean evaluate(Operator operator, Object rightValue, R rule, C context) {
        context.reportProblem(message());
        return false;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        return Result.failure(message());
    }

    private String message() {
        return "Constraint '%s' is not available in the '%s' credential profile".formatted(concept, profile.name().toLowerCase());
    }
}
