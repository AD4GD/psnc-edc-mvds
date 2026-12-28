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

import org.eclipse.edc.iam.decentralizedclaims.spi.scope.ScopeExtractor;
import org.eclipse.edc.policy.context.request.spi.RequestPolicyContext;
import org.eclipse.edc.policy.model.Operator;

import java.util.Set;
import java.util.regex.Pattern;

/** Requests the credential whose claim a policy names, {@code .../claim/<credential type>/<path>}. */
class ClaimCredentialScopeExtractor implements ScopeExtractor {

    private static final Pattern CLAIM = Pattern.compile("https://w3id\\.org/psnc/policy/v1/claim/([A-Za-z][A-Za-z0-9]*)/.+");

    @Override
    public Set<String> extractScopes(Object leftValue, Operator operator, Object rightValue, RequestPolicyContext context) {
        var claim = CLAIM.matcher(String.valueOf(leftValue));
        return claim.matches() ? Set.of("org.eclipse.dspace.dcp.vc.type:%s:read".formatted(claim.group(1))) : Set.of();
    }
}
