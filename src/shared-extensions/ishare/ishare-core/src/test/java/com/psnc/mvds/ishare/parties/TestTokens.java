package com.psnc.mvds.ishare.parties;

import java.nio.charset.StandardCharsets;
import java.util.Base64;

/**
 * Builds structurally valid (but unsigned) JWTs for parser tests — the parsers decode payloads
 * without signature verification.
 */
public final class TestTokens {

    private TestTokens() {
    }

    public static String jwtWithPayload(String payloadJson) {
        var encoder = Base64.getUrlEncoder().withoutPadding();
        var header = encoder.encodeToString("{\"alg\":\"RS256\",\"typ\":\"JWT\"}".getBytes(StandardCharsets.UTF_8));
        var payload = encoder.encodeToString(payloadJson.getBytes(StandardCharsets.UTF_8));
        var signature = encoder.encodeToString("test-signature".getBytes(StandardCharsets.UTF_8));
        return header + "." + payload + "." + signature;
    }
}
