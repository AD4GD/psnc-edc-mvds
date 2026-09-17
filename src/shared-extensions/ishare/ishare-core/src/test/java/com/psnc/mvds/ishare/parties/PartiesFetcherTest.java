package com.psnc.mvds.ishare.parties;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.psnc.mvds.ishare.client.IShareParticipantRegistryClient;
import com.psnc.mvds.ishare.model.IShareApiResponse;
import org.eclipse.edc.spi.result.Result;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyMap;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class PartiesFetcherTest {

    private final ObjectMapper mapper = new ObjectMapper();
    private final IShareParticipantRegistryClient prClient = mock(IShareParticipantRegistryClient.class);
    private final PartiesFetcher fetcher = new PartiesFetcher(prClient, mapper, 50);

    /** The params the fetcher is expected to send for a page, at the default page size. */
    private Map<String, String> params(String page) {
        return Map.of("page", page, "page_size", String.valueOf(PartiesFetcher.DEFAULT_PAGE_SIZE));
    }

    private Result<IShareApiResponse> page(int totalCount, String... partyIds) {
        var data = new StringBuilder();
        for (var id : partyIds) {
            if (data.length() > 0) {
                data.append(",");
            }
            data.append("{ \"party_id\": \"%s\" }".formatted(id));
        }
        var body = """
                { "parties_info": { "total_count": %d, "data": [ %s ] } }
                """.formatted(totalCount, data);
        try {
            var response = new IShareApiResponse(200, body);
            response.setJsonBody(mapper.readTree(body));
            return Result.success(response);
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    @Test
    void followsPaginationUntilTotalCount() {
        when(prClient.getParties(params("1"))).thenReturn(page(3, "a", "b"));
        when(prClient.getParties(params("2"))).thenReturn(page(3, "c"));

        var parties = fetcher.fetchAll();

        assertThat(parties).extracting(IShareParty::partyId).containsExactly("a", "b", "c");
        verify(prClient, times(2)).getParties(anyMap());
    }

    @Test
    void stopsOnEmptyPage() {
        when(prClient.getParties(params("1"))).thenReturn(page(10, "a"));
        when(prClient.getParties(params("2"))).thenReturn(page(10));

        assertThat(fetcher.fetchAll()).hasSize(1);
    }

    @Test
    void sendsConfiguredPageSizeAsSnakeCase() {
        // snake_case on purpose: the PR middleware reads page_size server-side. Sending camelCase
        // pageSize was silently ignored and every page fell back to 10 rows.
        var sized = new PartiesFetcher(prClient, mapper, 50, Map.of("active_only", "true"), 25, null);
        when(prClient.getParties(Map.of("active_only", "true", "page", "1", "page_size", "25")))
                .thenReturn(page(1, "a"));

        assertThat(sized.fetchAll()).extracting(IShareParty::partyId).containsExactly("a");
    }

    @Test
    void throwsOnFailedCall() {
        when(prClient.getParties(anyMap())).thenReturn(Result.failure("401 unauthorized"));

        assertThatThrownBy(fetcher::fetchAll)
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("401 unauthorized");
    }
}
