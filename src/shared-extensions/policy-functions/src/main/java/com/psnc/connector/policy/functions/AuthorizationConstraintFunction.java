package com.psnc.connector.policy.functions;

import com.psnc.connector.policy.PolicyVocabulary;
import com.psnc.connector.policy.party.RequestedOfferings;
import com.psnc.connector.policy.vc.ClaimReference;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.model.Rule;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.Arrays;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Requires an AccessAuthorizationCredential of the provider that covers the requested offering, e.g.
 * {@code authorization EQ "active"}. In a visibility policy, where no offering is known, it admits nobody.
 */
public class AuthorizationConstraintFunction<R extends Rule, C extends ParticipantAgentPolicyContext> extends HeldCredentialConstraintFunction<R, C> {

    private final RequestedOfferings offerings;

    public AuthorizationConstraintFunction(RequestedOfferings offerings, Monitor monitor, boolean logEvaluations) {
        super("authorization", monitor, logEvaluations);
        this.offerings = offerings;
    }

    @Override
    protected boolean satisfies(VerifiableCredential credential, String rightValue, C context) {
        return isOfType(credential, PolicyVocabulary.ACCESS_AUTHORIZATION_CREDENTIAL_TYPE)
                && offerings.of(context).filter(offering -> covers(credential, offering)).isPresent();
    }

    private static boolean covers(VerifiableCredential authorization, RequestedOfferings.Offering offering) {
        return claim(authorization, "provider").equals(Set.of(offering.provider()))
                && (claim(authorization, "data", "offerings").contains(offering.id())
                || claim(authorization, "data", "allOfferings").equals(Set.of("true")));
    }

    private static Set<String> claim(VerifiableCredential credential, String... path) {
        return new ClaimReference(PolicyVocabulary.ACCESS_AUTHORIZATION_CREDENTIAL_TYPE, List.copyOf(Arrays.asList(path)))
                .valuesIn(credential, null).collect(Collectors.toSet());
    }
}
