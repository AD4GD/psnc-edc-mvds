package com.psnc.mvds.ishare.did;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import okhttp3.OkHttpClient;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.util.Optional;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anySet;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class DidResolverTest {

    private static final String DID = "did:web:member-ih%3A7093:bob";
    private static final Set<String> DID_IDS = Set.of("identity-hub-did");

    private final ObjectMapper mapper = new ObjectMapper();
    private final Monitor monitor = new Monitor() {
    };
    private final CapabilitiesFeatureResolver capabilitiesResolver = mock(CapabilitiesFeatureResolver.class);
    private MockWebServer didServer;

    private DidResolver didResolver() {
        return new DidResolver(capabilitiesResolver, new OkHttpClient(), mapper, monitor, DID_IDS);
    }

    private com.fasterxml.jackson.databind.JsonNode capabilitiesInfo(String json) {
        try {
            return mapper.readTree(json);
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    @BeforeEach
    void startServer() throws IOException {
        didServer = new MockWebServer();
        didServer.start();
    }

    @AfterEach
    void stopServer() throws IOException {
        didServer.shutdown();
    }

    @Test
    void resolvesDidFromParticipantDidClaim() {
        // preferred form: the DID is published directly as a top-level capabilities_info claim.
        when(capabilitiesResolver.fetchCapabilitiesInfo(anyString()))
                .thenReturn(Optional.of(capabilitiesInfo("{\"party_id\":\"EU.EORI.PL1\",\"participant_did\":\"" + DID + "\"}")));

        assertThat(didResolver().resolveDid("https://one.example.com/capabilities")).contains(DID);
        assertThat(didServer.getRequestCount()).isZero();
    }

    @Test
    void fallsBackToIdentityHubDidFeatureDocument() {
        // no participant_did claim → follow the identity-hub-did feature to the DID document 'id'.
        when(capabilitiesResolver.fetchCapabilitiesInfo(anyString()))
                .thenReturn(Optional.of(capabilitiesInfo("{\"party_id\":\"EU.EORI.PL1\"}")));
        when(capabilitiesResolver.findFeatureUrl(any(), anySet()))
                .thenReturn(Optional.of(didServer.url("/bob/did.json").toString()));
        didServer.enqueue(new MockResponse()
                .setBody("{\"id\": \"" + DID + "\", \"@context\": []}")
                .addHeader("Content-Type", "application/json"));

        assertThat(didResolver().resolveDid("https://one.example.com/capabilities")).contains(DID);
    }

    @Test
    void emptyWhenCapabilitiesUnreachable() {
        when(capabilitiesResolver.fetchCapabilitiesInfo(anyString())).thenReturn(Optional.empty());

        assertThat(didResolver().resolveDid("https://one.example.com/capabilities")).isEmpty();
    }

    @Test
    void emptyWhenNeitherClaimNorFeaturePresent() {
        when(capabilitiesResolver.fetchCapabilitiesInfo(anyString()))
                .thenReturn(Optional.of(capabilitiesInfo("{\"party_id\":\"EU.EORI.PL1\"}")));
        when(capabilitiesResolver.findFeatureUrl(any(), anySet())).thenReturn(Optional.empty());

        assertThat(didResolver().resolveDid("https://one.example.com/capabilities")).isEmpty();
    }

    @Test
    void emptyWhenFallbackDidDocumentHasNoId() {
        when(capabilitiesResolver.fetchCapabilitiesInfo(anyString()))
                .thenReturn(Optional.of(capabilitiesInfo("{\"party_id\":\"EU.EORI.PL1\"}")));
        when(capabilitiesResolver.findFeatureUrl(any(), anySet()))
                .thenReturn(Optional.of(didServer.url("/bob/did.json").toString()));
        didServer.enqueue(new MockResponse()
                .setBody("{\"@context\": []}")
                .addHeader("Content-Type", "application/json"));

        assertThat(didResolver().resolveDid("https://one.example.com/capabilities")).isEmpty();
    }

    @Test
    void emptyForBlankCapabilityUrl() {
        assertThat(didResolver().resolveDid("")).isEmpty();
        assertThat(didResolver().resolveDid(null)).isEmpty();
    }
}
