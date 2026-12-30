package com.psnc.connector.policy;

import org.eclipse.edc.connector.controlplane.contract.spi.policy.AgreementPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.types.agreement.ContractAgreement;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participant.spi.ParticipantAgentPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyContextImpl;

import java.time.Instant;

/**
 * A running transfer with the credentials its consumer still holds. Not a transfer request: what EDC and other extensions
 * check on a request, for example the iSHARE guard that refuses everybody until it has loaded the registry, does not apply.
 */
public class RunningTransferPolicyContext extends PolicyContextImpl implements AgreementPolicyContext, ParticipantAgentPolicyContext {

    public static final String RUNNING_TRANSFER_SCOPE = "running.transfer";

    private final ParticipantAgent consumer;
    private final ContractAgreement agreement;
    private final Instant now;

    public RunningTransferPolicyContext(ParticipantAgent consumer, ContractAgreement agreement, Instant now) {
        this.consumer = consumer;
        this.agreement = agreement;
        this.now = now;
    }

    @Override
    public ParticipantAgent participantAgent() {
        return consumer;
    }

    @Override
    public ContractAgreement contractAgreement() {
        return agreement;
    }

    @Override
    public Instant now() {
        return now;
    }

    @Override
    public String scope() {
        return RUNNING_TRANSFER_SCOPE;
    }
}
