package com.psnc.connector.policy.party;

import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionEvent;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.spi.event.Event;
import org.eclipse.edc.spi.event.EventEnvelope;
import org.eclipse.edc.spi.event.EventSubscriber;
import org.eclipse.edc.spi.monitor.Monitor;

/**
 * Sets the ODRL assigner of every created or updated policy definition to the identity (DID) of the participant
 * that owns it, so the offers built from it in the catalog name their real issuer. Must be registered as a
 * synchronous subscriber: it then runs inside the transaction that stored the definition.
 */
public class AssignerStamp implements EventSubscriber {

    // ParticipantIdentityResolver takes a protocol, but the participant context identity is the same for all of them
    private static final String PROTOCOL = "dataspace-protocol-http:2025-1";

    private final PolicyDefinitionStore policyStore;
    private final ParticipantIdentityResolver identityResolver;
    private final Monitor monitor;

    public AssignerStamp(PolicyDefinitionStore policyStore, ParticipantIdentityResolver identityResolver, Monitor monitor) {
        this.policyStore = policyStore;
        this.identityResolver = identityResolver;
        this.monitor = monitor;
    }

    @Override
    public <E extends Event> void on(EventEnvelope<E> envelope) {
        if (envelope.getPayload() instanceof PolicyDefinitionEvent event) {
            stamp(event.getPolicyDefinitionId(), event.getParticipantContextId());
        }
    }

    private void stamp(String policyDefinitionId, String participantContextId) {
        var owner = participantContextId != null ? identityResolver.getParticipantId(participantContextId, PROTOCOL) : null;
        if (owner == null) {
            monitor.warning("Policy definition '%s': no identity for participant context '%s', assigner left as sent"
                    .formatted(policyDefinitionId, participantContextId));
            return;
        }

        var definition = policyStore.findById(policyDefinitionId);
        if (definition == null || owner.equals(definition.getPolicy().getAssigner())) {
            return;
        }

        var previous = definition.getPolicy().getAssigner();
        var stamped = definition.toBuilder()
                .policy(definition.getPolicy().toBuilder().assigner(owner).build())
                .build();
        policyStore.update(stamped)
                .onSuccess(updated -> {
                    if (previous != null) {
                        monitor.info("Policy definition '%s': assigner '%s' replaced by the owning participant '%s'"
                                .formatted(policyDefinitionId, previous, owner));
                    }
                })
                .onFailure(failure -> monitor.warning("Policy definition '%s': could not set assigner: %s"
                        .formatted(policyDefinitionId, failure.getFailureDetail())));
    }
}
