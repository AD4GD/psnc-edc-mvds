package pl.psnc.edc.dataspace;

import com.fasterxml.jackson.annotation.JsonIgnore;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.Result;

import java.time.Clock;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;

import static java.util.stream.Collectors.toMap;

/** Compares the imported description with what its source publishes now. Only reports: an admin decides whom to trust. */
class SourceCheck implements Runnable {

    private final DataspaceTrust trust;
    private final Function<String, Result<DataspaceDescription>> fetch;
    private final Clock clock;
    private final Monitor monitor;
    private volatile Outcome outcome;

    SourceCheck(DataspaceTrust trust, Function<String, Result<DataspaceDescription>> fetch, Clock clock, Monitor monitor) {
        this.trust = trust;
        this.fetch = fetch;
        this.clock = clock;
        this.monitor = monitor;
    }

    /** The last outcome for this description; null when it was not compared yet. */
    Outcome outcomeFor(DataspaceDescription description) {
        var last = outcome;
        return last != null && last.compared().equals(description) ? last : null;
    }

    @Override
    public void run() {
        try {
            trust.runtime().filter(description -> description.sourceUrl() != null).ifPresent(this::compare);
        } catch (RuntimeException e) { // an escaped one would cancel the schedule
            monitor.warning("Could not compare the data space description with its source", e);
        }
    }

    private void compare(DataspaceDescription imported) {
        var published = fetch.apply(imported.sourceUrl());
        var state = published.failed() ? State.UNREACHABLE
                : agreement(published.getContent()).equals(agreement(imported)) ? State.SAME : State.CHANGED;
        outcome = new Outcome(state, clock.instant().toString(), imported);
        if (state == State.CHANGED) {
            monitor.warning("%s publishes a different data space description than the one imported; an admin should compare them".formatted(imported.sourceUrl()));
        } else if (state == State.UNREACHABLE) {
            monitor.warning("Could not read the data space description at %s: %s".formatted(imported.sourceUrl(), published.getFailureDetail()));
        }
    }

    // the order of issuers and types means nothing
    private static Agreement agreement(DataspaceDescription description) {
        return new Agreement(description.dataspaceId(), description.catalogRole(), description.trustedIssuers().stream()
                .collect(toMap(TrustedIssuer::id, issuer -> new Trusted(new HashSet<>(issuer.supportedTypes()), issuer.schemaUrls()))));
    }

    enum State { SAME, CHANGED, UNREACHABLE }

    record Outcome(State state, String checkedAt, @JsonIgnore DataspaceDescription compared) {
    }

    private record Agreement(String dataspaceId, String catalogRole, Map<String, Trusted> issuers) {
    }

    private record Trusted(Set<String> types, Map<String, String> schemaUrls) {
    }
}
