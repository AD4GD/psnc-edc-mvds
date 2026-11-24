package com.psnc.connector.policy.functions;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static com.psnc.connector.policy.vc.ParticipantCredentials.VC_CLAIM;

final class Credentials {

    private Credentials() {
    }

    static VerifiableCredential credential(String type, Map<String, Object> claims) {
        var subjectClaims = claims.isEmpty() ? Map.<String, Object>of("name", "participant") : claims;
        return VerifiableCredential.Builder.newInstance()
                .type("VerifiableCredential")
                .type(type)
                .credentialSubject(CredentialSubject.Builder.newInstance().id("did:web:participant").claims(subjectClaims).build())
                .issuer(new Issuer("did:web:issuer", Map.of()))
                .issuanceDate(Instant.now())
                .build();
    }

    static ParticipantAgent agent(VerifiableCredential... credentials) {
        return new ParticipantAgent("did:web:participant", Map.of(VC_CLAIM, List.of(credentials)), Map.of());
    }
}
