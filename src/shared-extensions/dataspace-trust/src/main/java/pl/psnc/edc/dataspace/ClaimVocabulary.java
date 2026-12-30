package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.MissingNode;
import org.eclipse.edc.spi.result.Result;

import java.net.URI;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Function;
import java.util.stream.Stream;

import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * The claims policies can name: for every credential type somebody is trusted to issue, what its JSON Schema says the
 * credential subject holds. A nested claim's path joins the names with dots, through lists too.
 */
class ClaimVocabulary {

    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final Duration SCHEMA_VALIDITY = Duration.ofHours(1);
    private static final Duration FAILURE_VALIDITY = Duration.ofMinutes(1);
    private static final int MAX_DEPTH = 8;
    private static final String NAME = "[A-Za-z0-9_-]+";

    private final DataspaceTrust trust;
    private final Set<String> requestedTypes;
    private final Function<String, Result<String>> read;
    private final Clock clock;
    private final Map<String, Cached> schemas = new ConcurrentHashMap<>();

    /** @param requestedTypes the types this runtime asks everyone for */
    ClaimVocabulary(DataspaceTrust trust, Set<String> requestedTypes, Function<String, Result<String>> read, Clock clock) {
        this.trust = trust;
        this.requestedTypes = requestedTypes;
        this.read = read;
        this.clock = clock;
    }

    List<CredentialClaims> credentials() {
        var issuers = new TreeMap<String, Set<String>>();
        var schemaUrls = new LinkedHashMap<String, String>();
        trust.trustedIssuers().forEach(issuer -> issuer.supportedTypes().stream().filter(type -> !type.equals(WILDCARD))
                .forEach(type -> issuers.computeIfAbsent(type, t -> new LinkedHashSet<>()).add(issuer.id())));
        // the signed list names no schemas
        Stream.concat(trust.runtime().stream(), Stream.of(trust.configuration())).flatMap(description -> description.trustedIssuers().stream())
                .forEach(issuer -> issuer.schemaUrls().forEach(schemaUrls::putIfAbsent));
        return issuers.entrySet().stream().map(entry -> describe(entry.getKey(), List.copyOf(entry.getValue()), schemaUrls.get(entry.getKey()))).toList();
    }

    private CredentialClaims describe(String type, List<String> issuers, String schemaUrl) {
        var requested = requestedTypes.contains(type);
        if (schemaUrl == null) {
            return new CredentialClaims(type, issuers, requested, null, List.of(), "The trusted issuer list names no schema for this type");
        }
        var schema = schema(schemaUrl);
        if (schema.failed()) {
            return new CredentialClaims(type, issuers, requested, schemaUrl, List.of(), "Could not read the schema: " + schema.getFailureDetail());
        }
        var claims = new LinkedHashMap<String, Claim>();
        var subject = schema.getContent().at("/properties/credentialSubject");
        // a schema may describe the whole credential, as iSHARE's do, or its subject only
        collect(new Location(schemaUrl, subject.isMissingNode() ? schema.getContent() : subject), "", false, new HashSet<>(), claims);
        claims.remove("id"); // the participant's DID, for which policies have the participant constraint
        return new CredentialClaims(type, issuers, requested, schemaUrl, List.copyOf(claims.values()), null);
    }

    private void collect(Location at, String path, boolean list, Set<String> followed, Map<String, Claim> claims) {
        var schema = at.node();
        var ref = schema.path("$ref").asText(null);
        if (ref != null) {
            var chain = new HashSet<>(followed);
            if (chain.add(URI.create(at.document()).resolve(ref).toString())) { // a schema inside itself is described once
                collect(follow(at.document(), ref), path, list, chain, claims);
            }
        }
        for (var keyword : List.of("allOf", "anyOf", "oneOf")) {
            schema.path(keyword).forEach(branch -> collect(new Location(at.document(), branch), path, list, followed, claims));
        }
        if (depth(path) < MAX_DEPTH) {
            schema.path("properties").fields().forEachRemaining(property -> {
                if (property.getKey().matches(NAME)) {
                    collect(new Location(at.document(), property.getValue()), path.isEmpty() ? property.getKey() : path + "." + property.getKey(), list, followed, claims);
                }
            });
        }
        if (schema.path("items").isObject()) {
            collect(new Location(at.document(), schema.path("items")), path, true, followed, claims);
        }
        var type = schema.path("type").asText("");
        var values = values(schema);
        if (!path.isEmpty() && (List.of("string", "boolean", "number", "integer").contains(type) || !values.isEmpty())) {
            claims.merge(path, new Claim(path, type.isEmpty() ? "string" : type, list, values, schema.path("description").asText(null)), Claim::or);
        }
    }

    private static List<String> values(JsonNode schema) {
        var values = new ArrayList<String>();
        schema.path("enum").forEach(value -> values.add(value.asText()));
        if (schema.has("const")) {
            values.add(schema.path("const").asText());
        }
        if (schema.path("type").asText().equals("boolean")) {
            values.addAll(List.of("true", "false"));
        }
        return values;
    }

    /** Schemas may refer to each other on the same server; anywhere else is not followed. */
    private Location follow(String document, String ref) {
        var target = URI.create(document).resolve(ref);
        var pointer = target.getFragment() == null ? "" : target.getFragment();
        var url = target.toString().split("#", 2)[0];
        if (!Location.server(url).equals(Location.server(document)) || !(pointer.isEmpty() || pointer.startsWith("/"))) {
            return new Location(document, MissingNode.getInstance());
        }
        var schema = schema(url);
        return new Location(url, schema.failed() ? MissingNode.getInstance() : schema.getContent().at(pointer));
    }

    private Result<JsonNode> schema(String url) {
        var cached = schemas.get(url);
        if (cached == null || clock.instant().isAfter(cached.validUntil())) {
            var schema = read.apply(url).compose(ClaimVocabulary::parse);
            cached = new Cached(schema, clock.instant().plus(schema.succeeded() ? SCHEMA_VALIDITY : FAILURE_VALIDITY));
            schemas.put(url, cached);
        }
        return cached.schema();
    }

    private static Result<JsonNode> parse(String json) {
        try {
            var schema = MAPPER.readTree(json);
            return schema.isObject() ? Result.success(schema) : Result.failure("not a JSON Schema");
        } catch (JsonProcessingException e) {
            return Result.failure("not a JSON Schema");
        }
    }

    private static int depth(String path) {
        return path.isEmpty() ? 0 : path.split("\\.").length;
    }

    /**
     * @param requested everyone is asked for this credential; an access policy on any other one hides its offer
     * @param problem   why {@code claims} are not known, null when they are
     */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    record CredentialClaims(String type, List<String> issuers, boolean requested, String schemaUrl, List<Claim> claims, String problem) {
    }

    /** {@code values}, when not empty, are the only ones the schema allows; {@code list} claims may have several. */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    record Claim(String path, String type, boolean list, List<String> values, String description) {

        // the same claim in several branches: any of them may hold, so a branch without an enum lifts the other's
        private Claim or(Claim other) {
            var all = values.isEmpty() || other.values.isEmpty() ? List.<String>of() : Stream.concat(values.stream(), other.values.stream()).distinct().toList();
            return new Claim(path, type, list || other.list, all, description != null ? description : other.description);
        }
    }

    private record Location(String document, JsonNode node) {

        static String server(String url) {
            var uri = URI.create(url);
            return uri.getScheme() + "://" + uri.getAuthority();
        }
    }

    private record Cached(Result<JsonNode> schema, Instant validUntil) {
    }
}
