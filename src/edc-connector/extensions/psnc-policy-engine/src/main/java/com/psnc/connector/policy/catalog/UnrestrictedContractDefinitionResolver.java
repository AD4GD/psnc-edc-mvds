package com.psnc.connector.policy.catalog;

import org.eclipse.edc.connector.controlplane.catalog.spi.ContractDefinitionResolver;
import org.eclipse.edc.connector.controlplane.catalog.spi.ResolvedContractDefinitions;
import org.eclipse.edc.connector.controlplane.contract.spi.offer.store.ContractDefinitionStore;
import org.eclipse.edc.connector.controlplane.policy.spi.store.PolicyDefinitionStore;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;

import java.util.HashMap;

import static org.eclipse.edc.participantcontext.spi.types.ParticipantResource.queryByParticipantContextId;

/**
 * A participant context's contract definitions as EDC's resolver finds them, without evaluating their access
 * policies.
 */
public class UnrestrictedContractDefinitionResolver implements ContractDefinitionResolver {

    private final ContractDefinitionStore definitionStore;
    private final PolicyDefinitionStore policyStore;

    public UnrestrictedContractDefinitionResolver(ContractDefinitionStore definitionStore, PolicyDefinitionStore policyStore) {
        this.definitionStore = definitionStore;
        this.policyStore = policyStore;
    }

    @Override
    public ResolvedContractDefinitions resolveFor(ParticipantContext participantContext, ParticipantAgent agent) {
        var query = queryByParticipantContextId(participantContext.getParticipantContextId()).limit(Integer.MAX_VALUE).build();
        // as in EDC's resolver, a definition whose access policy is gone stays hidden: nobody could negotiate it
        var definitions = definitionStore.findAll(query)
                .filter(definition -> policyStore.findById(definition.getAccessPolicyId()) != null)
                .toList();
        // mutable: DatasetResolverImpl caches the contract policies it loads in this map
        return new ResolvedContractDefinitions(definitions, new HashMap<>());
    }
}
