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
 * Resolves feature URLs from a party's public iSHARE {@code /capabilities} endpoint
 * (<a href="https://dev.ishare.eu/version-2.0.1/ishare-satellite-role/capabilities">spec</a>).
 *
 * <p>The endpoint returns {@code {"capabilities_token": "<signed JWT>"}}; the token's
 * {@code capabilities_info} claim lists public features by id (e.g. {@code connector-dsp},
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
     * public feature whose id is in {@code featureIds} (lowercase). Never throws — unreachable
     * hosts and malformed documents resolve to empty.
     */
    public Optional<String> resolveFeatureUrl(String capabilityUrl, Set<String> featureIds) {
        return fetchCapabilitiesInfo(capabilityUrl).flatMap(info -> findFeatureUrl(info, featureIds));
    }

    /**
     * Fetch the capabilities document at {@code capabilityUrl} and return its {@code capabilities_info}
     * node (decoded from the signed {@code capabilities_token}, or read directly from an unsigned/plain
     * document). Callers can then read top-level claims (e.g. {@code participant_did}) or scan features
     * via {@link #findFeatureUrl}. Never throws — unreachable hosts / malformed documents resolve to empty.
     */
    public Optional<JsonNode> fetchCapabilitiesInfo(String capabilityUrl) {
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

                JsonNode capabilitiesInfo;
                var token = json.path("capabilities_token").asText(null);
                if (token != null && !token.isBlank()) {
                    capabilitiesInfo = JwtPayload.decode(token, mapper).path("capabilities_info");
                } else {
                    // tolerate unsigned/plain capabilities documents
                    capabilitiesInfo = json.has("capabilities_info") ? json.path("capabilities_info") : json;
                }
                return Optional.of(capabilitiesInfo);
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
     * Scan {@code supported_versions[].supported_features[].public[]} for the first feature whose
     * {@code id} matches one of {@code featureIds}.
     */
    public Optional<String> findFeatureUrl(JsonNode capabilitiesInfo, Set<String> featureIds) {
        for (var version : capabilitiesInfo.path("supported_versions")) {
            for (var featureGroup : version.path("supported_features")) {
                for (var feature : featureGroup.path("public")) {
                    var id = feature.path("id").asText("").toLowerCase(Locale.ROOT);
                    var url = feature.path("url").asText("");
                    if (featureIds.contains(id) && !url.isBlank()) {
                        return Optional.of(url);
                    }
                }
            }
        }
        return Optional.empty();
    }
}
