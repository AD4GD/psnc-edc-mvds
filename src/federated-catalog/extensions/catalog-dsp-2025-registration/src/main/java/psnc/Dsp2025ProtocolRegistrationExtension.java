package psnc;

import org.eclipse.edc.catalog.spi.FccApiContexts;
import org.eclipse.edc.crawler.spi.CrawlerActionRegistry;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.jsonld.spi.Namespaces;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.message.RemoteMessageDispatcherRegistry;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;

import java.lang.reflect.Field;
import java.util.Map;

import static org.eclipse.edc.protocol.dsp.spi.type.Dsp2025Constants.DATASPACE_PROTOCOL_HTTP_V_2025_1;
import static org.eclipse.edc.protocol.dsp.spi.type.Dsp2025Constants.DSP_TRANSFORMER_CONTEXT_V_2025_1;
import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;

@Extension(value = Dsp2025ProtocolRegistrationExtension.NAME)
public class Dsp2025ProtocolRegistrationExtension implements ServiceExtension {

    public static final String NAME = "DSP 2025-1 Protocol Registration";

    private static final String[] STALE_PREFIXES = {
        "vocab", "edc", "odrl", "dcat", "dct", "dspace"
    };

    @Inject
    private CrawlerActionRegistry crawlerActionRegistry;

    @Inject
    private RemoteMessageDispatcherRegistry dispatcherRegistry;

    @Inject
    private JsonLd jsonLdService;

    @Inject
    private TypeManager typeManager;

    @Inject
    private TypeTransformerRegistry transformerRegistry;

    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var catalogQueryScope = FccApiContexts.CATALOG_QUERY;

        // Remove stale v0.8 namespace prefixes registered by FederatedCatalogApiExtension.
        // There is no public unregister API so we use reflection on TitaniumJsonLd.scopedNamespaces.
        try {
            Field field = jsonLdService.getClass().getDeclaredField("scopedNamespaces");
            field.setAccessible(true);
            @SuppressWarnings("unchecked")
            Map<String, Map<String, String>> scopedNamespaces =
                    (Map<String, Map<String, String>>) field.get(jsonLdService);
            Map<String, String> catalogNamespaces = scopedNamespaces.get(catalogQueryScope);
            if (catalogNamespaces != null) {
                for (String prefix : STALE_PREFIXES) {
                    catalogNamespaces.remove(prefix);
                }
                monitor.debug("[DSP2025] Removed stale v0.8 namespaces from CATALOG_QUERY scope");
            }
        } catch (Exception e) {
            monitor.warning("[DSP2025] Could not remove stale namespaces via reflection: " + e.getMessage());
        }

        // Register 2025-1 contexts for CATALOG_QUERY scope
        jsonLdService.registerContext(Namespaces.DSPACE_CONTEXT_2025_1, catalogQueryScope);
        jsonLdService.registerContext(Namespaces.EDC_DSPACE_CONTEXT, catalogQueryScope);

        // Register crawler action using our fixed fetcher that sends DATASPACE_PROTOCOL_HTTP_V_2025_1
        var mapper = typeManager.getMapper(JSON_LD);
        var dsp2025TransformerRegistry = transformerRegistry.forContext(DSP_TRANSFORMER_CONTEXT_V_2025_1);
        crawlerActionRegistry.register(DATASPACE_PROTOCOL_HTTP_V_2025_1,
                new Dsp2025CatalogRequestAction(dispatcherRegistry, context.getMonitor(), mapper, dsp2025TransformerRegistry, jsonLdService));
    }
}
