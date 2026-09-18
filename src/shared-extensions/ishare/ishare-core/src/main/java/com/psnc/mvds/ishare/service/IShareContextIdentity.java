package com.psnc.mvds.ishare.service;

/**
 * The iSHARE identity of one participant context.
 *
 * @param contextId      EDC participant context id ({@code edc.participant.context.id} or a
 *                       virtual tenant's id)
 * @param partyId        the party's iSHARE id (EORI) as registered in the Participant Registry;
 *                       also the {@code party_id} / {@code iss} of its capabilities token
 * @param participantDid the did:web this context presents on DSP, i.e. the DCP token audience
 *                       peers use when addressing it
 */
public record IShareContextIdentity(String contextId, String partyId, String participantDid) {

    private static final String DID_WEB_PREFIX = "did:web:";

    /**
     * Derive a context's did:web from a reference did:web by keeping its host and replacing the
     * path with the context id — the {@code did:web:<ih-host>:<context>} convention the identity
     * hub serves tenants under. Returns null when {@code referenceDid} is not a did:web, so the
     * caller can fall back to an explicitly configured value.
     */
    public static String deriveDid(String referenceDid, String contextId) {
        if (referenceDid == null || !referenceDid.startsWith(DID_WEB_PREFIX)
                || contextId == null || contextId.isBlank()) {
            return null;
        }
        var host = referenceDid.substring(DID_WEB_PREFIX.length()).split(":")[0];
        if (host.isBlank()) {
            return null;
        }
        return DID_WEB_PREFIX + host + ":" + contextId;
    }
}
