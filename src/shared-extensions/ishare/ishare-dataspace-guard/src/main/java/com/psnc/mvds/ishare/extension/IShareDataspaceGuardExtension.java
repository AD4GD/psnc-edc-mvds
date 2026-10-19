package com.psnc.mvds.ishare.extension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.capabilities.CapabilitiesFeatureResolver;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import com.psnc.mvds.ishare.did.DidResolver;
import com.psnc.mvds.ishare.guard.DataspaceMembershipService;
import com.psnc.mvds.ishare.guard.MembershipGuard;
import com.psnc.mvds.ishare.parties.PartiesFetcher;
import okhttp3.OkHttpClient;
import org.eclipse.edc.connector.controlplane.catalog.spi.policy.CatalogPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.ContractNegotiationPolicyContext;
import org.eclipse.edc.connector.controlplane.contract.spi.policy.TransferProcessPolicyContext;
import org.eclipse.edc.policy.engine.spi.PolicyEngine;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;

import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.stream.Collectors;

/**
 * DEM-634: verifies that whoever calls this connector's DSP endpoint is a member of the dataspace,
 * according to the iShare Participant Registry.
 *
 * <p>Registers {@link MembershipGuard} as a policy-engine post-validator on the incoming-request
 * policy contexts (catalog, contract negotiation, transfer process), so every DSP interaction is
 * checked against the PR-derived member set maintained by {@link DataspaceMembershipService}
 * (refreshed on a background schedule; a PR outage keeps the last known set).
 *
 * <p>Relies on {@code ishare-core} for authenticated PR access ({@code ishare.*} settings).
 */
@Extension(value = IShareDataspaceGuardExtension.NAME)
public class IShareDataspaceGuardExtension implements ServiceExtension {

    public static final String NAME = "iShare Dataspace Guard Extension";

    @Setting(description = "Enable the dataspace membership guard on incoming DSP requests. Default: on when iShare Core is configured, off otherwise", defaultValue = "")
    public static final String GUARD_ENABLED = "ishare.guard.enabled";

    @Setting(description = "Guard mode: 'enforce' rejects non-members, 'audit' only logs would-be denials", defaultValue = "audit")
    public static final String GUARD_MODE = "ishare.guard.mode";

    @Setting(description = "Only parties holding an agreement for this dataspace id count as members (e.g. 'EU.DS.GND.SAGE'). Empty = any registered party.", defaultValue = "")
    public static final String GUARD_DATASPACE_ID = "ishare.guard.dataspace.id";

    @Setting(description = "Only count parties whose PR adherence status is 'Active'", defaultValue = "true")
    public static final String GUARD_ADHERENCE_ACTIVE_ONLY = "ishare.guard.adherence.active.only";

    @Setting(description = "Interval in seconds between membership refreshes from the Participant Registry", defaultValue = "300")
    public static final String GUARD_REFRESH_SECONDS = "ishare.guard.refresh.seconds";

    @Setting(description = "Fallback only: capability feature ids pointing at a party's DID document, used when the party publishes no participant_did claim", defaultValue = "identity-hub-did")
    public static final String GUARD_DID_FEATURE_IDS = "ishare.guard.did.feature.ids";

    @Setting(description = "Comma-separated identities always treated as members, compared exactly with the caller's ParticipantAgent identity (with DCP its did:web, so an EORI never matches) — bridge while PR registrations are incomplete", defaultValue = "")
    public static final String GUARD_ALLOWED_IDS = "ishare.guard.allowed.ids";

    @Setting(description = "Connect/read timeout in seconds for capability/DID document fetches", defaultValue = "10")
    public static final String GUARD_HTTP_TIMEOUT_SECONDS = "ishare.guard.http.timeout.seconds";

    @Setting(description = "Safety cap on the number of /parties pages fetched per refresh. "
            + "Together with the page size this bounds the member set at max.pages * page.size parties — "
            + "in enforce mode a member set truncated by this cap rejects legitimate peers.", defaultValue = "50")
    public static final String GUARD_MAX_PAGES = "ishare.guard.max.pages";

    @Setting(description = "Parties requested per /parties page (sent as 'page_size'). The PR caps a page at 100 rows.", defaultValue = "100")
    public static final String GUARD_PAGE_SIZE = "ishare.guard.page.size";

    @Inject
    private Monitor monitor;

    @Inject
    private PolicyEngine policyEngine;

    // iShare Core provides nothing when it is not configured.
    @Inject(required = false)
    private IShareParticipantRegistryClient prClient;

    private DataspaceMembershipService membershipService;
    private ScheduledExecutorService scheduler;
    private boolean enabled;
    private long refreshSeconds;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        enabled = context.getSetting(GUARD_ENABLED, Boolean.toString(prClient != null)).trim().equalsIgnoreCase("true");
        if (!enabled) {
            monitor.info("iShare Dataspace Guard is disabled (" + GUARD_ENABLED + " is false or iShare Core is not configured)");
            return;
        }

        var mode = context.getSetting(GUARD_MODE, "audit").trim().toLowerCase(Locale.ROOT);
        var enforce = "enforce".equals(mode);
        var dataspaceId = context.getSetting(GUARD_DATASPACE_ID, "").trim();
        var activeOnly = Boolean.parseBoolean(context.getSetting(GUARD_ADHERENCE_ACTIVE_ONLY, "true"));
        refreshSeconds = Long.parseLong(context.getSetting(GUARD_REFRESH_SECONDS, "300"));
        var timeoutSeconds = Long.parseLong(context.getSetting(GUARD_HTTP_TIMEOUT_SECONDS, "10"));
        var maxPages = Integer.parseInt(context.getSetting(GUARD_MAX_PAGES, "50"));
        var pageSize = Integer.parseInt(context.getSetting(GUARD_PAGE_SIZE, "100"));

        var didFeatureIds = splitToSet(context.getSetting(GUARD_DID_FEATURE_IDS, "identity-hub-did"), true);
        var allowedIds = splitToSet(context.getSetting(GUARD_ALLOWED_IDS, ""), false);

        var httpClient = new OkHttpClient.Builder()
                .connectTimeout(timeoutSeconds, TimeUnit.SECONDS)
                .readTimeout(timeoutSeconds, TimeUnit.SECONDS)
                .build();
        var mapper = new ObjectMapper();

        // Push the membership filters to the PR so /parties returns only eligible parties instead of
        // the whole registry (which the client then paginates 10-at-a-time). Unlike the FC crawler we
        // do NOT constrain role/tags: any dataspace member — connector or catalog — may legitimately
        // call this connector, so we only narrow by dataspace agreement and adherence status. matches()
        // still runs client-side as a safety net.
        var serverFilters = new java.util.LinkedHashMap<String, String>();
        if (!dataspaceId.isBlank()) {
            serverFilters.put("dataSpaceID", dataspaceId);
        }
        serverFilters.put("active_only", Boolean.toString(activeOnly));

        var partiesFetcher = prClient == null ? null
                : new PartiesFetcher(prClient, mapper, maxPages, serverFilters, pageSize, monitor);
        var capabilitiesResolver = new CapabilitiesFeatureResolver(httpClient, mapper, monitor);
        var didResolver = new DidResolver(capabilitiesResolver, httpClient, mapper, monitor, didFeatureIds);
        membershipService = new DataspaceMembershipService(partiesFetcher, didResolver,
                monitor, dataspaceId, activeOnly, allowedIds);

        var guard = new MembershipGuard(membershipService, monitor, enforce);
        policyEngine.registerPostValidator(CatalogPolicyContext.class, guard.validator());
        policyEngine.registerPostValidator(ContractNegotiationPolicyContext.class, guard.validator());
        policyEngine.registerPostValidator(TransferProcessPolicyContext.class, guard.validator());

        if (!enforce) {
            monitor.warning("iShare Dataspace Guard runs in AUDIT mode — non-members are logged but NOT rejected. Set " + GUARD_MODE + "=enforce to activate enforcement.");
        }
        monitor.info("iShare Dataspace Guard initialized (mode: %s, dataspace filter: '%s', server filters: %s, refresh: %ds, page size: %d, max pages: %d, static allowlist: %d ids)"
                .formatted(enforce ? "enforce" : "audit", dataspaceId, serverFilters, refreshSeconds, pageSize, maxPages, allowedIds.size()));
    }

    @Override
    public void start() {
        if (!enabled || membershipService == null) {
            return;
        }
        scheduler = Executors.newSingleThreadScheduledExecutor(r -> {
            var thread = new Thread(r, "ishare-guard-membership-refresh");
            thread.setDaemon(true);
            return thread;
        });
        scheduler.scheduleAtFixedRate(membershipService::refresh, 0, refreshSeconds, TimeUnit.SECONDS);
    }

    @Override
    public void shutdown() {
        if (scheduler != null) {
            scheduler.shutdownNow();
        }
    }

    private static java.util.Set<String> splitToSet(String value, boolean lowercase) {
        return Arrays.stream(value.split(","))
                .map(String::trim)
                .map(s -> lowercase ? s.toLowerCase(Locale.ROOT) : s)
                .filter(s -> !s.isBlank())
                .collect(Collectors.toSet());
    }
}
