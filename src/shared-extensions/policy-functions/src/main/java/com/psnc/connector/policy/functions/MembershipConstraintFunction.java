package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.party.OwnDataspaceValidator;
import com.psnc.connector.policy.vc.IShareClaims;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.AtomicConstraintRuleFunction;
import org.eclipse.edc.policy.model.Operator;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.util.function.Supplier;

import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;

/**
 * Requires the counter-party to hold a membership credential of the dataspace, e.g.
 * {@code membership EQ "active"}. Presence of the (already signature- and trust-validated) credential type
 * on the participant's presentation satisfies the constraint; expiry and revocation are enforced upstream
 * by the DCP identity layer.
 */
public class MembershipConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext>
        implements AtomicConstraintRuleFunction<R, C> {

    public static final String ACTIVE = "active";

    private final String credentialType;
    private final Supplier<String> dataspaceId;
    private final Monitor monitor;
    private final boolean logEvaluations;

    public MembershipConstraintFunction(String credentialType, Monitor monitor) {
        this(credentialType, monitor, false);
    }

    public MembershipConstraintFunction(String credentialType, Monitor monitor, boolean logEvaluations) {
        this(credentialType, () -> null, monitor, logEvaluations);
    }

    /**
     * While {@code dataspaceId} supplies one (not null), an iSHARE credential must also carry a {@code dataspaces[]} entry with
     * that id, and a MembershipCredential must not name another data space.
     */
    public MembershipConstraintFunction(String credentialType, Supplier<String> dataspaceId, Monitor monitor, boolean logEvaluations) {
        this.credentialType = credentialType;
        this.dataspaceId = dataspaceId;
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
            context.reportProblem("Membership constraint: " + credentials.getFailureDetail());
            return false;
        }

        var dataspace = dataspaceId.get();
        var active = credentials.getContent().stream()
                .filter(credential -> credential.getType().stream().anyMatch(type -> type.endsWith(credentialType)))
                .anyMatch(credential -> isOf(dataspace, credential));
        if (logEvaluations) {
            monitor.debug(() -> "Membership constraint: participant '%s' holds a %s: %s"
                    .formatted(context.participantAgent().getIdentity(), credentialType, active));
        }
        return operator == Operator.EQ ? active : !active;
    }

    @Override
    public Result<Void> validate(Operator operator, Object rightValue, R rule) {
        if (operator != Operator.EQ && operator != Operator.NEQ) {
            return Result.failure("Membership constraint: operator %s is not supported, must be EQ or NEQ".formatted(operator));
        }
        if (rightValue == null || !ACTIVE.equalsIgnoreCase(String.valueOf(rightValue).trim())) {
            return Result.failure("Membership constraint: rightOperand must be '%s'".formatted(ACTIVE));
        }
        return Result.success();
    }

    private boolean isOf(String dataspace, VerifiableCredential credential) {
        return MEMBERSHIP_DSH_CREDENTIAL_TYPE.equals(credentialType)
                ? OwnDataspaceValidator.isOf(dataspace, credential)
                : dataspace == null || IShareClaims.dataspaceIds(credential).contains(dataspace);
    }

    public String name() {
        return "Membership(%s)".formatted(credentialType);
    }
}
