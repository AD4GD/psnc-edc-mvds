package org.eclipse.edc.sample.runtime;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Supplier;

import org.eclipse.edc.keys.KeyParserRegistryImpl;
import org.eclipse.edc.keys.keyparsers.JwkParser;
import org.eclipse.edc.keys.spi.KeyParserRegistry;
import org.eclipse.edc.spi.monitor.Monitor;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JWEAlgorithm;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.jwk.JWK;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.KeyUse;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;

import okhttp3.mockwebserver.Dispatcher;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import okhttp3.mockwebserver.RecordedRequest;

import static org.assertj.core.api.Assertions.assertThat;

class SignatureJwksPublicKeyResolverTest {

    private static final String SHARED_KID = "lHyVQamYPSPwW-sN1dCY1DbgnFhZEoLiocgbiTN5qow";

    private final ObjectMapper mapper = new ObjectMapper();
    private final RecordingMonitor monitor = new RecordingMonitor();
    private final KeyParserRegistry keyParserRegistry = new KeyParserRegistryImpl();
    private MockWebServer jwksServer;

    @BeforeEach
    void setUp() throws IOException {
        keyParserRegistry.register(new JwkParser(mapper, monitor));
        jwksServer = new MockWebServer();
        jwksServer.start();
    }

    @AfterEach
    void tearDown() throws IOException {
        jwksServer.shutdown();
    }

    @Test
    void resolvesKey_whenJwksIsConformant() throws JOSEException {
        // a stock Keycloak realm: a signing and an encryption key, each with its own key pair and kid
        var signatureKey = signatureKey("sig-kid");
        var encryptionKey = encryptionKey("enc-kid");
        var resolver = resolverFor(signatureKey, encryptionKey);

        var result = resolver.resolveKey("sig-kid");

        assertThat(result.succeeded()).isTrue();
        assertThat(result.getContent()).isEqualTo(signatureKey.toRSAPublicKey());
        assertThat(monitor.warnings()).isEmpty();
    }

    @Test
    void resolvesSignatureKey_whenEncryptionKeySharesTheKid() throws JOSEException {
        // distinct key material under one kid, so the assertion proves which entry was picked
        var signatureKey = signatureKey(SHARED_KID);
        var encryptionKey = encryptionKey(SHARED_KID);
        var resolver = resolverFor(encryptionKey, signatureKey);

        var result = resolver.resolveKey(SHARED_KID);

        assertThat(result.succeeded()).isTrue();
        assertThat(result.getContent()).isEqualTo(signatureKey.toRSAPublicKey());
        assertThat(monitor.warnings()).singleElement().asString()
                .contains("RFC 7517")
                .contains(SHARED_KID);
    }

    @Test
    void resolvesKey_whenOneKeyPairIsImportedAsBothSigAndEnc() throws JOSEException {
        // the shape a Keycloak realm produces when the same key pair is imported into the rsa and rsa-enc providers
        var keyPair = new RSAKeyGenerator(2048).keyID(SHARED_KID).generate();
        var signatureKey = withUse(keyPair, KeyUse.SIGNATURE, JWSAlgorithm.RS256);
        var encryptionKey = withUse(keyPair, KeyUse.ENCRYPTION, JWEAlgorithm.RSA_OAEP_256);
        var resolver = resolverFor(encryptionKey, signatureKey);

        var result = resolver.resolveKey(SHARED_KID);

        assertThat(result.succeeded()).isTrue();
        assertThat(result.getContent()).isEqualTo(keyPair.toRSAPublicKey());
    }

    @Test
    void reportsTheDuplicateOnlyOnce() throws JOSEException {
        var resolver = resolverFor(encryptionKey(SHARED_KID), signatureKey(SHARED_KID));

        resolver.resolveKey(SHARED_KID);
        resolver.resolveKey(SHARED_KID);
        resolver.resolveKey(SHARED_KID);

        assertThat(monitor.warnings()).hasSize(1);
    }

    @Test
    void fails_whenTwoSignatureKeysShareTheKid() throws JOSEException {
        var resolver = resolverFor(signatureKey(SHARED_KID), signatureKey(SHARED_KID));

        var result = resolver.resolveKey(SHARED_KID);

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureDetail())
                .contains("2 signature keys")
                .contains("Will abort!");
    }

    @Test
    void fails_whenOnlyAnEncryptionKeyMatches() throws JOSEException {
        var resolver = resolverFor(encryptionKey(SHARED_KID), encryptionKey(SHARED_KID));

        var result = resolver.resolveKey(SHARED_KID);

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureDetail()).contains("none of which can verify a signature");
    }

    @Test
    void warns_whenTheOnlyMatchIsAnEncryptionKey() throws JOSEException {
        // what a rotated realm key looks like: the token's kid now maps to the encryption key alone
        var encryptionKey = encryptionKey(SHARED_KID);
        var resolver = resolverFor(encryptionKey, signatureKey("other-kid"));

        var result = resolver.resolveKey(SHARED_KID);

        // behaviour matches EDC — the key is returned and signature verification fails downstream
        assertThat(result.succeeded()).isTrue();
        assertThat(monitor.warnings()).singleElement().asString()
                .contains("is not a signature key")
                .contains(SHARED_KID);
    }

    @Test
    void fails_whenKidIsNotInTheJwks() throws JOSEException {
        var resolver = resolverFor(signatureKey("sig-kid"));

        var result = resolver.resolveKey("some-other-kid");

        assertThat(result.failed()).isTrue();
        assertThat(result.getFailureDetail()).contains("did not contain a matching key");
    }

    private SignatureJwksPublicKeyResolver resolverFor(JWK... keys) {
        var body = new JWKSet(List.of(keys)).toString();
        jwksServer.setDispatcher(new Dispatcher() {
            @Override
            public MockResponse dispatch(RecordedRequest request) {
                return new MockResponse()
                        .setResponseCode(200)
                        .setHeader("Content-Type", "application/json")
                        .setBody(body);
            }
        });
        // cacheValidityMs = 0 disables caching, so every resolve really hits the server
        return SignatureJwksPublicKeyResolver.create(keyParserRegistry, jwksServer.url("/certs").toString(), monitor, 0);
    }

    private static RSAKey signatureKey(String kid) throws JOSEException {
        return withUse(new RSAKeyGenerator(2048).keyID(kid).generate(), KeyUse.SIGNATURE, JWSAlgorithm.RS256);
    }

    private static RSAKey encryptionKey(String kid) throws JOSEException {
        return withUse(new RSAKeyGenerator(2048).keyID(kid).generate(), KeyUse.ENCRYPTION, JWEAlgorithm.RSA_OAEP_256);
    }

    private static RSAKey withUse(RSAKey key, KeyUse use, com.nimbusds.jose.Algorithm algorithm) {
        return new RSAKey.Builder(key.toPublicJWK())
                .keyID(key.getKeyID())
                .keyUse(use)
                .algorithm(algorithm)
                .build();
    }

    /**
     * Collects warnings. Every {@link Monitor} method delegates to its {@link Supplier} variant, so overriding
     * that one captures both call styles.
     */
    private static class RecordingMonitor implements Monitor {
        private final List<String> warnings = new ArrayList<>();

        @Override
        public void warning(Supplier<String> supplier, Throwable... errors) {
            warnings.add(supplier.get());
        }

        List<String> warnings() {
            return warnings;
        }
    }
}
