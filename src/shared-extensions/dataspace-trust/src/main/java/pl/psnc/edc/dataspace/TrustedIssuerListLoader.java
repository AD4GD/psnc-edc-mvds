package pl.psnc.edc.dataspace;

import org.eclipse.edc.keys.spi.PublicKeyResolver;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.token.spi.TokenValidationService;

import java.nio.charset.StandardCharsets;
import java.security.PublicKey;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import java.util.Objects;
import java.util.function.Function;

/** Keeps the runtime's copy of the signed trusted issuer list up to date. Runs every minute, so a failed refresh is soon repeated. */
class TrustedIssuerListLoader implements Runnable {

    private static final Duration CLOCK_DIFFERENCE = Duration.ofMinutes(5);

    private final String url;
    private final String signer;
    private final Duration refreshAfter;
    private final DataspaceTrust trust;
    private final Function<String, Result<String>> read;
    private final TokenValidationService tokens;
    private final PublicKeyResolver keys;
    private final Clock clock;
    private final Monitor monitor;

    /** @param signer the DID of the governing authority, the only one whose list counts */
    TrustedIssuerListLoader(String url, String signer, Duration refreshAfter, DataspaceTrust trust, Function<String, Result<String>> read,
                            TokenValidationService tokens, PublicKeyResolver keys, Clock clock, Monitor monitor) {
        this.url = url;
        this.signer = signer;
        this.refreshAfter = refreshAfter;
        this.trust = trust;
        this.read = read;
        this.tokens = tokens;
        this.keys = keys;
        this.clock = clock;
        this.monitor = monitor;
    }

    @Override
    public void run() {
        try {
            var held = trust.issuerList();
            if (held == null || trust.issuerListProblem() != null || trust.issuerListAge().compareTo(refreshAfter) >= 0) {
                load(held).onSuccess(list -> use(held, list)).onFailure(failure -> report(failure.getFailureDetail()));
            }
        } catch (RuntimeException e) { // an escaped one would cancel the schedule
            report(String.valueOf(e.getMessage()));
        }
    }

    private void use(TrustedIssuerList held, TrustedIssuerList list) {
        trust.useIssuerList(list);
        if (held == null || !held.publishedAt().equals(list.publishedAt())) {
            monitor.info("Trusted issuer list version %d of %s, published at %s, applies".formatted(list.version(), list.dataspaceId(), list.publishedAt()));
        }
    }

    private void report(String problem) {
        if (!Objects.equals(problem, trust.issuerListProblem())) {
            monitor.warning("Could not refresh the trusted issuer list from %s: %s".formatted(url, problem));
        }
        trust.issuerListProblem(problem);
    }

    private Result<TrustedIssuerList> load(TrustedIssuerList held) {
        return read.apply(url)
                .compose(jwt -> tokens.validate(jwt, this::keyOfTheSigner).compose(verified -> payload(jwt)))
                .compose(payload -> TrustedIssuerList.parse(payload, url, signer, clock.instant()))
                .compose(list -> inOrder(held, list));
    }

    private Result<PublicKey> keyOfTheSigner(String keyId) {
        return keyId != null && keyId.startsWith(signer + "#") ? keys.resolveKey(keyId) : Result.failure("it is not signed with a key of " + signer);
    }

    private static Result<String> payload(String jwt) {
        return Result.success(new String(Base64.getUrlDecoder().decode(jwt.trim().split("\\.")[1]), StandardCharsets.UTF_8));
    }

    // an old list is validly signed too, and its version numbers start again with a new hub
    private Result<TrustedIssuerList> inOrder(TrustedIssuerList held, TrustedIssuerList list) {
        var publishedAt = Instant.parse(list.publishedAt());
        if (publishedAt.isAfter(clock.instant().plus(CLOCK_DIFFERENCE))) {
            return Result.failure("it was published in the future");
        }
        return held != null && publishedAt.isBefore(Instant.parse(held.publishedAt()))
                ? Result.failure("it is older than the list held here")
                : Result.success(list);
    }
}
