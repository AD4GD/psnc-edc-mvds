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

import org.eclipse.edc.connector.controlplane.contract.spi.types.negotiation.ContractRequestMessage;
import org.eclipse.edc.connector.controlplane.transfer.spi.types.protocol.TransferRequestMessage;
import org.eclipse.edc.iam.decentralizedclaims.spi.scope.ScopeExtractor;
import org.eclipse.edc.policy.context.request.spi.RequestPolicyContext;
import org.eclipse.edc.policy.model.Operator;

import java.util.Set;

/**
 * Asks for what a policy names only with the two messages on which the provider evaluates it. EDC applies the extractors to
 * every message of a negotiation or transfer, so a consumer would ask the provider for the same credentials.
 */
class ConsumerCredentialScopeExtractor implements ScopeExtractor {

    private final ScopeExtractor delegate;

    ConsumerCredentialScopeExtractor(ScopeExtractor delegate) {
        this.delegate = delegate;
    }

    @Override
    public Set<String> extractScopes(Object leftValue, Operator operator, Object rightValue, RequestPolicyContext context) {
        var message = context.requestContext().getMessage();
        return message instanceof ContractRequestMessage || message instanceof TransferRequestMessage
                ? delegate.extractScopes(leftValue, operator, rightValue, context)
                : Set.of();
    }
}
