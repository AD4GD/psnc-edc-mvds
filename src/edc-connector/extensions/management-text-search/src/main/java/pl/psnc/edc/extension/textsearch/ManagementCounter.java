package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.translation.SqlQueryStatement;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.sql.SQLException;
import java.util.Map;
import java.util.function.Function;

/**
 * Counts the assets, policy definitions, contract definitions or contract agreements a management API query matches,
 * with the statements of their stores, so a client can show the total next to the pages.
 */
public class ManagementCounter {

    public static final String ASSETS = "assets";
    public static final String POLICY_DEFINITIONS = "policydefinitions";
    public static final String CONTRACT_DEFINITIONS = "contractdefinitions";
    public static final String CONTRACT_AGREEMENTS = "contractagreements";
    /** The countable path segments of the management API, as a JAX-RS path template regex. */
    public static final String ENTITIES = ASSETS + "|" + POLICY_DEFINITIONS + "|" + CONTRACT_DEFINITIONS + "|" + CONTRACT_AGREEMENTS;

    public record Store(Function<QuerySpec, SqlQueryStatement> statements, String dataSourceName) {
    }

    private final Map<String, Store> stores;
    private final DataSourceRegistry dataSourceRegistry;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;

    public ManagementCounter(Map<String, Store> stores, DataSourceRegistry dataSourceRegistry,
                             TransactionContext transactionContext, QueryExecutor queryExecutor) {
        this.stores = stores;
        this.dataSourceRegistry = dataSourceRegistry;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
    }

    public long count(String entity, QuerySpec querySpec) {
        var store = stores.get(entity);
        if (store == null) {
            throw new IllegalArgumentException("Cannot count '%s'".formatted(entity));
        }
        var rows = store.statements().apply(unpaged(querySpec));
        var sql = countSql(rows);
        return transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(store.dataSourceName()).getConnection()) {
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
