package com.psnc.mvds.ishare.parties;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Parses one page of an iShare PR {@code /parties} response into {@link IShareParty} entries.
 *
 * <p>Handles both response variants:
 * <ul>
 *   <li>iShare-standard: {@code {"parties_token": "<signed JWT>"}} whose payload carries
 *       {@code parties_info.data[]} (the deployed pr-middleware uses this)</li>
 *   <li>plain JSON: {@code parties_info.data[]} or {@code data[]} directly in the body</li>
 * </ul>
 */
public final class PartiesParser {

    /**
     * @param parties    parties on this page
     * @param totalCount {@code parties_info.total_count} (or the page size if absent)
     */
    public record Page(List<IShareParty> parties, int totalCount) {
    }

    private PartiesParser() {
    }

    public static Page parsePage(JsonNode responseBody, ObjectMapper mapper) throws IOException {
        var root = responseBody;
        var partiesToken = responseBody.path("parties_token").asText(null);
        if (partiesToken != null && !partiesToken.isBlank()) {
            root = JwtPayload.decode(partiesToken, mapper);
        }
        var info = root.has("parties_info") ? root.path("parties_info") : root;
        var data = info.path("data");

        List<IShareParty> parties = new ArrayList<>();
        for (var partyNode : data) {
            parties.add(toParty(partyNode));
        }
        var totalCount = info.path("total_count").asInt(parties.size());
        return new Page(parties, totalCount);
    }

    private static IShareParty toParty(JsonNode partyNode) {
        Set<String> dataspaceIds = new HashSet<>();
        for (var agreement : partyNode.path("agreements")) {
            var dataspaceId = agreement.path("dataspace_id").asText("");
            if (!dataspaceId.isBlank()) {
                dataspaceIds.add(dataspaceId);
            }
        }
        return new IShareParty(
                partyNode.path("party_id").asText(""),
                partyNode.path("party_name").asText("").trim(),
                partyNode.path("capability_url").asText("").trim(),
                partyNode.path("adherence").path("status").asText(""),
                dataspaceIds);
    }
}
