package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.directory.ISharePartiesNodeDirectory;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import okhttp3.OkHttpClient;
import org.eclipse.edc.crawler.spi.TargetNodeDirectory;
import org.eclipse.edc.crawler.spi.TargetNodeFilter;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provides;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.EdcException;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;

/**
 * Replaces the federated catalog's {@link TargetNodeDirectory} with one backed by the iShare
 * Participant Registry when {@code psnc.fc.targets.source=ishare}: instead of a stored list (SQL /
 * participants file), the crawl targets are resolved dynamically from the PR's {@code /parties}
 * endpoint and each party's public iSHARE {@code /capabilities} endpoint (feature id
 * {@code connector-dsp} / {@code dsp}). With the default {@code sql} the stored directory is left alone.
 *
 * <p>Relies on {@code ishare-core} ({@link IShareParticipantRegistryClient}) for the
 * authenticated PR access, so the usual {@code ishare.*} core settings must be configured.
 */
@Provides({ TargetNodeDirectory.class, TargetNodeFilter.class })
@Extension(value = IShareTargetNodeDirectoryExtension.NAME)
public class IShareTargetNodeDirectoryExtension implements ServiceExtension {

    public static final String NAME = "iShare Target Node Directory Extension";

    public static final String SOURCE_STORED = "sql";
    public static final String SOURCE_ISHARE = "ishare";

    @Setting(description = "Where the federated catalog takes its crawl targets from: 'sql' keeps the stored directory (SQL, or the participants file in a build without persistence), 'ishare' resolves them from the iShare Participant Registry", defaultValue = SOURCE_STORED)
    public static final String TARGETS_SOURCE = "psnc.fc.targets.source";

    @Setting(description = "Minimum age in seconds before the target node list is re-fetched from the Participant Registry", defaultValue = "60")
    public static final String ISHARE_NODES_REFRESH_SECONDS = "ishare.nodes.refresh.seconds";

    @Setting(description = "Comma-separated capability feature ids treated as the party's DSP endpoint", defaultValue = "connector-dsp,dsp")
    public static final String ISHARE_NODES_DSP_FEATURE_IDS = "ishare.nodes.dsp.feature.ids";

    @Setting(description = "Fallback only: capability feature ids pointing at a party's DID document, used when the party publishes no participant_did claim. The resolved DID becomes the crawl target id (DCP token audience)", defaultValue = "identity-hub-did")
    public static final String ISHARE_NODES_DID_FEATURE_IDS = "ishare.nodes.did.feature.ids";

    @Setting(description = "Only consider parties whose PR adherence status is 'Active'", defaultValue = "true")
    public static final String ISHARE_NODES_ADHERENCE_ACTIVE_ONLY = "ishare.nodes.adherence.active.only";

    @Setting(description = "Only consider parties holding an agreement for this dataspace id (e.g. 'EU.DS.GND.SAGE'). "
            + "Client-side filter — the PR ignores its dataspace_id query parameter. Empty = all parties.", defaultValue = "")
    public static final String ISHARE_NODES_DATASPACE_ID = "ishare.nodes.dataspace.id";

    @Setting(description = "Safety cap on the number of /parties pages fetched per refresh. "
            + "Together with the page size this bounds the crawl target set at max.pages * page.size parties.", defaultValue = "50")
    public static final String ISHARE_NODES_MAX_PAGES = "ishare.nodes.max.pages";

    @Setting(description = "Parties requested per /parties page (sent as 'page_size'). The PR caps a page at 100 rows.", defaultValue = "100")
    public static final String ISHARE_NODES_PAGE_SIZE = "ishare.nodes.page.size";

    @Setting(description = "Comma-separated protocols advertised on the resolved target nodes. EDC 0.17.0 registers a dispatcher only for the versioned DSP 2025 id, so the unversioned 'dataspace-protocol-http' resolves no dispatcher and the crawl fails", defaultValue = "dataspace-protocol-http:2025-1")
    public static final String ISHARE_NODES_PROTOCOLS = "ishare.nodes.protocols";

    @Setting(description = "Connect/read timeout in seconds for fetching party capability documents", defaultValue = "10")
    public static final String ISHARE_NODES_CAPABILITY_TIMEOUT_SECONDS = "ishare.nodes.capability.timeout.seconds";

    @Setting(description = "Party role sent as the server-side 'role' filter to the PR /parties endpoint (empty = off)", defaultValue = "ServiceProvider")
    public static final String ISHARE_NODES_PARTY_ROLE = "ishare.nodes.party.role";

    @Setting(description = "Comma-separated tags sent as the server-side 'tags' filter to the PR /parties endpoint (empty = off)", defaultValue = "connector")
    public static final String ISHARE_NODES_PARTY_TAGS = "ishare.nodes.party.tags";

    /** Same key as ishare-core: this participant's own iSHARE id, skipped as a crawl target. */
    private static final String ISHARE_CLIENT_ID = "ishare.client.id";

    @Inject
    private Monitor monitor;

    // iShare Core provides nothing when it is not configured.
    @Inject(required = false)
    private IShareParticipantRegistryClient prClient;

    // Injected only to be initialized after the stored directory/filter providers, so the
    // registration below replaces theirs and not the other way round.
    @Inject(required = false)
    private TargetNodeDirectory storedDirectory;

    @Inject(required = false)
    private TargetNodeFilter storedFilter;

    private String ownPartyId;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        var source = context.getSetting(TARGETS_SOURCE, SOURCE_STORED).trim().toLowerCase(Locale.ROOT);
        if (SOURCE_STORED.equals(source)) {
            monitor.debug("Crawl targets come from the stored directory (" + TARGETS_SOURCE + "=" + SOURCE_STORED + ")");
            return;
        }
        if (!SOURCE_ISHARE.equals(source)) {
            throw new EdcException("Unknown %s '%s', expected '%s' or '%s'"
                    .formatted(TARGETS_SOURCE, source, SOURCE_STORED, SOURCE_ISHARE));
        }

        ownPartyId = context.getSetting(ISHARE_CLIENT_ID, "");
        var refreshSeconds = Long.parseLong(context.getSetting(ISHARE_NODES_REFRESH_SECONDS, "60"));
        var activeOnly = Boolean.parseBoolean(context.getSetting(ISHARE_NODES_ADHERENCE_ACTIVE_ONLY, "true"));
        var dataspaceId = context.getSetting(ISHARE_NODES_DATASPACE_ID, "").trim();
        var maxPages = Integer.parseInt(context.getSetting(ISHARE_NODES_MAX_PAGES, "50"));
        var pageSize = Integer.parseInt(context.getSetting(ISHARE_NODES_PAGE_SIZE, "100"));
        var capabilityTimeout = Long.parseLong(context.getSetting(ISHARE_NODES_CAPABILITY_TIMEOUT_SECONDS, "10"));

        var dspFeatureIds = Arrays.stream(context.getSetting(ISHARE_NODES_DSP_FEATURE_IDS, "connector-dsp,dsp").split(","))
                .map(id -> id.trim().toLowerCase(Locale.ROOT))
                .filter(id -> !id.isBlank())
                .collect(Collectors.toSet());
        var didFeatureIds = Arrays.stream(context.getSetting(ISHARE_NODES_DID_FEATURE_IDS, "identity-hub-did").split(","))
                .map(id -> id.trim().toLowerCase(Locale.ROOT))
                .filter(id -> !id.isBlank())
                .collect(Collectors.toSet());
        var protocols = Arrays.stream(context.getSetting(ISHARE_NODES_PROTOCOLS, "dataspace-protocol-http:2025-1").split(","))
                .map(String::trim)
                .filter(p -> !p.isBlank())
                .toList();

        // dedicated client with tight timeouts: capability URLs registered in the PR may point at
        // dead hosts, and each crawl-cycle refresh must not stall on them
        var httpClient = new OkHttpClient.Builder()
                .connectTimeout(capabilityTimeout, TimeUnit.SECONDS)
                .readTimeout(capabilityTimeout, TimeUnit.SECONDS)
                .build();
        var mapper = new ObjectMapper();

        var capabilitiesResolver = new CapabilitiesFeatureResolver(httpClient, mapper, monitor);
        var didResolver = new DidResolver(capabilitiesResolver, httpClient, mapper, monitor, didFeatureIds);

        var partyRole = context.getSetting(ISHARE_NODES_PARTY_ROLE, "ServiceProvider").trim();
        var partyTags = context.getSetting(ISHARE_NODES_PARTY_TAGS, "connector").trim();

        // No 'registrarSatelliteID' filter: the field is only sparsely populated on the ledger, so
        // filtering on it silently narrowed the crawl target set to a handful of parties (confirmed
        // with the PR operator, 2026-08-20 — the same field caused the PR UI's "My Participants" tab
        // to return a single row). "Created by this satellite" is not a crawl criterion anyway: the
        // catalog must crawl every party in the dataspace, whichever satellite registered it.
        var serverFilters = new java.util.LinkedHashMap<String, String>();
        if (!partyRole.isBlank()) {
            serverFilters.put("role", partyRole);
        }
        if (!dataspaceId.isBlank()) {
            serverFilters.put("dataSpaceID", dataspaceId);
        }
        if (!partyTags.isBlank()) {
            serverFilters.put("tags", partyTags);
        }
        serverFilters.put("active_only", Boolean.toString(activeOnly));

        var partiesFetcher = prClient == null ? null
                : new PartiesFetcher(prClient, mapper, maxPages, serverFilters, pageSize, monitor);
        var nodeDirectory = new ISharePartiesNodeDirectory(partiesFetcher, capabilitiesResolver, didResolver, dspFeatureIds,
                monitor, ownPartyId, refreshSeconds, protocols);

        if (prClient == null) {
            monitor.warning("iShare core is not configured — the target node directory will resolve no crawl targets");
        } else {
            monitor.info("iShare Target Node Directory initialized (dataspace filter: '%s', server filters: %s, refresh: %ds, page size: %d, max pages: %d)"
                    .formatted(dataspaceId, serverFilters, refreshSeconds, pageSize, maxPages));
        }

        context.registerService(TargetNodeDirectory.class, nodeDirectory);
        context.registerService(TargetNodeFilter.class, skipSelfNodeFilter());
    }

    /**
     * The crawler must not crawl this runtime's own party entry. The directory already excludes it
     * while resolving; this filter guards against nodes from other sources as well.
     */
    private TargetNodeFilter skipSelfNodeFilter() {
        return node -> {
            var isSelf = !ownPartyId.isBlank() && ownPartyId.equals(node.id());
            if (isSelf) {
                monitor.debug("Node filter: skipping own party '%s'".formatted(node.id()));
            }
            return !isSelf;
        };
    }
}
