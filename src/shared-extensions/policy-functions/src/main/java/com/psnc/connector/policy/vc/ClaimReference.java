package com.psnc.connector.policy.vc;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;

import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.regex.Pattern;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.CLAIM_PREFIX;

/**
 * A claim a policy names as {@code <prefix><credential type>/<path>}, the path being the names below the credential
 * subject joined with dots: {@code .../claim/TrustedParticipantCredential/dataspaces.roles.type}. Lists on the way are
 * walked through, so the claim has the values of all their entries.
 */
public record ClaimReference(String credentialType, List<String> path) {

    private static final Pattern FORMAT = Pattern.compile("([A-Za-z][A-Za-z0-9]*)/([A-Za-z0-9_-]+(?:\\.[A-Za-z0-9_-]+)*)");
    private static final String DATASPACES = "dataspaces";

    public static boolean isClaim(Object leftOperand) {
        return leftOperand instanceof String key && key.startsWith(CLAIM_PREFIX);
    }

    /** Empty when the operand is not a well-formed claim. */
    public static Optional<ClaimReference> parse(Object leftOperand) {
        if (!isClaim(leftOperand)) {
            return Optional.empty();
        }
        var matcher = FORMAT.matcher(((String) leftOperand).substring(CLAIM_PREFIX.length()));
        return matcher.matches()
                ? Optional.of(new ClaimReference(matcher.group(1), List.of(matcher.group(2).split("\\."))))
                : Optional.empty();
    }

    /**
     * The claim's values in a credential. What an iSHARE credential says about another data space than
     * {@code dataspaceId} (null when unknown) does not count here, except the ids of those data spaces.
     */
    public Stream<String> valuesIn(VerifiableCredential credential, String dataspaceId) {
        var nodes = credential.getCredentialSubject().stream().<Object>map(subject -> subject.getClaims());
        for (var i = 0; i < path.size(); i++) {
            var name = path.get(i);
            nodes = nodes.filter(Map.class::isInstance).map(node -> IShareClaims.claim(asMap(node), name)).flatMap(ClaimReference::items);
            if (i == 0 && name.equals(DATASPACES) && dataspaceId != null && !path.equals(List.of(DATASPACES, "id"))) {
                nodes = nodes.filter(node -> node instanceof Map<?, ?> && IShareClaims.idOf(asMap(node)).contains(dataspaceId));
            }
        }
        return nodes.filter(value -> !(value instanceof Map)).map(String::valueOf);
    }

    private static Stream<?> items(Object value) {
        return value instanceof Collection<?> collection ? collection.stream().filter(Objects::nonNull) : Stream.ofNullable(value);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> asMap(Object node) {
        return (Map<String, Object>) node;
    }
}
