package pl.psnc.edc.dataspace.sql;

import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;
import pl.psnc.edc.dataspace.DataspaceDescriptionStore;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.Optional;

class SqlDataspaceDescriptionStore implements DataspaceDescriptionStore {

    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;

    SqlDataspaceDescriptionStore(DataSourceRegistry dataSourceRegistry, String dataSourceName, TransactionContext transactionContext, QueryExecutor queryExecutor) {
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
    }

    @Override
    public Optional<String> load() {
        return single("SELECT description FROM psnc_dataspace_description");
    }

    @Override
    public Optional<String> loadIssuerList() {
        return single("SELECT issuer_list FROM psnc_trusted_issuer_list");
    }

    @Override
    public void saveIssuerList(String issuerList) {
        execute("INSERT INTO psnc_trusted_issuer_list (issuer_list) VALUES (?::json) " +
                "ON CONFLICT (single_row) DO UPDATE SET issuer_list = EXCLUDED.issuer_list", issuerList);
    }

    private Optional<String> single(String sql) {
        return transactionContext.execute(() -> {
            try (var connection = connection()) {
                return Optional.ofNullable(queryExecutor.single(connection, false, row -> row.getString(1), sql));
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }

    @Override
    public void save(String description) {
        execute("INSERT INTO psnc_dataspace_description (description) VALUES (?::json) " +
                "ON CONFLICT (single_row) DO UPDATE SET description = EXCLUDED.description", description);
    }

    @Override
    public void delete() {
        execute("DELETE FROM psnc_dataspace_description");
    }

    private void execute(String sql, Object... arguments) {
        transactionContext.execute(() -> {
            try (var connection = connection()) {
                queryExecutor.execute(connection, sql, arguments);
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }

    private Connection connection() throws SQLException {
        return dataSourceRegistry.resolve(dataSourceName).getConnection();
    }
}
