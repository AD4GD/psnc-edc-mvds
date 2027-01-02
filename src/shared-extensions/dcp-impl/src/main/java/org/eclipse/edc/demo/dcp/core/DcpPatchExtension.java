/*
 *  Copyright (c) 2024 Metaform Systems, Inc.
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 *
 *  Contributors:
 *       Metaform Systems, Inc. - initial API and implementation
 *
 */

package org.eclipse.edc.demo.dcp.core;

import org.eclipse.edc.iam.decentralizedclaims.spi.scope.ScopeExtractorRegistry;
import org.eclipse.edc.iam.decentralizedclaims.spi.verification.SignatureSuiteRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.VcConstants;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.security.signature.jws2020.Jws2020SignatureSuite;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.spi.types.TypeManager;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.transform.transformer.edc.to.JsonValueToGenericTypeTransformer;

import java.util.Map;

import static org.eclipse.edc.spi.constants.CoreConstants.JSON_LD;

public class DcpPatchExtension implements ServiceExtension {

    public static final String TRUSTED_ISSUERS_SETTING = "edc.trusted.issuers";
    private static final String TRUSTED_ISSUER_SETTINGS = "edc.iam.trustedissuer";

    @Inject
    private TypeManager typeManager;

    @Inject
    private SignatureSuiteRegistry signatureSuiteRegistry;

    @Inject
    private TrustedIssuerRegistry trustedIssuerRegistry;

    @Inject
    private ScopeExtractorRegistry scopeExtractorRegistry;
    @Inject
    private TypeTransformerRegistry typeTransformerRegistry;

    @Override
    public void initialize(ServiceExtensionContext context) {

        // register signature suite
        var suite = new Jws2020SignatureSuite(typeManager.getMapper(JSON_LD));
        signatureSuiteRegistry.register(VcConstants.JWS_2020_SIGNATURE_SUITE, suite);

        var trustedIssuersRaw = context.getSetting(TRUSTED_ISSUERS_SETTING, "[]");
        try {
            var issuers = TrustedIssuers.parse(typeManager.getMapper(), trustedIssuersRaw);
            if (!issuers.isEmpty()) {
                context.getMonitor().warning("'%s' is deprecated and will be removed, use 'edc.iam.trustedissuer.<alias>.id' and '.supportedtypes'".formatted(TRUSTED_ISSUERS_SETTING));
            }
            TrustedIssuers.dropConfigured(issuers, context.getConfig(TRUSTED_ISSUER_SETTINGS));
            issuers.forEach((did, types) -> {
                context.getMonitor().info("Registering trusted issuer: %s for types %s".formatted(did, types));
                types.forEach(type -> trustedIssuerRegistry.register(new Issuer(did, Map.of()), type));
            });
        } catch (Exception e) {
            context.getMonitor().severe("Failed to parse trusted issuers JSON from '%s': %s".formatted(TRUSTED_ISSUERS_SETTING, e.getMessage()));
        }

        // register scope extractors
        scopeExtractorRegistry.registerScopeExtractor(new DataAccessCredentialScopeExtractor());
        scopeExtractorRegistry.registerScopeExtractor(new IShareCredentialScopeExtractor());
        scopeExtractorRegistry.registerScopeExtractor(new ClaimCredentialScopeExtractor());


        typeTransformerRegistry.register(new JsonValueToGenericTypeTransformer(typeManager, JSON_LD));
    }
}
