package com.psnc.connector.policy.functions;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static com.psnc.connector.policy.functions.TestParticipants.agentWithCredential;
import static com.psnc.connector.policy.functions.TestParticipants.agentWithoutCredentials;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class MembershipConstraintFunctionTest {

    private final Monitor monitor = mock(Monitor.class);
    private final MembershipConstraintFunction<Permission, ContractNegotiationPolicyContext> function =
            new MembershipConstraintFunction<>("MembershipCredential", monitor);

    @Test
    void evaluate_membershipPresent() {
        var context = new ContractNegotiationPolicyContext(
                agentWithCredential("MembershipCredential", Map.of("membership", "yes")));

        assertThat(function.evaluate(Operator.EQ, "active", null, context)).isTrue();
        assertThat(function.evaluate(Operator.NEQ, "active", null, context)).isFalse();
    }

    @Test
    void evaluate_membershipMissing_failsClosed() {
        var context = new ContractNegotiationPolicyContext(agentWithoutCredentials());

        assertThat(function.evaluate(Operator.EQ, "active", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void evaluate_otherCredentialTypeDoesNotSatisfy() {
        var context = new ContractNegotiationPolicyContext(
                agentWithCredential("SomeOtherCredential", Map.of("membership", "yes")));

        assertThat(function.evaluate(Operator.EQ, "active", null, context)).isFalse();
    }

    @Test
    void evaluate_unsupportedOperandOrOperator_failsClosed() {
        var context = new ContractNegotiationPolicyContext(
                agentWithCredential("MembershipCredential", Map.of("membership", "yes")));

        assertThat(function.evaluate(Operator.EQ, "inactive", null, context)).isFalse();
        assertThat(function.evaluate(Operator.IN, "active", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void validate() {
        assertThat(function.validate(Operator.EQ, "active", null).succeeded()).isTrue();
        assertThat(function.validate(Operator.NEQ, "ACTIVE", null).succeeded()).isTrue();
        assertThat(function.validate(Operator.EQ, "inactive", null).failed()).isTrue();
        assertThat(function.validate(Operator.GT, "active", null).failed()).isTrue();
    }

    @Test
    void evaluate_dataspaceCheck_requiresTheDataspaceEntryOfTheConfiguredId() {
        var dataspace = new MembershipConstraintFunction<Permission, ContractNegotiationPolicyContext>(
                "TrustedParticipantCredential", () -> "https://dataspace.test/ds", monitor, false);
        var member = new ContractNegotiationPolicyContext(agentWithCredential("TrustedParticipantCredential",
                Map.of("dataspaces", List.of(Map.of("id", "https://dataspace.test/ds")))));
        var otherDataspace = new ContractNegotiationPolicyContext(agentWithCredential("TrustedParticipantCredential",
                Map.of("dataspaces", List.of(Map.of("id", "https://other.test/ds")))));
        var noEntry = new ContractNegotiationPolicyContext(agentWithCredential("TrustedParticipantCredential", Map.of("membership", "yes")));

        assertThat(dataspace.evaluate(Operator.EQ, "active", null, member)).isTrue();
        assertThat(dataspace.evaluate(Operator.EQ, "active", null, otherDataspace)).isFalse();
        assertThat(dataspace.evaluate(Operator.EQ, "active", null, noEntry)).isFalse();
    }
}
