package psnc;

import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.connector.controlplane.catalog.spi.CatalogRequestMessage;
import org.eclipse.edc.connector.controlplane.catalog.spi.Dataset;
import org.eclipse.edc.connector.controlplane.catalog.spi.DatasetRequestMessage;
import org.eclipse.edc.connector.controlplane.services.spi.catalog.CatalogProtocolService;
import org.eclipse.edc.connector.controlplane.services.spi.protocol.ProtocolTokenValidator;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.policy.context.request.spi.RequestCatalogPolicyContext;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.ServiceResult;

import java.util.ArrayList;
import java.util.Optional;

/**
 * The catalog's DSP catalog endpoint: the whole data space from the cache, narrowed to the offers whose access policy
 * the verified requester satisfies. Provider catalogs come nested ({@code dcat:catalog}); the request's
 * {@code filter} takes every criterion of the query API, and {@link #DATASET_COUNT_PROPERTY} carries its total.
 * Unlike the query API it pages offers by default ({@code page:datasets}); {@code page:catalogs} pages provider catalogs.
 */
public class FederatedCatalogProtocolService implements CatalogProtocolService {

    public static final String DATASET_COUNT_PROPERTY = "https://w3id.org/psnc/catalog/v1/count";

    private final ProtocolTokenValidator tokenValidator;
    private final AccessPolicyEvaluator evaluator;
    private final CatalogCounter counter;
    private final ParticipantIdentityResolver identityResolver;

    public FederatedCatalogProtocolService(ProtocolTokenValidator tokenValidator, AccessPolicyEvaluator evaluator,
                                           CatalogCounter counter, ParticipantIdentityResolver identityResolver) {
        this.tokenValidator = tokenValidator;
        this.evaluator = evaluator;
        this.counter = counter;
        this.identityResolver = identityResolver;
    }

    @Override
    public ServiceResult<Catalog> getCatalog(ParticipantContext participantContext, CatalogRequestMessage message, TokenRepresentation token) {
        return tokenValidator.verify(participantContext, token, RequestCatalogPolicyContext::new, message)
                .compose(agent -> catalogFor(participantContext, message, agent));
    }

    @Override
    public ServiceResult<Dataset> getDataset(ParticipantContext participantContext, DatasetRequestMessage message, TokenRepresentation token) {
        return ServiceResult.notFound("The Federated Catalog serves catalogs only; ask the dataset's provider");
    }

    private ServiceResult<Catalog> catalogFor(ParticipantContext participantContext, CatalogRequestMessage message, ParticipantAgent agent) {
        var requested = Optional.ofNullable(message.getQuerySpec()).orElseGet(QuerySpec::none);
        var querySpec = PostGisDialectStatements.pagedByDatasetUnlessStated(requested).toBuilder()
                .filter(evaluator.allowedFor(agent).criterion()).build();
        try {
            var page = counter.page(querySpec);
            return ServiceResult.success(Catalog.Builder.newInstance()
                    .participantId(identityResolver.getParticipantId(participantContext.getParticipantContextId(), message.getProtocol()))
                    .datasets(new ArrayList<>(page.catalogs()))
                    .dataServices(new ArrayList<>())
                    .property(DATASET_COUNT_PROPERTY, page.total())
                    .build());
        } catch (IllegalArgumentException e) {
            return ServiceResult.badRequest(e.getMessage());
        }
    }
}
