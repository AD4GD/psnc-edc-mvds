package com.psnc.connector.policy.transfer;

import com.psnc.connector.policy.RunningTransferPolicyContext;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.policy.engine.spi.PolicyValidatorRule;
import org.eclipse.edc.policy.model.Policy;
import org.eclipse.edc.spi.monitor.Monitor;
import pl.psnc.edc.dataspace.VerifiedCredentials;

import java.util.Map;

import static com.psnc.connector.policy.vc.ParticipantCredentials.VC_CLAIM;

/** Has EDC's policy monitor terminate a transfer whose consumer no longer holds what the agreement was based on. */
class RunningTransferCheck implements PolicyValidatorRule<PolicyMonitorContext> {

    private final VerifiedCredentials credentials;
    private final PolicyEngine policyEngine;
    private final Monitor monitor;

    RunningTransferCheck(VerifiedCredentials credentials, PolicyEngine policyEngine, Monitor monitor) {
        this.credentials = credentials;
        this.policyEngine = policyEngine;
        this.monitor = monitor;
    }

    @Override
    public Boolean apply(Policy policy, PolicyMonitorContext context) {
        var agreement = context.contractAgreement();
        var consumer = agreement.getConsumerId();
        var stillValid = credentials.stillValid(agreement.getProviderId(), consumer);
        if (stillValid.isEmpty()) {
            monitor.warning("Agreement %s: the credentials of %s are not known until its next request, so they are not checked".formatted(agreement.getId(), consumer));
            return true;
        }
        var result = stillValid.get().compose(valid -> policyEngine.evaluate(agreement.getPolicy(), new RunningTransferPolicyContext(
                new ParticipantAgent(consumer, Map.of(VC_CLAIM, valid), Map.of()), agreement, context.now())));
        result.onFailure(failure -> {
            monitor.info("Terminating a transfer under agreement %s: %s".formatted(agreement.getId(), failure.getFailureDetail()));
            context.reportProblem(failure.getFailureDetail());
        });
        return result.succeeded();
    }
}
