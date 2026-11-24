package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

/**
 * Requires the counter-party to hold a credential of a given type, e.g.
 * {@code credential EQ FrameworkComplianceCredential}. Type names match either verbatim or as the last segment
 * of an expanded JSON-LD IRI.
 */
public class CredentialTypeConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private final Monitor monitor;
    private final boolean logEvaluations;

    public CredentialTypeConstraintFunction(Monitor monitor, boolean logEvaluations) {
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
            context.reportProblem("Credential constraint: " + credentials.getFailureDetail());
            return false;
        }

        var expected = String.valueOf(rightValue).trim();
        var held = credentials.getContent().stream()
                .flatMap(credential -> credential.getType().stream())
                .anyMatch(type -> isType(type, expected));
        var satisfied = operator == Operator.EQ ? held : !held;
        if (logEvaluations) {
            monitor.debug(() -> "Credential constraint: participant '%s' holds %s: %s"
                    .formatted(context.participantAgent().getIdentity(), expected, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (operator != Operator.EQ && operator != Operator.NEQ) {
            return Result.failure("Credential constraint: operator %s is not supported, must be EQ or NEQ".formatted(operator));
        }
        if (!(rightValue instanceof String type) || type.isBlank()) {
            return Result.failure("Credential constraint: rightOperand must be a credential type");
        }
        return Result.success();
    }

    // a JSON-LD credential may carry the expanded type IRI instead of the bare name
    static boolean isType(String type, String expected) {
        return type.equals(expected) || type.endsWith("#" + expected) || type.endsWith("/" + expected);
    }
}
