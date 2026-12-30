package org.eclipse.edc.demo.ih.rejection;

import org.eclipse.edc.identityhub.protocols.dcp.spi.DcpIssuerTokenVerifier;
import org.eclipse.edc.identityhub.spi.credential.request.store.HolderCredentialRequestStore;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.eclipse.edc.web.spi.WebService;

/** Marks a holder credential request ERROR when the issuer answers it with a REJECTED CredentialMessage (IH 0.17 stores it as ISSUED). */
@Extension(RejectedRequestFilterExtension.NAME)
public class RejectedRequestFilterExtension implements ServiceExtension {

    public static final String NAME = "Rejected credential request filter";
    // the web context of IH's Storage API (StorageApiExtension)
    static final String CREDENTIALS_CONTEXT = "credentials";

    @Inject
    private WebService webService;
    @Inject
    private HolderCredentialRequestStore requestStore;
    @Inject
    private DcpIssuerTokenVerifier issuerTokenVerifier;
    @Inject
    private IdentityHubParticipantContextService participantContextService;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        webService.registerResource(CREDENTIALS_CONTEXT,
                new RejectedRequestFilter(requestStore, issuerTokenVerifier, participantContextService, transactionContext, monitor));
    }
}
