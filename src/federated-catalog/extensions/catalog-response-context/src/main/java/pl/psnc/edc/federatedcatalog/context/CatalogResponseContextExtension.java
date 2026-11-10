package pl.psnc.edc.federatedcatalog.context;

import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Map;

/**
 * Compacts the catalogs of the query API to these prefixes, which every response then carries in its {@code @context}.
 */
@Extension(CatalogResponseContextExtension.NAME)
public class CatalogResponseContextExtension implements ServiceExtension {

    public static final String NAME = "Catalog Response Context";

    // the connector's default asset context, so a catalog reads like the assets it was made from
    static final Map<String, String> PREFIXES = Map.ofEntries(
            Map.entry("edc", "https://w3id.org/edc/v0.0.1/ns/"),
            Map.entry("dcat", "http://www.w3.org/ns/dcat#"),
            Map.entry("dct", "http://purl.org/dc/terms/"),
            Map.entry("dspace", "https://w3id.org/dspace/2025/1/"),
            Map.entry("odrl", "http://www.w3.org/ns/odrl/2/"),
            Map.entry("xsd", "http://www.w3.org/2001/XMLSchema#"),
            Map.entry("foaf", "http://xmlns.com/foaf/0.1/"),
            Map.entry("vcard", "http://www.w3.org/2006/vcard/ns#"),
            Map.entry("adms", "http://www.w3.org/ns/adms#"),
            Map.entry("locn", "http://www.w3.org/ns/locn#"),
            Map.entry("prov", "http://www.w3.org/ns/prov#"),
            Map.entry("skos", "http://www.w3.org/2004/02/skos/core#"),
            Map.entry("gsp", "http://www.opengis.net/ont/geosparql#"),
            Map.entry("stac", "https://stacspec.org/terms/"));
    // v4 only: every client uses it, and v3 already fails to compact (500) with the stock contexts
    static final String SCOPE = "MANAGEMENT_API:v4";

    @Inject
    private JsonLd jsonLd;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        PREFIXES.forEach((prefix, iri) -> jsonLd.registerNamespace(prefix, iri, SCOPE));
    }
}
