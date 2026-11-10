package pl.psnc.edc.extension.dcatdistributions;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset;
import org.eclipse.edc.connector.controlplane.catalog.spi.DataService;
import org.eclipse.edc.connector.controlplane.catalog.spi.Distribution;
import org.eclipse.edc.connector.controlplane.catalog.spi.DistributionResolver;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.types.domain.DataAddress;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.ID;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.TYPE;
import static org.eclipse.edc.jsonld.spi.Namespaces.DCAT_SCHEMA;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ACCESS_SERVICE_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DATA_SERVICE_TYPE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DISTRIBUTION_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_DISTRIBUTION_TYPE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ENDPOINT_DESCRIPTION_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCAT_ENDPOINT_URL_ATTRIBUTE;
import static org.eclipse.edc.jsonld.spi.PropertyAndTypeNames.DCT_FORMAT_ATTRIBUTE;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

/**
 * Advertises each source distribution of an asset once per transfer type, next to the generic entries; the data
 * model is in the README.
 */
class SourceDistributionResolver implements DistributionResolver {

    static final String SOURCE_DISTRIBUTION = EDC_NAMESPACE + "sourceDistribution";
    static final String ACCESS_URL = DCAT_SCHEMA + "accessURL";
    // the connector adds these; a source entry carrying them would point consumers past the connector
    private static final Set<String> NOT_COPIED = Set.of(ID, TYPE, ACCESS_URL, DCAT_SCHEMA + "downloadURL",
            DCT_FORMAT_ATTRIBUTE, DCAT_ACCESS_SERVICE_ATTRIBUTE);
    // the consumer UI offers a custom path, query parameters or a transfer without a distribution only when the
    // data plane allows them; the values are the data plane's defaults
    private static final Map<String, Boolean> PUBLISHED_FLAGS = Map.of(
            "proxyPath", false, "proxyQueryParams", false, "baseUrlDownloadable", true);

    private final DistributionResolver upstream;
    private final ObjectMapper mapper;
    private final Monitor monitor;

    SourceDistributionResolver(DistributionResolver upstream, ObjectMapper mapper, Monitor monitor) {
        this.upstream = upstream;
        this.mapper = mapper;
        this.monitor = monitor;
    }

    @Override
    public List<Distribution> getDistributions(String protocol, Asset asset) {
        var generic = upstream.getDistributions(protocol, asset);
        if (asset.isCatalog()) {
            return generic;
        }
        var dataAddress = asset.getDataAddress();
        // from the DataAddress the data plane enforces, over any copy a client wrote into the properties
        PUBLISHED_FLAGS.forEach((flag, fallback) -> asset.getProperties().put(EDC_NAMESPACE + flag, String.valueOf(flag(dataAddress, flag, fallback))));

        var stored = asset.getProperties().get(DCAT_DISTRIBUTION_ATTRIBUTE);
        if (stored == null) {
            return generic;
        }
        var sources = asMaps(stored);
        // shortcut: an in-memory asset index hands out the stored asset, so the entries written below stay in it and
        // are reused here; the SQL index of every built image returns a fresh asset per query
        if (sources.stream().anyMatch(source -> source.containsKey(SOURCE_DISTRIBUTION))) {
            return generic;
        }

        var urls = distributionUrls(asset.getId(), dataAddress);
        var entries = new ArrayList<Map<String, Object>>();
        if (flag(dataAddress, "baseUrlDownloadable", true) || flag(dataAddress, "proxyPath", false)) {
            generic.forEach(distribution -> entries.add(entry(distribution)));
        }
        for (var source : sources) {
            if (source.get(ID) instanceof String id && urls.containsKey(id)) {
                generic.forEach(distribution -> entries.add(sourceEntry(source, id, distribution)));
            } else {
                monitor.warning("Asset %s: distribution %s has no URL in distributionUrls, not advertised".formatted(asset.getId(), source.get(ID)));
            }
        }
        if (entries.isEmpty()) {
            // DSP requires at least one distribution per dataset
            monitor.warning("Asset %s has no downloadable distribution, advertising the generic entries".formatted(asset.getId()));
            generic.forEach(distribution -> entries.add(entry(distribution)));
        }
        // the dataset copies the asset properties after the distributions, so this list replaces the generic one
        asset.getProperties().put(DCAT_DISTRIBUTION_ATTRIBUTE, entries);
        return generic;
    }

    // the same shape the DSP Distribution and DataService transformers write
    private static Map<String, Object> entry(Distribution distribution) {
        var entry = new LinkedHashMap<String, Object>();
        entry.put(TYPE, DCAT_DISTRIBUTION_TYPE);
        entry.put(DCT_FORMAT_ATTRIBUTE, Map.of(ID, distribution.getFormat()));
        entry.put(DCAT_ACCESS_SERVICE_ATTRIBUTE, dataService(distribution.getDataService()));
        return entry;
    }

    private static Map<String, Object> sourceEntry(Map<String, Object> source, String id, Distribution distribution) {
        var entry = new LinkedHashMap<String, Object>();
        entry.put(ID, id + "#" + distribution.getFormat());
        entry.putAll(entry(distribution));
        entry.put(SOURCE_DISTRIBUTION, id);
        var endpointUrl = distribution.getDataService().getEndpointUrl();
        if (endpointUrl != null) {
            entry.put(ACCESS_URL, Map.of(ID, endpointUrl));
        }
        source.forEach((key, value) -> {
            if (!NOT_COPIED.contains(key)) {
                entry.put(key, value);
            }
        });
        return entry;
    }

    private static Map<String, Object> dataService(DataService dataService) {
        var json = new LinkedHashMap<String, Object>();
        json.put(ID, dataService.getId());
        json.put(TYPE, DCAT_DATA_SERVICE_TYPE);
        if (dataService.getEndpointDescription() != null) {
            json.put(DCAT_ENDPOINT_DESCRIPTION_ATTRIBUTE, dataService.getEndpointDescription());
        }
        if (dataService.getEndpointUrl() != null) {
            json.put(DCAT_ENDPOINT_URL_ATTRIBUTE, dataService.getEndpointUrl());
        }
        return json;
    }

    @SuppressWarnings("unchecked")
    private List<Map<String, Object>> asMaps(Object stored) {
        // stored as expanded JSON-LD: one object, or a list of them
        var value = mapper.convertValue(stored, Object.class);
        var values = value instanceof List<?> list ? list : List.of(value);
        return values.stream().filter(Map.class::isInstance).map(map -> (Map<String, Object>) map).toList();
    }

    // a JSON string in the DataAddress: a nested object would be stored as expanded JSON-LD with rewritten keys
    private Map<String, String> distributionUrls(String assetId, DataAddress dataAddress) {
        var json = dataAddress == null ? null : dataAddress.getStringProperty("distributionUrls");
        if (json == null) {
            return Map.of();
        }
        try {
            return mapper.readValue(json, new TypeReference<>() { });
        } catch (JsonProcessingException e) {
            monitor.warning("Asset %s: distributionUrls is not a JSON object of id to URL".formatted(assetId));
            return Map.of();
        }
    }

    private static boolean flag(DataAddress dataAddress, String key, boolean defaultValue) {
        var value = dataAddress == null ? null : dataAddress.getStringProperty(key);
        return value == null ? defaultValue : Boolean.parseBoolean(value);
    }
}
