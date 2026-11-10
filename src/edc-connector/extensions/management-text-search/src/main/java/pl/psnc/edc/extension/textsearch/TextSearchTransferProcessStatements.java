package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.transferprocess.store.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.lease.spi.LeaseStatements;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import java.time.Clock;

import static java.lang.String.format;

/**
 * Transfer process statements with {@code text:contains}: the transfer id, its asset id, contract id and correlation
 * id. Everything else, leases included, is the stock statements, built from the same lease statements and clock as the
 * store's default.
 */
public class TextSearchTransferProcessStatements extends PostgresDialectStatements {

    public TextSearchTransferProcessStatements(LeaseStatements leaseStatements, Clock clock) {
        super(leaseStatements, clock);
    }

    @Override
    public SqlQueryStatement createQuery(QuerySpec querySpec) {
        var split = TextSearch.split(querySpec);
        return TextSearch.addSearch(super.createQuery(split.query()), split.patterns(), searchPredicate(), 4);
    }

    private String searchPredicate() {
        return format("(%1$s ILIKE ? ESCAPE '\\' OR %2$s ILIKE ? ESCAPE '\\' OR %3$s ILIKE ? ESCAPE '\\' OR %4$s ILIKE ? ESCAPE '\\')",
                getIdColumn(), getAssetIdColumn(), getContractIdColumn(), getCorrelationIdColumn());
    }
}
