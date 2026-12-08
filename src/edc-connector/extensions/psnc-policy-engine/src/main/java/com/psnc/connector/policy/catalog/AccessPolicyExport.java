package com.psnc.connector.policy.catalog;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.connector.controlplane.contract.spi.ContractOfferId;
import org.eclipse.edc.connector.controlplane.contract.spi.offer.store.ContractDefinitionStore;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.policy.model.Policy;

import java.util.HashMap;
import java.util.Optional;
import java.util.function.Function;
import java.util.function.UnaryOperator;

import static com.psnc.connector.policy.PolicyVocabulary.ACCESS_POLICIES_PROPERTY;
import static org.eclipse.edc.jsonld.spi.JsonLdKeywords.ID;

/**
 * Adds each offer's access policy to its dataset, as {@link com.psnc.connector.policy.PolicyVocabulary#ACCESS_POLICIES_PROPERTY},
 * so the Federated Catalog can filter offers per requester. Only the crawler gets it.
 * <p>
 * An array of ODRL policies whose {@code @id} is the offer id, like {@code odrl:hasPolicy}: a JSON-LD object keyed by
 * offer ids would not survive expansion.
 */
public class AccessPolicyExport implements UnaryOperator<Dataset> {

    private final ContractDefinitionStore definitionStore;
    private final PolicyDefinitionStore policyStore;
    private final Function<Policy, JsonObject> toJsonLd;

    public AccessPolicyExport(ContractDefinitionStore definitionStore, PolicyDefinitionStore policyStore, Function<Policy, JsonObject> toJsonLd) {
        this.definitionStore = definitionStore;
        this.policyStore = policyStore;
        this.toJsonLd = toJsonLd;
    }

    @Override
    public Dataset apply(Dataset dataset) {
        var policies = Json.createArrayBuilder();
        dataset.getOffers().keySet().forEach(offerId -> accessPolicy(offerId).ifPresent(policy ->
                policies.add(Json.createObjectBuilder(toJsonLd.apply(policy)).add(ID, offerId))));
        // a copy: the dataset's properties are the asset's own map
        var properties = new HashMap<>(dataset.getProperties());
        properties.put(ACCESS_POLICIES_PROPERTY, policies.build());
        return Dataset.Builder.newInstance()
                .id(dataset.getId())
                .offers(dataset.getOffers())
                .distributions(dataset.getDistributions())
                .properties(properties)
                .build();
    }

    private Optional<Policy> accessPolicy(String offerId) {
        return Optional.of(ContractOfferId.parseId(offerId))
                .filter(result -> result.succeeded())
                .map(result -> definitionStore.findById(result.getContent().definitionPart()))
                .map(definition -> policyStore.findById(definition.getAccessPolicyId()))
                .map(definition -> definition.getPolicy());
    }
}
