package com.psnc.connector.policy.party;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class AssigneeValidatorTest {

    private static final String CONSUMER = "did:web:consumer";

    private final AssigneeValidator<ContractNegotiationPolicyContext> validator = new AssigneeValidator<>(mock(Monitor.class), false);

    @Test
    void apply_noAssignee_appliesToEveryone() {
        var context = contextFor(CONSUMER);

        assertThat(validator.apply(Policy.Builder.newInstance().build(), context)).isTrue();
        assertThat(validator.apply(Policy.Builder.newInstance().assignee(" ").build(), context)).isTrue();
        assertThat(context.getProblems()).isEmpty();
    }

    @Test
    void apply_assigneeMatchesParticipant() {
        var context = contextFor(CONSUMER);

        assertThat(validator.apply(policyAssignedTo(CONSUMER), context)).isTrue();
        assertThat(context.getProblems()).isEmpty();
    }

    @Test
    void apply_otherParticipant_failsWithoutRevealingAssignee() {
        var context = contextFor("did:web:intruder");

        assertThat(validator.apply(policyAssignedTo(CONSUMER), context)).isFalse();
        assertThat(context.getProblems()).singleElement().asString()
                .contains("did:web:intruder")
                .doesNotContain(CONSUMER);
    }

    @Test
    void apply_missingAgent_failsClosed() {
        var context = new ContractNegotiationPolicyContext(null);

        assertThat(validator.apply(policyAssignedTo(CONSUMER), context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    private static Policy policyAssignedTo(String assignee) {
        return Policy.Builder.newInstance().assignee(assignee).build();
    }

    private static ContractNegotiationPolicyContext contextFor(String identity) {
        return new ContractNegotiationPolicyContext(new ParticipantAgent(identity, Map.of(), Map.of()));
    }
}
