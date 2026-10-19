package com.psnc.mvds.ishare.extension;

import com.psnc.mvds.ishare.service.IShareCapabilitiesService;
import com.psnc.mvds.ishare.service.IShareIdentityRegistry;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.ExampleObject;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.responses.ApiResponses;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.HttpHeaders;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.Response;
import jakarta.ws.rs.core.UriInfo;
import org.eclipse.edc.spi.result.Result;

import java.util.HashMap;
import java.util.Map;

/**
 * REST API exposing the iSHARE {@code /capabilities} endpoint.
 *
 * <p>Returns a JSON object {@code {"capabilities_token": "<signed JWT>"}} as required by the
 * iSHARE Satellite capabilities specification
 * (https://dev.ishare.eu/version-2.0.1/ishare-satellite-role/capabilities).
 *
 * <p>Two routes: the context root serves the default participant context, and
 * {@code /{contextId}} serves one virtual tenant. Each party registers its own route as its
 * {@code capability_url} in the Participant Registry. An unknown context is a 404 rather than a
 * fallback to the default party — silently answering for a different identity is what peers then
 * cache as this party's DID.
 *
 * <p>Feature URLs in the token are built against the public base URL resolved from the incoming
 * request (no dedicated hostname setting): {@code X-Forwarded-Proto}/{@code X-Forwarded-Host} when
 * present (reverse-proxy), otherwise the request's own scheme/host.
 *
 * <p>Registered on its own web context ("capabilities"), so the full URL equals the configured
 * {@code web.http.capabilities.path}. The class {@code @Path} is therefore the context root.
 */
@Path("/")
@Produces(MediaType.APPLICATION_JSON)
@Consumes(MediaType.APPLICATION_JSON)
@Tag(name = "iShare Capabilities",
     description = "iSHARE capabilities endpoint returning a signed capabilities_token")
public class IShareCapabilitiesApiController {

    private final IShareCapabilitiesService capabilitiesService;
    private final IShareIdentityRegistry identityRegistry;

    public IShareCapabilitiesApiController(IShareCapabilitiesService capabilitiesService,
                                           IShareIdentityRegistry identityRegistry) {
        this.capabilitiesService = capabilitiesService;
        this.identityRegistry = identityRegistry;
    }

    @GET
    @Operation(
        summary = "Get iSHARE capabilities of the default participant context",
        description = "Returns the signed iSHARE capabilities token describing the public capabilities of this connector."
    )
    @ApiResponses({
        @ApiResponse(
            responseCode = "200",
            description = "Successfully generated capabilities token",
            content = @Content(
                mediaType = MediaType.APPLICATION_JSON,
                examples = @ExampleObject(value = "{\"capabilities_token\":\"eyJ4NWMiO...\"}")
            )
        ),
        @ApiResponse(responseCode = "500", description = "Failed to generate capabilities token")
    })
    public Response getCapabilities(@Context UriInfo uriInfo, @Context HttpHeaders headers) {
        return respond(identityRegistry.defaultContextId(), uriInfo, headers);
    }

    @GET
    @Path("/{contextId}")
    @Operation(
        summary = "Get iSHARE capabilities of one participant context",
        description = "Returns the signed capabilities token of the given participant context. On a virtual "
                + "connector each hosted party has its own context, party id and signing certificate."
    )
    @ApiResponses({
        @ApiResponse(
            responseCode = "200",
            description = "Successfully generated capabilities token",
            content = @Content(
                mediaType = MediaType.APPLICATION_JSON,
                examples = @ExampleObject(value = "{\"capabilities_token\":\"eyJ4NWMiO...\"}")
            )
        ),
        @ApiResponse(responseCode = "404", description = "No iSHARE identity configured for this participant context"),
        @ApiResponse(responseCode = "500", description = "Failed to generate capabilities token")
    })
    public Response getContextCapabilities(@PathParam("contextId") String contextId,
                                           @Context UriInfo uriInfo,
                                           @Context HttpHeaders headers) {
        var isDefault = contextId != null && contextId.equals(identityRegistry.defaultContextId());
        if (!isDefault && !identityRegistry.hasOwnIdentity(contextId)) {
            return error(Response.Status.NOT_FOUND,
                    "No iShare identity configured for participant context '" + contextId + "'");
        }
        return respond(contextId, uriInfo, headers);
    }

    private Response respond(String contextId, UriInfo uriInfo, HttpHeaders headers) {
        var identity = identityRegistry.identity(contextId);
        var tokenService = identityRegistry.tokenService(contextId);
        if (identity == null || tokenService == null) {
            return error(Response.Status.NOT_FOUND, "iShare is not configured on this runtime");
        }

        Result<String> result = capabilitiesService.generateCapabilitiesToken(
                resolveBaseUrl(uriInfo, headers), identity, tokenService);
        if (result.failed()) {
            return error(Response.Status.INTERNAL_SERVER_ERROR, result.getFailureDetail());
        }

        Map<String, Object> response = new HashMap<>();
        response.put("capabilities_token", result.getContent());
        return Response.ok(response).build();
    }

    private static Response error(Response.Status status, String detail) {
        Map<String, Object> error = new HashMap<>();
        error.put("success", false);
        error.put("error", detail);
        return Response.status(status).entity(error).build();
    }

    /**
     * Resolve the public base URL ({@code scheme://authority}) for the advertised feature URLs.
     * Honours {@code X-Forwarded-Proto}/{@code X-Forwarded-Host} (reverse-proxy), falling back to
     * the request's own scheme and authority.
     */
    private static String resolveBaseUrl(UriInfo uriInfo, HttpHeaders headers) {
        String scheme = firstToken(headers.getHeaderString("X-Forwarded-Proto"));
        if (scheme == null) {
            scheme = uriInfo.getBaseUri().getScheme();
        }
        String authority = firstToken(headers.getHeaderString("X-Forwarded-Host"));
        if (authority == null) {
            authority = uriInfo.getBaseUri().getAuthority();
        }
        return scheme + "://" + authority;
    }

    /** Returns the first, trimmed value of a possibly comma-separated header, or null if blank. */
    private static String firstToken(String headerValue) {
        if (headerValue == null || headerValue.isBlank()) {
            return null;
        }
        return headerValue.split(",")[0].trim();
    }
}
