package com.psnc.mvds.ishare.service;

import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

class IShareIdentityRegistryTest {

    private static final String DEFAULT_CTX = "anonymous";
    private static final IShareContextIdentity DEFAULT_IDENTITY =
            new IShareContextIdentity(DEFAULT_CTX, "EU.EORI.PL0000000001", "did:web:ih.example.org:anonymous");
    private static final IShareContextIdentity EDWIN_IDENTITY =
            new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin");

    @Test
    void resolvesOwnIdentityPerContext() {
        var registry = new IShareIdentityRegistry(DEFAULT_CTX);
        var defaultToken = mock(IShareTokenService.class);
        var edwinToken = mock(IShareTokenService.class);
        registry.registerDefault(DEFAULT_IDENTITY, defaultToken, null);
        registry.register(EDWIN_IDENTITY, edwinToken, null);

        assertThat(registry.identity("edwin")).isEqualTo(EDWIN_IDENTITY);
        assertThat(registry.tokenService("edwin")).isSameAs(edwinToken);
        assertThat(registry.identity(DEFAULT_CTX)).isEqualTo(DEFAULT_IDENTITY);
        assertThat(registry.tokenService(DEFAULT_CTX)).isSameAs(defaultToken);
    }

    @Test
    void unknownAndBlankContextsFallBackToTheDefault() {
        var registry = new IShareIdentityRegistry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.identity("not-configured")).isEqualTo(DEFAULT_IDENTITY);
        assertThat(registry.identity(null)).isEqualTo(DEFAULT_IDENTITY);
        assertThat(registry.identity("")).isEqualTo(DEFAULT_IDENTITY);
    }

    /**
     * The federated catalog configures {@code ishare.*} but no {@code edc.participant.context.id};
     * it must keep resolving the flat identity exactly as it did before per-context support.
     */
    @Test
    void singleTenantRuntimeWithoutAContextIdStillResolvesTheDefaultIdentity() {
        var registry = new IShareIdentityRegistry(null);
        var token = mock(IShareTokenService.class);
        var identity = new IShareContextIdentity(null, "EU.EORI.PL0000000077", "did:web:fc.ih.example.org:authority");
        registry.registerDefault(identity, token, null);

        assertThat(registry.isEmpty()).isFalse();
        assertThat(registry.identity(null)).isEqualTo(identity);
        assertThat(registry.identity("anything")).isEqualTo(identity);
        assertThat(registry.tokenService(null)).isSameAs(token);
        assertThat(registry.defaultContextId()).isNull();
        assertThat(registry.contexts()).isEmpty();
    }

    @Test
    void hasOwnIdentityDistinguishesConfiguredContextsFromInheritedOnes() {
        var registry = new IShareIdentityRegistry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.register(EDWIN_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.hasOwnIdentity("edwin")).isTrue();
        assertThat(registry.hasOwnIdentity("not-configured")).isFalse();
        assertThat(registry.hasOwnIdentity(null)).isFalse();
        assertThat(registry.contexts()).containsExactly(DEFAULT_CTX, "edwin");
    }

    @Test
    void withNoDefaultIdentityUnmatchedLookupsResolveToNothing() {
        var registry = new IShareIdentityRegistry(null);
        registry.register(EDWIN_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.identity("edwin")).isEqualTo(EDWIN_IDENTITY);
        assertThat(registry.identity("not-configured")).isNull();
        assertThat(registry.identity(null)).isNull();
    }

    @Test
    void emptyRegistryReportsItself() {
        assertThat(new IShareIdentityRegistry(DEFAULT_CTX).isEmpty()).isTrue();
    }

    @Test
    void derivesContextDidByKeepingTheHostAndReplacingThePath() {
        assertThat(IShareContextIdentity.deriveDid("did:web:ih.example.org:anonymous", "edwin"))
                .isEqualTo("did:web:ih.example.org:edwin");
        // host-only reference: the tenant still hangs off the hub host
        assertThat(IShareContextIdentity.deriveDid("did:web:ih.example.org", "edwin"))
                .isEqualTo("did:web:ih.example.org:edwin");
        // an encoded port is part of the host segment and must survive
        assertThat(IShareContextIdentity.deriveDid("did:web:ih%3A7083:anonymous", "edwin"))
                .isEqualTo("did:web:ih%3A7083:edwin");
    }

    @Test
    void doesNotDeriveDidFromANonDidWebReference() {
        assertThat(IShareContextIdentity.deriveDid("EU.EORI.PL0000000001", "edwin")).isNull();
        assertThat(IShareContextIdentity.deriveDid(null, "edwin")).isNull();
        assertThat(IShareContextIdentity.deriveDid("did:web:ih.example.org", null)).isNull();
        assertThat(IShareContextIdentity.deriveDid("did:web:ih.example.org", " ")).isNull();
    }
}
