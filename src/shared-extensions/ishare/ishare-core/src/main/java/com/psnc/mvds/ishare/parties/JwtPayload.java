package com.psnc.mvds.ishare.parties;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.util.Base64;

/**
 * Decodes the payload segment of a JWT without verifying its signature. The iShare PR responses
 * ({@code parties_token}) and party capabilities ({@code capabilities_token}) are signed JWTs; the
 * consumers here only need their claims. Signature verification against the iSHARE trusted list is
 * a deliberate non-goal (same trust level as manually maintained registrations).
 */
public final class JwtPayload {

    private JwtPayload() {
    }

    public static JsonNode decode(String jwt, ObjectMapper mapper) throws IOException {
        var parts = jwt.split("\\.");
        if (parts.length < 2) {
            throw new IOException("Not a JWT: expected header.payload[.signature] structure");
        }
        byte[] payload = Base64.getUrlDecoder().decode(parts[1]);
        return mapper.readTree(payload);
    }
}
