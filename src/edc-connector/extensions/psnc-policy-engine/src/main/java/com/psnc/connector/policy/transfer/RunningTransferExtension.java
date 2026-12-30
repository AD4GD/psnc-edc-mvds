package com.psnc.connector.policy.transfer;

import org.eclipse.edc.connector.controlplane.transfer.spi.event.TransferProcessTerminated;
import org.eclipse.edc.connector.dataplane.spi.iam.DataPlaneAccessTokenService;
import org.eclipse.edc.connector.policy.monitor.spi.PolicyMonitorContext;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.event.EventRouter;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import pl.psnc.edc.dataspace.VerifiedCredentials;

@Extension(RunningTransferExtension.NAME)
public class RunningTransferExtension implements ServiceExtension {

    public static final String NAME = "PSNC Running Transfer Check";

    @Inject
    private VerifiedCredentials credentials;
    @Inject
    private PolicyEngine policyEngine;
    @Inject
    private EventRouter eventRouter;
    @Inject
    private DataPlaneAccessTokenService accessTokens;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        policyEngine.registerPreValidator(PolicyMonitorContext.class,
                new RunningTransferCheck(credentials, policyEngine, context.getMonitor().withPrefix(NAME)));
        // not registerSync: EDC publishes the event while another thread still holds the token's row, and would wait for itself
        eventRouter.register(TransferProcessTerminated.class, new AccessEndsWithTransfer(accessTokens));
    }
}
