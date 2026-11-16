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

class IShareCredentialScopeExtractor implements ScopeExtractor {
    public static final String ISHARE_CREDENTIAL_CONSTRAINT = "iSHARE.credential";
    private static final String EDC_NAMESPACE = "https://w3id.org/edc/v0.0.1/ns/";
    private static final String CREDENTIAL_TYPE_NAMESPACE = "org.eclipse.dspace.dcp.vc.type";

    @Override
    public Set<String> extractScopes(Object leftValue, Operator operator, Object rightValue, RequestPolicyContext context) {
        if (leftValue instanceof String left
                && (ISHARE_CREDENTIAL_CONSTRAINT.equals(left)
                || (EDC_NAMESPACE + ISHARE_CREDENTIAL_CONSTRAINT).equals(left)
                || ("edc:" + ISHARE_CREDENTIAL_CONSTRAINT).equals(left))
                && rightValue instanceof String type && !type.isBlank()) {
            return Set.of("%s:%s:read".formatted(CREDENTIAL_TYPE_NAMESPACE, type));
        }
        return Set.of();
    }
}
