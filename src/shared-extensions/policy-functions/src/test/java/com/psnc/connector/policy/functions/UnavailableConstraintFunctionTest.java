package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.CredentialProfile;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class UnavailableConstraintFunctionTest {

    private final ParticipantAgentPolicyContext context = mock();
    private final UnavailableConstraintFunction<Rule, ParticipantAgentPolicyContext> function =
            new UnavailableConstraintFunction<>("purpose", CredentialProfile.ISHARE);

    @Test
    void rejectsThePolicyWithAReadableMessage() {
        var result = function.validate(Operator.EQ, "research", null);

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureDetail()).contains("'purpose'").contains("'ishare'");
    }

    @Test
    void failsClosedAtEvaluation() {
        assertThat(function.evaluate(Operator.EQ, "research", null, context)).isFalse();
        verify(context).reportProblem(contains("not available"));
    }
}
