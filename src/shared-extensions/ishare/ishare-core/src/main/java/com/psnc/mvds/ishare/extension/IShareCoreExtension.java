package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import com.psnc.mvds.ishare.service.IShareTokenService;
import okhttp3.OkHttpClient;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.security.Vault;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.concurrent.TimeUnit;

/**
 * Core iShare extension: builds the JWT signing / token-acquisition foundation and the Participant
 * Registry client, and provides them to the other iShare modules (REST API, capabilities).
 *
 * <p>This module owns the shared identity/signing configuration and the {@link IShareTokenService}
 * (whose {@code signClaims} is reused by the capabilities endpoint).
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

    @Inject
    private Monitor monitor;

    @Inject
    private Vault vault;

    private IShareTokenService tokenService;
    private IShareParticipantRegistryClient prClient;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        monitor.info("Initializing iShare Core Extension");

        // Get configuration
        String prUrl = context.getSetting(ISHARE_PR_URL, null);
        String clientId = context.getSetting(ISHARE_CLIENT_ID, null);
        String vaultKeySecret = context.getSetting(ISHARE_VAULT_KEY_SECRET, null);
        String vaultCertSecret = context.getSetting(ISHARE_VAULT_CERT_SECRET, null);
        boolean autoInit = Boolean.parseBoolean(context.getSetting(ISHARE_AUTO_INIT, "false"));

        // Validate configuration
        if (prUrl == null || clientId == null || vaultKeySecret == null || vaultCertSecret == null) {
            monitor.warning("iShare Core is not configured. Extension will not be initialized.");
            monitor.warning("Required settings: " + ISHARE_PR_URL + ", " + ISHARE_CLIENT_ID + ", " +
                ISHARE_VAULT_KEY_SECRET + ", " + ISHARE_VAULT_CERT_SECRET);
            return;
        }

        // Resolve iss/aud for the PR token client assertion.
        // Rule: if only one of pr.aud/pr.iss is set, the other mirrors it;
        // if neither is set, both fall back to the participant's client id.
        String prIss = context.getSetting(ISHARE_PR_ISS, null);
        String prAud = context.getSetting(ISHARE_PR_AUD, null);
        if ((prIss == null || prIss.isBlank()) && (prAud == null || prAud.isBlank())) {
            prIss = clientId;
            prAud = clientId;
        } else if (prIss == null || prIss.isBlank()) {
            prIss = prAud;
        } else if (prAud == null || prAud.isBlank()) {
            prAud = prIss;
        }

        // Create HTTP client with reasonable timeouts
        OkHttpClient httpClient = new OkHttpClient.Builder()
                .connectTimeout(30, TimeUnit.SECONDS)
                .readTimeout(30, TimeUnit.SECONDS)
                .writeTimeout(30, TimeUnit.SECONDS)
                .build();

        ObjectMapper objectMapper = new ObjectMapper();

        // Initialize token service — reads keys from Hashicorp Vault at runtime
        tokenService = new IShareTokenService(
                prUrl,
                clientId,
                prIss,
                prAud,
                vaultKeySecret,
                vaultCertSecret,
                vault,
                monitor,
                httpClient,
                objectMapper
        );

        // Initialize PR client
        prClient = new IShareParticipantRegistryClient(
                prUrl,
                tokenService,
                monitor,
                httpClient,
                objectMapper
        );

        monitor.info("iShare Core Extension initialized successfully");

        // Auto-initialize if configured. Non-fatal: a failure here only means the PR is not yet
        // reachable / the vault secrets are not seeded — it does NOT stop the runtime from booting.
        if (autoInit) {
            monitor.info("Auto-initialization enabled, testing token acquisition...");
            Result<String> tokenResult = tokenService.getAccessToken();
            if (tokenResult.succeeded()) {
                monitor.info("Successfully acquired access token from Participant Registry");
            } else {
                monitor.warning("Auto-init token acquisition failed (non-fatal, runtime continues): "
                        + tokenResult.getFailureDetail());
            }
        }
    }

    @Provider
    public IShareTokenService tokenService() {
        return tokenService;
    }

    @Provider
    public IShareParticipantRegistryClient participantRegistryClient() {
        return prClient;
    }
}
