package com.psnc.connector.policy.catalog;

import com.psnc.connector.policy.vc.IShareClaims;
import com.psnc.connector.policy.vc.ParticipantCredentials;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.util.HashSet;
import java.util.Set;
import java.util.function.Predicate;
import java.util.function.Supplier;

import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * Recognises the Federated Catalog's crawler by a FederatedCatalogCredential among the requester's verified
 * credentials or, on the iSHARE profile when configured, by the catalog role in the requester's own dataspace entry.
 */
public class FederatedCatalogCrawler implements Predicate<ParticipantAgent> {

    private static final String VC_TYPE = "VerifiableCredential";

    private final TrustedIssuerRegistry trustedIssuerRegistry;
    private final Supplier<String> dataspaceId;
    private final Supplier<String> catalogRole;

    public FederatedCatalogCrawler(TrustedIssuerRegistry trustedIssuerRegistry) {
        this(trustedIssuerRegistry, () -> null, () -> null);
    }

    /** While either supplies null no role makes a participant the catalog. */
    public FederatedCatalogCrawler(TrustedIssuerRegistry trustedIssuerRegistry, Supplier<String> dataspaceId, Supplier<String> catalogRole) {
        this.trustedIssuerRegistry = trustedIssuerRegistry;
        this.dataspaceId = dataspaceId;
        this.catalogRole = catalogRole;
    }

    @Override
    public boolean test(ParticipantAgent agent) {
        var credentials = ParticipantCredentials.credentialsOf(agent);
        return credentials.succeeded() && credentials.getContent().stream()
                .anyMatch(credential -> isCatalogCredential(credential) || hasCatalogRole(agent, credential));
    }

    // The role counts only in the configured dataspace's entry, on the requester's own credential, from an issuer
    // trusted for every type the credential carries (the identity layer needs just one).
    private boolean hasCatalogRole(ParticipantAgent agent, VerifiableCredential credential) {
        var dataspace = dataspaceId.get();
        var role = catalogRole.get();
        if (dataspace == null || role == null) {
            return false;
        }
        var subjects = credential.getCredentialSubject();
        if (subjects.isEmpty() || !subjects.stream().allMatch(subject -> agent.getIdentity().equals(subject.getId()))) {
            return false;
        }
        var types = new HashSet<>(credential.getType());
        types.remove(VC_TYPE);
        if (types.isEmpty()) {
            return false;
        }
        var supportedTypes = trustedIssuerRegistry.getSupportedTypes(credential.getIssuer());
        return (supportedTypes.contains(WILDCARD) || supportedTypes.containsAll(types))
                && IShareClaims.rolesInDataspace(credential, dataspace).contains(role);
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
