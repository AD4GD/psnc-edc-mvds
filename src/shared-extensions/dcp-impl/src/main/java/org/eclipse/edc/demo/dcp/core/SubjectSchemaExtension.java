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

import org.eclipse.edc.iam.decentralizedclaims.core.DidConfigProvider;
import org.eclipse.edc.iam.decentralizedclaims.core.validation.SelfIssueIdTokenValidationAction;
import org.eclipse.edc.iam.decentralizedclaims.service.DcpIdentityService;
import org.eclipse.edc.iam.decentralizedclaims.spi.ClaimTokenCreatorFunction;
import org.eclipse.edc.iam.decentralizedclaims.spi.PresentationRequestService;
import org.eclipse.edc.iam.decentralizedclaims.spi.SecureTokenService;
import org.eclipse.edc.iam.decentralizedclaims.spi.scope.DcpScopeRegistry;
import org.eclipse.edc.iam.did.spi.resolution.DidPublicKeyResolver;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.PresentationVerifier;
import org.eclipse.edc.participantcontext.spi.config.ParticipantContextConfig;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.iam.IdentityService;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.token.spi.TokenValidationRulesRegistry;
import org.eclipse.edc.token.spi.TokenValidationService;
import pl.psnc.edc.dataspace.DataspaceTrust;
import pl.psnc.edc.dataspace.VerifiedCredentials;

import java.time.Clock;
import java.util.List;
import java.util.stream.Stream;

/**
 * Replaces EDC's DCP identity service with one built the same way (see DcpCoreExtension.createIdentityService) around
 * {@link SchemaAwareCredentialValidationService}, wrapped in {@link DefaultCredentialsRequiredIdentityService}. Injecting the presentation verifier orders this after DcpCoreExtension,
 * so this registration wins.
 */
public class SubjectSchemaExtension implements ServiceExtension {

    @Inject
    private SecureTokenService secureTokenService;
    @Inject
    private DataspaceTrust dataspaceTrust;
    @Inject
    private RevocationServiceRegistry revocationServiceRegistry;
    @Inject
    private VerifiedCredentials verifiedCredentials;
    @Inject
    private PresentationVerifier presentationVerifier;
    @Inject
    private PresentationRequestService presentationRequestService;
    @Inject
    private ClaimTokenCreatorFunction claimTokenFunction;
    @Inject
    private TokenValidationService tokenValidationService;
    @Inject
    private TokenValidationRulesRegistry rulesRegistry;
    @Inject
    private DidPublicKeyResolver didPublicKeyResolver;
    @Inject
    private ParticipantContextConfig participantContextConfig;
    @Inject
    private TypeManager typeManager;
    @Inject
    private DcpScopeRegistry dcpScopeRegistry;
    @Inject
    private Clock clock;

    @Provider
    public IdentityService identityService(ServiceExtensionContext context) {
        var didConfigProvider = new DidConfigProvider(participantContextConfig, context.getMonitor());
        var validationAction = new SelfIssueIdTokenValidationAction(tokenValidationService, rulesRegistry, didPublicKeyResolver, didConfigProvider);
        var validationService = new SchemaAwareCredentialValidationService(presentationVerifier, dataspaceTrust,
                revocationServiceRegistry, verifiedCredentials, clock, typeManager.getMapper());
        return new DefaultCredentialsRequiredIdentityService(scopes -> new DcpIdentityService(secureTokenService, didConfigProvider,
                validationAction, askingAlsoFor(scopes), claimTokenFunction, validationService), dcpScopeRegistry);
    }

    private PresentationRequestService askingAlsoFor(List<String> scopes) {
        return (participantContextId, ownDid, counterPartyDid, counterPartyToken, demanded) -> presentationRequestService
                .requestPresentation(participantContextId, ownDid, counterPartyDid, counterPartyToken,
                        Stream.concat(demanded.stream(), scopes.stream()).toList());
    }
}
