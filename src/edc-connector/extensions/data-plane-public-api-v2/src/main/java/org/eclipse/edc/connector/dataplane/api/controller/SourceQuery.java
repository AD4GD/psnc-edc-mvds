package org.eclipse.edc.connector.dataplane.api.controller;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.stream.Collectors;
import java.util.stream.Stream;

/**
 * The query of a source URL together with the one of the consumer's request. The stock pipeline replaces the first by
 * the second; here the provider's parameters are kept and win over a request parameter with the same name.
 */
final class SourceQuery {

    private SourceQuery() {
    }

    /** The query of the URL, without the leading '?' and the fragment; empty when there is none. */
    static String of(String url) {
        if (url == null) {
            return "";
        }
        var end = url.indexOf('#') < 0 ? url.length() : url.indexOf('#');
        var start = url.indexOf('?');
        return start < 0 || start > end ? "" : url.substring(start + 1, end);
    }

    static String merge(String providerQuery, String requestQuery) {
        var provider = pairs(providerQuery);
        var names = provider.stream().map(SourceQuery::name).collect(Collectors.toSet());
        var added = pairs(requestQuery).stream().filter(pair -> !names.contains(name(pair)));
        return Stream.concat(provider.stream(), added).collect(Collectors.joining("&"));
    }

    private static List<String> pairs(String query) {
        return query == null ? List.of() : Arrays.stream(query.split("&")).filter(pair -> !pair.isEmpty()).toList();
    }

    private static String name(String pair) {
        var eq = pair.indexOf('=');
        return URLDecoder.decode(eq < 0 ? pair : pair.substring(0, eq), StandardCharsets.UTF_8);
    }
}
