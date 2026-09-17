package com.psnc.mvds.ishare.parties;

import java.util.Set;

/**
 * A party entry from the iShare Participant Registry {@code /parties} endpoint, reduced to the
 * fields needed by the EDC integrations (crawl-target resolution, dataspace membership checks).
 *
 * @param partyId         iSHARE identifier (EORI or DID)
 * @param partyName       human-readable name
 * @param capabilityUrl   URL of the party's iSHARE {@code /capabilities} endpoint (may be blank)
 * @param adherenceStatus {@code adherence.status} from the PR (e.g. "Active")
 * @param dataspaceIds    {@code dataspace_id}s of the party's agreements (client-side dataspace filter)
 */
public record IShareParty(
        String partyId,
        String partyName,
        String capabilityUrl,
        String adherenceStatus,
        Set<String> dataspaceIds) {

    /** True if the party passes the given filters (Active adherence, dataspace agreement). */
    public boolean matches(boolean activeOnly, String dataspaceId) {
        if (partyId().isBlank()) {
            return false;
        }
        if (activeOnly && !"Active".equalsIgnoreCase(adherenceStatus())) {
            return false;
        }
        return dataspaceId == null || dataspaceId.isBlank() || dataspaceIds().contains(dataspaceId);
    }
}
