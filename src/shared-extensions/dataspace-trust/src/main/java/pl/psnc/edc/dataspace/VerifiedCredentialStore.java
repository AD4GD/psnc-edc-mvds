package pl.psnc.edc.dataspace;

import java.time.Instant;
import java.util.List;

/** The verifier and the holder are DIDs; one runtime can verify for several participants. */
public interface VerifiedCredentialStore {

    List<VerifiedCredential> find(String verifier, String holder);

    /** Replaces the credential with the same id. */
    void save(String verifier, String holder, VerifiedCredential credential);

    void deleteExpired(String verifier, String holder, Instant now);
}
