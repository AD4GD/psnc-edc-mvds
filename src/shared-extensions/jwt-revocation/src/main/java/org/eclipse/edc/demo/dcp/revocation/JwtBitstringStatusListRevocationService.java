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

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.ws.rs.core.MediaType;
import okhttp3.Request;
import org.eclipse.edc.http.spi.EdcHttpClient;
import org.eclipse.edc.iam.did.spi.resolution.DidPublicKeyResolver;
import org.eclipse.edc.iam.verifiablecredentials.spi.RevocationListService;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialStatus;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.revocation.BitString;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.revocation.bitstringstatuslist.BitstringStatusListCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.revocation.bitstringstatuslist.BitstringStatusListStatus;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.token.spi.TokenValidationService;
import org.eclipse.edc.util.collection.Cache;

import java.io.IOException;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Set;

/**
 * Reads a BitstringStatusList credential from a VC-JOSE-COSE JWT. EDC 0.17's built-in
 * service only looks for a VC 1.1 {@code vc} claim; issuers that follow VC-JOSE-COSE put
 * the credential directly in the JWT claims set. This service accepts both shapes.
 */
public class JwtBitstringStatusListRevocationService implements RevocationListService {
    private final ObjectMapper objectMapper;
    private final Collection<String> acceptedContentTypes;
    private final EdcHttpClient httpClient;
    private final TokenValidationService tokenValidationService;
    private final DidPublicKeyResolver didPublicKeyResolver;
    private final Cache<String, BitstringStatusListCredential> cache;

    public JwtBitstringStatusListRevocationService(ObjectMapper mapper, long cacheValidity,
                                                   Collection<String> acceptedContentTypes,
                                                   EdcHttpClient httpClient,
                                                   TokenValidationService tokenValidationService,
                                                   DidPublicKeyResolver didPublicKeyResolver) {
        this.objectMapper = mapper.copy()
                .enable(DeserializationFeature.ACCEPT_SINGLE_VALUE_AS_ARRAY)
                .disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
        this.acceptedContentTypes = acceptedContentTypes;
        this.httpClient = httpClient;
        this.tokenValidationService = tokenValidationService;
        this.didPublicKeyResolver = didPublicKeyResolver;
        this.cache = new Cache<>(this::download, cacheValidity);
    }

    @Override
    public Result<Void> checkValidity(CredentialStatus credentialStatus) {
        try {
            var status = BitstringStatusListStatus.from(credentialStatus);
            if (status.getStatusSize() != 1) {
                return Result.failure("Unsupported statusSize: %d".formatted(status.getStatusSize()));
            }

            var credential = getCredential(status.getStatusListCredential());
            if (credential.failed()) {
                return credential.mapEmpty();
            }

            if (!status.getStatusListPurpose().equalsIgnoreCase(credential.getContent().statusPurpose())) {
                return Result.failure("Credential's statusPurpose value must match the status list purpose");
            }

            var bitstring = BitString.Parser.newInstance().parse(credential.getContent().encodedList());
            if (bitstring.failed()) {
                return bitstring.mapEmpty();
            }

            var set = bitstring.getContent().get(status.getStatusListIndex());
            return set
                    ? Result.failure("Credential status is '%s', status at index %d is '1'"
                    .formatted(status.getStatusListPurpose(), status.getStatusListIndex()))
                    : Result.success();
        } catch (IllegalArgumentException e) {
            return Result.failure(e.getMessage());
        }
    }

    @Override
    public Result<String> getStatusPurpose(VerifiableCredential credential) {
        if (credential.getCredentialStatus().isEmpty()) {
            return Result.success(null);
        }

        for (var credentialStatus : credential.getCredentialStatus()) {
            try {
                var status = BitstringStatusListStatus.from(credentialStatus);
                var list = getCredential(status.getStatusListCredential());
                if (list.failed()) {
                    return list.mapEmpty();
                }
                var bitstring = BitString.Parser.newInstance().parse(list.getContent().encodedList());
                if (bitstring.failed()) {
                    return bitstring.mapEmpty();
                }
                if (bitstring.getContent().get(status.getStatusListIndex())) {
                    return Result.success(status.getStatusListPurpose());
                }
            } catch (IllegalArgumentException e) {
                return Result.failure(e.getMessage());
            }
        }
        return Result.success(null);
    }

    private Result<BitstringStatusListCredential> getCredential(String url) {
        try {
            return Result.success(cache.get(url));
        } catch (IllegalArgumentException e) {
            return Result.failure(e.getMessage());
        }
    }

    private BitstringStatusListCredential download(String url) {
        var acceptHeader = String.join(",", acceptedContentTypes);
        var request = new Request.Builder()
                .url(url)
                .header("Accept", acceptHeader)
                .get()
                .build();

        try (var response = httpClient.execute(request)) {
            if (!response.isSuccessful()) {
                throw new IllegalArgumentException("Failed to download status list credential from %s: %d %s"
                        .formatted(url, response.code(), response.message()));
            }

            var body = response.body().string();
            if (acceptHeader.equals(MediaType.APPLICATION_JSON)) {
                return objectMapper.readValue(body, BitstringStatusListCredential.class);
            }

            var result = tokenValidationService.validate(body, didPublicKeyResolver, List.of());
            if (result.failed()) {
                throw new IllegalArgumentException("Validation of status list credential JWT failed: %s"
                        .formatted(result.getFailureDetail()));
            }

            var claims = result.getContent();
            Object credential = claims.getClaim("vc");
            if (credential == null) {
                // VC-JOSE-COSE: the credential fields are the JWT claims set; drop the
                // registered JWT claims that are not part of the credential.
                var credentialClaims = new HashMap<>(claims.getClaims());
                credentialClaims.keySet().removeAll(Set.of("iss", "sub", "aud", "exp", "nbf", "iat", "jti"));
                credential = credentialClaims;
            }
            return objectMapper.convertValue(credential, BitstringStatusListCredential.class);
        } catch (IOException e) {
            throw new EdcException(e);
        }
    }
}
