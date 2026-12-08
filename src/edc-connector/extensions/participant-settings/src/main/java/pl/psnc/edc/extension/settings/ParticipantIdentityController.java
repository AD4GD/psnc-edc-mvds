package pl.psnc.edc.extension.settings;

import jakarta.annotation.security.RolesAllowed;
import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.web.spi.exception.ObjectNotFoundException;

import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;

/** The participant's own DID: EDC's participant context API is closed to the participant role. */
@Path("/v5beta/participants/{participantContextId}/identity")
@Produces(MediaType.APPLICATION_JSON)
public class ParticipantIdentityController {

    // the resolver takes a protocol, but a participant context has one identity for all of them
    private static final String PROTOCOL = "dataspace-protocol-http:2025-1";

    private final ParticipantIdentityResolver identityResolver;
    private final AuthorizationService authorizationService;

    public ParticipantIdentityController(ParticipantIdentityResolver identityResolver, AuthorizationService authorizationService) {
        this.identityResolver = identityResolver;
        this.authorizationService = authorizationService;
    }

    @GET
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public JsonObject getIdentity(@PathParam("participantContextId") String participantContextId, @Context SecurityContext securityContext) {
        authorizationService.authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
        var participantId = identityResolver.getParticipantId(participantContextId, PROTOCOL);
        if (participantId == null) {
            throw new ObjectNotFoundException(ParticipantContext.class, participantContextId);
        }
        return Json.createObjectBuilder().add("participantId", participantId).build();
    }
}
