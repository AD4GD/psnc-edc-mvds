package com.psnc.connector.policy.catalog;

import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.util.HashSet;
import java.util.Set;
import java.util.function.Predicate;

import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * Recognises the Federated Catalog's crawler by a FederatedCatalogCredential among the requester's verified
 * credentials.
 */
public class FederatedCatalogCrawler implements Predicate<ParticipantAgent> {

    private static final String VC_TYPE = "VerifiableCredential";

    private final TrustedIssuerRegistry trustedIssuerRegistry;

    public FederatedCatalogCrawler(TrustedIssuerRegistry trustedIssuerRegistry) {
        this.trustedIssuerRegistry = trustedIssuerRegistry;
    }

    @Override
    public boolean test(ParticipantAgent agent) {
        var credentials = ParticipantCredentials.credentialsOf(agent);
        return credentials.succeeded() && credentials.getContent().stream().anyMatch(this::isCatalogCredential);
    }

    // The identity layer accepts an issuer trusted for any of a credential's types, so check the catalog type itself.
    // A catalog credential carries that type alone; any other type would let it satisfy that type's policies too.
    private boolean isCatalogCredential(VerifiableCredential credential) {
        var types = new HashSet<>(credential.getType());
        types.remove(VC_TYPE);
        if (!types.equals(Set.of(FEDERATED_CATALOG_CREDENTIAL_TYPE))) {
            return false;
        }
        var supportedTypes = trustedIssuerRegistry.getSupportedTypes(credential.getIssuer());
        return supportedTypes.contains(WILDCARD) || supportedTypes.contains(FEDERATED_CATALOG_CREDENTIAL_TYPE);
    }
}
