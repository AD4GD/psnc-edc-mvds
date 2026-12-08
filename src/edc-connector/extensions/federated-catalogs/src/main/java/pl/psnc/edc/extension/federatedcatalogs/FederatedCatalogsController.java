package pl.psnc.edc.extension.federatedcatalogs;

import jakarta.annotation.security.RolesAllowed;
import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.container.AsyncResponse;
import jakarta.ws.rs.container.Suspended;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.connector.controlplane.services.spi.catalog.CatalogService;
import org.eclipse.edc.jsonld.spi.JsonLd;
import org.eclipse.edc.participantcontext.spi.service.ParticipantContextService;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.web.spi.exception.BadGatewayException;
import org.eclipse.edc.web.spi.exception.EdcApiException;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.ObjectNotFoundException;
import pl.psnc.edc.extension.settings.ParticipantSettings;

import java.io.StringReader;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionException;
import java.util.concurrent.ConcurrentHashMap;

import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;

/**
 * Queries one of the participant's Federated Catalogs. Both kinds answer in the shape of the catalog's DSP answer:
 * one catalog with the provider catalogs nested in {@code dcat:catalog} and the total under {@link #DATASET_COUNT}.
 */
@Path("/v5beta/participants/{participantContextId}/federated-catalogs")
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
public class FederatedCatalogsController {

    static final String DSP_PROTOCOL = "dataspace-protocol-http:2025-1";
    static final String DATASET_COUNT = "https://w3id.org/psnc/catalog/v1/count";
    private static final String DCAT = "http://www.w3.org/ns/dcat#";
    private static final Duration TIMEOUT = Duration.ofSeconds(30);

    private final ParticipantSettings settings;
    private final CatalogService catalogService;
    private final ParticipantContextService participantContextService;
    private final AuthorizationService authorizationService;
    private final JsonLd jsonLd;
    private final TypeTransformerRegistry transformerRegistry;
    private final HttpClient httpClient;
    // shortcut: a catalog's DID and DSP endpoint are kept until restart; expire them if a catalog ever changes its DID
    private final Map<String, DspTarget> described = new ConcurrentHashMap<>();

    public FederatedCatalogsController(ParticipantSettings settings, CatalogService catalogService,
                                       ParticipantContextService participantContextService, AuthorizationService authorizationService,
                                       JsonLd jsonLd, TypeTransformerRegistry transformerRegistry, HttpClient httpClient) {
        this.settings = settings;
        this.catalogService = catalogService;
        this.participantContextService = participantContextService;
        this.authorizationService = authorizationService;
        this.jsonLd = jsonLd;
        this.transformerRegistry = transformerRegistry;
        this.httpClient = httpClient;
    }

    /** The body is a management API QuerySpec (JSON-LD), as in a catalog request. */
    @POST
    @Path("/{name}/request")
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public void requestCatalog(@PathParam("participantContextId") String participantContextId, @PathParam("name") String name,
                               JsonObject querySpec, @Suspended AsyncResponse response, @Context SecurityContext securityContext) {
        authorizationService.authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
        var catalog = catalogNamed(participantContextId, name);
        var answer = FederatedCatalog.DSP.equals(catalog.type())
                ? viaDsp(participantContextId, catalog, querySpec)
                : viaApiKey(participantContextId, catalog, querySpec);
        answer.whenComplete((body, failure) -> {
            if (failure != null) {
                var cause = failure instanceof CompletionException ? failure.getCause() : failure;
                response.resume(cause instanceof EdcApiException ? cause : new BadGatewayException(rootMessage(cause)));
            } else {
                response.resume(body);
            }
        });
    }

    FederatedCatalog catalogNamed(String participantContextId, String name) {
        return settings.value(participantContextId, FederatedCatalog.SETTING)
                .map(FederatedCatalog::parse)
                .orElse(List.of())
                .stream()
                .filter(catalog -> catalog.name().equals(name))
                .findFirst()
                .orElseThrow(() -> new ObjectNotFoundException(FederatedCatalog.class, name));
    }

    private CompletableFuture<String> viaDsp(String participantContextId, FederatedCatalog catalog, JsonObject querySpec) {
        var participantContext = participantContextService.getParticipantContext(participantContextId)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
        var query = toQuerySpec(querySpec);
        var target = catalog.hasId()
                ? CompletableFuture.completedFuture(new DspTarget(catalog.id(), catalog.dspAddress()))
                : describe(catalog);
        return target.thenCompose(dsp -> catalogService.requestCatalog(participantContext, dsp.id(), dsp.address(), DSP_PROTOCOL, query))
                .thenApply(result -> {
                    if (result.failed()) {
                        throw new BadGatewayException(result.getFailureDetail());
                    }
                    return new String(result.getContent(), StandardCharsets.UTF_8);
                });
    }

    // a DSP catalog given without its DID: the catalog publishes it, with its DSP endpoint, at .well-known
    CompletableFuture<DspTarget> describe(FederatedCatalog catalog) {
        var url = catalog.infoUrl();
        var known = described.get(url);
        if (known != null) {
            return CompletableFuture.completedFuture(known);
        }
        var request = HttpRequest.newBuilder(URI.create(url)).timeout(TIMEOUT).GET().build();
        return httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString()).thenApply(answer -> {
            var info = answer.statusCode() / 100 == 2 ? parseOrNull(answer.body()) : null;
            if (info == null || info.getValueType() != JsonValue.ValueType.OBJECT || info.asJsonObject().getString("participantId", "").isBlank()) {
                throw new BadGatewayException("The catalog does not publish its DID at %s (HTTP %d); set the catalog's DID in its settings"
                        .formatted(url, answer.statusCode()));
            }
            var json = info.asJsonObject();
            var target = new DspTarget(json.getString("participantId"), json.getString("dsp", catalog.dspAddress()));
            described.put(url, target);
            return target;
        });
    }

    record DspTarget(String id, String address) {
    }

    // the catalog API answers a list of provider catalogs and serves the total separately; both take the QuerySpec as is
    private CompletableFuture<String> viaApiKey(String participantContextId, FederatedCatalog catalog, JsonObject querySpec) {
        var apiKey = settings.secret(participantContextId, FederatedCatalog.apiKeySetting(catalog.name()))
                .orElseThrow(() -> new InvalidRequestException("No API key is set for catalog '%s' (setting %s)"
                        .formatted(catalog.name(), FederatedCatalog.apiKeySetting(catalog.name()))));
        var requestUrl = catalog.apiKeyRequestUrl();
        var body = querySpec == null ? "{}" : querySpec.toString();
        var catalogs = post(requestUrl, body, apiKey);
        var count = post(requestUrl + "/count", body, apiKey);
        return catalogs.thenCombine(count, (list, total) -> Json.createObjectBuilder()
                .add("@context", Json.createObjectBuilder().add("dcat", DCAT))
                .add("@type", "dcat:Catalog")
                .add("dcat:catalog", parse(list).asJsonArray())
                .add(DATASET_COUNT, parse(total).asJsonObject().getJsonNumber("count"))
                .build()
                .toString());
    }

    private CompletableFuture<String> post(String url, String body, String apiKey) {
        var request = HttpRequest.newBuilder(URI.create(url))
                .timeout(TIMEOUT)
                .header("Content-Type", MediaType.APPLICATION_JSON)
                .header("x-api-key", apiKey)
                .POST(HttpRequest.BodyPublishers.ofString(body))
                .build();
        return httpClient.sendAsync(request, HttpResponse.BodyHandlers.ofString()).thenApply(answer -> {
            if (answer.statusCode() / 100 != 2) {
                throw new BadGatewayException("The catalog answered %d at %s".formatted(answer.statusCode(), url));
            }
            return answer.body();
        });
    }

    private QuerySpec toQuerySpec(JsonObject querySpec) {
        if (querySpec == null) {
            return QuerySpec.Builder.newInstance().build();
        }
        var expanded = jsonLd.expand(querySpec).orElseThrow(failure -> new InvalidRequestException(failure.getFailureDetail()));
        return transformerRegistry.transform(expanded, QuerySpec.class).orElseThrow(InvalidRequestException::new);
    }

    private static JsonValue parse(String json) {
        try (var reader = Json.createReader(new StringReader(json))) {
            return reader.readValue();
        }
    }

    private static JsonValue parseOrNull(String json) {
        try {
            return parse(json);
        } catch (RuntimeException e) {
            return null;
        }
    }

    private static String rootMessage(Throwable failure) {
        var cause = failure;
        while (cause.getCause() != null) {
            cause = cause.getCause();
        }
        return cause.getMessage() != null ? cause.getMessage() : cause.toString();
    }
}
