package com.psnc.connector.policy.transfer;

import org.eclipse.edc.connector.controlplane.transfer.spi.event.TransferProcessTerminated;
import org.eclipse.edc.connector.dataplane.spi.iam.DataPlaneAccessTokenService;
import org.eclipse.edc.spi.event.EventEnvelope;
import org.junit.jupiter.api.Test;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

class AccessEndsWithTransferTest {

    private final DataPlaneAccessTokenService accessTokens = mock();
    private final AccessEndsWithTransfer subscriber = new AccessEndsWithTransfer(accessTokens);

    @Test
    void revokesTheTokenAProviderIssued() {
        subscriber.on(terminated("PROVIDER"));

        verify(accessTokens).revoke(eq("transfer-1"), any());
    }

    @Test
    void leavesTheConsumersSideAlone() {
        subscriber.on(terminated("CONSUMER"));

        verifyNoInteractions(accessTokens);
    }

    @SuppressWarnings("unchecked")
    private static EventEnvelope<TransferProcessTerminated> terminated(String type) {
        var payload = TransferProcessTerminated.Builder.newInstance().transferProcessId("transfer-1").type(type).reason("suspended")
                .assetId("asset-1").contractId("agreement-1").participantContextId("provider").protocol("dsp").build();
        return EventEnvelope.Builder.newInstance().id("event-1").at(1).payload(payload).build();
    }
}
