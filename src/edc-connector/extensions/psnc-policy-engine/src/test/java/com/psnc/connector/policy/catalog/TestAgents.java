package com.psnc.connector.policy.catalog;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.participant.spi.ParticipantAgent;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.psnc.connector.policy.vc.ParticipantCredentials.VC_CLAIM;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

final class TestAgents {

    static final String HUB = "did:web:hub";

    private TestAgents() {
    }

    static ParticipantAgent agent(String did, String issuer, String... credentialTypes) {
        var builder = VerifiableCredential.Builder.newInstance()
                .type("VerifiableCredential")
                .credentialSubject(CredentialSubject.Builder.newInstance().id(did)
                        .claim("https://w3id.org/mvd/credentials/membershipType", "FullMember").build())
                .issuer(new Issuer(issuer, Map.of()))
                .issuanceDate(Instant.now());
        for (var type : credentialTypes) {
            builder.type(type);
        }
        return new ParticipantAgent(did, Map.of(VC_CLAIM, List.of(builder.build())), Map.of());
    }

    static ParticipantAgent agentWithClaims(String identity, String subjectId, String issuer, List<String> types, Map<String, Object> claims) {
        var builder = VerifiableCredential.Builder.newInstance()
                .type("VerifiableCredential")
                .credentialSubject(CredentialSubject.Builder.newInstance().id(subjectId).claims(claims).build())
                .issuer(new Issuer(issuer, Map.of()))
                .issuanceDate(Instant.now());
        types.forEach(builder::type);
        return new ParticipantAgent(identity, Map.of(VC_CLAIM, List.of(builder.build())), Map.of());
    }

    static TrustedIssuerRegistry trustedIssuers(Map<String, Set<String>> supportedTypesByIssuer) {
        var registry = mock(TrustedIssuerRegistry.class);
        when(registry.getSupportedTypes(any())).thenAnswer(invocation ->
                supportedTypesByIssuer.getOrDefault(invocation.<Issuer>getArgument(0).id(), Set.of()));
        return registry;
    }
}
