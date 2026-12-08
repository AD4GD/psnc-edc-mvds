package com.psnc.connector.policy.catalog;

import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.connector.controlplane.catalog.spi.DatasetResolver;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.query.QuerySpec;

import java.util.function.Predicate;
import java.util.function.UnaryOperator;
import java.util.stream.Stream;

/**
 * Lists every offer to the Federated Catalog's crawler, whatever its access policy, with the access policies attached
 * so the catalog can filter per requester. Everyone else, and every dataset request, gets EDC's resolver unchanged.
 */
public class FederatedCatalogDatasetResolver implements DatasetResolver {

    private final DatasetResolver delegate;
    private final DatasetResolver crawlerResolver;
    private final Predicate<ParticipantAgent> isCrawler;
    private final UnaryOperator<Dataset> exportAccessPolicies;

    public FederatedCatalogDatasetResolver(DatasetResolver delegate, DatasetResolver crawlerResolver, Predicate<ParticipantAgent> isCrawler,
                                           UnaryOperator<Dataset> exportAccessPolicies) {
        this.delegate = delegate;
        this.crawlerResolver = crawlerResolver;
        this.isCrawler = isCrawler;
        this.exportAccessPolicies = exportAccessPolicies;
    }

    @Override
    public Stream<Dataset> query(ParticipantContext participantContext, ParticipantAgent agent, QuerySpec querySpec, String protocol) {
        if (isCrawler.test(agent)) {
            return crawlerResolver.query(participantContext, agent, querySpec, protocol).map(exportAccessPolicies);
        }
        return delegate.query(participantContext, agent, querySpec, protocol);
    }

    @Override
    public Dataset getById(ParticipantContext participantContext, ParticipantAgent participantAgent, String id, String protocol) {
        return delegate.getById(participantContext, participantAgent, id, protocol);
    }
}
