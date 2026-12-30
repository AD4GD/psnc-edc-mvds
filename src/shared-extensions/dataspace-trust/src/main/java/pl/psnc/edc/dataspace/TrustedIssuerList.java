package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.spi.result.Result;

import java.time.DateTimeException;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;
import java.util.stream.StreamSupport;

import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * The list in which a governing authority names the issuers of its data space, with the DIDs whose credentials nobody accepts
 * (PTF 9.3, 7.3). Times are ISO-8601. {@code checkedAt} is when {@code url} last confirmed this content.
 */
public record TrustedIssuerList(String url, String signer, String dataspaceId, int version, String publishedAt, String checkedAt,
                                List<Entry> issuers, List<String> blockList) {

    static final String TYPE = "TrustedIssuerListCredential";

    private static final ObjectMapper MAPPER = new ObjectMapper();
    // their holders act as members of the data space that the credential names
    private static final List<String> TYPES_OF_A_DATASPACE = List.of("MembershipCredential", "FederatedCatalogCredential");

    /** Reads the payload of the signed credential; whoever calls this has verified the signature. */
    static Result<TrustedIssuerList> parse(String payload, String url, String signer, Instant now) {
        try {
            var credential = MAPPER.readTree(payload);
            var subject = credential.path("credentialSubject");
            if (!texts(credential.path("type")).contains(TYPE)) {
                return Result.failure("it is not a " + TYPE);
            }
            if (!signer.equals(credential.path("issuer").asText())) {
                return Result.failure("its issuer is not " + signer);
            }
            if (credential.has("validUntil") && !now.isBefore(Instant.parse(credential.path("validUntil").asText()))) {
                return Result.failure("it has expired");
            }
            if (subject.path("dataSpace").asText("").isBlank() || !subject.path("issuers").isArray() || !subject.path("blockList").isArray()) {
                return Result.failure("it does not name its data space, issuers and blocked DIDs");
            }
            var issuers = new ArrayList<Entry>();
            for (var node : subject.path("issuers")) {
                var types = texts(node.path("credentialTypes"));
                if (!node.path("did").asText().startsWith("did:") || types.isEmpty() || types.contains(WILDCARD)) {
                    return Result.failure("an issuer lacks its DID or its credential types");
                }
                issuers.add(new Entry(node.path("did").asText(), types, Instant.parse(node.path("validFrom").asText()).toString(),
                        Instant.parse(node.path("validUntil").asText()).toString(), node.path("dataSpace").asText(null)));
            }
            return Result.success(new TrustedIssuerList(url, signer, subject.path("dataSpace").asText(), subject.path("version").asInt(),
                    Instant.parse(credential.path("validFrom").asText()).toString(), now.toString(), List.copyOf(issuers), texts(subject.path("blockList"))));
        } catch (JsonProcessingException | DateTimeException e) {
            return Result.failure("it cannot be read: " + e.getMessage());
        }
    }

    static TrustedIssuerList fromJson(String json) {
        try {
            return MAPPER.readValue(json, TrustedIssuerList.class);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("Stored trusted issuer list: " + e.getOriginalMessage());
        }
    }

    String toJson() {
        try {
            return MAPPER.writeValueAsString(this);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    Stream<Entry> inEffect(Instant now) {
        return issuers.stream().filter(entry -> !now.isBefore(Instant.parse(entry.validFrom())) && now.isBefore(Instant.parse(entry.validUntil())));
    }

    /** What the list says beyond the credential types of an issuer. */
    Result<Void> check(VerifiableCredential credential, Instant now) {
        var issuer = credential.getIssuer().id();
        var blocked = Stream.concat(Stream.of(String.valueOf(issuer)), credential.getCredentialSubject().stream().map(CredentialSubject::getId))
                .filter(blockList::contains).findFirst();
        if (blocked.isPresent()) {
            return Result.failure("'%s' is on the block list of the data space".formatted(blocked.get()));
        }
        for (var type : TYPES_OF_A_DATASPACE) {
            if (credential.getType().contains(type) && !credential.getCredentialSubject().stream().allMatch(subject -> inEffect(now)
                    .anyMatch(entry -> entry.did().equals(issuer) && entry.credentialTypes().contains(type) && covers(entry, subject.getClaims().get("dataSpace"))))) {
                return Result.failure("Issuer '%s' is not trusted for the data space that its %s names".formatted(issuer, type));
            }
        }
        return Result.success();
    }

    // credentials of an older hub name no data space, so only an issuer of this one may leave it out
    private boolean covers(Entry issuer, Object named) {
        return issuer.dataSpace() == null ? named == null || dataspaceId.equals(named) : issuer.dataSpace().equals(named);
    }

    private static List<String> texts(JsonNode node) {
        return node.isArray() ? StreamSupport.stream(node.spliterator(), false).map(JsonNode::asText).toList() : List.of();
    }

    /** {@code dataSpace} is set for an issuer of a recognised data space only (PTF 7.2). */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Entry(String did, List<String> credentialTypes, String validFrom, String validUntil, String dataSpace) {
    }
}
