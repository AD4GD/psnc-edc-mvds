package com.psnc.mvds.ishare.service;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class IShareCapabilitiesServiceTest {

    @Test
    void didDocumentPathForPathQualifiedDid() {
        assertThat(IShareCapabilitiesService.didDocumentPath(
                "did:web:sage-public-identity-hub-sage-data-space.apps.bst2.paas.psnc.pl:sage-public"))
                .isEqualTo("/sage-public/did.json");
    }

    @Test
    void didDocumentPathForMultiSegmentDid() {
        assertThat(IShareCapabilitiesService.didDocumentPath("did:web:example.com:a:b:c"))
                .isEqualTo("/a/b/c/did.json");
    }

    @Test
    void didDocumentPathIgnoresEncodedPortInHost() {
        // the host segment (with %3A-encoded port) is dropped; only path segments form the URL path
        assertThat(IShareCapabilitiesService.didDocumentPath("did:web:consumer-ih%3A7083:alice"))
                .isEqualTo("/alice/did.json");
    }

    @Test
    void didDocumentPathForHostOnlyDidFallsBackToWellKnown() {
        assertThat(IShareCapabilitiesService.didDocumentPath("did:web:example.com"))
                .isEqualTo("/.well-known/did.json");
    }

    @Test
    void didDocumentPathForNonDidOrBlankFallsBackToWellKnown() {
        assertThat(IShareCapabilitiesService.didDocumentPath(null)).isEqualTo("/.well-known/did.json");
        assertThat(IShareCapabilitiesService.didDocumentPath("")).isEqualTo("/.well-known/did.json");
        assertThat(IShareCapabilitiesService.didDocumentPath("EU.EORI.PL7770002062")).isEqualTo("/.well-known/did.json");
    }
}
