package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

import java.util.List;

/** An issuer and the credential types it is trusted for. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record TrustedIssuer(String id, List<String> supportedTypes) {
}
