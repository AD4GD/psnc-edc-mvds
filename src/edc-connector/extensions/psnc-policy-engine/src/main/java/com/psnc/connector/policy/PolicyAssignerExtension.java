package com.psnc.connector.policy;

import com.psnc.connector.policy.party.AssignerStamp;
import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionCreated;
import org.eclipse.edc.connector.controlplane.policy.spi.event.PolicyDefinitionUpdated;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.event.EventRouter;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

/**
 * Makes the participant that creates a policy definition its ODRL assigner, whatever assigner the request carried.
 */
@Extension(PolicyAssignerExtension.NAME)
public class PolicyAssignerExtension implements ServiceExtension {

    public static final String NAME = "PSNC Policy Assigner";

    @Inject
    private EventRouter eventRouter;
    @Inject
    private PolicyDefinitionStore policyDefinitionStore;
    @Inject
    private ParticipantIdentityResolver identityResolver;
    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var stamp = new AssignerStamp(policyDefinitionStore, identityResolver, monitor);
        eventRouter.registerSync(PolicyDefinitionCreated.class, stamp);
        eventRouter.registerSync(PolicyDefinitionUpdated.class, stamp);
    }
}
