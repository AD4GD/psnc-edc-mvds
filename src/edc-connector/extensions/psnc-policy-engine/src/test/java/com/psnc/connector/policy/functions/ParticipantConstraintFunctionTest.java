package com.psnc.connector.policy.functions;

import jakarta.json.Json;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Permission;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class ParticipantConstraintFunctionTest {

    private static final String LISTED = "did:web:consumer.example, did:web:virtual.example:psnc";

    private final ParticipantConstraintFunction<Permission, ContractNegotiationPolicyContext> function =
            new ParticipantConstraintFunction<>(mock(Monitor.class), false);
    private final Permission permission = Permission.Builder.newInstance().build();

    @ParameterizedTest
    @CsvSource({
            "IS_ANY_OF, did:web:consumer.example, true",
            "IS_ANY_OF, did:web:virtual.example:psnc, true",
            "IS_ANY_OF, did:web:outsider.example, false",
            "IS_NONE_OF, did:web:consumer.example, false",
            "IS_NONE_OF, did:web:outsider.example, true",
    })
    void evaluate_comparesTheParticipantWithTheList(Operator operator, String identity, boolean expected) {
        assertThat(function.evaluate(operator, LISTED, permission, contextFor(identity))).isEqualTo(expected);
    }

    @Test
    void evaluate_singleDid() {
        assertThat(function.evaluate(Operator.EQ, "did:web:consumer.example", permission, contextFor("did:web:consumer.example"))).isTrue();
        assertThat(function.evaluate(Operator.NEQ, "did:web:consumer.example", permission, contextFor("did:web:consumer.example"))).isFalse();
    }

    @Test
    void evaluate_comparesWholeDids() {
        assertThat(function.evaluate(Operator.IS_ANY_OF, LISTED, permission, contextFor("did:web:consumer"))).isFalse();
    }

    @Test
    void evaluate_missingAgent_failsClosed() {
        var context = new ContractNegotiationPolicyContext(null);

        assertThat(function.evaluate(Operator.IS_NONE_OF, LISTED, permission, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    @Test
    void validate_acceptsOneOrSeveralDids() {
        assertThat(function.validate(Operator.EQ, "did:web:consumer.example", permission).succeeded()).isTrue();
        assertThat(function.validate(Operator.IS_ANY_OF, LISTED, permission).succeeded()).isTrue();
    }

    @Test
    void validate_rejectsArraysBlankListsAndOtherOperators() {
        var array = Json.createArrayBuilder().add("did:web:a.example").add("did:web:b.example").build();

        assertThat(function.validate(Operator.IS_ANY_OF, array, permission).getFailureDetail()).contains("comma-separated");
        assertThat(function.validate(Operator.IS_ANY_OF, " , ", permission).failed()).isTrue();
        assertThat(function.validate(Operator.IN, LISTED, permission).failed()).isTrue();
    }

    @Test
    void evaluate_invalidOperand_failsClosed() {
        var context = contextFor("did:web:consumer.example");

        assertThat(function.evaluate(Operator.IS_NONE_OF, 42, permission, context)).isFalse();
        assertThat(context.getProblems()).isNotEmpty();
    }

    private static ContractNegotiationPolicyContext contextFor(String identity) {
        return new ContractNegotiationPolicyContext(new ParticipantAgent(identity, Map.of(), Map.of()));
    }
}
