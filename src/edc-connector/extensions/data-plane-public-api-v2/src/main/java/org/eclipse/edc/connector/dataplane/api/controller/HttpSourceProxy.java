package org.eclipse.edc.connector.dataplane.api.controller;

import jakarta.ws.rs.core.Response;
import jakarta.ws.rs.core.StreamingOutput;
import okhttp3.Headers;
import org.eclipse.edc.connector.dataplane.http.params.HttpRequestFactory;
import org.eclipse.edc.connector.dataplane.http.spi.HttpRequestParamsProvider;
import org.eclipse.edc.http.spi.EdcHttpClient;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.types.domain.transfer.DataFlowStartMessage;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import static org.eclipse.edc.connector.dataplane.spi.schema.DataFlowRequestSchema.METHOD;

/**
 * Serves a PULL request from an HttpData source with the source's status and the headers that ranges, conditional
 * requests and downloads need; the stock pipeline answers 200 with the content type only. See the README.
 */
public final class HttpSourceProxy {

    static final Set<String> REQUEST_HEADERS = Set.of(
            "range", "if-range", "if-match", "if-none-match", "if-modified-since", "if-unmodified-since",
            "accept", "accept-language");
    static final Set<String> RESPONSE_HEADERS = Set.of(
            "content-type", "content-length", "content-range", "accept-ranges", "etag", "last-modified",
            "content-disposition", "content-language", "cache-control", "expires");
    private static final Set<Integer> PASSED_ERRORS = Set.of(304, 412, 416);
    private static final String DEFAULT_CONTENT_TYPE = "application/octet-stream";
    private static final String HEAD = "HEAD";

    private final HttpRequestParamsProvider paramsProvider;
    private final EdcHttpClient httpClient;
    private final Monitor monitor;
    private final HttpRequestFactory requestFactory = new HttpRequestFactory();

    public HttpSourceProxy(HttpRequestParamsProvider paramsProvider, EdcHttpClient httpClient, Monitor monitor) {
        this.paramsProvider = paramsProvider;
        this.httpClient = httpClient;
        this.monitor = monitor;
    }

    /** The response to the client, or null when the source answered with a status that is not passed on. */
    Response forward(DataFlowStartMessage message, Map<String, String> clientHeaders, List<String> errors) {
        var params = paramsProvider.provideSourceParams(message);
        var request = requestFactory.toRequest(params).newBuilder();
        forwardedHeaders(clientHeaders, params.getHeaders()).forEach(request::header);

        okhttp3.Response source;
        try {
            source = httpClient.execute(request.build());
        } catch (IOException e) {
            // the exception names the source's host, which the consumer must not learn
            monitor.warning("Data source of process %s not reachable: %s".formatted(message.getProcessId(), e));
            errors.add("The data source could not be reached.");
            return null;
        }
        if (!passes(source.code())) {
            errors.add("Received code transferring HTTP data: %d - %s.".formatted(source.code(), source.message()));
            source.close();
            return null;
        }
        var contentType = source.header("Content-Type");
        var response = Response.status(source.code()).type(contentType != null ? contentType : DEFAULT_CONTENT_TYPE);
        responseHeaders(source.headers()).forEach((name, value) -> {
            if (!lower(name).equals("content-type")) {
                response.header(name, value);
            }
        });
        var body = source.body();
        if (HEAD.equalsIgnoreCase(message.getProperties().get(METHOD))) {
            // JAX-RS writes no entity for HEAD, so the source's body would never be read or closed
            source.close();
        } else if (body == null || !isSuccess(source.code())) {
            source.close();
            // not the source's error page, which may name its paths; and without an entity Jetty sends its own
            // page in place of the whole response, Content-Range included
            response.entity(new byte[0]);
        } else {
            response.entity((StreamingOutput) output -> {
                try (source) {
                    body.byteStream().transferTo(output);
                }
            });
        }
        return response.build();
    }

    /** Allowed client headers; a header the DataAddress sets itself (auth, additional headers) is never overridden. */
    static Map<String, String> forwardedHeaders(Map<String, String> clientHeaders, Map<String, String> sourceHeaders) {
        var taken = sourceHeaders.keySet().stream().map(HttpSourceProxy::lower).collect(Collectors.toSet());
        var forwarded = new LinkedHashMap<String, String>();
        clientHeaders.forEach((name, value) -> {
            if (REQUEST_HEADERS.contains(lower(name)) && !taken.contains(lower(name))) {
                forwarded.put(name, value);
            }
        });
        // otherwise okhttp asks for gzip and unpacks it, dropping Content-Length (the consumer's progress) and
        // breaking ranges, which apply to the packed body; the answer to the consumer was never compressed anyway
        if (!taken.contains("accept-encoding")) {
            forwarded.put("Accept-Encoding", "identity");
        }
        return forwarded;
    }

    static Map<String, String> responseHeaders(Headers headers) {
        var passed = new LinkedHashMap<String, String>();
        headers.names().stream()
                .filter(name -> RESPONSE_HEADERS.contains(lower(name)))
                .forEach(name -> passed.put(name, headers.get(name)));
        return passed;
    }

    static boolean passes(int code) {
        return isSuccess(code) || PASSED_ERRORS.contains(code);
    }

    private static boolean isSuccess(int code) {
        return code >= 200 && code < 300;
    }

    private static String lower(String name) {
        return name.toLowerCase(Locale.ROOT);
    }
}
