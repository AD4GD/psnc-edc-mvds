package com.psnc.mvds.ishare.service;

import org.eclipse.edc.participantcontext.spi.config.ParticipantContextConfig;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.Test;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class IShareIdentityRegistryTest {

    private static final String DEFAULT_CTX = "anonymous";
    /** The Participant Registry's own party id: the same aud for every party in the dataspace. */
    private static final String PR_AUD = "did:ishare:EU.NL.NTRPL-12345678";
    private static final Monitor MONITOR = new Monitor() {
    };
    private static final IShareContextIdentity DEFAULT_IDENTITY =
            new IShareContextIdentity(DEFAULT_CTX, "EU.EORI.PL0000000001", "did:web:ih.example.org:anonymous");
    private static final IShareContextIdentity EDWIN_IDENTITY =
            new IShareContextIdentity("edwin", "EU.EORI.PL0000000002", "did:web:ih.example.org:edwin");

    private static IShareIdentityRegistry registry(String defaultContextId) {
        return new IShareIdentityRegistry(defaultContextId, MONITOR);
    }

    /** A context configuration as the data space hub would write it at onboarding. */
    private static ParticipantContextConfig configFor(String contextId, String clientId,
                                                      String keySecret, String certSecret, String did) {
        var cfg = mock(ParticipantContextConfig.class);
        when(cfg.getString(any(), any(), any())).thenReturn(null);
        when(cfg.getString(eq(contextId), eq(IShareIdentityRegistry.KEY_CLIENT_ID), any())).thenReturn(clientId);
        when(cfg.getString(eq(contextId), eq(IShareIdentityRegistry.KEY_VAULT_KEY_SECRET), any())).thenReturn(keySecret);
        when(cfg.getString(eq(contextId), eq(IShareIdentityRegistry.KEY_VAULT_CERT_SECRET), any())).thenReturn(certSecret);
        when(cfg.getString(eq(contextId), eq(IShareIdentityRegistry.KEY_PARTICIPANT_DID), any())).thenReturn(did);
        return cfg;
    }

    private static IShareTokenServiceFactory factory() {
        return new IShareTokenServiceFactory("https://pr.example.org", null, MONITOR, null, null);
    }

    /** The default identity as the connector's flat settings build it, carrying the dataspace aud. */
    private static IShareTokenService defaultTokenService() {
        return factory().create(DEFAULT_IDENTITY.partyId(), null, PR_AUD, "key", "cert");
    }

    @Test
    void resolvesOwnIdentityPerContext() {
        var registry = registry(DEFAULT_CTX);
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
        var registry = registry(DEFAULT_CTX);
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
        var registry = registry(null);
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
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.register(EDWIN_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.hasOwnIdentity("edwin")).isTrue();
        assertThat(registry.hasOwnIdentity("not-configured")).isFalse();
        assertThat(registry.hasOwnIdentity(null)).isFalse();
        assertThat(registry.contexts()).containsExactly(DEFAULT_CTX, "edwin");
    }

    @Test
    void withNoDefaultIdentityUnmatchedLookupsResolveToNothing() {
        var registry = registry(null);
        registry.register(EDWIN_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.identity("edwin")).isEqualTo(EDWIN_IDENTITY);
        assertThat(registry.identity("not-configured")).isNull();
        assertThat(registry.identity(null)).isNull();
    }

    @Test
    void emptyRegistryReportsItself() {
        assertThat(registry(DEFAULT_CTX).isEmpty()).isTrue();
    }

    /** A tenant onboarded after boot exists only in the participant context configuration. */
    @Test
    void resolvesAnIdentityWrittenIntoTheParticipantContextAfterBoot() {
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.enableRuntimeLookup(
                configFor("atos", "EU.EORI.NL0000000003", "ishare-key-atos", "ishare-cert-atos", null),
                factory());

        var identity = registry.identity("atos");
        assertThat(identity).isNotNull();
        assertThat(identity.partyId()).isEqualTo("EU.EORI.NL0000000003");
        assertThat(identity.contextId()).isEqualTo("atos");
        // no explicit did configured, so it is derived from the default participant id
        assertThat(identity.participantDid()).isEqualTo("did:web:ih.example.org:atos");
        assertThat(registry.hasOwnIdentity("atos")).isTrue();
        assertThat(registry.tokenService("atos")).isNotNull();
    }

    @Test
    void reusesTheSameTokenServiceWhileTheContextConfigurationIsUnchanged() {
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.enableRuntimeLookup(
                configFor("atos", "EU.EORI.NL0000000003", "ishare-key-atos", "ishare-cert-atos", null),
                factory());

        // rebuilding per request would throw away the party's PR token cache
        assertThat(registry.tokenService("atos")).isSameAs(registry.tokenService("atos"));
    }

    @Test
    void runtimeIdentityWithoutItsOwnKeyAndCertFallsBackToTheDefault() {
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.enableRuntimeLookup(configFor("atos", "EU.EORI.NL0000000003", null, null, null), factory());

        // signing another party's assertion with the default certificate is rejected by the PR
        assertThat(registry.identity("atos")).isEqualTo(DEFAULT_IDENTITY);
        assertThat(registry.hasOwnIdentity("atos")).isFalse();
    }

    @Test
    void bootConfigurationWinsOverTheParticipantContextConfiguration() {
        var registry = registry(DEFAULT_CTX);
        var bootToken = mock(IShareTokenService.class);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);
        registry.register(EDWIN_IDENTITY, bootToken, null);
        registry.enableRuntimeLookup(
                configFor("edwin", "EU.EORI.NL9999999999", "other-key", "other-cert", null),
                factory());

        assertThat(registry.identity("edwin")).isEqualTo(EDWIN_IDENTITY);
        assertThat(registry.tokenService("edwin")).isSameAs(bootToken);
    }

    /**
     * aud identifies the Participant Registry, not the caller. Mirroring iss would send the
     * tenant's own EORI and the PR would reject every token it signs.
     */
    @Test
    void onboardedTenantAddressesTheRegistryWithTheDataspaceAud() {
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, defaultTokenService(), null);
        registry.enableRuntimeLookup(
                configFor("atos", "EU.EORI.NL0000000003", "ishare-key-atos", "ishare-cert-atos", null),
                factory());

        var tokenService = registry.tokenService("atos");
        assertThat(tokenService.getAudience()).isEqualTo(PR_AUD);
        // iss is the party's own id, unlike aud
        assertThat(tokenService.getIssuer()).isEqualTo("EU.EORI.NL0000000003");
    }

    /** The hub writes the tenant's DSP identity as edc.participant.id in the same config block. */
    @Test
    void onboardedTenantTakesItsDidFromTheContextParticipantId() {
        var cfg = configFor("atos", "EU.EORI.NL0000000003", "ishare-key-atos", "ishare-cert-atos", null);
        when(cfg.getString(eq("atos"), eq("edc.participant.id"), any()))
                .thenReturn("did:web:virtual.ih.example.org:atos");

        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, defaultTokenService(), null);
        registry.enableRuntimeLookup(cfg, factory());

        assertThat(registry.identity("atos").participantDid()).isEqualTo("did:web:virtual.ih.example.org:atos");
    }

    @Test
    void withoutRuntimeLookupAnOnboardedContextStillInheritsTheDefault() {
        var registry = registry(DEFAULT_CTX);
        registry.registerDefault(DEFAULT_IDENTITY, mock(IShareTokenService.class), null);

        assertThat(registry.identity("atos")).isEqualTo(DEFAULT_IDENTITY);
        assertThat(registry.hasOwnIdentity("atos")).isFalse();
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
