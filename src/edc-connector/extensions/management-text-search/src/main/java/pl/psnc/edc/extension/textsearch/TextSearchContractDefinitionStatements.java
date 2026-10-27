package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.contractdefinition.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import static java.lang.String.format;

/**
 * Contract definition statements with {@code text:contains}: the definition id, its access and contract policy ids,
 * and the values its asset selector compares with (usually asset ids).
 */
public class TextSearchContractDefinitionStatements extends PostgresDialectStatements {

    @Override
    public SqlQueryStatement createQuery(QuerySpec querySpec) {
        var split = TextSearch.split(querySpec);
        return TextSearch.addSearch(super.createQuery(split.query()), split.patterns(), searchPredicate(), 4);
    }

    private String searchPredicate() {
        return format("(%1$s ILIKE ? ESCAPE '\\' OR %2$s ILIKE ? ESCAPE '\\' OR %3$s ILIKE ? ESCAPE '\\'" +
                        " OR EXISTS (SELECT 1 FROM jsonb_path_query(%4$s::jsonb, 'lax $[*].operandRight[*] ? (@.type() == \"string\")') v" +
                        " WHERE v #>> '{}' ILIKE ? ESCAPE '\\'))",
                getIdColumn(), getAccessPolicyIdColumn(), getContractPolicyIdColumn(), getAssetsSelectorColumn());
    }
}
