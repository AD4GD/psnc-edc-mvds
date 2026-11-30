package pl.psnc.edc.extension.edrapi;

import jakarta.json.JsonObject;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.edr.spi.store.EndpointDataReferenceStore;
import org.eclipse.edc.edr.spi.types.EndpointDataReferenceEntry;
import org.eclipse.edc.participantcontext.spi.types.ParticipantContext;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.spi.result.StoreResult;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.validator.spi.JsonObjectValidatorRegistry;
import org.eclipse.edc.web.spi.exception.EdcApiException;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class EdrApiV5ControllerTest {

    private final EndpointDataReferenceStore edrStore = mock(EndpointDataReferenceStore.class);
    private final AuthorizationService authorizationService = mock(AuthorizationService.class);
    private final EdrApiV5Controller controller = new EdrApiV5Controller(edrStore, mock(TypeTransformerRegistry.class),
            mock(JsonObjectValidatorRegistry.class), authorizationService);
    private final SecurityContext caller = mock(SecurityContext.class);

    @Test
    void request_listsOnlyTheEntriesOfTheParticipantContext() {
        when(authorizationService.authorize(caller, "ctx", "ctx", ParticipantContext.class)).thenReturn(ServiceResult.success());
        when(edrStore.query(any())).thenReturn(StoreResult.success(List.of(entry("tp-1", "ctx"))));

        var entries = controller.requestEdrEntries("ctx", null, caller);

        assertThat(entries).hasSize(1);
        assertThat(entries.getJsonObject(0).getString("@id")).isEqualTo("tp-1");
        var query = ArgumentCaptor.forClass(QuerySpec.class);
        verify(edrStore).query(query.capture());
        assertThat(query.getValue().getFilterExpression())
                .containsExactly(new Criterion("participantContextId", "=", "ctx"));
    }

    @Test
    void request_refusesACallerOfAnotherParticipantContext() {
        when(authorizationService.authorize(any(), any(), any(), any())).thenReturn(ServiceResult.unauthorized("not this context"));

        assertThatThrownBy(() -> controller.requestEdrEntries("other", null, caller)).isInstanceOf(EdcApiException.class);
        verifyNoInteractions(edrStore);
    }

    @Test
    void dataAddressAndDelete_checkTheOwnerOfTheEntryFirst() {
        when(authorizationService.authorize(caller, "ctx", "tp-of-other", EndpointDataReferenceEntry.class))
                .thenReturn(ServiceResult.notFound("no such entry"));

        assertThatThrownBy(() -> controller.getEdrEntryDataAddress("ctx", "tp-of-other", caller)).isInstanceOf(EdcApiException.class);
        assertThatThrownBy(() -> controller.removeEdrEntry("ctx", "tp-of-other", caller)).isInstanceOf(EdcApiException.class);
        verifyNoInteractions(edrStore);
    }

    @Test
    void lookup_hidesAnEntryOfAnotherContext() {
        when(edrStore.findById("tp-1")).thenReturn(entry("tp-1", "owner"));

        assertThat(controller.ownedEntry("owner", "tp-1")).isNotNull();
        assertThat(controller.ownedEntry("other", "tp-1")).isNull();
    }

    @Test
    void toJson_keepsTheV3Fields() {
        JsonObject json = EdrApiV5Controller.toJson(entry("tp-1", "ctx"));

        assertThat(json.getString("https://w3id.org/edc/v0.0.1/ns/transferProcessId")).isEqualTo("tp-1");
        assertThat(json.getString("https://w3id.org/edc/v0.0.1/ns/assetId")).isEqualTo("asset");
    }

    private static EndpointDataReferenceEntry entry(String transferProcessId, String participantContextId) {
        return EndpointDataReferenceEntry.Builder.newInstance()
                .id(transferProcessId)
                .transferProcessId(transferProcessId)
                .assetId("asset")
                .agreementId("agreement")
                .providerId("provider")
                .contractNegotiationId("negotiation")
                .participantContextId(participantContextId)
                .build();
    }
}
