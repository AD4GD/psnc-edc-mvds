package org.eclipse.edc.connector.dataplane.api.controller;

import org.eclipse.edc.spi.types.domain.DataAddress;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.connector.dataplane.spi.schema.DataFlowRequestSchema.QUERY_PARAMS;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class DataFlowRequestSupplierTest {

    private static final String URLS = "{\"items\":\"http://src/items?collection=ASA&limit=10\"}";

    @Test
    void addsTheRequestParametersToTheDistributionQuery() {
        assertThat(query("distributions/items", "limit=99&page=2", "true"))
                .isEqualTo("collection=ASA&limit=10&page=2");
    }

    @Test
    void keepsTheDistributionQueryWithoutRequestParameters() {
        assertThat(query("distributions/items", "", "true")).isEqualTo("collection=ASA&limit=10");
    }

    @Test
    void usesTheRequestParametersWhenTheUrlHasNone() {
        assertThat(query("", "page=2", "true")).isEqualTo("page=2");
    }

    @Test
    void appliesTheSameRuleToTheBaseUrl() {
        assertThat(query("", "limit=99&page=2", "true", "http://src/base?limit=5")).isEqualTo("limit=5&page=2");
    }

    @Test
    void leavesTheRequestAloneWithoutProxyQueryParams() {
        assertThat(query("distributions/items", "page=2", "false")).isEqualTo("page=2");
    }

    private static String query(String path, String requestQuery, String proxyQueryParams) {
        return query(path, requestQuery, proxyQueryParams, "http://src/base");
    }

    private static String query(String path, String requestQuery, String proxyQueryParams, String baseUrl) {
        var context = mock(ContainerRequestContextApi.class);
        when(context.path()).thenReturn(path);
        when(context.method()).thenReturn("GET");
        when(context.queryParams()).thenReturn(requestQuery);
        var source = DataAddress.Builder.newInstance().type("HttpData").property("baseUrl", baseUrl)
                .property("distributionUrls", URLS).property("proxyQueryParams", proxyQueryParams).build();

        return new DataFlowRequestSupplier().apply(context, source).getProperties().get(QUERY_PARAMS);
    }
}
