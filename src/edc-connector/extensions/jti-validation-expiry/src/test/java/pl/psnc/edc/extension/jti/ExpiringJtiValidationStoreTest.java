package pl.psnc.edc.extension.jti;

import org.eclipse.edc.jwt.validation.jti.JtiValidationEntry;
import org.eclipse.edc.jwt.validation.jti.JtiValidationStore;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.spi.result.StoreResult;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ExpiringJtiValidationStoreTest {

    private static final Instant NOW = Instant.parse("2026-11-16T12:00:00Z");

    private final JtiValidationStore delegate = mock();
    private final Monitor monitor = mock();
    private final ExpiringJtiValidationStore store = new ExpiringJtiValidationStore(
            delegate, Clock.fixed(NOW, ZoneOffset.UTC), Duration.ofHours(1), monitor);

    @Test
    void storeEntry_givesAnEntryWithoutExpiryTheTtl() {
        when(delegate.storeEntry(any())).thenReturn(StoreResult.success());

        var result = store.storeEntry(new JtiValidationEntry("token-1"));

        assertThat(result.succeeded()).isTrue();
        verify(delegate).storeEntry(new JtiValidationEntry("token-1", NOW.plus(Duration.ofHours(1)).toEpochMilli()));
    }

    @Test
    void storeEntry_keepsAnExpiryThatIsSet() {
        var entry = new JtiValidationEntry("token-1", NOW.plusSeconds(300).toEpochMilli());
        when(delegate.storeEntry(any())).thenReturn(StoreResult.success());

        store.storeEntry(entry);

        verify(delegate).storeEntry(entry);
    }

    @Test
    void storeEntry_passesTheDuplicateFailureOn() {
        when(delegate.storeEntry(any())).thenReturn(StoreResult.alreadyExists("token-1 exists"));

        var result = store.storeEntry(new JtiValidationEntry("token-1"));

        assertThat(result.failed()).isTrue();
        assertThat(result.reason()).isEqualTo(StoreResult.alreadyExists("").reason());
    }

    @Test
    void deleteExpired_failsInsteadOfThrowing() {
        var error = new EdcPersistenceException("Connection refused");
        when(delegate.deleteExpired()).thenThrow(error);

        var result = store.deleteExpired();

        assertThat(result.failed()).isTrue();
        verify(monitor).warning(any(String.class), eq(error));
    }

    @Test
    void readsAndDeletesThroughTheDelegate() {
        var entry = new JtiValidationEntry("token-1", NOW.toEpochMilli());
        when(delegate.findById("token-1", true)).thenReturn(entry);
        when(delegate.deleteById("token-1")).thenReturn(StoreResult.success());

        assertThat(store.findById("token-1", true)).isEqualTo(entry);
        assertThat(store.deleteById("token-1").succeeded()).isTrue();
    }
}
