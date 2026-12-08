package pl.psnc.edc.extension.settings;

import jakarta.annotation.security.RolesAllowed;
import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.PATCH;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.ObjectNotFoundException;

import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;

/** Plain JSON, not JSON-LD: setting keys are not IRIs. */
@Path("/v5beta/participants/{participantContextId}/settings")
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
public class ParticipantSettingsController {

    private final ParticipantSettings settings;
    private final AuthorizationService authorizationService;

    public ParticipantSettingsController(ParticipantSettings settings, AuthorizationService authorizationService) {
        this.settings = settings;
        this.authorizationService = authorizationService;
    }

    @GET
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public JsonObject getSettings(@PathParam("participantContextId") String participantContextId, @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId);
        return settings.view(participantContextId);
    }

    /** Secrets stay out of the settings view; the dashboard reads one back only when its user asks to see it. */
    @GET
    @Path("/{key}/secret")
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public JsonObject getSecret(@PathParam("participantContextId") String participantContextId, @PathParam("key") String key,
                                @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId);
        return settings.revealSecret(participantContextId, key)
                .map(secret -> Json.createObjectBuilder().add("value", secret).build())
                .orElseThrow(() -> new ObjectNotFoundException(String.class, key));
    }

    @PATCH
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:write")
    public JsonObject updateSettings(@PathParam("participantContextId") String participantContextId, JsonObject changes,
                                     @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId);
        if (changes == null) {
            throw new InvalidRequestException("The body is a JSON object of settings");
        }
        return settings.update(participantContextId, changes)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
    }

    private void authorize(SecurityContext securityContext, String participantContextId) {
        authorizationService.authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
    }
}
