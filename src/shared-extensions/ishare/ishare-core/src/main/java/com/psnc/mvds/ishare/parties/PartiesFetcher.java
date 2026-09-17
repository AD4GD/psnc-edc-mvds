package com.psnc.mvds.ishare.parties;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import org.eclipse.edc.spi.monitor.Monitor;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Fetches the complete party list from the PR's paginated {@code /parties} endpoint
 * ({@code total_count} in the payload). Server-side filters (role, dataspace id, tags,
 * active-only flag) are sent as query parameters on every request so the PR only returns eligible
 * parties; callers may additionally filter client-side via {@link IShareParty#matches} as a
 * defensive safety net.
 *
 * <p>Page size is requested via {@code page_size}. The parameter is snake_case on purpose: the PR
 * middleware reads {@code page_size} server-side (the camelCase {@code pageSize} its own UI sent was
 * silently ignored until app-mw v4.23-rc, which accepts both). The middleware caps a page at 100
 * rows, so a larger value is silently reduced — the fetch loop therefore never assumes it got the
 * page size it asked for and advances on {@code total_count} and the actual row count instead.
 */
public class PartiesFetcher {

    /** Matches the PR middleware's per-page cap; asking for more is silently reduced server-side. */
    public static final int DEFAULT_PAGE_SIZE = 100;

    private final IShareParticipantRegistryClient prClient;
    private final ObjectMapper mapper;
    private final int maxPages;
    private final int pageSize;
    private final Map<String, String> serverFilters;
    /** Nullable: only used to surface a truncated fetch. Tests construct without one. */
    private final Monitor monitor;

    public PartiesFetcher(IShareParticipantRegistryClient prClient, ObjectMapper mapper, int maxPages) {
        this(prClient, mapper, maxPages, Map.of());
    }

    public PartiesFetcher(IShareParticipantRegistryClient prClient, ObjectMapper mapper, int maxPages,
                          Map<String, String> serverFilters) {
        this(prClient, mapper, maxPages, serverFilters, DEFAULT_PAGE_SIZE, null);
    }

    public PartiesFetcher(IShareParticipantRegistryClient prClient, ObjectMapper mapper, int maxPages,
                          Map<String, String> serverFilters, int pageSize, Monitor monitor) {
        this.prClient = prClient;
        this.mapper = mapper;
        this.maxPages = maxPages;
        this.pageSize = pageSize > 0 ? pageSize : DEFAULT_PAGE_SIZE;
        this.serverFilters = Map.copyOf(serverFilters);
        this.monitor = monitor;
    }

    /**
     * Fetch all parties. Throws {@link IllegalStateException} on any failure (auth, HTTP, parse) —
     * callers decide how to degrade (typically: keep their last known state).
     *
     * <p>A fetch that ends before {@code total_count} is reached returns what it got and logs a
     * warning. It must not throw: a partial list still lets the caller make progress, and wiping
     * the caller's state over a paging shortfall would be worse. But it must not be silent either —
     * a short list is indistinguishable from a shrinking dataspace, and for the membership guard in
     * enforce mode it means rejecting legitimate peers.
     */
    public List<IShareParty> fetchAll() {
        var all = new ArrayList<IShareParty>();
        var totalCount = Integer.MAX_VALUE;
        for (var page = 1; page <= maxPages && all.size() < totalCount; page++) {
            var params = new java.util.HashMap<>(serverFilters);
            params.put("page", String.valueOf(page));
            params.put("page_size", String.valueOf(pageSize));
            var result = prClient.getParties(params);
            if (result.failed()) {
                throw new IllegalStateException("PR /parties call failed: " + result.getFailureDetail());
            }
            var response = result.getContent();
            if (!response.isSuccess() || response.getJsonBody() == null) {
                throw new IllegalStateException("PR /parties returned status %d: %s".formatted(response.getStatusCode(), response.getErrorMessage()));
            }
            PartiesParser.Page parsed;
            try {
                parsed = PartiesParser.parsePage(response.getJsonBody(), mapper);
            } catch (Exception e) {
                throw new IllegalStateException("Failed to parse PR /parties response: " + e.getMessage(), e);
            }
            if (parsed.parties().isEmpty()) {
                break;
            }
            all.addAll(parsed.parties());
            totalCount = parsed.totalCount() > 0 ? parsed.totalCount() : all.size();
        }
        if (totalCount != Integer.MAX_VALUE && all.size() < totalCount && monitor != null) {
            monitor.warning(("PR /parties fetch is incomplete: got %d of %d parties (page size %d, max pages %d). "
                    + "Raise the page size or the page cap — downstream consumers are working on a partial member list.")
                    .formatted(all.size(), totalCount, pageSize, maxPages));
        }
        return all;
    }
}
