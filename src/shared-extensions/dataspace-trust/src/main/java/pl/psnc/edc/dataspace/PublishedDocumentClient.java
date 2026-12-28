package pl.psnc.edc.dataspace;

import org.eclipse.edc.spi.result.Result;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;

/** Reads what a data space publishes: its description, usually from the Data Space Hub, and its credential schemas. */
class PublishedDocumentClient {

    private static final int MAX_BYTES = 1024 * 1024;
    private static final Duration TIMEOUT = Duration.ofSeconds(10);

    // redirects stay off: the admin approves what this very URL says
    private final HttpClient httpClient = HttpClient.newBuilder().connectTimeout(TIMEOUT).build();
    private final boolean httpAllowed;

    PublishedDocumentClient(boolean httpAllowed) {
        this.httpAllowed = httpAllowed;
    }

    Result<DataspaceDescription> fetch(String url) {
        return read(url).compose(DataspaceDescription::parse).map(description -> new DataspaceDescription(description.dataspaceId(),
                description.catalogRole(), description.trustedIssuers(), url.trim()));
    }

    Result<String> read(String url) {
        URI uri;
        try {
            uri = URI.create(url == null ? "" : url.trim());
        } catch (IllegalArgumentException e) {
            return Result.failure("not a URL");
        }
        if (uri.getHost() == null || !("https".equals(uri.getScheme()) || httpAllowed && "http".equals(uri.getScheme()))) {
            return Result.failure(httpAllowed ? "an http(s) URL is needed" : "an https URL is needed");
        }
        try {
            var request = HttpRequest.newBuilder(uri).timeout(TIMEOUT).header("Accept", "application/json").build();
            var response = httpClient.send(request, HttpResponse.BodyHandlers.ofInputStream());
            try (var body = response.body()) {
                if (response.statusCode() != 200) {
                    return Result.failure("the address answered %d".formatted(response.statusCode()));
                }
                var bytes = body.readNBytes(MAX_BYTES + 1);
                return bytes.length > MAX_BYTES ? Result.failure("the answer is too long")
                        : Result.success(new String(bytes, StandardCharsets.UTF_8));
            }
        } catch (IOException e) {
            return Result.failure("the address does not answer");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return Result.failure("interrupted");
        }
    }
}
