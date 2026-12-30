package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.did.spi.resolution.DidPublicKeyResolver;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.token.spi.TokenValidationService;

import java.time.Clock;
import java.time.Duration;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

/** Loads the trusted issuer list that the governing authority signs. Its own extension, or resolving DIDs would be a cycle. */
@Extension(TrustedIssuerListExtension.NAME)
public class TrustedIssuerListExtension implements ServiceExtension {

    public static final String NAME = "PSNC Trusted Issuer List";

    @Setting(key = "psnc.trusted.issuer.list.url", description = "Address of the signed trusted issuer list", required = false)
    private String url;
    @Setting(key = "psnc.trusted.issuer.list.signer", description = "DID of the governing authority that signs the list", required = false)
    private String signer;
    @Setting(key = "psnc.trusted.issuer.list.refresh.seconds", description = "How often the list is refreshed", defaultValue = "3600")
    private long refreshSeconds;
    @Setting(key = "psnc.trusted.issuer.list.max.age.seconds", description = "Age from which a copy that could not be refreshed is no longer used, and nobody is trusted", defaultValue = "86400")
    private long maxAgeSeconds;
    @Setting(key = "edc.iam.did.web.use.https", description = "Without https for DIDs the list may come over http too", defaultValue = "true")
    private boolean httpsOnly;

    @Inject
    private DataspaceTrust trust;
    @Inject
    private TokenValidationService tokens;
    @Inject
    private DidPublicKeyResolver keys;
    @Inject
    private Clock clock;

    private TrustedIssuerListLoader loader;
    private ScheduledExecutorService scheduler;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        if (blank(url) && blank(signer)) {
            return;
        }
        if (blank(url) || blank(signer)) {
            throw new EdcException("'psnc.trusted.issuer.list.url' and 'psnc.trusted.issuer.list.signer' are set together");
        }
        if (refreshSeconds >= maxAgeSeconds) {
            throw new EdcException("The trusted issuer list has to be refreshed before it reaches its maximum age");
        }
        loader = new TrustedIssuerListLoader(url.trim(), signer.trim(), Duration.ofSeconds(refreshSeconds), trust,
                new PublishedDocumentClient(!httpsOnly)::read, tokens, keys, clock, context.getMonitor().withPrefix(NAME));
    }

    @Override
    public void start() {
        if (loader != null) {
            trust.followIssuerList(url.trim(), signer.trim(), Duration.ofSeconds(maxAgeSeconds));
            scheduler = Executors.newSingleThreadScheduledExecutor();
            scheduler.scheduleWithFixedDelay(loader, 0, Math.min(60, refreshSeconds), TimeUnit.SECONDS);
        }
    }

    @Override
    public void shutdown() {
        if (scheduler != null) {
            scheduler.shutdownNow();
        }
    }

    private static boolean blank(String value) {
        return value == null || value.isBlank();
    }
}
