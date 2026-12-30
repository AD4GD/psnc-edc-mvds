package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.spi.result.Result;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Comparator;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;
import java.util.stream.Stream;

/**
 * The runtime's trust in its data space. Issuers from the configuration always count; the description set at
 * runtime adds issuers and, where it names them, replaces the configured data space id and catalog role. A signed trusted
 * issuer list, once loaded, is the only source of issuers.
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
    private volatile TrustedIssuerList issuerList;
    private volatile String issuerListProblem;
    private Duration issuerListMaxAge;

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
        return trustedIssuers().filter(trusted -> trusted.id().equals(issuer.id()))
                .flatMap(trusted -> trusted.supportedTypes().stream()).collect(Collectors.toSet());
    }

    /** Everyone trusted at present; an issuer can occur several times. */
    Stream<TrustedIssuer> trustedIssuers() {
        var list = issuerList;
        if (list == null) {
            return Stream.concat(runtime().stream(), Stream.of(configuration())).flatMap(description -> description.trustedIssuers().stream());
        }
        return isOutdated(list) ? Stream.empty()
                : list.inEffect(clock.instant()).map(entry -> new TrustedIssuer(entry.did(), entry.credentialTypes()));
    }

    /** Refuses what the signed list rules out although its issuer may issue the type: blocked DIDs, and membership in a data space of others. */
    public Result<Void> check(VerifiableCredential credential) {
        var list = issuerList;
        return list == null ? Result.success() : list.check(credential, clock.instant());
    }

    /** The data space's id in credentials; null when nobody named it. */
    public String dataspaceId() {
        var list = issuerList;
        return runtime().map(DataspaceDescription::dataspaceId)
                .orElse(configuredDataspaceId != null || list == null ? configuredDataspaceId : list.dataspaceId());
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
            // an unreadable stored description fails the request: trusting less or more than was set is worse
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

    /** From now on only lists of this source count, starting with the copy stored before a restart. */
    void followIssuerList(String url, String signer, Duration maxAge) {
        issuerListMaxAge = maxAge;
        issuerList = store.loadIssuerList().map(TrustedIssuerList::fromJson)
                .filter(list -> list.url().equals(url) && list.signer().equals(signer)).orElse(null);
    }

    void useIssuerList(TrustedIssuerList list) {
        issuerList = list;
        issuerListProblem = null;
        store.saveIssuerList(list.toJson());
    }

    /** Null until the first list is loaded. */
    TrustedIssuerList issuerList() {
        return issuerList;
    }

    Duration issuerListAge() {
        return Duration.between(Instant.parse(issuerList.checkedAt()), clock.instant());
    }

    /** Why the last refresh failed; null when it did not. */
    String issuerListProblem() {
        return issuerListProblem;
    }

    void issuerListProblem(String problem) {
        issuerListProblem = problem;
    }

    private boolean isOutdated(TrustedIssuerList list) {
        return Instant.parse(list.checkedAt()).plus(issuerListMaxAge).isBefore(clock.instant());
    }

    private Cached cache(Optional<DataspaceDescription> description) {
        return cached = new Cached(description, clock.instant().plus(CACHE_VALIDITY));
    }

    private record Cached(Optional<DataspaceDescription> description, Instant validUntil) {
    }
}
