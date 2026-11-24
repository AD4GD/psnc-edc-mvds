package com.psnc.connector.policy.functions;

import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static com.psnc.connector.policy.functions.Credentials.agent;
import static com.psnc.connector.policy.functions.Credentials.credential;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class LegalAdherenceConstraintFunctionTest {

    private static final String MEMBERSHIP = "TrustedParticipantCredential";

    private final ParticipantAgentPolicyContext context = mock();
    private final LegalAdherenceConstraintFunction<Rule, ParticipantAgentPolicyContext> function =
            new LegalAdherenceConstraintFunction<>(mock(Monitor.class), false);

    @Test
    void readsLegalAdherenceFromAFrameworkRole() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of(
                "frameworks", List.of(Map.of("roles", List.of(Map.of("type", "ServiceProvider", "legalAdherence", "yes"))))))));

        assertThat(function.evaluate(Operator.EQ, true, null, context)).isTrue();
        assertThat(function.evaluate(Operator.EQ, "true", null, context)).isTrue();
        assertThat(function.evaluate(Operator.EQ, false, null, context)).isFalse();
    }

    @Test
    void readsLegalAdherenceFromADataspace() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of(
                "dataspaces", List.of(Map.of("legalAdherence", false))))));

        assertThat(function.evaluate(Operator.EQ, false, null, context)).isTrue();
    }

    @Test
    void failsClosedWhenTheClaimIsMissing() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of())));

        assertThat(function.evaluate(Operator.EQ, true, null, context)).isFalse();
        verify(context).reportProblem(contains("carries the claim"));
    }

    @Test
    void rejectsUnsupportedOperatorsAndOperands() {
        assertThat(function.validate(Operator.NEQ, true, null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, "maybe", null).failed()).isTrue();
    }
}
