package com.psnc.mvds.ishare.capabilities;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.parties.TestTokens;
import okhttp3.OkHttpClient;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;

class CapabilitiesFeatureResolverTest {

    /** Mirrors capabilities-template-connector.json rendered by the ishare-capabilities module. */
    private static final String CAPABILITIES_INFO = """
            {
              "capabilities_info": {
                "party_id": "EU.EORI.PL7770002062",
                "supported_versions": [
                  {
                    "version": "v2.0.1",
                    "supported_features": [
                      {
                        "public": [
                          { "feature": "Dashboard", "id": "dashboard", "url": "https://connector.example.com/" },
                          { "feature": "Connector-DSP", "id": "connector-dsp", "url": "https://connector.example.com/api/dsp" },
                          { "feature": "Identity-Hub-DID", "id": "identity-hub-did", "url": "https://ih.example.com/.well-known/did.json" }
                        ]
                      }
                    ]
                  }
                ]
              }
            }
            """;

    private static final Set<String> DSP_IDS = Set.of("connector-dsp", "dsp");
    private static final Set<String> DID_IDS = Set.of("identity-hub-did");

    private final ObjectMapper mapper = new ObjectMapper();
    private final Monitor monitor = new Monitor() {
    };
    private final CapabilitiesFeatureResolver resolver =
            new CapabilitiesFeatureResolver(new OkHttpClient(), mapper, monitor);
    private MockWebServer server;

    @BeforeEach
    void startServer() throws IOException {
        server = new MockWebServer();
        server.start();
    }

    @AfterEach
    void stopServer() throws IOException {
        server.shutdown();
    }

    @Test
    void resolvesFeatureUrlFromCapabilitiesToken() {
        var body = "{\"capabilities_token\":\"" + TestTokens.jwtWithPayload(CAPABILITIES_INFO) + "\"}";
        server.enqueue(new MockResponse().setBody(body).addHeader("Content-Type", "application/json"));
        server.enqueue(new MockResponse().setBody(body).addHeader("Content-Type", "application/json"));

        assertThat(resolver.resolveFeatureUrl(server.url("/capabilities").toString(), DSP_IDS))
                .contains("https://connector.example.com/api/dsp");
        assertThat(resolver.resolveFeatureUrl(server.url("/capabilities").toString(), DID_IDS))
                .contains("https://ih.example.com/.well-known/did.json");
    }

    @Test
    void resolvesFeatureUrlFromPlainJsonCapabilities() {
        server.enqueue(new MockResponse().setBody(CAPABILITIES_INFO).addHeader("Content-Type", "application/json"));

        assertThat(resolver.resolveFeatureUrl(server.url("/capabilities").toString(), DSP_IDS))
                .contains("https://connector.example.com/api/dsp");
    }

    @Test
    void emptyWhenNoMatchingFeatureAdvertised() throws Exception {
        var fcCapabilities = """
                {
                  "capabilities_info": {
                    "supported_versions": [ { "version": "v2.0.1", "supported_features": [ { "public": [
                      { "feature": "Catalog", "id": "catalog", "url": "https://fc.example.com/api/catalog/v1alpha/catalog/query" }
                    ] } ] } ]
                  }
                }
                """;
        assertThat(resolver.findFeatureUrl(mapper.readTree(fcCapabilities).path("capabilities_info"), DSP_IDS)).isEmpty();
    }

    @Test
    void emptyOnHttpError() {
        server.enqueue(new MockResponse().setResponseCode(404));

        assertThat(resolver.resolveFeatureUrl(server.url("/capabilities").toString(), DSP_IDS)).isEmpty();
    }

    @Test
    void emptyOnNonJsonBody() {
        server.enqueue(new MockResponse().setBody("<html>not a capabilities endpoint</html>"));

        assertThat(resolver.resolveFeatureUrl(server.url("/capabilities").toString(), DSP_IDS)).isEmpty();
    }

    @Test
    void emptyOnUnreachableHost() {
        assertThat(resolver.resolveFeatureUrl("http://localhost:1/capabilities", DSP_IDS)).isEmpty();
    }

    /** The PR does not validate capability_url: several parties are registered as 'host/capabilities'. */
    @Test
    void assumesHttpsWhenRegisteredCapabilityUrlHasNoScheme() {
        server.enqueue(new MockResponse().setBody(CAPABILITIES_INFO).addHeader("Content-Type", "application/json"));
        var schemeless = server.getHostName() + ":" + server.getPort() + "/capabilities";

        // https against a plaintext MockWebServer fails the handshake, but reaching the request at all
        // proves the scheme-less URL no longer blows up in OkHttp's builder before any I/O happens
        assertThat(resolver.resolveFeatureUrl(schemeless, DSP_IDS)).isEmpty();
        assertThat(resolver.resolveFeatureUrl("http://" + schemeless, DSP_IDS))
                .contains("https://connector.example.com/api/dsp");
    }

    @Test
    void emptyOnMalformedCapabilityUrl() {
        assertThat(resolver.resolveFeatureUrl("ht!tp://not a url", DSP_IDS)).isEmpty();
        assertThat(resolver.resolveFeatureUrl("", DSP_IDS)).isEmpty();
    }
}
