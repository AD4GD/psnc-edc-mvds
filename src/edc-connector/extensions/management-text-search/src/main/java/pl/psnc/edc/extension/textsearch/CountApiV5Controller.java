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

import java.util.List;
import java.util.Map;

import static org.eclipse.edc.web.spi.exception.ServiceResultHandler.exceptionMapper;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.ASSETS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_AGREEMENTS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_DEFINITIONS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.POLICY_DEFINITIONS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.TRANSFER_PROCESSES;

/**
 * Totals of the v5beta queries of a participant context, at {@code .../participants/{id}/<entity>/request/count},
 * authorized and scoped like the queries themselves. One resource per entity, with the entity spelled out: Jersey routes
 * to the root resource with the most literal characters, so a shared {@code {entity}} template loses to the stock
 * {@code .../contractagreements} resource, which has no count and answers 404.
 */
public abstract class CountApiV5Controller {

    private static final String PARTICIPANT = "/v5beta/participants/{participantContextId}/";

    private final String entity;
    private final CountRequests requests;
    private final AuthorizationService authorizationService;

    private CountApiV5Controller(String entity, CountRequests requests, AuthorizationService authorizationService) {
        this.entity = entity;
        this.requests = requests;
        this.authorizationService = authorizationService;
    }

    public static List<CountApiV5Controller> resources(CountRequests requests, AuthorizationService authorizationService) {
        return List.of(new Assets(requests, authorizationService), new PolicyDefinitions(requests, authorizationService),
                new ContractDefinitions(requests, authorizationService), new ContractAgreements(requests, authorizationService), new TransferProcesses(requests, authorizationService));
    }

    @POST
    @Consumes(MediaType.APPLICATION_JSON)
    @Produces(MediaType.APPLICATION_JSON)
    @RolesAllowed({"admin", "participant"})
    @RequiredScope("management-api:read")
    public Map<String, Long> countV5(@PathParam("participantContextId") String participantContextId, JsonObject querySpecJson,
                                     @Context SecurityContext securityContext) {
        authorizationService.authorize(securityContext, participantContextId, participantContextId, ParticipantContext.class)
                .orElseThrow(exceptionMapper(ParticipantContext.class, participantContextId));
        return requests.count(entity, querySpecJson, new Criterion("participantContextId", "=", participantContextId));
    }

    @Path(PARTICIPANT + ASSETS + "/request/count")
    public static class Assets extends CountApiV5Controller {
        Assets(CountRequests requests, AuthorizationService authorizationService) {
            super(ASSETS, requests, authorizationService);
        }
    }

    @Path(PARTICIPANT + POLICY_DEFINITIONS + "/request/count")
    public static class PolicyDefinitions extends CountApiV5Controller {
        PolicyDefinitions(CountRequests requests, AuthorizationService authorizationService) {
            super(POLICY_DEFINITIONS, requests, authorizationService);
        }
    }

    @Path(PARTICIPANT + CONTRACT_DEFINITIONS + "/request/count")
    public static class ContractDefinitions extends CountApiV5Controller {
        ContractDefinitions(CountRequests requests, AuthorizationService authorizationService) {
            super(CONTRACT_DEFINITIONS, requests, authorizationService);
        }
    }

    @Path(PARTICIPANT + CONTRACT_AGREEMENTS + "/request/count")
    public static class ContractAgreements extends CountApiV5Controller {
        ContractAgreements(CountRequests requests, AuthorizationService authorizationService) {
            super(CONTRACT_AGREEMENTS, requests, authorizationService);
        }
    }

    @Path(PARTICIPANT + TRANSFER_PROCESSES + "/request/count")
    public static class TransferProcesses extends CountApiV5Controller {
        TransferProcesses(CountRequests requests, AuthorizationService authorizationService) {
            super(TRANSFER_PROCESSES, requests, authorizationService);
        }
    }
}
