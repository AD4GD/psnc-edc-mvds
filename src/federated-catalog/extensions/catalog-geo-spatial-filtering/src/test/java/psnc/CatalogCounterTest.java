package psnc;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.json.JsonObject;
import org.eclipse.edc.sql.QueryExecutor;
import org.eclipse.edc.transaction.datasource.spi.DataSourceRegistry;
import org.eclipse.edc.transaction.spi.NoopTransactionContext;
import org.eclipse.edc.spi.monitor.Monitor;
import org.eclipse.edc.spi.query.Criterion;
import org.eclipse.edc.spi.query.QuerySpec;
import org.eclipse.edc.spi.result.Result;
import org.eclipse.edc.transform.spi.TypeTransformerRegistry;
import org.eclipse.edc.web.spi.exception.InvalidRequestException;
import org.junit.jupiter.api.Test;

import java.sql.Connection;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import javax.sql.DataSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class CatalogCounterTest {

    private final PostGisDialectStatements statements = new PostGisDialectStatements(
            new Monitor() { }, new JsonLdPathResolver(Map.of()), "dct:spatial");

    @Test
    void countSql_countsAllRowsTheQueryPagesThrough() {
        var page = QuerySpec.Builder.newInstance()
                .filter(List.of(new Criterion("*", "page:datasets", "true"), new Criterion("*", "text:contains", "baltic")))
                .limit(21).offset(40)
                .build();

        var rows = statements.createQuery(CatalogCounter.unpaged(page));

        assertThat(CatalogCounter.countSql(rows))
                .startsWith("SELECT COUNT(*) FROM (SELECT efc.id AS id")
                .endsWith("LIMIT ? OFFSET ?) counted");
        assertThat(rows.getParameters()).endsWith(Integer.MAX_VALUE, 0);
    }

    @Test
    void everyRowCarriesTheTotal_pagedByDatasetOrByCatalog() {
        var byDataset = QuerySpec.Builder.newInstance().filter(new Criterion("*", "page:datasets", "true")).build();

        assertThat(statements.createQuery(byDataset).getQueryAsString()).contains("count(*) OVER () AS total FROM");
        assertThat(statements.createQuery(QuerySpec.none()).getQueryAsString()).contains("count(*) OVER () AS total FROM");
    }

    @Test
    void page_pastTheEnd_countsSeparately() throws Exception {
        var executor = mock(QueryExecutor.class);
        var registry = mock(DataSourceRegistry.class);
        var dataSource = mock(DataSource.class);
        when(registry.resolve("default")).thenReturn(dataSource);
        when(dataSource.getConnection()).thenReturn(mock(Connection.class));
        when(executor.query(any(), anyBoolean(), any(), anyString(), any(Object[].class))).thenAnswer(i -> Stream.empty());
        when(executor.single(any(), anyBoolean(), any(), anyString(), any(Object[].class))).thenReturn(12L);
        var counter = new CatalogCounter(statements, registry, "default", new NoopTransactionContext(), executor, new ObjectMapper());

        assertThat(counter.page(QuerySpec.Builder.newInstance().offset(40).build()))
                .isEqualTo(new CatalogCounter.Page(List.of(), 12L));
        assertThat(counter.page(QuerySpec.none())).isEqualTo(new CatalogCounter.Page(List.of(), 0L));
    }

    @Test
    void unpaged_dropsPagingAndSorting() {
        var unpaged = CatalogCounter.unpaged(QuerySpec.Builder.newInstance().sortField("id").limit(5).offset(10).build());

        assertThat(unpaged.getSortField()).isNull();
        assertThat(unpaged.getLimit()).isEqualTo(Integer.MAX_VALUE);
        assertThat(unpaged.getOffset()).isZero();
    }

    @Test
    void controller_answersTheCountAndRejectsInvalidCriteria() {
        var counter = mock(CatalogCounter.class);
        var transformerRegistry = mock(TypeTransformerRegistry.class);
        var controller = new CatalogCountApiController(counter, transformerRegistry);
        var body = mock(JsonObject.class);
        var querySpec = QuerySpec.Builder.newInstance().filter(new Criterion("*", "page:datasets", "true")).build();
        when(transformerRegistry.transform(body, QuerySpec.class)).thenReturn(Result.success(querySpec));

        when(counter.count(querySpec)).thenReturn(228L);
        assertThat(controller.countCatalogs(body)).containsExactly(Map.entry("count", 228L));

        when(counter.count(any())).thenThrow(new IllegalArgumentException("Unsupported geo operator"));
        assertThatThrownBy(() -> controller.countCatalogs(body)).isInstanceOf(InvalidRequestException.class);
    }
}
