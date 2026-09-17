package org.eclipse.edc.sample.runtime;

import java.net.MalformedURLException;
import java.net.URI;
import java.security.PublicKey;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;

import org.eclipse.edc.keys.spi.KeyParserRegistry;
import org.eclipse.edc.keys.spi.PublicKeyResolver;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.jetbrains.annotations.Nullable;

import com.nimbusds.jose.KeySourceException;
import com.nimbusds.jose.jwk.JWK;
import com.nimbusds.jose.jwk.JWKMatcher;
import com.nimbusds.jose.jwk.JWKSelector;
import com.nimbusds.jose.jwk.KeyOperation;
import com.nimbusds.jose.jwk.KeyUse;
import com.nimbusds.jose.jwk.source.JWKSource;
import com.nimbusds.jose.jwk.source.JWKSourceBuilder;
import com.nimbusds.jose.proc.SecurityContext;
import com.nimbusds.jose.proc.SimpleSecurityContext;

import static com.nimbusds.jose.jwk.source.JWKSourceBuilder.DEFAULT_CACHE_REFRESH_TIMEOUT;
import static com.nimbusds.jose.jwk.source.JWKSourceBuilder.DEFAULT_RATE_LIMIT_MIN_INTERVAL;
import static com.nimbusds.jose.jwk.source.JWKSourceBuilder.DEFAULT_REFRESH_AHEAD_TIME;

/**
 * A {@link PublicKeyResolver} that resolves a JWK Set from a URL and tolerates JWK Sets in which a
 * signature key and an encryption key share one {@code kid}.
 * <p>
 * EDC's own {@code JwksPublicKeyResolver} selects candidates by {@code kid} alone and aborts as soon as
 * more than one key matches. Keycloak derives the {@code kid} of an <em>imported</em> key from the public
 * key itself ({@code KeyUtils.createKeyId}), so a realm that imports one key pair into both the {@code rsa}
 * (use=sig) and {@code rsa-enc} (use=enc) providers publishes two entries under a single {@code kid}. Every
 * delegated-auth request then fails, and the only symptom a user sees is a 401 that looks like a missing
 * permission.
 * <p>
 * An encryption key can never verify a signature, so narrowing the candidates by {@code use}/{@code key_ops}
 * is safe: for a JWK Set with unique {@code kid}s this class behaves exactly like the EDC original, and for a
 * JWK Set with a duplicated {@code kid} it picks the one key that could have signed the token. Duplicate
 * {@code kid}s are reported once per key id so the IdP-side misconfiguration stays visible.
 */
public class SignatureJwksPublicKeyResolver implements PublicKeyResolver {

    private final KeyParserRegistry keyParserRegistry;
    private final Monitor monitor;
    private final JWKSource<SecurityContext> jwkSource;
    private final String jwksUrl;
    private final Set<String> reportedDuplicates = ConcurrentHashMap.newKeySet();

    private SignatureJwksPublicKeyResolver(KeyParserRegistry keyParserRegistry, Monitor monitor,
                                           JWKSource<SecurityContext> jwkSource, String jwksUrl) {
        this.keyParserRegistry = keyParserRegistry;
        this.monitor = monitor;
        this.jwkSource = jwkSource;
        this.jwksUrl = jwksUrl;
    }

    /**
     * Creates a new resolver. The JWK source is wired exactly like the one in EDC's {@code auth-delegated}
     * so that cache, rate-limit and refresh-ahead behaviour stays unchanged.
     *
     * @param keyParserRegistry registry used to turn the selected JWK into a {@link PublicKey}
     * @param jwksUrl           URL of the JWK Set
     * @param monitor           a monitor
     * @param cacheValidityMs   time in ms that keys may be cached locally; 0 disables all caching
     * @throws EdcException if the jwksUrl is malformed
     */
    public static SignatureJwksPublicKeyResolver create(KeyParserRegistry keyParserRegistry, String jwksUrl,
                                                        Monitor monitor, long cacheValidityMs) {
        try {
            var builder = JWKSourceBuilder.create(URI.create(jwksUrl).toURL()).retrying(false);
            if (cacheValidityMs > 0) {
                builder.cache(cacheValidityMs, DEFAULT_CACHE_REFRESH_TIMEOUT);

                // rate-limit must be < cache TTL, this would cause the cache to be refreshed more often than allowed
                if (cacheValidityMs < DEFAULT_RATE_LIMIT_MIN_INTERVAL) {
                    builder.rateLimited(cacheValidityMs - 1);
                }
                // cache TTL must be > refresh-ahead time plus refresh timeout
                if (cacheValidityMs < DEFAULT_REFRESH_AHEAD_TIME + DEFAULT_CACHE_REFRESH_TIMEOUT) {
                    builder.refreshAheadCache(false);
                }
            } else {
                builder.cache(false);
                builder.rateLimited(false);
                builder.refreshAheadCache(false);
            }
            return new SignatureJwksPublicKeyResolver(keyParserRegistry, monitor, builder.build(), jwksUrl);
        } catch (MalformedURLException e) {
            monitor.warning("Malformed JWK URL: " + jwksUrl, e);
            throw new EdcException(e);
        }
    }

    @Override
    public Result<PublicKey> resolveKey(@Nullable String keyId) {
        var matcher = Optional.ofNullable(keyId)
                .map(kid -> new JWKMatcher.Builder().keyID(kid).build())
                .orElseGet(() -> new JWKMatcher.Builder().build());

        List<JWK> matching;
        try {
            matching = jwkSource.get(new JWKSelector(matcher), new SimpleSecurityContext());
        } catch (KeySourceException e) {
            monitor.warning("Error while retrieving JWKSet", e);
            return Result.failure("Error while retrieving JWKSet: " + e.getMessage());
        }

        if (matching.isEmpty()) {
            var msg = "JWKSet did not contain a matching key (desired keyId: '%s')".formatted(keyId);
            monitor.warning(msg);
            return Result.failure(msg);
        }

        var candidates = matching;
        if (candidates.size() > 1) {
            candidates = matching.stream().filter(SignatureJwksPublicKeyResolver::canVerify).toList();
            if (candidates.size() == 1) {
                reportDuplicate(keyId, matching);
            }
        } else if (!canVerify(matching.get(0))) {
            // Behaviour is left as-is (EDC hands this key to the verifier too, and fails), but silence here is
            // expensive: the caller discards the validation failure, so the request turns into a 401 with
            // nothing in the log at all.
            reportOnce(keyId, ("The only key matching keyId '%s' in the JWKSet at %s is not a signature key: %s. "
                    + "Signature verification will fail — the token was signed with a key this JWKSet does not "
                    + "publish, which is what a rotated or replaced realm key looks like.")
                    .formatted(keyId, jwksUrl, describe(matching)));
        }

        if (candidates.isEmpty()) {
            var msg = "JWKSet contained %d key(s) matching keyId '%s', none of which can verify a signature: %s. Will abort!"
                    .formatted(matching.size(), keyId, describe(matching));
            monitor.warning(msg);
            return Result.failure(msg);
        }

        if (candidates.size() > 1) {
            var msg = keyId == null
                    ? "JWKSet contained %d signature keys, but no keyId was specified. Please consider specifying a keyId."
                            .formatted(candidates.size())
                    : "JWKSet contained %d signature keys (desired keyId: '%s'), where only 1 is expected: %s. Will abort!"
                            .formatted(candidates.size(), keyId, describe(candidates));
            monitor.warning(msg);
            return Result.failure(msg);
        }

        return keyParserRegistry.parse(candidates.get(0).toJSONString()).map(key -> (PublicKey) key);
    }

    /**
     * A key is a signature candidate unless it is explicitly marked for encryption, either through
     * {@code use} or through {@code key_ops}.
     */
    private static boolean canVerify(JWK jwk) {
        if (KeyUse.ENCRYPTION.equals(jwk.getKeyUse())) {
            return false;
        }
        var operations = jwk.getKeyOperations();
        return operations == null || operations.isEmpty() || operations.contains(KeyOperation.VERIFY);
    }

    private void reportDuplicate(@Nullable String keyId, List<JWK> matching) {
        reportOnce(keyId, ("JWKSet at %s publishes %d keys sharing keyId '%s': %s. Using the signature key and ignoring "
                + "the encryption key(s). Keys in a JWK Set should use distinct 'kid' values (RFC 7517, section 4.5); "
                + "an IdP that imports one key pair into both its signing and its encryption provider produces this "
                + "collision and should give the encryption provider its own key pair.")
                .formatted(jwksUrl, matching.size(), keyId, describe(matching)));
    }

    /** Reports a JWK Set anomaly once per key id, so a per-request warning cannot flood the log. */
    private void reportOnce(@Nullable String keyId, String message) {
        if (reportedDuplicates.add(String.valueOf(keyId))) {
            monitor.warning(message);
        }
    }

    private static String describe(List<JWK> keys) {
        return keys.stream()
                .map(jwk -> "[kty=%s, use=%s, alg=%s, key_ops=%s]".formatted(
                        jwk.getKeyType(), jwk.getKeyUse(), jwk.getAlgorithm(), jwk.getKeyOperations()))
                .collect(Collectors.joining(", "));
    }
}
