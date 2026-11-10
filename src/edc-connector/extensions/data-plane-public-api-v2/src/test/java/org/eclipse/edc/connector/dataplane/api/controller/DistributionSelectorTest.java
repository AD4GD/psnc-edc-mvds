package org.eclipse.edc.connector.dataplane.api.controller;

import org.eclipse.edc.spi.types.domain.DataAddress;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

class DistributionSelectorTest {

    private static final String URLS = "{\"items\":\"http://src/items\",\"meta\":\"http://src/meta\"}";

    @Test
    void selectsDistributionUrl() {
        var selection = DistributionSelector.select("distributions/meta", address("true", "false", URLS));

        assertThat(selection.source().getStringProperty("baseUrl")).isEqualTo("http://src/meta");
        assertThat(selection.path()).isEmpty();
    }

    @Test
    void replacesBaseUrlStoredAsFullIri() {
        var source = DataAddress.Builder.newInstance().type("HttpData")
                .property(EDC_NAMESPACE + "baseUrl", "http://src/base")
                .property(EDC_NAMESPACE + "distributionUrls", URLS).build();

        assertThat(DistributionSelector.select("distributions/items", source).source().getStringProperty("baseUrl"))
                .isEqualTo("http://src/items");
    }

    @Test
    void rejectsUnknownIdAndAnythingAfterTheId() {
        var source = address("true", "true", URLS);

        assertFails(404, "distributions/nope", source);
        assertFails(404, "distributions/items/x", source);
        assertFails(404, "distributions", source);
    }

    @Test
    void emptyPathUsesBaseUrlWhenDownloadable() {
        var source = address(null, null, null);

        var selection = DistributionSelector.select("", source);

        assertThat(selection.source()).isSameAs(source);
        assertThat(selection.path()).isEmpty();
    }

    @Test
    void emptyPathListsIdsWhenBaseUrlNotDownloadable() {
        assertThatThrownBy(() -> DistributionSelector.select("", address("false", "true", URLS)))
                .isInstanceOfSatisfying(DistributionSelector.SelectionException.class, e -> {
                    assertThat(e.status()).isEqualTo(400);
                    assertThat(e.getMessage()).contains("items", "meta");
                });
    }

    @Test
    void customPathNeedsProxyPath() {
        assertFails(404, "a/b", address("true", "false", null));
        assertFails(404, "a/b", address("true", null, null));
        assertThat(DistributionSelector.select("a/b", address("true", "true", null)).path()).isEqualTo("a/b");
    }

    @Test
    void customPathMustBeRelativeWithoutDotDot() {
        var source = address("true", "true", null);

        assertFails(404, "a/../b", source);
        assertFails(404, "../b", source);
        assertFails(404, "http://evil/x", source);
        assertFails(404, "//evil/x", source);
    }

    @Test
    void distributionsIsNeverACustomPath() {
        assertFails(404, "distributions/x", address("true", "true", null));
    }

    private static void assertFails(int status, String path, DataAddress source) {
        assertThatThrownBy(() -> DistributionSelector.select(path, source))
                .isInstanceOfSatisfying(DistributionSelector.SelectionException.class, e -> assertThat(e.status()).isEqualTo(status));
    }

    private static DataAddress address(String downloadable, String proxyPath, String urls) {
        var builder = DataAddress.Builder.newInstance().type("HttpData").property("baseUrl", "http://src/base");
        if (downloadable != null) {
            builder.property("baseUrlDownloadable", downloadable);
        }
        if (proxyPath != null) {
            builder.property("proxyPath", proxyPath);
        }
        if (urls != null) {
            builder.property("distributionUrls", urls);
        }
        return builder.build();
    }
}
