package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Comparator;
import java.util.HashSet;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * The runtime's trust in its data space. Issuers from the configuration always count; the description an admin sets at
 * runtime adds issuers and, where it names them, replaces the configured data space id and catalog role.
 */
public class DataspaceTrust implements TrustedIssuerRegistry {

    // policies read the description for every offer; other replicas see a change this much later
    private static final Duration CACHE_VALIDITY = Duration.ofSeconds(5);

    private final Map<String, Set<String>> configuredIssuers = new ConcurrentHashMap<>();
    private final Map<String, Map<String, String>> configuredSchemas = new ConcurrentHashMap<>();
    private final String configuredDataspaceId;
    private final String configuredCatalogRole;
    private final DataspaceDescriptionStore store;
    private final Clock clock;
    private volatile Cached cached;

    public DataspaceTrust(String configuredDataspaceId, String configuredCatalogRole, DataspaceDescriptionStore store, Clock clock) {
        this.configuredDataspaceId = configuredDataspaceId;
        this.configuredCatalogRole = configuredCatalogRole;
        this.store = store;
        this.clock = clock;
    }

    /** Called by the extensions that read issuers from the configuration. */
    @Override
    public void register(Issuer issuer, String credentialType) {
        configuredIssuers.computeIfAbsent(issuer.id(), id -> ConcurrentHashMap.newKeySet()).add(credentialType);
        if (issuer.additionalProperties() != null && issuer.additionalProperties().get("schemaUrls") instanceof Map<?, ?> urls
                && urls.get(credentialType) instanceof String url) {
            configuredSchemas.computeIfAbsent(issuer.id(), id -> new ConcurrentHashMap<>()).put(credentialType, url);
        }
    }

    @Override
    public Set<String> getSupportedTypes(Issuer issuer) {
        var types = new HashSet<>(configuredIssuers.getOrDefault(issuer.id(), Set.of()));
        runtime().ifPresent(description -> description.trustedIssuers().stream()
                .filter(trusted -> trusted.id().equals(issuer.id()))
                .forEach(trusted -> types.addAll(trusted.supportedTypes())));
        return types;
    }

    /** The data space's id in credentials; null when nobody named it. */
    public String dataspaceId() {
        return runtime().map(DataspaceDescription::dataspaceId).orElse(configuredDataspaceId);
    }

    /** The role that makes a participant the data space's catalog; null when nobody named it. */
    public String catalogRole() {
        return runtime().map(DataspaceDescription::catalogRole).orElse(configuredCatalogRole);
    }

    public DataspaceDescription configuration() {
        var issuers = configuredIssuers.entrySet().stream()
                .map(entry -> new TrustedIssuer(entry.getKey(), entry.getValue().stream().sorted().toList(),
                        configuredSchemas.get(entry.getKey())))
                .sorted(Comparator.comparing(TrustedIssuer::id))
                .toList();
        return new DataspaceDescription(configuredDataspaceId, configuredCatalogRole, issuers, null);
    }

    public Optional<DataspaceDescription> runtime() {
        var current = cached;
        if (current == null || clock.instant().isAfter(current.validUntil())) {
            // an unreadable stored description fails the request: trusting less or more than the admin set is worse
            current = cache(store.load().map(json -> DataspaceDescription.parse(json)
                    .orElseThrow(failure -> new IllegalStateException("Stored data space description: " + failure.getFailureDetail()))));
        }
        return current.description();
    }

    public void update(DataspaceDescription description) {
        store.save(description.toJson());
        cache(Optional.of(description));
    }

    /** Back to the configuration alone. */
    public void reset() {
        store.delete();
        cache(Optional.empty());
    }

    private Cached cache(Optional<DataspaceDescription> description) {
        return cached = new Cached(description, clock.instant().plus(CACHE_VALIDITY));
    }

    private record Cached(Optional<DataspaceDescription> description, Instant validUntil) {
    }
}
