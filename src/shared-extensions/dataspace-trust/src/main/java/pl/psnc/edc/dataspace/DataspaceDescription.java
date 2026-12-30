package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.spi.result.Result;

import java.util.HashSet;
import java.util.List;

import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * What the members of a data space agree on: whom they trust to issue which credentials, and how the data space and
 * its catalog are named in them. {@code sourceUrl} is where it was imported from, null when entered by hand.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonInclude(JsonInclude.Include.NON_NULL)
public record DataspaceDescription(String dataspaceId, String catalogRole, List<TrustedIssuer> trustedIssuers, String sourceUrl) {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    public DataspaceDescription {
        dataspaceId = blankToNull(dataspaceId);
        catalogRole = blankToNull(catalogRole);
        sourceUrl = blankToNull(sourceUrl);
    }

    /** Parses and validates; an issuer without types, or trusted for every type, is rejected. */
    public static Result<DataspaceDescription> parse(String json) {
        try {
            var description = MAPPER.readValue(json, DataspaceDescription.class);
            if (description == null) {
                return Result.failure("a data space description is a JSON object");
            }
            var problem = description.problem();
            return problem == null ? Result.success(description) : Result.failure(problem);
        } catch (JsonProcessingException e) {
            return Result.failure("not a data space description: " + e.getOriginalMessage());
        }
    }

    public String toJson() {
        try {
            return MAPPER.writeValueAsString(this);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException(e);
        }
    }

    private String problem() {
        if (trustedIssuers == null) {
            return "'trustedIssuers' is missing";
        }
        var ids = new HashSet<String>();
        for (var issuer : trustedIssuers) {
            if (issuer == null || issuer.id() == null || !issuer.id().matches("did:[a-z0-9]+:\\S+")) {
                return "every trusted issuer needs an 'id' that is a DID";
            }
            if (!ids.add(issuer.id())) {
                return "issuer '%s' is listed twice".formatted(issuer.id());
            }
            var types = issuer.supportedTypes();
            if (types == null || types.isEmpty() || types.stream().anyMatch(type -> type == null || type.isBlank())) {
                return "issuer '%s' needs 'supportedTypes'".formatted(issuer.id());
            }
            if (types.contains(WILDCARD)) {
                return "issuer '%s' cannot be trusted for every type, name them".formatted(issuer.id());
            }
            if (issuer.schemaUrls().values().stream().anyMatch(url -> url == null || !url.matches("https?://\\S+"))) {
                return "the 'schemaUrls' of issuer '%s' must be http(s) URLs".formatted(issuer.id());
            }
        }
        return null;
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }
}
