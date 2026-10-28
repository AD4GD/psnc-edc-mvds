package psnc;

import jakarta.json.JsonObject;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;

import java.util.Map;

/**
 * Total of a catalog query, for paging: takes the body of {@code POST /v4/catalogs/request} and answers
 * {@code {"count": n}}.
 */
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
@Path("/v4/catalogs/request/count")
public class CatalogCountApiController {

    private final CatalogCounter counter;
    private final TypeTransformerRegistry transformerRegistry;

    public CatalogCountApiController(CatalogCounter counter, TypeTransformerRegistry transformerRegistry) {
        this.counter = counter;
        this.transformerRegistry = transformerRegistry;
    }

    @POST
    public Map<String, Long> countCatalogs(JsonObject querySpecJson) {
        var querySpec = querySpecJson == null
                ? QuerySpec.none()
                : transformerRegistry.transform(querySpecJson, QuerySpec.class).orElseThrow(InvalidRequestException::new);
        try {
            return Map.of("count", counter.count(querySpec));
        } catch (IllegalArgumentException e) {
            throw new InvalidRequestException(e.getMessage());
        }
    }
}
