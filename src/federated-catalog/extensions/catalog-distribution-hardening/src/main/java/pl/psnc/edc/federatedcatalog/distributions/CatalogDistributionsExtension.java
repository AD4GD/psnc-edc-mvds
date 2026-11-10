package pl.psnc.edc.federatedcatalog.distributions;

import jakarta.json.JsonValue;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.participant.spi.ParticipantIdMapper;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provides;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;

/**
 * The registry takes the first transformer for a type pair, so this must initialize before the stock
 * FederatedCatalogCacheExtension. It injects ParticipantIdMapper, so declaring it as provided here forces that order.
 */
@Extension(CatalogDistributionsExtension.NAME)
@Provides(ParticipantIdMapper.class)
public class CatalogDistributionsExtension implements ServiceExtension {

    public static final String NAME = "Catalog Distributions";

    @Inject
    private TypeTransformerRegistry registry;
    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var log = monitor.withPrefix(NAME);
        registry.register(new TolerantDatasetTransformer(log));
        registry.register(new DatasetSkippingCatalogTransformer());
    }

    @Override
    public void start() {
        var log = monitor.withPrefix(NAME);
        var active = registry.transformerFor(JsonValue.EMPTY_JSON_OBJECT, Dataset.class);
        if (active instanceof TolerantDatasetTransformer) {
            log.info("Active: tolerant JsonObject->Dataset transformer is the registered one");
        } else {
            log.severe("NOT active: JsonObject->Dataset is handled by " + active.getClass().getName());
        }
    }
}
