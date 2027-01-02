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
import org.eclipse.edc.spi.system.configuration.ConfigFactory;
import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.Set;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class TrustedIssuersTest {
    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void plainDidIsTrustedForEveryType() throws Exception {
        assertThat(TrustedIssuers.parse(mapper, "[\"did:web:dsh\", \" \"]"))
                .isEqualTo(Map.of("did:web:dsh", Set.of("*")));
    }

    @Test
    void objectEntryIsTrustedOnlyForItsTypes() throws Exception {
        var json = "[\"did:web:dsh\", {\"id\": \"did:web:ishare\", \"supportedTypes\": [\"PartyIdCredential\", \"FrameworkComplianceCredential\"]}]";

        assertThat(TrustedIssuers.parse(mapper, json)).isEqualTo(Map.of(
                "did:web:dsh", Set.of("*"),
                "did:web:ishare", Set.of("PartyIdCredential", "FrameworkComplianceCredential")));
    }

    @Test
    void leftoverEntryDoesNotWidenAnIssuerNamedByTheNewKeys() throws Exception {
        var issuers = TrustedIssuers.parse(mapper, "[\"did:web:dsh\", \"did:web:old\"]");

        TrustedIssuers.dropConfigured(issuers, ConfigFactory.fromMap(Map.of("hub.id", "did:web:dsh", "hub.supportedtypes", "[\"MembershipCredential\"]")));

        assertThat(issuers).isEqualTo(Map.of("did:web:old", Set.of("*")));
    }

    @Test
    void objectEntryWithoutTypesIsRejected() {
        assertThatThrownBy(() -> TrustedIssuers.parse(mapper, "[{\"id\": \"did:web:ishare\"}]"))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> TrustedIssuers.parse(mapper, "[{\"id\": \"did:web:ishare\", \"supportedTypes\": []}]"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void objectEntryWithoutIdIsRejected() {
        assertThatThrownBy(() -> TrustedIssuers.parse(mapper, "[{\"supportedTypes\": [\"PartyIdCredential\"]}]"))
                .isInstanceOf(IllegalArgumentException.class);
    }
}
