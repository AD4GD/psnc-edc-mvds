package pl.psnc.edc.extension.federatedcatalogs;

import com.sun.net.httpserver.HttpServer;
import org.eclipse.edc.web.spi.exception.BadGatewayException;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.net.InetSocketAddress;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CompletionException;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class FederatedCatalogsControllerTest {

    private final AtomicInteger calls = new AtomicInteger();
    private final FederatedCatalogsController controller =
            new FederatedCatalogsController(null, null, null, null, null, null, HttpClient.newHttpClient());
    private HttpServer server;
    private String base;

    @BeforeEach
    void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/dsp/.well-known/federated-catalog", exchange -> {
            calls.incrementAndGet();
            var body = "{\"participantId\":\"did:web:fc-ih:authority\",\"dsp\":\"https://fc.public/api/dsp/2025-1\"}"
                    .getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
        base = "http://127.0.0.1:" + server.getAddress().getPort();
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    @Test
    void describe_readsTheDidAndDspEndpointOnceFromTheCatalog() {
        var catalog = new FederatedCatalog("default", null, FederatedCatalog.DSP, base, null);

        var first = controller.describe(catalog).join();
        var second = controller.describe(catalog).join();

        assertThat(first).isEqualTo(new FederatedCatalogsController.DspTarget("did:web:fc-ih:authority", "https://fc.public/api/dsp/2025-1"));
        assertThat(second).isEqualTo(first);
        assertThat(calls).hasValue(1);
    }

    @Test
    void describe_failsWithAHintWhenTheCatalogPublishesNoDid() {
        var catalog = new FederatedCatalog("other", null, FederatedCatalog.DSP, base + "/elsewhere", null);

        assertThatThrownBy(() -> controller.describe(catalog).join())
                .isInstanceOf(CompletionException.class)
                .cause().isInstanceOf(BadGatewayException.class)
                .hasMessageContaining("does not publish its DID").hasMessageContaining("HTTP 404");
    }
}
