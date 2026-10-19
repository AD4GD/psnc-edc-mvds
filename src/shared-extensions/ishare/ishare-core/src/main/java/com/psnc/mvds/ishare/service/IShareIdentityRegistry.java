package com.psnc.mvds.ishare.service;

import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import org.eclipse.edc.participantcontext.spi.config.ParticipantContextConfig;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Per-participant-context iSHARE identities.
 *
 * <p>A virtual connector hosts several participant contexts and each is its own iSHARE party: its
 * own EORI, its own CA-signed certificate, its own did:web. iSHARE binds the party id to the
 * signing certificate (the PR checks {@code client_id} against the leaf certificate's
 * {@code serialNumber}), so one identity cannot stand in for another — hence one
 * {@link IShareTokenService} per context rather than one per runtime.
 *
 * <p>An identity is resolved in three steps, most specific first:
 * <ol>
 *   <li>{@code ishare.contexts.<contextId>.*} from the runtime configuration, fixed at boot</li>
 *   <li>the participant context's own configuration ({@link ParticipantContextConfig}), which the
 *       data space hub writes when a tenant is onboarded — this is the only path that works
 *       without restarting the connector</li>
 *   <li>the flat {@code ishare.*} settings, the default identity</li>
 * </ol>
 *
 * <p>The default exists whether or not {@code edc.participant.context.id} is set — the federated
 * catalog, for one, configures no context — so a single-tenant runtime behaves exactly as it did
 * before per-context identities existed.
 */
public class IShareIdentityRegistry {

    /**
     * Keys read from a participant context's configuration; same names as the flat settings.
     *
     * <p>Only what is genuinely the party's own lives here. {@code ishare.pr.url} and
     * {@code ishare.pr.aud} describe the dataspace's Participant Registry — the same value for
     * every party talking to it — and stay in the connector's configuration.
     */
    public static final String KEY_CLIENT_ID = "ishare.client.id";
    public static final String KEY_PR_ISS = "ishare.pr.iss";
    public static final String KEY_PR_AUD = "ishare.pr.aud";
    public static final String KEY_VAULT_KEY_SECRET = "ishare.vault.key.secret";
    public static final String KEY_VAULT_CERT_SECRET = "ishare.vault.cert.secret";
    public static final String KEY_PARTICIPANT_DID = "ishare.participant.did";

    /** The context's DSP identity, which the hub already writes when it provisions the tenant. */
    private static final String KEY_EDC_PARTICIPANT_ID = "edc.participant.id";

    private final Map<String, Entry> bootContexts = new LinkedHashMap<>();
    private final Map<String, Cached> runtimeCache = new ConcurrentHashMap<>();
    private final String defaultContextId;
    private final Monitor monitor;

    private Entry defaultEntry;
    private String defaultDid;
    private String dataspacePrAud;
    private ParticipantContextConfig runtimeConfig;
    private IShareTokenServiceFactory factory;

    public IShareIdentityRegistry(String defaultContextId, Monitor monitor) {
        this.defaultContextId = (defaultContextId == null || defaultContextId.isBlank()) ? null : defaultContextId;
        this.monitor = monitor;
    }

    /** The identity built from the flat {@code ishare.*} settings; serves every unmatched context. */
    public void registerDefault(IShareContextIdentity identity,
                                IShareTokenService tokenService,
                                IShareParticipantRegistryClient prClient) {
        defaultEntry = new Entry(identity, tokenService, prClient);
        defaultDid = identity.participantDid();
        // The PR's own party id, which every party sends as aud. Held here so a context that
        // configures only its own identity still addresses the right registry.
        dataspacePrAud = tokenService == null ? null : tokenService.getAudience();
    }

    /** An identity fixed at boot by {@code ishare.contexts.<contextId>.*}. */
    public void register(IShareContextIdentity identity,
                         IShareTokenService tokenService,
                         IShareParticipantRegistryClient prClient) {
        bootContexts.put(identity.contextId(), new Entry(identity, tokenService, prClient));
    }

    /** Enables resolving identities written into a participant context after boot. */
    public void enableRuntimeLookup(ParticipantContextConfig runtimeConfig, IShareTokenServiceFactory factory) {
        this.runtimeConfig = runtimeConfig;
        this.factory = factory;
    }

    public IShareContextIdentity identity(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.identity();
    }

    public IShareTokenService tokenService(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.tokenService();
    }

    public IShareParticipantRegistryClient participantRegistryClient(String contextId) {
        var entry = resolve(contextId);
        return entry == null ? null : entry.prClient();
    }

    /** True when {@code contextId} has an identity of its own rather than inheriting the default. */
    public boolean hasOwnIdentity(String contextId) {
        if (contextId == null || contextId.isBlank()) {
            return false;
        }
        return bootContexts.containsKey(contextId) || runtimeEntry(contextId) != null;
    }

    /** Contexts known at boot. Runtime-onboarded ones are resolved on demand and not listed here. */
    public Set<String> contexts() {
        var all = new LinkedHashSet<String>();
        if (defaultContextId != null) {
            all.add(defaultContextId);
        }
        all.addAll(bootContexts.keySet());
        return all;
    }

    public String defaultContextId() {
        return defaultContextId;
    }

    public boolean isEmpty() {
        return defaultEntry == null && bootContexts.isEmpty();
    }

    private Entry resolve(String contextId) {
        if (contextId != null && !contextId.isBlank()) {
            var boot = bootContexts.get(contextId);
            if (boot != null) {
                return boot;
            }
            var runtime = runtimeEntry(contextId);
            if (runtime != null) {
                return runtime;
            }
        }
        return defaultEntry;
    }

    /**
     * Read the context's own configuration and build its identity, reusing the cached one while the
     * settings are unchanged so the party keeps its PR token cache across requests.
     */
    private Entry runtimeEntry(String contextId) {
        if (runtimeConfig == null || factory == null) {
            return null;
        }

        var clientId = read(contextId, KEY_CLIENT_ID);
        if (clientId == null) {
            return null;
        }
        var keySecret = read(contextId, KEY_VAULT_KEY_SECRET);
        var certSecret = read(contextId, KEY_VAULT_CERT_SECRET);
        if (keySecret == null || certSecret == null) {
            // Same rule as the boot path: the PR checks client_id against the certificate's
            // serialNumber, so borrowing the default party's certificate is always rejected.
            monitor.warning(("iShare: participant context '%s' configures party '%s' but no %s / %s — "
                    + "ignoring it, the context falls back to the default identity")
                    .formatted(contextId, clientId, KEY_VAULT_KEY_SECRET, KEY_VAULT_CERT_SECRET));
            return null;
        }

        // iss/sub identify the caller, so they default to this party's own id; aud identifies the
        // registry and falls back to the connector's ishare.pr.aud. Both are passed explicitly so
        // the factory's mirroring rule, which would otherwise make one stand in for the other,
        // never applies here.
        var prIss = read(contextId, KEY_PR_ISS);
        if (prIss == null) {
            prIss = clientId;
        }
        var prAud = read(contextId, KEY_PR_AUD);
        if (prAud == null) {
            prAud = dataspacePrAud != null ? dataspacePrAud : clientId;
        }
        // The hub writes the tenant's DSP identity as edc.participant.id in the same block, so
        // prefer that over a separate iSHARE copy that could drift.
        var did = read(contextId, KEY_PARTICIPANT_DID);
        if (did == null) {
            did = read(contextId, KEY_EDC_PARTICIPANT_ID);
        }
        if (did == null) {
            did = IShareContextIdentity.deriveDid(defaultDid, contextId);
        }

        var fingerprint = String.join("|", clientId, keySecret, certSecret,
                nullToEmpty(prIss), nullToEmpty(prAud), nullToEmpty(did));
        var cached = runtimeCache.get(contextId);
        if (cached != null && cached.fingerprint().equals(fingerprint)) {
            return cached.entry();
        }

        var tokenService = factory.create(clientId, prIss, prAud, keySecret, certSecret);
        var entry = new Entry(
                new IShareContextIdentity(contextId, clientId, did),
                tokenService,
                new IShareParticipantRegistryClient(factory.participantRegistryUrl(), tokenService,
                        factory.monitor(), factory.httpClient(), factory.objectMapper()));
        runtimeCache.put(contextId, new Cached(fingerprint, entry));
        monitor.info("iShare identity resolved from participant context configuration for '%s' (party '%s', did '%s')"
                .formatted(contextId, clientId, did == null ? "<unresolved>" : did));
        return entry;
    }

    /** Entries may be stored public or private; a missing or unreadable value is simply absent. */
    private String read(String contextId, String key) {
        try {
            var value = runtimeConfig.getString(contextId, key, null);
            if (value == null || value.isBlank()) {
                value = runtimeConfig.getSensitiveString(contextId, key);
            }
            return (value == null || value.isBlank()) ? null : value;
        } catch (Exception e) {
            monitor.debug("iShare: reading '%s' for participant context '%s' failed: %s"
                    .formatted(key, contextId, e.getMessage()));
            return null;
        }
    }

    private static String nullToEmpty(String value) {
        return value == null ? "" : value;
    }

    private record Cached(String fingerprint, Entry entry) {
    }

    private record Entry(IShareContextIdentity identity,
                         IShareTokenService tokenService,
                         IShareParticipantRegistryClient prClient) {
    }
}
