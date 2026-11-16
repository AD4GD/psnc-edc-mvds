/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package org.eclipse.edc.demo.ih.presentation;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialFormat;
import org.eclipse.edc.identityhub.spi.verifiablecredentials.generator.PresentationCreatorRegistry;
import org.eclipse.edc.jwt.spi.signer.JwsSignerProvider;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.token.JwtGenerationService;

@Extension(value = ISharePresentationExtension.NAME)
public class ISharePresentationExtension implements ServiceExtension {
    public static final String NAME = "iSHARE VC 2.0 presentation generator";

    @Inject
    private PresentationCreatorRegistry presentationCreatorRegistry;
    @Inject
    private JwsSignerProvider jwsSignerProvider;
    @Inject
    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        presentationCreatorRegistry.addCreator(
                new IShareJwtEnvelopedPresentationGenerator(monitor, new JwtGenerationService(jwsSignerProvider)),
                CredentialFormat.VC2_0_JOSE);
    }
}
