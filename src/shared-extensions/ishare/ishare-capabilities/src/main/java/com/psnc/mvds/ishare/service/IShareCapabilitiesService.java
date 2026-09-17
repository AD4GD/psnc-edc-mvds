package com.psnc.mvds.ishare.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.nimbusds.jwt.JWTClaimsSet;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Date;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Builds and signs the iSHARE {@code /capabilities} token.
 *
 * <p>The {@code capabilities_info} payload (features, ids, descriptions, roles, versions) is the
 * dataspace-authority-defined format and is read from a template. The template can be provided as
 * an external file (configurable path) or, if none is configured/found, from the bundled default
 * resource. These placeholders are injected:
 * <ul>
 *     <li>{@code {{BASE_URL}}} — the connector's own public base URL (scheme://host[:port]) resolved per request</li>
 *     <li>{@code {{DASHBOARD_URL}}}, {@code {{KEYCLOAK_URL}}}, {@code {{IDENTITYHUB_URL}}} — base URLs of
 *         external services; each falls back to {@code {{BASE_URL}}} when not configured</li>
 *     <li>{@code {{PARTY_ID}}} — the participant's iSHARE id (also used as iss/sub)</li>
 *     <li>{@code {{PARTICIPANT_DID}}} — the participant's dataspace DID (did:web, i.e. its
 *         {@code EDC_PARTICIPANT_ID}); consumers use it as the DCP token audience when crawling
 *         or as the expected caller identity</li>
 *     <li>{@code {{DID_DOCUMENT_PATH}}} — the DID document path derived from {@code {{PARTICIPANT_DID}}}
 *         per the did:web spec ({@code did:web:host:seg} → {@code /seg/did.json}, host-only →
 *         {@code /.well-known/did.json}); combined with {@code {{IDENTITYHUB_URL}}} it yields the
 *         resolvable DID document URL of a path-qualified did:web (not {@code /.well-known})</li>
 * </ul>
 *
 * <p>The dynamic JWT claims ({@code iss}, {@code sub}, {@code jti}, {@code iat}, {@code nbf},
 * {@code exp}) are added here and the token is signed via {@link IShareTokenService#signClaims}.
 */
public class IShareCapabilitiesService {

    private static final String DEFAULT_TEMPLATE_RESOURCE = "capabilities-template-connector.json";
    private static final String PLACEHOLDER_BASE_URL = "{{BASE_URL}}";
    private static final String PLACEHOLDER_DASHBOARD_URL = "{{DASHBOARD_URL}}";
    private static final String PLACEHOLDER_KEYCLOAK_URL = "{{KEYCLOAK_URL}}";
    private static final String PLACEHOLDER_IDENTITYHUB_URL = "{{IDENTITYHUB_URL}}";
    private static final String PLACEHOLDER_PARTY_ID = "{{PARTY_ID}}";
    private static final String PLACEHOLDER_PARTICIPANT_DID = "{{PARTICIPANT_DID}}";
    private static final String PLACEHOLDER_DID_DOCUMENT_PATH = "{{DID_DOCUMENT_PATH}}";
    private static final String WELL_KNOWN_DID_PATH = "/.well-known/did.json";

    private final String templateFilePath;
    private final String templateResourceName;
    private final String partyId;
    private final String participantDid;
    private final long tokenValiditySeconds;
    // Base URLs of external services (nullable). When unset, they fall back to the request base URL,
    // which is correct for single-gateway / localhost deployments.
    private final String dashboardUrl;
    private final String keycloakUrl;
    private final String identityHubUrl;
    private final IShareTokenService tokenService;
    private final Monitor monitor;
    private final ObjectMapper objectMapper;

    public IShareCapabilitiesService(
            String templateFilePath,
            String templateResourceName,
            String partyId,
            String participantDid,
            long tokenValiditySeconds,
            String dashboardUrl,
            String keycloakUrl,
            String identityHubUrl,
            IShareTokenService tokenService,
            Monitor monitor,
            ObjectMapper objectMapper) {
        this.templateFilePath = templateFilePath;
        this.templateResourceName = (templateResourceName == null || templateResourceName.isBlank())
                ? DEFAULT_TEMPLATE_RESOURCE
                : templateResourceName;
        this.partyId = partyId;
        this.participantDid = participantDid;
        this.tokenValiditySeconds = tokenValiditySeconds;
        this.dashboardUrl = dashboardUrl;
        this.keycloakUrl = keycloakUrl;
        this.identityHubUrl = identityHubUrl;
        this.tokenService = tokenService;
        this.monitor = monitor;
        this.objectMapper = objectMapper;
    }

    /**
     * Generate a signed capabilities token as returned by the iSHARE {@code /capabilities} endpoint.
     * Currently only public capabilities are exposed (no access token handling, so no {@code aud}
     * claim and no restricted/private features).
     *
     * @param baseUrl public base URL (scheme://host[:port]) the feature URLs are built against —
     *                resolved per request from {@code X-Forwarded-*} headers or the request host,
     *                substituted for {@code {{BASE_URL}}} in the template.
     * @return a serialized signed JWT, or a failure with the reason
     */
    public Result<String> generateCapabilitiesToken(String baseUrl) {
        // 1. Load raw template (external file override, otherwise bundled default)
        Result<String> templateResult = loadTemplate();
        if (templateResult.failed()) {
            return Result.failure(templateResult.getFailureMessages());
        }

        // 2. Substitute placeholders. {{BASE_URL}} is the connector's own (request-derived) host;
        // external-service placeholders use their configured base URL, falling back to {{BASE_URL}}.
        String base = baseUrl == null ? "" : baseUrl;
        String rendered = templateResult.getContent()
                .replace(PLACEHOLDER_BASE_URL, base)
                .replace(PLACEHOLDER_DASHBOARD_URL, orElse(dashboardUrl, base))
                .replace(PLACEHOLDER_KEYCLOAK_URL, orElse(keycloakUrl, base))
                .replace(PLACEHOLDER_IDENTITYHUB_URL, orElse(identityHubUrl, base))
                .replace(PLACEHOLDER_PARTY_ID, partyId == null ? "" : partyId)
                .replace(PLACEHOLDER_PARTICIPANT_DID, participantDid == null ? "" : participantDid)
                .replace(PLACEHOLDER_DID_DOCUMENT_PATH, didDocumentPath(participantDid));

        // 3. Parse into the capabilities_info object
        Map<String, Object> capabilitiesInfo;
        try {
            capabilitiesInfo = objectMapper.readValue(rendered, new TypeReference<Map<String, Object>>() {});
        } catch (Exception e) {
            String msg = "Failed to parse capabilities template as JSON: " + e.getMessage();
            monitor.severe(msg, e);
            return Result.failure(msg);
        }

        // 4. Defensive: strip any restricted/private features (public-only mode)
        stripPrivateFeatures(capabilitiesInfo);

        // 5. Build the dynamic JWT claims and sign
        long now = System.currentTimeMillis() / 1000;
        JWTClaimsSet claimsSet = new JWTClaimsSet.Builder()
                .issuer(partyId)
                .subject(partyId)
                .jwtID(UUID.randomUUID().toString())
                .issueTime(new Date(now * 1000))
                .notBeforeTime(new Date(now * 1000))
                .expirationTime(new Date((now + tokenValiditySeconds) * 1000))
                .claim("capabilities_info", capabilitiesInfo)
                .build();

        return tokenService.signClaims(claimsSet);
    }

    /** Returns {@code value} if non-blank, otherwise {@code fallback}. */
    private static String orElse(String value, String fallback) {
        return (value == null || value.isBlank()) ? fallback : value;
    }

    /**
     * Derive the DID-document path (to be appended to {@code {{IDENTITYHUB_URL}}}) from a did:web, per
     * the <a href="https://w3c-ccg.github.io/did-method-web/#read-resolve">did:web spec</a>: colons in
     * the method-specific id map to slashes, and {@code /did.json} is appended.
     * <ul>
     *   <li>{@code did:web:host:seg1:seg2} → {@code /seg1/seg2/did.json}</li>
     *   <li>{@code did:web:host} (host-only) → {@code /.well-known/did.json}</li>
     * </ul>
     * The host segment is dropped (the host is supplied by {@code {{IDENTITYHUB_URL}}}); a blank or
     * non-did:web value falls back to {@code /.well-known/did.json}.
     */
    static String didDocumentPath(String participantDid) {
        var prefix = "did:web:";
        if (participantDid == null || !participantDid.startsWith(prefix)) {
            return WELL_KNOWN_DID_PATH;
        }
        var segments = participantDid.substring(prefix.length()).split(":");
        // segments[0] is the host (with an optional %3A-encoded port); path segments follow
        if (segments.length <= 1) {
            return WELL_KNOWN_DID_PATH;
        }
        var path = new StringBuilder();
        for (var i = 1; i < segments.length; i++) {
            path.append('/').append(segments[i]);
        }
        return path.append("/did.json").toString();
    }

    /**
     * Remove every {@code private} array from the supported feature blocks so that restricted
     * capabilities are never leaked while running in public-only mode.
     */
    @SuppressWarnings("unchecked")
    private void stripPrivateFeatures(Map<String, Object> capabilitiesInfo) {
        Object versions = capabilitiesInfo.get("supported_versions");
        if (!(versions instanceof List)) {
            return;
        }
        for (Object versionObj : (List<Object>) versions) {
            if (!(versionObj instanceof Map)) {
                continue;
            }
            Object features = ((Map<String, Object>) versionObj).get("supported_features");
            if (!(features instanceof List)) {
                continue;
            }
            for (Object featureBlock : (List<Object>) features) {
                if (featureBlock instanceof Map) {
                    ((Map<String, Object>) featureBlock).remove("private");
                }
            }
        }
    }

    private Result<String> loadTemplate() {
        // External file override, if configured and present
        if (templateFilePath != null && !templateFilePath.isBlank()) {
            Path path = Path.of(templateFilePath);
            if (Files.isReadable(path)) {
                try {
                    monitor.debug("Loading capabilities template from file: " + templateFilePath);
                    return Result.success(Files.readString(path, StandardCharsets.UTF_8));
                } catch (Exception e) {
                    String msg = "Failed to read capabilities template file '" + templateFilePath + "': " + e.getMessage();
                    monitor.severe(msg, e);
                    return Result.failure(msg);
                }
            }
            monitor.warning("Configured capabilities template '" + templateFilePath +
                    "' not readable, falling back to bundled default template");
        }

        // Bundled resource selected by configuration (connector/FC/...)
        try (InputStream is = getClass().getClassLoader().getResourceAsStream(templateResourceName)) {
            if (is == null) {
                return Result.failure("Capabilities template resource '" + templateResourceName + "' not found on classpath");
            }
            monitor.debug("Loading capabilities template from bundled resource: " + templateResourceName);
            return Result.success(new String(is.readAllBytes(), StandardCharsets.UTF_8));
        } catch (Exception e) {
            String msg = "Failed to read capabilities template resource '" + templateResourceName + "': " + e.getMessage();
            monitor.severe(msg, e);
            return Result.failure(msg);
        }
    }
}
