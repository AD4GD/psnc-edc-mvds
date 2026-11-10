package org.eclipse.edc.connector.dataplane.api.controller;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.spi.types.domain.DataAddress;

import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Pattern;

import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

/**
 * Turns the request path under the EDR endpoint into the source to call: a distribution
 * ({@code distributions/<id>}), the base URL, or a custom path (only with proxyPath=true).
 * The conventions for consumers: dcat-distributions/README.md.
 */
final class DistributionSelector {

    static final String DISTRIBUTIONS = "distributions";
    private static final String BASE_URL = "baseUrl";
    private static final Pattern SCHEME = Pattern.compile("^[A-Za-z][A-Za-z0-9+.-]*:");
    private static final Pattern ID = Pattern.compile("^[A-Za-z0-9._~:-]{1,128}$");
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private DistributionSelector() {
    }

    /**
     * @param source data address the data plane reads from
     * @param path   path appended to its baseUrl (empty unless proxyPath applies)
     */
    record Selection(DataAddress source, String path) {
    }

    static class SelectionException extends RuntimeException {
        private final int status;

        SelectionException(int status, String message) {
            super(message);
            this.status = status;
        }

        int status() {
            return status;
        }
    }

    static Selection select(String path, DataAddress source) {
        var segments = Arrays.stream(path.split("/")).filter(s -> !s.isEmpty()).toArray(String[]::new);

        if (segments.length > 0 && DISTRIBUTIONS.equals(segments[0])) {
            return distribution(segments, source);
        }
        if (segments.length == 0) {
            if (!flag(source, "baseUrlDownloadable", true)) {
                throw new SelectionException(400, "Choose a distribution with /" + DISTRIBUTIONS + "/<id>; available: " + urls(source).keySet());
            }
            return new Selection(source, "");
        }
        if (!flag(source, "proxyPath", false) || !isRelative(path, segments)) {
            throw new SelectionException(404, "path not found");
        }
        return new Selection(source, path);
    }

    /**
     * PUSH: the distribution id comes from dataDestination.selectedDistribution.
     *
     * @return the URL to read from, or null to keep the baseUrl
     */
    static String pushUrl(String id, DataAddress source) {
        if (id == null) {
            if (!flag(source, "baseUrlDownloadable", true)) {
                throw new SelectionException(400, "Set dataDestination.selectedDistribution; available: " + urls(source).keySet());
            }
            return null;
        }
        var url = ID.matcher(id).matches() ? urls(source).get(id) : null;
        if (url == null) {
            var shown = ID.matcher(id).matches() ? "'" + id + "'" : "(invalid id)";
            throw new SelectionException(404, "Unknown distribution " + shown + "; available: " + urls(source).keySet());
        }
        return url;
    }

    private static Selection distribution(String[] segments, DataAddress source) {
        var url = segments.length == 2 ? urls(source).get(segments[1]) : null;
        if (url == null) {
            throw new SelectionException(404, segments.length > 2 ? "path not found" : "unknown distribution");
        }
        var properties = new HashMap<>(source.getProperties());
        properties.remove(BASE_URL);
        properties.remove(EDC_NAMESPACE + BASE_URL);
        properties.put(EDC_NAMESPACE + BASE_URL, url);
        return new Selection(DataAddress.Builder.newInstance().properties(properties).build(), "");
    }

    private static boolean isRelative(String path, String[] segments) {
        return !path.startsWith("/") && !path.contains("\\") && !SCHEME.matcher(path).find()
                && Arrays.stream(segments).noneMatch(s -> s.equals("..") || s.equals("."));
    }

    static boolean flag(DataAddress source, String key, boolean defaultValue) {
        var value = source.getStringProperty(key);
        return value == null ? defaultValue : Boolean.parseBoolean(value);
    }

    private static Map<String, String> urls(DataAddress source) {
        var json = source.getStringProperty("distributionUrls");
        if (json == null || json.isBlank()) {
            return Map.of();
        }
        try {
            return MAPPER.readValue(json, new TypeReference<>() { });
        } catch (Exception e) {
            return Map.of();
        }
    }
}
