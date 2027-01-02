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

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.spi.system.configuration.Config;

import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.Map;
import java.util.Set;

import static org.eclipse.edc.iam.verifiablecredentials.spi.validation.TrustedIssuerRegistry.WILDCARD;

/**
 * Parses {@code edc.trusted.issuers}: a JSON array whose entries are either a DID, trusted for
 * every credential type, or {@code {"id": "<did>", "supportedTypes": ["<type>", ...]}}.
 */
final class TrustedIssuers {

    private TrustedIssuers() {
    }

    static Map<String, Set<String>> parse(ObjectMapper mapper, String json) throws JsonProcessingException {
        var root = mapper.readTree(json);
        if (!root.isArray()) {
            throw new IllegalArgumentException("expected a JSON array");
        }
        var issuers = new LinkedHashMap<String, Set<String>>();
        for (var entry : root) {
            if (entry.isTextual()) {
                var did = entry.asText().trim();
                if (!did.isEmpty()) {
                    issuers.computeIfAbsent(did, k -> new LinkedHashSet<>()).add(WILDCARD);
                }
            } else if (entry.isObject()) {
                issuers.computeIfAbsent(requireDid(entry), k -> new LinkedHashSet<>()).addAll(requireTypes(entry));
            } else {
                throw new IllegalArgumentException("unsupported entry: " + entry);
            }
        }
        return issuers;
    }

    /** An issuer the new keys name has its types there; a leftover deprecated entry would trust it for every type. */
    static void dropConfigured(Map<String, Set<String>> issuers, Config trustedIssuerSettings) {
        trustedIssuerSettings.partition().map(issuer -> issuer.getString("id", "").trim()).forEach(issuers::remove);
    }

    private static String requireDid(JsonNode entry) {
        var did = entry.path("id").asText("").trim();
        if (did.isEmpty()) {
            throw new IllegalArgumentException("entry without 'id': " + entry);
        }
        return did;
    }

    // An object entry without types would silently mean "nothing" or "everything"; both are wrong.
    private static Set<String> requireTypes(JsonNode entry) {
        var types = new LinkedHashSet<String>();
        entry.path("supportedTypes").forEach(type -> {
            if (!type.asText("").isBlank()) {
                types.add(type.asText().trim());
            }
        });
        if (types.isEmpty()) {
            throw new IllegalArgumentException("entry without 'supportedTypes': " + entry);
        }
        return types;
    }
}
