package com.psnc.connector.policy.functions;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.time.Instant;
import java.util.List;
import java.util.Map;

final class TestParticipants {

    static final String CLAIMS_NAMESPACE = "https://w3id.org/mvd/credentials/";

    private TestParticipants() {
    }

    static ParticipantAgent agentWithCredential(String credentialType, Map<String, Object> claims) {
        var subjectBuilder = CredentialSubject.Builder.newInstance().id("did:web:consumer");
        claims.forEach((key, value) -> subjectBuilder.claim(CLAIMS_NAMESPACE + key, value));
        var credential = VerifiableCredential.Builder.newInstance()
                .type("VerifiableCredential")
                .type(credentialType)
                .credentialSubject(subjectBuilder.build())
                .issuer(new Issuer("did:web:dataspace-issuer", Map.of()))
                .issuanceDate(Instant.now())
                .build();
        return new ParticipantAgent("did:web:consumer", Map.of("vc", List.of(credential)), Map.of());
    }

    static ParticipantAgent agentWithoutCredentials() {
        return new ParticipantAgent("did:web:consumer", Map.of(), Map.of());
    }
}
