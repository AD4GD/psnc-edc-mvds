package pl.psnc.edc.federatedcatalog.distributions;

import jakarta.json.JsonObject;
import org.eclipse.edc.catalog.transform.JsonObjectToCatalogTransformer;
import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.transform.spi.TransformerContext;

import java.util.Objects;

/** Drops the datasets that {@link TolerantDatasetTransformer} skipped (the stock catalog transformer adds them as null). */
class DatasetSkippingCatalogTransformer extends JsonObjectToCatalogTransformer {

    @Override
    public Catalog transform(JsonObject object, TransformerContext context) {
        var catalog = super.transform(object, context);
        if (catalog != null) {
            catalog.getDatasets().removeIf(Objects::isNull);
        }
        return catalog;
    }
}
