package pl.psnc.edc.extension.jti;

import org.eclipse.edc.jwt.validation.jti.JtiValidationEntry;
import org.eclipse.edc.jwt.validation.jti.JtiValidationStore;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.result.StoreResult;

import java.time.Clock;
import java.time.Duration;

/**
 * Gives the entries stored without an expiry one, so that the reaper deletes them, and keeps the reaper running when
 * the database fails.
 */
public class ExpiringJtiValidationStore implements JtiValidationStore {

    private final JtiValidationStore delegate;
    private final Clock clock;
    private final Duration ttl;
    private final Monitor monitor;

    public ExpiringJtiValidationStore(JtiValidationStore delegate, Clock clock, Duration ttl, Monitor monitor) {
        this.delegate = delegate;
        this.clock = clock;
        this.ttl = ttl;
        this.monitor = monitor;
    }

    @Override
    public StoreResult<Void> storeEntry(JtiValidationEntry entry) {
        if (entry.expirationTimestamp() != null) {
            return delegate.storeEntry(entry);
        }
        return delegate.storeEntry(new JtiValidationEntry(entry.tokenId(), clock.millis() + ttl.toMillis()));
    }

    @Override
    public JtiValidationEntry findById(String id, boolean autoCleanup) {
        return delegate.findById(id, autoCleanup);
    }

    @Override
    public StoreResult<Void> deleteById(String id) {
        return delegate.deleteById(id);
    }

    // EDC runs this at a fixed rate without a catch, and a single exception cancels every later run
    @Override
    public StoreResult<Integer> deleteExpired() {
        try {
            return delegate.deleteExpired();
        } catch (RuntimeException e) {
            monitor.warning("Deleting the expired JWT ids failed, retrying at the next run", e);
            return StoreResult.generalError(e.getMessage());
        }
    }
}
