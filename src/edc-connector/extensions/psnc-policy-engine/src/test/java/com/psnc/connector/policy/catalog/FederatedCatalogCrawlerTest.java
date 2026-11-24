package com.psnc.connector.policy.catalog;

import org.eclipse.edc.participant.spi.ParticipantAgent;
import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.Set;

import static com.psnc.connector.policy.PolicyVocabulary.FEDERATED_CATALOG_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.PolicyVocabulary.MEMBERSHIP_DSH_CREDENTIAL_TYPE;
import static com.psnc.connector.policy.catalog.TestAgents.HUB;
import static com.psnc.connector.policy.catalog.TestAgents.agent;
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
}
