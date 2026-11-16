/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package org.eclipse.edc.demo.dcp.revocation;

import org.eclipse.edc.iam.did.spi.resolution.DidPublicKeyResolver;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.revocation.bitstringstatuslist.BitstringStatusListStatus;
import org.eclipse.edc.http.spi.EdcHttpClient;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.token.spi.TokenValidationService;

import java.util.List;

@Extension(value = JwtBitstringRevocationExtension.NAME)
public class JwtBitstringRevocationExtension implements ServiceExtension {
    public static final String NAME = "iSHARE JWT Bitstring Status List Revocation";

    @Inject
    private RevocationServiceRegistry revocationServiceRegistry;
    @Inject
    private TypeManager typeManager;
    @Inject
    private EdcHttpClient httpClient;
    @Inject
    private TokenValidationService tokenValidationService;
    @Inject
    private DidPublicKeyResolver didPublicKeyResolver;

    @Setting(key = "edc.iam.credential.revocation.mimetype", defaultValue = "*/*")
    private String contentTypes;
    @Setting(key = "edc.iam.credential.revocation.cache.validity", defaultValue = "900000")
    private long cacheValidity;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var acceptedContentTypes = List.of(contentTypes.split(","));
        revocationServiceRegistry.addService(BitstringStatusListStatus.TYPE,
                new JwtBitstringStatusListRevocationService(typeManager.getMapper(), cacheValidity,
                        acceptedContentTypes, httpClient, tokenValidationService, didPublicKeyResolver));
    }
}
