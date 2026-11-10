package pl.psnc.edc.extension.textsearch;

import jakarta.json.JsonObject;
import jakarta.ws.rs.Consumes;
import jakarta.ws.rs.POST;
import jakarta.ws.rs.Path;
import jakarta.ws.rs.Produces;
import jakarta.ws.rs.core.MediaType;

import java.util.List;
import java.util.Map;

import static pl.psnc.edc.extension.textsearch.ManagementCounter.ASSETS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_AGREEMENTS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.CONTRACT_DEFINITIONS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.POLICY_DEFINITIONS;
import static pl.psnc.edc.extension.textsearch.ManagementCounter.TRANSFER_PROCESSES;

/**
 * Totals of the v3 queries, at {@code /v3/<entity>/request/count}. One resource per entity, with the entity spelled
 * out: Jersey routes to the root resource with the most literal characters, so a shared {@code {entity}} template
 * loses to the stock {@code /v3/contractagreements} resource, which has no count and answers 404.
 */
public abstract class CountApiV3Controller {

    private final String entity;
    private final CountRequests requests;

    private CountApiV3Controller(String entity, CountRequests requests) {
        this.entity = entity;
        this.requests = requests;
    }

    public static List<CountApiV3Controller> resources(CountRequests requests) {
        return List.of(new Assets(requests), new PolicyDefinitions(requests), new ContractDefinitions(requests),
                new ContractAgreements(requests), new TransferProcesses(requests));
    }

    @POST
    @Consumes(MediaType.APPLICATION_JSON)
    @Produces(MediaType.APPLICATION_JSON)
    public Map<String, Long> countV3(JsonObject querySpecJson) {
        return requests.count(entity, querySpecJson);
    }

    @Path("/v3/" + ASSETS + "/request/count")
    public static class Assets extends CountApiV3Controller {
        Assets(CountRequests requests) {
            super(ASSETS, requests);
        }
    }

    @Path("/v3/" + POLICY_DEFINITIONS + "/request/count")
    public static class PolicyDefinitions extends CountApiV3Controller {
        PolicyDefinitions(CountRequests requests) {
            super(POLICY_DEFINITIONS, requests);
        }
    }

    @Path("/v3/" + CONTRACT_DEFINITIONS + "/request/count")
    public static class ContractDefinitions extends CountApiV3Controller {
        ContractDefinitions(CountRequests requests) {
            super(CONTRACT_DEFINITIONS, requests);
        }
    }

    @Path("/v3/" + CONTRACT_AGREEMENTS + "/request/count")
    public static class ContractAgreements extends CountApiV3Controller {
        ContractAgreements(CountRequests requests) {
            super(CONTRACT_AGREEMENTS, requests);
        }
    }

    @Path("/v3/" + TRANSFER_PROCESSES + "/request/count")
    public static class TransferProcesses extends CountApiV3Controller {
        TransferProcesses(CountRequests requests) {
            super(TRANSFER_PROCESSES, requests);
        }
    }
}
