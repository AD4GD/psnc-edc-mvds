package pl.psnc.edc.extension.textsearch;

import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.sql.translation.SqlQueryStatement;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Separates {@code text:contains} criteria from a query: the stock statements translate the rest, and each search
 * text becomes one more where clause.
 */
final class TextSearch {

    static final String OPERATOR = "text:contains";

    record Split(QuerySpec query, List<String> patterns) {
    }

    private TextSearch() {
    }

    static Split split(QuerySpec query) {
        var patterns = new ArrayList<String>();
        var remaining = new ArrayList<Criterion>();
        for (var criterion : query.getFilterExpression()) {
            if (OPERATOR.equalsIgnoreCase(criterion.getOperator())) {
                patterns.add(likePattern(criterion));
            } else {
                remaining.add(criterion);
            }
        }
        var rest = QuerySpec.Builder.newInstance()
                .filter(remaining)
                .offset(query.getOffset())
                .limit(query.getLimit())
                .sortField(query.getSortField())
                .sortOrder(query.getSortOrder())
                .build();
        return new Split(rest, patterns);
    }

    // every one of the predicate's placeholders is bound to the same pattern
    static SqlQueryStatement addSearch(SqlQueryStatement statement, List<String> patterns, String predicate, int placeholders) {
        for (var pattern : patterns) {
            statement.addWhereClause(predicate, Collections.nCopies(placeholders, pattern).toArray());
        }
        return statement;
    }

    private static String likePattern(Criterion criterion) {
        if (!(criterion.getOperandRight() instanceof String text) || text.isBlank()) {
            throw new IllegalArgumentException("Operator '%s' requires a non-blank text as right operand".formatted(OPERATOR));
        }
        // the text is matched literally, so LIKE wildcards in it are escaped
        return "%" + text.trim().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%";
    }
}
