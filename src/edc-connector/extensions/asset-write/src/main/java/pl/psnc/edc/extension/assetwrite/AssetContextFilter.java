package pl.psnc.edc.extension.assetwrite;

import jakarta.json.Json;
import jakarta.json.JsonException;
import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import jakarta.json.JsonString;
import jakarta.json.JsonValue;
import jakarta.ws.rs.container.ContainerRequestContext;
import jakarta.ws.rs.container.ContainerRequestFilter;
import jakarta.ws.rs.core.HttpHeaders;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

import static java.nio.charset.StandardCharsets.UTF_8;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.CONTEXT;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.ID;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

/**
 * Prepares asset, contract definition and policy definition writes (v3 and v5beta) before the stock reader, which
 * validates the v5beta schema and expands the JSON-LD: adds the {@link DefaultAssetContext} to assets and drops
 * the {@code @id} of a create, so that the connector generates it. In an asset, policy definition or contract
 * definition query it expands compact keys ({@code dct:title}) in the filter operands and the sort field, which the
 * stock query takes as plain strings, and makes {@code like} case-insensitive.
 */
class AssetContextFilter implements ContainerRequestFilter {

    private final DefaultAssetContext defaultContext;

    AssetContextFilter(DefaultAssetContext defaultContext) {
        this.defaultContext = defaultContext;
    }

    private static final Set<String> GENERATED_ID_RESOURCES = Set.of("assets", "contractdefinitions", "policydefinitions");

    private static String resource(String path) {
        var trimmed = path.replaceAll("/+$", "");
        return trimmed.substring(trimmed.lastIndexOf('/') + 1);
    }

    static boolean isAssetWrite(String method, String path) {
        return ("POST".equals(method) || "PUT".equals(method)) && "assets".equals(resource(path));
    }

    private static final Pattern QUERY_PATH = Pattern.compile("(^|/)(assets|policydefinitions|contractdefinitions)/request(/count)?/*$");

    static boolean isQuery(String method, String path) {
        return "POST".equals(method) && QUERY_PATH.matcher(path).find();
    }

    // policies and contract definitions keep their name in privateProperties, not in the properties
    private static boolean hasPrivateName(String path) {
        return !path.contains("assets/");
    }

    // prefix:term, but not a URL (http://...) or a quoted/dotted path
    private static final Pattern COMPACT_KEY = Pattern.compile("^([A-Za-z][A-Za-z0-9_-]*):([^/'.].*)$");

    private Map<String, String> queryPrefixes(JsonObject query) {
        var prefixes = new HashMap<String, String>();
        var contexts = new ArrayList<JsonValue>();
        contexts.add(defaultContext.prefixes());
        var own = query.get(CONTEXT);
        if (own instanceof JsonArray array) {
            contexts.addAll(array);
        } else if (own != null) {
            contexts.add(own);
        }
        // the client's definitions come last and win; v5beta allows only strings in @context, so there they are the defaults
        contexts.stream().filter(JsonObject.class::isInstance).map(JsonValue::asJsonObject)
                .forEach(context -> context.forEach((key, value) -> {
                    if (!key.startsWith("@") && value instanceof JsonString iri) {
                        prefixes.put(key, iri.getString());
                    }
                }));
        return prefixes;
    }

    // privateProperties.name, privateProperties.edc:name
    private static final Pattern PRIVATE_KEY = Pattern.compile("^privateProperties\\.(?:([A-Za-z][A-Za-z0-9_-]*):)?([A-Za-z][A-Za-z0-9_-]*)$");

    private static JsonValue expandKey(JsonValue value, Map<String, String> prefixes, boolean privateName) {
        if (!(value instanceof JsonString string)) {
            return value;
        }
        var key = string.getString();
        if (privateName) {
            // name and edc:name stand for the private name; the stock query takes a bare name as a missing column and fails with a 500
            var matcher = PRIVATE_KEY.matcher("name".equals(key) || "edc:name".equals(key) ? "privateProperties." + key : key);
            if (matcher.matches() && prefixes.containsKey(matcher.group(1) == null ? "edc" : matcher.group(1))) {
                var iri = prefixes.get(matcher.group(1) == null ? "edc" : matcher.group(1)) + matcher.group(2);
                return Json.createValue("privateProperties.'" + iri + "'");
            }
        }
        var matcher = COMPACT_KEY.matcher(key);
        if (matcher.matches() && prefixes.containsKey(matcher.group(1))) {
            return Json.createValue(prefixes.get(matcher.group(1)) + matcher.group(2));
        }
        return value;
    }

    JsonObject expandQueryKeys(JsonObject query, boolean privateName) {
        var prefixes = queryPrefixes(query);
        var expanded = Json.createObjectBuilder(query);
        if (query.containsKey("sortField")) {
            expanded.add("sortField", expandKey(query.get("sortField"), prefixes, privateName));
        }
        if (query.get("filterExpression") instanceof JsonArray criteria) {
            var rewritten = Json.createArrayBuilder();
            for (var criterion : criteria) {
                if (!(criterion instanceof JsonObject object)) {
                    rewritten.add(criterion);
                    continue;
                }
                var rewrittenCriterion = Json.createObjectBuilder(object);
                if (object.containsKey("operandLeft")) {
                    rewrittenCriterion.add("operandLeft", expandKey(object.get("operandLeft"), prefixes, privateName));
                }
                // the stock like is case-sensitive; ilike is the stock case-insensitive one
                if (object.get("operator") instanceof JsonString operator && "like".equalsIgnoreCase(operator.getString())) {
                    rewrittenCriterion.add("operator", "ilike");
                }
                rewritten.add(rewrittenCriterion);
            }
            expanded.add("filterExpression", rewritten);
        }
        return expanded.build();
    }

    static boolean isCreateWithGeneratedId(String method, String path) {
        return "POST".equals(method) && GENERATED_ID_RESOURCES.contains(resource(path));
    }

    /** Plain EDC tooling reads {@code name}, DCAT consumers {@code dct:title}: whichever the client sent fills the other. */
    static JsonObject mirrorTitle(JsonObject asset) {
        if (!(asset.get("properties") instanceof JsonObject properties)) {
            return asset;
        }
        var from = properties.containsKey("name") ? "name" : "dct:title";
        var to = "name".equals(from) ? "dct:title" : "name";
        if (!properties.containsKey(from) || properties.containsKey(to)) {
            return asset;
        }
        var mirrored = Json.createObjectBuilder(properties).add(to, properties.get(from)).build();
        return Json.createObjectBuilder(asset).add("properties", mirrored).build();
    }

    /** An asset without a baseUrl has nothing to download from it; a client that sends the flag itself keeps its value. */
    static JsonObject fillBaseUrlDownloadable(JsonObject asset) {
        if (!(asset.get("dataAddress") instanceof JsonObject address)
                || dataAddressField(address, "baseUrlDownloadable") != null
                || !isBlank(dataAddressField(address, "baseUrl"))) {
            return asset;
        }
        return Json.createObjectBuilder(asset)
                .add("dataAddress", Json.createObjectBuilder(address).add("baseUrlDownloadable", "false")).build();
    }

    // a client may write the key bare, with the edc prefix or as the full IRI
    private static JsonValue dataAddressField(JsonObject address, String name) {
        return address.keySet().stream().filter(key -> key.equals(name) || key.equals("edc:" + name) || key.equals(EDC_NAMESPACE + name))
                .findFirst().map(address::get).orElse(null);
    }

    private static boolean isBlank(JsonValue value) {
        return value == null || value instanceof JsonString string && string.getString().isBlank();
    }

    JsonObject prepare(String method, String path, JsonObject body) {
        var prepared = isAssetWrite(method, path) ? fillBaseUrlDownloadable(mirrorTitle(defaultContext.apply(body)))
                : isQuery(method, path) ? expandQueryKeys(body, hasPrivateName(path)) : body;
        return isCreateWithGeneratedId(method, path) && prepared.containsKey(ID)
                ? Json.createObjectBuilder(prepared).remove(ID).build()
                : prepared;
    }

    @Override
    public void filter(ContainerRequestContext request) throws IOException {
        var method = request.getMethod();
        var path = request.getUriInfo().getPath();
        if (!(isAssetWrite(method, path) || isCreateWithGeneratedId(method, path) || isQuery(method, path)) || !request.hasEntity()) {
            return;
        }
        var body = request.getEntityStream().readAllBytes();
        byte[] prepared;
        try (var reader = Json.createReader(new ByteArrayInputStream(body))) {
            prepared = prepare(method, path, reader.readObject()).toString().getBytes(UTF_8);
        } catch (JsonException | IllegalStateException e) {
            // not a JSON object: the stock reader reports it
            prepared = body;
        }
        request.getHeaders().remove(HttpHeaders.CONTENT_LENGTH);
        request.setEntityStream(new ByteArrayInputStream(prepared));
    }
}
