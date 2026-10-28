package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.contractnegotiation.store.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.lease.spi.LeaseStatements;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import java.time.Clock;

import static java.lang.String.format;

/**
 * Contract negotiation statements with {@code text:contains} in the contract agreement query: the agreement id, its
 * asset id and the provider and consumer ids. Everything else, negotiations and their leases included, is the stock
 * statements, built from the same lease statements and clock as the store's default.
 */
public class TextSearchContractNegotiationStatements extends PostgresDialectStatements {

    public TextSearchContractNegotiationStatements(LeaseStatements leaseStatements, Clock clock) {
        super(leaseStatements, clock);
    }

    @Override
    public SqlQueryStatement createAgreementsQuery(QuerySpec querySpec) {
        var split = TextSearch.split(querySpec);
        return TextSearch.addSearch(super.createAgreementsQuery(split.query()), split.patterns(), searchPredicate(), 4);
    }

    private String searchPredicate() {
        return format("(%1$s ILIKE ? ESCAPE '\\' OR %2$s ILIKE ? ESCAPE '\\' OR %3$s ILIKE ? ESCAPE '\\' OR %4$s ILIKE ? ESCAPE '\\')",
                getContractAgreementIdColumn(), getAssetIdColumn(), getProviderAgentColumn(), getConsumerAgentColumn());
    }
}
