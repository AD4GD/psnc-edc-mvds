package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.IShareClaims;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import static org.eclipse.edc.policy.model.Operator.EQ;

/**
 * Evaluates the {@code legalAdherence} concept against iSHARE's {@code dataspaces[].legalAdherence} and
 * {@code roles[].legalAdherence} claims ("yes"/"no", also accepted as booleans).
 */
public class LegalAdherenceConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private final Monitor monitor;
    private final boolean logEvaluations;

    public LegalAdherenceConstraintFunction(Monitor monitor, boolean logEvaluations) {
        this.monitor = monitor;
        this.logEvaluations = logEvaluations;
    }

    @Override
    public boolean evaluate(Operator operator, Object rightValue, R rule, C context) {
        var validity = validate(operator, rightValue, rule);
        if (validity.failed()) {
            context.reportProblem(validity.getFailureDetail());
            return false;
        }

        var credentials = ParticipantCredentials.credentialsOf(context.participantAgent());
        if (credentials.failed()) {
            context.reportProblem("Legal adherence constraint: " + credentials.getFailureDetail());
            return false;
        }

        var values = credentials.getContent().stream()
                .filter(RoleConstraintFunction::isIShareMembership)
                .flatMap(credential -> IShareClaims.legalAdherence(credential).stream())
                .collect(java.util.stream.Collectors.toSet());
        if (values.isEmpty()) {
            context.reportProblem("Legal adherence constraint: no iSHARE membership credential of participant '%s' carries the claim"
                    .formatted(context.participantAgent().getIdentity()));
            return false;
        }

        var expected = booleanValue(rightValue);
        var satisfied = values.contains(expected);
        if (logEvaluations) {
            monitor.debug(() -> "Legal adherence constraint: %s eq %s -> %s".formatted(values, expected, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (operator != EQ) {
            return Result.failure("Legal adherence constraint: operator %s is not supported, must be EQ".formatted(operator));
        }
        if (booleanValue(rightValue) == null) {
            return Result.failure("Legal adherence constraint: rightOperand must be a boolean");
        }
        return Result.success();
    }

    private static Boolean booleanValue(Object value) {
        if (value instanceof Boolean bool) {
            return bool;
        }
        if (value == null) {
            return null;
        }
        var text = String.valueOf(value).trim();
        if (text.equalsIgnoreCase("true") || text.equalsIgnoreCase("yes")) {
            return true;
        }
        if (text.equalsIgnoreCase("false") || text.equalsIgnoreCase("no")) {
            return false;
        }
        return null;
    }
}
