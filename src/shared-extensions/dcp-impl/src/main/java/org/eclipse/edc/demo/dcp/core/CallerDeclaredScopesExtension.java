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

import org.eclipse.edc.iam.decentralizedclaims.spi.CredentialServiceClient;
import org.eclipse.edc.iam.decentralizedclaims.spi.PresentationRequestService;
import org.eclipse.edc.iam.decentralizedclaims.spi.SecureTokenService;
import org.eclipse.edc.iam.decentralizedclaims.service.DidCredentialServiceUrlResolver;
import org.eclipse.edc.iam.did.spi.resolution.DidResolverRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

/**
 * Replaces EDC's default presentation request service with {@link CallerDeclaredScopesPresentationRequestService}.
 */
public class CallerDeclaredScopesExtension implements ServiceExtension {

    @Inject
    private SecureTokenService secureTokenService;

    @Inject
    private DidResolverRegistry didResolverRegistry;

    @Inject
    private CredentialServiceClient credentialServiceClient;

    @Provider
    public PresentationRequestService presentationRequestService(ServiceExtensionContext context) {
        var urlResolver = new DidCredentialServiceUrlResolver(didResolverRegistry);
        return new CallerDeclaredScopesPresentationRequestService(secureTokenService, urlResolver, credentialServiceClient, context.getMonitor());
    }
}
