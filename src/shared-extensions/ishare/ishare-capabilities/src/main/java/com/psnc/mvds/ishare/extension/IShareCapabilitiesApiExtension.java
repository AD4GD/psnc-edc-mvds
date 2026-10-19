package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.service.IShareCapabilitiesService;
import com.psnc.mvds.ishare.service.IShareIdentityRegistry;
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
 * Builds the iSHARE capabilities service and registers the {@code /capabilities} REST controller on
 * its own web context, configurable via {@code web.http.capabilities.port} and
 * {@code web.http.capabilities.path} — the same mechanism used by the other EDC API contexts
 * (management, protocol, catalog, ...).
 *
 * <p>Identities come from {@link IShareIdentityRegistry} in ishare-core and are resolved per
 * request, so a virtual connector serves one document per participant context.
 */
@Extension(value = IShareCapabilitiesApiExtension.NAME)
public class IShareCapabilitiesApiExtension implements ServiceExtension {

    public static final String NAME = "iShare Capabilities API Extension";

    public static final String CONTEXT_ALIAS = "capabilities";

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
    private IShareIdentityRegistry identityRegistry;

    @Configuration
    private CapabilitiesApiConfiguration apiConfiguration;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        if (identityRegistry == null || identityRegistry.isEmpty()) {
            monitor.warning("No iShare identity available (core not configured), " +
                    "/capabilities endpoint not registered");
            return;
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
                tokenValidity,
                dashboardUrl,
                keycloakUrl,
                identityHubUrl,
                monitor,
                new ObjectMapper()
        );

        portMappingRegistry.register(new PortMapping(CONTEXT_ALIAS, apiConfiguration.port(), apiConfiguration.path()));
        webService.registerResource(CONTEXT_ALIAS,
                new IShareCapabilitiesApiController(capabilitiesService, identityRegistry));
        monitor.info("iShare Capabilities API registered at %s (port %d) for context(s) %s"
                .formatted(apiConfiguration.path(), apiConfiguration.port(), identityRegistry.contexts()));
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
