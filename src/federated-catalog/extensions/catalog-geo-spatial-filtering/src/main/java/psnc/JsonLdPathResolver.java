package psnc;

import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

import static java.lang.String.format;

/**
 * Translates compact paths into dataset properties (e.g. {@code dct:spatial}) into SQL/JSON path
 * expressions over a dataset as the Federated Catalog stores it: properties under full-IRI keys, with nested
 * values as expanded JSON-LD, where each value is an array of {@code @value}/{@code @id} nodes.
 * <pre>
 * dct:spatial → lax $.properties."http://purl.org/dc/terms/spatial"
 * </pre>
 * The paths run in lax mode, so every array along the way is searched element by element. Unprefixed segments
 * use the EDC namespace, {@code @}-keywords and numeric indices are kept verbatim.
 */
public class JsonLdPathResolver {

    public static final String EDC_NAMESPACE = "https://w3id.org/edc/v0.0.1/ns/";

    private static final Pattern ARRAY_INDEX = Pattern.compile("\\d+");

    private static final Map<String, String> DEFAULT_NAMESPACES = Map.ofEntries(
            Map.entry("", EDC_NAMESPACE),
            Map.entry("edc", EDC_NAMESPACE),
            Map.entry("dct", "http://purl.org/dc/terms/"),
            Map.entry("dcterms", "http://purl.org/dc/terms/"),
            Map.entry("dcat", "http://www.w3.org/ns/dcat#"),
            Map.entry("foaf", "http://xmlns.com/foaf/0.1/"),
            Map.entry("gsp", "http://www.opengis.net/ont/geosparql#"),
            Map.entry("geosparql", "http://www.opengis.net/ont/geosparql#"),
            Map.entry("locn", "http://www.w3.org/ns/locn#"),
            Map.entry("skos", "http://www.w3.org/2004/02/skos/core#"),
            Map.entry("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#")
    );

    private final Map<String, String> namespaces;

    /**
     * @param namespaceOverrides prefix → IRI entries merged over the built-in namespaces.
     */
    public JsonLdPathResolver(Map<String, String> namespaceOverrides) {
        var merged = new HashMap<>(DEFAULT_NAMESPACES);
        merged.putAll(namespaceOverrides);
        this.namespaces = merged;
    }

    public String resolve(String compactPath) {
        if (compactPath == null || compactPath.isBlank()) {
            throw new IllegalArgumentException("The metadata path must not be blank");
        }
        var path = new StringBuilder("lax $.properties");
        for (var segment : compactPath.trim().split("\\.", -1)) {
            var part = segment.trim();
            if (part.isEmpty()) {
                throw new IllegalArgumentException(format("Invalid metadata path '%s': empty segment", compactPath));
            }
            if (ARRAY_INDEX.matcher(part).matches()) {
                path.append('[').append(part).append(']');
            } else {
                path.append('.').append(quote(part.startsWith("@") ? part : expand(part)));
            }
        }
        return path.toString();
    }

    /** A property key as the catalog stores it: prefix:term or a bare term in the EDC namespace, a full IRI as it is. */
    public String expandKey(String key) {
        if (key == null || key.isBlank()) {
            throw new IllegalArgumentException("The property key must not be blank");
        }
        var trimmed = key.trim();
        return trimmed.contains("://") ? trimmed : expand(trimmed);
    }

    private String expand(String segment) {
        var separator = segment.indexOf(':');
        var prefix = separator < 0 ? "" : segment.substring(0, separator);
        var namespace = namespaces.get(prefix);
        if (namespace == null) {
            throw new IllegalArgumentException(format(
                    "Unknown namespace prefix '%s'. Register it via the '%s' setting.",
                    prefix, GeoSpatialFilteringExtension.NAMESPACES_SETTING));
        }
        return namespace + segment.substring(separator + 1);
    }

    private static String quote(String key) {
        return "\"" + key.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
}
