package pl.psnc.edc.extension.settings;

import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.participantcontext.spi.config.store.ParticipantContextConfigStore;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

@Extension(ParticipantSettingsExtension.NAME)
public class ParticipantSettingsExtension implements ServiceExtension {

    public static final String NAME = "Participant Settings";

    @Inject
    private WebService webService;
    @Inject
    private AuthorizationService authorizationService;
    @Inject
    private ParticipantContextConfigStore configStore;
    @Inject
    private Vault vault;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private ParticipantIdentityResolver identityResolver;

    private ParticipantSettings settings;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        webService.registerResource(ApiContext.MANAGEMENT, new ParticipantSettingsController(participantSettings(), authorizationService));
        webService.registerResource(ApiContext.MANAGEMENT, new ParticipantIdentityController(identityResolver, authorizationService));
    }

    @Provider
    public ParticipantSettings participantSettings() {
        if (settings == null) {
            settings = new ParticipantSettings(configStore, vault, transactionContext);
        }
        return settings;
    }
}
