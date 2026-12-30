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

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import okhttp3.MediaType;
import okhttp3.Protocol;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;
import org.eclipse.edc.http.spi.EdcHttpClient;
import org.eclipse.edc.iam.did.spi.resolution.DidPublicKeyResolver;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.CredentialStatus;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.revocation.bitstringstatuslist.BitstringStatusListStatus;
import org.eclipse.edc.spi.iam.ClaimToken;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.token.spi.TokenValidationService;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class JwtBitstringStatusListRevocationServiceTest {
    private static final String URL = "https://vc-issuer.gdds.eu/status-list/673cbedb-8be7-4823-bcd1-df5570ef2e21";
    private static final String ENCODED_LIST = "uH4sIAAAAAAAA_-zAMQEAAADCIPunNsYeGAAAAAAAAAAAAAAAAAAAAJB7AAAA__-G0lSrAEAAAA";

    private final ObjectMapper mapper = new ObjectMapper().registerModule(new JavaTimeModule());
    private final EdcHttpClient httpClient = mock(EdcHttpClient.class);
    private final TokenValidationService tokenValidationService = mock(TokenValidationService.class);
    private final DidPublicKeyResolver didPublicKeyResolver = mock(DidPublicKeyResolver.class);

    @Test
    void acceptsVcJoseCoseStatusListWithoutVcClaim() throws Exception {
        var claims = ClaimToken.Builder.newInstance()
                .claims(Map.of(
                        "@context", List.of("https://www.w3.org/ns/credentials/v2"),
                        "id", URL,
                        "type", List.of("VerifiableCredential", "BitstringStatusListCredential"),
                        "issuer", Map.of("id", "did:web:vc-issuer.gdds.eu"),
                        "validFrom", "2026-11-16T08:57:22Z",
                        "credentialSubject", Map.of(
                                "id", URL + "#list",
                                "type", "BitstringStatusList",
                                "statusPurpose", "revocation",
                                "encodedList", ENCODED_LIST)))
                .build();
        when(tokenValidationService.validate(anyString(), any(), anyList())).thenReturn(Result.success(claims));
        when(httpClient.execute(any())).thenReturn(response());

        var service = new JwtBitstringStatusListRevocationService(mapper, 1000,
                List.of("application/vc+jwt"), httpClient, tokenValidationService, didPublicKeyResolver);

        var status = new CredentialStatus(URL + "#0", BitstringStatusListStatus.TYPE, Map.of(
                "statusListCredential", URL,
                "statusListIndex", "0",
                "statusPurpose", "revocation"));

        assertThat(service.checkValidity(status).getFailureMessages()).isEmpty();
    }

    // Exactly what the Data Space Hub signs (status_list_service.py): VC 1.1 `vc` claim, issuer as a
    // string, list encoded by the hub with bits 0, 7, 8, 42 and 131071 set.
    @Test
    void readsTheDataSpaceHubStatusList() throws Exception {
        var hubUrl = "https://data-space-hub.example/api/v1/status-lists/revocation";
        var hubList = "uH4sIAGW9BmsC_-3BQQEAAAQEsNNEVJqL4bNtJ0kHAAAAAAAAAAAAAAAAAAAA-FMHzP-QDQBAAAA";
        var claims = ClaimToken.Builder.newInstance()
                .claims(Map.of(
                        "iss", "did:web:data-space-hub.example",
                        "vc", Map.of(
                                "@context", List.of("https://www.w3.org/2018/credentials/v1"),
                                "id", hubUrl,
                                "type", List.of("VerifiableCredential", "BitstringStatusListCredential"),
                                "issuer", "did:web:data-space-hub.example",
                                "issuanceDate", "2026-11-25T12:00:00Z",
                                "credentialSubject", Map.of(
                                        "id", hubUrl + "#list",
                                        "type", "BitstringStatusList",
                                        "statusPurpose", "revocation",
                                        "encodedList", hubList))))
                .build();
        when(tokenValidationService.validate(anyString(), any(), anyList())).thenReturn(Result.success(claims));
        when(httpClient.execute(any())).thenAnswer(invocation -> response());

        var service = new JwtBitstringStatusListRevocationService(mapper, 1000,
                List.of("*/*"), httpClient, tokenValidationService, didPublicKeyResolver);

        assertThat(service.checkValidity(hubStatus(hubUrl, 42)).failed()).isTrue();
        assertThat(service.checkValidity(hubStatus(hubUrl, 131071)).failed()).isTrue();
        assertThat(service.checkValidity(hubStatus(hubUrl, 41)).getFailureMessages()).isEmpty();
    }

    // The hub stores credentialStatus in the Identity Hub manifest; the IH reads it with Jackson.
    @Test
    void identityHubReadsTheHubsStoredStatusEntry() throws Exception {
        var url = "https://data-space-hub.example/api/v1/status-lists/revocation";
        var stored = """
                {"id": "%1$s#7", "type": "BitstringStatusListEntry", "statusPurpose": "revocation",
                 "statusListIndex": "7", "statusListCredential": "%1$s"}""".formatted(url);

        var status = BitstringStatusListStatus.from(mapper.readValue(stored, CredentialStatus.class));

        assertThat(status.getStatusListIndex()).isEqualTo(7);
        assertThat(status.getStatusListCredential()).isEqualTo(url);
    }

    private static CredentialStatus hubStatus(String url, int index) {
        return new CredentialStatus(url + "#" + index, BitstringStatusListStatus.TYPE, Map.of(
                "statusListCredential", url,
                "statusListIndex", String.valueOf(index),
                "statusPurpose", "revocation"));
    }

    private Response response() {
        return new Response.Builder()
                .request(new Request.Builder().url(URL).build())
                .protocol(Protocol.HTTP_1_1)
                .code(200)
                .message("OK")
                .body(ResponseBody.create("jwt", MediaType.parse("application/vc+jwt")))
                .build();
    }
}
