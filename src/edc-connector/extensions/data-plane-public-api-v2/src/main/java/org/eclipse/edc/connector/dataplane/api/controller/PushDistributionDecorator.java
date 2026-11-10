package org.eclipse.edc.connector.dataplane.api.controller;

import org.eclipse.edc.connector.dataplane.http.spi.HttpDataAddress;
import org.eclipse.edc.connector.dataplane.http.spi.HttpParamsDecorator;
import org.eclipse.edc.connector.dataplane.http.spi.HttpRequestParams;
import org.eclipse.edc.spi.types.domain.transfer.DataFlowStartMessage;
import org.eclipse.edc.spi.types.domain.transfer.FlowType;

/**
 * Points a PUSH transfer at the distribution named in dataDestination.selectedDistribution.
 * Throwing here fails the flow start; the message becomes the transfer error. Conventions: dcat-distributions/README.md.
 */
public class PushDistributionDecorator implements HttpParamsDecorator {

    static final String SELECTED_DISTRIBUTION = "selectedDistribution";

    @Override
    public HttpRequestParams.Builder decorate(DataFlowStartMessage request, HttpDataAddress address, HttpRequestParams.Builder params) {
        if (request.getFlowType() != FlowType.PUSH) {
            return params;
        }
        var id = request.getDestinationDataAddress().getStringProperty(SELECTED_DISTRIBUTION);
        var url = DistributionSelector.pushUrl(id, request.getSourceDataAddress());
        return url == null ? params : params.baseUrl(url);
    }
}
