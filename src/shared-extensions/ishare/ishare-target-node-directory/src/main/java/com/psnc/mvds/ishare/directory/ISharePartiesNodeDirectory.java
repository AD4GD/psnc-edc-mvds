package com.psnc.mvds.ishare.directory;

import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.parties.IShareParty;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import org.eclipse.edc.crawler.spi.TargetNode;
import org.eclipse.edc.crawler.spi.TargetNodeDirectory;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/**
 * {@link TargetNodeDirectory} backed by the iShare Participant Registry. On {@code getAll()} —
 * called by the FC crawler's {@code ExecutionManager} on every crawl run — it lists the registered
 * parties (paginated {@code /parties}, already filtered server-side by the PR via query params
 * built in {@code IShareTargetNodeDirectoryExtension}), resolves each party's DSP endpoint via
 * its public {@code /capabilities} endpoint, and returns the result as crawl targets.
 *
 * <p>No client-side adherence/dataspace filtering is applied here: the PR is the single source
 * of truth for that, and re-filtering on the (potentially reduced) filtered payload would risk
 * dropping parties that the PR intentionally returned (e.g. when the response omits the
 * {@code adherence} block or {@code agreements} list because it has already been filtered).
 * Only inherent-property filters remain: skip self, skip parties without a capability URL.
 *
 * <p>Results are cached for a configurable interval so a crawl period shorter than the refresh
 * interval does not hammer the PR. If a refresh fails entirely (PR unreachable, token failure),
 * the last successfully resolved list is returned — a directory hiccup must never abort a crawl
 * run or wipe the crawl targets.
 *
 * <p>Each resolved {@link TargetNode} carries the party's dataspace <b>DID</b> (did:web) as its
 * {@code id}, not its iSHARE {@code party_id} (EORI). The crawler uses {@code TargetNode.id()} as the
 * DSP counter-party id, which the DCP layer puts in the self-issued token {@code aud}; the target
 * connector validates that against its own {@code EDC_PARTICIPANT_ID} (a did:web), so an EORI there
 * makes every catalog request fail with a 401. The DID is read from the party's {@code participant_did}
 * capabilities claim (with a legacy fallback to the {@code identity-hub-did} DID-document feature), the
 * same source the connector-side membership guard uses. A party whose DID cannot be resolved is skipped
 * (it could not complete a DCP handshake anyway).
 *
 * <p>{@code insert()}/{@code remove()} are no-ops, which keeps the {@code /api/targets}
 * management API harmless (GET lists the live PR-derived nodes).
 */
public class ISharePartiesNodeDirectory implements TargetNodeDirectory {

    private static final int CAPABILITY_FETCH_PARALLELISM = 8;

    private final PartiesFetcher partiesFetcher;
    private final CapabilitiesFeatureResolver capabilitiesResolver;
    private final DidResolver didResolver;
    private final Set<String> dspFeatureIds;
    private final Monitor monitor;
    private final String ownPartyId;
    private final long refreshIntervalMs;
    private final List<String> supportedProtocols;

    private final Object refreshLock = new Object();
    private volatile List<TargetNode> lastKnownNodes = List.of();
    private volatile long lastRefreshMs;

    public ISharePartiesNodeDirectory(PartiesFetcher partiesFetcher,
                                      CapabilitiesFeatureResolver capabilitiesResolver,
                                      DidResolver didResolver,
                                      Set<String> dspFeatureIds,
                                      Monitor monitor,
                                      String ownPartyId,
                                      long refreshIntervalSeconds,
                                      List<String> supportedProtocols) {
        this.partiesFetcher = partiesFetcher;
        this.capabilitiesResolver = capabilitiesResolver;
        this.didResolver = didResolver;
        this.dspFeatureIds = Set.copyOf(dspFeatureIds);
        this.monitor = monitor;
        this.ownPartyId = ownPartyId;
        this.refreshIntervalMs = refreshIntervalSeconds * 1000;
        this.supportedProtocols = List.copyOf(supportedProtocols);
    }

    @Override
    public List<TargetNode> getAll() {
        if (isFresh()) {
            return lastKnownNodes;
        }
        synchronized (refreshLock) {
            if (isFresh()) {
                return lastKnownNodes;
            }
            try {
                if (partiesFetcher == null) {
                    throw new IllegalStateException("iShare core is not configured (ishare.* settings missing), cannot query the Participant Registry");
                }
                var parties = partiesFetcher.fetchAll();
                lastKnownNodes = resolveNodes(parties);
                lastRefreshMs = System.currentTimeMillis();
            } catch (Exception e) {
                monitor.warning("Refreshing target nodes from the Participant Registry failed, keeping last known list (%d nodes): %s"
                        .formatted(lastKnownNodes.size(), e.getMessage()));
            }
            return lastKnownNodes;
        }
    }

    @Override
    public void insert(TargetNode node) {
        monitor.debug("Ignoring insert of target node '%s': the directory is managed by the iShare Participant Registry".formatted(node.id()));
    }

    @Override
    public TargetNode remove(String id) {
        monitor.debug("Ignoring removal of target node '%s': the directory is managed by the iShare Participant Registry".formatted(id));
        return null;
    }

    private boolean isFresh() {
        return lastRefreshMs != 0 && System.currentTimeMillis() - lastRefreshMs < refreshIntervalMs;
    }

    private List<TargetNode> resolveNodes(List<IShareParty> parties) {
        // No client-side adherence/dataspace filtering — the PR applies these server-side
        // (query params built in IShareTargetNodeDirectoryExtension). Re-filtering the reduced
        // payload here would risk rejecting parties the PR intentionally returned.
        var candidates = parties.stream()
                .filter(p -> !p.partyId().equals(ownPartyId))
                .filter(p -> !p.capabilityUrl().isBlank())
                .toList();

        if (candidates.isEmpty()) {
            monitor.info("iShare PR returned %d parties, none eligible as crawl targets (no capability URL or self only)"
                    .formatted(parties.size()));
            return List.of();
        }

        // per-party map keeps only the first occurrence in case the PR lists duplicates
        var nodes = new LinkedHashMap<String, TargetNode>();
        ExecutorService executor = Executors.newFixedThreadPool(Math.min(candidates.size(), CAPABILITY_FETCH_PARALLELISM));
        try {
            var futures = new LinkedHashMap<IShareParty, Future<Optional<TargetNode>>>();
            candidates.forEach(party -> futures.put(party, executor.submit(() -> resolveNode(party))));
            futures.forEach((party, future) -> {
                try {
                    future.get().ifPresent(node -> {
                        if (nodes.putIfAbsent(party.partyId(), node) != null) {
                            monitor.info("Skipping party '%s': listed more than once by the PR".formatted(party.partyId()));
                        }
                    });
                } catch (Exception e) {
                    monitor.warning("Resolving crawl target for party '%s' failed: %s".formatted(party.partyId(), e.getMessage()));
                }
            });
        } finally {
            executor.shutdownNow();
        }

        monitor.info("iShare PR: %d parties, %d with capability URL matching the filters, %d DSP crawl targets resolved"
                .formatted(parties.size(), candidates.size(), nodes.size()));
        return List.copyOf(nodes.values());
    }

    /**
     * Resolve a single party into a crawl target: its DSP endpoint (feature {@code connector-dsp}/
     * {@code dsp}) plus its dataspace DID (did:web), which becomes the {@link TargetNode} id so the
     * DCP token audience matches the target connector's participant id. A party missing either the
     * DSP feature or a resolvable DID is dropped — it cannot be crawled over DSP with DCP.
     */
    private Optional<TargetNode> resolveNode(IShareParty party) {
        var dspUrl = capabilitiesResolver.resolveFeatureUrl(party.capabilityUrl(), dspFeatureIds);
        if (dspUrl.isEmpty()) {
            var reason = capabilitiesResolver.fetchCapabilities(party.capabilityUrl()).isEmpty()
                    ? "unreachable or not a capabilities document"
                    : "publish no capabilitiesInfo.publicServices entry (iSHARE v3.0) with identifier in " + dspFeatureIds;
            monitor.info("Skipping party '%s': capabilities at '%s' %s".formatted(party.partyId(), party.capabilityUrl(), reason));
            return Optional.empty();
        }
        var did = didResolver.resolveDid(party.capabilityUrl());
        if (did.isEmpty()) {
            monitor.info(("Skipping party '%s': DSP endpoint resolved but no did:web available from its capabilities — "
                    + "the DCP handshake would fail on token audience").formatted(party.partyId()));
            return Optional.empty();
        }
        return Optional.of(new TargetNode(displayName(party), did.get(), dspUrl.get(), supportedProtocols));
    }

    private static String displayName(IShareParty party) {
        return party.partyName().isBlank() ? party.partyId() : party.partyName();
    }
}
