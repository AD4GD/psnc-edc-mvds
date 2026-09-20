package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import com.psnc.mvds.ishare.service.IShareContextIdentity;
import com.psnc.mvds.ishare.service.IShareIdentityRegistry;
import com.psnc.mvds.ishare.service.IShareTokenService;
import com.psnc.mvds.ishare.service.IShareTokenServiceFactory;
import okhttp3.OkHttpClient;
import org.eclipse.edc.participantcontext.spi.config.ParticipantContextConfig;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.system.configuration.Config;

import java.util.concurrent.TimeUnit;

/**
 * Core iShare extension: builds the JWT signing / token-acquisition foundation and the Participant
 * Registry client, and provides them to the other iShare modules (REST API, capabilities).
 *
 * <p>Identities are per participant context. The flat {@code ishare.*} settings define the default
 * context's identity; {@code ishare.contexts.<contextId>.*} adds one per virtual tenant. See
 * {@link IShareIdentityRegistry} for why a tenant cannot share the default party's identity, and
 * the module README for the configuration shape.
 */
@Extension(value = IShareCoreExtension.NAME)
public class IShareCoreExtension implements ServiceExtension {

    public static final String NAME = "iShare Core Extension";

    @Setting(description = "Base URL of the iShare Participant Registry", required = true)
    public static final String ISHARE_PR_URL = "ishare.pr.url";

    @Setting(description = "This participant's iSHARE identifier as registered in the PR — used as client_id in the token request and as iss/sub/party_id in signed JWTs (e.g. 'did:ishare:EU.PL.NTRPL-PCSSCONSUMER1' or 'EU.EORI.PL7770002062')", required = true)
    public static final String ISHARE_CLIENT_ID = "ishare.client.id";

    @Setting(description = "aud claim for the PR token client assertion (typically the PR's DID/EORI). If only one of pr.aud/pr.iss is set, the other takes the same value; if neither is set, both fall back to ishare.client.id.")
    public static final String ISHARE_PR_AUD = "ishare.pr.aud";

    @Setting(description = "iss (and sub) claim + client_id for the PR token client assertion. If only one of pr.aud/pr.iss is set, the other takes the same value; if neither is set, both fall back to ishare.client.id.")
    public static final String ISHARE_PR_ISS = "ishare.pr.iss";

    @Setting(description = "Vault secret name storing the RSA private key in PKCS#8 PEM format", required = true)
    public static final String ISHARE_VAULT_KEY_SECRET = "ishare.vault.key.secret";

    @Setting(description = "Vault secret name storing the CA-signed certificate chain in PEM format", required = true)
    public static final String ISHARE_VAULT_CERT_SECRET = "ishare.vault.cert.secret";

    @Setting(description = "Enable auto-initialization of iShare client on startup", defaultValue = "false")
    public static final String ISHARE_AUTO_INIT = "ishare.auto.init";

    /**
     * Root of the per-context identities. Each child node is a participant context id and carries
     * the same leaf keys as the flat settings: {@code client.id}, {@code vault.key.secret},
     * {@code vault.cert.secret}, optionally {@code pr.iss}, {@code pr.aud} and
     * {@code participant.did}.
     */
    @Setting(description = "Root of per-participant-context iSHARE identities: ishare.contexts.<contextId>.{client.id,vault.key.secret,vault.cert.secret,pr.iss,pr.aud,participant.did}")
    public static final String ISHARE_CONTEXTS = "ishare.contexts";

    private static final String EDC_PARTICIPANT_ID = "edc.participant.id";
    private static final String EDC_PARTICIPANT_CONTEXT_ID = "edc.participant.context.id";

    private static final String KEY_CLIENT_ID = "client.id";
    private static final String KEY_VAULT_KEY_SECRET = "vault.key.secret";
    private static final String KEY_VAULT_CERT_SECRET = "vault.cert.secret";
    private static final String KEY_PR_ISS = "pr.iss";
    private static final String KEY_PR_AUD = "pr.aud";
    private static final String KEY_PARTICIPANT_DID = "participant.did";

    @Inject
    private Monitor monitor;

    @Inject
    private Vault vault;

    // Present on runtimes that carry the participant-context config store; it is what lets a tenant
    // onboarded after boot get its own iSHARE identity without a restart.
    @Inject(required = false)
    private ParticipantContextConfig participantContextConfig;

    private IShareIdentityRegistry identityRegistry;
    private IShareTokenServiceFactory tokenServiceFactory;
    private IShareTokenService tokenService;
    private IShareParticipantRegistryClient prClient;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        monitor.info("Initializing iShare Core Extension");

        String prUrl = context.getSetting(ISHARE_PR_URL, null);
        String clientId = context.getSetting(ISHARE_CLIENT_ID, null);
        String vaultKeySecret = context.getSetting(ISHARE_VAULT_KEY_SECRET, null);
        String vaultCertSecret = context.getSetting(ISHARE_VAULT_CERT_SECRET, null);
        boolean autoInit = Boolean.parseBoolean(context.getSetting(ISHARE_AUTO_INIT, "false"));

        if (prUrl == null || clientId == null || vaultKeySecret == null || vaultCertSecret == null) {
            monitor.warning("iShare Core is not configured. Extension will not be initialized.");
            monitor.warning("Required settings: " + ISHARE_PR_URL + ", " + ISHARE_CLIENT_ID + ", " +
                ISHARE_VAULT_KEY_SECRET + ", " + ISHARE_VAULT_CERT_SECRET);
            return;
        }

        OkHttpClient httpClient = new OkHttpClient.Builder()
                .connectTimeout(30, TimeUnit.SECONDS)
                .readTimeout(30, TimeUnit.SECONDS)
                .writeTimeout(30, TimeUnit.SECONDS)
                .build();
        ObjectMapper objectMapper = new ObjectMapper();

        // Runtimes that host a single participant (the federated catalog, for one) configure no
        // context id; they get the default identity and nothing else.
        String defaultContextId = context.getSetting(EDC_PARTICIPANT_CONTEXT_ID, null);
        String defaultDid = context.getSetting(EDC_PARTICIPANT_ID, null);
        if (defaultDid == null || defaultDid.isBlank()) {
            monitor.warning(EDC_PARTICIPANT_ID + " is not set — capabilities documents will advertise no "
                    + "participant DID and catalog crawlers cannot resolve this party's DSP audience");
        }

        identityRegistry = new IShareIdentityRegistry(defaultContextId, monitor);
        tokenServiceFactory = new IShareTokenServiceFactory(prUrl, vault, monitor, httpClient, objectMapper);

        var defaultIdentity = new IShareContextIdentity(defaultContextId, clientId, defaultDid);
        tokenService = tokenServiceFactory.create(clientId,
                context.getSetting(ISHARE_PR_ISS, null), context.getSetting(ISHARE_PR_AUD, null),
                vaultKeySecret, vaultCertSecret);
        prClient = new IShareParticipantRegistryClient(prUrl, tokenService, monitor, httpClient, objectMapper);
        identityRegistry.registerDefault(defaultIdentity, tokenService, prClient);

        registerContextIdentities(context, defaultDid, defaultContextId);

        if (participantContextConfig != null) {
            identityRegistry.enableRuntimeLookup(participantContextConfig, tokenServiceFactory);
        } else {
            monitor.info("No ParticipantContextConfig on this runtime — iShare identities come from configuration "
                    + "only, so a tenant onboarded after boot inherits the default party");
        }

        monitor.info("iShare Core Extension initialized successfully (default party '%s', context '%s'; contexts fixed at boot: %s)"
                .formatted(clientId, defaultContextId == null ? "<unset>" : defaultContextId,
                        identityRegistry.contexts()));

        // Non-fatal: a failure here only means the PR is not yet reachable / the vault secrets are
        // not seeded — it does NOT stop the runtime from booting.
        if (autoInit) {
            verifyTokenAcquisition(defaultContextId, tokenService);
            for (var ctx : identityRegistry.contexts()) {
                if (!ctx.equals(defaultContextId)) {
                    verifyTokenAcquisition(ctx, identityRegistry.tokenService(ctx));
                }
            }
        }
    }

    /**
     * Read {@code ishare.contexts.<contextId>.*}. A context that names a different party without
     * its own key/cert is skipped rather than signed with the default party's certificate: the PR
     * validates client_id against the certificate's serialNumber, so that combination is rejected
     * in a way that is hard to trace back to configuration.
     */
    private void registerContextIdentities(ServiceExtensionContext context, String defaultDid,
                                           String defaultContextId) {
        Config contexts = context.getConfig(ISHARE_CONTEXTS);
        contexts.partition().forEach(contextConfig -> {
            String contextId = contextConfig.currentNode();
            if (contextId == null || contextId.isBlank() || contextId.equals(defaultContextId)) {
                return;
            }

            String contextClientId = contextConfig.getString(KEY_CLIENT_ID, null);
            if (contextClientId == null || contextClientId.isBlank()) {
                monitor.warning("iShare context '%s' has no %s — skipping, it will inherit the default party identity"
                        .formatted(contextId, KEY_CLIENT_ID));
                return;
            }

            String keySecret = contextConfig.getString(KEY_VAULT_KEY_SECRET, null);
            String certSecret = contextConfig.getString(KEY_VAULT_CERT_SECRET, null);
            if (keySecret == null || keySecret.isBlank() || certSecret == null || certSecret.isBlank()) {
                monitor.severe(("iShare context '%s' declares party '%s' but no %s / %s of its own — skipping. "
                        + "The PR validates client_id against the certificate serialNumber, so signing this party's "
                        + "assertions with the default certificate would be rejected.")
                        .formatted(contextId, contextClientId, KEY_VAULT_KEY_SECRET, KEY_VAULT_CERT_SECRET));
                return;
            }

            String did = contextConfig.getString(KEY_PARTICIPANT_DID, null);
            if (did == null || did.isBlank()) {
                did = IShareContextIdentity.deriveDid(defaultDid, contextId);
                if (did == null) {
                    monitor.warning(("iShare context '%s': cannot derive a did:web from %s ('%s') — set %s explicitly, "
                            + "otherwise its capabilities document advertises no participant DID")
                            .formatted(contextId, EDC_PARTICIPANT_ID, defaultDid, KEY_PARTICIPANT_DID));
                }
            }

            var contextTokenService = tokenServiceFactory.create(contextClientId,
                    contextConfig.getString(KEY_PR_ISS, null), contextConfig.getString(KEY_PR_AUD, null),
                    keySecret, certSecret);
            identityRegistry.register(
                    new IShareContextIdentity(contextId, contextClientId, did),
                    contextTokenService,
                    new IShareParticipantRegistryClient(tokenServiceFactory.participantRegistryUrl(),
                            contextTokenService, monitor, tokenServiceFactory.httpClient(),
                            tokenServiceFactory.objectMapper()));
            monitor.info("iShare identity registered for participant context '%s' (party '%s', did '%s')"
                    .formatted(contextId, contextClientId, did == null ? "<unresolved>" : did));
        });
    }


    private void verifyTokenAcquisition(String contextId, IShareTokenService service) {
        if (service == null) {
            return;
        }
        var label = contextId == null ? "default context" : "context '" + contextId + "'";
        var result = service.getAccessToken();
        if (result.succeeded()) {
            monitor.info("Acquired a Participant Registry access token for " + label);
        } else {
            monitor.warning("Auto-init token acquisition failed for %s (non-fatal, runtime continues): %s"
                    .formatted(label, result.getFailureDetail()));
        }
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }

    @Provider
    public IShareTokenService tokenService() {
        return tokenService;
    }

    @Provider
    public IShareParticipantRegistryClient participantRegistryClient() {
        return prClient;
    }

    @Provider
    public IShareIdentityRegistry identityRegistry() {
        return identityRegistry;
    }
}
