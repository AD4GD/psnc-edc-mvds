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

class CredentialTypeConstraintFunctionTest {

    private static final String ISHARE = "https://schemas.ishare.eu/vocab#";

    private final ParticipantAgentPolicyContext context = mock();
    private final CredentialTypeConstraintFunction<Rule, ParticipantAgentPolicyContext> function =
            new CredentialTypeConstraintFunction<>(mock(Monitor.class), false);

    @Test
    void holdsTheRequestedType() {
        when(context.participantAgent()).thenReturn(agent(credential("FrameworkComplianceCredential", Map.of())));

        assertThat(function.evaluate(Operator.EQ, "FrameworkComplianceCredential", null, context)).isTrue();
    }

    @Test
    void matchesTheLastSegmentOfAnExpandedTypeIri() {
        when(context.participantAgent()).thenReturn(agent(credential(ISHARE + "FrameworkComplianceCredential", Map.of())));

        assertThat(function.evaluate(Operator.EQ, "FrameworkComplianceCredential", null, context)).isTrue();
    }

    @Test
    void reportsAMissingType() {
        when(context.participantAgent()).thenReturn(agent(credential("PartyIdCredential", Map.of())));

        assertThat(function.evaluate(Operator.EQ, "FrameworkComplianceCredential", null, context)).isFalse();
    }

    @Test
    void negatedOperatorIsSatisfiedWhenTheTypeIsMissing() {
        when(context.participantAgent()).thenReturn(agent(credential("PartyIdCredential", Map.of())));

        assertThat(function.evaluate(Operator.NEQ, "FrameworkComplianceCredential", null, context)).isTrue();
    }

    @Test
    void rejectsUnsupportedOperatorsAndOperands() {
        assertThat(function.validate(Operator.IS_ANY_OF, "FrameworkComplianceCredential", null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, List.of("FrameworkComplianceCredential"), null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, " ", null).failed()).isTrue();
    }
}
