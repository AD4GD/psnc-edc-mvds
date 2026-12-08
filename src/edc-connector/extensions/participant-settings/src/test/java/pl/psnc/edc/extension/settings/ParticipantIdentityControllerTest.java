package pl.psnc.edc.extension.settings;

import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.api.auth.spi.AuthorizationService;
import org.eclipse.edc.participantcontext.spi.identity.ParticipantIdentityResolver;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.web.spi.exception.NotAuthorizedException;
import org.eclipse.edc.web.spi.exception.ObjectNotFoundException;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class ParticipantIdentityControllerTest {

    private final ParticipantIdentityResolver resolver = mock(ParticipantIdentityResolver.class);
    private final AuthorizationService authorization = mock(AuthorizationService.class);
    private final SecurityContext caller = mock(SecurityContext.class);
    private final ParticipantIdentityController controller = new ParticipantIdentityController(resolver, authorization);

    @Test
    void returnsTheDidOfTheCallersOwnContext() {
        when(authorization.authorize(any(), eq("ctx"), eq("ctx"), any())).thenReturn(ServiceResult.success());
        when(resolver.getParticipantId(eq("ctx"), anyString())).thenReturn("did:web:ih.example:ctx");

        assertThat(controller.getIdentity("ctx", caller).getString("participantId")).isEqualTo("did:web:ih.example:ctx");
    }

    @Test
    void anotherParticipantsContextIsRefused() {
        when(authorization.authorize(any(), eq("other"), eq("other"), any())).thenReturn(ServiceResult.unauthorized("not yours"));

        assertThatThrownBy(() -> controller.getIdentity("other", caller)).isInstanceOf(NotAuthorizedException.class);
    }

    @Test
    void aContextWithoutIdentityIsNotFound() {
        when(authorization.authorize(any(), eq("ctx"), eq("ctx"), any())).thenReturn(ServiceResult.success());

        assertThatThrownBy(() -> controller.getIdentity("ctx", caller)).isInstanceOf(ObjectNotFoundException.class);
    }
}
