package pl.psnc.edc.extension.jti;

import org.eclipse.edc.jtivalidation.store.sql.schema.JtiValidationStoreStatements;
import org.eclipse.edc.jtivalidation.store.sql.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.sql.SQLException;

/**
 * The entries that EDC 0.17 stored without an expiry, which its reaper never deletes.
 */
class LegacyJtiEntries {

    private final JtiValidationStoreStatements statements = new PostgresDialectStatements();
    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;

    LegacyJtiEntries(DataSourceRegistry dataSourceRegistry, String dataSourceName,
                     TransactionContext transactionContext, QueryExecutor queryExecutor) {
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
    }

    /**
     * Empties the table when it holds such entries, and tells whether it did.
     */
    boolean purge() {
        var table = statements.getJtiValidationTable();
        var anyWithoutExpiry = "SELECT EXISTS (SELECT 1 FROM %s WHERE %s IS NULL)".formatted(table, statements.getExpirationTimeColumn());
        return transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(dataSourceName).getConnection()) {
                if (!queryExecutor.single(connection, false, resultSet -> resultSet.getBoolean(1), anyWithoutExpiry)) {
                    return false;
                }
                // frees the space at once, which a DELETE of millions of rows does not; the few entries with an expiry
                // that go with them guard only tokens received in the last minutes
                queryExecutor.execute(connection, "TRUNCATE " + table);
                return true;
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }
}
