package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import jakarta.json.JsonException;
import jakarta.json.JsonObject;
import jakarta.json.JsonString;
import jakarta.json.JsonValue;
import org.eclipse.edc.validator.spi.ValidationResult;
import org.eclipse.edc.validator.spi.Validator;
import org.eclipse.edc.validator.spi.Violation;

import java.io.StringReader;
import java.net.URI;
import java.net.URISyntaxException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

import static org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset.EDC_ASSET_DATA_ADDRESS;
import static org.eclipse.edc.connector.controlplane.asset.spi.domain.Asset.EDC_ASSET_PROPERTIES;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.ID;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.TYPE;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.VALUE;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

/**
 * The asset rules of the DCAT distribution model (dcat-distributions/README.md): keeps source URLs out of the
 * catalog and every advertised dataset valid DSP. Works on the expanded JSON-LD and reports all violations at once.
 */
class AssetDistributionValidator implements Validator<JsonObject> {

    private static final String DCAT = "http://www.w3.org/ns/dcat#";
    private static final String DCT = "http://purl.org/dc/terms/";
    private static final String DISTRIBUTION = DCAT + "distribution";
    private static final String BASE_URL_DOWNLOADABLE = EDC_NAMESPACE + "baseUrlDownloadable";
    private static final String DISTRIBUTION_URLS = EDC_NAMESPACE + "distributionUrls";
    private static final String BASE_URL = EDC_NAMESPACE + "baseUrl";
    private static final Pattern ID_PATTERN = Pattern.compile("^[A-Za-z0-9._~:-]{1,128}$");
    // added by the connector; from the asset they would point consumers past it
    private static final Map<String, String> CONNECTOR_FIELDS = Map.of(
            DCAT + "accessURL", "dcat:accessURL", DCAT + "downloadURL", "dcat:downloadURL",
            DCT + "format", "dct:format", DCAT + "accessService", "dcat:accessService");
    // metadata, baseUrl, proxyPath and proxyQueryParams join this list once DEM-798 has migrated the assets that
    // still carry them in their properties (and the dashboard has stopped sending them)
    private static final Map<String, String> RESERVED = Map.of(
            ID, "@id", TYPE, "@type", "http://www.w3.org/ns/odrl/2/hasPolicy", "odrl:hasPolicy",
            BASE_URL_DOWNLOADABLE, "baseUrlDownloadable", DISTRIBUTION_URLS, "distributionUrls");

    @Override
    public ValidationResult validate(JsonObject asset) {
        var properties = firstObject(asset.get(EDC_ASSET_PROPERTIES));
        var dataAddress = firstObject(asset.get(EDC_ASSET_DATA_ADDRESS));
        var violations = new ArrayList<Violation>();

        RESERVED.forEach((key, name) -> {
            if (properties.containsKey(key)) {
                violations.add(Violation.violation("property \"%s\" is reserved%s".formatted(name,
                        key.startsWith(EDC_NAMESPACE) ? " and belongs in the dataAddress" : ""), "properties." + name));
            }
        });

        var ids = distributionIds(properties, violations);

        var downloadable = stringValue(dataAddress.get(BASE_URL_DOWNLOADABLE));
        if (dataAddress.containsKey(BASE_URL_DOWNLOADABLE) && !"true".equals(downloadable) && !"false".equals(downloadable)) {
            violations.add(Violation.violation("baseUrlDownloadable must be \"true\" or \"false\"", "dataAddress.baseUrlDownloadable"));
        }
        var baseUrl = stringValue(dataAddress.get(BASE_URL));
        var noBaseUrl = baseUrl == null || baseUrl.isBlank();
        if ("false".equals(downloadable) && ids.isEmpty()) {
            violations.add(Violation.violation(noBaseUrl ? "the asset has no baseUrl and no distributions: nothing to download"
                    : "baseUrlDownloadable is false but there are no distributions: nothing to download", "dataAddress.baseUrlDownloadable"));
        }
        if ("true".equals(downloadable) && noBaseUrl) {
            violations.add(Violation.violation("baseUrlDownloadable is true but there is no baseUrl", "dataAddress.baseUrlDownloadable"));
        }

        var urls = dataAddress.containsKey(DISTRIBUTION_URLS) ? distributionUrls(dataAddress.get(DISTRIBUTION_URLS)) : Map.<String, String>of();
        if (urls == null) {
            violations.add(Violation.violation("dataAddress.distributionUrls is not a JSON object of id → http(s) URL", "dataAddress.distributionUrls"));
        } else {
            ids.stream().filter(id -> !urls.containsKey(id)).forEach(id -> violations.add(Violation.violation(
                    "distribution \"%s\" has no URL in dataAddress.distributionUrls".formatted(id), "dataAddress.distributionUrls")));
            urls.keySet().stream().filter(id -> !ids.contains(id)).forEach(id -> violations.add(Violation.violation(
                    "dataAddress.distributionUrls has \"%s\" with no matching dcat:distribution".formatted(id), "dataAddress.distributionUrls")));
        }

        return violations.isEmpty() ? ValidationResult.success() : ValidationResult.failure(violations);
    }

    private static List<String> distributionIds(JsonObject properties, List<Violation> violations) {
        var ids = new ArrayList<String>();
        var distributions = properties.getOrDefault(DISTRIBUTION, JsonValue.EMPTY_JSON_ARRAY);
        var list = distributions.getValueType() == JsonValue.ValueType.ARRAY ? distributions.asJsonArray() : List.of(distributions);
        for (int i = 0; i < list.size(); i++) {
            if (!(list.get(i) instanceof JsonObject distribution)) {
                continue;
            }
            var id = distribution.containsKey(ID) ? distribution.getString(ID) : null;
            var path = "properties.dcat:distribution[%d]".formatted(i);
            if (id == null) {
                violations.add(Violation.violation("distribution #%d has no @id".formatted(i + 1), path));
            } else if (!ID_PATTERN.matcher(id).matches()) {
                violations.add(Violation.violation("distribution id \"%s\" is invalid: allowed characters are A-Z a-z 0-9 . _ ~ : - (max 128)".formatted(id), path, id));
            } else if (ids.contains(id)) {
                violations.add(Violation.violation("distribution id \"%s\" is used twice".formatted(id), path, id));
            }
            var name = id == null ? "#" + (i + 1) : id;
            CONNECTOR_FIELDS.forEach((key, field) -> {
                if (distribution.containsKey(key)) {
                    violations.add(Violation.violation("distribution \"%s\" must not contain %s: the connector adds it".formatted(name, field), path));
                }
            });
            if (id != null) {
                ids.add(id);
            }
        }
        return ids;
    }

    // null when the value is not a JSON string holding an object of id to absolute http(s) URL
    private static Map<String, String> distributionUrls(JsonValue value) {
        var json = stringValue(value);
        if (json == null) {
            return null;
        }
        try (var reader = Json.createReader(new StringReader(json))) {
            var urls = new LinkedHashMap<String, String>();
            for (var entry : reader.readObject().entrySet()) {
                if (!(entry.getValue() instanceof JsonString url) || !isHttpUrl(url.getString())) {
                    return null;
                }
                urls.put(entry.getKey(), url.getString());
            }
            return urls;
        } catch (JsonException | IllegalStateException e) {
            return null;
        }
    }

    private static boolean isHttpUrl(String url) {
        try {
            var uri = new URI(url);
            return ("http".equals(uri.getScheme()) || "https".equals(uri.getScheme())) && uri.getHost() != null;
        } catch (URISyntaxException e) {
            return false;
        }
    }

    // expanded JSON-LD: [{"@value": "..."}]
    private static String stringValue(JsonValue value) {
        var object = firstObject(value);
        return object.get(VALUE) instanceof JsonString string ? string.getString() : null;
    }

    private static JsonObject firstObject(JsonValue value) {
        if (value instanceof JsonObject object) {
            return object;
        }
        if (value != null && value.getValueType() == JsonValue.ValueType.ARRAY && !value.asJsonArray().isEmpty()
                && value.asJsonArray().get(0) instanceof JsonObject object) {
            return object;
        }
        return JsonValue.EMPTY_JSON_OBJECT;
    }
}
