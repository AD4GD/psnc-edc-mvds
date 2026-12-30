package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.time.Clock;
import java.time.Duration;

@Extension("PSNC Verified Credentials")
public class VerifiedCredentialsExtension implements ServiceExtension {

    @Setting(key = "psnc.credential.status.max.age.seconds", defaultValue = "21600",
            description = "How long a running transfer continues while the status of the counterparty's credentials cannot be read")
    private long maxStatusAgeSeconds;

    @Inject
    private VerifiedCredentialStore store;
    @Inject
    private DataspaceTrust trust;
    @Inject
    private RevocationServiceRegistry revocations;
    @Inject
    private Clock clock;

    @Provider
    public VerifiedCredentials verifiedCredentials(ServiceExtensionContext context) {
        return new VerifiedCredentials(store, trust, revocations, DataspaceTrustExtension.requestedTypes(context),
                Duration.ofSeconds(maxStatusAgeSeconds), clock);
    }
}
