package pl.psnc.edc.dataspace;

import org.eclipse.edc.iam.verifiablecredentials.rules.IsInValidityPeriod;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.RevocationServiceRegistry;
import org.eclipse.edc.iam.verifiablecredentials.spi.model.VerifiableCredential;
import org.eclipse.edc.iam.verifiablecredentials.spi.validation.CredentialValidationRule;
import org.eclipse.edc.spi.result.Result;

import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Collectors;

/**
 * The credentials counterparties presented, so that they can be checked again while no request of the holder is at hand:
 * a verifier can ask a wallet for credentials only with the token of such a request.
 */
public class VerifiedCredentials {

    private final VerifiedCredentialStore store;
    private final RevocationServiceRegistry revocations;
    private final CredentialValidationRule stillTrusted;
    private final Set<String> demandedTypes;
    private final Duration maxStatusAge;
    private final Duration updateInterval;
    private final Clock clock;

    /** {@code demandedTypes} are the credential types every request has to carry. */
    public VerifiedCredentials(VerifiedCredentialStore store, DataspaceTrust trust, RevocationServiceRegistry revocations,
                               Set<String> demandedTypes, Duration maxStatusAge, Clock clock) {
        this.store = store;
        this.revocations = revocations;
        this.stillTrusted = new IsInValidityPeriod(clock).and(new TrustedForEveryType(trust)).and(trust::check);
        this.demandedTypes = demandedTypes;
        this.maxStatusAge = maxStatusAge;
        this.updateInterval = maxStatusAge.dividedBy(36); // spares a write on every request
        this.clock = clock;
    }

    /** Called with credentials that have just passed every check. */
    public void record(String verifier, String holder, Collection<VerifiableCredential> credentials) {
        if (credentials.isEmpty()) {
            return;
        }
        var now = clock.instant();
        var known = store.find(verifier, holder).stream().collect(Collectors.toMap(VerifiedCredential::id, VerifiedCredential::checkedAt));
        var changed = credentials.stream().map(credential -> new VerifiedCredential(idOf(credential), credential, now))
                .filter(credential -> isUpdateDue(known.get(credential.id()), now)).toList();
        if (!changed.isEmpty()) {
            store.deleteExpired(verifier, holder, now);
            changed.forEach(credential -> store.save(verifier, holder, credential));
        }
    }

    /**
     * What the holder presented and still holds. Empty when nothing was ever recorded; a failure when a type that every
     * request has to carry is no longer among it.
     */
    public Optional<Result<List<VerifiableCredential>>> stillValid(String verifier, String holder) {
        var recorded = store.find(verifier, holder);
        if (recorded.isEmpty()) {
            return Optional.empty();
        }
        var valid = new ArrayList<VerifiableCredential>();
        var problems = new ArrayList<String>();
        for (var stored : recorded) {
            var result = check(verifier, holder, stored);
            if (result.succeeded()) {
                valid.add(stored.credential());
            } else {
                problems.add("%s: %s".formatted(stored.credential().getType(), result.getFailureDetail()));
            }
        }
        var missing = demandedTypes.stream().filter(type -> valid.stream().noneMatch(credential -> credential.getType().contains(type))).toList();
        return Optional.of(missing.isEmpty() ? Result.success(valid)
                : Result.failure("%s no longer holds a valid %s (%s)".formatted(holder, String.join(", ", missing), String.join("; ", problems))));
    }

    private Result<Void> check(String verifier, String holder, VerifiedCredential stored) {
        var trusted = stillTrusted.apply(stored.credential());
        if (trusted.failed()) {
            return trusted;
        }
        var now = clock.instant();
        var status = statusOf(stored.credential());
        if (status.failed()) {
            return stored.checkedAt().plus(maxStatusAge).isAfter(now) ? Result.success()
                    : Result.failure("status unknown since %s: %s".formatted(stored.checkedAt(), status.getFailureDetail()));
        }
        if (status.getContent() != null && !status.getContent().isBlank()) {
            return Result.failure("status is '%s'".formatted(status.getContent()));
        }
        if (isUpdateDue(stored.checkedAt(), now)) {
            store.save(verifier, holder, new VerifiedCredential(stored.id(), stored.credential(), now));
        }
        return Result.success();
    }

    private Result<String> statusOf(VerifiableCredential credential) {
        try {
            return revocations.getRevocationStatus(credential);
        } catch (RuntimeException e) { // the list's host cannot be reached
            return Result.failure(String.valueOf(e.getMessage()));
        }
    }

    private boolean isUpdateDue(Instant checkedAt, Instant now) {
        return checkedAt == null || checkedAt.plus(updateInterval).isBefore(now);
    }

    // the id is optional in the data model
    private static String idOf(VerifiableCredential credential) {
        return credential.getId() != null ? credential.getId() : UUID.nameUUIDFromBytes("%s|%s|%s".formatted(
                credential.getIssuer().id(), credential.getType(), credential.getIssuanceDate()).getBytes(StandardCharsets.UTF_8)).toString();
    }
}
