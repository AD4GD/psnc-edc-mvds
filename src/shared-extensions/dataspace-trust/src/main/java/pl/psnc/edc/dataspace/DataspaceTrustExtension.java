package pl.psnc.edc.dataspace;

import org.eclipse.edc.api.auth.spi.AuthenticationService;
import org.eclipse.edc.api.auth.spi.registry.ApiAuthenticationProviderRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;
import org.eclipse.edc.web.spi.exception.AuthenticationFailedException;

import java.time.Clock;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;

/** Lets an admin change the data space a runtime trusts without a restart. See the README. */
@Extension(DataspaceTrustExtension.NAME)
public class DataspaceTrustExtension implements ServiceExtension {

    public static final String NAME = "PSNC Data Space Trust";
    private static final String MANAGEMENT_AUTH = "web.http.management.auth";
    private static final String DCP_SCOPES = "edc.iam.dcp.scopes";
    private static final String CREDENTIAL_SCOPE = "org.eclipse.dspace.dcp.vc.type:";
    private static final String API_KEY_AUTH = "tokenbased";

    @Setting(key = "psnc.policy.dataspace.id", description = "Id of the data space in credentials, until an admin sets one at runtime", required = false)
    private String dataspaceId;
    @Setting(key = "psnc.policy.catalog.role", description = "Role that makes a participant the data space's catalog, until an admin sets one at runtime", required = false)
    private String catalogRole;
    @Setting(key = "edc.iam.did.web.use.https", description = "Without https for DIDs a data space description may come over http too", defaultValue = "true")
    private boolean httpsOnly;
    @Setting(key = "psnc.dataspace.source.check.seconds", description = "How often an imported data space description is compared with its source", defaultValue = "86400")
    private long sourceCheckSeconds;

    @Inject
    private DataspaceDescriptionStore store;
    @Inject
    private Clock clock;
    @Inject
    private WebService webService;
    @Inject(required = false)
    private ApiAuthenticationProviderRegistry authenticationProviders;

    private DataspaceTrust trust;
    private SourceCheck sourceCheck;
    private ScheduledExecutorService scheduler;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var monitor = context.getMonitor().withPrefix(NAME);
        var client = new PublishedDocumentClient(!httpsOnly);
        sourceCheck = new SourceCheck(dataspaceTrust(), client::fetch, clock, monitor);
        webService.registerResource(ApiContext.MANAGEMENT, new DataspaceController(dataspaceTrust(), client, sourceCheck,
                new ClaimVocabulary(dataspaceTrust(), requestedTypes(context), client::read, clock),
                headers -> hasApiKey(context, headers), monitor));
    }

    @Override
    public void start() {
        scheduler = Executors.newSingleThreadScheduledExecutor();
        scheduler.scheduleWithFixedDelay(sourceCheck, 60, sourceCheckSeconds, TimeUnit.SECONDS);
    }

    @Override
    public void shutdown() {
        if (scheduler != null) {
            scheduler.shutdownNow();
        }
    }

    @Provider
    public DataspaceTrust dataspaceTrust() {
        if (trust == null) {
            trust = new DataspaceTrust(blankToNull(dataspaceId), blankToNull(catalogRole), store, clock);
        }
        return trust;
    }

    @Provider
    public TrustedIssuerRegistry trustedIssuerRegistry() {
        return dataspaceTrust();
    }

    private static Set<String> requestedTypes(ServiceExtensionContext context) {
        return context.getConfig(DCP_SCOPES).partition()
                .filter(scope -> "default".equals(scope.getString("type", null)))
                .map(scope -> scope.getString("value", ""))
                .filter(value -> value.startsWith(CREDENTIAL_SCOPE) && value.endsWith(":read"))
                .map(value -> value.substring(CREDENTIAL_SCOPE.length(), value.length() - ":read".length()))
                .collect(Collectors.toSet());
    }

    // The management API may accept other callers besides the key's holder (the composite type), so ask for the key itself.
    private boolean hasApiKey(ServiceExtensionContext context, Map<String, List<String>> headers) {
        var provider = authenticationProviders == null ? null : authenticationProviders.resolve(API_KEY_AUTH);
        if (provider == null) {
            return false;
        }
        Result<AuthenticationService> service = provider.provide(context.getConfig(MANAGEMENT_AUTH));
        try {
            return service.succeeded() && service.getContent().isAuthenticated(headers);
        } catch (AuthenticationFailedException e) { // no key in the request at all
            return false;
        }
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }
}
