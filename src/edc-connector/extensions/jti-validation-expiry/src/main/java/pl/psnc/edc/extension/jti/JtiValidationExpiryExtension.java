package pl.psnc.edc.extension.jti;

import org.eclipse.edc.jwt.validation.jti.JtiValidationStore;
import org.eclipse.edc.runtime.metamodel.annotation.Extension;
import org.eclipse.edc.runtime.metamodel.annotation.Inject;
import org.eclipse.edc.runtime.metamodel.annotation.Provider;
import org.eclipse.edc.runtime.metamodel.annotation.Setting;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.spi.system.ServiceExtension;
import org.eclipse.edc.spi.system.ServiceExtensionContext;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.time.Clock;
import java.time.Duration;

/**
 * Keeps the JTI validation table bounded, which EDC 0.17 lets grow forever. See the README.
 */
@Extension(JtiValidationExpiryExtension.NAME)
public class JtiValidationExpiryExtension implements ServiceExtension {

    public static final String NAME = "PSNC JTI Validation Expiry";

    @Setting(key = "psnc.jti.validation.ttl.seconds", defaultValue = "3600",
            description = "How long a received token id is kept to reject a replay of its token. Must exceed the lifetime of the tokens the connector accepts")
    private long ttlSeconds;
    @Setting(key = "edc.sql.store.jti.datasource", defaultValue = DataSourceRegistry.DEFAULT_DATASOURCE,
            description = "Datasource of the JTI validation store")
    private String dataSourceName;

    // EDC's store: injecting the type this extension also provides makes the SQL store boot first, and the provider
    // below then wraps it for every other extension (EDC logs that as a warning)
    @Inject
    private JtiValidationStore jtiValidationStore;
    @Inject
    private Clock clock;
    @Inject
    private DataSourceRegistry dataSourceRegistry;
    @Inject
    private TransactionContext transactionContext;
    @Inject
    private QueryExecutor queryExecutor;

    private Monitor monitor;

    @Override
    public String name() {
        return NAME;
    }

    @Override
    public void initialize(ServiceExtensionContext context) {
        monitor = context.getMonitor().withPrefix(NAME);
    }

    @Provider
    public JtiValidationStore expiringJtiValidationStore() {
        return new ExpiringJtiValidationStore(jtiValidationStore, clock, Duration.ofSeconds(ttlSeconds), monitor);
    }

    @Override
    public void start() {
        try {
            if (new LegacyJtiEntries(dataSourceRegistry, dataSourceName, transactionContext, queryExecutor).purge()) {
                monitor.info("Removed the JWT ids stored without an expiry");
            }
        } catch (EdcPersistenceException e) {
            monitor.warning("Could not remove the JWT ids stored without an expiry, trying again at the next start", e);
        }
    }
}
