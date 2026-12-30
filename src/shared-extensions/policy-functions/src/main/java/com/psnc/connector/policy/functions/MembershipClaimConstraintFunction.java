package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.PolicyVocabulary;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Set;

import static com.psnc.connector.policy.PolicyVocabulary.CLAIM_PREFIX;

/** A claim of the MembershipCredential under the name the Trust Framework gives it, compared by {@link ClaimConstraintFunction}. */
public class MembershipClaimConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> implements AtomicConstraintRuleFunction<R, C> {

    private final String claim;
    private final Set<Operator> operators;
    private final ClaimConstraintFunction<R, C> claims;

    public MembershipClaimConstraintFunction(String claim, Set<Operator> operators, Monitor monitor, boolean logEvaluations) {
        this.claim = CLAIM_PREFIX + PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE + "/" + claim;
        this.operators = operators;
        this.claims = new ClaimConstraintFunction<>(() -> null, monitor, logEvaluations);
    }

    @Override
    public boolean evaluate(Operator operator, Object rightValue, R rule, C context) {
        return claims.evaluate(claim, operator, rightValue, rule, context);
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        return operators.contains(operator)
                ? claims.validate(claim, operator, rightValue, rule)
                : Result.failure("Constraint '%s': operator %s is not supported, must be one of %s".formatted(claim, operator, operators));
    }
}
