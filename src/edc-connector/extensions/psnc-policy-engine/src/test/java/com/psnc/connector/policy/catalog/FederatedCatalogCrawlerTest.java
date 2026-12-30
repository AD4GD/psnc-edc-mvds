package com.psnc.connector.policy.catalog;

import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.junit.jupiter.api.Nested;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;
import java.util.Set;

import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.catalog.TestAgents.HUB;
import static com.psnc.connector.policy.catalog.TestAgents.agent;
import static com.psnc.connector.policy.catalog.TestAgents.agentWithClaims;
import static com.psnc.connector.policy.catalog.TestAgents.trustedIssuers;
import static org.assertj.core.api.Assertions.assertThat;
import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

class FederatedCatalogCrawlerTest {

    private static final String CATALOG = "did:web:catalog";
    private static final String CATALOG_ISSUER = "did:web:catalog-issuer";
    private static final String MEMBERSHIP_ISSUER = "did:web:membership-issuer";

    private final FederatedCatalogCrawler crawler = new FederatedCatalogCrawler(trustedIssuers(Map.of(
            HUB, Set.of(WILDCARD),
            CATALOG_ISSUER, Set.of(FEDERATED_CATALOG_CREDENTIAL_TYPE),
            MEMBERSHIP_ISSUER, Set.of(MEMBERSHIP_DSH_CREDENTIAL_TYPE))));

    @Test
    void catalogCredentialFromATrustedIssuer_isTheCrawler() {
        assertThat(crawler.test(agent(CATALOG, HUB, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isTrue();
        assertThat(crawler.test(agent(CATALOG, CATALOG_ISSUER, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isTrue();
    }

    @Test
    void doubleTypedCatalogCredential_isNotTheCrawler() {
        assertThat(crawler.test(agent(CATALOG, HUB, MEMBERSHIP_DSH_CREDENTIAL_TYPE, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isFalse();
        assertThat(crawler.test(agent(CATALOG, CATALOG_ISSUER, MEMBERSHIP_DSH_CREDENTIAL_TYPE, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isFalse();
    }

    @Test
    void catalogCredentialFromAnIssuerTrustedForMembershipOnly_isNotTheCrawler() {
        assertThat(crawler.test(agent(CATALOG, MEMBERSHIP_ISSUER, MEMBERSHIP_DSH_CREDENTIAL_TYPE, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isFalse();
    }

    @Test
    void catalogCredentialFromAnUnknownIssuer_isNotTheCrawler() {
        assertThat(crawler.test(agent(CATALOG, "did:web:unknown", FEDERATED_CATALOG_CREDENTIAL_TYPE))).isFalse();
    }

    @Test
    void otherCredentialTypes_areNotTheCrawler() {
        assertThat(crawler.test(agent(CATALOG, HUB, MEMBERSHIP_DSH_CREDENTIAL_TYPE))).isFalse();
        assertThat(crawler.test(agent(CATALOG, HUB, FEDERATED_CATALOG_CREDENTIAL_TYPE + "Request"))).isFalse();
    }

    @Test
    void noCredentials_isNotTheCrawler() {
        assertThat(crawler.test(new ParticipantAgent(CATALOG, Map.of(), Map.of()))).isFalse();
    }

    @Nested
    class CatalogRole {

        private static final String DATASPACE = "https://dataspace.test/ds";
        private static final String ROLE = "https://dataspace.test/roles/Catalog";
        private static final String ISHARE_ISSUER = "did:web:ishare-issuer";
        private static final String MEMBERSHIP = "TrustedParticipantCredential";

        private final FederatedCatalogCrawler roleCrawler = new FederatedCatalogCrawler(trustedIssuers(Map.of(
                ISHARE_ISSUER, Set.of(MEMBERSHIP),
                MEMBERSHIP_ISSUER, Set.of(MEMBERSHIP_DSH_CREDENTIAL_TYPE))), () -> DATASPACE, () -> ROLE);

        @Test
        void roleInTheConfiguredDataspace_isTheCrawler() {
            assertThat(roleCrawler.test(held(ISHARE_ISSUER, CATALOG, entry(DATASPACE, ROLE)))).isTrue();
        }

        @Test
        void roleWithoutLoaCompliancyOrLegalAdherence_isTheCrawler() {
            assertThat(roleCrawler.test(held(ISHARE_ISSUER, CATALOG, Map.of("id", DATASPACE, "roles", List.of(Map.of("type", ROLE)))))).isTrue();
        }

        @Test
        void bothClaimLayoutsAreRead() {
            var expanded = Map.<String, Object>of("https://schemas.ishare.eu/vocab#dataspaces", List.of(Map.of(
                    "@id", DATASPACE, "https://schemas.ishare.eu/vocab#roles", List.of(Map.of("https://schemas.ishare.eu/vocab#type", ROLE)))));

            assertThat(roleCrawler.test(agentWithClaims(CATALOG, CATALOG, ISHARE_ISSUER, List.of(MEMBERSHIP), expanded))).isTrue();
        }

        @Test
        void roleOfAnotherDataspace_isNotTheCrawler() {
            assertThat(roleCrawler.test(held(ISHARE_ISSUER, CATALOG, entry("https://other.test/ds", ROLE)))).isFalse();
        }

        @Test
        void otherRoleInTheConfiguredDataspace_isNotTheCrawler() {
            assertThat(roleCrawler.test(held(ISHARE_ISSUER, CATALOG, entry(DATASPACE, "ServiceConsumer")))).isFalse();
        }

        @Test
        void roleFromAnIssuerNotTrustedForTheType_isNotTheCrawler() {
            assertThat(roleCrawler.test(held(MEMBERSHIP_ISSUER, CATALOG, entry(DATASPACE, ROLE)))).isFalse();
            assertThat(roleCrawler.test(held("did:web:unknown", CATALOG, entry(DATASPACE, ROLE)))).isFalse();
        }

        @Test
        void roleOnACredentialWithAnUntrustedExtraType_isNotTheCrawler() {
            var claims = Map.<String, Object>of("dataspaces", List.of(entry(DATASPACE, ROLE)));

            assertThat(roleCrawler.test(agentWithClaims(CATALOG, CATALOG, ISHARE_ISSUER, List.of(MEMBERSHIP, "OtherCredential"), claims))).isFalse();
            assertThat(roleCrawler.test(agentWithClaims(CATALOG, CATALOG, ISHARE_ISSUER, List.of(), claims))).isFalse();
        }

        @Test
        void roleOnSomeoneElsesCredential_isNotTheCrawler() {
            assertThat(roleCrawler.test(held(ISHARE_ISSUER, "did:web:someone-else", entry(DATASPACE, ROLE)))).isFalse();
        }

        @Test
        void withoutConfiguration_nobodyIsTheCrawler() {
            var registry = trustedIssuers(Map.of(ISHARE_ISSUER, Set.of(MEMBERSHIP)));
            var agent = held(ISHARE_ISSUER, CATALOG, entry(DATASPACE, ROLE));

            assertThat(new FederatedCatalogCrawler(registry).test(agent)).isFalse();
            assertThat(new FederatedCatalogCrawler(registry, () -> DATASPACE, () -> null).test(agent)).isFalse();
            assertThat(new FederatedCatalogCrawler(registry, () -> null, () -> ROLE).test(agent)).isFalse();
        }

        @Test
        void catalogCredentialPathStaysNextToTheRole() {
            assertThat(roleCrawler.test(agent(CATALOG, HUB, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isFalse();
            var withHub = new FederatedCatalogCrawler(trustedIssuers(Map.of(HUB, Set.of(WILDCARD))), () -> DATASPACE, () -> ROLE);
            assertThat(withHub.test(agent(CATALOG, HUB, FEDERATED_CATALOG_CREDENTIAL_TYPE))).isTrue();
        }

        private ParticipantAgent held(String issuer, String subjectId, Map<String, Object> dataspaceEntry) {
            return agentWithClaims(CATALOG, subjectId, issuer, List.of(MEMBERSHIP), Map.of("dataspaces", List.of(dataspaceEntry)));
        }

        private Map<String, Object> entry(String id, String role) {
            return Map.of("id", id, "loa", "High", "compliancyVerified", "no", "legalAdherence", "yes",
                    "roles", List.of(Map.of("type", role, "loa", "High", "compliancyVerified", "no", "legalAdherence", "yes")));
        }
    }
}
