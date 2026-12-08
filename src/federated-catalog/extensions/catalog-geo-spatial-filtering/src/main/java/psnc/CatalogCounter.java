package psnc;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.eclipse.edc.catalog.cache.sql.FederatedCatalogCacheStatements;
import org.eclipse.edc.connector.controlplane.catalog.spi.Catalog;
import org.eclipse.edc.spi.persistence.EdcPersistenceException;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.sql.translation.SqlQueryStatement;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.TransactionContext;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.List;

/**
 * Counts the rows a catalog query pages through with {@code limit}/{@code offset}: datasets with
 * {@code page:datasets}, catalogs otherwise. {@link #page} returns a page with that total from one statement.
 */
public class CatalogCounter {

    private final FederatedCatalogCacheStatements statements;
    private final DataSourceRegistry dataSourceRegistry;
    private final String dataSourceName;
    private final TransactionContext transactionContext;
    private final QueryExecutor queryExecutor;
    private final ObjectMapper mapper;

    public record Page(List<Catalog> catalogs, long total) {
    }

    public CatalogCounter(FederatedCatalogCacheStatements statements, DataSourceRegistry dataSourceRegistry, String dataSourceName,
                          TransactionContext transactionContext, QueryExecutor queryExecutor, ObjectMapper mapper) {
        this.statements = statements;
        this.dataSourceRegistry = dataSourceRegistry;
        this.dataSourceName = dataSourceName;
        this.transactionContext = transactionContext;
        this.queryExecutor = queryExecutor;
        this.mapper = mapper;
    }

    public Page page(QuerySpec querySpec) {
        var statement = statements.createQuery(querySpec);
        var rows = transactionContext.execute(() -> {
            try (var connection = dataSourceRegistry.resolve(dataSourceName).getConnection();
                 var stream = queryExecutor.query(connection, true, this::row, statement.getQueryAsString(), statement.getParameters())) {
                return stream.toList();
            } catch (SQLException e) {
                throw new EdcPersistenceException(e);
            }
        });
        if (rows.isEmpty()) {
            // a page past the end has no row to carry the total
            return new Page(List.of(), querySpec.getOffset() == 0 ? 0 : count(querySpec));
        }
        return new Page(rows.stream().map(Row::catalog).toList(), rows.get(0).total());
    }

    private record Row(Catalog catalog, long total) {
    }

    private Row row(ResultSet resultSet) throws SQLException {
        try {
            return new Row(mapper.readValue(resultSet.getString(statements.getCatalogColumn()), Catalog.class),
                    resultSet.getLong(PostGisDialectStatements.TOTAL_COLUMN));
        } catch (JsonProcessingException e) {
            throw new EdcPersistenceException(e);
        }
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
