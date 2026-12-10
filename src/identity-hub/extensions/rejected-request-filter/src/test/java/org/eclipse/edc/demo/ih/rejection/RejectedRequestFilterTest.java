package org.eclipse.edc.demo.ih.rejection;

import jakarta.ws.rs.container.ContainerRequestContext;
import jakarta.ws.rs.core.Response;
import jakarta.ws.rs.core.UriInfo;
import org.eclipse.edc.identityhub.protocols.dcp.spi.DcpIssuerTokenVerifier;
import org.eclipse.edc.identityhub.spi.credential.request.model.HolderCredentialRequest;
import org.eclipse.edc.identityhub.spi.credential.request.store.HolderCredentialRequestStore;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.identityhub.spi.participantcontext.model.IdentityHubParticipantContext;
import org.eclipse.edc.spi.iam.ClaimToken;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.spi.result.ServiceResult;
import org.eclipse.edc.spi.result.StoreResult;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.ArgumentMatchers;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class RejectedRequestFilterTest {

    private static final String CONTEXT = "tenant-1";
    private static final String ISSUER = "did:web:issuer";
    private static final String REJECTED = """
            {"type":"CredentialMessage","status":"REJECTED","rejectionReason":"not a member","holderPid":"h-1","issuerPid":"i-1","credentials":[]}""";
    private static final String ISSUED = """
            {"type":"CredentialMessage","status":"ISSUED","holderPid":"h-1","issuerPid":"i-1","credentials":[]}""";

    private final HolderCredentialRequestStore store = mock();
    private final DcpIssuerTokenVerifier verifier = mock();
    private final IdentityHubParticipantContextService participants = mock();
    private final HolderCredentialRequest holderRequest = mock();
    private final ContainerRequestContext request = mock();
    private final TransactionContext transactions = mock();
    private final RejectedRequestFilter filter = new RejectedRequestFilter(store, verifier, participants, transactions, mock(Monitor.class));

    RejectedRequestFilterTest() {
        var uriInfo = mock(UriInfo.class);
        when(uriInfo.getPath()).thenReturn("/v1/participants/" + CONTEXT + "/credentials");
        when(request.getUriInfo()).thenReturn(uriInfo);
        when(request.getMethod()).thenReturn("POST");
        when(request.getHeaderString("Authorization")).thenReturn("Bearer token");
        when(participants.getParticipantContext(CONTEXT)).thenReturn(ServiceResult.success(mock(IdentityHubParticipantContext.class)));
        when(verifier.verify(any(IdentityHubParticipantContext.class), anyString()))
                .thenReturn(Result.success(ClaimToken.Builder.newInstance().claim("iss", ISSUER).build()));
        when(transactions.execute(ArgumentMatchers.<TransactionContext.ResultTransactionBlock<Object>>any()))
                .thenAnswer(call -> call.<TransactionContext.ResultTransactionBlock<Object>>getArgument(0).execute());
        when(store.findById("h-1")).thenReturn(holderRequest);
        when(store.save(any())).thenReturn(StoreResult.success());
        when(holderRequest.getParticipantContextId()).thenReturn(CONTEXT);
        when(holderRequest.getIssuerDid()).thenReturn(ISSUER);
    }

    @Test
    void rejectedMessage_endsTheRequestInErrorWithTheReasonAndSkipsTheController() throws IOException {
        send(REJECTED);

        verify(holderRequest).transitionError("not a member");
        verify(store).save(holderRequest);
        var response = abortedWith();
        assertThat(response.getStatus()).isEqualTo(200);
    }

    @Test
    void issuedMessage_goesToTheController() throws IOException {
        send(ISSUED);

        verify(request, never()).abortWith(any());
        verify(holderRequest, never()).transitionError(any());
    }

    @Test
    void rejectedMessageWithAnInvalidToken_goesToTheController() throws IOException {
        when(verifier.verify(any(IdentityHubParticipantContext.class), anyString())).thenReturn(Result.failure("bad signature"));

        send(REJECTED);

        verify(request, never()).abortWith(any());
        verify(holderRequest, never()).transitionError(any());
    }

    @Test
    void rejectedMessageForAnotherParticipantsRequest_goesToTheController() throws IOException {
        when(holderRequest.getParticipantContextId()).thenReturn("tenant-2");

        send(REJECTED);

        verify(request, never()).abortWith(any());
        verify(holderRequest, never()).transitionError(any());
    }

    @Test
    void rejectedMessageFromAnotherIssuer_isForbidden() throws IOException {
        when(holderRequest.getIssuerDid()).thenReturn("did:web:other-issuer");

        send(REJECTED);

        assertThat(abortedWith().getStatus()).isEqualTo(403);
        verify(holderRequest, never()).transitionError(any());
    }

    @Test
    void rejectedMessageWithoutAReason_stillEndsInError() throws IOException {
        send("""
                {"status":"REJECTED","holderPid":"h-1"}""");

        verify(holderRequest).transitionError("Rejected by the issuer without a reason");
    }

    @Test
    void failureToRecordTheRejection_isNeverLetThroughAsIssued() throws IOException {
        when(store.save(any())).thenReturn(StoreResult.generalError("db down"));

        send(REJECTED);

        assertThat(abortedWith().getStatus()).isEqualTo(503);
    }

    @Test
    void otherRequestsAndNonJsonBodies_goToTheController() throws IOException {
        when(request.getMethod()).thenReturn("GET");
        send(REJECTED);
        when(request.getMethod()).thenReturn("POST");
        send("not json");

        verify(request, never()).abortWith(any());
    }

    private void send(String body) throws IOException {
        when(request.getEntityStream()).thenReturn(new ByteArrayInputStream(body.getBytes(StandardCharsets.UTF_8)));
        filter.filter(request);
    }

    private Response abortedWith() {
        var captor = ArgumentCaptor.forClass(Response.class);
        verify(request).abortWith(captor.capture());
        return captor.getValue();
    }
}
