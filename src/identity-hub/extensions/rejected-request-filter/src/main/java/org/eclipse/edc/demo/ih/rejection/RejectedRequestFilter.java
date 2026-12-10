package org.eclipse.edc.demo.ih.rejection;

import jakarta.json.Json;
import jakarta.json.JsonObject;
import jakarta.json.JsonValue;
import jakarta.json.stream.JsonParsingException;
import jakarta.ws.rs.container.ContainerRequestContext;
import jakarta.ws.rs.container.ContainerRequestFilter;
import jakarta.ws.rs.core.Response;
import jakarta.ws.rs.ext.Provider;
import org.eclipse.edc.identityhub.protocols.dcp.spi.DcpIssuerTokenVerifier;
import org.eclipse.edc.identityhub.spi.credential.request.store.HolderCredentialRequestStore;
import org.eclipse.edc.identityhub.spi.participantcontext.IdentityHubParticipantContextService;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.util.regex.Pattern;

/**
 * IH 0.17's Storage API ignores the status of a CredentialMessage, so an issuer's rejection (empty credentials) ends
 * the holder request as ISSUED. This filter takes a REJECTED message before the controller does, after the same
 * issuer token check, and ends the request in ERROR with the issuer's reason. The store's save needs the caller's
 * transaction, without one the update is never committed. Anything it cannot attribute to a
 * request of the addressed participant context goes on to the controller unchanged.
 */
@Provider
public class RejectedRequestFilter implements ContainerRequestFilter {

    private static final Pattern STORE_PATH = Pattern.compile(".*/participants/([^/]+)/credentials/?");
    private static final String BEARER = "Bearer ";

    private final HolderCredentialRequestStore requestStore;
    private final DcpIssuerTokenVerifier issuerTokenVerifier;
    private final IdentityHubParticipantContextService participantContextService;
    private final TransactionContext transactionContext;
    private final Monitor monitor;

    public RejectedRequestFilter(HolderCredentialRequestStore requestStore, DcpIssuerTokenVerifier issuerTokenVerifier,
                                 IdentityHubParticipantContextService participantContextService,
                                 TransactionContext transactionContext, Monitor monitor) {
        this.requestStore = requestStore;
        this.issuerTokenVerifier = issuerTokenVerifier;
        this.participantContextService = participantContextService;
        this.transactionContext = transactionContext;
        this.monitor = monitor;
    }

    @Override
    public void filter(ContainerRequestContext request) throws IOException {
        var path = STORE_PATH.matcher(request.getUriInfo().getPath());
        if (!"POST".equals(request.getMethod()) || !path.matches()) {
            return;
        }
        var body = request.getEntityStream().readAllBytes();
        request.setEntityStream(new ByteArrayInputStream(body));

        var message = parse(body);
        if (message == null || !"REJECTED".equals(string(message, "status"))) {
            return;
        }
        var authorization = request.getHeaderString("Authorization");
        var context = participantContextService.getParticipantContext(path.group(1));
        if (authorization == null || !authorization.startsWith(BEARER) || context.failed()) {
            return;
        }
        var token = issuerTokenVerifier.verify(context.getContent(), authorization.substring(BEARER.length()).trim());
        var holderPid = string(message, "holderPid");
        var holderRequest = holderPid == null ? null : requestStore.findById(holderPid);
        if (token.failed() || holderRequest == null || !path.group(1).equals(holderRequest.getParticipantContextId())) {
            return;
        }
        if (!holderRequest.getIssuerDid().equals(token.getContent().getStringClaim("iss"))) {
            request.abortWith(Response.status(Response.Status.FORBIDDEN).build());
            return;
        }

        var reason = string(message, "rejectionReason");
        holderRequest.transitionError(reason == null ? "Rejected by the issuer without a reason" : reason);
        var saved = transactionContext.execute(() -> requestStore.save(holderRequest));
        if (saved.failed()) {
            monitor.warning("Could not record the rejection of credential request %s: %s".formatted(holderPid, saved.getFailureDetail()));
            request.abortWith(Response.status(Response.Status.SERVICE_UNAVAILABLE).build());
            return;
        }
        monitor.warning("Credential request %s was rejected by %s: %s".formatted(holderPid, holderRequest.getIssuerDid(), reason));
        request.abortWith(Response.ok().build());
    }

    private static JsonObject parse(byte[] body) {
        try (var reader = Json.createReader(new StringReader(new String(body, StandardCharsets.UTF_8)))) {
            var value = reader.readValue();
            return value.getValueType() == JsonValue.ValueType.OBJECT ? value.asJsonObject() : null;
        } catch (JsonParsingException e) {
            return null;
        }
    }

    private static String string(JsonObject object, String key) {
        var value = object.get(key);
        return value != null && value.getValueType() == JsonValue.ValueType.STRING ? object.getString(key) : null;
    }
}
