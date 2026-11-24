/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package org.eclipse.edc.demo.dcp.core;

import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import org.eclipse.edc.iam.decentralizedclaims.spi.PresentationRequestService;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiablePresentationContainer;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class CallerDeclaredScopesPresentationRequestServiceTest {

    private static final String CALLER = "did:web:caller";
    private static final String MEMBERSHIP_SCOPE = "org.eclipse.dspace.dcp.vc.type:TrustedParticipantCredential:read";
    private static final String CATALOG_SCOPE = "org.eclipse.dspace.dcp.vc.type:FederatedCatalogCredential:read";

    private final PresentationRequestService delegate = mock();
    private final Monitor monitor = mock();
    private final CallerDeclaredScopesPresentationRequestService service =
            new CallerDeclaredScopesPresentationRequestService(delegate, monitor);

    @BeforeEach
    void setUp() {
        when(delegate.requestPresentation(any(), any(), any(), any(), any())).thenReturn(Result.success(List.<VerifiablePresentationContainer>of()));
    }

    @Test
    void addsTheCatalogScopeWhenTheCallerDeclaresIt() throws Exception {
        assertThat(requestedScopes(token(CATALOG_SCOPE), List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE, CATALOG_SCOPE);
        verify(monitor).debug(contains("FederatedCatalogCredential"));
    }

    @Test
    void ignoresTypesOutsideTheClosedList() throws Exception {
        var otherScope = "org.eclipse.dspace.dcp.vc.type:DataProcessorCredential:read";

        assertThat(requestedScopes(token(otherScope), List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE);
    }

    @Test
    void leavesScopesUnchangedWithoutADeclaration() throws Exception {
        assertThat(requestedScopes(token(MEMBERSHIP_SCOPE), List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE);
    }

    @Test
    void leavesScopesUnchangedWithoutAScopeClaim() throws Exception {
        assertThat(requestedScopes(token(null), List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE);
    }

    @Test
    void leavesScopesUnchangedForAnUnreadableToken() {
        assertThat(requestedScopes("not-a-jwt", List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE);
    }

    @Test
    void leavesScopesUnchangedWithoutAToken() {
        assertThat(requestedScopes(null, List.of(MEMBERSHIP_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE);
    }

    @Test
    void doesNotDuplicateAScopeAlreadyRequested() throws Exception {
        assertThat(requestedScopes(token(CATALOG_SCOPE), List.of(MEMBERSHIP_SCOPE, CATALOG_SCOPE)))
                .containsExactly(MEMBERSHIP_SCOPE, CATALOG_SCOPE);
    }

    @Test
    void passesTheRequestThroughToTheDelegate() throws Exception {
        var accessToken = token(CATALOG_SCOPE);

        service.requestPresentation("participant-context", "did:web:provider", CALLER, accessToken, List.of());

        verify(delegate).requestPresentation("participant-context", "did:web:provider", CALLER, accessToken, List.of(CATALOG_SCOPE));
    }

    private List<String> requestedScopes(String accessToken, List<String> scopes) {
        service.requestPresentation("participant-context", "did:web:provider", CALLER, accessToken, scopes);

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<String>> captor = ArgumentCaptor.forClass(List.class);
        verify(delegate).requestPresentation(any(), any(), any(), any(), captor.capture());
        return captor.getValue();
    }

    private static String token(String scope) throws Exception {
        var claims = new JWTClaimsSet.Builder();
        if (scope != null) {
            claims.claim("scope", scope);
        }
        var jwt = new SignedJWT(new JWSHeader(JWSAlgorithm.HS256), claims.build());
        jwt.sign(new MACSigner(new byte[32]));
        return jwt.serialize();
    }
}
