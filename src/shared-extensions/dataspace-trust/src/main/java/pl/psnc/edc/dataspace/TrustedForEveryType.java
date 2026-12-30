/*
 *  Copyright (c) 2026 PSNC
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Apache License, Version 2.0 which is available at
 *  https://www.apache.org/licenses/LICENSE-2.0
 *
 *  SPDX-License-Identifier: Apache-2.0
 */

package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.CredentialValidationRule;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.spi.result.Result;

import java.util.HashSet;
import java.util.Set;

import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * The issuer is trusted for every type the credential carries. EDC's own rule is satisfied by any one of them, so an
 * issuer could add a type it is not trusted for and satisfy that type's policies.
 */
public class TrustedForEveryType implements CredentialValidationRule {

    private static final String BASE_TYPE = "VerifiableCredential";

    private final TrustedIssuerRegistry trustedIssuerRegistry;

    public TrustedForEveryType(TrustedIssuerRegistry trustedIssuerRegistry) {
        this.trustedIssuerRegistry = trustedIssuerRegistry;
    }

    @Override
    public Result<Void> apply(VerifiableCredential credential) {
        var issuer = credential.getIssuer();
        var types = new HashSet<>(credential.getType());
        types.remove(BASE_TYPE);
        var trusted = issuer.id() == null ? Set.<String>of() : trustedIssuerRegistry.getSupportedTypes(issuer);
        return trusted.contains(WILDCARD) || !types.isEmpty() && trusted.containsAll(types)
                ? Result.success()
                : Result.failure("Issuer '%s' is not trusted for every type of %s".formatted(issuer.id(), credential.getType()));
    }
}
