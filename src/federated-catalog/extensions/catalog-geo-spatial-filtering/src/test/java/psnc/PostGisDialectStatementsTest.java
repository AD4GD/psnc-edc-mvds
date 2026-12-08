package psnc;

import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.query.SortOrder;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class PostGisDialectStatementsTest {

    private static final String SPATIAL_PATH =
            "lax $.properties.\"http://purl.org/dc/terms/spatial\"";
    private static final String AREA = "POLYGON((14 49, 24 49, 24 55, 14 55, 14 49))";
    private static final Criterion PAGE = new Criterion("*", "page:datasets", "true");

    private final PostGisDialectStatements statements = new PostGisDialectStatements(
            new Monitor() { }, new JsonLdPathResolver(Map.of()), "dct:spatial");

    @Test
    void createQuery_withoutDatasetFilters_showsPublicOffersOnlyAndNoAccessPolicies() {
        var statement = statements.createQuery(query(new Criterion("id", "=", "some-connector")));

        assertThat(statement.getQueryAsString())
                .contains("(raw #- '{properties,\"https://w3id.org/psnc/policy/v1/accessPolicies\"}')")
                .contains("jsonb_array_length(COALESCE((raw #> '{properties,\"https://w3id.org/psnc/policy/v1/accessPolicies\"}' -> o.key) -> 'permissions', '[]')) > 0")
                .contains("NOT jsonb_path_exists((raw #> '{properties,\"https://w3id.org/psnc/policy/v1/accessPolicies\"}' -> o.key), 'lax $.**.constraints[*]')")
                .contains("WHERE elem -> 'offers' <> '{}'::jsonb)")
                .contains("COALESCE(filtered.datasets, '[]'::jsonb)")
                .contains("WHERE TRUE");
        assertThat(statement.getParameters()).containsExactly("some-connector", 50, 0);
    }

    @Test
    void createQuery_allowedPolicies_replaceThePublicOnesAndBindFirst() {
        var allowed = new AllowedAccessPolicies("[{\"permissions\":[]}]");

        var statement = statements.createQuery(query(new Criterion("*", "text:contains", "baltic"), allowed.criterion()));

        assertThat(statement.getQueryAsString())
                .contains("WHERE (raw #> '{properties,\"https://w3id.org/psnc/policy/v1/accessPolicies\"}' IS NULL" +
                        " OR (raw #> '{properties,\"https://w3id.org/psnc/policy/v1/accessPolicies\"}' -> o.key) IN (SELECT jsonb_array_elements(?::jsonb)))")
                .doesNotContain("jsonb_path_exists");
        assertThat(statement.getParameters()).containsExactly(
                allowed.policiesJson(), "%baltic%", "%baltic%", "%baltic%", "%baltic%", 50, 0);
    }

    @Test
    void createQuery_rejectsAccessCriteriaFromAQueryBody() {
        assertThatThrownBy(() -> statements.createQuery(query(new Criterion("*", AllowedAccessPolicies.OPERATOR, "[]"))))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void createQuery_geo_keepsOnlyMatchingDatasets() {
        var statement = statements.createQuery(query(new Criterion("dct:spatial", "geo:within", AREA)));

        assertThat(statement.getQueryAsString())
                .contains("jsonb_set(cat.head, '{datasets}', COALESCE(filtered.datasets, '[]'::jsonb))::json AS catalog")
                .contains("FROM jsonb_array_elements(cat.datasets) raw CROSS JOIN LATERAL")
                .contains("edc_fc_geo_match(?, jsonb_path_query_array(elem, ?::jsonpath), ?)")
                .contains("WHERE filtered.datasets IS NOT NULL");
        assertThat(statement.getParameters()).containsExactly("within", SPATIAL_PATH, AREA, 50, 0);
    }

    @Test
    void createQuery_geoCoversPointWithBlankPath_usesDefaultPathAndCovers() {
        var statement = statements.createQuery(query(new Criterion("", "geo:coversPoint", "POINT(16.93 52.41)")));

        assertThat(statement.getParameters()).containsExactly("covers", SPATIAL_PATH, "POINT(16.93 52.41)", 50, 0);
    }

    @Test
    void createQuery_geo_rejectsUnknownOperatorAndNonWktArea() {
        assertThatThrownBy(() -> statements.createQuery(query(new Criterion("", "geo:touches", AREA))))
                .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> statements.createQuery(query(new Criterion("", "geo:intersects", "52.41,16.93"))))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("WKT");
    }

    @Test
    void createQuery_json_matchesEveryValueAtThePath() {
        var statement = statements.createQuery(query(new Criterion("dcat:keyword", "json:eq", "forecast")));

        assertThat(statement.getQueryAsString()).contains("jsonb_path_query(elem, ?::jsonpath)").contains("= ?)");
        assertThat(statement.getParameters()).containsExactly(
                "lax $.properties.\"http://www.w3.org/ns/dcat#keyword\"[*]",
                "forecast", 50, 0);
    }

    @Test
    void createQuery_text_escapesLikeWildcards() {
        var statement = statements.createQuery(query(new Criterion("*", "text:contains", " 50%_off ")));

        assertThat(statement.getQueryAsString())
                .contains("elem ->> 'id' ILIKE ? ESCAPE '\\'")
                .contains("cat.head ->> 'participantId' ILIKE ?");
        assertThat(statement.getParameters()).containsExactly(
                "%50\\%\\_off%", "%50\\%\\_off%", "%50\\%\\_off%", "%50\\%\\_off%", 50, 0);
    }

    @Test
    void createQuery_combinesDatasetAndCatalogCriteria() {
        var statement = statements.createQuery(query(
                new Criterion("*", "text:contains", "baltic"),
                new Criterion("", "geo:intersects", AREA),
                new Criterion("datasets.id", "in", List.of("a", "b")),
                new Criterion("participantId", "=", "did:web:provider")));

        var sql = statement.getQueryAsString();
        assertThat(sql.indexOf("ILIKE")).isLessThan(sql.indexOf("edc_fc_geo_match"));
        assertThat(sql).contains("elem #>> ?::text[] IN (?,?)").contains(") filtered WHERE filtered.datasets IS NOT NULL AND ");
        assertThat(statement.getParameters()).containsExactly(
                "%baltic%", "%baltic%", "%baltic%", "%baltic%",
                "intersects", SPATIAL_PATH, AREA,
                "{\"id\"}", "a", "b",
                "did:web:provider", 50, 0);
    }

    @Test
    void createQuery_catalogCriteriaAndSortReadTheHeadNotTheRawRow() {
        var probe = QuerySpec.Builder.newInstance()
                .filter(List.of(new Criterion("*", "page:catalogs", "true"),
                        new Criterion("participantId.datasets", "like", "%secret%"),
                        new Criterion("participantId", "=", "did:web:p")))
                .sortField("participantId.datasets")
                .build();

        var sql = statements.createQuery(probe).getQueryAsString();

        assertThat(sql).contains("cat.head ->> 'datasets' like ?")
                .contains("ORDER BY cat.head ->> 'datasets'")
                .doesNotContainPattern("[^.]catalog ->>");
    }

    @Test
    void createQuery_sortsByCatalogFieldsOnly() {
        var sorted = QuerySpec.Builder.newInstance()
                .filter(new Criterion("", "geo:intersects", AREA))
                .sortField("id").sortOrder(SortOrder.ASC)
                .build();
        assertThat(statements.createQuery(sorted).getQueryAsString()).contains("TRUE ORDER BY id ASC LIMIT");

        var byDataset = QuerySpec.Builder.newInstance()
                .filter(new Criterion("", "geo:intersects", AREA))
                .sortField("datasets.id")
                .build();
        assertThatThrownBy(() -> statements.createQuery(byDataset)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void createQuery_pageDatasets_returnsOneDatasetPerRowInIdOrder() {
        var querySpec = QuerySpec.Builder.newInstance()
                .filter(List.of(PAGE, new Criterion("*", "text:contains", "baltic"), new Criterion("participantId", "=", "did:web:p")))
                .limit(21).offset(40)
                .build();

        var statement = statements.createQuery(querySpec);

        assertThat(statement.getQueryAsString())
                .contains("jsonb_set(cat.head, '{datasets}', jsonb_build_array(elem))::json AS catalog")
                .contains("CROSS JOIN LATERAL jsonb_array_elements(cat.datasets) raw CROSS JOIN LATERAL")
                .contains("WHERE elem -> 'offers' <> '{}'::jsonb AND (elem ->> 'id' ILIKE")
                .contains("TRUE ORDER BY elem ->> 'id', cat.head ->> 'participantId', efc.id LIMIT ? OFFSET ?")
                .doesNotContain("jsonb_agg");
        assertThat(statement.getParameters()).containsExactly(
                "%baltic%", "%baltic%", "%baltic%", "%baltic%", "did:web:p", 21, 40);
    }

    @Test
    void createQuery_parsesEveryCatalogOnce() {
        var text = new Criterion("*", "text:contains", "baltic");
        var perDataset = statements.createQuery(query(PAGE, text)).getQueryAsString();
        var perCatalog = statements.createQuery(query(text)).getQueryAsString();

        // a cast per dataset row made a page take time quadratic in the provider's dataset count
        assertThat(List.of(perDataset, perCatalog)).allSatisfy(sql -> assertThat(sql)
                .containsOnlyOnce("efc.catalog::jsonb")
                .contains("FROM edc_federated_catalog efc CROSS JOIN LATERAL (SELECT doc - 'datasets' AS head," +
                        " doc -> 'datasets' AS datasets FROM (SELECT efc.catalog::jsonb AS doc OFFSET 0) parsed OFFSET 0) cat"));
    }

    @Test
    void createQuery_pageCatalogs_pagesCatalogsAsWithoutAPageCriterion() {
        var grouped = statements.createQuery(QuerySpec.Builder.newInstance().filter(new Criterion("*", "page:catalogs", "true")).limit(20).build());
        var plain = statements.createQuery(QuerySpec.Builder.newInstance().limit(20).build());

        assertThat(grouped.getQueryAsString()).isEqualTo(plain.getQueryAsString());
        assertThatThrownBy(() -> statements.createQuery(QuerySpec.Builder.newInstance()
                .filter(List.of(PAGE, new Criterion("*", "page:catalogs", "true"))).build()))
                .isInstanceOf(IllegalArgumentException.class).hasMessageContaining("exclude each other");
    }

    @Test
    void pagedByDatasetUnlessStated_addsPageDatasetsOnlyWhenNoPagingIsChosen() {
        var catalogs = new Criterion("*", "page:catalogs", "true");

        assertThat(PostGisDialectStatements.pagedByDatasetUnlessStated(QuerySpec.none()).getFilterExpression()).containsExactly(PAGE);
        assertThat(PostGisDialectStatements.pagedByDatasetUnlessStated(QuerySpec.Builder.newInstance().filter(catalogs).build())
                .getFilterExpression()).containsExactly(catalogs);
    }

    @Test
    void createQuery_pageDatasetsAlone_pagesAllDatasets() {
        var statement = statements.createQuery(QuerySpec.Builder.newInstance().filter(PAGE).limit(20).build());

        assertThat(statement.getQueryAsString()).contains("WHERE elem -> 'offers' <> '{}'::jsonb AND TRUE ORDER BY elem ->> 'id'");
        assertThat(statement.getParameters()).containsExactly(20, 0);
    }

    @Test
    void createQuery_pageDatasets_sortsByADatasetPropertyThenById() {
        var querySpec = QuerySpec.Builder.newInstance().filter(PAGE).sortField("edc:name").sortOrder(SortOrder.DESC).limit(21).offset(20).build();

        var statement = statements.createQuery(querySpec);

        assertThat(statement.getQueryAsString())
                .contains("TRUE ORDER BY elem #>> ?::text[] DESC, elem ->> 'id', cat.head ->> 'participantId', efc.id LIMIT ? OFFSET ?");
        assertThat(statement.getParameters()).containsExactly(
                "{\"properties\",\"https://w3id.org/edc/v0.0.1/ns/name\"}", 21, 20);
    }

    @Test
    void createQuery_pageDatasets_sortsByCompactAndFullKeysAndById() {
        var dct = statements.createQuery(QuerySpec.Builder.newInstance().filter(PAGE).sortField("dct:title").build());
        var full = statements.createQuery(QuerySpec.Builder.newInstance().filter(PAGE).sortField("http://purl.org/dc/terms/title").build());
        var bare = statements.createQuery(QuerySpec.Builder.newInstance().filter(PAGE).sortField("name").build());
        var id = statements.createQuery(QuerySpec.Builder.newInstance().filter(PAGE).sortField("id").sortOrder(SortOrder.DESC).build());

        assertThat(dct.getParameters()[0]).isEqualTo("{\"properties\",\"http://purl.org/dc/terms/title\"}");
        assertThat(full.getParameters()[0]).isEqualTo(dct.getParameters()[0]);
        assertThat(bare.getParameters()[0]).isEqualTo("{\"properties\",\"https://w3id.org/edc/v0.0.1/ns/name\"}");
        assertThat(id.getQueryAsString()).contains("TRUE ORDER BY elem ->> 'id' DESC, cat.head ->> 'participantId', efc.id");
    }

    @Test
    void createQuery_pageDatasets_rejectsCatalogFieldsAndUnknownPageOperators() {
        var sorted = QuerySpec.Builder.newInstance().filter(PAGE).sortField("datasets.id").build();
        assertThatThrownBy(() -> statements.createQuery(sorted)).isInstanceOf(IllegalArgumentException.class);
        var unknownPrefix = QuerySpec.Builder.newInstance().filter(PAGE).sortField("nope:name").build();
        assertThatThrownBy(() -> statements.createQuery(unknownPrefix)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> statements.createQuery(query(new Criterion("*", "page:providers", "true"))))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void createQuery_rejectsDataServicesCriteriaWithDatasetFilters() {
        assertThatThrownBy(() -> statements.createQuery(query(
                new Criterion("", "geo:intersects", AREA),
                new Criterion("dataServices.id", "=", "x"))))
                .isInstanceOf(IllegalArgumentException.class);
    }

    private static QuerySpec query(Criterion... criteria) {
        return QuerySpec.Builder.newInstance().filter(List.of(criteria)).build();
    }
}
