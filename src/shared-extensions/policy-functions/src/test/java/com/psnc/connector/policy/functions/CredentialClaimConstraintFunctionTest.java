package com.psnc.connector.policy.functions;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static com.psnc.connector.policy.functions.TestParticipants.CLAIMS_NAMESPACE;
import static com.psnc.connector.policy.functions.TestParticipants.agentWithCredential;
import static com.psnc.connector.policy.functions.TestParticipants.agentWithoutCredentials;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class CredentialClaimConstraintFunctionTest {

    private final Monitor monitor = mock(Monitor.class);
    private final CredentialClaimConstraintFunction<Permission, ContractNegotiationPolicyContext> function =
            new CredentialClaimConstraintFunction<>("DataProcessorCredential", CLAIMS_NAMESPACE, "purpose", monitor);

    @Test
    void evaluate_eq_matchingClaim() {
        var context = negotiationContextWithPurpose("research");

        assertThat(function.evaluate(Operator.EQ, "research", null, context)).isTrue();
    }

    @Test
    void evaluate_eq_mismatch() {
        var context = negotiationContextWithPurpose("marketing");

        assertThat(function.evaluate(Operator.EQ, "research", null, context)).isFalse();
    }

    @Test
    void evaluate_neq() {
        var context = negotiationContextWithPurpose("marketing");

        assertThat(function.evaluate(Operator.NEQ, "research", null, context)).isTrue();
    }

    @Test
    void evaluate_in_claimContainedInOperandList() {
        var context = negotiationContextWithPurpose("research");

        assertThat(function.evaluate(Operator.IN, List.of("research", "science"), null, context)).isTrue();
        assertThat(function.evaluate(Operator.IN, List.of("marketing"), null, negotiationContextWithPurpose("research"))).isFalse();
    }

    @Test
    void evaluate_isAnyOf_and_isNoneOf() {
        assertThat(function.evaluate(Operator.IS_ANY_OF, List.of("research", "science"), null, negotiationContextWithPurpose("research"))).isTrue();
        assertThat(function.evaluate(Operator.IS_NONE_OF, List.of("marketing"), null, negotiationContextWithPurpose("research"))).isTrue();
        assertThat(function.evaluate(Operator.IS_NONE_OF, List.of("research"), null, negotiationContextWithPurpose("research"))).isFalse();
    }

    @Test
    void evaluate_severalValuesInOneText() {
        var context = negotiationContextWithPurpose("research");

        assertThat(function.evaluate(Operator.IS_ANY_OF, "education, research", null, context)).isTrue();
        assertThat(function.evaluate(Operator.IS_ANY_OF, "education,marketing", null, context)).isFalse();
        assertThat(function.evaluate(Operator.IS_NONE_OF, "education,research", null, context)).isFalse();
        assertThat(function.evaluate(Operator.IN, "education,research", null, context)).isTrue();
        assertThat(function.evaluate(Operator.EQ, "education,research", null, context)).isFalse();
    }

    @Test
    void evaluate_multiValuedClaim() {
        var context = new ContractNegotiationPolicyContext(
                agentWithCredential("DataProcessorCredential", Map.of("purpose", List.of("research", "education"))));

        assertThat(function.evaluate(Operator.IN, List.of("research", "education", "science"), null, context)).isTrue();
        assertThat(function.evaluate(Operator.IS_ANY_OF, List.of("education"), null, context)).isTrue();
    }

    @Test
    void evaluate_missingVcClaim_failsClosed() {
        var context = new ContractNegotiationPolicyContext(agentWithoutCredentials());

        assertThat(function.evaluate(Operator.EQ, "research", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void evaluate_wrongCredentialType_failsClosed() {
        var context = new ContractNegotiationPolicyContext(
                agentWithCredential("SomeOtherCredential", Map.of("purpose", "research")));

        assertThat(function.evaluate(Operator.EQ, "research", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void evaluate_unsupportedOperator_failsClosed() {
        var context = negotiationContextWithPurpose("research");

        assertThat(function.evaluate(Operator.GT, "research", null, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void validate_rejectsUnsupportedOperatorAndNullOperand() {
        assertThat(function.validate(Operator.GT, "research", null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, null, null).failed()).isTrue();
        assertThat(function.validate(Operator.EQ, "research", null).succeeded()).isTrue();
        assertThat(function.validate(Operator.IN, List.of("research"), null).succeeded()).isTrue();
    }

    private ContractNegotiationPolicyContext negotiationContextWithPurpose(String purpose) {
        return new ContractNegotiationPolicyContext(agentWithCredential("DataProcessorCredential", Map.of("purpose", purpose)));
    }
}
