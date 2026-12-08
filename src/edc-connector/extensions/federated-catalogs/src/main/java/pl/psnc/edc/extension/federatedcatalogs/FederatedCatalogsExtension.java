package pl.psnc.edc.extension.federatedcatalogs;

import jakarta.json.Json;
import jakarta.json.JsonValue;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.connector.controlplane.services.spi.catalog.CatalogService;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.participantcontext.spi.service.ParticipantContextService;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;
import pl.psnc.edc.extension.settings.ParticipantSettings;
import pl.psnc.edc.extension.settings.SettingDefinition;

import java.net.http.HttpClient;
import java.time.Duration;

/**
 * The Federated Catalogs a participant queries, as a participant setting, and the endpoint that queries one. The
 * data space's catalog from the connector configuration is the default list.
 */
@Extension(FederatedCatalogsExtension.NAME)
public class FederatedCatalogsExtension implements ServiceExtension {

    public static final String NAME = "Federated Catalogs";
    static final String DEFAULT_NAME = "default";
    static final String DEFAULT_LABEL = "Data space catalog";

    // no dashes: the keys are set through EDC_* environment variables
    @Setting(key = "edc.federatedcatalog.address", description = "DSP endpoint of the data space's Federated Catalog, the default catalog", required = false)
    private String defaultAddress;
    @Setting(key = "edc.federatedcatalog.id", description = "DID of the data space's Federated Catalog; read from the catalog when not set", required = false)
    private String defaultId;

    @Inject
    private ParticipantSettings settings;
    @Inject
    private WebService webService;
    @Inject
    private AuthorizationService authorizationService;
    @Inject
    private CatalogService catalogService;
    @Inject
    private ParticipantContextService participantContextService;
    @Inject
    private JsonLd jsonLd;
    @Inject
    private TypeTransformerRegistry transformerRegistry;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        settings.register(SettingDefinition.value(FederatedCatalog.SETTING, FederatedCatalog::validate, this::defaultCatalogs));
        settings.register(SettingDefinition.secret(FederatedCatalog.API_KEY_SETTING));
        var httpClient = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
        webService.registerResource(ApiContext.MANAGEMENT, new FederatedCatalogsController(settings, catalogService,
                participantContextService, authorizationService, jsonLd, transformerRegistry.forContext("management-api"), httpClient));
    }

    JsonValue defaultCatalogs() {
        var catalogs = Json.createArrayBuilder();
        if (defaultAddress != null && !defaultAddress.isBlank()) {
            catalogs.add(new FederatedCatalog(DEFAULT_NAME, DEFAULT_LABEL, FederatedCatalog.DSP, defaultAddress, defaultId).toJson());
        }
        return catalogs.build();
    }
}
