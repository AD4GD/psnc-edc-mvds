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

import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.iam.verifiablecredentials.rules.HasValidIssuer;
import org.eclipse.edc.iam.verifiablecredentials.rules.HasValidSubjectIds;
import org.eclipse.edc.iam.verifiablecredentials.rules.HasValidSubjectSchema;
import org.eclipse.edc.iam.verifiablecredentials.rules.IsInValidityPeriod;
import org.eclipse.edc.iam.verifiablecredentials.rules.IsNotRevoked;
import org.eclipse.edc.iam.verifiablecredentials.spi.VerifiableCredentialValidationService;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiablePresentationContainer;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.CredentialValidationRule;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.PresentationVerifier;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry;
import org.eclipse.edc.spi.result.Result;

import java.time.Clock;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;

import static org.eclipse.edc.spi.result.Result.failure;
import static org.eclipse.edc.spi.result.Result.success;

/** EDC's VerifiableCredentialValidationServiceImpl with the subject schema rule replaced by {@link SubjectSchemaRule}. */
public class SchemaAwareCredentialValidationService implements VerifiableCredentialValidationService {

    private final PresentationVerifier presentationVerifier;
    private final TrustedIssuerRegistry trustedIssuerRegistry;
    private final RevocationServiceRegistry revocationServiceRegistry;
    private final Clock clock;
    private final ObjectMapper mapper;

    public SchemaAwareCredentialValidationService(PresentationVerifier presentationVerifier, TrustedIssuerRegistry trustedIssuerRegistry,
                                                  RevocationServiceRegistry revocationServiceRegistry, Clock clock, ObjectMapper mapper) {
        this.presentationVerifier = presentationVerifier;
        this.trustedIssuerRegistry = trustedIssuerRegistry;
        this.revocationServiceRegistry = revocationServiceRegistry;
        this.clock = clock;
        this.mapper = mapper;
    }

    @Override
    public Result<Void> validate(List<VerifiablePresentationContainer> presentations, String audience, Collection<? extends CredentialValidationRule> additionalRules) {
        if (presentations.isEmpty()) {
            return failure("No presentations to validate");
        }
        return presentations.stream().map(container -> {
            var credentials = container.presentation().getCredentials();
            var holder = container.presentation().getHolder();
            return presentationVerifier.verifyPresentation(container, audience)
                    .compose(verified -> validateCredentials(credentials, holder, additionalRules));
        }).reduce(success(), Result::merge);
    }

    private Result<Void> validateCredentials(List<VerifiableCredential> credentials, String holder, Collection<? extends CredentialValidationRule> additionalRules) {
        var rules = new ArrayList<CredentialValidationRule>(List.of(
                new IsInValidityPeriod(clock),
                new HasValidSubjectIds(holder),
                new IsNotRevoked(revocationServiceRegistry),
                new HasValidIssuer(trustedIssuerRegistry),
                new SubjectSchemaRule(new HasValidSubjectSchema(mapper))));
        rules.addAll(additionalRules);

        return credentials.stream()
                .map(credential -> rules.stream().reduce(c -> success(), CredentialValidationRule::and).apply(credential))
                .reduce(Result::merge)
                .orElseGet(Result::success);
    }
}
