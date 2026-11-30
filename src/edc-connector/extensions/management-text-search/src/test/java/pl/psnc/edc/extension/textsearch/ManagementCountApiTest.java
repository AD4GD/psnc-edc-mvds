package pl.psnc.edc.extension.textsearch;

import jakarta.json.JsonObject;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.validator.spi.ValidationResult;
import org.eclipse.edc.web.spi.exception.EdcApiException;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class ManagementCountApiTest {

    private final ManagementCounter counter = mock(ManagementCounter.class);
    private final TypeTransformerRegistry transformerRegistry = mock(TypeTransformerRegistry.class);
    private final JsonObjectValidatorRegistry validator = mock(JsonObjectValidatorRegistry.class);
    private final AuthorizationService authorizationService = mock(AuthorizationService.class);
    private final JsonObject body = mock(JsonObject.class);

    @BeforeEach
    void setUp() {
        var search = QuerySpec.Builder.newInstance().filter(new Criterion("id", "text:contains", "baltic")).limit(21).build();
        when(validator.validate(QuerySpec.EDC_QUERY_SPEC_TYPE, body)).thenReturn(ValidationResult.success());
        when(transformerRegistry.transform(body, QuerySpec.class)).thenReturn(Result.success(search));
    }

    @Test
    void v5_countsOnlyTheEntriesOfTheParticipantContext() {
        when(authorizationService.authorize(any(), eq("ctx"), eq("ctx"), eq(ParticipantContext.class))).thenReturn(ServiceResult.success());
        when(counter.count(eq("assets"), any())).thenReturn(7L);

        var response = new CountApiV5Controller.Assets(requests(), authorizationService).countV5("ctx", body, mock(SecurityContext.class));

        assertThat(response).containsExactly(Map.entry("count", 7L));
        var counted = ArgumentCaptor.forClass(QuerySpec.class);
        verify(counter).count(eq("assets"), counted.capture());
        assertThat(counted.getValue().getFilterExpression())
                .extracting(Criterion::getOperandLeft, Criterion::getOperandRight)
                .containsExactly(org.assertj.core.groups.Tuple.tuple("id", "baltic"), org.assertj.core.groups.Tuple.tuple("participantContextId", "ctx"));
    }

    @Test
    void v5_refusesACallerOfAnotherParticipantContext() {
        when(authorizationService.authorize(any(), any(), any(), any())).thenReturn(ServiceResult.unauthorized("not this context"));

        var assets = new CountApiV5Controller.Assets(requests(), authorizationService);

        assertThatThrownBy(() -> assets.countV5("other", body, mock(SecurityContext.class))).isInstanceOf(EdcApiException.class);
        verifyNoInteractions(counter);
    }

    @Test
    void answersAQueryTheStoreCannotTranslateWithBadRequest() {
        when(counter.count(any(), any())).thenThrow(new IllegalArgumentException("unknown field"));
        when(authorizationService.authorize(any(), any(), any(), any())).thenReturn(ServiceResult.success());

        assertThatThrownBy(() -> new CountApiV5Controller.PolicyDefinitions(requests(), authorizationService).countV5("ctx", body, mock(SecurityContext.class)))
                .isInstanceOf(InvalidRequestException.class);
    }

    @Test
    void countSql_countsEveryEntryTheQueryMatches() {
        var paged = QuerySpec.Builder.newInstance()
                .filter(new Criterion("id", "text:contains", "baltic"))
                .sortField("id").limit(21).offset(40)
                .build();

        var rows = new TextSearchAssetStatements().createQuery(ManagementCounter.unpaged(paged));

        assertThat(ManagementCounter.countSql(rows))
                .startsWith("SELECT COUNT(*) FROM (SELECT * FROM edc_asset")
                .contains("asset_id ILIKE ?")
                .doesNotContain("ORDER BY")
                .endsWith("LIMIT ? OFFSET ?) counted");
        assertThat(rows.getParameters()).endsWith(Integer.MAX_VALUE, 0);
    }

    private CountRequests requests() {
        return new CountRequests(counter, transformerRegistry, validator);
    }
}
