package psnc;

import java.util.List;

public class TargetNodeDto {
    /** Participant DID; doubles as the node id. Accepted as either 'participantId' or 'id'. */
    public String participantId;

    public String id;

    /** Display name; defaults to the node id. */
    public String name;

    /** Target DSP (or catalog) base URL */
    public String url;

    /** Optional supported protocols */
    public List<String> supportedProtocols;

    String nodeId() {
        return participantId == null || participantId.trim().isEmpty() ? id : participantId;
    }
}
