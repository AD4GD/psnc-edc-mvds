package com.psnc.mvds.ishare.did;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.Optional;
import java.util.Set;

/**
 * Resolves a party's dataspace DID (did:web) from its public iSHARE {@code /capabilities} endpoint.
 *
 * <p>Primary source is the top-level {@code participant_did} claim of {@code capabilities_info} (the
 * connector publishes its own {@code EDC_PARTICIPANT_ID} there — no second fetch and no
 * did:web→URL path derivation needed). For backward compatibility, if the claim is absent the
 * {@code identity-hub-did} feature is followed to a DID document whose {@code id} is then read.
 *
 * <p>This DID is the identity an EDC connector presents on DSP calls
 * ({@code ParticipantAgent.getIdentity()}) and the value the DCP token {@code aud} must carry, as
 * opposed to the party's iSHARE {@code party_id} (EORI / did:ishare) used for PR discovery. Both the
 * federated catalog crawl-target directory (audience of outbound catalog requests) and the connector
 * dataspace guard (inbound caller identity) need this mapping, so it lives in {@code ishare-core}.
 *
 * <p>Never throws — unreachable hosts, missing claim/feature, or malformed documents resolve to empty.
 */
public class DidResolver {

    /** Top-level {@code capabilities_info} claim carrying the party's dataspace DID (did:web). */
    private static final String PARTICIPANT_DID_CLAIM = "participant_did";

    private final CapabilitiesFeatureResolver capabilitiesResolver;
    private final OkHttpClient httpClient;
    private final ObjectMapper mapper;
    private final Monitor monitor;
    private final Set<String> didFeatureIds;

    public DidResolver(CapabilitiesFeatureResolver capabilitiesResolver,
                       OkHttpClient httpClient,
                       ObjectMapper mapper,
                       Monitor monitor,
                       Set<String> didFeatureIds) {
        this.capabilitiesResolver = capabilitiesResolver;
        this.httpClient = httpClient;
        this.mapper = mapper;
        this.monitor = monitor;
        this.didFeatureIds = Set.copyOf(didFeatureIds);
    }

    /**
     * capability_url → capabilities_info → {@code participant_did} claim (preferred), falling back to
     * the {@code identity-hub-did} feature → DID document → its {@code id}.
     */
    public Optional<String> resolveDid(String capabilityUrl) {
        if (capabilityUrl == null || capabilityUrl.isBlank()) {
            return Optional.empty();
        }
        return capabilitiesResolver.fetchCapabilitiesInfo(capabilityUrl).flatMap(this::didFrom);
    }

    private Optional<String> didFrom(JsonNode capabilitiesInfo) {
        var claim = capabilitiesInfo.path(PARTICIPANT_DID_CLAIM).asText("");
        if (!claim.isBlank()) {
            return Optional.of(claim);
        }
        // legacy: no participant_did claim — follow the identity-hub-did feature to the DID document
        return capabilitiesResolver.findFeatureUrl(capabilitiesInfo, didFeatureIds)
                .flatMap(this::fetchDidDocumentId);
    }

    private Optional<String> fetchDidDocumentId(String didDocumentUrl) {
        Request request = new Request.Builder()
                .url(didDocumentUrl)
                .get()
                .header("Accept", "application/json")
                .build();
        try (Response response = httpClient.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                monitor.debug("DID document fetch from %s returned status %d".formatted(didDocumentUrl, response.code()));
                return Optional.empty();
            }
            var body = response.body() != null ? response.body().string() : "";
            var id = mapper.readTree(body).path("id").asText("");
            return id.isBlank() ? Optional.empty() : Optional.of(id);
        } catch (Exception e) {
            monitor.debug("DID document fetch from %s failed: %s".formatted(didDocumentUrl, e.getMessage()));
            return Optional.empty();
        }
    }
}
