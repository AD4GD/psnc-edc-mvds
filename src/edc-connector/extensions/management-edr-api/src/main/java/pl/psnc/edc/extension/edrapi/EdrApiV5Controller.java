package pl.psnc.edc.extension.edrapi;

import jakarta.annotation.security.RolesAllowed;
import jakarta.json.Json;
import jakarta.json.JsonArray;
import jakarta.json.JsonObject;
import jakarta.json.JsonObjectBuilder;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.DELETE;
import jakarta.ws.rs.GET;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.PathParam;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.Context;
import jakarta.ws.rs.core.MediaType;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.api.auth.spi.RequiredScope;
import org.eclipse.edc.edr.spi.store.EndpointDataReferenceStore;
import org.eclipse.edc.edr.spi.types.EndpointDataReferenceEntry;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.participantcontext.spi.types.ParticipantResource;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.ValidationFailureException;

import java.util.Objects;

import static jakarta.json.stream.JsonCollectors.toJsonArray;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;
import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;

/**
 * The EDR cache of one participant context. EDC 0.17 serves EDRs only on the unscoped v3 API, which lists and resolves
 * every context's entries.
 */
@Path("/v5beta/participants/{participantContextId}/edrs")
@Consumes(MediaType.APPLICATION_JSON)
@Produces(MediaType.APPLICATION_JSON)
public class EdrApiV5Controller {

    private final EndpointDataReferenceStore edrStore;
    private final TypeTransformerRegistry transformerRegistry;
    private final JsonObjectValidatorRegistry validator;
    private final AuthorizationService authorizationService;

    public EdrApiV5Controller(EndpointDataReferenceStore edrStore, TypeTransformerRegistry transformerRegistry,
                              JsonObjectValidatorRegistry validator, AuthorizationService authorizationService) {
        this.edrStore = edrStore;
        this.transformerRegistry = transformerRegistry;
        this.validator = validator;
        this.authorizationService = authorizationService;
    }

    @POST
    @Path("/request")
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public JsonArray requestEdrEntries(@PathParam("participantContextId") String participantContextId, JsonObject querySpecJson,
                                       @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class);
        var query = (querySpecJson == null ? QuerySpec.Builder.newInstance() : toQuerySpec(querySpecJson).toBuilder())
                .filter(new Criterion("participantContextId", "=", participantContextId))
                .build();
        return ServiceResult.from(edrStore.query(query))
                .orElseThrow(exceptionMapper(EndpointDataReferenceEntry.class, null))
                .stream()
                .map(EdrApiV5Controller::toJson)
                .collect(toJsonArray());
    }

    @GET
    @Path("/{transferProcessId}/dataaddress")
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public JsonObject getEdrEntryDataAddress(@PathParam("participantContextId") String participantContextId,
                                             @PathParam("transferProcessId") String transferProcessId,
                                             @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId, transferProcessId, EndpointDataReferenceEntry.class);
        var dataAddress = ServiceResult.from(edrStore.resolveByTransferProcess(transferProcessId))
                .orElseThrow(exceptionMapper(EndpointDataReferenceEntry.class, transferProcessId));
        return transformerRegistry.transform(dataAddress, JsonObject.class).orElseThrow(InvalidRequestException::new);
    }

    @DELETE
    @Path("/{transferProcessId}")
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:write")
    public void removeEdrEntry(@PathParam("participantContextId") String participantContextId,
                               @PathParam("transferProcessId") String transferProcessId,
                               @Context SecurityContext securityContext) {
        authorize(securityContext, participantContextId, transferProcessId, EndpointDataReferenceEntry.class);
        ServiceResult.from(edrStore.delete(transferProcessId))
                .orElseThrow(exceptionMapper(EndpointDataReferenceEntry.class, transferProcessId));
    }

    private void authorize(SecurityContext securityContext, String participantContextId, String resourceId,
                           Class<? extends ParticipantResource> type) {
        authorizationService.authorize(securityContext, participantContextId, resourceId, type)
                .orElseThrow(exceptionMapper(type, resourceId));
    }

    // an entry of another context is reported as missing, for admin and provisioner callers too
    EndpointDataReferenceEntry ownedEntry(String participantContextId, String transferProcessId) {
        var entry = edrStore.findById(transferProcessId);
        return entry != null && Objects.equals(entry.getParticipantContextId(), participantContextId) ? entry : null;
    }

    private QuerySpec toQuerySpec(JsonObject querySpecJson) {
        validator.validate(QuerySpec.EDC_QUERY_SPEC_TYPE, querySpecJson).orElseThrow(ValidationFailureException::new);
        return transformerRegistry.transform(querySpecJson, QuerySpec.class).orElseThrow(InvalidRequestException::new);
    }

    // the fields of EDC's v3 JsonObjectFromEndpointDataReferenceEntryTransformer, which ships with the v3 controller
    static JsonObject toJson(EndpointDataReferenceEntry entry) {
        var json = Json.createObjectBuilder()
                .add("@id", entry.getId())
                .add("@type", EndpointDataReferenceEntry.EDR_ENTRY_TYPE)
                .add(EDC_NAMESPACE + "createdAt", entry.getCreatedAt());
        addIfPresent(json, "providerId", entry.getProviderId());
        addIfPresent(json, "assetId", entry.getAssetId());
        addIfPresent(json, "agreementId", entry.getAgreementId());
        addIfPresent(json, "transferProcessId", entry.getTransferProcessId());
        addIfPresent(json, "contractNegotiationId", entry.getContractNegotiationId());
        return json.build();
    }

    private static void addIfPresent(JsonObjectBuilder json, String term, String value) {
        if (value != null) {
            json.add(EDC_NAMESPACE + term, value);
        }
    }
}
