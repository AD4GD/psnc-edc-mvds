package psnc;

import org.eclipse.edc.catalog.cache.sql.BaseSqlDialectStatements;
import org.eclipse.edc.catalog.cache.sql.schema.postgres.PrefixedJsonFieldTranslator;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.query.SortOrder;
import org.eclipse.edc.sql.dialect.PostgresDialect;
import org.eclipse.edc.sql.translation.CriterionToWhereClauseConverterImpl;
import org.eclipse.edc.sql.translation.JsonFieldTranslator;
import org.eclipse.edc.sql.translation.PostgresqlOperatorTranslator;
import org.eclipse.edc.sql.translation.SortFieldConverterImpl;
import org.eclipse.edc.sql.translation.SqlQueryStatement;
import org.eclipse.edc.sql.translation.TranslationMapping;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;

import static com.psnc.connector.policy.PolicyVocabulary.ACCESS_POLICIES_PROPERTY;
import static java.lang.String.format;
import static java.util.stream.Collectors.joining;

/**
 * Federated catalog cache statements that add dataset-level filters to the catalog query API:
 * <ul>
 *   <li>{@code geo:intersects | geo:within | geo:covers | geo:coversPoint}: the dataset's geometries against a
 *   WKT area (PostGIS, via {@code edc_fc_geo_match});</li>
 *   <li>{@code json:eq | json:like}: a value inside a dataset property, e.g. {@code dcat:keyword};</li>
 *   <li>{@code text:contains}: free text in the dataset id and property values, or the provider's id and address;</li>
 *   <li>{@code page:datasets}: not a filter, it makes {@code limit}/{@code offset} page datasets instead of catalogs.</li>
 * </ul>
 * Only the matching datasets of each catalog are returned and catalogs left without any are dropped. Each dataset
 * keeps only the offers whose access policy the requester satisfies ({@link AllowedAccessPolicies}; public ones when
 * absent), and loses the access policies themselves.
 */
public class PostGisDialectStatements extends BaseSqlDialectStatements {

    /** Every row carries the total of the query, the rows before {@code limit}/{@code offset}: the page and its count in one pass. */
    public static final String TOTAL_COLUMN = "total";

    private static final String TABLE_ALIAS = "efc";
    private static final String TOTAL = "count(*) OVER () AS " + TOTAL_COLUMN;
    private static final String PARSED_ALIAS = "cat";
    private static final String DATASETS_FIELD = "datasets";
    private static final String DATA_SERVICES_FIELD = "dataServices";
    private static final String ORIGINATOR_PROPERTY = JsonLdPathResolver.EDC_NAMESPACE + "originator";

    private static final String ACCESS_POLICIES = "properties,\"" + ACCESS_POLICIES_PROPERTY + "\"";

    /** The offer's access policy, from the dataset's {@code ACCESS_POLICIES_PROPERTY} map keyed by offer id. */
    private static final String OFFER_POLICY = "(raw #> '{" + ACCESS_POLICIES + "}' -> o.key)";

    /**
     * An access policy that restricts nobody: a permission, no constraint in any rule, and no assignee. A prohibition
     * without constraints restricts nobody either: the policy engine only fails one whose constraints hold, and
     * management v5 requires one in every policy. Reads the policy in the cache's (Jackson) form.
     */
    private static final String PUBLIC_POLICY = "(jsonb_array_length(COALESCE(%1$s -> 'permissions', '[]')) > 0" +
            " AND NOT jsonb_path_exists(%1$s, 'lax $.**.constraints[*]')" +
            " AND COALESCE(%1$s ->> 'assignee', '') = '')";

    private static final String LISTED_POLICY = "%s IN (SELECT jsonb_array_elements(?::jsonb))";

    // a provider that exports no access policies (an older or a foreign connector) has public offers only; our
    // connectors v0.11.1-v0.13.x send the crawler all of them, restricted ones too (known limitation, see README)
    private static final String OR_NO_ACCESS_POLICIES = "(raw #> '{" + ACCESS_POLICIES + "}' IS NULL OR %s)";

    /**
     * The dataset as the requester may see it: only the offers whose access policy it satisfies, and without the
     * access policies themselves, so no criterion can read them.
     */
    private static final String VISIBLE_DATASET = "CROSS JOIN LATERAL (" +
            "SELECT (raw #- '{" + ACCESS_POLICIES + "}') || jsonb_build_object('offers', COALESCE(jsonb_object_agg(o.key, o.value), '{}'::jsonb)) AS elem" +
            " FROM jsonb_each(COALESCE(raw -> 'offers', '{}'::jsonb)) o WHERE %s) visible";

    private static final String HAS_OFFERS = "elem -> 'offers' <> '{}'::jsonb";

    private static final Map<String, String> GEO_RELATIONS = Map.of(
            "geo:intersects", "intersects",
            "geo:within", "within",
            "geo:covers", "covers",
            "geo:coverspoint", "covers"
    );

    private static final Map<String, String> JSON_COMPARISONS = Map.of(
            "json:eq", "= ?",
            "json:like", "ILIKE ?"
    );

    private static final String TEXT_CONTAINS = "text:contains";
    static final String PAGE_DATASETS = "page:datasets";
    static final String PAGE_CATALOGS = "page:catalogs";

    /** The query with {@code page:datasets} added unless it chooses its paging itself: the DSP endpoint's default. */
    static QuerySpec pagedByDatasetUnlessStated(QuerySpec query) {
        var stated = query.getFilterExpression().stream().anyMatch(criterion -> operatorOf(criterion).startsWith("page:"));
        return stated ? query : query.toBuilder().filter(new Criterion("*", PAGE_DATASETS, "true")).build();
    }

    public static final List<String> OPERATORS = Stream.of(GEO_RELATIONS.keySet(), JSON_COMPARISONS.keySet(),
                    Set.of(TEXT_CONTAINS, PAGE_DATASETS, PAGE_CATALOGS))
            .flatMap(Set::stream)
            .toList();

    private static final Pattern WKT = Pattern.compile(
            "^\\s*(MULTI)?(POINT|LINESTRING|POLYGON)\\s*(Z|M|ZM)?\\s*\\(.*\\)\\s*$", Pattern.CASE_INSENSITIVE | Pattern.DOTALL);

    private static final String GEO_PREDICATE = "edc_fc_geo_match(?, jsonb_path_query_array(elem, ?::jsonpath), ?)";

    /**
     * Matches when any value at the path equals/matches: the {@code @value} of a literal, the {@code @id} of a
     * reference, or a plain JSON value.
     */
    private static final String JSON_PREDICATE =
            "EXISTS (SELECT 1 FROM jsonb_path_query(elem, ?::jsonpath) v WHERE (CASE jsonb_typeof(v)" +
                    " WHEN 'object' THEN COALESCE(v ->> '@value', v ->> '@id')" +
                    " WHEN 'string' THEN v #>> '{}' ELSE v::text END) %s)";

    /**
     * Searches the dataset id, plain property values (name, version, ...) and literal values in nested JSON-LD
     * (title, description, keywords, ...), plus the catalog's participant id and originator. Keys, IRIs and
     * types are not searched.
     */
    private static final String TEXT_PREDICATE =
            "(elem ->> 'id' ILIKE ? ESCAPE '\\'" +
                    " OR EXISTS (SELECT 1 FROM (" +
                    "SELECT jsonb_path_query(elem, 'lax $.properties.* ? (@.type() == \"string\")')" +
                    " UNION ALL SELECT jsonb_path_query(elem, 'lax $.properties.**.\"@value\" ? (@.type() == \"string\")')" +
                    ") s(v) WHERE v #>> '{}' ILIKE ? ESCAPE '\\')" +
                    " OR " + PARSED_ALIAS + ".head ->> 'participantId' ILIKE ? ESCAPE '\\'" +
                    " OR " + PARSED_ALIAS + ".head -> 'properties' ->> '" + ORIGINATOR_PROPERTY + "' ILIKE ? ESCAPE '\\')";

    private final JsonLdPathResolver pathResolver;
    private final String defaultGeometryPath;
    private final Monitor monitor;

    public PostGisDialectStatements(Monitor monitor, JsonLdPathResolver pathResolver, String defaultGeometryPath) {
        super(new PostgresqlOperatorTranslator());
        this.monitor = monitor;
        this.pathResolver = pathResolver;
        this.defaultGeometryPath = defaultGeometryPath;
    }

    @Override
    public String getFormatAsJsonOperator() {
        return PostgresDialect.getJsonCastOperator();
    }

    /**
     * Every query goes through the per-dataset statements, also without dataset filters: the cache holds the access
     * policies and every offer, the stock statement would return them as they are.
     */
    @Override
    public SqlQueryStatement createQuery(QuerySpec querySpec) {
        var datasetPredicates = new ArrayList<String>();
        var datasetParameters = new ArrayList<Object>();
        var catalogCriteria = new ArrayList<Criterion>();
        var pagedByDataset = false;
        String pagedBy = null;
        AllowedAccessPolicies allowed = null;

        for (var criterion : querySpec.getFilterExpression()) {
            var operator = operatorOf(criterion);
            var operandLeft = Optional.ofNullable(criterion.getOperandLeft()).map(Object::toString).orElse("");
            if (operator.startsWith("access:")) {
                if (!(criterion.getOperandRight() instanceof AllowedAccessPolicies policies)) {
                    throw new IllegalArgumentException(format("Operator '%s' is not available to queries", criterion.getOperator()));
                }
                allowed = policies;
            } else if (operator.startsWith("geo:")) {
                addGeoPredicate(criterion, datasetPredicates, datasetParameters);
            } else if (operator.startsWith("json:")) {
                addJsonPredicate(criterion, datasetPredicates, datasetParameters);
            } else if (operator.startsWith("text:")) {
                addTextPredicate(criterion, datasetPredicates, datasetParameters);
            } else if (operator.startsWith("page:")) {
                if (!PAGE_DATASETS.equals(operator) && !PAGE_CATALOGS.equals(operator)) {
                    throw new IllegalArgumentException(format("Unsupported page operator '%s'. Supported: %s, %s",
                            criterion.getOperator(), PAGE_DATASETS, PAGE_CATALOGS));
                }
                if (pagedBy != null && !pagedBy.equals(operator)) {
                    throw new IllegalArgumentException(format("%s and %s exclude each other", PAGE_DATASETS, PAGE_CATALOGS));
                }
                pagedBy = operator;
                pagedByDataset = PAGE_DATASETS.equals(operator);
            } else if (operandLeft.startsWith(DATASETS_FIELD + ".")) {
                addDatasetFieldPredicate(criterion, datasetPredicates, datasetParameters);
            } else if (operandLeft.equals(DATA_SERVICES_FIELD) || operandLeft.startsWith(DATA_SERVICES_FIELD + ".")) {
                throw new IllegalArgumentException("Criteria on 'dataServices' cannot be combined with geo:/json:/text:/page: criteria");
            } else {
                catalogCriteria.add(criterion);
            }
        }

        // the visible-dataset placeholder comes first in the SQL text
        if (allowed != null) {
            datasetParameters.add(0, allowed.policiesJson());
        }
        var offerPolicy = allowed == null ? format(PUBLIC_POLICY, OFFER_POLICY) : format(LISTED_POLICY, OFFER_POLICY);
        var visibleDataset = format(VISIBLE_DATASET, format(OR_NO_ACCESS_POLICIES, offerPolicy));
        // unfiltered, every catalog comes back, as from the stock statement: the participant list relies on it
        var keepEmptyCatalogs = datasetPredicates.isEmpty();
        datasetPredicates.add(0, HAS_OFFERS);
        var datasetFilter = String.join(" AND ", datasetPredicates);
        var statement = pagedByDataset
                ? datasetPerRowStatement(querySpec, visibleDataset, datasetFilter, datasetParameters)
                : matchingDatasetsPerCatalogStatement(querySpec, visibleDataset, datasetFilter, datasetParameters, keepEmptyCatalogs);

        var converter = new CriterionToWhereClauseConverterImpl(new CatalogHeadMapping(), operatorTranslator);
        for (var criterion : catalogCriteria) {
            var whereClause = converter.convert(criterion);
            statement.addWhereClause(whereClause.sql(), whereClause.parameters().toArray());
        }

        if (pagedByDataset) {
            addDatasetOrder(statement, querySpec);
        } else {
            createOrderByClause(querySpec).ifPresent(statement::addWhereClause);
        }

        monitor.debug(() -> "Dataset-filtering catalog query: " + statement.getQueryAsString());
        return statement;
    }

    /**
     * One row per catalog, its {@code datasets} narrowed to the matching ones; catalogs without any are dropped unless
     * kept. {@code limit}/{@code offset} count catalogs.
     */
    private SqlQueryStatement matchingDatasetsPerCatalogStatement(QuerySpec querySpec, String visibleDataset, String datasetFilter,
                                                                  List<Object> datasetParameters, boolean keepEmptyCatalogs) {
        var select = format(
                "SELECT %3$s.%1$s AS %1$s, jsonb_set(%4$s.head, '{%6$s}', COALESCE(filtered.%6$s, '[]'::jsonb))::json AS %2$s, %3$s.%5$s AS %5$s, " + TOTAL +
                        " FROM %7$s" +
                        " CROSS JOIN LATERAL (" +
                        "SELECT jsonb_agg(elem) AS %6$s" +
                        " FROM jsonb_array_elements(%4$s.%6$s) raw %9$s" +
                        " WHERE %8$s" +
                        ") filtered",
                getIdColumn(), getCatalogColumn(), TABLE_ALIAS, PARSED_ALIAS, getMarkedColumn(), DATASETS_FIELD,
                parsedCatalogs(), datasetFilter, visibleDataset);

        var statement = new SqlQueryStatement(select, querySpec.getLimit(), querySpec.getOffset());
        // JDBC binds parameters by position: the LATERAL placeholders come first in the SQL text, so their
        // values ride on this first where clause.
        statement.addWhereClause(keepEmptyCatalogs ? "TRUE" : "filtered." + DATASETS_FIELD + " IS NOT NULL", datasetParameters.toArray());
        return statement;
    }

    /**
     * One row per matching dataset, each a copy of its catalog holding only that dataset, so {@code limit}/
     * {@code offset} page datasets across all catalogs.
     */
    private SqlQueryStatement datasetPerRowStatement(QuerySpec querySpec, String visibleDataset, String datasetFilter, List<Object> datasetParameters) {
        var select = format(
                "SELECT %3$s.%1$s AS %1$s, jsonb_set(%4$s.head, '{%6$s}', jsonb_build_array(elem))::json AS %2$s, %3$s.%5$s AS %5$s, " + TOTAL +
                        " FROM %7$s" +
                        " CROSS JOIN LATERAL jsonb_array_elements(%4$s.%6$s) raw %8$s",
                getIdColumn(), getCatalogColumn(), TABLE_ALIAS, PARSED_ALIAS, getMarkedColumn(), DATASETS_FIELD, parsedCatalogs(), visibleDataset);

        var statement = new SqlQueryStatement(select, querySpec.getLimit(), querySpec.getOffset());
        statement.addWhereClause(datasetFilter, datasetParameters.toArray());
        return statement;
    }

    // Every catalog row parsed once, into its head (the catalog without datasets) and its datasets. OFFSET 0 keeps
    // Postgres from inlining the subqueries, which re-parses the whole catalog for every dataset row (quadratic).
    private String parsedCatalogs() {
        return format("%3$s %1$s CROSS JOIN LATERAL (SELECT doc - '%4$s' AS head, doc -> '%4$s' AS %4$s" +
                        " FROM (SELECT %1$s.%2$s::jsonb AS doc OFFSET 0) parsed OFFSET 0) %5$s",
                TABLE_ALIAS, getCatalogColumn(), getFederatedCatalogTable(), DATASETS_FIELD, PARSED_ALIAS);
    }

    // by a dataset property (prefix:term or full IRI) when asked, then by dataset id, so pages run through all
    // providers' datasets in one stable order; datasets without the property come last in ASC
    private void addDatasetOrder(SqlQueryStatement statement, QuerySpec querySpec) {
        var tieBreak = format("elem ->> 'id', %1$s.head ->> 'participantId', %2$s.%3$s", PARSED_ALIAS, TABLE_ALIAS, getIdColumn());
        var sortField = querySpec.getSortField();
        if (sortField == null) {
            statement.addWhereClause("TRUE ORDER BY " + tieBreak);
            return;
        }
        if (sortField.equals(DATASETS_FIELD) || sortField.startsWith(DATASETS_FIELD + ".") ||
                sortField.equals(DATA_SERVICES_FIELD) || sortField.startsWith(DATA_SERVICES_FIELD + ".")) {
            throw new IllegalArgumentException(format(
                    "Sorting by '%s' cannot be combined with %s: use a dataset property such as edc:name", sortField, PAGE_DATASETS));
        }
        var direction = querySpec.getSortOrder() == SortOrder.DESC ? "DESC" : "ASC";
        if (sortField.equals("id")) {
            statement.addWhereClause("TRUE ORDER BY elem ->> 'id' " + direction
                    + format(", %s.head ->> 'participantId', %s.%s", PARSED_ALIAS, TABLE_ALIAS, getIdColumn()));
            return;
        }
        var path = "{\"properties\",\"" + pathResolver.expandKey(sortField).replace("\\", "\\\\").replace("\"", "\\\"") + "\"}";
        statement.addWhereClause(format("TRUE ORDER BY elem #>> ?::text[] %s, %s", direction, tieBreak), path);
    }

    private void addGeoPredicate(Criterion criterion, List<String> predicates, List<Object> parameters) {
        var relation = GEO_RELATIONS.get(operatorOf(criterion));
        if (relation == null) {
            throw new IllegalArgumentException(format("Unsupported geo operator '%s'. Supported: %s",
                    criterion.getOperator(), "geo:intersects, geo:within, geo:covers, geo:coversPoint"));
        }
        if (!(criterion.getOperandRight() instanceof String area) || !WKT.matcher(area).matches()) {
            throw new IllegalArgumentException(format(
                    "Operator '%s' requires a WKT POINT, LINESTRING or POLYGON in lon/lat order as right operand, e.g. 'POINT(16.93 52.41)'",
                    criterion.getOperator()));
        }
        var compactPath = Optional.ofNullable(criterion.getOperandLeft())
                .map(Object::toString)
                .filter(path -> !path.isBlank())
                .orElse(defaultGeometryPath);

        predicates.add(GEO_PREDICATE);
        parameters.add(relation);
        parameters.add(pathResolver.resolve(compactPath));
        parameters.add(area.trim());
    }

    private void addJsonPredicate(Criterion criterion, List<String> predicates, List<Object> parameters) {
        var comparison = JSON_COMPARISONS.get(operatorOf(criterion));
        if (comparison == null) {
            throw new IllegalArgumentException(format("Unsupported json operator '%s'. Supported: %s",
                    criterion.getOperator(), String.join(", ", JSON_COMPARISONS.keySet())));
        }
        if (criterion.getOperandLeft() == null || criterion.getOperandLeft().toString().isBlank()) {
            throw new IllegalArgumentException(format(
                    "Operator '%s' requires a metadata path as left operand, e.g. 'dcat:keyword'", criterion.getOperator()));
        }
        if (criterion.getOperandRight() == null) {
            throw new IllegalArgumentException(format("Operator '%s' requires a non-null right operand", criterion.getOperator()));
        }

        predicates.add(format(JSON_PREDICATE, comparison));
        parameters.add(pathResolver.resolve(criterion.getOperandLeft().toString()) + "[*]");
        parameters.add(criterion.getOperandRight().toString());
    }

    private void addTextPredicate(Criterion criterion, List<String> predicates, List<Object> parameters) {
        if (!TEXT_CONTAINS.equals(operatorOf(criterion))) {
            throw new IllegalArgumentException(format("Unsupported text operator '%s'. Supported: text:contains", criterion.getOperator()));
        }
        if (!(criterion.getOperandRight() instanceof String text) || text.isBlank()) {
            throw new IllegalArgumentException("Operator 'text:contains' requires a non-blank text as right operand");
        }
        var pattern = "%" + escapeLikePattern(text.trim()) + "%";

        predicates.add(TEXT_PREDICATE);
        for (var i = 0; i < 4; i++) {
            parameters.add(pattern);
        }
    }

    /**
     * Applies a plain criterion (e.g. {@code datasets.id = x}) per dataset inside the LATERAL subquery. Unlike the
     * stock translation this doesn't duplicate the catalog row per matching dataset, it narrows the
     * {@code datasets} array instead.
     */
    private void addDatasetFieldPredicate(Criterion criterion, List<String> predicates, List<Object> parameters) {
        var path = criterion.getOperandLeft().toString().substring(DATASETS_FIELD.length() + 1);
        var pathLiteral = toTextArrayLiteral(path);
        var operator = operatorOf(criterion);

        switch (operator) {
            case "=", "!=", "<>", "like", "ilike" -> {
                var sqlOperator = operator.equals("!=") ? "<>" : operator.toUpperCase(Locale.ROOT);
                predicates.add(format("elem #>> ?::text[] %s ?", sqlOperator));
                parameters.add(pathLiteral);
                parameters.add(String.valueOf(criterion.getOperandRight()));
            }
            case "in" -> {
                if (!(criterion.getOperandRight() instanceof Collection<?> values) || values.isEmpty()) {
                    throw new IllegalArgumentException("The 'in' operator requires a non-empty collection as right operand");
                }
                var placeholders = values.stream().map(v -> "?").collect(joining(","));
                predicates.add(format("elem #>> ?::text[] IN (%s)", placeholders));
                parameters.add(pathLiteral);
                values.forEach(value -> parameters.add(String.valueOf(value)));
            }
            default -> throw new IllegalArgumentException(format(
                    "Operator '%s' on '%s' cannot be combined with geo:/json:/text: filters",
                    criterion.getOperator(), criterion.getOperandLeft()));
        }
    }

    // SqlQueryStatement's bare constructor has no sort support, so the ORDER BY rides on a trailing always-true
    // where clause, which is rendered right before LIMIT/OFFSET.
    private Optional<String> createOrderByClause(QuerySpec querySpec) {
        var sortField = querySpec.getSortField();
        if (sortField == null) {
            return Optional.empty();
        }
        if (sortField.equals(DATASETS_FIELD) || sortField.startsWith(DATASETS_FIELD + ".") ||
                sortField.equals(DATA_SERVICES_FIELD) || sortField.startsWith(DATA_SERVICES_FIELD + ".")) {
            throw new IllegalArgumentException(format(
                    "Sorting by '%s' cannot be combined with geo:/json:/text: filters", sortField));
        }
        var sortExpression = new SortFieldConverterImpl(new CatalogHeadMapping()).convert(sortField);
        if (sortExpression == null) {
            throw new IllegalArgumentException(format("Cannot sort by %s because the field does not exist", sortField));
        }
        var direction = querySpec.getSortOrder() == SortOrder.ASC ? "ASC" : "DESC";
        return Optional.of(format("TRUE ORDER BY %s %s", sortExpression, direction));
    }

    private static String operatorOf(Criterion criterion) {
        return criterion.getOperator().toLowerCase(Locale.ROOT);
    }

    private static String escapeLikePattern(String text) {
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
    }

    // dataset field path (e.g. "id" or "properties.someKey") as a Postgres text[] literal, bound as one parameter
    private static String toTextArrayLiteral(String dotSeparatedPath) {
        var literal = new StringBuilder("{");
        var segments = dotSeparatedPath.split("\\.");
        for (var i = 0; i < segments.length; i++) {
            if (i > 0) {
                literal.append(',');
            }
            literal.append('"').append(segments[i].replace("\\", "\\\\").replace("\"", "\\\"")).append('"');
        }
        return literal.append('}').toString();
    }

    // EDC's FederatedCatalogMapping reads the raw cache row, every offer and access policy in it: a catalog criterion
    // such as participantId.datasets LIKE ? would reveal hidden offers. Catalog fields come from the head only.
    private class CatalogHeadMapping extends TranslationMapping {
        CatalogHeadMapping() {
            add("id", getIdColumn());
            add("participantId", new JsonFieldTranslator(PARSED_ALIAS + ".head"));
            add("properties", new PrefixedJsonFieldTranslator(PARSED_ALIAS + ".head", "properties"));
        }
    }
}
