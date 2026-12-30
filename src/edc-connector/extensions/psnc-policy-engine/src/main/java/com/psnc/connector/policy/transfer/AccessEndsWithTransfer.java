package com.psnc.connector.policy.transfer;

import org.eclipse.edc.connector.controlplane.transfer.spi.event.TransferProcessTerminated;
import org.eclipse.edc.connector.dataplane.spi.iam.DataPlaneAccessTokenService;
import org.eclipse.edc.spi.event.Event;
import org.eclipse.edc.spi.event.EventEnvelope;
import org.eclipse.edc.spi.event.EventSubscriber;

/**
 * Revokes the access token of a terminated transfer. The data plane does this itself, except for transfers from before
 * data flows were stored in the database: it no longer knows them after a restart, although their tokens remain valid.
 */
class AccessEndsWithTransfer implements EventSubscriber {

    private static final String PROVIDER = "PROVIDER";

    private final DataPlaneAccessTokenService accessTokens;

    AccessEndsWithTransfer(DataPlaneAccessTokenService accessTokens) {
        this.accessTokens = accessTokens;
    }

    @Override
    public <E extends Event> void on(EventEnvelope<E> envelope) {
        if (envelope.getPayload() instanceof TransferProcessTerminated terminated && PROVIDER.equals(terminated.getType())) {
            accessTokens.revoke(terminated.getTransferProcessId(), terminated.getReason()); // fails when it is already revoked
        }
    }
}
