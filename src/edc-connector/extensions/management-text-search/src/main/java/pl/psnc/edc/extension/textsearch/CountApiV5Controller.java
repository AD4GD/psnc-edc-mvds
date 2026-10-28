package pl.psnc.edc.extension.textsearch;

import jakarta.annotation.security.RolesAllowed;
import jakarta.json.JsonObject;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;

import java.util.Map;

import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;

/**
 * Totals of the v5beta asset, policy definition and contract definition queries of a participant context, authorized
 * and scoped like the queries themselves.
 */
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
@Path("/v5beta/participants/{participantContextId}/{entity: " + ManagementCounter.ENTITIES + "}/request/count")
public class CountApiV5Controller extends BaseCountApiController {

    private final AuthorizationService authorizationService;

    public CountApiV5Controller(ManagementCounter counter, TypeTransformerRegistry transformerRegistry, JsonObjectValidatorRegistry validator,
                                AuthorizationService authorizationService) {
        super(counter, transformerRegistry, validator);
        this.authorizationService = authorizationService;
    }

    @POST
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public Map<String, Long> countV5(@PathParam("participantContextId") String participantContextId, @PathParam("entity") String entity,
                                     JsonObject querySpecJson, @Context SecurityContext securityContext) {
        authorizationService.authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
        return count(entity, querySpecJson, new Criterion("participantContextId", "=", participantContextId));
    }
}
