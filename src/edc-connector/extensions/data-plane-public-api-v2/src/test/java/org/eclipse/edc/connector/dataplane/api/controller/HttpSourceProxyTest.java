package org.eclipse.edc.connector.dataplane.api.controller;

import okhttp3.Headers;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class HttpSourceProxyTest {

    @Test
    void forwardsAllowedClientHeadersOnly() {
        var client = Map.of("Range", "bytes=0-9", "If-None-Match", "\"abc\"", "Authorization", "edr-token",
                "Cookie", "c=1", "X-Forwarded-For", "10.0.0.1", "Host", "provider", "Accept-Encoding", "br");

        assertThat(HttpSourceProxy.forwardedHeaders(client, Map.of()))
                .containsOnlyKeys("Range", "If-None-Match", "Accept-Encoding")
                .containsEntry("Accept-Encoding", "identity");
    }

    @Test
    void dataAddressHeadersWin() {
        var client = Map.of("accept", "text/csv", "Range", "bytes=0-9");

        assertThat(HttpSourceProxy.forwardedHeaders(client, Map.of("Accept", "application/json")))
                .containsOnlyKeys("Range", "Accept-Encoding");
    }

    @Test
    void alwaysAsksForAnUncompressedBodySoTheLengthIsKept() {
        assertThat(HttpSourceProxy.forwardedHeaders(Map.of("Accept", "text/csv"), Map.of()))
                .containsOnlyKeys("Accept", "Accept-Encoding")
                .containsEntry("Accept-Encoding", "identity");
    }

    @Test
    void passesRangeAndCacheHeadersBack() {
        var source = Headers.of("Content-Range", "bytes 0-9/100", "Content-Length", "10", "ETag", "\"abc\"",
                "Set-Cookie", "s=1", "Server", "nginx", "Location", "http://internal/source");

        assertThat(HttpSourceProxy.responseHeaders(source)).containsOnlyKeys("Content-Range", "Content-Length", "ETag");
    }

    @Test
    void passesSuccessAndTheStatusesOfRangesAndConditions() {
        assertThat(HttpSourceProxy.passes(200)).isTrue();
        assertThat(HttpSourceProxy.passes(206)).isTrue();
        assertThat(HttpSourceProxy.passes(304)).isTrue();
        assertThat(HttpSourceProxy.passes(412)).isTrue();
        assertThat(HttpSourceProxy.passes(416)).isTrue();
        assertThat(HttpSourceProxy.passes(302)).isFalse();
        assertThat(HttpSourceProxy.passes(404)).isFalse();
        assertThat(HttpSourceProxy.passes(500)).isFalse();
    }
}
