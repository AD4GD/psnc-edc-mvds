package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.vc.IShareClaims;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.Arrays;
import java.util.Set;
import java.util.stream.Collectors;

import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_ISHARE_CREDENTIAL_TYPE;
import static org.eclipse.edc.policy.model.Operator.EQ;
import static org.eclipse.edc.policy.model.Operator.IS_ANY_OF;

/**
 * Evaluates the {@code role} concept against the roles iSHARE publishes in
 * {@code credentialSubject.dataspaces[].roles[].type}, falling back to {@code frameworks[].roles[].type}.
 */
public class RoleConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    private static final String DATASPACE_PARTICIPANT_CREDENTIAL_TYPE = "DataspaceParticipantCredential";
    private static final Set<Operator> SUPPORTED_OPERATORS = Set.of(EQ, IS_ANY_OF);

    private final Monitor monitor;
    private final boolean logEvaluations;

    public RoleConstraintFunction(Monitor monitor, boolean logEvaluations) {
        this.monitor = monitor;
        this.logEvaluations = logEvaluations;
    }

    @Override
    public boolean evaluate(Operator operator, Object rightValue, R rule, C context) {
        var validity = validate(operator, rightValue, rule);
        if (validity.failed()) {
            context.reportProblem(validity.getFailureDetail());
            return false;
        }

        var credentials = ParticipantCredentials.credentialsOf(context.participantAgent());
        if (credentials.failed()) {
            context.reportProblem("Role constraint: " + credentials.getFailureDetail());
            return false;
        }

        var roles = credentials.getContent().stream()
                .filter(RoleConstraintFunction::isIShareMembership)
                .flatMap(credential -> IShareClaims.roles(credential).stream())
                .collect(Collectors.toSet());
        if (roles.isEmpty()) {
            context.reportProblem("Role constraint: no iSHARE membership credential of participant '%s' carries a role"
                    .formatted(context.participantAgent().getIdentity()));
            return false;
        }

        var expected = Arrays.stream(String.valueOf(rightValue).split(","))
                .map(String::trim)
                .filter(role -> !role.isEmpty())
                .collect(Collectors.toSet());
        var satisfied = operator == EQ ? expected.stream().anyMatch(roles::contains) : roles.stream().anyMatch(expected::contains);
        if (logEvaluations) {
            monitor.debug(() -> "Role constraint: %s %s %s -> %s".formatted(roles, operator, expected, satisfied));
        }
        return satisfied;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (!SUPPORTED_OPERATORS.contains(operator)) {
            return Result.failure("Role constraint: operator %s is not supported, must be one of %s"
                    .formatted(operator, SUPPORTED_OPERATORS));
        }
        if (!(rightValue instanceof String roles) || roles.isBlank()) {
            return Result.failure("Role constraint: rightOperand must be a role type or a comma-separated list");
        }
        return Result.success();
    }

    static boolean isIShareMembership(org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential credential) {
        return credential.getType().stream()
                .anyMatch(type -> CredentialTypeConstraintFunction.isType(type, MEMBERSHIP_ISHARE_CREDENTIAL_TYPE)
                        || CredentialTypeConstraintFunction.isType(type, DATASPACE_PARTICIPANT_CREDENTIAL_TYPE));
    }
}
