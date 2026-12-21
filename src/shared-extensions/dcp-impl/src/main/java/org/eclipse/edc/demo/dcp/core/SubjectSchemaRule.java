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

import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSchema;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.CredentialValidationRule;
import org.eclipse.edc.spi.result.Result;

/**
 * EDC's subject schema rule, skipped for credentials whose schemas all belong to iSHARE: those schemas describe the
 * whole credential, EDC validates only the credentialSubject against them and rejects every credential.
 */
public class SubjectSchemaRule implements CredentialValidationRule {

    static final String ISHARE_SCHEMA_PREFIX = "https://schemas.ishare.eu/";

    private final CredentialValidationRule delegate;

    public SubjectSchemaRule(CredentialValidationRule delegate) {
        this.delegate = delegate;
    }

    @Override
    public Result<Void> apply(VerifiableCredential credential) {
        var schemas = credential.getCredentialSchema();
        if (schemas != null && !schemas.isEmpty() && schemas.stream().map(CredentialSchema::id).allMatch(SubjectSchemaRule::isIShare)) {
            return Result.success();
        }
        return delegate.apply(credential);
    }

    private static boolean isIShare(String schemaId) {
        return schemaId != null && schemaId.startsWith(ISHARE_SCHEMA_PREFIX);
    }
}
