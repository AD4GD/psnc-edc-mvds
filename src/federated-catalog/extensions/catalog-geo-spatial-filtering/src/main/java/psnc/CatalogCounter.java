package psnc;

import org.eclipse.edc.catalog.cache.sql.FederatedCatalogCacheStatements;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.translation.SqlQueryStatement;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.sql.SQLException;

/**
 * Counts the rows a catalog query pages through with {@code limit}/{@code offset}: datasets with
 * {@code page:datasets}, catalogs otherwise.
 */
public class CatalogCounter {

    private final FederatedCatalogCacheStatements statements;
    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;

    public CatalogCounter(FederatedCatalogCacheStatements statements, DataSourceRegistry dataSourceRegistry, String dataSourceName,
                          TransactionContext transactionContext, QueryExecutor queryExecutor) {
        this.statements = statements;
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
    }

    public long count(QuerySpec querySpec) {
        var rows = statements.createQuery(unpaged(querySpec));
        var sql = countSql(rows);
        return transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(dataSourceName).getConnection()) {
                return queryExecutor.single(connection, false, resultSet -> resultSet.getLong(1), sql, rows.getParameters());
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
    }

    static QuerySpec unpaged(QuerySpec querySpec) {
        return querySpec.toBuilder().offset(0).limit(Integer.MAX_VALUE).sortField(null).build();
    }

    static String countSql(SqlQueryStatement rows) {
        return "SELECT COUNT(*) FROM (" + rows.getQueryAsString().replaceFirst(";\\s*$", "") + ") counted";
    }
}
