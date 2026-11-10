package pl.psnc.edc.extension.assetwrite;

import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.spi.WebService;
import org.eclipse.edc.web.spi.configuration.ApiContext;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.List;

import static org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset.EDC_ASSET_TYPE;

@Extension(AssetWriteExtension.NAME)
public class AssetWriteExtension implements ServiceExtension {

    public static final String NAME = "Asset Write";

    // only these two: every prefix registered here also changes the compaction of policies, catalogs and
    // the other responses of the management API that existing clients read
    private static final List<String> COMPACTED_PREFIXES = List.of("dcat", "dct");
    // the JSON-LD scopes of the stock v3 and v5beta management APIs
    private static final List<String> MANAGEMENT_SCOPES = List.of("MANAGEMENT_API", "MANAGEMENT_API:v4");

    @Inject
    private WebService webService;
    @Inject
    private JsonLd jsonLd;
    @Inject
    private JsonObjectValidatorRegistry validatorRegistry;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var defaultContext = DefaultAssetContext.load();
        jsonLd.registerCachedDocument(DefaultAssetContext.URL, defaultContextUri());
        webService.registerResource(ApiContext.MANAGEMENT, new AssetContextFilter(defaultContext));
        // runs next to the stock asset validator, on create and update of v3 and v5beta
        validatorRegistry.register(EDC_ASSET_TYPE, new AssetDistributionValidator());

        MANAGEMENT_SCOPES.forEach(scope -> COMPACTED_PREFIXES.forEach(prefix ->
                jsonLd.registerNamespace(prefix, defaultContext.prefixes().getString(prefix), scope)));
    }

    private URI defaultContextUri() {
        try {
            return getClass().getClassLoader().getResource(DefaultAssetContext.RESOURCE).toURI();
        } catch (URISyntaxException e) {
            throw new EdcException(e);
        }
    }
}
