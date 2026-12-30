package org.eclipse.edc.demo.ih.presentation;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.junit.jupiter.api.Test;

import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.demo.ih.presentation.AccessAuthorizationAudience.admits;

class AccessAuthorizationAudienceTest {

    private static final String PROVIDER = "did:web:provider";

    @Test
    void anAccessAuthorizationGoesToItsProviderOnly() {
        var authorization = credential("AccessAuthorizationCredential");

        assertThat(admits(PROVIDER, authorization)).isTrue();
        assertThat(admits("did:web:another", authorization)).isFalse();
        assertThat(admits(null, authorization)).isFalse();
    }

    @Test
    void otherCredentialsGoToWhoeverAsks() {
        assertThat(admits("did:web:another", credential("MembershipCredential"))).isTrue();
        assertThat(admits(null, credential("MembershipCredential"))).isTrue();
    }

    private static VerifiableCredential credential(String type) {
        return VerifiableCredential.Builder.newInstance().type("VerifiableCredential").type(type)
                .issuer(new Issuer("did:web:issuer")).issuanceDate(Instant.now())
                .credentialSubject(CredentialSubject.Builder.newInstance().id("did:web:consumer").claim("provider", PROVIDER).build()).build();
    }
}
