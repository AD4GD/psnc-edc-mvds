package org.eclipse.edc.demo.ih.presentation;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;

/**
 * An access authorization goes to no participant but the provider it names, which must not learn of the holder's
 * authorizations from others (PTF, access authorization module). A verifier asks by type only, so the wallet has to sort them out.
 */
final class AccessAuthorizationAudience {

    private static final String TYPE = "AccessAuthorizationCredential";
    private static final String PROVIDER = "provider";

    private AccessAuthorizationAudience() {
    }

    static boolean admits(Object audience, VerifiableCredential credential) {
        return credential.getType().stream().noneMatch(type -> type.endsWith(TYPE))
                || credential.getCredentialSubject().stream().allMatch(subject -> audience != null && audience.equals(subject.getClaims().get(PROVIDER)));
    }
}
