package com.psnc.mvds.ishare.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;

class IShareCapabilitiesServiceTest {

    private static final Monitor NOOP_MONITOR = new Monitor() {
    };

    private static IShareCapabilitiesService service() {
        return new IShareCapabilitiesService(null, "capabilities-template-connector.json", 30,
                null, null, null, NOOP_MONITOR, new ObjectMapper());
    }

    @Test
    void rendersTheBundledTemplateForOneParticipantContext() {
        var svc = service();
        var template = svc.template();
        assertThat(template.succeeded()).isTrue();

        var rendered = svc.render(template.getContent(), "https://connector.example.org",
                new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin"));

        assertThat(rendered)
                .contains("EU.EORI.PL0000000002")
                .contains("did:web:ih.example.org:edwin")
                .doesNotContain("{{");
    }

    @Test
    void dspUrlCarriesTheParticipantContextAndProtocolVersion() {
        var svc = service();
        var rendered = svc.render(svc.template().getContent(), "https://connector.example.org",
                new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin"));

        // 0.17.0 serves DSP per context at /api/dsp/<context>/<version>; the bare /api/dsp base is
        // not a usable counterparty address, so it must not be advertised.
        assertThat(rendered).contains("https://connector.example.org/api/dsp/edwin/2025-1");
        assertThat(rendered).doesNotContain("\"https://connector.example.org/api/dsp\"");
    }

    @Test
    void capabilitiesFeaturePointsAtThisContextsOwnRoute() {
        var svc = service();
        var rendered = svc.render(svc.template().getContent(), "https://connector.example.org",
                new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin"));

        assertThat(rendered).contains("https://connector.example.org/capabilities/edwin");
    }

    @Test
    void twoContextsRenderDistinctIdentities() {
        var svc = service();
        var template = svc.template().getContent();

        var edwin = svc.render(template, "https://connector.example.org",
                new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin"));
        var anonymous = svc.render(template, "https://connector.example.org",
                new IShareContextIdentity("anonymous", "EU.EORI.PL0000000001", "did:web:ih.example.org:anonymous"));

        assertThat(edwin).isNotEqualTo(anonymous);
        assertThat(edwin).contains("EU.EORI.PL0000000002").doesNotContain("EU.EORI.PL0000000001");
        assertThat(anonymous).contains("EU.EORI.PL0000000001").doesNotContain("EU.EORI.PL0000000002");
    }

    @Test
    void identityWithoutATokenServiceFailsRatherThanSigningWithAnotherParty() {
        var result = service().generateCapabilitiesToken("https://connector.example.org",
                new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", null), null);

        assertThat(result.failed()).isTrue();
    }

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
