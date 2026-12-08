package com.psnc.connector.policy.functions;

import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.engine.spi.PolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeParseException;
import java.util.Set;

import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.GEQ;
import static org.eclipse.edc.policy.model.Operator.GT;
import static org.eclipse.edc.policy.model.Operator.LEQ;
import static org.eclipse.edc.policy.model.Operator.LT;
import static org.eclipse.edc.policy.model.Operator.NEQ;

/**
 * Compares the evaluation time against an ISO-8601 rightOperand, e.g. a pair of
 * {@code timeInterval GEQ 2026-01-01T00:00:00Z} and {@code timeInterval LEQ 2026-12-31T23:59:59Z}
 * constraints expresses a usage window. Works in any policy scope (no participant credentials needed),
 * including the policy monitor for continuous enforcement of running transfers.
 * <p>
 * Malformed operands are rejected at policy-definition time via {@link #validate} and reported (never
 * thrown) at evaluation time. For agreement validity windows relative to the signing time, prefer the
 * EDC built-in {@code inForceDate} constraint, which supports {@code contractAgreement+30d} expressions.
 */
public class TimeIntervalConstraintFunction<R extends Rule, C extends PolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private static final Set<Operator> SUPPORTED_OPERATORS = Set.of(EQ, NEQ, GT, GEQ, LT, LEQ);

    private final Clock clock;
    private final Monitor monitor;
    private final boolean logEvaluations;

    public TimeIntervalConstraintFunction(Clock clock, Monitor monitor) {
        this(clock, monitor, false);
    }

    public TimeIntervalConstraintFunction(Clock clock, Monitor monitor, boolean logEvaluations) {
        this.clock = clock;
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

        var bound = parseInstant(rightValue).getContent();
        var now = clock.instant();
        var satisfied = switch (operator) {
            case EQ -> now.equals(bound);
            case NEQ -> !now.equals(bound);
            case LT -> now.isBefore(bound);
            case LEQ -> !now.isAfter(bound);
            case GT -> now.isAfter(bound);
            case GEQ -> !now.isBefore(bound);
            default -> false;
        };
        if (logEvaluations) {
            monitor.debug(() -> "Constraint 'timeInterval': now=%s %s %s -> %s".formatted(now, operator, bound, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (!SUPPORTED_OPERATORS.contains(operator)) {
            return Result.failure("Constraint 'timeInterval': operator %s is not supported, must be one of %s"
                    .formatted(operator, SUPPORTED_OPERATORS));
        }
        var parsed = parseInstant(rightValue);
        return parsed.failed()
                ? Result.failure("Constraint 'timeInterval': " + parsed.getFailureDetail())
                : Result.success();
    }

    public String name() {
        return "TimeInterval";
    }

    /** Accepts ISO-8601 date-times with offset ({@code 2026-09-30T23:00:00Z}) or plain dates ({@code 2026-09-30}, midnight UTC). */
    private static Result<Instant> parseInstant(Object value) {
        if (value == null) {
            return Result.failure("rightOperand must not be null");
        }
        var text = String.valueOf(value).trim();
        try {
            return Result.success(OffsetDateTime.parse(text).toInstant());
        } catch (DateTimeParseException ignored) {
            // fall through to the date-only format
        }
        try {
            return Result.success(LocalDate.parse(text).atStartOfDay(ZoneOffset.UTC).toInstant());
        } catch (DateTimeParseException e) {
            return Result.failure("rightOperand '%s' is not an ISO-8601 date or date-time".formatted(text));
        }
    }
}
