package com.psnc.mvds.ishare.capabilities;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.parties.JwtPayload;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.Locale;
import java.util.Optional;
import java.util.Set;

/**
 * Resolves service URLs from a party's public iSHARE v3.0 {@code /capabilities} endpoint
 * (<a href="https://dev.ishare.eu/all-roles-common-endpoints/capabilities">spec</a>).
 *
 * <p>The endpoint returns {@code {"capabilitiesToken": "<signed JWT>"}}; the token's
 * {@code capabilitiesInfo.publicServices} lists services by {@code identifier} (e.g. {@code connector-dsp},
 * {@code identity-hub-did} in the templates bundled with {@code ishare-capabilities}).
 */
public class CapabilitiesFeatureResolver {

    private final OkHttpClient httpClient;
    private final ObjectMapper mapper;
    private final Monitor monitor;

    public CapabilitiesFeatureResolver(OkHttpClient httpClient, ObjectMapper mapper, Monitor monitor) {
        this.httpClient = httpClient;
        this.mapper = mapper;
        this.monitor = monitor;
    }

    /**
     * Fetch the capabilities document at {@code capabilityUrl} and extract the URL of the first
     * public service whose identifier is in {@code featureIds} (lowercase). Never throws — unreachable
     * hosts and malformed documents resolve to empty.
     */
    public Optional<String> resolveFeatureUrl(String capabilityUrl, Set<String> featureIds) {
        return fetchCapabilities(capabilityUrl).flatMap(payload -> findFeatureUrl(payload, featureIds));
    }

    /**
     * Fetch the capabilities document at {@code capabilityUrl} and return the payload of its signed
     * {@code capabilitiesToken} (or the document itself when unsigned). Callers can then read top-level
     * claims (e.g. {@code participant_did}) or scan services via {@link #findFeatureUrl}. Never throws —
     * unreachable hosts / malformed documents resolve to empty.
     */
    public Optional<JsonNode> fetchCapabilities(String capabilityUrl) {
        var url = normalizeUrl(capabilityUrl);
        // Request building stays inside the try: a malformed capability_url (the PR does not validate
        // it) makes OkHttp's builder throw, and an unusable registration must degrade to "no feature
        // resolved" like an unreachable host, never abort the caller's refresh.
        try {
            Request request = new Request.Builder()
                    .url(url)
                    .get()
                    .header("Accept", "application/json")
                    .build();
            try (Response response = httpClient.newCall(request).execute()) {
                if (!response.isSuccessful()) {
                    monitor.debug("Capabilities fetch from %s returned status %d".formatted(url, response.code()));
                    return Optional.empty();
                }
                var body = response.body() != null ? response.body().string() : "";
                var json = mapper.readTree(body);

                var token = json.path("capabilitiesToken").asText(null);
                // tolerate unsigned/plain capabilities documents
                return Optional.of(token == null || token.isBlank() ? json : JwtPayload.decode(token, mapper));
            }
        } catch (Exception e) {
            monitor.debug("Capabilities fetch from %s failed: %s".formatted(url, e.getMessage()));
            return Optional.empty();
        }
    }

    /**
     * Capability URLs come straight from the PR, which accepts them unvalidated — several parties are
     * registered scheme-less ({@code host/capabilities}). Assume https for those instead of dropping
     * the party; anything else is passed through and validated by OkHttp.
     */
    private static String normalizeUrl(String capabilityUrl) {
        var trimmed = capabilityUrl == null ? "" : capabilityUrl.trim();
        if (trimmed.isBlank() || trimmed.contains("://")) {
            return trimmed;
        }
        return "https://" + trimmed;
    }

    /**
     * Scan {@code capabilitiesInfo.publicServices[]} of a capabilities payload for the first service
     * whose {@code identifier} matches one of {@code featureIds}.
     */
    public Optional<String> findFeatureUrl(JsonNode capabilities, Set<String> featureIds) {
        for (var service : capabilities.path("capabilitiesInfo").path("publicServices")) {
            var id = service.path("identifier").asText("").toLowerCase(Locale.ROOT);
            var url = service.path("endpointURL").asText("");
            if (featureIds.contains(id) && !url.isBlank()) {
                return Optional.of(url);
            }
        }
        return Optional.empty();
    }
}
