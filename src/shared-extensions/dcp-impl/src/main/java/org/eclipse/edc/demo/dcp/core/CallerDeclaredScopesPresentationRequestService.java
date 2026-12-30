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

import com.nimbusds.jwt.SignedJWT;
import org.eclipse.edc.iam.decentralizedclaims.lib.DefaultPresentationRequestService;
import org.eclipse.edc.iam.decentralizedclaims.spi.CredentialServiceClient;
import org.eclipse.edc.iam.decentralizedclaims.spi.CredentialServiceUrlResolver;
import org.eclipse.edc.iam.decentralizedclaims.spi.PresentationRequestService;
import org.eclipse.edc.iam.decentralizedclaims.spi.SecureTokenService;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiablePresentationContainer;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.text.ParseException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Adds credential types the caller declares in its DCP access token to the presentation request. Closed list: a
 * provider never asks for more than the caller itself said it can present.
 */
public class CallerDeclaredScopesPresentationRequestService implements PresentationRequestService {

    private static final String SCOPE_PREFIX = "org.eclipse.dspace.dcp.vc.type:";
    private static final String SCOPE_SUFFIX = ":read";

    public static final String FEDERATED_CATALOG_CREDENTIAL_TYPE = "FederatedCatalogCredential";
    public static final Set<String> DECLARABLE_CREDENTIAL_TYPES = Set.of(FEDERATED_CATALOG_CREDENTIAL_TYPE);

    private final PresentationRequestService delegate;
    private final Monitor monitor;

    public CallerDeclaredScopesPresentationRequestService(SecureTokenService secureTokenService,
                                                          CredentialServiceUrlResolver credentialServiceUrlResolver,
                                                          CredentialServiceClient credentialServiceClient,
                                                          Monitor monitor) {
        this(new DefaultPresentationRequestService(secureTokenService, credentialServiceUrlResolver, credentialServiceClient), monitor);
    }

    CallerDeclaredScopesPresentationRequestService(PresentationRequestService delegate, Monitor monitor) {
        this.delegate = delegate;
        this.monitor = monitor;
    }

    @Override
    public Result<List<VerifiablePresentationContainer>> requestPresentation(String participantContextId, String ownDid,
                                                                             String counterPartyDid, String counterPartyToken,
                                                                             List<String> scopes) {
        return delegate.requestPresentation(participantContextId, ownDid, counterPartyDid, counterPartyToken,
                withDeclaredTypes(counterPartyDid, counterPartyToken, scopes));
    }

    static boolean isDeclarable(String scope) {
        return DECLARABLE_CREDENTIAL_TYPES.stream().anyMatch(type -> scope.equals(SCOPE_PREFIX + type + SCOPE_SUFFIX));
    }

    private List<String> withDeclaredTypes(String counterPartyDid, String accessToken, List<String> scopes) {
        var declared = declaredScopes(accessToken);
        if (declared.isEmpty()) {
            return scopes;
        }

        var requested = new ArrayList<>(scopes);
        for (var type : DECLARABLE_CREDENTIAL_TYPES) {
            var scope = SCOPE_PREFIX + type + SCOPE_SUFFIX;
            if (declared.contains(scope) && !requested.contains(scope)) {
                monitor.debug("Requesting %s from %s: declared in the caller's access token".formatted(type, counterPartyDid));
                requested.add(scope);
            }
        }
        return requested;
    }

    // The token is already verified by the DCP token validation, and the holder verifies it again before use.
    private static Set<String> declaredScopes(String accessToken) {
        if (accessToken == null || accessToken.isBlank()) {
            return Set.of();
        }
        try {
            var scope = SignedJWT.parse(accessToken).getJWTClaimsSet().getStringClaim("scope");
            return scope == null || scope.isBlank() ? Set.of() : new HashSet<>(Arrays.asList(scope.split(" ")));
        } catch (ParseException e) {
            return Set.of();
        }
    }
}
