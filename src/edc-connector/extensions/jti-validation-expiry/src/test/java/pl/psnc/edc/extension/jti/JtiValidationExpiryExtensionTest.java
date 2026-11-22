package pl.psnc.edc.extension.jti;

import org.eclipse.edc.junit.extensions.DependencyInjectionExtension;
import org.eclipse.edc.jwt.validation.jti.JtiValidationEntry;
import org.eclipse.edc.jwt.validation.jti.JtiValidationStore;
import org.eclipse.edc.spi.result.StoreResult;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.NoopTransactionContext;
import org.eclipse.edc.transaction.spi.TransactionContext;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(DependencyInjectionExtension.class)
class JtiValidationExpiryExtensionTest {

    private static final Instant NOW = Instant.parse("2026-11-16T12:00:00Z");

    private final JtiValidationStore sqlStore = mock();

    @BeforeEach
    void setUp(ServiceExtensionContext context) {
        context.registerService(JtiValidationStore.class, sqlStore);
        context.registerService(Clock.class, Clock.fixed(NOW, ZoneOffset.UTC));
        context.registerService(DataSourceRegistry.class, mock(DataSourceRegistry.class));
        context.registerService(TransactionContext.class, new NoopTransactionContext());
        context.registerService(QueryExecutor.class, mock(QueryExecutor.class));
    }

    @Test
    void providesTheInjectedStoreWithAnHourOfExpiryByDefault(JtiValidationExpiryExtension extension, ServiceExtensionContext context) {
        when(sqlStore.storeEntry(any())).thenReturn(StoreResult.success());
        extension.initialize(context);

        extension.expiringJtiValidationStore().storeEntry(new JtiValidationEntry("token-1"));

        verify(sqlStore).storeEntry(new JtiValidationEntry("token-1", NOW.plus(Duration.ofHours(1)).toEpochMilli()));
    }
}
