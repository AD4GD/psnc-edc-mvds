package com.psnc.connector.policy.party;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.AgreementPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.model.Policy;

import java.util.Collections;
import java.util.Map;
import java.util.Optional;
import java.util.WeakHashMap;

/**
 * Which offering a policy is evaluated for. EDC names it only in the policy (the target, with the assigner that
 * {@code AssignerStamp} sets) and hands a constraint function just the rule, so a pre-validator notes it per evaluation.
 */
public class RequestedOfferings {

    private final Map<PolicyContext, Offering> negotiated = Collections.synchronizedMap(new WeakHashMap<>());

    public Optional<Offering> of(PolicyContext context) {
        if (context instanceof AgreementPolicyContext concluded) {
            var agreement = concluded.contractAgreement();
            return Optional.of(new Offering(agreement.getProviderId(), agreement.getAssetId()));
        }
        return Optional.ofNullable(negotiated.get(context));
    }

    public <C extends PolicyContext> PolicyValidatorRule<C> preValidator() {
        return new Note<>();
    }

    public record Offering(String provider, String id) {
    }

    private class Note<C extends PolicyContext> implements PolicyValidatorRule<C> {

        @Override
        public Boolean apply(Policy policy, C context) {
            if (policy.getAssigner() != null && policy.getTarget() != null) {
                negotiated.put(context, new Offering(policy.getAssigner(), policy.getTarget()));
            }
            return true;
        }

        @Override
        public String name() {
            return "RequestedOffering";
        }
    }
}
