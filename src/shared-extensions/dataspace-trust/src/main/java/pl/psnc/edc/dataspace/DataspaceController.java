package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.annotation.security.RolesAllowed;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.DELETE;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.PUT;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.HttpHeaders;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.NotAuthorizedException;

import java.util.List;
import java.util.Map;
import java.util.function.Predicate;

/**
 * The runtime's data space, the same for all its participants, so only the runtime's admin changes it. Plain JSON, not
 * JSON-LD. The annotations are enforced in the connector only: the catalog has no role filter and lets any user of the
 * data space's realm through, so {@link #requireAdmin} checks again.
 */
@Path("/v5beta/dataspace")
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
public class DataspaceController {

    private static final List<String> ADMIN_ROLES = List.of("admin", "provisioner");

    private final DataspaceTrust trust;
    private final PublishedDocumentClient client;
    private final SourceCheck sourceCheck;
    private final ClaimVocabulary vocabulary;
    private final Predicate<Map<String, List<String>>> hasApiKey;
    private final Monitor monitor;

    DataspaceController(DataspaceTrust trust, PublishedDocumentClient client, SourceCheck sourceCheck, ClaimVocabulary vocabulary,
                        Predicate<Map<String, List<String>>> hasApiKey, Monitor monitor) {
        this.trust = trust;
        this.client = client;
        this.sourceCheck = sourceCheck;
        this.vocabulary = vocabulary;
        this.hasApiKey = hasApiKey;
        this.monitor = monitor;
    }

    @GET
    @RolesAllowed({"admin", "provisioner", "participant"})
    @RequiredScope("management-api:read")
    public DataspaceView get() {
        var runtime = trust.runtime().orElse(null);
        return new DataspaceView(trust.configuration(), runtime, runtime == null ? null : sourceCheck.outcomeFor(runtime));
    }

    /** What policies can say about the credentials this runtime trusts. */
    @GET
    @Path("/claims")
    @RolesAllowed({"admin", "provisioner", "participant"})
    @RequiredScope("management-api:read")
    public List<ClaimVocabulary.CredentialClaims> claims() {
        return vocabulary.credentials();
    }

    @PUT
    @RolesAllowed({"admin", "provisioner"})
    @RequiredScope("management-api:write")
    public DataspaceView update(JsonNode body, @Context SecurityContext securityContext, @Context HttpHeaders headers) {
        requireAdmin(securityContext, headers);
        var description = valid(DataspaceDescription.parse(String.valueOf(body)));
        trust.update(description);
        monitor.info("Data space description changed: " + description.toJson());
        return get();
    }

    @DELETE
    @RolesAllowed({"admin", "provisioner"})
    @RequiredScope("management-api:write")
    public DataspaceView reset(@Context SecurityContext securityContext, @Context HttpHeaders headers) {
        requireAdmin(securityContext, headers);
        trust.reset();
        monitor.info("Data space description removed, the configuration applies");
        return get();
    }

    /** Returns what a URL publishes, for the admin to compare and then PUT; changes nothing. */
    @POST
    @Path("/fetch")
    @RolesAllowed({"admin", "provisioner"})
    @RequiredScope("management-api:write")
    public DataspaceDescription fetch(JsonNode body, @Context SecurityContext securityContext, @Context HttpHeaders headers) {
        requireAdmin(securityContext, headers);
        return valid(client.fetch(body == null ? null : body.path("url").asText(null)));
    }

    private void requireAdmin(SecurityContext securityContext, HttpHeaders headers) {
        var hasRole = securityContext.getUserPrincipal() != null && ADMIN_ROLES.stream().anyMatch(securityContext::isUserInRole);
        if (!hasRole && !hasApiKey.test(headers.getRequestHeaders())) {
            throw new NotAuthorizedException("Only the runtime's admin can change its data space");
        }
    }

    private static DataspaceDescription valid(Result<DataspaceDescription> description) {
        return description.orElseThrow(failure -> new InvalidRequestException(failure.getFailureDetail()));
    }

    /** {@code runtime} is null while only the configuration applies, {@code source} until it was compared with its source. */
    public record DataspaceView(DataspaceDescription configuration, DataspaceDescription runtime, SourceCheck.Outcome source) {
    }
}
