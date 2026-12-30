package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.ClaimReference;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.DynamicAtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Prohibition;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Arrays;
import java.util.Set;
import java.util.function.Supplier;
import java.util.stream.Collectors;

/**
 * Evaluates any claim of any credential the counter-party presents, named by the leftOperand ({@link ClaimReference}).
 * Compares sets: {@code IN} needs all values of the claim among the expected ones, {@code IS_ANY_OF} at least one. Several
 * expected values go into one comma-separated string for the operators that take a list. When the claim cannot be read a permission is not given and a prohibition applies.
 */
public class ClaimConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> implements DynamicAtomicConstraintRuleFunction<R, C> {

    private static final Set<Operator> SINGLE_VALUE_OPERATORS = Set.of(Operator.EQ, Operator.NEQ);
    private static final Set<Operator> SUPPORTED_OPERATORS = Set.of(
            Operator.EQ, Operator.NEQ, Operator.IN, Operator.IS_ANY_OF, Operator.IS_NONE_OF);

    private final Supplier<String> dataspaceId;
    private final Monitor monitor;
    private final boolean logEvaluations;

    public ClaimConstraintFunction(Supplier<String> dataspaceId, Monitor monitor, boolean logEvaluations) {
        this.dataspaceId = dataspaceId;
        this.monitor = monitor;
        this.logEvaluations = logEvaluations;
    }

    @Override
    public boolean canHandle(Object leftValue) {
        return ClaimReference.isClaim(leftValue);
    }

    @Override
    public boolean evaluate(Object leftValue, Operator operator, Object rightValue, R rule, C context) {
        var validity = validate(leftValue, operator, rightValue, rule);
        if (validity.failed()) {
            return undecided(rule, context, validity.getFailureDetail());
        }
        var claim = ClaimReference.parse(leftValue).orElseThrow();
        var credentials = ParticipantCredentials.credentialsOf(context.participantAgent());
        if (credentials.failed()) {
            return undecided(rule, context, "Constraint '%s': %s".formatted(leftValue, credentials.getFailureDetail()));
        }

        var dataspace = dataspaceId.get();
        var values = credentials.getContent().stream()
                .filter(credential -> credential.getType().stream().anyMatch(type -> CredentialTypeConstraintFunction.isType(type, claim.credentialType())))
                .flatMap(credential -> claim.valuesIn(credential, dataspace))
                .collect(Collectors.toSet());
        if (values.isEmpty()) {
            return undecided(rule, context, "Constraint '%s': no credential presented by participant '%s' carries the claim"
                    .formatted(leftValue, context.participantAgent().getIdentity()));
        }

        var satisfied = compare(operator, values, expected(operator, (String) rightValue));
        if (logEvaluations) {
            monitor.debug(() -> "Constraint '%s': %s %s %s -> %s".formatted(leftValue, values, operator, rightValue, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Object leftValue, Operator operator, Object rightValue, R rule) {
        if (ClaimReference.parse(leftValue).isEmpty()) {
            return Result.failure("Constraint '%s': the claim must be named as .../claim/<credential type>/<path with dots>".formatted(leftValue));
        }
        if (!SUPPORTED_OPERATORS.contains(operator)) {
            return Result.failure("Constraint '%s': operator %s is not supported, must be one of %s".formatted(leftValue, operator, SUPPORTED_OPERATORS));
        }
        // EDC 0.17 stores a JSON array as serialized Java objects, which match nothing
        if (!(rightValue instanceof String value) || expected(operator, value).isEmpty()) {
            return Result.failure("Constraint '%s': rightOperand must be a text, several values separated by commas".formatted(leftValue));
        }
        return Result.success();
    }

    @Override
    public String name() {
        return "Claim";
    }

    private boolean undecided(R rule, C context, String problem) {
        context.reportProblem(problem);
        return rule instanceof Prohibition;
    }

    private static boolean compare(Operator operator, Set<String> claimValues, Set<String> expected) {
        return switch (operator) {
            case EQ -> claimValues.equals(expected);
            case NEQ -> !claimValues.equals(expected);
            case IN -> expected.containsAll(claimValues);
            case IS_ANY_OF -> claimValues.stream().anyMatch(expected::contains);
            case IS_NONE_OF -> claimValues.stream().noneMatch(expected::contains);
            default -> false;
        };
    }

    private static Set<String> expected(Operator operator, String rightValue) {
        var values = SINGLE_VALUE_OPERATORS.contains(operator) ? new String[]{rightValue} : rightValue.split(",");
        return Arrays.stream(values).map(String::trim).filter(value -> !value.isEmpty()).collect(Collectors.toSet());
    }
}
