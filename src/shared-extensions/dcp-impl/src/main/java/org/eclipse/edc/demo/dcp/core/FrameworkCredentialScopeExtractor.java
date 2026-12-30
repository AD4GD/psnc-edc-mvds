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

import java.util.Arrays;
import java.util.Set;
import java.util.stream.Collectors;

/** Asks for the attribute credentials that an {@code attribute} constraint names and for the access authorization of an {@code authorization} one. */
class FrameworkCredentialScopeExtractor implements ScopeExtractor {

    private static final String NAMESPACE = "https://w3id.org/psnc/policy/v1/";

    @Override
    public Set<String> extractScopes(Object leftValue, Operator operator, Object rightValue, RequestPolicyContext context) {
        if ((NAMESPACE + "authorization").equals(leftValue)) {
            return Set.of(scope("AccessAuthorizationCredential"));
        }
        if ((NAMESPACE + "attribute").equals(leftValue) && rightValue instanceof String types) {
            return Arrays.stream(types.split(",")).map(String::trim).filter(type -> !type.isEmpty())
                    .map(FrameworkCredentialScopeExtractor::scope).collect(Collectors.toSet());
        }
        return Set.of();
    }

    private static String scope(String type) {
        return "org.eclipse.dspace.dcp.vc.type:%s:read".formatted(type);
    }
}
