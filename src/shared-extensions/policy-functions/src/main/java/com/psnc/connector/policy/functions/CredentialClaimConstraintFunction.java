package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Arrays;
import java.util.Collection;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.IN;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;
import static org.eclipse.edc.policy.model.Operator.IS_NONE_OF;
import static org.eclipse.edc.policy.model.Operator.NEQ;

/**
 * Generic constraint function that evaluates a policy leftOperand against a claim carried inside one of the
 * Verifiable Credentials presented by the counter-party. Configured with the credential type and claim to
 * read, so any claim-based constraint (purpose, location, ...) is a registration, not a new class.
 * <p>
 * Comparison is set-based: the claim value(s) and the rightOperand are both normalized to string sets, so
 * scalar and multi-valued claims/operands behave consistently. With the list operators a text operand holds several
 * values separated by commas, because EDC 0.17 does not keep a JSON array:
 * <ul>
 *     <li>{@code EQ}/{@code NEQ} — set equality / inequality</li>
 *     <li>{@code IN} — all claim values are contained in the rightOperand</li>
 *     <li>{@code IS_ANY_OF} / {@code IS_NONE_OF} — intersection is non-empty / empty</li>
 * </ul>
 * Evaluation never throws; violations of the expected shape are reported via
 * {@link ParticipantAgentPolicyContext#reportProblem(String)} and evaluate to {@code false} (fail-closed).
 */
public class CredentialClaimConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    static final Set<Operator> SUPPORTED_OPERATORS = Set.of(EQ, NEQ, IN, IS_ANY_OF, IS_NONE_OF);
    private static final Set<Operator> LIST_OPERATORS = Set.of(IN, IS_ANY_OF, IS_NONE_OF);

    private final String credentialType;
    private final String claimNamespace;
    private final String claimName;
    private final Monitor monitor;
    private final boolean logEvaluations;

    public CredentialClaimConstraintFunction(String credentialType, String claimNamespace, String claimName, Monitor monitor) {
        this(credentialType, claimNamespace, claimName, monitor, false);
    }

    public CredentialClaimConstraintFunction(String credentialType, String claimNamespace, String claimName, Monitor monitor, boolean logEvaluations) {
        this.credentialType = credentialType;
        this.claimNamespace = claimNamespace;
        this.claimName = claimName;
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
            context.reportProblem("Constraint '%s': %s".formatted(claimName, credentials.getFailureDetail()));
            return false;
        }

        var claimValues = credentials.getContent().stream()
                .filter(credential -> credential.getType().stream().anyMatch(type -> type.endsWith(credentialType)))
                .flatMap(credential -> credential.getCredentialSubject().stream())
                .map(subject -> subject.getClaim(claimNamespace, claimName))
                .filter(Objects::nonNull)
                .flatMap(CredentialClaimConstraintFunction::values)
                .collect(Collectors.toSet());

        if (claimValues.isEmpty()) {
            context.reportProblem("Constraint '%s': no '%s' presented by participant '%s' carries the claim"
                    .formatted(claimName, credentialType, context.participantAgent().getIdentity()));
            return false;
        }

        var rightValues = expected(operator, rightValue);
        var satisfied = compare(operator, claimValues, rightValues);
        if (logEvaluations) {
            monitor.debug(() -> "Constraint '%s': %s %s %s -> %s".formatted(claimName, claimValues, operator, rightValues, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (!SUPPORTED_OPERATORS.contains(operator)) {
            return Result.failure("Constraint '%s': operator %s is not supported, must be one of %s"
                    .formatted(claimName, operator, SUPPORTED_OPERATORS));
        }
        if (rightValue == null) {
            return Result.failure("Constraint '%s': rightOperand must not be null".formatted(claimName));
        }
        return Result.success();
    }

    public String name() {
        return "CredentialClaim(%s#%s)".formatted(credentialType, claimName);
    }

    static boolean compare(Operator operator, Set<String> claimValues, Set<String> rightValues) {
        return switch (operator) {
            case EQ -> claimValues.equals(rightValues);
            case NEQ -> !claimValues.equals(rightValues);
            case IN -> rightValues.containsAll(claimValues);
            case IS_ANY_OF -> claimValues.stream().anyMatch(rightValues::contains);
            case IS_NONE_OF -> claimValues.stream().noneMatch(rightValues::contains);
            default -> false;
        };
    }

    private static Set<String> expected(Operator operator, Object rightValue) {
        if (rightValue instanceof String text && LIST_OPERATORS.contains(operator)) {
            return Arrays.stream(text.split(",")).map(String::trim).filter(value -> !value.isEmpty()).collect(Collectors.toSet());
        }
        return values(rightValue).collect(Collectors.toSet());
    }

    private static Stream<String> values(Object value) {
        if (value instanceof Collection<?> collection) {
            return collection.stream().filter(Objects::nonNull).map(String::valueOf);
        }
        return Stream.of(String.valueOf(value));
    }
}
