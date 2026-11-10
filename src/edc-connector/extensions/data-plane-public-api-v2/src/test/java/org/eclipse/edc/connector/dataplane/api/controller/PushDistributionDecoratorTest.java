package org.eclipse.edc.connector.dataplane.api.controller;

import org.eclipse.edc.connector.dataplane.http.spi.HttpDataAddress;
import org.eclipse.edc.connector.dataplane.http.spi.HttpRequestParams;
import org.eclipse.edc.spi.types.domain.DataAddress;
import org.eclipse.edc.spi.types.domain.transfer.DataFlowStartMessage;
import org.eclipse.edc.spi.types.domain.transfer.FlowType;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

class PushDistributionDecoratorTest {

    private static final String URLS = "{\"items\":\"http://src/items\",\"meta\":\"http://src/meta\"}";

    @Test
    void selectedIdReplacesBaseUrl() {
        assertThat(run(FlowType.PUSH, "meta", null)).isEqualTo("http://src/meta");
        assertThat(run(FlowType.PUSH, "items", "false")).isEqualTo("http://src/items");
    }

    @Test
    void selectionStoredAsFullIriIsRead() {
        var destination = DataAddress.Builder.newInstance().type("HttpData")
                .property(EDC_NAMESPACE + "selectedDistribution", "items").build();

        assertThat(url(FlowType.PUSH, destination, null)).isEqualTo("http://src/items");
    }

    @Test
    void noSelectionKeepsBaseUrlWhenDownloadable() {
        assertThat(run(FlowType.PUSH, null, null)).isEqualTo("http://src/base");
        assertThat(run(FlowType.PUSH, null, "true")).isEqualTo("http://src/base");
    }

    @Test
    void noSelectionFailsWhenBaseUrlNotDownloadable() {
        assertThatThrownBy(() -> run(FlowType.PUSH, null, "false"))
                .hasMessageContaining("selectedDistribution").hasMessageContaining("items");
    }

    @Test
    void unknownOrMalformedIdFails() {
        assertThatThrownBy(() -> run(FlowType.PUSH, "nope", null)).hasMessageContaining("Unknown distribution 'nope'");
        assertThatThrownBy(() -> run(FlowType.PUSH, "../x", "false")).hasMessageContaining("invalid id");
    }

    @Test
    void pullIsLeftAlone() {
        assertThat(run(FlowType.PULL, "nope", "false")).isEqualTo("http://src/base");
    }

    private static String run(FlowType type, String selected, String downloadable) {
        var destination = DataAddress.Builder.newInstance().type("HttpData");
        if (selected != null) {
            destination.property("selectedDistribution", selected);
        }
        return url(type, destination.build(), downloadable);
    }

    private static String url(FlowType type, DataAddress destination, String downloadable) {
        var source = DataAddress.Builder.newInstance().type("HttpData")
                .property("baseUrl", "http://src/base").property("distributionUrls", URLS);
        if (downloadable != null) {
            source.property("baseUrlDownloadable", downloadable);
        }
        var request = DataFlowStartMessage.Builder.newInstance().processId("p").flowType(type)
                .sourceDataAddress(source.build()).destinationDataAddress(destination).build();
        var params = HttpRequestParams.Builder.newInstance().baseUrl("http://src/base").method("GET");
        new PushDistributionDecorator().decorate(request,
                HttpDataAddress.Builder.newInstance().copyFrom(request.getSourceDataAddress()).build(), params);
        return params.build().getBaseUrl();
    }
}
