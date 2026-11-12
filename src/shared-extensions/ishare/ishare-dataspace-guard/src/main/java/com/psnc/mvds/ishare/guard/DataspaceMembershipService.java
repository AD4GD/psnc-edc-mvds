package com.psnc.mvds.ishare.guard;

import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.parties.IShareParty;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/**
 * Maintains the set of dataspace member identities, derived from the iShare Participant Registry.
 *
 * <p>A member is known by two identifiers:
 * <ul>
 *   <li>its PR {@code party_id} (EORI or did:ishare), and</li>
 *   <li>its dataspace DID (did:web) — resolved by following the party's {@code capability_url} to
 *       its iSHARE v3.0 {@code /capabilities} token and reading its {@code participant_did} claim
 *       (fallback: the {@code id} of the DID document behind the {@code identity-hub-did} service). This is the
 *       identity EDC connectors present on DSP calls ({@code ParticipantAgent.getIdentity()}).</li>
 * </ul>
 *
 * <p>{@link #refresh()} is meant to run on a background schedule — never on the request path. A
 * failed refresh keeps the last known member set. Until the first successful refresh
 * {@link #isLoaded()} is false; enforcement decides how to treat that window.
 */
public class DataspaceMembershipService {

    private static final int DID_RESOLUTION_PARALLELISM = 8;

    private final PartiesFetcher partiesFetcher;
    private final DidResolver didResolver;
    private final Monitor monitor;
    private final String dataspaceId;
    private final boolean activeOnly;
    private final Set<String> staticAllowedIds;

    private volatile Set<String> memberIds = Set.of();
    private volatile boolean loaded;

    public DataspaceMembershipService(PartiesFetcher partiesFetcher,
                                      DidResolver didResolver,
                                      Monitor monitor,
                                      String dataspaceId,
                                      boolean activeOnly,
                                      Set<String> staticAllowedIds) {
        this.partiesFetcher = partiesFetcher;
        this.didResolver = didResolver;
        this.monitor = monitor;
        this.dataspaceId = dataspaceId;
        this.activeOnly = activeOnly;
        this.staticAllowedIds = Set.copyOf(staticAllowedIds);
    }

    /** True if the identity (did:web, EORI, ...) is a known dataspace member or statically allowed. */
    public boolean isMember(String identity) {
        if (identity == null || identity.isBlank()) {
            return false;
        }
        return staticAllowedIds.contains(identity) || memberIds.contains(identity);
    }

    /** True once the member set has been successfully loaded from the PR at least once. */
    public boolean isLoaded() {
        return loaded;
    }

    /**
     * Re-derive the member set from the PR. Failure keeps the previous set.
     *
     * <p>Called on a fixed schedule (see {@code ishare.guard.refresh.seconds}) rather than lazily
     * on the request path. A fresh lookup here is a token fetch + a full paginated {@code /parties}
     * sweep (20+ calls) + per-party capability/DID resolution — too slow to block a DSP request on,
     * and per-request caching would still need this exact refresh, just triggered by traffic instead
     * of a clock. Scheduling also warms the set before the first caller arrives (so enforce mode
     * never judges against an empty set at cold start) and turns a PR outage into "membership data
     * is a few minutes stale" instead of rejecting all DSP traffic while the PR is down.
     */
    public void refresh() {
        try {
            if (partiesFetcher == null) {
                throw new IllegalStateException("iShare core is not configured (ishare.* settings missing), cannot query the Participant Registry");
            }
            var parties = partiesFetcher.fetchAll();
            var members = parties.stream().filter(p -> p.matches(activeOnly, dataspaceId)).toList();

            var ids = new HashSet<String>();
            members.forEach(p -> ids.add(p.partyId()));

            var withCapabilities = members.stream().filter(p -> !p.capabilityUrl().isBlank()).toList();
            var resolvedDids = 0;
            if (!withCapabilities.isEmpty()) {
                var executor = Executors.newFixedThreadPool(Math.min(withCapabilities.size(), DID_RESOLUTION_PARALLELISM));
                try {
                    var futures = new LinkedHashMap<IShareParty, Future<Optional<String>>>();
                    withCapabilities.forEach(party -> futures.put(party, executor.submit(() -> didResolver.resolveDid(party.capabilityUrl()))));
                    for (var entry : futures.entrySet()) {
                        try {
                            var did = entry.getValue().get();
                            if (did.isPresent()) {
                                ids.add(did.get());
                                resolvedDids++;
                            }
                        } catch (Exception e) {
                            monitor.debug("Resolving DID of party '%s' failed: %s".formatted(entry.getKey().partyId(), e.getMessage()));
                        }
                    }
                } finally {
                    executor.shutdownNow();
                }
            }

            memberIds = Set.copyOf(ids);
            loaded = true;
            monitor.info("iShare dataspace membership refreshed: %d parties, %d members (dataspace filter: '%s'), %d DIDs resolved"
                    .formatted(parties.size(), members.size(), dataspaceId, resolvedDids));
        } catch (Exception e) {
            monitor.warning("Refreshing dataspace membership from the Participant Registry failed, keeping last known set (%d ids): %s"
                    .formatted(memberIds.size(), e.getMessage()));
        }
    }
}
