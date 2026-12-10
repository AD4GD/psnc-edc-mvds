package org.eclipse.edc.demo.ih.did;

import jakarta.ws.rs.ext.WriterInterceptorContext;
import org.junit.jupiter.api.Test;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class DidAlsoKnownAsInterceptorTest {

    private static final String DOCUMENT = """
            {"id":"did:web:host:edwin","service":[{"id":"dsp","type":"ProtocolEndpoint","serviceEndpoint":"https://x"}]}""";
    private static final Map<String, String> CONFIGURED = Map.of("edwin", "did:ishare:EU.EORI.PL1");

    @Test
    void listedParticipant_getsTheIshareIdentifierAndKeepsTheRest() throws IOException {
        var written = write(new DidAlsoKnownAsInterceptor(CONFIGURED), DOCUMENT);

        assertThat(written).contains("\"alsoKnownAs\":[\"did:ishare:EU.EORI.PL1\"]").contains("\"service\":[{\"id\":\"dsp\"");
    }

    @Test
    void anExistingAlsoKnownAs_isExtendedNotRepeated() throws IOException {
        var interceptor = new DidAlsoKnownAsInterceptor(CONFIGURED);
        var document = DOCUMENT.replace("\"service\"", "\"alsoKnownAs\":[\"eori:EU.EORI.PL1\"],\"service\"");

        assertThat(write(interceptor, document)).contains("\"alsoKnownAs\":[\"eori:EU.EORI.PL1\",\"did:ishare:EU.EORI.PL1\"]");
        assertThat(write(interceptor, write(interceptor, document))).containsOnlyOnce("did:ishare:EU.EORI.PL1");
    }

    @Test
    void unlistedParticipant_andNoConfiguration_leaveTheDocumentUnchanged() throws IOException {
        assertThat(write(new DidAlsoKnownAsInterceptor(Map.of("other", "did:ishare:X")), DOCUMENT)).isEqualTo(DOCUMENT);
        assertThat(write(new DidAlsoKnownAsInterceptor(Map.of()), DOCUMENT)).isEqualTo(DOCUMENT);
    }

    @Test
    void aBodyThatIsNotAJsonObject_isPassedThrough() throws IOException {
        assertThat(write(new DidAlsoKnownAsInterceptor(CONFIGURED), "not json")).isEqualTo("not json");
    }

    @Test
    void parsesPairsAndIgnoresMalformedOnes() {
        assertThat(DidAlsoKnownAsInterceptor.parse(" edwin = did:ishare:A , public-1=did:ishare:B,broken,=x,y=")).isEqualTo(
                Map.of("edwin", "did:ishare:A", "public-1", "did:ishare:B"));
        assertThat(DidAlsoKnownAsInterceptor.parse("")).isEmpty();
    }

    private static String write(DidAlsoKnownAsInterceptor interceptor, String body) throws IOException {
        var sink = new ByteArrayOutputStream();
        var context = mock(WriterInterceptorContext.class);
        var stream = new OutputStream[]{sink};
        when(context.getOutputStream()).thenAnswer(invocation -> stream[0]);
        doAnswer(invocation -> {
            stream[0] = invocation.getArgument(0);
            return null;
        }).when(context).setOutputStream(org.mockito.ArgumentMatchers.any());
        doAnswer(invocation -> {
            stream[0].write(body.getBytes(StandardCharsets.UTF_8));
            return null;
        }).when(context).proceed();

        interceptor.aroundWriteTo(context);
        return sink.toString(StandardCharsets.UTF_8);
    }
}
