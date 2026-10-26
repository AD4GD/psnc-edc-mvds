package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.connector.controlplane.store.sql.assetindex.schema.postgres.PostgresDialectStatements;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import static java.lang.String.format;

/**
 * Asset statements with {@code text:contains}: the asset id, plain property values (name, content type, base URL,
 * ...) and the literal values of nested JSON-LD such as {@code metadata} (title, description, keywords, ...).
 * Property keys, IRIs and types are not searched.
 */
public class TextSearchAssetStatements extends PostgresDialectStatements {

    @Override
    public SqlQueryStatement createQuery(QuerySpec querySpec) {
        var split = TextSearch.split(querySpec);
        return TextSearch.addSearch(super.createQuery(split.query()), split.patterns(), searchPredicate(), 2);
    }

    private String searchPredicate() {
        return format("(%1$s ILIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM (" +
                        "SELECT jsonb_path_query(%2$s::jsonb, 'lax $.* ? (@.type() == \"string\")')" +
                        " UNION ALL SELECT jsonb_path_query(%2$s::jsonb, 'lax $.**.\"@value\" ? (@.type() == \"string\")')" +
                        ") s(v) WHERE v #>> '{}' ILIKE ? ESCAPE '\\'))",
                getAssetIdColumn(), getPropertiesColumn());
    }
}
