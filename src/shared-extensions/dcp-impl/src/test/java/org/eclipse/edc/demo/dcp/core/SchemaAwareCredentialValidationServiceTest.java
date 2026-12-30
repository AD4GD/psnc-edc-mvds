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
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialFormat;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSchema;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialSubject;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.Issuer;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiablePresentation;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiablePresentationContainer;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.PresentationVerifier;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import pl.psnc.edc.dataspace.DataspaceTrust;
import pl.psnc.edc.dataspace.VerifiedCredentials;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Clock;
import java.time.Instant;
import java.util.List;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class SchemaAwareCredentialValidationServiceTest {

    private static final String ISSUER = "did:web:vc-issuer.example";
    private static final String HOLDER = "did:web:holder.example";
    private static final String TYPE = "TrustedParticipantCredential";
    // iSHARE's schema describes the whole credential, so the subject alone never satisfies it
    private static final String ISHARE_SCHEMA = "https://schemas.ishare.eu/v3/trusted-participant/schema.json";

    private final PresentationVerifier verifier = mock();
    private final DataspaceTrust trustedIssuers = mock();
    private final RevocationServiceRegistry revocations = mock();
    private final VerifiedCredentials verified = mock();
    private SchemaAwareCredentialValidationService service;

    @BeforeEach
    void setUp() {
        when(verifier.verifyPresentation(any(), any())).thenReturn(Result.success());
        when(trustedIssuers.getSupportedTypes(any())).thenReturn(Set.of(TYPE));
        when(trustedIssuers.check(any())).thenReturn(Result.success());
        when(revocations.checkValidity(any())).thenReturn(Result.success());
        service = new SchemaAwareCredentialValidationService(verifier, trustedIssuers, revocations, verified, Clock.systemUTC(), new ObjectMapper());
    }

    @Test
    void acceptsAnIShareCredentialWhoseSchemaDescribesTheWholeCredential() {
        assertThat(service.validate(List.of(presentationOf(credential(ISHARE_SCHEMA))), "aud").succeeded()).isTrue();
    }

    @Test
    void recordsOnlyCredentialsThatPassedEveryCheck() {
        var credential = credential(ISHARE_SCHEMA);
        service.validate(List.of(presentationOf(credential)), "aud");
        verify(verified).record("aud", HOLDER, List.of(credential));

        when(revocations.checkValidity(any())).thenReturn(Result.failure("revoked"));
        service.validate(List.of(presentationOf(credential(ISHARE_SCHEMA))), "other");
        verify(verified, never()).record(eq("other"), any(), any());
    }

    @Test
    void rejectsWhatTheSignedListRulesOut() {
        when(trustedIssuers.check(any())).thenReturn(Result.failure("blocked"));

        assertThat(service.validate(List.of(presentationOf(credential(ISHARE_SCHEMA))), "aud").getFailureDetail()).contains("blocked");
    }

    @Test
    void stillRejectsAnIShareCredentialFromAnUntrustedIssuer() {
        when(trustedIssuers.getSupportedTypes(any())).thenReturn(Set.of());

        assertThat(service.validate(List.of(presentationOf(credential(ISHARE_SCHEMA))), "aud").failed()).isTrue();
    }

    @Test
    void rejectsATypeTheIssuerIsNotTrustedForNextToOneItIs() {
        var withExtraType = VerifiableCredential.Builder.newInstance()
                .types(List.of("VerifiableCredential", TYPE, "MembershipCredential"))
                .issuer(new Issuer(ISSUER))
                .issuanceDate(Instant.now().minusSeconds(60))
                .credentialSubject(CredentialSubject.Builder.newInstance().id(HOLDER).claim("k", "v").build())
                .build();
        assertThat(service.validate(List.of(presentationOf(withExtraType)), "aud").failed()).isTrue();

        when(trustedIssuers.getSupportedTypes(any())).thenReturn(Set.of("*"));
        assertThat(service.validate(List.of(presentationOf(withExtraType)), "aud").succeeded()).isTrue();
    }

    @Test
    void stillRejectsASubjectIdThatIsNotThePresentationHolder() {
        var other = credential(ISHARE_SCHEMA, "did:web:someone.else");

        assertThat(service.validate(List.of(presentationOf(other)), "aud").failed()).isTrue();
    }

    @Test
    void stillValidatesTheSchemaOfOtherCredentials(@TempDir Path dir) throws IOException {
        var schema = Files.writeString(dir.resolve("schema.json"),
                "{\"$schema\":\"https://json-schema.org/draft/2020-12/schema\",\"type\":\"object\",\"required\":[\"missing\"]}");

        assertThat(service.validate(List.of(presentationOf(credential(schema.toUri().toString()))), "aud").failed()).isTrue();
    }

    @Test
    void acceptsACredentialWithoutASchema() {
        assertThat(service.validate(List.of(presentationOf(credential(null))), "aud").succeeded()).isTrue();
    }

    private static VerifiableCredential credential(String schema) {
        return credential(schema, HOLDER);
    }

    private static VerifiableCredential credential(String schema, String subject) {
        var builder = VerifiableCredential.Builder.newInstance()
                .types(List.of("VerifiableCredential", TYPE))
                .issuer(new Issuer(ISSUER))
                .issuanceDate(Instant.now().minusSeconds(60))
                .credentialSubject(CredentialSubject.Builder.newInstance().id(subject).claim("k", "v").build());
        if (schema != null) {
            builder.credentialSchema(new CredentialSchema(schema, "JsonSchema"));
        }
        return builder.build();
    }

    private static VerifiablePresentationContainer presentationOf(VerifiableCredential credential) {
        var presentation = VerifiablePresentation.Builder.newInstance().holder(HOLDER).credential(credential).type("VerifiablePresentation").build();
        return new VerifiablePresentationContainer("raw", CredentialFormat.VC2_0_JOSE, presentation);
    }
}
