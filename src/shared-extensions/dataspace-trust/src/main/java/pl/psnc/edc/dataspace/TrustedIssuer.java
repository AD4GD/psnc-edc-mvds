package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonInclude;

import java.util.List;
import java.util.Map;

/** An issuer and the credential types it is trusted for; {@code schemaUrls} (optional) says where a type's JSON Schema is. */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonInclude(JsonInclude.Include.NON_EMPTY)
public record TrustedIssuer(String id, List<String> supportedTypes, Map<String, String> schemaUrls) {

    public TrustedIssuer {
        schemaUrls = schemaUrls == null ? Map.of() : schemaUrls;
    }

    public TrustedIssuer(String id, List<String> supportedTypes) {
        this(id, supportedTypes, null);
    }
}
