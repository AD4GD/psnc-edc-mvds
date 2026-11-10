package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.policydefinition.store.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import static java.lang.String.format;
import static org.eclipse.edc.spi.constants.CoreConstants.EDC_NAMESPACE;

/**
 * Policy definition statements with {@code text:contains}: the policy id, its name ({@code privateProperties.name}),
 * its assignee, and the operands of the constraints in its permissions, prohibitions and obligations (e.g.
 * {@code research}, or a leftOperand IRI such as {@code .../purpose}). The rules are stored as EDC's own model, whose type markers are not searched.
 */
public class TextSearchPolicyStatements extends PostgresDialectStatements {

    private static final String NAME = EDC_NAMESPACE + "name";

    @Override
    public SqlQueryStatement createQuery(QuerySpec querySpec) {
        var split = TextSearch.split(querySpec);
        return TextSearch.addSearch(super.createQuery(split.query()), split.patterns(), searchPredicate(), 4);
    }

    private String searchPredicate() {
        return format("(%1$s ILIKE ? ESCAPE '\\' OR %2$s ILIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM jsonb_path_query(" +
                        "jsonb_build_array(%3$s::jsonb, %4$s::jsonb, %5$s::jsonb), 'lax $.**.value ? (@.type() == \"string\")') v" +
                        " WHERE v #>> '{}' ILIKE ? ESCAPE '\\')" +
                        " OR EXISTS (SELECT 1 FROM jsonb_path_query(%6$s::jsonb, 'lax $.\"%7$s\".** ? (@.type() == \"string\")') n" +
                        " WHERE n #>> '{}' ILIKE ? ESCAPE '\\'))",
                getPolicyIdColumn(), getAssigneeColumn(), getPermissionsColumn(), getProhibitionsColumn(), getDutiesColumn(),
                getPrivatePropertiesColumn(), NAME);
    }
}
