package com.psnc.connector.policy.catalog;

import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.util.function.Predicate;

import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * Recognises the Federated Catalog's crawler by a FederatedCatalogCredential among the requester's verified
 * credentials.
 */
public class FederatedCatalogCrawler implements Predicate<ParticipantAgent> {

    private final TrustedIssuerRegistry trustedIssuerRegistry;

    public FederatedCatalogCrawler(TrustedIssuerRegistry trustedIssuerRegistry) {
        this.trustedIssuerRegistry = trustedIssuerRegistry;
    }

    @Override
    public boolean test(ParticipantAgent agent) {
        var credentials = ParticipantCredentials.credentialsOf(agent);
        return credentials.succeeded() && credentials.getContent().stream().anyMatch(this::isCatalogCredential);
    }

    // The identity layer accepts an issuer trusted for any one of a credential's types, and this credential is
    // also a MembershipCredential, so its issuer must be trusted for this type itself.
    private boolean isCatalogCredential(VerifiableCredential credential) {
        if (!credential.getType().contains(FEDERATED_CATALOG_CREDENTIAL_TYPE)) {
            return false;
        }
        var supportedTypes = trustedIssuerRegistry.getSupportedTypes(credential.getIssuer());
        return supportedTypes.contains(WILDCARD) || supportedTypes.contains(FEDERATED_CATALOG_CREDENTIAL_TYPE);
    }
}
