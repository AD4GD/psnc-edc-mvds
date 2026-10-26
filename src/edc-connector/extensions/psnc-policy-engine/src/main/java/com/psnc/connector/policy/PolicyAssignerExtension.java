package com.psnc.connector.policy;

import com.psnc.connector.policy.party.AssignerStamp;
import com.psnc.connector.policy.party.SingleAssigneeValidator;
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
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;

import static org.eclipse.edc.connector.controlplane.policy.spi.PolicyDefinition.EDC_POLICY_DEFINITION_TYPE;
import static org.eclipse.edc.connector.controlplane.policy.spi.PolicyDefinition.EDC_POLICY_DEFINITION_TYPE_TERM;

/**
 * Makes the participant that creates a policy definition its ODRL assigner, whatever assigner the request carried,
 * and rejects definitions that name more than one assignee.
 */
@Extension(PolicyAssignerExtension.NAME)
public class PolicyAssignerExtension implements ServiceExtension {

    public static final String NAME = "PSNC Policy Assigner";

    // the key under which the virtual connector's v5beta API validates a request before JSON-LD expansion
    static final String V5BETA_POLICY_DEFINITION_TYPE = "v4:" + EDC_POLICY_DEFINITION_TYPE_TERM;

    @Inject
    private EventRouter eventRouter;
    @Inject
    private PolicyDefinitionStore policyDefinitionStore;
    @Inject
    private ParticipantIdentityResolver identityResolver;
    @Inject
    private JsonObjectValidatorRegistry validatorRegistry;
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

        var singleAssignee = new SingleAssigneeValidator();
        validatorRegistry.register(EDC_POLICY_DEFINITION_TYPE, singleAssignee);
        validatorRegistry.register(V5BETA_POLICY_DEFINITION_TYPE, singleAssignee);
    }
}
