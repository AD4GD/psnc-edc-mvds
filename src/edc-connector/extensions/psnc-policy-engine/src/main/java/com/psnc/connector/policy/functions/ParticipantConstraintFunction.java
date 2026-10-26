package com.psnc.connector.policy.functions;

import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Arrays;
import java.util.Set;
import java.util.stream.Collectors;

import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;
import static org.eclipse.edc.policy.model.Operator.IS_NONE_OF;
import static org.eclipse.edc.policy.model.Operator.NEQ;

/**
 * Restricts a rule to participants by DID, compared verbatim with the identity the counter-party is authenticated as:
 * {@code EQ} / {@code IS_ANY_OF} are satisfied by the listed participants, {@code NEQ} / {@code IS_NONE_OF} by everyone
 * else. The rightOperand is one DID or a comma-separated list of DIDs. A JSON array is rejected, because EDC stores
 * array operands in a form that no longer matches anything (see README).
 */
public class ParticipantConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private static final Set<Operator> SUPPORTED_OPERATORS = Set.of(EQ, NEQ, IS_ANY_OF, IS_NONE_OF);

    private final Monitor monitor;
    private final boolean logEvaluations;

    public ParticipantConstraintFunction(Monitor monitor, boolean logEvaluations) {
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

        var agent = context.participantAgent();
        var identity = agent != null ? agent.getIdentity() : null;
        if (identity == null) {
            context.reportProblem("Participant constraint: the requesting participant has no identity");
            return false;
        }

        var listed = participants(rightValue).contains(identity);
        var satisfied = operator == EQ || operator == IS_ANY_OF ? listed : !listed;
        if (logEvaluations) {
            monitor.debug(() -> "Participant constraint: %s %s '%s' -> %s".formatted(identity, operator, rightValue, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (!SUPPORTED_OPERATORS.contains(operator)) {
            return Result.failure("Participant constraint: operator %s is not supported, must be one of %s"
                    .formatted(operator, SUPPORTED_OPERATORS));
        }
        if (!(rightValue instanceof String) || participants(rightValue).isEmpty()) {
            return Result.failure("Participant constraint: rightOperand must be a DID or a comma-separated list of DIDs, not %s"
                    .formatted(rightValue));
        }
        return Result.success();
    }

    public String name() {
        return "Participant";
    }

    private static Set<String> participants(Object rightValue) {
        return Arrays.stream(String.valueOf(rightValue).split(","))
                .map(String::trim)
                .filter(did -> !did.isEmpty())
                .collect(Collectors.toSet());
    }
}
