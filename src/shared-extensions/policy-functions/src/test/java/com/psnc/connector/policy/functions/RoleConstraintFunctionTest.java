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

class RoleConstraintFunctionTest {

    private static final String ISHARE = "https://schemas.ishare.eu/vocab#";
    private static final String MEMBERSHIP = "TrustedParticipantCredential";

    private final ParticipantAgentPolicyContext context = mock();
    private final RoleConstraintFunction<Rule, ParticipantAgentPolicyContext> function =
            new RoleConstraintFunction<>(mock(Monitor.class), false);

    @Test
    void readsRolesFromFrameworks() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of(
                ISHARE + "frameworks", List.of(Map.of("roles", List.of(Map.of("type", "ServiceProvider"))))))));

        assertThat(function.evaluate(Operator.EQ, "ServiceProvider", null, context)).isTrue();
    }

    @Test
    void readsRolesFromDataspacesAndAcceptsCompactKeys() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of(
                "dataspaces", List.of(Map.of("roles", List.of(Map.of("type", "ServiceConsumer"))))))));

        assertThat(function.evaluate(Operator.EQ, "ServiceConsumer", null, context)).isTrue();
    }

    @Test
    void isAnyOfMatchesOneOfTheListedRoles() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of(
                "frameworks", List.of(Map.of("roles", List.of(Map.of("type", "ServiceProvider"))))))));

        assertThat(function.evaluate(Operator.IS_ANY_OF, "ServiceConsumer,ServiceProvider", null, context)).isTrue();
        assertThat(function.evaluate(Operator.IS_ANY_OF, "ServiceConsumer", null, context)).isFalse();
    }

    @Test
    void failsClosedWhenTheCredentialHasNoRoles() {
        when(context.participantAgent()).thenReturn(agent(credential(MEMBERSHIP, Map.of())));

        assertThat(function.evaluate(Operator.EQ, "ServiceProvider", null, context)).isFalse();
        verify(context).reportProblem(contains("carries a role"));
    }

    @Test
    void ignoresCredentialsThatAreNotIshareMembership() {
        when(context.participantAgent()).thenReturn(agent(credential("MembershipCredential", Map.of(
                "frameworks", List.of(Map.of("roles", List.of(Map.of("type", "ServiceProvider"))))))));

        assertThat(function.evaluate(Operator.EQ, "ServiceProvider", null, context)).isFalse();
    }

    @Test
    void rejectsUnsupportedOperators() {
        assertThat(function.validate(Operator.NEQ, "ServiceProvider", null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, "", null).failed()).isTrue();
    }
}
