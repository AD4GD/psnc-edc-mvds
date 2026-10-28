package pl.psnc.edc.extension.textsearch;

import jakarta.json.JsonObject;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;

import java.util.Map;

/** Totals of the v3 asset, policy definition and contract definition queries. */
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
@Path("/v3/{entity: " + ManagementCounter.ENTITIES + "}/request/count")
public class CountApiV3Controller extends BaseCountApiController {

    public CountApiV3Controller(ManagementCounter counter, TypeTransformerRegistry transformerRegistry, JsonObjectValidatorRegistry validator) {
        super(counter, transformerRegistry, validator);
    }

    @POST
    public Map<String, Long> countV3(@PathParam("entity") String entity, JsonObject querySpecJson) {
        return count(entity, querySpecJson);
    }
}
