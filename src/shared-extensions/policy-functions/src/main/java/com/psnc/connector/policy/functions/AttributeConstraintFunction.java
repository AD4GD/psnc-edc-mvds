package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.PolicyVocabulary;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Arrays;
import java.util.Set;

/**
 * Requires one of the given attribute credentials ({@code EQ} one type, {@code IS_ANY_OF} several separated by commas). The
 * framework's own credentials are no attributes: each has its own constraint, which checks more than the type.
 */
public class AttributeConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> extends HeldCredentialConstraintFunction<R, C> {

    private static final Set<String> NOT_ATTRIBUTES = Set.of("VerifiableCredential", PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE,
            PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE, PolicyVocabulary.DELEGATION_CREDENTIAL_TYPE,
            PolicyVocabulary.ACCESS_AUTHORIZATION_CREDENTIAL_TYPE);

    public AttributeConstraintFunction(Monitor monitor, boolean logEvaluations) {
        super("attribute", monitor, logEvaluations);
    }

    @Override
    protected boolean satisfies(VerifiableCredential credential, String rightValue, C context) {
        return Arrays.stream(typesIn(rightValue)).anyMatch(type -> isOfType(credential, type));
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (operator != Operator.EQ && operator != Operator.IS_ANY_OF) {
            return Result.failure(problem("operator %s is not supported, must be EQ or IS_ANY_OF".formatted(operator)));
        }
        if (!(rightValue instanceof String value) || Arrays.stream(typesIn(value)).anyMatch(type -> !type.matches("[A-Za-z][A-Za-z0-9]*"))
                || operator == Operator.EQ && typesIn(value).length > 1) {
            return Result.failure(problem("rightOperand must be a credential type, or for IS_ANY_OF several separated by commas"));
        }
        return Arrays.stream(typesIn(value)).filter(NOT_ATTRIBUTES::contains).findFirst()
                .map(type -> Result.<Void>failure(problem("%s is not an attribute credential".formatted(type))))
                .orElseGet(Result::success);
    }

    private static String[] typesIn(String rightValue) {
        return rightValue.trim().split("\\s*,\\s*", -1);
    }
}
