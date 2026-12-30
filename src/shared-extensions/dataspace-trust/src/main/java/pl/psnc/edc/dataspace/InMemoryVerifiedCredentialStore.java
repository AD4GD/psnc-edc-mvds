package pl.psnc.edc.dataspace;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

class InMemoryVerifiedCredentialStore implements VerifiedCredentialStore {

    private final Map<Parties, Map<String, VerifiedCredential>> credentials = new ConcurrentHashMap<>();

    @Override
    public List<VerifiedCredential> find(String verifier, String holder) {
        return List.copyOf(of(verifier, holder).values());
    }

    @Override
    public void save(String verifier, String holder, VerifiedCredential credential) {
        of(verifier, holder).put(credential.id(), credential);
    }

    @Override
    public void deleteExpired(String verifier, String holder, Instant now) {
        of(verifier, holder).values().removeIf(stored -> {
            var expiry = stored.credential().getExpirationDate();
            return expiry != null && expiry.isBefore(now);
        });
    }

    private Map<String, VerifiedCredential> of(String verifier, String holder) {
        return credentials.computeIfAbsent(new Parties(verifier, holder), parties -> new ConcurrentHashMap<>());
    }

    private record Parties(String verifier, String holder) {
    }
}
