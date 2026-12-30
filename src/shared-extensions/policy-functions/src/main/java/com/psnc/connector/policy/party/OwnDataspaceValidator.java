package com.psnc.connector.policy.party;

import com.psnc.connector.policy.vc.ClaimReference;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.model.AtomicConstraint;
import org.eclipse.edc.policy.model.Constraint;
import org.eclipse.edc.policy.model.LiteralExpression;
import org.eclipse.edc.policy.model.MultiplicityConstraint;
import org.eclipse.edc.policy.model.Policy;

import java.util.Arrays;
import java.util.List;
import java.util.Set;
import java.util.function.Supplier;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.DATA_SPACE_KEY;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;

/**
 * Refuses a member of a recognised data space unless a permission of the policy names that data space in a {@code dataSpace}
 * constraint (PTF 7.3). Without the id of its own data space a connector cannot tell and leaves it to the trusted issuers.
 */
public class OwnDataspaceValidator<C extends ParticipantAgentPolicyContext> implements PolicyValidatorRule<C> {

    private static final ClaimReference DATA_SPACE = new ClaimReference(MEMBERSHIP_DSH_CREDENTIAL_TYPE, List.of("dataSpace"));

    private final Supplier<String> ownDataspace;

    public OwnDataspaceValidator(Supplier<String> ownDataspace) {
        this.ownDataspace = ownDataspace;
    }

    /** False only for a MembershipCredential that names another data space; credentials of an older hub name none. */
    public static boolean isOf(String dataspace, VerifiableCredential membership) {
        var named = dataspacesIn(membership);
        return dataspace == null || named.isEmpty() || named.contains(dataspace);
    }

    @Override
    public Boolean apply(Policy policy, C context) {
        var own = ownDataspace.get();
        var credentials = ParticipantCredentials.credentialsOf(context.participantAgent());
        if (own == null || credentials.failed()) {
            return true;
        }
        var foreign = credentials.getContent().stream()
                .filter(credential -> !isOf(own, credential))
                .flatMap(credential -> dataspacesIn(credential).stream())
                .collect(Collectors.toSet());
        if (admitted(policy).containsAll(foreign)) {
            return true;
        }
        context.reportProblem("The policy does not admit members of the data space %s".formatted(foreign));
        return false;
    }

    @Override
    public String name() {
        return "OwnDataspace";
    }

    private static Set<String> dataspacesIn(VerifiableCredential credential) {
        return credential.getType().stream().anyMatch(type -> type.endsWith(MEMBERSHIP_DSH_CREDENTIAL_TYPE))
                ? DATA_SPACE.valuesIn(credential, null).collect(Collectors.toSet())
                : Set.of();
    }

    private static Set<String> admitted(Policy policy) {
        return policy.getPermissions().stream()
                .flatMap(permission -> permission.getConstraints().stream())
                .flatMap(OwnDataspaceValidator::atomic)
                .filter(constraint -> constraint.getLeftExpression() instanceof LiteralExpression left && DATA_SPACE_KEY.equals(left.getValue()))
                .map(constraint -> constraint.getRightExpression() instanceof LiteralExpression right ? String.valueOf(right.getValue()) : "")
                .flatMap(value -> Arrays.stream(value.split(",")))
                .map(String::trim)
                .collect(Collectors.toSet());
    }

    private static Stream<AtomicConstraint> atomic(Constraint constraint) {
        return constraint instanceof MultiplicityConstraint several
                ? several.getConstraints().stream().flatMap(OwnDataspaceValidator::atomic)
                : Stream.of((AtomicConstraint) constraint);
    }
}
