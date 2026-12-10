package com.psnc.connector.policy.vc;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class IShareClaimsTest {

    private static final String SAGE = "https://dataspace.test/sage";
    private static final String OTHER = "https://dataspace.test/other";
    private static final String CATALOG_ROLE = "https://dataspace.test/roles/Catalog";

    @Test
    void rolesInDataspace_countsOnlyTheEntryWithThatId() {
        var credential = credential(Map.of("dataspaces", List.of(
                Map.of("id", OTHER, "roles", List.of(Map.of("type", CATALOG_ROLE))),
                Map.of("id", SAGE, "roles", List.of(Map.of("type", "ServiceConsumer"))))));

        assertThat(IShareClaims.rolesInDataspace(credential, SAGE)).containsExactly("ServiceConsumer");
        assertThat(IShareClaims.rolesInDataspace(credential, OTHER)).containsExactly(CATALOG_ROLE);
        assertThat(IShareClaims.dataspaceIds(credential)).containsExactlyInAnyOrder(SAGE, OTHER);
    }

    @Test
    void readsExpandedKeys() {
        var credential = credential(Map.of("https://schemas.ishare.eu/vocab#dataspaces", List.of(Map.of(
                "@id", SAGE, "https://schemas.ishare.eu/vocab#roles", List.of(Map.of("https://schemas.ishare.eu/vocab#type", CATALOG_ROLE))))));

        assertThat(IShareClaims.rolesInDataspace(credential, SAGE)).containsExactly(CATALOG_ROLE);
        assertThat(IShareClaims.dataspaceIds(credential)).containsExactly(SAGE);
    }

    @Test
    void entryWithoutIdOrRoles_yieldsNothing() {
        var credential = credential(Map.of("dataspaces", List.of(Map.of("roles", List.of(Map.of("type", CATALOG_ROLE))))));

        assertThat(IShareClaims.rolesInDataspace(credential, SAGE)).isEmpty();
        assertThat(IShareClaims.dataspaceIds(credential)).isEmpty();
    }

    private static VerifiableCredential credential(Map<String, Object> claims) {
        return VerifiableCredential.Builder.newInstance()
                .type("VerifiableCredential")
                .credentialSubject(CredentialSubject.Builder.newInstance().id("did:web:participant").claims(claims).build())
                .issuer(new Issuer("did:web:issuer", Map.of()))
                .issuanceDate(Instant.now())
                .build();
    }
}
