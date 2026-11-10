package pl.psnc.edc.extension.textsearch;

import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import jakarta.ws.rs.container.ContainerRequestContext;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.MultivaluedMap;
import jakarta.ws.rs.core.Response;
import jakarta.ws.rs.core.SecurityContext;
import jakarta.ws.rs.ext.MessageBodyReader;
import jakarta.ws.rs.ext.MessageBodyWriter;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.validator.spi.ValidationResult;
import org.glassfish.jersey.internal.MapPropertiesDelegate;
import org.glassfish.jersey.process.Inflector;
import org.glassfish.jersey.server.ApplicationHandler;
import org.glassfish.jersey.server.ContainerRequest;
import org.glassfish.jersey.server.ResourceConfig;
import org.glassfish.jersey.server.model.Resource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.annotation.Annotation;
import java.lang.reflect.Type;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * Routes requests through Jersey beside stand-ins for the stock management API resources, which own the same path
 * prefixes ({@code /v3/contractagreements}, ...). Jersey picks the root resource with the most literal characters.
 */
class CountApiRoutingTest {

    private static final List<String> ENTITIES = List.of("assets", "policydefinitions", "contractdefinitions", "contractagreements", "transferprocesses");

    private final ManagementCounter counter = mock(ManagementCounter.class);
    private ApplicationHandler handler;

    @BeforeEach
    void setUp() {
        var transformerRegistry = mock(TypeTransformerRegistry.class);
        when(transformerRegistry.transform(any(), eq(QuerySpec.class))).thenReturn(Result.success(QuerySpec.none()));
        var validator = mock(JsonObjectValidatorRegistry.class);
        when(validator.validate(any(), any())).thenReturn(ValidationResult.success());
        var authorizationService = mock(AuthorizationService.class);
        when(authorizationService.authorize(any(), any(), any(), any())).thenReturn(ServiceResult.success());
        when(counter.count(any(), any())).thenReturn(7L);

        var config = new ResourceConfig().register(new EmptyJsonObjectReader()).register(new MapWriter());
        countResources(transformerRegistry, validator, authorizationService).forEach(config::register);
        for (var entity : ENTITIES) {
            config.registerResources(stockQuery("/v3/" + entity), stockQuery("/v5beta/participants/{participantContextId}/" + entity));
        }
        handler = new ApplicationHandler(config);
    }

    @Test
    void everyCountPathReachesItsCountResource() {
        for (var entity : ENTITIES) {
            assertThat(post("/v3/" + entity + "/request/count")).as("v3 %s count", entity).isEqualTo(200);
            assertThat(post("/v5beta/participants/ctx/" + entity + "/request/count")).as("v5beta %s count", entity).isEqualTo(200);
        }
        ENTITIES.forEach(entity -> verify(counter, org.mockito.Mockito.times(2)).count(eq(entity), any()));
    }

    @Test
    void theStockQueriesKeepTheirRoutes() {
        for (var entity : ENTITIES) {
            assertThat(post("/v3/" + entity + "/request")).as("v3 %s query", entity).isEqualTo(299);
            assertThat(post("/v5beta/participants/ctx/" + entity + "/request")).as("v5beta %s query", entity).isEqualTo(299);
        }
    }

    private List<Object> countResources(TypeTransformerRegistry transformerRegistry, JsonObjectValidatorRegistry validator,
                                        AuthorizationService authorizationService) {
        var requests = new CountRequests(counter, transformerRegistry, validator);
        var resources = new java.util.ArrayList<Object>(CountApiV3Controller.resources(requests));
        resources.addAll(CountApiV5Controller.resources(requests, authorizationService));
        return resources;
    }

    // a stock ".../request" query endpoint, answering a status no count resource uses; an anonymous class, because
    // Jersey reads a lambda's erased input type as an entity to deserialize
    private static Resource stockQuery(String path) {
        var resource = Resource.builder(path);
        resource.addChildResource("request").addMethod("POST").consumes(MediaType.APPLICATION_JSON)
                .handledBy(new Inflector<ContainerRequestContext, Response>() {
                    @Override
                    public Response apply(ContainerRequestContext context) {
                        return Response.status(299).build();
                    }
                });
        return resource.build();
    }

    private int post(String path) {
        var request = new ContainerRequest(URI.create("http://localhost/"), URI.create("http://localhost" + path), "POST",
                mock(SecurityContext.class), new MapPropertiesDelegate(), null);
        request.header("Content-Type", MediaType.APPLICATION_JSON);
        request.setEntityStream(new ByteArrayInputStream("{}".getBytes(StandardCharsets.UTF_8)));
        try {
            return handler.apply(request).get().getStatus();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    private static class EmptyJsonObjectReader implements MessageBodyReader<JsonObject> {
        @Override
        public boolean isReadable(Class<?> type, Type genericType, Annotation[] annotations, MediaType mediaType) {
            return type == JsonObject.class;
        }

        @Override
        public JsonObject readFrom(Class<JsonObject> type, Type genericType, Annotation[] annotations, MediaType mediaType,
                                   MultivaluedMap<String, String> httpHeaders, InputStream entityStream) {
            return JsonValue.EMPTY_JSON_OBJECT;
        }
    }

    @SuppressWarnings("rawtypes")
    private static class MapWriter implements MessageBodyWriter<Map> {
        @Override
        public boolean isWriteable(Class<?> type, Type genericType, Annotation[] annotations, MediaType mediaType) {
            return Map.class.isAssignableFrom(type);
        }

        @Override
        public void writeTo(Map map, Class<?> type, Type genericType, Annotation[] annotations, MediaType mediaType,
                            MultivaluedMap<String, Object> httpHeaders, OutputStream entityStream) throws java.io.IOException {
            entityStream.write(String.valueOf(map).getBytes(StandardCharsets.UTF_8));
        }
    }
}
