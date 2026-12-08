package psnc;

import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.connector.controlplane.catalog.spi.CatalogRequestMessage;
import org.eclipse.edc.connector.controlplane.services.spi.protocol.ProtocolTokenValidator;
import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.iam.TokenRepresentation;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.ServiceFailure;
import org.eclipse.edc.spi.result.ServiceResult;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class FederatedCatalogProtocolServiceTest {

    private static final AllowedAccessPolicies ALLOWED = new AllowedAccessPolicies("[{\"permissions\":[]}]");

    private final ProtocolTokenValidator tokenValidator = mock();
    private final AccessPolicyEvaluator evaluator = mock();
    private final CatalogCounter counter = mock();
    private final FederatedCatalogProtocolService service =
            new FederatedCatalogProtocolService(tokenValidator, evaluator, counter, (context, protocol) -> "did:web:catalog");
    private final ParticipantContext catalogContext = ParticipantContext.Builder.newInstance()
            .participantContextId("catalog").identity("did:web:catalog").build();
    private final ParticipantAgent requester = new ParticipantAgent("did:web:requester", Map.of(), Map.of());

    @Test
    void anUnverifiedRequester_getsNoCatalog() {
        when(tokenValidator.verify(any(), any(), any(), any())).thenReturn(ServiceResult.unauthorized("no"));

        var result = service.getCatalog(catalogContext, request(QuerySpec.none()), token());

        assertThat(result.getFailure().getReason()).isEqualTo(ServiceFailure.Reason.UNAUTHORIZED);
        verifyNoInteractions(counter, evaluator);
    }

    @Test
    void theRequestersFilter_getsItsAllowedPoliciesAndTheTotal() {
        when(tokenValidator.verify(any(), any(), any(), any())).thenReturn(ServiceResult.success(requester));
        when(evaluator.allowedFor(requester)).thenReturn(ALLOWED);
        var provider = Catalog.Builder.newInstance().id("provider").participantId("did:web:provider").build();
        when(counter.page(any())).thenReturn(new CatalogCounter.Page(List.of(provider), 7L));
        var text = new Criterion("*", "text:contains", "baltic");

        var result = service.getCatalog(catalogContext, request(QuerySpec.Builder.newInstance().filter(text).limit(5).build()), token());

        var queried = ArgumentCaptor.forClass(QuerySpec.class);
        org.mockito.Mockito.verify(counter).page(queried.capture());
        assertThat(queried.getValue().getFilterExpression())
                .containsExactly(text, new Criterion("*", "page:datasets", "true"), ALLOWED.criterion());
        assertThat(queried.getValue().getLimit()).isEqualTo(5);
        assertThat(result.getContent().getParticipantId()).isEqualTo("did:web:catalog");
        assertThat(result.getContent().getDatasets()).containsExactly(provider);
        assertThat(result.getContent().getProperty(FederatedCatalogProtocolService.DATASET_COUNT_PROPERTY)).isEqualTo(7L);
    }

    @Test
    void anInvalidFilter_isABadRequest() {
        when(tokenValidator.verify(any(), any(), any(), any())).thenReturn(ServiceResult.success(requester));
        when(evaluator.allowedFor(requester)).thenReturn(ALLOWED);
        when(counter.page(any())).thenThrow(new IllegalArgumentException("Unsupported geo operator"));

        var result = service.getCatalog(catalogContext, request(QuerySpec.none()), token());

        assertThat(result.getFailure().getReason()).isEqualTo(ServiceFailure.Reason.BAD_REQUEST);
    }

    private static CatalogRequestMessage request(QuerySpec querySpec) {
        return CatalogRequestMessage.Builder.newInstance().protocol("dataspace-protocol-http:2025-1")
                .counterPartyAddress("http://catalog/api/dsp").counterPartyId("did:web:catalog").querySpec(querySpec).build();
    }

    private static TokenRepresentation token() {
        return TokenRepresentation.Builder.newInstance().token("t").build();
    }
}
