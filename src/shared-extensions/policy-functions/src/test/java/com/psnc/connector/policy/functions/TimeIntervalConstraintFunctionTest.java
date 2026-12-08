package com.psnc.connector.policy.functions;

import org.eclipse.edc.policy.engine.spi.PolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyContextImpl;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class TimeIntervalConstraintFunctionTest {

    private final Clock clock = Clock.fixed(Instant.parse("2026-06-15T12:00:00Z"), ZoneOffset.UTC);
    private final Monitor monitor = mock(Monitor.class);
    private final TimeIntervalConstraintFunction<Permission, PolicyContext> function =
            new TimeIntervalConstraintFunction<>(clock, monitor);

    @Test
    void evaluate_insideWindow() {
        var context = new TestPolicyContext();

        assertThat(function.evaluate(Operator.GEQ, "2026-01-01T00:00:00Z", null, context)).isTrue();
        assertThat(function.evaluate(Operator.LEQ, "2026-12-31T23:59:59Z", null, context)).isTrue();
    }

    @Test
    void evaluate_outsideWindow() {
        var context = new TestPolicyContext();

        assertThat(function.evaluate(Operator.LT, "2026-01-01T00:00:00Z", null, context)).isFalse();
        assertThat(function.evaluate(Operator.GT, "2026-12-31T23:59:59Z", null, context)).isFalse();
    }

    @Test
    void evaluate_dateOnlyOperand_isMidnightUtc() {
        var context = new TestPolicyContext();

        assertThat(function.evaluate(Operator.GEQ, "2026-06-15", null, context)).isTrue();
        assertThat(function.evaluate(Operator.LEQ, "2026-06-15", null, context)).isFalse();
    }

    @Test
    void evaluate_malformedOperand_failsClosed() {
        var context = new TestPolicyContext();

        assertThat(function.evaluate(Operator.GEQ, "not-a-date", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void evaluate_unsupportedOperator_failsClosed() {
        var context = new TestPolicyContext();

        assertThat(function.evaluate(Operator.IN, "2026-01-01T00:00:00Z", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void validate() {
        assertThat(function.validate(Operator.GEQ, "2026-01-01T00:00:00Z", null).succeeded()).isTrue();
        assertThat(function.validate(Operator.LEQ, "2026-01-01", null).succeeded()).isTrue();
        assertThat(function.validate(Operator.GEQ, "not-a-date", null).failed()).isTrue();
        assertThat(function.validate(Operator.IN, "2026-01-01T00:00:00Z", null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, null, null).failed()).isTrue();
    }

    private static class TestPolicyContext extends PolicyContextImpl {
        @Override
        public String scope() {
            return "test";
        }
    }
}
