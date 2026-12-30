package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.ws.rs.core.HttpHeaders;
import jakarta.ws.rs.core.SecurityContext;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.eclipse.edc.web.spi.exception.NotAuthorizedException;
import org.junit.jupiter.api.Test;

import java.security.Principal;
import java.time.Clock;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class DataspaceControllerTest {

    private static final String BODY = "{\"trustedIssuers\": [{\"id\": \"did:web:hub\", \"supportedTypes\": [\"A\"]}]}";

    private final DataspaceTrust trust = new DataspaceTrust(null, null, new InMemoryDataspaceDescriptionStore(), Clock.systemUTC());
    private boolean hasApiKey;
    private final DataspaceController controller = new DataspaceController(trust, new PublishedDocumentClient(false),
            new SourceCheck(trust, url -> null, Clock.systemUTC(), mock(Monitor.class)), mock(ClaimVocabulary.class), headers -> hasApiKey, mock(Monitor.class));

    @Test
    void aRoleOrTheApiKeyChangesTrust() throws Exception {
        for (var caller : new SecurityContext[]{caller(null), caller("other")}) {
            assertThatThrownBy(() -> controller.update(json(BODY), caller, mock())).isInstanceOf(NotAuthorizedException.class);
            assertThatThrownBy(() -> controller.reset(caller, mock())).isInstanceOf(NotAuthorizedException.class);
            assertThatThrownBy(() -> controller.fetch(json("{\"url\": \"https://hub\"}"), caller, mock())).isInstanceOf(NotAuthorizedException.class);
        }
        assertThat(trust.runtime()).isEmpty();

        for (var role : new String[]{"admin", "provisioner", "participant"}) {
            assertThat(controller.update(json(BODY), caller(role), mock()).runtime().trustedIssuers()).hasSize(1);
            assertThat(controller.reset(caller(role), mock()).runtime()).isNull();
        }
        controller.update(json(BODY), caller("participant"), mock());
        hasApiKey = true;
        assertThat(controller.reset(caller(null), mock(HttpHeaders.class)).runtime()).isNull();
    }

    @Test
    void rejectsAWrongDescriptionAndAddress() throws Exception {
        var admin = caller("admin");

        assertThatThrownBy(() -> controller.update(json("{}"), admin, mock())).isInstanceOf(InvalidRequestException.class);
        assertThatThrownBy(() -> controller.update(null, admin, mock())).isInstanceOf(InvalidRequestException.class);
        for (var url : new String[]{"http://hub", "file:///etc/passwd", "not a url", ""}) {
            assertThatThrownBy(() -> controller.fetch(json("{\"url\": \"" + url + "\"}"), admin, mock())).isInstanceOf(InvalidRequestException.class);
        }
        assertThatThrownBy(() -> controller.fetch(null, admin, mock())).isInstanceOf(InvalidRequestException.class);
    }

    private static JsonNode json(String json) throws Exception {
        return new ObjectMapper().readTree(json);
    }

    private static SecurityContext caller(String role) {
        var context = mock(SecurityContext.class);
        if (role != null) {
            when(context.getUserPrincipal()).thenReturn(mock(Principal.class));
            when(context.isUserInRole(role)).thenReturn(true);
        }
        return context;
    }
}
