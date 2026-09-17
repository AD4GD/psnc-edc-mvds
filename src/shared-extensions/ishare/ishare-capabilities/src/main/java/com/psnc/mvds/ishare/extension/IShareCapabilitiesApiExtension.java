package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.service.IShareCapabilitiesService;
import com.psnc.mvds.ishare.service.IShareTokenService;
import org.eclipse.edc.runtime.metamodel.annotation.Configuration;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.runtime.metamodel.annotation.Settings;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.PortMapping;
import org.eclipse.edc.web.spi.configuration.PortMappingRegistry;

/**
 * Builds the iSHARE capabilities service (reusing {@link IShareTokenService} from ishare-core for
 * signing) and registers the {@code /capabilities} REST controller on its own web context,
 * configurable via {@code web.http.capabilities.port} and {@code web.http.capabilities.path} — the
 * same mechanism used by the other EDC API contexts (management, protocol, catalog, ...).
 */
@Extension(value = IShareCapabilitiesApiExtension.NAME)
public class IShareCapabilitiesApiExtension implements ServiceExtension {

    public static final String NAME = "iShare Capabilities API Extension";

    public static final String CONTEXT_ALIAS = "capabilities";

    /** Core EDC setting holding this runtime's DSP participant id (a did:web); published as {{PARTICIPANT_DID}}. */
    private static final String EDC_PARTICIPANT_ID = "edc.participant.id";

    @Setting(description = "Optional path to an external capabilities template JSON file. Falls back to the bundled template if unset or unreadable.")
    public static final String ISHARE_CAPABILITIES_FILE = "ishare.capabilities.file";

    @Setting(description = "Name of the bundled capabilities template resource to use (e.g. 'capabilities-template-connector.json' or 'capabilities-template-fc.json'). Ignored when an external file is provided.", defaultValue = "capabilities-template-connector.json")
    public static final String ISHARE_CAPABILITIES_TEMPLATE = "ishare.capabilities.template";

    @Setting(description = "Validity in seconds of the generated /capabilities token", defaultValue = "30")
    public static final String ISHARE_CAPABILITIES_TOKEN_VALIDITY = "ishare.capabilities.token.validity";

    @Setting(description = "Base URL of the Dashboard service ({{DASHBOARD_URL}} in the template). Defaults to the request base URL if unset (single-gateway/localhost).")
    public static final String ISHARE_CAPABILITIES_URL_DASHBOARD = "ishare.capabilities.url.dashboard";

    @Setting(description = "Base URL of the Keycloak/OIDC service ({{KEYCLOAK_URL}} in the template). Defaults to the request base URL if unset.")
    public static final String ISHARE_CAPABILITIES_URL_KEYCLOAK = "ishare.capabilities.url.keycloak";

    @Setting(description = "Base URL of the Identity Hub service ({{IDENTITYHUB_URL}} in the template). Defaults to the request base URL if unset.")
    public static final String ISHARE_CAPABILITIES_URL_IDENTITYHUB = "ishare.capabilities.url.identityhub";

    @Inject
    private Monitor monitor;

    @Inject
    private WebService webService;

    @Inject
    private PortMappingRegistry portMappingRegistry;

    // Provided by ishare-core; may be absent when iShare is not configured for this runtime.
    @Inject(required = false)
    private IShareTokenService tokenService;

    @Configuration
    private CapabilitiesApiConfiguration apiConfiguration;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        if (tokenService == null) {
            monitor.warning("iShare token service not available (core not configured), " +
                    "/capabilities endpoint not registered");
            return;
        }

        // party_id is the participant's single iSHARE identity (same as the M2M token client_id).
        String partyId = tokenService.getClientId();
        // participant DID (did:web) = the DCP identity this runtime presents on DSP; consumers use it
        // as the crawl-target audience / expected caller identity. Read from the core EDC setting.
        String participantDid = context.getSetting(EDC_PARTICIPANT_ID, null);
        if (participantDid == null || participantDid.isBlank()) {
            monitor.warning("edc.participant.id is not set — the capabilities 'identity-hub-did' feature "
                    + "will be empty and catalog crawlers cannot resolve this party's DSP audience");
        }
        String templateFile = context.getSetting(ISHARE_CAPABILITIES_FILE, null);
        String templateResource = context.getSetting(ISHARE_CAPABILITIES_TEMPLATE, "capabilities-template-connector.json");
        long tokenValidity = Long.parseLong(context.getSetting(ISHARE_CAPABILITIES_TOKEN_VALIDITY, "30"));
        String dashboardUrl = context.getSetting(ISHARE_CAPABILITIES_URL_DASHBOARD, null);
        String keycloakUrl = context.getSetting(ISHARE_CAPABILITIES_URL_KEYCLOAK, null);
        String identityHubUrl = context.getSetting(ISHARE_CAPABILITIES_URL_IDENTITYHUB, null);

        var capabilitiesService = new IShareCapabilitiesService(
                templateFile,
                templateResource,
                partyId,
                participantDid,
                tokenValidity,
                dashboardUrl,
                keycloakUrl,
                identityHubUrl,
                tokenService,
                monitor,
                new ObjectMapper()
        );

        portMappingRegistry.register(new PortMapping(CONTEXT_ALIAS, apiConfiguration.port(), apiConfiguration.path()));
        webService.registerResource(CONTEXT_ALIAS, new IShareCapabilitiesApiController(capabilitiesService));
        monitor.info("iShare Capabilities API registered at " + apiConfiguration.path()
                + " (port " + apiConfiguration.port() + ")");
    }

    @Settings
    record CapabilitiesApiConfiguration(
            @Setting(key = "web.http." + CONTEXT_ALIAS + ".port", description = "Port for " + CONTEXT_ALIAS + " api context", defaultValue = 8087 + "")
            int port,
            @Setting(key = "web.http." + CONTEXT_ALIAS + ".path", description = "Path for " + CONTEXT_ALIAS + " api context", defaultValue = "/api/capabilities")
            String path
    ) {
    }
}
